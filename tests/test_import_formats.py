"""Import of every supported file format through LeftPanel.import_csv (stubbed tkinter, no real Tk). arg1 = repo root."""
import sys, os, ast, types, tempfile, time, collections
from unittest.mock import MagicMock

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(ROOT)
sys.path.insert(0, ROOT)

# ---- tkinter stubs
tkmod = MagicMock(name='tkinter')
class TclError(Exception): pass
tkmod.TclError = TclError
tkmod.LEFT, tkmod.RIGHT, tkmod.NORMAL, tkmod.DISABLED = 'left', 'right', 'normal', 'disabled'
for n in ('tkinter', 'tkinter.filedialog', 'tkinter.messagebox', 'ttkbootstrap'):
    sys.modules[n] = tkmod if n == 'tkinter' else MagicMock(name=n)
tkmod.filedialog = sys.modules['tkinter.filedialog']
tkmod.messagebox = sys.modules['tkinter.messagebox']
sys.modules['tkinter'].ttk = sys.modules['ttkbootstrap']

from ui import left_panel as lpm
from data_hub import DataHub
import import_merge

class FakeRoot:
    def __init__(self): self.q = collections.deque()
    def after(self, ms, fn=None, *a):
        self.q.append(fn); return 'id'
    def wait_variable(self, var):
        if self.q: self.q.popleft()()
        else: time.sleep(0.002)
    def update_idletasks(self): pass

class FakeCenter:
    def __init__(self): self.status = []; self.errors = []; self.warnings = []
    def set_status(self, m, t="info"): self.status.append((m, t))
    def show_progress(self, *a, **k): pass
    def show_error(self, op, m): self.errors.append(m)
    def show_warning(self, op, m): self.warnings.append(m)
    def show_operation_complete(self, *a, **k): pass

def make_panel():
    lp = lpm.LeftPanel.__new__(lpm.LeftPanel)
    app = types.SimpleNamespace(root=FakeRoot(), center=FakeCenter(), data_hub=DataHub())
    lp.app = app
    lp.frame = MagicMock()
    lp.column_mappings = lp._load_column_mappings()
    lp._import_profile = None
    return lp

tmp = tempfile.mkdtemp()
def write(name, text, enc='utf-8'):
    p = os.path.join(tmp, name)
    with open(p, 'wb') as f: f.write(text.encode(enc))
    return p

def snapshot(hub): return [dict(r) for r in hub.samples]


class Dlg:
    """Fake import dialogs: a fresh import into an empty table never needs them."""
    def ask_memory_warning(self, parent, verdict, name): return 'continue'
lpm._imd = Dlg()

fails = []
def check(c, msg):
    print(("ok   " if c else "FAIL ") + msg)
    if not c: fails.append(msg)

def import_file(path):
    lp = make_panel()
    lp.import_csv(path, silent=True)
    return lp, lp.app.data_hub.samples, lp.app.center

import pandas as pd
df = pd.DataFrame({"Sample_ID": ["A1", "A2", "A3"], "SiO2": [49.1, 50.2, 51.3], "Zr": [100, 110, 120]})
for ext, kw in ((".xlsx", {}), (".ods", {"engine": "odf"})):
    p = os.path.join(tmp, "book" + ext); df.to_excel(p, index=False, **kw)
    lp, rows, center = import_file(p)
    check(len(rows) == 3 and rows[0].get("Sample_ID") == "A1", f"{ext}: 3 rows imported, errors={center.errors}")
    print("     row keys:", sorted(rows[1].keys())[:8]); check(any(abs(float(v) - 50.2) < 1e-9 for v in rows[1].values() if isinstance(v, (int, float)) or str(v).replace(".", "", 1).isdigit()), f"{ext}: numbers kept")

# ---- every other format through the real importer (classic parsers keep CSV / Excel / Amptek)
import json, gzip, zipfile, sqlite3, shutil
def src(name, data):
    p = os.path.join(tmp, name); open(p, "wb" if isinstance(data, bytes) else "w").write(data); return p
cases = {
    "j.json": json.dumps([{"Sample_ID": "J1", "Zr": 10}, {"Sample_ID": "J2", "Zr": 20}]),
    "t.dat": "Sample_ID;Zr\nD1;1,5\nD2;2,5\n",
    "g.csv.gz": gzip.compress(b"Sample_ID,Zr\nG1,1\nG2,2\n"),
    "plain.txt": "Sample_ID  Zr  Nb\nP1  10  20\nP2  30  40\n",
}
for name, data in cases.items():
    lp, rows, center = import_file(src(name, data))
    check(len(rows) == 2 and not center.errors, f"{name}: 2 rows through the importer, errors={center.errors}")
