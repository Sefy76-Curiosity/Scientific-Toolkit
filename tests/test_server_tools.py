"""Server Mode: the Analysis tools routes (tools that run on the Toolkit computer for the phone)."""
import os, sys, types, tempfile, threading, importlib.util
from pathlib import Path
root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(root_dir); sys.path.insert(0, root_dir)
try:
    import fastapi, uvicorn, httpx
except ImportError as e:
    print("SKIP:", e); sys.exit(0)
import tkinter as tk
from fastapi.testclient import TestClient
spec = importlib.util.spec_from_file_location("sm", "plugins/add-ons/server_mode.py")
sm = importlib.util.module_from_spec(spec); spec.loader.exec_module(sm)
from engines import phone_tools as T

fails = []
def check(l, c):
    if not c: fails.append(l)
    print(("ok   " if c else "FAIL ") + l)

def loc(l, **k):
    d = dict(locus=l, locus_alt="", plan_image=f"p{l}.jpg", photo_image=f"f{l}.jpg", area="A", square="B1", phase="2", locus_type="SOIL",
             loci_above="", loci_below="", cut_by="", cuts_into="", adjoins="", unit="U1", date_opening="2025-07-01",
             date_closing="2025-07-10", upper_level="70.1", lower_level="69.5", locus_description="d")
    d.update(k); return d

def table(L):
    rows = []
    for l in L:
        for i in range(2):
            r = dict(l); r.update(basket=f"{l['locus']}0{i}", basket_date="2025-08-01" if l["locus"] == "8" else "2025-07-05",
                                  basket_type="Pottery" if i == 0 else "Bone", sherd_no="5" if i == 0 else "", sifted="yes"); rows.append(r)
    return rows

L = [loc("1", loci_below="2,3,4", phase="3"), loc("2", loci_above="1", loci_below="4", phase="3"), loc("3", loci_above="1", loci_below="4"),
     loc("4", loci_above="2,3", loci_below="6", cuts_into="5"), loc("5", cut_by="4"), loc("6", loci_above="4", phase="1"),
     loc("7", loci_above="1", loci_below="4", phase="1"), loc("8", phase="1"), loc("9", loci_above="99")]
rows = table(L)


class Hub:
    def __init__(self, rows): self.rows = rows; self.id_to_index = {}; self.observers = []
    def get_all(self): return self.rows
    def register_observer(self, o): self.observers.append(o)

root = tk.Tk()
hub = Hub([{"Sample_ID": "A1", "Zr_ppm": 5}])                 # an ordinary table first
app = types.SimpleNamespace(root=root, data_hub=hub, center=types.SimpleNamespace(_refresh=lambda: None))
tmp = Path(tempfile.mkdtemp(prefix="tk_tools_"))
p = sm.ServerModePlugin(app); p.password = "secret-pw"
p.photo_dir = tmp / "field_photos"; p.state_file = tmp / "config" / "synced.json"; p.synced = None
stop = threading.Event()
def pump():
    while not stop.is_set():
        try: p._ui_q.get(timeout=0.05)()
        except Exception: pass
threading.Thread(target=pump, daemon=True).start()
c = TestClient(p._create_app())
import gc, weakref
class _Cycle: pass
_cy = _Cycle(); _cy.me = _cy; _cyr = weakref.ref(_cy); del _cy
_fill = [[] for _ in range(2000)]
_off = not gc.isenabled() and _cyr() is not None
p._collect_on_tk()
check("while serving, garbage is not collected by server threads, only by the Tk thread", _off and _cyr() is None)
del _fill
check("tools need a password", c.get("/api/tools").status_code == 401 and c.post("/api/tools/run", json={"tool": "exc_report"}).status_code == 401)
H = {"Authorization": "Bearer " + c.post("/api/login", json={"password": "secret-pw"}).json()["token"]}

lst = c.get("/api/tools", headers=H).json()
check("every tool is listed with its plugin and field", [(x["id"], x["plugin"], x["field"]) for x in lst] ==
      [(i, "Excavation Analysis Suite", "Archaeology") for i in ["exc_report", "exc_register", "exc_matrix", "exc_checks", "exc_finds", "exc_context"]] +
      [(i, "Zooarchaeology Suite", "Zooarchaeology") for i in ["zoo_cross", "zoo_locus"]] +
      [(i, "Solution Chemistry Suite", "Solution Chemistry & Water Quality") for i in ["sc_balance", "sc_quality", "sc_sat"]] +
      [("nr_cipw", "Advanced Normative Calculations", "Petrology & Mineralogy"),
       ("pm_allan", "Physics & Test Measurement Suite", "Physics & Test Measurement"),
       ("pp_grain", "Physical Properties Suite", "Physical Properties"),
       ("met_aqi", "Meteorology Analysis Suite", "Meteorology & Air Quality"),
       ("ms_bet", "Materials Science Analysis Suite", "Materials Science"),
       ("th_kissinger", "Thermal Analysis Suite", "Thermal Analysis"),
       ("th_isoconv", "Thermal Analysis Suite", "Thermal Analysis"),
       ("ch_calibration", "Chromatography Analysis Suite", "Chromatography"),
       ("ec_randles_sevcik", "Electrochemistry Analysis Suite", "Electrochemistry"),
       ("ec_tafel", "Electrochemistry Analysis Suite", "Electrochemistry"),
       ("ec_eis", "Electrochemistry Analysis Suite", "Electrochemistry"),
       ("phys_spectrum", "Physics & Test Measurement Suite", "Physics & Test Measurement"),
       ("phys_solar", "Physics & Test Measurement Suite", "Physics & Test Measurement"),
       ("phys_diode", "Physics & Test Measurement Suite", "Physics & Test Measurement"),
       ("pp_settling", "Physical Properties Suite", "Physical Properties"),
       ("pp_psd", "Physical Properties Suite", "Physical Properties"),
       ("pp_shape", "Physical Properties Suite", "Physical Properties"),
       ("met_wind", "Meteorology Analysis Suite", "Meteorology & Air Quality"),
       ("met_solar", "Meteorology Analysis Suite", "Meteorology & Air Quality"),
       ("met_ra", "Meteorology Analysis Suite", "Meteorology & Air Quality"),
       ("met_hargreaves", "Meteorology Analysis Suite", "Meteorology & Air Quality"),
       ("met_penman", "Meteorology Analysis Suite", "Meteorology & Air Quality"),
       ("spec_baseline", "Spectroscopy Analysis Suite", "Spectroscopy"),
       ("spec_savgol", "Spectroscopy Analysis Suite", "Spectroscopy"),
       ("spec_peaks", "Spectroscopy Analysis Suite", "Spectroscopy"),
       ("spec_beer", "Spectroscopy Analysis Suite", "Spectroscopy"),
       ("spec_calib", "Spectroscopy Analysis Suite", "Spectroscopy"),
       ("spec_normalize", "Spectroscopy Analysis Suite", "Spectroscopy"),
       ("rh_flow", "Materials Science Analysis Suite", "Materials Science"),
       ("rh_tensile", "Materials Science Analysis Suite", "Materials Science"),
       ("rh_shiftfit", "Materials Science Analysis Suite", "Materials Science"),
       ("rh_tts", "Materials Science Analysis Suite", "Materials Science"),
       ("mol_oligo", "Molecular Biology Suite", "Molecular Biology"),
       ("mol_dilution", "Molecular Biology Suite", "Molecular Biology"),
       ("mol_pipette", "Molecular Biology Suite", "Molecular Biology"),
       ("mol_qpcr_std", "Molecular Biology Suite", "Molecular Biology"),
       ("mol_livak", "Molecular Biology Suite", "Molecular Biology"),
       ("mol_zprime", "Molecular Biology Suite", "Molecular Biology"),
       ("mol_hemo", "Molecular Biology Suite", "Molecular Biology"),
       ("mol_cfu", "Molecular Biology Suite", "Molecular Biology"),
       ("mol_doubling", "Molecular Biology Suite", "Molecular Biology"),
       ("mv_pca", "PCA+LDA Explorer Pro", "Multivariate Statistics"),
       ("mv_lda", "PCA+LDA Explorer Pro", "Multivariate Statistics"),
       ("cs_transform", "Compositional Data Analysis PRO", "Geology & Geochemistry"),
       ("cs_distance", "Compositional Data Analysis PRO", "Geology & Geochemistry"),
       ("cs_pca", "Compositional Data Analysis PRO", "Geology & Geochemistry"),
       ("kr_variogram", "Spatial Kriging & Density", "GIS & Spatial Science"),
       ("kr_grid", "Spatial Kriging & Density", "GIS & Spatial Science"),
       ("kr_loo", "Spatial Kriging & Density", "GIS & Spatial Science"),
       ("kr_idw", "Spatial Kriging & Density", "GIS & Spatial Science"),
       ("st_planes", "Structural Suite", "Structural Geology"),
       ("st_fisher", "Structural Suite", "Structural Geology"),
       ("st_tensor", "Structural Suite", "Structural Geology"),
       ("st_angle", "Structural Suite", "Structural Geology"),
       ("st_apparent", "Structural Suite", "Structural Geology"),
       ("st_rose", "Structural Suite", "Structural Geology"),
       ("im_binary", "Isotope Mixing Models", "Isotopes"),
       ("im_hyper", "Isotope Mixing Models", "Isotopes"),
       ("im_ternary", "Isotope Mixing Models", "Isotopes"),
       ("im_rayleigh", "Isotope Mixing Models", "Isotopes"),
       ("un_typea", "Uncertainty Propagation Pro", "General"),
       ("un_typeb", "Uncertainty Propagation Pro", "General"),
       ("un_budget", "Uncertainty Propagation Pro", "General"),
       ("un_mc", "Uncertainty Propagation Pro", "General"),
       ("un_mixing", "Uncertainty Propagation Pro", "General"),
       ("gc_isochron", "Geochronology Suite", "Geochronology"),
       ("gc_wmean", "Geochronology Suite", "Geochronology"),
       ("gc_age", "Geochronology Suite", "Geochronology"),
       ("gc_upb", "Geochronology Suite", "Geochronology"),
       ("gc_arar", "Geochronology Suite", "Geochronology")])
exc_l = [x for x in lst if x["id"].startswith("exc_")]
check("on a geochemistry table no excavation tool can run, and the reason says what is needed", all(not x["available"] and "locus" in x["why"] for x in exc_l))
check("the zooarchaeology locus summary needs a locus column; the cross-tabulation needs two columns with a few values",
      not [x for x in lst if x["id"] == "zoo_locus"][0]["available"] and "locus" in [x for x in lst if x["id"] == "zoo_locus"][0]["why"])
r = c.post("/api/tools/run", headers=H, json={"tool": "exc_register"})
check("running one on the wrong table is refused with that reason, not a crash", r.status_code == 422 and "locus" in r.json()["detail"])

hub.rows[:] = rows                                           # the table is now locus-card data
lst = {x["id"]: x for x in c.get("/api/tools", headers=H).json()}
check("with locus data every excavation tool and the locus summary can run", all(x["available"] for k, x in lst.items() if k.startswith("exc_") or k == "zoo_locus"))
check("the finds table offers only real columns and the context sheet the real loci",
      lst["exc_finds"]["params"][0]["choices"][0] == "phase" and lst["exc_context"]["params"][0]["choices"] == [str(i) for i in range(1, 10)])
reg = c.post("/api/tools/run", headers=H, json={"tool": "exc_register"}).json()
tb = [b for b in reg["blocks"] if b["type"] == "table"][0]
check("register: 9 loci, locus 1 has 2 baskets and 5 sherds", len(tb["rows"]) == 9 and tb["rows"][0][0] == "1" and tb["rows"][0][5] == "2" and tb["rows"][0][9] == "5")
chk = c.post("/api/tools/run", headers=H, json={"tool": "exc_checks"}).json()
tbl = [b for b in chk["blocks"] if b["type"] == "table"][0]
check("checks find the same problems as the engine (no relation on locus 8, unresolved reference on 9)",
      ["NO RELATION", "8"] in [[r[0], r[1]] for r in tbl["rows"]] and ["STRATIGRAPHY UNRESOLVED REFERENCE", "9"] in [[r[0], r[1]] for r in tbl["rows"]])
fin = c.post("/api/tools/run", headers=H, json={"tool": "exc_finds", "params": {"by": "phase", "metric": "sherds"}}).json()
ft = [b for b in fin["blocks"] if b["type"] == "table"][0]
check("finds by phase, sherds: header is phase, Bone, Pottery, Total; phase 1 has 15 sherds", ft["columns"] == ["phase", "Bone", "Pottery", "Total"] and ["1", "0", "15", "15"] in ft["rows"])
ctx = c.post("/api/tools/run", headers=H, json={"tool": "exc_context", "params": {"locus": "4"}}).json()
check("context sheet is for the locus asked", ctx["blocks"][0]["text"].startswith("LOCUS 4"))
mx = c.post("/api/tools/run", headers=H, json={"tool": "exc_matrix"}).json()
mb = mx["blocks"][0]
check("matrix: delivered as data with 7 drawn loci, 4 ranks, 3 phases with colours, and no markup",
      mb["type"] == "matrix" and len(mb["nodes"]) == 7 and mb["ranks"] == 4 and [p["name"] for p in mb["phases"]] == ["1", "2", "3"] and all(p["color"].startswith("#") for p in mb["phases"]) and "svg" not in mb)
nd = {n["id"]: n for n in mb["nodes"]}
check("matrix: locus 4 (it cuts into 5) is marked as a cut and is on rank 3, locus 1 on rank 1", nd["4"]["cut"] and not nd["1"]["cut"] and nd["1"]["rank"] == 1 and nd["4"]["rank"] == 3)
check("matrix: every edge joins two drawn loci and runs down the ranks; the implied relation 1>4 is reported, not drawn",
      all(a in nd and b in nd and nd[a]["rank"] < nd[b]["rank"] for a, b, _ in mb["edges"]) and ["1", "4", "above"] not in mb["edges"] and "1 relation(s) are implied" in mx["blocks"][1]["text"])
check("matrix: the phase of each locus is the one recorded (1 and 2 in phase 3, 6 in phase 1)", nd["1"]["phase"] == "3" and nd["2"]["phase"] == "3" and nd["6"]["phase"] == "1")

# what comes from the table stays text inside the answer (the page puts it in with textContent)
evil = [dict(r) for r in rows]; evil[0]["locus"] = '<script>alert(1)</script>'; evil[0]["loci_below"] = "2,3,4"
hub.rows[:] = evil
mb2 = c.post("/api/tools/run", headers=H, json={"tool": "exc_matrix"}).json()["blocks"][0]
check("a locus named like a script is passed on as plain text in a field, never as markup", any("script" in n["label"].lower() for n in mb2["nodes"]) and mb2["type"] == "matrix")
hub.rows[:] = rows

# bad requests
check("a choice that is not on the list is refused", c.post("/api/tools/run", headers=H, json={"tool": "exc_finds", "params": {"by": "locus; drop"}}).status_code == 422)
check("an unknown tool is refused", c.post("/api/tools/run", headers=H, json={"tool": "os.system"}).status_code == 422)
check("a tool id that is not text is refused", c.post("/api/tools/run", headers=H, json={"tool": ["exc_report"]}).status_code == 400)
check("params that are not an object are refused", c.post("/api/tools/run", headers=H, json={"tool": "exc_report", "params": "x"}).status_code == 400)
check("a locus that does not exist is refused", c.post("/api/tools/run", headers=H, json={"tool": "exc_context", "params": {"locus": "999"}}).status_code == 422)

# big answers are cut
big = []
for i in range(2500):
    big.append(loc(str(i + 1), loci_below="")); big[-1].update(basket=f"b{i}", basket_type="Pottery", sherd_no="1")
hub.rows[:] = big
rr = c.post("/api/tools/run", headers=H, json={"tool": "exc_register"}).json()
bt = [b for b in rr["blocks"] if b["type"] == "table"][0]
check("a table of 2500 loci is cut at 2000 rows and says so", len(bt["rows"]) == 2000 and "2000 of 2500" in bt["note"])
hub.rows[:] = rows


# ---- Zooarchaeology tools: values are checked against hand counts, not against the engine itself
zrows = []
for i in range(60):
    zrows.append({"Taxon": "sheep" if i < 36 else "cattle", "Element": "tibia" if i % 3 == 0 else "femur",
                  "locus": str(1 + i % 4), "cut_marks": "yes" if i % 5 == 0 else ("no" if i % 5 < 3 else "")})
hub.rows[:] = zrows
lst2 = {x["id"]: x for x in c.get("/api/tools", headers=H).json()}
check("zoo: both tools can run on a specimen table with a locus column", lst2["zoo_cross"]["available"] and lst2["zoo_locus"]["available"])
check("zoo: the cross-tabulation proposes Taxon by Element and offers only columns with 2 to 40 values (not the locus-free ids)",
      [p_["default"] for p_ in lst2["zoo_cross"]["params"]] == ["Taxon", "Element"] and set(lst2["zoo_cross"]["params"][0]["choices"]) == {"Taxon", "Element", "locus", "cut_marks"})
zr = c.post("/api/tools/run", headers=H, json={"tool": "zoo_cross", "params": {"row": "Taxon", "col": "Element"}}).json()
zt = [b for b in zr["blocks"] if b["type"] == "table"][0]
n_sheep_tibia = sum(1 for r in zrows if r["Taxon"] == "sheep" and r["Element"] == "tibia")
n_cattle_femur = sum(1 for r in zrows if r["Taxon"] == "cattle" and r["Element"] == "femur")
hdr = zt["columns"]; byrow = {r[0]: dict(zip(hdr, r)) for r in zt["rows"]}
check("zoo: cross-tabulation counts match a hand count (sheep x tibia, cattle x femur, totals)",
      int(byrow["sheep"]["tibia"]) == n_sheep_tibia and int(byrow["cattle"]["femur"]) == n_cattle_femur and int(byrow["sheep"]["Total"]) == 36 and int(byrow["cattle"]["Total"]) == 24)
check("zoo: the text names the test used and the sample size", "test used" in zr["blocks"][0]["text"] and "n = 60" in zr["blocks"][0]["text"])
r_same = c.post("/api/tools/run", headers=H, json={"tool": "zoo_cross", "params": {"row": "Taxon", "col": "Taxon"}})
check("zoo: the same column twice is refused", r_same.status_code in (400, 422))
r_bad = c.post("/api/tools/run", headers=H, json={"tool": "zoo_cross", "params": {"row": "Nope", "col": "Element"}})
check("zoo: a column that is not in the table is refused", r_bad.status_code in (400, 422))
zl = c.post("/api/tools/run", headers=H, json={"tool": "zoo_locus", "params": {"min_n": "20"}}).json()
lt = [b for b in zl["blocks"] if b["type"] == "table"][0]
check("zoo: locus summary has one row per locus (4) with 15 specimens each, all flagged small at 20",
      len(lt["rows"]) == 4 and all(r[lt["columns"].index("NISP")] == "15" and r[lt["columns"].index("SmallN")] == "1" for r in lt["rows"]))
ci = {k: lt["columns"].index(k) for k in ("Cut_ex", "Cut_yes", "T_Sheep")}
check("zoo: cut-mark columns count only specimens that were examined (blank = not examined), yes only among those",
      sum(int(r[ci["Cut_ex"]]) for r in lt["rows"]) == sum(1 for r in zrows if r["cut_marks"]) and
      sum(int(r[ci["Cut_yes"]]) for r in lt["rows"]) == sum(1 for r in zrows if r["cut_marks"] == "yes"))
check("zoo: sheep specimens per locus add up to the 36 sheep rows", sum(int(r[ci["T_Sheep"]]) for r in lt["rows"]) == 36)
hub.rows[:] = rows


# ---- Solution Chemistry tools: checked against hand calculations from the molar masses
wrows = [{"Sample_ID": "W1", "Ca (mg/L)": "80", "Mg (mg/L)": "20", "Na (mg/L)": "30", "K (mg/L)": "3", "Cl (mg/L)": "40", "SO4 (mg/L)": "60", "HCO3 (mg/L)": "250", "pH": "7.6", "EC": "640"},
         {"Sample_ID": "W2", "Ca (mg/L)": "10", "Mg (mg/L)": "", "Na (mg/L)": "30"}]
hub.rows[:] = wrows
lst3 = {x_["id"]: x_ for x_ in c.get("/api/tools", headers=H).json()}
check("sc: the three water tools can run on a table with mg/L ion columns", all(lst3[k]["available"] for k in ("sc_balance", "sc_quality", "sc_sat")))
cat_h = 80/40.078*2 + 20/24.305*2 + 30/22.990 + 3/39.098
an_h = 40/35.45 + 60/96.06*2 + 250/61.017
cbe_h = (cat_h - an_h) / (cat_h + an_h) * 100
rb = c.post("/api/tools/run", headers=H, json={"tool": "sc_balance"}).json()
tb = [b for b in rb["blocks"] if b["type"] == "table"][0]
check("sc: charge balance equals the hand calculation (cations, anions, error %)", len(tb["rows"]) == 1 and abs(float(tb["rows"][0][1]) - cat_h) < 0.006 and abs(float(tb["rows"][0][2]) - an_h) < 0.006 and abs(float(tb["rows"][0][3]) - cbe_h) < 0.006)
check("sc: a sample missing ions is left out and the note says how many", "1 of 2 rows were left out" in rb["blocks"][0]["text"])
check("sc: the water type is calcium-bicarbonate", "Calcium" in tb["rows"][0][5] and "Bicarbonate" in tb["rows"][0][5])
rq = c.post("/api/tools/run", headers=H, json={"tool": "sc_quality"}).json()
tq = [b for b in rq["blocks"] if b["type"] == "table"][0]; rec = dict(zip(tq["columns"], tq["rows"][0]))
hard_h = 80*2.497 + 20*4.118
sar_h = (30/22.990) / (((80/40.078*2) + (20/24.305*2)) / 2) ** 0.5
check("sc: hardness and SAR equal the hand calculation", abs(float(rec["Hardness (mg/L CaCO3)"]) - hard_h) < 0.1 and abs(float(rec["SAR"]) - sar_h) < 0.01)
check("sc: pH and EC given, so the USSL class and the LSI are filled in", rec["USSL class"] != "" and rec["LSI"] != "")
rs = c.post("/api/tools/run", headers=H, json={"tool": "sc_sat"}).json()
ts = [b for b in rs["blocks"] if b["type"] == "table"][0]
check("sc: saturation table has the six minerals and calcite is supersaturated at pH 7.6 for this water (SI > 0), gypsum is not", ts["columns"][1:7] == ["Calcite", "Aragonite", "Dolomite", "Gypsum", "Anhydrite", "Halite"] and float(ts["rows"][0][1]) > 0 and float(ts["rows"][0][4]) < 0)
hub.rows[:] = [{"Ca (mg/L)": "80", "Mg (mg/L)": "20", "Na (mg/L)": "30", "Cl (mg/L)": "40", "SO4 (mg/L)": "60", "HCO3 (mg/L)": "250"}]
rn = c.post("/api/tools/run", headers=H, json={"tool": "sc_sat"})
check("sc: saturation without a pH column is refused with the reason", rn.status_code == 422 and "pH" in rn.json()["detail"])
hub.rows[:] = rows


# ---- CIPW norm tool: albite and orthoclase from hand stoichiometry (2 moles of mineral per mole of Na2O / K2O)
hub.rows[:] = [{"Sample_ID": "g1", "SiO2 (wt%)": "72.0", "Al2O3 (wt%)": "14.0", "FeO (wt%)": "1.5", "Fe2O3 (wt%)": "0.8", "MgO (wt%)": "0.5", "CaO (wt%)": "1.5", "Na2O (wt%)": "3.5", "K2O (wt%)": "4.5", "TiO2 (wt%)": "0.3", "P2O5 (wt%)": "0.1"}]
lst4 = {x_["id"]: x_ for x_ in c.get("/api/tools", headers=H).json()}
check("norm: the CIPW tool can run on a table with oxide wt % columns", lst4["nr_cipw"]["available"])
rn = c.post("/api/tools/run", headers=H, json={"tool": "nr_cipw"}).json()
tn = [b for b in rn["blocks"] if b["type"] == "table"][0]; rc = dict(zip(tn["columns"], tn["rows"][0]))
check("norm: albite and orthoclase equal 2 x oxide moles x formula mass (29.62 and 26.59 wt %)",
      abs(float(rc["Albite"]) - 2 * 3.5 / 61.979 * 262.223) < 0.01 and abs(float(rc["Orthoclase"]) - 2 * 4.5 / 94.196 * 278.332) < 0.01)
check("norm: the mass balance column reads 100 (the norm neither gains nor loses mass)", abs(float(rc["Norm / oxides %"]) - 100) < 1.0)
# every method offered must be a verified one, and each must keep the mass balance on rocks of different kinds
meths = lst4["nr_cipw"]["params"][0]["choices"]
check("norm: the method choice offers the checked methods and none of the provisional ones",
      len(meths) == 6 and all(not m.startswith(("Granite Mesonorm", "Rittmann", "Hutchison with Biotite", "CIPW, Fe ratio")) for m in meths))
_rocks = {"granite": (72.0, 14.0, 1.5, 0.8, 0.5, 1.5, 3.5, 4.5, 0.3, 0.1), "basalt": (49.5, 15.0, 8.5, 2.5, 7.5, 11.0, 2.7, 0.6, 1.4, 0.2),
          "amphibolite": (49.0, 16.0, 7.0, 2.0, 7.0, 12.0, 3.0, 0.8, 1.2, 0.2)}
for _m in meths:
    for _n, _v in _rocks.items():
        hub.rows[:] = [dict(zip(["SiO2 (wt%)", "Al2O3 (wt%)", "FeO (wt%)", "Fe2O3 (wt%)", "MgO (wt%)", "CaO (wt%)", "Na2O (wt%)", "K2O (wt%)", "TiO2 (wt%)", "P2O5 (wt%)"], map(str, _v)))]
        _r = c.post("/api/tools/run", headers=H, json={"tool": "nr_cipw", "params": {"method": _m}})
        _bal = None
        if _r.status_code == 200:
            _t = [b for b in _r.json()["blocks"] if b["type"] == "table"][0]
            _bal = float(dict(zip(_t["columns"], _t["rows"][0]))["Norm / oxides %"])
        check("norm: " + _m + " on a " + _n + " keeps the mass balance within 4 %", _bal is not None and 96 <= _bal <= 104)
# ---- Allan deviation: the nine-point data set of NBS Monograph 140, Annex 8.E; values as printed in W. J. Riley,
# "The Calculation of Time Domain Frequency Stability" (IEEE UFFC): normal 91.22945 and 115.8082, overlapping 91.22945 and 85.95287
hub.rows[:] = [{"n": str(i), "y": str(v)} for i, v in enumerate([892, 809, 823, 798, 671, 644, 883, 903, 677])]
ra = c.post("/api/tools/run", headers=H, json={"tool": "pm_allan", "params": {"column": "y"}}).json()
ta = [b for b in ra["blocks"] if b["type"] == "table"][0]["rows"]
check("allan: normal Allan deviation at tau 1 and 2 equals the printed 91.22945 and 115.8082",
      abs(float(ta[0][1]) - 91.22945) < 5e-5 and abs(float(ta[1][1]) - 115.8082) < 5e-4)
