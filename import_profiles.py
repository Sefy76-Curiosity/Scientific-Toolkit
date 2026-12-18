"""
Import profiles for the Scientific Toolkit.

Three small, independent helpers used by the file importer (ui/left_panel.py):

  pick_header_row(rows)       finds the real header when a sheet starts with a row of group labels
                              ("excavation information", "measurements", ...) above the column names.
  detect_profile(columns)     recognises a kind of dataset (currently zooarchaeology) from its column names.
  apply_profile(row, prof)    renames columns to the names the suites read (animal -> taxon, ...) and
                              reports which columns must NOT be treated as chemistry (osteometric codes
                              such as MS, GL, Bd that look like element symbols or mineral properties).
  harmonise_labels(rows, cols)  merges spellings of the same label that differ only in case or spacing
                              ("Tibiotarsus"/"tibiotarsus", "cervical  vertebrae"), keeping the spelling
                              used most often. Nothing else is changed: typos are never "corrected".

All mapping lives in config/import_profiles.json. Nothing here invents data.
"""
import json
import re
from collections import Counter
from pathlib import Path

_CONFIG_PATHS = (Path("config/import_profiles.json"),
                 Path(__file__).resolve().parent / "config" / "import_profiles.json")


def _load_profiles():
    for p in _CONFIG_PATHS:
        try:
            if p.exists():
                with open(p, "r", encoding="utf-8") as fh:
                    return json.load(fh).get("profiles", {})
        except Exception as e:
            print(f"⚠️ import_profiles: could not read {p}: {e}")
    return {}


def _key(name):
    return re.sub(r"\s+", " ", str(name).strip().lower())


def _filled(cell):
    return cell is not None and str(cell).strip() != "" and str(cell).strip().lower() != "nan"


# ---------------------------------------------------------------------------
# Header row
# ---------------------------------------------------------------------------
def pick_header_row(rows, max_scan=3):
    """rows: list of lists of cell values (first few rows of the sheet, header=None).
    Returns the index of the real header row.

    A row is a *group-label row* when it is sparse (fewer than half as many filled cells as the
    next row), contains no numbers, and the next row is densely filled with text. Ordinary files
    (header on the first row) return 0."""
    if not rows:
        return 0
    idx = 0
    for i in range(min(max_scan, len(rows) - 1)):
        cur, nxt = rows[i], rows[i + 1]
        n_cur = sum(_filled(c) for c in cur)
        n_nxt = sum(_filled(c) for c in nxt)
        if n_cur == 0:                       # blank leading row
            idx = i + 1
            continue
        if n_nxt == 0:
            break
        has_number = any(_is_number(c) for c in cur if _filled(c))
        next_is_text = sum(1 for c in nxt if _filled(c) and not _is_number(c)) >= 0.8 * n_nxt
        if n_cur < 0.5 * n_nxt and not has_number and next_is_text and n_nxt >= 4:
            idx = i + 1
            continue
        break
    return idx


def _is_number(v):
    try:
        float(str(v).replace(",", ""))
        return True
    except ValueError:
        return False


def skip_group_row_csv(text, delimiter=","):
    """CSV text -> same text with a leading group-label row removed (if there is one)."""
    import csv
    import io
    lines = text.splitlines(keepends=True)
    head = []
    for i, row in enumerate(csv.reader(io.StringIO("".join(lines[:5])), delimiter=delimiter)):
        head.append(row)
        if i >= 3:
            break
    k = pick_header_row(head)
    if k <= 0:
        return text
    # csv rows may span several physical lines only inside quotes; group-label rows never do.
    return "".join(lines[k:])


# ---------------------------------------------------------------------------
# Profiles
# ---------------------------------------------------------------------------
def detect_profile(columns):
    """columns: iterable of column names -> profile name (str) or None."""
    cols = {_key(c) for c in columns if c}
    for name, prof in _load_profiles().items():
        d = prof.get("detect", {})
        if not (cols & {_key(x) for x in d.get("taxon_like", [])}):
            continue
        if not (cols & {_key(x) for x in d.get("element_like", [])}):
            continue
        if len(cols & {_key(x) for x in d.get("support", [])}) >= d.get("min_support", 2):
            return name
    return None


