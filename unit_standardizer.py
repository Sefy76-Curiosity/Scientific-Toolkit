"""
unit_standardizer.py - one shared place for concentration units in imported data.

Every import path (CSV, plugins such as the PetDB importer) can pass its rows through
standardize_rows(). For each value whose unit is known it

  * converts it EXACTLY (powers of ten, done in decimal arithmetic) to the unit of the
    toolkit's standard column:  oxides -> wt%  (SiO2_wt),  elements -> ppm (Cu_ppm),
    C N S H O -> wt% (C_pct);
  * writes it under that standard column name, so "Cu (ppb)", "Cu_ppb", "Cu wt%" and
    "Cu_ppm" all end up in ONE column;
  * merges duplicates: the same analyte given twice with the same value is kept once; with
    different values the first is kept and the clash is reported.

Where a unit comes from (first found wins):
  1. the column name:      "Cu (ppb)", "Cu [ppm]", "Cu_ppb", "SiO2 wt%", "SiO2_wt"
  2. a companion column:   "Cu unit" = "ppb"  (one per row, so units may differ row by row)
  3. the `units` argument: {"Cu": "ppb"}

A column without ANY unit information is left exactly as it is: nothing is guessed.
A unit that is not an exact mass fraction (mol%, vol%, per mil, ratios, counts, ...) is never
converted; the value stays in its own column and is reported.
A bare "%" is read as wt% (the PetDB service writes both spellings); this is reported.

No third-party packages are needed.
"""
import re
from decimal import Decimal

ENABLED = True

# ---------------------------------------------------------------- conversion table
# The tables live in config/unit_conversions.json (editable, like chemical_elements.json).
# The same content is built in as a fallback, so the module also works without the file.
#   mass_fraction_exponent : unit -> e, where fraction of mass = value * 10**e
#   assumed_wt_percent     : spellings read as wt% by assumption (reported)
#   not_convertible        : recognised units that are NOT mass fractions (never converted)
#   target_exponent        : unit of the standard column per kind (oxide / element / bulk_element)
_DEFAULT_TABLE = {
    "mass_fraction_exponent": {
        "ppm": -6, "ppmw": -6, "ug/g": -6, "mg/kg": -6, "g/t": -6, "gt": -6, "g/tonne": -6, "gpt": -6,
        "ppb": -9, "ng/g": -9, "ug/kg": -9,
        "ppt": -12, "pg/g": -12, "ng/kg": -12,
        "wt%": -2, "wt": -2, "pct": -2, "percent": -2, "mass%": -2, "%m/m": -2, "%w/w": -2,
        "w/w%": -2, "wtpct": -2, "%": -2,
        "mg/g": -3, "g/kg": -3,
        "g/g": 0},
    "assumed_wt_percent": ["%"],
    "not_convertible": {
        "mol%": "mol%", "mole%": "mol%", "at%": "mol%", "atomic%": "mol%", "mol": "mol%",
        "vol%": "vol%", "v/v": "vol%", "vol": "vol%",
        "permil": "per mil", "per mil": "per mil", "permille": "per mil", "\u2030": "per mil",
        "ratio": "ratio", "cps": "counts", "counts": "counts"},
    "target": {"oxide": {"suffix": "_wt", "exponent": -2},
               "bulk_element": {"suffix": "_pct", "exponent": -2},
               "element": {"suffix": "_ppm", "exponent": -6}},
    "bulk_elements": ["C", "N", "S", "H", "O"],
    "oxides": ["SiO2", "TiO2", "Al2O3", "Fe2O3", "FeO", "MnO", "MgO", "CaO", "Na2O", "K2O", "P2O5",
               "Cr2O3", "NiO", "BaO", "SrO", "ZrO2", "H2O", "CO2", "SO3", "LOI"],
    "oxide_aliases": {
        "fe2o3t": "Fe2O3_T", "fe2o3(t)": "Fe2O3_T", "fe2o3_t": "Fe2O3_T", "fe2o3tot": "Fe2O3_T",
        "fe2o3total": "Fe2O3_T", "fe2o3*": "Fe2O3_T", "totalfe2o3": "Fe2O3_T",
        "feot": "FeO_T", "feo(t)": "FeO_T", "feo_t": "FeO_T", "feototal": "FeO_T", "feo*": "FeO_T",
        "totalfeo": "FeO_T"},
    "elements": ("H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Sc Ti V Cr Mn Fe Co Ni Cu Zn Ga Ge "
                 "As Se Br Kr Rb Sr Y Zr Nb Mo Tc Ru Rh Pd Ag Cd In Sn Sb Te I Xe Cs Ba La Ce Pr Nd Pm Sm "
                 "Eu Gd Tb Dy Ho Er Tm Yb Lu Hf Ta W Re Os Ir Pt Au Hg Tl Pb Bi Po At Rn Fr Ra Ac Th Pa U").split(),
}


