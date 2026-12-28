"""Round 2 drivers (SciAps REST, IT-007R/U-WAVE, Mahr, Thorlabs CCS, Avantes, OPUS, NIRscan, Grad601): fake I/O only."""
import os, sys, struct, types, ctypes, asyncio, tempfile
from unittest import mock
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from hwpanel_helper import load_suite, Check

check = Check()
home = tempfile.mkdtemp(); os.environ["HOME"] = home
geo = load_suite("elemental_geochemistry_unified_suite")
zoo = load_suite("zooarchaeology_unified_suite")
sp = load_suite("spectroscopy_unified_suite")
arch = load_suite("archaeology_archaeometry_unified_suite")

# ---- SciAps REST
ID = {"family": "XRF", "id": "X550-1", "model": "X505_Rh", "apps": ["Alloy", "Mining", "Soil"], "swVersion": "v4"}
RESULT = {"status": 0, "abortedByUser": False, "errorCode": 0,
          "spectra": [{"keV": 40.0, "uA": 100.0, "filterPos": 1}, {"keV": 10.0, "uA": 100.0, "filterPos": 2}],
          "testData": {"durationMs": 4000, "chemistry": [
              {"atomicNumber": 26, "percent": 2.5, "uncertainty": 0.1, "flags": 0},
              {"atomicNumber": 40, "percent": 0.02, "flags": 0},
              {"atomicNumber": 41, "percent": 0.001, "flags": 8}]}}
calls = []


def fake_request(self, method, url, body=None, timeout=10.0):
    calls.append((method, url, body))
    if "/id" in url:
        return ID
    if "acquisitionParams" in url:
        return {"testType": 4, "beamEnabledFlags": [True, True], "beamTimes": [1000, 2000]}
    return RESULT


with mock.patch.object(geo.RealSciApsSDKAdapter, "_request", fake_request):
    a = geo.RealSciApsSDKAdapter()
    ok, msg = a.connect("192.168.42.129")
    check("sciaps: HTTPS tried first, /api/v2/id", ok and calls[0] == ("GET", "https://192.168.42.129:8080/api/v2/id", None))
    a.set_acquisition_parameters(mode="GeoChem", time_sec=30)
    r = a.acquire_spectrum()
    method, url, body = calls[-1]
    check("sciaps: POST test/final with a listed mode", method == "POST" and url.endswith("/api/v2/test/final?mode=Mining"))
    check("sciaps: beam times from the request, no PUT", body["beamTimes"] == [30000, 30000] and all(c[0] != "PUT" for c in calls))
    check("sciaps: percent -> ppm, below LOD not a value",
          r["elements"] == {"Fe_ppm": 25000.0, "Zr_ppm": 200.0} and r["below_lod"] == ["Nb"] and r["errors"] == {"Fe_ppm": 1000.0})
    check("sciaps: differing beam kV not collapsed", r["voltage"] is None and r["current"] == 100.0 and r["real_time"] == 4.0)
    check("sciaps: model reads as XRF", "X-" in a.model and r["technique"] == "XRF")
    for bad in ({"status": 106}, {"status": 0, "testData": None}):
        with mock.patch.dict(RESULT, bad):
            try:
                a.acquire_spectrum(); raised = False
            except Exception:
                raised = True
            check(f"sciaps: {bad} raises", raised)
with mock.patch.object(geo.RealSciApsSDKAdapter, "_request", lambda *a, **k: {}):
    ok, _ = geo.RealSciApsSDKAdapter().connect("h")
    check("sciaps: empty reply is not a connection", not ok)

# ---- serial gauges
class Ser:
    replies, made = {}, []
    def __init__(self, port=None, baudrate=9600, **k):
        self.baud, self.out, self.is_open, self.dtr, self.rts = baudrate, [], True, False, False
        self.queue = list(Ser.replies.get(baudrate, [])); Ser.made.append(self)
    in_waiting = 0
    def write(self, b): self.out.append(b)
    def read_until(self, x): return self.queue.pop(0) if self.queue else b""
    def read(self, n): return self.queue.pop(0) if self.queue else b""
    def reset_input_buffer(self): pass
    def close(self): self.is_open = False


