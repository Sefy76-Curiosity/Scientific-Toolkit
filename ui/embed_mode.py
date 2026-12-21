"""Optional: open software plugins inside the main window instead of as separate pop-up windows.

Switch: Settings > Interface > "Open software plugins inside the main window" (user setting ui.embed_software_plugins,
default off). The plugin opens in place of the data table with a "Back to Data Table" bar; its state is kept.

How it works without editing the plugins: after a software plugin module is loaded, its `tk` (and `ttk`) names are
replaced by thin proxies whose `Toplevel` is a class that, when the plugin builds its MAIN window - the single line
`self.window = tk.Toplevel(self.app.root)` that all of them use - returns an ui.embedded_window.EmbeddedWindow instead.
Every other Toplevel (dialogs, tooltips, progress windows) stays a normal pop-up. The setting is read when the window
is opened, so changing it needs no restart. A plugin that cannot live in the main window is listed in NEVER_EMBED.
"""
import linecache
import re
import sys

# `self.window = tk.Toplevel(self.app.root` / `ttk.Toplevel(self.app.root` (or `self.parent.root`): the plugin's own main window.
MAIN_WINDOW_LINE = re.compile(r"^\s*self\.window\s*=\s*(?:tk|ttk)\.Toplevel\(\s*self\.(?:app|parent)\.root\b")

# Plugin ids that always stay separate windows (filled in from testing).
NEVER_EMBED = set()

SETTING = ("ui", "embed_software_plugins")


def enabled(app):
    try:
        if getattr(app, "_embed_next", False):       # [Open Full Suite] in a hardware suite's left panel
            return True
        return app.settings.get(*SETTING) is True
    except Exception:
        return False


def _called_from_main_window_line(depth=2):
    try:
        f = sys._getframe(depth)
        return bool(MAIN_WINDOW_LINE.match(linecache.getline(f.f_code.co_filename, f.f_lineno)))
    except Exception:
        return False


def make_toplevel_class(real_cls, app, plugin_id):
    """A subclass of `real_cls` (tk.Toplevel or ttkbootstrap's) that embeds the plugin's main window when asked to."""

    class PluginToplevel(real_cls):
        def __new__(cls, master=None, *args, **kwargs):
            if (plugin_id not in NEVER_EMBED and enabled(app) and _called_from_main_window_line()
                    and getattr(app, "center", None) is not None and hasattr(app.center, "show_embedded")):
                try:
                    from ui.embedded_window import EmbeddedWindow
                    bg = kwargs.get("bg") or kwargs.get("background")
                    win = EmbeddedWindow(app)
                    if bg:
                        try:
                            win.configure(bg=bg)
                        except Exception:
                            pass
                    return win           # not an instance of `cls`, so Python skips __init__
                except Exception as e:
                    print(f"⚠️ Could not embed {plugin_id}: {e}; opening it as a separate window")
            return super().__new__(cls)

        def transient(self, master=None):
            # dialogs opened from an embedded tool name that tool as their parent: use the real window instead
            try:
                if master is not None and hasattr(master, "_center"):
                    master = master.winfo_toplevel()
            except Exception:
                pass
            return real_cls.transient(self, master)

    PluginToplevel.__name__ = real_cls.__name__
    PluginToplevel.__qualname__ = real_cls.__qualname__
    return PluginToplevel


class _ModuleProxy:
    """Behaves like the real tk/ttk module, except `Toplevel`."""

    def __init__(self, real, toplevel_cls):
        object.__setattr__(self, "_real", real)
        object.__setattr__(self, "Toplevel", toplevel_cls)

    def __getattr__(self, name):
        return getattr(object.__getattribute__(self, "_real"), name)

    def __setattr__(self, name, value):
        setattr(object.__getattribute__(self, "_real"), name, value)


def attach(module, app, plugin_id):
    """Call once per loaded software plugin module. Returns True if a proxy was installed."""
    done = False
    for name in ("tk", "ttk"):
        real = getattr(module, name, None)
        top = getattr(real, "Toplevel", None)
        if real is None or top is None or isinstance(real, _ModuleProxy):
            continue
        setattr(module, name, _ModuleProxy(real, make_toplevel_class(top, app, plugin_id)))
        done = True
    return done
