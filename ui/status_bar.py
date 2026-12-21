"""The bottom status line, drawn as a progress bar.

While a long job runs the whole line fills from the left, red -> amber -> green, with what is being loaded written on top
of it. When the job is done the line turns solid green for a moment (red if it failed), then goes back to plain text.
When idle it looks like the old status label. A "Cancel" button can be drawn at the right end of the same line, so it is
visible however narrow the window is.

Interface used by the rest of the app (the old ttk.Label had the same): configure(textvariable=...), bind(...), pack(...).
New: set_progress(fraction), finish(kind), reset(), set_cancel(callback or None).
"""
import tkinter as tk
import tkinter.font as tkfont

STOPS = [(0.0, (214, 69, 69)), (0.5, (230, 162, 60)), (1.0, (47, 165, 90))]
DONE = {"success": (47, 165, 90), "warning": (230, 162, 60), "error": (214, 69, 69)}


def blend(frac):
    """Colour for a position 0..1 on the red -> amber -> green ramp, as '#rrggbb'."""
    frac = max(0.0, min(1.0, frac))
    for (a, ca), (b, cb) in zip(STOPS, STOPS[1:]):
        if frac <= b:
            t = (frac - a) / (b - a) if b > a else 0
            return "#%02x%02x%02x" % tuple(int(ca[i] + (cb[i] - ca[i]) * t) for i in range(3))
    return "#%02x%02x%02x" % STOPS[-1][1]


class StatusBar(tk.Canvas):
    HEIGHT = 28
    STEP = 6                         # width in pixels of one colour step of the gradient

    def __init__(self, parent, bg="#1e1e1e", fg="#e6e6e6", track="#2b2b2b", **kw):
        super().__init__(parent, height=self.HEIGHT, highlightthickness=0, borderwidth=0, bg=track, cursor="hand2", **kw)
        self._bg, self._fg, self._track = bg, fg, track
        self._var = None
        self._trace = None
        self._text = ""
        self._frac = None            # None = idle
        self._solid = None           # '#rrggbb' while flashing the finished state
        self._cancel = None
        self._reset_job = None
        self._font = tkfont.Font(family="TkDefaultFont", size=10)
        self.bind("<Configure>", lambda e: self._redraw())
        self.bind("<Button-1>", self._click, add="+")

    # ---- API
    def configure(self, cnf=None, **kw):
        if "textvariable" in kw:
            var = kw.pop("textvariable")
            if self._var is not None and self._trace:
                try:
                    self._var.trace_remove("write", self._trace)
                except Exception:
                    pass
            self._var = var
            self._trace = var.trace_add("write", lambda *a: self._on_text())
            self._text = var.get()
            self._redraw()
        if cnf or kw:
            super().configure(cnf or {}, **kw)
    config = configure

    def set_progress(self, fraction):
        """0..1 while a job runs (the line fills up)."""
        was_idle = self._frac is None
        self._cancel_reset()
        self._solid = None
        self._frac = max(0.0, min(1.0, float(fraction)))
        self._redraw()
        if was_idle and getattr(self, "on_busy", None):
            try:
                self.on_busy()                       # e.g. the find bar gives the line back so the progress is seen
            except Exception:
                pass

    @property
    def active(self):
        return self._frac is not None

    def finish(self, kind="success", hold_ms=4000):
        """Job finished: the line turns solid green (or amber / red) and returns to normal after hold_ms."""
        if self._frac is None and self._solid is None:
            return
        self._frac = 1.0
        self._solid = "#%02x%02x%02x" % DONE.get(kind, DONE["success"])
        self._cancel = None
        self._redraw()
        self._cancel_reset()
        self._reset_job = self.after(hold_ms, self.reset)

    def reset(self):
        self._cancel_reset()
        self._frac = None
        self._solid = None
        self._redraw()

    def set_cancel(self, callback):
        self._cancel = callback
        self._redraw()

    # ---- internals
    def _cancel_reset(self):
        if self._reset_job is not None:
            try:
                self.after_cancel(self._reset_job)
            except Exception:
                pass
            self._reset_job = None

    def _on_text(self):
        try:
            self._text = self._var.get()
        except Exception:
            self._text = ""
        self._redraw()

    def _click(self, event):
        if self._cancel and event.x >= self.winfo_width() - self._cancel_width() - 6:
            cb, self._cancel = self._cancel, None
            self._redraw()
            try:
                cb()
            finally:
                return "break"

    def _cancel_width(self):
        return self._font.measure("✕ Cancel") + 18 if self._cancel else 0

    def _fit(self, text, width):
        if self._font.measure(text) <= width:
            return text
        while text and self._font.measure(text + "…") > width:
            text = text[:-1]
        return text + "…"

    def _redraw(self):
        try:
            w, h = max(self.winfo_width(), 20), self.winfo_height() or self.HEIGHT
        except tk.TclError:
            return
        self.delete("all")
        self.create_rectangle(0, 0, w, h, fill=self._track, outline="")
        if self._frac is not None:
            edge = int(w * self._frac)
            if self._solid:
                self.create_rectangle(0, 0, w, h, fill=self._solid, outline="")
            else:
                for x in range(0, edge, self.STEP):
                    self.create_rectangle(x, 0, min(x + self.STEP, edge), h, fill=blend(x / max(w, 1)), outline="")
        reserve = self._cancel_width()
        text = self._fit(self._text, w - 16 - reserve)
        on_bar = self._frac is not None
        if on_bar:                                   # shadow so the text reads on every colour
            self.create_text(9, h // 2 + 1, text=text, anchor="w", fill="#000000", font=self._font)
        self.create_text(8, h // 2, text=text, anchor="w", fill="#ffffff" if on_bar else self._fg, font=self._font)
        if self._cancel:
            x0 = w - reserve - 4
            self.create_rectangle(x0, 3, w - 4, h - 3, fill="#3a3a3a", outline="#888888")
            self.create_text((x0 + w - 4) // 2, h // 2, text="✕ Cancel", fill="#ffffff", font=self._font)
