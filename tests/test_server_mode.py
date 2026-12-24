"""Server Mode: API behaviour (TestClient) and a real start / request / stop cycle."""
import os, sys, time, types, json, socket, importlib.util, urllib.request, urllib.error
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

root = tk.Tk()
rows = [{"Sample_ID": f"s{i}", "Zr_ppm": i} for i in range(120)] + [{"Sample_ID": "x", "extra": "<b>hi</b>"}]
class Hub:
    observers = []
    def get_all(self): return rows
    def register_observer(self, o): self.observers.append(o)
    def update_row(self, index, updates):
        rows[index].update(updates)
        for o in self.observers: o.on_data_changed("update", index)
    def add_samples(self, new):
        start = len(rows); rows.extend(new)
        for o in self.observers: o.on_data_changed("samples_added", start, len(new))
        return len(new)
class Eng:
    def get_available_schemes(self): return [{"id": "t", "name": "Test"}]
    def classify_all_samples(self, samples, scheme):
        time.sleep(0.2); return [{"classification": "A" if r.get("Zr_ppm", 0) < 60 else "B", "confidence": 0.9, "derived_fields": {"big": 1}} for r in samples]
imported = []
left = types.SimpleNamespace(import_csv=lambda path, silent=False: imported.append(open(path).read()))
app = types.SimpleNamespace(root=root, data_hub=Hub(), classification_engine=Eng(), left=left)   # note: no .after, like the real app
p = sm.ServerModePlugin(app)
p.password = "secret-pw"
c = TestClient(p._create_app())

check("page is served", "Scientific Toolkit" in c.get("/").text)
check("status is public but says nothing about the data", c.get("/api/status").json() == {"version": sm.PLUGIN_INFO["version"], "auth": True, "stable": False})
p.fixed_domain = "me.ngrok-free.dev"
check("status says 'stable' only on the fixed address", c.get("/api/status", headers={"Host": "me.ngrok-free.dev"}).json()["stable"] is True
      and c.get("/api/status", headers={"Host": "x.trycloudflare.com"}).json()["stable"] is False)
p.fixed_domain = ""
from engines.vendor_godirect import godirect_js
_g = c.get("/vendor/godirect.js")
check("Vernier's bundled library is served without a login, as JavaScript, byte for byte", _g.status_code == 200 and "javascript" in _g.headers["content-type"] and _g.text == godirect_js() and "selectDevice" in _g.text)
check("the app's offline cache list names the library as optional, never required", 'const OPTIONAL = ["/vendor/godirect.js"]' in sm.SW_JS and "/vendor/godirect.js" not in sm.SW_JS.split("const OPTIONAL")[0])
check("data needs a login", c.get("/api/samples").status_code == 401 and c.get("/api/info").status_code == 401
      and c.get("/api/export.csv").status_code == 401 and c.post("/api/classify", json={}).status_code == 401)
check("wrong password refused", c.post("/api/login", json={"password": "nope"}).status_code == 401)
r = c.post("/api/login", json={"password": "secret-pw"}); tok = r.json()["token"]
H = {"Authorization": "Bearer " + tok}
check("login gives a token", r.status_code == 200 and len(tok) > 30)
check("a bogus token is refused", c.get("/api/info", headers={"Authorization": "Bearer abc"}).status_code == 401)
d = c.get("/api/samples?page=1&page_size=50", headers=H).json()
check("paging", d["total"] == 121 and len(d["samples"]) == 50 and d["samples"][0]["Sample_ID"] == "s50")
sm.MAX_PAGE = 10
check("page size is capped", len(c.get("/api/samples?page_size=100000", headers=H).json()["samples"]) == 10)
sm.MAX_PAGE = 500
check("columns are the union over all rows", set(d["columns"]) == {"Sample_ID", "Zr_ppm", "extra"})
rev0 = c.get("/api/info", headers=H).json()["revision"]; p.on_data_changed("samples_updated")
check("revision moves when the table changes", c.get("/api/info", headers=H).json()["revision"] == rev0 + 1)
cl = c.post("/api/classify", json={"scheme": "t"}, headers=H).json()
check("classify returns counts, not every derived field", cl["summary"] == {"A": 61, "B": 60} and "derived_fields" not in cl["results"][0])


