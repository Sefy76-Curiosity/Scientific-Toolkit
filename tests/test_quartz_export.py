"""Exported maps must contain the layers (they used to hold only a title)."""
import os, sys, tempfile
from unittest.mock import MagicMock
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
import plugins.software.quartz_gis_pro as q
p = q.QuartzGISPlugin if hasattr(q, "QuartzGISPlugin") else next(v for v in vars(q).values() if isinstance(v, type) and hasattr(v, "_draw_layers_on"))
s = object.__new__(p)
live = plt.figure().add_subplot(111); live.set_xlim(1, 2); live.set_ylim(3, 4)
s.map_ax = live
s._draw_map = lambda: s.map_ax.plot([1.5], [3.5], "o")
ax = plt.figure().add_subplot(111)
s._draw_layers_on(ax, (1, 2), (3, 4))
ok = len(ax.lines) == 1 and s.map_ax is live and not live.lines and ax.get_xlim() == (1, 2)
print("OK" if ok else "FAIL", "export axis gets the layers")
sys.exit(0 if ok else 1)
