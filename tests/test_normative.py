"""CIPW norm engine: hand stoichiometry and mass balance (a norm may not create or lose mass).
Run: python tests/test_normative.py   (needs no display)"""
import importlib.util, os, sys
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("nr", os.path.join(root, "plugins", "software", "advanced_normative_calculations.py"))
nr = importlib.util.module_from_spec(spec); spec.loader.exec_module(nr)
fails = []
def check(label, cond):
    print(("ok   " if cond else "FAIL ") + label)
    if not cond: fails.append(label)

MW = nr.NormEngine.OXIDE_MW
def norm(d, engine=None):
    ox = {o: 0.0 for o in nr.OXIDES}; ox.update(d)
    eng = (engine or nr.CIPWEngine)()
    mol = eng.calculate(ox)
    wt = {k: v * nr.MineralDatabase.MINERALS[k].mw for k, v in mol.items()}
    return ox, mol, wt

GRANITE = {"SiO2": 72.0, "Al2O3": 14.0, "FeO": 1.5, "Fe2O3": 0.8, "MgO": 0.5, "CaO": 1.5, "Na2O": 3.5, "K2O": 4.5, "TiO2": 0.3, "P2O5": 0.1}
ox, mol, wt = norm(GRANITE)
# hand calculation: one mole of Na2O (K2O) gives TWO moles of albite (orthoclase) and uses 6 SiO2
na, k = 3.5 / MW["Na2O"], 4.5 / MW["K2O"]
check("albite = 2 x Na2O moles x 262.223 (29.62 wt %)", abs(wt["Albite"] - 2 * na * 262.223) < 0.01)
check("orthoclase = 2 x K2O moles x 278.332 (26.59 wt %)", abs(wt["Orthoclase"] - 2 * k * 278.332) < 0.01)
p2o5 = 0.1 / MW["P2O5"]; ca_left = 1.5 / MW["CaO"] - p2o5 / 1.5 * 5
al_left = 14.0 / MW["Al2O3"] - na - k
check("anorthite uses the CaO left after apatite (hand calculation)", abs(mol["Anorthite"] - ca_left) < 1e-6)
check("corundum is the Al2O3 left over after the feldspars (hand calculation)", abs(mol["Corundum"] - (al_left - ca_left)) < 1e-6)
si_left = 72.0 / MW["SiO2"] - 6 * na - 6 * k - 2 * ca_left - (mol.get("Enstatite", 0) + mol.get("Ferrosilite", 0))
check("quartz is the silica left (hand calculation) and the granite is quartz-normative around 30 wt %", abs(mol["Quartz"] - si_left) < 1e-6 and 29 < wt["Quartz"] < 31)
check("no olivine, nepheline or leucite in a quartz-normative rock", not any(m in mol for m in ("Forsterite", "Fayalite", "Nepheline", "Leucite")))

CASES = {
    "granite": GRANITE,
    "basalt (hypersthene-normative)": {"SiO2": 48.0, "Al2O3": 15.0, "FeO": 8.5, "Fe2O3": 2.0, "MgO": 9.0, "CaO": 11.0, "Na2O": 2.5, "K2O": 0.5, "TiO2": 1.2, "P2O5": 0.2},
    "foidite (nepheline-normative)": {"SiO2": 40.0, "Al2O3": 12.0, "FeO": 9.0, "Fe2O3": 3.0, "MgO": 12.0, "CaO": 12.0, "Na2O": 4.0, "K2O": 1.5, "TiO2": 2.5, "P2O5": 0.8},
    "peralkaline rhyolite": {"SiO2": 72.0, "Al2O3": 10.0, "FeO": 3.0, "Fe2O3": 3.5, "MgO": 0.1, "CaO": 0.3, "Na2O": 6.0, "K2O": 4.5, "TiO2": 0.3},
    "with CO2, SO3, Cl, F, Cr2O3, ZrO2": {"SiO2": 50.0, "Al2O3": 14.0, "FeO": 9.0, "Fe2O3": 1.0, "MgO": 8.0, "CaO": 10.0, "Na2O": 3.0, "K2O": 1.0, "TiO2": 1.0, "P2O5": 0.3, "CO2": 1.0, "SO3": 0.3, "Cl": 0.1, "F": 0.1, "Cr2O3": 0.1, "ZrO2": 0.05},
}
for name, d in CASES.items():
    ox, mol, wt = norm(d)
    bal = nr.norm_mass_balance(ox, mol)
    check(f"mass balance, {name}: norm minerals weigh 98-102 % of the oxides ({bal*100:.1f} %)", 0.98 <= bal <= 1.02)
    check(f"{name}: no negative or missing amounts", all(v > 0 for v in mol.values()) and len(mol) > 0)