# --- editing from a device: cell-level conflict check, locked columns, change log, notice on the PC
import threading
_stop = threading.Event()
def _pump():
    while not _stop.is_set():
        try: p._ui_q.get(timeout=0.05)()
        except Exception: pass
threading.Thread(target=_pump, daemon=True).start()
STATUS = []
app.center = types.SimpleNamespace(set_status=lambda text, kind="info": STATUS.append(text), _refresh=lambda: None)
actor = r.json()["actor"]
check("login gives the device an id", len(actor) == 8)
def edit(**kw):
    kw.setdefault("cid", "e" + os.urandom(6).hex()); return c.post("/api/edit", json={"edits": [kw]}, headers=H).json()["results"][0]
check("edit needs a login", c.post("/api/edit", json={"edits": []}).status_code == 401)
rev1 = c.get("/api/info", headers=H).json()["revision"]
res = edit(sid="s5", index=5, base={"Zr_ppm": "5"}, values={"Zr_ppm": "55"})
check("an edit is applied", res["status"] == "applied" and rows[5]["Zr_ppm"] == "55")
check("the person at the PC is told", any("s5" in x and "Zr_ppm" in x for x in STATUS))
ch = c.get(f"/api/info?since={rev1}", headers=H).json()["changes"]
check("the change log names the row and who did it", ch and ch[-1]["sid"] == "s5" and ch[-1]["by"] == actor and ch[-1]["event"] == "update")
res = edit(sid="s5", index=5, base={"Zr_ppm": "5"}, values={"Zr_ppm": "77"})
check("a cell changed meanwhile is a conflict, nothing applied", res["status"] == "conflict" and res["conflicts"]["Zr_ppm"] == {"theirs": "55", "mine": "77", "base": "5"} and rows[5]["Zr_ppm"] == "55")
res = edit(sid="s5", index=5, base={"Zr_ppm": "55"}, values={"Zr_ppm": "77"})
check("resending with the new base goes through", res["status"] == "applied" and rows[5]["Zr_ppm"] == "77")
res = edit(sid="s5", index=5, base={"Zr_ppm": "5"}, values={"Zr_ppm": "77"})
check("the same value already there is no conflict", res["status"] == "applied")
cid = "dup" + os.urandom(6).hex()
edit(cid=cid, sid="s6", index=6, base={"Zr_ppm": "6"}, values={"Zr_ppm": "60"})
check("a repeated edit is not applied twice", edit(cid=cid, sid="s6", index=6, base={"Zr_ppm": "6"}, values={"Zr_ppm": "61"})["status"] == "duplicate" and rows[6]["Zr_ppm"] == "60")
rows[7]["strat_level"] = "3"
check("computed columns are refused", edit(sid="s7", index=7, base={"strat_level": "3"}, values={"strat_level": "9"})["status"] == "error" and rows[7]["strat_level"] == "3")
check("a row that moved is found by its Sample_ID", edit(sid="s8", index=2, base={"Zr_ppm": "8"}, values={"Zr_ppm": "80"})["status"] == "applied" and rows[8]["Zr_ppm"] == "80")
check("a row that is gone is reported", edit(sid="nope", index=1, base={}, values={"Zr_ppm": "1"})["status"] == "missing")
check("a cell can be emptied", edit(sid="s9", index=9, base={"Zr_ppm": "9"}, values={"Zr_ppm": ""})["status"] == "applied" and rows[9]["Zr_ppm"] == "")
check("the table says which columns are locked", "strat_level" in c.get("/api/samples", headers=H).json()["locked"])
# --- any file: through the desktop importer; attachments of any type; safe names and sizes
import pathlib as _pl, tempfile as _tf
_adir = _pl.Path(_tf.mkdtemp()); p.attach_dir = _adir / "field_files"; p.state_file = _adir / "synced.json"; p.synced = None
seen = []
def _fake_import(path, silent=False):
    seen.append((_pl.Path(path).name, _pl.Path(path).read_bytes()))
    left._last_import_result = types.SimpleNamespace(added=2, merged=1, label="2 rows")
