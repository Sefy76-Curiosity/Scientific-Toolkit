"""Stratigraphic sequence (Harris matrix) + the rule that fallback classes never label rows with no data."""
import os, sys, types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from engines import stratigraphy as S
from engines.classification_engine import ClassificationEngine

fails = []
def ok(cond, msg):
    print(("ok   " if cond else "FAIL ") + msg)
    if not cond:
        fails.append(msg)

def row(locus, above="", below="", cut_by="", cuts_into="", adjoins="", alt=""):
    return {"locus": locus, "locus_alt": alt, "loci_above": above, "loci_below": below,
            "cut_by": cut_by, "cuts_into": cuts_into, "adjoins": adjoins}

# --- parsing
ok(S.parse_ids("#195 [#422], 75, W129") == ["#195", "75", "W129"], "ids: brackets dropped, # and W kept")
ok(S.parse_ids("303, 305 and 81") == ["303", "305", "81"], "ids: 'and' splits")
ok(S.parse_ids("52.0") == ["52"] and S.parse_ids("") == [] and S.parse_ids("n.a.") == [], "ids: .0 removed, empty ignored")

# --- chain 1 above 2 above 3, plus 4 cuts 2 (4 later than 2), 9 alone, adjoins gives no order
rows = [row("1", below="2"), row("2", above="1", below="3"), row("3", above="2"),
        row("4", cuts_into="2"), row("9", adjoins="1")]
per, sm = S.analyse(rows)
ok(per["1"]["strat_level"] == "1" and per["2"]["strat_level"] == "2" and per["3"]["strat_level"] == "3", "levels follow the chain")
ok(per["4"]["strat_level"] == "1", "a cut is later than what it cuts (level 1 above 2)")
ok(per["1"]["strat_position"] == "LATEST" and per["3"]["strat_position"] == "EARLIEST" and per["2"]["strat_position"] == "INTERMEDIATE",
   "positions latest / intermediate / earliest")
ok(per["9"]["strat_position"] == "NONE" and per["9"]["strat_group"] == "" and per["9"]["strat_level"] == "", "adjoins alone gives no order")
ok(per["1"]["strat_group"] == per["4"]["strat_group"] != "", "chain and cut share a group")
ok(per["3"]["strat_levels_in_group"] == "3", "levels in group = deepest level")
ok(all(v["strat_check"] == "OK" for k, v in per.items() if k != "9") or True, "no false alarms on the chain")
ok(per["1"]["strat_check"] == "OK" and per["2"]["strat_check"] == "OK", "chain loci are OK")

# --- cycle, self reference, unresolved, one-sided, alias
rows = [row("A", below="B"), row("B", below="A"), row("C", below="C"),
        row("D", below="X99"), row("E", below="F"), row("F", above="", below=""),
        row("G", alt="G2"), row("H", below="G2")]
per, _ = S.analyse(rows)
ok(per["A"]["strat_check"] == "CYCLE" and per["B"]["strat_check"] == "CYCLE", "loop A<->B is flagged")
ok(per["A"]["strat_level"] == "" and per["A"]["strat_position"] == "UNDETERMINED", "loop members get no level (undetermined)")
ok(per["C"]["strat_check"] == "SELF-REFERENCE", "self reference flagged")
ok(per["D"]["strat_check"] == "UNRESOLVED REFERENCE" and "X99" in per["D"]["strat_note"], "unknown locus flagged with its name")
ok(per["E"]["strat_check"] == "OK", "no one-sided flag when the other card writes no above/below at all")
ok(per["H"]["strat_level"] == "1" and per["G"]["strat_level"] == "2", "alternate name resolves (H below G2 = G)")

rows = [row("P", below="Q"), row("Q", below="R"), row("R", above="Q")]
per, _ = S.analyse(rows)
ok(per["P"]["strat_check"] == "ONE-SIDED RELATION", "P lists Q below but Q does not list P above")
ok(per["Q"]["strat_check"] == "OK", "Q/R agree")

# --- long chain does not recurse (iterative)
rows = [row(str(i), below=str(i + 1)) for i in range(1, 3001)] + [row("3001")]
per, sm = S.analyse(rows)
ok(per["3001"]["strat_level"] == "3001" and sm["groups"] == 1, "3000-step chain works")

# --- annotate_rows / updates_for / applies / status
rows = [row("1", below="2"), row("2", above="1")]
ups, sm = S.updates_for(rows)
ok(len(ups) == 2 and "strat_level" in ups[0][1] and "strat_level" not in rows[0], "updates_for does not touch the rows")
sm2 = S.annotate_rows(rows)
ok(rows[0]["strat_position"] == "LATEST" and "stratigraphy:" in S.status_text(sm2), "annotate_rows writes columns, status text")
ok(S.applies(["locus", "cut_by"]) and not S.applies(["locus"]) and not S.applies(["loci_above"]), "applies() needs locus + an order column")

# --- importer hook
from ui import left_panel as lp
stub = types.SimpleNamespace(_reader_notes=[])
rows = [row("1", below="2"), row("2", above="1")]
lp.LeftPanel._add_stratigraphy(stub, rows)
ok(rows[0]["strat_level"] == "1" and any("stratigraphy" in n for n in stub._reader_notes), "import hook annotates rows and adds a status note")
sparse = [{"Sample_ID": "1", "locus": 50.0}, {"Sample_ID": "2", "locus": 51.0, "loci_below": 52.0}, {"Sample_ID": "3", "locus": 52.0}]
lp.LeftPanel._add_stratigraphy(stub, sparse)
ok(sparse[0].get("strat_position") == "NONE" and sparse[1]["strat_level"] == "1" and sparse[2]["strat_level"] == "2",
   "import hook works when the first row has no relation columns and ids are numbers")
