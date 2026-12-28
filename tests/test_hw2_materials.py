"""Park SmartScan (SmartRemote) connect/acquire against a fake library (no hardware, no network)."""
import sys
import types

from hwpanel_helper import load_suite, Check

check = Check()
state = {"connect": "true", "raise": False, "options": {}, "addresses": [], "closed": 0}


class Sock:
    def setsockopt(self, k, v): state["options"][k] = v
    def close(self): state["closed"] += 1


class SmartRemote:
    address = "tcp://localhost:5581"

    def __init__(self): self.connect_socket()

    def connect_socket(self):
        state["addresses"].append(self.address)
        self.socket, self.context = Sock(), types.SimpleNamespace(term=lambda: None)

    def check_connection(self):
        if state["raise"]:
            raise TimeoutError("timed out")
        return state["connect"]

    def query_scan_status(self): return "false"

    def query_geometry(self):
        return {"pixelHeight": 256, "pixelWidth": 512, "width": 10.0, "height": 5.0}


fake = types.ModuleType("SmartRemote")
fake.SmartRemote = SmartRemote
zmq = types.ModuleType("zmq")
zmq.RCVTIMEO, zmq.SNDTIMEO, zmq.LINGER = 27, 28, 17
sys.modules["SmartRemote"], sys.modules["zmq"] = fake, zmq

m = load_suite("materials_characterization_unified_suite")
suite = m.__dict__[next(n for n, v in vars(m).items() if isinstance(v, type) and "_hw_try_connect" in vars(v))]
app = suite.__new__(suite)
app.hw_model_var = types.SimpleNamespace(get=lambda: "Park NX10 (Ethernet)")

ok, msg, drv = app._hw_try_connect("AFM", "Park NX10 (Ethernet)", "COM1")
check("connects on a real reply", ok and state["addresses"][-1] == "tcp://localhost:5581")
check("receive timeout set", state["options"].get(27) == 5000)
try:
    app._hw_read_from_driver("AFM", drv, "s1", 1, "10", "5")
    check("acquire makes no data", False)
except RuntimeError as e:
    check("acquire reports SmartScan's reply, no data", "512x256" in str(e) and "Import File" in str(e))
drv.close()
check("close closes the socket", state["closed"] == 1)

app._hw_try_connect("AFM", "Park NX10 (Ethernet)", "192.168.0.5")
check("host gets the default port", state["addresses"][-1] == "tcp://192.168.0.5:5581")
state["connect"] = "false"
ok, msg, drv = app._hw_try_connect("AFM", "Park NX10 (Ethernet)", "host:9")
check("'false' is not connected", not ok and drv is None and state["addresses"][-1] == "tcp://host:9")
state["connect"], state["raise"] = "true", True
ok, msg, drv = app._hw_try_connect("AFM", "Park NX10 (Ethernet)", "")
check("no reply is not connected", not ok and drv is None)

sys.modules["SmartRemote"] = None
ok, msg, drv = app._hw_try_connect("AFM", "Park NX10 (Ethernet)", "")
check("missing library is reported", not ok and "pip install smartremote pyzmq" in msg)
check("optional lists the packages", {"smartremote", "pyzmq"} <= set(m.PLUGIN_INFO["optional"]))
check.finish()
