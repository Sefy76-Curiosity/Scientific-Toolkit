import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hwpanel_helper import make_panel, FakeDriver, Check
import tkinter as tk
from tkinter import messagebox
messagebox.showerror = lambda *a, **k: None
messagebox.showwarning = lambda *a, **k: None
messagebox.askyesno = lambda *a, **k: True
check = Check()
r = tk.Tk()
p, mod, hub, opened = make_panel("molecular_biology_unified_suite", "molecular", r)


class Drv(FakeDriver):
    """connect() like the suite's drivers plus the query methods the panel calls."""
    model = "Fake 1"
    connected = True
    num_pumps = 2
    channels = 2
    camera_model = "FakeCam"
    def get_position(self, *a): return self._pos
    def get_speed(self): return 123.0
    def get_status(self): return dict(self.data)
    def get_pump_status(self, i): return {"speed": 50.0, "running": i == 1}
    def get_filter(self): return 4
    def get_intensity(self, c): return 10.0 * c
    def get_temperature(self): return 31.5
    def get_hours(self): return 77.0
    def get_xy_position(self, *a): return (100.0, 200.0)
    def get_z_position(self, *a): return 30.0
    def get_exposure(self): return 150.0
    _pos = {"X": 10.0, "Y": 20.0, "Z": 5.0}


def use(driver_cls_name, drv):
    setattr(mod, driver_cls_name, lambda *a, **k: drv)


def pick(cat, model=None):
    p.category_var.set(cat); p._on_category()
    if model:
        p.model_var.set(model); p._on_model()


check("8 categories from the suite", p.categories() == ["Liquid Handling", "Peristaltic Pumps", "Centrifuges", "Robotic Arms",
      "Microscope Stages", "Filter Wheels & Shutters", "Light Sources", "Micro-Manager Imaging"])
check("liquid handling models", len(p.models("Liquid Handling")) == 6 and "Tecan Freedom EVO" in p.models("Liquid Handling"))
check("opentrons uses an address", p.connection("Liquid Handling", "Opentrons OT-2")["kind"] == "network")
check("hamilton is serial", p.connection("Liquid Handling", "Hamilton Microlab STAR")["kind"] == "serial")
check("brooks uses an address", p.connection("Robotic Arms", "Brooks PreciseFlex PF400")["kind"] == "network")
check("micro-manager takes a config file", p.connection("Micro-Manager Imaging", p.models("Micro-Manager Imaging")[0])["kind"] == "file")
check("no file import in this suite", p.import_formats() == [] and p.file_box is None)
check("every model maps to a driver type", all(mod and __import__("ui.left_panel_molecular", fromlist=["x"]).device_type(m)
      for c in p.categories() for m in p.models(c)))

# fields follow the device
check("liquid fields", {"Volume_uL", "Source", "Destination"} <= set(p._boxes) and "X_um" not in p._boxes)
pick("Peristaltic Pumps")
check("pump fields", set(p._boxes) == {"FlowRate_mL_min", "Duration_sec"})
pick("Microscope Stages")
check("stage fields", set(p._boxes) == {"X_um", "Y_um", "Z_um"})
pick("Micro-Manager Imaging")
check("mmcore fields", set(p._boxes) == {"Channel", "Exposure_ms", "X_um", "Y_um", "Z_um"})
pick("Robotic Arms")
check("arm has no measurement fields", p._boxes == {})

# stage read (ASI)
pick("Microscope Stages", "ASI MS-2000")
use("ASIStageDriver", Drv())
p.connect_device()
check("connected", p.driver is not None and str(p.read_btn.cget("state")) == "normal")
check("no stream button for a command-only driver", str(p.stream_btn.cget("state")) == "disabled")
p.read_once()
check("position fills X/Y/Z", p.values["X_um"].get() == "10" and p.values["Y_um"].get() == "20" and p.values["Z_um"].get() == "5")
check("live text", "X=10" in p.live_var.get())
# stage read (Prior, tuple) and Marzhauser (dict)
pick("Microscope Stages", "Prior ProScan III"); use("PriorStageDriver", Drv()); Drv._pos = (1.0, 2.0, 3.0)
p.connect_device(); p.read_once()
check("Prior tuple position", p.values["Y_um"].get() == "2")
Drv._pos = {"X": 10.0, "Y": 20.0, "Z": 5.0}

# centrifuge
pick("Centrifuges", "Agilent VSpin")
use("AgilentVSpinDriver", Drv({"running": True, "current_rpm": 2500, "time_remaining": 40, "lid_closed": True}))
p.connect_device(); p.read_once()
check("vspin rpm", p.values["Speed_rpm"].get() == "2500" and "running" in p.live_var.get())

