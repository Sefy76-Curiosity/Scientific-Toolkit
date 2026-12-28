"""Formula/bug checks for seven software plugins (no network).
Run: xvfb-run -a python tests/test_sw_misc.py"""
import importlib.util, os, sys, tempfile, traceback, types
import numpy as np
import pandas as pd
import tkinter as tk
from tkinter import messagebox

root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SW = os.path.join(root_dir, "plugins", "software")
fails = []


def check(label, cond):
    print(("ok   " if cond else "FAIL ") + label)
    if not cond:
        fails.append(label)


def load(name):
    spec = importlib.util.spec_from_file_location("sw_" + name, os.path.join(SW, name + ".py"))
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
    return types.SimpleNamespace(root=tkroot, samples=samples)


def section(f):
    try:
        f()
    except Exception:
        traceback.print_exc()
        check(f.__name__ + " ran", False)


def t_hg():
    m = load("ague_hg_mobility")
    cols = ["ws", "wa", "red", "ox", "res"]
    p = m.AgueHgMobilityPlugin(app([
        dict(Sample_ID="a", ws=1, wa=2, red=3, ox=4, res=10),
        dict(Sample_ID="b", ws=1, wa=None, red=3, ox=4, res=10)]))
    p.app.tree = None
    p.app.active_headers = cols
    p.window = tk.Toplevel(tkroot)
    left, right = tk.Frame(p.window), tk.Frame(p.window)
    p._setup_right_panel(right)
    p._setup_left_panel(left)
    for k, c in zip(p.GBT_FRACTIONS, cols):
        p.column_mappings[k].set(c)
    p.window.after = lambda ms, f: f()
    shown.clear()
    p._process_data()
    check("Hg analysis runs without an error dialog", not shown)
    check("Hg total and RAC", abs(p.df.Hg_Total[0] - 20) < 1e-9 and abs(p.df["RAC_%"][0] - 15) < 1e-9)
    check("missing fraction is not zero",
          np.isnan(p.df.Hg_Total[1]) and np.isnan(p.df["RAC_%"][1]) and p.df.RAC_Level[1] == "N/A")


def t_dating():
    m = load("dating_integration")
    cm = m.CurveManager(tempfile.mkdtemp())
    text = "# c\n" + "\n".join(f"{c},{c - 1500},20,0.0,1.0" for c in range(20000, -1, -20))
    data = cm._parse_14c_file(text, "t")
    check("comma-separated .14c parses", data.shape == (1001, 3))
    cm._add_curve("x", data)
    r = cm.calibrate(8000, 30, "x")
    check("calibration covers offsets far beyond 5 sigma", abs(r["median"] - 9500) <= 2)
    check("HPD is about +/-2 sigma",
          abs((r["hpd_2sigma"][1] - r["hpd_2sigma"][0]) - 4 * np.hypot(30, 20)) < 4)
    check("out-of-curve date is refused", cm.calibrate(40000, 30, "x") is None)

    d = np.array([0., 10, 20, 30, 40])
    a = 500 + 25 * d
    fake = types.SimpleNamespace(calibration_results=[])
    res = m.EnhancedDatingIntegrationPlugin._fit_with_mc(
        fake, lambda y, e: np.polyval(np.polyfit(d, y, 1, w=1 / e), d), d, d, a,
        np.full(5, 40.), 0.68, "Linear")
    w68 = np.mean(res["upper_ci"] - res["lower_ci"])
    res95 = m.EnhancedDatingIntegrationPlugin._fit_with_mc(
        fake, lambda y, e: np.polyval(np.polyfit(d, y, 1, w=1 / e), d), d, d, a,
        np.full(5, 40.), 0.95, "Linear")
    check("confidence setting changes the band",
          np.mean(res95["upper_ci"] - res95["lower_ci"]) > 1.6 * w68)

    if not m.HAS_EMCEE:
        try:
            import emcee
            m.emcee, m.HAS_EMCEE = emcee, True
        except ImportError:
            print("SKIP Bayesian MCMC (emcee not installed)")
            return
    np.random.seed(0)
    model = m.BayesianAgeDepthModel()
    model.run_mcmc(d, a, np.full(5, 30.), n_walkers=32, n_steps=1500, n_burn=1000)
    out = model.predict(d, thin=20)
    check("Bayesian ages are anchored to the dates (not starting at 0)",
          np.max(np.abs(out["median"] - a)) < 60)
    check("Bayesian chain is (steps, walkers, 2)", model.chain.shape == (1500, 32, 2))


