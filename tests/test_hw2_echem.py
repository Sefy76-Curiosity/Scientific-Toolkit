"""Round 2 drivers in the electrochemistry and chromatography suites, against fake
ports, sockets and vendor libraries (no hardware, no network)."""
import sys, os, types, tempfile, time, socket, threading, json
from unittest.mock import MagicMock
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from hwpanel_helper import load_suite
bad = []
def check(n, c):
    print(("OK   " if c else "FAIL ") + n)
    if not c: bad.append(n)
def fake_module(name, **attrs):
    m = types.ModuleType(name); m.__dict__.update(attrs); m.__path__ = []
    sys.modules[name] = m
    if "." in name:
        parent, child = name.rsplit(".", 1)
        setattr(sys.modules[parent], child, m)
    return m
def wait(drv, seconds=5):
    end = time.time() + seconds
    while drv._running and time.time() < end:
        time.sleep(0.01)
    return not drv._running

chrom = load_suite("chromatography_analytical_unified_suite")
ec = load_suite("electrochemistry_unified_suite")

# ---------------------------------------------------------------- Spinsolve (fake TCP server)
folder = tempfile.mkdtemp()
open(os.path.join(folder, "spectrum_processed.csv"), "w").write(
    "".join(f"{i * 0.1:.1f};{100 if i == 20 else 1}\n" for i in range(50)))
sent = []
def spinsolve_server(srv, connected="true"):
    conn, _ = srv.accept()
    buf = b""
    def reply(x): conn.sendall(f"<?xml version='1.0' encoding='utf-8'?><Message>{x}</Message>".encode())
    while True:
        data = conn.recv(4096)
        if not data: return
        buf += data
        while b"</Message>" in buf or b"/></Message>" in buf:
            msg, buf = buf.split(b"</Message>", 1)
            text = msg.decode(); sent.append(text)
            if "HardwareRequest" in text:
                reply(f"<HardwareResponse><ConnectedToHardware>{connected}</ConnectedToHardware>"
                      "<SpinsolveSoftware>2.0.0</SpinsolveSoftware><SpinsolveType>60 Carbon</SpinsolveType></HardwareResponse>")
            elif "AvailableProtocolOptionsRequest" in text:
                reply("<AvailableProtocolOptionsResponse>"
                      "<Protocol protocol='1D PROTON'><Option name='Number'><Value>8</Value><Value>16</Value></Option></Protocol>"
                      "<Protocol protocol='SHIM CHECK'/><Protocol protocol='QUICK SHIM'/></AvailableProtocolOptionsResponse>")
            elif "<Start" in text:
                reply("<StatusNotification><State status='Running'/></StatusNotification>")
                reply(f"<StatusNotification><State status='Ready' dataFolder='{folder}'/></StatusNotification>")
                reply(f"<StatusNotification><Completed completed='true' dataFolder='{folder}'/></StatusNotification>")
def serve(**kw):
    srv = socket.socket(); srv.bind(("127.0.0.1", 0)); srv.listen(1)
    threading.Thread(target=spinsolve_server, args=(srv,), kwargs=kw, daemon=True).start()
    return srv.getsockname()[1]
nmr = chrom.MagritekSpinsolveDriver("127.0.0.1", serve())
ok, msg = nmr.connect()
check("Spinsolve connects on a real reply", ok and "60 Carbon" in msg)
spec = nmr.run_experiment_1d_proton(ns=16)
check("Spinsolve proton: protocol + allowed option sent", any('protocol="1D PROTON"' in t and 'value="16"' in t for t in sent))
check("Spinsolve spectrum read from the result folder", spec is not None and len(spec.mz) == 50
      and abs(spec.mz[20] - 2.0) < 1e-9 and spec.intensity[20] == 100 and spec.peaks[0]["mz"] == 2.0)
