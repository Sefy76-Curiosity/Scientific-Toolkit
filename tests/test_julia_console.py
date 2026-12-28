"""Julia Console against a real julia (on PATH): data export, result echo, errors, REPL scoping. Skipped without it."""
import os, sys, time, types, shutil
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(root); sys.path.insert(0, root)
if not shutil.which("julia"):
    print("SKIP: julia not installed"); sys.exit(0)
import tkinter as tk
from data_hub import DataHub
import importlib.util
spec = importlib.util.spec_from_file_location("julia_console", "plugins/add-ons/julia_console.py")
jc = importlib.util.module_from_spec(spec); spec.loader.exec_module(jc)

fails = []
def check(l, c):
    if not c: fails.append(l)
    print(("ok   " if c else "FAIL ") + l)

win = tk.Tk()
hub = DataHub()
hub.add_samples([{"Sample_ID": "a", "Zr_ppm": 10, "Nb_ppm": 2, "Ti %": 1.5},
                 {"Sample_ID": "b", "Zr_ppm": 30, "Nb_ppm": None}])
p = jc.JuliaConsolePlugin(types.SimpleNamespace(data_hub=hub))
p.create_tab(win)

def run(code):
    p._clear_screen()
    before = p.output.get("1.0", "end")
    p.execute(code)
    end = time.time() + 200
    while time.time() < end:
        win.update(); time.sleep(0.05)
        got = p.output.get("1.0", "end")[len(before) - 1:].split("julia> " + code + "\n", 1)[-1]
        if got.endswith("\n\n\n") or got.endswith("\n\n") and got.strip():
            return got
    return "TIMEOUT"

out = run("sum(samples_zr)")
check(f"data and result echo {out!r}", "40.0" in out)
out = run("println(isnan(samples_Nb_ppm[2]), samples_Ti__)")
check(f"missing value is NaN, odd column name {out!r}", "true[1.5, NaN]" in out)
out = run("s = 0\nfor x in samples_zr\n    s += x\nend\ns")
check(f"loop updates a variable, as in the REPL {out!r}", "40.0" in out and "Error" not in out)
out = run("undefined_name + 1")
check(f"error is shown {out!r}", "UndefVarError" in out)
code = []
real, p.execute = p.execute, code.append
p._show_geochem_example()
p.execute = real
out = run(code[0].strip())
check(f"ratio example skips empty cells {out!r}", "Mean: 5.0" in out)
print("FAILED:" if fails else "ALL OK", fails or "")
sys.exit(1 if fails else 0)
