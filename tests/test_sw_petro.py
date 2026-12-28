"""Petrology plugins: thermobarometry and petrogenetic modelling formulas.
Run: xvfb-run -a python tests/test_sw_petro.py"""
import os, sys
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "plugins", "software"))
import thermobarometry_suite as tb
import petrogenetic_modeling_suite as pm

fails = []
def check(label, cond):
    print(("ok   " if cond else "FAIL ") + label)
    if not cond: fails.append(label)
def close(label, got, want, tol):
    check(f"{label}: {got} vs {want}", got is not None and abs(float(got) - want) <= tol)

# Reference values computed with Thermobar 1.0.75 (pip install Thermobar) for these inputs
cpx = {'SiO2': 51.5, 'TiO2': 0.6, 'Al2O3': 4.2, 'FeO': 6.5, 'MnO': 0.15, 'MgO': 15.5, 'CaO': 20.5, 'Na2O': 0.45, 'K2O': 0.0, 'Cr2O3': 0.3}
opx = {'SiO2': 54.5, 'TiO2': 0.15, 'Al2O3': 3.0, 'FeO': 10.5, 'MnO': 0.2, 'MgO': 30.0, 'CaO': 1.5, 'Na2O': 0.05, 'K2O': 0.0, 'Cr2O3': 0.3}
liq = {'SiO2': 50.5, 'TiO2': 1.6, 'Al2O3': 15.5, 'FeO': 9.5, 'MnO': 0.17, 'MgO': 7.5, 'CaO': 11.0, 'Na2O': 2.8, 'K2O': 0.6, 'Cr2O3': 0.02, 'P2O5': 0.2, 'H2O': 1.0}
plag = {'SiO2': 52.0, 'Al2O3': 30.0, 'FeO': 0.7, 'CaO': 13.0, 'Na2O': 4.0, 'K2O': 0.15}
ol = {'SiO2': 39.8, 'FeO': 14.5, 'MnO': 0.2, 'MgO': 45.0, 'CaO': 0.3, 'NiO': 0.2}
amp = {'SiO2': 42.5, 'TiO2': 2.4, 'Al2O3': 11.8, 'FeO': 12.0, 'MnO': 0.15, 'MgO': 14.0, 'CaO': 11.4, 'Na2O': 2.2, 'K2O': 0.8, 'Cr2O3': 0.02}
REF = {'bkn': 1042.663, 'eq36': 1057.978, 'eq33': 1215.02, 'eq23': 1148.466, 'wl': 0.58, 'eq22': 1162.708, 'beatt': 1181.743, 'rr': 3.66, 'mutch': 5.337, 't_rr': 921.509, 't_put': 938.173}

close("BKN two-pyroxene", tb.therm_bkn_two_px(cpx, opx, 10)[0], REF["bkn"], 0.1)
close("Putirka 2008 Eq.36", tb.therm_putirka2003_two_px(cpx, opx, 10)[0], REF["eq36"], 0.1)
close("Putirka 2008 Eq.33", tb.therm_putirka2008_cpx_liq(cpx, liq, 10)[0], REF["eq33"], 0.1)
close("Putirka 2008 Eq.23", tb.therm_putirka2008_plag_liq(plag, liq, 1)[0], REF["eq23"], 0.1)
close("Waters & Lange", tb.hygro_waters_lange_2015(plag, liq, 1150, 1)[0], REF["wl"], 0.01)
# olivine-liquid: Thermobar differs by < 1.5 K (small cation-fraction differences)
close("Putirka 2008 Eq.22", tb.therm_putirka2008_ol_liq_eq22(ol, liq, 1)[0], REF["eq22"], 1.5)
close("Beattie 1993", tb.therm_beattie1993(ol, liq, 1)[0], REF["beatt"], 1.5)
r = tb.therm_baro_ridolfi_renzulli2012(amp)
close("R&R2012 T", r[0], REF["t_rr"], 0.2); close("R&R2012 P", r[2], REF["rr"], 0.01)
close("Mutch 2016", tb.baro_mutch2016(amp)[0], REF["mutch"], 0.01)
r = tb.therm_baro_putirka2016(amp)
close("Putirka 2016 Eq.5", r[0], REF["t_put"], 0.1)
check("Putirka 2016 gives no amphibole-only pressure", r[2] is None)
# Ridolfi 2010: Eq.11 on the 13-eCNK basis (Thermobar divides by a sum that includes Ca)
c = tb._amph_ridolfi(amp)
close("Ridolfi 2010 P", tb.therm_baro_ridolfi2010(amp)[2], 0.19209 * np.exp(1.438 * c["Al"]), 1e-9)
check("Ridolfi 2010 13-cation sum", abs(sum(c[k] for k in ("Si","Ti","Al","Cr","Fet","Mn","Mg")) - 13) < 1e-9)

