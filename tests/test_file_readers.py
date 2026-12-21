"""engines/file_readers: every format is created here, read back and checked. No tkinter needed.
Run: python tests/test_file_readers.py"""
import bz2, gzip, io, json, lzma, os, pickle, sqlite3, struct, sys, tarfile, tempfile, zipfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
from engines import file_readers as fr

tmp = tempfile.mkdtemp()
fails = []
def check(c, msg):
    print(("ok   " if c else "FAIL ") + msg)
    if not c: fails.append(msg)
def w(name, data, mode=None):
    mode = mode or ("w" if isinstance(data, str) else "wb")
    p = os.path.join(tmp, name)
    with open(p, mode, **({} if "b" in mode else {"encoding": "utf-8"})) as f: f.write(data)
    return p
def rd(p):
    try: return fr.read_table(p)
    except fr.ReadError as e: return e

# ---- json family
r = rd(w("a.json", json.dumps([{"id": "A1", "geo": {"lat": 1.5, "lon": 2.5}, "tags": ["x", "y"]}, {"id": "A2", "geo": {"lat": 3, "lon": 4}}])))
check(r.rows[0]["geo.lat"] == "1.5" and r.rows[0]["id"] == "A1" and len(r.rows) == 2, "json: nested objects flattened")
r = rd(w("b.json", json.dumps({"meta": {"n": 2}, "samples": [{"k": 1}, {"k": 2}]})))
check([x["k"] for x in r.rows] == ["1", "2"], "json: list of records found under a key")
r = rd(w("c.json", json.dumps({"Zr": [1, 2, 3], "Nb": [4, 5]})))
check(len(r.rows) == 3 and r.rows[2]["Nb"] == "", "json: columns as lists, ragged")
r = rd(w("d.json", json.dumps({"s1": {"v": 1}, "s2": {"v": 2}})))
check({x["key"] for x in r.rows} == {"s1", "s2"}, "json: records keyed by id")
gj = {"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {"name": "Pit 1"},
      "geometry": {"type": "Point", "coordinates": [35.1, 31.2, 400]}}]}
r = rd(w("e.geojson", json.dumps(gj)))
check(r.rows[0]["latitude"] == "31.2" and r.rows[0]["elevation"] == "400" and r.rows[0]["name"] == "Pit 1", "geojson points")
r = rd(w("f.jsonl", '{"a": 1}\n{"a": 2}\nnot json\n{"a": 3}\n'))
check(len(r.rows) == 3 and any("skipped" in n for n in r.notes), "jsonl: bad line skipped and reported")
r = rd(w("renamed.csv", json.dumps([{"a": 1}])))
check(fr.detect(os.path.join(tmp, "renamed.csv")) == "json" and r.rows[0]["a"] == "1", "wrong extension: JSON saved as .csv is recognised")

# ---- xml / gps
r = rd(w("g.xml", "<db><meta/><rec id='1'><Name>A</Name><Zr>10</Zr></rec><rec id='2'><Name>B</Name><Zr>20</Zr></rec></db>", "w"))
check(len(r.rows) == 2 and r.rows[1]["Zr"] == "20" and r.rows[0]["@id"] == "1", "xml: repeating records")
gpx = '<?xml version="1.0"?><gpx xmlns="http://www.topografix.com/GPX/1/1"><wpt lat="31.5" lon="35.2"><ele>120</ele><name>Trench A</name></wpt><trk><trkseg><trkpt lat="31.6" lon="35.3"><ele>121</ele></trkpt></trkseg></trk></gpx>'
r = rd(w("h.gpx", gpx, "w"))
check(len(r.rows) == 2 and r.rows[0]["name"] == "Trench A" and r.rows[1]["kind"] == "track point", "gpx: waypoints and track points")
kml = '<kml xmlns="http://www.opengis.net/kml/2.2"><Document><Placemark><name>Cave</name><Point><coordinates>35.2,31.5,10</coordinates></Point></Placemark></Document></kml>'
r = rd(w("i.kml", kml, "w"))
check(r.rows[0]["latitude"] == "31.5" and r.rows[0]["longitude"] == "35.2", "kml placemark")
check(isinstance(rd(w("bad.xml", "<a><b>", "w")), fr.ReadError), "broken xml gives a message, not a traceback")