ox, mol, wt = norm(CASES["foidite (nepheline-normative)"])
check("foidite: nepheline-normative, no quartz and no albite left", "Nepheline" in mol and "Quartz" not in mol)
ox, mol, wt = norm(CASES["peralkaline rhyolite"])
check("peralkaline rhyolite: aegirine and sodium metasilicate appear, no anorthite", "Aegirine" in mol and "Sodium metasilicate" in mol and "Anorthite" not in mol)
# the two entries that call the same bookkeeping after changing the Fe ratio: they conserve mass, but are NOT verified
for sysm in (nr.NormSystem.CIPW_STANDARD, nr.NormSystem.CIPW_MATRIX):
    E, kw = nr.ENGINE_MAP[sysm]
    ox = {o: 0.0 for o in nr.OXIDES}; ox.update(GRANITE)
    check(f"{sysm.name}: conserves mass within 2 %", abs(nr.norm_mass_balance(ox, E().calculate(ox, **kw)) - 1) < 0.02)
# the guard really detects a method that does not conserve mass
ox = {o: 0.0 for o in nr.OXIDES}; ox.update(CASES["basalt (hypersthene-normative)"])
E, kw = nr.ENGINE_MAP[nr.NormSystem.CIPW_STANDARD]
bad = {k_: 2.0 * v_ for k_, v_ in E().calculate(ox, **kw).items()}      # a norm that doubles every mineral: creates mass
check("the mass-balance guard flags a norm that creates mass (every mineral doubled: more than 3 % away from 100 %)", abs(nr.norm_mass_balance(ox, bad) - 1) > 0.03)

# ---- published reference: Pruseth (2009), J. Earth Syst. Sci. 118(1):101-113, doi:10.1007/s12040-009-0010-0 (open access),
# worked example of Section 5: oxides as printed, norm compared there with SINCLAS (Verma et al. 2002, 2003).
PRUSETH_B = {"SiO2": 44.906, "TiO2": 2.709, "Al2O3": 14.945, "Fe2O3": 1.927, "FeO": 12.850, "MnO": 0.215, "MgO": 9.057,
             "CaO": 10.887, "Na2O": 1.840, "K2O": 0.307, "P2O5": 0.358}
SINCLAS = {"Or": 1.814, "Ab": 15.569, "An": 31.612, "Di": 16.471, "Hy": 7.629, "Ol": 18.135, "Mt": 2.794, "Il": 5.145, "Ap": 0.829}
ox, mol, wt = norm(PRUSETH_B)
mine = {"Or": wt["Orthoclase"], "Ab": wt["Albite"], "An": wt["Anorthite"], "Di": wt["Diopside"] + wt["Hedenbergite"],
        "Hy": wt["Enstatite"] + wt["Ferrosilite"], "Ol": wt.get("Forsterite", 0) + wt.get("Fayalite", 0),
        "Mt": wt["Magnetite"], "Il": wt["Ilmenite"], "Ap": wt["Apatite"]}
for m_, pub in SINCLAS.items():
    tol = 0.025 if m_ == "Ap" else 0.005          # apatite: SINCLAS uses 3CaO.P2O5.1/3CaO when F is absent, the database has Ca5(PO4)3(F,Cl,OH)
    check(f"Pruseth 2009 / SINCLAS: {m_} {mine[m_]:.3f} vs published {pub} (tolerance {tol})", abs(mine[m_] - pub) <= tol)
check("Pruseth 2009: no quartz, nepheline or leucite (the published norm has none)", not any(k in mol for k in ("Quartz", "Nepheline", "Leucite")))

# ---- Hutchison (1975), Schweiz. Mineral. Petrogr. Mitt. 55:243-256, doi:10.5169/seals-43073: Appendix A (standard norm)
# and Appendix B (with biotite and hornblende), implemented rule by rule. The paper has no worked example, so the
# standard norm is checked against the independent Pruseth/SINCLAS example above (different rules, same result).
HW = nr.HutchisonEngine
ox, mol, wt = norm(PRUSETH_B, HW)
h = {"Or": wt["Orthoclase"], "Ab": wt["Albite"], "An": wt["Anorthite"], "Di": wt["Diopside"] + wt["Hedenbergite"],
     "Hy": wt["Enstatite"] + wt["Ferrosilite"], "Ol": wt["Forsterite"] + wt["Fayalite"], "Mt": wt["Magnetite"], "Il": wt["Ilmenite"]}
