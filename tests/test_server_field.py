"""Server Mode, phone side: installable-app files, photo upload, record sync (no duplicates, no bad input)."""
import os, sys, time, types, json, struct, zlib, tempfile, threading, importlib.util
from pathlib import Path
root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(root_dir); sys.path.insert(0, root_dir)
try:
    import fastapi, uvicorn, httpx
except ImportError as e:
    print("SKIP:", e); sys.exit(0)
import tkinter as tk
from fastapi.testclient import TestClient
spec = importlib.util.spec_from_file_location("sm", "plugins/add-ons/server_mode.py")
sm = importlib.util.module_from_spec(spec); spec.loader.exec_module(sm)

fails = []
def check(l, c):
    if not c: fails.append(l)
    print(("ok   " if c else "FAIL ") + l)

class Hub:
    def __init__(self): self.rows = [{"Sample_ID": "A1", "Zr_ppm": 5}]; self.id_to_index = {"A1": 0}; self.observers = []
    def get_all(self): return self.rows
    def register_observer(self, o): self.observers.append(o)
    def add_samples(self, new):
        for r in new:
            self.id_to_index.setdefault(r.get("Sample_ID", f"SAMPLE_{len(self.rows)+1:04d}"), len(self.rows))
            self.rows.append(r)
        for o in self.observers: o.on_data_changed()
        return len(new)
refreshed = []
root = tk.Tk()
app = types.SimpleNamespace(root=root, data_hub=Hub(), center=types.SimpleNamespace(_refresh=lambda: refreshed.append(1)))
tmp = Path(tempfile.mkdtemp(prefix="tk_field_"))
p = sm.ServerModePlugin(app); p.password = "secret-pw"
p.photo_dir = tmp / "field_photos"; p.state_file = tmp / "config" / "synced.json"; p.synced = None
stop = threading.Event()
def pump():                                    # stands in for the Tk loop that runs the queued work
    while not stop.is_set():
        try: p._ui_q.get(timeout=0.05)()
        except Exception: pass
threading.Thread(target=pump, daemon=True).start()
c = TestClient(p._create_app())
H = {"Authorization": "Bearer " + c.post("/api/login", json={"password": "secret-pw"}).json()["token"]}

def png(n):
    raw = b"".join(b"\x00" + b"\x10\x20\x30" * n for _ in range(n))
    def ch(k, d): return struct.pack(">I", len(d)) + k + d + struct.pack(">I", zlib.crc32(k + d) & 0xffffffff)
    return b"\x89PNG\r\n\x1a\n" + ch(b"IHDR", struct.pack(">IIBBBBB", n, n, 8, 2, 0, 0, 0)) + ch(b"IDAT", zlib.compress(raw)) + ch(b"IEND", b"")
JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 200 + b"\xff\xd9"

# ---- the installable app (public, no data) ----
m = c.get("/manifest.webmanifest")
check("manifest is public and describes an app", m.status_code == 200 and m.json()["display"] == "standalone" and m.json()["start_url"] == "/")
for n in (192, 512):
    r = c.get(f"/icon-{n}.png")
    ok = r.status_code == 200 and r.content[:8] == b"\x89PNG\r\n\x1a\n" and struct.unpack(">II", r.content[16:24]) == (n, n)
    check(f"icon {n} is a {n}x{n} PNG", ok)
check("other icon sizes are refused", c.get("/icon-64.png").status_code == 404)
sw = c.get("/sw.js")
check("service worker is served as script, may control the whole site", sw.status_code == 200 and "javascript" in sw.headers["content-type"] and sw.headers.get("service-worker-allowed") == "/")
check("service worker never caches the API", 'pathname.startsWith("/api/")' in sw.text and "__VER__" not in sw.text)
check("page carries the marker the service worker checks", c.get("/").headers.get("x-toolkit-app") == "field")
check("none of the public files holds table data", "A1" not in (m.text + sw.text + c.get("/").text))

# ---- sending needs a login ----
body = {"rows": [{"cid": "rec-0001-aaaa", "values": {"Sample_ID": "F1"}}]}
check("append needs a login", c.post("/api/append", json=body).status_code == 401)
check("photo upload needs a login", c.post("/api/photo/pic-00000001", content=JPG).status_code == 401)

