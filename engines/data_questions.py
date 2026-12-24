"""Answers to plain questions about the loaded table, worked out from the rows themselves (no model, no network,
nothing invented): empty columns, duplicate IDs, spelling variants, number outliers, counts, and which
classification schemes the table has the columns for. Tk-free. Every function takes the list of row dicts."""
import re
from collections import Counter, defaultdict

ID_COL = "Sample_ID"


def _blank(v):
    return v is None or str(v).strip() in ("", "None", "nan", "NaN")


def _num(v):
    if isinstance(v, bool) or _blank(v):
        return None
    try:
        f = float(v) if isinstance(v, (int, float)) else float(str(v).strip().replace(",", "."))
    except ValueError:
        return None
    return f if f == f and abs(f) != float("inf") else None


def norm(s):
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


def columns_of(rows, scan=3000):
    cols, seen = [], set()
    for r in rows[:scan]:
        for k in r:
            if k not in seen:
                seen.add(k); cols.append(k)
    return cols


def resolve_column(question, columns):
    """The column the question names (longest name wins), or None. Matches whole words, ignoring case; '_' = space."""
    q = question.lower()
    best = None
    for c in columns:
        names = {str(c).lower(), str(c).lower().replace("_", " ")}
        for n in names:
            if len(n) < 2:
                continue
            if re.search(r"(?<![\w])" + re.escape(n) + r"(?![\w])", q) and (best is None or len(str(c)) > len(str(best))):
                best = c
    return best


def _plural(n, word):
    return f"{n:,} {word}" + ("" if n == 1 else "s")


def empty_columns(rows):
    cols = columns_of(rows)
    n = len(rows)
    info = []
    for c in cols:
        filled = sum(not _blank(r.get(c)) for r in rows)
        info.append((c, filled))
    empty = [c for c, f in info if f == 0]
    sparse = [(c, f) for c, f in info if 0 < f < 0.1 * n]
    lines = []
    if empty:
        lines.append(f"{_plural(len(empty), 'column')} with no values at all: " + ", ".join(map(str, empty)))
    if sparse:
        lines.append("Almost empty (under 10% filled): " + "; ".join(f"{c} ({f} of {n:,})" for c, f in sparse[:25]))
    if not lines:
        lines.append(f"No column is empty or nearly empty ({len(cols)} columns, {n:,} rows).")
    return "\n".join(lines)


def duplicate_ids(rows, col=ID_COL):
    ids = [str(r.get(col)).strip() for r in rows if not _blank(r.get(col))]
    cnt = Counter(ids)
    d = [(k, v) for k, v in cnt.items() if v > 1]
    blanks = sum(_blank(r.get(col)) for r in rows)
    lines = []
    if d:
        d.sort(key=lambda kv: (-kv[1], kv[0]))
        lines.append(f"{_plural(len(d), 'duplicated ' + col)} (rows sharing an ID): "
                     + "; ".join(f"{k} ×{v}" for k, v in d[:15]) + (" …" if len(d) > 15 else ""))
    if blanks:
        lines.append(f"{_plural(blanks, 'row')} without a {col}.")
    if not lines:
        lines.append(f"Every {col} is unique and filled ({len(ids):,} rows).")
    # identical whole rows
    sig = Counter(tuple(sorted((k, str(v)) for k, v in r.items() if k != col)) for r in rows)
    same = sum(v - 1 for v in sig.values() if v > 1)
    if same:
        lines.append(f"{_plural(same, 'row')} repeat another row exactly (apart from the {col}).")
    return "\n".join(lines)


def value_variants(rows, col=None, max_cols=60):
    """Different spellings of the same text in a column: only case / spaces / punctuation differ."""
    cols = [col] if col else columns_of(rows)
    out = []
    for c in cols[:max_cols if not col else 1]:
        vals = [str(r.get(c)) for r in rows if not _blank(r.get(c))]
        if not vals or sum(_num(v) is not None for v in vals) > 0.5 * len(vals):
            continue
        groups = defaultdict(Counter)
        for v in vals:
            groups[norm(v)][v] += 1
        if len(groups) > 400:
            continue
        for k, variants in groups.items():
            if len(variants) > 1 and k:
                out.append((c, variants))
    if not out:
        return ("No spelling variants found" + (f" in {col}" if col else "") +
                " (only differences in capitals, spaces or punctuation are looked for; other typos are not).")
    lines = [f"{_plural(len(out), 'value')} written in more than one way (differences in capitals, spaces or punctuation only):"]
    for c, variants in out[:25]:
        lines.append(f"- {c}: " + " | ".join(f"“{v}” ×{n}" for v, n in variants.most_common()))
    if len(out) > 25:
        lines.append(f"… and {len(out) - 25} more.")
    lines.append("Right-click the column heading > Find & Replace, or Tidy column, fixes these in one step (Ctrl+Z undoes it).")
    return "\n".join(lines)


