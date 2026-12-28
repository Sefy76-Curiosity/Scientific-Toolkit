"""Fake-port checks for the field suites' drivers (no hardware)."""
import sys, os, types, time
from unittest.mock import MagicMock
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from hwpanel_helper import load_suite
bad = []
def check(n, c):
    print(("OK   " if c else "FAIL ") + n)
    if not c: bad.append(n)

class Port:
    """replies: bytes written -> bytes queued for reading."""
    def __init__(self, replies=None, stream=b"", **kw):
        self.replies, self.buf, self.sent, self.kw = replies or {}, bytearray(stream), [], kw
    def write(self, b):
        self.sent.append(bytes(b)); self.buf.extend(self.replies.get(bytes(b), b""))
    def read_until(self, end=b"\n"):
        i = self.buf.find(end)
        n = len(self.buf) if i < 0 else i + len(end)
        out = bytes(self.buf[:n]); del self.buf[:n]; return out
    def readline(self): return self.read_until(b"\n")
    def read(self, n=1):
        out = bytes(self.buf[:n]); del self.buf[:n]; return out
    @property
    def in_waiting(self): return len(self.buf)
    def reset_input_buffer(self): pass
    def close(self): pass
    is_open = True

def serial_mod(made, replies=None, stream=b""):
    def Serial(*a, **kw):
        made.append(Port(replies, stream, **kw)); return made[-1]
    return types.SimpleNamespace(Serial=Serial)

# ---- Versa Star Pro (manual's examples)
sol = load_suite("solution_chemistry_unified_suite")
made = []
sol.serial = serial_mod(made, {b"SYSTEM\r": b"Versa Star Pro, V11702, 11.20\r\n>",
                               b"GETUSERINFO\r": b">",
    b"GETMEAS\r": b"Versa Star Pro, V11702, 11.20, 29-03-18, 3:50:53 PM, Ch-1, SENSOR-01, 1, ADMIN, VA12345, "
                  b"pH, 7.000, pH, 0.0, mV, 25.0, C (MAN), 100.0, %, M101\r\n>"})
sol.SERIAL_OK = True
d = sol.InstrumentFactory.create_driver("VersaStar", "p")
ok, msg = d.connect()
check("VersaStar connects on SYSTEM reply", ok and made[0].sent == [b"SYSTEM\r", b"GETUSERINFO\r"])
check("VersaStar pH example", d.read() == {"pH": 7.0, "Temp_C": 25.0} and made[0].sent[-1] == b"GETMEAS\r")
r = d.parse("Versa Star Pro, V1, 11.20, d, t, Ch-4, S, 1, A, M, DO, 102.0, %, 8.59, mg/L, 1331.38, nA, 24.5, C (ATC)")
check("Versa DO takes the mg/L pair", r["DO_mgL"] == 8.59 and r["Temp_C"] == 24.5)
r = d.parse("Versa Star Pro, V1, 11.20, d, t, Ch-2, S, 1, A, M, ISE, F-, 1.00, ppm, 0.0, mV, 25.0, C (MAN)")
check("Versa ISE: temperature only", r == {"Temp_C": 25.0})
r = d.parse("Orion Star A214, K1, 1.0, u, date, s, CH-1, pH, 7.01, pH, 0.0, mV, 25.0, C(ATC)")
check("Star A CSV still parsed", r == {"pH": 7.01, "Temp_C": 25.0})
sol.serial = serial_mod([], {})
check("VersaStar silent port fails", sol.InstrumentFactory.create_driver("VersaStar", "p").connect()[0] is False)

# ---- Bartington MS2 (OM0408) and SM-30
phy = load_suite("physical_properties_unified_suite")
phy.DEPS["pyserial"] = True
made = []
phy.serial = serial_mod(made, {b"M\r": b"+0123\r"})
d = phy.BartingtonMS2Driver("p"); ok, _ = d.connect()
check("MS2 connects on a real reading", ok and made[0].sent == [b"M\r"] and made[0].kw["stopbits"] == 2)
check("MS2 read", d.read() == {"k": 123.0, "instrument": "Bartington"})
made[0].replies = {b"M\r": b"-0007\r"}; check("MS2 negative", d.read()["k"] == -7.0)
made[0].replies = {}; check("MS2 no reply -> None", d.read() is None)
phy.serial = serial_mod([], {})
check("MS2 silent port fails", phy.BartingtonMS2Driver("p").connect()[0] is False)
made = []
phy.serial = serial_mod(made, {b"v": b"SM30 1.0\n"})
d = phy.ZHInstrumentsDriver("p"); ok, _ = d.connect()
check("SM-30 version handshake, DTR/RTS", ok and made[0].sent == [b"v"] and made[0].dtr is True and made[0].rts is False)
made[0].buf.extend(b"M-000.256\n")
check("SM-30 manual example (x1e-3 SI -> 1e-5 SI)", abs(d.read()["k"] + 25.6) < 1e-9)
made[0].buf.extend(b"M000.006 ...... M-000.002\n")
check("SM-30 drift mode takes final value", abs(d.read()["k"] + 0.2) < 1e-9)
d.READ_WAIT = 0.05
check("SM-30 nothing sent -> None", d.read() is None)
phy.serial = serial_mod([], {})
check("SM-30 silent port fails", phy.ZHInstrumentsDriver("p").connect()[0] is False)

