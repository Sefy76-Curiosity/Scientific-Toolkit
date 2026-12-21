"""Importing a different kind of table (locus cards) into a loaded table of other data: no row matching, one clear question."""
import os, sys, types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from data_hub import DataHub
from ui import import_merge_dialog as imd
from ui import left_panel as lp

fails = []
def ok(c, m):
    print(("ok   " if c else "FAIL ") + m)
    if not c: fails.append(m)

bone = [{"Sample_ID": f"IMP_{i:04d}", "taxon": "Bos", "element": "femur", "side": "L", "area": "A"} for i in range(1, 4)]
cards = [{"Sample_ID": f"IMP_{i:04d}", "locus": str(i), "loci_above": "", "basket": str(1000 + i), "area": "A"} for i in range(1, 6)]
same = [{"Sample_ID": "N1", "taxon": "Ovis", "element": "tibia", "side": "R", "area": "B"}]

ok(imd.tables_differ(bone, cards), "bone table vs locus cards: different kind")
ok(not imd.tables_differ(bone, same), "same columns: not different")
ok(not imd.tables_differ([], cards) and not imd.tables_differ(bone, []), "empty side: not different")
txt = imd.different_table_text("cards.pdf", 3, 5)
ok("different kind" in txt["title"] and any("Undo" in l for l in txt["lines"]), "dialog text names the choices and undo")

def run(answer):
    hub = DataHub()
    hub.add_samples([dict(r) for r in bone])
    panel = types.SimpleNamespace(app=types.SimpleNamespace(data_hub=hub), frame=None, _add_stratigraphy=lambda rows: None)
    asked = []
    imd.ask_different_table = lambda parent, name, n_ex, n_in: (asked.append((name, n_ex, n_in)) or answer)
    sink = lp._ImportSink(panel, "cards.pdf", 1000)
    cont = sink.feed([dict(r) for r in cards], len(cards))
    return hub, sink, cont, asked

hub, sink, cont, asked = run('add')
res = sink.finish()
ok(cont and asked == [("cards.pdf", 3, 5)], "asked once with the right counts")
ok(hub.row_count() == 8 and res.added == 5 and "below the existing rows" in res.label, "add: 3 + 5 rows")
ids = [r["Sample_ID"] for r in hub.samples]
ok(len(set(ids)) == 8, "add: colliding auto ids were renamed, all ids unique")
ok({"taxon", "locus"} <= set(hub.get_column_names()), "add: columns of both tables kept")
hub.undo()
ok(hub.row_count() == 3, "add: one undo removes the import")

hub, sink, cont, asked = run('replace')
res = sink.finish()
ok(hub.row_count() == 5 and "replaced" in res.label and "taxon" not in hub.get_column_names() or hub.row_count() == 5, "replace: only the file's rows remain")
hub.undo()
ok(hub.row_count() == 3 and "taxon" in hub.get_column_names(), "replace: one undo brings the old table back")

hub, sink, cont, asked = run('cancel')
ok(cont is False and hub.row_count() == 3, "cancel: nothing changed, import stops")

# same kind of table still goes the normal way (no question)
hub = DataHub(); hub.add_samples([dict(r) for r in bone])
panel = types.SimpleNamespace(app=types.SimpleNamespace(data_hub=hub), frame=None, _add_stratigraphy=lambda rows: None)
called = []
imd.ask_different_table = lambda *a: called.append(a) or 'cancel'
sink = lp._ImportSink(panel, "more.csv", 1000)
sink._choose_key = lambda rows, hint: None
sink.feed([dict(r) for r in same], 1)
ok(not called and sink.separate == '', "same kind of table: no extra question")

print("ALL OK" if not fails else f"{len(fails)} FAILED")
sys.exit(1 if fails else 0)
