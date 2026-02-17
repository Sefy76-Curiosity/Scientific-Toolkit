"""
Ultimate Publication Plotter v4.1 - Complete Scientific Graphics Suite
MERGED: IUGS-IMA Standards + Pyrolite Integration + Advanced Diagrams

Author: Sefy Levy & DeepSeek
Category: add-ons (provides PLOT_TYPES)
Version: 4.1 (February 16, 2026) - PRODUCTION GRADE
"""

PLUGIN_INFO = {
    'id': 'ultimate_publication_plotter',
    'name': 'Ultimate Publication Plotter',
    'category': 'add-ons',
    'icon': '🏆🪨📊',
    'version': '4.1',
    'requires': ['matplotlib', 'scipy', 'pillow', 'pandas', 'openpyxl', 'pyrolite'],
    'optional': ['mplcursors', 'sklearn', 'compositional'],
    'description': 'IUGS-IMA + Pyrolite + CIPW + 3D Ternary + CoDA + Live Preview'
}

import tkinter as tk
from tkinter import ttk, colorchooser, filedialog, messagebox, scrolledtext
import numpy as np
import pandas as pd
import json
import csv
from pathlib import Path
import datetime
import threading
import warnings
import matplotlib.font_manager as fm
from mpl_toolkits.mplot3d import Axes3D
warnings.filterwarnings('ignore')

# ============================================================================
# CORE IMPORTS
# ============================================================================

HAS_MPL = False
HAS_SCIPY = False
HAS_PIL = False
HAS_MPLCURSORS = False
HAS_SKLEARN = False
HAS_PYROLITE = False
HAS_COMPOSITIONAL = False

try:
    import matplotlib
    matplotlib.use('TkAgg')
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
    from matplotlib.backends.backend_pdf import PdfPages
    from matplotlib.gridspec import GridSpec
    from matplotlib.patches import Rectangle, Ellipse, Polygon
    from matplotlib.lines import Line2D
    from matplotlib.figure import Figure
    import matplotlib.patches as mpatches
    import matplotlib.text as mtext
    HAS_MPL = True

    try:
        import mplcursors
        HAS_MPLCURSORS = True
    except ImportError:
        pass

    try:
        from scipy import stats
        from scipy.optimize import curve_fit, minimize
        from scipy.signal import find_peaks, savgol_filter
        from scipy.interpolate import interp1d
        HAS_SCIPY = True
    except ImportError:
        pass

    try:
        from PIL import Image, ImageDraw, ImageTk
        HAS_PIL = True
    except ImportError:
        pass

    try:
        import sklearn
        HAS_SKLEARN = True
    except ImportError:
        pass

    try:
        import pyrolite.plot
        from pyrolite.geochem import REE, norm, get_REE
        from pyrolite.util.synthetic import normal_scores
        HAS_PYROLITE = True
    except ImportError:
        pass

    try:
        import compositional
        HAS_COMPOSITIONAL = True
    except ImportError:
        pass

except ImportError:
    HAS_MPL = False

# ============================================================================
# CONSTANTS
# ============================================================================

REE_ORDER = ["La", "Ce", "Pr", "Nd", "Sm", "Eu", "Gd", "Tb", "Dy", "Ho", "Er", "Tm", "Yb", "Lu"]

JOURNAL_SIZES = {
    "None": (8, 6),
    "Nature (1-col)": (3.5, 2.8),
    "Nature (2-col)": (7.2, 5.8),
    "Science": (3.5, 3.0),
    "Elsevier": (6.5, 5.0),
    "AGU": (7.0, 5.5),
    "PNAS": (3.5, 3.5),
    "Geology": (7.0, 5.0)
}

# ============ IUGS-IMA NORMALIZATION VALUES ============
REE_NORMALIZATION = {
    "Chondrite (Sun & McDonough 1989)": {
        "La": 0.237, "Ce": 0.612, "Pr": 0.095, "Nd": 0.467, "Sm": 0.153,
        "Eu": 0.058, "Gd": 0.205, "Tb": 0.037, "Dy": 0.254, "Ho": 0.056,
        "Er": 0.165, "Tm": 0.025, "Yb": 0.170, "Lu": 0.025
    },
    "Chondrite (Boynton 1984)": {
        "La": 0.310, "Ce": 0.808, "Pr": 0.122, "Nd": 0.600, "Sm": 0.195,
        "Eu": 0.0735, "Gd": 0.259, "Tb": 0.0474, "Dy": 0.322, "Ho": 0.0718,
        "Er": 0.210, "Tm": 0.0326, "Yb": 0.209, "Lu": 0.0322
    },
    "Chondrite (McDonough & Sun 1995)": {
        "La": 0.237, "Ce": 0.613, "Pr": 0.0928, "Nd": 0.457, "Sm": 0.148,
        "Eu": 0.0563, "Gd": 0.199, "Tb": 0.0361, "Dy": 0.246, "Ho": 0.0546,
        "Er": 0.160, "Tm": 0.0247, "Yb": 0.161, "Lu": 0.0246
    },
    "N-MORB (Sun & McDonough 1989)": {
        "La": 2.5, "Ce": 7.5, "Pr": 1.1, "Nd": 7.3, "Sm": 2.6,
        "Eu": 0.95, "Gd": 3.4, "Tb": 0.64, "Dy": 4.2, "Ho": 0.64,
        "Er": 2.3, "Tm": 0.42, "Yb": 2.1, "Lu": 0.42
    },
    "Primitive Mantle (McDonough & Sun 1995)": {
        "La": 0.648, "Ce": 1.675, "Pr": 0.254, "Nd": 1.25, "Sm": 0.406,
        "Eu": 0.154, "Gd": 0.544, "Tb": 0.099, "Dy": 0.674, "Ho": 0.149,
        "Er": 0.438, "Tm": 0.068, "Yb": 0.441, "Lu": 0.0675
    }
}

# Additional trace element normalization for N-MORB
NMORB_NORM = {
    "Rb": 0.56, "Ba": 6.3, "Th": 0.085, "U": 0.032,
    "Nb": 2.33, "Ta": 0.132, "La": 2.5, "Ce": 7.5,
    "Pb": 0.3, "Pr": 0.95, "Sr": 90, "Nd": 7.3,
    "Sm": 2.63, "Zr": 74, "Hf": 2.05, "Eu": 1.02,
    "Gd": 3.68, "Tb": 0.67, "Dy": 4.55, "Y": 22,
    "Er": 3.0, "Tm": 0.48, "Yb": 3.05, "Lu": 0.46,
    "Sc": 32, "V": 240, "Cr": 285, "Co": 49, "Ni": 105
}

# ============ IUGS TAS FIELDS (Unified) ============
TAS_FIELDS = {
    # Basic volcanic rocks
    "Basalt": {"SiO2": [45, 52], "alkali": [0, 5], "color": "#6497b1", "type": "volcanic"},
    "Basaltic Andesite": {"SiO2": [52, 57], "alkali": [0, 5.9], "color": "#005b96", "type": "volcanic"},
    "Andesite": {"SiO2": [57, 63], "alkali": [0, 5.9], "color": "#03396c", "type": "volcanic"},
    "Dacite": {"SiO2": [63, 69], "alkali": [0, 7.3], "color": "#011f4b", "type": "volcanic"},
    "Rhyolite": {"SiO2": [69, 80], "alkali": [0, 12], "color": "#b22222", "type": "volcanic"},

    # Alkaline volcanic
    "Trachybasalt": {"SiO2": [45, 52], "alkali": [5, 9.4], "color": "#b88b4a", "type": "volcanic"},
    "Trachyandesite": {"SiO2": [52, 57], "alkali": [5.9, 9.4], "color": "#d2b48c", "type": "volcanic"},
    "Trachyte": {"SiO2": [57, 69], "alkali": [9.4, 14], "color": "#4b2e83", "type": "volcanic"},
    "Phonolite": {"SiO2": [45, 57], "alkali": [9.4, 17], "color": "#b88b4a", "type": "volcanic"},

    # Plutonic equivalents
    "Gabbro": {"SiO2": [45, 52], "alkali": [0, 5], "color": "#6497b1", "type": "plutonic"},
    "Diorite": {"SiO2": [52, 63], "alkali": [0, 5.9], "color": "#03396c", "type": "plutonic"},
    "Granodiorite": {"SiO2": [63, 69], "alkali": [0, 7.3], "color": "#011f4b", "type": "plutonic"},
    "Granite": {"SiO2": [69, 80], "alkali": [0, 12], "color": "#b22222", "type": "plutonic"},
    "Syenite": {"SiO2": [52, 69], "alkali": [9.4, 14], "color": "#4b2e83", "type": "plutonic"}
}

# AFM boundary points
AFM_BOUNDARY = [(18, 0), (22, 5), (30, 15), (40, 30), (55, 55), (70, 80), (85, 100)]

# Multi-element spider order
MULTI_ELEMENTS = ['Rb', 'Ba', 'Th', 'U', 'Nb', 'Ta', 'La', 'Ce', 'Sr', 'Nd',
                  'Sm', 'Zr', 'Hf', 'Eu', 'Gd', 'Dy', 'Y', 'Er', 'Yb', 'Lu']

# ============ NEW DIAGRAM CONSTANTS ============

# Meschede Zr/Y-Nb/Y fields (1986)
MESCHEDE_FIELDS = {
    "WPA": {"Zr_Y": [0, 10], "Nb_Y": [0.6, 2.0], "color": "#FFB6C1", "name": "Within-Plate Alkaline"},
    "WPT": {"Zr_Y": [2, 10], "Nb_Y": [0.1, 0.6], "color": "#87CEEB", "name": "Within-Plate Tholeiitic"},
    "VAB": {"Zr_Y": [0, 4], "Nb_Y": [0, 0.4], "color": "#F4A460", "name": "Volcanic Arc Basalt"},
    "N-MORB": {"Zr_Y": [0, 4], "Nb_Y": [0, 0.1], "color": "#B0C4DE", "name": "N-MORB"},
    "E-MORB": {"Zr_Y": [4, 10], "Nb_Y": [0, 0.1], "color": "#98FB98", "name": "E-MORB"}
}

# Shervais V-Ti diagram (1982)
SHERVAIS_FIELDS = {
    "MORB": {"V": [200, 500], "Ti": [8000, 20000], "Ti_V": [20, 50], "color": "#87CEEB"},
    "IAT": {"V": [250, 450], "Ti": [3000, 8000], "Ti_V": [10, 20], "color": "#F4A460"},
    "BAB": {"V": [250, 400], "Ti": [2000, 6000], "Ti_V": [8, 15], "color": "#98FB98"},
    "OIB": {"V": [150, 300], "Ti": [15000, 30000], "Ti_V": [50, 100], "color": "#FFB6C1"}
}

# ============================================================================
# GEOCHEMICAL DATA MANAGER (with Pyrolite integration)
# ============================================================================

