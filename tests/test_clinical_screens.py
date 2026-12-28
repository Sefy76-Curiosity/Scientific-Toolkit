"""Clinical suite screens: rank rule, replicate Ct + group test, recipe round trip.

Sources: reference-limit ranks 0.025(n+1) / 0.975(n+1) (CLSI EP28-A3c rule as given in
Croat Med J, hrcak.srce.hr/file/81572); Pfaffl 2001, Nucleic Acids Res 29:e45 (PMC55695).
Run: xvfb-run -a python tests/test_clinical_screens.py
"""
import json
import sys
import tempfile
import types
from pathlib import Path
import tkinter as tk
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "plugins/software"))
import clinical_diagnostics_analysis_suite as c

# rank rule: values 1..119 -> ranks 3 and 117
r = c.ReferenceRangeAnalyzer.nonparametric_interval(np.arange(1, 120.0))
assert np.isclose(r["lower_limit"], 3) and np.isclose(r["upper_limit"], 117), r

root = tk.Tk()
suite = c.EnhancedClinicalDiagnosticsSuite(types.SimpleNamespace(root=root))
suite.show_interface()


def drain():
    root.update()
    while not suite.ui_queue.queue.empty():
        suite.ui_queue.queue.get()()


class Now:
    def __init__(self, target, **kw): self.target = target
    def start(self): self.target()


c.threading.Thread = Now
d = suite.tabs["ddct"]
d.ct_data = []
for name, grp, ct in [("c1", "ctl", 25), ("c2", "ctl", 25.2), ("t1", "trt", 23), ("t2", "trt", 23.2)]:
    for dev in (-0.1, 0.1):  # technical replicates must be averaged, not overwritten
        d.ct_data.append({"Sample": name, "Group": grp, "Target": "G", "Ct": ct + dev})
    d.ct_data.append({"Sample": name, "Group": grp, "Target": "REF", "Ct": 18})
d.ref_gene_var.set("REF"); d.calibrator_var.set("c1")
d._calculate_rq(); drain()
assert np.isclose(d.rq_data[("t1", "G")]["rq"], 4.0), d.rq_data
d._compare_groups()
assert "trt" in d.stat_result_label.cget("text") and " p = " in d.stat_result_label.cget("text")

# every enhanced tab can save its recipe and load it back
with tempfile.TemporaryDirectory() as tmp:
    for key, tab in suite.tabs.items():
        path = str(Path(tmp) / f"{key}.recipe")
        tab.recipe_manager.save_recipe(tab, path)
        assert "settings" in json.load(open(path)), key
    d.target_eff.set("90"); path = str(Path(tmp) / "d.recipe")
    d.recipe_manager.save_recipe(d, path)
    d.target_eff.set("100"); d.apply_recipe(path)
    assert d.target_eff.get() == "90"
    suite.tabs["qpcr"].generate_publication(tmp)

# the assistant follows the selected tab
suite.notebook.select(suite.tabs["elisa"].frame); root.update()
assert suite.smart_assistant.current_tab is suite.tabs["elisa"]
print("ALL OK")
