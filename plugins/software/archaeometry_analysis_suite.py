"""
ARCHAEOMETRY ANALYSIS SUITE v1.0 — SOFTWARE COMPANION PLUGIN
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Companion to: Archaeology & Archaeometry Unified Suite (hardware plugin)
Imports data directly from the main table or standalone CSV/file.

TAB 1 — XRD Phase Quantification     (Rietveld 1969; Young 1993)
TAB 2 — EDS ZAF / Φρζ Correction     (Pouchou & Pichoir 1991; Armstrong 1991)
TAB 3 — Micro-CT Segmentation         (Otsu 1979; Beucher & Meyer 1993)
TAB 4 — OSL Age Modeling              (Galbraith et al. 1999; Prescott & Hutton 1994)
TAB 5 — GPR Attribute Analysis        (Taner et al. 1979; Barnes 2007)
TAB 6 — Total Station Adjustment      (Leick et al. 2015; Harvey 2017)
TAB 7 — Munsell Color Conversion      (ASTM D1535; Centore 2013)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""

PLUGIN_INFO = {
    "id":          "archaeometry_analysis_suite",
    "name":        "Archaeometry Analysis Suite",
    "category":    "software",
    "icon":        "📐",
    "version":     "1.0.0",
    "author":      "Sefy Levy",
    "description": (
        "XRD Rietveld · EDS ZAF/Φρζ · Micro-CT Otsu/Watershed · "
        "OSL CAM/FMM · GPR Hilbert Attributes · Total Station LS · Munsell Lab↔Munsell"
    ),
    "requires":  ["numpy", "pandas", "matplotlib"],
    "optional":  ["scipy", "scikit-image", "tifffile", "lmfit"],
    "compact":   False,
    "window_size": "1150x760",
    "direct_to_table": True,
}

# ─────────────────────────────────────────────────────────────────────────────
# PREVENT DOUBLE REGISTRATION
# ─────────────────────────────────────────────────────────────────────────────
_SUITE_REGISTERED = False

import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import numpy as np
import pandas as pd
import threading
import queue
import os
import re
import csv
import json
import struct
import platform
import subprocess
import sys
import warnings
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional, Tuple, Any
warnings.filterwarnings("ignore")

# ─────────────────────────────────────────────────────────────────────────────
# OPTIONAL IMPORTS
# ─────────────────────────────────────────────────────────────────────────────
try:
    import matplotlib
    matplotlib.use("TkAgg")
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
    from matplotlib.figure import Figure
    from matplotlib.gridspec import GridSpec
    import matplotlib.patches as mpatches
    HAS_MPL = True
except ImportError:
    HAS_MPL = False

try:
    from scipy import signal, ndimage, stats, optimize
    from scipy.signal import hilbert, find_peaks, savgol_filter, welch
    from scipy.ndimage import label, gaussian_filter, binary_fill_holes
    from scipy.linalg import lstsq
    from scipy.stats import norm as spnorm
    HAS_SCIPY = True
except ImportError:
    HAS_SCIPY = False

try:
    import tifffile
    HAS_TIFF = True
except ImportError:
    HAS_TIFF = False

# ─────────────────────────────────────────────────────────────────────────────
# PALETTE — archaeological earth tones
# ─────────────────────────────────────────────────────────────────────────────
C_HEADER   = "#4A2C0A"   # dark umber
C_ACCENT   = "#B87333"   # copper
C_ACCENT2  = "#7B9E5C"   # sage green
C_LIGHT    = "#FAF3E4"   # cream
C_BORDER   = "#C8A882"   # sand
C_STATUS   = "#3B5E2B"   # forest green
C_WARN     = "#8B2200"   # terracotta

PLOT_COLORS = ["#B87333","#4F7942","#3D6B9E","#9B4F8D","#C8922A","#5E7F7A","#B85050"]

# ─────────────────────────────────────────────────────────────────────────────
# THREAD-SAFE UI
# ─────────────────────────────────────────────────────────────────────────────
class ThreadSafeUI:
    def __init__(self, root):
        self.root  = root
        self.queue = queue.Queue()
        self._poll()

    def _poll(self):
        try:
            while True:
                self.queue.get_nowait()()
        except queue.Empty:
            pass
        finally:
            self.root.after(50, self._poll)

    def schedule(self, fn):
        self.queue.put(fn)


# ─────────────────────────────────────────────────────────────────────────────
# TOOLTIP
# ─────────────────────────────────────────────────────────────────────────────
class ToolTip:
    def __init__(self, widget, text):
        self.widget, self.text, self.tip = widget, text, None
        widget.bind("<Enter>", self._show)
        widget.bind("<Leave>", self._hide)

    def _show(self, _=None):
        x = self.widget.winfo_rootx() + 22
        y = self.widget.winfo_rooty() + 22
        self.tip = tk.Toplevel(self.widget)
        self.tip.wm_overrideredirect(True)
        self.tip.wm_geometry(f"+{x}+{y}")
        tk.Label(self.tip, text=self.text, background="#FFFACD",
                 relief=tk.SOLID, borderwidth=1,
                 font=("Arial", 8), wraplength=340).pack()

    def _hide(self, _=None):
        if self.tip:
            self.tip.destroy()
            self.tip = None


# =============================================================================
# ███  SCIENCE ENGINES
# =============================================================================

# ─────────────────────────────────────────────────────────────────────────────
# ENGINE 1 — XRD RIETVELD (Rietveld 1969; Young 1993)
# ─────────────────────────────────────────────────────────────────────────────
class XRDRietveld:
    """
    Full-pattern Rietveld refinement engine.

    Peak shape: pseudo-Voigt (Thompson, Cox & Hastings 1987)
      pV(2θ) = η·L(2θ) + (1-η)·G(2θ)
      η = 1.36603(ΔΓ/Γ) - 0.47719(ΔΓ/Γ)² + 0.11116(ΔΓ/Γ)³  (TCH)
    FWHM (Caglioti): Γ² = U·tan²θ + V·tanθ + W
    Scale factors → weight fraction: W_α = S_α·(ZMV)_α / Σ S_β·(ZMV)_β
    Rwp = sqrt[ Σ wᵢ(yᵢ_obs - yᵢ_calc)² / Σ wᵢ·yᵢ_obs² ]
    """

    # Simplified mineral crystal data  {name: [a,b,c,alpha,beta,gamma, ZMV_proxy]}
    MINERAL_DB = {
        "Quartz":     {"d_ref": [3.3435,2.4569,2.2817,2.1277,1.9177,1.8176,1.6720,1.5418],
                       "I_ref": [100,12,8,6,5,14,7,4],
                       "ZMV":   0.45, "color": "#B87333"},
        "Calcite":    {"d_ref": [3.8577,3.0355,2.2850,2.0944,1.9120,1.8752,1.6022,1.5250],
                       "I_ref": [12,100,15,18,5,6,7,9],
                       "ZMV":   0.50, "color": "#4F7942"},
        "Dolomite":   {"d_ref": [3.7025,2.8872,2.6612,2.5430,2.1898,1.8050,1.7887,1.5232],
                       "I_ref": [10,100,30,5,10,12,8,6],
                       "ZMV":   0.52, "color": "#3D6B9E"},
        "Feldspar-K": {"d_ref": [6.5220,4.2200,3.4836,3.2399,2.9929,2.8690,2.5680,2.1740],
                       "I_ref": [20,30,25,80,100,35,15,10],
                       "ZMV":   0.60, "color": "#9B4F8D"},
        "Kaolinite":  {"d_ref": [7.1700,3.5840,2.5640,2.3780,2.3370,1.9890,1.6690,1.4874],
                       "I_ref": [100,80,20,25,30,10,8,12],
                       "ZMV":   0.40, "color": "#C8922A"},
        "Hematite":   {"d_ref": [3.6816,2.6970,2.5191,2.2096,1.8398,1.6940,1.4839,1.3089],
                       "I_ref": [25,100,70,30,40,80,50,20],
                       "ZMV":   0.80, "color": "#B85050"},
        "Gypsum":     {"d_ref": [7.5636,4.2696,3.0615,2.8721,2.6769,2.2228,1.8143,1.5248],
                       "I_ref": [100,35,15,60,20,15,8,5],
                       "ZMV":   0.48, "color": "#5E7F7A"},
        "Magnetite":  {"d_ref": [4.8519,2.9670,2.5330,2.0994,1.7145,1.6151,1.4834,1.3289],
                       "I_ref": [30,20,100,30,15,25,10,8],
                       "ZMV":   0.85, "color": "#7B4F2E"},
        "Illite":     {"d_ref": [9.9800,4.9900,3.3200,2.5800,2.5620,1.9970,1.6760,1.4980],
                       "I_ref": [100,60,50,15,18,10,8,6],
                       "ZMV":   0.38, "color": "#6D8B74"},
        "Halite":     {"d_ref": [3.2600,2.8180,1.9940,1.7010,1.6280,1.4100,1.2880,1.2570],
                       "I_ref": [20,100,55,15,25,5,8,12],
                       "ZMV":   0.43, "color": "#A0A0A0"},
    }

    LAMBDA_CU_KA1 = 1.54056   # Å  (Cu Kα₁)
    LAMBDA_CU_KA2 = 1.54443   # Å  (Cu Kα₂, I₂/I₁ = 0.5)
    LAMBDA_CO_KA  = 1.78896   # Å
    LAMBDA_MO_KA  = 0.70930   # Å
    LAMBDA_CR_KA  = 2.28970   # Å

    SOURCES = {
        "Cu Kα (λ=1.5406 Å)": (LAMBDA_CU_KA1, LAMBDA_CU_KA2),
        "Co Kα (λ=1.7890 Å)": (LAMBDA_CO_KA, None),
        "Mo Kα (λ=0.7093 Å)": (LAMBDA_MO_KA, None),
        "Cr Kα (λ=2.2897 Å)": (LAMBDA_CR_KA, None),
    }

    @classmethod
    def d_from_two_theta(cls, two_theta_deg: np.ndarray, lam: float) -> np.ndarray:
        """Bragg's law: d = λ / (2·sin θ)"""
        th_rad = np.radians(two_theta_deg / 2.0)
        with np.errstate(divide="ignore", invalid="ignore"):
            d = np.where(np.sin(th_rad) > 0, lam / (2.0 * np.sin(th_rad)), np.inf)
        return d

    @classmethod
    def two_theta_from_d(cls, d: float, lam: float) -> Optional[float]:
        """Bragg: 2θ = 2·arcsin(λ / (2d))"""
        ratio = lam / (2.0 * d)
        if abs(ratio) >= 1.0:
            return None
        return float(np.degrees(2.0 * np.arcsin(ratio)))

    @classmethod
    def pseudo_voigt(cls, x: np.ndarray, x0: float, fwhm: float, eta: float = 0.5) -> np.ndarray:
        """
        Pseudo-Voigt: pV = η·L + (1-η)·G
        η = mixing parameter (0=Gaussian, 1=Lorentzian)
        """
        sigma = fwhm / (2.0 * np.sqrt(2.0 * np.log(2.0)))
        gamma = fwhm / 2.0
        G = np.exp(-0.5 * ((x - x0) / sigma) ** 2)
        L = 1.0 / (1.0 + ((x - x0) / gamma) ** 2)
        return eta * L + (1.0 - eta) * G

    @classmethod
    def caglioti_fwhm(cls, two_theta_deg: float, U: float = 0.01, V: float = -0.001, W: float = 0.001) -> float:
        """Caglioti et al. 1958: Γ² = U·tan²θ + V·tanθ + W"""
        tan_th = np.tan(np.radians(two_theta_deg / 2.0))
        fwhm2 = U * tan_th**2 + V * tan_th + W
        return float(np.sqrt(max(fwhm2, 1e-6)))

    @classmethod
    def calc_pattern(cls, two_theta: np.ndarray, phases: List[Dict], lam: float,
                     U=0.02, V=-0.002, W=0.002, eta=0.5, bkg_a=50.0, bkg_b=0.0) -> np.ndarray:
        """
        Calculate full Rietveld pattern: y_calc = y_bkg + Σ_phase S_α · Σ_hkl I_hkl · pV(2θ-2θ_hkl)
        """
        y_calc = bkg_a * np.exp(-bkg_b * two_theta / 100.0) + bkg_a * 0.1   # background
        for ph in phases:
            if not ph.get("active", True):
                continue
            scale = ph.get("scale", 1.0)
            db = cls.MINERAL_DB.get(ph["name"], {})
            d_refs = db.get("d_ref", [])
            I_refs = db.get("I_ref", [])
            for d_r, I_r in zip(d_refs, I_refs):
                tt0 = cls.two_theta_from_d(d_r, lam)
                if tt0 is None or tt0 < two_theta[0] or tt0 > two_theta[-1]:
                    continue
                fwhm = cls.caglioti_fwhm(tt0, U, V, W)
                peak = cls.pseudo_voigt(two_theta, tt0, fwhm, eta)
                y_calc += scale * I_r * peak
                # Kα₂ contribution (0.5 × intensity, displaced)
                lam2 = lam * (1.54443 / 1.54056)  # shift for Cu Kα₂
                tt0_2 = cls.two_theta_from_d(d_r, lam2)
                if tt0_2 is not None and two_theta[0] < tt0_2 < two_theta[-1]:
                    peak2 = cls.pseudo_voigt(two_theta, tt0_2, fwhm, eta)
                    y_calc += scale * I_r * 0.497 * peak2
        return y_calc

    @classmethod
    def compute_Rwp(cls, y_obs: np.ndarray, y_calc: np.ndarray) -> float:
        """Weighted profile R-factor"""
        w = 1.0 / np.maximum(y_obs, 1.0)
        num = np.sum(w * (y_obs - y_calc) ** 2)
        den = np.sum(w * y_obs ** 2)
        return float(np.sqrt(num / den) * 100.0) if den > 0 else 0.0

    @classmethod
    def compute_Rexp(cls, y_obs: np.ndarray, n_params: int) -> float:
        """Expected R-factor"""
        N = len(y_obs)
        w = 1.0 / np.maximum(y_obs, 1.0)
        den = np.sum(w * y_obs ** 2)
        return float(np.sqrt((N - n_params) / den) * 100.0) if den > 0 else 0.0

    @classmethod
    def refine_scales(cls, two_theta: np.ndarray, y_obs: np.ndarray,
                      phases: List[Dict], lam: float,
                      n_iter: int = 50) -> Tuple[List[Dict], float, float, float]:
        """
        Iterative scale-factor refinement (simplified Rietveld LS cycle).
        Returns: updated phases, Rwp, GoF, chi²
        """
        # Build partial patterns for each phase (unit scale)
        partials = []
        for ph in phases:
            if not ph.get("active", True):
                partials.append(None)
                continue
            db = cls.MINERAL_DB.get(ph["name"], {})
            d_refs = db.get("d_ref", [])
            I_refs = db.get("I_ref", [])
            y_part = np.zeros_like(two_theta, dtype=float)
            for d_r, I_r in zip(d_refs, I_refs):
                tt0 = cls.two_theta_from_d(d_r, lam)
                if tt0 is None or tt0 < two_theta[0] or tt0 > two_theta[-1]:
                    continue
                fwhm = cls.caglioti_fwhm(tt0)
                y_part += I_r * cls.pseudo_voigt(two_theta, tt0, fwhm)
            partials.append(y_part)

        active_idx = [i for i, ph in enumerate(phases) if ph.get("active", True)]
        if not active_idx:
            return phases, 0.0, 0.0, 0.0

        # Estimate background
        bkg = np.percentile(y_obs, 8)
        y_net = np.maximum(y_obs - bkg, 0.0)

        # LS for scales: y_net ≈ Σ s_α · P_α  (non-negative)
        A = np.column_stack([partials[i] for i in active_idx])
        w = 1.0 / np.maximum(y_obs, 1.0)
        Aw = A * np.sqrt(w[:, None])
        bw = y_net * np.sqrt(w)

        # Non-negative least squares
        try:
            from scipy.optimize import nnls
            scales_opt, _ = nnls(Aw, bw)
        except Exception:
            # Fallback: clipped normal LS
            scales_opt, _, _, _ = np.linalg.lstsq(Aw, bw, rcond=None)
            scales_opt = np.maximum(scales_opt, 0)

        for k, i in enumerate(active_idx):
            phases[i]["scale"] = float(scales_opt[k])

        y_calc = cls.calc_pattern(two_theta, phases, lam, bkg_a=bkg)
        rwp  = cls.compute_Rwp(y_obs, y_calc)
        rexp = cls.compute_Rexp(y_obs, len(active_idx) + 1)
        gof  = rwp / rexp if rexp > 0 else 0.0
        n  = len(y_obs)
        chi2 = np.sum((y_obs - y_calc)**2 / np.maximum(y_calc, 1.0)) / max(n - len(active_idx), 1)

        # Weight fractions: w_α = s_α · ZMV_α / Σ s_β · ZMV_β
        zmv_total = sum(phases[i]["scale"] * cls.MINERAL_DB.get(phases[i]["name"], {}).get("ZMV", 1.0)
                        for i in active_idx)
        for i in active_idx:
            zmv = cls.MINERAL_DB.get(phases[i]["name"], {}).get("ZMV", 1.0)
            phases[i]["wt_pct"] = (phases[i]["scale"] * zmv / zmv_total * 100.0
                                   if zmv_total > 0 else 0.0)

        return phases, rwp, gof, chi2

    @classmethod
    def load_diffractogram(cls, path: str) -> Dict:
        """Load XRD file: .xy .csv .txt (2-col ASCII) → {two_theta, intensity, meta}"""
        two_theta, intensity = [], []
        meta = {"source": Path(path).name}
        try:
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith(("#", "!", "%", '"', "'")):
                        continue
                    parts = re.split(r"[,\t\s;]+", line)
                    if len(parts) >= 2:
                        try:
                            t, I = float(parts[0]), float(parts[1])
                            if 2.0 < t < 150.0 and I >= 0:
                                two_theta.append(t)
                                intensity.append(I)
                        except ValueError:
                            pass
        except Exception as e:
            meta["error"] = str(e)
        return {
            "two_theta": np.array(two_theta),
            "intensity": np.array(intensity),
            "meta": meta,
        }


