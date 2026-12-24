"""What the AI tab sends: levels of data context and the toolkit description (no Tk)."""
import os, sys, types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from engines import ai_common as ac
fails = []
def check(c, m):
    print(("ok   " if c else "FAIL ") + m)
    if not c: fails.append(m)
rows = [{"Sample_ID": f"S{i}", "taxon": ["Ovis", "Bos"][i % 2], "len": str(10 + i), "note": "x" * 200 if i == 0 else ""} for i in range(300)]
app = types.SimpleNamespace(data_hub=types.SimpleNamespace(get_all=lambda: rows),
                            center=types.SimpleNamespace(selected_rows={1, 2}, filtered_indices=list(range(300))))
n = ac.data_context(app, level="names")
check("300 rows" in n and "Column summaries" not in n and "row 2:" not in n.replace("rows", ""), "names level: no summaries, no rows")
s = ac.data_context(app, level="summary")
check("taxon: text" in s and "Ovis (150)" in s and "len: numeric" in s and "min 10" in s and "max 309" in s, "summary level covers every row")
check("- row " not in s, "summary level has no individual rows")
sel = ac.data_context(app, level="selected")
check("row 2:" in sel and "row 3:" in sel and "row 4:" not in sel, "selected level shows the selected rows")
r = ac.data_context(app, level="rows")
check(r.count("- row ") == 100, "rows level stops at 100 rows")
check("x" * 61 not in r, "long cells are cut")
check(len(r) < 20000, f"rows level stays small ({len(r)} chars)")
t = ac.toolkit_context(types.SimpleNamespace())
check("Scientific Toolkit" in t and "/mnt" not in t and "api" not in t.lower() and "sk-" not in t, "toolkit text works with a bare app and holds no paths")
p = ac.build_prompt("q?", None, s, t)
check(p.index("About the user's toolkit") < p.index("Data from the user's toolkit") < p.index("q?"), "prompt order: toolkit, data, question")
check(ac.build_prompt("q?") == "q?", "no boxes ticked: only the question")
print("ALL OK" if not fails else f"{len(fails)} FAILED"); sys.exit(1 if fails else 0)
