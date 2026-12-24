"""Rheology and mechanical-test tools (rh_*): known-answer checks. Run from the Toolkit folder:  xvfb-run -a python tests.py
"""
import os, sys, types, tempfile, threading, importlib.util
from pathlib import Path
root_dir = "/home/claude/work/v5"
os.chdir(root_dir); sys.path.insert(0, root_dir)
import numpy as np
import tkinter as tk
from fastapi.testclient import TestClient
spec = importlib.util.spec_from_file_location("sm", "plugins/add-ons/server_mode.py")
sm = importlib.util.module_from_spec(spec); spec.loader.exec_module(sm)
from engines import phone_tools as T

fails = []
def check(l, c):
    if not c: fails.append(l)
    print(("ok   " if c else "FAIL ") + l)

class Hub:
    def __init__(self, rows): self.rows = rows; self.id_to_index = {}; self.observers = []
    def get_all(self): return self.rows
    def register_observer(self, o): self.observers.append(o)

root = tk.Tk()
hub = Hub([{"Sample_ID": "A1", "Zr_ppm": 5}])
app = types.SimpleNamespace(root=root, data_hub=hub, center=types.SimpleNamespace(_refresh=lambda: None))
tmp = Path(tempfile.mkdtemp(prefix="tk_tools_"))
p = sm.ServerModePlugin(app); p.password = "secret-pw"
p.photo_dir = tmp / "field_photos"; p.state_file = tmp / "config" / "synced.json"; p.synced = None
stop = threading.Event()
def pump():
    while not stop.is_set():
        try: p._ui_q.get(timeout=0.05)()
        except Exception: pass
threading.Thread(target=pump, daemon=True).start()
c = TestClient(p._create_app())
H = {"Authorization": "Bearer " + c.post("/api/login", json={"password": "secret-pw"}).json()["token"]}

def run(tool, params):
    return c.post("/api/tools/run", headers=H, json={"tool": tool, "params": params})

def tables(r):
    out = []
    for b in r.json()["blocks"]:
        if b["type"] == "table":
            out.append([dict(zip(b["columns"], row)) for row in b["rows"]])
    return out

def flow_params(tool_model, kind="Viscosity (Pa.s)"):
    return {"shear_rate": "g", "response": "y", "kind": kind, "model": tool_model}

def got(r, model):
    return {d["Parameter"]: float(d["Value"]) for d in tables(r)[1] if d["Model"] == model}

ms = T._plugin("materials_science_analysis_suite")
RA, TA, DA = ms.RheologyAnalyzer, ms.TensileAnalyzer, ms.DMAAnalyzer

# ---- the tools are listed, with their plugin and field
lst = c.get("/api/tools", headers=H).json()
hub.rows[:] = [{"g": "1", "y": "2"}] * 6
check("rh_ tools are listed by the server and carry the Materials Science plugin and field",
      {"rh_flow", "rh_tensile", "rh_shiftfit", "rh_tts"} <= {t_["id"] for t_ in lst} and
      all(T._BY_ID[i]["plugin"] == "Materials Science Analysis Suite" and T._BY_ID[i]["field"] == "Materials Science" and T._BY_ID[i]["plugin_file"] == "materials_science_analysis_suite"
          for i in ("rh_flow", "rh_tensile", "rh_shiftfit", "rh_tts")))

# ---- flow curves: noise-free synthetic data with known parameters must be recovered
g = np.logspace(-2, 3, 40)
def rows_for(tau=None, eta=None):
    y = eta if eta is not None else tau
    return [{"g": repr(float(a)), "y": repr(float(b))} for a, b in zip(g, y)]
def close(a, b, rel=1e-4): return abs(a - b) <= rel * abs(b)