_orig_import = left.import_csv
left.import_csv = _fake_import
left._can_import = lambda path: _pl.Path(path).suffix.lower() in (".csv", ".xlsx", ".json")
left._unsupported_message = lambda path: "Unsupported file format: " + _pl.Path(path).suffix
left._last_import_result = None
RAW = {"Authorization": "Bearer " + tok, "Content-Type": "application/octet-stream"}
XL = b"PK\x03\x04binary\x00\xff\xfe data"
check("import_file needs a login", c.post("/api/import_file?name=a.csv", content=b"x").status_code == 401)
r = c.post("/api/import_file?name=../../a b.xlsx&cid=file-0000001", content=XL, headers=RAW).json()
check("any file goes through the desktop importer, bytes unchanged, folders stripped from the name", r["status"] == "imported" and r["added"] == 2 and r["merged"] == 1 and r["filename"] == "a b.xlsx" and seen == [("a b.xlsx", XL)])
r = c.post("/api/import_file?name=a.xlsx&cid=file-0000001", content=XL, headers=RAW).json()
check("the same file sent again (same id) is not imported twice", r["status"] == "duplicate" and len(seen) == 1)
r = c.post("/api/import_file?name=mystery.xyz&cid=file-0000002", content=b"zz", headers=RAW).json()
r2 = c.post("/api/import_file?name=mystery.xyz&cid=file-0000002", content=b"zz", headers=RAW).json()
check("a kind of file the Toolkit cannot read is refused with the reason, every time", r["status"] == "unsupported" and "Unsupported" in r["error"] and r2["status"] == "unsupported" and len(seen) == 1)
r = c.post("/api/import_file?name=relat\u00f3rio.csv", content=b"a,b\n1,2\n", headers=RAW).json()
check("accented letters in a file name are kept", r["status"] == "imported" and r["filename"] == "relat\u00f3rio.csv")
check("an empty file and a bad id are refused", c.post("/api/import_file?name=a.csv", content=b"", headers=RAW).status_code == 400
      and c.post("/api/import_file?name=a.csv&cid=../x", content=b"x", headers=RAW).status_code == 400)
_old = sm.MAX_IMPORT_BYTES; sm.MAX_IMPORT_BYTES = 10
check("a file over the size limit is refused", c.post("/api/import_file?name=a.csv", content=b"x" * 11, headers=RAW).status_code == 413)
sm.MAX_IMPORT_BYTES = _old
PDF = b"%PDF-1.4 notes \x00\xff end"
check("attachment upload needs a login", c.post("/api/attach/att-0001-a?name=x.pdf", content=PDF).status_code == 401)
r = c.post("/api/attach/att-0001-a?name=../x/notas \u00e7.pdf", content=PDF, headers=RAW).json()
stored = list(p.attach_dir.glob("att-0001-a__*"))
check("an attached file of any kind is stored inside field_files with a cleaned name", r["status"] == "stored" and len(stored) == 1 and stored[0].parent == p.attach_dir and stored[0].read_bytes() == PDF and r["name"] == "notas \u00e7.pdf")
check("a bad attachment id is refused", c.post("/api/attach/../x?name=a", content=b"x", headers=RAW).status_code in (404, 405, 400) and c.post("/api/attach/ab?name=a", content=b"x", headers=RAW).status_code == 400)
_oa = sm.MAX_ATTACH_BYTES; sm.MAX_ATTACH_BYTES = 10
check("an attachment over the size limit is refused", c.post("/api/attach/att-0002-b?name=a.bin", content=b"x" * 11, headers=RAW).status_code == 413)
sm.MAX_ATTACH_BYTES = _oa
ap = c.post("/api/append", json={"rows": [{"cid": "rec-0000001", "values": {"Sample_ID": "ATT1"}, "photos": [], "attachments": ["att-0001-a"]}]}, headers=H).json()["results"][0]
row = [x for x in rows if x.get("Sample_ID") == "ATT1"][0]
check("a record with an attachment is added with a Files link", ap["status"] == "added" and row["Files"] == "field_files/" + stored[0].name)
check("an attachment that never arrived is reported, nothing is added", c.post("/api/append", json={"rows": [{"cid": "rec-0000002", "values": {"Sample_ID": "ATT2"}, "attachments": ["att-9999-z"]}]}, headers=H).json()["results"][0]["status"] == "error"
      and not any(x.get("Sample_ID") == "ATT2" for x in rows))
