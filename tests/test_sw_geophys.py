"""Geophysics suite (parsers, processing, ERT/environment tabs) and Ague Hg indices.
Run: xvfb-run -a python tests/test_sw_geophys.py"""
import os, sys, struct, tempfile, importlib.util
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import tkinter as tk
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "plugins", "software"))
import geophysics_analysis_suite as g
import ague_hg_mobility as hg

fails = []
def check(label, cond):
    print(("ok   " if cond else "FAIL ") + label)
    if not cond: fails.append(label)
d = tempfile.mkdtemp()
def path(n, content):
    p = os.path.join(d, n)
    with open(p, "wb") as f: f.write(content)
    return p

# SAC, both byte orders
for bo in "<>":
    fl = [-12345.0] * 70; it = [-12345] * 40
    fl[0] = 0.01; fl[5] = 0.0; fl[31] = 32.5
    it[:6] = [2020, 32, 1, 2, 3, 0]; it[6] = 6; it[9] = 4; it[15] = 1; it[35] = 1
    chars = bytearray(b"-12345  " * 24)
    chars[0:8] = b"STA     "; chars[160:168] = b"BHZ     "; chars[168:176] = b"XX      "
    raw = struct.pack(bo + "70f", *fl) + struct.pack(bo + "40i", *it) + bytes(chars) + struct.pack(bo + "4f", 1.5, -2, 3, 4)
    t = g.SacParser.parse(path("a.sac", raw))
    t = t[0] if t else None
    check(f"SAC {bo}", t is not None and list(t.data) == [1.5, -2, 3, 4] and abs(t.sampling_rate - 100) < 1e-3
          and (t.station, t.channel, t.network) == ("STA", "BHZ", "XX") and t.longitude is None
          and t.start_time.month == 2)
check("SAC truncated rejected", g.SacParser.parse(path("t.sac", raw[:-4])) == [])

try:
    import cymseed3
    m = cymseed3.MiniSeed(); m.add("FDSN:XX_STA__B_H_Z", 0, 100.0, [1, 2, 3, 4])
    t = g.MiniSEEDParser.parse(path("a.mseed", m.write()))
    check("MiniSEED", len(t) == 1 and list(t[0].data) == [1, 2, 3, 4] and t[0].channel == "BHZ")
except ImportError:
    print("skip MiniSEED (cymseed3 not installed)")

# DZT: 2 traces x 4 samples, 16-bit unsigned
h = bytearray(1024)
struct.pack_into("<4h", h, 0, 0x00ff, 1, 4, 16); struct.pack_into("<f", h, 26, 50.0); struct.pack_into("<h", h, 52, 1)
r = g.GSSIDZTParser.parse(path("a.dzt", bytes(h) + struct.pack("<8H", *[32768 + v for v in range(8)])))
check("DZT", r is not None and r.data.shape == (4, 2) and list(r.data[:, 1]) == [4, 5, 6, 7] and r.time_window_ns == 50)

path("b.HD", b"NUMBER OF TRACES = 2\nNUMBER OF PTS/TRC = 3\nTOTAL TIME WINDOW = 60\nNOMINAL FREQUENCY = 100\n")
r = g.SensorsSoftwareDT1Parser.parse(path("b.DT1", b"".join(bytes(128) + struct.pack("<3h", *v) for v in ((1, 2, 3), (4, 5, 6)))))
check("DT1", r is not None and r.data.shape == (3, 2) and list(r.data[:, 1]) == [4, 5, 6])

edi = """>HEAD
  DATAID="SITE1"
  EMPTY=1.0E+32
>=MTSECT
  NFREQ=2
>FREQ //2
 10.0 1.0
>ZROT //2
 0 0
>ZXYR ROT=ZROT //2
 30.0 1.0E+32
>ZXYI ROT=ZROT //2
 40.0 5.0
>END
"""
r = g.EDIParser.parse(path("a.edi", edi.encode()))
check("EDI", r is not None and r.station == "SITE1" and r.impedance.shape == (2, 2, 2) and r.impedance[0, 0, 1] == 30 + 40j
      and np.isnan(r.impedance[1, 0, 1]) and abs(r.resistivity[0, 0, 1] - 50) < 1e-9 and np.isnan(r.impedance[0, 0, 0]))

