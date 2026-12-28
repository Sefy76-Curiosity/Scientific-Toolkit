"""Audit fixes: GPR filter buttons, literature comparison, add-ons.
Run: xvfb-run -a python tests/test_sw_audit_addons.py"""
import os, sys, struct, tempfile, types, importlib.util
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import tkinter as tk
from tkinter import ttk

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SW = os.path.join(ROOT, "plugins", "software")
AD = os.path.join(ROOT, "plugins", "add-ons")
sys.path[:0] = [ROOT, SW]

fails = []
def check(label, cond):
    print(("ok   " if cond else "FAIL ") + label)
    if not cond:
        fails.append(label)

def load(folder, name):
    spec = importlib.util.spec_from_file_location("audit_" + name, os.path.join(folder, name + ".py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m

tmp = tempfile.mkdtemp()
root = tk.Tk()

def button(window, text):
    todo = [window]
    while todo:
        w = todo.pop()
        todo += w.winfo_children()
        if w.winfo_class() in ("TButton", "Button") and w.cget("text") == text:
            return w

# ---- GPR filter buttons work on rows that only name their source file
g = load(SW, "geophysics_analysis_suite")
app = types.SimpleNamespace(root=root, samples=[], data_hub=None)
suite = g.GeophysicsAnalysisSuite(app)
suite.show_interface()
dzt = bytearray(1024)
struct.pack_into("<4h", dzt, 0, 0x00ff, 1, 32, 16)
struct.pack_into("<f", dzt, 26, 50.0)
struct.pack_into("<h", dzt, 52, 1)
raw = (np.arange(32 * 3).reshape(3, 32) % 17 + 32768).astype("<u2")
p = os.path.join(tmp, "a.dzt")
with open(p, "wb") as f:
    f.write(bytes(dzt) + raw.tobytes())
suite.workflow_state.raw_data = pd.DataFrame({"File_Source": [p]})
for text, key in (("Dewow", "gpr_dewow"), ("Background Remove", "gpr_background"), ("AGC Gain", "gpr_agc")):
    button(suite.window, text).invoke()
    out = suite.workflow_state.processed.get(key)
    check(f"GPR {text} from DZT file (32 samples, shorter than window)",
          out is not None and out[0].shape == (32, 3) and np.isfinite(out[0]).all())
bg = suite.workflow_state.processed.get("gpr_background")
check("GPR background removal leaves zero mean trace", bg is not None and np.allclose(bg[0].mean(axis=1), 0))
suite.window.destroy()

# ---- literature comparison: no built-in values, user CSV import
lit = load(SW, "literature_comparison")
errors = []
for n in ("showwarning", "showerror", "showinfo"):
    setattr(lit.messagebox, n, lambda title, text, **k: errors.append(title))
app = types.SimpleNamespace(root=root, samples=[{"Sample_ID": "S1", "Zr_ppm": "100", "Nb_ppm": 10}])
p = lit.LiteratureComparisonPlugin(app)
check("no reference samples are built in", p.REFERENCE_DATABASE == {})
p.open_literature_comparison_window()
p.sample_combo.current(0)
button(p.window, "🔍 FIND SIMILAR SAMPLES").invoke()
check("search without reference data says so", errors[-1:] == ["No Reference Data"])
csv_path = os.path.join(tmp, "ref.csv")
with open(csv_path, "w") as f:
    f.write("Reference,Sample_ID,Source,DOI,Zr,Nb,Ba\nmy table,A,x,,100,10,\nmy table,B,y,,200,20,\nmy table,C,z,,,,5\n")
lit.filedialog.askopenfilename = lambda **k: csv_path
button(p.window, "📂 Load CSV").invoke()
button(p.window, "🔍 FIND SIMILAR SAMPLES").invoke()
got = {r["sample_id"]: round(r["similarity"]) for r in p.comparison_results}
check(f"CSV matches: identical 100%, doubled 50% (got {got})", got == {"A": 100, "B": 50})
p.window.destroy()

# ---- plot add-ons: draw with partial data, nothing filled in for missing values
rows = [{"Sample_ID": "a", "Zr_ppm": 100, "Nb_ppm": 10, "Cr_ppm": 300, "Ni_ppm": 100, "SiO2_wt": 50,
         "Al2O3_wt": 15, "CaO_wt": 10, "Fe2O3_wt": 11, "MgO_wt": 7, "Na2O_wt": 3, "K2O_wt": 1,
         "Latitude": 33.0, "Longitude": 35.7},
        {"Sample_ID": "b", "Zr_ppm": 200, "Nb_ppm": "", "Ba_ppm": 300},
        {"Sample_ID": "c", "Zr_ppm": 300, "Nb_ppm": 10, "Cr_ppm": 100, "Ni_ppm": 100, "Quartz": 60,
         "Feldspar": 30, "Lithics": 10, "Auto_Classification": None}]
for name in ("ascii_plotter", "pillow_plotter", "matplotlib_plotter", "seaborn_plotter", "ternary_plotter",
             "missingno_plotter", "geopandas_plotter"):
    m = load(AD, name)
    frame = tk.Frame(root)
    try:
        for func in m.PLOT_TYPES.values():
            func(frame, rows)
            func(frame, [])
            func(frame, [{"Sample_ID": "empty"}])
            func(frame, rows)
        check(name + " draws partial / empty data", True)
    except Exception as e:
        check(f"{name} draws partial / empty data ({type(e).__name__}: {e})", False)
    if name == "ascii_plotter":
        text = next(w for w in frame.winfo_children()[0].winfo_children() if isinstance(w, tk.Text)).get("1.0", "end")
        check("ascii: missing Nb is not replaced by 1; maximum is counted", "Total samples: 2" in text
              and "Range: 10.00 - 30.00" in text and text.count("(1)") == 2)
    if name == "matplotlib_plotter":
        check("plotters read <oxide>_wt columns", m._num(rows[0], "SiO2") == 50)
    frame.destroy()

# ---- batch processor: imports through the app, opens from the Advanced menu
bp = load(AD, "batch_processor")
for n in ("showwarning", "showerror", "showinfo"):
    setattr(bp.messagebox, n, lambda title, text, **k: errors.append(title))
d = os.path.join(tmp, "batch")
os.makedirs(d)
with open(os.path.join(d, "x.csv"), "w", encoding="utf-8-sig") as f:
    f.write("Sample_ID,Zr_ppm\nq1,5\nq2,6\n")
got_rows = []
p = bp.BatchProcessorPlugin(types.SimpleNamespace(root=root, import_data_from_plugin=got_rows.extend))
check("batch processor has open_window", callable(getattr(p, "open_window", None)))
p.open_window()
top = root.winfo_children()[-1]
p.selected_dir = d
button(top, "Process Files").invoke()
check("batch processor imports the rows", [r.get("Sample_ID") for r in got_rows] == ["q1", "q2"]
      and errors[-1] == "Batch Processing Complete")

# ---- consoles
data = [{"Sample_ID": "s1", "Zr_ppm": 100.0, "Nb_ppm": "10", "Auto_Classification": "A", "Ho": np.float64(1)},
        {"Sample_ID": "s2", "Zr_ppm": 200.0, "Nb_ppm": "20", "Auto_Classification": "A", "extra (x)": 2.0},
        {"Sample_ID": "s3", "Zr_ppm": 300.0, "Nb_ppm": "30", "Auto_Classification": None, "arr": [1, 2]},
        {"Sample_ID": "s4", "Zr_ppm": 500.0, "Nb_ppm": "", "Auto_Classification": "B", "extra (X)": 3.0},
        {"Sample_ID": "s5", "Zr_ppm": 700.0, "Auto_Classification": "B"}]
hub = types.SimpleNamespace(get_all=lambda: data)
app = types.SimpleNamespace(root=root, data_hub=hub, samples=data, center=None, right=None, left=None,
                            _export_csv=lambda: None)

def console(module, cls):
    m = load(AD, module)
    plugin = getattr(m, cls)(app)
    frame = tk.Frame(root)
    plugin.create_tab(frame)
    return m, plugin

def run(plugin, command):
    plugin.output.config(state="normal")
    plugin.output.delete("1.0", "end")
    plugin.input.delete("1.0", "end")
    plugin.input.insert("1.0", command)
    getattr(plugin, "execute_input", None) and plugin.execute_input() or (
        None if hasattr(plugin, "execute_input") else plugin.execute())
    return plugin.output.get("1.0", "end")

_, p = console("python_console", "PythonConsolePlugin")
check("python console shows expression values", "\n5\n" in run(p, "len(get_samples())"))
check("python console: names visible inside comprehensions",
      "['s4', 's5']" in run(p, "t = 400; [s['Sample_ID'] for s in get_samples() if s['Zr_ppm'] > t]")
      or "['s4', 's5']" in (run(p, "t = 400") and run(p, "[s['Sample_ID'] for s in get_samples() if s['Zr_ppm'] > t]")))
check("python console survives exit()", "SystemExit" in run(p, "raise SystemExit()"))

_, p = console("sql_console", "SQLConsolePlugin")
check("SQL console loads list values and case-duplicate columns", "| s4" in run(p, "SELECT Sample_ID FROM samples"))
check("SQL console shows WITH queries", "| 5" in run(p, "WITH t AS (SELECT COUNT(*) n FROM samples) SELECT n FROM t"))

_, p = console("statistical_console", "StatisticalConsolePlugin")
check("stats: capitalised column names work", "Mean of Zr_ppm: 360" in run(p, "mean Zr_ppm"))
check("stats: numbers stored as text count", "Mean of Nb_ppm: 20 (n=3)" in run(p, "MEAN nb_ppm"))
check("stats: covariance, anova, freq, skew, kurtosis exist", all(
    "Error" not in run(p, c) and "Unknown" not in run(p, c) for c in
    ("covariance Zr_ppm Nb_ppm", "anova Zr_ppm by Auto_Classification", "freq Auto_Classification",
     "skew Zr_ppm", "kurtosis Zr_ppm", "groups Zr_ppm", "quantile Zr_ppm 0.5")))
check("stats: covariance value", "1.00e+03" in run(p, "covariance Zr_ppm Nb_ppm") or
      "1000" in run(p, "covariance Zr_ppm Nb_ppm"))

_, p = console("file_console", "FileConsolePlugin")
p.current_dir = d
check("file console: help() works", "FILE OPERATIONS GUIDE" in run(p, "help()"))
run(p, "zip('all.zip', '*')")
import zipfile
check("file console: zip leaves itself out", "all.zip" not in zipfile.ZipFile(os.path.join(d, "all.zip")).namelist())

# Julia (not installed here): the worker thread and the generated script, with subprocess replaced
jl = load(AD, "julia_console")
seen = {}
def fake_run(cmd, **kw):
    if "--version" not in cmd:
        script = open(cmd[-1], encoding="utf-8").read()
        include = __import__("re").split(r'include\((?:REPL\.softscope, )?raw"', script)
        seen["script"] = script
        seen["data"] = open(include[1].split('"')[0], encoding="utf-8").read()
        seen["code"] = open(include[2].split('"')[0], encoding="utf-8").read()
    return types.SimpleNamespace(returncode=0, stdout="julia 1.x\n" if "--version" in cmd else "RESULT\n", stderr="")
jl.subprocess.run = fake_run
p = jl.JuliaConsolePlugin(app)
p.create_tab(tk.Frame(root))
import time
run(p, "mean(samples_zr)")
end = time.time() + 5
while time.time() < end and "RESULT" not in p.output.get("1.0", "end"):
    root.update(); time.sleep(0.02)
check("julia: output arrives from the worker thread", "RESULT" in p.output.get("1.0", "end"))
check("julia: script includes data by full path and user code, no REPL 'ans'",
      "isnothing(ans)" not in seen.get("script", "ans") and seen.get("code") == "mean(samples_zr)\n")
check("julia: valid names, short aliases, columns from any row",
      "samples_zr = samples_Zr_ppm" in seen["data"] and "samples_extra__x_" in seen["data"])

# universal exporter
ue = load(AD, "universal_exporter")
for n in ("showwarning", "showerror", "showinfo"):
    setattr(ue.messagebox, n, lambda title, text="", **k: errors.append((title, text)))
app.samples = [{"Sample_ID": "a_1", "Latitude": "33", "Longitude": "35", "v": 1.5},
               {"Sample_ID": "b&2", "Latitude": "", "Longitude": "", "v": None, "note": "50%"}]
app.right = types.SimpleNamespace(classification_results=[{"classification": "X", "confidence": 0.9}, None])
p = ue.UniversalExporterPlugin(app)
check("exporter opens from the Advanced menu", callable(getattr(p, "open_window", None)))
p.open_window()
def export(fmt, what="samples"):
    path = os.path.join(tmp, "out_" + what + p._get_extension(fmt))
    ue.filedialog.asksaveasfilename = lambda **k: path
    p.export_var.set(what); p.format_var.set(fmt)
    errors.clear()
    p.do_export()
    ok = bool(errors) and errors[-1][0] == "Success" and os.path.getsize(path) > 0
    if not ok:
        print("   ", fmt, errors)
    if ok:
        p.open_window()
    return path, ok
path, ok = export("csv")
check("exporter CSV with uneven rows", ok and "note" in open(path).readline())
path, ok = export("csv", "classification")
check("exporter: classification results", ok and "a_1,X,0.9" in open(path).read())
path, ok = export("latex")
text = open(path).read() if ok else ""
check("exporter LaTeX escapes and aligns", ok and r"a\_1" in text and r"b\&2" in text and r"50\%" in text)
check("exporter JSON / Excel", export("json")[1] and export("excel")[1])
for fmt, module in (("hdf5", "h5py"), ("netcdf", "netCDF4"), ("pdf", "reportlab")):
    if importlib.util.find_spec(module):
        check("exporter " + fmt, export(fmt)[1])
    else:
        print(f"skip exporter {fmt} ({module} not installed)")
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
area = tk.Frame(root)
canvas = FigureCanvasTkAgg(Figure(), master=area)
canvas.get_tk_widget().pack()
app.center = types.SimpleNamespace(plot_area=area)
for fmt in ("png", "tiff"):
    path, ok = export(fmt, "plot")
    check(f"exporter {fmt} of the current plot (file kept)", ok and os.path.exists(path))

# ---- GeoPlot Pro: column mapping, indices, every non-tectonic plot
import io, contextlib, time
quiet = lambda: contextlib.redirect_stdout(io.StringIO())
with quiet():
    gp = load(AD, "geoplot_pro")
shown = []
gp.messagebox.showerror = lambda *a, **k: shown.append(a)
gp.messagebox.showinfo = lambda *a, **k: None
trace = "La Ce Pr Nd Sm Eu Gd Tb Dy Ho Er Tm Yb Lu Zr Nb Rb Ba Sr Y Th".split()
rows = [{"Sample_ID": f"s{i}", "Lab_ID": "x", "Latitude": 1.0, "Si_ppm": 5, "SiO2_wt": 48 + i, "TiO2_wt": 1.2,
         "Al2O3_wt": 15, "Fe2O3_wt": 11, "MgO_wt": 8 - i * .5, "CaO_wt": 10, "Na2O_wt": 3, "K2O_wt": 1 + i * .1,
         "MnO_wt": .2, "P2O5_wt": .2, **{f"{e}_ppm": 10 + i + j for j, e in enumerate(trace)}} for i in range(5)]
rows.append({"Sample_ID": float("nan")})
win = tk.Toplevel(root)
win.geometry("900x700")
app = types.SimpleNamespace(root=root, samples=rows, data_hub=types.SimpleNamespace(get_all=lambda: rows))
with quiet():
    plotter = gp.UltimatePlotter(win, rows, app)
    plotter.create_ui()
    dialog = gp.GeochemicalMappingDialog(win, plotter.geo_manager, lambda *a: None)
    dialog.destroy()
gm = plotter.geo_manager
check("geoplot auto-detect maps whole column names only",
      gm.major_mappings["SiO2"].get() == "SiO2_wt" and gm.major_mappings["P2O5"].get() == "P2O5_wt"
      and gm.ree_mappings["La"].get() == "La_ppm" and gm.trace_mappings["U"].get() == "")
with quiet():
    df = gm.calculate_all_indices(force=True)
check("geoplot indices and CIPW calculated", "CIPW_Quartz" in df
      and abs(df["Alkali"].iloc[0] - (df["Na2O_wt"].iloc[0] + df["K2O_wt"].iloc[0])) < 1e-6 and 3 < df["Alkali"].iloc[0] < 5)
check("geoplot blank sample stays blank, not zero",
      df[["SiO2_wt", "Alkali", "La_N", "Mg#"]].iloc[-1].isna().all() and df["ASI_Class"].iloc[-1] == "")
broken = []
figs_before = set(matplotlib.pyplot.get_fignums())
for kind in dict.fromkeys(plotter.all_plot_types):
    if kind.startswith(("---", "Tectonic")):
        continue
    shown.clear()
    plotter.plot_type.set(kind)
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        plotter.generate_plot()
        root.update()
    if shown or "Traceback" in out.getvalue():
        broken.append((kind, shown[:1]))
check(f"geoplot draws every non-tectonic plot type {broken}", not broken)
check("geoplot leaves no pyplot figures open", set(matplotlib.pyplot.get_fignums()) <= figs_before)
win.destroy()

# ---- Toolkit AI: plugin install downloads in a thread, UI updated on the Tk thread
with quiet():
    tk_ai = load(AD, "toolkit_ai")
cls = next(o for o in vars(tk_ai).values() if isinstance(o, type) and "_perform_installation" in vars(o))
ai = cls.__new__(cls)
ai.app = types.SimpleNamespace(root=root)
enabled, done, failed = [], [], []
ai._enable_plugin = enabled.append
tk_ai.messagebox.showerror = lambda *a, **k: failed.append(a)
from pathlib import Path
here = os.getcwd()
os.chdir(tmp)
for pid, body in (("good", "x = 1\n"), ("bad", "<html>not found</html>")):
    src = Path(tmp, pid + ".src")
    src.write_text(body)
    ai._perform_installation({"id": pid, "download_url": src.as_uri()}, callback=lambda: done.append(1))
    end = time.time() + 10
    while time.time() < end and not (done if pid == "good" else failed):
        root.update()
        time.sleep(0.02)
os.chdir(here)
check("plugin install saves and enables the file", done == [1] and enabled == ["good"]
      and Path(tmp, "plugins", "add-ons", "good.py").exists())
check("plugin install rejects a non-Python download", failed and not Path(tmp, "plugins", "add-ons", "bad.py").exists())

print(f"\n{len(fails)} failure(s)")
sys.exit(1 if fails else 0)
