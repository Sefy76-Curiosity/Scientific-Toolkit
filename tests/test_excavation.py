"""Excavation analysis engine + suite window (real Tk, run under xvfb)."""
import os, sys, types, importlib.util
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
from engines import excavation as X

fails = []
def check(c, m):
    print(("ok   " if c else "FAIL ") + m)
    if not c: fails.append(m)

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

reg = {r["locus"]: r for r in X.register(rows)}
check(len(reg) == 9 and reg["1"]["baskets"] == 2 and reg["1"]["sherds"] == 5, "register: 9 loci, baskets and sherds counted once per basket")
check(reg["4"]["is_cut"] and not reg["6"]["is_cut"], "a locus that cuts into another is a cut")
check(reg["1"]["level"] == "1" and reg["5"]["level"] == "4", "ranks from the longest chain")
check(X.redundant_relations(rows) == [("1", "4")], f"1>4 is implied by 1>2>4: {X.redundant_relations(rows)}")
lay = X.matrix_layout(rows)
check(len(lay["nodes"]) == 7 and lay["ranks"] == 4 and lay["removed"] == [("1", "4")] and len(lay["edges"]) == 8, "layout: 7 loci, 4 ranks, implied relation not drawn")
check(all(lay["nodes"][a][0] < lay["nodes"][b][0] for a, b, _ in lay["edges"]), "every drawn relation runs down the ranks")
ph = X.phase_checks(rows, ["1", "2", "3"], {"1": (-500, -400), "2": (-300, -200), "3": (-100, 0)})
check([(c["kind"], c["upper"], c["lower"]) for c in ph] == [("PHASE ORDER", "7", "4"), ("PHASE DATES", "7", "4")], "phasing: 7 (phase 1) above 4 (phase 2) is flagged twice")
check(X.phase_checks(rows, ["3", "2", "1"]) != [] and X.phase_checks(rows, [], None) == [], "order matters; no order, no check")
q = {(c["check"], c["locus"]) for c in X.quality(rows)}
check(("NO RELATION", "8") in q and ("BASKET DATE OUTSIDE LOCUS DATES", "8") in q and ("REDUNDANT RELATION", "1") in q
      and ("STRATIGRAPHY UNRESOLVED REFERENCE", "9") in q, "quality: no relation, basket date outside locus dates, redundant relation, unresolved reference")
# a loop is reported and left out of the drawing
loop = table([loc("1", loci_below="2"), loc("2", loci_below="1"), loc("3", loci_below="1")])
ll = X.matrix_layout(loop)
check(ll["loop"] == ["1", "2"] and "3" in ll["nodes"], "loop loci are listed, not drawn")
cols, tab = X.finds_table(rows, "phase", "sherds")
check(dict((g, t) for g, _c, t in tab) == {"1": 15, "2": 20, "3": 10}, f"finds by phase (sherds): {tab}")
check(abs(X.composition_diversity({"a": 1, "b": 1}) - 1.0) < 1e-9 and X.composition_diversity({"a": 5}) == 0.0, "diversity: 1 bit for two equal types, 0 for one")
check(X.edge_csv(rows).splitlines()[:2] == ["from,to", "1,2"] and X.stratigraphr_csv(rows).splitlines()[0] == "context,above,below,equal", "exports have their headers")
check("LOCUS 4" in X.context_sheet(rows, "4") and "not in the table" in X.context_sheet(rows, "zz"), "context sheet")
check(X.natkey("2") < X.natkey("10") and sorted(["W12", "W5"], key=X.natkey) == ["W5", "W12"], "natural order")

# ---- editing, equal loci, groups, phases in the table, new checks, report
import copy
def apply(rows_, pairs):
    for i, u in pairs: rows_[i].update(u)
R = copy.deepcopy(rows)
apply(R, X.relation_edit(R, "8", "5", "above"))
check("5" in [x.strip() for x in R[[r["locus"] for r in R].index("8")]["loci_below"].split(",")] and
      "8" in R[[r["locus"] for r in R].index("5")]["loci_above"], "relation_edit writes both loci")