# array factors against K = 2 pi / (1/AM - 1/BM - 1/AN + 1/BN)
def K(A, B, M, N):
    inv = lambda p, q: 0 if p is None or q is None else 1 / abs(p - q)
    return 2 * np.pi / (inv(A, M) - inv(B, M) - inv(A, N) + inv(B, N))
E, a, n = g.ERTProcessor, 2.0, 3
check("Wenner", np.isclose(E.geometry_wenner(a), K(0, 3*a, a, 2*a)))
check("Schlumberger", np.isclose(E.geometry_schlumberger(a, n), K(0, (2*n+1)*a, n*a, (n+1)*a)))
check("dipole-dipole", np.isclose(E.geometry_dipole_dipole(a, n), abs(K(a, 0, (n+1)*a, (n+2)*a))))
check("pole-pole", np.isclose(E.geometry_pole_pole(a), K(0, None, a, None)))
check("pole-dipole", np.isclose(E.geometry_pole_dipole(a, n), K(0, None, n*a, (n+1)*a)))
G = g.GravityProcessor
check("free-air / Bouguer", np.isclose(G.free_air(100), 30.86) and np.isclose(G.bouguer(100, 1.0), -4.193))

S = g.SeismicProcessor
# spiking deconvolution of a minimum-phase wavelet returns the spike
x = np.zeros(200); x[20] = 1; x[21] = -0.5
y = S.deconvolution(x, 0.001, 0.03, prewhiten=0.0)
check("deconvolution", abs(y[20] - 1) < 1e-6 and np.abs(np.delete(y, 20)).max() < 1e-3)

dt, dx, v0 = 0.004, 50.0, 2000.0
cdp = np.zeros((300, 24))
for i in range(24):
    cdp[int(round(np.hypot(0.6, i * dx / v0) / dt)), i] = 1
t, vel, sem = S.velocity_analysis(cdp, dt, dx, 1500, 3000, 31)
check("velocity analysis", abs(vel[np.argmax(sem[150])] - v0) <= 50 and sem[150].max() > 0.75)

# Stolt: zero-offset diffraction collapses to the apex
dtn, dxm, v = 0.5, 0.05, 0.1
T, X = np.arange(256) * dtn, (np.arange(101) - 50) * dxm
hyp = np.hypot(40.0, 2 * X / v)
arg = (np.pi * 0.2 * (T[:, None] - hyp[None, :])) ** 2
mig = g.GPRProcessor.stolt_migration((1 - 2 * arg) * np.exp(-arg), dtn, dxm, v)
it, ix = np.unravel_index(np.argmax(np.abs(mig)), mig.shape)
energy = mig[it - 4:it + 5] ** 2
check("Stolt apex", abs(T[it] - 40) <= 1 and ix == 50 and energy[:, 45:56].sum() / energy.sum() > 0.8)

# tabs
root = tk.Tk(); root.withdraw()
class App: pass
app = App(); app.root = root
suite = g.GeophysicsAnalysisSuite(app)
suite.show_interface(); root.update()
HDR = "".join(f"#data_{e}_{w}_col= {2 + 2 * i + j}\n" for i, e in enumerate("abmn") for j, w in enumerate(("cable", "elec")))
el = "".join(f"001,{i:02d} {i*2.0} 0 0 0 {i:03d}\n" for i in range(1, 6))
# columns as declared: id, a, b, m, n, apparent resistivity (10), V/I (11), std (12)
p = path("a.data", (f"#elec_start\n! Cbl# El# x y z terr num\n{el}#elec_end\n{HDR}#data_res_col= 011\n#data_std_res_col= 012\n"
                    "#data_start\n! comment\n000001 001,01 001,04 001,02 001,03 +999.0 +10.0 +0.1\n#data_end\n").encode())
