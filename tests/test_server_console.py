"""Server Mode as a console tab: runs on after switching away, screen rebuilt on return, no extra window."""
import os, sys, time, types, importlib.util, tempfile, urllib.request, json, threading
root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(root_dir); sys.path.insert(0, root_dir)
try:
    import fastapi, uvicorn
except ImportError as e:
    print("SKIP:", e); sys.exit(0)
import tkinter as tk
import ttkbootstrap as ttk
from data_hub import DataHub
from ui.center_panel import CenterPanel
if tk.TkVersion >= 9:
    tk.Variable.trace = lambda self, mode, cb: self.trace_add({"w": "write", "r": "read", "u": "unset"}.get(mode, mode), cb)
spec = importlib.util.spec_from_file_location("sm", "plugins/add-ons/server_mode.py")
sm = importlib.util.module_from_spec(spec); spec.loader.exec_module(sm)
fails = []
def check(l, c):
    if not c: fails.append(l)
    print(("ok   " if c else "FAIL ") + l)
root = ttk.Window(themename="darkly"); root.geometry("1100x700+0+0")
hub = DataHub(); hub.add_samples([{"Sample_ID": "a", "Zr_ppm": "1"}])
app = types.SimpleNamespace(data_hub=hub, root=root, settings=None, update_pagination=lambda *a, **k: None, update_selection=lambda *a, **k: None,
        right=types.SimpleNamespace(classification_results=[], all_mode=False, all_results=None),
        color_manager=types.SimpleNamespace(get_all_classifications=lambda: [], get_color=lambda *a, **k: "#333"))
cp = CenterPanel(root, app); cp.frame.pack(fill=tk.BOTH, expand=True); app.center = cp
class Dummy:                                   # a second console to switch to
    def create_tab(self, parent): ttk.Label(parent, text="other console").pack()
cp.add_console_plugin("Other", "X", Dummy())
r = sm.register_plugin(app)
check("register_plugin hands the plugin to the console area (returns None)", r is None and any(n == "Server" for n, _, _ in cp.console_plugins))
inst = [i for n, _, i in cp.console_plugins if n == "Server"][0]
root.update()
check("selecting the Server console shows its screen inside the console area", cp.select_console("Server") and (root.update() or True) and inst._window_alive() and str(inst.window).startswith(str(cp.console_container)))
if os.environ.get("SHOT"):
    root.update(); time.sleep(0.5); root.update()
    from PIL import ImageGrab; ImageGrab.grab().save(os.environ["SHOT"])
check("no separate window was opened", not [w for w in root.winfo_children() if isinstance(w, tk.Toplevel)])
port = sm.next_free_port(8800); inst.port_var.set(str(port)); inst.password_var.set("console-pw"); inst.start_server()
def spin(c, t=10):
    t0 = time.time()
    while time.time() - t0 < t:
        root.update()
        if c(): return True
        time.sleep(0.05)
    return False
check("server starts from the console", spin(lambda: inst.running))
cp.select_console("Other"); root.update()
check("switching to another console removes the screen but not the server", not inst._window_alive() and inst.running)
res = []
def call():
    rq = urllib.request.Request(f"http://127.0.0.1:{port}/api/login", data=json.dumps({"password": "console-pw"}).encode(), headers={"Content-Type": "application/json"})
    tok = json.load(urllib.request.urlopen(rq, timeout=3))["token"]
    rq = urllib.request.Request(f"http://127.0.0.1:{port}/api/info", headers={"Authorization": "Bearer " + tok})
    res.append(urllib.request.urlopen(rq, timeout=5).status)
th = threading.Thread(target=call); th.start(); spin(lambda: not th.is_alive(), 8)
check("the page still works while another console is shown", res == [200])
cp.select_console("Server"); root.update()
check("coming back rebuilds the screen showing it is running, with the address", inst._window_alive() and inst.status_var.get() == "Server running" and str(port) in inst.url_var.get() and str(inst.stop_btn["state"]) == "normal")
inst.show_interface(); root.update()
check("show_interface() brings the console forward instead of a new window", not [w for w in root.winfo_children() if isinstance(w, tk.Toplevel)])
inst.stop(); spin(lambda: not inst.running)
check("stop() ends the server", not inst.running)
root.destroy()
print("%d failed" % len(fails)); sys.exit(1 if fails else 0)
