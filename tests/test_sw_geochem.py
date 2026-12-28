"""LA-ICP-MS quantification / reference values / U-Pb ratios and geochemical explorer statistics.
Run: xvfb-run -a python tests/test_sw_geochem.py"""
import os, sys, importlib.util
import tkinter as tk
from tkinter import messagebox
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))

def load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, "..", "plugins", "software", name + ".py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m

bad = []
def check(name, ok):
    print("OK  " if ok else "FAIL", name)
    if not ok:
        bad.append(name)

shown = []
for n in ("showinfo", "showwarning", "showerror"):
    setattr(messagebox, n, lambda t, m, _n=n, **k: shown.append((_n, t, m)))

root = tk.Tk(); root.withdraw()
lp = load("laicpms_pro")

class App:
    samples = []
    def __init__(self): self.root = root

p = lp.LAICPMSProPlugin(App())
p.open_window(); root.update()
RM = p.REFERENCE_MATERIALS

# printed values: GeoReM preferred (Jochum 2011), Horstwood 2016, Wiedenbeck 1995, Piazolo 2017
for el, v in {"Ti": 452, "La": 440, "Ce": 453, "Eu": 447, "U": 461.5, "Th": 457.2, "Sr": 515.5}.items():
    check(f"NIST 610 {el}={v}", RM["NIST 610"]["values"][el] == v)
for el, v in {"Ba": 39.3, "Dy": 35.5, "Ta": 37.6, "U": 37.38, "Pb": 38.57}.items():
    check(f"NIST 612 {el}={v}", RM["NIST 612"]["values"][el] == v)
for rm, sio2 in (("NIST 610", 69.7), ("NIST 612", 72.1)):
    check(f"{rm} Si from SiO2", abs(RM[rm]["values"]["Si"] - sio2 * 1e4 * 28.0855 / 60.083) < 60)
g, z = RM["GJ-1 (Zircon)"]["values"], RM["91500 (Zircon)"]["values"]
check("GJ-1 ages", (g["Pb206_U238_age"], g["Pb207_Pb206_age"]) == (601.86, 607.70))
check("GJ-1 U/Th/Hf", (g["U"], g["Th"], g["Hf"]) == (284, 9.8, 6681))
check("91500 ages", (z["Pb206_U238_age"], z["Pb207_Pb206_age"]) == (1062.4, 1065.4))

# synthetic run: blank 0-9 s, signal 10-30 s
t = np.arange(0, 31.0)
blank = np.where(t % 2 == 0, 90.0, 110.0)
def run(sample_id, levels):
    d = {"Time": t}
    for el, lv in levels.items():
        d[el] = np.where(t >= 10, lv + blank, blank)
    p.raw_data = pd.DataFrame(d); p.time_col = "Time"; p.synthetic_time = False
    p.element_listbox.delete(0, tk.END)
    for el in levels:
        p.element_listbox.insert(tk.END, el)
    p.element_listbox.selection_set(0, tk.END)
    p.baseline_start_var.set(0); p.baseline_end_var.set(9)
    p.signal_start_var.set(10); p.signal_end_var.set(30)
    p.sample_id_var.set(sample_id)
    p._process_signal()

def quant():
    p._calculate_concentrations()
    return {p.quant_tree.item(i)["values"][0]: p.quant_tree.item(i)["values"] for i in p.quant_tree.get_children()}

p.smooth_var.set(True)
run("unknown-1", {"Si29": 20000.0, "La139": 2200.0})
check("sample SD (N-1) of blank", abs(p.results_df["Baseline_std"][0] - np.std(blank[:10], ddof=1)) < 1e-9)
check("smoothing does not alter statistics", abs(p.results_df["Std_cps"][0] - np.std(blank[10:], ddof=1)) < 1e-9)
shown.clear()
check("no standard measured -> no numbers", quant() == {} and shown[-1][1] == "Standard not measured")

run("NIST SRM 610", {"Si29": 40000.0, "La139": 4400.0})
run("unknown-1", {"Si29": 20000.0, "La139": 2200.0})
net_std = p.processed_runs["nist610"]["La139"]["net"]
net = p.processed_runs["unknown1"]["La139"]["net"]
p.cal_type_var.set("external")
q = quant()
exp = net / net_std * 440
check("external calibration", abs(float(q["La139"][3]) - exp) < 0.06)
check("2SD is measured scatter, not 10%", abs(float(q["La139"][4]) - 2 * exp * np.std(blank[10:], ddof=1) / net) < 0.1)
dl = 3 * np.std(blank[:10], ddof=1) / (net_std / 440)
check("DL = 3 sigma / sensitivity", abs(float(q["La139"][5]) - dl) < 0.01)

p.cal_type_var.set("internal"); p.is_elem_var.set("Si"); p.is_conc_var.set(0)
check("internal standard needs a concentration", quant() == {})
p.is_conc_var.set(200000)
q = quant()
si_s, si_r = p.processed_runs["unknown1"]["Si29"]["net"], p.processed_runs["nist610"]["Si29"]["net"]
exp = (net / si_s) / (net_std / si_r) * 440 / 325800 * 200000
check("internal standard formula", abs(float(q["La139"][3]) / exp - 1) < 1e-3)
p.cal_type_var.set("addition")
check("standard addition refused", quant() == {})

for sub in (True, False):
    p.subtract_baseline_var.set(sub)
    run("z", {"206Pb": 1000.0, "207Pb": 60.0, "238U": 10000.0})
    (_, x, y), = p._upb_spot_ratios()
    r = p.processed_runs["z"]
    check(f"blank subtracted exactly once (subtract={sub})",
          abs(x - r["238U"]["net"] / r["206Pb"]["net"]) < 1e-9 and abs(y - r["207Pb"]["net"] / r["206Pb"]["net"]) < 1e-9
          and abs(x - 10) < 0.01)

# concordia uses Jaffey decay constants and 137.818
p._calculate_upb_ages()
xc, yc = p.upb_ax.lines[0].get_data()
tt = np.log(1 + 1 / xc) / 1.55125e-10
check("concordia 207/206", np.allclose(yc, (np.exp(9.8485e-10 * tt) - 1) * xc / 137.818))

shown.clear(); p.synthetic_time = True; p.results_df = None
p._process_signal()
check("rows without time axis are not processed", p.results_df is None and shown[-1][1] == "No time axis")

shown.clear()
p.ref_materials["X"] = {"type": "Glass", "reference": "x" * 40, "values": {"La": 1.0}}
from tkinter import filedialog
import tempfile
out = os.path.join(tempfile.mkdtemp(), "rm.csv")
filedialog.asksaveasfilename = lambda **k: out
p._export_references()
check("reference export writes a file", os.path.exists(out) and "X" in set(pd.read_csv(out)["Material_Name"]))

ge = load("geochemical_explorer")
e = ge.GeochemicalExplorerPlugin(App())
check("nan/inf rejected", e._safe_float("nan") is None and e._safe_float("inf") is None and e._safe_float("2") == 2)
e.samples = [{"g": "a", "v": v} for v in (1, 2, 3, 4)] + [{"g": "b", "v": v} for v in (2, 4, 6, 8)]
got = {}
e._show_test_results = lambda *a: got.update(a[5])
class V:
    def __init__(s, v): s.v = v
    def get(s): return s.v
e.stats_group_var, e.stats_var1_var = V("g"), V("v")
e._run_anova()
check("group SD is sample SD", abs(got["a"]["std"] - np.std([1, 2, 3, 4], ddof=1)) < 1e-12)

root.destroy()
if bad:
    print(f"{len(bad)} FAILED"); sys.exit(1)
print("ALL PASSED")