class GeochemicalDataManager:
    """Central data manager for all geochemical calculations with Pyrolite"""

    def __init__(self, app):
        self.app = app
        self._dirty = True
        self._cached_df = None
        self._calculation_lock = threading.Lock()

        self.df = pd.DataFrame()
        self.major_mappings = {}
        self.ree_mappings = {}
        self.trace_mappings = {}

        # IUGS complete major elements with molar masses
        self.IUGS_MAJOR = {
            "SiO2": {"required": True, "range": [0, 100], "molar_mass": 60.08},
            "TiO2": {"required": False, "range": [0, 100], "molar_mass": 79.87},
            "Al2O3": {"required": True, "range": [0, 100], "molar_mass": 101.96},
            "Fe2O3": {"required": False, "range": [0, 100], "molar_mass": 159.69},
            "FeO": {"required": False, "range": [0, 100], "molar_mass": 71.84},
            "FeO_total": {"required": True, "range": [0, 100], "molar_mass": 71.84},  # IUGS requirement
            "MnO": {"required": False, "range": [0, 100], "molar_mass": 70.94},
            "MgO": {"required": True, "range": [0, 100], "molar_mass": 40.30},
            "CaO": {"required": True, "range": [0, 100], "molar_mass": 56.08},
            "Na2O": {"required": True, "range": [0, 100], "molar_mass": 61.98},
            "K2O": {"required": True, "range": [0, 100], "molar_mass": 94.20},
            "P2O5": {"required": False, "range": [0, 100], "molar_mass": 141.94}
        }

        # Default correction settings
        self.loi_correction = "None"
        self.anhydrous = True
        self.fe_ratio = "FeO + 0.9*Fe2O3"
        self.blank = 0.0

    def mark_dirty(self):
        """Mark data as needing recalculation"""
        self._dirty = True

    def refresh_from_main(self):
        """Load current data from main app"""
        if hasattr(self.app, 'get_current_samples'):
            samples = self.app.get_current_samples()
        elif hasattr(self.app, 'data_manager') and hasattr(self.app.data_manager, 'get_current_data'):
            samples = self.app.data_manager.get_current_data()
        elif hasattr(self.app, 'samples'):
            samples = self.app.samples
        else:
            return False

        if samples:
            self.df = pd.DataFrame(samples)
            # Convert to numeric where possible
            for col in self.df.columns:
                try:
                    self.df[col] = pd.to_numeric(self.df[col], errors='coerce')
                except:
                    pass
            self.mark_dirty()
            return True
        return False

    def get_column_list(self):
        """Get list of available columns"""
        if self.df.empty:
            return []
        exclude = ['Sample_ID', 'Notes', 'Location', 'Date', 'Description']
        return [col for col in self.df.columns if col not in exclude]

    def calculate_all_indices(self, force=False):
        """Calculate all geochemical indices with caching"""
        if not force and not self._dirty and self._cached_df is not None:
            return self._cached_df

        with self._calculation_lock:
            # Double-check after acquiring lock
            if not force and not self._dirty and self._cached_df is not None:
                return self._cached_df

            df = self._perform_calculations()

            self._cached_df = df
            self._dirty = False
            return df

    def _perform_calculations(self):
        """Perform all geochemical calculations"""
        if self.df.empty:
            return self.df

        df = self.df.copy()

        # Extract major elements using mappings
        major_data = {}
        for element in self.IUGS_MAJOR.keys():
            if element in self.major_mappings:
                col = self.major_mappings[element].get().strip()
                if col and col in df.columns:
                    major_data[element] = df[col].fillna(0)
                else:
                    major_data[element] = pd.Series(0, index=df.index)
            else:
                major_data[element] = pd.Series(0, index=df.index)

        # Calculate FeO_total if not directly mapped
        if 'FeO_total' not in [k for k, v in self.major_mappings.items() if v.get()]:
            # Calculate from FeO and Fe2O3
            feo = major_data.get('FeO', pd.Series(0, index=df.index))
            fe2o3 = major_data.get('Fe2O3', pd.Series(0, index=df.index))
            major_data['FeO_total'] = feo + fe2o3 * 0.8998

        # Apply LOI correction
        if self.loi_correction != "None" and 'LOI' in major_data:
            if "LOI-free" in self.loi_correction:
                total = sum(major_data.values()) - major_data['LOI']
                total = total.replace(0, np.nan)
                for element in major_data:
                    if element != 'LOI':
                        major_data[element] = (major_data[element] / total * 100).fillna(0)
                major_data['LOI'] = pd.Series(0, index=major_data['LOI'].index)
            elif "Subtract" in self.loi_correction:
                total = sum(major_data.values())
                total = total.replace(0, np.nan)
                for element in major_data:
                    major_data[element] = (major_data[element] / total * 100).fillna(0)

        # Apply anhydrous normalization
        if self.anhydrous:
            elements_to_sum = [v for k, v in major_data.items() if k != 'LOI']
            total = sum(elements_to_sum)
            total = total.replace(0, np.nan)
            for element in major_data:
                if element != 'LOI':
                    major_data[element] = (major_data[element] / total * 100).fillna(0)
            if 'LOI' in major_data:
                major_data['LOI'] = pd.Series(0, index=major_data['LOI'].index)

        # Calculate FeO* for AFM
        if "FeO + 0.9*Fe2O3" in self.fe_ratio:
            major_data["FeO_star"] = major_data["FeO"] + 0.9 * major_data["Fe2O3"]
        elif "Fe2O3*0.8998" in self.fe_ratio:
            major_data["FeO_star"] = major_data["Fe2O3"] * 0.8998
        else:
            major_data["FeO_star"] = major_data["FeO"] + major_data["Fe2O3"] * 0.8998

        # Add to dataframe
        for element, series in major_data.items():
            df[f"{element}_wt"] = series

        # Calculate Alkali
        df['Alkali'] = major_data["Na2O"] + major_data["K2O"]

        # ASI (Aluminum Saturation Index)
        al_molar = major_data["Al2O3"] / 101.96
        ca_molar = major_data["CaO"] / 56.08
        na_molar = major_data["Na2O"] / 61.98
        k_molar = major_data["K2O"] / 94.20
        denominator = (ca_molar + na_molar + k_molar).replace(0, np.nan)
        df['ASI'] = al_molar / denominator
        df['ASI'] = df['ASI'].replace([np.inf, -np.inf], np.nan).fillna(0)

        # ASI Classification
        conditions = [
            df['ASI'] > 1.0,
            df['ASI'] < 1.0
        ]
        choices = ['Peraluminous', 'Metaluminous']
        df['ASI_Class'] = np.select(conditions, choices, default='Peralkaline')

        # Mg#
        mg_molar = major_data["MgO"] / 40.30
        fe_molar = major_data["FeO_star"] / 71.84
        denominator = (mg_molar + fe_molar).replace(0, np.nan)
        df['Mg#'] = (mg_molar / denominator * 100).fillna(0)
        df['Mg#_Class'] = np.where(df['Mg#'] > 65, 'Primitive', 'Differentiated')

        # MALI (Modified Alkali-Lime Index)
        df['MALI'] = major_data["Na2O"] + major_data["K2O"] - major_data["CaO"]

        # REE data with blank correction
        for ree in REE_ORDER + ['Y']:
            if ree in self.ree_mappings:
                col = self.ree_mappings[ree].get().strip()
                if col and col in df.columns:
                    values = df[col].fillna(0).values - self.blank
                    values[values < 0] = 0
                    df[f"{ree}_ppm"] = values

        # Chondrite normalization using pyrolite if available
        if HAS_PYROLITE:
            try:
                # Get REE data as DataFrame
                ree_cols = [f"{r}_ppm" for r in REE_ORDER if f"{r}_ppm" in df.columns]
                if len(ree_cols) > 5:
                    ree_df = df[ree_cols].copy()
                    ree_df.columns = [c.replace('_ppm', '') for c in ree_cols]

                    # Use pyrolite for normalization
                    norm_ree = pyrolite.geochem.norm(ree_df, to='chondrite')

                    # Add back to dataframe
                    for r in REE_ORDER:
                        if r in norm_ree.columns:
                            df[f"{r}_N"] = norm_ree[r]
            except:
                # Fallback to manual normalization
                norm_dict = REE_NORMALIZATION.get("Chondrite (Sun & McDonough 1989)", {})
                for ree in REE_ORDER + ['Y']:
                    if ree in norm_dict and f"{ree}_ppm" in df.columns:
                        with np.errstate(divide='ignore', invalid='ignore'):
                            df[f"{ree}_N"] = df[f"{ree}_ppm"] / norm_dict[ree]
                            df[f"{ree}_N"] = df[f"{ree}_N"].replace([np.inf, -np.inf], np.nan).fillna(0)
        else:
            # Manual normalization
            norm_dict = REE_NORMALIZATION.get("Chondrite (Sun & McDonough 1989)", {})
            for ree in REE_ORDER + ['Y']:
                if ree in norm_dict and f"{ree}_ppm" in df.columns:
                    with np.errstate(divide='ignore', invalid='ignore'):
                        df[f"{ree}_N"] = df[f"{ree}_ppm"] / norm_dict[ree]
                        df[f"{ree}_N"] = df[f"{ree}_N"].replace([np.inf, -np.inf], np.nan).fillna(0)

        # Eu anomaly
        if all(e in df.columns for e in ['Eu_N', 'Sm_N', 'Gd_N']):
            with np.errstate(divide='ignore', invalid='ignore'):
                df['Eu_Eu*'] = df['Eu_N'] / np.sqrt(df['Sm_N'] * df['Gd_N'])
                df['Eu_Eu*'] = df['Eu_Eu*'].replace([np.inf, -np.inf], np.nan).fillna(0)

            conditions = [
                df['Eu_Eu*'] < 0.85,
                df['Eu_Eu*'] > 1.15
            ]
            choices = ['Negative', 'Positive']
            df['Eu_Anomaly'] = np.select(conditions, choices, default='None')

        # Ce anomaly
        if all(e in df.columns for e in ['Ce_N', 'La_N', 'Pr_N']):
            with np.errstate(divide='ignore', invalid='ignore'):
                df['Ce_Ce*'] = df['Ce_N'] / np.sqrt(df['La_N'] * df['Pr_N'])
                df['Ce_Ce*'] = df['Ce_Ce*'].replace([np.inf, -np.inf], np.nan).fillna(0)

        # La/Yb ratio
        if all(e in df.columns for e in ['La_N', 'Yb_N']):
            with np.errstate(divide='ignore', invalid='ignore'):
                df['LaN_YbN'] = df['La_N'] / df['Yb_N'].replace(0, np.nan)
                df['LaN_YbN'] = df['LaN_YbN'].replace([np.inf, -np.inf], np.nan).fillna(0)

        # Trace elements with blank correction
        for trace in MULTI_ELEMENTS:
            if trace in self.trace_mappings:
                col = self.trace_mappings[trace].get().strip()
                if col and col in df.columns:
                    values = df[col].fillna(0).values - self.blank
                    values[values < 0] = 0
                    df[f"{trace}_ppm"] = values

        # N-MORB normalization
        for trace in MULTI_ELEMENTS:
            if trace in NMORB_NORM and f"{trace}_ppm" in df.columns:
                with np.errstate(divide='ignore', invalid='ignore'):
                    df[f"{trace}_N-MORB"] = df[f"{trace}_ppm"] / NMORB_NORM[trace]
                    df[f"{trace}_N-MORB"] = df[f"{trace}_N-MORB"].replace([np.inf, -np.inf], np.nan).fillna(0)

        # Pearce Nb-Y diagram
        if 'Nb_ppm' in df.columns and 'Y_ppm' in df.columns:
            with np.errstate(divide='ignore', invalid='ignore'):
                df['Nb_Y'] = df['Nb_ppm'] / df['Y_ppm'].replace(0, np.nan)
                df['Nb_Y'] = df['Nb_Y'].replace([np.inf, -np.inf], np.nan).fillna(0)
            df['NbY_Tectonic'] = np.where(df['Nb_Y'] > 0.1, 'WPG', 'VAG+COLG+ORG')

        # Ta-Yb diagram
        if 'Ta_ppm' in df.columns and 'Yb_ppm' in df.columns:
            with np.errstate(divide='ignore', invalid='ignore'):
                df['Ta_Yb'] = df['Ta_ppm'] / df['Yb_ppm'].replace(0, np.nan)
                df['Ta_Yb'] = df['Ta_Yb'].replace([np.inf, -np.inf], np.nan).fillna(0)

        # Rb-Y+Nb diagram
        if all(e in df.columns for e in ['Rb_ppm', 'Y_ppm', 'Nb_ppm']):
            with np.errstate(divide='ignore', invalid='ignore'):
                y_nb = (df['Y_ppm'] + df['Nb_ppm']).replace(0, np.nan)
                df['Rb_Y+Nb'] = df['Rb_ppm'] / y_nb
                df['Rb_Y+Nb'] = df['Rb_Y+Nb'].replace([np.inf, -np.inf], np.nan).fillna(0)

        # Whalen A-type discrimination
        if all(e in df.columns for e in ['Zr_ppm', 'Nb_ppm', 'Ce_ppm', 'Y_ppm']):
            df['Zr+Nb+Ce+Y'] = sum(df[f"{e}_ppm"] for e in ['Zr', 'Nb', 'Ce', 'Y'] if f"{e}_ppm" in df.columns)
            if 'FeO_star_wt' in df.columns and 'MgO_wt' in df.columns:
                with np.errstate(divide='ignore', invalid='ignore'):
                    df['FeO_MgO'] = df['FeO_star_wt'] / df['MgO_wt'].replace(0, np.nan)
                    df['FeO_MgO'] = df['FeO_MgO'].replace([np.inf, -np.inf], np.nan).fillna(0)

                conditions = [
                    (df['Zr+Nb+Ce+Y'] > 350) & (df['FeO_MgO'] > 10),
                    (df['Zr+Nb+Ce+Y'] <= 350) | (df['FeO_MgO'] <= 10)
                ]
                df['Granite_Type'] = np.select(conditions, ['A-type', 'I-S-type'], default='Unknown')

        # === NEW: Meschede Zr/Y vs Nb/Y ===
        if 'Zr_ppm' in df.columns and 'Y_ppm' in df.columns and 'Nb_ppm' in df.columns:
            with np.errstate(divide='ignore', invalid='ignore'):
                df['Zr_Y'] = df['Zr_ppm'] / df['Y_ppm'].replace(0, np.nan)
                df['Zr_Y'] = df['Zr_Y'].replace([np.inf, -np.inf], np.nan).fillna(0)
                df['Nb_Y_meschede'] = df['Nb_ppm'] / df['Y_ppm'].replace(0, np.nan)
                df['Nb_Y_meschede'] = df['Nb_Y_meschede'].replace([np.inf, -np.inf], np.nan).fillna(0)

        # === NEW: Shervais V-Ti ===
        if 'V_ppm' in df.columns and 'Ti_ppm' in df.columns:
            with np.errstate(divide='ignore', invalid='ignore'):
                df['Ti_V'] = df['Ti_ppm'] / df['V_ppm'].replace(0, np.nan)
                df['Ti_V'] = df['Ti_V'].replace([np.inf, -np.inf], np.nan).fillna(0)

        # === NEW: CIPW Norm Calculation ===
        df = self.calculate_cipw_norm(df, major_data)

        # === NEW: Zircon Saturation Temperature ===
        if all(k in df.columns for k in ['SiO2_wt', 'Al2O3_wt', 'Na2O_wt', 'K2O_wt', 'CaO_wt', 'Zr_ppm']):
            df['T_zircon_C'] = df.apply(self.calculate_zircon_temperature, axis=1)

        df['Analysis_Date'] = datetime.now().strftime('%Y-%m-%d')
        return df

    def calculate_cipw_norm(self, df, major_data):
        """Calculate CIPW normative minerals (IUGS standard)"""
        # This is a simplified version - full CIPW is complex
        # For production, consider using pyrolite's implementation

        if not HAS_PYROLITE:
            # Simplified norm for demonstration
            df['CIPW_Q'] = 0  # Quartz
            df['CIPW_Or'] = major_data['K2O'] * 5.0  # Orthoclase
            df['CIPW_Ab'] = major_data['Na2O'] * 8.0  # Albite
            df['CIPW_An'] = major_data['CaO'] * 4.5  # Anorthite
            df['CIPW_Di'] = 0  # Diopside
            df['CIPW_Hy'] = 0  # Hypersthene
            df['CIPW_Ol'] = 0  # Olivine
            df['CIPW_Mt'] = major_data['FeO_star'] * 2.0  # Magnetite
            df['CIPW_Ilm'] = major_data['TiO2'] * 2.0  # Ilmenite
            df['CIPW_Ap'] = major_data['P2O5'] * 2.5  # Apatite
        else:
            try:
                # Use pyrolite for proper CIPW
                # This would require setting up the data properly
                pass
            except:
                pass

        return df

    def calculate_zircon_temperature(self, row):
        """Calculate zircon saturation temperature (Watson & Harrison 1983)"""
        # T(°C) = 12900 / [2.95 + 0.85M + ln(496000/Zr_melt)]
        # where M = (Na + K + 2Ca)/(Al * Si) in cation fraction

        try:
            # Get values
            sio2 = row.get('SiO2_wt', 0)
            al2o3 = row.get('Al2O3_wt', 0)
            na2o = row.get('Na2O_wt', 0)
            k2o = row.get('K2O_wt', 0)
            cao = row.get('CaO_wt', 0)
            zr = row.get('Zr_ppm', 0)

            if min(sio2, al2o3, na2o, k2o, cao, zr) <= 0:
                return np.nan

            # Convert to cation fractions
            si = sio2 / 60.08
            al = (al2o3 / 101.96) * 2
            na = (na2o / 61.98) * 2
            k = (k2o / 94.20) * 2
            ca = cao / 56.08

            # Calculate M
            M = (na + k + 2*ca) / (al * si) if al * si > 0 else 0

            if M <= 0 or zr <= 0:
                return np.nan

            # Calculate temperature
            T = 12900 / (2.95 + 0.85*M + np.log(496000 / zr))
            return T - 273.15  # Convert to °C

        except:
            return np.nan

    def get_available_indices(self):
        """Get list of calculated indices available"""
        if self.df.empty:
            return []
        return [col for col in self.df.columns if col not in self.get_column_list()]

# ============================================================================
# GEOCHEMICAL MAPPING DIALOG (with Live Preview)
# ============================================================================

class GeochemicalMappingDialog(tk.Toplevel):
    """Unified mapping dialog for major, REE, and trace elements with live preview"""

    def __init__(self, parent, data_manager, callback):
        super().__init__(parent)
        self.title("Geochemical Column Mapping")
        self.geometry("1000x700")
        self.transient(parent)
        self.data_manager = data_manager
        self.callback = callback

        # Refresh data
        self.data_manager.refresh_from_main()
        self.columns = self.data_manager.get_column_list()
        self.preview_df = None

        self._create_ui()
        self._update_preview()

    def _create_ui(self):
        main = ttk.Frame(self, padding=10)
        main.pack(fill=tk.BOTH, expand=True)

        # Split into left (mapping) and right (preview)
        paned = ttk.PanedWindow(main, orient=tk.HORIZONTAL)
        paned.pack(fill=tk.BOTH, expand=True)

        # Left panel - Notebook with tabs
        left_panel = ttk.Frame(paned)
        paned.add(left_panel, weight=1)

        notebook = ttk.Notebook(left_panel)
        notebook.pack(fill=tk.BOTH, expand=True)

        # === TAB 1: MAJOR ELEMENTS ===
        major_tab = ttk.Frame(notebook)
        notebook.add(major_tab, text="🪨 Major Elements")
        self._create_major_tab(major_tab)

        # === TAB 2: REE ELEMENTS ===
        ree_tab = ttk.Frame(notebook)
        notebook.add(ree_tab, text="🧪 REE + Y")
        self._create_ree_tab(ree_tab)

        # === TAB 3: TRACE ELEMENTS ===
        trace_tab = ttk.Frame(notebook)
        notebook.add(trace_tab, text="🔬 Trace Elements")
        self._create_trace_tab(trace_tab)

        # === TAB 4: CORRECTIONS ===
        corr_tab = ttk.Frame(notebook)
        notebook.add(corr_tab, text="⚙️ Corrections")
        self._create_corrections_tab(corr_tab)

        # Right panel - Live Preview
        right_panel = ttk.Frame(paned)
        paned.add(right_panel, weight=1)

        self._create_preview_panel(right_panel)

        # Buttons
        btn_frame = ttk.Frame(main)
        btn_frame.pack(fill=tk.X, pady=5)

        ttk.Button(btn_frame, text="Auto-Detect All",
                  command=self.auto_detect_all).pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_frame, text="Preview Calculations",
                  command=self._update_preview).pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_frame, text="Apply Mapping",
                  command=self._apply).pack(side=tk.RIGHT, padx=2)
        ttk.Button(btn_frame, text="Cancel",
                  command=self.destroy).pack(side=tk.RIGHT, padx=2)

    def _create_preview_panel(self, parent):
        """Create live preview panel"""
        # Preview notebook
        preview_notebook = ttk.Notebook(parent)
        preview_notebook.pack(fill=tk.BOTH, expand=True)

        # Tab 1: Sample Counts
        counts_tab = ttk.Frame(preview_notebook)
        preview_notebook.add(counts_tab, text="📊 Sample Counts")

        self.counts_text = scrolledtext.ScrolledText(counts_tab, height=20, font=('Courier', 9))
        self.counts_text.pack(fill=tk.BOTH, expand=True, padx=2, pady=2)

        # Tab 2: Preview Data
        data_tab = ttk.Frame(preview_notebook)
        preview_notebook.add(data_tab, text="👁️ Preview Data")

        # Treeview for data preview
        columns = ("Element", "Mapped Column", "Samples", "Min", "Max", "Mean")
        self.preview_tree = ttk.Treeview(data_tab, columns=columns, show="headings", height=15)

        for col in columns:
            self.preview_tree.heading(col, text=col)
            self.preview_tree.column(col, width=80)

        vsb = ttk.Scrollbar(data_tab, orient=tk.VERTICAL, command=self.preview_tree.yview)
        self.preview_tree.configure(yscrollcommand=vsb.set)

        self.preview_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)

        # Tab 3: Calculated Indices
        indices_tab = ttk.Frame(preview_notebook)
        preview_notebook.add(indices_tab, text="📈 Calculated Indices")

        self.indices_text = scrolledtext.ScrolledText(indices_tab, height=20, font=('Courier', 9))
        self.indices_text.pack(fill=tk.BOTH, expand=True, padx=2, pady=2)

    def _create_major_tab(self, parent):
        """Major elements mapping tab"""
        frame = ttk.Frame(parent, padding=5)
        frame.pack(fill=tk.BOTH, expand=True)

        canvas = tk.Canvas(frame, highlightthickness=0)
        scrollbar = ttk.Scrollbar(frame, orient=tk.VERTICAL, command=canvas.yview)
        scrollable = ttk.Frame(canvas)

        scrollable.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=scrollable, anchor=tk.NW)
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # Required elements first
        ttk.Label(scrollable, text="REQUIRED ELEMENTS (IUGS):",
                 font=('Arial', 8, 'bold'), foreground='red').grid(row=0, column=0, columnspan=2, pady=5, sticky=tk.W)

        required = ["SiO2", "Al2O3", "MgO", "CaO", "Na2O", "K2O", "FeO_total"]
        for i, element in enumerate(required):
            self._create_mapping_row(scrollable, element, i+1, 0, required=True)

        ttk.Label(scrollable, text="\nOPTIONAL ELEMENTS:",
                 font=('Arial', 8, 'bold')).grid(row=len(required)+2, column=0, columnspan=2, pady=5, sticky=tk.W)

        optional = ["TiO2", "Fe2O3", "FeO", "MnO", "P2O5", "LOI"]
        for i, element in enumerate(optional):
            self._create_mapping_row(scrollable, element, i+len(required)+3, 0)

    def _create_ree_tab(self, parent):
        """REE mapping tab"""
        frame = ttk.Frame(parent, padding=5)
        frame.pack(fill=tk.BOTH, expand=True)

        canvas = tk.Canvas(frame, highlightthickness=0)
        scrollbar = ttk.Scrollbar(frame, orient=tk.VERTICAL, command=canvas.yview)
        scrollable = ttk.Frame(canvas)

        scrollable.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=scrollable, anchor=tk.NW)
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        ree_list = REE_ORDER + ["Y"]
        for i, element in enumerate(ree_list):
            self._create_mapping_row(scrollable, element, i, 0, is_ree=True)

    def _create_trace_tab(self, parent):
        """Trace elements mapping tab"""
        frame = ttk.Frame(parent, padding=5)
        frame.pack(fill=tk.BOTH, expand=True)

        canvas = tk.Canvas(frame, highlightthickness=0)
        scrollbar = ttk.Scrollbar(frame, orient=tk.VERTICAL, command=canvas.yview)
        scrollable = ttk.Frame(canvas)

        scrollable.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=scrollable, anchor=tk.NW)
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        trace_list = MULTI_ELEMENTS
        for i, element in enumerate(trace_list):
            self._create_mapping_row(scrollable, element, i, 0, is_trace=True)

    def _create_corrections_tab(self, parent):
        """Corrections and options tab"""
        frame = ttk.Frame(parent, padding=10)
        frame.pack(fill=tk.BOTH, expand=True)

        # LOI Correction
        loi_frame = ttk.LabelFrame(frame, text="LOI Correction", padding=5)
        loi_frame.pack(fill=tk.X, pady=5)

        self.loi_var = tk.StringVar(value=self.data_manager.loi_correction)
        ttk.Combobox(loi_frame, textvariable=self.loi_var,
                    values=["None", "LOI-free 100%", "Subtract LOI"],
                    width=20).pack(anchor=tk.W)

        # Anhydrous normalization
        self.anhydrous_var = tk.BooleanVar(value=self.data_manager.anhydrous)
        ttk.Checkbutton(loi_frame, text="Anhydrous 100% normalization",
                       variable=self.anhydrous_var).pack(anchor=tk.W, pady=2)

        # Fe speciation
        fe_frame = ttk.LabelFrame(frame, text="Fe Speciation", padding=5)
        fe_frame.pack(fill=tk.X, pady=5)

        self.fe_var = tk.StringVar(value=self.data_manager.fe_ratio)
        ttk.Combobox(fe_frame, textvariable=self.fe_var,
                    values=["FeO + 0.9*Fe2O3", "Fe2O3*0.8998", "Total Fe as FeO"],
                    width=25).pack(anchor=tk.W)

        # Blank correction
        blank_frame = ttk.LabelFrame(frame, text="Blank Correction", padding=5)
        blank_frame.pack(fill=tk.X, pady=5)

        blank_row = ttk.Frame(blank_frame)
        blank_row.pack(anchor=tk.W)
        ttk.Label(blank_row, text="Blank value (ppm):").pack(side=tk.LEFT)
        self.blank_var = tk.DoubleVar(value=self.data_manager.blank)
        ttk.Spinbox(blank_row, from_=0, to=100, increment=0.01,
                   textvariable=self.blank_var, width=8).pack(side=tk.LEFT, padx=5)

        # === NEW: CoDA Link ===
        coda_frame = ttk.LabelFrame(frame, text="Compositional Data Analysis", padding=5)
        coda_frame.pack(fill=tk.X, pady=5)

        self.send_to_coda_btn = ttk.Button(coda_frame, text="📤 Send to Compositional Plugin",
                                          command=self.send_to_coda)
        self.send_to_coda_btn.pack(anchor=tk.W, pady=2)

        if not HAS_COMPOSITIONAL:
            self.send_to_coda_btn.config(state=tk.DISABLED)
            ttk.Label(coda_frame, text="(compositional plugin not installed)",
                     font=('Arial', 7, 'italic')).pack(anchor=tk.W)

    def _create_mapping_row(self, parent, element, row, col, required=False, is_ree=False, is_trace=False):
        """Create a single mapping row with sample count preview"""
        frame = ttk.Frame(parent)
        frame.grid(row=row, column=col, padx=2, pady=1, sticky=tk.W)

        # Element label
        if required:
            label_text = f"{element}*:"
            fg = "red"
        else:
            label_text = f"{element}:"
            fg = "black"

        ttk.Label(frame, text=label_text, font=('Arial', 8, 'bold' if required else 'normal'),
                 foreground=fg, width=8).pack(side=tk.LEFT)

        # Combobox
        var = tk.StringVar()
        if is_ree:
            if element not in self.data_manager.ree_mappings:
                self.data_manager.ree_mappings[element] = var
            else:
                var = self.data_manager.ree_mappings[element]
        elif is_trace:
            if element not in self.data_manager.trace_mappings:
                self.data_manager.trace_mappings[element] = var
            else:
                var = self.data_manager.trace_mappings[element]
        else:
            if element not in self.data_manager.major_mappings:
                self.data_manager.major_mappings[element] = var
            else:
                var = self.data_manager.major_mappings[element]

        combo = ttk.Combobox(frame, textvariable=var, values=[""] + self.columns,
                             width=12, font=('Arial', 8))
        combo.pack(side=tk.LEFT, padx=2)
        combo.bind('<<ComboboxSelected>>', lambda e: self._update_preview())

        # Sample count label (updated in preview)
        count_label = ttk.Label(frame, text="", font=('Arial', 7), foreground='gray')
        count_label.pack(side=tk.LEFT, padx=2)

        # Store reference
        if not hasattr(self, '_count_labels'):
            self._count_labels = {}
        self._count_labels[element] = count_label

        return var

    def _update_preview(self):
        """Update live preview with current mappings"""
        # Update correction settings temporarily
        self.data_manager.loi_correction = self.loi_var.get()
        self.data_manager.anhydrous = self.anhydrous_var.get()
        self.data_manager.fe_ratio = self.fe_var.get()
        self.data_manager.blank = self.blank_var.get()

        # Calculate preview data
        preview_df = self.data_manager.calculate_all_indices(force=True)

        # Update sample count labels
        if hasattr(self, '_count_labels'):
            for element, label in self._count_labels.items():
                # Find which mapping this element belongs to
                col = None
                if element in self.data_manager.major_mappings:
                    col = self.data_manager.major_mappings[element].get()
                elif element in self.data_manager.ree_mappings:
                    col = self.data_manager.ree_mappings[element].get()
                elif element in self.data_manager.trace_mappings:
                    col = self.data_manager.trace_mappings[element].get()

                if col and col in preview_df.columns:
                    count = preview_df[col].notna().sum()
                    label.config(text=f"({count})")
                else:
                    label.config(text="")

        # Update counts text
        self.counts_text.delete(1.0, tk.END)
        self.counts_text.insert(1.0, "SAMPLE COUNTS BY ELEMENT GROUP:\n\n")

        self.counts_text.insert(1.0, "MAJOR ELEMENTS:\n")
        for element in self.data_manager.major_mappings:
            col = self.data_manager.major_mappings[element].get()
            if col and col in preview_df.columns:
                count = preview_df[col].notna().sum()
                self.counts_text.insert(tk.END, f"  {element}: {col} → {count} samples\n")

        self.counts_text.insert(tk.END, "\nREE ELEMENTS:\n")
        for element in self.data_manager.ree_mappings:
            col = self.data_manager.ree_mappings[element].get()
            if col and col in preview_df.columns:
                count = preview_df[col].notna().sum()
                self.counts_text.insert(tk.END, f"  {element}: {col} → {count} samples\n")

        self.counts_text.insert(tk.END, "\nTRACE ELEMENTS:\n")
        for element in self.data_manager.trace_mappings:
            col = self.data_manager.trace_mappings[element].get()
            if col and col in preview_df.columns:
                count = preview_df[col].notna().sum()
                self.counts_text.insert(tk.END, f"  {element}: {col} → {count} samples\n")

        # Update preview tree
        for item in self.preview_tree.get_children():
            self.preview_tree.delete(item)

        # Show first 5 elements with stats
        for element in list(self.data_manager.major_mappings.keys())[:5]:
            col = self.data_manager.major_mappings[element].get()
            if col and col in preview_df.columns:
                data = preview_df[col].dropna()
                if len(data) > 0:
                    self.preview_tree.insert("", tk.END, values=(
                        element, col[:10], len(data),
                        f"{data.min():.2f}", f"{data.max():.2f}", f"{data.mean():.2f}"
                    ))

        # Update indices preview
        self.indices_text.delete(1.0, tk.END)
        self.indices_text.insert(1.0, "CALCULATED INDICES (first 5 samples):\n\n")

        indices = self.data_manager.get_available_indices()[:10]
        if indices:
            # Header
            header = "Sample".ljust(15)
            for idx in indices:
                header += idx[:10].ljust(12)
            self.indices_text.insert(tk.END, header + "\n")
            self.indices_text.insert(tk.END, "-" * (15 + len(indices)*12) + "\n")

            # Data
            for i, (idx, row) in enumerate(preview_df.head(5).iterrows()):
                line = str(row.get('Sample_ID', f'S{i}'))[:15].ljust(15)
                for col in indices:
                    val = row.get(col, '')
                    if isinstance(val, float):
                        line += f"{val:.2f}".ljust(12)
                    else:
                        line += str(val)[:10].ljust(12)
                self.indices_text.insert(tk.END, line + "\n")

    def auto_detect_all(self):
        """Auto-detect all element mappings"""
        # Major elements
        major_keywords = {
            "SiO2": ["sio2", "si", "silica", "sio₂", "sio2_wt"],
            "TiO2": ["tio2", "ti", "titanium", "tio₂", "tio2_wt"],
            "Al2O3": ["al2o3", "al", "alumina", "al₂o₃", "al2o3_wt"],
            "Fe2O3": ["fe2o3", "fe₂o₃", "ferric", "fe2o3_wt"],
            "FeO": ["feo", "ferrous", "feo_wt"],
            "FeO_total": ["feo_total", "feot", "total_fe", "feo*"],
            "MnO": ["mno", "mn", "manganese", "mno_wt"],
            "MgO": ["mgo", "mg", "magnesium", "mgo_wt"],
            "CaO": ["cao", "ca", "calcium", "cao_wt"],
            "Na2O": ["na2o", "na", "sodium", "na₂o", "na2o_wt"],
            "K2O": ["k2o", "k", "potassium", "k₂o", "k2o_wt"],
            "P2O5": ["p2o5", "p", "phosphorus", "p₂o₅", "p2o5_wt"],
            "LOI": ["loi", "loss"]
        }

        for element, keywords in major_keywords.items():
            if element in self.data_manager.major_mappings:
                for col in self.columns:
                    col_lower = col.lower()
                    if any(kw in col_lower for kw in keywords):
                        self.data_manager.major_mappings[element].set(col)
                        break

        # REE elements
        ree_variations = {
            "La": ["la", "lanthanum"],
            "Ce": ["ce", "cerium"],
            "Pr": ["pr", "praseodymium"],
            "Nd": ["nd", "neodymium"],
            "Sm": ["sm", "samarium"],
            "Eu": ["eu", "europium"],
            "Gd": ["gd", "gadolinium"],
            "Tb": ["tb", "terbium"],
            "Dy": ["dy", "dysprosium"],
            "Ho": ["ho", "holmium"],
            "Er": ["er", "erbium"],
            "Tm": ["tm", "thulium"],
            "Yb": ["yb", "ytterbium"],
            "Lu": ["lu", "lutetium"],
            "Y": ["y", "yttrium"]
        }

        for element, keywords in ree_variations.items():
            if element in self.data_manager.ree_mappings:
                for col in self.columns:
                    col_lower = col.lower()
                    if any(kw in col_lower for kw in keywords):
                        self.data_manager.ree_mappings[element].set(col)
                        break

        # Trace elements
        trace_keywords = {
            "Zr": ["zr", "zirconium"],
            "Nb": ["nb", "niobium"],
            "Y": ["y", "yttrium"],
            "Rb": ["rb", "rubidium"],
            "Ta": ["ta", "tantalum"],
            "Yb": ["yb", "ytterbium"],
            "Th": ["th", "thorium"],
            "U": ["u", "uranium"],
            "Sr": ["sr", "strontium"],
            "Ba": ["ba", "barium"],
            "Cr": ["cr", "chromium"],
            "Ni": ["ni", "nickel"],
            "V": ["v", "vanadium"],
            "Ti": ["ti", "titanium"]
        }

        for element, keywords in trace_keywords.items():
            if element in self.data_manager.trace_mappings:
                for col in self.columns:
                    col_lower = col.lower()
                    if any(kw in col_lower for kw in keywords):
                        self.data_manager.trace_mappings[element].set(col)
                        break

        self._update_preview()
        messagebox.showinfo("Auto-Detect", "Auto-detection complete. Review mappings in preview.")

    def send_to_coda(self):
        """Send data to Compositional Data Analysis plugin"""
        if not HAS_COMPOSITIONAL:
            messagebox.showerror("Error", "Compositional plugin not installed")
            return

        # Get current data with calculations
        df = self.data_manager.calculate_all_indices()

        if df.empty:
            messagebox.showwarning("No Data", "No data to send")
            return

        # Ask which columns to send
        dialog = tk.Toplevel(self)
        dialog.title("Send to Compositional Plugin")
        dialog.geometry("400x300")
        dialog.transient(self)

        ttk.Label(dialog, text="Select columns for CLR/ILR transformation:",
                 font=('Arial', 10, 'bold')).pack(pady=10)

        listbox = tk.Listbox(dialog, selectmode=tk.EXTENDED, height=10)
        listbox.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)

        # Add major elements
        for col in self.data_manager.get_column_list():
            listbox.insert(tk.END, col)

        scroll = ttk.Scrollbar(dialog, command=listbox.yview)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
        listbox.config(yscrollcommand=scroll.set)

        def send():
            selected = [listbox.get(i) for i in listbox.curselection()]
            if not selected:
                messagebox.showwarning("No Selection", "Select at least one column")
                return

            # Create subset for compositional analysis
            comp_df = df[selected].copy()

            # Try to send to compositional plugin
            if hasattr(self.data_manager.app, 'compositional_plugin'):
                self.data_manager.app.compositional_plugin.load_data(comp_df)
                messagebox.showinfo("Success", f"Sent {len(selected)} columns to Compositional plugin")
                dialog.destroy()
            else:
                # Save to file instead
                filename = filedialog.asksaveasfilename(
                    defaultextension=".csv",
                    filetypes=[("CSV", "*.csv")],
                    initialfile="compositional_data.csv"
                )
                if filename:
                    comp_df.to_csv(filename, index=False)
                    messagebox.showinfo("Success", f"Data saved to {filename}")
                    dialog.destroy()

        ttk.Button(dialog, text="Send", command=send).pack(pady=10)

    def _apply(self):
        """Apply mappings and corrections"""
        # Update correction settings
        self.data_manager.loi_correction = self.loi_var.get()
        self.data_manager.anhydrous = self.anhydrous_var.get()
        self.data_manager.fe_ratio = self.fe_var.get()
        self.data_manager.blank = self.blank_var.get()

        # Calculate all indices
        self.data_manager.calculate_all_indices(force=True)

        self.callback(self.data_manager)
        self.destroy()

