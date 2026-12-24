"""column_ops.py - spreadsheet-style operations on the data hub's table. No Tk, so they can be tested without a window.

Every operation that changes cells follows the same two steps: *plan* (what would change, as a list of
`(row index, column, old, new)`), then *apply* (one undo step, project marked unsaved, table redrawn). The dialogs
show the plan as a preview and apply it only when the user says so; nothing here changes data silently.

View helpers (`filter_rows`, `multi_sort`) only reorder / subset a list of row indexes; they never touch the data.
"""
import re
from collections import Counter

ID_COL = "Sample_ID"
EMPTY_LABEL = "(empty)"


def is_empty(v):
    return v is None or str(v).strip() == "" or (isinstance(v, float) and v != v)


def cell_text(v):
    """Text of a cell as the user sees it ('' for empty / missing)."""
    if is_empty(v):
        return ""
    if isinstance(v, float) and v == int(v) and abs(v) < 1e15:
        return str(int(v))
    return str(v)


# --------------------------------------------------------------------------- plan / apply
def apply_plan(hub, plan, label):
    """Write a plan [(idx, col, old, new)] as ONE undo step. Returns the number of cells changed."""
    if not plan:
        return 0
    by_row = {}
    for idx, col, _old, new in plan:
        by_row.setdefault(idx, {})[col] = new
    with hub.operation(label):
        hub._do_cells(sorted(by_row.items()))
        hub.mark_unsaved()
        hub._notify('samples_updated')
    return len(plan)


def summarize(plan, hub, max_examples=8):
    rows = {p[0] for p in plan}
    ex = []
    for idx, col, old, new in plan[:max_examples]:
        sid = hub.samples[idx].get(ID_COL, idx + 1)
        ex.append((sid, col, cell_text(old), cell_text(new)))
    return {"cells": len(plan), "rows": len(rows), "examples": ex}


# --------------------------------------------------------------------------- find & replace
def plan_replace(hub, find, repl, columns=None, match_case=False, whole_cell=False):
    """Cells whose text contains `find` (or equals it, if whole_cell). `columns=None` = every column except Sample_ID."""
    if find == "":
        return []
    cols = [c for c in (columns if columns is not None else sorted(hub.columns, key=str)) if c != ID_COL]
    flags = 0 if match_case else re.IGNORECASE
    pat = re.compile(re.escape(find), flags)
    plan = []
    for idx, row in enumerate(hub.samples):
        for c in cols:
            if c not in row:
                continue
            v = row[c]
            if v is None:
                continue
            s = str(v)
            if whole_cell:
                same = (s == find) if match_case else (s.lower() == find.lower())
                if not same and s.strip() == find.strip() and s != "":
                    same = (s.strip() == find.strip()) if match_case else (s.strip().lower() == find.strip().lower())
                new = repl if same else s
            else:
                new = pat.sub(lambda m: repl, s)
            if new != s:
                plan.append((idx, c, v, new))
    return plan


# --------------------------------------------------------------------------- tidy
CASES = ("none", "lower", "upper", "title", "sentence")


def _apply_case(s, mode):
    if mode == "lower":
        return s.lower()
    if mode == "upper":
        return s.upper()
    if mode == "title":
        return s.title()
    if mode == "sentence":
        return s[:1].upper() + s[1:].lower()
    return s


def plan_tidy(hub, col, trim=True, collapse=True, case="none", empties=()):
    """Spaces at the ends / doubled spaces removed, capitals changed, listed words (whole cell) made empty."""
    empt = {e.strip().lower() for e in empties if e.strip()}
    plan = []
    for idx, row in enumerate(hub.samples):
        if col not in row or row[col] is None or not isinstance(row[col], str):
            continue
        s = row[col]
        new = s
        if trim:
            new = new.strip()
        if collapse:
            new = re.sub(r"[ \t\u00a0]{2,}", " ", new)
        if new.strip().lower() in empt:
            new = ""
        elif case != "none":
            new = _apply_case(new, case)
        if new != s:
            plan.append((idx, col, s, new))
    return plan


# --------------------------------------------------------------------------- fill
def plan_fill(hub, col, value, rows=None, only_empty=False):
    """Put `value` in `col` for `rows` (None = every row); with only_empty, skip cells that already hold something."""
    plan = []
    it = range(len(hub.samples)) if rows is None else rows
    for idx in it:
        if not (0 <= idx < len(hub.samples)):
            continue
        old = hub.samples[idx].get(col)
        if only_empty and not is_empty(old):
            continue
        if cell_text(old) == value and col in hub.samples[idx]:
            continue
        plan.append((idx, col, old, value))
    return plan


