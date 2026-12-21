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
p, mod, hub, opened = make_panel("zooarchaeology_unified_suite", "zooarchaeology", r)

check("4 device categories from the suite", p.categories() == ["Digital Calipers", "Precision Balances", "RTK GNSS", "Digital Microscopes (UVC)"])
check("models listed", len(p.models("Digital Calipers")) == 7 and len(p.models("Precision Balances")) >= 6)
check("Mitutoyo HID needs no port", p.connection("Digital Calipers", p.models("Digital Calipers")[0])["kind"] == "none")
check("Sylvac is Bluetooth", p.connection("Digital Calipers", p.models("Digital Calipers")[1])["kind"] == "ble")
check("Mahr is serial", p.connection("Digital Calipers", p.models("Digital Calipers")[2])["kind"] == "serial")
check("microscope uses a camera id", p.connection("Digital Microscopes (UVC)", p.models("Digital Microscopes (UVC)")[0])["kind"] == "camera")
check("caliper fields = von den Driesch codes", "GL" in p._boxes and "Bp" in p._boxes and "Weight_g" not in p._boxes)

# live caliper reading into GL, and into Bp when chosen
mod.DeviceFactory.create_driver = classmethod(lambda cls, c, m, params=None: FakeDriver({"value_mm": 78.42}))
p.connect_device()
check("connected", p.driver is not None and str(p.read_btn.cget("state")) == "normal")
p.read_once()
check("reading goes into GL", p.values["GL"].get() == "78.42" and "78.42 mm" in p.live_var.get())
p.values["Measurement"].set("Bp"); p.read_once()
check("reading goes into the chosen code Bp", p.values["Bp"].get() == "78.42")
p.disconnect_device()
check("disconnect closes the driver", p.driver is None)

# balance
p.category_var.set("Precision Balances"); p._on_category()
check("balance fields = weight only", list(p._boxes) == ["Weight_g"])
mod.DeviceFactory.create_driver = classmethod(lambda cls, c, m, params=None: FakeDriver({"value_g": 12.345, "stable": True}))
p.connect_device(); p.read_once()
check("weight filled", p.values["Weight_g"].get().startswith("12.3"))
# gnss
p.category_var.set("RTK GNSS"); p._on_category()
mod.DeviceFactory.create_driver = classmethod(lambda cls, c, m, params=None: FakeDriver({"latitude": 32.1, "longitude": 34.8, "altitude": 20.0, "quality": 4, "hdop": 0.9}))
p.connect_device(); p.read_once()
check("position filled", p.values["Latitude"].get() == "32.1" and p.values["GPS_Quality"].get() == "4")

# identification + row, same columns as the full suite's Send to table
p.sample_id_var.set("B001"); p.values["Taxon"].set("Ovis aries (Sheep)"); p.values["Element"].set("Humerus")
p.values["Burning"].set("calcined"); p.values["Cut_Marks"].set("Yes")
p.values["GL"].set("78.42")
check("row added", p.commit() is True and len(hub.rows) == 1)
row = hub.rows[0]
for k in ("Sample_ID", "Taxon", "Element", "Latitude", "Meas_GL", "Biometric_Data", "Taphonomy_Data", "NISP_Count", "MNI_Contribution", "Timestamp"):
    check(f"row has {k}", k in row)
check("Biometric_Data is JSON with GL", json.loads(row["Biometric_Data"]).get("GL") == 78.42)
check("Cut_Marks Yes", row["Cut_Marks"] == "Yes")
check("all values are text", all(isinstance(v, str) for v in row.values()))
check("same measurement column name as the suite", any(k.startswith("GL_Greatest Length") for k in row))

# a driver that cannot connect (missing library / no device) -> message, not a crash
mod.DeviceFactory.create_driver = classmethod(lambda cls, c, m, params=None: FakeDriver(ok=False, msg="pyserial missing"))
p.disconnect_device(); p.connect_device()
check("failed connect leaves it disconnected with the message", p.driver is None and "pyserial" in p.status_var.get())

# spectrum file import (CSV) -> next row carries the spectrum
d = tempfile.mkdtemp(); f = os.path.join(d, "s.csv")
open(f, "w").write("\n".join(f"{4000 - i*2.0},{0.01 + (i % 7) * 0.003}" for i in range(1700)))
p.file_path = f
p.load_file()
print("status:", p.status_var.get())
check("spectrum loaded", p._spectrum is not None and len(p._spectrum["wavenumbers"]) == 1700 and "Loaded s.csv" in p.status_var.get())
p.sample_id_var.set("B002"); p.commit()
check("row carries the FTIR data", "FTIR_Data" in hub.rows[1])
check("spectrum used once", p._spectrum is None)
p.file_path = os.path.join(d, "x.xyz"); open(p.file_path, "w").write("1")
p.load_file()
check("unsupported extension reported", "not supported" in p.status_var.get())

p.full_btn.invoke()
check("Open Full Suite calls the suite", opened == [1])
r.destroy()
check.finish()
