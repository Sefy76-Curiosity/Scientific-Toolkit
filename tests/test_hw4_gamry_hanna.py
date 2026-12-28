"""Gamry CV (fake toolkitpy in a real subprocess), Hanna pH 212/213 and HI21/HI22 (fake ports)."""
import os, sys, tempfile, textwrap
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hwpanel_helper import load_suite

bad = []
def check(name, ok):
    print("OK  " if ok else "FAIL", name)
    if not ok:
        bad.append(name)

sol = load_suite("solution_chemistry_unified_suite")
echem = load_suite("electrochemistry_unified_suite")

class Port:
    replies, sent = {}, []
    def __init__(self, port, baud, **kw):
        self.cmd = b""
    def reset_input_buffer(self): pass
    def write(self, data):
        Port.sent.append(data); self.cmd = data
    def read_until(self, end=b"\n", size=None):
        return Port.replies.get(self.cmd, b"")
    def close(self): pass
    is_open = True

sol.SERIAL_OK = True
sol.serial = type("S", (), {"Serial": Port})
Port.replies = {b"\x10TM?\r": b"25.0\r", b"\x10pH?\r": b" 7.01\r"}
d = sol.InstrumentFactory.create_driver("pH 212", "X")
check("pH 212 connects, DLE + command + CR", d.connect()[0] and Port.sent[0] == b"\x10TM?\r")
check("pH 212 reading", d.read() == {"pH": 7.01, "Temp_C": 25.0})
Port.replies[b"\x10pH?\r"] = b"ERR 6\r"; Port.replies[b"\x10MV?\r"] = b"-125.4\r"
check("pH 213 in mV range", d.read() == {"ORP_mV": -125.4, "Temp_C": 25.0})
Port.replies[b"\x10pH?\r"] = b"ERR 1\r"
check("out of range gives nothing", d.read() is None)
check("CAN gives nothing", d.parse(b"\x18") is None)

Port.replies = {b"00TMR\r": b"00\x0224.5C\x03", b"00PHR\r": b"00\x027.20N\x03", b"03TMR\r": b"03\x0220.0\x03",
                b"03MVR\r": b"03\x02-350\x03"}
d = sol.InstrumentFactory.create_driver("HI21 controller", "X")
check("HI21 reading", d.connect()[0] and d.read() == {"pH": 7.2, "Temp_C": 24.5})
d = sol.InstrumentFactory.create_driver("HI22 controller", "X#3")
check("HI22 with process ID 3", d.connect()[0] and d.read() == {"ORP_mV": -350.0, "Temp_C": 20.0})

# Gamry: the worker script really runs, against a stand-in toolkitpy
stub = tempfile.mkdtemp()
open(os.path.join(stub, "toolkitpy.py"), "w").write(textwrap.dedent('''
    import os
    PSTATMODE = 1
    LOG = os.path.join(os.path.dirname(__file__), "log")
    def log(t): open(LOG, "a").write(t + "\\n")
    def toolkitpy_init(name): pass
    def enum_sections(): return ["REF600-1"]
    class Data(list):
        class dtype: names = ("time", "vf", "im")
    class Pstat:
        def __init__(self, n): pass
        def signal_r_up_dn(self, *a): log("signal %r" % (a,)); return a
        def set_signal_r_up_dn(self, s): pass
        def init_signal(self): pass
        def set_cell(self, on): log("cell %s" % on)
    class RcvCurve:
        def __init__(self, p, n): self.n = 0
        def run(self, x): pass
        def running(self): self.n += 1; return self.n < 3
        def acq_data(self):
            return Data([{"time": 0.0, "vf": 0.1, "im": 1e-6}, {"time": 0.1, "vf": 0.2, "im": float(os.environ.get("IM", "2e-6"))}])
'''))
os.environ["PYTHONPATH"] = stub
echem.IS_WINDOWS = True
log = lambda: open(os.path.join(stub, "log")).read().split("\n")[:-1]
g = echem.create_instrument("Gamry", port=sys.executable)
ok, msg = g.connect()
check("Gamry connects through the given Python", ok and "REF600-1" in msg)
g.set_cv_params(0, 0.5, -0.5, 100, 2)
g.start(); g._thread.join(30)
data = g.fetch_data()
check("Gamry CV data", list(data["voltage_V"]) == [0.1, 0.2] and list(data["current_A"]) == [1e-6, 2e-6])
check("Gamry signal as in the brochure", "signal ([0.0, 0.5, -0.5, 0.0], [0.1, 0.1, 0.1], [0, 0, 0], 0.002, 2, 1)" in log())
check("Gamry cell switched off after the run", log()[-1] == "cell False")
os.environ["IM"] = "5.0"
g.set_cv_params(0, 0.5, -0.5, 100); g.start(); g._thread.join(30)
check("Gamry over-current cuts the cell and is reported", g.safety_violation and log()[-1] == "cell False")
print("ALL OK" if not bad else "SOME FAILED: " + ", ".join(bad))
sys.exit(1 if bad else 0)
