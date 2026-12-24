"""ngrok part of the Server Mode window: Start only with a token, account links, token never saved, friendly errors."""
import os, sys, time, types, tempfile, importlib.util
from pathlib import Path
root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(root_dir); sys.path.insert(0, root_dir)
try:
    import fastapi, uvicorn, pyngrok
except ImportError as e:
    print("SKIP:", e); sys.exit(0)
import tkinter as tk
from tkinter import ttk
spec = importlib.util.spec_from_file_location("sm", "plugins/add-ons/server_mode.py")
sm = importlib.util.module_from_spec(spec); spec.loader.exec_module(sm)
fails = []
def check(l, c):
    if not c: fails.append(l)
    print(("ok   " if c else "FAIL ") + l)
tmp = Path(tempfile.mkdtemp())
cfg = tmp / "ngrok.yml"
sm.ngrok_config_paths = lambda: [cfg]
os.environ.pop("NGROK_AUTHTOKEN", None)
check("no config file: no token", not sm.ngrok_token_saved())
cfg.write_text("version: 3\nagent:\n  authtoken:\n", encoding="utf-8"); check("empty authtoken line counts as none", not sm.ngrok_token_saved())
cfg.write_text("version: 3\nagent:\n  authtoken: 2abcDEF_ghi\n", encoding="utf-8"); check("saved token is found", sm.ngrok_token_saved())
cfg.unlink(); os.environ["NGROK_AUTHTOKEN"] = "x"; check("NGROK_AUTHTOKEN counts", sm.ngrok_token_saved()); del os.environ["NGROK_AUTHTOKEN"]
check("the 4018 error is turned into steps, not a log dump", "free account" in sm.ngrok_friendly_error("ERR_NGROK_4018 ...\nERROR: x") and "ERR_NGROK" not in sm.ngrok_friendly_error("ERR_NGROK_4018"))

root = tk.Tk()
app = types.SimpleNamespace(root=root, data_hub=types.SimpleNamespace(register_observer=lambda o: None, get_all=lambda: []))
p = sm.ServerModePlugin(app); p.open_window()
def spin(n=15):
    for _ in range(n): root.update(); time.sleep(0.02)
shown = []; sm.messagebox.showerror = lambda *a, **k: shown.append(a)
check("Start tunnel is off before the server runs", str(p.ngrok_btn.cget("state")) == "disabled")
p.running = True; p._update_ngrok_btn()
check("running but no account or token: Start tunnel stays off", str(p.ngrok_btn.cget("state")) == "disabled")
check("the window says what to do", "No ngrok account" in p.ngrok_state_var.get())
opened = []; sm.webbrowser.open = lambda u: opened.append(u)
links = []
def walk(w):
    for c in w.winfo_children():
        if isinstance(c, ttk.Label) and str(c.cget("cursor")) == "hand2": links.append(c)
        walk(c)
walk(p.window)
for l in links: l.event_generate("<Button-1>")
check("the links open the sign-up page, the authtoken page and the page with the fixed address", opened == [sm.NGROK_SIGNUP_URL, sm.NGROK_TOKEN_URL, sm.NGROK_DOMAINS_URL])
p.ngrok_token_var.set("tok-123456"); spin()
check("pasting a token turns Start tunnel on", str(p.ngrok_btn.cget("state")) == "normal")
p.ngrok_token_var.set(""); spin(); check("clearing it turns it off again", str(p.ngrok_btn.cget("state")) == "disabled")

# failing start (what Sefy saw): friendly message, button back, no crash
calls = {}
class FakeNgrok:
    def connect(self, port, bind_tls=False, pyngrok_config=None, **opts):
        calls["opts"] = opts; calls["token"] = pyngrok_config.auth_token; calls["port"] = port
        if calls.get("fail", True): raise Exception("authentication failed ... ERR_NGROK_4018 ...")
        return types.SimpleNamespace(public_url="https://x-1.ngrok-free.app")
    def set_auth_token(self, *a, **k): calls["saved"] = True
    def kill(self): calls["killed"] = True
    def disconnect(self, u): calls["off"] = u
sm.ngrok = FakeNgrok(); p.port = 8123
p.ngrok_token_var.set("tok-123456"); spin(); p.start_ngrok()
t0 = time.time()
while not shown and time.time() - t0 < 5: root.update(); time.sleep(0.05)
check("a refused token shows the plain steps", shown and "free account" in shown[0][1] and "ERR_NGROK" not in shown[0][1])
check("the pasted token was passed for this run only (never saved to disk)", calls.get("token") == "tok-123456" and "saved" not in calls)
check("the half-started agent was stopped", calls.get("killed"))
spin(); check("button is usable again after the failure", str(p.ngrok_btn.cget("state")) == "normal" and p.ngrok_url_var.get() == "Not running")
calls["fail"] = False; p.start_ngrok()
t0 = time.time()
while p.ngrok_tunnel is None and time.time() - t0 < 5: p._pump(); root.update(); time.sleep(0.05)
spin()
check("a working tunnel shows its https address, Start is off, Stop is on", "https://x-1.ngrok-free.app" in p.ngrok_url_var.get()
      and str(p.ngrok_btn.cget("state")) == "disabled" and str(p.ngrok_stop_btn.cget("state")) == "normal")
check("the QR code then uses the tunnel address", p._phone_url() == "https://x-1.ngrok-free.app")
p.stop_ngrok(); time.sleep(0.3)
check("stopping disconnects and ends the agent", calls.get("off") == "https://x-1.ngrok-free.app" and p.ngrok_tunnel is None)

# --- fixed address
check("a bare ngrok address is accepted", sm.clean_domain("https://My-Name.ngrok-free.dev/") == "my-name.ngrok-free.dev")
check("empty means none", sm.clean_domain("  ") == "")
check("something that is not an ngrok address is refused", sm.clean_domain("evil.example.com") is None and sm.clean_domain("ngrok-free.dev.evil.com") is None)
check("the not-known-address error gets plain steps", "fixed address" in sm.ngrok_friendly_error("ERR_NGROK_320 domain not found"))
p.stop_ngrok(); time.sleep(0.3)
shown.clear(); p.ngrok_domain_var.set("nope.example.com"); calls["fail"] = False; calls.pop("opts", None); p.start_ngrok(); spin()
check("a wrong address is refused before anything starts", shown and "ngrok address" in shown[0][1] and "opts" not in calls)
p.settings_file = tmp / "settings.json"
p.ngrok_domain_var.set("https://abc-def.ngrok-free.dev"); p.start_ngrok()
t0 = time.time()
while p.ngrok_tunnel is None and time.time() - t0 < 5: p._pump(); root.update(); time.sleep(0.05)
check("the tunnel is asked for the fixed address", calls.get("opts") == {"url": "https://abc-def.ngrok-free.dev"})
check("the address is remembered for next time (it is not a secret)", p.fixed_domain == "abc-def.ngrok-free.dev" and "abc-def.ngrok-free.dev" in p.settings_file.read_text())
p.stop_ngrok(); time.sleep(0.3)
root.destroy()
print("%d failed" % len(fails)); sys.exit(1 if fails else 0)
