"""ui/theme_colors.py with fake widgets (no Tk in the sandbox). Run: python3 tests/test_theme_colors.py"""
import os, sys, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); os.chdir(ROOT)
from ui import theme_colors as tc

NAMES = {"white": (255, 255, 255), "black": (0, 0, 0), "lightgray": (211, 211, 211), "lightgrey": (211, 211, 211),
         "red": (255, 0, 0), "green": (0, 128, 0), "yellow": (255, 255, 0)}


class TclError(Exception):
    pass


class Fake:
    """Minimal stand-in for a tk widget."""
    DEFAULTS = {"Frame": ["background", "highlightbackground"],
                "Label": ["background", "foreground", "highlightbackground", "activebackground"],
                "Entry": ["background", "foreground", "highlightbackground", "insertbackground"],
                "Text": ["background", "foreground", "highlightbackground", "insertbackground"],
                "Checkbutton": ["background", "foreground", "highlightbackground", "activebackground",
                                "activeforeground", "selectcolor"],
                "Canvas": ["background", "highlightbackground"],
                "Toplevel": ["background", "highlightbackground"]}

    def __init__(self, cls, master=None, items=(), **opts):
        self.cls, self.master, self._items, self.after_calls = cls, master, list(items), []
        self.opts = {k: "#d9d9d9" if "background" in k or k == "selectcolor" else "black" for k in self.DEFAULTS[cls]}
        for k, v in opts.items():
            k = {"bg": "background", "fg": "foreground"}.get(k, k)
            self.opts[k] = v
        if "background" in self.opts and "highlightbackground" in self.opts and "highlightbackground" not in opts:
            self.opts["highlightbackground"] = self.opts["background"]   # like a themed or explicitly coloured widget
        self.children = []
        if master is not None:
            master.children.append(self)

    def winfo_class(self): return self.cls
    def winfo_children(self): return list(self.children)
    def find_all(self): return list(range(len(self._items)))
    def type(self, i): return self._items[i]
    def after(self, ms, fn): self.after_calls.append(fn)

    def cget(self, opt):
        if opt not in self.opts:
            raise TclError(opt)
        return self.opts[opt]

    def configure(self, **kw):
        if not kw:      # like Tk: no arguments -> {option: (name, dbName, dbClass, default, current)}
            self.listing_calls = getattr(self, "listing_calls", 0) + 1
            return {k: (k, k, k, "", v) for k, v in self.opts.items()}
        for k in kw:
            if k not in self.opts:
                raise TclError(k)
        self.opts.update(kw)

    def winfo_rgb(self, color):
        c = str(color).lower()
        if c in NAMES:
            r, g, b = NAMES[c]
        elif c.startswith("#") and len(c) == 7:
            r, g, b = (int(c[i:i + 2], 16) for i in (1, 3, 5))
        elif c.startswith("#") and len(c) == 4:
            r, g, b = (int(ch * 2, 16) for ch in c[1:])
        else:
            raise TclError(c)
        return r * 257, g * 257, b * 257


DARK = {"surface": "#222222", "panel": "#2d2d2d", "input_bg": "#2b2b2b", "fg": "#ffffff", "input_fg": "#ffffff", "dark": True}
LIGHT = {"surface": "#ffffff", "panel": "#f0f0f0", "input_bg": "#ffffff", "fg": "#212529", "input_fg": "#212529", "dark": False}


class Base(unittest.TestCase):
    def setUp(self):
        tc._STATE["palette_override"] = DARK
        tc._STATE["enabled"] = True

    def tearDown(self):
        tc._STATE["palette_override"] = None
        tc.uninstall()


