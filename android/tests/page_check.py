"""Use the app's page like a person does, through Chrome's debugging protocol.

  python page_check.py chrome <work folder of serve_phone.py>    the page in headless Chrome on this computer
  python page_check.py phone [serial]                            the page inside the debug app on a phone or emulator (adb)
  python page_check.py connect <server.json> [serial]            let compare_tools.py talk to the debug app (through the USB cable)

The table must be empty at the start; it is emptied again at the end. Needs the `websockets` package.
"""
import base64
import itertools
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from websockets.sync.client import connect

APP = "io.github.sefy76.scientifictoolkit.debug"
fails = []


def check(label, ok, extra=""):
    if not ok:
        fails.append(label)
    print(("ok   " if ok else "FAIL ") + label + (f"   [{extra}]" if extra and not ok else ""), flush=True)


class Page:
    """One page over the debugging protocol."""
    def __init__(self, http, want=lambda t: t["type"] == "page"):
        for _ in range(60):
            try:
                t = [t for t in json.load(urllib.request.urlopen(http + "/json", timeout=5)) if want(t)]
                if t:
                    break
            except OSError:
                pass
            time.sleep(0.5)
        self.ws, self.ids, self.on = connect(t[0]["webSocketDebuggerUrl"], max_size=None, origin=None), itertools.count(1), {}
        self.errors = []

    def call(self, method, **params):
        i = next(self.ids)
        self.ws.send(json.dumps({"id": i, "method": method, "params": params}))
        while True:
            m = json.loads(self.ws.recv(timeout=120))
            if m.get("id") == i:
                if "error" in m:
                    raise RuntimeError(m["error"])
                return m["result"]
            self.event(m)

    def event(self, m):
        if m.get("method") == "Runtime.exceptionThrown":
            d = m["params"]["exceptionDetails"]
            self.errors.append(d.get("exception", {}).get("description") or d["text"])
        if m.get("method") in self.on:
            self.on[m["method"]](m["params"])

    def js(self, code, wait=True):
        r = self.call("Runtime.evaluate", expression=code, awaitPromise=wait, returnByValue=True)
        if "exceptionDetails" in r:
            d = r["exceptionDetails"]
            raise RuntimeError(d.get("exception", {}).get("description") or d["text"])
        return r["result"].get("value")

    def until(self, code, seconds=60):
        end = time.time() + seconds
        while time.time() < end:
            if v := self.js(code):
                return v
            time.sleep(0.2)
        return False


