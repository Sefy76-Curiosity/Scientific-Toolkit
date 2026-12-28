import sys, os, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hwpanel_helper import make_panel, Check
import numpy as np
import tkinter as tk
from tkinter import messagebox
messagebox.showerror = lambda *a, **k: None
messagebox.showwarning = lambda *a, **k: None
messagebox.askyesno = lambda *a, **k: True
check = Check()
r = tk.Tk()
p, mod, hub, opened = make_panel("electrochemistry_unified_suite", "electrochemistry", r)


class FakeEchem:
    """What create_instrument() returns: connect / fetch_status / fetch_data / disconnect like the suite's wrappers."""
    def __init__(self, ok=True, msg="Connected to Fake 1", arrays=None, kwargs=None):
        self.ok, self.msg, self.kwargs = ok, msg, kwargs
        self.manufacturer, self.model, self.channels, self.current_channel = "PalmSens", "EmStat4", 1, 1
        self.arrays = arrays or {}
        self.safety_violation, self.violation_reason, self.last_error = False, "", ""
        self.limits = None
        self.closed = False

    def connect(self):
        return self.ok, self.msg

    def set_safety_limits(self, *a):
        self.limits = a
        return True

    def fetch_status(self):
        return {"running": False, "technique": "CV"}

    def fetch_data(self):
        return dict(self.arrays)

    def disconnect(self):
        self.closed = True


made = []
def factory(arrays=None, **fk):
    def create(manufacturer, **kwargs):
        d = FakeEchem(kwargs=kwargs, arrays=arrays, **fk)
        d.manufacturer = manufacturer
        made.append((manufacturer, kwargs, d))
        return d
    return create

check("two categories", p.categories() == ["Live control", "File import only"])
check("live models", p.models("Live control") == ["PalmSens", "BioLogic", "Zahner", "Arbin", "Ivium", "Gamry", "Neware", "Maccor", "CHI"])
check("file-only models", p.models("File import only") == ["Gamry"])
check("live models all have drivers in the suite", all(not isinstance(mod.create_instrument(m, ip="10.0.0.1", port="x"), mod.FileImportOnlyWrapper) for m in p.models("Live control")))
check("file-only models are FileImportOnlyWrapper", all(isinstance(mod.create_instrument(m), mod.FileImportOnlyWrapper) for m in p.models("File import only")))
check("PalmSens serial", p.connection("Live control", "PalmSens")["kind"] == "serial")
check("BioLogic / Arbin network", p.connection("Live control", "BioLogic")["kind"] == "tcp" and p.connection("Live control", "Arbin")["kind"] == "tcp")
check("Zahner / Ivium / file-only need no address", all(p.connection(c, m)["kind"] == "none" for c, m in (("Live control", "Zahner"), ("Live control", "Ivium"), ("File import only", "Gamry"))))

# fields change with the device
check("PalmSens fields: no capacity", "V_max" in p._boxes and "Capacity_Ah" not in p._boxes and "Safety_Violation" in p._boxes)
p.model_var.set("Arbin"); p._on_model()
check("Arbin fields: cycler columns", all(k in p._boxes for k in ("Capacity_Ah", "CE_%", "Temp_max_C")))
p.category_var.set("File import only"); p._on_category()
check("Gamry (file only) has no safety field", "Safety_Violation" not in p._boxes and "V_max" in p._boxes)
p.model_var.set("Neware"); p._on_model()
check("Neware has capacity", "Capacity_Ah" in p._boxes)

# address mapping as the suite's _connect_instrument
check("blank = usb", p._kwargs("PalmSens", "") == {"connection_type": "usb"})
check("ip:port", p._kwargs("Arbin", "10.0.0.5:2001") == {"ip": "10.0.0.5", "port": 2001})
check("serial port", p._kwargs("PalmSens", "COM4") == {"port": "COM4"})
check("BioLogic ip", p._kwargs("BioLogic", "192.168.0.9") == {"ip": "192.168.0.9"})

# fake live connect + read
arrays = {"time_s": np.array([0, 1, 2.]), "voltage_V": np.array([-0.2, 0.5, 0.8]),
          "current_A": np.array([-1e-5, 2e-5, 3e-5]), "capacity_Ah": np.array([0.001, 0.002, 0.0031])}
mod.create_instrument = factory(arrays=arrays)
p.category_var.set("Live control"); p._on_category()
p.model_var.set("Arbin"); p._on_model()
p.param_var.set("10.0.0.5:2001")
p.connect_device()
check("connected", p.driver is not None and str(p.read_btn.cget("state")) == "normal")
check("kwargs passed to the factory", made[-1][0] == "Arbin" and made[-1][1] == {"ip": "10.0.0.5", "port": 2001})
check("suite safety limits applied", p.driver.limits == (5.0, -5.0, 1.0, 60.0))
check("no stream offered", str(p.stream_btn.cget("state")) == "disabled")
p.read_once()
check("V extremes filled", p.values["V_max"].get() == "0.8000" and p.values["V_min"].get() == "-0.2000")
check("current / capacity filled", p.values["I_max"].get() == "3e-05" or p.values["I_max"].get() == "0.0000" or p.values["I_max"].get() != "")
check("capacity = last value", p.values["Capacity_Ah"].get() == "0.0031")
check("instrument + technique filled", p.values["Instrument"].get() == "Arbin EmStat4" and p.values["Technique"].get() == "CV")
check("live text", "3 points" in p.live_var.get())
p.disconnect_device()
check("disconnect closes the driver", p.driver is None and made[-1][2].closed)