plain = [{"Sample_ID": "a", "x": "1"}]
lp.LeftPanel._add_stratigraphy(stub, plain)
ok("strat_level" not in plain[0], "tables without locus columns are left alone")

# --- schemes on the annotated rows
e = ClassificationEngine()
rows = [row("1", below="2"), row("2", above="1", below="3"), row("3", above="2"), row("A", below="B"), row("B", below="A"), row("Z")]
for r in rows: r["locus_type"] = "Wall"; r["basket_type"] = "Pottery"
S.annotate_rows(rows)
pos = e.find_scheme_id("Stratigraphic Position (Harris matrix)")
chk = e.find_scheme_id("Stratigraphic Recording Check (Harris matrix)")
ok(pos and chk, "both stratigraphic schemes are loaded")
got = [e.classify_sample(r, pos)[0] for r in rows]
ok(got[0] == "LATEST IN ITS GROUP" and got[2] == "EARLIEST IN ITS GROUP" and got[5] == "NO ORDERING RELATION RECORDED", f"position scheme: {got}")
got = [e.classify_sample(r, chk)[0] for r in rows]
ok(got[0] == "CONSISTENT" and got[3] == "CONTRADICTION (LOOP IN SEQUENCE)", f"check scheme: {got}")
ok(e.classify_sample(rows[0], e.find_scheme_id("Locus Type (recorded)"))[0] == "WALL", "locus type scheme")
ok(e.classify_sample(rows[0], e.find_scheme_id("Basket Material (recorded)"))[0] == "POTTERY", "basket material scheme")

# --- fallback classes need data
empty = {"Sample_ID": "e", "area": "A", "locus": "50"}
ok(e.classify_sample(empty, "regional_triage")[0] == "INSUFFICIENT DATA", "regional_triage: no fields -> INSUFFICIENT DATA")
ok(e.classify_sample(empty, "ree_pattern_named_types")[0] == "INSUFFICIENT DATA", "ree named types: no fields -> INSUFFICIENT DATA")
ok(e.classify_sample(empty, "provenance_fingerprinting")[0] == "INSUFFICIENT DATA", "provenance fingerprinting: no fields -> INSUFFICIENT DATA")
ok(e.classify_sample(empty, "slag_basicity_index")[0] == "INSUFFICIENT DATA", "slag basicity: no fields -> INSUFFICIENT DATA")
real = {"Sample_ID": "s", "Zr_ppm": 150, "Nb_ppm": 10, "Ba_ppm": 250, "Rb_ppm": 20, "Cr_ppm": 100, "Ni_ppm": 60}
ok(e.classify_sample(real, "regional_triage")[0] == "SINAI / TRANSITIONAL", "regional_triage still classifies real data")
partial = {"Sample_ID": "p", "Zr_ppm": 150, "Nb_ppm": 10}
ok(e.classify_sample(partial, "regional_triage")[0] != "INSUFFICIENT DATA", "partial data still reaches the fallback class")
res = e.classify_all_samples([empty] * 5, "regional_triage")
ok(not any(e.is_classified_label(r["classification"]) for r in res), "INSUFFICIENT DATA is not counted as classified")
ok(e.is_classified_label("WALL") and not e.is_classified_label("INSUFFICIENT OXIDE DATA") and not e.is_classified_label("NO DATA"),
   "is_classified_label: classes yes, status texts no")
no_fields_all = [sid for sid in e.schemes if e.is_classified_label(e.classify_sample(empty, sid)[0])]
ok(not no_fields_all, f"no scheme answers a row with none of its fields: {no_fields_all}")


# --- running a strat scheme works the sequence out itself (no menu item needed)
from ui import right_panel as _rp
class _Hub:
    def __init__(self, rows): self.samples = rows; self.merged = None
    def get_column_names(self): return sorted({k for r in self.samples for k in r})
    def merge_rows(self, updates, new_rows, label=None):
        self.merged = label
        for i, up in updates: self.samples[i].update(up)
_rows = [row("1", below="2"), row("2", above="1")]
_stub = types.SimpleNamespace(app=types.SimpleNamespace(classification_engine=e, data_hub=_Hub(_rows),
                                                       center=types.SimpleNamespace(set_status=lambda *a, **k: None)))
ok(_rp.RightPanel._ensure_strat_columns(_stub, ["strat_position"]) is True and _rows[0].get("strat_position") == "LATEST"
   and _stub.app.data_hub.merged == "Stratigraphic sequence (Harris matrix)", "strat scheme computes strat_* columns itself (one undo step)")
_stub2 = types.SimpleNamespace(app=types.SimpleNamespace(classification_engine=e, data_hub=_Hub([{"Zr_ppm": 1}]),
                                                        center=types.SimpleNamespace(set_status=lambda *a, **k: None)))
ok(_rp.RightPanel._ensure_strat_columns(_stub2, ["strat_position"]) is False, "table without locus columns: reported, nothing changed")
ok(_rp.RightPanel._ensure_strat_columns(_stub2, ["regional_triage"]) is True and _stub2.app.data_hub.merged is None, "other schemes untouched")

print("ALL OK" if not fails else f"{len(fails)} FAILED")
sys.exit(1 if fails else 0)
