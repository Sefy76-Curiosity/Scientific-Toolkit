"""Server Mode: the Analysis tools routes (tools that run on the Toolkit computer for the phone)."""
import os, sys, types, tempfile, threading, importlib.util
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
from engines import phone_tools as T

fails = []
def check(l, c):
    if not c: fails.append(l)
    print(("ok   " if c else "FAIL ") + l)

def loc(l, **k):
    d = dict(locus=l, locus_alt="", plan_image=f"p{l}.jpg", photo_image=f"f{l}.jpg", area="A", square="B1", phase="2", locus_type="SOIL",
             loci_above="", loci_below="", cut_by="", cuts_into="", adjoins="", unit="U1", date_opening="2025-07-01",
             date_closing="2025-07-10", upper_level="70.1", lower_level="69.5", locus_description="d")
    d.update(k); return d

def table(L):
    rows = []
    for l in L:
        for i in range(2):
            r = dict(l); r.update(basket=f"{l['locus']}0{i}", basket_date="2025-08-01" if l["locus"] == "8" else "2025-07-05",
                                  basket_type="Pottery" if i == 0 else "Bone", sherd_no="5" if i == 0 else "", sifted="yes"); rows.append(r)
    return rows

L = [loc("1", loci_below="2,3,4", phase="3"), loc("2", loci_above="1", loci_below="4", phase="3"), loc("3", loci_above="1", loci_below="4"),
     loc("4", loci_above="2,3", loci_below="6", cuts_into="5"), loc("5", cut_by="4"), loc("6", loci_above="4", phase="1"),
     loc("7", loci_above="1", loci_below="4", phase="1"), loc("8", phase="1"), loc("9", loci_above="99")]
rows = table(L)


class Hub:
    def __init__(self, rows): self.rows = rows; self.id_to_index = {}; self.observers = []
    def get_all(self): return self.rows
    def register_observer(self, o): self.observers.append(o)

root = tk.Tk()
hub = Hub([{"Sample_ID": "A1", "Zr_ppm": 5}])                 # an ordinary table first
app = types.SimpleNamespace(root=root, data_hub=hub, center=types.SimpleNamespace(_refresh=lambda: None))
tmp = Path(tempfile.mkdtemp(prefix="tk_tools_"))
p = sm.ServerModePlugin(app); p.password = "secret-pw"
p.photo_dir = tmp / "field_photos"; p.state_file = tmp / "config" / "synced.json"; p.synced = None
stop = threading.Event()
def pump():
    while not stop.is_set():
        try: p._ui_q.get(timeout=0.05)()
        except Exception: pass
threading.Thread(target=pump, daemon=True).start()
c = TestClient(p._create_app())
check("tools need a password", c.get("/api/tools").status_code == 401 and c.post("/api/tools/run", json={"tool": "exc_report"}).status_code == 401)
H = {"Authorization": "Bearer " + c.post("/api/login", json={"password": "secret-pw"}).json()["token"]}

lst = c.get("/api/tools", headers=H).json()
check("every excavation tool is listed", [x["id"] for x in lst] == ["exc_report", "exc_register", "exc_matrix", "exc_checks", "exc_finds", "exc_context"])
check("on a geochemistry table none can run, and the reason says what is needed", all(not x["available"] and "locus" in x["why"] for x in lst))
r = c.post("/api/tools/run", headers=H, json={"tool": "exc_register"})
check("running one on the wrong table is refused with that reason, not a crash", r.status_code == 422 and "locus" in r.json()["detail"])

hub.rows[:] = rows                                           # the table is now locus-card data
lst = {x["id"]: x for x in c.get("/api/tools", headers=H).json()}
check("with locus data every tool can run", all(x["available"] for x in lst.values()))
check("the finds table offers only real columns and the context sheet the real loci",
      lst["exc_finds"]["params"][0]["choices"][0] == "phase" and lst["exc_context"]["params"][0]["choices"] == [str(i) for i in range(1, 10)])