# ============================================================================
# TEMPLATE MANAGER
# ============================================================================

class TemplateManager:
    """Manages loading and applying templates from app's templates directory"""

    def __init__(self, app):
        self.app = app
        self.templates = {}

        # Get base directory
        if hasattr(app, 'base_dir'):
            base_dir = app.base_dir
        elif hasattr(app, 'config_dir'):
            base_dir = Path(app.config_dir).parent
        else:
            base_dir = Path.cwd()

        self.template_dir = Path(base_dir) / 'templates'
        print(f"📁 Looking for templates in: {self.template_dir.absolute()}")

        self.load_templates()

    def load_templates(self):
        """Load all JSON templates"""
        if not self.template_dir.exists():
            print(f"📁 Creating templates directory: {self.template_dir}")
            self.template_dir.mkdir(parents=True, exist_ok=True)
            return

        loaded = 0
        for template_file in self.template_dir.glob('*.json'):
            print(f"📄 Found template file: {template_file.name}")
            try:
                with open(template_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)

                    # Handle multiple templates in one file
                    for template_key, template_content in data.items():
                        if 'name' not in template_content:
                            template_content['name'] = template_key
                        self.templates[template_content['name']] = template_content
                        loaded += 1
                        print(f"✅ Loaded template: {template_content['name']}")

            except Exception as e:
                print(f"⚠️ Error loading {template_file.name}: {e}")

        print(f"📊 Loaded {loaded} templates")
        print(f"📊 Available: {list(self.templates.keys())}")

    def get_template_names(self):
        return list(self.templates.keys())

    def import_template(self):
        """Import a template file"""
        path = filedialog.askopenfilename(
            title="Import Template",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")]
        )

        if not path:
            return None

        try:
            with open(path, 'r', encoding='utf-8') as f:
                data = json.load(f)

            if not isinstance(data, dict):
                raise ValueError("Template file must contain a JSON object")

            self.template_dir.mkdir(parents=True, exist_ok=True)

            # Copy file
            dest = self.template_dir / Path(path).name
            counter = 1
            while dest.exists():
                dest = self.template_dir / f"{Path(path).stem}_{counter}{Path(path).suffix}"
                counter += 1

            with open(dest, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2)

            # Load templates
            loaded = 0
            for template_key, template_content in data.items():
                if 'name' not in template_content:
                    template_content['name'] = template_key
                self.templates[template_content['name']] = template_content
                loaded += 1

            messagebox.showinfo("Success", f"Imported {loaded} templates")
            return list(data.keys())[0]

        except Exception as e:
            messagebox.showerror("Error", f"Failed to import: {e}")
            return None

    def apply_style(self, ax, template_name):
        """Apply template styling to axis - ENHANCED with visible styling"""
        if template_name not in self.templates:
            return ax

        style = self.templates[template_name]

        # Apply axis styling
        axes_style = style.get('axes', {})
        ax.tick_params(
            direction=axes_style.get('direction', 'in'),
            top=axes_style.get('mirror', True),
            right=axes_style.get('mirror', True),
            bottom=True,
            left=True,
            which='major',
            length=axes_style.get('major_tick_len', 5),
            width=axes_style.get('spine_width', 1.0)
        )

        # Apply spine width AND COLOR
        spine_width = axes_style.get('spine_width', 1.0)
        spine_color = axes_style.get('spine_color', 'black')

        for spine in ax.spines.values():
            spine.set_linewidth(spine_width)
            spine.set_color(spine_color)

        # Apply grid with COLOR
        grid_style = style.get('grid', {})
        if grid_style.get('enabled', False):
            ax.grid(
                True,
                which='major',
                linestyle=grid_style.get('style', '--'),
                linewidth=grid_style.get('width', 0.5),
                color=grid_style.get('color', 'gray'),
                alpha=grid_style.get('alpha', 0.3)
            )

        # Apply font styling
        font_style = style.get('fonts', {})
        if font_style:
            label_size = font_style.get('label_size', 10)
            tick_size = font_style.get('tick_size', 9)
            font_family = 'Arial'
            font_weight = font_style.get('weight', 'normal')

            if ax.get_xlabel():
                ax.xaxis.label.set_size(label_size)
                ax.xaxis.label.set_family(font_family)
                ax.xaxis.label.set_weight(font_weight)

            if ax.get_ylabel():
                ax.yaxis.label.set_size(label_size)
                ax.yaxis.label.set_family(font_family)
                ax.yaxis.label.set_weight(font_weight)

            if hasattr(ax, 'get_title') and ax.get_title():
                ax.title.set_size(label_size + 1)
                ax.title.set_family(font_family)
                ax.title.set_weight('bold')

            for label in ax.get_xticklabels() + ax.get_yticklabels():
                label.set_fontsize(tick_size)
                label.set_family(font_family)
                if font_weight == 'bold':
                    label.set_weight('bold')

        return ax

    def get_geochem_values(self, template_name):
        if template_name not in self.templates:
            return None
        return self.templates[template_name].get('geochem', {}).get('norm_values', None)

# ============================================================================
# COLUMN SELECTOR (kept for backward compatibility)
# ============================================================================

class ColumnSelector(tk.Toplevel):
    """Interactive column mapping for complex datasets (legacy)"""

    def __init__(self, parent, samples, callback):
        super().__init__(parent)
        self.title("Column Selector")
        self.geometry("500x400")
        self.transient(parent)
        self.samples = samples
        self.callback = callback

        self._create_ui()

    def _create_ui(self):
        main = ttk.Frame(self, padding=10)
        main.pack(fill=tk.BOTH, expand=True)

        ttk.Label(main, text="Map data columns to plot axes:",
                 font=('Arial', 10, 'bold')).pack(pady=5)

        # Get available columns
        columns = []
        if self.samples:
            for col in self.samples[0].keys():
                if col not in ['Sample_ID', 'Notes']:
                    columns.append(col)

        # X axis
        x_frame = ttk.Frame(main)
        x_frame.pack(fill=tk.X, pady=5)
        ttk.Label(x_frame, text="X-axis:", width=10).pack(side=tk.LEFT)
        self.x_var = tk.StringVar()
        ttk.Combobox(x_frame, textvariable=self.x_var, values=columns,
                    state='readonly').pack(side=tk.LEFT, fill=tk.X, expand=True)

        # Y axis
        y_frame = ttk.Frame(main)
        y_frame.pack(fill=tk.X, pady=5)
        ttk.Label(y_frame, text="Y-axis:", width=10).pack(side=tk.LEFT)
        self.y_var = tk.StringVar()
        ttk.Combobox(y_frame, textvariable=self.y_var, values=columns,
                    state='readonly').pack(side=tk.LEFT, fill=tk.X, expand=True)

        # Z axis (optional)
        z_frame = ttk.Frame(main)
        z_frame.pack(fill=tk.X, pady=5)
        ttk.Label(z_frame, text="Z-axis (opt):", width=10).pack(side=tk.LEFT)
        self.z_var = tk.StringVar()
        ttk.Combobox(z_frame, textvariable=self.z_var, values=[''] + columns,
                    state='readonly').pack(side=tk.LEFT, fill=tk.X, expand=True)

        # Error column
        err_frame = ttk.Frame(main)
        err_frame.pack(fill=tk.X, pady=5)
        ttk.Label(err_frame, text="Error (opt):", width=10).pack(side=tk.LEFT)
        self.err_var = tk.StringVar()
        ttk.Combobox(err_frame, textvariable=self.err_var, values=[''] + columns,
                    state='readonly').pack(side=tk.LEFT, fill=tk.X, expand=True)

        # Preview
        preview_frame = ttk.LabelFrame(main, text="Data Preview", padding=10)
        preview_frame.pack(fill=tk.BOTH, expand=True, pady=10)

        preview_text = tk.Text(preview_frame, height=10, width=50)
        preview_text.pack(fill=tk.BOTH, expand=True)

        if self.samples:
            preview_text.insert('1.0', f"Columns: {', '.join(columns)}\n\n")
            preview_text.insert('end', f"Total samples: {len(self.samples)}\n\n")
            preview_text.insert('end', "First sample:\n")
            for k, v in list(self.samples[0].items())[:10]:
                preview_text.insert('end', f"  {k}: {v}\n")

        preview_text.config(state='disabled')

        # Buttons
        btn_frame = ttk.Frame(main)
        btn_frame.pack(fill=tk.X, pady=5)
        ttk.Button(btn_frame, text="Apply", command=self._apply).pack(side=tk.RIGHT, padx=2)
        ttk.Button(btn_frame, text="Cancel", command=self.destroy).pack(side=tk.RIGHT, padx=2)

    def _apply(self):
        mapping = {
            'x': self.x_var.get(),
            'y': self.y_var.get(),
            'z': self.z_var.get() if self.z_var.get() else None,
            'error': self.err_var.get() if self.err_var.get() else None
        }
        self.callback(mapping)
        self.destroy()

# ============================================================================
# ADVANCED PEAK FITTER
# ============================================================================

