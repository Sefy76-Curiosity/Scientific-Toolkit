"""
EmbeddedWindow - lets a tool that was written as a pop-up window (tk.Toplevel) live inside the main window instead,
in the place of the data table, with a 'Back to Data Table' bar above it (provided by CenterPanel.show_embedded).

It is a Frame that answers the window calls such tools make (title, geometry, minsize, transient, protocol, lift ...),
so the tool's own code does not change. 'Back to Data Table' hides it without destroying it: the tool keeps its state
and `lift()` (what the tool's menu entry calls when it is already open) brings it back.
"""
import tkinter as tk


class EmbeddedWindow(tk.Frame):
    def __init__(self, app, title=""):
        self._center = app.center
        self._title = title
        self._close_cb = None
        # The tool was designed as a large pop-up. Inside the main window it gets a scroll area: scroll bars appear
        # only when the tool wants more room than the centre panel has, so nothing is cut off.
        self._holder = tk.Frame(self._center.embed_area)
        self._canvas = tk.Canvas(self._holder, highlightthickness=0, borderwidth=0)
        self._vsb = tk.Scrollbar(self._holder, orient="vertical", command=self._canvas.yview)
        self._hsb = tk.Scrollbar(self._holder, orient="horizontal", command=self._canvas.xview)
        self._canvas.configure(yscrollcommand=self._vsb.set, xscrollcommand=self._hsb.set)
        self._canvas.grid(row=0, column=0, sticky="nsew")
        self._holder.grid_rowconfigure(0, weight=1)
        self._holder.grid_columnconfigure(0, weight=1)
        super().__init__(self._canvas)
        self._item = self._canvas.create_window(0, 0, window=self, anchor="nw")
        self._canvas.bind("<Configure>", self._fit, add="+")
        tk.Frame.bind(self, "<Configure>", self._fit, add="+")
        self._center.show_embedded(self)

    def _fit(self, event=None):
        try:
            cw, ch = self._canvas.winfo_width(), self._canvas.winfo_height()
            rw, rh = self.winfo_reqwidth(), self.winfo_reqheight()
            w, h = max(cw, rw), max(ch, rh)
            self._canvas.itemconfigure(self._item, width=w, height=h)
            self._canvas.configure(scrollregion=(0, 0, w, h))
            need_v, need_h = rh > ch + 1, rw > cw + 1
            if need_v:
                self._vsb.grid(row=0, column=1, sticky="ns")
            else:
                self._vsb.grid_remove()
            if need_h:
                self._hsb.grid(row=1, column=0, sticky="ew")
            else:
                self._hsb.grid_remove()
        except Exception:
            pass

    # the centre panel packs/unpacks the tool: do it to the scroll holder that contains it
    def pack(self, *a, **k):
        self._holder.pack(*a, **k)
        self.after(50, self._fit)

    def pack_forget(self):
        self._holder.pack_forget()

    def winfo_ismapped(self):
        return self._holder.winfo_ismapped()

    # ---- window calls that make no sense for an embedded tool -------------------------------------------------
    def title(self, text=None):
        if text is None:
            return self._title
        self._title = text
        if getattr(self._center, "_embedded_current", None) is self:
            try:
                self._center.embed_title_lbl.config(text=text)
            except Exception:
                pass
        return None

    def geometry(self, *a, **k):
        return ""

    def minsize(self, *a, **k): return None
    def maxsize(self, *a, **k): return None
    def resizable(self, *a, **k): return None
    def transient(self, *a, **k): return None
    def attributes(self, *a, **k): return None
    def iconbitmap(self, *a, **k): return None
    def iconphoto(self, *a, **k): return None
    def overrideredirect(self, *a, **k): return None
    def state(self, *a, **k): return "normal"
    def iconify(self, *a, **k): return None
    def grab_set(self, *a, **k): return None          # a tool living in the main window must not block it
    def grab_release(self, *a, **k): return None
    def grab_set_global(self, *a, **k): return None

    def configure(self, cnf=None, **kw):
        kw.pop("menu", None)             # a window menu bar has no place in an embedded tool
        if isinstance(cnf, dict):
            cnf = {k: v for k, v in cnf.items() if k != "menu"}
        return tk.Frame.configure(self, cnf, **kw)
    config = configure

    def protocol(self, name=None, func=None):
        if name == "WM_DELETE_WINDOW" and func is not None:
            self._close_cb = func
        return None

    def withdraw(self):
        if getattr(self._center, "_embedded_current", None) is self:
            self._center.hide_embedded()

    def deiconify(self):
        self._center.show_embedded(self)

    def lift(self, *a):
        self._center.show_embedded(self)

    def focus_force(self):
        try:
            self.focus_set()
        except Exception:
            pass

    def destroy(self):
        if getattr(self._center, "_embedded_current", None) is self:
            try:
                self._center.hide_embedded()
            except Exception:
                pass
        super().destroy()
        try:
            self._holder.destroy()
        except Exception:
            pass

    def __getattr__(self, name):
        # any other wm_* call (wm_attributes, wm_title ...) is accepted and ignored
        if name.startswith("wm_"):
            return lambda *a, **k: None
        raise AttributeError(name)
