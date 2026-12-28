"""Round 2 ("auto"): fake-port / fake-library checks of the drivers rebuilt from published sources.

Nothing here was run on real hardware. The expected bytes follow the source cited above each driver.
Run: xvfb-run -a /tmp/tkenv/bin/python tests/test_hw2_auto.py   (exit status 1 on any failure)
"""
import datetime as dt
import enum
import os
import struct
import sys
import types

sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from hwpanel_helper import load_suite

mol = load_suite("molecular_biology_unified_suite")
cl = load_suite("clinical_molecular_diagnostics_suite")
bad = []


def check(name, cond):
    print(("OK   " if cond else "FAIL ") + name)
    if not cond:
        bad.append(name)


class Port:
    """pyserial-like; script(written bytes) -> reply bytes."""
    made = []
    script = staticmethod(lambda b: b"")

    def __init__(self, port=None, baudrate=9600, **kw):
        self.port, self.baudrate, self.kw = port, baudrate, kw
        self.written, self.rx, self.is_open, self.timeout = [], bytearray(), True, kw.get("timeout")
        Port.made.append(self)

    def write(self, data):
        self.written.append(bytes(data))
        self.rx += Port.script(bytes(data))
        return len(data)

    def read(self, n=1):
        out, self.rx = bytes(self.rx[:n]), self.rx[n:]
        return out

    def read_until(self, expected=b"\n", size=None):
        i = self.rx.find(expected)
        n = len(self.rx) if i < 0 else i + len(expected)
        out, self.rx = bytes(self.rx[:n]), self.rx[n:]
        return out

    def readline(self):
        return self.read_until(b"\n")

    def reset_input_buffer(self):
        self.rx = bytearray()

    def flush(self):
        pass

    def close(self):
        self.is_open = False


def use(module, script):
    Port.made, Port.script = [], staticmethod(script)
    module.serial = types.SimpleNamespace(Serial=Port)


mol.DEPS["pyserial"] = True
silent = lambda b: b""

# ---------------------------------------------------------------- silent port: nothing connects
for name in ["MasterflexDriver", "AgrowtekDriver", "MarzhauserStageDriver", "SutterFilterWheelDriver",
             "LudlFilterWheelDriver"]:
    use(mol, silent)
    d = getattr(mol, name)(port="X")
    ok, msg = d.connect()
    check(f"{name}: silent port -> not connected", not ok and not d.connected)

# ---------------------------------------------------------------- Masterflex
use(mol, lambda b: b"?\r" if b == b"\x05" else b"")
d = mol.MasterflexDriver(port="X"); ok, _ = d.connect(); p = Port.made[0]
check("masterflex: 4800 7O1 and ENQ / P02", ok and (p.baudrate, p.kw["bytesize"], p.kw["parity"]) == (4800, 7, "O")
      and p.written == [b"\x05", b"\x05P02\r"])
d.set_speed_rpm(100); d.start(); d.set_direction(False); d.start(); d.stop(); d.ml_per_rev = 0.5; d.dispense_volume(2)
check("masterflex: command frames", p.written[2:] == [b"\x02P02S+100G0\r", b"\x02P02S-100G0\r",
                                                       b"\x02P02H\r", b"\x02P02V4.0G\r"])

# ---------------------------------------------------------------- Agrowtek (Modbus RTU)
crc = mol.AgrowtekDriver._crc
check("agrowtek: CRC matches the manual's example frame", crc(bytes.fromhex("010300640004")) == bytes.fromhex("05d6"))


def modbus(req):
    addr, fn, reg, val = struct.unpack(">BBHH", req[:6])
    if fn == 6:
        return req
    data = b"AD4\x00\x00\x00\x00\x00"[:2 * val] if reg == 19 else b"\x00\x00" * val
    body = bytes([addr, fn, len(data)]) + data
    return body + crc(body)


use(mol, modbus)
d = mol.AgrowtekDriver(port="X@5"); ok, msg = d.connect(); p = Port.made[0]
check("agrowtek: 115200 8N1, pump count from model", ok and d.num_pumps == 4 and p.baudrate == 115200
      and p.kw["parity"] == "N" and p.written[0][:6] == bytes([5, 3, 0, 19, 0, 4]))