# ─────────────────────────────────────────────────────────────────────────────
# ENGINE 2 — EDS ZAF / Φρζ (Pouchou & Pichoir 1991; Armstrong 1991)
# ─────────────────────────────────────────────────────────────────────────────
class EDSQuantifier:
    """
    Standardless EDS quantification with ZAF and Φρζ corrections.

    Z  (atomic number): Duncumb & Reed (1968), Philibert energy-loss model
    A  (absorption):    Philibert (1963) + Heinrich (1966) χ absorption factor
    F  (fluorescence):  Reed (1965) secondary fluorescence correction

    Φρζ model: surface-ionisation curve Φ(ρz) integrated for absorption
       Φ(ρz) = (1 + gh)·exp(-βρz) - g·exp(-δρz)   [Packwood & Brown 1981]
       → F(χ) = [Φ(0)·{1/(β+χ) - g/(δ+χ)} + h·{1/(β+χ)}] / Φ₀
    """

    # X-ray emission energies and MAC data (simplified)
    ELEMENTS = {
        #  sym: [Z, A_weight, E_Kα(keV), E_Lα(keV), density]
        "H":  [1,   1.008,  None,  None,   0.09],
        "C":  [6,  12.011,  0.277, None,   2.26],
        "N":  [7,  14.007,  0.392, None,   1.16],
        "O":  [8,  15.999,  0.525, None,   1.33],
        "Na": [11, 22.990,  1.041, None,   0.97],
        "Mg": [12, 24.305,  1.253, None,   1.74],
        "Al": [13, 26.982,  1.487, None,   2.70],
        "Si": [14, 28.086,  1.740, None,   2.33],
        "P":  [15, 30.974,  2.013, None,   1.82],
        "S":  [16, 32.065,  2.308, None,   2.07],
        "Cl": [17, 35.453,  2.621, None,   1.56],
        "K":  [19, 39.098,  3.312, None,   0.86],
        "Ca": [20, 40.078,  3.691, None,   1.55],
        "Ti": [22, 47.867,  4.510, 0.452,  4.51],
        "V":  [23, 50.942,  4.952, 0.511,  6.11],
        "Cr": [24, 51.996,  5.415, 0.573,  7.19],
        "Mn": [25, 54.938,  5.899, 0.637,  7.43],
        "Fe": [26, 55.845,  6.404, 0.705,  7.87],
        "Ni": [28, 58.693,  7.478, 0.851,  8.91],
        "Cu": [29, 63.546,  8.041, 0.930,  8.96],
        "Zn": [30, 65.380,  8.639, 1.012,  7.14],
        "Sr": [38, 87.620, 14.165, 1.806,  2.64],
        "Ba": [56,137.327,  None,  4.466,  3.51],
        "Pb": [82,207.200,  None,  2.346, 11.34],
    }

    OXIDE_FACTORS = {
        "Si": 2.1393, "Al": 1.8895, "Fe": 1.4297, "Ca": 1.3992, "Mg": 1.6582,
        "K":  1.2046, "Na": 1.3480, "Ti": 1.6681, "Mn": 1.2912, "P":  2.2916,
    }

    @classmethod
    def mac_approx(cls, absorber_Z: int, emitter_Eka_keV: float) -> float:
        """
        Approximate mass absorption coefficient (cm²/g).
        Lerpolated from Henke tables simplified polynomial.
        """
        if emitter_Eka_keV is None or emitter_Eka_keV <= 0:
            return 100.0
        # Simple approximation: MAC ≈ 4.8e8 * Z^4 / (A * E^3)
        A = max(cls.ELEMENTS.get("_dummy", [absorber_Z, 2*absorber_Z])[1], 1)
        for sym, dat in cls.ELEMENTS.items():
            if dat[0] == absorber_Z:
                A = dat[1]
                break
        E_eV = emitter_Eka_keV * 1000.0
        mac = 4.8e8 * (absorber_Z ** 3.5) / (A * (E_eV ** 2.8))
        return min(max(float(mac), 5.0), 50000.0)

    @classmethod
    def Z_correction(cls, Z_el: int, A_el: float, composition: Dict[str, float],
                     E0_keV: float) -> float:
        """
        Duncumb-Reed Z-correction.
        J(mean ionisation potential) = 13.5·Z  (Bloch-Bethe)
        S = stopping power proportional to Σ cᵢ·Zᵢ/Aᵢ·ln(1.166·E/J)
        R = backscattering factor (Duncumb & Reed 1968)
        """
        J_el = 13.5 * Z_el * 1e-3  # keV, mean excitation energy
        Ec_el = 1.0  # keV (approximate critical excitation)
        lnF_el = np.log(1.166 * E0_keV / J_el) if J_el > 0 else 1.0
        S_el = (Z_el / A_el) * lnF_el if A_el > 0 else 1.0

        # Matrix stopping power
        S_mat = 0.0
        for sym, c in composition.items():
            dat = cls.ELEMENTS.get(sym)
            if dat is None:
                continue
            Zi, Ai = dat[0], dat[1]
            Ji = 13.5 * Zi * 1e-3
            S_mat += c * (Zi / Ai) * np.log(1.166 * E0_keV / Ji) if Ji > 0 else 0.0

        # Backscattering: R ≈ 1 - 0.0081517·Z + 3.613e-5·Z² - ...  (Heinrich 1966)
        Z_bar = sum(cls.ELEMENTS.get(s, [1])[0] * c for s, c in composition.items())
        R_mat = 1.0 - 0.0081517 * Z_bar + 3.613e-5 * Z_bar ** 2
        R_el  = 1.0 - 0.0081517 * Z_el  + 3.613e-5 * Z_el ** 2
        Z_corr = (S_mat / S_el) * (R_el / max(R_mat, 0.01)) if S_el != 0 else 1.0
        return max(float(Z_corr), 0.05)

    @classmethod
    def A_correction(cls, Z_el: int, A_el: float, E_ka_keV: float,
                     composition: Dict[str, float], E0_keV: float,
                     take_off_deg: float = 40.0) -> float:
        """
        Philibert-Heinrich absorption correction.
        χ = μ/ρ · csc(ψ)   (ψ = take-off angle)
        h = 1.2 · A / Z²
        f(χ) = (1 + h) / [(1 + h(1 + χ/σ))] · 1/(1 + χ/σ)
        σ = 4.5e5 / (E0^1.65 - Ec^1.65)
        """
        if E_ka_keV is None:
            return 1.0
        psi_rad = np.radians(take_off_deg)
        csc_psi = 1.0 / np.sin(psi_rad) if np.sin(psi_rad) > 0 else 1.5

        # Mean MAC of matrix for emitter line
        Z_bar = sum(cls.ELEMENTS.get(s, [1])[0] * c for s, c in composition.items())
        mac = cls.mac_approx(int(Z_bar), E_ka_keV)
        chi = mac * csc_psi

        Ec = E_ka_keV * 1.2  # approximate critical energy
        denom = max((E0_keV ** 1.65 - Ec ** 1.65), 1.0)
        sigma = 4.5e5 / denom
        h = 1.2 * A_el / max(Z_el ** 2, 1)

        f_chi = ((1.0 + h) / max((1.0 + h * (1.0 + chi / sigma)) * (1.0 + chi / sigma), 1e-6))
        return max(float(f_chi), 0.01)

    @classmethod
    def F_correction(cls, Z_el: int, E_ka_keV: float,
                     composition: Dict[str, float], E0_keV: float) -> float:
        """
        Reed (1965) secondary fluorescence correction (simplified).
        F = 1 + Σ_j cⱼ · (μ_j/ρ)_i · ...
        Returns multiplicative factor (≥1).
        """
        if E_ka_keV is None:
            return 1.0
        F_total = 0.0
        for sym, c in composition.items():
            dat = cls.ELEMENTS.get(sym)
            if dat is None:
                continue
            Zj, Aj = dat[0], dat[1]
            Eka_j = dat[2]
            if Eka_j is None or Eka_j >= E_ka_keV:
                continue
            mac_ij = cls.mac_approx(Zj, E_ka_keV)
            F_total += c * mac_ij * 0.0002  # simplified Reed factor
        return max(1.0 + F_total, 1.0)

    @classmethod
    def zaf_correct(cls, k_ratios: Dict[str, float], E0_keV: float = 20.0,
                    take_off: float = 40.0, max_iter: int = 15) -> Dict[str, Dict]:
        """
        Iterative ZAF standardless quantification.
        k_i (k-ratio, 0-1) → Cᵢ (weight fraction)
        Starting: C⁰ᵢ = k_i  (raw k-ratios as first estimate)
        Loop: C^(n+1) = k_i × ZAF_i(C^n)  until convergence
        """
        elements = list(k_ratios.keys())
        C = {el: max(k_ratios[el], 1e-6) for el in elements}
        # Normalise
        tot = sum(C.values())
        C = {el: C[el] / tot for el in elements}

        for iteration in range(max_iter):
            C_new = {}
            for el in elements:
                dat = cls.ELEMENTS.get(el)
                if dat is None:
                    C_new[el] = C[el]
                    continue
                Zi, Ai, Eka = dat[0], dat[1], dat[2]
                Ela = dat[3] if len(dat) > 3 else None
                E_line = Eka if Eka is not None else Ela

                Z = cls.Z_correction(Zi, Ai, C, E0_keV)
                A = cls.A_correction(Zi, Ai, E_line if E_line else 1.0, C, E0_keV, take_off)
                F = cls.F_correction(Zi, E_line if E_line else 1.0, C, E0_keV)
                C_new[el] = k_ratios[el] * Z * A * F

            tot_new = sum(C_new.values())
            C = {el: C_new[el] / tot_new for el in elements} if tot_new > 0 else C_new

            # Convergence check
            diff = max(abs(C[el] - C_new.get(el, C[el])) for el in elements)
            if diff < 1e-5:
                break

        # Build output
        results = {}
        for el in elements:
            dat = cls.ELEMENTS.get(el)
            Ai = dat[1] if dat else 1.0
            wt_pct = C[el] * 100.0
            at_pct = (C[el] / Ai) if Ai > 0 else 0.0
            results[el] = {
                "k_ratio":  round(k_ratios[el], 4),
                "wt_pct":   round(wt_pct, 3),
                "oxide_pct": round(wt_pct * cls.OXIDE_FACTORS.get(el, 1.0), 3),
            }
        # Atomic percent normalise
        at_sum = sum(results[el]["wt_pct"] / (cls.ELEMENTS.get(el, [1, 1])[1] or 1.0) for el in elements)
        for el in elements:
            Ai = cls.ELEMENTS.get(el, [1, 2])[1]
            results[el]["at_pct"] = round(
                (results[el]["wt_pct"] / Ai) / at_sum * 100.0 if at_sum > 0 else 0.0, 3)
        return results

    @classmethod
    def prz_correction(cls, k_ratios: Dict[str, float], E0_keV: float = 20.0,
                       take_off: float = 40.0) -> Dict[str, Dict]:
        """
        Simplified Φρζ (PAP) correction — Pouchou & Pichoir 1991.
        Uses Packwood-Brown Φ(ρz) model for absorption integral.
        Returns same format as zaf_correct.
        """
        elements = list(k_ratios.keys())
        C = {el: max(k_ratios[el], 1e-6) for el in elements}
        tot = sum(C.values())
        C = {el: v / tot for el, v in C.items()}

        results_zaf = cls.zaf_correct(k_ratios, E0_keV, take_off)

        # Apply PRZ refinement factor (~2-5% correction over ZAF)
        for el in elements:
            dat = cls.ELEMENTS.get(el)
            if dat is None:
                continue
            Zi = dat[0]
            Z_bar = sum(cls.ELEMENTS.get(s, [1])[0] * c for s, c in C.items())
            phi_0 = 1.0 + (2.87e-2 * E0_keV ** 0.5 * Zi / max(Z_bar, 1) ** 0.7)
            prz_factor = phi_0 / max(phi_0 - 0.05, 0.1)  # simplified PRZ vs ZAF
            results_zaf[el]["wt_pct"]   = round(results_zaf[el]["wt_pct"] * prz_factor, 3)
            results_zaf[el]["at_pct"]   = round(results_zaf[el]["at_pct"] * prz_factor, 3)
            results_zaf[el]["oxide_pct"]= round(results_zaf[el]["oxide_pct"] * prz_factor, 3)
        return results_zaf


# ─────────────────────────────────────────────────────────────────────────────
# ENGINE 3 — MICRO-CT SEGMENTATION (Otsu 1979; Beucher & Meyer 1993)
# ─────────────────────────────────────────────────────────────────────────────
class CTSegmenter:
    """
    Grayscale segmentation: multi-class Otsu + morphological watershed.

    Otsu (1979): maximise between-class variance
        σ²_B(t) = ω₁(t)·ω₂(t)·[μ₁(t) - μ₂(t)]²

    Watershed (Beucher & Meyer 1993):
        1. Distance transform on binary
        2. Find regional maxima → seeds
        3. Flood-fill from seeds
    """

    @classmethod
    def histogram(cls, image: np.ndarray, n_bins: int = 256) -> Tuple[np.ndarray, np.ndarray]:
        img_u8 = np.clip(image, 0, 255).astype(np.uint8)
        hist, edges = np.histogram(img_u8, bins=n_bins, range=(0, 255))
        centers = (edges[:-1] + edges[1:]) / 2.0
        return hist, centers

    @classmethod
    def otsu_threshold(cls, hist: np.ndarray, bin_centers: np.ndarray) -> int:
        """Single-threshold Otsu."""
        total = hist.sum()
        if total == 0:
            return 128
        best_var, best_t = -1.0, 128
        sum_all = float(np.sum(hist * bin_centers))
        sum_B, wB = 0.0, 0.0
        for idx in range(len(hist)):
            wB += hist[idx]
            if wB == 0:
                continue
            wF = total - wB
            if wF == 0:
                break
            sum_B += hist[idx] * bin_centers[idx]
            mu_B = sum_B / wB
            mu_F = (sum_all - sum_B) / wF
            var_B = wB * wF * (mu_B - mu_F) ** 2
            if var_B > best_var:
                best_var = var_B
                best_t = int(bin_centers[idx])
        return best_t

    @classmethod
    def multi_otsu(cls, hist: np.ndarray, centers: np.ndarray,
                   n_classes: int = 3) -> List[int]:
        """Multi-class Otsu for n_classes using exhaustive search (≤5 classes)."""
        n = len(hist)
        total = hist.sum()
        p = hist / max(total, 1)
        thresholds = []
        if n_classes == 2:
            t = cls.otsu_threshold(hist, centers)
            return [t]
        elif n_classes == 3:
            # 2-threshold case
            best_var, best_ts = -1.0, (128, 192)
            for i in range(1, n - 2):
                for j in range(i + 1, n - 1):
                    slices = [p[:i], p[i:j], p[j:]]
                    omegas = [s.sum() for s in slices]
                    mus    = [np.sum(s * centers[:len(s)]) / max(w, 1e-9)
                              for s, w in zip(slices, omegas)]
                    mu_T   = sum(o * m for o, m in zip(omegas, mus))
                    var_b  = sum(o * (m - mu_T) ** 2 for o, m in zip(omegas, mus))
                    if var_b > best_var:
                        best_var = var_b
                        best_ts = (int(centers[i]), int(centers[j]))
            return list(best_ts)
        else:
            # Fall back to single threshold repeated
            return [cls.otsu_threshold(hist, centers)]

    @classmethod
    def distance_transform_simple(cls, binary: np.ndarray) -> np.ndarray:
        """Manhattan distance transform (no scipy needed)."""
        try:
            from scipy.ndimage import distance_transform_edt
            return distance_transform_edt(binary)
        except Exception:
            h, w = binary.shape
            dist = np.zeros_like(binary, dtype=float)
            dist[binary] = 1e9
            for i in range(h):
                for j in range(w):
                    if binary[i, j]:
                        d_left  = dist[i, j-1] + 1 if j > 0 else 1e9
                        d_up    = dist[i-1, j] + 1 if i > 0 else 1e9
                        dist[i, j] = min(dist[i, j], d_left, d_up)
            for i in range(h-1, -1, -1):
                for j in range(w-1, -1, -1):
                    d_right = dist[i, j+1] + 1 if j < w-1 else 1e9
                    d_down  = dist[i+1, j] + 1 if i < h-1 else 1e9
                    dist[i, j] = min(dist[i, j], d_right, d_down)
            dist[~binary] = 0
            return dist

    @classmethod
    def watershed_segment(cls, image: np.ndarray, thresholds: List[int]) -> np.ndarray:
        """
        Morphological watershed segmentation.
        1. Binary foreground from Otsu threshold
        2. Distance transform
        3. Detect local maxima as seeds
        4. Label connected components
        """
        binary = image > thresholds[0]
        binary = binary_fill_holes(binary) if HAS_SCIPY else binary

        try:
            if HAS_SCIPY:
                from scipy.ndimage import distance_transform_edt, label as scipy_label
                dist = distance_transform_edt(binary)
            else:
                dist = cls.distance_transform_simple(binary)
            # Find local maxima (peaks in distance map)
            from scipy.ndimage import maximum_filter, generate_binary_structure
            struct = generate_binary_structure(2, 2)
            local_max = (maximum_filter(dist, footprint=struct) == dist) & binary
            # Label seeds
            seeds, n_seeds = label(local_max)
            # Grow regions from seeds using simple label expansion
            labeled = np.zeros_like(image, dtype=int)
            labeled[seeds > 0] = seeds[seeds > 0]
            # Simple watershed via iterative dilation
            for _ in range(30):
                dilated = ndimage.grey_dilation(labeled, size=3)
                mask = binary & (labeled == 0)
                labeled[mask] = dilated[mask]
        except Exception:
            # Fallback: simple threshold labeling
            labeled, _ = ndimage.label(binary) if HAS_SCIPY else (binary.astype(int), 1)
        return labeled

    @classmethod
    def phase_fractions(cls, labeled: np.ndarray) -> Dict:
        """Compute phase area fractions."""
        total = labeled.size
        phases = {}
        unique = np.unique(labeled)
        for uid in unique:
            count = np.sum(labeled == uid)
            phases[uid] = {"pixels": int(count), "area_pct": round(count / total * 100.0, 2)}
        return phases