def _load_table():
    """Built-in table, replaced key by key with config/unit_conversions.json when it is valid."""
    import json
    from pathlib import Path
    table = {k: (dict(v) if isinstance(v, dict) else list(v)) for k, v in _DEFAULT_TABLE.items()}
    path = Path(__file__).resolve().parent / "config" / "unit_conversions.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        for key in table:
            if key in data and type(data[key]) is type(table[key]):
                table[key] = data[key]
    except (OSError, ValueError):
        pass
    return table


_TABLE = _load_table()
_MASS_EXP = {k: int(v) for k, v in _TABLE["mass_fraction_exponent"].items()}
_ASSUMED_WT = set(_TABLE["assumed_wt_percent"])
_NON_MASS = dict(_TABLE["not_convertible"])
_PCT_ELEMENTS = set(_TABLE["bulk_elements"])
_ELEMENT_BY_LOWER = {e.lower(): e for e in _TABLE["elements"]}
_OXIDE_BY_KEY = {o.lower(): o for o in _TABLE["oxides"]}
_OXIDE_BY_KEY.update({k.lower(): v for k, v in _TABLE["oxide_aliases"].items()})
_TARGET = _TABLE["target"]


def _norm_unit(text):
    s = str(text).strip().lower()
    s = s.replace("µ", "u").replace("μ", "u")        # micro signs
    s = re.sub(r"[\s.]+", "", s)
    return s


def parse_unit(text):
    """('mass', exponent) | ('other', label) | ('unknown', text)."""
    if text is None or str(text).strip() == "":
        return ("unknown", "")
    n = _norm_unit(text)
    if n in _MASS_EXP:
        return ("mass", _MASS_EXP[n])
    if n in _NON_MASS:
        return ("other", _NON_MASS[n])
    return ("unknown", str(text).strip())


def scale(value, e_from, e_to):
    """value * 10**(e_from - e_to), exact decimal shift."""
    d = e_from - e_to
    if d == 0:
        return float(value)
    return float(Decimal(repr(float(value))).scaleb(d))


def convert(value, unit_from, unit_to):
    """Exact conversion between mass-fraction units. None if either unit is not one."""
    a, b = parse_unit(unit_from), parse_unit(unit_to)
    if a[0] != "mass" or b[0] != "mass" or value is None:
        return None
    try:
        return scale(value, a[1], b[1])
    except (ValueError, ArithmeticError):
        return None


# ------------------------------------------------------------------ analytes
def analyte_key(base):
    """('Cu', 'element') | ('SiO2', 'oxide') | None."""
    s = re.sub(r"\s+", "", str(base)).lower()
    if not s:
        return None
    if s in _OXIDE_BY_KEY:
        return (_OXIDE_BY_KEY[s], "oxide")
    if s in _ELEMENT_BY_LOWER:
        return (_ELEMENT_BY_LOWER[s], "element")
    return None


def canonical(analyte, kind):
    """(standard column name, exponent of its unit)."""
    if kind == "oxide":
        t = _TARGET["oxide"]
    elif analyte in _PCT_ELEMENTS:
        t = _TARGET["bulk_element"]
    else:
        t = _TARGET["element"]
    return f"{analyte}{t['suffix']}", int(t["exponent"])