check("allan: overlapping Allan deviation at tau 1 and 2 equals the printed 91.22945 and 85.95287",
      abs(float(ta[0][2]) - 91.22945) < 5e-5 and abs(float(ta[1][2]) - 85.95287) < 5e-4)
# ---- grain size: on an exact normal distribution (mean 2 phi, sigma 1) Folk's measures must give mean 2, sorting 1, skewness 0, kurtosis 1
from math import erf as _erf, sqrt as _sqrt
_edges = [-3 + 0.5 * k for k in range(21)]
_cum = [50 * (1 + _erf((e - 2.0) / _sqrt(2))) for e in _edges]
_w = [_cum[0]] + [_cum[k] - _cum[k - 1] for k in range(1, len(_cum))]
hub.rows[:] = [{"sieve_mm": str(2.0 ** -e), "g": str(x)} for e, x in zip(_edges, _w)] + [{"sieve_mm": "", "g": str(100 - _cum[-1])}]
rg = c.post("/api/tools/run", headers=H, json={"tool": "pp_grain", "params": {"size": "sieve_mm", "weight": "g", "unit": "mm"}}).json()
tg = dict((r_[0], float(r_[1])) for r_ in [b for b in rg["blocks"] if b["type"] == "table"][0]["rows"])
check("grain size: exact normal distribution gives mean 2.000 phi, sorting 1.0, skewness 0, kurtosis 1.0 (to interpolation error)",
      abs(tg["Graphic mean Mz (phi)"] - 2) < 0.002 and abs(tg["Inclusive graphic standard deviation (phi)"] - 1) < 0.02
      and abs(tg["Inclusive graphic skewness"]) < 0.005 and abs(tg["Graphic kurtosis KG"] - 1) < 0.01)
hub.rows[:] = hub.rows[:12] + [{"sieve_mm": "", "g": "60"}]
rr = c.post("/api/tools/run", headers=H, json={"tool": "pp_grain", "params": {"size": "sieve_mm", "weight": "g", "unit": "mm"}})
check("grain size: when the sieves hold less than 95 % of the sample the statistics are refused, not guessed", rr.status_code == 422 and "95" in rr.json()["detail"])
# ---- AQI: EPA's Technical Assistance Document examples (O3 8-hr 0.078 ppm -> 126, PM2.5 35.9 -> 102, CO 8.4 -> 90, overall 126 from O3)
hub.rows[:] = [{"id": "a", "O3": "78.5333", "PM2.5": "35.9", "CO": "8.4"}, {"id": "b", "PM2.5": "9.0"}, {"id": "c", "PM2.5": "9.1"}, {"id": "d", "O3": "54.5"}]
rq = c.post("/api/tools/run", headers=H, json={"tool": "met_aqi"}).json()
tq = [b for b in rq["blocks"] if b["type"] == "table"][0]; qc = [dict(zip(tq["columns"], r_)) for r_ in tq["rows"]]
check("aqi: EPA's printed example gives O3 126, PM2.5 102, CO 90 and an overall 126 with O3 the main pollutant",
      qc[0]["AQI O3"] == "126" and qc[0]["AQI PM2.5"] == "102" and qc[0]["AQI CO"] == "90" and qc[0]["AQI"] == "126" and qc[0]["Main pollutant"] == "O3")
check("aqi: PM2.5 uses the 2024 breakpoints (9.0 is the top of Good = 50, 9.1 is 51)", qc[1]["AQI"] == "50" and qc[2]["AQI"] == "51")
check("aqi: a value between two breakpoints (54.5 ppb of ozone) is truncated to 54 and gives 50, not 0", qc[3]["AQI"] == "50")
_met = T._plugin("meteorology_analysis_suite").AQIAnalyzer
check("aqi: NowCast with a 0.5 weight factor on [10, 20] (most recent first) is (10 + 0.5*20) / 1.5 by EPA's formula", abs(_met.nowcast([10, 20]) - 13.3333333) < 1e-6)
check("aqi: NowCast of a flat series is that value, and with fewer than 2 of the last 3 hours it is refused", abs(_met.nowcast([12] * 12) - 12) < 1e-9 and _met.nowcast([None, None, 5, 5]) is None)
# ---- BET: an exact BET isotherm (n_m = 224.14 cm3 STP/g = 0.01 mol/g, C = 100) must give back n_m, C and the area 0.01 mol x N_A x 0.162 nm2
_xs = [0.02, 0.04, 0.06, 0.08, 0.10, 0.12, 0.15, 0.18, 0.20, 0.25, 0.30, 0.35, 0.40, 0.50, 0.60, 0.70]
hub.rows[:] = [{"p_p0": str(x_), "v": str(224.14 * 100 * x_ / ((1 - x_) * (1 + 99 * x_)))} for x_ in _xs]
rb = c.post("/api/tools/run", headers=H, json={"tool": "ms_bet", "params": {"pressure": "p_p0", "volume": "v", "adsorbate": "N2"}}).json()
tb = dict((r_[0], r_[1]) for r_ in [b for b in rb["blocks"] if b["type"] == "table"][0]["rows"])
check("bet: an exact BET isotherm gives back the monolayer 224.14, C 100 and the area 975.59 m2/g",
      abs(float(tb["Monolayer capacity V_m (cm3 STP/g)"]) - 224.14) < 0.01 and abs(float(tb["C constant"]) - 100) < 0.1 and abs(float(tb["BET surface area (m2/g)"]) - 975.59) < 0.05)
hub.rows[:] = [{"p_p0": str(x_), "v": str(224.14 * 0.5 * x_ / ((1 - x_) * (1 - 0.5 * x_)))} for x_ in _xs]       # an exact BET isotherm with C = 0.5 (Type III): the line has a negative slope
rb2 = c.post("/api/tools/run", headers=H, json={"tool": "ms_bet", "params": {"pressure": "p_p0", "volume": "v", "adsorbate": "N2"}})
check("bet: data that cannot meet the IUPAC criteria are refused, not given a number", rb2.status_code == 422 and "not applicable" in rb2.json()["detail"])
# ---- activation energy: first-order runs d(alpha)/dt = A exp(-E/RT)(1 - alpha), E = 150 kJ/mol, A = 1e13 1/s, at 2, 5, 10 and 20 K/min,
# integrated numerically; the methods must give back E (Kissinger and Friedman within 1 kJ/mol, OFW within 1.5: Doyle's approximation)
import numpy as _np
from scipy.integrate import solve_ivp as _ivp
_E, _A, _Rg = 150e3, 1e13, 8.314462618
_runs = {}
for _b in (2, 5, 10, 20):
    _Tk = _np.linspace(400, 800, 4001)
    _sol = _ivp(lambda T_, a_, b_=_b / 60.0: _A / b_ * _np.exp(-_E / (_Rg * T_)) * (1 - a_), [_Tk[0], _Tk[-1]], [0.0], t_eval=_Tk, rtol=1e-10, atol=1e-12, method="LSODA")
    _runs[_b] = (_Tk - 273.15, _sol.y[0])
hub.rows[:] = [{"beta": str(_b), "Tp": str(_t[_np.argmax(_np.gradient(_a_, _t) * _b / 60)])} for _b, (_t, _a_) in _runs.items()]
rk = c.post("/api/tools/run", headers=H, json={"tool": "th_kissinger", "params": {"rate": "beta", "peak": "Tp"}}).json()
ek = float(dict((r_[0], r_[1]) for r_ in [b for b in rk["blocks"] if b["type"] == "table"][0]["rows"])["Activation energy Ea (kJ/mol)"])
check("kinetics: Kissinger recovers E = 150 kJ/mol from synthetic first-order runs (within 1)", abs(ek - 150) < 1.0)
hub.rows[:] = [{"beta": str(_b), "T": str(t_), "alpha": str(a_)} for _b, (_t, _a_) in _runs.items() for t_, a_ in zip(_t[::10], _a_[::10])]
ri = c.post("/api/tools/run", headers=H, json={"tool": "th_isoconv", "params": {"rate": "beta", "temperature": "T", "conversion": "alpha"}}).json()
ti = [b for b in ri["blocks"] if b["type"] == "table"][0]["rows"]
check("kinetics: Friedman gives 150 kJ/mol (within 1) and OFW within 1.5 at every conversion from 10 to 80 %, 8 levels",
      len(ti) == 8 and all(abs(float(r_[1]) - 150) < 1.0 and abs(float(r_[2]) - 150) < 1.5 for r_ in ti))
hub.rows[:] = [r_ for r_ in hub.rows if r_["beta"] != "20"]
rj = c.post("/api/tools/run", headers=H, json={"tool": "th_isoconv", "params": {"rate": "beta", "temperature": "T", "conversion": "alpha"}})
check("kinetics: with only 3 heating rates it still runs, with fewer than 3 it is refused", rj.status_code == 200)
hub.rows[:] = [r_ for r_ in hub.rows if r_["beta"] != "10"]
rj = c.post("/api/tools/run", headers=H, json={"tool": "th_isoconv", "params": {"rate": "beta", "temperature": "T", "conversion": "alpha"}})
check("kinetics: two heating rates are refused", rj.status_code == 422 and "3" in rj.json()["detail"])
# ---- calibration: ICH Q2 limits from the residual standard deviation (not the slope's standard error), weights as weights
_cx = [1, 2, 5, 10, 20, 50]; _cy = [2.1, 3.9, 10.3, 19.6, 40.5, 99.0]
_b, _a = _np.polyfit(_cx, _cy, 1); _sd = float(_np.sqrt(sum((y_ - (_a + _b * x_)) ** 2 for x_, y_ in zip(_cx, _cy)) / 4))
hub.rows[:] = [{"conc": str(x_), "area": str(y_)} for x_, y_ in zip(_cx, _cy)] + [{"conc": "", "area": "30.0"}, {"conc": "", "area": "400.0"}]
rc_ = c.post("/api/tools/run", headers=H, json={"tool": "ch_calibration", "params": {"concentration": "conc", "response": "area", "model": "Linear", "weighting": "None"}}).json()
tcal = dict((r_[0], r_[1]) for r_ in [b for b in rc_["blocks"] if b["type"] == "table"][0]["rows"])
check("calibration: slope, residual standard deviation and the ICH limits 3.3 sigma/S and 10 sigma/S equal the hand calculation",
      abs(float(tcal["Slope"]) - _b) < 1e-4 and abs(float(tcal["Residual standard deviation"]) - _sd) < 1e-4
      and abs(float(tcal["Detection limit, 3.3 sigma / S"]) - 3.3 * _sd / _b) < 1e-3 and abs(float(tcal["Quantitation limit, 10 sigma / S"]) - 10 * _sd / _b) < 1e-3)
tsm = [b for b in rc_["blocks"] if b["type"] == "table"][1]["rows"]
check("calibration: a sample response of 30 gives (30 - a) / b, and 400 is flagged as outside the calibrated range",
      abs(float(tsm[0][2]) - (30.0 - _a) / _b) < 1e-3 and tsm[1][3] == "outside the calibrated range")
_X = _np.vstack([_np.ones(6), _np.array(_cx, float)]).T; _w = 1 / _np.array(_cx, float)
_bw = _np.linalg.solve(_X.T @ (_w[:, None] * _X), _X.T @ (_w * _np.array(_cy)))
rw_ = c.post("/api/tools/run", headers=H, json={"tool": "ch_calibration", "params": {"concentration": "conc", "response": "area", "model": "Linear", "weighting": "1/x"}}).json()
tw_ = dict((r_[0], r_[1]) for r_ in [b for b in rw_["blocks"] if b["type"] == "table"][0]["rows"])
check("calibration: 1/x weighting equals the weighted normal equations, and no detection limit is given for a weighted fit",
      abs(float(tw_["Slope"]) - _bw[1]) < 1e-4 and abs(float(tw_["Intercept"]) - _bw[0]) < 1e-4 and "Detection limit, 3.3 sigma / S" not in tw_)
# ---- electrochemistry: synthetic data with known answers
_F, _Rg = 96485.33212, 8.314462618
_D, _A, _Cm, _Tk = 7.6e-6, 0.0707, 2.0, 298.15      # cm2/s, cm2, mmol/L
_vs = [0.01, 0.02, 0.05, 0.1, 0.2, 0.5]
_ips = [0.4463 * _F * 1 * _A * (_Cm * 1e-6) * (_F * v_ * _D / (_Rg * _Tk)) ** 0.5 for v_ in _vs]      # n = 1, straight from the textbook formula
hub.rows[:] = [{"v": str(v_), "ip": repr(i_)} for v_, i_ in zip(_vs, _ips)]
rr_ = c.post("/api/tools/run", headers=H, json={"tool": "ec_randles_sevcik", "params": {"rate": "v", "current": "ip", "n": "1", "area": "0.0707", "conc": "2", "temp": "298.15"}}).json()
tt_ = dict((r_[0], r_[1]) for r_ in [b for b in rr_["blocks"] if b["type"] == "table"][0]["rows"])
check("Randles-Sevcik: D is recovered from peak currents made with the textbook formula",
      abs(float(tt_["Diffusion coefficient D, cm2/s"]) / _D - 1) < 1e-3)
_Ee = _np.linspace(-0.45, 0.25, 1401)
_ic = 2e-6 * (_np.exp(2.302585 * (_Ee + 0.1) / 0.07) - _np.exp(-2.302585 * (_Ee + 0.1) / 0.13))
hub.rows[:] = [{"E": repr(float(e_)), "i": repr(float(i_))} for e_, i_ in zip(_Ee[::-1], _ic[::-1])]
rt_ = c.post("/api/tools/run", headers=H, json={"tool": "ec_tafel", "params": {"potential": "E", "current": "i", "range": "0.25"}}).json()
tf_ = dict((r_[0], r_[1]) for r_ in [b for b in rt_["blocks"] if b["type"] == "table"][0]["rows"])
check("Tafel: Ecorr, both slopes and icorr are recovered from an exact Butler-Volmer curve (descending scan)",
      abs(float(tf_["Corrosion potential Ecorr, V"]) + 0.1) < 1e-4 and abs(float(tf_["Anodic Tafel slope, V/decade"]) / 0.07 - 1) < 1e-3
      and abs(float(tf_["Cathodic Tafel slope, V/decade"]) / 0.13 - 1) < 1e-3 and abs(float(tf_["icorr (in the units of the current column)"]) / 2e-6 - 1) < 1e-3)
check("Tafel: the Stern-Geary icorr from the 20 mV window agrees with the fitted one within 5 %",
      abs(float(tf_["icorr from Stern-Geary, B / Rp"]) / 2e-6 - 1) < 0.05)
hub.rows[:] = [{"E": repr(float(e_)), "i": "1e-6"} for e_ in _Ee[:40]]
check("Tafel: a current that never crosses zero and has no two-sided data is refused",
      c.post("/api/tools/run", headers=H, json={"tool": "ec_tafel", "params": {"potential": "E", "current": "i", "range": "0.25"}}).status_code == 422)
_fz = _np.logspace(5, -1, 50)
_w = 2 * _np.pi * _fz
_Zw = 15 / _np.sqrt(_w) * (1 - 1j)
_Zf = 340 + _Zw
_Zt = 12 + 1 / (1j * _w * 2.2e-5 + 1 / _Zf)
for _flip in (False, True):
    hub.rows[:] = [{"f": repr(float(f_)), "re": repr(float(z_.real)), "im": repr(float(-z_.imag if _flip else z_.imag))} for f_, z_ in zip(_fz[::-1], _Zt[::-1])]
    re_ = c.post("/api/tools/run", headers=H, json={"tool": "ec_eis", "params": {"freq": "f", "zre": "re", "zim": "im", "sign": "Detect from the data"}}).json()
    te_ = dict((r_[0], r_[1]) for r_ in [b for b in re_["blocks"] if b["type"] == "table"][0]["rows"])
    check("EIS: Rs, Rct, Cdl and the Warburg coefficient are recovered from an exact Randles spectrum, ascending frequencies, sign flipped = " + str(_flip),
          abs(float(te_["Solution resistance Rs"]) - 12) < 1e-3 and abs(float(te_["Charge-transfer resistance Rct"]) - 340) < 1e-2
          and abs(float(te_["Double-layer capacitance Cdl, F"]) / 2.2e-5 - 1) < 1e-3 and abs(float(te_["Warburg coefficient sigma"]) - 15) < 1e-2)
# ---- physics: spectrum, solar cell and diode, against exact or independently solved cases
def _tab(res_):
    return dict((r_[0], r_[1]) for r_ in [b for b in res_["blocks"] if b["type"] == "table"][0]["rows"])
_M = 2 ** 15
_nn = _np.arange(_M)
_rng = _np.random.default_rng(5)
_xq = 0.01 * _np.sin(2 * _np.pi * 2 * 1000 * _nn / _M) + _np.sin(2 * _np.pi * 1000 * _nn / _M) + 0.005 * _np.sin(2 * _np.pi * 3 * 1000 * _nn / _M)
hub.rows[:] = [{"t": repr(float(i_ / 48000.0)), "x": repr(float(v_))} for i_, v_ in enumerate(_xq)]
rs_ = _tab(c.post("/api/tools/run", headers=H, json={"tool": "phys_spectrum", "params": {"signal": "x", "time": "t", "tunit": "seconds", "rate": "1000", "window": "hanning", "harmonics": "5"}}).json())
check("spectrum: THD of a sine with 1 % second and 0.5 % third harmonic is 1.118 %, and the fundamental is found from the time column",
      abs(float(rs_["THD, %"]) - 1.118) < 0.005 and abs(float(rs_["Fundamental, Hz"]) - 1000 * 48000.0 / _M) < 0.01 and abs(float(rs_["Fundamental amplitude (signal units)"]) - 1.0) < 1e-3)
_lev = 2 ** 8
_xs = _np.sin(2 * _np.pi * 4099 * _np.arange(2 ** 16) / 2 ** 16) * (1 - 1e-9)
_q = _np.round((_xs + 1) / 2 * (_lev - 1)) / (_lev - 1) * 2 - 1
hub.rows[:] = [{"x": repr(float(v_))} for v_ in _q]
rq_ = _tab(c.post("/api/tools/run", headers=H, json={"tool": "phys_spectrum", "params": {"signal": "x", "time": "(none: use the sample rate)", "tunit": "seconds", "rate": "1000", "window": "hanning", "harmonics": "9"}}).json())
check("spectrum: an ideal 8-bit quantizer driven by a full-scale sine reads 8 effective bits (SINAD 6.02 N + 1.76 dB)",
      abs(float(rq_["ENOB, bits (if the signal fills the converter's full scale)"]) - 8) < 0.03 and abs(float(rq_["SINAD, dB"]) - (6.02 * 8 + 1.76)) < 0.2)
hub.rows[:] = [{"t": repr(float(i_ ** 1.01)), "x": repr(float(v_))} for i_, v_ in enumerate(_xq[:2000])]
check("spectrum: an unevenly spaced time column is refused",
      c.post("/api/tools/run", headers=H, json={"tool": "phys_spectrum", "params": {"signal": "x", "time": "t", "tunit": "seconds", "rate": "1000", "window": "hanning", "harmonics": "5"}}).status_code == 422)
from scipy.optimize import brentq as _bq
_Vt = 1.380649e-23 * 300 / 1.602176634e-19
_Iph, _Is, _nd, _Rs, _Rsh = 0.035, 1e-10, 1.4, 1.2, 900.0
def _Isol(v_):
    return _bq(lambda i_: _Iph - _Is * _np.expm1((v_ + i_ * _Rs) / (_nd * _Vt)) - (v_ + i_ * _Rs) / _Rsh - i_, -1, 1)
_Vv = _np.linspace(-0.05, 0.75, 401)
_Ii = _np.array([_Isol(v_) for v_ in _Vv])
_Voc = _bq(_Isol, 0.1, 0.9)
_Pm = max(v_ * _Isol(v_) for v_ in _np.linspace(0.3, _Voc, 4000))
for _neg in (False, True):
    hub.rows[:] = [{"V": repr(float(v_)), "I": repr(float(-i_ if _neg else i_))} for v_, i_ in zip(_Vv[::-1], _Ii[::-1])]
    sl_ = _tab(c.post("/api/tools/run", headers=H, json={"tool": "phys_solar", "params": {"voltage": "V", "current": "I", "area": "4", "irradiance": "1000"}}).json())
    check("solar: Voc, Isc, Pmax, fill factor and efficiency match an independent single-diode solution (photocurrent negative = " + str(_neg) + ", voltages falling)",
          abs(float(sl_["Open-circuit voltage Voc, V"]) - _Voc) < 1e-4 and abs(float(sl_["Short-circuit current Isc, A"]) - _Isol(0.0)) < 1e-6
          and abs(float(sl_["Maximum power Pmax, W"]) / _Pm - 1) < 1e-3 and abs(float(sl_["Fill factor"]) - _Pm / (_Voc * _Isol(0.0))) < 1e-3
          and abs(float(sl_["Efficiency, %"]) - _Pm / (0.1 * 4) * 100) < 0.01)
_Vd = _np.linspace(0, 0.7, 141)
_Vt3 = 1.380649e-23 * 300 / 1.602176634e-19
hub.rows[:] = [{"V": repr(float(v_)), "I": repr(float(3e-12 * _np.expm1(v_ / (1.7 * _Vt3))))} for v_ in _Vd]
dd_ = _tab(c.post("/api/tools/run", headers=H, json={"tool": "phys_diode", "params": {"voltage": "V", "current": "I", "temp": "300", "vmin": "0.1", "vmax": "no limit"}}).json())
check("diode: the saturation current 3e-12 A and ideality factor 1.7 are recovered from an exact Shockley curve",
      abs(float(dd_["Ideality factor n"]) - 1.7) < 1e-3 and abs(float(dd_["Saturation current Is, A"]) / 3e-12 - 1) < 1e-3)
# ---- physical properties: settling velocity, size distribution, shape
_nuw = 1.0016e-3 / 998.2063193823999
hub.rows[:] = [{"d": "0.1"}, {"d": "1"}, {"d": "0.0001"}]
_rsv = c.post("/api/tools/run", headers=H, json={"tool": "pp_settling", "params": {"diameter": "d", "density": "2650", "temp": "20", "csf": "0.7"}}).json()
_tsv = [b for b in _rsv["blocks"] if b["type"] == "table"][0]["rows"]
_stokes_01 = (2650 - 998.2063) * 9.81 * (1e-4) ** 2 / (18 * 1.001748759e-3) * 100
check("settling: Stokes for a 0.1 mm quartz grain in 20 C water equals the hand value (0.899 cm/s), and the velocity grows with size",
      abs(float(_tsv[0][1].split()[0]) / _stokes_01 - 1) < 1e-3 and float(_tsv[1][2]) > float(_tsv[0][2]))
check("settling: Ferguson-Church, Rubey and Dietrich agree with Stokes for a 0.1 micrometre grain within 2 % and Dietrich is within 20 % of Ferguson-Church at 0.1 mm and 1 mm",
      abs(float(_tsv[2][2]) / float(_tsv[2][1].split()[0]) - 1) < 0.02 and abs(float(_tsv[2][3]) / float(_tsv[2][1].split()[0]) - 1) < 0.02
      and all(abs(float(_tsv[k][4]) / float(_tsv[k][2]) - 1) < 0.2 for k in (0, 1)))
from scipy.special import erf as _erf
_mu0, _sg0 = _np.log(0.2), 0.5
_edges = _np.exp(_np.linspace(_np.log(0.01), _np.log(5), 200))
_F = 0.5 * (1 + _erf((_np.log(_edges) - _mu0) / (_sg0 * 2 ** 0.5)))
_fr = _np.diff(_np.concatenate(([0.0], _F)))
for _order in (1, -1):
    hub.rows[:] = [{"size": repr(float(a_)), "pct": repr(float(b_ * 100))} for a_, b_ in zip(_edges[::_order], _fr[::_order])]
    _tp = _tab(c.post("/api/tools/run", headers=H, json={"tool": "pp_psd", "params": {"size": "size", "frequency": "pct"}}).json())
    check("size distribution: d10, d50 and d90 of an exact log-normal sample are recovered, rows in order " + str(_order),
          abs(float(_tp["d50, mm"]) / 0.2 - 1) < 2e-3 and abs(float(_tp["d10, mm"]) / float(_np.exp(_mu0 - 1.2816 * _sg0)) - 1) < 3e-3
          and abs(float(_tp["d90, mm"]) / float(_np.exp(_mu0 + 1.2816 * _sg0)) - 1) < 3e-3)
_sz = _np.logspace(-2, 0.5, 25)
_Fr = 1 - _np.exp(-(_sz / 0.35) ** 1.7)
hub.rows[:] = [{"size": repr(float(a_)), "pct": repr(float(b_ * 100))} for a_, b_ in zip(_sz, _np.diff(_np.concatenate(([0.0], _Fr))))]
_tr = _tab(c.post("/api/tools/run", headers=H, json={"tool": "pp_psd", "params": {"size": "size", "frequency": "pct"}}).json())
check("size distribution: Rosin-Rammler n = 1.7 and d' = 0.35 mm are recovered from an exact Weibull distribution",
      abs(float(_tr["Rosin-Rammler: uniformity n"]) / 1.7 - 1) < 0.02 and abs(float(_tr["Rosin-Rammler: characteristic size d' (63.2 % finer), mm"]) / 0.35 - 1) < 0.02)
hub.rows[:] = [{"a": "10", "b": "9", "c": "8"}, {"a": "9", "b": "10", "c": "4"}, {"a": "5", "b": "10", "c": "4"}, {"a": "2", "b": "5", "c": "10"}]
_rsh = c.post("/api/tools/run", headers=H, json={"tool": "pp_shape", "params": {"a": "a", "b": "b", "c": "c"}}).json()
_cl = dict((r_[0], r_[1]) for r_ in [b for b in _rsh["blocks"] if b["type"] == "table"][1]["rows"])
check("shape: sphere, disc (oblate), rod (prolate) and blade are one each, whatever order the axes are given in",
      _cl == {"Sphere": "1", "Disc": "1", "Rod": "1", "Blade": "1"})
# ---- meteorology: wind rose and vector-mean wind, solar position, FAO-56 Ra / Hargreaves / Penman-Monteith (known-answer checks)
import numpy as _np
_mt = T._plugin("meteorology_analysis_suite")
_WR, _SR, _ET = _mt.WindRoseAnalyzer, _mt.SolarRadiationAnalyzer, _mt.ETAnalyzer

def _met_run(tool, params):
    r_ = c.post("/api/tools/run", headers=H, json={"tool": tool, "params": params})
    return r_, (r_.json() if r_.status_code == 200 else {})

def _met_tabs(js):
    return [b["rows"] for b in js["blocks"] if b["type"] == "table"]

