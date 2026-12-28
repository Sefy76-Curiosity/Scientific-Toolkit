"""Physics T&M, solution chemistry and meteorology drivers against fake ports (no hardware)."""
import json
import os
import sys
import time
import types
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hwpanel_helper import load_suite

bad = []


def check(name, ok):
    print(("OK   " if ok else "FAIL ") + name)
    if not ok:
        bad.append(name)


def raises(fn):
    try:
        fn()
    except Exception:
        return True
    return False


# ============================ physics =========================================
ph = load_suite("physics_test_and_measurement_suite")


class Visa:
    def __init__(self, idn, replies=None):
        self.idn, self.replies, self.log = idn, replies or {}, []

    def open(self): pass
    def close(self): pass
    def write(self, c): self.log.append(c)

    def query(self, c):
        self.log.append(c)
        return self.idn if c == "*IDN?" else self.replies.get(c, "")


res = Visa("HEWLETT-PACKARD,E3631A,0,2.1-5.0-1.0",
           {"MEAS:VOLT?": "+1.20000000E+01", "MEAS:CURR?": "+5.00000000E-01",
            ":SYST:ERR?": '+0,"No error"'})
w = ph.create_instrument_wrapper(res)
check("E3631 recognised with an HP identification string", type(w).__name__ == "KeysightE3631Wrapper")
check("E3631 connect", w.connect()[0] and res.log[-1] == "SYST:REM")
res.log.clear()
w.set_current_limit(0.5, "2"); w.set_voltage(12, "P25V"); w.set_voltage(-5, "3")
w.output_on(); w.output_off()
check("E3631 exact commands, chosen output, no forced 1 A",
      res.log == ["INST:NSEL 2", "CURR 0.5", "INST:NSEL 2", "VOLT 12", "INST:NSEL 3", "VOLT -5", "OUTPut 1", "OUTPut 0"])
res.log.clear()
check("E3631 readback selects the output first", w.measure("2") == 12.0 and w.measure_current("2") == 0.5
      and res.log == ["INST:NSEL 2", "MEAS:VOLT?", "INST:NSEL 2", "MEAS:CURR?"])
res.replies.clear()
check("E3631 failed readback gives no value", raises(lambda: w.measure("1")))
res.log.clear()
check("E3631 bad channel / range sends nothing", raises(lambda: w.set_voltage(1, "4")) and raises(lambda: w.set_voltage(12, "1"))
      and raises(lambda: w.set_voltage(5, "N25V")) and res.log == [])
check("error queue terminates on '+0'", w.check_errors() == [])
res.replies[":SYST:ERR?"] = '-113,"Undefined header"'
check("error queue is bounded", len(w.check_errors()) == 20)
check("wrong device is not 'connected'", ph.KeysightE3631Wrapper(Visa("ACME,X1,0,1")).connect()[0] is False)


class Var:
    def __init__(self, v): self.v = v
    def get(self): return self.v
    def set(self, v): self.v = v


plug = ph.PhysicsTestMeasurementSuitePlugin.__new__(ph.PhysicsTestMeasurementSuitePlugin)
plug.ps_voltage_var, plug.ps_current_var, plug.ps_channel_var, plug.status_var = Var("3.3"), Var("0.2"), Var("2"), Var("")
plug._get_current_instrument = lambda: w
res.log.clear(); plug._ps_set()
check("power tab uses the selected E3631 channel", res.log == ["INST:NSEL 2", "CURR 0.2", "INST:NSEL 2", "VOLT 3.3"])

kres = Visa("KEITHLEY INSTRUMENTS INC.,MODEL 2400,123,C30",
            {":MEAS:VOLT?": "+1.5,+2.5E-1,+6.0,+1,+0", ":MEAS:CURR?": "+1.5,+2.5E-1,+6.0,+1,+0",
             ":MEAS:RES?": "+1.5,+2.5E-1,+1.0E+2,+1,+0"})
k = ph.create_instrument_wrapper(kres); k.connect(); kres.log.clear()
plug._get_current_instrument = lambda: k
plug.ps_voltage_var, plug.ps_current_var = Var("5"), Var("0.01")
plug._ps_set()
check("2400: compliance first, then voltage source",
      kres.log == [":SENS:CURR:PROT 0.01", ":SOURCE:FUNCTION VOLT", ":SOUR:VOLT 5.0"])
check("2400 reply elements", (k.measure_voltage(), k.measure_current(), k.measure_resistance()) == (1.5, 0.25, 100.0))
kres.replies.clear()
check("2400 empty reply gives no value", raises(k.measure_voltage))