def plan_fill_down(hub, col, order):
    """Each empty cell takes the last non-empty value above it, going through `order` (row indexes, as shown)."""
    plan, last = [], None
    for idx in order:
        if not (0 <= idx < len(hub.samples)):
            continue
        old = hub.samples[idx].get(col)
        if is_empty(old):
            if last is not None:
                plan.append((idx, col, old, last))
        else:
            last = old
    return plan


def plan_fill_from_first(hub, col, order_selected):
    """The first selected row (in shown order) is copied onto the others."""
    if len(order_selected) < 2:
        return []
    src = hub.samples[order_selected[0]].get(col)
    val = "" if src is None else src
    return [(i, col, hub.samples[i].get(col), val) for i in order_selected[1:]
            if cell_text(hub.samples[i].get(col)) != cell_text(val)]


# --------------------------------------------------------------------------- split / combine
def split_preview(hub, col, sep, names, max_examples=5):
    out = []
    for row in hub.samples:
        if col in row and not is_empty(row[col]):
            out.append((cell_text(row[col]), _split_one(row[col], sep, len(names))))
            if len(out) >= max_examples:
                break
    return out


def _split_one(v, sep, n):
    parts = [p.strip() for p in str(v).split(sep, n - 1)] if sep else [str(v).strip()]
    return (parts + [""] * n)[:n]


def split_column(hub, col, sep, names, delete_original=False, order=None):
    """New columns `names` from one column split at `sep` (the last name takes whatever is left).
    Returns (ok, message). Refuses names that already exist: nothing is overwritten."""
    names = [n.strip() for n in names if n.strip()]
    if not names or sep == "":
        return False, "Give a separator and at least one new column name."
    exist = {c.lower() for c in hub.columns}
    clash = [n for n in names if n.lower() in exist]
    if clash or len({n.lower() for n in names}) != len(names):
        return False, "These names are already used: " + ", ".join(clash or names)
    pairs = []
    for idx, row in enumerate(hub.samples):
        v = row.get(col)
        parts = _split_one(v, sep, len(names)) if not is_empty(v) else [""] * len(names)
        pairs.append((idx, dict(zip(names, parts))))
    with hub.operation(f"Split column {col}"):
        hub._do_cells(pairs)
        if delete_original:
            hub.delete_column(col, order=order)
        if order is not None and not delete_original:
            base = list(order)
            at = base.index(col) + 1 if col in base else len(base)
            hub.set_column_order(base[:at] + names + base[at:], "Place new columns")
        elif order is not None:
            at = [c for c in order if c != col]
            pos = order.index(col) if col in order else len(at)
            hub.set_column_order(at[:pos] + names + at[pos:], "Place new columns")
        hub.mark_unsaved()
        hub._notify('samples_updated')
    return True, f"Split into {len(names)} column(s)."


def combine_columns(hub, cols, sep, new_name, delete_sources=False, order=None):
    """One new column: the non-empty values of `cols` joined by `sep`. Refuses an existing name."""
    new_name = new_name.strip()
    if len(cols) < 2 or not new_name:
        return False, "Pick at least two columns and give the new column a name."
    if new_name.lower() in {c.lower() for c in hub.columns}:
        return False, f"\u201c{new_name}\u201d is already a column."
    pairs = []
    for idx, row in enumerate(hub.samples):
        parts = [cell_text(row.get(c)) for c in cols]
        pairs.append((idx, {new_name: sep.join(p for p in parts if p != "")}))
    with hub.operation(f"Combine columns into {new_name}"):
        hub._do_cells(pairs)
        if delete_sources:
            for c in cols:
                hub.delete_column(c)
        if order is not None:
            base = [c for c in order if not (delete_sources and c in cols)]
            last = max((order.index(c) for c in cols if c in order), default=len(order) - 1)
            keep_before = [c for c in order[:last + 1] if not (delete_sources and c in cols)]
            rest = [c for c in order[last + 1:]]
            hub.set_column_order(keep_before + [new_name] + rest, "Place new column")
        hub.mark_unsaved()
        hub._notify('samples_updated')
    return True, f"Added \u201c{new_name}\u201d."