r = E.load(p)
# electrodes at x = 2,4,6,8: A=2 B=8 M=4 N=6 is Wenner a=2, K = 4 pi
check("ERTLab declared columns", np.allclose(r[4], 10 * 4 * np.pi) and np.allclose(r[5], 1.0)
      and [list(q) for q in r[:4]] == [[1], [4], [2], [3]] and r[7] == "ERTLab")
def refused(fn, *a):
    try:
        fn(*a); return ""
    except ValueError as e:
        return str(e)
check("ERTLab without column declarations refused",
      "declare" in refused(E.load, path("b.data", f"#elec_start\n{el}#elec_end\n#data_start\n#data_end\n".encode())))
# IRIS Prosys CSV, column names as in ResIPy / pyGIMLi
sy = path("s.csv", b"El-array,xA (m),xB (m),xM (m),xN (m),Rho (Ohm.m),Dev. Rho (%),VMN (mV),IAB (mA)\n"
                   b"Mixed,0.00,3.00,1.00,2.00,18.43,5.68,41.906,122.950\n")
r = E.load(sy)
check("Syscal Prosys CSV", np.allclose(r[4], 18.43) and np.allclose(r[5], 5.68) and r[0][0] == 1 and r[1][0] == 4
      and r[6][4] == (3.0, 0.0, 0.0))
r = E.load(path("t.txt", b"El-array\tSpa.1\tSpa.2\tSpa.3\tSpa.4\tIn\tVp\tDev.\nWenner\t0\t3\t1\t2\t100\t50\t0.5\n"))
check("Syscal Spa columns, rho from V/I", np.allclose(r[4], 2 * np.pi * 1 * 0.5))
check("Syscal binary refused", "export" in refused(E.load, path("x.bin", b"\0" * 64)))
pos = E.electrode_positions(p)
check("ERT positions / spacing", pos[2] == (4.0, 0, 0) and suite._estimate_spacing(pos) == 2.0)
data = {'a': np.array([1]), 'b': np.array([4]), 'm': np.array([2]), 'n': np.array([3]), 'positions': pos}
sensors, _ = suite._ert_electrodes(data)
check("ERT inversion uses file positions", [s[0] for s in sensors] == [2, 4, 6, 8])
suite.ert_spacing.set("7")
sensors, note = suite._ert_electrodes(dict(data, positions={}))
check("ERT inversion uses spacing entry without positions", [s[0] for s in sensors] == [0, 7, 14, 21] and "7.0 m" in note)

suite.workflow_state.raw_data = pd.DataFrame({'pressure': [900.0, 950.0], 'elevation': [1000.0, 0.0], 'temperature': [15.0, 15.0]})
suite._env_pressure()
c = suite.workflow_state.processed['pressure_corrected']
check("sea-level pressure", c is not None and abs(c[0] - 900 * np.exp(9.80665 * 1000 / (287.047 * 288.15))) < 1e-6 and c[1] == 950)
suite.env_ax.clear()
suite.workflow_state.raw_data = pd.DataFrame({'pressure': [900.0]})
suite._env_pressure()
check("pressure without elevation refused", "needs" in suite.env_ax.texts[0].get_text())

# Euler on the modelling tab: point pole 20 m deep (SI=1 field 1/r)
xx, yy = np.meshgrid(np.linspace(-100, 100, 41), np.linspace(-100, 100, 41))
f = 1000 / np.sqrt((xx - 10) ** 2 + (yy + 20) ** 2 + 20 ** 2)
suite.workflow_state.raw_data = pd.DataFrame({'x': xx.ravel(), 'y': yy.ravel(), 'mag': f.ravel()})
suite.si_var.set(1); suite.euler_window.set(10)
suite._run_euler()
sol = suite.workflow_state.processed.get('euler_solutions') or []
if sol:
    r = np.array([[s['x'], s['y'], s['z']] for s in sol])
    near = r[np.hypot(r[:, 0] - 10, r[:, 1] + 20) < 15]
    med = np.median(near, axis=0) if len(near) else None
    check(f"modelling Euler {med}", med is not None and np.allclose(med, [10, -20, 20], atol=4))
else:
    check("modelling Euler has solutions: " + suite.euler_status.get(1.0, tk.END), False)