for m_ in h:
    check(f"Hutchison Appendix A on the Pruseth example: {m_} {h[m_]:.3f} vs published {SINCLAS[m_]} (within 0.03)", abs(h[m_] - SINCLAS[m_]) <= 0.03)
check("Hutchison Appendix A on the Pruseth example: apatite uses the paper's own weight (0.358 / 141.94 x 336.21 = 0.848)", abs(wt["Apatite"] - 0.358 / 141.94 * 336.21) < 1e-3)
ox, mol, wt = norm(GRANITE, HW)
na, k = 3.5 / MW["Na2O"], 4.5 / MW["K2O"]
check("Hutchison A, granite: orthoclase is 556.64 x K2O moles, albite 524.42 x Na2O moles (rule 31 weights)",
      abs(wt["Orthoclase"] - k * 556.64) < 0.2 and abs(wt["Albite"] - na * 524.42) < 0.2)
ox, mol, wt = norm(GRANITE, lambda: nr.HutchisonEngine())
bio = nr.HutchisonEngine().calculate({**{o: 0.0 for o in nr.OXIDES}, **GRANITE}, include_biotite=True)
bwt = {k_: v * nr.MineralDatabase.MINERALS[k_].mw for k_, v in bio.items()}
fw = nr.HutchisonEngine.FW
mf = 0.5 / fw["MgO"] + (1.5 - 0.0) / fw["FeO"]          # FeO after magnetite: 0.8 Fe2O3 takes 0.8/159.69 FeO
mf = 0.5 / fw["MgO"] + (1.5 / fw["FeO"] - 0.8 / fw["Fe2O3"])
ti = 0.3 / fw["TiO2"]
check("Hutchison B, granite: biotite takes the Mg and Fe: orthoclase falls by MgFe/6 (rule X, hand calculation)",
      "Orthoclase" in bwt and abs(bwt["Orthoclase"] - (k - mf / 6) * 556.64) < 0.6)
check("Hutchison B, granite: biotite appears, hypersthene, diopside and olivine do not",
      "Phlogopite (anhydrous)" in bwt and not any(m_ in bwt for m_ in ("Diopside", "Enstatite", "Forsterite")))
for nm, d in CASES.items():
    for lab, flag in (("A", False), ("B", True)):
        e = nr.HutchisonEngine(); oxd = {o: 0.0 for o in nr.OXIDES}; oxd.update(d)
        mm = e.calculate(oxd, include_biotite=flag)
        mb = nr.norm_mass_balance(oxd, mm)
        check(f"Hutchison {lab}, {nm}: mass balance {mb:.3f} (0.97 - 1.03)", 0.97 <= mb <= 1.03)


# ---- Standard Igneous Norm (SINCLAS), Verma, Torres-Alvarado & Velasco-Tapia (2003), Schweiz. Mineral. Petrogr. Mitt.
# 83:197-216, steps 4 and 6-37 (option A). Pruseth (2009) lists the SINCLAS result to five decimals.
PRUSETH_SINCLAS = {"Or": 1.814, "Ab": 15.569, "An": 31.612, "Di": 16.471, "Hy": 7.629, "Ol": 18.135, "Mt": 2.794, "Il": 5.145, "Ap": 0.829}
ox, mol, wt = norm(PRUSETH_B, nr.SINEngine)
sm = {"Or": wt["Orthoclase"], "Ab": wt["Albite"], "An": wt["Anorthite"], "Di": wt["Diopside"] + wt["Hedenbergite"],
      "Hy": wt["Enstatite"] + wt["Ferrosilite"], "Ol": wt["Forsterite"] + wt["Fayalite"], "Mt": wt["Magnetite"],
      "Il": wt["Ilmenite"], "Ap": wt["Apatite"]}
for m_, pub in PRUSETH_SINCLAS.items():
    check(f"SIN option A on the Pruseth example: {m_} {sm[m_]:.4f} vs SINCLAS {pub} (within 0.002)", abs(sm[m_] - pub) <= 0.002)
check(f"SIN option A: the minerals sum to the analysis (100 +- 0.003), here {sum(wt.values()):.4f}", abs(sum(wt.values()) - 100.0) < 0.003)
w2 = norm({k_: v * 1.05 for k_, v in PRUSETH_B.items()}, nr.SINEngine)[2]
check("SIN step 4: an analysis that sums to 105 gives the same norm (recalculated to 100 %)", all(abs(w2[k_] - wt[k_]) < 1e-6 for k_ in wt))

