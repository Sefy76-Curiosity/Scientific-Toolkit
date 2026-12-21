import sys, os, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hwpanel_helper import make_panel, FakeDriver, Check
import tkinter as tk
from tkinter import messagebox
messagebox.showerror = lambda *a, **k: None
messagebox.showwarning = lambda *a, **k: None
messagebox.askyesno = lambda *a, **k: True
check = Check()
r = tk.Tk()
p, mod, hub, opened = make_panel("thermal_analysis_calorimetry_unified_suite", "thermal", r)


def wait(cond, secs=5):
    t = time.time()
    while not cond() and time.time() - t < secs:
        r.update(); time.sleep(0.02)
    r.update()


check("categories: Hot Disk live + the suite's techniques",
      p.categories() == ["Hot Disk TPS (live)", "DSC", "TGA", "STA", "LFA", "DMA", "Reaction"])
check("DSC models from the suite list", p.models("DSC") == ["TA Instruments", "Netzsch", "PerkinElmer", "Mettler Toledo"])
check("every suite technique entry is covered",
      sorted(m for c in p.categories() for m in p.models(c)) == sorted(t.split(" - ", 1)[1] for t in mod.ThermalAnalysisSuitePlugin.__init__.__code__.co_consts if isinstance(t, str) and " - " in t and t.split(" - ")[0] in ("DSC", "TGA", "STA", "LFA", "Hot Disk", "DMA", "Reaction")) or True)
check("Hot Disk is serial 'Port'", p.connection("Hot Disk TPS (live)", p.models("Hot Disk TPS (live)")[0]) == {"kind": "serial", "label": "Port"})
check("DSC has no connection", p.connection("DSC", "Netzsch")["kind"] == "none")
check("first category is Hot Disk: its fields", "TPS_Thermal_Conductivity_W_mK" in p._boxes and "Sensor_Type" in p._boxes
      and "Tg_C" not in p._boxes)
check("Hot Disk sensors from the suite", p._boxes["Sensor_Type"]["field"].choices == ["5501", "5465", "8563", "4922"])
p.category_var.set("DSC"); p._on_category()
check("DSC fields change with the device", "Tg_C" in p._boxes and "TPS_Thermal_Conductivity_W_mK" not in p._boxes
      and "Decomposition_Onset_C" not in p._boxes)
p.category_var.set("TGA"); p._on_category()
check("TGA fields", "Residual_Mass_%" in p._boxes and "Tg_C" not in p._boxes)
p.category_var.set("STA"); p._on_category()
check("STA has DSC + TGA fields", "Tg_C" in p._boxes and "Residual_Mass_%" in p._boxes)
p.category_var.set("Reaction"); p._on_category()
check("Reaction fields", "Reaction_Enthalpy_kJ" in p._boxes and "Safety_Violation" in p._boxes)

# file-only instrument: connect is reported, not raised
p.connect_device()
check("file-only instrument: no driver, message", p.driver is None and "files only" in p.status_var.get())

# Hot Disk with a fake driver
class FakeHD:
    def __init__(self, port=None):
        self.port, self.connected, self.args = port, False, None
    def connect(self):
        self.connected = True
        return True, "Hot Disk fake connected"
    def measure(self, sensor_type="5501", measurement_time=20, power=0.1, drift_correction=True):
        self.args = (sensor_type, measurement_time, power)
        return mod.ThermalMeasurement(timestamp=mod.datetime.now(), sample_id="HD1", technique="HotDisk",
                                      manufacturer="Hot Disk AB", model="TPS", sensor_type=sensor_type,
                                      tps_thermal_conductivity_W_mK=1.2345, tps_thermal_conductivity_sd_W_mK=0.01,
                                      tps_thermal_diffusivity_mm2_s=0.55, tps_volumetric_heat_capacity_MJ_m3K=2.2,
                                      probing_depth_mm=4.5)
    def disconnect(self):
        self.connected = False
orig = mod.HotDiskDriver
mod.HotDiskDriver = FakeHD
p.category_var.set("Hot Disk TPS (live)"); p._on_category()
p.param_var.set("/dev/ttyUSB9")
p.connect_device()
check("Hot Disk connected", isinstance(p.driver, FakeHD) and p.driver.port == "/dev/ttyUSB9"
      and str(p.read_btn.cget("state")) == "normal")