check("Spinsolve: no carbon protocol -> no data", nmr.run_experiment_13c() is None and "CARBON" in nmr.last_error)
check("Spinsolve shim runs the listed shim protocol", nmr.shim() and nmr.last_protocol == "QUICK SHIM")
nmr.disconnect()
nmr = chrom.MagritekSpinsolveDriver("127.0.0.1", serve(connected="false"))
check("Spinsolve without spectrometer is not connected", nmr.connect()[0] is False and not nmr.connected)

# ---------------------------------------------------------------- Metrohm Titrino (fake serial)
class Titrino:
    is_open = True
    def __init__(self, **kw): self.sent, self.reply, self.n, self.state = [], b"", 0, "$R .Mode.SET .Inac"
    def reset_input_buffer(self): self.reply = b""
    def write(self, b):
        c = b.decode(); self.sent.append(c)
        assert c.endswith("\r\n")
        c = c.strip()
        if c == "&Config.Aux.Prog $Q": r = '"719.0021"'
        elif c == "&Mode $G": self.state = "$G .Mode.SET .SET1"; return
        elif c == "&Mode $S": self.state = "$S .Mode.SET .Inac"; return
        elif c == "$D": r = self.state
        elif c.endswith("Titrator.V $Q"): self.n += 1; r = f'"{min(self.n, 8) * 0.5}"'
        elif c.endswith("Titrator.Meas $Q"):
            r = f'"{[0, 10, 20, 40, 200, 360, 380, 390, 400][min(self.n, 8)]}"'
            if self.n >= 8: self.state = "$R .Mode.SET .Inac"
        elif c.endswith("EP.1.V $Q"): r = '"2.487"'
        elif c.endswith("RS.1.Value $Q"): r = '"12.5"'
        else: return
        self.reply = r.encode() + b"\r\r\n"
    def read_until(self, end): r, self.reply = self.reply, b""; return r
    def close(self): self.is_open = False
serial_mod = fake_module("serial", Serial=Titrino)
fake_module("serial.tools"); fake_module("serial.tools.list_ports", comports=lambda: [])
chrom.DEPS["pyserial"] = True
tit = chrom.MetrohmTitratorDriver(port="COM1")
ok, msg = tit.connect()
check("Titrino connects on the program version reply", ok and tit.firmware == "719.0021")
check("no curve before a titration", tit.read_curve() is None)
tit.poll_interval = 0.01
check("start verified by $D status", tit.start_titration() and "&Mode $G\r\n" in tit.serial.sent)
for _ in range(300):
    if not tit._recording.is_set(): break
    time.sleep(0.01)
curve = tit.read_curve()
check("curve recorded from instrument values", curve is not None and len(curve.volume_ml) == 8
      and curve.signal_mv[-1] == 400 and curve.endpoint_volume_ml == 2.487 and curve.result_value == 12.5)
check("stop sends &Mode $S", tit.stop_titration() and "&Mode $S\r\n" in tit.serial.sent)
tit.disconnect()
class Silent(Titrino):
    def read_until(self, end): return b""
serial_mod.Serial = Silent
tit = chrom.MetrohmTitratorDriver(port="COM1")
check("silent port is not 'connected'", tit.connect()[0] is False and not tit.connected)

# ---------------------------------------------------------------- Empower (fake OptiHPLCHandler)
calls = []
class Handler:
    def __init__(self, **kw): calls.append(("init", kw))
    def login(self, password=None): calls.append(("login", password))
    def logout(self): calls.append(("logout",))
    def GetNodeNames(self): return ["N1"]
    def GetSystemNames(self, node): return ["Alliance"]
    def GetSampleSetMethodList(self): return ["SSM1"]
    def RunExperiment(self, *a): calls.append(("run",) + a)
    def GetSampleSets(self, *a): return [{"SampleSetName": "S1"}, {"SampleSetName": "S1"}]
    def GetResults(self, *a, **k): return [{"id": 7, "SampleName": "std", "ChannelName": "PDA"}]
    def GetPeaks(self, ids): return [{"RetentionTime": 2.5, "Area": 1000.0, "Height": 50.0, "Name": "A"},
                                     {"RetentionTime": None, "Area": None}]
