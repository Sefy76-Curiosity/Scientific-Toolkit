"""Table header: right-click Add column(s), drag to move, click to sort, undo, project round trip (real Tk, xvfb)."""
import os, sys, types
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
import tkinter as tk
import ttkbootstrap as ttk
from data_hub import DataHub
from ui.center_panel import CenterPanel

fails = []
def check(c, m):
    print(("ok   " if c else "FAIL ") + m)
    if not c: fails.append(m)

if not hasattr(tk.Variable, "trace_variable") or tk.TkVersion >= 9:   # Tk 9 dropped the old `trace` call the app still uses
    tk.Variable.trace = lambda self, mode, cb: self.trace_add({"w": "write", "r": "read", "u": "unset"}.get(mode, mode), cb)
root = ttk.Window(themename="darkly"); root.geometry("1100x600+0+0")
hub = DataHub()
hub.add_samples([{"Sample_ID": f"S{i}", "taxon": "cow", "element": "femur", "locus": str(i)} for i in range(30)])
app = types.SimpleNamespace(data_hub=hub, root=root, settings=None,
                            update_pagination=lambda *a, **k: None, update_selection=lambda *a, **k: None,
                            right=types.SimpleNamespace(classification_results=[], all_mode=False, all_results=None),
                            color_manager=types.SimpleNamespace(get_all_classifications=lambda: [], get_color=lambda *a, **k: "#333333"))
cp = CenterPanel(root, app); cp.frame.pack(fill=tk.BOTH, expand=True); hub.register_observer(cp)
root.update(); cp._refresh(); root.update()
cols0 = [c for c in cp.tree["columns"] if c != "☐"]
check(cols0[0] == "Sample_ID", f"default layout unchanged ({cols0})")

def shown_now():
    """Redraw and return the columns on screen.  The app redraws 100 ms after a data change, so without this an
    action would see the old or the new table depending on how fast the machine is (a user sees the new one)."""
    root.update(); cp._refresh(); root.update()
    return [c for c in cp.tree["columns"] if c != "☐"]

# ---- add several columns at once, after 'taxon'
n_undo = len(hub.history())
with hub.operation("x"): pass
added, skipped = hub.add_columns(["side", " frctr ", "Side", "taxon", "", "epifusion"])
check(added == ["side", "frctr", "epifusion"] and set(skipped) == {"Side", "taxon"}, f"names split, trimmed, duplicates skipped ({added}, {skipped})")
check(all(r.get("side") == "" and "epifusion" in r for r in hub.samples), "every row has the new columns (empty)")
hub.undo(); root.update()
check("side" not in hub.columns and "side" not in hub.samples[0], "undo removes the columns again")
hub.redo(); root.update()

# via the dialog path: drive it without a popup
cp.tree.update()
added2 = None
def run_dialog(text, after):
    cp.add_columns_dialog(after)
    win = [w for w in cp.frame.winfo_children() if isinstance(w, tk.Toplevel)][-1]
    ent = [w for w in win.winfo_children()[0].winfo_children() if w.winfo_class() in ("TEntry", "Entry")][0]
    ent.insert(0, text); ent.focus_force(); root.update(); ent.event_generate("<Return>"); root.update()
before = shown_now()
run_dialog("Wthr, cut marks ,burning", "taxon")
cp._refresh(); root.update()
cols = [c for c in cp.tree["columns"] if c != "☐"]
i = cols.index("taxon")
check(cols[i + 1:i + 4] == ["Wthr", "cut marks", "burning"], f"new columns appear right after the clicked one ({cols[i:i+5]})")
check(cols[:i + 1] == before[:before.index("taxon") + 1], "columns before it keep their place")
hub.undo(); root.update(); cp._refresh(); root.update()
check("Wthr" not in cp.tree["columns"] and "burning" not in hub.columns, "ONE undo removes all three and their placement")
hub.redo(); root.update(); cp._refresh(); root.update()