dres = Visa("KEITHLEY INSTRUMENTS INC.,MODEL 2000,5,A19", {":READ?": "+1.23456E+00"})
d = ph.create_instrument_wrapper(dres); d.connect(); dres.log.clear()
d.configure_function("DCV"); v = d.read()
check("2000 wrapper: configure and read", type(d).__name__ == "Keithley2000Wrapper" and v == 1.23456
      and dres.log == [":CONF:VOLT:DC", ":READ?"])

# ============================ solution chemistry ==============================
so = load_suite("solution_chemistry_unified_suite")


class Ser:
    replies = {}

    def __init__(self, *a, **k):
        self.sent, self.last, self.kw, self.args = [], b"", k, a
        Ser.inst = self

    def reset_input_buffer(self): pass
    def write(self, b): self.sent.append(bytes(b)); self.last = bytes(b)
    def read_until(self, end=b">"): return self.replies.get(self.last, b"")
    def close(self): pass


so.serial = types.SimpleNamespace(Serial=Ser)
so.SERIAL_OK = True
# example lines from the Orion Star A210 manual, "Meter Measurement Data from GETMEAS Command"
PH = ("A211 pH, X01036, 3.04, ABCDE, 01/03/15 16:05:41, SAMPLE, CH-1, pH, 7.000, pH, 0.0, mV, 25.0, C, 98.1,%, M100, #1\r")
COND = ("A212 Cond, X01038, 3.04, ABCDE, 01/03/15 16:05:41, SAMPLE, CH-1, COND, 936.41, uS/cm, 1977.59, uS, 25.0, C, "
        "2.1,%/C, 25.0, C, 0.4750, /cm, M100, #1\r")
Ser.replies = {b"SYSTEM\r": b"A211, X01036, 3.04\r> ", b"SETCSV\r": b"> ", b"GETMEAS\r": (PH + "> ").encode()}
o = so.InstrumentFactory.create_driver("Star A214", "COM4")
check("Orion connect", o.connect()[0] and Ser.inst.sent == [b"SYSTEM\r", b"SETCSV\r"] and Ser.inst.args[:2] == ("COM4", 9600))
got = o.read()
check("Orion pH example", got == {"pH": 7.0, "Temp_C": 25.0} and Ser.inst.sent[-1] == b"GETMEAS\r")
check("Orion conductivity example", o.parse(COND) == {"EC_dS_m": 0.93641, "Temp_C": 25.0})
Ser.replies = {}
check("Orion silent after connect -> no data", o.read() is None)
o2 = so.InstrumentFactory.create_driver("Star A212", "COM4")
check("Orion silent port is not connected", o2.connect()[0] is False and not o2.connected)
Ser.inst = None
v_ = so.InstrumentFactory.create_driver("VersaStar", "COM4")
check("VersaStar silent port is not connected", v_.connect()[0] is False and not v_.connected)
Ser.inst = None
for model in ("HI5221", "HI98194", "HI98190", "HI98160", "HI98192", "HI98129"):
    h = so.InstrumentFactory.create_driver(model, "COM4")
    ok, msg = h.connect()
    check(f"Hanna {model}: nothing sent, no data", not ok and "not implemented" in msg and h.read() is None and Ser.inst is None)

# ============================ meteorology =====================================
me = load_suite("meteorology_environmental_unified_suite")
M = me.EnvironmentalMeasurement


class Sock:
    def __init__(self, chunks=()):
        self.chunks, self.sent, self.addr = list(chunks), b"", None

    def __enter__(self): return self
    def __exit__(self, *a): pass
    def settimeout(self, t): pass
    def setsockopt(self, *a): pass
    def bind(self, a): self.addr = a
    def connect(self, a): self.addr = a
    def sendall(self, b): self.sent += b
    def recv(self, n): return self.chunks.pop(0) if self.chunks else b""
    def close(self): pass

    def recvfrom(self, n):
        if self.chunks:
            return self.chunks.pop(0), ("10.0.0.2", 50222)
        time.sleep(0.01)
        raise me.socket.timeout()


real_socket = me.socket


def fake_net(sock):
    me.socket = types.SimpleNamespace(socket=lambda *a: sock, create_connection=lambda *a, **k: sock,
                                      timeout=real_socket.timeout, AF_INET=2, SOCK_STREAM=1, SOCK_DGRAM=2,
                                      SOL_SOCKET=1, SO_REUSEADDR=2)
    return sock


when = datetime(2026, 3, 24, 15, 5, tzinfo=timezone.utc).astimezone().replace(tzinfo=None)
meas = M(timestamp=when, station_id="s", temperature_c=12.0, relative_humidity_pct=100, wind_speed_ms=2.2352,
         wind_direction_deg=32, altimeter_hpa=1024.5)