check("a bad attachment list is refused", c.post("/api/append", json={"rows": [{"cid": "rec-0000003", "values": {"Sample_ID": "ATT3"}, "attachments": ["../etc"]}]}, headers=H).json()["results"][0]["status"] == "error")
import urllib.parse as _up
dl = c.get("/api/attachfile/" + _up.quote(stored[0].name), headers=H)
check("the file downloads unchanged, as an attachment that the browser may not open or run", dl.status_code == 200 and dl.content == PDF
      and "attachment" in dl.headers["content-disposition"] and dl.headers["x-content-type-options"] == "nosniff" and "sandbox" in dl.headers["content-security-policy"] and dl.headers["content-type"] == "application/octet-stream")
check("downloading needs a login and refuses made-up names", c.get("/api/attachfile/" + _up.quote(stored[0].name)).status_code == 401
      and c.get("/api/attachfile/..%2F..%2Fetc%2Fpasswd", headers=H).status_code == 404 and c.get("/api/attachfile/abcdefgh__nothere.pdf", headers=H).status_code == 404)
c.post("/api/attach/att-0003-c?name=evil.html", content=b"<script>window.PWNED=1</script>", headers=RAW)
hh = c.get("/api/attachfile/att-0003-c__evil.html", headers=H)
check("an uploaded web page is never served as a web page", hh.headers["content-type"] == "application/octet-stream" and "attachment" in hh.headers["content-disposition"])
check("the Files column cannot be edited from a device", "Files" in c.get("/api/samples", headers=H).json()["locked"]
      and edit(sid="ATT1", index=len(rows) - 1, base={"Files": row["Files"]}, values={"Files": "x"})["status"] == "error")
left.import_csv = _orig_import; del left._can_import
rows[:] = [x for x in rows if x.get("Sample_ID") != "ATT1"]       # the table is as it was for the later tests
_stop.set(); time.sleep(0.2)
# --- rowimage: serves only a real picture named in the table, never a path from the request
import tempfile, base64, pathlib
png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")
pic = pathlib.Path(tempfile.mkdtemp()) / "plan.png"; pic.write_bytes(png)
txt = pathlib.Path(tempfile.mkdtemp()) / "secret.png"; txt.write_text("not a picture")
rows.append({"Sample_ID": "pic", "Plan": str(pic), "Fake": str(txt), "Etc": "/etc/passwd"})
ix = len(rows) - 1
check("rowimage needs a login", c.get(f"/api/rowimage?index={ix}&col=Plan").status_code == 401)
ri = c.get(f"/api/rowimage?index={ix}&col=Plan", headers=H)
check("rowimage serves the picture named in the row", ri.status_code == 200 and ri.content == png)
check("a file that is not a picture is refused", c.get(f"/api/rowimage?index={ix}&col=Fake", headers=H).status_code in (404, 415))
check("only table cells are followed, not other files", c.get(f"/api/rowimage?index={ix}&col=Etc", headers=H).status_code in (404, 415))
check("unknown row or column is refused", c.get("/api/rowimage?index=99999&col=Plan", headers=H).status_code == 404
      and c.get(f"/api/rowimage?index={ix}&col=Nope", headers=H).status_code == 404)
