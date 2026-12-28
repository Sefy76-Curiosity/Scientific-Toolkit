"""Fake-port checks for the archaeology, zooarchaeology and geochemistry driver fixes (no hardware)."""
import os, subprocess, sys, tempfile, types
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hwpanel_helper import load_suite, Check

check = Check()
arch = load_suite("archaeology_archaeometry_unified_suite")
zoo = load_suite("zooarchaeology_unified_suite")
geo = load_suite("elemental_geochemistry_unified_suite")


class Port:
    """Replies are looked up by the exact bytes written."""
    def __init__(self, replies=None, stream=b""):
        self.replies, self.stream = replies or {}, stream
        self.sent, self.buf, self.is_open, self.timeout = [], b"", True, 1
    def write(self, b):
        self.sent.append(bytes(b)); self.buf += self.replies.get(bytes(b), b""); return len(b)
    def reset_input_buffer(self): self.buf = b""
    def read(self, n=1):
        if not self.buf: self.buf, self.stream = self.stream, b""
        out, self.buf = self.buf[:n], self.buf[n:]; return out
    def read_until(self, expected=b"\n", size=None):
        i = self.buf.find(expected)
        out = self.buf if i < 0 else self.buf[:i + len(expected)]
        self.buf = self.buf[len(out):]; return out
    def readline(self):
        if not self.buf: self.buf, self.stream = self.stream, b""
        return self.read_until()
    def close(self): self.is_open = False


def fake_serial(module, port):
    opened = []
    module.serial = types.SimpleNamespace(Serial=lambda *a, **k: (opened.append((a, k)), port)[1])
    return opened

zoo.DEPS['pyserial'] = True; zoo.DEPS['pynmea2'] = True; arch.HAS_SERIAL = True
zoo.time.sleep = arch.time.sleep = lambda s: None

# ---- Mettler MT-SICS
port = Port({b"I4\r\n": b'I4 A "B021002593"\r\n', b"SI\r\n": b"S S     100.00 g\r\n",
             b"T\r\n": b"T S     100.00 g\r\n", b"Z\r\n": b"Z A\r\n"})
opened = fake_serial(zoo, port)
d = zoo.MettlerToledoDriver("COM1"); ok, _ = d.connect()
check("mettler connects on I4 reply", ok and port.sent == [b"I4\r\n"])
k = opened[0][1]
check("mettler 9600 8N1 xonxoff", (k['baudrate'], k['bytesize'], k['parity'], k['stopbits'], k['xonxoff']) == (9600, 8, 'N', 1, True))
r = d.read()
check("mettler stable reading", port.sent[-1] == b"SI\r\n" and r['value_g'] == 100.0 and r['stable'] is True)
port.replies[b"SI\r\n"] = b"S D      -1.50 kg\r\n"; r = d.read()
check("mettler dynamic kg", r['value_g'] == -1500.0 and r['stable'] is False)
for bad in (b"S I\r\n", b"S +\r\n", b"ES\r\n", b"", b"S S 1.0 oz\r\n"):
    port.replies[b"SI\r\n"] = bad; check(f"mettler no data for {bad!r}", d.read() is None)
check("mettler tare confirmed", d.tare() is True and port.sent[-1] == b"T\r\n")
check("mettler zero confirmed", d.zero() is True and port.sent[-1] == b"Z\r\n")
port.replies[b"T\r\n"] = b"T I\r\n"; check("mettler tare refused", d.tare() is False)
fake_serial(zoo, Port())
check("mettler silent port not connected", zoo.MettlerToledoDriver("COM1").connect()[0] is False)

# ---- Sartorius SBI
port = Port({b"\x1bx1_\r\n": b"Model BCE224\r\n", b"\x1bP\r\n": b"+   123.56 g  \r\n"})
opened = fake_serial(zoo, port)
d = zoo.SartoriusBalanceDriver("COM2"); ok, _ = d.connect()
k = opened[0][1]
check("sartorius connects on model reply", ok and port.sent == [b"\x1bx1_\r\n"])
check("sartorius 9600 8O1", (k['baudrate'], k['bytesize'], k['parity'], k['stopbits']) == (9600, 8, 'O', 1))
r = d.read()
check("sartorius 16-char example", port.sent[-1] == b"\x1bP\r\n" and r['value_g'] == 123.56 and r['stable'] is None)
port.replies[b"\x1bP\r\n"] = b"N     -     5.00 g  \r\n"
check("sartorius 22-char, negative", d.read()['value_g'] == -5.0)
for bad in (b"      High    \r\n", b"+   123.56    \r\n", b"Err 101\r\n", b""):
    port.replies[b"\x1bP\r\n"] = bad; check(f"sartorius no data for {bad!r}", d.read() is None)