d.set_pump_speed(2, 40); n = len(p.written); ok = d.start_pump(2)
check("agrowtek: start writes register 101", ok and p.written[n][:6] == bytes([5, 6, 0, 101, 0, 40]))
Port.script = staticmethod(silent)
check("agrowtek: no echo -> failure", not d.stop_pump(2) and d.last_error)
d.disconnect()

# ---------------------------------------------------------------- Marzhauser TANGO
pos = {b"?version\r": b"TANGO PCI-E\r", b"?det\r": b"3\r", b"?pos z\r": b"5.0\r", b"?pos\r": b"1.5 2.5\r",
       b"?err\r": b"0\r"}
use(mol, lambda b: pos.get(b, b""))
d = mol.MarzhauserStageDriver(port="X"); ok, _ = d.connect(); p = Port.made[-1]
ok2 = d.move_absolute(10, 20)
check("tango: connect, move, ?err", ok and ok2 and b"!autostatus 0\r" in p.written and b"!moa 10 20\r" in p.written)
check("tango: position", d.get_position() == {"X": 1.5, "Y": 2.5, "Z": 5.0})
pos[b"?err\r"] = b"7\r"
check("tango: error code -> move fails", not d.move_relative(1, 1) and "7" in d.last_error)
pos[b"?pos\r"] = b""
check("tango: no reply -> no position", d.get_position() is None)


# ---------------------------------------------------------------- Sutter Lambda
def sutter(b):
    if b == bytes([238]):
        return b
    if b == bytes([253]):
        return b + b"10-3WA\r"
    return b + b"\r"


use(mol, sutter)
d = mol.SutterFilterWheelDriver(port="X"); ok, _ = d.connect(); p = Port.made[0]
ok2 = d.set_position(4)
check("sutter: go online, type, move byte speed*16+pos", ok and ok2 and p.written[-1] == bytes([3 * 16 + 3]))
d.shutter_open(); check("sutter: shutter open 170", p.written[-1] == bytes([170]))
Port.script = staticmethod(silent)
check("sutter: no echo -> failure", not d.set_position(2) and d.last_error)

# ---------------------------------------------------------------- Ludl
ludl = {b"VER\r": b":A Version 6\n", b"STATUS S\r": b"N"}
use(mol, lambda b: ludl.get(b, b":A \n"))
d = mol.LudlFilterWheelDriver(port="X"); ok, _ = d.connect(); p = Port.made[0]
check("ludl: 9600 8N2", ok and p.baudrate == 9600 and p.kw["stopbits"] == 2)
check("ludl: rotate + status", d.set_filter(10) and b"Rotat S1 M 0\r" in p.written)
Port.script = staticmethod(lambda b: b":N -1\n")
check("ludl: :N -> failure", not d.shutter_open())

# ---------------------------------------------------------------- Brooks PreciseFlex
import socket as _socket


class Sock:
    replies = {}
    sent = []

    def __init__(self, *a):
        self.buf = b""

    def settimeout(self, t):
        pass

    def connect(self, addr):
        Sock.addr = addr

    def sendall(self, data):
        Sock.sent.append(data)
        self.buf += Sock.replies.get(data.decode().strip(), b"0 \n")

    def recv(self, n):
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def close(self):
        pass


real_socket = _socket.socket
_socket.socket = Sock
Sock.replies = {"wherec": b"0 1 2 3 4 5 6 1\n", "state": b"0 1\n"}
d = mol.BrooksPreciseFlexDriver(ip="h"); ok, _ = d.connect()
check("brooks: port 10100, connect only sets mode 0", ok and Sock.addr == ("h", 10100) and Sock.sent == [b"mode 0\n"])
ok = d.move_to(10, 20, 30)
check("brooks: powers, reads pose, moves", ok and b"hp 1 20\n" in Sock.sent and b"attach 1\n" in Sock.sent
      and b"moveC 1 10 20 30 4.0 5.0 6.0 4097\n" in Sock.sent)
Sock.replies["wherec"] = b"-1009 no\n"
check("brooks: error code -> no position", d.get_position() is None and d.last_error)
Sock.replies["mode 0"] = b""
d = mol.BrooksPreciseFlexDriver(ip="h")
check("brooks: no reply -> not connected", not d.connect()[0] and not d.connected)
_socket.socket = real_socket

