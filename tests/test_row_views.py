"""Row details <-> Classifications switching, and picture paths in the table (real Tk, run under xvfb)."""
import os, sys, types
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
import ttkbootstrap as ttk
from ui import row_detail_dialog as rd, row_views as rv
from ui.all_schemes_detail_dialog import AllSchemesDetailDialog

fails = []
def check(c, m):
    print(("ok   " if c else "FAIL ") + m)
    if not c: fails.append(m)

check(rd.result_lines([("A", "WALL", 1.0), ("B", "INSUFFICIENT DATA", 0), ("C", "UNCLASSIFIED", 0), ("D", "NO DATA", 0)])[0] == [("A", "WALL", "100%")],
      "INSUFFICIENT DATA / NO DATA / UNCLASSIFIED are not matches")
check(rd.short_name("/a b/c/51_plan.jpg") == "51_plan.jpg" and rd.short_name("x/y.txt") == "x/y.txt", "short_name only touches picture paths")

root = ttk.Window(themename="darkly"); root.geometry("900x600"); root.update()
samples = [{"Sample_ID": f"S{i}", "locus": str(i)} for i in range(4)]
res = [[("🧱 Stratigraphic Position (Harris matrix)", "LATEST", 1.0), ("Other (x)", "INSUFFICIENT DATA", 0.0)] for _ in samples]
right = types.SimpleNamespace(all_mode=True, all_results=res, all_schemes_list=["a", "b"], classification_results=[])
app = types.SimpleNamespace(right=right, root=root)

lab, lines = rv.summary_items(app, 0)
check(lines == ["Stratigraphic Position:  LATEST  (100%)"] and lab.startswith("🏷️ 1 result"), f"pull-up lists one result per row: {lab!r} {lines!r}")
d = rd.RowDetailDialog(root, app, samples, 2); d.win.update()
check(str(d.strip.cls_btn.cget("state")) == "normal", "Classifications button enabled after Run All Schemes")
d.strip.cls_btn.invoke(); root.update()
tops = [w for w in root.winfo_children() if w.winfo_class() == "Toplevel"]
check(len(tops) == 1 and tops[0].title() == "All Schemes: S2", "switch opens the classification view of the same row, old window gone")
a = [w for w in tops]
import gc
dlg = [o for o in gc.get_objects() if isinstance(o, AllSchemesDetailDialog)][-1]
dlg._next_sample(); root.update()
dlg.strip.pack_slaves()[0].invoke(); root.update()
tops = [w for w in root.winfo_children() if w.winfo_class() == "Toplevel"]
check(len(tops) == 1 and tops[0].title() == "Row detail: S3", "and back: the row view opens on the row last looked at")
for t in tops: t.destroy()

dlg2 = AllSchemesDetailDialog(root, app, samples, res, 1, ["a", "b"]); root.update()
first = dlg2.strip.pack_slaves()[0]
check("Classifications" in first.cget("text"), "opened from the right panel: Classifications is the first tab")
dlg2.window.destroy()
d3 = rd.RowDetailDialog(root, app, samples, 1); d3.win.update()
first = d3.strip.pack_slaves()[0]
check("Row details" in first.cget("text"), "opened from the table: Row details is the first tab")
check(not hasattr(d3, "all_btn"), "no second Classifications button at the bottom")
d3.win.destroy()
right.all_mode = False; right.all_results = None
d = rd.RowDetailDialog(root, app, samples, 0); d.win.update()
check(str(d.strip.cls_btn.cget("state")) == "disabled", "no Run All result: Classifications button disabled, no crash")
d.win.destroy(); root.destroy()
print("ALL OK" if not fails else "FAILED"); sys.exit(1 if fails else 0)