class Colours(Base):
    def test_white_becomes_theme_background(self):
        w = Fake("Frame", bg="white")
        self.assertTrue(tc.apply_widget(w))
        self.assertEqual(w.opts["background"], "#222222")

    def test_light_greys_become_panel_shade(self):
        for c in ["#f5f5f5", "#ecf0f1", "#f0f0f0", "#e9ecef", "#f8f9fa", "lightgray", "#d9d9d9"]:
            w = Fake("Frame", bg=c)
            tc.apply_widget(w)
            self.assertIn(w.opts["background"], ("#2d2d2d", "#222222"), c)

    def test_cream_palette_follows_theme(self):
        w = Fake("Frame", bg="#FAF3E4")
        tc.apply_widget(w)
        self.assertNotEqual(w.opts["background"].lower(), "#faf3e4")

    def test_real_colours_are_left_alone(self):
        for c in ["#2c3e50", "#3498db", "#27ae60", "#fff3cd", "#d4edda", "red", "yellow", "#1e1e1e"]:
            w = Fake("Frame", bg=c)
            self.assertFalse(tc.apply_widget(w), c)
            self.assertEqual(w.opts["background"], c)

    def test_white_text_on_a_dark_header_is_untouched(self):
        w = Fake("Label", bg="#2c3e50", fg="white")
        tc.apply_widget(w)
        self.assertEqual((w.opts["background"], w.opts["foreground"]), ("#2c3e50", "white"))

    def test_dark_text_follows_a_background_that_became_dark(self):
        w = Fake("Label", bg="white", fg="#2c3e50")
        tc.apply_widget(w)
        self.assertEqual((w.opts["background"], w.opts["foreground"]), ("#222222", "#ffffff"))

    def test_dark_text_on_a_bright_colour_banner_is_kept(self):
        w = Fake("Label", bg="#fff3cd", fg="black")
        tc.apply_widget(w)
        self.assertEqual((w.opts["background"], w.opts["foreground"]), ("#fff3cd", "black"))

    def test_coloured_text_is_kept(self):
        w = Fake("Label", bg="white", fg="#27ae60")
        tc.apply_widget(w)
        self.assertEqual(w.opts["foreground"], "#27ae60")

    def test_inputs_get_input_colours_and_cursor(self):
        for cls in ("Entry", "Text"):
            w = Fake(cls, bg="white", fg="black")
            w.opts["insertbackground"] = "black"
            tc.apply_widget(w)
            self.assertEqual((w.opts["background"], w.opts["foreground"], w.opts["insertbackground"]),
                             ("#2b2b2b", "#ffffff", "#ffffff"))

    def test_check_indicator_uses_input_colour(self):
        w = Fake("Checkbutton", bg="white", fg="black")
        w.opts["selectcolor"] = "white"
        tc.apply_widget(w)
        self.assertEqual(w.opts["selectcolor"], "#2b2b2b")

    def test_bare_default_grey_toplevel_is_themed(self):
        w = Fake("Toplevel")          # Tk default #d9d9d9, what the screenshot showed
        tc.apply_widget(w)
        self.assertEqual(w.opts["background"], "#2d2d2d")

    def test_light_theme_keeps_things_light_and_readable(self):
        tc._STATE["palette_override"] = LIGHT
        w = Fake("Label", bg="white", fg="#2c3e50")
        tc.apply_widget(w)
        self.assertEqual(w.opts["background"], "#ffffff")
        self.assertEqual(w.opts["foreground"], "#2c3e50")     # background still light: text left as authored


class Canvases(Base):
    def test_scroll_container_canvas_is_themed(self):
        c = Fake("Canvas", items=["window"], bg="white")
        tc.apply_widget(c)
        self.assertEqual(c.opts["background"], "#222222")

    def test_drawing_canvas_keeps_its_background(self):
        for items in (["line", "text"], ["image"], ["rectangle", "window"], []):
            c = Fake("Canvas", items=items, bg="white")
            self.assertFalse(tc.apply_widget(c), items)
            self.assertEqual(c.opts["background"], "white")


