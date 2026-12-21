"""
Excavation Analysis Suite
Loci register · Harris matrix · Phasing checks · Finds tables · Recording checks · Context sheets · Exports

Works on the table the toolkit already holds when it was made from locus cards or context sheets (one row per
basket, locus columns repeated). It analyses and checks excavation records; it does not replace field recording.
The logic is in engines/excavation.py. Ideas were taken from published tools and papers (see that file's header);
nothing was copied from them.
"""
PLUGIN_INFO = {
    "category": "software",
    "field": "Archaeology",
    "id": "excavation_analysis_suite",
    "name": "Excavation Analysis Suite",
    "description": "Loci register · Harris matrix · phasing checks · finds tables · recording checks · context sheets",
    "icon": "🏺",
    "version": "1.0.0",
    "requires": [],
    "author": "Sefy Levy",
}

import csv
import tkinter as tk
from tkinter import messagebox, filedialog, simpledialog

try:                                    # same look as the rest of the toolkit
    import ttkbootstrap as ttk
except ImportError:
    from tkinter import ttk

from engines import excavation as X
from engines import stratigraphy as S

PALETTE = ["#4e79a7", "#f28e2b", "#59a14f", "#e15759", "#b07aa1", "#76b7b2", "#edc948", "#9c755f", "#ff9da7", "#8cd17d", "#d37295", "#a0cbe8", "#ffbe7d", "#86bcb6", "#bab0ac", "#d4a6c8"]
LOCI_COLS = [("locus", "Locus", 70), ("type", "Type", 110), ("phase", "Phase", 70), ("unit", "Unit", 60), ("area", "Area", 50),
             ("baskets", "Baskets", 60), ("specimens", "Specimens", 70), ("main_taxon", "Main taxon", 120), ("main_material", "Main material", 100), ("sherds", "Sherds", 60), ("level", "Rank", 50), ("group", "Group", 60),
             ("position", "Position", 120), ("check", "Check", 210), ("diversity", "Diversity", 70)]


# What the search reads: names and descriptions. Never the count columns, or 646 would find a locus with 646 sherds.
FIND_COLS = ("locus", "locus_alt", "type", "phase", "unit", "area", "main_taxon", "main_material", "group", "position", "check")


def _text_on(fill):
    """Black or white label, whichever reads better on the fill colour."""
    try:
        h = fill.lstrip("#")
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        return "#000000" if 0.299 * r + 0.587 * g + 0.114 * b > 150 else "#ffffff"
    except Exception:
        return "#ffffff"


def _colors():
    try:
        import ttkbootstrap as tb
        c = tb.Style.get_instance().colors
        return {"bg": c.bg, "fg": c.fg, "panel": c.inputbg, "accent": c.info, "bad": c.danger, "muted": c.secondary}
    except Exception:
        return {"bg": "#222222", "fg": "#dddddd", "panel": "#2f2f2f", "accent": "#3498db", "bad": "#e74c3c", "muted": "#888888"}


def _tick():
    try:
        from ui import busy
        busy.tick()
    except Exception:
        pass


