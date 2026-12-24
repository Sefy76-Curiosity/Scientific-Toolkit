"""Tk-free tests: pip names, auto/ask split, required-import scan, external tool detection and plans."""
import os, sys, importlib.util
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

def load(name):
    p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "engines", name + ".py")
    spec = importlib.util.spec_from_file_location("_t_" + name, p)
    m = importlib.util.module_from_spec(spec); sys.modules[spec.name] = m; spec.loader.exec_module(m); return m

dr = load("dependency_rules"); xt = load("external_tools")
fails = []
def check(label, cond):
    if not cond: fails.append(label)
    print(("ok   " if cond else "FAIL ") + label)

check("alias PIL", dr.pip_name("PIL") == "pillow")
check("alias cv2/sklearn/bs4", [dr.pip_name(x) for x in ("cv2", "sklearn", "bs4")] == ["opencv-python", "scikit-learn", "beautifulsoup4"])
a, k = dr.split_auto(["numpy", "PIL", "pyrtklib", "reda", "some-unknown-pkg"])
check("auto list: well-known and our own plugins' packages", a == ["numpy", "pillow", "pyrtklib", "reda"])
check("ask list: anything else", k == ["some-unknown-pkg"])
import json as _json
_ask = {}
for _e in _json.load(open("plugins/plugins.json", encoding="utf-8")):
    if _e.get("category") != "downloaded":
        _x = [r for r in _e.get("requires", []) if not dr.is_not_pip(r)]
        if _x and dr.split_auto(_x)[1]:
            _ask[_e["id"]] = dr.split_auto(_x)[1]
check("no plugin that ships with the toolkit ever makes the user confirm a package: %s" % _ask, not _ask)
src = '''import numpy
import os.path
try:
    import seaborn
except ImportError:
    seaborn = None
def f():
    import scipy
from pandas import DataFrame
if True:
    import requests
from . import x
'''
check("required imports", dr.required_imports(src) == {"numpy", "os", "pandas", "requests"})
check("syntax error -> empty", dr.required_imports("def (") == set())

check("tools_needed requires", xt.tools_needed("x", ["Julia", "numpy", "R"]) == ["julia", "r"])
check("tools_needed extra", xt.tools_needed("ollama_ai", []) == ["ollama"] and xt.tools_needed("petrogenetic_modeling_suite", ["numpy"]) == ["julia"])
check("find on PATH", xt.find_tool("julia", platform="linux", which=lambda e: "/usr/bin/julia") == "/usr/bin/julia")
check("find none", xt.find_tool("julia", platform="linux", which=lambda e: None, globber=lambda p: [], isfile=lambda p: False) is None)
hits = []
def isf(p): hits.append(p); return p.endswith("julia") and ".juliaup" in p
found = xt.find_tool("julia", platform="linux", which=lambda e: None, globber=lambda p: [p.replace("*", "1.10")], isfile=isf)
check("find in known dir", found is not None and ".juliaup" in found)
pl = xt.plan_install("julia", platform="windows", which=lambda m: "C:/winget" if m == "winget" else None)
check("windows julia uses winget", pl.get("cmd", [""])[0] == "winget" and "9NJNWW8PVKMN" in pl["text"])
pl = xt.plan_install("r", platform="linux", which=lambda m: "x" if m in ("apt-get", "pkexec", "sudo") else None)
check("linux R: apt plan, admin, method set", pl.get("admin") and "apt-get install" in pl["text"] and pl["method"] in ("pkexec", "sudo", "root"))
_real = xt.elevation_method
xt.elevation_method = lambda **k: _real(which=k.get("which"), geteuid=lambda: 1000, has_display=True)
pl = xt.plan_install("r", platform="linux", which=lambda m: "x" if m == "dnf" else None)
xt.elevation_method = _real
check("linux R without admin tool -> manual", "cmd" not in pl and "administrator" in pl["manual"])
check("elevation: root", xt.elevation_method(geteuid=lambda: 0) == "root")
check("elevation: pkexec with display", xt.elevation_method(which=lambda m: "x", geteuid=lambda: 1000, has_display=True) == "pkexec")
check("elevation: sudo without display", xt.elevation_method(which=lambda m: "x" if m == "sudo" else None, geteuid=lambda: 1000, has_display=False) == "sudo")
check("elevation: none", xt.elevation_method(which=lambda m: None, geteuid=lambda: 1000, has_display=True) is None)
check("pkexec argv", xt._elevated({"cmd": ["dnf", "install", "-y", "R"], "method": "pkexec"})[:3] == ["pkexec", "sh", "-c"])
check("sudo argv reads password from stdin", xt._elevated({"cmd": "x", "method": "sudo"})[:3] == ["sudo", "-S", "-p"])
pl = xt.plan_install("ollama", platform="linux", which=lambda m: "x")
check("linux ollama: admin script plan", pl.get("admin") and "ollama.com/install.sh" in pl["text"])
pl = xt.plan_install("ollama", platform="windows", which=lambda m: None)
check("no winget -> manual with url", "cmd" not in pl and pl.get("url"))
ok, tail = xt.run_install({"cmd": [sys.executable, "-c", "print('hi')"]})
check("run_install runs", ok and "hi" in tail)
ok, tail = xt.run_install({"cmd": [sys.executable, "-c", "import sys;sys.exit(3)"]})
check("run_install reports failure", not ok)
print("\n%d failed" % len(fails)); sys.exit(1 if fails else 0)