def t_lithic():
    m = load("lithic_morphometrics")
    p = m.LithicMorphometricsPlugin.__new__(m.LithicMorphometricsPlugin)
    th = np.linspace(0, 2 * np.pi, 400, endpoint=False)
    pts = np.column_stack([300 + 80 * np.cos(th), 200 + 40 * np.sin(th)])
    c = p._compute_fourier_coeffs(pts, 20)
    h1 = p._compute_fourier_coeffs(
        np.column_stack([300 + 50 * np.cos(th), 200 + 50 * np.sin(th)]), 1)[0]
    check("EFA first harmonic of a circle = its radius",
          abs(h1["A"] - 50) < .01 and abs(h1["D"] - 50) < .01 and abs(h1["B"]) < 1e-9)
    rec = p._reconstruct_shape(c, 200)
    check("EFA reconstruction lies on the outline",
          np.abs(((rec[:, 0] - 300) / 80) ** 2 + ((rec[:, 1] - 200) / 40) ** 2 - 1).max() < .02)
    closed = np.vstack([pts, pts[:1]])
    check("duplicated closing point is harmless",
          np.isfinite(p._compute_fourier_coeffs(closed, 5)[4]["A"]))


def t_norm():
    m = load("advanced_normalization")
    p = m.AdvancedNormalizationPlugin(app([]))
    p.df = pd.DataFrame({"Sr": [10., 20.], "Rh": [2., 0.], "Compton": [5., 4.]})
    p.ref_element_var = tk.StringVar(value="Rh")
    p.calib_var = tk.DoubleVar(value=3.0)
    r = p._apply_correction("Compton Normalization", ["Sr"])
    check("Compton = I/I_Compton", np.allclose(r["Sr_corr"], [2, 5]))
    r = p._apply_correction("Ratio Normalization", ["Sr"])
    check("Ratio = I/I_ref, no reading -> NaN", r["Sr_corr"][0] == 5 and np.isnan(r["Sr_corr"][1]))
    p.df = pd.DataFrame({"Sr": [10.]})
    try:
        p._apply_correction("Compton Normalization", ["Sr"])
        check("Compton without a Compton column is refused", False)
    except ValueError:
        check("Compton without a Compton column is refused", True)


def t_chem():
    m = load("advanced_chem_ms_suite")
    if not (m.HAS_SKLEARN and m.HAS_SCIPY):
        print("SKIP chem (sklearn/scipy missing)")
        return
    tab = m.MSDeconvolutionTab.__new__(m.MSDeconvolutionTab)
    mz = np.array([100, 100.001, 100.002, 101, 101.001, 101.002, 103, 103.1, 103.2])
    inten = np.array([0, 50, 0, 0, 80, 0, 0, 30, 0.])
    tab.current_spectrum = types.SimpleNamespace(mz=mz, intensities=inten)
    tab.thresh_var = tk.DoubleVar(value=5)
    tab.dist_var = tk.DoubleVar(value=0.5)
    tab.status_label = tk.Label(tkroot)
    tab._populate_peak_table = lambda: None
    tab._plot_spectrum = lambda peaks=None: None
    tab._detect_peaks()
    check("peak spacing is in Da, not samples", len(tab.peaks) == 3)


