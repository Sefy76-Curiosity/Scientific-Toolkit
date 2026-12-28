"""Archaeology / geophysics / molecular drivers audited against their sources, on simulated ports.
The sources are named in each driver's docstring."""
import io
import json
import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hwpanel_helper import load_suite, Check

check = Check()
arch = load_suite("archaeology_archaeometry_unified_suite")
geo = load_suite("geophysics_unified_suite")
mol = load_suite("molecular_biology_unified_suite")


class Port:
    """Serial port: script(written bytes) gives the reply; `stream` is data the instrument sends by itself."""
    def __init__(self, script=None, stream=b""):
        self.script, self.stream, self.written, self.buf, self.is_open, self.timeout = script, stream, [], b"", True, 1
        self.pos = 0

    def write(self, b):
        self.written.append(bytes(b))
        self.buf = self.script(bytes(b)) if self.script else b""

    def reset_input_buffer(self):
        self.buf, self.pos = b"", 0

    def _take(self, end):
        if self.stream:
            out = self.stream[self.pos:end(self.stream, self.pos)]
            self.pos += len(out)
        else:
            out = self.buf[:end(self.buf, 0)]
            self.buf = self.buf[len(out):]
        return out

    def read(self, n=1):
        return self._take(lambda d, p: p + n)

    def read_until(self, term=b"\n"):
        return self._take(lambda d, p: d.find(term, p) + len(term) if d.find(term, p) >= 0 else len(d))

    def readline(self):
        return self.read_until(b"\n")

    def close(self):
        self.is_open = False


def use(mod, port):
    opened = []

    def make(*a, **k):
        port.is_open = True
        opened.append((a, k))
        return port
    mod.serial = types.SimpleNamespace(Serial=make, SerialException=OSError)
    return opened


# ---------------------------------------------------------------- removed drivers: refuse, open nothing, send nothing
port = Port()
opened = use(arch, port)
for d in (arch.RisoDa20Driver("COM1"), arch.LexsygDriver("COM1"), arch.SensysMXPDADriver("COM1"),
          arch.TrimbleSDRDriver(port="COM1"), arch.KonicaMinoltaCMDriver("COM1")):
    ok, msg = d.connect()
    name = type(d).__name__
    check(f"{name} refuses with the removal message", ok is False and msg == arch.REMOVED_MESSAGE and not d.connected)
    read = getattr(d, "measure", None) or d.read
    check(f"{name} returns no data", read() is None)
check("removed drivers never open a port", not opened and not port.written)
check("LEMI refuses", geo.MARTASMagnetometerDriver("lemi", "COM1").connect() == (False, geo.REMOVED_MESSAGE))

# ---------------------------------------------------------------- EM38-MK2: 19200, 'T' + info + 6 words + FF FF
import struct
frame = b"T\x02" + struct.pack(">6H", 0x8000 + 256, 0x8000, 0x8000 + 640, 0x8000, 160, 160) + b"\xff\xff"
port = Port(stream=b"\x10\x20" + frame * 3)
opened = use(geo, port)
d = geo.GeonicsEMDriver(port="COM2")
ok, _ = d.connect()
r = d.read_measurement()
check("EM38 opens at 19200 and sends nothing", ok and opened[0][1]["baudrate"] == 19200 and not port.written)
check("EM38 25.6 counts per mS/m, 1 m coil", r.conductivity_ms_m == 25.0 and r.coil_spacing_m == 1.0
      and r.conductivity_05m_ms_m == 10.0 and r.inphase_ppm is None)
use(geo, Port(stream=b"1.0,2.0,3.0\r\n"))
check("EM38: other data is not a connection", geo.GeonicsEMDriver(port="COM2").connect()[0] is False)

# ---------------------------------------------------------------- GNSS (pynmea2 field names)
try:
    import pynmea2  # noqa: F401
except ImportError:
    class GGA:                      # attribute names of pynmea2/types/talker.py
        latitude, longitude, altitude, num_sats, horizontal_dil, gps_qual = 32.5, 34.8, 20.5, "12", "0.8", 4

    class RMC:
        pass
    sys.modules["pynmea2"] = types.SimpleNamespace(GGA=GGA, RMC=RMC, parse=lambda line: GGA())