chrom.EmpowerAPI, chrom.HAS_OPTIHPLC = Handler, True
emp = chrom.WatersEmpowerDriver("https://e", "P", "u")
check("Empower: empty password refused (no console prompt)", emp.connect("")[0] is False and not calls)
ok, _ = emp.connect("pw")
check("Empower login and systems", ok and emp.instruments == ["N1 / Alliance"] and ("login", "pw") in calls)
chroms = emp.get_results("S1")
check("Empower peaks, no invented trace", len(chroms) == 1 and len(chroms[0].peaks) == 1
      and chroms[0].time_min is None and chroms[0].to_dict()["Largest_Peak_Time_min"] == "2.500")
check("Empower sample sets de-duplicated", emp.list_sequences() == ["S1"])
plugin = chrom.ChromatographyAnalyticalSuitePlugin
ui = MagicMock(); ui.empower = emp
ui.empower_instrument_var.get.return_value = "N1 / Alliance"; ui.empower_method_var.get.return_value = "SSM1"
chrom.messagebox = MagicMock(); chrom.messagebox.askyesno.return_value = False
plugin._empower_start_sequence(ui); time.sleep(0.1)
check("Empower: nothing injected without confirmation", not any(c[0] == "run" for c in calls))
chrom.messagebox.askyesno.return_value = True
plugin._empower_start_sequence(ui); time.sleep(0.2)
check("Empower: run request after confirmation", ("run", "SSM1", "N1", "Alliance") in calls)

# ---------------------------------------------------------------- MoNA
lib = chrom.MoNASpectralLibrary()
asked = []
record = {"id": "MoNA-1", "spectrum": "77.0:100.000000 91.0:40", "metaData": [{"name": "instrument", "value": "QTOF"}],
          "compound": [{"names": [{"name": "X"}], "inchiKey": "KEY", "metaData": [{"name": "molecular formula", "value": "C6H6"}]}]}
def request(path, body=None):
    asked.append((path, body))
    return [{"hit": record, "score": 0.91}] if body else record
lib._request = request
hits = lib.search_by_peaks([(91.0, 40), (77.0, 100), (80.0, 0)], precursor_mz=105.0)
check("MoNA similarity request", asked[0][0] == "/similarity/search?size=20"
      and asked[0][1]["spectrum"] == "77.000000:100 91.000000:40" and asked[0][1]["precursorMZ"] == 105.0)
check("MoNA hit fields", hits[0]["name"] == "X" and hits[0]["formula"] == "C6H6" and hits[0]["score"] == 0.91)
check("MoNA full spectrum parsed", lib.get_spectrum_by_id("MoNA-1")["peaks"][1] == {"mz": 91.0, "intensity": 40.0})
def boom(*a, **k): raise OSError("offline")
lib._request = boom
check("MoNA failure is not 'no match'", lib.search_by_peaks([(1, 1)]) is None and "offline" in lib.last_error)

# ---------------------------------------------------------------- factory
for m in ("Gamry", "Neware", "Maccor", "CHI"):
    check(f"{m} without an address: file import", isinstance(ec.create_instrument(m), ec.FileImportOnlyWrapper))
ec._have = lambda name: True
limits = dict(v_max=5, v_min=-5, i_max=1, t_max=60)

# ---------------------------------------------------------------- Zahner Thales
log = []
class Term:
    def connectToTerm(self, host): log.append(("term", host))
    def disconnectFromTerm(self): log.append(("bye",))
class Mode: POTMODE_POTENTIOSTATIC, POTMODE_GALVANOSTATIC = "pot", "gal"
class Script:
    def __init__(self, term): pass
    def __getattr__(self, name):
        def f(*a):
            log.append((name,) + a)
            return {"getSerialNumber": "123", "getDeviceName": "Zennium", "getPotential": 0.2,
                    "getCurrent": 1e-3, "getImpedance": complex(10, -2)}.get(name)
        return f