check("sartorius tare/zero keys", d.tare() and d.zero() and port.sent[-2:] == [b"\x1bU\r\n", b"\x1bV\r\n"])
fake_serial(zoo, Port())
check("sartorius silent port not connected", zoo.SartoriusBalanceDriver("COM2").connect()[0] is False)

# ---- Sylvac over Bluetooth, per Sylvac's GATT profile (fake BLE link)
import types
class _Ble:
    notify = None
    descriptor = bytes([0x08, 0xF7, 0x01, 0x27, 1, 0, 0])      # SINT32, exponent -9, metre
    def __init__(self, address, disconnected_callback=None):
        d = types.SimpleNamespace(uuid="00002904-0000-1000-8000-00805f9b34fb", handle=7)
        c = types.SimpleNamespace(descriptors=[d])
        self.services = types.SimpleNamespace(get_characteristic=lambda u: c)
        self.lost = disconnected_callback
    async def connect(self): pass
    async def disconnect(self): pass
    async def read_gatt_descriptor(self, handle): return bytearray(self.descriptor)
    async def start_notify(self, c, f): _Ble.notify = f
zoo.DEPS['bleak'] = True; zoo.BleakClient = _Ble
d = zoo.SylvacBluetoothDriver(address="AA:BB")
check("sylvac connects with the address box", d.connect()[0] and d.read() is None)
_Ble.notify(None, bytearray.fromhex("A0063A01"))               # the worked example in Sylvac's README
check("sylvac 20.58 mm", d.read() == {'value_mm': 20.58})
_Ble.notify(None, bytearray.fromhex("FFFFFF7F"))
check("sylvac invalid value gives nothing", d.read() is None)
_Ble.notify(None, (-1500000).to_bytes(4, 'little', signed=True))
check("sylvac negative", d.read() == {'value_mm': -1.5})
d.client.lost(d.client)
check("sylvac dropped link gives nothing", d.read() is None and not d.connected)
_Ble.descriptor = bytes([0x08, 0xF7, 0x63, 0x27])
check("sylvac refuses a non-length unit", zoo.SylvacBluetoothDriver(address="AA").connect()[0] is False)

# ---- band areas do not depend on the direction the spectrum is stored in
import numpy as np
w = np.linspace(400, 1800, 1401); a = np.exp(-((w - 1050) / 30.0) ** 2) + 0.3 * np.exp(-((w - 1415) / 20.0) ** 2)
up, down = zoo.calculate_ftir_indices(w, a), zoo.calculate_ftir_indices(w[::-1], a[::-1])
check("C/P ratio reported for high-to-low spectra", up.get("carbonate_phosphate_ratio", 0) > 0
      and down.get("carbonate_phosphate_ratio") == up.get("carbonate_phosphate_ratio"))

# ---- calipers / Emlid need data
for cls in (zoo.MahrMarCalDriver, zoo.iGagingDriver, zoo.FowlerStarrettDriver, zoo.EmlidReachDriver):
    p = Port(); p.dtr = False; fake_serial(zoo, p)
    zoo.time.time = iter(range(0, 1000)).__next__
    d = cls("COM4"); ok, _ = d.connect()
    check(f"{cls.__name__} silent port not connected", ok is False and d.connected is False)
import time as _t; zoo.time.time = _t.monotonic

# ---- Leica GeoCOM
port = Port({b"\n%R1Q,0:\r\n": b"%R1P,0,0:0\r\n", b"\n%R1Q,2008:1,1\r\n": b"%R1P,0,0:0\r\n",
             b"\n%R1Q,2082:5000,1\r\n": b"%R1P,0,0:0,2000.5,1000.25,12.5,1,0,0,0,0\r\n"})