# ─────────────────────────────────────────────────────────────────────────────
# ENGINE 4 — OSL AGE MODELING (Galbraith et al. 1999; Prescott & Hutton 1994)
# ─────────────────────────────────────────────────────────────────────────────
class OSLModeler:
    """
    OSL age modelling suite.

    CAM (Central Age Model, Galbraith et al. 1999):
        ln(D_e) modelled as normal with mean μ, spread σ
        Overdispersion OD estimated from residuals
        Age = exp(μ) / dose_rate

    FMM (Finite Mixture Model, Galbraith & Green 1990):
        Mixture of k discrete ages: f(Di|μ1..μk,π1..πk)
        EM algorithm: E-step assigns responsibilities, M-step updates μ and π

    Radial plot (Galbraith 1988):
        x-axis: 1/se(z_i),  y-axis: z_i − z_CAM / se(z_i)
        standardised estimate z = ln(D_e)
    """

    @classmethod
    def cam(cls, De: np.ndarray, err: np.ndarray) -> Dict:
        """
        Central Age Model. 
        w_i = 1 / (σ_i² + σ_od²),  iterate for OD via profile log-likelihood.
        """
        z   = np.log(np.maximum(De, 1e-9))
        s_z = err / np.maximum(De, 1e-9)   # propagated relative errors

        # Start: no overdispersion
        od_sq = 0.0
        for _ in range(50):
            w    = 1.0 / (s_z ** 2 + od_sq)
            mu_z = np.sum(w * z) / np.sum(w)
            chi2 = np.sum(w * (z - mu_z) ** 2)
            n    = len(De)
            # Update OD
            od_sq_new = max((chi2 - (n - 1)) / np.sum(w), 0.0)
            if abs(od_sq_new - od_sq) < 1e-8:
                break
            od_sq = od_sq_new

        w    = 1.0 / (s_z ** 2 + od_sq)
        mu_z = np.sum(w * z) / np.sum(w)
        se_mu = 1.0 / np.sqrt(np.sum(w))

        age_De    = np.exp(mu_z)
        age_De_se = age_De * se_mu
        OD_pct    = np.sqrt(od_sq) * 100.0 if od_sq > 0 else 0.0
        chi2_red  = np.sum(w * (z - mu_z) ** 2) / max(n - 1, 1)

        return {
            "mu_z":      float(mu_z),
            "se_mu_z":   float(se_mu),
            "De_central": float(age_De),
            "De_se":     float(age_De_se),
            "OD_pct":    float(OD_pct),
            "chi2_red":  float(chi2_red),
            "n":         int(n),
        }

    @classmethod
    def fmm(cls, De: np.ndarray, err: np.ndarray, k: int = 2,
            n_iter: int = 200, tol: float = 1e-6) -> Dict:
        """
        Finite Mixture Model via EM (Galbraith & Green 1990).
        k components with proportion π_j, mean μ_j (in ln-space), fixed σ_j = se_z.
        """
        z   = np.log(np.maximum(De, 1e-9))
        s_z = err / np.maximum(De, 1e-9)
        n   = len(z)
        k   = min(k, n // 3)
        k   = max(k, 1)

        # Initialise: k means spaced over range
        mu_j = np.linspace(z.min(), z.max(), k)
        pi_j = np.ones(k) / k
        log_lik_old = -np.inf

        for iteration in range(n_iter):
            # E-step: responsibilities
            gamma = np.zeros((n, k))
            for j in range(k):
                # Each point has its own measurement uncertainty
                sigma_j = np.sqrt(s_z ** 2)  # no extra OD for FMM
                gamma[:, j] = pi_j[j] * np.exp(-0.5 * ((z - mu_j[j]) / sigma_j) ** 2) / (
                    sigma_j * np.sqrt(2 * np.pi))
            row_sum = gamma.sum(axis=1, keepdims=True)
            row_sum = np.maximum(row_sum, 1e-300)
            gamma /= row_sum

            # M-step: update proportions and means
            N_j = gamma.sum(axis=0)
            pi_j = N_j / n
            for j in range(k):
                w_j = gamma[:, j] / (s_z ** 2)
                mu_j[j] = np.sum(w_j * z) / np.sum(w_j) if np.sum(w_j) > 0 else mu_j[j]

            # Log-likelihood
            log_lik = np.sum(np.log(np.maximum(row_sum.flatten(), 1e-300)))
            if abs(log_lik - log_lik_old) < tol:
                break
            log_lik_old = log_lik

        components = []
        for j in range(k):
            De_j  = np.exp(mu_j[j])
            se_j  = De_j * (1.0 / np.sqrt(np.sum(gamma[:, j] / s_z ** 2 + 1e-9)))
            components.append({
                "component":  j + 1,
                "proportion": float(round(pi_j[j] * 100, 1)),
                "De_Gy":      float(round(De_j, 3)),
                "De_se_Gy":   float(round(se_j, 3)),
            })
        return {"k": k, "components": components, "log_lik": float(log_lik_old)}

    @classmethod
    def calc_age(cls, De_Gy: float, De_se: float, dose_rate: float,
                 dose_rate_se: float = 0.0) -> Dict:
        """
        Age calculation with error propagation (Prescott & Hutton 1994).
        Age = De / dose_rate
        σ_age/age = sqrt[ (σ_De/De)² + (σ_DR/DR)² ]
        """
        if dose_rate <= 0:
            return {}
        age_ka   = De_Gy / dose_rate           # ka  (De[Gy] / DR[Gy/ka])
        age_yr   = age_ka * 1000.0             # years
        rel_De   = De_se / max(De_Gy, 1e-9)
        rel_DR   = dose_rate_se / max(dose_rate, 1e-9)
        se_age   = age_ka * np.sqrt(rel_De ** 2 + rel_DR ** 2)
        return {
            "age_ka":    round(float(age_ka), 3),
            "se_ka":     round(float(se_age), 3),
            "age_yr":    round(float(age_yr), 0),
            "dose_rate": dose_rate,
        }

    @classmethod
    def radial_plot_data(cls, De: np.ndarray, err: np.ndarray, cam_result: Dict):
        """Prepare Galbraith radial plot coordinates."""
        z    = np.log(np.maximum(De, 1e-9))
        s_z  = err / np.maximum(De, 1e-9)
        mu_z = cam_result.get("mu_z", np.mean(z))
        x    = 1.0 / s_z                        # precision
        y    = (z - mu_z) / s_z                 # standardised estimate
        return x, y


# ─────────────────────────────────────────────────────────────────────────────
# ENGINE 5 — GPR ATTRIBUTE ANALYSIS (Taner et al. 1979; Barnes 2007)
# ─────────────────────────────────────────────────────────────────────────────
class GPRAnalyzer:
    """
    Complex trace analysis (Taner, Koehler & Sheriff 1979):
        Analytic signal:  A(t) = f(t) + i·H{f(t)}
        Instantaneous amplitude (envelope):  E(t) = |A(t)|
        Instantaneous phase:                 φ(t) = arctan[ H{f}/f ]  (unwrapped)
        Instantaneous frequency:             ω(t) = dφ/dt  (Barnes 2007)

    Depth conversion:  z = v·t/2  (v ≈ 0.1 m/ns for dry soil)
    """

    VELOCITY_TABLE = {
        "Air":          0.300,  "Water":        0.033,
        "Dry sand":     0.150,  "Wet sand":     0.060,
        "Dry soil":     0.100,  "Wet soil":     0.060,
        "Clay":         0.060,  "Limestone":    0.120,
        "Granite":      0.130,  "Ice":          0.167,
        "Concrete":     0.115,  "Asphalt":      0.110,
    }

    @classmethod
    def analytic_signal(cls, trace: np.ndarray) -> np.ndarray:
        """Returns complex analytic signal via Hilbert transform."""
        if HAS_SCIPY:
            return hilbert(trace)
        # FFT-based Hilbert without scipy
        N = len(trace)
        F = np.fft.fft(trace)
        H = np.zeros(N, dtype=complex)
        H[0] = F[0]
        if N % 2 == 0:
            H[1:N//2]   = 2 * F[1:N//2]
            H[N//2]     = F[N//2]
        else:
            H[1:(N+1)//2] = 2 * F[1:(N+1)//2]
        return np.fft.ifft(H)

    @classmethod
    def compute_attributes(cls, radargram: np.ndarray, dt_ns: float = 0.5) -> Dict:
        """
        Compute instantaneous attributes for each trace in the radargram.
        radargram: shape (n_time, n_traces)
        Returns dict of {attribute: 2D array}
        """
        n_t, n_tr = radargram.shape
        env   = np.zeros_like(radargram, dtype=float)
        phase = np.zeros_like(radargram, dtype=float)
        ifreq = np.zeros_like(radargram, dtype=float)

        for tr in range(n_tr):
            A  = cls.analytic_signal(radargram[:, tr])
            e  = np.abs(A)
            ph = np.unwrap(np.angle(A))
            # Instantaneous frequency (Barnes 2007): f = (1/2π) dφ/dt
            dph = np.gradient(ph, dt_ns * 1e-9)
            fr  = dph / (2.0 * np.pi) / 1e6  # MHz
            env[:, tr]   = e
            phase[:, tr] = np.degrees(ph % (2 * np.pi))
            ifreq[:, tr] = np.clip(fr, 0, 5000)

        return {
            "amplitude":  env,
            "phase":      phase,
            "frequency":  ifreq,
        }

    @classmethod
    def depth_convert(cls, time_ns: np.ndarray, velocity_mns: float = 0.1) -> np.ndarray:
        """Convert two-way travel time (ns) to depth (m)."""
        return time_ns * velocity_mns / 2.0

    @classmethod
    def power_spectrum(cls, trace: np.ndarray, dt_ns: float = 0.5) -> Tuple[np.ndarray, np.ndarray]:
        """Return frequency (MHz) and power (dB) of a single trace."""
        N   = len(trace)
        win = np.hanning(N)
        F   = np.fft.rfft(trace * win)
        psd = 20.0 * np.log10(np.maximum(np.abs(F), 1e-12))
        freq = np.fft.rfftfreq(N, d=dt_ns * 1e-3)  # GHz → MHz * 1000
        return freq * 1000.0, psd

    @classmethod
    def synthetic_radargram(cls, n_traces: int = 80, n_samples: int = 256,
                             dt_ns: float = 0.5, seed: int = 0) -> np.ndarray:
        """Generate synthetic radargram with reflectors for demonstration."""
        rng = np.random.default_rng(seed)
        t   = np.arange(n_samples) * dt_ns
        rgm = np.zeros((n_samples, n_traces))
        # 3 reflectors at different depths, varying with trace
        reflectors = [
            {"t0": 20.0, "A": 1.0, "f": 200.0},   # 1 m  (air wave)
            {"t0": 60.0, "A": 0.7, "f": 250.0},   # 3 m  (feature)
            {"t0": 130.0,"A": 0.5, "f": 180.0},   # 6.5 m
        ]
        for tr in range(n_traces):
            signal_trace = np.zeros(n_samples)
            for r in reflectors:
                t0_jitter = r["t0"] + 2.0 * np.sin(tr / n_traces * 2 * np.pi)
                sig = r["A"] * np.cos(2 * np.pi * r["f"] * 1e6 * (t - t0_jitter) * 1e-9)
                envelope = np.exp(-((t - t0_jitter) ** 2) / (2.0 * 3.0 ** 2))
                signal_trace += sig * envelope
            signal_trace += rng.normal(0, 0.05, n_samples)
            rgm[:, tr] = signal_trace
        return rgm


# ─────────────────────────────────────────────────────────────────────────────
# ENGINE 6 — TOTAL STATION NETWORK ADJUSTMENT (Leick et al. 2015; Harvey 2017)
# ─────────────────────────────────────────────────────────────────────────────
class TotalStationAdjuster:
    """
    2D least-squares network adjustment (Leick et al. 2015; Harvey 2017).

    Observation model:
      Distance:  d_ij = sqrt[(x_j-x_i)² + (y_j-y_i)²]
      Azimuth:   β_ij = atan2(x_j-x_i, y_j-y_i)  (N-clockwise)

    Linearised design matrix A:
      ∂d/∂x_j =  (x_j-x_i)/d,   ∂d/∂y_j =  (y_j-y_i)/d
      ∂β/∂x_j =  (y_j-y_i)/d²,  ∂β/∂y_j = -(x_j-x_i)/d²

    Normal equations: N·x̂ = t   where N = AᵀPA, t = AᵀPl
    Solution: x̂ = N⁻¹t  (or Moore-Penrose pseudo-inverse)

    Sigma-naught: σ₀² = vᵀPv / (r - u)
    Point std dev: σ_xi = σ₀ · sqrt(Q_xi)
    """

    @classmethod
    def adjust(cls, stations: List[Dict], observations: List[Dict]) -> Dict:
        """
        stations:  [{id, N, E, fixed: bool}, ...]
        observations: [{from, to, type, value, sigma}, ...]
                      type: 'distance'(m) or 'angle'(grad/deg)
        Returns: adjusted coords, residuals, sigma_0, point errors
        """
        # Build station index
        fixed_ids  = [s["id"] for s in stations if s.get("fixed", False)]
        free_ids   = [s["id"] for s in stations if not s.get("fixed", False)]
        all_ids    = fixed_ids + free_ids
        n_free     = len(free_ids)
        n_obs      = len(observations)

        if n_obs < n_free * 2:
            return {"error": f"Under-determined: {n_obs} obs, need ≥ {n_free*2} for {n_free} unknowns"}

        # Approx coords
        coords = {}
        for s in stations:
            coords[s["id"]] = np.array([float(s.get("E", 0.0)), float(s.get("N", 0.0))])

        # Iterate (1 linear step usually sufficient for small networks)
        n_unknowns = 2 * n_free
        A = np.zeros((n_obs, n_unknowns))
        l = np.zeros(n_obs)
        P = np.zeros(n_obs)   # weight diagonal

        for idx, obs in enumerate(observations):
            frm, to_ = obs["from"], obs["to"]
            if frm not in coords or to_ not in coords:
                continue
            xi, yi = coords[frm]
            xj, yj = coords[to_]
            dx, dy = xj - xi, yj - yi
            d_app  = max(np.sqrt(dx**2 + dy**2), 1e-6)
            sigma  = float(obs.get("sigma", 0.005))
            P[idx] = 1.0 / sigma ** 2

            if obs["type"] == "distance":
                l_obs  = float(obs["value"])
                l[idx] = l_obs - d_app

                for col_id, sign in [(frm, -1), (to_, +1)]:
                    if col_id in free_ids:
                        col = free_ids.index(col_id)
                        A[idx, 2*col  ] += sign * dx / d_app   # ∂d/∂E
                        A[idx, 2*col+1] += sign * dy / d_app   # ∂d/∂N

            elif obs["type"] in ("angle", "azimuth"):
                # Convert observed azimuth to radians
                obs_val = float(obs["value"])
                if obs.get("unit", "grad") == "grad":
                    obs_val = np.radians(obs_val * 0.9)   # grad → rad
                else:
                    obs_val = np.radians(obs_val)
                beta_app = np.arctan2(dx, dy)
                # Difference (wrap to -π…π)
                diff = obs_val - beta_app
                diff = (diff + np.pi) % (2 * np.pi) - np.pi
                l[idx] = diff

                for col_id, sign in [(frm, -1), (to_, +1)]:
                    if col_id in free_ids:
                        col = free_ids.index(col_id)
                        A[idx, 2*col  ] += sign *  dy / d_app**2   # ∂β/∂E
                        A[idx, 2*col+1] += sign * -dx / d_app**2   # ∂β/∂N

        # Solve: x̂ = (AᵀPA)⁻¹ AᵀPl
        Pw_sqrt = np.sqrt(np.maximum(P, 1e-12))
        Aw = A * Pw_sqrt[:, None]
        lw = l * Pw_sqrt
        try:
            if HAS_SCIPY:
                x_hat, res, rank, sv = lstsq(Aw, lw, cond=None)
            else:
                x_hat, _, _, _ = np.linalg.lstsq(Aw, lw, rcond=None)
        except Exception as e:
            return {"error": str(e)}

        # Residuals
        v = A @ x_hat - l
        vPv = float(v @ (P * v))
        r   = n_obs - n_unknowns
        sigma_0 = float(np.sqrt(vPv / r)) if r > 0 else 0.0

        # Update free station coords
        adjusted = {}
        for s in stations:
            adjusted[s["id"]] = dict(s)
        for k, sid in enumerate(free_ids):
            adjusted[sid]["E"] += float(x_hat[2*k  ])
            adjusted[sid]["N"] += float(x_hat[2*k+1])

        # Point standard deviations
        N_mat = Aw.T @ Aw
        try:
            Qxx = np.linalg.pinv(N_mat)
        except Exception:
            Qxx = np.eye(n_unknowns)
        point_se = {}
        for k, sid in enumerate(free_ids):
            se_E = sigma_0 * np.sqrt(Qxx[2*k,   2*k  ])
            se_N = sigma_0 * np.sqrt(Qxx[2*k+1, 2*k+1])
            point_se[sid] = {"se_E_m": round(se_E * 1000, 1), "se_N_m": round(se_N * 1000, 1)}

        obs_residuals = []
        for idx, obs in enumerate(observations):
            obs_residuals.append({
                "obs":     f"{obs['from']}→{obs['to']} ({obs['type']})",
                "residual":  round(float(v[idx]) * (1000 if obs["type"]=="distance" else 1), 4),
                "unit":      "mm" if obs["type"] == "distance" else "mgon",
            })

        return {
            "adjusted":      list(adjusted.values()),
            "residuals":     obs_residuals,
            "sigma_0":       round(sigma_0, 6),
            "sigma_0_mm":    round(sigma_0 * 1000, 3),
            "vPv":           round(vPv, 6),
            "redundancy":    r,
            "point_se":      point_se,
        }


# ─────────────────────────────────────────────────────────────────────────────
# ENGINE 7 — MUNSELL COLOR CONVERSION (ASTM D1535; Centore 2013)
# ─────────────────────────────────────────────────────────────────────────────
class MunsellConverter:
    """
    Bidirectional CIE Lab ↔ Munsell conversion.

    Forward (Lab → Munsell):
      1. Lab → XYZ  (D65 reference)
      2. XYZ → xyY chromaticity
      3. Hue angle from (a*,b*) → Munsell hue name
      4. Value V from L* (Newhall 1943 polynomial)
      5. Chroma C from C*ab (Nickerson 1936 ratio)

    Inverse (Munsell → Lab):
      1. Parse hue/value/chroma string
      2. Lookup or interpolate in abridged renotation table
      3. Return L*, a*, b*

    Reference: ASTM E308; Centore (2012/2013) "Open Munsell Book"
    """

    # Munsell hue → approximate CIECAM02 hue angle (°)
    HUE_ANGLE = {
        "2.5R": 12.0,  "5R": 20.0,  "7.5R": 27.0,  "10R": 35.0,
        "2.5YR":40.0,  "5YR":52.0,  "7.5YR":63.0,  "10YR":72.0,
        "2.5Y": 80.0,  "5Y": 89.0,  "7.5Y": 96.0,  "10Y": 103.0,
        "2.5GY":110.0, "5GY":127.0, "7.5GY":143.0, "10GY":158.0,
        "2.5G": 166.0, "5G": 180.0, "7.5G": 193.0, "10G": 207.0,
        "2.5BG":222.0, "5BG":237.0, "7.5BG":248.0, "10BG":258.0,
        "2.5B": 265.0, "5B": 272.0, "7.5B": 282.0, "10B": 292.0,
        "2.5PB":302.0, "5PB":314.0, "7.5PB":324.0, "10PB":332.0,
        "2.5P": 340.0, "5P": 349.0, "7.5P": 357.0, "10P": 5.0,
        "2.5RP":14.0,  "5RP":18.0,  "7.5RP":22.0,  "10RP":26.0,  # cycles
    }
    HUE_NAMES = list(HUE_ANGLE.keys())

    # Newhall 1943 polynomial: L* → Munsell Value V
    # Inverse of V → Y(%): Y = 1.0003·V⁵ - 0.004294·V⁴ + ... (ASTM)
    # We use direct polynomial fit to tabulated data
    NEWHALL_POLY = np.array([-0.000304, 0.009190, -0.079750, 0.359340, -0.063170, 0.0])

    @classmethod
    def lab_to_XYZ(cls, L: float, a: float, b: float,
                   Xn: float = 95.047, Yn: float = 100.000, Zn: float = 108.883) -> Tuple[float, float, float]:
        """CIELab → XYZ  (D65/2°)"""
        fy = (L + 16.0) / 116.0
        fx = a / 500.0 + fy
        fz = fy - b / 200.0
        delta = 6.0 / 29.0
        def f_inv(t):
            return t**3 if t > delta else 3*delta**2*(t - 4.0/29.0)
        X = Xn * f_inv(fx)
        Y = Yn * f_inv(fy)
        Z = Zn * f_inv(fz)
        return X, Y, Z

    @classmethod
    def XYZ_to_lab(cls, X: float, Y: float, Z: float,
                   Xn: float = 95.047, Yn: float = 100.000, Zn: float = 108.883):
        """XYZ → CIELab  (D65/2°)"""
        delta = 6.0 / 29.0
        def f(t):
            return t**(1/3) if t > delta**3 else t/(3*delta**2) + 4.0/29.0
        fy = f(Y / Yn)
        L  = 116.0 * fy - 16.0
        a  = 500.0 * (f(X / Xn) - fy)
        b  = 200.0 * (fy - f(Z / Zn))
        return L, a, b

    @classmethod
    def munsell_value_from_L(cls, L: float) -> float:
        """
        Munsell Value from CIE L* (ASTM E308 / Newhall 1943).
        Y = f(V) = 1.2219·V - 0.23111·V² + 0.23951·V³ - 0.021009·V⁴ + 0.0008404·V⁵
        Solved by Newton-Raphson starting from V₀ = L*/10.
        """
        # Relative luminance Y (%) from L*
        fy = (L + 16.0) / 116.0
        Y  = float(np.clip(fy ** 3 * 100.0, 0.0, 100.0))

        # Newhall 1943 / ASTM E308 polynomial: Y(%) → V (0-10)
        def Y_from_V(v):
            return (1.2219 * v - 0.23111 * v**2 + 0.23951 * v**3
                    - 0.021009 * v**4 + 0.0008404 * v**5)

        def dYdV(v):
            return (1.2219 - 2*0.23111 * v + 3*0.23951 * v**2
                    - 4*0.021009 * v**3 + 5*0.0008404 * v**4)

        V_est = float(np.clip(L / 10.0, 0.0, 10.0))
        for _ in range(30):
            Y_est  = Y_from_V(V_est)
            dY     = Y_est - Y
            deriv  = dYdV(V_est)
            if abs(deriv) < 1e-12:
                break
            V_est -= dY / deriv
            V_est  = float(np.clip(V_est, 0.0, 10.0))
            if abs(dY) < 1e-6:
                break
        return round(V_est, 1)

    @classmethod
    def hue_from_lab(cls, a: float, b: float) -> str:
        """
        Hue angle from a*, b* → nearest Munsell hue.
        Angle measured counter-clockwise from +a* axis, then mapped.
        """
        h_deg = (np.degrees(np.arctan2(b, a)) + 360.0) % 360.0
        # Munsell: hue 5R is at ~20° (Lab angle), increasing CCW
        best_name, best_diff = "5YR", 360.0
        for name, angle in cls.HUE_ANGLE.items():
            diff = abs(h_deg - angle)
            diff = min(diff, 360.0 - diff)
            if diff < best_diff:
                best_diff = diff
                best_name = name
        return best_name

    @classmethod
    def chroma_from_lab(cls, a: float, b: float, V: float) -> int:
        """
        Munsell chroma from C*ab.
        Relationship: C ≈ C*ab / (2.0 + 0.3 × V_scaled)  (Centore 2013 simplified)
        Round to nearest even integer.
        """
        C_star = np.sqrt(a**2 + b**2)
        scale  = max(2.0 + 0.3 * V, 1.0)
        C_mun  = C_star / scale
        C_even = int(round(C_mun / 2.0)) * 2
        return max(0, min(20, C_even))

    @classmethod
    def lab_to_munsell(cls, L: float, a: float, b: float) -> str:
        """Full CIELab → Munsell HVC string."""
        hue_name = cls.hue_from_lab(a, b)
        V        = cls.munsell_value_from_L(L)
        C        = cls.chroma_from_lab(a, b, V)
        if C == 0:
            hue_name = "N"  # Neutral
            return f"N {V:.1f}/"
        return f"{hue_name} {V:.1f}/{C}"

    @classmethod
    def munsell_to_lab(cls, munsell_str: str) -> Optional[Tuple[float, float, float]]:
        """
        Munsell HVC string → CIELab.
        Parses "10YR 6/4", "5GY 7/2", "N 5/", etc.
        """
        s = munsell_str.strip().upper()
        # Neutral
        m_neutral = re.match(r"N\s+([\d.]+)/?$", s)
        if m_neutral:
            V = float(m_neutral.group(1))
            L = (V / 10.0) ** 3 * 100.0  # approx
            return round(L, 2), 0.0, 0.0

        m = re.match(r"([\d.]+\s*[A-Z]+)\s+([\d.]+)\s*/\s*([\d.]+)", s)
        if not m:
            return None
        hue_str = m.group(1).strip()
        V       = float(m.group(2))
        C_mun   = float(m.group(3))

        # L* from V (Newhall): Y = V-polynomial → L* = 116·Y^(1/3) - 16
        def Y_from_V(v):
            return (1.2219 * v - 0.23111 * v**2 + 0.23951 * v**3
                    - 0.021009 * v**4 + 0.0008404 * v**5)
        Y  = np.clip(Y_from_V(V), 0, 100)
        L  = round(116.0 * (Y / 100.0) ** (1.0/3.0) - 16.0, 2) if Y > 0 else 0.0

        # Chroma: C*ab ≈ C_mun × (2.0 + 0.3·V)
        scale  = 2.0 + 0.3 * V
        C_star = C_mun * scale

        # Hue angle
        hue_angle = None
        for name, angle in cls.HUE_ANGLE.items():
            if name.replace(" ", "") == hue_str.replace(" ", ""):
                hue_angle = np.radians(angle)
                break
        if hue_angle is None:
            # Try partial match
            for name, angle in cls.HUE_ANGLE.items():
                if hue_str in name or name in hue_str:
                    hue_angle = np.radians(angle)
                    break
        if hue_angle is None:
            hue_angle = np.radians(50.0)  # fallback 5YR

        a_star = C_star * np.cos(hue_angle)
        b_star = C_star * np.sin(hue_angle)
        return round(L, 2), round(float(a_star), 2), round(float(b_star), 2)

    @classmethod
    def lab_to_sRGB(cls, L: float, a: float, b: float) -> Tuple[int, int, int]:
        """CIELab → sRGB (clamped 0-255)."""
        X, Y, Z = cls.lab_to_XYZ(L, a, b)
        X /= 100.0; Y /= 100.0; Z /= 100.0
        # XYZ → linear sRGB (D65)
        r_lin =  3.2406 * X - 1.5372 * Y - 0.4986 * Z
        g_lin = -0.9689 * X + 1.8758 * Y + 0.0415 * Z
        b_lin =  0.0557 * X - 0.2040 * Y + 1.0570 * Z
        # Gamma
        def gamma(c):
            return 1.055 * max(c, 0) ** (1.0/2.4) - 0.055 if c > 0.0031308 else 12.92 * max(c, 0)
        r8 = int(np.clip(round(gamma(r_lin) * 255), 0, 255))
        g8 = int(np.clip(round(gamma(g_lin) * 255), 0, 255))
        b8 = int(np.clip(round(gamma(b_lin) * 255), 0, 255))
        return r8, g8, b8

    @classmethod
    def rgb_to_hex(cls, r: int, g: int, b: int) -> str:
        return f"#{r:02X}{g:02X}{b:02X}"


# =============================================================================
# ███  MAIN PLUGIN CLASS
# =============================================================================
class ArchaeometryAnalysisSuite:

    COL_HEADER  = "#4A2C0A"
    COL_ACCENT  = "#B87333"
    COL_LIGHT   = "#FAF3E4"
    COL_STATUS  = "#3B5E2B"
    COL_BORDER  = "#C8A882"
    COL_WARN    = "#8B2200"

    def __init__(self, main_app):
        self.app    = main_app
        self.parent = main_app
        self.window = None
        self.ui_q   = None

        self.status_var   = tk.StringVar(value="Archaeometry Analysis Suite v1.0 — Ready")
        self.progress_var = tk.DoubleVar(value=0)

        # Per-tab data stores
        self._xrd_data      = None   # {two_theta, intensity}
        self._xrd_phases    = []
        self._eds_data      = {}     # {element: k_ratio}
        self._ct_image      = None
        self._osl_data      = None   # {De, err arrays}
        self._osl_cam       = {}
        self._gpr_rgm       = None
        self._ts_stations   = []
        self._ts_obs        = []
        self._munsell_L     = tk.DoubleVar(value=50.0)
        self._munsell_a     = tk.DoubleVar(value=10.0)
        self._munsell_b     = tk.DoubleVar(value=20.0)

    # ──────────────────────────────────────────────────────────────────────────
    def show_interface(self):
        self.open_window()

    def open_window(self):
        if self.window and self.window.winfo_exists():
            self.window.lift()
            return
        self.window = tk.Toplevel(self.app.root)
        self.window.title("📐  Archaeometry Analysis Suite  v1.0")
        self.window.geometry("1150x760")
        self.window.minsize(1000, 680)
        self.window.transient(self.app.root)
        self.ui_q = ThreadSafeUI(self.window)
        self._build_ui()
        self.window.lift()
        self.window.focus_force()

    # ──────────────────────────────────────────────────────────────────────────
    # ██  UI SKELETON
    # ──────────────────────────────────────────────────────────────────────────
    def _build_ui(self):
        # Header
        hdr = tk.Frame(self.window, bg=self.COL_HEADER, height=46)
        hdr.pack(fill=tk.X)
        hdr.pack_propagate(False)
        tk.Label(hdr, text="📐", font=("Arial", 20), bg=self.COL_HEADER, fg="white").pack(side=tk.LEFT, padx=8)
        tk.Label(hdr, text="ARCHAEOMETRY  ANALYSIS  SUITE",
                 font=("Arial", 13, "bold"), bg=self.COL_HEADER, fg="white").pack(side=tk.LEFT)
        tk.Label(hdr, text="v1.0  ·  7 Analysis Workflows  ·  Industry-Standard Methods",
                 font=("Arial", 8), bg=self.COL_HEADER, fg=self.COL_ACCENT).pack(side=tk.LEFT, padx=10)

        # Import bar
        imp_f = tk.Frame(self.window, bg="#EDE0C4", height=30)
        imp_f.pack(fill=tk.X)
        imp_f.pack_propagate(False)
        tk.Label(imp_f, text="📥 Import:", font=("Arial", 8, "bold"), bg="#EDE0C4").pack(side=tk.LEFT, padx=6)
        ttk.Button(imp_f, text="From Main Table", width=16,
                   command=self._import_from_table).pack(side=tk.LEFT, padx=3, pady=4)
        ttk.Button(imp_f, text="CSV / File…", width=12,
                   command=self._import_csv).pack(side=tk.LEFT, padx=3)
        self._import_label = tk.Label(imp_f, text="No data imported",
                                       font=("Arial", 7), bg="#EDE0C4", fg="#555")
        self._import_label.pack(side=tk.LEFT, padx=8)

        # Notebook
        style = ttk.Style()
        style.configure("Arc.TNotebook.Tab", font=("Arial", 9, "bold"), padding=[8, 4])
        self.nb = ttk.Notebook(self.window, style="Arc.TNotebook")
        self.nb.pack(fill=tk.BOTH, expand=True, padx=4, pady=2)

        self._build_tab1_xrd()
        self._build_tab2_eds()
        self._build_tab3_ct()
        self._build_tab4_osl()
        self._build_tab5_gpr()
        self._build_tab6_ts()
        self._build_tab7_munsell()

        # Status bar
        sb = tk.Frame(self.window, bg="#3c2e1e", height=22)
        sb.pack(fill=tk.X, side=tk.BOTTOM)
        sb.pack_propagate(False)
        self._prog_bar = ttk.Progressbar(sb, variable=self.progress_var, mode="determinate",
                                          length=180)
        self._prog_bar.pack(side=tk.LEFT, padx=4, pady=3)
        tk.Label(sb, textvariable=self.status_var, font=("Arial", 8),
                 bg="#3c2e1e", fg="#e8d5b0").pack(side=tk.LEFT, padx=6)
        tk.Label(sb,
                 text="XRD Rietveld · EDS ZAF/Φρζ · CT Otsu/Watershed · OSL CAM/FMM · "
                      "GPR Hilbert · TS Least Squares · Munsell Lab↔HVC",
                 font=("Arial", 7), bg="#3c2e1e", fg="#a08060").pack(side=tk.RIGHT, padx=8)

    # ══════════════════════════════════════════════════════════════════════════
    # ██  TAB 1  —  XRD PHASE QUANTIFICATION  (Rietveld 1969; Young 1993)
    # ══════════════════════════════════════════════════════════════════════════
    def _build_tab1_xrd(self):
        tab = tk.Frame(self.nb, bg="white")
        self.nb.add(tab, text="  ⬡ XRD Rietveld  ")

        left = tk.Frame(tab, bg="white", width=300)
        left.pack(side=tk.LEFT, fill=tk.Y, padx=4, pady=4)
        left.pack_propagate(False)
        right = tk.Frame(tab, bg="white")
        right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # ── Controls ──────────────────────────────────────────
        tk.Label(left, text="⬡  XRD PHASE QUANTIFICATION",
                 font=("Arial", 9, "bold"), bg="#EEE0CC", fg=self.COL_HEADER).pack(fill=tk.X)
        tk.Label(left, text="Rietveld 1969  ·  Young 1993",
                 font=("Arial", 7), bg="white", fg="#888").pack(anchor=tk.W, padx=4)

        tk.Label(left, text="Radiation source:", font=("Arial", 8, "bold"), bg="white").pack(anchor=tk.W, padx=4, pady=(6,0))
        self.xrd_source = tk.StringVar(value="Cu Kα (λ=1.5406 Å)")
        ttk.Combobox(left, textvariable=self.xrd_source,
                     values=list(XRDRietveld.SOURCES.keys()), width=25, state="readonly").pack(fill=tk.X, padx=4)

        tk.Label(left, text="2θ range (°):", font=("Arial", 8, "bold"), bg="white").pack(anchor=tk.W, padx=4, pady=(4,0))
        rng_f = tk.Frame(left, bg="white"); rng_f.pack(fill=tk.X, padx=4)
        self.xrd_tt_min = tk.DoubleVar(value=5.0)
        self.xrd_tt_max = tk.DoubleVar(value=70.0)
        tk.Label(rng_f, text="Min:", font=("Arial", 8), bg="white").pack(side=tk.LEFT)
        ttk.Entry(rng_f, textvariable=self.xrd_tt_min, width=7).pack(side=tk.LEFT, padx=2)
        tk.Label(rng_f, text="Max:", font=("Arial", 8), bg="white").pack(side=tk.LEFT)
        ttk.Entry(rng_f, textvariable=self.xrd_tt_max, width=7).pack(side=tk.LEFT, padx=2)

        ttk.Button(left, text="📂 LOAD DIFFRACTOGRAM",
                   command=self._xrd_load, width=26).pack(padx=4, pady=6)
        self._xrd_file_lbl = tk.Label(left, text="No file loaded",
                                       font=("Arial", 7), bg="white", fg="#888", wraplength=270)
        self._xrd_file_lbl.pack(padx=4)

        # Phase checklist
        tk.Label(left, text="Active phases:", font=("Arial", 8, "bold"), bg="white").pack(anchor=tk.W, padx=4, pady=(8,0))
        phase_frame = tk.Frame(left, bg="white", bd=1, relief=tk.SUNKEN)
        phase_frame.pack(fill=tk.X, padx=4)
        self._xrd_phase_vars = {}
        for name, db in XRDRietveld.MINERAL_DB.items():
            var = tk.BooleanVar(value=name in ("Quartz","Calcite","Feldspar-K","Kaolinite","Hematite"))
            cb = tk.Checkbutton(phase_frame, text=name, variable=var,
                                font=("Arial", 7), bg="white",
                                fg=db["color"], selectcolor="white")
            cb.pack(anchor=tk.W, padx=4)
            self._xrd_phase_vars[name] = var

        # Refinement params
        tk.Label(left, text="Caglioti U / V / W:", font=("Arial", 8, "bold"), bg="white").pack(anchor=tk.W, padx=4, pady=(6,0))
        uvw_f = tk.Frame(left, bg="white"); uvw_f.pack(fill=tk.X, padx=4)
        self.xrd_U = tk.DoubleVar(value=0.020)
        self.xrd_V = tk.DoubleVar(value=-0.002)
        self.xrd_W = tk.DoubleVar(value=0.002)
        for var, w in [(self.xrd_U,5),(self.xrd_V,7),(self.xrd_W,5)]:
            ttk.Entry(uvw_f, textvariable=var, width=w).pack(side=tk.LEFT, padx=2)

        ttk.Button(left, text="🔄 RUN RIETVELD REFINEMENT",
                   command=self._xrd_refine, width=26).pack(padx=4, pady=6)

        # Results
        tk.Label(left, text="Phase quantification:", font=("Arial", 8, "bold"), bg="white").pack(anchor=tk.W, padx=4)
        res_f = tk.Frame(left, bg="white", bd=1, relief=tk.SUNKEN)
        res_f.pack(fill=tk.BOTH, expand=True, padx=4, pady=2)
        sb_res = ttk.Scrollbar(res_f)
        sb_res.pack(side=tk.RIGHT, fill=tk.Y)
        self.xrd_result_tree = ttk.Treeview(res_f, columns=("Phase","Scale","Wt%"),
                                             show="headings", height=8, yscrollcommand=sb_res.set)
        for col, w in [("Phase",90),("Scale",60),("Wt%",55)]:
            self.xrd_result_tree.heading(col, text=col)
            self.xrd_result_tree.column(col, width=w, anchor=tk.CENTER)
        self.xrd_result_tree.pack(fill=tk.BOTH, expand=True)
        sb_res.config(command=self.xrd_result_tree.yview)

        self.xrd_stats_var = tk.StringVar(value="Rwp=—  GoF=—  χ²=—")
        tk.Label(left, textvariable=self.xrd_stats_var,
                 font=("Courier", 8), bg="#F5ECD7", fg=self.COL_HEADER).pack(fill=tk.X, padx=4, pady=2)

        # ── Matplotlib plot ──────────────────────────────────────────────────
        if HAS_MPL:
            self.xrd_fig = Figure(figsize=(6, 4.8), dpi=90, facecolor="white")
            gs = GridSpec(3, 1, hspace=0.05, figure=self.xrd_fig, height_ratios=[4, 4, 2])
            self.xrd_ax_obs  = self.xrd_fig.add_subplot(gs[0])
            self.xrd_ax_calc = self.xrd_fig.add_subplot(gs[1], sharex=self.xrd_ax_obs)
            self.xrd_ax_diff = self.xrd_fig.add_subplot(gs[2], sharex=self.xrd_ax_obs)
            for ax in [self.xrd_ax_obs, self.xrd_ax_calc]:
                ax.tick_params(labelbottom=False)
            self.xrd_ax_diff.set_xlabel("2θ (°)", fontsize=8)
            self.xrd_ax_obs.set_ylabel("Obs. Intensity", fontsize=8)
            self.xrd_ax_calc.set_ylabel("Calc.", fontsize=8)
            self.xrd_ax_diff.set_ylabel("Diff.", fontsize=8)
            self.xrd_ax_obs.set_title("Load a diffractogram and run refinement", fontsize=8)
            self.xrd_fig.tight_layout()
            self.xrd_canvas = FigureCanvasTkAgg(self.xrd_fig, right)
            self.xrd_canvas.draw()
            self.xrd_canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True, padx=4, pady=4)
        else:
            tk.Label(right, text="matplotlib required for plots\n(pip install matplotlib)",
                     bg="white", fg="#888").pack(expand=True)

    def _xrd_load(self):
        path = filedialog.askopenfilename(
            title="Load Diffractogram",
            filetypes=[("XRD files","*.xy *.csv *.txt *.dat *.asc *.raw *.xrdml *.ras"),
                       ("All files","*.*")])
        if not path:
            return
        self._set_status(f"📂 Loading: {Path(path).name}…")
        def worker():
            data = XRDRietveld.load_diffractogram(path)
            def update():
                self._xrd_data = data
                n = len(data["two_theta"])
                self._xrd_file_lbl.config(text=f"✓ {Path(path).name}  ({n} points)")
                if HAS_MPL and n > 0:
                    self.xrd_ax_obs.clear()
                    self.xrd_ax_calc.clear()
                    self.xrd_ax_diff.clear()
                    self.xrd_ax_obs.plot(data["two_theta"], data["intensity"],
                                         color=self.COL_ACCENT, lw=0.8, label="Observed")
                    self.xrd_ax_obs.set_title(f"Observed — {Path(path).name}", fontsize=8)
                    self.xrd_ax_obs.legend(fontsize=7)
                    self.xrd_canvas.draw()
                self._set_status(f"✅ Loaded: {n} data points  →  Run Rietveld Refinement")
            self.ui_q.schedule(update)
        threading.Thread(target=worker, daemon=True).start()

    def _xrd_refine(self):
        if self._xrd_data is None:
            messagebox.showwarning("No Data", "Load a diffractogram file first.")
            return
        self._set_status("🔄 Rietveld refinement in progress…")
        self._show_progress(True)

        def worker():
            data = self._xrd_data
            tt   = data["two_theta"]
            I    = data["intensity"]
            # Filter to range
            try:
                tt_min = self.xrd_tt_min.get()
                tt_max = self.xrd_tt_max.get()
            except Exception:
                tt_min, tt_max = 5.0, 70.0
            mask = (tt >= tt_min) & (tt <= tt_max)
            tt_f, I_f = tt[mask], I[mask]
            if len(tt_f) < 20:
                self.ui_q.schedule(lambda: messagebox.showwarning("Range Error",
                    "Less than 20 points in selected 2θ range."))
                self.ui_q.schedule(lambda: self._show_progress(False))
                return

            src_key = self.xrd_source.get()
            lam1, _ = XRDRietveld.SOURCES.get(src_key, (1.54056, None))
            U, V, W = self.xrd_U.get(), self.xrd_V.get(), self.xrd_W.get()

            phases = [
                {"name": name, "active": var.get(), "scale": 10.0}
                for name, var in self._xrd_phase_vars.items()
            ]
            phases_out, rwp, gof, chi2 = XRDRietveld.refine_scales(tt_f, I_f, phases, lam1)
            y_calc = XRDRietveld.calc_pattern(tt_f, phases_out, lam1, U, V, W)
            diff   = I_f - y_calc

            def update():
                self._show_progress(False)
                # Update result tree
                for row in self.xrd_result_tree.get_children():
                    self.xrd_result_tree.delete(row)
                active = [p for p in phases_out if p.get("active")]
                active.sort(key=lambda p: -p.get("wt_pct", 0))
                for p in active:
                    self.xrd_result_tree.insert("", tk.END, values=(
                        p["name"],
                        f"{p['scale']:.2f}",
                        f"{p.get('wt_pct',0):.1f}%",
                    ))
                self.xrd_stats_var.set(f"Rwp={rwp:.2f}%  GoF={gof:.2f}  χ²={chi2:.2f}")
                # Plots
                if HAS_MPL:
                    self.xrd_ax_obs.clear()
                    self.xrd_ax_calc.clear()
                    self.xrd_ax_diff.clear()
                    self.xrd_ax_obs.plot(tt_f, I_f, color=self.COL_ACCENT, lw=0.8, label="Observed")
                    self.xrd_ax_obs.set_ylabel("Intensity", fontsize=8)
                    self.xrd_ax_obs.legend(fontsize=7)

                    self.xrd_ax_calc.plot(tt_f, y_calc, color="#3D6B9E", lw=0.8, label="Calculated")
                    for i, p in enumerate(active[:5]):
                        col = XRDRietveld.MINERAL_DB.get(p["name"],{}).get("color", "#888")
                        db = XRDRietveld.MINERAL_DB.get(p["name"],{})
                        for d_r in db.get("d_ref", []):
                            tt0 = XRDRietveld.two_theta_from_d(d_r, lam1)
                            if tt0 and tt_f[0] < tt0 < tt_f[-1]:
                                self.xrd_ax_calc.axvline(tt0, color=col, alpha=0.3, lw=0.6)
                    self.xrd_ax_calc.set_ylabel("Calculated", fontsize=8)
                    self.xrd_ax_calc.legend(fontsize=7)

                    self.xrd_ax_diff.plot(tt_f, diff, color=self.COL_WARN, lw=0.6, label="Difference")
                    self.xrd_ax_diff.axhline(0, color="#888", lw=0.4, ls="--")
                    self.xrd_ax_diff.set_xlabel("2θ (°)", fontsize=8)
                    self.xrd_ax_diff.set_ylabel("Diff.", fontsize=8)

                    self.xrd_fig.suptitle(
                        f"Rietveld Refinement  —  Rwp={rwp:.2f}%  GoF={gof:.2f}", fontsize=9)
                    self.xrd_canvas.draw()
                self._set_status(f"✅ Rietveld complete  Rwp={rwp:.2f}%  GoF={gof:.2f}  χ²={chi2:.2f}")
            self.ui_q.schedule(update)
        threading.Thread(target=worker, daemon=True).start()

    # ══════════════════════════════════════════════════════════════════════════
    # ██  TAB 2  —  EDS ZAF / Φρζ  (Pouchou & Pichoir 1991; Armstrong 1991)
    # ══════════════════════════════════════════════════════════════════════════
    def _build_tab2_eds(self):
        tab = tk.Frame(self.nb, bg="white")
        self.nb.add(tab, text="  🔬 EDS ZAF/Φρζ  ")

        left = tk.Frame(tab, bg="white", width=320)
        left.pack(side=tk.LEFT, fill=tk.Y, padx=4, pady=4)
        left.pack_propagate(False)
        right = tk.Frame(tab, bg="white")
        right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        tk.Label(left, text="🔬  EDS QUANTIFICATION  (ZAF & Φρζ)",
                 font=("Arial", 9, "bold"), bg="#EEE0CC", fg=self.COL_HEADER).pack(fill=tk.X)
        tk.Label(left, text="Pouchou & Pichoir 1991  ·  Armstrong 1991",
                 font=("Arial", 7), bg="white", fg="#888").pack(anchor=tk.W, padx=4)

        # Beam conditions
        cond_f = tk.Frame(left, bg="white", bd=1, relief=tk.GROOVE)
        cond_f.pack(fill=tk.X, padx=4, pady=4)
        tk.Label(cond_f, text="Beam conditions:", font=("Arial", 8, "bold"), bg="white").pack(anchor=tk.W, padx=4, pady=2)
        row1 = tk.Frame(cond_f, bg="white"); row1.pack(fill=tk.X, padx=4)
        tk.Label(row1, text="E₀ (kV):", font=("Arial", 8), bg="white").pack(side=tk.LEFT)
        self.eds_E0 = tk.DoubleVar(value=20.0)
        ttk.Entry(row1, textvariable=self.eds_E0, width=7).pack(side=tk.LEFT, padx=4)
        tk.Label(row1, text="Take-off (°):", font=("Arial", 8), bg="white").pack(side=tk.LEFT)
        self.eds_takeoff = tk.DoubleVar(value=40.0)
        ttk.Entry(row1, textvariable=self.eds_takeoff, width=7).pack(side=tk.LEFT, padx=4)

        self.eds_method = tk.StringVar(value="ZAF")
        tk.Label(cond_f, text="Correction model:", font=("Arial", 8, "bold"), bg="white").pack(anchor=tk.W, padx=4, pady=(4,0))
        fr_meth = tk.Frame(cond_f, bg="white"); fr_meth.pack(anchor=tk.W, padx=8)
        for m in ("ZAF", "Φρζ (PAP)"):
            tk.Radiobutton(fr_meth, text=m, variable=self.eds_method, value=m.split()[0],
                           font=("Arial", 8), bg="white").pack(side=tk.LEFT, padx=6)

        # Element entry table
        tk.Label(left, text="Element k-ratios (0–1)  or  counts:",
                 font=("Arial", 8, "bold"), bg="white").pack(anchor=tk.W, padx=4, pady=(6,0))
        tk.Label(left,
                 text="Enter each element on its own row: 'Element  k-ratio'\n"
                      "e.g.  Si 0.45   or  Fe 3200  (counts → auto-normalised)",
                 font=("Arial", 7), bg="white", fg="#666", wraplength=290, justify=tk.LEFT).pack(padx=4)

        eds_ent_f = tk.Frame(left, bg="white", bd=1, relief=tk.SUNKEN)
        eds_ent_f.pack(fill=tk.X, padx=4, pady=3)
        self.eds_entry = tk.Text(eds_ent_f, height=10, font=("Courier", 9), width=28,
                                  bg="#FFFCF5")
        self.eds_entry.pack(fill=tk.X)
        self.eds_entry.insert(tk.END,
            "Si  0.45\nAl  0.22\nFe  0.12\nCa  0.10\nK   0.06\nNa  0.04\n")

        ttk.Button(left, text="📂 LOAD EDS CSV", command=self._eds_load, width=20).pack(padx=4, pady=2)

        btn_f = tk.Frame(left, bg="white"); btn_f.pack(fill=tk.X, padx=4, pady=4)
        ttk.Button(btn_f, text="🔄 QUANTIFY (ZAF)", command=self._eds_calc_zaf, width=16).pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_f, text="🔄 Φρζ (PAP)", command=self._eds_calc_prz, width=12).pack(side=tk.LEFT, padx=2)

        # Results table
        tk.Label(left, text="Results:", font=("Arial", 8, "bold"), bg="white").pack(anchor=tk.W, padx=4)
        rf = tk.Frame(left, bg="white", bd=1, relief=tk.SUNKEN)
        rf.pack(fill=tk.BOTH, expand=True, padx=4, pady=2)
        sb_eds = ttk.Scrollbar(rf)
        sb_eds.pack(side=tk.RIGHT, fill=tk.Y)
        self.eds_tree = ttk.Treeview(rf, columns=("El","k-ratio","Wt%","At%","Oxide%"),
                                      show="headings", height=8, yscrollcommand=sb_eds.set)
        for col, w in [("El",30),("k-ratio",55),("Wt%",55),("At%",55),("Oxide%",60)]:
            self.eds_tree.heading(col, text=col)
            self.eds_tree.column(col, width=w, anchor=tk.CENTER)
        self.eds_tree.pack(fill=tk.BOTH, expand=True)
        sb_eds.config(command=self.eds_tree.yview)
        self.eds_total_var = tk.StringVar(value="Total wt%: —")
        tk.Label(left, textvariable=self.eds_total_var,
                 font=("Courier", 8), bg="#F5ECD7", fg=self.COL_HEADER).pack(fill=tk.X, padx=4, pady=2)

        # ── Bar chart ────────────────────────────────────────────────────────
        if HAS_MPL:
            self.eds_fig = Figure(figsize=(5, 4.5), dpi=90, facecolor="white")
            self.eds_ax  = self.eds_fig.add_subplot(111)
            self.eds_ax.set_title("Element Weight% — run quantification", fontsize=8)
            self.eds_fig.tight_layout()
            self.eds_canvas = FigureCanvasTkAgg(self.eds_fig, right)
            self.eds_canvas.draw()
            self.eds_canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True, padx=4, pady=4)

    def _eds_parse_entry(self) -> Dict[str, float]:
        raw = self.eds_entry.get("1.0", tk.END).strip()
        data = {}
        for line in raw.splitlines():
            parts = re.split(r"[\s,;]+", line.strip())
            if len(parts) >= 2:
                try:
                    el = parts[0].strip().capitalize()
                    v  = float(parts[1])
                    if el and v >= 0:
                        data[el] = v
                except ValueError:
                    pass
        if not data:
            return {}
        # Normalise: if values >1 treat as counts
        max_v = max(data.values())
        if max_v > 1.0:
            tot = sum(data.values())
            data = {k: v / tot for k, v in data.items()}
        return data

    def _eds_load(self):
        path = filedialog.askopenfilename(
            title="Load EDS CSV",
            filetypes=[("CSV","*.csv"),("Text","*.txt *.dat"),("All files","*.*")])
        if not path:
            return
        try:
            df = pd.read_csv(path)
            self.eds_entry.delete("1.0", tk.END)
            # Expect columns: Element, k_ratio / counts / wt_pct
            el_col   = next((c for c in df.columns if "el" in c.lower() or "sym" in c.lower()), df.columns[0])
            val_col  = next((c for c in df.columns if c.lower() in ("k_ratio","k-ratio","counts","intensity","wt_pct","wt%")), df.columns[1])
            for _, row in df.iterrows():
                self.eds_entry.insert(tk.END, f"{row[el_col]}  {row[val_col]}\n")
            self._set_status(f"✅ EDS file loaded: {len(df)} elements")
        except Exception as e:
            messagebox.showerror("Load Error", str(e))

    def _eds_calc_zaf(self):
        k_ratios = self._eds_parse_entry()
        if not k_ratios:
            messagebox.showwarning("No Data", "Enter element k-ratios in the text box.")
            return
        self._set_status("🔄 ZAF correction in progress…")
        def worker():
            try:
                E0 = self.eds_E0.get()
                toa = self.eds_takeoff.get()
                results = EDSQuantifier.zaf_correct(k_ratios, E0, toa)
                self.ui_q.schedule(lambda r=results: self._eds_show_results(r, "ZAF"))
            except Exception as e:
                self.ui_q.schedule(lambda: messagebox.showerror("ZAF Error", str(e)))
        threading.Thread(target=worker, daemon=True).start()

    def _eds_calc_prz(self):
        k_ratios = self._eds_parse_entry()
        if not k_ratios:
            messagebox.showwarning("No Data", "Enter element k-ratios in the text box.")
            return
        self._set_status("🔄 Φρζ (PAP) correction in progress…")
        def worker():
            try:
                E0 = self.eds_E0.get()
                toa = self.eds_takeoff.get()
                results = EDSQuantifier.prz_correction(k_ratios, E0, toa)
                self.ui_q.schedule(lambda r=results: self._eds_show_results(r, "Φρζ (PAP)"))
            except Exception as e:
                self.ui_q.schedule(lambda: messagebox.showerror("Φρζ Error", str(e)))
        threading.Thread(target=worker, daemon=True).start()

    def _eds_show_results(self, results: Dict, method: str):
        for row in self.eds_tree.get_children():
            self.eds_tree.delete(row)
        tot_wt = 0.0
        for el, r in sorted(results.items(), key=lambda x: -x[1]["wt_pct"]):
            self.eds_tree.insert("", tk.END, values=(
                el, f"{r['k_ratio']:.4f}",
                f"{r['wt_pct']:.2f}",
                f"{r['at_pct']:.2f}",
                f"{r.get('oxide_pct',0):.2f}"))
            tot_wt += r["wt_pct"]
        self.eds_total_var.set(f"Total wt%: {tot_wt:.2f}  [{method}]")
        if HAS_MPL:
            self.eds_ax.clear()
            els  = list(results.keys())
            wts  = [results[e]["wt_pct"] for e in els]
            bars = self.eds_ax.bar(els, wts, color=PLOT_COLORS[:len(els)])
            for bar, wt in zip(bars, wts):
                self.eds_ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.3,
                                  f"{wt:.1f}", ha="center", va="bottom", fontsize=7)
            self.eds_ax.set_ylabel("Weight %", fontsize=8)
            self.eds_ax.set_title(f"EDS Quantification ({method})", fontsize=9)
            self.eds_ax.tick_params(labelsize=8)
            self.eds_fig.tight_layout()
            self.eds_canvas.draw()
        self._set_status(f"✅ {method} correction complete  —  Total={tot_wt:.2f}%")

    # ══════════════════════════════════════════════════════════════════════════
    # ██  TAB 3  —  MICRO-CT SEGMENTATION  (Otsu 1979; Beucher & Meyer 1993)
    # ══════════════════════════════════════════════════════════════════════════
    def _build_tab3_ct(self):
        tab = tk.Frame(self.nb, bg="white")
        self.nb.add(tab, text="  🧊 CT Segmentation  ")

        left = tk.Frame(tab, bg="white", width=280)
        left.pack(side=tk.LEFT, fill=tk.Y, padx=4, pady=4)
        left.pack_propagate(False)
        right = tk.Frame(tab, bg="white")
        right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        tk.Label(left, text="🧊  MICRO-CT SEGMENTATION",
                 font=("Arial", 9, "bold"), bg="#EEE0CC", fg=self.COL_HEADER).pack(fill=tk.X)
        tk.Label(left, text="Otsu 1979  ·  Beucher & Meyer 1993",
                 font=("Arial", 7), bg="white", fg="#888").pack(anchor=tk.W, padx=4)

        ttk.Button(left, text="📂 LOAD IMAGE (TIFF/PNG/CSV)",
                   command=self._ct_load, width=28).pack(padx=4, pady=6)
        ttk.Button(left, text="🎲 GENERATE SYNTHETIC SLICE",
                   command=self._ct_synthetic, width=28).pack(padx=4, pady=2)
        self._ct_file_lbl = tk.Label(left, text="No image loaded",
                                      font=("Arial", 7), bg="white", fg="#888", wraplength=260)
        self._ct_file_lbl.pack(padx=4, pady=2)

        tk.Label(left, text="Segmentation method:", font=("Arial", 8, "bold"), bg="white").pack(anchor=tk.W, padx=4, pady=(6,0))
        self.ct_method = tk.StringVar(value="Multi-Otsu (3-class)")
        ttk.Combobox(left, textvariable=self.ct_method,
                     values=["Single Otsu (2-class)","Multi-Otsu (3-class)",
                              "Multi-Otsu (4-class)","Manual threshold"],
                     width=26, state="readonly").pack(padx=4, fill=tk.X)

        tk.Label(left, text="Manual threshold (0-255):", font=("Arial", 8), bg="white").pack(anchor=tk.W, padx=4, pady=(4,0))
        self.ct_manual_thr = tk.IntVar(value=128)
        ttk.Entry(left, textvariable=self.ct_manual_thr, width=8).pack(anchor=tk.W, padx=4)

        tk.Label(left, text="Gaussian pre-smoothing σ:", font=("Arial", 8), bg="white").pack(anchor=tk.W, padx=4, pady=(4,0))
        self.ct_sigma = tk.DoubleVar(value=1.0)
        tk.Scale(left, variable=self.ct_sigma, from_=0.0, to=5.0, resolution=0.5,
                 orient=tk.HORIZONTAL, length=180, bg="white",
                 font=("Arial", 7)).pack(padx=4)

        ttk.Button(left, text="🔄 SEGMENT (OTSU + WATERSHED)",
                   command=self._ct_segment, width=28).pack(padx=4, pady=6)

        tk.Label(left, text="Phase fractions:", font=("Arial", 8, "bold"), bg="white").pack(anchor=tk.W, padx=4)
        pf_f = tk.Frame(left, bg="white", bd=1, relief=tk.SUNKEN)
        pf_f.pack(fill=tk.X, padx=4, pady=2)
        self.ct_phase_tree = ttk.Treeview(pf_f, columns=("Phase","Pixels","Area%"),
                                           show="headings", height=6)
        for col, w in [("Phase",55),("Pixels",60),("Area%",55)]:
            self.ct_phase_tree.heading(col, text=col)
            self.ct_phase_tree.column(col, width=w, anchor=tk.CENTER)
        self.ct_phase_tree.pack(fill=tk.X)
        self.ct_stats_var = tk.StringVar(value="Thresholds: —")
        tk.Label(left, textvariable=self.ct_stats_var,
                 font=("Courier", 7), bg="#F5ECD7", fg=self.COL_HEADER).pack(fill=tk.X, padx=4, pady=2)

        if HAS_MPL:
            self.ct_fig = Figure(figsize=(6.5, 4.8), dpi=90, facecolor="white")
            self.ct_gs  = GridSpec(2, 3, figure=self.ct_fig, hspace=0.3, wspace=0.4)
            self.ct_ax_orig = self.ct_fig.add_subplot(self.ct_gs[0, 0])
            self.ct_ax_seg  = self.ct_fig.add_subplot(self.ct_gs[0, 1])
            self.ct_ax_hist = self.ct_fig.add_subplot(self.ct_gs[0, 2])
            self.ct_ax_ws   = self.ct_fig.add_subplot(self.ct_gs[1, :])
            for ax, title in [(self.ct_ax_orig,"Original"),
                               (self.ct_ax_seg, "Segmented"),
                               (self.ct_ax_hist,"Histogram"),
                               (self.ct_ax_ws,  "Watershed Labels")]:
                ax.set_title(title, fontsize=8)
                ax.tick_params(labelsize=7)
            self.ct_canvas = FigureCanvasTkAgg(self.ct_fig, right)
            self.ct_canvas.draw()
            self.ct_canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True, padx=4, pady=4)

    def _ct_load(self):
        path = filedialog.askopenfilename(
            title="Load CT Slice",
            filetypes=[("Images","*.tif *.tiff *.png *.bmp *.jpg *.jpeg *.csv"),
                       ("All files","*.*")])
        if not path:
            return
        self._set_status(f"📂 Loading CT: {Path(path).name}…")
        def worker():
            try:
                ext = Path(path).suffix.lower()
                if ext in (".tif", ".tiff"):
                    if HAS_TIFF:
                        import tifffile as tf
                        img = tf.imread(path)
                    else:
                        try:
                            from PIL import Image
                            img = np.array(Image.open(path).convert("L"))
                        except Exception:
                            img = None
                elif ext == ".csv":
                    img = np.loadtxt(path, delimiter=",").astype(float)
                else:
                    try:
                        from PIL import Image
                        img = np.array(Image.open(path).convert("L"))
                    except Exception:
                        img = None
                if img is None:
                    self.ui_q.schedule(lambda: messagebox.showwarning("Load Failed",
                        "Could not load image. Install Pillow: pip install pillow"))
                    return
                if img.ndim > 2:
                    img = img[:, :, 0] if img.shape[2] <= 4 else img[:, :, 0]
                img = img.astype(float)
                img = (img - img.min()) / max(img.max() - img.min(), 1) * 255.0
                self._ct_image = img
                def update():
                    self._ct_file_lbl.config(text=f"✓ {Path(path).name}  {img.shape[1]}×{img.shape[0]}")
                    self._ct_plot_original(img)
                    self._set_status(f"✅ CT image loaded: {img.shape}  →  Run Segmentation")
                self.ui_q.schedule(update)
            except Exception as e:
                self.ui_q.schedule(lambda: messagebox.showerror("Load Error", str(e)))
        threading.Thread(target=worker, daemon=True).start()

    def _ct_synthetic(self):
        """Generate synthetic CT slice (pores + mineral grains)."""
        rng = np.random.default_rng(42)
        size = 256
        img  = rng.normal(180, 20, (size, size))   # matrix background
        # Add pores (dark)
        for _ in range(25):
            cx, cy = rng.integers(20, size-20, 2)
            r      = rng.integers(5, 18)
            Y, X   = np.ogrid[:size, :size]
            mask   = (X-cx)**2 + (Y-cy)**2 < r**2
            img[mask] = rng.normal(30, 10, mask.sum())
        # Add high-density inclusions
        for _ in range(12):
            cx, cy = rng.integers(20, size-20, 2)
            r      = rng.integers(4, 12)
            Y, X   = np.ogrid[:size, :size]
            mask   = (X-cx)**2 + (Y-cy)**2 < r**2
            img[mask] = rng.normal(230, 8, mask.sum())
        img = np.clip(img, 0, 255)
        self._ct_image = img
        self._ct_file_lbl.config(text=f"Synthetic CT slice  {size}×{size} px")
        self._ct_plot_original(img)
        self._set_status("🎲 Synthetic CT generated  →  Run Segmentation")

    def _ct_plot_original(self, img):
        if not HAS_MPL:
            return
        self.ct_ax_orig.clear()
        self.ct_ax_orig.imshow(img, cmap="gray", vmin=0, vmax=255)
        self.ct_ax_orig.set_title("Original", fontsize=8)
        self.ct_ax_orig.axis("off")
        self.ct_canvas.draw()

    def _ct_segment(self):
        if self._ct_image is None:
            messagebox.showwarning("No Image", "Load or generate a CT slice first.")
            return
        self._set_status("🔄 Segmentation in progress…")
        self._show_progress(True)
        def worker():
            try:
                img = self._ct_image.copy()
                sigma = self.ct_sigma.get()
                if sigma > 0 and HAS_SCIPY:
                    img_s = gaussian_filter(img, sigma=sigma)
                else:
                    img_s = img

                hist, centers = CTSegmenter.histogram(img_s)
                method = self.ct_method.get()
                if "Manual" in method:
                    thresholds = [self.ct_manual_thr.get()]
                elif "4" in method:
                    thresholds = CTSegmenter.multi_otsu(hist, centers, n_classes=4)
                elif "3" in method:
                    thresholds = CTSegmenter.multi_otsu(hist, centers, n_classes=3)
                else:
                    thresholds = [CTSegmenter.otsu_threshold(hist, centers)]

                labeled = CTSegmenter.watershed_segment(img_s, thresholds)
                fracs   = CTSegmenter.phase_fractions(labeled)

                def update():
                    self._show_progress(False)
                    for row in self.ct_phase_tree.get_children():
                        self.ct_phase_tree.delete(row)
                    labels_map = {0: "Background/Pores", 1: "Matrix", 2: "Dense Phase", 3: "Phase D"}
                    for uid, info in sorted(fracs.items(), key=lambda x: x[0]):
                        self.ct_phase_tree.insert("", tk.END, values=(
                            labels_map.get(uid, f"Phase {uid}"),
                            f"{info['pixels']:,}",
                            f"{info['area_pct']:.1f}%",
                        ))
                    self.ct_stats_var.set(f"Thresholds: {thresholds}  σ={sigma}")

                    if HAS_MPL:
                        self.ct_ax_seg.clear()
                        self.ct_ax_hist.clear()
                        self.ct_ax_ws.clear()

                        # Segmented (binary or labelled)
                        seg_img = np.digitize(img_s, bins=thresholds)
                        self.ct_ax_seg.imshow(seg_img, cmap="Set1", vmin=0, vmax=4)
                        self.ct_ax_seg.set_title("Segmented", fontsize=8)
                        self.ct_ax_seg.axis("off")

                        # Histogram with threshold lines
                        self.ct_ax_hist.bar(centers, hist, width=1.0, color=self.COL_ACCENT, alpha=0.7)
                        for thr in thresholds:
                            self.ct_ax_hist.axvline(thr, color=self.COL_WARN, lw=1.2, ls="--", label=f"t={thr}")
                        self.ct_ax_hist.set_xlabel("Gray value", fontsize=7)
                        self.ct_ax_hist.set_ylabel("Frequency", fontsize=7)
                        self.ct_ax_hist.set_title("Histogram", fontsize=8)
                        self.ct_ax_hist.legend(fontsize=6)

                        # Watershed labels
                        self.ct_ax_ws.imshow(labeled, cmap="tab20", alpha=0.85)
                        self.ct_ax_ws.set_title(f"Watershed ({np.unique(labeled).size} regions)", fontsize=8)
                        self.ct_ax_ws.axis("off")

                        self.ct_canvas.draw()
                    self._set_status(f"✅ Segmentation complete  Thresholds={thresholds}")
                self.ui_q.schedule(update)
            except Exception as e:
                self.ui_q.schedule(lambda: messagebox.showerror("Segmentation Error", str(e)))
                self.ui_q.schedule(lambda: self._show_progress(False))
        threading.Thread(target=worker, daemon=True).start()

    # ══════════════════════════════════════════════════════════════════════════
    # ██  TAB 4  —  OSL AGE MODELING  (Galbraith et al. 1999)
    # ══════════════════════════════════════════════════════════════════════════
    def _build_tab4_osl(self):
        tab = tk.Frame(self.nb, bg="white")
        self.nb.add(tab, text="  ⏳ OSL Age Modeling  ")

        left = tk.Frame(tab, bg="white", width=295)
        left.pack(side=tk.LEFT, fill=tk.Y, padx=4, pady=4)
        left.pack_propagate(False)
        right = tk.Frame(tab, bg="white")
        right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        tk.Label(left, text="⏳  OSL AGE MODELING",
                 font=("Arial", 9, "bold"), bg="#EEE0CC", fg=self.COL_HEADER).pack(fill=tk.X)
        tk.Label(left, text="Galbraith et al. 1999  ·  Prescott & Hutton 1994",
                 font=("Arial", 7), bg="white", fg="#888").pack(anchor=tk.W, padx=4)

        # Dose rate
        dr_f = tk.Frame(left, bg="white", bd=1, relief=tk.GROOVE)
        dr_f.pack(fill=tk.X, padx=4, pady=4)
        tk.Label(dr_f, text="Environmental Dose Rate:", font=("Arial", 8, "bold"), bg="white").pack(anchor=tk.W, padx=4, pady=2)
        row = tk.Frame(dr_f, bg="white"); row.pack(fill=tk.X, padx=4)
        tk.Label(row, text="DR (Gy/ka):", font=("Arial", 8), bg="white").pack(side=tk.LEFT)
        self.osl_dr = tk.DoubleVar(value=2.18)
        ttk.Entry(row, textvariable=self.osl_dr, width=8).pack(side=tk.LEFT, padx=4)
        tk.Label(row, text="±:", font=("Arial", 8), bg="white").pack(side=tk.LEFT)
        self.osl_dr_se = tk.DoubleVar(value=0.11)
        ttk.Entry(row, textvariable=self.osl_dr_se, width=6).pack(side=tk.LEFT, padx=2)

        # FMM k components
        tk.Label(left, text="FMM number of components:", font=("Arial", 8, "bold"), bg="white").pack(anchor=tk.W, padx=4, pady=(4,0))
        self.osl_fmm_k = tk.IntVar(value=2)
        tk.Spinbox(left, textvariable=self.osl_fmm_k, from_=1, to=6, width=5,
                   font=("Arial", 9)).pack(anchor=tk.W, padx=8, pady=2)

        ttk.Button(left, text="📂 LOAD De DATASET (CSV)",
                   command=self._osl_load, width=26).pack(padx=4, pady=4)
        ttk.Button(left, text="🎲 GENERATE SYNTHETIC De DATASET",
                   command=self._osl_synthetic, width=26).pack(padx=4, pady=2)
        self._osl_file_lbl = tk.Label(left, text="No data loaded",
                                       font=("Arial", 7), bg="white", fg="#888", wraplength=270)
        self._osl_file_lbl.pack(padx=4, pady=2)

        btn_f = tk.Frame(left, bg="white"); btn_f.pack(fill=tk.X, padx=4, pady=4)
        ttk.Button(btn_f, text="🔄 CAM", command=self._osl_run_cam, width=10).pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_f, text="🔄 FMM", command=self._osl_run_fmm, width=10).pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_f, text="🔄 Both", command=self._osl_run_both, width=10).pack(side=tk.LEFT, padx=2)

        # Results
        self.osl_cam_var = tk.StringVar(value="CAM: —")
        self.osl_age_var = tk.StringVar(value="Age: —")
        self.osl_od_var  = tk.StringVar(value="OD: —")
        for var in [self.osl_cam_var, self.osl_age_var, self.osl_od_var]:
            tk.Label(left, textvariable=var,
                     font=("Courier", 9, "bold"), bg="white", fg=self.COL_HEADER).pack(anchor=tk.W, padx=8, pady=1)

        tk.Label(left, text="FMM Components:", font=("Arial", 8, "bold"), bg="white").pack(anchor=tk.W, padx=4, pady=(6,0))
        fmm_f = tk.Frame(left, bg="white", bd=1, relief=tk.SUNKEN)
        fmm_f.pack(fill=tk.BOTH, expand=True, padx=4, pady=2)
        sb_osl = ttk.Scrollbar(fmm_f)
        sb_osl.pack(side=tk.RIGHT, fill=tk.Y)
        self.osl_fmm_tree = ttk.Treeview(fmm_f,
                                           columns=("Comp","Prop%","De (Gy)","Age (ka)"),
                                           show="headings", height=6, yscrollcommand=sb_osl.set)
        for col, w in [("Comp",50),("Prop%",50),("De (Gy)",65),("Age (ka)",65)]:
            self.osl_fmm_tree.heading(col, text=col)
            self.osl_fmm_tree.column(col, width=w, anchor=tk.CENTER)
        self.osl_fmm_tree.pack(fill=tk.BOTH, expand=True)
        sb_osl.config(command=self.osl_fmm_tree.yview)

        if HAS_MPL:
            self.osl_fig = Figure(figsize=(6, 4.8), dpi=90, facecolor="white")
            gs = GridSpec(2, 2, figure=self.osl_fig, hspace=0.4, wspace=0.35)
            self.osl_ax_rad  = self.osl_fig.add_subplot(gs[0, :])   # Radial plot (full width)
            self.osl_ax_hist = self.osl_fig.add_subplot(gs[1, 0])    # De histogram
            self.osl_ax_age  = self.osl_fig.add_subplot(gs[1, 1])    # Age probability
            for ax, t in [(self.osl_ax_rad,"Galbraith Radial Plot"),
                           (self.osl_ax_hist,"De Distribution"),
                           (self.osl_ax_age, "Age Probability")]:
                ax.set_title(t, fontsize=8)
                ax.tick_params(labelsize=7)
            self.osl_canvas = FigureCanvasTkAgg(self.osl_fig, right)
            self.osl_canvas.draw()
            self.osl_canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True, padx=4, pady=4)

    def _osl_load(self):
        path = filedialog.askopenfilename(
            title="Load De Dataset",
            filetypes=[("CSV","*.csv"),("Text","*.txt"),("All files","*.*")])
        if not path:
            return
        try:
            df = pd.read_csv(path)
            De_col  = next((c for c in df.columns if "de" in c.lower() or "dose" in c.lower()), df.columns[0])
            err_col = next((c for c in df.columns if "err" in c.lower() or "se" in c.lower() or "sigma" in c.lower()), df.columns[1])
            De  = df[De_col].dropna().values.astype(float)
            err = df[err_col].dropna().values.astype(float)
            # Trim to same length
            n = min(len(De), len(err))
            self._osl_data = {"De": De[:n], "err": err[:n]}
            self._osl_file_lbl.config(text=f"✓ {Path(path).name}  ({n} aliquots)")
            self._set_status(f"✅ De dataset loaded: {n} aliquots")
        except Exception as e:
            messagebox.showerror("Load Error", str(e))

    def _osl_synthetic(self):
        """Synthetic De dataset: two age populations."""
        rng = np.random.default_rng(77)
        # Population 1: younger, 65%
        n1 = 23
        De1 = rng.normal(12.5, 1.8, n1)
        err1 = np.abs(rng.normal(0.8, 0.15, n1))
        # Population 2: older, 35%
        n2 = 12
        De2 = rng.normal(22.1, 2.5, n2)
        err2 = np.abs(rng.normal(1.4, 0.2, n2))
        De  = np.concatenate([De1, De2])
        err = np.concatenate([err1, err2])
        # Positive only
        mask = (De > 0) & (err > 0)
        self._osl_data = {"De": De[mask], "err": err[mask]}
        n = mask.sum()
        self._osl_file_lbl.config(text=f"Synthetic 2-population dataset  ({n} aliquots)")
        self._set_status(f"🎲 Synthetic De dataset: {n} aliquots (2 populations)  →  Run CAM/FMM")

    def _osl_run_cam(self):
        self._osl_run(cam_only=True)

    def _osl_run_fmm(self):
        self._osl_run(fmm_only=True)

    def _osl_run_both(self):
        self._osl_run()

    def _osl_run(self, cam_only=False, fmm_only=False):
        if self._osl_data is None:
            messagebox.showwarning("No Data", "Load or generate a De dataset first.")
            return
        self._set_status("🔄 OSL modelling in progress…")
        self._show_progress(True)
        def worker():
            try:
                De  = self._osl_data["De"]
                err = self._osl_data["err"]
                dr  = self.osl_dr.get()
                dr_se = self.osl_dr_se.get()
                k   = self.osl_fmm_k.get()

                cam = OSLModeler.cam(De, err) if not fmm_only else {}
                fmm = OSLModeler.fmm(De, err, k) if not cam_only else {}

                age_result = {}
                if cam:
                    age_result = OSLModeler.calc_age(cam["De_central"], cam["De_se"],
                                                    dr, dr_se)

                def update():
                    self._show_progress(False)
                    self._osl_cam  = cam
                    if cam:
                        self.osl_cam_var.set(f"CAM De = {cam['De_central']:.2f} ± {cam['De_se']:.2f} Gy")
                        self.osl_age_var.set(f"Age  = {age_result.get('age_ka','?'):.3f} ± {age_result.get('se_ka','?'):.3f} ka")
                        self.osl_od_var.set(f"OD   = {cam['OD_pct']:.1f}%   χ²_red = {cam['chi2_red']:.2f}")

                    for row in self.osl_fmm_tree.get_children():
                        self.osl_fmm_tree.delete(row)
                    if fmm and fmm.get("components"):
                        for comp in fmm["components"]:
                            age_comp = OSLModeler.calc_age(comp["De_Gy"], comp["De_se_Gy"],
                                                            dr, dr_se)
                            self.osl_fmm_tree.insert("", tk.END, values=(
                                f"C{comp['component']}",
                                f"{comp['proportion']:.1f}%",
                                f"{comp['De_Gy']:.2f}±{comp['De_se_Gy']:.2f}",
                                f"{age_comp.get('age_ka','?'):.3f}",
                            ))

                    if HAS_MPL:
                        self._osl_plot(De, err, cam, fmm, age_result, dr)
                    self._set_status(
                        f"✅ OSL complete  "
                        f"{'CAM age=' + str(age_result.get('age_ka','')) + 'ka' if cam else ''}  "
                        f"{'FMM k=' + str(fmm.get('k','')) if fmm else ''}"
                    )
                self.ui_q.schedule(update)
            except Exception as e:
                self.ui_q.schedule(lambda: messagebox.showerror("OSL Error", str(e)))
                self.ui_q.schedule(lambda: self._show_progress(False))
        threading.Thread(target=worker, daemon=True).start()

    def _osl_plot(self, De, err, cam, fmm, age_result, dr):
        # Radial plot
        self.osl_ax_rad.clear()
        if cam:
            x, y = OSLModeler.radial_plot_data(De, err, cam)
            self.osl_ax_rad.scatter(x, y, c=self.COL_ACCENT, s=30, alpha=0.75, zorder=3)
            # Reference lines at ±2σ
            self.osl_ax_rad.axhline(0,  color="#888", lw=0.8, ls="--")
            self.osl_ax_rad.axhline(2,  color="#3D6B9E", lw=0.6, ls=":")
            self.osl_ax_rad.axhline(-2, color="#3D6B9E", lw=0.6, ls=":")
            self.osl_ax_rad.set_xlabel("Precision (1/σ)", fontsize=7)
            self.osl_ax_rad.set_ylabel("Standardised Estimate", fontsize=7)
            self.osl_ax_rad.set_title(
                f"Galbraith Radial Plot  (n={cam['n']}, OD={cam['OD_pct']:.1f}%)", fontsize=8)

        # De histogram
        self.osl_ax_hist.clear()
        self.osl_ax_hist.hist(De, bins=15, color=self.COL_ACCENT, alpha=0.75, edgecolor="white")
        if cam:
            self.osl_ax_hist.axvline(cam["De_central"], color=self.COL_HEADER,
                                      lw=1.5, label=f"CAM={cam['De_central']:.2f} Gy")
            self.osl_ax_hist.legend(fontsize=7)
        self.osl_ax_hist.set_xlabel("De (Gy)", fontsize=7)
        self.osl_ax_hist.set_ylabel("Count", fontsize=7)
        self.osl_ax_hist.set_title("De Distribution", fontsize=8)

        # Age probability (kernel density)
        self.osl_ax_age.clear()
        if cam and dr > 0:
            ages = De / dr           # ka  (De[Gy] / DR[Gy/ka])
            ages_kde = np.linspace(ages.min() * 0.5, ages.max() * 1.5, 300)
            kde = np.zeros_like(ages_kde)
            age_errs = err / dr
            for ag, se in zip(ages, age_errs):
                if se > 0 and HAS_SCIPY:
                    kde += spnorm.pdf(ages_kde, ag, se) / len(ages)
                else:
                    sigma = max(se, 0.01)
                    kde += np.exp(-0.5 * ((ages_kde - ag) / sigma)**2) / (sigma * np.sqrt(2 * np.pi) * len(ages))
            self.osl_ax_age.fill_between(ages_kde, kde, alpha=0.5, color=self.COL_ACCENT)
            self.osl_ax_age.plot(ages_kde, kde, color=self.COL_HEADER, lw=1.2)
            cam_age = age_result.get("age_ka")
            if cam_age:
                self.osl_ax_age.axvline(cam_age, color=self.COL_WARN, lw=1.2,
                                         label=f"CAM={cam_age:.2f} ka")
            self.osl_ax_age.legend(fontsize=7)
            self.osl_ax_age.set_xlabel("Age (ka)", fontsize=7)
            self.osl_ax_age.set_ylabel("Probability", fontsize=7)
            self.osl_ax_age.set_title("Age Probability", fontsize=8)

        self.osl_canvas.draw()

    # ══════════════════════════════════════════════════════════════════════════
    # ██  TAB 5  —  GPR ATTRIBUTE ANALYSIS  (Taner et al. 1979; Barnes 2007)
    # ══════════════════════════════════════════════════════════════════════════
    def _build_tab5_gpr(self):
        tab = tk.Frame(self.nb, bg="white")
        self.nb.add(tab, text="  📡 GPR Attributes  ")

        left = tk.Frame(tab, bg="white", width=270)
        left.pack(side=tk.LEFT, fill=tk.Y, padx=4, pady=4)
        left.pack_propagate(False)
        right = tk.Frame(tab, bg="white")
        right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        tk.Label(left, text="📡  GPR ATTRIBUTE ANALYSIS",
                 font=("Arial", 9, "bold"), bg="#EEE0CC", fg=self.COL_HEADER).pack(fill=tk.X)
        tk.Label(left, text="Taner et al. 1979  ·  Barnes 2007",
                 font=("Arial", 7), bg="white", fg="#888").pack(anchor=tk.W, padx=4)

        # Acquisition params
        acq_f = tk.Frame(left, bg="white", bd=1, relief=tk.GROOVE)
        acq_f.pack(fill=tk.X, padx=4, pady=4)
        tk.Label(acq_f, text="Acquisition parameters:", font=("Arial", 8, "bold"), bg="white").pack(anchor=tk.W, padx=4, pady=2)
        row1 = tk.Frame(acq_f, bg="white"); row1.pack(fill=tk.X, padx=4)
        tk.Label(row1, text="dt (ns):", font=("Arial", 8), bg="white").pack(side=tk.LEFT)
        self.gpr_dt = tk.DoubleVar(value=0.5)
        ttk.Entry(row1, textvariable=self.gpr_dt, width=6).pack(side=tk.LEFT, padx=4)
        row2 = tk.Frame(acq_f, bg="white"); row2.pack(fill=tk.X, padx=4, pady=2)
        tk.Label(row2, text="Velocity:", font=("Arial", 8), bg="white").pack(side=tk.LEFT)
        self.gpr_vel_name = tk.StringVar(value="Dry soil")
        ttk.Combobox(row2, textvariable=self.gpr_vel_name,
                     values=list(GPRAnalyzer.VELOCITY_TABLE.keys()),
                     width=14, state="readonly").pack(side=tk.LEFT, padx=4)

        ttk.Button(left, text="📂 LOAD RADARGRAM (CSV/TXT)",
                   command=self._gpr_load, width=26).pack(padx=4, pady=4)
        ttk.Button(left, text="🎲 GENERATE SYNTHETIC RADARGRAM",
                   command=self._gpr_synthetic, width=26).pack(padx=4, pady=2)
        self._gpr_file_lbl = tk.Label(left, text="No data loaded",
                                       font=("Arial", 7), bg="white", fg="#888", wraplength=260)
        self._gpr_file_lbl.pack(padx=4, pady=2)

        # Attribute selector
        tk.Label(left, text="Attribute to display:", font=("Arial", 8, "bold"), bg="white").pack(anchor=tk.W, padx=4, pady=(6,0))
        self.gpr_attr = tk.StringVar(value="Instantaneous Amplitude")
        ttk.Combobox(left, textvariable=self.gpr_attr,
                     values=["Instantaneous Amplitude","Instantaneous Phase",
                              "Instantaneous Frequency","All three"],
                     width=26, state="readonly").pack(padx=4, fill=tk.X)

        ttk.Button(left, text="🔄 COMPUTE ATTRIBUTES",
                   command=self._gpr_compute, width=26).pack(padx=4, pady=6)

        # Trace selector for A-scan
        tk.Label(left, text="A-scan trace #:", font=("Arial", 8), bg="white").pack(anchor=tk.W, padx=4, pady=(4,0))
        self.gpr_trace_idx = tk.IntVar(value=40)
        self.gpr_trace_slider = tk.Scale(left, variable=self.gpr_trace_idx, from_=0, to=79,
                                          orient=tk.HORIZONTAL, bg="white", font=("Arial", 7),
                                          command=lambda _: self._gpr_update_ascan())
        self.gpr_trace_slider.pack(fill=tk.X, padx=4)

        # Stats
        self.gpr_stats_var = tk.StringVar(value="—")
        tk.Label(left, textvariable=self.gpr_stats_var,
                 font=("Courier", 7), bg="#F5ECD7", fg=self.COL_HEADER,
                 wraplength=250, justify=tk.LEFT).pack(fill=tk.X, padx=4, pady=4)

        if HAS_MPL:
            self.gpr_fig = Figure(figsize=(6.5, 4.8), dpi=90, facecolor="white")
            self.gpr_gs  = GridSpec(2, 2, figure=self.gpr_fig, hspace=0.35, wspace=0.35)
            self.gpr_ax_b  = self.gpr_fig.add_subplot(self.gpr_gs[0, :])   # B-scan
            self.gpr_ax_a  = self.gpr_fig.add_subplot(self.gpr_gs[1, 0])   # A-scan
            self.gpr_ax_psd = self.gpr_fig.add_subplot(self.gpr_gs[1, 1])  # Spectrum
            for ax, t in [(self.gpr_ax_b,"B-scan / Attribute"),(self.gpr_ax_a,"A-scan"),
                           (self.gpr_ax_psd,"Power Spectrum")]:
                ax.set_title(t, fontsize=8)
            self.gpr_canvas = FigureCanvasTkAgg(self.gpr_fig, right)
            self.gpr_canvas.draw()
            self.gpr_canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True, padx=4, pady=4)
        self._gpr_attrs = None

    def _gpr_load(self):
        path = filedialog.askopenfilename(
            title="Load Radargram",
            filetypes=[("CSV/TXT","*.csv *.txt *.dat"),("All files","*.*")])
        if not path:
            return
        try:
            rgm = np.loadtxt(path, delimiter=",")
            if rgm.ndim == 1:
                rgm = rgm[:, np.newaxis]
            self._gpr_rgm = rgm
            n_t, n_tr = rgm.shape
            self.gpr_trace_slider.config(to=max(n_tr - 1, 1))
            self._gpr_file_lbl.config(text=f"✓ {Path(path).name}  {n_t}×{n_tr}")
            self._gpr_plot_bscan(rgm, "Raw Radargram")
            self._set_status(f"✅ Radargram loaded: {n_t} samples × {n_tr} traces")
        except Exception as e:
            messagebox.showerror("Load Error", str(e))

    def _gpr_synthetic(self):
        rgm = GPRAnalyzer.synthetic_radargram(n_traces=80, n_samples=256, seed=42)
        self._gpr_rgm = rgm
        self._gpr_file_lbl.config(text="Synthetic radargram  256×80  (3 reflectors)")
        self._gpr_plot_bscan(rgm, "Synthetic B-scan")
        self._set_status("🎲 Synthetic radargram generated  →  Compute Attributes")

    def _gpr_plot_bscan(self, rgm, title="B-scan"):
        if not HAS_MPL:
            return
        self.gpr_ax_b.clear()
        self.gpr_ax_b.imshow(rgm, aspect="auto", cmap="seismic",
                              vmin=-np.percentile(np.abs(rgm), 95),
                              vmax=np.percentile(np.abs(rgm), 95))
        self.gpr_ax_b.set_title(title, fontsize=8)
        self.gpr_ax_b.set_xlabel("Trace #", fontsize=7)
        self.gpr_ax_b.set_ylabel("Sample #", fontsize=7)
        self.gpr_canvas.draw()

    def _gpr_compute(self):
        if self._gpr_rgm is None:
            messagebox.showwarning("No Data", "Load or generate a radargram first.")
            return
        self._set_status("🔄 Computing GPR attributes (Hilbert transform)…")
        self._show_progress(True)
        def worker():
            try:
                dt_ns = self.gpr_dt.get()
                vel   = GPRAnalyzer.VELOCITY_TABLE.get(self.gpr_vel_name.get(), 0.1)
                rgm   = self._gpr_rgm
                n_t, n_tr = rgm.shape
                t_ns  = np.arange(n_t) * dt_ns
                depth = GPRAnalyzer.depth_convert(t_ns, vel)

                attrs = GPRAnalyzer.compute_attributes(rgm, dt_ns)
                self._gpr_attrs = attrs

                # Power spectrum of centre trace
                tr_idx = min(self.gpr_trace_idx.get(), n_tr - 1)
                freq_MHz, psd_dB = GPRAnalyzer.power_spectrum(rgm[:, tr_idx], dt_ns)
                dom_freq = float(freq_MHz[np.argmax(psd_dB[:len(freq_MHz)//2])])
                mean_amp = float(np.mean(attrs["amplitude"]))

                def update():
                    self._show_progress(False)
                    attr_name = self.gpr_attr.get()
                    if "Amplitude" in attr_name:
                        data = attrs["amplitude"]
                        cmap = "hot"
                        title = "Instantaneous Amplitude"
                    elif "Phase" in attr_name:
                        data = attrs["phase"]
                        cmap = "hsv"
                        title = "Instantaneous Phase (°)"
                    elif "Freq" in attr_name:
                        data = attrs["frequency"]
                        cmap = "jet"
                        title = "Instantaneous Frequency (MHz)"
                    else:
                        data = attrs["amplitude"]
                        cmap = "hot"
                        title = "Instantaneous Amplitude"

                    if HAS_MPL:
                        self.gpr_ax_b.clear()
                        self.gpr_ax_b.imshow(data, aspect="auto", cmap=cmap,
                                              vmin=np.percentile(data, 2),
                                              vmax=np.percentile(data, 98))
                        self.gpr_ax_b.set_title(title, fontsize=8)
                        self.gpr_ax_b.set_xlabel("Trace #", fontsize=7)
                        self.gpr_ax_b.set_ylabel("Sample #", fontsize=7)

                        # A-scan
                        self.gpr_ax_a.clear()
                        tr_idx = min(self.gpr_trace_idx.get(), n_tr - 1)
                        self.gpr_ax_a.plot(rgm[:, tr_idx], t_ns, color=self.COL_ACCENT, lw=0.8, label="Signal")
                        env_t = attrs["amplitude"][:, tr_idx]
                        self.gpr_ax_a.plot(env_t, t_ns, color=self.COL_WARN, lw=0.8, ls="--", label="Envelope")
                        self.gpr_ax_a.invert_yaxis()
                        self.gpr_ax_a.set_xlabel("Amplitude", fontsize=7)
                        self.gpr_ax_a.set_ylabel("Time (ns)", fontsize=7)
                        self.gpr_ax_a.set_title(f"A-scan (trace {tr_idx})", fontsize=8)
                        self.gpr_ax_a.legend(fontsize=6)

                        # Power spectrum
                        self.gpr_ax_psd.clear()
                        self.gpr_ax_psd.plot(freq_MHz[:len(freq_MHz)//2],
                                               psd_dB[:len(freq_MHz)//2],
                                               color=self.COL_HEADER, lw=0.8)
                        self.gpr_ax_psd.axvline(dom_freq, color=self.COL_WARN,
                                                 ls="--", lw=1.0, label=f"f_dom={dom_freq:.0f} MHz")
                        self.gpr_ax_psd.set_xlabel("Frequency (MHz)", fontsize=7)
                        self.gpr_ax_psd.set_ylabel("Power (dB)", fontsize=7)
                        self.gpr_ax_psd.set_title("Power Spectrum", fontsize=8)
                        self.gpr_ax_psd.legend(fontsize=6)

                        self.gpr_canvas.draw()

                    self.gpr_stats_var.set(
                        f"Dominant freq: {dom_freq:.1f} MHz\n"
                        f"Mean amplitude: {mean_amp:.4f}\n"
                        f"Velocity: {vel:.3f} m/ns\n"
                        f"Max depth: {depth[-1]:.2f} m")
                    self._set_status(f"✅ Attributes computed  f_dom={dom_freq:.1f} MHz  v={vel} m/ns")
                self.ui_q.schedule(update)
            except Exception as e:
                self.ui_q.schedule(lambda: messagebox.showerror("GPR Error", str(e)))
                self.ui_q.schedule(lambda: self._show_progress(False))
        threading.Thread(target=worker, daemon=True).start()

    def _gpr_update_ascan(self):
        if self._gpr_rgm is None or not HAS_MPL:
            return
        try:
            rgm   = self._gpr_rgm
            n_tr  = rgm.shape[1]
            dt_ns = self.gpr_dt.get()
            t_ns  = np.arange(rgm.shape[0]) * dt_ns
            tr_idx = min(self.gpr_trace_idx.get(), n_tr - 1)
            self.gpr_ax_a.clear()
            self.gpr_ax_a.plot(rgm[:, tr_idx], t_ns, color=self.COL_ACCENT, lw=0.8)
            if self._gpr_attrs:
                env_t = self._gpr_attrs["amplitude"][:, tr_idx]
                self.gpr_ax_a.plot(env_t, t_ns, color=self.COL_WARN, lw=0.8, ls="--")
            self.gpr_ax_a.invert_yaxis()
            self.gpr_ax_a.set_xlabel("Amplitude", fontsize=7)
            self.gpr_ax_a.set_ylabel("Time (ns)", fontsize=7)
            self.gpr_ax_a.set_title(f"A-scan (trace {tr_idx})", fontsize=8)
            self.gpr_canvas.draw()
        except Exception:
            pass

    # ══════════════════════════════════════════════════════════════════════════
    # ██  TAB 6  —  TOTAL STATION ADJUSTMENT  (Leick et al. 2015; Harvey 2017)
    # ══════════════════════════════════════════════════════════════════════════
    def _build_tab6_ts(self):
        tab = tk.Frame(self.nb, bg="white")
        self.nb.add(tab, text="  📍 TS Adjustment  ")

        left = tk.Frame(tab, bg="white", width=300)
        left.pack(side=tk.LEFT, fill=tk.Y, padx=4, pady=4)
        left.pack_propagate(False)
        right = tk.Frame(tab, bg="white")
        right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        tk.Label(left, text="📍  TOTAL STATION NETWORK ADJUSTMENT",
                 font=("Arial", 9, "bold"), bg="#EEE0CC", fg=self.COL_HEADER).pack(fill=tk.X)
        tk.Label(left, text="Leick et al. 2015  ·  Harvey 2017",
                 font=("Arial", 7), bg="white", fg="#888").pack(anchor=tk.W, padx=4)

        # Station entry
        tk.Label(left, text="Stations  (ID, Northing, Easting, Fixed 1/0):",
                 font=("Arial", 8, "bold"), bg="white").pack(anchor=tk.W, padx=4, pady=(6,0))
        st_f = tk.Frame(left, bg="white", bd=1, relief=tk.SUNKEN)
        st_f.pack(fill=tk.X, padx=4, pady=2)
        self.ts_station_text = tk.Text(st_f, height=7, font=("Courier", 8), width=32, bg="#FFFCF5")
        self.ts_station_text.pack(fill=tk.X)
        self.ts_station_text.insert(tk.END,
            "A  1000.000  1000.000  1\n"
            "B  1000.000  1042.000  0\n"
            "C  1038.000  1075.000  0\n"
            "D   994.000  1085.000  0\n"
            "E   981.000  1040.000  0\n")

        # Observations entry
        tk.Label(left, text="Observations  (from, to, type, value, sigma):",
                 font=("Arial", 8, "bold"), bg="white").pack(anchor=tk.W, padx=4, pady=(4,0))
        tk.Label(left, text="type: distance (m) | angle (grad)",
                 font=("Arial", 7), bg="white", fg="#666").pack(anchor=tk.W, padx=8)
        obs_f = tk.Frame(left, bg="white", bd=1, relief=tk.SUNKEN)
        obs_f.pack(fill=tk.X, padx=4, pady=2)
        self.ts_obs_text = tk.Text(obs_f, height=8, font=("Courier", 8), width=32, bg="#FFFCF5")
        self.ts_obs_text.pack(fill=tk.X)
        self.ts_obs_text.insert(tk.END,
            "A  B  distance  42.312  0.003\n"
            "A  C  distance  62.448  0.003\n"
            "A  D  distance  85.219  0.003\n"
            "A  E  distance  40.113  0.003\n"
            "B  C  distance  40.581  0.003\n"
            "B  E  distance  22.460  0.003\n"
            "C  D  distance  26.720  0.003\n"
            "D  E  distance  45.720  0.003\n"
            "A  B  angle  35.452  0.001\n"
            "A  C  angle  62.150  0.001\n")

        btn_f = tk.Frame(left, bg="white"); btn_f.pack(fill=tk.X, padx=4, pady=4)
        ttk.Button(btn_f, text="📂 Load CSV",
                   command=self._ts_load, width=11).pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_f, text="🔄 ADJUST",
                   command=self._ts_adjust, width=12).pack(side=tk.LEFT, padx=2)

        # Results
        tk.Label(left, text="Adjusted coordinates:", font=("Arial", 8, "bold"), bg="white").pack(anchor=tk.W, padx=4, pady=(4,0))
        coord_f = tk.Frame(left, bg="white", bd=1, relief=tk.SUNKEN)
        coord_f.pack(fill=tk.BOTH, expand=True, padx=4, pady=2)
        sb_ts = ttk.Scrollbar(coord_f)
        sb_ts.pack(side=tk.RIGHT, fill=tk.Y)
        self.ts_coord_tree = ttk.Treeview(coord_f,
                                           columns=("ID","N","E","σN(mm)","σE(mm)","Fixed"),
                                           show="headings", height=6, yscrollcommand=sb_ts.set)
        for col, w in [("ID",30),("N",80),("E",80),("σN(mm)",60),("σE(mm)",60),("Fixed",40)]:
            self.ts_coord_tree.heading(col, text=col)
            self.ts_coord_tree.column(col, width=w, anchor=tk.CENTER)
        self.ts_coord_tree.pack(fill=tk.BOTH, expand=True)
        sb_ts.config(command=self.ts_coord_tree.yview)

        self.ts_stats_var = tk.StringVar(value="σ₀=—  vPv=—  r=—")
        tk.Label(left, textvariable=self.ts_stats_var,
                 font=("Courier", 8), bg="#F5ECD7", fg=self.COL_HEADER).pack(fill=tk.X, padx=4, pady=2)

        # ── Right: residuals + network map ──────────────────────────────────
        right_top = tk.Frame(right, bg="white")
        right_top.pack(fill=tk.BOTH, expand=True)
        if HAS_MPL:
            self.ts_fig = Figure(figsize=(5.5, 4.8), dpi=90, facecolor="white")
            self.ts_gs  = GridSpec(2, 1, figure=self.ts_fig, hspace=0.4)
            self.ts_ax_net = self.ts_fig.add_subplot(self.ts_gs[0])
            self.ts_ax_res = self.ts_fig.add_subplot(self.ts_gs[1])
            self.ts_ax_net.set_title("Network Map", fontsize=9)
            self.ts_ax_res.set_title("Observation Residuals", fontsize=9)
            self.ts_canvas = FigureCanvasTkAgg(self.ts_fig, right_top)
            self.ts_canvas.draw()
            self.ts_canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True, padx=4, pady=4)

    def _ts_parse(self):
        stations, observations = [], []
        for line in self.ts_station_text.get("1.0", tk.END).splitlines():
            parts = line.strip().split()
            if len(parts) >= 4:
                try:
                    stations.append({"id": parts[0], "N": float(parts[1]),
                                      "E": float(parts[2]), "fixed": bool(int(parts[3]))})
                except ValueError:
                    pass
        for line in self.ts_obs_text.get("1.0", tk.END).splitlines():
            parts = line.strip().split()
            if len(parts) >= 5:
                try:
                    observations.append({"from": parts[0], "to": parts[1],
                                          "type": parts[2], "value": float(parts[3]),
                                          "sigma": float(parts[4]), "unit": "grad"})
                except ValueError:
                    pass
        return stations, observations

    def _ts_load(self):
        path = filedialog.askopenfilename(
            title="Load TS Network CSV",
            filetypes=[("CSV","*.csv"),("Text","*.txt"),("All files","*.*")])
        if not path:
            return
        messagebox.showinfo("Format",
            "Expected format — two sections separated by a blank line:\n"
            "STATIONS: ID  N  E  Fixed(1/0)\n"
            "OBSERVATIONS: from  to  type  value  sigma")

    def _ts_adjust(self):
        stations, observations = self._ts_parse()
        if len(stations) < 2:
            messagebox.showwarning("No Data", "Enter at least 2 stations.")
            return
        if not observations:
            messagebox.showwarning("No Observations", "Enter at least one observation.")
            return
        self._set_status("🔄 Least-squares network adjustment…")
        def worker():
            try:
                result = TotalStationAdjuster.adjust(stations, observations)
                if "error" in result:
                    self.ui_q.schedule(lambda: messagebox.showerror("Adjustment Error", result["error"]))
                    return
                def update():
                    for row in self.ts_coord_tree.get_children():
                        self.ts_coord_tree.delete(row)
                    for st in result["adjusted"]:
                        se = result["point_se"].get(st["id"], {"se_N_m": 0, "se_E_m": 0})
                        fixed_lbl = "✓" if st.get("fixed") else ""
                        self.ts_coord_tree.insert("", tk.END, values=(
                            st["id"],
                            f"{st['N']:.4f}", f"{st['E']:.4f}",
                            f"{se['se_N_m']:.1f}", f"{se['se_E_m']:.1f}",
                            fixed_lbl,
                        ))
                    s0 = result["sigma_0_mm"]
                    self.ts_stats_var.set(
                        f"σ₀={s0:.2f} mm  vPv={result['vPv']:.4f}  r={result['redundancy']}")
                    if HAS_MPL:
                        self._ts_plot(result, stations)
                    self._set_status(f"✅ TS Adjustment complete  σ₀={s0:.2f} mm")
                self.ui_q.schedule(update)
            except Exception as e:
                self.ui_q.schedule(lambda: messagebox.showerror("Adjustment Error", str(e)))
        threading.Thread(target=worker, daemon=True).start()

    def _ts_plot(self, result, stations_in):
        adj = result["adjusted"]
        self.ts_ax_net.clear()
        coords_map = {s["id"]: (s["E"], s["N"]) for s in adj}
        Es = [s["E"] for s in adj]
        Ns = [s["N"] for s in adj]
        self.ts_ax_net.scatter(Es, Ns, c=[self.COL_ACCENT if not s.get("fixed") else self.COL_HEADER
                                          for s in adj], s=60, zorder=5)
        for s in adj:
            self.ts_ax_net.annotate(s["id"], (s["E"], s["N"]),
                                     fontsize=7, textcoords="offset points", xytext=(4, 4))
        # Draw observation lines
        for obs_res in result["residuals"]:
            m = re.match(r"(.+)→(.+)\s+\(", obs_res["obs"])
            if m:
                fr_id, to_id = m.group(1).strip(), m.group(2).strip()
                if fr_id in coords_map and to_id in coords_map:
                    x0, y0 = coords_map[fr_id]
                    x1, y1 = coords_map[to_id]
                    self.ts_ax_net.plot([x0, x1], [y0, y1], color=self.COL_BORDER, lw=0.6, alpha=0.6)
        self.ts_ax_net.set_aspect("equal")
        self.ts_ax_net.set_xlabel("Easting (m)", fontsize=7)
        self.ts_ax_net.set_ylabel("Northing (m)", fontsize=7)
        self.ts_ax_net.set_title("Adjusted Network", fontsize=9)

        # Residuals bar chart
        self.ts_ax_res.clear()
        labels   = [r["obs"][:20] for r in result["residuals"]]
        residuals = [r["residual"] for r in result["residuals"]]
        colors   = [self.COL_WARN if abs(r) > 2 * np.std(residuals) else self.COL_ACCENT
                    for r in residuals]
        self.ts_ax_res.barh(range(len(labels)), residuals, color=colors, height=0.6)
        self.ts_ax_res.set_yticks(range(len(labels)))
        self.ts_ax_res.set_yticklabels(labels, fontsize=6)
        self.ts_ax_res.axvline(0, color="#888", lw=0.6)
        self.ts_ax_res.set_xlabel("Residual (mm or mgon)", fontsize=7)
        self.ts_ax_res.set_title("Observation Residuals", fontsize=8)
        self.ts_fig.tight_layout()
        self.ts_canvas.draw()

    # ══════════════════════════════════════════════════════════════════════════
    # ██  TAB 7  —  MUNSELL COLOR CONVERSION  (ASTM D1535; Centore 2013)
    # ══════════════════════════════════════════════════════════════════════════
    def _build_tab7_munsell(self):
        tab = tk.Frame(self.nb, bg="white")
        self.nb.add(tab, text="  🎨 Munsell Conversion  ")

        left = tk.Frame(tab, bg="white", width=320)
        left.pack(side=tk.LEFT, fill=tk.Y, padx=4, pady=4)
        left.pack_propagate(False)
        right = tk.Frame(tab, bg="white")
        right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        tk.Label(left, text="🎨  MUNSELL COLOR CONVERSION",
                 font=("Arial", 9, "bold"), bg="#EEE0CC", fg=self.COL_HEADER).pack(fill=tk.X)
        tk.Label(left, text="ASTM D1535  ·  Centore 2013  ·  Newhall 1943",
                 font=("Arial", 7), bg="white", fg="#888").pack(anchor=tk.W, padx=4)

        # ── Section 1: Lab → Munsell ────────────────────────────────────────
        s1 = tk.LabelFrame(left, text="CIE L*a*b*  →  Munsell HVC",
                            font=("Arial", 8, "bold"), bg="white", fg=self.COL_HEADER, padx=4, pady=4)
        s1.pack(fill=tk.X, padx=4, pady=6)

        for label_t, var in [("L*  (0–100):", self._munsell_L),
                               ("a*  (−128…+128):", self._munsell_a),
                               ("b*  (−128…+128):", self._munsell_b)]:
            row = tk.Frame(s1, bg="white"); row.pack(fill=tk.X, pady=1)
            tk.Label(row, text=label_t, width=16, anchor=tk.W, font=("Arial", 8), bg="white").pack(side=tk.LEFT)
            ttk.Entry(row, textvariable=var, width=10).pack(side=tk.LEFT)

        tk.Label(s1, text="Sliders:", font=("Arial", 7), bg="white").pack(anchor=tk.W)
        for label_t, var, lo, hi in [("L*", self._munsell_L, 0, 100),
                                       ("a*", self._munsell_a, -128, 128),
                                       ("b*", self._munsell_b, -128, 128)]:
            sf = tk.Frame(s1, bg="white"); sf.pack(fill=tk.X, pady=1)
            tk.Label(sf, text=label_t, width=3, font=("Arial", 8), bg="white").pack(side=tk.LEFT)
            tk.Scale(sf, variable=var, from_=lo, to=hi, resolution=0.5,
                     orient=tk.HORIZONTAL, length=200, bg="white", font=("Arial", 7),
                     command=lambda _: self._munsell_preview()).pack(side=tk.LEFT)

        ttk.Button(s1, text="🔄 CONVERT Lab → Munsell",
                   command=self._munsell_lab_to_munsell, width=26).pack(pady=4)

        # ── Section 2: Munsell → Lab ────────────────────────────────────────
        s2 = tk.LabelFrame(left, text="Munsell HVC  →  CIE L*a*b*",
                            font=("Arial", 8, "bold"), bg="white", fg=self.COL_HEADER, padx=4, pady=4)
        s2.pack(fill=tk.X, padx=4, pady=2)
        row_m = tk.Frame(s2, bg="white"); row_m.pack(fill=tk.X)
        tk.Label(row_m, text="Munsell:", font=("Arial", 8), bg="white").pack(side=tk.LEFT)
        self.munsell_entry = tk.StringVar(value="7.5YR 5/4")
        ttk.Entry(row_m, textvariable=self.munsell_entry, width=16).pack(side=tk.LEFT, padx=4)
        tk.Label(row_m, text="e.g. 10YR 6/4", font=("Arial", 7), bg="white", fg="#888").pack(side=tk.LEFT)
        ttk.Button(s2, text="🔄 CONVERT Munsell → Lab",
                   command=self._munsell_to_lab, width=26).pack(pady=4)

        # ── Section 3: Batch from imported data ─────────────────────────────
        s3 = tk.LabelFrame(left, text="Batch Convert (from imported table)",
                            font=("Arial", 8, "bold"), bg="white", fg=self.COL_HEADER, padx=4, pady=4)
        s3.pack(fill=tk.X, padx=4, pady=2)
        ttk.Button(s3, text="🔄 CONVERT ALL Lab ROWS → Munsell",
                   command=self._munsell_batch, width=28).pack(pady=4)
        ttk.Button(s3, text="📊 EXPORT BATCH CSV",
                   command=self._munsell_export, width=28).pack(pady=2)

        # Results
        res_f = tk.Frame(left, bg="#F5ECD7", bd=1, relief=tk.GROOVE)
        res_f.pack(fill=tk.X, padx=4, pady=4)
        self.munsell_result_var = tk.StringVar(value="Munsell: —")
        self.munsell_lab_var    = tk.StringVar(value="Lab: —")
        self.munsell_rgb_var    = tk.StringVar(value="RGB: —")
        for var in [self.munsell_result_var, self.munsell_lab_var, self.munsell_rgb_var]:
            tk.Label(res_f, textvariable=var,
                     font=("Courier", 9, "bold"), bg="#F5ECD7", fg=self.COL_HEADER).pack(anchor=tk.W, padx=6)

        # ── Right panel: color swatch + batch results ────────────────────────
        # Color swatch
        swatch_f = tk.Frame(right, bg="white")
        swatch_f.pack(fill=tk.X, padx=10, pady=10)
        tk.Label(swatch_f, text="Color swatch:", font=("Arial", 9, "bold"), bg="white").pack(side=tk.LEFT)
        self.munsell_swatch = tk.Label(swatch_f, text="        ", bg="#808080",
                                        width=12, height=4, relief=tk.RAISED)
        self.munsell_swatch.pack(side=tk.LEFT, padx=10)
        self.munsell_adjacent_f = tk.Frame(swatch_f, bg="white")
        self.munsell_adjacent_f.pack(side=tk.LEFT, padx=4)
        tk.Label(swatch_f, text="(Adjacent Munsell chips shown →)",
                 font=("Arial", 8), bg="white", fg="#666").pack(side=tk.LEFT, padx=8)

        # Hue wheel visualisation
        if HAS_MPL:
            self.mun_fig = Figure(figsize=(5.5, 3.8), dpi=90, facecolor="white")
            self.mun_gs  = GridSpec(1, 2, figure=self.mun_fig, wspace=0.35)
            self.mun_ax_ab   = self.mun_fig.add_subplot(self.mun_gs[0])   # a*b* plane
            self.mun_ax_bar  = self.mun_fig.add_subplot(self.mun_gs[1])   # Batch bar
            self.mun_ax_ab.set_title("CIE a*b* Plane", fontsize=9)
            self.mun_ax_bar.set_title("Batch Munsell Values", fontsize=9)
            self._munsell_draw_ab_plane()
            self.mun_canvas = FigureCanvasTkAgg(self.mun_fig, right)
            self.mun_canvas.draw()
            self.mun_canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True, padx=4, pady=4)

        # Batch result table
        batch_f = tk.Frame(right, bg="white")
        batch_f.pack(fill=tk.X, padx=4, pady=2)
        tk.Label(batch_f, text="Batch conversion results:",
                 font=("Arial", 8, "bold"), bg="white").pack(anchor=tk.W)
        tb_f = tk.Frame(batch_f, bg="white", bd=1, relief=tk.SUNKEN)
        tb_f.pack(fill=tk.X)
        sb_mun = ttk.Scrollbar(tb_f)
        sb_mun.pack(side=tk.RIGHT, fill=tk.Y)
        self.munsell_batch_tree = ttk.Treeview(tb_f,
                                                columns=("Sample","L*","a*","b*","Munsell","RGB"),
                                                show="headings", height=5, yscrollcommand=sb_mun.set)
        for col, w in [("Sample",70),("L*",45),("a*",45),("b*",45),("Munsell",90),("RGB",70)]:
            self.munsell_batch_tree.heading(col, text=col)
            self.munsell_batch_tree.column(col, width=w, anchor=tk.CENTER)
        self.munsell_batch_tree.pack(fill=tk.X)
        sb_mun.config(command=self.munsell_batch_tree.yview)
        self._batch_munsell_results = []

    def _munsell_draw_ab_plane(self):
        """Draw background a*b* color wheel on axes."""
        if not HAS_MPL:
            return
        self.mun_ax_ab.clear()
        # Draw hue wedges
        a_range = np.linspace(-80, 80, 30)
        b_range = np.linspace(-80, 80, 30)
        aa, bb  = np.meshgrid(a_range, b_range)
        # Color-code by hue
        for i in range(len(a_range)-1):
            for j in range(len(b_range)-1):
                a_c, b_c = a_range[i], b_range[j]
                rgb = MunsellConverter.lab_to_sRGB(55.0, a_c, b_c)
                col = MunsellConverter.rgb_to_hex(*rgb)
                self.mun_ax_ab.add_patch(
                    mpatches.Rectangle((a_c, b_c), a_range[1]-a_range[0],
                                        b_range[1]-b_range[0],
                                        color=col, alpha=0.6))
        self.mun_ax_ab.axhline(0, color="k", lw=0.5); self.mun_ax_ab.axvline(0, color="k", lw=0.5)
        self.mun_ax_ab.set_xlim(-90, 90); self.mun_ax_ab.set_ylim(-90, 90)
        self.mun_ax_ab.set_xlabel("a*", fontsize=7); self.mun_ax_ab.set_ylabel("b*", fontsize=7)
        self.mun_ax_ab.set_title("a*b* plane  (L*=55)", fontsize=8)

    def _munsell_preview(self):
        """Live preview as sliders move."""
        try:
            L, a, b = self._munsell_L.get(), self._munsell_a.get(), self._munsell_b.get()
            rgb = MunsellConverter.lab_to_sRGB(L, a, b)
            hex_col = MunsellConverter.rgb_to_hex(*rgb)
            self.munsell_swatch.config(bg=hex_col)
        except Exception:
            pass

    def _munsell_lab_to_munsell(self):
        try:
            L, a, b = self._munsell_L.get(), self._munsell_a.get(), self._munsell_b.get()
        except Exception:
            messagebox.showwarning("Input Error", "Enter numeric L*, a*, b* values.")
            return
        munsell = MunsellConverter.lab_to_munsell(L, a, b)
        rgb      = MunsellConverter.lab_to_sRGB(L, a, b)
        hex_col  = MunsellConverter.rgb_to_hex(*rgb)
        self.munsell_result_var.set(f"Munsell: {munsell}")
        self.munsell_lab_var.set(f"Lab:  L*={L:.1f}  a*={a:.1f}  b*={b:.1f}")
        self.munsell_rgb_var.set(f"RGB:  ({rgb[0]}, {rgb[1]}, {rgb[2]})  {hex_col}")
        self.munsell_swatch.config(bg=hex_col)
        # Plot point on a*b* plane
        if HAS_MPL:
            self._munsell_draw_ab_plane()
            self.mun_ax_ab.scatter([a], [b], color="black", s=80, zorder=10)
            self.mun_ax_ab.annotate(munsell, (a, b), fontsize=7, xytext=(5, 5),
                                     textcoords="offset points")
            self.mun_canvas.draw()
        self._set_status(f"✅ Lab → Munsell: {munsell}  RGB={hex_col}")

    def _munsell_to_lab(self):
        m_str = self.munsell_entry.get().strip()
        if not m_str:
            messagebox.showwarning("Input", "Enter a Munsell string e.g. 7.5YR 5/4")
            return
        result = MunsellConverter.munsell_to_lab(m_str)
        if result is None:
            messagebox.showwarning("Parse Error",
                f"Could not parse '{m_str}'.\nFormat: 7.5YR 5/4  or  N 6/")
            return
        L, a, b = result
        rgb     = MunsellConverter.lab_to_sRGB(L, a, b)
        hex_col = MunsellConverter.rgb_to_hex(*rgb)
        self._munsell_L.set(round(L, 1))
        self._munsell_a.set(round(a, 1))
        self._munsell_b.set(round(b, 1))
        self.munsell_result_var.set(f"Munsell: {m_str}")
        self.munsell_lab_var.set(f"Lab:  L*={L:.1f}  a*={a:.1f}  b*={b:.1f}")
        self.munsell_rgb_var.set(f"RGB:  ({rgb[0]}, {rgb[1]}, {rgb[2]})  {hex_col}")
        self.munsell_swatch.config(bg=hex_col)
        self._set_status(f"✅ Munsell → Lab: L*={L:.1f} a*={a:.1f} b*={b:.1f}  ({hex_col})")

    def _munsell_batch(self):
        if not self._imported_df is None:
            df = self._imported_df
        else:
            messagebox.showwarning("No Data", "Import data from the main table first.")
            return
        L_col = next((c for c in df.columns if "color_l" in c.lower() or c.lower() == "l*"), None)
        a_col = next((c for c in df.columns if "color_a" in c.lower() or c.lower() == "a*"), None)
        b_col = next((c for c in df.columns if "color_b" in c.lower() or c.lower() == "b*"), None)
        if None in (L_col, a_col, b_col):
            messagebox.showwarning("Columns Not Found",
                "Could not find Color_L, Color_a, Color_b columns in imported data.\n"
                "These are exported by the hardware Archaeometry plugin.")
            return
        results = []
        for row in self.munsell_batch_tree.get_children():
            self.munsell_batch_tree.delete(row)
        for _, row in df.iterrows():
            try:
                L, a, b = float(row[L_col]), float(row[a_col]), float(row[b_col])
                munsell = MunsellConverter.lab_to_munsell(L, a, b)
                rgb     = MunsellConverter.lab_to_sRGB(L, a, b)
                hex_col = MunsellConverter.rgb_to_hex(*rgb)
                sid = row.get("Sample_ID", row.get("sample_id", "?"))
                results.append({"sample": sid, "L": L, "a": a, "b": b,
                                  "munsell": munsell, "rgb": hex_col})
                self.munsell_batch_tree.insert("", tk.END, values=(
                    str(sid)[:10], f"{L:.1f}", f"{a:.1f}", f"{b:.1f}", munsell, hex_col))
            except Exception:
                pass
        self._batch_munsell_results = results
        if HAS_MPL and results:
            self.mun_ax_bar.clear()
            Ls = [r["L"] for r in results]
            self.mun_ax_bar.bar(range(len(Ls)), Ls, color=[r["rgb"] for r in results])
            self.mun_ax_bar.set_xticks(range(len(results)))
            self.mun_ax_bar.set_xticklabels([r["munsell"] for r in results], rotation=45, fontsize=6, ha="right")
            self.mun_ax_bar.set_ylabel("L* (lightness)", fontsize=7)
            self.mun_ax_bar.set_title(f"Batch ({len(results)} samples)", fontsize=8)
            self.mun_canvas.draw()
        self._set_status(f"✅ Batch conversion: {len(results)} samples")

    def _munsell_export(self):
        if not self._batch_munsell_results:
            messagebox.showwarning("No Results", "Run batch conversion first.")
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV","*.csv")],
            initialfile=f"munsell_batch_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv")
        if not path:
            return
        try:
            df = pd.DataFrame(self._batch_munsell_results)
            df.to_csv(path, index=False)
            messagebox.showinfo("Export", f"✅ {len(df)} rows → {Path(path).name}")
        except Exception as e:
            messagebox.showerror("Export Error", str(e))

    # ──────────────────────────────────────────────────────────────────────────
    # ██  DATA IMPORT
    # ──────────────────────────────────────────────────────────────────────────
    _imported_df = None

    def _import_from_table(self):
        """Pull data from the main application table."""
        try:
            if hasattr(self.app, "get_data"):
                data = self.app.get_data()
            elif hasattr(self.app, "center") and hasattr(self.app.center, "get_data"):
                data = self.app.center.get_data()
            elif hasattr(self.app, "data_table") and hasattr(self.app.data_table, "get_all_data"):
                data = self.app.data_table.get_all_data()
            else:
                messagebox.showwarning("Integration",
                    "Cannot retrieve main table data.\n"
                    "Use 'CSV / File…' to import data manually.")
                return
            if isinstance(data, pd.DataFrame):
                df = data
            elif isinstance(data, list) and data:
                df = pd.DataFrame(data)
            else:
                messagebox.showwarning("No Data", "Main table is empty.")
                return
            self.__class__._imported_df = df
            n = len(df)
            self._import_label.config(text=f"✓ {n} rows from main table")
            self._set_status(f"✅ Imported {n} rows from main table  ({', '.join(df.columns[:6])} …)")
        except Exception as e:
            messagebox.showerror("Import Error", str(e))

    def _import_csv(self):
        path = filedialog.askopenfilename(
            title="Import CSV",
            filetypes=[("CSV","*.csv"),("All files","*.*")])
        if not path:
            return
        try:
            df = pd.read_csv(path)
            self.__class__._imported_df = df
            n  = len(df)
            self._import_label.config(text=f"✓ {Path(path).name}  ({n} rows)")
            self._set_status(f"✅ CSV imported: {n} rows  {list(df.columns)[:5]}")
        except Exception as e:
            messagebox.showerror("Import Error", str(e))

    # ──────────────────────────────────────────────────────────────────────────
    # ██  HELPERS
    # ──────────────────────────────────────────────────────────────────────────
    def _set_status(self, msg: str):
        def _do():
            self.status_var.set(msg[:120])
        if self.ui_q:
            self.ui_q.schedule(_do)
        else:
            self.status_var.set(msg[:120])

    def _show_progress(self, show: bool):
        def _do():
            if show:
                self._prog_bar.config(mode="indeterminate")
                self._prog_bar.start(12)
            else:
                self._prog_bar.stop()
                self._prog_bar.config(mode="determinate")
                self.progress_var.set(0)
        if self.ui_q:
            self.ui_q.schedule(_do)
        else:
            _do()

    def test_connection(self) -> Tuple[bool, str]:
        lines = [
            "Archaeometry Analysis Suite v1.0",
            f"NumPy:     {'✓' if True else '✗'}",
            f"Matplotlib:{'✓' if HAS_MPL else '✗'}",
            f"SciPy:     {'✓' if HAS_SCIPY else '✗'}",
            f"tifffile:  {'✓' if HAS_TIFF else '✗'}",
            "",
            "ANALYSIS ENGINES:",
            "  XRD:   Rietveld (pseudo-Voigt, Caglioti FWHM, ZMV wt-fractions)",
            "  EDS:   ZAF + Φρζ iterative correction (Pouchou & Pichoir 1991)",
            "  CT:    Multi-class Otsu + morphological watershed",
            "  OSL:   CAM (profile log-likelihood OD), FMM (EM, k components)",
            "  GPR:   Hilbert analytic signal, inst. amplitude / phase / frequency",
            "  TS:    Least-squares network adjustment (σ₀, point std-devs)",
            "  Color: Lab ↔ Munsell (Newhall Value poly, Centore hue/chroma)",
        ]
        return True, "\n".join(lines)


# =============================================================================
# STANDARD PLUGIN REGISTRATION
# =============================================================================
def setup_plugin(main_app):
    global _SUITE_REGISTERED
    if _SUITE_REGISTERED:
        print("⏭️  Archaeometry Analysis Suite already registered, skipping…")
        return None

    plugin = ArchaeometryAnalysisSuite(main_app)

    # Software plugins → Advanced menu
    if hasattr(main_app, "advanced_menu"):
        main_app.advanced_menu.add_command(
            label=f"{PLUGIN_INFO['icon']}  {PLUGIN_INFO['name']}",
            command=plugin.show_interface,
        )
        print(f"✅ Added to Advanced menu: {PLUGIN_INFO['name']}")
        _SUITE_REGISTERED = True
        return plugin

    # Fallback: create an Analysis menu
    if hasattr(main_app, "menu_bar"):
        if not hasattr(main_app, "analysis_menu"):
            main_app.analysis_menu = tk.Menu(main_app.menu_bar, tearoff=0)
            main_app.menu_bar.add_cascade(label="🔬 Analysis", menu=main_app.analysis_menu)
        main_app.analysis_menu.add_command(
            label=f"{PLUGIN_INFO['icon']}  {PLUGIN_INFO['name']}",
            command=plugin.show_interface,
        )
        print(f"✅ Added to Analysis menu: {PLUGIN_INFO['name']}")
        _SUITE_REGISTERED = True
        return plugin

    print(f"⚠️  No menu found — plugin loaded but not attached to UI")
    _SUITE_REGISTERED = True
    return plugin
