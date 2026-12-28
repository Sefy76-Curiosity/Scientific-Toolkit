"""Regression checks for the zooarchaeology / archaeometry / meteorology formula review.
Run: xvfb-run -a python tests/test_sw_formula_review.py"""
import importlib.util, os, sys
import numpy as np

root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SW = os.path.join(root_dir, "plugins", "software")
sys.path.insert(0, root_dir)
fails = []


def check(label, cond):
    print(("ok   " if cond else "FAIL ") + label)
    if not cond:
        fails.append(label)


def load(name):
    spec = importlib.util.spec_from_file_location("sfr_" + name, os.path.join(SW, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


# ── zooarchaeology
z = load("zooarchaeology_analysis_suite")
comb = z.IndividualTab._combine_age_ranges
check("contradicting age ranges give no age",
      comb({"a": (0, 10, "", "", "medium"), "b": (24, 999, "", "", "medium")})[0] == "—")
check("overlapping ranges intersect",
      comb({"a": (6, 30, "", "", "medium"), "b": (12, 999, "", "", "medium")})[0] == "12 mo – 2.5 yr")

# ── archaeometry
a = load("archaeology_archaeometry_software_suite")
X = a.XRDRietveld
tt = np.arange(5.0, 70.0, 0.02)
q, c = (X.calc_pattern(tt, [{"name": n}], X.LAMBDA_CU_KA1, bkg_a=0.0) for n in ("Quartz", "Calcite"))
y = 30 * q + 10 * c + 20
ph = [{"name": n, "active": True} for n in ("Quartz", "Calcite")]
X.refine_scales(tt, y, ph, X.LAMBDA_CU_KA1)
check("XRD fit recovers the scales of its own pattern",
      abs(ph[0]["scale"] - 30) < 1 and abs(ph[1]["scale"] - 10) < 0.5)
kq, kc = (X.MINERAL_DB[n]["K"] for n in ("Quartz", "Calcite"))
check("XRD weight % = scale x K", abs(ph[0]["wt_pct"] - 100 * 30 * kq / (30 * kq + 10 * kc)) < 1.5)
CT = a.CTSegmenter
img = np.r_[np.full(500, 200.0), np.full(500, 250.0)]
t = CT.otsu_threshold(*CT.histogram(img))
check("Otsu separates 200 from 250", ((img > t) == (img == 250)).all())
img = np.r_[np.full(300, 20.0), np.full(300, 90.0), np.full(300, 160.0), np.full(300, 240.0)]
ts = CT.multi_otsu(*CT.histogram(img), n_classes=4)
check("4-class Otsu finds four classes", list(np.bincount(np.digitize(img, ts, right=True))) == [300] * 4)
dt = 0.5
f, p = a.GPRAnalyzer.power_spectrum(np.sin(2 * np.pi * 0.2 * np.arange(512) * dt), dt)   # 200 MHz
check("GPR spectrum is in MHz", abs(f[np.argmax(p)] - 200) < 5)

# ── meteorology
m = load("meteorology_analysis_suite")
A = m.AQIAnalyzer
check("AQI above 500 continues the last slope",
      A.calculate_subindex(425.4, "PM2.5") == int(301 + 199 / 99.9 * (425.4 - 225.5) + 0.5))
check("negative concentration and sub-table O3 1-h give no AQI",
      A.calculate_subindex(-999, "PM2.5") is None and A.calculate_subindex(100, "O3_1hr") is None)
G = m.GapFillingAnalyzer
d = np.array([np.nan, 1.0, np.nan, 3.0] + [np.nan] * 4 + [8.0, np.nan])
f = G.linear_interpolation(d, max_gap=2)
check("linear fill only inside, up to max_gap", f[2] == 2 and np.isnan(f[[0, 4, 9]]).all())
check("spline respects max_gap", np.isnan(G.spline_interpolation(d, max_gap=2)[4:8]).all())
Q = m.QCAnalyzer
check("QC does not fail window edges or the value after a gap",
      Q.homogeneity_test(np.arange(100.0) % 7).all() and Q.step_check(np.array([1.0, np.nan, 2.0]), 10).all())
pts = np.random.default_rng(0).random((20, 2))
val = 3 * pts[:, 0] + 2 * pts[:, 1]
got = m.InterpolationAnalyzer.rbf_interpolation(pts, val, np.array([[0.5, 0.5]]))
check("RBF is really RBF (reproduces a plane)", abs(got[0] - 2.5) < 1e-6)

print(f"\n{len(fails)} failure(s)" + (": " + ", ".join(fails) if fails else ""))
sys.exit(1 if fails else 0)