# ---- photos ----
r = c.post("/api/photo/pic-00000001", content=JPG, headers=H)
check("a JPEG is stored", r.status_code == 200 and (p.photo_dir / "pic-00000001.jpg").read_bytes() == JPG)
check("a PNG is stored", c.post("/api/photo/pic-00000002", content=png(8), headers=H).status_code == 200 and (p.photo_dir / "pic-00000002.png").exists())
check("sending the same picture again is harmless", c.post("/api/photo/pic-00000001", content=JPG, headers=H).status_code == 200)
check("a non-picture is refused", c.post("/api/photo/pic-00000003", content=b"<script>alert(1)</script>", headers=H).status_code == 400)
check("a path in the picture id is refused", c.post("/api/photo/..%2Fevil", content=JPG, headers=H).status_code in (400, 404))
check("nothing escaped the picture folder", sorted(f.name for f in tmp.rglob("*") if f.is_file() and f.suffix in (".jpg", ".png")) == ["pic-00000001.jpg", "pic-00000002.png"])
big = c.post("/api/photo/pic-00000004", content=b"\xff\xd8\xff" + b"0" * (sm.MAX_PHOTO_BYTES + 10), headers=H)
check("an oversized picture is refused", big.status_code == 413)

# ---- records ----
rec = {"cid": "rec-0001-aaaa", "values": {"Sample_ID": "F1", "Latitude": "32.1", "Notes": "  cobble  ", "empty": "", "_hidden": "x"}, "photos": ["pic-00000001", "pic-00000002"]}
r = c.post("/api/append", json={"rows": [rec]}, headers=H).json()["results"]
row = app.data_hub.rows[-1]
check("a record is added once", r == [{"cid": "rec-0001-aaaa", "status": "added"}] and len(app.data_hub.rows) == 2)
check("values are trimmed; empty and _private fields are dropped", row["Notes"] == "cobble" and "empty" not in row and "_hidden" not in row)
check("Photo column lists the stored pictures", row["Photo"] == "field_photos/pic-00000001.jpg; field_photos/pic-00000002.png")
check("the table view was refreshed", refreshed)
again = c.post("/api/append", json={"rows": [rec]}, headers=H).json()["results"]
check("sending the same record again adds nothing", again[0]["status"] == "duplicate" and len(app.data_hub.rows) == 2)
p2 = sm.ServerModePlugin(app); p2.state_file = p.state_file; p2.photo_dir = p.photo_dir
check("the sent list survives a restart", "rec-0001-aaaa" in p2._load_synced())

r = c.post("/api/append", json={"rows": [{"cid": "rec-0002-bbbb", "values": {"Sample_ID": "A1"}}]}, headers=H).json()["results"][0]
check("a Sample_ID that is already in the table is added but flagged", r["status"] == "added" and "already" in r["warning"])
r = c.post("/api/append", json={"rows": [{"cid": "rec-0003-cccc", "values": {"Notes": "no id"}}]}, headers=H).json()["results"][0]
check("a record without Sample_ID is accepted (the table numbers it)", r["status"] == "added")
res = c.post("/api/append", json={"rows": [
    {"cid": "rec-0004-dddd", "values": {"a": "1"}, "photos": ["pic-99999999"]},
    {"cid": "bad id!", "values": {"a": "1"}},
    {"cid": "rec-0005-eeee", "values": {}},
    {"cid": "rec-0006-ffff", "values": {"a": "1"}, "photos": ["../../x"]},
]}, headers=H).json()["results"]
check("a missing picture, a bad id, an empty record and a bad picture id are each refused", [x["status"] for x in res] == ["error"] * 4)
n = len(app.data_hub.rows)
res = c.post("/api/append", json={"rows": [{"cid": "rec-0004-dddd", "values": {"a": "1"}, "photos": ["pic-00000001"]}]}, headers=H).json()["results"][0]
check("a refused record can be sent again later", res["status"] == "added" and len(app.data_hub.rows) == n + 1)
check("nothing in a value is run or kept as an object", c.post("/api/append", json={"rows": [{"cid": "rec-0007-gggg", "values": {"x": {"a": 1}, "y": [1], "z": 5, "w": None}}]}, headers=H).json()["results"][0]["status"] == "added"
      and app.data_hub.rows[-1] == {"z": "5"})
check("too many records in one request is refused", c.post("/api/append", json={"rows": [{"cid": f"rec-{i:08d}", "values": {"a": "1"}} for i in range(201)]}, headers=H).status_code == 400)
check("empty body is refused", c.post("/api/append", json={"rows": []}, headers=H).status_code == 400)
check("the page sees the new rows as a revision change", p.revision >= 5)

stop.set(); root.destroy()
print("%d failed" % len(fails)); sys.exit(1 if fails else 0)