def numeric_outliers(rows, col=None, k=3.0):
    """Values further than k × IQR outside the quartiles (k=3: 'far out', not just unusual)."""
    cols = [col] if col else columns_of(rows)
    out = []
    for c in cols:
        pairs = [(i, _num(r.get(c))) for i, r in enumerate(rows)]
        pairs = [(i, v) for i, v in pairs if v is not None]
        filled = sum(not _blank(r.get(c)) for r in rows)
        if len(pairs) < 8 or len(pairs) < 0.8 * filled:
            continue
        vs = sorted(v for _, v in pairs)
        q1, q3 = vs[len(vs) // 4], vs[(3 * len(vs)) // 4]
        iqr = q3 - q1
        if iqr == 0:
            continue
        lo, hi = q1 - k * iqr, q3 + k * iqr
        bad = [(i, v) for i, v in pairs if v < lo or v > hi]
        if bad:
            out.append((c, bad, lo, hi))
    if not out:
        return "No number is far outside the rest of its column" + (f" ({col})" if col else "") + "."
    lines = [f"Numbers far outside the rest of their column (more than {k:g}×IQR beyond the quartiles). "
             "They may be real, or typing slips / unit mix-ups:"]
    for c, bad, lo, hi in out[:15]:
        ex = "; ".join(f"{rows[i].get(ID_COL, 'row ' + str(i + 1))} = {v:g}" for i, v in bad[:6])
        lines.append(f"- {c}: {len(bad)} value(s) outside {lo:g} … {hi:g}: {ex}" + (" …" if len(bad) > 6 else ""))
    return "\n".join(lines)


def value_counts(rows, col, top=12):
    vals = [str(r.get(col)).strip() if not _blank(r.get(col)) else "" for r in rows]
    cnt = Counter(vals)
    empty = cnt.pop("", 0)
    lines = [f"{col}: {len(rows) - empty:,} of {len(rows):,} rows filled, {len(cnt)} different value(s)."]
    for v, n in cnt.most_common(top):
        lines.append(f"- {v}: {n:,}")
    if len(cnt) > top:
        lines.append(f"- … {len(cnt) - top} more")
    if empty:
        lines.append(f"- (empty): {empty:,}")
    return "\n".join(lines)


def count_empty(rows, col):
    n = sum(_blank(r.get(col)) for r in rows)
    return f"{n:,} of {len(rows):,} rows have no {col}."


def find_value(rows, text, max_distinct=400):
    """Which column holds a cell equal to a word of `text`? Returns (column, value, count) or None."""
    q = " " + re.sub(r"[^\w\s.+-]", " ", text.lower()) + " "
    best = None
    for c in columns_of(rows):
        cnt = Counter(str(r.get(c)).strip() for r in rows if not _blank(r.get(c)))
        if len(cnt) > max_distinct or sum(_num(v) is not None for v in cnt) > 0.5 * len(cnt):
            continue
        for v, n in cnt.items():
            lv = v.lower()
            if len(lv) >= 2 and f" {lv} " in q and (best is None or len(lv) > len(best[1])):
                best = (c, v, n)
    return best


def scheme_fit(schemes, columns, top=12):
    """Which schemes can run on these columns. `schemes` = {id: {"name", "fields_needed"}}. Column match ignores
    case, spaces and punctuation. Schemes that list no required fields cannot be judged and are reported as such."""
    have = {norm(c) for c in columns}
    ok, part, unknown, none = [], [], [], 0
    for sid, s in schemes.items():
        need = [f for f in (s.get("fields_needed") or []) if str(f).strip()]
        name = s.get("name") or sid
        if not need:
            unknown.append(name); continue
        miss = [f for f in need if norm(f) not in have]
        if not miss:
            ok.append(name)
        elif len(miss) < len(need):
            part.append((name, len(need) - len(miss), len(need), miss))
        else:
            none += 1
    lines = []
    if ok:
        lines.append(f"{_plural(len(ok), 'scheme')} whose required columns are all in your table: " + "; ".join(sorted(ok)[:top])
                     + (" …" if len(ok) > top else ""))
    else:
        lines.append("No scheme has all of its required columns in your table.")
    if part:
        part.sort(key=lambda p: (-(p[1] / p[2]), p[0]))
        lines.append("Partly covered (a scheme classifies a row only when the columns its rules test are filled):")
        for name, h, t, miss in part[:top]:
            lines.append(f"- {name}: {h} of {t} columns; missing {', '.join(map(str, miss[:6]))}" + (" …" if len(miss) > 6 else ""))
    if none:
        lines.append(f"{none} scheme(s) share none of their required columns with your table, so they will classify 0 rows.")
    if unknown:
        lines.append(f"{len(unknown)} scheme(s) do not declare required columns, so I cannot tell for them.")
    lines.append("Column names are matched ignoring capitals, spaces and punctuation; the engine may know more aliases than this check.")
    return "\n".join(lines)
