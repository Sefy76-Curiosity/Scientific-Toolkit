"""Ticking 'Allow other computers on my network' on a running server restarts it by itself, with the network address."""
import os, sys, time, types, importlib.util, urllib.request
root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(root_dir); sys.path.insert(0, root_dir)
try:
    import fastapi, uvicorn
except ImportError as e:
    print("SKIP:", e); sys.exit(0)
import tkinter as tk
spec = importlib.util.spec_from_file_location("sm", "plugins/add-ons/server_mode.py")
sm = importlib.util.module_from_spec(spec); spec.loader.exec_module(sm)
fails = []
def check(l, c):
    if not c: fails.append(l)
    print(("ok   " if c else "FAIL ") + l)
root = tk.Tk()
app = types.SimpleNamespace(root=root, data_hub=types.SimpleNamespace(register_observer=lambda o: None, get_all=lambda: []))
p = sm.ServerModePlugin(app); p.open_window()
port = sm.next_free_port(8400); p.port_var.set(str(port)); p.password_var.set("restart-pw")
def spin(cond, t=10):
    t0 = time.time()
    while time.time() - t0 < t:
        root.update()
        if cond(): return True
        time.sleep(0.05)
    return False
def get(host):
    try: return urllib.request.urlopen(f"http://{host}:{port}/api/status", timeout=3).status
    except Exception: return None
p.start_server()
check("server starts on this computer only", spin(lambda: p.running) and p.url_var.get() == f"http://localhost:{port}" and not p.allow_lan)
ip = sm.lan_ip()
if ip != "127.0.0.1":
    check("not reachable by the network address yet", get(ip) is None)
    p.lan_var.set(True)
    check("ticking the box restarts the server by itself", spin(lambda: p.running and p.allow_lan, 15))
    check("the address box now shows the network address, not localhost", p.url_var.get() == f"http://{ip}:{port}")
    check("and the server answers on that address", get(ip) == 200)
    check("the QR code is now offered", p._phone_url() == f"http://{ip}:{port}")
    p.lan_var.set(False)
    check("unticking restarts it as this-computer-only", spin(lambda: p.running and not p.allow_lan, 15) and get(ip) is None and get("127.0.0.1") == 200)
else:
    print("note: no network address on this machine; LAN part skipped")
p.stop_server(); spin(lambda: not p.running)
check("stopping does not restart it", spin(lambda: False, 1.5) is False and not p.running)
root.destroy()
print("%d failed" % len(fails)); sys.exit(1 if fails else 0)
