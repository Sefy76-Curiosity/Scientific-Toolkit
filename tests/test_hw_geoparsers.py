"""File parsers of plugins/hardware/geophysics_unified_suite.py on small spec-conforming samples.
Run: xvfb-run -a python tests/test_hw_geoparsers.py
SAC: ds.iris.edu SAC manual; DZT: readgssi dzt.py; DT1/HD: RGPR readDT1.R; EDI: SEG MT/EMAP 1987."""
import os, sys, struct, tempfile
from datetime import datetime
import numpy as np
import matplotlib
matplotlib.use("Agg")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "plugins", "hardware"))
import geophysics_unified_suite as g

fails = []
def check(label, cond):
    print(("ok   " if cond else "FAIL ") + label)
    if not cond: fails.append(label)
d = tempfile.mkdtemp()
def path(n, content):
    p = os.path.join(d, n)
    with open(p, "wb") as f: f.write(content)
    return p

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
          and (t.station, t.channel, t.network) == ("STA", "BHZ", "XX") and t.latitude == 32.5 and t.longitude is None
          and t.start_time == datetime(2020, 2, 1, 1, 2, 3))
check("SAC truncated rejected", g.SacParser.parse(path("t.sac", raw[:-4])) == [])

try:
    import cymseed3
except ImportError:
    print("skip MiniSEED (cymseed3 not installed)")
else:
    m = cymseed3.MiniSeed(); m.add("FDSN:XX_STA__B_H_Z", 0, 100.0, [1, 2, 3, 4])
    t = g.MiniSEEDParser.parse(path("a.mseed", m.write()))
    check("MiniSEED", len(t) == 1 and list(t[0].data) == [1, 2, 3, 4] and (t[0].station, t[0].channel) == ("STA", "BHZ")
          and t[0].sampling_rate == 100 and t[0].start_time == datetime(1970, 1, 1) and t[0].latitude is None)

# DZT: 2 scans x 4 samples x 2 channels, 16-bit unsigned, 2 header blocks
h = bytearray(2048)
struct.pack_into("<4h", h, 0, 0x00ff, 2, 4, 16); struct.pack_into("<f", h, 26, 50.0); struct.pack_into("<h", h, 52, 2)
r = g.GSSIDZTParser.parse(path("a.dzt", bytes(h) + struct.pack("<16H", *[32768 + v for v in range(16)])))
check("DZT", r is not None and r.data.shape == (2, 4) and list(r.data[1]) == [8, 9, 10, 11] and r.traces == 2
      and r.samples_per_trace == 4 and r.time_window_ns == 50 and r.antenna_frequency_mhz is None)

path("b.HD", b"NUMBER OF TRACES = 2\nNUMBER OF PTS/TRC = 3\nTOTAL TIME WINDOW = 60\nNOMINAL FREQUENCY = 100\n")
r = g.SensorsSoftwareDT1Parser.parse(path("b.DT1", b"".join(bytes(128) + struct.pack("<3h", *v) for v in ((1, 2, 3), (4, 5, 6)))))
check("DT1", r is not None and r.data.shape == (2, 3) and list(r.data[1]) == [4, 5, 6] and r.traces == 2
      and r.time_window_ns == 60 and r.antenna_frequency_mhz == 100)
path("c.hd", b"NUMBER OF TRACES = 1\n")
check("DT1 without PTS/TRC refused, no default", g.SensorsSoftwareDT1Parser.parse(path("c.dt1", bytes(134))) is None)

edi = """>HEAD
  DATAID="SITE1"
  EMPTY=1.0E+32
>=MTSECT
  NFREQ=2
>!**** FREQUENCIES ****!
>FREQ // 2
 10.0 1.0
>ZXYR ROT=NONE // 2
 30.0 1.0E+32
>ZXYI ROT=NONE //2
 40.0 5.0
>=MTSECT
>FREQ //1
 99.0
>END
"""
mt = g.EDIParser.parse(path("a.edi", edi.encode()))
check("EDI", mt is not None and mt.station == "SITE1" and list(mt.frequencies) == [10, 1] and mt.impedance.shape == (2, 2, 2)
      and mt.impedance[0, 0, 1] == 30 + 40j and np.isnan(mt.impedance[1, 0, 1]) and np.isnan(mt.impedance[0, 1, 0])
      and abs(mt.resistivity[0, 0, 1] - 50) < 1e-9 and abs(mt.phase[0, 0, 1] - 53.130102) < 1e-5)

# vendor exports: the documented layouts are read, guessed ones are refused
CG5 = ("/\tCG-5 SURVEY\n/\tOperator: x\nLine\t   0.000S\n"
       " 3.0000000   1.0000000   12.5000   2639.322 0.007    0.2    1.7 -2.33 0.054  60   6 05:57:01     41500.24753    0.0000  2013/09/15\n"
       " 3.0000000   2.0000000   12.6000   2639.400 0.008    0.2    1.7 -2.33 0.054  60   6 05:59:01     41500.24900    0.0000  2013/09/15\n")
STN = ("0   49881.953 49874.396 11:02:08.60 06/01/95    0\n0   49882.000 49874.500 11:02:09.60 06/01/95    0\n")
XYZ = ("Time = 18:19:39\nDate = 08/05/2008\nGrid Number = 3\nNumber of Sensors = 2\nMethod of collection = ZigZag\n"
       "0.125,0.5,0.0\n0.375,0.5,11.5\n")
m = g.BartingtonGrad601Parser.parse(path("g.xyz", XYZ.encode()))
check("Grad601 XYZ: gradient kept (incl. zero), no position", [r.gradient_nt for r in m] == [0.0, 11.5] and m[0].latitude is None
      and m[0].to_dict()["Gradient_nT"] == 0.0)
m = g.GeometricsG858Parser.parse(path("g.stn", STN.encode()))
check("G-858 .stn: two readings, no position", [r.total_field_nt for r in m] == [49881.953, 49882.0] and m[0].latitude is None)
m = g.ScintrexCGParser.parse(path("s.txt", CG5.encode()))
check("CG-5: documented columns", [r.raw_reading for r in m] == [2639.322, 2639.4] and m[0].latitude is None and m[0].elevation_m == 12.5)
for parser, text in ((g.BartingtonGrad601Parser, b"id,grad\n1,2\n"), (g.GeometricsG858Parser, b"1 48000.5\n"),
                     (g.ScintrexCGParser, b"Line Station\nS1 1 2 3 4 5\n")):
    try: parser.parse(path("bad.txt", text)); ok = False
    except ValueError: ok = True
    check(f"{parser.__name__}: guessed layout refused", ok)

# the plots accept what the parsers return
import tkinter as tk
from matplotlib.figure import Figure
from types import SimpleNamespace as NS
root = tk.Tk(); root.withdraw()
for name, meth, obj, pre in (("GPR", g.WaveMethodsTab.update_gpr_display, r, "gpr"),
                             ("MT", g.ElectricalMethodsTab.update_mt_display, mt, "mt")):
    ax = Figure().add_subplot(111)
    tab = NS(**{pre + "_ax": ax, pre + "_canvas": NS(draw=ax.figure.canvas.draw), pre + "_info": tk.Label(root)})
    try:
        meth(tab, obj); ok = True
    except Exception as e:
        print(e); ok = False
    check(name + " plot", ok and (len(ax.images) == 1 if name == "GPR" else len(ax.lines) == 2))
root.destroy()
print(f"{len(fails)} failures")
sys.exit(1 if fails else 0)