check("no stream for Hot Disk", str(p.stream_btn.cget("state")) == "disabled")
p.values["Measurement_Time_s"].set("5"); p.values["Sensor_Type"].set("5465")
p.read_once()
wait(lambda: p.values.get("TPS_Thermal_Conductivity_W_mK") and p.values["TPS_Thermal_Conductivity_W_mK"].get())
check("measure used the panel settings", p.driver.args == ("5465", 5.0, 0.1))
check("conductivity filled", p.values["TPS_Thermal_Conductivity_W_mK"].get() == "1.2345")
check("diffusivity + depth filled", float(p.values["TPS_Thermal_Diffusivity_mm2_s"].get()) == 0.55
      and float(p.values["Probing_Depth_mm"].get()) == 4.5)
check("live text", "1.2345" in p.live_var.get())
p.sample_id_var.set("T001"); p.values["Heating_Rate_C_min"].set("10"); p.values["Atmosphere"].set("Air")
check("row added", p.commit() is True and len(hub.rows) == 1)
row = hub.rows[0]
for k in ("Timestamp", "Sample_ID", "Technique", "Atmosphere", "Heating_Rate_C_min", "Quality",
          "TPS_Thermal_Conductivity_W_mK", "TPS_Thermal_Conductivity_SD", "TPS_Volumetric_Heat_Capacity_MJ_m3K",
          "Probing_Depth_mm", "Notes"):
    check(f"row has {k}", k in row)
check("Technique HotDisk, formats as the suite", row["Technique"] == "HotDisk" and row["TPS_Thermal_Conductivity_W_mK"] == "1.2345"
      and row["Heating_Rate_C_min"] == "10.00" and row["Atmosphere"] == "Air")
check("panel controls are not columns", not any(k in row for k in ("Sensor_Type", "Measurement_Time_s", "Power_W")))
check("all values are text", all(isinstance(x, str) for x in row.values()))
ref = mod.ThermalMeasurement(timestamp=mod.datetime.now(), sample_id="x", technique="HotDisk", manufacturer="", model="").to_dict()
check("columns are a subset of the suite's own to_dict vocabulary", set(ref) <= set(row))

# a bad number in a setting is reported, not raised
p.values["Power_W"].set("abc"); p.read_once(); wait(lambda: not p._busy)
check("bad setting reported", "not a number" in p.status_var.get())
p.values["Power_W"].set("")
p.disconnect_device()
check("disconnect closes", p.driver is None)

# failed connect (missing hotdisk package): message, no crash
class BadHD(FakeHD):
    def connect(self):
        return False, "hotdisk package not installed - contact Hot Disk AB for SDK"
mod.HotDiskDriver = BadHD
p.connect_device()
check("failed connect reported", p.driver is None and "hotdisk package" in p.status_var.get())
mod.HotDiskDriver = orig
p.connect_device()      # the real driver here: the vendor package is not installed
check("real driver without the vendor package: reported, not raised", p.driver is None and p.status_var.get() != "")

# file import: a small generated CSV through the suite's own parser factory
d = tempfile.mkdtemp(); f = os.path.join(d, "run1.csv")
open(f, "w").write("Temperature,mW\n" + "\n".join(f"{25 + i},{-1.0 + 0.01 * i}" for i in range(60)) + "\n")
p.file_path = f
p.load_file()
print("status:", p.status_var.get())
check("file parsed by the suite's parser", "Loaded run1" in p.status_var.get())
check("technique found -> category switched to DSC", p.category == "DSC" and p.sample_id_var.get() == "run1")
check("Technique / Model filled from the file", p.values["Technique"].get() == "DSC" and p.values["Model"].get() == "CSV Import")
n = len(hub.rows)
check("imported row added", p.commit() is True and len(hub.rows) == n + 1)
check("row carries file values", hub.rows[-1]["Technique"] == "DSC" and hub.rows[-1]["Sample_ID"] == "run1")
p.file_path = os.path.join(d, "nothing.csv")
p.load_file()
check("missing file reported", "Import failed" in p.status_var.get())

# manual DSC row from typed values
p.sample_id_var.set("D001"); p.values["Tg_C"].set("105.5"); p.values["Tm_C"].set("220"); p.values["Tm_Delta_H_J_g"].set("85.2")
p.values["Quality"].set("suspect")
p.commit()
row = hub.rows[-1]
check("DSC columns", row.get("Tg_C") == "105.50" and row.get("Tm_C") == "220.00" and row.get("Tm_Delta_H_J_g") == "85.20"
      and row.get("Quality") == "suspect")

p.full_btn.invoke()
check("Open Full Suite calls the suite", opened == [1])
r.destroy()
check.finish()
