"""IGRF comes from ppigrf (IGRF-14); a date outside it must raise, not return a near-zero field."""
import importlib.util, sys
from datetime import datetime
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
spec = importlib.util.spec_from_file_location("geo", root / "plugins/software/geophysics_analysis_suite.py")
geo = importlib.util.module_from_spec(spec)
sys.modules["geo"] = geo
spec.loader.exec_module(geo)

fails = 0
def check(name, ok):
    global fails
    print(("ok   " if ok else "FAIL ") + name)
    fails += not ok

d, i, f = geo.igrf_field(32, 35, 0, datetime(2026, 12, 28))
check("field at 32N 35E is about 45 300 nT", 45000 < f < 45700)
check("inclination is positive (down) and about 48 deg", 45 < i < 52)
check("declination is a few degrees east", 3 < d < 7)
try:
    geo.igrf_field(32, 35, 0, datetime(2035, 1, 1))
    check("date outside IGRF-14 raises", False)
except ValueError:
    check("date outside IGRF-14 raises", True)
sys.exit(1 if fails else 0)