# wind: 350 and 10 degrees average to north (not 180), 90 and 270 cancel, sectors are centred on the compass points
hub.rows[:] = [{"wd": str(d), "ws": "4"} for d in (350, 10, 350, 10, 360)]
_r, _js = _met_run("met_wind", {"direction": "wd", "speed": "ws", "sectors": "16"})
_q = dict(_met_tabs(_js)[0]); _sec = _met_tabs(_js)[1]
_vd = float(_q["Vector-mean direction (speed-weighted), degrees"])
check("wind: the vector-mean direction of 350, 10, 350, 10 and 360 degrees is north, not the arithmetic mean", min(_vd, 360 - _vd) < 1e-6)
check("wind: all five records, 350 to 360 degrees, fall in the N sector (centred on 0), which holds 100 % of the non-calm records", _sec[0][0] == "N" and abs(float(_sec[0][2]) - 100) < 1e-6)
hub.rows[:] = [{"wd": str(d), "ws": "3"} for d in (90, 270, 90, 270, 90, 270)]
_r, _js = _met_run("met_wind", {"direction": "wd", "speed": "ws", "sectors": "8"})
_q = dict(_met_tabs(_js)[0])
check("wind: opposite winds of equal speed cancel: no mean direction, vector-mean speed 0, steadiness 0",
      _q["Vector-mean direction (speed-weighted), degrees"].startswith("undefined") and float(_q["Vector-mean speed, m/s"]) < 1e-9)
_d = _np.array([0., 360., 5., 355., 11., 12., 349., 11.25, 180.]); _s = _np.full(len(_d), 3.0)
_ro = _WR.wind_rose(_d, _s, bins_dir=16)
_cnt = _np.round(_ro["frequencies"].sum(axis=1) * len(_d) / 100).astype(int)
check("wind: with 16 sectors 360, 0, 5, 355, 11 and 349 are N (6), 11.25 and 12 are NNE (2), 180 is S (1); nothing is lost",
      list(_cnt[[0, 1, 8, 15]]) == [6, 2, 1, 0] and _cnt.sum() == len(_d))
_ro = _WR.wind_rose(_np.array([10., 10., 10., 10., float("nan")]), _np.array([0.2, 0.3, 3., 5., 3.]))
check("wind: calm (< 0.5 m/s) is counted out of the sectors and the calm percentage ignores records with a missing value (2 of 4 = 50 %)",
      abs(_ro["calm_percentage"] - 50) < 1e-9 and abs(_ro["frequencies"].sum() - 100) < 1e-9)

# solar position (NOAA equations): analytic checks
hub.rows[:] = [{"x": "1"}]
_r, _js = _met_run("met_solar", {"lat": "45", "lon": "0", "tz": "0", "month": "6", "day": "21"})
_t0 = _met_tabs(_js)[1]
_decl = _SR.declination_deg(172)
check("solar: the June solstice declination is 23.4 degrees, and the noon elevation at 45 N is 90 - 45 + declination within 0.2 degrees",
      abs(_decl - 23.44) < 0.1 and abs(float(_t0[12][1]) - (90 - 45 + _decl)) < 0.2)
check("solar: at noon the sun is due south (within 3 degrees), in the morning east of south, in the afternoon west of south",
      abs(float(_t0[12][2]) - 180) < 3 and float(_t0[9][2]) < 180 < float(_t0[15][2]))
_r, _js = _met_run("met_solar", {"lat": "45", "lon": "15", "tz": "1", "month": "6", "day": "21"})
check("solar: 15 degrees east with a clock one hour ahead gives the same sun as the same place on the reference zone", _met_tabs(_js)[1] == _t0)
_r, _js = _met_run("met_solar", {"lat": "-60", "lon": "0", "tz": "0", "month": "6", "day": "21"})
check("solar: at 60 S in June the sun's highest hourly elevation is 90 - 60 - 23.4 = 6.6 degrees and it is below the horizon for part of the day",
      abs(max(float(x[1]) for x in _met_tabs(_js)[1]) - 6.56) < 0.3 and any(x[2] == "below horizon" for x in _met_tabs(_js)[1]))
check("solar: the equation of time is about -14 minutes in mid-February and +16 minutes in early November (NOAA series)",
      -15 < _SR.equation_of_time_min(42) < -13 and 15 < _SR.equation_of_time_min(307) < 17.5)

# FAO-56 worked examples (Allen et al. 1998)
hub.rows[:] = [{"j": "246"}]
_r, _js = _met_run("met_ra", {"day": "j", "lat": "-20"})
_ra = _met_tabs(_js)[0][0]
check("FAO-56 Example 8: Ra at 20 S on 3 September is 32.2 MJ/m2/day (13.1 mm/day) and the sunset hour angle 1.527 rad gives 11.67 hours of daylight",
      abs(float(_ra[1]) - 32.2) < 0.06 and abs(float(_ra[2]) - 13.1) < 0.05 and abs(float(_ra[3]) - 24 / _np.pi * 1.527) < 0.01)
check("FAO-56 Examples 18 and 20: Ra is 41.09 at 50.8 N on day 187 and 40.55 at 45.72 N on day 196",
      abs(_ET.extraterrestrial_radiation(50.8, 187) - 41.09) < 0.02 and abs(_ET.extraterrestrial_radiation(45.72, 196) - 40.55) < 0.02)
check("FAO-56 Example 20 (Lyon, July): Hargreaves ETo with Tmax 26.6, Tmin 14.8, Tmean 20.7 and Ra 40.55 MJ/m2/day is 5.0 mm/day (Ra used as mm/day, not MJ)",
      abs(_ET.hargreaves_eto(14.8, 26.6, 20.7, 40.55) - 5.0) < 0.05)
hub.rows[:] = [{"tmin": "14.8", "tmax": "26.6", "j": "196"}]
_r, _js = _met_run("met_hargreaves", {"tmin": "tmin", "tmax": "tmax", "day": "j", "lat": "45"})
_ra45 = _ET.extraterrestrial_radiation(45, 196)
check("Hargreaves tool: equals the equation worked by hand from the same Ra at 45 N",
      abs(float(_met_tabs(_js)[0][0][3]) - 0.0023 * 38.5 * 11.8 ** 0.5 * 0.408 * _ra45) / 5 < 1e-3)
check("FAO-56 Example 11: net longwave radiation (Tmax 25.1, Tmin 19.1, ea 2.1, Rs 14.5, Rso 18.8) is 3.5 MJ/m2/day; Example 18 gives 3.71",
      abs(_ET.net_longwave(25.1, 19.1, 2.1, 14.5, 18.8) - 3.5) < 0.06 and abs(_ET.net_longwave(21.5, 12.3, 1.409, 22.07, 30.90) - 3.71) < 0.01)
check("FAO-56 Example 18 pieces: pressure 100.1 kPa at 100 m, Delta 0.122 at 16.9 C, es 1.997 kPa from the Tmax and Tmin values",
      abs(_ET.atmospheric_pressure(100) - 100.1) < 0.05 and abs(_ET.slope_vapor_pressure(16.9) - 0.122) < 0.001
      and abs((_ET.saturation_vapor_pressure(21.5) + _ET.saturation_vapor_pressure(12.3)) / 2 - 1.997) < 0.002)
_eto = _ET.penman_monteith_eto(16.9, 13.28, 0, 2.078, 1.997, 1.409, 100.1)
check("FAO-56 Example 18 (Uccle, 6 July): Penman-Monteith with the published Rn 13.28, u2 2.078, es 1.997, ea 1.409 and P 100.1 gives ETo 3.88 mm/day", abs(_eto - 3.88) < 0.02)
hub.rows[:] = [{"tmin": "12.3", "tmax": "21.5", "rhmax": "84", "rhmin": "63", "u2": "2.078", "rs": "22.07", "j": "187"}]
_r, _js = _met_run("met_penman", {"tmin": "tmin", "tmax": "tmax", "rhmax": "rhmax", "rhmin": "rhmin", "u2": "u2", "rs": "rs", "day": "j", "lat": "50", "alt": "100"})
_pm = _met_tabs(_js)[0][0]
check("Penman-Monteith tool on the Example 18 row (latitude rounded to 50): es, ea within 0.2 % and ETo within 3 % of 3.88 mm/day",
      abs(float(_pm[1]) / 1.997 - 1) < 2e-3 and abs(float(_pm[2]) / 1.409 - 1) < 2e-3 and abs(float(_pm[4]) / 3.88 - 1) < 0.03)
_r, _ = _met_run("met_penman", {"tmin": "tmin", "tmax": "tmax", "rhmax": "tmin", "rhmin": "rhmin", "u2": "u2", "rs": "rs", "day": "j", "lat": "50", "alt": "100"})
check("a column chosen twice is refused", _r.status_code == 422)

# daily beam radiation: with no atmosphere the minute-by-minute sum equals the closed-form extraterrestrial radiation of the same declination
_dd = __import__("datetime").datetime(2023, 9, 3)
_tot = _SR.daily_radiation(-20, _dd, 0, "beer_lambert")
_de = _np.radians(_SR.declination_deg(246)); _ph = _np.radians(-20); _ws = _np.arccos(-_np.tan(_ph) * _np.tan(_de))
_closed = 24 * 60 / _np.pi * 0.0820 * _SR.earth_sun_factor(246) * (_ws * _np.sin(_ph) * _np.sin(_de) + _np.cos(_ph) * _np.cos(_de) * _np.sin(_ws)) * (1367 / (0.0820 * 1e6 / 60))
check("daily radiation: the 1-minute sum with no atmosphere equals the closed-form value within 0.3 % (it was 15 times too large) and is within 2 % of FAO Example 8 (32.2)",
      abs(_tot / _closed - 1) < 3e-3 and abs(_tot / 32.2 - 1) < 0.02)
check("Beer-Lambert beam: tau = 0 returns the solar constant; tau = 0.3 at the zenith is 1367 exp(-0.3)", abs(_SR.beer_lambert_model(90, 0) - 1367) < 1e-6 and abs(_SR.beer_lambert_model(90, 0.3) / (1367 * _np.exp(-0.3)) - 1) < 1e-9)
hub.rows[:] = rows                                           # back to the shared locus table
# Spectroscopy tools: known-answer checks. Appended to tests/test_server_tools.py after the pp_ checks (uses c, H, hub, check, _np, _tab).
from scipy.special import voigt_profile as _vp
_X = _np.linspace(0, 100, 501)
_base = 0.02 * _X + 1.0
_ys = _base + 3 * _np.exp(-(_X - 30) ** 2 / 8) + 2 * _np.exp(-(_X - 70) ** 2 / 18)
hub.rows[:] = [{"x": repr(float(a_)), "y": repr(float(b_))} for a_, b_ in zip(_X, _ys)]
_rb = c.post("/api/tools/run", headers=H, json={"tool": "spec_baseline", "params": {"intensity": "y", "x": "x", "lam": "1000000", "p": "0.001", "niter": "20"}}).json()
_tb = [b for b in _rb["blocks"] if b["type"] == "table"][1]["rows"]
_zb = _np.array([float(r_[2]) for r_ in _tb])
check("baseline: an exact straight baseline under two Gaussians is recovered to within 0.01 (Eilers and Boelens)", _np.abs(_zb - _base).max() < 0.01)
_cb = _np.array([float(r_[3]) for r_ in _tb])
check("baseline: the corrected spectrum keeps the peak heights (3 and 2 within 0.02)", abs(_cb[150] - 3) < 0.02 and abs(_cb[350] - 2) < 0.02)
hub.rows[:] = [{"y": repr(float(b_))} for b_ in _base]
_rl = c.post("/api/tools/run", headers=H, json={"tool": "spec_baseline", "params": {"intensity": "y", "x": "(none: use the point number)", "lam": "100000", "p": "0.1", "niter": "10"}}).json()
_zl = _np.array([float(r_[2]) for r_ in [b for b in _rl["blocks"] if b["type"] == "table"][1]["rows"]])
check("baseline: a pure straight line is its own baseline, ends included (the second-difference penalty has no end effect)", _np.abs(_zl - _base).max() < 1e-6)

# Savitzky-Golay: exact on polynomials, with exact derivatives in x units, ends included
_t = _np.linspace(-2, 3, 121); _dx = _t[1] - _t[0]
_pol = 1 + 2 * _t - 0.5 * _t ** 2 + 0.3 * _t ** 3
for _d, _ref in ((0, _pol), (1, 2 - _t + 0.9 * _t ** 2), (2, -1 + 1.8 * _t)):
    hub.rows[:] = [{"t": repr(float(a_)), "y": repr(float(b_))} for a_, b_ in zip(_t, _pol)]
    _rs = c.post("/api/tools/run", headers=H, json={"tool": "spec_savgol", "params": {"intensity": "y", "x": "t", "window": "11", "order": "3", "deriv": str(_d)}}).json()
    _got = _np.array([float(r_[2]) for r_ in [b for b in _rs["blocks"] if b["type"] == "table"][1]["rows"]])
    check("savgol: a cubic is returned exactly at derivative order %d (window 11, order 3)" % _d, _np.abs(_got - _ref).max() < 1e-4 * max(1, _np.abs(_ref).max()))
hub.rows[:] = [{"t": repr(float(a_)), "y": repr(float(b_))} for a_, b_ in zip(_t, _pol)]
_bad = c.post("/api/tools/run", headers=H, json={"tool": "spec_savgol", "params": {"intensity": "y", "x": "t", "window": "5", "order": "5", "deriv": "0"}})
check("savgol: a window no longer than the order is refused", _bad.status_code >= 400 or "error" in _bad.json())

# peak fitting: recover known parameters and areas
def _peaks(model, ys, **k):
    hub.rows[:] = [{"x": repr(float(a_)), "y": repr(float(b_))} for a_, b_ in zip(_xp, ys)]
    r_ = c.post("/api/tools/run", headers=H, json={"tool": "spec_peaks", "params": dict(intensity="y", x="x", model=model, npeaks=k.get("n", "1"), prominence="0.05")}).json()
    return [b for b in r_["blocks"] if b["type"] == "table"][1]["rows"]
_xp = _np.linspace(0, 100, 1001)
_tg = _peaks("Gaussian", 4.0 * _np.exp(-(_xp - 42.0) ** 2 / (2 * 2.5 ** 2)))[0]
check("peaks: Gaussian position 42, height 4, FWHM 2 sqrt(2 ln 2) * 2.5 = 5.8871, area 4 * 2.5 * sqrt(2 pi) = 25.066",
      abs(float(_tg[1]) - 42) < 1e-3 and abs(float(_tg[2]) - 4) < 1e-3 and abs(float(_tg[3]) - 2 * (2 * _np.log(2)) ** 0.5 * 2.5) < 1e-3 and abs(float(_tg[4]) - 4 * 2.5 * (2 * _np.pi) ** 0.5) < 1e-2)
_tl = _peaks("Lorentzian", 3.0 / (1 + ((_xp - 60.0) / 1.8) ** 2))[0]
check("peaks: Lorentzian position 60, height 3, FWHM 2 gamma = 3.6, area pi gamma height = 16.965",
      abs(float(_tl[1]) - 60) < 1e-3 and abs(float(_tl[2]) - 3) < 1e-3 and abs(float(_tl[3]) - 3.6) < 2e-3 and abs(float(_tl[4]) - 3 * _np.pi * 1.8) < 1e-2)
_sg_, _eta = 2.0, 0.3
_gm = (2 * _np.log(2)) ** 0.5 * _sg_
_pv = 5.0 * (_eta / (1 + ((_xp - 50.0) / _gm) ** 2) + (1 - _eta) * _np.exp(-(_xp - 50.0) ** 2 / (2 * _sg_ ** 2)))
_xl = _np.linspace(-5000, 5000, 4000001)
_tp_ = _peaks("Pseudo-Voigt", _pv)[0]
check("peaks: pseudo-Voigt shares one FWHM; eta 0.3, FWHM 2 sqrt(2 ln 2) * 2 = 4.7096 and the area equal the analytic integral (checked against numerical integration out to +-5000)",
      abs(float(_tp_[5]) - 0.3) < 1e-3 and abs(float(_tp_[3]) - 2 * _gm) < 2e-3 and abs(float(_tp_[4]) - 5.0 * (_eta * _np.pi * _gm + (1 - _eta) * _sg_ * (2 * _np.pi) ** 0.5)) < 2e-2
      and abs(float(_tp_[4]) - float(_np.trapezoid(5.0 * (_eta / (1 + ((_xl - 50.0) / _gm) ** 2) + (1 - _eta) * _np.exp(-(_xl - 50.0) ** 2 / (2 * _sg_ ** 2))), _xl))) < 2e-2)
_two = 3 * _np.exp(-(_xp - 30) ** 2 / (2 * 3 ** 2)) + 2 * _np.exp(-(_xp - 42) ** 2 / (2 * 3 ** 2))
_r2 = _peaks("Gaussian", _two, n="2")
check("peaks: two overlapping Gaussians (separation 12, sigma 3) give back positions 30 and 42 and heights 3 and 2",
      len(_r2) == 2 and abs(float(_r2[0][1]) - 30) < 0.01 and abs(float(_r2[1][1]) - 42) < 0.01 and abs(float(_r2[0][2]) - 3) < 0.01 and abs(float(_r2[1][2]) - 2) < 0.01)

# the plugin's own Voigt is exact: peak height A, FWHM from the exact profile
import importlib.util as _iu
_sp = T._plugin("spectroscopy_analysis_suite")
_vx = _np.linspace(-20, 20, 4001)
_vv = _sp.PeakFittingEngine.voigt(_vx, 2.0, 0.0, 0.7, 0.5)
_ex = 2.0 * _vp(_vx, 0.7, 0.5) / _vp(0, 0.7, 0.5)
check("plugin Voigt equals the exact convolution (scipy.special.voigt_profile) scaled to height A", _np.abs(_vv - _ex).max() < 1e-12)

# Beer-Lambert conversions and calibration
hub.rows[:] = [{"T": v_} for v_ in ("100", "10", "1", "50", "0")]
_rt = c.post("/api/tools/run", headers=H, json={"tool": "spec_beer", "params": {"column": "T", "mode": "Percent transmittance to absorbance"}}).json()
_tt = [b for b in _rt["blocks"] if b["type"] == "table"][0]["rows"]
check("absorbance: 100 % -> 0, 10 % -> 1, 1 % -> 2, 50 % -> 0.30103, 0 % has none",
      abs(float(_tt[0][1])) < 1e-12 and abs(float(_tt[1][1]) - 1) < 1e-9 and abs(float(_tt[2][1]) - 2) < 1e-9 and abs(float(_tt[3][1]) - 0.30103) < 1e-5 and "undefined" in _tt[4][1])
hub.rows[:] = [{"A": v_} for v_ in ("0", "1", "2", "0.30103")]
_ra = c.post("/api/tools/run", headers=H, json={"tool": "spec_beer", "params": {"column": "A", "mode": "Absorbance to percent transmittance"}}).json()
_ta = [b for b in _ra["blocks"] if b["type"] == "table"][0]["rows"]
check("absorbance: A 0, 1, 2, 0.30103 -> 100, 10, 1, 50 % (round trip)", [round(float(r_[1]), 3) for r_ in _ta] == [100.0, 10.0, 1.0, 50.0])
hub.rows[:] = [{"c": repr(c_), "A": repr(0.01 + 12500.0 * 2 * c_)} for c_ in (1e-5, 2e-5, 4e-5, 6e-5, 8e-5)]
_tc = _tab(c.post("/api/tools/run", headers=H, json={"tool": "spec_calib", "params": {"conc": "c", "absorbance": "A", "path": "2", "fit": "With intercept"}}).json())
_ek = [k_ for k_ in _tc if k_.startswith("Molar absorption")][0]
check("calibration: epsilon 12500 L/(mol cm) at 2 cm, intercept 0.01 and R squared 1 are recovered",
      abs(float(_tc[_ek]) / 12500 - 1) < 1e-6 and abs(float(_tc["Intercept"]) - 0.01) < 1e-9 and abs(float(_tc["R squared"]) - 1) < 1e-9)

# normalisation
_yn = [1.0, 3.0, 5.0, 3.0, 1.0, 0.0]
hub.rows[:] = [{"y": repr(v_)} for v_ in _yn]
def _nrm(m_):
    r_ = c.post("/api/tools/run", headers=H, json={"tool": "spec_normalize", "params": {"intensity": "y", "x": "(none: use the point number)", "method": m_}}).json()
    return _np.array([float(x_[2]) for x_ in [b for b in r_["blocks"] if b["type"] == "table"][1]["rows"]])
_a = _np.array(_yn)
check("normalise: SNV has mean 0 and standard deviation 1; maximum gives 1; unit vector has norm 1; unit area has trapezoid area 1",
      abs(_nrm("Standard normal variate (SNV)").mean()) < 1e-5 and abs(_nrm("Standard normal variate (SNV)").std() - 1) < 1e-5 and abs(_nrm("Maximum = 1").max() - 1) < 1e-9
      and abs(_np.linalg.norm(_nrm("Unit vector length")) - 1) < 1e-5 and abs(_np.trapezoid(_nrm("Unit area")) - 1) < 1e-6)
# ---- Molecular Biology Suite tools (fragment for tests/test_server_tools.py: uses check, c, H, hub, T from that file)
import numpy as _np
import math as _math


def _mrun(tool, params):
    r = c.post("/api/tools/run", headers=H, json={"tool": tool, "params": params})
    return r.status_code, (r.json() if r.status_code == 200 else r.json().get("detail"))


def _mtab(res, i=0):
    return [b for b in res["blocks"] if b["type"] == "table"][i]["rows"]


def _mf(x):
    return float(str(x).replace(",", ""))


# --- listing: the tools exist, belong to the suite, and say what they need on a table that cannot feed them
hub.rows[:] = [{"Sample_ID": "A1", "Zr_ppm": "5"}]
_ml = {x["id"]: x for x in c.get("/api/tools", headers=H).json()}
check("molecular biology tools are listed with the suite and field",
      all(k in _ml and _ml[k]["plugin"] == "Molecular Biology Suite" and _ml[k]["field"] == "Molecular Biology"
          for k in ("mol_oligo", "mol_dilution", "mol_pipette", "mol_qpcr_std", "mol_livak", "mol_zprime", "mol_hemo", "mol_cfu", "mol_doubling")))
check("on a table with no sequences the oligo tool says what it needs, and running it is refused",
      not _ml["mol_oligo"]["available"] and "sequence" in _ml["mol_oligo"]["why"].lower() and _mrun("mol_oligo", {})[0] == 422)

# --- oligo: GC %, length and molecular weight
# Independent mass: the nucleoside masses (ChEBI 17256, 15698, 17172, 17748) joined by n-1 phosphodiester links, each link
# adding H3PO4 (97.995, from the IUPAC weights) and losing two waters (2 x 18.015).
_nuc = {"A": 251.246, "C": 227.220, "G": 267.245, "T": 242.231}
_mw = lambda s: sum(_nuc[b] for b in s) + (len(s) - 1) * (97.995 - 2 * 18.015)
hub.rows[:] = [{"name": "p1", "seq": "ATGCGC"}, {"name": "p2", "seq": "TT"}, {"name": "p3", "seq": "gcgcgcgcgc"}, {"name": "bad", "seq": "ATGX"}]
st, res = _mrun("mol_oligo", {"sequence": "seq"})
_t = _mtab(res)
check("oligo: length, GC % and counts of ATGCGC are 6, 66.67 % and A1 C2 G2 T1", st == 200 and _t[0][1] == "6" and abs(_mf(_t[0][6]) - 66.67) < 0.01
      and _t[0][2:6] == ["1", "2", "2", "1"])
check("oligo: molecular weight equals the sum of ChEBI nucleoside masses plus the phosphodiester links, within 0.05 g/mol, for three oligos",
      all(abs(_mf(_t[i][7]) - _mw(s)) < 0.05 for i, s in ((0, "ATGCGC"), (1, "TT"), (2, "GCGCGCGCGC"))))
check("oligo: pmol per microgram is 1e6 / MW, lower case is accepted and a sequence with an X is left out and said so",
      abs(_mf(_t[0][8]) - 1e6 / _mf(_t[0][7])) < 0.01 * _mf(_t[0][8]) and _t[2][6] == "100" and len(_t) == 3
      and "left out" in [b for b in res["blocks"] if b["type"] == "note"][0]["text"])
check("oligo: one base alone has the mass of its nucleoside (thymidine 242.231) within 0.01",
      all(abs(T._mol_oligo_mw(b) - m) < 0.01 for b, m in _nuc.items()))

# --- dilution
hub.rows[:] = [{"id": "x", "stock": "10", "want": "1", "vol": "50"}, {"id": "y", "stock": "1", "want": "5", "vol": "50"}, {"id": "z", "stock": "2000", "want": "0.5", "vol": "1000"}]
st, res = _mrun("mol_dilution", {"stock": "stock", "target": "want", "volume": "vol"})
_t = _mtab(res)
check("dilution: 10 to 1 in 50 takes 5 of stock and 45 of diluent (factor 10); 2000 to 0.5 in 1000 takes 0.25 and 999.75",
      st == 200 and _mf(_t[0][1]) == 5 and _mf(_t[0][2]) == 45 and _mf(_t[0][3]) == 10 and _mf(_t[2][1]) == 0.25 and _mf(_t[2][2]) == 999.75)
check("dilution: a wanted concentration above the stock is reported as impossible, not as a negative diluent", _t[1][4] == "cannot make" and _t[1][2] == "")

# --- pipette: weighings of water
_rw = lambda t: (998.21 if t == 20 else None)
_f20 = (1 - 0.0012 / 8.0) / (0.99821 - 0.0012)             # uL per mg at 20 C, by hand from NIST SOP 14 Eqn. 1
hub.rows[:] = [{"mg": str(x)} for x in (99.50, 99.90, 99.716, 99.716)]
st, res = _mrun("mol_pipette", {"column": "mg", "unit": "mg", "temp": "20", "target": "100"})
_t = _mtab(res, 0); _d = {r[0]: r[1] for r in _t}
_vols = _np.array([m * _f20 for m in (99.50, 99.90, 99.716, 99.716)])
check("pipette: 1 mg of water at 20 C is 1.0028 uL (between 1.002 and 1.0035) and the mean volume matches the hand calculation",
      st == 200 and 1.002 < _f20 < 1.0035 and abs(_mf(_d["Mean volume, uL"]) - _vols.mean()) < 1e-3 and abs(_mf(_d["Conversion at this temperature, uL per mg"]) - _f20) < 2e-5)
check("pipette: systematic error is the mean minus nominal and the CV is SD over mean",
      abs(_mf(_d["Systematic error, uL (mean - nominal)"]) - (_vols.mean() - 100)) < 1e-3 and abs(_mf(_d["CV, % of mean"]) - 100 * _vols.std(ddof=1) / _vols.mean()) < 1e-3)
st2, res2 = _mrun("mol_pipette", {"column": "mg", "unit": "mg", "temp": "25", "target": "100"})
_f25 = float({r[0]: r[1] for r in _mtab(res2, 0)}["Conversion at this temperature, uL per mg"])
st3, res3 = _mrun("mol_pipette", {"column": "mg", "unit": "mg", "temp": "20.5", "target": "100"})
_f205 = float({r[0]: r[1] for r in _mtab(res3, 0)}["Conversion at this temperature, uL per mg"])
check("pipette: warmer water is lighter, so the same weighing is more volume (25 C > 20.5 C > 20 C)", _f25 > _f205 > _f20)
hub.rows[:] = [{"g": "0.0997"}, {"g": "0.0998"}]
st4, res4 = _mrun("mol_pipette", {"column": "g", "unit": "g", "temp": "20", "target": "100"})
check("pipette: the same weighings in grams give the same volumes (99.7 mg -> 99.98 uL)", abs(_mf(_mtab(res4, 1)[0][2]) - 99.7 * _f20) < 1e-3)
M = T._plugin("molecular_biology_suite")
try:
    M.LiquidHandlingEngine.gravimetric_volume(0.1, 12.0); _oor = False
