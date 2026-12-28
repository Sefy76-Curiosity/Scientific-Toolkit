"""Import File reads a Bluehill-style CSV (header row, units row) and a header with units in brackets."""
import sys, tempfile, os
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from hwpanel_helper import make_panel, Check
import tkinter as tk
from tkinter import messagebox
messagebox.showerror = messagebox.showwarning = lambda *a, **k: None
check = Check()
r = tk.Tk()
p, mod, hub, opened = make_panel("materials_characterization_unified_suite", "materials", r)
d = tempfile.mkdtemp()

def load(name, header):
    f = os.path.join(d, name)
    rows = [f'"{i*0.1:.1f}","{i*0.05:.3f}","{i*2.0:.1f}","{i*0.1:.2f}","{i*0.001:.4f}","{i*0.01:.2f}"' for i in range(100)]
    open(f, "w").write("\n".join(header + rows))
    p._item = None
    p.category_var.set("Mechanical Testing"); p._on_category(); p.file_path = f; p.load_file()
    return p._item

a = load("a.csv", ['"Bluehill Universal"', '"Specimen label"', '"Time","Extension","Load","Tensile stress","Strain","Tensile strain"', '"s","mm","N","MPa","","%"'])
check("units row: read", a is not None and a.test_type == "Tensile")
check("stress taken from the file, not from default dimensions", a is not None and abs(a.stress_MPa[-1] - 9.9) < 1e-9)
check("percent strain column used", a is not None and abs(a.strain_pct[-1] - 0.99) < 1e-9)
b = load("b.csv", ['"Time (s)","Extension (mm)","Load (N)","Compressive stress (MPa)","x","Compressive strain (%)"'])
check("units in the header: read, compression", b is not None and b.test_type == "Compression" and b.uts_MPa > 9)
c = load("c.csv", ['"Time (s)","Extension (mm)","Load (N)","Tensile stress (psi)","x","Tensile strain (%)"'])
check("unknown stress unit is refused", c is None)
d_ = load("d.csv", ['"Angular frequency (rad/s)","Storage modulus (Pa)","Loss modulus (Pa)","Stress (kPa)","Strain (%)","x"'])
check("oscillatory rheology is not read as a tensile test", not isinstance(d_, mod.MechanicalTestData))
r.destroy()
check.finish()