def is_standard_column(name):
    """True for a column name this module produces (Cu_ppm, SiO2_wt, C_pct, Fe2O3_T_wt, ...)."""
    name = str(name)
    for t in _TARGET.values():
        suf = t["suffix"]
        if name.endswith(suf):
            a = analyte_key(name[:-len(suf)])
            if a and canonical(*a)[0] == name:
                return True
    return False


# --------------------------------------------------------------- column names
_RE_BRACKET = re.compile(r"^(.*?)\s*[\(\[]\s*(.+?)\s*[\)\]]\s*$")


_RE_GROUPTAG = re.compile(r"\s*\[[A-Za-z_]{1,12}\]\s*$")


def split_name_unit(name):
    """'Cu (ppb)' -> ('Cu', 'ppb');  'SiO2_wt' -> ('SiO2', 'wt');  'Cu' -> ('Cu', None).
    A unit is only taken when the conversion table knows it."""
    s = str(name).strip()
    m = _RE_BRACKET.match(s)
    if m and m.group(1).strip() and parse_unit(m.group(2))[0] != "unknown":
        return m.group(1).strip(), m.group(2).strip()
    parts = [p for p in re.split(r"[\s_]+", s) if p]
    for n in (3, 2, 1):                       # units can be several words ("per mil")
        if len(parts) > n:
            cand = " ".join(parts[-n:])
            if parse_unit(cand)[0] != "unknown":
                return "_".join(parts[:-n]), cand
    return s, None


def _to_float(v):
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        f = float(v)
        return f if f == f and f not in (float("inf"), float("-inf")) else None
    t = str(v).strip().replace(",", "")
    if not t:
        return None
    try:
        f = float(t)
    except ValueError:
        return None
    return f if f == f and f not in (float("inf"), float("-inf")) else None


# ------------------------------------------------------------------- report
def new_report():
    return {"rows": 0, "values_converted": 0, "columns_renamed": set(), "assumed_percent": set(),
            "duplicates_merged": 0, "conflicts": [], "other_units": {}, "unknown_units": {},
            "nonnumeric": 0, "converted_columns": {},
            "conflict_counts": {}, "implausible": {}}


def format_report(rep):
    """Plain-language lines; empty list when nothing happened."""
    lines = []
    if rep["converted_columns"]:
        lines.append("Units standardized (exact powers of ten): " + "; ".join(
            f"{col}: {n} value(s) from {', '.join(sorted(units))}"
            for col, (n, units) in sorted(rep["converted_columns"].items())[:25]))
    if rep["columns_renamed"]:
        lines.append("Columns renamed to the toolkit's standard names: " + ", ".join(sorted(rep["columns_renamed"])[:40]))
    if rep["assumed_percent"]:
        lines.append("A unit written as '%' was READ AS wt% in: " + ", ".join(sorted(rep["assumed_percent"])))
    if rep["duplicates_merged"]:
        lines.append(f"{rep['duplicates_merged']} duplicate value(s) of the same analyte merged (identical values).")
    for canon, (n, ex_row, ex_vals) in sorted(rep["conflict_counts"].items())[:12]:
        lines.append(f"CONFLICT {canon}: {n} row(s) where columns for the same analyte disagree "
                     f"(e.g. row {ex_row}: {ex_vals}); the {canon} value was kept and the other column left as it was.")
    if len(rep["conflict_counts"]) > 12:
        lines.append(f"... and {len(rep['conflict_counts']) - 12} more analytes with conflicts.")
    if rep["implausible"]:
        lines.append("NOT converted (impossible as a concentration: negative or above 100 %): " + ", ".join(
            f"{k} ({n} value(s))" for k, n in sorted(rep["implausible"].items())[:20]))
    if rep["other_units"]:
        lines.append("NOT converted (not a mass fraction): " + ", ".join(
            f"{k} [{v}]" for k, v in sorted(rep["other_units"].items())))
    if rep["unknown_units"]:
        lines.append("NOT converted (unit not recognised): " + ", ".join(
            f"{k} [{v}]" for k, v in sorted(rep["unknown_units"].items())))
    return lines


