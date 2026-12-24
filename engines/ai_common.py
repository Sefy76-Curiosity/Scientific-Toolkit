"""Shared pieces of the AI assistant plugins (tk-free): the system prompt, what "include my data" sends, model names."""

SYSTEM_PROMPT = (
    "You are an assistant built into Scientific Toolkit, an open-source desktop toolkit for scientific data analysis "
    "(geochemistry, archaeology and zooarchaeology, spectroscopy, chromatography, geophysics and other fields). "
    "Answer accurately and concisely. If you are not sure, say so. Do not invent references, values or results. "
    "When the user includes data, base the answer on it and say which columns you used."
)


def friendly_model(model_id):
    """'claude-sonnet-5-5' -> 'Sonnet 5.5'; anything unknown is returned as it is."""
    try:
        parts = str(model_id).split("-")
        if parts[0] == "claude" and len(parts) >= 3:
            nums = [p for p in parts[2:] if p.isdigit() and len(p) <= 2]
            return parts[1].title() + (" " + ".".join(nums) if nums else "")
    except Exception:
        pass
    return str(model_id)


def _short(v, n=80):
    s = str(v).strip()
    return s if len(s) <= n else s[:n - 1] + "…"


DATA_LEVELS = [
    ("names", "Column names and row count only"),
    ("summary", "Summary of every column (counts, most common values, number ranges)"),
    ("selected", "Summary + the selected rows (up to 20)"),
    ("rows", "Summary + up to 100 rows (as the table shows them)"),
]
MAX_CELL = 60


def _is_blank(v):
    return v is None or str(v).strip() in ("", "None", "nan", "NaN")


def _as_float(v):
    if isinstance(v, bool):
        return None
    try:
        f = float(str(v).replace(",", ".")) if not isinstance(v, (int, float)) else float(v)
    except (TypeError, ValueError):
        return None
    return f if f == f and f not in (float("inf"), float("-inf")) else None


def column_summary(rows, col, top=8):
    """One line about a column: how many cells are filled, then either the number range or the most common words."""
    vals = [r.get(col) for r in rows]
    filled = [v for v in vals if not _is_blank(v)]
    if not filled:
        return f"{col}: empty"
    nums = [_as_float(v) for v in filled]
    if sum(n is not None for n in nums) >= 0.9 * len(filled):
        n = [x for x in nums if x is not None]
        return (f"{col}: numeric, {len(filled)}/{len(rows)} filled, min {min(n):g}, max {max(n):g}, "
                f"mean {sum(n) / len(n):.4g}")
    cnt = {}
    for v in filled:
        t = _short(v, MAX_CELL)
        cnt[t] = cnt.get(t, 0) + 1
    common = sorted(cnt.items(), key=lambda kv: (-kv[1], kv[0]))[:top]
    more = f", {len(cnt)} different values" if len(cnt) > top else ""
    return (f"{col}: text, {len(filled)}/{len(rows)} filled{more}; most common: "
            + "; ".join(f"{k} ({c})" for k, c in common))


def data_context(app, max_rows=6, max_cols=40, level="selected"):
    """Plain-text description of the loaded data for the model. `level` (see DATA_LEVELS) says how much:
    names only; a summary of every column; the summary plus the selected rows; or the summary plus up to 100 rows.
    Cells are cut at 60 characters. This is exactly what 'What will be sent?' shows - nothing else from the table
    leaves the computer."""
    try:
        rows = app.data_hub.get_all()
    except Exception:
        rows = []
    if not rows:
        return "No data is loaded in the toolkit."
    cols = []
    seen = set()
    for r in rows[:2000]:
        for k in r:
            if k not in seen:
                seen.add(k); cols.append(k)
    cap = 120 if level in ("summary", "selected", "rows") else max_cols
    lines = [f"Loaded data: {len(rows)} rows; {len(cols)} columns: " + ", ".join(map(str, cols[:cap]))
             + (" …" if len(cols) > cap else "")]
    if level in ("summary", "selected", "rows"):
        lines.append("Column summaries (all rows):")
        for c in cols[:cap]:
            lines.append("- " + column_summary(rows, c))
    if level == "rows":
        try:
            seq = list(app.center.filtered_indices) if app.center.filtered_indices is not None else list(range(len(rows)))
        except Exception:
            seq = list(range(len(rows)))
        seq = [i for i in seq if 0 <= i < len(rows)][:100]
        lines.append(f"First {len(seq)} row(s) as the table shows them (empty cells left out):")
        for i in seq:
            items = [f"{k}={_short(v, MAX_CELL)}" for k, v in rows[i].items() if not _is_blank(v)]
            lines.append(f"- row {i + 1}: " + "; ".join(items))
    elif level in ("selected", "names"):
        try:
            sel = sorted(int(i) for i in app.center.selected_rows if 0 <= int(i) < len(rows))[:20 if level == "selected" else max_rows]
        except Exception:
            sel = []
        if level == "selected":
            if sel:
                lines.append(f"Selected rows (showing {len(sel)}):")
                for i in sel:
                    items = [f"{k}={_short(v, MAX_CELL)}" for k, v in rows[i].items() if not _is_blank(v)]
                    lines.append(f"- row {i + 1}: " + "; ".join(items))
            else:
                lines.append("No rows are selected.")
    return "\n".join(lines)


