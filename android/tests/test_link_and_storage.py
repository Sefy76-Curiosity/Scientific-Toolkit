"""The table survives a restart, and the optional exchange with the desktop never doubles or overwrites anything.
python test_link_and_storage.py   (the Python 3.10 environment of the app; TOOLKIT_DESKTOP_PYTHON runs the desktop side)"""
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

here = Path(__file__).resolve().parent
work = Path(tempfile.mkdtemp(prefix="tk_link_"))
desk_py = os.environ.get("TOOLKIT_DESKTOP_PYTHON", "/usr/bin/python3")
fails, procs = [], []


def check(label, ok, extra=""):
    if not ok:
        fails.append(label)
    print(("ok   " if ok else "FAIL ") + label + (f"   [{extra}]" if not ok else ""), flush=True)


class Side:
    def __init__(self, py, script, folder, *args):
        self.cmd, self.dir = [py, str(here / script), str(folder), *args], Path(folder)
        self.start()

    def start(self):
        (self.dir / "server.json").unlink(missing_ok=True)
        self.p = subprocess.Popen(self.cmd, stdout=open(str(self.dir) + ".log", "a"), stderr=subprocess.STDOUT)
        procs.append(self.p)
        for _ in range(200):
            try:
                self.d = json.loads((self.dir / "server.json").read_text())
                self("api/info")
                return
            except (OSError, ValueError):
                time.sleep(0.2)
        raise SystemExit(f"{self.cmd[1]} did not start: see {self.dir}.log")

    def __call__(self, path, body=None):
        data = None if body is None else body if isinstance(body, bytes) else json.dumps(body).encode()
        r = urllib.request.Request(self.d["url"] + path, data=data, headers={"Authorization": "Bearer " + self.d["token"], "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(r, timeout=60) as a:
                b = a.read()
                return json.loads(b) if "json" in a.headers["Content-Type"] else b
        except urllib.error.HTTPError as e:
            return {"error": json.loads(e.read())["detail"], "code": e.code}

    def rows(self):
        return self("api/samples?page_size=500")["samples"]

    def add(self, cid, values, photos=()):
        return self("api/append", {"rows": [{"cid": cid, "values": values, "photos": list(photos)}]})["results"][0]["status"]

    def edit(self, cid, sid, base, values):
        return self("api/edit", {"edits": [{"cid": cid, "sid": sid, "index": None, "base": base, "values": values}]})["results"][0]["status"]


try:
    (work / "phone").mkdir()
    phone = Side(sys.executable, "serve_phone.py", work / "phone")
    jpg = b"\xff\xd8\xff" + bytes(2000)
    phone("api/photo/photo-0001", jpg)
    phone.add("record-0001", {"Sample_ID": "S1", "Notes": "first \u05e9\u05dc\u05d5\u05dd", "Zr_ppm": "12.5"}, ["photo-0001"])
    phone.add("record-0002", {"Sample_ID": "S2", "Notes": "second"})

    # ---- the table is still there after the app was killed
    time.sleep(1.8)
    phone.p.kill()
    phone.p.wait()
    phone.start()
    r = phone.rows()
    check("after a kill and restart both rows are there, unchanged", [x["Sample_ID"] for x in r] == ["S1", "S2"] and r[0]["Notes"] == "first \u05e9\u05dc\u05d5\u05dd", r)
    check("the photo is still there", phone("api/photofile/photo-0001.jpg") == jpg)
    check("a record sent twice is not added twice", phone.add("record-0002", {"Sample_ID": "S2"}) == "duplicate" and len(phone.rows()) == 2)
    table = work / "phone/data/table.stproj.json"
    phone.p.kill()
    phone.p.wait()
    good = table.read_text(encoding="utf-8")
    table.write_text(good[:len(good) // 2], encoding="utf-8")
    phone.start()
    kept = list(table.parent.glob("table-unreadable-*.json"))
    check("a damaged table file is kept aside and reported, not overwritten", len(kept) == 1 and kept[0].read_text(encoding="utf-8") == good[:len(good) // 2]
          and "could not be read" in phone("phone/state")["load_error"])
    r = phone("phone/open_project", good.encode("utf-8"))
    check("a project file opens", r == {"rows": 2} and len(phone.rows()) == 2, r)
    check("a wrong file is refused and changes nothing", phone("phone/open_project", b'{"a": 1}').get("code") == 422 and len(phone.rows()) == 2)

    time.sleep(1.5)
    # ---- the desktop reads the phone's project file with its own code
    code = ("import json,sys,types;sys.path.insert(0,'.');sys.dont_write_bytecode=True;from features.project_manager import ProjectManager as P;"
            "from data_hub import DataHub;a=types.SimpleNamespace(data_hub=DataHub());p=P.__new__(P);p.app=a;"
            "\ntry: p._restore_project_data(json.load(open(sys.argv[1],encoding='utf-8')))"
            "\nexcept AttributeError as e: pass"       # after the table it restores window state, and there is no window here
            "\nprint(json.dumps(a.data_hub.get_all()))")
    out = subprocess.run([desk_py, "-c", code, str(table)], cwd=here.parents[1], capture_output=True, text=True)
    check("the desktop's project code restores the same rows", out.stdout.strip() and json.loads(out.stdout.strip().splitlines()[-1]) == phone.rows(), out.stdout[-200:] + out.stderr[-300:])

    # ---- only with this app's token
    d = phone.d
    for path in ("api/info", "phone/state"):
        phone.d = {**d, "token": "x"}
        check(f"/{path} refuses other apps", phone(path).get("code") == 401)
    phone.d = d
    page = urllib.request.urlopen(d["url"]).read().decode()
    check("the page on the port does not give the token away", d["token"] not in page and d["token"] in phone.dir.joinpath("page.html").read_text(encoding="utf-8"))

    # ---- the desktop link
    (work / "desk").mkdir()
    desk = Side(desk_py, "serve_desktop.py", work / "desk", "17730")
    go = lambda what="send", pw="reference", addr=None: phone(f"phone/desktop/{what}", {"address": addr or desk.d["url"], "password": pw})
    counts = lambda r: (r.get("added"), r.get("edited"), r.get("same"), len(r.get("problems", "?")))
    check("a wrong password is said plainly", "Wrong password" in go(pw="no").get("error", ""))
    check("an address where nothing answers is said plainly", "Cannot reach" in go(addr="127.0.0.1:9").get("error", ""))
    desk.add("desk-row-01", {"Sample_ID": "D1", "Notes": "made on the desktop"})
    check("send: both rows are new on the desktop", counts(go()) == (2, 0, 0, 0))
    r = {x["Sample_ID"]: x for x in desk.rows()}
    check("the desktop has the values and the photo", r["S1"]["Zr_ppm"] == "12.5" and desk("api/photofile/" + r["S1"]["Photo"].split("/")[-1]) == jpg, r)
    check("sending again adds nothing", counts(go()) == (0, 0, 2, 0) and len(desk.rows()) == 3)
    phone.edit("edit-00001", "S2", {"Notes": "second"}, {"Notes": "second, corrected"})
    check("a change on the phone arrives as an edit", counts(go()) == (0, 1, 1, 0) and [x["Notes"] for x in desk.rows() if x["Sample_ID"] == "S2"] == ["second, corrected"])
    desk.edit("edit-00002", "S1", {"Zr_ppm": "12.5"}, {"Zr_ppm": "13"})
    phone.edit("edit-00003", "S1", {"Zr_ppm": "12.5"}, {"Zr_ppm": "14"})
    r = go()
    check("a cell changed on both sides is reported and not overwritten", counts(r) == (0, 0, 1, 1) and "Zr_ppm" in r["problems"][0]
          and [x["Zr_ppm"] for x in desk.rows() if x["Sample_ID"] == "S1"] == ["13"], r)
    phone("phone/clear", {})
    r = go("get")
    check("get: the desktop's table arrives", "error" not in r and [x["Sample_ID"] for x in phone.rows()] == ["D1", "S1", "S2"], [r, phone.rows()])
    check("sending it straight back changes nothing on the desktop", counts(go()) == (0, 0, 3, 0) and len(desk.rows()) == 3, [go(), desk.rows()])
    phone.edit("edit-00004", "D1", {"Notes": "made on the desktop"}, {"Notes": "checked in the field"})
    phone.edit("edit-00005", "S1", {"Zr_ppm": "13.0"}, {"Zr_ppm": "15"})
    phone.add("record-0003", {"Sample_ID": "S3"})
    r = go()
    check("then only the changed cells and the new row are sent", counts(r) == (1, 2, 1, 0) and
          [(x["Sample_ID"], x.get("Notes"), x.get("Zr_ppm")) for x in desk.rows()] ==
          [("D1", "checked in the field", None), ("S1", "first \u05e9\u05dc\u05d5\u05dd", "15"), ("S2", "second, corrected", None), ("S3", None, None)], [r, desk.rows()])

    # ---- the same Sample_ID does not mean the same record
    def pair(name, port):
        for old in procs:                   # the app has only a few local ports
            old.kill()
            old.wait()
        (work / (name + "p")).mkdir()
        (work / (name + "d")).mkdir()
        p = Side(sys.executable, "serve_phone.py", work / (name + "p"))
        d = Side(desk_py, "serve_desktop.py", work / (name + "d"), str(port))
        return p, d, lambda what="send": p(f"phone/desktop/{what}", {"address": d.d["url"], "password": "reference"})

    notes = lambda side: sorted((x.get("Sample_ID"), x.get("Notes")) for x in side.rows())
    for name, port, sid in (("typed", 17731, {"Sample_ID": "S1"}), ("automatic", 17732, {})):
        p, d, go = pair(name, port)
        p.add("record-0001", {**sid, "Notes": "phone find"})
        d.add("desk-row-01", {**sid, "Notes": "desktop find"})
        r = [go("get"), go(), go()]
        got = notes(d)
        check(f"{name} IDs: get and send keep both records, each once", sorted(x[1] for x in got) == ["desktop find", "phone find"]
              and (sid.get("Sample_ID", "SAMPLE_0001"), "desktop find") in got, [r, got])

    p, d, go = pair("twins", 17733)
    d.add("desk-row-01", {"Sample_ID": "S1", "Notes": "bone"})
    d.add("desk-row-02", {"Sample_ID": "S1", "Notes": "tooth"})
    go("get")
    r = go()
    check("two desktop rows with one ID come back unchanged and unreported", counts(r) == (0, 0, 2, 0) and notes(d) == [("S1", "bone"), ("S1", "tooth")], r)

    p, d, go = pair("deleted", 17734)
    p.add("record-0001", {"Sample_ID": "S1", "Notes": "first"})
    p.add("record-0002", {"Sample_ID": "S1", "Notes": "second"})
    go()
    p("phone/delete", {"rows": [[0, "S1"]]})
    r = go()
    check("after deleting one of two same-ID rows nothing is overwritten", counts(r)[1] == 0 and notes(d) == [("S1", "first"), ("S1", "second")], r)

    p, d, go = pair("reused", 17735)
    p.add("record-0001", {"Sample_ID": "S7", "Notes": "old find"})
    go()
    p("phone/delete", {"rows": [[0, "S7"]]})
    p.add("record-0009", {"Sample_ID": "S7", "Notes": "another find"})
    r = go()
    check("an ID removed and used again does not overwrite, and is reported", counts(r) == (0, 0, 0, 1) and notes(d) == [("S7", "old find")], r)

    p, d, go = pair("swapped", 17736)
    p.add("record-0001", {"Sample_ID": "S7", "Notes": "old find"})
    go()
    p("api/import_file?name=swap.csv&cid=import-000001", b"Sample_ID,Zr_ppm,Nb_ppm,Ba_ppm,Notes\nS7,1,2,3,another find\n")
    check("an import can replace the open table", notes(p) == [("S7", "another find")], p.rows())
    r = go()
    check("after that the same ID does not overwrite the desktop's record", counts(r)[1] == 0 and notes(d) == [("S7", "old find")], [r, notes(d)])
finally:
    for p in procs:
        p.kill()
print(f"{len(fails)} failed", *fails, sep="\n  ")
sys.exit(1 if fails else 0)