check(lpm.LeftPanel._use_registry(make_panel(), os.path.join(tmp, "plain.txt")), "plain .txt goes to the registry")
amp = src("amp.txt", "<<DATA>>\n1\n2\n<<END>>\n")
check(not lpm.LeftPanel._use_registry(make_panel(), amp), "Amptek .txt stays with the Amptek parser")
check(not lpm.LeftPanel._use_registry(make_panel(), os.path.join(tmp, "book.xlsx")), "real .xlsx stays with the Excel parser")
check(not lpm.LeftPanel._use_registry(make_panel(), src("ok.csv", "a,b\n1,2\n")), "real .csv stays with the chunked CSV reader")
# a zip renamed to .csv, and an xlsx renamed to .dat
shutil.copy(os.path.join(tmp, "book.xlsx"), os.path.join(tmp, "hidden.dat"))
lp, rows, center = import_file(os.path.join(tmp, "hidden.dat"))
check(len(rows) == 3, f"xlsx saved as .dat is recognised by content ({len(rows)} rows)")
zp = os.path.join(tmp, "named.csv")
with zipfile.ZipFile(zp, "w") as z: z.writestr("in.csv", "Sample_ID,Zr\nZ1,1\n")
lp, rows, center = import_file(zp)
check(len(rows) == 1, f"zip saved as .csv is opened ({len(rows)} rows, errors={center.errors})")
# refused formats give a readable message, not a traceback
import pickle
shown = []
lpm.messagebox.showerror = lambda t, m: shown.append(m)
lp, rows, center = import_file(src("bad.pkl", pickle.dumps({"a": 1})))
check(not rows and shown and "run code" in shown[-1], "pickle: refused with the reason")
lp, rows, center = import_file(src("nothing.xyz", "hello"))
check(not rows and shown, "unknown type: message shown")
ft = lpm.LeftPanel._dialog_filetypes()
check(ft[0][0] == "All readable files" and "*.json" in ft[0][1] and "*.csv" in ft[0][1], "file dialog lists the new formats first")

# ---- locus-card PDF through the importer (needs pdfplumber + reportlab; > 5 MB path uses the worker thread)
try:
    import pdfplumber, pypdf
    from reportlab.pdfgen import canvas as _cv
    p = os.path.join(tmp, "cards.pdf"); c = _cv.Canvas(p, pagesize=(595, 842))
    def T(x, top, text, size=10): c.setFont("Helvetica", size); c.drawString(x, 842 - top - size * 0.8, text)
    T(24, 29, "Locus", 14); T(69, 29, "51", 14)
    for i, (a, b) in enumerate((("Final Locus", "–"), ("Square", "8D"), ("Area", "A"))): T(24, 71 + 14 * i, a); T(94, 71 + 14 * i, b)
    T(24, 179, "Plan"); T(24, 388, "Attributes"); T(24, 411, "Description"); T(94, 411, "Topsoil.")
    for x, t in ((24, "Basket#"), (65, "Date"), (118, "Type"), (430, "Description")): T(x, 440, t)
    for k, (bk, ty) in enumerate((("1501", "Pottery"), ("1502", "Bone"))):
        T(24, 462 + 20 * k, bk); T(65, 462 + 20 * k, "17/02/25"); T(118, 462 + 20 * k, ty); T(432, 462 + 20 * k, "note " + bk)
    c.showPage(); c.save()
    lp, rows, center = import_file(p)
    check(len(rows) == 2 and not center.errors, f"locus-card PDF: 2 baskets imported, errors={center.errors}")
    check(any("Locus cards" in m for m, _ in center.status), "locus-card PDF: status line says what was read")
    # force the worker-thread path (threshold lowered) so the progress code runs
    import builtins
    real = os.path.getsize
    os.path.getsize = lambda q: 10 * 1024 * 1024 if str(q).endswith("cards.pdf") else real(q)
    try:
        lp, rows, center = import_file(p)
    finally:
        os.path.getsize = real
    check(len(rows) == 2 and any("Reading cards.pdf" in m or "Opening cards.pdf" in m for m, _ in center.status), "large-PDF path: thread + progress status")
except ImportError as e:
    print("SKIP locus-card PDF import test:", e)

print("ALL OK" if not fails else "FAILED %d" % len(fails)); sys.exit(1 if fails else 0)
