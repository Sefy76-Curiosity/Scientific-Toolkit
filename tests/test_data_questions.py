"""Data questions answered by computing on the table (engines/data_questions.py + Toolkit AI routing)."""
import os, sys, types, importlib.util
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
from engines import data_questions as dq
fails = []
def check(c, m):
    print(("ok   " if c else "FAIL ") + m)
    if not c: fails.append(m)

rows = []
for i in range(40):
    rows.append({"Sample_ID": f"S{i}", "taxon": ["Bos", "bos ", "Ovis", ""][i % 4], "len": str(10 + i % 7), "unused": "", "rare": "x" if i == 0 else "",
                 "Locus": str(100 + i % 3)})
rows[5]["Sample_ID"] = "S4"                       # a duplicate id
rows[7]["len"] = "900"                             # an outlier
check("unused" in dq.empty_columns(rows) and "rare" in dq.empty_columns(rows), "empty and nearly empty columns")
check("S4 ×2" in dq.duplicate_ids(rows), "duplicate ids")
v = dq.value_variants(rows, "taxon")
check("“Bos”" in v and "“bos ”" in v, f"spelling variants found: {v.splitlines()[1] if len(v.splitlines())>1 else v}")
check("No spelling variants" in dq.value_variants(rows, "Locus"), "numeric-like column has no text variants")
o = dq.numeric_outliers(rows, "len")
check("S7 = 900" in o, "outlier named by its id")
check("No number is far outside" in dq.numeric_outliers(rows, "Locus"), "no false outlier")
check(dq.resolve_column("how many rows have no taxon", dq.columns_of(rows)) == "taxon", "column found in a sentence")
check(dq.resolve_column("what is locus 100", dq.columns_of(rows)) == "Locus", "column match ignores case")
check("10 of 40" in dq.count_empty(rows, "taxon"), dq.count_empty(rows, "taxon"))
check("- Ovis: 10" in dq.value_counts(rows, "taxon"), "value counts")
check(dq.find_value(rows, "how many ovis are there")[:2] == ("taxon", "Ovis"), "a value is found in its column")
sch = {"a": {"name": "A", "fields_needed": ["taxon", "len"]}, "b": {"name": "B", "fields_needed": ["Taxon", "Mg#"]},
       "c": {"name": "C", "fields_needed": ["SiO2", "K2O"]}, "d": {"name": "D", "fields_needed": []}}
f = dq.scheme_fit(sch, dq.columns_of(rows))
check("A" in f.split("\n")[0] and "B: 1 of 2" in f and "share none" in f and "do not declare" in f, "scheme fit: all / partly / none / unknown")

# routing in the Toolkit AI add-on
if os.environ.get("DISPLAY") or True:
    try:
        spec = importlib.util.spec_from_file_location("tai", os.path.join(ROOT, "plugins/add-ons/toolkit_ai.py"))
        m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
        me = types.SimpleNamespace(app=types.SimpleNamespace(data_hub=types.SimpleNamespace(get_all=lambda: rows)),
                                   kb=types.SimpleNamespace(schemes=sch), _DQ=m.ToolkitAIPlugin._DQ)
        ask = lambda q: m.ToolkitAIPlugin._data_question(me, q)
        check("unused" in ask("which columns are empty?"), "route: empty columns")
        check("S4" in ask("are there duplicate IDs?"), "route: duplicates")
        check("Bos" in ask("any spelling variants in taxon?"), "route: variants")
        check("S7" in ask("what are the outliers in len"), "route: outliers")
        check("10 of 40" in ask("how many rows have no taxon"), "route: how many have no X")
        check("Ovis: 10" in ask("what is the most common value in taxon") or "Bos" in ask("most common taxon"), "route: counts")
        check("B: 1 of 2" in ask("which schemes can I run on my data?"), "route: scheme fit")
        check("0 rows" in ask("why did my classification give nothing?") or "share none" in ask("why did my classification give nothing?"), "route: why 0 classified")
        check(ask("how do I duplicate a row") is None, "a how-do-I question is left to the docs")
        check(ask("open the zooarchaeology suite") is None, "commands are left alone")
        check(ask("how many samples are loaded") is None, "no column named: left to the normal route")
        me.app.data_hub = types.SimpleNamespace(get_all=lambda: [])
        check("No data is loaded" in ask("which columns are empty"), "no data loaded is said plainly")
    except ModuleNotFoundError as e:
        print("SKIP routing (needs tkinter):", e)
print("ALL OK" if not fails else f"{len(fails)} FAILED"); sys.exit(1 if fails else 0)
