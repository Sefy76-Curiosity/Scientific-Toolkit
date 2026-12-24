"""column_tools.py - the spreadsheet-style dialogs of the main table: find & replace, tidy, fill, split / combine,
filter by value, show / hide columns. All of them work through engines/column_ops.py (plan -> preview -> apply, one
undo step) and `panel`, the CenterPanel that owns the table."""
import tkinter as tk
from tkinter import messagebox
import ttkbootstrap as ttk

from engines import column_ops as ops


# --------------------------------------------------------------------------- small helpers
def _window(panel, title, width=None):
    win = tk.Toplevel(panel.frame)
    win.title(title)
    try:
        win.transient(panel.frame.winfo_toplevel())
    except Exception:
        pass
    frm = ttk.Frame(win, padding=12)
    frm.pack(fill=tk.BOTH, expand=True)
    win.bind("<Escape>", lambda e: win.destroy())
    return win, frm


def _place(panel, win):
    win.update_idletasks()
    try:
        top = panel.frame.winfo_toplevel()
        win.geometry(f"+{top.winfo_rootx() + 100}+{top.winfo_rooty() + 100}")
    except Exception:
        pass
    try:
        win.grab_set()
    except Exception:
        pass


def _preview_box(parent, height=7):
    box = tk.Text(parent, height=height, width=64, wrap="none", state="disabled", relief="flat", borderwidth=0)
    return box


def _set_text(box, text):
    box.configure(state="normal")
    box.delete("1.0", tk.END)
    box.insert("1.0", text)
    box.configure(state="disabled")


def _fmt_examples(summary):
    lines = [f"{summary['cells']} cell(s) in {summary['rows']} row(s) would change."]
    for sid, col, old, new in summary["examples"]:
        lines.append(f"  {sid} \u00b7 {col}:  \u201c{old}\u201d \u2192 \u201c{new}\u201d")
    if summary["cells"] > len(summary["examples"]):
        lines.append(f"  \u2026 and {summary['cells'] - len(summary['examples'])} more")
    return "\n".join(lines)


def _view_rows(panel):
    """Row indexes in the order the table shows them (search, filters and sort included)."""
    seq = panel.filtered_indices
    if seq is None:
        return list(range(panel.app.data_len(hub.samples)))
    return list(seq)


def _selected_in_view_order(panel):
    sel = set(panel.selected_rows)
    return [i for i in _view_rows(panel) if i in sel]


# --------------------------------------------------------------------------- find & replace
def find_replace_dialog(panel, col=None):
    hub = panel.app.data_hub
    win, frm = _window(panel, "Find & Replace")
    frm.columnconfigure(1, weight=1)
    f, r = tk.StringVar(), tk.StringVar()
    scope = tk.StringVar(value="col" if col else "all")
    case, whole = tk.BooleanVar(value=False), tk.BooleanVar(value=False)
    ttk.Label(frm, text="Find:").grid(row=0, column=0, sticky="w", pady=2)
    fe = ttk.Entry(frm, textvariable=f, width=40); fe.grid(row=0, column=1, sticky="ew", pady=2)
    ttk.Label(frm, text="Replace with:").grid(row=1, column=0, sticky="w", pady=2)
    ttk.Entry(frm, textvariable=r, width=40).grid(row=1, column=1, sticky="ew", pady=2)
    sc = ttk.Frame(frm); sc.grid(row=2, column=0, columnspan=2, sticky="w", pady=(6, 0))
    if col:
        ttk.Radiobutton(sc, text=f"In column \u201c{col}\u201d", variable=scope, value="col", command=lambda: preview()).pack(side=tk.LEFT)
    ttk.Radiobutton(sc, text="In all columns (not Sample_ID)", variable=scope, value="all", command=lambda: preview()).pack(side=tk.LEFT, padx=(12, 0))
    op = ttk.Frame(frm); op.grid(row=3, column=0, columnspan=2, sticky="w")
    ttk.Checkbutton(op, text="Match case", variable=case, command=lambda: preview()).pack(side=tk.LEFT)
    ttk.Checkbutton(op, text="Whole cell only", variable=whole, command=lambda: preview()).pack(side=tk.LEFT, padx=(12, 0))
    box = _preview_box(frm); box.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(8, 0))
    msg = ttk.Label(frm, text="", wraplength=460); msg.grid(row=5, column=0, columnspan=2, sticky="w", pady=(4, 0))

    def plan():
        cols = [col] if (scope.get() == "col" and col) else None
        return ops.plan_replace(hub, f.get(), r.get(), cols, case.get(), whole.get())

    def preview(*_):
        if not f.get():
            _set_text(box, "Type what to find. Nothing changes until you press Replace all.")
            return
        _set_text(box, _fmt_examples(ops.summarize(plan(), hub)))

    def do_replace():
        p = plan()
        if not p:
            msg.configure(text="Nothing to replace.")
            return
        n = ops.apply_plan(hub, p, f"Replace \u201c{f.get()}\u201d")
        msg.configure(text=f"Replaced in {n} cell(s). Ctrl+Z undoes it.")
        preview()
    btns = ttk.Frame(frm); btns.grid(row=6, column=0, columnspan=2, sticky="e", pady=(10, 0))
    ttk.Button(btns, text="Replace all", command=do_replace, bootstyle="primary").pack(side=tk.RIGHT)
    ttk.Button(btns, text="Close", command=win.destroy, bootstyle="secondary").pack(side=tk.RIGHT, padx=6)
    ttk.Button(btns, text="Preview", command=preview, bootstyle="info-outline").pack(side=tk.RIGHT)
    f.trace_add("write", preview); r.trace_add("write", lambda *a: None)
    preview(); _place(panel, win); fe.focus_set()