class AdvancedPeakFitter:
    """Advanced multi-peak fitting with various peak shapes and baselines"""

    BASELINE_TYPES = ['none', 'constant', 'linear', 'quadratic', 'cubic']

    def __init__(self):
        self.last_fit = None

    def gaussian(self, x, amp, center, width):
        return amp * np.exp(-(x - center)**2 / (2 * width**2))

    def lorentzian(self, x, amp, center, width):
        return amp * width**2 / ((x - center)**2 + width**2)

    def baseline_func(self, x, baseline_type, params):
        if baseline_type == 'none':
            return np.zeros_like(x)
        elif baseline_type == 'constant':
            return np.ones_like(x) * params[0]
        elif baseline_type == 'linear':
            return params[0] + params[1] * x
        elif baseline_type == 'quadratic':
            return params[0] + params[1] * x + params[2] * x**2
        elif baseline_type == 'cubic':
            return params[0] + params[1] * x + params[2] * x**2 + params[3] * x**3

    def voigt(self, x, amp, center, width, gamma=None):
        """Voigt profile (convolution of Gaussian and Lorentzian)"""
        if gamma is None:
            gamma = width  # Default to same width

        if HAS_SCIPY:
            from scipy.special import voigt_profile
            sigma = width / np.sqrt(2 * np.log(2))  # Convert FWHM to sigma
            return amp * voigt_profile(x - center, sigma, gamma)
        else:
            # Fallback to pseudo-Voigt approximation
            return self.pseudo_voigt(x, amp, center, width, 0.5)

    def pseudo_voigt(self, x, amp, center, width, eta=0.5):
        """Pseudo-Voigt approximation"""
        g = self.gaussian(x, amp, center, width)
        l = self.lorentzian(x, amp, center, width)
        return eta * g + (1 - eta) * l

    def fit_peaks(self, x, y, n_peaks, peak_type='Gaussian', baseline_type='linear'):
        """Fit multiple peaks to data"""
        if not HAS_SCIPY:
            return None

        try:
            # Determine baseline parameters
            baseline_params = {
                'none': 0,
                'constant': 1,
                'linear': 2,
                'quadratic': 3,
                'cubic': 4
            }
            n_baseline = baseline_params.get(baseline_type, 2)

            # Peak function
            if peak_type == 'Gaussian':
                peak_func = self.gaussian
            elif peak_type == 'Lorentzian':
                peak_func = self.lorentzian
            elif peak_type == 'Voigt':
                peak_func = self.voigt
            else:
                peak_func = self.gaussian  # safe default
                print(f"Warning: Unknown peak type '{peak_type}', using Gaussian")

            # Build composite function
            def model(x, *params):
                baseline_p = params[:n_baseline]
                peak_p = params[n_baseline:]

                result = self.baseline_func(x, baseline_type, baseline_p)

                for i in range(n_peaks):
                    amp, center, width = peak_p[i*3:(i+1)*3]
                    result += peak_func(x, amp, center, width)

                return result

            # Initial guesses
            p0 = []

            # Baseline guess
            if baseline_type == 'none':
                pass
            elif baseline_type == 'constant':
                p0.append(np.min(y))
            elif baseline_type == 'linear':
                p0.extend([np.min(y), 0])
            elif baseline_type == 'quadratic':
                p0.extend([np.min(y), 0, 0])
            elif baseline_type == 'cubic':
                p0.extend([np.min(y), 0, 0, 0])

            # Peak guesses
            x_range = x.max() - x.min()
            for i in range(n_peaks):
                center = x.min() + (i + 1) * x_range / (n_peaks + 1)
                amp = (y.max() - y.min()) * 0.8
                width = x_range / (n_peaks * 4)
                p0.extend([amp, center, width])

            # Fit
            popt, pcov = curve_fit(model, x, y, p0=p0, maxfev=10000)

            # Calculate fitted curve
            y_fit = model(x, *popt)

            # Calculate baseline
            baseline_p = popt[:n_baseline]
            y_baseline = self.baseline_func(x, baseline_type, baseline_p)

            # Calculate individual peaks
            individuals = []
            peak_p = popt[n_baseline:]
            for i in range(n_peaks):
                amp, center, width = peak_p[i*3:(i+1)*3]
                individuals.append(peak_func(x, amp, center, width))

            # Statistics
            residuals = y - y_fit
            ss_res = np.sum(residuals**2)
            ss_tot = np.sum((y - np.mean(y))**2)
            r_squared = 1 - (ss_res / ss_tot)

            n = len(y)
            k = len(popt)
            adj_r_squared = 1 - (1 - r_squared) * (n - 1) / (n - k - 1)

            aic = n * np.log(ss_res / n) + 2 * k

            self.last_fit = {
                'fitted': y_fit,
                'baseline': y_baseline,
                'individuals': individuals,
                'params': popt,
                'r_squared': r_squared,
                'adj_r_squared': adj_r_squared,
                'aic': aic,
                'residuals': residuals
            }

            return self.last_fit

        except Exception as e:
            return None

# ============================================================================
# BATCH PROCESSOR (updated to work with geochemical data)
# ============================================================================

class BatchProcessor(tk.Toplevel):
    """Batch plot generation with threading"""

    def __init__(self, parent, plotter):
        super().__init__(parent)
        self.title("Batch Processor")
        self.geometry("600x500")
        self.transient(parent)
        self.plotter = plotter
        self.running = False
        self._thread_lock = threading.Lock()

        self._create_ui()

    def _create_ui(self):
        main = ttk.Frame(self, padding=10)
        main.pack(fill=tk.BOTH, expand=True)

        ttk.Label(main, text="Batch Plot Generation",
                 font=('Arial', 12, 'bold')).pack(pady=5)

        # File selection
        file_frame = ttk.LabelFrame(main, text="Data Files", padding=10)
        file_frame.pack(fill=tk.BOTH, expand=True, pady=5)

        self.file_list = tk.Listbox(file_frame, selectmode=tk.EXTENDED)
        self.file_list.pack(fill=tk.BOTH, expand=True, side=tk.LEFT)

        scroll = ttk.Scrollbar(file_frame, command=self.file_list.yview)
        scroll.pack(fill=tk.Y, side=tk.RIGHT)
        self.file_list.config(yscrollcommand=scroll.set)

        btn_frame = ttk.Frame(file_frame)
        btn_frame.pack(fill=tk.X, pady=5)
        ttk.Button(btn_frame, text="Add Files", command=self.add_files).pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_frame, text="Clear", command=lambda: self.file_list.delete(0, tk.END)).pack(side=tk.LEFT, padx=2)

        # Options
        opt_frame = ttk.LabelFrame(main, text="Options", padding=10)
        opt_frame.pack(fill=tk.X, pady=5)

        ttk.Label(opt_frame, text="Output Format:").grid(row=0, column=0, sticky=tk.W, pady=2)
        self.format_var = tk.StringVar(value='png')
        ttk.Combobox(opt_frame, textvariable=self.format_var,
                    values=['png', 'pdf', 'svg', 'jpg'], state='readonly',
                    width=8).grid(row=0, column=1, padx=5)

        ttk.Label(opt_frame, text="Output Directory:").grid(row=1, column=0, sticky=tk.W, pady=2)
        self.output_dir = tk.StringVar(value=str(Path.home() / "batch_plots"))
        ttk.Entry(opt_frame, textvariable=self.output_dir, width=30).grid(row=1, column=1, padx=5)
        ttk.Button(opt_frame, text="Browse", command=self.select_output).grid(row=1, column=2)

        # Progress
        progress_frame = ttk.Frame(main)
        progress_frame.pack(fill=tk.X, pady=5)
        self.progress = ttk.Progressbar(progress_frame, mode='determinate')
        self.progress.pack(fill=tk.X)

        self.status_label = ttk.Label(progress_frame, text="Ready")
        self.status_label.pack(pady=2)

        # Control buttons
        ctrl_frame = ttk.Frame(main)
        ctrl_frame.pack(fill=tk.X, pady=5)
        self.start_btn = ttk.Button(ctrl_frame, text="Start Batch", command=self.start_batch)
        self.start_btn.pack(side=tk.LEFT, padx=2)
        ttk.Button(ctrl_frame, text="Close", command=self.destroy).pack(side=tk.RIGHT, padx=2)

    def add_files(self):
        files = filedialog.askopenfilenames(
            title="Select Data Files",
            filetypes=[("CSV files", "*.csv"), ("Excel files", "*.xlsx"), ("All files", "*.*")]
        )
        for f in files:
            self.file_list.insert(tk.END, f)

    def select_output(self):
        directory = filedialog.askdirectory(title="Select Output Directory")
        if directory:
            self.output_dir.set(directory)

    def start_batch(self):
        if self.running:
            return

        files = [self.file_list.get(i) for i in range(self.file_list.size())]
        if not files:
            messagebox.showwarning("No Files", "Please add files to process")
            return

        self.running = True
        self.start_btn.config(state='disabled')

        thread = threading.Thread(target=self._process_batch, args=(files,))
        thread.daemon = True
        thread.start()

    def _process_batch(self, files):
        """Process multiple files using current plotter settings"""
        output_dir = Path(self.output_dir.get())
        output_dir.mkdir(parents=True, exist_ok=True)

        # Get current settings
        plot_type = self.plotter.plot_type.get()
        template = self.plotter.template_name.get()
        journal = self.plotter.journal.get()
        dpi = self.plotter.dpi.get()
        column_mapping = self.plotter.column_mapping

        total = len(files)
        successful = 0

        for i, file_path in enumerate(files):
            try:
                self.status_label.config(text=f"Processing {i+1}/{total}: {Path(file_path).name}")
                self.progress['value'] = (i / total) * 100
                self.update_idletasks()

                # Load data
                if file_path.endswith('.csv'):
                    df = pd.read_csv(file_path)
                else:
                    df = pd.read_excel(file_path)

                samples = df.to_dict('records')

                # Create temporary plotter with thread safety
                with self._thread_lock:
                    temp_plotter = UltimatePlotter(None, samples, self.plotter.app)

                    # Copy ALL settings
                    temp_plotter.plot_type.set(plot_type)
                    temp_plotter.template_name.set(template)
                    temp_plotter.journal.set(journal)
                    temp_plotter.dpi.set(dpi)
                    temp_plotter.column_mapping = column_mapping

                    # Copy peak fitting settings
                    if plot_type == "Multi-Peak Fitting":
                        temp_plotter.n_peaks.set(self.plotter.n_peaks.get())
                        temp_plotter.peak_type.set(self.plotter.peak_type.get())
                        temp_plotter.baseline_type.set(self.plotter.baseline_type.get())

                    # Generate figure WITHOUT UI
                    fig = temp_plotter.generate_figure_only()

                if fig:
                    output_file = output_dir / f"{Path(file_path).stem}_plot.{self.format_var.get()}"
                    with self._thread_lock:
                        fig.savefig(output_file, dpi=dpi, bbox_inches='tight')
                        plt.close(fig)
                    successful += 1

            except Exception as e:
                print(f"Error processing {file_path}: {e}")

        self.progress['value'] = 100
        self.status_label.config(text=f"Complete! {successful}/{total} files processed")
        self.running = False
        self.start_btn.config(state='normal')
        messagebox.showinfo("Complete", f"Batch complete!\n{successful}/{total} files saved")

# ============================================================================
# DIGITIZER TOOL
# ============================================================================

class DigitizerTool(tk.Toplevel):
    """Image digitizer for extracting data from plots"""

    def __init__(self, parent):
        super().__init__(parent)
        self.title("Plot Digitizer")
        self.geometry("800x600")
        self.transient(parent)

        self.image = None
        self.photo = None
        self.points = []
        self.calibration = {'x1': None, 'x2': None, 'y1': None, 'y2': None}
        self.mode = 'calibrate_x1'

        self._create_ui()

    def _create_ui(self):
        # Toolbar
        toolbar = ttk.Frame(self)
        toolbar.pack(fill=tk.X, pady=2)

        ttk.Button(toolbar, text="Load Image", command=self.load_image).pack(side=tk.LEFT, padx=2)
        ttk.Button(toolbar, text="Export Data", command=self.export_data).pack(side=tk.LEFT, padx=2)
        ttk.Button(toolbar, text="Clear Points", command=self.clear_points).pack(side=tk.LEFT, padx=2)

        ttk.Label(toolbar, text="Mode:").pack(side=tk.LEFT, padx=(10,2))
        self.mode_var = tk.StringVar(value='calibrate_x1')
        modes = ['calibrate_x1', 'calibrate_x2', 'calibrate_y1', 'calibrate_y2', 'digitize']
        ttk.Combobox(toolbar, textvariable=self.mode_var, values=modes,
                    state='readonly', width=12).pack(side=tk.LEFT)

        # Canvas
        self.canvas = tk.Canvas(self, bg='white', cursor='crosshair')
        self.canvas.pack(fill=tk.BOTH, expand=True)
        self.canvas.bind('<Button-1>', self.on_click)

        # Status
        self.status = ttk.Label(self, text="Load an image to begin")
        self.status.pack(fill=tk.X)

    def load_image(self):
        if not HAS_PIL:
            messagebox.showerror("Error", "PIL not available")
            return

        path = filedialog.askopenfilename(
            title="Select Plot Image",
            filetypes=[("Images", "*.png *.jpg *.jpeg *.gif *.bmp"), ("All files", "*.*")]
        )

        if not path:
            return

        try:
            self.image = Image.open(path)
            # Resize if too large
            max_size = (800, 600)
            self.image.thumbnail(max_size, Image.Resampling.LANCZOS)

            self.photo = ImageTk.PhotoImage(self.image)
            self.canvas.config(width=self.image.width, height=self.image.height)
            self.canvas.create_image(0, 0, anchor=tk.NW, image=self.photo)

            self.status.config(text="Image loaded. Click to set calibration points.")

        except Exception as e:
            messagebox.showerror("Error", f"Failed to load image: {e}")

    def on_click(self, event):
        mode = self.mode_var.get()

        if mode.startswith('calibrate'):
            # Calibration point
            self.canvas.create_oval(event.x-3, event.y-3, event.x+3, event.y+3,
                                fill='red', outline='black')
            self.canvas.create_text(event.x, event.y-10, text=mode, fill='red')

            if mode == 'calibrate_x1':
                self.calibration['x1'] = (event.x, event.y)
                self.status.config(text="X1 set. Switch mode to calibrate_x2")
            elif mode == 'calibrate_x2':
                self.calibration['x2'] = (event.x, event.y)
                self.status.config(text="X2 set. Switch mode to calibrate_y1")
            elif mode == 'calibrate_y1':
                self.calibration['y1'] = (event.x, event.y)
                self.status.config(text="Y1 set. Switch mode to calibrate_y2")
            elif mode == 'calibrate_y2':
                self.calibration['y2'] = (event.x, event.y)
                self.status.config(text="Y2 set. Now enter real values")
                self.ask_calibration_values()

        elif mode == 'digitize':
            # Data point
            self.canvas.create_oval(event.x-2, event.y-2, event.x+2, event.y+2,
                                fill='blue', outline='black')
            self.canvas.create_text(event.x, event.y-5, text=str(len(self.points)+1),
                                fill='blue', font=('Arial', 8))
            self.points.append((event.x, event.y))
            self.status.config(text=f"Points: {len(self.points)}")

    def ask_calibration_values(self):
        """Ask for real-world calibration values"""
        dialog = tk.Toplevel(self)
        dialog.title("Calibration Values")
        dialog.geometry("300x200")
        dialog.transient(self)

        ttk.Label(dialog, text="Enter real-world values:",
                font=('Arial', 10, 'bold')).pack(pady=10)

        frame = ttk.Frame(dialog, padding=10)
        frame.pack(fill=tk.BOTH, expand=True)

        ttk.Label(frame, text="X1 value:").grid(row=0, column=0, pady=2)
        x1_entry = ttk.Entry(frame)
        x1_entry.grid(row=0, column=1, pady=2)
        x1_entry.insert(0, "0")

        ttk.Label(frame, text="X2 value:").grid(row=1, column=0, pady=2)
        x2_entry = ttk.Entry(frame)
        x2_entry.grid(row=1, column=1, pady=2)
        x2_entry.insert(0, "100")

        ttk.Label(frame, text="Y1 value:").grid(row=2, column=0, pady=2)
        y1_entry = ttk.Entry(frame)
        y1_entry.grid(row=2, column=1, pady=2)
        y1_entry.insert(0, "0")

        ttk.Label(frame, text="Y2 value:").grid(row=3, column=0, pady=2)
        y2_entry = ttk.Entry(frame)
        y2_entry.grid(row=3, column=1, pady=2)
        y2_entry.insert(0, "100")

        def save_calibration():
            try:
                self.calibration['x1_val'] = float(x1_entry.get())
                self.calibration['x2_val'] = float(x2_entry.get())
                self.calibration['y1_val'] = float(y1_entry.get())
                self.calibration['y2_val'] = float(y2_entry.get())

                # Calculate scale factors
                x_pixel_dist = abs(self.calibration['x2'][0] - self.calibration['x1'][0])
                y_pixel_dist = abs(self.calibration['y2'][1] - self.calibration['y1'][1])

                if x_pixel_dist > 0:
                    self.calibration['x_scale'] = (self.calibration['x2_val'] - self.calibration['x1_val']) / x_pixel_dist
                if y_pixel_dist > 0:
                    self.calibration['y_scale'] = (self.calibration['y2_val'] - self.calibration['y1_val']) / y_pixel_dist

                self.status.config(text="Calibration complete! Switch to digitize mode")
                dialog.destroy()
            except:
                messagebox.showerror("Error", "Enter valid numbers")

        ttk.Button(dialog, text="Apply", command=save_calibration).pack(pady=10)

    def clear_points(self):
        self.points = []
        self.canvas.delete('all')
        if self.photo:
            self.canvas.create_image(0, 0, anchor=tk.NW, image=self.photo)
        self.status.config(text="Points cleared")

    def export_data(self):
        """Export digitized points with real coordinates"""
        if not self.points:
            messagebox.showwarning("No Data", "No points digitized")
            return

        # Check if calibration is complete
        if 'x_scale' not in self.calibration or 'y_scale' not in self.calibration:
            messagebox.showwarning("No Calibration",
                                "Please calibrate first:\n1. Set 4 calibration points\n2. Enter real values")
            return

        path = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")]
        )

        if path:
            try:
                ox, oy = self.calibration['x1']  # origin point

                with open(path, 'w', newline='') as f:
                    writer = csv.writer(f)
                    writer.writerow(['X_data', 'Y_data'])

                    for px, py in self.points:
                        # Convert pixel to data coordinates
                        data_x = (px - ox) * self.calibration['x_scale']
                        data_y = (oy - py) * self.calibration['y_scale']  # Flip Y axis
                        writer.writerow([f"{data_x:.4f}", f"{data_y:.4f}"])

                messagebox.showinfo("Success", f"Exported {len(self.points)} points with real coordinates")
                self.status.config(text=f"Exported {len(self.points)} points")

            except Exception as e:
                messagebox.showerror("Error", f"Export failed: {e}")

# ============================================================================
# PROPERTY EDITOR
# ============================================================================

