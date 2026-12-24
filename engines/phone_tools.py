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