def apply_profile(row, profile_name):
    """Rename columns of one row dict per the profile.
    Returns (new_row, protected_keys) where protected_keys are the column names (after renaming)
    that the chemistry mapper / unit standardiser must leave alone."""
    prof = _load_profiles().get(profile_name)
    if not prof:
        return row, set()
    aliases = {_key(k): v for k, v in prof.get("aliases", {}).items()}
    protected_src = {_key(c) for c in prof.get("protected_columns", [])}
    out, protected = {}, set()
    for k, v in row.items():
        if k is None:
            continue
        kk = _key(k)
        if kk in aliases:
            new = aliases[kk]
            if new in out and str(out[new]).strip():      # never overwrite a native column
                new = str(k).strip()
            protected.add(new)
        else:
            new = str(k).strip() if isinstance(k, str) else k
            if kk in protected_src:
                protected.add(new)
        out[new] = v
    # canonical names that already exist natively are also protected (taxon, element, side, ...)
    for k in list(out):
        if _key(k) in {_key(x) for x in prof.get("detect", {}).get("support", [])} | \
                      {_key(x) for x in prof.get("detect", {}).get("taxon_like", [])} | \
                      {_key(x) for x in prof.get("detect", {}).get("element_like", [])}:
            protected.add(k)
    return out, protected


def label_columns(profile_name):
    prof = _load_profiles().get(profile_name, {})
    return list(prof.get("harmonise_labels", []))


def harmonise_labels(rows, columns):
    """Merge spellings that differ only by case/whitespace, in place. Returns {column: n_merged}."""
    report = {}
    for col in columns:
        groups = {}
        for r in rows:
            v = r.get(col)
            if isinstance(v, str) and v.strip():
                groups.setdefault(_key(v), Counter())[re.sub(r"\s+", " ", v.strip())] += 1
        pick = {}
        merged = 0
        for k, cnt in groups.items():
            best = max(cnt.items(), key=lambda kv: (kv[1], -len(kv[0])))[0]
            pick[k] = best
            merged += len(cnt) - 1
        for r in rows:
            v = r.get(col)
            if isinstance(v, str) and v.strip():
                r[col] = pick[_key(v)]
        if merged:
            report[col] = merged
    return report


# ---------------------------------------------------------------------------
# Suggested merges (never applied without the user's decision)
# ---------------------------------------------------------------------------
_THESAURUS_CACHE = {}


def _thesaurus():
    """Synonym -> standard name for taxa and elements, from the zooarchaeology database that ships
    with the toolkit (config/zooarch_database.json.gz, the same one the suite uses)."""
    if "t" in _THESAURUS_CACHE:
        return _THESAURUS_CACHE["t"]
    out = {"taxon": {}, "element": {}}
    try:
        import gzip
        for base in (Path("config"), Path(__file__).resolve().parent / "config"):
            f = base / "zooarch_database.json.gz"
            if f.exists():
                with gzip.open(f, "rt", encoding="utf-8") as fh:
                    th = json.load(fh).get("thesaurus", {})
                for kind in ("taxon", "element"):
                    amb = set()
                    for std, syns in (th.get(kind) or {}).items():
                        for syn in list(syns) + [std]:
                            k = _key(syn)
                            if k in out[kind] and out[kind][k] != std:
                                amb.add(k)          # ambiguous synonym: never suggest it
                            out[kind][k] = std
                    for k in amb:
                        out[kind].pop(k, None)
                break
    except Exception as e:
        print(f"⚠️ import_profiles: thesaurus unavailable: {e}")
    _THESAURUS_CACHE["t"] = out
    return out


def _tokens(v):
    return re.findall(r"[a-z0-9]+|[+/]", str(v).lower())


def _same_label(a, b, tok_counts=None):
    """True when two labels differ only by case, spacing, a plural ending, or a rare misspelling
    of a common word (at most one tenth as frequent in the file). Different word order, extra or
    missing words, numerals ('phalanx I' / 'phalanx II'), '+' vs no '+', and two well-used words
    ('metacarpal' / 'metatarsal') are never treated as the same label."""
    import difflib
    tok_counts = tok_counts or {}
    ta, tb = _tokens(a), _tokens(b)
    if len(ta) != len(tb) or not ta:
        return False
    diff = 0
    for x, y in zip(ta, tb):
        if x == y:
            continue
        if len(x) < 5 or len(y) < 5 or not (x.isalpha() and y.isalpha()):
            return False
        if difflib.SequenceMatcher(None, x, y).ratio() < 0.8:
            return False
        plural = (x.startswith(y) or y.startswith(x)) and abs(len(x) - len(y)) <= 2
        cx, cy = tok_counts.get(x, 1), tok_counts.get(y, 1)
        if not plural and min(cx, cy) > 0.1 * max(cx, cy):
            return False
        diff += 1
    return diff <= 1 or len(ta) <= 3


