"""Truthfulness checks (fake ports/devices, no hardware): geophysics, physical properties, barcode,
materials, thermal and chromatography suites."""
import sys, os, types, tempfile
from unittest.mock import MagicMock
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from hwpanel_helper import load_suite
bad = []
def check(n, c):
    print(("OK   " if c else "FAIL ") + n)
    if not c: bad.append(n)
def tmp(text, name):
    p = os.path.join(tempfile.mkdtemp(), name)
    open(p, "w").write(text); return p

# ---- geophysics
geo = load_suite("geophysics_unified_suite")
geo.messagebox = MagicMock()
# Xdas and QuSpin drivers are covered by test_hw2_field.py
def ert(spacing):
    elec = "".join(f"001,{i:02d} {(i-1)*spacing} 0 0 -1.0 001\n" for i in range(1, 5))
    cols = "".join(f"#data_{e}_{w}_col= {2 * i + j + 2}\n" for i, e in enumerate("abmn") for j, w in enumerate(("cable", "elec")))
    cols += "#data_res_col= 10\n#data_std_res_col= 11\n"
    return ("#elec_start\n" + elec + "#elec_end\n" + cols + "#data_start\n"
            "1 001,01 001,04 001,02 001,03 10.0 0.1 0 0 0\n#data_end\n")   # Wenner: A=1 B=4 M=2 N=3
for spacing in (2.0, 5.0):
    r = geo.ElectricalMethodsTab._parse_ertlab_file(None, tmp(ert(spacing), "a.data"))
    check(f"ERT Wenner a={spacing}: rhoa = 2*pi*a*R", abs(r[4][0] - 2 * 3.141592653589793 * spacing * 10) < 1e-6
          and abs(r[5][0] - 1.0) < 1e-9)
try:
    geo.ElectricalMethodsTab._parse_ertlab_file(None, tmp(ert(0.0), "b.data")); raised = False
except ValueError as e:
    raised = "spacing" in str(e)
check("ERT without electrode positions returns no data", raised)

# ---- physical properties
phy = load_suite("physical_properties_unified_suite")
d = phy.AGICOKappabridgeDriver(port="x"); ok, msg = d.connect()
check("AGICO: removed driver refuses and returns no reading", ok is False and msg == phy.REMOVED_MESSAGE and d.read() is None)

# ---- barcode
bar = load_suite("barcode_scanner_unified_suite")
f = bar.FocusedScanner(lambda *a: None)
check("FocusedScanner does not claim a device", f.connected is False)
ui = types.SimpleNamespace(focused_scanner=f, _on_scan=None, conn_indicator=MagicMock(), status_var=MagicMock(),
                           _update_connection_status=MagicMock())
plugin = next(c for c in vars(bar).values() if isinstance(c, type) and "_activate_hid_scanner" in vars(c))
plugin._activate_hid_scanner(ui)
check("USB HID indicator does not say Connected",
      not ui._update_connection_status.called and "not detected" in ui.conn_indicator.config.call_args[1]["text"])

# ---- materials
mat = load_suite("materials_characterization_unified_suite")
plugin = next(c for c in vars(mat).values() if isinstance(c, type) and "_connect_serial" in vars(c))
class Ser:
    reply = b""
    def __init__(self, **k): self.out = []; self.closed = False; Ser.last = self
    def reset_input_buffer(self): pass
    def reset_output_buffer(self): pass
    def write(self, b): self.out.append(b)
    def readline(self): return self.reply
    def close(self): self.closed = True
fake = types.ModuleType("serial"); fake.Serial = Ser; fake.SerialException = IOError
fake.EIGHTBITS = 8; fake.PARITY_NONE = "N"; fake.STOPBITS_ONE = 1
sys.modules["serial"] = fake
ok, msg, drv = plugin._connect_serial(None, "BET", "Micromeritics ASAP", "p")
check("serial: silence -> failure, port closed", not ok and drv is None and Ser.last.closed
      and Ser.last.out == [b"*IDN?\r\n", b"*IDN?\n", b"*IDN?\r"])
Ser.reply = b"ACME,1\r\n"
ok, msg, drv = plugin._connect_serial(None, "BET", "Micromeritics ASAP", "p")
check("serial: reply -> connected", ok and drv is not None and "ACME,1" in msg)

class Sock:
    reply = b""
    def __init__(self, *a): self.sent = b""; self.closed = False; Sock.last = self
    def settimeout(self, t): pass
    def connect(self, a): pass
    def send(self, b): self.sent += b
    def recv(self, n): return self.reply
    def close(self): self.closed = True
mat.socket = types.SimpleNamespace(socket=Sock, AF_INET=0, SOCK_STREAM=0)
ok, msg, drv = plugin._connect_ethernet(None, "x", "Thing (Ethernet)", "10.0.0.1")
check("ethernet: empty reply -> failure, socket closed", not ok and drv is None and Sock.last.closed
      and Sock.last.sent == b"*IDN?\r\n")

class Dev:
    opened = []
    def open_path(self, p): Dev.opened.append(p)
    def open(self, v, p): raise IOError("absent")
hid = types.ModuleType("hid"); hid.device = Dev
sys.modules["hid"] = hid
hid.enumerate = lambda: [{"path": b"kbd", "product_string": "", "manufacturer_string": ""},
                         {"path": b"none", "product_string": None, "manufacturer_string": None},
                         {"path": b"short", "product_string": "T", "manufacturer_string": "er"}]
ok, msg, drv = plugin._connect_usb_hid(None, "x", "KLA iMicro (USB-HID)", "")
check("HID: empty/short strings open nothing", not ok and drv is None and Dev.opened == [])
hid.enumerate = lambda: [{"path": b"ok", "product_string": "iMicro", "manufacturer_string": ""}]
ok, msg, drv = plugin._connect_usb_hid(None, "x", "KLA iMicro (USB-HID)", "")
check("HID: matching product string opens it", ok and Dev.opened == [b"ok"])

# ---- thermal
th = load_suite("thermal_analysis_calorimetry_unified_suite")
table = "Temperature,Heat Flow\n25,1.0\n30,1.1\n35,1.2\n"
for name in ("TADSCParser", "NetzschDSCParser", "PerkinElmerDSCParser", "MettlerDSCParser", "TATGAParser",
             "NetzschTGAParser", "NetzschSTAParser", "NetzschLFAParser", "TADMAParser", "MettlerRC1Parser"):
    text = table.replace(",", "\t") if "Netzsch" in name else table
    if "TGA" in name: text = text.replace("Heat Flow", "Weight")
    r = getattr(th, name).parse(tmp(text, "s.csv"))
    check(f"{name}: no invented model/atmosphere", r is not None and r.atmosphere == ""
          and r.model in ("", "CSV Import"))
r = th.TADSCParser.parse(tmp("Instrument: Q2000\nAtmosphere: Argon\n" + table, "s.csv"))
check("thermal: values in the file are kept", r.model == "Q2000" and r.atmosphere == "Argon")

# ---- chromatography
chrom = load_suite("chromatography_analytical_unified_suite")
chrom.messagebox = MagicMock()
plugin = next(c for c in vars(chrom).values() if isinstance(c, type) and "_empower_start_sequence" in vars(c))
ui = MagicMock(); ui.empower.connected = True
chrom.messagebox.askyesno.return_value = False
plugin._empower_start_sequence(ui)
check("Empower: nothing sent without confirmation", not ui.empower.start_sequence.called)

print("ALL OK" if not bad else "SOME FAILED: " + ", ".join(bad))
sys.exit(1 if bad else 0)