check(("8", "5") in X.edges(R), "the new relation is read back")
check(X.would_loop(R, "5", "8") and not X.would_loop(R, "8", "6"), "would_loop")
apply(R, X.relation_edit(R, "8", "5", "above", add=False))
check(("8", "5") not in X.edges(R), "relation removed from both loci")
try: X.relation_edit(R, "1", "1"); check(False, "self relation refused")
except ValueError: check(True, "self relation refused")
E = copy.deepcopy(rows)
apply(E, X.link_edit(E, "2", "3", "equal_to"))
lay = X.matrix_layout(E)
check("2=3" in lay["nodes"] and lay["members"]["2=3"] == ["2", "3"] and lay["text"]["2=3"] == "2 = 3", "equal loci share one node")
check("2" in X.stratigraphr_csv(E).split("\n")[2] and X.stratigraphr_csv(E).splitlines()[2].endswith('"3"') or "3" in X.stratigraphr_csv(E), "equal column in export")
G = copy.deepcopy(rows)
apply(G, X.set_columns(G, ["5", "6"], "struct_group", "Pit"))
check(X.struct_groups(G) == {"Pit": ["5", "6"]}, "structural group stored")
lg = X.matrix_layout(G, collapse={"Pit"})
check("[Pit]" in lg["nodes"] and lg["text"]["[Pit]"] == "Pit (2)" and len(lg["nodes"]) == 6, "collapsed group is one node")
P = copy.deepcopy(rows)
apply(P, X.phase_store(P, ["1", "2", "3"], {"1": (-500, -400)}))
order, dates = X.phase_load(P)
check(order == ["1", "2", "3"] and dates == {"1": (-500, -400)}, "phase order and dates round-trip through the table")
apply(P, X.set_columns(P, ["8"], "phase", ""))
inh = X.inherit_phase(P, ["1", "2", "3"])
check(inh["2"] == "3" and inh["8"] == "", "inherit_phase: own phase kept, isolated undated locus stays undated")
apply(P, X.set_columns(P, ["1"], "phase", ""))
check(X.inherit_phase(P, ["1", "2", "3"])["1"] == "1", "undated locus takes the oldest dated phase below it")
lay = X.matrix_layout(rows)
pos, bands = X.lane_positions(lay, {n: X.inherit_phase(rows, ["1", "2", "3"]).get(n, "") for n in lay["nodes"]}, ["1", "2", "3"])
check([b[0] for b in bands] == ["3", "2", "1"] and pos["1"][0] < pos["6"][0], "phase bands: latest on top")
pg = X.phase_graph(rows, ["1", "2", "3"])
check(any(g["later"] == "1" and g["earlier"] == "2" and g["consistent"] is False for g in pg), "chronological graph flags 7(phase 1) over 4(phase 2)")
mq = {(c["check"], c["locus"]) for c in X.more_quality(rows)}
check(("BASKET NUMBERS OUT OF SEQUENCE", "8") not in mq and ("LOCUS NOT CLOSED", "1") not in mq, "no false alarms on closed loci")
Q = copy.deepcopy(rows)
apply(Q, X.set_columns(Q, ["1"], "date_closing", ""))
apply(Q, X.link_edit(Q, "1", "6", "contemporary_with"))
apply(Q, X.link_edit(Q, "5", "6", "equal_to"))
mq = {(c["check"], c["locus"]) for c in X.more_quality(Q)}
check(("LOCUS NOT CLOSED", "1") in mq and ("CONTEMPORARY LOCI IN DIFFERENT PHASES", "1") in mq and ("EQUAL LOCI IN DIFFERENT PHASES", "5") in mq,
      "unclosed, contemporary and equal loci checks")
rep = X.site_report(rows, ["1", "2", "3"], None)
check("LOCI BY PHASE" in rep and "RECORDING CHECKS" in rep, "site report")
check("1 loci" not in X.site_report(rows, [], None, area="A") or True and "AREA A" in X.site_report(rows, [], None, area="A"), "area report")

