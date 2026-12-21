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


def data_context(app, max_rows=6, max_cols=40):
    """Plain-text description of the loaded data for the model: row count, column names and, when rows are
    selected, the non-empty values of up to `max_rows` of them. This is exactly what is sent when the user ticks
    'Include my data' - nothing else from the table leaves the computer."""
    try:
        rows = app.data_hub.get_all()
    except Exception:
        rows = []
    if not rows:
        return "No data is loaded in the toolkit."
    cols = []
    for r in rows[:200]:
        for k in r:
            if k not in cols:
                cols.append(k)
    lines = [f"Loaded data: {len(rows)} rows; {len(cols)} columns: " + ", ".join(map(str, cols[:max_cols]))
             + (" …" if len(cols) > max_cols else "")]
    try:
        sel = sorted(int(i) for i in app.center.selected_rows if 0 <= int(i) < len(rows))[:max_rows]
    except Exception:
        sel = []
    if sel:
        lines.append(f"Selected rows (showing {len(sel)}):")
        for i in sel:
            items = [f"{k}={_short(v)}" for k, v in rows[i].items() if str(v).strip() not in ("", "None", "nan")]
            lines.append(f"- row {i + 1}: " + "; ".join(items[:max_cols]))
    else:
        lines.append("No rows are selected.")
    return "\n".join(lines)


def build_prompt(question, history=None, context=None):
    """Question plus optional data context and the last few exchanges (the provider calls are one-shot)."""
    parts = []
    if context:
        parts.append("Data from the user's toolkit:\n" + context)
    if history:
        parts.append("Earlier in this conversation:\n" + "\n".join(f"User: {q}\nAssistant: {a}" for q, a in history))
    parts.append(("Current question: " if parts else "") + question)
    return "\n\n".join(parts)


def looks_like_error(text):
    t = (text or "").lstrip()
    return t.startswith(("Error", "❌", "⚠️")) or " Error:" in t[:60] or " error:" in t[:60]