# ---------------------------------------------------------------- VSpin through a fake pylabrobot
log = []


class VSpin:
    def __init__(self, name, device_id):
        log.append(("new", device_id))

    async def setup(self): log.append("setup")
    async def stop(self): log.append("stop")
    async def spin(self, g, duration): log.append(("spin", round(g), duration))
    async def request_door_open(self): return False
    async def request_tachometer(self): raise OSError("usb gone")


for n in ["pylabrobot", "pylabrobot.agilent"]:
    sys.modules[n] = types.ModuleType(n)
m = types.ModuleType("pylabrobot.agilent.vspin"); m.VSpin, m.Access2Driver = VSpin, object
sys.modules[m.__name__] = m
d = mol.AgilentVSpinDriver(port="ID1"); ok, _ = d.connect()
d.set_speed(2000); d.set_time(30); ok2 = d.start()
check("vspin: setup then spin in g", ok and ok2 and log[:2] == [("new", "ID1"), "setup"] and ("spin", 447, 30) in log)
check("vspin: read failure -> no status", d.get_status() == {} and "usb gone" in d.last_error)
d.disconnect()
for n in ["pylabrobot", "pylabrobot.agilent", "pylabrobot.agilent.vspin"]:
    sys.modules.pop(n, None)

# ---------------------------------------------------------------- Opentrons HTTP
calls = []
state = {"status": "succeeded"}


class Resp:
    def __init__(self, body, code=200):
        self.status_code, self._b, self.text = code, body, str(body)

    def json(self):
        return self._b


def req(method):
    def f(url, **kw):
        calls.append((method, url.split(":31950")[1], kw.get("json")))
        path = calls[-1][1]
        if path == "/health":
            return Resp({"robot_model": "OT-2 Standard", "api_version": "8"})
        if path == "/maintenance_runs":
            return Resp({"data": {"id": "R1"}}, 201)
        if path == "/instruments":
            return Resp({"data": [{"instrumentType": "pipette", "ok": True, "mount": "left",
                                   "instrumentName": "p300_single_gen2"}]})
        cmd = (kw.get("json") or {}).get("data", {}).get("commandType")
        result = {"loadPipette": {"pipetteId": "P"}, "loadLabware": {"labwareId": "L"}}.get(cmd, {})
        return Resp({"data": {"status": state["status"], "result": result}}, 201)
    return f


real_requests = sys.modules.get("requests")
sys.modules["requests"] = types.SimpleNamespace(get=req("get"), post=req("post"), delete=req("delete"))
d = mol.OpentronsDriver(host="h", simulate=False); ok, _ = d.connect()
check("opentrons: health then maintenance run", ok and d.run_id == "R1")
check("opentrons: no flow rate -> no aspirate", not d.aspirate(10, "1:plate:A1") and "flow rate" in d.last_error)
d.flow_rate = 50; ok = d.aspirate(10, "1:plate:A1")
sent = calls[-1][2]["data"]
check("opentrons: aspirate command", ok and sent["commandType"] == "aspirate" and sent["params"] ==
      {"pipetteId": "P", "labwareId": "L", "wellName": "A1", "volume": 10.0, "flowRate": 50.0})
state["status"] = "failed"
check("opentrons: failed command -> False", not d.home() and d.last_error)
d.disconnect(); check("opentrons: run deleted", calls[-1][:2] == ("delete", "/maintenance_runs/R1"))
if real_requests is not None:
    sys.modules["requests"] = real_requests

# ---------------------------------------------------------------- Contec CMS50D+/E/F
cl.HAS_SERIAL = True


def packet(pulse, spo2, wave=10):
    return bytes([0x80, wave, 0x40 if pulse & 0x80 else 0, pulse & 0x7f, spo2])


use(cl, lambda b: packet(72, 98) * 4 if b == b"\xf6\xf6\xf6" else b"")
real_reset = Port.reset_input_buffer
Port.reset_input_buffer = lambda self: None          # the fake answers before the reset
d = cl.ContecOximeter(port="X"); ok, _ = d.connect(); p = Port.made[0]
check("contec: 19200 8O1, F6 F6 F6", ok and (p.baudrate, p.kw["parity"]) == (19200, "O")
      and p.written[0] == b"\xf6\xf6\xf6")