body = "GPGGA,120000.00,3230.0000,N,03448.0000,E,4,12,0.8,20.5,M,18.0,M,,"
cs = 0
for ch in body:
    cs ^= ord(ch)
line = f"${body}*{cs:02X}\r\n".encode()
use(geo, Port(stream=line * 3))
g = geo.GNSSDriver(port="COM3")
ok, _ = g.connect()
p = g.get_position()
check("GNSS GGA: horizontal_dil -> hdop, satellites is a number",
      ok and p.hdop == 0.8 and p.satellites == 12 and p.fix_type == "RTK" and abs(p.latitude - 32.5) < 1e-9)
g.serial.stream = b""
check("GNSS silence gives no position (not the old one)", g.get_position() is None)
use(geo, Port())
check("GNSS silent port is not connected", geo.GNSSDriver(port="COM3").connect()[0] is False)

# ---------------------------------------------------------------- Campbell web API
reply = {"head": {"fields": [{"name": "AirTC"}, {"name": "humidity_pct"}, {"name": "BattV"}]},
         "data": [{"time": "2026-08-06T13:44:00", "no": 12, "vals": [21.5, "NAN", 12.1]}]}
asked = []


def urlopen(request, timeout=None):
    asked.append((request.full_url, request.get_header("Authorization")))
    return io.BytesIO(json.dumps(reply).encode())


real_urlopen = geo.urllib.request.urlopen
geo.urllib.request.urlopen = urlopen
c = geo.CampbellCRDriver(port="user:pw@192.168.66.1/Table1?temperature_c=AirTC")
ok, _ = c.connect()
r = c.get_data()
check("Campbell DataQuery request with Basic auth", ok and asked[0] == (
    "http://192.168.66.1/?command=DataQuery&uri=dl:Table1&mode=most-recent&p1=1&format=json", "Basic dXNlcjpwdw=="))
check("Campbell mapped field read, NAN left empty", r.temperature_c == 21.5 and r.humidity_pct is None)
c = geo.CampbellCRDriver(port="192.168.66.1")
c.connect()
reply["data"][0]["vals"] = [21.5, "NAN", 12.1]
check("Campbell default table is Public", "uri=dl:Public&" in asked[-1][0])
check("Campbell: no mapped field gives no data and names the fields", c.get_data() is None and "AirTC" in c.last_error)
check("Campbell: a serial port name is refused", geo.CampbellCRDriver(port="COM5").connect()[0] is False)
geo.urllib.request.urlopen = real_urlopen

# ---------------------------------------------------------------- magnetometers (listen only)
port = Port(stream=b"$ 54369.127,1234\r\n" * 3)
opened = use(geo, port)
m = geo.MARTASMagnetometerDriver("geometrics", "COM4")
ok, _ = m.connect()
check("G-823A 9600, manual's line", ok and opened[0][1]["baudrate"] == 9600
      and m.read_measurement().total_field_nt == 54369.127 and not port.written)
port.stream = b"$100078.835,3329,0004\r\n"
check("G-823A above 100000 nT", m.read_measurement().total_field_nt == 100078.835)
for text, value in ((b"125010.0 57756.28 99\r\n", 57756.28),
                    (b"122136.0 00000N 0000100E 57034.56 56977.87 99\r\n", 57034.56)):
    opened = use(geo, Port(stream=text * 2))
    m = geo.MARTASMagnetometerDriver("gem", "COM4")
    ok, _ = m.connect()
    check(f"GSM-19 Appendix B line {value}", ok and opened[0][1]["baudrate"] == 19200
          and m.read_measurement().total_field_nt == value)
use(geo, Port(stream=b"noise 123\r\n"))
check("magnetometer: unknown lines are not a connection", geo.MARTASMagnetometerDriver("gem", "COM4").connect()[0] is False)


# ---------------------------------------------------------------- Leica total station (GeoCOM)
def leica(req):
    if b"2082" in req:
        return b"%R1P,0,0:0,1000.5,2000.25,55.125,1,1000.5,2000.25,55.125,1\r\n"
    return b"%R1P,0,0:0\r\n"


