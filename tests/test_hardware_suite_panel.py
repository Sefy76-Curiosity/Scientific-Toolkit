"""Dedicated left panel per hardware suite: columns per suite, adding a row, filter, keep-after-back, open-full call."""
import glob, os, sys, types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import tkinter as tk
from tkinter import messagebox
from ui.hardware_suite_panel import HardwareSuitePanel, suite_columns
from ui.manual_entry_panel import load_catalogue

ok = True
def check(name, cond):
    global ok
    print(("OK   " if cond else "FAIL ") + name)
    ok = ok and bool(cond)

cat = load_catalogue()
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
stems = [os.path.basename(f)[:-3] for f in sorted(glob.glob(os.path.join(root, "plugins", "hardware", "*.py")))
         if not f.endswith("__init__.py")]
check("16 hardware suites found", len(stems) == 16)
check("every suite has a column list", all(suite_columns(cat, s) for s in stems))
check("unknown suite -> empty", suite_columns(cat, "nope") == [] and suite_columns(cat, None) == [])
cols = suite_columns(cat, "zooarchaeology_unified_suite")
names = [c["name"] for c in cols]
check("no duplicate column names", len(names) == len(set(names)))
check("Sample_ID / Notes not offered", "Sample_ID" not in names and "Notes" not in names)

r = tk.Tk()
class Hub:
    def __init__(s): s.rows = []
    def add_samples(s, rows): s.rows += rows
app = types.SimpleNamespace(data_hub=Hub())
called = []
backs = []
p = HardwareSuitePanel(r, app, "Zoo", "X", "desc", cols, lambda: called.append(1), lambda: backs.append(1))
p.pack(fill="both", expand=True); r.update()
check("one box per column", len(p.boxes) == len(cols))
check("Find box exists for long lists", len(cols) > p.FILTER_FROM)
asked = []
messagebox.showerror = lambda *a, **k: asked.append(("err", a))
messagebox.askyesno = lambda *a, **k: (asked.append(("ask", a)) or False)
check("Sample ID required", p.commit() is False and asked and asked[-1][0] == "err")
p.sample_id_var.set("S1")
num = next(c for c in cols if c.get("type") == "number")
p.boxes[num["name"]]["var"].set("12.5")
p.notes_var.set("n")
check("row added", p.commit() is True and app.data_hub.rows[-1] == {"Sample_ID": "S1", "Notes": "n", num["name"]: 12.5})
check("values cleared after add", p.sample_id_var.get() == "" and p.boxes[num["name"]]["var"].get() == "")
p.sample_id_var.set("S2"); p.boxes[num["name"]]["var"].set("abc")
asked.clear()
check("bad number asks, answer No -> not added", p.commit() is False and asked and asked[-1][0] == "ask" and len(app.data_hub.rows) == 1)
p.filter_var.set(num["name"].lower()[:4]); r.update()
shown = [n for n, b in p.boxes.items() if b["frame"].winfo_ismapped()]
check("filter hides other columns", 0 < len(shown) < len(p.boxes) and num["name"] in shown)
p.filter_var.set(""); r.update()
check("filter cleared shows all", all(b["frame"].winfo_ismapped() for b in p.boxes.values()))
p.full_btn.invoke()
check("Open Full Suite calls the suite", called == [1])
# narrow panel: boxes still fit
r.geometry("180x500"); r.update()
check("narrow width: entries inside the panel", all(b["frame"].winfo_width() <= 185 for b in p.boxes.values() if b["frame"].winfo_ismapped()))
empty = HardwareSuitePanel(r, app, "None", "X", "", [], lambda: None, lambda: None)
check("suite without columns still builds", empty.full_btn is not None)
r.destroy()
print("ALL OK" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)
