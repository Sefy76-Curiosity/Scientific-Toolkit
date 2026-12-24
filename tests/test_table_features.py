"""Table features through the real CenterPanel (Tk, xvfb): column filter, hide/show, Shift+click second sort key,
dropdown cell editor, duplicate/blank row, fill, find&replace, tidy, split/combine, project round trip."""
import os, sys, types
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
import tkinter as tk
import ttkbootstrap as ttk
from data_hub import DataHub
from ui.center_panel import CenterPanel
from engines import column_ops as ops

fails = []
def check(c, m):
    print(("ok   " if c else "FAIL ") + m)
    if not c: fails.append(m)

if tk.TkVersion >= 9:
    tk.Variable.trace = lambda self, mode, cb: self.trace_add({"w": "write", "r": "read", "u": "unset"}.get(mode, mode), cb)
root = ttk.Window(themename="darkly"); root.geometry("1100x600+0+0")
hub = DataHub()
rows = []
for i in range(40):
    rows.append({"Sample_ID": f"S{i:02d}", "taxon": ["Ovis", "Bos", "Sus"][i % 3], "side": ["L", "R", ""][i % 3 if i % 2 else 2],
                 "locus": str(i % 5), "note": f"  free text {i} "})
hub.add_samples(rows)
app = types.SimpleNamespace(data_hub=hub, root=root, settings=None,
                            update_pagination=lambda *a, **k: None, update_selection=lambda *a, **k: None,
                            right=types.SimpleNamespace(classification_results=[], all_mode=False, all_results=None),
                            color_manager=types.SimpleNamespace(get_all_classifications=lambda: [], get_color=lambda *a, **k: "#333333"))
cp = CenterPanel(root, app); cp.frame.pack(fill=tk.BOTH, expand=True); hub.register_observer(cp)
root.update(); cp._refresh(); root.update()
def shown(): return [c for c in cp.tree["columns"] if c != "☐"]
def total(): return cp._current_view().total

# ---- column filter
check(total() == 40, "40 rows to start with")
cp.col_filters["taxon"] = {"Bos"}; cp.filters_changed(); root.update()
check(total() == 14 or total() == 13, f"filter taxon=Bos ({total()} rows)")
check(all(hub.samples[i]["taxon"] == "Bos" for i in cp._current_view().seq), "only Bos rows are in the view")
check(cp._filter_bar.winfo_manager() == "pack", "the filter bar shows while a filter is on")
check("\u25be" in cp.tree.heading("taxon", "text"), "filtered column is marked in its heading")
cp.col_filters["side"] = {""}; cp.filters_changed(); root.update()
n2 = total()
check(all(hub.samples[i]["taxon"] == "Bos" and hub.samples[i]["side"] == "" for i in cp._current_view().seq), f"two filters combine ({n2} rows)")
cp.clear_filters(); root.update()
check(total() == 40 and not cp._filter_bar.winfo_manager(), "Clear filters restores all rows and hides the bar")

# filter + normal sort
cp.col_filters["taxon"] = {"Bos", "Ovis"}; cp.sort_column = "Sample_ID"; cp.sort_reverse = True; cp.filters_changed(); root.update()
ids = [hub.samples[i]["Sample_ID"] for i in cp._current_view().seq]
check(ids == sorted(ids, reverse=True) and len(ids) > 20, "filter keeps the column sort")
cp.clear_filters(); cp.sort_column = None; cp.sort_reverse = False; root.update()

# ---- Shift+click second sort key
cp.sort_column = "taxon"; cp.sort_reverse = False
cp._toggle_extra_sort("locus"); root.update()
seq = cp._current_view().seq
pairs = [(hub.samples[i]["taxon"].lower(), int(hub.samples[i]["locus"])) for i in seq]
check(pairs == sorted(pairs), "second key sorts inside the first")
check(cp.tree.heading("locus", "text").endswith("2"), f"heading shows the key number ({cp.tree.heading('locus','text')!r})")
cp._toggle_extra_sort("locus"); root.update()
pairs = [(hub.samples[i]["taxon"].lower(), -int(hub.samples[i]["locus"])) for i in cp._current_view().seq]
check(pairs == sorted(pairs), "second Shift+click flips it to descending")
cp._toggle_extra_sort("locus"); root.update()
check(cp.extra_sort == [], "third one removes it")
cp.sort_column = None; cp.extra_sort = []; root.update()