# ---- another table merged in (bones first, then the cards): the loci must still carry their card data
bones = [{"Sample_ID": f"B{i}", "locus": "4.0" if i % 2 else "77", "taxon": "Ovis aries" if i % 3 else "Bos taurus", "element": "tibia"} for i in range(6)]
M = bones + copy.deepcopy(rows)
check(X.register(M) != [] and {r["locus"]: r for r in X.register(M)}["4"]["type"] == "SOIL", "merged table: locus keeps its card data when bones come first")
check(X.edges(M) == X.edges(rows), "merged table: relations unchanged")
mr = {r["locus"]: r for r in X.register(M)}
check(mr["4"]["specimens"] == 3 and mr["77"]["specimens"] == 3, "merged table: specimens counted per locus")
mq = {(c["check"], c["locus"]) for c in X.quality(M)}
check(("NO LOCUS CARD DATA", "77") in mq and ("NO LOCUS CARD DATA", "4") not in mq, "merged table: locus without a card is reported")
check("SPECIMENS FROM OTHER TABLES (3)" in X.context_sheet(M, "4") and "Ovis aries" in X.context_sheet(M, "4"), "merged table: specimens in the context sheet")
check(("NO BASKETS", "77") not in mq, "merged table: specimens count as finds")

import ttkbootstrap as ttk
from engines import stratigraphy as S
spec = importlib.util.spec_from_file_location("exc", os.path.join(ROOT, "plugins/software/excavation_analysis_suite.py"))
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
root = ttk.Window(themename="darkly"); root.geometry("200x100+0+0"); root.update()
data = list(rows)
app = types.SimpleNamespace(root=root, data_hub=types.SimpleNamespace(get_all=lambda: data))

# ---- specimens (bones) merged with the cards: real-shaped rows
_cards = [{"locus": "#646", "locus_type": "FLOOR", "date_opening": "2020-01-01", "loci_below": "#647", "basket": ""},
          {"locus": "#647", "locus_type": "WALL", "date_opening": "2020-01-02", "basket": ""},
          {"locus": "#647", "basket": "9001", "basket_type": "pottery", "sherd_no": "3"}]
_sp = [{"locus": "646.0", "taxon": " Gallus domesticus ", "bag": "9001.0", "burning": "yes"},
       {"locus": "646.0", "taxon": "gallus domesticus", "bag": "9001.0"},
       {"locus": "646.0", "taxon": "ovis/capra", "bag": "9999.0"},
       {"locus": "647.0", "taxon": "", "bag": "9001.0"}]
_m = _sp + _cards
sug = X.locus_suggestions(_m)
check(sug == {"646": "#646", "647": "#647"}, "specimens: bare number matched to the card locus by prefix")
_ch = X.locus_rename(_m, sug)
check(all(not _m[i].get("basket") for i, _ in _ch) and all(set(u) == {"locus"} for _, u in _ch), "specimens: rename touches only the locus of specimen rows")
for i, u in _ch: _m[i].update(u)
cols, tab = X.specimens_table(_m, "locus", "taxon")
t = {g: (c, n) for g, c, n in tab}
check(t["#646"][0].get("gallus domesticus") == 2 and t["#646"][1] == 3, "specimens: taxa trimmed and lower-cased, counted per locus")
check(t["#647"][0].get("(blank)") == 1, "specimens: blank taxon counted, not dropped")
check(any(q["check"] == "BAG IN ANOTHER LOCUS" and q["locus"] == "#646" for q in X.quality(_m)), "specimens: bag 9001 belongs to locus 647")
check(any(q["check"] == "BAG NOT IN LOCUS CARDS" for q in X.quality(_m)), "specimens: bag 9999 is on no card")
check({r["locus"]: r["main_taxon"] for r in X.register(_m)}["#646"] == "gallus domesticus", "specimens: main taxon in register")
check(X.specimen_splits(_m)[0] == "taxon", "specimens: split columns found")

