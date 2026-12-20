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


if __name__ == "__main__":
    unittest.main(verbosity=2)
