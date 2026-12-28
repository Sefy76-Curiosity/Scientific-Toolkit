"""Missing-package detection: what is offered to install and what is never offered.

Run: python3 tests/test_dependency_installer.py
"""
import contextlib, io, json, os, sys, tempfile, types, unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
os.chdir(ROOT)

from _stubs import import_with_stubs

di = import_with_stubs("features.dependency_installer")[0][0]


def load_plugin_manager():
    """PluginManager subclasses tk.Toplevel; give the stub a real class so the subclass stays a class."""
    import importlib
    from unittest.mock import MagicMock
    from _stubs import STUB_NAMES
    saved = {n: sys.modules.get(n) for n in STUB_NAMES}
    before = set(sys.modules)
    for n in STUB_NAMES:
        sys.modules[n] = MagicMock(name=n)
    sys.modules["tkinter"].Toplevel = type("Toplevel", (), {})
    try:
        return importlib.import_module("plugins.plugin_manager").PluginManager
    finally:
        for n in STUB_NAMES:
            if saved[n] is None:
                sys.modules.pop(n, None)
            else:
                sys.modules[n] = saved[n]
        for n in set(sys.modules) - before:
            if n.split(".")[0] in ("ui", "features", "plugins"):
                sys.modules.pop(n, None)

NOT_PIP = ["R", "r", "Julia", "julia", "tkinter", "ctypes"]


def all_plugin_ids():
    return {f.stem: True for folder in ("add-ons", "hardware", "software")
            for f in (ROOT / "plugins" / folder).glob("*.py") if f.stem != "__init__"}


class NotPip(unittest.TestCase):
    def test_programs_are_never_pip_packages(self):
        for name in NOT_PIP:
            self.assertTrue(di.is_not_pip(name), name)
        for name in ["numpy", "crtomo-tools", "juliapkg", "pyserial"]:
            self.assertFalse(di.is_not_pip(name), name)

    def test_no_plugin_is_ever_offered_a_program(self):
        with mock.patch.object(di, "_is_installed", return_value=False):   # pretend nothing is installed
            offered = di.find_missing_for_enabled(all_plugin_ids())
        for pid, pkgs in offered.items():
            for p in pkgs:
                self.assertFalse(di.is_not_pip(p), f"{pid} would be offered {p}")
        # the consoles that need R / Julia must not be offered anything because of them
        self.assertNotIn("r_console", offered)
        self.assertNotIn("julia_console", offered)

    def test_failed_import_of_a_console_does_not_offer_the_program(self):
        err = [("add-ons", "julia_console", ModuleNotFoundError("No module named 'x'"))]
        with mock.patch.object(di, "_is_installed", return_value=False):
            got = di.find_missing_packages(err)
        for p in got.get("julia_console", []):
            self.assertFalse(di.is_not_pip(p))

    def test_plugin_manager_check_never_reports_programs(self):
        pm = load_plugin_manager()
        fake = types.SimpleNamespace(IMPORT_MAPPING=pm.IMPORT_MAPPING)
        ok, missing = pm._check_deps(fake, ["R", "Julia", "tkinter", "ctypes"])
        self.assertTrue(ok)
        self.assertEqual(missing, [])


