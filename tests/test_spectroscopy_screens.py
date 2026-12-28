"""Spectroscopy screens: statistics buttons and file import, RGB bands, save-method then predict.

Synthetic spectra with a known concentration; nothing here comes from an instrument.
Run: xvfb-run -a python tests/test_spectroscopy_screens.py
"""
import sys
import tempfile
import types
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "plugins/software"))
import spectroscopy_analysis_suite as s
import advanced_spectroscopy_suite as a

for name in ("showinfo", "showwarning", "showerror"):
    setattr(messagebox, name, lambda *x, **k: None)
tmp = Path(tempfile.mkdtemp())
rng = np.random.default_rng(3)
wl = np.linspace(400, 700, 60)
conc = np.linspace(1, 10, 14)
txt = lambda v: ",".join(f"{q:.6f}" for q in v)
spec = [c * np.exp(-((wl - 520) / 30) ** 2) + 0.05 + rng.normal(0, .002, 60) for c in conc]
rows = [{"Sample_ID": f"s{i}", "Wavelength": txt(wl), "Intensity": txt(y), "Concentration": c}
        for i, (y, c) in enumerate(zip(spec, conc))]

root = tk.Tk()
app = types.SimpleNamespace(root=root, data_hub=types.SimpleNamespace(
    get_all=lambda: rows, register_observer=lambda o: None))


def walk(w):
    yield w
    for child in w.winfo_children():
        yield from walk(child)


# Statistics: the two buttons exist and work on files loaded in manual mode
suite = s.SpectroscopyAnalysisSuite(app)
suite.show_interface()
stats = suite.tabs["statistics"]
paths = []
for i in (0, 1):
    paths.append(tmp / f"a{i}.csv")
    paths[-1].write_text("wavelength,intensity\n400,%d\n500,%d\n" % (i + 1, i + 3))
filedialog.askopenfilenames = lambda **k: tuple(map(str, paths))
stats.import_mode_var.set("manual"); stats._switch_import_mode(); stats._manual_import()
names = [w.cget("text") for w in walk(stats.frame) if isinstance(w, ttk.Button)]
assert "Compute Statistics" in names and "Export CSV" in names, names
stats._compute_stats()
assert np.allclose(stats.mean, [1.5, 3.5])

# Advanced: ENVI band selectors, then save a method and predict with it
adv = a.AdvancedSpectroscopySuite(app)
manager = adv.method_manager = a.MethodManager(tmp / "methods")
adv.show_interface()

rng.random((4, 5, 9)).astype("<f4").tofile(tmp / "c.img")
(tmp / "c.hdr").write_text("ENVI\nsamples = 5\nlines = 4\nbands = 9\ndata type = 4\ninterleave = bip\n")
files = iter([str(tmp / "c.img"), str(tmp / "c.hdr")])
filedialog.askopenfilename = lambda **k: next(files)


class Now:
    def __init__(self, target, **kw): self.target = target
    def start(self): self.target()


a.threading.Thread = Now
hyper = adv.tabs["hyperspectral"]
hyper._load(); root.update()
adv.ui_queue.queue.get()() if not adv.ui_queue.queue.empty() else None
root.update()
assert (hyper.r_band.get(), hyper.g_band.get(), hyper.b_band.get()) == ("0", "3", "6")

apply_tab, batch = adv.tabs["apply"], adv.tabs["batch"]
for kind in ("PLS", "PCR"):
    w = a.MethodWizard(adv.window, app, manager)
    w.sample_listbox.selection_set(0, 11); w._next(); w._next()
    w.model_type.set(kind); w._next(); w.n_comp.set(2); w.cv_folds.set(4); w._next()
    w.run_btn.invoke(); w.diag_btn.invoke(); w._next()
    w.method_name.insert(0, kind); w.save_btn.invoke()
    apply_tab._refresh_lists()
    i = list(apply_tab.method_listbox.get(0, "end")).index(kind)
    apply_tab.method_listbox.selection_clear(0, "end"); apply_tab.method_listbox.selection_set(i)
    apply_tab._on_method_select(None); apply_tab.sample_combo.current(6); apply_tab._predict()
    assert abs(float(apply_tab.result_var.get()) - conc[6]) < 0.15, (kind, apply_tab.result_var.get())
print("ALL OK")
