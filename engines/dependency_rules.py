"""Shared rules for deciding which plugin requirements can be offered for installation with pip.

No tkinter and no other toolkit imports, so every part of the toolkit (Plugin Manager, start-up
check, tests) can use the same rules.
"""
import importlib.metadata
import importlib.util

# Listed in some PLUGIN_INFO["requires"] but they are programs or parts of Python itself (the plugin
# runs the julia / Rscript executable), not packages from PyPI. pip must never be asked for them.
# PyPI has an unrelated package called "julia" (a bridge, not the Julia language), so the name alone
# cannot be trusted: this list wins.
NOT_PIP = {"julia", "r", "tkinter", "ctypes"}


def is_not_pip(name):
    """True for a 'requires' entry that is a program or built into Python, never a pip package."""
    return str(name).strip().lower() in NOT_PIP


def is_installed(pkg, mapping=None):
    """True if the pip package `pkg` is installed: looked up by its pip name in the installed-package
    list first (crtomo-tools, python-docx, scikit-learn ...), then by import name via `mapping`."""
    if str(pkg).strip().lower() == "ctypes":
        return True
    try:
        importlib.metadata.version(pkg)
        return True
    except Exception:
        pass
    try:
        return importlib.util.find_spec((mapping or {}).get(pkg, pkg)) is not None
    except Exception:
        return False


# ---------------------------------------------------------------------------------------------------------------
# pip names, which packages may be installed without asking, and which imports a plugin really needs
# ---------------------------------------------------------------------------------------------------------------
import ast

# A plugin's 'requires' (or an import) sometimes gives the IMPORT name; pip wants the PROJECT name.
IMPORT_TO_PIP = {
    "PIL": "pillow", "cv2": "opencv-python", "bs4": "beautifulsoup4", "skimage": "scikit-image",
    "sklearn": "scikit-learn", "yaml": "pyyaml", "serial": "pyserial", "odf": "odfpy", "pyvisa": "PyVISA",
    "google.genai": "google-genai",
}

# Well-known projects on PyPI. These may be installed automatically for a plugin that is switched on.
# Anything else (small hardware or niche drivers, a package from a downloaded plugin) is shown to the user
# first: pip runs the package's own install code, and a name that is merely similar can be a different project.
WELL_KNOWN = {
    "numpy", "pandas", "scipy", "matplotlib", "seaborn", "scikit-learn", "scikit-image", "pillow", "openpyxl", "xlrd",
    "odfpy", "requests", "pyserial", "pyvisa", "beautifulsoup4", "python-docx", "opencv-python", "geopandas", "shapely",
    "pyproj", "rasterio", "folium", "contextily", "plotly", "joblib", "emcee", "corner", "arviz", "missingno",
    "mapclassify", "osmnx", "fastapi", "uvicorn", "websockets", "pyngrok", "simplekml", "netcdf4", "xgboost", "pykrige",
    "harmonica", "pyvista", "pygimli", "trame", "trimesh", "anthropic", "openai", "google-genai", "pymodbus",
    "pynmea2", "pyzbar", "bleak", "statsmodels", "sympy", "pypdf", "pdfplumber", "ttkbootstrap", "packaging",
    "pyyaml", "flask", "dash", "reportlab", "markdown", "jinja2", "polars", "pyarrow", "segno",
}

# Packages that the plugins shipped WITH the toolkit declare in their 'requires'. Each name was looked up on PyPI
# and is the project the plugin means. They install automatically (with the progress window) when the plugin is on,
# so the user is never asked about the toolkit's own dependencies. Plugins downloaded from the store never get
# this: split_auto is told to ask for those.
BUNDLED_PLUGIN_DEPS = {
    "mplcursors", "compositional", "colour-science", "simpeg", "discretize", "pyimpspec", "petthermotools", "juliapkg", "descartes", "rioxarray", "nistchempy",
    "pysacio", "cymseed3", "xdas", "gprstudio", "reda", "crtomo-tools", "aurora", "martas", "qzfm", "lsm303d",
    "pyrtklib", "instrumentman", "adafruit-circuitpython-ads1x15", "adafruit-circuitpython-bno055",
}
WELL_KNOWN = WELL_KNOWN | BUNDLED_PLUGIN_DEPS


def pip_name(name):
    """The pip project name for a 'requires' entry or an import name."""
    n = str(name).strip()
    return IMPORT_TO_PIP.get(n, n)


def split_auto(names, ask_always=()):
    """(install without asking, ask first): well-known projects go in the first list, everything else in the second.
    `ask_always` = plugin ids' packages that come from a downloaded plugin are passed by the caller as names to ask for."""
    auto, ask = [], []
    for n in names:
        p = pip_name(n)
        (ask if p in ask_always or p.lower() not in WELL_KNOWN else auto).append(p)
    return list(dict.fromkeys(auto)), list(dict.fromkeys(ask))


def required_imports(source):
    """Top-level import names a module needs to be imported at all: imports at module level that are not inside a
    try / except. Imports inside functions or guarded by try / except ImportError are optional features."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return set()
    out = set()

    def visit(nodes):
        for node in nodes:
            if isinstance(node, ast.Import):
                out.update(a.name.split(".")[0] for a in node.names)
            elif isinstance(node, ast.ImportFrom):
                if node.module and not node.level:
                    out.add(node.module.split(".")[0])
            elif isinstance(node, (ast.If, ast.With, ast.For, ast.While)):
                visit(node.body); visit(getattr(node, "orelse", []))
            # ast.Try / FunctionDef / ClassDef bodies are deliberately not visited
    visit(tree.body)
    return out
