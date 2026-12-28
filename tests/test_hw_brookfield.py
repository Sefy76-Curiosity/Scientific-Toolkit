"""DV-III+ driver against a fake port that answers as Appendix G of manual M/98-211 describes."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from hwpanel_helper import make_panel, Check
import tkinter as tk

check = Check()
r = tk.Tk()
p, mod, hub, opened = make_panel("materials_characterization_unified_suite", "materials", r)


class Fake:
    def __init__(self, replies): self.replies, self.sent, self.closed = replies, [], False
    def write(self, b): self.sent.append(b.decode()); self.last = b.decode()[0]
    def read_until(self, term): return self.replies[self.last].encode()
    def close(self): self.closed = True


# zero 0x0400 = 10.24, reading 0x17A0 = 60.48 -> torque 50.24 %; 0x1388 = 5000 -> 25 C
port = Fake({"E": "E01\r", "I": "IDV3+RV41\r", "Z": "Z040009\r", "V": "V03\r", "R": "R17A0138803\r"})
d = mod.BrookfieldDV3Plus(port)
check("identified as RV", d.connect() == "RV")
m = d.measure(10, 18, sleep=lambda s: None)
check("manual's example: 10 RPM is V003E8", "V003E8\r" in port.sent)
check("motor stopped afterwards", port.sent[-1] == "V00000\r")
check("torque has the zero offset removed", abs(m["torque_pct"] - 50.24) < 1e-9)
check("temperature (tval-4000)/40", m["temperature_c"] == 25.0)
# TK 1 * SMC 3.2 * 10000 / 10 RPM = 3200 cP full scale
check("viscosity", abs(m["viscosity_Pa_s"] - 3.2 * 0.5024) < 1e-9)
check("shear rate SRC*RPM", abs(m["shear_rate_s"] - 13.2) < 1e-9)
port.replies["R"] = "R040013880 3\r".replace(" ", "")
try:
    d.measure(10, 18, sleep=lambda s: None); check("zero torque refused", False)
except RuntimeError:
    check("zero torque refused", port.sent[-1] == "V00000\r")
try:
    d.measure(300, 18); check("speed out of range refused", False)
except ValueError:
    check("speed out of range refused", True)
plug = p._plug()
port.replies["R"] = "R17A0138803\r"
mod.time.sleep, real = (lambda s: None), mod.time.sleep
data = plug._hw_read_from_driver("Rheology", d, "s1", 1, "10", "18")
mod.time.sleep = real
row = data.to_dict()
check("suite record", row["Viscosity_Pa_s"].startswith("1.607") and "RV" in row["Instrument"])
r.destroy()
check.finish()