class Hardware(unittest.TestCase):
    def test_geophysics_suite_declares_crtomo_tools(self):
        self.assertIn("crtomo-tools", di._plugin_requires("geophysics_unified_suite"))
        info = json.loads((ROOT / "plugins" / "plugins.json").read_text(encoding="utf-8"))
        text = json.dumps(info)
        self.assertIn("crtomo-tools", text)

    def test_enabled_hardware_suite_is_offered_its_missing_packages(self):
        with mock.patch.object(di, "_is_installed", return_value=False):
            got = di.find_missing_for_enabled({"geophysics_unified_suite": True})
        self.assertIn("crtomo-tools", got["geophysics_unified_suite"])
        self.assertIn("reda", got["geophysics_unified_suite"])

    def test_disabled_hardware_suite_is_not_offered(self):
        with mock.patch.object(di, "_is_installed", return_value=False):
            got = di.find_missing_for_enabled({"geophysics_unified_suite": False})
        self.assertEqual(got, {})

    def test_installed_hyphen_name_is_recognised(self):
        # pip names with a hyphen can never be imported by that name; the installed-package list decides
        with mock.patch("importlib.metadata.version", return_value="0.6.3"):
            self.assertTrue(di.is_installed("crtomo-tools"))

    def test_plugin_manager_recognises_hyphen_names_and_import_alias(self):
        pm = load_plugin_manager()
        self.assertEqual(pm.IMPORT_MAPPING["crtomo-tools"], "crtomo")
        fake = types.SimpleNamespace(IMPORT_MAPPING=pm.IMPORT_MAPPING)
        with mock.patch("importlib.metadata.version", return_value="0.6.3"):
            self.assertEqual(pm._check_deps(fake, ["crtomo-tools"]), (True, []))


class Quiet(unittest.TestCase):
    def test_reda_notices_do_not_reach_the_console(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "reda.py").write_text(
                "import sys\nprint('No module named crtomo.binaries. You need to install this optional dependency')\n"
                "print('No module named crtomo', file=sys.stderr)\n", encoding="utf-8")
            sys.path.insert(0, d)
            sys.modules.pop("reda", None)
            out, err = io.StringIO(), io.StringIO()
            try:
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    mod = import_with_stubs("plugins.hardware.geophysics_unified_suite")[0][0]
            finally:
                sys.path.remove(d)
                sys.modules.pop("reda", None)
            self.assertNotIn("optional dependency", out.getvalue() + err.getvalue())
            self.assertTrue(mod.HAS_REDA)


class SoftwareSuites(unittest.TestCase):
    def test_enabled_software_suite_is_offered_its_missing_packages(self):
        with mock.patch.object(di, "_is_installed", return_value=False):
            got = di.find_missing_for_enabled({"petrogenetic_modeling_suite": True})
        self.assertIn("petthermotools", got["petrogenetic_modeling_suite"])
        self.assertIn("juliapkg", got["petrogenetic_modeling_suite"])

    def test_julia_console_and_r_console_are_offered_nothing(self):
        with mock.patch.object(di, "_is_installed", return_value=False):
            got = di.find_missing_for_enabled({"julia_console": True, "r_console": True})
        self.assertEqual(got, {})


def load_petro(fake_ptt_source):
    """Import the Petrogenetic suite with a fake petthermotools that prints like the real one."""
    d = tempfile.mkdtemp()
    (Path(d) / "petthermotools.py").write_text(fake_ptt_source, encoding="utf-8")
    sys.path.insert(0, d)
    sys.modules.pop("petthermotools", None)
    sys.modules.pop("plugins.software.petrogenetic_modeling_suite", None)
    out, err = io.StringIO(), io.StringIO()
    # With a real tkinter installed matplotlib's Tk backend would subclass real widgets while tkinter is stubbed
    # for this import; give it a stand-in for the duration of the import.
    import types, unittest.mock as _mock
    backend = types.ModuleType("matplotlib.backends.backend_tkagg")
    backend.FigureCanvasTkAgg = _mock.MagicMock(); backend.NavigationToolbar2Tk = _mock.MagicMock()
    saved = sys.modules.get("matplotlib.backends.backend_tkagg")
    sys.modules["matplotlib.backends.backend_tkagg"] = backend
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            mod = import_with_stubs("plugins.software.petrogenetic_modeling_suite")[0][0]
    finally:
        sys.path.remove(d)
        if saved is None: sys.modules.pop("matplotlib.backends.backend_tkagg", None)
        else: sys.modules["matplotlib.backends.backend_tkagg"] = saved
    return mod, out.getvalue() + err.getvalue()


