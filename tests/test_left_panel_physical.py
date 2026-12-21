import sys, os, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hwpanel_helper import make_panel, FakeDriver, Check
import tkinter as tk
from tkinter import messagebox
messagebox.showerror = lambda *a, **k: None
messagebox.showwarning = lambda *a, **k: None
messagebox.askyesno = lambda *a, **k: True
check = Check()
r = tk.Tk()
p, mod, hub, opened = make_panel("physical_properties_unified_suite", "physical", r)

check("3 categories", p.categories() == ["Magnetic Susceptibility", "Digital Calipers", "Granulometer (file import)"])
check("5 MagSus models", len(p.models("Magnetic Susceptibility")) == 5)
check("3 caliper models", len(p.models("Digital Calipers")) == 3)
check("granulometer models from the parser", p.models("Granulometer (file import)") == ["Malvern", "Horiba", "Beckman", "Generic"])
check("MagSus is serial", p.connection("Magnetic Susceptibility", "Bartington MS2/MS3")["kind"] == "serial")
check("caliper needs no port", p.connection("Digital Calipers", "Mitutoyo Digimatic")["kind"] == "none")
check("MagSus fields only", "MagSus_SI_x10-5" in p._boxes and "Thickness_mm" not in p._boxes and "Sand_%" not in p._boxes)

# live MagSus reading
fake = FakeDriver({"k": 123.4, "instrument": "Bartington", "temperature": 25})
fake.read_with_retry = fake.read
mod.BartingtonMS2Driver = lambda port, sched: fake
p.model_var.set("Bartington MS2/MS3"); p._on_model()
p.param_var.set("/dev/ttyUSB0")
p.connect_device()
check("MagSus connected", p.driver is fake)
p.read_once()
check("k filled", p.values["MagSus_SI_x10-5"].get() == "123.4" and p.values["MagSus_Instrument"].get() == "Bartington")
check("temperature filled", p.values["MagSus_Temp_C"].get() == "25")
check("live text", "123.4" in p.live_var.get())
p.disconnect_device()
check("disconnect closes", fake.closed and p.driver is None)

# no port -> message, no crash
p.param_var.set(""); p.connect_device()
check("missing port reported", p.driver is None and "port" in p.status_var.get().lower())

# caliper
p.category_var.set("Digital Calipers"); p._on_category()
check("caliper fields change", "Thickness_mm" in p._boxes and "MagSus_SI_x10-5" not in p._boxes and "Reading_goes_into" in p._boxes)
cal = FakeDriver({"value_mm": 12.34, "instrument": "Mitutoyo Digimatic"})
mod.MitutoyoDigimaticDriver = lambda sched: cal
p.connect_device(); p.read_once()
check("reading -> Thickness_mm by default", p.values["Thickness_mm"].get() == "12.34" and p.values["Caliper"].get() == "Mitutoyo Digimatic")
p.values["Reading_goes_into"].set("Diameter_mm"); p.read_once()
check("reading -> chosen Diameter_mm", p.values["Diameter_mm"].get() == "12.34")
p.disconnect_device()

# failed connect (missing hidapi etc.) is reported
bad = FakeDriver(ok=False, msg="hidapi not installed. Install: pip install hidapi")
mod.MitutoyoDigimaticDriver = lambda sched: bad
p.connect_device()
check("failed connect reported", p.driver is None and "hidapi" in p.status_var.get())

# granulometer
p.category_var.set("Granulometer (file import)"); p._on_category()
check("granulometer fields", list(p._boxes)[:4] == ["Sand_%", "Silt_%", "Clay_%", "Gravel_%"])
p.connect_device()
check("no live driver says so", p.driver is None and "File import" in p.status_var.get())
d = tempfile.mkdtemp(); f = os.path.join(d, "malvern_run.csv")
open(f, "w").write("Sample,Sand %,Silt %,Clay %\nA,40,40,20\n")
p.file_path = f; p.load_file()
check("CSV import fills sand/silt/clay", p.values["Sand_%"].get() == "40" and p.values["Clay_%"].get() == "20")
check("instrument detected from file name", p.values["Granulometer"].get() == "Malvern")
check("status has USDA texture", "USDA" in p.status_var.get())
open(os.path.join(d, "x.csv"), "w").write("a,b\n1,2\n")
p.file_path = os.path.join(d, "x.csv"); p.load_file()
check("file without grain data reported", "No sand" in p.status_var.get())

# row = suite's collect_data columns
p.sample_id_var.set("S1"); p.values["Location"].set("Pit 3"); p.values["Depth_cm"].set("45")
p.values["MagSus_SI_x10-5"].set("123.4"); p.values["Thickness_mm"].set("12.34")
check("row added", p.commit() is True and len(hub.rows) == 1)
row = hub.rows[0]
for k in ("plugin", "timestamp", "sample_id", "instrument", "Timestamp", "Sample_ID", "Location", "Depth_cm", "MagSus_SI_x10-5",
          "MagSus_Interpretation", "MagSus_Mineralogy", "Sand_%", "USDA_Texture", "Folk_Class", "Thickness_mm", "Granulometer"):
    check(f"row has {k}", k in row)
check("values formatted like the suite", row["MagSus_SI_x10-5"] == "123.40" and row["Thickness_mm"] == "12.34" and row["Depth_cm"] == "45.0")
check("plugin name from the suite", row["plugin"] == "Physical Properties Unified Suite")
check("all values are text", all(isinstance(v, str) for v in row.values()))

p.full_btn.invoke()
check("Open Full Suite calls the suite", opened == [1])
r.destroy()
check.finish()