# instrument files
cg5 = ("/\tCG-5 SURVEY\n/\tOperator: x\nLine\t   0.000S\n/------LINE-----STATION-----ALT.------GRAV.---SD.--TILTX\n"
       " 3.0000000   1.0000000   12.5000   2639.322 0.007    0.2    1.7 -2.33 0.054  60   6 05:57:01     41500.24753    0.0000  2013/09/15\n")
r = g.ScintrexCGParser.parse(path("cg5.txt", cg5.encode()))
check("CG-5 columns", len(r) == 1 and (r[0].station, r[0].raw_reading, r[0].standard_deviation, r[0].elevation_m) == ("1", 2639.322, 0.007, 12.5)
      and r[0].latitude is None and r[0].timestamp.year == 2013)
cols = "Station Date Time CorrGrav Line StdDev StdErr RawGrav X Y SensorTemp TideCorr TiltCorr TempCorr DriftCorr MeasurDur InstrHeight LatUser LonUser ElevUser".split()
vals = "RM1 2017-04-17 15:30:55 2066.1898 1 0.0128 0.0012 2058.5220 0.9 1.5 43.2 -0.04 0.0 5.4 2.3 120 0.000 39.97 -105.06 1577.00".split()
r = g.ScintrexCGParser.parse(path("cg6.dat", ("/\tCG-6 Survey\n/" + "\t".join(cols) + "\n" + "\t".join(vals) + "\n").encode()))
check("CG-6 columns by name", len(r) == 1 and (r[0].station, r[0].raw_reading, r[0].latitude, r[0].elevation_m) == ("RM1", 2066.1898, 39.97, 1577.0))
check("unknown gravity file refused", refused(g.ScintrexCGParser.parse, path("u.txt", b"Line Station\nS1 1 2 3 4 5\n")) != "")
# G-858 example lines from the MagMapper manual
stn = b"3         26.00         0.00 11:02:08.70 06/01/95        168    13      0   5\n0   49881.953 49874.396 11:02:08.60 06/01/95    0\n"
r = g.GeometricsG858Parser.parse(path("m.stn", stn))
check("G-858 only TYPE 0 readings", len(r) == 1 and r[0].total_field_nt == 49881.953 and r[0].sensor2_nt == 49874.396 and r[0].timestamp.year == 1995)
xyz = b"Time = 18:19:39\nDate = 08/05/2008\nGrid Number = 3\nNumber of Sensors = 2\nMethod of collection = ZigZag\nMean = 0.0\n0.125,0.5,1.32\n0.375,0.5,1.22\n"
r = g.BartingtonGrad601Parser.parse(path("g.dat", xyz))
check("Grad601 XYZ", [(m.grid_x_m, m.gradient_nt, m.total_field_nt) for m in r] == [(0.125, 1.32, None), (0.375, 1.22, None)]
      and r[0].to_dict()['Gradient_nT'] == 1.32)
check("Grad601 guessed CSV refused", "XYZ" in refused(g.BartingtonGrad601Parser.parse, path("z.csv", b"id,grad\n1,2\n")))

# buttons: seismic velocity analysis and deconvolution, GPR migration
def button(text):
    todo = [suite.window]
    while todo:
        w = todo.pop()
        todo += w.winfo_children()
        if w.winfo_class() == "TButton" and w.cget("text") == text:
            return w
def sac(name, trace, dt):
    fl = [-12345.0] * 70; it = [-12345] * 40
    fl[0] = dt; fl[5] = 0.0; it[6] = 6; it[9] = len(trace); it[15] = 1; it[35] = 1
    return path(name, struct.pack("<70f", *fl) + struct.pack("<40i", *it) + b"-12345  " * 24
                + np.asarray(trace, "<f4").tobytes())
