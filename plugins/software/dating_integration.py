"""
Chronological Dating Integration Plugin
ENHANCED v8.0 - With Bayesian MCMC + Parallel Processing
COMPLETE FIXED VERSION - All methods properly defined
"""

PLUGIN_INFO = {
    "category": "software",
    "id": "dating_integration",
    "name": "Chronological Dating (Enhanced)",
    "description": "Bayesian age-depth with MCMC, parallel processing, user-supplied curves",
    "icon": "⏳🔬",
    "version": "8.0",
    "requires": ["numpy", "scipy", "matplotlib", "pandas", "emcee", "corner", "joblib"],
    "author": "Enhanced from Sefy Levy & DeepSeek",
    "item": {
        "type": "plugin",
        "subtype": "chronology",
        "tags": ["bayesian", "mcmc", "parallel", "intcal", "calibration"],
        "compatibility": ["main_app_v2+"],
        "dependencies": [
            "numpy>=1.21.0",
            "scipy>=1.7.0",
            "matplotlib>=3.4.0",
            "pandas>=1.3.0",
            "emcee>=3.1.0",
            "corner>=2.2.1",
            "joblib>=1.1.0"
        ],
        "settings": {
            "default_method": "clam",
            "auto_calibrate": True,
            "curve_repository": {}
        }
    }
}

import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext, filedialog
import pandas as pd
import numpy as np
import threading
import time
from datetime import datetime
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
from scipy.interpolate import interp1d, PchipInterpolator, UnivariateSpline
from scipy.stats import norm, gaussian_kde
import warnings
import os
import json
import urllib.request
import urllib.error
import ssl
from pathlib import Path
import multiprocessing
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor
import traceback

# Try importing optional packages
try:
    import emcee
    import corner
    HAS_EMCEE = True
except ImportError:
    HAS_EMCEE = False
    print("⚠️ emcee not installed - Bayesian MCMC disabled")

try:
    from joblib import Parallel, delayed
    HAS_JOBLIB = True
except ImportError:
    HAS_JOBLIB = False
    print("⚠️ joblib not installed - parallel processing disabled")

warnings.filterwarnings('ignore')

# ============================================================================
# PART 1: CURVE MANAGER - COMPLETE WITH ALL METHODS
# ============================================================================

class CurveManager:
    """
    Manages calibration curves from USER-SUPPLIED URLs and files.
    Complete with all methods including set_status_callback
    """

    # Default repository file
    REPO_FILE = 'curve_repository.json'

    def __init__(self, app_dir=None):
        """Initialize curve manager"""
        if app_dir is None:
            app_dir = Path.home() / '.chrono'

        self.app_dir = Path(app_dir)
        self.app_dir.mkdir(parents=True, exist_ok=True)

        self.cache_dir = self.app_dir / 'curves'
        self.cache_dir.mkdir(exist_ok=True)

        self.repo_file = self.app_dir / self.REPO_FILE

        # Storage
        self.curves = {}           # Loaded curve data
        self.interpolators = {}    # Interpolation functions
        self.repository = {}       # User's URL collection
        self.status_callback = None

        # Load saved repository
        self._load_repository()

    def set_status_callback(self, callback):
        """Set callback for status updates"""
        self.status_callback = callback

    def _update_status(self, message, level="info"):
        """Update status via callback"""
        if self.status_callback:
            self.status_callback(message, level)

    # ========== REPOSITORY MANAGEMENT ==========

    def _load_repository(self):
        """Load saved curve repository"""
        if self.repo_file.exists():
            try:
                with open(self.repo_file, 'r') as f:
                    self.repository = json.load(f)
                self._update_status(f"📚 Loaded {len(self.repository)} saved curves", "info")
            except:
                self.repository = {}

    def _save_repository(self):
        """Save curve repository"""
        try:
            with open(self.repo_file, 'w') as f:
                json.dump(self.repository, f, indent=2)
        except Exception as e:
            self._update_status(f"⚠️ Could not save repository: {e}", "warning")

    def add_curve_source(self, name, url, description="", year=None, curve_type="custom"):
        """Add a curve source URL to repository"""
        self.repository[name] = {
            'url': url,
            'description': description,
            'year': year,
            'type': curve_type,
            'added': datetime.now().isoformat(),
            'last_accessed': None
        }
        self._save_repository()
        self._update_status(f"✅ Added curve source: {name}", "success")

    def remove_curve_source(self, name):
        """Remove curve source from repository"""
        if name in self.repository:
            del self.repository[name]
            self._save_repository()
            self._update_status(f"🗑️ Removed curve: {name}", "info")

    def get_repository_curves(self):
        """Get list of available curve sources"""
        return [(name, info) for name, info in self.repository.items()]

    # ========== CURVE LOADING ==========

    def _parse_14c_file(self, content, source):
        """Parse .14c format file"""
        lines = content.strip().split('\n')

        data = []
        for line in lines:
            line = line.strip()
            if not line or line.startswith('#'):
                continue

            parts = line.split()
            if len(parts) >= 3:
                try:
                    cal_age = float(parts[0])
                    c14_age = float(parts[1])
                    error = float(parts[2])
                    data.append([cal_age, c14_age, error])
                except ValueError:
                    continue

        if len(data) < 5:
            raise ValueError(f"Insufficient data points in {source}")

        return np.array(data, dtype=float)

    def load_from_url(self, name, url, force=False):
        """Load curve from user-supplied URL"""
        cache_path = self.cache_dir / f"{name.replace(' ', '_')}.14c"

        # Check cache
        if not force and cache_path.exists():
            try:
                with open(cache_path, 'r', encoding='utf-8') as f:
                    content = f.read()
                data = self._parse_14c_file(content, f"cache:{name}")

                # Update repository
                if name in self.repository:
                    self.repository[name]['last_accessed'] = datetime.now().isoformat()
                    self._save_repository()

                self._add_curve(name, data, {'source': 'cache', 'url': url})
                self._update_status(f"✅ Loaded {name} from cache", "success")
                return data

            except Exception as e:
                self._update_status(f"⚠️ Cache invalid for {name}, re-downloading...", "warning")

        # Download from URL
        self._update_status(f"⬇️ Downloading {name} from {url}", "info")

        try:
            # Create SSL context
            ssl_context = ssl.create_default_context()
            ssl_context.check_hostname = False
            ssl_context.verify_mode = ssl.CERT_NONE

            req = urllib.request.Request(
                url,
                headers={'User-Agent': 'Mozilla/5.0 (ChronoPlugin/7.0)'}
            )

            with urllib.request.urlopen(req, context=ssl_context, timeout=30) as response:
                content = response.read().decode('utf-8')

            # Parse
            data = self._parse_14c_file(content, f"url:{url}")

            # Save to cache
            with open(cache_path, 'w', encoding='utf-8') as f:
                f.write(content)

            # Update repository
            if name in self.repository:
                self.repository[name]['last_accessed'] = datetime.now().isoformat()
                self.repository[name]['url'] = url  # Update URL
            else:
                self.add_curve_source(name, url, "Downloaded curve")

            self._add_curve(name, data, {'source': 'url', 'url': url})
            self._update_status(f"✅ Downloaded {name} ({len(data)} points)", "success")
            return data

        except urllib.error.HTTPError as e:
            if e.code == 404:
                self._update_status(f"❌ URL not found (404): {url}", "error")
            else:
                self._update_status(f"❌ HTTP {e.code}: {url}", "error")
            return None

        except Exception as e:
            self._update_status(f"❌ Download failed: {str(e)}", "error")
            return None

    def load_from_file(self, filepath):
        """Load curve from local file"""
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                content = f.read()

            name = os.path.splitext(os.path.basename(filepath))[0]
            data = self._parse_14c_file(content, f"file:{filepath}")

            # Copy to cache
            cache_path = self.cache_dir / f"{name.replace(' ', '_')}.14c"
            with open(cache_path, 'w', encoding='utf-8') as f:
                f.write(content)

            self._add_curve(name, data, {'source': 'file', 'path': filepath})
            self._update_status(f"✅ Loaded {name} from file", "success")
            return name, data

        except Exception as e:
            self._update_status(f"❌ File load failed: {str(e)}", "error")
            return None, None

    def _add_curve(self, name, data, metadata=None):
        """Add curve to memory and build interpolator"""
        cal_age = data[:, 0]
        c14_age = data[:, 1]
        c14_error = data[:, 2]

        # Sort and clean
        sort_idx = np.argsort(cal_age)
        cal_age = cal_age[sort_idx]
        c14_age = c14_age[sort_idx]
        c14_error = c14_error[sort_idx]

        _, unique_idx = np.unique(cal_age, return_index=True)
        cal_age = cal_age[unique_idx]
        c14_age = c14_age[unique_idx]
        c14_error = c14_error[unique_idx]

        # Store data
        self.curves[name] = {
            'data': data,
            'metadata': metadata or {},
            'loaded': datetime.now().isoformat()
        }

        # Build interpolator
        self.interpolators[name] = {
            'age': interp1d(cal_age, c14_age, kind='linear',
                          bounds_error=False, fill_value=np.nan),
            'error': interp1d(cal_age, c14_error, kind='linear',
                            bounds_error=False, fill_value=np.nan),
            'range': (np.min(cal_age), np.max(cal_age)),
            'points': len(cal_age)
        }

    def get_available_curves(self):
        """Get list of available curves (loaded + repository)"""
        loaded = list(self.curves.keys())
        repos = [name for name in self.repository.keys() if name not in loaded]
        return loaded + repos

    def get_curve_info(self, name):
        """Get curve metadata"""
        if name in self.curves:
            info = self.curves[name]['metadata'].copy()
            info['loaded'] = self.curves[name]['loaded']
            info['points'] = len(self.curves[name]['data'])
            info['range'] = self.interpolators[name]['range']
            return info
        elif name in self.repository:
            return self.repository[name].copy()
        return {}

    def ensure_curve(self, name, force_download=False):
        """Ensure curve is loaded, try to load if not"""
        if name in self.interpolators:
            return True

        # Try repository
        if name in self.repository:
            url = self.repository[name]['url']
            data = self.load_from_url(name, url, force=force_download)
            return data is not None

        return False

    def load_multiple_curves_parallel(self, curve_names, force=False):
        """Load multiple curves in parallel"""
        if not HAS_JOBLIB:
            # Fall back to sequential
            results = {}
            for name in curve_names:
                results[name] = self.ensure_curve(name, force)
            return results

        def _load_one(name):
            return name, self.ensure_curve(name, force)

        results_list = Parallel(n_jobs=-1, verbose=0)(
            delayed(_load_one)(name) for name in curve_names
        )
        return dict(results_list)

    # ========== CALIBRATION ==========

    def calibrate(self, c14_age, c14_error, curve_name, deltaR=0, deltaR_error=0):
        """Calibrate radiocarbon date using named curve"""
        # Ensure curve is loaded
        if not self.ensure_curve(curve_name):
            raise ValueError(f"Curve '{curve_name}' not available")

        interp = self.interpolators[curve_name]

        # Apply reservoir correction
        corrected_age = c14_age - deltaR
        corrected_error = np.sqrt(c14_error**2 + deltaR_error**2)

        # Get curve range
        cal_min, cal_max = interp['range']

        # Define calibration range
        min_cal = max(cal_min, corrected_age - 5 * corrected_error)
        max_cal = min(cal_max, corrected_age + 5 * corrected_error)

        cal_grid = np.arange(min_cal, max_cal + 1, 1)
        curve_age = interp['age'](cal_grid)
        curve_error = interp['error'](cal_grid)

        # Remove NaN
        valid = ~(np.isnan(curve_age) | np.isnan(curve_error))
        cal_grid = cal_grid[valid]
        curve_age = curve_age[valid]
        curve_error = curve_error[valid]

        if len(cal_grid) < 2:
            return None

        # Calculate probability
        sigma = np.sqrt(corrected_error**2 + curve_error**2)
        prob = np.exp(-0.5 * ((curve_age - corrected_age) / sigma) ** 2)
        prob = prob / np.sum(prob)

        # Statistics
        mean_age = np.sum(cal_grid * prob)
        median_age = np.percentile(cal_grid, 50, weights=prob)
        std_age = np.sqrt(np.sum(prob * (cal_grid - mean_age) ** 2))
        mode_age = cal_grid[np.argmax(prob)]

        # HPD interval (95%)
        sorted_idx = np.argsort(prob)[::-1]
        cumsum = np.cumsum(prob[sorted_idx])
        hpd_idx = sorted_idx[cumsum <= 0.9545]

        if len(hpd_idx) > 0:
            hpd_min = np.min(cal_grid[hpd_idx])
            hpd_max = np.max(cal_grid[hpd_idx])
        else:
            hpd_min = median_age - std_age
            hpd_max = median_age + std_age

        return {
            'raw_age': c14_age,
            'raw_error': c14_error,
            'corrected_age': corrected_age,
            'corrected_error': corrected_error,
            'mean': mean_age,
            'median': median_age,
            'mode': mode_age,
            'std': std_age,
            'hpd_2sigma': (hpd_min, hpd_max),
            'probability': np.column_stack((cal_grid, prob)),
            'curve': curve_name,
            'deltaR': deltaR,
            'curve_points': interp['points'],
            'curve_range': interp['range']
        }

    def clear_cache(self):
        """Clear all cached curve files"""
        import shutil
        try:
            shutil.rmtree(self.cache_dir)
            self.cache_dir.mkdir(exist_ok=True)
            self.curves = {}
            self.interpolators = {}
            self._update_status("🧹 Cache cleared", "success")
        except Exception as e:
            self._update_status(f"⚠️ Cache clear failed: {e}", "warning")


