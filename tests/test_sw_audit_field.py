"""Regression checks for the field/archaeology software plugin audit (no network).
Run: xvfb-run -a python tests/test_sw_audit_field.py"""
import importlib.util, os, sys, traceback, types
import numpy as np
import pandas as pd
import tkinter as tk
from tkinter import messagebox

root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SW = os.path.join(root_dir, "plugins", "software")
sys.path.insert(0, root_dir)
fails = []


def check(label, cond):
    print(("ok   " if cond else "FAIL ") + label)
    if not cond:
        fails.append(label)


def load(name):
    spec = importlib.util.spec_from_file_location("swf_" + name, os.path.join(SW, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


shown = []
for fn in ("showinfo", "showwarning", "showerror"):
    setattr(messagebox, fn, lambda *a, **k: shown.append(a))
messagebox.askyesno = lambda *a, **k: True

tkroot = tk.Tk()
tkroot.withdraw()


def app(samples):
    return types.SimpleNamespace(root=tkroot, samples=samples, _loaded_plugin_info={})


def section(f):
    try:
        f()
    except Exception:
        traceback.print_exc()
        check(f.__name__ + " ran", False)


def t_google_earth():
    m = load("google_earth_pro")
    p = m.GoogleEarthProPlugin(app([]))
    check("lat/lon read from text, zero kept", p._lat_lon({"lat": "0", "lon": "34.5"}) == (0.0, 34.5))


def t_barcode():
    m = load("barcode_scanner_suite")
    got = [m.DuplicateDetector.soundex(w) for w in ("Robert", "Ashcraft", "Tymczak", "Pfister", "Honeyman")]
    check("soundex reference codes", got == ["R163", "A261", "T522", "P236", "H555"])
    parsed = str(m.BatchProcessor.parse_gs1("]C101123456789012311723123110LOT1\x1d21AB"))
    check("GS1 GTIN is 14 digits", "12345678901231" in parsed and "LOT1" in parsed)


def t_meteorology():
    m = load("meteorology_analysis_suite")
    cols = m.ETAnalyzer.find_columns(["Date", "RHmax", "RHmin", "Tmax", "Tmin"])
    check("RHmax is not taken as Tmax", cols.get("rhmax") == "RHmax" and cols.get("tmax") == "Tmax")


def t_archaeology():
    m = load("archaeology_archaeometry_software_suite")
    rng = np.random.default_rng(1)
    de = rng.lognormal(3, 0.25, 60)
    err = de * 0.07
    got = m.OSLModeler.cam(de, err)
    # independent maximum-likelihood fit of the central age model (Galbraith et al. 1999)
    from scipy.optimize import minimize
    z, s = np.log(de), err / de

    def nll(p):
        v = s ** 2 + p[1] ** 2
        return 0.5 * np.sum(np.log(v) + (z - p[0]) ** 2 / v)

    opt = minimize(nll, [3, 0.2], method="Nelder-Mead", options={"xatol": 1e-10, "fatol": 1e-12})
    check("CAM overdispersion equals ML estimate", abs(got["OD_pct"] - abs(opt.x[1]) * 100) < 0.01)
    if importlib.util.find_spec("colour"):
        C = m.MunsellConverter
        back = C.lab_to_munsell(*C.munsell_to_lab("10YR 5/4"))
        check("Munsell round trip", "10" in str(back) and "YR" in str(back))
    else:
        print("skip Munsell (colour-science not installed)")


def t_data_tools():
    d = [{"Sample_ID": f"a{i}", "Zr_ppm": str(100 + i), "Final_Classification": None} for i in range(15)]
    m = load("data_validation_filter")
    p = m.DataValidationFilterPlugin(app(d))
    p.open_window()
    p.query_text.delete("1.0", "end")
    p.query_text.insert("1.0", "Zr_ppm > 105")
    p._apply_filter()
    check("numeric text filters as numbers", len(p.filtered_samples) == 9)


def t_demo():
    src = open(os.path.join(SW, "demo_data_generator.py"), encoding="utf-8").read()
    check("demo records are marked synthetic", "SYNTHETIC DEMO DATA" in src and "Tel Hazor" not in src)


def t_lithic():
    src = open(os.path.join(SW, "lithic_morphometrics.py"), encoding="utf-8").read()
    check("no invented use-wear interpretations", "ritual use" not in src)


def t_laicpms():
    m = load("laicpms_pro")
    a = app([])
    p = m.LAICPMSProPlugin(a)
    p.open_window()
    t = np.arange(0, 60, 0.5)
    import tempfile
    folder = tempfile.mkdtemp()
    for name, scale in (("NIST 610", 1.0), ("smp", 0.5)):
        f = os.path.join(folder, name + ".csv")
        pd.DataFrame({"Time": t, "Si29": np.where(t >= 30, 5e5 * scale, 0) + 50 + (t % 1)}).to_csv(f, index=False)
        p.current_file = f
        p._load_data()
        check("file load fills element list", p.element_listbox.size() == 1)
        p.sample_id_var.set(name)
        p.baseline_start_var.set(2)
        p.baseline_end_var.set(25)
        p.signal_start_var.set(32)
        p.signal_end_var.set(58)
        p.element_listbox.selection_set(0, "end")
        p._process_signal()
        check("results tab filled", len(p.results_tree.get_children()) == 1)
    p._calculate_concentrations()
    row = p.quant_tree.item(p.quant_tree.get_children()[0], "values")
    check("external calibration gives half the NIST 610 Si value", abs(float(row[3]) - 162900) < 200)


def t_zooarch():
    m = load("zooarchaeology_analysis_suite")
    check("count column read, blank or text counts as one",
          [m._specimen_count(s) for s in ({"count": "3"}, {"Count": 2}, {"count": "x"}, {})] == [3, 2, 1, 1])


for f in (t_google_earth, t_barcode, t_meteorology, t_archaeology, t_data_tools, t_demo,
          t_lithic, t_laicpms, t_zooarch):
    section(f)

print(f"\n{len(fails)} failure(s)" + (": " + ", ".join(fails) if fails else ""))
sys.exit(1 if fails else 0)
