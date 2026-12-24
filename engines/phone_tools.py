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
    for t in TOOLS:
        if t.get("plugin_file") and _plugin(t["plugin_file"]) is None:
            continue                                  # that plugin is not part of this copy: do not list it
        ok, why = t.get("applies", _applies)(rows[:MAX_ROWS])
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


def _sc_applies(rows):
    sc = _plugin(_SC_FILE)
    if sc is None:
        return False, "The Solution Chemistry Suite is not part of this copy."
    if not rows:
        return False, "The table is empty."
    if not any(_sc_ions(sc, r) for r in rows[:2000]):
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


def _numeric_cols(rows, lo=5):
    out = []
    for c in (rows[0].keys() if rows else []):
        vals = [r.get(c) for r in rows[:MAX_ROWS] if str(r.get(c, "")).strip() != ""]
        good = [v for v in (_num(x) for x in vals) if v is not None]
        if len(good) >= lo and len(good) >= 0.9 * len(vals):
            out.append(c)
    return out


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
    _, a = pm.AllanAnalyzer.allan_deviation(y, taus=t, rate=1.0)
    _, o = pm.AllanAnalyzer.overlapping_allan(y, taus=t, rate=1.0)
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

_BY_ID = {t["id"]: t for t in TOOLS}
