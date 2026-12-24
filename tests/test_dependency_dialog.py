import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import tkinter as tk
from features import external_tools_dialog as d
fails = []
def check(l, c):
    if not c: fails.append(l)
    print(("ok   " if c else "FAIL ") + l)
req = {"a": ["Julia", "numpy"], "b": ["R"], "c": []}
m = d.missing_tools({"a": True, "b": True, "c": True, "off": False}, lambda p: req.get(p, []), find=lambda t: None)
check("missing lists enabled only", m == {"julia": ["a"], "r": ["b"]})
m = d.missing_tools({"a": True, "b": True}, lambda p: req[p], find=lambda t: "/x" if t == "julia" else None)
check("found tool not listed", m == {"r": ["b"]})
m = d.missing_tools({"a": True, "b": True}, lambda p: req[p], find=lambda t: None, skip=["r"])
check("skip honoured", m == {"julia": ["a"]})
check("percent from curl bar", d.parse_percent("######                 27.4%") == 27.4)
check("percent from winget", d.parse_percent("  ██████  45%") == 45.0)
check("no percent", d.parse_percent(">>> Downloading ollama") is None and d.parse_percent("") is None)
root = tk.Tk()
win = d.show_dialog(root, {"julia": ["a"], "ollama": ["ollama_ai"]})
root.update()
check("dialog opens", win.winfo_exists() and win.winfo_reqwidth() < 900)
import sys as _s, time
from engines import external_tools as xt
plan = {"cmd": [_s.executable, "-c", "import time\nfor i in (10,50,100):\n print('######',i,'%',flush=True); time.sleep(0.5)"]}
box = win.winfo_children()[0]
import tkinter.ttk as ttk
btn = ttk.Button(win); st = ttk.Label(win); bar = ttk.Progressbar(win); dl = ttk.Label(win)
d._install(win, "julia", plan, btn, st, bar, dl)
t0 = time.time(); seen = []
while time.time() - t0 < 6 and "Installed" not in st.cget("text") and "did not" not in st.cget("text") and "not found" not in st.cget("text"):
    root.update(); time.sleep(0.05)
    if str(bar.cget("mode")) == "determinate": seen.append(float(bar["value"]))
check("bar became determinate and reached values", bool(seen) and max(seen) >= 50)
check("detail line shows output", "%" in dl.cget("text"))
win.destroy(); root.destroy()
print("%d failed" % len(fails)); sys.exit(1 if fails else 0)