fake_module("thales_remote"); fake_module("thales_remote.connection", ThalesRemoteConnection=Term)
fake_module("thales_remote.script_wrapper", ThalesRemoteScriptWrapper=Script, PotentiostatMode=Mode)
z = ec.create_instrument("Zahner", ip="10.0.0.2")
ok, msg = z.connect()
check("Thales connects", ok and z.serial == "123")
check("Thales CA", z.set_ca_params(0.2, 0.05, 100) and z.start() and wait(z) and len(z.fetch_data()["voltage_V"]) > 0
      and log[-1] == ("disablePotentiostat",))
check("Thales EIS", z.set_eis_params(1000, 10, 2, 0.01, 0.1) and z.start() and wait(z)
      and len(z.fetch_eis_data()["frequency_Hz"]) == 5 and z.fetch_eis_data()["impedance_imag_Ohm"][0] == -2
      and ("setAmplitude", 0.01) in log)
check("Thales CV not offered", z.set_cv_params(0, 1, -1, 50) is False and z.set_eis_params(1e3, 1, mode="GEIS") is False)
meas = ec.EchemMeasurement(timestamp=__import__("datetime").datetime.now(), sample_id="a", instrument="Zahner",
                           **{k: v for k, v in z.fetch_eis_data().items() if k in
                              ("frequency_Hz", "impedance_real_Ohm", "impedance_imag_Ohm")})
check("EIS reaches the exported row", meas.to_dict()["EIS_points"] == "5")
# the acquisition loop keeps an EIS-only run
loop = MagicMock(); loop.acquisition_active = True; loop.current_instrument = z
loop.sample_id_var.get.return_value = "s"; loop.current_measurement = None
ec.ElectrochemistrySuitePlugin = getattr(ec, "ElectrochemistrySuitePlugin", None)
ui_cls = next(c for c in vars(ec).values() if isinstance(c, type) and "_acquisition_loop" in vars(c))
ui_cls._acquisition_loop(loop)
check("acquisition loop keeps EIS-only data", loop.current_measurement is not None
      and len(loop.current_measurement.frequency_Hz) == 5)
z.disconnect()
check("Thales disconnects", log[-1] == ("bye",))

# ---------------------------------------------------------------- Neware
nlog, states = [], []
class FakeSock:
    def settimeout(self, t): pass
class NewareAPI:
    def __init__(self, ip, port): self.neware_socket, self.channel_map = FakeSock(), {}; nlog.append((ip, port))
    def connect(self): self.channel_map = {"21-1-10": {}, "21-1-2": {}}
    def disconnect(self): nlog.append("closed")
    def start(self, pid, sample, xml): nlog.append(("start", pid, sample)); return [{"start": "ok"}]
    def inquire(self, pid):
        states.append(1)
        return {pid: {"workstatus": "working" if len(states) < 3 else "finish", "voltage": 3.7, "current": 0.5}}
    def stop(self, pid): return [{"stop": "false"}]
fake_module("aurora_neware", NewareAPI=NewareAPI)
n = ec.create_instrument("Neware", ip="10.0.0.3")
check("Neware connects, channels in numeric order", n.connect()[0] and n.pipelines == ["21-1-2", "21-1-10"]
      and nlog[0] == ("10.0.0.3", 502))
xml = os.path.join(tempfile.mkdtemp(), "p.xml"); open(xml, "w").write("<x/>")
n.POLL_S = 0.01; n.set_safety_limits(**limits)
check("Neware protocol run", n.set_protocol(xml, "cell1", "21-1-2") and n.start() and wait(n) and not n.last_error
      and ("start", "21-1-2", "cell1") in nlog and len(n.fetch_data()["voltage_V"]) == 2)
try:
    n._request_stop(); raised = False
except RuntimeError:
    raised = True
check("Neware unconfirmed stop is an error", raised)
sock = MagicMock(); sock.recv.return_value = b""
try:
    ec._SocketGuard(sock).recv(10); raised = False
except ConnectionError:
    raised = True
check("closed Neware socket raises instead of looping", raised)

# ---------------------------------------------------------------- Maccor
mlog, mstat = [], []
class CyclerInterface:
    def __init__(self, cfg): mlog.append(cfg)
    def get_num_channels(self): return 8
