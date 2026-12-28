"""Regressions for the geochemistry / statistics software plugins audit.
Run: xvfb-run -a python tests/test_sw_audit_geo.py"""
import os, sys, importlib.util
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import tkinter as tk
from tkinter import messagebox, simpledialog

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import data_hub, unit_standardizer

shown, errors, fails = [], [], []
for _n in ("showinfo", "showwarning", "showerror"):
    setattr(messagebox, _n, lambda *a, _n=_n, **k: shown.append((_n,) + a))
messagebox.askyesno = lambda *a, **k: True
root = tk.Tk(); root.withdraw()
root.report_callback_exception = lambda *a: errors.append(a)


def load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "plugins", "software", name + ".py"))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


def check(label, cond):
    print(("ok   " if cond else "FAIL ") + label)
    if not cond:
        fails.append(label)


def rows(n=30):
    r = np.random.default_rng(3)
    return [dict(Sample_ID=f"S{i}", Rock=["basalt", "andesite", "rhyolite"][i % 3],
                 Longitude=34 + r.random(), Latitude=31 + r.random(), SiO2=45 + 25 * r.random(),
                 MgO=1 + 9 * r.random(), Na2O=2 + r.random(), K2O=1 + r.random(), FeO=3 + 4 * r.random(),
                 La_ppm=5 + 40 * r.random(), Yb_ppm=1 + r.random(), Y_ppm=10 + 30 * r.random(),
                 Nb_ppm=2 + 30 * r.random(), Rh=100 + i) for i in range(n)]


class App:
    def __init__(self, data):
        self.root = root; self.data_hub = data_hub.DataHub(); self.data_hub.add_samples(data)
        self.samples = self.data_hub.get_all()

    def import_data_from_plugin(self, data, units=None):
        self.data_hub.add_samples(data); self.samples = self.data_hub.get_all()


# normalization: opening does nothing by itself; import updates rows instead of duplicating them
m = load("advanced_normalization")
app = App(rows()); p = m.AdvancedNormalizationPlugin(app); p.open_window(); root.update()
check("opening normalization changes nothing", p.df.empty and len(app.samples) == 30)
p.method_var.set("Ratio Normalization"); p.elements_text.delete(1.0, tk.END); p.elements_text.insert(1.0, "La")
p._start_processing(); p._import_to_main()
check("normalization import adds columns, not rows", len(app.samples) == 30 and "La_corr" in app.samples[0])

# ague: 'replace' really replaces; Cancel imports nothing
m = load("ague_hg_mobility")
app = App([dict(Sample_ID="a", w=1, x=2, r=3, o=4, z=10)]); p = m.AgueHgMobilityPlugin(app); p.open_window()
for k, c in zip(p.GBT_FRACTIONS, "wxroz"):
    p.column_mappings[k].set(c)
p._start_processing()
simpledialog.askstring = lambda *a, **k: None; p._import_to_main()
check("Hg import cancel", len(app.samples) == 1)
simpledialog.askstring = lambda *a, **k: "replace"; p._import_to_main()
check("Hg import replace", len(app.samples) == 1 and "RAC_%" in app.samples[0])

# contouring: colour bar does not accumulate; text column refused; density goes onto the rows
m = load("interactive_contouring")
app = App(rows()); p = m.InteractiveContouringPlugin(app); p.open_window(); p._load_data()
p.x_var.set("SiO2"); p.y_var.set("MgO")
for method in ("2D Histogram", "Gaussian KDE"):
    p.method_var.set(method); p._start_generation(); root.update()
check("one colour bar", len(p.figure.axes) == 2)
p._import_to_main()
check("density column on existing rows", len(app.samples) == 30 and "Density_Gaussian_KDE_SiO2_MgO" in app.samples[0])

# kriging (runs on the UI thread)
m = load("spatial_kriging")
app = App(rows()); p = m.SpatialKrigingPlugin(app); p.open_window(); p._import_from_main()
check("coordinate detection", (p.lon_var.get(), p.lat_var.get()) == ("Longitude", "Latitude"))
p.value_var.set("SiO2"); p.grid_size_var.set(25)
p._start_interpolation(); p._start_interpolation()
check("kriging result, one colour bar", p.interpolation_result is not None and len(p.figure.axes) == 2)

# PCA/LDA explorer
m = load("pca_lda_explorer")
app = App(rows()); p = m.PCALDAExplorerPlugin(app); p.open_window(); root.update()
p.group_var.set("Rock"); p._select_all(); p.pc_x_var.set(40); p._run_analysis()
check("PC index clamped", "Complete" in p.status_var.get())
p.stats_test_type.set("anova"); p._update_stats_ui(); p.stats_var1.set("SiO2"); p.stats_group.set("Rock")
p._run_statistical_test()
check("ANOVA runs", "η²" in p.stats_results_text.get(1.0, tk.END))
p._exclude_outliers([0, 1])
check("excluded outliers stay excluded", len(p.samples) == 28 and len(app.samples) == 30)
p._select_trace()
check("'Y' does not select Yb", "Yb_ppm" not in [p.element_listbox.get(i) for i in p.element_listbox.curselection()])
p._select_all(); p._run_analysis(); p._export_to_main()
check("PC export updates rows", len(app.samples) == 30 and "PC1" in app.samples[5])

# geochemical explorer
m = load("geochemical_explorer")
app = App(rows()); p = m.GeochemicalExplorerPlugin(app); p.open_window(); root.update()
p._select_all_elements(); p._run_pca(); p.element_listbox.selection_clear(0, tk.END)
p.element_listbox.selection_set(0, 2); p._run_clustering(); p._export_results()
check("explorer export updates rows", len(app.samples) == 30 and {"PC1", "Cluster"} <= set(app.samples[0]))

# petrogenetic suite reads the standardised column names
m = load("petrogenetic_modeling_suite")
std, _ = unit_standardizer.standardize_rows([{"SiO2 (wt%)": 50, "La (ppm)": 7, "FeOt (wt%)": 9, "Fe2O3 (wt%)": 3}])
p = m.PetrogeneticModelingSuitePlugin(App(std))
s = std[0]
check("standardised names", p._oxide(s, "SiO2") == 50 and p._element(s, "La") == 7 and p._feo_total(s) == 9)

# uncertainty: nothing is invented when there is no error column
m = load("uncertainty_propagation")
p = m.IsotopeUncertaintyPro(App(rows())); p.missing_errors = 0
check("no invented 2 % error", p._get_error({"d": -20}, "d", -20.0) == 0.0 and p.missing_errors == 1)
p.tdf_db = {"tdf_entries": [{"taxon": "mammal", "Δ13C_mean": 1.0, "Δ15N_mean": 3.0}]}
check("no invented TDF spread", p._lookup_tdf(taxon="mammal") is None)

# geochem_advanced: workers only queue UI updates
m = load("geochem_advanced")
p = m.GeochemAdvancedPlugin(App(rows())); p.open_window()
hit = []
import threading
t = threading.Thread(target=lambda: p._ui(lambda: hit.append(threading.current_thread() is threading.main_thread())))
t.start(); t.join()
import time
for _ in range(20):
    root.update(); time.sleep(0.02)
check("queued callback runs on the main thread", hit == [True])

check("no exception in any Tk callback", not errors)
root.destroy()
print(f"{len(fails)} failures")
sys.exit(1 if fails else 0)
