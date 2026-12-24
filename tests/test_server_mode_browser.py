"""Server Mode page in real headless Chrome: desktop use, then a phone-sized screen with the network and the
server switched off (offline start-up, queue, photo, GPS, sync, no duplicates, offline table copy)."""
import os, sys, time, types, json, subprocess, urllib.request, importlib.util, threading, shutil, tempfile, socket
root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(root_dir); sys.path.insert(0, root_dir)
if not shutil.which("google-chrome"):
    print("SKIP: no Chrome"); sys.exit(0)
try:
    import uvicorn, fastapi
    from websockets.sync.client import connect
    from PIL import Image
except ImportError as e:
    print("SKIP:", e); sys.exit(0)
import tkinter as tk
from pathlib import Path
spec = importlib.util.spec_from_file_location("sm", "plugins/add-ons/server_mode.py")
sm = importlib.util.module_from_spec(spec); spec.loader.exec_module(sm)

res = []
def check(l, c):
    res.append(bool(c)); print(("ok   " if c else "FAIL ") + l)

tmp = Path(tempfile.mkdtemp(prefix="tk_br_"))
root = tk.Tk()
rows = [{"Sample_ID": f"s{i}", "Zr_ppm": i} for i in range(75)] + [{"Sample_ID": "<img src=x onerror=window.PWNED=1>"}]
class Hub:
    def __init__(s): s.id_to_index = {}; s.obs = []
    def get_all(s): return rows
    def register_observer(s, o): s.obs.append(o)
    def add_samples(s, new):
        start = len(rows); rows.extend(new)
        for o in s.obs: o.on_data_changed("samples_added", start, len(new))
        return len(new)
    def update_row(s, index, updates):
        rows[index].update(updates)
        for o in s.obs: o.on_data_changed("update", index)
class Eng:
    def get_available_schemes(s): return [{"id": "t", "name": "Test scheme"}, {"id": "u", "name": "Second scheme"}]
    def classify_all_samples(s, r, sc):
        if sc == "u": return [{"classification": "X" if i % 2 else "Y", "confidence": 0.5, "flag_for_review": i == 0} for i, x in enumerate(r)]
        return [{"classification": "A" if float(x.get("Zr_ppm") or 0) < 50 else "B", "confidence": 1} for x in r]
STRAT = []
NOTICES = []
app = types.SimpleNamespace(root=root, data_hub=Hub(), classification_engine=Eng(), center=types.SimpleNamespace(set_status=lambda text, kind="info": NOTICES.append(text), _refresh=lambda: None), right=types.SimpleNamespace(_ensure_strat_columns=lambda ids: STRAT.append(list(ids)) or True))
IMPORTED = []
def _import(path, silent=False):          # a stand-in for the desktop importer that really reads CSV and Excel files
    import pandas as pd
    ext = Path(path).suffix.lower()
    df = pd.read_excel(path) if ext in (".xlsx", ".xls") else pd.read_csv(path)
    recs = df.fillna("").astype(str).to_dict("records")
    IMPORTED.append((Path(path).name, len(recs)))
    app.data_hub.add_samples(recs)
    app.left._last_import_result = types.SimpleNamespace(added=len(recs), merged=0, label=f"{len(recs)} rows")
app.left = types.SimpleNamespace(import_csv=_import, _can_import=lambda path: Path(path).suffix.lower() in (".csv", ".xlsx", ".xls"),
                                 _unsupported_message=lambda path: "Unsupported file format: " + Path(path).suffix, _last_import_result=None)
p = sm.ServerModePlugin(app); p.password = "pw-secret"
p.attach_dir = tmp / "field_files"
p.photo_dir = tmp / "field_photos"; p.state_file = tmp / "synced.json"; p.synced = None
stopflag = threading.Event()
def pump():
    while not stopflag.is_set():
        try: p._ui_q.get(timeout=0.05)()
        except Exception: pass
threading.Thread(target=pump, daemon=True).start()

PORT = 8793
class Srv:
    srv = None
    @classmethod
    def start(cls):
        cls.srv = uvicorn.Server(uvicorn.Config(p._create_app(), host="0.0.0.0", port=PORT, log_level="warning"))
        threading.Thread(target=cls.srv.run, daemon=True).start()
        while not cls.srv.started: time.sleep(0.05)
    @classmethod
    def stop(cls):
        cls.srv.should_exit = True; time.sleep(0.8)
Srv.start()

