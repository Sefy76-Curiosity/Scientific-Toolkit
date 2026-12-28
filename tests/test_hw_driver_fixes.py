"""Regression checks for the real-hardware bugs fixed while building the per-suite left panels (fake ports, no hardware)."""
import sys, os
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from hwpanel_helper import load_suite
bad = []
def check(n, c):
    print(("OK   " if c else "FAIL ") + n)
    if not c: bad.append(n)

# Materials: pyserial wants bytes and an int size
mat = load_suite("materials_characterization_unified_suite")
class FakeSer:
    def __init__(self): self.out = []
    def write(self, b):
        assert isinstance(b, (bytes, bytearray)), "pyserial needs bytes"
        self.out.append(bytes(b)); return len(b)
    def readline(self): return b"OK\r\n"
    def read_until(self, expected=b"\n", size=None):
        assert size is None or isinstance(size, int)
        return b"1.23\n"
    def read(self, n): return b"ACK"
w = mat._SerialText(FakeSer())
w.write("TEST:START\r\n"); w.write(b"RAW")
check("materials: str and bytes both written as bytes", w._ser.out == [b"TEST:START\r\n", b"RAW"])
check("materials: readline returns text", w.readline() == "OK\r\n")
check("materials: read_until accepts a float timeout", w.read_until(b"\n", 2.0) == b"1.23\n")
check("materials: read() passes through", w.read(3) == b"ACK")

# Meteorology: Oregon reader
met = load_suite("meteorology_environmental_unified_suite")
d = met.OregonScientificDriver.__new__(met.OregonScientificDriver)
class SC:
    def __init__(self, data): self.data = bytearray(data)
    @property
    def in_waiting(self): return len(self.data)
    def read(self, n):
        out, self.data = bytes(self.data[:n]), self.data[n:]; return out
rain = b"\x42" + b"\x00\x00" + bytes([0x00, 0x32]) + b"\x00" * 5          # 10 bytes, rain_raw = 50 -> 10.0 mm (layout as in the suite)
d.usb_dev = None; d.connected = True; d.buffer = bytearray(); d.station_id = "t"; d.model = "WMR100"   # WMR89/200 use the USB protocol (test_hw2_field)
d.sensor_data = {'temperature': {}, 'humidity': {}, 'pressure': None, 'wind_speed': None, 'wind_dir': None,
                 'rain': None, 'soil_moisture': None, 'soil_temp': None}
d.serial_conn = SC(b"\x01\x02" + rain)                                      # two junk bytes first
m = d.read_live_data()
check("meteorology: Oregon reader resyncs and returns a measurement (no NameError)", m is not None and abs(m.rainfall_mm - 10.0) < 1e-6)
d.serial_conn = SC(rain[:6]); d.buffer = bytearray()
check("meteorology: partial message waits", d.read_live_data() is None and len(d.buffer) == 6)

# Meteorology: full device names select the sensor features
e = met.EcowittDriver(host="x", model="Ecowitt GW1000"); check("meteorology: Ecowitt soil flag from full name", e.has_soil_sensors)
e = met.EcowittDriver(host="x", model="Ecowitt WH57 lightning"); check("meteorology: Ecowitt lightning flag from full name", e.has_lightning)
f = met.FineOffsetDriver(port="x", model="Fine Offset WH3080"); check("meteorology: Fine Offset soil flag from full name", f.has_soil_sensors)

print("ALL OK" if not bad else "SOME FAILED: " + ", ".join(bad))