# ============================================================================
# PART 2: BAYESIAN AGE-DEPTH MODEL
# ============================================================================

class BayesianAgeDepthModel:
    """
    Bayesian age-depth modeling with MCMC
    Inspired by BACON but simplified and Python-native
    """

    def __init__(self):
        self.sampler = None
        self.samples = None
        self.chain = None
        self.acceptance = None

    def log_prior(self, params, depths, ages, errors, prior_info):
        """
        Prior probability
        params: [accumulation_rate, memory]
        """
        # Simple prior: accumulation rate > 0, memory between 0 and 1
        acc_rate = params[0]
        memory = params[1] if len(params) > 1 else 0.5

        if acc_rate <= 0:
            return -np.inf
        if memory < 0 or memory > 1:
            return -np.inf

        # Prior from user if provided
        if 'acc_rate_prior' in prior_info:
            mu, sigma = prior_info['acc_rate_prior']
            prior_acc = norm.logpdf(acc_rate, mu, sigma)
        else:
            # Weak prior (log-uniform)
            prior_acc = -np.log(acc_rate)

        if 'memory_prior' in prior_info:
            mu, sigma = prior_info['memory_prior']
            prior_mem = norm.logpdf(memory, mu, sigma)
        else:
            prior_mem = 0  # Uniform

        return prior_acc + prior_mem

    def log_likelihood(self, params, depths, ages, errors):
        """
        Likelihood: how well model fits the data
        """
        acc_rate = params[0]
        memory = params[1] if len(params) > 1 else 0.5

        # Simple piecewise linear model with memory
        n_points = len(depths)
        modeled_ages = np.zeros(n_points)
        modeled_ages[0] = ages[0]

        for i in range(1, n_points):
            # Memory: weighted average between accumulation rate and previous
            dx = depths[i] - depths[i-1]
            expected_increase = dx * acc_rate
            modeled_ages[i] = modeled_ages[i-1] + expected_increase * memory + \
                             (ages[i] - ages[i-1]) * (1 - memory)

        # Calculate likelihood (Gaussian)
        chi2 = np.sum(((ages - modeled_ages) / errors) ** 2)
        return -0.5 * chi2

    def log_probability(self, params, depths, ages, errors, prior_info):
        """Combined log probability"""
        lp = self.log_prior(params, depths, ages, errors, prior_info)
        if not np.isfinite(lp):
            return -np.inf
        return lp + self.log_likelihood(params, depths, ages, errors)

    def run_mcmc(self, depths, ages, errors,
                 n_walkers=32, n_steps=2000, n_burn=500,
                 prior_info=None, threads=1):
        """
        Run MCMC sampling
        """
        if not HAS_EMCEE:
            raise ImportError("emcee required for Bayesian modeling")

        prior_info = prior_info or {}

        # Initial guess
        acc_rate_init = np.mean(np.diff(ages) / np.diff(depths))
        memory_init = 0.5

        n_dim = 2  # [acc_rate, memory]
        pos = [np.array([acc_rate_init * (1 + 0.1*np.random.randn()),
                         memory_init * (1 + 0.1*np.random.randn())])
               for _ in range(n_walkers)]

        # Run MCMC
        self.sampler = emcee.EnsembleSampler(
            n_walkers, n_dim, self.log_probability,
            args=(depths, ages, errors, prior_info),
            threads=threads
        )

        # Burn-in
        print("Running burn-in...")
        pos, _, _ = self.sampler.run_mcmc(pos, n_burn, progress=True)
        self.sampler.reset()

        # Production
        print("Running production MCMC...")
        self.sampler.run_mcmc(pos, n_steps, progress=True)

        # Get samples
        self.samples = self.sampler.get_chain(flat=True)
        self.chain = self.sampler.get_chain()
        self.acceptance = np.mean(self.sampler.acceptance_fraction)

        return self.samples

    def predict(self, new_depths, samples=None, thin=10):
        """
        Predict ages at new depths using MCMC samples
        """
        if samples is None:
            samples = self.samples

        # Thin samples to reduce memory
        samples = samples[::thin]

        n_samples = len(samples)
        n_depths = len(new_depths)
        predictions = np.zeros((n_samples, n_depths))

        for i, (acc_rate, memory) in enumerate(samples):
            # Simple accumulation model
            pred = np.zeros(n_depths)
            pred[0] = 0  # Reference age at top

            for j in range(1, n_depths):
                dx = new_depths[j] - new_depths[j-1]
                pred[j] = pred[j-1] + dx * acc_rate

            predictions[i] = pred

        # Calculate statistics
        median = np.median(predictions, axis=0)
        lower = np.percentile(predictions, 2.5, axis=0)
        upper = np.percentile(predictions, 97.5, axis=0)

        return {
            'depths': new_depths,
            'median': median,
            'lower_ci': lower,
            'upper_ci': upper,
            'samples': predictions,
            'acc_rate_samples': samples[:, 0],
            'memory_samples': samples[:, 1] if samples.shape[1] > 1 else None
        }