p.rx = bytearray(b"\x01\x02" + packet(200, 97) + packet(0, 127))
chunks = [p.read(100)]


def read_once(n=1):
    if chunks:
        return chunks.pop()
    d.running = False
    return b""


p.read = read_once; d.running = True; d._stream_worker()
r = d.get_latest()
check("contec: pulse high bit, invalid packet skipped", d.data_queue.qsize() == 1 and r.heart_rate == 200 and r.spo2 == 97)
r.timestamp -= dt.timedelta(seconds=10)
check("contec: stale reading not reported", d.get_latest() is None)
Port.reset_input_buffer = real_reset
use(cl, silent)
d = cl.ContecOximeter(port="X"); ok, _ = d.connect()
check("contec: silent port -> not connected", not ok and not d.connected)
use(cl, silent)
ok, msg = cl.ChoiceMMedOximeter(port="X").connect()
check("choicemmed: still refuses, opens nothing", not ok and not Port.made)

# ---------------------------------------------------------------- glucose meters through a fake glucometerutils
for n in ["glucometerutils", "glucometerutils.support", "glucometerutils.drivers"]:
    for k in [n]:
        sys.modules[k] = types.ModuleType(k)


class Unit(enum.Enum):
    MG_DL = "mg/dL"


class GlucoseReading:
    def __init__(self, t, v):
        self.timestamp, self.value = t, v


class Ketone:
    timestamp = dt.datetime(2026, 1, 1)


world = {"open": True, "answer": True, "pids": []}


class HidSession:
    def __init__(self, ids, path, timeout_ms=0):
        world["pids"].append(ids[1])
        if not world["open"] or ids[1] != 0x7350:
            raise OSError("no device")


class Contour:
    def __init__(self, path): raise AssertionError("fixed product id must not be used")

    def get_meter_info(self):
        if not world["answer"]:
            raise IndexError("no data")
        return types.SimpleNamespace(serial_number="S1")

    def _get_multirecord(self):
        return [{"value": "101", "unit": "mg/dL", "datetime": "202601020304"},
                {"value": "90", "unit": "mg/dL", "datetime": "202501020304"}]


class Libre:
    def __init__(self, path):
        if not world["open"]:
            raise OSError("no device")

    def connect(self): pass
    def get_serial_number(self): return "L1" if world["answer"] else ""
    def get_readings(self):
        return [GlucoseReading(dt.datetime(2026, 1, 2), 111), Ketone(), GlucoseReading(dt.datetime(2026, 1, 1), 95)]


for name, attrs in [("glucometerutils.common", {"GlucoseReading": GlucoseReading}),
                    ("glucometerutils.support.hiddevice", {"HidSession": HidSession}),
                    ("glucometerutils.drivers.contourusb", {"Device": Contour}),
                    ("glucometerutils.drivers.fslibre", {"Device": Libre})]:
    mm = types.ModuleType(name); mm.__dict__.update(attrs); sys.modules[name] = mm
    parent, _, leaf = name.rpartition(".")
    setattr(sys.modules[parent], leaf, mm)

d = cl.ContourNextGlucometer(); ok, msg = d.connect(); r = d.read_glucose()
check("contour: tries product ids, reads newest with meter date", ok and world["pids"] == [0x6002, 0x7350]
      and r.result_value == 101 and r.unit == "mg/dL" and r.timestamp == dt.datetime(2026, 1, 2, 3, 4))
world["answer"] = False
check("contour: no answer -> not connected", not cl.ContourNextGlucometer().connect()[0])
world["answer"], world["open"] = True, False
check("contour: no device -> not connected", not cl.ContourNextGlucometer().connect()[0])
world["open"] = True
d = cl.FreestyleLibreReader(); ok, _ = d.connect(); rs = d.read_sensor()
check("libre: glucose only, oldest first", ok and [x.result_value for x in rs] == [95, 111] and rs[0].unit == "mg/dL")
world["answer"] = False
check("libre: no serial number -> not connected", not cl.FreestyleLibreReader().connect()[0])
d.device.get_readings = lambda: (_ for _ in ()).throw(OSError("unplugged"))
check("libre: read failure -> no readings", d.read_sensor() == [] and "unplugged" in d.last_error)

print("ALL OK" if not bad else f"FAILED: {bad}")
sys.exit(1 if bad else 0)
