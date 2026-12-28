"""Collect suitable inputs for the tools: python record_cases.py <cases.json>   (the desktop's Python, plus httpx)

The desktop's own tests give each tool data that fits it, with answers checked by hand. This runs those tests unchanged, notes
every call of engines.phone_tools.run(tool, rows, params) and the desktop's answer. compare_tools.py replay sends the same calls
to the phone."""
import json
import os
import sys
from pathlib import Path

sys.dont_write_bytecode = True
repo = Path(__file__).resolve().parents[2]
os.chdir(repo)
sys.path.insert(0, str(repo))
from engines import phone_tools  # noqa: E402

cases, seen, real = [], set(), phone_tools.run


def run(tool, rows, params):
    try:
        res = real(tool, rows, params)
    except phone_tools.ToolError as e:
        res = e
    try:
        c = json.dumps([tool, rows, params])
        if c not in seen and json.loads(c)[1] == rows and len(c) < 3_000_000:      # only what survives the trip as JSON unchanged
            seen.add(c)
            cases.append([tool, rows, params or {}, json.loads(json.dumps({"refused": str(res)} if isinstance(res, Exception) else res))])
    except (TypeError, ValueError):
        pass
    if isinstance(res, Exception):
        raise res
    return res


phone_tools.run = run
for t in ("test_server_tools.py", "test_rheology_tools.py", "test_excavation.py", "test_normative.py"):
    n = len(cases)
    try:
        src = (repo / "tests" / t).read_text(encoding="utf-8").replace("/home/claude/work/v5", str(repo))   # a folder of another computer
        exec(compile(src, str(repo / "tests" / t), "exec"), {"__name__": "__main__", "__file__": str(repo / "tests" / t)})
    except SystemExit as e:
        print(f"{t}: exit {e.code}, {len(cases) - n} calls", file=sys.stderr)
Path(sys.argv[1]).write_text(json.dumps(cases))
print(f"{len(cases)} calls, {len({c[0] for c in cases})} tools, {len({c[0] for c in cases if 'refused' not in c[3]})} with an answer", file=sys.stderr)
os._exit(0)