# ---- physics
ph = load_suite("physics_test_and_measurement_suite")
class Res:
    def __init__(self, pre): self.sent, self.pre = [], pre
    def write(self, c): self.sent.append(c)
    def query(self, c): self.sent.append(c); return self.pre
    def query_binary_values(self, c, **kw): self.sent.append((c, kw["datatype"])); return [130, 140]
r = Res("0,0,2,1,1e-6,-3e-3,0,0.04,0,122")
w = ph.RigolDS1000ZWrapper(r); w.connected = True
x, y = w.get_waveform(channel=1)
check("Rigol scaling", abs(y[0] - 0.32) < 1e-9 and abs(x[1] - (-3e-3 + 1e-6)) < 1e-12 and (":WAV:DATA?", "B") in r.sent)
w = ph.RigolDS1000ZWrapper(Res("bad")); w.connected = True
check("Rigol short preamble -> no data", w.get_waveform() == (None, None))
r = Res(""); g = ph.RigolDG800Wrapper(r); g.connected = True
g.set_waveform(1, "SIN", 1000, 1, 0)
check("DG800 APPL bytes", r.sent == [":SOUR1:APPL:SIN 1000.000000,1.000000,0.000000,0.000000", ":OUTP1 ON"])

# ---- meteorology
met = load_suite("meteorology_environmental_unified_suite")
made = []
pk = b"\xf2\xf2" + bytes.fromhex("b50b0100d7002e0afd02cd") + b"\xf2\xf2" + bytes.fromhex("b40927e927e90302e0") \
     + b"\xf2\xf2" + bytes.fromhex("b20b000000000002 7f013e".replace(" ", ""))
fake = serial_mod(made, {b"\xd1\x00": pk})
sys.modules["serial"], saved = fake, sys.modules.get("serial")
s = met.OregonScientificDriver("p", "Oregon Scientific WMR89"); ok, _ = s.connect()
m = s.read_live_data()
check("WMR89 request and baud", ok and made[0].sent[0] == b"\xd1\x00" and made[0].kw["bytesize"] == 8)
check("WMR89 decode", m.temperature_c == 21.5 and m.relative_humidity_pct == 46
      and abs(m.pressure_hpa - 1021.7) < 1e-9 and m.wind_direction_deg == 45.0)
sys.modules["serial"] = serial_mod([], {})
met.time = types.SimpleNamespace(time=iter(range(0, 10000, 5)).__next__, sleep=lambda s: None)
check("WMR89 silent port fails", met.OregonScientificDriver("p", "Oregon Scientific WMR89").connect()[0] is False)
met.time = time
if saved: sys.modules["serial"] = saved

def w200(kind, body):
    p = bytes([kind, len(body) + 4]) + body
    return p + (sum(p) & 0xFFFF).to_bytes(2, "little")
temp = w200(0xD7, bytes(5) + bytes([0x01, 0xD7, 0x00, 46, 0x5A, 0, 0]))
stream = b"\xd1" + temp
reports = [bytes([len(stream[i:i+7])]) + stream[i:i+7].ljust(7, b"\0") for i in range(0, len(stream), 7)]
usb = types.ModuleType("usb"); usb.core = types.ModuleType("usb.core"); usb.util = MagicMock()
dev = MagicMock(); dev.is_kernel_driver_active.return_value = False
dev.read.side_effect = reports
usb.core.find = lambda **kw: dev
sys.modules.update({"usb": usb, "usb.core": usb.core, "usb.util": usb.util})
met.time = types.SimpleNamespace(time=time.time, sleep=lambda s: None)
s = met.OregonScientificDriver(model="Oregon Scientific WMR200"); ok, _ = s.connect()
sent = [c[0][4] for c in dev.ctrl_transfer.call_args_list]
check("WMR200 reset + heartbeat", sent[:2] == [bytes([0x20, 0, 8, 1, 0, 0, 0, 0]), bytes([1, 0xD0, 0, 0, 0, 0, 0, 0])])
check("WMR200 temperature packet", ok and s.sensor_data["temperature"][1] == 21.5 and s.sensor_data["humidity"][1] == 46)
s.buffer = bytearray(temp[:-1] + b"\xee")
check("WMR200 bad checksum rejected", s._take_wmr200_packets() is False)
met.time = time