# ---- drag: press on 'locus' heading, move left past 'taxon', release
cp._refresh(); root.update()
cols = [c for c in cp.tree["columns"]]
edges = {c: (l, r) for c, l, r in cp._col_edges()}
def ev(x, y=8): return types.SimpleNamespace(x=x, y=y, state=0, x_root=x, y_root=y)
src = "locus"; dst = "Sample_ID"
sx = sum(edges[src]) // 2
cp.tree.update()
orig_identify = cp.tree.identify
cp.tree.identify = lambda what, x, y: "heading" if what == "region" else orig_identify(what, x, y)
cp.tree.identify_column = lambda x: "#%d" % (1 + next(i for i, (c, l, r) in enumerate(cp._col_edges()) if l <= x < r))
cp._on_tree_click(ev(sx))
cp._on_header_drag(ev(sx - 4))
check(cp._hdr_press and not cp._hdr_press["drag"], "a 4 px wobble is still just a click")
tx = edges[dst][0] + 3
cp._on_header_drag(ev(tx))
check(cp._hdr_press["drag"], "a longer move starts a drag")
cp._on_header_release(ev(tx)); root.update(); cp._refresh(); root.update()
cols = [c for c in cp.tree["columns"] if c != "☐"]
check(cols[0] == "locus" and cols[1] == "Sample_ID", f"dragged column dropped first ({cols[:3]})")
check(cp.sort_column is None, "a drag does not sort")
check(hub.user_column_order()[0] == "locus", "order stored in the hub (so it is saved with the project)")

# ---- plain click still sorts
cols = [c for c in cp.tree["columns"]]
e2 = {c: (l, r) for c, l, r in cp._col_edges()}
x = sum(e2["Sample_ID"]) // 2
cp._on_tree_click(ev(x)); cp._on_header_release(ev(x)); root.update()
import time
for _ in range(20): root.update(); time.sleep(0.05)
check(cp.sort_column == "Sample_ID", "a plain click on a heading still sorts")
hub.undo(); root.update(); cp._refresh(); root.update()
cols = [c for c in cp.tree["columns"] if c != "☐"]
check(cols[0] == "Sample_ID", "undo puts the dragged column back")

# ---- shift left/right + reset + new column from hub when order is user-set
before = shown_now()
cp._shift_column("taxon", -1)
cols = shown_now()
k = before.index("taxon")
check(cols == before[:k - 1] + ["taxon", before[k - 1]] + before[k + 1:], "Move left shifts one place")
hub.set_column_order([], "Reset"); root.update(); cp._refresh(); root.update()
check(hub.user_column_order() is None, "reset returns to the default layout")

# ---- project round trip uses the same order
hub.set_column_order(["locus", "Sample_ID", "taxon"] + [c for c in hub.columns if c not in ("locus", "Sample_ID", "taxon")])
saved = list(hub.column_order)
hub2 = DataHub(); hub2.add_samples([dict(r) for r in hub.samples]); hub2.column_order = saved
check(hub2.user_column_order()[:2] == ["locus", "Sample_ID"], "a loaded order is honoured")
hub3 = DataHub(); hub3.add_samples([dict(r) for r in hub.samples])
hub3.column_order  # the getter fills alphabetical: must not count as a choice
check(hub3.user_column_order() is None, "never-moved project keeps the default layout")
check(DataHub().add_columns(["a"]) == ([], []), "empty table: nothing to add to, no crash")

# ---------------------------------------------------------------- rename + similar names
from engines.column_names import similar_columns
ex = ["cut_marks", "Weathering", "frctr", "root_etching", "side", "taxon", "Pe", "PS"]
def top(n): 
    r = similar_columns(n, ex); return r[0][0] if r else None
check(top("cut marks") == "cut_marks" and top("Cut-Marks") == "cut_marks", "cut marks / Cut-Marks -> cut_marks")
check(top("Wthr") == "Weathering" and top("rooting") == "root_etching", "profile spellings: Wthr -> Weathering, rooting -> root_etching")
check(top("frcr") == "frctr", "a missing letter -> frctr")
check(similar_columns("notes", ex) == [] and similar_columns("MS", ex) == [] and similar_columns("DS", ex) == [],
      "unrelated and short names (notes, MS, DS) raise no question")