def t_microscopy():
    m = load("virtual_microscopy_pro")
    p = m.VirtualMicroscopyProPlugin.__new__(m.VirtualMicroscopyProPlugin)
    p.major_elements = {k: k for k in ["SiO2_wt", "Al2O3_wt", "FeO_wt", "MgO_wt", "CaO_wt",
                                       "Na2O_wt", "K2O_wt"]}
    n = p._calculate_cipw_norm(dict(SiO2_wt=72, Al2O3_wt=14, FeO_wt=2, MgO_wt=.5, CaO_wt=1.5,
                                    Na2O_wt=3.5, K2O_wt=4.5))
    check("granite norm: quartz 20-40 wt%, orthoclase 26.6 wt%",
          20 < n["quartz"] < 40 and abs(n["k-feldspar"] - 2 * 4.5 / 94.196 * 278.33) < .2)
    check("granite classifies in the granite field",
          p._classify_qapf(n["quartz"], n["k-feldspar"], n["plagioclase"]) == "Monzogranite")
    check("QAPF fields", [p._classify_qapf(*x) for x in [(30, 10, 60), (30, 2, 68), (2, 3, 95),
                                                         (95, 3, 2)]]
          == ["Granodiorite", "Tonalite", "Diorite/gabbro", "Quartzolite"])
    p.WENTWORTH_SCALE = m.VirtualMicroscopyProPlugin.WENTWORTH_SCALE
    p.mineral_data = [dict(size=250.0, type="quartz", angle=a) for a in (0, 179, 1, 178, 2) * 2]
    p.mineral_data[0]["size"] = 240
    g = p._analyze_grain_size()
    check("grain size in phi; 250 um is sand", abs(g["median"] - 2) < .01 and "sand" in g["wentworth"])
    f = p._analyze_fabric()
    check("axial fabric: 0 and 180 degrees agree", f["R"] > .99)


def t_geophysics():
    m = load("geophysics_analysis_suite")
    g = m.GravityProcessor
    check("GRS80 equator and pole", abs(g.igf_1980(0) - 978032.677) < .01
          and abs(g.igf_1980(90) - 983218.637) < .01)
    MT = m.MTProcessor
    ang = np.radians(30)
    R = np.array([[np.cos(ang), -np.sin(ang)], [np.sin(ang), np.cos(ang)]])
    phi = R @ np.diag([3., 1.]) @ R.T
    check("phase tensor strike", abs(MT.strike_angle(phi) - 30) < 1e-6)
    check("singular tensor gives NaN, not identity", np.isnan(MT.phase_tensor(np.zeros((2, 2)) + 0j)).all())
    x = np.arange(64) * 1.0
    X, Y = np.meshgrid(x, x)
    w = 2 * np.pi * 4 / 64
    wave = np.cos(w * X)
    mix = wave + np.cos(2 * np.pi * 16 / 64 * Y)
    check("low-pass keeps the long wave only",
          np.allclose(m.GriddingEngine.fft_filter(mix, 1, 1, "low", 0.1), wave))
    t = m.GriddingEngine.tilt_derivative(wave, 1, 1)
    check("tilt: +90 deg over crest", abs(t[10, 16] - np.pi / 2) < .05)
    hg = m.GriddingEngine.horizontal_gradient(2 * X + 0 * Y, 1.0, 5.0)
    check("gradient uses dx for x", np.allclose(hg, 2))
    Mg = m.MagneticsProcessor
    blob = np.exp(-((X - 32) ** 2 + (Y - 32) ** 2) / 30)
    check("RTP at the pole is identity (minus mean)",
          np.allclose(Mg.rtp_grid(blob, 1, 1, 90, 0), blob - blob.mean(), atol=1e-8))
    x = np.linspace(-200, 200, 161)
    X, Y = np.meshgrid(x, x)
    T = 1e4 / np.sqrt(X ** 2 + Y ** 2 + 20 ** 2)   # homogeneous, SI = 1, depth 20 m
    sol = Mg.euler_windows(T, 2.5, 2.5, -200, -200, 1, 16, 200)
    near = [s for s in sol if np.hypot(s["x"], s["y"]) < 30]
    z = np.median([s["z0"] for s in near])
    print("     Euler depth", round(float(z), 2))
    check("Euler depth of a 20 m source", abs(z - 20) < 3)
    d = np.zeros(1000)
    d[500:] = 1
    cf = m.SeismicProcessor.sta_lta(d, .001, .01, .1)
    check("STA/LTA does not react before the onset", cf[:500].max() == 0 and cf[505] > 1)
    data = np.zeros((200, 41))
    xs = np.arange(41) * .1 - 2.0
    for j, xx in enumerate(xs):
        data[int(round(np.hypot(20.0, 2 * xx / 0.1) / 0.5)), j] = 1
    mig = m.GPRProcessor.kirchhoff_migration(data, 0.5, 0.1, 0.1)
    check("Kirchhoff focuses a two-way hyperbola", mig[40, 20] > 0.9)


for f in (t_hg, t_dating, t_lithic, t_norm, t_chem, t_microscopy, t_geophysics):
    section(f)
print(f"\n{len(fails)} failures")
sys.exit(1 if fails else 0)