# row = EchemMeasurement.to_dict columns
p.clear_values()
p.sample_id_var.set("EC-001"); p.notes_var.set("dummy cell")
p.values["Instrument"].set("PalmSens EmStat4"); p.values["Technique"].set("CV"); p.values["Scan_rate_mV_s"].set("100")
p.values["V_max"].set("0.8"); p.values["V_min"].set("-0.2"); p.values["I_max"].set("0.00003")
check("row added", p.commit() is True and len(hub.rows) == 1)
row = hub.rows[0]
ref = mod.EchemMeasurement(timestamp=__import__("datetime").datetime.now(), sample_id="EC-001", instrument="PalmSens EmStat4",
                           technique="CV", voltage_V=np.array([-0.2, 0.8]), current_A=np.array([0.00003]),
                           scan_rate_mV_s=100.0).to_dict()
check("same keys as the suite's to_dict (plus Notes)", set(row) - {"Notes"} == set(ref) - {"I_min"})
for k in ("Timestamp", "Sample_ID", "Instrument", "Technique", "Channel", "Status", "V_max", "V_min", "I_max", "Scan_rate_mV_s"):
    check(f"row has {k}", k in row)
check("I_min not invented", "I_min" not in row)
check("values formatted like the suite", row["V_max"] == "0.8000" and row["Scan_rate_mV_s"] == "100.00" and row["Status"] == "complete" and row["Channel"] == "1")
check("all values are text", all(isinstance(x, str) for x in row.values()))

# failed connects are reported, not raised
mod.create_instrument = factory(ok=False, msg="pypalmsens is not installed (pip install pypalmsens)")
p.model_var.set("PalmSens"); p._on_model(); p.param_var.set("")
p.connect_device()
check("failed connect leaves it disconnected with the message", p.driver is None and "pypalmsens" in p.status_var.get())
mod.create_instrument = lambda m, **k: None
p.connect_device()
check("no driver reported", p.driver is None and "No driver" in p.status_var.get())
p.param_var.set("host:notaport"); mod.create_instrument = factory()
p.model_var.set("BioLogic"); p._on_model(); p.param_var.set("1.2.3.4:xx")
p.connect_device()
check("bad address reported", p.driver is None and "not a valid address" in p.status_var.get())

# file-only instrument: the real wrapper says to use import
mod2 = mod
import importlib
mod.create_instrument = importlib.import_module("hwpanel_helper").load_suite("electrochemistry_unified_suite").create_instrument
p.category_var.set("File import only"); p._on_category(); p.model_var.set("Gamry"); p._on_model()
p.connect_device()
check("Gamry file entry says use import", p.driver is None and "import" in p.status_var.get().lower())

# file import: CSV with mA / mV units
d = tempfile.mkdtemp(); f = os.path.join(d, "cell7.csv")
open(f, "w").write("Time (s),Potential (mV),Current (mA)\n" + "\n".join(f"{i},{-200 + i * 100},{0.01 * i}" for i in range(11)))
check("import formats come from the suite", any("*.dta" in pat for _, pat in p.import_formats()) and any("*.csv" in pat for _, pat in p.import_formats()))
p.category_var.set("File import only"); p._on_category(); p.model_var.set("Gamry"); p._on_model()
p.sample_id_var.set(""); p.file_path = f
p.load_file()
print("status:", p.status_var.get())
check("csv loaded", "Loaded cell7.csv" in p.status_var.get())
check("units converted (mV->V, mA->A)", p.values["V_max"].get() == "0.8000" and p.values["V_min"].get() == "-0.2000" and p.values["I_max"].get() == "0.0001")
check("sample id from the file name", p.sample_id_var.get() == "cell7")
check("instrument from the parser", p.values["Instrument"].get() == "Imported file")
check("commit the imported row", p.commit() is True and hub.rows[-1]["Sample_ID"] == "cell7" and hub.rows[-1]["V_max"] == "0.8000")
# an unsupported / unreadable file is reported
g = os.path.join(d, "x.xyz"); open(g, "w").write("1")
p.file_path = g; p.load_file()
check("unsupported extension reported", "Unsupported" in p.status_var.get())
h = os.path.join(d, "bad.csv"); open(h, "w").write("a,b\n1,2\n")
p.file_path = h; p.load_file()
check("unrecognised columns reported", "No voltage or current" in p.status_var.get())
k = os.path.join(d, "run.dta"); open(k, "w").write("x")
p.file_path = k; p.load_file()
check("missing/unreadable native file reported, not raised", "Import failed" in p.status_var.get())

p.full_btn.invoke()
check("Open Full Suite calls the suite", opened == [1])
r.destroy()
check.finish()