class PropertyEditor(tk.Toplevel):
    """Floating property editor for plot objects"""

    def __init__(self, parent, callback):
        super().__init__(parent)
        self.title("Object Properties")
        self.geometry("350x500")
        self.transient(parent)
        self.callback = callback
        self.current_obj = None
        self.current_type = None
        self.current_color = 'black'

        self._create_ui()

    def _create_ui(self):
        main = ttk.Frame(self, padding=5)
        main.pack(fill=tk.BOTH, expand=True)

        self.type_label = ttk.Label(main, text="No object selected",
                                    font=('Arial', 10, 'bold'))
        self.type_label.pack(fill=tk.X, pady=2)

        ttk.Separator(main).pack(fill=tk.X, pady=5)

        self.notebook = ttk.Notebook(main)
        self.notebook.pack(fill=tk.BOTH, expand=True)

        # Appearance tab
        self.appearance_tab = ttk.Frame(self.notebook)
        self.notebook.add(self.appearance_tab, text="Appearance")
        self._create_appearance_tab()

        # Line tab
        self.line_tab = ttk.Frame(self.notebook)
        self.notebook.add(self.line_tab, text="Line")
        self._create_line_tab()

        # Marker tab
        self.marker_tab = ttk.Frame(self.notebook)
        self.notebook.add(self.marker_tab, text="Marker")
        self._create_marker_tab()

        # Text tab
        self.text_tab = ttk.Frame(self.notebook)
        self.notebook.add(self.text_tab, text="Text")
        self._create_text_tab()

        ttk.Button(main, text="Apply Changes", command=self._apply_changes).pack(pady=5)

    def _create_appearance_tab(self):
        color_frame = ttk.Frame(self.appearance_tab)
        color_frame.pack(fill=tk.X, pady=2)
        ttk.Label(color_frame, text="Color:").pack(side=tk.LEFT)
        self.color_btn = ttk.Button(color_frame, text="Pick Color",
                                    command=self._pick_color)
        self.color_btn.pack(side=tk.LEFT, padx=5)
        self.color_preview = tk.Canvas(color_frame, width=20, height=20, bg='black')
        self.color_preview.pack(side=tk.LEFT)

        alpha_frame = ttk.Frame(self.appearance_tab)
        alpha_frame.pack(fill=tk.X, pady=2)
        ttk.Label(alpha_frame, text="Opacity:").pack(side=tk.LEFT)
        self.alpha_var = tk.DoubleVar(value=1.0)
        ttk.Scale(alpha_frame, from_=0.0, to=1.0, variable=self.alpha_var,
                 orient=tk.HORIZONTAL).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)

        zorder_frame = ttk.Frame(self.appearance_tab)
        zorder_frame.pack(fill=tk.X, pady=2)
        ttk.Label(zorder_frame, text="Z-order:").pack(side=tk.LEFT)
        self.zorder_var = tk.IntVar(value=1)
        ttk.Spinbox(zorder_frame, from_=1, to=100, textvariable=self.zorder_var,
                   width=5).pack(side=tk.LEFT)

    def _create_line_tab(self):
        style_frame = ttk.Frame(self.line_tab)
        style_frame.pack(fill=tk.X, pady=2)
        ttk.Label(style_frame, text="Style:").pack(side=tk.LEFT)
        self.line_style_var = tk.StringVar(value='-')
        ttk.Combobox(style_frame, textvariable=self.line_style_var,
                    values=['-', '--', '-.', ':', 'None'], width=5).pack(side=tk.LEFT, padx=5)

        width_frame = ttk.Frame(self.line_tab)
        width_frame.pack(fill=tk.X, pady=2)
        ttk.Label(width_frame, text="Width:").pack(side=tk.LEFT)
        self.line_width_var = tk.DoubleVar(value=1.0)
        ttk.Spinbox(width_frame, from_=0.1, to=10.0, increment=0.1,
                textvariable=self.line_width_var, width=5).pack(side=tk.LEFT)

    def _create_marker_tab(self):
        style_frame = ttk.Frame(self.marker_tab)
        style_frame.pack(fill=tk.X, pady=2)
        ttk.Label(style_frame, text="Style:").pack(side=tk.LEFT)
        self.marker_style_var = tk.StringVar(value='o')
        ttk.Combobox(style_frame, textvariable=self.marker_style_var,
                    values=['o', 's', '^', 'D', 'v', '<', '>', 'p', '*', 'x', '+'],
                    width=5).pack(side=tk.LEFT, padx=5)

        size_frame = ttk.Frame(self.marker_tab)
        size_frame.pack(fill=tk.X, pady=2)
        ttk.Label(size_frame, text="Size:").pack(side=tk.LEFT)
        self.marker_size_var = tk.DoubleVar(value=6.0)
        ttk.Spinbox(size_frame, from_=1, to=20, textvariable=self.marker_size_var,
                width=5).pack(side=tk.LEFT)

    def _create_text_tab(self):
        size_frame = ttk.Frame(self.text_tab)
        size_frame.pack(fill=tk.X, pady=2)
        ttk.Label(size_frame, text="Size:").pack(side=tk.LEFT)
        self.font_size_var = tk.IntVar(value=10)
        ttk.Spinbox(size_frame, from_=6, to=24, textvariable=self.font_size_var,
                   width=5).pack(side=tk.LEFT)

        weight_frame = ttk.Frame(self.text_tab)
        weight_frame.pack(fill=tk.X, pady=2)
        ttk.Label(weight_frame, text="Weight:").pack(side=tk.LEFT)
        self.font_weight_var = tk.StringVar(value='normal')
        ttk.Combobox(weight_frame, textvariable=self.font_weight_var,
                    values=['normal', 'bold'], width=8).pack(side=tk.LEFT)

        rot_frame = ttk.Frame(self.text_tab)
        rot_frame.pack(fill=tk.X, pady=2)
        ttk.Label(rot_frame, text="Rotation:").pack(side=tk.LEFT)
        self.text_rotation_var = tk.IntVar(value=0)
        ttk.Spinbox(rot_frame, from_=-90, to=90, textvariable=self.text_rotation_var,
                   width=5).pack(side=tk.LEFT)

    def _pick_color(self):
        color = colorchooser.askcolor(initialcolor=self.current_color)[1]
        if color:
            self.current_color = color
            self.color_preview.config(bg=color)

    def set_object(self, obj, obj_type):
        self.current_obj = obj
        self.current_type = obj_type
        self.type_label.config(text=f"Selected: {obj_type}")

        if hasattr(obj, 'get_color'):
            self.current_color = obj.get_color()
        elif hasattr(obj, 'get_edgecolor'):
            self.current_color = obj.get_edgecolor()
        else:
            self.current_color = 'black'
        self.color_preview.config(bg=self.current_color)

    def _apply_changes(self):
        if self.current_obj is None:
            return

        if hasattr(self.current_obj, 'set_color'):
            self.current_obj.set_color(self.current_color)
        if hasattr(self.current_obj, 'set_alpha'):
            self.current_obj.set_alpha(self.alpha_var.get())
        if hasattr(self.current_obj, 'set_zorder'):
            self.current_obj.set_zorder(self.zorder_var.get())

        self.callback()

# ============================================================================
# MAIN PLOTTER CLASS - MERGED WITH ALL NEW FEATURES
# ============================================================================