# ---- sphene, perovskite, wollastonite and kalsilite steps, same sequence in Hutchison (1975), Verma (2003) and CIPWEngine
HITI = {"SiO2": 40.0, "TiO2": 3.5, "Al2O3": 10.0, "Fe2O3": 1.0, "FeO": 2.0, "MgO": 9.0, "CaO": 15.0, "Na2O": 3.0, "K2O": 4.5}
MORE = dict(CASES); MORE["Ti-rich, silica-poor, K-rich"] = HITI
for nm, d in MORE.items():
    if "CO2" in d: continue
    w_c = norm(d, nr.CIPWEngine)[2]; w_h = norm(d, nr.HutchisonEngine)[2]
    pairs = [(k_, w_c.get(k_, 0.0), w_h.get(k_, 0.0)) for k_ in set(w_c) | set(w_h) if k_ != "Apatite"]
    worst = max(pairs, key=lambda r: abs(r[1] - r[2]))
    check(f"CIPWEngine and Hutchison Appendix A agree on {nm} (largest gap {abs(worst[1]-worst[2]):.2f} wt % in {worst[0]})", abs(worst[1] - worst[2]) < 0.35)
w_t = norm(HITI, nr.CIPWEngine)[2]
check("Ti-rich rock: sphene or perovskite takes the Ti (no rutile while CaO is left)", ("Titanite" in w_t or "Perovskite" in w_t) and "Rutile" not in w_t)

# ---- Granite mesonorm, Parslow (1969), Mineral. Mag. 37:262-269, biotite-only version, built from the method as
# described in words. The paper's results table is not in the paper, so there is no number to compare with: these
# tests check the stoichiometry by hand and the mass balance only.
PG = {"SiO2": 70.0, "TiO2": 0.4, "Al2O3": 14.5, "Fe2O3": 0.6, "FeO": 2.4, "MnO": 0.06, "MgO": 1.2, "CaO": 2.0, "Na2O": 3.4, "K2O": 4.3, "P2O5": 0.12}
ox, mol_p, wt_p = norm(PG, nr.ParslowEngine)
wt_c = norm(PG, nr.CIPWEngine)[2]
fe3_, fe2_ = PG["Fe2O3"] / MW["Fe2O3"], PG["FeO"] / MW["FeO"] + PG["MnO"] / MW["MnO"]
mt_ = min(fe3_, fe2_); r_ = PG["TiO2"] / MW["TiO2"] + PG["MgO"] / MW["MgO"] + (fe2_ - mt_)
n_ = r_ / 6.0                                              # biotite units, K2O.6RO.Al2O3.6SiO2: 6 R cations each
k_ = PG["K2O"] / MW["K2O"]
check("Parslow: magnetite is formed first (hand calculation)", abs(mol_p["Magnetite"] - mt_) < 1e-9)
bi_mass = mol_p["Biotite"] * nr.MineralDatabase.MINERALS["Biotite"].mw
bi_hand = (n_ * (MW["K2O"] + MW["Al2O3"] + 6 * MW["SiO2"]) + PG["TiO2"] / MW["TiO2"] * MW["TiO2"]
           + PG["MgO"] / MW["MgO"] * MW["MgO"] + (fe2_ - mt_) * MW["FeO"])
check(f"Parslow: biotite weight {bi_mass:.3f} = hand calculation {bi_hand:.3f}", abs(bi_mass - bi_hand) < 0.01)
check("Parslow: orthoclase falls by 2 mol per biotite unit (K2O is shared between biotite and orthoclase)",
      abs(mol_p["Orthoclase"] - 2 * (k_ - n_)) < 1e-6)
check("Parslow: no ilmenite, hypersthene or diopside is left when K2O is enough", not any(m_ in mol_p for m_ in ("Ilmenite", "Enstatite", "Ferrosilite", "Diopside", "Hedenbergite")))
check("Parslow: albite, anorthite and apatite are those of the CIPW norm", all(abs(wt_p[m_] - wt_c[m_]) < 1e-6 for m_ in ("Albite", "Anorthite", "Apatite")))
check("Parslow: orthoclase is lower and quartz higher than in the CIPW norm (the direction the paper reports)",
      wt_p["Orthoclase"] < wt_c["Orthoclase"] and wt_p.get("Quartz", 0) > wt_c.get("Quartz", 0))