# Ravna (2000) evaluated term by term
grt = dict(SiO2=39.0, Al2O3=22.0, FeO=22.0, MnO=0.5, MgO=9.0, CaO=7.5)
g, x = tb._norm_garnet(grt), tb._norm_pyroxene(cpx)
m = g["Mg"] / (g["Mg"] + g["Fe2"]); ca, mn = g["X_Grs"], g["X_Sps"]
kd = (g["Fe2"] / g["Mg"]) / (x["Fe2"] / x["Mg"])
want = (1939.9+3270*ca-1396*ca**2+3319*mn-3535*mn**2+1105*m-3561*m**2+2324*m**3+169.4*3.0)/(np.log(kd)+1.223)-273
close("Ravna 2000", tb.therm_ravna2000_grt_cpx(grt, cpx, 30)[0], want, 1e-6)

close("Ravna 2000 error", tb.therm_ravna2000_grt_cpx(grt, cpx, 30)[1], 100, 0)
# Putirka (2008) errors and equilibrium Kd tests
close("Eq.22 hydrous error", tb.therm_putirka2008_ol_liq_eq22(ol, liq, 1)[1], 29, 0)
close("Eq.22 dry error", tb.therm_putirka2008_ol_liq_eq22(ol, dict(liq, H2O=0), 1)[1], 45, 0)
# Kd from wt% ratios (molar masses cancel within each mineral/melt ratio)
kd, good = tb.kd_cpx_liq(cpx, liq)
close("cpx-liq Kd", kd, (6.5 / 15.5) / (9.5 / 7.5), 1e-6); check("cpx-liq in equilibrium", good)
kd, good = tb.kd_cpx_opx(cpx, opx)
close("cpx-opx Kd", kd, (6.5 / 15.5) / (10.5 / 30.0), 1e-6); check("cpx-opx in equilibrium", good)
check("cpx-opx out of equilibrium", not tb.kd_cpx_opx(cpx, dict(opx, FeO=20))[1])
kd, hot = tb.kd_plag_liq(plag, liq, 1150)
# Ab/An = Na/Ca cations of plag; liquid term Al*Ca/(Na*Si) from moles
n = {o: liq[o] / tb.MW[o] for o in ("Al2O3", "CaO", "Na2O", "SiO2")}
want_kd = (2*plag["Na2O"]/tb.MW["Na2O"]) / (plag["CaO"]/tb.MW["CaO"]) * 2*n["Al2O3"] * n["CaO"] / (2*n["Na2O"] * n["SiO2"])
close("plag-liq Kd", kd, want_kd, 1e-6)
# Na2O scaled so that Kd is about 0.27: inside the hot window, outside the cold one
p27 = dict(plag, Na2O=plag["Na2O"] * 0.27 / want_kd)
check("plag-liq Kd 0.27 passes at 1150 C", tb.kd_plag_liq(p27, liq, 1150)[1])
check("plag-liq Kd 0.27 fails at 900 C", not tb.kd_plag_liq(p27, liq, 900)[1])
r = {"method": "Putirka (2008) Eq.33"}; tb._flag_kd(r, (0.45, False))
check("flag is visible in the 35-character table cell", "OUT" in r["method"][:35] and "Eq.33" in r["method"][:35])