files = [sac(f"c{i}.sac", cdp[:, i], dt) for i in range(24)]
suite.workflow_state.raw_data = pd.DataFrame({'File_Source': files})
button("Semblance").invoke()
check("semblance refuses without offsets", "offset" in suite.seis_status.get(1.0, tk.END))
suite.va_x0.set("0"); suite.va_dx.set(str(dx)); suite.va_vmin.set("1500"); suite.va_vmax.set("3000")
button("Semblance").invoke()
res = suite.workflow_state.processed['semblance']
check("semblance button", abs(res['velocity'][np.argmax(res['semblance'][150])] - v0) <= 50)
suite.decon_white.set("0"); suite.decon_len.set("0.12")
suite.workflow_state.raw_data = pd.DataFrame({'File_Source': [sac("d.sac", x, 0.004)]})
button("Deconvolve").invoke()
check("deconvolve button", abs(suite.workflow_state.processed['seismic_decon'][0][20] - 1) < 1e-4)
dzt = bytearray(1024)
struct.pack_into("<4h", dzt, 0, 0x00ff, 1, 256, 16); struct.pack_into("<f", dzt, 26, 128.0); struct.pack_into("<h", dzt, 52, 1)
amp = ((1 - 2 * arg) * np.exp(-arg) * 10000 + 32768).astype("<u2")
suite.workflow_state.raw_data = pd.DataFrame({'File_Source': [path("h.dzt", bytes(dzt) + amp.T.tobytes())]})
suite.gpr_dx.set(str(dxm)); suite.gpr_velocity.set(str(v))
for text in ("Stolt F-K Migration", "Kirchhoff Migration"):
    suite.workflow_state.processed.pop('gpr_migrated', None)
    button(text).invoke()
    out = suite.workflow_state.processed.get('gpr_migrated')
    peak = np.unravel_index(np.argmax(np.abs(out[0])), out[0].shape) if out else (0, 0)
    check(f"{text} button from DZT file", out is not None and abs(T[peak[0]] - 40) <= 1.5 and peak[1] == 50)

# threads: processing callbacks run on the Tk thread
import threading
seen = []
real = suite._say
suite._say = lambda w, t: (seen.append(threading.current_thread() is threading.main_thread()), real(w, t))
suite.workflow_state.processed['ert_raw'] = {'a': np.array([1, 2]), 'b': np.array([4, 5]), 'm': np.array([2, 3]),
    'n': np.array([3, 4]), 'rhoa': np.array([100.0, 100.0]), 'err': np.array([2.0, 2.0]), 'positions': {}}
def wait(done, seconds):
    end = time.time() + seconds
    while time.time() < end and not done():
        root.update(); time.sleep(0.05)
    return done()
import time
errors = []
root.report_callback_exception = lambda *e: errors.append(e)
status = lambda wid: wid.get(1.0, tk.END)
suite._ert_invert()
check("ERT inversion ends with a message", wait(lambda: status(suite.ert_status)[0] in "✅❌", 120))
check("ERT widgets written from the main thread only", seen and all(seen))
suite._say = real

# joint inversion: really runs SimPEG (engines/joint_ert_gravity.py)
if importlib.util.find_spec("simpeg") is None:
    check("SimPEG is installed for the joint inversion test", False)