# ---- html / markdown / docx
html = "<p>x</p><table><tr><td>t1</td><td>t2</td></tr><tr><td>u1</td><td>u2</td></tr></table><table><tr><th>ID</th><th>Zr</th></tr><tr><td>A</td><td>1</td></tr><tr><td>B</td><td>2</td></tr></table>"
r = rd(w("j.html", html, "w"))
check(len(r.rows) == 2 and r.rows[1]["Zr"] == "2" and any("largest" in n or "tables" in n for n in r.notes), "html: largest table, others reported")
r = rd(w("k.md", "Intro\n\n| ID | Zr |\n|----|----|\n| A | 1 |\n| B | 2 |\n", "w"))
check(len(r.rows) == 2 and r.rows[0]["ID"] == "A", "markdown table")
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
def cell(t): return f"<w:tc><w:p><w:r><w:t>{t}</w:t></w:r></w:p></w:tc>"
def tbl(rows): return "<w:tbl>" + "".join("<w:tr>" + "".join(cell(c) for c in r) + "</w:tr>" for r in rows) + "</w:tbl>"
doc = f'<w:document xmlns:w="{W}"><w:body><w:p><w:r><w:t>Recording sheet</w:t></w:r></w:p>{tbl([["Context", "Taxon", "Element"], ["101", "Ovis", "humerus"]])}{tbl([["Context", "Taxon", "Element"], ["102", "Bos", "femur"], ["103", "Sus", "tibia"]])}</w:body></w:document>'
p = os.path.join(tmp, "l.docx")
with zipfile.ZipFile(p, "w") as z: z.writestr("word/document.xml", doc); z.writestr("[Content_Types].xml", "<x/>")
r = rd(p)
check(len(r.rows) == 3 and r.rows[2]["Element"] == "tibia" and any("joined" in n for n in r.notes), "docx: two tables with the same columns joined")
p = os.path.join(tmp, "m.docx")
with zipfile.ZipFile(p, "w") as z: z.writestr("word/document.xml", f'<w:document xmlns:w="{W}"><w:body><w:p/></w:body></w:document>')
check(isinstance(rd(p), fr.ReadError), "docx without tables: clear message")

# ---- sqlite / dbf / shapefile
p = os.path.join(tmp, "n.sqlite"); con = sqlite3.connect(p)
con.execute("create table big(a,b)"); con.executemany("insert into big values(?,?)", [(i, i * 2) for i in range(5)])
con.execute("create table small(x)"); con.execute("insert into small values(1)"); con.commit(); con.close()
r = rd(p)
check(len(r.rows) == 5 and r.rows[4]["b"] == "8" and any("small" in n for n in r.notes), "sqlite: largest table, others listed")

def make_dbf(path, fields, records, codepage=0x03):
    hl = 32 + 32 * len(fields) + 1; rl = 1 + sum(f[2] for f in fields)
    h = bytearray(32); h[0] = 3; h[4:8] = struct.pack("<I", len(records)); h[8:10] = struct.pack("<H", hl); h[10:12] = struct.pack("<H", rl); h[29] = codepage
    out = bytes(h)
    for name, typ, ln, dec in fields:
        d = bytearray(32); d[:len(name)] = name.encode(); d[11] = ord(typ); d[16] = ln; d[17] = dec; out += bytes(d)
    out += b"\r"
    for rec in records:
        out += b" " + b"".join((str(v).encode("cp1252")).ljust(f[2]) if f[1] == "C" else str(v).rjust(f[2]).encode() for f, v in zip(fields, rec))
    out += b"\x1a"; open(path, "wb").write(out)