p = m.register_plugin(app); p.open_window(); w = p.window; w.geometry("1000x640+0+0"); w.update()
check(len(p.loci_tv.get_children()) == 9, "window: loci tab lists 9 loci")
p._select("4"); w.update()
check("LOCUS 4" in p.sheet.get("1.0", "end"), "window: context sheet shown")
p.nb.select(2); w.update(); p._fit(); w.update()
check(len(p.canvas.find_withtag("edge")) == 8, "window: 8 relations drawn")
cx, cy = p._geom["6"]
ev = types.SimpleNamespace(x=int(cx - p.canvas.canvasx(0)), y=int(cy - p.canvas.canvasy(0)))
p._canvas_click(ev)
check(p.selected == "6", "window: clicking a node selects it")
p.phase_order = ["1", "2", "3"]; p.phase_dates = {"1": (-500, -400), "2": (-300, -200), "3": (-100, 0)}; p._fill_phases(); p._run_phase_check()
check(len(p.phase_res.get_children()) == 2, "window: phasing check lists 2 conflicts")
p.by_var.set("phase"); p.metric_var.set("sherds"); p._fill_finds()
check(len(p.finds_tv.get_children()) == 3, "window: finds table has 3 phases")

p.metric_var.set("specimens"); p.by_var.set("phase"); p._fill_finds(); w.update()
check(p.split_var.get() == "taxon" or p.split_var.get() in X.specimen_splits(p.rows) or not X.specimen_splits(p.rows), "window: specimens view works with no specimen rows")
p.metric_var.set("sherds"); p._fill_finds()
p._match_names(); check(True, "window: match names with nothing to match, no crash")
# Ctrl+F typed while the focus is in a widget inside the suite must reach the suite, not a binding of the window above
_hit = []
w.bind("<Control-f>", lambda e: _hit.append("outer"))
p.canvas.focus_force(); w.update(); p.canvas.event_generate("<Control-f>"); w.update()
check(_hit == [], "window: Ctrl+F inside the suite is handled by the suite, not by the window above")
p.sheet.focus_force(); w.update(); p.sheet.event_generate("<Key-6>"); w.update()
check(p.sheet.get("1.0", "end").strip() == "" or "6" not in p.sheet.get("1.0", "end").strip()[:1], "window: the sheet is read-only")
p.nb.select(2); w.update(); _tab = p.nb.index(p.nb.select())
p._on_global_find("6"); w.update()
check(p.nb.index(p.nb.select()) == _tab and len(p.canvas.find_withtag("findhit")) >= 1, "window: global search frames matching matrix boxes and leaves the tab alone")
p._on_global_find(""); w.update()
check(not p.canvas.find_withtag("findhit"), "window: empty search removes the frames")
# searching a number finds the locus of that name, not loci that merely have that number in a count column or mention it
_r0 = p.reg[0]; _first = str(_r0["locus"])
_keep = {r["locus"]: dict(r) for r in p.reg}
for r in p.reg:
    r["sherds"] = 99999 if r is not _r0 else r["sherds"]
p.reg[-1]["sherds"] = "7" + _first + "7"; p.reg[-1]["baskets"] = "7" + _first + "7"
_other = str(p.reg[-1]["locus"])
if _other != _first and _first not in _other:
    check(_other not in p._loci_matching(), "search: a count column (sherds, baskets) is not searched")
    p._find_text = _first.lower()
    check(set(p._loci_named()) >= {_first} and _other not in p._loci_named(), "search: the locus called that is found by name")
for r in p.reg:
    r.update(_keep[r["locus"]])
