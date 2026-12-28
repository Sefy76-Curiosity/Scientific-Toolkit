"""DRT against the real pyimpspec API: a synthetic R-(RC) circuit must give one peak at tau = RC. Skips without pyimpspec."""
import sys, os, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    import pyimpspec
except ImportError:
    print("SKIP: pyimpspec not installed"); sys.exit(0)
import importlib.util, types
from hwpanel_helper import Check, ROOT
import numpy as np
import tkinter as tk
from tkinter import messagebox

errors = []
messagebox.showerror = messagebox.showwarning = lambda *a, **k: errors.append(a)
check = Check()
r = tk.Tk()
spec = importlib.util.spec_from_file_location("echem_sw", ROOT / "plugins" / "software" / "electrochemistry_analysis_suite.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
tab = mod.EISAnalysisTab(r, types.SimpleNamespace(root=r), mod.ThreadSafeUI(r))

def wait(done, limit=60):
    end = time.time() + limit
    while not done() and time.time() < end:
        r.update(); time.sleep(0.01)


Rs, R, C = 10.0, 100.0, 1e-4                                   # tau = 0.01 s
f = np.logspace(5, -2, 71)
Z = Rs + R / (1 + 2j * np.pi * f * R * C)
tab.frequency, tab.Z_real, tab.Z_imag = f, Z.real, Z.imag
tab._compute_drt()
wait(lambda: tab.drt_computed or errors)
check(f"DRT computed {errors}", tab.drt_computed and not errors)
if tab.drt_computed:
    peak = tab.drt_tau[np.argmax(tab.drt_gamma)]
    check(f"peak at tau={peak:.4g} s, expected 0.01", 0.005 < peak < 0.02)
    tab.mc_iter_var.set("20")
    tab._mc_drt_uncertainty()
    wait(lambda: str(tab.mc_button.cget("state")) == "normal" and tab.mc_drt_results is not None and len(tab.mc_drt_results) or errors)
    check(f"Monte Carlo ran {errors}", len(tab.mc_drt_results) == 20 and not errors)
    check(f"MC peaks near 0.01 s: {tab.mc_peaks[:3]}", all(0.005 < t < 0.02 for t in tab.mc_peaks))

errors.clear()
tab.Z_real = Z.real[:5]                                        # mismatched lengths: must report, not die
tab._compute_drt()
wait(lambda: errors)
check("a failure reaches the error dialog", errors and errors[0][0] == "DRT Error")
check.finish()