zoo.serial = types.SimpleNamespace(Serial=Ser)
zoo.DEPS.update(pyserial=True, hidapi=False)
with mock.patch.object(zoo.time, "sleep", lambda s: None):
    Ser.replies = {2400: [b"01A+0000.123\r", b"01A-0012.500\r", b"911\r"]}
    d = zoo.MitutoyoDigimaticDriver(port="COM1"); ok, msg = d.connect()
    check("IT-007R identified at 2400", ok and d.link == "IT-007R")
    check("IT-007R value", d.read()["value_mm"] == -12.5)
    check("IT-007R error reply gives no value", d.read() is None and "no data" in d.last_message)
    Ser.replies = {57600: [b"DT10102+00000012.34M\r"]}
    d = zoo.MitutoyoDigimaticDriver(port="COM2"); ok, _ = d.connect()
    Ser.made[-1].queue = []
    check("U-WAVE packet", ok and d.link == "U-WAVE" and d.read()["value_mm"] == 12.34)
    Ser.made[-1].queue = [b"ST10102099999907399\rDT10102-0000001.000I\r"]
    check("U-WAVE inch, status skipped", abs(d.read()["value_mm"] + 25.4) < 1e-9)
    Ser.replies = {}
    d = zoo.MitutoyoDigimaticDriver(port="COM3")
    check("silent port is not connected", not d.connect()[0] and not d.connected)

    Ser.replies = {4800: [b"+012.34\r", b"-1.2500\r"]}
    m = zoo.MahrMarCalDriver(port="COM4"); ok, _ = m.connect()
    r = m.read()
    check("Mahr 4800, inch from 4 decimals", ok and Ser.made[-1].baud == 4800 and r["unit"] == "in" and abs(r["value_mm"] + 31.75) < 1e-9)
    check("Mahr silent -> no data", m.read() is None)

# ---- Thorlabs CCS
class CCS:
    def __init__(self): self.calls = []
    def __getattr__(self, name):
        def f(*a):
            self.calls.append(name)
            if name == "tlccs_getDeviceStatus":
                a[1]._obj.value = 0x10
            if name == "tlccs_getWavelengthData":
                a[2]._obj[0] = 200.0
            if name == "tlccs_getScanData":
                a[1]._obj[0] = 0.5
            return 0
        return f


res = "USB0::0x1313::0x8089::M00245773::RAW"
with mock.patch.object(sp.ThorlabsCCSDriver, "_load", classmethod(lambda c: CCS())):
    d = sp.ThorlabsCCSDriver(resource=res); ok, _ = d.connect(); s = d.acquire_spectrum()
    check("CCS200 recognised, spectrum from the driver", ok and d.model == "CCS200" and s.x_data[0] == 200 and s.y_data[0] == 0.5 and len(s.x_data) == 3648)

# ---- Avantes
class AVS:
    def AVS_Init(self, p): return 1
    def AVS_GetList(self, n, req, lst): lst[0].SerialNumber = b"1234"; return 1
    def AVS_Activate(self, p): return 0
    def AVS_GetNumPixels(self, h, p): p._obj.value = 3; return 0
    def AVS_PrepareMeasure(self, h, c): self.cfg = c._obj; return 0
    def AVS_Measure(self, *a): return 0
    def AVS_PollScan(self, h): return 1
    def AVS_GetScopeData(self, h, t, a): a[0:3] = [1, 2, 3]; return 0
    def AVS_GetLambda(self, h, a): a[0:3] = [400, 500, 600]; return 0
    def AVS_Deactivate(self, h): return 1
    def AVS_Done(self): return 0


