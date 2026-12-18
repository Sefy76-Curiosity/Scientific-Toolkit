"""
Shared scrolling behaviour for the field-specific right panels.

Problems this fixes (all panels shared the same code):
  * the scroll canvas was a plain tk.Canvas, so wherever the content did not fill it the window
    showed Tk's default light-grey instead of the toolkit's theme colour;
  * the content could be dragged/scrolled up and down even when it fitted completely, leaving a
    grey gap above or below it;
  * the mouse-wheel handler was bound to the whole application.

install(canvas, inner) gives the panel:
  * the theme background on the canvas;
  * an inner frame that is always at least as tall as the visible area (so its themed background
    fills the rest);
  * scrolling only when the content is taller than the visible area, and only while the pointer
    is over the panel.
"""
import tkinter as tk
from tkinter import ttk


def theme_background(widget=None, style="TFrame"):
    """Background colour of the current theme for a ttk frame ('' if it cannot be read)."""
    try:
        return ttk.Style().lookup(style, "background") or ""
    except Exception:
        return ""


def make_canvas(parent, **kw):
    bg = theme_background(parent)
    if bg:
        kw.setdefault("bg", bg)
    kw.setdefault("borderwidth", 0)
    kw.setdefault("highlightthickness", 0)
    return tk.Canvas(parent, **kw)


def install(canvas, inner):
    """Call once after canvas.create_window(..., window=inner). Replaces the panel's own
    <Configure> and mouse-wheel bindings."""
    try:
        win = canvas.find_all()[0]
    except Exception:
        return
    bg = theme_background(canvas)
    if bg:
        try:
            canvas.configure(bg=bg)
        except Exception:
            pass

    def _fits():
        return inner.winfo_reqheight() <= max(1, canvas.winfo_height())

    def _update(_e=None):
        try:
            vw, vh = canvas.winfo_width(), canvas.winfo_height()
            if vw <= 1 or vh <= 1:
                return
            region_h = max(inner.winfo_reqheight(), vh)
            canvas.itemconfig(win, width=vw, height=region_h)
            canvas.configure(scrollregion=(0, 0, vw, region_h))
            if _fits():
                canvas.yview_moveto(0)
        except tk.TclError:
            pass

    inner.bind("<Configure>", _update)
    canvas.bind("<Configure>", _update)

    _REGISTRY.append((canvas, inner))
    for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
        canvas.bind_all(seq, _global_wheel)     # replaces the panels' old application-wide handlers
    canvas.after(50, _update)


_REGISTRY = []


def _global_wheel(event):
    """One mouse-wheel handler for every field panel: scrolls only the panel under the pointer,
    and only when its content is taller than the visible area."""
    for canvas, inner in list(_REGISTRY):
        try:
            if not canvas.winfo_exists():
                _REGISTRY.remove((canvas, inner))
                continue
            if not canvas.winfo_viewable():
                continue
            x, y = canvas.winfo_pointerxy()
            x0, y0 = canvas.winfo_rootx(), canvas.winfo_rooty()
            if not (x0 <= x < x0 + canvas.winfo_width() and y0 <= y < y0 + canvas.winfo_height()):
                continue
            if inner.winfo_reqheight() <= canvas.winfo_height():
                return "break"           # content fits: it must not move
            up = getattr(event, "num", 0) == 4 or getattr(event, "delta", 0) > 0
            canvas.yview_scroll(-1 if up else 1, "units")
            return "break"
        except tk.TclError:
            try:
                _REGISTRY.remove((canvas, inner))
            except ValueError:
                pass
    return None
