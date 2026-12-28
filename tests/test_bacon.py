"""Age-depth "Bacon" method: the rbacon bridge. A fake Rscript checks what is sent and
read back; the last part runs the real rbacon and is skipped when it is not installed.
Run: xvfb-run -a python tests/test_bacon.py"""
import os, sys, stat, tempfile
import numpy as np
import tkinter as tk
from tkinter import messagebox
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "plugins", "software"))
import dating_integration as m

fails = []
def check(label, cond):
    print(("ok   " if cond else "FAIL ") + label)
    if not cond: fails.append(label)

real = m.find_rscript()
tmp = tempfile.mkdtemp()
seen = os.path.join(tmp, "seen")
fake = os.path.join(tmp, "Rscript")
with open(fake, "w") as f:
    f.write(f"""#!{sys.executable}
import sys, os, shutil
a = sys.argv[1:]
if a[0] == "-e":
    if "install.packages" in a[1]:
        open({seen!r} + ".installed", "w").close(); sys.exit(0)
    sys.exit(0 if os.path.exists({seen!r} + ".installed") else 1)
coredir = a[1]
shutil.copy(os.path.join(coredir, "core", "core.csv"), {seen!r})
open({seen!r} + ".args", "w").write(" ".join(a[2:]))
open(os.path.join(coredir, "core", "core_4_ages.txt"), "w").write(
    "depth\\tmin\\tmax\\tmedian\\tmean\\n5\\t900\\t1100\\t1000\\t1001\\n50\\t3900\\t4300\\t4100\\t4101\\n")
n = len(open({seen!r}).read().splitlines()) - 1
open(os.path.join(coredir, "dates.csv"), "w").write('"median","sd"\\n' + "".join(f"{{930 + 3670 * i // (n - 1)}},40\\n" for i in range(n)))
print(" Ballpark estimates suggest changing the prior for acc.mean to 50 yr/cm. OK? (y/N) ")
print("Warning! Only 20% of the dates (1/5) overlap with the age-depth model (95% hpd ranges)")
""")
os.chmod(fake, os.stat(fake).st_mode | stat.S_IEXEC)

if os.name != "nt":
    out = m.run_bacon(fake, [5, 50], [1000, 4100], [50, 60], 3, acc_mean=10, thick=2,
                      prob=0.9, delta_r=20, delta_std=5)
    check("input csv", open(seen).read().splitlines() ==
          ["labID,age,error,depth,cc", "d1,1000.0,50.0,5.0,3", "d2,4100.0,60.0,50.0,3"])
    check("arguments", open(seen + ".args").read() == "10.0 2.0 1.0 0.9 20.0 5.0")
    check("table read", list(out["lower_ci"]) == [900, 3900] and list(out["upper_ci"]) == [1100, 4300]
          and list(out["median"]) == [1000, 4100] and list(out["date_median"]) == [930, 4600])
    try:
        m.run_bacon(sys.executable, [5, 50], [1000, 4100], [50, 60], 1)
        check("failed run raises", False)
    except RuntimeError as e:
        check("failed run raises", "did not finish" in str(e))

shown = []
for name in ("showinfo", "showwarning", "showerror"):
    setattr(messagebox, name, lambda *a, _n=name: shown.append((_n,) + a))
root = tk.Tk()

class App:
    def __init__(self):
        self.root = root
        self.samples = [{"Depth_cm": d, "C14_age_BP": a, "C14_error": 50}
                        for d, a in [(5, 1000), (20, 2000), (35, 2900), (35, 2950), (50, 4100)]]

class Inline:   # Tk calls from threads are unsafe without a running main loop
    def __init__(self, target, daemon=None): self.target = target
    def start(self): self.target()

real_thread, m.threading.Thread = m.threading.Thread, Inline
p = m.EnhancedDatingIntegrationPlugin(App())
p.open_window(); p._load_data(); p.curve_var.set("IntCal20")
p.method_var.set("Bacon"); p._update_method_params()
p.window.after = lambda ms, fn=None: fn() if fn else None

m.find_rscript = lambda: None
shown.clear(); p._start_modeling()
check("no R: clear message", p.age_model is None and any("R not found" in s for s in shown))

if os.name != "nt":
    m.find_rscript = lambda: fake
    messagebox.askyesno = lambda *a: False
    p._start_modeling()
    check("install declined: nothing runs", p.age_model is None and not os.path.exists(seen + ".installed"))
    messagebox.askyesno = lambda *a: True
    shown.clear(); p._start_modeling(); root.update()
    check("install accepted: rbacon installed, then run",
          os.path.exists(seen + ".installed") and p.age_model is not None
          and p.age_model["method"] == "Bacon (rbacon)")
    check("dates go to rbacon uncalibrated",
          open(seen).read().splitlines()[1] == "d1,1000.0,50.0,5.0,1")
    text = p.stats_text.get(1.0, tk.END)
    check("poor-fit warning shown", "may not have converged" in text)
    check("rbacon's acc.mean suggestion shown, not applied",
          "to 50 yr/cm. Your value 20 was used." in text and open(seen + ".args").read().startswith("20.0 "))
    p.curve_var.set("Other"); p.age_model = None; p._start_modeling()
    check("unknown curve refused", p.age_model is None)

m.find_rscript = lambda: real
if real and m.has_rbacon(real):
    depths, ages = [5, 20, 35, 35, 50], [1000, 2000, 2900, 2950, 4100]
    out = m.run_bacon(real, depths, ages, [50] * 5, 1)
    check("real rbacon: depths 5-50", out["depths"][0] == 5 and out["depths"][-1] == 50)
    check("real rbacon: ordered ages and limits", np.all(np.diff(out["median"]) >= 0)
          and np.all(out["lower_ci"] <= out["median"]) and np.all(out["median"] <= out["upper_ci"]))
    check("real rbacon: dates calibrated", len(out["date_median"]) == 5
          and np.all(out["date_sd"] > 0) and out["date_median"][-1] > 4400)
else:
    print("SKIP: Rscript with rbacon not installed")

m.threading.Thread = real_thread
root.destroy()
print(f"\n{len(fails)} failure(s)")
sys.exit(1 if fails else 0)
