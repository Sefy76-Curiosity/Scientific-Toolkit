"""
Column auto-fit for ttk.Treeview tables.

* Width of each column = what its header and its longest cells really need,
  measured with the table's own font (not guessed from character counts).
* When the table is wider than that, the spare space is shared out between
  the columns, so the table always fills the window; when the window shrinks
  the columns go back to their natural width and the horizontal scrollbar
  takes over.
* A column the user drags to a new width keeps that width (it is never
  auto-changed again) until reset() is called ("Reset Columns" button).

Usage:
    fitter = ColumnFitter(tree)          # once, after the tree is created
    ...fill the tree...
    fitter.fit()                         # measure + apply
    fitter.reset()                       # forget manual widths and refit
"""
import heapq
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk


class ColumnFitter:
    def __init__(self, tree, min_width=56, max_width=340, pad=26,
                 sample_rows=400, fixed=None, stretch=True, header_pad=34):
        self.tree = tree
        self.min_width = min_width
        self.max_width = max_width
        self.pad = pad
        self.header_pad = header_pad      # room for the sort arrow
        self.sample_rows = sample_rows
        self.stretch = stretch
        self.fixed = dict(fixed or {"☐": 30})   # column -> fixed width
        self.natural = {}                  # content-based widths
        self.user = {}                     # widths set by dragging
        self._applied = {}
        self._sep_press = False
        self._after = None

        tree.bind("<ButtonPress-1>", self._on_press, add="+")
        tree.bind("<ButtonRelease-1>", self._on_release, add="+")
        tree.bind("<Configure>", self._on_configure, add="+")

    # ------------------------------------------------------------ fonts
    def _font(self, suffix=""):
        try:
            style = self.tree.cget("style") or "Treeview"
            name = style + suffix
            f = ttk.Style(self.tree).lookup(name, "font")
            if not f and suffix:
                f = ttk.Style(self.tree).lookup("Treeview" + suffix, "font")
            return tkfont.Font(root=self.tree, font=f or "TkDefaultFont")
        except tk.TclError:
            return tkfont.Font(root=self.tree, font="TkDefaultFont")

    # -------------------------------------------------------------- fit
    def fit(self, columns=None):
        """Measure content and apply widths (manual widths are kept)."""
        tree = self.tree
        try:
            cols = list(columns or tree["columns"])
        except tk.TclError:
            return
        body, head = self._font(), self._font(".Heading")

        items = tree.get_children()[: self.sample_rows]
        rows = [tree.item(i, "values") for i in items]

        for idx, col in enumerate(cols):
            if col in self.fixed:
                self.natural[col] = self.fixed[col]
                continue
            title = str(tree.heading(col, "text") or col)
            need = head.measure(title) + self.header_pad
            texts = [str(r[idx]) for r in rows
                     if idx < len(r) and r[idx] not in ("", None)]
            if texts:
                longest = heapq.nlargest(4, texts, key=len)
                need = max(need, max(body.measure(t) for t in longest) + self.pad)
            self.natural[col] = max(self.min_width, min(self.max_width, need))
        self.reflow()

    def reflow(self):
        """Re-apply widths; share out spare room when the table is wider."""
        tree = self.tree
        try:
            cols = list(tree["columns"])
            avail = tree.winfo_width() - 4
        except tk.TclError:
            return
        if not cols:
            return
        widths = {}
        for c in cols:
            if c in self.fixed:
                widths[c] = self.fixed[c]
            elif c in self.user:
                widths[c] = self.user[c]
            else:
                widths[c] = self.natural.get(c) or int(tree.column(c, "width"))

        extra = avail - sum(widths.values())
        if self.stretch and extra > 0 and avail > 100:
            flex = [c for c in cols if c not in self.fixed and c not in self.user]
            base = sum(widths[c] for c in flex)
            if base > 0:
                for c in flex:
                    widths[c] += int(extra * widths[c] / base)

        for c in cols:
            w = int(widths[c])
            try:
                tree.column(c, width=w, minwidth=30 if c in self.fixed else 40,
                            stretch=False)
            except tk.TclError:
                continue
            self._applied[c] = w

    def reset(self):
        """Forget manually dragged widths and fit again."""
        self.user.clear()
        self.fit()

    # --------------------------------------------------------- events
    def _on_press(self, event):
        try:
            self._sep_press = (self.tree.identify_region(event.x, event.y) == "separator")
        except tk.TclError:
            self._sep_press = False

    def _on_release(self, _event):
        if not self._sep_press:
            return
        self._sep_press = False
        self.tree.after_idle(self._remember_manual_widths)

    def _remember_manual_widths(self):
        try:
            cols = list(self.tree["columns"])
        except tk.TclError:
            return
        for c in cols:
            if c in self.fixed:
                continue
            try:
                w = int(self.tree.column(c, "width"))
            except tk.TclError:
                continue
            if abs(w - self._applied.get(c, w)) > 1:
                self.user[c] = w
            self._applied[c] = w
        self.reflow()

    def _on_configure(self, _event):
        if self._after:
            try:
                self.tree.after_cancel(self._after)
            except (tk.TclError, ValueError):
                pass
        self._after = self.tree.after(120, self.reflow)