hub.rows[:] = rows_for(eta=5.0 * g**(0.6 - 1))
r = got(run("rh_flow", flow_params("Power law")), "Power law")
check("power law: K = 5 and n = 0.6 recovered from viscosity", close(r["K (Pa.s^n)"], 5) and close(r["n"], 0.6))
hub.rows[:] = rows_for(tau=5.0 * g**0.6)
r = got(run("rh_flow", flow_params("Power law", "Shear stress (Pa)")), "Power law")
check("power law: the same K and n from shear stress", close(r["K (Pa.s^n)"], 5) and close(r["n"], 0.6))
hub.rows[:] = rows_for(tau=10 + 0.5 * g)
r = got(run("rh_flow", flow_params("Bingham", "Shear stress (Pa)")), "Bingham")
check("Bingham: tau_0 = 10 Pa and eta_p = 0.5 Pa.s recovered", close(r["tau_0 (Pa)"], 10) and close(r["eta_p (Pa.s)"], 0.5))
hub.rows[:] = rows_for(tau=(np.sqrt(4.0) + np.sqrt(0.09 * g))**2)
r = got(run("rh_flow", flow_params("Casson", "Shear stress (Pa)")), "Casson")
check("Casson: tau_0 = 4 Pa and eta_c = 0.09 Pa.s recovered (sqrt tau = sqrt tau_0 + sqrt(eta_c g))", close(r["tau_0 (Pa)"], 4) and close(r["eta_c (Pa.s)"], 0.09))
hub.rows[:] = rows_for(tau=10 + 2 * g**0.7)
r = got(run("rh_flow", flow_params("Herschel-Bulkley", "Shear stress (Pa)")), "Herschel-Bulkley")
check("Herschel-Bulkley: tau_0 = 10, K = 2, n = 0.7 recovered", close(r["tau_0 (Pa)"], 10) and close(r["K (Pa.s^n)"], 2) and close(r["n"], 0.7))
eta_cy = 0.5 + (100 - 0.5) * (1 + (2.0 * g)**2.0)**((0.4 - 1) / 2.0)
hub.rows[:] = rows_for(eta=eta_cy)
r = got(run("rh_flow", flow_params("Carreau-Yasuda")), "Carreau-Yasuda")
check("Carreau-Yasuda: eta_0 100, eta_inf 0.5, lambda 2, a 2, n 0.4 recovered",
      close(r["eta_0 (Pa.s)"], 100) and close(r["eta_inf (Pa.s)"], 0.5) and close(r["lambda (s)"], 2) and close(r["a"], 2) and close(r["n"], 0.4))
hub.rows[:] = rows_for(eta=eta_cy)[::-1]
r2 = run("rh_flow", flow_params("Carreau-Yasuda"))
check("Carreau-Yasuda: rows in descending shear rate give the same answer (they used to fail)", r2.status_code == 200 and close(got(r2, "Carreau-Yasuda")["eta_0 (Pa.s)"], 100))
hub.rows[:] = rows_for(eta=1.0 + (50 - 1.0) / (1 + (3.0 * g)**0.8))
r = got(run("rh_flow", flow_params("Cross")), "Cross")
check("Cross: eta_0 50, eta_inf 1, K 3, m 0.8 recovered", close(r["eta_0 (Pa.s)"], 50) and close(r["eta_inf (Pa.s)"], 1) and close(r["K (s)"], 3) and close(r["m"], 0.8))
hub.rows[:] = rows_for(tau=10 + 2 * g**0.7)
ra = run("rh_flow", flow_params("All", "Shear stress (Pa)"))
r2all = {d["Model"]: float(d["R squared (shear stress)"]) for d in tables(ra)[0]}
check("all models: the true model (Herschel-Bulkley) has R squared 1 and Bingham, which is wrong for n = 0.7, is lower", r2all["Herschel-Bulkley"] > 0.999999 and r2all["Bingham"] < r2all["Herschel-Bulkley"])
hub.rows[:] = rows_for(eta=5.0 * g**(-0.4))[:4]
check("flow: fewer than 5 points is refused", run("rh_flow", flow_params("Power law")).status_code == 422)
# the model curves returned by the plugin are viscosities (they were shear stresses for power law and Herschel-Bulkley, so plots against viscosity were wrong)
f = RA.fit_flow(g, 5.0 * g**(0.6 - 1), "Power Law")
check("plugin: the power-law model curve is a viscosity (K g^(n-1)), the same quantity that was fitted", np.allclose(f["func"](g, *f["params"]), 5.0 * g**(-0.4), rtol=1e-8))
f = RA.fit_flow(g, (10 + 2 * g**0.7) / g, "Herschel-Bulkley")
check("plugin: the Herschel-Bulkley model curve is a viscosity (tau / g)", np.allclose(f["func"](g, *f["params"]), (10 + 2 * g**0.7) / g, rtol=1e-6))
# the covariance is the regression's own: compare with numpy's polyfit covariance on noisy data
rng = np.random.default_rng(1)
en = 5.0 * g**(-0.4) * np.exp(rng.normal(0, 0.05, len(g)))
f = RA.fit_flow(g, en, "Power Law")
pf, pc = np.polyfit(np.log(g), np.log(en), 1, cov=True)
check("plugin: the power-law covariance equals numpy polyfit's (it was a fixed 5 % of each value)", abs(f["cov"][1, 1] - pc[0, 0]) < 1e-9 * pc[0, 0] and abs(f["n"] - (pf[0] + 1)) < 1e-9)