def suggest_label_merges(rows, columns):
    """Find spellings of the same label that probably belong together. Returns a list of groups:
        {"column", "variants": [(spelling, count), ...], "suggested": str, "reason": str}
    Two sources, each shown to the user with its reason:
      * spellings inside the file that differ only by spacing/case or one typo or plural in a word
        ('Proximal' / 'Priximal', 'vertebra' / 'vertebrae'); different words, numerals or word
        order are never grouped;
      * an anatomical name or species that is a listed synonym of a standard name in the toolkit's
        zooarchaeology thesaurus (e.g. 'radio' -> 'radius'). Broader ranks and 'a/b' labels such as
        'ovis/capra' are never suggested.
    Nothing is changed here."""
    th = _thesaurus()
    groups = []
    for col in columns:
        counts = Counter(str(r[col]).strip() for r in rows
                         if isinstance(r.get(col), str) and str(r.get(col)).strip())
        vals = sorted(counts, key=lambda v: (-counts[v], v))
        tok_counts = Counter()
        for v, n in counts.items():
            for t in set(_tokens(v)):
                tok_counts[t] += n
        used = set()
        for i, a in enumerate(vals):
            if a in used:
                continue
            cluster = [a] + [b for b in vals[i + 1:] if b not in used and _same_label(a, b, tok_counts)]
            if len(cluster) > 1:
                used.update(cluster)
                groups.append({"column": col, "variants": [(v, counts[v]) for v in cluster],
                               "suggested": cluster[0],
                               "reason": "same label, spelled differently in this file"})
        kind = col if col in th else None
        if kind:
            already = {v for g in groups if g["column"] == col for v, _ in g["variants"]}
            for v in vals:
                if v in already:
                    continue
                std = th[kind].get(_key(v))
                if not std or _key(std) == _key(v):
                    continue
                if kind == "taxon" and ("/" in v or len(std.split()) < 2):
                    continue
                groups.append({"column": col, "variants": [(v, counts[v])], "suggested": std,
                               "reason": "listed synonym in the toolkit's zooarchaeology thesaurus"})
    return groups


def apply_label_merges(rows, decisions):
    """decisions: list of (column, [spellings to replace], final spelling). Returns rows changed."""
    changed = 0
    for col, olds, new in decisions:
        olds = set(olds)
        for r in rows:
            if r.get(col) in olds and r.get(col) != new:
                r[col] = new
                changed += 1
    return changed


# ----------------------------------------------------------------------
# Linking specimens to a context lookup sheet, and a database QA report
# (a zooarchaeology workbook often has a second sheet that lists
#  area / locus / basket - the "context table" next to the "specimen table")
# ----------------------------------------------------------------------
_DERIVED = ("Area_Letter", "Area_Lookup", "Area_Final", "Context_Link")


def _num_key(v):
    """'469.0' / 469.0 / ' 469 ' -> '469'; blanks and NaN -> ''."""
    s = str(v).strip() if v is not None else ""
    if s.lower() in ("", "nan", "none"):
        return ""
    try:
        f = float(s)
        if f == int(f):
            return str(int(f))
    except (ValueError, OverflowError):
        pass
    return s


def _area_letter(v):
    """'A 9999/25' -> 'A'; a single letter -> that letter; anything else -> ''."""
    m = re.match(r"^\s*([A-Za-z])(?:\s+\d.*)?\s*$", str(v or ""))
    return m.group(1).upper() if m else ""


def _find_key(row_or_keys, names):
    keys = row_or_keys if not isinstance(row_or_keys, dict) else row_or_keys.keys()
    low = {str(k).strip().lower(): k for k in keys}
    for n in names:
        if n in low:
            return low[n]
    return None


