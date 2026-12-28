import sys, os, struct, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hwpanel_helper import make_panel, FakeDriver, Check
import tkinter as tk
from tkinter import messagebox
messagebox.showerror = lambda *a, **k: None
messagebox.showwarning = lambda *a, **k: None
messagebox.askyesno = lambda *a, **k: True
check = Check()
r = tk.Tk()
p, mod, hub, opened = make_panel("archaeology_archaeometry_unified_suite", "archaeology", r)


class FakeM(FakeDriver):
    def measure(self):
        return self.read()


def sel(cat, model=None):
    p.category_var.set(cat); p._on_category()
    if model:
        p.model_var.set(model); p._on_model()


check("9 categories", p.categories() == ["XRD", "SEM / EDS", "Micro-XRF", "Micro-CT", "OSL / TL", "GPR", "Gradiometer", "Total Station", "Colorimetry"])
check("OSL models", p.models("OSL / TL") == ["Risø DA-20", "Lexsyg Research", "Lexsyg Smart", "File import only"])
check("serial for Riso", p.connection("OSL / TL", "Risø DA-20")["kind"] == "serial")
check("OSL file only = none", p.connection("OSL / TL", "File import only")["kind"] == "none")
check("TCP host", p.connection("Total Station", "Leica GeoCom (TCP/IP)")["kind"] == "tcp")
check("XRD file based = none", p.connection("XRD", "Bruker D8 Advance")["kind"] == "none")
check("fields change with device", list(p._boxes) == ["XRD_Instrument", "XRD_File", "XRD_Phases", "XRD_d-spacings"])
sel("Gradiometer")
check("grad fields", list(p._boxes) == ["Grad_nT", "Grad_X", "Grad_Y"])

# gradiometer
suite_cls = []
mod.BartingtonGrad601Driver = lambda port, ui=None: (suite_cls.append(port), FakeDriver({"nT": 12.345, "x": 1.5, "y": -2.0, "instrument": "B"}))[1]
p.param_var.set("COM1"); p.connect_device()
check("grad connected with port", p.driver is not None and suite_cls == ["COM1"])
p.read_once()
check("grad fields filled", p.values["Grad_nT"].get() == "12.35" and p.values["Grad_Y"].get() == "-2.00" and "nT" in p.live_var.get())
p.disconnect_device()

# total station: full precision + point id increment
sel("Total Station", "Trimble SDR")
mod.TrimbleSDRDriver = lambda port=None, ui=None: FakeM({"northing": 5432100.1234, "easting": 123456.7891, "elevation": 55.5, "instrument": "T"})
p.param_var.set("COM2"); p.connect_device(); p.read_once()
check("TS full precision", p.values["TS_Northing"].get() == "5432100.1234" and p.values["TS_PointID"].get() == "P1")
p.values["TS_PointID"].set(""); p.read_once()
check("point id increments", p.values["TS_PointID"].get() == "P2")
p.disconnect_device()

# colorimetry
sel("Colorimetry", "X-Rite i1Pro")
mod.XRiteI1ProDriver = lambda port=None, ui=None: FakeM({"L": 55.0, "a": 10.5, "b": 20.25, "munsell": "5YR 4/6"})
p.param_var.set("COM3"); p.connect_device(); p.read_once()
check("color filled", p.values["Color_L"].get() == "55.00" and p.values["Munsell"].get() == "5YR 4/6")
p.disconnect_device()

# OSL
sel("OSL / TL", "Lexsyg Research")
mod.LexsygDriver = lambda port=None, ui=None: FakeDriver({"osl_counts": 321.0, "instrument": "Lexsyg"})
p.param_var.set("COM4"); p.connect_device(); p.read_once()
check("osl live counts + instrument", "321.0 cts" in p.live_var.get() and p.values["OSL_Instrument"].get() == "Lexsyg")
p.values["OSL_Age_ka"].set("12.5"); p.values["OSL_Protocol"].set("SAR-OSL")
p.disconnect_device()

# failures reported, not raised
p.param_var.set("COM4")
mod.LexsygDriver = lambda port=None, ui=None: FakeDriver(ok=False, msg="no response")
p.connect_device()
check("failed connect reported", p.driver is None and "no response" in p.status_var.get())
mod.HAS_SERIAL = False
import importlib.util
sel("Colorimetry", "Konica Minolta CM-700d")
mod.KonicaMinoltaCMDriver = type(mod.XRiteI1ProDriver(None)) if False else mod.__dict__["KonicaMinoltaCMDriver"]
mod2 = importlib.import_module("hwpanel_helper").load_suite("archaeology_archaeometry_unified_suite")
mod.KonicaMinoltaCMDriver = mod2.KonicaMinoltaCMDriver
mod2.HAS_SERIAL = False; mod.KonicaMinoltaCMDriver.connect.__globals__["HAS_SERIAL"] = False
p.param_var.set("COM9"); p.connect_device()
check("removed Konica driver gives the removal message", p.driver is None and "removed" in p.status_var.get().lower())
sel("XRD")
p.connect_device()
check("file-only category says so", "file based" in p.status_var.get())
sel("Gradiometer"); p.param_var.set(""); p.connect_device()
check("no port message", "port" in p.status_var.get().lower())

