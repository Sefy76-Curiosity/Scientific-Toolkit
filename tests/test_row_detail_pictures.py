"""Row detail dialog shows the pictures of a row (real Tk, run under xvfb)."""
import os, sys, tempfile, types
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
import ttkbootstrap as ttk
from PIL import Image
from ui import row_detail_dialog as rd

fails = []
def check(c, m):
    print(("ok   " if c else "FAIL ") + m)
    if not c: fails.append(m)

tmp = tempfile.mkdtemp()
a = os.path.join(tmp, "51_plan.jpg"); b = os.path.join(tmp, "51_photo.jpg")
Image.new("RGB", (709, 709), "tan").save(a); Image.new("RGB", (1000, 750), "gray").save(b)
samples = [
    {"Sample_ID": "51-1501", "locus": "51", "plan_image": a, "photo_image": b, "Notes": "topsoil"},
    {"Sample_ID": "468-3294", "locus": "468", "plan_image": os.path.join(tmp, "missing.jpg"), "photo_image": ""},
    {"Sample_ID": "no-pictures", "locus": "7"},
]
check(rd.image_fields(samples[0]) == [("plan_image", a), ("photo_image", b)], "picture columns found by file extension")
check(rd.image_fields(samples[2]) == [], "row without pictures: none")
check(rd.resolve_image(a) is not None and rd.resolve_image("nope/x.jpg") is None, "resolve_image: found / not found")
os.chdir(tmp)
check(rd.resolve_image("51_plan.jpg") is not None, "relative path resolved from the program folder")

root = ttk.Window(themename="darkly"); root.geometry("1000x700"); root.update()
app = types.SimpleNamespace(right=None, root=root)
d = rd.RowDetailDialog(root, app, samples, 0)
d.win.update(); d.win.update_idletasks()
imgs = [w for w in d.pics.winfo_children() for w in w.winfo_children() if w.winfo_class() == "Label" and str(w.cget("image"))]
check(len(imgs) == 2 and d.pics.winfo_ismapped(), f"two pictures shown above the text ({len(imgs)})")
check(max(i.winfo_reqwidth() for i in imgs) <= 480, "thumbnails fit the window")
d.goto(1); d.win.update()
labels = [w.cget("text") for c in d.pics.winfo_children() for w in c.winfo_children() if w.winfo_class() == "TLabel"]
check(any("not found" in t for t in labels), "missing picture file is reported, not a crash")
d.goto(2); d.win.update()
check(not d.pics.winfo_ismapped(), "no picture area for a row without pictures")
d.goto(0); d.win.update()
check(d.pics.winfo_ismapped(), "pictures come back when paging to a row with pictures")
text = d.text.get("1.0", "end")
check("plan_image" in text and "topsoil" in text, "fields and notes still listed")
opened = []
rd.open_with_system_viewer = lambda p: opened.append(str(p)) or True
imgs = [w for c in d.pics.winfo_children() for w in c.winfo_children() if w.winfo_class() == "Label" and str(w.cget("image"))]
imgs[0].event_generate("<Button-1>"); d.win.update()
check(opened and opened[0].endswith("51_plan.jpg"), "click opens the full-size picture")
from PIL import ImageGrab
d.win.geometry("+0+0"); d.win.update(); ImageGrab.grab(bbox=(0, 0, 900, 720)).save("/tmp/lc/rowview.png")
root.destroy()
print("ALL OK" if not fails else "FAILED %d" % len(fails)); sys.exit(1 if fails else 0)

# names only in the detail window
from ui.row_detail_dialog import short_name as _sn
assert _sn("/home/u/.local/share/x/imports/a-1234/images/50_plan.jpg") == "50_plan.jpg"
assert _sn("C:\\Users\\u\\images\\50_photo.JPG") == "50_photo.JPG"
assert _sn("/not/a/picture/path.txt") == "/not/a/picture/path.txt"
print("short names ALL OK")
