"""Make plain Tk widgets follow the active theme.

Many plugin windows were written with hard-coded light colours (white, #f5f5f5, #ecf0f1 ...) on plain tk
widgets and on bare tk.Toplevel windows. Under a dark theme they show up as bright boxes. This module
re-colours exactly those widgets, and nothing else:

  * a background that is a light, almost colourless shade (white, light greys, cream, pale blue-grey;
    pale status tints such as light green or light yellow banners are kept)
    becomes the theme background (white) or a slightly shifted panel shade (light greys);
  * input widgets (Entry, Text, Listbox, Spinbox) get the theme input colours;
  * dark text on a background that is now dark becomes the theme text colour;
  * everything with a real colour is left alone: coloured headers, buttons, status colours, tinted
    warning banners, colour swatches, white text on dark bars;
  * canvases are only touched when they are scroll containers (they hold embedded widgets); canvases that
    draw (plots, photos, sketches) keep their background;
  * matplotlib figures are never touched.

Each re-coloured option remembers its role ("surface", "panel", "input_bg", "fg" ...), so switching theme
re-applies the new theme's colours. A widget or a whole window can opt out with keep_colors(widget).

install(root) hooks the constructors of the plain tk widgets (the same mechanism ttkbootstrap uses), so
windows are themed as they are built, including tabs that are built later. Everything is wrapped so a
failure here can never stop a widget from being created. Switch it off with the settings key
ui.theme_plugin_windows = false, or the environment variable TOOLKIT_NO_WINDOW_THEMING=1.

No ttkbootstrap import is needed: colours are read from ttk.Style lookups, which work with any ttk theme.
"""
import os

# ------------------------------------------------------------------ colour maths (no Tk needed)
LIGHT_LUM_MIN = 0.78        # a background at least this bright ...
LIGHT_SAT_MAX = 0.10        # ... and this colourless (saturation 0..1) counts as a "light literal": white, greys,
                            # cream (#FAF3E4 = 0.09), pale blue-greys. Pale status tints (#d4edda = 0.105,
                            # #fff3cd = 0.20) are real colours and stay.
SURFACE_LUM_MIN = 0.96      # white-ish: becomes the theme background, light greys become the panel shade
DARK_TEXT_LUM_MAX = 0.55
DARK_TEXT_CHROMA_MAX = 0.20
DARK_BG_LUM_MAX = 0.50      # dark text is only changed when its background is this dark

BG_OPTIONS = ("background", "highlightbackground", "activebackground", "troughcolor", "selectcolor")
FG_OPTIONS = ("foreground", "activeforeground", "insertbackground")

HANDLED = {"Frame", "Labelframe", "Label", "Button", "Checkbutton", "Radiobutton", "Scale", "Canvas",
           "Toplevel", "Tk", "Message", "Panedwindow", "Menubutton", "Entry", "Text", "Listbox", "Spinbox"}
INPUTS = {"Entry", "Text", "Listbox", "Spinbox"}


def luminance(rgb):
    r, g, b = rgb
    return (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255.0


def chroma(rgb):
    return (max(rgb) - min(rgb)) / 255.0


def saturation(rgb):
    return (max(rgb) - min(rgb)) / max(max(rgb), 1.0)


def to_hex(rgb):
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(round(c)))) for c in rgb)


def shade(rgb, dark_theme):
    """Panel shade next to the theme background: a little lighter on dark themes, a little darker on light."""
    target, amount = ((255, 255, 255), 0.06) if dark_theme else ((0, 0, 0), 0.04)
    return tuple(c + (t - c) * amount for c, t in zip(rgb, target))


def classify_background(rgb):
    """'surface' (white-ish), 'panel' (light grey / cream / pale blue-grey) or None (a real colour or dark)."""
    if luminance(rgb) >= LIGHT_LUM_MIN and saturation(rgb) <= LIGHT_SAT_MAX:
        return "surface" if luminance(rgb) >= SURFACE_LUM_MIN else "panel"
    return None


def is_dark_text(rgb):
    return luminance(rgb) <= DARK_TEXT_LUM_MAX and chroma(rgb) <= DARK_TEXT_CHROMA_MAX