# --------------------------------------------------------------------------- rows
def unique_id(hub, base):
    ids = {r.get(ID_COL) for r in hub.samples}
    base = str(base)
    cand, n = base + "_copy", 1
    while cand in ids:
        n += 1
        cand = f"{base}_copy{n}"
    return cand


def duplicate_rows(hub, indices):
    """Copies of the given rows, added at the end, each with its own new Sample_ID. Returns the new row indexes."""
    rows = []
    for i in indices:
        if 0 <= i < len(hub.samples):
            r = dict(hub.samples[i])
            r[ID_COL] = unique_id(hub, r.get(ID_COL, f"row{i + 1}"))
            rows.append(r)
    # make ids unique among the copies themselves too
    seen = {r.get(ID_COL) for r in hub.samples}
    for r in rows:
        base = r[ID_COL]
        n = 1
        while r[ID_COL] in seen:
            n += 1
            r[ID_COL] = f"{base}{n}"
        seen.add(r[ID_COL])
    if not rows:
        return []
    start = len(hub.samples)
    hub.add_samples(rows)
    return list(range(start, start + len(rows)))


def add_blank_row(hub):
    """An empty row (every column present, Sample_ID new) at the end. Returns its index."""
    ids = {r.get(ID_COL) for r in hub.samples}
    n = len(hub.samples) + 1
    while f"ROW_{n:04d}" in ids:
        n += 1
    row = {c: "" for c in hub.columns}
    row[ID_COL] = f"ROW_{n:04d}"
    start = len(hub.samples)
    hub.add_samples([row])
    return start


# --------------------------------------------------------------------------- values of a column
def distinct_values(hub, col, limit=5000):
    """Counter of the shown text of every cell ('' for empty). Stops growing a new key past `limit` distinct values."""
    c = Counter()
    for row in hub.samples:
        t = cell_text(row.get(col))
        if t in c or len(c) < limit:
            c[t] += 1
    return c


def dropdown_values(hub, col, max_values=60, min_rows=3):
    """Values to offer while editing a text cell: the column's existing non-empty values, most used first -
    only for text-like columns with few distinct values (a numeric or free-text column gets a plain entry)."""
    c = distinct_values(hub, col, limit=max_values * 4)
    c.pop("", None)
    if not c or len(c) > max_values or sum(c.values()) < min_rows or sum(c.values()) / len(c) < 2:
        return []        # a vocabulary is values that are used again; mostly-unique text is free text
    nums = sum(1 for k in c if re.fullmatch(r"[-+]?\d+([.,]\d+)?([eE][-+]?\d+)?", k))
    if nums > len(c) / 2:
        return []
    return [k for k, _ in c.most_common()]


# --------------------------------------------------------------------------- view: column filters, multi-key sort
def filter_rows(samples, seq, filters):
    """Row indexes of `seq` whose text in every filtered column is one of the chosen values ('' = empty cells)."""
    if not filters:
        return list(seq)
    items = [(c, set(v)) for c, v in filters.items() if v is not None]
    out = []
    for i in seq:
        row = samples[i]
        if row is None:
            continue
        for c, allowed in items:
            if cell_text(row.get(c)) not in allowed:
                break
        else:
            out.append(i)
    return out


def _level_key(samples, seq, col, rev):
    """{row: sortable} for one sort level: numbers, then text (case-insensitive), then empties - in both directions."""
    vals = {}
    texts = set()
    for i in seq:
        v = samples[i].get(col) if samples[i] is not None else None
        if is_empty(v):
            vals[i] = (2, 0)
            continue
        if isinstance(v, (int, float)) and v == v:
            vals[i] = (0, float(v))
            continue
        s = str(v)
        try:
            f = float(s)
            if f == f and f not in (float("inf"), float("-inf")):
                vals[i] = (0, f)
                continue
        except ValueError:
            pass
        vals[i] = (1, s.lower())
        texts.add(s.lower())
    rank = {t: r for r, t in enumerate(sorted(texts, reverse=rev))}
    out = {}
    for i, (g, v) in vals.items():
        if g == 0:
            out[i] = (0, -v if rev else v)
        elif g == 1:
            out[i] = (1, rank[v])
        else:
            out[i] = (2, 0)
    return out


def multi_sort(samples, seq, keys):
    """`seq` ordered by several columns: keys = [(col, reverse), ...], first = most important. Ties keep row order."""
    seq = list(seq)
    if not keys:
        return seq
    levels = [_level_key(samples, seq, c, r) for c, r in keys]
    return sorted(seq, key=lambda i: tuple(lv[i] for lv in levels) + (i,))