reg = c.post("/api/tools/run", headers=H, json={"tool": "exc_register"}).json()
tb = [b for b in reg["blocks"] if b["type"] == "table"][0]
check("register: 9 loci, locus 1 has 2 baskets and 5 sherds", len(tb["rows"]) == 9 and tb["rows"][0][0] == "1" and tb["rows"][0][5] == "2" and tb["rows"][0][9] == "5")
chk = c.post("/api/tools/run", headers=H, json={"tool": "exc_checks"}).json()
tbl = [b for b in chk["blocks"] if b["type"] == "table"][0]
check("checks find the same problems as the engine (no relation on locus 8, unresolved reference on 9)",
      ["NO RELATION", "8"] in [[r[0], r[1]] for r in tbl["rows"]] and ["STRATIGRAPHY UNRESOLVED REFERENCE", "9"] in [[r[0], r[1]] for r in tbl["rows"]])
fin = c.post("/api/tools/run", headers=H, json={"tool": "exc_finds", "params": {"by": "phase", "metric": "sherds"}}).json()
ft = [b for b in fin["blocks"] if b["type"] == "table"][0]
check("finds by phase, sherds: header is phase, Bone, Pottery, Total; phase 1 has 15 sherds", ft["columns"] == ["phase", "Bone", "Pottery", "Total"] and ["1", "0", "15", "15"] in ft["rows"])
ctx = c.post("/api/tools/run", headers=H, json={"tool": "exc_context", "params": {"locus": "4"}}).json()
check("context sheet is for the locus asked", ctx["blocks"][0]["text"].startswith("LOCUS 4"))
mx = c.post("/api/tools/run", headers=H, json={"tool": "exc_matrix"}).json()
svg = mx["blocks"][0]["svg"]
check("matrix: a picture with 7 drawn loci, a dashed cut and the implied relation reported",
      svg.startswith("<svg") and svg.count("<title>") == 7 and "stroke-dasharray" in svg and "1 relation(s) are implied" in mx["blocks"][1]["text"])
check("the picture has no script and no external reference", "<script" not in svg.lower() and "href" not in svg.lower() and "onload" not in svg.lower())

# what comes from the table is text, never markup
evil = [dict(r) for r in rows]; evil[0]["locus"] = '<script>alert(1)</script>'; evil[0]["loci_below"] = "2,3,4"
hub.rows[:] = evil
svg2 = c.post("/api/tools/run", headers=H, json={"tool": "exc_matrix"}).json()["blocks"][0]["svg"]
check("a locus named like a script is escaped in the picture", "<script" not in svg2 and "&lt;script" in svg2)
hub.rows[:] = rows

# bad requests
check("a choice that is not on the list is refused", c.post("/api/tools/run", headers=H, json={"tool": "exc_finds", "params": {"by": "locus; drop"}}).status_code == 422)
check("an unknown tool is refused", c.post("/api/tools/run", headers=H, json={"tool": "os.system"}).status_code == 422)
check("a tool id that is not text is refused", c.post("/api/tools/run", headers=H, json={"tool": ["exc_report"]}).status_code == 400)
check("params that are not an object are refused", c.post("/api/tools/run", headers=H, json={"tool": "exc_report", "params": "x"}).status_code == 400)
check("a locus that does not exist is refused", c.post("/api/tools/run", headers=H, json={"tool": "exc_context", "params": {"locus": "999"}}).status_code == 422)

# big answers are cut
big = []
for i in range(2500):
    big.append(loc(str(i + 1), loci_below="")); big[-1].update(basket=f"b{i}", basket_type="Pottery", sherd_no="1")
hub.rows[:] = big
rr = c.post("/api/tools/run", headers=H, json={"tool": "exc_register"}).json()
bt = [b for b in rr["blocks"] if b["type"] == "table"][0]
check("a table of 2500 loci is cut at 2000 rows and says so", len(bt["rows"]) == 2000 and "2000 of 2500" in bt["note"])
hub.rows[:] = rows

# the section hides when the module is missing (a copy of the Toolkit without it)
import builtins
real = builtins.__import__
def no_tools(name, *a, **k):
    if name == "engines" and a and a[2] and "phone_tools" in a[2]: raise ImportError("not in this copy")
    return real(name, *a, **k)
builtins.__import__ = no_tools
try:
    check("without the module the list is empty (the page then hides the section)", c.get("/api/tools", headers=H).json() == [])
    check("without the module running says so", c.post("/api/tools/run", headers=H, json={"tool": "exc_report"}).status_code == 404)
finally:
    builtins.__import__ = real

stop.set(); root.destroy()
print(f"{len(fails)} failed"); sys.exit(1 if fails else 0)
