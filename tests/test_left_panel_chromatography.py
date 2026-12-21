import sys, os, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hwpanel_helper import make_panel, FakeDriver, Check
import tkinter as tk
from tkinter import messagebox
import numpy as np
messagebox.showerror = lambda *a, **k: None
messagebox.showwarning = lambda *a, **k: None
messagebox.askyesno = lambda *a, **k: True
check = Check()
r = tk.Tk()
p, mod, hub, opened = make_panel("chromatography_analytical_unified_suite", "chromatography", r)
from datetime import datetime

check("categories", p.categories() == ["Titrators", "Benchtop NMR", "File import only"])
check("titrator models", p.models("Titrators") == ["Metrohm Titrino/Titrando", "Mettler Toledo T70/T90"])
check("titrator is serial", p.connection("Titrators", "Metrohm Titrino/Titrando")["kind"] == "serial")
check("NMR uses an address", p.connection("Benchtop NMR", "Magritek Spinsolve")["kind"] == "net")
check("file category has no connection", p.connection("File import only", "Instrument files")["kind"] == "none")
check("titrator fields", "Endpoint_mL" in p._boxes and "Peaks" not in p._boxes)

# Metrohm fake driver -> a real TitrationCurve
class FakeMetrohm(FakeDriver):
    def __init__(self, port=None):
        super().__init__(msg="Metrohm fake")
        self.port = port
    def read_curve(self):
        return mod.TitrationCurve(timestamp=datetime.now(), sample_id="T1", instrument="Metrohm X",
                                  volume_ml=np.array([0., 1, 2]), signal_mv=np.array([1., 2, 3]),
                                  endpoint_volume_ml=1.234, equivalence_points=[1.234])
    def get_result(self):
        return 0.5
mod.MetrohmTitratorDriver = FakeMetrohm
p.connect_device()
check("connected", p.driver is not None and str(p.read_btn.cget("state")) == "normal")
check("no stream for the titrator", str(p.stream_btn.cget("state")) == "disabled")
p.read_once()
check("endpoint and instrument filled", p.values["Endpoint_mL"].get() == "1.234" and p.values["Instrument"].get() == "Metrohm X")
check("result filled", p.values["Result"].get() == "0.5" and "EP 1.234" in p.live_var.get())
p.values["Titrant"].set("NaOH"); p.values["Result"].set("0.5 mol/L")
p.sample_id_var.set("S1")
check("row added", p.commit() is True and len(hub.rows) == 1)
row = hub.rows[0]
for k in ("Timestamp", "Sample_ID", "Instrument", "Titrant", "Method", "Equivalence_Points", "Result", "Endpoint_mL"):
    check(f"titration row has {k}", k in row)
check("result text", row["Result"] == "0.5 mol/L" and row["Titrant"] == "NaOH" and row["Equivalence_Points"] == "1")
check("all text", all(isinstance(x, str) for x in row.values()))

# Mettler single point
class FakeMettler(FakeDriver):
    def __init__(self, port=None):
        super().__init__(msg="Mettler fake")
    def read_continuous(self, duration_s=60, interval_s=1):
        return mod.TitrationCurve(timestamp=datetime.now(), sample_id="M", instrument="Mettler Toledo Titrator",
                                  volume_ml=np.array([2.5]), signal_mv=np.array([310.0]))
mod.MettlerTitratorDriver = FakeMettler
p.model_var.set("Mettler Toledo T70/T90"); p._on_model()
p.connect_device(); p.read_once()
check("Mettler point shown", "2.500 mL" in p.live_var.get())

# NMR
class FakeNMR(FakeDriver):
    def __init__(self, ip="localhost"):
        super().__init__(msg="NMR fake"); self.ip = ip
    def _spec(self, tag):
        return mod.MassSpectrum(timestamp=datetime.now(), sample_id=tag, technique="NMR", instrument="Magritek X",
                                ionization="N/A", mz=np.arange(3.), intensity=np.ones(3), peaks=[{"mz": 1.0, "intensity": 1.0}])
    def run_experiment_1d_proton(self, **k): return self._spec("H")
    def run_experiment_13c(self, **k): return self._spec("C")
mod.MagritekSpinsolveDriver = FakeNMR
p.category_var.set("Benchtop NMR"); p._on_category()
check("NMR fields", "Peaks" in p._boxes and "Endpoint_mL" not in p._boxes)
p.connect_device(); p.values["NMR_Experiment"].set("13C Carbon"); p.read_once()
check("NMR read fills fields", p.values["Technique"].get() == "NMR" and p.values["Peaks"].get() == "1")
p.sample_id_var.set("N1"); p.commit()
r2 = hub.rows[-1]
for k in ("Technique", "Instrument", "Ionization", "Polarity", "MS_Level", "Peaks"):
    check(f"NMR row has {k}", k in r2)
check("NMR_Experiment not a column", "NMR_Experiment" not in r2)

# failed connect (missing SDK / no port) is reported, not raised
class Bad(FakeDriver):
    def __init__(self, *a, **k):
        super().__init__(ok=False, msg="Magritek Spinsolve API not installed")
mod.MagritekSpinsolveDriver = Bad
p.disconnect_device(); p.connect_device()
check("failed connect reported", p.driver is None and "not installed" in p.status_var.get())
p.category_var.set("File import only"); p._on_category(); p.connect_device()
check("file category connect reported", p.driver is None and "File import" in p.status_var.get())

# file import: CSV chromatogram
d = tempfile.mkdtemp(); f = os.path.join(d, "run1.csv")
t = np.linspace(0, 10, 400)
y = np.exp(-((t - 3) ** 2) / 0.01) * 100 + np.exp(-((t - 7) ** 2) / 0.02) * 50
open(f, "w").write("Time_min,Intensity\n" + "\n".join(f"{a},{b}" for a, b in zip(t, y)))
p.file_path = f; p.load_file()
check("chromatogram loaded", p._current is not None and "Loaded run1.csv" in p.status_var.get())
check("peaks found and shown", p.values["Peaks"].get() == "2" and p.sample_id_var.get() == "run1")
p.commit()
r3 = hub.rows[-1]
for k in ("Technique", "Detector", "Peaks", "File", "Largest_Peak_Time_min", "Largest_Peak_Area"):
    check(f"chromatogram row has {k}", k in r3)
check("file name in row", r3["File"] == "run1.csv" and r3["Peaks"] == "2")
check("object used once", p._current is None)

# unreadable file
bad = os.path.join(d, "x.fcs"); open(bad, "w").write("nothing")
p.file_path = bad; p.load_file()
check("unreadable file reported", "could not be read" in p.status_var.get())

p.full_btn.invoke()
check("Open Full Suite calls the suite", opened == [1])
r.destroy()
check.finish()
