import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hwpanel_helper import make_panel, Check
import tkinter as tk
from tkinter import messagebox
messagebox.showerror = lambda *a, **k: None
messagebox.showwarning = lambda *a, **k: None
messagebox.askyesno = lambda *a, **k: True
check = Check()
r = tk.Tk()
p, mod, hub, opened = make_panel("physics_test_and_measurement_suite", "physics", r)


class FakeRes:
    """A pyvisa resource: answers the SCPI the suite's wrappers send."""
    idn = "RIGOL TECHNOLOGIES,DS1054Z,DS1ZA1,00.04"
    fail_open = False

    def __init__(self, name): self.name = name
    def open(self): pass
    def close(self): pass
    def write(self, c): pass
    def query(self, c):
        if c == "*IDN?": return self.idn
        if c == ":SYST:ERR?": return '0,"No error"'
        if c == ":WAV:PRE?": return "4,0,4,1,0.001,0.0,0,0.5,0,0"
        if c == ":READ?": return "3.30"
        if c == ":MEAS:VOLT?": return "1.5"
        if c == ":MEAS:CURR?": return "0.25"
        if c == ":MEAS:RES?": return "100.0"
        if c.startswith("MEAS:VOLT?"): return "5.01"
        if c.startswith("MEAS:CURR?"): return "0.5"
        if c == "WFMO:YMULT?": return "1"
        if c in ("WFMO:YZERO?", "WFMO:YOFF?", "WFMO:XZERO?"): return "0"
        if c == "WFMO:XINC?": return "0.002"
        return "0"
    def query_binary_values(self, c, **k): return [0, 2, -2, 0]    # Rigol: (v-0-0)*0.5 ; Tek: *1


class FakeRM:
    def open_resource(self, name):
        if name == "BAD": raise OSError("VI_ERROR_RSRC_NFOUND")
        return FakeRes(name)
    def list_resources(self): return ("USB0::1::2::A::INSTR", "TCPIP0::1.2.3.4::INSTR")


class FakeVisa:
    ResourceManager = staticmethod(lambda: FakeRM())


mod.pyvisa, mod.rm = FakeVisa, None

check("categories from the suite's instruments", p.categories() == ["Oscilloscope", "Digital Multimeter", "Power Supply / SourceMeter"])
check("models", p.models("Oscilloscope") == ["Rigol DS1000Z", "Tektronix TBS2000"] and len(p.models("Digital Multimeter")) == 2)
check("VISA connection kind", p.connection("Oscilloscope", "Rigol DS1000Z") == {"kind": "usb", "label": "VISA resource"})
check("scan lists VISA resources", p.scan_ports("usb") == ["USB0::1::2::A::INSTR", "TCPIP0::1.2.3.4::INSTR"])
check("every model maps to a wrapper class of the suite",
      all(hasattr(mod, c) for cat in __import__("ui.left_panel_physics", fromlist=["x"]).DEVICES.values() for c, _ in cat.values()))
check("scope fields", list(p._boxes) == ["Channel", "Type", "Value", "Unit"] and "Instrument" in p.values)
p.category_var.set("Power Supply / SourceMeter"); p._on_category()
check("Keithley supply has no channel", "Channel" not in p._boxes)
p.model_var.set("Keysight E3631A"); p._on_model()
check("E3631 has channel", "Channel" in p._boxes)

# Rigol scope waveform
p.category_var.set("Oscilloscope"); p._on_category()
p.param_var.set("USB0::1::2::A::INSTR")
p.connect_device()
check("connected", p.driver is not None and "DS1054Z" in p.status_var.get())
p.values["Channel"].set("2")
p.read_once()
check("waveform -> Type/Value/Unit/Channel", p.values["Type"].get() == "Waveform" and p.values["Value"].get() == "4"
      and p.values["Unit"].get() == "points" and p.values["Channel"].get() == "2")
check("instrument and resource filled", p.values["Instrument"].get() == "RIGOL TECHNOLOGIES DS1054Z" and p.values["Resource"].get().startswith("USB0"))
check("live shows Vpp", "Vpp 2" in p.live_var.get() and "CH2" in p.live_var.get())
p.sample_id_var.set("S1")
check("row added", p.commit() is True and len(hub.rows) == 1)
row = hub.rows[0]
check("row columns = Measurement.to_dict", {"Sample_ID", "Timestamp", "Instrument", "Resource", "Channel", "Type", "Value", "Unit"} <= set(row))
check("row values", row["Type"] == "Waveform" and row["Value"] == "4.000000" and row["Channel"] == "2")
p.disconnect_device()

# Tektronix scope (get_waveform added to the wrapper)
p.model_var.set("Tektronix TBS2000"); p._on_model()
FakeRes.idn = "TEKTRONIX,TBS2014,C01,1.0"
p.param_var.set("x"); p.connect_device(); p.values["Channel"].set("1"); p.read_once()
check("Tektronix waveform read", p.values["Value"].get() == "4" and "TBS2014" in p.values["Instrument"].get())
p.disconnect_device()

# DMM
p.category_var.set("Digital Multimeter"); p._on_category()
FakeRes.idn = "Keysight Technologies,34461A,MY1,A.1"
p.connect_device(); p.read_once()
check("DMM reading", p.values["Type"].get() == "DCV" and p.values["Value"].get() == "3.3" and p.values["Unit"].get() == "V" and p.values["Channel"].get() == "")
p.disconnect_device()
p.model_var.set("Keithley 2400"); p._on_model()
FakeRes.idn = "KEITHLEY INSTRUMENTS INC.,MODEL 2400,1,C30"
p.connect_device(); p.values["Type"].set("2WΩ"); p.read_once()
check("Keithley resistance", p.values["Value"].get() == "100" and p.values["Unit"].get() == "Ω")
p.disconnect_device()

# power supply: V row + I row
p.category_var.set("Power Supply / SourceMeter"); p._on_category()
p.connect_device(); p.read_once()
check("PS voltage", p.values["Type"].get() == "V" and p.values["Value"].get() == "1.5" and "0.25 A" in p.live_var.get())
n = len(hub.rows); p.sample_id_var.set("S2"); p.commit()
check("V and I rows", len(hub.rows) == n + 2 and hub.rows[-2]["Type"] == "V" and hub.rows[-1]["Type"] == "I"
      and hub.rows[-1]["Unit"] == "A" and hub.rows[-1]["Value"] == "0.250000" and hub.rows[-1]["Sample_ID"] == "S2")
p.disconnect_device()
p.model_var.set("Keysight E3631A"); p._on_model()
FakeRes.idn = "HEWLETT-PACKARD,E3631A,0,1.0"
p.connect_device(); p.values["Channel"].set("2"); p.read_once()
check("E3631 channel 2", p.values["Value"].get() == "5.01" and p.values["Channel"].get() == "2")
p.disconnect_device()

# failures are reported, not raised
p.param_var.set("BAD"); p.connect_device()
check("bad resource reported", p.driver is None and "RSRC_NFOUND" in p.status_var.get())
p.param_var.set(""); p.connect_device()
check("empty resource reported", p.driver is None and "VISA resource" in p.status_var.get())
saved = mod.pyvisa; mod.pyvisa = None
p.param_var.set("x"); p.connect_device()
check("missing pyvisa reported", p.driver is None and "PyVISA is not installed" in p.status_var.get())
mod.pyvisa = saved
check("no file import in this suite", p.import_formats() == [] and p.file_box is None)

p.full_btn.invoke()
check("Open Full Suite calls the suite", opened == [1])
r.destroy()
check.finish()
