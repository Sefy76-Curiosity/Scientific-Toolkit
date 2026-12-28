"""Spectroscopy and clinical drivers: no synthetic data, no false connects (fake ports and libraries, no hardware)."""
import os, sys, tempfile, types
from datetime import datetime
from unittest import mock
import numpy as np
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from hwpanel_helper import load_suite, Check

check = Check()
sp = load_suite("spectroscopy_unified_suite")
cl = load_suite("clinical_molecular_diagnostics_suite")
NI = "not implemented yet - no verified protocol"


class FakeSerial:
    lines, blob, made = [], b"", []
    def __init__(self, *a, **k):
        self.out, self.is_open, self._lines = [], True, list(FakeSerial.lines)
        FakeSerial.made.append(self)
    def write(self, b): self.out.append(bytes(b))
    def readline(self): return self._lines.pop(0) if self._lines else b""
    def read(self, n): return FakeSerial.blob
    def close(self): self.is_open = False


fake_serial = types.ModuleType("serial")
fake_serial.Serial = FakeSerial
tools = types.ModuleType("serial.tools"); lp = types.ModuleType("serial.tools.list_ports")
lp.comports = lambda: []
tools.list_ports = lp; fake_serial.tools = tools
mods = {"serial": fake_serial, "serial.tools": tools, "serial.tools.list_ports": lp}
sp.DEPS.update(pyserial=True, requests=True)

with mock.patch.dict(sys.modules, mods), mock.patch.object(sp.time, "sleep", lambda s: None):
    # ---- no device: every spectroscopy driver refuses and returns no data
    sp.HAS_SEABREEZE = True; sp.HAS_VISA = True; sp.HAS_BLEAK = True
    sp.sb = types.SimpleNamespace(list_devices=lambda: [])
    sp.pyvisa = types.SimpleNamespace(ResourceManager=lambda *a: types.SimpleNamespace(list_resources=lambda: []))
    for name in ["ThermoFTIR", "PerkinElmerFTIR", "BrukerFTIR", "AgilentFTIR", "BWTekRaman", "OceanRaman", "HoribaRaman",
                 "MetrohmMira", "OceanUVVis", "Avantes", "ThorlabsCCS", "ViaviMicroNIR", "TIDLPNIR"]:
        d = getattr(sp, name + "Driver")()
        ok, msg = d.connect()
        check(f"{name}: no device -> connect fails, no data", not ok and not d.connected and d.acquire_spectrum() is None and "Demo" not in msg)
        check(f"{name}: has manufacturer and model for the Live tab", bool(d.manufacturer) and hasattr(d, "model"))

    # ---- serial instruments: silence is not a connection
    for cls in [sp.PerkinElmerFTIRDriver, sp.AgilentFTIRDriver, sp.BWTekRamanDriver, sp.AvantesDriver]:
        FakeSerial.lines = []
        d = cls(port="X"); ok, _ = d.connect()
        check(f"{cls.__name__}: empty reply -> not connected", not ok and not d.connected and d.acquire_spectrum() is None)
    for cls in [sp.PerkinElmerFTIRDriver, sp.AgilentFTIRDriver, sp.MetrohmMiraDriver]:
        d = cls(); ok, msg = d.connect()
        check(f"{cls.__name__}: removed driver refuses, no spectrum",
              ok is False and sp.REMOVED_MESSAGE in msg and d.acquire_spectrum() is None)

    # ---- VISA
    class Inst:
        def __init__(self): self.out = []
        def write(self, c): self.out.append(c)
        def read(self): return "ID\n"
        def close(self): pass
    inst = Inst()
    sp.pyvisa = types.SimpleNamespace(ResourceManager=lambda *a: types.SimpleNamespace(open_resource=lambda r: inst))
    for cls in [sp.HoribaRamanDriver]:     # Thorlabs CCS now uses the TLCCS driver (test_hw2_xrf.py)
        inst.out = []
        d = cls(resource="R"); ok, msg = d.connect()
        check(f"{cls.__name__}: reply -> *IDN? only, no spectrum", ok and NI in msg and inst.out == ["*IDN?"] and d.acquire_spectrum() is None)

    # ---- HTTP: reply without an identification is not a connection
    for cls in [sp.ThermoFTIRDriver, sp.BrukerFTIRDriver, sp.ViaviMicroNIRDriver]:
        resp = types.SimpleNamespace(status_code=200, json=lambda: {})
        sp.requests = types.SimpleNamespace(Session=lambda: types.SimpleNamespace(get=lambda u, timeout: resp))
        d = cls(ip="h"); ok, _ = d.connect()
        check(f"{cls.__name__}: empty JSON -> not connected", not ok and d.acquire_spectrum() is None)

    # ---- clinical serial devices: opening a port is not a connection, nothing is sent
    FakeSerial.made = []
    for name in ["RadiometerBloodGasDriver", "HemoCueDriver", "ChoiceMMedOximeter",
                 "ClinitekAnalyzer", "DiruiUrinalyzer"]:
        d = getattr(cl, name)(port="X"); ok, msg = d.connect()
        check(f"{name}: connect fails plainly", not ok and not d.connected and NI in msg)
    check("clinical: no port opened", not FakeSerial.made)


