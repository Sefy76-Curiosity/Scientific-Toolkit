"""
Analysis tools that can run without a window, so the phone page can ask the Toolkit computer to run them.

Only plugins whose calculation is already separate from their window are listed here. A tool is one function:
run(rows, params) -> {"title": str, "blocks": [...]}, where a block is one of
    {"type": "text",  "text": str}
    {"type": "note",  "text": str}
    {"type": "table", "columns": [str], "rows": [[...]]}
    {"type": "svg",   "svg": str}          (a picture; the page shows it as an <img>, so no script in it can run)
There is no Tk in this file, so it can be tested without a display. The phone never sends code or file names:
it sends a tool id and one choice per parameter, and the choice is checked against the list given here.

Excavation Analysis Suite: the same engines/excavation.py functions as its window; the phone shows what needs no
decision of the user's (it does not run the phasing checks, which need the user's phase order and dates).
"""
from html import escape

from engines import excavation as X
from engines import stratigraphy as S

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
    lay = X.matrix_layout(rows)
    nodes = lay["nodes"]
    if not nodes:
        return {"title": "Harris matrix", "blocks": [{"type": "note", "text": "No loci have a recorded order relation, so there is nothing to draw."}]}
    reg = {r["locus"]: r for r in X.register(rows)}
    members = lay.get("members") or {}
    text = lay.get("text") or {}
    phases = sorted({_cell(reg[m].get("phase")) for ms in members.values() for m in ms if m in reg} or {""}, key=X.natkey)
    colour = {ph: PALETTE[i % len(PALETTE)] for i, ph in enumerate(phases)}
    w, h, gx, gy, pad = 64, 28, 14, 34, 16
    n_w = max(int(lay.get("width", 1)), 1)
    mw = n_w * w + (n_w - 1) * gx
    W = max(pad * 2 + mw, 210)                 # wide enough for the key below the drawing
    x0 = (W - mw) / 2                          # the drawing is centred
    note = ["Rectangle = deposit, oval = cut,", "dashed line = cuts. Colour = phase."]
    H = pad * 2 + lay["ranks"] * h + (lay["ranks"] - 1) * gy + 22 * len(phases) + 14 * len(note) + 8
    pos = {k: (x0 + v[1] * (w + gx) + w / 2, pad + (v[0] - 1) * (h + gy) + h / 2) for k, v in nodes.items()}
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W:.0f} {H:.0f}" width="{W:.0f}" height="{H:.0f}" font-family="sans-serif" font-size="10">',
         '<rect width="100%" height="100%" fill="white"/>']
    for a, b, kind in lay["edges"]:
        if a in pos and b in pos:
            dash = ' stroke-dasharray="4,3"' if kind == "cuts" else ""
            o.append(f'<line x1="{pos[a][0]:.1f}" y1="{pos[a][1] + h / 2:.1f}" x2="{pos[b][0]:.1f}" y2="{pos[b][1] - h / 2:.1f}" stroke="#555"{dash}/>')
    for k, (cx, cy) in pos.items():
        ms = members.get(k) or [k]
        first = reg.get(ms[0], {})
        fill = colour.get(_cell(first.get("phase")), "#999999")
        label = str(text.get(k, k))
        shown = label if len(label) <= 11 else label[:10] + "\u2026"
        shape = (f'<ellipse cx="{cx:.1f}" cy="{cy:.1f}" rx="{w / 2}" ry="{h / 2}"' if any(reg.get(m, {}).get("is_cut") for m in ms)
                 else f'<rect x="{cx - w / 2:.1f}" y="{cy - h / 2:.1f}" width="{w}" height="{h}"')
        o.append(f'<g>{shape} fill="{fill}" stroke="#222"/><title>{escape(label)}</title>'
                 f'<text x="{cx:.1f}" y="{cy + 3.5:.1f}" text-anchor="middle" fill="#000">{escape(shown)}</text></g>')
    y0 = H - 22 * len(phases) - 14 * len(note) - 4
    for j, line in enumerate(note):
        o.append(f'<text x="{pad}" y="{y0 + 12 * j:.0f}" fill="#555">{escape(line)}</text>')
    for i, ph in enumerate(phases):
        y = y0 + 14 * len(note) + i * 22 - 8
        o.append(f'<rect x="{pad}" y="{y:.0f}" width="12" height="12" fill="{colour[ph]}" stroke="#222"/><text x="{pad + 18}" y="{y + 10:.0f}">phase {escape(ph or "(none)")}</text>')
    o.append("</svg>")
    blocks = [{"type": "svg", "svg": "\n".join(o)}]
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


def describe(rows):
    """What the phone is shown: every tool, whether it can run on the table now, and the allowed choices."""
    ok, why = _applies(rows[:MAX_ROWS])
    out = []
    for t in TOOLS:
        d = {"id": t["id"], "plugin": t["plugin"], "field": t["field"], "name": t["name"], "about": t["about"], "available": ok, "why": why, "params": []}
        if ok:
            for p in t.get("params", []):
                d["params"].append({"name": p["name"], "label": p["label"], "choices": _choices(p, rows)})
        out.append(d)
    return out


class ToolError(Exception):
    pass


def run(tool_id, rows, params):
    """Run one tool. Raises ToolError with a message fit for the phone."""
    t = _BY_ID.get(tool_id)
    if t is None:
        raise ToolError("No such tool")
    if len(rows) > MAX_ROWS:
        raise ToolError(f"The table has more than {MAX_ROWS} rows; this tool does not run on tables that large from the phone.")
    ok, why = _applies(rows)
    if not ok:
        raise ToolError(why)
    clean = {}
    for p in t.get("params", []):
        allowed = _choices(p, rows)
        v = (params or {}).get(p["name"], allowed[0] if allowed else "")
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
