"""Audit checks for the lab software suites (run: xvfb-run -a python tests/test_sw_audit_lab.py)."""
import importlib.util
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
TMP = Path(tempfile.mkdtemp())
FAILED = []


def check(name, cond):
    print(("OK   " if cond else "FAIL ") + name)
    if not cond:
        FAILED.append(name)


def load(stem):
    spec = importlib.util.spec_from_file_location(stem, ROOT / "plugins" / "software" / f"{stem}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def csv(name, text):
    p = TMP / name
    p.write_text(text)
    return str(p)


def near(a, b, tol):
    return a is not None and abs(a - b) <= tol


# ---------------------------------------------------------------- thermal
th = load("thermal_analysis_suite")
T = np.linspace(25, 400, 1501)
hf = 3.0 * np.exp(-((T - 200) / 8.0) ** 2 / 2)
p = th.DSCAnalyzer.peak_properties(T, hf)
check("DSC: peak area of a Gaussian", near(p["peak_area"], 3.0 * 8 * np.sqrt(2 * np.pi), 0.6))
check("DSC: onset on the rising flank", 180 < p["onset_temperature"] < 195)
d = th.DSCAnalyzer.load_dsc_data(csv("dsc.csv", "Temperature,Heat_Flow\n30,1\n31,2\n"))
check("DSC file: heat flow not taken for temperature", d["temperature"][0] == 30 and d["heat_flow"][0] == 1)
d = th.TGAAnalyzer.load_tga_data(csv("tga.csv", "Time_min,Temperature,Weight\n0,30,10\n10,130,9\n"))
check("TGA file: columns and K/min", near(d["heating_rate"], 10, 1e-9) and d["mass"][0] == 10)
# van't Hoff: build a curve that obeys Ts = T0 - R T0^2 x2 / (dH F)
T0, x2, M, dH_J_g, mass, beta = 430.0, 0.01, 150.0, 160.0, 2.0, 2.0
dHm = dH_J_g * M
F = np.linspace(0.02, 1.0, 4000)
Ts = T0 - 8.314 * T0 ** 2 * x2 / dHm / F
hfm = np.gradient(F, Ts - 273.15)
area = np.sum((F[1:] - F[:-1]))
hfm *= dH_J_g * mass * beta / 60.0
props = {"left_idx": 0, "right_idx": len(F) - 1, "baseline": 0.0,
         "peak_area": np.sum((hfm[1:] + hfm[:-1]) / 2 * np.diff(Ts))}
# the curve starts at F = 0.02, so shift the cumulative fraction accordingly
T_c = Ts - 273.15
first = T_c[0] - (T_c[1] - T_c[0])
T_full = np.r_[first, T_c]
h_full = np.r_[2 * 0.02 * dH_J_g * mass * beta / 60.0 / (T_c[1] - T_c[0]) - hfm[0], hfm]
props["right_idx"] = len(T_full) - 1
props["peak_area"] = np.sum((h_full[1:] + h_full[:-1]) / 2 * np.diff(T_full))
res = th.DSCAnalyzer.purity_analysis(T_full, h_full, props, M, mass, beta)
check("DSC purity: recovers 1 mol% impurity", near(res["impurity_mol_frac"], 0.01, 0.0015))
k = th.KineticsAnalyzer.kissinger_analysis(
    [b for b in (2.0, 5.0, 10.0, 20.0)],
    [400.0, 415.0, 427.0, 440.0])
Ea = k["Ea_kJ_mol"] * 1000
Tp = 427.0 + 273.15
check("Kissinger ln A uses intercept + ln(Ea/R)",
      near(np.exp(k["ln_A"]) * np.exp(-Ea / (8.314 * Tp)), 10.0 * Ea / (8.314 * Tp ** 2), 0.03 * 10.0 * Ea / (8.314 * Tp ** 2)))
src = (ROOT / "plugins/software/thermal_analysis_suite.py").read_text()
check("kinetics: no invented conversion curves", "T_scaled" not in src)

# ---------------------------------------------------------------- physics
ph = load("physics_test_measurement_suite")
t = np.linspace(0, 10, 10001)
pulse = np.clip(np.minimum((t - 2) / 0.5, (7 - t) / 1.0), 0, 1)
check("pulse: rise time", near(ph.PulseAnalyzer.rise_time(t, pulse), 0.4, 0.02))
check("pulse: fall time positive", near(ph.PulseAnalyzer.fall_time(t, pulse), 0.8, 0.02))
check("eye: BER = 0.5 erfc(Q/sqrt2)", near(ph.EyeAnalyzer.ber_estimate(6.0), 9.866e-10, 1e-11))
x = 1e-9 * np.arange(1000) ** 2 / 2  # pure frequency drift D: ADEV = D*tau/sqrt2
tau, adev = ph.AllanAnalyzer.overlapping_allan(x, [10], rate=1.0)
check("Allan: phase-data ADEV of linear drift", near(adev[0], 1e-9 * 10 / np.sqrt(2), 1e-12))
tau, adev = ph.AllanAnalyzer.allan_deviation(x, [10], rate=1.0)
check("Allan: non-overlapping agrees", near(adev[0], 1e-9 * 10 / np.sqrt(2), 1e-12))
tau, mdev = ph.AllanAnalyzer.modified_allan(x, [10], rate=1.0)
check("Allan: MDEV of linear drift", near(mdev[0], 1e-9 * 10 / np.sqrt(2), 1e-12))
lc = ph.LCRAnalyzer.load_lcr(csv("lcr.csv", "Frequency,Z_real,Z_imag\n10,5,-3\n20,5,-2\n"))
check("LCR file: real/imag columns", lc["Zreal"][0] == 5 and lc["Zimag"][0] == -3)

# ---------------------------------------------------------------- electrochemistry
ec = load("electrochemistry_analysis_suite")
d = ec.EISAnalyzer.load_eis_data(csv("e1.csv", "Frequency,Z',Z''\n100,10,-5\n10,20,-8\n"))
check("EIS file: Z'' kept negative", d["Z_real"][0] == 10 and d["Z_imag"][0] == -5)
d = ec.EISAnalyzer.load_eis_data(csv("e2.csv", "Frequency,Z',-Z''\n100,10,5\n10,20,8\n"))
check("EIS file: -Z'' column negated", d["Z_imag"][0] == -5)
d = ec.EISAnalyzer.load_eis_data(csv("e3.csv", "freq,|Z|,phase\n100,10,-30\n"))
check("EIS file: modulus/phase sign", near(d["Z_imag"][0], -5, 1e-9))
d = ec.CVAnalyzer.load_cv_data(csv("cv.csv", "Potential (V),Current (A)\n0.3,1e-6\n0.4,2e-6\n"))
check("CV file: potential is not read as scan rate", d["scan_rate"] == 0.1 and d["potential"][0] == 0.3)
V = np.r_[np.linspace(-.5, .5, 200), np.linspace(.5, -.5, 200)]
I = np.exp(-((V - .1) / .08) ** 2) * (np.r_[np.ones(200), np.zeros(200)]) - \
    np.exp(-((V - .02) / .08) ** 2) * (np.r_[np.zeros(200), np.ones(200)])
pk = ec.CVAnalyzer.find_peaks(V, I)
check("CV: anodic-first scan finds both peaks",
      pk["Epa"] is not None and pk["Epc"] is not None and near(pk["Epa"], .1, .01) and near(pk["Epc"], .02, .01))
d = ec.RDEAnalyzer.load_rde_data(csv("rde.csv", "omega_rad_s,Current\n100,1e-3\n200,2e-3\n"))
check("RDE file: rad/s not converted again", d["omega"][0] == 100)

# ---------------------------------------------------------------- chromatography
cr = load("chromatography_analysis_suite")
R = cr.RetentionIndexAnalyzer
check("Kovats: adjusted retention times", near(R.kovats_index(3.0, 2.0, 5.0, 8, t0=1.0), 850.0, 1e-9))
check("Kovats: non-consecutive alkanes", near(R.calculate_indices({"u": 4.0}, {8: 2.0, 10: 8.0})["u"], 900.0, 1e-9))
dad = cr.PeakPurityAnalyzer.load_dad_data(csv("dad.csv", "time,200,210\n0,1,2\n1,3,4\n"))
check("DAD loader reads the file (not synthetic data)",
      dad["data"].tolist() == [[1, 2], [3, 4]] and dad["wavelengths"].tolist() == [200, 210])

# ---------------------------------------------------------------- physical properties
pp = load("physical_properties_suite")
G = pp.GrainSizeAnalyzer
check("Wentworth classes", [G._sediment_class(v) for v in (-1.5, -0.5, 0.5, 1.5, 2.5, 3.5)] ==
      ["Granule", "Very Coarse Sand", "Coarse Sand", "Medium Sand", "Fine Sand", "Very Fine Sand"])
d = G.load_grain_size(csv("gs.csv", "phi,w\n1,20\n2,60\n3,20\n"))
check("grain size file: phi column stays phi", d["phi_bins"].tolist() == [1, 2, 3])
d = G.load_grain_size(csv("gs2.csv", "size_mm,w\n0.5,20\n0.25,60\n0.125,20\n"))
check("grain size file: mm converted", np.allclose(d["phi_bins"], [1, 2, 3]))
# FORC: M = Ha*Hb has d2M/dHa dHb = 1, so rho = -0.5
ha = np.repeat(np.linspace(-0.1, 0.1, 21), 21)
hb = np.tile(np.linspace(-0.1, 0.1, 21), 21)
rho = pp.FORCAnalyzer.compute_forc(ha, hb, ha * hb, sf=2)[2]
check("FORC: mixed derivative on a grid", np.allclose(rho, -0.5, atol=1e-6))
D = np.array([[1.0, 0, 0, 0], [0, 0, 0, 1.0], [0.5, 0, 0, 0.5], [0.8, 0, 0, 0.2]])
r = pp.EndMemberAnalyzer.nmf_unmixing(D, n_em=2)
check("end members: scores are sample proportions", near(sorted(r["S"][3])[1], 0.8, 0.02))

# ---------------------------------------------------------------- clinical
cl = load("clinical_diagnostics_analysis_suite")
cyc = np.arange(1, 41, dtype=float)
amp = np.minimum(1e-3 * 1.9 ** cyc, 50.0)
r = cl.qPCRAnalyzer.find_log_linear_phase(cyc, amp)
check("qPCR: efficiency from natural-log slope", r is not None and near(r["efficiency"], 0.9, 1e-6))
d = cl.qPCRAnalyzer.load_qpcr_data(csv("q.csv", "Cycle,A1,A2\n1,0.1,0.2\n2,0.2,0.4\n"))
check("qPCR file: wide layout wells are read", list(d["fluorescence"]) == ["A1", "A2"])
E = cl.ELISAAnalyzer
y = E.four_pl(5.0, 0.05, 2.0, 10.0, 1.3)
check("ELISA: 4PL inverse", near(E.inverse_4pl(y, 0.05, 2.0, 10.0, 1.3), 5.0, 1e-9))
T = np.arange(70, 90, 0.5)
tm = cl.MeltingCurveAnalyzer.find_tm(T, 1 / (1 + np.exp((T - 80) / 0.8)))[0]
check("melt curve: Tm without half-step shift", near(tm, 80, 0.05))
a, b = np.arange(100.0), np.arange(100.0) + 3
p = cl.ReferenceRangeAnalyzer.partition_test(a, b)
check("Harris-Boyd z and z*", near(p["z_critical"], 3 * np.sqrt(200 / 240), 1e-9) and not p["needs_partition"])
wide = cl.ReferenceRangeAnalyzer.partition_test([9, 10, 11] * 20, [8, 10, 12] * 20)
check("partition on SD ratio > 1.5 alone", wide["needs_partition"] and wide["z"] < wide["z_critical"])
check("ddPCR LOD returns a value", cl.ddPCRAnalyzer.limit_of_detection(15000) > 0)

# ---------------------------------------------------------------- spectroscopy
sp = load("spectroscopy_analysis_suite")
x = np.arange(500.0)
peak = np.exp(-((x - 250) / 10) ** 2)
base = sp.BaselineEngine.rubberband_baseline(0.001 * x + peak)
check("rubber band: baseline runs under the peak", near(base[250], 0.25, 0.01) and near((0.001 * x + peak - base)[250], 1, 0.01))
check("spectroscopy: invented SRM correction curves removed", not hasattr(sp, "IntensityCorrectionEngine"))
ads = load("advanced_spectroscopy_suite")
check("advanced spectroscopy: comma-text spectra are parsed", ads._arr("1,2,3").tolist() == [1, 2, 3])

# ---------------------------------------------------------------- end
print("ALL OK" if not FAILED else f"SOME FAILED: {FAILED}")
sys.exit(1 if FAILED else 0)