except ValueError:
    _oor = True
check("pipette: a water temperature outside the 15 to 30 C table is refused instead of silently using 20 C", _oor)
check("pipette: the ISO 8655 limits that could not be verified are not returned", M.LiquidHandlingEngine.iso_8655_limits(100) == (None, None))

# --- qPCR standard curve: a perfect doubling gives slope -3.3219 and 100 %
_q = [1e6, 1e5, 1e4, 1e3, 1e2]
hub.rows[:] = [{"Ct": str(36 - 3.321928094887362 * _math.log10(x)), "copies": str(x)} for x in _q for _ in range(2)]
st, res = _mrun("mol_qpcr_std", {"ct": "Ct", "quantity": "copies", "scale": "Quantity (take log10)"})
_d = {r[0]: r[1] for r in _mtab(res)}
check("qPCR: exact doubling every cycle gives slope -3.3219, E = 2, efficiency 100 % and R squared 1",
      st == 200 and abs(_mf(_d["Slope (Ct per log10 unit)"]) + 3.3219) < 1e-3 and abs(_mf(_d["Amplification per cycle, E = 10^(-1/slope)"]) - 2) < 1e-4
      and abs(_mf(_d["Efficiency, (E - 1) x 100 %"]) - 100) < 0.01 and abs(_mf(_d["R squared"]) - 1) < 1e-9)
hub.rows[:] = [{"Ct": str(20 - 3.58 * _math.log10(x)), "lg": str(_math.log10(x))} for x in (1, 10, 100, 1000, 10000)]
st, res = _mrun("mol_qpcr_std", {"ct": "Ct", "quantity": "lg", "scale": "Already log10"})
_d = {r[0]: r[1] for r in _mtab(res)}
check("qPCR: slope -3.58 on a log10 column gives E = 10^(1/3.58) = 1.9026 (90.26 %)", abs(_mf(_d["Efficiency, (E - 1) x 100 %"]) - (10 ** (1 / 3.58) - 1) * 100) < 0.01)
hub.rows[:] = [{"Ct": str(20 + 3 * _math.log10(x)), "q": str(x)} for x in (1, 10, 100, 1000)]
check("qPCR: Ct that rises with quantity is refused", _mrun("mol_qpcr_std", {"ct": "Ct", "quantity": "q", "scale": "Quantity (take log10)"})[0] == 422)

# --- Livak and Schmittgen 2001, Table 1 (c-myc against GAPDH, kidney against brain): 5.6-fold (5.3 to 6.0), ddCt -2.50, dCt 6.86 and 4.37
_brain = [(30.72, 23.70), (30.34, 23.56), (30.58, 23.47), (30.34, 23.65), (30.50, 23.69), (30.43, 23.68)]
_kid = [(27.06, 22.76), (27.03, 22.61), (27.03, 22.62), (27.10, 22.60), (26.99, 22.61), (26.94, 22.76)]
hub.rows[:] = [{"tissue": "Brain", "cmyc": str(a), "gapdh": str(b)} for a, b in _brain] + [{"tissue": "Kidney", "cmyc": str(a), "gapdh": str(b)} for a, b in _kid]
st, res = _mrun("mol_livak", {"group": "tissue", "target": "cmyc", "reference": "gapdh", "calibrator": "Brain"})
_t = {r[0]: r for r in _mtab(res)}
check("Livak Table 1: dCt of brain 6.86 and of kidney 4.37, SD of dCt 0.17 and 0.10 as printed",
      st == 200 and abs(_mf(_t["Brain"][4]) - 6.86) < 0.005 and abs(_mf(_t["Kidney"][4]) - 4.365) < 0.005 and abs(_mf(_t["Brain"][5]) - 0.17) < 0.006 and abs(_mf(_t["Kidney"][5]) - 0.10) < 0.006)
_lo, _hi = [float(x) for x in _t["Kidney"][8].split(" to ")]
check("Livak Table 1: kidney ddCt -2.50 gives 5.6-fold with the range 5.3 to 6.0; the calibrator is exactly 1",
      abs(_mf(_t["Kidney"][6]) + 2.50) < 0.006 and abs(_mf(_t["Kidney"][7]) - 5.6) < 0.05 and abs(_lo - 5.3) < 0.05 and abs(_hi - 6.0) < 0.05 and _mf(_t["Brain"][7]) == 1)
check("Livak: a calibrator that is not one of the groups is refused", _mrun("mol_livak", {"group": "tissue", "target": "cmyc", "reference": "gapdh", "calibrator": "Liver"})[0] == 422)

# --- Z' factor
hub.rows[:] = [{"pos": str(a), "neg": str(b)} for a, b in ((90, 10), (100, 20), (110, 30))]
st, res = _mrun("mol_zprime", {"positive": "pos", "negative": "neg"})
_d = {r[0]: r[1] for r in _mtab(res)}
check("Z': means 100 and 20, SDs 10 and 10 give 1 - 3 x 20 / 80 = 0.25 and an assay window of 80", st == 200 and abs(_mf(_d["Z' factor"]) - 0.25) < 1e-9 and _mf(_d["Assay window |mean+ - mean-|"]) == 80)
hub.rows[:] = [{"pos": str(a), "neg": str(b)} for a, b in ((0, 5), (10, 15), (20, 25))]
st, res = _mrun("mol_zprime", {"positive": "pos", "negative": "neg"})
check("Z': overlapping controls give 1 - 3 x 20 / 5 = -11, not a value cut off at -1", abs(_mf({r[0]: r[1] for r in _mtab(res)}["Z' factor"]) + 11) < 1e-9)
hub.rows[:] = [{"pos": str(a), "neg": str(a + 0)} for a in (1, 2, 3)]
check("Z': identical means are reported as no separation", {r[0]: r[1] for r in _mtab(_mrun("mol_zprime", {"positive": "pos", "negative": "neg"})[1])}["Z' factor"] == "no separation")

# --- hemocytometer, CFU, doubling time
hub.rows[:] = [{"live": "50", "dead": "10"}, {"live": "100", "dead": "0"}]
st, res = _mrun("mol_hemo", {"live": "live", "dead": "dead", "squares": "4", "dilution": "2"})
_t = _mtab(res)
check("hemocytometer: 50 live + 10 dead in 4 squares, diluted 1:1 with stain, is 2.5e5 viable and 3.0e5 total cells/mL, 83.3 % viable",
      st == 200 and abs(_mf(_t[0][3]) - 2.5e5) < 1e2 and abs(_mf(_t[0][4]) - 3.0e5) < 1e2 and abs(_mf(_t[0][5]) - 83.33) < 0.01)
st, res = _mrun("mol_hemo", {"live": "live", "dead": "(none)", "squares": "1", "dilution": "1"})
check("hemocytometer: 100 cells in one 0.1 uL square, undiluted, is 1.0e6 cells/mL", abs(_mf(_mtab(res)[1][3]) - 1e6) < 1)
hub.rows[:] = [{"n": "150"}, {"n": "30"}]
st, res = _mrun("mol_cfu", {"count": "n", "dilution": "6", "volume": "0.1"})
check("CFU: 150 colonies from 0.1 mL of the 10^-6 dilution is 1.5e9 CFU/mL", st == 200 and abs(_mf(_mtab(res)[0][2]) - 1.5e9) < 1e3)
hub.rows[:] = [{"t": str(t), "N": str(1000 * 2 ** (t / 30.0))} for t in (0, 30, 60, 90, 120)]
st, res = _mrun("mol_doubling", {"time": "t", "count": "N"})
_d = {r[0]: r[1] for r in _mtab(res)}
check("doubling time: N = 1000 x 2^(t/30) gives 30, R squared 1 and N0 1000", st == 200 and abs(_mf(_d["Doubling time (in the time unit of your column)"]) - 30) < 1e-3
      and abs(_mf(_d["R squared of ln(count) against time"]) - 1) < 1e-9 and abs(_mf(_d["Fitted count at time 0"]) - 1000) < 0.01)
hub.rows[:] = [{"t": "0", "N": "0"}, {"t": "30", "N": "1000"}, {"t": "60", "N": "2000"}, {"t": "90", "N": "4000"}]
st, res = _mrun("mol_doubling", {"time": "t", "count": "N"})
check("doubling time: a zero count is left out instead of breaking the fit (30)", st == 200 and abs(_mf({r[0]: r[1] for r in _mtab(res)}["Doubling time (in the time unit of your column)"]) - 30) < 1e-3)

# --- fixed in the plugin: 4PL inverse of a falling curve, quadratic inverse, plate layout edges
F = M.FluorescenceEngine
_A, _B, _C, _D = 1000.0, 50.0, 10.0, 1.5
_y = lambda x: _A + (_B - _A) / (1 + (x / _C) ** _D)
_inv = F.interpolate_concentration(_y(25.0), {"model": "4PL", "A": _A, "B": _B, "C": _C, "D": _D})
check("fluorescence: the inverse of a falling four-parameter curve (A above B) returns the concentration, and a signal outside the asymptotes returns nothing",
      _inv is not None and abs(_inv - 25.0) < 1e-9 and F.interpolate_concentration(2000.0, {"model": "4PL", "A": _A, "B": _B, "C": _C, "D": _D}) is None)
check("fluorescence: the inverse of y = 2x - x^2 at 0.75 is 0.5 (the rising branch)",
      abs(F.interpolate_concentration(0.75, {"model": "quadratic", "a": 0.0, "b": 2.0, "c": -1.0}) - 0.5) < 1e-12)
P = M.PlateLayoutEngine
_lay = P.generate_layout(["a", "b"], 3, "384", True, True)
_e = P.edge_effect_test(None, _lay, "384")
check("plate layout: with edge wells avoided on a 384-well plate no well is called an edge well, and the same layout is balanced",
      not _e["edge_wells"] and len(_e["center_wells"]) == 6 and P.check_balance(_lay)["balanced"])
_lay2 = P.generate_layout(["a"], 36, "384", False, False)          # A01-A24 and B01-B12, filled in order
_e2 = P.edge_effect_test(None, _lay2, "384")
check("plate layout: on a 384-well plate row A and well B01 are edge wells (25) and B02-B12 are not (11); well B12 is not a 96-well edge column here",
      len(_e2["edge_wells"]) == 25 and len(_e2["center_wells"]) == 11 and "B12" in _e2["center_wells"])
check("plate layout: well names parse back to row and column, including the two-letter rows of a 1536-well plate",
      P.parse_well("P24") == (15, 23) and P.parse_well("AF48") == (31, 47) and P.row_label(31) == "AF" and P.row_label(25) == "Z" and P.row_label(26) == "AA")
# ---- Multivariate and Compositional tools (fragment for tests/test_server_tools.py: uses check, c, H, hub, T, _np from that file)
import numpy as _np
import itertools as _itx


def _vrun(tool, params):
    r = c.post("/api/tools/run", headers=H, json={"tool": tool, "params": params})
    return r.status_code, (r.json() if r.status_code == 200 else r.json().get("detail"))


def _vtab(res, i=0):
    return [b for b in res["blocks"] if b["type"] == "table"][i]["rows"]


def _vf(x):
    return float(str(x).replace(",", ""))


_vl = {x["id"]: x for x in c.get("/api/tools", headers=H).json()}
check("multivariate and compositional tools are listed with their plugin and field",
      all(k in _vl for k in ("mv_pca", "mv_lda", "cs_transform", "cs_distance", "cs_pca"))
      and _vl["mv_pca"]["plugin"] == "PCA+LDA Explorer Pro" and _vl["cs_pca"]["plugin"] == "Compositional Data Analysis PRO")
hub.rows[:] = [{"Sample_ID": "A1", "Zr_ppm": "5"}]
_vl = {x["id"]: x for x in c.get("/api/tools", headers=H).json()}
check("on a one-column table the tools say what they need and refuse to run",
      not _vl["mv_pca"]["available"] and not _vl["cs_pca"]["available"] and _vrun("mv_pca", {})[0] == 422 and _vrun("cs_transform", {})[0] == 422)

# --- PCA: constructed data with known scores. Two variables, x = (-2,-1,0,1,2), y = 2x exactly: one component with all the variance.
_x = _np.array([-2.0, -1, 0, 1, 2])
hub.rows[:] = [{"id": "r%d" % i, "x": str(_x[i]), "y": str(2 * _x[i])} for i in range(5)]
st, res = _vrun("mv_pca", {"scaling": "centre only (covariance matrix)", "components": "2"})
_t = _vtab(res, 0)
check("PCA of y = 2x, centred: PC1 holds 100 % of the variance and its eigenvalue is the variance of x + y, 2.5 + 10 = 12.5",
      st == 200 and abs(_vf(_t[0][2]) - 100) < 1e-6 and abs(_vf(_t[0][1]) - 12.5) < 1e-6)
_s = {r[0]: [_vf(v) for v in r[1:]] for r in _vtab(res, 2)}
check("PCA of y = 2x: the PC1 score of the row with x = 2 is 2 sqrt(5) = 4.4721 in size and the loadings are +-(1,2)/sqrt(5)",
      abs(abs(_s["r4"][0]) - 2 * 5 ** 0.5) < 1e-3 and abs(_vf(_vtab(res, 1)[0][1]) - 1 / 5 ** 0.5) < 1e-3 and abs(_vf(_vtab(res, 1)[1][1]) - 2 / 5 ** 0.5) < 1e-3)

# --- PCA on random data against an independent eigendecomposition, covariance and correlation scaling
_r = _np.random.RandomState(3)
_M = _r.randn(40, 4) @ _np.array([[3, 1, 0, 0], [0, 2, 1, 0], [0, 0, 1, 0.5], [0, 0, 0, 0.3]]) + [10, 20, 30, 40]
hub.rows[:] = [{"id": "s%d" % i, "a": str(_M[i, 0]), "b": str(_M[i, 1]), "c": str(_M[i, 2]), "d": str(_M[i, 3])} for i in range(40)]
for _lab, _sc, _std in (("covariance", "centre only (covariance matrix)", False), ("correlation", "standardise (correlation matrix)", True)):
    st, res = _vrun("mv_pca", {"scaling": _sc, "components": "4"})
    _ev = _np.sort(_np.linalg.eigvalsh(_np.corrcoef(_M.T) if _std else _np.cov(_M.T)))[::-1]
    _t = _vtab(res, 0)
    check("PCA %s scaling: eigenvalues equal those of numpy.linalg.eigvalsh of the %s matrix, and the variance shares sum to 100 %%" % (_lab, _lab),
          st == 200 and _np.allclose([_vf(r[1]) for r in _t], _ev, rtol=2e-4) and abs(_vf(_t[-1][3]) - 100) < 1e-3)
    _sc_t = _np.array([[_vf(v) for v in r[1:]] for r in _vtab(res, 2)])
    check("PCA %s scaling: the scores of different components are uncorrelated and their variance is the eigenvalue" % _lab,
          _np.allclose(_np.cov(_sc_t.T), _np.diag(_ev), atol=1e-3 * _ev[0]))

# --- LDA: two well-separated synthetic groups; compare with an independent Fisher derivation
_r = _np.random.RandomState(5)
_A = _r.randn(30, 2) * [1.0, 0.5] + [0, 0]
_B = _r.randn(30, 2) * [1.0, 0.5] + [4, 1]
_P = _np.vstack([_A, _B])
_g = ["grA"] * 30 + ["grB"] * 30
hub.rows[:] = [{"id": "p%d" % i, "grp": _g[i], "u": str(_P[i, 0]), "v": str(_P[i, 1])} for i in range(60)]
st, res = _vrun("mv_lda", {"group": "grp", "priors": "equal", "folds": "5"})
_t = {r[0]: r[1] for r in _vtab(res, 0)}
_m1, _m2 = _A.mean(axis=0), _B.mean(axis=0)
_Sw = ((_A - _m1).T @ (_A - _m1) + (_B - _m2).T @ (_B - _m2)) / 58
_w = _np.linalg.solve(_Sw, _m2 - _m1)                         # Fisher's direction for two groups
_proj = _P @ _w
_thr = (_m1 + _m2) @ _w / 2
_acc = _np.mean((_proj > _thr) == (_np.array(_g) == "grB"))
check("LDA on two separated groups: the accuracy on the same rows equals that of Fisher's direction S_w^-1 (m2 - m1) with the midpoint threshold",
      st == 200 and abs(_vf(_t["Accuracy on the same rows (optimistic), %"]) - 100 * _acc) < 0.01)
_ax = _vtab(res, 2)
_d2 = float((_m2 - _m1) @ _np.linalg.solve(_Sw, _m2 - _m1))   # squared Mahalanobis distance = the between/within ratio of the single axis (equal group sizes: B = n/2 * d d')
check("LDA two groups: the single Fisher axis has between/within ratio (n1 n2 / n) d'S_w^-1 d, the generalised eigenvalue of S_w^-1 B for two groups",
      len(_ax) == 1 and abs(_vf(_ax[0][1]) - (30 * 30 / 60) * _d2) / ((30 * 30 / 60) * _d2) < 1e-3)
_cm = _vtab(res, 1)
check("LDA: cross-validated accuracy is at least 95 % on separated groups and the confusion matrix rows add up to the group sizes (30)",
      _vf(_t["Cross-validated accuracy (5 folds), %"]) >= 95 and all(int(r[1]) + int(r[2]) == int(r[3]) == 30 for r in _cm))

# --- LDA: identical groups (no signal) must not reach high cross-validated accuracy; a 3 class case and priors
_r = _np.random.RandomState(8)
_N = _r.randn(90, 2)
hub.rows[:] = [{"id": "n%d" % i, "grp": "g%d" % (i % 3), "u": str(_N[i, 0]), "v": str(_N[i, 1])} for i in range(90)]
st, res = _vrun("mv_lda", {"group": "grp", "priors": "equal", "folds": "5"})
_t = {r[0]: r[1] for r in _vtab(res, 0)}
check("LDA on three groups drawn from the same distribution: cross-validated accuracy stays near chance (33 %, below 55 %)", st == 200 and _vf(_t["Cross-validated accuracy (5 folds), %"]) < 55)
# priors: a class far smaller than the other, overlapping: proportional priors shift the boundary, so predictions differ from equal priors
_r = _np.random.RandomState(9)
_Q = _np.vstack([_r.randn(90, 1), _r.randn(10, 1) + 1.0])
hub.rows[:] = [{"id": "q%d" % i, "grp": "big" if i < 90 else "small", "u": str(_Q[i, 0]), "v": str(_Q[i, 0] * 0.1 + _r.randn() * 0.5)} for i in range(100)]
_ap = _vrun("mv_lda", {"group": "grp", "priors": "proportional to group size", "folds": "5"})[1]
_ae = _vrun("mv_lda", {"group": "grp", "priors": "equal", "folds": "5"})[1]
_sm = lambda res: int({r[0]: r for r in _vtab(res, 1)}["small"][2])
check("LDA priors: with equal priors more rows are called 'small' than with priors proportional to group size", _sm(_ae) > _sm(_ap))
st, res = _vrun("mv_lda", {"group": "grp", "priors": "equal", "folds": "leave one out"})
check("LDA leave-one-out runs and reports its folds", st == 200 and any("leave-one-out" in r[0] for r in _vtab(res, 0)))
hub.rows[:] = [{"id": "z%d" % i, "grp": "only", "u": str(i), "v": str(i * i)} for i in range(8)]
check("LDA refuses a table with a single group", _vrun("mv_lda", {"group": "grp"})[0] == 422)

# --- compositional: closure, clr sums to zero, scale invariance, ilr isometry, alr, centre and distance
_r = _np.random.RandomState(11)
_C = _r.dirichlet([2, 3, 4, 5, 1], size=12) * 100
hub.rows[:] = [{"Sample_ID": "c%d" % i, "p1": str(_C[i, 0]), "p2": str(_C[i, 1]), "p3": str(_C[i, 2]), "p4": str(_C[i, 3]), "p5": str(_C[i, 4])} for i in range(12)]
_prm = {"parts": "all", "zeros": "stop if any value is 0 or below"}
st, res = _vrun("cs_transform", dict(_prm, transform="closure (percent)", denominator="p5"))
_cl = _np.array([[_vf(v) for v in r[1:]] for r in _vtab(res)])
check("closure: each row sums to 100 and equals the input divided by its total", st == 200 and _np.allclose(_cl.sum(axis=1), 100, atol=1e-3) and _np.allclose(_cl, 100 * _C / _C.sum(axis=1, keepdims=True), rtol=1e-4))
_lg = lambda X: _np.log(X / X.sum(axis=1, keepdims=True))
_clr_ref = _lg(_C) - _lg(_C).mean(axis=1, keepdims=True)
st, res = _vrun("cs_transform", dict(_prm, transform="clr", denominator="p5"))
_cr = _np.array([[_vf(v) for v in r[1:]] for r in _vtab(res)])
check("clr: equals ln(x_i / geometric mean) computed independently, and every row sums to zero", st == 200 and _np.allclose(_cr, _clr_ref, atol=1e-4) and _np.allclose(_cr.sum(axis=1), 0, atol=1e-4))
hub.rows[:] = [dict(r, **{k: str(_vf(v) * 7.3) for k, v in r.items() if k != "Sample_ID"}) for r in hub.rows]
st, res = _vrun("cs_transform", dict(_prm, transform="clr", denominator="p5"))
check("clr does not change when every row is multiplied by a constant (the total does not matter)",
      _np.allclose(_np.array([[_vf(v) for v in r[1:]] for r in _vtab(res)]), _clr_ref, atol=1e-4))
hub.rows[:] = [{"Sample_ID": "c%d" % i, "p1": str(_C[i, 0]), "p2": str(_C[i, 1]), "p3": str(_C[i, 2]), "p4": str(_C[i, 3]), "p5": str(_C[i, 4])} for i in range(12)]
st, res = _vrun("cs_transform", dict(_prm, transform="alr", denominator="p3"))
_al = _np.array([[_vf(v) for v in r[1:]] for r in _vtab(res)])
_ref = _np.log(_C[:, [0, 1, 3, 4]] / _C[:, [2]])
check("alr with p3 as denominator equals ln(p_i / p3) for the other parts, in table order", st == 200 and _np.allclose(_al, _ref, atol=1e-4))
st, res = _vrun("cs_transform", dict(_prm, transform="ilr", denominator="p5"))
_il = _np.array([[_vf(v) for v in r[1:]] for r in _vtab(res)])
_D = _np.sqrt(((_clr_ref[:, None, :] - _clr_ref[None, :, :]) ** 2).sum(axis=2))
_Di = _np.sqrt(((_il[:, None, :] - _il[None, :, :]) ** 2).sum(axis=2))
check("ilr: has D - 1 = 4 coordinates and its Euclidean distances equal the Aitchison distances from the clr (isometry)", st == 200 and _il.shape[1] == 4 and _np.allclose(_Di, _D, atol=2e-4))
_psi = _np.zeros((4, 5))
for _i in range(4):
    _s = 5 - _i - 1
    _psi[_i, _i] = (_s / (1 + _s)) ** 0.5
    _psi[_i, _i + 1:] = -(1 / (_s * (1 + _s))) ** 0.5
check("ilr: the basis rows are orthonormal and sum to zero, and the coordinates equal the clr times the basis transposed",
      _np.allclose(_psi @ _psi.T, _np.eye(4)) and _np.allclose(_psi.sum(axis=1), 0) and _np.allclose(_il, _clr_ref @ _psi.T, atol=1e-4))
# distance and centre
st, res = _vrun("cs_distance", dict(_prm, matrix="8"))
_g = _np.exp(_lg(_C).mean(axis=0)); _g = 100 * _g / _g.sum()
_cen = _np.array([_vf(r[1]) for r in _vtab(res, 0)])
check("centre: the closed geometric mean of the parts, summing to 100", st == 200 and _np.allclose(_cen, _g, rtol=1e-4) and abs(_cen.sum() - 100) < 1e-3)
_Cn = _C / _C.sum(axis=1, keepdims=True)
_dd = lambda x, y: _np.sqrt(sum((_np.log(x[i] / x[j]) - _np.log(y[i] / y[j])) ** 2 for i in range(5) for j in range(5)) / (2 * 5))
_M8 = _np.array([[_vf(v) for v in r[1:]] for r in _vtab(res, 2)])
check("Aitchison distance matrix equals the double-sum formula sqrt(1/(2D) sum_i sum_j (ln(x_i/x_j) - ln(y_i/y_j))^2) for the first 8 rows, with zero diagonal",
      _M8.shape == (8, 8) and all(abs(_M8[i, j] - _dd(_Cn[i], _Cn[j])) < 1e-3 for i in range(8) for j in range(8)) and _np.allclose(_np.diag(_M8), 0))
_dcen = _np.array([_vf(r[1]) for r in _vtab(res, 1)])
check("distance to the centre equals the double-sum distance to the closed geometric mean", all(abs(_dcen[i] - _dd(_Cn[i], _g / 100)) < 2e-4 for i in range(12)))

# --- compositional PCA: centred clr PCA has D - 1 components and its scores match the ilr coordinates' PCA (same variances)
st, res = _vrun("cs_pca", {"scaling": "centre only (Aitchison geometry)", "parts": "all", "zeros": _prm["zeros"]})
_t = _vtab(res, 0)
_evi = _np.sort(_np.linalg.eigvalsh(_np.cov((_clr_ref @ _psi.T).T)))[::-1]
check("compositional PCA (centred clr): 4 components (D - 1) whose variance shares equal those of an independent PCA of the ilr coordinates",
      st == 200 and len(_t) == 4 and _np.allclose([_vf(r[1]) for r in _t], 100 * _evi / _evi.sum(), rtol=2e-3))

# --- zeros: refused by default, replaced by 65 % of the column minimum when asked; sums stay valid
_Z = [dict(r) for r in hub.rows]
_Z[0]["p2"] = "0"
hub.rows[:] = _Z
check("a zero part is refused by default with a message that names the choice", _vrun("cs_transform", dict(_prm, transform="clr", denominator="p5"))[0] == 422)
st, res = _vrun("cs_transform", {"transform": "clr", "denominator": "p5", "parts": "all", "zeros": "replace 0 by 65 % of the column's smallest positive value"})
_zr = _np.array([[_vf(v) for v in r[1:]] for r in _vtab(res)])
_Zc = _C.copy(); _Zc[0, 1] = 0.65 * _C[1:, 1].min()
_zref = _lg(_Zc) - _lg(_Zc).mean(axis=1, keepdims=True)
check("zero replacement: the zero becomes 0.65 x the smallest positive value of its column before the clr, and the note says it", st == 200 and _np.allclose(_zr, _zref, atol=1e-4)
      and "replaced by 65" in [b for b in res["blocks"] if b["type"] == "note"][0]["text"])
