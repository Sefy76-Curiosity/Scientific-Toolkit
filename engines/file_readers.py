"""Format readers for File > Import: find out what a file really is (by its content, not only its name) and turn it
into table rows.

    kind = detect(path)                      # 'json', 'docx', 'sqlite', 'pdf', 'gzip', ... or None
    result = read_table(path)                # ReadResult(rows, notes, kind)

Rows are lists of {column: text} dictionaries, the same raw shape the CSV/Excel readers hand to the importer, which
then does the normal column naming, units and merge questions. `notes` says what was decided on the way
("3 tables found, imported the largest") so nothing happens silently.

Safety: nothing here executes file contents (pickle files are refused on purpose), compressed files are size-checked
before they are unpacked, and every reader fails with a readable message instead of a traceback.

Formats handled here (CSV/TSV, Excel and ODS keep their existing readers in the importer):
  json, jsonl/ndjson, geojson, xml (any repeating records), gpx, kml, html tables, markdown tables, Word .docx tables,
  SQLite, dBase .dbf (and the attribute table of a shapefile), delimited / fixed-width / whitespace text (.dat .prn
  .asc .tab .psv ...), .gz .bz2 .xz .zip .tar (the data file inside), Stata .dta, SAS .sas7bdat/.xpt,
  parquet/feather (needs pyarrow), SPSS .sav (needs pyreadstat), NumPy .npy/.npz, PDF (fillable forms and text tables;
  needs pypdf / pdfplumber).
Not handled on purpose or not yet: scanned PDFs and photos of tables (need OCR plus a check-by-eye screen), old binary
.doc, HDF5/MATLAB, pickle (can run code).
"""
import bz2
import csv
import gzip
import io
import json
import lzma
import os
import re
import sqlite3
import struct
import tarfile
import tempfile
import zipfile
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree as ET

MAX_UNPACK_BYTES = 4 * 1024 ** 3          # refuse to unpack more than this (zip bombs)
MAX_RATIO = 1000                          # ... or anything that expands more than this
_SNIFF = 4096


class ReadError(Exception):
    """The file cannot be read; the message is written for the person importing it."""


class NeedsPackage(ReadError):
    def __init__(self, pip_name, what):
        super().__init__(f"{what} needs the Python package '{pip_name}'. Install it with:  pip install {pip_name}")
        self.pip_name = pip_name


class ReadResult:
    def __init__(self, rows, notes=None, kind=""):
        self.rows, self.notes, self.kind = rows, notes or [], kind

    def __repr__(self):
        return f"ReadResult(kind={self.kind!r}, rows={len(self.rows)}, notes={self.notes})"


# --------------------------------------------------------------------------- sniffing
TEXT_EXT = {".dat", ".prn", ".asc", ".tab", ".psv", ".log", ".out", ".txt", ".csv", ".tsv"}
EXT_KIND = {
    ".json": "json", ".jsonl": "jsonl", ".ndjson": "jsonl", ".geojson": "json", ".xml": "xml", ".gpx": "xml",
    ".kml": "xml", ".html": "html", ".htm": "html", ".md": "markdown", ".markdown": "markdown",
    ".docx": "docx", ".docm": "docx", ".sqlite": "sqlite", ".sqlite3": "sqlite", ".db": "sqlite", ".dbf": "dbf",
    ".shp": "shapefile", ".gz": "gzip", ".bz2": "bz2", ".xz": "xz", ".zip": "zip", ".tar": "tar", ".tgz": "tar",
    ".dta": "stata", ".sas7bdat": "sas", ".xpt": "sas", ".parquet": "parquet", ".feather": "feather",
    ".sav": "spss", ".zsav": "spss", ".npy": "npy", ".npz": "npz", ".pdf": "pdf", ".xlsx": "excel", ".xlsm": "excel",
    ".xls": "excel", ".ods": "excel", ".xlsb": "excel", ".pkl": "pickle", ".pickle": "pickle",
    ".doc": "olddoc", ".h5": "hdf5", ".hdf5": "hdf5", ".mat": "matlab",
    ".png": "image", ".jpg": "image", ".jpeg": "image", ".tif": "image", ".tiff": "image", ".bmp": "image",
}
for _e in TEXT_EXT:
    EXT_KIND.setdefault(_e, "text")

# what the file dialogs offer (kinds that this module reads)
READABLE_EXT = sorted(e for e, k in EXT_KIND.items()
                      if k not in ("pickle", "olddoc", "hdf5", "matlab", "image", "excel"))
DIALOG_GROUPS = [
    ("Data text files", "*.dat *.prn *.asc *.tab *.psv *.log *.out"),
    ("JSON / XML / GPS", "*.json *.jsonl *.ndjson *.geojson *.xml *.gpx *.kml"),
    ("Documents with tables", "*.docx *.html *.htm *.md *.pdf"),
    ("Databases", "*.sqlite *.sqlite3 *.db *.dbf *.shp"),
    ("Statistics packages", "*.dta *.sas7bdat *.xpt *.sav *.parquet *.feather *.npy *.npz"),
    ("Compressed", "*.zip *.gz *.bz2 *.xz *.tar *.tgz"),
]