class UltimatePlotter:
    """Professional scientific plotter with IUGS-IMA geochemical standards"""

    def __init__(self, frame, samples, app):
        self.frame = frame
        self.samples = samples
        self.app = app
        self.fig = None
        self.canvas = None
        self.toolbar = None
        self.property_editor = None
        self.edit_mode = False
        self.fitter = AdvancedPeakFitter()
        self.column_mapping = None
        self.batch_processor = None
        self.digitizer = None
        self.data_viewer = None

        # Geochemical data manager
        self.geo_manager = GeochemicalDataManager(app)
        self.geo_manager.refresh_from_main()

        # UI elements - initialize as None first
        self.extra_frame = None
        self.plot_frame = None
        self.status = None
        self.template_combo = None
        self.plot_combo = None
        self.journal_combo = None
        self.dpi_spin = None
        self.edit_btn = None
        self.main = None

        # Prevent regeneration loops
        self._is_generating = False
        self._settings_locked = False
        self._first_load = True

        # Template manager
        self.tm = TemplateManager(app)

        # Initialize UI Variables FIRST with proper defaults
        self.plot_type = tk.StringVar(value="Multi-Panel Dashboard")
        self.template_name = tk.StringVar()
        self.journal = tk.StringVar(value="None")
        self.normalization = tk.StringVar(value="Chondrite (Sun & McDonough 1989)")
        self.dpi = tk.IntVar(value=300)
        self.n_peaks = tk.IntVar(value=3)
        self.peak_type = tk.StringVar(value="Gaussian")
        self.baseline_type = tk.StringVar(value="linear")
        self.max_samples_var = tk.IntVar(value=8)

        # Expanded plot types including IUGS standards and new diagrams
        self.all_plot_types = [
            "Multi-Panel Dashboard",
            "Spider Diagram",
            "Binary Plot",
            "Ternary Diagram",
            "Multi-Peak Fitting",
            "--- IUGS-IMA Geochemical ---",
            "TAS Diagram (IUGS)",
            "AFM Diagram (Irvine)",
            "REE Spider (Chondrite)",
            "Multi-Element Spider (N-MORB)",
            "Pearce Nb-Y",
            "Pearce Ta-Yb",
            "Pearce Rb-Y+Nb",
            "Whalen A-type",
            "Harker Diagram",
            "--- Advanced Diagrams ---",
            "Meschede Zr/Y-Nb/Y",
            "Shervais V-Ti",
            "3D Ternary (REE)",
            "CIPW Norm Bars"
        ]

        # Set default template if available
        templates = self.tm.get_template_names()
        if templates:
            self.template_name.set(templates[0])

    def create_ui(self):
        """Create the plotter interface with geochemical tools"""
        # Clear frame completely
        for widget in self.frame.winfo_children():
            widget.destroy()

        # Main container
        self.main = ttk.Frame(self.frame)
        self.main.pack(fill=tk.BOTH, expand=True)

        # ===== TOOLBAR - CREATED FIRST =====
        toolbar = ttk.Frame(self.main)
        toolbar.pack(fill=tk.X, pady=2)

        # Plot type
        ttk.Label(toolbar, text="Plot:").pack(side=tk.LEFT)
        self.plot_combo = ttk.Combobox(toolbar, textvariable=self.plot_type,
                    values=self.all_plot_types,
                    state='readonly', width=22)
        self.plot_combo.pack(side=tk.LEFT, padx=2)
        self.plot_combo.bind('<<ComboboxSelected>>', self._on_plot_type_selected)

        # Template selector
        ttk.Label(toolbar, text="Template:").pack(side=tk.LEFT, padx=(10,2))
        self.template_combo = ttk.Combobox(toolbar, textvariable=self.template_name,
                                        values=self.tm.get_template_names(),
                                        state='readonly', width=22)
        self.template_combo.pack(side=tk.LEFT, padx=2)
        self.template_combo.bind('<<ComboboxSelected>>', self._on_template_selected)

        # Template import button
        ttk.Button(toolbar, text="📂 Import",
                  command=self.import_template).pack(side=tk.LEFT, padx=2)
        ttk.Button(toolbar, text="💾 Save",
                  command=self.save_current_as_template).pack(side=tk.LEFT, padx=2)

        # Advanced tools menu
        tools_btn = ttk.Menubutton(toolbar, text="🔧 Tools")
        tools_btn.pack(side=tk.LEFT, padx=5)

        tools_menu = tk.Menu(tools_btn, tearoff=0)
        tools_btn.config(menu=tools_menu)
        tools_menu.add_command(label="🧪 Geochemical Mapping",
                              command=self.open_geochemical_mapping)
        tools_menu.add_command(label="📊 View Indices",
                              command=self.open_data_viewer)
        tools_menu.add_separator()
        tools_menu.add_command(label="📊 Column Selector", command=self.open_column_selector)
        tools_menu.add_command(label="🔄 Batch Processor", command=self.open_batch_processor)
        tools_menu.add_command(label="📐 Digitizer", command=self.open_digitizer)
        tools_menu.add_separator()
        tools_menu.add_command(label="📈 Peak Fitting Options", command=self.show_peak_options)
        tools_menu.add_command(label="📋 Export Settings", command=self.export_settings)
        tools_menu.add_command(label="📂 Import Settings", command=self.import_settings)

        # Journal selector
        ttk.Label(toolbar, text="Journal:").pack(side=tk.LEFT, padx=(10,2))
        self.journal_combo = ttk.Combobox(toolbar, textvariable=self.journal,
                    values=list(JOURNAL_SIZES.keys()),
                    state='readonly', width=15)
        self.journal_combo.pack(side=tk.LEFT, padx=2)
        self.journal_combo.bind('<<ComboboxSelected>>', lambda e: self.generate_plot())

        # Normalization selector
        ttk.Label(toolbar, text="Norm:").pack(side=tk.LEFT, padx=(10,2))
        self.norm_combo = ttk.Combobox(toolbar, textvariable=self.normalization,
                    values=list(REE_NORMALIZATION.keys()),
                    state='readonly', width=18)
        self.norm_combo.pack(side=tk.LEFT, padx=2)
        self.norm_combo.bind('<<ComboboxSelected>>', lambda e: self.generate_plot())

        # DPI selector
        ttk.Label(toolbar, text="DPI:").pack(side=tk.LEFT, padx=(10,2))
        self.dpi_spin = ttk.Spinbox(toolbar, from_=72, to=1200, textvariable=self.dpi,
                   width=5)
        self.dpi_spin.pack(side=tk.LEFT)
        self.dpi_spin.bind('<Return>', lambda e: self.generate_plot())

        # Edit mode toggle
        self.edit_btn = ttk.Checkbutton(toolbar, text="✎ Edit",
                                        command=self.toggle_edit_mode)
        self.edit_btn.pack(side=tk.LEFT, padx=10)

        # Generate button
        ttk.Button(toolbar, text="🔄 Generate",
                  command=self.generate_plot).pack(side=tk.RIGHT, padx=2)
        ttk.Button(toolbar, text="💾 Export",
                  command=self.export_figure).pack(side=tk.RIGHT, padx=2)

        # ===== EXTRA CONTROLS FRAME =====
        self.extra_frame = ttk.Frame(self.main)
        self.extra_frame.pack(fill=tk.X, pady=2)

        # ===== PLOT AREA =====
        self.plot_frame = ttk.Frame(self.main, relief=tk.SUNKEN, borderwidth=1)
        self.plot_frame.pack(fill=tk.BOTH, expand=True)

        # ===== STATUS BAR =====
        status_frame = ttk.Frame(self.main, relief=tk.SUNKEN)
        status_frame.pack(fill=tk.X, side=tk.BOTTOM)
        self.status = ttk.Label(status_frame, text="Ready - Use Geochemical Mapping tool first")
        self.status.pack(side=tk.LEFT, padx=5)

        # Force UI to update immediately
        self.frame.update_idletasks()

        # Update controls
        self.update_controls()

        # Generate initial plot AFTER UI is fully built
        self.frame.after(50, self._initial_generate)

    # ========================================================================
    # GEOCHEMICAL TOOLS
    # ========================================================================

    def open_geochemical_mapping(self):
        """Open geochemical mapping dialog"""
        dialog = GeochemicalMappingDialog(
            self.frame.winfo_toplevel(),
            self.geo_manager,
            self.on_geochemical_mapping_applied
        )
        self.status.config(text="Geochemical mapping opened")

    def on_geochemical_mapping_applied(self, data_manager):
        """Handle geochemical mapping being applied"""
        self.geo_manager = data_manager
        self.status.config(text="✅ Geochemical mapping applied")
        # Refresh samples from manager
        if not self.geo_manager.df.empty:
            self.samples = self.geo_manager.df.to_dict('records')
        self.generate_plot()

    def open_data_viewer(self):
        """Open geochemical indices viewer"""
        if not hasattr(self, 'data_viewer') or not self.data_viewer or not self.data_viewer.winfo_exists():
            self.data_viewer = GeochemicalDataViewer(
                self.frame.winfo_toplevel(),
                self.geo_manager
            )
        else:
            self.data_viewer.lift()
            self.data_viewer._refresh_data()
        self.status.config(text="Data viewer opened")

    # ========================================================================
    # PLOT GENERATION METHODS (with IUGS standards and new diagrams)
    # ========================================================================

    def generate_tas_diagram(self, ax):
        """Generate TAS diagram with IUGS fields"""
        if self.geo_manager.df.empty:
            ax.text(0.5, 0.5, "No geochemical data", ha='center', va='center')
            return

        df = self.geo_manager.df

        # Check for required columns
        if 'SiO2_wt' not in df.columns or 'Alkali' not in df.columns:
            ax.text(0.5, 0.5, "Map major elements first", ha='center', va='center')
            return

        # Plot TAS fields as polygons
        for field_name, field in TAS_FIELDS.items():
            if field['type'] == 'volcanic':  # Only plot volcanic fields
                x1, x2 = field['SiO2']
                y1, y2 = field['alkali']
                polygon = Polygon([(x1, y1), (x2, y1), (x2, y2), (x1, y2)],
                                alpha=0.1, color=field['color'], linewidth=0)
                ax.add_patch(polygon)

                # Add label
                x_center = (x1 + x2) / 2
                y_center = (y1 + y2) / 2
                if y_center < 15:
                    ax.text(x_center, y_center, field_name, fontsize=5,
                           ha='center', va='center', alpha=0.6)

        # Irvine line
        x_line = np.linspace(45, 80, 50)
        y_line = 0.371 * x_line - 14.5
        ax.plot(x_line, y_line, 'k--', linewidth=0.8, label='Irvine', alpha=0.5)

        # Sample data
        ax.scatter(df['SiO2_wt'], df['Alkali'],
                  c='red', s=15, alpha=0.7, edgecolors='black', linewidth=0.2, zorder=5)

        ax.set_xlim(35, 80)
        ax.set_ylim(0, 18)
        ax.set_xlabel('SiO₂ (wt%)', fontsize=7)
        ax.set_ylabel('Na₂O+K₂O (wt%)', fontsize=7)
        ax.grid(True, alpha=0.2)
        ax.tick_params(labelsize=6)

        # Add sample labels if few samples
        if len(df) < 20 and 'Sample_ID' in df.columns:
            for idx, row in df.iterrows():
                ax.annotate(row['Sample_ID'][:4], (row['SiO2_wt'], row['Alkali']),
                           fontsize=4, xytext=(2,2), textcoords='offset points')

    def generate_afm_diagram(self, ax):
        """Generate AFM diagram with tholeiitic/calc-alkaline boundary"""
        if self.geo_manager.df.empty:
            ax.text(0.5, 0.5, "No geochemical data", ha='center', va='center')
            return

        df = self.geo_manager.df

        # Check for required columns
        required = ['Na2O_wt', 'K2O_wt', 'FeO_star_wt', 'MgO_wt']
        if not all(col in df.columns for col in required):
            ax.text(0.5, 0.5, "Map major elements first", ha='center', va='center')
            return

        A = df['Na2O_wt'] + df['K2O_wt']
        F = df['FeO_star_wt']
        M = df['MgO_wt']
        total = A + F + M

        ax.scatter(F/total*100, M/total*100, c='blue', s=15, alpha=0.7,
                  edgecolors='black', linewidth=0.2, zorder=5)

        bx, by = zip(*AFM_BOUNDARY)
        ax.plot(bx, by, 'k--', linewidth=0.8, label='Tholeiitic - Calc-alkaline', alpha=0.5)

        ax.set_xlim(0, 100)
        ax.set_ylim(0, 100)
        ax.set_xlabel('F (FeO*)', fontsize=7)
        ax.set_ylabel('M (MgO)', fontsize=7)
        ax.grid(True, alpha=0.2)
        ax.tick_params(labelsize=6)

    def generate_ree_spider(self, ax):
        """Generate REE spider diagram with chondrite normalization"""
        if self.geo_manager.df.empty:
            ax.text(0.5, 0.5, "No geochemical data", ha='center', va='center')
            return

        df = self.geo_manager.df

        # Check for normalized REE columns
        ree_norm_cols = [f"{r}_N" for r in REE_ORDER if f"{r}_N" in df.columns]
        if not ree_norm_cols:
            ax.text(0.5, 0.5, "Map REE elements first", ha='center', va='center')
            return

        x = np.arange(len(REE_ORDER))
        n = min(self.max_samples_var.get(), len(df))
        colors = plt.cm.rainbow(np.linspace(0, 1, n))

        has_data = False
        for idx in range(n):
            values = []
            for r in REE_ORDER:
                col = f"{r}_N"
                if col in df.columns:
                    val = df[col].iloc[idx]
                    values.append(val if val > 0 else np.nan)
                else:
                    values.append(np.nan)

            if np.sum(~np.isnan(values)) > 5:
                sample_id = df.iloc[idx].get('Sample_ID', f'S{idx}')
                ax.semilogy(x, values, 'o-', color=colors[idx],
                           markersize=2, linewidth=0.5, alpha=0.7, label=sample_id[:6])
                has_data = True

        if has_data:
            ax.set_xticks(x)
            ax.set_xticklabels(REE_ORDER, rotation=45, fontsize=5)
            ax.set_ylabel('Sample/Chondrite', fontsize=7)
            ax.axhline(y=1, color='gray', linestyle='--', linewidth=0.3, alpha=0.5)
            ax.grid(True, alpha=0.2, which='both')
            ax.tick_params(labelsize=5)
            if n <= 6:
                ax.legend(loc='upper right', fontsize=5, ncol=2)
        else:
            ax.text(0.5, 0.5, "Insufficient REE data", ha='center', va='center')

    def generate_multi_spider(self, ax):
        """Generate multi-element spider with N-MORB normalization"""
        if self.geo_manager.df.empty:
            ax.text(0.5, 0.5, "No geochemical data", ha='center', va='center')
            return

        df = self.geo_manager.df

        # Find available elements with N-MORB normalization
        available = []
        for e in MULTI_ELEMENTS:
            col = f"{e}_N-MORB"
            if col in df.columns and df[col].sum() > 0:
                available.append(e)

        if not available:
            ax.text(0.5, 0.5, "Map trace elements first", ha='center', va='center')
            return

        x = np.arange(len(available))
        n = min(self.max_samples_var.get(), len(df))
        colors = plt.cm.Set2(np.linspace(0, 1, n))

        for idx in range(n):
            values = []
            for e in available:
                col = f"{e}_N-MORB"
                val = df[col].iloc[idx]
                values.append(val if val > 0 else np.nan)

            if np.sum(~np.isnan(values)) > 5:
                sample_id = df.iloc[idx].get('Sample_ID', f'S{idx}')
                ax.semilogy(x, values, 'o-', color=colors[idx],
                           markersize=2, linewidth=0.5, alpha=0.7, label=sample_id[:6])

        ax.set_xticks(x)
        ax.set_xticklabels(available, rotation=90, fontsize=4)
        ax.set_ylabel('Sample/N-MORB', fontsize=7)
        ax.axhline(y=1, color='gray', linestyle='--', linewidth=0.3, alpha=0.5)
        ax.grid(True, alpha=0.2, which='both')
        ax.tick_params(labelsize=5)

    def generate_pearce_nb_y(self, ax):
        """Generate Pearce Nb-Y tectonic discrimination diagram"""
        if self.geo_manager.df.empty:
            ax.text(0.5, 0.5, "No geochemical data", ha='center', va='center')
            return

        df = self.geo_manager.df

        if 'Nb_ppm' in df.columns and 'Y_ppm' in df.columns:
            nb = df['Nb_ppm']
            y = df['Y_ppm']
            mask = (y > 0) & (nb > 0) & (~pd.isna(y)) & (~pd.isna(nb))

            if mask.sum() > 0:
                # Add tectonic fields
                ax.axvspan(0, 65, 0, 1, alpha=0.15, color='#87CEEB', label='VAG+COLG')
                ax.axvspan(65, 1000, 0, 1, alpha=0.15, color='#FFB6C1', label='WPG')

                ax.scatter(y[mask], nb[mask], c='red', s=15, alpha=0.7,
                          edgecolors='black', linewidth=0.2, zorder=5)

                ax.set_xscale('log')
                ax.set_yscale('log')
                ax.set_xlabel('Y (ppm)', fontsize=7)
                ax.set_ylabel('Nb (ppm)', fontsize=7)
                ax.set_xlim(0.5, 200)
                ax.set_ylim(0.1, 1000)
                ax.grid(True, alpha=0.2, which='both')
                ax.tick_params(labelsize=6)
                ax.legend(loc='lower right', fontsize=5)

                # Add field labels
                ax.text(10, 0.5, 'VAG+COLG', fontsize=5, alpha=0.5)
                ax.text(100, 100, 'WPG', fontsize=5, alpha=0.5)
        else:
            ax.text(0.5, 0.5, "Map Nb and Y first", ha='center', va='center')

    def generate_pearce_ta_yb(self, ax):
        """Generate Pearce Ta-Yb tectonic discrimination diagram"""
        if self.geo_manager.df.empty:
            ax.text(0.5, 0.5, "No geochemical data", ha='center', va='center')
            return

        df = self.geo_manager.df

        if 'Ta_ppm' in df.columns and 'Yb_ppm' in df.columns:
            ta = df['Ta_ppm']
            yb = df['Yb_ppm']
            mask = (yb > 0) & (ta > 0) & (~pd.isna(yb)) & (~pd.isna(ta))

            if mask.sum() > 0:
                ax.axvspan(0, 2.5, 0, 1, alpha=0.15, color='#87CEEB', label='VAG+COLG')
                ax.axvspan(2.5, 100, 0, 1, alpha=0.15, color='#FFB6C1', label='WPG')

                ax.scatter(yb[mask], ta[mask], c='blue', s=15, alpha=0.7,
                          edgecolors='black', linewidth=0.2, zorder=5)

                ax.set_xscale('log')
                ax.set_yscale('log')
                ax.set_xlabel('Yb (ppm)', fontsize=7)
                ax.set_ylabel('Ta (ppm)', fontsize=7)
                ax.set_xlim(0.1, 50)
                ax.set_ylim(0.01, 10)
                ax.grid(True, alpha=0.2, which='both')
                ax.tick_params(labelsize=6)
                ax.legend(loc='lower right', fontsize=5)
        else:
            ax.text(0.5, 0.5, "Map Ta and Yb first", ha='center', va='center')

    def generate_pearce_rb_y_nb(self, ax):
        """Generate Pearce Rb-Y+Nb tectonic discrimination diagram"""
        if self.geo_manager.df.empty:
            ax.text(0.5, 0.5, "No geochemical data", ha='center', va='center')
            return

        df = self.geo_manager.df

        if all(e in df.columns for e in ['Rb_ppm', 'Y_ppm', 'Nb_ppm']):
            rb = df['Rb_ppm']
            y_nb = df['Y_ppm'] + df['Nb_ppm']
            mask = (y_nb > 0) & (rb > 0) & (~pd.isna(y_nb)) & (~pd.isna(rb))

            if mask.sum() > 0:
                ax.axvspan(0, 55, 0, 550, alpha=0.15, color='#87CEEB', label='VAG')
                ax.axvspan(55, 550, 0, 550, alpha=0.15, color='#F4A460', label='syn-COLG')
                ax.axvspan(550, 2000, 0, 550, alpha=0.15, color='#FFB6C1', label='WPG')

                ax.scatter(y_nb[mask], rb[mask], c='green', s=15, alpha=0.7,
                          edgecolors='black', linewidth=0.2, zorder=5)

                ax.set_xscale('log')
                ax.set_yscale('log')
                ax.set_xlabel('Y+Nb (ppm)', fontsize=7)
                ax.set_ylabel('Rb (ppm)', fontsize=7)
                ax.set_xlim(1, 2000)
                ax.set_ylim(1, 1000)
                ax.grid(True, alpha=0.2, which='both')
                ax.tick_params(labelsize=6)
                ax.legend(loc='lower right', fontsize=5)
        else:
            ax.text(0.5, 0.5, "Map Rb, Y, Nb first", ha='center', va='center')

    def generate_whalen_diagram(self, ax):
        """Generate Whalen A-type granite discrimination diagram"""
        if self.geo_manager.df.empty:
            ax.text(0.5, 0.5, "No geochemical data", ha='center', va='center')
            return

        df = self.geo_manager.df

        if 'Zr+Nb+Ce+Y' in df.columns and 'FeO_MgO' in df.columns:
            z = df['Zr+Nb+Ce+Y']
            f = df['FeO_MgO']
            mask = (z > 0) & (f > 0) & (~pd.isna(z)) & (~pd.isna(f))

            if mask.sum() > 0:
                ax.axvspan(0, 350, 0, 10, alpha=0.15, color='#B0C4DE', label='I&S-type')
                ax.axvspan(350, 2000, 10, 100, alpha=0.15, color='#FFA07A', label='A-type')
                ax.axhline(y=10, color='black', linestyle='--', linewidth=0.5, alpha=0.3)
                ax.axvline(x=350, color='black', linestyle='--', linewidth=0.5, alpha=0.3)

                if 'Granite_Type' in df.columns:
                    colors = np.where(df['Granite_Type'] == 'A-type', '#FFA07A', '#B0C4DE')
                else:
                    colors = ['#B0C4DE'] * len(z)

                ax.scatter(z[mask], f[mask], c=colors[mask], s=15, alpha=0.7,
                          edgecolors='black', linewidth=0.2, zorder=5)

                ax.set_xscale('log')
                ax.set_yscale('log')
                ax.set_xlabel('Zr+Nb+Ce+Y (ppm)', fontsize=7)
                ax.set_ylabel('FeO*/MgO', fontsize=7)
                ax.set_xlim(10, 2000)
                ax.set_ylim(0.1, 100)
                ax.grid(True, alpha=0.2, which='both')
                ax.tick_params(labelsize=6)
                ax.legend(loc='upper left', fontsize=5)
        else:
            ax.text(0.5, 0.5, "Insufficient trace elements", ha='center', va='center')

    def generate_harker_diagram(self, ax):
        """Generate Harker variation diagram (SiO2 vs MgO)"""
        if self.geo_manager.df.empty:
            ax.text(0.5, 0.5, "No geochemical data", ha='center', va='center')
            return

        df = self.geo_manager.df

        if 'SiO2_wt' in df.columns and 'MgO_wt' in df.columns:
            sio2 = df['SiO2_wt']
            mgo = df['MgO_wt']
            mask = ~(sio2.isna() | mgo.isna() | (sio2 == 0))

            if mask.sum() > 0:
                ax.scatter(sio2[mask], mgo[mask], c='green', s=15, alpha=0.7,
                          edgecolors='black', linewidth=0.2, zorder=5)

                if mask.sum() > 1:
                    z = np.polyfit(sio2[mask], mgo[mask], 1)
                    p = np.poly1d(z)
                    x_trend = np.linspace(sio2[mask].min(), sio2[mask].max(), 50)
                    ax.plot(x_trend, p(x_trend), "r--", alpha=0.6, linewidth=0.8)

                ax.set_xlabel('SiO₂ (wt%)', fontsize=7)
                ax.set_ylabel('MgO (wt%)', fontsize=7)
                ax.grid(True, alpha=0.2)
                ax.tick_params(labelsize=6)
        else:
            ax.text(0.5, 0.5, "Map SiO2 and MgO first", ha='center', va='center')

    # ============ NEW DIAGRAM GENERATION METHODS ============

    def generate_meschede_diagram(self, ax):
        """Generate Meschede Zr/Y vs Nb/Y diagram (1986)"""
        if self.geo_manager.df.empty:
            ax.text(0.5, 0.5, "No geochemical data", ha='center', va='center')
            return

        df = self.geo_manager.df

        if all(e in df.columns for e in ['Zr_Y', 'Nb_Y_meschede']):
            zr_y = df['Zr_Y']
            nb_y = df['Nb_Y_meschede']
            mask = (zr_y > 0) & (nb_y > 0) & (~pd.isna(zr_y)) & (~pd.isna(nb_y))

            if mask.sum() > 0:
                # Plot fields
                for field_name, field in MESCHEDE_FIELDS.items():
                    # Create polygon for field
                    if field_name == "WPA":
                        x = [0, 10, 10, 0.6/0.1*10, 0]
                        y = [0.6, 0.6, 2.0, 2.0, 0.6]
                    elif field_name == "WPT":
                        x = [2, 10, 10, 0.6/0.1*2, 2]
                        y = [0.1, 0.1, 0.6, 0.6, 0.1]
                    elif field_name == "VAB":
                        x = [0, 4, 4, 0, 0]
                        y = [0, 0, 0.4, 0.4, 0]
                    elif field_name == "N-MORB":
                        x = [0, 4, 4, 0, 0]
                        y = [0, 0, 0.1, 0.1, 0]
                    elif field_name == "E-MORB":
                        x = [4, 10, 10, 4, 4]
                        y = [0, 0, 0.1, 0.1, 0]

                    polygon = Polygon(list(zip(x, y)), alpha=0.15,
                                    color=field['color'], label=field['name'])
                    ax.add_patch(polygon)

                # Plot data
                ax.scatter(zr_y[mask], nb_y[mask], c='red', s=15, alpha=0.7,
                          edgecolors='black', linewidth=0.2, zorder=5)

                ax.set_xscale('log')
                ax.set_yscale('log')
                ax.set_xlabel('Zr/Y', fontsize=7)
                ax.set_ylabel('Nb/Y', fontsize=7)
                ax.set_xlim(0.1, 20)
                ax.set_ylim(0.01, 5)
                ax.grid(True, alpha=0.2, which='both')
                ax.tick_params(labelsize=6)
                ax.legend(loc='best', fontsize=5)
        else:
            ax.text(0.5, 0.5, "Map Zr, Nb, Y first", ha='center', va='center')

    def generate_shervais_diagram(self, ax):
        """Generate Shervais V-Ti diagram (1982)"""
        if self.geo_manager.df.empty:
            ax.text(0.5, 0.5, "No geochemical data", ha='center', va='center')
            return

        df = self.geo_manager.df

        if all(e in df.columns for e in ['V_ppm', 'Ti_ppm']):
            v = df['V_ppm']
            ti = df['Ti_ppm']
            mask = (v > 0) & (ti > 0) & (~pd.isna(v)) & (~pd.isna(ti))

            if mask.sum() > 0:
                # Plot Ti/V lines
                ti_v_ratios = [10, 20, 50, 100]
                for ratio in ti_v_ratios:
                    x_line = np.linspace(10, 1000, 50)
                    y_line = ratio * x_line
                    ax.plot(x_line, y_line, 'k--', alpha=0.2, linewidth=0.3)
                    ax.text(800, ratio*800, f'Ti/V={ratio}', fontsize=4, alpha=0.5)

                # Plot fields
                for field_name, field in SHERVAIS_FIELDS.items():
                    rect = Rectangle((field['V'][0], field['Ti'][0]),
                                   field['V'][1] - field['V'][0],
                                   field['Ti'][1] - field['Ti'][0],
                                   alpha=0.1, color=field['color'], label=field_name)
                    ax.add_patch(rect)

                # Plot data
                ax.scatter(v[mask], ti[mask], c='blue', s=15, alpha=0.7,
                          edgecolors='black', linewidth=0.2, zorder=5)

                ax.set_xscale('log')
                ax.set_yscale('log')
                ax.set_xlabel('V (ppm)', fontsize=7)
                ax.set_ylabel('Ti (ppm)', fontsize=7)
                ax.set_xlim(10, 1000)
                ax.set_ylim(100, 100000)
                ax.grid(True, alpha=0.2, which='both')
                ax.tick_params(labelsize=6)
                ax.legend(loc='best', fontsize=5)
        else:
            ax.text(0.5, 0.5, "Map V and Ti first", ha='center', va='center')

    def generate_3d_ternary(self, ax):
        """Generate 3D ternary diagram for REE"""
        if self.geo_manager.df.empty:
            ax.text(0.5, 0.5, "No geochemical data", ha='center', va='center')
            return

        df = self.geo_manager.df

        # Use La, Sm, Yb as corners
        if all(e in df.columns for e in ['La_N', 'Sm_N', 'Yb_N']):
            # Get normalized values
            la = df['La_N'].fillna(0).values
            sm = df['Sm_N'].fillna(0).values
            yb = df['Yb_N'].fillna(0).values

            # Normalize to sum = 1 for ternary
            total = la + sm + yb
            mask = total > 0
            la_norm = la[mask] / total[mask]
            sm_norm = sm[mask] / total[mask]
            yb_norm = yb[mask] / total[mask]

            # Convert to 3D coordinates
            # Using height as a 4th dimension (e.g., Eu anomaly)
            if 'Eu_Eu*' in df.columns:
                height = df['Eu_Eu*'].fillna(0).values[mask]
            else:
                height = np.ones_like(la_norm)

            # Ternary to 3D Cartesian
            x = 0.5 * (2*sm_norm + yb_norm) / (la_norm + sm_norm + yb_norm)
            y = np.sqrt(3)/2 * yb_norm / (la_norm + sm_norm + yb_norm)
            z = height

            # Create 3D scatter
            ax.scatter(x, y, z, c=z, s=20, alpha=0.7, cmap='viridis')

            # Draw ternary base
            ax.plot([0, 1, 0.5, 0], [0, 0, np.sqrt(3)/2, 0], [0,0,0,0], 'k-', alpha=0.3)

            ax.set_xlabel('La', fontsize=6)
            ax.set_ylabel('Sm', fontsize=6)
            ax.set_zlabel('Eu/Eu*', fontsize=6)
            ax.set_title('3D REE Ternary', fontsize=8)
            ax.tick_params(labelsize=5)
        else:
            ax.text(0.5, 0.5, "Map La, Sm, Yb first", ha='center', va='center')

    def generate_cipw_bars(self, ax):
        """Generate CIPW norm bar chart"""
        if self.geo_manager.df.empty:
            ax.text(0.5, 0.5, "No geochemical data", ha='center', va='center')
            return

        df = self.geo_manager.df

        # Check for CIPW columns
        cipw_cols = [c for c in df.columns if c.startswith('CIPW_')]
        if not cipw_cols:
            ax.text(0.5, 0.5, "Calculate CIPW norms first", ha='center', va='center')
            return

        # Take first 5 samples
        n_samples = min(5, len(df))
        x = np.arange(len(cipw_cols))
        width = 0.15

        for i in range(n_samples):
            values = [df[col].iloc[i] for col in cipw_cols]
            ax.bar(x + i*width, values, width, label=f'Sample {i+1}', alpha=0.7)

        ax.set_xlabel('Mineral', fontsize=7)
        ax.set_ylabel('Normative %', fontsize=7)
        ax.set_xticks(x + width * (n_samples-1)/2)
        ax.set_xticklabels([c.replace('CIPW_', '') for c in cipw_cols], rotation=45, fontsize=5)
        ax.legend(fontsize=5)
        ax.set_title('CIPW Normative Minerals', fontsize=8)
        ax.grid(True, alpha=0.2, axis='y')

    # ========================================================================
    # ORIGINAL PLOT GENERATION METHODS
    # ========================================================================

    def export_figure(self):
        """Export figure with user-specified DPI"""
        if not hasattr(self, 'fig') or self.fig is None:
            messagebox.showwarning("No Figure", "Generate a plot first")
            return

        filename = filedialog.asksaveasfilename(
            defaultextension=".png",
            filetypes=[
                ("PNG", "*.png"),
                ("PDF", "*.pdf"),
                ("SVG", "*.svg"),
                ("JPEG", "*.jpg"),
                ("TIFF", "*.tiff")
            ]
        )

        if filename:
            try:
                self.fig.savefig(filename, dpi=self.dpi.get(), bbox_inches='tight')
                self.status.config(text=f"✅ Exported to: {Path(filename).name}")
            except Exception as e:
                messagebox.showerror("Error", f"Failed to export: {e}")

    def save_current_as_template(self):
        """Save current axis styling as a template"""
        from tkinter import simpledialog

        name = simpledialog.askstring("Template Name",
                                    "Enter name for this style:",
                                    parent=self.frame.winfo_toplevel())
        if not name:
            return

        # Create template from current axis if available
        if not hasattr(self, 'fig') or not self.fig.axes:
            messagebox.showwarning("No Plot", "Generate a plot first")
            return

        ax = self.fig.axes[0]  # Use first axis

        # Detect current settings
        template = {
            "name": name,
            "description": f"User-saved template from {datetime.datetime.now().strftime('%Y-%m-%d')}",
            "axes": {
                "direction": ax.xaxis._major_tick_kw.get('direction', 'in'),
                "mirror": True,  # Assume mirrored
                "spine_width": ax.spines['bottom'].get_linewidth(),
                "spine_color": '#000000',  # Default black
                "major_tick_len": ax.xaxis._major_tick_kw.get('length', 5)
            },
            "grid": {
                "enabled": ax.xaxis._gridOnMajor,
                "style": '--' if ax.xaxis.get_gridlines() and ax.xaxis.get_gridlines()[0].get_linestyle() == '--' else '-',
                "color": '#cccccc',
                "alpha": 0.3
            },
            "fonts": {
                "family": 'Arial',
                "label_size": ax.xaxis.label.get_size() if ax.xaxis.label else 10,
                "tick_size": ax.xaxis.get_ticklabels()[0].get_size() if ax.xaxis.get_ticklabels() else 9,
                "weight": 'normal'
            }
        }

        # Save to file
        filename = name.replace(' ', '_').replace('(', '').replace(')', '')
        path = self.tm.template_dir / f"{filename}.json"

        try:
            with open(path, 'w', encoding='utf-8') as f:
                json.dump({filename: template}, f, indent=2)

            # Reload templates
            self.tm.load_templates()
            self.template_combo['values'] = self.tm.get_template_names()
            self.template_name.set(name)

            messagebox.showinfo("Success", f"Template '{name}' saved!\n{path}")

        except Exception as e:
            messagebox.showerror("Error", f"Failed to save template: {e}")

    def _initial_generate(self):
        """Generate initial plot - separate method to prevent double-calls"""
        if self._first_load:
            self._first_load = False
            self.generate_plot()

    def _on_plot_type_selected(self, event=None):
        """Handle plot type selection"""
        if self._is_generating:
            return
        print(f"📊 Plot type selected: {self.plot_type.get()}")
        self.update_controls()
        self.generate_plot()

    def _on_template_selected(self, event=None):
        """Handle template selection"""
        if self._is_generating:
            return
        print(f"📋 Template selected: {self.template_name.get()}")
        self.generate_plot()

    def update_controls(self):
        """Update extra controls based on plot type"""
        # Safety check - if extra_frame doesn't exist yet, return
        if not hasattr(self, 'extra_frame') or self.extra_frame is None:
            return

        print(f"🔄 Updating controls for: {self.plot_type.get()}")

        # Clear ONLY the extra frame
        for widget in self.extra_frame.winfo_children():
            widget.destroy()

        # Add plot-specific controls
        if self.plot_type.get() == "Multi-Peak Fitting" and HAS_SCIPY:
            ttk.Label(self.extra_frame, text="Peaks:").pack(side=tk.LEFT, padx=2)
            peaks_spin = ttk.Spinbox(self.extra_frame, from_=1, to=10,
                    textvariable=self.n_peaks, width=3)
            peaks_spin.pack(side=tk.LEFT)
            peaks_spin.bind('<Return>', lambda e: self.generate_plot())

            ttk.Label(self.extra_frame, text="Type:").pack(side=tk.LEFT, padx=(10,2))
            peak_combo = ttk.Combobox(self.extra_frame, textvariable=self.peak_type,
                        values=['Gaussian', 'Lorentzian', 'Voigt'],
                        width=10, state='readonly')
            peak_combo.pack(side=tk.LEFT)
            peak_combo.bind('<<ComboboxSelected>>', lambda e: self.generate_plot())

            ttk.Label(self.extra_frame, text="Baseline:").pack(side=tk.LEFT, padx=(10,2))
            baseline_combo = ttk.Combobox(self.extra_frame, textvariable=self.baseline_type,
                        values=AdvancedPeakFitter.BASELINE_TYPES,
                        width=10, state='readonly')
            baseline_combo.pack(side=tk.LEFT)
            baseline_combo.bind('<<ComboboxSelected>>', lambda e: self.generate_plot())

        # Add REE sample limit control for spider diagrams
        elif self.plot_type.get() in ["REE Spider (Chondrite)", "Multi-Element Spider (N-MORB)"]:
            ttk.Label(self.extra_frame, text="Max Samples:").pack(side=tk.LEFT, padx=2)
            samples_spin = ttk.Spinbox(self.extra_frame, from_=1, to=20,
                                      textvariable=self.max_samples_var, width=3)
            samples_spin.pack(side=tk.LEFT)
            samples_spin.bind('<Return>', lambda e: self.generate_plot())

    def generate_plot(self):
        """Generate the selected plot type - PRESERVES ALL SETTINGS"""
        if not HAS_MPL:
            return

        # Prevent multiple simultaneous generations
        if self._is_generating:
            print("⏭️ Already generating, skipping...")
            return

        # Safety check - if plot_frame doesn't exist yet, return
        if not hasattr(self, 'plot_frame') or self.plot_frame is None:
            return

        self._is_generating = True

        # CRITICAL: Store settings BEFORE anything
        current_plot_type = self.plot_type.get()
        current_template = self.template_name.get()
        current_journal = self.journal.get()
        current_dpi = self.dpi.get()
        current_n_peaks = self.n_peaks.get()
        current_peak_type = self.peak_type.get()
        current_baseline = self.baseline_type.get()
        current_normalization = self.normalization.get()

        # TEMPORARILY DISABLE TEMPLATE RELOADING
        original_load = self.tm.load_templates
        self.tm.load_templates = lambda: None  # No-op during plot generation

        # Check if frame still exists
        try:
            if not self.frame.winfo_exists() or not self.plot_frame.winfo_exists():
                self._is_generating = False
                return
        except:
            self._is_generating = False
            return

        # Clear plot frame
        try:
            for widget in self.plot_frame.winfo_children():
                widget.destroy()
        except:
            pass

        # Refresh geochemical data
        self.geo_manager.refresh_from_main()
        if not self.geo_manager.df.empty:
            self.samples = self.geo_manager.df.to_dict('records')

        # Create figure
        self.create_figure()

        try:
            # Generate based on type
            if current_plot_type == "Spider Diagram":
                ax = self.fig.add_subplot(111)
                if self.template_name.get():
                    ax = self.tm.apply_style(ax, self.template_name.get())
                self.generate_spider()
            elif current_plot_type == "Ternary Diagram":
                ax = self.fig.add_subplot(111)
                if self.template_name.get():
                    ax = self.tm.apply_style(ax, self.template_name.get())
                self.generate_ternary()
            elif current_plot_type == "Binary Plot":
                ax = self.fig.add_subplot(111)
                if self.template_name.get():
                    ax = self.tm.apply_style(ax, self.template_name.get())
                self.generate_binary()
            elif current_plot_type == "Multi-Peak Fitting" and HAS_SCIPY:
                ax = self.fig.add_subplot(111)
                if self.template_name.get():
                    ax = self.tm.apply_style(ax, self.template_name.get())
                self.generate_peak_fitting()
            elif current_plot_type == "TAS Diagram (IUGS)":
                ax = self.fig.add_subplot(111)
                if self.template_name.get():
                    ax = self.tm.apply_style(ax, self.template_name.get())
                self.generate_tas_diagram(ax)
                ax.set_title("TAS Diagram (IUGS)", fontsize=10, fontweight='bold')
            elif current_plot_type == "AFM Diagram (Irvine)":
                ax = self.fig.add_subplot(111)
                if self.template_name.get():
                    ax = self.tm.apply_style(ax, self.template_name.get())
                self.generate_afm_diagram(ax)
                ax.set_title("AFM Diagram", fontsize=10, fontweight='bold')
            elif current_plot_type == "REE Spider (Chondrite)":
                ax = self.fig.add_subplot(111)
                if self.template_name.get():
                    ax = self.tm.apply_style(ax, self.template_name.get())
                self.generate_ree_spider(ax)
                ax.set_title("REE Spider (Chondrite)", fontsize=10, fontweight='bold')
            elif current_plot_type == "Multi-Element Spider (N-MORB)":
                ax = self.fig.add_subplot(111)
                if self.template_name.get():
                    ax = self.tm.apply_style(ax, self.template_name.get())
                self.generate_multi_spider(ax)
                ax.set_title("Multi-Element Spider (N-MORB)", fontsize=10, fontweight='bold')
            elif current_plot_type == "Pearce Nb-Y":
                ax = self.fig.add_subplot(111)
                if self.template_name.get():
                    ax = self.tm.apply_style(ax, self.template_name.get())
                self.generate_pearce_nb_y(ax)
                ax.set_title("Pearce Nb-Y", fontsize=10, fontweight='bold')
            elif current_plot_type == "Pearce Ta-Yb":
                ax = self.fig.add_subplot(111)
                if self.template_name.get():
                    ax = self.tm.apply_style(ax, self.template_name.get())
                self.generate_pearce_ta_yb(ax)
                ax.set_title("Pearce Ta-Yb", fontsize=10, fontweight='bold')
            elif current_plot_type == "Pearce Rb-Y+Nb":
                ax = self.fig.add_subplot(111)
                if self.template_name.get():
                    ax = self.tm.apply_style(ax, self.template_name.get())
                self.generate_pearce_rb_y_nb(ax)
                ax.set_title("Pearce Rb-Y+Nb", fontsize=10, fontweight='bold')
            elif current_plot_type == "Whalen A-type":
                ax = self.fig.add_subplot(111)
                if self.template_name.get():
                    ax = self.tm.apply_style(ax, self.template_name.get())
                self.generate_whalen_diagram(ax)
                ax.set_title("Whalen A-type Discrimination", fontsize=10, fontweight='bold')
            elif current_plot_type == "Harker Diagram":
                ax = self.fig.add_subplot(111)
                if self.template_name.get():
                    ax = self.tm.apply_style(ax, self.template_name.get())
                self.generate_harker_diagram(ax)
                ax.set_title("Harker Diagram (SiO₂ vs MgO)", fontsize=10, fontweight='bold')
            elif current_plot_type == "Meschede Zr/Y-Nb/Y":
                ax = self.fig.add_subplot(111)
                if self.template_name.get():
                    ax = self.tm.apply_style(ax, self.template_name.get())
                self.generate_meschede_diagram(ax)
                ax.set_title("Meschede Zr/Y vs Nb/Y", fontsize=10, fontweight='bold')
            elif current_plot_type == "Shervais V-Ti":
                ax = self.fig.add_subplot(111)
                if self.template_name.get():
                    ax = self.tm.apply_style(ax, self.template_name.get())
                self.generate_shervais_diagram(ax)
                ax.set_title("Shervais V-Ti Diagram", fontsize=10, fontweight='bold')
            elif current_plot_type == "3D Ternary (REE)":
                ax = self.fig.add_subplot(111, projection='3d')
                if self.template_name.get():
                    ax = self.tm.apply_style(ax, self.template_name.get())
                self.generate_3d_ternary(ax)
                ax.set_title("3D REE Ternary", fontsize=10, fontweight='bold')
            elif current_plot_type == "CIPW Norm Bars":
                ax = self.fig.add_subplot(111)
                if self.template_name.get():
                    ax = self.tm.apply_style(ax, self.template_name.get())
                self.generate_cipw_bars(ax)
                ax.set_title("CIPW Normative Minerals", fontsize=10, fontweight='bold')
            else:
                self.generate_multipanel()

            # Apply tight layout
            self.fig.tight_layout()

            # Create canvas
            self.canvas = FigureCanvasTkAgg(self.fig, self.plot_frame)
            self.canvas.draw()
            self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

            # Add toolbar
            toolbar_frame = ttk.Frame(self.plot_frame)
            toolbar_frame.pack(fill=tk.X, before=self.canvas.get_tk_widget())
            toolbar = NavigationToolbar2Tk(self.canvas, toolbar_frame)
            toolbar.update()

            # Update status
            if hasattr(self, 'status') and self.status:
                template_display = current_template or "default"
                self.status.config(text=f"✅ Generated: {current_plot_type} with template: {template_display}")

        except Exception as e:
            print(f"Error generating plot: {e}")
            import traceback
            traceback.print_exc()
            if not isinstance(e, (tk.TclError, AttributeError)):
                messagebox.showerror("Error", f"Failed to generate plot: {e}")
        finally:
            self._is_generating = False

    def generate_figure_only(self):
        """Generate figure without UI - for batch processing"""
        if not HAS_MPL:
            return None

        # Create figure only (no UI)
        self.create_figure()

        # Generate based on type
        plot_type = self.plot_type.get()

        try:
            if plot_type == "Spider Diagram":
                self.generate_spider()
            elif plot_type == "Ternary Diagram":
                self.generate_ternary()
            elif plot_type == "Binary Plot":
                self.generate_binary()
            elif plot_type == "Multi-Peak Fitting" and HAS_SCIPY:
                self.generate_peak_fitting()
            elif plot_type == "TAS Diagram (IUGS)":
                ax = self.fig.add_subplot(111)
                self.generate_tas_diagram(ax)
            elif plot_type == "AFM Diagram (Irvine)":
                ax = self.fig.add_subplot(111)
                self.generate_afm_diagram(ax)
            elif plot_type == "REE Spider (Chondrite)":
                ax = self.fig.add_subplot(111)
                self.generate_ree_spider(ax)
            elif plot_type == "Multi-Element Spider (N-MORB)":
                ax = self.fig.add_subplot(111)
                self.generate_multi_spider(ax)
            elif plot_type == "Pearce Nb-Y":
                ax = self.fig.add_subplot(111)
                self.generate_pearce_nb_y(ax)
            elif plot_type == "Pearce Ta-Yb":
                ax = self.fig.add_subplot(111)
                self.generate_pearce_ta_yb(ax)
            elif plot_type == "Pearce Rb-Y+Nb":
                ax = self.fig.add_subplot(111)
                self.generate_pearce_rb_y_nb(ax)
            elif plot_type == "Whalen A-type":
                ax = self.fig.add_subplot(111)
                self.generate_whalen_diagram(ax)
            elif plot_type == "Harker Diagram":
                ax = self.fig.add_subplot(111)
                self.generate_harker_diagram(ax)
            elif plot_type == "Meschede Zr/Y-Nb/Y":
                ax = self.fig.add_subplot(111)
                self.generate_meschede_diagram(ax)
            elif plot_type == "Shervais V-Ti":
                ax = self.fig.add_subplot(111)
                self.generate_shervais_diagram(ax)
            elif plot_type == "3D Ternary (REE)":
                ax = self.fig.add_subplot(111, projection='3d')
                self.generate_3d_ternary(ax)
            elif plot_type == "CIPW Norm Bars":
                ax = self.fig.add_subplot(111)
                self.generate_cipw_bars(ax)
            else:
                self.generate_multipanel()

            self.fig.tight_layout()
            return self.fig
        except Exception as e:
            print(f"Error in batch: {e}")
            return None

    def create_figure(self):
        """Create figure with journal dimensions - FIXED TEXT SIZE"""
        size = JOURNAL_SIZES.get(self.journal.get(), (8, 6))

        try:
            # Get available space but use fixed DPI for display
            if hasattr(self, 'plot_frame') and self.plot_frame.winfo_exists():
                plot_width = self.plot_frame.winfo_width()
                plot_height = self.plot_frame.winfo_height()

                # Only scale if we have reasonable dimensions
                if plot_width > 100 and plot_height > 100:
                    # Use fixed DPI for screen display (don't scale based on DPI setting)
                    screen_dpi = 100

                    # Calculate maximum figure size that fits
                    max_width = plot_width / screen_dpi
                    max_height = (plot_height - 60) / screen_dpi

                    if max_width > 3 and max_height > 2:  # Only scale if we have enough space
                        # Keep original aspect ratio
                        fig_aspect = size[0] / size[1]

                        # Scale to fit while maintaining aspect ratio
                        if max_width / fig_aspect <= max_height:
                            # Width limited
                            new_width = max_width
                            new_height = new_width / fig_aspect
                        else:
                            # Height limited
                            new_height = max_height
                            new_width = new_height * fig_aspect

                        # Use the calculated size
                        size = (new_width, new_height)

        except Exception as e:
            print(f"⚠️ Error sizing figure: {e}")

        # Create figure with FIXED DPI for display (100 is standard for screen)
        # This prevents the text from scaling with the DPI setting
        self.fig = plt.figure(figsize=size, dpi=100)

        # Store the user's DPI setting for export
        self.export_dpi = self.dpi.get()

        return self.fig

    def add_panel_label(self, ax, label):
        """Add panel label (a, b, c)"""
        ax.text(0.02, 0.98, label, transform=ax.transAxes,
               fontsize=12, fontweight='bold', va='top', ha='left')

    def generate_spider(self):
        """Generate spider diagram (original)"""
        norm_name = self.normalization.get()
        if norm_name not in REE_NORMALIZATION:
            norm_name = "Chondrite (Sun & McDonough 1989)"
        norm = REE_NORMALIZATION[norm_name]

        ax = self.fig.add_subplot(111)
        if self.template_name.get():
            ax = self.tm.apply_style(ax, self.template_name.get())

        # Set up axes
        ax.set_xticks(range(len(REE_ORDER)))
        ax.set_xticklabels(REE_ORDER, rotation=90)
        ax.set_xlim(-0.5, len(REE_ORDER)-0.5)
        ax.set_yscale('log')
        ax.set_ylim(0.1, 1000)

        # Reference line
        ax.axhline(y=1, color='gray', linestyle='--', alpha=0.3, linewidth=0.5)

        ax.set_xlabel("Element")
        ax.set_ylabel("Sample/Chondrite")
        ax.set_title("REE Spider Diagram")

        # Plot samples
        colors = plt.cm.tab10(np.linspace(0, 1, min(10, len(self.samples))))

        for i, sample in enumerate(self.samples[:10]):
            values = []
            valid = True

            for elem in REE_ORDER:
                val = None
                for col in [elem, f"{elem}_ppm", elem.lower()]:
                    if col in sample:
                        try:
                            v = float(sample[col])
                            if v > 0:
                                val = v
                                break
                        except:
                            pass

                if val is None:
                    valid = False
                    break
                values.append(val / norm[elem])

            if valid and values:
                ax.plot(range(len(REE_ORDER)), values,
                       marker='o', linestyle='-', linewidth=1.5,
                       markersize=5, color=colors[i % len(colors)], alpha=0.7,
                       label=sample.get('Sample_ID', f'Sample {i}')[:8],
                       picker=True)

        # Legend
        if len(ax.get_legend_handles_labels()[0]) > 0:
            ax.legend(fontsize=8, loc='best')

    def generate_ternary(self):
        """Generate ternary diagram with column mapping"""
        ax = self.fig.add_subplot(111)
        if self.template_name.get():
            ax = self.tm.apply_style(ax, self.template_name.get())

        # Get mapped columns
        a_col = self.column_mapping.get('x') if self.column_mapping else None
        b_col = self.column_mapping.get('y') if self.column_mapping else None
        c_col = self.column_mapping.get('z') if self.column_mapping else None

        # Draw ternary frame
        ax.plot([0, 1], [0, 0], 'k-', linewidth=2)
        ax.plot([0, 0.5], [0, np.sqrt(3)/2], 'k-', linewidth=2)
        ax.plot([1, 0.5], [0, np.sqrt(3)/2], 'k-', linewidth=2)

        # Labels with column names
        ax.text(0.5, -0.08, f"{b_col or 'B'}",
                ha='center', fontsize=11, fontweight='bold')
        ax.text(-0.08, 0, f"{a_col or 'A'}",
                ha='right', va='center', fontsize=11, fontweight='bold')
        ax.text(1.08, 0, f"{c_col or 'C'}",
                ha='left', va='center', fontsize=11, fontweight='bold')

        # Grid lines
        for i in range(1, 5):
            p = i * 0.2
            ax.plot([p/2, 1-p/2], [p*np.sqrt(3)/2, p*np.sqrt(3)/2],
                'gray', linestyle='--', alpha=0.3, linewidth=0.5)

        # Plot points using mapped columns
        for sample in self.samples:
            try:
                if a_col and b_col and c_col:
                    a = float(sample.get(a_col, 0))
                    b = float(sample.get(b_col, 0))
                    c = float(sample.get(c_col, 0))
                else:
                    # Fallback to first three numeric
                    numeric = [v for k,v in sample.items()
                            if k not in ['Sample_ID', 'Notes'] and isinstance(v, (int, float))]
                    if len(numeric) >= 3:
                        a, b, c = numeric[0], numeric[1], numeric[2]
                    else:
                        continue

                total = a + b + c
                if total > 0:
                    x = b/total + 0.5 * (c/total)
                    y = (np.sqrt(3)/2) * (c/total)
                    ax.scatter(x, y, s=50, alpha=0.7, picker=True)
            except:
                continue

        ax.set_xlim(-0.1, 1.1)
        ax.set_ylim(-0.1, np.sqrt(3)/2 + 0.1)
        ax.set_aspect('equal')
        ax.axis('off')

    def generate_binary(self):
        """Generate binary plot with error bars"""
        ax = self.fig.add_subplot(111)
        if self.template_name.get():
            ax = self.tm.apply_style(ax, self.template_name.get())

        # Get column mapping
        x_col = self.column_mapping.get('x') if self.column_mapping else None
        y_col = self.column_mapping.get('y') if self.column_mapping else None
        err_col = self.column_mapping.get('error') if self.column_mapping else None

        x_vals, y_vals, err_vals = [], [], []

        for sample in self.samples:
            try:
                if x_col and y_col:
                    x = float(sample.get(x_col, 0))
                    y = float(sample.get(y_col, 0))
                    x_vals.append(x)
                    y_vals.append(y)

                    # Get error if available
                    if err_col:
                        try:
                            err = float(sample.get(err_col, 0))
                            err_vals.append(err)
                        except:
                            err_vals.append(0)
                    else:
                        err_vals.append(0)
            except:
                continue

        if x_vals and y_vals:
            x = np.array(x_vals)
            y = np.array(y_vals)
            err = np.array(err_vals)

            # Plot with error bars if any exist
            if np.any(err > 0):
                ax.errorbar(x, y, yerr=err, fmt='o', capsize=3,
                        ecolor='gray', elinewidth=1.2, alpha=0.7,
                        markersize=6, picker=True)
            else:
                ax.scatter(x, y, s=50, alpha=0.7, picker=True)

            # Add regression
            if HAS_SCIPY and len(x) > 2:
                z = np.polyfit(x, y, 1)
                p = np.poly1d(z)
                x_line = np.linspace(min(x), max(x), 100)
                ax.plot(x_line, p(x_line), 'r-', linewidth=2,
                    label=f'R² = {np.corrcoef(x, y)[0,1]**2:.3f}')
                ax.legend()

        ax.set_xlabel(x_col or "X")
        ax.set_ylabel(y_col or "Y")
        ax.set_title("Binary Plot")

    def generate_peak_fitting(self):
        """Generate multi-peak fitting plot with REAL data"""
        ax = self.fig.add_subplot(111)
        if self.template_name.get():
            ax = self.tm.apply_style(ax, self.template_name.get())

        # === REAL DATA FROM COLUMN MAPPING ===
        x = None
        y = None
        x_col = "X"
        y_col = "Intensity"

        if self.column_mapping and self.column_mapping.get('x') and self.column_mapping.get('y'):
            x_col = self.column_mapping['x']
            y_col = self.column_mapping['y']

            # Extract numeric data
            x_vals = []
            y_vals = []
            for s in self.samples:
                try:
                    if x_col in s and y_col in s:
                        x_val = float(s[x_col])
                        y_val = float(s[y_col])
                        x_vals.append(x_val)
                        y_vals.append(y_val)
                except (ValueError, TypeError):
                    continue

            if len(x_vals) > 5:  # Need enough points for fitting
                x = np.array(x_vals)
                y = np.array(y_vals)
                # Sort by x for proper plotting
                sort_idx = np.argsort(x)
                x = x[sort_idx]
                y = y[sort_idx]

        # Fallback to synthetic data if no real data
        if x is None:
            x = np.linspace(0, 10, 200)
            y = np.zeros_like(x)
            centers = [2, 5, 8]
            for i, center in enumerate(centers[:self.n_peaks.get()]):
                amp = 5 - i
                y += amp * np.exp(-(x - center)**2 / 0.5)
            y += np.random.normal(0, 0.2, len(x))
            self.status.config(text="⚠️ Using synthetic data - map X/Y columns first")
        else:
            self.status.config(text=f"✅ Fitting {len(x)} data points")

        # Fit peaks
        result = self.fitter.fit_peaks(x, y, self.n_peaks.get(),
                                    self.peak_type.get(),
                                    self.baseline_type.get())

        ax.scatter(x, y, s=10, alpha=0.5, label='Data', picker=True)

        if result:
            ax.plot(x, result['fitted'], 'r-', linewidth=2, label='Fit')
            ax.plot(x, result['baseline'], 'g--', linewidth=1, label='Baseline')
            for i, indiv in enumerate(result['individuals']):
                ax.plot(x, indiv, '--', alpha=0.5, label=f'Peak {i+1}')

            # Add stats box
            stats_text = (f"R² = {result['r_squared']:.4f}\n"
                        f"Adj R² = {result['adj_r_squared']:.4f}\n"
                        f"AIC = {result['aic']:.1f}")
            ax.text(0.05, 0.95, stats_text, transform=ax.transAxes,
                fontsize=8, verticalalignment='top',
                bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.5))

        ax.set_xlabel(x_col)
        ax.set_ylabel(y_col)
        ax.set_title(f"{self.peak_type.get()} Peak Fitting")
        ax.legend(fontsize=8)

    def generate_multipanel(self):
        """Generate multi-panel figure"""
        gs = GridSpec(2, 2, figure=self.fig, hspace=0.3, wspace=0.3)

        # Panel A
        ax1 = self.fig.add_subplot(gs[0, 0])
        if self.template_name.get():
            ax1 = self.tm.apply_style(ax1, self.template_name.get())
        self.add_panel_label(ax1, 'a')
        ax1.plot([1,2,3,4], [1,4,2,3], 'o-')
        ax1.set_xlabel("X1")
        ax1.set_ylabel("Y1")
        ax1.set_title("Panel A")

        # Panel B
        ax2 = self.fig.add_subplot(gs[0, 1])
        if self.template_name.get():
            ax2 = self.tm.apply_style(ax2, self.template_name.get())
        self.add_panel_label(ax2, 'b')
        ax2.plot([1,2,3,4], [3,2,4,1], 's-')
        ax2.set_xlabel("X2")
        ax2.set_ylabel("Y2")
        ax2.set_title("Panel B")

        # Panel C
        ax3 = self.fig.add_subplot(gs[1, 0])
        if self.template_name.get():
            ax3 = self.tm.apply_style(ax3, self.template_name.get())
        self.add_panel_label(ax3, 'c')
        ax3.plot([1,2,3,4], [2,3,1,4], '^-')
        ax3.set_xlabel("X3")
        ax3.set_ylabel("Y3")
        ax3.set_title("Panel C")

        # Panel D
        ax4 = self.fig.add_subplot(gs[1, 1])
        if self.template_name.get():
            ax4 = self.tm.apply_style(ax4, self.template_name.get())
        self.add_panel_label(ax4, 'd')
        ax4.plot([1,2,3,4], [4,1,3,2], 'd-')
        ax4.set_xlabel("X4")
        ax4.set_ylabel("Y4")
        ax4.set_title("Panel D")

        self.fig.suptitle("Multi-Panel Figure", fontsize=14, fontweight='bold', y=0.98)

    # ========================================================================
    # HELPER METHODS
    # ========================================================================

    def import_template(self):
        """Import a template file"""
        new_template = self.tm.import_template()
        if new_template:
            # Update combobox values
            self.template_combo['values'] = self.tm.get_template_names()
            # Set new template
            self.template_name.set(new_template)
            self.generate_plot()

    def open_column_selector(self):
        """Open column mapping dialog using main app's data (legacy)"""
        # Get current samples from main app if available
        if hasattr(self.app, 'get_current_samples'):
            samples = self.app.get_current_samples()
        elif hasattr(self.app, 'data_manager') and hasattr(self.app.data_manager, 'get_current_data'):
            samples = self.app.data_manager.get_current_data()
        else:
            samples = self.samples  # fallback to passed samples

        if not samples:
            messagebox.showwarning("No Data", "No data loaded in main app")
            return

        ColumnSelector(self.frame.winfo_toplevel(), samples, self.set_column_mapping)
        self.status.config(text="Column selector opened")

    def set_column_mapping(self, mapping):
        """Apply column mapping and regenerate plot"""
        self.column_mapping = mapping
        self.status.config(text=f"Columns mapped: X={mapping['x']}, Y={mapping['y']}" +
                        (f", Error={mapping['error']}" if mapping.get('error') else ""))

        # Force regenerate with new mapping
        self.generate_plot()

    def open_batch_processor(self):
        """Open batch processor"""
        if not hasattr(self, 'batch_processor') or not self.batch_processor or not self.batch_processor.winfo_exists():
            self.batch_processor = BatchProcessor(self.frame.winfo_toplevel(), self)
        else:
            self.batch_processor.lift()
        self.status.config(text="Batch processor opened")

    def open_digitizer(self):
        """Open digitizer tool"""
        if not hasattr(self, 'digitizer') or not self.digitizer or not self.digitizer.winfo_exists():
            self.digitizer = DigitizerTool(self.frame.winfo_toplevel())
        else:
            self.digitizer.lift()
        self.status.config(text="Digitizer opened")

    def show_peak_options(self):
        """Show peak fitting options dialog"""
        dialog = tk.Toplevel(self.frame.winfo_toplevel())
        dialog.title("Peak Fitting Options")
        dialog.geometry("300x200")
        dialog.transient(self.frame.winfo_toplevel())

        ttk.Label(dialog, text="Advanced Peak Fitting Options",
                 font=('Arial', 10, 'bold')).pack(pady=10)

        ttk.Label(dialog, text="Number of peaks:").pack()
        ttk.Spinbox(dialog, from_=1, to=10, textvariable=self.n_peaks,
                   width=5).pack()

        ttk.Label(dialog, text="Peak type:").pack(pady=(10,0))
        ttk.Combobox(dialog, textvariable=self.peak_type,
                    values=['Gaussian', 'Lorentzian'],
                    state='readonly', width=12).pack()

        ttk.Label(dialog, text="Baseline type:").pack(pady=(10,0))
        ttk.Combobox(dialog, textvariable=self.baseline_type,
                    values=AdvancedPeakFitter.BASELINE_TYPES,
                    state='readonly', width=12).pack()

        ttk.Button(dialog, text="Apply", command=lambda: [self.generate_plot(), dialog.destroy()]).pack(pady=10)

    def export_settings(self):
        """Export current settings to JSON"""
        settings = {
            'plot_type': self.plot_type.get(),
            'template': self.template_name.get(),
            'journal': self.journal.get(),
            'dpi': self.dpi.get(),
            'normalization': self.normalization.get(),
            'n_peaks': self.n_peaks.get(),
            'peak_type': self.peak_type.get(),
            'baseline_type': self.baseline_type.get()
        }

        path = filedialog.asksaveasfilename(
            defaultextension=".json",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")]
        )

        if path:
            with open(path, 'w') as f:
                json.dump(settings, f, indent=2)
            messagebox.showinfo("Success", "Settings exported successfully")

    def import_settings(self):
        """Import settings from JSON"""
        path = filedialog.askopenfilename(
            title="Import Settings",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")]
        )

        if not path:
            return

        try:
            with open(path, 'r') as f:
                settings = json.load(f)

            # Apply settings
            if 'plot_type' in settings:
                self.plot_type.set(settings['plot_type'])
            if 'template' in settings:
                self.template_name.set(settings['template'])
            if 'journal' in settings:
                self.journal.set(settings['journal'])
            if 'dpi' in settings:
                self.dpi.set(settings['dpi'])
            if 'normalization' in settings:
                self.normalization.set(settings['normalization'])
            if 'n_peaks' in settings:
                self.n_peaks.set(settings['n_peaks'])
            if 'peak_type' in settings:
                self.peak_type.set(settings['peak_type'])
            if 'baseline_type' in settings:
                self.baseline_type.set(settings['baseline_type'])

            self.update_controls()
            self.generate_plot()
            messagebox.showinfo("Success", "Settings imported successfully")

        except Exception as e:
            messagebox.showerror("Error", f"Failed to import settings: {e}")

    def toggle_edit_mode(self):
        """Toggle interactive editing mode"""
        self.edit_mode = not self.edit_mode

        if self.edit_mode:
            if self.canvas:
                self.canvas.mpl_connect('pick_event', self.on_pick)
                self.status.config(text="Edit mode ON - Click objects to edit")

                if not self.property_editor:
                    self.property_editor = PropertyEditor(self.frame.winfo_toplevel(),
                                                         self.on_property_change)
        else:
            self.status.config(text="Edit mode OFF")

    def on_pick(self, event):
        """Handle object picking in edit mode"""
        if not self.edit_mode or not self.property_editor:
            return

        obj = event.artist
        obj_type = type(obj).__name__

        self.property_editor.set_object(obj, obj_type)
        self.property_editor.lift()

    def on_property_change(self):
        """Handle property changes"""
        if self.canvas:
            self.canvas.draw_idle()


