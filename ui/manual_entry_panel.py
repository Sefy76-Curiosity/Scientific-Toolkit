"""
Manual Entry panel for the left side of the toolkit.

One row of data is typed as: Sample ID, Notes, and any number of  [column][value]  pairs. The column box is a pull-down
filled from config/manual_entry_fields.json (the column names that the hardware and software suites of the chosen
scientific field read or write) and it is also an ordinary text box: type any column name you like.

Nothing typed is lost when the panel is folded away; the panel is only hidden, never rebuilt.

Pure helpers (no Tk): load_catalogue, field_choices, column_choices, parse_value.
"""
import json
import os
import tkinter as tk
from tkinter import messagebox

import ttkbootstrap as ttk

CATALOGUE_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config",
                              "manual_entry_fields.json")
GENERAL = "general"
RESERVED = ("Sample_ID", "Notes")
_TRUE = {"true", "false", "yes", "no", "1", "0", "y", "n"}


# ---------------------------------------------------------------- pure helpers
def load_catalogue(path=None):
    """{'fields': {key: {'title':..., 'columns': [...]}}} or an empty catalogue when the file is missing/broken."""
    try:
        with open(path or CATALOGUE_PATH, "r", encoding="utf-8") as f:
            cat = json.load(f)
        if isinstance(cat.get("fields"), dict):
            return cat
    except Exception:
        pass
    return {"fields": {}}


def field_choices(cat):
    """[(key, title)] in catalogue order, 'general' first; 'Any column' (no catalogue columns) is added by the panel."""
    fields = cat.get("fields", {})
    keys = [k for k in fields if k == GENERAL] + [k for k in fields if k != GENERAL]
    return [(k, fields[k].get("title", k)) for k in keys]


def display_label(col):
    unit = col.get("unit")
    return f"{col['name']}  [{unit}]" if unit else col["name"]


def column_choices(cat, field_key):
    """Columns offered for a field: the field's own, then the general ones; each gets a 'display' text. No duplicates."""
    fields = cat.get("fields", {})
    out, seen = [], set()
    for key in (field_key, GENERAL):
        for c in fields.get(key, {}).get("columns", []):
            if c["name"] in seen:
                continue
            seen.add(c["name"])
            d = dict(c)
            d["display"] = display_label(c)
            d["from"] = key
            out.append(d)
    return out


def parse_value(text, ctype="text", choices=None):
    """-> (value, problem). problem is '' when fine. Numbers become floats; comma-separated numbers (a series) stay text."""
    t = str(text).strip()
    if ctype == "number":
        try:
            return float(t), ""
        except ValueError:
            parts = [p.strip() for p in t.split(",")]
            try:
                if len(parts) > 1 and all(float(p) is not None for p in parts if p):
                    return t, ""
            except ValueError:
                pass
            return t, "is not a number"
    if ctype == "boolean" and t.lower() not in _TRUE:
        return t, "is not yes/no or true/false"
    if ctype == "choice" and choices and t not in choices:
        return t, "is not one of: " + ", ".join(map(str, choices[:8])) + (" ..." if len(choices) > 8 else "")
    return t, ""