lib = AVS()
with mock.patch.object(sp.AvantesDriver, "_load", staticmethod(lambda: lib)):
    d = sp.AvantesDriver(); ok, _ = d.connect(); s = d.acquire_spectrum()
    check("Avantes spectrum", ok and list(s.x_data) == [400, 500, 600] and list(s.y_data) == [1, 2, 3] and lib.cfg.m_StopPixel == 2)
    d.disconnect()
check("MeasConfig is 41 bytes packed", ctypes.sizeof(sp._AvsMeasConfig) == 41)

# ---- Bruker OPUS (brukeropus)
opus_mod = types.ModuleType("brukeropus")
class Opus:
    def get_version(self): return "8.5"
    def measure_sample(self, unload=False): return "C:/x.0"
    def disconnect(self): pass
block = types.SimpleNamespace(x=[4000.0, 3999.0], y=[0.1, 0.2])
opus_mod.Opus = Opus
opus_mod.read_opus = lambda p: types.SimpleNamespace(data_keys=["sm", "a"], a=block)
with mock.patch.dict(sys.modules, {"brukeropus": opus_mod}):
    d = sp.BrukerFTIRDriver(); ok, _ = d.connect(); s = d.acquire_spectrum()
    check("OPUS measure + read", ok and s.y_label == "Absorbance" and list(s.y_data) == [0.1, 0.2])
with mock.patch.dict(sys.modules, {"brukeropus": None}):
    check("no brukeropus -> not connected", not sp.BrukerFTIRDriver().connect()[0])

# ---- TI NIRscan Nano
class Ble:
    def __init__(self, address): self.cb, self.written = {}, []
    async def connect(self): pass
    async def disconnect(self): pass
    async def read_gatt_char(self, u): return b"NIRscan Nano"
    async def start_notify(self, u, cb): self.cb[u] = cb
    async def stop_notify(self, u): pass
    async def write_gatt_char(self, u, data, response=True):
        self.written.append((u[:8], bytes(data)))
        if u[:8] == "4348411d":
            self.cb[u](None, bytearray(b"\xff\x07\x00\x00\x00"))
        else:
            n = u[:-len(u)] + sp.TIDLPNIRDriver.RETURN_DATA
            self.cb[n](None, bytearray(b"\x00" + (25).to_bytes(4, "little")))
            self.cb[n](None, bytearray(b"\x01" + b"a" * 19))
            self.cb[n](None, bytearray(b"\x02" + b"b" * 19))


sp.HAS_BLEAK = True; sp.BleakClient = Ble
d = sp.TIDLPNIRDriver(address="AA"); ok, _ = d.connect(); s = d.acquire_spectrum()
check("NIRscan: scan, index echoed, raw saved, no spectrum",
      ok and s is None and d.client.written == [("4348411d", b"\x00"), ("43484127", b"\x07\x00\x00\x00")]
      and open(d.raw_file, "rb").read() == b"a" * 19 + b"b" * 6)

# ---- Grad601 download
vals = [32700, 1, 1, 20, 0, 1, 1, 4, 10, 0, 32701, 1234, -50, 32702, 0, 32703, 592, 1234, -50, 0, 32704, 32705]
x = 0
for v in vals:
    x ^= v & 0xFFFF
raw = struct.pack(f">{len(vals)}h", *vals) + struct.pack(">H", x)


class Logger(Ser):
    def __init__(self, *a, **k):
        super().__init__(); self.data = raw
    def write(self, b):
        assert b == b"S"
    def read(self, n):
        out, self.data = self.data[:16], self.data[16:]; return out


arch.HAS_SERIAL = True; arch.serial = types.SimpleNamespace(Serial=Logger)
g = arch.BartingtonGrad601Driver("COM5"); ok, _ = g.connect(); r = g.read()
check("Grad601 parsed", ok and r["nT"] == 5.92 and r["grids"][0]["readings_nT"] == [12.34, -0.5, None] and r["checksum_ok"])
raw = b""
g = arch.BartingtonGrad601Driver("COM5")
check("Grad601 silent -> not connected", not g.connect()[0])
check.finish()
