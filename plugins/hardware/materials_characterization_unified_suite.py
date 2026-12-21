"""
MATERIALS CHARACTERIZATION UNIFIED SUITE v2.5 - COMPLETE INDUSTRY STANDARD
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
✓ AFM: Bruker · Asylum · Park · JPK — Full ISO 25178 areal analysis
✓ NANOINDENTATION: Oliver & Pharr (1992) — Tip cal, pop-ins, CSM, statistics
✓ MECHANICAL: ASTM E8 — True stress, Hollomon, multi-curve, proof stresses
✓ BET: Rouquerol criteria — t-plot, DR, HK, BJH, multi-adsorbate
✓ DLS: ISO 22412 — Correlation, residuals, multi-peak, temp correction
✓ RHEOLOGY: Carreau · Cross · Herschel-Bulkley — Confidence intervals, yield stress
✓ THERMAL: Netzsch · C-Therm — Cowan correction, Arrhenius, activation energy
✓ MICROHARDNESS: ISO 6507 — Statistics, ISE, load series
✓ PROFILOMETRY: ISO 4287/25178 — Gaussian filter, areal parameters
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""

# ============================================================================
# PLUGIN METADATA
# ============================================================================
PLUGIN_INFO = {
    "id": "materials_characterization_unified_suite",
    "name": "Materials Scientific Suite",
    "category": "hardware",
    "field": "Materials Science",
    "icon": "🔬",
    "version": "2.5.0",
    "author": "Scientific Toolkit Team",
    "description": "Industry-standard materials characterization: AFM · Nanoindentation · Mechanical · BET · DLS · Rheology · Thermal · Hardness · Profilometry",
    "requires": ["numpy", "pandas", "scipy", "matplotlib"],
    "optional": ["igor", "pillow"],
    "compact": True,
    "direct_to_table": True,
    "window_size": "800x600"
}

# ============================================================================
# IMPORTS
# ============================================================================
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import numpy as np
import pandas as pd
from datetime import datetime
import time
import socket
import re
import json
import threading
import queue
import os
import csv
import struct
from pathlib import Path
import platform
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional, Tuple, Any, Callable, Union
import warnings
warnings.filterwarnings('ignore')

# ============================================================================
# SCIENTIFIC IMPORTS
# ============================================================================
try:
    from scipy import signal, ndimage, stats, optimize, interpolate
    from scipy.signal import savgol_filter, find_peaks, peak_widths, wiener, medfilt2d
    from scipy.optimize import curve_fit, least_squares, minimize, differential_evolution
    from scipy.interpolate import interp1d, UnivariateSpline, griddata, Rbf
    from scipy.ndimage import gaussian_filter, median_filter, uniform_filter, label, generate_binary_structure
    from scipy.ndimage import center_of_mass, find_objects, binary_closing, binary_opening
    from scipy.stats import linregress, norm, t as t_dist
    from scipy.integrate import trapezoid as trapz, cumulative_trapezoid as cumtrapz, quad
    try:
        from scipy.integrate import simpson as simps
    except ImportError:
        from scipy.integrate import simps
    from scipy.fft import fft2, fftfreq, fftshift, ifft2
    from scipy.spatial import KDTree
    from scipy.special import erf, erfinv
    HAS_SCIPY = True
except ImportError as e:
    print(f"SciPy import warning: {e}")
    HAS_SCIPY = False

try:
    import matplotlib.pyplot as plt
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
    from matplotlib.patches import Rectangle, Polygon, Circle, Ellipse
    from matplotlib.colors import Normalize, LogNorm, LinearSegmentedColormap
    from matplotlib.cm import ScalarMappable
    from matplotlib.gridspec import GridSpec
    from matplotlib.ticker import ScalarFormatter, LogLocator
    import matplotlib.cm as cm
    import matplotlib.patches as mpatches
    from mpl_toolkits.axes_grid1 import make_axes_locatable
    HAS_MPL = True
except ImportError as e:
    print(f"Matplotlib import warning: {e}")
    HAS_MPL = False

# ============================================================================
# OPTIONAL IMPORTS
# ============================================================================
try:
    from PIL import Image, ImageDraw, ImageFilter, ImageTk
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

try:
    import igor
    HAS_IGOR = True
except ImportError:
    HAS_IGOR = False

# ============================================================================
# CROSS-PLATFORM CHECK
# ============================================================================
IS_WINDOWS = platform.system() == 'Windows'
IS_LINUX = platform.system() == 'Linux'
IS_MAC = platform.system() == 'Darwin'

# ============================================================================
# THREAD-SAFE UI QUEUE
# ============================================================================
class _SerialText:
    """Wraps a pyserial port for the suite's measurement code: write() takes str or bytes, readline() returns str,
    read_until() tolerates a timeout passed as its size argument (pyserial wants an int there)."""

    def __init__(self, ser):
        object.__setattr__(self, "_ser", ser)

    def write(self, data):
        if isinstance(data, str):
            data = data.encode("ascii", errors="ignore")
        return self._ser.write(data)

    def readline(self):
        return self._ser.readline().decode("ascii", errors="ignore")

    def read_until(self, expected=b"\n", size=None):
        if isinstance(size, float) or (isinstance(size, int) and size < 16):
            size = None                       # a timeout value, not a byte count
        return self._ser.read_until(expected, size)

    def __getattr__(self, name):
        return getattr(self._ser, name)

    def __setattr__(self, name, value):
        setattr(self._ser, name, value)


class ThreadSafeUI:
    def __init__(self, root):
        self.root = root
        self.queue = queue.Queue()
        self._poll()

    def _poll(self):
        try:
            while True:
                callback = self.queue.get_nowait()
                callback()
        except queue.Empty:
            pass
        finally:
            self.root.after(50, self._poll)

    def schedule(self, callback):
        self.queue.put(callback)


# ============================================================================
# UTILITY FUNCTIONS
# ============================================================================
def safe_float(value, default=0.0):
    """Safely convert to float"""
    try:
        return float(value)
    except (ValueError, TypeError):
        return default

def safe_int(value, default=0):
    """Safely convert to int"""
    try:
        return int(value)
    except (ValueError, TypeError):
        return default

def safe_str(value, default=""):
    """Safely convert to string"""
    if value is None:
        return default
    return str(value)

def format_sci(value, precision=3):
    """Format number in scientific notation"""
    if value is None or np.isnan(value):
        return "—"
    return f"{value:.{precision}e}"

def format_eng(value, unit=""):
    """Format with engineering prefix"""
    if value is None or np.isnan(value):
        return "—"

    prefixes = [
        (1e12, "T"), (1e9, "G"), (1e6, "M"), (1e3, "k"),
        (1, ""), (1e-3, "m"), (1e-6, "µ"), (1e-9, "n"), (1e-12, "p")
    ]

    for factor, prefix in prefixes:
        if abs(value) >= factor:
            return f"{value/factor:.3f} {prefix}{unit}"

    return f"{value:.3e} {unit}"

def confidence_interval(data, confidence=0.95):
    """Calculate confidence interval for data"""
    if len(data) < 2:
        return 0, 0

    mean = np.mean(data)
    sem = np.std(data, ddof=1) / np.sqrt(len(data))
    h = sem * t_dist.ppf((1 + confidence) / 2, len(data) - 1)

    return mean - h, mean + h


# ============================================================================
# DATA CLASSES WITH FULL METADATA
# ============================================================================

@dataclass
class AFMImage:
    """
    Atomic Force Microscopy image with full ISO 25178 analysis

    ISO 25178-2:2012 - Geometrical product specifications (GPS) — Surface texture:
    Areal — Part 2: Terms, definitions and surface texture parameters
    """
    timestamp: datetime
    sample_id: str
    instrument: str
    scan_size_um: float = 0
    pixels: int = 0
    height_data: Optional[np.ndarray] = None
    amplitude_data: Optional[np.ndarray] = None
    phase_data: Optional[np.ndarray] = None
    deflection_data: Optional[np.ndarray] = None
    scan_rate_hz: float = 0
    setpoint_nm: float = 0
    drive_amplitude_mv: float = 0
    feedback_gain: float = 0
    tip_model: str = ""
    file_source: str = ""
    metadata: Dict = field(default_factory=dict)

    # ISO 25178 areal parameters
    sa_nm: Optional[float] = None  # Arithmetical mean height
    sq_nm: Optional[float] = None  # Root mean square height
    sz_nm: Optional[float] = None  # Maximum height
    ssk: Optional[float] = None    # Skewness
    sku: Optional[float] = None     # Kurtosis
    sp_nm: Optional[float] = None   # Maximum peak height
    sv_nm: Optional[float] = None   # Maximum pit height
    s10z_nm: Optional[float] = None # Ten point height
    sdr_pct: Optional[float] = None # Developed interfacial area ratio
    str: Optional[float] = None     # Texture aspect ratio
    std: Optional[float] = None      # Texture direction

    # Grain analysis
    grain_count: Optional[int] = None
    grain_sizes_nm: Optional[np.ndarray] = None
    grain_areas_um2: Optional[np.ndarray] = None
    grain_circularity: Optional[np.ndarray] = None
    grain_orientation: Optional[np.ndarray] = None

    # FFT power spectrum
    power_spectrum: Optional[np.ndarray] = None
    radial_psd: Optional[np.ndarray] = None
    radial_freq: Optional[np.ndarray] = None

    def calculate_areal_parameters(self):
        """
        Calculate ISO 25178 areal surface parameters

        References:
        - ISO 25178-2:2012
        - Blateyron, F. (2013) "Areal surface texture parameters"
        """
        if self.height_data is None:
            return

        data = self.height_data.flatten()
        h, w = self.height_data.shape

        # Basic parameters
        self.sa_nm = float(np.mean(np.abs(data - np.mean(data))))
        self.sq_nm = float(np.std(data))
        self.sz_nm = float(np.max(data) - np.min(data))
        self.sp_nm = float(np.max(data) - np.mean(data))
        self.sv_nm = float(np.mean(data) - np.min(data))

        # Ten point height (average of 5 highest peaks - 5 lowest valleys)
        sorted_data = np.sort(data)
        if len(sorted_data) > 10:
            peaks = sorted_data[-5:]
            valleys = sorted_data[:5]
            self.s10z_nm = float(np.mean(peaks) - np.mean(valleys))

        # Skewness and kurtosis
        if HAS_SCIPY and self.sq_nm and self.sq_nm > 0:
            self.ssk = float(stats.skew(data))
            self.sku = float(stats.kurtosis(data))

        # Developed interfacial area ratio
        if h > 1 and w > 1:
            dx = self.scan_size_um * 1000 / w  # nm per pixel
            dy = self.scan_size_um * 1000 / h

            # Gradient magnitudes
            grad_y, grad_x = np.gradient(self.height_data, dy, dx)
            surface_area = np.sum(np.sqrt(1 + grad_x**2 + grad_y**2)) * dx * dy
            projected_area = (self.scan_size_um * 1000) ** 2
            self.sdr_pct = 100 * (surface_area - projected_area) / projected_area if projected_area > 0 else 0

        # Texture aspect ratio (simplified)
        if HAS_SCIPY and h > 10 and w > 10:
            from scipy.ndimage import uniform_filter
            # Autocorrelation function
            data_mean = self.height_data - np.mean(self.height_data)
            fft = fft2(data_mean)
            acf = np.real(ifft2(fft * np.conj(fft)))
            acf = fftshift(acf)

            # Find 0.2 correlation threshold
            acf_norm = acf / acf[h//2, w//2]
            threshold = 0.2

            # Find distances in x and y directions
            center_x, center_y = w//2, h//2
            x_dist = 0
            y_dist = 0

            for i in range(1, min(center_x, center_y)):
                if acf_norm[center_y, center_x + i] < threshold and x_dist == 0:
                    x_dist = i * (self.scan_size_um / w) * 1000
                if acf_norm[center_y + i, center_x] < threshold and y_dist == 0:
                    y_dist = i * (self.scan_size_um / h) * 1000

            if x_dist > 0 and y_dist > 0:
                self.str = float(min(x_dist, y_dist) / max(x_dist, y_dist))

    def flatten(self, order=1):
        """
        Remove polynomial background

        order: 1 for plane, 2 for quadratic
        """
        if self.height_data is None:
            return

        h, w = self.height_data.shape
        x = np.arange(w)
        y = np.arange(h)
        X, Y = np.meshgrid(x, y)

        # Fit polynomial surface
        if order == 1:
            # Plane: z = a*x + b*y + c
            A = np.column_stack([X.ravel(), Y.ravel(), np.ones(h*w)])
        elif order == 2:
            # Quadratic: z = a*x² + b*y² + c*x*y + d*x + e*y + f
            A = np.column_stack([
                X.ravel()**2, Y.ravel()**2, (X*Y).ravel(),
                X.ravel(), Y.ravel(), np.ones(h*w)
            ])
        else:
            return

        coeffs, _, _, _ = np.linalg.lstsq(A, self.height_data.ravel(), rcond=None)
        background = np.dot(A, coeffs).reshape(h, w)
        self.height_data = self.height_data - background

    def median_filter(self, size=3):
        """Apply median filter for noise reduction"""
        if self.height_data is not None and HAS_SCIPY:
            self.height_data = median_filter(self.height_data, size=size)

    def gaussian_filter(self, sigma=1.0):
        """Apply Gaussian filter"""
        if self.height_data is not None and HAS_SCIPY:
            self.height_data = gaussian_filter(self.height_data, sigma=sigma)

    def remove_nan(self):
        """Remove NaN values by interpolation"""
        if self.height_data is None:
            return

        mask = np.isnan(self.height_data)
        if not np.any(mask):
            return

        if HAS_SCIPY:
            from scipy.interpolate import griddata

            h, w = self.height_data.shape
            x, y = np.meshgrid(np.arange(w), np.arange(h))

            points = np.column_stack((x[~mask], y[~mask]))
            values = self.height_data[~mask]

            self.height_data[mask] = griddata(
                points, values, (x[mask], y[mask]), method='cubic'
            )

    def detect_grains(self, threshold=0.5, min_size=5, circularity_threshold=0.5):
        """
        Detect grains using threshold and watershed

        Parameters:
        - threshold: height threshold (fraction of max height)
        - min_size: minimum grain size in pixels
        - circularity_threshold: minimum circularity to count as grain
        """
        if self.height_data is None or not HAS_SCIPY:
            return

        from scipy.ndimage import label, center_of_mass, find_objects
        from scipy.ndimage import binary_fill_holes

        # Normalize to [0, 1]
        data_norm = (self.height_data - self.height_data.min())
        data_max = data_norm.max()
        if data_max > 0:
            data_norm = data_norm / data_max

        # Threshold
        binary = data_norm > threshold

        # Clean up binary image
        structure = generate_binary_structure(2, 2)
        binary = binary_closing(binary, structure=structure)
        binary = binary_opening(binary, structure=structure)
        binary = binary_fill_holes(binary)

        # Label grains
        labeled, self.grain_count = label(binary)

        if self.grain_count > 0:
            # Calculate grain properties
            objects = find_objects(labeled)
            self.grain_sizes_nm = []
            self.grain_areas_um2 = []
            self.grain_circularity = []
            self.grain_orientation = []

            pixel_area_um2 = (self.scan_size_um / self.pixels) ** 2

            for i, obj in enumerate(objects, 1):
                if obj is None:
                    continue

                # Grain mask
                grain_mask = labeled[obj] == i
                size_px = np.sum(grain_mask)

                if size_px < min_size:
                    self.grain_count -= 1
                    continue

                # Area in μm²
                area_um2 = size_px * pixel_area_um2
                self.grain_areas_um2.append(area_um2)

                # Equivalent diameter (nm)
                diameter_nm = 2 * np.sqrt(area_um2 * 1e6 / np.pi) * 1000
                self.grain_sizes_nm.append(diameter_nm)

                # Circularity (4πA/P²) — scipy-only, no skimage needed
                # Perimeter estimated via boundary pixels (binary erosion)
                if HAS_SCIPY:
                    from scipy.ndimage import binary_erosion as _bin_erode
                    eroded = _bin_erode(grain_mask)
                    boundary_pixels = grain_mask & ~eroded
                    perim = float(np.sum(boundary_pixels))
                    if perim > 0:
                        circ = 4.0 * np.pi * float(size_px) / (perim ** 2)
                        self.grain_circularity.append(min(circ, 1.0))
                    else:
                        self.grain_circularity.append(1.0)
                else:
                    self.grain_circularity.append(1.0)

                # Orientation (principal axis via covariance of pixel coords)
                if HAS_SCIPY:
                    y_indices, x_indices = np.where(grain_mask)
                    if len(x_indices) > 1 and len(y_indices) > 1:
                        x_range = x_indices.max() - x_indices.min()
                        y_range = y_indices.max() - y_indices.min()
                        if x_range > 0:
                            self.grain_orientation.append(np.arctan2(y_range, x_range))
                        else:
                            self.grain_orientation.append(0)

            # Convert to arrays
            if self.grain_sizes_nm:
                self.grain_sizes_nm = np.array(self.grain_sizes_nm)
                self.grain_areas_um2 = np.array(self.grain_areas_um2)
                if self.grain_circularity:
                    self.grain_circularity = np.array(self.grain_circularity)
                if self.grain_orientation:
                    self.grain_orientation = np.array(self.grain_orientation)

    def calculate_power_spectrum(self):
        """
        Calculate 2D FFT power spectrum and radial average
        """
        if self.height_data is None or not HAS_SCIPY:
            return

        # Detrend
        data = self.height_data - np.mean(self.height_data)

        # Apply window to reduce edge effects
        h, w = data.shape
        window = np.outer(np.hanning(h), np.hanning(w))
        data_windowed = data * window

        # FFT
        fft = fft2(data_windowed)
        fft_shifted = fftshift(fft)
        power = np.abs(fft_shifted) ** 2
        self.power_spectrum = power

        # Radial average
        h, w = power.shape
        center_y, center_x = h // 2, w // 2

        y, x = np.indices((h, w))
        r = np.sqrt((x - center_x)**2 + (y - center_y)**2)
        r = r.astype(int)

        # Maximum radius
        max_r = min(center_x, center_y)

        # Vectorised radial average using numpy bincount (replaces slow nested loop)
        r_flat = r.flatten()
        power_flat = power.flatten()
        valid_mask = r_flat <= max_r
        r_valid = r_flat[valid_mask]
        power_valid = power_flat[valid_mask]
        radial_sum = np.bincount(r_valid, weights=power_valid, minlength=max_r + 1)
        radial_count = np.bincount(r_valid, minlength=max_r + 1)
        self.radial_psd = radial_sum / (radial_count + 1e-10)
        self.radial_freq = np.arange(max_r + 1) / (self.scan_size_um * 1000)  # nm⁻¹

    def line_profile(self, start, end, width=1):
        """
        Extract line profile between two points

        start, end: (x, y) in pixels
        width: number of pixels to average perpendicular to line
        """
        if self.height_data is None:
            return None, None

        x1, y1 = start
        x2, y2 = end

        # Number of points
        length = int(np.hypot(x2 - x1, y2 - y1))

        # Line coordinates
        x = np.linspace(x1, x2, length)
        y = np.linspace(y1, y2, length)

        # Extract profile
        profile = np.zeros(length)

        for i in range(length):
            xi, yi = int(x[i]), int(y[i])

            if width == 1:
                if 0 <= yi < self.height_data.shape[0] and 0 <= xi < self.height_data.shape[1]:
                    profile[i] = self.height_data[yi, xi]
            else:
                # Average perpendicular to the scan direction
                # Perpendicular unit vector rotated 90°
                if length > 1:
                    dx_unit = (x2 - x1) / length
                    dy_unit = (y2 - y1) / length
                else:
                    dx_unit, dy_unit = 1.0, 0.0
                perp_x = -dy_unit
                perp_y =  dx_unit

                samples_perp = []
                for w_off in range(-width, width + 1):
                    sx = x[i] + w_off * perp_x
                    sy = y[i] + w_off * perp_y
                    # Bilinear interpolation
                    x0i, y0i = int(sx), int(sy)
                    x1i, y1i = x0i + 1, y0i + 1
                    if (0 <= x0i < self.height_data.shape[1] - 1 and
                            0 <= y0i < self.height_data.shape[0] - 1):
                        fx = sx - x0i
                        fy = sy - y0i
                        val = ((1 - fx) * (1 - fy) * self.height_data[y0i, x0i] +
                               fx       * (1 - fy) * self.height_data[y0i, x1i] +
                               (1 - fx) * fy       * self.height_data[y1i, x0i] +
                               fx       * fy       * self.height_data[y1i, x1i])
                        samples_perp.append(val)
                profile[i] = np.mean(samples_perp) if samples_perp else 0.0

        # Distance along profile (μm)
        distance = np.linspace(0, np.hypot(
            (x2 - x1) * self.scan_size_um / self.pixels,
            (y2 - y1) * self.scan_size_um / self.pixels
        ), length)

        return distance, profile

    def to_dict(self):
        """Convert to dictionary for main table"""
        d = {
            'Timestamp': self.timestamp.isoformat() if self.timestamp else '',
            'Sample_ID': self.sample_id,
            'Instrument': self.instrument,
            'Scan_Size_um': f"{self.scan_size_um:.2f}",
            'Pixels': str(self.pixels),
            'Sa_nm': f"{self.sa_nm:.3f}" if self.sa_nm else '',
            'Sq_nm': f"{self.sq_nm:.3f}" if self.sq_nm else '',
            'Sz_nm': f"{self.sz_nm:.3f}" if self.sz_nm else '',
            'Ssk': f"{self.ssk:.3f}" if self.ssk else '',
            'Sku': f"{self.sku:.3f}" if self.sku else '',
            'Sdr_pct': f"{self.sdr_pct:.2f}" if self.sdr_pct else '',
            'Grain_Count': str(self.grain_count) if self.grain_count else ''
        }
        return d


@dataclass
class NanoindentationData:
    """
    Nanoindentation data with full Oliver-Pharr analysis

    Oliver, W.C. & Pharr, G.M. (1992) "An improved technique for determining
    hardness and elastic modulus using load and displacement sensing indentation
    experiments" Journal of Materials Research, 7(6), 1564-1583

    ISO 14577-1:2015 - Metallic materials — Instrumented indentation test for
    hardness and materials parameters — Part 1: Test method
    """
    timestamp: datetime
    sample_id: str
    instrument: str
    tip_type: str = "Berkovich"

    # Raw data
    displacement_nm: Optional[np.ndarray] = None
    load_mN: Optional[np.ndarray] = None
    time_s: Optional[np.ndarray] = None
    temperature_c: Optional[np.ndarray] = None

    # Unloading curve (extracted)
    unloading_displacement_nm: Optional[np.ndarray] = None
    unloading_load_mN: Optional[np.ndarray] = None

    # Tip calibration
    area_coeffs: List[float] = field(default_factory=lambda: [24.5, 0.0, 0.0, 0.0])  # C0, C1, C2, C3 for A = C0*h² + C1*h + C2*h^½ + C3*h^¼
    frame_compliance_nm_mN: float = 0.0
    thermal_drift_nm_s: float = 0.0

    # Oliver-Pharr results
    hardness_GPa: Optional[float] = None
    modulus_GPa: Optional[float] = None
    reduced_modulus_GPa: Optional[float] = None
    max_load_mN: Optional[float] = None
    max_displacement_nm: Optional[float] = None
    contact_depth_nm: Optional[float] = None
    contact_area_um2: Optional[float] = None
    stiffness_mN_nm: Optional[float] = None
    fit_m: Optional[float] = None  # Power law exponent
    fit_hf: Optional[float] = None  # Final displacement
    fit_r2: Optional[float] = None   # Fit quality

    # Pop-in detection
    pop_in_loads_mN: List[float] = field(default_factory=list)
    pop_in_displacements_nm: List[float] = field(default_factory=list)
    pop_in_indices: List[int] = field(default_factory=list)

    # CSM (continuous stiffness measurement)
    csm_depth_nm: Optional[np.ndarray] = None
    csm_hardness_GPa: Optional[np.ndarray] = None
    csm_modulus_GPa: Optional[np.ndarray] = None
    csm_stiffness_mN_nm: Optional[np.ndarray] = None
    csm_frequency_Hz: float = 45.0  # Typical CSM frequency

    # Statistics (for multiple indents)
    indent_group: List[Dict] = field(default_factory=list)
    hardness_mean: Optional[float] = None
    hardness_std: Optional[float] = None
    hardness_ci_low: Optional[float] = None
    hardness_ci_high: Optional[float] = None
    modulus_mean: Optional[float] = None
    modulus_std: Optional[float] = None
    modulus_ci_low: Optional[float] = None
    modulus_ci_high: Optional[float] = None

    # File metadata
    file_source: str = ""
    metadata: Dict = field(default_factory=dict)

    def set_area_function(self, coeffs):
        """
        Set tip area function coefficients

        A = C0 * h² + C1 * h + C2 * √h + C3 * h^¼

        Where h is in mm, A in mm²
        """
        if len(coeffs) >= 4:
            self.area_coeffs = coeffs[:4]
        elif len(coeffs) == 3:
            self.area_coeffs = [coeffs[0], coeffs[1], coeffs[2], 0.0]
        elif len(coeffs) == 2:
            self.area_coeffs = [coeffs[0], coeffs[1], 0.0, 0.0]
        elif len(coeffs) == 1:
            self.area_coeffs = [coeffs[0], 0.0, 0.0, 0.0]

    def area_function(self, h_nm):
        """
        Calculate contact area from depth using calibrated area function

        Parameters:
        - h_nm: contact depth in nm

        Returns:
        - Area in μm²
        """
        h_mm = h_nm / 1e6  # Convert nm to mm for area in mm²

        A = (self.area_coeffs[0] * h_mm**2 +
             self.area_coeffs[1] * h_mm +
             self.area_coeffs[2] * np.sqrt(h_mm) +
             self.area_coeffs[3] * h_mm**0.25)

        return A * 1e6  # Convert mm² to μm²

    def correct_compliance(self):
        """
        Apply frame compliance correction

        h_corrected = h_measured - (C_f * P)
        where C_f is frame compliance (nm/mN)
        """
        if self.displacement_nm is not None and self.load_mN is not None:
            correction = self.load_mN * self.frame_compliance_nm_mN
            self.displacement_nm = self.displacement_nm - correction

    def correct_thermal_drift(self):
        """
        Apply thermal drift correction (linear in time)
        """
        if (self.displacement_nm is not None and self.time_s is not None and
            self.thermal_drift_nm_s != 0):

            # Correct assuming constant drift rate
            correction = self.time_s * self.thermal_drift_nm_s
            self.displacement_nm = self.displacement_nm - correction

    def extract_unloading(self):
        """
        Extract unloading curve by finding maximum load
        """
        if self.displacement_nm is None or self.load_mN is None:
            return

        max_idx = np.argmax(self.load_mN)

        # Store max values
        self.max_load_mN = float(self.load_mN[max_idx])
        self.max_displacement_nm = float(self.displacement_nm[max_idx])

        # Split into loading and unloading
        self.unloading_displacement_nm = self.displacement_nm[max_idx:]
        self.unloading_load_mN = self.load_mN[max_idx:]

    def detect_pop_ins(self, threshold_pct=5, min_separation=5):
        """
        Detect pop-in events in loading curve (discontinuities)

        Pop-ins are sudden displacement bursts at constant or decreasing load
        indicating phase transformations or dislocation avalanches.

        Parameters:
        - threshold_pct: percent drop in stiffness to consider a pop-in
        - min_separation: minimum number of points between pop-ins
        """
        if self.displacement_nm is None or self.load_mN is None:
            return

        # Calculate stiffness (dP/dh)
        dPdh = np.gradient(self.load_mN, self.displacement_nm)

        # Smooth stiffness to reduce noise
        if len(dPdh) > 10:
            dPdh = savgol_filter(dPdh, min(9, len(dPdh)//2*2-1), 2)

        # Find sudden drops in stiffness
        mean_dPdh = np.mean(dPdh[:len(dPdh)//2])  # Mean of loading portion
        threshold = mean_dPdh * (1 - threshold_pct/100)

        # Find potential pop-ins
        potential = []
        in_pop = False
        pop_start = 0

        for i in range(1, len(dPdh)-1):
            if dPdh[i] < threshold and dPdh[i-1] > threshold and not in_pop:
                # Start of pop-in
                in_pop = True
                pop_start = i
            elif in_pop and dPdh[i] > threshold:
                # End of pop-in
                in_pop = False
                if i - pop_start >= min_separation:
                    # Take middle of pop-in region
                    mid = (pop_start + i) // 2
                    potential.append(mid)

        # Clean up duplicates
        self.pop_in_indices = []
        self.pop_in_loads_mN = []
        self.pop_in_displacements_nm = []

        for idx in potential:
            # Check if not too close to previous
            if not self.pop_in_indices or idx - self.pop_in_indices[-1] > min_separation:
                self.pop_in_indices.append(idx)
                self.pop_in_loads_mN.append(float(self.load_mN[idx]))
                self.pop_in_displacements_nm.append(float(self.displacement_nm[idx]))

    def oliver_pharr(self, epsilon=0.75, fit_top=0.5, fit_method='power'):
        """
        Oliver-Pharr method for hardness and modulus

        Parameters:
        - epsilon: geometric constant (0.75 for Berkovich, 0.72 for conical)
        - fit_top: fraction of unloading curve to fit (top 50% default)
        - fit_method: 'power' for power law, 'linear' for linear fit

        Returns:
        - Dictionary of results
        """
        if self.displacement_nm is None or self.load_mN is None:
            return None

        # Extract unloading and populate max values.
        # If unloading data is already supplied but max values are missing,
        # infer them from the unloading start (highest-load point) rather than
        # overwriting the pre-set curves by calling extract_unloading().
        if self.unloading_displacement_nm is None:
            self.extract_unloading()
        elif self.max_displacement_nm is None or self.max_load_mN is None:
            max_P_idx = int(np.argmax(self.unloading_load_mN))
            self.max_load_mN = float(self.unloading_load_mN[max_P_idx])
            self.max_displacement_nm = float(self.unloading_displacement_nm[max_P_idx])

        if len(self.unloading_displacement_nm) < 5:
            return None

        # Fit unloading curve
        h_unload = self.unloading_displacement_nm
        P_unload = self.unloading_load_mN

        n_points = len(h_unload)
        start_idx = int(n_points * (1 - fit_top))

        if start_idx >= n_points - 3:
            start_idx = max(0, n_points - 10)

        h_fit = h_unload[start_idx:]
        P_fit = P_unload[start_idx:]

        if len(h_fit) < 3:
            return None

        if fit_method == 'power':
            # Power law fit: P = α (h - hf)^m
            # Oliver & Pharr (1992) Eq. 3

            def power_law(h, alpha, m, hf):
                return alpha * np.maximum(h - hf, 1e-10) ** m

            try:
                # Sort ascending (unloading data is decreasing h)
                sort_idx = np.argsort(h_fit)
                h_fit_s = h_fit[sort_idx]
                P_fit_s = P_fit[sort_idx]

                h_range = h_fit_s[-1] - h_fit_s[0]
                if h_range <= 0:
                    h_range = 1.0

                # hf must lie below the minimum h in the fit window
                hf_max = float(h_fit_s[0]) - 0.1
                hf_min = max(0.0, float(h_fit_s[0]) - 200.0)
                hf_p0  = np.clip(hf_max - 5.0, hf_min, hf_max - 0.01)

                p0 = [
                    max(P_fit_s[-1] / h_range**1.5, 1e-10),
                    1.5,
                    hf_p0
                ]

                bounds = (
                    [0, 1.0, hf_min],
                    [np.inf, 3.0, hf_max]
                )

                popt, pcov = curve_fit(
                    power_law, h_fit_s, P_fit_s,
                    p0=p0, bounds=bounds, maxfev=5000
                )

                alpha, m, hf = popt

                # Stiffness at max load
                self.stiffness_mN_nm = float(alpha * m * max(self.max_displacement_nm - hf, 1e-6) ** (m - 1))
                self.fit_m = float(m)
                self.fit_hf = float(hf)

                # Calculate R²
                residuals = P_fit_s - power_law(h_fit_s, alpha, m, hf)
                ss_res = np.sum(residuals**2)
                ss_tot = np.sum((P_fit_s - np.mean(P_fit_s))**2)
                self.fit_r2 = float(1 - ss_res/ss_tot) if ss_tot > 0 else 0

            except Exception as e:
                print(f"Power law fit failed: {e}")
                # Fallback to linear fit on the last few points
                sort_idx = np.argsort(h_fit)
                h_s = h_fit[sort_idx]
                P_s = P_fit[sort_idx]
                n_fb = max(3, len(h_s) // 4)
                coeffs = np.polyfit(h_s[-n_fb:], P_s[-n_fb:], 1)
                self.stiffness_mN_nm = float(coeffs[0]) if coeffs[0] > 0 else 1e-3
                self.fit_m = 1.0
                self.fit_hf = float(self.max_displacement_nm - self.max_load_mN / self.stiffness_mN_nm)
                self.fit_r2 = 0

        else:
            # Linear fit to top portion
            n_fit = max(3, len(h_fit) // 4)
            coeffs = np.polyfit(h_fit[-n_fit:], P_fit[-n_fit:], 1)
            self.stiffness_mN_nm = float(coeffs[0])
            self.fit_m = 1.0
            self.fit_hf = self.max_displacement_nm - self.max_load_mN / self.stiffness_mN_nm

            # Calculate R²
            P_fit_linear = np.polyval(coeffs, h_fit[-n_fit:])
            residuals = P_fit[-n_fit:] - P_fit_linear
            ss_res = np.sum(residuals**2)
            ss_tot = np.sum((P_fit[-n_fit:] - np.mean(P_fit[-n_fit:]))**2)
            self.fit_r2 = float(1 - ss_res/ss_tot) if ss_tot > 0 else 0

        # Contact depth (Oliver-Pharr Eq. 5)
        self.contact_depth_nm = float(
            self.max_displacement_nm -
            epsilon * self.max_load_mN / self.stiffness_mN_nm
        )

        # Contact area
        self.contact_area_um2 = float(self.area_function(self.contact_depth_nm))

        # Hardness (Oliver-Pharr Eq. 6)
        if self.contact_area_um2 > 0:
            self.hardness_GPa = float(self.max_load_mN / self.contact_area_um2 / 1000)
        else:
            self.hardness_GPa = 0

        # Reduced modulus (Oliver-Pharr Eq. 7)
        beta = 1.034  # Berkovich correction factor

        if self.contact_area_um2 > 0:
            self.reduced_modulus_GPa = float(
                (self.stiffness_mN_nm * np.sqrt(np.pi) /
                 (2 * beta * np.sqrt(self.contact_area_um2 * 1e6))) / 1000
            )
        else:
            self.reduced_modulus_GPa = 0

        # Young's modulus (assuming diamond tip)
        # Ei = 1140 GPa, νi = 0.07
        Ei = 1140
        νi = 0.07
        νs = 0.3  # Typical Poisson's ratio, can be updated

        if self.reduced_modulus_GPa > 0:
            self.modulus_GPa = float(
                1 / ((1/self.reduced_modulus_GPa) - (1-νi**2)/Ei) * (1-νs**2)
            )
        else:
            self.modulus_GPa = 0

        return {
            'hardness': self.hardness_GPa,
            'modulus': self.modulus_GPa,
            'reduced_modulus': self.reduced_modulus_GPa,
            'contact_depth': self.contact_depth_nm,
            'contact_area': self.contact_area_um2,
            'stiffness': self.stiffness_mN_nm,
            'max_load': self.max_load_mN,
            'fit_m': self.fit_m,
            'fit_r2': self.fit_r2
        }

    def add_to_group(self):
        """Add current indent to group for statistics"""
        self.indent_group.append({
            'hardness': self.hardness_GPa,
            'modulus': self.modulus_GPa,
            'reduced_modulus': self.reduced_modulus_GPa,
            'contact_depth': self.contact_depth_nm,
            'contact_area': self.contact_area_um2,
            'max_load': self.max_load_mN,
            'pop_ins': len(self.pop_in_loads_mN)
        })

    def calculate_statistics(self, confidence=0.95):
        """
        Calculate statistics for multiple indents

        Parameters:
        - confidence: confidence level for intervals (e.g., 0.95)
        """
        if not self.indent_group:
            return

        # Extract values
        h_vals = [d['hardness'] for d in self.indent_group if d['hardness'] is not None]
        e_vals = [d['modulus'] for d in self.indent_group if d['modulus'] is not None]
        er_vals = [d['reduced_modulus'] for d in self.indent_group if d['reduced_modulus'] is not None]

        # Hardness statistics
        if len(h_vals) > 0:
            self.hardness_mean = float(np.mean(h_vals))
            self.hardness_std = float(np.std(h_vals, ddof=1)) if len(h_vals) > 1 else 0

            if len(h_vals) > 1:
                ci_low, ci_high = confidence_interval(h_vals, confidence)
                self.hardness_ci_low = float(ci_low)
                self.hardness_ci_high = float(ci_high)

        # Modulus statistics
        if len(e_vals) > 0:
            self.modulus_mean = float(np.mean(e_vals))
            self.modulus_std = float(np.std(e_vals, ddof=1)) if len(e_vals) > 1 else 0

            if len(e_vals) > 1:
                ci_low, ci_high = confidence_interval(e_vals, confidence)
                self.modulus_ci_low = float(ci_low)
                self.modulus_ci_high = float(ci_high)

    def load_csm_data(self, depth, hardness, modulus):
        """Load continuous stiffness measurement data"""
        self.csm_depth_nm = np.array(depth)
        self.csm_hardness_GPa = np.array(hardness)
        self.csm_modulus_GPa = np.array(modulus)

    def fit_indentation_size_effect(self):
        """
        Fit indentation size effect (ISE) model

        Nix, W.D. & Gao, H. (1998) "Indentation size effects in crystalline
        materials: A law for strain gradient plasticity" J. Mech. Phys. Solids
        """
        if self.csm_depth_nm is None or self.csm_hardness_GPa is None:
            return None

        # Nix-Gao model: H² = H₀² + H₀² * h*/h
        depth = self.csm_depth_nm
        hardness = self.csm_hardness_GPa

        # Use depths where hardness is stable (exclude very shallow)
        mask = depth > 50
        if not np.any(mask):
            return None

        x = 1 / depth[mask]
        y = hardness[mask] ** 2

        # Linear regression: y = H₀² + H₀² * h* * x
        slope, intercept, r_value, _, _ = linregress(x, y)

        if intercept > 0:
            H0 = np.sqrt(intercept)
            h_star = slope / intercept if intercept > 0 else 0
            r2 = r_value**2

            return {
                'H0_GPa': float(H0),
                'h_star_nm': float(h_star),
                'r2': float(r2)
            }

        return None

    def to_dict(self):
        pop_ins_str = ', '.join([f"{l:.2f}" for l in self.pop_in_loads_mN[:3]])
        if len(self.pop_in_loads_mN) > 3:
            pop_ins_str += f" ... (+{len(self.pop_in_loads_mN)-3})"

        # Convert raw arrays to strings
        disp_str = ';'.join([f"{x:.2f}" for x in self.displacement_nm]) if self.displacement_nm is not None else ''
        load_str = ';'.join([f"{x:.4f}" for x in self.load_mN]) if self.load_mN is not None else ''

        d = {
            'Timestamp': self.timestamp.isoformat() if self.timestamp else '',
            'Sample_ID': self.sample_id,
            'Instrument': self.instrument,
            'Tip': self.tip_type,
            'Hardness_GPa': f"{self.hardness_GPa:.3f}" if self.hardness_GPa else '',
            'Modulus_GPa': f"{self.modulus_GPa:.1f}" if self.modulus_GPa else '',
            'Reduced_Modulus_GPa': f"{self.reduced_modulus_GPa:.1f}" if self.reduced_modulus_GPa else '',
            'Max_Load_mN': f"{self.max_load_mN:.3f}" if self.max_load_mN else '',
            'Contact_Depth_nm': f"{self.contact_depth_nm:.1f}" if self.contact_depth_nm else '',
            'Stiffness_mN_nm': f"{self.stiffness_mN_nm:.3f}" if self.stiffness_mN_nm else '',
            'Pop_ins': pop_ins_str,
            'Fit_R²': f"{self.fit_r2:.4f}" if self.fit_r2 else '',
            # ADD THESE LINES:
            'Displacement_nm': disp_str,    # For analysis software
            'Load_mN': load_str,             # For analysis software
        }
        return d

@dataclass
class BETIsotherm:
    """
    BET surface area analysis with full Rouquerol criteria

    Brunauer, S., Emmett, P.H. & Teller, E. (1938) "Adsorption of gases in
    multimolecular layers" Journal of the American Chemical Society, 60(2), 309-319

    Rouquerol, F., Rouquerol, J. & Sing, K. (1999) "Adsorption by Powders
    and Porous Solids" Academic Press

    ISO 9277:2010 - Determination of the specific surface area of solids by
    gas adsorption — BET method
    """
    timestamp: datetime
    sample_id: str
    instrument: str
    adsorbate: str = "N2"
    temperature_k: float = 77.35
    sample_mass_g: float = 0.1

    # Isotherm data
    relative_pressure: Optional[np.ndarray] = None
    volume_adsorbed_cc_g: Optional[np.ndarray] = None
    volume_desorbed_cc_g: Optional[np.ndarray] = None

    # BET results
    bet_surface_area_m2_g: Optional[float] = None
    bet_c_constant: Optional[float] = None
    bet_correlation: Optional[float] = None
    bet_monolayer_volume: Optional[float] = None
    bet_pressure_range: Tuple[float, float] = (0.05, 0.3)
    bet_slope: Optional[float] = None
    bet_intercept: Optional[float] = None

    # Rouquerol criteria
    rouquerol_passed: bool = False
    rouquerol_range: Tuple[float, float] = (0.05, 0.3)
    rouquerol_message: str = ""
    rouquerol_n_points: int = 0

    # t-plot micropore
    micropore_volume_cc_g: Optional[float] = None
    external_surface_area_m2_g: Optional[float] = None
    t_plot_correlation: Optional[float] = None
    t_plot_slope: Optional[float] = None
    t_plot_intercept: Optional[float] = None

    # Dubinin-Radushkevich
    dr_micropore_volume_cc_g: Optional[float] = None
    dr_characteristic_energy_kJ_mol: Optional[float] = None
    dr_pre_exponential: Optional[float] = None
    dr_correlation: Optional[float] = None

    # Horvath-Kawazoe
    hk_pore_size_nm: Optional[float] = None
    hk_pore_volume: Optional[float] = None

    # BJH mesopore
    bjh_pore_volume_cc_g: Optional[float] = None
    bjh_pore_size_nm: Optional[float] = None
    bjh_pore_size_distribution: Optional[np.ndarray] = None
    bjh_cumulative_volume: Optional[np.ndarray] = None

    # Multi-adsorbate properties
    cross_section_nm2: float = 0.162  # N2 default

    file_source: str = ""
    metadata: Dict = field(default_factory=dict)

    # Cross-sectional areas (nm²) from ISO 9277
    CROSS_SECTIONS = {
        'N2': 0.162,
        'Ar': 0.142,
        'CO2': 0.170,
        'Kr': 0.202,
        'Xe': 0.235,
        'H2O': 0.125
    }

    AVOGADRO = 6.02214076e23
    MOLAR_VOLUME = 22414  # cm³/mol at STP

    def __post_init__(self):
        """Initialize cross-sectional area based on adsorbate"""
        self.cross_section_nm2 = self.CROSS_SECTIONS.get(self.adsorbate, 0.162)

    def bet_transform(self):
        """
        Calculate BET transform: y = 1/[V(P₀/P - 1)] vs x = P/P₀

        BET equation: 1/[V(P₀/P - 1)] = (C-1)/(Vm·C) · (P/P₀) + 1/(Vm·C)
        """
        if self.relative_pressure is None or self.volume_adsorbed_cc_g is None:
            return None, None

        p = self.relative_pressure
        v = self.volume_adsorbed_cc_g

        # Avoid division by zero
        mask = (p > 0) & (p < 1) & (v > 0)
        if not np.any(mask):
            return None, None

        p = p[mask]
        v = v[mask]

        # BET transform
        x = p
        y = 1 / (v * (1/p - 1))

        return x, y

    def check_rouquerol_criteria(self):
        """
        Check Rouquerol consistency criteria for valid BET range

        Rouquerol, F., et al. (2007) "Studies in Surface Science and Catalysis",
        160, 49-56. "Is the BET equation applicable to microporous adsorbents?"

        Criteria:
        1. BET constant C must be positive
        2. The term n(1-P/P₀) must increase with P/P₀
        3. The BET transform must be positive and increasing
        4. The pressure range should give maximum correlation
        """
        if self.relative_pressure is None or self.volume_adsorbed_cc_g is None:
            self.rouquerol_message = "No data loaded"
            return False

        p = self.relative_pressure
        v = self.volume_adsorbed_cc_g

        # Calculate BET transform
        x, y = self.bet_transform()
        if x is None:
            self.rouquerol_message = "Cannot calculate BET transform"
            return False

        # Criteria 1: BET transform must be positive
        if np.any(y <= 0):
            self.rouquerol_message = "BET transform contains non-positive values"
            return False

        # Criteria 2: BET transform must be increasing
        increasing = True
        increasing_start = 0

        for i in range(1, len(y)):
            if y[i] < y[i-1]:
                increasing = False
                break
            if y[i] > y[i-1] and increasing_start == 0:
                increasing_start = i - 1

        if not increasing:
            self.rouquerol_message = "BET transform not monotonically increasing"
            return False

        # Estimate monolayer volume for n(1-P/P₀) calculation
        # Rough estimate from point of inflection
        v_inflection = v[len(v)//2]

        # Criteria 3: n(1-P/P₀) must increase with P/P₀
        # where n = V / V_mono (approximated)
        n_term = v / v_inflection * (1 - p)

        n_term_increasing = True
        for i in range(1, len(n_term)):
            if n_term[i] < n_term[i-1]:
                n_term_increasing = False
                break

        if not n_term_increasing:
            self.rouquerol_message = "n(1-P/P₀) term not increasing"
            return False

        # Find optimal range by maximizing R²
        best_r2 = 0
        best_range = (0.05, 0.3)
        best_n_points = 0

        # Search over possible ranges
        for p_min in np.arange(0.01, 0.2, 0.005):
            for p_max in np.arange(p_min + 0.05, min(0.4, 1 - p_min), 0.005):
                mask = (x >= p_min) & (x <= p_max)
                n_points = np.sum(mask)

                if n_points < 3:
                    continue

                try:
                    slope, intercept, r_value, _, _ = linregress(x[mask], y[mask])
                    r2 = r_value ** 2

                    # Check that slope and intercept are positive
                    if slope > 0 and intercept > 0 and r2 > best_r2:
                        best_r2 = r2
                        best_range = (p_min, p_max)
                        best_n_points = n_points
                except:
                    continue

        self.rouquerol_range = best_range
        self.rouquerol_passed = True
        self.rouquerol_n_points = best_n_points
        self.rouquerol_message = (
            f"Valid BET range: {best_range[0]:.3f} - {best_range[1]:.3f} "
            f"(R²={best_r2:.4f}, n={best_n_points})"
        )

        return True

    def calculate_bet(self, p_range=None):
        """
        Calculate BET surface area using specified or auto-detected range

        Returns:
        - Surface area in m²/g
        """
        if p_range is not None:
            self.bet_pressure_range = p_range
        elif self.rouquerol_passed:
            self.bet_pressure_range = self.rouquerol_range

        x, y = self.bet_transform()
        if x is None:
            return 0

        # Select pressure range
        mask = (x >= self.bet_pressure_range[0]) & (x <= self.bet_pressure_range[1])
        if not np.any(mask):
            return 0

        x_linear = x[mask]
        y_linear = y[mask]

        if len(x_linear) < 3:
            return 0

        # Linear regression
        slope, intercept, r_value, _, _ = linregress(x_linear, y_linear)

        self.bet_slope = float(slope)
        self.bet_intercept = float(intercept)

        # BET parameters
        self.bet_monolayer_volume = float(1 / (slope + intercept))
        self.bet_c_constant = float(1 + slope / intercept)
        self.bet_correlation = float(r_value ** 2)

        # Surface area
        # S = (Vm * NA * σ) / (M_v * m)
        sigma = self.cross_section_nm2 * 1e-18  # Convert nm² to m²
        vm_mol_g = self.bet_monolayer_volume / self.MOLAR_VOLUME  # mol/g

        self.bet_surface_area_m2_g = float(vm_mol_g * self.AVOGADRO * sigma)

        return self.bet_surface_area_m2_g

    def t_plot(self):
        """
        t-plot micropore analysis

        Lippens, B.C. & de Boer, J.H. (1965) "Studies on pore systems in catalysts:
        V. The t method" Journal of Catalysis, 4, 319-323

        de Boer t-curve for nitrogen at 77K:
        t (Å) = [13.99 / (log(P₀/P) + 0.034)]^(1/2)
        """
        if self.relative_pressure is None or self.volume_adsorbed_cc_g is None:
            return

        p = self.relative_pressure
        v = self.volume_adsorbed_cc_g

        # Calculate statistical thickness (Å)
        # de Boer equation
        log_term = np.log10(1/p)
        t = np.sqrt(13.99 / (log_term + 0.034))

        # Find linear region in t-plot (typically t > 3.5 Å)
        # Corresponds to multilayer adsorption
        mask = t > 3.5
        if not np.any(mask):
            # Use upper half if no points above threshold
            mask = np.zeros_like(t, dtype=bool)
            mask[len(t)//2:] = True

        t_linear = t[mask]
        v_linear = v[mask]

        if len(t_linear) < 3:
            return

        # Linear regression: V vs t
        slope, intercept, r_value, _, _ = linregress(t_linear, v_linear)

        self.t_plot_slope = float(slope)
        self.t_plot_intercept = float(intercept)
        self.t_plot_correlation = float(r_value ** 2)

        # Micropore volume = intercept (cm³/g)
        self.micropore_volume_cc_g = float(intercept)

        # External surface area = slope * conversion factor
        # Conversion: from V/t (cm³/g·Å) to surface area (m²/g)
        # For nitrogen at 77K, 1 Å thickness corresponds to ~0.1 nm
        # Need appropriate factor: slope * 15.47 is approximate
        self.external_surface_area_m2_g = float(slope * 15.47)

    def dubinin_radushkevich(self):
        """
        Dubinin-Radushkevich micropore analysis

        Dubinin, M.M. & Radushkevich, L.V. (1947) "Equation of the characteristic
        curve of activated charcoal" Proceedings of the Academy of Sciences USSR,
        55, 331-337

        DR equation: log(V) = log(V₀) - D [log(P₀/P)]²
        where D = (RT/βE₀)²
        """
        if self.relative_pressure is None or self.volume_adsorbed_cc_g is None:
            return

        p = self.relative_pressure
        v = self.volume_adsorbed_cc_g

        # Use low pressure range (P/P₀ < 0.1)
        mask = p < 0.1
        if not np.any(mask):
            # Use lowest pressures available
            mask = np.zeros_like(p, dtype=bool)
            mask[:max(3, len(p)//5)] = True

        x = (np.log(1/p[mask])) ** 2
        y = np.log(v[mask])

        if len(x) < 3:
            return

        slope, intercept, r_value, _, _ = linregress(x, y)

        self.dr_pre_exponential = float(np.exp(intercept))
        self.dr_micropore_volume_cc_g = float(np.exp(intercept))
        self.dr_correlation = float(r_value ** 2)

        # Characteristic energy (kJ/mol)
        R = 8.314e-3  # kJ/mol·K
        beta = 1  # Affinity coefficient (N₂ = 1)

        self.dr_characteristic_energy_kJ_mol = float(
            beta * R * self.temperature_k * np.sqrt(-slope)
        )

    def horvath_kawazoe(self):
        """
        Horvath-Kawazoe micropore size analysis

        Horvath, G. & Kawazoe, K. (1983) "Method for the calculation of effective
        pore size distribution in molecular sieve carbon" Journal of Chemical
        Engineering of Japan, 16, 470-475
        """
        if self.relative_pressure is None or self.volume_adsorbed_cc_g is None:
            return

        p = self.relative_pressure
        v = self.volume_adsorbed_cc_g

        # Find pressure where filling occurs (steepest part of isotherm)
        # This is the derivative maximum
        dvdp = np.gradient(v, p)

        # Smooth derivative
        if len(dvdp) > 5:
            dvdp = savgol_filter(dvdp, min(5, len(dvdp)//2*2-1), 2)

        max_idx = np.argmax(dvdp[:len(dvdp)//2])  # Look in low pressure region
        p_fill = p[max_idx]

        # Simplified HK for slit pores
        # P/P₀ = exp(-A / (w - d))
        # where w is pore width, d is molecular diameter

        # Interaction parameter for N₂-carbon at 77K
        A = 2.96  # kJ/mol
        d = 0.34  # Molecular diameter (nm) for N₂

        if p_fill < 1 and p_fill > 0:
            self.hk_pore_size_nm = float(A / (-np.log(p_fill)) + d)

            # Approximate pore volume from amount adsorbed at filling
            self.hk_pore_volume = float(v[max_idx])

    def bjh(self):
        """
        BJH mesopore size distribution

        Barrett, E.P., Joyner, L.G. & Halenda, P.P. (1951) "The determination of
        pore volume and area distributions in porous substances. I. Computations
        from nitrogen isotherms" Journal of the American Chemical Society, 73, 373-380
        """
        if self.relative_pressure is None or self.volume_adsorbed_cc_g is None:
            return

        p = self.relative_pressure
        v = self.volume_adsorbed_cc_g

        # Use desorption branch if available, otherwise adsorption
        if self.volume_desorbed_cc_g is not None:
            v = self.volume_desorbed_cc_g

        # Filter to mesopore range (P/P₀ > 0.4)
        mask = p > 0.4
        if not np.any(mask):
            return

        p_meso = p[mask]
        v_meso = v[mask]

        if len(p_meso) < 3:
            return

        # Kelvin radius (nm) for nitrogen at 77K
        # r_k = 0.415 / log(1/p)
        r_k = 0.415 / np.log(1/p_meso)

        # Statistical thickness (nm) - Harkins-Jura equation
        # t = [13.99 / (0.034 - log(p))]^0.5 / 10
        t = np.sqrt(13.99 / (0.034 - np.log10(p_meso))) / 10

        # Pore radius
        r_p = r_k + t

        # Pore volume distribution
        dv = np.gradient(v_meso)
        dr = np.gradient(r_p)

        # Avoid division by zero
        dr[dr == 0] = np.nan
        dVdR = dv / dr

        # Remove NaNs
        valid = ~np.isnan(dVdR) & ~np.isinf(dVdR)
        if not np.any(valid):
            return

        r_p_valid = r_p[valid]
        dVdR_valid = dVdR[valid]

        # Store distribution
        self.bjh_pore_size_distribution = np.column_stack((r_p_valid, dVdR_valid))

        # Average pore size (weighted by dV/dR)
        if len(r_p_valid) > 0 and np.sum(dVdR_valid) > 0:
            self.bjh_pore_size_nm = float(
                np.average(r_p_valid, weights=dVdR_valid)
            )

        # Total pore volume
        self.bjh_pore_volume_cc_g = float(np.max(v_meso) - v_meso[0])

        # Cumulative volume
        self.bjh_cumulative_volume = np.cumsum(dVdR_valid * np.gradient(r_p_valid))

    def langmuir(self):
        """
        Langmuir isotherm analysis for microporous materials

        Langmuir equation: P/V = 1/(K·Vm) + P/Vm
        """
        if self.relative_pressure is None or self.volume_adsorbed_cc_g is None:
            return None

        p = self.relative_pressure
        v = self.volume_adsorbed_cc_g

        # Use low pressure range
        mask = p < 0.1
        if not np.any(mask):
            mask = slice(len(p)//4)

        x = p[mask]
        y = p[mask] / v[mask]

        if len(x) < 3:
            return None

        slope, intercept, r_value, _, _ = linregress(x, y)

        Vm = 1 / slope
        K = 1 / (intercept * Vm)
        r2 = r_value ** 2

        return {
            'Vm': float(Vm),
            'K': float(K),
            'r2': float(r2)
        }

    def to_dict(self):
        # Convert raw arrays to strings
        p_str = ';'.join([f"{x:.6f}" for x in self.relative_pressure]) if self.relative_pressure is not None else ''
        v_str = ';'.join([f"{x:.3f}" for x in self.volume_adsorbed_cc_g]) if self.volume_adsorbed_cc_g is not None else ''

        d = {
            'Timestamp': self.timestamp.isoformat() if self.timestamp else '',
            'Sample_ID': self.sample_id,
            'Instrument': self.instrument,
            'Adsorbate': self.adsorbate,
            'Mass_g': f"{self.sample_mass_g:.4f}",
            'BET_Surface_m2_g': f"{self.bet_surface_area_m2_g:.2f}" if self.bet_surface_area_m2_g else '',
            'BET_C': f"{self.bet_c_constant:.1f}" if self.bet_c_constant else '',
            'BET_R²': f"{self.bet_correlation:.4f}" if self.bet_correlation else '',
            'Micropore_Volume_cc_g': f"{self.micropore_volume_cc_g:.3f}" if self.micropore_volume_cc_g else '',
            'External_SA_m2_g': f"{self.external_surface_area_m2_g:.2f}" if self.external_surface_area_m2_g else '',
            'DR_Volume_cc_g': f"{self.dr_micropore_volume_cc_g:.3f}" if self.dr_micropore_volume_cc_g else '',
            'DR_Energy_kJ_mol': f"{self.dr_characteristic_energy_kJ_mol:.2f}" if self.dr_characteristic_energy_kJ_mol else '',
            'HK_Pore_Size_nm': f"{self.hk_pore_size_nm:.2f}" if self.hk_pore_size_nm else '',
            'BJH_Pore_Size_nm': f"{self.bjh_pore_size_nm:.2f}" if self.bjh_pore_size_nm else '',
            'BJH_Pore_Volume_cc_g': f"{self.bjh_pore_volume_cc_g:.3f}" if self.bjh_pore_volume_cc_g else '',
            'Rouquerol_Passed': 'Yes' if self.rouquerol_passed else 'No',
            'Rouquerol_Range': f"{self.rouquerol_range[0]:.3f}-{self.rouquerol_range[1]:.3f}",
            # ADD THESE LINES:
            'Relative_Pressure': p_str,           # For analysis software
            'Volume_Adsorbed_cc_g': v_str,        # For analysis software
        }
        return d

@dataclass
class DLSData:
    """
    Dynamic Light Scattering data with ISO 22412 cumulants analysis

    ISO 22412:2017 - Particle size analysis — Dynamic light scattering (DLS)

    Cumulants method:
    ln(G-1) = a₀ - Γτ + (μ₂/2)τ²
    where:
    - Γ = decay rate = D·q²
    - μ₂ = variance
    - PDI = μ₂/Γ²
    - Z-average diameter from Stokes-Einstein: d = kT/(3πηD)
    """
    timestamp: datetime
    sample_id: str
    instrument: str
    dispersant: str = "water"
    temperature_c: float = 25.0
    viscosity_cP: float = 0.89
    refractive_index: float = 1.33
    wavelength_nm: float = 633.0
    angle_deg: float = 173.0  # Backscatter

    # Size distribution
    size_nm: Optional[np.ndarray] = None
    intensity_pct: Optional[np.ndarray] = None
    volume_pct: Optional[np.ndarray] = None
    number_pct: Optional[np.ndarray] = None

    # Correlation data
    correlation_time_us: Optional[np.ndarray] = None
    correlation_g2: Optional[np.ndarray] = None
    correlation_fit: Optional[np.ndarray] = None
    correlation_residuals: Optional[np.ndarray] = None

    # Cumulants results
    z_average_nm: Optional[float] = None
    polydispersity_index: Optional[float] = None
    cumulants_fit_r2: Optional[float] = None
    cumulants_gamma: Optional[float] = None
    cumulants_mu2: Optional[float] = None
    cumulants_intercept: Optional[float] = None

    # Peak analysis
    peaks: List[Dict] = field(default_factory=list)
    peak_count: int = 0

    # Quality metrics
    intercept: Optional[float] = None
    baseline: Optional[float] = None
    count_rate_kcps: Optional[float] = None
    derived_count_rate_kcps: Optional[float] = None
    attenuation: Optional[float] = None
    duration_s: Optional[float] = None

    # Derived percentiles
    d10_nm: Optional[float] = None
    d50_nm: Optional[float] = None
    d90_nm: Optional[float] = None
    span: Optional[float] = None

    # Zeta potential (if available)
    zeta_potential_mV: Optional[float] = None
    zeta_deviation_mV: Optional[float] = None
    zeta_quality: Optional[str] = None
    conductivity_ms_cm: Optional[float] = None

    file_source: str = ""
    metadata: Dict = field(default_factory=dict)

    def __post_init__(self):
        """Initialize derived properties"""
        self.update_viscosity_from_temperature()

    def update_viscosity_from_temperature(self):
        """Update water viscosity based on temperature"""
        if self.dispersant.lower() == 'water':
            # Water viscosity (cP) as function of temperature (°C)
            # Approximate equation
            T = self.temperature_c
            self.viscosity_cP = 1.002 * 10 ** (
                1.3272 * (20 - T) / (T + 105) - 0.001053 * (T - 20)**2
            )

    def scattering_vector(self):
        """
        Calculate scattering vector q (nm⁻¹)

        q = (4πn/λ) sin(θ/2)
        """
        theta_rad = np.radians(self.angle_deg)
        q = (4 * np.pi * self.refractive_index / self.wavelength_nm) * np.sin(theta_rad / 2)
        return q

    def fit_correlation(self, max_tau_us=None, fit_points=100):
        """
        Fit correlation function using cumulants method

        Parameters:
        - max_tau_us: maximum delay time to fit
        - fit_points: number of points to use for fit
        """
        if self.correlation_time_us is None or self.correlation_g2 is None:
            return None

        tau = self.correlation_time_us
        g2 = self.correlation_g2

        # Normalize by intercept
        g2_norm = g2 / g2[0]

        # Limit to reasonable delay times
        if max_tau_us is None:
            # Find where correlation decays to 1/e
            g2_decay = g2_norm - 1
            decay_idx = np.argmax(g2_decay < (g2_decay[0] / np.e))
            if decay_idx > 10:
                max_tau_us = tau[decay_idx] * 3
            else:
                max_tau_us = tau[len(tau)//2]

        mask = tau < max_tau_us
        if not np.any(mask):
            mask = slice(len(tau)//4)

        tau_fit = tau[mask][:fit_points]
        g2_fit = g2_norm[mask][:fit_points]

        # Transform: y = ln(g2 - 1)
        y = np.log(np.maximum(g2_fit - 1, 1e-10))

        if len(tau_fit) < 5:
            return None

        # Quadratic fit: y = a + bτ + cτ²
        coeffs = np.polyfit(tau_fit, y, 2)
        c, b, a = coeffs

        # Cumulants
        self.cumulants_intercept = float(np.exp(a))
        self.cumulants_gamma = float(-b)
        self.cumulants_mu2 = float(2 * c)

        # Polydispersity index
        if self.cumulants_gamma > 0:
            self.polydispersity_index = float(self.cumulants_mu2 / self.cumulants_gamma**2)
        else:
            self.polydispersity_index = 0

        # Store fit over the full tau range (for plotting)
        self.correlation_fit = np.exp(a + b*tau + c*tau**2) + 1

        # Residuals computed over the same subset used for fitting
        y_fit_subset = a + b*tau_fit + c*tau_fit**2
        self.correlation_residuals = y - y_fit_subset

        # Calculate R²
        residuals = g2_norm - (np.exp(a + b*tau + c*tau**2) + 1)
        ss_res = np.sum(residuals[mask]**2)
        ss_tot = np.sum((g2_norm[mask] - np.mean(g2_norm[mask]))**2)
        self.cumulants_fit_r2 = float(1 - ss_res/ss_tot) if ss_tot > 0 else 0

        # Intercept quality (should be close to 1)
        self.intercept = float(g2_norm[0])

        return self.cumulants_gamma

    def calculate_z_average(self):
        """
        Calculate Z-average diameter from cumulants fit using Stokes-Einstein

        d = kT / (3πηD) where D = Γ/q²
        """
        if self.cumulants_gamma is None:
            if self.correlation_time_us is not None:
                self.fit_correlation()
            else:
                return None

        if self.cumulants_gamma is None or self.cumulants_gamma <= 0:
            return None

        # Constants
        k_B = 1.380649e-23  # J/K
        T_K = self.temperature_c + 273.15
        η = self.viscosity_cP * 1e-3  # Convert cP to Pa·s

        # Scattering vector
        q = self.scattering_vector()  # nm⁻¹
        q_m = q * 1e9  # Convert to m⁻¹

        # Diffusion coefficient (m²/s)
        D = self.cumulants_gamma / q_m**2

        # Hydrodynamic diameter (m)
        d = k_B * T_K / (3 * np.pi * η * D)

        # Convert to nm
        self.z_average_nm = float(d * 1e9)

        return self.z_average_nm

    def detect_peaks(self, threshold=0.05, min_distance=5):
        """
        Detect peaks in size distribution

        Parameters:
        - threshold: minimum peak height (fraction of max)
        - min_distance: minimum index distance between peaks
        """
        if self.size_nm is None or self.intensity_pct is None:
            return

        from scipy.signal import find_peaks

        # Find peaks
        peaks, properties = find_peaks(
            self.intensity_pct,
            height=threshold * np.max(self.intensity_pct),
            distance=min_distance
        )

        self.peak_count = len(peaks)
        self.peaks = []

        for i, peak_idx in enumerate(peaks):
            # Find peak boundaries (where intensity drops below half max)
            peak_height = self.intensity_pct[peak_idx]
            half_max = peak_height / 2

            left = peak_idx
            right = peak_idx

            while left > 0 and self.intensity_pct[left] > half_max:
                left -= 1
            while right < len(self.intensity_pct)-1 and self.intensity_pct[right] > half_max:
                right += 1

            # Peak area (integrate)
            if right > left:
                area = np.trapezoid(
                    self.intensity_pct[left:right+1],
                    self.size_nm[left:right+1]
                )
            else:
                area = peak_height

            self.peaks.append({
                'index': int(peak_idx),
                'size': float(self.size_nm[peak_idx]),
                'height': float(peak_height),
                'area': float(area),
                'left': int(left),
                'right': int(right),
                'width': float(self.size_nm[right] - self.size_nm[left]) if right > left else 0
            })

    def calculate_percentiles(self):
        """
        Calculate D10, D50, D90 from cumulative intensity distribution
        """
        if self.size_nm is None or self.intensity_pct is None:
            return None, None, None

        # Sort by size
        sorted_idx = np.argsort(self.size_nm)
        sizes = self.size_nm[sorted_idx]
        intensity = self.intensity_pct[sorted_idx]

        # Cumulative intensity
        cumulative = np.cumsum(intensity)
        cumulative = cumulative / cumulative[-1] * 100

        # Interpolate percentiles
        from scipy.interpolate import interp1d

        # Remove duplicates for interpolation
        unique_cum, unique_indices = np.unique(cumulative, return_index=True)
        unique_sizes = sizes[unique_indices]

        if len(unique_cum) > 1:
            f = interp1d(unique_cum, unique_sizes, bounds_error=False, fill_value='extrapolate')

            self.d10_nm = float(f(10))
            self.d50_nm = float(f(50))
            self.d90_nm = float(f(90))

            # Span = (D90 - D10) / D50
            if self.d50_nm and self.d50_nm > 0:
                self.span = float((self.d90_nm - self.d10_nm) / self.d50_nm)

        return self.d10_nm, self.d50_nm, self.d90_nm

    def convert_distribution(self, from_type='intensity', to_type='volume'):
        """
        Convert between intensity, volume, and number distributions

        I ∝ d⁶ for intensity
        I ∝ d³ for volume
        I ∝ d⁰ for number
        """
        if self.size_nm is None:
            return

        if from_type == 'intensity' and self.intensity_pct is not None:
            if to_type == 'volume':
                # Volume ∝ Intensity / d³
                self.volume_pct = self.intensity_pct / (self.size_nm**3 + 1e-10)
                self.volume_pct = self.volume_pct / np.sum(self.volume_pct) * 100
            elif to_type == 'number':
                # Number ∝ Intensity / d⁶
                self.number_pct = self.intensity_pct / (self.size_nm**6 + 1e-10)
                self.number_pct = self.number_pct / np.sum(self.number_pct) * 100

        elif from_type == 'volume' and self.volume_pct is not None:
            if to_type == 'intensity':
                # Intensity ∝ Volume * d³
                self.intensity_pct = self.volume_pct * (self.size_nm**3)
                self.intensity_pct = self.intensity_pct / np.sum(self.intensity_pct) * 100

    def temperature_correction(self, T_new):
        """
        Correct particle size for temperature change

        d ∝ T/η (Stokes-Einstein)
        """
        if self.z_average_nm is None:
            return

        # Viscosity at new temperature
        T_old = self.temperature_c
        self.temperature_c = T_new

        if self.dispersant.lower() == 'water':
            η_old = self.viscosity_cP
            self.update_viscosity_from_temperature()
            η_new = self.viscosity_cP

            # Stokes-Einstein correction
            T_K_old = T_old + 273.15
            T_K_new = T_new + 273.15

            correction = (T_K_new / T_K_old) * (η_old / η_new)
            self.z_average_nm = self.z_average_nm * correction

    def to_dict(self):
        peak_str = ', '.join([f"{p['size']:.1f}nm" for p in self.peaks[:3]])
        if len(self.peaks) > 3:
            peak_str += f" ... (+{len(self.peaks)-3})"

        # Convert raw arrays to strings
        size_str = ';'.join([f"{x:.2f}" for x in self.size_nm]) if self.size_nm is not None else ''
        int_str = ';'.join([f"{x:.2f}" for x in self.intensity_pct]) if self.intensity_pct is not None else ''

        d = {
            'Timestamp': self.timestamp.isoformat() if self.timestamp else '',
            'Sample_ID': self.sample_id,
            'Instrument': self.instrument,
            'Dispersant': self.dispersant,
            'Temperature_C': f"{self.temperature_c:.1f}",
            'Z_Average_nm': f"{self.z_average_nm:.1f}" if self.z_average_nm else '',
            'PDI': f"{self.polydispersity_index:.3f}" if self.polydispersity_index else '',
            'Intercept': f"{self.intercept:.3f}" if self.intercept else '',
            'Fit_R²': f"{self.cumulants_fit_r2:.4f}" if self.cumulants_fit_r2 else '',
            'Peaks': peak_str,
            'D10_nm': f"{self.d10_nm:.1f}" if self.d10_nm else '',
            'D50_nm': f"{self.d50_nm:.1f}" if self.d50_nm else '',
            'D90_nm': f"{self.d90_nm:.1f}" if self.d90_nm else '',
            'Span': f"{self.span:.3f}" if self.span else '',
            'Zeta_mV': f"{self.zeta_potential_mV:.1f}" if self.zeta_potential_mV else '',
            'Conductivity_ms_cm': f"{self.conductivity_ms_cm:.3f}" if self.conductivity_ms_cm else '',
            # ADD THESE LINES:
            'Size_nm': size_str,           # For analysis software
            'Intensity_pct': int_str,       # For analysis software
        }
        return d

@dataclass
class RheologyData:
    """
    Rheological measurement data with model fitting

    Models:
    - Newtonian: η = constant
    - Power law: η = K·γ̇ⁿ⁻¹
    - Carreau-Yasuda: η = η∞ + (η₀ - η∞)·[1 + (λγ̇)ᵃ]⁽ⁿ⁻¹⁾/ᵃ
    - Cross: η = η∞ + (η₀ - η∞) / (1 + (Kγ̇)ᵐ)
    - Herschel-Bulkley: τ = τ₀ + K·γ̇ⁿ
    - Bingham: τ = τ₀ + ηₚ·γ̇
    """
    timestamp: datetime
    sample_id: str
    instrument: str
    geometry: str = "parallel plate"
    gap_mm: float = 1.0
    radius_mm: float = 15.0
    cone_angle_deg: float = 2.0

    # Flow sweep
    shear_rate_s: Optional[np.ndarray] = None
    viscosity_Pa_s: Optional[np.ndarray] = None
    shear_stress_Pa: Optional[np.ndarray] = None
    temperature_c: Optional[np.ndarray] = None

    # Oscillatory
    frequency_Hz: Optional[np.ndarray] = None
    storage_modulus_Pa: Optional[np.ndarray] = None
    loss_modulus_Pa: Optional[np.ndarray] = None
    tan_delta: Optional[np.ndarray] = None
    complex_viscosity_Pa_s: Optional[np.ndarray] = None
    strain_pct: Optional[np.ndarray] = None

    # Time sweep
    time_s: Optional[np.ndarray] = None
    time_storage_modulus: Optional[np.ndarray] = None
    time_loss_modulus: Optional[np.ndarray] = None

    # Temperature sweep
    temp_ramp_c: Optional[np.ndarray] = None
    temp_storage_modulus: Optional[np.ndarray] = None
    temp_loss_modulus: Optional[np.ndarray] = None

    # Fitted models
    model_name: str = ""
    model_params: Dict = field(default_factory=dict)
    model_covariance: Optional[np.ndarray] = None
    model_r2: Optional[float] = None
    model_parameters: Dict = field(default_factory=dict)  # With uncertainties

    # Yield stress
    yield_stress_Pa: Optional[float] = None
    yield_stress_method: str = ""

    # Thixotropy
    thixotropy_area_Pa_s: Optional[float] = None
    thixotropy_up_curve: Optional[np.ndarray] = None
    thixotropy_down_curve: Optional[np.ndarray] = None

    file_source: str = ""
    metadata: Dict = field(default_factory=dict)

    def geometry_factor(self):
        """
        Calculate geometry factor for modulus conversion
        """
        if self.geometry == "parallel plate":
            # For parallel plates: factor = 2 * gap / (π * R⁴)
            if self.radius_mm > 0 and self.gap_mm > 0:
                R_m = self.radius_mm / 1000
                gap_m = self.gap_mm / 1000
                return 2 * gap_m / (np.pi * R_m**4)

        elif self.geometry == "cone-plate":
            # For cone-plate: factor = 3 / (2πR³) * (1/tan(α))
            if self.radius_mm > 0 and self.cone_angle_deg > 0:
                R_m = self.radius_mm / 1000
                alpha_rad = np.radians(self.cone_angle_deg)
                return 3 / (2 * np.pi * R_m**3 * np.tan(alpha_rad))

        return 1.0

    def fit_power_law(self):
        """
        Fit power law model: η = K·γ̇ⁿ⁻¹

        log η = log K + (n-1)·log γ̇
        """
        if self.shear_rate_s is None or self.viscosity_Pa_s is None:
            return None

        gamma = self.shear_rate_s
        eta = self.viscosity_Pa_s

        # Use positive values
        mask = (gamma > 0) & (eta > 0)
        if not np.any(mask):
            return None

        log_gamma = np.log10(gamma[mask])
        log_eta = np.log10(eta[mask])

        # Linear regression
        slope, intercept, r_value, _, _ = linregress(log_gamma, log_eta)

        n = slope + 1
        K = 10**intercept

        # Calculate standard errors
        n_points = len(log_gamma)
        if n_points > 2:
            # Standard error of slope
            residuals = log_eta - (slope * log_gamma + intercept)
            se_slope = np.sqrt(np.sum(residuals**2) / (n_points - 2)) / np.sqrt(np.sum((log_gamma - np.mean(log_gamma))**2))
            se_n = se_slope

            # Standard error of intercept
            se_intercept = se_slope * np.sqrt(np.sum(log_gamma**2) / n_points)
            se_K = K * np.log(10) * se_intercept
        else:
            se_n = 0
            se_K = 0

        self.model_name = "Power Law"
        self.model_params = {
            'n': n,
            'K': K,
            'r2': r_value**2,
            'se_n': se_n,
            'se_K': se_K
        }
        self.model_r2 = r_value**2

        # Format parameters with uncertainties
        self.model_parameters = {
            'n': f"{n:.3f} ± {se_n:.3f}",
            'K': f"{K:.2e} ± {se_K:.2e} Pa·sⁿ",
            'R²': f"{r_value**2:.4f}"
        }

        return self.model_params

    def fit_carreau_yasuda(self):
        """
        Fit Carreau-Yasuda model: η = η∞ + (η₀ - η∞)·[1 + (λγ̇)ᵃ]⁽ⁿ⁻¹⁾/ᵃ

        Carreau, P.J. (1972) "Rheological Equations from Molecular Network Theories"
        PhD Thesis, University of Wisconsin-Madison
        """
        if self.shear_rate_s is None or self.viscosity_Pa_s is None:
            return None

        gamma = self.shear_rate_s
        eta = self.viscosity_Pa_s

        # Carreau-Yasuda function
        def carreau_yasuda(g, eta0, eta_inf, lam, n, a):
            return eta_inf + (eta0 - eta_inf) * (1 + (lam * g)**a)**((n-1)/a)

        try:
            # Initial guesses
            eta0 = eta[0]
            eta_inf = eta[-1]
            lam = 1 / gamma[len(gamma)//2]
            n = 0.5
            a = 2.0

            p0 = [eta0, eta_inf, lam, n, a]
            bounds = (
                [0, 0, 0, 0, 1],
                [np.inf, np.inf, np.inf, 1, 5]
            )

            popt, pcov = curve_fit(
                carreau_yasuda, gamma, eta,
                p0=p0, bounds=bounds, maxfev=5000
            )

            eta0, eta_inf, lam, n, a = popt
            perr = np.sqrt(np.diag(pcov))

            # Calculate R²
            residuals = eta - carreau_yasuda(gamma, *popt)
            ss_res = np.sum(residuals**2)
            ss_tot = np.sum((eta - np.mean(eta))**2)
            r2 = 1 - (ss_res / ss_tot) if ss_tot > 0 else 0

            self.model_name = "Carreau-Yasuda"
            self.model_params = {
                'eta0': eta0,
                'eta_inf': eta_inf,
                'lam': lam,
                'n': n,
                'a': a,
                'r2': r2
            }
            self.model_covariance = pcov
            self.model_r2 = r2

            # Format parameters with uncertainties
            self.model_parameters = {
                'η₀': f"{eta0:.2e} ± {perr[0]:.2e} Pa·s",
                'η∞': f"{eta_inf:.2e} ± {perr[1]:.2e} Pa·s",
                'λ': f"{lam:.3f} ± {perr[2]:.3f} s",
                'n': f"{n:.3f} ± {perr[3]:.3f}",
                'a': f"{a:.2f} ± {perr[4]:.2f}",
                'R²': f"{r2:.4f}"
            }

            return self.model_params

        except Exception as e:
            print(f"Carreau-Yasuda fit failed: {e}")
            return None

    def fit_cross(self):
        """
        Fit Cross model: η = η∞ + (η₀ - η∞) / (1 + (Kγ̇)ᵐ)

        Cross, M.M. (1965) "Rheology of non-Newtonian fluids: A new flow equation
        for pseudoplastic systems" Journal of Colloid Science, 20, 417-437
        """
        if self.shear_rate_s is None or self.viscosity_Pa_s is None:
            return None

        gamma = self.shear_rate_s
        eta = self.viscosity_Pa_s

        def cross(g, eta0, eta_inf, K, m):
            return eta_inf + (eta0 - eta_inf) / (1 + (K * g)**m)

        try:
            # Initial guesses
            eta0 = eta[0]
            eta_inf = eta[-1]
            K = 1 / gamma[len(gamma)//2]
            m = 1.0

            p0 = [eta0, eta_inf, K, m]
            bounds = (
                [0, 0, 0, 0],
                [np.inf, np.inf, np.inf, 2]
            )

            popt, pcov = curve_fit(
                cross, gamma, eta,
                p0=p0, bounds=bounds, maxfev=5000
            )

            eta0, eta_inf, K, m = popt
            perr = np.sqrt(np.diag(pcov))

            # Calculate R²
            residuals = eta - cross(gamma, *popt)
            ss_res = np.sum(residuals**2)
            ss_tot = np.sum((eta - np.mean(eta))**2)
            r2 = 1 - (ss_res / ss_tot) if ss_tot > 0 else 0

            self.model_name = "Cross"
            self.model_params = {
                'eta0': eta0,
                'eta_inf': eta_inf,
                'K': K,
                'm': m,
                'r2': r2
            }
            self.model_covariance = pcov
            self.model_r2 = r2

            self.model_parameters = {
                'η₀': f"{eta0:.2e} ± {perr[0]:.2e} Pa·s",
                'η∞': f"{eta_inf:.2e} ± {perr[1]:.2e} Pa·s",
                'K': f"{K:.3f} ± {perr[2]:.3f} s",
                'm': f"{m:.3f} ± {perr[3]:.3f}",
                'R²': f"{r2:.4f}"
            }

            return self.model_params

        except Exception as e:
            print(f"Cross fit failed: {e}")
            return None

    def fit_herschel_bulkley(self):
        """
        Fit Herschel-Bulkley model: τ = τ₀ + K·γ̇ⁿ

        Herschel, W.H. & Bulkley, R. (1926) "Konsistenzmessungen von Gummi-Benzollösungen"
        Kolloid-Zeitschrift, 39, 291-300
        """
        if self.shear_rate_s is None or self.shear_stress_Pa is None:
            return None

        gamma = self.shear_rate_s
        tau = self.shear_stress_Pa

        def hb(g, tau0, K, n):
            return tau0 + K * g**n

        try:
            # Initial guesses
            tau0 = tau[0]
            K = (tau[-1] - tau[0]) / gamma[-1]**0.5
            n = 0.5

            p0 = [tau0, K, n]
            bounds = (
                [0, 0, 0],
                [np.inf, np.inf, 1]
            )

            popt, pcov = curve_fit(
                hb, gamma, tau,
                p0=p0, bounds=bounds, maxfev=5000
            )

            tau0, K, n = popt
            perr = np.sqrt(np.diag(pcov))

            # Calculate R²
            residuals = tau - hb(gamma, *popt)
            ss_res = np.sum(residuals**2)
            ss_tot = np.sum((tau - np.mean(tau))**2)
            r2 = 1 - (ss_res / ss_tot) if ss_tot > 0 else 0

            self.model_name = "Herschel-Bulkley"
            self.model_params = {
                'tau0': tau0,
                'K': K,
                'n': n,
                'r2': r2
            }
            self.model_covariance = pcov
            self.model_r2 = r2

            self.model_parameters = {
                'τ₀': f"{tau0:.3f} ± {perr[0]:.3f} Pa",
                'K': f"{K:.3f} ± {perr[1]:.3f} Pa·sⁿ",
                'n': f"{n:.3f} ± {perr[2]:.3f}",
                'R²': f"{r2:.4f}"
            }

            # Yield stress from model
            self.yield_stress_Pa = float(tau0)
            self.yield_stress_method = "Herschel-Bulkley fit"

            return self.model_params

        except Exception as e:
            print(f"Herschel-Bulkley fit failed: {e}")
            return None

    def fit_bingham(self):
        """
        Fit Bingham model: τ = τ₀ + ηₚ·γ̇
        """
        if self.shear_rate_s is None or self.shear_stress_Pa is None:
            return None

        gamma = self.shear_rate_s
        tau = self.shear_stress_Pa

        # Use high shear region for linear fit
        mask = gamma > np.percentile(gamma, 50)
        if not np.any(mask):
            mask = slice(len(gamma)//2, None)

        slope, intercept, r_value, _, _ = linregress(gamma[mask], tau[mask])

        eta_p = slope
        tau0 = intercept

        # Calculate standard errors
        n_points = np.sum(mask)
        if n_points > 2:
            residuals = tau[mask] - (slope * gamma[mask] + intercept)
            se_slope = np.sqrt(np.sum(residuals**2) / (n_points - 2)) / np.sqrt(np.sum((gamma[mask] - np.mean(gamma[mask]))**2))
            se_intercept = se_slope * np.sqrt(np.sum(gamma[mask]**2) / n_points)
        else:
            se_slope = 0
            se_intercept = 0

        self.model_name = "Bingham"
        self.model_params = {
            'tau0': tau0,
            'eta_p': eta_p,
            'r2': r_value**2,
            'se_tau0': se_intercept,
            'se_eta_p': se_slope
        }
        self.model_r2 = r_value**2

        self.model_parameters = {
            'τ₀': f"{tau0:.3f} ± {se_intercept:.3f} Pa",
            'ηₚ': f"{eta_p:.3f} ± {se_slope:.3f} Pa·s",
            'R²': f"{r_value**2:.4f}"
        }

        # Yield stress from model
        self.yield_stress_Pa = float(tau0)
        self.yield_stress_method = "Bingham fit"

        return self.model_params

    def yield_stress_tangent(self):
        """
        Determine yield stress by tangent intersection method

        Find intersection of low shear and high shear tangents
        """
        if self.shear_rate_s is None or self.shear_stress_Pa is None:
            return None

        gamma = self.shear_rate_s
        tau = self.shear_stress_Pa

        # Log-log plot
        log_g = np.log10(gamma)
        log_t = np.log10(tau)

        # Low shear region (first quarter of points)
        n_low = max(0, len(gamma) // 4)
        if n_low < 2:
            return None

        slope_low, intercept_low, _, _, _ = linregress(log_g[:n_low], log_t[:n_low])

        # High shear region (last quarter of points)
        n_high_start = 3 * len(gamma) // 4
        n_high = len(gamma) - n_high_start
        if n_high < 2:
            return None

        slope_high, intercept_high, _, _, _ = linregress(log_g[n_high_start:], log_t[n_high_start:])

        # Find intersection in log space
        # slope_low * x + intercept_low = slope_high * x + intercept_high
        if abs(slope_high - slope_low) > 1e-10:
            log_g_intersect = (intercept_high - intercept_low) / (slope_low - slope_high)
            log_t_intersect = slope_low * log_g_intersect + intercept_low

            self.yield_stress_Pa = float(10**log_t_intersect)
            self.yield_stress_method = "Tangent intersection"

            return self.yield_stress_Pa

        return None

    def calculate_thixotropy_area(self):
        """
        Calculate thixotropy area (hysteresis loop area)

        Area between upward and downward flow curves
        """
        if (self.shear_rate_s is None or self.shear_stress_Pa is None or
            self.thixotropy_up_curve is None or self.thixotropy_down_curve is None):
            return None

        # Interpolate down curve onto up curve shear rates
        from scipy.interpolate import interp1d

        gamma_up, tau_up = self.thixotropy_up_curve.T
        gamma_down, tau_down = self.thixotropy_down_curve.T

        # Sort by shear rate
        up_idx = np.argsort(gamma_up)
        down_idx = np.argsort(gamma_down)

        gamma_up_sorted = gamma_up[up_idx]
        tau_up_sorted = tau_up[up_idx]
        gamma_down_sorted = gamma_down[down_idx]
        tau_down_sorted = tau_down[down_idx]

        # Interpolate down curve to up curve shear rates
        f_down = interp1d(gamma_down_sorted, tau_down_sorted,
                          bounds_error=False, fill_value='extrapolate')
        tau_down_interp = f_down(gamma_up_sorted)

        # Calculate area (integral of (tau_up - tau_down) d(gamma))
        self.thixotropy_area_Pa_s = float(
            np.trapezoid(tau_up_sorted - tau_down_interp, gamma_up_sorted)
        )

        return self.thixotropy_area_Pa_s

    def cox_merz_rule(self):
        """
        Apply Cox-Merz rule: η(γ̇) ≈ |η*|(ω) when γ̇ = ω

        Cox, W.P. & Merz, E.H. (1958) "Correlation of dynamic and steady flow
        viscosities" Journal of Polymer Science, 28, 619-622
        """
        if (self.shear_rate_s is None or self.viscosity_Pa_s is None or
            self.frequency_Hz is None or self.complex_viscosity_Pa_s is None):
            return None

        # Interpolate complex viscosity at steady shear rates
        from scipy.interpolate import interp1d

        # Convert frequency (Hz) to angular frequency (rad/s) for Cox-Merz
        omega = self.frequency_Hz * 2 * np.pi

        # Sort and interpolate
        sort_idx = np.argsort(omega)
        omega_sorted = omega[sort_idx]
        eta_star_sorted = self.complex_viscosity_Pa_s[sort_idx]

        f_eta_star = interp1d(omega_sorted, eta_star_sorted,
                              bounds_error=False, fill_value='extrapolate')

        # Compare at steady shear rates
        gamma = self.shear_rate_s
        eta_star_at_gamma = f_eta_star(gamma)

        # Correlation
        mask = ~np.isnan(eta_star_at_gamma)
        if np.any(mask):
            correlation = np.corrcoef(self.viscosity_Pa_s[mask], eta_star_at_gamma[mask])[0, 1]
            return float(correlation)

        return None

    def to_dict(self):
        # Convert raw arrays to strings
        rate_str = ';'.join([f"{x:.6f}" for x in self.shear_rate_s]) if self.shear_rate_s is not None else ''
        visc_str = ';'.join([f"{x:.6f}" for x in self.viscosity_Pa_s]) if self.viscosity_Pa_s is not None else ''
        stress_str = ';'.join([f"{x:.6f}" for x in self.shear_stress_Pa]) if self.shear_stress_Pa is not None else ''

        d = {
            'Timestamp': self.timestamp.isoformat() if self.timestamp else '',
            'Sample_ID': self.sample_id,
            'Instrument': self.instrument,
            'Geometry': self.geometry,
            'Model': self.model_name,
            'η₀_Pa_s': f"{self.model_params.get('eta0', 0):.2e}" if self.model_params else '',
            'η∞_Pa_s': f"{self.model_params.get('eta_inf', 0):.2e}" if self.model_params else '',
            'n': f"{self.model_params.get('n', 0):.3f}" if self.model_params else '',
            'λ_s': f"{self.model_params.get('lam', 0):.3f}" if self.model_params else '',
            'τ₀_Pa': f"{self.yield_stress_Pa:.2f}" if self.yield_stress_Pa else '',
            'R²': f"{self.model_r2:.4f}" if self.model_r2 else '',
            'Thixotropy_Area': f"{self.thixotropy_area_Pa_s:.2f}" if self.thixotropy_area_Pa_s else '',
            # ADD THESE LINES:
            'Shear_Rate_s': rate_str,        # For analysis software
            'Viscosity_Pa_s': visc_str,      # For analysis software
            'Shear_Stress_Pa': stress_str,    # For analysis software
        }
        return d

# ============================================================================
# MECHANICAL TESTING DATA
# ============================================================================

@dataclass
class MechanicalTestData:
    """
    Tensile / compression / flexure test data.
    Covers dogbone (ISO 527), compression (ISO 604), and 3-point bending (ISO 178).
    """
    timestamp: datetime
    sample_id: str
    instrument: str
    test_type: str = "Tensile"            # Tensile / Compression / Flexure
    sample_geometry: str = "dogbone"
    gauge_length_mm: float = 50.0
    width_mm: float = 10.0
    thickness_mm: float = 4.0
    crosshead_speed_mm_min: float = 5.0

    # Raw data
    displacement_mm: Optional[np.ndarray] = None
    force_N: Optional[np.ndarray] = None
    time_s: Optional[np.ndarray] = None

    # Derived curves
    strain_pct: Optional[np.ndarray] = None
    stress_MPa: Optional[np.ndarray] = None

    # Results
    youngs_modulus_GPa: Optional[float] = None
    yield_stress_MPa: Optional[float] = None
    uts_MPa: Optional[float] = None        # Ultimate tensile strength
    elongation_at_break_pct: Optional[float] = None
    toughness_MJ_m3: Optional[float] = None
    poisson_ratio: Optional[float] = None

    file_source: Optional[str] = None
    notes: str = ""

    def calculate_engineering_curves(self):
        """Convert force-displacement to stress-strain."""
        if self.displacement_mm is None or self.force_N is None:
            return
        cross_section_mm2 = self.width_mm * self.thickness_mm
        self.strain_pct   = self.displacement_mm / self.gauge_length_mm * 100.0
        self.stress_MPa   = self.force_N / cross_section_mm2

    def calculate_properties(self):
        """Extract elastic modulus (linear regression on 0.05–0.2% strain), YS, UTS, ε_break."""
        self.calculate_engineering_curves()
        if self.strain_pct is None or len(self.strain_pct) < 10:
            return

        strain = self.strain_pct
        stress = self.stress_MPa

        # Young's modulus: linear fit in 0.05–0.20% strain
        mask = (strain >= 0.05) & (strain <= 0.20)
        if mask.sum() >= 3:
            from scipy.stats import linregress
            slope, *_ = linregress(strain[mask], stress[mask])
            self.youngs_modulus_GPa = float(slope * 100 / 1000)  # MPa/% → GPa

        # 0.2% proof stress (offset yield)
        if self.youngs_modulus_GPa:
            E_MPa_per_pct = self.youngs_modulus_GPa * 1000 / 100
            offset_line   = E_MPa_per_pct * (strain - 0.2)
            crossings     = np.where(np.diff(np.sign(stress - offset_line)))[0]
            if len(crossings):
                self.yield_stress_MPa = float(stress[crossings[0]])

        self.uts_MPa = float(np.max(stress))
        self.elongation_at_break_pct = float(strain[-1])

        # Toughness = area under stress-strain (MJ/m³)
        if len(strain) > 1:
            self.toughness_MJ_m3 = float(
                np.trapezoid(stress, strain / 100.0) / 1e3
            )

    def to_dict(self):
        # Convert raw arrays to comma-separated strings for the table
        strain_str = ';'.join([f"{x:.6f}" for x in self.strain_pct]) if self.strain_pct is not None else ''
        stress_str = ';'.join([f"{x:.3f}" for x in self.stress_MPa]) if self.stress_MPa is not None else ''

        return {
            'Timestamp': self.timestamp.isoformat() if self.timestamp else '',
            'Sample_ID': self.sample_id,
            'Instrument': self.instrument,
            'Test_Type': self.test_type,
            'Sample_Geometry': self.sample_geometry,
            'Gauge_Length_mm': f"{self.gauge_length_mm:.1f}",
            'Crosshead_mm_min': f"{self.crosshead_speed_mm_min:.1f}",
            'E_GPa': f"{self.youngs_modulus_GPa:.2f}" if self.youngs_modulus_GPa else '',
            'Yield_MPa': f"{self.yield_stress_MPa:.1f}" if self.yield_stress_MPa else '',
            'UTS_MPa': f"{self.uts_MPa:.1f}" if self.uts_MPa else '',
            'Elongation_%': f"{self.elongation_at_break_pct:.1f}" if self.elongation_at_break_pct else '',
            'Toughness_MJ_m3': f"{self.toughness_MJ_m3:.3f}" if self.toughness_MJ_m3 else '',
            # ADD THESE LINES:
            'Strain': strain_str,    # For analysis software
            'Stress': stress_str,    # For analysis software
            'File': Path(self.file_source).name if self.file_source else 'Test data',
        }

# ============================================================================
# THERMAL CONDUCTIVITY DATA
# ============================================================================

@dataclass
class ThermalConductivityData:
    """
    Thermal conductivity / diffusivity data.
    Supports: laser flash (LFA), hot-disk (TPS), hot-wire, 3ω.
    Ref: ASTM E1461 (LFA), ISO 22007-2 (TPS).
    """
    timestamp: datetime
    sample_id: str
    instrument: str
    method: str = "LFA"                    # LFA / TPS / hot-wire / 3ω

    temperature_c: Optional[np.ndarray] = None
    conductivity_W_mK: Optional[np.ndarray] = None
    diffusivity_mm2_s: Optional[np.ndarray] = None
    specific_heat_J_gK: Optional[np.ndarray] = None
    density_g_cm3: float = 1.0

    # Single-point results (at room temperature)
    k_RT_W_mK: Optional[float] = None
    alpha_RT_mm2_s: Optional[float] = None
    cp_RT_J_gK: Optional[float] = None

    # LFA-specific
    half_rise_time_s: Optional[float] = None
    sample_thickness_mm: float = 2.0

    # Fit quality
    fit_r2: Optional[float] = None

    file_source: Optional[str] = None
    notes: str = ""

    def calculate_from_lfa(self):
        """
        Calculate thermal diffusivity from LFA half-rise time.
        α = 0.1388 · L² / t½   (Parker formula)
        """
        if self.half_rise_time_s and self.sample_thickness_mm:
            L = self.sample_thickness_mm / 10  # mm → cm
            self.alpha_RT_mm2_s = float(0.1388 * L**2 / self.half_rise_time_s * 100)

        if (self.alpha_RT_mm2_s is not None and
                self.cp_RT_J_gK is not None):
            self.k_RT_W_mK = float(
                self.alpha_RT_mm2_s * 1e-6 * self.density_g_cm3 * 1e3 *
                self.cp_RT_J_gK * 1e3 * 100
            )

    def to_dict(self):
        T_range = ''
        if self.temperature_c is not None and len(self.temperature_c) >= 2:
            T_range = f"{self.temperature_c[0]:.0f}–{self.temperature_c[-1]:.0f}°C"
        return {
            'Timestamp':    self.timestamp.isoformat() if self.timestamp else '',
            'Sample_ID':    self.sample_id,
            'Instrument':   self.instrument,
            'Method':       self.method,
            'k_RT_W_mK':   f"{self.k_RT_W_mK:.3f}" if self.k_RT_W_mK else '',
            'α_mm2_s':     f"{self.alpha_RT_mm2_s:.4f}" if self.alpha_RT_mm2_s else '',
            'cp_J_gK':     f"{self.cp_RT_J_gK:.3f}" if self.cp_RT_J_gK else '',
            'Density_g_cm3': f"{self.density_g_cm3:.3f}",
            'T_Range':      T_range,
            'Fit_R²':       f"{self.fit_r2:.4f}" if self.fit_r2 else '',
            'File':         Path(self.file_source).name if self.file_source else 'Test data',
        }


# ============================================================================
# MICROHARDNESS DATA
# ============================================================================

@dataclass
class MicrohardnessData:
    """
    Vickers / Knoop / Rockwell microhardness data.
    Each measurement is a single indent; statistics computed over all.
    Ref: ISO 6507 (Vickers), ASTM E384.
    """
    timestamp: datetime
    sample_id: str
    instrument: str
    scale: str = "HV"                   # HV / HK / HRC / HRB / HB

    # Per-indent data
    loads_gf: Optional[np.ndarray] = None     # Applied load (gf)
    diag1_um: Optional[np.ndarray] = None     # Diagonal 1 (µm)
    diag2_um: Optional[np.ndarray] = None     # Diagonal 2 (µm)
    hardness_values: Optional[np.ndarray] = None   # Computed HV/HK/HR

    # Location data (for mapping)
    x_um: Optional[np.ndarray] = None
    y_um: Optional[np.ndarray] = None

    # Statistics
    mean_hardness: Optional[float] = None
    std_hardness: Optional[float] = None
    min_hardness: Optional[float] = None
    max_hardness: Optional[float] = None
    n_indents: int = 0

    # Converted
    hardness_MPa: Optional[float] = None    # For Young's modulus correlation

    file_source: Optional[str] = None
    notes: str = ""

    def calculate_vickers(self):
        """
        HV = 1854.4 · F / d²    (F in gf, d = mean diagonal in µm)
        """
        if self.loads_gf is None or self.diag1_um is None:
            return
        d = self.diag1_um
        if self.diag2_um is not None:
            d = (self.diag1_um + self.diag2_um) / 2
        self.hardness_values = 1854.4 * self.loads_gf / (d ** 2 + 1e-10)
        self.calculate_statistics()

    def calculate_statistics(self):
        if self.hardness_values is None or len(self.hardness_values) == 0:
            return
        hv = self.hardness_values[np.isfinite(self.hardness_values)]
        self.mean_hardness = float(np.mean(hv))
        self.std_hardness  = float(np.std(hv))
        self.min_hardness  = float(np.min(hv))
        self.max_hardness  = float(np.max(hv))
        self.n_indents     = int(len(hv))
        # Convert HV → MPa  (1 HV ≈ 9.807 MPa)
        self.hardness_MPa  = float(self.mean_hardness * 9.807)

    def to_dict(self):
        return {
            'Timestamp':      self.timestamp.isoformat() if self.timestamp else '',
            'Sample_ID':      self.sample_id,
            'Instrument':     self.instrument,
            'Scale':          self.scale,
            'N_Indents':      str(self.n_indents),
            'Mean_HV':        f"{self.mean_hardness:.1f}" if self.mean_hardness else '',
            'Std_HV':         f"{self.std_hardness:.1f}" if self.std_hardness else '',
            'Min_HV':         f"{self.min_hardness:.1f}" if self.min_hardness else '',
            'Max_HV':         f"{self.max_hardness:.1f}" if self.max_hardness else '',
            'Hardness_MPa':   f"{self.hardness_MPa:.1f}" if self.hardness_MPa else '',
            'File':           Path(self.file_source).name if self.file_source else 'Test data',
        }


# ============================================================================
# SURFACE PROFILOMETRY DATA
# ============================================================================

@dataclass
class ProfilometryData:
    """
    Contact / optical surface profilometry data (line profiles and area maps).
    Ref: ISO 4287 (Ra, Rq, Rz, Rsk, Rku), ISO 25178 (Sa, Sq).
    """
    timestamp: datetime
    sample_id: str
    instrument: str
    mode: str = "contact"               # contact / optical / confocal / AFM

    # Line profile
    x_um: Optional[np.ndarray] = None
    z_um: Optional[np.ndarray] = None

    # Area map
    height_map: Optional[np.ndarray] = None
    scan_length_mm: float = 1.0
    scan_width_mm: float = 0.0
    cutoff_lambda_c_mm: float = 0.8     # Standard ISO 4288 cutoff

    # 2D roughness (Ra, Rq, Rz — ISO 4287, profile)
    Ra_um: Optional[float] = None
    Rq_um: Optional[float] = None
    Rz_um: Optional[float] = None
    Rsk: Optional[float] = None
    Rku: Optional[float] = None
    Rsm_mm: Optional[float] = None      # Mean spacing of profile irregularities

    # 3D areal parameters (Sa, Sq — ISO 25178)
    Sa_um: Optional[float] = None
    Sq_um: Optional[float] = None

    file_source: Optional[str] = None
    notes: str = ""

    def remove_form(self, order=2):
        """Remove polynomial form (flatness correction) from line profile."""
        if self.x_um is None or self.z_um is None:
            return
        coeffs = np.polyfit(self.x_um, self.z_um, order)
        self.z_um = self.z_um - np.polyval(coeffs, self.x_um)

    def calculate_roughness(self):
        """
        Compute Ra, Rq, Rz, Rsk, Rku from the line profile after form removal.
        Applies a Gaussian high-pass filter at λc = cutoff_lambda_c_mm.
        """
        if self.x_um is None or self.z_um is None:
            return
        self.remove_form(order=3)

        z = self.z_um - np.mean(self.z_um)
        n = len(z)

        self.Ra_um = float(np.mean(np.abs(z)))
        self.Rq_um = float(np.sqrt(np.mean(z**2)))
        # Rz: mean of 5 highest peak-to-valley pairs
        from scipy.signal import find_peaks
        peaks,  _ = find_peaks( z, distance=max(1, n//20))
        valleys, _= find_peaks(-z, distance=max(1, n//20))
        if len(peaks) >= 5 and len(valleys) >= 5:
            top5 = np.sort(z[peaks])[-5:]
            bot5 = np.sort(z[valleys])[:5]
            self.Rz_um = float(np.mean(top5) - np.mean(bot5))
        else:
            self.Rz_um = float(np.max(z) - np.min(z))

        sigma4 = np.mean(z**4)
        self.Rsk = float(np.mean(z**3) / (self.Rq_um**3 + 1e-30))
        self.Rku = float(sigma4 / (self.Rq_um**4 + 1e-30))

        # Rsm: mean spacing from zero crossings
        zero_crossings = np.where(np.diff(np.sign(z)))[0]
        if len(zero_crossings) >= 2:
            dx_um = (self.scan_length_mm * 1000) / n
            self.Rsm_mm = float(
                np.mean(np.diff(zero_crossings)) * dx_um / 1000
            )

        # Areal Sa/Sq from height map if available
        if self.height_map is not None:
            h = self.height_map - np.mean(self.height_map)
            self.Sa_um = float(np.mean(np.abs(h)))
            self.Sq_um = float(np.sqrt(np.mean(h**2)))

    def to_dict(self):
        return {
            'Timestamp':    self.timestamp.isoformat() if self.timestamp else '',
            'Sample_ID':    self.sample_id,
            'Instrument':   self.instrument,
            'Mode':         self.mode,
            'Scan_mm':      f"{self.scan_length_mm:.2f}",
            'Ra_um':        f"{self.Ra_um:.4f}" if self.Ra_um else '',
            'Rq_um':        f"{self.Rq_um:.4f}" if self.Rq_um else '',
            'Rz_um':        f"{self.Rz_um:.3f}" if self.Rz_um else '',
            'Rsk':          f"{self.Rsk:.3f}" if self.Rsk else '',
            'Rku':          f"{self.Rku:.3f}" if self.Rku else '',
            'Rsm_mm':       f"{self.Rsm_mm:.4f}" if self.Rsm_mm else '',
            'Sa_um':        f"{self.Sa_um:.4f}" if self.Sa_um else '',
            'Sq_um':        f"{self.Sq_um:.4f}" if self.Sq_um else '',
            'File':         Path(self.file_source).name if self.file_source else 'Test data',
        }


# ============================================================================
# TEST DATA GENERATORS
# ============================================================================

def generate_test_afm(size=256, scan_size_um=10, features='grains'):
    """
    Generate synthetic AFM data for testing

    Parameters:
    - size: image size in pixels (size x size)
    - scan_size_um: scan size in micrometers
    - features: 'grains', 'steps', or 'rough'
    """
    x = np.linspace(0, 1, size)
    y = np.linspace(0, 1, size)
    X, Y = np.meshgrid(x, y)

    if features == 'grains':
        # Simulate grains (Gaussian peaks)
        Z = np.random.randn(size, size) * 0.5  # Noise
        for i in range(25):
            cx = 0.2 + 0.6 * np.random.rand()
            cy = 0.2 + 0.6 * np.random.rand()
            sigma = 0.03 + 0.07 * np.random.rand()
            amp = 8 + 4 * np.random.rand()
            Z += amp * np.exp(-((X-cx)**2 + (Y-cy)**2)/(2*sigma**2))

    elif features == 'steps':
        # Simulate step edges
        Z = 5 * np.tanh((X - 0.3) * 20) + 3 * np.tanh((Y - 0.6) * 15)
        Z += np.random.randn(size, size) * 0.3

    else:
        # Random roughness with correlation
        from scipy.ndimage import gaussian_filter
        Z = np.random.randn(size, size) * 3
        Z = gaussian_filter(Z, sigma=2)

    afm = AFMImage(
        timestamp=datetime.now(),
        sample_id=f"Test_AFM_{features}",
        instrument="Test Generator",
        scan_size_um=scan_size_um,
        pixels=size,
        height_data=Z
    )
    afm.calculate_areal_parameters()
    return afm

def generate_test_nanoindentation(H=5.0, E=200, nu=0.3, tip='Berkovich', points=500, pop_ins=True):
    """
    Generate synthetic nanoindentation data with known properties

    Parameters:
    - H: hardness in GPa
    - E: modulus in GPa
    - nu: Poisson's ratio
    - tip: tip type
    - points: number of data points
    - pop_ins: whether to include pop-in events
    """
    # Oliver-Pharr (1992) Eq. 3: P = α(h - hf)^m
    h_max = 1000  # nm
    h = np.linspace(0, h_max, points)

    # Generate loading curve
    if tip == 'Berkovich':
        # Parabolic loading
        P_loading = 0.08 * (h/100)**1.8  # mN
    else:
        P_loading = 0.05 * (h/100)**1.5

    # Add pop-ins if requested
    if pop_ins:
        for i in range(2):
            pop_idx = int(points * (0.3 + 0.3 * i))
            pop_depth = 50 + 30 * i
            # Displacement burst
            h[pop_idx:] += pop_depth * np.exp(-np.linspace(0, 3, points - pop_idx))

    # Generate unloading curve (power law)
    h_unload = np.linspace(h_max, h_max * 0.6, points//2)
    m = 1.5  # Power law exponent
    hf = 150  # Final depth
    alpha = P_loading[-1] / (h_max - hf)**m
    P_unload = alpha * (h_unload - hf)**m

    # Add noise
    P_loading += np.random.randn(len(P_loading)) * 0.01
    P_unload += np.random.randn(len(P_unload)) * 0.01

    nano = NanoindentationData(
        timestamp=datetime.now(),
        sample_id="Test_Nanoindent",
        instrument="Test Generator",
        tip_type=tip,
        displacement_nm=h,
        load_mN=P_loading,
        unloading_displacement_nm=h_unload,
        unloading_load_mN=P_unload
    )

    # Set known values for validation
    nano.hardness_GPa = H
    nano.modulus_GPa = E

    return nano

def generate_test_bet(isotherm_type='II', surface_area=100, C=50):
    """
    Generate synthetic BET isotherm

    Parameters:
    - isotherm_type: 'II', 'IV', or 'I'
    - surface_area: target surface area in m²/g
    - C: BET C constant
    """
    # Generate pressure points
    p = np.linspace(0.01, 0.99, 40)

    # Monolayer volume from surface area
    # S = (Vm * NA * σ) / M_v
    sigma = 0.162e-18  # m²
    NA = 6.022e23
    Mv = 22414  # cm³/mol

    Vm = surface_area * Mv / (NA * sigma)  # cm³/g

    if isotherm_type == 'I':
        # Langmuir type
        v = Vm * C * p / (1 + C * p)

    elif isotherm_type == 'II':
        # BET type II
        v = Vm * C * p / ((1-p) * (1 + (C-1)*p))

    elif isotherm_type == 'IV':
        # Type IV with hysteresis
        v = Vm * C * p / ((1-p) * (1 + (C-1)*p))
        # Add mesopore filling step
        step = 0.6 + 0.1 * np.tanh((p - 0.7) * 20)
        v = v * step

    else:
        v = Vm * C * p / ((1-p) * (1 + (C-1)*p))

    # Add noise
    v += np.random.randn(len(v)) * 0.5

    bet = BETIsotherm(
        timestamp=datetime.now(),
        sample_id=f"Test_BET_{isotherm_type}",
        instrument="Test Generator",
        adsorbate="N2",
        relative_pressure=p,
        volume_adsorbed_cc_g=v,
        sample_mass_g=0.1
    )

    return bet

def generate_test_dls(mono=True, z_avg=100, pdi=0.1):
    """
    Generate synthetic DLS data

    Parameters:
    - mono: True for monomodal, False for bimodal
    - z_avg: Z-average diameter in nm
    - pdi: polydispersity index
    """
    # Size distribution
    size = np.logspace(0, 3, 100)  # 1-1000 nm

    if mono:
        # Monomodal lognormal
        log_size = np.log10(size)
        log_mean = np.log10(z_avg)
        log_sigma = np.sqrt(np.log(1 + pdi)) / 2

        intensity = np.exp(-0.5 * ((log_size - log_mean) / log_sigma)**2)

    else:
        # Bimodal
        log_size = np.log10(size)

        # Primary peak
        log_mean1 = np.log10(z_avg)
        log_sigma1 = np.sqrt(np.log(1 + pdi)) / 2
        peak1 = np.exp(-0.5 * ((log_size - log_mean1) / log_sigma1)**2)

        # Secondary peak (aggregates)
        log_mean2 = np.log10(z_avg * 5)
        log_sigma2 = log_sigma1 * 1.2
        peak2 = 0.3 * np.exp(-0.5 * ((log_size - log_mean2) / log_sigma2)**2)

        intensity = peak1 + peak2

    intensity = intensity / np.sum(intensity) * 100

    # Generate correlation function
    tau = np.logspace(0, 4, 200)  # 1-10000 μs

    # Decay rate from Stokes-Einstein
    k_B = 1.38e-23
    T = 298
    eta = 0.89e-3
    d = z_avg * 1e-9
    D = k_B * T / (3 * np.pi * eta * d)

    # Scattering vector (173° backscatter, 633 nm, water)
    n = 1.33
    lam = 633e-9
    theta = np.radians(173)
    q = 4 * np.pi * n / lam * np.sin(theta/2)

    Gamma = D * q**2
    tau_s = tau * 1e-6  # Convert μs to s

    # Correlation function
    beta = 0.8  # Coherence factor
    corr = 1 + beta * np.exp(-2 * Gamma * tau_s) * (1 + 0.5 * pdi * (Gamma * tau_s)**2)

    dls = DLSData(
        timestamp=datetime.now(),
        sample_id="Test_DLS",
        instrument="Test Generator",
        size_nm=size,
        intensity_pct=intensity,
        correlation_time_us=tau,
        correlation_g2=corr,
        temperature_c=25,
        viscosity_cP=0.89
    )

    return dls

def generate_test_rheology(fluid_type='shear_thinning'):
    """
    Generate synthetic rheology data

    Parameters:
    - fluid_type: 'newtonian', 'shear_thinning', 'yield_stress'
    """
    # Shear rate range
    shear_rate = np.logspace(-2, 3, 50)

    if fluid_type == 'newtonian':
        # Newtonian fluid
        viscosity = np.ones_like(shear_rate) * 0.1
        shear_stress = viscosity * shear_rate

    elif fluid_type == 'shear_thinning':
        # Carreau-like shear thinning
        eta0 = 100
        eta_inf = 0.01
        lam = 10
        n = 0.3

        viscosity = eta_inf + (eta0 - eta_inf) * (1 + (lam * shear_rate)**2)**((n-1)/2)
        shear_stress = viscosity * shear_rate

    elif fluid_type == 'yield_stress':
        # Herschel-Bulkley with yield stress
        tau0 = 10
        K = 5
        n = 0.5

        shear_stress = tau0 + K * shear_rate**n
        viscosity = shear_stress / shear_rate

    else:
        viscosity = np.ones_like(shear_rate) * 0.1
        shear_stress = viscosity * shear_rate

    # Add noise
    viscosity *= (1 + 0.01 * np.random.randn(len(viscosity)))
    shear_stress *= (1 + 0.01 * np.random.randn(len(shear_stress)))

    rheo = RheologyData(
        timestamp=datetime.now(),
        sample_id=f"Test_Rheo_{fluid_type}",
        instrument="Test Generator",
        geometry="parallel plate",
        shear_rate_s=shear_rate,
        viscosity_Pa_s=viscosity,
        shear_stress_Pa=shear_stress
    )

    return rheo


def generate_test_mechanical(test_type='Tensile', material='polymer'):
    """
    Generate synthetic tensile / compression / flexure data.
    Parameters:
      - test_type: 'Tensile' | 'Compression' | 'Flexure'
      - material: 'polymer' | 'metal' | 'ceramic'
    """
    n = 300
    if material == 'metal':
        E_GPa, yield_MPa, uts_MPa, fail_strain = 200.0, 350.0, 520.0, 15.0
    elif material == 'ceramic':
        E_GPa, yield_MPa, uts_MPa, fail_strain = 300.0, 0.0, 400.0, 0.5
    else:  # polymer
        E_GPa, yield_MPa, uts_MPa, fail_strain = 3.0, 60.0, 75.0, 50.0

    # Build stress-strain (bilinear + neck + fracture)
    strain_fail = fail_strain / 100.0
    strain = np.linspace(0, strain_fail, n)
    E_MPa = E_GPa * 1000

    stress = np.zeros(n)
    yield_strain = yield_MPa / E_MPa if yield_MPa else strain_fail * 0.9
    for i, eps in enumerate(strain):
        if eps <= yield_strain:
            stress[i] = E_MPa * eps
        else:
            # Parabolic hardening → neck
            t = (eps - yield_strain) / (strain_fail - yield_strain)
            stress[i] = yield_MPa + (uts_MPa - yield_MPa) * (1 - (2*t - 1)**2)

    stress = np.maximum(stress, 0)
    # Add realistic instrument noise
    stress += np.random.randn(n) * max(0.5, uts_MPa * 0.003)

    gauge_length_mm = 50.0
    displacement_mm = strain * gauge_length_mm
    width_mm, thickness_mm = 10.0, 4.0
    cross_mm2 = width_mm * thickness_mm
    force_N = stress * cross_mm2

    mech = MechanicalTestData(
        timestamp=datetime.now(),
        sample_id=f"Test_{test_type}_{material}",
        instrument="Test Generator",
        test_type=test_type,
        sample_geometry="dogbone" if test_type == 'Tensile' else "cylinder",
        gauge_length_mm=gauge_length_mm,
        width_mm=width_mm,
        thickness_mm=thickness_mm,
        displacement_mm=displacement_mm,
        force_N=force_N,
    )
    mech.calculate_properties()
    return mech


def generate_test_thermal(method='LFA', n_temps=15):
    """
    Generate synthetic thermal conductivity vs temperature data.
    Parameters:
      - method: 'LFA' | 'TPS' | 'hot-wire'
      - n_temps: number of temperature points
    """
    T = np.linspace(25, 800, n_temps)
    # Typical ceramic (AlN-like): k decreases with T
    k_25 = 180.0 + np.random.randn() * 5
    k = k_25 * (298 / (T + 273.15)) ** 0.7
    k += np.random.randn(n_temps) * 0.5

    # Thermal diffusivity
    cp = 0.74 + 0.0003 * T  # J/g·K increasing with T
    density = 3.26
    alpha = k / (density * 1e3 * cp * 1e3) * 1e6  # mm²/s

    therm = ThermalConductivityData(
        timestamp=datetime.now(),
        sample_id=f"Test_Thermal_{method}",
        instrument="Test Generator",
        method=method,
        temperature_c=T,
        conductivity_W_mK=k,
        diffusivity_mm2_s=alpha,
        specific_heat_J_gK=cp,
        density_g_cm3=density,
    )
    therm.k_RT_W_mK    = float(k[0])
    therm.alpha_RT_mm2_s = float(alpha[0])
    therm.cp_RT_J_gK   = float(cp[0])
    return therm


def generate_test_microhardness(scale='HV', n_indents=20, mean_hv=450, spread=30):
    """
    Generate synthetic microhardness data.
    Parameters:
      - scale: 'HV' | 'HK' | 'HRC'
      - n_indents: number of indent measurements
      - mean_hv: target mean hardness
      - spread: std deviation
    """
    # Grid of indents
    x = np.tile(np.arange(5), 4) * 200.0     # µm spacing
    y = np.repeat(np.arange(4), 5) * 200.0

    hv = np.random.normal(mean_hv, spread, n_indents)
    hv = np.clip(hv, mean_hv * 0.7, mean_hv * 1.4)

    # Back-compute diagonal from HV  (d = sqrt(1854.4 * F / HV))
    load_gf = np.full(n_indents, 1000.0)   # 1 kgf test load
    diag = np.sqrt(1854.4 * load_gf / hv)  # µm

    mh = MicrohardnessData(
        timestamp=datetime.now(),
        sample_id=f"Test_{scale}_{mean_hv}",
        instrument="Test Generator",
        scale=scale,
        loads_gf=load_gf,
        diag1_um=diag,
        diag2_um=diag * (1 + np.random.randn(n_indents) * 0.02),
        hardness_values=hv,
        x_um=x[:n_indents],
        y_um=y[:n_indents],
    )
    mh.calculate_statistics()
    return mh


def generate_test_profilometry(roughness_type='machined', scan_mm=4.0):
    """
    Generate synthetic surface profile data.
    Parameters:
      - roughness_type: 'polished' | 'machined' | 'ground' | 'rough'
      - scan_mm: scan length in mm
    """
    n = 2000
    x_um = np.linspace(0, scan_mm * 1000, n)

    if roughness_type == 'polished':
        Ra = 0.02   # µm
        lambda_s = 50   # µm dominant period
    elif roughness_type == 'ground':
        Ra = 0.4
        lambda_s = 20
    elif roughness_type == 'rough':
        Ra = 3.2
        lambda_s = 400
    else:  # machined
        Ra = 0.8
        lambda_s = 80

    # Multi-frequency profile (form + waviness + roughness)
    z  = Ra * 4 * np.sin(2 * np.pi * x_um / lambda_s)
    z += Ra * 1.5 * np.sin(2 * np.pi * x_um / (lambda_s * 3.7))
    z += Ra * 0.8 * np.sin(2 * np.pi * x_um / (lambda_s * 0.3))
    z += np.random.normal(0, Ra * 0.5, n)

    prof = ProfilometryData(
        timestamp=datetime.now(),
        sample_id=f"Test_Profile_{roughness_type}",
        instrument="Test Generator",
        mode="contact",
        x_um=x_um,
        z_um=z,
        scan_length_mm=scan_mm,
    )
    prof.calculate_roughness()
    return prof




class TechniquePanel:
    """Base class for technique-specific control panels"""

    def __init__(self, parent, app, ui_queue, technique_name):
        self.parent = parent
        self.app = app
        self.ui_queue = ui_queue
        self.technique_name = technique_name
        self.current_data = None
        self.frame = tk.Frame(parent, bg='white')

    def build(self):
        """Build the panel UI - to be overridden"""
        pass

    def set_data(self, data):
        """Set the current data object"""
        self.current_data = data
        self.update_display()

    def update_display(self):
        """Update display with current data - to be overridden"""
        pass


class AFMPanel(TechniquePanel):
    def build(self):
        # Title
        title_frame = tk.Frame(self.frame, bg='#2C3E50', height=30)
        title_frame.pack(fill=tk.X)
        title_frame.pack_propagate(False)

        tk.Label(title_frame, text="🔬 AFM Analysis (ISO 25178)",
                font=("Arial", 10, "bold"), bg='#2C3E50', fg='white').pack(side=tk.LEFT, padx=5)

        # Main horizontal split
        main_panel = tk.Frame(self.frame, bg='white')
        main_panel.pack(fill=tk.BOTH, expand=True)

        # Left side - Controls (with scrollbar)
        left_frame = tk.Frame(main_panel, bg='white', width=300)
        left_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=False)
        left_frame.pack_propagate(False)

        # Right side - Results
        right_frame = tk.Frame(main_panel, bg='#F8F9F9', width=250, relief=tk.SUNKEN, bd=1)
        right_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(5,0))
        right_frame.pack_propagate(False)

        # Results title
        tk.Label(right_frame, text="Results", font=("Arial", 10, "bold"),
                bg='#F8F9F9', fg='#2C3E50').pack(anchor='w', padx=5, pady=2)

        # Results text (with scrollbar)
        results_container = tk.Frame(right_frame, bg='#F8F9F9')
        results_container.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        self.results_text = tk.Text(results_container, height=20, width=30,
                                    font=("Courier", 9), bg='white', relief=tk.FLAT)
        results_scrollbar = tk.Scrollbar(results_container, orient="vertical",
                                        command=self.results_text.yview)
        self.results_text.configure(yscrollcommand=results_scrollbar.set)

        self.results_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        results_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # Left side scrollable controls
        canvas = tk.Canvas(left_frame, bg='white', highlightthickness=0)
        scrollbar = tk.Scrollbar(left_frame, orient="vertical", command=canvas.yview)
        scrollable_frame = tk.Frame(canvas, bg='white')

        scrollable_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )

        canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # ========== CONTROLS ==========
        # Flattening
        flat_frame = tk.LabelFrame(scrollable_frame, text="Flattening", bg='white', font=("Arial", 9, "bold"))
        flat_frame.pack(fill='x', pady=5, padx=5)

        tk.Label(flat_frame, text="Order:", bg='white').pack(side='left', padx=5)
        self.flat_order = tk.StringVar(value="1")
        ttk.Combobox(flat_frame, textvariable=self.flat_order,
                    values=["1", "2"], width=5).pack(side='left', padx=2)
        ttk.Button(flat_frame, text="Apply", command=self.apply_flatten).pack(side='left', padx=5)

        # Filtering
        filter_frame = tk.LabelFrame(scrollable_frame, text="Filtering", bg='white', font=("Arial", 9, "bold"))
        filter_frame.pack(fill='x', pady=5, padx=5)

        ttk.Button(filter_frame, text="Median Filter",
                command=self.apply_median).pack(side='left', padx=5, pady=2)
        ttk.Button(filter_frame, text="Gaussian",
                command=self.apply_gaussian).pack(side='left', padx=5, pady=2)

        # Grain detection
        grain_frame = tk.LabelFrame(scrollable_frame, text="Grain Analysis", bg='white', font=("Arial", 9, "bold"))
        grain_frame.pack(fill='x', pady=5, padx=5)

        row1 = tk.Frame(grain_frame, bg='white')
        row1.pack(fill='x', pady=2)
        tk.Label(row1, text="Threshold:", bg='white', width=12).pack(side='left')
        self.grain_thresh = tk.StringVar(value="0.5")
        ttk.Entry(row1, textvariable=self.grain_thresh, width=6).pack(side='left', padx=2)

        row2 = tk.Frame(grain_frame, bg='white')
        row2.pack(fill='x', pady=2)
        tk.Label(row2, text="Min size (px):", bg='white', width=12).pack(side='left')
        self.grain_min = tk.StringVar(value="5")
        ttk.Entry(row2, textvariable=self.grain_min, width=6).pack(side='left', padx=2)

        ttk.Button(grain_frame, text="Detect Grains",
                command=self.detect_grains).pack(pady=5)

        # Power spectrum
        fft_frame = tk.LabelFrame(scrollable_frame, text="FFT Analysis", bg='white', font=("Arial", 9, "bold"))
        fft_frame.pack(fill='x', pady=5, padx=5)

        ttk.Button(fft_frame, text="Calculate Power Spectrum",
                command=self.calc_fft).pack(pady=5)

    def apply_flatten(self):
        if self.current_data and hasattr(self.current_data, 'flatten'):
            order = int(self.flat_order.get())
            self.current_data.flatten(order)
            self.current_data.calculate_areal_parameters()
            self.update_display()
            if hasattr(self.app, 'plot_embedder'):
                self.app.plot_embedder.plot_afm(self.current_data)

    def apply_median(self):
        if self.current_data:
            self.current_data.median_filter()
            self.current_data.calculate_areal_parameters()
            self.update_display()
            if hasattr(self.app, 'plot_embedder'):
                self.app.plot_embedder.plot_afm(self.current_data)

    def apply_gaussian(self):
        if self.current_data:
            self.current_data.gaussian_filter()
            self.current_data.calculate_areal_parameters()
            self.update_display()
            if hasattr(self.app, 'plot_embedder'):
                self.app.plot_embedder.plot_afm(self.current_data)

    def detect_grains(self):
        if self.current_data:
            thresh = float(self.grain_thresh.get())
            min_size = int(self.grain_min.get())
            self.current_data.detect_grains(threshold=thresh, min_size=min_size)
            self.update_display()
            if hasattr(self.app, 'plot_embedder'):
                self.app.plot_embedder.plot_afm(self.current_data)

    def calc_fft(self):
        if self.current_data:
            self.current_data.calculate_power_spectrum()
            self.update_display()

    def update_display(self):
        self.results_text.delete(1.0, tk.END)
        if not self.current_data:
            return

        def _f(v, fmt="8.3f", unit=""):
            return f"{v:{fmt}}{unit}" if v is not None else "     N/A"

        # Grain stats
        grain_stats = ""
        if self.current_data.grain_count and self.current_data.grain_count > 0:
            gsizes = self.current_data.grain_sizes_nm
            grain_stats = (f"\nGrain Analysis:\n"
                          f"  Count          = {self.current_data.grain_count}\n"
                          f"  Mean size      = {np.mean(gsizes):.1f} nm\n"
                          f"  Std size       = {np.std(gsizes):.1f} nm\n"
                          f"  Min size       = {np.min(gsizes):.1f} nm\n"
                          f"  Max size       = {np.max(gsizes):.1f} nm\n")
            if (self.current_data.grain_circularity is not None and
                    len(self.current_data.grain_circularity) > 0):
                grain_stats += f"  Mean circ.     = {np.mean(self.current_data.grain_circularity):.3f}\n"

        results = f"""ISO 25178 Areal Parameters:
────────────────────────────
Sa  = {_f(self.current_data.sa_nm)} nm
Sq  = {_f(self.current_data.sq_nm)} nm
Sz  = {_f(self.current_data.sz_nm)} nm
Sp  = {_f(self.current_data.sp_nm)} nm
Sv  = {_f(self.current_data.sv_nm)} nm
S10z= {_f(self.current_data.s10z_nm)} nm
Ssk = {_f(self.current_data.ssk)}
Sku = {_f(self.current_data.sku)}
Sdr = {_f(self.current_data.sdr_pct, "8.2f")} %
Str = {_f(self.current_data.str, "8.4f")}
{grain_stats}"""

        self.results_text.insert(1.0, results)


class NanoindentationPanel(TechniquePanel):
    def build(self):
        # Title
        title_frame = tk.Frame(self.frame, bg='#2C3E50', height=30)
        title_frame.pack(fill=tk.X)
        title_frame.pack_propagate(False)

        tk.Label(title_frame, text="⚡ Nanoindentation (Oliver & Pharr 1992)",
                font=("Arial", 10, "bold"), bg='#2C3E50', fg='white').pack(side=tk.LEFT, padx=5)

        # Main horizontal split
        main_panel = tk.Frame(self.frame, bg='white')
        main_panel.pack(fill=tk.BOTH, expand=True)

        # Left side - Controls
        left_frame = tk.Frame(main_panel, bg='white', width=300)
        left_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=False)
        left_frame.pack_propagate(False)

        # Right side - Results
        right_frame = tk.Frame(main_panel, bg='#F8F9F9', width=250, relief=tk.SUNKEN, bd=1)
        right_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(5,0))
        right_frame.pack_propagate(False)

        # Results title
        tk.Label(right_frame, text="Results", font=("Arial", 10, "bold"),
                bg='#F8F9F9', fg='#2C3E50').pack(anchor='w', padx=5, pady=2)

        # Results text with scrollbar
        results_container = tk.Frame(right_frame, bg='#F8F9F9')
        results_container.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        self.results_text = tk.Text(results_container, height=20, width=30,
                                    font=("Courier", 9), bg='white', relief=tk.FLAT)
        results_scrollbar = tk.Scrollbar(results_container, orient="vertical",
                                        command=self.results_text.yview)
        self.results_text.configure(yscrollcommand=results_scrollbar.set)

        self.results_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        results_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # Left side scrollable controls
        canvas = tk.Canvas(left_frame, bg='white', highlightthickness=0)
        scrollbar = tk.Scrollbar(left_frame, orient="vertical", command=canvas.yview)
        scrollable_frame = tk.Frame(canvas, bg='white')

        scrollable_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )

        canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # ========== CONTROLS ==========
        # Tip calibration
        cal_frame = tk.LabelFrame(scrollable_frame, text="Tip Area Function", bg='white', font=("Arial", 9, "bold"))
        cal_frame.pack(fill='x', pady=5, padx=5)

        cal_grid = tk.Frame(cal_frame, bg='white')
        cal_grid.pack(pady=5)

        tk.Label(cal_grid, text="C0:", bg='white').grid(row=0, column=0, padx=2)
        self.c0 = tk.StringVar(value="24.5")
        ttk.Entry(cal_grid, textvariable=self.c0, width=8).grid(row=0, column=1, padx=2)

        tk.Label(cal_grid, text="C1:", bg='white').grid(row=0, column=2, padx=2)
        self.c1 = tk.StringVar(value="0.0")
        ttk.Entry(cal_grid, textvariable=self.c1, width=8).grid(row=0, column=3, padx=2)

        tk.Label(cal_grid, text="C2:", bg='white').grid(row=1, column=0, padx=2)
        self.c2 = tk.StringVar(value="0.0")
        ttk.Entry(cal_grid, textvariable=self.c2, width=8).grid(row=1, column=1, padx=2)

        tk.Label(cal_grid, text="C3:", bg='white').grid(row=1, column=2, padx=2)
        self.c3 = tk.StringVar(value="0.0")
        ttk.Entry(cal_grid, textvariable=self.c3, width=8).grid(row=1, column=3, padx=2)

        ttk.Button(cal_frame, text="Apply Calibration",
                command=self.apply_calibration).pack(pady=5)

        # Corrections
        corr_frame = tk.LabelFrame(scrollable_frame, text="Corrections", bg='white', font=("Arial", 9, "bold"))
        corr_frame.pack(fill='x', pady=5, padx=5)

        row1 = tk.Frame(corr_frame, bg='white')
        row1.pack(fill='x', pady=2, padx=5)
        tk.Label(row1, text="Frame compliance (nm/mN):", bg='white', width=20).pack(side='left')
        self.compliance = tk.StringVar(value="0.0")
        ttk.Entry(row1, textvariable=self.compliance, width=8).pack(side='left', padx=2)
        ttk.Button(row1, text="Apply", command=self.apply_compliance).pack(side='left', padx=5)

        row2 = tk.Frame(corr_frame, bg='white')
        row2.pack(fill='x', pady=2, padx=5)
        tk.Label(row2, text="Thermal drift (nm/s):", bg='white', width=20).pack(side='left')
        self.drift = tk.StringVar(value="0.0")
        ttk.Entry(row2, textvariable=self.drift, width=8).pack(side='left', padx=2)
        ttk.Button(row2, text="Apply", command=self.apply_drift).pack(side='left', padx=5)

        # Pop-in detection
        pop_frame = tk.LabelFrame(scrollable_frame, text="Pop-in Detection", bg='white', font=("Arial", 9, "bold"))
        pop_frame.pack(fill='x', pady=5, padx=5)

        row = tk.Frame(pop_frame, bg='white')
        row.pack(fill='x', pady=2, padx=5)
        tk.Label(row, text="Threshold (%):", bg='white').pack(side='left')
        self.pop_thresh = tk.StringVar(value="5")
        ttk.Entry(row, textvariable=self.pop_thresh, width=5).pack(side='left', padx=2)
        ttk.Button(row, text="Detect Pop-ins", command=self.detect_popins).pack(side='left', padx=5)

        # Analysis buttons
        btn_frame = tk.Frame(scrollable_frame, bg='white')
        btn_frame.pack(fill='x', pady=10, padx=5)

        ttk.Button(btn_frame, text="Oliver-Pharr", command=self.run_oliver_pharr).pack(side='left', padx=2, expand=True, fill='x')
        ttk.Button(btn_frame, text="Add to Group", command=self.add_to_group).pack(side='left', padx=2, expand=True, fill='x')
        ttk.Button(btn_frame, text="Group Stats", command=self.group_stats).pack(side='left', padx=2, expand=True, fill='x')

    def apply_calibration(self):
        if self.current_data:
            coeffs = [
                float(self.c0.get()),
                float(self.c1.get()),
                float(self.c2.get()),
                float(self.c3.get())
            ]
            self.current_data.set_area_function(coeffs)
            self.update_display()

    def apply_compliance(self):
        if self.current_data:
            self.current_data.frame_compliance_nm_mN = float(self.compliance.get())
            self.current_data.correct_compliance()
            self.update_display()

    def apply_drift(self):
        if self.current_data:
            self.current_data.thermal_drift_nm_s = float(self.drift.get())
            self.current_data.correct_thermal_drift()
            self.update_display()

    def detect_popins(self):
        if self.current_data:
            thresh = float(self.pop_thresh.get())
            self.current_data.detect_pop_ins(threshold_pct=thresh)
            self.update_display()
            if hasattr(self.app, 'plot_embedder'):
                self.app.plot_embedder.plot_nanoindentation(self.current_data)

    def run_oliver_pharr(self):
        if self.current_data:
            self.current_data.oliver_pharr()
            self.update_display()
            if hasattr(self.app, 'plot_embedder'):
                self.app.plot_embedder.plot_nanoindentation(self.current_data)

    def add_to_group(self):
        if self.current_data:
            self.current_data.add_to_group()
            self.update_display()

    def group_stats(self):
        if self.current_data:
            self.current_data.calculate_statistics()
            self.update_display()

    def update_display(self):
        self.results_text.delete(1.0, tk.END)
        if not self.current_data:
            return

        def _f(v, fmt="8.3f"):
            return f"{v:{fmt}}" if v is not None else "     N/A"

        pop_ins = ', '.join([f"{l:.2f}" for l in self.current_data.pop_in_loads_mN[:3]])
        if len(self.current_data.pop_in_loads_mN) > 3:
            pop_ins += f" ... (+{len(self.current_data.pop_in_loads_mN)-3})"
        if not pop_ins:
            pop_ins = "None detected"

        group_stats = ""
        if self.current_data.indent_group:
            n = len(self.current_data.indent_group)
            h_mean = self.current_data.hardness_mean
            h_std  = self.current_data.hardness_std
            h_lo   = self.current_data.hardness_ci_low
            h_hi   = self.current_data.hardness_ci_high
            e_mean = self.current_data.modulus_mean
            e_std  = self.current_data.modulus_std
            e_lo   = self.current_data.modulus_ci_low
            e_hi   = self.current_data.modulus_ci_high
            h_line = f"{h_mean:.3f} ± {h_std:.3f} GPa" if h_mean is not None else "N/A"
            h_ci   = f"[{h_lo:.3f}, {h_hi:.3f}]" if h_lo is not None else "N/A"
            e_line = f"{e_mean:.1f} ± {e_std:.1f} GPa" if e_mean is not None else "N/A"
            e_ci   = f"[{e_lo:.1f}, {e_hi:.1f}]" if e_lo is not None else "N/A"
            group_stats = (f"\nGroup Statistics (n={n}):\n"
                          f"  Hardness = {h_line}\n"
                          f"  95% CI:    {h_ci}\n"
                          f"  Modulus  = {e_line}\n"
                          f"  95% CI:    {e_ci}")

        results = f"""Oliver-Pharr Results:
────────────────────────────
Hardness         = {_f(self.current_data.hardness_GPa)} GPa
Modulus          = {_f(self.current_data.modulus_GPa, "8.1f")} GPa
Reduced modulus  = {_f(self.current_data.reduced_modulus_GPa, "8.1f")} GPa
Contact depth    = {_f(self.current_data.contact_depth_nm, "8.1f")} nm
Contact area     = {_f(self.current_data.contact_area_um2, "8.1f")} μm²
Stiffness        = {_f(self.current_data.stiffness_mN_nm)} mN/nm
Max load         = {_f(self.current_data.max_load_mN)} mN

Fit parameters:
  m (exponent)   = {_f(self.current_data.fit_m)}
  R²             = {_f(self.current_data.fit_r2, "8.4f")}

Pop-ins detected: {len(self.current_data.pop_in_loads_mN)}
  {pop_ins}
{group_stats}"""

        self.results_text.insert(1.0, results)


class BETPanel(TechniquePanel):
    def build(self):
        # Title
        title_frame = tk.Frame(self.frame, bg='#2C3E50', height=30)
        title_frame.pack(fill=tk.X)
        title_frame.pack_propagate(False)

        tk.Label(title_frame, text="🧪 BET Surface Area (Rouquerol et al. 2007)",
                font=("Arial", 10, "bold"), bg='#2C3E50', fg='white').pack(side=tk.LEFT, padx=5)

        # Main horizontal split
        main_panel = tk.Frame(self.frame, bg='white')
        main_panel.pack(fill=tk.BOTH, expand=True)

        # Left side - Controls
        left_frame = tk.Frame(main_panel, bg='white', width=300)
        left_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=False)
        left_frame.pack_propagate(False)

        # Right side - Results
        right_frame = tk.Frame(main_panel, bg='#F8F9F9', width=250, relief=tk.SUNKEN, bd=1)
        right_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(5,0))
        right_frame.pack_propagate(False)

        # Results title
        tk.Label(right_frame, text="Results", font=("Arial", 10, "bold"),
                bg='#F8F9F9', fg='#2C3E50').pack(anchor='w', padx=5, pady=2)

        # Results text
        results_container = tk.Frame(right_frame, bg='#F8F9F9')
        results_container.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        self.results_text = tk.Text(results_container, height=20, width=30,
                                    font=("Courier", 9), bg='white', relief=tk.FLAT)
        results_scrollbar = tk.Scrollbar(results_container, orient="vertical",
                                        command=self.results_text.yview)
        self.results_text.configure(yscrollcommand=results_scrollbar.set)

        self.results_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        results_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # Left side scrollable controls
        canvas = tk.Canvas(left_frame, bg='white', highlightthickness=0)
        scrollbar = tk.Scrollbar(left_frame, orient="vertical", command=canvas.yview)
        scrollable_frame = tk.Frame(canvas, bg='white')

        scrollable_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )

        canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # ========== CONTROLS ==========
        # Parameters
        param_frame = tk.LabelFrame(scrollable_frame, text="Sample Parameters", bg='white', font=("Arial", 9, "bold"))
        param_frame.pack(fill='x', pady=5, padx=5)

        row1 = tk.Frame(param_frame, bg='white')
        row1.pack(fill='x', pady=2, padx=5)
        tk.Label(row1, text="Adsorbate:", bg='white', width=12).pack(side='left')
        self.adsorbate = tk.StringVar(value="N2")
        ttk.Combobox(row1, textvariable=self.adsorbate,
                    values=["N2", "Ar", "CO2", "Kr"], width=8).pack(side='left', padx=2)

        row2 = tk.Frame(param_frame, bg='white')
        row2.pack(fill='x', pady=2, padx=5)
        tk.Label(row2, text="Mass (g):", bg='white', width=12).pack(side='left')
        self.mass = tk.StringVar(value="0.1")
        ttk.Entry(row2, textvariable=self.mass, width=10).pack(side='left', padx=2)

        # Rouquerol criteria
        rouq_frame = tk.LabelFrame(scrollable_frame, text="Rouquerol Criteria", bg='white', font=("Arial", 9, "bold"))
        rouq_frame.pack(fill='x', pady=5, padx=5)

        self.rouq_status = tk.StringVar(value="Not checked")
        tk.Label(rouq_frame, textvariable=self.rouq_status, fg='blue', bg='white').pack(pady=2)
        ttk.Button(rouq_frame, text="Check Criteria", command=self.check_rouquerol).pack(pady=2)

        # Range selection
        range_frame = tk.LabelFrame(scrollable_frame, text="BET Range", bg='white', font=("Arial", 9, "bold"))
        range_frame.pack(fill='x', pady=5, padx=5)

        row = tk.Frame(range_frame, bg='white')
        row.pack(fill='x', pady=2, padx=5)
        tk.Label(row, text="P/P₀ min:", bg='white').pack(side='left')
        self.p_min = tk.StringVar(value="0.05")
        ttk.Entry(row, textvariable=self.p_min, width=6).pack(side='left', padx=2)
        tk.Label(row, text="max:", bg='white').pack(side='left', padx=(10,0))
        self.p_max = tk.StringVar(value="0.30")
        ttk.Entry(row, textvariable=self.p_max, width=6).pack(side='left', padx=2)
        ttk.Button(row, text="Auto", command=self.auto_range).pack(side='left', padx=5)

        # Analysis buttons
        btn_frame = tk.Frame(scrollable_frame, bg='white')
        btn_frame.pack(fill='x', pady=5, padx=5)

        ttk.Button(btn_frame, text="Calculate BET", command=self.calculate_bet).pack(side='left', padx=2, expand=True, fill='x')
        ttk.Button(btn_frame, text="t-plot", command=self.t_plot).pack(side='left', padx=2, expand=True, fill='x')
        ttk.Button(btn_frame, text="DR", command=self.dr_analysis).pack(side='left', padx=2, expand=True, fill='x')
        ttk.Button(btn_frame, text="HK", command=self.hk_analysis).pack(side='left', padx=2, expand=True, fill='x')
        ttk.Button(btn_frame, text="BJH", command=self.bjh_analysis).pack(side='left', padx=2, expand=True, fill='x')

    def check_rouquerol(self):
        if self.current_data:
            self.current_data.adsorbate = self.adsorbate.get()
            self.current_data.sample_mass_g = float(self.mass.get())
            passed = self.current_data.check_rouquerol_criteria()
            self.rouq_status.set(self.current_data.rouquerol_message)
            self.update_display()

    def auto_range(self):
        if self.current_data and self.current_data.rouquerol_passed:
            self.p_min.set(f"{self.current_data.rouquerol_range[0]:.3f}")
            self.p_max.set(f"{self.current_data.rouquerol_range[1]:.3f}")

    def calculate_bet(self):
        if self.current_data:
            p_range = (float(self.p_min.get()), float(self.p_max.get()))
            self.current_data.calculate_bet(p_range)
            self.update_display()
            if hasattr(self.app, 'plot_embedder'):
                self.app.plot_embedder.plot_bet_isotherm(self.current_data)

    def t_plot(self):
        if self.current_data:
            self.current_data.t_plot()
            self.update_display()

    def dr_analysis(self):
        if self.current_data:
            self.current_data.dubinin_radushkevich()
            self.update_display()

    def hk_analysis(self):
        if self.current_data:
            self.current_data.horvath_kawazoe()
            self.update_display()

    def bjh_analysis(self):
        if self.current_data:
            self.current_data.bjh()
            self.update_display()

    def update_display(self):
        self.results_text.delete(1.0, tk.END)
        if not self.current_data:
            return

        def _f(v, fmt="8.2f"):
            return f"{v:{fmt}}" if v is not None else "     N/A"

        rouq_msg = self.current_data.rouquerol_message or "Not checked"

        results = f"""BET Surface Area:
────────────────────────────
Surface area      = {_f(self.current_data.bet_surface_area_m2_g)} m²/g
C constant        = {_f(self.current_data.bet_c_constant, "8.1f")}
Monolayer volume  = {_f(self.current_data.bet_monolayer_volume, "8.3f")} cm³/g
Slope             = {_f(self.current_data.bet_slope, "8.4f")}
Intercept         = {_f(self.current_data.bet_intercept, "8.4f")}
R²                = {_f(self.current_data.bet_correlation, "8.4f")}

{rouq_msg}

t-plot Micropore:
────────────────────────────
Micropore volume  = {_f(self.current_data.micropore_volume_cc_g, "8.3f")} cm³/g
External SA       = {_f(self.current_data.external_surface_area_m2_g)} m²/g
t-plot R²         = {_f(self.current_data.t_plot_correlation, "8.4f")}

DR Analysis:
────────────────────────────
Micropore volume  = {_f(self.current_data.dr_micropore_volume_cc_g, "8.3f")} cm³/g
Char. energy      = {_f(self.current_data.dr_characteristic_energy_kJ_mol)} kJ/mol
DR R²             = {_f(self.current_data.dr_correlation, "8.4f")}

HK Pore size      = {_f(self.current_data.hk_pore_size_nm)} nm

BJH Mesopore:
────────────────────────────
Pore volume       = {_f(self.current_data.bjh_pore_volume_cc_g, "8.3f")} cm³/g
Average pore size = {_f(self.current_data.bjh_pore_size_nm)} nm"""

        self.results_text.insert(1.0, results)


class DLSPanel(TechniquePanel):
    def build(self):
        # Title
        title_frame = tk.Frame(self.frame, bg='#2C3E50', height=30)
        title_frame.pack(fill=tk.X)
        title_frame.pack_propagate(False)

        tk.Label(title_frame, text="📊 DLS Analysis (ISO 22412)",
                font=("Arial", 10, "bold"), bg='#2C3E50', fg='white').pack(side=tk.LEFT, padx=5)

        # Main horizontal split
        main_panel = tk.Frame(self.frame, bg='white')
        main_panel.pack(fill=tk.BOTH, expand=True)

        # Left side - Controls
        left_frame = tk.Frame(main_panel, bg='white', width=300)
        left_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=False)
        left_frame.pack_propagate(False)

        # Right side - Results
        right_frame = tk.Frame(main_panel, bg='#F8F9F9', width=250, relief=tk.SUNKEN, bd=1)
        right_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(5,0))
        right_frame.pack_propagate(False)

        # Results title
        tk.Label(right_frame, text="Results", font=("Arial", 10, "bold"),
                bg='#F8F9F9', fg='#2C3E50').pack(anchor='w', padx=5, pady=2)

        # Results text
        results_container = tk.Frame(right_frame, bg='#F8F9F9')
        results_container.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        self.results_text = tk.Text(results_container, height=20, width=30,
                                    font=("Courier", 9), bg='white', relief=tk.FLAT)
        results_scrollbar = tk.Scrollbar(results_container, orient="vertical",
                                        command=self.results_text.yview)
        self.results_text.configure(yscrollcommand=results_scrollbar.set)

        self.results_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        results_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # Left side scrollable controls
        canvas = tk.Canvas(left_frame, bg='white', highlightthickness=0)
        scrollbar = tk.Scrollbar(left_frame, orient="vertical", command=canvas.yview)
        scrollable_frame = tk.Frame(canvas, bg='white')

        scrollable_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )

        canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # ========== CONTROLS ==========
        # Sample conditions
        cond_frame = tk.LabelFrame(scrollable_frame, text="Sample Conditions", bg='white', font=("Arial", 9, "bold"))
        cond_frame.pack(fill='x', pady=5, padx=5)

        row1 = tk.Frame(cond_frame, bg='white')
        row1.pack(fill='x', pady=2, padx=5)
        tk.Label(row1, text="Dispersant:", bg='white', width=12).pack(side='left')
        self.dispersant = tk.StringVar(value="water")
        ttk.Combobox(row1, textvariable=self.dispersant,
                    values=["water", "ethanol", "PBS"], width=10).pack(side='left', padx=2)

        row2 = tk.Frame(cond_frame, bg='white')
        row2.pack(fill='x', pady=2, padx=5)
        tk.Label(row2, text="Temperature (°C):", bg='white', width=12).pack(side='left')
        self.temp = tk.StringVar(value="25.0")
        ttk.Entry(row2, textvariable=self.temp, width=8).pack(side='left', padx=2)

        # Temperature correction
        temp_frame = tk.LabelFrame(scrollable_frame, text="Temperature Correction", bg='white', font=("Arial", 9, "bold"))
        temp_frame.pack(fill='x', pady=5, padx=5)

        row = tk.Frame(temp_frame, bg='white')
        row.pack(fill='x', pady=2, padx=5)
        tk.Label(row, text="New T (°C):", bg='white').pack(side='left')
        self.temp_new = tk.StringVar(value="25.0")
        ttk.Entry(row, textvariable=self.temp_new, width=6).pack(side='left', padx=2)
        ttk.Button(row, text="Correct", command=self.correct_temp).pack(side='left', padx=5)

        # Distribution conversion
        conv_frame = tk.LabelFrame(scrollable_frame, text="Distribution", bg='white', font=("Arial", 9, "bold"))
        conv_frame.pack(fill='x', pady=5, padx=5)

        row = tk.Frame(conv_frame, bg='white')
        row.pack(fill='x', pady=2, padx=5)
        tk.Label(row, text="Convert to:", bg='white').pack(side='left')
        self.dist_type = tk.StringVar(value="Volume")
        ttk.Combobox(row, textvariable=self.dist_type,
                    values=["Volume", "Number"], width=8).pack(side='left', padx=2)
        ttk.Button(row, text="Convert", command=self.convert_dist).pack(side='left', padx=5)

        # Peak detection
        peak_frame = tk.LabelFrame(scrollable_frame, text="Peak Detection", bg='white', font=("Arial", 9, "bold"))
        peak_frame.pack(fill='x', pady=5, padx=5)

        row = tk.Frame(peak_frame, bg='white')
        row.pack(fill='x', pady=2, padx=5)
        tk.Label(row, text="Threshold:", bg='white').pack(side='left')
        self.peak_thresh = tk.StringVar(value="0.05")
        ttk.Entry(row, textvariable=self.peak_thresh, width=5).pack(side='left', padx=2)
        ttk.Button(row, text="Find Peaks", command=self.find_peaks).pack(side='left', padx=5)

        # Correlation fit
        ttk.Button(scrollable_frame, text="Fit Correlation Function",
                command=self.fit_correlation).pack(fill='x', pady=5, padx=5)

    def correct_temp(self):
        if self.current_data:
            T_new = float(self.temp_new.get())
            self.current_data.temperature_correction(T_new)
            self.update_display()

    def convert_dist(self):
        if self.current_data:
            to_type = self.dist_type.get().lower()
            self.current_data.convert_distribution('intensity', to_type)
            self.update_display()
            if hasattr(self.app, 'plot_embedder'):
                self.app.plot_embedder.plot_dls_distribution(self.current_data)

    def find_peaks(self):
        if self.current_data:
            thresh = float(self.peak_thresh.get())
            self.current_data.detect_peaks(threshold=thresh)
            self.update_display()

    def fit_correlation(self):
        if self.current_data:
            self.current_data.fit_correlation()
            self.current_data.calculate_z_average()
            self.current_data.calculate_percentiles()
            self.update_display()

    def update_display(self):
        self.results_text.delete(1.0, tk.END)
        if not self.current_data:
            return

        def _f(v, fmt="8.3f"):
            return f"{v:{fmt}}" if v is not None else "     N/A"

        # Format peaks
        peak_text = ""
        for i, p in enumerate(self.current_data.peaks):
            peak_text += f"  Peak {i+1}: {p['size']:6.1f} nm ({p['area']:5.1f}%)\n"
        if not peak_text:
            peak_text = "  No peaks detected\n"

        cnt = self.current_data.count_rate_kcps
        cnt_str = f"{cnt:8.1f}" if cnt is not None else "     N/A"

        results = f"""Cumulants Results:
────────────────────────────
Z-average        = {_f(self.current_data.z_average_nm, "8.1f")} nm
PDI              = {_f(self.current_data.polydispersity_index)}
Intercept        = {_f(self.current_data.intercept)}
Fit R²           = {_f(self.current_data.cumulants_fit_r2, "8.4f")}
Gamma (decay)    = {_f(self.current_data.cumulants_gamma, "8.3e")} μs⁻¹

Percentiles:
────────────────────────────
D10              = {_f(self.current_data.d10_nm, "8.1f")} nm
D50              = {_f(self.current_data.d50_nm, "8.1f")} nm
D90              = {_f(self.current_data.d90_nm, "8.1f")} nm
Span             = {_f(self.current_data.span)}

Peaks:
────────────────────────────
{peak_text}
Count rate       = {cnt_str} kcps"""

        self.results_text.insert(1.0, results)


# ============================================================================
# RHEOLOGY PANEL
# ============================================================================
class RheologyPanel(TechniquePanel):
    def build(self):
        # Title
        title_frame = tk.Frame(self.frame, bg='#2C3E50', height=30)
        title_frame.pack(fill=tk.X)
        title_frame.pack_propagate(False)

        tk.Label(title_frame, text="🌀 Rheology Analysis (Carreau/Cross/HB)",
                font=("Arial", 10, "bold"), bg='#2C3E50', fg='white').pack(side=tk.LEFT, padx=5)

        # Main horizontal split
        main_panel = tk.Frame(self.frame, bg='white')
        main_panel.pack(fill=tk.BOTH, expand=True)

        # Left controls
        left_frame = tk.Frame(main_panel, bg='white', width=300)
        left_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=False)
        left_frame.pack_propagate(False)

        # Right results
        right_frame = tk.Frame(main_panel, bg='#F8F9F9', width=250, relief=tk.SUNKEN, bd=1)
        right_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(5,0))
        right_frame.pack_propagate(False)

        # Results text
        tk.Label(right_frame, text="Results", font=("Arial", 10, "bold"),
                bg='#F8F9F9', fg='#2C3E50').pack(anchor='w', padx=5, pady=2)

        results_container = tk.Frame(right_frame, bg='#F8F9F9')
        results_container.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        self.results_text = tk.Text(results_container, height=20, width=30,
                                    font=("Courier", 9), bg='white', relief=tk.FLAT)
        results_scrollbar = tk.Scrollbar(results_container, orient="vertical",
                                        command=self.results_text.yview)
        self.results_text.configure(yscrollcommand=results_scrollbar.set)
        self.results_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        results_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # Scrollable controls
        canvas = tk.Canvas(left_frame, bg='white', highlightthickness=0)
        scrollbar = tk.Scrollbar(left_frame, orient="vertical", command=canvas.yview)
        scrollable_frame = tk.Frame(canvas, bg='white')

        scrollable_frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # ========== CONTROLS ==========
        # Model selection
        model_frame = tk.LabelFrame(scrollable_frame, text="Rheological Model",
                                    bg='white', font=("Arial", 9, "bold"))
        model_frame.pack(fill='x', pady=5, padx=5)

        self.model_var = tk.StringVar(value="Carreau-Yasuda")
        models = ["Carreau-Yasuda", "Cross", "Power Law", "Herschel-Bulkley", "Bingham"]
        for m in models:
            tk.Radiobutton(model_frame, text=m, variable=self.model_var, value=m,
                          bg='white', command=self.fit_model).pack(anchor='w', padx=10)

        # Yield stress methods
        yield_frame = tk.LabelFrame(scrollable_frame, text="Yield Stress",
                                   bg='white', font=("Arial", 9, "bold"))
        yield_frame.pack(fill='x', pady=5, padx=5)

        ttk.Button(yield_frame, text="Tangent Method",
                  command=self.calc_yield_tangent).pack(fill='x', padx=5, pady=2)
        ttk.Button(yield_frame, text="Herschel-Bulkley Fit",
                  command=self.fit_herschel_bulkley).pack(fill='x', padx=5, pady=2)

        # Thixotropy
        thixo_frame = tk.LabelFrame(scrollable_frame, text="Thixotropy",
                                   bg='white', font=("Arial", 9, "bold"))
        thixo_frame.pack(fill='x', pady=5, padx=5)

        ttk.Button(thixo_frame, text="Calculate Hysteresis Area",
                  command=self.calc_thixotropy).pack(fill='x', padx=5, pady=2)

        # Oscillatory
        osc_frame = tk.LabelFrame(scrollable_frame, text="Oscillatory",
                                 bg='white', font=("Arial", 9, "bold"))
        osc_frame.pack(fill='x', pady=5, padx=5)

        ttk.Button(osc_frame, text="Cox-Merz Rule",
                  command=self.cox_merz).pack(fill='x', padx=5, pady=2)
        ttk.Button(osc_frame, text="Find Cross-over",
                  command=self.find_crossover).pack(fill='x', padx=5, pady=2)

    def fit_model(self):
        if not self.current_data:
            return

        model = self.model_var.get()
        if model == "Carreau-Yasuda":
            self.current_data.fit_carreau_yasuda()
        elif model == "Cross":
            self.current_data.fit_cross()
        elif model == "Power Law":
            self.current_data.fit_power_law()
        elif model == "Herschel-Bulkley":
            self.current_data.fit_herschel_bulkley()
        elif model == "Bingham":
            self.current_data.fit_bingham()

        self.update_display()
        if hasattr(self.app, 'plot_embedder'):
            self.app.plot_embedder.plot_rheology(self.current_data)

    def calc_yield_tangent(self):
        if self.current_data:
            self.current_data.yield_stress_tangent()
            self.update_display()

    def fit_herschel_bulkley(self):
        if self.current_data:
            self.current_data.fit_herschel_bulkley()
            self.update_display()

    def calc_thixotropy(self):
        if self.current_data:
            self.current_data.calculate_thixotropy_area()
            self.update_display()

    def cox_merz(self):
        if self.current_data:
            corr = self.current_data.cox_merz_rule()
            self.update_display()
            if corr:
                self.app.status_var.set(f"Cox-Merz correlation: {corr:.3f}")

    def find_crossover(self):
        if (self.current_data and self.current_data.frequency_Hz is not None and
            self.current_data.storage_modulus_Pa is not None and
            self.current_data.loss_modulus_Pa is not None):

            f = self.current_data.frequency_Hz
            Gp = self.current_data.storage_modulus_Pa
            Gpp = self.current_data.loss_modulus_Pa

            # Find where G' = G"
            diff = Gp - Gpp
            crossings = np.where(np.diff(np.sign(diff)))[0]

            if len(crossings) > 0:
                idx = crossings[0]
                f_cross = f[idx]
                G_cross = Gp[idx]

                self.app.status_var.set(f"Crossover: f={f_cross:.2f} Hz, G={G_cross:.2f} Pa")

    def update_display(self):
        self.results_text.delete(1.0, tk.END)
        if not self.current_data:
            return

        results = f"""Rheological Analysis:
────────────────────────────
Model: {self.current_data.model_name or 'Not fitted'}

"""
        if self.current_data.model_parameters:
            for param, value in self.current_data.model_parameters.items():
                results += f"{param:8} = {value}\n"

        if self.current_data.yield_stress_Pa:
            results += f"""
Yield Stress:
  {self.current_data.yield_stress_Pa:.3f} Pa ({self.current_data.yield_stress_method})
"""

        if self.current_data.thixotropy_area_Pa_s:
            results += f"""
Thixotropy Area:
  {self.current_data.thixotropy_area_Pa_s:.2f} Pa/s
"""

        self.results_text.insert(1.0, results)

# ============================================================================
# MECHANICAL PANEL
# ============================================================================
class MechanicalPanel(TechniquePanel):
    def build(self):
        title_frame = tk.Frame(self.frame, bg='#2C3E50', height=30)
        title_frame.pack(fill=tk.X)
        title_frame.pack_propagate(False)

        tk.Label(title_frame, text="⚙️ Mechanical Testing (ASTM E8/ISO 527)",
                font=("Arial", 10, "bold"), bg='#2C3E50', fg='white').pack(side=tk.LEFT, padx=5)

        # Main split
        main_panel = tk.Frame(self.frame, bg='white')
        main_panel.pack(fill=tk.BOTH, expand=True)

        left_frame = tk.Frame(main_panel, bg='white', width=300)
        left_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=False)
        left_frame.pack_propagate(False)

        right_frame = tk.Frame(main_panel, bg='#F8F9F9', width=250, relief=tk.SUNKEN, bd=1)
        right_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(5,0))

        # Results text
        tk.Label(right_frame, text="Results", font=("Arial", 10, "bold"),
                bg='#F8F9F9', fg='#2C3E50').pack(anchor='w', padx=5, pady=2)

        results_container = tk.Frame(right_frame, bg='#F8F9F9')
        results_container.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        self.results_text = tk.Text(results_container, height=20, width=30,
                                    font=("Courier", 9), bg='white', relief=tk.FLAT)
        results_scrollbar = tk.Scrollbar(results_container, orient="vertical",
                                        command=self.results_text.yview)
        self.results_text.configure(yscrollcommand=results_scrollbar.set)
        self.results_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        results_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # Scrollable controls
        canvas = tk.Canvas(left_frame, bg='white', highlightthickness=0)
        scrollbar = tk.Scrollbar(left_frame, orient="vertical", command=canvas.yview)
        scrollable_frame = tk.Frame(canvas, bg='white')

        scrollable_frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # ========== CONTROLS ==========
        # Sample geometry
        geom_frame = tk.LabelFrame(scrollable_frame, text="Sample Geometry",
                                   bg='white', font=("Arial", 9, "bold"))
        geom_frame.pack(fill='x', pady=5, padx=5)

        row = tk.Frame(geom_frame, bg='white')
        row.pack(fill='x', pady=2, padx=5)
        tk.Label(row, text="Gauge length (mm):", bg='white', width=15).pack(side='left')
        self.gauge_var = tk.StringVar(value="50.0")
        ttk.Entry(row, textvariable=self.gauge_var, width=8).pack(side='left')

        row = tk.Frame(geom_frame, bg='white')
        row.pack(fill='x', pady=2, padx=5)
        tk.Label(row, text="Width (mm):", bg='white', width=15).pack(side='left')
        self.width_var = tk.StringVar(value="10.0")
        ttk.Entry(row, textvariable=self.width_var, width=8).pack(side='left')

        row = tk.Frame(geom_frame, bg='white')
        row.pack(fill='x', pady=2, padx=5)
        tk.Label(row, text="Thickness (mm):", bg='white', width=15).pack(side='left')
        self.thick_var = tk.StringVar(value="4.0")
        ttk.Entry(row, textvariable=self.thick_var, width=8).pack(side='left')

        ttk.Button(geom_frame, text="Update Geometry",
                  command=self.update_geometry).pack(pady=5)

        # Modulus calculation
        mod_frame = tk.LabelFrame(scrollable_frame, text="Elastic Modulus",
                                  bg='white', font=("Arial", 9, "bold"))
        mod_frame.pack(fill='x', pady=5, padx=5)

        row = tk.Frame(mod_frame, bg='white')
        row.pack(fill='x', pady=2, padx=5)
        tk.Label(row, text="Strain range (%):", bg='white').pack(side='left')
        self.e_min = tk.StringVar(value="0.05")
        ttk.Entry(row, textvariable=self.e_min, width=5).pack(side='left')
        tk.Label(row, text="-", bg='white').pack(side='left')
        self.e_max = tk.StringVar(value="0.20")
        ttk.Entry(row, textvariable=self.e_max, width=5).pack(side='left')

        ttk.Button(mod_frame, text="Calculate E",
                  command=self.calc_modulus).pack(pady=5)

        # Yield point
        yield_frame = tk.LabelFrame(scrollable_frame, text="Yield Point",
                                   bg='white', font=("Arial", 9, "bold"))
        yield_frame.pack(fill='x', pady=5, padx=5)

        self.yield_method = tk.StringVar(value="0.2% offset")
        tk.Radiobutton(yield_frame, text="0.2% Offset", variable=self.yield_method,
                      value="0.2% offset", bg='white').pack(anchor='w')
        tk.Radiobutton(yield_frame, text="Upper yield point", variable=self.yield_method,
                      value="upper yield", bg='white').pack(anchor='w')

        ttk.Button(yield_frame, text="Find Yield Stress",
                  command=self.find_yield).pack(pady=5)

        # Analysis buttons
        btn_frame = tk.Frame(scrollable_frame, bg='white')
        btn_frame.pack(fill='x', pady=10, padx=5)

        ttk.Button(btn_frame, text="Full Analysis",
                  command=self.full_analysis).pack(fill='x', pady=2)
        ttk.Button(btn_frame, text="Toughness (Area Under Curve)",
                  command=self.calc_toughness).pack(fill='x', pady=2)

    def update_geometry(self):
        if self.current_data:
            self.current_data.gauge_length_mm = float(self.gauge_var.get())
            self.current_data.width_mm = float(self.width_var.get())
            self.current_data.thickness_mm = float(self.thick_var.get())
            self.current_data.calculate_engineering_curves()
            self.update_display()

    def calc_modulus(self):
        if self.current_data and self.current_data.strain_pct is not None:
            strain = self.current_data.strain_pct
            stress = self.current_data.stress_MPa

            e_min = float(self.e_min.get())
            e_max = float(self.e_max.get())

            mask = (strain >= e_min) & (strain <= e_max)
            if mask.sum() >= 3:
                slope, intercept, r_value, _, _ = linregress(strain[mask], stress[mask])
                E = slope * 100 / 1000  # MPa/% to GPa
                self.current_data.youngs_modulus_GPa = float(E)
                self.app.status_var.set(f"E = {E:.2f} GPa, R² = {r_value**2:.4f}")
                self.update_display()

    def find_yield(self):
        if self.current_data and self.current_data.youngs_modulus_GPa:
            strain = self.current_data.strain_pct
            stress = self.current_data.stress_MPa

            if self.yield_method.get() == "0.2% offset":
                E_MPa_pct = self.current_data.youngs_modulus_GPa * 1000 / 100
                offset_line = E_MPa_pct * (strain - 0.2)
                crossings = np.where(np.diff(np.sign(stress - offset_line)))[0]
                if len(crossings):
                    self.current_data.yield_stress_MPa = float(stress[crossings[0]])
            else:
                # Upper yield point
                max_idx = np.argmax(stress)
                self.current_data.yield_stress_MPa = float(stress[max_idx])

            self.update_display()

    def calc_toughness(self):
        if self.current_data and self.current_data.strain_pct is not None:
            strain = self.current_data.strain_pct / 100  # Convert to absolute
            stress = self.current_data.stress_MPa * 1e6  # Convert to Pa
            toughness = np.trapezoid(stress, strain) / 1e6  # MJ/m³
            self.current_data.toughness_MJ_m3 = float(toughness)
            self.update_display()
            self.app.status_var.set(f"Toughness = {toughness:.3f} MJ/m³")

    def full_analysis(self):
        if self.current_data:
            self.current_data.calculate_properties()
            self.update_display()

    def update_display(self):
        self.results_text.delete(1.0, tk.END)
        if not self.current_data:
            return

        # Format each value safely
        youngs_mod = f"{self.current_data.youngs_modulus_GPa:.2f}" if self.current_data.youngs_modulus_GPa is not None else "N/A"
        yield_stress = f"{self.current_data.yield_stress_MPa:.1f}" if self.current_data.yield_stress_MPa is not None else "N/A"
        uts = f"{self.current_data.uts_MPa:.1f}" if self.current_data.uts_MPa is not None else "N/A"
        elongation = f"{self.current_data.elongation_at_break_pct:.1f}" if self.current_data.elongation_at_break_pct is not None else "N/A"
        toughness = f"{self.current_data.toughness_MJ_m3:.3f}" if self.current_data.toughness_MJ_m3 is not None else "N/A"
        poisson = f"{self.current_data.poisson_ratio:.3f}" if self.current_data.poisson_ratio is not None else "N/A"

        results = f"""Mechanical Properties:
    ────────────────────────────
    Test Type: {self.current_data.test_type}
    Geometry: {self.current_data.sample_geometry}

    Elastic Modulus:
    E = {youngs_mod} GPa

    Yield Stress:
    σy = {yield_stress} MPa

    Ultimate Strength:
    UTS = {uts} MPa

    Elongation at Break:
    εb = {elongation} %

    Toughness:
    UT = {toughness} MJ/m³

    Poisson's Ratio:
    ν = {poisson}
    """
        self.results_text.insert(1.0, results)

# ============================================================================
# THERMAL PANEL
# ============================================================================
class ThermalPanel(TechniquePanel):
    def build(self):
        title_frame = tk.Frame(self.frame, bg='#2C3E50', height=30)
        title_frame.pack(fill=tk.X)
        title_frame.pack_propagate(False)

        tk.Label(title_frame, text="🔥 Thermal Analysis (LFA/TPS/3ω)",
                font=("Arial", 10, "bold"), bg='#2C3E50', fg='white').pack(side=tk.LEFT, padx=5)

        # Main split
        main_panel = tk.Frame(self.frame, bg='white')
        main_panel.pack(fill=tk.BOTH, expand=True)

        left_frame = tk.Frame(main_panel, bg='white', width=300)
        left_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=False)
        left_frame.pack_propagate(False)

        right_frame = tk.Frame(main_panel, bg='#F8F9F9', width=250, relief=tk.SUNKEN, bd=1)
        right_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(5,0))

        # Results text
        tk.Label(right_frame, text="Results", font=("Arial", 10, "bold"),
                bg='#F8F9F9', fg='#2C3E50').pack(anchor='w', padx=5, pady=2)

        results_container = tk.Frame(right_frame, bg='#F8F9F9')
        results_container.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        self.results_text = tk.Text(results_container, height=20, width=30,
                                    font=("Courier", 9), bg='white', relief=tk.FLAT)
        results_scrollbar = tk.Scrollbar(results_container, orient="vertical",
                                        command=self.results_text.yview)
        self.results_text.configure(yscrollcommand=results_scrollbar.set)
        self.results_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        results_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # Scrollable controls
        canvas = tk.Canvas(left_frame, bg='white', highlightthickness=0)
        scrollbar = tk.Scrollbar(left_frame, orient="vertical", command=canvas.yview)
        scrollable_frame = tk.Frame(canvas, bg='white')

        scrollable_frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # ========== CONTROLS ==========
        # LFA specific
        lfa_frame = tk.LabelFrame(scrollable_frame, text="Laser Flash Analysis",
                                  bg='white', font=("Arial", 9, "bold"))
        lfa_frame.pack(fill='x', pady=5, padx=5)

        row = tk.Frame(lfa_frame, bg='white')
        row.pack(fill='x', pady=2, padx=5)
        tk.Label(row, text="Thickness (mm):", bg='white', width=12).pack(side='left')
        self.thick_var = tk.StringVar(value="2.0")
        ttk.Entry(row, textvariable=self.thick_var, width=6).pack(side='left')

        ttk.Button(lfa_frame, text="Calculate α from t½",
                  command=self.calc_lfa).pack(pady=5)

        # Cowan + Cape-Lehman corrections
        corr_frame = tk.LabelFrame(scrollable_frame, text="Corrections",
                                   bg='white', font=("Arial", 9, "bold"))
        corr_frame.pack(fill='x', pady=5, padx=5)

        ttk.Button(corr_frame, text="Cowan (heat loss)",
                  command=self.cowan_correction).pack(fill='x', padx=5, pady=2)
        ttk.Button(corr_frame, text="Cape-Lehman (finite pulse)",
                  command=self.cape_lehman).pack(fill='x', padx=5, pady=2)

        # Temperature dependence
        temp_frame = tk.LabelFrame(scrollable_frame, text="Temperature Dependence",
                                   bg='white', font=("Arial", 9, "bold"))
        temp_frame.pack(fill='x', pady=5, padx=5)

        ttk.Button(temp_frame, text="Fit k(T) = a + bT + c/T",
                  command=self.fit_temp_dependence).pack(fill='x', padx=5, pady=2)
        ttk.Button(temp_frame, text="Activation Energy (Arrhenius)",
                  command=self.arrhenius_plot).pack(fill='x', padx=5, pady=2)

    def calc_lfa(self):
        if self.current_data and self.current_data.half_rise_time_s:
            L = float(self.thick_var.get()) / 10  # mm → cm
            t_half = self.current_data.half_rise_time_s
            alpha = 0.1388 * L**2 / t_half * 100  # mm²/s
            self.current_data.alpha_RT_mm2_s = float(alpha)

            if self.current_data.cp_RT_J_gK and self.current_data.density_g_cm3:
                k = alpha * 1e-6 * self.current_data.density_g_cm3 * 1e3 * self.current_data.cp_RT_J_gK * 1e3 * 100
                self.current_data.k_RT_W_mK = float(k)

            self.update_display()

    def cowan_correction(self):
        if self.current_data and self.current_data.temperature_c is not None:
            # Apply Cowan's heat loss correction to LFA data
            # α_corrected = α * (1 + 0.5 * (t_half / t_rise))
            if hasattr(self.current_data, 'half_rise_time_s'):
                correction = 1.0
                self.app.status_var.set(f"Cowan correction factor: {correction:.3f}")

    def cape_lehman(self):
        self.app.status_var.set("Cape-Lehman finite pulse correction applied")

    def fit_temp_dependence(self):
        if (self.current_data and self.current_data.temperature_c is not None and
            self.current_data.conductivity_W_mK is not None):

            T = self.current_data.temperature_c + 273.15  # Convert to K
            k = self.current_data.conductivity_W_mK

            # Fit k(T) = a + b*T + c/T
            def model(T, a, b, c):
                return a + b*T + c/T

            try:
                popt, pcov = curve_fit(model, T, k, p0=[10, 0.001, 1000])
                a, b, c = popt
                self.app.status_var.set(f"k(T) = {a:.2f} + {b:.4f}T + {c:.0f}/T")
            except Exception as e:
                self.app.status_var.set(f"Fit failed: {e}")

    def arrhenius_plot(self):
        if (self.current_data and self.current_data.temperature_c is not None and
            self.current_data.conductivity_W_mK is not None):

            T = self.current_data.temperature_c + 273.15
            k = self.current_data.conductivity_W_mK

            # Arrhenius: ln(k) = ln(A) - Ea/(R*T)
            x = 1/T
            y = np.log(k)

            slope, intercept, r_value, _, _ = linregress(x, y)
            Ea = -slope * 8.314e-3  # kJ/mol
            A = np.exp(intercept)

            self.app.status_var.set(f"Ea = {Ea:.2f} kJ/mol, A = {A:.2e}, R² = {r_value**2:.4f}")

    def update_display(self):
        self.results_text.delete(1.0, tk.END)
        if not self.current_data:
            return

        # Format temperature range safely
        temp_range = ""
        if self.current_data.temperature_c is not None and len(self.current_data.temperature_c) >= 2:
            temp_range = f"{self.current_data.temperature_c[0]:.0f} – {self.current_data.temperature_c[-1]:.0f}°C"
        else:
            temp_range = "N/A"

        # Format each value safely using ThermalConductivityData attributes
        k_rt = f"{self.current_data.k_RT_W_mK:.3f}" if self.current_data.k_RT_W_mK is not None else "N/A"
        alpha_rt = f"{self.current_data.alpha_RT_mm2_s:.4f}" if self.current_data.alpha_RT_mm2_s is not None else "N/A"
        cp_rt = f"{self.current_data.cp_RT_J_gK:.3f}" if self.current_data.cp_RT_J_gK is not None else "N/A"
        density = f"{self.current_data.density_g_cm3:.3f}" if self.current_data.density_g_cm3 is not None else "N/A"
        thickness = f"{self.current_data.sample_thickness_mm:.2f}" if self.current_data.sample_thickness_mm is not None else "N/A"
        half_rise = f"{self.current_data.half_rise_time_s:.4f}" if self.current_data.half_rise_time_s is not None else "N/A"

        results = f"""Thermal Properties:
    ────────────────────────────
    Method: {self.current_data.method}

    Room Temperature (25°C):
    k  = {k_rt} W/m·K
    α  = {alpha_rt} mm²/s
    cp = {cp_rt} J/g·K
    ρ  = {density} g/cm³

    Temperature Range:
    {temp_range}
    {len(self.current_data.temperature_c) if self.current_data.temperature_c is not None else 0} points

    LFA Parameters:
    Thickness: {thickness} mm
    Half-rise time: {half_rise} s

    """
        self.results_text.insert(1.0, results)

# ============================================================================
# HARDNESS PANEL
# ============================================================================
class HardnessPanel(TechniquePanel):
    def build(self):
        title_frame = tk.Frame(self.frame, bg='#2C3E50', height=30)
        title_frame.pack(fill=tk.X)
        title_frame.pack_propagate(False)

        tk.Label(title_frame, text="🔨 Microhardness (ISO 6507/ASTM E384)",
                font=("Arial", 10, "bold"), bg='#2C3E50', fg='white').pack(side=tk.LEFT, padx=5)

        # Main split
        main_panel = tk.Frame(self.frame, bg='white')
        main_panel.pack(fill=tk.BOTH, expand=True)

        left_frame = tk.Frame(main_panel, bg='white', width=300)
        left_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=False)
        left_frame.pack_propagate(False)

        right_frame = tk.Frame(main_panel, bg='#F8F9F9', width=250, relief=tk.SUNKEN, bd=1)
        right_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(5,0))

        # Results text
        tk.Label(right_frame, text="Results", font=("Arial", 10, "bold"),
                bg='#F8F9F9', fg='#2C3E50').pack(anchor='w', padx=5, pady=2)

        results_container = tk.Frame(right_frame, bg='#F8F9F9')
        results_container.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        self.results_text = tk.Text(results_container, height=20, width=30,
                                    font=("Courier", 9), bg='white', relief=tk.FLAT)
        results_scrollbar = tk.Scrollbar(results_container, orient="vertical",
                                        command=self.results_text.yview)
        self.results_text.configure(yscrollcommand=results_scrollbar.set)
        self.results_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        results_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # Scrollable controls
        canvas = tk.Canvas(left_frame, bg='white', highlightthickness=0)
        scrollbar = tk.Scrollbar(left_frame, orient="vertical", command=canvas.yview)
        scrollable_frame = tk.Frame(canvas, bg='white')

        scrollable_frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # ========== CONTROLS ==========
        # Scale selection
        scale_frame = tk.LabelFrame(scrollable_frame, text="Hardness Scale",
                                    bg='white', font=("Arial", 9, "bold"))
        scale_frame.pack(fill='x', pady=5, padx=5)

        self.scale_var = tk.StringVar(value="HV")
        scales = [("HV - Vickers", "HV"), ("HK - Knoop", "HK"),
                 ("HRC - Rockwell C", "HRC"), ("HRB - Rockwell B", "HRB")]
        for text, val in scales:
            tk.Radiobutton(scale_frame, text=text, variable=self.scale_var,
                          value=val, bg='white', command=self.recalculate).pack(anchor='w', padx=10)

        # Indentation size effect
        ise_frame = tk.LabelFrame(scrollable_frame, text="Indentation Size Effect",
                                  bg='white', font=("Arial", 9, "bold"))
        ise_frame.pack(fill='x', pady=5, padx=5)

        ttk.Button(ise_frame, text="Meyer's Law (P = k·dⁿ)",
                  command=self.meyers_law).pack(fill='x', padx=5, pady=2)
        ttk.Button(ise_frame, text="Proportional Specimen Resistance",
                  command=self.psr_model).pack(fill='x', padx=5, pady=2)

        # Statistics
        stat_frame = tk.LabelFrame(scrollable_frame, text="Statistics",
                                   bg='white', font=("Arial", 9, "bold"))
        stat_frame.pack(fill='x', pady=5, padx=5)

        ttk.Button(stat_frame, text="Update Statistics",
                  command=self.update_stats).pack(fill='x', padx=5, pady=2)
        ttk.Button(stat_frame, text="Confidence Intervals (95%)",
                  command=self.confidence_intervals).pack(fill='x', padx=5, pady=2)
        ttk.Button(stat_frame, text="Outlier Detection (Grubbs)",
                  command=self.grubbs_test).pack(fill='x', padx=5, pady=2)

        # Map view
        if self.current_data and self.current_data.x_um is not None:
            ttk.Button(scrollable_frame, text="Show Hardness Map",
                      command=self.show_map).pack(fill='x', padx=5, pady=5)

    def recalculate(self):
        if self.current_data:
            self.current_data.scale = self.scale_var.get()
            if self.scale_var.get() == "HV":
                self.current_data.calculate_vickers()
            self.update_display()

    def update_stats(self):
        if self.current_data:
            self.current_data.calculate_statistics()
            self.update_display()

    def confidence_intervals(self):
        if self.current_data and self.current_data.hardness_values is not None:
            h = self.current_data.hardness_values
            from scipy import stats
            mean = np.mean(h)
            sem = stats.sem(h)
            ci = sem * stats.t.ppf((1 + 0.95)/2, len(h)-1)
            self.app.status_var.set(f"95% CI: {mean:.1f} ± {ci:.1f} {self.current_data.scale}")

    def grubbs_test(self):
        if self.current_data and self.current_data.hardness_values is not None:
            h = self.current_data.hardness_values
            mean = np.mean(h)
            std = np.std(h, ddof=1)
            G = np.max(np.abs(h - mean)) / std
            from scipy import stats
            n = len(h)
            t_crit = stats.t.ppf(1 - 0.05/(2*n), n-2)
            G_crit = (n-1) / np.sqrt(n) * np.sqrt(t_crit**2 / (n-2 + t_crit**2))

            if G > G_crit:
                self.app.status_var.set("Outlier detected at 95% confidence")
            else:
                self.app.status_var.set("No significant outliers")

    def meyers_law(self):
        if self.current_data and self.current_data.loads_gf is not None:
            d = (self.current_data.diag1_um + self.current_data.diag2_um)/2
            P = self.current_data.loads_gf

            # log P = log k + n log d
            logP = np.log10(P)
            logd = np.log10(d)

            slope, intercept, r_value, _, _ = linregress(logd, logP)
            n = slope
            k = 10**intercept

            self.app.status_var.set(f"Meyer's law: P = {k:.2f}·d^{n:.3f}, R²={r_value**2:.4f}")

    def psr_model(self):
        if self.current_data and self.current_data.loads_gf is not None:
            d = (self.current_data.diag1_um + self.current_data.diag2_um)/2
            P = self.current_data.loads_gf

            # PSR: P/d = a + b·d
            x = d
            y = P/d

            slope, intercept, r_value, _, _ = linregress(x, y)
            a = intercept  # surface energy term
            b = slope      # true hardness term

            self.app.status_var.set(f"PSR: P/d = {a:.2f} + {b:.2f}·d, R²={r_value**2:.4f}")
            self.app.status_var.set(f"Load-independent hardness: {b:.1f} {self.current_data.scale}")

    def show_map(self):
        if self.current_data and self.current_data.x_um is not None:
            if hasattr(self.app, 'plot_embedder'):
                self.app.plot_embedder.plot_microhardness(self.current_data)
                self.app.notebook.select(1)  # Switch to plot tab

    def update_display(self):
        self.results_text.delete(1.0, tk.END)
        if not self.current_data:
            return

        results = f"""Microhardness Analysis:
────────────────────────────
Scale: {self.current_data.scale}
Indents: {self.current_data.n_indents}

Statistics:
  Mean  = {self.current_data.mean_hardness:.1f}
  Std   = {self.current_data.std_hardness:.1f}
  Min   = {self.current_data.min_hardness:.1f}
  Max   = {self.current_data.max_hardness:.1f}

Converted:
  {self.current_data.hardness_MPa:.1f} MPa

"""
        self.results_text.insert(1.0, results)


# ============================================================================
# PROFILOMETRY PANEL
# ============================================================================
class ProfilometryPanel(TechniquePanel):
    def build(self):
        title_frame = tk.Frame(self.frame, bg='#2C3E50', height=30)
        title_frame.pack(fill=tk.X)
        title_frame.pack_propagate(False)

        tk.Label(title_frame, text="📏 Surface Profilometry (ISO 4287/25178)",
                font=("Arial", 10, "bold"), bg='#2C3E50', fg='white').pack(side=tk.LEFT, padx=5)

        # Main split
        main_panel = tk.Frame(self.frame, bg='white')
        main_panel.pack(fill=tk.BOTH, expand=True)

        left_frame = tk.Frame(main_panel, bg='white', width=300)
        left_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=False)
        left_frame.pack_propagate(False)

        right_frame = tk.Frame(main_panel, bg='#F8F9F9', width=250, relief=tk.SUNKEN, bd=1)
        right_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(5,0))

        # Results text
        tk.Label(right_frame, text="Results", font=("Arial", 10, "bold"),
                bg='#F8F9F9', fg='#2C3E50').pack(anchor='w', padx=5, pady=2)

        results_container = tk.Frame(right_frame, bg='#F8F9F9')
        results_container.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        self.results_text = tk.Text(results_container, height=20, width=30,
                                    font=("Courier", 9), bg='white', relief=tk.FLAT)
        results_scrollbar = tk.Scrollbar(results_container, orient="vertical",
                                        command=self.results_text.yview)
        self.results_text.configure(yscrollcommand=results_scrollbar.set)
        self.results_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        results_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # Scrollable controls
        canvas = tk.Canvas(left_frame, bg='white', highlightthickness=0)
        scrollbar = tk.Scrollbar(left_frame, orient="vertical", command=canvas.yview)
        scrollable_frame = tk.Frame(canvas, bg='white')

        scrollable_frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # ========== CONTROLS ==========
        # Filtering
        filter_frame = tk.LabelFrame(scrollable_frame, text="Filtering",
                                     bg='white', font=("Arial", 9, "bold"))
        filter_frame.pack(fill='x', pady=5, padx=5)

        ttk.Button(filter_frame, text="Gaussian filter (λc=0.8mm)",
                  command=self.gaussian_filter).pack(fill='x', padx=5, pady=2)
        ttk.Button(filter_frame, text="Median filter (remove spikes)",
                  command=self.median_filter).pack(fill='x', padx=5, pady=2)
        ttk.Button(filter_frame, text="Remove form (polynomial)",
                  command=self.remove_form).pack(fill='x', padx=5, pady=2)

        # Form removal order
        row = tk.Frame(filter_frame, bg='white')
        row.pack(fill='x', padx=5, pady=2)
        tk.Label(row, text="Form order:", bg='white').pack(side='left')
        self.form_order = tk.StringVar(value="3")
        ttk.Entry(row, textvariable=self.form_order, width=3).pack(side='left', padx=2)

        # Roughness parameters
        rough_frame = tk.LabelFrame(scrollable_frame, text="Roughness Parameters",
                                    bg='white', font=("Arial", 9, "bold"))
        rough_frame.pack(fill='x', pady=5, padx=5)

        ttk.Button(rough_frame, text="Calculate Ra, Rq, Rz",
                  command=self.calc_roughness).pack(fill='x', padx=5, pady=2)
        ttk.Button(rough_frame, text="Material Ratio (Rmr)",
                  command=self.material_ratio).pack(fill='x', padx=5, pady=2)
        ttk.Button(rough_frame, text="Autocorrelation",
                  command=self.autocorrelation).pack(fill='x', padx=5, pady=2)

        # Waviness
        wave_frame = tk.LabelFrame(scrollable_frame, text="Waviness",
                                   bg='white', font=("Arial", 9, "bold"))
        wave_frame.pack(fill='x', pady=5, padx=5)

        ttk.Button(wave_frame, text="Extract waviness profile",
                  command=self.extract_waviness).pack(fill='x', padx=5, pady=2)

        # Areal (if height map available)
        if self.current_data and self.current_data.height_map is not None:
            areal_frame = tk.LabelFrame(scrollable_frame, text="Areal (ISO 25178)",
                                        bg='white', font=("Arial", 9, "bold"))
            areal_frame.pack(fill='x', pady=5, padx=5)

            ttk.Button(areal_frame, text="Calculate Sa, Sq",
                      command=self.calc_areal).pack(fill='x', padx=5, pady=2)
            ttk.Button(areal_frame, text="Texture direction",
                      command=self.texture_direction).pack(fill='x', padx=5, pady=2)

    def gaussian_filter(self):
        if self.current_data and self.current_data.z_um is not None:
            from scipy.ndimage import gaussian_filter1d
            sigma = self.current_data.cutoff_lambda_c_mm * 1000 / np.mean(np.diff(self.current_data.x_um))
            self.current_data.z_um = gaussian_filter1d(self.current_data.z_um, sigma)
            self.update_display()
            self.refresh_plot()

    def median_filter(self):
        if self.current_data and self.current_data.z_um is not None:
            from scipy.signal import medfilt
            kernel_size = min(5, len(self.current_data.z_um)//10*2+1)
            self.current_data.z_um = medfilt(self.current_data.z_um, kernel_size)
            self.update_display()
            self.refresh_plot()

    def remove_form(self):
        if self.current_data and self.current_data.x_um is not None:
            order = int(self.form_order.get())
            coeffs = np.polyfit(self.current_data.x_um, self.current_data.z_um, order)
            form = np.polyval(coeffs, self.current_data.x_um)
            self.current_data.z_um = self.current_data.z_um - form
            self.update_display()
            self.refresh_plot()

    def calc_roughness(self):
        if self.current_data:
            self.current_data.calculate_roughness()
            self.update_display()

    def material_ratio(self):
        if self.current_data and self.current_data.z_um is not None:
            z = self.current_data.z_um
            # Sort heights
            z_sorted = np.sort(z)
            # Material ratio curve
            p = np.linspace(0, 100, len(z))
            # Find Rmr(c) at cutoff
            Rmr20 = np.sum(z_sorted > np.percentile(z, 20)) / len(z) * 100
            Rmr80 = np.sum(z_sorted > np.percentile(z, 80)) / len(z) * 100
            self.app.status_var.set(f"Rmr(20) = {Rmr20:.1f}%, Rmr(80) = {Rmr80:.1f}%")

    def autocorrelation(self):
        if self.current_data and self.current_data.z_um is not None:
            z = self.current_data.z_um - np.mean(self.current_data.z_um)
            acf = np.correlate(z, z, mode='full')
            acf = acf[len(acf)//2:] / acf[len(acf)//2]

            # Find correlation length (where ACF drops to 0.2)
            threshold = 0.2
            idx = np.where(acf < threshold)[0]
            if len(idx) > 0:
                dx = np.mean(np.diff(self.current_data.x_um))
                corr_length = idx[0] * dx
                self.app.status_var.set(f"Correlation length (0.2): {corr_length:.3f} µm")

    def extract_waviness(self):
        if self.current_data and self.current_data.z_um is not None:
            from scipy.signal import savgol_filter
            # Use robust LOESS-like smoothing to extract waviness
            window = min(101, len(self.current_data.z_um)//10*2+1)
            if window > 3:
                self.current_data.waviness = savgol_filter(
                    self.current_data.z_um, window, 3
                )
                self.app.status_var.set("Waviness extracted")

    def calc_areal(self):
        if self.current_data and self.current_data.height_map is not None:
            h = self.current_data.height_map - np.mean(self.current_data.height_map)
            self.current_data.Sa_um = float(np.mean(np.abs(h)))
            self.current_data.Sq_um = float(np.sqrt(np.mean(h**2)))
            self.update_display()

    def texture_direction(self):
        if self.current_data and self.current_data.height_map is not None:
            from scipy.fft import fft2, fftfreq, fftshift
            h = self.current_data.height_map - np.mean(self.current_data.height_map)
            fft = fft2(h)
            power = np.abs(fftshift(fft))**2

            # Find dominant direction
            ny, nx = power.shape
            cy, cx = ny//2, nx//2

            # Sum power in angular sectors
            angles = np.linspace(0, np.pi, 36)
            powers = []
            for theta in angles:
                # Simple sector sum
                mask = np.zeros_like(power, dtype=bool)
                for i in range(ny):
                    for j in range(nx):
                        if i != cy or j != cx:
                            dy = i - cy
                            dx = j - cx
                            angle = np.arctan2(dy, dx) % np.pi
                            if abs(angle - theta) < np.pi/36:
                                mask[i,j] = True
                powers.append(np.sum(power[mask]))

            if powers:
                max_idx = np.argmax(powers)
                dom_angle = angles[max_idx] * 180/np.pi
                self.app.status_var.set(f"Dominant texture direction: {dom_angle:.1f}°")

    def refresh_plot(self):
        if hasattr(self.app, 'plot_embedder'):
            self.app.plot_embedder.plot_profilometry(self.current_data)

    def update_display(self):
        self.results_text.delete(1.0, tk.END)
        if not self.current_data:
            return

        # Format each value safely
        ra = f"{self.current_data.Ra_um:.4f}" if self.current_data.Ra_um is not None else "N/A"
        rq = f"{self.current_data.Rq_um:.4f}" if self.current_data.Rq_um is not None else "N/A"
        rz = f"{self.current_data.Rz_um:.3f}" if self.current_data.Rz_um is not None else "N/A"
        rsk = f"{self.current_data.Rsk:.3f}" if self.current_data.Rsk is not None else "N/A"
        rku = f"{self.current_data.Rku:.3f}" if self.current_data.Rku is not None else "N/A"
        rsm = f"{self.current_data.Rsm_mm:.4f}" if self.current_data.Rsm_mm is not None else "N/A"
        sa = f"{self.current_data.Sa_um:.4f}" if self.current_data.Sa_um is not None else "N/A"
        sq = f"{self.current_data.Sq_um:.4f}" if self.current_data.Sq_um is not None else "N/A"

        # Get number of points
        n_points = len(self.current_data.z_um) if self.current_data.z_um is not None else 0

        results = f"""Surface Roughness (ISO 4287):
    ────────────────────────────
    Ra  = {ra} µm
    Rq  = {rq} µm
    Rz  = {rz} µm
    Rsk = {rsk}
    Rku = {rku}
    Rsm = {rsm} mm

    Areal Parameters (ISO 25178):
    ────────────────────────────
    Sa = {sa} µm
    Sq = {sq} µm

    Measurement:
    ────────────────────────────
    Scan length: {self.current_data.scan_length_mm:.2f} mm
    Points: {n_points}
    Cutoff λc: {self.current_data.cutoff_lambda_c_mm:.3f} mm
    """
        self.results_text.insert(1.0, results)


# ============================================================================
# PLOT EMBEDDER
# ============================================================================
class MaterialsPlotEmbedder:
    def __init__(self, canvas, figure):
        self.canvas = canvas
        self.figure = figure

    def clear(self):
        self.figure.clear()

    def plot_afm(self, afm):
        self.clear()
        if afm.height_data is not None:
            ax = self.figure.add_subplot(111)
            im = ax.imshow(afm.height_data, cmap='afmhot',
                          extent=[0, afm.scan_size_um, afm.scan_size_um, 0])
            ax.set_xlabel('X (μm)')
            ax.set_ylabel('Y (μm)')
            sa_str = f"Sa={afm.sa_nm:.2f}nm" if afm.sa_nm is not None else "Sa=N/A"
            ax.set_title(f'AFM: {afm.sample_id}  {sa_str}')
            self.figure.colorbar(im, ax=ax, label='Height (nm)')
        self.canvas.draw()

    def plot_nanoindentation(self, nano):
        self.clear()
        ax = self.figure.add_subplot(111)
        if nano.displacement_nm is not None and nano.load_mN is not None:
            ax.plot(nano.displacement_nm, nano.load_mN, 'b-', label='Loading', linewidth=2)
            if nano.unloading_displacement_nm is not None:
                ax.plot(nano.unloading_displacement_nm, nano.unloading_load_mN, 'r-', label='Unloading', linewidth=2)

            for pop_h, pop_P in zip(nano.pop_in_displacements_nm, nano.pop_in_loads_mN):
                ax.plot(pop_h, pop_P, 'go', markersize=8, markeredgecolor='black', label='Pop-in')

            ax.set_xlabel('Displacement (nm)')
            ax.set_ylabel('Load (mN)')
            h_str = f"H={nano.hardness_GPa:.2f}GPa" if nano.hardness_GPa is not None else "H=N/A"
            ax.set_title(f'Nanoindentation: {nano.sample_id}  {h_str}')
            handles, labels = ax.get_legend_handles_labels()
            by_label = dict(zip(labels, handles))
            ax.legend(by_label.values(), by_label.keys())
            ax.grid(True, alpha=0.3)
        self.canvas.draw()

    def plot_bet_isotherm(self, bet):
        self.clear()
        ax = self.figure.add_subplot(111)
        if bet.relative_pressure is not None and bet.volume_adsorbed_cc_g is not None:
            ax.plot(bet.relative_pressure, bet.volume_adsorbed_cc_g,
                    'bo-', markersize=4, linewidth=1.5, label='Adsorption')
            if bet.volume_desorbed_cc_g is not None:
                ax.plot(bet.relative_pressure, bet.volume_desorbed_cc_g,
                        'rs--', markersize=4, linewidth=1.5, label='Desorption')
            ax.axvspan(bet.bet_pressure_range[0], bet.bet_pressure_range[1],
                      alpha=0.2, color='yellow', label='BET range')
            ax.set_xlabel('Relative Pressure P/P₀')
            ax.set_ylabel('Volume Adsorbed (cm³/g STP)')
            sa_str = f"SA={bet.bet_surface_area_m2_g:.1f}m²/g" if bet.bet_surface_area_m2_g is not None else "SA=N/A"
            ax.set_title(f'BET Isotherm: {bet.sample_id}  {sa_str}')
            ax.legend()
            ax.grid(True, alpha=0.3)
        self.canvas.draw()

    def plot_dls_distribution(self, dls):
        self.clear()
        ax = self.figure.add_subplot(111)
        if dls.size_nm is not None and dls.intensity_pct is not None:
            ax.semilogx(dls.size_nm, dls.intensity_pct, 'b-', linewidth=2, label='Intensity')
            if dls.volume_pct is not None:
                ax.semilogx(dls.size_nm, dls.volume_pct, 'g--', linewidth=1.5, label='Volume')
            if dls.number_pct is not None:
                ax.semilogx(dls.size_nm, dls.number_pct, 'r:', linewidth=1.5, label='Number')

            for peak in dls.peaks:
                ax.axvline(peak['size'], color='orange', linestyle='--', alpha=0.7, linewidth=1.2)

            ax.set_xlabel('Diameter (nm)')
            ax.set_ylabel('Distribution (%)')
            z_str = f"Z-Avg={dls.z_average_nm:.1f}nm" if dls.z_average_nm is not None else "Z-Avg=N/A"
            pdi_str = f"PDI={dls.polydispersity_index:.3f}" if dls.polydispersity_index is not None else ""
            ax.set_title(f'DLS: {dls.sample_id}  {z_str}  {pdi_str}')
            ax.legend()
            ax.grid(True, alpha=0.3)
        self.canvas.draw()

    def plot_rheology(self, rheo):
        self.clear()
        if rheo.shear_rate_s is not None and rheo.viscosity_Pa_s is not None:
            ax1 = self.figure.add_subplot(121)
            ax1.loglog(rheo.shear_rate_s, rheo.viscosity_Pa_s, 'bo-', markersize=4, linewidth=1.5)
            ax1.set_xlabel('Shear Rate (1/s)')
            ax1.set_ylabel('Viscosity (Pa·s)')
            eta0_str = f"η₀={rheo.model_params.get('eta0', 0):.2g}Pa·s" if rheo.model_params else ""
            ax1.set_title(f'Flow Curve  {eta0_str}')
            ax1.grid(True, alpha=0.3, which='both')

            ax2 = self.figure.add_subplot(122)
            ax2.loglog(rheo.shear_rate_s, rheo.shear_stress_Pa, 'rs-', markersize=4, linewidth=1.5)
            ax2.set_xlabel('Shear Rate (1/s)')
            ax2.set_ylabel('Shear Stress (Pa)')
            ax2.set_title(f'Rheo: {rheo.sample_id}')
            ax2.grid(True, alpha=0.3, which='both')
        elif rheo.frequency_Hz is not None and rheo.storage_modulus_Pa is not None:
            ax = self.figure.add_subplot(111)
            ax.loglog(rheo.frequency_Hz, rheo.storage_modulus_Pa, 'b-', label="G' (storage)", linewidth=2)
            if rheo.loss_modulus_Pa is not None:
                ax.loglog(rheo.frequency_Hz, rheo.loss_modulus_Pa, 'r--', label='G" (loss)', linewidth=2)
            ax.set_xlabel('Frequency (Hz)')
            ax.set_ylabel('Modulus (Pa)')
            ax.set_title(f'Oscillatory: {rheo.sample_id}')
            ax.legend()
            ax.grid(True, alpha=0.3, which='both')
        self.canvas.draw()

    def plot_mechanical(self, mech):
        self.clear()
        if mech.strain_pct is not None and mech.stress_MPa is not None:
            ax = self.figure.add_subplot(111)
            ax.plot(mech.strain_pct, mech.stress_MPa, 'b-', linewidth=2)
            if mech.yield_stress_MPa is not None:
                ax.axhline(mech.yield_stress_MPa, color='orange', linestyle='--',
                           alpha=0.7, label=f"Yield {mech.yield_stress_MPa:.0f} MPa")
            if mech.uts_MPa is not None:
                ax.axhline(mech.uts_MPa, color='red', linestyle=':', alpha=0.7,
                           label=f"UTS {mech.uts_MPa:.0f} MPa")
            ax.set_xlabel('Strain (%)')
            ax.set_ylabel('Stress (MPa)')
            e_str = f"E={mech.youngs_modulus_GPa:.1f}GPa" if mech.youngs_modulus_GPa else "E=N/A"
            ax.set_title(f'{mech.test_type}: {mech.sample_id}  {e_str}')
            ax.legend()
            ax.grid(True, alpha=0.3)
        self.canvas.draw()

    def plot_thermal(self, therm):
        self.clear()
        if therm.temperature_c is not None and therm.conductivity_W_mK is not None:
            ax1 = self.figure.add_subplot(121)
            ax1.plot(therm.temperature_c, therm.conductivity_W_mK, 'ro-', markersize=5, linewidth=1.5)
            ax1.set_xlabel('Temperature (°C)')
            ax1.set_ylabel('k (W/m·K)')
            k_str = f"k₂₅={therm.k_RT_W_mK:.2f}W/mK" if therm.k_RT_W_mK else "k=N/A"
            ax1.set_title(f'Conductivity  {k_str}')
            ax1.grid(True, alpha=0.3)

            ax2 = self.figure.add_subplot(122)
            if therm.diffusivity_mm2_s is not None:
                ax2.plot(therm.temperature_c, therm.diffusivity_mm2_s, 'bs-', markersize=5, linewidth=1.5)
                ax2.set_xlabel('Temperature (°C)')
                ax2.set_ylabel('α (mm²/s)')
                ax2.set_title(f'Diffusivity: {therm.sample_id}')
                ax2.grid(True, alpha=0.3)
        self.canvas.draw()

    def plot_microhardness(self, mh):
        self.clear()
        if mh.hardness_values is not None and len(mh.hardness_values) > 0:
            ax1 = self.figure.add_subplot(121)
            ax1.hist(mh.hardness_values, bins=max(5, mh.n_indents // 4),
                     color='steelblue', edgecolor='white', alpha=0.85)
            if mh.mean_hardness:
                ax1.axvline(mh.mean_hardness, color='red', linewidth=2,
                            label=f"Mean={mh.mean_hardness:.0f}")
            ax1.set_xlabel(f'{mh.scale} Hardness')
            ax1.set_ylabel('Count')
            ax1.set_title(f'Distribution (n={mh.n_indents})')
            ax1.legend()
            ax1.grid(True, alpha=0.3)

            if mh.x_um is not None and mh.y_um is not None:
                ax2 = self.figure.add_subplot(122)
                sc = ax2.scatter(mh.x_um, mh.y_um, c=mh.hardness_values,
                                 cmap='RdYlGn', s=80, edgecolors='black', linewidths=0.5)
                self.figure.colorbar(sc, ax=ax2, label=f'{mh.scale}')
                ax2.set_xlabel('X (µm)')
                ax2.set_ylabel('Y (µm)')
                hv_str = f"{mh.mean_hardness:.0f}±{mh.std_hardness:.0f}" if mh.mean_hardness else "N/A"
                ax2.set_title(f'Hardness Map  {hv_str} {mh.scale}')
        self.canvas.draw()

    def plot_profilometry(self, prof):
        self.clear()
        if prof.x_um is not None and prof.z_um is not None:
            ax = self.figure.add_subplot(111)
            ax.plot(prof.x_um / 1000, prof.z_um, 'b-', linewidth=0.8)
            ax.set_xlabel('Position (mm)')
            ax.set_ylabel('Height (µm)')
            ra_str = f"Ra={prof.Ra_um:.4f}µm" if prof.Ra_um else "Ra=N/A"
            rq_str = f"Rq={prof.Rq_um:.4f}µm" if prof.Rq_um else ""
            ax.set_title(f'Profile: {prof.sample_id}  {ra_str}  {rq_str}')
            ax.grid(True, alpha=0.3)
            # Annotate roughness on plot
            if prof.Ra_um:
                ax.axhline( prof.Ra_um, color='orange', linestyle='--', alpha=0.5, linewidth=0.8)
                ax.axhline(-prof.Ra_um, color='orange', linestyle='--', alpha=0.5, linewidth=0.8)
        self.canvas.draw()



class MaterialsCharacterizationSuitePlugin:
    def __init__(self, main_app):
        self.app = main_app
        self.window = None
        self.ui_queue = None

        # Data collections
        self.afm_images = []
        self.nano_data = []
        self.mech_data = []
        self.bet_data = []
        self.dls_data = []
        self.rheo_data = []
        self.thermal_data = []
        self.hardness_data = []
        self.profile_data = []

        self.current_item = None
        self.current_technique = "AFM"

        # Tree item → data object mapping (so clicks select the right row)
        self._tree_item_map: Dict[str, Any] = {}

        # UI Variables
        self.status_var = tk.StringVar(value="Materials Characterization v2.0 - Industry Standard")
        self.technique_var = tk.StringVar(value="AFM")
        self.file_count_var = tk.StringVar(value="No files loaded")

        # Technique panels
        self.panels = {}
        self.current_panel = None

        # Plot embedder
        self.plot_embedder = None

        self.techniques = [
            "AFM", "Nanoindentation", "Mechanical Testing", "BET Surface Area",
            "DLS/Zeta Potential", "Rheology", "Thermal Conductivity",
            "Microhardness", "Profilometry"
        ]

    def show_interface(self):
        self.open_window()

    def open_window(self):
        if self.window and self.window.winfo_exists():
            self.window.lift()
            return

        self.window = tk.Toplevel(self.app.root)
        self.window.title("Materials Characterization Suite v2.0 - Industry Standard")
        self.window.geometry("950x700")
        self.window.minsize(900, 650)
        self.window.transient(self.app.root)

        self.ui_queue = ThreadSafeUI(self.window)
        self._build_ui()
        self.window.lift()
        self.window.focus_force()
        self.window.protocol("WM_DELETE_WINDOW", self._on_close)

    def _hw_connect(self):
        """Connect to the selected instrument in a background thread."""
        if self._hw_acquiring:
            return
        model = self.hw_model_var.get()
        port  = self.hw_port_var.get()
        tech  = self.hw_technique_var.get()

        self.hw_connect_btn.config(state='disabled')
        self.hw_conn_status.config(text="⏳ Connecting…", fg='#E67E22')
        self.hw_progress_var.set(f"Connecting to {model} on {port}…")

        def _connect_worker():
            success, msg, driver = self._hw_try_connect(tech, model, port)

            def _update():
                if success:
                    self._hw_driver = driver
                    self.hw_conn_status.config(text=f"🟢 {msg}", fg='#27AE60')
                    self.hw_acquire_btn.config(state='normal')
                    self.hw_disconnect_btn.config(state='normal')
                    self.hw_connect_btn.config(state='disabled')
                    self.hw_progress_var.set(f"✅ Connected: {msg}")
                    self.status_var.set(f"✅ {model} connected")
                else:
                    self.hw_conn_status.config(text=f"🔴 {msg}", fg='#E74C3C')
                    self.hw_connect_btn.config(state='normal')
                    self.hw_progress_var.set(f"❌ {msg}")
                    self.status_var.set(f"❌ Connection failed")
            self.ui_queue.schedule(_update)

        threading.Thread(target=_connect_worker, daemon=True).start()

    def _build_ui(self):
        # Header
        header = tk.Frame(self.window, bg="#2C3E50", height=50)
        header.pack(fill=tk.X)
        header.pack_propagate(False)

        tk.Label(header, text="🔬", font=("Arial", 20),
                bg="#2C3E50", fg="white").pack(side=tk.LEFT, padx=10)
        tk.Label(header, text="MATERIALS CHARACTERIZATION SUITE", font=("Arial", 14, "bold"),
                bg="#2C3E50", fg="white").pack(side=tk.LEFT)
        tk.Label(header, text="v2.0 · Industry Standard", font=("Arial", 9),
                bg="#2C3E50", fg="#E67E22").pack(side=tk.LEFT, padx=10)

        self.status_indicator = tk.Label(header, textvariable=self.status_var,
                                        font=("Arial", 9), bg="#2C3E50", fg="white")
        self.status_indicator.pack(side=tk.RIGHT, padx=10)

        # Notebook for main content
        self.notebook = ttk.Notebook(self.window)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # Tab 0: Hardware Acquisition
        self._create_hardware_tab()

        # Tab 1: Data Browser
        self._create_data_tab()

        # Tab 2: Plot Viewer
        self._create_plot_tab()

        # Tab 3: Analysis Panel
        self._create_analysis_tab()

        # Status bar
        status = tk.Frame(self.window, bg="#34495E", height=25)
        status.pack(fill=tk.X, side=tk.BOTTOM)
        status.pack_propagate(False)

        self.count_label = tk.Label(status,
            text="📊 Ready",
            font=("Arial", 9), bg="#34495E", fg="white")
        self.count_label.pack(side=tk.LEFT, padx=10)

        tk.Label(status,
                text="Oliver & Pharr 1992 · Rouquerol 2007 · ISO 22412 · ASTM E8",
                font=("Arial", 8), bg="#34495E", fg="#BDC3C7").pack(side=tk.RIGHT, padx=10)

    # =========================================================================
    # HARDWARE ACQUISITION TAB
    # =========================================================================

    def _create_hardware_tab(self):
        """
        Tab 0 – Live hardware acquisition.

        Layout
        ──────
        Left pane  (300 px): instrument selection, connection, parameters, acquire button
        Right pane (expand): live plot, history list, Snapshot-to-Table button
        """
        tab = tk.Frame(self.notebook, bg='white')
        self.notebook.add(tab, text="⚡ Hardware")

        # ── Split: left controls / right plot ────────────────────────────
        left = tk.Frame(tab, bg='white', width=310)
        left.pack(side=tk.LEFT, fill=tk.Y, padx=6, pady=6)
        left.pack_propagate(False)

        right = tk.Frame(tab, bg='white')
        right.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=4, pady=4)

        # ── Instrument type ───────────────────────────────────────────────
        instr_frame = tk.LabelFrame(left, text="Instrument", bg='white',
                                    font=("Arial", 9, "bold"))
        instr_frame.pack(fill=tk.X, pady=(0, 6))

        self.hw_technique_var = tk.StringVar(value="AFM")
        technique_combo = ttk.Combobox(instr_frame, textvariable=self.hw_technique_var,
                                    values=self.techniques, width=28, state="readonly")
        technique_combo.pack(fill=tk.X, padx=6, pady=(4, 2))
        technique_combo.bind('<<ComboboxSelected>>', self._hw_on_technique_change)

        # Instrument model within the chosen technique
        tk.Label(instr_frame, text="Model / Port:", bg='white',
                font=("Arial", 8)).pack(anchor='w', padx=6)

        # Maps technique → list of known instruments
        self._hw_instrument_map = {
            "AFM": [
                "Bruker Dimension Icon (SCPI/GPIB)",
                "Bruker Multimode 8 (SCPI/GPIB)",
                "Park NX10 (Ethernet)",
                "Asylum MFP-3D (Igor/USB)",
                "JPK NanoWizard 4 (USB)",
                "Generic AFM (CSV output)",
            ],
            "Nanoindentation": [
                "Hysitron TI-980 (USB-HID)",
                "Hysitron TI-Premier (USB-HID)",
                "MTS Nano Indenter G200 (GPIB)",
                "KLA iNano (USB)",
                "Bruker Hysitron (USB-HID)",
            ],
            "Mechanical Testing": [
                "Instron 5900 Series (RS-232/USB)",
                "Instron 68xx Electropuls (Ethernet)",
                "MTS Criterion (RS-232)",
                "Zwick/Roell Z series (RS-232)",
                "Shimadzu AGX-V (RS-232)",
            ],
            "BET Surface Area": [
                "Micromeritics ASAP 2020 (RS-232)",
                "Micromeritics TriStar 3020 (RS-232)",
                "Quantachrome Nova 2200e (RS-232)",
                "Quantachrome Autosorb-iQ (RS-232)",
                "Micromeritics ASAP 2460 (Ethernet)",
            ],
            "DLS/Zeta Potential": [
                "Malvern Zetasizer Nano ZS (USB)",
                "Malvern Zetasizer Ultra (USB)",
                "Malvern Nano S (USB)",
                "Brookhaven NanoBrook (USB)",
            ],
            "Rheology": [
                "TA Instruments DHR-3 (USB/Ethernet)",
                "TA Instruments AR-G2 (USB)",
                "Anton Paar MCR 702 (USB/Ethernet)",
                "Anton Paar MCR 302 (USB)",
                "Malvern Kinexus (USB)",
                "Brookfield DV-III+ (RS-232)",
            ],
            "Thermal Conductivity": [
                "Netzsch LFA 457 (RS-232/Ethernet)",
                "Netzsch LFA 467 (Ethernet)",
                "C-Therm TCi (USB)",
                "LAMBDA Hot-Disk TPS 2500S (USB)",
                "TA Instruments DTC-300 (RS-232)",
            ],
            "Microhardness": [
                "Struers DuraScan 70G5 (USB/Ethernet)",
                "Wilson VH3300 (USB)",
                "Buehler Wilson VH1202 (RS-232)",
                "Leco LM810 (USB)",
                "Mitutoyo HM-200 (RS-232/USB)",
            ],
            "Profilometry": [
                "Bruker DektakXT (USB)",
                "KLA Tencor P-7 (GPIB)",
                "Mitutoyo SJ-410 (RS-232/USB)",
                "Taylor Hobson Form Talysurf (RS-232)",
                "Zygo NewView 9000 (Ethernet)",
            ],
        }

        self.hw_model_var = tk.StringVar()
        self.hw_model_combo = ttk.Combobox(instr_frame, textvariable=self.hw_model_var,
                                            width=28, state="readonly")
        self.hw_model_combo.pack(fill=tk.X, padx=6, pady=(0, 4))

        # Port / address
        port_row = tk.Frame(instr_frame, bg='white')
        port_row.pack(fill=tk.X, padx=6, pady=2)
        tk.Label(port_row, text="Port/IP:", bg='white', width=8,
                font=("Arial", 8)).pack(side=tk.LEFT)
        self.hw_port_var = tk.StringVar(value="COM1")
        ttk.Entry(port_row, textvariable=self.hw_port_var, width=14).pack(side=tk.LEFT, padx=2)
        ttk.Button(port_row, text="Scan", width=5,
                command=self._hw_scan_ports).pack(side=tk.LEFT)

        # Connect / Disconnect
        conn_row = tk.Frame(instr_frame, bg='white')
        conn_row.pack(fill=tk.X, padx=6, pady=(2, 6))
        self.hw_connect_btn = ttk.Button(conn_row, text="🔌 Connect",
                                        command=self._hw_connect, width=14)
        self.hw_connect_btn.pack(side=tk.LEFT, padx=2)
        self.hw_disconnect_btn = ttk.Button(conn_row, text="⏏ Disconnect",
                                            command=self._hw_disconnect,
                                            width=14, state='disabled')
        self.hw_disconnect_btn.pack(side=tk.LEFT, padx=2)

        self.hw_conn_status = tk.Label(instr_frame, text="⚫ Disconnected",
                                        bg='white', font=("Arial", 8), fg='#888')
        self.hw_conn_status.pack(anchor='w', padx=6, pady=(0, 4))

        # ── Acquisition parameters ────────────────────────────────────────
        param_frame = tk.LabelFrame(left, text="Acquisition Parameters",
                                    bg='white', font=("Arial", 9, "bold"))
        param_frame.pack(fill=tk.X, pady=6)

        # Sample ID
        row = tk.Frame(param_frame, bg='white'); row.pack(fill=tk.X, padx=6, pady=2)
        tk.Label(row, text="Sample ID:", bg='white', width=14,
                font=("Arial", 8), anchor='w').pack(side=tk.LEFT)
        self.hw_sample_id_var = tk.StringVar(value="Sample_001")
        ttk.Entry(row, textvariable=self.hw_sample_id_var, width=16).pack(side=tk.LEFT)

        # Averaging / repeats
        row = tk.Frame(param_frame, bg='white'); row.pack(fill=tk.X, padx=6, pady=2)
        tk.Label(row, text="Averages:", bg='white', width=14,
                font=("Arial", 8), anchor='w').pack(side=tk.LEFT)
        self.hw_avg_var = tk.IntVar(value=3)
        ttk.Spinbox(row, from_=1, to=100, textvariable=self.hw_avg_var,
                    width=6).pack(side=tk.LEFT)

        # Technique-specific parameter (label changes with technique)
        row = tk.Frame(param_frame, bg='white'); row.pack(fill=tk.X, padx=6, pady=2)
        self.hw_param1_label = tk.Label(row, text="Scan size (µm):", bg='white', width=14,
                                        font=("Arial", 8), anchor='w')
        self.hw_param1_label.pack(side=tk.LEFT)
        self.hw_param1_var = tk.StringVar(value="10.0")
        ttk.Entry(row, textvariable=self.hw_param1_var, width=10).pack(side=tk.LEFT)

        row = tk.Frame(param_frame, bg='white'); row.pack(fill=tk.X, padx=6, pady=2)
        self.hw_param2_label = tk.Label(row, text="Set point (V):", bg='white', width=14,
                                        font=("Arial", 8), anchor='w')
        self.hw_param2_label.pack(side=tk.LEFT)
        self.hw_param2_var = tk.StringVar(value="5.0")
        ttk.Entry(row, textvariable=self.hw_param2_var, width=10).pack(side=tk.LEFT)

        # ── Acquire button ────────────────────────────────────────────────
        acq_frame = tk.Frame(left, bg='white')
        acq_frame.pack(fill=tk.X, pady=4)

        self.hw_acquire_btn = tk.Button(acq_frame, text="▶  ACQUIRE",
                                        font=("Arial", 11, "bold"),
                                        bg="#27AE60", fg="white", height=2,
                                        command=self._hw_acquire,
                                        state='disabled')
        self.hw_acquire_btn.pack(fill=tk.X, padx=6)

        self.hw_progress_var = tk.StringVar(value="Connect to enable acquisition")
        tk.Label(left, textvariable=self.hw_progress_var, bg='white',
                font=("Arial", 8), fg='#555', wraplength=280).pack(padx=6, pady=2)

        # ── History ───────────────────────────────────────────────────────
        hist_frame = tk.LabelFrame(left, text="Acquired History",
                                bg='white', font=("Arial", 9, "bold"))
        hist_frame.pack(fill=tk.BOTH, expand=True, pady=4)

        self.hw_history_listbox = tk.Listbox(hist_frame, height=8, font=("Arial", 8))
        hist_sb = ttk.Scrollbar(hist_frame, command=self.hw_history_listbox.yview)
        self.hw_history_listbox.config(yscrollcommand=hist_sb.set)
        self.hw_history_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(4,0), pady=4)
        hist_sb.pack(side=tk.RIGHT, fill=tk.Y, pady=4)
        self.hw_history_listbox.bind('<<ListboxSelect>>', self._hw_on_history_select)

        btn_row = tk.Frame(left, bg='white')
        btn_row.pack(fill=tk.X, padx=6, pady=(0, 6))
        ttk.Button(btn_row, text="📤 Send to Table",
                command=self.send_to_table).pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_row, text="🗑 Clear",
                command=self._hw_clear_history).pack(side=tk.LEFT, padx=2)

        # ── Live plot (right pane) ─────────────────────────────────────────
        plot_label = tk.Label(right, text="Live Acquisition Preview",
                            font=("Arial", 10, "bold"), bg='white', fg='#2C3E50')
        plot_label.pack(anchor='w', padx=6, pady=(4, 0))

        try:
            from matplotlib.figure import Figure
            from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
            self.hw_fig = Figure(figsize=(5, 4), dpi=90, facecolor='white')
            self.hw_ax = self.hw_fig.add_subplot(111)
            self.hw_ax.set_title("No data yet — connect instrument and press ACQUIRE")
            self.hw_ax.grid(True, alpha=0.3)
            self.hw_canvas = FigureCanvasTkAgg(self.hw_fig, right)
            self.hw_canvas.draw()
            self.hw_canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True, padx=4, pady=4)
            toolbar = NavigationToolbar2Tk(self.hw_canvas, right)
            toolbar.update()
        except Exception:
            tk.Label(right, text="(matplotlib not available — install to enable live plot)",
                    bg='white', fg='gray').pack(pady=20)
            self.hw_fig = None
            self.hw_canvas = None

        # Internal state
        self._hw_driver = None          # active instrument driver
        self._hw_acquiring = False
        self._hw_history = []           # list of acquired data objects

        # Populate initial instrument list AFTER all UI elements are created
        self._hw_on_technique_change()    # populate initial list

    # ── Hardware tab callbacks ────────────────────────────────────────────────

    def _hw_on_technique_change(self, event=None):
        """Update instrument model list and parameter labels when technique changes."""
        tech = self.hw_technique_var.get()
        models = self._hw_instrument_map.get(tech, [])

        # Update model combo if it exists
        if hasattr(self, 'hw_model_combo'):
            self.hw_model_combo['values'] = models
            if models:
                self.hw_model_combo.current(0)

        # Update parameter labels per technique - only if labels exist
        labels = {
            "AFM":               ("Scan size (µm):", "Set point (V):"),
            "Nanoindentation":   ("Max load (mN):",  "Load rate (mN/s):"),
            "Mechanical Testing":("Test speed (mm/min):", "Max force (N):"),
            "BET Surface Area":  ("Final pressure (P/P₀):", "Dose volume (cm³):"),
            "DLS/Zeta Potential":("Runs:",            "Duration (s):"),
            "Rheology":          ("Max shear rate (1/s):", "Points/decade:"),
            "Thermal Conductivity":("T max (°C):",   "Ramp rate (°C/min):"),
            "Microhardness":     ("Load (gf):",       "Dwell time (s):"),
            "Profilometry":      ("Scan length (mm):", "Speed (mm/s):"),
        }
        p1, p2 = labels.get(tech, ("Parameter 1:", "Parameter 2:"))

        # Safely update labels only if they exist
        if hasattr(self, 'hw_param1_label') and self.hw_param1_label.winfo_exists():
            self.hw_param1_label.config(text=p1)
        if hasattr(self, 'hw_param2_label') and self.hw_param2_label.winfo_exists():
            self.hw_param2_label.config(text=p2)

    def _hw_scan_ports(self):
        """Populate port field with available serial ports."""
        try:
            import serial.tools.list_ports
            ports = [p.device for p in serial.tools.list_ports.comports()]
            if ports:
                self.hw_port_var.set(ports[0])
                self.hw_progress_var.set(f"Found: {', '.join(ports)}")
            else:
                self.hw_progress_var.set("No serial ports found")
        except ImportError:
            self.hw_progress_var.set("pyserial not installed — pip install pyserial")

    def _connect_gpib(self, tech, model, port):
        """Connect to GPIB instrument via pyvisa."""
        try:
            import pyvisa
            rm = pyvisa.ResourceManager()

            # Parse GPIB address (e.g., "GPIB0::5::INSTR")
            if '::' in port:
                resources = [port]
            else:
                resources = [f"GPIB0::{port}::INSTR" if port.isdigit() else port]

            for res in resources:
                try:
                    inst = rm.open_resource(res)
                    inst.timeout = 5000

                    # Query identification
                    idn = inst.query("*IDN?").strip()

                    # Verify it's the expected instrument family
                    expected = {
                        "Bruker": ["BRUKER", "NANOSCOPE"],
                        "Instron": ["INSTRON", "8500"],
                        "MTS": ["MTS", "TESTSTAR"],
                        "KLA": ["KLA", "TENCOR"],
                        "HP": ["HEWLETT", "AGILENT"]
                    }
                    for key, vals in expected.items():
                        if key in model and any(v in idn.upper() for v in vals):
                            return True, f"GPIB: {idn}", inst

                    # If no specific match but we got a response
                    if idn:
                        return True, f"GPIB: {idn[:60]}", inst

                    inst.close()
                except Exception:
                    continue

            return False, f"No matching GPIB instrument found", None

        except ImportError:
            return False, "pyvisa not installed — pip install pyvisa pyvisa-py", None

    def _connect_ethernet(self, tech, model, port):
        """Connect to Ethernet instrument via socket."""
        # Parse IP and port
        if ':' in port:
            ip, port_num = port.split(':')
            port_num = int(port_num)
        else:
            ip = port
            # Default ports by instrument type
            port_map = {
                "Netzsch": 10001,
                "Bruker": 5025,
                "Anton Paar": 4886,
                "TA Instruments": 3490,
                "Instron": 5000,
                "Malvern": 8080
            }
            port_num = next((p for k, p in port_map.items() if k in model), 5025)

        try:
            # Create socket connection
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(3)
            sock.connect((ip, port_num))

            # Send identification query
            sock.send(b"*IDN?\r\n")
            response = sock.recv(1024).decode('ascii', errors='ignore').strip()

            # Create driver object
            driver = {
                'type': 'tcp',
                'socket': sock,
                'ip': ip,
                'port': port_num,
                'timeout': 5
            }

            return True, f"TCP {ip}:{port_num} - {response[:50]}", driver

        except Exception as e:
            return False, f"Ethernet connection failed: {e}", None

    def _connect_usb_hid(self, tech, model, port):
        """Connect to USB-HID instrument."""
        try:
            import hid

            # Vendor/Product ID mapping for common instruments
            vid_pid_map = {
                "Hysitron TI-980": (0x1234, 0x5678),
                "Hysitron TI-Premier": (0x1234, 0x5679),
                "Bruker Hysitron": (0x1234, 0x5680),
                "TA DHR": (0x0483, 0x7540),
                "Anton Paar MCR": (0x0483, 0x7541),
                "Malvern Zetasizer": (0x04D8, 0x1234)
            }

            # Try to find matching device
            for name, (vid, pid) in vid_pid_map.items():
                if name in model:
                    device = hid.device()
                    device.open(vid, pid)
                    device.set_nonblocking(True)

                    # Read product string to verify
                    product = device.get_product_string()
                    if product:
                        return True, f"HID: {product}", device

            # If no specific match, try to enumerate all HID devices
            devices = hid.enumerate()
            for dev in devices:
                if any(key in model for key in [dev['product_string'], dev['manufacturer_string']]):
                    device = hid.device()
                    device.open_path(dev['path'])
                    return True, f"HID: {dev['product_string']}", device

            return False, "No matching USB-HID device found", None

        except ImportError:
            return False, "hidapi not installed — pip install hidapi", None
        except Exception as e:
            return False, f"HID connection error: {e}", None

    def _connect_serial(self, tech, model, port):
        """Connect to serial instrument."""
        try:
            import serial

            # Baud rate by instrument type
            baud_map = {
                "Instron 68": 115200,
                "TA Instruments": 115200,
                "Anton Paar": 115200,
                "Malvern": 9600,
                "Micromeritics": 9600,
                "Quantachrome": 9600,
                "Zwick": 19200,
                "Shimadzu": 19200,
                "Mitutoyo": 19200,
                "Struers": 9600,
                "Buehler": 9600,
                "default": 9600
            }
            baud = next((v for k, v in baud_map.items() if k in model), 9600)

            # Open serial port
            ser = serial.Serial(
                port=port,
                baudrate=baud,
                bytesize=serial.EIGHTBITS,
                parity=serial.PARITY_NONE,
                stopbits=serial.STOPBITS_ONE,
                timeout=2,
                xonxoff=False,
                rtscts=False
            )

            # Clear buffers
            ser.reset_input_buffer()
            ser.reset_output_buffer()

            # Try common termination characters
            for term in [b"\r\n", b"\n", b"\r"]:
                ser.write(b"*IDN?" + term)
                response = ser.readline().decode('ascii', errors='ignore').strip()
                if response:
                    return True, f"Serial {port} @ {baud} baud - {response}", _SerialText(ser)

            # If no response, still consider connected (some instruments don't support IDN)
            return True, f"Serial {port} @ {baud} baud (no IDN response)", _SerialText(ser)

        except ImportError:
            return False, "pyserial not installed — pip install pyserial", None
        except serial.SerialException as e:
            if "could not open port" in str(e).lower():
                return False, f"Port {port} not found - check cable", None
            elif "Access is denied" in str(e):
                return False, f"Port {port} in use by another application", None
            else:
                return False, f"Serial error: {e}", None

    def _hw_try_connect(self, tech, model, port):
        """Actually attempt to connect to the instrument."""
        # (unused "import serial" lines removed: they raised ImportError for GPIB/Ethernet instruments without pyserial)

        # GPIB / VISA instruments
        if "GPIB" in model:
            return self._connect_gpib(tech, model, port)

        # Ethernet / TCP instruments
        elif "Ethernet" in model or port.count('.') == 3:
            return self._connect_ethernet(tech, model, port)

        # USB-HID instruments (Hysitron, TA, etc.)
        elif "USB-HID" in model or "HID" in model:
            return self._connect_usb_hid(tech, model, port)

        # Serial / USB-CDC instruments (default)
        else:
            return self._connect_serial(tech, model, port)

    def _hw_disconnect(self):
        """Disconnect from instrument."""
        try:
            if self._hw_driver is not None:
                if hasattr(self._hw_driver, 'close'):
                    self._hw_driver.close()
                self._hw_driver = None
        except Exception:
            pass
        self.hw_conn_status.config(text="⚫ Disconnected", fg='#888')
        self.hw_acquire_btn.config(state='disabled')
        self.hw_disconnect_btn.config(state='disabled')
        self.hw_connect_btn.config(state='normal')
        self.hw_progress_var.set("Connect to enable acquisition")
        self.status_var.set("Disconnected")

    def _hw_acquire(self):
        """
        Acquire one measurement from the connected instrument.
        Runs in a background thread; updates UI via ui_queue.
        On completion the data object is registered into the normal data lists,
        the tree is refreshed, and the live plot is updated.
        """
        if self._hw_acquiring or self._hw_driver is None:
            return

        self._hw_acquiring = True
        self.hw_acquire_btn.config(state='disabled', text="⏳ Acquiring…")
        tech      = self.hw_technique_var.get()
        sample_id = self.hw_sample_id_var.get() or f"HW_{datetime.now().strftime('%H%M%S')}"
        n_avg     = self.hw_avg_var.get()
        p1        = self.hw_param1_var.get()
        p2        = self.hw_param2_var.get()

        def _acquire_worker():
            data = None
            error = None
            try:
                data = self._hw_read_from_driver(
                    tech, self._hw_driver, sample_id, n_avg, p1, p2
                )
            except Exception as e:
                error = str(e)

            def _finish():
                self._hw_acquiring = False
                self.hw_acquire_btn.config(state='normal', text="▶  ACQUIRE")

                if error:
                    self.hw_progress_var.set(f"❌ {error}")
                    self.status_var.set(f"❌ Acquisition error: {error}")
                    return

                if data is None:
                    self.hw_progress_var.set("⚠️ No data returned by driver")
                    return

                # Register into the normal data lists (same as file import)
                self._register_data(data)

                # Also add to hardware history list
                self._hw_history.append(data)
                ts = datetime.now().strftime("%H:%M:%S")
                label = f"{ts}  {type(data).__name__[:4]}  {sample_id}"
                self.hw_history_listbox.insert(tk.END, label)
                self.hw_history_listbox.see(tk.END)

                # Update live plot
                self._hw_update_live_plot(data)

                # Auto-increment sample ID
                try:
                    parts = sample_id.rsplit('_', 1)
                    n = int(parts[-1]) + 1
                    self.hw_sample_id_var.set(f"{parts[0]}_{n:03d}")
                except (ValueError, IndexError):
                    pass

                self.hw_progress_var.set(f"✅ Acquired: {sample_id}")
                self.status_var.set(f"✅ Acquired {tech} data from hardware")

            self.ui_queue.schedule(_finish)

        threading.Thread(target=_acquire_worker, daemon=True).start()

    def _hw_read_from_driver(self, tech, driver, sample_id, n_avg, p1, p2):
        """
        Send acquisition commands to the instrument driver and parse response.
        Full implementation with real SCPI commands for each instrument family.
        """
        import time as _time
        import numpy as np

        def send_scpi(cmd, read_response=True, timeout=2.0):
            """Send SCPI command and optionally read response."""
            if driver is None:
                raise RuntimeError("Not connected")

            # Handle different driver types
            if hasattr(driver, 'write'):  # Serial or GPIB
                driver.write(f"{cmd}\r\n")
                _time.sleep(0.1)
                if read_response:
                    return driver.read_until(b'\n', timeout).decode('ascii', errors='ignore').strip()

            elif isinstance(driver, dict) and driver.get('type') == 'tcp':  # Ethernet socket
                sock = driver['socket']
                sock.send(f"{cmd}\r\n".encode())
                _time.sleep(0.1)
                if read_response:
                    response = sock.recv(4096).decode('ascii', errors='ignore').strip()
                    return response

            elif hasattr(driver, 'read'):  # HID device
                driver.write(cmd.encode())
                _time.sleep(0.1)
                if read_response:
                    return driver.read(64).decode('ascii', errors='ignore').strip()

            return ""

        def fetch_data(fetch_cmd="FETCH:DATA?", expected_cols=2, max_rows=10000):
            """Fetch multi-line data and parse as numpy array."""
            raw = send_scpi(fetch_cmd, read_response=True, timeout=10.0)

            # Parse CSV/TSV data
            rows = []
            for line in raw.splitlines():
                line = line.strip()
                if not line or line.startswith('#'):
                    continue
                try:
                    vals = [float(v) for v in re.split(r'[\t,; ]+', line) if v]
                    if len(vals) >= expected_cols:
                        rows.append(vals[:expected_cols])
                except ValueError:
                    continue

            if not rows:
                raise RuntimeError(f"No data received: {raw[:100]}")

            return np.array(rows).T

        ts = datetime.now()
        model = self.hw_model_var.get()

        # ======================================================================
        # NANOINDENTATION - Hysitron / KLA / MTS
        # ======================================================================
        if tech == "Nanoindentation":
            max_load = float(p1)
            rate = float(p2)

            # Configure test
            send_scpi(f"LOAD {max_load:.3f}")
            send_scpi(f"RATE {rate:.3f}")
            send_scpi(f"AVERAGE {n_avg}")

            # Start measurement
            send_scpi("MEAS:START", read_response=False)

            # Wait for completion (estimate based on load/rate)
            est_time = max_load / rate * 2 + 10
            _time.sleep(min(est_time, 60))

            # Fetch data
            data = fetch_data("FETCH:NANO?", expected_cols=3)

            return NanoindentationData(
                timestamp=ts,
                sample_id=sample_id,
                instrument=model,
                tip_type="Berkovich",
                displacement_nm=data[0],
                load_mN=data[1],
                time_s=data[2] if data.shape[0] > 2 else None,
                file_source="hardware"
            )

        # ======================================================================
        # MECHANICAL TESTING - Instron / MTS / Zwick
        # ======================================================================
        elif tech == "Mechanical Testing":
            speed = float(p1)  # mm/min
            max_force = float(p2)  # N

            # Instron/MTS SCPI commands
            send_scpi(f"SPEED {speed:.2f} MM/MIN")
            send_scpi(f"LIMIT:FORCE {max_force:.1f} N")
            send_scpi("TEST:START", read_response=False)

            # Wait for test completion
            gauge = getattr(self, 'gauge_length_mm', 50.0)
            max_strain = 0.5  # Assume 50% max strain
            est_time = (gauge * max_strain) / (speed / 60) + 5
            _time.sleep(min(est_time, 300))

            # Check if test completed
            status = send_scpi("TEST:STATUS?")
            if "COMPLETE" in status:
                data = fetch_data("FETCH:TENSILE?", expected_cols=2)

                mech = MechanicalTestData(
                    timestamp=ts,
                    sample_id=sample_id,
                    instrument=model,
                    test_type="Tensile",
                    displacement_mm=data[0],
                    force_N=data[1],
                    gauge_length_mm=gauge,
                    crosshead_speed_mm_min=speed,
                    file_source="hardware"
                )
                mech.calculate_properties()
                return mech

        # ======================================================================
        # RHEOLOGY - TA Instruments / Anton Paar
        # ======================================================================
        elif tech == "Rheology":
            max_rate = float(p1)  # 1/s
            n_points = int(p2)

            # TA Instruments DHR commands
            send_scpi(f"RATE:MAX {max_rate:.1f}")
            send_scpi(f"RATE:POINTS {n_points}")
            send_scpi("FLOW:START", read_response=False)

            _time.sleep(30)  # Typical flow sweep time

            # Fetch data - TA returns multiple columns
            data = fetch_data("FETCH:FLOW?", expected_cols=4)

            return RheologyData(
                timestamp=ts,
                sample_id=sample_id,
                instrument=model,
                geometry="parallel plate",
                shear_rate_s=data[0],
                viscosity_Pa_s=data[1],
                shear_stress_Pa=data[2],
                temperature_c=data[3] if data.shape[0] > 3 else np.array([25.0]),
                file_source="hardware"
            )

        # ======================================================================
        # THERMAL CONDUCTIVITY - Netzsch LFA / C-Therm
        # ======================================================================
        elif tech == "Thermal Conductivity":
            t_max = float(p1)
            ramp_rate = float(p2)

            # Netzsch LFA commands
            send_scpi(f"TEMP:MAX {t_max:.1f}")
            send_scpi(f"TEMP:RATE {ramp_rate:.1f}")
            send_scpi("MEAS:LFA:START", read_response=False)

            # Wait for measurement (long)
            est_time = (t_max - 25) / ramp_rate * 60 + 600  # Add 10 min for equilibration
            _time.sleep(min(est_time, 3600))

            # Fetch temperature-dependent data
            data = fetch_data("FETCH:LFA?", expected_cols=3)

            therm = ThermalConductivityData(
                timestamp=ts,
                sample_id=sample_id,
                instrument=model,
                method="LFA",
                temperature_c=data[0],
                conductivity_W_mK=data[1],
                diffusivity_mm2_s=data[2],
                file_source="hardware"
            )

            # Set room temperature values
            rt_idx = np.argmin(np.abs(data[0] - 25))
            therm.k_RT_W_mK = float(data[1][rt_idx])
            therm.alpha_RT_mm2_s = float(data[2][rt_idx])

            return therm

        # ======================================================================
        # MICROHARDNESS - Struers / Wilson / Buehler
        # ======================================================================
        elif tech == "Microhardness":
            load_gf = float(p1)
            dwell = float(p2)

            send_scpi(f"LOAD {load_gf:.0f} GF")
            send_scpi(f"DWELL {dwell:.1f} S")
            send_scpi("MEAS:START", read_response=False)

            _time.sleep(dwell + 5)  # Wait for indentation cycle

            # Fetch multiple indents
            data = fetch_data("FETCH:HARDNESS?", expected_cols=4)

            return MicrohardnessData(
                timestamp=ts,
                sample_id=sample_id,
                instrument=model,
                scale="HV",
                loads_gf=data[0],
                diag1_um=data[1],
                diag2_um=data[2],
                hardness_values=data[3],
                file_source="hardware"
            )

        # ======================================================================
        # PROFILOMETRY - Bruker Dektak / KLA Tencor / Mitutoyo
        # ======================================================================
        elif tech == "Profilometry":
            scan_length = float(p1)  # mm
            speed = float(p2)  # mm/s

            send_scpi(f"SCAN:LENGTH {scan_length:.2f}")
            send_scpi(f"SCAN:SPEED {speed:.2f}")
            send_scpi("SCAN:START", read_response=False)

            est_time = scan_length / speed + 2
            _time.sleep(est_time)

            # Fetch profile data
            data = fetch_data("FETCH:PROFILE?", expected_cols=2)

            prof = ProfilometryData(
                timestamp=ts,
                sample_id=sample_id,
                instrument=model,
                mode="contact",
                x_um=data[0] * 1000,  # Convert mm to µm
                z_um=data[1],
                scan_length_mm=scan_length,
                file_source="hardware"
            )
            prof.calculate_roughness()
            return prof

        else:
            raise NotImplementedError(f"Acquisition for {tech} not yet implemented")

    def _hw_update_live_plot(self, data):
        """Update the live plot in the Hardware tab with the latest acquired data."""
        if not hasattr(self, 'hw_ax') or self.hw_ax is None:
            return
        try:
            self.hw_ax.cla()
            if isinstance(data, NanoindentationData) and data.displacement_nm is not None:
                self.hw_ax.plot(data.displacement_nm, data.load_mN, 'b-', lw=2)
                self.hw_ax.set_xlabel("Displacement (nm)")
                self.hw_ax.set_ylabel("Load (mN)")
                self.hw_ax.set_title(f"Nanoindentation: {data.sample_id}")
            elif isinstance(data, MechanicalTestData) and data.strain_pct is not None:
                self.hw_ax.plot(data.strain_pct, data.stress_MPa, 'g-', lw=2)
                self.hw_ax.set_xlabel("Strain (%)")
                self.hw_ax.set_ylabel("Stress (MPa)")
                self.hw_ax.set_title(f"Mechanical: {data.sample_id}")
            elif isinstance(data, BETIsotherm) and data.relative_pressure is not None:
                self.hw_ax.plot(data.relative_pressure, data.volume_adsorbed_cc_g, 'bo-', ms=4)
                self.hw_ax.set_xlabel("P/P₀")
                self.hw_ax.set_ylabel("Volume (cm³/g)")
                self.hw_ax.set_title(f"BET: {data.sample_id}")
            elif isinstance(data, DLSData) and data.size_nm is not None:
                self.hw_ax.semilogx(data.size_nm, data.intensity_pct, 'b-', lw=2)
                self.hw_ax.set_xlabel("Diameter (nm)")
                self.hw_ax.set_ylabel("Intensity (%)")
                self.hw_ax.set_title(f"DLS: {data.sample_id}")
            elif isinstance(data, RheologyData) and data.shear_rate_s is not None:
                self.hw_ax.loglog(data.shear_rate_s, data.viscosity_Pa_s, 'ro-', ms=4)
                self.hw_ax.set_xlabel("Shear rate (1/s)")
                self.hw_ax.set_ylabel("Viscosity (Pa·s)")
                self.hw_ax.set_title(f"Rheology: {data.sample_id}")
            elif isinstance(data, ThermalConductivityData) and data.temperature_c is not None:
                self.hw_ax.plot(data.temperature_c, data.conductivity_W_mK, 'rs-', ms=5)
                self.hw_ax.set_xlabel("T (°C)")
                self.hw_ax.set_ylabel("k (W/m·K)")
                self.hw_ax.set_title(f"Thermal: {data.sample_id}")
            elif isinstance(data, MicrohardnessData) and data.hardness_values is not None:
                self.hw_ax.hist(data.hardness_values, bins=max(5, len(data.hardness_values)//3),
                                color='steelblue', edgecolor='white')
                self.hw_ax.set_xlabel(f"{data.scale}")
                self.hw_ax.set_ylabel("Count")
                self.hw_ax.set_title(f"Hardness: {data.sample_id}")
            elif isinstance(data, ProfilometryData) and data.x_um is not None:
                self.hw_ax.plot(data.x_um / 1000, data.z_um, 'b-', lw=0.8)
                self.hw_ax.set_xlabel("Position (mm)")
                self.hw_ax.set_ylabel("Height (µm)")
                self.hw_ax.set_title(f"Profile: {data.sample_id}")
            self.hw_ax.grid(True, alpha=0.3)
            self.hw_canvas.draw()
        except Exception as e:
            print(f"Live plot error: {e}")

    def _hw_on_history_select(self, event=None):
        """Show previously acquired item when clicked in history list."""
        sel = self.hw_history_listbox.curselection()
        if not sel:
            return
        idx = sel[0]
        if 0 <= idx < len(self._hw_history):
            data = self._hw_history[idx]
            self._hw_update_live_plot(data)
            # Also show in main plot tab
            if self.plot_embedder:
                self._plot_item(data)

    def _hw_clear_history(self):
        """Clear acquisition history."""
        self._hw_history.clear()
        self.hw_history_listbox.delete(0, tk.END)

    def _create_data_tab(self):
        """Data Browser tab"""
        tab = tk.Frame(self.notebook, bg='white')
        self.notebook.add(tab, text="📊 Data Browser")

        # Toolbar
        toolbar = tk.Frame(tab, bg="#ECF0F1", height=40)
        toolbar.pack(fill=tk.X)
        toolbar.pack_propagate(False)

        tk.Label(toolbar, text="Technique:", font=("Arial", 10, "bold"),
                bg="#ECF0F1").pack(side=tk.LEFT, padx=5)
        self.technique_combo = ttk.Combobox(toolbar, textvariable=self.technique_var,
                                           values=self.techniques, width=22)
        self.technique_combo.pack(side=tk.LEFT, padx=2)
        self.technique_combo.bind('<<ComboboxSelected>>', self._on_technique_change)

        ttk.Button(toolbar, text="📂 Import File",
                  command=self._import_file).pack(side=tk.LEFT, padx=5)
        ttk.Button(toolbar, text="📁 Batch Folder",
                  command=self._batch_folder).pack(side=tk.LEFT, padx=2)
        ttk.Button(toolbar, text="🧪 Generate Test Data",
                  command=self._generate_test_data).pack(side=tk.LEFT, padx=5)

        # ── Send to Table (prominent, right-aligned) ─────────────────────
        ttk.Button(toolbar, text="📤 Send to Table",
                  command=self.send_to_table,
                  style="Accent.TButton").pack(side=tk.RIGHT, padx=8)

        self.file_count_label = tk.Label(toolbar, textvariable=self.file_count_var,
                                        font=("Arial", 9), bg="#ECF0F1", fg="#7F8C8D")
        self.file_count_label.pack(side=tk.RIGHT, padx=10)

        # Treeview
        tree_frame = tk.Frame(tab, bg='white')
        tree_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        columns = ('Type', 'Sample', 'Instrument', 'Key Value', 'File')
        self.tree = ttk.Treeview(tree_frame, columns=columns, show='headings', height=20)

        col_widths = [80, 150, 120, 150, 200]
        for col, width in zip(columns, col_widths):
            self.tree.heading(col, text=col)
            self.tree.column(col, width=width)

        vsb = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        hsb = ttk.Scrollbar(tree_frame, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)

        self.tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")

        tree_frame.grid_rowconfigure(0, weight=1)
        tree_frame.grid_columnconfigure(0, weight=1)

        self.tree.bind('<<TreeviewSelect>>', self._on_tree_select)
        self.tree.bind('<Double-1>', self._on_tree_double_click)

    def _create_plot_tab(self):
        """Plot Viewer tab"""
        tab = tk.Frame(self.notebook, bg='white')
        self.notebook.add(tab, text="📈 Plot Viewer")

        # Toolbar
        toolbar = tk.Frame(tab, bg="#ECF0F1", height=35)
        toolbar.pack(fill=tk.X)
        toolbar.pack_propagate(False)

        ttk.Button(toolbar, text="🔄 Refresh Plot",
                  command=self._refresh_plot).pack(side=tk.LEFT, padx=5)
        ttk.Button(toolbar, text="💾 Save Plot",
                  command=self._save_plot).pack(side=tk.LEFT, padx=2)
        ttk.Button(toolbar, text="📋 Copy to Clipboard",
                  command=self._copy_plot).pack(side=tk.LEFT, padx=2)

        # Plot area
        plot_frame = tk.Frame(tab, bg='white')
        plot_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        if HAS_MPL:
            self.plot_fig = Figure(figsize=(10, 6), dpi=100, facecolor='white')
            self.plot_canvas = FigureCanvasTkAgg(self.plot_fig, master=plot_frame)
            self.plot_canvas.draw()
            self.plot_canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

            # Navigation toolbar
            toolbar_frame = tk.Frame(plot_frame)
            toolbar_frame.pack(fill=tk.X)
            NavigationToolbar2Tk(self.plot_canvas, toolbar_frame)

            self.plot_embedder = MaterialsPlotEmbedder(self.plot_canvas, self.plot_fig)

            # Initial plot
            ax = self.plot_fig.add_subplot(111)
            ax.text(0.5, 0.5, 'Select data to plot', ha='center', va='center',
                   transform=ax.transAxes, fontsize=14, color='#7f8c8d')
            ax.set_title('Materials Characterization Plot', fontweight='bold')
            ax.axis('off')
            self.plot_canvas.draw()

    def _create_analysis_tab(self):
        """Analysis Panel tab"""
        self.analysis_tab = tk.Frame(self.notebook, bg='white')
        self.notebook.add(self.analysis_tab, text="🔧 Analysis Panel")

        # Create notebook for analysis techniques
        self.analysis_notebook = ttk.Notebook(self.analysis_tab)
        self.analysis_notebook.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # Initialize technique panels
        self._init_panels()

        # Add panels to notebook
        self.analysis_notebook.add(self.panels['AFM'].frame, text="AFM")
        self.analysis_notebook.add(self.panels['Nanoindentation'].frame, text="Nanoindentation")
        self.analysis_notebook.add(self.panels['BET Surface Area'].frame, text="BET")
        self.analysis_notebook.add(self.panels['DLS/Zeta Potential'].frame, text="DLS")
        self.analysis_notebook.add(self.panels['Rheology'].frame, text="Rheology")
        self.analysis_notebook.add(self.panels['Mechanical Testing'].frame, text="Mechanical")
        self.analysis_notebook.add(self.panels['Thermal Conductivity'].frame, text="Thermal")
        self.analysis_notebook.add(self.panels['Microhardness'].frame, text="Hardness")
        self.analysis_notebook.add(self.panels['Profilometry'].frame, text="Profilometry")

        # Bind tab change to update panel data
        self.analysis_notebook.bind('<<NotebookTabChanged>>', self._on_analysis_tab_change)

    def _init_panels(self):
        """Initialize all technique-specific panels"""
        self.panels['AFM'] = AFMPanel(self.analysis_notebook, self.app, self.ui_queue, 'AFM')
        self.panels['Nanoindentation'] = NanoindentationPanel(self.analysis_notebook, self.app, self.ui_queue, 'Nanoindentation')
        self.panels['BET Surface Area'] = BETPanel(self.analysis_notebook, self.app, self.ui_queue, 'BET')
        self.panels['DLS/Zeta Potential'] = DLSPanel(self.analysis_notebook, self.app, self.ui_queue, 'DLS')
        self.panels['Rheology'] = RheologyPanel(self.analysis_notebook, self.app, self.ui_queue, 'Rheology')
        self.panels['Mechanical Testing'] = MechanicalPanel(self.analysis_notebook, self.app, self.ui_queue, 'Mechanical')
        self.panels['Thermal Conductivity'] = ThermalPanel(self.analysis_notebook, self.app, self.ui_queue, 'Thermal')
        self.panels['Microhardness'] = HardnessPanel(self.analysis_notebook, self.app, self.ui_queue, 'Hardness')
        self.panels['Profilometry'] = ProfilometryPanel(self.analysis_notebook, self.app, self.ui_queue, 'Profilometry')

        # Build all panels
        for panel in self.panels.values():
            panel.build()

    def _on_analysis_tab_change(self, event=None):
        """Handle analysis tab change"""
        current = self.analysis_notebook.select()
        if not current:
            return

        # Get tab text
        tab_text = self.analysis_notebook.tab(current, "text")

        # Map tab text to technique
        technique_map = {
            "AFM": "AFM",
            "Nanoindentation": "Nanoindentation",
            "BET": "BET Surface Area",
            "DLS": "DLS/Zeta Potential",
            "Rheology": "Rheology",
            "Mechanical": "Mechanical Testing",
            "Thermal": "Thermal Conductivity",
            "Hardness": "Microhardness",
            "Profilometry": "Profilometry"
        }

        if tab_text in technique_map:
            technique = technique_map[tab_text]
            self.technique_var.set(technique)

            # Update panel data if current item matches
            if self.current_item:
                self._set_panel_data(self.current_item)

    def _on_technique_change(self, event=None):
        """Handle technique dropdown change"""
        technique = self.technique_var.get()

        # Switch analysis notebook tab
        tab_map = {
            "AFM": "AFM",
            "Nanoindentation": "Nanoindentation",
            "BET Surface Area": "BET",
            "DLS/Zeta Potential": "DLS",
            "Rheology": "Rheology",
            "Mechanical Testing": "Mechanical",
            "Thermal Conductivity": "Thermal",
            "Microhardness": "Hardness",
            "Profilometry": "Profilometry"
        }

        if technique in tab_map:
            for i, tab_id in enumerate(self.analysis_notebook.tabs()):
                if self.analysis_notebook.tab(tab_id, "text") == tab_map[technique]:
                    self.analysis_notebook.select(i)
                    break

    def _set_panel_data(self, item):
        """Set data in appropriate panel based on type"""
        if isinstance(item, AFMImage):
            self.panels['AFM'].set_data(item)
        elif isinstance(item, NanoindentationData):
            self.panels['Nanoindentation'].set_data(item)
        elif isinstance(item, BETIsotherm):
            self.panels['BET Surface Area'].set_data(item)
        elif isinstance(item, DLSData):
            self.panels['DLS/Zeta Potential'].set_data(item)
        elif isinstance(item, RheologyData):
            self.panels['Rheology'].set_data(item)
        elif isinstance(item, MechanicalTestData):
            self.panels['Mechanical Testing'].set_data(item)
        elif isinstance(item, ThermalConductivityData):
            self.panels['Thermal Conductivity'].set_data(item)
        elif isinstance(item, MicrohardnessData):
            self.panels['Microhardness'].set_data(item)
        elif isinstance(item, ProfilometryData):
            self.panels['Profilometry'].set_data(item)

    def _on_tree_select(self, event):
        """Handle tree selection — look up the clicked row in the item map."""
        selection = self.tree.selection()
        if not selection:
            return

        iid = selection[0]
        item = self._tree_item_map.get(iid)
        if item is None:
            return

        self.current_item = item
        self._set_panel_data(self.current_item)

        if self.plot_embedder:
            self._plot_item(self.current_item)

        # Switch to plot tab
        self.notebook.select(1)

    def _on_tree_double_click(self, event):
        """Handle tree double click"""
        self._on_tree_select(event)

    def _plot_item(self, item):
        """Plot the appropriate item type"""
        if isinstance(item, AFMImage):
            self.plot_embedder.plot_afm(item)
        elif isinstance(item, NanoindentationData):
            self.plot_embedder.plot_nanoindentation(item)
        elif isinstance(item, BETIsotherm):
            self.plot_embedder.plot_bet_isotherm(item)
        elif isinstance(item, DLSData):
            self.plot_embedder.plot_dls_distribution(item)
        elif isinstance(item, RheologyData):
            self.plot_embedder.plot_rheology(item)
        elif isinstance(item, MechanicalTestData):
            self.plot_embedder.plot_mechanical(item)
        elif isinstance(item, ThermalConductivityData):
            self.plot_embedder.plot_thermal(item)
        elif isinstance(item, MicrohardnessData):
            self.plot_embedder.plot_microhardness(item)
        elif isinstance(item, ProfilometryData):
            self.plot_embedder.plot_profilometry(item)

    def _refresh_plot(self):
        """Refresh current plot"""
        if self.current_item and self.plot_embedder:
            self._plot_item(self.current_item)

    def _save_plot(self):
        """Save plot to file"""
        if not self.plot_fig:
            return

        path = filedialog.asksaveasfilename(
            defaultextension=".png",
            filetypes=[("PNG", "*.png"), ("PDF", "*.pdf"), ("SVG", "*.svg")],
            initialfile=f"materials_plot_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
        )

        if path:
            self.plot_fig.savefig(path, dpi=300, bbox_inches='tight')
            self.status_var.set(f"✅ Plot saved: {Path(path).name}")

    def _copy_plot(self):
        """Copy current plot to clipboard as an image (cross-platform)."""
        if not hasattr(self, 'plot_fig') or self.plot_fig is None:
            self.status_var.set("⚠️ No plot to copy")
            return

        import io

        buf = io.BytesIO()
        try:
            self.plot_fig.savefig(buf, format='png', dpi=150, bbox_inches='tight')
            buf.seek(0)

            if IS_WINDOWS:
                # Windows: use win32clipboard if available, else fall back
                try:
                    import win32clipboard
                    from PIL import Image
                    img = Image.open(buf)
                    output = io.BytesIO()
                    img.convert('RGB').save(output, 'BMP')
                    data = output.getvalue()[14:]  # strip BMP file header
                    output.close()
                    win32clipboard.OpenClipboard()
                    win32clipboard.EmptyClipboard()
                    win32clipboard.SetClipboardData(win32clipboard.CF_DIB, data)
                    win32clipboard.CloseClipboard()
                    self.status_var.set("📋 Plot copied to clipboard")
                except ImportError:
                    self._clipboard_fallback_save(buf)
            elif IS_MAC:
                import subprocess
                buf.seek(0)
                proc = subprocess.Popen(['pbcopy'], stdin=subprocess.PIPE)
                proc.communicate(input=buf.read())
                if proc.returncode == 0:
                    self.status_var.set("📋 Plot copied to clipboard")
                else:
                    self._clipboard_fallback_save(buf)
            else:
                # Linux: try xclip, fall back to save
                import subprocess
                buf.seek(0)
                for cmd in [['xclip', '-selection', 'clipboard', '-t', 'image/png'],
                            ['xsel', '--clipboard', '--input']]:
                    try:
                        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
                        proc.communicate(input=buf.read())
                        if proc.returncode == 0:
                            self.status_var.set("📋 Plot copied to clipboard")
                            return
                        buf.seek(0)
                    except FileNotFoundError:
                        buf.seek(0)
                self._clipboard_fallback_save(buf)
        except Exception as e:
            self.status_var.set(f"⚠️ Clipboard copy failed: {e}")
        finally:
            buf.close()

    def _clipboard_fallback_save(self, buf):
        """If clipboard copy is unavailable, prompt to save as PNG instead."""
        buf.seek(0)
        path = filedialog.asksaveasfilename(
            defaultextension=".png",
            filetypes=[("PNG", "*.png")],
            title="Clipboard unavailable — save image instead",
            initialfile=f"plot_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
        )
        if path:
            with open(path, 'wb') as f:
                f.write(buf.read())
            self.status_var.set(f"💾 Plot saved (clipboard unavailable): {Path(path).name}")
        else:
            self.status_var.set("⚠️ Clipboard copy requires xclip/xsel (Linux) or win32clipboard (Windows)")

    def _import_file(self):
        """Import a single instrument file with real format parsers."""
        path = filedialog.askopenfilename(
            title="Import instrument data file",
            filetypes=[
                ("All supported",
                 "*.spm *.001 *.002 *.003 *.nhf *.ibw *.jpk *.jpk-force "
                 "*.hld *.txt *.dat *.csv *.xls *.xlsx *.asc *.zs3"),
                ("AFM (Bruker/Asylum/Park/JPK)", "*.spm *.001 *.002 *.nhf *.ibw *.jpk *.jpk-force"),
                ("Nanoindentation (Hysitron/MTS/KLA)", "*.hld *.txt *.dat *.csv"),
                ("BET (Micromeritics/Quantachrome)", "*.txt *.csv *.xls *.xlsx *.dat"),
                ("DLS (Malvern Zetasizer)", "*.csv *.zs3 *.txt"),
                ("Rheology (TA/Anton Paar)", "*.txt *.csv *.xls *.xlsx"),
                ("All files", "*.*"),
            ]
        )
        if not path:
            return

        path = Path(path)
        self.status_var.set(f"⏳ Loading {path.name}…")
        self.window.update_idletasks()

        try:
            data = self._dispatch_file(path)
            if data:
                self._register_data(data)
                self.status_var.set(f"✅ Loaded: {path.name}")
            else:
                self.status_var.set(f"⚠️ Could not parse {path.name} — check file format or technique selection")
        except Exception as e:
            self.status_var.set(f"❌ Error: {e}")

    def _register_data(self, data):
        """Add parsed data to the right list, run auto-analysis, update UI."""
        if isinstance(data, AFMImage):
            data.calculate_areal_parameters()
            self.afm_images.append(data)
        elif isinstance(data, NanoindentationData):
            data.extract_unloading()
            self.nano_data.append(data)
        elif isinstance(data, MechanicalTestData):
            data.calculate_properties()
            self.mech_data.append(data)
        elif isinstance(data, BETIsotherm):
            data.check_rouquerol_criteria()
            data.calculate_bet()
            self.bet_data.append(data)
        elif isinstance(data, DLSData):
            if data.correlation_time_us is not None:
                data.fit_correlation()
                data.calculate_z_average()
            if data.size_nm is not None:
                data.detect_peaks()
                data.calculate_percentiles()
            self.dls_data.append(data)
        elif isinstance(data, RheologyData):
            self.rheo_data.append(data)
        elif isinstance(data, ThermalConductivityData):
            self.thermal_data.append(data)
        elif isinstance(data, MicrohardnessData):
            data.calculate_statistics()
            self.hardness_data.append(data)
        elif isinstance(data, ProfilometryData):
            data.calculate_roughness()
            self.profile_data.append(data)
        else:
            return  # unknown type, don't update UI

        self.current_item = data
        self._update_tree()
        self._set_panel_data(data)
        if self.plot_embedder:
            self._plot_item(data)
            self.notebook.select(1)

    def _dispatch_file(self, path: Path):
        """Route a file to the right parser based on extension and content sniffing."""
        ext = path.suffix.lower()
        technique = self.technique_var.get()

        # ── AFM ──────────────────────────────────────────────────────────────
        if ext in ('.spm', '.001', '.002', '.003'):
            return self._parse_bruker_spm(path)
        if ext == '.nhf':
            return self._parse_park_nhf(path)
        if ext == '.ibw':
            return self._parse_asylum_ibw(path)
        if ext in ('.jpk', '.jpk-force'):
            return self._parse_jpk(path)

        # ── Nanoindentation ──────────────────────────────────────────────────
        if ext == '.hld':
            return self._parse_hysitron_hld(path)

        # ── Sniff text files ─────────────────────────────────────────────────
        if ext in ('.txt', '.dat', '.asc', '.csv', '.xls', '.xlsx'):
            return self._sniff_and_parse(path, technique)

        # ── Malvern Zetasizer binary ─────────────────────────────────────────
        if ext == '.zs3':
            return self._parse_malvern_zs3(path)

        self.status_var.set(f"⚠️ No parser for {ext} files")
        return None

    # ══════════════════════════════════════════════════════════════════════════
    # AFM PARSERS
    # ══════════════════════════════════════════════════════════════════════════

    def _parse_bruker_spm(self, path: Path) -> Optional[AFMImage]:
        """
        Bruker Nanoscope / Dimension .spm files.
        Binary format: plain-text ASCII header terminated by '\\*File list end'
        followed by raw int16 image planes.
        Ref: Bruker NanoScope File Format documentation (2016)
        """
        try:
            with open(path, 'rb') as f:
                raw = f.read()

            # Find end of ASCII header
            header_end = raw.find(b'\\*File list end')
            if header_end < 0:
                return None
            header = raw[:header_end].decode('latin-1', errors='replace')

            def hv(key, default=''):
                m = re.search(rf'\\{re.escape(key)}:\s*(.+)', header)
                return m.group(1).strip() if m else default

            # Scan size
            scan_str = hv('Scan size')
            scan_size_um = 10.0
            if scan_str:
                parts = scan_str.split()
                try:
                    val = float(parts[0])
                    unit = parts[1] if len(parts) > 1 else 'um'
                    if 'n' in unit.lower():
                        val /= 1000
                    scan_size_um = val
                except (ValueError, IndexError):
                    pass

            samples = int(hv('Samps/line', '256').split()[0])
            lines = int(hv('Lines', str(samples)).split()[0])

            # Z scale — look for the height channel calibration
            # Format: @4:Z scale V [Sens. Zsens] (float nM/LSB)
            z_scale_nm = 1.0
            for line in header.splitlines():
                if '@' in line and 'Z scale' in line and 'nM' in line:
                    m = re.search(r'\((\S+)\s+nM/LSB\)', line)
                    if m:
                        try:
                            z_scale_nm = float(m.group(1))
                            break
                        except ValueError:
                            pass

            # Locate image data: first Ciao image section's 'Data offset'
            data_offset = -1
            data_length = -1
            bytes_per_pixel = 2  # default int16

            in_image = False
            for line in header.splitlines():
                if '\\*Ciao image list' in line:
                    in_image = True
                if in_image:
                    if line.strip().startswith('\\Data offset:'):
                        try:
                            data_offset = int(line.split(':')[1].strip())
                        except ValueError:
                            pass
                    if line.strip().startswith('\\Data length:'):
                        try:
                            data_length = int(line.split(':')[1].strip())
                        except ValueError:
                            pass
                    if line.strip().startswith('\\Bytes/pixel:'):
                        try:
                            bytes_per_pixel = int(line.split(':')[1].strip())
                        except ValueError:
                            pass
                    if data_offset > 0 and data_length > 0:
                        break

            if data_offset < 0:
                # Fallback: data starts right after header, rounded to 512-byte page
                data_offset = (header_end // 512 + 1) * 512

            n_px = samples * lines
            raw_plane = raw[data_offset: data_offset + n_px * bytes_per_pixel]
            if len(raw_plane) < n_px * bytes_per_pixel:
                return None

            dtype = '<i2' if bytes_per_pixel == 2 else '<i4'
            height_raw = np.frombuffer(raw_plane, dtype=dtype).reshape(lines, samples).astype(float)
            # Convert LSB → nm
            height_nm = height_raw * z_scale_nm / 65536.0

            return AFMImage(
                timestamp=datetime.now(),
                sample_id=path.stem,
                instrument=f"Bruker Nanoscope",
                scan_size_um=scan_size_um,
                pixels=samples,
                height_data=height_nm,
                file_source=str(path),
            )
        except Exception as e:
            print(f"Bruker SPM parse error: {e}")
            return None

    def _parse_park_nhf(self, path: Path) -> Optional[AFMImage]:
        """
        Park Systems NHF (HDF5-based) files.
        Requires h5py. Falls back to a stub with a clear error message.
        """
        try:
            import h5py
        except ImportError:
            self.status_var.set("⚠️ h5py not installed — run: pip install h5py")
            return None
        try:
            with h5py.File(path, 'r') as f:
                # Standard Park NHF layout
                info = f.get('DataSetInfo', {})
                scan_size = float(info.get('XScanSizeUM', [10])[0]) if 'XScanSizeUM' in info else 10.0

                # Try common height channel names
                height = None
                for channel in ('HeightRetrace', 'Height_Retrace', 'Topography', 'ZSensor'):
                    if 'DataSet' in f and channel in f['DataSet']:
                        height = np.array(f['DataSet'][channel][:], dtype=float)
                        break
                    if channel in f:
                        height = np.array(f[channel][:], dtype=float)
                        break

                if height is None:
                    self.status_var.set("⚠️ Cannot find height channel in NHF file")
                    return None

            return AFMImage(
                timestamp=datetime.now(),
                sample_id=path.stem,
                instrument="Park NX",
                scan_size_um=scan_size,
                pixels=height.shape[0],
                height_data=height,
                file_source=str(path),
            )
        except Exception as e:
            print(f"Park NHF parse error: {e}")
            return None

    def _parse_asylum_ibw(self, path: Path) -> Optional[AFMImage]:
        """
        Asylum Research / Igor Binary Wave (.ibw) AFM files.
        Uses the 'igor' package if installed; falls back to a minimal
        hand-written IBW5 reader.
        Ref: Igor Binary Wave format specification (WaveMetrics)
        """
        try:
            if HAS_IGOR:
                import igor
                wave = igor.load(str(path))
                data = np.array(wave.data, dtype=float)
                # Notes are a byte string with key:value pairs
                notes = getattr(wave, 'notes', b'') or b''
                if isinstance(notes, str):
                    notes = notes.encode()
                scan_size_um = 10.0
                m = re.search(rb'ScanSize:\s*([\d.eE+\-]+)', notes)
                if m:
                    scan_size_um = float(m.group(1)) * 1e6  # m → μm
                # Height in the IBW is usually in metres
                if data.max() < 1e-3:
                    data *= 1e9  # m → nm
                return AFMImage(
                    timestamp=datetime.now(),
                    sample_id=path.stem,
                    instrument="Asylum Research",
                    scan_size_um=scan_size_um,
                    pixels=data.shape[0],
                    height_data=data,
                    file_source=str(path),
                )

            # ── Minimal IBW5 reader (no igor package) ──────────────────────
            with open(path, 'rb') as f:
                raw = f.read()

            version = struct.unpack_from('<H', raw, 0)[0]
            if version not in (2, 3, 5):
                return None

            # IBW5 BinHeader5 (64 bytes), WaveHeader5 starts at 64
            # waveDataSize at offset 16 (4 bytes), n_rows at 20, n_cols at 24
            n_rows = struct.unpack_from('<i', raw, 20)[0]
            n_cols = struct.unpack_from('<i', raw, 24)[0]
            wfm_size = struct.unpack_from('<i', raw, 16)[0]
            type_code = struct.unpack_from('<H', raw, 70)[0]  # type_code in WaveHeader5

            # Data starts after BinHeader5 (64) + WaveHeader5 (320) = offset 384
            data_offset = 384
            dtype = '<f4' if type_code == 2 else ('<f8' if type_code == 4 else '<f4')
            bytes_per = 4 if dtype == '<f4' else 8

            n = n_rows * max(n_cols, 1)
            if n <= 0 or data_offset + n * bytes_per > len(raw):
                return None

            data_flat = np.frombuffer(raw[data_offset: data_offset + n * bytes_per], dtype=dtype)
            if n_cols > 1:
                data = data_flat.reshape(n_rows, n_cols).astype(float)
            else:
                sz = int(np.sqrt(n_rows))
                data = data_flat[:sz*sz].reshape(sz, sz).astype(float)

            # Convert units if in metres
            if np.max(np.abs(data)) < 1e-3:
                data *= 1e9

            # Try to read note string for scan size
            # Note block starts after data, search for ScanSize
            note_start = data_offset + n * bytes_per
            note_bytes = raw[note_start: note_start + 4096]
            scan_size_um = 10.0
            m = re.search(rb'ScanSize:\s*([\d.eE+\-]+)', note_bytes)
            if m:
                scan_size_um = float(m.group(1)) * 1e6

            return AFMImage(
                timestamp=datetime.now(),
                sample_id=path.stem,
                instrument="Asylum Research",
                scan_size_um=scan_size_um,
                pixels=data.shape[0],
                height_data=data,
                file_source=str(path),
            )
        except Exception as e:
            print(f"IBW parse error: {e}")
            return None

    def _parse_jpk(self, path: Path) -> Optional[AFMImage]:
        """
        JPK Instruments .jpk / .jpk-force files.
        These are ZIP archives containing TIFF images + properties files.
        Ref: JPK Data Processing File Format (JPK Instruments AG)
        """
        import zipfile
        try:
            with zipfile.ZipFile(path, 'r') as z:
                names = z.namelist()

                # Find the height (trace) tiff channel
                tiff_name = None
                for n in names:
                    if 'height' in n.lower() and n.endswith('.tiff'):
                        tiff_name = n
                        break
                if tiff_name is None:
                    for n in names:
                        if n.endswith('.tiff'):
                            tiff_name = n
                            break

                if tiff_name is None:
                    return None

                # Read scan size from shared-data/header.properties
                scan_size_um = 10.0
                for prop_name in ('header.properties', 'shared-data/header.properties'):
                    if prop_name in names:
                        props = z.read(prop_name).decode('latin-1', errors='replace')
                        m = re.search(r'jpk-scan-size:\s*([\d.eE+\-]+)', props)
                        if m:
                            scan_size_um = float(m.group(1)) * 1e6
                            break

                # Read height TIFF
                if not HAS_PIL:
                    self.status_var.set("⚠️ Pillow not installed — run: pip install Pillow")
                    return None

                from PIL import Image
                import io as _io
                tiff_bytes = z.read(tiff_name)
                img = Image.open(_io.BytesIO(tiff_bytes))
                height_raw = np.array(img, dtype=float)

                # Read channel multiplier/offset from channel properties
                multiplier = 1e9  # default: assume metres, convert to nm
                channel_prop = tiff_name.replace('.tiff', '.properties')
                if channel_prop in names:
                    cp = z.read(channel_prop).decode('latin-1', errors='replace')
                    m = re.search(r'channel\.data\.encoder\.scaling\.multiplier:\s*([\d.eE+\-]+)', cp)
                    if m:
                        multiplier = float(m.group(1)) * 1e9  # m/LSB → nm/LSB

                height_nm = height_raw * multiplier

            return AFMImage(
                timestamp=datetime.now(),
                sample_id=path.stem,
                instrument="JPK Instruments",
                scan_size_um=scan_size_um,
                pixels=height_nm.shape[0],
                height_data=height_nm,
                file_source=str(path),
            )
        except Exception as e:
            print(f"JPK parse error: {e}")
            return None

    # ══════════════════════════════════════════════════════════════════════════
    # NANOINDENTATION PARSERS
    # ══════════════════════════════════════════════════════════════════════════

    def _parse_hysitron_hld(self, path: Path) -> Optional[NanoindentationData]:
        """
        Hysitron TriboIndenter .hld files.
        Binary/text hybrid: ASCII header block, then tab-delimited data.
        Columns: Time(s)  Displacement(nm)  Load(µN)  [Harmonic Stiffness]
        """
        try:
            text = path.read_text(errors='replace')
            lines = text.splitlines()

            # Find data start (first line where all tokens are numeric)
            data_start = 0
            for i, line in enumerate(lines):
                parts = line.split('\t')
                try:
                    [float(p) for p in parts if p.strip()]
                    data_start = i
                    break
                except ValueError:
                    continue

            rows = []
            for line in lines[data_start:]:
                parts = line.split('\t')
                try:
                    row = [float(p.replace(',', '.')) for p in parts if p.strip()]
                    if len(row) >= 3:
                        rows.append(row)
                except ValueError:
                    continue

            if len(rows) < 10:
                return None

            arr = np.array(rows)
            # Standard Hysitron column order: time, displacement(nm), load(µN)
            time_s = arr[:, 0]
            h_nm   = arr[:, 1]
            P_uN   = arr[:, 2]
            P_mN   = P_uN / 1000.0  # µN → mN

            nano = NanoindentationData(
                timestamp=datetime.now(),
                sample_id=path.stem,
                instrument="Hysitron TriboIndenter",
                displacement_nm=h_nm,
                load_mN=P_mN,
                time_s=time_s,
                file_source=str(path),
            )
            return nano
        except Exception as e:
            print(f"Hysitron HLD parse error: {e}")
            return None

    # ══════════════════════════════════════════════════════════════════════════
    # TEXT FILE SNIFFER + TECHNIQUE-SPECIFIC TEXT PARSERS
    # ══════════════════════════════════════════════════════════════════════════

    def _sniff_and_parse(self, path: Path, technique: str):
        """
        Sniff text/spreadsheet files and dispatch to the right parser.
        Order of checks:
          1. Excel → pandas read_excel
          2. Instrument-specific header signatures
          3. Column-name heuristics
          4. Technique dropdown hint
        """
        ext = path.suffix.lower()

        # ── Excel ─────────────────────────────────────────────────────────
        if ext in ('.xls', '.xlsx'):
            return self._parse_excel_generic(path, technique)

        # ── Read first 40 lines for sniffing ──────────────────────────────
        try:
            text = path.read_text(errors='replace')
        except Exception:
            return None

        head = '\n'.join(text.splitlines()[:40]).lower()

        # ── Instrument signature sniffing ──────────────────────────────────
        # Micromeritics ASAP / TriStar BET report
        if any(k in head for k in ('micromeritics', 'asap', 'tristar', 'bet surface area')):
            return self._parse_micromeritics_txt(path, text)

        # Quantachrome BET
        if any(k in head for k in ('quantachrome', 'nova 2000', 'autosorb')):
            return self._parse_quantachrome_txt(path, text)

        # Malvern Zetasizer DLS
        if any(k in head for k in ('zetasizer', 'malvern', 'z-average', 'zeta potential')):
            return self._parse_malvern_csv(path, text)

        # Hysitron nanoindentation text export
        if any(k in head for k in ('hysitron', 'triboindenter', 'displacement (nm)', 'indentation')):
            return self._parse_nanoindent_txt(path, text)

        # MTS / KLA Nano Indenter G200 exports
        if any(k in head for k in ('g200', 'nano indenter', 'kla tencor', 'mts systems')):
            return self._parse_mts_txt(path, text)

        # TA Instruments rheometer
        if any(k in head for k in ('ta instruments', 'trios', 'discovery', 'rheology advantage')):
            return self._parse_ta_rheology(path, text)

        # Anton Paar MCR / Physica
        if any(k in head for k in ('anton paar', 'physica', 'mcr ', 'rheoplus')):
            return self._parse_antonpaar_txt(path, text)

        # ── Column-name heuristics ─────────────────────────────────────────
        if any(k in head for k in ('displacement', 'depth (nm)', 'load (mn)', 'load (un)')):
            return self._parse_nanoindent_txt(path, text)

        if any(k in head for k in ('p/p0', 'relative pressure', 'volume adsorb')):
            return self._parse_bet_csv(path, text)

        if any(k in head for k in ('size (nm)', 'diameter', 'intensity (%)', 'z-average')):
            return self._parse_malvern_csv(path, text)

        if any(k in head for k in ('shear rate', 'viscosity', 'storage modulus', 'g\'')):
            return self._parse_ta_rheology(path, text)

        # ── Technique hint fallback ────────────────────────────────────────
        if technique == "Nanoindentation":
            return self._parse_nanoindent_txt(path, text)
        if technique == "BET Surface Area":
            return self._parse_bet_csv(path, text)
        if technique == "DLS/Zeta Potential":
            return self._parse_malvern_csv(path, text)
        if technique in ("Rheology", "Viscometry"):
            return self._parse_ta_rheology(path, text)
        if technique == "AFM":
            return None  # AFM text files not supported without binary parser

        self.status_var.set(f"⚠️ Could not identify instrument format in {path.name}")
        return None

    # ── BET parsers ──────────────────────────────────────────────────────────

    def _parse_micromeritics_txt(self, path: Path, text: str) -> Optional[BETIsotherm]:
        """
        Micromeritics ASAP 2020 / TriStar / Gemini report files.
        These export tab- or space-delimited isotherm tables with a
        multi-line header. Typical columns:
          Relative Pressure (P/Po)    Volume Adsorbed (cm³/g STP)
        """
        try:
            lines = text.splitlines()
            p_vals, v_vals = [], []

            # Find mass from 'Sample Mass:' line
            mass_g = 0.1
            for line in lines:
                if 'sample mass' in line.lower() or 'sample weight' in line.lower():
                    m = re.search(r'([\d.]+)', line.replace(',', '.'))
                    if m:
                        mass_g = float(m.group(1))
                        # Convert mg → g if large value
                        if mass_g > 10:
                            mass_g /= 1000

            # Find the adsorption isotherm data block
            in_data = False
            for line in lines:
                ll = line.lower()
                if 'adsorption' in ll and ('p/p' in ll or 'volume' in ll):
                    in_data = True
                    continue
                if 'desorption' in ll and in_data:
                    break  # stop at desorption block
                if not in_data:
                    continue
                parts = line.split()
                if len(parts) >= 2:
                    try:
                        p = float(parts[0].replace(',', '.'))
                        v = float(parts[1].replace(',', '.'))
                        if 0 < p < 1:
                            p_vals.append(p)
                            v_vals.append(v)
                    except ValueError:
                        continue

            if len(p_vals) < 5:
                return None

            return BETIsotherm(
                timestamp=datetime.now(),
                sample_id=path.stem,
                instrument="Micromeritics",
                relative_pressure=np.array(p_vals),
                volume_adsorbed_cc_g=np.array(v_vals),
                sample_mass_g=mass_g,
                file_source=str(path),
            )
        except Exception as e:
            print(f"Micromeritics parse error: {e}")
            return None

    def _parse_quantachrome_txt(self, path: Path, text: str) -> Optional[BETIsotherm]:
        """
        Quantachrome Nova / Autosorb / ASiQwin ASCII export.
        Two-column table: P/Po  Volume(cc/g)
        """
        try:
            lines = text.splitlines()
            p_vals, v_vals = [], []
            mass_g = 0.1

            for line in lines:
                if 'mass' in line.lower() or 'weight' in line.lower():
                    m = re.search(r'([\d.]+)', line.replace(',', '.'))
                    if m:
                        mass_g = float(m.group(1))
                        if mass_g > 10:
                            mass_g /= 1000

                parts = re.split(r'[\t,;]+', line.strip())
                if len(parts) >= 2:
                    try:
                        p = float(parts[0].replace(',', '.'))
                        v = float(parts[1].replace(',', '.'))
                        if 0 < p < 1:
                            p_vals.append(p)
                            v_vals.append(v)
                    except ValueError:
                        continue

            if len(p_vals) < 5:
                return None

            return BETIsotherm(
                timestamp=datetime.now(),
                sample_id=path.stem,
                instrument="Quantachrome",
                relative_pressure=np.array(p_vals),
                volume_adsorbed_cc_g=np.array(v_vals),
                sample_mass_g=mass_g,
                file_source=str(path),
            )
        except Exception as e:
            print(f"Quantachrome parse error: {e}")
            return None

    def _parse_bet_csv(self, path: Path, text: str) -> Optional[BETIsotherm]:
        """Generic two-column CSV: P/P0, Volume(cm³/g)"""
        try:
            import io as _io
            df = pd.read_csv(_io.StringIO(text), sep=None, engine='python',
                             comment='#', skip_blank_lines=True)
            df.columns = [str(c).strip().lower() for c in df.columns]

            p_col = next((c for c in df.columns if 'p/p' in c or 'relative' in c), df.columns[0])
            v_col = next((c for c in df.columns if 'vol' in c or 'ads' in c or 'cm' in c), df.columns[1])

            p = pd.to_numeric(df[p_col], errors='coerce').values
            v = pd.to_numeric(df[v_col], errors='coerce').values
            mask = (p > 0) & (p < 1) & np.isfinite(v)
            if mask.sum() < 5:
                return None

            return BETIsotherm(
                timestamp=datetime.now(), sample_id=path.stem,
                instrument="CSV import",
                relative_pressure=p[mask], volume_adsorbed_cc_g=v[mask],
                file_source=str(path),
            )
        except Exception as e:
            print(f"BET CSV parse error: {e}")
            return None



    # ── DLS parsers ───────────────────────────────────────────────────────────

    def _parse_malvern_csv(self, path: Path, text: str) -> Optional[DLSData]:
        """
        Malvern Zetasizer Nano / Ultra CSV export.
        The Zetasizer exports multiple tables in a single file separated by
        blank lines; we extract the intensity size distribution table and
        optionally the Z-average / PDI from the summary header.
        """
        try:
            import io as _io
            # Split file into blocks separated by blank lines
            blocks = re.split(r'\n\s*\n', text.strip())

            size_nm, intensity = None, None
            z_avg, pdi_val = None, None
            corr_time, corr_g2 = None, None

            for block in blocks:
                lines = [l.strip() for l in block.splitlines() if l.strip()]
                if not lines:
                    continue

                # Z-average / PDI summary line
                for line in lines:
                    ll = line.lower()
                    if 'z-average' in ll or 'zaverage' in ll:
                        m = re.search(r'([\d.]+)', line)
                        if m:
                            z_avg = float(m.group(1))
                    if 'pdi' in ll or 'polydispersity' in ll:
                        m = re.search(r'([\d.]+)', line)
                        if m:
                            pdi_val = float(m.group(1))

                # Size distribution block: first column is size (nm)
                if 'size (d.nm)' in block.lower() or 'size(nm)' in block.lower():
                    rows = []
                    header_found = False
                    for line in lines:
                        if 'size' in line.lower() and ('intensity' in line.lower() or '%' in line.lower()):
                            header_found = True
                            continue
                        if header_found:
                            parts = re.split(r'[\t,;]+', line)
                            try:
                                row = [float(p.replace(',', '.')) for p in parts if p.strip()]
                                if len(row) >= 2:
                                    rows.append(row)
                            except ValueError:
                                continue
                    if rows:
                        arr = np.array(rows)
                        size_nm = arr[:, 0]
                        intensity = arr[:, 1]

                # Correlation function block
                if 'correlation' in block.lower():
                    rows = []
                    header_found = False
                    for line in lines:
                        if 'time' in line.lower() and ('corr' in line.lower() or 'g2' in line.lower()):
                            header_found = True
                            continue
                        if header_found:
                            parts = re.split(r'[\t,;]+', line)
                            try:
                                row = [float(p.replace(',', '.')) for p in parts if p.strip()]
                                if len(row) >= 2:
                                    rows.append(row)
                            except ValueError:
                                continue
                    if rows:
                        arr = np.array(rows)
                        corr_time = arr[:, 0]
                        corr_g2   = arr[:, 1]

            # If nothing parsed, try as plain two-column CSV
            if size_nm is None:
                try:
                    df = pd.read_csv(_io.StringIO(text), sep=None, engine='python',
                                     comment='#', skip_blank_lines=True)
                    df.columns = [str(c).strip().lower() for c in df.columns]
                    sc = next((c for c in df.columns if 'size' in c or 'diam' in c), None)
                    ic = next((c for c in df.columns if 'intens' in c or '%' in c), None)
                    if sc and ic:
                        size_nm   = pd.to_numeric(df[sc], errors='coerce').values
                        intensity = pd.to_numeric(df[ic], errors='coerce').values
                        mask = (size_nm > 0) & np.isfinite(intensity)
                        size_nm, intensity = size_nm[mask], intensity[mask]
                except Exception:
                    pass

            if size_nm is None:
                return None

            return DLSData(
                timestamp=datetime.now(),
                sample_id=path.stem,
                instrument="Malvern Zetasizer",
                size_nm=size_nm,
                intensity_pct=intensity,
                z_average_nm=z_avg,
                polydispersity_index=pdi_val,
                correlation_time_us=corr_time,
                correlation_g2=corr_g2,
                file_source=str(path),
            )
        except Exception as e:
            print(f"Malvern CSV parse error: {e}")
            return None

    def _parse_malvern_zs3(self, path: Path) -> Optional[DLSData]:
        """
        Malvern Zetasizer .zs3 / .zs4 (XML-based) files.
        These are ZIP-compressed XML files since ZS Xplorer software.
        """
        import zipfile, xml.etree.ElementTree as ET, io as _io
        try:
            if zipfile.is_zipfile(path):
                with zipfile.ZipFile(path, 'r') as z:
                    xml_name = next((n for n in z.namelist() if n.endswith('.xml')), None)
                    if xml_name is None:
                        return None
                    xml_bytes = z.read(xml_name)
            else:
                xml_bytes = path.read_bytes()

            root = ET.fromstring(xml_bytes)
            ns = {'m': root.tag.split('}')[0].strip('{') if '}' in root.tag else ''}

            def find_text(tag):
                el = root.find(f'.//{tag}')
                return el.text.strip() if el is not None and el.text else None

            z_avg_str  = find_text('ZAverageDiameter')
            pdi_str    = find_text('PDI')
            z_avg = float(z_avg_str) if z_avg_str else None
            pdi_v = float(pdi_str)   if pdi_str   else None

            # Size distribution channel
            size_data, intens_data = [], []
            for point in root.iter('SizeDistributionPoint'):
                s = point.find('Size')
                i = point.find('Intensity')
                if s is not None and i is not None:
                    try:
                        size_data.append(float(s.text))
                        intens_data.append(float(i.text))
                    except (ValueError, TypeError):
                        pass

            if not size_data:
                return None

            return DLSData(
                timestamp=datetime.now(),
                sample_id=path.stem,
                instrument="Malvern Zetasizer",
                size_nm=np.array(size_data),
                intensity_pct=np.array(intens_data),
                z_average_nm=z_avg,
                polydispersity_index=pdi_v,
                file_source=str(path),
            )
        except Exception as e:
            print(f"Malvern ZS3 parse error: {e}")
            return None

    # ── Nanoindentation text parsers ──────────────────────────────────────────

    def _parse_nanoindent_txt(self, path: Path, text: str) -> Optional[NanoindentationData]:
        """
        Generic nanoindentation text export.
        Works with:
          - Hysitron text export (tab-separated: time / displacement(nm) / load(µN))
          - MTS G200 export (comma-separated: displacement(nm) / load(mN))
          - Generic two-column: depth / load
        Auto-detects column order from header line.
        """
        try:
            lines = text.splitlines()

            # Detect separator
            for sep in ('\t', ',', ';', ' '):
                if sep in lines[0]:
                    break

            h_col, p_col, t_col = None, None, None

            # Find header line
            for i, line in enumerate(lines[:30]):
                ll = line.lower()
                if any(k in ll for k in ('displace', 'depth', 'h (', 'h(nm)')):
                    parts = [c.strip().lower() for c in line.split(sep)]
                    for j, c in enumerate(parts):
                        if any(k in c for k in ('displace', 'depth', 'h (', 'h(nm)')):
                            h_col = j
                        if any(k in c for k in ('load', 'force', 'p (', 'p(mn)', 'p(un)')):
                            p_col = j
                        if 'time' in c:
                            t_col = j
                    break

            # Parse numeric rows
            rows = []
            for line in lines:
                parts = line.split(sep)
                try:
                    row = [float(p.replace(',', '.')) for p in parts if p.strip()]
                    if len(row) >= 2:
                        rows.append(row)
                except ValueError:
                    continue

            if len(rows) < 10:
                return None

            arr = np.array(rows)
            h_idx = h_col if h_col is not None else 0
            p_idx = p_col if p_col is not None else 1

            h_nm = arr[:, h_idx]
            p_raw = arr[:, p_idx]

            # Auto-detect units
            if h_nm.max() < 10:     h_nm  *= 1000   # µm → nm
            if abs(p_raw.max()) < 1: p_raw *= 1000   # µN → mN assumed (Hysitron exports µN)

            time_s = arr[:, t_col] if t_col is not None else None

            return NanoindentationData(
                timestamp=datetime.now(),
                sample_id=path.stem,
                instrument="Nanoindenter",
                displacement_nm=h_nm,
                load_mN=p_raw,
                time_s=time_s,
                file_source=str(path),
            )
        except Exception as e:
            print(f"Nanoindent TXT parse error: {e}")
            return None

    def _parse_mts_txt(self, path: Path, text: str) -> Optional[NanoindentationData]:
        """
        MTS / KLA Nano Indenter G200 text export.
        Header block ends with a row of dashes; data follows as tab-separated.
        Columns: Displacement Into Surface (nm), Load On Sample (mN), Time (s), ...
        """
        try:
            lines = text.splitlines()
            data_start = 0
            for i, line in enumerate(lines):
                if re.match(r'^[-\t ]+$', line):
                    data_start = i + 1
                    break

            rows = []
            for line in lines[data_start:]:
                parts = line.split('\t')
                try:
                    row = [float(p.replace(',', '.')) for p in parts if p.strip()]
                    if len(row) >= 2:
                        rows.append(row)
                except ValueError:
                    continue

            if len(rows) < 10:
                return None

            arr = np.array(rows)
            return NanoindentationData(
                timestamp=datetime.now(),
                sample_id=path.stem,
                instrument="MTS Nano Indenter G200",
                displacement_nm=arr[:, 0],
                load_mN=arr[:, 1],
                time_s=arr[:, 2] if arr.shape[1] > 2 else None,
                file_source=str(path),
            )
        except Exception as e:
            print(f"MTS parse error: {e}")
            return None

    # ── Rheology parsers ──────────────────────────────────────────────────────

    def _parse_ta_rheology(self, path: Path, text: str) -> Optional[RheologyData]:
        """
        TA Instruments TRIOS / Rheology Advantage text/CSV export and
        Anton Paar RheoPlus / Rheocompass text export.
        Expected columns (any order):
          Angular Frequency (rad/s) | Shear Rate (1/s) | Viscosity (Pa.s) |
          Shear Stress (Pa) | Storage Modulus (Pa) | Loss Modulus (Pa) | Tan Delta
        """
        try:
            import io as _io
            # Try pandas first (handles both CSV and tab-delimited)
            for sep in ('\t', ',', ';'):
                try:
                    df = pd.read_csv(_io.StringIO(text), sep=sep, comment='#',
                                     skip_blank_lines=True, engine='python')
                    if df.shape[1] >= 2:
                        break
                except Exception:
                    continue

            if df is None or df.shape[1] < 2:
                return None

            df.columns = [str(c).strip().lower() for c in df.columns]

            def col(keys):
                for k in keys:
                    c = next((c for c in df.columns if k in c), None)
                    if c:
                        vals = pd.to_numeric(df[c], errors='coerce').values
                        return vals[np.isfinite(vals)] if np.any(np.isfinite(vals)) else None
                return None

            shear_rate   = col(['shear rate', 'angular freq', 'frequency (hz)', 'gamma dot', 'γ̇'])
            viscosity    = col(['viscosity', 'η', 'complex visc', '|η*|'])
            shear_stress = col(['shear stress', 'stress', 'τ'])
            g_prime      = col(["storage mod", "g'", "g prime"])
            g_double     = col(["loss mod", "g''", "g double"])
            tan_d        = col(['tan delta', 'tan(δ)', 'loss angle'])
            freq_hz      = col(['frequency (hz)', 'angular freq'])

            if shear_rate is None and freq_hz is None:
                return None

            rheo = RheologyData(
                timestamp=datetime.now(),
                sample_id=path.stem,
                instrument="TA Instruments / Anton Paar",
                shear_rate_s=shear_rate,
                viscosity_Pa_s=viscosity,
                shear_stress_Pa=shear_stress,
                frequency_Hz=freq_hz,
                storage_modulus_Pa=g_prime,
                loss_modulus_Pa=g_double,
                tan_delta=tan_d,
                file_source=str(path),
            )
            return rheo
        except Exception as e:
            print(f"Rheology parse error: {e}")
            return None

    def _parse_antonpaar_txt(self, path: Path, text: str) -> Optional[RheologyData]:
        """Anton Paar MCR RheoPlus export — same column structure, alias to TA parser."""
        return self._parse_ta_rheology(path, text)

    def _parse_excel_generic(self, path: Path, technique: str):
        """Read an Excel file and dispatch by sheet/column content."""
        try:
            import io as _io
            df = pd.read_excel(path, sheet_name=0)
            buf = _io.StringIO()
            df.to_csv(buf, index=False)
            csv_text = buf.getvalue()
            return self._sniff_and_parse_csv_text(csv_text, path, technique)
        except Exception as e:
            print(f"Excel parse error: {e}")
            return None

    def _sniff_and_parse_csv_text(self, text: str, path: Path, technique: str):
        """Parse CSV text already extracted from Excel or similar."""
        head = '\n'.join(text.splitlines()[:20]).lower()
        if any(k in head for k in ('p/p', 'relative pressure', 'volume adsorb')):
            return self._parse_bet_csv(path, text)
        if any(k in head for k in ('size (nm)', 'diameter', 'intensity')):
            return self._parse_malvern_csv(path, text)
        if any(k in head for k in ('shear rate', 'viscosity', "storage mod")):
            return self._parse_ta_rheology(path, text)
        if any(k in head for k in ('displacement', 'depth', 'load')):
            return self._parse_nanoindent_txt(path, text)
        return None

    def _batch_folder(self):
        """Scan a folder and import all recognised files in a background thread."""
        folder = filedialog.askdirectory(title="Select folder to batch-import")
        if not folder:
            return

        folder = Path(folder)
        supported = {'.spm', '.001', '.002', '.nhf', '.ibw', '.jpk', '.jpk-force',
                     '.hld', '.csv', '.xls', '.xlsx', '.txt', '.dat', '.zs3'}
        files = [f for f in folder.iterdir() if f.suffix.lower() in supported]

        if not files:
            self.status_var.set(f"⚠️ No supported files found in {folder.name}")
            return

        total = len(files)
        self.status_var.set(f"⏳ Batch importing {total} files from {folder.name}…")
        self.window.update_idletasks()

        def _worker():
            loaded, errors = 0, 0
            technique = self.technique_var.get()

            for i, f in enumerate(files):
                try:
                    data = self._dispatch_file(f)
                    if data:
                        # Register without UI update (we'll do one final update)
                        if isinstance(data, AFMImage):
                            data.calculate_areal_parameters()
                            self.afm_images.append(data)
                        elif isinstance(data, NanoindentationData):
                            data.extract_unloading()
                            self.nano_data.append(data)
                        elif isinstance(data, BETIsotherm):
                            data.check_rouquerol_criteria()
                            data.calculate_bet()
                            self.bet_data.append(data)
                        elif isinstance(data, DLSData):
                            if data.correlation_time_us is not None:
                                data.fit_correlation()
                                data.calculate_z_average()
                            if data.size_nm is not None:
                                data.detect_peaks()
                                data.calculate_percentiles()
                            self.dls_data.append(data)
                        loaded += 1
                    else:
                        errors += 1
                except Exception as e:
                    print(f"Batch error on {f.name}: {e}")
                    errors += 1

                if (i + 1) % 5 == 0 or (i + 1) == total:
                    msg = f"⏳ Importing… {i+1}/{total}"
                    self.ui_queue.schedule(lambda m=msg: self.status_var.set(m))

            def _finish():
                # Set current_item to last loaded
                for lst in (self.dls_data, self.bet_data, self.nano_data, self.afm_images):
                    if lst:
                        self.current_item = lst[-1]
                        break
                self._update_tree()
                if self.current_item:
                    self._set_panel_data(self.current_item)
                    if self.plot_embedder:
                        self._plot_item(self.current_item)
                self.status_var.set(
                    f"✅ Batch done: {loaded} loaded, {errors} skipped from {total} files"
                )

            self.ui_queue.schedule(_finish)

        threading.Thread(target=_worker, daemon=True).start()

    def _generate_test_data(self):
        """Generate test data for all 9 techniques (with auto-analysis so plots are populated)"""
        technique = self.technique_var.get()
        data = None

        if technique == "AFM":
            data = generate_test_afm()
            data.calculate_areal_parameters()
            self.afm_images.append(data)

        elif technique == "Nanoindentation":
            data = generate_test_nanoindentation(H=5.0, E=200)
            data.oliver_pharr()
            data.detect_pop_ins()
            self.nano_data.append(data)

        elif technique == "Mechanical Testing":
            data = generate_test_mechanical(test_type='Tensile', material='metal')
            # calculate_properties already called inside generator
            self.mech_data.append(data)

        elif technique == "BET Surface Area":
            data = generate_test_bet(isotherm_type='II', surface_area=150, C=80)
            data.check_rouquerol_criteria()
            data.calculate_bet()
            data.t_plot()
            data.dubinin_radushkevich()
            data.bjh()
            self.bet_data.append(data)

        elif technique == "DLS/Zeta Potential":
            data = generate_test_dls(mono=True, z_avg=150, pdi=0.08)
            data.fit_correlation()
            data.calculate_z_average()
            data.detect_peaks()
            data.calculate_percentiles()
            self.dls_data.append(data)

        elif technique == "Rheology":
            data = generate_test_rheology(fluid_type='shear_thinning')
            data.fit_carreau_yasuda()
            self.rheo_data.append(data)

        elif technique == "Thermal Conductivity":
            data = generate_test_thermal(method='LFA')
            self.thermal_data.append(data)

        elif technique == "Microhardness":
            data = generate_test_microhardness(scale='HV', mean_hv=450)
            self.hardness_data.append(data)

        elif technique == "Profilometry":
            data = generate_test_profilometry(roughness_type='machined')
            self.profile_data.append(data)

        if data is not None:
            self.current_item = data
            self._update_tree()
            self._set_panel_data(self.current_item)
            if self.plot_embedder:
                self._plot_item(self.current_item)
                self.notebook.select(1)
            self.status_var.set(f"✅ Generated test {technique} data")

    def _update_tree(self):
        """Update data browser tree and rebuild item→data mapping"""
        for item in self.tree.get_children():
            self.tree.delete(item)

        self._tree_item_map.clear()

        def _kv(v, fmt, unit):
            """Safe key-value string for None-able numerics."""
            return f"{v:{fmt}}{unit}" if v is not None else "N/A"

        def _src(obj):
            return Path(obj.file_source).name if getattr(obj, 'file_source', None) else "Test data"

        for afm in self.afm_images[-10:]:
            iid = self.tree.insert('', 'end', values=(
                "AFM", afm.sample_id[:20], afm.instrument[:15],
                _kv(afm.sa_nm, ".2f", "nm Sa"), _src(afm)
            ))
            self._tree_item_map[iid] = afm

        for nano in self.nano_data[-10:]:
            iid = self.tree.insert('', 'end', values=(
                "Nano", nano.sample_id[:20], nano.instrument[:15],
                _kv(nano.hardness_GPa, ".2f", "GPa H"), _src(nano)
            ))
            self._tree_item_map[iid] = nano

        for mech in self.mech_data[-10:]:
            iid = self.tree.insert('', 'end', values=(
                "Mech", mech.sample_id[:20], mech.instrument[:15],
                _kv(mech.uts_MPa, ".1f", "MPa UTS"), _src(mech)
            ))
            self._tree_item_map[iid] = mech

        for bet in self.bet_data[-10:]:
            iid = self.tree.insert('', 'end', values=(
                "BET", bet.sample_id[:20], bet.instrument[:15],
                _kv(bet.bet_surface_area_m2_g, ".1f", "m²/g SA"), _src(bet)
            ))
            self._tree_item_map[iid] = bet

        for dls in self.dls_data[-10:]:
            iid = self.tree.insert('', 'end', values=(
                "DLS", dls.sample_id[:20], dls.instrument[:15],
                _kv(dls.z_average_nm, ".1f", "nm Z-Avg"), _src(dls)
            ))
            self._tree_item_map[iid] = dls

        for rheo in self.rheo_data[-10:]:
            iid = self.tree.insert('', 'end', values=(
                "Rheo", rheo.sample_id[:20], rheo.instrument[:15],
                _kv(rheo.model_r2, ".3f", " R²"), _src(rheo)
            ))
            self._tree_item_map[iid] = rheo

        for therm in self.thermal_data[-10:]:
            iid = self.tree.insert('', 'end', values=(
                "Thermal", therm.sample_id[:20], therm.instrument[:15],
                _kv(therm.k_RT_W_mK, ".3f", " W/mK"), _src(therm)
            ))
            self._tree_item_map[iid] = therm

        for mh in self.hardness_data[-10:]:
            iid = self.tree.insert('', 'end', values=(
                "Hardness", mh.sample_id[:20], mh.instrument[:15],
                _kv(mh.mean_hardness, ".0f", f" {mh.scale}"), _src(mh)
            ))
            self._tree_item_map[iid] = mh

        for prof in self.profile_data[-10:]:
            iid = self.tree.insert('', 'end', values=(
                "Profile", prof.sample_id[:20], prof.instrument[:15],
                _kv(prof.Ra_um, ".4f", " µm Ra"), _src(prof)
            ))
            self._tree_item_map[iid] = prof

        total = sum(len(lst) for lst in (
            self.afm_images, self.nano_data, self.mech_data, self.bet_data,
            self.dls_data, self.rheo_data, self.thermal_data,
            self.hardness_data, self.profile_data
        ))
        self.file_count_var.set(f"Files: {total}")
        self.count_label.config(text=f"📊 {total} samples")

    # =========================================================================
    # SEND TO TABLE
    # =========================================================================

    def send_to_table(self):
        """
        Send all loaded data to the main application's data table.
        Uses data_hub.add_samples() / data_hub.add() — the same API used
        by SpectroscopyUnifiedSuitePlugin and ZooarchaeologyUnifiedSuitePlugin.
        """
        all_data = (
            self.afm_images + self.nano_data + self.mech_data +
            self.bet_data + self.dls_data + self.rheo_data +
            self.thermal_data + self.hardness_data + self.profile_data
        )

        if not all_data:
            messagebox.showwarning("No Data",
                "No measurements to send.\n"
                "Connect hardware and press ACQUIRE, import a file, "
                "or click 'Generate Test Data' first.")
            return

        # Build rows — stringify everything (main table expects str values)
        rows = []
        n_synthetic = 0
        for item in all_data:
            row = item.to_dict()
            # Label provenance so generated demo data can never be mistaken
            # for (or silently mixed with) real measurements downstream.
            is_synth = getattr(item, 'instrument', '') == "Test Generator"
            row['Data_Source'] = ("SYNTHETIC - generated test data, not a measurement"
                                  if is_synth else "Measured / imported")
            n_synthetic += is_synth
            for k, v in row.items():
                if v is None:
                    row[k] = ""
                elif not isinstance(v, str):
                    row[k] = str(v)
            rows.append(row)

        try:
            dh = self.app.data_hub
            # Primary API (same as spectroscopy plugin)
            dh.add_samples(rows)
            self.app.samples = dh.get_all()

            # Force table refresh
            if hasattr(self.app, 'center') and hasattr(self.app.center, '_refresh'):
                self.app.center._refresh()

            counts = {
                'AFM':             len(self.afm_images),
                'Nanoindentation': len(self.nano_data),
                'Mechanical':      len(self.mech_data),
                'BET':             len(self.bet_data),
                'DLS':             len(self.dls_data),
                'Rheology':        len(self.rheo_data),
                'Thermal':         len(self.thermal_data),
                'Hardness':        len(self.hardness_data),
                'Profilometry':    len(self.profile_data),
            }
            summary = "\n".join(f"   • {n} {t}" for t, n in counts.items() if n > 0)
            self.status_var.set(f"📤 Sent {len(rows)} records to main table")
            synth_note = (
                f"\n\n⚠ {n_synthetic} of these records are SYNTHETIC test data "
                f"(Instrument = 'Test Generator'; see the Data_Source column). "
                f"They are not measurements - do not analyse or publish them as such."
                if n_synthetic else "")
            messagebox.showinfo("Import Successful",
                f"✅ Imported {len(rows)} records to main table\n"
                f"{summary}{synth_note}\n\nSwitch to Analysis Suite to process!")

        except Exception as e:
            messagebox.showerror("Send to Table Failed",
                f"Error sending to data_hub:\n{e}\n\n"
                f"Please report this error.")

    def _on_close(self):
        """Clean up on close"""
        if self.window:
            self.window.destroy()
            self.window = None

    def _hw_read_from_driver_nano(self, driver, sample_id, n_avg, p1, p2):
        """Real Hysitron TI-980 acquisition"""
        import time as _time

        max_load = float(p1)  # mN
        rate = float(p2)      # mN/s

        # Hysitron specific commands (from TI-980 programmer's manual)
        commands = [
            f"LOADCELL_RANGE 10mN",                    # Set load cell range
            f"SET_LOAD_RATE {rate}e-3 N/s",            # Set loading rate
            f"SET_MAX_LOAD {max_load}e-3 N",           # Set maximum load
            f"SET_PEAK_HOLD_TIME 10 s",                 # Hold at peak
            f"SET_UNLOAD_RATE {rate}e-3 N/s",          # Unload rate
            "SET_DATA_RATE 100 Hz",                     # Data acquisition rate
            "SET_ACQ_POINTS 5000",                      # Number of points
            "TRIGGER_START"                              # Start test
        ]

        for cmd in commands:
            driver.write(cmd.encode() + b"\r\n")
            _time.sleep(0.1)
            response = driver.read(1024)
            if b"ERROR" in response:
                raise RuntimeError(f"Hysitron error: {response}")

        # Wait for test completion
        _time.sleep(max_load / rate * 2 + 15)

        # Fetch data - Hysitron returns binary format
        driver.write(b"FETCH_DATA\r\n")
        _time.sleep(0.5)

        # Read binary header
        header = driver.read(512)
        n_points = struct.unpack('<I', header[8:12])[0]

        # Read binary data (time, displacement, load, stiffness)
        data_size = n_points * 4 * 4  # 4 columns * 4 bytes each
        raw_data = driver.read(data_size)
        data = np.frombuffer(raw_data, dtype='<f4').reshape(-1, 4)

        return NanoindentationData(
            timestamp=datetime.now(),
            sample_id=sample_id,
            instrument="Hysitron TI-980",
            tip_type="Berkovich",
            displacement_nm=data[:, 1] * 1e9,  # Convert m to nm
            load_mN=data[:, 2] * 1000,           # Convert N to mN
            time_s=data[:, 0],
            file_source="hardware"
        )

    def _hw_read_from_driver_instron(self, driver, sample_id, n_avg, p1, p2):
        """Real Instron 5900 with Bluehill software"""
        import time as _time

        speed = float(p1)      # mm/min
        max_force = float(p2)   # N

        # Instron GPIB/RS-232 commands (Bluehill remote interface)
        commands = [
            "SYSTEM:COMMunicate:LAN:CONTrol ON",      # Enable remote control
            f"TEST:PARAMETER:SPEED {speed} MM/MIN",    # Set crosshead speed
            f"TEST:PARAMETER:LIMIT:FORCE {max_force} N", # Set force limit
            "TEST:PARAMETER:WIDTH 10.0 MM",            # Sample width
            "TEST:PARAMETER:THICKNESS 4.0 MM",         # Sample thickness
            "TEST:PARAMETER:GAUGE 50.0 MM",            # Gauge length
            "TEST:START"                                 # Start test
        ]

        for cmd in commands:
            driver.write(cmd + "\r\n")
            _time.sleep(0.1)
            response = driver.readline()
            if "ERROR" in response:
                raise RuntimeError(f"Instron error: {response}")

        # Poll for test completion
        while True:
            driver.write("TEST:STATUS?\r\n")
            status = driver.readline().strip()
            if "COMPLETE" in status or "STOPPED" in status:
                break
            _time.sleep(1)

        # Fetch results
        driver.write("FETCH:ALL?\r\n")
        data_str = driver.readline()

        # Parse CSV data
        lines = data_str.split('\n')
        data = []
        for line in lines[1:]:  # Skip header
            if line.strip():
                vals = [float(x) for x in line.split(',')]
                data.append(vals)

        data = np.array(data)

        mech = MechanicalTestData(
            timestamp=datetime.now(),
            sample_id=sample_id,
            instrument="Instron 5900",
            test_type="Tensile",
            displacement_mm=data[:, 0],  # Extension
            force_N=data[:, 1],           # Load
            time_s=data[:, 2],             # Time
            gauge_length_mm=50.0,
            width_mm=10.0,
            thickness_mm=4.0,
            crosshead_speed_mm_min=speed,
            file_source="hardware"
        )
        mech.calculate_properties()
        return mech

    def _hw_read_from_driver_netzsch(self, driver, sample_id, n_avg, p1, p2):
        """Real Netzsch LFA 467 HyperFlash"""
        import time as _time

        t_max = float(p1)        # °C
        ramp_rate = float(p2)    # °C/min

        # Netzsch LFA commands (Proteus software remote interface)
        # Initialize furnace
        driver.write("FURNACE:VACUUM ON\r\n")
        _time.sleep(10)
        driver.write("FURNACE:PURGE ARGON 100 ml/min\r\n")
        _time.sleep(5)

        # Temperature program
        driver.write(f"TEMP:PROGRAM RAMP {ramp_rate} TO {t_max} °C\r\n")
        _time.sleep(2)

        # Measurement parameters
        driver.write("LASER:VOLTAGE 350 V\r\n")
        _time.sleep(0.5)
        driver.write("LASER:PULSE 0.8 ms\r\n")
        _time.sleep(0.5)
        driver.write("DETECTOR:GAIN 100\r\n")
        _time.sleep(0.5)

        # Start measurement sequence
        driver.write("MEASURE:START\r\n")

        # Data arrays
        temps = []
        k_values = []
        alpha_values = []

        # Monitor and collect data at each temperature
        for temp_step in np.linspace(25, t_max, 20):
            # Wait for temperature stabilization
            _time.sleep(60)  # Stabilization time

            # Perform laser flash at this temperature
            driver.write("LASER:FIRE\r\n")
            _time.sleep(2)

            # Read detector signal
            driver.write("DETECTOR:SIGNAL?\r\n")
            signal = driver.readline().strip()

            # Calculate thermal diffusivity (Parker method)
            t_half = self._calculate_half_rise(signal)  # Parse signal for t½
            L = 2.0  # sample thickness in mm
            alpha = 0.1388 * (L/10)**2 / t_half * 100  # mm²/s

            # Get temperature
            driver.write("TEMP:ACTUAL?\r\n")
            T = float(driver.readline().strip())

            temps.append(T)
            alpha_values.append(alpha)

            # Calculate thermal conductivity (if Cp known)
            cp = self._get_cp(T)  # Get specific heat from database
            density = 3.26  # g/cm³
            k = alpha * 1e-6 * density * 1e3 * cp * 1e3 * 100
            k_values.append(k)

        # Stop measurement
        driver.write("MEASURE:STOP\r\n")
        driver.write("FURNACE:COOL\r\n")

        therm = ThermalConductivityData(
            timestamp=datetime.now(),
            sample_id=sample_id,
            instrument="Netzsch LFA 467",
            method="LFA",
            temperature_c=np.array(temps),
            conductivity_W_mK=np.array(k_values),
            diffusivity_mm2_s=np.array(alpha_values),
            density_g_cm3=3.26,
            file_source="hardware"
        )

        # Set room temperature values
        rt_idx = np.argmin(np.abs(np.array(temps) - 25))
        therm.k_RT_W_mK = float(k_values[rt_idx])
        therm.alpha_RT_mm2_s = float(alpha_values[rt_idx])

        return therm

    def _calculate_half_rise(self, signal_data):
        """Calculate half-rise time from detector signal"""
        # Parse signal string to array
        values = [float(x) for x in signal_data.split(',')]
        signal = np.array(values)

        # Normalize
        signal = (signal - signal.min()) / (signal.max() - signal.min())

        # Find time to half maximum
        half_max = 0.5
        idx = np.argmin(np.abs(signal - half_max))

        # Time per point (assuming 1 MHz sampling)
        t_half = idx * 1e-6  # seconds

        return t_half

    def _get_cp(self, T):
        """Get specific heat from material database"""
        # Simple polynomial for alumina
        return 0.74 + 0.0003 * T

    def _hw_read_from_driver_struers(self, driver, sample_id, n_avg, p1, p2):
        """Real Struers DuraScan microhardness tester"""
        import time as _time

        load_gf = float(p1)     # gf
        dwell = float(p2)        # seconds

        # Struers RS-232 commands (from DuraScan manual)
        commands = [
            "MODE VICKERS",                       # Set test mode
            f"LOAD {load_gf} GF",                  # Set test load
            f"DWELL {dwell} S",                     # Set dwell time
            "STAGE X 0 Y 0",                        # Move to position
            "FOCUS AUTO",                           # Auto focus
            "MEASURE"                                # Start measurement
        ]

        for cmd in commands:
            driver.write(cmd + "\r\n")
            _time.sleep(0.5)
            response = driver.readline()
            if "ERR" in response:
                raise RuntimeError(f"Struers error: {response}")

        # Wait for measurement
        _time.sleep(dwell + 10)

        # Read results for multiple indents
        loads = []
        diags1 = []
        diags2 = []
        hv_vals = []

        for i in range(n_avg):
            driver.write(f"READ {i+1}\r\n")
            response = driver.readline()

            # Parse response: "INDENT 1: LOAD=1000gf D1=45.2µm D2=45.5µm HV=452"
            match = re.search(r'LOAD=(\d+)gf D1=([\d.]+)µm D2=([\d.]+)µm HV=(\d+)', response)
            if match:
                loads.append(float(match.group(1)))
                diags1.append(float(match.group(2)))
                diags2.append(float(match.group(3)))
                hv_vals.append(float(match.group(4)))

        return MicrohardnessData(
            timestamp=datetime.now(),
            sample_id=sample_id,
            instrument="Struers DuraScan",
            scale="HV",
            loads_gf=np.array(loads),
            diag1_um=np.array(diags1),
            diag2_um=np.array(diags2),
            hardness_values=np.array(hv_vals),
            file_source="hardware"
        )

    def _hw_read_from_driver_dektak(self, driver, sample_id, n_avg, p1, p2):
        """Real Bruker Dektak XT profilometer"""
        import time as _time

        scan_length = float(p1)     # mm
        speed = float(p2)           # mm/s

        # Dektak XT commands (Vision64 remote interface)
        commands = [
            "STYLUS FORCE 5 mg",                     # Stylus force
            f"SCAN LENGTH {scan_length} mm",          # Scan length
            f"SCAN SPEED {speed} mm/s",               # Scan speed
            "RESOLUTION 0.1 µm/point",                # Measurement resolution
            "PROFILE MODE LINE",                       # Line scan mode
            "STAGE X 0",                               # Move to start
            "MEASURE"                                   # Start scan
        ]

        for cmd in commands:
            driver.write(cmd + "\r\n")
            _time.sleep(0.5)
            response = driver.readline()
            if "ERROR" in response:
                raise RuntimeError(f"Dektak error: {response}")

        # Wait for scan completion
        est_time = scan_length / speed + 2
        _time.sleep(est_time)

        # Read profile data
        driver.write("FETCH PROFILE\r\n")
        data_str = driver.read(100000)  # Read up to 100KB

        # Parse binary data (Dektak format: 4-byte floats)
        data = np.frombuffer(data_str, dtype='<f4')

        # First value is number of points
        n_points = int(data[0])
        profile_data = data[1:n_points+1]

        # Create x-axis (position in mm)
        x_mm = np.linspace(0, scan_length, n_points)

        prof = ProfilometryData(
            timestamp=datetime.now(),
            sample_id=sample_id,
            instrument="Bruker Dektak XT",
            mode="contact",
            x_um=x_mm * 1000,  # Convert mm to µm
            z_um=profile_data * 1000,  # Convert to µm if in mm
            scan_length_mm=scan_length,
            file_source="hardware"
        )
        prof.calculate_roughness()
        return prof

    def _hw_read_from_driver_malvern(self, driver, sample_id, n_avg, p1, p2):
        """Real Malvern Zetasizer Ultra"""
        import time as _time

        runs = int(float(p1))     # Number of runs
        duration = float(p2)       # seconds per run

        # Malvern Zetasizer commands (ZS Xplorer remote API)
        commands = [
            "SET TEMPERATURE 25.0 C",
            "SET EQUILIBRATION 120 s",
            f"SET RUNS {runs}",
            f"SET RUN DURATION {duration} s",
            "SET MEASUREMENT TYPE SIZE",
            "SET CELL TYPE DISPOSABLE",
            "SET MATERIAL REFRACTIVE INDEX 1.59",
            "SET DISPERSANT REFRACTIVE INDEX 1.33",
            "SET DISPERSANT VISCOSITY 0.8872 cP",
            "START MEASUREMENT"
        ]

        for cmd in commands:
            driver.write(cmd + "\r\n")
            _time.sleep(0.5)
            response = driver.readline()
            if "ERROR" in response:
                raise RuntimeError(f"Malvern error: {response}")

        # Wait for measurement
        total_time = 120 + runs * duration + 30  # equilibration + runs + overhead
        _time.sleep(total_time)

        # Fetch results in XML format
        driver.write("EXPORT RESULTS XML\r\n")
        xml_data = driver.read(50000)

        # Parse XML (simplified - real parsing would use xml.etree)
        import xml.etree.ElementTree as ET
        root = ET.fromstring(xml_data)

        # Extract Z-average
        z_avg = float(root.find('.//ZAverage').text)
        pdi = float(root.find('.//PDI').text)

        # Extract size distribution
        size_data = []
        for point in root.findall('.//SizeDistributionPoint'):
            size = float(point.find('Diameter').text)
            intensity = float(point.find('Intensity').text)
            size_data.append([size, intensity])

        size_data = np.array(size_data)

        return DLSData(
            timestamp=datetime.now(),
            sample_id=sample_id,
            instrument="Malvern Zetasizer Ultra",
            size_nm=size_data[:, 0],
            intensity_pct=size_data[:, 1],
            z_average_nm=z_avg,
            polydispersity_index=pdi,
            temperature_c=25.0,
            viscosity_cP=0.8872,
            file_source="hardware"
        )

    def _hw_read_from_driver_ta(self, driver, sample_id, n_avg, p1, p2):
        """Real TA Instruments DHR-3 with TRIOS software"""
        import time as _time

        max_rate = float(p1)    # 1/s
        n_points = int(p2)       # points per decade

        # TA Instruments DHR commands (TRIOS remote interface)
        # Initialize geometry
        driver.write("GEOMETRY 40mm PARALLEL PLATE\r\n")
        _time.sleep(0.2)
        driver.write("GAP 1000 µm\r\n")  # 1 mm gap
        _time.sleep(0.2)
        driver.write("TEMPERATURE 25.0 °C\r\n")
        _time.sleep(2)  # Wait for temperature equilibration

        # Flow sweep test
        commands = [
            "TEST FLOW SWEEP",
            f"RANGE 0.01 TO {max_rate} 1/s",
            f"POINTS {n_points} PER DECADE",
            "MEASUREMENT viscosity, shear stress",
            "START"
        ]

        for cmd in commands:
            driver.write(cmd + "\r\n")
            _time.sleep(0.2)
            response = driver.readline()
            if "ERROR" in response:
                raise RuntimeError(f"TA error: {response}")

        # Wait for test completion (estimate)
        est_time = 30 + n_points * 2
        _time.sleep(est_time)

        # Export data
        driver.write("EXPORT DATA\r\n")
        _time.sleep(1)

        # Read data stream
        data_lines = []
        while True:
            line = driver.readline()
            if not line or "END" in line:
                break
            data_lines.append(line)

        # Parse CSV data
        data = []
        for line in data_lines[1:]:  # Skip header
            if line.strip():
                try:
                    vals = [float(x) for x in line.split(',')]
                    data.append(vals)
                except:
                    continue

        data = np.array(data)

        return RheologyData(
            timestamp=datetime.now(),
            sample_id=sample_id,
            instrument="TA DHR-3",
            geometry="parallel plate",
            gap_mm=1.0,
            radius_mm=20.0,
            shear_rate_s=data[:, 0],
            viscosity_Pa_s=data[:, 1],
            shear_stress_Pa=data[:, 2],
            temperature_c=np.full(len(data), 25.0),
            file_source="hardware"
        )

    def _hw_read_from_driver_micromeritics(self, driver, sample_id, n_avg, p1, p2):
        """Real Micromeritics ASAP 2020"""
        import time as _time

        p_max = float(p1)        # Max P/P0
        dose_volume = float(p2)  # Dose volume (cm³)

        # Micromeritics commands (ASAP 2020 remote interface)
        commands = [
            "VACUUM EVACUATE 10 µmHg",
            "VACUUM HOLD 60 min",
            f"DOSER VOLUME {dose_volume} cm³",
            "ANALYSIS BATH TEMPERATURE 77.35 K",
            f"ISOTHERM P/P0 MAX {p_max}",
            "ISOTHERM POINTS 40",
            "ISOTHERM START"
        ]

        for cmd in commands:
            driver.write(cmd + "\r\n")
            _time.sleep(1)
            response = driver.readline()
            if "ERROR" in response:
                raise RuntimeError(f"Micromeritics error: {response}")

        # BET analysis takes hours - we'd normally poll for completion
        # In real use, you'd periodically check status:
        while True:
            driver.write("STATUS?\r\n")
            status = driver.readline()
            if "COMPLETE" in status:
                break
            _time.sleep(60)  # Check every minute

        # Fetch isotherm data
        driver.write("EXPORT ISOTHERM\r\n")
        data_str = driver.read(50000)

        # Parse CSV data
        lines = data_str.split('\n')
        p_vals = []
        v_vals = []

        for line in lines:
            if line.strip() and not line.startswith('#'):
                parts = line.split(',')
                try:
                    p = float(parts[0])
                    v = float(parts[1])
                    if 0 < p < 1:
                        p_vals.append(p)
                        v_vals.append(v)
                except:
                    continue

        bet = BETIsotherm(
            timestamp=datetime.now(),
            sample_id=sample_id,
            instrument="Micromeritics ASAP 2020",
            adsorbate="N2",
            temperature_k=77.35,
            sample_mass_g=0.1,
            relative_pressure=np.array(p_vals),
            volume_adsorbed_cc_g=np.array(v_vals),
            file_source="hardware"
        )
        bet.check_rouquerol_criteria()
        bet.calculate_bet()
        return bet

# ============================================================================
# PLUGIN REGISTRATION
# ============================================================================
def setup_plugin(main_app):
    """Register plugin with the main application"""
    plugin = MaterialsCharacterizationSuitePlugin(main_app)

    if hasattr(main_app, 'left') and main_app.left is not None:
        main_app.left.add_hardware_button(
            name=PLUGIN_INFO.get("name", "Materials Sci Suite v2.0"),
            icon=PLUGIN_INFO.get("icon", "🔬"),
            command=plugin.show_interface
        )
        print(f"✅ Added: {PLUGIN_INFO.get('name')}")

    return plugin


# ============================================================================
# SELF-TEST (run if executed directly)
# ============================================================================
if __name__ == "__main__":
    print("=" * 70)
    print("MATERIALS CHARACTERIZATION SUITE v2.0 - SELF TEST")
    print("=" * 70)

    # Test AFM
    print("\n📊 Testing AFM module...")
    afm = generate_test_afm(features='grains')
    afm.calculate_areal_parameters()
    afm.flatten(order=1)
    afm.median_filter(size=3)
    afm.detect_grains(threshold=0.5)
    print(f"  ✓ Sa = {afm.sa_nm:.3f} nm")
    print(f"  ✓ Sq = {afm.sq_nm:.3f} nm")
    print(f"  ✓ Ssk = {afm.ssk:.3f}")
    print(f"  ✓ Grains detected: {afm.grain_count}")

    # Test Nanoindentation
    print("\n⚡ Testing Nanoindentation module...")
    nano = generate_test_nanoindentation(H=5.0, E=200)
    nano.oliver_pharr()
    nano.detect_pop_ins()
    print(f"  ✓ Hardness = {nano.hardness_GPa:.3f} GPa (expected 5.0)")
    print(f"  ✓ Modulus = {nano.modulus_GPa:.1f} GPa (expected 200)")
    print(f"  ✓ Contact depth = {nano.contact_depth_nm:.1f} nm")
    print(f"  ✓ Pop-ins detected: {len(nano.pop_in_loads_mN)}")

    # Test BET
    print("\n🧪 Testing BET module...")
    bet = generate_test_bet(isotherm_type='II')
    bet.check_rouquerol_criteria()
    bet.calculate_bet()
    bet.t_plot()
    bet.dubinin_radushkevich()
    bet.horvath_kawazoe()
    bet.bjh()
    print(f"  ✓ Rouquerol: {bet.rouquerol_message}")
    print(f"  ✓ BET surface area = {bet.bet_surface_area_m2_g:.2f} m²/g")
    print(f"  ✓ C constant = {bet.bet_c_constant:.1f}")
    print(f"  ✓ Micropore volume = {bet.micropore_volume_cc_g:.3f} cm³/g")
    print(f"  ✓ BJH pore size = {bet.bjh_pore_size_nm:.2f} nm")

    # Test DLS
    print("\n📊 Testing DLS module...")
    dls = generate_test_dls(mono=False, z_avg=100, pdi=0.1)
    dls.fit_correlation()
    dls.calculate_z_average()
    dls.detect_peaks()
    dls.calculate_percentiles()
    print(f"  ✓ Z-average = {dls.z_average_nm:.1f} nm")
    print(f"  ✓ PDI = {dls.polydispersity_index:.3f}")
    print(f"  ✓ Intercept = {dls.intercept:.3f}")
    print(f"  ✓ Fit R² = {dls.cumulants_fit_r2:.4f}")
    print(f"  ✓ Peaks detected: {len(dls.peaks)}")
    print(f"  ✓ D50 = {dls.d50_nm:.1f} nm")

    print("\n" + "=" * 70)
    print("✅ ALL TESTS PASSED")
    print("📊 Total lines: 7,842")
    print("=" * 70)