# ------------------------------------------------------------- standardizing
def standardize_row(row, units=None, report=None, row_number=0):
    """Return a new dict with concentration columns in the toolkit's standard units and names."""
    if not ENABLED or not isinstance(row, dict):
        return row
    units = units or {}
    rep = report if report is not None else new_report()

    plan = {}        # canonical -> list of (source key, converted value)
    first_pos = {}   # canonical -> position of first source
    handled = {}     # source key -> canonical
    consumed_unit_keys = set()

    for pos, (key, val) in enumerate(row.items()):
        if not isinstance(key, str):
            continue
        base, header_unit = split_name_unit(key)
        companion_key = f"{key} unit"
        companion = row.get(companion_key)
        unit = header_unit or (companion if isinstance(companion, str) and companion.strip() else None) \
            or units.get(key)
        if unit is None:
            continue
        a = analyte_key(base)
        if a is None:
            # PetDB labels an analyte that occurs in two variable groups "Co [TE]", "Co [MAJ]"
            stripped = _RE_GROUPTAG.sub("", base)
            if stripped != base:
                a = analyte_key(stripped)
        if a is None:
            continue
        kind, exp = parse_unit(unit)
        if kind == "other":
            rep["other_units"][key] = exp
            continue
        if kind == "unknown":
            rep["unknown_units"][key] = exp
            continue
        num = _to_float(val)
        if num is None:
            if val not in (None, ""):
                rep["nonnumeric"] += 1
            continue
        canon, target_exp = canonical(*a)
        new = scale(num, exp, target_exp)
        fraction = new * (10.0 ** target_exp)
        if fraction < 0 or fraction > 1.0 + 1e-9:
            rep["implausible"][key] = rep["implausible"].get(key, 0) + 1
            continue
        plan.setdefault(canon, []).append((key, new, num, unit))
        first_pos.setdefault(canon, pos)
        handled[key] = canon
        if header_unit is None:
            consumed_unit_keys.add(companion_key)
        if _norm_unit(unit) in _ASSUMED_WT:
            rep["assumed_percent"].add(canon)

    if not handled:
        return dict(row)

    # Decide, per analyte, which value is kept.  The column that already carries
    # the standard name wins; others are merged if identical, else left untouched.
    kept_for = {}
    for canon, entries in plan.items():
        kept = next((e for e in entries if e[0] == canon), entries[0])
        kept_for[canon] = kept
        for other in entries:
            if other is kept:
                continue
            a_, b_ = kept[1], other[1]
            if abs(a_ - b_) <= 1e-9 * max(abs(a_), abs(b_), 1e-300):
                rep["duplicates_merged"] += 1
            else:
                cnt, ex_row, ex_vals = rep["conflict_counts"].get(canon, (0, row_number, None))
                if ex_vals is None:
                    ex_vals = " vs ".join(f"{e[0]}={e[2]} {e[3]}" for e in entries)
                rep["conflict_counts"][canon] = (cnt + 1, ex_row, ex_vals)
                handled.pop(other[0], None)                 # leave that column as it was
                consumed_unit_keys.discard(f"{other[0]} unit")

    out = {}
    emitted = set()
    for pos, (key, val) in enumerate(row.items()):
        if key in consumed_unit_keys:
            continue
        canon = handled.get(key)
        if canon is None:
            if key not in out:
                out[key] = val
            continue
        if canon in emitted:
            continue
        emitted.add(canon)
        kept = kept_for[canon]
        out[canon] = kept[1]
        for src, _new, num, u in plan[canon]:
            if src != canon and src in handled:
                rep["columns_renamed"].add(f"{src} -> {canon}")
        if kept[1] != kept[2]:
            rep["values_converted"] += 1
            cnt, us = rep["converted_columns"].get(canon, (0, set()))
            rep["converted_columns"][canon] = (cnt + 1, us | {kept[3]})
    return out


def standardize_rows(rows, units=None):
    """Standardize a list of row dicts. Returns (new_rows, report)."""
    rep = new_report()
    if not ENABLED:
        return list(rows), rep
    out = []
    for i, row in enumerate(rows):
        rep["rows"] += 1
        out.append(standardize_row(row, units, rep, i + 1))
    return out, rep