# Davis via a fake weewx
class Vantage:
    hardware_name = "Vantage Pro2"; kw = None; packets = [{"outTemp": 212.0, "outHumidity": 50, "barometer": 30.0,
                                                          "windSpeed": 10, "windDir": 90, "dayRain": 1.0}]
    def __init__(self, **kw): Vantage.kw = kw
    def genDavisLoopPackets(self, n): yield from self.packets
    def closePort(self): pass
for name in ("weewx", "weewx.drivers", "weewx.drivers.vantage"):
    sys.modules[name] = types.ModuleType(name)
sys.modules["weewx.drivers.vantage"].Vantage = Vantage
s = met.DavisWeatherStationDriver("COM3", "Davis Vantage Pro2"); ok, _ = s.connect(); m = s.read_live_data()
check("Davis via weewx", ok and Vantage.kw == {"max_tries": 2, "type": "serial", "port": "COM3"}
      and abs(m.temperature_c - 100) < 1e-9 and abs(m.rainfall_mm - 25.4) < 1e-9)
Vantage.packets = []
check("Davis without packet fails", met.DavisWeatherStationDriver("COM3").connect()[0] is False)

# Ambient REST
calls = []
def get(url, **kw):
    calls.append((url, kw["params"]))
    return types.SimpleNamespace(status_code=200, json=lambda: [{"macAddress": "AA", "info": {"name": "Home"},
        "lastData": {"dateutc": 1700000000000, "tempf": 32, "baromabsin": 29.0, "windspeedmph": 0}}])
met.requests = types.SimpleNamespace(get=get, RequestException=type("RE", (IOError,), {}))
s = met.AmbientWeatherDriver("k", "a"); ok, _ = s.connect(); m = s.read_live_data()
check("Ambient request", ok and calls[0] == ("https://rt.ambientweather.net/v1/devices", {"applicationKey": "a", "apiKey": "k"}))
check("Ambient units", m.temperature_c == 0 and abs(m.pressure_hpa - 982.0531) < 1e-3 and s.station_id == "AA")
met.requests.get = lambda url, **kw: types.SimpleNamespace(status_code=401)
ok, msg = met.AmbientWeatherDriver("SECRET", "a").connect()
check("Ambient 401 fails without leaking keys", not ok and "401" in msg and "SECRET" not in msg)

# ---- geophysics
geo = load_suite("geophysics_unified_suite")
made = []
geo.serial = serial_mod(made, {b"7": b"!8389608\r\n!8387608\r\n!8389608\r\n"})
v = geo.QuSpinZFMDriver("p").read_field_nt(seconds=0.05)
check("QuSpin: 1000 counts = 10 pT", len(v) == 3 and abs(v[0] - 0.01) < 1e-12 and made[0].sent == [b"7", b"8"])
geo.serial = serial_mod([], {})
check("QuSpin silent -> empty", geo.QuSpinZFMDriver("p").read_field_nt(seconds=0.05) == [])
import numpy as np
class Coord:
    def __init__(self, v): self.values = v
class Chunk:
    dims = ("time", "distance")
    t = np.array(["2026-01-01T00:00:00.000", "2026-01-01T00:00:00.010"], dtype="datetime64[ms]")
    values = np.array([[1, 2, 3], [4, 5, 6]])
    def __getitem__(self, k): return Coord(self.t if k == "time" else np.array([0.0, 5.0, 10.0]))
    def transpose(self, *a): return self
class Sub:
    def __init__(self, address, timeout=None): self.a = address
    def __next__(self): return Chunk()
    def close(self): pass
for name in ("xdas", "xdas.processing"):
    sys.modules[name] = types.ModuleType(name)
sys.modules["xdas.processing"].ZMQSubscriber = Sub
t = geo.WaveMethodsTab.read_xdas_packet("tcp://h:1")
check("Xdas packet -> middle channel trace", list(t.data) == [2, 5] and abs(t.sampling_rate - 100) < 1e-9)

print("FAILED: %s" % bad if bad else "all passed")
sys.exit(1 if bad else 0)
