"""'Phone cannot connect?' help window, address list, firewall text, and the ngrok 'schemes' error message."""
import os, sys, types, importlib.util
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
ips = sm.candidate_ips()
check("address list has no loopback or link-local entries", all(not i.startswith(("127.", "169.254.")) for i in ips))
check("firewall help names a concrete step", "port" in sm.firewall_help(8000).lower() or "8000" in sm.firewall_help(8000))
e = sm.ngrok_friendly_error('invalid endpoint configuration pg=/api/endpoints err="field schemes not found in type config.Endpoint"')
check("old-agent ngrok error is explained with the fix", "pip install --upgrade pyngrok" in e and "schemes" not in e.split("\n")[0])
root = tk.Tk()
app = types.SimpleNamespace(root=root, data_hub=types.SimpleNamespace(register_observer=lambda o: None, get_all=lambda: []))
p = sm.ServerModePlugin(app); p.open_window()
def help_text():
    before = set(root.winfo_children())
    p._show_connect_help(); root.update()
    w = [c for c in root.winfo_children() if c not in before and isinstance(c, tk.Toplevel)] or [c for c in p.window.winfo_children() if isinstance(c, tk.Toplevel)]
    t = [x for x in w[-1].winfo_children() if isinstance(x, tk.Text)][0].get("1.0", "end"); w[-1].destroy(); return t
t = help_text()
check("help says to start the server when it is stopped", "not running" in t)
check("help mentions Wi-Fi, firewall and the status address to test", "SAME Wi-Fi" in t and "Firewall" in t and "/api/status" in t and "ngrok" in t)
port = sm.next_free_port(8500); p.port_var.set(str(port)); p.password_var.set("help-test-pw"); p.lan_var.set(True); p.start_server()
import time
t0 = time.time()
while not p.running and time.time() - t0 < 10: root.update(); time.sleep(0.05)
t = help_text()
check("running + LAN: self-test line lists each address", ("answers" in t) or not ips)
if ips: check("self-test reports the server answering on the network address", f"answers:  http://{ips[0]}:{port}" in t)
p.stop_server(); root.update(); root.destroy()
print("%d failed" % len(fails)); sys.exit(1 if fails else 0)