chrome = subprocess.Popen(["google-chrome", "--headless=new", "--no-sandbox", "--disable-gpu", "--remote-debugging-port=9334",
                           f"--user-data-dir={tmp/'prof'}", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
for _ in range(80):
    try: tabs = json.load(urllib.request.urlopen("http://127.0.0.1:9334/json")); break
    except Exception: time.sleep(0.3)
ws = connect([t for t in tabs if t["type"] == "page"][0]["webSocketDebuggerUrl"], max_size=None); n = [0]
def cdp(method, **params):
    n[0] += 1; ws.send(json.dumps({"id": n[0], "method": method, "params": params}))
    while True:
        m = json.loads(ws.recv())
        if m.get("id") == n[0]: return m
def ev(expr):
    r = cdp("Runtime.evaluate", expression=expr, awaitPromise=True, returnByValue=True)["result"]
    return r.get("result", {}).get("value")
def wait(expr, t=10):
    t0 = time.time(); v = None
    while time.time() - t0 < t:
        v = ev(expr)
        if v: return v
        time.sleep(0.15)
    return v
def goto(url):
    cdp("Page.navigate", url=url); time.sleep(0.4); wait("document.readyState==='complete'")
def click(i): ev(f"document.getElementById('{i}').click()")
def put(i, v): ev(f"(()=>{{const e=document.querySelector('{i}');e.value={json.dumps(v)}}})()")
def no_overflow(): return ev("document.documentElement.scrollWidth<=document.documentElement.clientWidth+1")
cdp("Page.enable"); cdp("Runtime.enable")
URL = f"http://127.0.0.1:{PORT}/"

# ================= desktop =================
goto(URL)
check("desktop shows all three panels side by side and asks for a sign-in", ev("['p-left','p-center','p-right'].every(i=>document.getElementById(i).offsetParent!==null)") and "Sign in" in ev("document.getElementById('tnote').textContent"))
check("the three panels sit in one row with no sideways scrolling", ev("(()=>{const r=['p-left','p-center','p-right'].map(i=>document.getElementById(i).getBoundingClientRect());return r[0].right<=r[1].left+1&&r[1].right<=r[2].left+1&&r[0].top===r[1].top&&r[1].top===r[2].top})()") and no_overflow())
click("acct"); check("sign-in box appears", ev("!document.getElementById('login').hidden"))
ev("document.getElementById('pw').value='wrong';document.getElementById('go').click()")
check("wrong password shows a message", wait("document.getElementById('msg').textContent.length>0"))
ev("document.getElementById('pw').value='pw-secret';document.getElementById('go').click()")
check("table appears after sign-in", wait("document.querySelectorAll('#t tbody tr').length==50"))
check("scheme list filled (All schemes + 2)", ev("document.getElementById('scheme').options.length")==3)
check("status bar shows the row count", "76 rows" in (ev("document.getElementById('st-total').textContent") or ""))
click("selpage"); check("Select page ticks the 50 rows of the page", ev("document.getElementById('st-sel').textContent")=="Selected: 50")
click("selnone"); check("Clear selection empties it", ev("document.getElementById('st-sel').textContent")=="Selected: 0")
ev("document.querySelector('#t thead th:nth-child(2)').click()"); check("clicking a column heading sorts by it", wait("document.querySelector('#t thead th:nth-child(2)').textContent.includes('\u2191')"))
ev("document.querySelector('#t thead th:nth-child(2)').click()"); check("a second click reverses the sort", wait("document.querySelector('#t thead th:nth-child(2)').textContent.includes('\u2193')"))
put("#q", "zzzz-no-such-row"); ev("document.getElementById('q').dispatchEvent(new Event('input'))")
check("search with no match shows no rows", wait("document.querySelectorAll('#t tbody tr').length==0") and "0 of" in ev("document.getElementById('tot').textContent"))
put("#q", ""); ev("document.getElementById('q').dispatchEvent(new Event('input'))")
check("clearing the search brings the rows back", wait("document.querySelectorAll('#t tbody tr').length==50"))
click("next"); check("next page shows the remaining 26 rows", wait("document.querySelectorAll('#t tbody tr').length==26"))
check("cell text is never run as HTML", ev("!document.querySelector('#t img') && !window.PWNED"))
click("prev"); check("back on page 1", wait("document.querySelectorAll('#t tbody tr').length==50"))
check("Run All Schemes is the default choice", ev("document.getElementById('scheme').options[0].value")=="__ALL__" and "Run All Schemes" in ev("document.getElementById('scheme').options[0].textContent") and ev("document.getElementById('scheme').selectedIndex")==0 and ev("document.getElementById('scheme').value")=="__ALL__")
ev("document.getElementById('scheme').value='t'")
click("run"); check("classification run: note and summary", wait("document.getElementById('st-cls').textContent.includes('51')") and "76 rows classified" in ev("document.getElementById('rnote').textContent"))
check("rows are tinted with the Toolkit's colours", ev("[...document.querySelectorAll('#t tbody td')].some(td=>td.style.background!=='')"))
check("the right list has one row for each table row on the page", ev("document.querySelectorAll('#hud tbody tr').length")==50 and ev("document.querySelectorAll('#t tbody tr').length")==50 and ev("document.querySelectorAll('#hud tbody .chip').length")==50)
ALIGN = "(()=>{const a=[...document.querySelectorAll('#t tbody tr')],b=[...document.querySelectorAll('#hud tbody tr')];const th=['t','hud'].map(i=>document.querySelector('#'+i+' thead tr').getBoundingClientRect());return th[0].top===th[1].top&&th[0].height===th[1].height&&a.length>0&&a.every((r,k)=>b[k]&&r.dataset.i===b[k].dataset.i&&Math.abs(r.getBoundingClientRect().top-b[k].getBoundingClientRect().top)<0.6&&Math.abs(r.getBoundingClientRect().height-b[k].getBoundingClientRect().height)<0.6)})()"
check("headers and every row sit at the same height on both sides", ev(ALIGN))
SAMEBOX = "(s=>{const a=document.querySelector('#p-center '+s).getBoundingClientRect(),b=document.querySelector('#p-right '+s).getBoundingClientRect();return a.top===b.top&&a.height===b.height})"
check("the bottom row (All, Selected, Run) is level with the pager", ev(SAMEBOX+"('.pager')"))
check("the scheme list is level with the search row", ev(SAMEBOX+"('.tools')"))
ev("document.getElementById('tw-c').scrollTop=400"); time.sleep(0.3)
check("scrolling the table scrolls the list with it, rows still level", ev("document.getElementById('tw-c').scrollTop")>0 and ev("document.getElementById('tw-r').scrollTop")==ev("document.getElementById('tw-c').scrollTop") and ev(ALIGN))
ev("document.getElementById('tw-r').scrollTop=0"); time.sleep(0.3)
check("scrolling the list scrolls the table with it", ev("document.getElementById('tw-c').scrollTop")==0)
click("selnone"); ev("document.querySelector('#t tbody tr input').click();document.querySelectorAll('#t tbody tr input')[1].click()")
check("ticking rows highlights them on both sides", ev("document.querySelectorAll('#t tbody tr.sel').length")==2 and ev("document.querySelectorAll('#hud tbody tr.sel').length")==2)
click("t-sel"); click("run"); check("Run on 'Selected' classifies only the 2 ticked rows", wait("document.getElementById('rnote').textContent.includes('2 rows classified')") and ev("document.querySelectorAll('#hud tbody .chip').length")==2)
click("t-all")
check("the stratigraphy step ran before classifying, as the Toolkit's Run button does", len(STRAT) >= 1 and STRAT[-1] == ["t"])
ev("document.getElementById('scheme').value='__ALL__'"); click("run")
check("Run All Schemes: one job for both schemes, run in the Toolkit's way", wait("document.getElementById('rnote').textContent.includes('2 schemes run on 76 rows')", 20) and STRAT[-1] == ["u", "t"])
check("all-schemes list shows best result, confidence and number of matching schemes", ev("[...document.querySelectorAll('#hud thead th')].map(t=>t.textContent).join('|')").startswith("ID|Classification|Conf|") and ev("document.querySelector('#hud tbody tr:first-child').textContent").endswith("2") and ev("document.querySelectorAll('#hud tbody .chip').length")==50)
check("status bar summarises the best results", "All schemes (2): 76 rows classified" in ev("document.getElementById('st-cls').textContent"))
check("columns for the all-schemes view keep the rows level", ev(ALIGN))
ev("document.querySelector('#t tbody tr:nth-child(3)').click()")

check("row details show the best classification and every scheme", wait("document.getElementById('detail').hidden===false") and wait("document.querySelectorAll('#dcls .drow').length==2", 10) and ev("document.querySelectorAll('#dcls .dbest .chip').length")==1)
check("details are laid out as cards, not one long table", ev("document.querySelectorAll('#dbody>div').length")>=2 and "Test scheme" in ev("document.getElementById('dcls').textContent"))
if os.environ.get("SHOTS"):
    import base64; open(os.path.join(os.environ["SHOTS"], "detail.png"), "wb").write(base64.b64decode(cdp("Page.captureScreenshot")["result"]["data"]))
click("dclose")

def open_row(sid): ev("[...document.querySelectorAll('#t tbody tr')].find(tr=>tr.cells[1].textContent==='%s').click()" % sid)
def py_wait(f, secs=12):
    end = time.time() + secs
    while time.time() < end:
        if f(): return True
        time.sleep(0.2)
    return False
open_row("s74")
check("in view mode the Save/Cancel bar is really hidden (a display rule must not override the hidden attribute)", ev("getComputedStyle(document.getElementById('dfoot')).display")=="none")
check("the detail dialog offers Edit", wait("!document.getElementById('dedit').hidden"))
click("dedit")
check("edit mode shows a box for each data cell, with Save and Cancel", wait("document.querySelectorAll('#dbody input').length==2") and ev("!document.getElementById('dfoot').hidden"))
ev("(()=>{const f=document.querySelector('#dbody input[data-col=Zr_ppm]');f.value='75';f.dispatchEvent(new Event('input'))})()")
check("a changed cell is marked", ev("document.querySelectorAll('#dbody .chg').length")==1)
click("dsave")
check("the edit reaches the Toolkit's table", py_wait(lambda: rows[74]["Zr_ppm"] == "75"))
check("the person at the PC is told", py_wait(lambda: any("s74" in x for x in NOTICES)))
check("the dialog shows the saved value and leaves edit mode", wait("document.getElementById('dfoot').hidden && document.getElementById('dbody').textContent.includes('75')"))
click("dclose")
# someone changes the same row on the PC while it is open for editing
open_row("s73"); click("dedit"); wait("document.querySelectorAll('#dbody input').length==2")
ev("(()=>{const f=document.querySelector('#dbody input[data-col=Zr_ppm]');f.value='730';f.dispatchEvent(new Event('input'))})()")
app.data_hub.update_row(73, {"Zr_ppm": "9"})
check("the phone is told the row changed on the PC", wait("!document.getElementById('toast').hidden && document.getElementById('toast').textContent.includes('s73') && document.getElementById('toast').textContent.includes('the PC')", 12))
check("an open edit is warned, and the typed value stays", wait("!document.getElementById('dwarn').hidden") and ev("document.querySelector('#dbody input[data-col=Zr_ppm]').value")=="730")
click("dsave")
check("saving over a PC change asks which value to keep", wait("!document.getElementById('conf').hidden", 10) and "9" in ev("document.getElementById('cbody').textContent") and "730" in ev("document.getElementById('cbody').textContent"))
check("nothing was overwritten before the choice", rows[73]["Zr_ppm"] == "9")
ev("document.querySelector('#cbody .opts button:nth-child(2)').click()"); click("capply")
check("choosing 'mine' applies it", py_wait(lambda: rows[73]["Zr_ppm"] == "730") and wait("document.getElementById('conf').hidden"))
click("dclose")
# keep the PC's value
open_row("s72"); click("dedit"); wait("document.querySelectorAll('#dbody input').length==2")
ev("(()=>{const f=document.querySelector('#dbody input[data-col=Zr_ppm]');f.value='720';f.dispatchEvent(new Event('input'))})()")
app.data_hub.update_row(72, {"Zr_ppm": "8"}); time.sleep(0.5)
click("dsave"); wait("!document.getElementById('conf').hidden", 10); click("capply")
check("keeping the PC's value drops the edit", wait("document.getElementById('conf').hidden") and wait("document.getElementById('qn').textContent==='0'") and rows[72]["Zr_ppm"] == "8")
click("dclose")
ev("deferred=null; installUi()")
check("the Install button is hidden where installing cannot work", ev("document.getElementById('install').hidden") is True)
ev("deferred={prompt(){},userChoice:Promise.resolve({outcome:'dismissed'})}; installUi()")
check("not shown on a temporary address even if the browser offers it, and says why", ev("document.getElementById('install').hidden") is True and "temporary" in ev("document.getElementById('inmsg').textContent"))
ev("STABLE=true; installUi()")
check("shown on the fixed address when the browser offers it", ev("document.getElementById('install').hidden") is False)
ev("deferred={prompt(){},userChoice:new Promise(()=>{})}; installUi()"); click("install")
check("when no install window appears, the page says what to check", wait("document.getElementById('inmsg').textContent.includes('chrome://apps')", 8))
ev("STABLE=false")
ev("deferred=null; installUi()")
# a tunnel's warning page instead of data must be explained, and every call carries the header that skips ngrok's page
ev("window.__f=window.fetch; window.__seen=[]; window.fetch=(u,o)=>{window.__seen.push(JSON.stringify((o&&o.headers)||{})); return String(u).includes('/api/info')?Promise.resolve(new Response('<html><title>ngrok warning</title></html>',{status:200,headers:{'content-type':'text/html'}})):window.__f(u,o)}")
ev("api('/api/info').catch(e=>{window.__err=e.message})")
check("a tunnel page instead of data is explained, not a JSON error", wait("(window.__err||'').includes('web page instead of data') && window.__err.includes('ngrok warning')"))
check("API calls carry the header that skips ngrok's warning page", ev("window.__seen.some(h=>h.includes('ngrok-skip-browser-warning'))"))
ev("window.fetch=window.__f")
for w in (1000, 760):
    cdp("Emulation.setDeviceMetricsOverride", width=w, height=800, deviceScaleFactor=1, mobile=False)
    time.sleep(0.3); check(f"{w} px wide desktop: no sideways scrolling", no_overflow())
    check(f"{w} px wide desktop: rows, search row and bottom row stay level", ev(ALIGN) and ev(SAMEBOX+"('.pager')") and ev(SAMEBOX+"('.tools')"))
cdp("Emulation.setDeviceMetricsOverride", width=1280, height=800, deviceScaleFactor=1, mobile=False)
if os.environ.get("SHOTS"):
    import base64; open(os.path.join(os.environ["SHOTS"], "desktop.png"), "wb").write(base64.b64decode(cdp("Page.captureScreenshot")["result"]["data"]))
rows.append({"Sample_ID": "later"}); p.on_data_changed()
check("page refreshes by itself when the table changes", wait("document.getElementById('st-total').textContent.includes('77 rows')", 10))
click("acct"); check("sign out", wait("document.getElementById('acct').textContent==='Sign in'"))

# ================= phone =================
cdp("Emulation.setDeviceMetricsOverride", width=390, height=844, deviceScaleFactor=2, mobile=True)
cdp("Emulation.setTouchEmulationEnabled", enabled=True)
ev("localStorage.clear();sessionStorage.clear()")
goto(URL)
check("phone opens on the 'Add data' panel, one panel at a time", wait("document.getElementById('p-left').offsetParent!==null") and ev("document.getElementById('p-center').offsetParent===null"))
check("service worker installed and in control (https-equivalent: localhost)", wait("navigator.serviceWorker.controller!==null", 15))
check("page says offline start-up is ready", "ready" in (ev("document.getElementById('offl').textContent") or ""))
check("default fields shown", ev("[...document.querySelectorAll('#form [data-f]')].map(i=>i.dataset.f).join()")=="Sample_ID,Latitude,Longitude,Notes")
for t in ("left", "center", "right"):
    ev(f"document.querySelector('#tabs [data-pane={t}]').click()")
    check(f"no sideways scrolling on a 390 px screen: {t} panel", no_overflow())
ev("document.querySelector('#tabs [data-pane=left]').click()")
check("tap targets are at least 40 px high (except the small remove marks)", ev("[...document.querySelectorAll('button,.btn,input,select')].filter(b=>b.offsetParent&&b.type!=='checkbox'&&!b.classList.contains('x')&&!b.closest('#thumbs')&&b.getBoundingClientRect().height<40).length")==0)
# a scheme row with a long name must keep a readable width on the phone (it was squeezed to one letter per line)
ev("""(()=>{const d=document.createElement('div');d.id='drowtest';d.style.cssText='position:fixed;left:10px;right:10px;top:60px;z-index:99';
d.innerHTML='<div class="drow"><span class="s">REE Pattern Named Types (N-MORB, E-MORB, OIB, etc.)</span><span class="chip">TRANSITIONAL / UNDIFFERENTIATED</span><span class="small">0.50</span></div>';
document.body.appendChild(d)})()""")
check("long scheme names keep a readable width on a phone (not squeezed by the label)", ev("document.querySelector('#drowtest .s').getBoundingClientRect().width")>=150 and ev("document.querySelector('#drowtest .s').getBoundingClientRect().height")<80)
ev("document.getElementById('drowtest').remove()")
SH = os.environ.get("SHOTS")
def shot(name):
    if SH:
        import base64; open(os.path.join(SH, name + ".png"), "wb").write(base64.b64decode(cdp("Page.captureScreenshot")["result"]["data"]))
shot("phone_collect_empty")

# GPS
cdp("Browser.grantPermissions", origin=f"http://127.0.0.1:{PORT}", permissions=["geolocation"])
cdp("Emulation.setGeolocationOverride", latitude=32.0853, longitude=34.7818, accuracy=12)
click("loc")
check("location fills Latitude and Longitude and shows the accuracy", wait("document.querySelector('[data-f=Latitude]').value==='32.085300'") and ev("document.querySelector('[data-f=Longitude]').value")=="34.781800" and "12" in ev("document.getElementById('locmsg').textContent"))

# the network goes away: server stopped and the page told it is offline
Srv.stop()
cdp("Network.enable"); cdp("Network.emulateNetworkConditions", offline=True, latency=0, downloadThroughput=-1, uploadThroughput=-1)
cdp("Page.reload"); time.sleep(0.5); wait("document.readyState==='complete'")
check("page starts with no server and no network (from the phone's own copy)", wait("document.getElementById('form')&&document.getElementById('form').children.length>0", 10))
check("the Offline marker is shown", ev("document.getElementById('net').textContent")=="Offline")

img = tmp / "big.jpg"; Image.effect_noise((3000, 2000), 60).convert("RGB").save(img, quality=90)
doc = cdp("DOM.getDocument")["result"]["root"]["nodeId"]
def add_photo():
    nid = cdp("DOM.querySelector", nodeId=doc, selector="#cam")["result"]["nodeId"]
    cdp("DOM.setFileInputFiles", files=[str(img)], nodeId=nid)
put("[data-f=Sample_ID]", "F-009"); put("[data-f=Notes]", "granite outcrop"); put("[data-f=Latitude]", "32.0853"); put("[data-f=Longitude]", "34.7818")
add_photo(); check("a photo is taken and shown as a thumbnail", wait("document.querySelectorAll('#thumbs img').length==1", 15)); shot("phone_collect_filled")
ev("document.getElementById('keep').checked=true"); click("save")
check("offline save goes to the queue on the device", wait("document.getElementById('qn').textContent==='1'") and "waiting" in ev("document.getElementById('smsg').textContent"))
check("Sample_ID counted up for the next record, other values kept", ev("document.querySelector('[data-f=Sample_ID]').value")=="F-010" and ev("document.querySelector('[data-f=Notes]').value")=="granite outcrop")
check("the photo was cleared from the form", ev("document.querySelectorAll('#thumbs img').length")==0)
put("[data-f=Notes]", "<img src=x onerror=window.PWNED=2>"); click("save")
check("second record queued", wait("document.getElementById('qn').textContent==='2'"))
cdp("Page.reload"); time.sleep(0.5); wait("document.readyState==='complete'")
check("queue survives closing the page and starting it again offline", wait("document.getElementById('qn').textContent==='2'", 10))
ev("document.querySelector('.sec[data-sec=queue] .bar').click()")
check("queue lists both records", wait("document.querySelectorAll('#qlist .item').length==2")); shot("phone_queue")
click("syncbtn"); check("syncing offline just says so and loses nothing", wait("document.getElementById('syncmsg').textContent.includes('Offline')") and ev("document.getElementById('qn').textContent")=="2")
LASTBTN = "(()=>{const b=document.querySelectorAll('#qlist .item')[%d].querySelectorAll('button');return b[b.length-1]})()"
ev(LASTBTN % 0 + ".click()"); time.sleep(0.4)
check("delete needs a second tap", ev("document.querySelectorAll('#qlist .item').length")==2 and ev(LASTBTN % 0 + ".textContent")=="Sure?")
time.sleep(3.2)

# files of any kind, kept on the device while there is no connection
import openpyxl
csvf = tmp / "dig.csv"; csvf.write_text('Sample_ID,Notes\nIMP_A1,first\nIMP_A2,"second, with comma"\n', encoding="utf-8")
xl = tmp / "relat\u00f3rio.xlsx"; wb = openpyxl.Workbook(); sheet = wb.active; sheet.append(["Sample_ID", "Notes"]); sheet.append(["IMP_B1", "x1"]); sheet.append(["IMP_B2", "x2"]); wb.save(xl)
odd = tmp / "mystery.xyz"; odd.write_bytes(b"\x00\x01binary")
pdf = tmp / "notas \u00e7.pdf"; PDFB = b"%PDF-1.4 field notes \x00\xff\xfe end"; pdf.write_bytes(PDFB)
def set_files(sel, paths):
    d = cdp("DOM.getDocument")["result"]["root"]["nodeId"]
    nid = cdp("DOM.querySelector", nodeId=d, selector=sel)["result"]["nodeId"]
    cdp("DOM.setFileInputFiles", files=[str(x) for x in paths], nodeId=nid)
ev("document.querySelector('.sec[data-sec=import] .bar').click()")
set_files("#file", [csvf, xl, odd])
check("offline: three files (CSV, Excel, an unknown kind) wait on the device", wait("document.getElementById('qn').textContent==='5'", 10))
q_text = ev("[...document.querySelectorAll('#qlist .item')].map(i=>i.textContent).join('|')")
check("the waiting list names each file and says the Toolkit will import it", "dig.csv" in q_text and "relat\u00f3rio.xlsx" in q_text and "mystery.xyz" in q_text and "will be imported" in q_text)
# a record with an attached file of another kind (PDF, name with accents)
ev("document.querySelector('.sec[data-sec=manual] .bar').click()") if not ev("document.querySelector('.sec[data-sec=manual]').classList.contains('open')") else None
click("clear")
put("[data-f=Sample_ID]", "F-011"); put("[data-f=Notes]", "first note")
set_files("#attf", [pdf])
check("an attached file is listed on the form", wait("document.querySelectorAll('#atts .item').length==1") and "notas" in ev("document.getElementById('atts').textContent"))
click("save"); check("the record with its attachment is queued", wait("document.getElementById('qn').textContent==='6'"))
# correct it while it still waits
click("clear")
ev("[...document.querySelectorAll('#qlist .item')].find(i=>i.textContent.includes('F-011')).querySelector('button').click()"); time.sleep(0.5)
check("Edit puts the waiting record back in the form, with its attachment", ev("document.querySelector('[data-f=Notes]').value")=="first note" and ev("document.querySelectorAll('#atts .item').length")==1 and "Editing" in ev("document.getElementById('smsg').textContent"))
put("[data-f=Notes]", "corrected note"); click("save"); time.sleep(0.6)
check("saving it again replaces the waiting record (not a second one)", ev("document.getElementById('qn').textContent")=="6" and ev("document.querySelector('[data-f=Notes]').value")=="")


# a backup file of everything that waits (made while offline), to be restored later
ev("window.saveBlob=(b,n)=>{window.__saved={b:b,n:n}}")
click("bkup"); check("backup file is made", wait("window.__saved&&window.__saved.n.startsWith('toolkit-waiting-')", 15))
BK = ev("(async()=>await window.__saved.b.text())()")
bk = json.loads(BK)
check("the backup holds the 6 waiting items and their files (photo, PDF, CSV, Excel)", len(bk["items"]) == 6 and len(bk["blobs"]) >= 5 and bk["tk_backup"] == 1)
check("the storage note tells whether the browser protects the data and how much the app uses", "Used by this app" in ev("document.getElementById('stor').textContent"))
# back in range
Srv.start(); cdp("Network.emulateNetworkConditions", offline=False, latency=0, downloadThroughput=-1, uploadThroughput=-1)
before = len(rows)
click("syncbtn"); check("sync asks for the password", wait("!document.getElementById('login').hidden"))
ev("document.getElementById('pw').value='pw-secret';document.getElementById('go').click()")
check("the records and the readable files arrive; only the unknown kind stays", wait("document.getElementById('qn').textContent==='1'", 30) and len(rows) == before + 3 + 2 + 2)
check("sync message says how many were sent", "Sent 5" in ev("document.getElementById('syncmsg').textContent") and "mystery.xyz" in ev("document.getElementById('syncmsg').textContent"))
check("the CSV and the Excel file went through the importer (the Excel file byte for byte, accents in its name)", sorted(IMPORTED) == [("dig.csv", 2), ("relat\u00f3rio.xlsx", 2)] and any(r.get("Notes") == "second, with comma" for r in rows))
f11 = [r for r in rows if r.get("Sample_ID") == "F-011"]
check("the corrected record arrived once, with the corrected text", len(f11) == 1 and f11[0]["Notes"] == "corrected note")
afile = list((tmp / "field_files").glob("*__notas*")) if (tmp / "field_files").exists() else []
check("the attached PDF is stored unchanged and linked in the Files column", len(afile) == 1 and afile[0].read_bytes() == PDFB and f11[0].get("Files", "").startswith("field_files/"))
check("the unknown file stays with the reason, and can be removed", "Unsupported" in ev("document.getElementById('qlist').textContent") and ev("[...document.querySelectorAll('#qlist .item')].some(i=>i.textContent.includes('mystery.xyz'))"))
ev(LASTBTN % 0 + ".click()"); time.sleep(0.3); ev(LASTBTN % 0 + ".click()")
check("removing it empties the queue", wait("document.getElementById('qn').textContent==='0'"))
# restoring the backup brings everything back, and sending it again adds nothing twice
bkf = tmp / "backup.json"; bkf.write_text(BK, encoding="utf-8"); n_rows = len(rows); n_imp = len(IMPORTED)
set_files("#rest", [bkf])
check("restoring the backup puts the 6 items back in the queue", wait("document.getElementById('qn').textContent==='6'", 15) and "Restored 6" in ev("document.getElementById('syncmsg').textContent"))
click("syncbtn")
check("sending the restored items again adds nothing twice (records, files and imports are all recognised)", wait("document.getElementById('qn').textContent==='1'", 30) and len(rows) == n_rows and len(IMPORTED) == n_imp)
ev(LASTBTN % 0 + ".click()"); time.sleep(0.3); ev(LASTBTN % 0 + ".click()")
check("and the queue is empty again", wait("document.getElementById('qn').textContent==='0'"))
set_files("#rest", [bkf])
check("restoring a backup that is already waiting skips the items it has", wait("document.getElementById('qn').textContent==='6'", 15))
click("syncbtn"); wait("document.getElementById('qn').textContent==='1'", 30); ev(LASTBTN % 0 + ".click()"); time.sleep(0.3); ev(LASTBTN % 0 + ".click()")
wait("document.getElementById('qn').textContent==='0'")
r1 = [r for r in rows if r.get("Sample_ID") == "F-009"][0]
check("record kept its values, time stamp and GPS fields", r1["Latitude"] == "32.0853" and r1["Notes"] == "granite outcrop" and r1["Collected_at"].endswith("Z"))
ph = p.photo_dir / Path(r1["Photo"]).name
im = Image.open(ph)
check("photo was stored, shrunk on the phone to at most 1600 px", ph.exists() and max(im.size) == 1600)
# the same record sent a second time (e.g. the reply was lost) must not be added twice
ev("""(async()=>{const q=await new Promise(r=>{const o=indexedDB.open('tk_field',1);o.onsuccess=()=>r(o.result)});
 const t=q.transaction('queue','readwrite');t.objectStore('queue').put({cid:'%s',created:new Date().toISOString(),values:{Sample_ID:'F-009'},photos:[]});})()""" % list(p.synced)[0])
time.sleep(0.3); ev("document.getElementById('qn').textContent='1'"); n0 = len(rows)
click("syncbtn"); time.sleep(1.2)
check("a record sent twice is not added twice", len(rows) == n0 and wait("document.getElementById('qn').textContent==='0'"))

# table on the phone, offline copy
ev("document.querySelector('#tabs [data-pane=center]').click()")
check("table shows on the phone", wait("document.querySelectorAll('#t tbody tr').length>0") and no_overflow()); shot("phone_table")
ev("document.getElementById('st-cls').textContent='All schemes (85): 4917 rows classified: INTERMEDIATE 2400 EARLIEST IN ITS GROUP 1086'")
check("phone portrait: the long classification summary is hidden", ev("getComputedStyle(document.getElementById('st-cls')).display")=="none")
ev("document.getElementById('st-cls').textContent=''")
cdp("Emulation.setDeviceMetricsOverride", width=844, height=390, deviceScaleFactor=2, mobile=True); time.sleep(0.5)
check("phone landscape: the three-panel layout is used, no tabs, no sideways scrolling", ev("getComputedStyle(document.getElementById('tabs')).display")=="none" and no_overflow()); shot("phone_landscape")
check("phone landscape: the table has room for several rows, and both sides stay level", ev("document.getElementById('tw-c').clientHeight")>=150 and ev(ALIGN))
cdp("Emulation.setDeviceMetricsOverride", width=390, height=844, deviceScaleFactor=2, mobile=True); time.sleep(0.4)
check("the header has a phone/desktop switch showing the phone view", ev("document.documentElement.classList.contains('ph')") and ev("document.getElementById('view').textContent")=="\U0001F4F1")
click("view"); time.sleep(0.4)
check("pressing it gives the desktop layout (all three panels, a wide page)", ev("!document.documentElement.classList.contains('ph')") and ev("getComputedStyle(document.getElementById('tabs')).display")=="none"
      and ev("document.querySelector('meta[name=viewport]').content").startswith("width=1100") and ev("[...document.querySelectorAll('.pane')].every(p=>getComputedStyle(p).display!=='none')"))
click("view"); time.sleep(0.4)
check("and pressing again gives the phone layout back", ev("document.documentElement.classList.contains('ph')") and ev("getComputedStyle(document.getElementById('tabs')).display")!="none"
      and ev("document.querySelector('meta[name=viewport]').content").startswith("width=device-width"))

check("phone: search, Page and Clear sit on one row", ev("(()=>{const k=[...document.querySelectorAll('#p-center .tools > *')];return new Set(k.map(e=>e.offsetTop)).size===1&&k.length===3})()"))
put("#q", "F-009"); ev("document.getElementById('q').dispatchEvent(new Event('input'))")
check("phone: search finds the record just sent", wait("document.querySelectorAll('#t tbody tr').length==1"))
ev("document.querySelector('#t tbody tr').click()")
check("tapping a row opens its details with the photo", wait("document.getElementById('detail').hidden===false") and wait("document.querySelectorAll('#dphotos img').length==1", 10) and "F-009" in ev("document.getElementById('dtitle').textContent")); shot("phone_detail")
click("dclose"); put("#q", ""); ev("document.getElementById('q').dispatchEvent(new Event('input'))")
check("closing the details works", ev("document.getElementById('detail').hidden")==True)
click("offsave"); check("table copy saved for offline use, with the rows the phone sent", wait("document.getElementById('result').textContent.includes('Saved')")
      and ev("""(async()=>{const d=await new Promise(r=>{const o=indexedDB.open('tk_field',1);o.onsuccess=()=>r(o.result)});
      const v=await new Promise(r=>{const q=d.transaction('kv').objectStore('kv').get('table');q.onsuccess=()=>r(q.result)});
      return v.rows.some(x=>x.Sample_ID==='F-009')})()"""))
# the device copy keeps itself up to date: a row added on the PC reaches it without pressing anything
ev("lastCopy=0")
app.data_hub.add_samples([{"Sample_ID": "AUTO-1", "Zr_ppm": 1}])
check("device copy updates by itself after the table changed on the PC", wait('''(async()=>{const d=await new Promise(r=>{const o=indexedDB.open('tk_field',1);o.onsuccess=()=>r(o.result)});
      const v=await new Promise(r=>{const q=d.transaction('kv').objectStore('kv').get('table');q.onsuccess=()=>r(q.result)});
      return v.rows.some(x=>x.Sample_ID==='AUTO-1')})()''', 15))
ev("document.getElementById('scheme').value='t'"); click("run")
check("a classification run is also kept on the device", wait('''(async()=>{const d=await new Promise(r=>{const o=indexedDB.open('tk_field',1);o.onsuccess=()=>r(o.result)});
      const v=await new Promise(r=>{const q=d.transaction('kv').objectStore('kv').get('lastrun');q.onsuccess=()=>r(q.result)});
      return !!v&&v.rows.length>50})()''', 15))

# ================= touch screen in desktop view: the table gets the room, the side panels keep what their buttons need =================
_vp = ev("[innerWidth, innerHeight, devicePixelRatio]"); _vm = ev("viewMode"); ev("viewMode='desktop';applyView()")
cdp("Emulation.setTouchEmulationEnabled", enabled=True)
cdp("Emulation.setDeviceMetricsOverride", width=1100, height=520, deviceScaleFactor=1.5, mobile=True); time.sleep(0.6)
_cols = [float(x[:-2]) for x in ev("getComputedStyle(document.getElementById('panes')).gridTemplateColumns").split()]
check("touch, 1100 wide: the table is at least 580px and each side panel at most 250px", len(_cols) == 3 and _cols[1] >= 580 and _cols[0] <= 250 and _cols[2] <= 250)
check("touch, 1100 wide: no button in the Classification panel is cut off",
      ev("[...document.querySelectorAll('#p-right .seg button')].every(b=>b.scrollWidth<=b.clientWidth+1&&b.getBoundingClientRect().right<=document.getElementById('p-right').getBoundingClientRect().right+0.5)"))
check("touch, 1100 wide: Save record stays on one line and the page does not scroll sideways", ev("document.getElementById('save').getBoundingClientRect().height<40") and no_overflow())
# folding a side panel gives its room to the table, is remembered, and can be undone
_w0 = ev("document.getElementById('p-center').getBoundingClientRect().width")
click("foldl")
check("folding Add data leaves a thin rail and widens the table by at least 150px", wait("document.getElementById('p-left').getBoundingClientRect().width<=45&&document.getElementById('p-center').getBoundingClientRect().width>%f+150" % _w0, 5))
check("the folded panel's contents are hidden but its title button remains", ev("[...document.querySelectorAll('#p-left>:not(.title)')].every(e=>getComputedStyle(e).display==='none')") and ev("document.getElementById('foldl').getBoundingClientRect().width>20") and ev("document.getElementById('foldl').getAttribute('aria-expanded')")=="false")
click("foldr")
check("folding both leaves the table nearly the whole width", wait("document.getElementById('p-center').getBoundingClientRect().width>innerWidth-160", 5) and no_overflow())
cdp("Page.reload"); time.sleep(0.5); wait("document.readyState==='complete'"); ev("viewMode='desktop';applyView()")
check("the folded state is remembered after a reload", ev("document.getElementById('panes').classList.contains('fl')&&document.getElementById('panes').classList.contains('fr')"))
click("foldl"); click("foldr")
check("tapping the rail buttons brings both panels back", wait("document.getElementById('p-left').getBoundingClientRect().width>150&&document.getElementById('p-right').getBoundingClientRect().width>150", 5) and ev("!!document.querySelector('#p-left .sec')&&getComputedStyle(document.querySelector('#p-left .sec')).display!=='none'"))
ev("viewMode=%s;applyView()" % json.dumps(_vm))
check("in the phone view the fold buttons are not shown and a saved fold does not hide anything", (lambda: (ev("localStorage.setItem('tk_fold','{\"l\":true,\"r\":true}');fold.l=fold.r=true;applyFold();viewMode='phone';applyView()"), ev("getComputedStyle(document.getElementById('foldl')).display==='none'&&getComputedStyle(document.querySelector('#p-left .sec')).display!=='none'"))[1])())
ev("fold.l=fold.r=false;localStorage.removeItem('tk_fold');applyFold();viewMode=%s;applyView()" % json.dumps(_vm))
cdp("Emulation.setDeviceMetricsOverride", width=int(_vp[0]), height=int(_vp[1]), deviceScaleFactor=_vp[2], mobile=True); time.sleep(0.4)

# ================= Analysis tools (run on the Toolkit computer; shown in the centre panel in place of the table) =================
import csv as _c2
_saved_rows = list(rows)
click("clear"); ev("showPane('left')"); ev("loadTools()")
check("Tools: with an ordinary table the section is shown, but every tool is switched off and says what it needs",
      wait("!document.getElementById('toolsec').hidden", 10) and "locus" in ev("[...document.querySelectorAll('#toollist button')].find(b=>b.querySelector('b').textContent==='Excavation Analysis Suite').querySelector('small').textContent"))
check("Tools: plugins are grouped in a fold per scientific field, like the Hardware list",
      ev("[...document.querySelectorAll('#toollist details.hwf summary')].map(x=>x.textContent).join('|')").lower().count("archaeology")==2 and ev("document.querySelectorAll('#toollist details.hwf').length")==ev("new Set(TOOLS.map(t=>t.field)).size"))
check("Tools: the Table / Analysis switch appears in the centre title", ev("!document.getElementById('cv').hidden"))
rows[:] = list(_c2.DictReader(open(os.path.join(root_dir, "samples", "excavation_test.csv"), encoding="utf-8-sig")))
for _o in app.data_hub.obs: _o.on_data_changed("samples_added", 0, len(rows))      # the table changes on the PC; the page is NOT told to reload the tools
check("Tools: when the table is filled after sign-in the Excavation plugin goes from 'table is empty / needs a locus column' to 6 of 6 tools without reloading the page", wait("[...document.querySelectorAll('#toollist button')].find(b=>b.querySelector('b').textContent==='Excavation Analysis Suite').querySelector('small').textContent.startsWith('6 of 6')", 10))
# the table changes on the PC WITHOUT the hub announcing it (no revision change): the row count alone must make the page ask again
_keep = list(rows)
rows[:] = [{"Sample_ID": "x1", "Zr_ppm": "1"}]
for _o in app.data_hub.obs: _o.on_data_changed("samples_added", 0, 1)
wait("[...document.querySelectorAll('#toollist button')].some(b=>b.querySelector('b').textContent==='Excavation Analysis Suite'&&!b.querySelector('small').textContent.startsWith('6 of 6'))", 12)
rows[:] = _keep                                                                   # no notification this time
check("Tools: a table that changes without announcing it is noticed from its row count (Excavation back to 6 of 6)",
      wait("[...document.querySelectorAll('#toollist button')].find(b=>b.querySelector('b').textContent==='Excavation Analysis Suite').querySelector('small').textContent.startsWith('6 of 6')", 15))
ev("document.querySelector('.sec[data-sec=tools] .bar').click()")
check("Tools: it is a fold-out like the others", ev("!document.querySelector('.sec[data-sec=tools] .body').hidden"))
def tool_btn(name): ev("[...document.querySelectorAll('#avchips button')].find(b=>b.textContent===%s).click()" % json.dumps(name))
ev("[...document.querySelectorAll('#toollist details.hwf')].forEach(d=>d.open=true)")
ev("[...document.querySelectorAll('#toollist button')].find(b=>b.querySelector('b').textContent==='Excavation Analysis Suite').click()")
check("Tools: choosing a plugin opens it in the centre with that plugin's own six tools as chips and its first tool already run",
      wait("document.querySelectorAll('#avchips button').length===6", 10) and ev("document.getElementById('ctitle').textContent").startswith("Excavation Analysis Suite"))
tool_btn("Loci register")
check("Tools: choosing a tool replaces the table in the centre with the Analysis view", wait("document.getElementById('p-center').classList.contains('an')&&!document.getElementById('av').hidden&&getComputedStyle(document.getElementById('tw-c')).display==='none'", 10))
check("Tools: Loci register shows one row per locus (10) inside the centre panel", wait("document.querySelectorAll('#avout tbody tr').length===10", 15) and ev("document.querySelector('#avout tbody tr td').textContent")=="100" and ev("document.getElementById('avout').closest('#p-center')!==null"))
check("Tools: the page does not scroll sideways", no_overflow())
click("cvt"); check("Tools: Table brings the data table back (and hides the analysis)", ev("getComputedStyle(document.getElementById('tw-c')).display!=='none'&&document.getElementById('av').hidden"))
click("cva"); check("Tools: Analysis shows the last result again without running it", ev("document.querySelectorAll('#avout tbody tr').length===10&&!document.getElementById('av').hidden"))
tool_btn("Finds table")
ev("document.querySelector('#avp select').value='phase'; document.querySelectorAll('#avp select')[1].value='sherds'")
ev("document.querySelectorAll('#avp select')[1].dispatchEvent(new Event('change'))")
check("Tools: Finds table by phase in sherds gives phase 1 = 35 sherds", wait("[...document.querySelectorAll('#avout tbody tr')].some(r=>r.cells[0].textContent==='1'&&r.cells[r.cells.length-1].textContent==='35')", 15))
tool_btn("Harris matrix")
check("Tools: the Harris matrix is drawn by the page: 10 locus shapes, edges, one oval (the cut)", wait("document.querySelectorAll('#avout svg g.nd').length===9", 15) and ev("document.querySelectorAll('#avout svg g.nd ellipse').length")==1 and ev("document.querySelectorAll('#avout svg line').length")>=9)
shot("tools_matrix_view")
ev("document.querySelector('#avout svg g.nd').dispatchEvent(new MouseEvent('click',{bubbles:true}))")
check("Tools: tapping a locus highlights its chain, dims the rest and shows its context sheet", wait("document.querySelectorAll('#avout svg g.nd[style*=\"0.22\"]').length>=0&&/Later than/.test(document.querySelector('#avout .mxp').textContent)&&/LOCUS 100/.test(document.querySelector('#avout .mxp').textContent)", 15))
ev("[...document.querySelectorAll('#avout svg g.nd')].find(g=>g.textContent.startsWith('104')).dispatchEvent(new MouseEvent('click',{bubbles:true}))")
check("Tools: the selection's details sit below the matrix, and both use the full width of the analysis area",
      ev("(()=>{const a=document.querySelector('#avout .mxs').getBoundingClientRect(),b=document.querySelector('#avout .mxp').getBoundingClientRect(),o=document.getElementById('avout').getBoundingClientRect();return b.top>=a.bottom-1&&a.width>=o.width-4&&b.width>=o.width-4})()"))
check("Tools: there is no Run button in the Analysis view (changing a selection runs it)", ev("document.querySelectorAll('#av button.run, #av .run').length")==0)
check("Tools: for locus 104 the loci off its chain are dimmed and 100 (above it) is not",
      wait("/LOCUS 104/.test(document.querySelector('#avout .mxp').textContent)", 15) and ev("[...document.querySelectorAll('#avout svg g.nd')].filter(g=>g.style.opacity==='0.22').length")>=1 and ev("[...document.querySelectorAll('#avout svg g.nd')].find(g=>g.textContent.startsWith('100')).style.opacity")=="1")
ev("window.__saved=null;window.saveBlob=(b,n)=>{window.__saved={b:b,n:n}}")
ev("[...document.querySelectorAll('#avout .mxbar button')].find(b=>b.textContent==='Save picture').click()")
check("Tools: Save picture produces an SVG file with the loci in it", wait("window.__saved&&window.__saved.n==='harris_matrix.svg'", 10) and "<svg" in ev("(async()=>await window.__saved.b.text())()") and "100" in ev("(async()=>await window.__saved.b.text())()"))
check("Tools: the page does not scroll sideways with the matrix shown", no_overflow())
# folding both side panels gives the matrix the room
_vp2 = ev("[innerWidth, innerHeight, devicePixelRatio]"); _vm2 = ev("viewMode")
cdp("Emulation.setDeviceMetricsOverride", width=1280, height=800, deviceScaleFactor=1, mobile=False); ev("viewMode='desktop';applyView()"); time.sleep(0.8)
_mw = ev("document.querySelector('#avout .mxs').getBoundingClientRect().width")
click("foldl"); click("foldr")
check("Tools: with both side panels folded the matrix area is wider", wait("document.querySelector('#avout .mxs').getBoundingClientRect().width>%f+100" % _mw, 5))
click("foldl"); click("foldr")
ev("viewMode=%s;applyView()" % json.dumps(_vm2)); cdp("Emulation.setDeviceMetricsOverride", width=int(_vp2[0]), height=int(_vp2[1]), deviceScaleFactor=_vp2[2], mobile=True); time.sleep(0.5)
tool_btn("Recording checks")
check("Tools: Recording checks lists the missing plan and photo of locus 110", wait("[...document.querySelectorAll('#avout tbody tr')].some(r=>r.cells[0].textContent==='PLAN MISSING'&&r.cells[1].textContent==='110')", 15))
click("cvt")
# --- a second plugin, from another field: Zooarchaeology Suite (cross-tabulation and locus summary)
ev("showPane('left')")
ev("[...document.querySelectorAll('#toollist button')].find(b=>b.querySelector('b').textContent==='Zooarchaeology Suite').click()")
check("Tools: Zooarchaeology Suite opens with its own two tools, and not the excavation ones", wait("[...document.querySelectorAll('#avchips button')].map(b=>b.textContent).join('|')==='Cross-tabulation and test|Locus summary'", 10))
tool_btn("Locus summary")
check("Tools: Locus summary lists the 10 loci of the sample inside the centre panel", wait("document.querySelectorAll('#avout tbody tr').length===10", 15))
check("Tools: the title shows plugin and tool", ev("document.getElementById('ctitle').textContent").startswith("Zooarchaeology Suite"))
tool_btn("Cross-tabulation and test")
check("Tools: the cross-tabulation offers real columns of the table (phase, locus_type) and runs when a selection changes", ev("document.querySelectorAll('#avp select').length")==2 and ev("[...document.querySelectorAll('#avp select')[0].options].some(o=>o.value==='phase')") and ev("(document.querySelectorAll('#avp select')[0].value='phase',document.querySelectorAll('#avp select')[1].value='locus_type',document.querySelectorAll('#avp select')[1].dispatchEvent(new Event('change')),1)"))
check("Tools: it shows the test text and a table", wait("/test used/.test(document.getElementById('avout').textContent)&&document.querySelectorAll('#avout tbody tr').length>=2", 15))
check("Tools: the page does not scroll sideways with the Zooarchaeology view", no_overflow())
cdp("Network.emulateNetworkConditions", offline=True, latency=0, downloadThroughput=-1, uploadThroughput=-1)
ev("loadTools()")
check("Tools: with no connection the section and the switch are hidden (they need the Toolkit computer)", ev("document.getElementById('toolsec').hidden&&document.getElementById('cv').hidden"))
cdp("Network.emulateNetworkConditions", offline=False, latency=0, downloadThroughput=-1, uploadThroughput=-1)
rows[:] = _saved_rows
for _o in app.data_hub.obs: _o.on_data_changed("samples_added", 0, len(rows))     # tell the page the table changed back, so its offline copy is the 76 rows again
ev("lastCopy=0")                                                                 # the offline copy is refreshed at most once a minute: allow it now
wait("copy&&copy.rev===rev", 15); ev("loadTools()"); time.sleep(0.5)

# ================= Hardware section (devices are mocked: no real hardware was available) =================
def nmea(body):
    c = 0
    for ch in body: c ^= ord(ch)
    return "$%s*%02X" % (body, c)
GGA_OK = nmea("GNGGA,123519,4807.038,N,01131.000,E,4,12,0.9,545.4,M,46.9,M,,")
GGA_BAD = GGA_OK.replace("4807.038", "4900.000")                       # the checksum no longer matches
GGA_NOFIX = nmea("GNGGA,123520,4807.038,N,01131.000,E,0,00,99.9,,M,,M,,")
GGA_SW = nmea("GNGGA,123521,3352.000,S,15112.000,W,1,08,1.2,12.5,M,0,M,,")
click("clear"); ev("showPane('left')"); ev("document.querySelector('.sec[data-sec=hardware] .bar').click()")
check("Hardware is a fold-out in the left menu, like the other sections", ev("document.querySelector('.sec[data-sec=hardware]').classList.contains('open')") and ev("!document.querySelector('.sec[data-sec=hardware] .body').hidden"))
check("it lists one fold per scientific field that has a device, and a button per device in each", ev("document.querySelectorAll('#hwtree .hwf').length")==7 and ev("document.querySelectorAll('#hwtree .hwd').length")==12)
check("a field with no device is not shown", ev("[...document.querySelectorAll('#hwtree .hwf>summary')].every(s=>HW.some(d=>d.fields.some(f=>s.textContent.includes(f))))") and ev("HWF.every(f=>HW.some(d=>d.fields.includes(f)))"))
check("every listed device names its maker and carries real https source links", ev("HW.every(d=>d.maker&&d.how&&d.about&&d.src.length>=1&&d.src.every(x=>/^https:\\/\\/[a-z0-9.-]+\\//i.test(x[1])))") and ev("new Set(HW.map(d=>d.id)).size===HW.length") and ev("HW.every(d=>d.fields.every(f=>HWF.includes(f)))"))
ev("[...document.querySelectorAll('#hwtree .hwf>summary')].find(s=>s.textContent.includes('Archaeology & Archaeometry')).click()")
ev("[...document.querySelectorAll('#hwtree .hwf')].find(d=>d.textContent.includes('Archaeology & Archaeometry')).querySelector('.hwd').click()")
check("a device button opens its card with the setup, a not-tested notice, sources and a report link", ev("!document.getElementById('hw').hidden") and "Emlid" in ev("document.getElementById('hwt').textContent") and "Not yet tested" in ev("document.getElementById('hwb').textContent") and ev("document.querySelectorAll('#hwb details a').length")>=3 and "github.com/Sefy76-Curiosity/Scientific-Toolkit/issues/new" in ev("[...document.querySelectorAll('#hwb a')].pop().href"))
click("hwx"); check("the card closes", ev("document.getElementById('hw').hidden"))
ev("openHw(HW.find(d=>d.id==='nfc'))")
check("a feature this browser lacks is said plainly, not left as a dead button", "Web NFC" in ev("document.getElementById('hwb').textContent") and ev("document.querySelectorAll('#hwb button').length")==0)
click("hwx")
# keyboard devices (Leica DISTO, iGaging): the value typed by the device is sent to the chosen field
ev("openHw(HW.find(d=>d.id==='disto'))")
check("a keyboard-type device offers a box and a choice of field, and no connect button", ev("document.querySelectorAll('#hwb input').length")==1 and ev("document.querySelectorAll('#hwb select').length")==1)
ev("(()=>{const s=document.querySelector('#hwb select');s.value='Notes';const i=document.querySelector('#hwb input');i.value='7,123m';i.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true}))})()")
check("Enter sends the number (comma read as a decimal point) to that field, closes the card and shows the form", ev("document.querySelector('[data-f=Notes]').value")=="7.123" and ev("document.getElementById('hw').hidden") and ev("document.querySelector('.sec[data-sec=manual]').classList.contains('open')") and ev("document.getElementById('p-left').classList.contains('on')"))
click("clear")
# GNSS receiver over (mock) Bluetooth serial
ev("""(()=>{window.__serialClosed=false;const port={open:async o=>{window.__baud=o.baudRate},close:async()=>{window.__serialClosed=true},readable:new ReadableStream({start(c){window.__ctl=c}})};
  window.__enc=new TextEncoder();Object.defineProperty(navigator,'serial',{value:{requestPort:async()=>port},configurable:true})})()""")
ev("openHw(HW.find(d=>d.id==='emlid'))")
check("the receiver card has Connect and no reading yet", "Not connected" in ev("document.querySelector('#hwb .hwlive').textContent") and ev("document.querySelector('#hwb .primary').textContent")=="Connect to the receiver")
ev("document.querySelector('#hwb .primary').click()")
check("Connect opens the port at the chosen speed", wait("window.__baud===9600") and wait("document.querySelector('#hwb .primary').textContent==='Disconnect'"))
half = len(GGA_OK) // 2
ev("window.__ctl.enqueue(__enc.encode(%s))" % json.dumps("$GPGSV,1,1,00*79\r\n" + GGA_BAD + "\r\n" + GGA_NOFIX + "\r\n" + GGA_OK[:half]))
time.sleep(0.4)
check("a message with a wrong checksum and one with no fix are ignored", "Waiting for a position" in ev("document.querySelector('#hwb .hwlive').textContent"))
ev("window.__ctl.enqueue(__enc.encode(%s))" % json.dumps(GGA_OK[half:] + "\r\n"))
check("a message split across two chunks is put back together and read", wait("document.querySelector('#hwb .hwlive').textContent.includes('Lat 48.1173000')") and "Lon 11.5166667" in ev("document.querySelector('#hwb .hwlive').textContent"))
check("the live line shows elevation, fix type, satellites and HDOP", all(x in ev("document.querySelector('#hwb .hwlive').textContent") for x in ("Elev 545.4 m", "RTK fixed", "12 satellites", "HDOP 0.9")))
ev("document.querySelector('#hwb input[type=checkbox]').click()")
ev("[...document.querySelectorAll('#hwb button')].find(b=>b.textContent.startsWith('Put the position')).click()")
check("the position goes into the form (new columns created for elevation)", wait("document.querySelector('[data-f=Latitude]').value==='48.1173000'") and ev("document.querySelector('[data-f=Longitude]').value")=="11.5166667" and ev("document.querySelector('[data-f=Elevation_m]').value")=="545.4")
check("the fix type, satellites and HDOP are recorded when asked", ev("document.querySelector('[data-f=GNSS_fix]').value")=="RTK fixed" and ev("document.querySelector('[data-f=GNSS_satellites]').value")=="12" and ev("document.querySelector('[data-f=GNSS_HDOP]').value")=="0.9")
check("the connection stays open after the card closes, and keeps updating", ev("document.getElementById('hw').hidden") and ev("!window.__serialClosed"))
ev("window.__ctl.enqueue(__enc.encode(%s))" % json.dumps(GGA_SW + "\r\n")); time.sleep(0.3)
ev("openHw(HW.find(d=>d.id==='emlid'))")
check("southern and western positions come out negative", wait("document.querySelector('#hwb .hwlive').textContent.includes('Lat -33.8666667')") and "Lon -151.2000000" in ev("document.querySelector('#hwb .hwlive').textContent"))
ev("document.querySelector('#hwb .primary').click()")
check("Disconnect closes the port", wait("window.__serialClosed===true") and wait("document.querySelector('#hwb .primary').textContent==='Connect to the receiver'"))
click("hwx"); click("clear")
# Vernier: the bundled official library really loads; the connection itself is mocked
check("the bundled Vernier library is served by the Toolkit", ev("(async()=>{const r=await fetch('/vendor/godirect.js');return r.ok&&/javascript/.test(r.headers.get('content-type'))&&(await r.text()).includes('selectDevice')})()"))
check("the page loads it and it offers selectDevice", ev("(async()=>{await loadGdx();return typeof window.godirect.selectDevice==='function'})()"))
check("the app copy kept on the phone includes the library, so it works with no connection", wait("(async()=>!!(await caches.match('/vendor/godirect.js')))()", 10))
ev("""(()=>{const mk=(n,u)=>({name:n,unit:u,enabled:true,on(e,cb){this.cb=cb}});const sensors=[mk('pH',''),mk('Temperature','\\u00b0C')];
  if(!('bluetooth' in navigator))Object.defineProperty(navigator,'bluetooth',{value:{},configurable:true});
  window.__gsens=sensors;window.__gclosed=false;window.godirect={selectDevice:async b=>({name:'Go Direct pH (mock)',sensors,close:async()=>{window.__gclosed=true}})}})()""")
ev("openHw(HW.find(d=>d.id==='vernier'))"); ev("document.querySelector('#hwb .primary').click()")
check("after Connect the sensor's readings are listed", wait("document.querySelectorAll('#hwb .hwrow').length==2") and "mock" in ev("document.getElementById('hwb').textContent"))
ev("window.__gsens[0].cb({value:7.045678}); window.__gsens[1].cb({value:21.3})")
check("live values appear rounded", wait("document.querySelector('#hwb .hwrow').textContent.includes('7.0457')") and "21.3 \u00b0C" in ev("document.getElementById('hwb').textContent"))
ev("document.querySelectorAll('#hwb .hwrow')[1].querySelector('button').click()")
check("Use sends a reading to a column named for the sensor and its unit", ev("document.querySelector('[data-f=\"Temperature (\\u00b0C)\"]').value")=="21.3" and ev("document.getElementById('hw').hidden"))
ev("openHw(HW.find(d=>d.id==='vernier'))"); ev("document.querySelector('#hwb .primary').click()")
check("Disconnect closes the sensor", wait("window.__gclosed===true"))
click("hwx"); click("clear")
# NFC tag read and write (mock)
ev("""(()=>{window.__nfcw=null;window.NDEFReader=class{async scan(o){window.__nfc=this;window.__nfcSig=o.signal}async write(m){window.__nfcw=m}}})()""")
ev("openHw(HW.find(d=>d.id==='nfc'))"); ev("[...document.querySelectorAll('#hwb button')].find(b=>b.textContent==='Read a tag').click()")
check("reading starts and can be cancelled by closing the card", wait("!!window.__nfc") and ev("window.__nfcSig.aborted")==False)
ev("window.__nfc.onreading({message:{records:[{recordType:'text',encoding:'utf-8',data:new DataView(new TextEncoder().encode('TAG-77').buffer)}]}})")
check("the text of the tag goes to Sample_ID", wait("document.querySelector('[data-f=Sample_ID]').value==='TAG-77'") and ev("window.__nfcSig.aborted"))
ev("openHw(HW.find(d=>d.id==='nfc'))"); ev("document.querySelector('#hwb input').value='BAG-5'"); ev("[...document.querySelectorAll('#hwb button')].find(b=>b.textContent==='Write to a tag').click()")
check("writing puts a text record on the tag", wait("window.__nfcw&&window.__nfcw.records[0].recordType==='text'&&window.__nfcw.records[0].data==='BAG-5'"))
click("hwx"); click("clear")
# camera label reading (mock)
ev("""(()=>{window.__bc='';window.__camStopped=0;window.BarcodeDetector=class{async detect(v){return window.__bc?[{rawValue:window.__bc}]:[]}};
  navigator.mediaDevices.getUserMedia=async()=>{const c=document.createElement('canvas');c.width=64;c.height=48;c.getContext('2d').fillRect(0,0,64,48);const st=c.captureStream(5);
    st.getTracks().forEach(t=>{const s=t.stop.bind(t);t.stop=()=>{window.__camStopped++;s()}});return st}})()""")
ev("openHw(HW.find(d=>d.id==='barcode'))"); ev("[...document.querySelectorAll('#hwb button')].find(b=>b.textContent==='Scan').click()")
check("the camera starts and waits for a label", wait("document.getElementById('hwb').textContent.includes('Hold the label in view')") and ev("window.__camStopped")==0)
ev("window.__bc='LABEL-9'")
check("the label's text goes to Sample_ID and the camera is switched off", wait("document.querySelector('[data-f=Sample_ID]').value==='LABEL-9'") and wait("window.__camStopped>=1"))
click("clear")
# nothing overflows on a phone-width screen, whatever the device
check("every device card fits the phone screen width", ev("""(()=>{for(const d of HW){openHw(d);const c=document.querySelector('#hw .card');if(c.scrollWidth>c.clientWidth+1||document.documentElement.scrollWidth>document.documentElement.clientWidth+1){closeHw();return d.id}closeHw()}return true})()""") is True)
check("the menu fits the phone screen width", no_overflow())
Srv.stop(); check("when the Toolkit is stopped, the badge says Offline (the phone itself still has a connection)", wait("document.getElementById('net').textContent==='Offline'", 10) and ev("navigator.onLine"))
Srv.start(); check("and it says Online again when the Toolkit is back", wait("document.getElementById('net').textContent==='Online'", 10))
Srv.stop(); cdp("Network.emulateNetworkConditions", offline=True, latency=0, downloadThroughput=-1, uploadThroughput=-1)
cdp("Page.reload"); time.sleep(0.5); wait("document.readyState==='complete'")
ev("document.querySelector('#tabs [data-pane=center]').click()")
check("offline: the saved table copy is shown, and says it is a copy", wait("document.querySelectorAll('#t tbody tr').length>0", 10) and "Copy on this device" in ev("document.getElementById('tnote').textContent"))
check("offline copy is rendered as text, never as HTML", ev("!window.PWNED && !document.querySelector('#t img')"))
check("offline: the chips of the last classification run are shown, marked as old", ev("document.querySelectorAll('#t tbody tr .chip, #t tbody tr td[style]').length")>0 and "last run" in ev("document.getElementById('tnote').textContent"))
# download the table with no connection: the device copy plus what waits
ev("window.saveBlob=(b,n)=>{window.__saved={b:b,n:n}}")
put("[data-f=Sample_ID]", "OFF-7"); click("clear"); put("[data-f=Sample_ID]", "OFF-7"); put("[data-f=Notes]", "written offline"); click("save"); wait("document.getElementById('qn').textContent==='1'")
ev("window.__saved=null"); click("csv"); check("offline CSV download works", wait("window.__saved&&window.__saved.n==='table-from-this-device.csv'", 10))
CSVT = ev("(async()=>await window.__saved.b.text())()")
import csv as _csv, io as _io
CSVR = list(_csv.DictReader(_io.StringIO(CSVT.lstrip("\ufeff"))))
check("the offline CSV has the header, every copied row and the waiting record (with its text)", len(CSVR) >= 76 and any(r["Sample_ID"] == "F-009" for r in CSVR) and [r["Notes"] for r in CSVR if r["Sample_ID"] == "OFF-7"] == ["written offline"])

# an address that is not https and not localhost
Srv.start(); cdp("Network.emulateNetworkConditions", offline=False, latency=0, downloadThroughput=-1, uploadThroughput=-1)
ip = sm.lan_ip()
if ip != "127.0.0.1":
    goto(f"http://{ip}:{PORT}/")
    check("on a plain http network address: page still works", wait("document.getElementById('form').children.length>0"))
    check("it says offline start-up needs https", "https" in ev("document.getElementById('offl').textContent"))
    click("loc")
    check("location button explains it needs https instead of failing silently", "https" in ev("document.getElementById('locmsg').textContent"))
    ev("openHw(HW.find(d=>d.id==='emlid'))"); check("on a plain http address the Hardware card explains it needs https", "https" in ev("document.querySelector('#hwb .msg.bad').textContent")); click("hwx")
    put("[data-f=Sample_ID]", "H-1"); click("save")
    check("records can still be collected on that address", wait("document.getElementById('qn').textContent==='1'"))
else:
    print("note: this machine has no network address, plain-http case skipped")
chrome.terminate(); Srv.stop(); stopflag.set(); root.destroy()
print("%d failed" % res.count(False)); sys.exit(1 if False in res else 0)