class Scope(Base):
    def test_keep_colors_protects_widget_and_children(self):
        top = Fake("Frame", bg="white")
        child = Fake("Label", master=top, bg="white", fg="black")
        tc.keep_colors(top)
        self.assertEqual(tc.apply_tree(top), 0)
        self.assertEqual(child.opts["background"], "white")

    def test_apply_tree_walks_everything(self):
        top = Fake("Toplevel"); f = Fake("Frame", master=top, bg="white")
        l = Fake("Label", master=f, bg="white", fg="black"); e = Fake("Entry", master=f, bg="white", fg="black")
        e.opts["insertbackground"] = "black"
        self.assertEqual(tc.apply_tree(top), 4)
        self.assertEqual(l.opts["foreground"], "#ffffff")

    def test_disabled_does_nothing(self):
        tc._STATE["enabled"] = False
        w = Fake("Frame", bg="white")
        self.assertFalse(tc.apply_widget(w))
        self.assertEqual(w.opts["background"], "white")

    def test_widget_errors_never_escape(self):
        class Broken(Fake):
            def cget(self, opt): raise RuntimeError("boom")
            def configure(self, **kw): raise RuntimeError("boom")
        self.assertFalse(tc.apply_widget(Broken("Frame", bg="white")))

    def test_options_are_read_with_one_listing_call_and_written_with_one_configure(self):
        w = Fake("Checkbutton", bg="white", fg="black")
        calls = {"cget": 0, "write": 0}
        orig_cget, orig_conf = w.cget, w.configure
        def cget(o): calls["cget"] += 1; return orig_cget(o)
        def conf(**kw):
            if kw: calls["write"] += 1
            return orig_conf(**kw)
        w.cget, w.configure = cget, conf
        tc._STATE["palette_override"] = DARK
        tc.apply_widget(w)
        self.assertEqual(calls["cget"], 0)       # read through the single configure() listing
        self.assertEqual(calls["write"], 1)      # all changed options written in one call
        self.assertEqual(w.opts["background"], "#222222")

    def test_colour_lookups_are_cached(self):
        tc._RGB_CACHE.clear()
        w = Fake("Frame", bg="white"); n = {"c": 0}
        orig = w.winfo_rgb
        def counting(c): n["c"] += 1; return orig(c)
        w.winfo_rgb = counting
        for _ in range(5):
            tc._rgb(w, "white"); tc._rgb(w, "#d9d9d9")
        self.assertEqual(n["c"], 2)

    def test_unknown_widget_class_is_ignored(self):
        w = Fake("Frame", bg="white"); w.cls = "Treeview"
        self.assertFalse(tc.apply_widget(w))


class Switching(Base):
    def test_theme_switch_reapplies_roles(self):
        top = Fake("Toplevel"); a = Fake("Frame", master=top, bg="white"); b = Fake("Frame", master=top, bg="#ecf0f1")
        l = Fake("Label", master=a, bg="white", fg="black")
        tc.apply_tree(top)
        self.assertEqual((a.opts["background"], b.opts["background"], l.opts["foreground"]), ("#222222", "#2d2d2d", "#ffffff"))
        tc._STATE["palette_override"] = LIGHT
        tc.retheme_all(top)
        self.assertEqual((a.opts["background"], b.opts["background"], l.opts["foreground"]), ("#ffffff", "#f0f0f0", "#212529"))

    def test_make_palette_and_shade(self):
        w = Fake("Frame")
        p = tc.make_palette(w, "#222222", "#ffffff", "#2b2b2b", "#ffffff")
        self.assertTrue(p["dark"]); self.assertEqual(p["surface"], "#222222")
        self.assertGreater(int(p["panel"][1:3], 16), 0x22)
        p2 = tc.make_palette(w, "#ffffff", "#212529", "#ffffff", "#212529")
        self.assertFalse(p2["dark"]); self.assertLess(int(p2["panel"][1:3], 16), 0xff)
        self.assertIsNone(tc.make_palette(w, "nonsense", "#fff", "#fff", "#fff"))

    def test_startup_palette_follows_saved_theme_name(self):
        self.assertTrue(tc.startup_palette("darkly")["dark"])
        self.assertTrue(tc.startup_palette("cyborg")["dark"])
        self.assertTrue(tc.startup_palette(None)["dark"])
        self.assertFalse(tc.startup_palette("flatly")["dark"])