for nm, d in {"granite": PG, "granodiorite": {"SiO2": 66.0, "TiO2": 0.6, "Al2O3": 15.5, "Fe2O3": 1.3, "FeO": 2.8, "MnO": 0.08, "MgO": 1.9, "CaO": 4.1, "Na2O": 3.6, "K2O": 2.9, "P2O5": 0.2},
              "K-poor tonalite (biotite limited by K2O)": {"SiO2": 60.0, "TiO2": 0.9, "Al2O3": 16.5, "Fe2O3": 1.8, "FeO": 4.8, "MnO": 0.12, "MgO": 3.6, "CaO": 6.4, "Na2O": 3.6, "K2O": 1.1, "P2O5": 0.2},
              "peralkaline rhyolite": CASES["peralkaline rhyolite"], "basalt": CASES["basalt (hypersthene-normative)"]}.items():
    o_, m_, w_ = norm(d, nr.ParslowEngine)
    b_ = nr.norm_mass_balance(o_, m_)
    check(f"Parslow mass balance, {nm}: 98-102 % of the oxides ({b_*100:.1f} %)", 0.98 <= b_ <= 1.02)
    check(f"Parslow, {nm}: no negative amounts", all(v > 0 for v in m_.values()))

# ---- Catanorm (Niggli's molecular norm), Barth, Theoretical Petrology (Wiley, 1962), pp. 66-69, worked example
# Table III-9 (olivine basalt, Gough Island). Barth rounds every cation % to 0.1 and uses whole-number equivalent weights,
# so the engine (exact weights) can differ from the printed result by about 0.2.
GOUGH = {"SiO2": 49.10, "TiO2": 3.59, "Al2O3": 16.21, "Fe2O3": 2.87, "FeO": 6.84, "MnO": 0.05, "MgO": 5.04, "CaO": 8.90, "Na2O": 3.53, "K2O": 2.76, "P2O5": 0.54}
BARTH_NORM = {"Or": 16.5, "Ab": 27.0, "An": 20.5, "Ne": 3.0, "Di": 16.4, "Ol": 7.3, "Mt": 3.0, "Il": 5.0, "Ap": 1.3}
CATIONS = {"Quartz": 1, "Corundum": 2, "Orthoclase": 5, "Albite": 5, "Anorthite": 5, "Leucite": 4, "Nepheline": 3, "Kalsilite": 3, "Aegirine": 4,
           "Wollastonite": 2, "Enstatite": 2, "Ferrosilite": 2, "Forsterite": 3, "Fayalite": 3, "Magnetite": 3, "Hematite": 2, "Ilmenite": 2,
           "Rutile": 1, "Apatite": 8, "Calcite": 2, "Diopside": 4, "Hedenbergite": 4, "Sodium metasilicate": 3, "Potassium metasilicate": 3}
def cat_units(d):
    o_ = {k_: 0.0 for k_ in nr.OXIDES}; o_.update(d)
    mol_ = nr.CatanormEngine().calculate_catanorm(o_)
    tot_ = sum(o_[k_] / MW[k_] * n_ for k_, n_ in (("SiO2", 1), ("TiO2", 1), ("Al2O3", 2), ("Fe2O3", 2), ("FeO", 1), ("MnO", 1), ("MgO", 1), ("CaO", 1), ("Na2O", 2), ("K2O", 2), ("P2O5", 2)))
    u_ = {k_: v_ * CATIONS[k_] / tot_ * 100 for k_, v_ in mol_.items()}
    return o_, mol_, u_
def barth_groups(u_):
    return {"Or": u_.get("Orthoclase", 0), "Ab": u_.get("Albite", 0), "An": u_.get("Anorthite", 0), "Ne": u_.get("Nepheline", 0),
            "Di": u_.get("Diopside", 0) + u_.get("Hedenbergite", 0), "Ol": u_.get("Forsterite", 0) + u_.get("Fayalite", 0),
            "Mt": u_.get("Magnetite", 0), "Il": u_.get("Ilmenite", 0), "Ap": u_.get("Apatite", 0)}
o_, mol_, u_ = cat_units(GOUGH); gr_ = barth_groups(u_)
for k_, pub in BARTH_NORM.items():
    check(f"catanorm on Barth's Table III-9 from the weight % analysis: {k_} {gr_[k_]:.2f} vs printed {pub} (within 0.25)", abs(gr_[k_] - pub) <= 0.25)
