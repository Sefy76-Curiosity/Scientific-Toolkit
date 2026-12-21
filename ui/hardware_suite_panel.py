"""
Dedicated left panel for one hardware suite.

Clicking a suite under "Hardware Devices" replaces the list of suites with this panel: the suite's name and what it
covers, Sample ID / Notes, one labelled box for every column that THIS suite writes (taken from the column catalogue
config/manual_entry_fields.json, which was read from the suite's code), a filter box for long lists, Add Row, and at the
bottom [Open Full Suite], which opens the regular suite plugin (in the place of the data table when the plugin allows it).

Nothing typed is lost when you go back to the list: the panel is only hidden, never rebuilt.

Pure helper (no Tk): suite_columns.
"""
import tkinter as tk
from tkinter import messagebox

import ttkbootstrap as ttk

from ui.manual_entry_panel import RESERVED, display_label, parse_value


def suite_columns(cat, stem):
    """Columns whose `used_by` names the suite file `stem`; no duplicates; in catalogue order (group by group)."""
    out, seen = [], set()
    if not stem:
        return out
    for key, fld in cat.get("fields", {}).items():
        for c in fld.get("columns", []):
            if stem in (c.get("used_by") or []) and c["name"] not in seen:
                seen.add(c["name"])
                d = dict(c)
                d["display"] = display_label(c)
                out.append(d)
    return out