# ---------------------------------------------------------------- the panel
class ManualEntryPanel(ttk.Frame):
    START_ROWS = 4          # empty column/value rows shown at start
    NARROW = 320            # below this width the value box goes under the column box

    def __init__(self, parent, app, catalogue=None):
        super().__init__(parent)
        self.app = app
        self.cat = catalogue if catalogue is not None else load_catalogue()
        self._fields = field_choices(self.cat)
        self._title_to_key = {t: k for k, t in self._fields}
        self.sample_id_var = tk.StringVar()
        self.notes_var = tk.StringVar()
        self.field_var = tk.StringVar()
        self.hint_var = tk.StringVar(value="")
        self.rows = []
        self._choices = []
        self._by_display = {}
        self._by_name = {}
        self._narrow = False
        self._build()
        saved = None
        try:
            saved = self.app.settings.get('manual_entry', 'field')
        except Exception:
            pass
        keys = [k for k, _ in self._fields]
        self.set_field(saved if saved in keys else (keys[0] if keys else None))
        for _ in range(self.START_ROWS):
            self.add_column_row()

    # ---- layout
    def _build(self):
        top = ttk.Frame(self)
        top.pack(fill=tk.X, padx=2, pady=(2, 0))
        top.columnconfigure(1, weight=1)
        ttk.Label(top, text="Sample ID:", font=("TkDefaultFont", 8)).grid(row=0, column=0, sticky="w", pady=1)
        self.sample_id_entry = ttk.Entry(top, textvariable=self.sample_id_var, width=12)
        self.sample_id_entry.grid(row=0, column=1, sticky="ew", padx=2, pady=1)
        ttk.Label(top, text="Notes:", font=("TkDefaultFont", 8)).grid(row=1, column=0, sticky="w", pady=1)
        self.notes_entry = ttk.Entry(top, textvariable=self.notes_var, width=12)
        self.notes_entry.grid(row=1, column=1, sticky="ew", padx=2, pady=1)
        ttk.Label(top, text="Field:", font=("TkDefaultFont", 8)).grid(row=2, column=0, sticky="w", pady=1)
        self.field_box = ttk.Combobox(top, textvariable=self.field_var, state="readonly",
                                      values=[t for _, t in self._fields] or ["(no catalogue found)"], width=12)
        self.field_box.grid(row=2, column=1, sticky="ew", padx=2, pady=1)
        self.field_box.bind("<<ComboboxSelected>>", self._on_field_picked)

        # buttons at the bottom, rows in the scrolling middle
        btns = ttk.Frame(self)
        btns.pack(side=tk.BOTTOM, fill=tk.X, padx=2, pady=2)
        self.add_btn = ttk.Button(btns, text="➕ Add Row", command=self.commit)
        self.add_btn.pack(fill=tk.X, pady=1)
        sub = ttk.Frame(btns)
        sub.pack(fill=tk.X)
        ttk.Button(sub, text="+ Column", command=self.add_column_row, bootstyle="secondary").pack(
            side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 1))
        ttk.Button(sub, text="Clear", command=self.clear_all, bootstyle="secondary").pack(
            side=tk.LEFT, fill=tk.X, expand=True, padx=(1, 0))
        ttk.Label(self, textvariable=self.hint_var, font=("TkDefaultFont", 7), foreground="gray",
                  wraplength=170, justify=tk.LEFT).pack(side=tk.BOTTOM, fill=tk.X, padx=4)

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
        self.canvas.bind("<Configure>", self._on_canvas)
        self.sample_id_entry.bind("<Return>", lambda e: self.notes_entry.focus())
        self.notes_entry.bind("<Return>", lambda e: self.commit())

    def _on_canvas(self, e):
        self.canvas.itemconfig(self._win, width=e.width)
        narrow = e.width < self.NARROW
        if narrow != self._narrow:
            self._narrow = narrow
            for r in self.rows:
                self._place(r)

    def _place(self, r):
        """Column box and value box side by side, or stacked when the panel is narrow."""
        r['combo'].grid_configure(row=0, column=0, columnspan=1, sticky="ew")
        if self._narrow:
            r['entry'].grid_configure(row=1, column=0, columnspan=2, sticky="ew", pady=(1, 3))
        else:
            r['entry'].grid_configure(row=0, column=1, columnspan=1, sticky="ew", padx=(2, 0), pady=0)
        r['x'].grid_configure(row=0, column=2)

    # ---- field / columns
    def _on_field_picked(self, _e=None):
        key = self._title_to_key.get(self.field_var.get())
        self.set_field(key)

    def set_field(self, key):
        """Choose the scientific field whose columns are offered. Rows already typed are kept as they are."""
        if key is None:
            self._choices = []
        else:
            self._choices = column_choices(self.cat, key)
            self.field_var.set(dict(self._fields).get(key, ""))
            try:
                self.app.settings.set('manual_entry', 'field', key)
            except Exception:
                pass
        self._by_display = {c['display']: c for c in self._choices}
        self._by_name = {c['name']: c for c in self._choices}
        for r in self.rows:
            r['combo'].configure(values=[c['display'] for c in self._choices])

    def add_column_row(self, name="", value=""):
        f = ttk.Frame(self.inner)
        f.pack(fill=tk.X, pady=1)
        f.columnconfigure(0, weight=1)
        f.columnconfigure(1, weight=1)
        r = {'frame': f, 'col': tk.StringVar(value=name), 'val': tk.StringVar(value=value)}
        r['combo'] = ttk.Combobox(f, textvariable=r['col'], values=[c['display'] for c in self._choices], width=10)
        r['entry'] = ttk.Entry(f, textvariable=r['val'], width=8)
        r['x'] = ttk.Button(f, text="×", width=2, bootstyle="secondary-link", command=lambda: self.remove_row(r))
        r['combo'].grid(); r['entry'].grid(); r['x'].grid()
        r['combo'].bind("<KeyRelease>", lambda e, rr=r: self._filter(rr, e))
        r['combo'].bind("<<ComboboxSelected>>", lambda e, rr=r: self._picked(rr))
        r['combo'].bind("<FocusOut>", lambda e, rr=r: self._picked(rr))
        r['entry'].bind("<Return>", lambda e: self.add_column_row_focus())
        self.rows.append(r)
        self._place(r)
        return r

    def add_column_row_focus(self):
        """Return in a value box: go to the next row's column box (a new one if this was the last)."""
        if all(r['col'].get().strip() or r['val'].get().strip() for r in self.rows):
            self.add_column_row()
        for r in self.rows:
            if not r['col'].get().strip() and not r['val'].get().strip():
                r['combo'].focus()
                return

    def remove_row(self, r):
        r['frame'].destroy()
        self.rows.remove(r)
        if not self.rows:
            self.add_column_row()

    def _filter(self, r, event):
        if event.keysym in ("Up", "Down", "Return", "Escape", "Tab", "Left", "Right", "Shift_L", "Shift_R"):
            return
        typed = r['col'].get().strip().lower()
        allv = [c['display'] for c in self._choices]
        r['combo'].configure(values=[v for v in allv if typed in v.lower()] if typed else allv)

    def _meta(self, text):
        t = str(text).strip()
        return self._by_display.get(t) or self._by_name.get(t)

    def _picked(self, r):
        """A pull-down entry was chosen: show its unit / type / which suites use it; keep the plain column name."""
        meta = self._meta(r['col'].get())
        if meta:
            if r['col'].get() != meta['name']:
                r['col'].set(meta['name'])
            bits = [b for b in (meta.get('unit'), meta.get('type'), meta.get('group')) if b]
            used = meta.get('used_by')
            self.hint_var.set(" · ".join(bits) + (f"\nused by: {', '.join(used)}" if used else ""))
        else:
            self.hint_var.set("")

    # ---- the row
    def collect(self):
        """-> (row dict, problems [str], hard_errors [str])"""
        row, problems, errors = {}, [], []
        for r in self.rows:
            name = r['col'].get().strip()
            meta = self._meta(name)
            if meta:
                name = meta['name']
            val = r['val'].get().strip()
            if not name and not val:
                continue
            if not val:
                continue                          # a column named but no value: nothing to store
            if not name:
                errors.append(f"A value ({val[:20]}) has no column name.")
                continue
            if name in RESERVED:
                errors.append(f"'{name}' has its own box above; remove it from the list.")
                continue
            if name in row:
                errors.append(f"The column '{name}' appears twice.")
                continue
            value, why = parse_value(val, (meta or {}).get('type', 'text'), (meta or {}).get('choices'))
            if why:
                problems.append(f"{name}: '{val[:20]}' {why}")
            row[name] = value
        return row, problems, errors

    def commit(self):
        sid = self.sample_id_var.get().strip()
        if not sid:
            messagebox.showerror("Error", "Sample ID is required", parent=self.winfo_toplevel())
            self.sample_id_entry.focus()
            return False
        extra, problems, errors = self.collect()
        if errors:
            messagebox.showerror("Manual Entry", "\n".join(errors), parent=self.winfo_toplevel())
            return False
        if problems and not messagebox.askyesno(
                "Manual Entry", "Some values do not look right:\n\n" + "\n".join(problems[:6]) + "\n\nAdd the row anyway?",
                parent=self.winfo_toplevel()):
            return False
        row = {'Sample_ID': sid, 'Notes': self.notes_var.get().strip()}
        row.update(extra)
        self.app.data_hub.add_samples([row])
        self.clear_values()
        self.sample_id_entry.focus()
        return True

    def clear_values(self):
        """After adding a row: empty the values but keep the chosen columns, ready for the next sample."""
        self.sample_id_var.set("")
        self.notes_var.set("")
        for r in self.rows:
            r['val'].set("")

    def clear_all(self):
        self.clear_values()
        for r in list(self.rows):
            r['frame'].destroy()
        self.rows = []
        for _ in range(self.START_ROWS):
            self.add_column_row()
        self.hint_var.set("")
