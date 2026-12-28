"""t-plot and Dubinin-Radushkevich on synthetic isotherms with known answers (both materials suites)."""
import os, sys
from datetime import datetime
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hwpanel_helper import load_suite

bad = []
def check(name, ok):
    print("OK  " if ok else "FAIL", name)
    if not ok:
        bad.append(name)

hw = load_suite("materials_characterization_unified_suite")
K = 34.7 / 22414.0
R, T = 8.314e-3, 77.35

p = np.linspace(0.05, 0.8, 60)
t = np.sqrt(13.99 / (np.log10(1 / p) + 0.034))
b = hw.BETIsotherm(datetime.now(), "s", "x", relative_pressure=p, volume_adsorbed_cc_g=100 + 10 * t)
b.t_plot()
check("t-plot micropore volume in cm3 of liquid N2", abs(b.micropore_volume_cc_g - 100 * K) < 1e-6)
check("t-plot external area", abs(b.external_surface_area_m2_g - 154.7) < 1e-6)

E, V0 = 8.0, 200.0
p = np.logspace(-4, np.log10(0.09), 20)
b = hw.BETIsotherm(datetime.now(), "s", "x", relative_pressure=p,
                   volume_adsorbed_cc_g=V0 * np.exp(-(R * T / E) ** 2 * np.log(1 / p) ** 2))
b.dubinin_radushkevich()
check("DR energy recovered", abs(b.dr_characteristic_energy_kJ_mol - E) < 1e-6)
check("DR volume in cm3 of liquid N2", abs(b.dr_micropore_volume_cc_g - V0 * K) < 1e-6)

src = open(os.path.join(os.path.dirname(__file__), "..", "plugins", "software", "materials_science_analysis_suite.py")).read()
check("software t-plot and DR use the same conversion", src.count("34.7 / 22414.0") == 2)
check("software DR energy uses sqrt(ln 10 / D)", "np.sqrt(np.log(10) / (D" in src)
print("ALL OK" if not bad else "SOME FAILED: " + ", ".join(bad))
sys.exit(1 if bad else 0)