def read_context_lookup(path, engine=None):
    """Look for a sheet other than the first that holds area + locus + basket/bag columns.
    Returns a list of dicts {area, locus, basket} (as strings) or None."""
    try:
        import pandas as pd
        xl = pd.ExcelFile(path, engine=engine)
    except Exception:
        return None
    for name in xl.sheet_names[1:]:
        try:
            raw = xl.parse(name, header=None, dtype=object)
            if raw.empty:
                continue
            h = pick_header_row(raw.head(4).values.tolist())
            df = xl.parse(name, header=h, dtype=object)
        except Exception:
            continue
        cols = {str(c).strip().lower(): c for c in df.columns}
        loc = next((cols[n] for n in ("locus", "loci") if n in cols), None)
        bas = next((cols[n] for n in ("basket", "bag", "bags", "baskets") if n in cols), None)
        are = next((cols[n] for n in ("area",) if n in cols), None)
        if loc is None or bas is None or are is None:
            continue
        out = []
        for _, r in df.iterrows():
            out.append({"area": "" if pd.isna(r[are]) else str(r[are]).strip(),
                        "locus": "" if pd.isna(r[loc]) else _num_key(r[loc]),
                        "basket": "" if pd.isna(r[bas]) else _num_key(r[bas])})
        return out
    return None


def link_context(rows, lookup):
    """Add Area_Letter, Area_Lookup, Area_Final and Context_Link to every row.
    Never overwrites existing columns and never guesses: an area that the sheet and the lookup
    disagree about is left blank in Area_Final and reported. Returns a Counter of statuses."""
    status = Counter()
    table, no_key = {}, 0
    for r in lookup or []:
        if r["locus"] and r["basket"]:
            table.setdefault((r["locus"], r["basket"]), set()).add(r["area"])
        else:
            no_key += 1
    for row in rows:
        kl = _find_key(row, ("locus", "loci"))
        kb = _find_key(row, ("bag", "basket"))
        ka = _find_key(row, ("area",))
        loc = _num_key(row.get(kl)) if kl else ""
        bag = _num_key(row.get(kb)) if kb else ""
        letter = _area_letter(row.get(ka)) if ka else ""
        row["Area_Letter"] = letter
        row["Area_Lookup"] = ""
        if not loc or not bag:
            row["Area_Final"] = letter
            st = "MISSING LOCUS OR BASKET"
        elif (loc, bag) not in table:
            row["Area_Final"] = letter
            st = "NOT IN LOOKUP SHEET"
        else:
            areas = {a for a in table[(loc, bag)] if re.fullmatch(r"[A-Za-z]", a or "")}
            if len(areas) == 1:
                a = next(iter(areas)).upper()
                row["Area_Lookup"] = a
                if letter and letter != a:
                    row["Area_Final"] = ""
                    st = "AREA CONFLICT"
                else:
                    row["Area_Final"] = a
                    st = "LINKED" if letter else "LINKED (LOOKUP ONLY)"
            elif len(areas) > 1:
                row["Area_Final"] = ""
                st = "AREA CONFLICT"
            else:
                row["Area_Final"] = letter
                st = "IN LOOKUP, NO AREA GIVEN"
        row["Context_Link"] = st
        status[st] += 1
    status["_lookup_rows_without_locus_or_basket"] = no_key
    return status


def qa_report(rows):
    """Plain-language checks on a specimen table: missing keys, repeated records, empty taxon.
    Reports only - it never deletes or changes anything. Returns a list of text lines."""
    n = len(rows)
    lines = [f"Database check: {n} specimen record(s)"]
    if not n:
        return lines
    kl = _find_key(rows[0], ("locus", "loci")) or next((k for r in rows for k in r if str(k).lower() in ("locus", "loci")), None)
    kb = next((k for r in rows for k in r if str(k).lower() in ("bag", "basket")), None)
    if kl and kb:
        miss = sum(1 for r in rows if not _num_key(r.get(kl)) or not _num_key(r.get(kb)))
        lines.append(f"  - {miss} record(s) have no locus or no basket/bag number")
    tx = next((k for r in rows for k in r if str(k).lower() == "taxon"), None)
    if tx:
        lines.append(f"  - {sum(1 for r in rows if not str(r.get(tx, '')).strip())} record(s) have no taxon")
    sig = Counter()
    for r in rows:
        sig[tuple(sorted((k, str(v)) for k, v in r.items()
                         if k != "Sample_ID" and k not in _DERIVED and str(v).strip() != ""))] += 1
    groups = [c for c in sig.values() if c > 1]
    if groups:
        lines.append(f"  - {sum(groups)} record(s) fall in {len(groups)} group(s) of identical records "
                     f"({sum(groups) - len(groups)} extra copies beyond the first of each group). "
                     f"Identical rows can be genuine separate fragments; check them against the bags before removing any.")
    else:
        lines.append("  - no identical records")
    link = Counter(r.get("Context_Link") for r in rows if r.get("Context_Link"))
    if link:
        for k, v in link.most_common():
            lines.append(f"  - context link: {k}: {v}")
    return lines
