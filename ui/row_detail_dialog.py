"""
Row detail dialog
=================
Opens on a double-click of a specimen/sample row in any field panel.
Shows the whole record: the full note text first (wrapped), then every column with its value,
then the classification results (when a scheme or "Run All Schemes" has been run).
Prev / Next (and the arrow keys) move through the samples.
"""
import tkinter as tk

try:
    from ui import theme_colors
except Exception:                       # never let theming stop a window from opening
    class theme_colors:                 # noqa: N801
        bg_kw = staticmethod(lambda widget: {})
        input_kw = staticmethod(lambda widget: {})
        startup_apply = staticmethod(lambda window: 0)
import ttkbootstrap as ttk
from ttkbootstrap.constants import *

_NOTE_KEYS = ('Notes', 'notes', 'Note', 'note', 'NOTES', 'Comments', 'comments', 'Remarks', 'remarks')
_EMPTY = ('', 'nan', 'none', 'null')


def split_record(sample):
    """-> (notes_text, notes_key, [(field, value_text), ...]) with empty cells left out of the list."""
    notes, nkey = '', None
    for k in _NOTE_KEYS:
        v = sample.get(k)
        if v is not None and str(v).strip().lower() not in _EMPTY:
            notes, nkey = str(v).strip(), k
            break
    fields = []
    for k, v in sample.items():
        if str(k).startswith('_'):
            continue
        if v is None or str(v).strip().lower() in _EMPTY:
            continue
        fields.append((str(k), str(v).strip()))
    return notes, nkey, fields


def result_lines(results):
    """results: list of (scheme_name, classification, confidence) -> (matched, unmatched) lists of text."""
    bad = ('UNCLASSIFIED', 'INVALID_SAMPLE', 'SCHEME_NOT_FOUND', '')
    hit, miss = [], []
    for r in results or []:
        try:
            name, cls, conf = r[0], str(r[1]), r[2]
        except Exception:
            continue
        try:
            ctxt = f"{float(conf):.0%}"
        except Exception:
            ctxt = str(conf)
        (miss if cls in bad else hit).append((name, cls, ctxt))
    return hit, miss