class ExcavationAnalysisSuitePlugin:
    def __init__(self, main_app):
        self.app = main_app
        self.window = None
        self.rows, self.reg = [], []
        self.zoom = 1.0
        self.selected = None
        self._first_row, self._cls_cache = {}, {}
        self.loci_ids = set()
        self.collapse_vars = {}
        self.phase_order, self.phase_dates = [], {}
        self.layout = None
        self.col = _colors()

    # ------------------------------------------------------------ window
    def open_window(self):
        if self.window is not None and self.window.winfo_exists():
            self.window.lift()
            self.refresh()
            return
        self.window = tk.Toplevel(self.app.root)
        self.window.title("🏺 Excavation Analysis Suite")
        self.collapse_vars = {}
        self.window.geometry("1100x720")
        self.window.minsize(640, 420)
        top = ttk.Frame(self.window)
        top.pack(fill=tk.X, padx=8, pady=(8, 0))
        ttk.Label(top, text="🏺 Excavation Analysis Suite", font=("TkDefaultFont", 12, "bold")).pack(side=tk.LEFT)
        ttk.Button(top, text="⟳ Reload from table", command=self.refresh).pack(side=tk.RIGHT)
        self.status = tk.StringVar(value="")
        ttk.Label(self.window, textvariable=self.status, anchor=tk.W).pack(side=tk.BOTTOM, fill=tk.X, padx=8, pady=4)
        self.nb = ttk.Notebook(self.window)
        self.nb.pack(fill=tk.BOTH, expand=True, padx=8, pady=6)
        self._tab_overview()
        self._tab_loci()
        self._tab_matrix()
        self._tab_phases()
        self._tab_finds()
        self._tab_checks()
        self._tab_report()
        self._tab_export()
        self._bind_find()
        try:
            if not hasattr(self.app, "find_listeners"):
                self.app.find_listeners = []
            self.app.find_listeners.append(self._on_global_find)
        except Exception:
            pass
        self.refresh()
        self.window.lift()

    # ------------------------------------------------------------ data
    def refresh(self, keep=False):
        S.memo(True)          # one locus-record pass serves all the analysis calls until the next refresh or edit
        self.rows = []
        for getter in (lambda: self.app.data_hub.get_all(), lambda: self.app.data_hub.samples, lambda: self.app.samples):
            try:
                got = [r for r in (getter() or []) if hasattr(r, "keys")]
            except Exception:
                got = []
            if got:
                self.rows = got
                break
        cols = set()
        for r in self.rows:
            cols.update(r.keys())
        self._seen = f"{len(self.rows)} table rows, {len(cols)} columns"
        if not self.rows or not S.applies(cols):
            self.reg, self.layout = [], None
            self.overview.configure(state=tk.NORMAL)
            self.overview.delete("1.0", tk.END)
            why = ("The toolkit's data table is empty." if not self.rows else
                   "The table has no 'locus' column with above / below / cut relations. Columns found: " + ", ".join(sorted(cols)[:40]))
            self.overview.insert("1.0", why + "\n\nImport locus cards or a table exported from them (File → Import), then press Reload.\n\nSeen: " + self._seen)
            self.overview.configure(state=tk.DISABLED)
            self.status.set("No excavation table loaded — " + self._seen)
            for tv in (self.loci_tv, self.checks_tv, self.finds_tv):
                tv.delete(*tv.get_children())
            self.loci_ids = set()
            self._draw_matrix()
            self.report_text.delete("1.0", tk.END)
            return
        _tick()
        self.reg = X.register(self.rows)
        _tick()
        self.loci_ids = set(X.loci_of(self.rows)[0])
        groups = X.matrix_groups(self.rows)
        self._groups = groups
        _tick()
        self.group_cb["values"] = ["(all groups)"] + [f"{g} ({len(groups[g])} loci)" for g in sorted(groups, key=X.natkey)]
        if self.group_var.get() not in list(self.group_cb["values"]):
            big = max(groups, key=lambda g: len(groups[g])) if groups else None      # start on the largest group
            self.group_var.set(f"{big} ({len(groups[big])} loci)" if big else "(all groups)")
        scopes = ["(all loci)"]
        for key, name in (("area", "Area"), ("square", "Square"), ("unit", "Unit")):
            scopes += [f"{name}: {v}" for v in sorted({r[key] for r in self.reg if r[key]}, key=X.natkey)]
        self.scope_cb["values"] = scopes
        if self.scope_var.get() not in scopes:
            self.scope_var.set("(all loci)")
        sg = X.struct_groups(self.rows)
        self._rebuild_collapse_menu(sg)
        if not keep:
            order_t, dates_t = X.phase_load(self.rows)
            if order_t:
                self.phase_order, self.phase_dates = order_t, dates_t
        known = X.phase_names(self.rows)
        self.phase_order = [p for p in self.phase_order if p in known] + [p for p in known if p not in self.phase_order]
        self.overview.configure(state=tk.NORMAL)
        self.overview.delete("1.0", tk.END)
        self.overview.insert("1.0", X.site_summary(self.rows) + "\n\n" + self._overview_hints() + "\n\nBuild: v5.80, search in the status line")
        self.overview.configure(state=tk.DISABLED)
        _tick()
        self._fill_loci()
        self._fill_phases()
        _tick()
        self._fill_finds()
        self._fill_checks()
        _tick()
        self._draw_matrix()
        _tick()
        self._fill_report()
        self.status.set(f"{len(self.reg)} loci from {len(self.rows)} table rows")

    def _overview_hints(self):
        n_bad = sum(1 for r in self.reg if r["check"] != "OK")
        return ("Tabs\n"
                "  Loci      one row per locus with basket and sherd counts, matrix rank and checks; click for the context sheet\n"
                "  Matrix    the Harris matrix of one group of loci; colour by phase, check or type; click a locus to highlight what is above and below it\n"
                "  Phases    put the phases in order (earliest first), optionally give dates, and test them against the recorded sequence\n"
                "  Finds     baskets or sherds by phase, area, unit, square or locus type, split by basket type\n"
                "  Checks    recording gaps and contradictions that the table itself shows\n"
                "  Export    registers, relations for other tools, sheets and the matrix as SVG\n\n"
                f"{n_bad} loci have a stratigraphy check to look at (see Checks).")

    def _need_data(self):
        if not self.reg:
            messagebox.showinfo("Excavation Analysis Suite", "No excavation table loaded.", parent=self.window)
            return False
        return True

    # ------------------------------------------------------------ tabs
    def _tab_overview(self):
        f = ttk.Frame(self.nb)
        self.nb.add(f, text="Overview")
        self.overview = tk.Text(f, wrap=tk.WORD, relief=tk.FLAT, padx=12, pady=10, bg=self.col["panel"], fg=self.col["fg"],
                                font=("TkDefaultFont", 11), height=10)
        self.overview.pack(fill=tk.BOTH, expand=True)
        self.overview.configure(state=tk.DISABLED)

    def _tab_loci(self):
        f = ttk.Frame(self.nb)
        self.nb.add(f, text="Loci")
        bar = ttk.Frame(f)
        bar.pack(fill=tk.X, pady=4)
        ttk.Label(bar, text="Filter").pack(side=tk.LEFT)
        self.loci_filter = tk.StringVar()
        e = ttk.Entry(bar, textvariable=self.loci_filter, width=24)
        self.loci_entry = e
        e.pack(side=tk.LEFT, padx=6)
        ttk.Label(bar, text="Ctrl+F: the search box at the bottom filters this list too (locus, type, phase, area, taxon, check ...)").pack(side=tk.LEFT)
        e.bind("<KeyRelease>", lambda _e: self._fill_loci())
        pw = ttk.Panedwindow(f, orient=tk.VERTICAL)
        pw.pack(fill=tk.BOTH, expand=True)
        box = ttk.Frame(pw)
        self.loci_tv = self._tree(box, [(c[1], c[2]) for c in LOCI_COLS], key=[c[0] for c in LOCI_COLS])
        pw.add(box, weight=3)
        self.sheet = tk.Text(pw, wrap=tk.WORD, height=9, relief=tk.FLAT, padx=10, pady=6, bg=self.col["panel"], fg=self.col["fg"],
                             font=("TkFixedFont", 10))
        self.sheet.configure(state=tk.DISABLED)      # read-only: typing must not land in the sheet
        pw.add(self.sheet, weight=2)
        self.loci_tv.bind("<<TreeviewSelect>>", lambda _e: self._pick_from_tree())
        self.loci_tv.bind("<Double-1>", lambda _e: self._open_record(self.selected))

    def _tab_matrix(self):
        f = ttk.Frame(self.nb)
        self.nb.add(f, text="Matrix")
        bar = ttk.Frame(f)
        bar.pack(fill=tk.X, pady=(4, 0))
        ttk.Label(bar, text="Group").pack(side=tk.LEFT)
        self.group_var = tk.StringVar()
        self.group_cb = ttk.Combobox(bar, textvariable=self.group_var, state="readonly", width=18)
        self.group_cb.pack(side=tk.LEFT, padx=4)
        self.group_cb.bind("<<ComboboxSelected>>", lambda _e: self._redraw())
        ttk.Label(bar, text="Scope").pack(side=tk.LEFT, padx=(8, 0))
        self.scope_var = tk.StringVar(value="(all loci)")
        self.scope_cb = ttk.Combobox(bar, textvariable=self.scope_var, state="readonly", width=14)
        self.scope_cb.pack(side=tk.LEFT, padx=4)
        self.scope_cb.bind("<<ComboboxSelected>>", lambda _e: self._redraw())
        ttk.Label(bar, text="Layout").pack(side=tk.LEFT, padx=(8, 0))
        self.layout_var = tk.StringVar(value="by rank")
        cb = ttk.Combobox(bar, textvariable=self.layout_var, state="readonly", width=9, values=["by rank", "by phase"])
        cb.pack(side=tk.LEFT, padx=4)
        cb.bind("<<ComboboxSelected>>", lambda _e: self._redraw())
        ttk.Label(bar, text="Colour").pack(side=tk.LEFT, padx=(8, 0))
        self.color_var = tk.StringVar(value="classification")
        cb = ttk.Combobox(bar, textvariable=self.color_var, state="readonly", width=12, values=["classification", "phase", "check", "type", "material"])
        cb.pack(side=tk.LEFT, padx=4)
        cb.bind("<<ComboboxSelected>>", lambda _e: self._draw_matrix())
        bar2 = ttk.Frame(f)
        bar2.pack(fill=tk.X, pady=4)
        for txt, fn in (("−", lambda: self._set_zoom(self.zoom / 1.25)), ("+", lambda: self._set_zoom(self.zoom * 1.25)),
                        ("Fit", self._fit)):
            ttk.Button(bar2, text=txt, width=4, command=fn).pack(side=tk.LEFT, padx=2)
        self.focus_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(bar2, text="Only selected locus and its chain", variable=self.focus_var,
                        command=lambda: (setattr(self, "zoom", 1.0), self._draw_matrix())).pack(side=tk.LEFT, padx=8)
        self.collapse_mb = ttk.Menubutton(bar2, text="Collapse groups ▾")
        self.collapse_menu = tk.Menu(self.collapse_mb, tearoff=0)
        self.collapse_mb["menu"] = self.collapse_menu
        self.collapse_mb.pack(side=tk.LEFT, padx=4)
        mb = ttk.Menubutton(bar2, text="✎ Edit selected ▾")
        m = tk.Menu(mb, tearoff=0)
        for txt in (("Is LATER than (above) …", lambda: self._edit_rel("later")),
                        ("Is EARLIER than (below) …", lambda: self._edit_rel("earlier")),
                        ("CUTS …", lambda: self._edit_rel("cuts")),
                        ("Is CUT BY …", lambda: self._edit_rel("cutby")),
                        ("Flip the relation with …", lambda: self._edit_rel("flip")),
                        ("Remove the relation with …", lambda: self._edit_rel("remove")),
                        None,
                        ("Same deposit as …", lambda: self._edit_link("equal_to", True)),
                        ("Contemporary with …", lambda: self._edit_link("contemporary_with", True)),
                        ("Remove same / contemporary link with …", lambda: self._edit_link(None, False)),
                        None,
                        ("Set phase …", lambda: self._edit_col("phase", "Phase of locus {}")),
                        ("Put in structural group … (empty = take out)", lambda: self._edit_col("struct_group", "Structural group of locus {}"))):
            m.add_separator() if txt is None else m.add_command(label=txt[0], command=txt[1])
        mb["menu"] = m
        self.edit_menu = m
        ttk.Button(bar2, text="🔎 Open record", command=lambda: self._open_record(self.selected)).pack(side=tk.LEFT, padx=4)
        mb.pack(side=tk.LEFT, padx=8)
        self.matrix_note = tk.StringVar()
        ttk.Label(bar2, textvariable=self.matrix_note).pack(side=tk.LEFT, padx=10)
        pw = ttk.Panedwindow(f, orient=tk.VERTICAL)
        pw.pack(fill=tk.BOTH, expand=True)
        cv = ttk.Frame(pw)
        self.canvas = tk.Canvas(cv, bg=self.col["bg"], highlightthickness=0)
        sx = ttk.Scrollbar(cv, orient=tk.HORIZONTAL, command=self.canvas.xview)
        sy = ttk.Scrollbar(cv, orient=tk.VERTICAL, command=self.canvas.yview)
        self.canvas.configure(xscrollcommand=sx.set, yscrollcommand=sy.set)
        sx.pack(side=tk.BOTTOM, fill=tk.X)
        sy.pack(side=tk.RIGHT, fill=tk.Y)
        self.canvas.pack(fill=tk.BOTH, expand=True)
        self.canvas.bind("<Button-1>", self._canvas_click)
        self.canvas.bind("<MouseWheel>", lambda e: self.canvas.yview_scroll(-1 if e.delta > 0 else 1, "units"))
        self.canvas.bind("<Button-4>", lambda e: self.canvas.yview_scroll(-1, "units"))
        self.canvas.bind("<Button-5>", lambda e: self.canvas.yview_scroll(1, "units"))
        pw.add(cv, weight=4)
        self.matrix_sheet = tk.Text(pw, wrap=tk.WORD, height=9, relief=tk.FLAT, padx=8, pady=6, bg=self.col["panel"], fg=self.col["fg"],
                                    font=("TkFixedFont", 10))
        self.matrix_sheet.configure(state=tk.DISABLED)
        pw.add(self.matrix_sheet, weight=1)
        self.canvas.bind("<Double-Button-1>", self._canvas_double)
        self.canvas.bind("<Button-3>", self._canvas_right)

    def _rebuild_collapse_menu(self, sg):
        self.collapse_menu.delete(0, tk.END)
        old = {g: v.get() for g, v in self.collapse_vars.items()}
        self.collapse_vars = {}
        if not sg:
            self.collapse_menu.add_command(label="(no structural groups yet)", state=tk.DISABLED)
        for g in sg:
            v = tk.BooleanVar(value=old.get(g, False))
            self.collapse_vars[g] = v
            self.collapse_menu.add_checkbutton(label=f"{g} ({len(sg[g])})", variable=v, command=self._redraw)

    def _tab_phases(self):
        f = ttk.Frame(self.nb)
        self.nb.add(f, text="Phases")
        ttk.Label(f, justify=tk.LEFT, wraplength=900,
                  text="Put the phases in order, earliest at the top (the table's own phase labels have no built-in order). "
                       "Double-click a phase to give it a date range in calendar years (BCE negative, e.g. -800 to -600). "
                       "The suite then lists every pair of loci where the later locus sits in an earlier phase, or in a phase "
                       "whose dates end before the other starts. Stratigraphy overrules the phasing: such a pair means the "
                       "phasing or the relation has to be re-examined.").pack(fill=tk.X, padx=4, pady=4)
        bar = ttk.Frame(f)
        bar.pack(fill=tk.X)
        ttk.Button(bar, text="▲ Earlier", command=lambda: self._move_phase(-1)).pack(side=tk.LEFT, padx=2)
        ttk.Button(bar, text="▼ Later", command=lambda: self._move_phase(1)).pack(side=tk.LEFT, padx=2)
        ttk.Button(bar, text="Clear dates", command=self._clear_dates).pack(side=tk.LEFT, padx=8)
        ttk.Button(bar, text="Run phasing check", command=self._run_phase_check).pack(side=tk.RIGHT, padx=2)
        ttk.Button(bar, text="💾 Save order and dates in table", command=self._store_phases).pack(side=tk.RIGHT, padx=2)
        ttk.Button(bar, text="Load from table", command=lambda: self.refresh()).pack(side=tk.RIGHT, padx=2)
        pw = ttk.Panedwindow(f, orient=tk.VERTICAL)
        pw.pack(fill=tk.BOTH, expand=True, pady=4)
        box = ttk.Frame(pw)
        self.phase_tv = self._tree(box, [("Order", 60), ("Phase", 120), ("Start", 90), ("End", 90), ("Loci", 70)])
        pw.add(box, weight=2)
        self.phase_tv.bind("<Double-1>", self._edit_dates)
        box2 = ttk.Frame(pw)
        self.phase_res = self._tree(box2, [("Kind", 110), ("Later locus", 90), ("Earlier locus", 90), ("Detail", 600)])
        pw.add(box2, weight=3)
        box3 = ttk.Frame(pw)
        ttk.Label(box3, text="Chronological graph: relations between the loci of different phases").pack(anchor=tk.W)
        self.phase_graph_tv = self._tree(box3, [("Later phase", 110), ("Earlier phase", 110), ("Relations", 80), ("Agrees with the phase order", 220)])
        pw.add(box3, weight=2)

    def _tab_finds(self):
        f = ttk.Frame(self.nb)
        self.nb.add(f, text="Finds")
        bar = ttk.Frame(f)
        bar.pack(fill=tk.X, pady=4)
        ttk.Label(bar, text="Group by").pack(side=tk.LEFT)
        self.by_var = tk.StringVar(value="phase")
        self.metric_var = tk.StringVar(value="baskets")
        for var, vals, w in ((self.by_var, ["phase", "area", "square", "unit", "locus_type", "locus_subtype", "locus"], 12),
                             (self.metric_var, ["baskets", "sherds", "specimens"], 9)):
            if var is self.metric_var:
                ttk.Label(bar, text="Count").pack(side=tk.LEFT, padx=(12, 0))
            cb = ttk.Combobox(bar, textvariable=var, values=vals, state="readonly", width=w)
            cb.pack(side=tk.LEFT, padx=6)
            cb.bind("<<ComboboxSelected>>", lambda _e: self._fill_finds())
        ttk.Label(bar, text="Split specimens by").pack(side=tk.LEFT, padx=(12, 0))
        self.split_var = tk.StringVar(value="taxon")
        self.split_cb = ttk.Combobox(bar, textvariable=self.split_var, values=["taxon"], state="readonly", width=12)
        self.split_cb.pack(side=tk.LEFT, padx=6)
        self.split_cb.bind("<<ComboboxSelected>>", lambda _e: self._fill_finds())
        ttk.Label(bar, text="Show").pack(side=tk.LEFT, padx=(12, 0))
        self.show_var = tk.StringVar(value="counts")
        cb = ttk.Combobox(bar, textvariable=self.show_var, values=["counts", "% of row"], state="readonly", width=9)
        cb.pack(side=tk.LEFT, padx=6)
        cb.bind("<<ComboboxSelected>>", lambda _e: self._fill_finds())
        ttk.Button(bar, text="Save CSV", command=self._save_finds).pack(side=tk.RIGHT)
        self.finds_note = tk.StringVar(value="")
        ttk.Label(bar.master, textvariable=self.finds_note, foreground=self.col["muted"], anchor=tk.W).pack(fill=tk.X, padx=4, after=bar)
        pw = ttk.Panedwindow(f, orient=tk.VERTICAL)
        pw.pack(fill=tk.BOTH, expand=True)
        self.finds_box = ttk.Frame(pw)
        self.finds_tv = ttk.Treeview(self.finds_box, show="headings")
        self.finds_tv.pack(fill=tk.BOTH, expand=True)
        pw.add(self.finds_box, weight=3)
        self.finds_chart = tk.Canvas(pw, bg=self.col["bg"], highlightthickness=0, height=200)
        pw.add(self.finds_chart, weight=2)
        self.finds_chart.bind("<Configure>", lambda _e: self._draw_chart())

    def _tab_checks(self):
        f = ttk.Frame(self.nb)
        self.nb.add(f, text="Checks")
        bar = ttk.Frame(f)
        bar.pack(fill=tk.X, pady=4)
        ttk.Label(bar, text="Show").pack(side=tk.LEFT)
        self.check_filter = tk.StringVar(value="(all)")
        self.check_cb = ttk.Combobox(bar, textvariable=self.check_filter, state="readonly", width=34, values=["(all)"])
        self.check_cb.pack(side=tk.LEFT, padx=6)
        self.check_cb.bind("<<ComboboxSelected>>", lambda _e: self._fill_checks())
        ttk.Button(bar, text="Save CSV", command=self._save_checks).pack(side=tk.RIGHT)
        ttk.Button(bar, text="Match locus names…", command=self._match_names).pack(side=tk.RIGHT, padx=4)
        box = ttk.Frame(f)
        box.pack(fill=tk.BOTH, expand=True)
        self.checks_tv = self._tree(box, [("Check", 250), ("Locus", 80), ("Detail", 600)])
        self.checks_tv.bind("<<TreeviewSelect>>", self._pick_from_check)

    def _tab_report(self):
        f = ttk.Frame(self.nb)
        self.nb.add(f, text="Report")
        bar = ttk.Frame(f)
        bar.pack(fill=tk.X, pady=4)
        ttk.Label(bar, text="Report on").pack(side=tk.LEFT)
        self.report_scope = tk.StringVar(value="Whole site")
        self.report_cb = ttk.Combobox(bar, textvariable=self.report_scope, state="readonly", width=18, values=["Whole site"])
        self.report_cb.pack(side=tk.LEFT, padx=6)
        self.report_cb.bind("<<ComboboxSelected>>", lambda _e: self._fill_report())
        ttk.Button(bar, text="Save TXT", command=self._save_report).pack(side=tk.RIGHT)
        ttk.Button(bar, text="Copy", command=self._copy_report).pack(side=tk.RIGHT, padx=4)
        self.report_text = tk.Text(f, wrap=tk.NONE, relief=tk.FLAT, padx=10, pady=6, bg=self.col["panel"], fg=self.col["fg"],
                                   font=("TkFixedFont", 10))
        sb = ttk.Scrollbar(f, orient=tk.HORIZONTAL, command=self.report_text.xview)
        self.report_text.configure(xscrollcommand=sb.set)
        sb.pack(side=tk.BOTTOM, fill=tk.X)
        self.report_text.pack(fill=tk.BOTH, expand=True)

    def _fill_report(self):
        if not self.reg:
            return
        areas = sorted({r["area"] for r in self.reg if r["area"]}, key=X.natkey)
        self.report_cb["values"] = ["Whole site"] + [f"Area {a}" for a in areas]
        sc = self.report_scope.get()
        area = sc[5:] if sc.startswith("Area ") else None
        self.report_text.delete("1.0", tk.END)
        self.report_text.insert("1.0", X.site_report(self.rows, self.phase_order, self.phase_dates, area))
        self._find_report()

    def _save_report(self):
        t = self.report_text.get("1.0", "end-1c")
        if t:
            self._save_text("excavation_report.txt", t)

    def _copy_report(self):
        self.window.clipboard_clear()
        self.window.clipboard_append(self.report_text.get("1.0", "end-1c"))
        self.status.set("Report copied")

    def _tab_export(self):
        f = ttk.Frame(self.nb)
        self.nb.add(f, text="Export")
        items = [("Loci register (CSV)", self._exp_register),
                 ("Relations as from,to edge list (CSV)", lambda: self._exp_text(X.edge_csv, "relations_from_to.csv")),
                 ("Relations as context,above,below,equal (CSV)", lambda: self._exp_text(X.stratigraphr_csv, "relations_context_above_below.csv")),
                 ("Context sheets of all loci (TXT)", self._exp_sheets),
                 ("Harris matrix as shown (SVG)", self._exp_svg),
                 ("Harris matrix as shown (PNG)", self._exp_png)]
        self._export_buttons = []
        try:
            ttk.Style().configure("FindHit.TButton", background="#ffd60a", foreground="#000000")
        except Exception:
            pass
        for txt, fn in items:
            b = ttk.Button(f, text=txt, command=fn, width=48)
            b.pack(anchor=tk.W, padx=12, pady=5)
            self._export_buttons.append(b)
        ttk.Label(f, justify=tk.LEFT, wraplength=900, text=(
            "The two relation files follow layouts described for other archaeology tools (a from,to edge list and the "
            "context,above,below,equal columns of the stratigraphr R package). They have not been loaded into those tools "
            "here, so try them on a small file first. In 'from,to' the first column is the LATER locus.")).pack(anchor=tk.W, padx=12, pady=12)

    # ------------------------------------------------------------ helpers
    def _tree(self, parent, cols, key=None):
        names = [c[0] for c in cols]
        tv = ttk.Treeview(parent, columns=names, show="headings", selectmode="browse")
        for i, (n, w) in enumerate(cols):
            tv.heading(n, text=n, command=lambda c=n: self._sort(tv, c))
            tv.column(n, width=w, minwidth=40, stretch=True)
        sb = ttk.Scrollbar(parent, orient=tk.VERTICAL, command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        tv.pack(fill=tk.BOTH, expand=True)
        tv._keys = key
        return tv

    def _sort(self, tv, col):
        items = [(tv.set(i, col), i) for i in tv.get_children("")]
        rev = getattr(tv, "_rev", {}).get(col, False)
        items.sort(key=lambda t: X.natkey(t[0]), reverse=rev)
        for pos, (_v, i) in enumerate(items):
            tv.move(i, "", pos)
        tv._rev = {col: not rev}

    # ------------------------------------------------------------ loci
    def _fill_loci(self):
        tv = self.loci_tv
        tv.delete(*tv.get_children())
        q = self.loci_filter.get().strip().lower()
        for r in self.reg:
            vals = [r[c[0]] for c in LOCI_COLS]
            if q and q not in " ".join(str(r.get(k, "")).lower() for k in FIND_COLS):
                continue
            tv.insert("", tk.END, iid=r["locus"], values=vals)

    def _bind_find(self):
        """Ctrl+F inside the suite jumps to the Loci filter. A binding on the window itself does not reach widgets
        inside it (and not at all when the suite is embedded in another window), so every widget of the suite gets
        a binding tag that comes before the main window's own Ctrl+F; 'break' keeps the main window's search out."""
        tag = f"ExcSuiteFind{id(self)}"
        keys = ["<Control-f>", "<Control-F>"]
        for k in keys:
            self.window.bind_class(tag, k, self._find)
        try:
            if self.window.tk.call("tk", "windowingsystem") == "x11":     # other keyboard layouts (Hebrew ...): the F key's own code
                self.window.bind_class(tag, "<Control-Key>", lambda e: self._find() if e.keycode == 41 else None)
        except Exception:
            pass

        def walk(w):
            yield w
            for c in w.winfo_children():
                if not isinstance(c, tk.Toplevel):
                    yield from walk(c)
        for w in walk(self.window):
            try:
                w.bindtags((tag,) + tuple(w.bindtags()))
            except Exception:
                pass

    def _find(self, _e=None):
        """Ctrl+F: the toolkit's single search box (the status line) filters the table and, through
        find_listeners, this suite's locus list. Without a main window around, use the suite's own filter box."""
        ff = getattr(self.app, "_focus_search", None)
        if ff is not None:
            try:
                ff()
                return "break"
            except Exception:
                pass
        print("Excavation suite: Ctrl+F had no toolkit search bar to use, so the suite's own filter is used")
        if self.nb.index(self.nb.select()) == 1:          # never move the user to another tab
            self.loci_entry.focus_set()
            self.loci_entry.select_range(0, tk.END)
        else:
            self.status.set("Find: the toolkit search bar is not available here")
        return "break"

    def _on_global_find(self, text):
        """The toolkit's search box changed: apply it where the user is, without moving them. Loci list, Checks list,
        Matrix (matching boxes get a yellow frame and the view scrolls to the first) and Report (matches marked)."""
        if self.window is None or not self.window.winfo_exists():
            raise RuntimeError("closed")
        self._find_text = text.strip().lower()
        self.loci_filter.set(text.strip())
        self._fill_loci()
        self._fill_checks()
        self._find_overlay(scroll=True)
        self._find_report()
        self._find_tabs()

    def _mark_tree(self, tv, q, label=""):
        """Yellow rows in a table that contain the search text; returns how many. Scrolls to the first only on the tab in view."""
        tv.tag_configure("findhit", background="#ffd60a", foreground="#000000")
        first, n = None, 0
        for i in tv.get_children(""):
            tags = [t for t in tv.item(i, "tags") if t != "findhit"]
            if q and any(q in str(v).lower() for v in tv.item(i, "values")):
                tags.append("findhit"); n += 1; first = first or i
            tv.item(i, tags=tags)
        if first and tv.winfo_ismapped():
            tv.see(first)
        return n

    def _find_tabs(self):
        """Phases, Finds and Export: matching rows / headings / buttons are marked in place; nothing is hidden or moved."""
        q = getattr(self, "_find_text", "")
        n_ph = sum(self._mark_tree(tv, q) for tv in (self.phase_tv, self.phase_res, self.phase_graph_tv))
        n_fi = self._mark_tree(self.finds_tv, q)
        cols = [c for c in self.finds_tv["columns"]]
        for c in cols:                                  # a matching column (e.g. a taxon) gets a star on its heading
            t = str(self.finds_tv.heading(c, "text")).lstrip("\u2605 ")
            self.finds_tv.heading(c, text=("\u2605 " + t) if q and q in t.lower() else t)
        n_col = sum(1 for c in cols if q and q in str(self.finds_tv.heading(c, "text")).lower())
        n_ex = 0
        for b in getattr(self, "_export_buttons", []):
            hit = bool(q) and q in str(b.cget("text")).lower()
            b.configure(style="FindHit.TButton" if hit else "TButton")
            n_ex += hit
        if q:
            bits = []
            cur = self.nb.index(self.nb.select())
            if n_ph: bits.append(f"{n_ph} in Phases")
            if n_fi or n_col: bits.append(f"{n_fi} row(s) and {n_col} column(s) in Finds")
            if n_ex: bits.append(f"{n_ex} button(s) in Export")
            if cur in (3, 4, 7):
                self.status.set(f"Search '{q}': " + ("; ".join(bits) if bits else "nothing on this tab"))

    def _loci_matching(self):
        q = getattr(self, "_find_text", "")
        if not q:
            return set()
        return {r["locus"] for r in self.reg if q in " ".join(str(r.get(k, "")).lower() for k in FIND_COLS)}

    def _loci_named(self):
        """Loci whose own name (or alternative name) contains the search text: what someone typing a number means."""
        q = getattr(self, "_find_text", "")
        if not q:
            return set()
        return {r["locus"] for r in self.reg
                if q in str(r["locus"]).lower() or q in str(r.get("locus_alt", "") or "").lower()}

    def _find_overlay(self, scroll=False):
        cv = self.canvas
        cv.delete("findhit")
        q = getattr(self, "_find_text", "")
        if not q or not self.layout or not hasattr(self, "_node_wh"):
            return
        named = self._loci_named()
        hits = named or self._loci_matching()          # a locus called 646 wins over loci that only mention 646
        others = len(self._loci_matching() - named) if named else 0
        nodes = sorted({self._node_of[l] for l in hits if l in self._node_of and self._node_of[l] in self._geom},
                       key=lambda n: (self._geom[n][1], self._geom[n][0]))
        w, h = self._node_wh
        for n in nodes:
            x, y = self._geom[n]
            cv.create_rectangle(x - w / 2 - 3, y - h / 2 - 3, x + w / 2 + 3, y + h / 2 + 3, outline="#ffd60a", width=3, tags=("findhit",))
        if nodes:
            cv.tag_raise("findhit")
            if scroll:
                x, y = self._geom[nodes[0]]
                reg = cv.cget("scrollregion").split()
                W, H = float(reg[2]) or 1, float(reg[3]) or 1
                cv.xview_moveto(max(0, (x - cv.winfo_width() / 2) / W))
                cv.yview_moveto(max(0, (y - cv.winfo_height() / 2) / H))
        if q and not nodes:
            self.matrix_note.set(self._not_in_view(q, hits))
            return
        extra = f" ({others} more only mention it in Position or Check: see the Loci list)" if others else ""
        self.matrix_note.set(f"Search '{q}': {len(nodes)} box(es) in this group highlighted" + extra)

    def _not_in_view(self, q, hits):
        """Matrix note when nothing is framed: say whether the locus exists, and where, instead of just '0 boxes'."""
        if not hits:
            return f"Search '{q}': no locus matches it"
        groups = getattr(self, "_groups", {}) or {}
        where = {}
        for g, ms in groups.items():
            for l in ms:
                if l in hits:
                    where.setdefault(g, []).append(l)
        grp = self.group_var.get()
        if not grp.startswith("(all") and where and not any(g == grp.split(" ")[0] for g in where):
            first = sorted(where)[0]
            ex = ", ".join(sorted(where[first], key=X.natkey)[:3])
            more = f" (and {len(where) - 1} other group(s))" if len(where) > 1 else ""
            return f"Search '{q}': {ex} is in group {first}{more}, not the one shown. Choose it in Group, or '(all groups)'"
        sc = self.scope_var.get()
        if sc and not sc.startswith("(all"):
            return f"Search '{q}': found, but outside the scope '{sc}'. Choose '(all loci)' in Scope"
        if self.focus_var.get():
            return f"Search '{q}': found, but outside the selected locus's chain. Untick 'Only selected locus and its chain'"
        return f"Search '{q}': found ({', '.join(sorted(hits, key=X.natkey)[:3])}) but it has no box in this view"

    def _find_report(self):
        t = self.report_text
        t.tag_remove("findhit", "1.0", tk.END)
        q = getattr(self, "_find_text", "")
        if not q:
            return
        t.tag_configure("findhit", background="#ffd60a", foreground="#000000")
        pos, first = "1.0", None
        while True:
            pos = t.search(q, pos, tk.END, nocase=True)
            if not pos:
                break
            end = f"{pos}+{len(q)}c"
            t.tag_add("findhit", pos, end)
            first = first or pos
            pos = end
        if first and self.nb.index(self.nb.select()) == 6:
            t.see(first)

    def _pick_from_tree(self):
        sel = self.loci_tv.selection()
        if sel:
            self._select(sel[0], from_tree=True)

    def _pick_from_check(self, _e=None):
        sel = self.checks_tv.selection()
        if sel:
            lid = self.checks_tv.set(sel[0], "Locus")
            if lid:
                self._select(lid)

    def _select(self, lid, from_tree=False):
        self.selected = lid
        text = X.context_sheet(self.rows, lid)
        for w in (self.sheet, self.matrix_sheet):
            w.configure(state=tk.NORMAL)
            w.delete("1.0", tk.END)
            w.insert("1.0", text)
            w.configure(state=tk.DISABLED)
        if not from_tree and self.loci_tv.exists(lid):
            self.loci_tv.selection_set(lid)
            self.loci_tv.see(lid)
        if self.focus_var.get():
            self.zoom = 1.0
            self._draw_matrix()
        else:
            self._highlight()

    # ------------------------------------------------------------ matrix
    def _redraw(self):
        self.zoom = 1.0
        self._draw_matrix()

    def _members(self):
        groups = X.matrix_groups(self.rows)
        g = self.group_var.get()
        mem = [l for ms in groups.values() for l in ms] if g.startswith("(all") else groups.get(g.split(" ")[0]) or []
        sc = self.scope_var.get()
        if sc and not sc.startswith("(all"):
            kind, _, val = sc.partition(": ")
            key = {"Area": "area", "Square": "square", "Unit": "unit"}[kind]
            ok = {r["locus"] for r in self.reg if r[key] == val}
            mem = [m for m in mem if m in ok]
        return mem

    def _collapsed(self):
        return {g for g, v in self.collapse_vars.items() if v.get()}

    CLASS_SCHEME = "locus_type_recorded"

    def _locus_class(self, lid):
        """(class name, colour) of the locus under the toolkit's recorded locus-type classification, as the data table shows it."""
        if lid not in self._cls_cache:
            res = ("UNCLASSIFIED", "#808080")
            eng = getattr(self.app, "classification_engine", None)
            row = self._first_row.get(lid)
            if eng is not None and row is not None:
                try:
                    name, _conf, color, _d = eng.classify_sample(row, self.CLASS_SCHEME)
                    if name and name != "SCHEME_NOT_FOUND":
                        res = (name, color or "#808080")
                except Exception:
                    pass
            self._cls_cache[lid] = res
        return self._cls_cache[lid]

    def _color_for(self, lid):
        r = self._reg_by[lid]
        mode = self.color_var.get()
        if mode == "classification":
            return self._locus_class(lid)[1]
        if mode == "check":
            return self.col["bad"] if r["check"] != "OK" else "#59a14f"
        key = r["phase"] if mode == "phase" else (r["main_material"] if mode == "material" else r["type"])
        keys = self._legend_keys(mode)
        return PALETTE[keys.index(key) % len(PALETTE)] if key in keys else "#777777"

    def _legend_keys(self, mode):
        fld = "phase" if mode == "phase" else ("main_material" if mode == "material" else "type")
        vals = sorted({r[fld] for r in self.reg if r[fld]}, key=X.natkey)
        return vals

    def _compute_layout(self):
        members = self._members()
        if not members:
            return None
        collapse = self._collapsed()
        if self.focus_var.get() and self.selected and self.selected in members:
            full = X.matrix_layout(self.rows, members, collapse)
            node_of = {l: n for n, ms in full["members"].items() for l in ms}
            pairs = [(a, b) for a, b, _k in full["edges"]] + list(full["removed"])
            sn = node_of.get(self.selected)
            if sn:
                chain = {sn} | X.descendants(pairs, sn, below=False) | X.descendants(pairs, sn, below=True)
                members = [l for n in chain for l in full["members"][n]]
        return X.matrix_layout(self.rows, members, collapse)

    def _scene(self, z):
        lay = self.layout
        w, h, gx, gy, pad = 64 * z, 26 * z, 84 * z, 72 * z, 40 * z
        order = self.phase_order or X.phase_names(self.rows)
        node_pos = {n: (r - 1, sl) for n, (r, sl) in lay["nodes"].items()}
        bands = []
        if self.layout_var.get() == "by phase" and order:
            inh = X.inherit_phase(self.rows, order)
            first = {n: lay["members"][n][0] for n in lay["nodes"]}
            pos, bl = X.lane_positions(lay, {n: inh.get(first[n], "") for n in lay["nodes"]}, order)
            node_pos = pos
            for i, (ph, r0, r1) in enumerate(bl):
                bands.append((pad / 2, pad + r0 * gy - gy * 0.35, pad + (lay["width"]) * gx + w + pad / 2,
                              pad + r1 * gy + h + gy * 0.25, ph, i % 2))
        geom = {n: (pad + w / 2 + sl * gx, pad + h / 2 + row * gy) for n, (row, sl) in node_pos.items()}
        nrows = max((row for row, _ in node_pos.values()), default=0) + 1
        edges_ = [(geom[a][0], geom[a][1] + h / 2, geom[b][0], geom[b][1] - h / 2, k, a, b) for a, b, k in lay["edges"]]
        nodes = []
        for n in lay["nodes"]:
            ms = lay["members"][n]
            f = ms[0]
            nodes.append((n, geom[n][0], geom[n][1], w, h, self._color_for(f), any(self._reg_by[m]["is_cut"] for m in ms), lay["text"][n]))
        mode = self.color_var.get()
        if mode == "classification":
            seen = {}
            for n in lay["nodes"]:
                for m in lay["members"][n]:
                    c = self._locus_class(m)
                    seen[c[0]] = c[1]
            legend = [(c, k) for k, c in sorted(seen.items())]
        else:
            legend = [] if mode == "check" else [(PALETTE[i % len(PALETTE)], k) for i, k in enumerate(self._legend_keys(mode))]
        W = pad * 2 + lay["width"] * gx + w
        H = pad * 2 + nrows * gy + 20 * z * (len(legend) + 2)
        return {"w": w, "h": h, "W": W, "H": H, "pad": pad, "geom": geom, "bands": bands, "edges": edges_, "nodes": nodes,
                "legend": legend, "ylegend": pad + nrows * gy + 20 * z}

    def _draw_matrix(self):
        cv = self.canvas
        cv.delete("all")
        self.layout = None
        if not self.reg:
            return
        self._reg_by = {r["locus"]: r for r in self.reg}
        if getattr(self, "_cls_rows_id", None) != id(self.rows) or len(self._first_row) != len(self._reg_by):
            self._first_row, self._cls_cache, self._cls_rows_id = {}, {}, id(self.rows)
            for r_ in self.rows:
                self._first_row.setdefault(S.norm_id(r_.get("locus")), r_)
        lay = self.layout = self._compute_layout()
        if not lay:
            self.matrix_note.set("No locus in this group and scope has an above/below/cut relation, so there is no matrix.")
            return
        z = self.zoom
        sc = self._scene(z)
        self._geom = sc["geom"]
        self._node_wh = (sc["w"], sc["h"])
        self._node_of = {l: n for n, ms in lay["members"].items() for l in ms}
        font = ("TkDefaultFont", max(6, int(9 * z)))
        for x0, y0, x1, y1, ph, shade in sc["bands"]:
            cv.create_rectangle(x0, y0, x1, y1, fill=self.col["panel"] if shade else self.col["bg"], outline=self.col["muted"], dash=(2, 4))
            cv.create_text(x0 + 4, y0 + 3, text=f"phase {ph}", anchor=tk.NW, fill=self.col["muted"], font=("TkDefaultFont", max(6, int(8 * z))))
        for x1, y1, x2, y2, kind, a, b in sc["edges"]:
            cv.create_line(x1, y1, x2, y2, fill=self.col["muted"], dash=(4, 3) if kind == "cuts" else (), tags=("edge", f"e:{a}:{b}"))
        w, h = sc["w"], sc["h"]
        for n, cx, cy, _w, _h, fill, is_cut, text in sc["nodes"]:
            tags = ("node", f"n:{n}")
            stags = tags + ("shape",)
            if is_cut:
                cv.create_oval(cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2, fill=fill, outline=self.col["fg"], width=1, tags=stags)
            else:
                cv.create_rectangle(cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2, fill=fill, outline=self.col["fg"], width=1, tags=stags)
            if z >= 0.45:
                cv.create_text(cx, cy, text=text, fill=_text_on(fill), font=font, tags=tags)
        for i, (c, k) in enumerate(sc["legend"]):
            y0 = sc["ylegend"] + i * 16 * z
            cv.create_rectangle(sc["pad"], y0, sc["pad"] + 10 * z, y0 + 10 * z, fill=c, outline="")
            cv.create_text(sc["pad"] + 16 * z, y0 + 5 * z, text=k, anchor=tk.W, fill=self.col["fg"], font=("TkDefaultFont", max(6, int(8 * z))))
        n_nodes, n_loci = len(lay["nodes"]), sum(len(m) for n, m in lay["members"].items() if n in lay["nodes"])
        extra = f" {len(lay['loop'])} on a loop are not drawn: {', '.join(lay['loop'][:12])}." if lay["loop"] else ""
        self.matrix_note.set(f"{n_nodes} nodes ({n_loci} loci), {lay['ranks']} ranks, widest {lay['width']}. "
                             f"{len(lay['removed'])} implied relation(s) not drawn.{extra}")
        cv.configure(scrollregion=(0, 0, sc["W"], sc["H"]))
        if self.selected and self._node_of.get(self.selected) in self._geom:
            cx, cy = self._geom[self._node_of[self.selected]]
            cv.xview_moveto(max(0, (cx - cv.winfo_width() / 2) / max(1, sc["W"])))
            cv.yview_moveto(max(0, (cy - cv.winfo_height() / 2) / max(1, sc["H"])))
        self._highlight()
        self._find_overlay()

    def _highlight(self):
        cv = self.canvas
        if not self.layout:
            return
        cv.itemconfigure("shape", width=1)
        cv.itemconfigure("edge", width=1)
        sn = getattr(self, "_node_of", {}).get(self.selected)
        if not sn or sn not in self.layout["nodes"]:
            return
        pairs = [(a, b) for a, b, _k in self.layout["edges"]]
        up = X.descendants(pairs, sn, below=False)
        down = X.descendants(pairs, sn, below=True)
        for n in up | down:
            cv.itemconfigure(f"n:{n}&&shape", width=2)
        cv.itemconfigure(f"n:{sn}&&shape", width=4)
        for a, b in pairs:
            if (a in up or a == sn) and (b in up or b == sn) or (a in down or a == sn) and (b in down or b == sn):
                cv.itemconfigure(f"e:{a}:{b}", width=2)

    def _canvas_click(self, ev):
        item = self.canvas.find_closest(self.canvas.canvasx(ev.x), self.canvas.canvasy(ev.y), halo=2)
        for t in self.canvas.gettags(item[0]) if item else ():
            if t.startswith("n:") and self.layout and t[2:] in self.layout["members"]:
                self._select(self.layout["members"][t[2:]][0])
                return

    def _node_at(self, ev):
        item = self.canvas.find_closest(self.canvas.canvasx(ev.x), self.canvas.canvasy(ev.y), halo=2)
        for t in self.canvas.gettags(item[0]) if item else ():
            if t.startswith("n:") and self.layout and t[2:] in self.layout["members"]:
                return self.layout["members"][t[2:]][0]
        return None

    def _canvas_double(self, ev):
        lid = self._node_at(ev)
        if lid:
            self._select(lid)
            self._open_record(lid)

    def _canvas_right(self, ev):
        lid = self._node_at(ev)
        if lid:
            self._select(lid)
            self.edit_menu.tk_popup(ev.x_root, ev.y_root)

    def _open_record(self, lid):
        """The toolkit's own record window for the locus (all its fields, plan and photo, classification)."""
        if not lid:
            messagebox.showinfo("Excavation Analysis Suite", "Click a locus first (double-click opens it).", parent=self.window)
            return
        idx = X._rows_of(self.rows, S.norm_id(lid))
        try:
            from ui.row_detail_dialog import RowDetailDialog
            RowDetailDialog(self.app.root, self.app, self.rows, idx[0])
            return
        except Exception:
            pass
        top = tk.Toplevel(self.window)
        top.title(f"Locus {lid}")
        t = tk.Text(top, wrap=tk.WORD, width=70, height=28, bg=self.col["panel"], fg=self.col["fg"], font=("TkFixedFont", 10))
        t.insert("1.0", X.context_sheet(self.rows, lid))
        t.configure(state=tk.DISABLED)
        t.pack(fill=tk.BOTH, expand=True)

    def _set_zoom(self, z):
        self.zoom = max(0.08, min(3.0, z))
        self._draw_matrix()

    def _fit(self):
        if not self.layout:
            return
        self.window.update_idletasks()
        sc = self._scene(1.0)
        self._set_zoom(min(self.canvas.winfo_width() / sc["W"], self.canvas.winfo_height() / sc["H"], 1.0))

    # ------------------------------------------------------------ editing (written into the table, undoable with Edit → Undo)
    def _merge(self, pairs):
        merged = {}
        for i, u in pairs:
            merged.setdefault(i, {}).update(u)
        return sorted(merged.items())

    def _apply(self, label, pairs):
        pairs = self._merge(pairs)
        if not pairs:
            self.status.set("Nothing to change")
            return False
        hub = getattr(self.app, "data_hub", None)
        try:
            if hub is not None and hasattr(hub, "operation") and hasattr(hub, "_do_cells"):
                with hub.operation(label):
                    hub._do_cells(pairs)
                hub.mark_unsaved()
                hub._notify("update", pairs[0][0])
            else:
                for i, u in pairs:
                    self.rows[i].update(u)
        except Exception as e:
            messagebox.showerror("Excavation Analysis Suite", f"Could not change the table: {e}", parent=self.window)
            return False
        self.refresh(keep=True)
        self.status.set(f"{label}: {len(pairs)} table row(s) changed. Edit > Undo in the main window reverts it.")
        return True

    def _need_selected(self):
        if not self.selected:
            messagebox.showinfo("Excavation Analysis Suite", "Click a locus first (Loci or Matrix tab).", parent=self.window)
            return False
        return True

    def _ask_locus(self, title, prompt):
        v = simpledialog.askstring(title, prompt, parent=self.window)
        if v is None:
            return None
        v = S.norm_id(v)
        if v not in self.loci_ids:
            messagebox.showerror(title, f"Locus {v or '(empty)'} is not in the table.", parent=self.window)
            return None
        return v

    def _edit_rel(self, mode):
        if not self._need_selected():
            return
        sel = self.selected
        other = self._ask_locus("Relation", f"Locus {sel}: which other locus? (number as in the table)")
        if not other:
            return
        try:
            if mode == "remove" or mode == "flip":
                ed = X.edges(self.rows)
                pairs = []
                found = None
                for a, b in ((sel, other), (other, sel)):
                    if (a, b) in ed:
                        found = (a, b, ed[(a, b)])
                    for k in ("above", "cuts"):
                        pairs += X.relation_edit(self.rows, a, b, k, add=False)
                if mode == "flip":
                    if not found:
                        messagebox.showinfo("Relation", f"No relation recorded between {sel} and {other}.", parent=self.window)
                        return
                    pairs += X.relation_edit(self.rows, found[1], found[0], found[2], add=True)
                    self._apply(f"Flip relation {sel}/{other}", pairs)
                else:
                    self._apply(f"Remove relation {sel}/{other}", pairs)
                return
            later, earlier, kind = {"later": (sel, other, "above"), "earlier": (other, sel, "above"),
                                    "cuts": (sel, other, "cuts"), "cutby": (other, sel, "cuts")}[mode]
            if X.would_loop(self.rows, later, earlier) and not messagebox.askyesno(
                    "Loop", f"{earlier} is already recorded as later than {later}, so this makes a loop. Record it anyway?", parent=self.window):
                return
            self._apply(f"Locus {later} {'cuts' if kind == 'cuts' else 'is above'} {earlier}", X.relation_edit(self.rows, later, earlier, kind))
        except ValueError as e:
            messagebox.showerror("Relation", str(e), parent=self.window)

    def _edit_link(self, col, add):
        if not self._need_selected():
            return
        other = self._ask_locus("Link", f"Locus {self.selected}: which other locus?")
        if not other:
            return
        try:
            if add:
                self._apply(f"Locus {self.selected} {col} {other}", X.link_edit(self.rows, self.selected, other, col))
            else:
                self._apply(f"Remove link {self.selected}/{other}", X.link_edit(self.rows, self.selected, other, "equal_to", False)
                            + X.link_edit(self.rows, self.selected, other, "contemporary_with", False))
        except ValueError as e:
            messagebox.showerror("Link", str(e), parent=self.window)

    def _edit_col(self, col, prompt):
        if not self._need_selected():
            return
        cur = self._reg_by.get(self.selected, {}).get("phase" if col == "phase" else "", "") if hasattr(self, "_reg_by") else ""
        v = simpledialog.askstring("Edit", prompt.format(self.selected), initialvalue=cur, parent=self.window)
        if v is None:
            return
        self._apply(f"Set {col} of locus {self.selected}", X.set_columns(self.rows, [self.selected], col, v.strip()))

    # ------------------------------------------------------------ phases
    def _fill_phases(self):
        tv = self.phase_tv
        tv.delete(*tv.get_children())
        count = {}
        for r in self.reg:
            count[r["phase"]] = count.get(r["phase"], 0) + 1
        for i, p in enumerate(self.phase_order, 1):
            s, e = self.phase_dates.get(p, ("", ""))
            tv.insert("", tk.END, iid=p, values=(i, p, s, e, count.get(p, 0)))
        self._fill_graph()
        self.window.after_idle(self._find_tabs)

    def _move_phase(self, d):
        sel = self.phase_tv.selection()
        if not sel:
            return
        p = sel[0]
        i = self.phase_order.index(p)
        j = i + d
        if 0 <= j < len(self.phase_order):
            self.phase_order[i], self.phase_order[j] = self.phase_order[j], self.phase_order[i]
            self._fill_phases()
            self.phase_tv.selection_set(p)

    def _edit_dates(self, _e=None):
        sel = self.phase_tv.selection()
        if not sel:
            return
        p = sel[0]
        cur = self.phase_dates.get(p, ("", ""))
        s = simpledialog.askstring("Phase dates", f"Phase {p}: start year (BCE negative)", initialvalue=cur[0], parent=self.window)
        if s is None:
            return
        e = simpledialog.askstring("Phase dates", f"Phase {p}: end year (BCE negative)", initialvalue=cur[1], parent=self.window)
        if e is None:
            return
        try:
            a, b = float(s), float(e)
        except ValueError:
            messagebox.showerror("Phase dates", "Both must be numbers, e.g. -800 and -600.", parent=self.window)
            return
        if a > b:
            messagebox.showerror("Phase dates", "The start year must not be later than the end year.", parent=self.window)
            return
        self.phase_dates[p] = (int(a) if a == int(a) else a, int(b) if b == int(b) else b)
        self._fill_phases()

    def _store_phases(self):
        if not self._need_data():
            return
        self._apply("Save phase order and dates", X.phase_store(self.rows, self.phase_order, self.phase_dates))

    def _fill_graph(self):
        tv = self.phase_graph_tv
        tv.delete(*tv.get_children())
        for g in X.phase_graph(self.rows, self.phase_order):
            tv.insert("", tk.END, values=(g["later"], g["earlier"], g["count"],
                                          "yes" if g["consistent"] else "NO - contradicts the order" if g["consistent"] is False else "order not set"))

    def _clear_dates(self):
        self.phase_dates.clear()
        self._fill_phases()

    def _phase_results(self):
        return X.phase_checks(self.rows, self.phase_order, self.phase_dates)

    def _run_phase_check(self):
        if not self._need_data():
            return
        res = self._phase_results()
        tv = self.phase_res
        tv.delete(*tv.get_children())
        for i, c in enumerate(res):
            tv.insert("", tk.END, iid=str(i), values=(c["kind"], c["upper"], c["lower"], c["detail"]))
        self._find_tabs()
        self.status.set(f"Phasing check: {len(res)} conflict(s) with the recorded sequence" if res else
                        "Phasing check: no conflict between the phase order and the recorded sequence")
        self._fill_checks()

    # ------------------------------------------------------------ finds
    def _match_names(self):
        """Offer to write the card locus name (#646) into specimen rows that say 646. Nothing else is changed."""
        if not self._need_data():
            return
        sug = X.locus_suggestions(self.rows)
        if not sug:
            self.status.set("Locus names: every specimen locus with no card already matches nothing further to suggest")
            return
        txt = "\n".join(f"  {a}  ->  {b}" for a, b in sorted(sug.items(), key=lambda kv: X.natkey(kv[0])))
        n = len(X.locus_rename(self.rows, sug))
        from tkinter import messagebox
        if not messagebox.askyesno("Match locus names", f"{n} specimen row(s) name a locus that has no card, but the same number "
                                   f"exists on the cards with a prefix:\n\n{txt}\n\nOnly the locus column of those rows is changed "
                                   "(Edit > Undo reverts it). Rows whose number matches nothing are left alone. Continue?", parent=self.window):
            return
        self._apply("Match specimen locus names to cards", X.locus_rename(self.rows, sug))

    def _fill_finds(self):
        if not self.reg:
            return
        if self.metric_var.get() == "specimens":
            sp = X.specimen_splits(self.rows) or ["taxon"]
            self.split_cb.configure(values=sp)
            if self.split_var.get() not in sp:
                self.split_var.set(sp[0])
            cols, table = X.specimens_table(self.rows, self.by_var.get(), self.split_var.get())
        else:
            cols, table = X.finds_table(self.rows, self.by_var.get(), self.metric_var.get())
        self.finds_note.set("Specimens are counted as recorded rows: this is not NISP or MNI. Taxon names are shown as written; spelling variants are not merged."
                            if self.metric_var.get() == "specimens" else "")
        pct = self.show_var.get().startswith("%")
        tv = self.finds_tv
        tv.delete(*tv.get_children())
        names = [self.by_var.get()] + cols + ["total"]
        tv.configure(columns=names)
        for n in names:
            tv.heading(n, text=n)
            tv.column(n, width=110 if n == names[0] else 90, anchor=tk.W if n == names[0] else tk.E, stretch=True)
        data = []
        for g, cell, tot in table:
            vals = [round(100.0 * cell.get(c, 0) / tot, 1) if pct and tot else cell.get(c, 0) for c in cols]
            data.append([g] + vals + [tot])
            tv.insert("", tk.END, values=data[-1])
        self._finds_cache = (names, data)
        self.window.after_idle(self._find_tabs)
        self._chart = (cols, [(g, [cell.get(c, 0) for c in cols], tot) for g, cell, tot in table])
        self._draw_chart()

    def _draw_chart(self):
        cv = self.finds_chart
        cv.delete("all")
        if not getattr(self, "_chart", None):
            return
        cols, data = self._chart
        data = data[:40]
        if not data or not cols:
            return
        pct = self.show_var.get().startswith("%")
        W, H = max(300, cv.winfo_width()), max(120, cv.winfo_height())
        left, right = 110, 150
        top = 6
        bh = max(6, min(20, (H - top) // len(data) - 3))
        mx = 100.0 if pct else max((t for _g, _v, t in data), default=1) or 1
        fg = self.col["fg"]
        for i, (g, vals, tot) in enumerate(data):
            y = top + i * (bh + 3)
            cv.create_text(left - 6, y + bh / 2, text=(g or "(none)")[:16], anchor=tk.E, fill=fg, font=("TkDefaultFont", 8))
            x = left
            for j, v in enumerate(vals):
                if not v:
                    continue
                wd = (W - left - right) * ((100.0 * v / tot) if pct else v) / mx
                cv.create_rectangle(x, y, x + wd, y + bh, fill=PALETTE[j % len(PALETTE)], outline="")
                x += wd
        for j, c in enumerate(cols[:12]):
            y = top + j * 15
            cv.create_rectangle(W - right + 12, y, W - right + 22, y + 10, fill=PALETTE[j % len(PALETTE)], outline="")
            cv.create_text(W - right + 28, y + 5, text=c[:16], anchor=tk.W, fill=fg, font=("TkDefaultFont", 8))

    def _save_finds(self):
        if not getattr(self, "_finds_cache", None):
            return
        self._save_csv("finds_table.csv", self._finds_cache[0], self._finds_cache[1])

    # ------------------------------------------------------------ checks
    def _all_checks(self):
        out = [(q["check"], q["locus"], q["detail"]) for q in X.quality(self.rows)]
        out += [(c["kind"], c["upper"], c["detail"]) for c in self._phase_results()]
        return out

    def _fill_checks(self):
        if not self.reg:
            return
        allc = self._all_checks()
        kinds = ["(all)"] + sorted({c[0] for c in allc})
        self.check_cb["values"] = [f"{k}" for k in kinds]
        if self.check_filter.get() not in kinds:
            self.check_filter.set("(all)")
        tv = self.checks_tv
        tv.delete(*tv.get_children())
        want = self.check_filter.get()
        q = getattr(self, "_find_text", "")
        shown = [c for c in allc if (want == "(all)" or c[0] == want) and (not q or q in " ".join(str(x) for x in c).lower())]
        for i, c in enumerate(shown):
            tv.insert("", tk.END, iid=str(i), values=c)
        self._checks_shown = shown

    def _save_checks(self):
        if getattr(self, "_checks_shown", None) is not None:
            self._save_csv("recording_checks.csv", ["check", "locus", "detail"], self._checks_shown)

    # ------------------------------------------------------------ export
    def _save_csv(self, name, header, rows):
        path = filedialog.asksaveasfilename(parent=self.window, initialfile=name, defaultextension=".csv", filetypes=[("CSV", "*.csv")])
        if not path:
            return
        with open(path, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(header)
            w.writerows(rows)
        self.status.set(f"Saved {path}")

    def _save_text(self, name, text, ext=".txt", kind="Text"):
        path = filedialog.asksaveasfilename(parent=self.window, initialfile=name, defaultextension=ext, filetypes=[(kind, "*" + ext)])
        if not path:
            return
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        self.status.set(f"Saved {path}")

    def _exp_register(self):
        if self._need_data():
            keys = ["locus", "type", "subtype", "unit", "phase", "area", "square", "baskets", "sherds", "level_high", "level_low",
                    "opened", "closed", "later_than", "earlier_than", "group", "level", "position", "check", "diversity"]
            self._save_csv("loci_register.csv", keys, [[r[k] if r[k] is not None else "" for k in keys] for r in self.reg])

    def _exp_text(self, fn, name):
        if self._need_data():
            self._save_text(name, fn(self.rows), ".csv", "CSV")

    def _exp_sheets(self):
        if self._need_data():
            self._save_text("context_sheets.txt", ("\n\n" + "=" * 60 + "\n\n").join(X.context_sheet(self.rows, r["locus"]) for r in self.reg))

    def _exp_svg(self):
        if not self.layout:
            messagebox.showinfo("Export", "Draw a matrix first (Matrix tab).", parent=self.window)
            return
        sc = self._scene(1.0)
        W, H = sc["W"], sc["H"]
        o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W:.0f}" height="{H:.0f}" viewBox="0 0 {W:.0f} {H:.0f}" font-family="sans-serif" font-size="10">',
             '<rect width="100%" height="100%" fill="white"/>']
        for x0, y0, x1, y1, ph, shade in sc["bands"]:
            o.append(f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{x1 - x0:.1f}" height="{y1 - y0:.1f}" fill="{"#eeeeee" if shade else "#f8f8f8"}" stroke="#bbb" stroke-dasharray="2,4"/>')
            o.append(f'<text x="{x0 + 4:.1f}" y="{y0 + 12:.1f}" fill="#777">phase {ph}</text>')
        for x1, y1, x2, y2, kind, a, b in sc["edges"]:
            dash = ' stroke-dasharray="4,3"' if kind == "cuts" else ""
            o.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="#555"{dash}/>')
        w, h = sc["w"], sc["h"]
        for n, cx, cy, _w, _h, fill, cut, text in sc["nodes"]:
            if cut:
                o.append(f'<ellipse cx="{cx:.1f}" cy="{cy:.1f}" rx="{w / 2}" ry="{h / 2}" fill="{fill}" stroke="#222"/>')
            else:
                o.append(f'<rect x="{cx - w / 2:.1f}" y="{cy - h / 2:.1f}" width="{w}" height="{h}" fill="{fill}" stroke="#222"/>')
            o.append(f'<text x="{cx:.1f}" y="{cy + 3.5:.1f}" text-anchor="middle" fill="{_text_on(fill)}">{text.replace("&", "&amp;").replace("<", "&lt;")}</text>')
        for i, (c, k) in enumerate(sc["legend"]):
            y0 = sc["ylegend"] + i * 16
            o.append(f'<rect x="{sc["pad"]}" y="{y0:.1f}" width="10" height="10" fill="{c}"/><text x="{sc["pad"] + 16}" y="{y0 + 9:.1f}">{k}</text>')
        o.append("</svg>")
        self._save_text("harris_matrix.svg", "\n".join(o), ".svg", "SVG")

    def _exp_png(self):
        if not self.layout:
            messagebox.showinfo("Export", "Draw a matrix first (Matrix tab).", parent=self.window)
            return
        try:
            from PIL import Image, ImageDraw
        except ImportError:
            messagebox.showinfo("Export", "PNG needs the Pillow package; the SVG export works without it.", parent=self.window)
            return
        path = filedialog.asksaveasfilename(parent=self.window, initialfile="harris_matrix.png", defaultextension=".png", filetypes=[("PNG", "*.png")])
        if not path:
            return
        sc = self._scene(1.0)
        img = Image.new("RGB", (int(sc["W"]) + 1, int(sc["H"]) + 1), "white")
        d = ImageDraw.Draw(img)
        for x0, y0, x1, y1, ph, shade in sc["bands"]:
            d.rectangle([x0, y0, x1, y1], fill="#eeeeee" if shade else "#f8f8f8", outline="#bbbbbb")
            d.text((x0 + 4, y0 + 3), f"phase {ph}", fill="#777777")
        for x1, y1, x2, y2, kind, a, b in sc["edges"]:
            d.line([x1, y1, x2, y2], fill="#555555")
        w, h = sc["w"], sc["h"]
        for n, cx, cy, _w, _h, fill, cut, text in sc["nodes"]:
            box = [cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2]
            (d.ellipse if cut else d.rectangle)(box, fill=fill, outline="#222222")
            d.text((cx - 3 * len(text), cy - 5), text, fill=_text_on(fill))
        for i, (c, k) in enumerate(sc["legend"]):
            y0 = sc["ylegend"] + i * 16
            d.rectangle([sc["pad"], y0, sc["pad"] + 10, y0 + 10], fill=c)
            d.text((sc["pad"] + 16, y0), k, fill="black")
        img.save(path)
        self.status.set(f"Saved {path}")


Plugin = ExcavationAnalysisSuitePlugin


def register_plugin(parent_app):
    return ExcavationAnalysisSuitePlugin(parent_app)