check("a negative part is refused", (hub.rows.__setitem__(0, dict(_Z[0], p2="-1")) or _vrun("cs_transform", {"transform": "clr", "denominator": "p5", "parts": "all", "zeros": "replace 0 by 65 % of the column's smallest positive value"})[0]) == 422)
# --- fixed in the plugins
_CSM = T._plugin("compositional_stats_pro")
_o = _CSM.CompositionalStatsProPlugin.__new__(_CSM.CompositionalStatsProPlugin)
_Xp = _np.array([[1.0, 2, 3], [2, 4, 6.5], [1, 1, 1]])
check("plugin clr: rows sum to zero and are unchanged by a row total", _np.allclose(_o._clr(_Xp).sum(axis=1), 0) and _np.allclose(_o._clr(_Xp), _o._clr(_Xp * [[3], [5], [0.1]])))
hub.rows[:] = [{"Sample_ID": "A1", "Zr_ppm": "5"}]
# ---- Spatial Kriging & Density tools (fragment for tests/test_server_tools.py: uses check, c, H, hub, T from that file)
import numpy as _np
import importlib.util as _ilu
from scipy.optimize import minimize as _kr_minimize


def _krun(tool, params):
    r = c.post("/api/tools/run", headers=H, json={"tool": tool, "params": params})
    return r.status_code, (r.json() if r.status_code == 200 else r.json().get("detail"))


def _ktab(res, i=0):
    return [b for b in res["blocks"] if b["type"] == "table"][i]["rows"]


def _kf(x):
    return float(str(x).replace(",", ""))


_KM = T._plugin("spatial_kriging")


# independent models, written out here from the definitions (nugget n, partial sill s, practical range a)
def _kg(h, model, n, s, a):
    if h <= 0:
        return 0.0
    if model == "Spherical":
        u = min(h / a, 1.0)
        return n + s * (1.5 * u - 0.5 * u ** 3)
    if model == "Exponential":
        return n + s * (1 - _np.exp(-3 * h / a))
    return n + s * (1 - _np.exp(-3 * (h / a) ** 2))


# --- listing
hub.rows[:] = [{"Sample_ID": "A1", "Zr_ppm": "5"}]
_kl = {x["id"]: x for x in c.get("/api/tools", headers=H).json()}
check("kriging tools are listed with the suite and field",
      all(k in _kl and _kl[k]["plugin"] == "Spatial Kriging & Density" and _kl[k]["field"] == "GIS & Spatial Science" for k in ("kr_variogram", "kr_grid", "kr_loo", "kr_idw")))
check("on a table without three number columns the kriging tools say what they need and refuse to run",
      not _kl["kr_grid"]["available"] and "three columns" in _kl["kr_grid"]["why"] and _krun("kr_grid", {})[0] == 422)

# --- model definitions: nugget, partial sill, practical range (95 % of the sill: 1 - exp(-3) = 0.9502)
_h = _np.array([0.0, 1.0, 5.0, 10.0, 20.0])
for _m in ("Spherical", "Exponential", "Gaussian"):
    _got = _KM.variogram_model(_h, _m, 0.3, 1.2, 10.0)
    check(f"{_m} model equals the written-out definition, is 0 at h = 0 and tends to the nugget just above 0",
          _np.allclose(_got, [_kg(v, _m, 0.3, 1.2, 10.0) for v in _h], atol=1e-12) and _got[0] == 0.0
          and abs(float(_KM.variogram_model(1e-9, _m, 0.3, 1.2, 10.0)) - 0.3) < 1e-6)
check("practical range: exponential and Gaussian reach 95 % of the partial sill at h = a (1 - e^-3), the spherical reaches the sill exactly",
      abs(float(_KM.variogram_model(10.0, "Exponential", 0, 1, 10.0)) - (1 - _np.exp(-3))) < 1e-12
      and abs(float(_KM.variogram_model(10.0, "Gaussian", 0, 1, 10.0)) - (1 - _np.exp(-3))) < 1e-12
      and float(_KM.variogram_model(10.0, "Spherical", 0.3, 1.2, 10.0)) == 1.5 and float(_KM.variogram_model(99.0, "Spherical", 0.3, 1.2, 10.0)) == 1.5
      and abs(float(_KM.variogram_model(10.0, "Exponential", 0, 1, 10.0)) - 0.9502129) < 1e-6)
check("the exponential and Gaussian practical ranges are 3 a' and sqrt(3) a' of the form 1 - exp(-h/a') and 1 - exp(-h^2/a'^2)",
      abs(float(_KM.variogram_model(3 * 7.0, "Exponential", 0, 1, 3 * 7.0)) - (1 - _np.exp(-3))) < 1e-12
      and abs(float(_KM.variogram_model(_np.sqrt(3) * 7.0, "Gaussian", 0, 1, _np.sqrt(3) * 7.0)) - (1 - _np.exp(-(_np.sqrt(3) * 7.0 / 7.0) ** 2))) < 1e-12)

# --- Matheron estimator by hand: points on a line, z = 0, 1, 3, 6; 3 classes of width 1 on [0, 3]
_h1, _g1, _n1 = _KM.experimental_variogram([0, 1, 2, 3], [0, 0, 0, 0], [0, 1, 3, 6], n_bins=3)
# distance 1: diffs 1, 2, 3 -> 0.5 (1 + 4 + 9) / 3 = 7/3; distances 2 (diffs 3, 5) and 3 (diff 6, the largest distance, belongs to the last class): 0.5 (9 + 25 + 36) / 3
check("Matheron estimator by hand: 7/3 at h = 1 from 3 pairs, and 35/3 in the last class that also holds the largest distance (the old code dropped that pair)",
      _np.allclose(_g1, [7 / 3, 35 / 3]) and list(_n1) == [3, 3] and _np.allclose(_h1, [1.0, 7 / 3]))
_rs = _np.random.RandomState(3)
_X, _Y, _Z = _rs.uniform(0, 50, 40), _rs.uniform(0, 50, 40), _rs.normal(size=40)
_hh, _gg, _nn = _KM.experimental_variogram(_X, _Y, _Z, n_bins=8)
_dd = [(_np.hypot(_X[i] - _X[j], _Y[i] - _Y[j]), 0.5 * (_Z[i] - _Z[j]) ** 2) for i in range(40) for j in range(i + 1, 40)]
_mx = max(d for d, _ in _dd)
_ed = _np.linspace(0, _mx, 9)
_okb = True
for b in range(8):
    sel = [(d, q) for d, q in _dd if (_ed[b] <= d < _ed[b + 1]) or (b == 7 and d == _mx)]
    if sel:
        k = int(_np.argmin(abs(_hh - _np.mean([d for d, _ in sel]))))
        _okb = _okb and abs(_gg[k] - _np.mean([q for _, q in sel])) < 1e-12 and _nn[k] == len(sel)
check("Matheron estimator equals a plain double loop over all pairs, class by class, and all 780 pairs are counted", _okb and int(_nn.sum()) == 780)

# --- ordinary kriging against the definition: minimise the error variance with sum(weights) = 1 using the covariance C(h) = sill - gamma(h)
_P = _np.array([[0, 0], [10, 2], [4, 9], [12, 11], [7, 5], [1, 7]], float)
_zp = _np.array([2.0, 3.5, 1.0, 4.0, 2.5, 0.5])
_q = (6.0, 6.5)
for _m in ("Spherical", "Exponential", "Gaussian"):
    _n0, _s0, _a0 = 0.4, 1.5, 14.0
    est, kv, w = _KM.ordinary_kriging_point(_P[:, 0], _P[:, 1], _zp, _q[0], _q[1], _m, _n0, _s0, _a0)
    Cm = lambda h: (_n0 + _s0) - _kg(h, _m, _n0, _s0, _a0) if h > 0 else (_n0 + _s0)
    CC = _np.array([[Cm(_np.hypot(*(_P[i] - _P[j]))) for j in range(6)] for i in range(6)])
    c0 = _np.array([Cm(_np.hypot(*(_P[i] - _np.array(_q)))) for i in range(6)])
    f = lambda lam: (_n0 + _s0) - 2 * lam @ c0 + lam @ CC @ lam
    r = _kr_minimize(f, _np.full(6, 1 / 6), constraints=[{"type": "eq", "fun": lambda lam: lam.sum() - 1}], method="SLSQP", options={"ftol": 1e-14, "maxiter": 500})
    check(f"ordinary kriging ({_m}): weights, estimate and kriging variance equal the minimiser of the error variance under sum = 1 (weights {_np.round(w, 3)[:2]}...)",
          abs(w.sum() - 1) < 1e-12 and _np.allclose(w, r.x, atol=2e-5) and abs(est - r.x @ _zp) < 1e-4 and abs(kv - r.fun) < 1e-7)

# --- exactness at a sample (also with a nugget), constant field, translation of the values
est, kv, w = _KM.ordinary_kriging_point(_P[:, 0], _P[:, 1], _zp, _P[3, 0], _P[3, 1], "Exponential", 0.4, 1.5, 14.0)
check("ordinary kriging is exact at a sample, even with a nugget: weight 1 on it, estimate = its value, variance 0", abs(est - _zp[3]) < 1e-9 and abs(w[3] - 1) < 1e-9 and abs(kv) < 1e-9)
e1 = _KM.ordinary_kriging_point(_P[:, 0], _P[:, 1], _zp, 6.0, 6.5, "Gaussian", 0.2, 1.0, 12.0)
e2 = _KM.ordinary_kriging_point(_P[:, 0], _P[:, 1], _zp * 3 + 100, 6.0, 6.5, "Gaussian", 0.2, 1.0, 12.0)
e3 = _KM.ordinary_kriging_point(_P[:, 0], _P[:, 1], _np.full(6, 7.0), 6.0, 6.5, "Gaussian", 0.2, 1.0, 12.0)
check("kriging a constant field returns the constant; scaling and shifting the values scales and shifts the estimate, and the variance is unchanged",
      abs(e3[0] - 7.0) < 1e-9 and abs(e2[0] - (3 * e1[0] + 100)) < 1e-8 and abs(e2[1] - e1[1]) < 1e-12)
# two samples at x = 0 and 2, target at 1: weights 1/2, 1/2 by symmetry, variance 2 gamma(1) - gamma(2) / 2
_g1v, _g2v = _kg(1.0, "Exponential", 0.1, 1.0, 6.0), _kg(2.0, "Exponential", 0.1, 1.0, 6.0)
e4 = _KM.ordinary_kriging_point([0.0, 2.0], [0.0, 0.0], [10.0, 20.0], 1.0, 0.0, "Exponential", 0.1, 1.0, 6.0)
check("two samples, target midway: estimate 15, weights 1/2, variance 2 gamma(1) - gamma(2)/2 (solved by hand)",
      abs(e4[0] - 15.0) < 1e-12 and _np.allclose(e4[2], [0.5, 0.5]) and abs(e4[1] - (2 * _g1v - _g2v / 2)) < 1e-12)
# the plugin's own per-cell method now follows the chosen model (it used the spherical for all three)
_obj = object.__new__(_KM.SpatialKrigingPlugin)
_obj.variogram_var = types.SimpleNamespace(get=lambda: "Gaussian")
_dn = _np.hypot(_P[:, 0] - 6.0, _P[:, 1] - 6.5)
_pm = _obj._kriging_point(_P[:, 0], _P[:, 1], _zp, _dn, 0.4, 1.5, 14.0)
_ps = _obj._kriging_point(_P[:, 0], _P[:, 1], _zp, _dn, 0.4, 1.5, 14.0, model="Spherical")
check("the plugin's kriging cell follows the selected variogram model (Gaussian differs from Spherical and equals the direct solution)",
      abs(_pm - _KM.ordinary_kriging_point(_P[:, 0], _P[:, 1], _zp, 6.0, 6.5, "Gaussian", 0.4, 1.5, 14.0)[0]) < 1e-9 and abs(_pm - _ps) > 1e-4)

# --- inverse distance weighting by hand: samples 10 and 20 at distances 1 and 3, power 2: (10/1 + 20/9) / (1 + 1/9) = 11.0
check("IDW by hand: 10 at distance 1 and 20 at distance 3, power 2, gives (10 + 20/9) / (1 + 1/9) = 11.0; a sample location returns its value exactly",
      abs(_KM.idw_point([1.0, 3.0], [10.0, 20.0], 2.0) - 11.0) < 1e-12 and _KM.idw_point([0.0, 3.0], [10.0, 20.0], 2.0) == 10.0
      and abs(_KM.idw_point([2.0, 2.0], [10.0, 20.0], 3.0) - 15.0) < 1e-12)

# --- parameter recovery
for _m, (_n, _s, _a) in (("Spherical", (0.2, 1.0, 30.0)), ("Exponential", (0.0, 2.0, 40.0)), ("Gaussian", (0.5, 1.5, 25.0))):
    _hx = _np.linspace(2, 60, 25)
    _pr, _ok = _KM.fit_variogram(_hx, _np.array([_kg(v, _m, _n, _s, _a) for v in _hx]), _m)
    check(f"{_m}: the fit recovers nugget {_n}, partial sill {_s}, practical range {_a} from model values without noise", _ok and _np.allclose(_pr, [_n, _s, _a], rtol=1e-3, atol=1e-4))

# --- recovery from a simulated field (fixed seed): spherical, nugget 0.1, partial sill 1.0, range 30, 400 points on 100 x 100
_rs = _np.random.RandomState(11)
_sx, _sy = _rs.uniform(0, 100, 400), _rs.uniform(0, 100, 400)
_dm = _np.hypot(_sx[:, None] - _sx[None, :], _sy[:, None] - _sy[None, :])
_Cs = 1.1 - _np.vectorize(lambda h: _kg(h, "Spherical", 0.1, 1.0, 30.0))(_dm)
_Cs[_np.diag_indices(400)] = 1.1
_sz = _np.linalg.cholesky(_Cs + 1e-9 * _np.eye(400)) @ _rs.normal(size=400)
_hs, _gs, _ns = _KM.experimental_variogram(_sx, _sy, _sz, 15, max_dist=50.0)
_ps, _oks = _KM.fit_variogram(_hs, _gs, "Spherical")
check(f"fit to a simulated spherical field (seed 11, 400 points): nugget < 0.5, total sill within 50 % of 1.1, range within 40 % of 30 (got {_np.round(_ps, 2)})",
      _oks and _ps[0] < 0.5 and abs(_ps[0] + _ps[1] - 1.1) < 0.55 and abs(_ps[2] - 30) < 12)
hub.rows[:] = [{"E": str(round(a, 3)), "N": str(round(b, 3)), "Zn": str(round(d, 4))} for a, b, d in zip(_sx, _sy, _sz)]
st, res = _krun("kr_variogram", {"x": "E", "y": "N", "value": "Zn", "model": "Spherical", "classes": "15"})
_pt = {r[0]: r[1] for r in _ktab(res, 0)}
check("variogram tool: model, fitted range and pair count (400 x 399 / 2 = 79800 pairs) are shown; nugget + partial sill = total sill",
      st == 200 and _pt["Model"] == "Spherical" and abs(_kf(_pt["Total sill (nugget + partial sill)"]) - (_kf(_pt["Nugget"]) + _kf(_pt["Partial sill"]))) < 0.01 * _kf(_pt["Total sill (nugget + partial sill)"])
      and "79800 pairs" in res["blocks"][0]["text"] and sum(int(r[2]) for r in _ktab(res, 1)) == 79800)

# --- the tools on a small table against the independent solution
_pts = [(0, 0, 1.0), (10, 0, 2.0), (0, 10, 3.0), (10, 10, 2.5), (5, 5, 4.0), (3, 8, 3.2), (8, 3, 1.8), (6, 9, 3.6), (2, 4, 2.2), (9, 7, 2.9), (4, 1, 1.6), (7, 6, 3.3)]
hub.rows[:] = [{"x": str(a), "y": str(b), "v": str(d)} for a, b, d in _pts]
_xa, _ya, _za = [_np.array(t) for t in zip(*_pts)]
_hf, _gf, _nf = _KM.experimental_variogram(_xa, _ya, _za, 8)
_pf, _okf = _KM.fit_variogram(_hf[_hf > 0], _gf[_hf > 0], "Exponential")
_gk = lambda h: _kg(h, "Exponential", *_pf)
st, res = _krun("kr_grid", {"x": "x", "y": "y", "value": "v", "model": "Exponential", "classes": "8", "neighbors": "16", "grid": "10"})
_t = _ktab(res, 1)
_okg = st == 200 and len(_t) == 100
for r in _t[:100:7]:
    px, py = _kf(r[0]), _kf(r[1])
    d = _np.hypot(_xa[:, None] - _xa[None, :], _ya[:, None] - _ya[None, :])
    A = _np.zeros((13, 13)); A[:12, :12] = _np.vectorize(_gk)(d); A[:12, 12] = 1; A[12, :12] = 1
    b = _np.append(_np.array([_gk(_np.hypot(_xa[i] - px, _ya[i] - py)) for i in range(12)]), 1.0)
    sol = _np.linalg.solve(A, b)
    ev, vv = sol[:12] @ _za, sol[:12] @ b[:12] + sol[12]
    _okg = _okg and abs(_kf(r[2]) - ev) <= 2e-3 * max(1, abs(ev)) and abs(_kf(r[3]) - vv) <= 2e-3 * max(1, abs(vv)) + 1e-6
check("kriging grid tool (12 samples, 16 neighbours = all): estimate and kriging variance at 15 cells equal an independent numpy solution of the kriging system", _okg)
_ev = [_kf(r[2]) for r in _t]
check("kriging grid tool: corner cell on a sample returns its value with variance 0; the kriging variance is never negative",
      abs(_kf(_t[0][2]) - 1.0) < 1e-3 and abs(_kf(_t[0][3])) < 1e-3 and min(_kf(r[3]) for r in _t) > -1e-6)
st, res = _krun("kr_idw", {"x": "x", "y": "y", "value": "v", "power": "2", "neighbors": "16", "grid": "10"})
_t = _ktab(res, 1)
_okd = st == 200 and len(_t) == 100
for r in _t[:100:7]:
    px, py = _kf(r[0]), _kf(r[1])
    dd = _np.hypot(_xa - px, _ya - py)
    ev = _za[int(_np.argmin(dd))] if dd.min() == 0 else ((_za / dd ** 2).sum() / (1 / dd ** 2).sum())
    _okd = _okd and abs(_kf(r[2]) - ev) <= 1e-3 * max(1, abs(ev))
check("IDW tool: 15 grid cells equal an independent inverse-distance calculation over all samples, and every estimate lies between the lowest and highest sample", _okd and all(1.0 <= _kf(r[2]) <= 4.0 for r in _t))
# leave-one-out against an independent loop
st, res = _krun("kr_loo", {"x": "x", "y": "y", "value": "v", "model": "Exponential", "classes": "8", "neighbors": "16"})
_sm = {r[0]: _kf(r[1]) for r in _ktab(res, 0)}
_er = []
for i in range(12):
    j = [m for m in range(12) if m != i]
    d = _np.hypot(_xa[j][:, None] - _xa[j][None, :], _ya[j][:, None] - _ya[j][None, :])
    A = _np.zeros((12, 12)); A[:11, :11] = _np.vectorize(_gk)(d); A[:11, 11] = 1; A[11, :11] = 1
    b = _np.append(_np.array([_gk(_np.hypot(_xa[m] - _xa[i], _ya[m] - _ya[i])) for m in j]), 1.0)
    _er.append(_np.linalg.solve(A, b)[:11] @ _za[j] - _za[i])
_er = _np.array(_er)
check("leave-one-out tool: mean error, mean absolute error and RMSE equal an independent loop that solves the system without each sample",
      st == 200 and abs(_sm["Mean error"] - _er.mean()) < 2e-3 * max(1, abs(_er.mean())) + 1e-4 and abs(_sm["Mean absolute error"] - abs(_er).mean()) < 2e-3
      and abs(_sm["Root mean squared error"] - _np.sqrt((_er ** 2).mean())) < 2e-3 and _sm["Samples predicted"] == 12)

# --- refusals
hub.rows[:] = [{"x": str(a), "y": str(b), "v": str(d)} for a, b, d in _pts] + [{"x": "0", "y": "0", "v": "9"}]
check("two samples at the same place are refused, with the reason", _krun("kr_grid", {"x": "x", "y": "y", "value": "v"})[0] == 422 and "same x and y" in _krun("kr_grid", {"x": "x", "y": "y", "value": "v"})[1])
hub.rows[:] = [{"x": str(a), "y": str(b), "v": str(d)} for a, b, d in _pts]
check("the same column chosen twice is refused", _krun("kr_variogram", {"x": "x", "y": "x", "value": "v"})[0] == 422)
hub.rows[:] = [{"x": str(i * 0.01), "y": str((i * 7919) % 1000 * 0.01), "v": str(i % 17)} for i in range(1600)]
check("more points than the phone limit (1500) are refused", _krun("kr_idw", {"x": "x", "y": "y", "value": "v"})[0] == 422)
hub.rows[:] = [{"Sample_ID": "A1", "Zr_ppm": "5"}]
# ---- Structural Suite tools (fragment for tests/test_server_tools.py: uses check, c, H, hub, T, app, _np from that file)
import numpy as _np
import math as _math


def _sxrun(tool, params):
    r = c.post("/api/tools/run", headers=H, json={"tool": tool, "params": params})
    return r.status_code, (r.json() if r.status_code == 200 else r.json().get("detail"))


def _sxtab(res, i=0):
    return [b for b in res["blocks"] if b["type"] == "table"][i]["rows"]


def _sxkv(res):
    return {r[0]: r[1] for r in _sxtab(res)}


def _sxf(x):
    return float(str(x).replace(",", ""))


def _sxnote(res):
    return [b for b in res["blocks"] if b["type"] == "note"][0]["text"]


_SXM = T._plugin("structural_suite")
_SX = _SXM.StructMath
_sxl = {x["id"]: x for x in c.get("/api/tools", headers=H).json()}
_SXIDS = ("st_planes", "st_fisher", "st_tensor", "st_angle", "st_apparent", "st_rose")
hub.rows[:] = [{"Sample_ID": "A1", "Zr_ppm": "5"}]
_sxl = {x["id"]: x for x in c.get("/api/tools", headers=H).json()}
check("structural tools are listed with the suite and field", all(k in _sxl and _sxl[k]["plugin"] == "Structural Suite" and _sxl[k]["field"] == "Structural Geology" for k in _SXIDS))
check("a table of one column cannot feed the angle tool and running it is refused", not _sxl["st_angle"]["available"] and _sxrun("st_angle", {})[0] == 422)

# --- projections: bugs fixed in the plugin (the equal-area net had the vertical line on the primitive circle)
_E = _SXM.StructuralSuitePlugin
_ex, _ey = _E.equal_area(_np.array([90.0, 0.0, 0.0]), _np.array([0.0, 90.0, 180.0]))
check("equal area: a vertical line is at the centre, a horizontal line to the east at (1, 0), to the south at (0, -1)",
      abs(_ex[0]) < 1e-12 and abs(_ey[0]) < 1e-12 and abs(_ex[1] - 1) < 1e-12 and abs(_ey[1]) < 1e-12 and abs(_ex[2]) < 1e-12 and abs(_ey[2] + 1) < 1e-12)
_ax, _ay = _E.equal_angle(_np.array([90.0, 0.0, 45.0]), _np.array([0.0, 270.0, 0.0]))
check("equal angle: a vertical line is at the centre, a horizontal line to the west at (-1, 0), a 45 degree plunge to the north at tan(22.5) = 0.4142",
      abs(_ax[0]) < 1e-12 and abs(_ax[1] + 1) < 1e-12 and abs(_ay[2] - _math.tan(_math.radians(22.5))) < 1e-12)
_cs = _np.radians([0, 20, 40, 60, 80, 90])                                    # angle from the vertical
_r = _np.array([_E.equal_area(90 - _math.degrees(a), 0.0)[1] for a in _cs])
_ratio = [(_np.pi * (_r[i + 1] ** 2 - _r[i] ** 2)) / (2 * _np.pi * (_np.cos(_cs[i]) - _np.cos(_cs[i + 1]))) for i in range(5)]
check("equal area: every ring has the same ratio of net area to solid angle on the sphere (1/2)", all(abs(q - 0.5) < 1e-12 for q in _ratio))
_h = 1e-6
for _c0 in (10.0, 50.0, 80.0):
    _rad = (_E.equal_angle(90 - (_c0 + _h), 0.0)[1] - _E.equal_angle(90 - (_c0 - _h), 0.0)[1]) / (2 * _np.radians(_h))
    _acr = _E.equal_angle(90 - _c0, 0.0)[1] / _math.sin(_math.radians(_c0))
    check(f"equal angle: the scale along a radius equals the scale across a ring at {_c0:.0f} degrees from the vertical (conformal)", abs(_rad - _acr) < 1e-6)

# --- plane conversions
_ve = _SX.vec(*_SX.pole_of_plane(90, 30)); _dv = _SX.vec(180, 30); _sv = _SX.vec(90, 0)
check("a plane striking 90 and dipping 30 dips south; its pole is trend 0 plunge 60 and is at right angles to both the strike line and the dip line",
      _SX.dip_direction(90) == 180 and _SX.pole_of_plane(90, 30) == (0.0, 60.0) and abs(float(_ve @ _dv)) < 1e-12 and abs(float(_ve @ _sv)) < 1e-12)
for _st, _dp in ((0, 45), (200, 40), (333, 80), (90, 90), (10, 5)):
    _g = _SX.great_circle(_st, _dp, 91)
    _n = _SX.vec(*_SX.pole_of_plane(_st, _dp))
    _xy = _np.array([_E.equal_area(_np.degrees(_np.arcsin(_np.clip(q[2], -1, 1))), _np.degrees(_np.arctan2(q[1], q[0]))) for q in _g])
    _step = float(_np.max(_np.hypot(_np.diff(_xy[:, 0]), _np.diff(_xy[:, 1]))))
    check(f"great circle of {_st}/{_dp}: every point lies in the plane (n . v = 0), below the horizontal, and the curve has no jump across the net",
          float(_np.max(_np.abs(_g @ _n))) < 1e-12 and float(_g[:, 2].min()) > -1e-12 and _step < 0.1)
_sxp = _SXM.StructuralSuitePlugin(app)
_sxp.planes = [{"sample_id": "a", "strike": 250.0, "dip": 40.0}]
_sxp._update_poles()
check("the plugin's own pole of a plane striking 250 and dipping 40 is trend 160 plunge 50 (the old code gave 340)", _sxp.poles[0]["trend"] == 160.0 and _sxp.poles[0]["plunge"] == 50.0)

hub.rows[:] = [{"dd": "180", "dip": "30"}, {"dd": "90", "dip": "90"}, {"dd": "400", "dip": "10"}]
st, res = _sxrun("st_planes", {"azimuth": "dd", "dip": "dip", "format": "Dip direction / dip", "projection": "Equal area (Schmidt)"})
_t = _sxtab(res)
check("planes tool: dip direction 180 / dip 30 is strike 90, pole 0 / 60, and the equal-area point is (0, sqrt(2) sin 15 = 0.3660)",
      st == 200 and _t[0][1] == "90.00" and _t[0][2] == "180.00" and _t[0][4] == "0.00" and _t[0][5] == "60.00" and abs(_sxf(_t[0][9])) < 1e-4 and abs(_sxf(_t[0][10]) - 0.366025) < 1e-4)
check("planes tool: direction cosines of the pole are (cos 60, 0, sin 60) and a row with a direction of 400 is left out and said so",
      abs(_sxf(_t[0][6]) - 0.5) < 1e-4 and abs(_sxf(_t[0][8]) - 0.866025) < 1e-4 and len(_t) == 2 and "left out" in _sxnote(res))