port = Port(leica)
use(geo, port)
t = geo.OpenADMSTotalStationDriver("serial", port="COM5")
ok, _ = t.connect()
p = t.read_position()
row = p.to_dict()
check("GeoCOM commands", ok and port.written == [b"\n%R1Q,0:\r\n", b"\n%R1Q,2008:1,1\r\n", b"\n%R1Q,2082:5000,1\r\n"])
check("GeoCOM E,N,H stay local coordinates", row["Easting_m"] == 1000.5 and row["Northing_m"] == 2000.25
      and row["Altitude_m"] == 55.125 and row["Latitude"] is None)
port.script = lambda req: b"%R1P,0,0:1285\r\n"
check("GeoCOM error code gives no position", t.read_position() is None and "1285" in t.last_error)
check("total station TCP needs a port",
      geo.OpenADMSTotalStationDriver("tcp", host="192.168.1.9").connect()[0] is False)


# ---------------------------------------------------------------- Agrowtek ADi: pumps counted from the registers
def adi(req):
    addr, fn, reg, val = struct.unpack(">BBHH", req[:6])
    crc = mol.AgrowtekDriver._crc
    if reg == 19:
        body = bytes([addr, fn, 8]) + b"ADi\x00\x00\x00\x00\x00"
    elif 100 <= reg < 105:
        body = bytes([addr, fn, 2, 0, 0])
    elif reg == 0:
        body = bytes([addr, fn, 2, 0, 1])
    else:
        body = bytes([addr, fn | 0x80, 2])
    return body + crc(body)


port = Port(adi)
port.baudrate = None
opened = use(mol, port)
a = mol.AgrowtekDriver(port="COM6")
ok, _ = a.connect()
check("Agrowtek ADi with 5 speed registers", ok and a.num_pumps == 5)
a.disconnect()
use(mol, Port(lambda req: b""))
opened = use(mol, Port(lambda req: b""))
mol.AgrowtekDriver(port="COM6").connect()
check("Agrowtek tries LX1 115200 then LX2 19200", [k["baudrate"] for _, k in opened] == [115200, 19200])

# ---------------------------------------------------------------- ASI HALT during a move, Sutter status
s = mol.ASIStageDriver(port="COM7")
s.connected, s.serial = True, Port(lambda req: b":N-21\r\n")
check("ASI :N-21 means the move was halted", s.stop() is True)
s.serial = Port(lambda req: b":N-1\r\n")
check("ASI other errors still fail", s.stop() is False)

w = mol.SutterFilterWheelDriver(port="COM8")
w.connected, w.model = True, "Lambda 10-3"
w.serial = Port(lambda req: bytes([204, 0x33, 0xB5, 252, 0x37, 172, 188]) + b"\r")
positions = []
for wheel in "ABC":
    w.wheel = wheel
    positions.append(w.get_position())
check("Sutter 10-3 status: wheels A, B, C", positions == [4, 6, 8] and w.serial.written[0] == bytes([204]))
w.model = "Lambda (type not reported; 10-2 compatible)"
check("Sutter: no position claimed for other controllers", w.get_position() is None)

# ---------------------------------------------------------------- PyMMCore (MMCore method names)
calls = []


class Core:
    def loadSystemConfiguration(self, f): calls.append(("load", f))
    def getLoadedDevicesOfType(self, t): return (t + "1",)
    def setState(self, *a): calls.append(("setState",) + a)
    def getState(self, label): return 3
    def getXYStageDevice(self): return "XY"
    def getFocusDevice(self): return "Z"
    def stop(self, label): calls.append(("stop", label))


sys.modules["pymmcore_plus"] = types.SimpleNamespace(DeviceType=types.SimpleNamespace(
    Camera="cam", XYStage="xy", Stage="z", Shutter="sh", State="state"))
mol.HAS_PYMMCORE, mol.CMMCorePlus = True, Core
mm = mol.PyMMCoreDriver(config_file="my.cfg")
ok, _ = mm.connect()
check("pymmcore: devices by type", ok and mm.filter_model == "state1" and mm.stage_model == "xy1")
check("pymmcore: a filter wheel is a state device", mm.set_filter_position(2) and calls[-1] == ("setState", "state1", 2)
      and mm.get_filter_position() == 3)
mm.stop_stage()
check("pymmcore: stop names each stage", calls[-2:] == [("stop", "XY"), ("stop", "Z")])
check("pymmcore: a configuration file is required", mol.PyMMCoreDriver().connect()[0] is False)

check.finish()