for fn in (tb.baro_gasp_holland_powell1990, tb.baro_gasp_newton_haselton1981):
    r = fn(grt, plag, 700, "kyanite")
    check(fn.__name__ + " refuses", r[0] is None and "not implemented" in r[2])
check("Nimis & Taylor refuses", tb.baro_nimis_taylor_cpx(cpx, 1000)[0] is None)
check("empty melt gives no temperature", tb.therm_putirka2008_cpx_liq(cpx, {}, 10)[0] is None)

# ── Elkins & Grove (1990): Table 6, Bishop Tuff pair (published TAb 769, TOr 770) ──
def fsp(ab, o, an):   # oxide wt% for given end-member fractions
    si, al = 3 - an, 1 + an
    return dict(SiO2=si * tb.MW["SiO2"], Al2O3=al / 2 * tb.MW["Al2O3"], CaO=an * tb.MW["CaO"],
                Na2O=ab / 2 * tb.MW["Na2O"], K2O=o / 2 * tb.MW["K2O"])
T, spread, lbl = tb.therm_elkins_grove_two_fsp(fsp(.702, .076, .222), fsp(.337, .650, .013), 1.0)
tabc = [float(v) for v in lbl.split("=")[1].split("°")[0].split("/")]
close("E&G TAb (unadjusted)", tabc[0], 769, 15); close("E&G TOr (unadjusted)", tabc[1], 770, 15)
close("E&G mean", T, np.mean(tabc), 1)
check("E&G refuses missing An", tb.therm_elkins_grove_two_fsp(fsp(.7, .3, 0), fsp(.3, .7, 0))[0] is None)

check("Holdaway gives no number", tb.therm_holdaway2001_grt_bt(grt, dict(SiO2=36, FeO=18, MgO=10))[0] is None)
r = tb.therm_putirka2008_ol_liq_eq4(ol, liq, enforce_kd=False)
check("Eq.4 gives Kd but no T", r[0] is None and r[2] > 0)

r = tb.therm_baro_ridolfi2010(amp)
close("Ridolfi 2010 P error", r[3], r[2] * (0.14 if r[2] < 4.5 else 0.33), 1e-9)
r = tb.therm_baro_ridolfi_renzulli2012(amp)
close("R&R2012 P error", r[3], 0.115 * r[2], 1e-9)

# ── petrogenetic models ──
P = pm.PetrogeneticModelingSuitePlugin.__new__(pm.PetrogeneticModelingSuitePlugin)
P._init_reference_data()
F = np.linspace(0.05, 1.0, 20)
close("AFC at F=1 is C0", P._afc_model(100, 300, 0.5, 0.3, 1.0), 100, 1e-9)
check("AFC r=0 is Rayleigh", np.allclose(P._afc_model(100, 300, 0.5, 0.0, F), 100 * F ** -0.5))
# hand value: r=0.5, D=0.5 -> z=0; C = C0 - Ca ln F
close("AFC z=0 limit", P._afc_model(100, 300, 0.5, 0.5, 0.5), 100 + 300 * np.log(2), 1e-9)
r, D, f_ = 0.3, 0.2, 0.6; z = (r + D - 1) / (r - 1)
close("AFC printed form", P._afc_model(100, 300, D, r, f_), 100 * (f_**-z + r/(r-1) * 300/(z*100) * (1 - f_**-z)), 1e-9)
check("in-situ f=1 is Rayleigh", np.allclose(P._in_situ_model(10, 0.1, F, 1.0), P._rayleigh_model(10, 0.1, F)))
close("in-situ at F=1", P._in_situ_model(10, 0.1, 1.0, 0.3), 10, 1e-9)
# J. A. Pearce course, sections 2.3 (modal reduction of the pooled expression)
close("pooled fractional", P._fractional_melting(10, 0.0485, 0.2), 10 / 0.2 * (1 - 0.8 ** (1 / 0.0485)), 1e-9)
D0 = 0.98 * 0.0485 + 0.02
close("course porosity D0", D0, 0.067, 6e-4)
close("critical, phi=0", P._critical_melting(10, 0.1, 0.2, 0.0), P._fractional_melting(10, 0.1, 0.2), 1e-9)
close("dynamic at F=0", P._dynamic_melting(10, 0.1, 0.0, 0.02), 10 / (0.98 * 0.1 + 0.02), 1e-9)
x = np.linspace(0, 10, 101)
num = P._zone_refining_multi_pass(1.0, 0.3, x, 1, 1.0)
ana = P._zone_refining_single_pass(1.0, 0.3, x, 1.0)
check("zone: 1 numeric pass matches Pfann formula", np.max(np.abs(num[:90] - ana[:90])) < 0.01)
many = P._zone_refining_multi_pass(1.0, 0.3, x, 10, 1.0)
xx = np.linspace(0, 10, 2001)
close("zone: mass conserved", np.trapezoid(P._zone_refining_multi_pass(1.0, 0.3, xx, 5, 1.0), xx) / 10, 1.0, 0.02)
check("zone: more passes purify the start", many[0] < num[0])