# ============================================================================
# GEOCHEMICAL DATA VIEWER
# ============================================================================

class GeochemicalDataViewer(tk.Toplevel):
    """View calculated geochemical indices"""

    def __init__(self, parent, data_manager):
        super().__init__(parent)
        self.title("Geochemical Indices")
        self.geometry("1000x600")
        self.transient(parent)
        self.data_manager = data_manager

        self._create_ui()
        self._update_table()

    def _create_ui(self):
        main = ttk.Frame(self, padding=5)
        main.pack(fill=tk.BOTH, expand=True)

        # Toolbar
        toolbar = ttk.Frame(main)
        toolbar.pack(fill=tk.X, pady=2)

        ttk.Button(toolbar, text="🔄 Refresh",
                  command=self._refresh_data).pack(side=tk.LEFT, padx=2)
        ttk.Button(toolbar, text="📊 Export",
                  command=self._export_data).pack(side=tk.LEFT, padx=2)

        ttk.Label(toolbar, text="Show:").pack(side=tk.LEFT, padx=(20,2))
        self.view_var = tk.StringVar(value="All Indices")
        view_combo = ttk.Combobox(toolbar, textvariable=self.view_var,
                    values=["All Indices", "Major Elements", "REE Indices",
                           "Trace Elements", "Tectonic Discriminants", "CIPW Norms"],
                    state='readonly', width=15)
        view_combo.pack(side=tk.LEFT)
        view_combo.bind('<<ComboboxSelected>>', lambda e: self._update_table())

        # Treeview with scrollbars
        tree_frame = ttk.Frame(main)
        tree_frame.pack(fill=tk.BOTH, expand=True)

        vsb = ttk.Scrollbar(tree_frame, orient=tk.VERTICAL)
        hsb = ttk.Scrollbar(tree_frame, orient=tk.HORIZONTAL)

        self.tree = ttk.Treeview(tree_frame,
                                 yscrollcommand=vsb.set,
                                 xscrollcommand=hsb.set,
                                 selectmode='extended')

        vsb.config(command=self.tree.yview)
        hsb.config(command=self.tree.xview)

        self.tree.grid(row=0, column=0, sticky=tk.NSEW)
        vsb.grid(row=0, column=1, sticky=tk.NS)
        hsb.grid(row=1, column=0, sticky=tk.EW)

        tree_frame.grid_rowconfigure(0, weight=1)
        tree_frame.grid_columnconfigure(0, weight=1)

        # Status
        self.status = ttk.Label(main, text="", relief=tk.SUNKEN)
        self.status.pack(fill=tk.X, side=tk.BOTTOM)

    def _refresh_data(self):
        """Refresh data from manager"""
        self.data_manager.refresh_from_main()
        self.data_manager.calculate_all_indices(force=True)
        self._update_table()

    def _update_table(self, *args):
        """Update table based on view selection"""
        # Clear existing
        for item in self.tree.get_children():
            self.tree.delete(item)

        if self.data_manager.df.empty:
            self.status.config(text="No data available")
            return

        df = self.data_manager.df

        # Select columns based on view
        view = self.view_var.get()
        if view == "Major Elements":
            cols = [c for c in df.columns if any(m in c for m in
                    ["_wt", "Alkali", "ASI", "Mg#", "MALI"])]
        elif view == "REE Indices":
            cols = [c for c in df.columns if any(r in c for r in
                    REE_ORDER + ["_N", "Eu", "Ce", "LaN"])]
        elif view == "Trace Elements":
            cols = [c for c in df.columns if any(t in c for t in
                    MULTI_ELEMENTS + ["_ppm"]) and "_N" not in c]
        elif view == "Tectonic Discriminants":
            cols = [c for c in df.columns if any(d in c for d in
                    ["Nb_Y", "Ta_Yb", "Rb_Y+Nb", "Granite_Type", "NbY_Tectonic",
                     "Zr_Y", "Nb_Y_meschede", "Ti_V"])]
        elif view == "CIPW Norms":
            cols = [c for c in df.columns if c.startswith("CIPW_")]
        else:  # All Indices
            # Get all calculated indices (exclude original data columns)
            original = self.data_manager.get_column_list()
            cols = [c for c in df.columns if c not in original]

        # Limit to first 20 columns for display
        cols = cols[:20]

        if not cols:
            self.tree["columns"] = []
            self.tree["show"] = "tree"
            self.tree.insert("", tk.END, text="No calculated indices available")
            self.status.config(text="No indices for current view")
            return

        # Configure columns
        self.tree["columns"] = cols
        self.tree["show"] = "headings"

        for col in cols:
            self.tree.heading(col, text=col)
            self.tree.column(col, width=100, anchor=tk.CENTER)

        # Add data rows
        for idx, row in df.head(50).iterrows():
            values = []
            for col in cols:
                val = row.get(col, "")
                if isinstance(val, float):
                    if abs(val) < 0.01 or abs(val) > 1000:
                        values.append(f"{val:.2e}")
                    else:
                        values.append(f"{val:.2f}")
                else:
                    values.append(str(val)[:15])

            self.tree.insert("", tk.END, values=values)

        self.status.config(text=f"Showing {len(cols)} indices for {min(50, len(df))} samples")

    def _export_data(self):
        """Export data to file"""
        if self.data_manager.df.empty:
            messagebox.showwarning("No Data", "No data to export")
            return

        filename = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV", "*.csv"), ("Excel", "*.xlsx")],
            initialfile=f"geochemical_data_{datetime.now().strftime('%Y%m%d')}.csv"
        )

        if filename:
            try:
                if filename.endswith('.csv'):
                    self.data_manager.df.to_csv(filename, index=False)
                else:
                    self.data_manager.df.to_excel(filename, index=False)
                messagebox.showinfo("Export Complete", f"Data exported to:\n{filename}")
            except Exception as e:
                messagebox.showerror("Export Failed", str(e))