opened = fake_serial(arch, port)
g = arch.LeicaGeoCom(port="COM5"); ok, _ = g.connect()
check("geocom connect via NullProc, 19200", ok and port.sent == [b"\n%R1Q,0:\r\n"] and opened[0][0][1] == 19200)
r = g.measure()
check("geocom bytes", port.sent[1:] == [b"\n%R1Q,2008:1,1\r\n", b"\n%R1Q,2082:5000,1\r\n"])
check("geocom reply is E,N,H", r == {'northing': 1000.25, 'easting': 2000.5, 'elevation': 12.5, 'instrument': 'Leica GeoCom'})
port.replies[b"\n%R1Q,2082:5000,1\r\n"] = b"%R1P,0,0:1292,0,0,0,0\r\n"
check("geocom error code gives no data", g.measure() is None and "1292" in g.last_error)
fake_serial(arch, Port())
check("geocom silent port not connected", arch.LeicaGeoCom(port="COM5").connect()[0] is False)
for cls in (arch.TrimbleSDRDriver, arch.KonicaMinoltaCMDriver):
    fake_serial(arch, Port()); d = cls(port="COM6")
    check(f"{cls.__name__} silent port not connected", d.connect()[0] is False and d.connected is False)

# ---- X-Rite via spotread
real_run = arch.subprocess.run
calls = []
def run_with(out=b"", exc=None):
    def run(cmd, **kw):
        calls.append(cmd)
        if exc: raise exc
        return types.SimpleNamespace(stdout=out, stderr=b"", returncode=0)
    arch.subprocess.run = run
run_with(b"\n Result is XYZ: 20.100000 21.200000 17.300000, D50 Lab: 53.163000 -1.250000 2.500000\n")
x = arch.XRiteI1ProDriver(); ok, _ = x.connect(); r = x.measure()
check("spotread command", calls[0] == ["spotread", "-O"])
check("spotread Lab parsed", ok and (r['L'], r['a'], r['b']) == (53.163, -1.25, 2.5))
run_with(b"Spot read failed\n"); check("spotread failure gives no data", x.measure() is None)
run_with(exc=FileNotFoundError()); y = arch.XRiteI1ProDriver(); ok, msg = y.connect()
check("spotread missing", ok is False and "ArgyllCMS" in msg)
run_with(exc=subprocess.TimeoutExpired("spotread", 1)); check("spotread timeout", arch.XRiteI1ProDriver().connect()[0] is False)
arch.subprocess.run = real_run

# ---- gradiometers: Sensys MXPDA live control removed (no published protocol)
d = arch.SensysMXPDADriver("COM7"); ok, msg = d.connect()
check("SensysMXPDA refuses to connect, says removed", ok is False and "removed" in msg.lower() and not d.connected)

# ---- files
tmp = tempfile.mkdtemp()
def write(name, data):
    p = os.path.join(tmp, name); open(p, "wb").write(data); return p
for name, data in (("a.raw", b"\0\0\x80\x3f" * 500), ("b.raw", b"RAW1.01\0" + b"\0\0\x80\x3f" * 500)):
    try: arch.XRDParser.parse(write(name, data)); raised = False
    except ValueError: raised = True
    check(f"binary {name} gives no invented axis", raised)
r = arch.XRDParser.parse(write("c.raw", b"10.0 5\n10.1 6\n"))
check("text .raw still read", list(r['two_theta']) == [10.0, 10.1])
r = arch.BinxParser.parse(write("d.binx", b"\x08" + b"\0" * 600))
check("binx: no records, not decoded", r['records'] == [] and r['metadata']['decoded'] is False and r['metadata']['size_bytes'] == 601)

# ---- SciAps
a = geo.RealSciApsSDKAdapter(); a.connected = True; a.family = "XRF"; a.apps = ["Soil"]
a._request = lambda *k, **kw: {"batteryLevel": 80}
check("sciaps status only what is reported", a.get_status() == {'batteryLevel': 80, 'battery': 80})
a._request = lambda method, url, **kw: ({} if method == "GET" else
                                        {"status": 0, "testData": {"chemistry": [{"atomicNumber": 26, "percent": 0.01}]}})
r = a.acquire_spectrum()
check("sciaps: no invented uncertainty or settings",
      r['errors'] == {} and all(r[k] is None for k in ('live_time', 'real_time', 'voltage', 'current', 'filter', 'atmosphere')))
row = geo.ElementalMeasurement(timestamp=__import__("datetime").datetime.now(), sample_id="s", instrument="SciAps",
                               live_time_sec=None, voltage_kv=None, current_ua=None).to_dict()
check("sciaps row leaves unknown blank", row['Voltage_kV'] == '' and row['Live_Time_s'] == '' and row['Current_uA'] == '')
check.finish()