# ------------------------------------------------------------------ palette
_STATE = {"enabled": True, "installed": False, "patched": [], "palette_override": None, "palette_cache": None, "retheme_pending": False}


_RGB_CACHE = {}


def _rgb(widget, color):
    """Colour name or #hex -> (r, g, b) in 0..255, or None. Cached: a colour name means the same everywhere,
    so each distinct colour costs one Tk round-trip for the whole run."""
    key = str(color)
    if key in _RGB_CACHE:
        return _RGB_CACHE[key]
    try:
        r, g, b = widget.winfo_rgb(key)
        val = (r / 257.0, g / 257.0, b / 257.0)
    except Exception:
        val = None
    if len(_RGB_CACHE) < 5000:
        _RGB_CACHE[key] = val
    return val


def get_palette(widget):
    """{'surface','panel','input_bg','fg','input_fg','dark'} as #hex strings, read from the active ttk theme."""
    if _STATE["palette_override"]:
        return _STATE["palette_override"]
    try:
        from tkinter import ttk
        st = ttk.Style(widget)
        try:
            key = st.theme_use()
        except Exception:
            key = None
        cached = _STATE["palette_cache"]
        if key is not None and cached is not None and cached[0] == key:
            return cached[1]
        look = st.lookup
        bg = look("TFrame", "background") or look(".", "background")
        fg = look("TLabel", "foreground") or look(".", "foreground")
        ibg = look("TEntry", "fieldbackground") or bg
        ifg = look("TEntry", "foreground") or fg
    except Exception:
        return None
    pal = make_palette(widget, bg, fg, ibg, ifg)
    if key is not None and pal:
        _STATE["palette_cache"] = (key, pal)
    return pal


def make_palette(widget, bg, fg, ibg, ifg):
    bg_rgb, fg_rgb = _rgb(widget, bg), _rgb(widget, fg)
    ibg_rgb, ifg_rgb = _rgb(widget, ibg), _rgb(widget, ifg)
    if not bg_rgb or not fg_rgb:
        return None
    dark = luminance(bg_rgb) < DARK_BG_LUM_MAX
    return {"surface": to_hex(bg_rgb), "panel": to_hex(shade(bg_rgb, dark)),
            "input_bg": to_hex(ibg_rgb or bg_rgb), "fg": to_hex(fg_rgb),
            "input_fg": to_hex(ifg_rgb or fg_rgb), "dark": dark}


# Palettes for windows that exist before the theme does (start-up dialogs), chosen from the saved theme name.
_DARK_NAMES = ("dark", "cyborg", "superhero", "solar", "vapor", "midnight", "black", "night")


def startup_palette(theme_name=None):
    name = (theme_name or "darkly").lower()
    if any(k in name for k in _DARK_NAMES):
        return {"surface": "#222222", "panel": "#2d2d2d", "input_bg": "#2b2b2b", "fg": "#ffffff",
                "input_fg": "#ffffff", "dark": True}
    return {"surface": "#ffffff", "panel": "#f0f0f0", "input_bg": "#ffffff", "fg": "#212529",
            "input_fg": "#212529", "dark": False}


def saved_theme_name(settings_file="config/user_settings.json"):
    """The theme name stored in the user's settings (readable before any window exists), or None."""
    try:
        import json
        with open(settings_file, "r", encoding="utf-8") as f:
            data = json.load(f)
        return (data.get("ui") or {}).get("theme") or (data.get("theme") or {}).get("name")
    except Exception:
        return None


def startup_apply(window):
    """Theme a start-up window that is built before the app theme exists (dependency dialogs)."""
    try:
        return apply_tree(window, palette=startup_palette(saved_theme_name()))
    except Exception:
        return 0


# ------------------------------------------------------------------ applying
def keep_colors(widget):
    """Opt this widget and everything inside it out of re-colouring (previews, swatches, photo areas)."""
    try:
        widget._tkn_keep = True
    except Exception:
        pass
    return widget


def _kept(widget):
    w, hops = widget, 0
    while w is not None and hops < 60:
        if getattr(w, "_tkn_keep", False):
            return True
        w, hops = getattr(w, "master", None), hops + 1
    return False


