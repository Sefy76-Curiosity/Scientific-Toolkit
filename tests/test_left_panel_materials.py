import sys, os, ast, re, time, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hwpanel_helper import make_panel, FakeDriver, Check, ROOT
import tkinter as tk
from tkinter import messagebox
messagebox.showerror = lambda *a, **k: None
messagebox.showwarning = lambda *a, **k: None
messagebox.askyesno = lambda *a, **k: True
check = Check()
r = tk.Tk()
p, mod, hub, opened = make_panel("materials_characterization_unified_suite", "materials", r)
Plug = mod.MaterialsCharacterizationSuitePlugin
import ui.left_panel_materials as lp

# ---- the instrument table equals the one in the suite's source (drift guard)
src = open(ROOT / "plugins/hardware/materials_characterization_unified_suite.py", encoding="utf-8").read()
m = re.search(r"self\._hw_instrument_map = (\{.*?\n        \})", src, re.S)
suite_map = ast.literal_eval(m.group(1))
check("model table copied from the suite", suite_map == lp.MODELS)
check("9 categories from the suite", p.categories() == list(suite_map) and len(p.categories()) == 9)
check("models listed", p.models("Rheology") == suite_map["Rheology"])

# ---- connection kinds follow the suite's routing
def kind(cat, i): return p.connection(cat, p.models(cat)[i])["kind"]
check("USB-HID needs no address", kind("Nanoindentation", 0) == "none")
check("GPIB uses a VISA/GPIB address", kind("Nanoindentation", 2) == "usb" and "GPIB" in p.connection("Nanoindentation", p.models("Nanoindentation")[2])["label"])
check("Ethernet asks for an IP", "IP" in p.connection("AFM", "Park NX10 (Ethernet)")["label"])
check("RS-232 is serial", kind("Mechanical Testing", 2) == "serial")
check("(USB) goes the suite's serial way", kind("DLS/Zeta Potential", 0) == "serial")

# ---- fields change with technique; to_dict columns match the suite
p.category_var.set("Microhardness"); p._on_category()
check("microhardness fields", "Mean_HV" in p._boxes and "Ra_um" not in p._boxes and "Acq_P1" in p._boxes)
p.category_var.set("Profilometry"); p._on_category()
check("profilometry fields + Scan_mm is the acquisition length", "Ra_um" in p._boxes and "Scan_mm" in p._boxes and "Mean_HV" not in p._boxes)
p.category_var.set("AFM"); p._on_category()
check("AFM has no acquisition boxes", "Acq_P1" not in p._boxes and "Sa_nm" in p._boxes)

gens = {"AFM": lambda: mod.generate_test_afm(size=64), "Nanoindentation": mod.generate_test_nanoindentation,
        "Mechanical Testing": mod.generate_test_mechanical, "BET Surface Area": mod.generate_test_bet,
        "DLS/Zeta Potential": mod.generate_test_dls, "Rheology": mod.generate_test_rheology,
        "Thermal Conductivity": mod.generate_test_thermal, "Microhardness": mod.generate_test_microhardness,
        "Profilometry": mod.generate_test_profilometry}
arrays = {"Displacement_nm", "Load_mN", "Relative_Pressure", "Volume_Adsorbed_cc_g", "Size_nm", "Intensity_pct",
          "Shear_Rate_s", "Viscosity_Pa_s", "Shear_Stress_Pa", "Strain", "Stress"}
for tech, g in gens.items():
    d = g(); p._analyse(d)
    keys = set(d.to_dict()) - {"Timestamp", "Sample_ID", "Instrument"} - arrays
    check(f"{tech}: fields = suite to_dict columns", keys == {f[0] for f in lp.FIELDS[tech]})
    check(f"{tech}: object recognised", p._tech_of(d) == tech)

# ---- failed connect is reported
Plug._hw_try_connect = lambda self, t, mo, port: (False, "Port COM9 not found - check cable", None)
p.category_var.set("Microhardness"); p._on_category()
p.param_var.set("COM9"); p.connect_device()
check("failed connect reported", p.driver is None and "COM9" in p.status_var.get())
p.param_var.set(""); p.connect_device()
check("missing port asked for", p.driver is None and "port" in p.status_var.get().lower())
def raise_imp(self, t, mo, port): raise ImportError("No module named 'serial'")
Plug._hw_try_connect = raise_imp
p.param_var.set("COM1"); p.connect_device()
check("missing library gives a clear message", p.driver is None and "missing" in p.status_var.get())

