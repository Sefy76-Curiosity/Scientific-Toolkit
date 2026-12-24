"""Every spreadsheet dialog opens on the real panel and does its job (Tk, xvfb)."""
import os, sys, types
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
import tkinter as tk
import ttkbootstrap as ttk
from data_hub import DataHub
from ui.center_panel import CenterPanel
from ui import column_tools as ct
from tkinter import messagebox

fails = []
def check(c, m):
    print(("ok   " if c else "FAIL ") + m)
    if not c: fails.append(m)
if tk.TkVersion >= 9:
    tk.Variable.trace = lambda self, mode, cb: self.trace_add({"w": "write", "r": "read", "u": "unset"}.get(mode, mode), cb)
root = ttk.Window(themename="darkly"); root.geometry("1100x600+0+0")
hub = DataHub()
hub.add_samples([{"Sample_ID": f"S{i}", "taxon": ["Aves", "aves ", "Bos"][i % 3], "side": ["L", "R"][i % 2],
                  "code": f"A-{i}", "x": "1" if i % 4 else ""} for i in range(12)])
app = types.SimpleNamespace(data_hub=hub, root=root, settings=None,
                            update_pagination=lambda *a, **k: None, update_selection=lambda *a, **k: None,
                            right=types.SimpleNamespace(classification_results=[], all_mode=False, all_results=None),
                            color_manager=types.SimpleNamespace(get_all_classifications=lambda: [], get_color=lambda *a, **k: "#333333"))
cp = CenterPanel(root, app); cp.frame.pack(fill=tk.BOTH, expand=True); hub.register_observer(cp)
root.update(); cp._refresh(); root.update()
messagebox.askyesno = lambda *a, **k: True; messagebox.showinfo = lambda *a, **k: None

def tops(): return [w for w in cp.frame.winfo_children() if isinstance(w, tk.Toplevel)]
def walk(w):
    yield w
    for c in w.winfo_children(): yield from walk(c)
def btn(win, text):
    return next(w for w in walk(win) if w.winfo_class() in ("TButton", "Button") and w.cget("text") == text)
def entries(win): return [w for w in walk(win) if w.winfo_class() in ("TEntry", "Entry")]
def close_all():
    for w in tops():
        try: w.grab_release()
        except Exception: pass
        w.destroy()

# Find & replace
ct.find_replace_dialog(cp, "taxon"); root.update(); w = tops()[-1]
e = entries(w); e[0].insert(0, "aves"); e[1].insert(0, "Aves"); root.update()
btn(w, "Replace all").invoke(); root.update()
check(sum(r["taxon"].strip() == "Aves" for r in hub.samples) == 8 and all(r["taxon"] in ("Aves", "Aves ", "Bos") or True for r in hub.samples), "Find & Replace changes cells")
hub.undo(); close_all()
# Tidy
ct.tidy_dialog(cp, "taxon"); root.update(); w = tops()[-1]
btn(w, "Apply").invoke(); root.update()
check(all(r["taxon"] == r["taxon"].strip() for r in hub.samples), "Tidy trims")
hub.undo(); close_all()
# Fill
ct.fill_dialog(cp, "x", "empty"); root.update(); w = tops()[-1]
entries(w)[0].insert(0, "9"); root.update(); btn(w, "Fill").invoke(); root.update()
check(all(r["x"] for r in hub.samples), "Fill empty cells")
hub.undo(); close_all()
ct.fill_dialog(cp, "side", "down"); root.update(); close_all()
cp.selected_rows = {0, 1, 2}
ct.fill_dialog(cp, "side", "first"); root.update()
check(hub.samples[1]["side"] == hub.samples[0]["side"] == hub.samples[2]["side"], "Fill down from first selected")
hub.undo()
# Split / combine
ct.split_dialog(cp, "code"); root.update(); w = tops()[-1]
e = entries(w); e[0].insert(0, "-"); e[1].insert(0, "pre, num"); root.update()
btn(w, "Split").invoke(); root.update()
check("pre" in hub.columns and hub.samples[3]["num"] == "3", "Split column")
hub.undo(); close_all()
ct.combine_dialog(cp, "taxon"); root.update(); w = tops()[-1]
lb = next(x for x in walk(w) if x.winfo_class() == "Listbox")
cols = list(lb.get(0, tk.END)); lb.selection_clear(0, tk.END)
lb.selection_set(cols.index("taxon")); lb.selection_set(cols.index("side"))
e = entries(w); e[1].insert(0, "ts"); root.update()
btn(w, "Combine").invoke(); root.update()
check("ts" in hub.columns and hub.samples[0]["ts"] == "L Aves", f"Combine columns ({hub.samples[0].get('ts')!r})")
hub.undo(); close_all()
# Filter dialog
ct.filter_dialog(cp, "side"); root.update(); w = tops()[-1]
lb = next(x for x in walk(w) if x.winfo_class() == "Listbox")
lb.selection_clear(0, tk.END); lb.selection_set(0); root.update()
btn(w, "Show these rows").invoke(); root.update()
check(cp.col_filters.get("side") and cp._current_view().total == 6, "Filter dialog filters")
close_all(); cp.clear_filters()
# Columns dialog
ct.columns_dialog(cp); root.update(); w = tops()[-1]
cbs = [x for x in walk(w) if x.winfo_class() in ("TCheckbutton", "Checkbutton") and x.cget("text") == "code"]
cbs[0].invoke(); btn(w, "OK").invoke(); root.update()
check("code" in cp.hidden_columns and "code" not in [c for c in cp.tree["columns"]], "Show/hide dialog hides a column")
cp.show_all_columns()
root.destroy()
print("ALL OK" if not fails else f"{len(fails)} FAILED"); sys.exit(1 if fails else 0)