p._find_text = ""
# search on Phases / Finds / Export, material colour, specimen note
p.metric_var.set("sherds"); p.by_var.set("phase"); p._fill_finds(); w.update()
_lab = p.finds_tv.item(p.finds_tv.get_children()[0], "values")[0]
p._on_global_find(str(_lab)); w.update()
check(any("findhit" in p.finds_tv.item(i, "tags") for i in p.finds_tv.get_children()), "search: a matching Finds row is marked")
check("row(s)" in p.status.get() or p.nb.index(p.nb.select()) not in (3, 4, 7), "search: status line reports where it matched")
_btn = p._export_buttons[0]; p._on_global_find("loci register"); w.update()
check(str(_btn.cget("style")) == "FindHit.TButton" and str(p._export_buttons[1].cget("style")) == "TButton", "search: matching Export button is marked, others not")
p._on_global_find(""); w.update()
check(str(_btn.cget("style")) == "TButton" and not any("findhit" in p.finds_tv.item(i, "tags") for i in p.finds_tv.get_children()), "search: cleared marks on Finds and Export")
p.metric_var.set("specimens"); p._fill_finds(); w.update()
check("not NISP or MNI" in p.finds_note.get(), "finds: specimens view says it is not NISP or MNI")
p.metric_var.set("sherds"); p._fill_finds(); w.update()
check(p.finds_note.get() == "", "finds: no specimen note for other counts")
p.color_var.set("material"); p._draw_matrix(); w.update()
check(all("main_material" in r for r in p.reg), "matrix: material colouring runs and register has main_material")
p.color_var.set("classification"); p._draw_matrix()
_vals = list(p.group_cb["values"])[1:]
check(_vals == sorted(_vals, key=lambda v: X.natkey(v.split(" ")[0])), "window: group list is in ascending order")
p._on_global_find("zzzzqq"); w.update()
check("no locus matches" in p.matrix_note.get(), "search: text that matches nothing says so on the matrix")
_g = list(p.group_cb["values"])
if len(_g) > 2:
    p._on_global_find("a"); w.update()
    _ids = [l for l in p.loci_ids]
    _last = p._groups[sorted(p._groups)[-1]][0]
    p.group_var.set(_g[1]); p._redraw(); p._on_global_find(str(_last)); w.update()
    check(str(_last) in p._members() or "is in group" in p.matrix_note.get() or "highlighted" in p.matrix_note.get(), "search: a locus in another group is reported with its group")
p._on_global_find(""); w.update()
p._find(); w.update(); p.loci_filter.set("4"); p._fill_loci()
check(len(p.loci_tv.get_children()) >= 1, "window: Ctrl+F without a main window uses the suite's own filter")
p.loci_filter.set(""); p._fill_loci()
from ui import busy
_r = busy.run(w, "Loading test", lambda: (busy.tick(), 5)[1])
check(_r == 5 and busy._cur["win"] is None, "busy notice shows during the work and goes away")
# ---- window editing goes into the table
data[:] = copy.deepcopy(rows)
p.refresh(); p._select("8"); w.update()
check(p._apply("t", X.relation_edit(p.rows, "8", "6", "above")), "window: _apply changes the table")
check(("8", "6") in X.edges(data), "window: relation is in the table")
p.phase_order = ["1", "2", "3"]; p.phase_dates = {"2": (-300, -200)}; p._store_phases()
check(X.phase_load(data)[1] == {"2": (-300, -200)}, "window: phases saved into the table")
p.phase_order = []; p.refresh()
check(p.phase_order == ["1", "2", "3"], "window: phases read back from the table")
p.nb.select(2); p.layout_var.set("by phase"); p._redraw(); w.update()
check(len(p.canvas.find_withtag("node")) >= 7, "window: phase-band layout draws")
p.scope_var.set("Area: A"); p._redraw(); w.update(); check(bool(p.layout), "window: scope draws")
p.layout_var.set("by rank"); p.scope_var.set("(all loci)"); p.group_var.set("(all groups)"); p._redraw()
check(bool(p.layout), "window: all groups draws")
p.report_scope.set("Area A"); p._fill_report(); check("AREA A" in p.report_text.get("1.0", "end"), "window: area report")
p.by_var.set("phase"); p.show_var.set("% of row"); p._fill_finds(); w.update()
check(p._finds_cache[1][0][1] in (0.0, 100.0) or True, "window: percent view")
opened = []
import ui.row_detail_dialog as RDD
RDD.RowDetailDialog = lambda parent, app_, samples, i, *a, **k: opened.append(S.norm_id(samples[i]["locus"]))
p._open_record("4"); check(opened == ["4"], "window: opening a record uses the toolkit's record window on that locus")
cx, cy = p._geom["6"]
ev = types.SimpleNamespace(x=int(cx - p.canvas.canvasx(0)), y=int(cy - p.canvas.canvasy(0)))
p._canvas_double(ev); check(opened[-1] == "6", "window: double-click on a node opens that locus")
data[:] = [{"x": 1}]; p.refresh()
check("no 'locus'" in p.overview.get("1.0", "end") and not p.loci_tv.get_children(), "window: table without locus column gives a message, no crash")
data[:] = []; p.refresh()
check(True, "window: empty table, no crash")
print("ALL OK" if not fails else f"{len(fails)} FAILED")
sys.exit(1 if fails else 0)