else:
    sys.path.insert(0, os.path.join(ROOT, "engines"))
    import joint_ert_gravity as J
    from simpeg import maps
    from simpeg.electromagnetics.static import resistivity as dc
    els = np.arange(24.0)
    abmn = [[i, i+1, i+1+k, i+2+k] for k in range(1, 9) for i in range(24) if i+2+k < 24]
    fine = J.make_mesh(np.arange(0, 23.01, 0.5))[0]
    c = fine.cell_centers
    sig = np.where((c[:, 0] > 9) & (c[:, 0] < 15) & (c[:, 1] < -1.5) & (c[:, 1] > -4.5), 0.1, 0.01)
    at = lambda i: np.c_[els[i], np.zeros(np.size(i))]
    survey = dc.Survey([dc.sources.Dipole([dc.receivers.Dipole(at(m), at(k), data_type="apparent_resistivity")],
                                          at(a_)[0], at(b)[0]) for a_, b, m, k in abmn])
    survey.set_geometric_factor()
    rhoa = dc.Simulation2DNodal(fine, survey=survey, sigmaMap=maps.IdentityMap(nP=fine.n_cells), nky=11).dpred(sig)
    rng = np.random.default_rng(1)
    rhoa = rhoa * (1 + 0.02 * rng.standard_normal(len(rhoa)))
    # gravity of the same block by direct summation of 2D line elements (not SimPEG)
    st = np.arange(0, 23.5, 1.0)
    xs, zs = np.linspace(9, 15, 601), np.linspace(1.5, 4.5, 301)
    X, Z = np.meshgrid((xs[:-1] + xs[1:]) / 2, (zs[:-1] + zs[1:]) / 2)
    grav = np.array([(2 * 6.6743e-11 * 500 * Z / ((X - x0) ** 2 + Z ** 2)).sum() for x0 in st]) * 0.01 * 0.01 * 1e5
    grav += rng.normal(0, 0.002, len(st))
    positions = {i + 1: (float(i), 0.0, 0.0) for i in range(24)}
    a_, b, m, k = (np.array([q[j] + 1 for q in abmn]) for j in range(4))
    suite.workflow_state.processed['ert_raw'] = {'a': a_, 'b': b, 'm': m, 'n': k, 'rhoa': rhoa,
                                                 'err': np.full(len(rhoa), 2.0), 'positions': positions}
    suite.workflow_state.raw_data = pd.DataFrame({'x_m': st, 'bouguer_mgal': grav, 'error_mgal': 0.002})
    def joint(coupling):
        suite.workflow_state.models.pop('joint_ert_gravity', None)
        suite.coupling_var.set(coupling); suite.joint_status.delete(1.0, tk.END)
        button("🔄 Run Joint Inversion").invoke()
        wait(lambda: status(suite.joint_status)[0] in "✓⚠❌", 600)
        r = suite.workflow_state.models.get('joint_ert_gravity')
        if r is None:
            print(status(suite.joint_status)); return None
        x, z, rho, d = (np.array(r[q]) for q in ('x', 'z', 'resistivity', 'density_g_cm3'))
        inside = (x > 9) & (x < 15) & (z < -1.5) & (z > -4.5)
        out = dict(r, rho_ratio=np.median(rho[~inside]) / np.median(rho[inside]), corr=np.corrcoef(inside, d)[0, 1],
                   depth=-z[np.argmax(d)])
        print({q: round(float(out[q]), 4) for q in ('ert_chi2', 'gravity_chi2', 'cross_gradient', 'rho_ratio', 'corr', 'depth')})
        return out
    free, tied = joint(0.01), joint(1.0)
    check("joint inversion fits both data sets", tied is not None and tied['ert_chi2'] <= 1.5 and tied['gravity_chi2'] <= 1.5)
    check("joint inversion recovers the conductive block", tied is not None and tied['rho_ratio'] > 3)
    check("cross-gradient coupling lowers the cross-gradient and moves dense cells into the block",
          free is not None and tied is not None and tied['cross_gradient'] < 0.5 * free['cross_gradient']
          and tied['corr'] > free['corr'] and 1.5 <= tied['depth'] <= 4.5)

# Ague Hg
p = hg.AgueHgMobilityPlugin(app)
p.df = pd.DataFrame({'Hg_Total': [100.0]})
check("Hg formulas", p.MOBILITY_INDICES["Mobility Factor (MF)"]["standard"].startswith("Kabala"))
class Var:
    def __init__(self, v): self.v = v
    def get(self): return self.v
app.samples = [{'Sample_ID': 'S1', 'a': 5.0, 'b': 10.0, 'c': 40.0, 'd': 25.0, 'e': 20.0}]
p.column_mappings = {k: Var(c) for k, c in zip(p.GBT_FRACTIONS, "abcde")}
p._apply_blank_correction_and_units = lambda v: v
p._log_message = lambda m: None
p.window = type("W", (), {"after": lambda self, *a: None})()
p._process_data()
check("RAC = MF = (F0+F1)/total", abs(p.df['RAC_%'][0] - 15) < 1e-9 and abs(p.df['MF_%'][0] - 15) < 1e-9)

check("no exception in any Tk callback", not errors)
root.destroy()
print(f"{len(fails)} failures")
sys.exit(1 if fails else 0)