check(similar_columns("Taxon", ex) == [], "exact repeats (any case) are left to the plain duplicate check")

hub.clear_all(); hub.add_samples([{"Sample_ID": f"R{i}", "Wthr": str(i % 4), "weathering": "" if i % 2 else "x", "taxon": "cow"} for i in range(10)])
root.update(); cp._refresh(); root.update()
check(hub.rename_column("Sample_ID", "foo") == "bad" and hub.rename_column("nope", "x") == "missing", "Sample_ID and unknown columns are refused")
check(hub.rename_column("Wthr", "Wthr") == "same", "same name is a no-op")
r = hub.rename_column("taxon", "Taxon_old")
check(r == "ok" and "Taxon_old" in hub.columns and "taxon" not in hub.columns and hub.samples[0]["Taxon_old"] == "cow" and "taxon" not in hub.samples[0],
      "plain rename moves every cell")
hub.undo()
check("taxon" in hub.columns and "Taxon_old" not in hub.columns and hub.samples[3]["taxon"] == "cow" and "Taxon_old" not in hub.samples[3], "undo restores name and cells")
hub.redo(); hub.undo()
check(hub.rename_column("Wthr", "Weathering_grade") == "ok" and hub.samples[2]["Weathering_grade"] == "2", "a typo name can be renamed to the right one")
hub.undo()
r = hub.rename_column("Wthr", "weathering")
check(r == "exists", "a name that is already a column asks first, changes nothing")
check(all("Wthr" in x for x in hub.samples), "nothing changed after 'exists'")
conf = hub.rename_conflicts("Wthr", "weathering")
check(conf == 5, f"conflicts counted: both filled and different ({conf})")
r = hub.rename_column("Wthr", "weathering", merge=True)
rows = hub.samples
check(r == "merged" and "Wthr" not in hub.columns and all("Wthr" not in x for x in rows), "merge removes the old column")
check(rows[0]["weathering"] == "x" and rows[1]["weathering"] == "1" and rows[2]["weathering"] == "x", "merge: filled cells win, empty ones take the old value")
hub.undo()
check("Wthr" in hub.columns and rows[1]["weathering"] == "" and rows[1]["Wthr"] == "1" and rows[0]["weathering"] == "x", "undo of a merge restores both columns exactly")

# through the dialogs (message boxes answered by the test)
import tkinter.messagebox as mb
hub.clear_all(); hub.add_samples([{"Sample_ID": f"R{i}", "cut_marks": "yes", "taxon": "cow"} for i in range(5)])
root.update(); cp._refresh(); root.update()
answers = []
mb.askyesnocancel = lambda *a, **k: answers.append(("sim", a[1])) or True       # Yes = don't add, use existing
mb.showinfo = lambda *a, **k: None
cp.add_columns_dialog("taxon")
win = [w for w in cp.frame.winfo_children() if isinstance(w, tk.Toplevel)][-1]
ent = [w for w in win.winfo_children()[0].winfo_children() if w.winfo_class() in ("TEntry", "Entry")][0]
ent.insert(0, "cut marks, notes"); ent.focus_force(); root.update(); ent.event_generate("<Return>"); root.update()
check(len(answers) == 1 and "cut_marks" in answers[0][1] and "notes" in hub.columns and "cut marks" not in hub.columns,
      "Add: 'cut marks' asked about and skipped on Yes, 'notes' added")