def dialog_filetypes(legacy_all="*.csv *.tsv *.xlsx *.xlsm *.xls *.ods *.txt *.mca *.spec"):
    """File-dialog entries: 'all readable files' first, then the groups, then 'All files'."""
    every = legacy_all + " " + " ".join("*" + e for e in READABLE_EXT if "*" + e not in legacy_all.split())
    return ([("All readable files", every)] +
            [("CSV / TSV", "*.csv *.tsv"), ("Excel", "*.xlsx *.xlsm *.xls"), ("LibreOffice Calc", "*.ods"),
             ("Amptek spectra", "*.mca *.spec")] + DIALOG_GROUPS + [("All files", "*.*")])


def _head(path, n=_SNIFF):
    with open(path, "rb") as f:
        return f.read(n)


def detect(path):
    """Best guess of the file's real kind from its first bytes, falling back on the extension. None if unknown."""
    p = Path(path)
    ext = p.suffix.lower()
    try:
        head = _head(p)
    except OSError:
        return EXT_KIND.get(ext)
    if head.startswith(b"%PDF"):
        return "pdf"
    if head.startswith(b"SQLite format 3\x00"):
        return "sqlite"
    if head[:2] == b"\x1f\x8b":
        return "gzip"
    if head[:3] == b"BZh":
        return "bz2"
    if head[:6] == b"\xfd7zXZ\x00":
        return "xz"
    if head[:4] == b"PAR1":
        return "parquet"
    if head[:6] == b"ARROW1":
        return "feather"
    if head[:8] == b"\x89HDF\r\n\x1a\n":
        return "hdf5"
    if head[:6] == b"\x93NUMPY":
        return "npy"
    if head[:4] == b"PK\x03\x04":
        try:
            with zipfile.ZipFile(p) as z:
                names = set(z.namelist())
        except Exception:
            return EXT_KIND.get(ext, "zip")
        if "word/document.xml" in names:
            return "docx"
        if "xl/workbook.xml" in names or any(n.startswith("xl/") for n in names):
            return "excel"
        if "content.xml" in names and "mimetype" in names:
            try:
                with zipfile.ZipFile(p) as z:
                    mt = z.read("mimetype")[:80]
                if b"spreadsheet" in mt:
                    return "excel"
                return "odt" if b"text" in mt else "zip"
            except Exception:
                return "zip"
        if any(n.startswith("ppt/") for n in names):
            return "pptx"
        return "zip"
    if head[:4] == b"\xd0\xcf\x11\xe0":                   # old Office (OLE2)
        return "excel" if ext in (".xls", ".xlt") else "olddoc"
    if ext == ".dbf" or ext == ".shp":
        return EXT_KIND[ext]
    txt = head.lstrip(b"\xef\xbb\xbf \t\r\n")
    low = txt[:200].lower()
    if txt[:1] in (b"{", b"["):
        # many lines each holding one object = JSON Lines
        lines = [ln for ln in head.splitlines() if ln.strip()]
        if len(lines) > 1 and all(ln.strip().startswith(b"{") and ln.strip().endswith(b"}") for ln in lines[:-1]):
            return "jsonl"
        return "jsonl" if ext in (".jsonl", ".ndjson") else "json"
    if low.startswith(b"<?xml") or low.startswith(b"<gpx") or low.startswith(b"<kml"):
        return "xml"
    if low.startswith((b"<!doctype html", b"<html", b"<table")):
        return "html"
    return EXT_KIND.get(ext)


def supports(path):
    k = detect(path)
    return k in _READERS


# --------------------------------------------------------------------------- shared helpers
def _text(v):
    if v is None:
        return ""
    if isinstance(v, float) and v != v:
        return ""
    if isinstance(v, (dict, list)):
        return json.dumps(v, ensure_ascii=False)
    return str(v).strip()


def decode_bytes(data):
    """Text from bytes: BOM-aware, UTF-8, then Windows-1252 (never fails)."""
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", errors="replace")
    if data.startswith(b"\xef\xbb\xbf"):
        return data[3:].decode("utf-8", errors="replace")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        pass
    try:                                                    # Hebrew exports are often Windows-1255
        t = data.decode("cp1255")
        if sum("\u0590" <= c <= "\u05ff" for c in t[:4000]) > 20:
            return t
    except Exception:
        pass
    return data.decode("cp1252", errors="replace")


def unique_headers(names):
    out, seen = [], Counter()
    for i, n in enumerate(names, 1):
        n = _text(n) or f"Column_{i}"
        seen[n] += 1
        out.append(n if seen[n] == 1 else f"{n}_{seen[n]}")
    return out


def _is_number(s):
    try:
        float(str(s).replace(",", ".").replace(" ", ""))
        return True
    except ValueError:
        return False


