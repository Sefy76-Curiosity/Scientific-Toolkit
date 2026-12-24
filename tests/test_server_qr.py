"""The QR code in the Server Mode window: it must decode back to the address, and never contain the password."""
import os, sys, types, importlib.util
root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(root_dir); sys.path.insert(0, root_dir)
try:
    import fastapi, uvicorn, segno, cv2, numpy as np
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
p = sm.ServerModePlugin(app); p.password = "very-secret-pw"; p.open_window(); p.window.update()
shown = []
sm.messagebox.showinfo = lambda *a, **k: shown.append(a)
check("address box shows a hint, not a blank, while stopped", p.url_var.get() == sm.URL_HINT)
check("Open, Copy and QR are disabled while stopped", all(str(b.cget("state")) == "disabled" for b in p.url_btns))
p._show_qr(); check("QR before starting says to start the server", shown and "Start the server first" in shown[0][1])
p.running = True; p.lan_var.set(True); shown.clear(); p._show_qr()
check("LAN ticked after the server started says to restart it", shown and "Stop server" in shown[0][1])
p.running, p.allow_lan, p.port = True, True, 8123
p._on_started(); check("Open, Copy and QR are enabled once running", all(str(b.cget("state")) == "normal" for b in p.url_btns) and p.url_var.get().startswith("http"))
url = p._phone_url(); check("network address is used when LAN access is on", url.startswith("http://") and url.endswith(":8123"))
p.ngrok_tunnel = types.SimpleNamespace(public_url="https://abc-123.ngrok-free.app")
check("the https tunnel address wins when the tunnel runs", p._phone_url() == "https://abc-123.ngrok-free.app")
p._show_qr(); root.update()
win = [w for w in p.window.winfo_children() if isinstance(w, tk.Toplevel) and w.title() == "Scan with the phone"][0]
cv = [w for w in win.winfo_children() if isinstance(w, tk.Canvas)][0]
m = p._qr_matrix
check("canvas holds one square per dark module", len(cv.find_all()) == sum(map(sum, m)))
q, s = 4, 6
img = np.full(((len(m) + 2 * q) * s,) * 2, 255, np.uint8)
for y, row in enumerate(m):
    for x, v in enumerate(row):
        if v: img[(y + q) * s:(y + q + 1) * s, (x + q) * s:(x + q + 1) * s] = 0
text, _, _ = cv2.QRCodeDetector().detectAndDecode(img)
check("a QR reader decodes it to the tunnel address", text == "https://abc-123.ngrok-free.app")
check("the password is not in the code", "secret" not in text)
# segno missing: the plugin offers to install it, and shows the code once that has worked
real = sm.segno; sm.segno = None; asked = []; calls = []
sm.messagebox.askyesno = lambda *a, **k: (asked.append(a), True)[1]
import features.dependency_installer as di
di.install_packages = lambda parent, pk, cb: (calls.append(pk), cb(True, ""))
n_before = len([w for w in p.window.winfo_children() if isinstance(w, tk.Toplevel)])
p._show_qr(); root.update()
check("without segno it asks, installs it, then shows the code", asked and calls == [["segno"]] and sm.segno is not None
      and len([w for w in p.window.winfo_children() if isinstance(w, tk.Toplevel)]) == n_before + 1)
root.destroy()
print("%d failed" % len(fails)); sys.exit(1 if fails else 0)