mb.askyesnocancel = lambda *a, **k: False                                         # No = add anyway
shown_now()
cp.add_columns_dialog("taxon")
win = [w for w in cp.frame.winfo_children() if isinstance(w, tk.Toplevel)][-1]
ent = [w for w in win.winfo_children()[0].winfo_children() if w.winfo_class() in ("TEntry", "Entry")][0]
ent.insert(0, "cut marks"); ent.focus_force(); root.update(); ent.event_generate("<Return>"); root.update()
check("cut marks" in hub.columns, "Add: No keeps it as a separate column")
before = shown_now()
cp.rename_column_dialog("cut marks")
win = [w for w in cp.frame.winfo_children() if isinstance(w, tk.Toplevel)][-1]
ent = [w for w in win.winfo_children()[0].winfo_children() if w.winfo_class() in ("TEntry", "Entry")][0]
ent.delete(0, tk.END); ent.insert(0, "burning"); ent.focus_force(); root.update(); ent.event_generate("<Return>"); root.update(); cp._refresh(); root.update()
check("burning" in hub.columns and "cut marks" not in hub.columns and "burning" in cp.tree["columns"], "rename dialog renames and the table follows")
shown = [c for c in cp.tree["columns"] if c != "☐"]
check(shown == ["burning" if c == "cut marks" else c for c in before], f"renamed column keeps its place, as do the others ({shown})")
mb.askyesno = lambda *a, **k: True
cp.rename_column_dialog("burning")
win = [w for w in cp.frame.winfo_children() if isinstance(w, tk.Toplevel)][-1]
ent = [w for w in win.winfo_children()[0].winfo_children() if w.winfo_class() in ("TEntry", "Entry")][0]
ent.delete(0, tk.END); ent.insert(0, "Cut_Marks"); ent.focus_force(); root.update(); ent.event_generate("<Return>"); root.update(); cp._refresh(); root.update()
check("burning" not in hub.columns and "cut_marks" in hub.columns, "rename onto an existing name (other capitals) merges after confirmation")

# ---------------------------------------------------------------- delete column
hub.clear_all(); hub.add_samples([{"Sample_ID": f"D{i}", "keep": "k", "empty": "", "partly": "v" if i < 2 else "", "taxon": "cow"} for i in range(6)])
hub.update_row(0, {"spacey": "   "})
root.update(); cp._refresh(); root.update()
check(hub.column_filled("empty") == 0 and hub.column_filled("partly") == 2 and hub.column_filled("keep") == 6 and hub.column_filled("spacey") == 0,
      "filled count: empty text, spaces and missing do not count")
check(hub.delete_column("Sample_ID") == "bad" and hub.delete_column("nope") == "missing", "Sample_ID / unknown column refused")
asked = []
mb.askyesno = lambda title, text, **k: asked.append((title, text, k)) or True
cp.delete_column_dialog("empty"); root.update(); cp._refresh(); root.update()
check(len(asked) == 1 and "empty column" in asked[0][1] and "warning" not in str(asked[0][2].get("icon", "")) and "empty" not in hub.columns,
      "empty column: a plain confirmation, no warning, then deleted")
asked.clear()
cp.delete_column_dialog("partly"); root.update(); cp._refresh(); root.update()
check(len(asked) == 1 and "2 of 6" in asked[0][1] and asked[0][2].get("icon") == "warning" and asked[0][2].get("default") == "no" and "partly" not in hub.columns
      and "partly" not in cp.tree["columns"], "column with data: warns with the count (2 of 6), defaults to No, then deleted")
hub.undo(); root.update(); cp._refresh(); root.update()
check("partly" in hub.columns and hub.samples[0]["partly"] == "v" and hub.samples[3]["partly"] == "" and "partly" in cp.tree["columns"], "undo brings back the column and every value")
hub.redo(); root.update()
check("partly" not in hub.samples[0], "redo deletes again")
asked.clear(); mb.askyesno = lambda *a, **k: asked.append(1) or False
cp.delete_column_dialog("keep"); root.update()
check("keep" in hub.columns and hub.samples[0]["keep"] == "k", "answering No leaves everything as it was")
hub.add_columns(["late"])                      # redraw is only scheduled
cp._move_column("late", 1)
check(shown_now()[1] == "late", "move before the redraw acts on the current columns")
hub.add_columns(["later"])
check("later" in shown_now(), "the table still redraws after a flushed redraw")
root.destroy()
print("ALL OK" if not fails else "FAILED"); sys.exit(1 if fails else 0)