used = []
me.socket = types.SimpleNamespace(socket=lambda *a: used.append(1))
check("CWOP refuses without a position (no network)", me.CWOPUploader("CW0003", "-1").upload(meas)[0] is False and not used)
check("CWOP refuses 0,0", me.CWOPUploader("CW0003", "-1", latitude=0, longitude=0).upload(meas)[0] is False and not used)
s = fake_net(Sock([b"# javAPRSSrvr\r\n", b"# logresp CW0003 unverified, server CWOP-1\r\n"]))
ok, msg = me.CWOPUploader("CW0003", "-1", latitude=42.3408333, longitude=-71.4765).upload(meas)
check("CWOP exact bytes", s.sent == (b"user CW0003 pass -1 vers ScientificToolkit 1.5\r\n"
      b"CW0003>APRS,TCPIP*:@241505z4220.45N/07128.59W_032/005g...t054b10245h00\r\n"))
check("CWOP does not claim delivery", ok and "not confirmed" in msg and "uploaded" not in msg.lower())
s = fake_net(Sock([b"# x\r\n", b"# logresp N0CALL unverified, server T2\r\n"]))
check("CWOP rejected passcode sends no packet",
      me.CWOPUploader("N0CALL", "123", latitude=1, longitude=1).upload(meas)[0] is False and s.sent.count(b"\r\n") == 1)
s = fake_net(Sock([b"# x\r\n"]))
check("CWOP without login reply fails", me.CWOPUploader("CW0003", "-1", latitude=1, longitude=1).upload(meas)[0] is False)
posted = []
me.requests = types.SimpleNamespace(post=lambda *a, **k: posted.append(1))
check("Ecowitt cloud upload is not faked", me.EcowittCloudUploader("m", "k").upload(meas)[0] is False and not posted)

# WeatherFlow: example messages of the v171 reference
st = {"serial_number": "ST-00000512", "type": "obs_st", "hub_sn": "HB-00013030",
      "obs": [[1588948614, 0.18, 0.22, 0.27, 144, 6, 1017.57, 22.37, 50.26, 328, 0.03, 3, 0.000000, 0, 0, 0, 2.410, 1]],
      "firmware_revision": 129}
fake_net(Sock([json.dumps(st).encode()]))
wf = me.WeatherFlowDriver(); wf.connect_timeout = 2
ok = wf.connect()[0]; time.sleep(0.05); r = wf.read_live_data(); wf.disconnect()
check("WeatherFlow connects on a real broadcast", ok)
check("Tempest field positions", r is not None and (r.wind_speed_ms, r.wind_gust_ms, r.wind_direction_deg, r.pressure_hpa,
      r.temperature_c, r.relative_humidity_pct, r.solar_radiation_w_m2, r.uv_index, r.battery_voltage)
      == (0.22, 0.27, 144, 1017.57, 22.37, 50.26, 3, 0.03, 2.41) and r.lightning_distance_km is None)
fake_net(Sock())
wf = me.WeatherFlowDriver(); wf.connect_timeout = 0.1
check("WeatherFlow silent network is not connected", wf.connect()[0] is False and not wf.connected and wf.read_live_data() is None)
wf = me.WeatherFlowDriver(model="Air")
wf._parse_message({"type": "obs_air", "obs": [[1493164835, 835.0, 10.0, 45, 0, 0, 3.46, 1]]}, None)
wf._parse_message({"type": "obs_sky", "obs": [[1493321340, 9000, 10, 0.0, 2.6, 4.6, 7.4, 187, 3.12, 1, 130, None, 0, 3]]}, None)
r = wf.last_data
check("Air + Sky field positions", (r.pressure_hpa, r.temperature_c, r.relative_humidity_pct, r.wind_speed_ms,
      r.wind_gust_ms, r.wind_direction_deg, r.solar_radiation_w_m2, r.uv_index) == (835.0, 10.0, 45, 4.6, 7.4, 187, 130, 10))

# Ecowitt local TCP
body = bytes([0x02, 0x00, 0xEB, 0x07, 0x37, 0x08, 0x27, 0x10, 0x09, 0x27, 0x74, 0x0A, 0x01, 0x0E, 0x0B, 0x00, 0x23,
              0x15, 0x00, 0x00, 0x00, 0x00, 0x2C, 0x28, 0x4C]) + bytes(16) + bytes([0x60, 0x0C])
size = len(body) + 4
head = bytes([0x27]) + size.to_bytes(2, "big") + body
frame = b"\xff\xff" + head + bytes([sum(head) % 256])
s = fake_net(Sock([frame[:7], frame[7:]]))
e = me.EcowittDriver(host="192.168.1.9", model="Ecowitt GW1000")
ok = e.connect()[0]
check("Ecowitt request bytes", s.sent == bytes([0xFF, 0xFF, 0x27, 0x03, 0x2A]))
fake_net(Sock([frame])); r = e.read_live_data()
check("Ecowitt values", ok and r is not None and (r.temperature_c, r.relative_humidity_pct, r.pressure_hpa, r.altimeter_hpa,
      r.wind_direction_deg, r.wind_speed_ms, r.soil_moisture_pct, r.lightning_distance_km)
      == (23.5, 55, 1000.0, 1010.0, 270, 3.5, 40, 12) and r.wind_gust_ms is None and r.rainfall_mm is None)
