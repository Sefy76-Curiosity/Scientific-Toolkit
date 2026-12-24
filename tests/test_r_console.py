"""R Console against a real R: persistent session, data refresh, Send to R, bridge. Needs Rscript; skipped without it."""
import os, sys, time, types
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(root); sys.path.insert(0, root)
import shutil
if not shutil.which("Rscript"):
    print("SKIP: Rscript not installed"); sys.exit(0)
import tkinter as tk
from tkinter import ttk
from data_hub import DataHub
import importlib.util
spec = importlib.util.spec_from_file_location("r_console", "plugins/add-ons/r_console.py")
rc = importlib.util.module_from_spec(spec); spec.loader.exec_module(rc)
from ui import r_bridge

fails = []
def check(l, c):
    if not c: fails.append(l)
    print(("ok   " if c else "FAIL ") + l)

root_w = tk.Tk()
hub = DataHub()
hub.add_samples([{"Sample_ID": "a", "Zr_ppm": 10, "Nb_ppm": 2}, {"Sample_ID": "b", "Zr_ppm": 30, "Nb_ppm": 5}])
class Center:
    def __init__(self):
        self.notebook = types.SimpleNamespace(select=lambda t: None)
        self.console_tab = object(); self.console_plugins = []; self.console_var = tk.StringVar()
        self.frame = root_w
    def add_console_plugin(self, console_name, console_icon, console_instance):
        self.console_plugins.append((console_name, console_icon, console_instance))
    def _switch_console(self):
        for w in self.container.winfo_children(): w.destroy()
        self.console_plugins[0][2].create_tab(self.container)
app = types.SimpleNamespace(data_hub=hub, center=Center())
app.center.container = ttk.Frame(root_w); app.center.container.pack(fill="both", expand=True)
check("bridge: unavailable before registering", not r_bridge.available(app))
rc.register_plugin(app)
check("bridge: available after registering", r_bridge.available(app))
app.enabled_plugins = {"r_console": False}
check("bridge: off when the plugin is switched off", not r_bridge.available(app))
check("bridge: no button when unavailable", r_bridge.add_button(root_w, app, lambda: {}) is None)
app.enabled_plugins = {"r_console": True}
p0 = app.r_console; p0.has_r = False
check("bridge: off when R is not installed", not r_bridge.available(app))
p0.has_r = True
check("bridge: button appears when available", r_bridge.add_button(root_w, app, lambda: {}) is not None)
p = app.r_console
p.create_tab(app.center.container)

def wait(limit=60):
    t = time.time()
    while p.busy and time.time() - t < limit:
        root_w.update(); time.sleep(0.05)
    root_w.update()
def out(): return "".join(t for t, e in p.transcript)

p.execute("summary(samples$Zr_ppm)"); wait()
check("samples loaded from the Data Table", "Mean" in out() and "20" in out())
p.execute("fit <- lm(Nb_ppm ~ Zr_ppm, data = samples)"); wait()
p.execute("class(fit)"); wait()
check("variable persists between commands", '"lm"' in out())
p.execute('stop("boom")'); wait()
p.execute("nrow(samples)"); wait()
check("error does not end the session", "Error: boom" in out() and "[1] 2" in out())
hub.add_samples([{"Sample_ID": "c", "Zr_ppm": 50, "Nb_ppm": 9}])
check("table change marks data as stale", p.data_dirty)
p.execute("nrow(samples)"); wait()
check("samples refreshed after the table changed", "[1] 3" in out())
check("fit survived the refresh", (p.execute("exists('fit')"), wait(), "[1] TRUE" in out())[2])
p.execute("plot(samples$Zr_ppm, samples$Nb_ppm)"); wait()
check("plot saved as a picture", p.last_plot and os.path.exists(p.last_plot) and p.last_plot.endswith(".png"))

# tab rebuilt (user switched consoles and came back): transcript is replayed, session kept
for w in app.center.container.winfo_children(): w.destroy()
p.create_tab(app.center.container); root_w.update()
shown = p.output.get("1.0", "end")
check("transcript replayed after the tab is rebuilt", "nrow(samples)" in shown)
p.execute("exists('fit')"); wait()
check("session survived the tab rebuild", out().rstrip().endswith("[1] TRUE"))

# Send to R: rows -> data frame, script -> input box (not run)
check("send_to_r accepted", r_bridge.send(app, rows=[{"Taxon": "Bos", "NISP": 1}, {"Taxon": "Ovis", "NISP": 2}], name="data",
                                           code="print(sum(data$NISP))\n", label="test"))
wait()
check("rows arrived as data frame", p.input.get("1.0", "end").strip() == "print(sum(data$NISP))")
check("script waits in the input box, not run", "[1] 3\n" not in out().split("test")[-1])
p.execute(); wait()
check("running the sent script uses the sent data", out().rstrip().endswith("[1] 3"))
# a script file and a csv file
import tempfile
d = tempfile.mkdtemp()
open(os.path.join(d, "a.R"), "w").write("cat('from file\\n')\n")
open(os.path.join(d, "t.csv"), "w").write("u,v\n1,2\n3,4\n")
p.send_to_r(path=os.path.join(d, "a.R"))
check("an .R file goes to the input box", "from file" in p.input.get("1.0", "end"))
p.send_to_r(path=os.path.join(d, "t.csv"), name="tt"); wait()
p.execute("sum(tt$v)"); wait()
check("a csv file is read as a data frame", out().rstrip().endswith("[1] 6"))
p.restart(); p.execute("exists('fit')"); wait()
check("Restart R clears variables", out().rstrip().endswith("[1] FALSE"))
p.execute("Sys.sleep(30)"); time.sleep(1.0); root_w.update()
p.stop(); wait()
p.execute("1+1"); wait()
check("Stop interrupts a long command and the session carries on", out().rstrip().endswith("[1] 2"))
p.close(); root_w.destroy()
print("%d failed" % len(fails)); sys.exit(1 if fails else 0)