class Hook(Base):
    def make_classes(self):
        class FakeFrame(Fake):
            def __init__(self, master=None, **kw):
                Fake.__init__(self, "Frame", master, **kw)
        class FakeToplevel(Fake):
            def __init__(self, master=None, **kw):
                Fake.__init__(self, "Toplevel", master, **kw)
        return FakeFrame, FakeToplevel

    def test_constructor_hook_themes_new_widgets_and_can_be_removed(self):
        FF, FT = self.make_classes()
        root = Fake("Frame")
        root.bind_all = lambda *a, **k: None
        self.assertTrue(tc.install(root, classes=[FF, FT]))
        f = FF(bg="white"); t = FT()
        self.assertEqual(f.opts["background"], "#222222")
        self.assertEqual(t.opts["background"], "#2d2d2d")
        self.assertEqual(len(t.after_calls), 1)       # one deferred re-walk of the new window
        t.after_calls[0]()
        tc.uninstall()
        g = FF(bg="white")
        self.assertEqual(g.opts["background"], "white")

    def test_many_theme_changed_events_cause_one_rewalk(self):
        FF, FT = self.make_classes()
        root = Fake("Frame"); bound = {}; scheduled = []
        root.bind_all = lambda seq, fn, add=None: bound.__setitem__(seq, fn)
        root.after = lambda ms, fn: scheduled.append(fn)
        try:
            tc.install(root, classes=[FF, FT])
            for _ in range(300):                      # Tk delivers one copy of the event per widget
                bound["<<ThemeChanged>>"](None)
            self.assertEqual(len(scheduled), 1)
            scheduled[0]()
            bound["<<ThemeChanged>>"](None)           # a later theme switch schedules again
            self.assertEqual(len(scheduled), 2)
        finally:
            tc.uninstall()

    def test_disabled_install_does_not_patch(self):
        FF, FT = self.make_classes()
        self.assertFalse(tc.install(Fake("Frame"), enabled=False, classes=[FF, FT]))
        self.assertEqual(FF(bg="white").opts["background"], "white")

    def test_environment_switch_disables(self):
        FF, FT = self.make_classes()
        os.environ["TOOLKIT_NO_WINDOW_THEMING"] = "1"
        try:
            self.assertFalse(tc.install(Fake("Frame"), classes=[FF, FT]))
        finally:
            del os.environ["TOOLKIT_NO_WINDOW_THEMING"]


class CoreSites(unittest.TestCase):
    """The windows seen on every run must follow the theme through the helper, not a hard-coded colour."""
    def src(self, rel):
        return (ROOT / rel).read_text(encoding="utf-8")

    def test_left_panel_canvas_has_no_white_literal(self):
        s = self.src("ui/left_panel.py")
        self.assertNotIn("highlightthickness=0, bg='white'", s)
        self.assertIn("theme_colors.bg_kw(self.hw_container)", s)

    def test_plugin_manager_windows_and_canvases(self):
        s = self.src("plugins/plugin_manager.py")
        self.assertEqual(s.count("theme_colors.bg_kw(frame)"), 2)          # both scroll canvases
        for name in ("self.configure(**theme_colors.bg_kw(self))", "win.configure(**theme_colors.bg_kw(win))",
                     "progress.configure(**theme_colors.bg_kw(progress))"):
            self.assertIn(name, s)

    def test_dialogs_and_startup_windows(self):
        self.assertIn("theme_colors.bg_kw(self.win)", self.src("ui/import_merge_dialog.py"))
        self.assertIn("theme_colors.bg_kw(mid)", self.src("ui/import_merge_dialog.py"))
        self.assertIn("theme_colors.bg_kw(self.win)", self.src("ui/row_detail_dialog.py"))
        self.assertIn("theme_colors.input_kw(text_frame)", self.src("features/script_exporter.py"))
        self.assertNotIn('bg="#f8f8f8"', self.src("features/script_exporter.py"))
        self.assertIn("theme_colors.startup_apply(dlg)", self.src("features/first_run_wizard.py"))
        main = self.src("Scientific-Toolkit.py")
        self.assertEqual(main.count("theme_colors.startup_apply("), 2)      # both start-up dependency windows
        self.assertIn("theme_colors.install(self.root", main)

    def test_every_file_that_calls_the_helper_imports_it(self):
        for rel in ("ui/left_panel.py", "plugins/plugin_manager.py", "ui/import_merge_dialog.py",
                    "ui/row_detail_dialog.py", "features/script_exporter.py", "features/first_run_wizard.py",
                    "Scientific-Toolkit.py"):
            self.assertIn("from ui import theme_colors", self.src(rel), rel)


if __name__ == "__main__":
    unittest.main(verbosity=1)