def open_chrome(work):
    info = json.loads((work / "server.json").read_text())
    prof = tempfile.mkdtemp(prefix="tk_chrome_")
    proc = subprocess.Popen(["google-chrome", "--headless=new", "--remote-debugging-port=9377", f"--user-data-dir={prof}", "--window-size=412,900",
                             "--no-first-run", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    p = Page("http://127.0.0.1:9377")
    html = base64.b64encode((work / "page.html").read_bytes()).decode()

    def give(e):                                 # the app hands the page to the WebView the same way
        if e["request"]["url"] == info["url"]:
            p.ws.send(json.dumps({"id": 10 ** 6, "method": "Fetch.fulfillRequest", "params": {"requestId": e["requestId"], "responseCode": 200,
                      "responseHeaders": [{"name": "Content-Type", "value": "text/html; charset=utf-8"}], "body": html}}))
        else:
            p.ws.send(json.dumps({"id": 10 ** 6, "method": "Fetch.continueRequest", "params": {"requestId": e["requestId"]}}))
    p.on["Fetch.requestPaused"] = give
    p.call("Runtime.enable")
    p.call("Fetch.enable", patterns=[{"urlPattern": info["url"]}])
    p.call("Emulation.setGeolocationOverride", latitude=31.778, longitude=35.2354, accuracy=5)
    p.call("Browser.grantPermissions", permissions=["geolocation"], origin=info["url"].rstrip("/"))
    p.call("Page.navigate", url=info["url"])
    return p, proc


def adb(*a, serial=None):
    return subprocess.run([os.environ.get("ADB", "adb"), *(["-s", serial] if serial else []), *a], capture_output=True, text=True).stdout.strip()


def open_phone(serial=None):
    pid = adb("shell", "pidof", APP, serial=serial)
    adb("forward", "tcp:9378", f"localabstract:webview_devtools_remote_{pid}", serial=serial)
    p = Page("http://127.0.0.1:9378", lambda t: "127.0.0.1" in t["url"])
    p.call("Runtime.enable")
    return p


CSV = "Sample_ID,Locus,Taxon,Element,Zr_ppm,Notes\\n" + "\\n".join(
    f"T{i},{i % 3 + 1},{'sheep' if i % 2 else 'goat'},{'tibia' if i % 5 < 2 else 'femur'},{100 + i},n{i}" for i in range(60))
JPEG = "(()=>new Promise(r=>{const c=document.createElement('canvas');c.width=900;c.height=600;const g=c.getContext('2d');g.fillStyle='#a52';g.fillRect(0,0,900,600);c.toBlob(r,'image/jpeg')}))()"


def use(p):
    check("the page is up", p.until("document.readyState==='complete' && typeof load==='function' && !!window.TK_PHONE", 90))
    p.js("window.confirm=()=>true")
    check("no sign-in is asked for", p.js("!!token && $('login').hidden && getComputedStyle($('acct')).display==='none'"))
    check("the phone counts as online for the page", p.js("navigator.onLine===true"))
    shown = "s=>getComputedStyle(document.querySelector(`.sec[data-sec=${s}]`)).display!=='none'"
    check("hardware and the waiting list are hidden, This phone is there", p.js(f"[{shown}].flatMap(f=>['hardware','queue','phone'].map(f)).join()") == "false,false,true")
    check("the table starts empty", p.js("api('/phone/state').then(r=>r.json()).then(s=>s.rows)") == 0)

    # a record typed in, with location, photo and an attached file
    p.js("showPane('left');$('loc').click()")
    got = p.until("document.querySelector('#form [data-f=\"Latitude\"]').value || /blocked|No location/.test($('locmsg').textContent)", 60)
    check("Use my location fills latitude and longitude", bool(got) and p.js("Math.abs(+document.querySelector('#form [data-f=\"Latitude\"]').value-31.778)<0.01"), p.js("$('locmsg').textContent"))
    p.js("document.querySelector('#form [data-f=\"Sample_ID\"]').value='REC-1'")
    p.js(f"(async()=>{{const b=await {JPEG};const d=new DataTransfer();d.items.add(new File([b],'x.jpg',{{type:'image/jpeg'}}));$('gal').files=d.files;$('gal').dispatchEvent(new Event('change'))}})()")
    check("a photo is shown with the record", p.until("document.querySelectorAll('#thumbs img').length===1", 20))
    p.js("(()=>{const d=new DataTransfer();d.items.add(new File(['hello'],'field note.txt',{type:'text/plain'}));$('attf').files=d.files;$('attf').dispatchEvent(new Event('change'))})()")
    p.until("/field note/.test($('atts').textContent)", 10)
    p.js("$('save').click()")
    check("Save record puts it straight into the table", p.until("cur.all===1 && cur.rows[0].Sample_ID==='REC-1'", 30), p.js("$('smsg').textContent+' '+$('syncmsg').textContent"))
    check("nothing is left waiting", p.js("queue().then(q=>q.length)") == 0)
    row = p.js("cur.rows[0]")
    check("the row has the photo, the file and the position", all(row.get(k) for k in ("Photo", "Files", "Latitude")), row)
    p.js("detail(cur.rows[0],cur.indices[0])")
    check("the row's photo is shown again from the phone's storage", p.until("[...document.querySelectorAll('#dphotos img')].some(i=>i.naturalWidth>100)", 20))
    p.js("$('dclose').click()")

    # import, search, sort, edit
    p.js(f"(()=>{{const d=new DataTransfer();d.items.add(new File([\"{CSV}\"],'finds.csv'));window.IMP=sendImport(uid(),'finds.csv',d.files[0]).then(r=>JSON.stringify(r),e=>'ERR '+e.message)}})()", wait=False)
    yield "answer"                                # the table differs from the open one: the app asks what to do
    r = p.js("window.IMP")
    check("a CSV file is imported below the record", '"imported"' in r and p.until("load().then(()=>cur.all===61)", 10), r)
    p.js("$('q').value='goat';page=0;load()")
    check("search", p.until("cur.total===30", 10), p.js("cur.total"))
    p.js("$('q').value='';sortCol='Zr_ppm';sortDesc=true;load()")
    check("sort by number", p.until("cur.rows[0].Sample_ID==='T59'", 10))
    p.js("detail(cur.rows[0],cur.indices[0])")
    p.js("setEditing(true);document.querySelector('#dbody [data-col=\"Notes\"]').value='changed here';$('dsave').click()")
    check("edit a cell", p.until("load().then(()=>cur.rows[0].Notes==='changed here')", 15))
    p.js("$('dclose').click()")

    # classification
    check("all classification schemes are listed", p.until("$('scheme').options.length>80", 30), p.js("$('scheme').options.length"))
    p.js("$('scheme').value='__ALL__';$('run').click()")
    check("run all schemes", p.until("/schemes run on 61 rows/.test($('rnote').textContent)", 120), p.js("$('rnote').textContent"))

    # analysis
    check("the Analysis section is offered", p.until("!$('toolsec').hidden", 90))
    n = p.js("api('/api/tools').then(r=>r.json()).then(t=>[t.length,t.filter(x=>x.available).length].join('/'))")
    check("81 tools are there", n.startswith("81/"), n)
    t = p.js("api('/api/tools/run',{method:'POST',headers:JSONH,body:JSON.stringify({tool:'zoo_cross',params:{row:'Taxon',col:'Element'}})}).then(r=>r.json()).then(j=>j.blocks[0].text)")
    check("a tool gives its answer (chi-square or Fisher on 60 bones)", "Taxon" in t and "p" in t, t[:200])

    # this phone
    p.js("showPane('left');document.querySelector('.sec[data-sec=phone] .bar').click()")
    click = "t=>[...document.querySelectorAll('.sec[data-sec=phone] button')].find(b=>b.textContent.startsWith(t)).click()"
    p.js("sel.clear();sel.add(cur.indices[0]);sel.add(cur.indices[1]);undefined")
    p.js(f"({click})('Delete')")
    check("delete ticked rows", p.until("cur.all===59", 15), p.js("$('phmsg').textContent"))
    p.until("!/^Undo$/.test([...document.querySelectorAll('.sec[data-sec=phone] button')][1].textContent)", 5)
    p.js(f"({click})('Undo')")
    check("undo", p.until("cur.all===61", 15))
    f = p.js("api('/phone/project',{method:'POST',headers:JSONH,body:'{}'}).then(r=>r.json()).then(j=>j.name)")
    check("a project file is made", f.startswith("toolkit-project-") and f.endswith(".json"), f)
    check("no script error on the page", not p.errors, p.errors[:2])


def finish(p):
    p.js("api('/phone/clear',{method:'POST',headers:JSONH,body:'{}'}).then(()=>1)")
    p.js("sortCol='';$('q').value='';fields=DEFAULT_FIELDS.slice();saveFields();renderForm();load()")


def answer_phone(serial):
    """Press the app's own dialog button "Add below the existing rows"."""
    import re
    for _ in range(40):
        adb("shell", "uiautomator", "dump", "/sdcard/ui.xml", serial=serial)
        x = adb("shell", "cat", "/sdcard/ui.xml", serial=serial)
        m = re.search(r'text="Add below the existing rows"[^>]*bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', x)
        if m:
            a, b, c, d = map(int, m.groups())
            adb("shell", "input", "tap", str((a + c) // 2), str((b + d) // 2), serial=serial)
            return True
        time.sleep(0.5)
    return False


if __name__ == "__main__":
    if sys.argv[1] == "connect":
        serial = sys.argv[3] if len(sys.argv) > 3 else None
        p = open_phone(serial)
        port = p.js("location.port")
        adb("forward", "tcp:17800", "tcp:" + port, serial=serial)
        Path(sys.argv[2]).write_text(json.dumps({"url": "http://127.0.0.1:17800/", "token": p.js("TK_PHONE.token")}))
        os._exit(0)
    proc = None
    phone = sys.argv[1] == "phone"
    serial = sys.argv[2] if phone and len(sys.argv) > 2 else None
    p, proc = (open_phone(serial), None) if phone else open_chrome(Path(sys.argv[2]))
    try:
        for _ in use(p):
            if phone:
                check("the import question appears as an Android dialog", answer_phone(serial))
        finish(p)
    finally:
        if proc:
            proc.terminate()
    print(f"{len(fails)} failed" + "".join("\n  " + f for f in fails), flush=True)
    os._exit(1 if fails else 0)