def _is_scroll_container(canvas):
    """True when the canvas only hosts embedded widgets (a scrolled panel). Drawing canvases are kept as they are."""
    try:
        items = canvas.find_all()
        return bool(items) and all(canvas.type(i) == "window" for i in items)
    except Exception:
        return False


def _options_for(cls):
    bgs = [o for o in BG_OPTIONS if not (o == "selectcolor" and cls not in ("Checkbutton", "Radiobutton"))
           and not (o == "troughcolor" and cls != "Scale")
           and not (o == "activebackground" and cls not in ("Button", "Checkbutton", "Radiobutton", "Menubutton", "Scale"))]
    fgs = [o for o in FG_OPTIONS if not (o == "insertbackground" and cls not in ("Entry", "Text", "Spinbox"))
           and not (o == "activeforeground" and cls not in ("Button", "Checkbutton", "Radiobutton", "Menubutton", "Scale"))
           and not (o == "foreground" and cls in ("Frame", "Toplevel", "Tk", "Canvas", "Panedwindow"))]
    return bgs, fgs


def _color_for(role, palette):
    return palette.get(role)


def _read_options(widget, opts):
    """{option: current value} for the options this widget has. Uses the single `configure()` listing (one Tk
    call); falls back to `cget` per option for stand-ins that do not provide it."""
    try:
        listing = widget.configure()
        if isinstance(listing, dict):
            out = {}
            for o in opts:
                v = listing.get(o)
                if v is not None:
                    out[o] = str(v[4])
            return out
    except Exception:
        pass
    out = {}
    for o in opts:
        try:
            out[o] = widget.cget(o)
        except Exception:
            pass
    return out


def apply_widget(widget, palette=None, force_canvas=False):
    """Re-colour one widget. Returns True when something changed. Never raises."""
    try:
        if not _STATE["enabled"]:
            return False
        cls = widget.winfo_class()
        if cls not in HANDLED or _kept(widget):
            return False
        palette = palette or get_palette(widget)
        if not palette:
            return False
        if cls == "Canvas" and not (force_canvas or _is_scroll_container(widget)):
            return False
        is_input = cls in INPUTS
        bg_opts, fg_opts = _options_for(cls)
        roles = getattr(widget, "_tkn_roles", None) or {}
        current = _read_options(widget, bg_opts + fg_opts)      # one Tk call for all options
        updates = {}
        for opt in bg_opts:
            val = current.get(opt)
            rgb = _rgb(widget, val) if val is not None else None
            if not rgb:
                continue
            role = classify_background(rgb)
            if role is None:
                continue
            if opt == "selectcolor" or (is_input and opt == "background"):
                role = "input_bg"       # indicator boxes and input fields use the theme's input colour
            updates[opt] = _color_for(role, palette)
            roles[opt] = role
        # text: only fix dark text that now sits on a dark background
        eff = updates.get("background", current.get("background"))
        eff_bg = _rgb(widget, eff) if eff is not None else None
        if eff_bg and luminance(eff_bg) < DARK_BG_LUM_MAX:
            for opt in fg_opts:
                val = current.get(opt)
                rgb = _rgb(widget, val) if val is not None else None
                if rgb and is_dark_text(rgb):
                    role = "input_fg" if is_input else "fg"
                    updates[opt] = _color_for(role, palette)
                    roles[opt] = role
        changed = False
        if updates:
            try:
                widget.configure(**updates)
                changed = True
            except Exception:
                for opt, col in updates.items():        # one bad option must not block the others
                    try:
                        widget.configure(**{opt: col})
                        changed = True
                    except Exception:
                        roles.pop(opt, None)
        if roles:
            widget._tkn_roles = roles
        return changed
    except Exception:
        return False


def walk(widget):
    """widget and all descendants (including child Toplevels)."""
    stack = [widget]
    while stack:
        w = stack.pop()
        yield w
        try:
            stack.extend(w.winfo_children())
        except Exception:
            pass


def apply_tree(window, palette=None, force_canvas=False):
    """Re-colour a finished window and everything in it. Returns the number of widgets changed."""
    if not _STATE["enabled"] and palette is None:
        return 0
    palette = palette or get_palette(window)
    if not palette:
        return 0
    n = 0
    for w in walk(window):
        if apply_widget(w, palette, force_canvas):
            n += 1
    return n