# micro-manager
pick("Micro-Manager Imaging")
use("PyMMCoreDriver", Drv())
p.connect_device(); p.read_once()
check("mmcore exposure and position", p.values["Exposure_ms"].get() == "150" and p.values["X_um"].get() == "100"
      and p.values["Z_um"].get() == "30")

# live-text-only devices
pick("Peristaltic Pumps", "Masterflex L/S Series"); use("MasterflexDriver", Drv())
p.connect_device(); p.read_once()
check("masterflex rpm shown", "123.0 RPM" in p.live_var.get())
pick("Peristaltic Pumps", "Agrowtek GX Series Pump Array"); use("AgrowtekDriver", Drv())
p.connect_device(); p.read_once()
check("agrowtek pumps shown", "P1 ON 50%" in p.live_var.get() and "P2 off" in p.live_var.get())
pick("Light Sources"); use("CoolLEDDriver", Drv())
p.connect_device(); p.read_once()
check("coolled shown", "CH2 20" in p.live_var.get() and "31.5" in p.live_var.get())
pick("Filter Wheels & Shutters", "Prior Filter Wheel"); use("PriorFilterWheelDriver", Drv())
p.connect_device(); p.read_once()
check("prior filter shown", "filter 4" in p.live_var.get())
pick("Robotic Arms"); use("BrooksPreciseFlexDriver", Drv()); Drv._pos = [1.0, 2.0, 3.0, 0]
p.connect_device(); p.read_once()
check("brooks position shown", "1.0, 2.0, 3.0" in p.live_var.get())
pick("Liquid Handling", "Opentrons OT-2")
seen = {}
def mk(*a, **k): seen.update(k); return Drv()
mod.OpentronsDriver = mk
p.param_var.set("simulate"); p.connect_device()
check("'simulate' runs the driver in simulation", seen.get("simulate") is True and seen.get("host") is None)
p.read_once()
check("liquid handler state shown", "ready" in p.live_var.get())
p.disconnect_device()
p.param_var.set("10.0.0.5"); p.connect_device()
check("an address runs the real driver", seen.get("simulate") is False and seen.get("host") == "10.0.0.5")
p.disconnect_device()

# the row: same columns as the suite's own to_dict
Drv._pos = {"X": 10.0, "Y": 20.0, "Z": 5.0}
pick("Microscope Stages", "ASI MS-2000"); use("ASIStageDriver", Drv())
p.clear_values(); p.connect_device(); p.read_once()
p.sample_id_var.set("S1"); p.values["Protocol"].set("Scan A"); p.values["Step"].set("move_absolute")
check("row added", p.commit() is True and len(hub.rows) == 1)
row = hub.rows[0]
ref = mod.LabAutomationMeasurement(timestamp=__import__("datetime").datetime.now(), protocol_name="Scan A", step_name="move_absolute",
                                   device="asi", device_model="Fake 1", x_um=10, y_um=20, z_um=5).to_dict()
check("same columns as the suite's to_dict", set(ref) <= set(row) and set(row) - set(ref) == {"Sample_ID", "Notes"})
check("values match", row["X_um"] == "10.0" and row["Device"] == "asi Fake 1" and row["Protocol"] == "Scan A")
check("all values are text", all(isinstance(v, str) for v in row.values()))
p.sample_id_var.set("S2"); p.values["Error"].set("jam"); p.commit()
check("an error marks the step failed", hub.rows[1]["Success"] == "✗" and hub.rows[1]["Error"] == "jam")
p.disconnect_device()
pick("Liquid Handling", "Opentrons OT-2")
p.sample_id_var.set("S3"); p.values["Volume_uL"].set("50"); p.values["Source"].set("A1"); p.commit()
check("liquid row without a connection uses the chosen model", hub.rows[2]["Volume_uL"] == "50.0" and "Opentrons OT-2" in hub.rows[2]["Device"])

# failed connect (missing library) is reported, not raised
mod.OpentronsDriver = lambda *a, **k: Drv(ok=False, msg="Opentrons SDK not installed")
p.param_var.set(""); p.connect_device()
check("failed connect reported", p.driver is None and "SDK not installed" in p.status_var.get())
pick("Peristaltic Pumps", "Masterflex L/S Series"); use("MasterflexDriver", Drv(ok=False, msg="pyserial not installed"))
p.connect_device()
check("missing pyserial reported", p.driver is None and "pyserial" in p.status_var.get())

p.full_btn.invoke()
check("Open Full Suite calls the suite", opened == [1])
r.destroy()
check.finish()