# --------------------------------------------------------------------------- tidy
def tidy_dialog(panel, col):
    hub = panel.app.data_hub
    win, frm = _window(panel, f"Tidy column \u201c{col}\u201d")
    trim, collapse = tk.BooleanVar(value=True), tk.BooleanVar(value=True)
    case, empt = tk.StringVar(value="none"), tk.StringVar()
    ttk.Checkbutton(frm, text="Remove spaces at the start and end", variable=trim, command=lambda: preview()).pack(anchor="w")
    ttk.Checkbutton(frm, text="Turn double spaces into one", variable=collapse, command=lambda: preview()).pack(anchor="w")
    cf = ttk.Labelframe(frm, text="Capital letters", padding=6); cf.pack(fill=tk.X, pady=6)
    for val, text in (("none", "leave as they are"), ("lower", "all lower case"), ("upper", "ALL UPPER CASE"),
                      ("title", "Each Word Capitalised"), ("sentence", "Only the first letter")):
        ttk.Radiobutton(cf, text=text, variable=case, value=val, command=lambda: preview()).pack(anchor="w")
    ttk.Label(frm, text="Make these cells empty (whole cell, separated by commas):").pack(anchor="w")
    ee = ttk.Entry(frm, textvariable=empt, width=44); ee.pack(fill=tk.X)
    ttk.Label(frm, text="e.g.  n.a., na, none      (\u201c+\u201d and \u201c-\u201d are only emptied if you list them)",
              foreground="#888888").pack(anchor="w")
    box = _preview_box(frm); box.pack(fill=tk.X, pady=(8, 0))
    msg = ttk.Label(frm, text="", wraplength=460); msg.pack(anchor="w", pady=(4, 0))

    def plan():
        return ops.plan_tidy(hub, col, trim.get(), collapse.get(), case.get(),
                             [x for x in empt.get().split(",")])

    def preview(*_):
        _set_text(box, _fmt_examples(ops.summarize(plan(), hub)))

    def do():
        p = plan()
        if not p:
            msg.configure(text="Nothing to tidy with these settings.")
            return
        n = ops.apply_plan(hub, p, f"Tidy column {col}")
        msg.configure(text=f"Changed {n} cell(s). Ctrl+Z undoes it.")
        preview()
    btns = ttk.Frame(frm); btns.pack(fill=tk.X, pady=(10, 0))
    ttk.Button(btns, text="Apply", command=do, bootstyle="primary").pack(side=tk.RIGHT)
    ttk.Button(btns, text="Close", command=win.destroy, bootstyle="secondary").pack(side=tk.RIGHT, padx=6)
    empt.trace_add("write", preview)
    preview(); _place(panel, win)