# ---- hide / show columns
cp.hide_column("locus"); root.update()
check("locus" not in shown() and "locus" in hub.columns, "hidden column leaves the table, not the data")
check("hidden" in cp._filter_lbl.cget("text"), "bar says a column is hidden")
cp.hide_column("Sample_ID"); root.update()
check("Sample_ID" in shown(), "Sample_ID cannot be hidden")
cp._shift_column("side", -1); root.update(); cp._refresh(); root.update()
order = hub.user_column_order()
check("locus" in order, "moving columns while one is hidden keeps the hidden one in the order")
cp.show_all_columns(); root.update()
check("locus" in shown() and not cp._filter_bar.winfo_manager(), "Show all columns brings it back, bar disappears")

# ---- dropdown cell editor
cp._refresh(); root.update()
item = cp.tree.get_children()[0]
idx = cp._row_index(item)
cp._create_edit_popup(None, item, "taxon", hub.samples[idx]["taxon"], idx)
combos = [w for w in cp.tree.winfo_children() if w.winfo_class() == "TCombobox"]
check(len(combos) == 1 and set(combos[0].cget("values")) == {"Ovis", "Bos", "Sus"}, "column with few repeated words gets a dropdown")
combos[0].set("Sus"); combos[0].event_generate("<<ComboboxSelected>>"); root.update()
check(hub.samples[idx]["taxon"] == "Sus", "choosing a value saves it")
cp._refresh(); root.update()
item = cp.tree.get_children()[0]
cp._create_edit_popup(None, item, "note", "x", cp._row_index(item))
check(not [w for w in cp.tree.winfo_children() if w.winfo_class() == "TCombobox"], "free-text column gets a plain entry")
for w in list(cp.tree.winfo_children()):
    if w.winfo_class() in ("TEntry", "Entry"): w.destroy()

# ---- duplicate / blank row
cp.selected_rows = {3, 4}
n = len(hub.samples); cp.duplicate_selected_rows(); root.update()
check(len(hub.samples) == n + 2 and hub.samples[-1]["Sample_ID"] != hub.samples[4]["Sample_ID"], "duplicate adds rows with new ids")
cp.add_blank_row(); root.update()
check(len(hub.samples) == n + 3 and hub.samples[-1]["taxon"] == "", "blank row added at the end")
hub.undo(); hub.undo(); root.update()
check(len(hub.samples) == n, "undo removes the added rows")

# ---- fill (through the engine plans, as the dialogs do)
p = ops.plan_fill(hub, "side", "L", rows=[0, 1, 2], only_empty=False)
ops.apply_plan(hub, p, "fill"); check(all(hub.samples[i]["side"] == "L" for i in (0, 1, 2)), "fill selected rows")
hub.undo(); root.update()

# ---- find & replace + tidy + split + combine, with undo
p = ops.plan_replace(hub, "free", "FREE", ["note"]); ops.apply_plan(hub, p, "r")
check(all("FREE" in r["note"] for r in hub.samples), "replace in a column")
hub.undo()
check(all("free" in r["note"] for r in hub.samples), "undo restores it")
p = ops.plan_tidy(hub, "note", True, True, "upper", []); ops.apply_plan(hub, p, "t")
check(hub.samples[0]["note"] == "FREE TEXT 0", "tidy trims and changes case")
hub.undo()
ok, msg = ops.split_column(hub, "note", " ", ["a", "b"], order=cp.full_order())
check(ok and "a" in hub.columns and "b" in hub.columns, f"split makes two columns ({msg})")
hub.undo(); root.update()
check("a" not in hub.columns, "undo removes the split columns")
ok, msg = ops.combine_columns(hub, ["taxon", "locus"], "-", "tl", order=cp.full_order())
check(ok and hub.samples[1]["tl"] == hub.samples[1]["taxon"] + "-" + hub.samples[1]["locus"], "combine columns")
hub.undo()

# ---- project round trip of the view state
import json
cp.hidden_columns = {"note"}; cp.col_filters = {"taxon": {"Bos"}}; cp.extra_sort = [("locus", True)]
state = dict(hidden_columns=sorted(cp.hidden_columns), column_filters={c: sorted(v) for c, v in cp.col_filters.items()},
             extra_sort=[list(k) for k in cp.extra_sort])
state = json.loads(json.dumps(state))
cp.hidden_columns = set(state["hidden_columns"]); cp.col_filters = {c: set(v) for c, v in state["column_filters"].items()}
cp.extra_sort = [(k[0], bool(k[1])) for k in state["extra_sort"]]
check(cp.col_filters == {"taxon": {"Bos"}} and cp.extra_sort == [("locus", True)], "view state survives JSON")
cp.hidden_columns = set(); cp.col_filters = {}; cp.extra_sort = []

root.destroy()
print("ALL OK" if not fails else f"{len(fails)} FAILED")
sys.exit(1 if fails else 0)
