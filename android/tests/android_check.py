"""What only Android can show, by pressing the real buttons of the debug app: python android_check.py <serial> [folder for screenshots]
Needs an emulator or a phone set to English with the debug app installed. The app's data is cleared first."""
import re
import subprocess
import sys
import time
from pathlib import Path

sys.argv, args = sys.argv[:1], sys.argv[1:]
import page_check as P  # noqa: E402

serial, shots = args[0], Path(args[1]) if len(args) > 1 else None
adb = lambda *a: P.adb(*a, serial=serial)
ACT = P.APP + "/io.github.sefy76.scientifictoolkit.MainActivity"


def shot(name):
    if shots:
        (shots / (name + ".png")).write_bytes(subprocess.run(["adb", "-s", serial, "exec-out", "screencap", "-p"], capture_output=True).stdout)


def screen():
    adb("shell", "uiautomator", "dump", "/sdcard/ui.xml")
    return adb("shell", "cat", "/sdcard/ui.xml")


def press(pattern, seconds=20):
    """Tap the first thing on the screen whose text, description or id matches."""
    end = time.time() + seconds
    while time.time() < end:
        for node in re.findall(r"<node [^>]*>", screen()):
            if any(re.search(pattern, v) for v in re.findall(r'(?:text|content-desc|resource-id)="([^"]+)"', node)):
                a, b, c, d = map(int, re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', node).groups())
                adb("shell", "input", "tap", str((a + c) // 2), str((b + d) // 2))
                return True
        time.sleep(0.5)
    return False


def start():
    adb("shell", "am", "start", "-W", "-n", ACT)
    for _ in range(60):
        if "webview_devtools_remote_" + (adb("shell", "pidof", P.APP) or "none") in adb("shell", "cat", "/proc/net/unix"):
            break
        time.sleep(0.5)
    p = P.open_phone(serial)
    p.until("document.readyState==='complete' && typeof load==='function' && !!window.TK_PHONE", 60)
    return p


adb("shell", "pm", "clear", P.APP)
p = start()
shot("1-table")
p.js("showPane('left')")
shot("2-add-data")

press("Use my location")
P.check("Android asks for the location permission", press("While using the app", 15))
for _ in range(20):
    if serial.startswith("emulator"):
        adb("emu", "geo", "fix", "35.2354", "31.778")
    if p.js("!!document.querySelector('#form [data-f=\"Latitude\"]').value"):
        break
    time.sleep(1)
P.check("the position is in the form", p.js("!!document.querySelector('#form [data-f=\"Latitude\"]').value"), p.js("$('locmsg').textContent"))

p.js("document.querySelector('#form [data-f=\"Sample_ID\"]').value='CAM-1';$('cam').parentElement.scrollIntoView()")
press("Take photo")
time.sleep(4)
press("NEXT|Allow|While using", 3)             # the camera app's own first-time questions
press("[Ss]hutter", 25)
time.sleep(3)
P.check("the camera takes a picture", press("[Dd]one|id/done", 20))
P.check("the picture is with the record", p.until("document.querySelectorAll('#thumbs img').length===1", 20))
p.js("$('save').scrollIntoView()")
press("Save record")
P.check("the record is in the table", p.until("cur.all===1 && !!cur.rows[0].Photo", 20))
p.js("showPane('center');detail(cur.rows[0],cur.indices[0])")
p.until("[...document.querySelectorAll('#dphotos img')].some(i=>i.naturalWidth>100)", 20)
shot("3-record")
adb("shell", "input", "keyevent", "BACK")
P.check("Back closes the record, not the app", p.until("$('detail').hidden", 5) and P.APP in adb("shell", "dumpsys", "activity", "activities").split("ResumedActivity")[1][:200])

p.js("showPane('left');if(!document.querySelector('.sec[data-sec=import]').classList.contains('open'))openSec('import');$('csv').scrollIntoView()")
press("Download the table as CSV")
P.check("Android asks where to save the CSV", press("^SAVE$|^Save$", 20))
time.sleep(3)
got = adb("shell", "cat", "/sdcard/Download/samples.csv")
P.check("the saved file holds the table", "CAM-1" in got, got[:200])
adb("shell", "rm", "-f", "/sdcard/Download/samples.csv")

time.sleep(1.5)
adb("shell", "am", "force-stop", P.APP)
p = start()
P.check("after a force-stop the record is still there", p.until("cur.all===1 && cur.rows[0].Sample_ID==='CAM-1'", 20))
p.js("showPane('left');document.querySelector('.sec[data-sec=phone] .bar').click()")
time.sleep(0.5)
shot("4-this-phone")
adb("shell", "input", "keyevent", "BACK")
time.sleep(1)
pid = adb("shell", "pidof", P.APP)
adb("shell", "am", "start", "-n", ACT)
P.check("Back leaves the app running in the background", pid and pid == adb("shell", "pidof", P.APP))
print(f"{len(P.fails)} failed", *P.fails, sep="\n  ")
sys.exit(1 if P.fails else 0)
