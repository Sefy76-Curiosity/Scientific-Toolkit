"""Classification detail window: Next stays fully visible in a narrow window, and Previous/Next show the
neighbouring specimen's own result and explanation (real Tk, run under xvfb)."""
import os, sys, types
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
import ttkbootstrap as ttk
from ui.all_schemes_detail_dialog import AllSchemesDetailDialog

fails = []
def check(c, m):
    print(("ok   " if c else "FAIL ") + m)
    if not c: fails.append(m)

SCHEME = "Basket Material (recorded)"
kinds = ["Bone", "Metal", "Glass", "Pottery"]
samples = [{"Sample_ID": f"IMP_{i:04d}", "basket_type": kinds[i % 4]} for i in range(8)]
res = [[(SCHEME, kinds[i % 4].upper(), 1.0)] for i in range(8)]

class Engine:
    def find_scheme_id(self, name): return 1
    def explain_sample(self, sample, sid):
        v = sample["basket_type"]
        return {"scheme_name": SCHEME, "result": v.upper(), "confidence": 1.0,
                "classes": [{"name": v.upper(), "is_result": True, "logic": "AND", "description": "",
                             "confidence": 1.0, "rules": [{"field": "basket_type", "expected": f"is one of '{v.lower()}'",
                                              "actual": v, "passed": True, "note": ""}]}]}
root = ttk.Window(themename="darkly"); root.geometry("900x600"); root.update()
app = types.SimpleNamespace(root=root, classification_engine=Engine())
d = AllSchemesDetailDialog(root, app, samples, res, 0, [SCHEME]); root.update()
d.window.geometry("640x500"); d.window.update()

def text_of(dlg):
    for w in dlg.content_frame.winfo_children():
        def walk(x):
            if x.winfo_class() == "Text": return x.get("1.0", "end")
            for c in x.winfo_children():
                r = walk(c)
                if r: return r
        r = walk(w)
        if r: return r
    return ""

def next_visible(dlg):
    dlg.window.update()
    hdr = dlg.next_btn.master
    return dlg.next_btn.winfo_ismapped() and dlg.next_btn.winfo_x() + dlg.next_btn.winfo_width() <= hdr.winfo_width() + 1 \
        and dlg.notes.button.winfo_x() + dlg.notes.button.winfo_width() <= dlg.next_btn.winfo_x() + 1

check(next_visible(d), "overview, narrow window: Next fully visible, Notes left of it")
d.current_scheme, d.current_classification = SCHEME, "BONE"; d._show_detail(); d.window.update()
check(next_visible(d), "detail view, narrow window: Next fully visible")
check("Result: BONE" in text_of(d) and "IMP_0000" in text_of(d), "sample 1 shows BONE")
d._next_sample(); d.window.update()
t = text_of(d)
check("Result: METAL" in t and "IMP_0001" in t and "this specimen: Metal" in t, "Next: sample 2 shows METAL, its own values")
check("BONE" not in t.split("Why this specimen")[0], "Next: old result is gone")
d._next_sample(); d._next_sample(); d._prev_sample(); d.window.update()
t = text_of(d)
check("Result: GLASS" in t and "IMP_0002" in t, "Next, Next, Prev lands on sample 3 = GLASS")
check(next_visible(d), "still visible after navigating")
root.destroy()
print("ALL OK" if not fails else "FAILED"); sys.exit(1 if fails else 0)
