"""ERT inversion on a synthetic block: a 10 ohm.m block in 100 ohm.m ground must show up as a low. Skips without pyGIMLi."""
import sys, os, importlib.util
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    import pygimli as pg
    from pygimli import meshtools as mt
    from pygimli.physics import ert
except ImportError:
    print("SKIP: pyGIMLi not installed"); sys.exit(0)
from hwpanel_helper import Check, ROOT
import numpy as np

spec = importlib.util.spec_from_file_location("geophys", ROOT / "plugins" / "software" / "geophysics_analysis_suite.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
check = Check()

scheme = ert.createData(elecs=np.linspace(0, 20, 21), schemeName='dd')
geom = mt.createWorld(start=[-30, 0], end=[50, -30], marker=1) + mt.createRectangle(start=[7, -1], end=[13, -4], marker=2)
for s in scheme.sensors():
    geom.createNode(s)
    geom.createNode([s[0], -0.1])
data = ert.simulate(mt.createMesh(geom, quality=34), scheme=scheme, res=[[1, 100.], [2, 10.]],
                    noiseLevel=1, noiseAbs=1e-6, seed=1, verbose=False)
data['err'] = pg.Vector(data.size(), 0.02)

mgr = mod.ert_manager(data)
mgr.invert(verbose=False)
model = np.asarray(mgr.model, float)
xy = np.array([(c.center().x(), c.center().y()) for c in mgr.paraDomain.cells()])
inside = (xy[:, 0] > 8) & (xy[:, 0] < 12) & (xy[:, 1] > -3.5) & (xy[:, 1] < -1.2)
aside = (xy[:, 0] < 4) & (xy[:, 1] > -3.5)
low, back = np.median(model[inside]), np.median(model[aside])
check(f"model is not the uniform start (range {model.min():.1f}..{model.max():.1f})", np.ptp(model) > 10)
check(f"block is a resistivity low: {low:.1f} vs {back:.1f} ohm.m", inside.any() and low < 0.5 * back)
check(f"background near 100 ohm.m: {back:.1f}", 70 < back < 140)
check(f"data fitted, chi2 = {mgr.inv.chi2():.2f}", mgr.inv.chi2() < 2)
check.finish()