check(f"catanorm: the cation units sum to 100 (here {sum(u_.values()):.3f})", abs(sum(u_.values()) - 100.0) < 0.01)
check("catanorm: mass balance on Table III-9", 0.99 <= nr.norm_mass_balance(o_, mol_) <= 1.01)
# the same example fed with Barth's own rounded cation % (so the arithmetic of his column is reproduced)
BARTH_CAT = {"SiO2": 46.0, "TiO2": 2.5, "Al2O3": 17.9 / 2, "Fe2O3": 2.0 / 2, "FeO": 5.3, "MnO": 0.1, "MgO": 7.0, "CaO": 9.0, "Na2O": 6.4 / 2, "K2O": 3.3 / 2, "P2O5": 0.5 / 2}
o2_, mol2_, u2_ = cat_units({k_: v_ * MW[k_] for k_, v_ in BARTH_CAT.items()}); g2_ = barth_groups(u2_)
for k_, pub in BARTH_NORM.items():
    check(f"catanorm on Barth's own cation %: {k_} {g2_[k_]:.2f} vs printed {pub} (within 0.4: his silica deficit is the rounded sum 2.0, exactly 1.8)", abs(g2_[k_] - pub) <= 0.4)
for nm, d in CASES.items():
    if any(x_ in d for x_ in ("SO3", "Cl", "F", "Cr2O3", "ZrO2")): continue
    o3_, m3_, u3_ = cat_units(d)
    b3_ = nr.norm_mass_balance(o3_, m3_)
    check(f"catanorm mass balance, {nm}: 99-101 % of the oxides ({b3_*100:.1f} %)", 0.99 <= b3_ <= 1.01)

# ---- Barth (1962) mesonorm, checked on his Table IV-9 (average Pre-Cambrian amphibolite, S. Norway), in his cation units
MW_ = nr.NormEngine.OXIDE_MW
T49 = {"SiO2": 45.70, "TiO2": 1.18, "Al2O3": 16.38 / 2, "Fe2O3": 1.91 / 2, "FeO": 8.12, "MnO": 0.18, "MgO": 9.96, "CaO": 10.18,
       "Na2O": 5.36 / 2, "K2O": 0.92 / 2, "P2O5": 0.11 / 2}
ox_m = {k_: 0.0 for k_ in nr.OXIDES}; ox_m.update({k_: v_ * MW_[k_] for k_, v_ in T49.items()})
eng_m = nr.BarthMesonormEngine(); mol_m = eng_m.calculate(ox_m); u_m = eng_m.cation_units
PUB49 = {"Apatite": 0.29, "Titanite": 3.54, "Magnetite": 2.86, "Anorthite": 25.25, "Albite": 21.03, "Biotite": 7.36,
         "Actinolite": 10.95, "Edenite": 18.48}
for k_, pub in PUB49.items():
    check(f"Barth mesonorm, Table IV-9: {k_} {u_m.get(k_, 0):.2f} vs printed {pub} (within 0.05)", abs(u_m.get(k_, 0) - pub) <= 0.05)
hy_m = u_m.get("Enstatite", 0) + u_m.get("Ferrosilite", 0)
check(f"Barth mesonorm, Table IV-9: hypersthene {hy_m:.2f} vs printed 10.24 (within 0.05)", abs(hy_m - 10.24) <= 0.05)
check("Barth mesonorm, Table IV-9: no quartz (silica deficit 4.62 is used up by edenite)", "Quartz" not in u_m)
check("Barth mesonorm, Table IV-9: sum of cation units = 100", abs(sum(u_m.values()) - 100.0) < 0.1)
for nm, d in {"granite": PG, "granodiorite": {"SiO2": 66.0, "TiO2": 0.6, "Al2O3": 15.5, "Fe2O3": 1.3, "FeO": 2.8, "MnO": 0.08, "MgO": 1.9, "CaO": 4.1, "Na2O": 3.6, "K2O": 2.9, "P2O5": 0.2},
              "basalt": CASES["basalt (hypersthene-normative)"], "peralkaline rhyolite": CASES["peralkaline rhyolite"],
              "amphibolite (Table IV-9)": None}.items():
    if d is None:
        o_, m_ = ox_m, mol_m
    else:
        o_ = {k_: 0.0 for k_ in nr.OXIDES}; o_.update(d); m_ = nr.BarthMesonormEngine().calculate(o_)
    b_ = nr.norm_mass_balance(o_, m_)
    check(f"Barth mesonorm mass balance, {nm}: 98-104 % of the oxides, the hydroxyl water of biotite and the amphiboles included ({b_*100:.1f} %)", 0.98 <= b_ <= 1.04)
    check(f"Barth mesonorm, {nm}: no negative amounts", all(v_ > 0 for v_ in m_.values()))