fake_net(Sock([frame[:-1] + bytes([(frame[-1] + 1) % 256])]))
check("Ecowitt bad checksum -> no data", e.read_live_data() is None)
fake_net(Sock())
check("Ecowitt silent host is not connected", me.EcowittDriver(host="h").connect()[0] is False)
me.socket = real_socket


# Fine Offset and WMR88 over a fake pyusb
class Dev:
    def __init__(self, reader):
        self.reader, self.ctrl = reader, []

    def is_kernel_driver_active(self, i): return False
    def ctrl_transfer(self, *a): self.ctrl.append(a)
    def read(self, ep, n, timeout): return self.reader(self, ep, n)


usb = types.ModuleType("usb"); usb.core = types.ModuleType("usb.core"); usb.util = types.ModuleType("usb.util")
usb.util.claim_interface = lambda d, i: None
usb.util.dispose_resources = lambda d: None
found = {}
usb.core.find = lambda idVendor, idProduct: found.get((idVendor, idProduct))
sys.modules.update({"usb": usb, "usb.core": usb.core, "usb.util": usb.util})

mem = bytearray(0x200)
mem[30:32] = (0x0100).to_bytes(2, "little")
mem[0x100:0x110] = bytes([5, 40, 0xD7, 0x00, 61, 0x35, 0x80, 0x94, 0x27, 20, 35, 0x00, 4, 0x0A, 0x00, 0x00])


def fo_read(dev, ep, n):
    cmd = dev.ctrl[-1][4]
    addr = (cmd[1] << 8) | cmd[2]
    return mem[addr:addr + n]


f = me.FineOffsetDriver(model="Fine Offset WH1080")
check("Fine Offset absent -> not connected", f.connect()[0] is False and f.read_live_data() is None)
found[(0x1941, 0x8021)] = dv = Dev(fo_read)
check("Fine Offset connect", f.connect()[0])
check("Fine Offset read command", dv.ctrl[0] == (0x21, 0x09, 0x200, 0, bytes([0xA1, 0, 0, 0x20, 0xA1, 0, 0, 0x20]), 1000))
r = f.read_live_data()
check("Fine Offset record", r is not None and (r.temperature_c, r.relative_humidity_pct, r.pressure_hpa, r.wind_speed_ms,
      r.wind_gust_ms, r.wind_direction_deg, r.rain_total_mm) == (-5.3, 61, 1013.2, 2.0, 3.5, 90.0, 3.0))
found[(0x1941, 0x8021)] = Dev(lambda *a: b"")
check("Fine Offset no reply -> not connected", me.FineOffsetDriver(model="WH1080").connect()[0] is False)
check("Fine Offset serial port not faked", me.FineOffsetDriver(port="COM3").connect()[0] is False)


def frame_wmr(p):
    return p + sum(p).to_bytes(2, "little") + b"\xff\xff"


temp = bytes([0x00, 0x42, 0x01, 0xEB, 0x00, 55, 0, 0, 0, 0])
stream = bytearray(b"\xff\xff" + frame_wmr(temp))


def wmr_read(dev, ep, n):
    if not stream:
        raise IOError("timeout")
    chunk = bytes(stream[:7]); del stream[:7]
    return bytes([len(chunk)]) + chunk + bytes(7 - len(chunk))


check("WMR200 not faked", me.OregonScientificDriver(model="Oregon Scientific WMR200").connect()[0] is False)
og = me.OregonScientificDriver(model="Oregon Scientific WMR88")
check("WMR88 absent -> not connected", og.connect()[0] is False)
found[(0x0FDE, 0xCA01)] = dv = Dev(wmr_read)
check("WMR88 connect", og.connect()[0] and dv.ctrl[0][4] == bytes([0x20, 0, 8, 1, 0, 0, 0, 0]))
r = og.read_live_data()
check("WMR88 temperature packet", r is not None and r.temperature_c == 23.5 and r.relative_humidity_pct == 55)
check("WMR88 silence -> no data", og.read_live_data() is None)
found[(0x0FDE, 0xCA01)] = Dev(wmr_read)
check("WMR88 open without a report is not connected", me.OregonScientificDriver(model="WMR88").connect()[0] is False)

print("ALL OK" if not bad else "SOME FAILED: " + ", ".join(bad))
sys.exit(1 if bad else 0)
