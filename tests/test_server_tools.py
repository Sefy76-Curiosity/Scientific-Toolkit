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
       ("mol_doubling", "Molecular Biology Suite", "Molecular Biology")])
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
      len(meths) == 6 and all(not m.startswith(("Granite Mesonorm", "Rittmann", "Hutchison with Biotite", "CIPW Matrix")) for m in meths))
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