def table_from_grid(grid, notes=None):
    """List of lists (any shape) -> list of dicts. Drops empty rows/columns, finds the header row when title lines sit
    above it, repairs empty and duplicate column names."""
    notes = notes if notes is not None else []
    g = [[_text(c) for c in row] for row in grid if any(_text(c) for c in row)]
    if not g:
        return [], notes
    width = max(len(r) for r in g)
    g = [r + [""] * (width - len(r)) for r in g]
    keep = [j for j in range(width) if any(r[j] for r in g)]
    g = [[r[j] for j in keep] for r in g]
    width = len(keep)
    # header = first of the top rows that has (nearly) every column filled and is mostly words, not numbers
    header_at = 0
    for i, r in enumerate(g[:12]):
        filled = sum(bool(c) for c in r)
        words = sum(1 for c in r if c and not _is_number(c))
        if filled >= max(2, int(0.6 * width)) and words >= 0.6 * filled and i + 1 < len(g):
            header_at = i
            break
    if header_at:
        notes.append(f"Skipped {header_at} title line(s) above the column names.")
    head = unique_headers(g[header_at])
    rows = [dict(zip(head, r)) for r in g[header_at + 1:]]
    if not rows and header_at == 0 and len(g) == 1:
        notes.append("Only one line found; it was used as the column names.")
    return rows, notes


def _merge_same_header(tables):
    """Tables (grids) that start with the same header row are parts of one table (forms, multi-page tables)."""
    groups = {}
    for t in tables:
        if not t:
            continue
        key = tuple(_text(c).lower() for c in t[0])
        groups.setdefault(key, []).append(t)
    best_key = max(groups, key=lambda k: sum(len(t) for t in groups[k]))
    merged = list(groups[best_key][0])
    for t in groups[best_key][1:]:
        merged.extend(t[1:])
    return merged, len(groups[best_key]), len(tables)


def _largest(grids, what, notes):
    grids = [g for g in grids if g and len(g) > 1]
    if not grids:
        raise ReadError(f"No table with rows was found in this {what}.")
    if len(grids) == 1:
        return grids[0]
    merged, parts, total = _merge_same_header(grids)
    if parts > 1:
        notes.append(f"{parts} tables with the same columns were joined ({len(merged) - 1} rows).")
    else:
        notes.append(f"{total} tables found; imported the largest ({len(merged) - 1} rows). "
                     "Save the others separately to import them.")
    return merged


def _need(module, pip_name, what):
    try:
        return __import__(module)
    except ImportError:
        raise NeedsPackage(pip_name, what)


# --------------------------------------------------------------------------- readers
def _flatten(obj, prefix="", depth=0, out=None):
    """Nested JSON object -> flat {'a.b': text}; lists are kept as JSON text in one cell."""
    out = {} if out is None else out
    if isinstance(obj, dict):
        for k, v in obj.items():
            key = f"{prefix}{k}"
            if isinstance(v, dict) and depth < 2:
                _flatten(v, key + ".", depth + 1, out)
            else:
                out[key] = _text(v)
    else:
        out[prefix.rstrip(".") or "value"] = _text(obj)
    return out


def _records_from_json(data, notes):
    if isinstance(data, dict) and data.get("type") == "FeatureCollection" and isinstance(data.get("features"), list):
        rows = []
        for ft in data["features"]:
            row = _flatten(ft.get("properties") or {})
            geom = ft.get("geometry") or {}
            if geom.get("type") == "Point" and isinstance(geom.get("coordinates"), list) and len(geom["coordinates"]) >= 2:
                row["longitude"], row["latitude"] = _text(geom["coordinates"][0]), _text(geom["coordinates"][1])
                if len(geom["coordinates"]) > 2:
                    row["elevation"] = _text(geom["coordinates"][2])
            elif geom:
                row["geometry_type"] = _text(geom.get("type"))
            rows.append(row)
        if any("geometry_type" in r for r in rows):
            notes.append("Only point coordinates are imported; lines and polygons keep just their attributes.")
        return rows
    if isinstance(data, list):
        if data and all(isinstance(x, dict) for x in data):
            return [_flatten(x) for x in data]
        if data and all(isinstance(x, list) for x in data):
            return table_from_grid(data, notes)[0]
        return [{"value": _text(x)} for x in data]
    if isinstance(data, dict):
        lists = [(k, v) for k, v in data.items() if isinstance(v, list) and v and all(isinstance(x, dict) for x in v)]
        if lists:
            k, v = max(lists, key=lambda kv: len(kv[1]))
            if len(lists) > 1:
                notes.append(f"Several lists found; imported '{k}' ({len(v)} records).")
            return [_flatten(x) for x in v]
        if data and all(isinstance(v, list) for v in data.values()):                  # {"col": [..], ...}
            n = max(len(v) for v in data.values())
            return [{k: _text(v[i]) if i < len(v) else "" for k, v in data.items()} for i in range(n)]
        if data and all(isinstance(v, dict) for v in data.values()):                  # {"id": {...}, ...}
            notes.append("Top-level keys are used as the first column ('key').")
            return [dict(key=str(k), **_flatten(v)) for k, v in data.items()]
        return [_flatten(data)]
    return [{"value": _text(data)}]


def read_json(path, notes):
    data = json.loads(decode_bytes(Path(path).read_bytes()))
    return _records_from_json(data, notes)