NOISY_PTT = ("import sys\n"
             "print('you will need to run ptt.activate_petthermotools_env() at the start of each notebook')\n"
             "print('nGibbs not installed', file=sys.stderr)\n"
             "def install_MAGEMinCalc():\n    raise RuntimeError('stop here')\n")


class Petrogenetic(unittest.TestCase):
    def test_petthermotools_notices_are_kept_out_of_the_console(self):
        mod, text = load_petro(NOISY_PTT)
        self.assertNotIn("activate_petthermotools_env", text)
        self.assertNotIn("nGibbs", text)
        self.assertTrue(mod.HAS_PETTERMO)

    def _run(self, answer):
        mod, _ = load_petro(NOISY_PTT)
        suite = object.__new__(mod.PetrogeneticModelingSuitePlugin)
        suite.window = mock.MagicMock()
        suite._ui_queue = mock.MagicMock()
        suite._ui_queue.put.side_effect = lambda fn: fn()                  # run at once
        suite.window.after.side_effect = lambda ms, fn=None: fn() if fn else None   # run at once
        suite.status_var = mock.MagicMock()
        suite.julia_status_label = mock.MagicMock()
        suite.melts_T_start_var = suite.melts_T_end_var = mock.MagicMock()
        suite.melts_steps_var = suite.melts_pressure_var = mock.MagicMock()
        suite.melts_fo2_var = suite.melts_fo2_offset_var = mock.MagicMock()
        suite.melts_calc_type_var = suite.melts_model_var = mock.MagicMock()
        mod.messagebox.askyesno = mock.MagicMock(return_value=answer)
        mod.messagebox.showerror = mock.MagicMock()
        installs = []
        sys.modules["petthermotools"].install_MAGEMinCalc = lambda: installs.append(1) or (_ for _ in ()).throw(RuntimeError("stop"))
        with mock.patch.object(mod.PetrogeneticModelingSuitePlugin, "_julia_env_is_ready", return_value=False), \
             mock.patch.object(suite, "_validate_magemin_inputs", return_value=True, create=True):
            suite._run_magemin_thread()
        return mod, installs

    def test_magemin_setup_is_offered_and_skipped_on_no(self):
        mod, installs = self._run(False)
        self.assertEqual(mod.messagebox.askyesno.call_count, 1)
        self.assertEqual(installs, [])
        self.assertFalse(mod.messagebox.showerror.called)        # no more dead-end error

    def test_magemin_setup_runs_only_after_yes(self):
        mod, installs = self._run(True)
        self.assertEqual(installs, [1])


class InstallDialog(unittest.TestCase):
    def test_window_takes_the_theme_colour(self):
        tk_mod, ttk_mod = mock.MagicMock(name="tkinter"), mock.MagicMock(name="ttk")
        tk_mod.ttk = ttk_mod
        ttk_mod.Style.return_value.lookup.return_value = "#222222"
        win = tk_mod.Toplevel.return_value
        with mock.patch.dict(sys.modules, {"tkinter": tk_mod, "tkinter.ttk": ttk_mod}), \
             mock.patch.object(di.threading, "Thread"):
            di.install_packages(object(), ["crtomo-tools"], lambda ok, tail: None)
        ttk_mod.Style.return_value.lookup.assert_called_with("TFrame", "background")
        win.configure.assert_any_call(bg="#222222")
        # the contents sit on a themed frame, not directly on the bare window
        ttk_mod.Frame.assert_called_once_with(win)

    def test_dialog_still_opens_when_the_theme_lookup_fails(self):
        tk_mod, ttk_mod = mock.MagicMock(), mock.MagicMock()
        tk_mod.ttk = ttk_mod
        ttk_mod.Style.side_effect = RuntimeError("no theme")
        with mock.patch.dict(sys.modules, {"tkinter": tk_mod, "tkinter.ttk": ttk_mod}), \
             mock.patch.object(di.threading, "Thread"):
            di.install_packages(object(), ["x"], lambda ok, tail: None)
        self.assertTrue(tk_mod.Toplevel.called)


if __name__ == "__main__":
    unittest.main(verbosity=2)