class HardwareSuitePanel(ttk.Frame):
    FILTER_FROM = 10            # show the filter box when a suite has more columns than this

    def __init__(self, parent, app, title, icon, description, columns, open_full, on_back):
        super().__init__(parent)
        self.app = app
        self.columns = columns
        self.open_full = open_full
        self.sample_id_var = tk.StringVar()
        self.notes_var = tk.StringVar()
        self.filter_var = tk.StringVar()
        self.hint_var = tk.StringVar(value="")
        self.boxes = {}          # column name -> {'frame','var','meta'}
        self._build(title, icon, description, on_back)

    # ---- layout
    def _build(self, title, icon, description, on_back):
        head = ttk.Frame(self)
        head.pack(fill=tk.X, padx=2, pady=(2, 0))
        ttk.Button(head, text="← All devices", command=on_back, bootstyle="secondary").pack(fill=tk.X)
        ttk.Label(head, text=f"{icon} {title}", font=("TkDefaultFont", 9, "bold"), wraplength=170,
                  justify=tk.LEFT).pack(fill=tk.X, pady=(4, 0))
        self.desc = ttk.Label(head, text=description or "", font=("TkDefaultFont", 7), foreground="gray",
                              wraplength=170, justify=tk.LEFT)
        self.desc.pack(fill=tk.X)
        head.bind("<Configure>", lambda e: self.desc.configure(wraplength=max(80, e.width - 8)))

        # bottom first (so it is never pushed out): hint, Add Row, Clear, Open Full Suite
        bottom = ttk.Frame(self)
        bottom.pack(side=tk.BOTTOM, fill=tk.X, padx=2, pady=2)
        self.full_btn = ttk.Button(bottom, text="🖥 Open Full Suite", command=self.open_full, bootstyle="primary")
        self.full_btn.pack(side=tk.BOTTOM, fill=tk.X, pady=(4, 0))
        sub = ttk.Frame(bottom)
        sub.pack(side=tk.BOTTOM, fill=tk.X)
        ttk.Button(sub, text="Clear", command=self.clear_values, bootstyle="secondary").pack(
            side=tk.LEFT, fill=tk.X, expand=True)
        self.add_btn = ttk.Button(bottom, text="➕ Add Row", command=self.commit)
        self.add_btn.pack(side=tk.BOTTOM, fill=tk.X, pady=1)
        self.hint = ttk.Label(self, textvariable=self.hint_var, font=("TkDefaultFont", 7), foreground="gray",
                              wraplength=170, justify=tk.LEFT)
        self.hint.pack(side=tk.BOTTOM, fill=tk.X, padx=4)

        top = ttk.Frame(self)
        top.pack(fill=tk.X, padx=2, pady=(4, 0))
        top.columnconfigure(1, weight=1)
        ttk.Label(top, text="Sample ID:", font=("TkDefaultFont", 8)).grid(row=0, column=0, sticky="w", pady=1)
        self.sample_id_entry = ttk.Entry(top, textvariable=self.sample_id_var, width=10)
        self.sample_id_entry.grid(row=0, column=1, sticky="ew", padx=2, pady=1)
        ttk.Label(top, text="Notes:", font=("TkDefaultFont", 8)).grid(row=1, column=0, sticky="w", pady=1)
        self.notes_entry = ttk.Entry(top, textvariable=self.notes_var, width=10)
        self.notes_entry.grid(row=1, column=1, sticky="ew", padx=2, pady=1)
        if len(self.columns) > self.FILTER_FROM:
            ttk.Label(top, text="Find:", font=("TkDefaultFont", 8)).grid(row=2, column=0, sticky="w", pady=1)
            fe = ttk.Entry(top, textvariable=self.filter_var, width=10)
            fe.grid(row=2, column=1, sticky="ew", padx=2, pady=1)
            self.filter_var.trace_add("write", lambda *a: self._apply_filter())

        mid = ttk.Frame(self)
        mid.pack(fill=tk.BOTH, expand=True, padx=2, pady=2)
        self.canvas = tk.Canvas(mid, highlightthickness=0)
        sb = ttk.Scrollbar(mid, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=sb.set)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.inner = ttk.Frame(self.canvas)
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: (self.canvas.itemconfig(self._win, width=e.width),
                                                   self.hint.configure(wraplength=max(80, e.width - 8))))
        self.canvas.bind("<Enter>", lambda e: self._wheel(True))
        self.canvas.bind("<Leave>", lambda e: self._wheel(False))

        if not self.columns:
            ttk.Label(self.inner, text="No column list is known for this suite.\nUse Open Full Suite.",
                      font=("TkDefaultFont", 8), foreground="gray", justify=tk.LEFT).pack(fill=tk.X, padx=4, pady=6)
        group = None
        for c in self.columns:
            if c.get("group") and c["group"] != group:
                group = c["group"]
                ttk.Label(self.inner, text=group, font=("TkDefaultFont", 7, "bold"), foreground="gray").pack(
                    fill=tk.X, padx=2, pady=(6, 0))
            self._add_box(c)
        self.sample_id_entry.bind("<Return>", lambda e: self.notes_entry.focus())
        self.notes_entry.bind("<Return>", lambda e: self.commit())

    def _wheel(self, on):
        """Mouse wheel scrolls this list only while the pointer is over it."""
        def scroll(e):
            if e.num == 4 or (e.delta and e.delta > 0):
                self.canvas.yview_scroll(-1, "units")
            elif e.num == 5 or (e.delta and e.delta < 0):
                self.canvas.yview_scroll(1, "units")
        for ev in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            if on:
                self.canvas.bind_all(ev, scroll)
            else:
                self.canvas.unbind_all(ev)

    def _add_box(self, meta):
        """One labelled box: the label sits above the box, so any panel width works."""
        f = ttk.Frame(self.inner)
        f.pack(fill=tk.X, pady=1)
        lab = meta["display"]
        ttk.Label(f, text=lab, font=("TkDefaultFont", 8)).pack(anchor="w", padx=2)
        var = tk.StringVar()
        choices = meta.get("choices") if meta.get("type") == "choice" else None
        if choices:
            w = ttk.Combobox(f, textvariable=var, values=list(choices), width=10)
        else:
            w = ttk.Entry(f, textvariable=var, width=10)
        w.pack(fill=tk.X, padx=2)
        w.bind("<FocusIn>", lambda e, m=meta: self._show_hint(m))
        self.boxes[meta["name"]] = {"frame": f, "var": var, "meta": meta}

    def _show_hint(self, meta):
        bits = [b for b in (meta.get("unit"), meta.get("type")) if b]
        self.hint_var.set(" · ".join(bits))

    def _apply_filter(self):
        typed = self.filter_var.get().strip().lower()
        for b in self.boxes.values():
            shown = (not typed) or typed in b["meta"]["display"].lower()
            if shown and not b["frame"].winfo_ismapped():
                b["frame"].pack(fill=tk.X, pady=1)
            elif not shown and b["frame"].winfo_ismapped():
                b["frame"].pack_forget()
        # group headings stay where they are; with a filter active they are only labels

    # ---- the row
    def collect(self):
        row, problems = {}, []
        for name, b in self.boxes.items():
            val = b["var"].get().strip()
            if not val:
                continue
            value, why = parse_value(val, b["meta"].get("type", "text"), b["meta"].get("choices"))
            if why:
                problems.append(f"{name}: '{val[:20]}' {why}")
            row[name] = value
        return row, problems

    def commit(self):
        sid = self.sample_id_var.get().strip()
        if not sid:
            messagebox.showerror("Error", "Sample ID is required", parent=self.winfo_toplevel())
            self.sample_id_entry.focus()
            return False
        extra, problems = self.collect()
        if problems and not messagebox.askyesno(
                "Hardware entry", "Some values do not look right:\n\n" + "\n".join(problems[:6])
                + "\n\nAdd the row anyway?", parent=self.winfo_toplevel()):
            return False
        row = {"Sample_ID": sid, "Notes": self.notes_var.get().strip()}
        row.update({k: v for k, v in extra.items() if k not in RESERVED})
        self.app.data_hub.add_samples([row])
        self.clear_values()
        self.sample_id_entry.focus()
        return True

    def clear_values(self):
        self.sample_id_var.set("")
        self.notes_var.set("")
        for b in self.boxes.values():
            b["var"].set("")
        self.hint_var.set("")