class RowDetailDialog:
    def __init__(self, parent, app, samples, index, title_icon="🔎"):
        self.app = app
        self.samples = samples
        self.index = max(0, min(index, len(samples) - 1))

        self.win = tk.Toplevel(parent)
        self.win.configure(**theme_colors.bg_kw(self.win))
        self.win.geometry("860x720")
        self.win.minsize(640, 480)
        try:
            self.win.transient(parent)
        except Exception:
            pass

        main = ttk.Frame(self.win, padding=10)
        main.pack(fill=BOTH, expand=True)

        head = ttk.Frame(main)
        head.pack(fill=X, pady=(0, 8))
        self.prev_btn = ttk.Button(head, text="◀ Previous", command=lambda: self.goto(self.index - 1),
                                   bootstyle="secondary")
        self.prev_btn.pack(side=LEFT)
        self.title_lbl = ttk.Label(head, text="", font=("TkDefaultFont", 14, "bold"), anchor=CENTER)
        self.title_lbl.pack(side=LEFT, expand=True, fill=X, padx=10)
        self.next_btn = ttk.Button(head, text="Next ▶", command=lambda: self.goto(self.index + 1),
                                   bootstyle="secondary")
        self.next_btn.pack(side=RIGHT)

        self.text = tk.Text(main, wrap=tk.WORD, font=("TkDefaultFont", 11), relief=tk.FLAT, bd=0,
                            padx=10, pady=8, cursor="arrow")
        try:
            colors = ttk.Style.get_instance().colors
            bg, fg = colors.get('dark'), colors.get('light')
            self.text.configure(bg=bg, fg=fg, insertbackground=fg)
            accent = colors.get('info')
        except Exception:
            fg, accent = "#dddddd", "#5bc0de"
        sb = ttk.Scrollbar(main, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=sb.set)
        bottom = ttk.Frame(main)
        bottom.pack(side=BOTTOM, fill=X, pady=(8, 0))
        self.all_btn = ttk.Button(bottom, text="All schemes detail…", command=self._open_all_schemes,
                                  bootstyle="info")
        self.all_btn.pack(side=LEFT)
        ttk.Button(bottom, text="Close", command=self.win.destroy, bootstyle="secondary").pack(side=RIGHT)
        sb.pack(side=RIGHT, fill=Y)
        self.text.pack(side=LEFT, fill=BOTH, expand=True)

        self.text.tag_configure("h", font=("TkDefaultFont", 12, "bold"), foreground=accent, spacing1=10, spacing3=4)
        self.text.tag_configure("k", font=("TkDefaultFont", 11, "bold"), foreground=accent)
        self.text.tag_configure("note", font=("TkDefaultFont", 12), lmargin1=6, lmargin2=6, spacing3=4)
        self.text.tag_configure("ok", foreground="#2ecc71")
        self.text.tag_configure("dim", foreground="#888888")

        self.win.bind("<Left>", lambda e: self.goto(self.index - 1))
        self.win.bind("<Right>", lambda e: self.goto(self.index + 1))
        self.win.bind("<Escape>", lambda e: self.win.destroy())
        self.show()
        try:
            self.win.focus_set()
        except Exception:
            pass

    # ------------------------------------------------------------------
    def _results_for(self, idx):
        """Classification results for one row, from Run-All or the single scheme run (may be None)."""
        right = getattr(self.app, 'right', None)
        if right is None:
            return None, None
        if getattr(right, 'all_mode', False) and getattr(right, 'all_results', None):
            try:
                res = right.all_results[idx]
            except Exception:
                res = None
            return ('all', res) if res else (None, None)
        cr = getattr(right, 'classification_results', None)
        try:
            one = cr[idx] if cr and idx < len(cr) else None
        except Exception:
            one = None
        return ('one', one) if one else (None, None)

    def goto(self, new_index):
        if 0 <= new_index < len(self.samples) and new_index != self.index:
            self.index = new_index
            self.show()

    def show(self):
        s = self.samples[self.index]
        sid = s.get('Sample_ID', f"Sample {self.index + 1}")
        self.win.title(f"Row detail: {sid}")
        self.title_lbl.configure(text=f"{sid}   ({self.index + 1} of {len(self.samples)})")
        self.prev_btn.configure(state=NORMAL if self.index > 0 else DISABLED)
        self.next_btn.configure(state=NORMAL if self.index < len(self.samples) - 1 else DISABLED)

        notes, nkey, fields = split_record(s)
        t = self.text
        t.configure(state=tk.NORMAL)
        t.delete("1.0", tk.END)

        t.insert(tk.END, "Notes\n", "h")
        if notes:
            t.insert(tk.END, notes + "\n", "note")
        else:
            t.insert(tk.END, "(no notes recorded for this specimen)\n", "dim")

        kind, res = self._results_for(self.index)
        t.insert(tk.END, "\nClassification\n", "h")
        if kind == 'all':
            hit, miss = result_lines(res)
            t.insert(tk.END, f"{len(hit)} scheme(s) matched, {len(miss)} did not.\n", "dim")
            for name, cls, conf in hit:
                t.insert(tk.END, f"  ✓ {name}: ", "k")
                t.insert(tk.END, f"{cls}  ({conf})\n")
            self.all_btn.configure(state=NORMAL)
        elif kind == 'one':
            t.insert(tk.END, f"  {res.get('classification', 'UNCLASSIFIED')}"
                             f"  (confidence {res.get('confidence', '')})\n")
            self.all_btn.configure(state=DISABLED)
        else:
            t.insert(tk.END, "Not classified yet. Run a scheme (or \"Run All Schemes\") to see results here.\n", "dim")
            self.all_btn.configure(state=DISABLED)

        shown = [(k, v) for k, v in fields if k != nkey]
        t.insert(tk.END, f"\nAll fields ({len(shown)} filled)\n", "h")
        for k, v in shown:
            t.insert(tk.END, f"{k}: ", "k")
            t.insert(tk.END, v + "\n")
        t.configure(state=tk.DISABLED)
        t.yview_moveto(0)

    def _open_all_schemes(self):
        right = getattr(self.app, 'right', None)
        try:
            from ui.all_schemes_detail_dialog import AllSchemesDetailDialog
            AllSchemesDetailDialog(self.app.root, self.app, self.samples, right.all_results,
                                   self.index, right.all_schemes_list)
        except Exception as e:
            from tkinter import messagebox
            messagebox.showerror("All schemes", str(e), parent=self.win)