# --------------------------------------------------------------------------- fill
def fill_dialog(panel, col, mode):
    """mode: 'all' | 'empty' | 'selected' (a value) - 'down' | 'first' (no value needed)."""
    hub = panel.app.data_hub
    if mode in ("down", "first"):
        if mode == "down":
            p = ops.plan_fill_down(hub, col, _view_rows(panel))
            what = "Fill every empty cell of \u201c%s\u201d with the value above it (in the order the table shows)?" % col
        else:
            sel = _selected_in_view_order(panel)
            if len(sel) < 2:
                messagebox.showinfo("Fill", "Select two or more rows first (tick them in the first column).", parent=panel.frame)
                return
            p = ops.plan_fill_from_first(hub, col, sel)
            what = "Copy the value of the first selected row onto the other selected rows in \u201c%s\u201d?" % col
        if not p:
            messagebox.showinfo("Fill", "Nothing to fill: no cell would change.", parent=panel.frame)
            return
        s = ops.summarize(p, hub)
        if messagebox.askyesno("Fill", f"{what}\n\n{_fmt_examples(s)}", parent=panel.frame):
            ops.apply_plan(hub, p, f"Fill {col}")
        return

    rows = None
    if mode == "selected":
        rows = list(panel.selected_rows)
        if not rows:
            messagebox.showinfo("Fill", "Select one or more rows first.", parent=panel.frame)
            return
    title = {"all": "every row", "empty": "empty cells only", "selected": "the selected rows"}[mode]
    win, frm = _window(panel, f"Fill \u201c{col}\u201d \u2013 {title}")
    ttk.Label(frm, text=f"Value for \u201c{col}\u201d ({title}):").pack(anchor="w")
    v = tk.StringVar()
    ent = ttk.Entry(frm, textvariable=v, width=44); ent.pack(fill=tk.X, pady=(4, 2))
    info = ttk.Label(frm, text="", wraplength=380); info.pack(anchor="w")

    def plan():
        return ops.plan_fill(hub, col, v.get(), rows=rows, only_empty=(mode == "empty"))

    def upd(*_):
        p = plan()
        extra = "  (the cells will be emptied)" if v.get() == "" and p else ""
        info.configure(text=f"{len(p)} cell(s) will change.{extra}")

    def go(event=None):
        p = plan()
        if not p:
            win.destroy()
            return
        if v.get() == "" and not messagebox.askyesno("Fill", f"Empty {len(p)} cell(s) in \u201c{col}\u201d?", parent=win):
            return
        ops.apply_plan(hub, p, f"Fill {col}")
        win.destroy()
    btns = ttk.Frame(frm); btns.pack(fill=tk.X, pady=(10, 0))
    ttk.Button(btns, text="Fill", command=go, bootstyle="primary").pack(side=tk.RIGHT)
    ttk.Button(btns, text="Cancel", command=win.destroy, bootstyle="secondary").pack(side=tk.RIGHT, padx=6)
    ent.bind("<Return>", go); v.trace_add("write", upd)
    upd(); _place(panel, win); ent.focus_set()


# --------------------------------------------------------------------------- split / combine
def split_dialog(panel, col):
    hub = panel.app.data_hub
    win, frm = _window(panel, f"Split column \u201c{col}\u201d")
    sep, names, drop = tk.StringVar(), tk.StringVar(), tk.BooleanVar(value=False)
    ttk.Label(frm, text="Split at (the character or text between the parts):").pack(anchor="w")
    se = ttk.Entry(frm, textvariable=sep, width=12); se.pack(anchor="w", pady=(2, 6))
    ttk.Label(frm, text="Names of the new columns, separated by commas:").pack(anchor="w")
    ttk.Entry(frm, textvariable=names, width=48).pack(fill=tk.X, pady=(2, 2))
    ttk.Label(frm, text="The last new column takes whatever is left.", foreground="#888888").pack(anchor="w")
    ttk.Checkbutton(frm, text=f"Delete \u201c{col}\u201d afterwards", variable=drop).pack(anchor="w", pady=(6, 0))
    box = _preview_box(frm, 6); box.pack(fill=tk.X, pady=(8, 0))
    msg = ttk.Label(frm, text="", wraplength=460); msg.pack(anchor="w", pady=(4, 0))

    def nm():
        return [n.strip() for n in names.get().split(",") if n.strip()]

    def preview(*_):
        if not sep.get() or not nm():
            _set_text(box, "Give the separator and the new names to see a preview.")
            return
        lines = []
        for original, parts in ops.split_preview(hub, col, sep.get(), nm()):
            lines.append(f"\u201c{original}\u201d \u2192 " + " | ".join(f"{n}={p!r}" for n, p in zip(nm(), parts)))
        _set_text(box, "\n".join(lines) or "No values to split.")

    def do():
        ok, text = ops.split_column(hub, col, sep.get(), nm(), delete_original=drop.get(), order=panel.full_order())
        if ok:
            win.destroy()
        else:
            msg.configure(text=text)
    btns = ttk.Frame(frm); btns.pack(fill=tk.X, pady=(10, 0))
    ttk.Button(btns, text="Split", command=do, bootstyle="primary").pack(side=tk.RIGHT)
    ttk.Button(btns, text="Cancel", command=win.destroy, bootstyle="secondary").pack(side=tk.RIGHT, padx=6)
    sep.trace_add("write", preview); names.trace_add("write", preview)
    preview(); _place(panel, win); se.focus_set()