def read_jsonl(path, notes):
    rows, bad = [], 0
    for line in decode_bytes(Path(path).read_bytes()).splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except ValueError:
            bad += 1
            continue
        rows.extend(_records_from_json(obj, []) if not isinstance(obj, dict) else [_flatten(obj)])
    if bad:
        notes.append(f"{bad} line(s) were not valid JSON and were skipped.")
    return rows


def _local(tag):
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def read_xml(path, notes):
    if Path(path).stat().st_size > 300 * 1024 ** 2:
        raise ReadError("This XML file is larger than 300 MB; convert it to CSV first.")
    root = ET.fromstring(Path(path).read_bytes())
    rootname = _local(root.tag).lower()
    rows = []
    if rootname == "gpx":
        for el in root.iter():
            t = _local(el.tag)
            if t in ("wpt", "trkpt", "rtept"):
                row = {"kind": {"wpt": "waypoint", "trkpt": "track point", "rtept": "route point"}[t],
                       "latitude": el.get("lat", ""), "longitude": el.get("lon", "")}
                for ch in el:
                    if _local(ch.tag) in ("ele", "time", "name", "desc", "sym", "cmt"):
                        row[{"ele": "elevation", "desc": "description", "cmt": "comment", "sym": "symbol"}.get(
                            _local(ch.tag), _local(ch.tag))] = _text(ch.text)
                rows.append(row)
        if rows:
            notes.append("GPS file: waypoints, track points and route points, one row each.")
            return rows
    if rootname == "kml":
        for el in root.iter():
            if _local(el.tag) == "Placemark":
                row = {}
                for ch in el.iter():
                    t = _local(ch.tag)
                    if t in ("name", "description"):
                        row[t] = _text(ch.text)
                    elif t == "coordinates" and ch.text and "latitude" not in row:
                        first = ch.text.strip().split()[0].split(",")
                        row["longitude"] = first[0]
                        row["latitude"] = first[1] if len(first) > 1 else ""
                        if len(first) > 2:
                            row["elevation"] = first[2]
                rows.append(row)
        if rows:
            notes.append("KML file: one row per placemark (first coordinate of lines and polygons).")
            return rows
    # generic: the most repeated element name directly under one parent = the records
    best, best_n = None, 1
    for parent in root.iter():
        counts = Counter(_local(c.tag) for c in parent)
        for tag, n in counts.items():
            if n > best_n:
                best, best_n = (parent, tag), n
    if best is None:
        raise ReadError("This XML has no repeating records, so there is no table to import.")
    parent, tag = best
    for el in parent:
        if _local(el.tag) != tag:
            continue
        row = {f"@{k}": v for k, v in el.attrib.items()}
        for ch in el:
            if len(ch):                                                  # nested: flatten one more level
                for g in ch:
                    row[f"{_local(ch.tag)}.{_local(g.tag)}"] = _text(g.text)
            else:
                row[_local(ch.tag)] = _text(ch.text)
                for k, v in ch.attrib.items():
                    row[f"{_local(ch.tag)}@{k}"] = v
        if not len(el) and (el.text or "").strip():
            row["value"] = _text(el.text)
        rows.append(row)
    notes.append(f"Records are the repeating <{tag}> elements ({len(rows)}).")
    return [{k: (v.replace(chr(10), " ")) for k, v in r.items()} for r in rows]


class _TableParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables, self._stack = [], []

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self._stack.append({"rows": [], "row": None, "cell": None})
        elif self._stack:
            s = self._stack[-1]
            if tag == "tr":
                s["row"] = []
            elif tag in ("td", "th"):
                s["cell"] = []
            elif tag == "br" and s["cell"] is not None:
                s["cell"].append(" ")

    def handle_endtag(self, tag):
        if not self._stack:
            return
        s = self._stack[-1]
        if tag in ("td", "th") and s["cell"] is not None and s["row"] is not None:
            s["row"].append(re.sub(r"\s+", " ", "".join(s["cell"])).strip())
            s["cell"] = None
        elif tag == "tr" and s["row"] is not None:
            s["rows"].append(s["row"])
            s["row"] = None
        elif tag == "table":
            self.tables.append(self._stack.pop()["rows"])

    def handle_data(self, data):
        if self._stack and self._stack[-1]["cell"] is not None:
            self._stack[-1]["cell"].append(data)


def read_html(path, notes):
    p = _TableParser()
    p.feed(decode_bytes(Path(path).read_bytes()))
    grid = _largest(p.tables, "web page", notes)
    return table_from_grid(grid, notes)[0]


def read_markdown(path, notes):
    tables, cur = [], []
    for line in decode_bytes(Path(path).read_bytes()).splitlines():
        s = line.strip()
        if s.startswith("|") and s.count("|") >= 2:
            cells = [c.strip() for c in s.strip("|").split("|")]
            if all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
                continue
            cur.append(cells)
        elif cur:
            tables.append(cur)
            cur = []
    if cur:
        tables.append(cur)
    return table_from_grid(_largest(tables, "Markdown file", notes), notes)[0]


