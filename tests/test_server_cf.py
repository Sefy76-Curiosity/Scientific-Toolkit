"""Free Cloudflare quick tunnel (fake cloudflared) and 'closing the window keeps the server running'."""
import os, sys, time, types, stat, tempfile, importlib.util, urllib.request, json, threading
root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(root_dir); sys.path.insert(0, root_dir)
try:
    import fastapi, uvicorn
except ImportError as e:
    print("SKIP:", e); sys.exit(0)
import tkinter as tk
from tkinter import messagebox
spec = importlib.util.spec_from_file_location("sm", "plugins/add-ons/server_mode.py")
sm = importlib.util.module_from_spec(spec); spec.loader.exec_module(sm)
fails = []
def check(l, c):
    if not c: fails.append(l)
    print(("ok   " if c else "FAIL ") + l)
messagebox.showinfo = lambda *a, **k: None; messagebox.showerror = lambda *a, **k: print("ERR dialog:", a[1][:120]); messagebox.askyesno = lambda *a, **k: True
tmp = tempfile.mkdtemp()
fake = os.path.join(tmp, "cloudflared")
open(fake, "w").write("#!/bin/sh\necho 'INF Requesting new quick Tunnel' >&2\necho 'INF |  https://fake-name-123.trycloudflare.com  |' >&2\nexec sleep 300\n")
os.chmod(fake, 0o755)
check("asset name is chosen for this computer", sm.cloudflared_asset() is None or sm.cloudflared_asset().startswith("cloudflared-"))
check("address pattern finds the tunnel address in cloudflared's log line", sm.CF_RE.search("INF |  https://fake-name-123.trycloudflare.com  |").group(0) == "https://fake-name-123.trycloudflare.com")
root = tk.Tk()
rows = [{"Sample_ID": "a"}]
app = types.SimpleNamespace(root=root, data_hub=types.SimpleNamespace(register_observer=lambda o: None, get_all=lambda: rows, samples=rows, columns=["Sample_ID"]))
p = sm.ServerModePlugin(app); p.open_window()
p._cf_exe = lambda: fake
def spin(cond, t=10):
    t0 = time.time()
    while time.time() - t0 < t:
        root.update()
        if cond(): return True
        time.sleep(0.05)
    return False
port = sm.next_free_port(8700); p.port_var.set(str(port)); p.password_var.set("cf-test-pw")
check("tunnel button is off while the server is stopped", str(p.cf_btn["state"]) == "disabled")
p.start_server(); spin(lambda: p.running)
check("tunnel button is on once the server runs", str(p.cf_btn["state"]) == "normal")
p.start_cf()
check("tunnel address is shown", spin(lambda: p.cf_url == "https://fake-name-123.trycloudflare.com"))
check("phone address / QR now use the tunnel", p._phone_url() == "https://fake-name-123.trycloudflare.com")
check("stop button is on, start button off", str(p.cf_stop_btn["state"]) == "normal" and str(p.cf_btn["state"]) == "disabled")
# closing the window must not stop anything
p._on_window_close(); root.update()
check("closing the window hides it", not p.window.winfo_viewable())
def call():
    r = urllib.request.Request(f"http://127.0.0.1:{port}/api/login", data=json.dumps({"password": "cf-test-pw"}).encode(), headers={"Content-Type": "application/json"})
    tok = json.load(urllib.request.urlopen(r, timeout=3))["token"]
    r = urllib.request.Request(f"http://127.0.0.1:{port}/api/info", headers={"Authorization": "Bearer " + tok})
    return urllib.request.urlopen(r, timeout=5).status
res = []
th = threading.Thread(target=lambda: res.append(call())); th.start(); spin(lambda: not th.is_alive(), 8)
check("server still answers with the window hidden", res == [200])
check("tunnel still up", p.cf_proc is not None and p.cf_proc.poll() is None)
p.close(); root.update()
check("close() (called by other Toolkit code) does not stop the server", p.running)
p.open_window(); root.update()
check("opening Server Mode again shows the same window and the tunnel address", p.window.winfo_viewable() and p.cf_url in p.cf_url_var.get())
p.stop_cf()
check("Stop tunnel ends the program", p.cf_proc is None and p.cf_url is None and str(p.cf_btn["state"]) == "normal")
p.stop(); spin(lambda: not p.running, 10)
check("stop() (Toolkit closing) ends the server", not p.running)
root.destroy()
print("%d failed" % len(fails)); sys.exit(1 if fails else 0)
