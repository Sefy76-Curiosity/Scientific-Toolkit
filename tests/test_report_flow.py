"""_report_plugin_errors flow with stubs: well-known package -> installed without asking; unknown -> asked first."""
import os, sys, types, importlib.util
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(root); sys.path.insert(0, root)
src = open("Scientific-Toolkit.py", encoding="utf-8").read()
a = src.index("    def _report_plugin_errors"); b = src.index("    def _load_plugins(self):")
import textwrap, json
from tkinter import messagebox
ns = {"json": json, "messagebox": messagebox}
exec("class A:\n" + src[a:b], ns)
A = ns["A"]
import features.dependency_installer as di
log = {"asked": [], "installed": [], "info": [], "ext": 0, "err": 0}
di.find_missing_packages = lambda errors: {"p_known": ["numpy", "PIL"], "p_odd": ["some-unknown-pkg"]}
di.find_missing_for_enabled = lambda en: {}
di.install_packages = lambda parent, pk, cb: (log["installed"].append(list(pk)), cb(True, ""))
messagebox.askyesno = lambda t, m, **k: (log["asked"].append(m), True)[1]
messagebox.showinfo = lambda t, m, **k: log["info"].append(m)
messagebox.showerror = lambda *a, **k: None
messagebox.showwarning = lambda *a, **k: None
app = A()
app.root = None; app.enabled_plugins = {"p_known": True, "p_odd": True}
app._plugin_load_errors = []
app._dependency_settings = lambda: {}
app._offer_external_tools = lambda p, force=False: log.__setitem__("ext", log["ext"] + 1)
app._show_load_errors = lambda e, p: None
app._load_plugins = lambda: None
app._report_plugin_errors()
fails = []
def check(l, c):
    if not c: fails.append(l)
    print(("ok   " if c else "FAIL ") + l)
check("well-known installed first, mapped to pip name", log["installed"][0] == ["numpy", "pillow"])
check("unknown asked, then installed", len(log["asked"]) == 1 and "some-unknown-pkg" in log["asked"][0] and "numpy" not in log["asked"][0] and log["installed"][1] == ["some-unknown-pkg"])
check("external tool offer reached once", log["ext"] == 1)
check("restart notice for plugins that loaded", len(log["info"]) == 1)
print("%d failed" % len(fails)); sys.exit(1 if fails else 0)