# file import
d = tempfile.mkdtemp()
xy = os.path.join(d, "s.xy")
import math
with open(xy, "w") as f:
    for i in range(600):
        t = 10 + i * 0.05
        y = 50 + 2000 * math.exp(-((t - 26.65) ** 2) / 0.02) + 800 * math.exp(-((t - 20.85) ** 2) / 0.02)
        f.write(f"{t:.3f} {y:.1f}\n")
sel("XRD"); p.file_path = xy; p.load_file()
check("xrd imported", p.values["XRD_File"].get() == xy and "XRD Generic" in p.status_var.get())
check("xrd d-spacings", p.values["XRD_d-spacings"].get() != "")
msa = os.path.join(d, "e.msa")
with open(msa, "w") as f:
    f.write("#FORMAT: EMSA/MAS\n#XPERCHAN: 10\n#OFFSET: 0\n#SPECTRUM:\n")
    for i in range(1000):
        e = i * 10
        f.write(f"{e},{10 + 3000 * math.exp(-((e - 1740) ** 2) / 800)}\n")
    f.write("#ENDOFDATA:\n")
sel("SEM / EDS", "JEOL JSM"); p.file_path = msa; p.load_file()
check("eds imported", p.values["SEM_Instrument"].get() == "JEOL JSM" and "Si" in p.values["EDS_Elements"].get())
csvx = os.path.join(d, "m.csv"); open(csvx, "w").write("Fe,Ca,Si,x\n5,1,3,0\n7,1,4,0\n")
sel("Micro-XRF"); p.file_path = csvx; p.load_file()
check("uxrf elements sorted", p.values["uXRF_Elements"].get() == "Fe, Si, Ca")
log = os.path.join(d, "a.log"); open(log, "w").write("Image Pixel Size (um)=12.5\nNumber of Files=100\n")
sel("Micro-CT"); p.file_path = log; p.load_file()
check("ct resolution", p.values["uCT_Resolution_um"].get() == "12.50")
dt1 = os.path.join(d, "g.DT1")
with open(dt1, "wb") as f:
    for t in range(3):
        f.write(b"\0" * 25 + struct.pack("<512h", *range(512)))
sel("GPR"); p.file_path = dt1; p.load_file()
check("gpr imported", p.values["GPR_Instrument"].get() == "Sensors & Software" or "traces" in p.status_var.get())
binx = os.path.join(d, "r.binx"); open(binx, "wb").write(b"BIN\x08" + struct.pack("<I", 0) + b"\0" * 24)
sel("OSL / TL", "Risø DA-20"); p.file_path = binx; p.load_file()
check("binx parsed", "BINX" in p.status_var.get())
p.file_path = os.path.join(d, "x.xyz"); open(p.file_path, "w").write("1"); p.load_file()
check("unsupported extension reported", "not supported" in p.status_var.get())
sel("Gradiometer"); p.file_path = csvx.replace("m.csv", "q.txt"); open(p.file_path, "w").write("1"); p.load_file()
check("ambiguous txt needs category", "choose that category" in p.status_var.get())

# row
p.sample_id_var.set("A1"); p.values["Site"].set("Tel X"); p.values["Locus"].set("L5")
p.values["Grad_nT"].set("12.35"); p.values["TS_Northing"].set("5432100.1234"); p.values["Munsell"].set("5YR 4/6")
p.values["OSL_Age_ka"].set("12.5"); p.values["uCT_Resolution_um"].set("12.50")
check("row added", p.commit() is True and len(hub.rows) == 1)
row = hub.rows[0]
for k, v in (("Sample_ID", "A1"), ("Site", "Tel X"), ("Context", "L5"), ("Locus", "L5"), ("Grad_nT", "12.35"),
             ("TS_Northing", "5432100.1234"), ("Munsell", "5YR 4/6"), ("OSL_Age_ka", "12.500"), ("uCT_Resolution_um", "12.50"),
             ("XRD_File", xy), ("EDS_Elements", row.get("EDS_Elements"))):
    check(f"row {k}", row.get(k) == v and v is not None)
check("all text", all(isinstance(v, str) for v in row.values()))
ref = mod.ArchaeoMeasurement(timestamp=__import__("datetime").datetime.now(), sample_id="A1").to_dict()
check("same keys as suite to_dict", set(ref) <= set(row) | {"Timestamp", "Sample_ID"} and "Timestamp" in row)

p.full_btn.invoke()
check("Open Full Suite calls the suite", opened == [1])
r.destroy()
check.finish()
