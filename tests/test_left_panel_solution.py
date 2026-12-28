import sys, os, re, inspect
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hwpanel_helper import make_panel, FakeDriver, Check
import tkinter as tk
from tkinter import messagebox
messagebox.showerror = lambda *a, **k: None
messagebox.showwarning = lambda *a, **k: None
messagebox.askyesno = lambda *a, **k: True
check = Check()
r = tk.Tk()
p, mod, hub, opened = make_panel("solution_chemistry_unified_suite", "solution", r)
from ui.left_panel_solution import DRIVER_KEYS, BRANDS

check("8 brands", p.categories() == ["Mettler Toledo", "Thermo Orion", "Hanna", "Horiba", "YSI", "Hach", "WTW", "Generic"])
check("every listed model has a driver in the suite", all(m in mod.InstrumentFactory.DRIVERS for ms in BRANDS.values() for m in ms)
      and sum(len(p.models(c)) for c in p.categories()) == sum(len(v) for v in BRANDS.values()))
check("Mettler models", p.models("Mettler Toledo") == ["SevenExcellence", "Seven2Go Pro", "FiveEasy Plus"])
check("serial meters use a COM port", p.connection("Hanna", "HI5221") == {"kind": "serial", "label": "COM port"})
check("generic meter is usb", p.connection("Generic", "HM Digital COM-100")["kind"] == "usb")

# the DRIVER_KEYS table agrees with each driver's parse() source
ok = True
for cls_name, keys in DRIVER_KEYS.items():
    if cls_name in ("HannaPH21xDriver", "HannaHI21Driver", "HannaHI22Driver"):
        continue   # parse() returns one number; read() is checked in test_hw4_gamry_hanna.py
    if "REMOVED_MESSAGE" in inspect.getsource(getattr(mod, cls_name).connect):
        continue
    src = inspect.getsource(getattr(mod, cls_name).parse)
    for k in keys:
        if k in ("Na", "K", "Ca", "Mg", "Cl", "NO3", "NH4"):
            ok &= (f"'{k}'" in src)
        else:
            ok &= (f"'{k}'" in src)
    for k in re.findall(r"result\['(\w+)'\]", src):
        if k not in ("TDS_ppm", "Salinity_ppt"):
            ok &= (k in keys)
check("driver key table matches the drivers' parse()", ok)
check("all driver classes covered", set(DRIVER_KEYS) == {c.__name__ for c in mod.InstrumentFactory.DRIVERS.values()})

# fields change with the device
p.category_var.set("Mettler Toledo"); p._on_category()
check("SevenExcellence has ions", "Na_meqL" in p._boxes and "ph" in p._boxes and "ORP_mV".lower() in ("orp_mv",) and "orp_mv" in p._boxes)
p.model_var.set("Seven2Go Pro"); p._on_model()
check("Seven2Go fields = ph, ec_ds_m, temp_c", list(p._boxes) == ["ph", "ec_ds_m", "temp_c"])
p.category_var.set("Generic"); p._on_category()
check("generic HID fields = EC, temp", list(p._boxes) == ["ec_ds_m", "temp_c"])
check("generic: port box says HID", "HID" in p.param_label.cget("text"))

# connect + read (fake factory)
p.category_var.set("Mettler Toledo"); p._on_category()
mod.InstrumentFactory.create_driver = classmethod(lambda cls, model, port: FakeDriver(
    {"pH": 7.45, "EC_dS_m": 1.234, "Temp_C": 22.5, "ORP_mV": 180.0, "DO_mgL": 6.8, "Na_meqL": 10.0, "Ca_meqL": 3.0,
     "Mg_meqL": 2.0, "Cl_meqL": 8.0, "TDS_ppm": 800.0}))
FakeDriver.read_with_retry = FakeDriver.read
p.connect_device()
check("empty port refused with a message", p.driver is None and "COM port" in p.status_var.get())
p.param_var.set("COM3"); p.connect_device()
check("connected", p.driver is not None and str(p.read_btn.cget("state")) == "normal")
check("no streaming offered", str(p.stream_btn.cget("state")) == "disabled")
p.read_once()
check("reading fills fields", p.values["ph"].get() == "7.45" and p.values["ec_ds_m"].get() == "1.234"
      and p.values["temp_c"].get() == "22.5" and p.values["Na_meqL"].get() == "10")
check("live text", "pH 7.45" in p.live_var.get())

# row
p.sample_id_var.set("W1"); p.notes_var.set("creek")
check("row added", p.commit() is True and len(hub.rows) == 1)
row = hub.rows[0]
for k in ("Sample_ID", "Notes", "timestamp", "instrument", "calibration", "plugin", "temp_c", "ec_ds_m", "ph", "orp_mv",
          "do_mgl", "Na_meqL", "Ca_meqL", "Mg_meqL", "Cl_meqL", "sar", "hardness", "ionic_strength", "usda_class", "wilcox_class"):
    check(f"row has {k}", k in row)
check("row values", row["ph"] == 7.45 and row["instrument"] == "Mettler Toledo SevenExcellence"
      and row["calibration"] == mod.BUILTIN_FALLBACK["name"])
# the same measurement through the suite's own code gives the same columns
m = mod.SolutionMeasurement(timestamp=__import__("datetime").datetime.now(), sample_id="W1", pH=7.45, EC_dS_m=1.234,
                            Temp_C=22.5, ORP_mV=180.0, DO_mgL=6.8, Na_meqL=10.0, Ca_meqL=3.0, Mg_meqL=2.0, Cl_meqL=8.0)
m.instrument = "Mettler Toledo SevenExcellence"; m.calibration_source = mod.BUILTIN_FALLBACK["name"]
m.calculate_all(mod.DebyeHuckel(22.5))
suite_cols = set(m.to_dict()) | {"plugin", "calibration"}
check("same columns as the suite's Send to table", (set(row) - {"Sample_ID", "Notes"}) == suite_cols - {"sample_id"})

# failed connect is reported
mod.InstrumentFactory.create_driver = classmethod(lambda cls, model, port: FakeDriver(ok=False, msg="pyserial not installed"))
p.disconnect_device(); p.connect_device()
check("failed connect reported", p.driver is None and "pyserial" in p.status_var.get())
mod.InstrumentFactory.create_driver = classmethod(lambda cls, model, port: None)
p.connect_device()
check("no driver reported", p.driver is None and "No driver" in p.status_var.get())

check("no file import (suite files are calibration tables)", p.import_formats() == [] and p.file_box is None)
p.full_btn.invoke()
check("Open Full Suite calls the suite", opened == [1])
r.destroy()
check.finish()
