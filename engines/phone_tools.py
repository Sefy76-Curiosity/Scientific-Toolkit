"""
Analysis tools that can run without a window, so the phone page can ask the Toolkit computer to run them.

Only plugins whose calculation is already separate from their window are listed here. A tool is one function:
run(rows, params) -> {"title": str, "blocks": [...]}, where a block is one of
    {"type": "text",  "text": str}
    {"type": "note",  "text": str}
    {"type": "table", "columns": [str], "rows": [[...]]}
    {"type": "matrix", "nodes": [...], "edges": [...], ...}   (a Harris matrix as data; the page draws it itself)
There is no Tk in this file, so it can be tested without a display. The phone never sends code or file names:
it sends a tool id and one choice per parameter, and the choice is checked against the list given here.

Zooarchaeology Suite: the same engines/zooarch_stats.py functions as its statistics tab (contingency test, locus summary).

Solution Chemistry Suite: the calculation functions of that plugin are
imported from the plugin file itself (so the phone and the window cannot disagree) and only when a tool is used.

Excavation Analysis Suite: the same engines/excavation.py functions as its window; the phone shows what needs no
decision of the user's (it does not run the phasing checks, which need the user's phase order and dates).
"""
from engines import excavation as X
from engines import stratigraphy as S
from engines import zooarch_stats as Z

MAX_ROWS = 200000
MAX_TABLE_ROWS = 2000
PALETTE = ["#4e79a7", "#f28e2b", "#59a14f", "#e15759", "#b07aa1", "#76b7b2", "#edc948", "#9c755f", "#ff9da7", "#8cd17d"]

REG_COLS = [("locus", "Locus"), ("type", "Type"), ("phase", "Phase"), ("unit", "Unit"), ("area", "Area"), ("baskets", "Baskets"),
            ("specimens", "Specimens"), ("main_taxon", "Main taxon"), ("main_material", "Main material"), ("sherds", "Sherds"),
            ("level", "Rank"), ("group", "Group"), ("position", "Position"), ("check", "Check")]
FINDS_BY = ["phase", "area", "square", "unit", "locus_type", "locus_subtype", "locus"]


def _cell(v):
    if v is None:
        return ""
    if isinstance(v, float):
        return f"{v:.2f}".rstrip("0").rstrip(".")
    return str(v)


def _loci_ids(rows):
    return [r["locus"] for r in X.register(rows)]


# ------------------------------------------------------------------ the tools
def _exc_report(rows, p):
    return {"title": "Excavation report", "blocks": [
        {"type": "text", "text": X.site_report(rows)},
        {"type": "note", "text": "The phasing checks are not in this report: they need your phase order, which is set in the Toolkit window."}]}


def _exc_register(rows, p):
    reg = X.register(rows)
    return {"title": "Loci register", "blocks": [
        {"type": "note", "text": f"{len(reg)} loci."},
        {"type": "table", "columns": [h for _, h in REG_COLS], "rows": [[_cell(r.get(k)) for k, _ in REG_COLS] for r in reg]}]}


def _exc_checks(rows, p):
    q = X.quality(rows)
    if not q:
        return {"title": "Recording checks", "blocks": [{"type": "note", "text": "No problems found in the records that can be checked from the table."}]}
    return {"title": "Recording checks", "blocks": [
        {"type": "note", "text": f"{len(q)} item(s) to look at. These are gaps or contradictions in the recording, not proof of a mistake."},
        {"type": "table", "columns": ["Check", "Locus", "Detail"], "rows": [[_cell(c["check"]), _cell(c["locus"]), _cell(c["detail"])] for c in q]}]}


def _exc_finds(rows, p):
    by, metric = p.get("by", "phase"), p.get("metric", "baskets")
    cols, table = X.finds_table(rows, by, metric)
    return {"title": f"Finds by {by}", "blocks": [
        {"type": "note", "text": "Number of " + ("sherds" if metric == "sherds" else "baskets") + f", by {by} and basket type."},
        {"type": "table", "columns": [by] + cols + ["Total"], "rows": [[g] + [_cell(c.get(k, 0)) for k in cols] + [_cell(t)] for g, c, t in table]}]}


def _exc_context(rows, p):
    return {"title": f"Locus {p.get('locus', '')}", "blocks": [{"type": "text", "text": X.context_sheet(rows, p.get("locus", ""))}]}


def _exc_matrix(rows, p):
    """The matrix as data (nodes with rank and position, edges): the page draws it, so it can be tapped, zoomed and saved."""
    lay = X.matrix_layout(rows)
    nodes = lay["nodes"]
    if not nodes:
        return {"title": "Harris matrix", "blocks": [{"type": "note", "text": "No loci have a recorded order relation, so there is nothing to draw."}]}
    reg = {r["locus"]: r for r in X.register(rows)}
    members = lay.get("members") or {}
    text = lay.get("text") or {}
    out, seen = [], []
    for k, (rank, pos) in nodes.items():
        ms = list(members.get(k) or [k])
        ph = _cell(reg.get(ms[0], {}).get("phase"))
        if ph not in seen:
            seen.append(ph)
        out.append({"id": str(k), "label": str(text.get(k, k)), "rank": int(rank), "pos": float(pos), "phase": ph,
                    "cut": any(bool(reg.get(m, {}).get("is_cut")) for m in ms), "members": [str(m) for m in ms]})
    seen.sort(key=X.natkey)
    blocks = [{"type": "matrix", "nodes": out, "edges": [[str(a), str(b), str(kind)] for a, b, kind in lay["edges"] if a in nodes and b in nodes],
               "width": max(int(lay.get("width", 1)), 1), "ranks": int(lay["ranks"]),
               "phases": [{"name": ph, "color": PALETTE[i % len(PALETTE)]} for i, ph in enumerate(seen)]}]
    notes = []
    if lay.get("removed"):
        notes.append(f"{len(lay['removed'])} relation(s) are implied by longer chains and are not drawn.")
    if lay.get("loop"):
        notes.append("Some loci are on a loop in the recorded order and are left out of the drawing: see Recording checks.")
    if notes:
        blocks.append({"type": "note", "text": " ".join(notes)})
    return {"title": "Harris matrix", "blocks": blocks}


def _applies(rows):
    cols = list(dict.fromkeys(k for r in rows for k in r))
    if not rows:
        return False, "The table is empty."
    if not S.applies(cols):
        return False, "Needs a table made from locus cards or context sheets (a locus column and the above/below columns)."
    return True, ""


PLUGIN = "Excavation Analysis Suite"
TOOLS = [
    {"id": "exc_report", "plugin": PLUGIN, "field": "Archaeology", "name": "Site report", "about": "Counts, relations, loci per phase, recording problems: the report from the Report tab.", "run": _exc_report},
    {"id": "exc_register", "plugin": PLUGIN, "field": "Archaeology", "name": "Loci register", "about": "One row per locus: type, phase, baskets, sherds, rank and position in the matrix.", "run": _exc_register},
    {"id": "exc_matrix", "plugin": PLUGIN, "field": "Archaeology", "name": "Harris matrix", "about": "The stratigraphic order drawn as a layered matrix.", "run": _exc_matrix},
    {"id": "exc_checks", "plugin": PLUGIN, "field": "Archaeology", "name": "Recording checks", "about": "Missing or contradictory records that the table itself shows.", "run": _exc_checks},
    {"id": "exc_finds", "plugin": PLUGIN, "field": "Archaeology", "name": "Finds table", "about": "Baskets or sherds, by a locus column and basket type.",
     "params": [{"name": "by", "label": "Group by", "choices": FINDS_BY}, {"name": "metric", "label": "Count", "choices": ["baskets", "sherds"]}], "run": _exc_finds},
    {"id": "exc_context", "plugin": PLUGIN, "field": "Archaeology", "name": "Context sheet", "about": "Everything the table says about one locus.",
     "params": [{"name": "locus", "label": "Locus", "choices": _loci_ids}], "run": _exc_context},
]
_BY_ID = {t["id"]: t for t in TOOLS}


def _choices(param, rows):
    c = param["choices"]
    return list(c(rows)) if callable(c) else list(c)


def _default(param, rows, allowed):
    d = param.get("default")
    d = d(rows, allowed) if callable(d) else d
    return d if d in allowed else (allowed[0] if allowed else "")


def describe(rows):
    """What the phone is shown: every tool, whether it can run on the table now, and the allowed choices."""
    out = []
    rows = rows[:MAX_ROWS]                            # one slice for every tool, so the column counts are made once
    for t in TOOLS:
        if t.get("plugin_file") and _plugin(t["plugin_file"]) is None:
            continue                                  # that plugin is not part of this copy: do not list it
        ok, why = t.get("applies", _applies)(rows)
        d = {"id": t["id"], "plugin": t["plugin"], "field": t["field"], "name": t["name"], "about": t["about"], "available": ok, "why": why, "params": []}
        if ok:
            for p in t.get("params", []):
                ch = _choices(p, rows)
                d["params"].append({"name": p["name"], "label": p["label"], "choices": ch, "default": _default(p, rows, ch)})
        out.append(d)
    return out


class ToolError(Exception):
    pass


def run(tool_id, rows, params):
    """Run one tool. Raises ToolError with a message fit for the phone."""
    t = _BY_ID.get(tool_id) if isinstance(tool_id, str) else None
    if t is None:
        raise ToolError("No such tool")
    if len(rows) > MAX_ROWS:
        raise ToolError(f"The table has more than {MAX_ROWS} rows; this tool does not run on tables that large from the phone.")
    ok, why = t.get("applies", _applies)(rows)
    if not ok:
        raise ToolError(why)
    clean = {}
    for p in t.get("params", []):
        allowed = _choices(p, rows)
        v = (params or {}).get(p["name"], _default(p, rows, allowed))
        if v not in allowed:
            raise ToolError(f"'{v}' is not a valid choice for {p['label']}")
        clean[p["name"]] = v
    try:
        res = t["run"](rows, clean)
        for b in res["blocks"]:                # keep the answer small enough for a phone and a tunnel
            if b["type"] == "table" and len(b["rows"]) > MAX_TABLE_ROWS:
                b["note"] = f"Showing the first {MAX_TABLE_ROWS} of {len(b['rows'])} rows."
                b["rows"] = b["rows"][:MAX_TABLE_ROWS]
        return res
    except ToolError:
        raise
    except Exception as e:                     # a table the engine cannot read: say so, do not crash the server
        raise ToolError(f"{t['name']} could not run on this table ({type(e).__name__}: {str(e)[:160]})")


# ------------------------------------------------------------------ Zooarchaeology Suite
def _zoo_cols(rows, lo=2, hi=40):
    """Columns that make sense to cross-tabulate: between lo and hi different recorded values."""
    seen = {}
    for r in rows:
        for k, v in r.items():
            c = Z.clean(v)
            if c:
                seen.setdefault(k, set()).add(c)
    return [k for k, vals in seen.items() if lo <= len(vals) <= hi]


def _zoo_pick(names):
    def f(rows, allowed):
        for n in names:
            for a in allowed:
                if str(a).lower() == n:
                    return a
        return None
    return f


def _zoo_second(rows, allowed):
    first = _zoo_pick(["taxon", "taxa", "species"])(rows, allowed) or (allowed[0] if allowed else None)
    rest = [a for a in allowed if a != first]
    for n in ("element", "skeletal_element", "bone", "side"):
        for a in rest:
            if str(a).lower() == n:
                return a
    return rest[0] if rest else None


def _zoo_applies_cross(rows):
    if not rows:
        return False, "The table is empty."
    if len(_zoo_cols(rows)) < 2:
        return False, "Needs at least two columns with between 2 and 40 different recorded values (for example Taxon and Element)."
    return True, ""


def _zoo_applies_locus(rows):
    if not rows:
        return False, "The table is empty."
    cols = {str(k).strip().lower() for r in rows for k in r}
    if not cols & {"locus", "loci"}:
        return False, "Needs a locus column (one row per specimen, with its locus)."
    return True, ""


def _zoo_cross(rows, p):
    a, b = p["row"], p["col"]
    if a == b:
        raise ToolError("Choose two different columns.")
    (rl, cl, mat), left = Z.contingency(rows, a, b)
    if not rl or not cl:
        raise ToolError("No specimen has both values recorded.")
    res = Z.test_contingency(mat)
    blocks = [{"type": "text", "text": Z.describe_test(res, a, b, left)},
              {"type": "note", "text": "A blank cell means 'not recorded' and is left out, never counted as 'no'."}]
    cap = 60
    blocks.append({"type": "table", "columns": [a] + [str(c) for c in cl[:cap]] + ["Total"],
                   "rows": [[r] + [str(v) for v in row[:cap]] + [str(sum(row))] for r, row in zip(rl, mat)],
                   **({"note": f"Showing the first {cap} of {len(cl)} columns."} if len(cl) > cap else {})})
    return {"title": f"{a} by {b}", "blocks": blocks}


def _zoo_locus(rows, p):
    summ, info = Z.locus_summary(rows, min_n=int(p.get("min_n", 10)))
    if not summ:
        raise ToolError("No locus values were found.")
    cols = list(summ[0].keys())
    blocks = [{"type": "note", "text": f"{info['loci']} loci, {info['specimens']} specimens ({info['dropped']} rows had no locus). "
                                         "Mark percentages use only specimens that were examined for that mark; SmallN = 1 marks loci with fewer than the chosen number of specimens."},
              {"type": "table", "columns": cols, "rows": [[_cell(r.get(c)) for c in cols] for r in summ]}]
    if info.get("taxa_columns"):
        blocks.append({"type": "note", "text": "Taxon columns: " + "; ".join(f"{k} = {v}" for k, v in info["taxa_columns"].items())})
    return {"title": "Locus summary", "blocks": blocks}


ZPLUGIN = "Zooarchaeology Suite"
TOOLS += [
    {"id": "zoo_cross", "plugin": ZPLUGIN, "field": "Zooarchaeology", "name": "Cross-tabulation and test",
     "about": "Counts of one recorded field against another, with the right test (chi-square, Fisher or permutation) and the reason for it.",
     "applies": _zoo_applies_cross,
     "params": [{"name": "row", "label": "Rows", "choices": _zoo_cols, "default": _zoo_pick(["taxon", "taxa", "species"])},
                {"name": "col", "label": "Columns", "choices": _zoo_cols, "default": _zoo_second}], "run": _zoo_cross},
    {"id": "zoo_locus", "plugin": ZPLUGIN, "field": "Zooarchaeology", "name": "Locus summary",
     "about": "One row per area and locus: NISP, main taxa, and mark frequencies from the specimens examined for each mark.",
     "applies": _zoo_applies_locus,
     "params": [{"name": "min_n", "label": "Small sample below", "choices": ["10", "5", "20", "30"]}], "run": _zoo_locus},
]
_BY_ID = {t["id"]: t for t in TOOLS}


# ------------------------------------------------------------------ calculations that live inside plugin files
_PLUGIN_CACHE = {}