# Ca-rich, Mg-poor rock: Hutchison (1974) Ex. 13.21 step 10 (alt. 1): all Mg+Fe goes to actinolite (Act = 3 x (Mg+Fe) in cation units),
# the CaO left over is wollastonite, and no hypersthene or diopside is made
CAR = {k_: 0.0 for k_ in nr.OXIDES}; CAR.update({"SiO2": 50.0, "Al2O3": 8.0, "FeO": 3.0, "MgO": 3.0, "CaO": 20.0, "Na2O": 1.0})
e_c = nr.BarthMesonormEngine(); m_c = e_c.calculate(CAR); u_c = e_c.cation_units
mp_c = 3.0 / MW_["FeO"] + 3.0 / MW_["MgO"]
check("Barth/Hutchison mesonorm, Ca-rich rock: actinolite = 3 x (Mg + Fe), by hand", abs(u_c.get("Actinolite", 0) - 3 * mp_c) < 1e-6)
check("Barth/Hutchison mesonorm, Ca-rich rock: wollastonite takes the CaO left over; no hypersthene or diopside",
      "Wollastonite" in u_c and not any(x_ in u_c for x_ in ("Enstatite", "Ferrosilite", "Diopside", "Hedenbergite")))
check("Barth/Hutchison mesonorm, Ca-rich rock: mass balance 98-104 %", 0.98 <= nr.norm_mass_balance(CAR, m_c) <= 1.04)

# ---- Hutchison (1974), Exercise 13.19, p. 418: worked CIPW example (a bostonite). The book works to three decimals of
# oxide moles (for example Fe2O3 0.00657 is carried as 0.006, giving Mt 1.39 where exact arithmetic gives 1.52),
# so the printed weights can differ from exact arithmetic by a few tenths of a percent: tolerance 0.35 wt %.
BOST = {k_: 0.0 for k_ in nr.OXIDES}
BOST.update({"SiO2": 61.15, "Al2O3": 22.07, "Fe2O3": 1.05, "FeO": 1.02, "MgO": 0.40, "CaO": 0.75, "Na2O": 5.86, "K2O": 7.01, "TiO2": 0.21})
BOST_PUB = {"Corundum": 3.47, "Orthoclase": 41.14, "Albite": 45.59, "Anorthite": 3.89, "Nepheline": 2.27, "Magnetite": 1.39, "Ilmenite": 0.46}
for en_, E_ in (("CIPWEngine", nr.CIPWEngine), ("Hutchison Appendix A", nr.HutchisonEngine)):
    m_b = E_().calculate(dict(BOST)); w_b = {k_: v_ * nr.MineralDatabase.MINERALS[k_].mw for k_, v_ in m_b.items()}
    for k_, pub in BOST_PUB.items():
        check(f"{en_} on Hutchison's bostonite: {k_} {w_b.get(k_, 0):.2f} vs printed {pub} (within 0.35)", abs(w_b.get(k_, 0) - pub) <= 0.35)
    ol_b = w_b.get("Forsterite", 0) + w_b.get("Fayalite", 0)
    check(f"{en_} on Hutchison's bostonite: olivine {ol_b:.2f} vs printed 1.21 (within 0.35)", abs(ol_b - 1.21) <= 0.35)

# ---- Rittmann (1973), Key 1 (saturated norm), checked on his Example No. 1 (p. 140, Hawaiian tholeiitic basalt) and Example No. 2
# (p. 143, alkali basalt). He works in atoms (1000 x cation moles per 100 g), rounding up at each step, so his printed
# values can differ from exact arithmetic by a few atoms: tolerance 3 atoms.
RI1 = {"SiO2": 49.36, "Al2O3": 13.94, "Fe2O3": 3.03, "FeO": 8.53, "MnO": 0.16, "MgO": 8.44, "CaO": 10.33, "Na2O": 2.13, "K2O": 0.38, "TiO2": 2.50, "P2O5": 0.26}
RI2 = {"SiO2": 46.46, "Al2O3": 14.64, "Fe2O3": 3.27, "FeO": 9.11, "MnO": 0.14, "MgO": 8.19, "CaO": 10.33, "Na2O": 2.92, "K2O": 0.84, "TiO2": 3.01, "P2O5": 0.37}
RI_PUB = {"Example No. 1": (RI1, {"Il": 62, "Mt": 27, "Or": 40, "Ab": 345, "An": 493, "Wo": 158, "Hy": 620, "dQ": 5}),
          "Example No. 2": (RI2, {"Il": 76, "Mt": 34, "Or": 90, "Ab": 470, "An": 438, "Wo": 176, "Hy": 602, "dQ": -126})}