def combine_dialog(panel, col=None):
    hub = panel.app.data_hub
    win, frm = _window(panel, "Combine columns")
    cols = panel.shown_columns()
    ttk.Label(frm, text="Columns to join (Ctrl-click for several), in table order:").pack(anchor="w")
    lb = tk.Listbox(frm, selectmode=tk.MULTIPLE, height=min(10, max(4, len(cols))), exportselection=False)
    for c in cols:
        lb.insert(tk.END, c)
    lb.pack(fill=tk.X, pady=(2, 6))
    if col in cols:
        lb.selection_set(cols.index(col))
    sep, name, drop = tk.StringVar(value=" "), tk.StringVar(), tk.BooleanVar(value=False)
    r = ttk.Frame(frm); r.pack(fill=tk.X)
    ttk.Label(r, text="Put between:").pack(side=tk.LEFT)
    ttk.Entry(r, textvariable=sep, width=6).pack(side=tk.LEFT, padx=(4, 12))
    ttk.Label(r, text="New column name:").pack(side=tk.LEFT)
    ne = ttk.Entry(r, textvariable=name, width=24); ne.pack(side=tk.LEFT, padx=4)
    ttk.Checkbutton(frm, text="Delete the joined columns afterwards", variable=drop).pack(anchor="w", pady=(6, 0))
    box = _preview_box(frm, 5); box.pack(fill=tk.X, pady=(8, 0))
    msg = ttk.Label(frm, text="", wraplength=460); msg.pack(anchor="w", pady=(4, 0))

    def chosen():
        return [cols[i] for i in lb.curselection()]

    def preview(*_):
        cs = chosen()
        lines = []
        for row in hub.samples[:5]:
            lines.append(repr(sep.get().join(p for p in (ops.cell_text(row.get(c)) for c in cs) if p != "")))
        _set_text(box, "First rows would read:\n" + "\n".join(lines) if cs else "Pick at least two columns.")

    def do():
        ok, text = ops.combine_columns(hub, chosen(), sep.get(), name.get(), delete_sources=drop.get(),
                                       order=panel.full_order())
        if ok:
            win.destroy()
        else:
            msg.configure(text=text)
    btns = ttk.Frame(frm); btns.pack(fill=tk.X, pady=(10, 0))
    ttk.Button(btns, text="Combine", command=do, bootstyle="primary").pack(side=tk.RIGHT)
    ttk.Button(btns, text="Cancel", command=win.destroy, bootstyle="secondary").pack(side=tk.RIGHT, padx=6)
    lb.bind("<<ListboxSelect>>", preview); sep.trace_add("write", preview)
    preview(); _place(panel, win); ne.focus_set()


# --------------------------------------------------------------------------- filter by value
def filter_dialog(panel, col):
    hub = panel.app.data_hub
    counts = ops.distinct_values(hub, col)
    values = sorted(counts, key=lambda s: (s == "", s.lower()))
    truncated = len(counts) >= 5000
    win, frm = _window(panel, f"Show only rows where \u201c{col}\u201d is\u2026")
    cur = panel.col_filters.get(col)
    chosen = set(values) if cur is None else set(cur)
    q = tk.StringVar()
    ttk.Entry(frm, textvariable=q, width=40).pack(fill=tk.X)
    ttk.Label(frm, text="Type to narrow the list. Click to tick or untick; Ctrl+A ticks all shown.",
              foreground="#888888").pack(anchor="w")
    inner = ttk.Frame(frm); inner.pack(fill=tk.BOTH, expand=True, pady=4)
    lb = tk.Listbox(inner, selectmode=tk.MULTIPLE, height=14, width=46, exportselection=False)
    sb = ttk.Scrollbar(inner, orient="vertical", command=lb.yview); lb.configure(yscrollcommand=sb.set)
    lb.pack(side=tk.LEFT, fill=tk.BOTH, expand=True); sb.pack(side=tk.RIGHT, fill=tk.Y)
    shown = []

    def label(v):
        return f"{ops.EMPTY_LABEL if v == '' else v}   ({counts[v]})"

    def fill_list(*_):
        for v in [shown[i] for i in lb.curselection()]:      # remember ticks of what was visible
            chosen.add(v)
        for i, v in enumerate(shown):
            if i not in lb.curselection():
                chosen.discard(v)
        text = q.get().strip().lower()
        shown[:] = [v for v in values if text in (v.lower() if v else ops.EMPTY_LABEL)]
        lb.delete(0, tk.END)
        for v in shown:
            lb.insert(tk.END, label(v))
        for i, v in enumerate(shown):
            if v in chosen:
                lb.selection_set(i)
        info.configure(text=f"{len(shown)} value(s) shown" + ("  \u2013 list cut at 5000 values" if truncated else ""))
    info = ttk.Label(frm, text=""); info.pack(anchor="w")

    def sel_all(val):
        if val:
            lb.selection_set(0, tk.END)
        else:
            lb.selection_clear(0, tk.END)

    def apply_filter():
        fill_list()           # collect the last ticks
        if chosen >= set(values):
            panel.col_filters.pop(col, None)
        elif not chosen:
            messagebox.showinfo("Filter", "Tick at least one value (or use Clear filter).", parent=win)
            return
        else:
            panel.col_filters[col] = set(chosen)
        panel.filters_changed()
        win.destroy()

    def clear():
        panel.col_filters.pop(col, None)
        panel.filters_changed()
        win.destroy()
    b = ttk.Frame(frm); b.pack(fill=tk.X, pady=(6, 0))
    ttk.Button(b, text="All", command=lambda: sel_all(True), bootstyle="secondary-outline").pack(side=tk.LEFT)
    ttk.Button(b, text="None", command=lambda: sel_all(False), bootstyle="secondary-outline").pack(side=tk.LEFT, padx=4)
    ttk.Button(b, text="Clear filter", command=clear, bootstyle="warning-outline").pack(side=tk.LEFT, padx=(12, 0))
    ttk.Button(b, text="Show these rows", command=apply_filter, bootstyle="primary").pack(side=tk.RIGHT)
    ttk.Button(b, text="Cancel", command=win.destroy, bootstyle="secondary").pack(side=tk.RIGHT, padx=6)
    lb.bind("<Control-a>", lambda e: (sel_all(True), "break")[1])
    q.trace_add("write", fill_list)
    fill_list(); _place(panel, win)