close("S&M89 CI chondrite Rb", P.chondrite["Rb"], 2.32, 1e-9)
close("S&M89 primitive mantle Cs", P.primitive_mantle["Cs"], 0.032, 1e-9)
x_, y_ = P._afm_xy(100, 0, 0)
check("AFM F apex", abs(x_ - 0.5) < 1e-9 and abs(y_ - np.sqrt(3) / 2) < 1e-9)

# ternary mixing: mass balance, TDF added to sources
class W:
    def __init__(self, v): self.v = v
    def get(self): return self.v
P.mixing_mode = "trace"; P.mix_D_A = P.mix_D_B = P.mix_D_C = W(1.0)
close("ternary trace mass balance", P._ternary_mixing(10, 20, 40, 0.5, 0.3), 19, 1e-9)
P.mix_D_B = W(2.0)
check("ternary unequal D gives no number", np.isnan(P._ternary_mixing(10, 20, 40, 0.5, 0.3)))
P.mixing_mode = "isotope"; P.current_tdf = {"Δ13C_mean": 1.0}; P.include_tdf_uncertainty = W(True)
for fa in (0.2, 0.7):
    close(f"TDF added, fA={fa}", P._ternary_mixing(-26, -12, -20, fa, 0.1), -26*fa - 1.2 - 20*(0.9-fa) + 1.0, 1e-9)

# QAP from the CIPW norm: Q+A+P = 100, silica-undersaturated not plotted
q = P._normative_qap(dict(SiO2=72, Al2O3=14, FeO=1.5, MgO=0.5, CaO=1.5, Na2O=3.5, K2O=4.5))
check(f"granite QAP {q}", q is not None and abs(sum(q) - 100) < 1e-9 and q[0] > 20)
check("nephelinite not plotted", P._normative_qap(dict(SiO2=41, Al2O3=14, MgO=8, CaO=12, Na2O=6, K2O=2)) is None)

class V:
    def __init__(self, v): self.v = v
    def get(self): return self.v
P.samples = [dict(Sample_ID="a", SiO2=55, Al2O3=16, FeO=8, MgO=5, CaO=8, Na2O=3, K2O=1, Nb=8, Y=25, La=10)]
P.numeric_columns = ["Nb", "Y"]; P.model_results = {}
for a in ("show_model_var", "normalize_data_var", "chondrite_normalize_var", "show_grid_var", "show_legend_var"):
    setattr(P, a, V(True))
for name in ("tas", "afm", "qapf", "ree_pattern" , "spider_diagram", "pearce_diagram", "sio2_vs_mg_number"):
    fn = getattr(P, f"_plot_{name}_diagram" if name in ("tas", "afm", "qapf") else f"_plot_{name}")
    fig, ax = plt.subplots(); fn(ax); fig.canvas.draw(); plt.close(fig)
    check(f"{name} draws", True)

print(f"\n{len(fails)} failure(s)")
sys.exit(1 if fails else 0)