def read_docx(path, notes):
    ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    with zipfile.ZipFile(path) as z:
        root = ET.fromstring(z.read("word/document.xml"))
    tables = []
    for tbl in root.iter(ns + "tbl"):
        grid = []
        for tr in tbl.findall(ns + "tr"):
            row = []
            for tc in tr.findall(ns + "tc"):
                paras = ["".join(t.text or "" for t in p.iter(ns + "t")) for p in tc.iter(ns + "p")]
                row.append(" ".join(x for x in paras if x).strip())
            grid.append(row)
        tables.append(grid)
    if not tables:
        raise ReadError("This Word document contains no tables (only running text).")
    return table_from_grid(_largest(tables, "Word document", notes), notes)[0]


def read_sqlite(path, notes):
    con = sqlite3.connect(f"file:{Path(path).resolve().as_posix()}?mode=ro", uri=True)
    try:
        names = [r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type IN ('table','view') AND name NOT LIKE 'sqlite_%'")]
        if not names:
            raise ReadError("This database has no tables.")
        sizes = {}
        for n in names:
            try:
                sizes[n] = con.execute(f'SELECT COUNT(*) FROM "{n.replace(chr(34), chr(34) * 2)}"').fetchone()[0]
            except sqlite3.Error:
                sizes[n] = 0
        pick = max(names, key=lambda n: sizes[n])
        if len(names) > 1:
            notes.append("Tables: " + ", ".join(f"{n} ({sizes[n]})" for n in names) + f". Imported '{pick}'.")
        cur = con.execute(f'SELECT * FROM "{pick.replace(chr(34), chr(34) * 2)}"')
        head = [d[0] for d in cur.description]
        return [dict(zip(head, (_text(v) if not isinstance(v, bytes) else "(binary)" for v in r))) for r in cur]
    finally:
        con.close()


_DBF_CODEPAGE = {0x01: "cp437", 0x02: "cp850", 0x03: "cp1252", 0x57: "cp1252", 0x58: "cp1252", 0x59: "cp1252",
                 0x64: "cp852", 0x65: "cp866", 0x66: "cp865", 0x4D: "cp936", 0x4E: "cp949", 0x4F: "cp950",
                 0x7A: "cp936", 0x7B: "cp932", 0x7C: "cp874", 0x7D: "cp1255", 0x7E: "cp1256", 0xC8: "cp1250",
                 0xC9: "cp1251", 0xCA: "cp1254", 0xCB: "cp1253", 0xCC: "cp1257"}


def read_dbf(path, notes):
    p = Path(path)
    if p.suffix.lower() == ".shp":
        d = next((p.with_suffix(e) for e in (".dbf", ".DBF") if p.with_suffix(e).exists()), None)
        if d is None:
            raise ReadError("A shapefile keeps its attribute table in a .dbf file next to the .shp; that file is missing.")
        notes.append("Shapefile: the attribute table (.dbf) was imported; the map geometry was not.")
        p = d
    data = p.read_bytes()
    if len(data) < 33:
        raise ReadError("This .dbf file is too short to be a dBase table.")
    n_rec, head_len, rec_len = struct.unpack("<IHH", data[4:12])
    enc = _DBF_CODEPAGE.get(data[29], None)
    fields, pos = [], 32
    while pos + 32 <= len(data) and data[pos] != 0x0D:
        name = data[pos:pos + 11].split(b"\x00")[0].decode("ascii", "replace")
        fields.append((name, chr(data[pos + 11]), data[pos + 16], data[pos + 17]))
        pos += 32
    rows, memo = [], False
    for i in range(n_rec):
        off = head_len + i * rec_len
        rec = data[off:off + rec_len]
        if len(rec) < rec_len or rec[:1] == b"*":                       # truncated or deleted record
            continue
        o, row = 1, {}
        for name, typ, ln, dec in fields:
            raw = rec[o:o + ln]
            o += ln
            if enc:
                s = raw.decode(enc, "replace")
            else:
                try:
                    s = raw.decode("utf-8")
                except UnicodeDecodeError:
                    s = raw.decode("cp1252", "replace")
            s = s.strip().strip("\x00")
            if typ == "D" and len(s) == 8 and s.isdigit():
                s = f"{s[:4]}-{s[4:6]}-{s[6:]}"
            elif typ == "L":
                s = {"T": "TRUE", "Y": "TRUE", "F": "FALSE", "N": "FALSE"}.get(s.upper(), "")
            elif typ in ("M", "G", "B", "P"):
                memo = memo or bool(s)
                s = ""
            row[name] = s
        rows.append(row)
    if memo:
        notes.append("Memo (long text) fields are stored in a separate file and were left empty.")
    return rows


def _decode_file(path, limit=None):
    data = Path(path).read_bytes() if limit is None else _head(path, limit)
    return decode_bytes(data)


def read_text_table(path, notes):
    """Delimited (comma, semicolon, tab, pipe), whitespace-aligned or fixed-width text."""
    text = _decode_file(path)
    lines = [ln.rstrip("\r\n") for ln in text.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
    if not lines:
        raise ReadError("The file is empty.")
    sample = lines[:60]

    def analyse(split):
        """(columns, share of consistent lines, index of the first such line). Title lines above the table are
        not counted against the layout."""
        counts = [len(split(ln)) for ln in sample]
        cols = Counter(counts).most_common(1)[0][0]
        if cols < 2:
            return 0, 0.0, 0
        first = counts.index(cols)
        tail = counts[first:]
        share = sum(1 for c in tail if c == cols) / len(tail)
        return (cols, share, first) if share >= 0.8 else (0, 0.0, 0)

    best, best_key = (0, 0.0, 0, None, ""), None
    cands = [(f"{n}", ("delim", d), (lambda ln, d=d: next(csv.reader([ln], delimiter=d))))
             for n, d in (("comma", ","), ("semicolon", ";"), ("tab", "\t"), ("pipe", "|"))]
    cands.append(("aligned columns", ("ws", None), lambda ln: re.split(r"\s{2,}|\t", ln.strip())))
    cands.append(("whitespace", ("ws1", None), lambda ln: ln.split()))
    for rank, (name, spec, split) in enumerate(cands):
        cols, share, first = analyse(split)
        # most consistent layout wins; then the one with no title lines to skip; then the more specific separator
        key = (round(share, 2), -first, -rank)
        if cols and (best_key is None or key > best_key):
            best, best_key = (cols, share, first, spec, name), key
    if not best[3]:
        raise ReadError("Could not find columns in this text file (no consistent comma, semicolon, tab, pipe or "
                        "aligned-column layout).")
    kind, delim = best[3]
    lines = lines[best[2]:]
    if best[2]:
        notes.append(f"Skipped {best[2]} title line(s) above the column names.")
    if kind == "delim":
        grid = list(csv.reader(lines, delimiter=delim))
    elif kind == "ws":
        grid = [re.split(r"\s{2,}|\t", ln.strip()) for ln in lines]
    else:
        grid = [ln.split() for ln in lines]
    notes.append(f"Columns separated by: {best[4]}.")
    rows, notes = table_from_grid(grid, notes)
    # decimal comma ("1,5") in files that use semicolons or tabs
    if kind != "delim" or delim != ",":
        fixed = 0
        for r in rows:
            for k, v in r.items():
                if re.fullmatch(r"-?\d+,\d+", v):
                    r[k] = v.replace(",", ".")
                    fixed += 1
        if fixed:
            notes.append("Decimal commas were read as decimal points.")
    return rows


def _check_unpack(declared, packed, what):
    if declared > MAX_UNPACK_BYTES or (packed and declared / max(packed, 1) > MAX_RATIO and declared > 50 * 1024 ** 2):
        raise ReadError(f"{what} would unpack to {declared / 1024 ** 2:.0f} MB, which is too large or too "
                        "compressed to be safe. Unpack it yourself and import the data file.")


def _read_inner(name, data_stream_writer, notes, depth):
    """Write the inner data to a temp file (keeping its extension) and read it with the matching reader."""
    if depth >= 2:
        raise ReadError("Compressed files inside compressed files are not followed (2 levels at most).")
    suffix = "".join(Path(name).suffixes[-1:]) or ".txt"
    fd, tmp = tempfile.mkstemp(suffix=suffix, prefix="toolkit_import_")
    os.close(fd)
    try:
        written = data_stream_writer(tmp)
        _check_unpack(written, 0, "This file")
        res = _read(tmp, depth + 1)
        notes.extend(res.notes)
        return res.rows
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass


def _copy_limited(src, dst_path):
    total = 0
    with open(dst_path, "wb") as out:
        while True:
            chunk = src.read(1 << 20)
            if not chunk:
                break
            total += len(chunk)
            if total > MAX_UNPACK_BYTES:
                raise ReadError("Unpacking stopped: more than 4 GB.")
            out.write(chunk)
    return total


def read_single_compressed(path, notes, depth=0, opener=gzip.open):
    inner = Path(path).stem
    notes.append(f"Unpacked {Path(path).name}; reading {inner}.")

    def write(tmp):
        with opener(path, "rb") as src:
            return _copy_limited(src, tmp)
    return _read_inner(inner, write, notes, depth)


def read_zip(path, notes, depth=0):
    with zipfile.ZipFile(path) as z:
        infos = [i for i in z.infolist() if not i.is_dir() and not Path(i.filename).name.startswith(("._", "~$"))
                 and "__MACOSX" not in i.filename]
        _check_unpack(sum(i.file_size for i in infos), Path(path).stat().st_size, "This zip file")
        usable = [i for i in infos if EXT_KIND.get(Path(i.filename).suffix.lower()) not in (None, "pickle", "image")
                  or Path(i.filename).suffix.lower() in (".csv", ".tsv")]
        if not usable:
            raise ReadError("This zip file contains no file the importer can read: "
                            + ", ".join(Path(i.filename).name for i in infos[:6]))
        pick = max(usable, key=lambda i: i.file_size)
        if len(usable) > 1:
            notes.append(f"The zip holds {len(usable)} readable files; imported the largest ({pick.filename}). "
                         "Import the others one by one.")

        def write(tmp):
            with z.open(pick) as src:
                return _copy_limited(src, tmp)
        return _read_inner(pick.filename, write, notes, depth)


def read_tar(path, notes, depth=0):
    with tarfile.open(path) as t:
        members = [m for m in t.getmembers() if m.isfile() and EXT_KIND.get(Path(m.name).suffix.lower()) not in
                   (None, "pickle", "image")]
        if not members:
            raise ReadError("This archive contains no file the importer can read.")
        _check_unpack(sum(m.size for m in members), Path(path).stat().st_size, "This archive")
        pick = max(members, key=lambda m: m.size)
        if len(members) > 1:
            notes.append(f"The archive holds {len(members)} readable files; imported the largest ({pick.name}).")

        def write(tmp):
            return _copy_limited(t.extractfile(pick), tmp)
        return _read_inner(pick.name, write, notes, depth)


def _pandas_table(df, notes, what):
    if any(getattr(df.index, "names", [None])):
        df = df.reset_index()
    return [{str(c): _text(v) for c, v in zip(df.columns, row)} for row in df.itertuples(index=False, name=None)]


def read_stata(path, notes):
    import pandas as pd
    return _pandas_table(pd.read_stata(path, convert_categoricals=False), notes, "Stata")


def read_sas(path, notes):
    import pandas as pd
    df = pd.read_sas(path, encoding="latin-1")
    return _pandas_table(df, notes, "SAS")


def read_parquet(path, notes):
    _need("pyarrow", "pyarrow", "Parquet/Feather files")
    import pandas as pd
    return _pandas_table(pd.read_parquet(path) if Path(path).suffix.lower() == ".parquet" else pd.read_feather(path),
                         notes, "Parquet")


def read_spss(path, notes):
    pyreadstat = _need("pyreadstat", "pyreadstat", "SPSS .sav files")
    df, _meta = pyreadstat.read_sav(str(path))
    return _pandas_table(df, notes, "SPSS")


def read_npy(path, notes):
    import numpy as np
    obj = np.load(path, allow_pickle=False)                          # never unpickle
    arrays = {"array": obj} if not hasattr(obj, "files") else {k: obj[k] for k in obj.files}
    for name, a in arrays.items():
        if getattr(a, "ndim", 0) in (1, 2):
            if a.dtype.names:
                return [{n: _text(rec[n]) for n in a.dtype.names} for rec in a]
            a2 = a.reshape(-1, 1) if a.ndim == 1 else a
            if len(arrays) > 1:
                notes.append(f"Imported array '{name}' ({a2.shape[0]} rows x {a2.shape[1]} columns).")
            return [{f"col_{j + 1}": _text(v) for j, v in enumerate(row)} for row in a2]
    raise ReadError("No one- or two-dimensional array found in this NumPy file.")


_progress_cb = None
_cancel_cb = None
_save_images = False


class ReadCancelled(ReadError):
    """The person pressed Cancel while a long file was being read."""


def set_progress(cb, cancel=None, images=False):
    """Options for long readers (locus-card PDFs). cb(done, total) reports progress, cancel() returns True to stop,
    images=True also saves the pictures of the cards. They may be used from a worker thread. set_progress(None) resets."""
    global _progress_cb, _cancel_cb, _save_images
    _progress_cb, _cancel_cb, _save_images = cb, cancel, bool(images)


def read_pdf(path, notes):
    pypdf = _need("pypdf", "pypdf", "PDF files")
    # an open file object keeps pypdf from reading the whole file into memory (a path would: 1.5 GB PDFs freeze a PC)
    fh = open(str(path), "rb")
    try:
        return _read_pdf_open(path, notes, pypdf, fh)
    finally:
        fh.close()


def _read_pdf_open(path, notes, pypdf, fh):
    reader = pypdf.PdfReader(fh)
    if reader.is_encrypted:
        try:
            reader.decrypt("")
        except Exception:
            pass
        if reader.is_encrypted:
            raise ReadError("This PDF is password protected.")
    try:
        from engines import locus_cards
    except Exception:
        locus_cards = None
    if locus_cards is not None and locus_cards.looks_like_cards(reader):
        try:
            import pdfplumber  # noqa: F401
        except ImportError:
            raise NeedsPackage("pdfplumber", "Reading locus cards from PDFs")
        images_dir = None
        if _save_images:
            p = Path(path)
            try:
                from engines import user_data
                images_dir = user_data.images_folder(path)        # toolkit folder, one per imported file
            except Exception:
                images_dir = str(p.with_name(p.stem + "_images"))  # fall back: beside the PDF
        try:
            loci, baskets, cnotes = locus_cards.read_cards(str(path), progress=_progress_cb, images_dir=images_dir,
                                                           cancel=_cancel_cb)
        except locus_cards.Cancelled:
            raise ReadCancelled("Import cancelled.")
        notes.extend(cnotes)
        notes.append(f"Locus cards: {len(loci)} loci and {len(baskets)} baskets; one row per basket "
                     f"(a locus without baskets has one row of its own).")
        rows = locus_cards.cards_to_rows(loci, baskets)
        if not rows:
            raise ReadError("The PDF looks like locus cards but no card could be read.")
        base = Path(path).resolve().parent
        for r in rows:                      # absolute, so the row view finds the pictures wherever the toolkit runs from
            for col in ("plan_image", "photo_image"):
                if r.get(col):
                    r[col] = str(base / r[col])
        return rows
    try:
        fields = reader.get_fields() or {}
    except Exception:
        fields = {}
    filled = {k: _text((v.get("/V") if isinstance(v, dict) else v)) for k, v in fields.items()}
    filled = {k: v for k, v in filled.items() if v}
    if filled:
        notes.append(f"Fillable PDF form: {len(filled)} filled fields became one row.")
        return [filled]
    try:
        import pdfplumber
    except ImportError:
        raise NeedsPackage("pdfplumber", "Reading tables from PDFs")
    grids, chars, images = [], 0, 0
    with pdfplumber.open(str(path)) as pdf:
        for page in pdf.pages[:400]:
            chars += len((page.extract_text() or "").strip())
            images += len(page.images)
            for t in page.extract_tables() or []:
                if t and len(t) > 1:
                    grids.append(t)
            try:
                pdf.doc._cached_objs.clear()        # pdfminer keeps every object read; keep memory flat
            except Exception:
                pass
    if grids:
        return table_from_grid(_largest(grids, "PDF", notes), notes)[0]
    if chars < 50 and images:
        raise ReadError("This PDF is a scan (pictures of pages, no text). Reading it needs OCR and a check by eye, "
                        "which the importer does not do yet.")
    raise ReadError("This PDF has text but no table the importer can recognise.")


def read_excel_generic(path, notes):
    """Excel/ODS found inside a zip, or saved under the wrong extension: largest sheet, header row found by table_from_grid."""
    import pandas as pd
    ext = Path(path).suffix.lower()
    engine = "odf" if ext == ".ods" else ("pyxlsb" if ext == ".xlsb" else None)
    sheets = pd.read_excel(path, sheet_name=None, header=None, dtype=object, engine=engine)
    if not sheets:
        raise ReadError("This workbook has no sheets.")
    name = max(sheets, key=lambda n: sheets[n].size)
    if len(sheets) > 1:
        notes.append("Sheets: " + ", ".join(f"{n} ({len(d)} rows)" for n, d in sheets.items()) + f". Imported '{name}'.")
    return table_from_grid(sheets[name].where(sheets[name].notna(), "").values.tolist(), notes)[0]


_READERS = {
    "json": read_json, "jsonl": read_jsonl, "xml": read_xml, "html": read_html, "markdown": read_markdown,
    "docx": read_docx, "sqlite": read_sqlite, "dbf": read_dbf, "shapefile": read_dbf, "text": read_text_table,
    "stata": read_stata, "sas": read_sas, "parquet": read_parquet, "feather": read_parquet, "spss": read_spss,
    "npy": read_npy, "npz": read_npy, "pdf": read_pdf, "excel": read_excel_generic,
    "gzip": None, "bz2": None, "xz": None, "zip": None, "tar": None,                 # handled in _read (need depth)
}
REFUSED = {
    "pickle": "Pickle files are not opened: they can run code when loaded. Export the data from the program that made "
              "it as CSV, Excel or Parquet.",
    "olddoc": "Old binary Word (.doc) files are not supported. Open it in Word or LibreOffice and save it as .docx.",
    "hdf5": "HDF5 files are not supported yet. Export the table as CSV.",
    "matlab": "MATLAB .mat files are not supported yet. Export the table as CSV.",
    "image": "Pictures of tables need OCR plus a check by eye, which the importer does not do yet.",
    "odt": "OpenDocument text files are not supported yet. Save the document as .docx.",
    "pptx": "PowerPoint files are not read by this importer.",
}


def _read(path, depth=0):
    kind = detect(path)
    notes = []
    if kind in REFUSED:
        raise ReadError(REFUSED[kind])
    if kind in ("gzip", "bz2", "xz"):
        opener = {"gzip": gzip.open, "bz2": bz2.open, "xz": lzma.open}[kind]
        if str(path).lower().endswith((".tar.gz", ".tgz", ".tar.bz2", ".tar.xz")):
            return ReadResult(read_tar(path, notes, depth), notes, "tar")
        return ReadResult(read_single_compressed(path, notes, depth, opener), notes, kind)
    if kind == "zip":
        return ReadResult(read_zip(path, notes, depth), notes, kind)
    if kind == "tar":
        return ReadResult(read_tar(path, notes, depth), notes, kind)
    reader = _READERS.get(kind)
    if reader is None:
        raise ReadError(f"Unsupported file format: {Path(path).name}")
    try:
        rows = reader(path, notes)
    except ReadError:
        raise
    except (UnicodeError, ValueError, KeyError, OSError, ET.ParseError, zipfile.BadZipFile, sqlite3.Error,
            struct.error, tarfile.TarError, lzma.LZMAError, EOFError) as e:
        raise ReadError(f"Could not read this {kind} file: {e}")
    if not rows:
        raise ReadError(f"No data rows were found in this {kind} file.")
    return ReadResult(rows, notes, kind)


def read_table(path):
    """Read `path` into rows. Raises ReadError (message ready to show) when the file cannot be read."""
    return _read(str(path), 0)