# --------------------------------------------------------------------------- show / hide columns
def columns_dialog(panel):
    hub = panel.app.data_hub
    allcols = panel.all_table_columns()
    win, frm = _window(panel, "Show or hide columns")
    q = tk.StringVar()
    ttk.Entry(frm, textvariable=q, width=40).pack(fill=tk.X)
    ttk.Label(frm, text="Ticked columns are shown. Sample_ID always stays.", foreground="#888888").pack(anchor="w")
    inner = ttk.Frame(frm); inner.pack(fill=tk.BOTH, expand=True, pady=4)
    cv = tk.Canvas(inner, height=320, width=330, highlightthickness=0)
    sb = ttk.Scrollbar(inner, orient="vertical", command=cv.yview); cv.configure(yscrollcommand=sb.set)
    cv.pack(side=tk.LEFT, fill=tk.BOTH, expand=True); sb.pack(side=tk.RIGHT, fill=tk.Y)
    holder = ttk.Frame(cv); cv.create_window((0, 0), window=holder, anchor="nw")
    vars_ = {c: tk.BooleanVar(value=(c not in panel.hidden_columns)) for c in allcols}
    rows = {}
    for c in allcols:
        cb = ttk.Checkbutton(holder, text=c, variable=vars_[c])
        if c == ops.ID_COL:
            vars_[c].set(True); cb.state(["disabled"])
        cb.pack(anchor="w", padx=4)
        rows[c] = cb
    holder.update_idletasks(); cv.configure(scrollregion=cv.bbox("all"))

    def narrow(*_):
        t = q.get().strip().lower()
        for c, cb in rows.items():
            cb.pack_forget()
            if t in c.lower():
                cb.pack(anchor="w", padx=4)
        holder.update_idletasks(); cv.configure(scrollregion=cv.bbox("all"))

    def setall(val):
        for c, v in vars_.items():
            if c != ops.ID_COL:
                v.set(val)

    def apply_():
        panel.hidden_columns = {c for c, v in vars_.items() if not v.get() and c != ops.ID_COL}
        panel.columns_visibility_changed()
        win.destroy()
    b = ttk.Frame(frm); b.pack(fill=tk.X, pady=(6, 0))
    ttk.Button(b, text="Show all", command=lambda: setall(True), bootstyle="secondary-outline").pack(side=tk.LEFT)
    ttk.Button(b, text="Hide all", command=lambda: setall(False), bootstyle="secondary-outline").pack(side=tk.LEFT, padx=4)
    ttk.Button(b, text="OK", command=apply_, bootstyle="primary").pack(side=tk.RIGHT)
    ttk.Button(b, text="Cancel", command=win.destroy, bootstyle="secondary").pack(side=tk.RIGHT, padx=6)
    q.trace_add("write", narrow)
    _place(panel, win)