# ---- real acquisition code against a fake instrument (end to end, sleeps removed)
class FakeIO:
    def __init__(self): self.sent = []; self.closed = False
    def write(self, s): self.sent.append(s)
    def read_until(self, term, timeout=None):
        if self.sent and "FETCH:HARDNESS" in self.sent[-1]:
            return ("# hdr\n500,40.1,40.3,451.2\n500,40.0,40.2,455.0\n500,40.4,40.2,449.9\n").encode()
        return b"OK\n"
    def close(self): self.closed = True
io = FakeIO()
Plug._hw_try_connect = lambda self, t, mo, port: (True, "Serial fake", io)
time.sleep_orig = time.sleep; time.sleep = lambda s: None
p.category_var.set("Microhardness"); p._on_category(); p.param_var.set("COM1")
p.connect_device()
check("connected, instrument name filled", p.driver is io and p.values["Instrument"].get() == p.model)
p.read_once()
check("empty acquisition settings refused", "Fill in" in p.status_var.get() and not p._busy)
p.values["Acq_P1"].set("500"); p.values["Acq_P2"].set("10")
p.read_once()
t0 = time.time()
while p._busy and time.time() - t0 < 20:
    r.update(); time.sleep_orig(0.01)
r.update()
check("fields filled from the reading", p.values["Mean_HV"].get().startswith("45") and p.values["N_Indents"].get() == "3")
check("live text", "mean" in p.live_var.get())
check("scpi commands were sent", any("LOAD 500 GF" in s for s in io.sent))
p.sample_id_var.set("S1"); p.values["Acq_P1"].set("500")
check("row added", p.commit() is True and len(hub.rows) == 1)
row = hub.rows[0]
d = lp.Panel  # noqa
for k in ("Timestamp", "Sample_ID", "Instrument", "Scale", "N_Indents", "Mean_HV", "Std_HV", "Min_HV", "Max_HV", "Hardness_MPa", "File", "Data_Source"):
    check(f"row has {k}", k in row)
check("no acquisition settings in the row", not any(k.startswith("Acq_") for k in row) and "Notes" not in row)
check("all values text", all(isinstance(v, str) for v in row.values()))
check("Data_Source like the suite", row["Data_Source"] == "Measured / imported")
p.disconnect_device()
check("disconnect closes", io.closed and p.driver is None)

# AFM read is not implemented in the suite: reported, not raised
p.category_var.set("AFM"); p._on_category(); p.param_var.set("COM1"); p.connect_device(); p.read_once()
t0 = time.time()
while p._busy and time.time() - t0 < 5: r.update(); time.sleep_orig(0.01)
r.update()
check("AFM read reported as not implemented", "no live acquisition" in p.status_var.get())
p.disconnect_device()
time.sleep = time.sleep_orig

# ---- typed values only
p.category_var.set("Profilometry"); p._on_category()
p.sample_id_var.set("S2"); p.values["Ra_um"].set("0.4"); p.values["Acq_P2"].set("1"); p.notes_var.set("hello")
p.commit(); row = hub.rows[1]
check("manual row", row["Ra_um"] == "0.4" and row["Data_Source"].startswith("Manual") and row["Notes"] == "hello" and "Timestamp" in row)
check("no Hardness columns in a profilometry row", "Mean_HV" not in row)

# ---- file import (Hysitron-style text) switches to the right technique
import numpy as np
d = tempfile.mkdtemp(); f = os.path.join(d, "ind1.hld")
h = np.concatenate([np.linspace(0, 200, 60), np.linspace(200, 160, 40)])
P = np.concatenate([np.linspace(0, 5000, 60), 5000 * ((np.linspace(200, 160, 40) - 150) / 50) ** 1.5 / (50 / 50) ** 1.5 * 0.9])
open(f, "w").write("Hysitron header\n" + "\n".join(f"{i*0.1:.2f}\t{h[i]:.2f}\t{P[i]:.2f}" for i in range(100)))
p.category_var.set("Rheology"); p._on_category()
p.file_path = f; p.load_file()
print("status:", p.status_var.get())
check("file loaded as nanoindentation", p.category == "Nanoindentation" and "Loaded ind1.hld" in p.status_var.get())
check("Max load filled from the file", p.values["Max_Load_mN"].get() != "" and p.sample_id_var.get() == "ind1")
p.commit(); row = hub.rows[2]
check("imported row has curves", row.get("Displacement_nm", "") != "" and row["Instrument"] == "Hysitron TriboIndenter")
p.file_path = os.path.join(d, "x.xyz"); open(p.file_path, "w").write("1")
p.load_file()
check("unsupported file reported", "Import failed" in p.status_var.get() or "Could not" in p.status_var.get())

p.full_btn.invoke()
check("Open Full Suite calls the suite", opened == [1])
r.destroy()
check.finish()
