"""Reference tables of the software plugins, against values copied from the cited sources.
Run: xvfb-run -a python tests/test_sw_refdata.py"""
import ast, importlib.util, os, re, sys
import tkinter as tk
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.path import Path

root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SW = os.path.join(root_dir, "plugins", "software")
fails = []
def check(label, cond):
    print(("ok   " if cond else "FAIL ") + label)
    if not cond: fails.append(label)

def load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(SW, name + ".py"))
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return module

cs = load("compositional_stats_pro")
N = cs.NORMALIZING
REE = cs.REE_ELEMENTS
def row(text): return dict(zip(REE, map(float, text.split())))
# pyrolite refcomp: Chondrite_SM89, PM_MS95, NMORB_SM89 (La ... Lu, ppm)
check("chondrite = Sun & McDonough 1989", N["chondrite"] == row(".237 .612 .095 .467 .153 .058 .2055 .0374 .254 .0566 .1655 .0255 .17 .0254"))
check("primitive mantle = McDonough & Sun 1995", N["primitive_mantle"] == row(".648 1.675 .254 1.25 .406 .154 .544 .099 .674 .149 .438 .068 .441 .0675"))
check("N-MORB = Sun & McDonough 1989", N["n_morb"] == row("2.5 7.5 1.32 7.3 2.63 1.02 3.68 .67 4.55 1.01 2.97 .456 3.05 .455"))

def field(si, alk):
    return [n for n, v in cs.TAS_FIELDS.items() if Path(v).contains_point((si, alk))]
for si, alk, want in ((49, 3, "Subalkalic Basalt"), (60, 4, "Andesite"), (73, 8, "Rhyolite"), (55, 2, "Basaltic Andesite"), (42, 1.5, "Picrite")):
    check(f"TAS: SiO2 {si}, alkalis {alk} is {want}", field(si, alk) == [want])

tk_root = tk.Tk(); tk_root.withdraw()
class App: samples = []
p = cs.CompositionalStatsProPlugin.__new__(cs.CompositionalStatsProPlugin)
p.app = App()
App.samples = [{"SiO2": 49.0, "Na2O": 2.5, "K2O": 0.5, "FeO": 10.0, "MgO": 8.0}]
fig, ax = plt.subplots(); p._plot_tas(ax)
check("TAS plot draws the 17 Le Maitre fields", len(ax.patches) == len(cs.TAS_FIELDS) == 17)
fig, ax = plt.subplots(); p._plot_afm(ax)
xy = ax.lines[0].get_xydata()
check("AFM plot draws the Irvine & Baragar divide, first point F35 A60 M5", len(xy) == 15 and np.allclose(xy[0], [0.375, np.sqrt(3) / 2 * 0.05]))

p.adv_text = tk.Text(tk_root)
granite = {"SiO2": 72.0, "Al2O3": 14.0, "FeO": 1.5, "Fe2O3": 0.8, "MgO": 0.5, "CaO": 1.5, "Na2O": 3.5, "K2O": 4.5, "TiO2": 0.3, "P2O5": 0.1}
App.samples = [granite, {"SiO2": 50.0}]
p._calc_cipw()
out = p.adv_text.get("1.0", "end")
def value(mineral):
    m = re.search(rf"{mineral}: ([0-9.]+)", out); return float(m.group(1)) if m else None
# hand calculation: each mole of K2O (Na2O) makes two moles of orthoclase (albite)
check("CIPW: orthoclase 26.59 wt% and albite 29.62 wt% (hand calculation)", abs(value("Orthoclase") - 26.59) < 0.02 and abs(value("Albite") - 29.62) < 0.02)
check("CIPW: the granite is quartz-normative near 30 wt%, not 0.3 x SiO2", 29 < value("Quartz") < 31)
check("CIPW: a sample without the oxides is reported as skipped", "Sample 2: skipped, missing Al2O3" in out)
total_fe = dict(granite); del total_fe["FeO"], total_fe["Fe2O3"]; total_fe["Fe2O3T"] = 2.47
App.samples = [total_fe]; p._calc_cipw()
check("CIPW: total iron as Fe2O3T is converted and said so", "Fe2O3T: all iron taken as FeO" in p.adv_text.get("1.0", "end"))
tk_root.destroy()

geo = load("geochronology_suite").GeochronologySuitePlugin
check("U and Rb decay constants: Jaffey 1971, Villa 2015; no second, conflicting table",
      (geo.LAMBDA_238, geo.LAMBDA_235, geo.U238_U235, geo.LAMBDA_87RB) == (1.55125e-10, 9.8485e-10, 137.818, 1.3972e-11)
      and not hasattr(geo, "DECAY_CONSTANTS"))

lit = load("literature_comparison").LiteratureComparisonPlugin.REFERENCE_DATABASE
check("literature examples carry no DOI and are marked unverified", all(not v["doi"] and v["citation"].startswith("UNVERIFIED") for v in lit.values()))
iso = load("isotope_mixing_models")
ends = next(v for v in vars(iso).values() if isinstance(v, type) and hasattr(v, "END_MEMBERS")).END_MEMBERS
check("built-in isotope end-members say they are not verified", all(e["reference"].endswith("not verified") for e in ends.values()))

print(f"\n{len(fails)} failure(s)")
sys.exit(1 if fails else 0)
