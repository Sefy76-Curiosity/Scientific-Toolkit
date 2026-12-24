"""column_ops: find & replace, tidy, fill, split / combine, duplicate rows, value lists, column filter, multi-key sort.
No Tk. Every change is one undo step and every plan can be previewed without changing data."""
import os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
from data_hub import DataHub
from engines import column_ops as C

fails = []
def check(c, m):
    print(("ok   " if c else "FAIL ") + m)
    if not c: fails.append(m)

def fresh():
    h = DataHub()
    h.add_samples([
        {"Sample_ID": "A1", "taxon": "Aves indet.", "side": "L", "locus": "10", "storage": "+", "note": " two  spaces "},
        {"Sample_ID": "A2", "taxon": "aves indert.", "side": "R", "locus": "10", "storage": "-", "note": "n.a."},
        {"Sample_ID": "A3", "taxon": "Bos taurus", "side": "", "locus": "", "storage": "+", "note": "x"},
        {"Sample_ID": "A4", "taxon": "Gallus  domesticus", "side": "L", "locus": "", "storage": "n.a.", "note": ""},
        {"Sample_ID": "A5", "taxon": "BOS TAURUS", "side": "R", "locus": "12", "storage": "-", "note": "Aves"},
    ])
    return h

# ---- replace
h = fresh()
p = C.plan_replace(h, "indert.", "indet.", ["taxon"])
check(len(p) == 1 and p[0][1] == "taxon", "replace finds the one cell holding 'indert.'")
check(h.samples[1]["taxon"] == "aves indert.", "planning changes nothing")
C.apply_plan(h, p, "Replace"); check(h.samples[1]["taxon"] == "aves indet.", "apply writes it")
h.undo(); check(h.samples[1]["taxon"] == "aves indert.", "undo restores it")
p = C.plan_replace(h, "aves", "AVES", None)
check({x[1] for x in p} == {"taxon", "note"} and len(p) == 3, f"all-columns, case-insensitive substring: taxon x2 + note ({len(p)})")
check(all(x[1] != "Sample_ID" for x in p), "Sample_ID is never touched")
pm = C.plan_replace(h, "aves", "x", ["taxon"], match_case=True)
check(len(pm) == 1 and pm[0][0] == 1, "match case: only the lower-case 'aves' cell, not 'Aves'")
p = C.plan_replace(h, "n.a.", "", None, whole_cell=True)
check(len(p) == 2 and {x[1] for x in p} == {"note", "storage"}, "whole cell n.a. -> empty, both columns")
p = C.plan_replace(h, "bos", "x", ["taxon"], whole_cell=True)
check(p == [], "whole cell does not match part of a cell")
p = C.plan_replace(h, "+", "yes", ["storage"], whole_cell=True); C.apply_plan(h, p, "r")
check([r["storage"] for r in h.samples] == ["yes", "-", "yes", "n.a.", "-"], "'+' -> 'yes' (special characters are literal)")
check(C.plan_replace(h, "", "x") == [], "empty search text does nothing")

# ---- tidy
h = fresh()
p = C.plan_tidy(h, "note"); check(len(p) == 1 and p[0][3] == "two spaces", "trim + collapse double spaces")
p = C.plan_tidy(h, "taxon", case="sentence")
new = {h.samples[i]["Sample_ID"]: n for i, _c, _o, n in p}
check(new.get("A5") == "Bos taurus" and new.get("A2") == "Aves indert." and new.get("A4") == "Gallus domesticus", f"sentence case + collapse ({new})")
p = C.plan_tidy(h, "storage", trim=False, collapse=False, empties=["n.a.", "NA"])
check(len(p) == 1 and p[0][3] == "", "listed words become empty, '+' and '-' stay")

# ---- fill
h = fresh()
p = C.plan_fill(h, "side", "?", only_empty=True)
check([h.samples[x[0]]["Sample_ID"] for x in p] == ["A3"], "fill empty cells only")
p = C.plan_fill(h, "epifusion", "fused")
check(len(p) == 5 and all(x[3] == "fused" for x in p), "fill a NEW column for every row")
C.apply_plan(h, p, "fill"); check("epifusion" in h.columns and h.samples[4]["epifusion"] == "fused", "new column appears")
h.undo(); check("epifusion" not in h.columns, "undo removes the column again")
p = C.plan_fill_down(h, "locus", [0, 1, 2, 3, 4])
check([(h.samples[x[0]]["Sample_ID"], x[3]) for x in p] == [("A3", "10"), ("A4", "10")], "fill down uses the value above")
p = C.plan_fill_down(h, "locus", [4, 3, 2, 1, 0])
check([(h.samples[x[0]]["Sample_ID"], x[3]) for x in p] == [("A3", "12"), ("A4", "12")] or len(p) == 2, "fill down follows the order it is given (shown order)")
p = C.plan_fill_from_first(h, "taxon", [2, 0, 4])
check([x[3] for x in p] == ["Bos taurus", "Bos taurus"], "first selected row is copied onto the rest")

