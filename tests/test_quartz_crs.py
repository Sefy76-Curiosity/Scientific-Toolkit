"""Quartz GIS draws layers in the chosen CRS; the GIS console follows the current table."""
import os, sys, types, importlib.util
root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(root_dir); sys.path.insert(0, root_dir)
try:
    import geopandas as gpd, pyproj, rasterio, numpy as np
except ImportError as e:
    print("SKIP:", e); sys.exit(0)
from matplotlib.figure import Figure
from shapely.geometry import Point

def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m

fails = []
def check(l, c):
    if not c: fails.append(l)
    print(("ok   " if c else "FAIL ") + l)

Q = load("q", "plugins/software/quartz_gis_pro.py")
Q.HAS_CONTEXTILY = False                                   # no tile downloads in a test
p = Q.QuartzGISPlugin(types.SimpleNamespace(root=None, data_hub=None))
p.map_ax = Figure().add_subplot(111); p.map_canvas = types.SimpleNamespace(draw=lambda: None)
p.point_layer = gpd.GeoDataFrame({"Sample_ID": ["a"]}, geometry=[Point(35.2, 31.8)], crs="EPSG:4326")
p.hillshade_layers = {"h": {"data": np.ones((10, 10)), "extent": [35.0, 35.4, 31.6, 32.0]}}
p.layer_order = ["h", "samples"]
want = pyproj.Transformer.from_crs(4326, 32636, always_xy=True).transform(35.2, 31.8)
p.layer_crs = {"display": "EPSG:32636"}; p._draw_map()
got = p.map_ax.collections[-1].get_offsets()[0]
check("points are drawn in UTM 36N", np.allclose(got, want, atol=0.01))
ext = p.map_ax.images[0].get_extent()
check("the hillshade is reprojected to the same coordinates", ext[0] < want[0] < ext[1] and ext[2] < want[1] < ext[3])
check("clicks convert back to longitude/latitude", np.allclose(p._to_lonlat(*want), (35.2, 31.8), atol=1e-6))
check("the layer data itself is unchanged", p.point_layer.geometry.iloc[0].x == 35.2)
p.layer_crs = {"display": "EPSG:4326"}; p._draw_map()
check("back to WGS84", np.allclose(p.map_ax.collections[-1].get_offsets()[0], (35.2, 31.8)))
ok = True
for code in Q.CRSSelector.CRS_LIST.values():
    try: pyproj.CRS.from_user_input(code)
    except Exception: ok = False
check("every CRS in the selector exists", ok)

G = load("g", "plugins/add-ons/gis_console.py")
rows = [{"Sample_ID": "a", "Latitude": "31.8", "Longitude": "35.2"}]
g = G.GISConsolePlugin(types.SimpleNamespace(data_hub=types.SimpleNamespace(get_all=lambda: rows)))
g._create_gdf(); n1 = len(g.gdf)
rows.append({"Sample_ID": "b", "Latitude": "31.9", "Longitude": "35.3"}); g._create_gdf(); n2 = len(g.gdf)
rows.clear(); g._create_gdf()
check("the GIS console table follows the data table", (n1, n2, g.gdf) == (1, 2, None))
print(f"{len(fails)} failed"); sys.exit(1 if fails else 0)