flds = [("CONTEXT", "C", 8, 0), ("TAXON", "C", 12, 0), ("LENGTH", "N", 8, 2), ("DATE", "D", 8, 0)]
make_dbf(os.path.join(tmp, "o.dbf"), flds, [("C101", "Ovis árias", "41.20", "20200131"), ("C102", "Bos", "55.00", "20200201")])
r = rd(os.path.join(tmp, "o.dbf"))
check(len(r.rows) == 2 and r.rows[0]["TAXON"] == "Ovis árias" and r.rows[0]["LENGTH"] == "41.20" and r.rows[0]["DATE"] == "2020-01-31", "dbf: text (accents), numbers, dates")
make_dbf(os.path.join(tmp, "map.dbf"), flds[:2], [("P1", "pit")]); open(os.path.join(tmp, "map.shp"), "wb").write(b"\x00" * 100)
r = rd(os.path.join(tmp, "map.shp"))
check(r.rows[0]["CONTEXT"] == "P1" and any("geometry was not" in n for n in r.notes), "shapefile: attribute table read, geometry skipped (said so)")
open(os.path.join(tmp, "lonely.shp"), "wb").write(b"\x00" * 100)
check(isinstance(rd(os.path.join(tmp, "lonely.shp")), fr.ReadError), "shapefile without .dbf: clear message")

# ---- text tables
r = rd(w("p.dat", "Sample;Zr;Nb\nA;1,5;2,5\nB;3,0;4,5\n", "w"))
check(r.rows[0]["Zr"] == "1.5" and any("Decimal commas" in n for n in r.notes), "text: semicolons + decimal commas")
r = rd(w("q.prn", "Excavation 2020 season\nrun by team A\n\nID   Zr   Nb\nA    10   20\nB    30   40\n", "w"))
check(len(r.rows) == 2 and r.rows[1]["Nb"] == "40" and any("title line" in n for n in r.notes), "text: whitespace columns with title lines above the header")
r = rd(w("r.psv", "a|b|c\n1|2|3\n4|5|6\n", "w"))
check(r.rows[1]["c"] == "6", "text: pipe separated")
r = rd(w("s.asc", "ID  Taxon name   Count\nA1  Ovis aries   4\nA2  Bos taurus   7\n", "w"))
check(r.rows[0]["Taxon name"] == "Ovis aries", "text: columns aligned with 2+ spaces keep spaces inside values")
r = rd(w("t.tab", "a\tb\n1\t2\n".encode("utf-16"), ))
check(r.rows[0]["b"] == "2", "text: UTF-16 with BOM")
check(isinstance(rd(w("u.dat", "just a sentence\nanother one\n", "w")), fr.ReadError), "text without columns: clear message")

# ---- compressed
csv_text = "ID,Zr\nA,1\nB,2\n"
r = rd(w("v.csv.gz", gzip.compress(csv_text.encode())))
check(len(r.rows) == 2 and r.kind == "gzip", "gzip: inner csv read")
check(len(rd(w("w.json.bz2", bz2.compress(json.dumps([{"a": 1}]).encode()))).rows) == 1, "bz2: inner json read")
check(len(rd(w("x.txt.xz", lzma.compress("a b\n1 2\n3 4\n".encode()))).rows) == 2, "xz: inner whitespace table read")
p = os.path.join(tmp, "y.zip")
with zipfile.ZipFile(p, "w") as z: z.writestr("small.csv", "a,b\n1,2\n"); z.writestr("big.csv", "a,b\n" + "1,2\n" * 50); z.writestr("notes.png", b"x")
r = rd(p)
check(len(r.rows) == 50 and any("big.csv" in n for n in r.notes), "zip: largest readable file imported, others named")
p = os.path.join(tmp, "z.tar.gz")
with tarfile.open(p, "w:gz") as t:
    data = csv_text.encode(); ti = tarfile.TarInfo("d.csv"); ti.size = len(data); t.addfile(ti, io.BytesIO(data))
check(len(rd(p).rows) == 2, "tar.gz: member read without unpacking the whole archive")
p = os.path.join(tmp, "bomb.zip")
with zipfile.ZipFile(p, "w", zipfile.ZIP_DEFLATED) as z: z.writestr("zeros.csv", b"0" * (150 * 1024 ** 2))
r = rd(p)
check(isinstance(r, fr.ReadError) and "too large or too compressed" in str(r), "zip bomb refused before unpacking")

