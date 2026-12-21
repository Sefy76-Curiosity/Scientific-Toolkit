"""A small 'Loading ...' notice with an hourglass for tools that take a while to open on large tables.

run(root, text, fn): shows the notice, sets the busy cursor, runs fn, removes the notice (also when fn fails).
tick(): code that runs for long inside fn calls this between its steps; it turns the hourglass and repaints, so the
notice keeps moving. Tk cannot repaint while a step itself is running, so the hourglass moves from step to step."""
import tkinter as tk
from tkinter import ttk

_FRAMES = ("\u231b", "\u23f3")          # hourglass not flowing / flowing
_cur = {"win": None, "label": None, "n": 0, "text": ""}


def _show(root, text):
    win = tk.Toplevel(root)
    win.overrideredirect(True)
    try:
        win.attributes("-topmost", True)
    except Exception:
        pass
    frame = ttk.Frame(win, padding=(18, 12), relief="solid", borderwidth=1)
    frame.pack()
    lab = ttk.Label(frame, text=_FRAMES[0] + "  " + text + " ...", font=("TkDefaultFont", 11, "bold"))
    lab.pack()
    ttk.Label(frame, text="Large tables can take a little while.").pack(pady=(4, 0))
    win.update_idletasks()
    w, h = win.winfo_reqwidth(), win.winfo_reqheight()
    try:
        x = root.winfo_rootx() + (root.winfo_width() - w) // 2
        y = root.winfo_rooty() + (root.winfo_height() - h) // 3
    except Exception:
        x = y = 100
    win.geometry("+%d+%d" % (max(0, x), max(0, y)))
    win.update()
    _cur.update(win=win, label=lab, n=0, text=text)


def tick():
    lab = _cur.get("label")
    if lab is None:
        return
    try:
        _cur["n"] += 1
        lab.configure(text=_FRAMES[_cur["n"] % 2] + "  " + _cur["text"] + " ...")
        _cur["win"].update()
    except Exception:
        pass


def run(root, text, fn, *args, **kw):
    try:
        old = root.cget("cursor")
        root.configure(cursor="watch")
    except Exception:
        old = None
    shown = False
    try:
        if _cur["win"] is None:
            _show(root, text)
            shown = True
    except Exception:
        pass
    try:
        return fn(*args, **kw)
    finally:
        if shown:
            try:
                _cur["win"].destroy()
            except Exception:
                pass
            _cur.update(win=None, label=None)
        if old is not None:
            try:
                root.configure(cursor=old)
            except Exception:
                pass