# ---- tensile test. Bilinear curve: E = 200000 MPa to 300 MPa at strain 0.0015, then 2000 MPa hardening to a peak at strain 0.05, then a fall to 350 at 0.08.
# Exact 0.2 % offset yield: 200000 (e - 0.002) = 300 + 2000 (e - 0.0015)  ->  e = 697/198000, stress = 200000 (e - 0.002) = 304.0404
e = np.round(np.arange(0, 0.0501, 0.0001), 6)
s = np.where(e <= 0.0015, 200000 * e, 300 + 2000 * (e - 0.0015))
e = np.concatenate([e, np.linspace(0.0505, 0.08, 20)]); s = np.concatenate([s, np.linspace(s[-1] - 1, 350, 20)])
exact_sy = 200000 * (697 / 198000 - 0.002)
def tens(e_, s_, **kw):
    hub.rows[:] = [{"e": repr(float(a * 100)), "s": repr(float(b))} for a, b in zip(e_, s_)]
    prm = {"strain": "e", "stress": "s", "strain_unit": "percent", "window": "10-40% of the peak stress", "offset": "0.2"}; prm.update(kw)
    return run("rh_tensile", prm)
def tq(r): return {d["Quantity"]: d["Value"] for d in tables(r)[0]}
q = tq(tens(e, s))
check("tensile: E = 200000, UTS = 397 recovered", close(float(q["Young's modulus E (stress unit per unit strain)"]), 200000, 1e-6) and close(float(q["Ultimate tensile strength (peak engineering stress)"]), 397, 1e-6))
check("tensile: the 0.2 % offset yield is the analytic 304.04 MPa, not the last stress of the record (350)", abs(float(q["0.2% offset yield strength"]) - exact_sy) < 1e-3)
check("tensile: true stress at the peak = 397 x 1.05 and true strain = ln 1.05", close(float(q["True stress at the peak"]), 397 * 1.05, 1e-4) and close(float(q["True strain at the peak"]), np.log(1.05), 1e-4))
q = tq(tens(e + 0.0005, s))      # the whole curve moved 0.0005 right (a toe): the yield stress must not change
check("tensile: a toe (curve shifted in strain) leaves E and the offset yield unchanged", close(float(q["Young's modulus E (stress unit per unit strain)"]), 200000, 1e-6) and abs(float(q["0.2% offset yield strength"]) - exact_sy) < 1e-3)
q = tq(tens(e, s, offset="0.5"))
# 200000 (e - 0.005) = 300 + 2000 (e - 0.0015) -> e = 1297/198000
check("tensile: the 0.5 % offset yield is the analytic value", abs(float(q["0.5% offset yield strength"]) - 200000 * (1297 / 198000 - 0.005)) < 0.01)   # the tool prints 5 significant figures
q = tq(tens(e[:20], s[:20]))
check("tensile: a record that stays elastic reports that yield was not reached", "not reached" in q["0.2% offset yield strength"])
# Ramberg-Osgood construction: strain = s/E + 0.002 (s/300)^10 has plastic strain exactly 0.002 at 300 MPa, so the 0.2 % offset yield is 300 by construction
sg = np.linspace(0, 400, 4001); eg = sg / 200000 + 0.002 * (sg / 300)**10
check("plugin: construction with plastic strain 0.002 at 300 MPa gives an offset yield of 300 (with the true E)", abs(TA.yield_strength_offset(eg, sg, 200000.0) - 300) < 1e-3)
q = tq(tens(eg, sg))
check("tensile tool: the same curve gives about 300 with E fitted from a window (E slightly low as the plastic part is not zero)", abs(float(q["0.2% offset yield strength"]) - 300) < 2)
check("tensile: columns that fall (negative slope) are refused", tens(e, -s).status_code == 422)
et, st = TA.true_from_engineering(np.array([0.0, 0.1]), np.array([100.0, 200.0]))
check("true stress and strain: (0.1, 200) gives (ln 1.1, 220)", abs(et[1] - np.log(1.1)) < 1e-12 and abs(st[1] - 220) < 1e-12 and st[0] == 100)

