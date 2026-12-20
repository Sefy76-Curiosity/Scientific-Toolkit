"""Embedding software plugins in the main window: which lines count as a plugin's main window, the module proxy,
the setting, and (with real Tk and a display) the scroll holder of EmbeddedWindow."""
import glob, os, sys, types, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from ui import embed_mode as em


class Line(unittest.TestCase):
    def test_main_window_line_matches_only_the_main_window(self):
        yes = ["        self.window = tk.Toplevel(self.app.root)",
               "    self.window = ttk.Toplevel(self.app.root, title='x')"]
        no = ["        dlg = tk.Toplevel(self.app.root)",
              "        self.tip = tk.Toplevel(self.widget)",
              "        self.progress_window = tk.Toplevel(self.window)",
              "        self.window = tk.Toplevel(parent)"]
        for s in yes: self.assertTrue(em.MAIN_WINDOW_LINE.match(s), s)
        for s in no: self.assertFalse(em.MAIN_WINDOW_LINE.match(s), s)

    def test_the_software_plugins_use_that_line(self):
        n = sum(1 for f in glob.glob(os.path.join(ROOT, "plugins", "software", "*.py"))
                if any(em.MAIN_WINDOW_LINE.match(l) for l in open(f, encoding="utf-8", errors="ignore")))
        self.assertGreaterEqual(n, 45)


class FakeToplevel:
    def __init__(self, *a, **k): self.made = True
    def transient(self, m=None): return ("transient", m)


class Proxy(unittest.TestCase):
    def setUp(self):
        self.app = types.SimpleNamespace(settings=types.SimpleNamespace(get=lambda c, k=None: self.value), center=None)
        self.value = False

    def test_attach_replaces_tk_and_ttk_toplevel_only(self):
        tk = types.SimpleNamespace(Toplevel=FakeToplevel, Frame=object, X=5)
        mod = types.SimpleNamespace(tk=tk, ttk=types.SimpleNamespace(Toplevel=FakeToplevel))
        self.assertTrue(em.attach(mod, self.app, "p"))
        self.assertIsNot(mod.tk.Toplevel, FakeToplevel)
        self.assertTrue(issubclass(mod.tk.Toplevel, FakeToplevel))      # isinstance checks keep working
        self.assertEqual(mod.tk.X, 5); self.assertIs(mod.tk.Frame, object)
        self.assertFalse(em.attach(mod, self.app, "p"))                 # second call does nothing

    def test_setting_off_gives_a_normal_window(self):
        mod = types.SimpleNamespace(tk=types.SimpleNamespace(Toplevel=FakeToplevel))
        em.attach(mod, self.app, "p")
        w = mod.tk.Toplevel(self.app)
        self.assertTrue(w.made)

    def test_setting_is_off_unless_true(self):
        for v, exp in ((None, False), (False, False), ("yes", False), (True, True)):
            self.value = v; self.assertEqual(em.enabled(self.app), exp)


class Source(unittest.TestCase):
    def test_wired_into_loader_settings_and_dialog(self):
        s = open(os.path.join(ROOT, "Scientific-Toolkit.py"), encoding="utf-8").read()
        self.assertIn("embed_mode.attach(module, self, plugin_id)", s)
        st = open(os.path.join(ROOT, "features", "settings_manager.py"), encoding="utf-8").read()
        self.assertIn('"embed_software_plugins": False', st)
        self.assertIn("self.ui_embed.get()", st)


try:
    import tkinter as tk
    _r = tk.Tk(); _r.destroy(); HAVE_TK = True
except Exception:
    HAVE_TK = False


@unittest.skipUnless(HAVE_TK, "needs tkinter and a display")
class Holder(unittest.TestCase):
    def test_scrollbars_only_when_the_tool_is_bigger_than_the_area(self):
        import tkinter as tk
        from ui.embedded_window import EmbeddedWindow
        root = tk.Tk(); root.geometry("600x400")
        area = tk.Frame(root); area.pack(fill="both", expand=True)

        class Center:
            embed_area = area; _embedded_current = None
            def show_embedded(s, win): s._embedded_current = win; win.pack(fill="both", expand=True)
            def hide_embedded(s): s._embedded_current = None
        try:
            win = EmbeddedWindow(types.SimpleNamespace(center=Center()), "t")
            tk.Frame(win, width=1500, height=200).pack()
            root.update(); win._fit(); root.update()
            self.assertTrue(win._hsb.winfo_ismapped())          # too wide -> horizontal bar
            self.assertFalse(win._vsb.winfo_ismapped())
            for c in win.winfo_children(): c.destroy()
            tk.Frame(win, width=100, height=100).pack()
            win.configure(menu=object())                          # ignored, no error
            root.update(); win._fit(); root.update()
            self.assertFalse(win._hsb.winfo_ismapped())
            self.assertEqual(win.title(), "t")
        finally:
            root.destroy()


if __name__ == "__main__":
    unittest.main(verbosity=1)