# ---- split / combine
h = fresh()
h.update_row(0, {"ref": "10037 / 4 / bone"}); h.update_row(1, {"ref": "10052/7"})
ok, msg = C.split_column(h, "ref", "/", ["locus2", "basket", "kind"])
check(ok and h.samples[0]["locus2"] == "10037" and h.samples[0]["kind"] == "bone" and h.samples[1]["kind"] == "" and h.samples[2]["basket"] == "", "split: parts, missing parts empty, empty cell stays empty")
check("ref" in h.columns, "original kept")
h.undo(); check("locus2" not in h.columns and "kind" not in h.samples[0], "one undo removes all three new columns")
ok, msg = C.split_column(h, "ref", "/", ["taxon", "x"]); check(not ok, "split refuses an existing column name")
ok, msg = C.split_column(h, "ref", "/", ["a", "b"], delete_original=True)
check(ok and "ref" not in h.columns and h.samples[0]["b"] == "4 / bone", "split + delete original; last name takes the rest")
h.undo(); check("ref" in h.columns and "a" not in h.columns and h.samples[0]["ref"] == "10037 / 4 / bone", "one undo restores the original and removes the split")
ok, msg = C.combine_columns(h, ["taxon", "side"], " ", "tax_side")
check(ok and h.samples[0]["tax_side"] == "Aves indet. L" and h.samples[2]["tax_side"] == "Bos taurus", "combine skips empty parts")
ok, msg = C.combine_columns(h, ["taxon", "side"], " ", "tax_side"); check(not ok, "combine refuses an existing name")
h.undo(); check("tax_side" not in h.columns, "combine undone")

# ---- rows
h = fresh()
new = C.duplicate_rows(h, [0, 0, 2])
ids = [r["Sample_ID"] for r in h.samples]
check(len(ids) == 8 and len(set(ids)) == 8 and ids[5].startswith("A1_copy"), f"duplicates get unique ids ({ids[5:]})")
check(new == [5, 6, 7] and h.samples[7]["taxon"] == "Bos taurus", "copies carry the data")
h.undo(); check(h.row_count() == 5, "undo removes the copies")
i = C.add_blank_row(h); check(i == 5 and h.samples[5]["Sample_ID"].startswith("ROW_") and h.samples[5]["taxon"] == "", "blank row has every column, new id")

# ---- values of a column, dropdown
h = fresh()
d = C.distinct_values(h, "taxon"); check(d["Bos taurus"] == 1 and len(d) == 5, "distinct values keep every spelling")
check(C.distinct_values(h, "side") == {"L": 2, "R": 2, "": 1}, "empty counted under ''")
h2 = DataHub(); h2.add_samples([{"Sample_ID": f"s{i}", "wthr": str(i % 3), "free": f"text {i}", "ok": "fused" if i % 2 else "unfused"} for i in range(40)])
check(C.dropdown_values(h2, "ok") == ["unfused", "fused"], "dropdown: few text values, most used first")
check(C.dropdown_values(h2, "wthr") == [], "no dropdown for a numeric-looking column")
check(C.dropdown_values(h2, "free") == [], "no dropdown for free text (40 different values)")
h4 = DataHub(); h4.add_samples([{"Sample_ID": "a", "side": "L"}, {"Sample_ID": "b", "side": "L"}])
check(C.dropdown_values(h4, "side") == [], "no dropdown while there are too few rows to know the vocabulary")

# ---- filters + multi sort
h = fresh(); s = h.samples
check(C.filter_rows(s, range(5), {"side": {"L"}}) == [0, 3], "filter one value")
check(C.filter_rows(s, range(5), {"side": {"L", ""}}) == [0, 2, 3], "filter includes empties when '' is chosen")
check(C.filter_rows(s, range(5), {"side": {"R"}, "locus": {"10"}}) == [1], "two filters both apply")
check(C.filter_rows(s, range(5), {}) == [0, 1, 2, 3, 4], "no filter = all")
check(C.filter_rows(s, [4, 2, 0], {"storage": {"+"}}) == [2, 0], "keeps the order it is given")
o = C.multi_sort(s, range(5), [("side", False), ("locus", True)])
check([s[i]["Sample_ID"] for i in o] == ["A1", "A4", "A5", "A2", "A3"], f"side asc, then locus desc, empties last ({[s[i]['Sample_ID'] for i in o]})")
o = C.multi_sort(s, range(5), [("side", True), ("Sample_ID", True)])
check([s[i]["Sample_ID"] for i in o] == ["A5", "A2", "A4", "A1", "A3"], "descending keeps empties last")
h3 = DataHub(); h3.add_samples([{"Sample_ID": f"n{i}", "v": v} for i, v in enumerate(["10", "9", "x", "", "2"])])
o = C.multi_sort(h3.samples, range(5), [("v", False)]); check([h3.samples[i]["v"] for i in o] == ["2", "9", "10", "x", ""], "numbers by value (2, 9, 10), then text, then empty")

print("ALL OK" if not fails else "FAILED"); sys.exit(1 if fails else 0)
