"""Audited drivers: removed ones refuse and touch no port; the others follow their source documents."""
import sys
import types
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from hwpanel_helper import load_suite, Check

check = Check()
opened = []


class Port:
    def __init__(self, *a, lines=(), **k):
        opened.append((a, k))
        self.lines, self.out, self.is_open = list(lines), [], True
    in_waiting = 0
    def write(self, b): self.out.append(b)
    def readline(self): return self.lines.pop(0) if self.lines else b""
    def read_until(self, x=b"\n"): return self.readline()
    def read(self, n=1): return b""
    def reset_input_buffer(self): pass
    def close(self): self.is_open = False


def serial_with(lines=()):
    return types.SimpleNamespace(Serial=lambda *a, **k: Port(*a, lines=lines, **k))


sol = load_suite("solution_chemistry_unified_suite")
phy = load_suite("physical_properties_unified_suite")
zoo = load_suite("zooarchaeology_unified_suite")
spe = load_suite("spectroscopy_unified_suite")
chrom = load_suite("chromatography_analytical_unified_suite")
cli = load_suite("clinical_molecular_diagnostics_suite")
sol.serial, sol.SERIAL_OK = serial_with(), True
phy.serial = zoo.serial = serial_with()

removed = [sol.InstrumentFactory.create_driver(m, "COM1") for m in sol.REMOVED_SUPPORT]
removed += [phy.AGICOKappabridgeDriver("COM1"), phy.TerraplusKTDriver("COM1"), phy.GenericSerialMagSusDriver("COM1"),
            phy.GenericHIDCaliperDriver(), zoo.iGagingDriver("COM1"), zoo.FowlerStarrettDriver("COM1"),
            spe.PerkinElmerFTIRDriver("COM1"), spe.AgilentFTIRDriver("COM1"), spe.MetrohmMiraDriver(),
            chrom.MettlerTitratorDriver("COM1"), cli.RadiometerBloodGasDriver("COM1")]
for d in removed:
    ok, msg = d.connect()
    check(f"{type(d).__name__}: refused", not ok and not d.connected and "removed" in msg)
check("no port opened by any removed driver", not opened)

# Mitutoyo: IT-007R reply format of catalogue E12051
phy.DEPS["pyserial"] = True
phy.serial = serial_with([b"01A+0012.345\r"])
phy.time.sleep = lambda s: None
d = phy.MitutoyoDigimaticDriver(port="COM2")
ok, _ = d.connect()
check("IT-007R at 2400 baud", ok and d.link == "IT-007R" and opened[-1][1]["baudrate"] == 2400)
d.serial.lines = [b"01A-000.1234\r"]
check("IT-007R value", d.read()["value_mm"] == -0.1234 and d.serial.out[-1] == b"\r")
d.serial.lines = [b"911\r"]
check("IT-007R error reply -> no value", d.read() is None)

# Sylvac SDS: the README's example, 0x013A06A0 with exponent -9 metre = 20.58 mm
b = phy.BluetoothCaliperDriver()
b.exponent, b.connected = -9, True
b._notification(None, bytes.fromhex("A0063A01"))
check("Sylvac value", abs(b.read()["value_mm"] - 20.58) < 1e-9)
b._notification(None, bytes.fromhex("FFFFFF7F"))
check("Sylvac non-valid value -> nothing", b.read() is None)

# NMEA receivers
GGA = b"$GNGGA,123519,4807.038,N,01131.000,E,4,08,0.9,545.4,M,46.9,M,,\r\n"
NOFIX = b"$GNGGA,123519,,,,,0,00,,,M,,M,,\r\n"
zoo.DEPS.update(pyserial=True, pynmea2=True)
try:
    import pynmea2
except ImportError:
    pynmea2 = None
    print("SKIP NMEA parsing: pynmea2 not installed")
if pynmea2:
    zoo.pynmea2 = pynmea2
    zoo.EmlidReachDriver.READ_WAIT = 0.2
    for cls in (zoo.EmlidReachDriver, zoo.TrimbleLeicaDriver):
        zoo.serial = serial_with([GGA, NOFIX, GGA])
        d = cls("COM3")
        ok, _ = d.connect()
        r = d.read()
        check(f"{cls.__name__}: GGA position", ok and r and abs(r["latitude"] - 48.1173) < 1e-4 and r["quality"] == 4)
        d.serial.lines = [NOFIX]
        check(f"{cls.__name__}: no fix -> no reading", d.read() is None)
    zoo.serial = serial_with([GGA])
    g = zoo.DeviceFactory.create_driver("RTK GNSS", "Bad Elf GNSS Surveyor (Bluetooth serial)", {"port": "COM8"})
    ok, _ = g.connect()
    check("Bad Elf over a COM port, nothing sent", ok and g.serial.out == [])


# B&W Tek SDK calls against a stand-in library
class Dll:
    def __init__(self): self.calls = []
    def InitDevices(self): return 1
    def bwtekSetupChannel(self, flag, buf):
        buf.raw = bytes([0]) + bytes([32]) * 31
        return 1
    def bwtekReadEEPROMUSB(self, path, ch):
        open(path, "w").write("[COMMON]\nxaxis_data_reverse=0\ncoefs_a0=800\ncoefs_a1=0.1\ncoefs_a2=0\ncoefs_a3=0\n")
        return 1
    def bwtekTestUSB(self, *a): self.calls.append(("test", a[:4])); return 0
    def bwtekSetTimeUSB(self, t, ch): self.calls.append(("time", t.value)); return t.value
    def bwtekDataReadUSB(self, mode, arr, ch):
        for i in range(len(arr)):
            arr[i] = i
        return len(arr)
    def bwtekCloseUSB(self, ch): return 1
    def CloseDevices(self): return 1


dll = Dll()
spe.BWTekRamanDriver._load_library = staticmethod(lambda: dll)
check("B&W Tek without model and laser -> refused", not spe.BWTekRamanDriver().connect()[0])
d = spe.BWTekRamanDriver("BTC111E@785.0")
ok, msg = d.connect()
check("B&W Tek connect uses Appendix F parameters", ok and dll.calls[0] == ("test", (1, 2048, 1, 0)))
s = d.acquire_spectrum()
check("integration time in ms", ("time", 1000) in dll.calls)
check("Raman shift from coefficients", s is not None and len(s.x_data) == 2048
      and abs(s.x_data[0] - (1e7 / 785 - 1e7 / 800)) < 1e-6 and s.y_data[5] == 5)
d.disconnect()
check.finish()
