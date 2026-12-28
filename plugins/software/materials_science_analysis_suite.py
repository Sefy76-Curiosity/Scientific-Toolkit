"""
MATERIALS SCIENCE ANALYSIS SUITE v2.5 – ACADEMIC EDITION
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
One sample. All techniques. Complete correlation.
Free for academic use – because science shouldn't need a budget.

Tabs organized by property, not instrument:
🔬 Surface & Imaging    (AFM · Profilometry · Hardness mapping)
⚡ Static Mechanical    (Tensile · Nanoindentation · Bulk Hardness)
🔄 Dynamic Mechanical   (DMA · Fatigue · Rheology)
🧪 Porosity & Surface   (BET · BJH · t-plot)
📊 Particle Analysis    (DLS · Zeta potential ready)
🌡️ Thermal Properties   (Conductivity · Diffusivity · DSC/TGA ready)

All models are real implementations (Oliver-Pharr 1992, CONTIN ILT,
ASTM E1049 rainflow, Basquin 1910, etc.). No stubs. No placeholders.
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""

PLUGIN_INFO = {
    "id":          "materials_science_analysis_suite",
    "field":       "Materials Science",
    "name":        "Materials Science Suite (Academic Edition)",
    "category":    "software",
    "icon":        "🎓",
    "version":     "2.5.0",
    "author":      "Sefy Levy",
    "description": "Integrated materials analysis: AFM·Tensile·Nanoindent·DMA·BET·DLS·Rheology·Fatigue – project-based, correlated",
    "requires": [
        "numpy",           # Core array operations
        "pandas",          # Data loading and manipulation
        "scipy",           # Curve fitting, statistics, signal processing
        "matplotlib",      # All plotting and visualization
        "gwyfile"          # AFM file support (NO LONGER OPTIONAL)
    ],
    "optional": [
        "mp_api"           # Materials Project API (still optional)
    ],
    "window_size": "1400x950",
}
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog
import numpy as np
import pandas as pd
import threading
import queue
import json
import datetime
import re
from math import gamma as _gamma
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple, Any
import warnings
warnings.filterwarnings("ignore")

# Optional AFM support
try:
    import gwyfile
    HAS_GWY = True
except ImportError:
    HAS_GWY = False

try:
    import matplotlib
    matplotlib.use("TkAgg")
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
    from matplotlib.figure import Figure
    from matplotlib.patches import Rectangle
    HAS_MPL = True
except ImportError:
    HAS_MPL = False

try:
    from scipy.optimize import curve_fit, minimize, minimize_scalar, nnls
    from scipy.stats import linregress
    from scipy.signal import find_peaks, savgol_filter
    from scipy.integrate import trapezoid as trapz
    from scipy.linalg import lstsq as sp_lstsq
    from scipy.ndimage import uniform_filter1d, label as nd_label, gaussian_filter
    from scipy.interpolate import griddata
    HAS_SCIPY = True
except ImportError:
    HAS_SCIPY = False

try:
    from mp_api.client import MPRester
    HAS_MP_API = True
except ImportError:
    HAS_MP_API = False

# ─────────────────────────────────────────────────────────────────
# Constants & Configuration
# ─────────────────────────────────────────────────────────────────

C_HEADER  = "#2C3E50"
C_ACCENT  = "#E67E22"
C_ACCENT2 = "#27AE60"
C_ACCENT3 = "#3498DB"
C_LIGHT   = "#F5F5F5"
C_STATUS  = "#27AE60"
C_WARN    = "#E74C3C"
C_SURFACE = "#9B59B6"  # Purple for surface tab
C_STATIC  = "#E67E22"  # Orange for static
C_DYNAMIC = "#3498DB"  # Blue for dynamic
C_POROSITY= "#27AE60"  # Green for porosity
C_PARTICLE= "#F39C12"  # Yellow for particle
C_THERMAL = "#1ABC9C"  # Teal for thermal

PLOT_COLORS = [C_ACCENT, C_ACCENT2, C_ACCENT3, "#9B59B6", "#F39C12", "#1ABC9C"]

_CFG = Path.home() / ".scikit_mat_v2.json"

# ─────────────────────────────────────────────────────────────────
# Industry Standard Column Names Dictionary
# ─────────────────────────────────────────────────────────────────

afm_columns = ['Timestamp', 'Sample_ID', 'Instrument', 'Scan_Size_um', 'Pixels', 'Sa_nm', 'Sq_nm', 'Sz_nm', 'Ssk', 'Sku', 'Sdr_pct', 'Grain_Count']
nano_columns = ['Timestamp', 'Sample_ID', 'Instrument', 'Tip', 'Hardness_GPa', 'Modulus_GPa', 'Reduced_Modulus_GPa', 'Max_Load_mN', 'Contact_Depth_nm', 'Stiffness_mN_nm', 'Pop_ins', 'Fit_R²', 'Displacement_nm', 'Load_mN']
bet_columns = ['Timestamp', 'Sample_ID', 'Instrument', 'Adsorbate', 'Mass_g', 'BET_Surface_m2_g', 'BET_C', 'BET_R²', 'Micropore_Volume_cc_g', 'External_SA_m2_g', 'DR_Volume_cc_g', 'DR_Energy_kJ_mol', 'HK_Pore_Size_nm', 'BJH_Pore_Size_nm', 'BJH_Pore_Volume_cc_g', 'Rouquerol_Passed', 'Rouquerol_Range', 'Relative_Pressure', 'Volume_Adsorbed_cc_g']
dls_columns = ['Timestamp', 'Sample_ID', 'Instrument', 'Dispersant', 'Temperature_C', 'Z_Average_nm', 'PDI', 'Intercept', 'Fit_R²', 'Peaks', 'D10_nm', 'D50_nm', 'D90_nm', 'Span', 'Zeta_mV', 'Conductivity_ms_cm', 'Size_nm', 'Intensity_pct']
rheo_columns = ['Timestamp', 'Sample_ID', 'Instrument', 'Geometry', 'Model', 'η₀_Pa_s', 'η∞_Pa_s', 'n', 'λ_s', 'τ₀_Pa', 'R²', 'Thixotropy_Area', 'Shear_Rate_s', 'Viscosity_Pa_s', 'Shear_Stress_Pa']
mech_columns = ['Timestamp', 'Sample_ID', 'Instrument', 'Test_Type', 'Sample_Geometry', 'Gauge_Length_mm', 'Crosshead_mm_min', 'E_GPa', 'Yield_MPa', 'UTS_MPa', 'Elongation_%', 'Toughness_MJ_m3', 'Strain', 'Stress', 'File']
thermal_columns = ['Timestamp', 'Sample_ID', 'Instrument', 'Method', 'k_RT_W_mK', 'α_mm2_s', 'cp_J_gK', 'Density_g_cm3', 'T_Range', 'Fit_R²', 'File']
hardness_columns = ['Timestamp', 'Sample_ID', 'Instrument', 'Scale', 'N_Indents', 'Mean_HV', 'Std_HV', 'Min_HV', 'Max_HV', 'Hardness_MPa', 'File']
profilometry_columns = ['Timestamp', 'Sample_ID', 'Instrument', 'Mode', 'Scan_mm', 'Ra_um', 'Rq_um', 'Rz_um', 'Rsk', 'Rku', 'Rsm_mm', 'Sa_um', 'Sq_um', 'File']

techniques = {
    "AFM": afm_columns,
    "Nanoindentation": nano_columns,
    "BET Surface Area": bet_columns,
    "DLS/Zeta Potential": dls_columns,
    "Rheology": rheo_columns,
    "Mechanical Testing": mech_columns,
    "Thermal Conductivity": thermal_columns,
    "Microhardness": hardness_columns,
    "Profilometry": profilometry_columns
}

# Optional: Print them in a structured way
def print_techniques():
    """Print all technique column definitions in a formatted way."""
    print("\n" + "="*60)
    print("INDUSTRY STANDARD COLUMN NAMES BY TECHNIQUE")
    print("="*60)
    for technique, columns in techniques.items():
        print(f"\n{technique}:")
        print("-" * len(technique))
        for col in columns:
            print(f"  • {col}")
    print("="*60)

# You can call this when the plugin loads if you want to see the structure
# print_techniques()

# ─────────────────────────────────────────────────────────────────
# Config helpers (keep these as they are)
# ─────────────────────────────────────────────────────────────────
def _load_cfg() -> dict:
    try:
        return json.loads(_CFG.read_text()) if _CFG.exists() else {}
    except Exception:
        return {}

def _save_cfg(cfg: dict):
    try:
        _CFG.write_text(json.dumps(cfg, indent=2))
    except Exception:
        pass


# ══════════════════════════════════════════════════════════════════
# ThreadSafeUI and ToolTip classes
# ══════════════════════════════════════════════════════════════════

class ThreadSafeUI:
    def __init__(self, root):
        self.root = root
        self.q: queue.Queue = queue.Queue()
        self._poll()

    def _poll(self):
        try:
            while True:
                self.q.get_nowait()()
        except queue.Empty:
            pass
        finally:
            self.root.after(50, self._poll)

    def schedule(self, cb: Callable):
        self.q.put(cb)


class ToolTip:
    def __init__(self, w, text):
        self.w = w
        self.text = text
        self.tip = None
        w.bind("<Enter>", self._show)
        w.bind("<Leave>", self._hide)

    def _show(self, _=None):
        x = self.w.winfo_rootx() + 20
        y = self.w.winfo_rooty() + 20
        self.tip = tk.Toplevel(self.w)
        self.tip.wm_overrideredirect(True)
        self.tip.wm_geometry(f"+{x}+{y}")
        tk.Label(self.tip, text=self.text, background="#FFFACD",
                 relief=tk.SOLID, borderwidth=1, font=("Arial", 8)).pack()

    def _hide(self, _=None):
        if self.tip:
            self.tip.destroy()
            self.tip = None


# ══════════════════════════════════════════════════════════════════
# PROJECT MANAGER – THE HEART OF THE SUITE
# ══════════════════════════════════════════════════════════════════

class AnalysisLogger:
    """Records every analysis step for reproducibility."""

    def __init__(self):
        self.entries = []
        self.current_sample = None

    def start_sample(self, sample_name: str):
        self.current_sample = sample_name

    def log(self, tab: str, action: str, details: Dict[str, Any] = None):
        timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        entry = {
            "timestamp": timestamp,
            "sample": self.current_sample or "Unknown",
            "tab": tab,
            "action": action,
            "details": details or {}
        }
        self.entries.append(entry)
        print(f"[LOG] {timestamp} | {tab} | {action}")

    def get_log_text(self) -> str:
        lines = []
        for e in self.entries:
            lines.append(f"[{e['timestamp']}] {e['sample']} | {e['tab']} | {e['action']}")
            if e['details']:
                for k, v in e['details'].items():
                    lines.append(f"  └─ {k}: {v}")
        return "\n".join(lines)

    def export(self, path: str):
        with open(path, 'w') as f:
            f.write(self.get_log_text())


class ProjectManager:
    """Manages one sample, all its data, across all techniques."""

    def __init__(self):
        self.sample_name = "Untitled Project"
        self.sample_notes = ""
        self.created = datetime.datetime.now().isoformat()
        self.modified = self.created

        # Data containers for each technique
        self.surface_data = {}
        self.static_data = {}
        self.dynamic_data = {}
        self.porosity_data = {}
        self.particle_data = {}
        self.thermal_data = {}

        self.correlations = {}
        self.logger = AnalysisLogger()
        self.current_tab = None

    def new_project(self, name: str):
        self.sample_name = name
        self.created = datetime.datetime.now().isoformat()
        self.modified = self.created
        self.surface_data.clear()
        self.static_data.clear()
        self.dynamic_data.clear()
        self.porosity_data.clear()
        self.particle_data.clear()
        self.thermal_data.clear()
        self.correlations.clear()
        self.logger = AnalysisLogger()
        self.logger.start_sample(name)
        self.logger.log("Project", f"New project created: {name}")

    def load_project(self, path: str):
        try:
            with open(path, 'r') as f:
                data = json.load(f)
            self.sample_name = data.get('sample_name', 'Loaded Project')
            self.sample_notes = data.get('sample_notes', '')
            self.created = data.get('created', self.created)
            self.modified = datetime.datetime.now().isoformat()
            self.surface_data = data.get('surface_data', {})
            self.static_data = data.get('static_data', {})
            self.dynamic_data = data.get('dynamic_data', {})
            self.porosity_data = data.get('porosity_data', {})
            self.particle_data = data.get('particle_data', {})
            self.thermal_data = data.get('thermal_data', {})
            self.logger = AnalysisLogger()
            self.logger.start_sample(self.sample_name)
            self.logger.log("Project", f"Project loaded: {path}")
            return True
        except Exception as e:
            print(f"Error loading project: {e}")
            return False

    def save_project(self, path: str):
        data = {
            'sample_name': self.sample_name,
            'sample_notes': self.sample_notes,
            'created': self.created,
            'modified': datetime.datetime.now().isoformat(),
            'surface_data': self.surface_data,
            'static_data': self.static_data,
            'dynamic_data': self.dynamic_data,
            'porosity_data': self.porosity_data,
            'particle_data': self.particle_data,
            'thermal_data': self.thermal_data,
        }
        try:
            with open(path, 'w') as f:
                json.dump(data, f, indent=2)
            self.logger.log("Project", f"Project saved: {path}")
            return True
        except Exception as e:
            print(f"Error saving project: {e}")
            return False

    def add_data(self, tab: str, key: str, value: Any):
        container = getattr(self, f"{tab}_data", None)
        if container is not None:
            container[key] = value
            self.modified = datetime.datetime.now().isoformat()
            self.logger.log(tab.capitalize(), f"Added data: {key}",
                           {"type": type(value).__name__})

    def get_data(self, tab: str, key: str, default=None):
        container = getattr(self, f"{tab}_data", None)
        if container is not None:
            return container.get(key, default)
        return default

    def get_all_data_for_correlation(self):
        results = {}
        if 'roughness' in self.surface_data:
            results.update(self.surface_data['roughness'])
        if 'grains' in self.surface_data:
            results['grain_size_nm'] = self.surface_data['grains'].get('mean_size')
        if 'hardness_map' in self.surface_data:
            results['surface_hardness_gpa'] = self.surface_data['hardness_map'].get('mean')
        if 'tensile' in self.static_data:
            results.update(self.static_data['tensile'])
        if 'nanoindent' in self.static_data:
            ni = self.static_data['nanoindent']
            results['nano_H_gpa'] = ni.get('H')
            results['nano_E_gpa'] = ni.get('E_s')
        if 'dma' in self.dynamic_data:
            results.update(self.dynamic_data['dma'])
        if 'fatigue' in self.dynamic_data:
            results.update(self.dynamic_data['fatigue'])
        if 'bet' in self.porosity_data:
            results.update(self.porosity_data['bet'])
        if 'bjh' in self.porosity_data:
            results.update(self.porosity_data['bjh'])
        if 'dls' in self.particle_data:
            results.update(self.particle_data['dls'])
        return results


class CorrelationEngine:
    """Cross-tab analysis and visualization."""

    def __init__(self, project: ProjectManager):
        self.project = project

    def grain_size_vs_hardness(self) -> Optional[Dict]:
        grain_size = self.project.get_data('surface', 'grain_size_nm')
        hardness = self.project.get_data('static', 'nano_H_gpa')
        if grain_size is None or hardness is None:
            return None
        if isinstance(grain_size, (list, np.ndarray)) and isinstance(hardness, (list, np.ndarray)):
            if len(grain_size) == len(hardness) and len(grain_size) > 2:
                inv_sqrt_d = 1.0 / np.sqrt(np.array(grain_size))
                slope, intercept, r_value, p_value, std_err = linregress(inv_sqrt_d, hardness)
                return {
                    'type': 'hall_petch',
                    'H0': float(intercept),
                    'k': float(slope),
                    'R2': float(r_value**2),
                    'x': grain_size,
                    'y': hardness
                }
        return None

    def surface_area_vs_particle_size(self) -> Optional[Dict]:
        ssa = self.project.get_data('porosity', 'BET_surface_m2g')
        d50 = self.project.get_data('particle', 'D50_nm')
        if ssa is None or d50 is None:
            return None
        return {
            'type': 'ssa_vs_d',
            'bet_ssa': ssa,
            'dls_d50': d50,
            'ratio': ssa * d50 / 6000
        }

    def get_available_correlations(self) -> List[str]:
        available = []
        if (self.project.get_data('surface', 'grain_size_nm') and
            self.project.get_data('static', 'nano_H_gpa')):
            available.append("Grain Size vs Hardness (Hall-Petch)")
        if (self.project.get_data('porosity', 'BET_surface_m2g') and
            self.project.get_data('particle', 'D50_nm')):
            available.append("BET Surface Area vs DLS Particle Size")
        if (self.project.get_data('dynamic', 'Tg_C') and
            self.project.get_data('dynamic', 'Ea_kJmol')):
            available.append("Tg vs Activation Energy")
        return available

# ══════════════════════════════════════════════════════════════════
# Base AnalysisTab class (connected to ProjectManager)
# ══════════════════════════════════════════════════════════════════

class AnalysisTab:
    """Base class for all analysis tabs."""

    def __init__(self, parent, app, ui_queue: ThreadSafeUI, tab_name: str, tab_key: str):
        self.parent = parent
        self.app = app
        self.ui_queue = ui_queue
        self.tab_name = tab_name
        self.tab_key = tab_key
        self.frame = ttk.Frame(parent)

        self.project = None
        self.logger = None

        self.samples = []
        self.selected_sample_idx = None
        self._update_id = None
        self.import_mode_var = tk.StringVar(value="auto")

        self.sample_combo = None
        self.status_label = None
        self.import_indicator = None
        self.uncertainty_button = None
        self.manual_label = None
        self.manual_frame = None
        self.selector_frame = None
        self.content_frame = None

        self.uncertainty_plugin = self._get_uncertainty_plugin()
        self._build_base_ui()
        if hasattr(self.app, "data_hub") and self.app.data_hub is not None:
            self.app.data_hub.register_observer(self)
        self.frame.after_idle(self.refresh_sample_list)

    def _get_column(self, sample: dict, *candidates, default=None):
        """
        Find first column key in sample that contains any of the candidate
        substrings (case‑insensitive). Return parsed array, or default if none.
        """
        if not sample:
            return default
        lower_keys = {k.lower(): k for k in sample.keys()}
        for cand in candidates:
            cand_lower = cand.lower()
            for lkey, orig_key in lower_keys.items():
                if cand_lower in lkey:
                    val = sample[orig_key]
                    try:
                        arr = self._parse_col(val, f"column {orig_key}")
                        return arr
                    except Exception:
                        continue
        return default

    def set_project(self, project: ProjectManager):
        self.project = project
        self.logger = project.logger if project else None

    def log_action(self, action: str, details: Dict = None):
        if self.logger:
            self.logger.log(self.tab_name, action, details)

    def _get_uncertainty_plugin(self):
        if not hasattr(self.app, 'plugin_manager') or self.app.plugin_manager is None:
            return None
        for pid in ("uncertainty_propagation", "niget", "uncertainty"):
            p = self.app.plugin_manager.get_plugin(pid)
            if p is not None:
                return p
        return None

    def propagate_uncertainty(self, func, params, cov, xdata, ydata) -> dict:
        if self.uncertainty_plugin and hasattr(self.uncertainty_plugin, "propagate"):
            try:
                return self.uncertainty_plugin.propagate(func, params, cov, xdata, ydata)
            except Exception:
                pass
        return self._monte_carlo(func, params, cov, xdata)

    @staticmethod
    def _monte_carlo(func, params, cov, xdata, n=2000) -> dict:
        names = list(params.keys())
        vals = np.array(list(params.values()), dtype=float)
        cov = np.atleast_2d(np.array(cov, dtype=float))
        ev = np.linalg.eigvalsh(cov)
        if np.any(ev < 0):
            cov += np.eye(len(vals)) * (abs(ev.min()) + 1e-14)
        try:
            samp = np.random.multivariate_normal(vals, cov, n)
            y_samp = np.array([func(xdata, *s) for s in samp])
            stderr = {k: float(np.sqrt(max(cov[i, i], 0))) for i, k in enumerate(names)}
            return {
                "stderr": stderr,
                "y_mean": np.mean(y_samp, axis=0),
                "y_std": np.std(y_samp, axis=0),
                "ci95_lo": np.percentile(y_samp, 2.5, axis=0),
                "ci95_hi": np.percentile(y_samp, 97.5, axis=0),
                "method": f"Monte Carlo ({n} samples)"
            }
        except Exception:
            stderr = {k: float(np.sqrt(max(cov[i, i], 0))) for i, k in enumerate(names)}
            return {"stderr": stderr, "method": "std-errors only"}

    def _get_mp_key(self) -> str:
        return _load_cfg().get("mp_api_key", "")

    def _save_mp_key(self, key: str):
        cfg = _load_cfg()
        cfg["mp_api_key"] = key
        _save_cfg(cfg)

    def query_material_db(self, formula: str):
        if not HAS_MP_API:
            return None, "mp-api not installed  →  pip install mp-api"
        key = self._get_mp_key()
        if not key:
            return None, "No API key – enter one in the 🔍 Materials DB dialog"
        try:
            with MPRester(key) as mpr:
                docs = mpr.summary.search(
                    formula=formula,
                    fields=["material_id", "formula_pretty", "bulk_modulus",
                            "shear_modulus", "poisson_ratio",
                            "formation_energy_per_atom", "density"])
            return (docs, None) if docs else (None, f"No entries for '{formula}'")
        except Exception as exc:
            return None, str(exc)

    def _build_base_ui(self):
        mode_row = tk.Frame(self.frame, bg=C_LIGHT, height=30)
        mode_row.pack(fill=tk.X)
        mode_row.pack_propagate(False)

        tk.Label(mode_row, text="📥 Import:", font=("Arial", 8, "bold"),
                 bg=C_LIGHT).pack(side=tk.LEFT, padx=5)

        for txt, val in [("Auto (main table)", "auto"), ("Manual (file)", "manual")]:
            tk.Radiobutton(mode_row, text=txt, variable=self.import_mode_var,
                           value=val, command=self._switch_mode,
                           bg=C_LIGHT, font=("Arial", 7)).pack(side=tk.LEFT, padx=4)

        self.import_indicator = tk.Label(mode_row, text="🔄 Auto",
                                         font=("Arial", 7), bg=C_LIGHT, fg=C_STATUS)
        self.import_indicator.pack(side=tk.RIGHT, padx=10)

        btn_row = tk.Frame(mode_row, bg=C_LIGHT)
        btn_row.pack(side=tk.RIGHT, padx=5)

        self.uncertainty_button = ttk.Button(btn_row, text="📊 Uncertainty",
                                              command=self._on_uncertainty, state=tk.DISABLED)
        self.uncertainty_button.pack(side=tk.LEFT, padx=2)

        ttk.Button(btn_row, text="🔍 Materials DB",
                   command=self._on_query_db).pack(side=tk.LEFT, padx=2)

        self.selector_frame = tk.Frame(self.frame, bg="white")
        self.selector_frame.pack(fill=tk.X, padx=5, pady=3)

        tk.Label(self.selector_frame, text=f"{self.tab_name} – Sample:",
                 font=("Arial", 9, "bold"), bg="white").pack(side=tk.LEFT, padx=5)

        self.sample_combo = ttk.Combobox(self.selector_frame, state="readonly", width=55)
        self.sample_combo.pack(side=tk.LEFT, padx=5, fill=tk.X, expand=True)
        self.sample_combo.bind("<<ComboboxSelected>>", self._on_combo_select)

        ttk.Button(self.selector_frame, text="🔄",
                   command=self.refresh_sample_list).pack(side=tk.RIGHT, padx=5)

        self.manual_frame = tk.Frame(self.frame, bg="white")
        ttk.Button(self.manual_frame, text="📂 Load File",
                   command=self._manual_import).pack(side=tk.LEFT, padx=5)

        self.manual_label = tk.Label(self.manual_frame, text="No file loaded",
                                      font=("Arial", 7), bg="white", fg="#888")
        self.manual_label.pack(side=tk.LEFT, padx=8)

        self.status_label = tk.Label(self.frame, text="", font=("Arial", 8),
                                      bg="white", fg=C_STATUS, anchor=tk.W)
        self.status_label.pack(fill=tk.X, padx=8, pady=1)

        self.content_frame = tk.Frame(self.frame, bg="white")
        self.content_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=3)

    def _switch_mode(self):
        if self.import_mode_var.get() == "auto":
            self.selector_frame.pack(fill=tk.X, padx=5, pady=3)
            self.manual_frame.pack_forget()
            self.import_indicator.config(text="🔄 Auto")
            self.refresh_sample_list()
        else:
            self.selector_frame.pack_forget()
            self.manual_frame.pack(fill=tk.X, padx=5, pady=3)
            self.import_indicator.config(text="📁 Manual")

    def _manual_import(self):
        pass

    def get_samples(self) -> list:
        if hasattr(self.app, "data_hub") and self.app.data_hub is not None:
            return self.app.data_hub.get_all()
        return []

    def on_data_changed(self, event, *args):
        if self.import_mode_var.get() == "auto":
            if self._update_id:
                self.frame.after_cancel(self._update_id)
            self._update_id = self.frame.after(500, self._delayed_refresh)

    def _delayed_refresh(self):
        self.refresh_sample_list()
        self._update_id = None

    def refresh_sample_list(self):
        if not self.frame.winfo_exists():
            return
        if self.import_mode_var.get() != "auto":
            return
        self.samples = self.get_samples()
        labels = [f"{'✅' if self._sample_has_data(s) else '○'} {i}: {s.get('Sample_ID', f'Sample {i}')}"
                  for i, s in enumerate(self.samples)]
        if self.sample_combo and self.sample_combo.winfo_exists():
            self.sample_combo["values"] = labels
        good = sum(1 for s in self.samples if self._sample_has_data(s))
        self.status_label.config(text=f"Samples: {len(self.samples)}  |  With data: {good}")
        if self.selected_sample_idx is not None and self.selected_sample_idx < len(self.samples):
            if self.sample_combo and self.sample_combo.winfo_exists():
                self.sample_combo.set(labels[self.selected_sample_idx])
        elif labels:
            for i, s in enumerate(self.samples):
                if self._sample_has_data(s):
                    self.selected_sample_idx = i
                    if self.sample_combo and self.sample_combo.winfo_exists():
                        self.sample_combo.set(labels[i])
                    self._load_sample_data(i)
                    break

    def _sample_has_data(self, sample: dict) -> bool:
        return False

    def _load_sample_data(self, idx: int):
        pass

    def _on_combo_select(self, _=None):
        sel = self.sample_combo.get()
        if not sel:
            return
        try:
            idx = int(sel.split(":")[0].strip().lstrip("✅○").strip())
            self.selected_sample_idx = idx
            self._load_sample_data(idx)
        except (ValueError, IndexError):
            pass

    def _on_uncertainty(self):
        messagebox.showinfo("Uncertainty", "Run an analysis first to enable uncertainty.")

    def _on_query_db(self):
        dlg = tk.Toplevel(self.frame)
        dlg.title("Materials Project Lookup")
        dlg.geometry("540x420")
        dlg.transient(self.frame)

        ar = tk.Frame(dlg)
        ar.pack(fill=tk.X, padx=10, pady=6)
        tk.Label(ar, text="API Key:", width=8).pack(side=tk.LEFT)
        api_var = tk.StringVar(value=self._get_mp_key())
        ttk.Entry(ar, textvariable=api_var, width=36, show="*").pack(side=tk.LEFT, padx=4)
        ttk.Button(ar, text="Save", command=lambda: self._save_mp_key(api_var.get())).pack(side=tk.LEFT)

        qr = tk.Frame(dlg)
        qr.pack(fill=tk.X, padx=10, pady=4)
        tk.Label(qr, text="Formula:", width=8).pack(side=tk.LEFT)
        fvar = tk.StringVar()
        ttk.Entry(qr, textvariable=fvar, width=22).pack(side=tk.LEFT, padx=4)
        ttk.Button(qr, text="🔍 Search", command=lambda: self._run_db_search(api_var, fvar, dlg)).pack(side=tk.LEFT)

        of = tk.Frame(dlg)
        of.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        out = tk.Text(of, height=16, font=("Courier", 8), wrap=tk.WORD)
        sb = ttk.Scrollbar(of, command=out.yview)
        out.config(yscrollcommand=sb.set)
        out.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb.pack(side=tk.RIGHT, fill=tk.Y)

        if not HAS_MP_API:
            out.insert(tk.END, "mp-api not installed.\npip install mp-api\n")

    def _run_db_search(self, api_var, fvar, dlg):
        formula = fvar.get().strip()
        if not formula:
            return
        self._save_mp_key(api_var.get())
        out = dlg.winfo_children()[-1].winfo_children()[0]
        out.delete("1.0", tk.END)
        out.insert(tk.END, f"Searching '{formula}' …\n")
        dlg.update()

        def worker():
            docs, err = self.query_material_db(formula)
            def show():
                out.delete("1.0", tk.END)
                if err:
                    out.insert(tk.END, f"Error: {err}\n")
                    return
                for d in docs[:8]:
                    out.insert(tk.END, f"\n{'─'*38}\n{d.material_id}  {d.formula_pretty}\n")
                    for attr, lbl in [("density", "Density (g/cm³)"),
                                      ("bulk_modulus", "Bulk mod. (GPa)"),
                                      ("shear_modulus", "Shear mod. (GPa)"),
                                      ("poisson_ratio", "Poisson"),
                                      ("formation_energy_per_atom", "ΔHf/atom (eV)")]:
                        v = getattr(d, attr, None)
                        if v is not None:
                            out.insert(tk.END, f"  {lbl}: {v:.3f}\n")
                out.insert(tk.END, f"\n≤8 of {len(docs)} results shown.\n")
            self.ui_queue.schedule(show)

        threading.Thread(target=worker, daemon=True).start()

    @classmethod
    def _has_col(cls, s: dict, *keys: str) -> bool:
        for k in keys:
            v = s.get(k, None)
            if v is None:
                return False
            if isinstance(v, str) and not v.strip():
                return False
        return True

    @classmethod
    def _get_col(cls, s: dict, key: str) -> str:
        v = s.get(key, '')
        return v.strip() if isinstance(v, str) else (str(v) if v is not None else '')

    @staticmethod
    def _parse_col(val, label: str) -> np.ndarray:
        if val is None:
            raise ValueError(f"{label}: value is None")
        try:
            import pandas as pd
            if pd.isna(val):
                raise ValueError(f"{label}: value is NaN/NA")
        except (TypeError, ValueError):
            pass

        if isinstance(val, (list, tuple, np.ndarray)):
            arr = np.asarray(val, dtype=float)
            return arr.flatten()

        if isinstance(val, str):
            s = val.strip()
            if not s:
                raise ValueError(f"{label}: empty string")
            if s.startswith('[') and s.endswith(']'):
                s = s[1:-1].strip()
            parts = [x.strip() for x in re.split(r'[;, \t]+', s) if x.strip()]
            if not parts:
                raise ValueError(f"{label}: no numeric tokens")
            try:
                return np.array([float(p) for p in parts], dtype=float)
            except ValueError as e:
                raise ValueError(f"{label}: cannot parse '{s[:80]}': {e}")

        arr = np.asarray(val, dtype=float)
        return arr.reshape(1) if arr.ndim == 0 else arr

    @staticmethod
    def _parse_array(value):
        """Convert stored values into numpy arrays safely."""
        import numpy as np
        import json

        if value is None or value in ("", "None"):
            return None

        try:
            if isinstance(value, (list, tuple)):
                return np.array(value, dtype=float)

            if isinstance(value, str):
                # Remove surrounding whitespace AND quotes
                value = value.strip().strip('"')
                if not value:
                    return None

                # JSON array
                if value.startswith("[") and value.endswith("]"):
                    return np.array(json.loads(value), dtype=float)

                # Comma‑separated numbers
                parts = [v.strip() for v in value.split(",") if v.strip()]
                if parts:
                    return np.array([float(v) for v in parts], dtype=float)

            return None

        except Exception:
            return None


# ══════════════════════════════════════════════════════════════════
# TensileAnalyzer (Your original code preserved)
# ══════════════════════════════════════════════════════════════════

class TensileAnalyzer:
    @staticmethod
    def youngs_modulus(strain, stress, e_range=(5e-4, 2.5e-3)):
        mask = (strain >= e_range[0]) & (strain <= e_range[1])
        if mask.sum() < 2:
            n = max(2, int(0.05 * len(strain)))
            mask = np.zeros(len(strain), bool)
            mask[:n] = True
        sl, ic, r, *_ = linregress(strain[mask], stress[mask])
        return float(sl), float(r**2)

    @staticmethod
    def youngs_modulus_fit(strain, stress, e_range=(5e-4, 2.5e-3)):
        """As youngs_modulus, but also returns the intercept of the fitted line: (E, intercept, r2)."""
        mask = (strain >= e_range[0]) & (strain <= e_range[1])
        if mask.sum() < 2:
            n = max(2, int(0.05 * len(strain)))
            mask = np.zeros(len(strain), bool)
            mask[:n] = True
        sl, ic, r, *_ = linregress(strain[mask], stress[mask])
        return float(sl), float(ic), float(r**2)

    @staticmethod
    def yield_strength_offset(strain, stress, E, offset=2e-3, intercept=0.0):
        """Offset yield strength: the stress where the curve falls below the line of slope E shifted right by `offset`
        (strain, as a fraction). `intercept` is the stress intercept of the elastic fit, so a toe region does not move
        the line. The curve starts above that line and crosses it going down; NaN when it never does (no yield reached)."""
        strain = np.asarray(strain, float)
        stress = np.asarray(stress, float)
        d = stress - (E * (strain - offset) + intercept)
        for i in range(1, len(stress)):
            if d[i - 1] > 0 and d[i] <= 0:
                t = d[i - 1] / (d[i - 1] - d[i])
                return float(stress[i - 1] + t * (stress[i] - stress[i - 1]))
        return float("nan")

    @staticmethod
    def true_from_engineering(strain, stress):
        """True stress and true strain from engineering values (constant volume, uniform deformation, i.e. up to the
        UTS only): sigma_t = sigma (1 + eps), eps_t = ln(1 + eps)."""
        e = np.asarray(strain, float)
        return np.log1p(e), np.asarray(stress, float) * (1 + e)

    @staticmethod
    def uts(stress):
        return float(np.max(stress))

    @staticmethod
    def fracture_strain(strain, stress, threshold=0.1):
        cutoff = np.max(stress) * threshold
        idx = np.where(stress > cutoff)[0]
        return float(strain[idx[-1]]) if len(idx) else float(strain[-1])

    @staticmethod
    def hollomon(eps_p, K, n):
        return K * np.abs(eps_p)**n

    @staticmethod
    def voce(eps, s0, s_sat, ec):
        return s0 + (s_sat - s0) * (1 - np.exp(-eps / (ec + 1e-12)))

    @staticmethod
    def swift(eps_p, K, e0, n):
        return K * (e0 + np.abs(eps_p))**n

    @classmethod
    def fit_hardening(cls, strain, stress, sigma_y, model="Hollomon"):
        iy = np.searchsorted(stress, sigma_y)
        if iy >= len(strain) - 3:
            iy = len(strain) // 5
        eps_p = strain[iy:] - strain[iy]
        sig = stress[iy:]
        mask = eps_p > 1e-5
        eps_pm, sigm = eps_p[mask], sig[mask]
        if len(eps_pm) < 3:
            return None
        try:
            if model == "Hollomon":
                sl, ic, r, *_ = linregress(np.log(eps_pm + 1e-20), np.log(sigm + 1e-20))
                K = float(np.exp(ic))
                n = float(sl)
                res = sigm - cls.hollomon(eps_pm, K, n)
                r2 = float(1 - np.sum(res**2) / (np.var(sigm) * len(sigm) + 1e-30))
                X = np.column_stack([np.ones(len(eps_pm)), np.log(eps_pm + 1e-20)])
                yl = np.log(sigm + 1e-20)
                s2 = float(np.sum((yl - X @ np.array([ic, sl]))**2) / max(len(yl) - 2, 1))
                c = s2 * np.linalg.inv(X.T @ X)          # covariance of (ln K, n) from the regression itself
                cov = np.array([[K * K * c[0, 0], K * c[0, 1]], [K * c[0, 1], c[1, 1]]])
                return dict(model="Hollomon", K=K, n=n, r2=r2, cov=cov,
                            func=cls.hollomon, params=[K, n],
                            param_names=["K", "n"], eps_p=eps_pm, sig=sigm)
            elif model == "Voce":
                xdata = strain[iy:][mask]
                p0 = [sigm[0], sigm[-1], 0.05]
                bounds = ([0, sigm[0], 1e-4], [np.inf, np.inf, np.inf])
                popt, pcov = curve_fit(cls.voce, xdata, sigm, p0=p0,
                                       bounds=bounds, maxfev=12000)
                res = sigm - cls.voce(xdata, *popt)
                r2 = float(1 - np.sum(res**2) / (np.var(sigm) * len(sigm) + 1e-30))
                return dict(model="Voce", sigma0=popt[0], sigma_sat=popt[1],
                            eps_c=popt[2], r2=r2, cov=pcov,
                            func=cls.voce, params=list(popt),
                            param_names=["sigma0", "sigma_sat", "eps_c"],
                            eps_p=xdata, sig=sigm)
            elif model == "Swift":
                K0 = float(sigm[0] / (1e-3 + eps_pm[0])**0.2)
                p0 = [K0, 1e-3, 0.2]
                bounds = ([0, 1e-6, 0], [np.inf, 1.0, 1.0])
                popt, pcov = curve_fit(cls.swift, eps_pm, sigm, p0=p0,
                                       bounds=bounds, maxfev=12000)
                res = sigm - cls.swift(eps_pm, *popt)
                r2 = float(1 - np.sum(res**2) / (np.var(sigm) * len(sigm) + 1e-30))
                return dict(model="Swift", K=popt[0], eps0=popt[1], n=popt[2],
                            r2=r2, cov=pcov, func=cls.swift, params=list(popt),
                            param_names=["K", "eps0", "n"], eps_p=eps_pm, sig=sigm)
        except Exception:
            return None

    @staticmethod
    def crystal_plasticity_rss(stress, M=3.06):
        return stress / M

    @staticmethod
    def load_csv(path):
        df = pd.read_csv(path)
        s_col = next((c for c in df.columns if any(x in c.lower()
                       for x in ["strain", "ε", "eps"])), df.columns[0])
        ss_col = next((c for c in df.columns if any(x in c.lower()
                        for x in ["stress", "σ", "sig", "mpa"])), df.columns[1])
        return np.asarray(df[s_col], float), np.asarray(df[ss_col], float)


# ══════════════════════════════════════════════════════════════════
# NanoindentationAnalyzer (Your original code preserved)
# ══════════════════════════════════════════════════════════════════

class NanoindentationAnalyzer:
    AREA_FUNCTIONS = {
        "Berkovich": lambda h: 24.5 * h**2,
        "Vickers": lambda h: 24.5 * h**2,
        "Cube-corner": lambda h: 2.598 * h**2,
        "Conical 60°": lambda h: np.pi * (np.tan(np.radians(60)) * h)**2,
        "Conical 70.3°": lambda h: 2.598 * h**2,
        "Spherical": lambda h, R=1000: 2 * np.pi * R * h - np.pi * h**2,
    }

    @classmethod
    def fit_unloading(cls, h, P, fit_top=0.50):
        n = len(h)
        i0 = max(0, int(n * (1 - fit_top)))
        hf = h[i0:]
        Pf = P[i0:]

        def power_law(hh, alpha, m, hf_):
            return alpha * (np.maximum(hh - hf_, 0))**m

        try:
            hf0 = hf[-1] - 0.01 * (hf[0] - hf[-1])
            p0 = [Pf[0] / (hf[0] - hf[-1] + 1e-9)**1.5, 1.5, hf0]
            bnds = ([0, 1.0, hf[-1] - 5], [np.inf, 3.0, hf[0]])
            popt, pcov = curve_fit(power_law, hf, Pf, p0=p0,
                                   bounds=bnds, maxfev=8000)
            alpha, m, hf_val = popt
            S = alpha * m * (h[-1] - hf_val)**(m - 1)
            return {"alpha": alpha, "m": m, "hf": hf_val, "S": S, "cov": pcov}
        except Exception:
            sl, *_ = linregress(hf, Pf)
            return {"alpha": 0, "m": 1, "hf": hf[-1], "S": float(sl), "cov": None}

    @classmethod
    def oliver_pharr(cls, h_load, P_load, h_unload, P_unload,
                     indenter="Berkovich", tip_radius=1000.0, epsilon=0.75):
        P_max = float(np.max(P_load))
        h_max = float(h_load[np.argmax(P_load)])
        fit = cls.fit_unloading(h_unload, P_unload)
        S = fit["S"]
        h_c = h_max - epsilon * P_max / (S + 1e-20)
        area_fn = cls.AREA_FUNCTIONS.get(indenter, cls.AREA_FUNCTIONS["Berkovich"])
        A_c = area_fn(h_c, tip_radius) if indenter == "Spherical" else area_fn(h_c)
        A_c = max(A_c, 1e-6)
        H = P_max / A_c
        E_r = (np.sqrt(np.pi) / 2) * S / np.sqrt(A_c)
        return {"P_max": P_max, "h_max": h_max, "h_c": h_c,
                "A_c": A_c, "S": S, "H": H, "E_r": E_r, "fit": fit}

    @classmethod
    def sample_modulus(cls, E_r, nu_s=0.3, nu_i=0.07, E_i=1140e3):
        inv_E_r = 1.0 / (E_r + 1e-30)
        inv_E_i = (1 - nu_i**2) / E_i
        inv_E_s = inv_E_r - inv_E_i
        E_s = (1 - nu_s**2) / inv_E_s if inv_E_s > 1e-30 else 0.0
        return float(E_s)

    @classmethod
    def detect_popins(cls, h, P, smooth_w=5, sigma_thresh=3.0):
        if not HAS_SCIPY or len(h) < 10:
            return np.array([], dtype=int)
        P_smooth = uniform_filter1d(P.astype(float), size=max(3, smooth_w))
        dPdh = np.gradient(P_smooth, h)
        mu = np.mean(dPdh)
        sd = np.std(dPdh)
        low_flag = (dPdh < mu - sigma_thresh * sd).astype(int)
        labeled, n_feat = nd_label(low_flag)
        popins = []
        for lab in range(1, n_feat + 1):
            idxs = np.where(labeled == lab)[0]
            best = idxs[np.argmin(dPdh[idxs])]
            popins.append(int(best))
        return np.array(popins, dtype=int)

    @staticmethod
    def load_csv(path):
        df = pd.read_csv(path)
        h_col = next((c for c in df.columns if any(x in c.lower()
                       for x in ["disp", "depth", "h"])), df.columns[0])
        p_col = next((c for c in df.columns if any(x in c.lower()
                       for x in ["load", "force", "p"])), df.columns[1])
        h = np.asarray(df[h_col], float)
        P = np.asarray(df[p_col], float)
        mi = np.argmax(P)
        return h[:mi+1], P[:mi+1], h[mi:], P[mi:]


# ══════════════════════════════════════════════════════════════════
# BETAnalyzer (Your original code preserved)
# ══════════════════════════════════════════════════════════════════

class BETAnalyzer:
    AVOGADRO = 6.02214076e23
    MOLAR_VOLUME = 22414.0
    SIGMA_N2 = 0.162e-18
    SIGMA_AR = 0.142e-18
    SIGMA_CO2 = 0.170e-18

    # Molecular cross-sectional areas in m2. IUPAC (Thommes et al., Pure Appl. Chem. 87 (2015) 1051, pp. 1062-1063) recommends
    # 0.162 nm2 for N2 at 77 K and 0.142 nm2 for Ar at 87 K. For Kr at 77 K it recommends no single value (0.17 to 0.23 nm2 are in use),
    # so Kr is not offered. CO2 (0.170 nm2) is kept from the earlier code but has not been checked against a source.
    _SIGMA = {"N2": 0.162e-18, "Ar": 0.142e-18, "CO2": 0.170e-18}

    @classmethod
    def rouquerol_select(cls, p_rel, v_ads, min_points=3):
        """
        Pick the pressure range for the BET fit by the consistency criteria of IUPAC 2015 (p. 1063), after Rouquerol et al.:
          1. C is positive;
          2. n(1 - p/p0) increases with p/p0 over the whole range (so the range ends at its maximum);
          3. p/p0 at the monolayer capacity, 1/(sqrt(C)+1), lies inside the range.
        The widest range of consecutive points that meets all three is returned as
        {"ok": True, "range": (p_low, p_high), "n_points": n, "C": ..., "V_m": ...}; if none does, {"ok": False, "why": ...}.
        """
        p = np.asarray(p_rel, float)
        v = np.asarray(v_ads, float)
        mask = (p > 0) & (p < 1) & (v > 0)
        p, v = p[mask], v[mask]
        order = np.argsort(p)
        p, v = p[order], v[order]
        if len(p) < min_points:
            return {"ok": False, "why": "fewer than %d points between 0 and 1" % min_points}
        r = v * (1.0 - p)
        end = len(p) - 1
        for i in range(len(r) - 1):                    # the range may not go past the maximum of n(1 - p/p0)
            if r[i + 1] < r[i]:
                end = i
                break
        y = 1.0 / (v * (1.0 / p - 1.0))
        for lo in range(0, end - min_points + 2):
            xs, ys = p[lo:end + 1], y[lo:end + 1]
            sl, ic = np.polyfit(xs, ys, 1)
            if ic <= 0 or sl <= 0:
                continue
            C = 1.0 + sl / ic
            if C <= 0:
                continue
            pm = 1.0 / (np.sqrt(C) + 1.0)
            if xs[0] <= pm <= xs[-1]:
                return {"ok": True, "range": (float(xs[0]), float(xs[-1])), "n_points": int(len(xs)), "C": float(C), "V_m": float(1.0 / (sl + ic))}
        return {"ok": False, "why": "no range of consecutive points meets the three criteria (C > 0, n(1-p/p0) rising, monolayer inside the range)"}

    @classmethod
    def rouquerol_range(cls, p_rel, v_ads):
        sel = cls.rouquerol_select(p_rel, v_ads)
        if sel["ok"]:
            return sel["range"]
        return (0.05, 0.30)                            # no valid range: the usual 0.05-0.30 window, and bet_fit() reports criteria_ok = False

    @classmethod
    def bet_transform(cls, p_rel, v_ads):
        p = np.asarray(p_rel)
        v = np.asarray(v_ads)
        mask = (p > 0) & (p < 1) & (v > 0)
        p, v = p[mask], v[mask]
        y = 1.0 / (v * (1.0 / p - 1.0))
        return p, y

    @classmethod
    def bet_fit(cls, p_rel, v_ads, p_range=None):
        if p_range is None:
            p_range = cls.rouquerol_range(p_rel, v_ads)
        x, y = cls.bet_transform(p_rel, v_ads)
        mask = (x >= p_range[0]) & (x <= p_range[1])
        if mask.sum() < 2:
            mid = len(x) // 2
            mask = np.zeros(len(x), bool)
            mask[max(0, mid - 3):mid + 3] = True
        xl, yl = x[mask], y[mask]
        sl, ic, r, *_ = linregress(xl, yl)
        V_m = 1.0 / (sl + ic + 1e-30)
        C = 1.0 + sl / (ic + 1e-30)
        pm = 1.0 / (np.sqrt(C) + 1.0) if C > 0 else float("nan")
        crit = bool(C > 0 and xl.min() <= pm <= xl.max())
        return {"slope": sl, "intercept": ic, "r2": float(r**2),
                "V_m": V_m, "C": C, "p_monolayer": float(pm), "criteria_ok": crit,
                "x_all": x, "y_all": y,
                "x_fit": xl, "y_fit": yl,
                "p_range": p_range}

    @classmethod
    def surface_area(cls, V_m, mass_g, adsorbate="N2"):
        if adsorbate not in cls._SIGMA:
            raise ValueError("No cross-sectional area for %r: use one of %s" % (adsorbate, ", ".join(cls._SIGMA)))
        sigma = cls._SIGMA[adsorbate]
        return (V_m * cls.AVOGADRO * sigma) / (cls.MOLAR_VOLUME * mass_g + 1e-30)

    @classmethod
    def bjh(cls, p_rel, v_ads, adsorbate="N2", T=77.4):
        p = np.asarray(p_rel)
        v = np.asarray(v_ads)
        order = np.argsort(p)
        p = p[order]
        v = v[order]
        mask = (p > 0.35) & (p < 0.999)
        if mask.sum() < 3:
            return None
        p, v = p[mask], v[mask]
        gamma = 8.85e-3
        V_L = 34.65e-6
        R = 8.314
        lnp = np.log(p + 1e-30)
        r_K = -2 * gamma * V_L / (R * T * lnp) * 1e9
        t = 0.354 * (-5.0 / lnp)**(1.0 / 3.0)
        rp = r_K + t
        rho_liq = 0.808
        V_liq = v / rho_liq * 0.001
        V_cum = np.cumsum(np.abs(np.diff(V_liq, prepend=V_liq[0])))
        dr = np.abs(np.diff(rp, prepend=rp[0]))
        dr = np.where(dr < 1e-6, 1e-6, dr)
        dVdr = np.abs(np.diff(V_cum, prepend=0)) / dr
        total_Vp = float(V_cum[-1])
        avg_dp = float(4 * total_Vp / (np.sum(dVdr * dr) + 1e-30))
        return {"rp": rp, "dVdr": dVdr, "V_cum": V_cum,
                "total_Vp": total_Vp, "avg_dp": avg_dp}

    @classmethod
    def t_plot(cls, p_rel, v_ads):
        p = np.asarray(p_rel)
        v = np.asarray(v_ads)
        mask = (p > 0) & (p < 1)
        p, v = p[mask], v[mask]
        log10p = np.log10(p + 1e-30)
        denom = 0.034 - log10p
        denom = np.where(denom < 1e-6, 1e-6, denom)
        t = np.sqrt(13.99 / denom)
        lin_mask = (t >= 3.5) & (t <= 6.0)
        if lin_mask.sum() < 2:
            lin_mask = np.ones(len(t), bool)
        tl, vl = t[lin_mask], v[lin_mask]
        if len(tl) < 2:
            return None
        sl, ic, r, *_ = linregress(tl, vl)
        S_ext = 15.47 * sl
        V_mic = ic * (34.7 / 22414.0)        # t-plot intercept, cm3(STP)/g -> cm3 liquid N2/g
        return {"t": t, "v_ads": v,
                "t_lin": tl, "v_lin": vl,
                "slope": sl, "intercept": ic,
                "S_ext": S_ext, "V_mic": V_mic, "r2": float(r**2)}

    @staticmethod
    def load_csv(path):
        df = pd.read_csv(path)
        p_col = next((c for c in df.columns if any(x in c.lower()
                       for x in ["p/p", "prel", "relative", "pressure"])), df.columns[0])
        v_col = next((c for c in df.columns if any(x in c.lower()
                       for x in ["volume", "v_ads", "adsorbed", "cm3"])), df.columns[1])
        return np.asarray(df[p_col], float), np.asarray(df[v_col], float)

# ══════════════════════════════════════════════════════════════════
# DLSAnalyzer (Your original code preserved)
# ══════════════════════════════════════════════════════════════════

class DLSAnalyzer:
    KB = 1.380649e-23

    @classmethod
    def cumulants(cls, tau, g2, beta=0.9):
        g1_sq = np.clip((g2 - 1.0) / (beta + 1e-12), 1e-12, 1.0)
        g1 = np.sqrt(g1_sq)
        mask = g1 > 0.01
        if mask.sum() < 4:
            mask = np.ones(len(tau), bool)
        t = tau[mask]
        y = np.log(g1[mask] + 1e-20)
        try:
            cov = None
            try:
                coeffs, cov = np.polyfit(t, y, 2, cov=True)      # needs more points than parameters + 1
            except Exception:
                coeffs = np.polyfit(t, y, 2)
            Gamma = -coeffs[1]
            mu2 = 2 * coeffs[0]       # ln g1 = c0 - Gamma*t + (mu2/2)*t^2  -> polyfit order: [c2, c1, c0]
            PDI = float(mu2 / (Gamma**2 + 1e-30))
            PDI = max(0.0, min(PDI, 1.0))
        except Exception:
            return None
        out = {"Gamma": float(Gamma), "mu2": float(mu2), "PDI": PDI,
               "g1": g1, "tau_fit": t, "g1_fit": np.exp(y)}
        if cov is not None and np.all(np.isfinite(cov)):
            # standard errors from the fit covariance; PDI by first-order (delta-method) propagation
            s_c2, s_c1 = float(np.sqrt(cov[0, 0])), float(np.sqrt(cov[1, 1]))
            cov_c2c1 = float(cov[0, 1])
            out["Gamma_err"] = s_c1
            out["mu2_err"] = 2 * s_c2
            # PDI = 2*c2 / c1^2 ; dPDI/dc2 = 2/c1^2 ; dPDI/dc1 = -4*c2/c1^3
            c2, c1 = float(coeffs[0]), float(coeffs[1])
            if abs(c1) > 1e-30:
                g2d, g1d = 2.0 / c1 ** 2, -4.0 * c2 / c1 ** 3
                var = g2d ** 2 * s_c2 ** 2 + g1d ** 2 * s_c1 ** 2 + 2 * g2d * g1d * cov_c2c1
                out["PDI_err"] = float(np.sqrt(max(var, 0.0)))
        return out

    @classmethod
    def gamma_to_diameter(cls, Gamma, q, eta, T):
        D_t = Gamma / (q**2 + 1e-30)
        D_h = cls.KB * T / (3 * np.pi * eta * D_t + 1e-30)
        return D_h * 1e9

    @classmethod
    def q_vector(cls, lam_nm, n, theta_deg):
        theta = np.radians(theta_deg)
        return (4 * np.pi * n / (lam_nm * 1e-9)) * np.sin(theta / 2)

    @classmethod
    def contin_ilt(cls, tau, g1, N_gamma=80, alpha=None):
        if not HAS_SCIPY:
            return None
        tau = np.asarray(tau, dtype=float)
        g1 = np.asarray(g1, dtype=float)
        g1 = np.clip(g1, 0, None)
        tau_pos = tau[tau > 0]
        if len(tau_pos) == 0:
            return None
        G_min = 0.3 / tau_pos.max()
        G_max = 3.0 / tau_pos.min()
        Gamma_grid = np.logspace(np.log10(G_min), np.log10(G_max), N_gamma)
        A = np.exp(-np.outer(tau, Gamma_grid))
        L = np.zeros((N_gamma - 2, N_gamma))
        for i in range(N_gamma - 2):
            L[i, i] = 1
            L[i, i + 1] = -2
            L[i, i + 2] = 1

        def solve(a):
            A_reg = np.vstack([A, np.sqrt(a) * L])
            b_reg = np.concatenate([g1, np.zeros(N_gamma - 2)])
            G, _ = nnls(A_reg, b_reg)
            return G

        if alpha is None:
            alphas = np.logspace(-8, 2, 40)
            res_norms = []
            reg_norms = []
            for a in alphas:
                G = solve(a)
                res_norms.append(np.linalg.norm(A @ G - g1))
                reg_norms.append(np.linalg.norm(L @ G))
            x = np.log(np.array(res_norms) + 1e-30)
            y = np.log(np.array(reg_norms) + 1e-30)
            dx = np.gradient(x)
            dy = np.gradient(y)
            ddx = np.gradient(dx)
            ddy = np.gradient(dy)
            kappa = np.abs(dx * ddy - dy * ddx) / (dx**2 + dy**2 + 1e-30)**1.5
            best_idx = int(np.argmax(kappa))
            alpha = float(alphas[best_idx])

        G_best = solve(alpha)
        return {"Gamma": Gamma_grid, "G": G_best, "alpha": alpha}

    @classmethod
    def stokes_einstein_d(cls, Gamma_grid, G, q, eta, T):
        D_t = Gamma_grid / (q**2 + 1e-30)
        d = cls.KB * T / (3 * np.pi * eta * D_t + 1e-30) * 1e9
        order = np.argsort(d)
        return d[order], G[order]

    @staticmethod
    def load_csv(path):
        df = pd.read_csv(path)
        cols_lower = [c.lower() for c in df.columns]
        if any("tau" in c or "g2" in c or "corr" in c for c in cols_lower):
            t_col = next((c for c in df.columns if any(x in c.lower() for x in ["tau", "time"])), df.columns[0])
            g_col = next((c for c in df.columns if any(x in c.lower() for x in ["g2", "corr", "acf"])), df.columns[1])
            return {"mode": "acf", "tau": np.asarray(df[t_col], float) * 1e-6,
                    "g2": np.asarray(df[g_col], float)}
        else:
            s_col = next((c for c in df.columns if any(x in c.lower() for x in ["size", "diam", "nm"])), df.columns[0])
            i_col = next((c for c in df.columns if any(x in c.lower() for x in ["int", "pct", "perce", "%"])), df.columns[1])
            return {"mode": "dist", "size": np.asarray(df[s_col], float),
                    "intensity": np.asarray(df[i_col], float)}


# ══════════════════════════════════════════════════════════════════
# RheologyAnalyzer (Your original code preserved)
# ══════════════════════════════════════════════════════════════════

class RheologyAnalyzer:
    @staticmethod
    def power_law(gd, K, n):
        return K * np.abs(gd)**(n)

    @staticmethod
    def carreau_yasuda(gd, eta0, eta_inf, lam, a, n):
        return (eta_inf + (eta0 - eta_inf) *
                (1 + (lam * np.abs(gd))**a)**((n - 1) / a))

    @staticmethod
    def cross(gd, eta0, eta_inf, K, m):
        return eta_inf + (eta0 - eta_inf) / (1 + (K * np.abs(gd))**m)

    @staticmethod
    def herschel_bulkley(gd, tau0, K, n):
        return tau0 + K * np.abs(gd)**n

    @staticmethod
    def burgers_creep(t, J0, J1, tau_r, eta2):
        return J0 + J1 * (1 - np.exp(-t / (tau_r + 1e-12))) + t / (eta2 + 1e-12)

    @staticmethod
    def fractional_maxwell(t, G_alpha, tau_alpha, alpha):
        return G_alpha * (t / (tau_alpha + 1e-12))**(-alpha) / _gamma(1 - alpha + 1e-12)

    @staticmethod
    def bingham(gd, tau0, eta_p):
        return tau0 + eta_p * np.abs(gd)

    @staticmethod
    def casson(gd, tau0, eta_c):
        # sqrt(tau) = sqrt(tau0) + sqrt(eta_c * gamma_dot)   (Bonn et al., Rev. Mod. Phys. 89, 035005, Eq. 4)
        return (np.sqrt(tau0) + np.sqrt(eta_c * np.abs(gd)))**2

    @staticmethod
    def _eta_of(stress_func):
        """Wrap a shear-stress model so it returns viscosity (stress / shear rate), the quantity that is plotted."""
        def f(x, *p):
            x = np.asarray(x, float)
            return stress_func(x, *p) / np.abs(x)
        return f

    @staticmethod
    def _line_cov(x, y):
        """Least-squares line y = a + b x: coefficients and their covariance matrix [[var a, cov], [cov, var b]]."""
        X = np.column_stack([np.ones_like(x), x])
        coef, *_ = np.linalg.lstsq(X, y, rcond=None)
        dof = max(len(x) - 2, 1)
        s2 = float(np.sum((y - X @ coef)**2) / dof)
        return coef, s2 * np.linalg.inv(X.T @ X)

    @classmethod
    def fit_flow(cls, gd, eta, model="Power Law"):
        gd = np.asarray(gd, float)
        eta = np.asarray(eta, float)
        mask = (gd > 0) & (eta > 0)
        gd, eta = gd[mask], eta[mask]
        if len(gd) < 3:
            return None
        order = np.argsort(gd)            # the starting guesses and bounds below assume ascending shear rate
        gd, eta = gd[order], eta[order]
        tau = eta * gd
        def r2_of(y, yfit):
            return float(1 - np.sum((y - yfit)**2) / (np.sum((y - np.mean(y))**2) + 1e-30))
        try:
            if model == "Power Law":
                # eta = K gd^(n-1): straight line in log-log; covariance from the regression itself
                coef, c = cls._line_cov(np.log(gd), np.log(eta))
                K, n = float(np.exp(coef[0])), float(coef[1]) + 1
                cov = np.array([[K * K * c[0, 0], K * c[0, 1]], [K * c[0, 1], c[1, 1]]])
                r2 = r2_of(eta, K * gd**(n - 1))
                return dict(model="Power Law", K=K, n=n, r2=r2, cov=cov,
                            func=cls._eta_of(cls.power_law), params=[K, n], param_names=["K", "n"])
            elif model == "Bingham":
                # tau = tau0 + eta_p gd, both coefficients kept non-negative
                from scipy.optimize import lsq_linear
                A = np.column_stack([np.ones_like(gd), gd])
                sol = lsq_linear(A, tau, bounds=(0, np.inf))
                tau0, eta_p = float(sol.x[0]), float(sol.x[1])
                coef, cov = cls._line_cov(gd, tau)
                return dict(model="Bingham", tau0=tau0, eta_p=eta_p, r2=r2_of(tau, tau0 + eta_p * gd), cov=cov,
                            func=cls._eta_of(cls.bingham), params=[tau0, eta_p], param_names=["τ₀", "η_p"])
            elif model == "Casson":
                # sqrt(tau) is linear in sqrt(gd); tau0 = a^2, eta_c = b^2
                from scipy.optimize import lsq_linear
                A = np.column_stack([np.ones_like(gd), np.sqrt(gd)])
                sol = lsq_linear(A, np.sqrt(tau), bounds=(0, np.inf))
                a, b = float(sol.x[0]), float(sol.x[1])
                tau0, eta_c = a * a, b * b
                _, c = cls._line_cov(np.sqrt(gd), np.sqrt(tau))
                J = np.diag([2 * a, 2 * b])
                return dict(model="Casson", tau0=tau0, eta_c=eta_c, r2=r2_of(tau, cls.casson(gd, tau0, eta_c)),
                            cov=J @ c @ J.T, func=cls._eta_of(cls.casson), params=[tau0, eta_c],
                            param_names=["τ₀", "η_c"])
            elif model == "Carreau-Yasuda":
                eta0_0 = float(eta[0])
                eta_inf_0 = float(eta[-1])
                lam0 = float(1.0 / gd[len(gd) // 2])
                p0 = [eta0_0, eta_inf_0, lam0, 2.0, 0.5]
                bnds = ([0, 0, 0, 0.1, 0], [np.inf, eta0_0, np.inf, 5.0, 1.0])
                popt, pcov = curve_fit(cls.carreau_yasuda, gd, eta,
                                       p0=p0, bounds=bnds, maxfev=12000)
                res = eta - cls.carreau_yasuda(gd, *popt)
                r2 = float(1 - np.sum(res**2) / (np.var(eta) * len(eta) + 1e-30))
                return dict(model="Carreau-Yasuda", eta0=popt[0], eta_inf=popt[1],
                            lam=popt[2], a=popt[3], n=popt[4], r2=r2, cov=pcov,
                            func=cls.carreau_yasuda, params=list(popt),
                            param_names=["η₀", "η∞", "λ", "a", "n"])
            elif model == "Cross":
                eta0_0 = float(eta[0])
                eta_inf_0 = float(eta[-1])
                p0 = [eta0_0, eta_inf_0, 1.0 / gd[len(gd) // 2], 0.8]
                bnds = ([0, 0, 0, 0], [np.inf, eta0_0, np.inf, 2.0])
                popt, pcov = curve_fit(cls.cross, gd, eta, p0=p0,
                                       bounds=bnds, maxfev=12000)
                res = eta - cls.cross(gd, *popt)
                r2 = float(1 - np.sum(res**2) / (np.var(eta) * len(eta) + 1e-30))
                return dict(model="Cross", eta0=popt[0], eta_inf=popt[1],
                            K=popt[2], m=popt[3], r2=r2, cov=pcov,
                            func=cls.cross, params=list(popt),
                            param_names=["η₀", "η∞", "K", "m"])
            elif model == "Herschel-Bulkley":
                p0 = [float(tau[0] * 0.1), float(max(tau[-1], 1e-12) / gd[-1]**0.5), 0.5]
                bnds = ([0, 0, 0], [np.inf, np.inf, 2.0])
                popt, pcov = curve_fit(cls.herschel_bulkley, gd, tau,
                                       p0=p0, bounds=bnds, maxfev=12000)
                res = tau - cls.herschel_bulkley(gd, *popt)
                r2 = float(1 - np.sum(res**2) / (np.var(tau) * len(tau) + 1e-30))
                return dict(model="Herschel-Bulkley", tau0=popt[0],
                            K=popt[1], n=popt[2], r2=r2, cov=pcov,
                            func=cls._eta_of(cls.herschel_bulkley), params=list(popt),
                            param_names=["τ₀", "K", "n"])
        except Exception:
            return None

    @classmethod
    def fit_burgers(cls, t, J):
        try:
            p0 = [float(J[0]), float(J[-1] - J[0]), float(t[len(t) // 4]), float(t[-1] / J[-1] * J[0])]
            bnds = ([0, 0, 1e-6, 1e-6], [np.inf, np.inf, np.inf, np.inf])
            popt, pcov = curve_fit(cls.burgers_creep, t, J, p0=p0,
                                   bounds=bnds, maxfev=12000)
            res = J - cls.burgers_creep(t, *popt)
            r2 = float(1 - np.sum(res**2) / (np.var(J) * len(J) + 1e-30))
            return dict(model="Burgers", J0=popt[0], J1=popt[1],
                        tau_r=popt[2], eta2=popt[3], r2=r2, cov=pcov,
                        func=cls.burgers_creep, params=list(popt),
                        param_names=["J₀", "J₁", "τ_r", "η₂"])
        except Exception:
            return None

    @classmethod
    def fit_fractional_maxwell(cls, t, G_rel):
        try:
            G0 = float(G_rel[0])
            p0 = [G0, float(t[len(t) // 3]), 0.5]
            bnds = ([0, 1e-6, 0.01], [np.inf, np.inf, 0.99])
            popt, pcov = curve_fit(cls.fractional_maxwell, t, G_rel,
                                   p0=p0, bounds=bnds, maxfev=12000)
            res = G_rel - cls.fractional_maxwell(t, *popt)
            r2 = float(1 - np.sum(res**2) / (np.var(G_rel) * len(G_rel) + 1e-30))
            return dict(model="Fractional Maxwell", G_alpha=popt[0],
                        tau_alpha=popt[1], alpha=popt[2], r2=r2, cov=pcov,
                        func=cls.fractional_maxwell, params=list(popt),
                        param_names=["G_α", "τ_α", "α"])
        except Exception:
            return None

    @staticmethod
    def load_csv(path):
        df = pd.read_csv(path)
        t_col = next((c for c in df.columns if any(x in c.lower() for x in
                       ["time", "t [", "t("])), df.columns[0])
        v_col = df.columns[1]
        return np.asarray(df[t_col], float), np.asarray(df[v_col], float)


# ══════════════════════════════════════════════════════════════════
# DMAAnalyzer (Your original code preserved)
# ══════════════════════════════════════════════════════════════════

class DMAAnalyzer:
    R_GAS = 8.314462618   # J/(mol K), exact in the 2019 SI (NIST CODATA)

    @classmethod
    def find_tg_tan_delta(cls, T, tan_delta):
        if not HAS_SCIPY:
            return None
        peaks, props = find_peaks(tan_delta, height=0.01 * tan_delta.max())
        if len(peaks) == 0:
            return None
        best = peaks[np.argmax(tan_delta[peaks])]
        return float(T[best])

    @classmethod
    def find_tg_E_prime_inflection(cls, T, E_prime):
        if not HAS_SCIPY or len(E_prime) < 5:
            return None
        smooth = savgol_filter(np.log10(E_prime + 1e-30), min(11, len(E_prime) // 3 * 2 + 1), 2)
        dEdT = np.gradient(smooth, T)
        idx = int(np.argmin(dEdT))
        return float(T[idx])

    @classmethod
    def wlf_shift(cls, T, T_ref, C1, C2):
        dT = T - T_ref
        return 10 ** (-C1 * dT / (C2 + dT + 1e-12))

    @classmethod
    def arrhenius_shift(cls, T_K, T_ref_K, Ea):
        return np.exp((Ea / cls.R_GAS) * (1 / T_K - 1 / T_ref_K))

    @classmethod
    def fit_wlf(cls, T_arr, log_aT, T_ref=None):
        if not HAS_SCIPY or len(T_arr) < 3:
            return None
        if T_ref is None:
            T_ref = float(T_arr[len(T_arr) // 2])
        T_ref = float(T_ref)

        def wlf_model(T, C1, C2):
            return -C1 * (T - T_ref) / (C2 + (T - T_ref) + 1e-12)

        try:
            popt, pcov = curve_fit(wlf_model, T_arr, log_aT,
                                   p0=[17.4, 51.6], maxfev=8000)
            res = log_aT - wlf_model(T_arr, *popt)
            r2 = float(1 - np.sum(res**2) / (np.var(log_aT) * len(log_aT) + 1e-30))
            return dict(C1=popt[0], C2=popt[1], T_ref=T_ref, r2=r2, cov=pcov)
        except Exception:
            return None

    @classmethod
    def fit_arrhenius(cls, T_K_arr, log_aT):
        if len(T_K_arr) < 3:
            return None
        inv_T = 1.0 / T_K_arr
        sl, ic, r, *_ = linregress(inv_T, log_aT)
        Ea_J = sl * cls.R_GAS * np.log(10)
        Ea_kJ = Ea_J / 1000
        return dict(Ea_kJ=Ea_kJ, slope=sl, intercept=ic, r2=float(r**2))

    @classmethod
    def shift_factors(cls, freq_lists, E_lists, T_list, T_ref, span=15.0):
        """Horizontal shift factors found from the data, not assumed: each isotherm is moved along log10(frequency) until
        its log10(modulus) best overlaps the neighbouring isotherm already placed (least squares over the overlap), working
        outward from the isotherm nearest T_ref. Returns (log10 a_T for each curve in input order, index of the reference
        curve), or None when two neighbouring curves overlap in fewer than 3 points. No vertical shift is applied, and a
        flat plateau (no slope in the overlap) cannot fix a shift."""
        n = len(T_list)
        T = np.asarray(T_list, float)
        lf = [np.log10(np.asarray(f, float)) for f in freq_lists]
        ly = [np.log10(np.asarray(e, float)) for e in E_lists]
        order = [np.argsort(x) for x in lf]
        lf = [x[o] for x, o in zip(lf, order)]
        ly = [y[o] for y, o in zip(ly, order)]
        ref = int(np.argmin(np.abs(T - T_ref)))
        shift = np.zeros(n)
        idx = np.argsort(T)
        pos = int(np.where(idx == ref)[0][0])

        def cost(x, i, j):
            xi = lf[i] + x
            xj = lf[j] + shift[j]
            m = (xi >= xj.min()) & (xi <= xj.max())
            if m.sum() < 3:
                return np.inf
            return float(np.mean((ly[i][m] - np.interp(xi[m], xj, ly[j]))**2))

        for direction in (+1, -1):
            k = pos + direction
            prev = ref
            while 0 <= k < n:
                i = int(idx[k])
                grid = np.arange(-15.0, 15.0, 0.01)
                c = np.array([cost(x, i, prev) for x in grid])
                if not np.isfinite(c).any():
                    return None
                x0 = float(grid[int(np.argmin(c))])
                r = minimize_scalar(lambda x: cost(x, i, prev), bounds=(x0 - 0.01, x0 + 0.01), method="bounded")
                shift[i] = float(r.x) if np.isfinite(r.fun) else x0
                prev = i
                k += direction
        return shift, ref

    @classmethod
    def build_master_curve(cls, freq_lists, E_prime_lists, E_dbl_lists, T_list, T_ref, method="WLF"):
        n = len(T_list)
        if n < 2 or not HAS_SCIPY:
            return None
        sf = cls.shift_factors(freq_lists, E_prime_lists, T_list, T_ref)
        if sf is None:
            return None
        log_aT, ref = sf
        T_ref_used = float(T_list[ref])          # the master curve is referred to the measured isotherm nearest T_ref

        master_freq, master_Ep, master_Edp = [], [], []
        for i, (f, Ep, Edp) in enumerate(zip(freq_lists, E_prime_lists, E_dbl_lists)):
            master_freq.append(np.asarray(f, float) * 10**log_aT[i])
            master_Ep.append(np.asarray(Ep, float))
            master_Edp.append(np.asarray(Edp, float))

        mf = np.concatenate(master_freq)
        mEp = np.concatenate(master_Ep)
        mEd = np.concatenate(master_Edp)
        order = np.argsort(mf)

        T_arr_K = np.array(T_list, dtype=float) + 273.15
        arr_result = cls.fit_arrhenius(T_arr_K, log_aT)
        wlf_result = cls.fit_wlf(np.array(T_list, dtype=float), log_aT, T_ref_used)

        return dict(master_freq=mf[order], master_Ep=mEp[order], master_Edp=mEd[order],
                    log_aT=log_aT, T_list=T_list, T_ref_used=T_ref_used,
                    arrhenius=arr_result, wlf=wlf_result)

    @staticmethod
    def load_csv(path):
        df = pd.read_csv(path)
        T_col = next((c for c in df.columns if "temp" in c.lower()), df.columns[0])
        Ep_col = next((c for c in df.columns if any(x in c.lower() for x in
                        ["storage", "e'", "e_p"])), df.columns[1])
        Ed_col = next((c for c in df.columns if any(x in c.lower() for x in
                        ["loss", "e''", "e_d", "tan"])), None)
        out = {"temperature": np.asarray(df[T_col], float),
               "E_prime": np.asarray(df[Ep_col], float)}
        if Ed_col:
            out["tan_delta"] = np.asarray(df[Ed_col], float)
        return out


# ══════════════════════════════════════════════════════════════════
# FatigueAnalyzer (Your original code preserved)
# ══════════════════════════════════════════════════════════════════

class FatigueAnalyzer:
    @staticmethod
    def basquin_fit(N_cycles, stress_amp):
        logN = np.log10(2 * N_cycles)
        logS = np.log10(stress_amp + 1e-30)
        sl, ic, r, *_ = linregress(logN, logS)
        b = float(sl)
        sigma_f = float(10**ic)
        r2 = float(r**2)
        return dict(sigma_f=sigma_f, b=b, r2=r2,
                    logN=logN, logS=logS)

    @staticmethod
    def endurance_limit(sigma_f, b, N_e=1e7):
        return sigma_f * (2 * N_e)**b

    @staticmethod
    def morrow_correction(sigma_a, sigma_m, sigma_f_prime, b, N_arr):
        sigma_f_eff = sigma_f_prime - sigma_m
        if sigma_f_eff <= 0:
            return np.full_like(N_arr, np.nan)
        N_life = 0.5 * (sigma_a / sigma_f_eff)**(1 / b)
        return N_life

    @staticmethod
    def goodman_correction(sigma_a, sigma_m, su, sigma_a0):
        denom = 1 - sigma_m / (su + 1e-30)
        return sigma_a0 * denom if denom > 0 else 0.0

    @classmethod
    def rainflow(cls, series: np.ndarray):
        pts = cls._extract_turning_points(series)
        if len(pts) < 3:
            return []
        cycles = []
        stack = []
        for pt in pts:
            stack.append(float(pt))
            while len(stack) >= 3:
                s = stack
                X = abs(s[-1] - s[-2])
                Y = abs(s[-2] - s[-3])
                if X >= Y:
                    mean = (s[-3] + s[-2]) / 2.0
                    rng = Y
                    count = 1.0 if len(s) > 3 else 0.5
                    cycles.append((rng, mean, count))
                    stack = stack[:-3] + [stack[-1]]
                else:
                    break
        for i in range(len(stack) - 1):
            rng = abs(stack[i + 1] - stack[i])
            mean = (stack[i + 1] + stack[i]) / 2.0
            cycles.append((rng, mean, 0.5))
        return cycles

    @staticmethod
    def _extract_turning_points(series: np.ndarray) -> np.ndarray:
        s = np.asarray(series, float)
        if len(s) < 2:
            return s
        tp = [s[0]]
        for i in range(1, len(s) - 1):
            if (s[i] > s[i - 1] and s[i] > s[i + 1]) or \
               (s[i] < s[i - 1] and s[i] < s[i + 1]):
                tp.append(s[i])
        tp.append(s[-1])
        return np.array(tp)

    @staticmethod
    def miner_damage(cycle_ranges, cycle_counts, sigma_f, b):
        D = 0.0
        for rng, cnt in zip(cycle_ranges, cycle_counts):
            sigma_a = rng / 2.0
            if sigma_a <= 0:
                continue
            N_i = 0.5 * (sigma_a / (sigma_f + 1e-30))**(1 / b)
            if N_i > 0:
                D += cnt / N_i
        return D

    @staticmethod
    def findley_critical_plane(sigma_a, tau_a, sigma_m, k, tau_f_prime, n_planes=181):
        thetas = np.linspace(0, np.pi, n_planes)
        F_vals = []
        for theta in thetas:
            cos2 = np.cos(2 * theta)
            sin2 = np.sin(2 * theta)
            sigma_n_amp = sigma_a * np.cos(theta)**2
            tau_amp = 0.5 * sigma_a * sin2 + tau_a * cos2
            sigma_n_max = sigma_n_amp + sigma_m * np.cos(theta)**2
            F = abs(tau_amp) + k * sigma_n_max
            F_vals.append(F)
        F_arr = np.array(F_vals)
        best = int(np.argmax(F_arr))
        F_max = float(F_arr[best])
        theta_crit = float(np.degrees(thetas[best]))
        sf = tau_f_prime / (F_max + 1e-30)
        return dict(F_max=F_max, theta_deg=theta_crit,
                    safety_factor=sf, F_arr=F_arr, thetas_deg=np.degrees(thetas))

    @staticmethod
    def load_csv(path):
        df = pd.read_csv(path)
        N_col = next((c for c in df.columns if any(x in c.lower() for x in
                       ["cycle", "n_f", "n_fail"])), df.columns[0])
        S_col = next((c for c in df.columns if any(x in c.lower() for x in
                       ["stress", "amp", "sigma", "mpa"])), df.columns[1])
        return np.asarray(df[N_col], float), np.asarray(df[S_col], float)

# ══════════════════════════════════════════════════════════════════
# TAB 1: 🔬 SURFACE & IMAGING (COMPLETELY FIXED)
# ══════════════════════════════════════════════════════════════════

class SurfaceAnalysisTab(AnalysisTab):
    def __init__(self, parent, app, ui_queue):
        super().__init__(parent, app, ui_queue, "🔬 Surface & Imaging", "surface")

        # Data storage
        self.afm_data = None
        self.profile_x = None
        self.profile_z = None
        self.hardness_grid = None
        self.hardness_x = None
        self.hardness_y = None
        self.roughness_params = {}
        self.grain_stats = {}

        # Result variables for display
        self.rv = {
            "Sa": tk.StringVar(value="—"),
            "Sq": tk.StringVar(value="—"),
            "Sz": tk.StringVar(value="—"),
            "Ssk": tk.StringVar(value="—"),
            "Sku": tk.StringVar(value="—"),
            "grain_size": tk.StringVar(value="—"),
            "grain_count": tk.StringVar(value="—"),
            "hardness_mean": tk.StringVar(value="—")
        }

        # Button references (will be set in UI)
        self.flatten_btn = None
        self.detect_btn = None
        self.fft_btn = None

        # Plot objects
        self.fig = None
        self.ax_main = None
        self.ax_hist = None
        self.canvas = None

        self._build_content_ui()

    # ============ PROPER GWY FILE LOADER ============
    def _inspect_gwy_file(self, path):
        """
        Inspect a GWY file and print its structure to help debug loading issues.
        This will show us what's actually in the file.
        """
        import gwyfile
        print("\n" + "="*60)
        print(f"INSPECTING GWY FILE: {path}")
        print("="*60)

        obj = gwyfile.load(path)

        def print_item(item, indent=0):
            prefix = "  " * indent
            if isinstance(item, gwyfile.objects.GwyContainer):
                print(f"{prefix}📁 GwyContainer:")
                for key, value in item.items():
                    print(f"{prefix}  Key: {key}")
                    print_item(value, indent + 2)
            elif isinstance(item, dict):
                print(f"{prefix}📚 Dict ({len(item)} items):")
                for key, value in item.items():
                    print(f"{prefix}  Key: {key}")
                    print_item(value, indent + 2)
            elif isinstance(item, (list, tuple)):
                print(f"{prefix}📋 {type(item).__name__} ({len(item)} items)")
                for i, val in enumerate(item[:3]):  # Show first 3
                    print(f"{prefix}  [{i}]")
                    print_item(val, indent + 2)
                if len(item) > 3:
                    print(f"{prefix}  ... ({len(item)-3} more)")
            elif isinstance(item, np.ndarray):
                print(f"{prefix}📊 numpy array: shape={item.shape}, dtype={item.dtype}, "
                    f"min={item.min():.3f}, max={item.max():.3f}, mean={item.mean():.3f}")
            elif hasattr(item, '__dict__'):
                print(f"{prefix}🔧 Object: {type(item).__name__}")
                for attr in dir(item)[:5]:  # Show first 5 attributes
                    if not attr.startswith('_'):
                        print(f"{prefix}  .{attr}")
            else:
                print(f"{prefix}🔹 {type(item).__name__}: {str(item)[:100]}")

        print_item(obj)
        print("="*60)

    def _load_gwy_properly(self, path):
        """
        Properly load a GWY file and extract the height data.
        Returns a 2D numpy array of height values.
        """
        import gwyfile

        # Load the GWY file
        obj = gwyfile.load(path)

        # Collect all numpy arrays found in the file
        data_arrays = []

        def collect_arrays(item):
            """Recursively collect numpy arrays from GWY containers."""
            if isinstance(item, gwyfile.objects.GwyContainer):
                for key, value in item.items():
                    collect_arrays(value)
            elif isinstance(item, dict):
                for value in item.values():
                    collect_arrays(value)
            elif isinstance(item, (list, tuple)):
                for element in item:
                    collect_arrays(element)
            elif isinstance(item, np.ndarray):
                data_arrays.append(item)

        # Start recursive collection
        collect_arrays(obj)

        if not data_arrays:
            raise ValueError("No numeric data arrays found in GWY file")

        # Find the largest 2D array - this is usually the height data
        height_data = None
        max_size = 0

        for arr in data_arrays:
            if len(arr.shape) == 2 and arr.size > max_size:
                height_data = arr
                max_size = arr.size

        if height_data is None:
            # Try to find a 1D array that can be reshaped to square
            for arr in data_arrays:
                if len(arr.shape) == 1:
                    size = int(np.sqrt(len(arr)))
                    if size * size == len(arr):
                        height_data = arr.reshape((size, size))
                        break

        if height_data is None:
            raise ValueError("No 2D height data found in GWY file")

        return height_data

    # ============ SAMPLE DETECTION ============

    def _sample_has_data(self, s):
        """Check for any surface‑related data using flexible column matching."""
        return (self._get_column(s, "Sa_nm", "Sa", "sa") is not None or
                self._get_column(s, "Sq_nm", "Sq", "sq") is not None or
                self._get_column(s, "Grain_Count", "GrainCount", "grains") is not None or
                self._get_column(s, "Ra_um", "Ra") is not None or
                self._get_column(s, "Rq_um", "Rq") is not None or
                self._get_column(s, "Hardness_Grid", "hardness map", "hardness") is not None)

    # ============ MANUAL IMPORT DIALOG ============

    def _manual_import(self):
        dialog = tk.Toplevel(self.frame)
        dialog.title("Load Surface Data")
        dialog.geometry("300x200")
        dialog.transient(self.frame)
        tk.Label(dialog, text="Select data type:").pack(pady=10)

        def load_afm():
            dialog.destroy()
            path = filedialog.askopenfilename(
                title="Load AFM image",
                filetypes=[("SPM files", "*.spm *.gwy *.ibw"), ("CSV files", "*.csv"), ("All files", "*.*")])
            if path:
                self._load_afm_file(path)

        def load_profile():
            dialog.destroy()
            path = filedialog.askopenfilename(
                title="Load profilometry data",
                filetypes=[("CSV", "*.csv"), ("Text", "*.txt"), ("All files", "*.*")])
            if path:
                self._load_profile_file(path)

        def load_hardness():
            dialog.destroy()
            path = filedialog.askopenfilename(
                title="Load hardness map",
                filetypes=[("CSV", "*.csv"), ("All files", "*.*")])
            if path:
                self._load_hardness_map(path)

        ttk.Button(dialog, text="AFM Image", command=load_afm).pack(pady=5)
        ttk.Button(dialog, text="Profilometry Profile", command=load_profile).pack(pady=5)
        ttk.Button(dialog, text="Hardness Map", command=load_hardness).pack(pady=5)

    # ============ AFM FILE LOADER (FIXED) ============

    def _load_afm_file(self, path):
        self.status_label.config(text="🔄 Loading AFM...")

        def worker():
            try:
                # Case 1: GWY file with proper loader
                if path.endswith('.gwy'):
                    if not HAS_GWY:
                        def no_gwy_error():
                            messagebox.showerror(
                                "Missing Dependency",
                                "Cannot load .gwy files because gwyfile is not installed.\n\n"
                                "Install it with: pip install gwyfile"
                            )
                            self.status_label.config(text="❌ gwyfile not installed")
                        self.ui_queue.schedule(no_gwy_error)
                        return

                    try:
                        self.afm_data = self._load_gwy_properly(path)
                    except Exception as gwy_error:
                        error_msg = str(gwy_error)
                        def gwy_failed():
                            messagebox.showerror(
                                "Failed to Load GWY File",
                                f"Could not load the GWY file.\n\n"
                                f"Error: {error_msg}\n\n"
                                f"This may be due to an unsupported file structure.\n"
                                f"Try exporting the image as CSV from Gwyddion."
                            )
                            self.status_label.config(text="❌ GWY load failed")
                        self.ui_queue.schedule(gwy_failed)
                        return

                # Case 2: Try to load as CSV (square grid of numbers)
                elif path.endswith('.csv') or path.endswith('.txt'):
                    try:
                        df = pd.read_csv(path)
                        # Check if it's a square grid
                        size = int(np.sqrt(len(df)))
                        if size * size == len(df):
                            self.afm_data = df.values.reshape((size, size))
                        else:
                            # Try last column as height data
                            z_col = df.columns[-1]
                            height_vals = df[z_col].values
                            approx_size = int(np.sqrt(len(height_vals)))
                            if approx_size * approx_size == len(height_vals):
                                self.afm_data = height_vals.reshape((approx_size, approx_size))
                            else:
                                raise ValueError(
                                    f"File does not contain square grid data. "
                                    f"Found {len(df)} rows, cannot reshape to square."
                                )
                    except Exception as csv_error:
                        error_msg = str(csv_error)
                        def csv_failed():
                            messagebox.showerror(
                                "Failed to Load CSV",
                                f"Could not load the CSV file as an AFM image.\n\n"
                                f"Error: {error_msg}\n\n"
                                f"Make sure the file contains a square grid of height values."
                            )
                            self.status_label.config(text="❌ CSV load failed")
                        self.ui_queue.schedule(csv_failed)
                        return

                # Case 3: Unsupported file type
                else:
                    def unsupported():
                        messagebox.showerror(
                            "Unsupported File Type",
                            f"File type not supported for AFM images.\n\n"
                            f"Supported formats:\n"
                            f"• .gwy (Gwyddion) - requires 'pip install gwyfile'\n"
                            f"• .csv or .txt (square grid of height values)\n\n"
                            f"Your file: {Path(path).name}"
                        )
                        self.status_label.config(text="❌ Unsupported format")
                    self.ui_queue.schedule(unsupported)
                    return

                # Loading succeeded
                def done():
                    self.manual_label.config(text=f"✓ AFM: {Path(path).name}")
                    self._plot_afm()
                    self._calculate_roughness()
                    self.log_action("Loaded AFM", {"path": path, "shape": self.afm_data.shape})
                    self.status_label.config(text=f"✅ AFM loaded: {self.afm_data.shape}")
                    self.uncertainty_button.config(state=tk.NORMAL)

                    # Enable AFM processing buttons
                    if self.flatten_btn:
                        self.flatten_btn.config(state=tk.NORMAL)
                    if self.detect_btn:
                        self.detect_btn.config(state=tk.NORMAL)
                    if self.fft_btn:
                        self.fft_btn.config(state=tk.NORMAL)

                self.ui_queue.schedule(done)

            except Exception as e:
                error_msg = str(e)
                error_type = type(e).__name__
                def unexpected_error():
                    messagebox.showerror(
                        "Unexpected Error",
                        f"An unexpected error occurred while loading the file.\n\n"
                        f"Error type: {error_type}\n"
                        f"Details: {error_msg}\n\n"
                        f"Please report this issue."
                    )
                    self.status_label.config(text="❌ Unexpected error")
                self.ui_queue.schedule(unexpected_error)

        threading.Thread(target=worker, daemon=True).start()

    # ============ PROFILE FILE LOADER ============

    def _load_profile_file(self, path):
        try:
            df = pd.read_csv(path)
            self.profile_x = df.iloc[:, 0].values
            self.profile_z = df.iloc[:, 1].values
            self.manual_label.config(text=f"✓ Profile: {Path(path).name}")

            # Calculate roughness parameters
            self.roughness_params['Sa'] = np.mean(np.abs(self.profile_z - np.mean(self.profile_z)))
            self.roughness_params['Sq'] = np.std(self.profile_z)
            self.roughness_params['Sz'] = np.max(self.profile_z) - np.min(self.profile_z)

            # Update display
            self.rv["Sa"].set(f"{self.roughness_params['Sa']:.3f}")
            self.rv["Sq"].set(f"{self.roughness_params['Sq']:.3f}")
            self.rv["Sz"].set(f"{self.roughness_params['Sz']:.3f}")

            self._plot_profile()
            self.log_action("Loaded profilometry", {"path": path, "points": len(self.profile_x)})
            self.uncertainty_button.config(state=tk.NORMAL)
            self.status_label.config(text=f"✅ Profile loaded: {len(self.profile_x)} points")
        except Exception as e:
            messagebox.showerror("Error", str(e))

    # ============ HARDNESS MAP LOADER ============

    def _load_hardness_map(self, path):
        try:
            df = pd.read_csv(path)
            self.hardness_x = df.iloc[:, 0].values
            self.hardness_y = df.iloc[:, 1].values
            self.hardness_grid = df.iloc[:, 2].values
            self.manual_label.config(text=f"✓ Hardness: {Path(path).name}")

            # Update display with statistics
            mean_h = np.mean(self.hardness_grid)
            self.rv["hardness_mean"].set(f"{mean_h:.2f}")

            self._plot_hardness_map()
            self.log_action("Loaded hardness map", {"path": path, "points": len(self.hardness_grid)})
            self.uncertainty_button.config(state=tk.NORMAL)
            self.status_label.config(text=f"✅ Hardness map: {len(self.hardness_grid)} points")
        except Exception as e:
            messagebox.showerror("Error", str(e))

    # ============ MAIN DATA LOADER FROM TABLE (FIXED) ============

    def _load_sample_data(self, idx):
        s = self.samples[idx]

        # Helper to safely convert any returned array to a Python float
        def _to_scalar(val):
            if val is None:
                return None
            if isinstance(val, (int, float)):
                return float(val)
            if isinstance(val, np.ndarray):
                if val.size == 1:
                    return float(val.item())
                else:
                    return float(np.mean(val))
            try:
                return float(val)
            except (TypeError, ValueError):
                return None

        loaded = False

        # ---- AFM roughness parameters (ISO 25178) ----
        sa = self._get_column(s, "Sa_nm", "Sa", "sa")
        if sa is not None:
            self.roughness_params['Sa'] = _to_scalar(sa)
            self.rv["Sa"].set(f"{self.roughness_params['Sa']:.2f}")
            loaded = True

        sq = self._get_column(s, "Sq_nm", "Sq", "sq")
        if sq is not None:
            self.roughness_params['Sq'] = _to_scalar(sq)
            self.rv["Sq"].set(f"{self.roughness_params['Sq']:.2f}")
            loaded = True

        sz = self._get_column(s, "Sz_nm", "Sz", "sz")
        if sz is not None:
            self.roughness_params['Sz'] = _to_scalar(sz)
            self.rv["Sz"].set(f"{self.roughness_params['Sz']:.2f}")
            loaded = True

        ssk = self._get_column(s, "Ssk", "Ssk", "ssk")
        if ssk is not None:
            self.roughness_params['Ssk'] = _to_scalar(ssk)
            self.rv["Ssk"].set(f"{self.roughness_params['Ssk']:.3f}")
            loaded = True

        sku = self._get_column(s, "Sku", "Sku", "sku")
        if sku is not None:
            self.roughness_params['Sku'] = _to_scalar(sku)
            self.rv["Sku"].set(f"{self.roughness_params['Sku']:.3f}")
            loaded = True

        grain_count = self._get_column(s, "Grain_Count", "GrainCount", "grains")
        if grain_count is not None:
            cnt = _to_scalar(grain_count)
            if cnt is not None:
                self.grain_stats['count'] = int(cnt)
                self.rv["grain_count"].set(str(self.grain_stats['count']))
                loaded = True

        # ---- Profilometry parameters (ISO 4287) ----
        ra = self._get_column(s, "Ra_um", "Ra")
        if ra is not None:
            self.roughness_params['Sa'] = _to_scalar(ra)
            self.rv["Sa"].set(f"{self.roughness_params['Sa']:.3f}")
            loaded = True

        rq = self._get_column(s, "Rq_um", "Rq")
        if rq is not None:
            self.roughness_params['Sq'] = _to_scalar(rq)
            self.rv["Sq"].set(f"{self.roughness_params['Sq']:.3f}")
            loaded = True

        rz = self._get_column(s, "Rz_um", "Rz")
        if rz is not None:
            self.roughness_params['Sz'] = _to_scalar(rz)
            self.rv["Sz"].set(f"{self.roughness_params['Sz']:.3f}")
            loaded = True

        rsk = self._get_column(s, "Rsk", "Rsk")
        if rsk is not None:
            self.roughness_params['Ssk'] = _to_scalar(rsk)
            self.rv["Ssk"].set(f"{self.roughness_params['Ssk']:.3f}")
            loaded = True

        rku = self._get_column(s, "Rku", "Rku")
        if rku is not None:
            self.roughness_params['Sku'] = _to_scalar(rku)
            self.rv["Sku"].set(f"{self.roughness_params['Sku']:.3f}")
            loaded = True

        # ---- Hardness (single value) ----
        hv = self._get_column(s, "Hardness_MPa", "Hardness_GPa", "HV")
        if hv is not None:
            mean_h = _to_scalar(hv)
            if mean_h is not None:
                self.rv["hardness_mean"].set(f"{mean_h:.2f}")
                loaded = True

        # ---- Final actions ----
        if loaded:
            self.status_label.config(text="✅ Surface data loaded")
            if self.roughness_params:
                self.log_action("Loaded surface data", self.roughness_params)
                if self.project:
                    self.project.add_data('surface', 'roughness', self.roughness_params)
            if self.grain_stats:
                self.log_action("Loaded grain stats", self.grain_stats)
                if self.project:
                    self.project.add_data('surface', 'grains', self.grain_stats)

            # Show appropriate summary plot
            if any(k in self.roughness_params for k in ['Sa', 'Sq', 'Sz']):
                self._plot_afm_summary()
            else:
                self._plot_profile_summary()
        else:
            self.status_label.config(text="No surface data in this sample")

    # ============ PLOTTING METHODS ============

    def _plot_placeholder(self):
        if not HAS_MPL:
            return
        self.ax_main.clear()
        self.ax_hist.clear()
        self.ax_main.text(0.5, 0.5, "Load AFM image or profile",
                         ha="center", va="center", transform=self.ax_main.transAxes)
        self.ax_hist.text(0.5, 0.5, "Grain size distribution",
                         ha="center", va="center", transform=self.ax_hist.transAxes)
        self.canvas.draw()

    def _plot_afm_summary(self):
        """Show the loaded roughness values as a simple bar chart."""
        if not HAS_MPL:
            return
        self.ax_main.clear()
        self.ax_hist.clear()

        # Create a bar chart of the roughness parameters
        params = ['Sa', 'Sq', 'Sz']
        values = []
        for p in params:
            try:
                val = float(self.rv[p].get().replace('—', '0'))
                values.append(val)
            except:
                values.append(0)

        if any(v > 0 for v in values):
            bars = self.ax_main.bar(params, values, color=C_SURFACE)
            self.ax_main.set_ylabel('Value (nm)')
            self.ax_main.set_title('Roughness Parameters')
            for bar, val in zip(bars, values):
                height = bar.get_height()
                self.ax_main.text(bar.get_x() + bar.get_width()/2., height,
                                f'{val:.2f}', ha='center', va='bottom')
        else:
            self.ax_main.text(0.5, 0.5, "No roughness data",
                            ha="center", va="center", transform=self.ax_main.transAxes)

        # Show grain info in histogram plot
        grain_text = f"Grain Count: {self.rv['grain_count'].get()}\n"
        grain_text += f"Mean Size: {self.rv['grain_size'].get()} nm"
        self.ax_hist.text(0.5, 0.5, grain_text, ha="center", va="center",
                        transform=self.ax_hist.transAxes, fontsize=12,
                        bbox=dict(boxstyle="round", facecolor="wheat", alpha=0.5))
        self.ax_hist.set_title("Grain Analysis")
        self.ax_hist.axis('off')

        self.canvas.draw()

    def _plot_profile_summary(self):
        """Show profilometry values."""
        if not HAS_MPL:
            return
        self.ax_main.clear()
        self.ax_hist.clear()

        params = ['Ra', 'Rq', 'Rz']
        values = []
        for p in ['Sa', 'Sq', 'Sz']:
            try:
                val = float(self.rv[p].get().replace('—', '0'))
                values.append(val)
            except:
                values.append(0)

        if any(v > 0 for v in values):
            bars = self.ax_main.bar(params, values, color=C_SURFACE)
            self.ax_main.set_ylabel('Value (μm)')
            self.ax_main.set_title('Profilometry Parameters')
            for bar, val in zip(bars, values):
                height = bar.get_height()
                self.ax_main.text(bar.get_x() + bar.get_width()/2., height,
                                f'{val:.3f}', ha='center', va='bottom')
        else:
            self.ax_main.text(0.5, 0.5, "No profile data",
                            ha="center", va="center", transform=self.ax_main.transAxes)

        text = f"Ssk: {self.rv['Ssk'].get()}\nSku: {self.rv['Sku'].get()}"
        self.ax_hist.text(0.5, 0.5, text, ha="center", va="center",
                        transform=self.ax_hist.transAxes, fontsize=12,
                        bbox=dict(boxstyle="round", facecolor="wheat", alpha=0.5))
        self.ax_hist.set_title("Shape Parameters")
        self.ax_hist.axis('off')

        self.canvas.draw()

    def _plot_afm(self):
        """Plot full AFM image with histogram"""
        if self.afm_data is None or not HAS_MPL:
            return
        self.ax_main.clear()
        self.ax_hist.clear()

        im = self.ax_main.imshow(self.afm_data, cmap='afmhot', origin='lower')
        self.ax_main.set_title("AFM Topography")
        self.fig.colorbar(im, ax=self.ax_main, label='Height (nm)')

        self.ax_hist.hist(self.afm_data.flatten(), bins=50, color=C_SURFACE, alpha=0.7)
        self.ax_hist.set_xlabel("Height (nm)")
        self.ax_hist.set_ylabel("Frequency")
        self.ax_hist.set_title("Height Distribution")

        self.canvas.draw()

    def _plot_profile(self):
        """Plot profilometry profile with statistics"""
        if self.profile_x is None or self.profile_z is None or not HAS_MPL:
            return

        self.ax_main.clear()
        self.ax_hist.clear()

        # Main profile plot
        self.ax_main.plot(self.profile_x, self.profile_z, 'b-', lw=2, color=C_SURFACE)
        self.ax_main.set_xlabel("Position (μm)")
        self.ax_main.set_ylabel("Height (nm)")
        self.ax_main.set_title("Profilometry Profile")
        self.ax_main.grid(True, alpha=0.3)

        # Add statistics to plot
        stats_text = (f"Ra = {self.roughness_params.get('Sa', 0):.3f} μm\n"
                      f"Rq = {self.roughness_params.get('Sq', 0):.3f} μm\n"
                      f"Rz = {self.roughness_params.get('Sz', 0):.3f} μm")
        self.ax_main.text(0.02, 0.98, stats_text, transform=self.ax_main.transAxes,
                         fontsize=9, verticalalignment='top',
                         bbox=dict(boxstyle="round", facecolor="white", alpha=0.8))

        # Height histogram
        self.ax_hist.hist(self.profile_z, bins=30, color=C_SURFACE, alpha=0.7, edgecolor='white')
        self.ax_hist.set_xlabel("Height (nm)")
        self.ax_hist.set_ylabel("Frequency")
        self.ax_hist.set_title("Height Distribution")
        self.ax_hist.grid(True, alpha=0.3)

        self.canvas.draw()

    def _plot_hardness_map(self):
        """Plot hardness map with statistics"""
        if self.hardness_grid is None or not HAS_MPL:
            return

        self.ax_main.clear()
        self.ax_hist.clear()

        if len(self.hardness_grid) > 100:
            # Interpolate for smoother display
            xi = np.linspace(min(self.hardness_x), max(self.hardness_x), 100)
            yi = np.linspace(min(self.hardness_y), max(self.hardness_y), 100)
            zi = griddata((self.hardness_x, self.hardness_y),
                         self.hardness_grid, (xi[None, :], yi[:, None]), method='cubic')

            im = self.ax_main.imshow(zi, extent=[xi[0], xi[-1], yi[0], yi[-1]],
                                    origin='lower', cmap='viridis', aspect='auto')
            self.ax_main.set_xlabel("X (μm)")
            self.ax_main.set_ylabel("Y (μm)")
            self.fig.colorbar(im, ax=self.ax_main, label='Hardness (GPa)')
        else:
            sc = self.ax_main.scatter(self.hardness_x, self.hardness_y,
                                     c=self.hardness_grid, cmap='viridis',
                                     s=100, edgecolors='black', linewidth=0.5)
            self.ax_main.set_xlabel("X (μm)")
            self.ax_main.set_ylabel("Y (μm)")
            self.fig.colorbar(sc, ax=self.ax_main, label='Hardness (GPa)')

        self.ax_main.set_title("Microhardness Map")

        # Statistics in histogram plot
        mean_h = np.mean(self.hardness_grid)
        std_h = np.std(self.hardness_grid)
        min_h = np.min(self.hardness_grid)
        max_h = np.max(self.hardness_grid)

        self.ax_hist.hist(self.hardness_grid, bins=20, color=C_SURFACE, alpha=0.7, edgecolor='white')
        self.ax_hist.axvline(mean_h, color='red', linestyle='--', linewidth=2, label=f'Mean: {mean_h:.2f}')
        self.ax_hist.axvline(mean_h - std_h, color='orange', linestyle=':', linewidth=1.5, label=f'±1σ: {std_h:.2f}')
        self.ax_hist.axvline(mean_h + std_h, color='orange', linestyle=':', linewidth=1.5)

        self.ax_hist.set_xlabel("Hardness (GPa)")
        self.ax_hist.set_ylabel("Frequency")
        self.ax_hist.set_title(f"Hardness Distribution\nRange: {min_h:.2f} - {max_h:.2f} GPa")
        self.ax_hist.legend(fontsize=8)
        self.ax_hist.grid(True, alpha=0.3)

        self.canvas.draw()

    # ============ ANALYSIS METHODS ============

    def _calculate_roughness(self):
        """Calculate ISO 25178 roughness parameters from AFM data"""
        if self.afm_data is None:
            return
        data = self.afm_data.flatten()
        Sa = np.mean(np.abs(data - np.mean(data)))
        Sq = np.std(data)
        Sz = np.max(data) - np.min(data)
        Ssk = np.mean(((data - np.mean(data)) / Sq)**3)
        Sku = np.mean(((data - np.mean(data)) / Sq)**4)

        self.roughness_params = {'Sa': Sa, 'Sq': Sq, 'Sz': Sz, 'Ssk': Ssk, 'Sku': Sku}
        self.rv["Sa"].set(f"{Sa:.2f}")
        self.rv["Sq"].set(f"{Sq:.2f}")
        self.rv["Sz"].set(f"{Sz:.2f}")
        self.rv["Ssk"].set(f"{Ssk:.3f}")
        self.rv["Sku"].set(f"{Sku:.3f}")

        if self.project:
            self.project.add_data('surface', 'roughness', self.roughness_params)
        self.log_action("Roughness calculated", self.roughness_params)

    def _flatten_afm(self):
        """Flatten AFM image using polynomial background subtraction"""
        if self.afm_data is None:
            return
        x = np.arange(self.afm_data.shape[1])
        y = np.arange(self.afm_data.shape[0])
        X, Y = np.meshgrid(x, y)
        A = np.c_[X.ravel(), Y.ravel(), X.ravel()**2, Y.ravel()**2,
                  X.ravel() * Y.ravel(), np.ones(X.size)]
        coeffs, _, _, _ = np.linalg.lstsq(A, self.afm_data.ravel(), rcond=None)
        background = (coeffs[0] * X + coeffs[1] * Y + coeffs[2] * X**2 +
                     coeffs[3] * Y**2 + coeffs[4] * X * Y + coeffs[5])
        self.afm_data = self.afm_data - background
        self._plot_afm()
        self._calculate_roughness()
        self.log_action("AFM flattened", {"order": 2})

    def _detect_grains(self):
        """Detect grains using watershed algorithm"""
        if self.afm_data is None or not HAS_SCIPY:
            return
        from scipy import ndimage
        smoothed = gaussian_filter(self.afm_data, sigma=1)
        neighborhood = np.ones((3, 3))
        local_max = (smoothed == ndimage.maximum_filter(smoothed, footprint=neighborhood))
        labeled, num_grains = ndimage.label(local_max)
        sizes = ndimage.sum_labels(smoothed > np.mean(smoothed),
                                   labeled, range(1, num_grains + 1))
        if len(sizes) > 0:
            mean_size = np.mean(sizes)
            self.grain_stats = {'count': num_grains, 'mean_size': mean_size}
            self.rv["grain_count"].set(str(num_grains))
            self.rv["grain_size"].set(f"{mean_size:.1f}")
            if self.project:
                self.project.add_data('surface', 'grains', self.grain_stats)
            self.log_action("Grain detection", {"count": num_grains, "mean_size": mean_size})
            self._plot_afm()
            self.ax_main.contour(labeled, levels=np.unique(labeled), colors='red', linewidths=0.5)
            self.canvas.draw()

    def _show_fft(self):
        """Show 2D FFT power spectrum"""
        if self.afm_data is None or not HAS_SCIPY:
            return
        fft = np.fft.fft2(self.afm_data)
        fft_shift = np.fft.fftshift(fft)
        power = np.abs(fft_shift)**2
        self.ax_hist.clear()
        self.ax_hist.imshow(np.log10(power + 1), cmap='gray')
        self.ax_hist.set_title("2D FFT Power Spectrum")
        self.canvas.draw()
        self.log_action("FFT computed", {})

    def _hardness_stats(self):
        """Calculate statistics for hardness map"""
        if self.hardness_grid is None:
            return
        mean_h = np.mean(self.hardness_grid)
        std_h = np.std(self.hardness_grid)
        self.rv["hardness_mean"].set(f"{mean_h:.2f} ± {std_h:.2f}")
        if self.project:
            self.project.add_data('surface', 'hardness_map',
                                  {'mean': mean_h, 'std': std_h, 'data': self.hardness_grid.tolist()})
        self.log_action("Hardness statistics", {"mean": mean_h, "std": std_h})

    # ============ UNCERTAINTY PLUGIN INTEGRATION (FIXED) ============

    def _on_uncertainty(self):
        """Send surface roughness data to uncertainty propagation plugin"""
        if not self.roughness_params and self.afm_data is None:
            messagebox.showwarning("No Data", "Load surface data first.")
            return

        # Get the uncertainty plugin
        uncertainty_plugin = self._get_uncertainty_plugin()
        if not uncertainty_plugin:
            messagebox.showerror(
                "Plugin Not Found",
                "Uncertainty Propagation plugin not loaded.\n\n"
                "Please load it from the plugins menu first."
            )
            return

        # Prepare data with uncertainties
        data_for_plugin = []

        # If we have a full AFM image, use multiple ROIs for uncertainty
        if self.afm_data is not None:
            h, w = self.afm_data.shape

            # Sample 5 random regions
            regions = []
            for _ in range(5):
                x = np.random.randint(0, max(1, w-50))
                y = np.random.randint(0, max(1, h-50))
                region = self.afm_data[y:min(y+50, h), x:min(x+50, w)]
                regions.append({
                    'Sa': np.mean(np.abs(region - np.mean(region))),
                    'Sq': np.std(region),
                    'Sz': np.max(region) - np.min(region)
                })

            sample_data = {
                'Sample_ID': self.project.sample_name if self.project else "Unknown",
                'Instrument': 'AFM',
                'Technique': 'Surface Roughness',

                'Sa_nm_mean': np.mean([r['Sa'] for r in regions]),
                'Sa_nm_std': np.std([r['Sa'] for r in regions]),

                'Sq_nm_mean': np.mean([r['Sq'] for r in regions]),
                'Sq_nm_std': np.std([r['Sq'] for r in regions]),

                'Sz_nm_mean': np.mean([r['Sz'] for r in regions]),
                'Sz_nm_std': np.std([r['Sz'] for r in regions]),

                'Grain_Count': self.grain_stats.get('count', 0),

                '_meta': {
                    'type': 'surface_roughness',
                    'n_regions': 5,
                    'image_size': f"{h}x{w}"
                }
            }
        else:
            # Use loaded roughness parameters with estimated uncertainties
            sample_data = {
                'Sample_ID': self.project.sample_name if self.project else "Unknown",
                'Instrument': 'AFM',
                'Technique': 'Surface Roughness',

                'Sa_nm_mean': self.roughness_params.get('Sa', 0),
                'Sa_nm_std': self.roughness_params.get('Sa', 0) * 0.08,

                'Sq_nm_mean': self.roughness_params.get('Sq', 0),
                'Sq_nm_std': self.roughness_params.get('Sq', 0) * 0.08,

                'Sz_nm_mean': self.roughness_params.get('Sz', 0),
                'Sz_nm_std': self.roughness_params.get('Sz', 0) * 0.10,

                'Ssk': self.roughness_params.get('Ssk', 0),
                'Sku': self.roughness_params.get('Sku', 0),

                'Grain_Count': self.grain_stats.get('count', 0),
                'Grain_Size_nm': self.grain_stats.get('mean_size', 0),

                '_meta': {
                    'type': 'surface_roughness',
                    'source': 'summary_statistics'
                }
            }

        data_for_plugin.append(sample_data)

        # Create context for the uncertainty plugin
        context = {
            'type': 'surface_roughness',
            'title': 'AFM Roughness Uncertainty Analysis',
            'description': 'Propagating uncertainty from surface topography measurements',
            'columns': {
                'x': 'Sa_nm',
                'y': 'Sq_nm',
                'value': 'Sz_nm',
                'group': 'Sample_ID'
            },
            'default_confidence': 95,
            'suggested_iterations': 5000
        }

        # Send to plugin
        try:
            uncertainty_plugin.receive_data(data_for_plugin, context)
            self.log_action("Uncertainty analysis", {"sent_to": "uncertainty_plugin"})
            messagebox.showinfo("Success", "Data sent to Uncertainty Propagation plugin")
        except Exception as e:
            messagebox.showerror("Error", f"Failed to send data to uncertainty plugin:\n{str(e)}")

    # ============ UI CONSTRUCTION ============

    def _build_content_ui(self):
        pane = ttk.PanedWindow(self.content_frame, orient=tk.HORIZONTAL)
        pane.pack(fill=tk.BOTH, expand=True)
        left = tk.Frame(pane, bg="white", width=290)
        right = tk.Frame(pane, bg="white")
        pane.add(left, weight=1)
        pane.add(right, weight=3)

        tk.Label(left, text="🔬 SURFACE ANALYSIS",
                 font=("Arial", 9, "bold"), bg=C_LIGHT, fg=C_SURFACE).pack(fill=tk.X, pady=2)

        # AFM Processing buttons with references
        afm_frame = tk.LabelFrame(left, text="AFM Processing", bg="white")
        afm_frame.pack(fill=tk.X, padx=4, pady=3)

        btn_frame = tk.Frame(afm_frame, bg="white")
        btn_frame.pack(fill=tk.X, pady=2)

        self.flatten_btn = ttk.Button(btn_frame, text="🔄 Flatten", command=self._flatten_afm)
        self.flatten_btn.pack(side=tk.LEFT, padx=2, expand=True, fill=tk.X)
        self.flatten_btn.config(state=tk.DISABLED)

        self.detect_btn = ttk.Button(btn_frame, text="🔍 Grains", command=self._detect_grains)
        self.detect_btn.pack(side=tk.LEFT, padx=2, expand=True, fill=tk.X)
        self.detect_btn.config(state=tk.DISABLED)

        self.fft_btn = ttk.Button(btn_frame, text="📊 FFT", command=self._show_fft)
        self.fft_btn.pack(side=tk.LEFT, padx=2, expand=True, fill=tk.X)
        self.fft_btn.config(state=tk.DISABLED)

        # Roughness display
        rough_frame = tk.LabelFrame(left, text="Roughness (ISO 25178)", bg="white")
        rough_frame.pack(fill=tk.X, padx=4, pady=3)
        for lbl, key in [("Sa (nm):", "Sa"), ("Sq (nm):", "Sq"), ("Sz (nm):", "Sz"),
                        ("Ssk:", "Ssk"), ("Sku:", "Sku")]:
            row = tk.Frame(rough_frame, bg="white")
            row.pack(fill=tk.X)
            tk.Label(row, text=lbl, width=12, anchor=tk.W, font=("Arial", 7), bg="white").pack(side=tk.LEFT)
            tk.Label(row, textvariable=self.rv[key], font=("Arial", 7, "bold"), bg="white").pack(side=tk.LEFT)

        # Grain analysis
        grain_frame = tk.LabelFrame(left, text="Grain Analysis", bg="white")
        grain_frame.pack(fill=tk.X, padx=4, pady=3)
        for lbl, key in [("Mean size (nm):", "grain_size"), ("Grain count:", "grain_count")]:
            row = tk.Frame(grain_frame, bg="white")
            row.pack(fill=tk.X)
            tk.Label(row, text=lbl, width=14, anchor=tk.W, font=("Arial", 7), bg="white").pack(side=tk.LEFT)
            tk.Label(row, textvariable=self.rv[key], font=("Arial", 7, "bold"), bg="white").pack(side=tk.LEFT)

        # Hardness map
        hard_frame = tk.LabelFrame(left, text="Hardness Map", bg="white")
        hard_frame.pack(fill=tk.X, padx=4, pady=3)
        ttk.Button(hard_frame, text="📊 Calculate Statistics", command=self._hardness_stats).pack(fill=tk.X, pady=2)
        row = tk.Frame(hard_frame, bg="white")
        row.pack(fill=tk.X)
        tk.Label(row, text="Mean (GPa):", width=12, anchor=tk.W, font=("Arial", 7), bg="white").pack(side=tk.LEFT)
        tk.Label(row, textvariable=self.rv["hardness_mean"], font=("Arial", 7, "bold"), bg="white").pack(side=tk.LEFT)

        # Plot area
        if HAS_MPL:
            self.fig = Figure(figsize=(9, 5), facecolor="white")
            self.ax_main = self.fig.add_subplot(121)
            self.ax_hist = self.fig.add_subplot(122)
            self.canvas = FigureCanvasTkAgg(self.fig, right)
            self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)
            NavigationToolbar2Tk(self.canvas, right).update()
            self._plot_placeholder()


# ══════════════════════════════════════════════════════════════════
# TAB 2: ⚡ STATIC MECHANICAL (Complete)
# ══════════════════════════════════════════════════════════════════

class StaticMechanicalTab(AnalysisTab):
    """Tensile, Compression, Nanoindentation, Bulk Hardness."""

    def __init__(self, parent, app, ui_queue):
        super().__init__(parent, app, ui_queue, "⚡ Static Mechanical", "static")

        # Tensile data
        self.strain = None
        self.stress = None
        self.fit_result = None

        # Nanoindentation data
        self.h_load = None
        self.P_load = None
        self.h_unload = None
        self.P_unload = None
        self.nano_result = None

        # Bulk hardness
        self.hardness_values = None

        self.test_mode = tk.StringVar(value="Tensile")  # Tensile, Nanoindent, Hardness

        # Tensile vars
        self.v_emin = tk.StringVar(value="0.0005")
        self.v_emax = tk.StringVar(value="0.0025")
        self.v_offset = tk.StringVar(value="0.002")
        self.v_model = tk.StringVar(value="Hollomon")
        self.v_taylor = tk.StringVar(value="3.06")

        # Nanoindentation vars
        self.v_type = tk.StringVar(value="Berkovich")
        self.v_radius = tk.StringVar(value="1000")
        self.v_nu = tk.StringVar(value="0.3")
        self.v_eps = tk.StringVar(value="0.75")

        self.rv: Dict[str, tk.StringVar] = {
            k: tk.StringVar(value="—") for k in
            ["E", "sy", "uts", "ef", "r2", "p1", "p2", "p3", "lbl1", "lbl2", "lbl3",
             "H", "Er", "E_s", "hc", "Ac", "S", "Pmax"]}

        self.fig = None
        self.ax = None
        self.canvas = None

        self._build_content_ui()

    def _load_sample_data(self, idx):
        s = self.samples[idx]

        # Tensile data
        strain = self._get_column(s, "Strain", "strain", "ε", "eps")
        stress = self._get_column(s, "Stress", "stress", "σ", "sig", "MPa")
        if strain is not None and stress is not None:
            self.strain = strain
            self.stress = stress
            self.test_mode.set("Tensile")
            self._plot_data()
            self.status_label.config(text="✅ Tensile data loaded")
            self.log_action("Loaded tensile", {"points": len(strain)})
            if self.project:
                self.project.add_data('static', 'tensile_raw',
                                    {'strain': strain.tolist(), 'stress': stress.tolist()})
            self.uncertainty_button.config(state=tk.NORMAL)
            return

        # Nanoindentation data
        h = self._get_column(s, "Displacement_nm", "disp", "depth", "h")
        P = self._get_column(s, "Load_mN", "load", "force", "P")
        if h is not None and P is not None:
            mi = np.argmax(P)
            self.h_load = h[:mi+1]
            self.P_load = P[:mi+1]
            self.h_unload = h[mi:]
            self.P_unload = P[mi:]
            self.test_mode.set("Nanoindent")
            self._plot_data()
            self.status_label.config(text="✅ Nanoindentation loaded")
            self.log_action("Loaded nanoindentation", {"points": len(h)})
            if self.project:
                self.project.add_data('static', 'nano_raw', {'h': h.tolist(), 'P': P.tolist()})
            self.uncertainty_button.config(state=tk.NORMAL)
            return

        # Bulk hardness
        hv = self._get_column(s, "Mean_HV", "HV", "Hardness_HV")
        if hv is not None:
            mean_h = float(hv.mean()) if hv.size > 1 else float(hv)
            std_h = float(hv.std()) if hv.size > 1 else 0.0
            self.rv["H"].set(f"{mean_h:.1f} ± {std_h:.1f}")
            self.hardness_values = hv
            self.test_mode.set("Hardness")
            self._plot_data()
            self.status_label.config(text="✅ Hardness loaded")
            self.log_action("Loaded hardness", {"mean": mean_h, "std": std_h})
            if self.project:
                self.project.add_data('static', 'hardness', {'mean': mean_h, 'std': std_h})
            self.uncertainty_button.config(state=tk.NORMAL)
            return

        self.status_label.config(text="No static mechanical data")

    def _sample_has_data(self, s):
        """Check if this row has static mechanical data"""
        if 'Strain' in s and s['Strain'] not in [None, '', 'None']:
            return True
        if 'Displacement_nm' in s and s['Displacement_nm'] not in [None, '', 'None']:
            return True
        if 'Mean_HV' in s and s['Mean_HV'] not in [None, '', 'None']:
            return True
        return False

    def _manual_import(self):
        dialog = tk.Toplevel(self.frame)
        dialog.title("Load Static Test Data")
        dialog.geometry("300x200")
        dialog.transient(self.frame)

        tk.Label(dialog, text="Select test type:").pack(pady=10)

        def load_tensile():
            dialog.destroy()
            path = filedialog.askopenfilename(
                title="Load Tensile CSV",
                filetypes=[("CSV", "*.csv"), ("All files", "*.*")])
            if path:
                self._load_tensile_file(path)

        def load_nano():
            dialog.destroy()
            path = filedialog.askopenfilename(
                title="Load Nanoindentation CSV",
                filetypes=[("CSV", "*.csv"), ("All files", "*.*")])
            if path:
                self._load_nano_file(path)

        def load_hardness():
            dialog.destroy()
            path = filedialog.askopenfilename(
                title="Load Hardness Values CSV",
                filetypes=[("CSV", "*.csv"), ("All files", "*.*")])
            if path:
                self._load_hardness_file(path)

        ttk.Button(dialog, text="Tensile/Compression", command=load_tensile).pack(pady=5)
        ttk.Button(dialog, text="Nanoindentation", command=load_nano).pack(pady=5)
        ttk.Button(dialog, text="Bulk Hardness (HV, HK)", command=load_hardness).pack(pady=5)

    def _load_tensile_file(self, path):
        self.status_label.config(text="🔄 Loading tensile...")

        def worker():
            try:
                st, ss = TensileAnalyzer.load_csv(path)
                def done():
                    self.strain = st
                    self.stress = ss
                    self.test_mode.set("Tensile")
                    self.manual_label.config(text=f"✓ {Path(path).name}")
                    self._plot_data()
                    self.uncertainty_button.config(state=tk.NORMAL)
                    self.status_label.config(text=f"Loaded {len(st)} points")
                    self.log_action("Loaded tensile data", {"path": path, "points": len(st)})
                self.ui_queue.schedule(done)
            except Exception as e:
                self.ui_queue.schedule(lambda e=e: messagebox.showerror("Error", str(e)))
        threading.Thread(target=worker, daemon=True).start()

    def _load_nano_file(self, path):
        self.status_label.config(text="🔄 Loading nanoindentation...")

        def worker():
            try:
                hl, Pl, hu, Pu = NanoindentationAnalyzer.load_csv(path)
                def done():
                    self.h_load = hl
                    self.P_load = Pl
                    self.h_unload = hu
                    self.P_unload = Pu
                    self.test_mode.set("Nanoindent")
                    self.manual_label.config(text=f"✓ {Path(path).name}")
                    self._plot_data()
                    self.uncertainty_button.config(state=tk.NORMAL)
                    self.status_label.config(text=f"Loaded {len(hl)} load points")
                    self.log_action("Loaded nanoindentation", {"path": path})
                self.ui_queue.schedule(done)
            except Exception as e:
                self.ui_queue.schedule(lambda e=e: messagebox.showerror("Error", str(e)))
        threading.Thread(target=worker, daemon=True).start()

    def _load_hardness_file(self, path):
        try:
            df = pd.read_csv(path)
            self.hardness_values = df.iloc[:, 0].values
            self.test_mode.set("Hardness")
            self.manual_label.config(text=f"✓ {Path(path).name}")
            self._plot_hardness()
            self.log_action("Loaded hardness values", {"count": len(self.hardness_values)})
            self.uncertainty_button.config(state=tk.NORMAL)
        except Exception as e:
            messagebox.showerror("Error", str(e))

    def _build_content_ui(self):
        pane = ttk.PanedWindow(self.content_frame, orient=tk.HORIZONTAL)
        pane.pack(fill=tk.BOTH, expand=True)
        left = tk.Frame(pane, bg="white", width=320)
        right = tk.Frame(pane, bg="white")
        pane.add(left, weight=1)
        pane.add(right, weight=3)

        tk.Label(left, text="⚡ STATIC MECHANICAL",
                 font=("Arial", 9, "bold"), bg=C_LIGHT, fg=C_STATIC).pack(fill=tk.X, pady=2)

        # Mode selector
        mode_frame = tk.Frame(left, bg="white")
        mode_frame.pack(fill=tk.X, padx=4, pady=3)
        for mode in ["Tensile", "Nanoindent", "Hardness"]:
            tk.Radiobutton(mode_frame, text=mode, variable=self.test_mode, value=mode,
                          command=self._switch_test_mode,
                          bg="white", font=("Arial", 7)).pack(side=tk.LEFT, padx=2)

        # Tensile controls
        self.tensile_frame = tk.LabelFrame(left, text="Tensile Analysis", bg="white")
        self.tensile_frame.pack(fill=tk.X, padx=4, pady=3)

        ef = tk.Frame(self.tensile_frame, bg="white")
        ef.pack(fill=tk.X)
        tk.Label(ef, text="Elastic range:", font=("Arial", 7, "bold"), bg="white").pack(anchor=tk.W)
        r1 = tk.Frame(self.tensile_frame, bg="white")
        r1.pack(fill=tk.X)
        tk.Label(r1, text="ε min:", width=8, anchor=tk.W, font=("Arial", 7), bg="white").pack(side=tk.LEFT)
        ttk.Entry(r1, textvariable=self.v_emin, width=10).pack(side=tk.LEFT)
        r2 = tk.Frame(self.tensile_frame, bg="white")
        r2.pack(fill=tk.X)
        tk.Label(r2, text="ε max:", width=8, anchor=tk.W, font=("Arial", 7), bg="white").pack(side=tk.LEFT)
        ttk.Entry(r2, textvariable=self.v_emax, width=10).pack(side=tk.LEFT)

        tk.Label(self.tensile_frame, text="Hardening model:", font=("Arial", 7, "bold"), bg="white").pack(anchor=tk.W)
        ttk.Combobox(self.tensile_frame, textvariable=self.v_model,
                     values=["Hollomon", "Voce", "Swift"],
                     state="readonly").pack(fill=tk.X, padx=4, pady=2)

        ttk.Button(self.tensile_frame, text="📊 Analyze Tensile",
                  command=lambda: self._analyze_mode("Tensile")).pack(fill=tk.X, pady=2)

        # Nanoindentation controls
        self.nano_frame = tk.LabelFrame(left, text="Nanoindentation", bg="white")
        self.nano_frame.pack(fill=tk.X, padx=4, pady=3)

        nf = tk.Frame(self.nano_frame, bg="white")
        nf.pack(fill=tk.X)
        tk.Label(nf, text="Indenter type:", font=("Arial", 7), bg="white").pack(anchor=tk.W)
        ttk.Combobox(nf, textvariable=self.v_type,
                     values=list(NanoindentationAnalyzer.AREA_FUNCTIONS.keys()),
                     state="readonly").pack(fill=tk.X)

        for lbl, var in [("Tip radius (nm):", self.v_radius),
                         ("ν sample:", self.v_nu),
                         ("ε:", self.v_eps)]:
            row = tk.Frame(self.nano_frame, bg="white")
            row.pack(fill=tk.X)
            tk.Label(row, text=lbl, width=12, anchor=tk.W, font=("Arial", 7), bg="white").pack(side=tk.LEFT)
            ttk.Entry(row, textvariable=var, width=10).pack(side=tk.LEFT)

        ttk.Button(self.nano_frame, text="📊 Oliver-Pharr",
                  command=lambda: self._analyze_mode("Nanoindent")).pack(fill=tk.X, pady=2)
        ttk.Button(self.nano_frame, text="🔍 Detect Pop-ins",
                  command=self._detect_popins).pack(fill=tk.X, pady=2)

        # Hardness controls
        self.hard_frame = tk.LabelFrame(left, text="Bulk Hardness", bg="white")
        self.hard_frame.pack(fill=tk.X, padx=4, pady=3)

        ttk.Button(self.hard_frame, text="📊 Calculate Statistics",
                  command=lambda: self._analyze_mode("Hardness")).pack(fill=tk.X, pady=2)

        # Results frame
        res_frame = tk.LabelFrame(left, text="Results", bg="white")
        res_frame.pack(fill=tk.X, padx=4, pady=3)

        # Tensile results
        self.tensile_res = tk.Frame(res_frame, bg="white")
        for lbl, key in [("E (GPa):", "E"), ("σy (MPa):", "sy"),
                         ("UTS (MPa):", "uts"), ("ε_f (%):", "ef"), ("R²:", "r2")]:
            row = tk.Frame(self.tensile_res, bg="white")
            row.pack(fill=tk.X)
            tk.Label(row, text=lbl, width=14, anchor=tk.W,
                    font=("Arial", 7), bg="white").pack(side=tk.LEFT)
            tk.Label(row, textvariable=self.rv[key],
                    font=("Arial", 7, "bold"), bg="white").pack(side=tk.LEFT)

        # Nanoindentation results
        self.nano_res = tk.Frame(res_frame, bg="white")
        for lbl, key in [("H (GPa):", "H"), ("Er (GPa):", "Er"),
                         ("Es (GPa):", "E_s"), ("hc (nm):", "hc"),
                         ("S (mN/nm):", "S"), ("Pmax (mN):", "Pmax")]:
            row = tk.Frame(self.nano_res, bg="white")
            row.pack(fill=tk.X)
            tk.Label(row, text=lbl, width=14, anchor=tk.W,
                    font=("Arial", 7), bg="white").pack(side=tk.LEFT)
            tk.Label(row, textvariable=self.rv[key],
                    font=("Arial", 7, "bold"), bg="white").pack(side=tk.LEFT)

        self.tensile_res.pack()
        self.nano_res.pack()

        if HAS_MPL:
            self.fig = Figure(figsize=(8, 5), facecolor="white")
            self.ax = self.fig.add_subplot(111)
            self.canvas = FigureCanvasTkAgg(self.fig, right)
            self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)
            NavigationToolbar2Tk(self.canvas, right).update()
            self._plot_placeholder()

    def _plot_placeholder(self):
        if not HAS_MPL:
            return
        self.ax.clear()
        self.ax.text(0.5, 0.5, "Load static test data", ha="center", va="center",
                    transform=self.ax.transAxes, color="#aaa")
        self.ax.set_xlabel("Strain / Displacement")
        self.ax.set_ylabel("Stress / Load")
        self.canvas.draw()

    def _switch_test_mode(self):
        self._plot_data()

    def _plot_data(self):
        if not HAS_MPL:
            return
        self.ax.clear()
        mode = self.test_mode.get()

        if mode == "Tensile" and self.strain is not None:
            self.ax.plot(self.strain * 100, self.stress, "o-", color=C_STATIC, ms=3, lw=1.2)
            self.ax.set_xlabel("Strain (%)")
            self.ax.set_ylabel("Stress (MPa)")
            self.ax.grid(True, alpha=0.3)
        elif mode == "Nanoindent" and self.h_load is not None:
            self.ax.plot(self.h_load, self.P_load, "-", color=C_ACCENT3, lw=2, label="Loading")
            self.ax.plot(self.h_unload, self.P_unload, "-", color=C_WARN, lw=2, label="Unloading")
            self.ax.set_xlabel("Displacement (nm)")
            self.ax.set_ylabel("Load (mN)")
            self.ax.legend(fontsize=7)
            self.ax.grid(True, alpha=0.3)
        elif mode == "Hardness" and self.hardness_values is not None:
            self.ax.hist(self.hardness_values, bins=15, color=C_STATIC, alpha=0.7, edgecolor='white')
            self.ax.set_xlabel("Hardness")
            self.ax.set_ylabel("Frequency")
            self.ax.set_title("Hardness Distribution")
        self.canvas.draw()

    def _plot_hardness(self):
        if not HAS_MPL or self.hardness_values is None:
            return
        self.ax.clear()
        self.ax.hist(self.hardness_values, bins=15, color=C_STATIC, alpha=0.7, edgecolor='white')
        self.ax.set_xlabel("Hardness")
        self.ax.set_ylabel("Frequency")
        self.ax.set_title("Hardness Distribution")
        self.canvas.draw()

    def _analyze_mode(self, mode):
        if mode == "Tensile":
            self._analyze_tensile()
        elif mode == "Nanoindent":
            self._analyze_nano()
        else:
            self._analyze_hardness()

    def _analyze_tensile(self):
        if self.strain is None:
            messagebox.showwarning("No Data", "Load tensile data first.")
            return

        self.status_label.config(text="🔄 Analyzing tensile...")

        def worker():
            try:
                e_min = float(self.v_emin.get())
                e_max = float(self.v_emax.get())
                E, E_int, _ = TensileAnalyzer.youngs_modulus_fit(self.strain, self.stress, (e_min, e_max))
                sy = TensileAnalyzer.yield_strength_offset(
                    self.strain, self.stress, E, float(self.v_offset.get()), E_int)
                uts = TensileAnalyzer.uts(self.stress)
                ef = TensileAnalyzer.fracture_strain(self.strain, self.stress)
                fit = TensileAnalyzer.fit_hardening(
                    self.strain, self.stress, sy, self.v_model.get())
                self.fit_result = fit

                def update():
                    self.rv["E"].set(f"{E/1000:.3f}")
                    self.rv["sy"].set(f"{sy:.1f}")
                    self.rv["uts"].set(f"{uts:.1f}")
                    self.rv["ef"].set(f"{ef*100:.2f}")

                    if fit:
                        self.rv["r2"].set(f"{fit['r2']:.4f}")
                        for i, (lbl, val) in enumerate(zip(fit["param_names"], fit["params"])):
                            self.rv[f"lbl{i+1}"].set(f"{lbl}:")
                            self.rv[f"p{i+1}"].set(f"{val:.4g}")

                        if self.project:
                            self.project.add_data('static', 'tensile', {
                                'E_GPa': E/1000, 'sy_MPa': sy, 'uts_MPa': uts,
                                'ef_pct': ef*100, 'hardening_model': fit['model'],
                                'K': fit.get('K'), 'n': fit.get('n')
                            })

                        if HAS_MPL:
                            ep = fit["eps_p"]
                            sg = fit["sig"]
                            ep_sm = np.linspace(ep.min(), ep.max(), 200)
                            sg_sm = fit["func"](ep_sm, *fit["params"])
                            strain_offset = self.strain[np.searchsorted(self.stress, sy)]
                            self._plot_data()
                            self.ax.plot((ep_sm + strain_offset) * 100, sg_sm,
                                        "--", color=C_WARN, lw=2,
                                        label=f"{fit['model']} fit")
                            self.ax.axhline(sy, color=C_ACCENT2, ls=":", lw=1,
                                            label=f"σy={sy:.0f}")
                            self.ax.legend(fontsize=7)
                            self.canvas.draw()

                    self.status_label.config(text="✅ Tensile analysis complete")
                    self.uncertainty_button.config(state=tk.NORMAL)
                    self.log_action("Tensile analysis", {"E": E, "sy": sy, "uts": uts})

                self.ui_queue.schedule(update)
            except Exception as e:
                self.ui_queue.schedule(lambda e=e: messagebox.showerror("Error", str(e)))

        threading.Thread(target=worker, daemon=True).start()

    def _analyze_nano(self):
        if self.h_load is None:
            messagebox.showwarning("No Data", "Load nanoindentation data first.")
            return

        self.status_label.config(text="🔄 Oliver-Pharr analysis...")

        def worker():
            try:
                res = NanoindentationAnalyzer.oliver_pharr(
                    self.h_load, self.P_load, self.h_unload, self.P_unload,
                    indenter=self.v_type.get(),
                    tip_radius=float(self.v_radius.get()),
                    epsilon=float(self.v_eps.get()))
                E_s = NanoindentationAnalyzer.sample_modulus(
                    res["E_r"], nu_s=float(self.v_nu.get()))
                self.nano_result = res

                def update():
                    self.rv["H"].set(f"{res['H']/1000:.3f}")
                    self.rv["Er"].set(f"{res['E_r']/1000:.2f}")
                    self.rv["E_s"].set(f"{E_s/1000:.2f}" if E_s > 0 else "—")
                    self.rv["hc"].set(f"{res['h_c']:.2f}")
                    self.rv["Ac"].set(f"{res['A_c']:.1f}")
                    self.rv["S"].set(f"{res['S']:.4f}")
                    self.rv["Pmax"].set(f"{res['P_max']:.3f}")

                    if self.project:
                        self.project.add_data('static', 'nanoindent', {
                            'H_GPa': res['H']/1000,
                            'Er_GPa': res['E_r']/1000,
                            'E_s_GPa': E_s/1000,
                            'hc_nm': res['h_c']
                        })

                    self._plot_data()
                    self.ax.axvline(res["h_c"], color=C_ACCENT2, ls="--", lw=1,
                                   label=f"h_c={res['h_c']:.1f} nm")
                    self.ax.legend(fontsize=7)
                    self.canvas.draw()

                    self.status_label.config(text="✅ Oliver-Pharr complete")
                    self.uncertainty_button.config(state=tk.NORMAL)
                    self.log_action("Nanoindentation analysis", {"H": res['H']/1000, "Er": res['E_r']/1000})

                self.ui_queue.schedule(update)
            except Exception as e:
                self.ui_queue.schedule(lambda e=e: messagebox.showerror("Error", str(e)))

        threading.Thread(target=worker, daemon=True).start()

    def _detect_popins(self):
        if self.h_load is None:
            messagebox.showwarning("No Data", "Load nanoindentation data first.")
            return
        pi = NanoindentationAnalyzer.detect_popins(self.h_load, self.P_load)
        if len(pi) == 0:
            self.status_label.config(text="No pop-ins detected")
            return
        self._plot_data()
        self.ax.plot(self.h_load[pi], self.P_load[pi], "rv", ms=10, zorder=5,
                    label=f"{len(pi)} pop-in(s)")
        self.ax.legend(fontsize=7)
        self.canvas.draw()
        self.status_label.config(text=f"✅ {len(pi)} pop-in(s) detected")
        self.log_action("Pop-in detection", {"count": len(pi)})

    def _analyze_hardness(self):
        if self.hardness_values is None:
            messagebox.showwarning("No Data", "Load hardness values first.")
            return
        mean_h = np.mean(self.hardness_values)
        std_h = np.std(self.hardness_values)
        self.rv["H"].set(f"{mean_h:.1f} ± {std_h:.1f}")

        if self.project:
            self.project.add_data('static', 'bulk_hardness',
                                  {'mean': mean_h, 'std': std_h, 'values': self.hardness_values.tolist()})
        self.log_action("Hardness statistics", {"mean": mean_h, "std": std_h})
        self.status_label.config(text=f"✅ Hardness: {mean_h:.1f} ± {std_h:.1f}")

    def _on_uncertainty(self):
        mode = self.test_mode.get()
        if mode == "Tensile" and self.fit_result:
            fit = self.fit_result
            params = {k: v for k, v in zip(fit["param_names"], fit["params"])}
            res = self.propagate_uncertainty(fit["func"], params, fit["cov"],
                                            fit["eps_p"], fit["sig"])
            lines = [f"Model: {fit['model']}", ""]
            for k, v in res.get("stderr", {}).items():
                lines.append(f"  σ({k}) = {v:.4g}")
            lines.append(f"\nMethod: {res.get('method', '—')}")
            messagebox.showinfo("Uncertainty", "\n".join(lines))

        elif mode == "Nanoindent" and self.nano_result:
            fit = self.nano_result["fit"]
            if fit and fit.get("cov") is not None:
                se = np.sqrt(np.diag(fit["cov"]))
                txt = (f"Unloading power-law fit:\n"
                       f"  α = {fit['alpha']:.4g}  ±{se[0]:.3g}\n"
                       f"  m = {fit['m']:.4f}     ±{se[1]:.4g}\n"
                       f"  h_f = {fit['hf']:.3f}  ±{se[2]:.4g}")
                messagebox.showinfo("Uncertainty", txt)
            else:
                messagebox.showinfo("Uncertainty", "Covariance matrix not available")
        else:
            messagebox.showinfo("Uncertainty", "Run analysis first")


# ══════════════════════════════════════════════════════════════════
# TAB 3: 🔄 DYNAMIC MECHANICAL (Complete)
# ══════════════════════════════════════════════════════════════════

class DynamicMechanicalTab(AnalysisTab):
    """DMA, Fatigue, Rheology - all time/frequency dependent."""

    def __init__(self, parent, app, ui_queue):
        super().__init__(parent, app, ui_queue, "🔄 Dynamic Mechanical", "dynamic")

        self.test_mode = tk.StringVar(value="DMA")

        # DMA data
        self.temperature = None
        self.E_prime = None
        self.tan_delta = None
        self.sweep_T = []
        self.sweep_freq = []
        self.sweep_Ep = []
        self.sweep_Edp = []
        self.dma_result = None

        # Fatigue data
        self.cycles = None
        self.stress = None
        self.time_series = None
        self.rainflow_cycles = []
        self.basquin_result = None

        # Rheology data
        self.shear_rate = None
        self.viscosity = None
        self.creep_time = None
        self.creep_compliance = None
        self.relax_time = None
        self.relax_G = None
        self.rheology_result = None

        # DMA vars
        self.v_Tref = tk.StringVar(value="25")
        self.v_method = tk.StringVar(value="WLF")

        # Fatigue vars
        self.v_sigma_m = tk.StringVar(value="0")
        self.v_su = tk.StringVar(value="500")
        self.v_k_findley = tk.StringVar(value="0.25")
        self.v_tau_f = tk.StringVar(value="300")
        self.v_tau_a = tk.StringVar(value="100")
        self.v_sigma_a = tk.StringVar(value="200")

        # Rheology vars
        self.v_model = tk.StringVar(value="Power Law")

        self.rv: Dict[str, tk.StringVar] = {
            k: tk.StringVar(value="—") for k in
            ["Tg_tan", "Tg_Ep", "C1", "C2", "wlf_r2", "Ea", "arr_r2",
             "sigma_f", "b", "r2_fat", "Se", "n_cycles", "D",
             "r2_rheo", "p1", "p2", "p3", "p4", "p5", "lbl1", "lbl2", "lbl3", "lbl4", "lbl5",
             "F_max", "theta_crit", "SF"]}

        self.fig = None
        self.ax1 = None
        self.ax2 = None
        self.canvas = None

        self._build_content_ui()

    def _load_sample_data(self, idx):
        s = self.samples[idx]

        # DMA data
        temp = self._get_column(s, "Temperature_C", "temp", "temperature", "T")
        Ep = self._get_column(s, "Storage_Modulus_Pa", "E_prime", "storage", "E'")
        if temp is not None and Ep is not None:
            self.temperature = np.atleast_1d(temp)
            self.E_prime = np.atleast_1d(Ep)
            self.tan_delta = self._get_column(s, "Tan_Delta", "tan_delta", "tanδ", "loss factor")
            if self.tan_delta is not None:
                self.tan_delta = np.atleast_1d(self.tan_delta)
            self.test_mode.set("DMA")
            self._plot_data()
            self.status_label.config(text="✅ DMA data loaded")
            self.log_action("Loaded DMA", {"points": len(self.temperature)})
            self.uncertainty_button.config(state=tk.NORMAL)
            return

        # Fatigue S‑N data
        cycles = self._get_column(s, "Cycles", "N", "cycle", "N_f")
        stress = self._get_column(s, "Stress_MPa", "stress", "σ", "MPa")
        if cycles is not None and stress is not None:
            self.cycles = np.atleast_1d(cycles)
            self.stress = np.atleast_1d(stress)
            # Check for length mismatch (should not happen after atleast_1d, but safe)
            if len(self.cycles) != len(self.stress):
                self.status_label.config(text="⚠️ Cycle/stress length mismatch")
                return
            self.test_mode.set("Fatigue")
            self._plot_data()
            self.status_label.config(text="✅ S‑N data loaded")
            self.log_action("Loaded S‑N", {"points": len(self.cycles)})
            self.uncertainty_button.config(state=tk.NORMAL)
            return

        # Rheology flow curve
        sr = self._get_column(s, "Shear_Rate_s", "shear rate", "γ̇")
        visc = self._get_column(s, "Viscosity_Pa_s", "viscosity", "η")
        if sr is not None and visc is not None:
            self.shear_rate = np.atleast_1d(sr)
            self.viscosity = np.atleast_1d(visc)
            self.test_mode.set("Rheology")
            self._plot_data()
            self.status_label.config(text="✅ Rheology flow curve loaded")
            self.log_action("Loaded flow curve", {"points": len(self.shear_rate)})
            self.uncertainty_button.config(state=tk.NORMAL)
            return

        self.status_label.config(text="No compatible dynamic data")

    def _sample_has_data(self, s):
        """Check for DMA, fatigue, or rheology data."""
        # DMA: temperature + storage modulus or tan delta
        if self._get_column(s, "Temperature_C", "temp", "temperature", "T") is not None:
            if (self._get_column(s, "Storage_Modulus_Pa", "E_prime", "storage", "E'") is not None or
                self._get_column(s, "Tan_Delta", "tan_delta", "tanδ", "loss factor") is not None):
                return True
        # Fatigue S‑N
        if (self._get_column(s, "Cycles", "N", "cycle", "N_f") is not None and
            self._get_column(s, "Stress_MPa", "stress", "σ", "MPa") is not None):
            return True
        # Rheology flow curve
        if (self._get_column(s, "Shear_Rate_s", "shear rate", "γ̇") is not None and
            self._get_column(s, "Viscosity_Pa_s", "viscosity", "η") is not None):
            return True
        return False

    def _manual_import(self):
        dialog = tk.Toplevel(self.frame)
        dialog.title("Load Dynamic Test Data")
        dialog.geometry("320x280")
        dialog.transient(self.frame)

        tk.Label(dialog, text="Select test type:", font=("Arial", 9, "bold")).pack(pady=10)

        def load_dma():
            dialog.destroy()
            path = filedialog.askopenfilename(
                title="Load DMA Data",
                filetypes=[("CSV", "*.csv"), ("All files", "*.*")])
            if path:
                self._load_dma_file(path)

        def load_fatigue_sn():
            dialog.destroy()
            path = filedialog.askopenfilename(
                title="Load S-N Data",
                filetypes=[("CSV", "*.csv"), ("All files", "*.*")])
            if path:
                self._load_fatigue_sn_file(path)

        def load_fatigue_ts():
            dialog.destroy()
            path = filedialog.askopenfilename(
                title="Load Time Series",
                filetypes=[("CSV", "*.csv"), ("All files", "*.*")])
            if path:
                self._load_time_series_file(path)

        def load_rheology_flow():
            dialog.destroy()
            path = filedialog.askopenfilename(
                title="Load Flow Curve",
                filetypes=[("CSV", "*.csv"), ("All files", "*.*")])
            if path:
                self._load_rheology_flow_file(path)

        def load_rheology_creep():
            dialog.destroy()
            path = filedialog.askopenfilename(
                title="Load Creep Data",
                filetypes=[("CSV", "*.csv"), ("All files", "*.*")])
            if path:
                self._load_rheology_creep_file(path)

        ttk.Button(dialog, text="📊 DMA (Temperature Scan)", command=load_dma).pack(pady=3, fill=tk.X)
        ttk.Button(dialog, text="📈 Fatigue S-N Curve", command=load_fatigue_sn).pack(pady=3, fill=tk.X)
        ttk.Button(dialog, text="📉 Fatigue Time Series", command=load_fatigue_ts).pack(pady=3, fill=tk.X)
        ttk.Button(dialog, text="🔄 Rheology Flow Curve", command=load_rheology_flow).pack(pady=3, fill=tk.X)
        ttk.Button(dialog, text="⏱️ Rheology Creep/Relaxation", command=load_rheology_creep).pack(pady=3, fill=tk.X)

    def _load_dma_file(self, path):
        self.status_label.config(text="🔄 Loading DMA...")

        def worker():
            try:
                d = DMAAnalyzer.load_csv(path)
                def done():
                    self.temperature = d["temperature"]
                    self.E_prime = d["E_prime"]
                    self.tan_delta = d.get("tan_delta")
                    self.test_mode.set("DMA")
                    self.manual_label.config(text=f"✓ DMA: {Path(path).name}")
                    self._plot_data()
                    self.uncertainty_button.config(state=tk.NORMAL)
                    self.status_label.config(text=f"Loaded {len(self.temperature)} points")
                    self.log_action("Loaded DMA data", {"path": path, "points": len(self.temperature)})
                    self._find_tg()
                self.ui_queue.schedule(done)
            except Exception as e:
                self.ui_queue.schedule(lambda e=e: messagebox.showerror("Error", str(e)))
        threading.Thread(target=worker, daemon=True).start()

    def _load_fatigue_sn_file(self, path):
        self.status_label.config(text="🔄 Loading S-N data...")

        def worker():
            try:
                N, S = FatigueAnalyzer.load_csv(path)
                def done():
                    self.cycles = N
                    self.stress = S
                    self.test_mode.set("Fatigue")
                    self.manual_label.config(text=f"✓ S-N: {Path(path).name}")
                    self._plot_data()
                    self.uncertainty_button.config(state=tk.NORMAL)
                    self.status_label.config(text=f"Loaded {len(N)} points")
                    self.log_action("Loaded S-N data", {"path": path, "points": len(N)})
                    self._fit_basquin()
                self.ui_queue.schedule(done)
            except Exception as e:
                self.ui_queue.schedule(lambda e=e: messagebox.showerror("Error", str(e)))
        threading.Thread(target=worker, daemon=True).start()

    def _load_time_series_file(self, path):
        try:
            df = pd.read_csv(path)
            stress_col = None
            for col in df.columns:
                if any(x in col.lower() for x in ["stress", "sigma", "load", "force"]):
                    stress_col = col
                    break
            if stress_col is None:
                stress_col = df.columns[-1]
            self.time_series = np.asarray(df[stress_col], float)
            self.test_mode.set("Fatigue")
            self.manual_label.config(text=f"✓ Time series: {Path(path).name}")
            self.status_label.config(text=f"Time series: {len(self.time_series)} pts")
            self.log_action("Loaded time series", {"path": path, "points": len(self.time_series)})
            self.uncertainty_button.config(state=tk.NORMAL)
            self._rainflow()
        except Exception as e:
            messagebox.showerror("Error", str(e))

    def _load_rheology_flow_file(self, path):
        self.status_label.config(text="🔄 Loading flow curve...")

        def worker():
            try:
                x, y = RheologyAnalyzer.load_csv(path)
                def done():
                    self.shear_rate = x
                    self.viscosity = y
                    self.test_mode.set("Rheology")
                    self.manual_label.config(text=f"✓ Flow: {Path(path).name}")
                    self._plot_data()
                    self.uncertainty_button.config(state=tk.NORMAL)
                    self.status_label.config(text=f"Loaded {len(x)} points")
                    self.log_action("Loaded flow curve", {"path": path, "points": len(x)})
                self.ui_queue.schedule(done)
            except Exception as e:
                self.ui_queue.schedule(lambda e=e: messagebox.showerror("Error", str(e)))
        threading.Thread(target=worker, daemon=True).start()

    def _load_rheology_creep_file(self, path):
        self.status_label.config(text="🔄 Loading creep data...")

        def worker():
            try:
                x, y = RheologyAnalyzer.load_csv(path)
                def done():
                    self.creep_time = x
                    self.creep_compliance = y
                    self.test_mode.set("Rheology")
                    self.manual_label.config(text=f"✓ Creep: {Path(path).name}")
                    self._plot_data()
                    self.uncertainty_button.config(state=tk.NORMAL)
                    self.status_label.config(text=f"Loaded {len(x)} points")
                    self.log_action("Loaded creep data", {"path": path, "points": len(x)})
                self.ui_queue.schedule(done)
            except Exception as e:
                self.ui_queue.schedule(lambda e=e: messagebox.showerror("Error", str(e)))
        threading.Thread(target=worker, daemon=True).start()

    def _build_content_ui(self):
        pane = ttk.PanedWindow(self.content_frame, orient=tk.HORIZONTAL)
        pane.pack(fill=tk.BOTH, expand=True)

        left = tk.Frame(pane, bg="white", width=340)
        right = tk.Frame(pane, bg="white")
        pane.add(left, weight=1)
        pane.add(right, weight=3)

        tk.Label(left, text="🔄 DYNAMIC MECHANICAL",
                 font=("Arial", 9, "bold"), bg=C_LIGHT, fg=C_DYNAMIC).pack(fill=tk.X, pady=2)

        # Mode selector
        mode_frame = tk.LabelFrame(left, text="Test Mode", bg="white")
        mode_frame.pack(fill=tk.X, padx=4, pady=3)

        mode_selector = tk.Frame(mode_frame, bg="white")
        mode_selector.pack(fill=tk.X, padx=4, pady=2)

        for mode in ["DMA", "Fatigue", "Rheology"]:
            rb = tk.Radiobutton(mode_selector, text=mode, variable=self.test_mode, value=mode,
                               command=self._switch_test_mode,
                               bg="white", font=("Arial", 8))
            rb.pack(side=tk.LEFT, padx=5)

        # DMA controls
        self.dma_frame = tk.LabelFrame(left, text="DMA Analysis", bg="white", fg=C_DYNAMIC)
        self.dma_frame.pack(fill=tk.X, padx=4, pady=3)

        tg_frame = tk.Frame(self.dma_frame, bg="white")
        tg_frame.pack(fill=tk.X, pady=2)
        ttk.Button(tg_frame, text="🌡️ Find Tg (tan δ)",
                  command=self._find_tg_tan).pack(side=tk.LEFT, padx=2, expand=True, fill=tk.X)
        ttk.Button(tg_frame, text="🌡️ Find Tg (E')",
                  command=self._find_tg_ep).pack(side=tk.LEFT, padx=2, expand=True, fill=tk.X)

        tts_frame = tk.LabelFrame(self.dma_frame, text="Time-Temperature Superposition", bg="white")
        tts_frame.pack(fill=tk.X, pady=3)

        ref_frame = tk.Frame(tts_frame, bg="white")
        ref_frame.pack(fill=tk.X, pady=2)
        tk.Label(ref_frame, text="T_ref (°C):", width=10, anchor=tk.W,
                font=("Arial", 7), bg="white").pack(side=tk.LEFT)
        ttk.Entry(ref_frame, textvariable=self.v_Tref, width=8).pack(side=tk.LEFT, padx=2)

        method_frame = tk.Frame(tts_frame, bg="white")
        method_frame.pack(fill=tk.X, pady=2)
        tk.Label(method_frame, text="Method:", width=10, anchor=tk.W,
                font=("Arial", 7), bg="white").pack(side=tk.LEFT)
        ttk.Combobox(method_frame, textvariable=self.v_method,
                     values=["WLF", "Arrhenius"], state="readonly",
                     width=10).pack(side=tk.LEFT)

        ttk.Button(tts_frame, text="📂 Add Temperature Sweep",
                  command=self._add_sweep).pack(fill=tk.X, pady=2)

        self.sweep_list_lbl = tk.Label(tts_frame, text="Sweeps added: 0",
                                        font=("Arial", 7), bg="white")
        self.sweep_list_lbl.pack(anchor=tk.W, pady=2)

        ttk.Button(tts_frame, text="📐 Build Master Curve",
                  command=self._build_master_curve).pack(fill=tk.X, pady=2)

        # Fatigue controls
        self.fatigue_frame = tk.LabelFrame(left, text="Fatigue Analysis", bg="white", fg=C_DYNAMIC)
        self.fatigue_frame.pack(fill=tk.X, padx=4, pady=3)

        ttk.Button(self.fatigue_frame, text="📊 Fit Basquin S-N",
                  command=self._fit_basquin).pack(fill=tk.X, pady=2)

        ms_frame = tk.LabelFrame(self.fatigue_frame, text="Mean Stress Corrections", bg="white")
        ms_frame.pack(fill=tk.X, pady=3)

        param_frame = tk.Frame(ms_frame, bg="white")
        param_frame.pack(fill=tk.X, pady=2)

        tk.Label(param_frame, text="σ_m (MPa):", width=10, anchor=tk.W,
                font=("Arial", 7), bg="white").grid(row=0, column=0, sticky=tk.W)
        ttk.Entry(param_frame, textvariable=self.v_sigma_m, width=8).grid(row=0, column=1, padx=2)

        tk.Label(param_frame, text="Su (MPa):", width=10, anchor=tk.W,
                font=("Arial", 7), bg="white").grid(row=1, column=0, sticky=tk.W)
        ttk.Entry(param_frame, textvariable=self.v_su, width=8).grid(row=1, column=1, padx=2)

        btn_frame = tk.Frame(ms_frame, bg="white")
        btn_frame.pack(fill=tk.X, pady=2)
        ttk.Button(btn_frame, text="Morrow", command=self._morrow).pack(side=tk.LEFT, padx=2, expand=True, fill=tk.X)
        ttk.Button(btn_frame, text="Goodman", command=self._goodman).pack(side=tk.LEFT, padx=2, expand=True, fill=tk.X)

        rf_frame = tk.LabelFrame(self.fatigue_frame, text="Variable Amplitude", bg="white")
        rf_frame.pack(fill=tk.X, pady=3)

        ttk.Button(rf_frame, text="🔁 Rainflow Cycle Count",
                  command=self._rainflow).pack(fill=tk.X, pady=2)
        ttk.Button(rf_frame, text="⚖️ Miner Damage Sum",
                  command=self._miner).pack(fill=tk.X, pady=2)

        findley_frame = tk.LabelFrame(self.fatigue_frame, text="Findley Multiaxial", bg="white")
        findley_frame.pack(fill=tk.X, pady=3)

        f_params = tk.Frame(findley_frame, bg="white")
        f_params.pack(fill=tk.X, pady=2)

        tk.Label(f_params, text="σ_a (MPa):", width=8, anchor=tk.W,
                font=("Arial", 7), bg="white").grid(row=0, column=0, sticky=tk.W)
        ttk.Entry(f_params, textvariable=self.v_sigma_a, width=8).grid(row=0, column=1, padx=2)

        tk.Label(f_params, text="τ_a (MPa):", width=8, anchor=tk.W,
                font=("Arial", 7), bg="white").grid(row=1, column=0, sticky=tk.W)
        ttk.Entry(f_params, textvariable=self.v_tau_a, width=8).grid(row=1, column=1, padx=2)

        tk.Label(f_params, text="k:", width=8, anchor=tk.W,
                font=("Arial", 7), bg="white").grid(row=2, column=0, sticky=tk.W)
        ttk.Entry(f_params, textvariable=self.v_k_findley, width=8).grid(row=2, column=1, padx=2)

        tk.Label(f_params, text="τ_f':", width=8, anchor=tk.W,
                font=("Arial", 7), bg="white").grid(row=3, column=0, sticky=tk.W)
        ttk.Entry(f_params, textvariable=self.v_tau_f, width=8).grid(row=3, column=1, padx=2)

        ttk.Button(findley_frame, text="📐 Calculate",
                  command=self._findley).pack(fill=tk.X, pady=2)

        # Rheology controls
        self.rheo_frame = tk.LabelFrame(left, text="Rheology Analysis", bg="white", fg=C_DYNAMIC)
        self.rheo_frame.pack(fill=tk.X, padx=4, pady=3)

        model_frame = tk.Frame(self.rheo_frame, bg="white")
        model_frame.pack(fill=tk.X, pady=2)
        tk.Label(model_frame, text="Model:", width=8, anchor=tk.W,
                font=("Arial", 7), bg="white").pack(side=tk.LEFT)

        model_combo = ttk.Combobox(model_frame, textvariable=self.v_model,
                                   values=["Power Law", "Bingham", "Casson", "Carreau-Yasuda", "Cross",
                                          "Herschel-Bulkley", "Burgers", "Fractional Maxwell"],
                                   state="readonly", width=18)
        model_combo.pack(side=tk.LEFT, padx=2)

        ttk.Button(self.rheo_frame, text="📊 Fit Model",
                  command=self._fit_rheology).pack(fill=tk.X, pady=2)

        # Results frame
        res_frame = tk.LabelFrame(left, text="Results", bg="white")
        res_frame.pack(fill=tk.BOTH, expand=True, padx=4, pady=3)

        res_canvas = tk.Canvas(res_frame, bg="white", highlightthickness=0)
        res_scrollbar = ttk.Scrollbar(res_frame, orient="vertical", command=res_canvas.yview)
        res_scrollable = tk.Frame(res_canvas, bg="white")

        res_canvas.configure(yscrollcommand=res_scrollbar.set)
        res_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        res_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        res_canvas.create_window((0, 0), window=res_scrollable, anchor="nw", width=res_canvas.winfo_width())
        res_scrollable.bind("<Configure>", lambda e: res_canvas.configure(scrollregion=res_canvas.bbox("all")))

        # DMA results
        dma_res = tk.LabelFrame(res_scrollable, text="DMA", bg="white")
        dma_res.pack(fill=tk.X, pady=2)

        for lbl, key in [("Tg (tan δ) °C:", "Tg_tan"), ("Tg (E') °C:", "Tg_Ep"),
                         ("WLF C₁:", "C1"), ("WLF C₂:", "C2"),
                         ("WLF R²:", "wlf_r2"), ("Ea (kJ/mol):", "Ea"),
                         ("Arrhenius R²:", "arr_r2")]:
            row = tk.Frame(dma_res, bg="white")
            row.pack(fill=tk.X)
            tk.Label(row, text=lbl, width=15, anchor=tk.W,
                    font=("Arial", 7), bg="white").pack(side=tk.LEFT)
            tk.Label(row, textvariable=self.rv[key],
                    font=("Arial", 7, "bold"), bg="white").pack(side=tk.LEFT)

        # Fatigue results
        fat_res = tk.LabelFrame(res_scrollable, text="Fatigue", bg="white")
        fat_res.pack(fill=tk.X, pady=2)

        for lbl, key in [("σ_f' (MPa):", "sigma_f"), ("b:", "b"),
                         ("R²:", "r2_fat"), ("Se@1e7 (MPa):", "Se"),
                         ("Rainflow cycles:", "n_cycles"), ("Miner D:", "D"),
                         ("Findley F_max:", "F_max"), ("θ_crit (°):", "theta_crit"),
                         ("Safety Factor:", "SF")]:
            row = tk.Frame(fat_res, bg="white")
            row.pack(fill=tk.X)
            tk.Label(row, text=lbl, width=15, anchor=tk.W,
                    font=("Arial", 7), bg="white").pack(side=tk.LEFT)
            tk.Label(row, textvariable=self.rv[key],
                    font=("Arial", 7, "bold"), bg="white").pack(side=tk.LEFT)

        # Rheology results
        rheo_res = tk.LabelFrame(res_scrollable, text="Rheology", bg="white")
        rheo_res.pack(fill=tk.X, pady=2)

        row = tk.Frame(rheo_res, bg="white")
        row.pack(fill=tk.X)
        tk.Label(row, text="R²:", width=15, anchor=tk.W,
                font=("Arial", 7), bg="white").pack(side=tk.LEFT)
        tk.Label(row, textvariable=self.rv["r2_rheo"],
                font=("Arial", 7, "bold"), bg="white").pack(side=tk.LEFT)

        self.param_frame = tk.Frame(rheo_res, bg="white")
        self.param_frame.pack(fill=tk.X, pady=2)
        for i in range(1, 6):
            row = tk.Frame(self.param_frame, bg="white")
            row.pack(fill=tk.X)
            tk.Label(row, textvariable=self.rv[f"lbl{i}"], width=10, anchor=tk.W,
                    font=("Arial", 7), bg="white").pack(side=tk.LEFT)
            tk.Label(row, textvariable=self.rv[f"p{i}"],
                    font=("Arial", 7, "bold"), bg="white").pack(side=tk.LEFT)

        if HAS_MPL:
            self.fig = Figure(figsize=(9, 6), facecolor="white")
            self.ax1 = self.fig.add_subplot(121)
            self.ax2 = self.fig.add_subplot(122)
            self.canvas = FigureCanvasTkAgg(self.fig, right)
            self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)
            NavigationToolbar2Tk(self.canvas, right).update()
            self._plot_placeholder()

    def _plot_placeholder(self):
        if not HAS_MPL:
            return
        self.ax1.clear()
        self.ax2.clear()
        self.ax1.text(0.5, 0.5, "Load dynamic test data", ha="center", va="center",
                     transform=self.ax1.transAxes, color="#aaa")
        self.ax2.text(0.5, 0.5, "Results will appear here", ha="center", va="center",
                     transform=self.ax2.transAxes, color="#aaa")
        self.ax1.set_xlabel("Temperature / Cycles / Rate")
        self.ax1.set_ylabel("Modulus / Stress / Viscosity")
        self.canvas.draw()

    def _switch_test_mode(self):
        self._plot_data()

    def _plot_data(self):
        if not HAS_MPL:
            return
        self.ax1.clear()
        self.ax2.clear()
        mode = self.test_mode.get()

        if mode == "DMA":
            if self.temperature is not None and self.E_prime is not None:
                self.ax1.semilogy(self.temperature, self.E_prime, "b-", lw=2, label="E'")
                self.ax1.set_xlabel("Temperature (°C)")
                self.ax1.set_ylabel("E' (Pa)")
                self.ax1.grid(True, alpha=0.3)
                self.ax1.legend()
                if self.tan_delta is not None:
                    self.ax2.plot(self.temperature, self.tan_delta, "r-", lw=2, label="tan δ")
                    self.ax2.set_xlabel("Temperature (°C)")
                    self.ax2.set_ylabel("tan δ")
                    self.ax2.grid(True, alpha=0.3)
                    self.ax2.legend()
            else:
                self.ax1.text(0.5, 0.5, "No DMA data loaded", ha="center", va="center",
                            transform=self.ax1.transAxes, color="gray")

        elif mode == "Fatigue":
            if self.cycles is not None and self.stress is not None:
                self.ax1.loglog(self.cycles, self.stress, "o", color=C_ACCENT, ms=6)
                self.ax1.set_xlabel("Cycles to failure N")
                self.ax1.set_ylabel("Stress amplitude (MPa)")
                self.ax1.grid(True, alpha=0.3, which="both")
            else:
                self.ax1.text(0.5, 0.5, "No S‑N data loaded", ha="center", va="center",
                            transform=self.ax1.transAxes, color="gray")
            if self.time_series is not None:
                time = np.arange(len(self.time_series))
                self.ax2.plot(time, self.time_series, "b-", lw=1)
                self.ax2.set_xlabel("Time step")
                self.ax2.set_ylabel("Stress (MPa)")
                self.ax2.grid(True, alpha=0.3)
            else:
                self.ax2.text(0.5, 0.5, "No time series", ha="center", va="center",
                            transform=self.ax2.transAxes, color="gray")

        elif mode == "Rheology":
            if self.shear_rate is not None and self.viscosity is not None:
                self.ax1.loglog(self.shear_rate, self.viscosity, "o", color=C_ACCENT, ms=6)
                self.ax1.set_xlabel("Shear rate (s⁻¹)")
                self.ax1.set_ylabel("Viscosity (Pa·s)")
                self.ax1.grid(True, alpha=0.3)
            else:
                self.ax1.text(0.5, 0.5, "No flow curve loaded", ha="center", va="center",
                            transform=self.ax1.transAxes, color="gray")
            if self.creep_time is not None and self.creep_compliance is not None:
                self.ax2.plot(self.creep_time, self.creep_compliance, "o", color=C_ACCENT2, ms=4)
                self.ax2.set_xlabel("Time (s)")
                self.ax2.set_ylabel("Compliance J(t) (Pa⁻¹)")
                self.ax2.grid(True, alpha=0.3)
            else:
                self.ax2.text(0.5, 0.5, "No creep data", ha="center", va="center",
                            transform=self.ax2.transAxes, color="gray")

        self.canvas.draw()

    # DMA methods
    def _find_tg_tan(self):
        if self.temperature is None or self.tan_delta is None:
            messagebox.showwarning("No Data", "Load DMA data with tan δ first.")
            return
        tg = DMAAnalyzer.find_tg_tan_delta(self.temperature, self.tan_delta)
        if tg:
            self.rv["Tg_tan"].set(f"{tg:.1f}")
            self._plot_data()
            self.ax2.axvline(tg, color=C_WARN, ls="--", lw=2, label=f"Tg={tg:.1f}°C")
            self.ax2.legend()
            self.canvas.draw()
            self.log_action("Found Tg (tan δ)", {"Tg": tg})
            if self.project:
                self.project.add_data('dynamic', 'dma', {'Tg_tan_C': tg})

    def _find_tg_ep(self):
        if self.temperature is None or self.E_prime is None:
            messagebox.showwarning("No Data", "Load DMA data first.")
            return
        tg = DMAAnalyzer.find_tg_E_prime_inflection(self.temperature, self.E_prime)
        if tg:
            self.rv["Tg_Ep"].set(f"{tg:.1f}")
            self._plot_data()
            self.ax1.axvline(tg, color=C_ACCENT2, ls="--", lw=2, label=f"Tg={tg:.1f}°C")
            self.ax1.legend()
            self.canvas.draw()
            self.log_action("Found Tg (E')", {"Tg": tg})
            if self.project:
                self.project.add_data('dynamic', 'dma', {'Tg_Ep_C': tg})

    def _find_tg(self):
        if self.tan_delta is not None:
            self._find_tg_tan()
        if self.E_prime is not None:
            self._find_tg_ep()

    def _add_sweep(self):
        dialog = tk.Toplevel(self.frame)
        dialog.title("Add Temperature Sweep")
        dialog.geometry("400x200")
        dialog.transient(self.frame)

        tk.Label(dialog, text="Temperature (°C):").pack(pady=5)
        T_var = tk.StringVar(value="25")
        ttk.Entry(dialog, textvariable=T_var, width=10).pack()

        tk.Label(dialog, text="CSV file (freq, E', E''):").pack(pady=5)
        path_var = tk.StringVar()
        path_entry = ttk.Entry(dialog, textvariable=path_var, width=40)
        path_entry.pack()

        def browse():
            path = filedialog.askopenfilename(filetypes=[("CSV", "*.csv")])
            if path:
                path_var.set(path)

        def load():
            try:
                T = float(T_var.get())
                path = path_var.get()
                if not path:
                    return
                df = pd.read_csv(path)
                freq = df.iloc[:, 0].values.astype(float)
                Ep = df.iloc[:, 1].values.astype(float)
                Edp = df.iloc[:, 2].values.astype(float) if df.shape[1] > 2 else Ep * 0
                self.sweep_T.append(T)
                self.sweep_freq.append(freq)
                self.sweep_Ep.append(Ep)
                self.sweep_Edp.append(Edp)
                self.sweep_list_lbl.config(text=f"Sweeps added: {len(self.sweep_T)}")
                self.log_action("Added DMA sweep", {"T": T, "points": len(freq)})
                dialog.destroy()
            except Exception as e:
                messagebox.showerror("Error", str(e))

        btn_frame = tk.Frame(dialog)
        btn_frame.pack(pady=10)
        ttk.Button(btn_frame, text="Browse", command=browse).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="Add", command=load).pack(side=tk.LEFT, padx=5)

    def _build_master_curve(self):
        if len(self.sweep_T) < 2:
            messagebox.showinfo("Master Curve", "Add at least 2 temperature sweeps first.")
            return

        T_ref = float(self.v_Tref.get())
        self.status_label.config(text="🔄 Building master curve...")

        def worker():
            try:
                mc = DMAAnalyzer.build_master_curve(
                    self.sweep_freq, self.sweep_Ep, self.sweep_Edp,
                    self.sweep_T, T_ref, method=self.v_method.get())

                def update():
                    if mc is None:
                        messagebox.showerror("Error", "Master curve construction failed")
                        return

                    self.ax1.clear()
                    self.ax1.loglog(mc["master_freq"], mc["master_Ep"],
                                   "-", color=C_DYNAMIC, lw=2)
                    self.ax1.set_xlabel("Reduced frequency (Hz)")
                    self.ax1.set_ylabel("E' (Pa)")
                    self.ax1.set_title(f"Master Curve (T_ref={T_ref}°C)")
                    self.ax1.grid(True, alpha=0.3)

                    self.ax2.clear()
                    self.ax2.plot(mc["T_list"], mc["log_aT"], "o-",
                                 color=C_WARN, ms=6)
                    self.ax2.set_xlabel("Temperature (°C)")
                    self.ax2.set_ylabel("log a_T")
                    self.ax2.axhline(0, color="#aaa", ls="--", lw=0.8)
                    self.ax2.grid(True, alpha=0.3)

                    if mc["wlf"]:
                        w = mc["wlf"]
                        self.rv["C1"].set(f"{w['C1']:.2f}")
                        self.rv["C2"].set(f"{w['C2']:.2f}")
                        self.rv["wlf_r2"].set(f"{w['r2']:.4f}")

                    if mc["arrhenius"]:
                        a = mc["arrhenius"]
                        self.rv["Ea"].set(f"{a['Ea_kJ']:.1f}")
                        self.rv["arr_r2"].set(f"{a['r2']:.4f}")

                    self.canvas.draw()
                    self.status_label.config(text="✅ Master curve built")
                    self.log_action("Built master curve", {"T_ref": T_ref})

                    if self.project:
                        self.project.add_data('dynamic', 'dma_master', {
                            'T_ref': T_ref,
                            'C1': mc["wlf"]["C1"] if mc["wlf"] else None,
                            'C2': mc["wlf"]["C2"] if mc["wlf"] else None,
                            'Ea': mc["arrhenius"]["Ea_kJ"] if mc["arrhenius"] else None
                        })

                self.ui_queue.schedule(update)
            except Exception as e:
                self.ui_queue.schedule(lambda e=e: messagebox.showerror("Error", str(e)))

        threading.Thread(target=worker, daemon=True).start()

    # Fatigue methods
    def _fit_basquin(self):
        if self.cycles is None or self.stress is None:
            messagebox.showwarning("No Data", "Load S-N data first.")
            return

        self.status_label.config(text="🔄 Fitting Basquin...")

        def worker():
            try:
                res = FatigueAnalyzer.basquin_fit(self.cycles, self.stress)
                Se = FatigueAnalyzer.endurance_limit(res["sigma_f"], res["b"])
                self.basquin_result = res

                def update():
                    self.rv["sigma_f"].set(f"{res['sigma_f']:.1f}")
                    self.rv["b"].set(f"{res['b']:.4f}")
                    self.rv["r2_fat"].set(f"{res['r2']:.4f}")
                    self.rv["Se"].set(f"{Se:.1f}")

                    N_sm = np.logspace(np.log10(self.cycles.min()),
                                       np.log10(self.cycles.max()), 200)
                    S_sm = res["sigma_f"] * (2 * N_sm)**res["b"]

                    self._plot_data()
                    self.ax1.loglog(N_sm, S_sm, "--", color=C_WARN, lw=2,
                                   label=f"Basquin fit")
                    self.ax1.legend()
                    self.canvas.draw()

                    self.status_label.config(text="✅ Basquin fit complete")
                    self.log_action("Basquin fit", {"sigma_f": res["sigma_f"], "b": res["b"]})

                    if self.project:
                        self.project.add_data('dynamic', 'fatigue', {
                            'sigma_f_MPa': res["sigma_f"],
                            'b': res["b"],
                            'Se_MPa': Se
                        })

                self.ui_queue.schedule(update)
            except Exception as e:
                self.ui_queue.schedule(lambda e=e: messagebox.showerror("Error", str(e)))

        threading.Thread(target=worker, daemon=True).start()

    def _morrow(self):
        if self.basquin_result is None:
            messagebox.showwarning("Basquin", "Fit Basquin first.")
            return

        try:
            sigma_m = float(self.v_sigma_m.get())
            sigma_fp = self.basquin_result["sigma_f"]
            b = self.basquin_result["b"]

            N_sm = np.logspace(3, 8, 200)
            S_orig = sigma_fp * (2 * N_sm)**b
            S_morr = (sigma_fp - sigma_m) * (2 * N_sm)**b

            self._plot_data()
            self.ax1.loglog(N_sm, S_orig, "--", color=C_WARN, lw=2, label="Basquin R=-1")
            self.ax1.loglog(N_sm, S_morr, "-", color=C_ACCENT3, lw=2,
                           label=f"Morrow σ_m={sigma_m} MPa")
            self.ax1.legend()
            self.canvas.draw()

            self.status_label.config(text="✅ Morrow correction applied")
            self.log_action("Morrow correction", {"sigma_m": sigma_m})

        except Exception as e:
            messagebox.showerror("Error", str(e))

    def _goodman(self):
        if self.basquin_result is None:
            messagebox.showwarning("Basquin", "Fit Basquin first.")
            return

        try:
            sigma_m = float(self.v_sigma_m.get())
            Su = float(self.v_su.get())
            sigma_fp = self.basquin_result["sigma_f"]
            b = self.basquin_result["b"]

            N_sm = np.logspace(3, 8, 200)
            S_orig = sigma_fp * (2 * N_sm)**b
            factor = max(0.0, 1 - sigma_m / (Su + 1e-30))
            S_good = S_orig * factor

            self._plot_data()
            self.ax1.loglog(N_sm, S_orig, "--", color=C_WARN, lw=2, label="Basquin R=-1")
            self.ax1.loglog(N_sm, S_good, "-", color=C_ACCENT2, lw=2,
                           label=f"Goodman σ_m={sigma_m} MPa")
            self.ax1.legend()
            self.canvas.draw()

            self.status_label.config(text=f"✅ Goodman correction applied (factor={factor:.3f})")
            self.log_action("Goodman correction", {"sigma_m": sigma_m, "Su": Su})

        except Exception as e:
            messagebox.showerror("Error", str(e))

    def _rainflow(self):
        if self.time_series is None:
            messagebox.showwarning("No Data", "Load a time series first.")
            return

        self.status_label.config(text="🔄 Rainflow counting...")

        def worker():
            cycles = FatigueAnalyzer.rainflow(self.time_series)
            self.rainflow_cycles = cycles

            def update():
                self.rv["n_cycles"].set(str(len(cycles)))

                if HAS_MPL and len(cycles) > 0:
                    ranges = [c[0] for c in cycles]
                    counts = [c[2] for c in cycles]

                    self.ax2.clear()
                    self.ax2.hist(ranges, bins=20, weights=counts,
                                 color=C_ACCENT3, alpha=0.7, edgecolor="white")
                    self.ax2.set_xlabel("Stress range (MPa)")
                    self.ax2.set_ylabel("Cycle count")
                    self.ax2.set_title(f"Rainflow Histogram ({len(cycles)} cycles)")
                    self.ax2.grid(True, alpha=0.3)
                    self.canvas.draw()

                self.status_label.config(text=f"✅ {len(cycles)} cycles counted")
                self.log_action("Rainflow counting", {"cycles": len(cycles)})

            self.ui_queue.schedule(update)

        threading.Thread(target=worker, daemon=True).start()

    def _miner(self):
        if not self.rainflow_cycles:
            messagebox.showwarning("Rainflow", "Run rainflow counting first.")
            return
        if self.basquin_result is None:
            messagebox.showwarning("Basquin", "Fit Basquin first.")
            return

        ranges = [c[0] for c in self.rainflow_cycles]
        counts = [c[2] for c in self.rainflow_cycles]

        D = FatigueAnalyzer.miner_damage(ranges, counts,
                                         self.basquin_result["sigma_f"],
                                         self.basquin_result["b"])

        self.rv["D"].set(f"{D:.4f}")
        status = "⚠️ FAILED (D≥1)" if D >= 1.0 else "✅ Safe"
        self.status_label.config(text=f"{status} Miner D = {D:.4f}")
        self.log_action("Miner damage", {"D": D})

    def _findley(self):
        try:
            sigma_a = float(self.v_sigma_a.get())
            tau_a = float(self.v_tau_a.get())
            sigma_m = float(self.v_sigma_m.get())
            k = float(self.v_k_findley.get())
            tau_f = float(self.v_tau_f.get())
        except ValueError:
            messagebox.showerror("Error", "Enter valid numbers for Findley parameters.")
            return

        res = FatigueAnalyzer.findley_critical_plane(sigma_a, tau_a, sigma_m, k, tau_f)

        self.rv["F_max"].set(f"{res['F_max']:.2f}")
        self.rv["theta_crit"].set(f"{res['theta_deg']:.1f}")
        self.rv["SF"].set(f"{res['safety_factor']:.3f}")

        if HAS_MPL:
            self.ax2.clear()
            self.ax2.plot(res["thetas_deg"], res["F_arr"], "-", color=C_ACCENT, lw=2)
            self.ax2.axvline(res["theta_deg"], color=C_WARN, ls="--", lw=2,
                            label=f"θ_crit={res['theta_deg']:.1f}°")
            self.ax2.axhline(tau_f, color=C_ACCENT2, ls=":", lw=2,
                            label=f"τ_f'={tau_f} MPa")
            self.ax2.set_xlabel("Plane angle θ (°)")
            self.ax2.set_ylabel("Findley parameter F (MPa)")
            self.ax2.set_title("Critical plane scan")
            self.ax2.legend()
            self.ax2.grid(True, alpha=0.3)
            self.canvas.draw()

        self.status_label.config(text=f"✅ Findley: F_max={res['F_max']:.2f}, SF={res['safety_factor']:.3f}")
        self.log_action("Findley analysis", res)

    # Rheology methods
    def _fit_rheology(self):
        model = self.v_model.get()

        x = None
        y = None
        data_type = None

        if self.shear_rate is not None and self.viscosity is not None:
            x = self.shear_rate
            y = self.viscosity
            data_type = "flow"
        elif self.creep_time is not None and self.creep_compliance is not None:
            x = self.creep_time
            y = self.creep_compliance
            data_type = "creep"
        else:
            messagebox.showwarning("No Data", "Load rheology data first.")
            return

        self.status_label.config(text=f"🔄 Fitting {model}...")

        def worker():
            try:
                if data_type == "flow":
                    fit = RheologyAnalyzer.fit_flow(x, y, model)
                else:
                    if model == "Burgers":
                        fit = RheologyAnalyzer.fit_burgers(x, y)
                    elif model == "Fractional Maxwell":
                        fit = RheologyAnalyzer.fit_fractional_maxwell(x, y)
                    else:
                        fit = RheologyAnalyzer.fit_flow(x, y, model)

                if fit is None:
                    self.ui_queue.schedule(lambda: messagebox.showerror("Error", "Fit failed"))
                    return

                self.rheology_result = fit

                def update():
                    self.rv["r2_rheo"].set(f"{fit['r2']:.4f}")

                    for i, (lbl, val) in enumerate(zip(fit["param_names"], fit["params"])):
                        self.rv[f"lbl{i+1}"].set(f"{lbl}:")
                        self.rv[f"p{i+1}"].set(f"{val:.4g}")

                    for i in range(len(fit["params"]), 5):
                        self.rv[f"lbl{i+1}"].set("")
                        self.rv[f"p{i+1}"].set("")

                    self._plot_data()
                    x_sm = np.linspace(x.min(), x.max(), 200)
                    if data_type == "flow":
                        x_sm = np.logspace(np.log10(x.min() + 1e-12), np.log10(x.max()), 200)

                    y_sm = fit["func"](x_sm, *fit["params"])

                    if data_type == "flow":
                        self.ax1.loglog(x_sm, y_sm, "--", color=C_WARN, lw=2,
                                       label=f"{fit['model']} fit")
                        self.ax1.legend()
                    else:
                        self.ax2.plot(x_sm, y_sm, "--", color=C_WARN, lw=2,
                                     label=f"{fit['model']} fit")
                        self.ax2.legend()

                    self.canvas.draw()
                    self.status_label.config(text=f"✅ {fit['model']} fit complete")
                    self.log_action("Rheology fit", {"model": fit['model'], "R2": fit['r2']})

                    if self.project:
                        self.project.add_data('dynamic', 'rheology', {
                            'model': fit['model'],
                            'params': {k: v for k, v in zip(fit["param_names"], fit["params"])},
                            'R2': fit['r2']
                        })

                self.ui_queue.schedule(update)
            except Exception as e:
                self.ui_queue.schedule(lambda e=e: messagebox.showerror("Error", str(e)))

        threading.Thread(target=worker, daemon=True).start()

    def _on_uncertainty(self):
        mode = self.test_mode.get()

        if mode == "DMA" and self.dma_result:
            pass
        elif mode == "Fatigue" and self.basquin_result:
            res = self.basquin_result
            n = len(self.cycles)
            logN = res["logN"]
            logS = res["logS"]
            se2 = np.sum((logS - (res["b"] * logN + np.log10(res["sigma_f"])))**2) / (n - 2)
            logN_mean = np.mean(logN)
            SXX = np.sum((logN - logN_mean)**2)
            se_b = np.sqrt(se2 / (SXX + 1e-30))
            se_lK = np.sqrt(se2 * (1 / n + logN_mean**2 / (SXX + 1e-30)))

            messagebox.showinfo("Uncertainty",
                f"Basquin log-log regression standard errors:\n"
                f"  σ(b)       = {se_b:.5f}\n"
                f"  σ(log σ_f')= {se_lK:.4f}\n"
                f"  σ(σ_f')    ≈ {res['sigma_f'] * se_lK * np.log(10):.2f} MPa")

        elif mode == "Rheology" and self.rheology_result:
            fit = self.rheology_result
            if "cov" in fit and fit["cov"] is not None:
                params = {k: v for k, v in zip(fit["param_names"], fit["params"])}
                x = self.shear_rate if self.shear_rate is not None else self.creep_time
                y = self.viscosity if self.viscosity is not None else self.creep_compliance
                res = self.propagate_uncertainty(fit["func"], params, fit["cov"], x, y)

                lines = [f"Model: {fit['model']}", ""]
                for k, v in res.get("stderr", {}).items():
                    lines.append(f"  σ({k}) = {v:.4g}")
                lines.append(f"\n{res.get('method', '')}")
                messagebox.showinfo("Uncertainty", "\n".join(lines))
            else:
                messagebox.showinfo("Uncertainty", "Covariance matrix not available")

        else:
            messagebox.showinfo("Uncertainty", "Run an analysis first")

# ══════════════════════════════════════════════════════════════════
# TAB 5: 🧪 POROSITY & SURFACE AREA (Complete)
# ══════════════════════════════════════════════════════════════════

class PorosityTab(AnalysisTab):
    """BET Surface Area, BJH Pore Size, t-plot, DR methods."""

    def __init__(self, parent, app, ui_queue):
        super().__init__(parent, app, ui_queue, "🧪 Porosity & Surface", "porosity")

        # Data
        self.p_rel = None
        self.v_ads = None
        self.bet_result = None
        self.bjh_result = None
        self.tplot_result = None

        # Variables
        self.v_mass = tk.StringVar(value="0.1")
        self.v_ads_gas = tk.StringVar(value="N2")
        self.v_range_auto = tk.BooleanVar(value=True)
        self.v_pmin = tk.StringVar(value="0.05")
        self.v_pmax = tk.StringVar(value="0.35")
        self.v_tab = tk.StringVar(value="BET")  # BET, BJH, t-plot, DR

        # Results
        self.rv: Dict[str, tk.StringVar] = {
            k: tk.StringVar(value="—") for k in
            ["S", "Vm", "C", "r2", "Vp", "dp", "S_ext", "V_mic", "t_r2", "DR_V0", "DR_E0"]}

        # Plot
        self.fig = None
        self.ax_iso = None
        self.ax_bet = None
        self.canvas = None

        self._build_content_ui()

    def _sample_has_data(self, s):
        """Check for isotherm data (relative pressure + volume)."""
        return (self._get_column(s, "Relative_Pressure", "p/p0", "pressure") is not None and
                self._get_column(s, "Volume_Adsorbed_cc_g", "volume", "v_ads") is not None)

    def _manual_import(self):
        path = filedialog.askopenfilename(
            title="Load Isotherm CSV",
            filetypes=[("CSV", "*.csv"), ("Text", "*.txt"), ("All files", "*.*")])
        if not path:
            return

        self.status_label.config(text="🔄 Loading isotherm...")

        def worker():
            try:
                p, v = BETAnalyzer.load_csv(path)
                def done():
                    self.p_rel = p
                    self.v_ads = v
                    self.manual_label.config(text=f"✓ {Path(path).name}")
                    self._plot_isotherm()
                    self.uncertainty_button.config(state=tk.NORMAL)
                    self.status_label.config(text=f"Loaded {len(p)} points")
                    self.log_action("Loaded isotherm", {"path": path, "points": len(p)})
                    self._calculate_bet()
                self.ui_queue.schedule(done)
            except Exception as e:
                self.ui_queue.schedule(lambda e=e: messagebox.showerror("Error", str(e)))
        threading.Thread(target=worker, daemon=True).start()

    def _load_isotherm_data(self, idx):
        s = self.samples[idx]
        if self._has_col(s, "Relative_Pressure", "Volume_Adsorbed_cc_g"):
            try:
                p = self._parse_col(self._get_col(s, "Relative_Pressure"), "Relative_Pressure")
                v = self._parse_col(self._get_col(s, "Volume_Adsorbed_cc_g"), "Volume_Adsorbed_cc_g")
                if len(p) != len(v):
                    raise ValueError(f"Length mismatch: P/P₀={len(p)}, V_ads={len(v)}")
                if len(p) < 4:
                    raise ValueError(f"Only {len(p)} points; need ≥4 for BET.")
                mask = (p > 0) & (p < 1) & (v > 0) & np.isfinite(p) & np.isfinite(v)
                if mask.sum() < 4:
                    raise ValueError(f"Only {mask.sum()} valid points (P/P₀∈(0,1), V>0).")
                self.p_rel = p[mask]
                self.v_ads = v[mask]
                self._plot_isotherm()
                self.uncertainty_button.config(state=tk.NORMAL)
                self.status_label.config(text=f"✅ Loaded {mask.sum()} pts")
                self.log_action("Loaded isotherm from table", {"points": mask.sum()})
                self.frame.after(100, self._calculate_bet)
            except Exception as e:
                self.status_label.config(text=f"❌ {e}")

    def _build_content_ui(self):
        pane = ttk.PanedWindow(self.content_frame, orient=tk.HORIZONTAL)
        pane.pack(fill=tk.BOTH, expand=True)

        left = tk.Frame(pane, bg="white", width=300)
        right = tk.Frame(pane, bg="white")
        pane.add(left, weight=1)
        pane.add(right, weight=3)

        tk.Label(left, text="🧪 POROSITY & SURFACE AREA",
                 font=("Arial", 9, "bold"), bg=C_LIGHT, fg=C_POROSITY).pack(fill=tk.X, pady=2)

        # Sample parameters
        sample_frame = tk.LabelFrame(left, text="Sample", bg="white")
        sample_frame.pack(fill=tk.X, padx=4, pady=3)

        mass_row = tk.Frame(sample_frame, bg="white")
        mass_row.pack(fill=tk.X, pady=2)
        tk.Label(mass_row, text="Mass (g):", width=10, anchor=tk.W,
                font=("Arial", 7), bg="white").pack(side=tk.LEFT)
        ttk.Entry(mass_row, textvariable=self.v_mass, width=10).pack(side=tk.LEFT)

        gas_row = tk.Frame(sample_frame, bg="white")
        gas_row.pack(fill=tk.X, pady=2)
        tk.Label(gas_row, text="Adsorbate:", width=10, anchor=tk.W,
                font=("Arial", 7), bg="white").pack(side=tk.LEFT)
        ttk.Combobox(gas_row, textvariable=self.v_ads_gas,
                    values=["N2", "Ar", "CO2"], state="readonly",
                    width=8).pack(side=tk.LEFT)

        # Analysis type selector
        tab_frame = tk.Frame(left, bg="white")
        tab_frame.pack(fill=tk.X, padx=4, pady=3)

        for tab in ["BET", "BJH", "t-plot", "DR"]:
            rb = tk.Radiobutton(tab_frame, text=tab, variable=self.v_tab, value=tab,
                               command=self._switch_analysis,
                               bg="white", font=("Arial", 8))
            rb.pack(side=tk.LEFT, padx=2)

        # BET controls
        self.bet_frame = tk.LabelFrame(left, text="BET Analysis", bg="white", fg=C_POROSITY)
        self.bet_frame.pack(fill=tk.X, padx=4, pady=3)

        range_frame = tk.Frame(self.bet_frame, bg="white")
        range_frame.pack(fill=tk.X, pady=2)

        ttk.Checkbutton(range_frame, text="Auto range (Rouquerol)",
                       variable=self.v_range_auto).pack(anchor=tk.W)

        manual_frame = tk.Frame(self.bet_frame, bg="white")
        manual_frame.pack(fill=tk.X, pady=2)

        tk.Label(manual_frame, text="P/P₀ min:", width=8, anchor=tk.W,
                font=("Arial", 7), bg="white").grid(row=0, column=0, sticky=tk.W)
        ttk.Entry(manual_frame, textvariable=self.v_pmin, width=8).grid(row=0, column=1, padx=2)

        tk.Label(manual_frame, text="P/P₀ max:", width=8, anchor=tk.W,
                font=("Arial", 7), bg="white").grid(row=1, column=0, sticky=tk.W)
        ttk.Entry(manual_frame, textvariable=self.v_pmax, width=8).grid(row=1, column=1, padx=2)

        ttk.Button(self.bet_frame, text="📊 Calculate BET",
                  command=self._calculate_bet).pack(fill=tk.X, pady=3)

        # BJH controls
        self.bjh_frame = tk.LabelFrame(left, text="BJH Pore Size", bg="white", fg=C_POROSITY)
        ttk.Button(self.bjh_frame, text="📊 Calculate BJH",
                  command=self._calculate_bjh).pack(fill=tk.X, pady=3)

        # t-plot controls
        self.tplot_frame = tk.LabelFrame(left, text="t-Plot Micropore", bg="white", fg=C_POROSITY)
        ttk.Button(self.tplot_frame, text="📊 Calculate t-plot",
                  command=self._calculate_tplot).pack(fill=tk.X, pady=3)

        # DR controls
        self.dr_frame = tk.LabelFrame(left, text="Dubinin-Radushkevich", bg="white", fg=C_POROSITY)
        ttk.Button(self.dr_frame, text="📊 Calculate DR",
                  command=self._calculate_dr).pack(fill=tk.X, pady=3)

        # Show BET frame by default
        self.bet_frame.pack(fill=tk.X, padx=4, pady=3)

        # Results frame
        res_frame = tk.LabelFrame(left, text="Results", bg="white")
        res_frame.pack(fill=tk.X, padx=4, pady=3)

        # BET results
        bet_res = tk.Frame(res_frame, bg="white")
        for lbl, key in [("BET area (m²/g):", "S"),
                         ("V_m (cm³/g):", "Vm"),
                         ("C constant:", "C"),
                         ("R²:", "r2")]:
            row = tk.Frame(bet_res, bg="white")
            row.pack(fill=tk.X)
            tk.Label(row, text=lbl, width=17, anchor=tk.W,
                    font=("Arial", 7), bg="white").pack(side=tk.LEFT)
            tk.Label(row, textvariable=self.rv[key],
                    font=("Arial", 7, "bold"), bg="white").pack(side=tk.LEFT)

        # BJH results
        bjh_res = tk.Frame(res_frame, bg="white")
        for lbl, key in [("Total V_p (cm³/g):", "Vp"),
                         ("Avg d_p (nm):", "dp")]:
            row = tk.Frame(bjh_res, bg="white")
            row.pack(fill=tk.X)
            tk.Label(row, text=lbl, width=17, anchor=tk.W,
                    font=("Arial", 7), bg="white").pack(side=tk.LEFT)
            tk.Label(row, textvariable=self.rv[key],
                    font=("Arial", 7, "bold"), bg="white").pack(side=tk.LEFT)

        # t-plot results
        tplot_res = tk.Frame(res_frame, bg="white")
        for lbl, key in [("S_ext (m²/g):", "S_ext"),
                         ("V_mic (cm³/g):", "V_mic"),
                         ("t-plot R²:", "t_r2")]:
            row = tk.Frame(tplot_res, bg="white")
            row.pack(fill=tk.X)
            tk.Label(row, text=lbl, width=17, anchor=tk.W,
                    font=("Arial", 7), bg="white").pack(side=tk.LEFT)
            tk.Label(row, textvariable=self.rv[key],
                    font=("Arial", 7, "bold"), bg="white").pack(side=tk.LEFT)

        # DR results
        dr_res = tk.Frame(res_frame, bg="white")
        for lbl, key in [("V_0 (cm³/g):", "DR_V0"),
                         ("E_0 (kJ/mol):", "DR_E0")]:
            row = tk.Frame(dr_res, bg="white")
            row.pack(fill=tk.X)
            tk.Label(row, text=lbl, width=17, anchor=tk.W,
                    font=("Arial", 7), bg="white").pack(side=tk.LEFT)
            tk.Label(row, textvariable=self.rv[key],
                    font=("Arial", 7, "bold"), bg="white").pack(side=tk.LEFT)

        bet_res.pack()
        bjh_res.pack()
        tplot_res.pack()
        dr_res.pack()

        if HAS_MPL:
            self.fig = Figure(figsize=(9, 5), facecolor="white")
            self.ax_iso = self.fig.add_subplot(121)
            self.ax_bet = self.fig.add_subplot(122)
            self.canvas = FigureCanvasTkAgg(self.fig, right)
            self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)
            NavigationToolbar2Tk(self.canvas, right).update()
            self._plot_placeholder()

    def _plot_placeholder(self):
        if not HAS_MPL:
            return
        self.ax_iso.clear()
        self.ax_bet.clear()
        self.ax_iso.set_xlabel("P/P₀")
        self.ax_iso.set_ylabel("V (cm³/g)")
        self.ax_bet.set_xlabel("P/P₀")
        self.ax_bet.set_ylabel("1/[V(P₀/P−1)]")
        self.canvas.draw()

    def _plot_isotherm(self):
        if not HAS_MPL or self.p_rel is None:
            return
        self.ax_iso.clear()
        self.ax_iso.plot(self.p_rel, self.v_ads, "o-", color=C_POROSITY, ms=4)
        self.ax_iso.set_xlabel("P/P₀")
        self.ax_iso.set_ylabel("V (cm³/g)")
        self.ax_iso.grid(True, alpha=0.3)
        self.canvas.draw()

    def _switch_analysis(self):
        tab = self.v_tab.get()
        self.bet_frame.pack_forget()
        self.bjh_frame.pack_forget()
        self.tplot_frame.pack_forget()
        self.dr_frame.pack_forget()
        if tab == "BET":
            self.bet_frame.pack(fill=tk.X, padx=4, pady=3)
        elif tab == "BJH":
            self.bjh_frame.pack(fill=tk.X, padx=4, pady=3)
        elif tab == "t-plot":
            self.tplot_frame.pack(fill=tk.X, padx=4, pady=3)
        elif tab == "DR":
            self.dr_frame.pack(fill=tk.X, padx=4, pady=3)

    def _calculate_bet(self):
        if self.p_rel is None:
            messagebox.showwarning("No Data", "Load isotherm first.")
            return

        self.status_label.config(text="🔄 Calculating BET...")

        def worker():
            try:
                mass = float(self.v_mass.get())
                if self.v_range_auto.get():
                    p_range = BETAnalyzer.rouquerol_range(self.p_rel, self.v_ads)
                    self.v_pmin.set(f"{p_range[0]:.3f}")
                    self.v_pmax.set(f"{p_range[1]:.3f}")
                else:
                    p_range = (float(self.v_pmin.get()), float(self.v_pmax.get()))

                bet = BETAnalyzer.bet_fit(self.p_rel, self.v_ads, p_range)
                S = BETAnalyzer.surface_area(bet["V_m"], mass, self.v_ads_gas.get())
                self.bet_result = bet

                def update():
                    self.rv["S"].set(f"{S:.2f}")
                    self.rv["Vm"].set(f"{bet['V_m']:.3f}")
                    self.rv["C"].set(f"{bet['C']:.1f}")
                    self.rv["r2"].set(f"{bet['r2']:.4f}")

                    x = bet["x_all"]
                    y = bet["y_all"]
                    self.ax_bet.clear()
                    self.ax_bet.plot(x, y, "o", color=C_POROSITY, ms=4, zorder=3)
                    p0, p1 = bet["p_range"]
                    self.ax_bet.axvspan(p0, p1, color=C_ACCENT2, alpha=0.15,
                                       label=f"BET range\n({p0:.2f}–{p1:.2f})")
                    xl = bet["x_fit"]
                    yl_fit = bet["slope"] * xl + bet["intercept"]
                    self.ax_bet.plot(xl, yl_fit, "-", color=C_WARN, lw=2, label="BET fit")
                    self.ax_bet.set_xlabel("P/P₀")
                    self.ax_bet.set_ylabel("1/[V(P₀/P−1)]")
                    self.ax_bet.legend(fontsize=7)
                    self.ax_bet.grid(True, alpha=0.3)
                    self.canvas.draw()

                    if bet.get("criteria_ok"):
                        self.status_label.config(text=f"✅ S_BET = {S:.2f} m²/g")
                    else:
                        self.status_label.config(text=f"⚠ S_BET = {S:.2f} m²/g — this range does not meet the IUPAC consistency criteria")
                    self.log_action("BET calculation", {"S": S, "C": bet['C']})
                    if self.project:
                        self.project.add_data('porosity', 'bet', {
                            'BET_surface_m2g': S,
                            'C_constant': bet['C'],
                            'V_m_cm3g': bet['V_m'],
                            'R2': bet['r2']
                        })
                self.ui_queue.schedule(update)
            except Exception as e:
                self.ui_queue.schedule(lambda e=e: messagebox.showerror("Error", str(e)))
        threading.Thread(target=worker, daemon=True).start()

    def _calculate_bjh(self):
        if self.p_rel is None:
            messagebox.showwarning("No Data", "Load isotherm first.")
            return

        self.status_label.config(text="🔄 Calculating BJH...")

        def worker():
            try:
                bjh = BETAnalyzer.bjh(self.p_rel, self.v_ads, self.v_ads_gas.get())
                self.bjh_result = bjh
                def update():
                    if bjh is None:
                        messagebox.showinfo("BJH", "Not enough data in P/P₀ > 0.35 range.")
                        return
                    self.rv["Vp"].set(f"{bjh['total_Vp']:.4f}")
                    self.rv["dp"].set(f"{bjh['avg_dp']:.2f}")
                    self.ax_bet.clear()
                    self.ax_bet.fill_between(bjh["rp"], bjh["dVdr"], alpha=0.5,
                                            color=C_ACCENT3, label="dV/dr")
                    self.ax_bet.set_xlabel("Pore radius (nm)")
                    self.ax_bet.set_ylabel("dV/dr (cm³/g/nm)")
                    self.ax_bet.set_title("BJH Pore Size Distribution")
                    self.ax_bet.grid(True, alpha=0.3)
                    self.ax_bet.legend(fontsize=7)
                    self.canvas.draw()
                    self.status_label.config(text=f"✅ BJH: V_p={bjh['total_Vp']:.4f} cm³/g")
                    self.log_action("BJH calculation", {"Vp": bjh['total_Vp'], "avg_dp": bjh['avg_dp']})
                    if self.project:
                        self.project.add_data('porosity', 'bjh', {
                            'total_pore_volume_cm3g': bjh['total_Vp'],
                            'avg_pore_diameter_nm': bjh['avg_dp']
                        })
                self.ui_queue.schedule(update)
            except Exception as e:
                self.ui_queue.schedule(lambda e=e: messagebox.showerror("Error", str(e)))
        threading.Thread(target=worker, daemon=True).start()

    def _calculate_tplot(self):
        if self.p_rel is None:
            messagebox.showwarning("No Data", "Load isotherm first.")
            return

        self.status_label.config(text="🔄 Calculating t-plot...")

        def worker():
            try:
                tp = BETAnalyzer.t_plot(self.p_rel, self.v_ads)
                self.tplot_result = tp
                def update():
                    if tp is None:
                        messagebox.showinfo("t-plot", "t-plot failed (insufficient data).")
                        return
                    self.rv["S_ext"].set(f"{tp['S_ext']:.2f}")
                    self.rv["V_mic"].set(f"{tp['V_mic']:.4f}")
                    self.rv["t_r2"].set(f"{tp['r2']:.4f}")
                    self.ax_bet.clear()
                    self.ax_bet.plot(tp["t"], tp["v_ads"], "o", color=C_POROSITY, ms=4, label="Data")
                    t_sm = np.linspace(tp["t_lin"].min(), tp["t_lin"].max(), 80)
                    self.ax_bet.plot(t_sm, tp["slope"] * t_sm + tp["intercept"], "--",
                                    color=C_WARN, lw=2, label="Linear fit")
                    self.ax_bet.set_xlabel("Statistical thickness t (Å)")
                    self.ax_bet.set_ylabel("V_ads (cm³/g)")
                    self.ax_bet.set_title("t-Plot (Harkins-Jura)")
                    self.ax_bet.grid(True, alpha=0.3)
                    self.ax_bet.legend(fontsize=7)
                    self.canvas.draw()
                    self.status_label.config(text=f"✅ t-plot: S_ext={tp['S_ext']:.2f} m²/g")
                    self.log_action("t-plot calculation", {"S_ext": tp['S_ext'], "V_mic": tp['V_mic']})
                    if self.project:
                        self.project.add_data('porosity', 'tplot', {
                            'external_surface_m2g': tp['S_ext'],
                            'micropore_volume_cm3g': tp['V_mic']
                        })
                self.ui_queue.schedule(update)
            except Exception as e:
                self.ui_queue.schedule(lambda e=e: messagebox.showerror("Error", str(e)))
        threading.Thread(target=worker, daemon=True).start()

    def _calculate_dr(self):
        if self.p_rel is None or self.v_ads is None:
            messagebox.showwarning("No Data", "Load isotherm first.")
            return

        self.status_label.config(text="🔄 Calculating DR...")

        def worker():
            try:
                p = np.asarray(self.p_rel)
                v = np.asarray(self.v_ads)
                mask = (p < 0.1) & (p > 1e-4) & (v > 0)
                if mask.sum() < 3:
                    self.ui_queue.schedule(lambda: messagebox.showinfo("DR", "Need more low-pressure points (P/P₀ < 0.1)"))
                    return
                x = np.log10(1.0 / (p[mask] + 1e-30))**2
                y = np.log10(v[mask] + 1e-30)
                slope, intercept, r_value, _, _ = linregress(x, y)
                V0 = 10**intercept * (34.7 / 22414.0)   # cm3(STP)/g -> cm3 liquid N2/g
                D = -slope
                R = 8.314
                T = 77.4
                E0 = R * T * np.sqrt(np.log(10) / (D + 1e-30)) / 1000   # from ln V = ln V0 - (RT/E)^2 ln^2(P0/P)
                def update():
                    self.rv["DR_V0"].set(f"{V0:.4f}")
                    self.rv["DR_E0"].set(f"{E0:.2f}")
                    self.ax_bet.clear()
                    self.ax_bet.plot(x, y, "o", color=C_POROSITY, ms=4)
                    x_fit = np.linspace(min(x), max(x), 50)
                    y_fit = intercept + slope * x_fit
                    self.ax_bet.plot(x_fit, y_fit, "-", color=C_WARN, lw=2)
                    self.ax_bet.set_xlabel("[log(P₀/P)]²")
                    self.ax_bet.set_ylabel("log V (cm³/g)")
                    self.ax_bet.set_title(f"DR Plot (R² = {r_value**2:.4f})")
                    self.ax_bet.grid(True, alpha=0.3)
                    self.canvas.draw()
                    self.status_label.config(text=f"✅ DR: V0={V0:.4f} cm³/g, E0={E0:.2f} kJ/mol")
                    self.log_action("DR calculation", {"V0": V0, "E0": E0})
                    if self.project:
                        self.project.add_data('porosity', 'dr', {
                            'micropore_volume_cm3g': V0,
                            'characteristic_energy_kJmol': E0
                        })
                self.ui_queue.schedule(update)
            except Exception as e:
                self.ui_queue.schedule(lambda e=e: messagebox.showerror("Error", str(e)))
        threading.Thread(target=worker, daemon=True).start()

    def _on_uncertainty(self):
        if self.bet_result is None:
            messagebox.showinfo("Uncertainty", "Run BET analysis first.")
            return
        bet = self.bet_result
        n = len(bet["x_fit"])
        if n > 2:
            y_fit = bet["slope"] * bet["x_fit"] + bet["intercept"]
            resid = bet["y_fit"] - y_fit
            s2 = np.sum(resid**2) / (n - 2)
            Sxx = np.sum((bet["x_fit"] - np.mean(bet["x_fit"]))**2)
            se_slope = np.sqrt(s2 / Sxx)
            se_intercept = np.sqrt(s2 * (1/n + np.mean(bet["x_fit"])**2 / Sxx))
            Vm = bet["V_m"]
            C = bet["C"]
            denom = (bet["slope"] + bet["intercept"])**2
            se_Vm = Vm**2 * np.sqrt(se_slope**2 + se_intercept**2) if denom > 0 else 0
            se_C = C * np.sqrt((se_slope/bet["slope"])**2 + (se_intercept/bet["intercept"])**2) if bet["slope"] > 0 and bet["intercept"] > 0 else 0
            msg = (f"BET linear regression standard errors:\n\n"
                   f"Slope: {bet['slope']:.4f} ± {se_slope:.4f}\n"
                   f"Intercept: {bet['intercept']:.4f} ± {se_intercept:.4f}\n\n"
                   f"Propagated:\n"
                   f"V_m: {Vm:.4f} ± {se_Vm:.4f} cm³/g\n"
                   f"C: {C:.1f} ± {se_C:.1f}")
            messagebox.showinfo("Uncertainty", msg)
        else:
            messagebox.showinfo("Uncertainty", "Insufficient points for error analysis.")


# ══════════════════════════════════════════════════════════════════
# TAB 5: 📊 PARTICLE ANALYSIS (Complete with Zeta calculation)
# ══════════════════════════════════════════════════════════════════

class ParticleTab(AnalysisTab):
    """DLS Particle Size, PDI, CONTIN analysis, Zeta potential."""

    def __init__(self, parent, app, ui_queue):
        super().__init__(parent, app, ui_queue, "📊 Particle Analysis", "particle")

        self.data_mode = "dist"          # "acf" or "dist"
        self.tau = None
        self.g2 = None
        self.sizes = None
        self.intensities = None
        self.contin_result = None
        self.cumulants_result = None

        # Instrument parameters
        self.v_lam = tk.StringVar(value="633")
        self.v_angle = tk.StringVar(value="173")
        self.v_n = tk.StringVar(value="1.333")
        self.v_eta = tk.StringVar(value="0.001")
        self.v_T = tk.StringVar(value="298")
        self.v_beta = tk.StringVar(value="0.9")

        # Zeta potential calculation parameters
        self.v_mobility = tk.StringVar(value="")          # µm·cm/V·s
        self.v_dielectric = tk.StringVar(value="78.5")    # relative permittivity (water at 25°C)
        self.v_viscosity = tk.StringVar(value="0.89")     # mPa·s (water at 25°C)
        self.v_model_zeta = tk.StringVar(value="Smoluchowski")
        self.v_ka = tk.StringVar(value="10")              # κa for Henry model

        # Results
        self.rv: Dict[str, tk.StringVar] = {
            k: tk.StringVar(value="—") for k in
            ["Zavg", "PDI", "peak1", "D10", "D50", "D90", "alpha", "zeta"]
        }

        # Plot
        self.fig = None
        self.ax = None
        self.canvas = None

        self._build_content_ui()

    # ------------------------------------------------------------------
    # Data loading (flexible column matching)
    # ------------------------------------------------------------------
    def _load_sample_data(self, idx):
        s = self.samples[idx]

        # 1. Size distribution data
        sizes = self._get_column(s, "Size_nm", "diameter", "size", "d")
        ints  = self._get_column(s, "Intensity_pct", "intensity", "percentage", "I")
        if sizes is not None and ints is not None:
            if len(sizes) != len(ints):
                self.status_label.config(text="⚠️ Size/Intensity length mismatch")
                return
            # Filter out invalid points
            mask = (ints > 0) & np.isfinite(ints)
            if mask.sum() < 2:
                self.status_label.config(text="⚠️ Not enough valid intensity points")
                return
            self.sizes = sizes[mask]
            self.intensities = ints[mask] / ints[mask].sum() * 100   # renormalize
            self.data_mode = "dist"
            self._plot_dist()
            self.status_label.config(text=f"✅ Distribution: {len(self.sizes)} points")
            self.log_action("Loaded DLS distribution", {"points": len(self.sizes)})
            self.uncertainty_button.config(state=tk.NORMAL)
            self.frame.after(100, self._basic_stats)
            return

        # 2. Correlation function data
        tau = self._get_column(s, "Correlation_Time_us", "tau", "time", "delay")
        g2  = self._get_column(s, "Correlation_G2", "g2", "corr", "acf")
        if tau is not None and g2 is not None:
            if len(tau) != len(g2):
                self.status_label.config(text="⚠️ Tau/G2 length mismatch")
                return
            self.tau = tau
            self.g2 = g2
            self.data_mode = "acf"
            self._plot_acf()
            self.status_label.config(text=f"✅ Correlation: {len(tau)} points")
            self.log_action("Loaded ACF", {"points": len(tau)})
            self.uncertainty_button.config(state=tk.NORMAL)
            # Optionally run cumulants automatically
            # self.frame.after(100, self._cumulants_analysis)
            return

        # 3. Zeta value alone (if present)
        zeta_val = self._get_column(s, "Zeta_mV", "zeta", "ζ")
        if zeta_val is not None:
            # Take first element if array
            if hasattr(zeta_val, '__len__') and len(zeta_val) > 0:
                self.rv["zeta"].set(f"{zeta_val[0]:.2f}")
            else:
                self.rv["zeta"].set(f"{zeta_val:.2f}")
            self.status_label.config(text="✅ Zeta value loaded")
            self.log_action("Loaded zeta value", {"value": self.rv["zeta"].get()})
            self.uncertainty_button.config(state=tk.NORMAL)
            return

        self.status_label.config(text="No compatible particle data")

    def _sample_has_data(self, s):
        """Check for DLS distribution, correlation, or zeta data."""
        return (self._get_column(s, "Size_nm", "diameter", "size", "d") is not None or
                self._get_column(s, "Correlation_Time_us", "tau", "time", "delay") is not None or
                self._get_column(s, "Zeta_mV", "zeta", "ζ") is not None)

    def _manual_import(self):
        path = filedialog.askopenfilename(
            title="Load DLS Data",
            filetypes=[("CSV", "*.csv"), ("Text", "*.txt"), ("All files", "*.*")])
        if not path:
            return

        self.status_label.config(text="🔄 Loading DLS...")

        def worker():
            try:
                d = DLSAnalyzer.load_csv(path)
                def done():
                    if d["mode"] == "acf":
                        self.data_mode = "acf"
                        self.tau = d["tau"]
                        self.g2 = d["g2"]
                        self.manual_label.config(text=f"✓ ACF: {Path(path).name}")
                        self._plot_acf()
                        self._cumulants_analysis()
                    else:
                        self.data_mode = "dist"
                        self.sizes = d["size"]
                        self.intensities = d["intensity"]
                        self.manual_label.config(text=f"✓ Dist: {Path(path).name}")
                        self._plot_dist()
                        self._basic_stats()
                    self.uncertainty_button.config(state=tk.NORMAL)
                    self.status_label.config(text="✅ Loaded")
                    self.log_action("Loaded DLS data", {"mode": d["mode"], "path": path})
                self.ui_queue.schedule(done)
            except Exception as e:
                self.ui_queue.schedule(lambda e=e: messagebox.showerror("Error", str(e)))
        threading.Thread(target=worker, daemon=True).start()

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------
    def _build_content_ui(self):
        pane = ttk.PanedWindow(self.content_frame, orient=tk.HORIZONTAL)
        pane.pack(fill=tk.BOTH, expand=True)

        left = tk.Frame(pane, bg="white", width=340)
        right = tk.Frame(pane, bg="white")
        pane.add(left, weight=1)
        pane.add(right, weight=3)

        tk.Label(left, text="📊 PARTICLE ANALYSIS",
                 font=("Arial", 9, "bold"), bg=C_LIGHT, fg=C_PARTICLE).pack(fill=tk.X, pady=2)

        # ---- Instrument Parameters ----
        inst_frame = tk.LabelFrame(left, text="Instrument Parameters", bg="white")
        inst_frame.pack(fill=tk.X, padx=4, pady=3)

        params = [
            ("λ (nm):", self.v_lam),
            ("θ (°):", self.v_angle),
            ("n medium:", self.v_n),
            ("η (Pa·s):", self.v_eta),
            ("T (K):", self.v_T),
            ("β:", self.v_beta)
        ]
        for lbl, var in params:
            row = tk.Frame(inst_frame, bg="white")
            row.pack(fill=tk.X, pady=1)
            tk.Label(row, text=lbl, width=12, anchor=tk.W,
                     font=("Arial", 7), bg="white").pack(side=tk.LEFT)
            ttk.Entry(row, textvariable=var, width=10).pack(side=tk.LEFT)

        # ---- Analysis Buttons ----
        btn_frame = tk.LabelFrame(left, text="Analysis", bg="white")
        btn_frame.pack(fill=tk.X, padx=4, pady=3)

        ttk.Button(btn_frame, text="📊 Cumulants (Z-avg + PDI)",
                   command=self._cumulants_analysis).pack(fill=tk.X, pady=2)
        ttk.Button(btn_frame, text="🔬 CONTIN ILT",
                   command=self._contin_analysis).pack(fill=tk.X, pady=2)
        ttk.Button(btn_frame, text="📈 Basic Statistics",
                   command=self._basic_stats).pack(fill=tk.X, pady=2)

        # ---- Zeta Potential Frame ----
        zeta_frame = tk.LabelFrame(left, text="Zeta Potential", bg="white", fg=C_PARTICLE)
        zeta_frame.pack(fill=tk.X, padx=4, pady=3)

        # Mobility input
        row1 = tk.Frame(zeta_frame, bg="white")
        row1.pack(fill=tk.X, pady=2)
        tk.Label(row1, text="Mobility (µm·cm/V·s):", width=18, anchor=tk.W,
                 font=("Arial", 7), bg="white").pack(side=tk.LEFT)
        ttk.Entry(row1, textvariable=self.v_mobility, width=10).pack(side=tk.LEFT, padx=2)

        # Dielectric constant & viscosity
        row2 = tk.Frame(zeta_frame, bg="white")
        row2.pack(fill=tk.X, pady=2)
        tk.Label(row2, text="Dielectric ε:", width=10, anchor=tk.W,
                 font=("Arial", 7), bg="white").pack(side=tk.LEFT)
        ttk.Entry(row2, textvariable=self.v_dielectric, width=8).pack(side=tk.LEFT, padx=2)
        tk.Label(row2, text="Viscosity (mPa·s):", width=14, anchor=tk.W,
                 font=("Arial", 7), bg="white").pack(side=tk.LEFT)
        ttk.Entry(row2, textvariable=self.v_viscosity, width=8).pack(side=tk.LEFT, padx=2)

        # Model selector and κa entry
        row3 = tk.Frame(zeta_frame, bg="white")
        row3.pack(fill=tk.X, pady=2)
        tk.Label(row3, text="Model:", width=6, anchor=tk.W,
                 font=("Arial", 7), bg="white").pack(side=tk.LEFT)
        model_combo = ttk.Combobox(row3, textvariable=self.v_model_zeta,
                                   values=["Smoluchowski", "Hückel", "Henry"],
                                   state="readonly", width=12)
        model_combo.pack(side=tk.LEFT, padx=2)
        model_combo.bind("<<ComboboxSelected>>", self._toggle_ka_entry)

        tk.Label(row3, text="κa:", width=4, anchor=tk.W,
                 font=("Arial", 7), bg="white").pack(side=tk.LEFT, padx=(10,0))
        self.ka_entry = ttk.Entry(row3, textvariable=self.v_ka, width=6, state='disabled')
        self.ka_entry.pack(side=tk.LEFT, padx=2)

        # Calculate button
        ttk.Button(zeta_frame, text="⚡ Calculate Zeta",
                   command=self._calculate_zeta).pack(fill=tk.X, pady=3)

        # ---- Results Frame ----
        res_frame = tk.LabelFrame(left, text="Results", bg="white")
        res_frame.pack(fill=tk.BOTH, expand=True, padx=4, pady=3)

        results = [
            ("Z-avg (nm):", "Zavg"),
            ("PDI:", "PDI"),
            ("Peak 1 (nm):", "peak1"),
            ("D10 (nm):", "D10"),
            ("D50 (nm):", "D50"),
            ("D90 (nm):", "D90"),
            ("CONTIN α:", "alpha"),
            ("Zeta (mV):", "zeta")
        ]

        for lbl, key in results:
            row = tk.Frame(res_frame, bg="white")
            row.pack(fill=tk.X)
            tk.Label(row, text=lbl, width=15, anchor=tk.W,
                     font=("Arial", 7), bg="white").pack(side=tk.LEFT)
            tk.Label(row, textvariable=self.rv[key],
                     font=("Arial", 7, "bold"), bg="white").pack(side=tk.LEFT)

        # ---- Plot area ----
        if HAS_MPL:
            self.fig = Figure(figsize=(8, 5), facecolor="white")
            self.ax = self.fig.add_subplot(111)
            self.canvas = FigureCanvasTkAgg(self.fig, right)
            self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)
            NavigationToolbar2Tk(self.canvas, right).update()
            self._plot_placeholder()

    # ------------------------------------------------------------------
    # Plotting helpers
    # ------------------------------------------------------------------
    def _plot_placeholder(self):
        if not HAS_MPL:
            return
        self.ax.clear()
        self.ax.text(0.5, 0.5, "Load DLS data", ha="center", va="center",
                     transform=self.ax.transAxes, color="#aaa")
        self.ax.set_xlabel("Diameter (nm)")
        self.ax.set_ylabel("Intensity")
        self.canvas.draw()

    def _plot_dist(self):
        if not HAS_MPL or self.sizes is None:
            return
        self.ax.clear()
        self.ax.semilogx(self.sizes, self.intensities, "-", color=C_PARTICLE, lw=2)
        self.ax.set_xlabel("Diameter (nm)")
        self.ax.set_ylabel("Intensity (%)")
        self.ax.grid(True, alpha=0.3)
        self.canvas.draw()

    def _plot_acf(self):
        if not HAS_MPL or self.tau is None:
            return
        self.ax.clear()
        self.ax.semilogx(self.tau * 1e6, self.g2, "o", color=C_PARTICLE, ms=4)
        self.ax.set_xlabel("τ (µs)")
        self.ax.set_ylabel("g₂(τ)")
        self.ax.grid(True, alpha=0.3)
        self.canvas.draw()

    # ------------------------------------------------------------------
    # Core analysis methods
    # ------------------------------------------------------------------
    def _basic_stats(self):
        if self.sizes is None:
            messagebox.showwarning("No Data", "Load size distribution first.")
            return
        w = self.intensities / (np.sum(self.intensities) + 1e-30)
        Zavg = float(np.sum(w * self.sizes))
        cs = np.cumsum(w)
        sizes_s = self.sizes[np.argsort(self.sizes)]
        cs_s = np.cumsum(w[np.argsort(self.sizes)])
        D10 = float(np.interp(0.10, cs_s, sizes_s))
        D50 = float(np.interp(0.50, cs_s, sizes_s))
        D90 = float(np.interp(0.90, cs_s, sizes_s))

        # Peak detection
        if HAS_SCIPY:
            peaks, _ = find_peaks(self.intensities, height=0.02 * self.intensities.max())
            pk1 = float(self.sizes[peaks[0]]) if len(peaks) else Zavg
        else:
            pk1 = Zavg

        variance = np.sum(w * (self.sizes - Zavg)**2)
        PDI = variance / (Zavg**2 + 1e-30)
        PDI = min(PDI, 1.0)

        self.rv["Zavg"].set(f"{Zavg:.1f}")
        self.rv["PDI"].set(f"{PDI:.3f}")
        self.rv["peak1"].set(f"{pk1:.1f}")
        self.rv["D10"].set(f"{D10:.1f}")
        self.rv["D50"].set(f"{D50:.1f}")
        self.rv["D90"].set(f"{D90:.1f}")

        self.status_label.config(text=f"✅ D50={D50:.1f} nm, PDI={PDI:.3f}")
        self.log_action("Distribution statistics", {"Zavg": Zavg, "PDI": PDI})
        if self.project:
            self.project.add_data('particle', 'dls_stats', {
                'Zavg_nm': Zavg,
                'PDI': PDI,
                'D10_nm': D10,
                'D50_nm': D50,
                'D90_nm': D90
            })

    def _cumulants_analysis(self):
        if self.data_mode != "acf" or self.tau is None:
            messagebox.showwarning("Mode", "Load an ACF file first.")
            return
        self.status_label.config(text="🔄 Cumulants fit...")

        def worker():
            try:
                beta = float(self.v_beta.get())
                result = DLSAnalyzer.cumulants(self.tau, self.g2, beta=beta)
                if result is None:
                    self.ui_queue.schedule(lambda: messagebox.showerror("Error", "Cumulants fit failed"))
                    return
                self.cumulants_result = result
                lam = float(self.v_lam.get())
                n = float(self.v_n.get())
                angle = float(self.v_angle.get())
                eta = float(self.v_eta.get())
                T = float(self.v_T.get())
                q = DLSAnalyzer.q_vector(lam, n, angle)
                d = DLSAnalyzer.gamma_to_diameter(result["Gamma"], q, eta, T)
                def update():
                    self.rv["Zavg"].set(f"{d:.1f}")
                    self.rv["PDI"].set(f"{result['PDI']:.3f}")
                    self._plot_acf()
                    tau_sm = np.linspace(self.tau.min(), self.tau.max(), 300)
                    g1_fit = np.exp(-result["Gamma"] * tau_sm + 0.5 * result["mu2"] * tau_sm**2)
                    g2_fit = 1 + beta * g1_fit**2
                    self.ax.semilogx(tau_sm * 1e6, g2_fit, "--", color=C_WARN, lw=2, label="Cumulants fit")
                    self.ax.legend(fontsize=7)
                    self.canvas.draw()
                    self.status_label.config(text=f"✅ Z-avg={d:.1f} nm, PDI={result['PDI']:.3f}")
                    self.log_action("Cumulants analysis", {"Zavg": d, "PDI": result["PDI"]})
                    if self.project:
                        self.project.add_data('particle', 'dls_cumulants', {
                            'Zavg_nm': d,
                            'PDI': result["PDI"]
                        })
                self.ui_queue.schedule(update)
            except Exception as e:
                self.ui_queue.schedule(lambda e=e: messagebox.showerror("Error", str(e)))
        threading.Thread(target=worker, daemon=True).start()

    def _contin_analysis(self):
        if self.data_mode != "acf" or self.tau is None:
            messagebox.showwarning("Mode", "Load an ACF file first.")
            return
        if not HAS_SCIPY:
            messagebox.showerror("Error", "CONTIN requires SciPy")
            return
        self.status_label.config(text="🔄 CONTIN ILT (L-curve)...")

        def worker():
            try:
                beta = float(self.v_beta.get())
                g1 = np.sqrt(np.clip((self.g2 - 1.0) / (beta + 1e-12), 1e-12, 1.0))
                res = DLSAnalyzer.contin_ilt(self.tau, g1)
                if res is None:
                    self.ui_queue.schedule(lambda: messagebox.showerror("Error", "CONTIN failed"))
                    return
                self.contin_result = res
                lam = float(self.v_lam.get())
                n = float(self.v_n.get())
                angle = float(self.v_angle.get())
                eta = float(self.v_eta.get())
                T = float(self.v_T.get())
                q = DLSAnalyzer.q_vector(lam, n, angle)
                d, G = DLSAnalyzer.stokes_einstein_d(res["Gamma"], res["G"], q, eta, T)
                G_norm = G / (G.sum() + 1e-30)
                Zavg = float(np.sum(G_norm * d))
                var_zavg = float(np.sum(G_norm * (d - Zavg)**2))
                PDI = var_zavg / (Zavg**2 + 1e-30)
                def update():
                    self.rv["Zavg"].set(f"{Zavg:.1f}")
                    self.rv["PDI"].set(f"{PDI:.3f}")
                    self.rv["alpha"].set(f"{res['alpha']:.2e}")
                    self.ax.clear()
                    self.ax.fill_between(d, G, alpha=0.6, color=C_PARTICLE, label="CONTIN G(d)")
                    self.ax.set_xscale("log")
                    self.ax.set_xlabel("Diameter (nm)")
                    self.ax.set_ylabel("G(d) (a.u.)")
                    self.ax.set_title(f"CONTIN ILT (α={res['alpha']:.2e})")
                    self.ax.legend(fontsize=7)
                    self.ax.grid(True, alpha=0.3)
                    self.canvas.draw()
                    self.status_label.config(text=f"✅ CONTIN: Z-avg={Zavg:.1f} nm")
                    self.log_action("CONTIN analysis", {"Zavg": Zavg, "PDI": PDI, "alpha": res["alpha"]})
                    if self.project:
                        self.project.add_data('particle', 'dls_contin', {
                            'Zavg_nm': Zavg,
                            'PDI': PDI,
                            'alpha': res["alpha"]
                        })
                self.ui_queue.schedule(update)
            except Exception as e:
                self.ui_queue.schedule(lambda e=e: messagebox.showerror("Error", str(e)))
        threading.Thread(target=worker, daemon=True).start()

    # ------------------------------------------------------------------
    # Zeta potential calculation
    # ------------------------------------------------------------------
    def _toggle_ka_entry(self, event=None):
        """Enable/disable κa entry based on selected model."""
        if self.v_model_zeta.get() == "Henry":
            self.ka_entry.config(state='normal')
        else:
            self.ka_entry.config(state='disabled')

    def _calculate_zeta(self):
        """
        Calculate zeta potential from electrophoretic mobility using
        Smoluchowski, Hückel, or Henry approximations.
        """
        # If the sample already has a zeta value and no mobility entered, show that value
        if self.samples and self.selected_sample_idx is not None:
            s = self.samples[self.selected_sample_idx]
            zeta_sample = self._get_column(s, "Zeta_mV", "zeta", "ζ")
            if zeta_sample is not None and self.v_mobility.get().strip() == "":
                # Take first element if array
                if hasattr(zeta_sample, '__len__') and len(zeta_sample) > 0:
                    val = zeta_sample[0]
                else:
                    val = zeta_sample
                self.rv["zeta"].set(f"{val:.2f}")
                self.status_label.config(text="✅ Zeta potential loaded from sample")
                self.log_action("Zeta potential", {"value": val, "source": "sample"})
                return

        # Get mobility from user input (µm·cm/V·s)
        try:
            Ue = float(self.v_mobility.get())
        except ValueError:
            messagebox.showerror("Input Error",
                "Please enter a numeric electrophoretic mobility in µm·cm/(V·s).\n"
                "If you only have a pre‑computed zeta value, use the column Zeta_mV.")
            return

        # Constants
        epsilon0 = 8.854e-12          # F/m (vacuum permittivity)
        conversion = 1e-8              # µm·cm/V·s → m²/V·s

        try:
            dielectric = float(self.v_dielectric.get())   # relative permittivity
            viscosity = float(self.v_viscosity.get())    # in mPa·s
        except ValueError:
            messagebox.showerror("Input Error", "Dielectric constant and viscosity must be numbers.")
            return

        # Convert viscosity to Pa·s
        eta = viscosity * 1e-3          # mPa·s → Pa·s

        # Model selection
        model = self.v_model_zeta.get()
        ka = None
        if model == "Henry":
            try:
                ka = float(self.v_ka.get())
            except ValueError:
                messagebox.showerror("Input Error", "Please enter a numeric κa value for the Henry model.")
                return

        # Henry's function f(κa) approximation (Ohshima, 1994)
        def henry_factor(ka_val):
            # Valid for 1 < κa < ∞
            return 1.5 - 0.5 * np.exp(-ka_val / 2.0)

        if model == "Smoluchowski":
            f = 1.5
        elif model == "Hückel":
            f = 1.0
        else:  # Henry
            f = henry_factor(ka)

        # Zeta potential in volts
        Ue_si = Ue * conversion                # m²/V·s
        zeta_V = (eta * Ue_si) / (dielectric * epsilon0 * f)

        # Convert to millivolts
        zeta_mV = zeta_V * 1000.0

        # Display result
        self.rv["zeta"].set(f"{zeta_mV:.2f}")
        self.status_label.config(text=f"✅ Zeta = {zeta_mV:.2f} mV ({model} model)")
        self.log_action("Zeta potential calculated",
                        {"mobility": Ue, "model": model, "zeta_mV": zeta_mV})

        if self.project:
            self.project.add_data('particle', 'zeta', {
                'value_mV': zeta_mV,
                'model': model,
                'mobility_umcmVs': Ue
            })

    # ------------------------------------------------------------------
    # Uncertainty (placeholder)
    # ------------------------------------------------------------------
    def _on_uncertainty(self):
        if not self.cumulants_result:
            messagebox.showinfo("Uncertainty", "Run the cumulants fit first.")
            return
        res = self.cumulants_result
        if "Gamma_err" not in res:
            messagebox.showinfo("Uncertainty",
                                "Too few points in the fitted range to estimate the fit covariance "
                                "(need at least 5 points).")
            return
        rel = res["Gamma_err"] / abs(res["Gamma"]) if res["Gamma"] else float("nan")
        msg = (f"Cumulants fit (2nd order), standard errors from the least-squares covariance:\n\n"
               f"Gamma = {res['Gamma']:.4e} ± {res['Gamma_err']:.2e} s⁻¹  ({rel * 100:.1f} %)\n"
               f"mu2 = {res['mu2']:.4e} ± {res['mu2_err']:.2e}\n")
        if "PDI_err" in res:
            msg += f"PDI = {res['PDI']:.3f} ± {res['PDI_err']:.3f}\n"
        msg += (f"\nThe hydrodynamic diameter scales as 1/Gamma, so its relative uncertainty from the fit "
                f"is the same {rel * 100:.1f} %. Instrument and model (beta, viscosity, temperature) "
                f"uncertainties are not included.")
        messagebox.showinfo("Uncertainty", msg)


# ══════════════════════════════════════════════════════════════════
# TAB 6: 🌡️ THERMAL PROPERTIES (Complete)
# ══════════════════════════════════════════════════════════════════

class ThermalTab(AnalysisTab):
    """Thermal conductivity, diffusivity, DSC/TGA analysis."""

    def __init__(self, parent, app, ui_queue):
        super().__init__(parent, app, ui_queue, "🌡️ Thermal Properties", "thermal")

        # Data
        self.temperature = None
        self.heat_flow = None
        self.weight = None
        self.time = None
        self.signal = None

        self.test_mode = tk.StringVar(value="DSC")

        # Results
        self.rv: Dict[str, tk.StringVar] = {
            k: tk.StringVar(value="—") for k in
            ["Tg", "Tm", "Tc", "enthalpy", "T_decomp", "residue",
             "k_WmK", "alpha_mm2s", "Cp_JgK"]}

        # Plot
        self.fig = None
        self.ax = None
        self.canvas = None

        self._build_content_ui()

    def _load_sample_data(self, idx):
        s = self.samples[idx]

        # Helper to safely convert a scalar/0‑d array to float
        def _to_scalar(val):
            if val is None:
                return None
            if np.isscalar(val) or (isinstance(val, np.ndarray) and val.ndim == 0):
                return float(val)
            # It's a 1‑D+ array – take the mean
            return float(np.mean(val))

        # Full DSC sweep
        temp = self._get_column(s, "Temperature_C", "temp", "temperature", "T")
        hf = self._get_column(s, "Heat_Flow_mW", "heat flow", "dsc", "HF")
        if temp is not None and hf is not None:
            self.temperature = temp
            self.heat_flow = hf
            self.test_mode.set("DSC")
            self._plot_data()
            self.status_label.config(text="✅ DSC data loaded")
            self.log_action("Loaded DSC", {"points": len(temp)})
            if self.project:
                self.project.add_data('thermal', 'dsc_raw', {'T': temp.tolist(), 'HF': hf.tolist()})
            self.uncertainty_button.config(state=tk.NORMAL)
            return

        # Full TGA sweep
        wt = self._get_column(s, "Weight_pct", "weight", "mass", "TGA")
        if temp is not None and wt is not None:
            self.temperature = temp
            self.weight = wt
            self.test_mode.set("TGA")
            self._plot_data()
            self.status_label.config(text="✅ TGA data loaded")
            self.log_action("Loaded TGA", {"points": len(temp)})
            if self.project:
                self.project.add_data('thermal', 'tga_raw', {'T': temp.tolist(), 'wt': wt.tolist()})
            self.uncertainty_button.config(state=tk.NORMAL)
            return

        # Summary values (conductivity, diffusivity, Cp)
        k = self._get_column(s, "k_RT_W_mK", "conductivity", "k", "thermal cond")
        if k is not None:
            k_val = _to_scalar(k)
            self.rv["k_WmK"].set(f"{k_val:.3f}")
            self.signal = np.atleast_1d(k_val)  # ensure 1‑D for plotting
        alpha = self._get_column(s, "α_mm2_s", "diffusivity", "alpha")
        if alpha is not None:
            alpha_val = _to_scalar(alpha)
            self.rv["alpha_mm2s"].set(f"{alpha_val:.4f}")
        cp = self._get_column(s, "cp_J_gK", "specific heat", "Cp")
        if cp is not None:
            cp_val = _to_scalar(cp)
            self.rv["Cp_JgK"].set(f"{cp_val:.3f}")

        if any([k, alpha, cp]):
            self.status_label.config(text="✅ Thermal summary loaded")
            self.log_action("Loaded thermal summary", {})
            # Show placeholder plot
            if HAS_MPL:
                self.ax.clear()
                self.ax.text(0.5, 0.5, "Summary values only", ha="center", va="center",
                            transform=self.ax.transAxes, color="gray")
                self.ax.set_xlabel("Property")
                self.ax.set_ylabel("Value")
                self.canvas.draw()
            return

        self.status_label.config(text="No thermal data in this sample")

    def _sample_has_data(self, s):
        """Check for DSC, TGA, or summary thermal data."""
        # Full DSC or TGA sweep
        if self._get_column(s, "Temperature_C", "temp", "temperature", "T") is not None:
            if (self._get_column(s, "Heat_Flow_mW", "heat flow", "dsc", "HF") is not None or
                self._get_column(s, "Weight_pct", "weight", "mass", "TGA") is not None):
                return True
        # Summary values
        if (self._get_column(s, "k_RT_W_mK", "conductivity", "k") is not None or
            self._get_column(s, "α_mm2_s", "diffusivity", "alpha") is not None or
            self._get_column(s, "cp_J_gK", "specific heat", "Cp") is not None):
            return True
        return False

    def _manual_import(self):
        path = filedialog.askopenfilename(
            title="Load Thermal Data",
            filetypes=[("CSV", "*.csv"), ("Text", "*.txt"), ("All files", "*.*")])
        if not path:
            return
        try:
            df = pd.read_csv(path)
            cols = df.columns.tolist()
            temp_col = None
            for col in cols:
                if any(x in col.lower() for x in ["temp", "t/", "temperature"]):
                    temp_col = col
                    break
            if temp_col:
                self.temperature = df[temp_col].values.astype(float)
                for col in cols:
                    if col == temp_col:
                        continue
                    col_lower = col.lower()
                    if any(x in col_lower for x in ["heat", "dsc", "mw"]):
                        self.heat_flow = df[col].values.astype(float)
                    elif any(x in col_lower for x in ["weight", "mass", "tga", "%"]):
                        self.weight = df[col].values.astype(float)
                    elif any(x in col_lower for x in ["time", "t/s"]):
                        self.time = df[col].values.astype(float)
                    else:
                        self.signal = df[col].values.astype(float)
            else:
                self.temperature = df.iloc[:, 0].values.astype(float)
                self.heat_flow = df.iloc[:, 1].values.astype(float)
            self.manual_label.config(text=f"✓ {Path(path).name}")
            self._plot_data()
            self.uncertainty_button.config(state=tk.NORMAL)
            self.status_label.config(text=f"Loaded {len(self.temperature)} points")
            self.log_action("Loaded thermal data", {"path": path, "points": len(self.temperature)})
        except Exception as e:
            messagebox.showerror("Error", str(e))

    def _build_content_ui(self):
        pane = ttk.PanedWindow(self.content_frame, orient=tk.HORIZONTAL)
        pane.pack(fill=tk.BOTH, expand=True)

        left = tk.Frame(pane, bg="white", width=300)
        right = tk.Frame(pane, bg="white")
        pane.add(left, weight=1)
        pane.add(right, weight=3)

        tk.Label(left, text="🌡️ THERMAL PROPERTIES",
                 font=("Arial", 9, "bold"), bg=C_LIGHT, fg=C_THERMAL).pack(fill=tk.X, pady=2)

        # Mode selector
        mode_frame = tk.LabelFrame(left, text="Analysis Mode", bg="white")
        mode_frame.pack(fill=tk.X, padx=4, pady=3)

        mode_selector = tk.Frame(mode_frame, bg="white")
        mode_selector.pack(fill=tk.X, pady=2)

        for mode in ["DSC", "TGA", "Conductivity", "Diffusivity"]:
            rb = tk.Radiobutton(mode_selector, text=mode, variable=self.test_mode, value=mode,
                               command=self._switch_mode,
                               bg="white", font=("Arial", 8))
            rb.pack(anchor=tk.W)

        # DSC Controls
        self.dsc_frame = tk.LabelFrame(left, text="DSC Analysis", bg="white")
        self.dsc_frame.pack(fill=tk.X, padx=4, pady=3)

        ttk.Button(self.dsc_frame, text="🔍 Find Tg",
                  command=self._find_tg).pack(fill=tk.X, pady=2)
        ttk.Button(self.dsc_frame, text="🔍 Find Tm/Tc",
                  command=self._find_peaks).pack(fill=tk.X, pady=2)
        ttk.Button(self.dsc_frame, text="📊 Calculate Enthalpy",
                  command=self._calc_enthalpy).pack(fill=tk.X, pady=2)

        # TGA Controls
        self.tga_frame = tk.LabelFrame(left, text="TGA Analysis", bg="white")
        self.tga_frame.pack(fill=tk.X, padx=4, pady=3)

        ttk.Button(self.tga_frame, text="🔥 Find Decomposition",
                  command=self._find_decomposition).pack(fill=tk.X, pady=2)
        ttk.Button(self.tga_frame, text="📉 DTG Curve",
                  command=self._plot_dtg).pack(fill=tk.X, pady=2)

        # Conductivity Controls
        self.cond_frame = tk.LabelFrame(left, text="Thermal Conductivity", bg="white")
        self.cond_frame.pack(fill=tk.X, padx=4, pady=3)

        tk.Label(self.cond_frame, text="k = α · ρ · c\u209a  (from the α and Cp above)",
                font=("Arial", 7), bg="white").pack(anchor=tk.W)
        dens_row = tk.Frame(self.cond_frame, bg="white")
        dens_row.pack(fill=tk.X)
        tk.Label(dens_row, text="Density ρ (g/cm³):", font=("Arial", 7), bg="white").pack(side=tk.LEFT)
        self.density_var = tk.StringVar(value="")
        tk.Entry(dens_row, textvariable=self.density_var, width=8, font=("Arial", 8)).pack(side=tk.LEFT, padx=3)
        ttk.Button(self.cond_frame, text="🧮 Conductivity from α·ρ·Cp",
                  command=self._calc_conductivity).pack(fill=tk.X, pady=2)

        # Results frame
        res_frame = tk.LabelFrame(left, text="Results", bg="white")
        res_frame.pack(fill=tk.X, padx=4, pady=3)

        results = [
            ("Tg (°C):", "Tg"),
            ("Tm (°C):", "Tm"),
            ("Tc (°C):", "Tc"),
            ("ΔH (J/g):", "enthalpy"),
            ("T_decomp (°C):", "T_decomp"),
            ("Residue (%):", "residue"),
            ("k (W/m·K):", "k_WmK"),
            ("α (mm²/s):", "alpha_mm2s"),
            ("Cp (J/g·K):", "Cp_JgK")
        ]

        for lbl, key in results:
            row = tk.Frame(res_frame, bg="white")
            row.pack(fill=tk.X)
            tk.Label(row, text=lbl, width=15, anchor=tk.W,
                    font=("Arial", 7), bg="white").pack(side=tk.LEFT)
            tk.Label(row, textvariable=self.rv[key],
                    font=("Arial", 7, "bold"), bg="white").pack(side=tk.LEFT)

        if HAS_MPL:
            self.fig = Figure(figsize=(8, 5), facecolor="white")
            self.ax = self.fig.add_subplot(111)
            self.canvas = FigureCanvasTkAgg(self.fig, right)
            self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)
            NavigationToolbar2Tk(self.canvas, right).update()
            self._plot_placeholder()

    def _plot_placeholder(self):
        if not HAS_MPL:
            return
        self.ax.clear()
        self.ax.text(0.5, 0.5, "Load thermal data", ha="center", va="center",
                    transform=self.ax.transAxes, color="#aaa")
        self.ax.set_xlabel("Temperature (°C)")
        self.ax.set_ylabel("Signal")
        self.canvas.draw()

    def _switch_mode(self):
        self._plot_data()

    def _plot_data(self):
        if self.temperature is None or not HAS_MPL:
            return
        self.ax.clear()
        mode = self.test_mode.get()
        if mode == "DSC" and self.heat_flow is not None:
            self.ax.plot(self.temperature, self.heat_flow, "b-", lw=1.5)
            self.ax.set_ylabel("Heat Flow (mW)")
            self.ax.set_xlabel("Temperature (°C)")
            self.ax.set_title("DSC Curve")
            self.ax.grid(True, alpha=0.3)
        elif mode == "TGA" and self.weight is not None:
            self.ax.plot(self.temperature, self.weight, "r-", lw=1.5)
            self.ax.set_ylabel("Weight (%)")
            self.ax.set_xlabel("Temperature (°C)")
            self.ax.set_title("TGA Curve")
            self.ax.grid(True, alpha=0.3)
        elif mode == "Conductivity" and self.signal is not None:
            self.ax.plot(self.temperature, self.signal, "g-", lw=1.5)
            self.ax.set_ylabel("Thermal Conductivity (W/m·K)")
            self.ax.set_xlabel("Temperature (°C)")
            self.ax.set_title("Conductivity vs Temperature")
            self.ax.grid(True, alpha=0.3)
        elif self.heat_flow is not None:
            self.ax.plot(self.temperature, self.heat_flow, "b-", lw=1.5)
            self.ax.set_ylabel("Heat Flow (mW)")
            self.ax.set_xlabel("Temperature (°C)")
            self.ax.grid(True, alpha=0.3)
        elif self.weight is not None:
            self.ax.plot(self.temperature, self.weight, "r-", lw=1.5)
            self.ax.set_ylabel("Weight (%)")
            self.ax.set_xlabel("Temperature (°C)")
            self.ax.grid(True, alpha=0.3)
        self.canvas.draw()

    def _find_tg(self):
        if self.temperature is None or self.heat_flow is None:
            messagebox.showwarning("No Data", "Load DSC data first.")
            return
        from scipy.signal import savgol_filter
        if len(self.heat_flow) > 5:
            smooth = savgol_filter(self.heat_flow, min(11, len(self.heat_flow)//2*2+1), 2)
            deriv = np.gradient(smooth, self.temperature)
            idx = np.argmin(deriv)
            tg = float(self.temperature[idx])
            self.rv["Tg"].set(f"{tg:.1f}")
            self._plot_data()
            self.ax.axvline(tg, color=C_WARN, ls="--", lw=2, label=f"Tg = {tg:.1f}°C")
            self.ax.legend()
            self.canvas.draw()
            self.status_label.config(text=f"✅ Tg = {tg:.1f}°C")
            self.log_action("Tg detection", {"Tg": tg})
            if self.project:
                self.project.add_data('thermal', 'dsc', {'Tg_C': tg})

    def _find_peaks(self):
        if self.temperature is None or self.heat_flow is None:
            messagebox.showwarning("No Data", "Load DSC data first.")
            return
        from scipy.signal import find_peaks
        peaks, properties = find_peaks(self.heat_flow, height=0)
        if len(peaks) > 0:
            tm_idx = peaks[np.argmax(self.heat_flow[peaks])]
            tm = float(self.temperature[tm_idx])
            self.rv["Tm"].set(f"{tm:.1f}")
            self._plot_data()
            self.ax.axvline(tm, color=C_ACCENT2, ls="--", lw=2, label=f"Tm = {tm:.1f}°C")
            self.ax.legend()
            self.canvas.draw()
            self.log_action("Peak detection", {"Tm": tm})
            if self.project:
                self.project.add_data('thermal', 'dsc', {'Tm_C': tm})

    @staticmethod
    def dsc_enthalpy(temp_C, hf_mW, mass_mg, heating_K_min, t_start, t_end):
        """
        Enthalpy of a DSC event in J/g: integral of (heat flow - linear baseline) over temperature,
        divided by the heating rate (dt = dT/beta) and the sample mass.
        Signed as recorded (the endotherm/exotherm direction depends on the instrument's convention).
        """
        T = np.asarray(temp_C, float)
        q = np.asarray(hf_mW, float)
        sel = (T >= t_start) & (T <= t_end)
        if sel.sum() < 3:
            raise ValueError("Fewer than 3 data points between the chosen temperatures.")
        T, q = T[sel], q[sel]
        k = max(1, min(3, len(T) // 4))
        b0, b1 = q[:k].mean(), q[-k:].mean()
        baseline = np.interp(T, [T[0], T[-1]], [b0, b1])
        y = q - baseline
        area_mW_K = float(np.sum(0.5 * (y[1:] + y[:-1]) * np.diff(T)))   # trapezoid rule
        beta_K_s = heating_K_min / 60.0
        energy_mJ = area_mW_K / beta_K_s            # mW * K / (K/s) = mJ
        return energy_mJ / mass_mg                  # mJ / mg = J / g

    def _ask_dsc_inputs(self):
        """Mass, heating rate and integration window. Returns None if cancelled."""
        mass_default = None
        try:
            smp = self.samples[self.current_idx] if hasattr(self, "current_idx") else None
            if smp:
                v = self._get_column(smp, "Mass_mg", "mass_mg", "Sample_Mass_mg")
                mass_default = float(np.mean(v)) if v is not None else None
        except Exception:
            mass_default = None
        prev = getattr(self, "_dsc_inputs", {})
        mass = simpledialog.askfloat("DSC enthalpy", "Sample mass (mg):", parent=self.frame,
                                     initialvalue=prev.get("mass", mass_default), minvalue=1e-6)
        if mass is None:
            return None
        beta = simpledialog.askfloat("DSC enthalpy", "Heating rate (K/min):", parent=self.frame,
                                     initialvalue=prev.get("beta", 10.0), minvalue=1e-6)
        if beta is None:
            return None
        t_lo, t_hi = float(np.min(self.temperature)), float(np.max(self.temperature))
        t0 = simpledialog.askfloat("DSC enthalpy", f"Integrate from (°C)  [data {t_lo:.0f}–{t_hi:.0f}]:",
                                   parent=self.frame, initialvalue=prev.get("t0", t_lo))
        if t0 is None:
            return None
        t1 = simpledialog.askfloat("DSC enthalpy", "Integrate to (°C):", parent=self.frame,
                                   initialvalue=prev.get("t1", t_hi))
        if t1 is None:
            return None
        self._dsc_inputs = {"mass": mass, "beta": beta, "t0": t0, "t1": t1}
        return self._dsc_inputs

    def _calc_enthalpy(self):
        if self.temperature is None or self.heat_flow is None:
            messagebox.showwarning("No Data", "Load DSC data first.")
            return
        inp = self._ask_dsc_inputs()
        if inp is None:
            return
        try:
            enthalpy = self.dsc_enthalpy(self.temperature, self.heat_flow, inp["mass"], inp["beta"],
                                         inp["t0"], inp["t1"])
        except Exception as e:
            messagebox.showerror("Enthalpy", str(e))
            return
        self.rv["enthalpy"].set(f"{enthalpy:.2f}")
        self.status_label.config(text=f"✅ Enthalpy = {enthalpy:.2f} J/g "
                                      f"({inp['mass']:g} mg, {inp['beta']:g} K/min, "
                                      f"{inp['t0']:g}–{inp['t1']:g} °C, linear baseline)")
        self.log_action("Enthalpy calculation", {"enthalpy": enthalpy, **inp})

    def _calc_conductivity(self):
        """k [W/(m·K)] = alpha [mm²/s] x density [g/cm³] x Cp [J/(g·K)]   (the unit factors cancel exactly)."""
        try:
            alpha = float(self.rv["alpha_mm2s"].get())
            cp = float(self.rv["Cp_JgK"].get())
        except ValueError:
            messagebox.showwarning("Conductivity", "Load a sample with diffusivity (α) and specific heat (Cp) first.")
            return
        try:
            rho = float(self.density_var.get().replace(",", "."))
            if rho <= 0:
                raise ValueError
        except ValueError:
            messagebox.showwarning("Conductivity", "Enter the sample density in g/cm³ (a positive number).")
            return
        k = alpha * rho * cp
        self.rv["k_WmK"].set(f"{k:.3f}")
        self.status_label.config(text=f"✅ k = {alpha:g} × {rho:g} × {cp:g} = {k:.3f} W/(m·K)")
        self.log_action("Conductivity from alpha*rho*Cp", {"k": k, "alpha": alpha, "rho": rho, "cp": cp})

    def _find_decomposition(self):
        if self.temperature is None or self.weight is None:
            messagebox.showwarning("No Data", "Load TGA data first.")
            return
        idx_5pct = np.where(self.weight <= 95)[0]
        if len(idx_5pct) > 0:
            t_decomp = float(self.temperature[idx_5pct[0]])
            residue = float(self.weight[-1])
            self.rv["T_decomp"].set(f"{t_decomp:.1f}")
            self.rv["residue"].set(f"{residue:.1f}")
            self._plot_data()
            self.ax.axvline(t_decomp, color=C_WARN, ls="--", lw=2,
                           label=f"T_decomp = {t_decomp:.1f}°C")
            self.ax.axhline(residue, color=C_ACCENT2, ls=":", lw=2,
                           label=f"Residue = {residue:.1f}%")
            self.ax.legend()
            self.canvas.draw()
            self.status_label.config(text=f"✅ T_decomp = {t_decomp:.1f}°C, Residue = {residue:.1f}%")
            self.log_action("Decomposition analysis", {"T_decomp": t_decomp, "residue": residue})
            if self.project:
                self.project.add_data('thermal', 'tga', {
                    'T_decomp_C': t_decomp,
                    'residue_pct': residue
                })

    def _plot_dtg(self):
        if self.temperature is None or self.weight is None:
            messagebox.showwarning("No Data", "Load TGA data first.")
            return
        dtg = -np.gradient(self.weight, self.temperature)
        self.ax.clear()
        self.ax.plot(self.temperature, dtg, "g-", lw=1.5)
        self.ax.set_xlabel("Temperature (°C)")
        self.ax.set_ylabel("DTG (%/°C)")
        self.ax.set_title("Derivative TGA")
        self.ax.grid(True, alpha=0.3)
        self.canvas.draw()
        self.log_action("DTG calculation", {})

    def _on_uncertainty(self):
        """Monte-Carlo uncertainty of the detected temperatures from the measured noise of the curve."""
        from scipy.signal import savgol_filter, find_peaks
        mode = self.test_mode.get()
        n_mc = 300
        rng = np.random.default_rng(12345)
        lines = []
        T = self.temperature
        if T is None:
            messagebox.showinfo("Uncertainty", "Load DSC or TGA data first.")
            return
        def _noise(y):
            w = min(11, (len(y) // 2) * 2 - 1)
            if w < 5:
                return None, None
            sm = savgol_filter(y, w, 2)
            return sm, float(np.std(y - sm))
        if mode == "DSC" and self.heat_flow is not None:
            hf = np.asarray(self.heat_flow, float)
            sm, sd = _noise(hf)
            if sm is None:
                messagebox.showinfo("Uncertainty", "Too few points to estimate the noise.")
                return
            tg, tm = [], []
            for _ in range(n_mc):
                y = sm + rng.normal(0, sd, len(sm))
                ys = savgol_filter(y, min(11, (len(y) // 2) * 2 - 1), 2)
                tg.append(float(T[np.argmin(np.gradient(ys, T))]))
                pk, _p = find_peaks(y, height=0)
                if len(pk):
                    tm.append(float(T[pk[np.argmax(y[pk])]]))
            lines.append(f"Noise (std of residual from a smoothed curve): {sd:.4g} mW")
            lines.append(f"Tg  = {np.mean(tg):.1f} ± {np.std(tg):.1f} °C   (method: steepest drop in heat flow)")
            if tm:
                lines.append(f"Tm  = {np.mean(tm):.1f} ± {np.std(tm):.1f} °C   (highest peak)")
        elif mode == "TGA" and self.weight is not None:
            w_ = np.asarray(self.weight, float)
            sm, sd = _noise(w_)
            if sm is None:
                messagebox.showinfo("Uncertainty", "Too few points to estimate the noise.")
                return
            td = []
            for _ in range(n_mc):
                y = sm + rng.normal(0, sd, len(sm))
                idx = np.where(y <= 95)[0]
                if len(idx):
                    td.append(float(T[idx[0]]))
            lines.append(f"Noise (std of residual from a smoothed curve): {sd:.4g} %")
            if td:
                lines.append(f"T(5 % mass loss) = {np.mean(td):.1f} ± {np.std(td):.1f} °C")
        else:
            messagebox.showinfo("Uncertainty", "Uncertainty is available for DSC and TGA curves.")
            return
        lines.append(f"\n{n_mc} Monte-Carlo repeats: the smoothed curve plus noise of the measured size, "
                     "analysis repeated each time. Instrument calibration and sample effects are not included.")
        messagebox.showinfo("Uncertainty", "\n".join(lines))


# ══════════════════════════════════════════════════════════════════
# MAIN PLUGIN CLASS (Complete)
# ══════════════════════════════════════════════════════════════════

class MaterialsScienceSuite:
    def __init__(self, main_app):
        self.app = main_app
        self.window = None
        self.ui_queue = None
        self.project = ProjectManager()
        self.tabs: Dict[str, AnalysisTab] = {}

    def show_interface(self):
        if self.window and self.window.winfo_exists():
            self.window.lift()
            return
        self.window = tk.Toplevel(self.app.root)
        self.window.title("🎓 Materials Science Analysis Suite v2.0 – Academic Edition")
        self.window.geometry("1400x950")
        self.window.minsize(1300, 800)
        self.window.transient(self.app.root)
        self.ui_queue = ThreadSafeUI(self.window)
        self._build_ui()
        self.window.lift()
        self.window.focus_force()
        self.window.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self):
        # Header
        hdr = tk.Frame(self.window, bg=C_HEADER, height=70)
        hdr.pack(fill=tk.X)
        hdr.pack_propagate(False)

        tk.Label(hdr, text="🎓", font=("Arial", 28),
                bg=C_HEADER, fg="white").pack(side=tk.LEFT, padx=15)

        title_frame = tk.Frame(hdr, bg=C_HEADER)
        title_frame.pack(side=tk.LEFT, fill=tk.X, expand=True)

        tk.Label(title_frame, text="MATERIALS SCIENCE SUITE v2.0",
                font=("Arial", 16, "bold"), bg=C_HEADER, fg="white").pack(anchor=tk.W)

        tk.Label(title_frame,
                text="One sample · All techniques · Complete correlation · Free for academics",
                font=("Arial", 9), bg=C_HEADER, fg=C_ACCENT).pack(anchor=tk.W)

        # Project controls
        proj_frame = tk.Frame(hdr, bg=C_HEADER)
        proj_frame.pack(side=tk.RIGHT, padx=15)

        self.project_label = tk.Label(proj_frame, text=f"📁 {self.project.sample_name}",
                                      font=("Arial", 10, "bold"), bg=C_HEADER, fg="white")
        self.project_label.pack(side=tk.TOP, anchor=tk.E)

        btn_frame = tk.Frame(proj_frame, bg=C_HEADER)
        btn_frame.pack(side=tk.BOTTOM, pady=5)

        new_btn = ttk.Button(btn_frame, text="New", width=8, command=self._new_project)
        new_btn.pack(side=tk.LEFT, padx=2)
        ToolTip(new_btn, "Create new project")

        open_btn = ttk.Button(btn_frame, text="Open", width=8, command=self._open_project)
        open_btn.pack(side=tk.LEFT, padx=2)
        ToolTip(open_btn, "Open existing project")

        save_btn = ttk.Button(btn_frame, text="Save", width=8, command=self._save_project)
        save_btn.pack(side=tk.LEFT, padx=2)
        ToolTip(save_btn, "Save current project")

        corr_btn = ttk.Button(btn_frame, text="Correlate", width=10, command=self._show_correlation)
        corr_btn.pack(side=tk.LEFT, padx=2)
        ToolTip(corr_btn, "Cross-tab correlation analysis")

        log_btn = ttk.Button(btn_frame, text="Log", width=6, command=self._show_log)
        log_btn.pack(side=tk.LEFT, padx=2)
        ToolTip(log_btn, "View analysis log")

        # Notebook
        style = ttk.Style()
        style.configure("Academic.TNotebook.Tab", font=("Arial", 9, "bold"), padding=[12, 4])

        nb = ttk.Notebook(self.window, style="Academic.TNotebook")
        nb.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # Create all 6 tabs
        tab_classes = [
            ("surface", SurfaceAnalysisTab,   "🔬 Surface & Imaging"),
            ("static",  StaticMechanicalTab,  "⚡ Static Mechanical"),
            ("dynamic", DynamicMechanicalTab, "🔄 Dynamic Mechanical"),
            ("porosity", PorosityTab,         "🧪 Porosity & Surface"),
            ("particle", ParticleTab,          "📊 Particle Analysis"),
            ("thermal",  ThermalTab,           "🌡️ Thermal Properties"),
        ]

        for key, cls, label in tab_classes:
            tab = cls(nb, self.app, self.ui_queue)
            tab.set_project(self.project)
            self.tabs[key] = tab
            nb.add(tab.frame, text=label)

        nb.bind("<<NotebookTabChanged>>", self._on_tab_change)

        # Footer
        ftr = tk.Frame(self.window, bg=C_LIGHT, height=28)
        ftr.pack(fill=tk.X, side=tk.BOTTOM)
        ftr.pack_propagate(False)

        tk.Label(ftr,
                text="🎓 Free academic use · Real models: Oliver-Pharr · CONTIN · ASTM E1049 · Basquin · ISO 25178",
                font=("Arial", 8), bg=C_LIGHT, fg=C_HEADER).pack(side=tk.LEFT, padx=10)

        self.footer_status = tk.Label(ftr, text="Ready", font=("Arial", 8),
                                      bg=C_LIGHT, fg=C_STATUS)
        self.footer_status.pack(side=tk.RIGHT, padx=10)

        self._update_footer()

    def _on_tab_change(self, event=None):
        nb = event.widget
        if nb:
            current_tab = nb.tab(nb.select(), "text")
            for key, tab in self.tabs.items():
                if tab.tab_name in current_tab:
                    self.project.current_tab = key
                    break

    def _update_footer(self):
        if hasattr(self, 'footer_status') and self.footer_status.winfo_exists():
            modified = " ⚫" if self.project.modified != self.project.created else ""
            self.footer_status.config(
                text=f"📁 {self.project.sample_name}{modified}  |  {len(self.project.logger.entries)} actions logged")
            self.window.after(5000, self._update_footer)

    # Project methods
    def _new_project(self):
        name = tk.simpledialog.askstring("New Project", "Enter project/sample name:", parent=self.window)
        if name:
            self.project.new_project(name)
            self.project_label.config(text=f"📁 {name}")
            for tab in self.tabs.values():
                tab.refresh_sample_list()
            self.status_message(f"New project created: {name}")

    def _open_project(self):
        path = filedialog.askopenfilename(
            title="Open Project",
            filetypes=[("Materials Project", "*.matproj"), ("JSON files", "*.json"), ("All files", "*.*")])
        if path and self.project.load_project(path):
            self.project_label.config(text=f"📁 {self.project.sample_name}")
            for tab in self.tabs.values():
                tab.refresh_sample_list()
            self.status_message(f"Loaded project: {self.project.sample_name}")
            messagebox.showinfo("Success", f"Project loaded from:\n{path}")
        else:
            messagebox.showerror("Error", "Failed to load project")

    def _save_project(self):
        if self.project.sample_name == "Untitled Project":
            path = filedialog.asksaveasfilename(
                defaultextension=".matproj",
                filetypes=[("Materials Project", "*.matproj"), ("JSON files", "*.json")])
        else:
            path = filedialog.asksaveasfilename(
                initialfile=f"{self.project.sample_name}.matproj",
                defaultextension=".matproj",
                filetypes=[("Materials Project", "*.matproj"), ("JSON files", "*.json")])
        if path and self.project.save_project(path):
            self.status_message(f"Project saved to {Path(path).name}")
            messagebox.showinfo("Success", f"Project saved to:\n{path}")
        else:
            messagebox.showerror("Error", "Failed to save project")

    def _show_correlation(self):
        if hasattr(self, '_correlation_window') and self._correlation_window and self._correlation_window.winfo_exists():
            self._correlation_window.lift()
            return
        self._correlation_window = tk.Toplevel(self.window)
        self._correlation_window.title("📊 Correlation Analysis")
        self._correlation_window.geometry("900x700")
        self._correlation_window.transient(self.window)
        self._build_correlation_ui(self._correlation_window)

    def _build_correlation_ui(self, parent):
        engine = CorrelationEngine(self.project)
        pane = ttk.PanedWindow(parent, orient=tk.HORIZONTAL)
        pane.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        left = tk.Frame(pane, bg="white", width=300)
        right = tk.Frame(pane, bg="white")
        pane.add(left, weight=1)
        pane.add(right, weight=2)

        tk.Label(left, text="Available Correlations", font=("Arial", 10, "bold"),
                bg="white").pack(pady=5)

        self.corr_listbox = tk.Listbox(left, height=15, font=("Arial", 9))
        self.corr_listbox.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        available = engine.get_available_correlations()
        for corr in available:
            self.corr_listbox.insert(tk.END, corr)
        if not available:
            self.corr_listbox.insert(tk.END, "No correlations available")
            self.corr_listbox.insert(tk.END, "Load data in multiple tabs first")

        btn_frame = tk.Frame(left, bg="white")
        btn_frame.pack(fill=tk.X, pady=5)

        ttk.Button(btn_frame, text="Run Selected",
                  command=lambda: self._run_correlation(engine)).pack(side=tk.LEFT, padx=2, expand=True, fill=tk.X)

        ttk.Button(btn_frame, text="Export Report",
                  command=lambda: self._export_correlation_report(engine)).pack(side=tk.LEFT, padx=2, expand=True, fill=tk.X)

        self.corr_fig = Figure(figsize=(8, 6), facecolor="white")
        self.corr_ax = self.corr_fig.add_subplot(111)
        self.corr_canvas = FigureCanvasTkAgg(self.corr_fig, right)
        self.corr_canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

        toolbar = NavigationToolbar2Tk(self.corr_canvas, right)
        toolbar.update()

        self.corr_text = tk.Text(right, height=8, font=("Courier", 9))
        self.corr_text.pack(fill=tk.X, pady=5)

        self.corr_ax.text(0.5, 0.5, "Select a correlation to run",
                         ha="center", va="center", transform=self.corr_ax.transAxes)
        self.corr_canvas.draw()

    def _run_correlation(self, engine):
        selection = self.corr_listbox.curselection()
        if not selection:
            messagebox.showinfo("Correlation", "Select a correlation to run")
            return
        corr_name = self.corr_listbox.get(selection[0])
        self.corr_ax.clear()
        self.corr_text.delete(1.0, tk.END)

        if "Grain Size vs Hardness" in corr_name:
            result = engine.grain_size_vs_hardness()
            if result:
                self.corr_ax.plot(result['x'], result['y'], 'o', color=C_ACCENT, markersize=8)
                x_fit = np.linspace(min(result['x']), max(result['x']), 100)
                y_fit = result['H0'] + result['k'] / np.sqrt(x_fit)
                self.corr_ax.plot(x_fit, y_fit, '--', color=C_WARN, linewidth=2,
                                 label=f"H = {result['H0']:.2f} + {result['k']:.2f}/√d")
                self.corr_ax.set_xlabel("Grain Size (nm)")
                self.corr_ax.set_ylabel("Hardness (GPa)")
                self.corr_ax.set_title("Hall-Petch Relationship")
                self.corr_ax.legend()
                self.corr_ax.grid(True, alpha=0.3)
                self.corr_text.insert(1.0,
                    f"Hall-Petch Analysis:\n"
                    f"• H0 = {result['H0']:.3f} GPa\n"
                    f"• k  = {result['k']:.3f} GPa·nm^(1/2)\n"
                    f"• R² = {result['R2']:.4f}\n\n"
                    f"Interpretation:\n"
                    f"k > 0 indicates grain boundary strengthening\n"
                    f"Higher k means more effective strengthening")

        elif "Surface Area vs Particle Size" in corr_name:
            result = engine.surface_area_vs_particle_size()
            if result:
                self.corr_ax.text(0.5, 0.5,
                    f"BET Surface Area: {result['bet_ssa']:.1f} m²/g\n"
                    f"DLS D50: {result['dls_d50']:.1f} nm\n"
                    f"{'='*30}\n"
                    f"SSA × D50 = {result['ratio']:.2f}\n"
                    f"Theoretical for spheres: 6000/ρ\n"
                    f"Estimated density ρ = {6000/result['ratio']:.2f} g/cm³",
                    ha="center", va="center", transform=self.corr_ax.transAxes,
                    fontsize=11, family='monospace')
                self.corr_ax.set_title("BET Surface Area vs Particle Size")
                self.corr_ax.axis('off')

        elif "Tg vs Activation Energy" in corr_name:
            tg = self.project.get_data('dynamic', 'Tg_C')
            ea = self.project.get_data('dynamic', 'Ea_kJmol')
            if tg and ea:
                self.corr_ax.text(0.5, 0.5,
                    f"Glass Transition Temperature: {tg:.1f} °C\n"
                    f"Activation Energy: {ea:.1f} kJ/mol\n\n"
                    f"Williams-Landel-Ferry (WLF) prediction:\n"
                    f"At T = Tg + 50°C, a_T ≈ {10**(-17.4*50/(51.6+50)):.2e}",
                    ha="center", va="center", transform=self.corr_ax.transAxes,
                    fontsize=11, family='monospace')
                self.corr_ax.set_title("Tg vs Activation Energy")
                self.corr_ax.axis('off')

        self.corr_canvas.draw()
        self.project.logger.log("Correlation", f"Ran correlation: {corr_name}")

    def _export_correlation_report(self, engine):
        path = filedialog.asksaveasfilename(
            defaultextension=".txt",
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")])
        if not path:
            return
        with open(path, 'w') as f:
            f.write(f"CORRELATION REPORT\n")
            f.write(f"{'='*50}\n")
            f.write(f"Project: {self.project.sample_name}\n")
            f.write(f"Date: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"{'='*50}\n\n")
            f.write("AVAILABLE DATA:\n")
            data = self.project.get_all_data_for_correlation()
            for key, value in data.items():
                f.write(f"  {key}: {value}\n")
            f.write("\n\nCORRELATIONS:\n")
            available = engine.get_available_correlations()
            for corr in available:
                f.write(f"  • {corr}\n")
            f.write("\n\nANALYSIS LOG:\n")
            f.write(self.project.logger.get_log_text())
        messagebox.showinfo("Export", f"Report saved to:\n{path}")
        self.project.logger.log("Correlation", "Exported correlation report")

    def _show_log(self):
        log_window = tk.Toplevel(self.window)
        log_window.title("Analysis Log")
        log_window.geometry("700x500")
        log_window.transient(self.window)

        text_frame = tk.Frame(log_window)
        text_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        text = tk.Text(text_frame, font=("Courier", 9), wrap=tk.WORD)
        scrollbar = ttk.Scrollbar(text_frame, command=text.yview)
        text.configure(yscrollcommand=scrollbar.set)

        text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        text.insert(1.0, self.project.logger.get_log_text())
        text.config(state=tk.DISABLED)

        btn_frame = tk.Frame(log_window)
        btn_frame.pack(fill=tk.X, padx=5, pady=5)

        ttk.Button(btn_frame, text="Export Log",
                  command=lambda: self._export_log(text.get(1.0, tk.END))).pack(side=tk.LEFT, padx=2)

        ttk.Button(btn_frame, text="Clear Log",
                  command=lambda: self._clear_log(text)).pack(side=tk.LEFT, padx=2)

        ttk.Button(btn_frame, text="Close",
                  command=log_window.destroy).pack(side=tk.RIGHT, padx=2)

    def _export_log(self, log_text):
        path = filedialog.asksaveasfilename(
            defaultextension=".txt",
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")])
        if path:
            with open(path, 'w') as f:
                f.write(log_text)
            messagebox.showinfo("Export", f"Log exported to:\n{path}")

    def _clear_log(self, text_widget):
        if messagebox.askyesno("Clear Log", "Are you sure you want to clear the log?"):
            self.project.logger.entries = []
            text_widget.config(state=tk.NORMAL)
            text_widget.delete(1.0, tk.END)
            text_widget.config(state=tk.DISABLED)
            self.status_message("Log cleared")

    def status_message(self, message: str):
        if hasattr(self, 'footer_status') and self.footer_status.winfo_exists():
            self.footer_status.config(text=message, fg=C_ACCENT)
            self.window.after(3000, lambda: self.footer_status.config(fg=C_STATUS))

    def _on_close(self):
        if self.window:
            if self.project.modified != self.project.created:
                if messagebox.askyesno("Save Project", "Project has unsaved changes. Save before closing?"):
                    self._save_project()
            self.window.destroy()
            self.window = None


# ══════════════════════════════════════════════════════════════════
# PLUGIN REGISTRATION
# ══════════════════════════════════════════════════════════════════

def setup_plugin(main_app):
    plugin = MaterialsScienceSuite(main_app)
    for menu_attr in ("advanced_menu", "analysis_menu", "tools_menu"):
        menu = getattr(main_app, menu_attr, None)
        if menu:
            menu.add_command(
                label=f"🎓 {PLUGIN_INFO['name']}",
                command=plugin.show_interface)
            print(f"✅  {PLUGIN_INFO['name']} registered on {menu_attr}")
            return plugin
    if hasattr(main_app, "menu_bar"):
        if not hasattr(main_app, "_mat_menu"):
            main_app._mat_menu = tk.Menu(main_app.menu_bar, tearoff=0)
            main_app.menu_bar.add_cascade(label="🎓 Materials", menu=main_app._mat_menu)
        main_app._mat_menu.add_command(
            label=f"🎓 {PLUGIN_INFO['name']}",
            command=plugin.show_interface)
        print(f"✅  {PLUGIN_INFO['name']} registered under new Materials menu")
    return plugin
