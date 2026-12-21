"""One sample, two views, reachable from each other: "Row details" (notes, pictures, every field) and
"Classifications" (what every scheme said). A strip at the top of both windows switches between them; the window is
replaced in the same place on the screen and the same sample stays open, so it does not matter which one a
double-click opened first."""
import tkinter as tk

import ttkbootstrap as ttk
from ttkbootstrap.constants import *

ROW, CLASS = "row", "class"


def classification_available(app):
    """The all-schemes view needs a Run All Schemes result."""
    right = getattr(app, "right", None)
    return bool(right is not None and getattr(right, "all_mode", False) and getattr(right, "all_results", None))


def _plain(name):
    """Scheme name without its icon and bracketed reference: '🧱 Stratigraphic Position (Harris matrix)' -> 'Stratigraphic Position'."""
    import re
    return re.sub(r"^[^\w]+", "", str(name).split(" (")[0]).strip()


def summary_items(app, index):
    """(button text, [one line per result]) for this row. Lines are what the pull-up menu lists, one per row."""
    right = getattr(app, "right", None)
    if right is None:
        return "", []
    from ui.row_detail_dialog import _is_no_result
    try:
        if classification_available(app):
            res = right.all_results[index] or []
            hit = [(str(r[0]), str(r[1]), r[2] if len(r) > 2 else None) for r in res if not _is_no_result(str(r[1]))]
            if not hit:
                return f"🏷️ No result ({len(res)} run)", []
            lines = []
            for n, c, conf in hit:
                try:
                    lines.append(f"{_plain(n)}:  {c}  ({float(conf) * 100:.0f}%)")
                except (TypeError, ValueError):
                    lines.append(f"{_plain(n)}:  {c}")
            return f"🏷️ {len(hit)} result{'s' if len(hit) != 1 else ''}  ▴", lines
        cr = getattr(right, "classification_results", None)
        one = cr[index] if cr and index < len(cr) else None
        if one and not _is_no_result(one.get("classification", "")):
            return "🏷️ 1 result  ▴", [f"{one.get('classification')}  (confidence {one.get('confidence', '')})"]
    except Exception:
        pass
    return "🏷️ Not classified yet", []


def summary_text(app, index):
    """Kept for callers/tests: the whole summary as one string ('' when nothing has been run)."""
    label, lines = summary_items(app, index)
    return label if not lines else label.replace("  ▴", "") + ": " + "   ·   ".join(lines)


def _pull_up(btn, dialog, strip):
    """Pop a menu with one result per row, opening upwards from the button (the button sits at the window's bottom)."""
    lines = getattr(strip, "lines", [])
    if not lines:
        return
    m = tk.Menu(btn, tearoff=0, font=("TkDefaultFont", 11))
    try:
        c = ttk.Style.get_instance().colors
        m.configure(bg=c.get("dark"), fg=c.get("light"), activebackground=c.get("info"), activeforeground=c.get("selectfg"), bd=1)
    except Exception:
        pass
    for ln in lines:
        m.add_command(label="  " + ln, command=(lambda: switch(dialog, CLASS)) if classification_available(dialog.app) else None)
    m.update_idletasks()
    x = btn.winfo_rootx()
    y = max(0, btn.winfo_rooty() - m.winfo_reqheight())
    try:
        m.tk_popup(x, y)
    finally:
        m.grab_release()


def build_strip(parent, dialog, current):
    """The switch strip. `dialog` is the window that owns it (RowDetailDialog or AllSchemesDetailDialog)."""
    app = dialog.app
    strip = ttk.Frame(parent)
    row_btn = ttk.Button(strip, text="📋 Row details", width=16,
                         bootstyle="info" if current == ROW else "info-outline",
                         command=lambda: switch(dialog, ROW) if current != ROW else None)
    cls_btn = ttk.Button(strip, text="🏷️ Classifications", width=18,
                         bootstyle="info" if current == CLASS else "info-outline",
                         command=lambda: switch(dialog, CLASS) if current != CLASS else None)
    first, second = (cls_btn, row_btn) if getattr(dialog, "origin", ROW) == CLASS else (row_btn, cls_btn)
    first.pack(side=LEFT)                      # the view the user opened first is the first tab, whichever window it is
    second.pack(side=LEFT, padx=(4, 0))
    if current == ROW and not classification_available(app):
        cls_btn.configure(state=DISABLED)
    strip.cls_btn = cls_btn
    if current == ROW:
        strip.lines = []
        strip.summary = ttk.Button(strip, text="", bootstyle="light-outline", command=lambda: _pull_up(strip.summary, dialog, strip))
        strip.summary.pack(side=LEFT, padx=(12, 0))
    return strip


def refresh_strip(strip, dialog, index):
    """Call when the sample changes (Previous / Next)."""
    summ = getattr(strip, "summary", None)
    if summ is not None:
        try:
            label, strip.lines = summary_items(dialog.app, index)
            summ.configure(text=label, state=NORMAL if strip.lines else DISABLED)
        except tk.TclError:
            pass


def switch(dialog, target):
    """Replace `dialog` by the other view on the same sample, at the same place on the screen."""
    app = dialog.app
    top = getattr(dialog, "win", None) or getattr(dialog, "window", None)
    index = getattr(dialog, "index", None)
    if index is None:
        index = dialog.current_index
    samples = dialog.samples
    try:
        geo = top.geometry()                    # 'WxH+X+Y'
    except tk.TclError:
        geo = ""
    if target == CLASS:
        if not classification_available(app):
            return
        right = app.right
        from ui.all_schemes_detail_dialog import AllSchemesDetailDialog
        try:
            top.destroy()
        except tk.TclError:
            pass
        new = AllSchemesDetailDialog(app.root, app, samples, right.all_results, index, right.all_schemes_list,
                                     all_derived=getattr(right, "all_derived_fields", None),
                                     origin=getattr(dialog, "origin", ROW))
        new_top = new.window
    else:
        from ui.row_detail_dialog import RowDetailDialog
        try:
            top.destroy()
        except tk.TclError:
            pass
        new = RowDetailDialog(app.root, app, samples, index, origin=getattr(dialog, "origin", CLASS))
        new_top = new.win
    if geo and "+" in geo:
        try:
            new_top.geometry("+" + geo.split("+", 1)[1].replace("+", "+", 1))   # keep the position, not the size
        except tk.TclError:
            pass