def retheme_all(root):
    """After a theme switch: give every widget we re-coloured the new theme's colour for its role."""
    palette = get_palette(root)
    if not palette:
        return 0
    n = 0
    for w in walk(root):
        roles = getattr(w, "_tkn_roles", None)
        if not roles:
            continue
        try:
            w.configure(**{opt: palette[role] for opt, role in roles.items() if role in palette})
            n += 1
        except Exception:
            pass
    # widgets created while a theme was active that was light/dark may now need the other direction
    apply_tree(root, palette)
    return n


def surface(widget, default=None):
    """The theme background colour as a #hex string, for code that sets a colour explicitly."""
    p = get_palette(widget)
    return p["surface"] if p else default


def bg_kw(widget):
    """{'background': theme colour} for an explicit fix at a creation site, or {} if the theme cannot be read."""
    p = get_palette(widget)
    return {"background": p["surface"]} if p else {}


def input_kw(widget):
    """Theme colours for a Text / Entry / Listbox created with explicit options."""
    p = get_palette(widget)
    if not p:
        return {}
    return {"background": p["input_bg"], "foreground": p["input_fg"], "insertbackground": p["input_fg"]}


def panel(widget, default=None):
    p = get_palette(widget)
    return p["panel"] if p else default


# ------------------------------------------------------------------ constructor hook
def _schedule_pass(top):
    """One re-walk of a window shortly after it is built (catches .configure() calls made during the build and
    scroll canvases that only get their embedded widgets afterwards)."""
    try:
        if getattr(top, "_tkn_pending", False):
            return
        top._tkn_pending = True

        def run():
            top._tkn_pending = False
            apply_tree(top)
        top.after(250, run)
    except Exception:
        pass


def _wrap(cls):
    orig = cls.__init__

    def __init__(self, *args, **kwargs):
        orig(self, *args, **kwargs)
        try:
            if not _STATE["enabled"] or getattr(self, "_tkn_busy", False):
                return
            self._tkn_busy = True
            try:
                apply_widget(self)
                if self.winfo_class() in ("Toplevel", "Tk"):
                    _schedule_pass(self)
            finally:
                self._tkn_busy = False
        except Exception:
            pass
    __init__._tkn_original = orig
    cls.__init__ = __init__


def install(root, enabled=True, classes=None):
    """Hook widget construction and theme changes. Safe to call twice."""
    if os.environ.get("TOOLKIT_NO_WINDOW_THEMING"):
        enabled = False
    _STATE["enabled"] = bool(enabled)
    if not enabled or _STATE["installed"]:
        return False
    if classes is None:
        import tkinter as tk
        classes = [tk.Frame, tk.LabelFrame, tk.Label, tk.Button, tk.Checkbutton, tk.Radiobutton, tk.Scale,
                   tk.Canvas, tk.Toplevel, tk.Message, tk.PanedWindow, tk.Menubutton, tk.Entry, tk.Text,
                   tk.Listbox, tk.Spinbox]
    for cls in classes:
        _wrap(cls)
        _STATE["patched"].append(cls)
    _STATE["installed"] = True
    try:
        def _theme_changed(e):
            # Tk sends <<ThemeChanged>> to EVERY widget, and bind_all hears each copy. Re-walk once, not once per widget.
            _STATE["palette_cache"] = None
            if _STATE["retheme_pending"]:
                return
            _STATE["retheme_pending"] = True

            def run():
                _STATE["retheme_pending"] = False
                retheme_all(root)
            root.after(120, run)

        def _tab_changed(e):
            try:        # only the tab that was just shown, not the whole window
                nb = e.widget
                _schedule_pass(nb.nametowidget(nb.select()))
            except Exception:
                pass
        root.bind_all("<<ThemeChanged>>", _theme_changed, add="+")
        root.bind_all("<<NotebookTabChanged>>", _tab_changed, add="+")
    except Exception:
        pass
    return True


def uninstall():
    """Remove the constructor hook (used by tests)."""
    for cls in _STATE["patched"]:
        orig = getattr(cls.__init__, "_tkn_original", None)
        if orig:
            cls.__init__ = orig
    _STATE["patched"] = []
    _STATE["retheme_pending"] = False
    _STATE["installed"] = False
    _STATE["enabled"] = True