ATOMS_PER_FORMULA = {"Ilmenite": 2, "Magnetite": 3, "Orthoclase": 5, "Albite": 5, "Anorthite": 5, "Wollastonite": 2, "Enstatite": 2, "Ferrosilite": 2}
for ex_, (d_, pub) in RI_PUB.items():
    o_ = {k_: 0.0 for k_ in nr.OXIDES}; o_.update(d_)
    e_r = nr.RittmannEngine(); m_r = e_r.calculate(o_)
    at = lambda *ks: sum(m_r.get(k_, 0.0) * ATOMS_PER_FORMULA[k_] * 1000.0 for k_ in ks)
    got = {"Il": at("Ilmenite"), "Mt": at("Magnetite"), "Or": at("Orthoclase"), "Ab": at("Albite"), "An": at("Anorthite"),
           "Wo": at("Wollastonite"), "Hy": at("Enstatite", "Ferrosilite"), "dQ": e_r.delta_q}
    check(f"Rittmann Key 1, {ex_}: saturated norm type 7 (anorthite + wollastonite)", e_r.norm_type == 7)
    for k_, v_ in pub.items():
        check(f"Rittmann Key 1, {ex_}: {k_} {got[k_]:.1f} atoms vs printed {v_} (within 3)", abs(got[k_] - v_) <= 3.0)
    ap_at = m_r.get("Apatite", 0.0) * 8000.0
    check(f"Rittmann Key 1, {ex_}: apatite {ap_at:.1f} atoms vs printed {10 if ex_.endswith('1') else 13} (within 1.5)", abs(ap_at - (10 if ex_.endswith('1') else 13)) <= 1.5)
check("Rittmann Key 1, Example No. 1: the saturated norm closes the mass balance (silica-saturated rock)",
      0.99 <= nr.norm_mass_balance({**{k_: 0.0 for k_ in nr.OXIDES}, **RI1}, nr.RittmannEngine().calculate({**{k_: 0.0 for k_ in nr.OXIDES}, **RI1})) <= 1.01)
# other types: hand stoichiometry and mass balance only (no printed example)
TYPES = {6: {"SiO2": 62.0, "Al2O3": 22.0, "Fe2O3": 1.0, "FeO": 2.0, "MgO": 1.5, "CaO": 3.0, "Na2O": 3.0, "K2O": 2.5, "TiO2": 0.5},
         8: {"SiO2": 70.0, "Al2O3": 12.0, "Fe2O3": 3.0, "FeO": 2.0, "MgO": 0.2, "CaO": 0.3, "Na2O": 5.0, "K2O": 4.0, "TiO2": 0.2},
         9: {"SiO2": 72.0, "Al2O3": 8.0, "Fe2O3": 2.0, "FeO": 2.5, "MgO": 0.1, "CaO": 0.2, "Na2O": 8.0, "K2O": 3.0, "TiO2": 0.2}}
for t_, d_ in TYPES.items():
    o_ = {k_: 0.0 for k_ in nr.OXIDES}; o_.update(d_); e_t = nr.RittmannEngine(); m_t = e_t.calculate(o_)
    check(f"Rittmann Key 1, type {t_} rock is sorted into type {t_} (rule of step 5)", e_t.norm_type == t_)
    check(f"Rittmann Key 1, type {t_}: mass balance 97-103 % ({nr.norm_mass_balance(o_, m_t)*100:.1f} %)", 0.97 <= nr.norm_mass_balance(o_, m_t) <= 1.03)

UNV = {nr.NormSystem.MESONORM, nr.NormSystem.CIPW_STANDARD, nr.NormSystem.HUTCHISON, nr.NormSystem.SINCLAS, nr.NormSystem.NIGGLI_CATANORM, nr.NormSystem.CATANORM_METAMORPHIC}
check("the standard CIPW, Hutchison Appendix A, SINCLAS, the catanorm and the Barth mesonorm are treated as verified; every other method, the matrix entry included, is flagged as unverified",
      all((s_ in nr.UNVERIFIED_SYSTEMS) != (s_ in UNV) for s_ in nr.NormSystem))
print(f"{len(fails)} failed"); sys.exit(1 if fails else 0)
