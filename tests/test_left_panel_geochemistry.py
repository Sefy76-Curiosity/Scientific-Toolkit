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
p, mod, hub, opened = make_panel("elemental_geochemistry_unified_suite", "geochemistry", r)


class FakeSciAps:
    """What RealSciApsSDKAdapter offers: list_devices / connect / set_acquisition_parameters / acquire_spectrum."""
    instances = []

    def __init__(self):
        self.params, self.closed = None, False
        FakeSciAps.instances.append(self)

    def list_devices(self):
        return [{"id": "SCI-1", "model": "X-550"}]

    def connect(self, dev_id):
        self.dev_id = dev_id
        return True, f"Connected to X-550 (SN: 1) via {dev_id}"

    def set_acquisition_parameters(self, **kw):
        self.params = kw

    def acquire_spectrum(self):
        return {"elements": {"Zr_ppm": 188.5, "Nb_ppm": 12.5, "Rb_ppm": 47.0, "Sr_ppm": 346.0, "Mg_ppm": 1000.0},
                "errors": {"Zr_ppm": 4.0, "Mg_ppm": 50.0}, "spectrum": [], "model": "X-550", "serial": "1",
                "live_time": 30, "voltage": 40, "current": 1.0, "filter": "Main", "atmosphere": "air"}

    def disconnect(self):
        self.closed = True


check("3 categories from the suite's instrument list", p.categories() == ["pXRF / LIBS (SciAps SDK)", "Benchtop XRF (PyVISA)", "Instrument files (CSV / Excel)"])
check("SciAps models pXRF + LIBS", len(p.models("pXRF / LIBS (SciAps SDK)")) == 2)
check("file instruments listed", len(p.models("Instrument files (CSV / Excel)")) == 5)
check("SciAps uses a device id", p.connection(p.categories()[0], p.models(p.categories()[0])[0])["kind"] == "usb")
check("files have no connection", p.connection("Instrument files (CSV / Excel)", "Thermo Niton XL")["kind"] == "none")
check("24 element boxes + acquisition fields (SciAps)", all(f"{e}_ppm" in p._boxes for e in ("Zr", "U")) and "Filter" in p._boxes and "Voltage_kV" in p._boxes)
check("common fields", [f.name for f in p._common] == ["Technique", "Thickness_mm", "QC_Standard"])
check("QC choices from CRM_DATABASE", p._common[2].choices == list(mod.CRM_DATABASE))
p.category_var.set("Instrument files (CSV / Excel)"); p._on_category()
check("file category: no Filter / Voltage boxes", "Filter" not in p._boxes and "Voltage_kV" not in p._boxes and "Zr_ppm" in p._boxes)
p.category_var.set("pXRF / LIBS (SciAps SDK)"); p._on_category()

# failed connect: SDK missing -> message, not raised
mod.HAS_SCIAPS = False
p.connect_device()
check("missing SDK reported", p.driver is None and "not installed" in p.status_var.get())
mod.HAS_SCIAPS = True
mod.RealSciApsSDKAdapter = FakeSciAps
p.connect_device()
check("connected", p.driver is not None and str(p.read_btn.cget("state")) == "normal")
check("no stream button action (no streaming driver)", str(p.stream_btn.cget("state")) == "disabled")
p.values["Live_Time_s"].set("10")
p.read_once()
fd = FakeSciAps.instances[-1]
check("acquisition params passed (10 s, defaults kV/uA)", fd.params["time_sec"] == 10 and fd.params["voltage_kv"] == 40 and fd.params["current_ua"] == 1.0)
check("elements filled", p.values["Zr_ppm"].get() == "188.5" and p.values["Nb_ppm"].get() == "12.5")
check("live text", "5 elements" in p.live_var.get())
check("technique XRF from model X-", p.values["Technique"].get() == "XRF")
check("filter + live time from the reading", p.values["Filter"].get() == "Main" and p.values["Live_Time_s"].get() == "30")
check("sample id suggested", p.sample_id_var.get().startswith("SciAps_"))
p.disconnect_device()
check("disconnect closes the device", p.driver is None and fd.closed)

# the row = ElementalMeasurement.to_dict() columns
p.values["Thickness_mm"].set("5"); p.values["QC_Standard"].set("BCR-2")
p.sample_id_var.set("G001"); p.notes_var.set("n")
check("row added", p.commit() is True and len(hub.rows) == 1)
row = hub.rows[0]
ref = mod.ElementalMeasurement(timestamp=__import__("datetime").datetime.now(), sample_id="x", instrument="SciAps", instrument_model="X-550",
                               elements_raw={"Zr_ppm": 1.0}).to_dict()
