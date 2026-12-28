import sys, os, json, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hwpanel_helper import make_panel, FakeDriver, Check
import tkinter as tk
from tkinter import messagebox
messagebox.showerror = lambda *a, **k: None
messagebox.showwarning = lambda *a, **k: None
messagebox.askyesno = lambda *a, **k: True
check = Check()
r = tk.Tk()
p, mod, hub, opened = make_panel("spectroscopy_unified_suite", "spectroscopy", r)

check("categories", p.categories() == ["FTIR", "Raman", "UV-Vis / UV-Vis-NIR", "NIR"])
check("models", p.models("FTIR") == ["Thermo Nicolet", "PerkinElmer", "Bruker", "Agilent Handheld"] and len(p.models("Raman")) == 4)
check("every driver class exists in suite", all(hasattr(mod, m[1]) for ms in __import__("ui.left_panel_spectroscopy", fromlist=["x"]).DEVICES.values() for m in ms))
check("PerkinElmer serial", p.connection("FTIR", "PerkinElmer")["kind"] == "serial")
check("Thermo network", p.connection("FTIR", "Thermo Nicolet")["kind"] == "network")
check("Metrohm ble", p.connection("Raman", "Metrohm Mira")["kind"] == "ble")
check("TI none", p.connection("NIR", "TI DLP")["kind"] == "none")
check("technique choices from suite", set(p.common_fields()[0].choices) == {t.value for t in mod.InstrumentType})

# fields change with device
p.category_var.set("FTIR"); p._on_category()
check("FTIR has Resolution, no Laser", "Resolution_cm1" in p._boxes and "Laser_Power_mW" not in p._boxes)
p.category_var.set("Raman"); p._on_category(); p.model_var.set("B&W Tek"); p._on_model()
check("B&W has Laser + Integration", "Laser_Power_mW" in p._boxes and "Integration_ms" in p._boxes and "Resolution_cm1" not in p._boxes)
p.model_var.set("Horiba"); p._on_model()
check("Horiba has no acquisition fields", "Integration_ms" not in p._boxes and "Peaks" in p._boxes)

# no-acquisition driver is refused with a message, nothing raised
p.connect_device()
check("Horiba refused, not raised", p.driver is None and "not implemented" in p.status_var.get())
p.category_var.set("FTIR"); p._on_category(); p.model_var.set("PerkinElmer"); p._on_model()
p.connect_device()
check("PerkinElmer removed driver is refused", p.driver is None and "removed" in p.status_var.get().lower())

# fake real driver: connect + read
def fake_spec():
    import numpy as np
    from datetime import datetime
    x = np.linspace(400, 4000, 1800)
    y = 0.8 * np.exp(-((x - 1084) ** 2) / 2000) + 0.6 * np.exp(-((x - 798) ** 2) / 1500) + 0.5 * np.exp(-((x - 779) ** 2) / 1000)
    return mod.Spectrum(timestamp=datetime.now(), sample_id="PE_TEST", instrument="PerkinElmer", technique=mod.InstrumentType.FTIR,
                        manufacturer="PerkinElmer", model="X", x_data=x, y_data=y, x_label="Wavenumber (cm⁻¹)", y_label="%T",
                        resolution_cm1=4.0)
class FakeSpecDriver(FakeDriver):
    def acquire_spectrum(self): return fake_spec()
mod.PerkinElmerFTIRDriver = lambda port=None: FakeSpecDriver()
p.connect_device()
check("connected", p.driver is not None and str(p.read_btn.cget("state")) == "normal")
check("no stream for this driver", str(p.stream_btn.cget("state")) == "disabled")
p.read_once()
check("technique/instrument filled", p.values["Technique"].get() == "ftir" and p.values["Instrument"].get() == "PerkinElmer")
check("peaks found + resolution", int(p.values["Peaks"].get()) >= 2 and p.values["Resolution_cm1"].get() == "4")
check("live text", "points" in p.live_var.get())
check("sample id taken from spectrum", p.sample_id_var.get() == "PE_TEST")
p.sample_id_var.set("S1")
check("row added", p.commit() is True and len(hub.rows) == 1)
row = hub.rows[0]
for k in ("Sample_ID", "Technique", "Instrument", "Manufacturer", "Model", "Date", "Wavenumber (cm⁻¹)", "%T", "Peaks", "Peak_Positions", "Resolution_cm1"):
    check(f"row has {k}", k in row)
check("Sample_ID typed wins", row["Sample_ID"] == "S1")
check("x data is JSON list", len(json.loads(row["Wavenumber (cm⁻¹)"])) == 1800)
check("all text", all(isinstance(v, str) for v in row.values()))
check("spectrum used once", p._spec is None)
p.disconnect_device()
check("disconnect", p.driver is None)

# failed connect (missing library) reported
mod.PerkinElmerFTIRDriver = lambda port=None: FakeDriver(ok=False, msg="pyserial not installed")
p.connect_device()
check("failed connect reported", p.driver is None and "pyserial" in p.status_var.get())

# file import
d = tempfile.mkdtemp(); f = os.path.join(d, "raman_a.csv")
open(f, "w").write("\n".join(f"{100 + i*2.0},{0.1 + (1 if abs(i-400) < 5 else 0)}" for i in range(900)))
p.file_path = f; p.load_file()
print("status:", p.status_var.get())
check("csv loaded", p._spec is not None and "Loaded raman_a.csv" in p.status_var.get() and p.values["Technique"].get() == "raman")
p.sample_id_var.set("S2"); p.commit()
check("import row has Source + data", hub.rows[1].get("Source") == "raman_a.csv" and "Intensity" in hub.rows[1] or "raman_a_col1" in hub.rows[1])
g = os.path.join(d, "x.spa"); open(g, "wb").write(b"x"); p.file_path = g; p.load_file()
check("unreadable spa gives a message, no data", "Import failed" in p.status_var.get() or "No spectrum" in p.status_var.get())

p.full_btn.invoke()
check("Open Full Suite calls the suite", opened == [1])
r.destroy()
check.finish()