# ============================================================================
# PLOTTER FUNCTION
# ============================================================================

def plot_publication(frame, samples):
    """Main entry point - IMMEDIATELY creates the UI"""
    if not HAS_MPL:
        # Error handling
        label = tk.Label(frame, text="❌ matplotlib not installed!\nPlease install: pip install matplotlib scipy pillow pandas openpyxl pyrolite",
                        font=('Arial', 12), fg='red')
        label.pack(expand=True)
        return None

    # Clear the frame
    for widget in frame.winfo_children():
        widget.destroy()

    # Find app reference (more robust)
    app = None
    widget = frame
    while widget:
        if hasattr(widget, 'app'):
            app = widget.app
            break
        if hasattr(widget, 'master'):
            widget = widget.master
        else:
            break

    # If no app found, try to get from parent
    if app is None and hasattr(frame, 'winfo_toplevel'):
        top = frame.winfo_toplevel()
        if hasattr(top, 'app'):
            app = top.app

    # Create and return the plotter UI
    plotter = UltimatePlotter(frame, samples, app)
    plotter.create_ui()
    return plotter

# ============================================================================
# EXPORT
# ============================================================================
# Expose plot types for dynamic plot tab - ALL plot types available
PLOT_TYPES = {
    "Publication Plotter": plot_publication  # Single entry point with ALL features
}