# ---- shift factors. WLF with C1 = 17.44, C2 = 51.6 K about 100 C, and Arrhenius with Ea = 80 kJ/mol about 100 C
Tc = np.array([60., 80, 100, 120, 140, 160])
wl = -17.44 * (Tc - 100) / (51.6 + (Tc - 100))
hub.rows[:] = [{"T": repr(float(a)), "l": repr(float(b))} for a, b in zip(Tc, wl)]
q = tq(run("rh_shiftfit", {"temperature": "T", "log_aT": "l", "temp_unit": "C"}))
check("WLF: C1 = 17.44 and C2 = 51.6 recovered from exact shift factors", close(float(q["WLF C1"]), 17.44, 1e-4) and close(float(q["WLF C2 (K)"]), 51.6, 1e-4))
Tk = Tc + 273.15
la = 80e3 / (8.314462618 * np.log(10)) * (1 / Tk - 1 / 373.15)
hub.rows[:] = [{"T": repr(float(a)), "l": repr(float(b))} for a, b in zip(Tc, la)]
q = tq(run("rh_shiftfit", {"temperature": "T", "log_aT": "l", "temp_unit": "C"}))
check("Arrhenius: Ea = 80 kJ/mol recovered from log10 a_T = Ea/(R ln10)(1/T - 1/T0), R = 8.314462618", close(float(q["Arrhenius activation energy (kJ/mol)"]), 80, 1e-6))
hub.rows[:] = [{"T": repr(float(a + 273.15)), "l": repr(float(b))} for a, b in zip(Tc, la)]
q = tq(run("rh_shiftfit", {"temperature": "T", "log_aT": "l", "temp_unit": "K"}))
check("Arrhenius: the same in kelvin", close(float(q["Arrhenius activation energy (kJ/mol)"]), 80, 1e-6))
hub.rows[:] = [{"T": repr(float(a)), "l": repr(float(b + 0.1))} for a, b in zip(Tc, la)]
check("shift factors without a reference row (log a_T = 0) are refused", run("rh_shiftfit", {"temperature": "T", "log_aT": "l", "temp_unit": "C"}).status_code == 422)

# ---- time-temperature superposition: isotherms are the same curve shifted by a WLF law with C1 = 12, C2 = 90 K about 60 C (not the textbook 17.4/51.6:
# the old code ignored the data and returned its assumed constants). log E = 7 + 0.4 x + 2 tanh(x/3) in the reduced log frequency x.
F = lambda x: 7 + 0.4 * x + 2 * np.tanh(x / 3)
Ts = [30., 40, 50, 60, 70, 80, 90]
true_l = {t: -12.0 * (t - 60) / (90.0 + (t - 60)) for t in Ts}
lf = np.linspace(-2, 2, 17)
hub.rows[:] = [{"T": repr(t), "f": repr(float(10**x)), "E": repr(float(10**F(x + true_l[t])))} for t in Ts for x in lf]
rt = run("rh_tts", {"temperature": "T", "frequency": "f", "modulus": "E", "temp_unit": "C", "reference": "middle"})
tab = tables(rt)[0]
err = max(abs(float(d["log10 a_T"]) - true_l[float(d["Temperature (C)"])]) for d in tab)
check("TTS: the shift factors of 7 isotherms are recovered from the overlapping curves to 0.01 decade", rt.status_code == 200 and err < 0.01)
q = {d["Quantity"]: d["Value"] for d in tables(rt)[1]}
check("TTS: the WLF constants found are those of the data (12, 90), not the textbook 17.4 and 51.6", close(float(q["WLF C1"]), 12, 0.02) and close(float(q["WLF C2 (K)"]), 90, 0.02))
q = {d["Quantity"]: d["Value"] for d in tables(run("rh_tts", {"temperature": "T", "frequency": "f", "modulus": "E", "temp_unit": "C", "reference": "lowest"}))[1]}
check("TTS: the reference can be the lowest isotherm", float(q["Reference temperature (C)"]) == 30.0)
q = {d["Quantity"]: d["Value"] for d in tables(rt)[1]}
check("TTS: curves that superpose exactly have a misfit below 0.005 decade (the rest is linear interpolation of 17 readings)", float(q["Worst rms misfit between neighbouring isotherms (decades of modulus)"]) < 5e-3)
hub.rows[:] = [{"T": repr(t), "f": repr(float(10**x)), "E": repr(float(10**(F(x + true_l[t]) * (1 + 0.15 * i))))} for i, t in enumerate(Ts) for x in lf]
q = {d["Quantity"]: d["Value"] for d in tables(run("rh_tts", {"temperature": "T", "frequency": "f", "modulus": "E", "temp_unit": "C", "reference": "middle"}))[1]}
check("TTS: isotherms of different shape (modulus scaled differently) show a misfit above 0.05 decade", float(q["Worst rms misfit between neighbouring isotherms (decades of modulus)"]) > 0.05)
hub.rows[:] = [{"T": repr(t), "f": repr(float(10**x)), "E": repr(float(10**F(x)))} for t in (30., 40.) for x in lf]
check("TTS: two temperatures are refused (three are needed)", run("rh_tts", {"temperature": "T", "frequency": "f", "modulus": "E", "temp_unit": "C", "reference": "middle"}).status_code == 422)

stop.set(); root.destroy()
print(f"{len(fails)} failed"); sys.exit(1 if fails else 0)
