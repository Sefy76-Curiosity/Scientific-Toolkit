"""Ohaus, HORIBA LAQUA and HemoCue HbA1c 501 drivers against fake serial data (no hardware)."""
import importlib.util, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def load(n):
    s = importlib.util.spec_from_file_location(n, ROOT / "plugins/hardware" / f"{n}.py")
    m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m


bad = []


def check(name, ok):
    print(("OK   " if ok else "FAIL ") + name)
    if not ok:
        bad.append(name)


class Port:
    def __init__(self, replies): self.replies, self.sent, self.is_open, self.rts = replies, [], True, False
    def reset_input_buffer(self): pass
    def write(self, b): self.sent.append(b)
    def readline(self): return self.replies.get(self.sent[-1], b"")
    def close(self): self.is_open = False


zoo = load("zooarchaeology_unified_suite")
d = zoo.OhausBalanceDriver("X")
port = Port({b"P\r\n": b"  -12.50 g ?\r\n"})
zoo.serial.Serial = lambda **kw: port
ok, msg = d.connect()
r = d.read()
check("Ohaus: connect on a weight reply", ok)
check("Ohaus: sign, unit and unstable flag", r["value_g"] == -12.5 and r["stable"] is False)
d.tare(); check("Ohaus: tare sends T", port.sent[-1] == b"T\r\n")
port.replies = {b"P\r\n": b"ES\r\n"}
check("Ohaus: error reply gives no value", d.read() is None and not zoo.OhausBalanceDriver("X").connect()[0])

sol = load("solution_chemistry_unified_suite")
h = sol.InstrumentFactory.create_driver("LAQUA Bench", "X")
check("LAQUA Bench uses the documented driver", type(h).__name__ == "HoribaLaquaDriver")
line = "RMD,05,30,13,28,12,2026, ,0,0,1,1,    ,0,  -12.3,  25.0,0,0,0,  7.012"
check("LAQUA: pH and temperature", h.parse(line) == {"pH": 7.012, "Temp_C": 25.0})
ec = "RMD,05,30,13,28,12,2026, ,0,0,1,10,    ,0,0,25.0,0,1,1,12.5"
check("LAQUA: conductivity in uS/cm to dS/m", abs(h.parse(ec)["EC_dS_m"] - 0.0125) < 1e-12)
check("LAQUA: short or out-of-range reply gives nothing invented",
      h.parse("RMD,1,2") == {} and h.parse(line.replace("7.012", "Or")) == {"Temp_C": 25.0})

cl = load("clinical_molecular_diagnostics_suite")
C = cl.HemoCueHbA1cDriver
rec = "1\r\n[Y/M/D] 2026/12/28\r\nTime: 13:05\r\nHbA1c 5.6% 38mmol/mol\r\n\r\nOP1\r\n\r\nP-007\r\n"
data = ("HEMOCUE HbA1c 501\r\nData No.: " + rec + "\x1bd\x03").encode("latin-1")
rows = C.parse(data)
check("HbA1c: one record", len(rows) == 1 and rows[0]["percent"] == "5.6" and rows[0]["mmol_mol"] == "38"
      and rows[0]["time"] == "13:05")
x = C("X"); x.connected = True; x._data = data[:-3]
check("HbA1c: incomplete transfer gives nothing", x.read_all() == [] and "not complete" in x.last_error)
x._data = data
check("HbA1c: complete transfer is read once", len(x.read_all()) == 1 and x.read_all() == [])
try:
    C.parse(b"other device\x1bd\x03"); check("HbA1c: other stream refused", False)
except ValueError:
    check("HbA1c: other stream refused", True)

f = sol.InstrumentFactory.create_driver("F-70 / DS-70", "X")
rmd = "RMD,operator1   ,0000000001,01,1,0,0,  ,2026,12,28,09,00,00,   7.012,0,0,0, 25.0,  -12.3,0,SciToolkit"
check("F-70: pH and temperature from the 22-field reply", f.parse(rmd) == {"Temp_C": 25.0, "pH": 7.012})
ec = rmd.replace(",01,1,0,", ",10,1,0,").replace("   7.012,0,0,", "    12.5,1,1,")
check("F-70: conductivity uS/cm to dS/m", abs(f.parse(ec)["EC_dS_m"] - 0.0125) < 1e-12)
check("F-70: calibration and short replies give nothing",
      f.parse(rmd.replace(",01,1,0,", ",01,1,1,")) == {} and f.parse("RMD,1") == {})
r = cl.ClinicalChemistryResult(timestamp=None, sample_id="s", instrument="i", test_name="t", result_value=1.0)
check("no reference range gives no flag", r.to_dict().get("Flag", "") == "")
import tempfile, os, math
p = os.path.join(tempfile.mkdtemp(), "ddPCR.csv")
open(p, "w").write("Amplitude,Threshold\n" + "100,50\n" * 1 + "10,50\n" * 3)
q = cl.BioRadQX200Parser.parse(p)[0]
check("QX200: copies/uL from 0.85 nL droplets", abs(q.concentration_copies_ul - (-math.log(0.75) / 0.00085)) < 1e-9)
print("ALL OK" if not bad else "SOME FAILED: " + ", ".join(bad))
sys.exit(1 if bad else 0)
