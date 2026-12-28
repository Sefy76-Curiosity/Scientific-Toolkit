import sys, os, queue, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hwpanel_helper import make_panel, FakeDriver, Check
import tkinter as tk
from datetime import datetime
from tkinter import messagebox
messagebox.showerror = lambda *a, **k: None
messagebox.showwarning = lambda *a, **k: None
messagebox.askyesno = lambda *a, **k: True
check = Check()
r = tk.Tk()
p, mod, hub, opened = make_panel("clinical_molecular_diagnostics_suite", "clinical", r)

check("5 categories", p.categories() == ["Blood Gas", "Clinical Chemistry", "Pulse Oximetry", "Urinalysis", "Spectrometers"])
check("chem models", p.models("Clinical Chemistry") == ["HemoCue", "HemoCue HbA1c 501", "Contour Next", "FreeStyle Libre"])
check("HemoCue serial", p.connection("Clinical Chemistry", "HemoCue")["kind"] == "serial")
check("Contour needs no port", p.connection("Clinical Chemistry", "Contour Next")["kind"] == "none")
check("blood gas fields", "ph" in p._boxes and "pco2_mmHg" in p._boxes and "SpO2" not in p._boxes)

def pick(cat, model=None):
    p.category_var.set(cat); p._on_category()
    if model:
        p.model_var.set(model); p._on_model()

# blood gas
bg = mod.BloodGasResult(timestamp=datetime.now(), sample_id="x", instrument="Radiometer Blood Gas Analyzer", ph=7.4, pco2_mmHg=40.0, po2_mmHg=95.0)
class F(FakeDriver):
    def read_result(self): return bg
mod.RadiometerBloodGasDriver = lambda port=None: F()
pick("Blood Gas"); p.connect_device(); p.read_once()
check("blood gas filled", p.values["ph"].get() == "7.4" and p.values["pco2_mmHg"].get() == "40")
p.sample_id_var.set("BG1"); check("bg row added", p.commit() and len(hub.rows) == 1)
check("bg columns", all(k in hub.rows[0] for k in ("Timestamp", "Sample_ID", "Instrument", "ph", "pco2_mmHg")) and hub.rows[0]["ph"] == "7.40")

# HemoCue
res = mod.ClinicalChemistryResult(timestamp=datetime.now(), sample_id="h", instrument="HemoCue", test_name="Hemoglobin", result_value=13.5, unit="g/dL", reference_range_low=12.0, reference_range_high=16.0)
class H(FakeDriver):
    def read_hb(self): return res
mod.HemoCueDriver = lambda port=None: H()
pick("Clinical Chemistry", "HemoCue"); p.connect_device(); p.read_once()
check("hemocue fields", p.values["Test"].get() == "Hemoglobin" and p.values["Result"].get() == "13.5 g/dL" and p.values["Flag"].get() == "NORMAL")
p.sample_id_var.set("H1"); p.commit()
row = hub.rows[-1]
check("chem row columns", [k for k in row if k != "Notes"] == ["Timestamp", "Sample_ID", "Instrument", "Test", "Result", "Flag"] and row["Flag"] == "NORMAL")
# manual result without range: no invented flag
pick("Clinical Chemistry", "HemoCue")
p.values["Test"].set("X"); p.values["Result"].set("5 mg"); p.sample_id_var.set("H2"); p.commit()
check("no range -> no flag", hub.rows[-1]["Flag"] == "")

# pulse oximeter, stream
class FakeOx:
    def __init__(self, port=None):
        self.data_queue = queue.Queue(); self.latest = None
    def connect(self): return True, "ox ok"
    def disconnect(self): pass
    def start_streaming(self): self.data_queue.put(mod.PulseOximetryReading(datetime.now(), 97, 72, 0.5, "Contec CMS50E"))
    def stop_streaming(self): pass
    def get_latest(self): return self.latest
mod.ContecOximeter = FakeOx
pick("Pulse Oximetry", "Contec CMS50E"); p.connect_device()
check("oximeter can stream", str(p.stream_btn.cget("state")) == "normal")
p.read_once()
check("oximeter read", p.values["SpO2"].get() == "97" and p.values["HR"].get() == "72")
p.sample_id_var.set("O1"); p.commit()
check("pulse row", {"Timestamp", "SpO2", "HR", "Instrument", "Sample_ID"} <= set(hub.rows[-1]) and hub.rows[-1]["SpO2"] == "97")

# urinalysis
strip = mod.UrinalysisStrip(datetime.now(), "u", "Clinitek Status", {"Glucose": "NEG", "pH": "6.0", "Weird": "1"})
class U(mod.ClinitekAnalyzer):
    def connect(self): self.connected = True; return True, "ok"
    def disconnect(self): pass
    def read_strip(self): return strip
mod.ClinitekAnalyzer = U
pick("Urinalysis", "Clinitek Status")
check("urine fields from PARAMETER_MAP", "Glucose" in p._boxes and "Specific Gravity" in p._boxes and "Vitamin C" not in p._boxes)
p.connect_device(); p.read_once()
check("urine filled", p.values["Glucose"].get() == "NEG")
p.sample_id_var.set("U1"); p.commit()
check("urine row has params + extra", hub.rows[-1]["pH"] == "6.0" and hub.rows[-1]["Weird"] == "1")

# spectrometer
import numpy as np
spec = mod.SpectrumReading(datetime.now(), "s", "Ocean USB2000+", np.linspace(350, 1000, 100), np.arange(100.0))
class S(FakeDriver):
    def get_spectrum(self, ms): self.ms = ms; return spec
mod.OceanSpectrometer = lambda: S()
pick("Spectrometers", "Ocean USB2000+"); p.connect_device(); p.values["Integration_ms"].set("250"); p.read_once()
check("peak filled", p.values["Peak"].get().endswith("nm") and p.driver.ms == 250)
p.sample_id_var.set("S1"); p.commit()
check("spectrum row", set(hub.rows[-1]) >= {"Timestamp", "Sample_ID", "Instrument", "Peak"} and "Integration_ms" not in hub.rows[-1])

# failed connect
mod.OceanSpectrometer = lambda: FakeDriver(ok=False, msg="pyvisa not installed")
p.disconnect_device(); p.connect_device()
check("failed connect reported", p.driver is None and "pyvisa" in p.status_var.get())

# file import: Bio-Rad CFX csv with 2 curves -> 2 rows
d = tempfile.mkdtemp(); f = os.path.join(d, "cfx.csv")
open(f, "w").write("Cycle,A1,A2\n" + "\n".join(f"{i},{i*1.0},{i*2.0}" for i in range(1, 6)) + "\n# Bio-Rad CFX\n")
open(f, "w").write("Bio-Rad CFX,\n") if False else None
open(f, "w").write("Cycle,A1,A2,Bio-Rad\n" + "\n".join(f"{i},{i*1.0},{i*2.0},0" for i in range(1, 6)))
n = len(hub.rows)
p.file_path = f; p.load_file(); print("status:", p.status_var.get())
check("file parsed", len(p._pending) == 3 and "PCR" in p.status_var.get())
p.commit()
check("all file records added", len(hub.rows) == n + 3 and "Instrument" in hub.rows[-1] and hub.rows[-1]["Instrument"] == "Bio-Rad CFX")
g = os.path.join(d, "x.csv"); open(g, "w").write("a,b\n1,2\n"); p.file_path = g; p.load_file()
check("unknown file reported", "recognised" in p.status_var.get())

p.full_btn.invoke()
check("Open Full Suite calls the suite", opened == [1])
r.destroy()
check.finish()