check("row has all the suite's base columns", all(k in row for k in ref if not k.startswith(("Zr_ppm",))))
check("Instrument = SciAps - X-550", row["Instrument"] == "SciAps - X-550")
check("raw element column", row["Zr_ppm"] == "188.5")
check("extra element without a box kept", row["Mg_ppm"] == "1000.0")
check("1sigma column", row["Zr_ppm_1sigma"] == "4.0" and row["Mg_ppm_1sigma"] == "50.0")
check("thickness correction columns", "Zr_ppm_Corrected" in row and "Zr_ppm_Factor" in row and row["Thickness_mm"] == "5.00")
check("QC columns", row["QC_Standard"] == "BCR-2" and "Zr_ppm_Recovery_%" not in row and "Zr_Recovery_%" in row)
check("provenance index", row["Zr/Nb"] == "15.08" or row["Zr/Nb"].startswith("15"))
check("notes + all text", row["Notes"] == "n" and all(isinstance(x, str) for x in row.values()))
check("fields cleared after the row", p.values["Zr_ppm"].get() == "" and p._extra == {})

# benchtop with a fake driver
class FakeBench(FakeDriver):
    def read(self, t=30, kv=40, ua=1):
        return {"elements": {"Fe_ppm": 90000.0}, "errors": {}, "model": "S2", "live_time": t, "voltage": kv, "current": ua}
mod.HAS_VISA = True
p.category_var.set("Benchtop XRF (PyVISA)"); p._on_category()
check("benchtop fields have no Filter", "Filter" not in p._boxes and "Current_uA" in p._boxes)
orig = p.open_device
p.open_device = lambda c, m, prm: (FakeBench(), "bench ok")
p.connect_device(); p.read_once()
check("benchtop reading", p.values["Fe_ppm"].get() == "9e+04" or p.values["Fe_ppm"].get().startswith("9") )
p.disconnect_device(); p.open_device = orig
mod.HAS_VISA = False
p.connect_device()
check("missing PyVISA reported", p.driver is None and "PyVISA" in p.status_var.get())

# file import: Olympus-style CSV (model decides the parser)
d = tempfile.mkdtemp()
oly = os.path.join(d, "oly.csv")
open(oly, "w").write("Sample ID,OLY-7\nLive Time,45\nElement,Concentration,Error\nZr,200.5,3.1\nNb,10.2,1.0\nSr,300,5\n")
p.category_var.set("Instrument files (CSV / Excel)"); p._on_category(); p.model_var.set("Olympus Vanta/Delta"); p._on_model()
p.connect_device()
check("file instrument has no live link", p.driver is None and "File import" in p.status_var.get())
p.file_path = oly; p.load_file()
check("Olympus file loaded", p.values["Zr_ppm"].get() == "200.5" and p.values["Live_Time_s"].get() == "45" and p.sample_id_var.get() == "OLY-7")
check("status names the instrument", "Olympus" in p.status_var.get())
p.commit()
row = hub.rows[-1]
check("file row: Instrument + file source columns", row["Instrument"] == "Olympus - Vanta/Delta" and row["Zr_ppm"] == "200.5" and row["Zr_ppm_1sigma"] == "3.1")
check("timestamp is the file's", row["Timestamp"].startswith(__import__("datetime").datetime.fromtimestamp(os.path.getmtime(oly)).strftime("%Y-%m-%d")))

# ICP CSV (pandas) detected from another category
icp = os.path.join(d, "icp.csv")
open(icp, "w").write("Sample Name,Zr (ppm),Nb (ppm)\nA1,100,10\nA2,120,12\n")
p.category_var.set("pXRF / LIBS (SciAps SDK)"); p._on_category()
p.file_path = icp; p.load_file()
print("status:", p.status_var.get())
check("ICP file loaded (first sample, count reported)", p.values["Zr_ppm"].get() == "100" and "2 samples" in p.status_var.get() and p.sample_id_var.get() == "A1")
bad = os.path.join(d, "empty.csv"); open(bad, "w").write("nothing here\n")
p.file_path = bad; p.load_file()
check("file with no elements reported", "No elements" in p.status_var.get())
p.file_path = os.path.join(d, "x.xyz"); open(p.file_path, "w").write("1"); p.load_file()
check("unsupported extension reported", "not supported" in p.status_var.get())

p.full_btn.invoke()
check("Open Full Suite calls the suite", opened == [1])
r.destroy()
check.finish()