TOOLKIT_DESCRIPTION = (
    "About the software: Scientific Toolkit is a free, open-source desktop application (Python / Tkinter) that gives "
    "students and researchers free tools for scientific data analysis in many fields (geochemistry, archaeology, "
    "zooarchaeology, spectroscopy, chromatography, geophysics, materials science and others).\n"
    "How it works: data are imported from CSV / Excel files (import profiles map common column names) into one table "
    "(a list of rows, one per sample, with a Sample_ID). The centre of the window is that table: sort by clicking a "
    "heading (Shift+click adds a second sort key), search, filter by classification or by the values of a column, "
    "edit cells, undo / redo, and right-click a column heading to add, rename, delete, move, hide, fill, tidy, split, "
    "combine or find-and-replace columns. The right panel holds the field panel for the detected scientific field: "
    "classification schemes (rule sets that assign each sample a class), derived-field calculators, and buttons that "
    "open the field's analysis suites (plugins). The left panel imports data and holds manual entry. Add-ons include "
    "Python / R / Julia consoles, exporters and this AI assistant. Projects (data, column order, view) can be saved "
    "and reopened. Nothing is sent anywhere except when you press Send in the AI tab."
)


def toolkit_context(app):
    """What the toolkit is and which parts are active right now. Contains no table data, no file paths, no keys."""
    lines = [TOOLKIT_DESCRIPTION]
    try:
        right = app.right
        field = getattr(right, "_detected_field", None) or getattr(right, "_current_field_panel", None)
        if field:
            lines.append(f"Active field panel: {field}.")
        schemes = [d for d, sid in getattr(right, "scheme_list", []) if sid != "__ALL__"]
        if schemes:
            lines.append(f"Classification schemes available now ({len(schemes)}): " + "; ".join(map(str, schemes[:60]))
                         + (" …" if len(schemes) > 60 else ""))
        cur = right.scheme_var.get()
        if cur:
            lines.append(f"Selected scheme: {cur}.")
        res = [r for r in (getattr(right, "classification_results", None) or []) if r]
        if res:
            cnt = {}
            for r in res:
                k = r.get("classification") if isinstance(r, dict) else str(r)
                cnt[str(k)] = cnt.get(str(k), 0) + 1
            top = sorted(cnt.items(), key=lambda kv: -kv[1])[:10]
            lines.append(f"Last classification: {len(res)} samples classified; " + "; ".join(f"{k} ({v})" for k, v in top))
    except Exception:
        pass
    try:
        reg = getattr(app, "plugin_registry", None)
        fid = getattr(app.right, "_detected_field", None)
        if reg is not None and fid:
            names = [e.get("info", {}).get("name") for e in reg.get_software_for_field(fid)]
            names = [n for n in names if n]
            if names:
                lines.append("Analysis suites for this field: " + "; ".join(names[:20]))
    except Exception:
        pass
    return "\n".join(lines)


def build_prompt(question, history=None, context=None, toolkit=None):
    """Question plus optional toolkit description, data context and the last few exchanges (the provider calls are one-shot)."""
    parts = []
    if toolkit:
        parts.append("About the user's toolkit:\n" + toolkit)
    if context:
        parts.append("Data from the user's toolkit:\n" + context)
    if history:
        parts.append("Earlier in this conversation:\n" + "\n".join(f"User: {q}\nAssistant: {a}" for q, a in history))
    parts.append(("Current question: " if parts else "") + question)
    return "\n\n".join(parts)


def looks_like_error(text):
    t = (text or "").lstrip()
    return t.startswith(("Error", "❌", "⚠️")) or " Error:" in t[:60] or " error:" in t[:60]
