"""Manual Entry panel: catalogue helpers, rows, validation, folding keeps what was typed, accordion layout."""
import os, sys, types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import tkinter as tk
import ttkbootstrap as tb
from unittest import mock
from ui import manual_entry_panel as mep
from data_hub import DataHub

fails = []
def ok(c, m):
    print(("ok   " if c else "FAIL ") + m)
    if not c: fails.append(m)

cat = mep.load_catalogue()
fc = mep.field_choices(cat)
ok(len(fc) >= 15 and fc[0][0] == "general", f"catalogue loads ({len(fc)} fields, general first)")
ok(mep.load_catalogue("/nonexistent.json") == {"fields": {}}, "missing catalogue -> empty, no crash")
cols = mep.column_choices(cat, "solution_chemistry")
names = [c["name"] for c in cols]
ok(len(names) == len(set(names)) and any(c.get("unit") for c in cols), "field columns + general, no duplicates, units shown")
ok(all(c["display"].startswith(c["name"]) for c in cols), "display text starts with the plain column name")
ok(mep.parse_value("3.5", "number") == (3.5, "") and mep.parse_value("1,2,3", "number")[1] == "" and mep.parse_value("abc", "number")[1] != "",
   "numbers: float, series accepted, text refused")
ok(mep.parse_value("maybe", "boolean")[1] != "" and mep.parse_value("yes", "boolean")[1] == "", "boolean check")
ok(mep.parse_value("x", "choice", ["a", "b"])[1] != "" and mep.parse_value("a", "choice", ["a", "b"])[1] == "", "choice check")

root = tb.Window(); root.geometry("300x600+0+0")
hub = DataHub()
app = types.SimpleNamespace(data_hub=hub, settings=None)
fr = tb.Frame(root); fr.pack(fill=tk.BOTH, expand=True)
p = mep.ManualEntryPanel(fr, app); p.pack(fill=tk.BOTH, expand=True); root.update()
ok(p.field_var.get() != "", "a field is selected at start")
p.set_field("solution_chemistry")
metaname = next(c["name"] for c in cols if c.get("type") == "number")
r0 = p.rows[0]; r0["col"].set(metaname); r0["val"].set("12.5")
r1 = p.add_column_row("my own column", "hello")
p.sample_id_var.set("S1"); p.notes_var.set("n1")
ok(p.commit() and hub.row_count() == 1, "row added")
row = hub.samples[0]
ok(row["Sample_ID"] == "S1" and row["Notes"] == "n1" and row[metaname] == 12.5 and row["my own column"] == "hello",
   "row holds ID, notes, catalogue column (as number) and a free-text column")
ok(p.sample_id_var.get() == "" and r0["col"].get() == metaname and r0["val"].get() == "", "after adding: values cleared, columns kept")

# choosing a display text from the list stores the plain name
disp = next(c["display"] for c in p._choices if c.get("unit"))
r0["col"].set(disp); p._picked(r0)
ok(r0["col"].get() == mep.column_choices(cat, "solution_chemistry")[[c["display"] for c in p._choices].index(disp)]["name"], "picked display -> plain name")

# problems
p.sample_id_var.set("S2"); r0["val"].set("abc")
with mock.patch.object(mep.messagebox, "askyesno", return_value=False) as q:
    ok(p.commit() is False and q.called and hub.row_count() == 1, "non-number in a number column: asked, declined -> nothing added")
with mock.patch.object(mep.messagebox, "askyesno", return_value=True):
    ok(p.commit() is True and hub.row_count() == 2, "non-number, user says add anyway")
p.sample_id_var.set("S3"); r0["val"].set("1"); r1["col"].set(r0["col"].get()); r1["val"].set("2")
with mock.patch.object(mep.messagebox, "showerror") as e:
    ok(p.commit() is False and e.called, "same column twice refused")
r1["col"].set("Notes")
with mock.patch.object(mep.messagebox, "showerror") as e:
    ok(p.commit() is False and e.called, "'Notes' as a column refused (own box)")
p.sample_id_var.set("")
with mock.patch.object(mep.messagebox, "showerror") as e:
    ok(p.commit() is False and e.called, "Sample ID required")

# filter
r0["col"].set("pH"); ev = types.SimpleNamespace(keysym="H"); p._filter(r0, ev)
vals = r0["combo"].cget("values"); ok(all("ph" in v.lower() for v in vals), "typing filters the pull-down")

# narrow layout: value box under column box
root.update(); ok(p._narrow and int(r0["entry"].grid_info()["row"]) == 1, "narrow panel stacks value under column")
root.geometry("600x600+0+0"); root.update(); root.update()
ok((not p._narrow) and int(r0["entry"].grid_info()["row"]) == 0, "wide panel puts them side by side")
root.destroy()
print("ALL OK" if not fails else f"{len(fails)} FAILED"); sys.exit(1 if fails else 0)