st, res = _sxrun("st_planes", {"azimuth": "dd", "dip": "dip", "format": "Dip direction / dip", "projection": "Equal angle (Wulff)"})
check("planes tool: the equal-angle point of the same pole is tan(15) = 0.2679", abs(_sxf(_sxtab(res)[0][10]) - _math.tan(_math.radians(15))) < 1e-4)

# --- Fisher
hub.rows[:] = [{"t": str(t), "p": "0"} for t in (340, 350, 0, 10, 20)]
st, res = _sxrun("st_fisher", {"azimuth": "t", "angle": "p", "data": "Lines (trend, plunge)", "format": "Strike (right-hand rule) / dip", "conf": "95"})
_d = _sxkv(res)
_R = 1 + 2 * _math.cos(_math.radians(10)) + 2 * _math.cos(_math.radians(20))                  # hand: five unit vectors in a plane
_k = 4 / (5 - _R)
_a = _math.degrees(_math.acos(1 - (5 - _R) / _R * (20 ** 0.25 - 1)))
check("Fisher: five horizontal lines at 340, 350, 0, 10, 20 have R = 1 + 2cos10 + 2cos20 = 4.8490, mean trend 0 plunge 0",
      st == 200 and abs(_sxf(_d["Resultant length R"]) - _R) < 1e-4 and abs(_sxf(_d["Mean direction, plunge (negative = pointing up)"])) < 1e-6
      and min(abs(_sxf(_d["Mean direction, trend"])), abs(_sxf(_d["Mean direction, trend"]) - 360)) < 1e-6)
check("Fisher: k = 4/(5 - R) = 26.5 and the 95 % cone is arccos(1 - ((5 - R)/R)(20^(1/4) - 1)) = 15.1 degrees, worked by hand",
      abs(_sxf(_d["Precision k = (N-1)/(N-R)"]) - _k) < 0.02 and abs(_sxf(_d["95 % confidence cone, alpha"]) - _a) < 0.005 and 15.0 < _a < 15.2)
_rng = _np.random.default_rng(20240607)


def _sxfisher_set(mt, mp, kappa, n):
    mu = _np.log(_np.exp(-kappa) + _rng.random(n) * (_np.exp(kappa) - _np.exp(-kappa))) / kappa      # inverse of the density exp(kappa mu) on [-1, 1]
    ph = _rng.random(n) * 2 * _np.pi
    m = _SX.vec(mt, mp); u = _np.cross(m, [0.0, 0.0, 1.0]); u /= _np.linalg.norm(u); w = _np.cross(m, u)
    s = _np.sqrt(1 - mu ** 2)
    return mu[:, None] * m + (s * _np.cos(ph))[:, None] * u + (s * _np.sin(ph))[:, None] * w, m


_V, _m = _sxfisher_set(40.0, 30.0, 50.0, 20000)
_f = _SX.fisher(_V)
check("Fisher: 20000 synthetic directions from a Fisher distribution with kappa 50 about trend 40 plunge 30 give k within 3 % of 50 and a mean within 0.5 degrees",
      abs(_f["k"] / 50 - 1) < 0.03 and _np.degrees(_np.arccos(min(1.0, float(_f["mean"] @ _m)))) < 0.5)
_hit = 0
for _ in range(2000):
    _V, _m = _sxfisher_set(250.0, 10.0, 30.0, 10)
    _f = _SX.fisher(_V)
    _hit += float(_np.degrees(_np.arccos(min(1.0, float(_f["mean"] @ _m))))) <= _f["alpha"]
check("Fisher: the 95 % cone holds the true mean in 93 to 97 % of 2000 synthetic samples of 10 (kappa 30)", 0.93 <= _hit / 2000 <= 0.97)
hub.rows[:] = [{"t": "0", "p": "0"}, {"t": "180", "p": "0"}]
check("Fisher: two opposite vectors cancel and the tool says so instead of giving a direction", _sxrun("st_fisher", {"azimuth": "t", "angle": "p", "data": "Lines (trend, plunge)", "format": "Strike (right-hand rule) / dip", "conf": "95"})[0] == 422)

# --- orientation tensor, Woodcock K and C
_axes = [(0, 0)] * 6 + [(90, 0)] * 3 + [(0, 90)]                                    # T = diag(0.6, 0.3, 0.1) exactly
hub.rows[:] = [{"t": str(a), "p": str(b)} for a, b in _axes]
st, res = _sxrun("st_tensor", {"azimuth": "t", "angle": "p", "data": "Lines (trend, plunge)", "format": "Strike (right-hand rule) / dip"})
_d = _sxkv(res)
check("tensor: six lines north, three east, one vertical give S = 0.6, 0.3, 0.1, K = ln2/ln3 = 0.6309, C = ln6 = 1.7918 and a girdle class",
      st == 200 and abs(_sxf(_d["S1"]) - 0.6) < 1e-5 and abs(_sxf(_d["S2"]) - 0.3) < 1e-5 and abs(_sxf(_d["S3"]) - 0.1) < 1e-5
      and abs(_sxf(_d["Shape K = ln(S1/S2) / ln(S2/S3)"]) - _math.log(2) / _math.log(3)) < 1e-4 and abs(_sxf(_d["Strength C = ln(S1/S3)"]) - _math.log(6)) < 1e-4
      and _d["Shape class"].startswith("girdle"))
check("tensor: V1 is the north line (0 / 0), V3 the vertical", _d["V1 (trend / plunge)"] == "0.0 / 0.0" and _d["V3 (trend / plunge)"].endswith("/ 90.0"))
hub.rows[:] = [{"t": str((a + 37) % 360), "p": str(b)} for a, b in _axes]
_d2 = _sxkv(_sxrun("st_tensor", {"azimuth": "t", "angle": "p", "data": "Lines (trend, plunge)", "format": "Strike (right-hand rule) / dip"})[1])
check("tensor: turning every line 37 degrees about the vertical leaves S, K and C alone and turns V1 to trend 37",
      _d2["Shape K = ln(S1/S2) / ln(S2/S3)"] == _d["Shape K = ln(S1/S2) / ln(S2/S3)"] and _d2["Strength C = ln(S1/S3)"] == _d["Strength C = ln(S1/S3)"] and _d2["V1 (trend / plunge)"] == "37.0 / 0.0")
hub.rows[:] = [{"s": "90", "d": "90"}] * 6 + [{"s": "180", "d": "90"}] * 3 + [{"s": "0", "d": "0"}]       # the same three poles, given as planes
_d3 = _sxkv(_sxrun("st_tensor", {"azimuth": "s", "angle": "d", "data": "Poles to planes (strike, dip)", "format": "Strike (right-hand rule) / dip"})[1])
check("tensor: the same ten axes given as planes (poles) give the same K and C", _d3["Shape K = ln(S1/S2) / ln(S2/S3)"] == _d["Shape K = ln(S1/S2) / ln(S2/S3)"] and _d3["Strength C = ln(S1/S3)"] == _d["Strength C = ln(S1/S3)"])
hub.rows[:] = [{"t": str(a), "p": str(b)} for a, b in ([(0, 0)] * 4 + [(90, 0)] * 4 + [(0, 90)] * 4)]
_d4 = _sxkv(_sxrun("st_tensor", {"azimuth": "t", "angle": "p", "data": "Lines (trend, plunge)", "format": "Strike (right-hand rule) / dip"})[1])
check("tensor: an even spread over three axes gives S = 1/3 each, C = 0 and K undefined", _d4["Strength C = ln(S1/S3)"] in ("0", "-0") or abs(_sxf(_d4["Strength C = ln(S1/S3)"])) < 1e-9)
check("tensor: K is undefined when all three eigenvalues are equal", _d4["Shape class"] == "undefined" or _d4["Shape K = ln(S1/S2) / ln(S2/S3)"] in ("", "nan"))
_V, _m = _sxfisher_set(120.0, 20.0, 400.0, 3000)
_w, _vv = _SX.orientation_tensor(_V)
_K, _C = _SX.woodcock(_w)
check("tensor: a tight synthetic cluster (kappa 400) has V1 on its mean within 1 degree, S1 near 1, K above 1 and large C",
      _np.degrees(_np.arccos(min(1.0, abs(float(_vv[:, 0] @ _m))))) < 1.0 and _w[0] > 0.99 and _K > 1 and _C > 4)
_u = _np.cross(_SX.vec(300.0, 20.0), [0, 0, 1.0]); _u /= _np.linalg.norm(_u); _wv = _np.cross(_SX.vec(300.0, 20.0), _u)
_G = [_np.cos(f) * _u + _np.sin(f) * _wv for f in _np.linspace(0, _np.pi, 36, endpoint=False)]
_w, _vv = _SX.orientation_tensor(_G)
_gt, _gp = _SX.to_line(_vv[:, 2])
check("tensor: poles evenly round a great circle whose pole is trend 300 plunge 20 give S1 = S2 = 0.5, S3 = 0 and V3 at that pole",
      abs(_w[0] - 0.5) < 1e-9 and abs(_w[1] - 0.5) < 1e-9 and abs(_w[2]) < 1e-9 and abs(_gt - 300) < 1e-6 and abs(_gp - 20) < 1e-6)

# --- fold axis in the plugin: poles of beds that all contain one line lie on a girdle whose pole is that line
_ax = _SX.vec(60.0, 20.0); _u = _np.cross(_ax, [0, 0, 1.0]); _u /= _np.linalg.norm(_u); _wv = _np.cross(_ax, _u)
_sxp.poles = []
for _f in _np.linspace(0.1, 3.0, 9):
    _t, _pl = _SX.to_line(_np.cos(_f) * _u + _np.sin(_f) * _wv)
    _sxp.poles.append({"trend": _t, "plunge": _pl})
_fa, _cone = _sxp._analyze_fold()
check("fold axis: poles of beds that all contain a line at trend 60 plunge 20 give that line back within 0.01 degrees (the old code always returned a horizontal axis) and a mean pole-to-axis angle of 90",
      abs(_fa[0] - 60) < 0.01 and abs(_fa[1] - 20) < 0.01 and abs(_cone - 90) < 1e-6)

# --- angles
hub.rows[:] = [{"t1": "0", "p1": "0", "t2": "90", "p2": "0"}, {"t1": "0", "p1": "0", "t2": "0", "p2": "45"}, {"t1": "10", "p1": "20", "t2": "190", "p2": "-5"}, {"t1": "0", "p1": "90", "t2": "200", "p2": "90"}]
st, res = _sxrun("st_angle", {"kind": "Lines (trend, plunge)", "a1": "t1", "a2": "p1", "b1": "t2", "b2": "p2"})
_t = _sxtab(res)
check("angle between lines: north and east horizontal 90, north horizontal and north plunging 45 is 45, two vertical lines 0; a plunge of -5 leaves the row out",
      st == 200 and _sxf(_t[0][1]) == 90 and abs(_sxf(_t[1][1]) - 45) < 1e-3 and _sxf(_t[2][1]) == 0 and len(_t) == 3 and "left out" in _sxnote(res))
hub.rows[:] = [{"s1": "0", "d1": "90", "s2": "90", "d2": "90"}, {"s1": "0", "d1": "45", "s2": "90", "d2": "45"}, {"s1": "30", "d1": "50", "s2": "30", "d2": "50"}]
st, res = _sxrun("st_angle", {"kind": "Planes (strike, dip)", "a1": "s1", "a2": "d1", "b1": "s2", "b2": "d2"})
_t = _sxtab(res)
check("angle between planes: two vertical planes striking 0 and 90 meet at 90 degrees along a vertical line", st == 200 and abs(_sxf(_t[0][1]) - 90) < 1e-3 and abs(_sxf(_t[0][4]) - 90) < 1e-3)
check("angle between planes: 000/45 and 090/45 meet at 60 degrees along trend 135 plunge atan(1/sqrt2) = 35.26 (by hand from the two poles), and a plane against itself is parallel",
      abs(_sxf(_t[1][1]) - 60) < 1e-3 and abs(_sxf(_t[1][3]) - 135) < 0.01 and abs(_sxf(_t[1][4]) - _math.degrees(_math.atan(1 / _math.sqrt(2)))) < 0.01 and _t[2][3] == "parallel")

# --- apparent dip
hub.rows[:] = [{"s": "30", "d": "60"}, {"s": "100", "d": "45"}]
_ok = True
for _dr in range(0, 360, 10):
    st, res = _sxrun("st_apparent", {"azimuth": "s", "dip": "d", "format": "Strike (right-hand rule) / dip", "direction": str(_dr)})
    _t = _sxtab(res)
    for _row, (_s0, _d0) in zip(_t, ((30, 60), (100, 45))):
        _want = _math.degrees(_math.atan(_math.tan(_math.radians(_d0)) * abs(_math.sin(_math.radians(_dr - _s0)))))
        _ok = _ok and abs(_sxf(_row[3]) - _want) < 1e-3
check("apparent dip: for every direction in steps of 10 degrees the tool matches tan(a) = tan(dip) |sin(direction - strike)|", st == 200 and _ok)
_sa = lambda dr: _sxtab(_sxrun("st_apparent", {"azimuth": "s", "dip": "d", "format": "Strike (right-hand rule) / dip", "direction": str(dr)})[1])[0]
check("apparent dip: along the dip direction (120) it is the true dip 60 and goes down, the opposite way (300) it goes up, along the strike (30) it is level",
      abs(_sxf(_sa(120)[3]) - 60) < 1e-3 and _sa(120)[4].startswith("down") and _sa(300)[4].startswith("up") and _sa(30)[4] == "level")
hub.rows[:] = [{"s": "0", "d": "45"}]
check("apparent dip: a 45 degree dip seen along a section 40 degrees from the strike is atan(sin 40) = 32.73 degrees",
      abs(_sxf(_sxtab(_sxrun("st_apparent", {"azimuth": "s", "dip": "d", "format": "Strike (right-hand rule) / dip", "direction": "40"})[1])[0][3]) - 32.7324) < 1e-3)

# --- rose
hub.rows[:] = [{"az": str(v)} for v in (0, 5, 355, 359.9, 360, 10, 180, 190)]
st, res = _sxrun("st_rose", {"azimuth": "az", "bin": "10", "data": "Directional (trends, wind-like)"})
_t = _sxtab(res); _cn = {r[0]: int(r[1]) for r in _t}
check("rose: 36 bins, 0/5/360 in the first, 10 in the second, 355 and 359.9 in the last, 180 and 190 in their own bins, total 8",
      st == 200 and len(_t) == 36 and _cn["0 to 10"] == 3 and _cn["10 to 20"] == 1 and _cn["350 to 360"] == 2 and _cn["180 to 190"] == 1 and _cn["190 to 200"] == 1 and sum(_cn.values()) == 8)
hub.rows[:] = [{"az": str(v)} for v in (30, 30, 45, 350)]
st, res = _sxrun("st_rose", {"azimuth": "az", "bin": "10", "data": "Axial (strikes, doubled)"})
_cn = [int(r[1]) for r in _sxtab(res)]
check("rose: axial data count each reading again 180 degrees away (30 30 45 350 give 8 counts, 30-40 has 2 and 210-220 has 2, 170-180 has 1) and the diagram is symmetric",
      sum(_cn) == 8 and _cn[3] == 2 and _cn[21] == 2 and _cn[17] == 1 and all(_cn[i] == _cn[i + 18] for i in range(18)))
check("rose: a bin size that does not divide 360 is refused by the plugin instead of dropping the data above the last edge",
      all(_SX.rose_counts([1.0], b).sum() == 1 for b in (5, 10, 15, 20, 30, 45)) and _np.isclose(_SX.rose_counts([350.0, 359.0], 20.0).sum(), 2))
try:
    _SX.rose_counts([1.0], 25.0); _sxbad = False
except ValueError:
    _sxbad = True
check("rose: the bin size 25 is refused", _sxbad)
# ---- Isotope Mixing Models tools (fragment for tests/test_server_tools.py: uses check, c, H, hub, T from that file)
import numpy as _np
import math as _math


def _irun(tool, params):
    r = c.post("/api/tools/run", headers=H, json={"tool": tool, "params": params})
    return r.status_code, (r.json() if r.status_code == 200 else r.json().get("detail"))


def _itab(res, i=0):
    return [b for b in res["blocks"] if b["type"] == "table"][i]["rows"]


def _if(x):
    return float(str(x).replace(",", ""))


def _imix(Rs, Cs, f):                       # mass balance written out independently of the plugin
    num = sum(fi * Ci * Ri for fi, Ci, Ri in zip(f, Cs, Rs))
    return num / sum(fi * Ci for fi, Ci in zip(f, Cs))


hub.rows[:] = [{"Sample_ID": "A1", "Zr_ppm": "5"}]
_il = {x["id"]: x for x in c.get("/api/tools", headers=H).json()}
check("isotope mixing tools are listed with the plugin and field",
      all(k in _il and _il[k]["plugin"] == "Isotope Mixing Models" and _il[k]["field"] == "Isotopes" for k in ("im_binary", "im_hyper", "im_ternary", "im_rayleigh")))
check("on a table with no ratios the binary tool says what it needs and running it is refused",
      not _il["im_binary"]["available"] and "ratio" in _il["im_binary"]["why"].lower() and _irun("im_binary", {})[0] == 422)

# --- binary, with concentrations: Sr, end-members (0.7030, 400 ppm) and (0.7150, 40 ppm), samples at f = 0.1, 0.5, 0.9 of end-member 1
_f = (0.1, 0.5, 0.9)
_rows = [{"id": "EM1", "R": "0.7030", "C": "400"}, {"id": "EM2", "R": "0.7150", "C": "40"}]
for k, fv in enumerate(_f):
    _rows.append({"id": "s%d" % k, "R": repr(_imix([0.7030, 0.7150], [400, 40], [fv, 1 - fv])), "C": repr(fv * 400 + (1 - fv) * 40)})
hub.rows[:] = _rows
st, res = _irun("im_binary", {"ratio": "R", "conc": "C", "em": "first 2 rows"})
_t = _itab(res)
check("binary with concentrations: known fractions 10, 50 and 90 % of end-member 1 are recovered within 0.01 % points",
      st == 200 and len(_t) == 3 and all(abs(_if(_t[i][2]) - 100 * _f[i]) < 0.01 and abs(_if(_t[i][3]) - 100 * (1 - _f[i])) < 0.01 for i in range(3)))
check("binary: the fraction from the concentration agrees (difference below 0.01 % points) and sample names are kept",
      all(abs(_if(_t[i][5])) < 0.01 and abs(_if(_t[i][4]) - 100 * _f[i]) < 0.01 for i in range(3)) and [r[0] for r in _t] == ["s0", "s1", "s2"])
check("binary: with these concentrations the 50 % mixture is far from the straight-line midpoint (the line would say 50 % at 0.7090)",
      abs(_if(_t[1][1]) - 0.7090) > 0.003)
# the same samples read without concentrations (straight line) give a different, wrong fraction: the concentration matters
st, res0 = _irun("im_binary", {"ratio": "R", "conc": "none", "em": "first 2 rows"})
check("binary: ignoring the concentrations on a concentration-weighted mixture gives a different fraction (as the mass balance requires)",
      st == 200 and abs(_if(_itab(res0)[1][2]) - 50) > 5)

# --- binary, deltas (negative values), end-members last, one sample beyond end-member 2
hub.rows[:] = [{"id": "x", "d": "-11"}, {"id": "y", "d": "-1"}, {"id": "e1", "d": "-25"}, {"id": "e2", "d": "-5"}]
st, res = _irun("im_binary", {"ratio": "d", "conc": "none", "em": "last 2 rows"})
_t = _itab(res)
check("binary, deltas: -11 between -25 and -5 is 30 % end-member 1 and 70 % end-member 2",
      st == 200 and abs(_if(_t[0][2]) - 30.0) < 0.001 and abs(_if(_t[0][3]) - 70.0) < 0.001)
check("binary, deltas: -1 lies beyond end-member 2, gives 120 % and -20 %, is flagged and not clipped",
      abs(_if(_t[1][2]) + 20.0) < 0.001 and abs(_if(_t[1][3]) - 120.0) < 0.001 and "outside" in _t[1][4])
hub.rows[:] = [{"id": "e1", "d": "-5"}, {"id": "e2", "d": "-5"}, {"id": "x", "d": "-3"}]
check("binary: two end-members with the same ratio are refused", _irun("im_binary", {"ratio": "d", "conc": "none", "em": "first 2 rows"})[0] == 422)
hub.rows[:] = [{"id": "e1", "d": "-5"}, {"id": "e2", "d": "-9"}, {"id": "x", "d": "-3"}]
check("binary: an unknown end-member choice is refused", _irun("im_binary", {"ratio": "d", "conc": "none", "em": "middle"})[0] == 422)

# --- hyperbola: Sr (x) and Nd (y); end-members (X1 .7030, Y1 .51300, Nd a1 10, Sr b1 400) and (X2 .7150, Y2 .51200, a2 30, b2 40)
_X, _Y, _a, _b = (0.7030, 0.7150), (0.51300, 0.51200), (10.0, 30.0), (400.0, 40.0)
_rows = [{"id": "E1", "Sr": "0.7030", "Nd": "0.51300", "SrC": "400", "NdC": "10"}, {"id": "E2", "Sr": "0.7150", "Nd": "0.51200", "SrC": "40", "NdC": "30"}]
_ff = (0.05, 0.3, 0.5, 0.8)
for k, fv in enumerate(_ff):
    _rows.append({"id": "m%d" % k, "Sr": repr(_imix(_X, _b, [fv, 1 - fv])), "Nd": repr(_imix(_Y, _a, [fv, 1 - fv])), "SrC": "", "NdC": ""})
hub.rows[:] = _rows
st, res = _irun("im_hyper", {"x": "Sr", "y": "Nd", "xconc": "SrC", "yconc": "NdC", "em": "first 2 rows"})
_q = {r[0]: r[1] for r in _itab(res, 0)}
_t = _itab(res, 1)
_cexp = (_a[0] / _b[0]) / (_a[1] / _b[1])
check("hyperbola: curvature c = (a1/b1)/(a2/b2) = (10/400)/(30/40) = 1/30 and the line is called curved",
      st == 200 and abs(_if(_q["Curvature c = (a1/b1) / (a2/b2)"]) - _cexp) < 1e-5 and abs(_cexp - 1 / 30) < 1e-12 and "hyperbola" in _q["Mixing line shape"])
check("hyperbola: known fractions are recovered from the x ratio and from the y ratio (within 0.01 % points) and the two agree",
      len(_t) == 4 and all(abs(_if(_t[i][3]) - 100 * _ff[i]) < 0.01 and abs(_if(_t[i][4]) - 100 * _ff[i]) < 0.01 and abs(_if(_t[i][5])) < 0.01 for i in range(4)))
_im = T._plugin("isotope_mixing_models")
_res = [_im.hyperbola_residual(_imix(_X, _b, [fv, 1 - fv]), _imix(_Y, _a, [fv, 1 - fv]), _X[0], _Y[0], _a[0], _b[0], _X[1], _Y[1], _a[1], _b[1]) for fv in _ff + (0.0, 1.0)]
_scale = abs(_a[1] * _b[0] * _Y[1] * _X[1])
check("hyperbola: the published coefficients (Sohn 2005, eqs. 1-2) vanish on mass-balance mixtures, relative to their size, to 1e-12",
      max(abs(r) for r in _res) / _scale < 1e-12)
_off = _im.hyperbola_residual(0.7090, 0.51250, _X[0], _Y[0], _a[0], _b[0], _X[1], _Y[1], _a[1], _b[1])
check("hyperbola: a point that is not on the mixing curve does not vanish", abs(_off) / _scale > 1e-6)
hub.rows[:] = _rows[:2] + [{"id": "off", "Sr": "0.7090", "Nd": "0.51250", "SrC": "", "NdC": ""}]
st, res = _irun("im_hyper", {"x": "Sr", "y": "Nd", "xconc": "SrC", "yconc": "NdC", "em": "first 2 rows"})
check("hyperbola: a sample off the curve shows a misfit between the fractions from x and from y", st == 200 and abs(_if(_itab(res, 1)[0][5])) > 1)
hub.rows[:] = [{"id": "E1", "Sr": "0.7030", "Nd": "0.51300"}, {"id": "E2", "Sr": "0.7150", "Nd": "0.51200"}, {"id": "m", "Sr": "0.7090", "Nd": "0.51250"}]
st, res = _irun("im_hyper", {"x": "Sr", "y": "Nd", "xconc": "none", "yconc": "none", "em": "first 2 rows"})
_t = _itab(res, 1)
check("hyperbola without concentrations: c = 1, a straight line, and the midpoint is 50 % from both ratios",
      st == 200 and abs(_if(_itab(res, 0)[0][1]) - 1) < 1e-12 and "straight" in _itab(res, 0)[1][1] and abs(_if(_t[0][3]) - 50) < 0.01 and abs(_if(_t[0][4]) - 50) < 0.01)

# --- ternary: Sr 87/86, Nd 143/144 and Pb 206/204 for three end-members, known fractions
_E = [(0.7030, 0.51310, 18.2), (0.7090, 0.51220, 19.4), (0.7180, 0.51190, 17.6)]
_fk = [(0.2, 0.3, 0.5), (0.6, 0.1, 0.3), (1 / 3, 1 / 3, 1 / 3), (0.0, 0.5, 0.5)]
_smp = [tuple(sum(f[i] * _E[i][j] for i in range(3)) for j in range(3)) for f in _fk]
hub.rows[:] = [{"id": "E%d" % (i + 1), "Sr": repr(e[0]), "Nd": repr(e[1]), "Pb": repr(e[2])} for i, e in enumerate(_E)] + \
              [{"id": "t%d" % k, "Sr": repr(s[0]), "Nd": repr(s[1]), "Pb": repr(s[2])} for k, s in enumerate(_smp)]
st, res = _irun("im_ternary", {"a": "Sr", "b": "Nd", "c": "none", "conc": "none", "em": "first 3 rows"})
_t = _itab(res)
check("ternary, two columns: four known fraction sets are recovered within 0.001 % points (exact solve)",
      st == 200 and len(_t) == 4 and all(abs(_if(_t[k][1 + i]) - 100 * _fk[k][i]) < 0.001 for k in range(4) for i in range(3)))
st, res = _irun("im_ternary", {"a": "Sr", "b": "Nd", "c": "Pb", "conc": "none", "em": "first 3 rows"})
_t = _itab(res)
check("ternary, three columns: the same fractions are recovered and the misfit is zero on mixtures",
      st == 200 and all(abs(_if(_t[k][1 + i]) - 100 * _fk[k][i]) < 0.001 for k in range(4) for i in range(3)) and all(abs(_if(_t[k][4])) < 1e-9 for k in range(4)))
check("ternary: the fractions of each sample add to 100 % and the (0, 50, 50) sample is on the triangle edge, not flagged",
      all(abs(sum(_if(_t[k][1 + i]) for i in range(3)) - 100) < 2e-3 for k in range(4)) and _t[3][5] == "")
hub.rows[:] = hub.rows[:3] + [{"id": "off", "Sr": repr(_smp[0][0]), "Nd": repr(_smp[0][1]), "Pb": repr(_smp[0][2] + 1.0)},
                              {"id": "out", "Sr": repr(0.7030 - 0.002), "Nd": repr(0.51310 + 0.0003), "Pb": repr(18.2 + 0.1)}]