class ChannelInterface:
    def __init__(self, cfg): mlog.append(cfg)
    def start_test_with_procedure(self): return True
    def read_channel_status(self):
        mstat.append(1)
        return {"Stat": 2 if len(mstat) < 3 else 4, "Voltage": 3.6, "Current": 1.0, "TestTime": float(len(mstat))}
    def reset_channel(self): return True
fake_module("pymacnet", CyclerInterface=CyclerInterface, ChannelInterface=ChannelInterface)
fake_module("pymacnet.messages", status_dictionary={2: "Active", 4: "Completed"})
mc = ec.create_instrument("Maccor", ip="10.0.0.4")
check("Maccor connects", mc.connect()[0] and mc.channels == 8 and mlog[0]["json_msg_port"] == 57570)
check("Maccor needs a procedure", mc.start() is False)
mc.POLL_S = 0.01; mc.set_safety_limits(**limits); mc.select_channel(3)
check("Maccor procedure run", mc.set_procedure("proc.000", "t1", 2.0) and mc.start() and wait(mc) and not mc.last_error
      and len(mc.fetch_data()["current_A"]) == 3 and mlog[-1]["channel"] == 3 and mlog[-1]["i_min_safety_limit_a"] == 1)

# ---------------------------------------------------------------- CHI
macros = []
class Macro:
    def __init__(self, *a): self.a = a; self.text = "tech=cv\nrun\n"; macros.append(a)
load = lambda name, folder, model: types.SimpleNamespace(
    E=ec.np.array([0.0, 0.1]), t=ec.np.array([0.1, 0.2]), i=ec.np.array([[1e-6], [2e-6]]))
fake_module("hardpotato"); fake_module("hardpotato.load_data", CV=load, CA=load, LSV=load)
fake_module("hardpotato.chi760e", CV=Macro, CA=Macro, LSV=Macro)
chi_dir = tempfile.mkdtemp(); exe = os.path.join(chi_dir, "chi760e.exe"); open(exe, "w").close()
ec.IS_WINDOWS = True
write_data = [True]
class Proc:
    def __init__(self, cmd):
        self.cmd = cmd
        path = cmd.split('/runmacro:"')[1].rstrip('"')
        assert os.path.isfile(path)
        if write_data[0]: open(path[:-4] + ".txt", "w").write("x")
    def poll(self): return 0
    def terminate(self): pass
ec.subprocess.Popen, real_popen = Proc, ec.subprocess.Popen
c = ec.create_instrument("CHI", port=exe)
check("CHI software found", c.connect()[0] and c.model == "CHI760e")
c.folder = chi_dir; c.set_safety_limits(**limits); c.set_safety_limits(i_max=0.02)
check("CHI CV run", c.set_cv_params(0, 0.5, -0.5, 100, 1) and c.start() and wait(c) and not c.last_error
      and list(c.fetch_data()["voltage_V"]) == [0.0, 0.1] and macros[-1][7] == 0.1)
write_data[0] = False; time.sleep(1.1)
check("CHI without a data file is an error", c.set_ca_params(0.2, 1, 10) and c.start() and wait(c)
      and "no data file" in c.last_error and not c.fetch_data())
ec.subprocess.Popen = real_popen

# ---------------------------------------------------------------- Ivium impedance points
iv = ec.IviumWrapper(); iv.connected = True; iv.safety_limits = dict(limits)
pts = [(10.0, -3.0, 100.0), (8.0, -1.0, 1000.0)]
iv._pv = MagicMock(); iv._pv.get_device_status.side_effect = [(2, ""), (1, "")]
iv._pv.get_available_data_points_number.return_value = 2
iv._pv.get_data_point.side_effect = lambda k: pts[k - 1]
iv._run_method()
check("Ivium impedance points stored as EIS", list(iv.fetch_eis_data()["frequency_Hz"]) == [100.0, 1000.0]
      and not iv.fetch_data())

print("ALL OK" if not bad else "SOME FAILED: " + ", ".join(bad))
sys.exit(1 if bad else 0)