def _plugin(filename):
    """Import plugins/software/<filename>.py by path (they are not a package). None when this copy lacks it
    or it cannot be imported; the tool then says so instead of failing."""
    if filename in _PLUGIN_CACHE:
        return _PLUGIN_CACHE[filename]
    import importlib.util
    import os
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "plugins", "software", filename + ".py")
    mod = None
    if os.path.isfile(path):
        try:
            spec = importlib.util.spec_from_file_location("phone_tools_" + filename, path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
        except Exception:
            mod = None
    _PLUGIN_CACHE[filename] = mod
    return mod


def _sample_labels(rows):
    keys = list(rows[0].keys()) if rows else []
    pick = next((k for k in keys if str(k).strip().lower() in ("sample_id", "sample id", "sampleid", "id", "sample", "name", "label")), None)
    return [(Z.clean(r.get(pick)) if pick else "") or str(i + 1) for i, r in enumerate(rows)]


def _num(v):
    try:
        x = float(str(v).strip().replace(",", "."))
        return x if x == x and abs(x) != float("inf") else None
    except (TypeError, ValueError):
        return None


def _fmt(v, nd=3):
    if v is None:
        return ""
    if isinstance(v, float):
        return f"{v:.{nd}f}"
    return str(v)


def _sg(v, nd=4):
    """Significant figures (not decimals): small currents, capacitances and slopes must not print as 0.0000."""
    if v is None:
        return ""
    try:
        return f"{float(v):.{nd}g}"
    except (TypeError, ValueError):
        return str(v)


# ---- Solution Chemistry Suite
_SC_FILE = "solution_chemistry_suite"
_SC_NEED = ["Ca", "Mg", "Na", "Cl", "SO4"]


def _sc_ions(sc, row):
    """Ions in mg/L from one row, or None when a required one is missing (a missing ion is never taken as 0 here)."""
    ions = {}
    for k in ("Ca", "Mg", "Na", "K", "Cl", "SO4", "HCO3", "CO3"):
        v = sc.find_value(row, k)
        if v is not None:
            ions[k] = max(0.0, v)
    if any(k not in ions for k in _SC_NEED) or ("HCO3" not in ions and "CO3" not in ions):
        return None
    ions.setdefault("K", 0.0)
    return ions


_SC_SEEN = {}


def _sc_applies(rows):
    sc = _plugin(_SC_FILE)
    if sc is None:
        return False, "The Solution Chemistry Suite is not part of this copy."
    if not rows:
        return False, "The table is empty."
    key = (id(rows), len(rows))
    if _SC_SEEN.get("key") != key:                 # the three solution-chemistry tools share one look at the table
        _SC_SEEN["key"], _SC_SEEN["rows"] = key, rows
        _SC_SEEN["ok"] = any(_sc_ions(sc, r) for r in rows[:100])
    if not _SC_SEEN["ok"]:
        return False, "Needs columns in mg/L for Ca, Mg, Na, Cl, SO4 and HCO3 (or CO3); K, pH, EC and TDS are used when present."
    return True, ""


def _sc_rows(rows):
    sc = _plugin(_SC_FILE)
    labels = _sample_labels(rows)
    ok, skipped = [], 0
    for lab, r in zip(labels, rows):
        ions = _sc_ions(sc, r)
        if ions is None:
            skipped += 1
        else:
            ok.append((lab, r, ions))
    if not ok:
        raise ToolError("No row has all the major ions in mg/L.")
    return sc, ok, skipped


def _sc_note(skipped, total):
    return {"type": "note", "text": (f"{skipped} of {total} rows were left out because a major ion (Ca, Mg, Na, Cl, SO4, HCO3 or CO3) is missing. " if skipped else "") +
            "Only mg/L columns are read; a column in meq/L or mmol/L is never taken as mg/L. A missing K counts as 0."}


def _sc_balance(rows, p):
    sc, ok, skipped = _sc_rows(rows)
    out = []
    for lab, r, ions in ok:
        meq = sc.to_meq(ions)
        cat = sum(meq[k] for k in sc.CATIONS)
        an = sum(meq[k] for k in sc.ANIONS)
        cbe = sc.SpeciationAnalyzer.charge_balance_error([cat], [an])
        pp = sc.piper_for_ions(ions)
        mol = sc.to_molar(ions)
        I = sc.SpeciationAnalyzer.ionic_strength([mol[k] for k in sc.CHARGE], [sc.CHARGE[k] for k in sc.CHARGE])
        out.append([lab, _fmt(cat, 2), _fmt(an, 2), _fmt(float(cbe), 2), "yes" if abs(cbe) <= 5 else "NO", str(pp["type"]),
                    _fmt(pp["cat"][0], 1), _fmt(pp["cat"][1], 1), _fmt(pp["cat"][2], 1), _fmt(pp["an"][0], 1), _fmt(pp["an"][1], 1), _fmt(pp["an"][2], 1), _fmt(float(I), 4)])
    cols = ["Sample", "Cations meq/L", "Anions meq/L", "Charge error %", "Within 5 %", "Water type", "Ca %", "Mg %", "Na+K %", "Cl %", "SO4 %", "HCO3+CO3 %", "Ionic strength mol/L"]
    return {"title": "Charge balance and water type", "blocks": [_sc_note(skipped, len(rows)), _cap(cols, out)]}


def _sc_quality(rows, p):
    sc, ok, skipped = _sc_rows(rows)
    res = []
    for lab, r, ions in ok:
        pH, EC, TDS, T = (sc.find_value(r, k) for k in ("pH", "EC", "TDS", "T"))
        res.append((lab, sc.water_quality(ions, pH=pH, EC=EC, TDS=TDS, T=25.0 if T is None else T)))
    keys = []
    for _l, d in res:
        for k in d:
            if k not in keys:
                keys.append(k)
    out = [[lab] + [_fmt(d.get(k)) if not isinstance(d.get(k), float) else _fmt(d.get(k), 2) for k in keys] for lab, d in res]
    return {"title": "Water quality indices", "blocks": [_sc_note(skipped, len(rows)),
            {"type": "note", "text": "Indices that need pH, EC or TDS are blank for samples without them."}, _cap(["Sample"] + keys, out)]}


def _sc_sat(rows, p):
    sc, ok, skipped = _sc_rows(rows)
    res, no_ph = [], 0
    for lab, r, ions in ok:
        pH, T = sc.find_value(r, "pH"), sc.find_value(r, "T")
        if pH is None:
            no_ph += 1
            continue
        res.append((lab, sc.saturation_state(ions, pH, 25.0 if T is None else T)))
    if not res:
        raise ToolError("Saturation indices need a pH column.")
    mins = list(res[0][1]["SI"].keys())
    out = [[lab] + [_fmt(d["SI"][m], 2) for m in mins] + [_fmt(float(d["I"]), 4)] for lab, d in res]
    notes = [_sc_note(skipped, len(rows)), {"type": "note", "text": "SI above 0 = supersaturated, below 0 = undersaturated. Davies activity coefficients; ion pairs are not modelled, so waters rich in sulfate or carbonate are approximate."}]
    if no_ph:
        notes.append({"type": "note", "text": f"{no_ph} rows have no pH and are not shown."})
    return {"title": "Mineral saturation indices", "blocks": notes + [_cap(["Sample"] + mins + ["Ionic strength mol/L"], out)]}


def _cap(columns, out):
    cut = len(out) > MAX_TABLE_ROWS
    b = {"type": "table", "columns": columns, "rows": out[:MAX_TABLE_ROWS]}
    if cut:
        b["note"] = f"Showing the first {MAX_TABLE_ROWS} of {len(out)} rows."
    return b


SCPLUGIN = "Solution Chemistry Suite"
SCFIELD = "Solution Chemistry & Water Quality"
TOOLS += [
    {"id": "sc_balance", "plugin_file": _SC_FILE, "plugin": SCPLUGIN, "field": SCFIELD, "name": "Charge balance and water type",
     "about": "Cation/anion balance, water type (Piper facies) and ionic strength for each sample, from mg/L columns.",
     "applies": _sc_applies, "params": [], "run": _sc_balance},
    {"id": "sc_quality", "plugin_file": _SC_FILE, "plugin": SCPLUGIN, "field": SCFIELD, "name": "Water quality indices",
     "about": "Hardness, SAR, Na %, Kelley ratio, permeability index, RSC and, with pH and EC or TDS, the USSL class, LSI and RSI.",
     "applies": _sc_applies, "params": [], "run": _sc_quality},
    {"id": "sc_sat", "plugin_file": _SC_FILE, "plugin": SCPLUGIN, "field": SCFIELD, "name": "Mineral saturation",
     "about": "Saturation indices of calcite, aragonite, dolomite, gypsum, anhydrite and halite (needs pH).",
     "applies": _sc_applies, "params": [], "run": _sc_sat},
]

# ---- Advanced Normative Calculations: only the methods that are checked against printed examples
# Methods the plugin itself flags as unverified (UNVERIFIED_SYSTEMS) are never offered here.
_NR_FILE = "advanced_normative_calculations"


def _nr_col_map(nr, row):
    """oxide -> column name, only for columns that are plainly that oxide in wt % (SiO2, SiO2_wt, SiO2 (wt%))."""
    import re
    out = {}
    for col in row:
        base = re.sub(r"[^a-z0-9+]", "", str(col).lower())
        for suf in ("wtpct", "percent", "pct", "wt"):
            if base.endswith(suf):
                base = base[: -len(suf)]
                break
        for ox in nr.OXIDES:
            if base == re.sub(r"[^a-z0-9+]", "", ox.lower()) and ox not in out:
                out[ox] = col
    return out


_NR_MAIN = ["SiO2", "Al2O3", "CaO", "MgO", "Na2O", "K2O"]


def _nr_applies(rows):
    nr = _plugin(_NR_FILE)
    if nr is None:
        return False, "Advanced Normative Calculations is not part of this copy."
    if not rows:
        return False, "The table is empty."
    cm = _nr_col_map(nr, rows[0])
    if any(o not in cm for o in _NR_MAIN):
        return False, "Needs oxide columns in wt % named SiO2, Al2O3, CaO, MgO, Na2O and K2O, and FeO or Fe2O3 (total iron is not split automatically)."
    if "FeO" not in cm and "Fe2O3" not in cm:
        return False, "Needs a FeO or Fe2O3 column (a total-iron column is not split automatically)."
    return True, ""


def _nr_methods(rows=None):
    nr = _plugin(_NR_FILE)
    if nr is None:
        return []
    return [s.value for s in nr.NormSystem if s not in nr.UNVERIFIED_SYSTEMS]


def _nr_run(rows, p):
    nr = _plugin(_NR_FILE)
    cm = _nr_col_map(nr, rows[0])
    system = next((s for s in nr.NormSystem if s.value == p.get("method") and s not in nr.UNVERIFIED_SYSTEMS), nr.NormSystem.CIPW_STANDARD)
    Eng, kw = nr.ENGINE_MAP[system]
    eng = Eng()
    cat = system in (nr.NormSystem.NIGGLI_CATANORM, nr.NormSystem.CATANORM_METAMORPHIC)
    labels = _sample_labels(rows)
    results, skipped = [], 0
    for lab, r in zip(labels, rows):
        ox, bad = {}, False
        for o in nr.OXIDES:
            v = _num(r.get(cm[o])) if o in cm else 0.0
            if v is None:
                bad = bad or o in _NR_MAIN
                v = 0.0
            ox[o] = max(0.0, v)
        if bad:
            skipped += 1
            continue
        mol = eng.calculate_catanorm(ox, **kw) if cat else eng.calculate(ox, **kw)
        wt = {m: v * nr.MineralDatabase.MINERALS[m].mw for m, v in mol.items() if v > 1e-9}
        results.append((lab, wt, nr.norm_mass_balance(ox, mol), sum(ox.values())))
    if not results:
        raise ToolError("No row has numbers in all the main oxide columns.")
    minerals = sorted({m for _l, d, _b, _t in results for m, v in d.items() if v >= 0.005}, key=lambda m: -sum(d.get(m, 0) for _l, d, _b, _t in results))
    out = [[lab] + [_fmt(d.get(m, 0.0), 2) for m in minerals] + [_fmt(sum(d.values()), 2), _fmt(100 * b, 1), _fmt(t, 2)] for lab, d, b, t in results]
    used = ", ".join(o + " (" + cm[o] + ")" for o in nr.OXIDES if o in cm)
    notes = [{"type": "note", "text": system.value + ": minerals in wt % of the oxides as given (not renormalised). The column 'Norm / oxides %' is the mass of the norm minerals over the mass of the oxides they were made from; it should be close to 100" + (" (the mesonorm minerals hold hydroxyl water, so it runs a little above)" if system == nr.NormSystem.MESONORM else "") + ". Oxides not in the table count as 0. Columns used: " + used + "."}]
    if skipped:
        notes.append({"type": "note", "text": f"{skipped} rows were left out because a main oxide is missing or not a number."})
    return {"title": "Norm: " + system.value, "blocks": notes + [_cap(["Sample"] + minerals + ["Norm total", "Norm / oxides %", "Oxide total"], out)]}


TOOLS.append({"id": "nr_cipw", "plugin_file": _NR_FILE, "plugin": "Advanced Normative Calculations", "field": "Petrology & Mineralogy",
              "name": "Normative minerals", "about": "CIPW, Hutchison, SINCLAS, Niggli catanorm, catanorm for metamorphic rocks or Barth mesonorm, for each sample, with a mass-balance check. Only the methods checked against printed examples are offered.",
              "applies": _nr_applies, "params": [{"name": "method", "label": "Method", "choices": _nr_methods, "default": lambda rows, ch: next((c for c in ch if c.startswith("CIPW Standard")), ch[0] if ch else "")}], "run": _nr_run})
# ---- Physics & Test Measurement Suite: Allan deviation
# Checked against the nine-point data set of NBS Monograph 140, Annex 8.E, whose Allan deviations (normal and
# overlapping) are printed in W. J. Riley, "The Calculation of Time Domain Frequency Stability" (IEEE UFFC).
_PM_FILE = "physics_test_measurement_suite"


_NC_CACHE = []                       # [(key, rows, {column: (numbers, filled cells)})]: the column counts of the last two tables


def _col_counts(rows):
    """For each column: how many cells hold a number and how many are filled. Counted once per table, not once per tool."""
    key = (id(rows), len(rows), id(rows[0]) if rows else 0, id(rows[-1]) if rows else 0)
    for k, _keep, counts in _NC_CACHE:
        if k == key:
            return counts
    counts = {}
    for c in (rows[0].keys() if rows else []):
        filled = good = 0
        for r in rows[:MAX_ROWS]:
            v = r.get(c)
            if str(v if v is not None else "").strip() == "":
                continue
            filled += 1
            if _num(v) is not None:
                good += 1
        counts[c] = (good, filled)
    _NC_CACHE.insert(0, (key, rows, counts))      # the table itself is kept so that its id cannot be reused while cached
    del _NC_CACHE[2:]
    return counts


def _numeric_cols(rows, lo=5):
    return [c for c, (good, filled) in _col_counts(rows).items() if good >= lo and good >= 0.9 * filled]


def _pm_applies(rows):
    pm = _plugin(_PM_FILE)
    if pm is None:
        return False, "Physics & Test Measurement Suite is not part of this copy."
    if not _numeric_cols(rows, 9):
        return False, "Needs a column of at least 9 numbers: fractional-frequency readings in time order."
    return True, ""


def _pm_allan(rows, p):
    import numpy as np
    pm = _plugin(_PM_FILE)
    col = p.get("column")
    if col not in _numeric_cols(rows, 9):
        raise ToolError("Choose a column of numbers (at least 9).")
    y = np.array([v for v in (_num(r.get(col)) for r in rows[:MAX_ROWS]) if v is not None], float)
    taus, m = [], 1
    while m < len(y) // 2:
        taus.append(m)
        m *= 2
    t = np.array(taus)
    x = np.concatenate(([0.0], np.cumsum(y)))   # the suite works on phase (time error); one reading per second
    _, a = pm.AllanAnalyzer.allan_deviation(x, taus=t, rate=1.0)
    _, o = pm.AllanAnalyzer.overlapping_allan(x, taus=t, rate=1.0)
    out = [[str(int(k)), _fmt(x, 6), _fmt(z, 6)] for k, x, z in zip(t, a, o)]
    note = ("Allan deviation of column '" + col + "', read as fractional-frequency values in time order (not phase), one reading per sample. "
            "Averaging factor is in samples. Normal and overlapping estimates, as defined in NIST SP 1065 and checked on the NBS Monograph 140 data set. "
            + str(len(y)) + " readings. The noise-type guess in the desktop window is not offered here: it has not been checked.")
    return {"title": "Allan deviation", "blocks": [{"type": "note", "text": note}, _cap(["Averaging factor (samples)", "Allan deviation", "Overlapping Allan deviation"], out)]}


TOOLS.append({"id": "pm_allan", "plugin_file": _PM_FILE, "plugin": "Physics & Test Measurement Suite", "field": "Physics & Test Measurement",
              "name": "Allan deviation", "about": "Oscillator or sensor stability from a column of fractional-frequency readings: normal and overlapping Allan deviation over doubling averaging times.",
              "applies": _pm_applies, "params": [{"name": "column", "label": "Column", "choices": lambda rows: _numeric_cols(rows, 9), "default": lambda rows, ch: ch[0] if ch else ""}], "run": _pm_allan})

# ---- Physical Properties Suite: grain-size statistics (Folk & Ward 1957 graphic measures)
# The formulas are Folk's own (R. L. Folk, Petrology of Sedimentary Rocks, 1968, pp. 45-48; the same equations are in the
# program listings of USGS WRI 86-4141). Checked on exact normal distributions: mean, sorting = sigma, skewness 0, kurtosis 1.
_PP_FILE = "physical_properties_suite"


def _pp_applies(rows):
    pp = _plugin(_PP_FILE)
    if pp is None:
        return False, "Physical Properties Suite is not part of this copy."
    if len(_numeric_cols(rows, 4)) < 2:
        return False, "Needs two columns of numbers (at least 4 sieve classes): the sieve opening and the weight retained on it."
    return True, ""


def _pp_grain(rows, p):
    import numpy as np
    pp = _plugin(_PP_FILE)
    G = pp.GrainSizeAnalyzer
    cols = _numeric_cols(rows, 4)
    sc, wc = p.get("size"), p.get("weight")
    if sc not in cols or wc not in cols or sc == wc:
        raise ToolError("Choose two different number columns: sieve opening and weight retained.")
    pairs, pan = [], 0.0
    for r in rows[:MAX_ROWS]:
        d, w = _num(r.get(sc)), _num(r.get(wc))
        if w is None or w < 0:
            continue
        if d is None:
            pan += w                                   # blank opening: the pan, finer than every sieve
        else:
            pairs.append((d, w))
    if len(pairs) < 4:
        raise ToolError("Needs at least 4 sieves with a weight.")
    unit = p.get("unit", "mm")
    phi = np.array([G.mm_to_phi(d) if unit == "mm" else d for d, _ in pairs], float)
    w = np.array([x for _, x in pairs], float)
    order = np.argsort(phi)                            # coarse (small phi) to fine
    phi, w = phi[order], w[order]
    if len(set(phi.tolist())) != len(phi):
        raise ToolError("Two sieves have the same opening.")
    total = w.sum() + pan
    if total <= 0:
        raise ToolError("The weights add up to zero.")
    # percentile at each sieve = % of the sample coarser than that opening, from the weights as a share of the whole sample
    cum = np.cumsum(w) / total * 100
    need = {"P5": 5, "P16": 16, "P25": 25, "P50": 50, "P75": 75, "P84": 84, "P95": 95}
    notes = []
    if cum[0] > 5:
        notes.append("More than 5 % of the sample is coarser than the coarsest sieve, so the coarse percentiles are not defined.")
    if cum[-1] < 95:
        notes.append("Less than 95 % of the sample is on the sieves (the rest is in the pan or finer), so the fine percentiles are not defined.")
    if notes:
        raise ToolError(" ".join(notes) + " The Folk & Ward measures are not given when a percentile would have to be guessed.")
    pcs = {k: float(np.interp(v, cum, phi)) for k, v in need.items()}
    r = G.folk_ward(pcs)
    out = [["Graphic mean Mz (phi)", _fmt(r["mean_phi"], 3)], ["Graphic mean (mm)", _fmt(float(r["mean_mm"]), 4)],
           ["Inclusive graphic standard deviation (phi)", _fmt(r["sorting_phi"], 3)],
           ["Inclusive graphic skewness", _fmt(r["skewness"], 3)], ["Graphic kurtosis KG", _fmt(r["kurtosis"], 3)]]
    out += [["phi" + k[1:] + " (phi)", _fmt(v, 3)] for k, v in pcs.items()]
    note = ("Folk & Ward (1957) graphic measures from the cumulative weight coarser than each sieve, interpolated linearly in phi. "
            "Each row is one sieve: its opening and the weight retained on it; a row with a weight and no opening is read as the pan. "
            + str(len(w)) + " sieves, " + _fmt(100 * pan / total, 1) + " % in the pan. Verbal classes (well sorted, etc.) are not given here: they have not been checked.")
    return {"title": "Grain-size statistics", "blocks": [{"type": "note", "text": note}, _cap(["Measure", "Value"], out)]}


TOOLS.append({"id": "pp_grain", "plugin_file": _PP_FILE, "plugin": "Physical Properties Suite", "field": "Physical Properties",
              "name": "Grain-size statistics", "about": "Folk & Ward graphic mean, sorting, skewness and kurtosis from sieve data (opening and weight retained).",
              "applies": _pp_applies,
              "params": [{"name": "size", "label": "Sieve opening column", "choices": lambda rows: _numeric_cols(rows, 4), "default": lambda rows, ch: ch[0] if ch else ""},
                         {"name": "weight", "label": "Weight retained column", "choices": lambda rows: _numeric_cols(rows, 4), "default": lambda rows, ch: ch[1] if len(ch) > 1 else (ch[0] if ch else "")},
                         {"name": "unit", "label": "Opening unit", "choices": ["mm", "phi"], "default": "mm"}], "run": _pp_grain})

# ---- Meteorology Analysis Suite: EPA Air Quality Index
# Breakpoints are EPA's (AQS table aqi_breakpoints, the 2024 PM2.5 revision, 89 FR 16202); the equation, truncation and
# rounding are those of EPA's Technical Assistance Document, whose worked examples (O3 8-hr 0.078 ppm -> 126, PM2.5 35.9 -> 102,
# CO 8.4 -> 90) are reproduced. The document's 1-hour example (0.162 ppm -> 148) disagrees with its own equation (147.49).
_MET_FILE = "meteorology_analysis_suite"
_AQI_UNITS = {"PM2.5": "ug/m3, 24-hour", "PM10": "ug/m3, 24-hour", "O3": "ppb, 8-hour", "O3_1hr": "ppb, 1-hour", "CO": "ppm, 8-hour", "SO2": "ppb, 1-hour", "NO2": "ppb, 1-hour"}


def _aqi_cols(rows):
    import re
    out = {}
    for c in (rows[0].keys() if rows else []):
        b = re.sub(r"[^a-z0-9]", "", str(c).lower())
        for suf in ("ugm3", "ppb", "ppm", "avg", "mean"):
            if b.endswith(suf) and len(b) > len(suf):
                b = b[: -len(suf)]
        key = None
        if b in ("pm25", "pm25a", "pm25 24h", "pm2524h", "pm2524hr"):
            key = "PM2.5"
        elif b in ("pm10", "pm1024h", "pm1024hr"):
            key = "PM10"
        elif b in ("o31h", "o31hr", "o31hour", "ozone1h", "ozone1hr"):
            key = "O3_1hr"
        elif b in ("o3", "o38h", "o38hr", "ozone", "ozone8h", "ozone8hr"):
            key = "O3"
        elif b in ("co", "co8h", "co8hr"):
            key = "CO"
        elif b in ("so2", "so21h", "so21hr"):
            key = "SO2"
        elif b in ("no2", "no21h", "no21hr"):
            key = "NO2"
        if key and key not in out:
            out[key] = c
    return out


def _aqi_applies(rows):
    if _plugin(_MET_FILE) is None:
        return False, "Meteorology Analysis Suite is not part of this copy."
    if not _aqi_cols(rows):
        return False, "Needs at least one pollutant column named PM2.5, PM10, O3, CO, SO2 or NO2 (O3_1hr for a 1-hour ozone value)."
    return True, ""


def _aqi_run(rows, p):
    mt = _plugin(_MET_FILE)
    A = mt.AQIAnalyzer
    cm = _aqi_cols(rows)
    labels = _sample_labels(rows)
    out, capped = [], 0
    for lab, r in zip(labels, rows[:MAX_ROWS]):
        conc = {}
        for k, c in cm.items():
            v = _num(r.get(c))
            if v is not None and v >= 0:
                conc[k] = v
        aqi, prim, cat = A.calculate_aqi(conc)
        subs = [A.calculate_subindex(v, k) for k, v in conc.items()]
        if any(x == 500 for x in subs):
            capped += 1
        out.append([lab, "" if aqi is None else str(aqi), prim or "", cat or ""] + [("" if k not in conc or A.calculate_subindex(conc[k], k) is None else str(A.calculate_subindex(conc[k], k))) for k in cm])
    if not out:
        raise ToolError("No rows.")
    note = ("US EPA Air Quality Index: each pollutant's sub-index from EPA's breakpoints (PM2.5 on the 2024 revision), the highest one is the AQI. "
            "Values must already be the averages EPA uses (units: " + "; ".join(k + " " + _AQI_UNITS[k] for k in cm) + "). Concentrations are truncated to EPA's digits and the result is rounded half up, as in EPA's Technical Assistance Document. "
            "8-hour ozone has no value above 200 ppb: give a 1-hour ozone column (O3_1hr) for those. Above the top breakpoint the AQI is capped at 500. Columns used: "
            + ", ".join(k + " (" + c + ")" for k, c in cm.items()) + ".")
    return {"title": "Air Quality Index (EPA)", "blocks": [{"type": "note", "text": note}, _cap(["Sample", "AQI", "Main pollutant", "Category"] + ["AQI " + k for k in cm], out)]}


TOOLS.append({"id": "met_aqi", "plugin_file": _MET_FILE, "plugin": "Meteorology Analysis Suite", "field": "Meteorology & Air Quality",
              "name": "Air Quality Index (EPA)", "about": "US EPA AQI from pollutant columns (PM2.5, PM10, O3, CO, SO2, NO2): sub-index per pollutant, overall AQI, main pollutant and category.",
              "applies": _aqi_applies, "params": [], "run": _aqi_run})

# ---- Materials Science Analysis Suite: BET surface area
# Range selection by the IUPAC 2015 consistency criteria (Thommes et al., Pure Appl. Chem. 87:1051, p. 1063); cross-sectional areas
# 0.162 nm2 (N2, 77 K) and 0.142 nm2 (Ar, 87 K) as recommended there. Checked on an exact BET isotherm (recovers n_m, C and the area).
_MS_FILE = "materials_science_analysis_suite"


def _ms_applies(rows):
    if _plugin(_MS_FILE) is None:
        return False, "Materials Science Analysis Suite is not part of this copy."
    if len(_numeric_cols(rows, 5)) < 2:
        return False, "Needs two columns of numbers (at least 5 points): relative pressure p/p0 and the volume adsorbed per gram (cm3 STP/g)."
    return True, ""


def _ms_bet(rows, p):
    import numpy as np
    ms = _plugin(_MS_FILE)
    B = ms.BETAnalyzer
    cols = _numeric_cols(rows, 5)
    pc, vc = p.get("pressure"), p.get("volume")
    if pc not in cols or vc not in cols or pc == vc:
        raise ToolError("Choose two different number columns: relative pressure and volume adsorbed.")
    gas = p.get("adsorbate", "N2")
    if gas not in ("N2", "Ar"):
        raise ToolError("Adsorbate must be N2 or Ar.")
    pv = [(_num(r.get(pc)), _num(r.get(vc))) for r in rows[:MAX_ROWS]]
    pv = [(a, b) for a, b in pv if a is not None and b is not None]
    x, v = np.array([a for a, _ in pv], float), np.array([b for _, b in pv], float)
    if x.max() > 1.0:
        raise ToolError("The pressure column must be relative pressure p/p0 (between 0 and 1), not pressure.")
    sel = B.rouquerol_select(x, v)
    if not sel["ok"]:
        raise ToolError("BET is not applicable to these data: " + sel["why"] + ". (IUPAC 2015, p. 1063.)")
    f = B.bet_fit(x, v, sel["range"])
    S = B.surface_area(f["V_m"], 1.0, gas)
    out = [["BET surface area (m2/g)", _fmt(S, 2)], ["Monolayer capacity V_m (cm3 STP/g)", _fmt(f["V_m"], 3)], ["C constant", _fmt(f["C"], 1)],
           ["p/p0 range used", _fmt(sel["range"][0], 4) + " to " + _fmt(sel["range"][1], 4)], ["Points in the fit", str(sel["n_points"])],
           ["R squared of the BET line", _fmt(f["r2"], 5)], ["p/p0 at the monolayer", _fmt(f["p_monolayer"], 4)]]
    notes = ["BET surface area with the fitting range chosen by the IUPAC 2015 criteria: C positive, n(1 - p/p0) still rising, and the monolayer pressure inside the range; the widest such range of consecutive points is used. "
             "Cross-sectional area " + ("0.162 nm2 (N2 at 77 K)" if gas == "N2" else "0.142 nm2 (Ar at 87 K)") + ". The volume must be per gram of sample, as cm3 STP/g."]
    if f["C"] < 50:
        notes.append("C is below 50: the monolayer point cannot be identified reliably and the BET area is questionable (IUPAC 2015, p. 1062). C below 2 means the isotherm is not suited to BET.")
    if f["C"] > 150:
        notes.append("C is above about 150: high-energy sites or narrow micropores are likely, so the BET area is an apparent value only (IUPAC 2015).")
    notes.append("Pore size (BJH) and t-plot results are not offered here: they have not been checked.")
    return {"title": "BET surface area", "blocks": [{"type": "note", "text": " ".join(notes)}, _cap(["Quantity", "Value"], out)]}


TOOLS.append({"id": "ms_bet", "plugin_file": _MS_FILE, "plugin": "Materials Science Analysis Suite", "field": "Materials Science",
              "name": "BET surface area", "about": "Specific surface area from a gas adsorption isotherm (N2 or Ar), with the fitting range chosen by the IUPAC consistency criteria.",
              "applies": _ms_applies,
              "params": [{"name": "pressure", "label": "Relative pressure p/p0 column", "choices": lambda rows: _numeric_cols(rows, 5), "default": lambda rows, ch: ch[0] if ch else ""},
                         {"name": "volume", "label": "Volume adsorbed column (cm3 STP/g)", "choices": lambda rows: _numeric_cols(rows, 5), "default": lambda rows, ch: ch[1] if len(ch) > 1 else (ch[0] if ch else "")},
                         {"name": "adsorbate", "label": "Adsorbate", "choices": ["N2", "Ar"], "default": "N2"}], "run": _ms_bet})

# ---- Thermal Analysis Suite: activation energy from runs at several heating rates
# Kissinger (peak temperature), Friedman (differential isoconversional) and Ozawa-Flynn-Wall (integral isoconversional, Doyle's
# approximation, constant 1.052). Checked on synthetic first-order runs with E = 150 kJ/mol (Kissinger 150.1, Friedman 150.0,
# OFW 150.1-150.7). The original papers and the ICTAC recommendations were not available to read, so the equations are checked
# against the Arrhenius rate law only, not against a printed example.
_TH_FILE = "thermal_analysis_suite"


def _th_applies_kiss(rows):
    if _plugin(_TH_FILE) is None:
        return False, "Thermal Analysis Suite is not part of this copy."
    if len(_numeric_cols(rows, 3)) < 2:
        return False, "Needs two columns of numbers (at least 3 rows): heating rate and peak temperature, one row per run."
    return True, ""


def _th_kissinger(rows, p):
    import numpy as np
    th = _plugin(_TH_FILE)
    cols = _numeric_cols(rows, 3)
    rc, tc = p.get("rate"), p.get("peak")
    if rc not in cols or tc not in cols or rc == tc:
        raise ToolError("Choose two different number columns: heating rate (K/min) and peak temperature (deg C).")
    pairs = [(_num(r.get(rc)), _num(r.get(tc))) for r in rows[:MAX_ROWS]]
    pairs = [(a, b) for a, b in pairs if a is not None and b is not None and a > 0]
    if len(pairs) < 3 or len({a for a, _ in pairs}) < 3:
        raise ToolError("Needs at least 3 runs with different heating rates.")
    res = th.KineticsAnalyzer.kissinger_analysis([a for a, _ in pairs], [b for _, b in pairs])
    out = [["Activation energy Ea (kJ/mol)", _fmt(res["Ea_kJ_mol"], 2)], ["R squared of the Kissinger line", _fmt(res["r2"], 5)], ["Runs", str(len(pairs))]]
    note = ("Kissinger: ln(rate / Tp^2) against 1/Tp, Ea = -slope x R. Temperatures in deg C are converted to kelvin. It assumes a single-step process "
            "and a peak temperature taken at the maximum reaction rate. With only 3 or 4 runs the uncertainty is large, and this tool does not give one.")
    return {"title": "Kissinger activation energy", "blocks": [{"type": "note", "text": note}, _cap(["Quantity", "Value"], out)]}


def _th_applies_iso(rows):
    if _plugin(_TH_FILE) is None:
        return False, "Thermal Analysis Suite is not part of this copy."
    if len(_numeric_cols(rows, 12)) < 3:
        return False, "Needs three columns of numbers (long format, one row per point): heating rate, temperature and conversion (0 to 1)."
    return True, ""


def _th_iso(rows, p):
    import numpy as np
    th = _plugin(_TH_FILE)
    cols = _numeric_cols(rows, 12)
    rc, tc, ac = p.get("rate"), p.get("temperature"), p.get("conversion")
    if len({rc, tc, ac}) < 3 or any(c not in cols for c in (rc, tc, ac)):
        raise ToolError("Choose three different number columns: heating rate (K/min), temperature (deg C) and conversion (0 to 1).")
    runs = {}
    for r in rows[:MAX_ROWS]:
        b, t, a = _num(r.get(rc)), _num(r.get(tc)), _num(r.get(ac))
        if b is not None and t is not None and a is not None and b > 0:
            runs.setdefault(b, []).append((t, a))
    runs = {b: sorted(v) for b, v in runs.items() if len(v) >= 12}
    if len(runs) < 3:
        raise ToolError("Needs at least 3 heating rates, each with at least 12 points.")
    rates = sorted(runs)
    T = [np.array([t for t, _ in runs[b]]) for b in rates]
    A = [np.array([a for _, a in runs[b]]) for b in rates]
    for b, a in zip(rates, A):
        if a.min() < -0.02 or a.max() > 1.02:
            raise ToolError("Conversion must lie between 0 and 1 (heating rate " + str(b) + " has values outside).")
        if np.any(np.diff(a) < -0.02):
            raise ToolError("Conversion must rise with temperature (heating rate " + str(b) + " does not): smooth or check the data.")
    method = p.get("method", "Friedman and OFW")
    fr = th.TGAAnalyzer.friedman_analysis(rates, T, A) if method in ("Friedman", "Friedman and OFW") else {}
    of = th.TGAAnalyzer.ofw_analysis(rates, T, A) if method in ("OFW", "Friedman and OFW") else {}
    levels = sorted(set(fr) | set(of), key=lambda k: float(k.rstrip("%")))
    if not levels:
        raise ToolError("No conversion level between 10 % and 80 % is reached by at least 3 of the runs.")
    out = [[k, _fmt(fr[k]["Ea_kJ_mol"], 1) if k in fr else "", _fmt(of[k]["Ea_kJ_mol"], 1) if k in of else ""] for k in levels]
    note = ("Isoconversional activation energy at each conversion, from " + str(len(rates)) + " heating rates (" + ", ".join(_fmt(b, 3) for b in rates) + " K/min). "
            "Friedman uses the reaction rate at each conversion; OFW (Ozawa-Flynn-Wall) uses ln(rate) against 1/T with Doyle's approximation (constant 1.052). "
            "A conversion level not reached by at least 3 runs is left out, never extrapolated. If Ea changes a lot with conversion the process has more than one step, and one number would mislead. "
            "No uncertainty is given.")
    return {"title": "Isoconversional activation energy", "blocks": [{"type": "note", "text": note}, _cap(["Conversion", "Friedman Ea (kJ/mol)", "OFW Ea (kJ/mol)"], out)]}


_TH_NUM = lambda rows: _numeric_cols(rows, 3)
TOOLS += [
    {"id": "th_kissinger", "plugin_file": _TH_FILE, "plugin": "Thermal Analysis Suite", "field": "Thermal Analysis", "name": "Kissinger activation energy",
     "about": "Activation energy from the peak temperatures of runs at different heating rates.",
     "applies": _th_applies_kiss, "params": [{"name": "rate", "label": "Heating rate column (K/min)", "choices": _TH_NUM, "default": lambda rows, ch: ch[0] if ch else ""},
                                           {"name": "peak", "label": "Peak temperature column (deg C)", "choices": _TH_NUM, "default": lambda rows, ch: ch[1] if len(ch) > 1 else (ch[0] if ch else "")}], "run": _th_kissinger},
    {"id": "th_isoconv", "plugin_file": _TH_FILE, "plugin": "Thermal Analysis Suite", "field": "Thermal Analysis", "name": "Isoconversional activation energy",
     "about": "Activation energy at each conversion (Friedman, Ozawa-Flynn-Wall) from conversion curves measured at several heating rates.",
     "applies": _th_applies_iso, "params": [{"name": "rate", "label": "Heating rate column (K/min)", "choices": lambda rows: _numeric_cols(rows, 12), "default": lambda rows, ch: ch[0] if ch else ""},
                                           {"name": "temperature", "label": "Temperature column (deg C)", "choices": lambda rows: _numeric_cols(rows, 12), "default": lambda rows, ch: ch[1] if len(ch) > 1 else (ch[0] if ch else "")},
                                           {"name": "conversion", "label": "Conversion column (0 to 1)", "choices": lambda rows: _numeric_cols(rows, 12), "default": lambda rows, ch: ch[2] if len(ch) > 2 else (ch[0] if ch else "")},
                                           {"name": "method", "label": "Method", "choices": ["Friedman and OFW", "Friedman", "OFW"], "default": "Friedman and OFW"}], "run": _th_iso},
]

# ---- Chromatography Analysis Suite: calibration curve with detection and quantitation limits
# DL = 3.3 sigma / S and QL = 10 sigma / S, sigma = residual standard deviation of the regression line, S = slope
# (ICH Q2(R1) section 6 and Q2(R2) section 3.2.3.3). Weighted fits are checked against the weighted normal equations.
_CH_FILE = "chromatography_analysis_suite"


def _ch_applies(rows):
    if _plugin(_CH_FILE) is None:
        return False, "Chromatography Analysis Suite is not part of this copy."
    if len(_numeric_cols(rows, 4)) < 2:
        return False, "Needs two columns of numbers (at least 4 standards): concentration and detector response. Rows with a response and no concentration are read as samples."
    return True, ""


def _ch_calibration(rows, p):
    import numpy as np
    ch = _plugin(_CH_FILE)
    S = ch.StandardCurveAnalyzer
    cols = _numeric_cols(rows, 4)
    cc, rc = p.get("concentration"), p.get("response")
    if cc not in cols or rc not in cols or cc == rc:
        raise ToolError("Choose two different number columns: concentration and response.")
    model = "quadratic" if p.get("model") == "Quadratic" else "linear"
    weights = {"1/x": "1/x", "1/x2": "1/x²"}.get(p.get("weighting"), None)
    labels = _sample_labels(rows[:MAX_ROWS])
    std, unk = [], []
    for lab, r in zip(labels, rows[:MAX_ROWS]):
        c, y = _num(r.get(cc)), _num(r.get(rc))
        if y is None:
            continue
        if c is not None:
            std.append((c, y))
        elif str(r.get(cc, "")).strip() == "":
            unk.append((lab, y))
    if len(std) < (4 if model == "linear" else 5):
        raise ToolError("Needs at least " + ("4" if model == "linear" else "5") + " standards with both concentration and response.")
    if len({c for c, _ in std}) < (3 if model == "linear" else 4):
        raise ToolError("Needs standards at more distinct concentrations.")
    x = np.array([c for c, _ in std], float)
    y = np.array([v for _, v in std], float)
    f = S.fit_curve(x, y, model, weights)
    if f is None:
        raise ToolError("The calibration curve could not be fitted.")
    out = [["Model", ("Quadratic" if model == "quadratic" else "Linear") + (", weighted " + weights if weights else ", unweighted")],
           ["Intercept", _sg(f["a"], 5)], ["Slope", _sg(f["b"], 5)]]
    if model == "quadratic":
        out.append(["Quadratic coefficient", _sg(f["c"], 6)])
    out += [["R squared (unweighted)", _sg(f["r2"], 5)], ["Residual standard deviation", _sg(f["resid_sd"], 5)], ["Standards", str(len(std))]]
    notes = ["Calibration by least squares" + (" weighted by " + weights if weights else "") + ". R squared is a poor test of linearity on its own: look at the residuals."]
    if model == "linear" and not weights:
        lod, loq = S.lod_loq(f)
        if lod is not None:
            out += [["Detection limit, 3.3 sigma / S", _sg(lod, 4)], ["Quantitation limit, 10 sigma / S", _sg(loq, 4)]]
            notes.append("Limits follow ICH Q2: sigma is the residual standard deviation of the regression line, S the slope. They are estimates from the calibration line only and should be confirmed with samples near the limit.")
    else:
        notes.append("Detection and quantitation limits are only given for an unweighted linear fit, the case ICH Q2 describes.")
    blocks = [{"type": "note", "text": " ".join(notes)}, _cap(["Quantity", "Value"], out)]
    if unk:
        res = []
        lo, hi = float(x.min()), float(x.max())
        for lab, yv in unk:
            xv = S.inverse_predict(yv, f)
            if xv is None or not np.isfinite(xv):
                res.append([lab, _sg(yv, 4), "", "no solution"])
                continue
            back = f["a"] + f["b"] * xv + (f["c"] * xv * xv if model == "quadratic" else 0.0)
            if abs(back - yv) > 1e-6 * max(1.0, abs(yv)):
                res.append([lab, _sg(yv, 4), "", "no solution"])
                continue
            res.append([lab, _sg(yv, 6), _sg(float(xv), 6), "" if lo <= xv <= hi else "outside the calibrated range"])
        blocks.append(_cap(["Sample", "Response", "Concentration", "Note"], res))
    return {"title": "Calibration curve", "blocks": blocks}


TOOLS.append({"id": "ch_calibration", "plugin_file": _CH_FILE, "plugin": "Chromatography Analysis Suite", "field": "Chromatography",
              "name": "Calibration curve", "about": "Calibration line or quadratic (optionally weighted 1/x or 1/x2) with ICH detection and quantitation limits, and concentrations for samples.",
              "applies": _ch_applies,
              "params": [{"name": "concentration", "label": "Concentration column", "choices": lambda rows: _numeric_cols(rows, 4), "default": lambda rows, ch: ch[0] if ch else ""},
                         {"name": "response", "label": "Response column", "choices": lambda rows: _numeric_cols(rows, 4), "default": lambda rows, ch: ch[1] if len(ch) > 1 else (ch[0] if ch else "")},
                         {"name": "model", "label": "Model", "choices": ["Linear", "Quadratic"], "default": "Linear"},
                         {"name": "weighting", "label": "Weighting", "choices": ["None", "1/x", "1/x2"], "default": "None"}], "run": _ch_calibration})

# ---- Electrochemistry Analysis Suite
# Randles-Sevcik (constant 0.4463 (F^3/RT)^0.5, 2.68648e5 at 25 C; Bard and Faulkner), Butler-Volmer fit of a polarization curve,
# and the Randles circuit (Rs + Cdl parallel to Rct + Warburg). Checked on synthetic curves with known parameters.
# Not offered: the Nicholson rate constant (its table could not be confirmed from a source) and CV peak finding.
_EC_FILE = "electrochemistry_analysis_suite"


def _ec_applies(rows, need=5, what="two columns of numbers"):
    if _plugin(_EC_FILE) is None:
        return False, "Electrochemistry Analysis Suite is not part of this copy."
    if len(_numeric_cols(rows, need)) < 2:
        return False, "Needs " + what + " (at least %d rows)." % need
    return True, ""


def _ec_cols(rows, p, names, need):
    cols = _numeric_cols(rows, need)
    pick = [p.get(n) for n in names]
    if any(c not in cols for c in pick) or len(set(pick)) != len(pick):
        raise ToolError("Choose different number columns for " + ", ".join(names) + ".")
    return pick


def _ec_pairs(rows, cols):
    out = []
    for r in rows[:MAX_ROWS]:
        v = [_num(r.get(c)) for c in cols]
        if all(x is not None for x in v):
            out.append(v)
    return out


def _ec_rs(rows, p):
    import numpy as np
    ec = _plugin(_EC_FILE)
    cv, ip = _ec_cols(rows, p, ["rate", "current"], 3)
    pts = _ec_pairs(rows, [cv, ip])
    n, A = _num(p.get("n")), _num(p.get("area"))
    C, T = _num(p.get("conc")), _num(p.get("temp"))
    if not n or n <= 0 or not A or A <= 0 or not C or C <= 0 or not T or T <= 0:
        raise ToolError("Enter positive values for electrons, electrode area, concentration and temperature.")
    pts = [(v, abs(i)) for v, i in pts if v > 0]
    if len(pts) < 3 or len({v for v, _ in pts}) < 3:
        raise ToolError("Needs peak currents at three or more different scan rates.")
    v = np.array([a for a, _ in pts]); i = np.array([b for _, b in pts])
    x = np.sqrt(v)
    slope, icpt = np.polyfit(x, i, 1)
    r2 = 1 - np.sum((i - (icpt + slope * x)) ** 2) / np.sum((i - i.mean()) ** 2)
    k = ec.CVAnalyzer.rs_constant(T) * n ** 1.5 * A * (C * 1e-6)
    D = (slope / k) ** 2
    rows_out = [["Scan rates used", str(len(pts))], ["Slope of peak current against sqrt(scan rate), A / (V/s)^0.5", _sg(slope, 5)],
                ["Intercept, A", _sg(icpt, 4)], ["R squared", _sg(r2, 5)], ["Diffusion coefficient D, cm2/s", _sg(D, 4)],
                ["D x (A C)^2, cm2/s x (cm2 mmol/L)^2 (for other area or concentration: divide by their product squared)", _sg(D * (A * C) ** 2, 4)]]
    notes = ["From the Randles-Sevcik equation for a reversible couple: slope = 0.4463 (F^3 / R T)^0.5 n^1.5 A D^0.5 C (2.68648e5 n^1.5 A D^0.5 C at 25 C), peak currents taken as absolute values, C in mmol/L converted to mol/cm3."]
    if r2 < 0.99:
        notes.append("The straight line is poor (R squared below 0.99): the couple may not be reversible and diffusion controlled, and D is then not meaningful.")
    if abs(icpt) > 0.1 * float(i.max()):
        notes.append("The intercept is more than 10 % of the largest current, which a diffusion-controlled peak should not have: check the baseline used for the peak currents.")
    notes.append("Not checked: the peak currents themselves (peak finding is not offered here) and the Nicholson rate constant.")
    return {"title": "Diffusion coefficient (Randles-Sevcik)", "blocks": [{"type": "note", "text": " ".join(notes)}, _cap(["Quantity", "Value"], rows_out)]}


def _ec_tafel(rows, p):
    import numpy as np
    ec = _plugin(_EC_FILE)
    ce, ci = _ec_cols(rows, p, ["potential", "current"], 20)
    pts = _ec_pairs(rows, [ce, ci])
    rng_ = _num(p.get("range"))
    if not rng_ or rng_ <= 0.05:
        raise ToolError("Enter a fitting range above 0.05 V.")
    E = np.array([a for a, _ in pts]); i = np.array([b for _, b in pts])
    r = ec.TafelAnalyzer.tafel_fit(E, i, -rng_, rng_, 0.03)
    if r["βa"] is None:
        raise ToolError("The Butler-Volmer fit could not be made: it needs points on both sides of the corrosion potential, between 0.03 V and the range from it, and a current that changes sign.")
    out = [["Corrosion potential Ecorr, V", _sg(r["Ecorr"], 5)], ["Anodic Tafel slope, V/decade", _sg(r["βa"], 4)],
           ["Cathodic Tafel slope, V/decade", _sg(r["βc"], 4)], ["icorr (in the units of the current column)", _sg(r["icorr"], 4)],
           ["Fit points", str(r["fit_points"])], ["RMS misfit, log10 units", _sg(r["rms_log10"], 3)]]
    if r["Rp"]:
        out.append(["Polarization resistance Rp (within 20 mV of Ecorr)", _sg(r["Rp"], 5)])
    if r["icorr_sg"]:
        out.append(["icorr from Stern-Geary, B / Rp", _sg(r["icorr_sg"], 4)])
    notes = ["Butler-Volmer equation fitted to log10 |current| between 0.03 V and the chosen range on each side of Ecorr (Ecorr also fitted). It assumes activation control: a diffusion-limited, passive or IR-distorted branch inside the range gives wrong slopes, so choose the range to avoid it. Rp includes any uncompensated solution resistance, so the Stern-Geary value is an upper bound on Rp and a lower bound on icorr when there is one."]
    if r["rms_log10"] > 0.05:
        notes.append("The misfit is large (above 0.05 decades): the curve does not follow the Butler-Volmer shape over this range; try a narrower range.")
    if not r["crossed_zero"]:
        notes.append("The current never changes sign, so Ecorr is only the potential of the smallest current.")
    notes.append("Checked on exact Butler-Volmer curves. Not checked on measured curves.")
    return {"title": "Polarization curve", "blocks": [{"type": "note", "text": " ".join(notes)}, _cap(["Quantity", "Value"], out)]}


def _ec_eis(rows, p):
    import numpy as np
    ec = _plugin(_EC_FILE)
    cf, cr, ci = _ec_cols(rows, p, ["freq", "zre", "zim"], 8)
    pts = _ec_pairs(rows, [cf, cr, ci])
    pts = [t for t in pts if t[0] > 0]
    if len(pts) < 8:
        raise ToolError("Needs at least 8 points with a positive frequency.")
    f = np.array([t[0] for t in pts]); zr = np.array([t[1] for t in pts]); zi = np.array([t[2] for t in pts])
    if p.get("sign") == "Imaginary part is -Z'' (arc above the axis)":
        zi = -zi
    elif p.get("sign") != "Imaginary part is Z'' (arc below the axis)":
        zi = -zi if np.median(zi) > 0 else zi
    if f.max() / f.min() < 100:
        raise ToolError("The frequencies cover less than two decades: the circuit parameters cannot be told apart.")
    r = ec.EISAnalyzer.fit_randles(f, zr, zi)
    Zc = r["Z_calc"]
    rel = np.abs((zr + 1j * zi) - Zc) / np.abs(zr + 1j * zi)
    out = [["Solution resistance Rs", _sg(r["Rs"], 5)], ["Charge-transfer resistance Rct", _sg(r["Rct"], 5)],
           ["Double-layer capacitance Cdl, F", _sg(r["Cdl"], 4)], ["Warburg coefficient sigma", _sg(r["sigma"], 4)],
           ["Largest relative misfit", _sg(float(rel.max()), 3)], ["Mean squared relative misfit", _sg(float(r["chi2"]), 3)],
           ["Points", str(len(f))]]
    notes = ["Randles circuit: Rs in series with Cdl in parallel with (Rct + Warburg), fitted to the real and imaginary parts, weighted by 1/|Z|. Units follow the impedance (ohm for Rs, Rct, and ohm per square root of angular frequency for sigma)."]
    if float(rel.max()) > 0.1:
        notes.append("Some points are more than 10 % off the fit: the data probably need a constant-phase element, a second arc or an inductive term, which are not offered here, so the values are only those of this circuit.")
    if r["Cdl"] > 0.4 or r["Cdl"] < 2e-11:
        notes.append("The capacitance sits at the edge of the allowed range, so it is not determined.")
    notes.append("Checked on exact Randles spectra (recovered to the digits shown, with and without a Warburg term). Not checked on measured spectra.")
    return {"title": "Impedance fit (Randles circuit)", "blocks": [{"type": "note", "text": " ".join(notes)}, _cap(["Quantity", "Value"], out)]}


_EC_SIGN = ["Detect from the data", "Imaginary part is Z'' (arc below the axis)", "Imaginary part is -Z'' (arc above the axis)"]
TOOLS += [
    {"id": "ec_randles_sevcik", "plugin_file": _EC_FILE, "plugin": "Electrochemistry Analysis Suite", "field": "Electrochemistry",
     "name": "Diffusion coefficient (Randles-Sevcik)", "about": "Diffusion coefficient from peak current against the square root of scan rate for a reversible couple.",
     "applies": lambda rows: _ec_applies(rows, 3, "a column of scan rates and a column of peak currents"),
     "params": [{"name": "rate", "label": "Scan rate column (V/s)", "choices": lambda rows: _numeric_cols(rows, 3), "default": lambda rows, ch: ch[0] if ch else ""},
                {"name": "current", "label": "Peak current column (A)", "choices": lambda rows: _numeric_cols(rows, 3), "default": lambda rows, ch: ch[1] if len(ch) > 1 else ""},
                {"name": "n", "label": "Electrons transferred", "choices": ["1", "2", "3", "4"], "default": "1"},
                {"name": "area", "label": "Electrode area (cm2)", "choices": ["0.01", "0.02", "0.0314", "0.05", "0.0707", "0.1", "0.126", "0.196", "0.25", "0.5", "1"], "default": "0.0707"},
                {"name": "conc", "label": "Concentration (mmol/L)", "choices": ["0.1", "0.5", "1", "2", "5", "10", "50", "100"], "default": "1"},
                {"name": "temp", "label": "Temperature (K)", "choices": ["278.15", "283.15", "288.15", "293.15", "298.15", "303.15", "308.15", "313.15"], "default": "298.15"}], "run": _ec_rs},
    {"id": "ec_tafel", "plugin_file": _EC_FILE, "plugin": "Electrochemistry Analysis Suite", "field": "Electrochemistry",
     "name": "Corrosion: polarization curve", "about": "Ecorr, Tafel slopes and icorr from a polarization curve by a Butler-Volmer fit, with polarization resistance.",
     "applies": lambda rows: _ec_applies(rows, 20, "a column of potential and a column of current"),
     "params": [{"name": "potential", "label": "Potential column (V)", "choices": lambda rows: _numeric_cols(rows, 20), "default": lambda rows, ch: ch[0] if ch else ""},
                {"name": "current", "label": "Current column", "choices": lambda rows: _numeric_cols(rows, 20), "default": lambda rows, ch: ch[1] if len(ch) > 1 else ""},
                {"name": "range", "label": "Fit range either side of Ecorr (V)", "choices": ["0.1", "0.15", "0.2", "0.25", "0.3", "0.4"], "default": "0.25"}], "run": _ec_tafel},
    {"id": "ec_eis", "plugin_file": _EC_FILE, "plugin": "Electrochemistry Analysis Suite", "field": "Electrochemistry",
     "name": "Impedance: Randles circuit fit", "about": "Rs, Rct, double-layer capacitance and Warburg coefficient from an impedance spectrum.",
     "applies": lambda rows: _ec_applies(rows, 8, "columns of frequency, real impedance and imaginary impedance"),
     "params": [{"name": "freq", "label": "Frequency column (Hz)", "choices": lambda rows: _numeric_cols(rows, 8), "default": lambda rows, ch: ch[0] if ch else ""},
                {"name": "zre", "label": "Real impedance column", "choices": lambda rows: _numeric_cols(rows, 8), "default": lambda rows, ch: ch[1] if len(ch) > 1 else ""},
                {"name": "zim", "label": "Imaginary impedance column", "choices": lambda rows: _numeric_cols(rows, 8), "default": lambda rows, ch: ch[2] if len(ch) > 2 else ""},
                {"name": "sign", "label": "Sign of the imaginary part", "choices": _EC_SIGN, "default": _EC_SIGN[0]}], "run": _ec_eis},
]

# ---- Physics and Test Measurement Suite: spectrum of a signal (THD, SNR, SINAD, ENOB), solar cell I-V, diode I-V
# Spectrum: bin power 2|X|^2 / (N sum(w^2)); checked against scipy.signal.periodogram and against an ideal N-bit quantizer
# (ENOB = N). Solar: Voc, Isc, Pmax by interpolation; checked against an independent single-diode solution. Diode: Shockley fit.
_PH_FILE = "physics_test_measurement_suite"
_PH_RATES = ["1", "10", "100", "1000", "8000", "10000", "44100", "48000", "100000", "1000000"]


def _ph_applies(rows, need, what):
    if _plugin(_PH_FILE) is None:
        return False, "Physics and Test Measurement Suite is not part of this copy."
    if len(_numeric_cols(rows, need)) < 1:
        return False, what
    return True, ""


def _ph_spectrum(rows, p):
    import numpy as np
    ph = _plugin(_PH_FILE)
    cols = _numeric_cols(rows, 256)
    sc = p.get("signal")
    if sc not in cols:
        raise ToolError("Choose a column of numbers (at least 256 samples) for the signal.")
    x = [_num(r.get(sc)) for r in rows[:MAX_ROWS]]
    tc = p.get("time")
    if tc and tc != "(none: use the sample rate)":
        if tc not in cols or tc == sc:
            raise ToolError("Choose a different number column for time, or none.")
        tt = [_num(r.get(tc)) for r in rows[:MAX_ROWS]]
        keep = [(a, b) for a, b in zip(tt, x) if a is not None and b is not None]
        t = np.array([a for a, _ in keep]); x = np.array([b for _, b in keep])
        dt = np.diff(t)
        if len(dt) < 255 or np.any(dt <= 0) or (dt.max() - dt.min()) > 1e-3 * abs(dt.mean()):
            raise ToolError("The time column is not evenly spaced and increasing (spacing must agree to 0.1 %), so the spectrum would be wrong. Resample the signal first.")
        fs = 1.0 / float(dt.mean()) / {"seconds": 1.0, "milliseconds": 1e-3, "microseconds": 1e-6}.get(p.get("tunit"), 1.0)
    else:
        x = np.array([v for v in x if v is not None])
        fs = float(p.get("rate"))
    if len(x) < 256:
        raise ToolError("Needs at least 256 samples.")
    x = x[:2 ** 20]
    m = ph.FFTAnalyzer.spectral_metrics(x, fs, p.get("window"), int(p.get("harmonics")))
    if m is None:
        raise ToolError("No spectral line could be found away from DC.")
    out = [["Samples", str(len(x))], ["Sample rate, Hz", _sg(fs, 6)], ["Fundamental, Hz", _sg(m["f0"], 6)],
           ["Fundamental amplitude (signal units)", _sg(m["amplitude"], 5)], ["DC level power share", _sg(m["dc_power"] / m["total_power"] * 100, 3) + " %"],
           ["THD, %", _sg(m["thd_pct"], 4)], ["SNR, dB", _sg(m["snr_db"], 4)], ["SINAD, dB", _sg(m["sinad_db"], 4)],
           ["ENOB, bits (if the signal fills the converter's full scale)", _sg(m["enob"], 4)]]
    hh = [[str(h), _sg(f, 6), _sg(np.sqrt(2 * pw), 4)] for h, f, pw in m["harmonics"]]
    notes = ["Line power is the sum of the bins around each line (the window's main lobe and first sidelobes), so the window and a frequency between bins do not change it. Noise is what remains after the DC lobe, the fundamental and the counted harmonics are removed; leakage beyond the counted bins is counted as noise, which limits a Hann window to about 60 to 70 dB below the fundamental: use a whole number of cycles for more. ENOB = (SINAD - 1.76) / 6.02 holds only if the signal reaches the full scale of the converter; for a smaller signal ENOB is under-stated.",
             "Checked: bin power against scipy's periodogram, and an ideal N-bit quantizer read as N bits to within 0.02. Not checked on a measured signal. IEEE 1241 itself was not read (paywalled)."]
    blocks = [{"type": "note", "text": " ".join(notes)}, _cap(["Quantity", "Value"], out)]
    if hh:
        blocks.append(_cap(["Harmonic", "Frequency, Hz", "Amplitude"], hh))
    return {"title": "Signal spectrum", "blocks": blocks}


def _ph_pairs(rows, p, names):
    cols = _numeric_cols(rows, 5)
    pick = [p.get(n) for n in names]
    if any(c not in cols for c in pick) or len(set(pick)) != len(pick):
        raise ToolError("Choose two different number columns: voltage and current.")
    out = []
    for r in rows[:MAX_ROWS]:
        v = [_num(r.get(c)) for c in pick]
        if all(a is not None for a in v):
            out.append(v)
    return out


def _ph_solar(rows, p):
    import numpy as np
    ph = _plugin(_PH_FILE)
    pts = _ph_pairs(rows, p, ["voltage", "current"])
    r = ph.IVAnalyzer.solar_parameters(np.array([a for a, _ in pts]), np.array([b for _, b in pts]), float(p.get("area")), float(p.get("irradiance")))
    if r is None:
        raise ToolError("The curve needs points on both sides of 0 V, a photocurrent at 0 V and a current that falls through zero (Voc).")
    out = [["Short-circuit current Isc, A", _sg(r["Isc_A"], 5)], ["Open-circuit voltage Voc, V", _sg(r["Voc_V"], 5)],
           ["Maximum power Pmax, W", _sg(r["Pmax_W"], 5)], ["Voltage at maximum power, V", _sg(r["Vmp_V"], 5)],
           ["Current at maximum power, A", _sg(r["Imp_A"], 5)], ["Fill factor", _sg(r["FF"], 4)],
           ["Efficiency, %", _sg(r["efficiency_pct"], 4)]]
    notes = ["Voc and Isc are interpolated where current and voltage cross zero; the maximum power point is the best measured point between 0 V and Voc, so the sampling limits its resolution. Efficiency = Pmax / (irradiance x area), with the irradiance and the active area you chose: it is only a standard-conditions efficiency if the measurement was made under them. Currents recorded with the photocurrent negative are flipped.",
             "Checked against an independent solution of the single-diode model (Voc, Isc, Pmax, FF to 1e-5). Not checked on measured curves."]
    return {"title": "Solar cell I-V", "blocks": [{"type": "note", "text": " ".join(notes)}, _cap(["Quantity", "Value"], out)]}


def _ph_diode(rows, p):
    import numpy as np
    ph = _plugin(_PH_FILE)
    pts = _ph_pairs(rows, p, ["voltage", "current"])
    T = float(p.get("temp"))
    vmin = float(p.get("vmin"))
    vmax = None if p.get("vmax") == "no limit" else float(p.get("vmax"))
    Vt = ph.IVAnalyzer.vt(T)
    r = ph.IVAnalyzer.fit_diode(np.array([a for a, _ in pts]), np.array([b for _, b in pts]), Vt, vmin, vmax)
    if r is None:
        raise ToolError("Needs at least 4 points with positive current in the chosen voltage range, rising with voltage.")
    out = [["Saturation current Is, A", _sg(r["Is_A"], 4)], ["Ideality factor n", _sg(r["n"], 4)], ["R squared (of ln I)", _sg(r["r2"], 5)],
           ["Points used", str(r["points"])], ["Thermal voltage kT/q, V", _sg(Vt, 5)]]
    notes = ["ln I = ln(Is (exp(V / (n kT/q)) - 1)) fitted to the points with positive current between the chosen voltages. Series resistance is not modelled: it bends the curve at high current and raises n, so set the upper voltage below that region. The ideality factor is only meaningful over a stretch where ln I is straight in V.",
             "Checked on exact Shockley curves (Is and n recovered). Not checked on measured curves."]
    return {"title": "Diode I-V", "blocks": [{"type": "note", "text": " ".join(notes)}, _cap(["Quantity", "Value"], out)]}


_PH_NONE = "(none: use the sample rate)"
_PH_VCOLS = lambda rows: _numeric_cols(rows, 5)
TOOLS += [
    {"id": "phys_spectrum", "plugin_file": _PH_FILE, "plugin": "Physics & Test Measurement Suite", "field": "Physics & Test Measurement",
     "name": "Signal spectrum: THD, SNR, SINAD, ENOB", "about": "Fundamental, harmonics, noise, THD, SNR, SINAD and effective bits of a sampled signal.",
     "applies": lambda rows: _ph_applies(rows, 256, "Needs a column of at least 256 samples."),
     "params": [{"name": "signal", "label": "Signal column", "choices": lambda rows: _numeric_cols(rows, 256), "default": lambda rows, ch: ch[-1] if ch else ""},
                {"name": "time", "label": "Time column", "choices": lambda rows: [_PH_NONE] + _numeric_cols(rows, 256), "default": _PH_NONE},
                {"name": "tunit", "label": "Time unit", "choices": ["seconds", "milliseconds", "microseconds"], "default": "seconds"},
                {"name": "rate", "label": "Sample rate if no time column (Hz)", "choices": _PH_RATES, "default": "1000"},
                {"name": "window", "label": "Window", "choices": ["hanning", "blackman", "flattop", "none"], "default": "hanning"},
                {"name": "harmonics", "label": "Harmonics counted", "choices": ["3", "5", "7", "9"], "default": "5"}], "run": _ph_spectrum},
    {"id": "phys_solar", "plugin_file": _PH_FILE, "plugin": "Physics & Test Measurement Suite", "field": "Physics & Test Measurement",
     "name": "Solar cell I-V", "about": "Voc, Isc, maximum power, fill factor and efficiency from an illuminated I-V curve.",
     "applies": lambda rows: _ph_applies(rows, 5, "Needs two columns of numbers (at least 5 points): voltage and current."),
     "params": [{"name": "voltage", "label": "Voltage column (V)", "choices": _PH_VCOLS, "default": lambda rows, ch: ch[0] if ch else ""},
                {"name": "current", "label": "Current column (A)", "choices": _PH_VCOLS, "default": lambda rows, ch: ch[1] if len(ch) > 1 else ""},
                {"name": "area", "label": "Active area (cm2)", "choices": ["0.01", "0.04", "0.09", "0.1", "0.25", "0.5", "1", "2", "4", "6.25", "25", "100", "243"], "default": "1"},
                {"name": "irradiance", "label": "Irradiance (W/m2)", "choices": ["1000", "800", "500", "200", "100"], "default": "1000"}], "run": _ph_solar},
    {"id": "phys_diode", "plugin_file": _PH_FILE, "plugin": "Physics & Test Measurement Suite", "field": "Physics & Test Measurement",
     "name": "Diode I-V: ideality factor", "about": "Saturation current and ideality factor from a forward I-V curve.",
     "applies": lambda rows: _ph_applies(rows, 5, "Needs two columns of numbers (at least 5 points): voltage and current."),
     "params": [{"name": "voltage", "label": "Voltage column (V)", "choices": _PH_VCOLS, "default": lambda rows, ch: ch[0] if ch else ""},
                {"name": "current", "label": "Current column (A)", "choices": _PH_VCOLS, "default": lambda rows, ch: ch[1] if len(ch) > 1 else ""},
                {"name": "temp", "label": "Temperature (K)", "choices": ["250", "273.15", "290", "293.15", "295", "298.15", "300", "310", "323.15", "350", "400"], "default": "300"},
                {"name": "vmin", "label": "Lowest voltage used (V)", "choices": ["0", "0.05", "0.1", "0.2", "0.3", "0.4", "0.5"], "default": "0.1"},
                {"name": "vmax", "label": "Highest voltage used (V)", "choices": ["no limit", "0.3", "0.4", "0.5", "0.6", "0.7", "0.8", "1"], "default": "no limit"}], "run": _ph_diode},
]

# ---- Physical Properties Suite, second part: settling velocity, size distribution, particle shape
# Settling: Stokes (exact), Ferguson-Church (C1 18, C2 1.0 for sieve diameters, Ferguson and Church 2004 table), Rubey 1933 and
# Dietrich 1982 (R1, R2, R3 as in two published implementations; the roundness exponent is not offered: roundness is fixed at 3.5).
# Size distribution: percent finer by class, d10/d50/d90 by interpolating ln(size), Rosin-Rammler on the percent finer, log-normal moments.
# Shape: Zingg (1935) classes from b/a and c/b against 2/3 (Pettijohn 1975 table); sphericity index (c^2/ab)^(1/3).
def _pp2_cols(rows, p, names, need):
    cols = _numeric_cols(rows, need)
    pick = [p.get(n) for n in names]
    if any(c not in cols for c in pick) or len(set(pick)) != len(pick):
        raise ToolError("Choose different number columns for " + ", ".join(names) + ".")
    return pick


def _pp_settling(rows, p):
    import numpy as np
    pp = _plugin(_PP_FILE)
    S = pp.SettlingVelocityAnalyzer
    (dc,) = _pp2_cols(rows, p, ["diameter"], 1)
    d = [_num(r.get(dc)) for r in rows[:MAX_ROWS]]
    d = [x for x in d if x is not None and x > 0]
    if not d:
        raise ToolError("No positive grain diameters in that column.")
    d = d[:200]
    rho_s, T, csf = float(p.get("density")), float(p.get("temp")), float(p.get("csf"))
    rho_f, mu, nu = S._fluid_props(None, None, T)
    out = []
    for dm in d:
        x = dm / 1000.0
        ws_st, re_st = S.stokes(x, rho_s, T_C=T)
        ws_fc, _ = S.ferguson_church(x, rho_s, T_C=T)
        ws_ru, _ = S.rubey(x, rho_s, T_C=T)
        ws_di, _ = S.dietrich(x, rho_s, T_C=T, CSF=csf, P=3.5)
        out.append([_sg(dm, 5), _sg(ws_st * 100, 4) + ("" if re_st < 0.5 else " (Re > 0.5: too high)"), _sg(ws_fc * 100, 4), _sg(ws_ru * 100, 4), _sg(ws_di * 100, 4)])
    notes = ["Settling velocities in cm/s for single grains in still water at %s C (density %s kg/m3, viscosity %s mPa s). Stokes is only valid below a particle Reynolds number of 0.5; Ferguson-Church uses C1 = 18 and C2 = 1.0 (natural grains, sieve diameters); Rubey (1933) is the sphere-like form; Dietrich (1982) uses the Corey shape factor you chose and average roundness 3.5." % (_sg(T, 4), _sg(rho_s, 5), _sg(mu * 1000, 4)),
             "Checked: Stokes exactly, Rubey and Ferguson-Church reduce to Stokes for small grains and to the turbulent limit for large ones, Dietrich equals an independent implementation of the published equations and agrees with Ferguson-Church within about 16 % from 0.06 to 2 mm. Dietrich's original paper could not be read (not freely available). Water properties are for fresh water, roughly 0 to 40 C."]
    return {"title": "Settling velocity", "blocks": [{"type": "note", "text": " ".join(notes)}, _cap(["Diameter, mm", "Stokes, cm/s", "Ferguson-Church, cm/s", "Rubey, cm/s", "Dietrich, cm/s"], out)]}


def _pp_psd(rows, p):
    import numpy as np
    pp = _plugin(_PP_FILE)
    P = pp.PSDAnalyzer
    dc, fc = _pp2_cols(rows, p, ["size", "frequency"], 5)
    pts = []
    for r in rows[:MAX_ROWS]:
        a, b = _num(r.get(dc)), _num(r.get(fc))
        if a is not None and b is not None and a > 0 and b >= 0:
            pts.append((a, b))
    if len(pts) < 5 or sum(b for _, b in pts) <= 0:
        raise ToolError("Needs at least 5 size classes with a positive size and a mass or percentage.")
    d = np.array([a for a, _ in pts]); f = np.array([b for _, b in pts])
    if len(set(d.tolist())) != len(d):
        raise ToolError("Each size must appear once.")
    cum = P.cumulative_from_frequency(d, f)
    pc = P.percentile_diameters(d, cum)
    ln = P.fit_lognormal(d, f)
    rr = P.fit_rosin_rammler(d, cum)
    out = [["d10, mm", _sg(pc["d10"], 5) if pc["d10"] else "outside the data"], ["d50, mm", _sg(pc["d50"], 5) if pc["d50"] else "outside the data"],
           ["d90, mm", _sg(pc["d90"], 5) if pc["d90"] else "outside the data"], ["Span (d90 - d10) / d50", _sg(pc["span"], 4) if pc["span"] else ""],
           ["Log-normal: median (geometric mean), mm", _sg(ln["d50_mm"], 5)], ["Log-normal: geometric standard deviation", _sg(ln["gsd"], 4)]]
    if rr["n"] == rr["n"]:
        out += [["Rosin-Rammler: uniformity n", _sg(rr["n"], 4)], ["Rosin-Rammler: characteristic size d' (63.2 % finer), mm", _sg(rr["d_prime_mm"], 5)],
                ["Rosin-Rammler: R squared of the straight line", _sg(rr["r2"], 4)]]
    notes = ["Each row is a size class: its upper size limit (laser-diffraction style) and the mass or percentage in it; the percent finer at a size is the mass in classes of that size or smaller, in any row order. d-values interpolate ln(size) against the percent finer; one outside the measured range is not given. For sieves, put each weight against the opening it PASSED, not the opening that retained it. The log-normal values are the mass-weighted moments of ln(size) using the class sizes as given, so coarse classes are over-stated by up to half a class width. Rosin-Rammler is F = 1 - exp(-(d/d')^n) on the percent finer, fitted by a straight line in ln(-ln(1-F)) against ln d over the points between 0.5 and 99.5 %.",
             "Checked on exact log-normal and Rosin-Rammler distributions, in either row order. ISO 9276 and ISO 13320 were not read (paywalled). Not checked on measured data."]
    return {"title": "Particle size distribution", "blocks": [{"type": "note", "text": " ".join(notes)}, _cap(["Quantity", "Value"], out)]}


def _pp_shape(rows, p):
    import numpy as np
    pp = _plugin(_PP_FILE)
    Z = pp.ShapeAnalyzer
    ca, cb, cc = _pp2_cols(rows, p, ["a", "b", "c"], 3)
    ax = []
    for r in rows[:MAX_ROWS]:
        v = [_num(r.get(x)) for x in (ca, cb, cc)]
        if all(x is not None and x > 0 for x in v):
            ax.append(sorted(v, reverse=True))
    if len(ax) < 1:
        raise ToolError("No row has three positive axis lengths.")
    A = np.array(ax)
    a, b, c = A[:, 0], A[:, 1], A[:, 2]
    r1, r2, cls_ = Z.zingg_class(a, b, c)
    psi = Z.sphericity_index(a, b, c)
    names = ["Sphere", "Disc", "Rod", "Blade"]
    cnt = [[n, str(int(np.sum(cls_ == n))), _sg(100.0 * np.sum(cls_ == n) / len(a), 3)] for n in names]
    out = [["Particles", str(len(a))], ["Mean b/a", _sg(float(r1.mean()), 4)], ["Mean c/b", _sg(float(r2.mean()), 4)],
           ["Mean sphericity index (c^2/ab)^(1/3)", _sg(float(psi.mean()), 4)]]
    notes = ["Each row's three lengths are sorted so that a is the longest, b the intermediate and c the shortest axis. Zingg (1935) classes: b/a and c/b against 2/3: both above = sphere (equant); b/a above and c/b below = disc (oblate); b/a below and c/b above = rod (prolate); both below = blade. The sphericity index (c^2/ab)^(1/3) is an axis-ratio index, not Wadell's true sphericity (which needs the surface area).",
             "Checked on constructed particles of each class. The Sneed and Folk elongation index is not offered (its definition could not be confirmed)."]
    return {"title": "Particle shape", "blocks": [{"type": "note", "text": " ".join(notes)}, _cap(["Quantity", "Value"], out), _cap(["Zingg class", "Particles", "Share, %"], cnt)]}


_PP_NUM = lambda rows: _numeric_cols(rows, 5)
TOOLS += [
    {"id": "pp_settling", "plugin_file": _PP_FILE, "plugin": "Physical Properties Suite", "field": "Physical Properties",
     "name": "Settling velocity of grains", "about": "Still-water settling velocity of grains by Stokes, Ferguson-Church, Rubey and Dietrich.",
     "applies": lambda rows: (True, "") if len(_numeric_cols(rows, 1)) >= 1 and _plugin(_PP_FILE) is not None else (False, "Needs a column of grain diameters in mm."),
     "params": [{"name": "diameter", "label": "Grain diameter column (mm)", "choices": lambda rows: _numeric_cols(rows, 1), "default": lambda rows, ch: ch[0] if ch else ""},
                {"name": "density", "label": "Grain density (kg/m3)", "choices": ["2650", "2500", "2700", "2800", "3000", "1200", "1050"], "default": "2650"},
                {"name": "temp", "label": "Water temperature (C)", "choices": ["0", "5", "10", "15", "20", "25", "30", "35", "40"], "default": "20"},
                {"name": "csf", "label": "Corey shape factor (Dietrich)", "choices": ["0.3", "0.4", "0.5", "0.6", "0.7", "0.8", "0.9", "1"], "default": "0.7"}], "run": _pp_settling},
    {"id": "pp_psd", "plugin_file": _PP_FILE, "plugin": "Physical Properties Suite", "field": "Physical Properties",
     "name": "Particle size distribution", "about": "d10, d50, d90, span, Rosin-Rammler and log-normal parameters from size classes and their mass or percentage.",
     "applies": lambda rows: (True, "") if len(_numeric_cols(rows, 5)) >= 2 and _plugin(_PP_FILE) is not None else (False, "Needs two columns of numbers (at least 5 classes): size class and the mass or percentage in it."),
     "params": [{"name": "size", "label": "Size column (upper limit of the class, mm)", "choices": _PP_NUM, "default": lambda rows, ch: ch[0] if ch else ""},
                {"name": "frequency", "label": "Mass or percentage column", "choices": _PP_NUM, "default": lambda rows, ch: ch[1] if len(ch) > 1 else ""}], "run": _pp_psd},
    {"id": "pp_shape", "plugin_file": _PP_FILE, "plugin": "Physical Properties Suite", "field": "Physical Properties",
     "name": "Particle shape (Zingg)", "about": "Zingg classes and sphericity index from the three axis lengths of each particle.",
     "applies": lambda rows: (True, "") if len(_numeric_cols(rows, 3)) >= 3 and _plugin(_PP_FILE) is not None else (False, "Needs three columns of numbers: the long, intermediate and short axis of each particle."),
     "params": [{"name": "a", "label": "Axis column 1", "choices": lambda rows: _numeric_cols(rows, 3), "default": lambda rows, ch: ch[0] if ch else ""},
                {"name": "b", "label": "Axis column 2", "choices": lambda rows: _numeric_cols(rows, 3), "default": lambda rows, ch: ch[1] if len(ch) > 1 else ""},
                {"name": "c", "label": "Axis column 3", "choices": lambda rows: _numeric_cols(rows, 3), "default": lambda rows, ch: ch[2] if len(ch) > 2 else ""}], "run": _pp_shape},
]

# ---- Meteorology Analysis Suite, second part: wind rose and vector-mean wind, solar position, extraterrestrial radiation, reference evapotranspiration
# Sources actually read: FAO Irrigation and Drainage Paper 56 (Allen et al. 1998; fao.org/4/x0490e: Eqs 7, 8, 11, 12, 13, 17, 21-25, 34, 37, 38, 39, 52 and worked Examples 3, 8, 11, 12, 18, 20)
# and the NOAA GML solar calculation equations (gml.noaa.gov/grad/solcalc/solareqns.PDF). Vector mean wind direction is checked analytically (350 and 10 degrees).
# Not offered: Haurwitz and ASHRAE clear-sky irradiance, diffuse radiation, air mass (no free primary source read), dew point, heat index, humidity conversions (not in the plugin).
import datetime as _dt


def _met_pick(ch, *keys, pos=0):
    for k in keys:
        for c in ch:
            if k in str(c).lower().replace(" ", "").replace("_", ""):
                return c
    return ch[pos] if len(ch) > pos else ""


def _met_applies_cols(n, msg):
    return lambda rows: (True, "") if len(_numeric_cols(rows, 1)) >= n and _plugin(_MET_FILE) is not None else (False, msg)


def _met_cols(rows, p, names, lo=1):
    cols = _numeric_cols(rows, lo)
    pick = [p.get(n) for n in names]
    if any(c not in cols for c in pick) or len(set(pick)) != len(pick):
        raise ToolError("Choose a different number column for each of: " + ", ".join(names) + ".")
    return pick


_MET_COMPASS = {8: ["N", "NE", "E", "SE", "S", "SW", "W", "NW"],
                16: ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"]}


def _met_wind(rows, p):
    import numpy as np
    A = _plugin(_MET_FILE).WindRoseAnalyzer
    dc, sc = _met_cols(rows, p, ["direction", "speed"])
    n = int(p.get("sectors"))
    d, s = [], []
    for r in rows[:MAX_ROWS]:
        a, b = _num(r.get(dc)), _num(r.get(sc))
        if a is not None and b is not None and b >= 0:
            d.append(a); s.append(b)
    if len(d) < 5:
        raise ToolError("Needs at least 5 rows with a direction and a speed.")
    d = np.array(d); s = np.array(s)
    ro = A.wind_rose(d, s, bins_dir=n, bins_speed=[0, 2, 4, 6, 8, 10, np.inf])
    vm = A.vector_mean_wind(d, s)
    um = A.vector_mean_wind(d)
    fr = ro["frequencies"].sum(axis=1)
    lab = _MET_COMPASS.get(n, [_sg(c, 4) for c in ro["dir_centers"]])
    top = int(np.argmax(fr))
    out = [["Records used", str(len(d))], ["Calm (speed below 0.5 m/s), %", _sg(ro["calm_percentage"], 4)],
           ["Mean speed (scalar), m/s", _sg(vm["scalar_mean_speed"], 4)], ["Vector-mean speed, m/s", _sg(vm["vector_mean_speed"], 4)],
           ["Vector-mean direction (speed-weighted), degrees", _sg(vm["direction"], 4) if vm["direction"] is not None else "undefined (winds cancel)"],
           ["Unit-vector mean direction, degrees", _sg(um["direction"], 4) if um["direction"] is not None else "undefined (winds cancel)"],
           ["Steadiness (vector / scalar mean speed)", _sg(vm["steadiness"], 3)], ["Most frequent sector", lab[top] + " (" + _sg(fr[top], 3) + " % of non-calm)"]]
    tab = [[lab[i], _sg(ro["dir_centers"][i], 4), _sg(fr[i], 4), _sg(ro["mean_speed_by_dir"][i], 4) if fr[i] > 0 else ""] for i in range(n)]
    note = ("Directions are where the wind blows FROM, in degrees clockwise from north. Sectors are centred on the compass points (the N sector is 348.75 to 11.25 degrees for 16 sectors); 360 counts as north. "
            "The mean direction is the direction of the average wind vector (u = -S sin d, v = -S cos d), never the arithmetic mean of angles. Sector shares are percent of the non-calm records and add to 100; the calm share is of all records. "
            "Rows without a direction or speed are left out. Checked: 350 and 10 degrees average to north, opposite winds cancel, every record lands in exactly one sector. The 0.5 m/s calm limit is the plugin's own choice and was not checked against a standard.")
    return {"title": "Wind rose and vector-mean wind", "blocks": [{"type": "note", "text": note}, _cap(["Quantity", "Value"], out),
                                                                   _cap(["Sector", "Centre, degrees", "Share of non-calm, %", "Mean speed, m/s"], tab)]}


def _met_solar(rows, p):
    S = _plugin(_MET_FILE).SolarRadiationAnalyzer
    lat, lon, tz = float(p.get("lat")), float(p.get("lon")), float(p.get("tz"))
    mo, dy = int(p.get("month")), int(p.get("day"))
    try:
        base = _dt.datetime(2023, mo, dy)
    except ValueError:
        raise ToolError("That day does not exist in that month.")
    out, best = [], None
    for h in range(24):
        pos = S.solar_position(lat, lon, _dt.datetime(2023, mo, dy, h, 0), tz)
        out.append([f"{h:02d}:00", _sg(pos["elevation"], 4), _sg(pos["azimuth"], 4) if pos["elevation"] > 0 else "below horizon"])
        best = pos if best is None or pos["elevation"] > best["elevation"] else best
    pos12 = S.solar_position(lat, lon, _dt.datetime(2023, mo, dy, 12, 0), tz)
    info = [["Declination at noon, degrees", _sg(pos12["declination"], 4)], ["Equation of time at noon, minutes", _sg(pos12["equation_of_time_min"], 4)],
            ["Highest hourly elevation, degrees", _sg(best["elevation"], 4)]]
    note = ("Sun elevation above the horizon and azimuth (clockwise from north) on the hour, local clock time, from the NOAA GML equations (equation of time and declination series; true solar time = clock time + equation of time + 4 x longitude - 60 x time zone). "
            "Geometric elevation: no atmospheric refraction. Longitude is east positive; the time zone is hours ahead of UTC, without daylight saving unless you add it. Checked: the sun is due south at solar noon in the northern mid-latitudes, noon elevation equals 90 minus the distance from the declination, "
            "moving the longitude by 15 degrees and the zone by 1 hour gives the same sun, and the declination at the solstices is 23.4 degrees. The equation of time was not compared against an independent ephemeris. Accuracy of the NOAA series is not stated by NOAA in the page read.")
    return {"title": "Solar position through the day", "blocks": [{"type": "note", "text": note}, _cap(["Quantity", "Value"], info), _cap(["Local time", "Elevation, degrees", "Azimuth, degrees"], out)]}


def _met_ra(rows, p):
    E = _plugin(_MET_FILE).ETAnalyzer
    (dc,) = _met_cols(rows, p, ["day"])
    lat = float(p.get("lat"))
    out = []
    for r in rows[:MAX_ROWS]:
        j = _num(r.get(dc))
        if j is None or not 1 <= j <= 366:
            continue
        ra = E.extraterrestrial_radiation(lat, j)
        out.append([_sg(j, 4), _sg(ra, 4), _sg(ra * 0.408, 4), _sg(E.daylight_hours(lat, j), 4)])
    if not out:
        raise ToolError("No day numbers between 1 and 366 in that column.")
    note = ("Extraterrestrial radiation Ra from FAO-56 Eq. 21 (solar constant 0.0820 MJ/m2/min, inverse Earth-Sun distance Eq. 23, declination Eq. 24, sunset hour angle Eq. 25) and the maximum daylight hours N = 24/pi x sunset hour angle (Eq. 34). "
            "Mm/day is the equivalent evaporation (Ra x 0.408). Checked against the FAO worked example (20 S, 3 September: 32.2 MJ/m2/day) and the Ra values of Examples 18 and 20 (41.09 and 40.55). Day length at polar latitudes is 0 or 24 hours by the clipping of the sunset angle.")
    return {"title": "Extraterrestrial radiation (FAO-56)", "blocks": [{"type": "note", "text": note}, _cap(["Day of year", "Ra, MJ/m2/day", "Ra, mm/day", "Daylight, h"], out)]}


def _met_hg(rows, p):
    E = _plugin(_MET_FILE).ETAnalyzer
    tn, tx, dc = _met_cols(rows, p, ["tmin", "tmax", "day"])
    lat = float(p.get("lat"))
    out = []
    for r in rows[:MAX_ROWS]:
        a, b, j = _num(r.get(tn)), _num(r.get(tx)), _num(r.get(dc))
        if a is None or b is None or j is None or b < a or not 1 <= j <= 366:
            continue
        ra = E.extraterrestrial_radiation(lat, j)
        out.append([_sg(j, 4), _sg((a + b) / 2, 4), _sg(ra, 4), _sg(E.hargreaves_eto(a, b, (a + b) / 2, ra), 4)])
    if not out:
        raise ToolError("No rows with Tmin <= Tmax and a day number from 1 to 366.")
    note = ("Hargreaves ETo = 0.0023 (Tmean + 17.8) (Tmax - Tmin)^0.5 Ra, FAO-56 Eq. 52, with Ra in mm/day (the MJ/m2/day value x 0.408) and Tmean = (Tmax + Tmin) / 2. "
            "FAO says the equation should be verified in each region, underpredicts at wind speeds above 3 m/s and overpredicts at high humidity. Checked against the FAO example (Lyon, July: Tmax 26.6, Tmin 14.8, Ra 40.55 gives 5.0 mm/day).")
    return {"title": "Reference evapotranspiration, Hargreaves", "blocks": [{"type": "note", "text": note}, _cap(["Day of year", "Tmean, C", "Ra, MJ/m2/day", "ETo, mm/day"], out)]}


def _met_pm(rows, p):
    E = _plugin(_MET_FILE).ETAnalyzer
    tn, tx, hx, hn, uc, rc, dc = _met_cols(rows, p, ["tmin", "tmax", "rhmax", "rhmin", "u2", "rs", "day"])
    lat, z = float(p.get("lat")), float(p.get("alt"))
    P = E.atmospheric_pressure(z)
    out = []
    for r in rows[:MAX_ROWS]:
        v = [_num(r.get(c)) for c in (tn, tx, hx, hn, uc, rc, dc)]
        if any(x is None for x in v):
            continue
        a, b, rhx, rhn, u2, rs, j = v
        if b < a or not (0 <= rhn <= rhx <= 100) or u2 < 0 or rs < 0 or not 1 <= j <= 366:
            continue
        et_x, et_n = E.saturation_vapor_pressure(b), E.saturation_vapor_pressure(a)
        es = (et_x + et_n) / 2
        ea = (et_n * rhx / 100 + et_x * rhn / 100) / 2
        ra = E.extraterrestrial_radiation(lat, j)
        rso = (0.75 + 2e-5 * z) * ra
        rn = E.net_radiation(rs, 0.23, E.net_longwave(b, a, ea, rs, rso))
        tm = (a + b) / 2
        out.append([_sg(j, 4), _sg(es, 4), _sg(ea, 4), _sg(rn, 4), _sg(E.penman_monteith_eto(tm, rn, 0.0, u2, es, ea, P), 4)])
    if not out:
        raise ToolError("No complete row: every row needs Tmin <= Tmax, RHmin <= RHmax within 0-100 %, wind speed, Rs and a day number.")
    note = ("FAO-56 Penman-Monteith daily ETo (Eq. 6) with Tmean = (Tmax + Tmin) / 2, es the mean of the saturation pressures at Tmax and Tmin (Eq. 12), ea from RHmax with e(Tmin) and RHmin with e(Tmax) (Eq. 17), pressure from altitude (%s kPa; Eq. 7), "
            "Rns = 0.77 Rs, net longwave by Eq. 39 with clear-sky Rso = (0.75 + 2e-5 z) Ra (Eq. 37), albedo 0.23 (grass), G = 0. Wind speed must be at 2 m height in m/s and Rs in MJ/m2/day. Checked: reproduces FAO Example 18 (Uccle, 6 July: ETo 3.88 mm/day, Rn 13.28, es 1.997, ea 1.409). "
            "Not checked on other climates; Rs is taken as given, so it is not estimated from sunshine hours." % _sg(P, 4))
    return {"title": "Reference evapotranspiration, FAO Penman-Monteith", "blocks": [{"type": "note", "text": note}, _cap(["Day of year", "es, kPa", "ea, kPa", "Rn, MJ/m2/day", "ETo, mm/day"], out)]}


_MET_NUM = lambda rows: _numeric_cols(rows, 1)
_MET_LAT = [str(x) for x in range(-90, 91, 5)]
_MET_PLUG = {"plugin_file": _MET_FILE, "plugin": "Meteorology Analysis Suite", "field": "Meteorology & Air Quality"}
TOOLS += [
    dict(_MET_PLUG, id="met_wind", name="Wind rose and vector-mean wind", about="Sector frequencies, calm share, vector-mean wind direction and speed from direction and speed columns.",
         applies=_met_applies_cols(2, "Needs two columns of numbers: wind direction (degrees, where the wind comes from) and wind speed (m/s)."),
         params=[{"name": "direction", "label": "Wind direction column (degrees)", "choices": _MET_NUM, "default": lambda rows, ch: _met_pick(ch, "dir", "wd")},
                 {"name": "speed", "label": "Wind speed column (m/s)", "choices": _MET_NUM, "default": lambda rows, ch: _met_pick(ch, "speed", "ws", pos=1)},
                 {"name": "sectors", "label": "Number of sectors", "choices": ["8", "16"], "default": "16"}], run=_met_wind),
    dict(_MET_PLUG, id="met_solar", name="Solar position through a day", about="Sun elevation and azimuth by the hour for a place and date (NOAA equations).",
         applies=lambda rows: (True, "") if _plugin(_MET_FILE) is not None else (False, "Meteorology Analysis Suite is not part of this copy."),
         params=[{"name": "lat", "label": "Latitude (degrees north)", "choices": _MET_LAT, "default": "45"},
                 {"name": "lon", "label": "Longitude (degrees east)", "choices": [str(x) for x in range(-180, 181, 5)], "default": "0"},
                 {"name": "tz", "label": "Clock time zone (hours ahead of UTC)", "choices": [str(x) for x in range(-12, 15)], "default": "0"},
                 {"name": "month", "label": "Month", "choices": [str(x) for x in range(1, 13)], "default": "6"},
                 {"name": "day", "label": "Day of month", "choices": [str(x) for x in range(1, 32)], "default": "21"}], run=_met_solar),
    dict(_MET_PLUG, id="met_ra", name="Extraterrestrial radiation and day length (FAO-56)", about="Ra and maximum daylight hours for each day-of-year in a column, at a chosen latitude.",
         applies=_met_applies_cols(1, "Needs a column of day-of-year numbers (1 to 366)."),
         params=[{"name": "day", "label": "Day-of-year column", "choices": _MET_NUM, "default": lambda rows, ch: _met_pick(ch, "day", "doy", "j")},
                 {"name": "lat", "label": "Latitude (degrees north)", "choices": _MET_LAT, "default": "45"}], run=_met_ra),
    dict(_MET_PLUG, id="met_hargreaves", name="Reference evapotranspiration (Hargreaves)", about="Daily ETo from Tmin, Tmax and day of year (FAO-56 Eq. 52).",
         applies=_met_applies_cols(3, "Needs three columns of numbers: minimum temperature, maximum temperature and day of year."),
         params=[{"name": "tmin", "label": "Minimum temperature column (C)", "choices": _MET_NUM, "default": lambda rows, ch: _met_pick(ch, "tmin", "min")},
                 {"name": "tmax", "label": "Maximum temperature column (C)", "choices": _MET_NUM, "default": lambda rows, ch: _met_pick(ch, "tmax", "max", pos=1)},
                 {"name": "day", "label": "Day-of-year column", "choices": _MET_NUM, "default": lambda rows, ch: _met_pick(ch, "day", "doy", "j", pos=2)},
                 {"name": "lat", "label": "Latitude (degrees north)", "choices": _MET_LAT, "default": "45"}], run=_met_hg),
    dict(_MET_PLUG, id="met_penman", name="Reference evapotranspiration (FAO Penman-Monteith)", about="Daily ETo from temperature, humidity, wind, solar radiation and day of year (FAO-56 Eq. 6).",
         applies=_met_applies_cols(7, "Needs seven columns of numbers: Tmin, Tmax, RHmax, RHmin, wind speed at 2 m, solar radiation and day of year."),
         params=[{"name": "tmin", "label": "Minimum temperature column (C)", "choices": _MET_NUM, "default": lambda rows, ch: _met_pick(ch, "tmin", "min")},
                 {"name": "tmax", "label": "Maximum temperature column (C)", "choices": _MET_NUM, "default": lambda rows, ch: _met_pick(ch, "tmax", "max", pos=1)},
                 {"name": "rhmax", "label": "Maximum relative humidity column (%)", "choices": _MET_NUM, "default": lambda rows, ch: _met_pick(ch, "rhmax", pos=2)},
                 {"name": "rhmin", "label": "Minimum relative humidity column (%)", "choices": _MET_NUM, "default": lambda rows, ch: _met_pick(ch, "rhmin", pos=3)},
                 {"name": "u2", "label": "Wind speed at 2 m column (m/s)", "choices": _MET_NUM, "default": lambda rows, ch: _met_pick(ch, "u2", "wind", pos=4)},
                 {"name": "rs", "label": "Solar radiation column (MJ/m2/day)", "choices": _MET_NUM, "default": lambda rows, ch: _met_pick(ch, "rs", "rad", pos=5)},
                 {"name": "day", "label": "Day-of-year column", "choices": _MET_NUM, "default": lambda rows, ch: _met_pick(ch, "day", "doy", "j", pos=6)},
                 {"name": "lat", "label": "Latitude (degrees north)", "choices": _MET_LAT, "default": "45"},
                 {"name": "alt", "label": "Altitude (m)", "choices": ["0", "50", "100", "200", "300", "500", "750", "1000", "1500", "2000", "3000", "4000"], "default": "0"}], run=_met_pm),
]

# ---- Spectroscopy Analysis Suite: baseline, smoothing/derivative, peak fitting, Beer-Lambert, normalisation
# Baseline: asymmetric least squares, Eilers and Boelens (2005): S = sum w (y - z)^2 + lambda sum (second difference of z)^2,
#   (W + lambda D'D) z = W y, w = p where y > z and 1 - p otherwise, iterated.
# Smoothing: Savitzky-Golay by scipy.signal.savgol_filter (exact for polynomials up to the chosen order, derivatives scaled by the x spacing).
# Peaks: Gaussian, Lorentzian and pseudo-Voigt with one shared FWHM; FWHM = 2 sqrt(2 ln 2) sigma for a Gaussian, 2 gamma for a Lorentzian.
# Absorbance: A = log10(P0/P) = epsilon c l (IUPAC Gold Book, Beer-Lambert law), transmittance T = P/P0.
_SP_FILE = "spectroscopy_analysis_suite"
_SP_NONE = "(none: use the point number)"


def _sp_applies(rows, lo, msg):
    if _plugin(_SP_FILE) is None:
        return False, "Spectroscopy Analysis Suite is not part of this copy."
    if not _numeric_cols(rows, lo):
        return False, msg
    return True, ""


def _sp_cols(rows, lo):
    return _numeric_cols(rows, lo)


def _sp_xy(rows, p, yname="intensity", xname="x", lo=5, need_x_sorted=True):
    """Numeric (x, y) arrays from the chosen columns, sorted by x. x is the point number when none is chosen."""
    import numpy as np
    cols = _numeric_cols(rows, lo)
    yc, xc = p.get(yname), p.get(xname, _SP_NONE)
    if yc not in cols:
        raise ToolError("Choose a column of numbers for the intensity (at least %d values)." % lo)
    if xc != _SP_NONE and (xc not in cols or xc == yc):
        raise ToolError("Choose a different number column for x, or none.")
    pts = []
    for i, r in enumerate(rows[:MAX_ROWS]):
        yv = _num(r.get(yc))
        xv = float(i) if xc == _SP_NONE else _num(r.get(xc))
        if yv is not None and xv is not None:
            pts.append((xv, yv))
    if len(pts) < lo:
        raise ToolError("Needs at least %d rows with numbers in both columns." % lo)
    if need_x_sorted:
        pts.sort(key=lambda t: t[0])
    x = np.array([a for a, _ in pts]); y = np.array([b for _, b in pts])
    if len(set(x.tolist())) != len(x):
        raise ToolError("Each x value must appear once.")
    return x, y


def _sp_uniform(x):
    import numpy as np
    d = np.diff(x)
    if len(d) == 0 or abs(d.mean()) == 0 or (d.max() - d.min()) > 0.01 * abs(d.mean()):
        raise ToolError("Needs evenly spaced x values (spacing within 1 %). Resample the spectrum first.")
    return float(d.mean())


def _sp_xcol(label="x column"):
    return {"name": "x", "label": label, "choices": lambda rows: [_SP_NONE] + _numeric_cols(rows, 5), "default": _SP_NONE}


def _sp_ycol(label="Intensity column"):
    return {"name": "intensity", "label": label, "choices": lambda rows: _numeric_cols(rows, 5), "default": lambda rows, ch: ch[-1] if ch else ""}


def _sp_baseline(rows, p):
    import numpy as np
    sp = _plugin(_SP_FILE)
    x, y = _sp_xy(rows, p)
    if len(y) > 50000:
        raise ToolError("At most 50000 points.")
    lam, pw, nit = float(p.get("lam")), float(p.get("p")), int(p.get("niter"))
    z = sp.BaselineEngine.als_baseline(y, lam=lam, p=pw, niter=nit)
    cor = y - z
    i = int(np.argmax(cor))
    out = [["Points", str(len(y))], ["Baseline at first point", _sg(z[0], 5)], ["Baseline at last point", _sg(z[-1], 5)],
           ["Largest corrected value", _sg(cor[i], 5)], ["x of largest corrected value", _sg(x[i], 6)],
           ["Share of points below the baseline, %", _sg(100.0 * float(np.mean(cor < 0)), 3)]]
    step = max(1, len(x) // MAX_TABLE_ROWS + (1 if len(x) % MAX_TABLE_ROWS else 0))
    tab = [[_sg(x[k], 7), _sg(y[k], 6), _sg(z[k], 6), _sg(cor[k], 6)] for k in range(0, len(x), step)]
    notes = ["Asymmetric least squares baseline (Eilers and Boelens 2005): the smooth curve z that minimises the sum of w (y - z)^2 plus lambda times the sum of squared second differences of z, with weight p on points above z and 1 - p on points below, repeated. The paper suggests 0.001 to 0.1 for p and 100 to 1e9 for lambda, with peaks pointing up. Lambda counts points, not x units, so it changes with the number of points. Peaks pointing down (transmittance dips) need the spectrum flipped first.",
             "Checked: an exact straight baseline under Gaussian peaks is recovered to a fraction of a percent of the peak height, and a straight line is reproduced exactly by lambda alone (the smoother, p = 0.5). Not checked on measured spectra; the right lambda and p depend on the spectrum."]
    if step > 1:
        notes.append("Showing every %d-th point." % step)
    return {"title": "Baseline correction (asymmetric least squares)", "blocks": [{"type": "note", "text": " ".join(notes)}, _cap(["Quantity", "Value"], out), _cap(["x", "Intensity", "Baseline", "Corrected"], tab)]}


def _sp_savgol(rows, p):
    import numpy as np
    sp = _plugin(_SP_FILE)
    x, y = _sp_xy(rows, p)
    w, o, d = int(p.get("window")), int(p.get("order")), int(p.get("deriv"))
    if w <= o:
        raise ToolError("The window (%d points) must be larger than the polynomial order (%d)." % (w, o))
    if d > o:
        raise ToolError("The derivative order cannot exceed the polynomial order.")
    if w > len(y):
        raise ToolError("The window is longer than the data (%d points)." % len(y))
    dx = _sp_uniform(x)
    r = sp.PreprocessingEngine.savgol(y, w, o, deriv=d, delta=dx)
    step = max(1, -(-len(x) // MAX_TABLE_ROWS))
    tab = [[_sg(x[k], 7), _sg(y[k], 6), _sg(r[k], 6)] for k in range(0, len(x), step)]
    out = [["Points", str(len(y))], ["x spacing", _sg(dx, 6)], ["Window, points", str(w)], ["Polynomial order", str(o)], ["Derivative order", str(d)],
           ["RMS change from the input" if d == 0 else "Largest absolute value", _sg(float(np.sqrt(np.mean((r - y) ** 2))) if d == 0 else float(np.max(np.abs(r))), 5)]]
    notes = ["Savitzky-Golay filter: a polynomial of the chosen order is fitted by least squares in a sliding window and its value (or derivative, divided by the x spacing to the power of the derivative order) is taken at the window centre; the ends use one polynomial fitted to the first and last window (scipy savgol_filter, mode interp). Derivatives are with respect to x, not per point.",
             "Checked: data that are an exact polynomial no higher than the chosen order are returned exactly, with exact first and second derivatives, including the ends. Not checked against the 1964 paper (not freely available); noise behaviour is not checked."]
    if step > 1:
        notes.append("Showing every %d-th point." % step)
    return {"title": "Savitzky-Golay smoothing" if d == 0 else "Savitzky-Golay derivative %d" % d, "blocks": [{"type": "note", "text": " ".join(notes)}, _cap(["Quantity", "Value"], out), _cap(["x", "Input", "Result"], tab)]}


def _sp_peaks(rows, p):
    import numpy as np
    sp = _plugin(_SP_FILE)
    PF = sp.PeakFittingEngine
    x, y = _sp_xy(rows, p, lo=20)
    if len(y) > 20000:
        raise ToolError("At most 20000 points.")
    model = {"Gaussian": "gaussian", "Lorentzian": "lorentzian", "Pseudo-Voigt": "pseudovoigt"}[p.get("model")]
    nmax, prom = int(p.get("npeaks")), float(p.get("prominence"))
    idx, props = PF.find_peaks(x, y, prominence=prom)
    if len(idx) == 0:
        raise ToolError("No peaks found at that prominence (a fraction of the intensity range). Try a lower value, and remove the baseline first.")
    order = np.argsort(-props["prominences"])[:nmax]
    pos = sorted(float(x[idx[k]]) for k in order)
    res = PF.fit_peaks(x, y, pos, model=model)
    if res is None or "error" in res:
        raise ToolError("The fit did not converge" + ((": " + res["error"]) if res else "") + ". Try fewer peaks or a different shape.")
    out = []
    for i, pk in enumerate(res["peaks"]):
        row = [str(i + 1), _sg(pk["position"], 7), _sg(pk["amplitude"], 5), _sg(pk["fwhm"], 5), _sg(pk["area"], 5)]
        row.append(_sg(pk["eta"], 3) if model == "pseudovoigt" else "")
        out.append(row)
    summ = [["Peaks fitted", str(len(out))], ["Shape", p.get("model")], ["R squared", _sg(res["r2"], 6)], ["RMS residual", _sg(float(np.sqrt(np.mean(res["residuals"] ** 2))), 4)]]
    notes = ["Peaks are found on the data scaled to 0 to 1 (at least 20 points apart, the %d most prominent kept) and all are fitted together by least squares with no baseline term, so subtract the baseline first. Height is the peak height; area is height times the integral of the unit-height shape. Gaussian: FWHM = 2 sqrt(2 ln 2) sigma = 2.3548 sigma, area = height sigma sqrt(2 pi). Lorentzian: FWHM = 2 gamma, area = height pi gamma. Pseudo-Voigt: a mix eta of Lorentzian and 1 - eta of Gaussian with the same FWHM; eta is 0 for a Gaussian and 1 for a Lorentzian. It approximates a Voigt peak; it is not one." % nmax,
             "Checked: parameters of exact synthetic Gaussian, Lorentzian and pseudo-Voigt peaks (and two overlapping peaks) are recovered, and the areas agree with numerical integration. Not checked on measured spectra, with noise-dominated data, or against ASTM E386 or Thompson, Cox and Hastings (1987), neither of which could be read."]
    return {"title": "Peak fitting", "blocks": [{"type": "note", "text": " ".join(notes)}, _cap(["Quantity", "Value"], summ), _cap(["Peak", "Position", "Height", "FWHM", "Area", "eta"], out)]}


def _sp_beer(rows, p):
    import numpy as np
    cols = _numeric_cols(rows, 1)
    c = p.get("column")
    if c not in cols:
        raise ToolError("Choose a column of numbers.")
    mode = p.get("mode")
    v = [_num(r.get(c)) for r in rows[:MAX_ROWS]]
    v = [a for a in v if a is not None]
    out, bad = [], 0
    for a in v:
        if mode == "Absorbance to percent transmittance":
            out.append([_sg(a, 6), _sg(100.0 * 10.0 ** (-a), 6)])
        else:
            t = a / 100.0 if mode == "Percent transmittance to absorbance" else a
            if t <= 0:
                bad += 1
                out.append([_sg(a, 6), "T <= 0: undefined"])
            else:
                out.append([_sg(a, 6), _sg(-np.log10(t), 6)])
    heads = {"Percent transmittance to absorbance": ["Transmittance, %", "Absorbance A"], "Transmittance (0 to 1) to absorbance": ["Transmittance T", "Absorbance A"],
             "Absorbance to percent transmittance": ["Absorbance A", "Transmittance, %"]}[mode]
    notes = ["Decadic absorbance A = log10(P0/P) = -log10(T), where T = P/P0 is the transmittance (IUPAC Gold Book: absorbance; Beer-Lambert law, A = epsilon c l), and so T = 10^(-A). Absorbance above about 2 means under 1 % of the light gets through, where stray light and noise make real readings unreliable.",
             "Checked: round trips and fixed values (100 % = 0, 10 % = 1, 1 % = 2, T = 0.5 = 0.30103). Instrument effects (stray light, reflection losses, bandwidth) are not modelled."]
    if bad:
        notes.append("%d values with T of zero or less have no absorbance." % bad)
    return {"title": "Transmittance and absorbance", "blocks": [{"type": "note", "text": " ".join(notes)}, _cap(heads, out)]}


def _sp_calib(rows, p):
    import numpy as np
    cols = _numeric_cols(rows, 3)
    cc, ac = p.get("conc"), p.get("absorbance")
    if cc not in cols or ac not in cols or cc == ac:
        raise ToolError("Choose two different number columns (at least 3 rows): concentration and absorbance.")
    pts = [(_num(r.get(cc)), _num(r.get(ac))) for r in rows[:MAX_ROWS]]
    pts = [(a, b) for a, b in pts if a is not None and b is not None]
    if len(pts) < 3 or len(set(a for a, _ in pts)) < 2:
        raise ToolError("Needs at least 3 standards with at least 2 different concentrations.")
    c = np.array([a for a, _ in pts]); A = np.array([b for _, b in pts])
    origin = p.get("fit") == "Through the origin"
    if origin:
        k = float(np.dot(c, A) / np.dot(c, c)); b0 = 0.0
        res = A - k * c
        ss_tot = float(np.sum(A ** 2))
        dof = len(c) - 1
    else:
        k, b0 = np.polyfit(c, A, 1)
        res = A - (k * c + b0)
        ss_tot = float(np.sum((A - A.mean()) ** 2))
        dof = len(c) - 2
    ss_res = float(np.sum(res ** 2))
    r2 = 1 - ss_res / ss_tot if ss_tot > 0 else float("nan")
    s = float(np.sqrt(ss_res / dof)) if dof > 0 else float("nan")
    l = float(p.get("path"))
    out = [["Standards", str(len(c))], ["Slope (A per concentration unit) = epsilon l", _sg(k, 6)], ["Intercept", _sg(b0, 5)], ["R squared", _sg(r2, 6)],
           ["Standard error of the fit (absorbance)", _sg(s, 4)], ["Molar absorption coefficient epsilon = slope / path, L/(mol cm), if concentration is in mol/L", _sg(k / l, 6)],
           ["Concentration at A = 1", _sg((1 - b0) / k, 5) if k != 0 else ""]]
    top = float(np.max(A))
    notes = ["Straight-line calibration of absorbance against concentration (Beer-Lambert law, A = epsilon c l; IUPAC Gold Book), fitted by least squares" + (" through the origin (R squared then compares with zero, not with the mean)." if origin else ".") + " The law holds for narrow-bandwidth light in a homogeneous solution; curvature at high absorbance or high concentration is a departure, so check the residuals.",
             "Checked: slope, intercept and epsilon of exact linear data are recovered. The detection limit is not offered (the definition used was not confirmed from a source)."]
    if top > 2:
        notes.append("Some absorbances exceed 2, where readings are usually unreliable.")
    return {"title": "Beer-Lambert calibration", "blocks": [{"type": "note", "text": " ".join(notes)}, _cap(["Quantity", "Value"], out)]}


def _sp_normalize(rows, p):
    import numpy as np
    sp = _plugin(_SP_FILE)
    PR = sp.PreprocessingEngine
    x, y = _sp_xy(rows, p, lo=3)
    m = p.get("method")
    if m == "Standard normal variate (SNV)":
        r = PR.snv(y); what = "mean 0, standard deviation 1 (population standard deviation)"
    elif m == "Maximum = 1":
        r = PR.normalize_max(y); what = "largest absolute value 1"
    elif m == "Unit vector length":
        r = PR.normalize_vector(y); what = "sum of squares 1"
    else:
        r = PR.normalize_area(y, x); what = "area of |y| against x = 1 (trapezoid rule)"
    step = max(1, -(-len(x) // MAX_TABLE_ROWS))
    tab = [[_sg(x[k], 7), _sg(y[k], 6), _sg(r[k], 6)] for k in range(0, len(x), step)]
    out = [["Points", str(len(y))], ["Method", m], ["Result has", what], ["Result minimum", _sg(float(r.min()), 5)], ["Result maximum", _sg(float(r.max()), 5)]]
    notes = ["SNV subtracts the spectrum's own mean and divides by its own standard deviation (Barnes, Dhanoa and Lister 1989 is the usual reference; the paper was not read). The others scale by a single number. Unit area uses the absolute values, so a spectrum with negative parts is scaled by the area of its magnitude.",
             "Checked against direct calculation on a known spectrum. Not checked on measured spectra."]
    if step > 1:
        notes.append("Showing every %d-th point." % step)
    return {"title": "Spectrum normalisation", "blocks": [{"type": "note", "text": " ".join(notes)}, _cap(["Quantity", "Value"], out), _cap(["x", "Input", "Normalised"], tab)]}


_SP_PLUG = "Spectroscopy Analysis Suite"
_SP_FIELD = "Spectroscopy"
TOOLS += [
    {"id": "spec_baseline", "plugin_file": _SP_FILE, "plugin": _SP_PLUG, "field": _SP_FIELD,
     "name": "Spectrum baseline (asymmetric least squares)", "about": "Baseline of a spectrum with upward peaks by asymmetric least squares (Eilers and Boelens), and the corrected spectrum.",
     "applies": lambda rows: _sp_applies(rows, 20, "Needs a column of at least 20 intensity values (a spectrum)."),
     "params": [_sp_ycol(), _sp_xcol(),
                {"name": "lam", "label": "Smoothness lambda (larger = stiffer baseline)", "choices": ["100", "1000", "10000", "100000", "1000000", "10000000", "100000000"], "default": "100000"},
                {"name": "p", "label": "Asymmetry p (weight above the baseline)", "choices": ["0.001", "0.005", "0.01", "0.05", "0.1"], "default": "0.01"},
                {"name": "niter", "label": "Iterations", "choices": ["10", "20", "50"], "default": "10"}], "run": _sp_baseline},
    {"id": "spec_savgol", "plugin_file": _SP_FILE, "plugin": _SP_PLUG, "field": _SP_FIELD,
     "name": "Savitzky-Golay smoothing and derivative", "about": "Smoothed spectrum, or its first or second derivative, by Savitzky-Golay polynomial filtering.",
     "applies": lambda rows: _sp_applies(rows, 11, "Needs a column of at least 11 evenly spaced intensity values."),
     "params": [_sp_ycol(), _sp_xcol("x column (evenly spaced)"),
                {"name": "window", "label": "Window (points, odd)", "choices": ["5", "7", "9", "11", "15", "21", "31", "51", "101"], "default": "11"},
                {"name": "order", "label": "Polynomial order", "choices": ["2", "3", "4", "5"], "default": "3"},
                {"name": "deriv", "label": "Derivative order", "choices": ["0", "1", "2"], "default": "0"}], "run": _sp_savgol},
    {"id": "spec_peaks", "plugin_file": _SP_FILE, "plugin": _SP_PLUG, "field": _SP_FIELD,
     "name": "Peak fitting: position, height, FWHM, area", "about": "Finds the strongest peaks of a baseline-corrected spectrum and fits Gaussian, Lorentzian or pseudo-Voigt shapes.",
     "applies": lambda rows: _sp_applies(rows, 20, "Needs a column of at least 20 intensity values (a spectrum)."),
     "params": [_sp_ycol(), _sp_xcol(),
                {"name": "model", "label": "Peak shape", "choices": ["Gaussian", "Lorentzian", "Pseudo-Voigt"], "default": "Gaussian"},
                {"name": "npeaks", "label": "Most peaks fitted", "choices": ["1", "2", "3", "4", "5", "6", "8"], "default": "3"},
                {"name": "prominence", "label": "Smallest peak prominence (fraction of range)", "choices": ["0.02", "0.05", "0.1", "0.2", "0.4"], "default": "0.05"}], "run": _sp_peaks},
    {"id": "spec_beer", "plugin_file": _SP_FILE, "plugin": _SP_PLUG, "field": _SP_FIELD,
     "name": "Transmittance and absorbance", "about": "Converts between transmittance and decadic absorbance, A = -log10(T).",
     "applies": lambda rows: _sp_applies(rows, 1, "Needs a column of numbers."),
     "params": [{"name": "column", "label": "Column", "choices": lambda rows: _numeric_cols(rows, 1), "default": lambda rows, ch: ch[-1] if ch else ""},
                {"name": "mode", "label": "Conversion", "choices": ["Percent transmittance to absorbance", "Transmittance (0 to 1) to absorbance", "Absorbance to percent transmittance"], "default": "Percent transmittance to absorbance"}], "run": _sp_beer},
    {"id": "spec_calib", "plugin_file": _SP_FILE, "plugin": _SP_PLUG, "field": _SP_FIELD,
     "name": "Beer-Lambert calibration line", "about": "Slope, intercept, R squared and molar absorption coefficient from standards of known concentration.",
     "applies": lambda rows: (True, "") if len(_numeric_cols(rows, 3)) >= 2 and _plugin(_SP_FILE) is not None else (False, "Needs two columns of numbers (at least 3 standards): concentration and absorbance."),
     "params": [{"name": "conc", "label": "Concentration column", "choices": lambda rows: _numeric_cols(rows, 3), "default": lambda rows, ch: ch[0] if ch else ""},
                {"name": "absorbance", "label": "Absorbance column", "choices": lambda rows: _numeric_cols(rows, 3), "default": lambda rows, ch: ch[1] if len(ch) > 1 else ""},
                {"name": "path", "label": "Path length (cm)", "choices": ["0.1", "0.2", "0.5", "1", "2", "5", "10"], "default": "1"},
                {"name": "fit", "label": "Line", "choices": ["With intercept", "Through the origin"], "default": "With intercept"}], "run": _sp_calib},
    {"id": "spec_normalize", "plugin_file": _SP_FILE, "plugin": _SP_PLUG, "field": _SP_FIELD,
     "name": "Spectrum normalisation", "about": "SNV, maximum, unit-vector or unit-area normalisation of a spectrum.",
     "applies": lambda rows: _sp_applies(rows, 5, "Needs a column of at least 5 intensity values."),
     "params": [_sp_ycol(), _sp_xcol(),
                {"name": "method", "label": "Method", "choices": ["Standard normal variate (SNV)", "Maximum = 1", "Unit vector length", "Unit area"], "default": "Standard normal variate (SNV)"}], "run": _sp_normalize},
]

# ---- Materials Science Analysis Suite, rheology and mechanical tests: flow-curve models, tensile test, shift-factor fits, time-temperature master curve
# Flow models (Bingham, Herschel-Bulkley, Casson: Bonn et al., Rev. Mod. Phys. 89, 035005, Eqs. 1-4, arXiv:1502.05281; power law, Carreau-Yasuda, Cross: as printed in
# arXiv:2007.04240 and arXiv:2412.15941), recovered from synthetic data with known parameters. Tensile: slope of a straight-line fit, offset yield as the crossing of a parallel
# line shifted by the offset strain, true stress sigma(1 + e) and true strain ln(1 + e) (constant volume, up to the UTS). WLF as in the IUPAC Gold Book (entry 12821).
def _rh_cols(rows, p, names, need):
    cols = _numeric_cols(rows, need)
    pick = [p.get(n) for n in names]
    if any(c not in cols for c in pick) or len(set(pick)) != len(pick):
        raise ToolError("Choose different number columns for " + ", ".join(names) + ".")
    return pick


def _rh_applies(rows, ncols, need, what):
    if _plugin(_MS_FILE) is None:
        return False, "Materials Science Analysis Suite is not part of this copy."
    if len(_numeric_cols(rows, need)) < ncols:
        return False, what
    return True, ""


_RH_LABELS = {"Power law": ["K (Pa.s^n)", "n"], "Bingham": ["tau_0 (Pa)", "eta_p (Pa.s)"], "Casson": ["tau_0 (Pa)", "eta_c (Pa.s)"],
              "Herschel-Bulkley": ["tau_0 (Pa)", "K (Pa.s^n)", "n"], "Carreau-Yasuda": ["eta_0 (Pa.s)", "eta_inf (Pa.s)", "lambda (s)", "a", "n"],
              "Cross": ["eta_0 (Pa.s)", "eta_inf (Pa.s)", "K (s)", "m"]}
_RH_MIN_PTS = {"Power law": 3, "Bingham": 3, "Casson": 3, "Herschel-Bulkley": 5, "Carreau-Yasuda": 7, "Cross": 6}


def _rh_flow(rows, p):
    import numpy as np
    R = _plugin(_MS_FILE).RheologyAnalyzer
    gc, yc = _rh_cols(rows, p, ["shear_rate", "response"], 5)
    kind = p.get("kind", "Viscosity (Pa.s)")
    if kind not in ("Viscosity (Pa.s)", "Shear stress (Pa)"):
        raise ToolError("Choose whether the second column is viscosity or shear stress.")
    model = p.get("model", "All")
    if model != "All" and model not in _RH_LABELS:
        raise ToolError("Unknown model.")
    pv = [(_num(r.get(gc)), _num(r.get(yc))) for r in rows[:MAX_ROWS]]
    pv = [(a, b) for a, b in pv if a is not None and b is not None and a > 0 and b > 0]
    if len(pv) < 5:
        raise ToolError("Needs at least 5 rows with a positive shear rate and a positive viscosity or stress.")
    g = np.array([a for a, _ in pv], float)
    y = np.array([b for _, b in pv], float)
    eta = y if kind.startswith("Viscosity") else y / g
    tau = eta * g
    names = list(_RH_LABELS) if model == "All" else [model]
    summ, par, skipped = [], [], []
    for m in names:
        if len(g) < _RH_MIN_PTS[m]:
            skipped.append(m + " (needs " + str(_RH_MIN_PTS[m]) + " points)")
            continue
        f = R.fit_flow(g, eta, "Power Law" if m == "Power law" else m)
        if f is None:
            skipped.append(m + " (no fit)")
            continue
        fit_tau = f["func"](g, *f["params"]) * g
        r2 = 1 - float(np.sum((tau - fit_tau)**2) / (np.sum((tau - tau.mean())**2) + 1e-300))
        se = np.sqrt(np.clip(np.diag(np.atleast_2d(f["cov"])), 0, None))
        summ.append([m, _sg(r2, 5)])
        for lab, v, s_ in zip(_RH_LABELS[m], f["params"], se):
            par.append([m, lab, _sg(float(v), 5), _sg(float(s_), 3)])
    if not summ:
        raise ToolError("No model could be fitted to these data" + (": " + "; ".join(skipped) if skipped else "") + ".")
    notes = ["Models: power law eta = K g^(n-1); Bingham tau = tau_0 + eta_p g; Casson sqrt(tau) = sqrt(tau_0) + sqrt(eta_c g); Herschel-Bulkley tau = tau_0 + K g^n; "
             "Carreau-Yasuda eta = eta_inf + (eta_0 - eta_inf)[1 + (lambda g)^a]^((n-1)/a); Cross eta = eta_inf + (eta_0 - eta_inf)/(1 + (K g)^m). g is the shear rate in 1/s. "
             "Each model is fitted in its own quantity (power law in log-log, Bingham and Casson as straight lines with non-negative coefficients, the others by least squares), "
             "so R squared is shown for all of them on the same footing, in shear stress. The standard errors come from the fit and assume independent, equally weighted points. "
             "Yield-stress models describe the flowing branch only: leave out points measured below the yield stress."]
    if skipped:
        notes.append("Not fitted: " + "; ".join(skipped) + ".")
    return {"title": "Flow curve models", "blocks": [{"type": "note", "text": " ".join(notes)}, _cap(["Model", "R squared (shear stress)"], summ),
                                                      _cap(["Model", "Parameter", "Value", "Standard error"], par)]}


_RH_WIN = {"10-40% of the peak stress": (0.10, 0.40), "20-50% of the peak stress": (0.20, 0.50), "5-30% of the peak stress": (0.05, 0.30)}


def _rh_tensile(rows, p):
    import numpy as np
    TA = _plugin(_MS_FILE).TensileAnalyzer
    ec, sc = _rh_cols(rows, p, ["strain", "stress"], 10)
    unit = p.get("strain_unit", "percent")
    win = p.get("window", "10-40% of the peak stress")
    off = p.get("offset", "0.2")
    if unit not in ("percent", "fraction") or win not in _RH_WIN or off not in ("0.1", "0.2", "0.5", "1"):
        raise ToolError("Choose the strain unit, the fitting window and the offset from the lists.")
    pv = [(_num(r.get(ec)), _num(r.get(sc))) for r in rows[:MAX_ROWS]]
    pv = [(a, b) for a, b in pv if a is not None and b is not None]
    if len(pv) < 10:
        raise ToolError("Needs at least 10 rows with a strain and a stress.")
    e = np.array([a for a, _ in pv], float) / (100.0 if unit == "percent" else 1.0)
    s = np.array([b for _, b in pv], float)
    iu = int(np.argmax(s))
    uts = float(s[iu])
    if uts <= 0:
        raise ToolError("The stress column has no positive values.")
    lo, hi = _RH_WIN[win]
    above = np.where(s > hi * uts)[0]
    stop = int(above[0]) if len(above) else len(s)
    idx = [i for i in range(stop) if s[i] >= lo * uts]
    if len(idx) < 3:
        raise ToolError("Fewer than 3 points lie in the chosen part of the loading curve: choose another fitting window.")
    E, b, r2 = TA.youngs_modulus_fit(e, s, (float(e[idx].min()), float(e[idx].max())))
    if not E > 0:
        raise ToolError("The fitted slope is not positive: the strain and stress columns do not look like a tensile test.")
    sy = TA.yield_strength_offset(e, s, E, float(off) / 100.0, b)
    et, st = TA.true_from_engineering(float(e[iu]), uts)
    out = [["Young's modulus E (stress unit per unit strain)", _sg(E, 5)], ["E divided by 1000 (GPa if the stress is in MPa)", _sg(E / 1000.0, 5)],
           ["Points in the elastic fit", str(len(idx))], ["R squared of the elastic fit", _sg(r2, 5)],
           [off + "% offset yield strength", _sg(sy, 5) if sy == sy else "not reached in these data"],
           ["Ultimate tensile strength (peak engineering stress)", _sg(uts, 5)], ["Strain at the peak (%)", _sg(float(e[iu]) * 100, 4)],
           ["True stress at the peak", _sg(float(st), 5)], ["True strain at the peak", _sg(float(et), 5)], ["Last recorded strain (%)", _sg(float(e[-1]) * 100, 4)]]
    notes = ["E is the slope of a straight line through the points whose stress lies in the chosen share of the peak stress, on the first rise of the curve; check that this window is really elastic for your material. "
             "The offset yield strength is the stress where the curve falls below a line parallel to that fit, shifted by the offset strain (the line keeps the fit's intercept, so a toe region does not move it). "
             "True stress = engineering stress x (1 + strain) and true strain = ln(1 + strain) assume constant volume and uniform deformation, so they hold only up to the peak. "
             "The last recorded strain is not an elongation at break unless the record stops at fracture. Strain must come from an extensometer for the modulus to be reliable."]
    if r2 < 0.99:
        notes.append("The elastic fit has R squared below 0.99: the window is probably not linear.")
    return {"title": "Tensile test", "blocks": [{"type": "note", "text": " ".join(notes)}, _cap(["Quantity", "Value"], out)]}


def _rh_fits(MS, T_C, log_aT, T_ref_C):
    import numpy as np
    D = MS.DMAAnalyzer
    w = D.fit_wlf(np.array(T_C, float), np.array(log_aT, float), T_ref_C)
    a = D.fit_arrhenius(np.array(T_C, float) + 273.15, np.array(log_aT, float))
    out = []
    if w:
        out += [["WLF C1", _sg(float(w["C1"]), 5)], ["WLF C2 (K)", _sg(float(w["C2"]), 5)], ["WLF R squared", _sg(float(w["r2"]), 5)]]
    else:
        out += [["WLF", "the fit did not converge"]]
    if a:
        out += [["Arrhenius activation energy (kJ/mol)", _sg(float(a["Ea_kJ"]), 5)], ["Arrhenius R squared", _sg(float(a["r2"]), 5)]]
    return out


_RH_FIT_NOTE = ("WLF: log10 a_T = -C1 (T - T0)/(C2 + T - T0), T0 the reference temperature (IUPAC Gold Book). Arrhenius: a_T = exp(Ea/R (1/T - 1/T0)), fitted as log10 a_T against 1/T. "
                "WLF is usually used from Tg to about Tg + 50 K and Arrhenius below Tg or well above it; neither is a test of which law the material follows, compare the R squared values and look at the residuals.")


def _rh_shiftfit(rows, p):
    import numpy as np
    MS = _plugin(_MS_FILE)
    tc, ac = _rh_cols(rows, p, ["temperature", "log_aT"], 4)
    unit = p.get("temp_unit", "C")
    if unit not in ("C", "K"):
        raise ToolError("Temperature unit must be C or K.")
    pv = [(_num(r.get(tc)), _num(r.get(ac))) for r in rows[:MAX_ROWS]]
    pv = sorted((a - (273.15 if unit == "K" else 0.0), b) for a, b in pv if a is not None and b is not None)
    if len(pv) < 4:
        raise ToolError("Needs at least 4 temperatures with a shift factor.")
    ref = [a for a, b in pv if abs(b) < 1e-9]
    if len(ref) != 1:
        raise ToolError("The table must contain exactly one reference row, where log a_T is 0.")
    out = [["Reference temperature (C)", _sg(ref[0], 6)]] + _rh_fits(MS, [a for a, _ in pv], [b for _, b in pv], ref[0])
    return {"title": "Shift factor fits (WLF and Arrhenius)", "blocks": [{"type": "note", "text": "Shift factors are used as entered (log10 a_T, 0 at the reference). " + _RH_FIT_NOTE}, _cap(["Quantity", "Value"], out)]}


def _rh_tts(rows, p):
    import numpy as np
    MS = _plugin(_MS_FILE)
    tc, fc, mc = _rh_cols(rows, p, ["temperature", "frequency", "modulus"], 12)
    unit, which = p.get("temp_unit", "C"), p.get("reference", "middle")
    if unit not in ("C", "K") or which not in ("lowest", "middle", "highest"):
        raise ToolError("Choose the temperature unit and the reference isotherm from the lists.")
    grp = {}
    for r in rows[:MAX_ROWS]:
        t, f, m = _num(r.get(tc)), _num(r.get(fc)), _num(r.get(mc))
        if t is not None and f is not None and m is not None and f > 0 and m > 0:
            grp.setdefault(round(t - (273.15 if unit == "K" else 0.0), 6), []).append((f, m))
    temps = sorted(t for t in grp if len(grp[t]) >= 4)
    if len(temps) < 3:
        raise ToolError("Needs at least 3 temperatures with 4 or more positive frequency and modulus readings each.")
    Tref = temps[0] if which == "lowest" else temps[-1] if which == "highest" else temps[len(temps) // 2]
    fl = [[a for a, _ in grp[t]] for t in temps]
    ml = [[b for _, b in grp[t]] for t in temps]
    sf = MS.DMAAnalyzer.shift_factors(fl, ml, temps, Tref)
    if sf is None:
        raise ToolError("No shift within 15 decades makes two neighbouring isotherms overlap in 3 or more readings.")
    log_aT, ref = sf
    mis = 0.0                                  # worst rms gap in log10 modulus between neighbouring shifted isotherms, over their overlap
    for k in range(len(temps) - 1):
        xa, ya = np.log10(fl[k]) + log_aT[k], np.log10(ml[k])
        xb, yb = np.log10(fl[k + 1]) + log_aT[k + 1], np.log10(ml[k + 1])
        oa, ob = np.argsort(xa), np.argsort(xb)
        xa, ya, xb, yb = xa[oa], ya[oa], xb[ob], yb[ob]
        m = (xb >= xa.min()) & (xb <= xa.max())
        if m.sum() >= 3:
            mis = max(mis, float(np.sqrt(np.mean((yb[m] - np.interp(xb[m], xa, ya))**2))))
    tab = [[_sg(t, 6), _sg(float(la), 5), _sg(float(10**la), 5)] for t, la in zip(temps, log_aT)]
    fits = _rh_fits(MS, temps, log_aT, temps[ref]) + [["Worst rms misfit between neighbouring isotherms (decades of modulus)", _sg(mis, 3)]]
    notes = ["Each isotherm is moved along log frequency until its log modulus best overlaps its neighbour, working outward from the reference (least squares over the overlap); the shift factors are found from the data, not assumed. "
             "Only horizontal shifts are applied. Where a curve is flat in the overlap (a plateau) its shift is not determined. Reduced frequency = frequency x a_T. A large misfit means the curves do not superpose by a horizontal shift alone and the shift factors should not be trusted. " + _RH_FIT_NOTE]
    return {"title": "Time-temperature superposition", "blocks": [{"type": "note", "text": " ".join(notes)}, _cap(["Temperature (C)", "log10 a_T", "a_T"], tab),
                                                                    _cap(["Quantity", "Value"], [["Reference temperature (C)", _sg(temps[ref], 6)]] + fits)]}


TOOLS += [
    {"id": "rh_flow", "plugin_file": _MS_FILE, "plugin": "Materials Science Analysis Suite", "field": "Materials Science",
     "name": "Flow curve models", "about": "Power law, Bingham, Casson, Herschel-Bulkley, Carreau-Yasuda and Cross fits to a flow curve, with standard errors.",
     "applies": lambda rows: _rh_applies(rows, 2, 5, "Needs two columns of numbers (at least 5 points): shear rate in 1/s and viscosity in Pa.s or shear stress in Pa."),
     "params": [{"name": "shear_rate", "label": "Shear rate column (1/s)", "choices": lambda rows: _numeric_cols(rows, 5), "default": lambda rows, ch: ch[0] if ch else ""},
                {"name": "response", "label": "Viscosity or stress column", "choices": lambda rows: _numeric_cols(rows, 5), "default": lambda rows, ch: ch[1] if len(ch) > 1 else (ch[0] if ch else "")},
                {"name": "kind", "label": "The second column is", "choices": ["Viscosity (Pa.s)", "Shear stress (Pa)"], "default": "Viscosity (Pa.s)"},
                {"name": "model", "label": "Model", "choices": ["All"] + list(_RH_LABELS), "default": "All"}], "run": _rh_flow},
    {"id": "rh_tensile", "plugin_file": _MS_FILE, "plugin": "Materials Science Analysis Suite", "field": "Materials Science",
     "name": "Tensile test", "about": "Young's modulus, offset yield strength, ultimate tensile strength and true stress and strain at the peak from a stress-strain record.",
     "applies": lambda rows: _rh_applies(rows, 2, 10, "Needs two columns of numbers (at least 10 points): strain and stress."),
     "params": [{"name": "strain", "label": "Strain column", "choices": lambda rows: _numeric_cols(rows, 10), "default": lambda rows, ch: ch[0] if ch else ""},
                {"name": "stress", "label": "Stress column", "choices": lambda rows: _numeric_cols(rows, 10), "default": lambda rows, ch: ch[1] if len(ch) > 1 else (ch[0] if ch else "")},
                {"name": "strain_unit", "label": "Strain is given in", "choices": ["percent", "fraction"], "default": "percent"},
                {"name": "window", "label": "Elastic fitting window", "choices": list(_RH_WIN), "default": "10-40% of the peak stress"},
                {"name": "offset", "label": "Yield offset (% strain)", "choices": ["0.1", "0.2", "0.5", "1"], "default": "0.2"}], "run": _rh_tensile},
    {"id": "rh_shiftfit", "plugin_file": _MS_FILE, "plugin": "Materials Science Analysis Suite", "field": "Materials Science",
     "name": "Shift factors: WLF and Arrhenius", "about": "WLF constants and Arrhenius activation energy from shift factors at several temperatures.",
     "applies": lambda rows: _rh_applies(rows, 2, 4, "Needs two columns of numbers (at least 4 temperatures): temperature and log10 of the shift factor, 0 at the reference."),
     "params": [{"name": "temperature", "label": "Temperature column", "choices": lambda rows: _numeric_cols(rows, 4), "default": lambda rows, ch: ch[0] if ch else ""},
                {"name": "log_aT", "label": "log10 shift factor column", "choices": lambda rows: _numeric_cols(rows, 4), "default": lambda rows, ch: ch[1] if len(ch) > 1 else (ch[0] if ch else "")},
                {"name": "temp_unit", "label": "Temperature unit", "choices": ["C", "K"], "default": "C"}], "run": _rh_shiftfit},
    {"id": "rh_tts", "plugin_file": _MS_FILE, "plugin": "Materials Science Analysis Suite", "field": "Materials Science",
     "name": "Time-temperature superposition", "about": "Shift factors from frequency sweeps at several temperatures by overlapping the curves, then WLF and Arrhenius fits.",
     "applies": lambda rows: _rh_applies(rows, 3, 12, "Needs three columns of numbers (at least 12 rows): temperature, frequency and modulus, with 3 or more temperatures of 4 or more readings each."),
     "params": [{"name": "temperature", "label": "Temperature column", "choices": lambda rows: _numeric_cols(rows, 12), "default": lambda rows, ch: ch[0] if ch else ""},
                {"name": "frequency", "label": "Frequency column", "choices": lambda rows: _numeric_cols(rows, 12), "default": lambda rows, ch: ch[1] if len(ch) > 1 else ""},
                {"name": "modulus", "label": "Modulus column (E' or G')", "choices": lambda rows: _numeric_cols(rows, 12), "default": lambda rows, ch: ch[2] if len(ch) > 2 else ""},
                {"name": "temp_unit", "label": "Temperature unit", "choices": ["C", "K"], "default": "C"},
                {"name": "reference", "label": "Reference isotherm", "choices": ["middle", "lowest", "highest"], "default": "middle"}], "run": _rh_tts},
]

# ---- Molecular Biology Suite: oligo composition, dilution, pipette check, qPCR, assay quality, cell counts
# Every formula here was checked either against a source that was read in full (named in the tool's note) or by an
# analytic test with a known answer (tests in agents/mol/tests.py). Not offered because no free source could be read:
# melting temperature (Wallace rule, 64.9 + 41(GC-16.4)/N, nearest neighbour), ISO 8655 limits, SSMD, signal-to-noise.
_MOL_FILE = "molecular_biology_suite"
MOLPLUGIN = "Molecular Biology Suite"
MOLFIELD = "Molecular Biology"

# Standard atomic weights (IUPAC CIAAW 2024 table, conventional values inside the listed intervals)
_MOL_AW = {"H": 1.008, "C": 12.011, "N": 14.007, "O": 15.999, "P": 30.973762}
# Formulas of the 2'-deoxynucleoside 5'-monophosphates (ChEBI 17713, 15918, 16192, 17013)
_MOL_DNMP = {"A": {"C": 10, "H": 14, "N": 5, "O": 6, "P": 1}, "C": {"C": 9, "H": 14, "N": 3, "O": 7, "P": 1},
             "G": {"C": 10, "H": 14, "N": 5, "O": 7, "P": 1}, "T": {"C": 10, "H": 15, "N": 2, "O": 8, "P": 1}}


def _mol_mass(f):
    return sum(_MOL_AW[el] * n for el, n in f.items())


_MOL_H2O = _mol_mass({"H": 2, "O": 1})
_MOL_HPO3 = _mol_mass({"H": 1, "P": 1, "O": 3})
_MOL_RES = {b: _mol_mass(f) - _MOL_H2O for b, f in _MOL_DNMP.items()}      # one nucleotide inside a chain


def _mol_oligo_mw(seq):
    """Single-stranded DNA with a 5'-OH and a 3'-OH, neutral (acid) form, g/mol: sum of residues + H2O - HPO3."""
    return sum(_MOL_RES[b] for b in seq) + _MOL_H2O - _MOL_HPO3


def _mol_seq_cols(rows):
    out = []
    for c in (rows[0].keys() if rows else []):
        vals = [str(r.get(c, "")).strip().upper().replace(" ", "") for r in rows[:MAX_ROWS]]
        vals = [v for v in vals if v]
        if vals and sum(1 for v in vals if len(v) >= 2 and set(v) <= set("ACGT")) >= 0.5 * len(vals):
            out.append(c)
    return out


def _mol_text_cols(rows, lo=2, hi=40):
    seen = {}
    for r in rows[:MAX_ROWS]:
        for k, v in r.items():
            c = str(v).strip()
            if c and _num(c) is None:
                seen.setdefault(k, set()).add(c)
    return [k for k, vals in seen.items() if lo <= len(vals) <= hi]


def _mol_first(rows, allowed):
    return allowed[0] if allowed else ""


def _mol_oligo(rows, p):
    col = p.get("sequence")
    if col not in _mol_seq_cols(rows):
        raise ToolError("Choose a column of DNA sequences (letters A, C, G, T only).")
    labels = _sample_labels(rows)
    out, skipped = [], 0
    for lab, r in zip(labels, rows[:MAX_ROWS]):
        s = str(r.get(col, "")).strip().upper().replace(" ", "")
        if not s:
            continue
        if len(s) < 2 or not set(s) <= set("ACGT"):
            skipped += 1
            continue
        n = len(s)
        gc = s.count("G") + s.count("C")
        mw = _mol_oligo_mw(s)
        out.append([lab, str(n), str(s.count("A")), str(s.count("C")), str(s.count("G")), str(s.count("T")),
                    _sg(100.0 * gc / n, 4), _sg(mw, 7), _sg(1e6 / mw, 5)])
        if len(out) >= 500:
            break
    if not out:
        raise ToolError("No sequence of two or more bases made only of A, C, G and T.")
    notes = ["GC % is (G + C) / length. Molecular weight is for a single-stranded DNA oligo with a 5'-OH and a 3'-OH, in g/mol, from the formulas of the four deoxynucleoside monophosphates (ChEBI) and IUPAC 2024 atomic weights: the sum of the nucleotide residues (monophosphate minus water) plus water minus HPO3, which gives the mass of the nucleoside for a single base. A 5'-phosphate adds 79.98, a dye or modification adds its own mass. Pmol per microgram is 1,000,000 / molecular weight.",
             "Melting temperature is not given: no free source for the Wallace rule or the nearest-neighbour method could be read in full, so neither is offered."]
    if skipped:
        notes.append(f"{skipped} row(s) were left out: not made only of A, C, G, T, or a single base.")
    return {"title": "Oligo composition", "blocks": [{"type": "note", "text": " ".join(notes)},
            _cap(["Oligo", "Length, nt", "A", "C", "G", "T", "GC, %", "MW, g/mol", "pmol per ug"], out)]}


def _mol_dilution(rows, p):
    cols = _numeric_cols(rows, 1)
    c1, c2, v2 = p.get("stock"), p.get("target"), p.get("volume")
    if any(x not in cols for x in (c1, c2, v2)) or len({c1, c2, v2}) != 3:
        raise ToolError("Choose three different number columns: stock concentration, wanted concentration and final volume.")
    labels = _sample_labels(rows)
    out, bad = [], 0
    for lab, r in zip(labels, rows[:MAX_ROWS]):
        a, b, v = _num(r.get(c1)), _num(r.get(c2)), _num(r.get(v2))
        if a is None or b is None or v is None:
            continue
        if a <= 0 or b <= 0 or v <= 0 or b > a:
            bad += 1
            out.append([lab, "", "", _sg(a / b if b else None, 5) if (a > 0 and b > 0) else "", "cannot make"])
            continue
        v1 = b * v / a
        out.append([lab, _sg(v1, 6), _sg(v - v1, 6), _sg(a / b, 6), "ok"])
    if not out:
        raise ToolError("No row has all three numbers.")
    notes = "C1 x V1 = C2 x V2: the amount of solute does not change on dilution. Stock volume V1 = C2 x V2 / C1; diluent = V2 - V1. Use the same concentration unit for stock and wanted, and the volume unit comes out in the unit of the final volume. A wanted concentration above the stock cannot be made by dilution."
    return {"title": "Dilution (C1V1)", "blocks": [{"type": "note", "text": notes},
            _cap(["Sample", "Stock volume V1", "Diluent volume", "Dilution factor C1/C2", "Result"], out)]}


_MOL_VOLS = ["1", "2", "5", "10", "20", "25", "50", "100", "200", "250", "500", "1000", "2000", "5000", "10000"]
_MOL_TEMPS = [str(t) for t in range(15, 31)] + ["%d.5" % t for t in range(15, 30)]
_MOL_TEMPS.sort(key=float)


def _mol_pipette(rows, p):
    M = _plugin(_MOL_FILE)
    L = M.LiquidHandlingEngine
    col = p.get("column")
    if col not in _numeric_cols(rows, 1):
        raise ToolError("Choose a column of weighings (numbers).")
    unit = p.get("unit")
    scale = {"mg": 1e-3, "g": 1.0}[unit]
    temp, target = float(p.get("temp")), float(p.get("target"))
    m = [v for v in (_num(r.get(col)) for r in rows[:MAX_ROWS]) if v is not None and v > 0]
    if len(m) < 2:
        raise ToolError("Needs at least 2 weighings (positive numbers).")
    m = m[:500]
    vols = [L.gravimetric_volume(x * scale, temp) for x in m]
    res = L.pipette_calibration(target, vols)
    ratio = L.gravimetric_volume(1.0, temp) / 1000.0
    out = [[str(i + 1), _sg(x, 6), _sg(v, 6), _sg((v - target) / target * 100, 4)] for i, (x, v) in enumerate(zip(m, vols))]
    summ = [["Readings", str(res["n"])], ["Mean volume, uL", _sg(res["mean_volume"], 6)],
            ["Systematic error, uL (mean - nominal)", _sg(res["systematic_error_ul"], 4)],
            ["Systematic error, % of nominal", _sg(res["systematic_error_percent"], 4)],
            ["Standard deviation, uL", _sg(res["std_volume"], 4)], ["CV, % of mean", _sg(res["cv_percent"], 4)],
            ["Conversion at this temperature, uL per mg", _sg(ratio, 6)]]
    notes = "Volume = weighing x (1 - rho_air / rho_weights) / (rho_water - rho_air) (NIST SOP 14, Eqn. 1), with rho_weights = 8.0 g/cm3 and rho_air = 0.0012 g/cm3 (the conventional values of NISTIR 6969, SOP 2), and the density of air-free water at 101.325 kPa from the NIST Chemistry WebBook (IAPWS-95), interpolated between whole degrees. It assumes the balance is adjusted to conventional mass, the water is at the temperature you chose and evaporation is negligible. The systematic error is the mean volume minus the nominal volume and the CV is the standard deviation over the mean. No ISO 8655 limits are shown: the standard could not be read. Compare with the limits on your pipette's certificate."
    return {"title": "Pipette check by weighing water", "blocks": [{"type": "note", "text": notes}, _cap(["Quantity", "Value"], summ),
            _cap(["Reading", "Weighing (" + unit + ")", "Volume, uL", "Error, %"], out)]}


def _mol_qpcr_std(rows, p):
    import numpy as np
    cols = _numeric_cols(rows, 3)
    ct, q = p.get("ct"), p.get("quantity")
    if ct not in cols or q not in cols or ct == q:
        raise ToolError("Choose two different number columns: Ct and quantity (or dilution).")
    log = p.get("scale") == "Already log10"
    pts = []
    for r in rows[:MAX_ROWS]:
        a, b = _num(r.get(ct)), _num(r.get(q))
        if a is None or b is None:
            continue
        if log:
            pts.append((b, a))
        elif b > 0:
            pts.append((math_log10(b), a))
    xs = sorted(set(round(x, 12) for x, _ in pts))
    if len(xs) < 3:
        raise ToolError("Needs standards at 3 or more different quantities.")
    x = np.array([a for a, _ in pts]); y = np.array([b for _, b in pts])
    slope, icpt = np.polyfit(x, y, 1)
    pred = slope * x + icpt
    ss_res = float(np.sum((y - pred) ** 2)); ss_tot = float(np.sum((y - y.mean()) ** 2))
    r2 = 1 - ss_res / ss_tot if ss_tot > 0 else float("nan")
    if slope >= 0:
        raise ToolError("Ct does not fall as the quantity rises, so an efficiency cannot be calculated.")
    E = 10 ** (-1.0 / slope)
    out = [["Standards used", str(len(pts))], ["Slope (Ct per log10 unit)", _sg(slope, 5)], ["Intercept (Ct at log10 quantity = 0)", _sg(icpt, 5)],
           ["R squared", _sg(r2, 5)], ["Amplification per cycle, E = 10^(-1/slope)", _sg(E, 5)], ["Efficiency, (E - 1) x 100 %", _sg((E - 1) * 100, 4)]]
    notes = "Straight line of Ct against log10 quantity by least squares over all points. The amplification factor per cycle is E = 10^(-1/slope) (Pfaffl 2001, Nucleic Acids Res 29:e45; E = 2 is a doubling every cycle, 100 % efficiency). Dilution series as relative quantities (1, 0.1, 0.01 ...) work as well as copy numbers."
    return {"title": "qPCR standard curve", "blocks": [{"type": "note", "text": notes}, _cap(["Quantity", "Value"], out)]}


def math_log10(v):
    import math
    return math.log10(v)


def _mol_group_values(rows):
    vals = []
    for c in _mol_text_cols(rows):
        for r in rows[:MAX_ROWS]:
            v = str(r.get(c, "")).strip()
            if v and v not in vals:
                vals.append(v)
    return vals


def _mol_livak(rows, p):
    import numpy as np
    g, t, rf, cal = p.get("group"), p.get("target"), p.get("reference"), p.get("calibrator")
    if g not in _mol_text_cols(rows):
        raise ToolError("Choose a column that names the group (sample or treatment).")
    nums = _numeric_cols(rows, 2)
    if t not in nums or rf not in nums or t == rf:
        raise ToolError("Choose two different number columns for the target and the reference gene Ct values.")
    data = {}
    for r in rows[:MAX_ROWS]:
        name = str(r.get(g, "")).strip()
        a, b = _num(r.get(t)), _num(r.get(rf))
        if not name:
            continue
        d = data.setdefault(name, ([], []))
        if a is not None:
            d[0].append(a)
        if b is not None:
            d[1].append(b)
    if cal not in data:
        raise ToolError("The calibrator is not one of the groups in that column.")
    st = {}
    for name, (a, b) in data.items():
        if len(a) < 2 or len(b) < 2:
            continue
        sa, sb = float(np.std(a, ddof=1)), float(np.std(b, ddof=1))
        st[name] = (float(np.mean(a)), float(np.mean(b)), float(np.mean(a) - np.mean(b)), float(np.hypot(sa, sb)), len(a), len(b))
    if cal not in st:
        raise ToolError("The calibrator group needs at least 2 target and 2 reference Ct values.")
    dct_cal = st[cal][2]
    out = []
    for name in data:
        if name not in st:
            continue
        mt, mr, dct, sd, na, nb = st[name]
        ddct = dct - dct_cal
        out.append([name, f"{na}/{nb}", _sg(mt, 5), _sg(mr, 5), _sg(dct, 4), _sg(sd, 3), _sg(ddct, 4), _sg(2 ** (-ddct), 4),
                    _sg(2 ** (-(ddct + sd)), 4) + " to " + _sg(2 ** (-(ddct - sd)), 4)])
    notes = "Livak and Schmittgen 2001 (Methods 25:402-408), Eq. [9] and Table 1: the Ct of the target and of the reference are averaged separately for each group; dCt = mean target Ct - mean reference Ct; ddCt = dCt of the group - dCt of the calibrator; amount of target = 2^-ddCt, so the calibrator is 1 by definition. The SD of dCt is the square root of the two SDs squared added (n - 1); the range is 2^-ddCt evaluated at ddCt plus and minus that SD, which is asymmetric, as in the paper. It assumes the target and reference amplify with an efficiency near 100 % and equal to each other (paper section 1.2); the paper tests this with a dCt-against-dilution slope near zero."
    return {"title": "Relative expression (2^-ddCt)", "blocks": [{"type": "note", "text": notes},
            _cap(["Group", "Wells (target/ref)", "Mean target Ct", "Mean reference Ct", "dCt", "SD of dCt", "ddCt", "Fold change 2^-ddCt", "Range (ddCt +/- SD)"], out)]}


def _mol_zprime(rows, p):
    import numpy as np
    M = _plugin(_MOL_FILE)
    A = M.AssayVariabilityEngine
    cols = _numeric_cols(rows, 2)
    pc, nc = p.get("positive"), p.get("negative")
    if pc not in cols or nc not in cols or pc == nc:
        raise ToolError("Choose two different number columns: positive control and negative control signals.")
    pos = np.array([v for v in (_num(r.get(pc)) for r in rows[:MAX_ROWS]) if v is not None], float)
    neg = np.array([v for v in (_num(r.get(nc)) for r in rows[:MAX_ROWS]) if v is not None], float)
    if len(pos) < 2 or len(neg) < 2:
        raise ToolError("Needs at least 2 wells of each control.")
    z = A.z_prime_factor(pos, neg)
    mp, mn = float(pos.mean()), float(neg.mean())
    sp, sn = float(pos.std(ddof=1)), float(neg.std(ddof=1))
    out = [["Positive control: wells, mean, SD, CV %", f"{len(pos)}, {_sg(mp, 5)}, {_sg(sp, 4)}, {_sg(100 * sp / mp, 4) if mp else ''}"],
           ["Negative control: wells, mean, SD, CV %", f"{len(neg)}, {_sg(mn, 5)}, {_sg(sn, 4)}, {_sg(100 * sn / mn, 4) if mn else ''}"],
           ["Assay window |mean+ - mean-|", _sg(abs(mp - mn), 5)], ["Separation band |mean+ - mean-| - 3(SD+ + SD-)", _sg(abs(mp - mn) - 3 * (sp + sn), 5)],
           ["Z' factor", "no separation" if z == float("-inf") else _sg(z, 4)]]
    notes = "Z' = 1 - 3(SD+ + SD-) / |mean+ - mean-|, from the positive and negative control wells with sample standard deviations (n - 1) (formula as printed in PMC7509605, after Zhang, Chung and Oldenburg 1999, J Biomol Screen 4:67-73). Z' is at most 1 and has no lower limit, so it can be far below zero. The NCBI Assay Guidance Manual (NBK83783) recommends Z' of 0.4 or more. Signal-to-noise and SSMD are not given: their definitions could not be checked against a source."
    return {"title": "Assay quality (Z')", "blocks": [{"type": "note", "text": notes}, _cap(["Quantity", "Value"], out)]}


def _mol_hemo(rows, p):
    M = _plugin(_MOL_FILE)
    C = M.CellCountingEngine
    cols = _numeric_cols(rows, 1)
    lc, dc = p.get("live"), p.get("dead")
    if lc not in cols or (dc != "(none)" and dc not in cols) or lc == dc:
        raise ToolError("Choose the number columns for live and dead cell counts.")
    sq, dil = int(p.get("squares")), float(p.get("dilution"))
    labels = _sample_labels(rows)
    out = []
    for lab, r in zip(labels, rows[:MAX_ROWS]):
        a = _num(r.get(lc))
        b = 0.0 if dc == "(none)" else _num(r.get(dc))
        if a is None or b is None or a < 0 or b < 0:
            continue
        res = C.hemocytometer_count(a, b, sq, dil)
        out.append([lab, _sg(a, 5), _sg(b, 5), _sg(res["viable_concentration_cells_per_mL"], 4), _sg(res["concentration_cells_per_mL"], 4),
                    _sg(res["viability_percent"], 4) if (a + b) > 0 else ""])
    if not out:
        raise ToolError("No row has a live count.")
    notes = "Cells per mL = (cells counted / squares counted) x dilution factor x 10,000, which assumes each counted square holds 0.1 uL (a 1 mm x 1 mm square under a 0.1 mm deep chamber: 0.1 mm3). Check the depth of your own chamber and coverslip; chambers of other depths need another factor. The dilution factor includes the stain (1 part cells + 1 part trypan blue = 2). Viability = live / (live + dead)."
    return {"title": "Hemocytometer count", "blocks": [{"type": "note", "text": notes},
            _cap(["Sample", "Live counted", "Dead counted", "Viable cells/mL", "All cells/mL", "Viability, %"], out)]}


def _mol_cfu(rows, p):
    M = _plugin(_MOL_FILE)
    C = M.ColonyCounterEngine
    col = p.get("count")
    if col not in _numeric_cols(rows, 1):
        raise ToolError("Choose a column of colony counts.")
    k, vol = int(p.get("dilution")), float(p.get("volume"))
    labels = _sample_labels(rows)
    out = []
    for lab, r in zip(labels, rows[:MAX_ROWS]):
        n = _num(r.get(col))
        if n is None or n < 0:
            continue
        out.append([lab, _sg(n, 6), _sg(C.cfu_per_ml(n, 10.0 ** k, vol), 4)])
    if not out:
        raise ToolError("No row has a colony count.")
    notes = f"CFU/mL = colonies counted / (volume plated in mL x dilution), here the plate is from the 10^-{k} dilution so the dilution is 10^-{k}, and {_sg(vol, 3)} mL was plated. Colonies from different plates of the same dilution should be averaged first."
    return {"title": "CFU per mL", "blocks": [{"type": "note", "text": notes}, _cap(["Sample", "Colonies", "CFU/mL"], out)]}


def _mol_doubling(rows, p):
    M = _plugin(_MOL_FILE)
    T = M.TimeLapseEngine
    cols = _numeric_cols(rows, 3)
    tc, cc = p.get("time"), p.get("count")
    if tc not in cols or cc not in cols or tc == cc:
        raise ToolError("Choose two different number columns: time and cell count.")
    pts = [(a, b) for a, b in ((_num(r.get(tc)), _num(r.get(cc))) for r in rows[:MAX_ROWS]) if a is not None and b is not None and b > 0]
    if len(pts) < 3:
        raise ToolError("Needs at least 3 time points with a positive count.")
    res = T.doubling_time([b for _, b in pts], [a for a, _ in pts])
    if res is None:
        raise ToolError("The counts do not rise with time, so there is no doubling time.")
    out = [["Points used", str(len(pts))], ["Doubling time (in the time unit of your column)", _sg(res["doubling_time"], 5)],
           ["Growth rate, ln units per time", _sg(res["growth_rate"], 5)], ["R squared of ln(count) against time", _sg(res["r2"], 5)],
           ["Fitted count at time 0", _sg(res["N0"], 5)]]
    notes = "N = N0 x 2^(t / Td): the doubling time is ln 2 divided by the slope of ln(count) against time, by least squares. Use only the exponential phase: lag and plateau points lengthen the doubling time."
    return {"title": "Doubling time", "blocks": [{"type": "note", "text": notes}, _cap(["Quantity", "Value"], out)]}


def _mol_num(n):
    return lambda rows: _numeric_cols(rows, n)


def _mol_pick(i):
    return lambda rows, ch: ch[i] if len(ch) > i else (ch[0] if ch else "")


def _mol_ok(n_num=0, extra=None, msg=""):
    def f(rows):
        if _plugin(_MOL_FILE) is None:
            return False, "Molecular Biology Suite is not part of this copy."
        if len(_numeric_cols(rows, 1 if n_num <= 1 else 2)) < n_num or (extra and not extra(rows)):
            return False, msg
        return True, ""
    return f


TOOLS += [
    {"id": "mol_oligo", "plugin_file": _MOL_FILE, "plugin": MOLPLUGIN, "field": MOLFIELD, "name": "Oligo length, GC % and molecular weight",
     "about": "Length, base counts, GC %, molecular weight and pmol per microgram for each DNA oligo in a column.",
     "applies": lambda rows: (True, "") if _mol_seq_cols(rows) and _plugin(_MOL_FILE) is not None else (False, "Needs a column of DNA sequences (A, C, G, T)."),
     "params": [{"name": "sequence", "label": "Sequence column", "choices": _mol_seq_cols, "default": _mol_first}], "run": _mol_oligo},
    {"id": "mol_dilution", "plugin_file": _MOL_FILE, "plugin": MOLPLUGIN, "field": MOLFIELD, "name": "Dilution (C1V1)",
     "about": "Stock volume and diluent needed to make a volume at a wanted concentration from a stock.",
     "applies": _mol_ok(3, None, "Needs three columns of numbers: stock concentration, wanted concentration, final volume."),
     "params": [{"name": "stock", "label": "Stock concentration column", "choices": _mol_num(1), "default": _mol_pick(0)},
                {"name": "target", "label": "Wanted concentration column", "choices": _mol_num(1), "default": _mol_pick(1)},
                {"name": "volume", "label": "Final volume column", "choices": _mol_num(1), "default": _mol_pick(2)}], "run": _mol_dilution},
    {"id": "mol_pipette", "plugin_file": _MOL_FILE, "plugin": MOLPLUGIN, "field": MOLFIELD, "name": "Pipette check by weighing water",
     "about": "Volume from the weighings of delivered water, with the systematic error and CV against the nominal volume.",
     "applies": _mol_ok(1, None, "Needs a column of weighings of delivered water."),
     "params": [{"name": "column", "label": "Weighing column", "choices": _mol_num(1), "default": _mol_pick(0)},
                {"name": "unit", "label": "Weighing unit", "choices": ["mg", "g"], "default": "mg"},
                {"name": "temp", "label": "Water temperature (C)", "choices": _MOL_TEMPS, "default": "20"},
                {"name": "target", "label": "Nominal volume (uL)", "choices": _MOL_VOLS, "default": "100"}], "run": _mol_pipette},
    {"id": "mol_qpcr_std", "plugin_file": _MOL_FILE, "plugin": MOLPLUGIN, "field": MOLFIELD, "name": "qPCR standard curve and efficiency",
     "about": "Slope, R squared and amplification efficiency from Ct values of a dilution series.",
     "applies": _mol_ok(2, None, "Needs two columns of numbers (at least 3 standards): Ct and quantity or dilution."),
     "params": [{"name": "ct", "label": "Ct column", "choices": _mol_num(3), "default": _mol_pick(0)},
                {"name": "quantity", "label": "Quantity or dilution column", "choices": _mol_num(3), "default": _mol_pick(1)},
                {"name": "scale", "label": "The quantity column holds", "choices": ["Quantity (take log10)", "Already log10"], "default": "Quantity (take log10)"}], "run": _mol_qpcr_std},
    {"id": "mol_livak", "plugin_file": _MOL_FILE, "plugin": MOLPLUGIN, "field": MOLFIELD, "name": "Relative expression (2^-ddCt, Livak)",
     "about": "Fold change of a target gene against a reference gene and a calibrator group, from Ct values of each well.",
     "applies": _mol_ok(2, lambda rows: len(_mol_text_cols(rows)) >= 1, "Needs a column naming the group and two columns of numbers: target Ct and reference Ct, one row per well."),
     "params": [{"name": "group", "label": "Group column", "choices": _mol_text_cols, "default": _mol_first},
                {"name": "target", "label": "Target gene Ct column", "choices": _mol_num(2), "default": _mol_pick(0)},
                {"name": "reference", "label": "Reference gene Ct column", "choices": _mol_num(2), "default": _mol_pick(1)},
                {"name": "calibrator", "label": "Calibrator group (set to 1)", "choices": _mol_group_values, "default": _mol_first}], "run": _mol_livak},
    {"id": "mol_zprime", "plugin_file": _MOL_FILE, "plugin": MOLPLUGIN, "field": MOLFIELD, "name": "Assay quality (Z' factor)",
     "about": "Z' factor, assay window and CVs from positive and negative control wells.",
     "applies": _mol_ok(2, None, "Needs two columns of numbers: positive and negative control signals."),
     "params": [{"name": "positive", "label": "Positive control column", "choices": _mol_num(2), "default": _mol_pick(0)},
                {"name": "negative", "label": "Negative control column", "choices": _mol_num(2), "default": _mol_pick(1)}], "run": _mol_zprime},
    {"id": "mol_hemo", "plugin_file": _MOL_FILE, "plugin": MOLPLUGIN, "field": MOLFIELD, "name": "Hemocytometer cell count",
     "about": "Cells per mL and viability from live and dead counts in counting squares.",
     "applies": _mol_ok(1, None, "Needs a column of live cell counts."),
     "params": [{"name": "live", "label": "Live count column", "choices": _mol_num(1), "default": _mol_pick(0)},
                {"name": "dead", "label": "Dead count column", "choices": lambda rows: _numeric_cols(rows, 1) + ["(none)"], "default": lambda rows, ch: ch[1] if len(ch) > 2 else "(none)"},
                {"name": "squares", "label": "Squares counted", "choices": ["1", "2", "4", "5", "8", "9"], "default": "4"},
                {"name": "dilution", "label": "Dilution factor (including stain)", "choices": ["1", "2", "5", "10", "20", "50", "100"], "default": "2"}], "run": _mol_hemo},
    {"id": "mol_cfu", "plugin_file": _MOL_FILE, "plugin": MOLPLUGIN, "field": MOLFIELD, "name": "CFU per mL from plate counts",
     "about": "Colony-forming units per mL of the original sample from colonies counted on a plate.",
     "applies": _mol_ok(1, None, "Needs a column of colony counts."),
     "params": [{"name": "count", "label": "Colony count column", "choices": _mol_num(1), "default": _mol_pick(0)},
                {"name": "dilution", "label": "Dilution plated (10^-n)", "choices": ["0", "1", "2", "3", "4", "5", "6", "7", "8", "9"], "default": "6"},
                {"name": "volume", "label": "Volume plated (mL)", "choices": ["0.01", "0.02", "0.05", "0.1", "0.2", "0.5", "1"], "default": "0.1"}], "run": _mol_cfu},
    {"id": "mol_doubling", "plugin_file": _MOL_FILE, "plugin": MOLPLUGIN, "field": MOLFIELD, "name": "Doubling time from a growth curve",
     "about": "Doubling time and growth rate from cell counts over time (exponential phase).",
     "applies": _mol_ok(2, None, "Needs two columns of numbers (at least 3 points): time and cell count."),
     "params": [{"name": "time", "label": "Time column", "choices": _mol_num(3), "default": _mol_pick(0)},
                {"name": "count", "label": "Cell count column", "choices": _mol_num(3), "default": _mol_pick(1)}], "run": _mol_doubling},
]

# ---- Multivariate and Compositional tools: PCA, Fisher/linear discriminant analysis, log-ratio transforms of compositions
# Checked by analytic or synthetic tests with known answers (tests in agents/multi/tests.py), and for the compositional
# definitions against Sections 2.1 (Eqs 2, 4, 5 and the Helmert ilr) of arXiv:2110.07967; the 65 % zero substitute is the value
# recommended for multiplicative replacement in Martin-Fernandez et al. (2003), as quoted in Boletin Geologico y Minero 122(4) (igme.es)
# and PMC7542467. Not offered: variation matrix, total variance, robust (MCD) PCA, PLS-DA, random forest, SVM, t-SNE (no source or test read).
_MV_FILE = "pca_lda_explorer"
_CS_FILE = "compositional_stats_pro"
MVPLUGIN = "PCA+LDA Explorer Pro"
MVFIELD = "Multivariate Statistics"
CSPLUGIN = "Compositional Data Analysis PRO"
CSFIELD = "Geology & Geochemistry"
_MV_MAXCOL = 20


def _mv_features(rows, exclude=None, nmax=_MV_MAXCOL):
    return [c for c in _numeric_cols(rows, 5) if c != exclude][:nmax]


def _mv_matrix(rows, cols, labels=None, groups=None):
    import numpy as np
    X, lab, grp = [], [], []
    for i, r in enumerate(rows[:MAX_ROWS]):
        v = [_num(r.get(c)) for c in cols]
        if all(x is not None for x in v):
            X.append(v)
            lab.append(labels[i] if labels else str(i + 1))
            if groups is not None:
                grp.append(groups[i])
    return np.array(X, dtype=float).reshape(len(X), len(cols)), lab, grp


def _mv_pca_core(X, standardise):
    """PCA by singular value decomposition of the centred (and optionally unit-variance) matrix.
    Returns scores, loadings (unit eigenvectors as columns), eigenvalues (variance of each score, n-1 divisor)."""
    import numpy as np
    Xc = X - X.mean(axis=0)
    if standardise:
        sd = Xc.std(axis=0, ddof=1)
        sd[sd == 0] = 1.0
        Xc = Xc / sd
    U, s, Vt = np.linalg.svd(Xc, full_matrices=False)
    # a PCA axis has no sign: make the largest loading of each axis positive so the answer is repeatable
    for k in range(Vt.shape[0]):
        if Vt[k][np.argmax(np.abs(Vt[k]))] < 0:
            Vt[k] = -Vt[k]
    scores = Xc @ Vt.T
    ev = s ** 2 / (X.shape[0] - 1)
    return scores, Vt.T, ev


def _mv_applies(rows):
    if _plugin(_MV_FILE) is None:
        return False, "PCA+LDA Explorer Pro is not part of this copy."
    if len(_numeric_cols(rows, 5)) < 2:
        return False, "Needs at least two columns of numbers (5 or more rows)."
    return True, ""


def _mv_pca(rows, p):
    import numpy as np
    cols = _mv_features(rows)
    X, lab, _ = _mv_matrix(rows, cols, _sample_labels(rows))
    if X.shape[0] < 3:
        raise ToolError("Needs at least 3 rows with a number in every one of the first %d number columns." % len(cols))
    std = p.get("scaling") == "standardise (correlation matrix)"
    scores, load, ev = _mv_pca_core(X, std)
    k = min(int(p.get("components")), len(cols), X.shape[0] - 1)
    tot = ev.sum()
    ratio = ev / tot if tot > 0 else ev * 0
    var = [["PC%d" % (i + 1), _sg(ev[i], 5), _sg(100 * ratio[i], 4), _sg(100 * ratio[:i + 1].sum(), 4)] for i in range(min(len(ev), 10))]
    ld = [[cols[j]] + [_sg(load[j, i], 4) for i in range(k)] for j in range(len(cols))]
    sc = [[lab[r]] + [_sg(scores[r, i], 5) for i in range(k)] for r in range(min(len(lab), 200))]
    note = ("Principal components from the singular value decomposition of the %s matrix of the %d number columns %s (%d complete rows of %d). "
            "Eigenvalue = variance of the component scores (n - 1 divisor). Loadings are unit-length eigenvectors; the sign of each axis is arbitrary and is set so its largest loading is positive. "
            "Checked against an eigendecomposition of the covariance or correlation matrix and against exact scores of constructed data. "
            "Only the first %d columns are used, so choose the table accordingly." % ("standardised" if std else "centred", len(cols), ", ".join(cols[:6]) + (" ..." if len(cols) > 6 else ""), X.shape[0], len(rows), _MV_MAXCOL))
    return {"title": "Principal component analysis", "blocks": [{"type": "note", "text": note},
            _cap(["Component", "Eigenvalue", "Variance, %", "Cumulative, %"], var),
            _cap(["Variable"] + ["PC%d" % (i + 1) for i in range(k)], ld),
            _cap(["Row"] + ["PC%d" % (i + 1) for i in range(k)], sc)]}


def _mv_group_cols(rows):
    seen = {}
    n = 0
    for r in rows[:MAX_ROWS]:
        n += 1
        for kk, v in r.items():
            s = str(v).strip()
            if s:
                seen.setdefault(kk, set()).add(s)
    return [kk for kk, vals in seen.items() if 2 <= len(vals) <= 20 and len(vals) * 3 <= n]


def _mv_lda_fit(X, y_idx, K, prior):
    """Linear discriminant analysis with a pooled within-class covariance (Gaussian classes, equal covariance).
    Score of class k: x' W^-1 m_k - m_k' W^-1 m_k / 2 + ln prior_k. Returns means, W^-1 m_k, constants and Fisher axes."""
    import numpy as np
    n, d = X.shape
    mu = np.array([X[y_idx == k].mean(axis=0) for k in range(K)])
    Sw = sum((X[y_idx == k] - mu[k]).T @ (X[y_idx == k] - mu[k]) for k in range(K)) / (n - K)
    Wi = np.linalg.pinv(Sw)
    coef = mu @ Wi
    const = -0.5 * np.sum(coef * mu, axis=1) + np.log(prior)
    return mu, coef, const, Sw


def _mv_lda_warning(Sw):
    """A warning when variables are (nearly) copies of each other: the discriminant axes are then rounding noise."""
    import numpy as np
    c = np.linalg.cond(Sw)
    if np.isfinite(c) and c <= 1e8:
        return ""
    return ("WARNING: some variables are nearly copies or combinations of each other, so the discriminant axes and scores are not reliable. "
            "Leave out one of the related variables. ")


def _mv_lda_predict(X, coef, const):
    import numpy as np
    return np.argmax(X @ coef.T + const, axis=1)


def _mv_folds(y_idx, K, nf):
    """Deterministic stratified folds: the members of each class are dealt out in row order."""
    import numpy as np
    f = np.zeros(len(y_idx), dtype=int)
    for k in range(K):
        for j, i in enumerate(np.where(y_idx == k)[0]):
            f[i] = j % nf
    return f


def _mv_lda(rows, p):
    import numpy as np
    g = p.get("group")
    if g not in _mv_group_cols(rows):
        raise ToolError("Choose a column that names the group (2 to 20 different values, each used a few times).")
    cols = _mv_features(rows, exclude=g)
    if len(cols) < 2:
        raise ToolError("Needs at least two number columns besides the group column.")
    gl = [str(r.get(g, "")).strip() for r in rows[:MAX_ROWS]]
    X, lab, grp = _mv_matrix(rows, cols, _sample_labels(rows), gl)
    keep = [i for i, v in enumerate(grp) if v]
    X = X[keep]; grp = [grp[i] for i in keep]
    names = sorted(set(grp))
    K = len(names)
    y = np.array([names.index(v) for v in grp])
    counts = np.bincount(y, minlength=K)
    if K < 2 or counts.min() < 2:
        raise ToolError("Each group needs at least 2 complete rows, and there must be at least 2 groups.")
    n, d = X.shape
    if n <= d + K:
        raise ToolError("Too few rows (%d) for %d variables and %d groups: need more rows than variables plus groups." % (n, d, K))
    prior = counts / n if p.get("priors") == "proportional to group size" else np.full(K, 1.0 / K)
    mu_all = X.mean(axis=0)
    sd = X.std(axis=0, ddof=1)
    sd[sd == 0] = 1.0
    Z = (X - mu_all) / sd                    # linear discriminant analysis does not change under scaling; this only conditions the arithmetic
    mu, coef, const, Sw = _mv_lda_fit(Z, y, K, prior)
    pred = _mv_lda_predict(Z, coef, const)
    resub = float(np.mean(pred == y))
    cvp = np.full(n, -1)
    nfs = p.get("folds")
    nf = int(counts.min()) if nfs == "leave one out" else min(int(nfs), int(counts.min()))
    if nfs == "leave one out":
        folds = np.arange(n)
    else:
        folds = _mv_folds(y, K, nf)
    for f in sorted(set(folds.tolist())):
        te = folds == f
        tr = ~te
        trc = np.bincount(y[tr], minlength=K)
        if trc.min() < 2 or tr.sum() <= d + K:
            continue
        pr = trc / tr.sum() if p.get("priors") == "proportional to group size" else np.full(K, 1.0 / K)
        m = Z[tr].mean(axis=0)
        s2 = Z[tr].std(axis=0, ddof=1); s2[s2 == 0] = 1.0
        mu_f, coef_f, const_f, _ = _mv_lda_fit((Z[tr] - m) / s2, y[tr], K, pr)
        cvp[te] = _mv_lda_predict((Z[te] - m) / s2, coef_f, const_f)
    ok = cvp >= 0
    if ok.sum() == 0:
        raise ToolError("Cross-validation could not be done: too few rows in a training set.")
    cv = float(np.mean(cvp[ok] == y[ok]))
    cm = np.zeros((K, K), dtype=int)
    for a, b in zip(y[ok], cvp[ok]):
        cm[a, b] += 1
    # Fisher axes: eigenvectors of Sw^-1 Sb, scaled so that the pooled within-group variance of the axis is 1
    Sb = sum(counts[k] * np.outer(mu[k] - Z.mean(axis=0), mu[k] - Z.mean(axis=0)) for k in range(K))
    vals, vecs = np.linalg.eig(np.linalg.pinv(Sw) @ Sb)
    order = np.argsort(-vals.real)[:min(K - 1, d)]
    ax = []
    for o in order:
        v = vecs[:, o].real
        v = v / np.sqrt(v @ Sw @ v)
        if v[np.argmax(np.abs(v))] < 0:
            v = -v
        ax.append((float(vals[o].real), v))
    summ = [["Rows used", str(n)], ["Variables", str(d)], ["Groups", str(K)], ["Priors", "group sizes" if p.get("priors") == "proportional to group size" else "equal"],
            ["Accuracy on the same rows (optimistic), %", _sg(100 * resub, 4)],
            ["Cross-validated accuracy (%s folds), %%" % ("leave-one-out" if nfs == "leave one out" else nf), _sg(100 * cv, 4)]]
    cmr = [[names[a]] + [str(int(v)) for v in cm[a]] + [str(int(counts[a]))] for a in range(K)]
    axr = [["LD%d" % (i + 1), _sg(v, 4)] for i, (v, _) in enumerate(ax)]
    note = ("Linear discriminant analysis with a pooled within-group covariance (equal-covariance Gaussian groups): a row goes to the group with the largest x'W^-1 m_k - m_k'W^-1 m_k/2 + ln(prior_k). "
            "The Fisher axes are the eigenvectors of W^-1 B (W within-group, B between-group scatter); the eigenvalue is the between/within variance ratio of that axis. "
            "The confusion matrix is cross-validated (rows = true group, columns = predicted; deterministic stratified folds, the training part re-standardised each time). "
            "Checked against an independent Fisher derivation and on separable and overlapping synthetic groups. The first %d number columns are used; rows with a gap are left out." % _MV_MAXCOL)
    note = _mv_lda_warning(Sw) + note
    return {"title": "Linear discriminant analysis", "blocks": [{"type": "note", "text": note}, _cap(["Quantity", "Value"], summ),
            _cap(["True \\ predicted"] + names + ["Rows"], cmr), _cap(["Fisher axis", "Between/within ratio"], axr)]}


# ---- compositional data
def _cs_cols(rows, n):
    cols = _numeric_cols(rows, 3)
    return cols if n == "all" else cols[:int(n)]


def _cs_applies(rows):
    if _plugin(_CS_FILE) is None:
        return False, "Compositional Data Analysis PRO is not part of this copy."
    if len(_numeric_cols(rows, 3)) < 3:
        return False, "Needs at least three columns of numbers (the parts of the composition), 3 or more rows."
    return True, ""


_CS_PARTS = ["all", "3", "4", "5", "6", "8", "10", "12", "15", "20"]
_CS_ZERO = ["stop if any value is 0 or below", "replace 0 by 65 % of the column's smallest positive value"]


def _cs_matrix(rows, p):
    """Complete rows of the chosen parts as an array; zeros handled as chosen. Returns X, labels, parts, number of zeros replaced."""
    import numpy as np
    pl = _plugin(_CS_FILE)
    cols = _cs_cols(rows, p.get("parts"))
    if len(cols) < 3:
        raise ToolError("Needs at least three parts (number columns).")
    X, lab, _ = _mv_matrix(rows, cols, _sample_labels(rows))
    if X.shape[0] < 3:
        raise ToolError("Needs at least 3 rows with a number in every chosen column.")
    if (X < 0).any():
        raise ToolError("A negative value cannot be a part of a composition.")
    nz = int((X <= 0).sum())
    if nz and not p.get("zeros", _CS_ZERO[0]).startswith("replace"):
        raise ToolError("%d value(s) are 0: a log-ratio is undefined for 0. Choose the option that replaces zeros, or remove those columns." % nz)
    if (X > 0).sum(axis=0).min() == 0:
        raise ToolError("A column has no value above zero in any row; leave it out.")
    obj = pl.CompositionalStatsProPlugin.__new__(pl.CompositionalStatsProPlugin)
    Xf = obj._fix_zeros(X)
    return Xf, X, lab, cols, obj, nz


def _cs_zero_note(nz):
    return (" %d zero value(s) were replaced by 65 %% of the smallest positive value in their column. That 65 %% is the fraction recommended for a detection limit (Martin-Fernandez et al. 2003, multiplicative replacement); here the smallest positive value stands in for the detection limit and the other values are only re-closed, so treat it as a rough substitute." % nz) if nz else ""


def _cs_transform(rows, p):
    import numpy as np
    Xf, X, lab, cols, obj, nz = _cs_matrix(rows, p)
    t = p.get("transform")
    if t == "closure (percent)":
        Y = 100 * Xf / Xf.sum(axis=1, keepdims=True)
        head = cols
    elif t == "clr":
        Y = obj._clr(X)
        head = cols
    elif t == "ilr":
        Y, _ = obj._ilr(X)
        head = ["ilr%d" % (i + 1) for i in range(Y.shape[1])]
    else:
        den = p.get("denominator")
        if den not in cols:
            raise ToolError("Choose a denominator among the parts used.")
        j = cols.index(den)
        order = [j] + [i for i in range(len(cols)) if i != j]
        Y = obj._alr(X[:, order])
        head = ["ln(%s/%s)" % (cols[i], den) for i in order[1:]]
    out = [[lab[r]] + [_sg(v, 5) for v in Y[r]] for r in range(min(len(lab), 200))]
    if t == "closure (percent)":
        chk = "Each row sums to 100."
    elif t == "clr":
        chk = "Each row sums to 0 (largest deviation %s)." % _sg(float(np.abs(Y.sum(axis=1)).max()), 2)
    elif t == "ilr":
        chk = "Basis: row i contrasts part i against the geometric mean of the parts after it, coefficients sqrt(s/(1+s)) and -sqrt(1/(s(1+s))) with s the number of parts after part i, in the column order of the table (a different order gives a different but equivalent set of coordinates). Orthonormal; Euclidean distances of the ilr coordinates equal Aitchison distances."
    else:
        chk = "ln of each other part over the chosen denominator."
    note = "Transform of %d rows by %d parts (%s). %s" % (len(lab), len(cols), ", ".join(cols[:6]) + (" ..." if len(cols) > 6 else ""), chk) + _cs_zero_note(nz)
    note += " Definitions of closure, clr and ilr: arXiv:2110.07967 Section 2.1. Checked exactly (sums, scale invariance, isometry)."
    return {"title": "Log-ratio transform (" + t + ")", "blocks": [{"type": "note", "text": note}, _cap(["Row"] + head, out)]}


def _cs_distance(rows, p):
    import numpy as np
    Xf, X, lab, cols, obj, nz = _cs_matrix(rows, p)
    C = Xf / Xf.sum(axis=1, keepdims=True)
    L = np.log(C)
    clr = L - L.mean(axis=1, keepdims=True)
    gm = np.exp(L.mean(axis=0))
    centre = gm / gm.sum()
    cc = np.log(centre) - np.log(centre).mean()
    dc = np.sqrt(((clr - cc) ** 2).sum(axis=1))
    k = min(int(p.get("matrix")), len(lab))
    D = np.sqrt(((clr[:k, None, :] - clr[None, :k, :]) ** 2).sum(axis=2))
    cen = [[c, _sg(100 * v, 5)] for c, v in zip(cols, centre)]
    dist = [[lab[r], _sg(dc[r], 5)] for r in range(min(len(lab), 200))]
    mat = [[lab[i]] + [_sg(D[i, j], 4) for j in range(k)] for i in range(k)]
    note = ("The centre is the closed geometric mean of each part over the %d rows (percent). Aitchison distance between two compositions = Euclidean distance between their clr vectors "
            "(= sqrt(1/(2D) sum_i sum_j (ln(x_i/x_j) - ln(y_i/y_j))^2); arXiv:2110.07967 Eq. 4). It does not change when a row is multiplied by a constant. Checked against the double-sum formula." % len(lab)) + _cs_zero_note(nz)
    return {"title": "Compositional centre and Aitchison distance", "blocks": [{"type": "note", "text": note},
            _cap(["Part", "Centre, %"], cen), _cap(["Row", "Distance to the centre"], dist), _cap(["Aitchison distance"] + lab[:k], mat)]}


def _cs_pca(rows, p):
    import numpy as np
    Xf, X, lab, cols, obj, nz = _cs_matrix(rows, p)
    clr = obj._clr(X)
    std = p.get("scaling") == "standardise the clr columns (as the plugin does)"
    scores, load, ev = _mv_pca_core(clr, std)
    r = len(cols) - 1                         # the clr columns sum to zero: rank is at most D - 1
    ev = ev[:r]
    ratio = ev / ev.sum() if ev.sum() > 0 else ev * 0
    k = min(2, r)
    var = [["PC%d" % (i + 1), _sg(100 * ratio[i], 4), _sg(100 * ratio[:i + 1].sum(), 4)] for i in range(min(r, 10))]
    ld = [[cols[j]] + [_sg(load[j, i], 4) for i in range(k)] for j in range(len(cols))]
    sc = [[lab[i]] + [_sg(scores[i, q], 5) for q in range(k)] for i in range(min(len(lab), 200))]
    note = ("PCA of the clr-transformed parts (%d rows, %d parts), by singular value decomposition. With the clr columns only centred this is the usual compositional PCA of Aitchison geometry; "
            "standardising the columns first (what the plugin does) weights every part's log-ratio equally and changes the result. Only D - 1 components exist because the clr columns sum to zero. "
            "Checked: scores equal those of the ilr coordinates up to a rotation when only centred." % (len(lab), len(cols))) + _cs_zero_note(nz)
    return {"title": "Compositional PCA (clr)", "blocks": [{"type": "note", "text": note},
            _cap(["Component", "Variance, %", "Cumulative, %"], var), _cap(["Part"] + ["PC%d" % (i + 1) for i in range(k)], ld),
            _cap(["Row"] + ["PC%d" % (i + 1) for i in range(k)], sc)]}


_CS_P_PARTS = {"name": "parts", "label": "Number of number-columns used as parts (from the first)", "choices": _CS_PARTS, "default": "all"}
_CS_P_ZERO = {"name": "zeros", "label": "Zeros", "choices": _CS_ZERO, "default": _CS_ZERO[0]}
TOOLS += [
    {"id": "mv_pca", "plugin_file": _MV_FILE, "plugin": MVPLUGIN, "field": MVFIELD, "name": "Principal component analysis",
     "about": "Eigenvalues, variance explained, loadings and scores of the number columns, with correlation or covariance scaling.",
     "applies": _mv_applies,
     "params": [{"name": "scaling", "label": "Scaling", "choices": ["standardise (correlation matrix)", "centre only (covariance matrix)"], "default": "standardise (correlation matrix)"},
                {"name": "components", "label": "Components shown", "choices": ["2", "3", "4", "5"], "default": "3"}], "run": _mv_pca},
    {"id": "mv_lda", "plugin_file": _MV_FILE, "plugin": MVPLUGIN, "field": MVFIELD, "name": "Linear discriminant analysis",
     "about": "Classify rows into groups from the number columns: cross-validated accuracy, confusion matrix and Fisher axes.",
     "applies": lambda rows: (_mv_applies(rows) if _mv_applies(rows)[0] and _mv_group_cols(rows) else ((False, "Needs a column that names the group (2 to 20 values) and two number columns.") if _mv_applies(rows)[0] else _mv_applies(rows))),
     "params": [{"name": "group", "label": "Group column", "choices": _mv_group_cols, "default": lambda rows, ch: ch[0] if ch else ""},
                {"name": "priors", "label": "Prior probabilities", "choices": ["proportional to group size", "equal"], "default": "proportional to group size"},
                {"name": "folds", "label": "Cross-validation", "choices": ["5", "10", "leave one out"], "default": "5"}], "run": _mv_lda},
    {"id": "cs_transform", "plugin_file": _CS_FILE, "plugin": CSPLUGIN, "field": CSFIELD, "name": "Log-ratio transform (clr, alr, ilr)",
     "about": "Closure to percent, centred, additive or isometric log-ratio coordinates of a composition (the parts are number columns).",
     "applies": _cs_applies,
     "params": [{"name": "transform", "label": "Transform", "choices": ["closure (percent)", "clr", "alr", "ilr"], "default": "clr"},
                {"name": "denominator", "label": "alr denominator part", "choices": lambda rows: _numeric_cols(rows, 3), "default": lambda rows, ch: ch[-1] if ch else ""}, _CS_P_PARTS, _CS_P_ZERO],
     "run": _cs_transform},
    {"id": "cs_distance", "plugin_file": _CS_FILE, "plugin": CSPLUGIN, "field": CSFIELD, "name": "Compositional centre and Aitchison distance",
     "about": "Closed geometric-mean centre, each row's Aitchison distance to it and a distance matrix of the first rows.",
     "applies": _cs_applies,
     "params": [{"name": "matrix", "label": "Rows in the distance matrix", "choices": ["5", "8", "10", "12", "15"], "default": "8"}, _CS_P_PARTS, _CS_P_ZERO], "run": _cs_distance},
    {"id": "cs_pca", "plugin_file": _CS_FILE, "plugin": CSPLUGIN, "field": CSFIELD, "name": "Compositional PCA (clr)",
     "about": "Principal components of the clr-transformed composition: variance explained, loadings of each part and scores.",
     "applies": _cs_applies,
     "params": [{"name": "scaling", "label": "Scaling of the clr columns", "choices": ["centre only (Aitchison geometry)", "standardise the clr columns (as the plugin does)"], "default": "centre only (Aitchison geometry)"}, _CS_P_PARTS, _CS_P_ZERO],
     "run": _cs_pca},
]

# ---- Spatial Kriging & Density: experimental variogram and model fit, ordinary kriging on a grid, leave-one-out cross-validation, inverse distance weighting
# The calculations are the plugin's own module-level functions (variogram_model, experimental_variogram, fit_variogram, ordinary_kriging_point), so the phone and the window cannot disagree.
# Sources actually read: Zimmerman and Stein, Classical Geostatistical Methods, ch. 3 of the Handbook of Spatial Statistics (homepage.divms.uiowa.edu/~dzimmer/spatialstats/Chapter3.pdf):
# method-of-moments semivariogram estimator, effective range = 95 % of the sill (about 3a for the exponential and sqrt(3) a for the Gaussian model), gamma(0) = 0, kriging system Gamma lambda + X phi = gamma with X' lambda = x0.
# Checked by tests with known answers (agents/spatial/tests.py): hand-computed estimator, kriging against a variance minimisation from the covariance, exactness, weights summing to 1, parameter recovery.
# Not offered: simple kriging (needs a known mean that a choice list cannot give), anisotropy, universal kriging, block kriging, and the KDE and histogram tabs (no source read).
_KR_FILE = "spatial_kriging"
_KR_MAX_POINTS = 1500
_KR_MODELS = ["Spherical", "Exponential", "Gaussian"]
_KR_PLUG = {"plugin_file": _KR_FILE, "plugin": "Spatial Kriging & Density", "field": "GIS & Spatial Science"}


def _kr_pick(ch, keys, pos):
    for k in keys:
        for c in ch:
            if k in str(c).lower().replace(" ", "").replace("_", ""):
                return c
    return ch[pos] if len(ch) > pos else ""


def _kr_applies(rows):
    if _plugin(_KR_FILE) is None:
        return False, "Spatial Kriging & Density is not part of this copy."
    if len(_numeric_cols(rows, 5)) < 3:
        return False, "Needs three columns of numbers (at least 5 points): easting or longitude, northing or latitude, and the measured value."
    return True, ""


def _kr_data(rows, p):
    import numpy as np
    cols = _numeric_cols(rows, 5)
    names = [p.get("x"), p.get("y"), p.get("value")]
    if any(n not in cols for n in names) or len(set(names)) != 3:
        raise ToolError("Choose a different number column for each of x, y and value.")
    pts, dropped = [], 0
    for r in rows:
        v = [_num(r.get(n)) for n in names]
        if None in v:
            dropped += 1
        else:
            pts.append(v)
    if len(pts) < 5:
        raise ToolError("Needs at least 5 rows with a number in all three columns.")
    if len(pts) > _KR_MAX_POINTS:
        raise ToolError(f"This tool runs on at most {_KR_MAX_POINTS} points from the phone; the table has {len(pts)} complete rows.")
    a = np.array(pts, float)
    if len({(x, y) for x, y in a[:, :2]}) < len(a):
        raise ToolError("Some rows share the same x and y. Remove or average them first: two samples at one place make the kriging system singular.")
    if np.ptp(a[:, 0]) == 0 or np.ptp(a[:, 1]) == 0 or np.ptp(a[:, 2]) == 0:
        raise ToolError("Needs variation in x, y and the value.")
    return a[:, 0], a[:, 1], a[:, 2], dropped


def _kr_fit(K, x, y, z, model, nb):
    h, g, n = K.experimental_variogram(x, y, z, nb)
    keep = h > 0
    h, g, n = h[keep], g[keep], n[keep]
    if len(h) < 4:
        raise ToolError("Too few non-empty distance classes to fit a variogram; use fewer classes or more points.")
    (nug, sl, rg), ok = K.fit_variogram(h, g, model)
    return h, g, n, float(nug), float(sl), float(rg), ok


def _kr_note(dropped):
    return f"{dropped} rows without a number in all three columns were left out. " if dropped else ""


def _kr_krige_at(K, tree, x, y, z, qx, qy, k, model, nug, sl, rg):
    """Ordinary kriging with the k nearest samples; returns estimates and kriging variances."""
    import numpy as np
    kk = min(k, len(x))
    q = np.column_stack([qx, qy])
    _, idx = tree.query(q, k=kk)
    idx = np.atleast_2d(idx).reshape(len(q), kk)
    est = np.empty(len(q)); var = np.empty(len(q))
    for i in range(len(q)):
        j = idx[i]
        try:
            est[i], var[i], _ = K.ordinary_kriging_point(x[j], y[j], z[j], q[i, 0], q[i, 1], model, nug, sl, rg)
        except np.linalg.LinAlgError:
            est[i], var[i] = float("nan"), float("nan")
    return est, var


def _kr_variogram(rows, p):
    K = _plugin(_KR_FILE)
    x, y, z, dropped = _kr_data(rows, p)
    model = p["model"]
    h, g, n, nug, sl, rg, ok = _kr_fit(K, x, y, z, model, int(p["classes"]))
    fit = K.variogram_model(h, model, nug, sl, rg)
    res = float(((g - fit) ** 2).sum() ** 0.5)
    note = (_kr_note(dropped) + f"Matheron estimator: for each distance class, half the mean squared difference of the pairs in it. {len(x)} points, {int(n.sum())} pairs. "
            "Nugget n, partial sill s (total sill n + s) and range a are a least-squares fit to all classes, unweighted, with a no larger than the largest class distance; "
            "a is the practical range, where the model reaches 95 % of its sill (exponential: n + s(1 - exp(-3h/a)); Gaussian: n + s(1 - exp(-3h^2/a^2))).")
    if not ok:
        note += " The fit did not converge; the values shown are only the starting guess."
    return {"title": f"Variogram ({model})", "blocks": [
        {"type": "note", "text": note},
        _cap(["Parameter", "Value"], [["Model", model], ["Nugget", _sg(nug)], ["Partial sill", _sg(sl)], ["Total sill (nugget + partial sill)", _sg(nug + sl)],
                                     ["Practical range", _sg(rg)], ["Root of summed squared residuals", _sg(res)]]),
        _cap(["Mean distance", "Semivariance", "Pairs", "Fitted model"], [[_sg(a), _sg(b), str(int(c)), _sg(d)] for a, b, c, d in zip(h, g, n, fit)])]}


def _kr_grid(rows, p):
    import numpy as np
    from scipy.spatial import cKDTree
    K = _plugin(_KR_FILE)
    x, y, z, dropped = _kr_data(rows, p)
    model, ng = p["model"], int(p["grid"])
    h, g, n, nug, sl, rg, ok = _kr_fit(K, x, y, z, model, int(p["classes"]))
    gx = np.linspace(x.min(), x.max(), ng); gy = np.linspace(y.min(), y.max(), ng)
    GX, GY = np.meshgrid(gx, gy)
    qx, qy = GX.ravel(), GY.ravel()
    est, var = _kr_krige_at(K, cKDTree(np.column_stack([x, y])), x, y, z, qx, qy, int(p["neighbors"]), model, nug, sl, rg)
    good = np.isfinite(est)
    note = (_kr_note(dropped) + f"Ordinary kriging with the {min(int(p['neighbors']), len(x))} nearest samples of each cell, {model} variogram fitted to the data "
            f"(nugget {_sg(nug)}, partial sill {_sg(sl)}, practical range {_sg(rg)}). The grid spans the bounding box of the samples; kriging variance = sum of weight x semivariance to the cell + the Lagrange multiplier. "
            "Kriging variance depends only on where the samples are and on the fitted variogram, not on the sample values.")
    if not ok:
        note += " The variogram fit did not converge; the estimates use its starting guess."
    if (~good).any():
        note += f" {int((~good).sum())} cells could not be solved and are left blank."
    warning = K.reliability_warning(model, nug, sl, est, z)
    if warning:
        note = warning + " " + note
    rowsout = [[_sg(a), _sg(b), _sg(c) if np.isfinite(c) else "", _sg(d) if np.isfinite(d) else ""] for a, b, c, d in zip(qx, qy, est, var)]
    summ = [["Cells", str(len(qx))], ["Estimate: minimum", _sg(np.nanmin(est))], ["Estimate: mean", _sg(np.nanmean(est))], ["Estimate: maximum", _sg(np.nanmax(est))],
            ["Sample values: minimum and maximum", f"{_sg(z.min())} and {_sg(z.max())}"], ["Kriging variance: mean", _sg(np.nanmean(var))]]
    return {"title": "Ordinary kriging on a grid", "blocks": [{"type": "note", "text": note}, _cap(["Quantity", "Value"], summ),
                                                              _cap(["x", "y", "Estimate", "Kriging variance"], rowsout)]}


def _kr_loo(rows, p):
    import numpy as np
    from scipy.spatial import cKDTree
    K = _plugin(_KR_FILE)
    x, y, z, dropped = _kr_data(rows, p)
    model, k = p["model"], int(p["neighbors"])
    h, g, n, nug, sl, rg, ok = _kr_fit(K, x, y, z, model, int(p["classes"]))
    est = np.full(len(x), np.nan); var = np.full(len(x), np.nan)
    kk = min(k, len(x) - 1)
    tree = cKDTree(np.column_stack([x, y]))
    _, idx = tree.query(np.column_stack([x, y]), k=kk + 1)
    for i in range(len(x)):
        j = [m for m in idx[i] if m != i][:kk]
        try:
            est[i], var[i], _ = K.ordinary_kriging_point(x[j], y[j], z[j], x[i], y[i], model, nug, sl, rg)
        except np.linalg.LinAlgError:
            pass
    good = np.isfinite(est)
    e = est[good] - z[good]
    note = (_kr_note(dropped) + f"Each sample is left out in turn and predicted by ordinary kriging from its {kk} nearest other samples; error = prediction minus measured value. "
            f"The {model} variogram is fitted once to all the data (nugget {_sg(nug)}, partial sill {_sg(sl)}, practical range {_sg(rg)}), so it has seen each left-out value; this makes the errors somewhat optimistic.")
    warning = K.reliability_warning(model, nug, sl, est, z)
    if warning:
        note = warning + " " + note
    summ = [["Samples predicted", str(int(good.sum()))], ["Mean error", _sg(e.mean())], ["Mean absolute error", _sg(np.abs(e).mean())],
            ["Root mean squared error", _sg(float(np.sqrt((e ** 2).mean())))], ["Standard deviation of the measured values", _sg(z.std(ddof=1))]]
    worst = np.argsort(-np.abs(np.where(good, est - z, 0)))[:min(20, int(good.sum()))]
    return {"title": "Leave-one-out cross-validation (kriging)", "blocks": [{"type": "note", "text": note}, _cap(["Quantity", "Value"], summ),
                                                                            _cap(["x", "y", "Measured", "Predicted", "Error"], [[_sg(x[i]), _sg(y[i]), _sg(z[i]), _sg(est[i]), _sg(est[i] - z[i])] for i in worst])]}


def _kr_idw_at(K, x, y, z, qx, qy, power, k, skip_self=False):
    """Inverse distance weighting over the k nearest samples (the plugin's idw_point); skip_self leaves each sample out of its own estimate."""
    import numpy as np
    from scipy.spatial import cKDTree
    kk = min(k, len(x) - (1 if skip_self else 0))
    d, idx = cKDTree(np.column_stack([x, y])).query(np.column_stack([qx, qy]), k=kk + (1 if skip_self else 0))
    d = np.asarray(d).reshape(len(qx), -1); idx = np.asarray(idx).reshape(len(qx), -1)
    out = np.empty(len(qx))
    for i in range(len(qx)):
        d_i, j = d[i], idx[i]
        if skip_self:
            d_i, j = d_i[1:], j[1:]
        out[i] = K.idw_point(d_i, z[j], power)
    return out


def _kr_idw(rows, p):
    import numpy as np
    K = _plugin(_KR_FILE)
    x, y, z, dropped = _kr_data(rows, p)
    power, ng, k = float(p["power"]), int(p["grid"]), int(p["neighbors"])
    gx = np.linspace(x.min(), x.max(), ng); gy = np.linspace(y.min(), y.max(), ng)
    GX, GY = np.meshgrid(gx, gy)
    qx, qy = GX.ravel(), GY.ravel()
    est = _kr_idw_at(K, x, y, z, qx, qy, power, k)
    loo = _kr_idw_at(K, x, y, z, x, y, power, k, skip_self=True)
    e = loo - z
    note = (_kr_note(dropped) + f"Inverse distance weighting: estimate = sum(z / d^{_sg(power)}) / sum(1 / d^{_sg(power)}) over the {min(k, len(x))} nearest samples; a cell on a sample takes its value. "
            "The grid spans the bounding box of the samples. IDW gives no measure of uncertainty and never predicts outside the range of the sample values. The error summary is leave-one-out.")
    summ = [["Cells", str(len(qx))], ["Estimate: minimum", _sg(est.min())], ["Estimate: mean", _sg(est.mean())], ["Estimate: maximum", _sg(est.max())],
            ["Leave-one-out mean error", _sg(e.mean())], ["Leave-one-out root mean squared error", _sg(float(np.sqrt((e ** 2).mean())))]]
    return {"title": "Inverse distance weighting on a grid", "blocks": [{"type": "note", "text": note}, _cap(["Quantity", "Value"], summ),
                                                                         _cap(["x", "y", "Estimate"], [[_sg(a), _sg(b), _sg(c)] for a, b, c in zip(qx, qy, est)])]}


_KR_NUM = lambda rows: _numeric_cols(rows, 5)
_KR_XYV = [{"name": "x", "label": "Easting or longitude column", "choices": _KR_NUM, "default": lambda rows, ch: _kr_pick(ch, ["easting", "lon", "x"], 0)},
           {"name": "y", "label": "Northing or latitude column", "choices": _KR_NUM, "default": lambda rows, ch: _kr_pick(ch, ["northing", "lat", "y"], 1)},
           {"name": "value", "label": "Value column", "choices": _KR_NUM, "default": lambda rows, ch: next((c for c in ch if c != _kr_pick(ch, ["easting", "lon", "x"], 0) and c != _kr_pick(ch, ["northing", "lat", "y"], 1)), ch[-1] if ch else "")}]
_KR_MODEL = {"name": "model", "label": "Variogram model", "choices": _KR_MODELS, "default": "Spherical"}
_KR_CLASSES = {"name": "classes", "label": "Distance classes", "choices": ["8", "10", "12", "15", "20"], "default": "15"}
_KR_NEIGH = {"name": "neighbors", "label": "Nearest samples used", "choices": ["6", "8", "12", "16"], "default": "12"}
_KR_GRID = {"name": "grid", "label": "Grid size (cells per side)", "choices": ["10", "15", "20", "25"], "default": "15"}
TOOLS += [
    dict(_KR_PLUG, id="kr_variogram", name="Experimental variogram and model fit", about="Matheron semivariogram by distance class and a fitted spherical, exponential or Gaussian model (nugget, sill, practical range).",
         applies=_kr_applies, params=_KR_XYV + [_KR_MODEL, _KR_CLASSES], run=_kr_variogram),
    dict(_KR_PLUG, id="kr_grid", name="Ordinary kriging on a grid", about="Kriged estimate and kriging variance on a regular grid over the sample area, with the variogram fitted to the data.",
         applies=_kr_applies, params=_KR_XYV + [_KR_MODEL, _KR_CLASSES, _KR_NEIGH, _KR_GRID], run=_kr_grid),
    dict(_KR_PLUG, id="kr_loo", name="Kriging cross-validation (leave one out)", about="Predicts each sample from its neighbours without it: mean error, mean absolute error, RMSE and the worst misses.",
         applies=_kr_applies, params=_KR_XYV + [_KR_MODEL, _KR_CLASSES, _KR_NEIGH], run=_kr_loo),
    dict(_KR_PLUG, id="kr_idw", name="Inverse distance weighting on a grid", about="IDW estimate on a regular grid with leave-one-out error, for comparison with kriging.",
         applies=_kr_applies, params=_KR_XYV + [{"name": "power", "label": "Distance power", "choices": ["1", "2", "3", "4"], "default": "2"}, _KR_NEIGH, _KR_GRID], run=_kr_idw),
]

# ---- Structural Suite: orientation conversions, Fisher statistics, orientation tensor (Woodcock K and C), angles, apparent dip, rose counts
# Sources actually read: Tauxe, Essentials of Paleomagnetism, chapter 11 (pmagpy.github.io/Essentials-JupyterBook/chapter11: Eqs 11.14-11.18, Fisher 1953 statistics) and the open-access Geological Magazine paper
# "Magnetic shape fabric analysis from syntectonic granites: a study based on the eigenvalue method" (cambridge.org, S0016756822000747: orientation tensor, S1 >= S2 >= S3, K = ln(S1/S2)/ln(S2/S3), C = ln(S1/S3); K > 1 cluster, K < 1 girdle).
# The rest is checked analytically: pole = dip direction + 180, plane points satisfy n.v = 0, equal-area ring areas, conformal scale of the equal-angle net, apparent dip tan a = tan(dip) sin(beta), angles from direction cosines, rose counts of known sets.
# Not offered: density contouring (the plugin's method is its own heuristic, not Kamb or Fisher counting), bootstrap cones and the Bingham/Kent statistics, fold-axis statistics beyond the tensor eigenvector.
import numpy as _st_np
_ST_FILE = "structural_suite"
_ST_PLUG = {"plugin_file": _ST_FILE, "plugin": "Structural Suite", "field": "Structural Geology"}
_ST_NUM = lambda rows: _numeric_cols(rows, 1)
_ST_PLANE_FMT = ["Strike (right-hand rule) / dip", "Dip direction / dip"]


def _st_pick(ch, *keys, pos=0):
    for k in keys:
        for c in ch:
            if k in str(c).lower().replace(" ", "").replace("_", ""):
                return c
    return ch[pos] if len(ch) > pos else ""


def _st_applies(n, msg):
    return lambda rows: (True, "") if len(_numeric_cols(rows, 1)) >= n and _plugin(_ST_FILE) is not None else (False, msg)


def _st_cols(rows, p, names):
    cols = _numeric_cols(rows, 1)
    pick = [p.get(n) for n in names]
    if any(c not in cols for c in pick) or len(set(pick)) != len(pick):
        raise ToolError("Choose a different number column for each of: " + ", ".join(names) + ".")
    return pick


def _st_label(r, i):
    return str(i + 1)


def _st_pairs(rows, p, a, b, kind):
    """Rows with both numbers inside the range of the data kind; returns (index, first, second) and the count left out."""
    ca, cb = _st_cols(rows, p, [a, b])
    out, bad = [], 0
    for i, r in enumerate(rows[:MAX_ROWS]):
        x, y = _num(r.get(ca)), _num(r.get(cb))
        if x is None or y is None:
            bad += 1
            continue
        if not (0 <= x <= 360 and (0 <= y <= 90)):
            bad += 1
            continue
        out.append((i, x, y))
    return out, bad


def _st_plane_strike(fmt, x):
    return (x - 90.0) % 360.0 if fmt == "Dip direction / dip" else x % 360.0


def _st_left(bad):
    return f" {bad} rows with a missing value or a value outside 0 to 360 (azimuth) or 0 to 90 (dip, plunge) are left out." if bad else ""


def _st_planes(rows, p):
    M = _plugin(_ST_FILE)
    S = M.StructMath
    fmt, proj = p["format"], p["projection"]
    pr, bad = _st_pairs(rows, p, "azimuth", "dip", "plane")
    if not pr:
        raise ToolError("No row has an azimuth (0 to 360) and a dip (0 to 90).")
    net = M.StructuralSuitePlugin.equal_area if proj.startswith("Equal area") else M.StructuralSuitePlugin.equal_angle
    out = []
    for i, x, d in pr:
        st = _st_plane_strike(fmt, x)
        pt, pp = S.pole_of_plane(st, d)
        v = S.vec(pt, pp)
        px, py = net(pp, pt)
        out.append([str(i + 1), _fmt(st, 2), _fmt(S.dip_direction(st), 2), _fmt(d, 2), _fmt(pt, 2), _fmt(pp, 2),
                    _fmt(float(v[0]), 4), _fmt(float(v[1]), 4), _fmt(float(v[2]), 4), _fmt(float(px), 4), _fmt(float(py), 4)])
    note = ("Strike follows the right-hand rule: the plane dips to the right when you face along the strike, so the dip direction is strike + 90. The pole (normal) is the line that plunges 90 - dip toward the dip direction + 180. "
            "Direction cosines are (north, east, down). The net position is for the lower hemisphere, north up, east right, on a circle of radius 1 (a horizontal line on the edge, a vertical line at the centre): "
            "equal area r = sqrt(2) sin(c/2), equal angle r = tan(c/2), with c = 90 - plunge. Checked: pole = dip direction + 180; the ring areas of the equal-area net are in the ratio of the solid angles; the equal-angle net has the same scale along and across a ring."
            + _st_left(bad))
    return {"title": "Planes: dip direction, pole and net position", "blocks": [{"type": "note", "text": note},
            _cap(["Row", "Strike", "Dip direction", "Dip", "Pole trend", "Pole plunge", "Pole N", "Pole E", "Pole down", "Net x (east)", "Net y (north)"], out)]}


def _st_vectors(rows, p, kind):
    """Unit vectors (north, east, down) from either lines or poles to planes."""
    S = _plugin(_ST_FILE).StructMath
    if kind.startswith("Lines"):
        pr, bad = _st_pairs(rows, p, "azimuth", "angle", "line")
        vs = [S.vec(x, y) for i, x, y in pr]
    else:
        pr, bad = _st_pairs(rows, p, "azimuth", "angle", "plane")
        vs = [S.vec(*S.pole_of_plane(_st_plane_strike(p["format"], x), y)) for i, x, y in pr]
    return vs, bad


def _st_fisher(rows, p):
    S = _plugin(_ST_FILE).StructMath
    vs, bad = _st_vectors(rows, p, p["data"])
    if len(vs) < 2:
        raise ToolError("Needs at least 2 rows with both numbers.")
    pe = float(p["conf"])
    try:
        f = S.fisher(vs, 1.0 - pe / 100.0)
    except ValueError as e:
        raise ToolError(str(e))
    m = f["mean"]
    mt, mp = S.to_line(m, lower=False)
    k = f["k"]
    out = [["Vectors used (N)", str(f["N"])], ["Resultant length R", _sg(f["R"], 6)], ["Mean R / N", _sg(f["R"] / f["N"], 5)],
           ["Mean direction, trend", _fmt(mt, 2)], ["Mean direction, plunge (negative = pointing up)", _fmt(mp, 2)],
           ["Precision k = (N-1)/(N-R)", "infinite (all vectors equal)" if k == float("inf") else _sg(k, 5)],
           [f"{p['conf']} % confidence cone, alpha", _fmt(f["alpha"], 3)]]
    if k != float("inf") and k > 25:
        out.append(["Approximation 140/sqrt(kN) (reliable for k above about 25)", _fmt(140.0 / (k * f["N"]) ** 0.5, 3)])
    if p["data"].startswith("Poles") and mp >= 0:
        out.append(["Mean plane, strike / dip (right-hand rule)", f"{(mt + 90.0) % 360:.1f} / {90.0 - mp:.1f}"])
    note = ("Fisher (1953) statistics for unit vectors as given in Tauxe, Essentials of Paleomagnetism, Eqs 11.14 to 11.17: R is the length of the vector sum, the mean direction is the sum divided by R, k is estimated as (N-1)/(N-R), "
            "and the cone about the mean that holds the true mean with the chosen confidence is arccos[1 - ((N-R)/R)((1/p)^(1/(N-1)) - 1)]. Checked by hand on small sets and against the pole of a spread of vectors of known mean. "
            "The statistics assume one cluster of directions with a sign (arrows), so a girdle, or axes that point either way (lines on both sides of the horizontal), give meaningless values: use the orientation tensor tool for those. "
            "The lines are taken as they are (the sense of the vector is kept; a trend of 350 and a trend of 10 are neighbours)." + _st_left(bad))
    return {"title": "Fisher statistics of a set of directions", "blocks": [{"type": "note", "text": note}, _cap(["Quantity", "Value"], out)]}


def _st_tensor(rows, p):
    S = _plugin(_ST_FILE).StructMath
    vs, bad = _st_vectors(rows, p, p["data"])
    if len(vs) < 3:
        raise ToolError("Needs at least 3 rows with both numbers.")
    w, V = S.orientation_tensor(vs)
    K, C = S.woodcock(w)
    lines = [S.to_line(V[:, j]) for j in range(3)]
    if K is None:
        shape = "undefined"
    elif K == float("inf") or K > 1:
        shape = "cluster (K above 1)"
    elif K < 1:
        shape = "girdle (K below 1)"
    else:
        shape = "K = 1"
    out = [["Vectors used (N)", str(len(vs))], ["S1", _sg(float(w[0]), 6)], ["S2", _sg(float(w[1]), 6)], ["S3", _sg(float(w[2]), 6)],
           ["V1 (trend / plunge)", f"{lines[0][0]:.1f} / {lines[0][1]:.1f}"], ["V2 (trend / plunge)", f"{lines[1][0]:.1f} / {lines[1][1]:.1f}"], ["V3 (trend / plunge)", f"{lines[2][0]:.1f} / {lines[2][1]:.1f}"],
           ["Shape K = ln(S1/S2) / ln(S2/S3)", "" if K is None else ("infinite" if K == float("inf") else _sg(K, 5))],
           ["Strength C = ln(S1/S3)", "" if C is None else _sg(C, 5)], ["Shape class", shape]]
    note = ("The orientation tensor is the sum of v v^T over unit vectors divided by N; its eigenvalues S1 >= S2 >= S3 add to 1 and V1, V2, V3 are the axes (V1 the best-fit axis of a cluster, V3 the pole to a girdle, so for poles to folded layers V3 is the fold axis). "
            "Woodcock's shape K = ln(S1/S2)/ln(S2/S3) and strength C = ln(S1/S3), with K above 1 for clusters and below 1 for girdles, as in the open-access paper named in the source note. "
            "Checked on a tight cluster, a perfect girdle and an even spread of known vectors (S = 1/3 each, C = 0). The sign of the vectors does not matter here, so axes are fine. K and C are undefined when S3 is 0 (all vectors in one plane) and K is infinite when S2 = S3." + _st_left(bad))
    return {"title": "Orientation tensor, Woodcock shape and strength", "blocks": [{"type": "note", "text": note}, _cap(["Quantity", "Value"], out)]}


def _st_angle(rows, p):
    S = _plugin(_ST_FILE).StructMath
    kind = p["kind"]
    names = ["a1", "a2", "b1", "b2"]
    cols = _st_cols(rows, p, names)
    out, bad = [], 0
    for i, r in enumerate(rows[:MAX_ROWS]):
        a1, a2, b1, b2 = [_num(r.get(c)) for c in cols]
        if None in (a1, a2, b1, b2) or not (0 <= a1 <= 360 and 0 <= b1 <= 360 and 0 <= a2 <= 90 and 0 <= b2 <= 90):
            bad += 1
            continue
        if kind.startswith("Lines"):
            v1, v2 = S.vec(a1, a2), S.vec(b1, b2)
            ang = S.angle_between(v1, v2)
            out.append([str(i + 1), _fmt(ang, 3), _fmt(180.0 - ang, 3), "", ""])
        else:
            n1, n2 = S.vec(*S.pole_of_plane(a1, a2)), S.vec(*S.pole_of_plane(b1, b2))
            ang = S.angle_between(n1, n2)
            cr = _st_np.cross(n1, n2)
            if _st_np.linalg.norm(cr) < 1e-9:
                out.append([str(i + 1), _fmt(ang, 3), _fmt(180.0 - ang, 3), "parallel", ""])
            else:
                t, pl = S.to_line(cr)
                out.append([str(i + 1), _fmt(ang, 3), _fmt(180.0 - ang, 3), _fmt(t, 2), _fmt(pl, 2)])
    if not out:
        raise ToolError("No row has all four numbers in range.")
    if kind.startswith("Lines"):
        note = "Angle between two lines from their direction cosines, arccos|v1 . v2|, the acute angle; the second column is the supplement (the angle if one line is reversed). Lines have trend 0 to 360 and plunge 0 to 90 (down)."
        cols_out = ["Row", "Acute angle", "Supplement", "", ""]
    else:
        note = ("Angle between two planes as the angle between their poles (strike by the right-hand rule), the acute value and its supplement, and the line where the planes cross: the cross product of the two poles, shown as trend and plunge in the lower hemisphere. "
                "Checked: two vertical planes striking 0 and 90 meet at 90 degrees along a vertical line; a plane against itself gives 0 and a parallel result.")
        cols_out = ["Row", "Acute angle", "Supplement", "Intersection trend", "Intersection plunge"]
    note += " Angles are in degrees." + _st_left(bad)
    return {"title": "Angle between " + ("lines" if kind.startswith("Lines") else "planes"), "blocks": [{"type": "note", "text": note}, _cap(cols_out, out)]}


def _st_apparent(rows, p):
    S = _plugin(_ST_FILE).StructMath
    pr, bad = _st_pairs(rows, p, "azimuth", "dip", "plane")
    if not pr:
        raise ToolError("No row has an azimuth (0 to 360) and a dip (0 to 90).")
    d = float(p["direction"])
    out = []
    for i, x, dp in pr:
        st = _st_plane_strike(p["format"], x)
        a = S.apparent_dip(st, dp, d)
        out.append([str(i + 1), _fmt(st, 2), _fmt(dp, 2), _fmt(abs(a), 3), "down toward " + _fmt(d, 0) if a > 1e-9 else ("up toward " + _fmt(d, 0) if a < -1e-9 else "level")])
    note = ("Apparent dip of a plane along a vertical section running in the chosen direction (degrees clockwise from north): tan(apparent dip) = tan(true dip) x sin(angle between the section direction and the strike). "
            "It equals the true dip when the section is at right angles to the strike and is 0 along the strike. The last column says whether the plane goes down or up along the chosen direction. "
            "Checked against the direct calculation from the pole (n . v = 0) for every direction in steps of 10 degrees." + _st_left(bad))
    return {"title": f"Apparent dip along {d:.0f} degrees", "blocks": [{"type": "note", "text": note}, _cap(["Row", "Strike", "True dip", "Apparent dip", "Along the section"], out)]}


def _st_rose(rows, p):
    S = _plugin(_ST_FILE).StructMath
    (col,) = _st_cols(rows, p, ["azimuth"])
    az = [v for v in (_num(r.get(col)) for r in rows[:MAX_ROWS]) if v is not None and 0 <= v <= 360]
    if not az:
        raise ToolError("No row has an azimuth between 0 and 360.")
    b = int(p["bin"])
    axial = p["data"].startswith("Axial")
    cnt = S.rose_counts(az, float(b), axial)
    tot = int(cnt.sum())
    out = [[f"{i * b} to {(i + 1) * b}", str(int(c)), _fmt(100.0 * c / tot, 2)] for i, c in enumerate(cnt)]
    left = len([r for r in rows[:MAX_ROWS] if str(r.get(col, "")).strip() != ""]) - len(az)
    note = (f"{len(az)} azimuths in bins of {b} degrees, each bin counting from its lower limit up to but not including its upper limit; 360 counts as 0. "
            + ("Axial data (strikes, lines with no sense) are entered twice, at the azimuth and at the azimuth + 180, so the diagram is symmetric and the counts add to twice the number of readings. " if axial else
               "Directional data are counted once, at the azimuth given. ")
            + "Checked: the counts add to the number of readings (twice that for axial data) and a set of known azimuths falls in the expected bins, including 360 and 359.9." + (f" {left} values outside 0 to 360 or not numbers are left out." if left else ""))
    return {"title": "Rose diagram counts", "blocks": [{"type": "note", "text": note}, _cap(["Bin (degrees)", "Count", "Share, %"], out)]}


_ST_AZ = {"name": "azimuth", "label": "Strike or trend column (degrees)", "choices": _ST_NUM, "default": lambda rows, ch: _st_pick(ch, "strike", "trend", "azimuth", "dipdir")}
_ST_DIP = {"name": "dip", "label": "Dip column (degrees)", "choices": _ST_NUM, "default": lambda rows, ch: _st_pick(ch, "dip", "plunge", pos=1)}
_ST_ANG = {"name": "angle", "label": "Dip or plunge column (degrees)", "choices": _ST_NUM, "default": lambda rows, ch: _st_pick(ch, "dip", "plunge", pos=1)}
_ST_FMT = {"name": "format", "label": "Planes are given as", "choices": _ST_PLANE_FMT, "default": "Strike (right-hand rule) / dip"}
TOOLS += [
    dict(_ST_PLUG, id="st_planes", name="Planes: dip direction, pole and net position", about="Dip direction, pole to the plane (trend and plunge, direction cosines) and equal-area or equal-angle net position from strike and dip.",
         applies=_st_applies(2, "Needs two columns of numbers: strike (or dip direction) and dip."),
         params=[_ST_AZ, _ST_DIP, _ST_FMT, {"name": "projection", "label": "Net", "choices": ["Equal area (Schmidt)", "Equal angle (Wulff)"], "default": "Equal area (Schmidt)"}], run=_st_planes),
    dict(_ST_PLUG, id="st_fisher", name="Mean direction and Fisher statistics", about="Resultant length, mean direction, precision k and confidence cone of a set of lines or poles to planes (Fisher 1953).",
         applies=_st_applies(2, "Needs two columns of numbers (at least 2 rows): trend and plunge, or strike and dip."),
         params=[_ST_AZ, _ST_ANG, {"name": "data", "label": "Rows are", "choices": ["Lines (trend, plunge)", "Poles to planes (strike, dip)"], "default": "Lines (trend, plunge)"}, _ST_FMT,
                 {"name": "conf", "label": "Confidence, %", "choices": ["90", "95", "99"], "default": "95"}], run=_st_fisher),
    dict(_ST_PLUG, id="st_tensor", name="Orientation tensor, Woodcock shape and strength", about="Eigenvalues and axes of the orientation tensor of lines or poles, with Woodcock's K (shape) and C (strength).",
         applies=_st_applies(2, "Needs two columns of numbers (at least 3 rows): trend and plunge, or strike and dip."),
         params=[_ST_AZ, _ST_ANG, {"name": "data", "label": "Rows are", "choices": ["Lines (trend, plunge)", "Poles to planes (strike, dip)"], "default": "Lines (trend, plunge)"}, _ST_FMT], run=_st_tensor),
    dict(_ST_PLUG, id="st_angle", name="Angle between lines or planes", about="Angle between two lines, or between two planes with the line where they cross, from four columns.",
         applies=_st_applies(4, "Needs four columns of numbers: first trend or strike, first plunge or dip, second trend or strike, second plunge or dip."),
         params=[{"name": "kind", "label": "Each row holds two", "choices": ["Lines (trend, plunge)", "Planes (strike, dip)"], "default": "Lines (trend, plunge)"},
                 {"name": "a1", "label": "First: trend or strike", "choices": _ST_NUM, "default": lambda rows, ch: _st_pick(ch, "trend1", "strike1", "t1", "s1", pos=0)},
                 {"name": "a2", "label": "First: plunge or dip", "choices": _ST_NUM, "default": lambda rows, ch: _st_pick(ch, "plunge1", "dip1", "p1", "d1", pos=1)},
                 {"name": "b1", "label": "Second: trend or strike", "choices": _ST_NUM, "default": lambda rows, ch: _st_pick(ch, "trend2", "strike2", "t2", "s2", pos=2)},
                 {"name": "b2", "label": "Second: plunge or dip", "choices": _ST_NUM, "default": lambda rows, ch: _st_pick(ch, "plunge2", "dip2", "p2", "d2", pos=3)}], run=_st_angle),
    dict(_ST_PLUG, id="st_apparent", name="Apparent dip", about="Apparent dip of each plane along a chosen section direction.",
         applies=_st_applies(2, "Needs two columns of numbers: strike (or dip direction) and dip."),
         params=[_ST_AZ, _ST_DIP, _ST_FMT, {"name": "direction", "label": "Section direction (degrees clockwise from north)", "choices": [str(x) for x in range(0, 360, 10)], "default": "0"}], run=_st_apparent),
    dict(_ST_PLUG, id="st_rose", name="Rose diagram counts", about="Counts per direction bin of a column of azimuths, directional or axial (each reading also at +180).",
         applies=_st_applies(1, "Needs a column of azimuths in degrees."),
         params=[{"name": "azimuth", "label": "Azimuth column (degrees)", "choices": _ST_NUM, "default": lambda rows, ch: _st_pick(ch, "strike", "trend", "azimuth")},
                 {"name": "bin", "label": "Bin size (degrees)", "choices": ["5", "10", "15", "20", "30", "45"], "default": "10"},
                 {"name": "data", "label": "Data are", "choices": ["Directional (trends, wind-like)", "Axial (strikes, doubled)"], "default": "Directional (trends, wind-like)"}], run=_st_rose),
]
_BY_ID = {t["id"]: t for t in TOOLS}

# ---- Isotope Mixing Models: binary, hyperbolic (two ratios), ternary and Rayleigh calculations
# Everything here is mass balance or an analytic solution, tested against synthetic mixtures with known fractions
# (agents/isomix/tests.py). The hyperbola coefficients and curvature are Sohn (2005), Geochem. Geophys. Geosyst. 6, Q11007
# (free full text), and were also checked against the mass-balance curve. Not offered: Monte Carlo, Bayesian, Mahalanobis,
# least-squares inversion and REE inversion (no exact known answer to test against, or no source read).
_IM_FILE = "isotope_mixing_models"
IMPLUGIN = "Isotope Mixing Models"
IMFIELD = "Isotopes"
_IM_NONE = "none"


def _im_split(rows, p, n):
    """End-members are the first or last n rows; the other rows are the samples."""
    where = p.get("em")
    if where not in ("first %d rows" % n, "last %d rows" % n):
        raise ToolError("Choose where the %d end-member rows are." % n)
    rs = rows[:MAX_ROWS]
    if len(rs) < n + 1:
        raise ToolError("Needs the %d end-member rows and at least one sample row." % n)
    lab = _sample_labels(rs)
    if where.startswith("first"):
        return rs[:n], rs[n:], lab[n:]
    return rs[-n:], rs[:-n], lab[:-n]


def _im_vals(row, cols, pos=True):
    v = [_num(row.get(c)) for c in cols]
    if any(x is None for x in v):
        return None
    if pos and any(x <= 0 for x in v):
        return None
    return v


def _im_cols(rows, p, names, optional=(), lo=2):
    cols = _numeric_cols(rows, lo)
    pick = []
    for n in names:
        v = p.get(n)
        if v not in cols:
            raise ToolError("Choose a number column for " + n + ".")
        pick.append(v)
    for n in optional:
        v = p.get(n)
        if v not in (None, "", _IM_NONE):
            if v not in cols:
                raise ToolError("Choose a number column for " + n + ".")
            pick.append(v)
        else:
            pick.append(None)
    used = [x for x in pick if x]
    if len(set(used)) != len(used):
        raise ToolError("Choose different columns for each item.")
    return pick


def _im_binary(rows, p):
    im = _plugin(_IM_FILE)
    rc, cc = _im_cols(rows, p, ["ratio"], ["conc"])
    ems, smp, sl = _im_split(rows, p, 2)
    e = [(_num(r.get(rc)), _num(r.get(cc)) if cc else 1.0) for r in ems]
    if any(a is None or b is None or b <= 0 for a, b in e):
        raise ToolError("Both end-member rows need a ratio and, if a concentration column is chosen, a positive concentration.")
    (R1, C1), (R2, C2) = e
    if R1 == R2:
        raise ToolError("The two end-members have the same ratio: the fractions are not determined.")
    out = []; n_out = 0
    for r, name in zip(smp, sl):
        R = _num(r.get(rc))
        if R is None:
            continue
        den = C1 * (R - R1) + C2 * (R2 - R)
        if den == 0:
            continue
        f1 = float(im.fraction_from_ratio(R, R1, C1, R2, C2))
        flag = "" if -1e-9 <= f1 <= 1 + 1e-9 else "outside the end-members"
        n_out += bool(flag)
        row = [name, _sg(R, 6), _sg(100 * f1, 5), _sg(100 * (1 - f1), 5)]
        if cc:
            Cs = _num(r.get(cc))
            if Cs is not None and C1 != C2:
                fc = (Cs - C2) / (C1 - C2)
                row += [_sg(100 * fc, 5), _sg(100 * (f1 - fc), 3)]
            else:
                row += ["", ""]
        row.append(flag)
        out.append(row)
    if not out:
        raise ToolError("No sample row has a usable ratio.")
    cols = ["Sample", "Ratio", "End-member 1, % of mass", "End-member 2, % of mass"] + (["End-member 1 from concentration, %", "Difference, % points"] if cc else []) + ["Note"]
    notes = ["Mass balance of the denominator element: R = (f C1 R1 + (1-f) C2 R2) / (f C1 + (1-f) C2), solved for f, with f the mass fraction of end-member 1. "
             + ("Concentrations are those of the element in the denominator of the ratio. " if cc else "No concentration column: both end-members are taken to have the same denominator concentration, which gives the straight line f = (R2 - R)/(R2 - R1); it is also the form to use for delta values. ")
             + ("The fraction from the concentration itself (f = (C - C2)/(C1 - C2)) is shown as a consistency check: a large difference means the samples are not a two-component mixture of these end-members. " if cc else "")
             + "Fractions outside 0 to 100 % are not clipped; they mean the sample lies beyond the end-members.",
             "Checked: synthetic mixtures with known fractions are recovered to rounding error, with and without concentrations. Applies to ratios whose denominator isotope is a fixed share of the element in both end-members (true for Sr, Nd, Pb, Hf to a close approximation)."]
    if n_out:
        notes.append("%d sample(s) fall outside the end-members." % n_out)
    return {"title": "Binary mixing", "blocks": [{"type": "note", "text": " ".join(notes)}, _cap(cols, out)]}


def _im_hyper(rows, p):
    im = _plugin(_IM_FILE)
    xc, yc, bc, ac = _im_cols(rows, p, ["x", "y"], ["xconc", "yconc"])
    ems, smp, sl = _im_split(rows, p, 2)
    vals = []
    for r in ems:
        v = _im_vals(r, [xc, yc], pos=False)
        b = _num(r.get(bc)) if bc else 1.0
        a = _num(r.get(ac)) if ac else 1.0
        if v is None or b is None or a is None or a <= 0 or b <= 0:
            raise ToolError("Both end-member rows need an x ratio, a y ratio and positive concentrations in any chosen concentration column.")
        vals.append((v[0], v[1], a, b))
    (X1, Y1, a1, b1), (X2, Y2, a2, b2) = vals
    if X1 == X2 or Y1 == Y2:
        raise ToolError("The two end-members have the same x or the same y ratio: the fractions are not determined.")
    c_ = im.mixing_curvature(a1, b1, a2, b2)
    out = []
    for r, name in zip(smp, sl):
        v = _im_vals(r, [xc, yc], pos=False)
        if v is None:
            continue
        fx = float(im.fraction_from_ratio(v[0], X1, b1, X2, b2))
        fy = float(im.fraction_from_ratio(v[1], Y1, a1, Y2, a2))
        out.append([name, _sg(v[0], 6), _sg(v[1], 6), _sg(100 * fx, 5), _sg(100 * fy, 5), _sg(100 * (fx - fy), 3)])
    if not out:
        raise ToolError("No sample row has both ratios.")
    shape = "straight line (c = 1)" if abs(c_ - 1) < 1e-9 else "hyperbola (curved)"
    summ = [["Curvature c = (a1/b1) / (a2/b2)", _sg(c_, 6)], ["Mixing line shape", shape]]
    notes = ["Two ratios of two end-members (end-member 1 and 2 in the chosen rows). The mixing line in the x-y plane is the hyperbola A x + B x y + C y + D = 0 with A = a2 b1 Y2 - a1 b2 Y1, B = a1 b2 - a2 b1, C = a2 b1 X1 - a1 b2 X2, D = a1 b2 X2 Y1 - a2 b1 X1 Y2, and its curvature is c = (a1/b1)/(a2/b2) (Sohn 2005; X, Y ratios, a the concentration of the y-ratio denominator, b of the x-ratio denominator). The line is straight only when c = 1. "
             "Each sample gets a mass fraction of end-member 1 from the x ratio and from the y ratio separately (mass balance R = (f C1 R1 + (1-f) C2 R2)/(f C1 + (1-f) C2)); a sample on the mixing line gives the same fraction twice, so the difference is the misfit. Fractions are not clipped.",
             "Checked: the Sohn coefficients vanish on synthetic mass-balance mixtures, the fractions from x and y agree to rounding error on them, and a known mixture is recovered. With no concentration column both end-members are taken to have the same denominator concentration (c = 1)."]
    return {"title": "Mixing hyperbola in a ratio-ratio plot", "blocks": [{"type": "note", "text": " ".join(notes)}, _cap(["Quantity", "Value"], summ),
                                                                      _cap(["Sample", "x ratio", "y ratio", "End-member 1 from x, %", "End-member 1 from y, %", "Difference, % points"], out)]}


def _im_ternary(rows, p):
    import numpy as np
    im = _plugin(_IM_FILE)
    cols = _numeric_cols(rows, 3)
    picks = [p.get("a"), p.get("b"), p.get("c")]
    iso = [x for x in picks if x and x != _IM_NONE]
    if len(iso) < 2 or any(x not in cols for x in iso) or len(set(iso)) != len(iso):
        raise ToolError("Choose two or three different number columns (ratios or deltas).")
    cc = p.get("conc")
    if cc in (None, "", _IM_NONE):
        cc = None
    elif cc not in cols or cc in iso:
        raise ToolError("Choose a concentration column that is not one of the ratio columns.")
    ems, smp, sl = _im_split(rows, p, 3)
    E = []; C = []
    for r in ems:
        v = _im_vals(r, iso, pos=False)
        cv = _num(r.get(cc)) if cc else 1.0
        if v is None or cv is None or cv <= 0:
            raise ToolError("All three end-member rows need every chosen ratio and, if chosen, a positive concentration.")
        E.append(v); C.append(cv)
    E = np.array(E); C = np.array(C)
    out = []; n_out = 0
    for r, name in zip(smp, sl):
        v = _im_vals(r, iso, pos=False)
        if v is None:
            continue
        try:
            w, res = im.solve_fractions(E, v)
        except ValueError as ex:
            raise ToolError(str(ex))
        f = (w / C) / np.sum(w / C) if cc else w
        flag = "" if np.all(f >= -1e-9) and np.all(f <= 1 + 1e-9) else "outside the end-member triangle"
        n_out += bool(flag)
        out.append([name] + [_sg(100 * x, 5) for x in f] + [_sg(res, 3), flag])
    if not out:
        raise ToolError("No sample row has every chosen ratio.")
    notes = ["Linear mixing of three end-members in the chosen isotope columns: sample = w1 EM1 + w2 EM2 + w3 EM3 with w1 + w2 + w3 = 1, solved exactly with two columns and by least squares with three (the columns are used in their own units, unscaled; the misfit is 0 when the sample lies on the plane of the end-members). "
             + ("With a concentration column the weights are concentration-weighted, w_i = f_i C_i / sum(f_j C_j), and are converted to mass fractions f_i; use this only when every chosen column is a ratio of the same element (for example three Pb ratios) so that one concentration applies. " if cc else
                "Without concentrations the end-members are taken to have the same denominator concentration (or the columns are deltas), so the weights are mass fractions. Mixing of ratios of different elements with different concentrations is curved and is not solved here. ")
             + "Fractions outside 0 to 100 % are not clipped.",
             "Checked: synthetic mixtures with known fractions are recovered to rounding error in two and in three columns, with and without concentrations. Three end-members on one line are refused."]
    if n_out:
        notes.append("%d sample(s) fall outside the triangle." % n_out)
    return {"title": "Ternary mixing", "blocks": [{"type": "note", "text": " ".join(notes)},
                                                  _cap(["Sample", "End-member 1, %", "End-member 2, %", "End-member 3, %", "Misfit", "Note"], out)]}


def _im_rayleigh(rows, p):
    import numpy as np
    im = _plugin(_IM_FILE)
    (fc,) = _im_cols(rows, p, ["fraction"], lo=1)
    d0, alpha = float(p.get("delta0")), float(p.get("alpha"))
    lab = _sample_labels(rows[:MAX_ROWS])
    out = []
    for r, name in zip(rows[:MAX_ROWS], lab):
        f = _num(r.get(fc))
        if f is None or not (0 < f <= 1):
            continue
        res = (d0 + 1000.0) * float(im.rayleigh_ratio(1.0, f, alpha)) - 1000.0
        inst = alpha * (res + 1000.0) - 1000.0
        acc = (d0 + 1000.0) * ((1 - f ** alpha) / (1 - f) if f < 1 else alpha) - 1000.0
        out.append([name, _sg(f, 5), _sg(res, 6), _sg(inst, 6), _sg(acc, 6)])
    if not out:
        raise ToolError("No row has a remaining fraction above 0 and up to 1.")
    notes = ["Rayleigh distillation of a closed reservoir from which product is removed at once: R = R0 f^(alpha - 1), where f is the fraction of the denominator (major) isotope still left, alpha = R(product)/R(residue) at each instant, and R is the ratio of the minor to the major isotope. In delta notation delta(residue) = (delta0 + 1000) f^(alpha - 1) - 1000. The instantaneous product is alpha (delta(residue) + 1000) - 1000. The accumulated product, all product removed so far, is delta0 + 1000 times (1 - f^alpha)/(1 - f), minus 1000 (alpha at f = 1). The minor isotope remaining is the fraction f^alpha of its starting amount.",
             "Checked: against a numerical integration of the isotope balance dNh/dNl = alpha Nh/Nl, mass balance of the accumulated product, and the limits alpha = 1 (nothing changes) and f = 1. Values are exact for the ratio; using delta values for the ratio is exact because delta is a linear rescaling of it. alpha is held constant (no temperature or rate change)."]
    return {"title": "Rayleigh fractionation", "blocks": [{"type": "note", "text": " ".join(notes)},
                                                      _cap(["Sample", "Fraction remaining", "Residue, per mil", "Instantaneous product, per mil", "Accumulated product, per mil"], out)]}


def _im_applies(rows, lo, why, nres=1):
    if _plugin(_IM_FILE) is None:
        return False, "Isotope Mixing Models is not part of this copy."
    if len(_numeric_cols(rows, lo)) < nres:
        return False, why
    return True, ""


_IM_NUM = lambda rows: _numeric_cols(rows, 3)
_IM_OPT = lambda rows: [_IM_NONE] + _numeric_cols(rows, 2)   # a concentration is often given for the end-members only
TOOLS += [
    {"id": "im_binary", "plugin_file": _IM_FILE, "plugin": IMPLUGIN, "field": IMFIELD,
     "name": "Binary mixing fractions", "about": "Mass fraction of two end-members in each sample from one isotope ratio, with or without concentrations.",
     "applies": lambda rows: _im_applies(rows, 3, "Needs a column of isotope ratios or deltas with two end-member rows and at least one sample row."),
     "params": [{"name": "ratio", "label": "Ratio or delta column", "choices": _IM_NUM, "default": lambda rows, ch: ch[0] if ch else ""},
                {"name": "conc", "label": "Denominator concentration column (optional)", "choices": _IM_OPT, "default": _IM_NONE},
                {"name": "em", "label": "End-member rows", "choices": ["first 2 rows", "last 2 rows"], "default": "first 2 rows"}], "run": _im_binary},
    {"id": "im_hyper", "plugin_file": _IM_FILE, "plugin": IMPLUGIN, "field": IMFIELD,
     "name": "Mixing hyperbola and curvature", "about": "Curvature of the two-end-member mixing line in a ratio-ratio plot, and the fraction from each ratio.",
     "applies": lambda rows: _im_applies(rows, 3, "Needs two columns of isotope ratios with two end-member rows and at least one sample row.", 2),
     "params": [{"name": "x", "label": "x ratio column", "choices": _IM_NUM, "default": lambda rows, ch: ch[0] if ch else ""},
                {"name": "y", "label": "y ratio column", "choices": _IM_NUM, "default": lambda rows, ch: ch[1] if len(ch) > 1 else ""},
                {"name": "xconc", "label": "Concentration of the x-ratio denominator (optional)", "choices": _IM_OPT, "default": _IM_NONE},
                {"name": "yconc", "label": "Concentration of the y-ratio denominator (optional)", "choices": _IM_OPT, "default": _IM_NONE},
                {"name": "em", "label": "End-member rows", "choices": ["first 2 rows", "last 2 rows"], "default": "first 2 rows"}], "run": _im_hyper},
    {"id": "im_ternary", "plugin_file": _IM_FILE, "plugin": IMPLUGIN, "field": IMFIELD,
     "name": "Ternary mixing fractions", "about": "Fractions of three end-members in each sample from two or three isotope columns.",
     "applies": lambda rows: _im_applies(rows, 4, "Needs two or three columns of isotope ratios or deltas, three end-member rows and at least one sample row.", 2),
     "params": [{"name": "a", "label": "First isotope column", "choices": lambda rows: _numeric_cols(rows, 3), "default": lambda rows, ch: ch[0] if ch else ""},
                {"name": "b", "label": "Second isotope column", "choices": lambda rows: _numeric_cols(rows, 3), "default": lambda rows, ch: ch[1] if len(ch) > 1 else ""},
                {"name": "c", "label": "Third isotope column (optional)", "choices": lambda rows: [_IM_NONE] + _numeric_cols(rows, 3), "default": _IM_NONE},
                {"name": "conc", "label": "Denominator concentration column, same element (optional)", "choices": lambda rows: [_IM_NONE] + _numeric_cols(rows, 3), "default": _IM_NONE},
                {"name": "em", "label": "End-member rows", "choices": ["first 3 rows", "last 3 rows"], "default": "first 3 rows"}], "run": _im_ternary},
    {"id": "im_rayleigh", "plugin_file": _IM_FILE, "plugin": IMPLUGIN, "field": IMFIELD,
     "name": "Rayleigh fractionation", "about": "Isotope composition of a residue and of the product as a fraction of the reservoir is removed.",
     "applies": lambda rows: _im_applies(rows, 1, "Needs a column of the fraction remaining (0 to 1)."),
     "params": [{"name": "fraction", "label": "Fraction remaining column (0 to 1)", "choices": lambda rows: _numeric_cols(rows, 1), "default": lambda rows, ch: ch[0] if ch else ""},
                {"name": "delta0", "label": "Starting delta (per mil)", "choices": ["-30", "-20", "-10", "-5", "-2", "0", "2", "5", "10", "20", "30"], "default": "0"},
                {"name": "alpha", "label": "Fractionation factor alpha", "choices": ["0.95", "0.97", "0.98", "0.99", "0.995", "0.999", "1.001", "1.005", "1.01", "1.02", "1.03", "1.05"], "default": "0.99"}], "run": _im_rayleigh},
]

# ---- Uncertainty Propagation Pro: GUM propagation, Type A and Type B, Welch-Satterthwaite, Monte Carlo, isotope mixing
# Sources actually read (bipm.org): JCGM 100:2008 GUM (Eqs 3, 5, 7, 9b, 10, 16, G.2b, G.3, Table G.2, examples H.1 and H.2) and
# JCGM 101:2008 (6.4.6.3 arc sine variance, 6.4.6.4 sampling, 7.6, 7.7.2, example 9.2). The functions are in the plugin file.
# Checked: GUM H.1 (u_c 32 nm, veff 16.7, U99 93 nm) and H.2 (u_c(Z) 0.236 ohm with r(V,I) = -0.36), the JCGM 101 additive
# example (Gaussian +-3.92, rectangular +-3.88), the divisors sqrt3, sqrt6, sqrt2, and t factors against Table G.2.
# Not offered: second-order terms, adaptive Monte Carlo, shortest coverage interval, correlated non-normal inputs, models
# beyond the fixed menu, anything about the isotope mixing model itself (the end-member and TDF values are the user's).
import numpy as np_
_UN_FILE = "uncertainty_propagation"
_UN_PLUG = {"plugin_file": _UN_FILE, "plugin": "Uncertainty Propagation Pro", "field": "General"}
_UN_NONE = "(none)"
_UN_P = ["95", "95.45", "99", "99.73", "90", "68.27"]
_UN_MODELS = ["Sum: y = c1 x1 + c2 x2 + ... (c from a column, otherwise 1)", "Product: y = x1 x2 x3 ...", "Ratio: y = x1 / x2 (first row over second row)", "Power: y = x1 ^ n (first row only)"]
_UN_DISTS = ["normal", "rectangular", "triangular", "u-shaped"]
_UN_R = ["0", "0.1", "0.2", "0.3", "0.4", "0.5", "0.6", "0.7", "0.8", "0.9", "-0.1", "-0.2", "-0.3", "-0.4", "-0.5", "-0.6", "-0.7", "-0.8", "-0.9"]


def _un_pick(ch, *keys, pos=0):
    for k in keys:
        for c in ch:
            if k in str(c).lower().replace(" ", "").replace("_", ""):
                return c
    return ch[pos] if len(ch) > pos else ""


def _un_applies(n):
    return lambda rows: (True, "") if len(_numeric_cols(rows, 1)) >= n and _plugin(_UN_FILE) is not None else (False, "Needs %d column(s) of numbers." % n)


def _un_cols(rows, p, names, optional=()):
    cols = _numeric_cols(rows, 1)
    pick = [p.get(n) for n in names]
    if any(c not in cols for c in pick) or len(set(pick)) != len(pick):
        raise ToolError("Choose a different number column for each of: " + ", ".join(names) + ".")
    return pick


def _un_p(p):
    return float(p.get("coverage", "95")) / 100.0


def _un_model(p):
    m = str(p.get("model", "Sum")).split(":")[0].lower()
    if m not in ("sum", "product", "ratio", "power"):
        raise ToolError("Choose one of the listed models.")
    return m


def _un_inputs(rows, p, with_dof=False):
    ec, uc_ = _un_cols(rows, p, ["estimate", "uncertainty"])
    dc = p.get("dof") if with_dof else _UN_NONE
    if dc != _UN_NONE and dc not in _numeric_cols(rows, 1):
        raise ToolError("Choose a column of degrees of freedom or (none).")
    cc = p.get("coef", _UN_NONE)
    if cc != _UN_NONE and cc not in _numeric_cols(rows, 1):
        raise ToolError("Choose a column of coefficients or (none).")
    x, u, dof, coef, bad = [], [], [], [], 0
    for r in rows[:MAX_ROWS]:
        a, b = _num(r.get(ec)), _num(r.get(uc_))
        if a is None or b is None:
            bad += 1
            continue
        if b < 0:
            raise ToolError("A standard uncertainty is negative.")
        v = float("inf")
        if dc != _UN_NONE:
            w = _num(r.get(dc))
            if w is not None:
                if w < 1:
                    raise ToolError("Degrees of freedom must be 1 or more (leave the cell empty for infinite).")
                v = w
        k = 1.0
        if cc != _UN_NONE:
            k = _num(r.get(cc))
            if k is None:
                raise ToolError("Every input needs a coefficient in the chosen column.")
        x.append(a); u.append(b); dof.append(v); coef.append(k)
    if len(x) < 1 or len(x) > 50:
        raise ToolError("Needs between 1 and 50 input quantities (rows with an estimate and a standard uncertainty).")
    return x, u, dof, coef, bad


def _un_corr(n, p):
    r = float(p.get("correlation", "0"))
    if r == 0 or n < 2:
        return None, 0.0
    R = np_.full((n, n), r); np_.fill_diagonal(R, 1.0)
    if np_.linalg.eigvalsh(R).min() < -1e-12:
        raise ToolError("A common correlation of %s between %d inputs is not possible (the correlation matrix must be valid)." % (p.get("correlation"), n))
    return R, r



def _un_model_args(p, x, coef):
    m = _un_model(p)
    n = float(p.get("power", "2"))
    if m == "ratio" and len(x) != 2:
        raise ToolError("The ratio model needs exactly two input rows.")
    if m == "power":
        if len(x) != 1:
            raise ToolError("The power model needs exactly one input row.")
        if x[0] < 0 and n != int(n):
            raise ToolError("A negative value cannot be raised to a fractional power.")
        if x[0] == 0 and n < 1:
            raise ToolError("Zero cannot be raised to that power.")
    if m == "ratio" and x[1] == 0:
        raise ToolError("The denominator is zero.")
    return m, n, (coef if m == "sum" else None)


def _un_fv(v, nd=4):
    return "infinite" if v == float("inf") else _sg(v, nd)


def _un_typea(rows, p):
    U = _plugin(_UN_FILE)
    col = p.get("column")
    if col not in _numeric_cols(rows, 2):
        raise ToolError("Choose a column of at least 2 numbers.")
    v = [_num(r.get(col)) for r in rows[:MAX_ROWS]]
    v = [a for a in v if a is not None]
    if len(v) < 2:
        raise ToolError("Needs at least 2 numbers.")
    a = U.type_a(v)
    pc = _un_p(p)
    k = U.coverage_factor(pc, a["dof"])
    out = [["Observations n", str(a["n"])], ["Mean", _sg(a["mean"], 6)], ["Experimental standard deviation s", _sg(a["s"], 5)],
           ["Standard uncertainty of the mean s / sqrt(n)", _sg(a["u"], 5)], ["Degrees of freedom n - 1", str(a["dof"])],
           ["Coverage factor k (t, %s %%)" % p.get("coverage", "95"), _sg(k, 4)], ["Expanded uncertainty U = k u", _sg(k * a["u"], 5)],
           ["Interval", "%s to %s" % (_sg(a["mean"] - k * a["u"], 6), _sg(a["mean"] + k * a["u"], 6))]]
    note = ("GUM 4.2: the mean of n independent observations is the estimate, s is the experimental standard deviation (divisor n - 1) and s / sqrt(n) the standard uncertainty of the mean, with n - 1 degrees of freedom. "
            "The coverage factor is the Student t value for those degrees of freedom (agrees with GUM Table G.2); the interval is only approximate if the observations are not roughly normal. Checked against a hand calculation and the table.")
    return {"title": "Type A standard uncertainty", "blocks": [{"type": "note", "text": note}, _cap(["Quantity", "Value"], out)]}


def _un_typeb(rows, p):
    U = _plugin(_UN_FILE)
    (col,) = _un_cols(rows, {"a": p.get("column")}, ["a"])
    kind = p.get("distribution")
    if kind not in U.TYPE_B_DIVISORS:
        raise ToolError("Choose one of the listed distributions.")
    labels = _sample_labels(rows)
    out = []
    for lab, r in zip(labels, rows[:MAX_ROWS]):
        a = _num(r.get(col))
        if a is not None:
            out.append([lab, _sg(a, 6), _sg(U.type_b(a, kind), 6)])
    if not out:
        raise ToolError("No numbers in that column.")
    names = {"rectangular": "rectangular, divisor sqrt(3) (GUM Eq. 7)", "triangular": "triangular, divisor sqrt(6) (GUM Eq. 9b)",
             "u-shaped": "U-shaped (arc sine), divisor sqrt(2) (JCGM 101 6.4.6.3: variance (b - a)^2 / 8)", "normal": "normal, the half-width is the 99.73 % limit, divisor 3 (GUM 4.3.9 Note 1)"}
    note = ("Half-width a (the value is the distance from the middle to either limit, not the full width) to standard uncertainty u, assuming a %s. Checked: the divisors by simulation of each distribution, and GUM H.1.3.5 (1e-6 per C gives 0.58e-6)." % names[kind])
    return {"title": "Type B standard uncertainty", "blocks": [{"type": "note", "text": note}, _cap(["Row", "Half-width a", "Standard uncertainty u"], out)]}


def _un_budget(rows, p):
    U = _plugin(_UN_FILE)
    x, u, dof, coef, bad = _un_inputs(rows, p, with_dof=True)
    m, n, cf = _un_model_args(p, x, coef)
    R, r = _un_corr(len(x), p)
    y, c = U.sensitivities(m, x, n, cf)
    uc = U.gum_combine(c, u, R)
    pc = _un_p(p)
    finite = any(v != float("inf") for v in dof)
    labels = _sample_labels(rows)
    tot = sum((ci * ui) ** 2 for ci, ui in zip(c, u))
    tab = []
    for i in range(len(x)):
        row = [str(i + 1), _sg(x[i], 6), _sg(u[i], 5), _sg(c[i], 5), _sg(abs(c[i]) * u[i], 5)]
        if R is None:
            row.append(_sg(100.0 * (c[i] * u[i]) ** 2 / tot, 3) if tot > 0 else "")
        row.append(_un_fv(dof[i], 4))
        tab.append(row)
    cols = ["Input", "Estimate", "u(x)", "Sensitivity c", "|c| u(x)"] + (["Share of u_c^2, %"] if R is None else []) + ["Degrees of freedom"]
    res = [["Output estimate y", _sg(y, 7)], ["Combined standard uncertainty u_c(y)", _sg(uc, 5)], ["Relative u_c / |y|", _sg(uc / abs(y), 4) if y else ""]]
    if R is not None and finite:
        res.append(["Effective degrees of freedom", "not given (Welch-Satterthwaite is for independent inputs)"])
    else:
        veff = U.welch_satterthwaite(c, u, dof) if uc > 0 else float("inf")
        k = U.coverage_factor(pc, veff)
        res += [["Effective degrees of freedom (Welch-Satterthwaite)", _un_fv(veff, 4)], ["Coverage factor k (%s %%)" % p.get("coverage", "95"), _sg(k, 4)],
                ["Expanded uncertainty U = k u_c", _sg(k * uc, 5)], ["Interval y +- U", "%s to %s" % (_sg(y - k * uc, 7), _sg(y + k * uc, 7))]]
    note = ("First-order law of propagation (GUM Eq. 10, Eq. 16 with a common correlation r = %s between all inputs); sensitivity coefficients are the exact partial derivatives of the chosen model at the estimates. "
            "Effective degrees of freedom by GUM Eq. G.2b, truncated to the next lower integer before the t factor is taken (G.4.1 Note 1); an empty degrees-of-freedom cell means infinite. "
            "Not included: second-order terms, so a strongly nonlinear model needs the Monte Carlo tool. Checked on GUM H.1 (u_c 32 nm, veff 16.7, U99 = 93 nm) and H.2 (u_c(Z) = 0.236 ohm with r(V, I) = -0.36)." % _sg(r, 3))
    blocks = [{"type": "note", "text": note}]
    if bad:
        blocks.append({"type": "note", "text": "%d row(s) without both numbers were left out." % bad})
    return {"title": "Uncertainty budget", "blocks": blocks + [_cap(["Quantity", "Value"], res), _cap(cols, tab)]}


def _un_mc(rows, p):
    U = _plugin(_UN_FILE)
    x, u, dof, coef, bad = _un_inputs(rows, p)
    m, n, cf = _un_model_args(p, x, coef)
    R, r = _un_corr(len(x), p)
    kind = p.get("distribution")
    if kind not in _UN_DISTS:
        raise ToolError("Choose one of the listed distributions.")
    if R is not None and kind != "normal":
        raise ToolError("A correlation is only offered for normal inputs.")
    M = int(p.get("trials", "100000"))
    if M * len(x) > 2 * 10 ** 7:
        raise ToolError("That many trials for that many inputs is too large for the phone; choose fewer trials.")
    pc = _un_p(p)
    rng = np_.random.default_rng(12345)
    X = U.mc_inputs(x, u, kind, M, rng, R)
    y = U.mc_model(m, X, n, cf)
    ok = np_.isfinite(y)
    if ok.sum() < 0.99 * M:
        raise ToolError("The model gave non-finite values in more than 1 % of the trials (a denominator reaching zero?).")
    mean, sd, lo, hi = U.mc_summary(y[ok], pc)
    y0, c = U.sensitivities(m, x, n, cf)
    uc = U.gum_combine(c, u, R)
    k = U.coverage_factor(pc, float("inf"))
    out = [["Estimate", _sg(y0, 7), _sg(mean, 7)], ["Standard uncertainty", _sg(uc, 5), _sg(sd, 5)],
           ["%s %% interval, lower" % p.get("coverage", "95"), _sg(y0 - k * uc, 7), _sg(lo, 7)], ["%s %% interval, upper" % p.get("coverage", "95"), _sg(y0 + k * uc, 7), _sg(hi, 7)]]
    note = ("Monte Carlo propagation of distributions (JCGM 101): %d trials, %s inputs each with the given estimate and a standard deviation equal to the standard uncertainty (rectangular, triangular and U-shaped are scaled to that standard deviation), fixed random seed 12345. "
            "Estimate and standard uncertainty are the mean and the standard deviation (divisor M - 1) of the model values (7.6); the interval is the probabilistically symmetric coverage interval (7.7.2). "
            "The GUM column uses the normal coverage factor for the same probability, so it is not valid where the output is clearly not normal; the Monte Carlo mean differs from the model at the estimates for a nonlinear model. "
            "Checked against the JCGM 101 additive example (Gaussian +-3.92, rectangular +-3.88). Not offered: the adaptive procedure and the shortest interval. Repeating with more trials shows the numerical noise." % (M, kind))
    blocks = [{"type": "note", "text": note}]
    if bad:
        blocks.append({"type": "note", "text": "%d row(s) without both numbers were left out." % bad})
    return {"title": "Monte Carlo propagation", "blocks": blocks + [_cap(["Quantity", "GUM first order", "Monte Carlo"], out)]}


def _un_mixing(rows, p):
    U = _plugin(_UN_FILE)
    names = ["x", "y", "x_err", "y_err", "em1_x", "em1_y", "em2_x", "em2_y"]
    cx, cy, ex, ey, a1, b1, a2, b2 = _un_cols(rows, p, names)
    tdf = {"Δ13C_mean": float(p["tdf_x"]), "Δ13C_sd": float(p["tdf_x_sd"]), "Δ15N_mean": float(p["tdf_y"]), "Δ15N_sd": float(p["tdf_y_sd"])}
    M = int(p.get("trials", "10000"))
    pc = _un_p(p)
    r = float(p.get("correlation", "0"))
    rng = np_.random.default_rng(12345)
    labels = _sample_labels(rows)
    S = []
    for lab, row in zip(labels, rows[:200]):
        v = [_num(row.get(c)) for c in (cx, cy, ex, ey, a1, b1, a2, b2)]
        if None in v or v[2] <= 0 or v[3] <= 0:
            continue
        S.append((lab, dict(x=v[0], y=v[1], x_err=v[2], y_err=v[3], em1_13C=v[4], em1_15N=v[5], em2_13C=v[6], em2_15N=v[7])))
    if not S:
        raise ToolError("No row has all eight numbers with positive measurement errors.")
    mc = U.propagate_group([s for _, s in S], U.mix_binary, tdf, True, r, M, rng)
    out = []
    for (lab, s), pr in zip(S, mc["prop"]):
        f0 = U.mix_binary(s["x"], s["y"], s["em1_13C"], s["em1_15N"], s["em2_13C"], s["em2_15N"], tdf["Δ13C_mean"], tdf["Δ15N_mean"])
        mean, sd, lo, hi = U.mc_summary(pr[np_.isfinite(pr)], pc)
        out.append([lab, _sg(f0, 4), _sg(mean, 4), _sg(sd, 3), _sg(lo, 4), _sg(hi, 4)])
    g = mc["gprop"]
    gm, gs, glo, ghi = U.mc_summary(g, pc)
    grp = [["Mean proportion of end-member 2 over the samples", _sg(gm, 4)], ["Standard uncertainty of that mean", _sg(gs, 3)], ["%s %% interval" % p.get("coverage", "95"), "%s to %s" % (_sg(glo, 4), _sg(ghi, 4))]]
    note = ("Binary mixing on two isotopes: for each isotope f = (consumer - TDF - end-member 1) / (end-member 2 - end-member 1), and the proportion is the mean of the two (the plugin's definition; values outside 0 to 1 are kept, not dropped). "
            "Monte Carlo (%d trials, fixed seed): each sample's two measurements are drawn as normal with the given errors (error correlation %s); the TDF is drawn ONCE per trial and shared by all samples, as it is one uncertain quantity, so the group mean is not made artificially certain. "
            "End-members are taken as exact. Checked on an exactly known mixture, on the shared-TDF spread of the group mean (analytic) and on the correlation sign. Whether averaging two isotopes is the right estimator, the end-member values and the TDF are not checked." % (M, _sg(r, 3)))
    return {"title": "Mixing proportion uncertainty", "blocks": [{"type": "note", "text": note}, _cap(["Quantity", "Value"], grp), _cap(["Sample", "f from the values", "Monte Carlo mean", "Standard uncertainty", "Lower", "Upper"], out)]}


_UN_NUM = lambda rows: _numeric_cols(rows, 1)
_UN_OPT = lambda rows: _numeric_cols(rows, 1) + [_UN_NONE]
_UN_COEF = {"name": "coef", "label": "Coefficient column (sum model)", "choices": _UN_OPT, "default": _UN_NONE}
_UN_MODEL = {"name": "model", "label": "Model (rows are the input quantities)", "choices": _UN_MODELS, "default": _UN_MODELS[0]}
_UN_POW = {"name": "power", "label": "Exponent n (power model)", "choices": ["2", "3", "4", "0.5", "-1", "-2"], "default": "2"}
_UN_COV = {"name": "coverage", "label": "Coverage probability (%)", "choices": _UN_P, "default": "95"}
_UN_CORR = {"name": "correlation", "label": "Correlation between every pair of inputs", "choices": _UN_R, "default": "0"}
_UN_EST = {"name": "estimate", "label": "Estimate column", "choices": _UN_NUM, "default": lambda rows, ch: _un_pick(ch, "estimate", "value", "x")}
_UN_UNC = {"name": "uncertainty", "label": "Standard uncertainty column", "choices": _UN_NUM, "default": lambda rows, ch: _un_pick(ch, "uncert", "u", "sd", pos=1)}
TOOLS += [
    dict(_UN_PLUG, id="un_typea", name="Type A uncertainty (repeated readings)", about="Mean, standard deviation, standard uncertainty of the mean and expanded uncertainty from a column of repeated readings (GUM 4.2).",
         applies=_un_applies(1), params=[{"name": "column", "label": "Readings column", "choices": lambda rows: _numeric_cols(rows, 2), "default": lambda rows, ch: ch[0] if ch else ""}, _UN_COV], run=_un_typea),
    dict(_UN_PLUG, id="un_typeb", name="Type B uncertainty from limits", about="Standard uncertainty from half-widths for rectangular, triangular, U-shaped or 99.73 % normal limits (GUM 4.3).",
         applies=_un_applies(1), params=[{"name": "column", "label": "Half-width column", "choices": _UN_NUM, "default": lambda rows, ch: ch[0] if ch else ""},
                                         {"name": "distribution", "label": "Distribution within the limits", "choices": ["rectangular", "triangular", "u-shaped", "normal"], "default": "rectangular"}], run=_un_typeb),
    dict(_UN_PLUG, id="un_budget", name="Uncertainty budget (GUM)", about="Combined and expanded uncertainty with sensitivity coefficients, correlation and Welch-Satterthwaite degrees of freedom for a sum, product, ratio or power of the rows.",
         applies=_un_applies(2), params=[_UN_EST, _UN_UNC, {"name": "dof", "label": "Degrees of freedom column (empty = infinite)", "choices": _UN_OPT, "default": _UN_NONE}, _UN_MODEL, _UN_COEF, _UN_POW, _UN_CORR, _UN_COV], run=_un_budget),
    dict(_UN_PLUG, id="un_mc", name="Monte Carlo propagation (JCGM 101)", about="The same models by Monte Carlo with normal, rectangular, triangular or U-shaped inputs, compared with the first-order result.",
         applies=_un_applies(2), params=[_UN_EST, _UN_UNC, _UN_MODEL, _UN_COEF, _UN_POW, {"name": "distribution", "label": "Distribution of every input", "choices": _UN_DISTS, "default": "normal"}, _UN_CORR,
                                         {"name": "trials", "label": "Trials", "choices": ["10000", "100000", "1000000"], "default": "100000"}, _UN_COV], run=_un_mc),
    dict(_UN_PLUG, id="un_mixing", name="Isotope mixing proportion with uncertainty", about="Two-isotope, two-source mixing proportion for each sample with Monte Carlo uncertainty, including a shared TDF uncertainty.",
         applies=_un_applies(8), params=[
             {"name": "x", "label": "Consumer value, isotope 1 (d13C)", "choices": _UN_NUM, "default": lambda rows, ch: _un_pick(ch, "13c", "x")},
             {"name": "y", "label": "Consumer value, isotope 2 (d15N)", "choices": _UN_NUM, "default": lambda rows, ch: _un_pick(ch, "15n", "y", pos=1)},
             {"name": "x_err", "label": "Measurement error (1 sd), isotope 1", "choices": _UN_NUM, "default": lambda rows, ch: _un_pick(ch, "13cerr", "xerr", "13c_sd", pos=2)},
             {"name": "y_err", "label": "Measurement error (1 sd), isotope 2", "choices": _UN_NUM, "default": lambda rows, ch: _un_pick(ch, "15nerr", "yerr", "15n_sd", pos=3)},
             {"name": "em1_x", "label": "End-member 1, isotope 1", "choices": _UN_NUM, "default": lambda rows, ch: _un_pick(ch, "em1_13", "em1x", pos=4)},
             {"name": "em1_y", "label": "End-member 1, isotope 2", "choices": _UN_NUM, "default": lambda rows, ch: _un_pick(ch, "em1_15", "em1y", pos=5)},
             {"name": "em2_x", "label": "End-member 2, isotope 1", "choices": _UN_NUM, "default": lambda rows, ch: _un_pick(ch, "em2_13", "em2x", pos=6)},
             {"name": "em2_y", "label": "End-member 2, isotope 2", "choices": _UN_NUM, "default": lambda rows, ch: _un_pick(ch, "em2_15", "em2y", pos=7)},
             {"name": "tdf_x", "label": "TDF, isotope 1 (mean)", "choices": ["0", "0.5", "1", "1.5", "2", "2.5", "3", "4", "5", "-0.5", "-1"], "default": "1"},
             {"name": "tdf_x_sd", "label": "TDF, isotope 1 (sd)", "choices": ["0", "0.1", "0.2", "0.3", "0.5", "0.75", "1", "1.5"], "default": "0.5"},
             {"name": "tdf_y", "label": "TDF, isotope 2 (mean)", "choices": ["0", "0.5", "1", "1.5", "2", "2.5", "3", "3.5", "4", "5", "6"], "default": "3"},
             {"name": "tdf_y_sd", "label": "TDF, isotope 2 (sd)", "choices": ["0", "0.1", "0.2", "0.3", "0.5", "0.75", "1", "1.5"], "default": "0.5"},
             {"name": "correlation", "label": "Correlation of the two measurement errors", "choices": _UN_R, "default": "0"},
             {"name": "trials", "label": "Trials", "choices": ["1000", "10000", "100000"], "default": "10000"}, _UN_COV], run=_un_mixing),
]

# ---- Geochronology Suite: York isochron, weighted mean with MSWD, parent/daughter age, U-Pb ages and Pb-Pb age, Ar-Ar age with J
# Calculation functions are imported from plugins/software/geochronology_suite.py (york_fit, weighted_mean, mswd_limits,
# isochron_age, upb_ages, pbpb_age, ar_ar_age, ar_ar_age_sigma), so the phone and the window cannot disagree. Checked in
# agents/geochron/tests.py against exact analytic answers and against the Pearson-York data set (York et al. 2004,
# Am. J. Phys. 72, 367: results as printed in the documentation of the R package bfsl, https://cran.r-project.org/web/packages/bfsl/readme/README.html).
# Constants, each read from a source that was fetched:
#   87Rb  1.3972e-11 /yr     IUPAC-IUGS recommendation, half-life 49.61 +- 0.16 Ga (Villa et al., Geochim. Cosmochim. Acta, 2015; author accepted manuscript at boa.unimib.it)
#   238U  half-life 4.4683 +- 0.0024 Ga and 235U half-life 0.70381 +- 0.00048 Ga (Jaffey et al., Phys. Rev. C 4, 1889, 1971, abstract), lambda = ln 2 / half-life
#   238U/235U = 137.818 +- 0.045 (Hiess et al. 2012, as recommended in Livermore et al., doi 10.1016/j.gca.2018.06.014)
#   40K   total half-life 1.266 +- 0.004 Ga (Stukel et al., Phys. Rev. Lett. 131, 052503 (2023), doi:10.1103/PhysRevLett.131.052503; companion Hariasz et al., Phys. Rev. C 108, 014327 (2023))
# Not offered because no source could be read: the Steiger-Jager (1977) 40K constants, Sm-147, Lu-176, Re-187 constants, the Tera-Wasserburg diagram orientation,
# plateau and isochron-validity criteria for Ar-Ar, common-lead correction, error ellipses for concordia, detrital zircon statistics.
_GC_FILE = "geochronology_suite"
GCPLUGIN = "Geochronology Suite"
GCFIELD = "Geochronology"

_GC_LN2 = 0.6931471805599453
_GC_L87RB = 1.3972e-11
_GC_L238 = _GC_LN2 / 4.4683e9
_GC_L235 = _GC_LN2 / 7.0381e8
_GC_U = 137.818
_GC_L40K = _GC_LN2 / 1.266e9
_GC_ERR_KINDS = ["Absolute, 1 sigma", "Absolute, 2 sigma", "Percent, 1 sigma", "Percent, 2 sigma"]


def _gc_cols(rows):
    return _numeric_cols(rows, 3)


def _gc_opt_cols(rows):
    return ["(none)"] + _numeric_cols(rows, 3)


def _gc_applies(rows, ncols, what):
    if _plugin(_GC_FILE) is None:
        return False, "Geochronology Suite is not part of this copy."
    if len(_numeric_cols(rows, 3)) < ncols:
        return False, what
    return True, ""


def _gc_col(rows, name, p, optional=False):
    """Values of the chosen column as floats (None where blank or not a number)."""
    cols = _numeric_cols(rows, 3)
    pick = p.get(name)
    if optional and pick == "(none)":
        return None
    if pick not in cols:
        raise ToolError("Choose a number column for " + name.replace("_", " ") + ".")
    return [_num(r.get(pick)) for r in rows[:MAX_ROWS]]


def _gc_sigma(err, val, kind):
    """1-sigma absolute error from an error value in the chosen form."""
    if err is None or val is None:
        return None
    k = 2.0 if "2 sigma" in kind else 1.0
    if kind.startswith("Percent"):
        return abs(val) * err / 100.0 / k
    return err / k


def _gc_kind(p):
    kind = p.get("err_kind", _GC_ERR_KINDS[0])
    if kind not in _GC_ERR_KINDS:
        raise ToolError("Choose how the errors are given.")
    return kind


def _gc_isochron(rows, p):
    import numpy as np
    G = _plugin(_GC_FILE)
    kind = _gc_kind(p)
    xv, yv = _gc_col(rows, "x", p), _gc_col(rows, "y", p)
    ex, ey = _gc_col(rows, "x_error", p, True), _gc_col(rows, "y_error", p, True)
    rv = _gc_col(rows, "rho", p, True)
    if ex is None and ey is None:
        raise ToolError("Choose an error column for x, for y, or for both.")
    if len({p.get("x"), p.get("y")}) < 2:
        raise ToolError("Choose different columns for x and y.")
    pts, skipped = [], 0
    for i in range(min(len(rows), len(xv))):
        x, y = xv[i], yv[i]
        sx = _gc_sigma(ex[i], x, kind) if ex is not None else 0.0
        sy = _gc_sigma(ey[i], y, kind) if ey is not None else 0.0
        r = rv[i] if rv is not None else 0.0
        if None in (x, y, sx, sy, r) or (ex is not None and sx <= 0) or (ey is not None and sy <= 0) or abs(r) >= 1:
            skipped += 1
            continue
        pts.append((x, y, sx, sy, r))
    if len(pts) < 3:
        raise ToolError("Needs at least 3 complete rows (x, y and the errors chosen).")
    a = np.array(pts, float)
    span = max(np.ptp(a[:, 0]), np.ptp(a[:, 1]), 1e-300)
    # An error column left at (none) means that variable has no error: a tiny error stands in for zero (York with sx -> 0 is weighted least squares).
    sx = a[:, 2] if ex is not None else np.full(len(a), 1e-9 * span)
    sy = a[:, 3] if ey is not None else np.full(len(a), 1e-9 * span)
    f = G.york_fit(a[:, 0], a[:, 1], sx, sy, a[:, 4] if rv is not None else None)
    if f is None:
        raise ToolError("The regression could not be computed (check that the errors are positive).")
    lo, hi = G.mswd_limits(f["dof"])
    out = [["Points used", str(len(a))], ["Slope", _sg(f["slope"], 8)], ["Slope error (1 sigma)", _sg(f["sigma_slope"], 5)],
           ["Intercept", _sg(f["intercept"], 8)], ["Intercept error (1 sigma)", _sg(f["sigma_intercept"], 5)],
           ["Sum of weighted squared residuals S", _sg(f["S"], 6)], ["MSWD (S / (n - 2))", _sg(f["mswd"], 4)],
           ["MSWD expected for a consistent line (95 %)", _sg(lo, 3) + " to " + _sg(hi, 3)],
           ["Slope error scaled by sqrt(MSWD) (1 sigma)", _sg(f["sigma_slope"] * np.sqrt(max(f["mswd"], 0.0)), 4)]]
    notes = ["York regression of York et al. (2004), which allows an error in both variables and a correlation of the errors: it is the unconstrained straight line that minimises the sum of "
             "(y - a - b x)^2 / (sy^2 + b^2 sx^2 - 2 b r sx sy). Errors are converted to 1 sigma as chosen. The intercept errors and slope errors are not multiplied by sqrt(MSWD) unless shown on the last line. "
             "An MSWD outside the 95 % range means the scatter is not explained by the errors given (the line is then not a proper isochron); the interval is the chi-square one for n - 2 degrees of freedom."]
    if skipped:
        notes.append(f"{skipped} rows were left out (a blank, a value that is not a number, or an error that is not above 0).")
    out_blocks = [{"type": "note", "text": " ".join(notes)}, _cap(["Quantity", "Value"], out)]
    sysname = p.get("system", "Slope only")
    if sysname == "Rb-Sr (x = 87Rb/86Sr, y = 87Sr/86Sr)":
        if f["slope"] <= -1:
            raise ToolError("The slope is not above -1, so no age follows.")
        t = G.isochron_age(f["slope"], _GC_L87RB)
        st = f["sigma_slope"] / ((1.0 + f["slope"]) * _GC_L87RB)
        out_blocks.append(_cap(["Age", "Value"], [["Age (Ma), lambda(87Rb) = 1.3972e-11 per year", _sg(t / 1e6, 6)],
                                                   ["Age error (Ma, 1 sigma, slope error only, decay constant error not included)", _sg(st / 1e6, 3)]]))
    return {"title": "York isochron", "blocks": out_blocks}


def _gc_wmean(rows, p):
    import numpy as np
    G = _plugin(_GC_FILE)
    kind = _gc_kind(p)
    vv, ee = _gc_col(rows, "value", p), _gc_col(rows, "error", p)
    if p.get("value") == p.get("error"):
        raise ToolError("Choose different columns for the value and its error.")
    pairs = [(v, _gc_sigma(e, v, kind)) for v, e in zip(vv, ee)]
    good = [(v, s) for v, s in pairs if v is not None and s is not None and s > 0]
    if len(good) < 2:
        raise ToolError("Needs at least 2 rows with a value and an error above 0.")
    v, s = np.array(good).T
    wm = G.weighted_mean(v, s)
    lo, hi = G.mswd_limits(wm["dof"])
    scaled = wm["sigma"] * np.sqrt(max(wm["mswd"], 1.0))
    out = [["Values used", str(len(v))], ["Weighted mean", _sg(wm["mean"], 8)], ["Error of the mean (1 sigma)", _sg(wm["sigma"], 4)],
           ["Error of the mean (95 %: 1.96 x 1 sigma)", _sg(1.96 * wm["sigma"], 4)], ["MSWD (chi-square / (n - 1))", _sg(wm["mswd"], 4)],
           ["MSWD expected for consistent values (95 %)", _sg(lo, 3) + " to " + _sg(hi, 3)],
           ["Error of the mean widened by sqrt(MSWD) when MSWD > 1 (1 sigma)", _sg(scaled, 4)]]
    note = ("Inverse-variance weighted mean of the values, error 1/sqrt(sum of weights). The MSWD is the sum of ((value - mean)/error)^2 divided by n - 1; the interval is the chi-square one. "
            "An MSWD above the range means the values scatter more than their errors allow, so the one-sigma error of the mean is too small.")
    if len(good) < len(pairs):
        note += f" {len(pairs) - len(good)} rows were left out."
    return {"title": "Weighted mean", "blocks": [{"type": "note", "text": note}, _cap(["Quantity", "Value"], out)]}


_GC_SYS = {"87Sr*/87Rb (lambda 1.3972e-11 per year, IUPAC-IUGS)": _GC_L87RB, "206Pb*/238U (Jaffey 1971)": _GC_L238, "207Pb*/235U (Jaffey 1971)": _GC_L235}


def _gc_age(rows, p):
    import numpy as np
    G = _plugin(_GC_FILE)
    sysn = p.get("system")
    if sysn not in _GC_SYS:
        raise ToolError("Choose the decay system.")
    lam = _GC_SYS[sysn]
    kind = _gc_kind(p)
    rv = _gc_col(rows, "ratio", p)
    ev = _gc_col(rows, "error", p, True)
    tab, skipped = [], 0
    lab = _sample_labels(rows)
    for i, r in enumerate(rv):
        if r is None or r <= -1:
            skipped += 1
            continue
        t = G.isochron_age(r, lam) / 1e6
        s = ""
        if ev is not None and ev[i] is not None:
            sg = _gc_sigma(ev[i], r, kind)
            if sg is not None and sg > 0:
                s = _sg(sg / ((1.0 + r) * lam) / 1e6, 3)
        tab.append([lab[i], _sg(r, 8), _sg(t, 8), s])
    if not tab:
        raise ToolError("No usable ratios (they must be above -1).")
    note = ("Age t = ln(1 + D/P) / lambda, where D/P is the radiogenic daughter per remaining parent. The age error is first order, sigma(D/P) / ((1 + D/P) lambda), "
            "from the error of the ratio only (the decay constant's own error and any common-lead or initial-ratio correction are not included). Constants: 87Rb from the IUPAC-IUGS recommendation (Villa et al. 2015), "
            "U from the Jaffey et al. (1971) half-lives (4.4683 Ga for 238U, 0.70381 Ga for 235U).")
    if skipped:
        note += f" {skipped} rows were left out."
    return {"title": "Parent-daughter age", "blocks": [{"type": "note", "text": note}, _cap(["Sample", "D/P ratio", "Age (Ma)", "Age error, 1 sigma (Ma)"], tab)]}


def _gc_upb(rows, p):
    G = _plugin(_GC_FILE)
    r68, r75 = _gc_col(rows, "r68", p), _gc_col(rows, "r75", p)
    r76 = _gc_col(rows, "r76", p, True)
    if len({p.get("r68"), p.get("r75")}) < 2:
        raise ToolError("Choose different columns for 206Pb/238U and 207Pb/235U.")
    lab = _sample_labels(rows)
    tab, skipped = [], 0
    for i in range(len(r68)):
        a, b = r68[i], r75[i]
        if a is None or b is None or a <= 0 or b <= 0:
            skipped += 1
            continue
        t68, t75 = G.upb_ages(a, b, _GC_L238, _GC_L235)
        row = [lab[i], _sg(t68 / 1e6, 8), _sg(t75 / 1e6, 8), _sg(100.0 * t68 / t75, 6)]
        pb = ""
        if r76 is not None and r76[i] is not None and r76[i] > 0:
            tt = G.pbpb_age(r76[i], _GC_L238, _GC_L235, _GC_U)
            pb = _sg(tt / 1e6, 8) if tt is not None else "no solution"
        row.append(pb)
        tab.append(row)
    if not tab:
        raise ToolError("No usable rows: both ratios must be above 0.")
    note = ("206Pb/238U age = ln(1 + 206Pb*/238U) / lambda238 and 207Pb/235U age = ln(1 + 207Pb*/235U) / lambda235, with lambda = ln 2 / half-life from Jaffey et al. (1971): 4.4683 Ga for 238U and 0.70381 Ga for 235U. "
            "The Pb-Pb age solves 207Pb*/206Pb* = (1/137.818)(exp(lambda235 t) - 1)/(exp(lambda238 t) - 1) (238U/235U = 137.818, Hiess et al. 2012), where the ratios must be radiogenic: no common-lead correction is made. "
            "The 238/206 age as a percentage of the 207/235 age is 100 for a point on the concordia curve; it is not a formal discordance test, which needs the errors and their correlation.")
    if skipped:
        note += f" {skipped} rows were left out."
    return {"title": "U-Pb and Pb-Pb ages", "blocks": [{"type": "note", "text": note},
                                                       _cap(["Sample", "206Pb/238U age (Ma)", "207Pb/235U age (Ma)", "238 age / 235 age, %", "207Pb/206Pb age (Ma)"], tab)]}


def _gc_arar(rows, p):
    import numpy as np
    G = _plugin(_GC_FILE)
    kind = _gc_kind(p)
    R = _gc_col(rows, "ratio", p)
    J = _gc_col(rows, "j", p)
    sR = _gc_col(rows, "ratio_error", p, True)
    sJ = _gc_col(rows, "j_error", p, True)
    if len({p.get("ratio"), p.get("j")}) < 2:
        raise ToolError("Choose different columns for the ratio and J.")
    lab = _sample_labels(rows)
    tab, ages, sig, skipped = [], [], [], 0
    for i in range(len(R)):
        r, j = R[i], J[i]
        if r is None or j is None or r < 0 or j <= 0:
            skipped += 1
            continue
        t = G.ar_ar_age(r, j, _GC_L40K) / 1e6
        s = ""
        if sR is not None and sR[i] is not None:
            a = _gc_sigma(sR[i], r, kind)
            b = _gc_sigma(sJ[i], j, kind) if sJ is not None and sJ[i] is not None else 0.0
            if a is not None and b is not None and a >= 0 and b >= 0:
                sg = G.ar_ar_age_sigma(r, a, j, b, _GC_L40K) / 1e6
                s = _sg(sg, 3)
                if sg > 0:
                    ages.append(t); sig.append(sg)
        tab.append([lab[i], _sg(r, 8), _sg(j, 6), _sg(t, 8), s])
    if not tab:
        raise ToolError("No usable rows: the ratio must be 0 or above and J above 0.")
    note = ("Age t = ln(1 + J R) / lambda, R = 40Ar*/39ArK (radiogenic 40Ar over 39Ar from potassium, already corrected for blank, atmosphere and interferences) and J the irradiation parameter, "
            "with lambda the total 40K decay constant from a half-life of 1.266 Ga (KDK collaboration, Stukel et al., Phys. Rev. Lett. 131, 052503 (2023)). Ages calculated with other conventions (for example the Steiger-Jager 1977 constants, "
            "which are not offered here) will differ, and J must have been determined with the same constant. The age error is first order from the errors of R and J, taken as independent; "
            "it does not include the decay constant, the monitor age or correlated corrections.")
    if skipped:
        note += f" {skipped} rows were left out."
    blocks = [{"type": "note", "text": note}, _cap(["Sample", "40Ar*/39ArK", "J", "Age (Ma)", "Age error, 1 sigma (Ma)"], tab)]
    if len(ages) >= 2:
        wm = G.weighted_mean(ages, sig)
        blocks.append(_cap(["Weighted mean of the ages with errors", "Value"], [["n", str(len(ages))], ["Mean age (Ma)", _sg(wm["mean"], 8)], ["1 sigma (Ma)", _sg(wm["sigma"], 4)], ["MSWD", _sg(wm["mswd"], 4)]]))
    return {"title": "40Ar/39Ar ages", "blocks": blocks}


_GC_XY = lambda rows: _gc_cols(rows)
TOOLS += [
    {"id": "gc_isochron", "plugin_file": _GC_FILE, "plugin": GCPLUGIN, "field": GCFIELD,
     "name": "York isochron", "about": "Best straight line with errors in x and y (York et al. 2004): slope, intercept, errors, MSWD, and the Rb-Sr age.",
     "applies": lambda rows: _gc_applies(rows, 3, "Needs three number columns (at least 3 rows): x, y and an error column for x or y."),
     "params": [{"name": "x", "label": "x column (parent/stable ratio)", "choices": _GC_XY, "default": lambda rows, ch: ch[0] if ch else ""},
                {"name": "y", "label": "y column (daughter/stable ratio)", "choices": _GC_XY, "default": lambda rows, ch: ch[2] if len(ch) > 2 else (ch[1] if len(ch) > 1 else "")},
                {"name": "x_error", "label": "x error column", "choices": _gc_opt_cols, "default": lambda rows, ch: ch[2] if len(ch) > 2 else "(none)"},
                {"name": "y_error", "label": "y error column", "choices": _gc_opt_cols, "default": lambda rows, ch: ch[4] if len(ch) > 4 else "(none)"},
                {"name": "rho", "label": "Error correlation column", "choices": _gc_opt_cols, "default": "(none)"},
                {"name": "err_kind", "label": "Errors are", "choices": _GC_ERR_KINDS, "default": "Absolute, 1 sigma"},
                {"name": "system", "label": "Age from the slope", "choices": ["Slope only", "Rb-Sr (x = 87Rb/86Sr, y = 87Sr/86Sr)"], "default": "Slope only"}], "run": _gc_isochron},
    {"id": "gc_wmean", "plugin_file": _GC_FILE, "plugin": GCPLUGIN, "field": GCFIELD,
     "name": "Weighted mean and MSWD", "about": "Inverse-variance weighted mean of ages or ratios with its error and the MSWD.",
     "applies": lambda rows: _gc_applies(rows, 2, "Needs two number columns (at least 3 rows): values and their errors."),
     "params": [{"name": "value", "label": "Value column", "choices": _GC_XY, "default": lambda rows, ch: ch[0] if ch else ""},
                {"name": "error", "label": "Error column", "choices": _GC_XY, "default": lambda rows, ch: ch[1] if len(ch) > 1 else (ch[0] if ch else "")},
                {"name": "err_kind", "label": "Errors are", "choices": _GC_ERR_KINDS, "default": "Absolute, 1 sigma"}], "run": _gc_wmean},
    {"id": "gc_age", "plugin_file": _GC_FILE, "plugin": GCPLUGIN, "field": GCFIELD,
     "name": "Parent-daughter age", "about": "Age from a radiogenic daughter / parent ratio: t = ln(1 + D/P) / lambda, for 87Rb, 238U and 235U.",
     "applies": lambda rows: _gc_applies(rows, 1, "Needs a number column (at least 3 rows) of radiogenic daughter / parent ratios."),
     "params": [{"name": "system", "label": "Decay system", "choices": list(_GC_SYS), "default": "206Pb*/238U (Jaffey 1971)"},
                {"name": "ratio", "label": "Ratio column (D/P)", "choices": _GC_XY, "default": lambda rows, ch: ch[0] if ch else ""},
                {"name": "error", "label": "Ratio error column", "choices": _gc_opt_cols, "default": "(none)"},
                {"name": "err_kind", "label": "Errors are", "choices": _GC_ERR_KINDS, "default": "Absolute, 1 sigma"}], "run": _gc_age},
    {"id": "gc_upb", "plugin_file": _GC_FILE, "plugin": GCPLUGIN, "field": GCFIELD,
     "name": "U-Pb and Pb-Pb ages", "about": "206Pb/238U and 207Pb/235U ages of each analysis, and the Pb-Pb age from 207Pb*/206Pb*.",
     "applies": lambda rows: _gc_applies(rows, 2, "Needs two number columns (at least 3 rows): 206Pb*/238U and 207Pb*/235U."),
     "params": [{"name": "r68", "label": "206Pb*/238U column", "choices": _GC_XY, "default": lambda rows, ch: ch[0] if ch else ""},
                {"name": "r75", "label": "207Pb*/235U column", "choices": _GC_XY, "default": lambda rows, ch: ch[1] if len(ch) > 1 else (ch[0] if ch else "")},
                {"name": "r76", "label": "207Pb*/206Pb* column (for Pb-Pb age)", "choices": _gc_opt_cols, "default": "(none)"}], "run": _gc_upb},
    {"id": "gc_arar", "plugin_file": _GC_FILE, "plugin": GCPLUGIN, "field": GCFIELD,
     "name": "40Ar/39Ar age from J", "about": "Age = ln(1 + J R) / lambda from 40Ar*/39ArK and J, with a first-order error and the weighted mean.",
     "applies": lambda rows: _gc_applies(rows, 2, "Needs two number columns (at least 3 rows): 40Ar*/39ArK and J."),
     "params": [{"name": "ratio", "label": "40Ar*/39ArK column", "choices": _GC_XY, "default": lambda rows, ch: ch[0] if ch else ""},
                {"name": "j", "label": "J column", "choices": _GC_XY, "default": lambda rows, ch: ch[1] if len(ch) > 1 else (ch[0] if ch else "")},
                {"name": "ratio_error", "label": "Ratio error column", "choices": _gc_opt_cols, "default": "(none)"},
                {"name": "j_error", "label": "J error column", "choices": _gc_opt_cols, "default": "(none)"},
                {"name": "err_kind", "label": "Errors are", "choices": _GC_ERR_KINDS, "default": "Absolute, 1 sigma"}], "run": _gc_arar},
]

_BY_ID = {t["id"]: t for t in TOOLS}