st, res = _irun("im_ternary", {"a": "Sr", "b": "Nd", "c": "Pb", "conc": "none", "em": "first 3 rows"})
_t = _itab(res)
check("ternary: a sample off the plane of the end-members has a misfit far above the 1e-12 of exact mixtures", st == 200 and _if(_t[0][4]) > 1e-5)
st, res = _irun("im_ternary", {"a": "Sr", "b": "Nd", "c": "none", "conc": "none", "em": "first 3 rows"})
check("ternary: a sample beyond the triangle is flagged and its fractions are not clipped (one below 0)",
      st == 200 and "outside" in _itab(res)[1][5] and min(_if(x) for x in _itab(res)[1][1:4]) < 0)
_Cc = [30.0, 5.0, 12.0]
_P = [(18.2, 15.50), (19.4, 15.70), (17.6, 15.55)]
_fm = [(0.2, 0.3, 0.5), (0.7, 0.2, 0.1)]
_sm = [tuple(_imix([_P[i][j] for i in range(3)], _Cc, f) for j in range(2)) for f in _fm]
hub.rows[:] = [{"id": "E%d" % (i + 1), "p6": repr(_P[i][0]), "p7": repr(_P[i][1]), "Pb": repr(_Cc[i])} for i in range(3)] + \
              [{"id": "w%d" % k, "p6": repr(s[0]), "p7": repr(s[1]), "Pb": "1"} for k, s in enumerate(_sm)]
st, res = _irun("im_ternary", {"a": "p6", "b": "p7", "c": "none", "conc": "Pb", "em": "first 3 rows"})
_t = _itab(res)
check("ternary with concentrations: known MASS fractions of a concentration-weighted mixture are recovered within 0.001 % points",
      st == 200 and all(abs(_if(_t[k][1 + i]) - 100 * _fm[k][i]) < 0.001 for k in range(2) for i in range(3)))
st, res = _irun("im_ternary", {"a": "p6", "b": "p7", "c": "none", "conc": "none", "em": "first 3 rows"})
check("ternary: without the concentration column the same samples give the concentration-weighted proportions, not the mass fractions",
      st == 200 and abs(_if(_itab(res)[0][1]) - 100 * _fm[0][0]) > 1)
hub.rows[:] = [{"id": "a", "x": "1", "y": "1"}, {"id": "b", "x": "2", "y": "2"}, {"id": "c", "x": "3", "y": "3"}, {"id": "s", "x": "1.5", "y": "1.5"}, {"id": "t", "x": "2.5", "y": "2.5"}]
check("ternary: three end-members on one line are refused", _irun("im_ternary", {"a": "x", "b": "y", "c": "none", "conc": "none", "em": "first 3 rows"})[0] == 422)


# --- Rayleigh: numerical integration of dNh/dNl = alpha Nh/Nl, with Nl falling from 1 to f
def _ray_num(f, alpha, R0=0.01, steps=20000):
    Nl, Nh = 1.0, R0
    dl = (1.0 - f) / steps
    for _ in range(steps):                      # midpoint (RK2) step in Nl
        k1 = alpha * Nh / Nl
        k2 = alpha * (Nh - 0.5 * dl * k1) / (Nl - 0.5 * dl)
        Nh -= dl * k2; Nl -= dl
    return Nh / Nl


hub.rows[:] = [{"f": x} for x in ("1", "0.8", "0.5", "0.2", "0.05")]
st, res = _irun("im_rayleigh", {"fraction": "f", "delta0": "0", "alpha": "1.01"})
_t = _itab(res)
_ok = all(abs(_if(_t[k][2]) - ((_ray_num(fv, 1.01) / 0.01) * 1000 - 1000)) < 1e-3 for k, fv in enumerate((1.0, 0.8, 0.5, 0.2, 0.05)))
check("Rayleigh: the residue delta equals a numerical integration of the isotope balance (alpha 1.01, f from 1 to 0.05) within 0.001 per mil", st == 200 and _ok)
check("Rayleigh: at f = 0.5 and alpha = 1.01 the residue is 1000 (0.5^0.01) - 1000 = -6.9075 per mil",
      abs(_if(_t[2][2]) - (1000 * 0.5 ** 0.01 - 1000)) < 1e-3 and abs(_if(_t[2][2]) + 6.9075) < 1e-3)
_mb = True
for k, fv in enumerate((0.8, 0.5, 0.2, 0.05)):                           # minor-isotope balance: 1 = f R_res/R0 + (1-f) R_acc/R0
    rr = (_if(_t[k + 1][2]) + 1000) / 1000; ra = (_if(_t[k + 1][4]) + 1000) / 1000
    _mb &= abs(fv * rr + (1 - fv) * ra - 1) < 1e-5
check("Rayleigh: mass balance of the minor isotope between residue and accumulated product holds at every f", _mb)
check("Rayleigh: at f = 1 nothing has changed (residue 0) and the instantaneous and accumulated product are both alpha-shifted (10 per mil for 1.01)",
      abs(_if(_t[0][2])) < 1e-9 and abs(_if(_t[0][3]) - 10.0) < 1e-6 and abs(_if(_t[0][4]) - 10.0) < 1e-6)
st, res = _irun("im_rayleigh", {"fraction": "f", "delta0": "5", "alpha": "0.999"})
_t = _itab(res)
check("Rayleigh: the instantaneous product is alpha (delta + 1000) - 1000 for the residue (starting delta 5, alpha 0.999)",
      st == 200 and all(abs(_if(r[3]) - (0.999 * (_if(r[2]) + 1000) - 1000)) < 1e-3 for r in _t) and abs(_if(_t[0][2]) - 5) < 1e-9)
hub.rows[:] = [{"f": "0.0"}, {"f": "1.5"}, {"f": "x"}]
check("Rayleigh: fractions outside 0 to 1 are left out, and with none left the tool refuses", _irun("im_rayleigh", {"fraction": "f", "delta0": "0", "alpha": "1.01"})[0] == 422)
# ---- Uncertainty Propagation Pro tools (fragment for tests/test_server_tools.py: uses check, c, H, hub, T, _np from that file)
import math as _um
import numpy as _unp


def _urun(tool, params):
    r = c.post("/api/tools/run", headers=H, json={"tool": tool, "params": params})
    return r.status_code, (r.json() if r.status_code == 200 else r.json().get("detail"))


def _utab(res, i=0):
    return [b for b in res["blocks"] if b["type"] == "table"][i]["rows"]


def _uf(x):
    return float(str(x).replace(",", ""))


_UP = T._plugin("uncertainty_propagation")

# --- listing and refusal on a table that cannot feed them
hub.rows[:] = [{"Sample_ID": "A1", "Zr_ppm": "5"}]
_ul = {x["id"]: x for x in c.get("/api/tools", headers=H).json()}
check("uncertainty tools are listed with the plugin and field",
      all(k in _ul and _ul[k]["plugin"] == "Uncertainty Propagation Pro" and _ul[k]["field"] == "General" for k in ("un_typea", "un_typeb", "un_budget", "un_mc", "un_mixing")))
check("the budget tool says it needs two number columns on a one-column table and running it is refused",
      not _ul["un_budget"]["available"] and "2 column" in _ul["un_budget"]["why"] and _urun("un_budget", {})[0] == 422)

# --- Student t factors equal GUM Table G.2 (95 % and 99 %, 1 to 20 degrees of freedom)
_t95 = [12.71, 4.30, 3.18, 2.78, 2.57, 2.45, 2.36, 2.31, 2.26, 2.23, 2.20, 2.18, 2.16, 2.14, 2.13, 2.12, 2.11, 2.10, 2.09, 2.09]
_t99 = [63.66, 9.92, 5.84, 4.60, 4.03, 3.71, 3.50, 3.36, 3.25, 3.17, 3.11, 3.05, 3.01, 2.98, 2.95, 2.92, 2.90, 2.88, 2.86, 2.85]
check("coverage factors for 95 % and 99 % at 1 to 20 degrees of freedom equal GUM Table G.2",
      all(abs(_UP.coverage_factor(0.95, v) - a) < 0.0051 and abs(_UP.coverage_factor(0.99, v) - b) < 0.0051 for v, a, b in zip(range(1, 21), _t95, _t99))
      and abs(_UP.coverage_factor(0.95, float("inf")) - 1.96) < 0.001 and abs(_UP.coverage_factor(0.99, 16.7) - 2.92) < 0.0051)

# --- Type A: hand calculation
hub.rows[:] = [{"r": str(v)} for v in (10.0, 10.2, 9.8, 10.1, 9.9)]
st, res = _urun("un_typea", {"column": "r", "coverage": "95"})
_d = {r[0]: r[1] for r in _utab(res)}
_s = _um.sqrt(0.10 / 4)
check("Type A: mean 10, s = sqrt(0.1/4), u = s / sqrt(5), 4 degrees of freedom, k = 2.78 and U = 2.78 u",
      st == 200 and abs(_uf(_d["Mean"]) - 10) < 1e-9 and abs(_uf(_d["Experimental standard deviation s"]) - _s) < 1e-4
      and abs(_uf(_d["Standard uncertainty of the mean s / sqrt(n)"]) - _s / _um.sqrt(5)) < 1e-4 and _d["Degrees of freedom n - 1"] == "4"
      and abs(_uf(_d["Coverage factor k (t, 95 %)"]) - 2.776) < 0.001 and abs(_uf(_d["Expanded uncertainty U = k u"]) - 2.776 * _s / _um.sqrt(5)) < 1e-4)

# --- Type B divisors: analytic, by simulation, and GUM H.1.3.5 / H.1.3.6
hub.rows[:] = [{"a": "1"}, {"a": "0.05"}, {"a": "2"}]
_ub = {}
for _k, _div in (("rectangular", _um.sqrt(3)), ("triangular", _um.sqrt(6)), ("u-shaped", _um.sqrt(2)), ("normal", 3.0)):
    st, res = _urun("un_typeb", {"column": "a", "distribution": _k})
    _ub[_k] = [_uf(r[2]) for r in _utab(res)]
    check("Type B %s: half-width over %.4f for 1, 0.05 and 2" % (_k, _div), st == 200 and all(abs(u - a / _div) < 1e-5 * max(1, a) for u, a in zip(_ub[_k], (1, 0.05, 2))))
check("Type B rectangular reproduces GUM H.1.3.6: 0.05 C gives 0.029 C", abs(_ub["rectangular"][1] - 0.029) < 0.0005)
_rg = _unp.random.default_rng(7)
for _k in ("rectangular", "triangular", "u-shaped"):
    _X = _UP.mc_inputs([0.0], [1.0], _k, 10 ** 6, _rg)
    check("simulated %s draws with half-width u * divisor have standard deviation u (within 0.5 %%) and stay inside the limits" % _k,
          abs(_X.std(ddof=1) - 1) < 0.005 and abs(_X).max() <= _UP.TYPE_B_DIVISORS[_k] * 1.0000001)

# --- budget: GUM H.1 end gauge (lS = 0.05 m = 5e7 nm; contributions 25, 9.7, 2.9 and 16.6 nm; veff 16.7; U99 = 93 nm)
hub.rows[:] = [{"q": "lS", "x": "0", "u": "25", "nu": "18", "c": "1"}, {"q": "d", "x": "0", "u": "9.7", "nu": "25.6", "c": "1"},
               {"q": "dalpha", "x": "0", "u": "0.58e-6", "nu": "50", "c": "-5e6"}, {"q": "dtheta", "x": "0", "u": "0.029", "nu": "2", "c": "-575"}]
st, res = _urun("un_budget", {"estimate": "x", "uncertainty": "u", "dof": "nu", "model": "Sum: y = c1 x1 + c2 x2 + ... (c from a column, otherwise 1)", "coef": "c", "power": "2", "correlation": "0", "coverage": "99"})
_d = {r[0]: r[1] for r in _utab(res, 0)}
_tb = _utab(res, 1)
check("budget on GUM H.1: u_c = 32 nm (31.7), veff = 16.7, k99 = 2.92 and U99 = 93 nm",
      st == 200 and abs(_uf(_d["Combined standard uncertainty u_c(y)"]) - 31.7) < 0.2 and abs(_uf(_d["Effective degrees of freedom (Welch-Satterthwaite)"]) - 16.7) < 0.4
      and abs(_uf(_d["Coverage factor k (99 %)"]) - 2.92) < 0.0051 and round(_uf(_d["Expanded uncertainty U = k u_c"])) == 93)
check("budget on GUM H.1: the four contributions |c| u are 25, 9.7, 2.9 and 16.7 nm and the shares add to 100 %",
      [round(_uf(r[4]), 1) for r in _tb] == [25.0, 9.7, 2.9, 16.7] and abs(sum(_uf(r[5]) for r in _tb) - 100) < 0.1)

# --- budget: GUM H.2 Z = V / I with r(V, I) = -0.36 (plugin function) and 0.236 ohm; the tool at r = -0.4 against GUM Eq. H.8c
_V, _I, _uV, _uI = 4.999, 19.661e-3, 0.0032, 0.0095e-3
_z, _cz = _UP.sensitivities("ratio", [_V, _I])
check("GUM H.2: Z = 254.26 ohm and u_c(Z) = 0.236 ohm with r(V, I) = -0.36 (printed, rounded inputs: within 0.001)", abs(_z - 254.260) < 0.001 and abs(_UP.gum_combine(_cz, [_uV, _uI], [[1, -0.36], [-0.36, 1]]) - 0.236) < 0.001)
hub.rows[:] = [{"x": str(_V), "u": str(_uV)}, {"x": str(_I), "u": str(_uI)}]
st, res = _urun("un_budget", {"estimate": "x", "uncertainty": "u", "dof": "(none)", "model": "Ratio: y = x1 / x2 (first row over second row)", "coef": "(none)", "power": "2", "correlation": "-0.4", "coverage": "95"})
_d = {r[0]: r[1] for r in _utab(res, 0)}
_rel = _um.sqrt((_uV / _V) ** 2 + (_uI / _I) ** 2 - 2 * (_uV / _V) * (_uI / _I) * (-0.4))
check("budget ratio with r = -0.4 equals GUM Eq. H.8c, and infinite degrees of freedom give k = 1.96",
      st == 200 and abs(_uf(_d["Combined standard uncertainty u_c(y)"]) - _z * _rel) < 5e-5 and _d["Effective degrees of freedom (Welch-Satterthwaite)"] == "infinite" and abs(_uf(_d["Coverage factor k (95 %)"]) - 1.96) < 0.001)
# 3 x 3 correlated case of H.2, from the five raw sets of GUM Table H.2: means, s of the means (Eqs 3, 5) and correlations (Eq. 17), then Eq. 16
_Dh = _unp.array([[5.007, 4.994, 5.005, 4.990, 4.999], [19.663e-3, 19.639e-3, 19.640e-3, 19.685e-3, 19.678e-3], [1.0456, 1.0438, 1.0468, 1.0428, 1.0433]])
_x0 = _Dh.mean(1); _Ch = _unp.cov(_Dh) / 5; _ux = _unp.sqrt(_unp.diag(_Ch)); _Rm = _Ch / _unp.outer(_ux, _ux)
_fR = lambda v: v[0] / v[1] * _um.cos(v[2]); _fX = lambda v: v[0] / v[1] * _um.sin(v[2])
_grad = lambda f: [(f(_x0 + _unp.eye(3)[i] * 1e-7 * _x0[i]) - f(_x0 - _unp.eye(3)[i] * 1e-7 * _x0[i])) / (2e-7 * _x0[i]) for i in range(3)]
check("GUM H.2 raw data: the correlations come out as -0.36, 0.86 and -0.65 (Table H.2)", abs(_Rm[0, 1] + 0.36) < 0.01 and abs(_Rm[0, 2] - 0.86) < 0.01 and abs(_Rm[1, 2] + 0.65) < 0.01)
check("GUM H.2 with the three-by-three correlation matrix: R = 127.732 with u_c 0.071 and X = 219.847 with u_c 0.295 (Table H.3, to its rounding)",
      abs(_fR(_x0) - 127.732) < 0.001 and abs(_UP.gum_combine(_grad(_fR), _ux, _Rm) - 0.071) < 0.0015 and abs(_fX(_x0) - 219.847) < 0.001 and abs(_UP.gum_combine(_grad(_fX), _ux, _Rm) - 0.295) < 0.0015)

# --- sensitivity coefficients of the menu models against central differences
_xs = [2.0, 3.0, 5.0]
for _m, _x, _n, _co in (("sum", _xs, None, [1.5, -2.0, 0.5]), ("product", _xs, None, None), ("ratio", [7.0, 2.5], None, None), ("power", [3.0], 2.5, None)):
    _y, _cc = _UP.sensitivities(_m, _x, _n, _co)
    _fd = []
    for i in range(len(_x)):
        hi_, lo_ = list(_x), list(_x)
        hi_[i] += 1e-6; lo_[i] -= 1e-6
        _fd.append((_UP.sensitivities(_m, hi_, _n, _co)[0] - _UP.sensitivities(_m, lo_, _n, _co)[0]) / 2e-6)
    check("sensitivity coefficients of the %s model equal central differences" % _m, all(abs(a - b) < 1e-5 * max(1, abs(a)) for a, b in zip(_cc, _fd)))

# --- common correlation: four unit uncertainties, sum
hub.rows[:] = [{"x": "1", "u": "1"} for _ in range(4)]
_sumM = "Sum: y = c1 x1 + c2 x2 + ... (c from a column, otherwise 1)"
_bp = lambda r: {"estimate": "x", "uncertainty": "u", "dof": "(none)", "model": _sumM, "coef": "(none)", "power": "2", "correlation": r, "coverage": "95"}
st, res = _urun("un_budget", _bp("0")); _u0 = _uf({r[0]: r[1] for r in _utab(res, 0)}["Combined standard uncertainty u_c(y)"])
st2, res2 = _urun("un_budget", _bp("0.5")); _u5 = _uf({r[0]: r[1] for r in _utab(res2, 0)}["Combined standard uncertainty u_c(y)"])
check("sum of four unit uncertainties: u_c = 2 independent and sqrt(4 + 12 * 0.5) with r = 0.5", abs(_u0 - 2) < 1e-9 and abs(_u5 - _um.sqrt(10)) < 1e-3)
check("a common correlation of -0.9 between four inputs is impossible and refused", _urun("un_budget", _bp("-0.9"))[0] == 422)
check("the ratio model with three rows and the power model with two rows are refused",
      _urun("un_budget", dict(_bp("0"), model="Ratio: y = x1 / x2 (first row over second row)"))[0] == 422 and _urun("un_budget", dict(_bp("0"), model="Power: y = x1 ^ n (first row only)"))[0] == 422)

# --- Monte Carlo against JCGM 101 example 9.2 (Y = X1 + X2 + X3 + X4, unit standard uncertainties)
hub.rows[:] = [{"x": "0", "u": "1"} for _ in range(4)]
_mp = lambda **k: dict({"estimate": "x", "uncertainty": "u", "model": _sumM, "coef": "(none)", "power": "2", "distribution": "normal", "correlation": "0", "trials": "1000000", "coverage": "95"}, **k)
st, res = _urun("un_mc", _mp()); _t = _utab(res)
check("Monte Carlo, four Gaussian inputs: u = 2.00 and the 95 % interval is +-3.92 as in JCGM 101 Table 2 (the first-order column gives +-3.92)",
      st == 200 and abs(_uf(_t[1][2]) - 2.0) < 0.01 and abs(_uf(_t[2][2]) + 3.92) < 0.05 and abs(_uf(_t[3][2]) - 3.92) < 0.05 and abs(_uf(_t[3][1]) - 1.96 * 2) < 0.001)
st, res = _urun("un_mc", _mp(distribution="rectangular")); _t = _utab(res)
_ana = 2 * _um.sqrt(3) * (2 - (3 / 5) ** 0.25)
check("Monte Carlo, four rectangular inputs: the interval is +-3.88, the analytic value of JCGM 101 9.2.3.2, not the Gaussian 3.92",
      abs(_ana - 3.88) < 0.005 and abs(_uf(_t[3][2]) - _ana) < 0.04 and abs(_uf(_t[2][2]) + _ana) < 0.04 and abs(_uf(_t[1][2]) - 2.0) < 0.01)
# non-linear: Y = X^2 with X ~ N(1, 1): mean 2, variance 2 s2 (s2 + 2 m2) = 6 (analytic), first order gives 2
hub.rows[:] = [{"x": "1", "u": "1"}]
st, res = _urun("un_mc", _mp(model="Power: y = x1 ^ n (first row only)", power="2")); _t = _utab(res)
check("Monte Carlo of X squared, X normal(1, 1): mean 2 and standard deviation sqrt(6); the first-order value is 2 (not valid here)",
      abs(_uf(_t[0][2]) - 2.0) < 0.02 and abs(_uf(_t[1][2]) - _um.sqrt(6)) < 0.03 and abs(_uf(_t[1][1]) - 2.0) < 1e-9)
# small relative uncertainty: Monte Carlo agrees with first order for a ratio
hub.rows[:] = [{"x": "10", "u": "0.1"}, {"x": "5", "u": "0.05"}]
st, res = _urun("un_mc", _mp(model="Ratio: y = x1 / x2 (first row over second row)")); _t = _utab(res)
check("Monte Carlo of the ratio 10 / 5 with 1 % inputs agrees with the first-order u = 0.02828 within 1.5 %", abs(_uf(_t[1][1]) - _um.sqrt(0.0004 + 0.0004)) < 1e-4 and abs(_uf(_t[1][2]) / _uf(_t[1][1]) - 1) < 0.015)
# correlated normal inputs
hub.rows[:] = [{"x": "0", "u": "1"}, {"x": "0", "u": "1"}]
_sd = lambda r: _uf(_utab(_urun("un_mc", _mp(correlation=r))[1])[1][2])
check("Monte Carlo, two normal inputs: standard deviation of the sum is sqrt(3) with r = 0.5 and 1 with r = -0.5",
      abs(_sd("0.5") - _um.sqrt(3)) < 0.012 and abs(_sd("-0.5") - 1.0) < 0.01)
check("a correlation with rectangular inputs is refused instead of ignored", _urun("un_mc", _mp(correlation="0.5", distribution="rectangular"))[0] == 422)
check("the Monte Carlo interval indices follow JCGM 101 7.7.2 (M = 10, p = 0.8: q = 8, r = 1 -> y(1) to y(9))", _UP.mc_summary(list(range(1, 11)), 0.8)[2:] == (1.0, 9.0))

# --- mixing engine: exact mixture, no truncation, three sources
check("binary mixing: a consumer built as 0.3 of end-member 2 plus the TDF gives 0.3 (arrays too)",
      abs(_UP.mix_binary(-21.0, 9.0, -25, 3, -15, 13, 1, 3) - 0.3) < 1e-12 and abs(float(_UP.mix_binary(_unp.array([-21.0, -21.0]), _unp.array([9.0, 9.0]), -25, 3, -15, 13, 1, 3)[1]) - 0.3) < 1e-12)
check("binary mixing keeps estimates outside 0 to 1: isotope 1 gives 1.2 and isotope 2 gives 0.9, the mean is 1.05 (they were dropped before)",
      abs(_UP.mix_binary(-25 + 12 + 1, 3 + 9 + 3, -25, 3, -15, 13, 1, 3) - 1.05) < 1e-12)
check("binary mixing with equal end-members for one isotope uses the other isotope; with both equal it gives nan",
      abs(_UP.mix_binary(-21.0, 9.0, -20, 3, -20, 13, 1, 3) - 0.3) < 1e-12 and _um.isnan(_UP.mix_binary(-21.0, 9.0, -20, 3, -20, 3, 1, 3)))
_e = [(-26.0, 4.0), (-12.0, 14.0), (-20.0, 18.0)]; _f = _unp.array([0.2, 0.5, 0.3])
_tx = sum(f * e[0] for f, e in zip(_f, _e)) + 1.0; _ty = sum(f * e[1] for f, e in zip(_f, _e)) + 3.0
_f3 = _UP.mix_three_source(_tx, _ty, *_e[0], *_e[1], 1.0, 3.0, em3_13C=_e[2][0], em3_15N=_e[2][1])
check("three-source mixing returns the constructed proportions 0.2, 0.5, 0.3, which add to 1; collinear or missing end-members give no result",
      _unp.allclose(_f3, _f) and abs(_f3.sum() - 1) < 1e-12 and _UP.mix_three_source(0, 0, 0, 0, 1, 1, 0, 0, 2, 2) is None and _UP.mix_three_source(0, 0, 0, 0, 1, 1, 0, 0) is None)

# --- Monte Carlo engine: shared TDF, correlation sign, ellipse scale
_tdf = {"Δ13C_mean": 1.0, "Δ13C_sd": 0.5, "Δ15N_mean": 3.0, "Δ15N_sd": 0.5}
_sd10 = [dict(x=-20.0, y=8.0, x_err=1e-9, y_err=1e-9, em1_13C=-25, em1_15N=3, em2_13C=-15, em2_15N=13) for _ in range(10)]
_mc = _UP.propagate_group(_sd10, _UP.mix_binary, _tdf, True, 0.0, 200000, _unp.random.default_rng(3))
_exp = 0.05 / _um.sqrt(2)
check("ten samples that share one TDF: the standard deviation of the group mean equals that of one sample, 0.05 / sqrt(2) (it was 1 / sqrt(10) of that)",
      abs(_mc["gprop"].std() - _exp) < 0.0015 and abs(_mc["prop"][0].std() - _exp) < 0.0015)
_mc0 = _UP.propagate_group(_sd10, _UP.mix_binary, _tdf, False, 0.0, 1000, _unp.random.default_rng(3))
check("with the TDF held at its mean the proportions have no spread from the TDF", _mc0["gprop"].std() < 1e-6 and abs(_mc0["gprop"].mean() - (((-20 - 1 + 25) / 10) + ((8 - 3 - 3) / 10)) / 2) < 1e-6)
_xa, _ya = _UP.draw_pair(0.0, 0.0, 1.0, 2.0, -0.8, 400000, _unp.random.default_rng(5))
_xb, _yb = _UP.draw_pair(0.0, 0.0, 1.0, 2.0, 0.8, 400000, _unp.random.default_rng(5))
check("drawn pairs have correlation -0.8 and +0.8 and the requested standard deviations (a negative correlation was ignored before)",
      abs(_unp.corrcoef(_xa, _ya)[0, 1] + 0.8) < 0.005 and abs(_unp.corrcoef(_xb, _yb)[0, 1] - 0.8) < 0.005 and abs(_ya.std() - 2) < 0.01 and abs(_xa.std() - 1) < 0.01)
_gz = _unp.random.default_rng(9)
_el = _UP.ellipse_from_means(_gz.normal(0, 1e-3, 200000), _gz.normal(0, 1e-3, 200000), 0.95)
check("ellipse of group means with standard deviation 1e-3 has axes 2 sqrt(5.99 * 1e-6) = 0.0049 (a fixed 1e-6 was added to the covariance below a determinant of 1e-10)",
      abs(_el[2] / 0.004896 - 1) < 0.03 and abs(_el[3] / 0.004896 - 1) < 0.03)