# ============================================================================
# PART 3: ENHANCED DATING PLUGIN - COMPLETE IMPLEMENTATION
# ============================================================================

class EnhancedDatingIntegrationPlugin:
    def __init__(self, main_app):
        self.app = main_app
        self.window = None
        self.df = pd.DataFrame()
        self.is_processing = False
        self.cancelled = False
        self.progress = None
        self.age_model = None
        self.calibration_results = None
        self.bayesian_model = None
        self._start_time = None
        self.mcmc_samples = None

        # Initialize curve manager
        self.curves = CurveManager()
        self.curves.set_status_callback(self._update_status)

        # Initialize example repository
        self._init_example_repository()

        # Modeling methods (now with Bayesian!)
        self.MODELING_METHODS = {
            "Clam": "Smoothing spline (Blaauw 2010)",
            "Linear": "Linear interpolation",
            "Spline": "Monotonic cubic spline",
            "Polynomial": "Polynomial regression",
            "Bayesian MCMC": "BACON-like MCMC with priors (requires emcee)"
        }

        # Parallel processing options
        self.PARALLEL_OPTIONS = {
            "None": 1,
            "2 threads": 2,
            "4 threads": 4,
            "8 threads": 8,
            "Max": multiprocessing.cpu_count()
        }

        # Dating types (expanded)
        self.DATING_TYPES = {
            "14C": "Radiocarbon - requires calibration curve",
            "OSL": "Optically Stimulated Luminescence",
            "U-Th": "Uranium-Thorium",
            "210Pb": "Lead-210 (CRS/CIC models)",
            "Tephra": "Volcanic ash (known age)",
            "Varve": "Annual layer counting",
            "Archaeo": "Archaeological context",
            "Historical": "Historical records",
            "Custom": "User-provided ages"
        }

        # Default parameters
        self.DEFAULT_PARAMS = {
            "clam_smooth": 0.3,
            "poly_degree": 3,
            "confidence_level": 0.95,
            "mcmc_walkers": 32,
            "mcmc_steps": 2000,
            "mcmc_burn": 500,
            "mcmc_thin": 10
        }

        # UI Variables
        self.depth_var = tk.StringVar()
        self.age_var = tk.StringVar()
        self.error_var = tk.StringVar()
        self.dating_type_var = tk.StringVar(value="14C")
        self.curve_var = tk.StringVar()
        self.auto_calibrate_var = tk.BooleanVar(value=True)
        self.deltaR_var = tk.DoubleVar(value=0)
        self.deltaR_error_var = tk.DoubleVar(value=0)
        self.method_var = tk.StringVar(value="Clam")
        self.confidence_var = tk.DoubleVar(value=0.95)

        # Bayesian prior variables
        self.acc_prior_mean = tk.DoubleVar(value=50)
        self.acc_prior_std = tk.DoubleVar(value=20)
        self.mem_prior_mean = tk.DoubleVar(value=0.5)
        self.mem_prior_std = tk.DoubleVar(value=0.2)

        # MCMC variables
        self.mcmc_walkers_var = tk.IntVar(value=self.DEFAULT_PARAMS["mcmc_walkers"])
        self.mcmc_steps_var = tk.IntVar(value=self.DEFAULT_PARAMS["mcmc_steps"])
        self.mcmc_burn_var = tk.IntVar(value=self.DEFAULT_PARAMS["mcmc_burn"])

        # Parallel variable
        self.parallel_var = tk.StringVar(value="Max")

        # Corner plot option
        self.corner_plot_var = tk.BooleanVar(value=True)

        # Clam smooth variable
        self.clam_smooth_var = tk.DoubleVar(value=self.DEFAULT_PARAMS["clam_smooth"])

        # Extrapolate variable for linear
        self.extrapolate_var = tk.BooleanVar(value=False)

        # Polynomial degree
        self.poly_degree_var = tk.IntVar(value=self.DEFAULT_PARAMS["poly_degree"])

    def _init_example_repository(self):
        """Initialize with EXAMPLE URLs"""
        examples = {
            'IntCal20 (example)': {
                'url': 'https://intcal.org/curves/intcal20.14c',
                'description': 'Northern Hemisphere',
                'year': 2020,
                'type': 'example'
            },
            'Marine20 (example)': {
                'url': 'https://intcal.org/curves/marine20.14c',
                'description': 'Marine',
                'year': 2020,
                'type': 'example'
            },
            'SHCal20 (example)': {
                'url': 'https://intcal.org/curves/shcal20.14c',
                'description': 'Southern Hemisphere',
                'year': 2020,
                'type': 'example'
            }
        }

        for name, info in examples.items():
            if name not in self.curves.repository:
                self.curves.add_curve_source(name, info['url'], info['description'],
                                            info['year'], info['type'])

    def _update_status(self, message, level="info"):
        """Update status label"""
        colors = {
            "info": "#2c3e50",
            "success": "green",
            "warning": "orange",
            "error": "red"
        }
        color = colors.get(level, "#2c3e50")

        if hasattr(self, 'status_label'):
            self.status_label.config(text=message, fg=color)
            # Also print to console for debugging
            print(f"[{level.upper()}] {message}")

    # ============= WINDOW MANAGEMENT =============

    def open_window(self):
        """Open the main plugin window"""
        if self.window and self.window.winfo_exists():
            self.window.lift()
            return

        self.window = tk.Toplevel(self.app.root)
        self.window.title(f"{PLUGIN_INFO['icon']} {PLUGIN_INFO['name']} v{PLUGIN_INFO['version']}")
        self.window.geometry("1400x900")  # Larger for new features
        self.window.protocol("WM_DELETE_WINDOW", self._on_close)

        self._create_ui()

    def _on_close(self):
        """Handle window closing"""
        if self.is_processing:
            if messagebox.askyesno("Cancel", "Modeling in progress. Cancel and close?"):
                self.cancelled = True
                self.is_processing = False
                if self.progress:
                    self.progress.stop()
                time.sleep(0.1)
        if self.window:
            self.window.destroy()

    # ============= UI CREATION =============

    def _create_ui(self):
        """Create enhanced user interface"""
        # Header
        header = tk.Frame(self.window, bg="#2c3e50")
        header.pack(fill=tk.X)

        tk.Label(header,
                text="⏳🔬 Enhanced Chronological Dating v8.0 - Bayesian MCMC + Parallel",
                font=("Arial", 14, "bold"),
                bg="#2c3e50", fg="white", pady=10).pack()

        # Main container
        main_paned = tk.PanedWindow(self.window, orient=tk.HORIZONTAL, sashwidth=6)
        main_paned.pack(fill=tk.BOTH, expand=True, padx=3, pady=3)

        # Left panel
        left_panel = tk.Frame(main_paned, bg="#ecf0f1", relief=tk.RAISED, borderwidth=1)
        main_paned.add(left_panel, minsize=450)  # Wider for new controls

        # Right panel
        right_panel = tk.Frame(main_paned, bg="white")
        main_paned.add(right_panel, minsize=750)

        self._setup_enhanced_left_panel(left_panel)
        self._setup_enhanced_right_panel(right_panel)

    def _setup_enhanced_left_panel(self, parent):
        """Setup enhanced left panel with Bayesian controls"""

        # ========== DATA SECTION ==========
        data_frame = tk.LabelFrame(parent, text="📊 Dating Data", padx=8, pady=8, bg="#ecf0f1")
        data_frame.pack(fill=tk.X, padx=8, pady=8)

        self.data_info_label = tk.Label(data_frame, text="No data loaded",
                                       bg="#ecf0f1", font=("Arial", 9))
        self.data_info_label.pack(anchor=tk.W)

        # Column selection
        col_frame = tk.Frame(data_frame, bg="#ecf0f1")
        col_frame.pack(fill=tk.X, pady=5)

        tk.Label(col_frame, text="Depth:", bg="#ecf0f1", font=("Arial", 9)).grid(row=0, column=0, sticky=tk.W, pady=2)
        self.depth_combo = ttk.Combobox(col_frame, textvariable=self.depth_var, width=18, font=("Arial", 9))
        self.depth_combo.grid(row=0, column=1, padx=3, pady=2)

        tk.Label(col_frame, text="Age/14C:", bg="#ecf0f1", font=("Arial", 9)).grid(row=1, column=0, sticky=tk.W, pady=2)
        self.age_combo = ttk.Combobox(col_frame, textvariable=self.age_var, width=18, font=("Arial", 9))
        self.age_combo.grid(row=1, column=1, padx=3, pady=2)

        tk.Label(col_frame, text="Error:", bg="#ecf0f1", font=("Arial", 9)).grid(row=2, column=0, sticky=tk.W, pady=2)
        self.error_combo = ttk.Combobox(col_frame, textvariable=self.error_var, width=18, font=("Arial", 9))
        self.error_combo.grid(row=2, column=1, padx=3, pady=2)

        # Dating type
        type_frame = tk.Frame(data_frame, bg="#ecf0f1")
        type_frame.pack(fill=tk.X, pady=2)

        tk.Label(type_frame, text="Type:", bg="#ecf0f1", font=("Arial", 9)).pack(side=tk.LEFT)
        dating_combo = ttk.Combobox(type_frame, textvariable=self.dating_type_var,
                                   values=list(self.DATING_TYPES.keys()), width=15, font=("Arial", 9))
        dating_combo.pack(side=tk.LEFT, padx=5)
        dating_combo.bind('<<ComboboxSelected>>', self._on_dating_type_change)

        # ========== BAYESIAN PRIORS SECTION ==========
        prior_frame = tk.LabelFrame(parent, text="🎯 Bayesian Priors", padx=8, pady=8, bg="#ecf0f1")
        prior_frame.pack(fill=tk.X, padx=8, pady=8)

        # Accumulation rate prior
        acc_frame = tk.Frame(prior_frame, bg="#ecf0f1")
        acc_frame.pack(fill=tk.X, pady=2)

        tk.Label(acc_frame, text="Acc rate μ (yr/cm):", bg="#ecf0f1", font=("Arial", 8)).pack(side=tk.LEFT)
        tk.Spinbox(acc_frame, from_=0.1, to=1000, increment=10,
                  textvariable=self.acc_prior_mean, width=8, font=("Arial", 8)).pack(side=tk.LEFT, padx=2)

        tk.Label(acc_frame, text="σ:", bg="#ecf0f1", font=("Arial", 8)).pack(side=tk.LEFT)
        tk.Spinbox(acc_frame, from_=1, to=500, increment=5,
                  textvariable=self.acc_prior_std, width=8, font=("Arial", 8)).pack(side=tk.LEFT, padx=2)

        # Memory prior
        mem_frame = tk.Frame(prior_frame, bg="#ecf0f1")
        mem_frame.pack(fill=tk.X, pady=2)

        tk.Label(mem_frame, text="Memory μ (0-1):", bg="#ecf0f1", font=("Arial", 8)).pack(side=tk.LEFT)
        tk.Spinbox(mem_frame, from_=0, to=1, increment=0.1,
                  textvariable=self.mem_prior_mean, width=8, font=("Arial", 8)).pack(side=tk.LEFT, padx=2)

        tk.Label(mem_frame, text="σ:", bg="#ecf0f1", font=("Arial", 8)).pack(side=tk.LEFT)
        tk.Spinbox(mem_frame, from_=0.01, to=0.5, increment=0.05,
                  textvariable=self.mem_prior_std, width=8, font=("Arial", 8)).pack(side=tk.LEFT, padx=2)

        self.use_priors_var = tk.BooleanVar(value=True)
        tk.Checkbutton(prior_frame, text="Use priors", variable=self.use_priors_var,
                      bg="#ecf0f1", font=("Arial", 8)).pack(anchor=tk.W)

        # ========== MCMC PARAMETERS ==========
        mcmc_frame = tk.LabelFrame(parent, text="🔄 MCMC Settings", padx=8, pady=8, bg="#ecf0f1")
        mcmc_frame.pack(fill=tk.X, padx=8, pady=8)

        # Walkers
        walk_frame = tk.Frame(mcmc_frame, bg="#ecf0f1")
        walk_frame.pack(fill=tk.X, pady=2)
        tk.Label(walk_frame, text="Walkers:", bg="#ecf0f1", font=("Arial", 8)).pack(side=tk.LEFT)
        tk.Spinbox(walk_frame, from_=4, to=128, increment=4,
                  textvariable=self.mcmc_walkers_var, width=8, font=("Arial", 8)).pack(side=tk.LEFT, padx=5)

        # Steps
        step_frame = tk.Frame(mcmc_frame, bg="#ecf0f1")
        step_frame.pack(fill=tk.X, pady=2)
        tk.Label(step_frame, text="Steps:", bg="#ecf0f1", font=("Arial", 8)).pack(side=tk.LEFT)
        tk.Spinbox(step_frame, from_=500, to=10000, increment=500,
                  textvariable=self.mcmc_steps_var, width=8, font=("Arial", 8)).pack(side=tk.LEFT, padx=5)

        # Burn-in
        burn_frame = tk.Frame(mcmc_frame, bg="#ecf0f1")
        burn_frame.pack(fill=tk.X, pady=2)
        tk.Label(burn_frame, text="Burn-in:", bg="#ecf0f1", font=("Arial", 8)).pack(side=tk.LEFT)
        tk.Spinbox(burn_frame, from_=100, to=2000, increment=100,
                  textvariable=self.mcmc_burn_var, width=8, font=("Arial", 8)).pack(side=tk.LEFT, padx=5)

        # ========== PARALLEL PROCESSING ==========
        parallel_frame = tk.LabelFrame(parent, text="⚡ Parallel Processing", padx=8, pady=8, bg="#ecf0f1")
        parallel_frame.pack(fill=tk.X, padx=8, pady=8)

        tk.Label(parallel_frame, text="Threads:", bg="#ecf0f1", font=("Arial", 8)).pack(side=tk.LEFT)
        parallel_combo = ttk.Combobox(parallel_frame, textvariable=self.parallel_var,
                                     values=list(self.PARALLEL_OPTIONS.keys()),
                                     width=10, font=("Arial", 8))
        parallel_combo.pack(side=tk.LEFT, padx=5)

        self.parallel_info = tk.Label(parallel_frame,
                                     text=f"({multiprocessing.cpu_count()} cores available)",
                                     bg="#ecf0f1", font=("Arial", 7))
        self.parallel_info.pack(side=tk.LEFT, padx=2)

        # ========== CURVE MANAGEMENT ==========
        curve_frame = tk.LabelFrame(parent, text="🔬 Calibration Curves", padx=8, pady=8, bg="#ecf0f1")
        curve_frame.pack(fill=tk.X, padx=8, pady=8)

        # Selected curve
        sel_frame = tk.Frame(curve_frame, bg="#ecf0f1")
        sel_frame.pack(fill=tk.X, pady=2)

        tk.Label(sel_frame, text="Active curve:", bg="#ecf0f1", font=("Arial", 9)).pack(side=tk.LEFT)
        self.curve_combo = ttk.Combobox(sel_frame, textvariable=self.curve_var,
                                       values=self.curves.get_available_curves(),
                                       width=20, font=("Arial", 9))
        self.curve_combo.pack(side=tk.LEFT, padx=5)

        # Load button
        self.load_curve_btn = tk.Button(sel_frame, text="⬇️ Load", bg="#3498db", fg="white",
                                       font=("Arial", 8), command=self._load_selected_curve)
        self.load_curve_btn.pack(side=tk.LEFT, padx=2)

        # Add URL section
        add_frame = tk.LabelFrame(curve_frame, text="Add Curve URL", padx=5, pady=5, bg="#ecf0f1")
        add_frame.pack(fill=tk.X, pady=5)

        # Name
        name_frame = tk.Frame(add_frame, bg="#ecf0f1")
        name_frame.pack(fill=tk.X, pady=2)
        tk.Label(name_frame, text="Name:", bg="#ecf0f1", font=("Arial", 8)).pack(side=tk.LEFT)
        self.new_curve_name = tk.Entry(name_frame, width=20, font=("Arial", 8))
        self.new_curve_name.pack(side=tk.LEFT, padx=5)

        # URL
        url_frame = tk.Frame(add_frame, bg="#ecf0f1")
        url_frame.pack(fill=tk.X, pady=2)
        tk.Label(url_frame, text="URL:", bg="#ecf0f1", font=("Arial", 8)).pack(side=tk.LEFT)
        self.new_curve_url = tk.Entry(url_frame, width=35, font=("Arial", 8))
        self.new_curve_url.pack(side=tk.LEFT, padx=5)
        self.new_curve_url.insert(0, "https://")

        # Description
        desc_frame = tk.Frame(add_frame, bg="#ecf0f1")
        desc_frame.pack(fill=tk.X, pady=2)
        tk.Label(desc_frame, text="Desc:", bg="#ecf0f1", font=("Arial", 8)).pack(side=tk.LEFT)
        self.new_curve_desc = tk.Entry(desc_frame, width=30, font=("Arial", 8))
        self.new_curve_desc.pack(side=tk.LEFT, padx=5)

        # Buttons
        btn_frame = tk.Frame(add_frame, bg="#ecf0f1")
        btn_frame.pack(fill=tk.X, pady=5)

        self.add_curve_btn = tk.Button(btn_frame, text="➕ Add URL", bg="#27ae60", fg="white",
                                      font=("Arial", 8), command=self._add_curve_url)
        self.add_curve_btn.pack(side=tk.LEFT, padx=2)

        self.file_curve_btn = tk.Button(btn_frame, text="📁 Load File", bg="#f39c12", fg="white",
                                       font=("Arial", 8), command=self._load_curve_file)
        self.file_curve_btn.pack(side=tk.LEFT, padx=2)

        self.remove_curve_btn = tk.Button(btn_frame, text="🗑️ Remove", bg="#e74c3c", fg="white",
                                         font=("Arial", 8), command=self._remove_curve)
        self.remove_curve_btn.pack(side=tk.LEFT, padx=2)

        # Reservoir correction
        reservoir_frame = tk.Frame(curve_frame, bg="#ecf0f1")
        reservoir_frame.pack(fill=tk.X, pady=5)

        tk.Label(reservoir_frame, text="ΔR:", bg="#ecf0f1", font=("Arial", 9)).pack(side=tk.LEFT)
        tk.Spinbox(reservoir_frame, from_=-500, to=500, increment=10,
                  textvariable=self.deltaR_var, width=8, font=("Arial", 9)).pack(side=tk.LEFT, padx=2)

        tk.Label(reservoir_frame, text="±", bg="#ecf0f1", font=("Arial", 9)).pack(side=tk.LEFT)
        tk.Spinbox(reservoir_frame, from_=0, to=200, increment=10,
                  textvariable=self.deltaR_error_var, width=8, font=("Arial", 9)).pack(side=tk.LEFT, padx=2)

        tk.Checkbutton(curve_frame, text="Auto-calibrate 14C",
                      variable=self.auto_calibrate_var, bg="#ecf0f1", font=("Arial", 9)
                      ).pack(anchor=tk.W, pady=2)

        # ========== MODELING SECTION ==========
        model_frame = tk.LabelFrame(parent, text="🔄 Age-Depth Model", padx=8, pady=8, bg="#ecf0f1")
        model_frame.pack(fill=tk.X, padx=8, pady=8)

        self.method_var = tk.StringVar(value="Clam")
        for method in self.MODELING_METHODS.keys():
            tk.Radiobutton(model_frame, text=method, variable=self.method_var,
                          value=method, bg="#ecf0f1", font=("Arial", 9),
                          command=self._update_method_params).pack(anchor=tk.W, pady=1)

        # Parameters frame
        self.params_frame = tk.Frame(model_frame, bg="#ecf0f1")
        self.params_frame.pack(fill=tk.X, pady=5)
        self._update_method_params()  # Initial setup

        # ========== OUTPUT SECTION ==========
        output_frame = tk.LabelFrame(parent, text="📐 Output", padx=8, pady=8, bg="#ecf0f1")
        output_frame.pack(fill=tk.X, padx=8, pady=8)

        conf_frame = tk.Frame(output_frame, bg="#ecf0f1")
        conf_frame.pack(fill=tk.X)

        tk.Label(conf_frame, text="Confidence:", bg="#ecf0f1", font=("Arial", 9)).pack(side=tk.LEFT)
        tk.Spinbox(conf_frame, from_=0.50, to=0.99, increment=0.01,
                  textvariable=self.confidence_var, width=8, font=("Arial", 9)).pack(side=tk.LEFT, padx=5)

        # Corner plot option
        tk.Checkbutton(output_frame, text="Generate corner plot (MCMC)",
                      variable=self.corner_plot_var, bg="#ecf0f1", font=("Arial", 8)
                      ).pack(anchor=tk.W)

        # ========== ACTION BUTTONS ==========
        action_frame = tk.Frame(parent, bg="#ecf0f1", pady=8)
        action_frame.pack(fill=tk.X, padx=8)

        self.load_btn = tk.Button(action_frame, text="📥 Load Data", bg="#3498db", fg="white",
                                 width=12, font=("Arial", 9), command=self._load_data)
        self.load_btn.pack(side=tk.LEFT, padx=2)

        self.model_btn = tk.Button(action_frame, text="⏳ Run Model", bg="#9b59b6", fg="white",
                                  width=12, font=("Arial", 9), command=self._start_modeling)
        self.model_btn.pack(side=tk.LEFT, padx=2)

        self.export_btn = tk.Button(action_frame, text="💾 Export", bg="#2ecc71", fg="white",
                                   width=10, font=("Arial", 9), command=self._export_results)
        self.export_btn.pack(side=tk.LEFT, padx=2)

        self.cache_btn = tk.Button(action_frame, text="🧹 Clear Cache", bg="#95a5a6", fg="white",
                                  width=12, font=("Arial", 9), command=self._clear_cache)
        self.cache_btn.pack(side=tk.LEFT, padx=2)

        # Parallel load button
        self.parallel_load_btn = tk.Button(action_frame, text="⚡ Load All Curves", bg="#e67e22", fg="white",
                                          width=12, font=("Arial", 9), command=self._load_all_curves_parallel)
        self.parallel_load_btn.pack(side=tk.LEFT, padx=2)

        # ========== STATUS ==========
        self.status_label = tk.Label(parent, text="Ready - Bayesian MCMC available" if HAS_EMCEE
                                    else "Ready - Install emcee for Bayesian MCMC",
                                    bg="#ecf0f1", fg="#2c3e50" if HAS_EMCEE else "orange",
                                    font=("Arial", 9), wraplength=380)
        self.status_label.pack(fill=tk.X, padx=8, pady=(8, 3))

        self.progress = ttk.Progressbar(parent, mode='determinate', length=100)
        self.progress.pack(fill=tk.X, padx=8, pady=3)

    def _setup_enhanced_right_panel(self, parent):
        """Setup enhanced results panel with more tabs"""
        self.notebook = ttk.Notebook(parent)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=3, pady=3)

        # Age-Depth tab
        age_depth_tab = tk.Frame(self.notebook)
        self.notebook.add(age_depth_tab, text="📈 Age-Depth Model")

        self.figure = plt.Figure(figsize=(8, 5), dpi=100)
        self.ax = self.figure.add_subplot(111)
        self.canvas = FigureCanvasTkAgg(self.figure, age_depth_tab)
        self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

        toolbar = NavigationToolbar2Tk(self.canvas, age_depth_tab)
        toolbar.update()

        # Calibration tab
        cal_tab = tk.Frame(self.notebook)
        self.notebook.add(cal_tab, text="🔬 Calibration")

        self.cal_figure = plt.Figure(figsize=(8, 4), dpi=100)
        self.cal_ax = self.cal_figure.add_subplot(111)
        self.cal_canvas = FigureCanvasTkAgg(self.cal_figure, cal_tab)
        self.cal_canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

        # MCMC Diagnostics tab
        mcmc_tab = tk.Frame(self.notebook)
        self.notebook.add(mcmc_tab, text="📈 MCMC Diagnostics")

        self.mcmc_figure = plt.Figure(figsize=(8, 6), dpi=100)
        self.mcmc_ax1 = self.mcmc_figure.add_subplot(2, 2, 1)
        self.mcmc_ax2 = self.mcmc_figure.add_subplot(2, 2, 2)
        self.mcmc_ax3 = self.mcmc_figure.add_subplot(2, 2, 3)
        self.mcmc_ax4 = self.mcmc_figure.add_subplot(2, 2, 4)
        self.mcmc_canvas = FigureCanvasTkAgg(self.mcmc_figure, mcmc_tab)
        self.mcmc_canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

        # Corner plot tab
        corner_tab = tk.Frame(self.notebook)
        self.notebook.add(corner_tab, text="🎯 Parameter Corner")

        self.corner_figure = plt.Figure(figsize=(6, 6), dpi=100)
        self.corner_canvas = FigureCanvasTkAgg(self.corner_figure, corner_tab)
        self.corner_canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

        # Statistics tab
        stats_tab = tk.Frame(self.notebook)
        self.notebook.add(stats_tab, text="📋 Statistics")

        self.stats_text = scrolledtext.ScrolledText(stats_tab, wrap=tk.WORD,
                                                   font=("Courier", 9), height=15)
        self.stats_text.pack(fill=tk.BOTH, expand=True, padx=3, pady=3)

    # ============= PARAMETER SETUP METHODS =============

    def _update_method_params(self):
        """Update parameters based on selected method"""
        method = self.method_var.get()
        for widget in self.params_frame.winfo_children():
            widget.destroy()

        if method == "Clam":
            self._setup_clam_params()
        elif method == "Linear":
            self._setup_linear_params()
        elif method == "Polynomial":
            self._setup_polynomial_params()
        elif method == "Bayesian MCMC":
            # No extra params needed here - they're in separate section
            tk.Label(self.params_frame, text="(Parameters set in Bayesian Priors section)",
                    bg="#ecf0f1", font=("Arial", 9, "italic")).pack()

    def _setup_clam_params(self):
        """Setup Clam parameters"""
        tk.Label(self.params_frame, text="Smoothing:", bg="#ecf0f1", font=("Arial", 9)).pack(side=tk.LEFT)
        tk.Spinbox(self.params_frame, from_=0.1, to=1.0, increment=0.05,
                  textvariable=self.clam_smooth_var, width=8, font=("Arial", 9)).pack(side=tk.LEFT, padx=5)

    def _setup_linear_params(self):
        """Setup Linear parameters"""
        tk.Checkbutton(self.params_frame, text="Allow extrapolation",
                      variable=self.extrapolate_var, bg="#ecf0f1", font=("Arial", 9)).pack(side=tk.LEFT)

    def _setup_polynomial_params(self):
        """Setup Polynomial parameters"""
        tk.Label(self.params_frame, text="Degree:", bg="#ecf0f1", font=("Arial", 9)).pack(side=tk.LEFT)
        tk.Spinbox(self.params_frame, from_=1, to=5, textvariable=self.poly_degree_var,
                  width=5, font=("Arial", 9)).pack(side=tk.LEFT, padx=5)

    # ============= CURVE MANAGEMENT METHODS =============

    def _add_curve_url(self):
        """Add new curve URL to repository"""
        name = self.new_curve_name.get().strip()
        url = self.new_curve_url.get().strip()
        desc = self.new_curve_desc.get().strip()

        if not name:
            messagebox.showerror("Error", "Curve name is required")
            return

        if not url or url == "https://":
            messagebox.showerror("Error", "Valid URL is required")
            return

        self.curves.add_curve_source(name, url, desc)

        # Clear inputs
        self.new_curve_name.delete(0, tk.END)
        self.new_curve_url.delete(0, tk.END)
        self.new_curve_url.insert(0, "https://")
        self.new_curve_desc.delete(0, tk.END)

        # Update dropdown
        self._update_curve_dropdown()
        self.curve_var.set(name)

    def _remove_curve(self):
        """Remove curve from repository"""
        name = self.curve_var.get()
        if name:
            if messagebox.askyesno("Remove Curve", f"Remove '{name}' from repository?"):
                self.curves.remove_curve_source(name)
                self._update_curve_dropdown()
                if self.curve_combo['values']:
                    self.curve_var.set(self.curve_combo['values'][0])

    def _load_selected_curve(self):
        """Load selected curve"""
        name = self.curve_var.get()
        if not name:
            return

        self._update_status(f"Loading {name}...", "info")

        # Check if in repository
        if name in self.curves.repository:
            url = self.curves.repository[name]['url']
            self.curves.load_from_url(name, url, force=True)
        else:
            # Try to load from cache
            self.curves.ensure_curve(name, force_download=True)

        self._update_curve_dropdown()

    def _load_curve_file(self):
        """Load curve from local file"""
        filename = filedialog.askopenfilename(
            title="Select Calibration Curve File",
            filetypes=[
                ("Curve files", "*.14c *.txt *.csv"),
                ("All files", "*.*")
            ]
        )

        if filename:
            name, data = self.curves.load_from_file(filename)
            if name:
                # Update dropdown
                self._update_curve_dropdown()
                self.curve_var.set(name)

    def _load_all_curves_parallel(self):
        """Load all curves in parallel"""
        curves = self.curves.get_repository_curves()
        if not curves:
            messagebox.showinfo("No Curves", "No curves in repository")
            return

        curve_names = [name for name, _ in curves]

        self._update_status(f"⚡ Loading {len(curve_names)} curves in parallel...", "info")
        self.progress['value'] = 10

        def load_thread():
            try:
                results = self.curves.load_multiple_curves_parallel(curve_names, force=False)
                success = sum(1 for v in results.values() if v)
                self.window.after(0, lambda: self._update_status(
                    f"✅ Loaded {success}/{len(curve_names)} curves", "success"))
                self.window.after(0, self._update_curve_dropdown)
                self.window.after(0, lambda: self.progress.configure(value=0))
            except Exception as e:
                self.window.after(0, lambda: self._update_status(f"❌ Parallel load failed: {e}", "error"))

        thread = threading.Thread(target=load_thread, daemon=True)
        thread.start()

    def _clear_cache(self):
        """Clear cached curves"""
        if messagebox.askyesno("Clear Cache", "Delete all cached curve files?"):
            self.curves.clear_cache()
            self._update_curve_dropdown()

    def _update_curve_dropdown(self):
        """Update curve dropdown"""
        self.curve_combo['values'] = self.curves.get_available_curves()

    def _on_dating_type_change(self, event=None):
        """Handle dating type change"""
        if self.dating_type_var.get() == "14C":
            self.auto_calibrate_var.set(True)
            self._update_status("14C selected - provide calibration curve URL", "info")
        else:
            self.auto_calibrate_var.set(False)
            self._update_status(f"{self.dating_type_var.get()} selected - no calibration", "info")

    # ============= DATA LOADING =============

    def _load_data(self):
        """Load data from main app"""
        if not hasattr(self.app, 'samples') or not self.app.samples:
            messagebox.showwarning("No Data", "Load data in main app first!")
            return

        try:
            self.df = pd.DataFrame(self.app.samples)

            # Convert to numeric
            numeric_cols = []
            for col in self.df.columns:
                try:
                    self.df[col] = pd.to_numeric(self.df[col], errors='coerce')
                    if not self.df[col].isna().all():
                        numeric_cols.append(col)
                except:
                    pass

            # Update UI
            self.data_info_label.config(text=f"📊 {len(self.df)} dating samples")
            self.depth_combo['values'] = numeric_cols
            self.age_combo['values'] = numeric_cols
            self.error_combo['values'] = numeric_cols

            # Auto-select
            for col in numeric_cols:
                col_lower = col.lower()
                if 'depth' in col_lower:
                    self.depth_var.set(col)
                if any(x in col_lower for x in ['age', 'c14', '14c', 'bp']):
                    self.age_var.set(col)
                if any(x in col_lower for x in ['error', 'sigma', 'std', '±']):
                    self.error_var.set(col)

            self._update_status(f"✅ Loaded {len(self.df)} samples", "success")

        except Exception as e:
            self._update_status(f"❌ Load failed: {str(e)}", "error")

    # ============= VALIDATION =============

    def _validate_inputs(self):
        """Validate inputs before modeling"""
        if self.df.empty:
            return "No data loaded"

        depth_col = self.depth_var.get()
        age_col = self.age_var.get()

        if not depth_col or not age_col:
            return "Select depth and age columns"

        if depth_col not in self.df.columns:
            return f"Column '{depth_col}' not found"
        if age_col not in self.df.columns:
            return f"Column '{age_col}' not found"

        depths = self.df[depth_col].dropna().values
        ages = self.df[age_col].dropna().values

        if len(depths) < 3:
            return "Need at least 3 data points"

        if not np.all(np.diff(depths) > 0):
            return "Depths must be strictly increasing"

        # Check curve for 14C
        if self.dating_type_var.get() == "14C" and self.auto_calibrate_var.get():
            curve_name = self.curve_var.get()
            if not curve_name:
                return "Select a calibration curve"

            if not self.curves.ensure_curve(curve_name):
                return f"Curve '{curve_name}' not available. Load it first."

        return None

    # ============= MODELING =============

    def _start_modeling(self):
        """Start enhanced modeling"""
        error = self._validate_inputs()
        if error:
            messagebox.showerror("Input Error", error)
            return

        # Check for Bayesian requirements
        if self.method_var.get() == "Bayesian MCMC" and not HAS_EMCEE:
            messagebox.showerror(
                "Missing Dependency",
                "Bayesian MCMC requires emcee and corner.\n\n"
                "Install with: pip install emcee corner"
            )
            return

        self.is_processing = True
        self.cancelled = False
        self.model_btn.config(state=tk.DISABLED, text="Running...")
        self.progress['value'] = 0
        self._update_status(f"Starting {self.method_var.get()} modeling...", "info")
        self._start_time = time.time()

        thread = threading.Thread(target=self._run_enhanced_modeling, daemon=True)
        thread.start()

    def _run_enhanced_modeling(self):
        """Run the selected model (now with Bayesian option)"""
        try:
            # Get data
            depth_col = self.depth_var.get()
            age_col = self.age_var.get()
            error_col = self.error_var.get() if self.error_var.get() in self.df.columns else None

            # Get threads for parallel processing
            parallel_setting = self.parallel_var.get()
            n_threads = self.PARALLEL_OPTIONS.get(parallel_setting, 1)
            if n_threads == "Max" or n_threads == multiprocessing.cpu_count():
                n_threads = multiprocessing.cpu_count()

            depths = self.df[depth_col].dropna().values
            ages = self.df[age_col].dropna().values

            if error_col:
                errors = self.df[error_col].dropna().values
                errors = np.abs(errors)
                errors[errors < 1] = 50
            else:
                errors = np.ones_like(ages) * 50

            # Sort by depth
            sort_idx = np.argsort(depths)
            depths = depths[sort_idx]
            ages = ages[sort_idx]
            errors = errors[sort_idx]

            # Calibrate 14C if needed
            if self.dating_type_var.get() == "14C" and self.auto_calibrate_var.get():
                self._update_progress(10, f"Calibrating 14C dates (using {n_threads} threads)...")
                calibrated_ages = []
                calibrated_errors = []
                self.calibration_results = []

                curve_name = self.curve_var.get()

                # Parallel calibration if many samples
                if len(ages) > 10 and HAS_JOBLIB and n_threads > 1:
                    def _calibrate_one(args):
                        age, error = args
                        return self.curves.calibrate(
                            age, error, curve_name,
                            deltaR=self.deltaR_var.get(),
                            deltaR_error=self.deltaR_error_var.get()
                        )

                    results = Parallel(n_jobs=n_threads)(
                        delayed(_calibrate_one)((age, err))
                        for age, err in zip(ages, errors)
                    )

                    for result in results:
                        if result:
                            calibrated_ages.append(result['median'])
                            calibrated_errors.append(result['std'])
                            self.calibration_results.append(result)
                else:
                    # Sequential
                    for age, error in zip(ages, errors):
                        result = self.curves.calibrate(
                            age, error, curve_name,
                            deltaR=self.deltaR_var.get(),
                            deltaR_error=self.deltaR_error_var.get()
                        )
                        if result:
                            calibrated_ages.append(result['median'])
                            calibrated_errors.append(result['std'])
                            self.calibration_results.append(result)

                ages = np.array(calibrated_ages)
                errors = np.array(calibrated_errors)

            if self.cancelled:
                return

            # Run selected model
            method = self.method_var.get()
            self._update_progress(30, f"Running {method} (using {n_threads} threads)...")

            if method == "Bayesian MCMC":
                if not HAS_EMCEE:
                    raise ImportError("emcee not installed. Run: pip install emcee corner")

                # Setup priors
                prior_info = {}
                if self.use_priors_var.get():
                    prior_info = {
                        'acc_rate_prior': (self.acc_prior_mean.get(), self.acc_prior_std.get()),
                        'memory_prior': (self.mem_prior_mean.get(), self.mem_prior_std.get())
                    }

                # Initialize Bayesian model
                self.bayesian_model = BayesianAgeDepthModel()

                # Run MCMC
                samples = self.bayesian_model.run_mcmc(
                    depths, ages, errors,
                    n_walkers=self.mcmc_walkers_var.get(),
                    n_steps=self.mcmc_steps_var.get(),
                    n_burn=self.mcmc_burn_var.get(),
                    prior_info=prior_info,
                    threads=n_threads
                )

                # Predict at evaluation depths
                eval_depths = np.linspace(np.min(depths), np.max(depths), 100)
                result = self.bayesian_model.predict(
                    eval_depths,
                    samples,
                    thin=self.DEFAULT_PARAMS["mcmc_thin"]
                )

                # Add raw data
                result['raw_depths'] = depths
                result['raw_ages'] = ages
                result['raw_errors'] = errors
                result['method'] = 'Bayesian MCMC'

                # Store samples for diagnostics
                self.mcmc_samples = samples

                # Generate corner plot if requested
                if self.corner_plot_var.get() and HAS_EMCEE:
                    self._generate_corner_plot(samples)

                # Generate trace plots
                self._generate_mcmc_diagnostics(self.bayesian_model.chain)

            elif method == "Clam":
                smooth = self.clam_smooth_var.get()
                spline = UnivariateSpline(depths, ages, w=1/errors, s=len(depths)*smooth)
                eval_depths = np.linspace(np.min(depths), np.max(depths), 100)

                result = {
                    'depths': eval_depths,
                    'median': spline(eval_depths),
                    'lower_ci': spline(eval_depths) - 1.96 * np.nanmean(errors),
                    'upper_ci': spline(eval_depths) + 1.96 * np.nanmean(errors),
                    'raw_depths': depths,
                    'raw_ages': ages,
                    'raw_errors': errors,
                    'method': 'Clam'
                }

            elif method == "Linear":
                extrapolate = self.extrapolate_var.get()
                fill = 'extrapolate' if extrapolate else np.nan
                interp = interp1d(depths, ages, kind='linear',
                                bounds_error=False, fill_value=fill)
                eval_depths = np.linspace(np.min(depths), np.max(depths), 100)

                result = {
                    'depths': eval_depths,
                    'median': interp(eval_depths),
                    'lower_ci': interp(eval_depths) - 1.96 * np.nanmean(errors),
                    'upper_ci': interp(eval_depths) + 1.96 * np.nanmean(errors),
                    'raw_depths': depths,
                    'raw_ages': ages,
                    'raw_errors': errors,
                    'method': 'Linear'
                }

            elif method == "Spline":
                spline = PchipInterpolator(depths, ages)
                eval_depths = np.linspace(np.min(depths), np.max(depths), 100)

                result = {
                    'depths': eval_depths,
                    'median': spline(eval_depths),
                    'lower_ci': spline(eval_depths) - 1.96 * np.nanmean(errors),
                    'upper_ci': spline(eval_depths) + 1.96 * np.nanmean(errors),
                    'raw_depths': depths,
                    'raw_ages': ages,
                    'raw_errors': errors,
                    'method': 'Spline'
                }

            elif method == "Polynomial":
                degree = self.poly_degree_var.get()
                coeffs = np.polyfit(depths, ages, degree, w=1/errors)
                poly = np.poly1d(coeffs)
                eval_depths = np.linspace(np.min(depths), np.max(depths), 100)

                result = {
                    'depths': eval_depths,
                    'median': poly(eval_depths),
                    'lower_ci': poly(eval_depths) - 1.96 * np.nanmean(errors),
                    'upper_ci': poly(eval_depths) + 1.96 * np.nanmean(errors),
                    'raw_depths': depths,
                    'raw_ages': ages,
                    'raw_errors': errors,
                    'method': f'Polynomial (deg {degree})'
                }

            # Add accumulation rates
            if result:
                rates = np.gradient(result['median'], result['depths'])
                rates = np.abs(rates)
                result['acc_rates'] = rates

                # Find change points (local maxima in rate of change)
                rate_changes = np.gradient(rates, result['depths'])
                change_points = np.where(np.abs(rate_changes) > np.std(rate_changes) * 2)[0]
                result['change_points'] = result['depths'][change_points] if len(change_points) > 0 else []

            if self.cancelled:
                return

            self._update_progress(90, "Rendering enhanced plots...")
            self.age_model = result
            self.window.after(0, lambda: self._update_enhanced_results_ui(result))

        except Exception as e:
            traceback.print_exc()
            if not self.cancelled:
                self.window.after(0, lambda: self._update_status(f"❌ Error: {str(e)}", "error"))
        finally:
            self.window.after(0, self._reset_processing_ui)

    def _update_progress(self, value, message):
        """Update progress bar"""
        if not self.cancelled and self.window:
            self.window.after(0, lambda: self.progress.configure(value=value))
            self.window.after(0, lambda: self._update_status(message, "info"))

    def _reset_processing_ui(self):
        """Reset UI after processing"""
        self.is_processing = False
        self.model_btn.config(state=tk.NORMAL, text="⏳ Run Model")
        self.progress['value'] = 0

    def _generate_mcmc_diagnostics(self, chain):
        """Generate MCMC diagnostic plots"""
        if chain is None:
            return

        self.mcmc_ax1.clear()
        self.mcmc_ax2.clear()
        self.mcmc_ax3.clear()
        self.mcmc_ax4.clear()

        # Trace plots
        n_walkers, n_steps, n_dim = chain.shape

        for i in range(min(n_walkers, 10)):  # Plot first 10 walkers
            self.mcmc_ax1.plot(chain[i, :, 0], alpha=0.3, lw=0.5)
        self.mcmc_ax1.set_title('Acc Rate Trace')
        self.mcmc_ax1.set_xlabel('Step')
        self.mcmc_ax1.set_ylabel('Acc Rate')

        for i in range(min(n_walkers, 10)):
            self.mcmc_ax2.plot(chain[i, :, 1], alpha=0.3, lw=0.5)
        self.mcmc_ax2.set_title('Memory Trace')
        self.mcmc_ax2.set_xlabel('Step')
        self.mcmc_ax2.set_ylabel('Memory')

        # Histograms
        samples = chain.reshape(-1, n_dim)
        self.mcmc_ax3.hist(samples[:, 0], bins=50, alpha=0.7, color='blue')
        self.mcmc_ax3.set_title('Acc Rate Distribution')
        self.mcmc_ax3.set_xlabel('Acc Rate')

        self.mcmc_ax4.hist(samples[:, 1], bins=50, alpha=0.7, color='green')
        self.mcmc_ax4.set_title('Memory Distribution')
        self.mcmc_ax4.set_xlabel('Memory')

        self.mcmc_figure.tight_layout()
        self.mcmc_canvas.draw()

    def _generate_corner_plot(self, samples):
        """Generate corner plot of parameters"""
        if not HAS_EMCEE or samples is None:
            return

        self.corner_figure.clear()
        figure = corner.corner(
            samples,
            labels=['Acc Rate (yr/cm)', 'Memory'],
            quantiles=[0.16, 0.5, 0.84],
            show_titles=True,
            title_kwargs={"fontsize": 12},
            fig=self.corner_figure
        )
        self.corner_canvas.draw()

    def _update_enhanced_results_ui(self, result):
        """Update UI with enhanced results"""
        if result is None:
            return

        # Clear and plot age-depth
        self.ax.clear()

        # Confidence band
        if 'lower_ci' in result and 'upper_ci' in result:
            self.ax.fill_betweenx(result['depths'],
                                 result['lower_ci'],
                                 result['upper_ci'],
                                 alpha=0.3, color='#3498db',
                                 label=f'{int(self.confidence_var.get()*100)}% CI')

        # Model
        self.ax.plot(result['median'], result['depths'], 'b-', linewidth=2, label='Model')

        # Data points
        self.ax.errorbar(result['raw_ages'], result['raw_depths'],
                        xerr=result['raw_errors'] * 1.96,
                        fmt='o', color='#e74c3c', capsize=3, markersize=6,
                        label=f'Dates (n={len(result["raw_depths"])})')

        # Mark change points if any
        if 'change_points' in result and len(result['change_points']) > 0:
            for cp in result['change_points']:
                self.ax.axhline(y=cp, color='purple', linestyle='--', alpha=0.5, linewidth=1)
            self.ax.text(0.02, 0.02, f'Change points: {len(result["change_points"])}',
                        transform=self.ax.transAxes, fontsize=8, color='purple')

        self.ax.invert_yaxis()
        self.ax.set_xlabel('Age (cal BP)')
        self.ax.set_ylabel(f'{self.depth_var.get()} (cm)')
        self.ax.set_title(f'Age-Depth Model: {result["method"]}')
        self.ax.legend(loc='lower right')
        self.ax.grid(True, alpha=0.3)

        self.figure.tight_layout()
        self.canvas.draw()

        # Calibration plot
        if self.calibration_results:
            self.cal_ax.clear()
            colors = plt.cm.Set1(np.linspace(0, 1, min(8, len(self.calibration_results))))

            for i, cal in enumerate(self.calibration_results[:8]):
                prob = cal['probability']
                if prob is not None:
                    self.cal_ax.plot(prob[:, 1], prob[:, 0],
                                   color=colors[i], alpha=0.7, linewidth=1.5,
                                   label=f'Sample {i+1}: {cal["median"]:.0f} cal BP')

            curve_name = self.curve_var.get()
            self.cal_ax.set_xlabel('Probability density')
            self.cal_ax.set_ylabel('Calibrated age (cal BP)')
            self.cal_ax.set_title(f'{curve_name} Calibration')
            self.cal_ax.legend(fontsize=8)
            self.cal_ax.grid(True, alpha=0.3)

            self.cal_figure.tight_layout()
            self.cal_canvas.draw()

        # Enhanced statistics
        stats = f"{'='*70}\n"
        stats += f"ENHANCED CHRONOLOGICAL DATING RESULTS v8.0\n"
        stats += f"{'='*70}\n\n"

        stats += f"Model: {result['method']}\n"
        stats += f"Dates: {len(result['raw_ages'])}\n"
        stats += f"Depth range: {np.min(result['depths']):.1f} - {np.max(result['depths']):.1f} cm\n"
        stats += f"Age range: {np.min(result['median']):.0f} - {np.max(result['median']):.0f} cal BP\n"
        stats += f"Confidence: {int(self.confidence_var.get()*100)}%\n\n"

        if 'acc_rates' in result:
            stats += f"SEDIMENTATION RATES\n"
            stats += f"{'-'*50}\n"
            stats += f"  Mean: {np.nanmean(result['acc_rates']):.2f} yr/cm\n"
            stats += f"  Median: {np.nanmedian(result['acc_rates']):.2f} yr/cm\n"
            stats += f"  Std: {np.nanstd(result['acc_rates']):.2f} yr/cm\n"
            stats += f"  Range: {np.nanmin(result['acc_rates']):.2f} - {np.nanmax(result['acc_rates']):.2f} yr/cm\n"

            if 'change_points' in result and len(result['change_points']) > 0:
                stats += f"\n  Change points at depths (cm): "
                stats += ', '.join([f'{cp:.1f}' for cp in result['change_points'][:5]])
                if len(result['change_points']) > 5:
                    stats += f' ... ({len(result["change_points"])-5} more)'
                stats += '\n'

        if self.calibration_results:
            stats += f"\nCALIBRATION\n"
            stats += f"{'-'*50}\n"
            stats += f"  Curve: {self.curve_var.get()}\n"
            stats += f"  ΔR: {self.deltaR_var.get()} ± {self.deltaR_error_var.get()} yr\n"
            stats += f"  Samples calibrated: {len(self.calibration_results)}\n"

            # Calibration statistics
            cal_ages = [c['median'] for c in self.calibration_results]
            stats += f"  Calibrated ages: {np.min(cal_ages):.0f} - {np.max(cal_ages):.0f} cal BP\n"
            stats += f"  Mean calibrated age: {np.mean(cal_ages):.0f} ± {np.std(cal_ages):.0f} yr\n"

        # MCMC diagnostics if available
        if self.bayesian_model and hasattr(self.bayesian_model, 'acceptance'):
            stats += f"\nMCMC DIAGNOSTICS\n"
            stats += f"{'-'*50}\n"
            stats += f"  Acceptance fraction: {self.bayesian_model.acceptance:.3f}\n"
            stats += f"  Walkers: {self.mcmc_walkers_var.get()}\n"
            stats += f"  Steps: {self.mcmc_steps_var.get()}\n"
            stats += f"  Burn-in: {self.mcmc_burn_var.get()}\n"

            if self.mcmc_samples is not None:
                acc_samples = self.mcmc_samples[:, 0]
                mem_samples = self.mcmc_samples[:, 1] if self.mcmc_samples.shape[1] > 1 else None
                stats += f"\n  Acc rate posterior: {np.median(acc_samples):.2f} "
                stats += f"[{np.percentile(acc_samples, 16):.2f}, {np.percentile(acc_samples, 84):.2f}] yr/cm\n"
                if mem_samples is not None:
                    stats += f"  Memory posterior: {np.median(mem_samples):.3f} "
                    stats += f"[{np.percentile(mem_samples, 16):.3f}, {np.percentile(mem_samples, 84):.3f}]\n"

        # Parallel processing info
        parallel_setting = self.parallel_var.get()
        n_threads = self.PARALLEL_OPTIONS.get(parallel_setting, 1)
        if n_threads == "Max" or n_threads == multiprocessing.cpu_count():
            n_threads = multiprocessing.cpu_count()

        stats += f"\nPERFORMANCE\n"
        stats += f"{'-'*50}\n"
        elapsed = time.time() - self._start_time if self._start_time else 0
        stats += f"  Processing time: {elapsed:.1f}s\n"
        stats += f"  Parallel threads: {n_threads}\n"
        stats += f"  emcee available: {'Yes' if HAS_EMCEE else 'No'}\n"
        stats += f"  joblib available: {'Yes' if HAS_JOBLIB else 'No'}\n"

        self.stats_text.delete(1.0, tk.END)
        self.stats_text.insert(1.0, stats)

        self._update_status(f"✅ Completed {result['method']} in {elapsed:.1f}s", "success")

        # Switch to appropriate tab based on method
        if self.method_var.get() == "Bayesian MCMC" and HAS_EMCEE:
            self.notebook.select(3)  # Corner plot tab
        else:
            self.notebook.select(0)  # Age-depth tab

    # ============= EXPORT =============

    def _export_results(self):
        """Export enhanced results"""
        if self.age_model is None:
            messagebox.showwarning("No Results", "Run age-depth model first!")
            return

        filename = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[
                ("CSV files", "*.csv"),
                ("PNG files", "*.png"),
                ("PDF files", "*.pdf"),
                ("NPZ files (MCMC)", "*.npz"),
                ("All files", "*.*")
            ]
        )

        if filename:
            try:
                if filename.endswith('.csv'):
                    # Export age-depth model
                    df = pd.DataFrame({
                        'Depth_cm': self.age_model['depths'],
                        'Age_calBP_median': self.age_model['median'],
                        'Age_calBP_lower': self.age_model['lower_ci'],
                        'Age_calBP_upper': self.age_model['upper_ci']
                    })

                    if 'acc_rates' in self.age_model:
                        df['Sedimentation_rate_yr_per_cm'] = self.age_model['acc_rates']

                    df.to_csv(filename, index=False)

                    # Export calibration if available
                    if self.calibration_results:
                        cal_filename = filename.replace('.csv', '_calibration.csv')
                        cal_data = []
                        for i, cal in enumerate(self.calibration_results):
                            cal_data.append({
                                'Sample': i+1,
                                'Raw_14C_age': cal['raw_age'],
                                'Raw_14C_error': cal['raw_error'],
                                'DeltaR': cal['deltaR'],
                                'Corrected_age': cal['corrected_age'],
                                'Calibrated_age_median': cal['median'],
                                'Calibrated_age_mean': cal['mean'],
                                'Calibrated_age_mode': cal['mode'],
                                'Calibrated_std': cal['std'],
                                'HPD_2sigma_min': cal['hpd_2sigma'][0],
                                'HPD_2sigma_max': cal['hpd_2sigma'][1],
                                'Curve': cal['curve']
                            })
                        pd.DataFrame(cal_data).to_csv(cal_filename, index=False)

                    # Export MCMC samples if available
                    if self.mcmc_samples is not None:
                        mcmc_filename = filename.replace('.csv', '_mcmc_samples.npz')
                        np.savez(mcmc_filename, samples=self.mcmc_samples)

                elif filename.endswith('.npz'):
                    # Export MCMC samples
                    if self.mcmc_samples is not None:
                        np.savez(filename, samples=self.mcmc_samples)
                    else:
                        messagebox.showwarning("No MCMC", "No MCMC samples to export")
                        return

                else:
                    # Export figure
                    self.figure.savefig(filename, dpi=300, bbox_inches='tight')

                    # Also save corner plot if exists
                    if self.corner_plot_var.get() and HAS_EMCEE and hasattr(self, 'corner_figure'):
                        corner_filename = filename.replace('.png', '_corner.png').replace('.pdf', '_corner.pdf')
                        self.corner_figure.savefig(corner_filename, dpi=300, bbox_inches='tight')

                self._update_status(f"✅ Exported to {os.path.basename(filename)}", "success")

            except Exception as e:
                self._update_status(f"❌ Export failed: {str(e)}", "error")


# ============================================================================
# PLUGIN SETUP
# ============================================================================

def setup_plugin(main_app):
    """Plugin setup function - returns enhanced plugin instance"""
    plugin = EnhancedDatingIntegrationPlugin(main_app)
    return plugin
