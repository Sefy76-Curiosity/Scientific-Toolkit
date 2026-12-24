#!/usr/bin/env python3
"""Print the repository's real counts, so README and documentation numbers can be checked before a release.

Run from the repository folder:   python3 scripts/repo_stats.py
Nothing is changed; it only reads the folders and plugins/plugins.json.
"""
import glob
import json
import os
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def jfiles(pattern):
    return [f for f in glob.glob(os.path.join(ROOT, pattern)) if not os.path.basename(f).startswith("_")]


def main():
    out = {}
    out["classification scheme files"] = len(jfiles("engines/classification/*.json"))
    out["protocol files"] = len(jfiles("engines/protocols/*.json"))
    out["diagram definitions"] = len(jfiles("engines/diagrams/*.json"))
    try:
        with open(os.path.join(ROOT, "engines/derived_fields.json"), encoding="utf-8") as f:
            out["derived-field calculators"] = len(json.load(f).get("fields", []))
    except Exception as e:                                   # report, never hide
        out["derived-field calculators"] = f"unreadable ({e})"
    try:
        with open(os.path.join(ROOT, "plugins/plugins.json"), encoding="utf-8") as f:
            cats = Counter(p.get("category") for p in json.load(f))
        for k in ("software", "add-ons", "hardware"):
            out[f"{k} plugins (plugins.json)"] = cats.get(k, 0)
        out["all plugins (plugins.json)"] = sum(cats.values())
    except Exception as e:
        out["plugins"] = f"unreadable ({e})"
    out["sample data files"] = len(glob.glob(os.path.join(ROOT, "samples/*")))
    out["right-panel (field panel) modules"] = len([f for f in glob.glob(os.path.join(ROOT, "ui/right_panel_*.py"))
                                                    if not f.endswith("right_panel_patch.py")])
    py = [os.path.join(r, f) for r, _, fs in os.walk(ROOT) for f in fs
          if f.endswith(".py") and "__pycache__" not in r and ".git" not in r.split(os.sep)]
    out["python files"] = len(py)
    n = 0
    for p in py:
        with open(p, encoding="utf-8", errors="replace") as f:
            n += sum(1 for _ in f)
    out["lines of python"] = n
    w = max(len(k) for k in out)
    for k, v in out.items():
        print(f"{k:<{w}}  {v}")
    print("\nThe app's own scheme count (needs the app's dependencies) is printed at start-up: 'Total schemes loaded'.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