_gc = _gz.multivariate_normal([0, 0], [[1, 0.8], [0.8, 1]], 400000)
_el2 = _UP.ellipse_from_means(_gc[:, 0], _gc[:, 1], 0.95)
check("ellipse for covariance [[1, .8], [.8, 1]]: axes 2 sqrt(5.99 * 1.8) = 6.57 and 2 sqrt(5.99 * 0.2) = 2.19, major axis at 45 degrees",
      abs(_el2[2] - 6.568) < 0.06 and abs(_el2[3] - 2.189) < 0.03 and abs((_el2[4] % 180) - 45) < 1.5)

# --- the mixing tool: analytic spread with and without TDF uncertainty, and the correlation sign
_mxrows = lambda: [{"id": "S%d" % i, "d13C": "-20", "d15N": "8", "e13C": "1", "e15N": "1", "a1": "-25", "b1": "3", "a2": "-15", "b2": "13"} for i in range(10)]
_xp = lambda **k: dict({"x": "d13C", "y": "d15N", "x_err": "e13C", "y_err": "e15N", "em1_x": "a1", "em1_y": "b1", "em2_x": "a2", "em2_y": "b2",
                        "tdf_x": "1", "tdf_x_sd": "0", "tdf_y": "3", "tdf_y_sd": "0", "correlation": "0", "trials": "100000", "coverage": "95"}, **k)
hub.rows[:] = _mxrows()
_gsd = lambda **k: _uf({r[0]: r[1] for r in _utab(_urun("un_mixing", _xp(**k))[1], 0)}["Standard uncertainty of that mean"])
check("mixing tool without the TDF spread: the group mean of ten identical samples has 1 / sqrt(10) of one sample's sd sqrt(2 / 400) (measurement errors are independent per sample)",
      abs(_gsd() * _um.sqrt(10) - _um.sqrt(2 / 400)) < 0.0012)
_ps = lambda r: _uf(_utab(_urun("un_mixing", _xp(correlation=r))[1], 1)[0][3])
check("mixing tool, per-sample standard deviation sqrt((2 + 2 r) / 400) = 0.0224, 0.0707 and 0.0975 for r = -0.9, 0 and 0.9",
      abs(_ps("-0.9") - 0.02236) < 0.0008 and abs(_ps("0") - 0.07071) < 0.0015 and abs(_ps("0.9") - 0.09747) < 0.0015)
_tp = _utab(_urun("un_mixing", _xp(tdf_x_sd="0.5", tdf_y_sd="0.5"))[1], 0)
check("mixing tool with a shared TDF of sd 0.5 on both isotopes: group sd = sqrt(0.05^2 / 2 + 0.0707^2 / 10) = 0.0436 (TDF part not divided by the number of samples)",
      abs(_uf(_tp[1][1]) - _um.sqrt(0.05 ** 2 / 2 + 0.0707 ** 2 / 10)) < 0.002)
check("mixing tool: f from the values is 0.3 + (isotope 1 gives (-20-1+25)/10 = 0.4, isotope 2 gives (8-3-3)/10 = 0.2) = 0.3 for every sample",
      all(abs(_uf(r[1]) - 0.3) < 1e-9 for r in _utab(_urun("un_mixing", _xp())[1], 1)))

# --- the plugin window itself still runs end to end on both models (needs the Tk root of the test file)
import tkinter.messagebox as _umb
_umb.showerror = _umb.showwarning = lambda *a, **k: None
_upl = _UP.IsotopeUncertaintyPro(types.SimpleNamespace(root=root, samples=[], refresh_table=lambda: None))
_udata = [{"Sample_ID": "S%d" % i, "δ13C": -19.5 + 0.3 * i, "δ15N": 9 + 0.2 * i, "δ13C_error": 0.2, "δ15N_error": 0.3} for i in range(6)]
_uok = True
for _mod in ("binary", "three_source"):
    _upl.receive_data(_udata, {"type": "isotope_mixing", "model": _mod, "isotopes": ["δ13C", "δ15N"], "tdf": dict(_tdf),
                              "end_members": [{"δ13C": -26, "δ15N": 4}, {"δ13C": -12, "δ15N": 14}, {"δ13C": -20, "δ15N": 18}]})
    _upl.iterations_var.set("2000"); _upl._run_monte_carlo()
    _g = list(_upl.group_results.values())
    _uok = _uok and len(_g) == 1 and len(_upl.proportion_results) == 6 and _g[0]["prop_mean"] is not None and "ERROR" not in _upl.status_indicator.cget("text")
try:
    _upl.window.destroy()
except Exception:
    pass
check("the plugin window runs the Monte Carlo for the binary and the three-source model without error and fills the proportions", _uok)
# ---- Geochronology Suite tools (fragment for tests/test_server_tools.py: uses check, c, H, hub, T from that file)
import numpy as _np
import math as _math

_gcm = T._plugin("geochronology_suite")


def _gcrun(tool, params):
    r_ = c.post("/api/tools/run", headers=H, json={"tool": tool, "params": params})
    return r_.status_code, (r_.json() if r_.status_code == 200 else r_.json().get("detail"))


def _gct(res, i=0):
    assert not isinstance(res, str), res
    return [b for b in res["blocks"] if b["type"] == "table"][i]["rows"]


def _gcf(x):
    return float(str(x).replace(",", ""))


# --- listing
hub.rows[:] = [{"Sample_ID": "A1", "Zr_ppm": "5"}]
_gl = {x["id"]: x for x in c.get("/api/tools", headers=H).json()}
check("geochronology tools are listed with the suite and field",
      all(k in _gl and _gl[k]["plugin"] == "Geochronology Suite" and _gl[k]["field"] == "Geochronology" for k in ("gc_isochron", "gc_wmean", "gc_age", "gc_upb", "gc_arar")))
check("on a table without number columns the isochron tool says what it needs and running it is refused",
      not _gl["gc_isochron"]["available"] and "error" in _gl["gc_isochron"]["why"].lower() and _gcrun("gc_isochron", {})[0] == 422)

# --- York regression on the Pearson-York data set. The data are written from memory; they are accepted because the fit reproduces to 5 digits every number
# printed in the documentation of the R package bfsl (slope -0.48053, intercept 5.47991, standard errors 0.05799 and 0.29497, chi-square 11.87 on 8 degrees of freedom).
_px = [0, 0.9, 1.8, 2.6, 3.3, 4.4, 5.2, 6.1, 6.5, 7.4]
_py = [5.9, 5.4, 4.4, 4.6, 3.5, 3.7, 2.8, 2.8, 2.4, 1.5]
_pwx = [1000, 1000, 500, 800, 200, 80, 60, 20, 1.8, 1]
_pwy = [1, 1.8, 4, 8, 20, 20, 70, 70, 100, 500]
hub.rows[:] = [{"x": str(a), "y": str(b), "sx": repr(1 / _math.sqrt(u)), "sy": repr(1 / _math.sqrt(v))} for a, b, u, v in zip(_px, _py, _pwx, _pwy)]
st, res = _gcrun("gc_isochron", {"x": "x", "y": "y", "x_error": "sx", "y_error": "sy", "rho": "(none)", "err_kind": "Absolute, 1 sigma", "system": "Slope only"})
_q = {r[0]: r[1] for r in _gct(res)}
check("York: Pearson-York data give slope -0.48053 and intercept 5.47991",
      st == 200 and abs(_gcf(_q["Slope"]) + 0.48053) < 5e-6 and abs(_gcf(_q["Intercept"]) - 5.47991) < 5e-6)
check("York: its 1-sigma errors are 0.05799 and 0.29497 and S is 11.87 on 8 degrees of freedom (MSWD 1.483)",
      abs(_gcf(_q["Slope error (1 sigma)"]) - 0.05799) < 5e-6 and abs(_gcf(_q["Intercept error (1 sigma)"]) - 0.29497) < 5e-6
      and abs(_gcf(_q["Sum of weighted squared residuals S"]) - 11.87) < 0.005 and abs(_gcf(_q["MSWD (S / (n - 2))"]) - 11.866353 / 8) < 1e-3)

# --- exact line, Rb-Sr: points on y = I + (exp(lambda t) - 1) x with t = 500 Ma are recovered with S = 0 and the age 500 Ma
_L87 = 1.3972e-11
_s = _math.expm1(_L87 * 500e6)
_xs = [0.5, 2.0, 5.0, 9.0, 14.0]
hub.rows[:] = [{"rbsr": repr(a), "srsr": repr(0.7050 + _s * a), "e1": repr(0.01 * a), "e2": repr(3e-5)} for a in _xs]
st, res = _gcrun("gc_isochron", {"x": "rbsr", "y": "srsr", "x_error": "e1", "y_error": "e2", "rho": "(none)", "err_kind": "Absolute, 1 sigma",
                                  "system": "Rb-Sr (x = 87Rb/86Sr, y = 87Sr/86Sr)"})
_q = {r[0]: r[1] for r in _gct(res)}
_ag = _gcf(_gct(res, 1)[0][1])
check("York: an exact Rb-Sr line of 500 Ma and initial ratio 0.7050 gives that intercept, an age of 500 Ma and S about 0",
      abs(_gcf(_q["Intercept"]) - 0.7050) < 1e-7 and abs(_ag - 500) < 1e-4 and _gcf(_q["Sum of weighted squared residuals S"]) < 1e-9)
check("York: the age shown is ln(1 + slope) / 1.3972e-11 per year",
      abs(_ag - _math.log1p(_gcf(_q["Slope"])) / _L87 / 1e6) < 1e-3)

# --- with no error in x the York fit is ordinary weighted least squares in y
_rng = _np.random.default_rng(7)
_x = _np.linspace(1, 10, 9); _sy = _rng.uniform(0.1, 0.5, 9); _y = 2.0 + 0.8 * _x + _rng.normal(0, _sy)
hub.rows[:] = [{"x": repr(float(a)), "y": repr(float(b)), "sy": repr(float(e))} for a, b, e in zip(_x, _y, _sy)]
st, res = _gcrun("gc_isochron", {"x": "x", "y": "y", "x_error": "(none)", "y_error": "sy", "rho": "(none)", "err_kind": "Absolute, 1 sigma", "system": "Slope only"})
_q = {r[0]: r[1] for r in _gct(res)}
_wb = _np.polyfit(_x, _y, 1, w=1 / _sy)
check("York: with no x error the slope and intercept equal weighted least squares (numpy polyfit with weights 1/sigma)",
      st == 200 and abs(_gcf(_q["Slope"]) - _wb[0]) < 1e-6 and abs(_gcf(_q["Intercept"]) - _wb[1]) < 1e-6)

# --- 2 sigma absolute input is converted to 1 sigma: errors 0.04 and 0.10 at 2 sigma give the same fit as 0.02 and 0.05 at 1 sigma
_x = _np.array([1., 2., 3., 4., 5., 6.]); _y = 1.0 + 0.5 * _x + _np.array([0.02, -0.03, 0.01, 0.0, -0.02, 0.03])
hub.rows[:] = [{"x": repr(float(a)), "y": repr(float(b)), "sx": "0.04", "sy": "0.10"} for a, b in zip(_x, _y)]
st1, res1 = _gcrun("gc_isochron", {"x": "x", "y": "y", "x_error": "sx", "y_error": "sy", "rho": "(none)", "err_kind": "Absolute, 2 sigma", "system": "Slope only"})
hub.rows[:] = [{"x": repr(float(a)), "y": repr(float(b)), "sx": "0.02", "sy": "0.05"} for a, b in zip(_x, _y)]
st2, res2 = _gcrun("gc_isochron", {"x": "x", "y": "y", "x_error": "sx", "y_error": "sy", "rho": "(none)", "err_kind": "Absolute, 1 sigma", "system": "Slope only"})
check("York: errors of 0.04 and 0.10 given as 2 sigma give the same slope, intercept and S as 0.02 and 0.05 given as 1 sigma",
      st1 == st2 == 200 and all(_gct(res1)[i][1] == _gct(res2)[i][1] for i in (1, 2, 3, 4, 5)))

# --- York properties checked on the plugin function itself
_yf = _gcm.york_fit
_rng = _np.random.default_rng(11)
_x = _np.sort(_rng.uniform(0, 10, 12)); _y = 3.0 - 0.7 * _x + _rng.normal(0, 0.4, 12)
_sx = _rng.uniform(0.1, 0.5, 12); _sy = _rng.uniform(0.1, 0.5, 12); _rho = _rng.uniform(-0.6, 0.6, 12)
_f = _yf(_x, _y, _sx, _sy, _rho)
from scipy.optimize import minimize as _minimize
_S = lambda ab: _np.sum((_y - ab[0] - ab[1] * _x) ** 2 / (_sy ** 2 + ab[1] ** 2 * _sx ** 2 - 2 * ab[1] * _rho * _sx * _sy))
_m = _minimize(_S, [_f["intercept"] + 0.1, _f["slope"] - 0.05], method="Nelder-Mead", options={"xatol": 1e-12, "fatol": 1e-14, "maxiter": 20000})
check("York: slope, intercept and S equal a direct numerical minimisation of sum (y - a - bx)^2/(sy^2 + b^2 sx^2 - 2 b r sx sy), with correlated errors",
      abs(_m.x[1] - _f["slope"]) < 1e-6 and abs(_m.x[0] - _f["intercept"]) < 1e-6 and abs(_m.fun - _f["S"]) < 1e-8)
_g = _yf(_y, _x, _sy, _sx, _rho)
check("York: swapping x and y (and their errors) gives slope 1/b and S unchanged",
      abs(_g["slope"] - 1 / _f["slope"]) < 1e-8 and abs(_g["S"] - _f["S"]) < 1e-8)
_h = _yf(_x * 100 + 5, _y, _sx * 100, _sy, _rho)
check("York: rescaling x by 100 and shifting by 5 divides the slope by 100 and leaves S unchanged", abs(_h["slope"] * 100 - _f["slope"]) < 1e-8 and abs(_h["S"] - _f["S"]) < 1e-8)
# slope error against a Monte Carlo of the fit: points generated from an exact line with the stated errors
_rng = _np.random.default_rng(3)
_xt = _np.linspace(1, 10, 8); _sxs = _np.full(8, 0.2); _sys_ = _np.full(8, 0.3)
_sl = []
for _ in range(4000):
    _sl.append(_yf(_xt + _rng.normal(0, _sxs), 1.0 + 2.0 * _xt + _rng.normal(0, _sys_), _sxs, _sys_)["slope"])
_ff = _yf(_xt, 1.0 + 2.0 * _xt + _rng.normal(0, _sys_), _sxs, _sys_)
check("York: the slope error equals the scatter of the fitted slope over 4000 simulated data sets within 5 %",
      abs(_np.std(_sl) / _ff["sigma_slope"] - 1) < 0.05)
check("York: fewer than 3 points, a zero error or a correlation of 1 returns None",
      _yf([1, 2], [1, 2], [.1, .1], [.1, .1]) is None and _yf([1, 2, 3], [1, 2, 3], [0, .1, .1], [.1, .1, .1]) is None
      and _yf([1, 2, 3], [1, 2, 4], [.1] * 3, [.1] * 3, [1, 0, 0]) is None)
_pl = object.__new__(_gcm.GeochronologySuitePlugin)
_rr = _pl._york_regression(_np.array(_px, float), _np.array(_py, float), 1 / _np.sqrt(_pwx), 1 / _np.sqrt(_pwy))
check("the plugin's own isochron method now returns the York slope, intercept and MSWD (it ignored the x errors before)",
      abs(_rr[0] + 0.48053) < 5e-6 and abs(_rr[1] - 5.47991) < 5e-6 and abs(_rr[2] - 1.48329) < 1e-4)

# --- weighted mean: values 10 and 12 with errors 1 and 2 -> weights 1 and 0.25
hub.rows[:] = [{"v": "10", "e": "1"}, {"v": "12", "e": "2"}, {"v": "10", "e": "1"}]
_w = _np.array([1, .25, 1]); _vv = _np.array([10., 12., 10.]); _mm = (_w * _vv).sum() / _w.sum()
st, res = _gcrun("gc_wmean", {"value": "v", "error": "e", "err_kind": "Absolute, 1 sigma"})
_q = {r[0]: r[1] for r in _gct(res)}
check("weighted mean: 10, 12, 10 with errors 1, 2, 1 give mean 10.2222 (by hand: 23/2.25), error 1/sqrt(2.25) = 0.6667 and MSWD (0.25 x 1.7778^2 + 2 x 0.2222^2) / 2",
      st == 200 and abs(_gcf(_q["Weighted mean"]) - 23 / 2.25) < 1e-6 and abs(_gcf(_q["Error of the mean (1 sigma)"]) - 1 / 1.5) < 1e-3
      and abs(_gcf(_q["MSWD (chi-square / (n - 1))"]) - (0.25 * (12 - _mm) ** 2 + 2 * (10 - _mm) ** 2) / 2) < 1e-3)
check("weighted mean: the chi-square range for 2 degrees of freedom is 0.0253 to 3.689 (exp(-x/2): chi2 quantiles 0.0506 and 7.378)",
      abs(_gcf(_q["MSWD expected for consistent values (95 %)"].split(" to ")[0]) - 0.0253) < 5e-4 and abs(_gcf(_q["MSWD expected for consistent values (95 %)"].split(" to ")[1]) - 3.689) < 5e-3)
hub.rows[:] = [{"v": "100", "e": "2"}, {"v": "100", "e": "2"}, {"v": "100", "e": "2"}]
st, res = _gcrun("gc_wmean", {"value": "v", "error": "e", "err_kind": "Percent, 2 sigma"})
_q = {r[0]: r[1] for r in _gct(res)}
check("weighted mean: 100 with 2 percent at 2 sigma is 1 sigma of 1, so three equal values give error 1/sqrt(3) and MSWD 0",
      abs(_gcf(_q["Error of the mean (1 sigma)"]) - 1 / _math.sqrt(3)) < 1e-3 and _gcf(_q["MSWD (chi-square / (n - 1))"]) == 0)

# --- ages: lambda = ln2 / half-life of the source, so D/P = 1 gives the half-life itself
hub.rows[:] = [{"id": "a", "r": "1"}, {"id": "b", "r": "0.5"}, {"id": "c", "r": "-1"}]
st, res = _gcrun("gc_age", {"system": "206Pb*/238U (Jaffey 1971)", "ratio": "r", "error": "(none)", "err_kind": "Absolute, 1 sigma"})
_t = _gct(res)
check("age: 206Pb*/238U = 1 gives 4468.3 Ma, the Jaffey et al. (1971) half-life of 238U, and 0.5 gives ln(1.5)/ln2 of it; a ratio of -1 is left out",
      st == 200 and abs(_gcf(_t[0][2]) - 4468.3) < 0.01 and abs(_gcf(_t[1][2]) - 4468.3 * _math.log(1.5) / _math.log(2)) < 0.01 and len(_t) == 2)
st, res = _gcrun("gc_age", {"system": "207Pb*/235U (Jaffey 1971)", "ratio": "r", "error": "(none)", "err_kind": "Absolute, 1 sigma"})
check("age: 207Pb*/235U = 1 gives 703.81 Ma, the Jaffey et al. (1971) half-life of 235U", abs(_gcf(_gct(res)[0][2]) - 703.81) < 0.01)
st, res = _gcrun("gc_age", {"system": "87Sr*/87Rb (lambda 1.3972e-11 per year, IUPAC-IUGS)", "ratio": "r", "error": "(none)", "err_kind": "Absolute, 1 sigma"})
check("age: 87Sr*/87Rb = 1 gives 49 610 Ma (half-life 49.61 Ga, Villa et al. 2015)", abs(_gcf(_gct(res)[0][2]) - 49610) < 5)
hub.rows[:] = [{"id": "a", "r": "0.1", "e": "0.002"}, {"id": "b", "r": "0.2", "e": "0.002"}, {"id": "c", "r": "0.3", "e": "0.002"}]
st, res = _gcrun("gc_age", {"system": "206Pb*/238U (Jaffey 1971)", "ratio": "r", "error": "e", "err_kind": "Absolute, 1 sigma"})
_l8 = _math.log(2) / 4.4683e9
_num_s = (_math.log(1.102) - _math.log(1.098)) / 2 / _l8 / 1e6
check("age: the first-order error equals half the age difference between ratio +- sigma (central difference)", abs(_gcf(_gct(res)[0][3]) - _num_s) / _num_s < 5e-3)

# --- U-Pb: points built on the concordia from the formulas give equal ages and the Pb-Pb age
_L8, _L5, _U = _math.log(2) / 4.4683e9, _math.log(2) / 7.0381e8, 137.818
def _pt(t):
    a, b = _math.expm1(_L8 * t), _math.expm1(_L5 * t)
    return a, b, (b / a) / _U
rows_ = []
for t in (100e6, 1000e6, 3000e6, 4500e6):
    a, b, d = _pt(t)
    rows_.append({"s": f"z{int(t/1e6)}", "r68": repr(a), "r75": repr(b), "r76": repr(d)})
a, b, d = _pt(1000e6)
rows_.append({"s": "disc", "r68": repr(a * 0.9), "r75": repr(b), "r76": repr(d)})
hub.rows[:] = rows_
st, res = _gcrun("gc_upb", {"r68": "r68", "r75": "r75", "r76": "r76"})
_t = _gct(res)
check("U-Pb: points on the concordia at 100, 1000, 3000 and 4500 Ma give those ages from 206/238, 207/235 and 207/206",
      st == 200 and all(abs(_gcf(_t[i][1]) - m) < 1e-3 and abs(_gcf(_t[i][2]) - m) < 1e-3 and abs(_gcf(_t[i][4]) - m) < 1e-3 and abs(_gcf(_t[i][3]) - 100) < 1e-6
                        for i, m in enumerate((100, 1000, 3000, 4500))))
check("U-Pb: a point whose 206Pb/238U is 10 % low has a 238 age below its 235 age, and the ratio of the two ages is shown",
      _gcf(_t[4][3]) < 100 and abs(_gcf(_t[4][1]) - _math.log1p(0.9 * _math.expm1(_L8 * 1e9)) / _L8 / 1e6) < 1e-3 and abs(_gcf(_t[4][2]) - 1000) < 1e-3)
hub.rows[:] = [{"r68": "0.1", "r75": "1.0", "r76": "0.001"}, {"r68": "0.1", "r75": "1.0", "r76": "50"}, {"r68": "0", "r75": "1", "r76": "0.1"}, {"r68": "0.1", "r75": "1.0", "r76": "0.1"}]
st, res = _gcrun("gc_upb", {"r68": "r68", "r75": "r75", "r76": "r76"})
_t = _gct(res)
check("U-Pb: a 207Pb/206Pb outside the possible range (below the value at zero age 0.0461, or above 50) has no Pb-Pb age, and a row with 206Pb/238U of 0 is left out",
      st == 200 and _t[0][4] == "no solution" and _t[1][4] == "no solution" and len(_t) == 3)
check("Pb-Pb: the zero-age limit of 207Pb*/206Pb* is (lambda235 / lambda238) / 137.818 = 0.0461",
      abs((_L5 / _L8) / _U - 0.0461) < 5e-4)

# --- Ar-Ar: R chosen from the age equation gives back the age; J = 0 rows are left out
_Lk = _math.log(2) / 1.266e9
_J = 0.01
_Rt = lambda t: _math.expm1(_Lk * t) / _J
hub.rows[:] = [{"s": "a", "R": repr(_Rt(50e6)), "J": repr(_J), "eR": repr(_Rt(50e6) * 0.01), "eJ": repr(_J * 0.002)},
               {"s": "b", "R": repr(_Rt(52e6)), "J": repr(_J), "eR": repr(_Rt(52e6) * 0.01), "eJ": repr(_J * 0.002)},
               {"s": "c", "R": repr(_Rt(10e6)), "J": "0", "eR": "0.1", "eJ": "0"}]
st, res = _gcrun("gc_arar", {"ratio": "R", "j": "J", "ratio_error": "eR", "j_error": "eJ", "err_kind": "Absolute, 1 sigma"})
_t = _gct(res)
_e50 = _math.hypot(_J * _Rt(50e6) * 0.01, _Rt(50e6) * _J * 0.002) / (1 + _J * _Rt(50e6)) / _Lk / 1e6
check("Ar-Ar: R from the age equation gives back 50 and 52 Ma with lambda from half-life 1.266 Ga, and a row with J = 0 is left out",
      st == 200 and len(_t) == 2 and abs(_gcf(_t[0][3]) - 50) < 1e-6 and abs(_gcf(_t[1][3]) - 52) < 1e-6)
check("Ar-Ar: the age error equals sqrt((J sR)^2 + (R sJ)^2) / ((1 + J R) lambda), and a weighted mean block follows",
      abs(_gcf(_t[0][4]) - _e50) / _e50 < 5e-3 and len(_gct(res, 1)) == 4 and abs(_gcf(_gct(res, 1)[1][1]) - 51) < 0.2)

# --- refusals
hub.rows[:] = [{"x": str(i), "y": str(2 * i + 1), "e": "0.1"} for i in range(1, 7)]
check("isochron: the same column for x and y, a missing error column and an unknown option are refused (422)",
      _gcrun("gc_isochron", {"x": "x", "y": "x", "x_error": "e", "y_error": "e", "rho": "(none)", "err_kind": "Absolute, 1 sigma", "system": "Slope only"})[0] == 422
      and _gcrun("gc_isochron", {"x": "x", "y": "y", "x_error": "(none)", "y_error": "(none)", "rho": "(none)", "err_kind": "Absolute, 1 sigma", "system": "Slope only"})[0] == 422
      and _gcrun("gc_isochron", {"x": "x", "y": "y", "x_error": "e", "y_error": "e", "rho": "(none)", "err_kind": "bogus", "system": "Slope only"})[0] == 422)
import time as _t
_big = [{"locus": str(i % 900), "basket": str(i), "n": str(i % 37), "w": str(i * 1.5), "x": str(i % 11), "y": str(i % 13),
         "z": str(i % 7), "u": str(i % 5), "label": "a" + str(i)} for i in range(5000)]
_t0 = _t.time(); _d = T.describe(_big); _dt = _t.time() - _t0
check("describe on 5000 rows takes seconds, not minutes (took %.1f s)" % _dt, _dt < 20)
_c1 = T._col_counts(_big); _c2 = T._col_counts(_big)
check("column counts are shared between two asks about the same table", _c1 is _c2)
hub.rows[:] = [{"SiO2": "50", "Al2O3": "14"}]
check("norm: without the other main oxides it is not available and says what is needed", [x_ for x_ in c.get("/api/tools", headers=H).json() if x_["id"] == "nr_cipw"][0]["available"] is False)
hub.rows[:] = rows

# the section hides when the module is missing (a copy of the Toolkit without it)
import builtins
real = builtins.__import__
def no_tools(name, *a, **k):
    if name == "engines" and a and a[2] and "phone_tools" in a[2]: raise ImportError("not in this copy")
    return real(name, *a, **k)
builtins.__import__ = no_tools
try:
    check("without the module the list is empty (the page then hides the section)", c.get("/api/tools", headers=H).json() == [])
    check("without the module running says so", c.post("/api/tools/run", headers=H, json={"tool": "exc_report"}).status_code == 404)
finally:
    builtins.__import__ = real

stop.set(); root.destroy()
print(f"{len(fails)} failed"); sys.exit(1 if fails else 0)