# ---- excel inside a zip, and under the wrong name
import pandas as pd
df = pd.DataFrame({"ID": ["A", "B"], "Zr": [1, 2]})
xp = os.path.join(tmp, "book.xlsx"); df.to_excel(xp, index=False)
p = os.path.join(tmp, "xl.zip")
with zipfile.ZipFile(p, "w") as z: z.write(xp, "book.xlsx")
check(len(rd(p).rows) == 2, "excel inside a zip")
os.replace(xp, os.path.join(tmp, "mislabeled.dat"))
check(fr.detect(os.path.join(tmp, "mislabeled.dat")) == "excel", "excel saved under another extension is recognised by content")

# ---- statistics packages / arrays
df.to_stata(os.path.join(tmp, "s.dta"), write_index=False)
check(rd(os.path.join(tmp, "s.dta")).rows[1]["Zr"] == "2", "stata .dta")
import numpy as np
np.save(os.path.join(tmp, "arr.npy"), np.arange(6).reshape(3, 2))
check(len(rd(os.path.join(tmp, "arr.npy")).rows) == 3, "numpy .npy")
r = rd(w("pq.parquet", b"PAR1"))
check(isinstance(r, (fr.ReadError, fr.ReadResult)), "parquet: reads, or says which package to install")
try:
    import pyarrow  # noqa
except ImportError:
    check("pip install pyarrow" in str(r), "parquet without pyarrow: tells the user the exact pip command")

# ---- refusals
check("run code" in str(rd(w("pk.pkl", pickle.dumps({"a": 1})))), "pickle refused, reason given")
check(isinstance(rd(w("old.doc", b"\xd0\xcf\x11\xe0" + b"\x00" * 600)), fr.ReadError), "old .doc refused with advice")
check("OCR" in str(rd(w("pic.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * 50))), "photo of a table: honest about needing OCR")
check(not fr.supports(os.path.join(tmp, "pk.pkl")), "supports(): pickle is not importable")
check(isinstance(rd(w("empty.json", "[]", "w")), fr.ReadError), "empty file gives a message")

# ---- table_from_grid
rows, notes = fr.table_from_grid([["Report", "", ""], ["", "", ""], ["ID", "Zr", "Zr"], ["A", 1, 2], ["B", 3, 4]])
check(list(rows[0]) == ["ID", "Zr", "Zr_2"] and len(rows) == 2, "grid: title skipped, duplicate header renamed")
rows, _ = fr.table_from_grid([["a", "", "b"], [1, "", 2]])
check(list(rows[0]) == ["a", "b"], "grid: empty column dropped")

# ---- PDF (needs pypdf, pdfplumber, reportlab)
try:
    import pypdf, pdfplumber
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle
    from reportlab.lib import colors
    c = canvas.Canvas(os.path.join(tmp, "form.pdf"), pagesize=A4); c.acroForm.textfield(name="context", value="C-101", x=72, y=700, width=200, height=20)
    c.acroForm.textfield(name="taxon", value="Ovis aries", x=72, y=650, width=200, height=20); c.showPage(); c.save()
    r = rd(os.path.join(tmp, "form.pdf"))
    check(r.rows[0] == {"context": "C-101", "taxon": "Ovis aries"}, "pdf: fillable form -> one row")
    t = Table([["ID", "Taxon", "NISP"], ["A", "Ovis", "4"], ["B", "Bos", "7"]]); t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 1, colors.black)]))
    SimpleDocTemplate(os.path.join(tmp, "table.pdf")).build([t])
    r = rd(os.path.join(tmp, "table.pdf"))
    check(len(r.rows) == 2 and r.rows[1]["NISP"] == "7", "pdf: text table with grid lines")
    from PIL import Image
    Image.new("RGB", (800, 1000), "white").save(os.path.join(tmp, "scan.pdf"), "PDF")
    r = rd(os.path.join(tmp, "scan.pdf"))
    check(isinstance(r, fr.ReadError) and "scan" in str(r), "pdf: scanned page -> honest message, no fake data")
except ImportError as e:
    print("SKIP pdf tests:", e)

print("ALL OK" if not fails else "FAILED %d" % len(fails)); sys.exit(1 if fails else 0)