# ---- seabreeze (both suites)
class Spec:
    def __init__(self, dev): self.model, self.serial_number, self.calls, self.closed = dev.model, "SN1", [], False
    def integration_time_micros(self, us): self.calls.append(us)
    def wavelengths(self): return np.array([339.0, 340.5])
    def intensities(self): return np.array([10.0, 20.0])
    def close(self): self.closed = True


def seabreeze(*models):
    devs = [types.SimpleNamespace(model=m) for m in models]
    return types.SimpleNamespace(list_devices=lambda: devs, Spectrometer=Spec)


sp.sb = seabreeze("USB2000PLUS")
for cls in [sp.OceanRamanDriver, sp.OceanUVVisDriver]:
    d = cls(); ok, _ = d.connect(); d.set_integration_time(5); s = d.acquire_spectrum()
    check(f"{cls.__name__}: real axis and integration time",
          ok and list(s.x_data) == [339.0, 340.5] and d.device.calls == [5000] and s.integration_time_ms == 5)
    d.device.intensities = lambda: (_ for _ in ()).throw(OSError("unplugged"))
    check(f"{cls.__name__}: read failure -> None", d.acquire_spectrum() is None and "unplugged" in d.last_error)

cl.HAS_SEABREEZE = True
cl.sb = seabreeze("USB2000PLUS")
d = cl.OceanSpectrometer(); ok, _ = d.connect(); r = d.get_spectrum(100)
check("clinical Ocean: library axis and data", ok and list(r.wavelengths) == [339.0, 340.5] and d.inst.calls == [100000])
d.inst.wavelengths = lambda: (_ for _ in ()).throw(OSError("unplugged"))
check("clinical Ocean: failure -> None, not zeros", d.get_spectrum(100) is None and d.last_error)
check("clinical STS: a USB2000+ is not an STS", not cl.STSSpectrometer().connect()[0])
cl.sb = seabreeze("USB2000PLUS", "STS")
d = cl.STSSpectrometer(); ok, _ = d.connect(); check("clinical STS: STS opened", ok and d.inst.model == "STS")
cl.sb = seabreeze()
check("clinical Ocean: none found", not cl.OceanSpectrometer().connect()[0])
cl.HAS_SEABREEZE = False
check("clinical Ocean: library missing is said", "not installed" in cl.OceanSpectrometer().connect()[1])

# ---- Libre: driven by glucometerutils since round 2 (tests/test_hw2_auto.py); unconnected gives nothing
libre = cl.FreestyleLibreReader()
check("Libre: not connected -> no readings", libre.read_sensor() == [] and "not connected" in libre.last_error)

tmp = tempfile.mkdtemp()
h5 = os.path.join(tmp, "biomark.h5"); open(h5, "wb").write(b"x")
check("Fluidigm: nothing counted as imported", cl.FluidigmBiomarkParser.parse(h5) == [])

# ---- .spa
spa = os.path.join(tmp, "a.spa"); open(spa, "wb").write(b"junk")
P = sp.UniversalFileParser
with mock.patch.dict(sys.modules, {"spectrochempy": None}):
    check(".spa: library missing -> None and says so", P.parse(spa) is None and "not installed" in P.last_error)
ds = types.SimpleNamespace(x=types.SimpleNamespace(data=np.array([4000.0, 3999.0]), title="wavenumbers", units="cm⁻¹"),
                           data=np.array([[0.1, 0.2]]), title="absorbance", units="a.u.",
                           acquisition_date="2020-05-01 10:00:00+00:00")
with mock.patch.dict(sys.modules, {"spectrochempy": types.SimpleNamespace(read_omnic=lambda p: ds)}):
    s = P.parse(spa)
    check(".spa: library arrays, labels and date",
          list(s.x_data) == [4000, 3999] and np.allclose(s.y_data, [0.1, 0.2]) and s.x_label == "wavenumbers (cm⁻¹)"
          and s.y_label == "absorbance (a.u.)" and s.timestamp.year == 2020 and s.technique == sp.InstrumentType.FTIR)
with mock.patch.dict(sys.modules, {"spectrochempy": types.SimpleNamespace(read_omnic=lambda p: None)}):
    check(".spa: unreadable file -> None", P.parse(spa) is None and P.last_error)

# ---- Live tab: instrument list, reselection, and a driver with no data
try:
    import tkinter as tk
    root = tk.Tk(); root.withdraw()
except Exception as e:
    print("SKIP Live tab (no display):", e)
else:
    said = []
    plugin = types.SimpleNamespace(connected_devices=[sp.BWTekRamanDriver(), sp.AgilentFTIRDriver()],
                                   ui_queue=types.SimpleNamespace(schedule=lambda f, *a: f(*a)),
                                   _update_status=lambda m, c=None: said.append(m), _add_to_log=said.append)
    tab = sp.LiveAcquisitionTab(root, plugin)
    check("Live tab: lists instruments", tab.instr_combo["values"][0].startswith("B&W Tek"))
    tab._on_instrument_selected(); tab._on_instrument_selected()
    check("Live tab: reselect does not crash", tab.driver is plugin.connected_devices[0])
    tab.driver = plugin.connected_devices[1]; tab.acquiring = True
    tab._acquisition_loop()
    check("Live tab: no data -> stops and says why", not tab.acquiring and any(NI in m for m in said) and not tab.history)
    root.destroy()

check.finish()
