"""Code paths that need optional libraries (matchms, scikit-image, trimesh, emcee).
Run: xvfb-run -a /tmp/tkenv/bin/python tests/test_sw_libs.py"""
import sys, os, base64, struct, tempfile, traceback, importlib.util, warnings
from pathlib import Path
from unittest import mock
import numpy as np
import matplotlib
matplotlib.use("Agg")

SW = Path(__file__).resolve().parents[1] / "plugins" / "software"
TMP = Path(tempfile.mkdtemp())
FAILED, SKIPPED = [], []


def load(name):
    spec = importlib.util.spec_from_file_location(name, SW / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def check(*libs):
    def deco(fn):
        missing = [l for l in libs if importlib.util.find_spec(l) is None]
        if missing:
            SKIPPED.append(f"{fn.__name__} ({', '.join(missing)})")
            return fn
        try:
            fn()
            print("ok  ", fn.__name__)
        except Exception:
            FAILED.append(fn.__name__)
            print("FAIL", fn.__name__)
            traceback.print_exc()
        return fn
    return deco


class Var:
    def __init__(self, v): self.v = v
    def get(self): return self.v
    def set(self, v): self.v = v


class Queue:
    """Like the plugins' ThreadSafeUI: callbacks run later, not inside the worker."""
    def __init__(self): self.q = []
    def schedule(self, f): self.q.append(f)
    def drain(self):
        while self.q:
            self.q.pop(0)()


class Now:
    def __init__(self, target, daemon=None): self.t = target
    def start(self): self.t()


def fake(cls, mod, **attrs):
    o = cls.__new__(cls)
    for k in ("progress", "status_label", "manual_label", "ui_queue"):
        setattr(o, k, mock.MagicMock())
    o.ui_queue = Queue()
    for k, v in attrs.items():
        setattr(o, k, v)
    return o


def run_threaded(mod, obj, method):
    with mock.patch.object(mod.threading, "Thread", Now), mock.patch.object(mod, "messagebox") as mb:
        getattr(obj, method)()
        obj.ui_queue.drain()
    return mb


# ---------------------------------------------------------------- matchms
def write_mzml(path, ms_level, mz, inten):
    def arr(values, name):
        b = base64.b64encode(np.asarray(values, "<f8").tobytes()).decode()
        return (f'<binaryDataArray encodedLength="{len(b)}">'
                '<cvParam cvRef="MS" accession="MS:1000523" name="64-bit float" value=""/>'
                '<cvParam cvRef="MS" accession="MS:1000576" name="no compression" value=""/>'
                f'<cvParam cvRef="MS" accession="MS:1000514" name="{name}" value=""/>'
                f'<binary>{b}</binary></binaryDataArray>')
    path.write_text(
        '<?xml version="1.0" encoding="utf-8"?><mzML xmlns="http://psi.hupo.org/ms/mzml" version="1.1.0">'
        '<run id="r"><spectrumList count="1">'
        f'<spectrum index="0" id="scan=1" defaultArrayLength="{len(mz)}">'
        f'<cvParam cvRef="MS" accession="MS:1000511" name="ms level" value="{ms_level}"/>'
        '<scanList count="1"><scan><cvParam cvRef="MS" accession="MS:1000016" name="scan start time" '
        'value="1.5" unitCvRef="UO" unitAccession="UO:0000031" unitName="minute"/></scan></scanList>'
        f'<binaryDataArrayList count="2">{arr(mz, "m/z array")}{arr(inten, "intensity array")}'
        '</binaryDataArrayList></spectrum></spectrumList></run></mzML>')


def write_mzxml(path, ms_level, mz, inten):
    b = base64.b64encode(b"".join(struct.pack(">ff", m, i) for m, i in zip(mz, inten))).decode()
    path.write_text(
        '<?xml version="1.0" encoding="ISO-8859-1"?><mzXML xmlns="http://sashimi.sourceforge.net/schema_revision/mzXML_3.2">'
        f'<msRun scanCount="1"><scan num="1" msLevel="{ms_level}" peaksCount="{len(mz)}" retentionTime="PT90S">'
        f'<peaks precision="32" byteOrder="network" contentType="m/z-int">{b}</peaks></scan></msRun></mzXML>')


MZ, INT = [41.0, 55.0, 69.0], [10.0, 100.0, 50.0]
MSP = ("NAME: A\nNum Peaks: 3\n41 10\n55 100\n69 50\n\n"
       "NAME: B\nNum Peaks: 3\n91 100\n105 40\n119 5\n\n")


@check("matchms")
def chem_ms_load_and_match():
    mod = load("advanced_chem_ms_suite")
    (TMP / "l.msp").write_text(MSP)
    (TMP / "q.mgf").write_text("BEGIN IONS\nPEPMASS=100\n41 10\n55 100\n69 50\nEND IONS\n")
    for level in (1, 2):
        write_mzml(TMP / f"m{level}.mzML", level, MZ, INT)
        write_mzxml(TMP / f"x{level}.mzXML", level, MZ, INT)
    tab = fake(mod.MSDeconvolutionTab, mod, ms_data=[], current_spectrum=None, library=[], matches=[],
               peaks=[], spectrum_listbox=mock.MagicMock(), match_listbox=mock.MagicMock(),
               lib_label=mock.MagicMock(),
               tolerance_var=Var(0.1), sim_method_var=Var("CosineGreedy"))
    tab._plot_spectrum = lambda **k: None
    for name in ("q.mgf", "l.msp", "m1.mzML", "m2.mzML", "x1.mzXML", "x2.mzXML"):
        tab.ms_data = []
        with mock.patch.object(mod, "messagebox") as mb:
            tab._load_ms_file(str(TMP / name))
        assert not mb.showerror.called, (name, mb.showerror.call_args)
        assert len(tab.ms_data) >= 1, f"{name}: nothing loaded"
        assert np.allclose(tab.current_spectrum.mz, MZ), name
    with mock.patch.object(mod, "filedialog") as fd:
        fd.askopenfilename.return_value = str(TMP / "l.msp")
        tab._load_library()
    assert len(tab.library) == 2
    tab._load_ms_file(str(TMP / "q.mgf"))
    for method in ("CosineGreedy", "ModifiedCosine"):
        tab.sim_method_var = Var(method)
        tab.matches = []
        mb = run_threaded(mod, tab, "_match_spectrum")
        if method == "CosineGreedy":
            assert not mb.showerror.called, mb.showerror.call_args
            assert tab.matches[0][1] == "A" and abs(tab.matches[0][0] - 1) < 1e-6, tab.matches
            assert tab.matches[1][0] == 0
        else:   # library has no precursor m/z: must be reported, not crash
            assert mb.showerror.called and "precursor" in str(mb.showerror.call_args).lower()


@check("matchms")
def chromatography_match():
    mod = load("chromatography_analysis_suite")
    (TMP / "l.msp").write_text(MSP)
    tab = fake(mod.MSDeconvolutionTab, mod, library=list(mod.load_from_msp(str(TMP / "l.msp"))),
               mz_axis=np.arange(41.0, 70.0), match_listbox=mock.MagicMock(),
               sim_method_var=Var("CosineGreedy"), tolerance_var=Var(0.1))
    spec = np.zeros(29)
    spec[[0, 14, 28]] = INT
    tab.current_component = {"spectrum": spec, "time": 1.0}
    mb = run_threaded(mod, tab, "_match_spectrum")
    assert not mb.showerror.called, mb.showerror.call_args
    assert tab.match_listbox.insert.call_args_list[0].args[1] == "A: 1.000"
    tab.sim_method_var = Var("ModifiedCosine")
    mb = run_threaded(mod, tab, "_match_spectrum")
    assert mb.showerror.called and "precursor" in str(mb.showerror.call_args).lower()


# ---------------------------------------------------------------- scikit-image
def discs(shape, centres, r, value=1.0):
    img = np.zeros(shape)
    yy, xx = np.ogrid[:shape[0], :shape[1]]
    for cy, cx in centres:
        img[(yy - cy) ** 2 + (xx - cx) ** 2 <= r * r] = value
    return img


@check("skimage")
def molbio_cell_counting():
    mod = load("molecular_biology_suite")
    E = mod.CellCountingEngine
    # two touching discs and one separate disc = 3 cells
    img = discs((100, 160), [(50, 40), (50, 66), (50, 125)], 15)
    res = E.watershed_segmentation(img, min_distance=10)
    assert res["count"] == 3, res["count"]
    assert 27 < res["mean_diameter"] < 33, res["mean_diameter"]
    v = E.viability_staining(img, discs((100, 160), [(50, 80)], 12))
    assert (v["live_count"], v["dead_count"]) == (3, 1), v
    assert E.watershed_segmentation(np.zeros((50, 50)))["count"] == 0
    from skimage.io import imsave
    imsave(TMP / "c.png", (img * 255).astype(np.uint8))
    loaded = E.load_counting_data(str(TMP / "c.png"))
    assert E.watershed_segmentation(loaded["image"])["count"] == 3


@check("skimage")
def molbio_colonies():
    mod = load("molecular_biology_suite")
    img = discs((200, 200), [(40, 40), (40, 140), (100, 100), (160, 60), (150, 150)], 8, 0.9) + 0.05
    with warnings.catch_warnings():
        warnings.simplefilter("error", FutureWarning)
        res = mod.ColonyCounterEngine.detect_colonies(img, 3, 30, circularity=0.7)
    assert res["count"] == 5, res["count"]


# ---------------------------------------------------------------- trimesh
@check("trimesh")
def virtual_microscopy_mesh():
    import trimesh
    mod = load("virtual_microscopy_pro")
    cyl = trimesh.creation.cylinder(radius=10, height=40, sections=64).subdivide().subdivide()
    scene = trimesh.Scene([cyl])
    for ext in ("stl", "ply", "obj"):
        cyl.export(TMP / f"c.{ext}")
    p = fake(mod.VirtualMicroscopyProPlugin, mod, mesh=None, features=None, curvature_map=None,
             mesh_info_var=Var(""), status_var=Var(""), scale_var=Var(1.0), sensitivity_var=Var(0.2),
             ax_3d=mock.MagicMock(), canvas_3d=mock.MagicMock())
    for ext in ("stl", "ply", "obj"):
        with mock.patch.object(mod, "filedialog") as fd, mock.patch.object(mod, "messagebox") as mb:
            fd.askopenfilename.return_value = str(TMP / f"c.{ext}")
            p._load_3d_mesh()
        assert not mb.showerror.called, mb.showerror.call_args
        assert abs(p.mesh.area - 2 * np.pi * 10 * 50) / (2 * np.pi * 500) < 0.01, p.mesh.area
    with mock.patch.object(mod, "messagebox") as mb, mock.patch.object(mod.plt, "show"):
        p._curvature_analysis()
        p._detect_features()
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            p._extract_profile()
        fig = mod.plt.gcf()
        xy = fig.axes[0].lines[0].get_xydata()
        p._unwrap_cylinder()
        mod.plt.close("all")
    assert not mb.showerror.called, mb.showerror.call_args
    assert not [x for x in w if "to_planar" in str(x.message)]
    assert np.allclose(sorted(np.ptp(xy, axis=0)), [20, 40], atol=0.2), np.ptp(xy, axis=0)
    with mock.patch.object(mod, "filedialog") as fd:
        fd.asksaveasfilename.return_value = str(TMP / "r.json")
        p._export_3d_results()
    import json
    assert json.loads((TMP / "r.json").read_text())["mesh_info"]["faces"] == len(p.mesh.faces)


# ---------------------------------------------------------------- lithic
@check("skimage", "cv2")
def lithic_labels():
    mod = load("lithic_morphometrics")
    p = fake(mod.LithicMorphometricsPlugin, mod, edge_status=mock.MagicMock(),
             classification_label=mock.MagicMock())
    log = []
    p._log_result = log.append
    p._plot_edge_damage = lambda *a: None
    t = np.linspace(0, 2 * np.pi, 100, endpoint=False)
    p.outline_points = np.column_stack([50 * np.cos(t), 50 * np.sin(t)])
    p.fourier_coefficients = [dict(A=50, B=0, C=0, D=50)]
    p._edge_damage_analysis()
    p._classify_shape()
    assert sum("unsourced heuristic" in line for line in log) == 2, log


# ---------------------------------------------------------------- dating / emcee
@check("emcee", "corner")
def dating_bayesian():
    mod = load("dating_integration")
    np.random.seed(1)
    depths = np.arange(0, 101, 10.0)
    truth = 100 + 20 * depths
    ages = truth + 30 * np.random.standard_normal(len(depths))
    errors = np.full(len(depths), 30.0)
    m = mod.BayesianAgeDepthModel()
    s = m.run_mcmc(depths, ages, errors, n_walkers=32, n_steps=1500, n_burn=1000)
    r = m.predict(np.linspace(0, 100, 101), s)
    assert np.all(np.diff(r["median"]) > 0), "ages must increase with depth"
    assert abs(np.median(r["median"] - (100 + 20 * r["depths"]))) < 60
    assert 17 < np.median(r["acc_rate_samples"]) < 23
    # Student-t dating errors (rbacon): a 600-yr outlier, checked against rbacon
    bad = ages.copy()
    bad[5] += 600
    m2 = mod.BayesianAgeDepthModel()
    r2 = m2.predict(r["depths"], m2.run_mcmc(depths, bad, errors, n_steps=1500, n_burn=1000))
    assert abs(r2["median"][50] - 1233) < 130, r2["median"][50]   # rbacon 4.0.2 on the same data: 1233
    # user priors, then the diagnostic / corner plots
    m.run_mcmc(depths, ages, errors, n_steps=200, n_burn=200,
               prior_info={"acc_rate_prior": (20.0, 10.0), "memory_prior": (0.7, 0.1)})
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(2, 2)
    p = fake(mod.EnhancedDatingIntegrationPlugin, mod, mcmc_figure=fig, mcmc_canvas=mock.MagicMock(),
             corner_figure=plt.figure(), corner_canvas=mock.MagicMock())
    p.mcmc_ax1, p.mcmc_ax2, p.mcmc_ax3, p.mcmc_ax4 = ax.ravel()
    p._generate_mcmc_diagnostics(m.chain)
    p._generate_corner_plot(m.samples)
    assert len(p.corner_figure.axes) == 4
    plt.close("all")


for s in SKIPPED:
    print("skip", s)
print(f"{len(FAILED)} failed, {len(SKIPPED)} skipped")
sys.exit(1 if FAILED else 0)