# --- disabled schemes are left out, as in the Toolkit
os.makedirs("config", exist_ok=True)
dis = pathlib.Path("config/disabled_schemes.json"); old = dis.read_text() if dis.exists() else None
dis.write_text(json.dumps(["t"]))
check("a scheme disabled in the Toolkit is not offered", c.get("/api/schemes", headers=H).json() == [])
if old is None: dis.unlink()
else: dis.write_text(old)
rows.pop()
check("schemes listed", c.get("/api/schemes", headers=H).json() == [{"id": "t", "name": "\U0001F4CA Test"}])
csvt = c.get("/api/export.csv", headers=H)
check("csv export", csvt.status_code == 200 and csvt.text.splitlines()[0].startswith("Sample_ID") and "text/csv" in csvt.headers["content-type"])
check("no CORS headers (other websites cannot call the API)", "access-control-allow-origin" not in c.get("/api/status", headers={"Origin": "http://evil.example"}).headers)
r = c.post("/api/import", json={"csv": "a,b\n1,2\n3,4\n", "filename": "../../etc/x.csv"}, headers=H)
check("import accepted, path stripped", r.status_code == 200 and r.json()["rows"] == 2 and r.json()["filename"] == "x.csv")
check("import work is queued for the Tk thread, not run in the server thread", imported == [])
for _ in range(10): root.update(); p._pump(); time.sleep(0.05)
check("the Tk thread then ran the importer", imported == ["a,b\n1,2\n3,4\n"])
check("bad csv refused", c.post("/api/import", json={"csv": "a,b\n"}, headers=H).status_code == 400)
p.tokens[tok] = time.time() - 1
check("expired token refused", c.get("/api/info", headers=H).status_code == 401)
codes = [c.post("/api/login", json={"password": "bad"}).status_code for _ in range(7)]
check("password guessing is throttled", codes[-1] == 429 and 429 not in codes[:5])
check("even the right password waits while throttled", c.post("/api/login", json={"password": "secret-pw"}).status_code == 429)

# real start / stop through the window
from tkinter import messagebox
errs = []; messagebox.showerror = lambda t, m, **k: errs.append(m)
p2 = sm.ServerModePlugin(app); p2.open_window(); root.update()
s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
s.listen(1)
p2.port_var.set(str(port)); p2.start_server(); root.update()
check("port in use is reported, not silent", errs and "already used" in errs[-1] and not p2.running)
s.close()
p2.port_var.set(str(port)); p2.password_var.set("abc"); p2.start_server()
check("short password refused", errs and "at least 6" in errs[-1])
p2.password_var.set("abcdef-123"); p2.start_server()
t0 = time.time()
while not p2.running and time.time() - t0 < 10: root.update(); time.sleep(0.05)
check("server starts without app.after", p2.running and "Server running" in p2.status_var.get())
check("real server answers the public status call", urllib.request.urlopen(f"http://127.0.0.1:{port}/api/status", timeout=5).status == 200)
try:
    urllib.request.urlopen(f"http://127.0.0.1:{port}/api/samples", timeout=5); got = 200
except urllib.error.HTTPError as e:
    got = e.code
check("real server refuses data without a login", got == 401)
req = urllib.request.Request(f"http://127.0.0.1:{port}/api/login", data=json.dumps({"password": "abcdef-123"}).encode(), headers={"Content-Type": "application/json"})
tk2 = json.load(urllib.request.urlopen(req, timeout=5))["token"]
req = urllib.request.Request(f"http://127.0.0.1:{port}/api/info", headers={"Authorization": "Bearer " + tk2})
check("real server answers after login", json.load(urllib.request.urlopen(req, timeout=5))["rows"] == 121)
check("only this computer: bound to 127.0.0.1", p2.uvicorn_server.config.host == "127.0.0.1")
p2.stop_server()
t0 = time.time()
while p2.running and time.time() - t0 < 10: root.update(); time.sleep(0.05)
check("server stops and the window shows it", not p2.running and "stopped" in p2.status_var.get())
try:
    urllib.request.urlopen(f"http://127.0.0.1:{port}/api/status", timeout=2); alive = True
except Exception:
    alive = False
check("port is closed after stop", not alive)
_stop.set()
root.destroy()
print("%d failed" % len(fails)); sys.exit(1 if fails else 0)
