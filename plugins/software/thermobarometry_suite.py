"""
Thermobarometry Suite v2.0 - Publication-Grade Mineral-Melt & Mineral-Mineral Thermobarometry
==================================================================================================
Formula sources are cited beside each function. Items marked (unchecked) have not
been verified against a source.

CALIBRATIONS IMPLEMENTED:
─────────────────────────────────────────────────────────────────────────────
PYROXENE
  • Brey & Köhler (1990)       Two-pyroxene thermometer             ±50 °C
  • Putirka (2008) Eq. 36      Two-pyroxene thermometer             ±45 °C
  • Putirka (2008) Eq. 33      Cpx-liquid thermometer               ±45 °C
  • Nimis & Taylor (2000)      not implemented (returns no pressure)

FELDSPAR  (no pressure control: 1 kbar assumed and shown in the method name)
  • Putirka (2008) Eq. 23      Plagioclase-liquid thermometer       ±43 °C
  • Waters & Lange (2015)      Plagioclase-liquid hygrometer        ±0.35 wt%
  • Elkins & Grove (1990)      Two-feldspar thermometer (no composition adjustment)

AMPHIBOLE
  • Ridolfi et al. (2010)      Si*-based T; Al-based P              ±22 °C; P ±14-33%
  • Ridolfi & Renzulli (2012)  Eqs. 1a-1e and T                     ±23.5 °C; P ±11.5%
  • Mutch et al. (2016)        Al-in-hornblende barometer
  • Putirka (2016) Eq. 5       Thermometer only (no pressure)       ±30 °C

OLIVINE  (1 kbar assumed for Eq. 22 and Beattie)
  • Putirka (2008) Eq. 4       Ol-liquid Kd test only (no T)
  • Putirka (2008) Eq. 22      Ol-liquid               ±29 °C hydrous, ±45 °C dry
  • Beattie (1993)             Ol-melt thermometer                  ±44 °C

GARNET
  • Holdaway (2000)            Garnet-biotite thermometer (unavailable)
  • Ravna (2000)               Garnet-cpx Fe-Mg thermometer      ±100 °C
  • Holland & Powell (1990)    GASP: not implemented (returns no pressure)
  • Newton & Haselton (1981)   GASP: not implemented (returns no pressure)

FEATURES
  • Monte Carlo uncertainty propagation (100–10,000 iterations)
  • P-T iteration for coupled thermometer-barometer pairs
  • Equilibrium Kd flags (olivine, cpx-liquid, plag-liquid, cpx-opx)
  • All results exported back to main app DataHub
  • Combined P-T diagram with error ellipses
  • Publication-quality figure export (PDF/PNG)

REFERENCES
  Brey & Köhler (1990)          J. Petrol. 31:1353-1378
  Putirka (2008)                Rev. Mineral. Geochem. 69:61-120
  Putirka et al. (2003)         Am. Mineral. 88:1542-1554
  Nimis & Taylor (2000)         Contrib. Mineral. Petrol. 139:541-554
  Waters & Lange (2015)         Am. Mineral. 100:2172-2184
  Elkins & Grove (1990)         Am. Mineral. 75:544-559
  Ridolfi et al. (2010)         Contrib. Mineral. Petrol. 160:45-66
  Ridolfi & Renzulli (2012)     Contrib. Mineral. Petrol. 163:877-895
  Mutch et al. (2016)           Contrib. Mineral. Petrol. 171:85
  Putirka (2016)                Am. Mineral. 101:841-858
  Beattie (1993)                Contrib. Mineral. Petrol. 115:103-111
  Holdaway (2000)               Am. Mineral. 85:881-892
  Ravna (2000)                  J. Metamorph. Geol. 18:211-219
  Holland & Powell (1990)       J. Metamorph. Geol. 8:89-124
  Newton & Haselton (1981)      Adv. Phys. Geochem. 1:131-147
  Leake et al. (1997)           Eur. J. Mineral. 9:623-651
==================================================================================================
"""

PLUGIN_INFO = {
    "category": "software",
    "field": "Petrology & Mineralogy",
    "id": "thermobarometry_suite",
    "name": "Thermobarometry Suite",
    "description": "Publication-grade P-T toolkit: Pyroxene · Feldspar · Amphibole · Olivine · Garnet",
    "icon": "🌡️",
    "version": "2.0.0",
    "requires": ["numpy", "scipy", "matplotlib", "pandas"],
    "author": "Sefy Levy"
}

import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import numpy as np
import pandas as pd
from datetime import datetime
import traceback
from pathlib import Path

try:
    import matplotlib
    matplotlib.use('TkAgg')
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
    from matplotlib.patches import Ellipse
    import matplotlib.gridspec as gridspec
    HAS_MATPLOTLIB = True
except ImportError:
    HAS_MATPLOTLIB = False

try:
    from scipy import stats, optimize
    HAS_SCIPY = True
except ImportError:
    HAS_SCIPY = False

# ─────────────────────────────────────────────────────────────────────────────
R_GAS = 8.314472    # J / (mol·K)
R_CAL = 1.9872      # cal / (mol·K)

MW = {
    'SiO2': 60.0843,  'TiO2': 79.8658,  'Al2O3': 101.9613,
    'Fe2O3': 159.6882,'FeO':  71.8444,   'MnO':   70.9374,
    'MgO':  40.3044,  'CaO':  56.0774,   'Na2O':  61.9789,
    'K2O':  94.1960,  'P2O5': 141.9445,  'Cr2O3': 151.9902,
    'NiO':  74.6928,  'BaO':  153.3394,  'H2O':   18.0153,
    'F':    18.9984,  'Cl':   35.4527,
}


# ============================================================================
#  CATION NORMALISATION
# ============================================================================

def _norm_pyroxene(a):
    """6-oxygen pyroxene normalisation + site assignments."""
    c = {
        'Si':  a.get('SiO2',  0) / MW['SiO2'],
        'Ti':  a.get('TiO2',  0) / MW['TiO2'],
        'Al':  a.get('Al2O3', 0) / MW['Al2O3'] * 2,
        'Fe3': a.get('Fe2O3', 0) / MW['Fe2O3'] * 2,
        'Fe2': a.get('FeO',   0) / MW['FeO'],
        'Mn':  a.get('MnO',   0) / MW['MnO'],
        'Mg':  a.get('MgO',   0) / MW['MgO'],
        'Ca':  a.get('CaO',   0) / MW['CaO'],
        'Na':  a.get('Na2O',  0) / MW['Na2O'] * 2,
        'Cr':  a.get('Cr2O3', 0) / MW['Cr2O3'] * 2,
    }
    ox = (2*c['Si'] + 2*c['Ti'] + 1.5*c['Al'] + 1.5*c['Fe3'] +
          c['Fe2'] + c['Mn'] + c['Mg'] + c['Ca'] + 0.5*c['Na'] + 1.5*c['Cr'])
    if ox > 0:
        f = 6.0 / ox
        c = {k: v*f for k, v in c.items()}
    # T-site Al split
    c['Al_IV'] = max(0.0, 2.0 - c['Si'])
    c['Al_VI'] = max(0.0, c['Al'] - c['Al_IV'])
    # DiHd component (Putirka 2008 Eq.33)
    c['DiHd']  = max(0.0, c['Ca'] + c['Na'] - c['Al_VI'] - 2*c['Fe3'] - c['Cr'] - 2*c['Ti'])
    fe_tot = c['Fe2'] + c['Fe3']
    c['Mg#']   = 100*c['Mg']/(c['Mg']+fe_tot) if (c['Mg']+fe_tot) > 0 else None
    return c


def _norm_feldspar(a):
    """8-oxygen feldspar normalisation."""
    c = {
        'Si': a.get('SiO2',  0) / MW['SiO2'],
        'Al': a.get('Al2O3', 0) / MW['Al2O3'] * 2,
        'Fe': a.get('FeO',   0) / MW['FeO'],
        'Ca': a.get('CaO',   0) / MW['CaO'],
        'Na': a.get('Na2O',  0) / MW['Na2O'] * 2,
        'K':  a.get('K2O',   0) / MW['K2O']  * 2,
    }
    ox = 2*c['Si'] + 1.5*c['Al'] + c['Fe'] + c['Ca'] + 0.5*c['Na'] + 0.5*c['K']
    if ox > 0:
        f = 8.0 / ox
        c = {k: v*f for k, v in c.items()}
    tot = c['Ca'] + c['Na'] + c['K']
    if tot > 0:
        c['An'] = 100 * c['Ca'] / tot
        c['Ab'] = 100 * c['Na'] / tot
        c['Or'] = 100 * c['K']  / tot
    else:
        c['An'] = c['Ab'] = c['Or'] = 0.0
    return c


def _norm_amphibole(a):
    """
    23-oxygen amphibole normalisation with full T/C/B/A site assignment
    per Leake et al. (1997) IMA scheme.
    Also stores 13-CNK re-scaled values (suffix _13) used by Ridolfi et al.
    """
    raw = {
        'Si':  a.get('SiO2',  0) / MW['SiO2'],
        'Ti':  a.get('TiO2',  0) / MW['TiO2'],
        'Al':  a.get('Al2O3', 0) / MW['Al2O3'] * 2,
        'Fe3': a.get('Fe2O3', 0) / MW['Fe2O3'] * 2,
        'Fe2': a.get('FeO',   0) / MW['FeO'],
        'Mn':  a.get('MnO',   0) / MW['MnO'],
        'Mg':  a.get('MgO',   0) / MW['MgO'],
        'Ca':  a.get('CaO',   0) / MW['CaO'],
        'Na':  a.get('Na2O',  0) / MW['Na2O'] * 2,
        'K':   a.get('K2O',   0) / MW['K2O']  * 2,
        'Cr':  a.get('Cr2O3', 0) / MW['Cr2O3'] * 2,
    }
    # If no Fe2O3 given, keep all Fe as Fe2+
    if a.get('Fe2O3', 0) == 0:
        raw['Fe2'] = a.get('FeO', 0) / MW['FeO']
        raw['Fe3'] = 0.0

    ox = (2*raw['Si'] + 2*raw['Ti'] + 1.5*raw['Al'] + 1.5*raw['Fe3'] +
          raw['Fe2'] + raw['Mn'] + raw['Mg'] + raw['Ca'] +
          0.5*raw['Na'] + 0.5*raw['K'] + 1.5*raw['Cr'])
    if ox <= 0:
        return {k: 0.0 for k in ['Si_T','Al_IV','Al_VI','Ti','Fe3','Fe2','Mg','Ca',
                                   'Na','K','Cr','Mn','Ca_B','Na_B','Na_A','K_A',
                                   'Mg_C','Fe2_C','Mn_C','Al','Mg#',
                                   'Si_T_13','Al_IV_13','Al_VI_13','Ti_13',
                                   'Ca_B_13','Na_A_13','K_A_13','Mg_C_13']}

    f23 = 23.0 / ox
    c   = {k: v * f23 for k, v in raw.items()}

    # --- T site (max 8 cations) ---
    c['Si_T']  = min(c['Si'], 8.0)
    c['Al_IV'] = min(c['Al'], max(0.0, 8.0 - c['Si_T']))
    c['Al_VI'] = max(0.0, c['Al'] - c['Al_IV'])

    # --- C site (max 5): Al_VI, Ti, Cr, Fe3, Mg, Fe2, Mn ---
    c_rem = 5.0 - (c['Al_VI'] + c['Ti'] + c['Cr'] + c['Fe3'])
    c['Mg_C']  = min(c['Mg'],  max(0.0, c_rem));        c_rem -= c['Mg_C']
    c['Fe2_C'] = min(c['Fe2'], max(0.0, c_rem));        c_rem -= c['Fe2_C']
    c['Mn_C']  = min(c['Mn'],  max(0.0, c_rem))

    Mg_r  = c['Mg']  - c['Mg_C']
    Fe2_r = c['Fe2'] - c['Fe2_C']
    Mn_r  = c['Mn']  - c['Mn_C']

    # --- B site (max 2) ---
    b = 0.0
    c['Fe2_B'] = min(Fe2_r, max(0.0, 2.0-b)); b += c['Fe2_B']
    c['Mn_B']  = min(Mn_r,  max(0.0, 2.0-b)); b += c['Mn_B']
    c['Mg_B']  = min(Mg_r,  max(0.0, 2.0-b)); b += c['Mg_B']
    c['Ca_B']  = min(c['Ca'],max(0.0, 2.0-b)); b += c['Ca_B']
    c['Na_B']  = min(c['Na'],max(0.0, 2.0-b))

    # --- A site ---
    c['Na_A'] = max(0.0, c['Na'] - c['Na_B'])
    c['K_A']  = c['K']

    # --- 13-CNK rescale ---
    sum_cnk = (c['Si_T'] + c['Al_IV'] + c['Al_VI'] + c['Ti'] + c['Cr'] +
               c['Fe3'] + c['Mg_C'] + c['Fe2_C'] + c['Mn_C'])
    f13 = 13.0 / sum_cnk if sum_cnk > 0 else 1.0
    for key in ['Si_T','Al_IV','Al_VI','Ti','Cr','Fe3','Mg_C','Fe2_C',
                'Mn_C','Ca_B','Na_B','Na_A','K_A']:
        c[f'{key}_13'] = c[key] * f13

    fe_tot = c['Fe2'] + c['Fe3']
    c['Mg#'] = 100*c['Mg']/(c['Mg']+fe_tot) if (c['Mg']+fe_tot) > 0 else None
    return c


def _norm_olivine(a):
    """4-oxygen olivine normalisation."""
    c = {
        'Si': a.get('SiO2', 0) / MW['SiO2'],
        'Fe': (a.get('FeO', 0) / MW['FeO'] + a.get('Fe2O3', 0) / MW['Fe2O3'] * 2),
        'Mg': a.get('MgO', 0) / MW['MgO'],
        'Mn': a.get('MnO', 0) / MW['MnO'],
        'Ca': a.get('CaO', 0) / MW['CaO'],
        'Ni': a.get('NiO', 0) / MW['NiO'],
    }
    ox = 2*c['Si'] + c['Fe'] + c['Mg'] + c['Mn'] + c['Ca'] + c['Ni']
    if ox > 0:
        f = 4.0 / ox
        c = {k: v*f for k, v in c.items()}
    c['Fo'] = 100*c['Mg']/(c['Mg']+c['Fe']) if (c['Mg']+c['Fe']) > 0 else None
    return c


def _norm_garnet(a):
    """12-oxygen garnet normalisation + X-site end-members."""
    c = {
        'Si':  a.get('SiO2',  0) / MW['SiO2'],
        'Ti':  a.get('TiO2',  0) / MW['TiO2'],
        'Al':  a.get('Al2O3', 0) / MW['Al2O3'] * 2,
        'Cr':  a.get('Cr2O3', 0) / MW['Cr2O3'] * 2,
        'Fe3': a.get('Fe2O3', 0) / MW['Fe2O3'] * 2,
        'Fe2': a.get('FeO',   0) / MW['FeO'],
        'Mn':  a.get('MnO',   0) / MW['MnO'],
        'Mg':  a.get('MgO',   0) / MW['MgO'],
        'Ca':  a.get('CaO',   0) / MW['CaO'],
    }
    # If no Fe3 given, treat all as Fe2
    if a.get('Fe2O3', 0) == 0:
        c['Fe2'] = a.get('FeO', 0) / MW['FeO']
        c['Fe3'] = 0.0
    ox = (2*c['Si'] + 2*c['Ti'] + 1.5*c['Al'] + 1.5*c['Cr'] + 1.5*c['Fe3'] +
          c['Fe2'] + c['Mn'] + c['Mg'] + c['Ca'])
    if ox > 0:
        f = 12.0 / ox
        c = {k: v*f for k, v in c.items()}
    x = c['Fe2'] + c['Mg'] + c['Ca'] + c['Mn']
    if x > 0:
        c['X_Alm'] = c['Fe2'] / x
        c['X_Pyr'] = c['Mg']  / x
        c['X_Grs'] = c['Ca']  / x
        c['X_Sps'] = c['Mn']  / x
    else:
        c['X_Alm'] = c['X_Pyr'] = c['X_Grs'] = c['X_Sps'] = 0.0
    c['Alm'] = c['X_Alm'] * 100
    c['Pyr'] = c['X_Pyr'] * 100
    c['Grs'] = c['X_Grs'] * 100
    c['Sps'] = c['X_Sps'] * 100
    fe2 = c['Fe2']; mg = c['Mg']
    c['Mg#'] = 100*mg/(mg+fe2) if (mg+fe2) > 0 else None
    return c


def _norm_biotite(a):
    """11-oxygen biotite normalisation."""
    c = {
        'Si':  a.get('SiO2',  0) / MW['SiO2'],
        'Ti':  a.get('TiO2',  0) / MW['TiO2'],
        'Al':  a.get('Al2O3', 0) / MW['Al2O3'] * 2,
        'Fe3': a.get('Fe2O3', 0) / MW['Fe2O3'] * 2,
        'Fe2': a.get('FeO',   0) / MW['FeO'],
        'Mn':  a.get('MnO',   0) / MW['MnO'],
        'Mg':  a.get('MgO',   0) / MW['MgO'],
        'Ca':  a.get('CaO',   0) / MW['CaO'],
        'Na':  a.get('Na2O',  0) / MW['Na2O'] * 2,
        'K':   a.get('K2O',   0) / MW['K2O']  * 2,
    }
    ox = (2*c['Si'] + 2*c['Ti'] + 1.5*c['Al'] + 1.5*c['Fe3'] +
          c['Fe2'] + c['Mn'] + c['Mg'] + c['Ca'] + 0.5*c['Na'] + 0.5*c['K'])
    if ox > 0:
        f = 11.0 / ox
        c = {k: v*f for k, v in c.items()}
    fe_tot = c['Fe2'] + c['Fe3']
    c['Fe_tot'] = fe_tot
    c['Mg#']    = 100*c['Mg']/(c['Mg']+fe_tot) if (c['Mg']+fe_tot) > 0 else None
    return c


def _melt_cat_frac(melt):
    """Melt oxide wt% → cation mole fractions."""
    cats_n = {'SiO2':1,'TiO2':1,'Al2O3':2,'Fe2O3':2,'FeO':1,'MnO':1,
              'MgO':1,'CaO':1,'Na2O':2,'K2O':2,'P2O5':2,'H2O':2}
    moles = {}
    for ox, n in cats_n.items():
        wt = melt.get(ox, 0.0)
        moles[ox] = (wt / MW[ox] * n) if wt > 0 else 0.0
    total = sum(moles.values())
    if total <= 0:
        return {ox: 0.0 for ox in cats_n}
    return {ox: v/total for ox, v in moles.items()}


# Constants and component recipes below follow Thermobar (Wieser et al.),
# https://github.com/PennyWieser/Thermobar/blob/main/src/Thermobar/core.py
# Pressure assumed where a tab has no pressure control (shown in method label).
P_ASSUMED_KBAR = 1.0

_CATS = {'SiO2': ('Si', 1), 'TiO2': ('Ti', 1), 'Al2O3': ('Al', 2), 'FeOt': ('Fet', 1),
         'MnO': ('Mn', 1), 'MgO': ('Mg', 1), 'CaO': ('Ca', 1), 'Na2O': ('Na', 2),
         'K2O': ('K', 2), 'Cr2O3': ('Cr', 2), 'P2O5': ('P', 2), 'NiO': ('Ni', 1)}


def _feot(a):
    return a.get('FeO', 0.0) + a.get('Fe2O3', 0.0) * 2 * MW['FeO'] / MW['Fe2O3']


def _cations(a, keys=None):
    """Cation moles per oxide, total Fe as Fe2+."""
    out = {}
    for ox, (el, n) in _CATS.items():
        if keys and el not in keys:
            continue
        wt = _feot(a) if ox == 'FeOt' else a.get(ox, 0.0)
        out[el] = max(wt, 0.0) / (MW['FeO'] if ox == 'FeOt' else MW[ox]) * n
    return out


def _cat_frac(a):
    """Anhydrous cation fractions."""
    c = _cations(a)
    t = sum(c.values())
    return {k: (v / t if t > 0 else 0.0) for k, v in c.items()}


def _cations_by_oxygen(a, n_ox):
    c = _cations(a, ('Si', 'Ti', 'Al', 'Fet', 'Mn', 'Mg', 'Ca', 'Na', 'K', 'Cr'))
    per = {'Si': 2, 'Ti': 2, 'Al': 1.5, 'Cr': 1.5, 'Na': 0.5, 'K': 0.5}
    ox = sum(v * per.get(k, 1) for k, v in c.items())
    return {k: (v * n_ox / ox if ox > 0 else 0.0) for k, v in c.items()}


def _px_cats(a):
    c = _cations_by_oxygen(a, 6.0)
    c['Al_IV'] = min(max(0.0, 2.0 - c['Si']), c['Al'])
    c['Al_VI'] = c['Al'] - c['Al_IV']
    return c


def _cpx_components(a):
    c = _px_cats(a)
    jd = min(c['Na'], c['Al_VI'])
    cats = max(0.0, c['Al_VI'] - c['Na'])
    cati = max(0.0, (c['Al_IV'] - cats) / 2)
    crcats = 0.5 * c['Cr']
    dihd96 = max(0.0, c['Ca'] - cats - cati - crcats)
    c.update(Jd=max(jd, 0.0), CrCaTs=crcats, DiHd=dihd96,
             EnFs=(c['Fet'] + c['Mg'] - dihd96) / 2)
    return c


def _opx_components(a):
    c = _px_cats(a)
    fmal = max(0.0, c['Al_VI'] - c['Na'] - c['Cr'])
    fm2 = (c['Fet'] + c['Mg'] + c['Mn'] - c['Ti'] - fmal - c['Ca']) / 2
    mgfr = c['Mg'] / (c['Mg'] + c['Fet'] + c['Mn']) if c['Mg'] > 0 else 0.0
    c.update(Fm2Si2O6=fm2, En=fm2 * mgfr, Di=c['Ca'] * mgfr)
    return c


# ============================================================================
#  THERMOMETERS & BAROMETERS
# ============================================================================

# ── PYROXENE ────────────────────────────────────────────────────────────────

# ── EQUILIBRIUM TESTS ───────────────────────────────────────────────────────
# Values from Putirka (2008) RiMG 69:61-120; definitions as in Thermobar
# (core.py, feldspar.py). Fe is total Fe in pyroxene and FeO in the melt.
# Olivine 0.30±0.03 is the default tolerance of the olivine tab.

def _melt_fe_mg(melt):
    fe = melt['FeO'] if melt.get('FeO', 0.0) > 0 else _feot(melt)
    mg = melt.get('MgO', 0.0)
    return (fe / MW['FeO']) / (mg / MW['MgO']) if fe > 0 and mg > 0 else None


def kd_cpx_liq(cpx, melt):
    """(Kd, in_equilibrium) for Fe-Mg cpx-liquid, 0.28±0.08."""
    c = _px_cats(cpx); liq = _melt_fe_mg(melt)
    if c['Mg'] <= 0 or c['Fet'] <= 0 or liq is None:
        return None, None
    kd = (c['Fet'] / c['Mg']) / liq
    return kd, abs(kd - 0.28) <= 0.08


def kd_cpx_opx(cpx, opx):
    """(Kd, in_equilibrium) for Fe-Mg cpx-opx, 1.09±0.14 (Putirka 2008, as applied by
    Wieser et al. 2022, Volcanica, doi:10.30909/vol.05.02.349384)."""
    c = _px_cats(cpx); o = _px_cats(opx)
    if min(c['Mg'], c['Fet'], o['Mg'], o['Fet']) <= 0:
        return None, None
    kd = (c['Fet'] / c['Mg']) / (o['Fet'] / o['Mg'])
    return kd, abs(kd - 1.09) <= 0.14


def kd_plag_liq(plag, melt, T_C):
    """(Kd, in_equilibrium) for An-Ab plagioclase-liquid:
    0.10±0.05 below 1050 °C, 0.27±0.11 at and above 1050 °C (Putirka 2008, as used by
    Mollo et al. 2011, Lithos 125:221)."""
    pn = _norm_feldspar(plag); x = _cat_frac(melt)
    if pn['An'] <= 0 or pn['Ab'] <= 0 or min(x['Si'], x['Al'], x['Ca'], x['Na']) <= 0:
        return None, None
    kd = pn['Ab'] * x['Al'] * x['Ca'] / (pn['An'] * x['Na'] * x['Si'])
    mid, tol = (0.10, 0.05) if T_C < 1050 else (0.27, 0.11)
    return kd, abs(kd - mid) <= tol


def _flag_kd(result, kd_test):
    """Put the Kd verdict in front of the method name (the table cuts the end)."""
    kd, ok = kd_test
    if kd is not None:
        result['Kd'] = kd
        result['method'] = f"[Kd {kd:.2f} {'ok' if ok else 'OUT'}] {result['method']}"


def therm_bkn_two_px(cpx, opx, P_kbar=10.0):
    """Brey & Köhler (1990) two-pyroxene thermometer."""
    # Brey & Köhler (1990) J. Petrol. 31:1353, form as in Thermobar T_Brey1990:
    # https://github.com/PennyWieser/Thermobar/blob/main/src/Thermobar/two_pyroxene.py
    c = _px_cats(cpx); o = _px_cats(opx)
    if c['Mg'] <= 0 or o['Mg'] <= 0 or c['Ca'] <= 0 or o['Ca'] <= 0:
        return None, None, "BKN: Ca and Mg needed in both pyroxenes"
    a = 1 - c['Ca'] / (1 - c['Na'])
    b = 1 - o['Ca'] / (1 - o['Na'])
    if a <= 0 or b <= 0:
        return None, None, "BKN: Ca* out of range"
    xfe_c = c['Fet'] / (c['Fet'] + c['Mg'])
    xfe_o = o['Fet'] / (o['Fet'] + o['Mg'])
    T_K = ((23664 + (24.9 + 126.3 * xfe_c) * P_kbar)
           / (13.38 + np.log(a / b)**2 + 11.59 * xfe_o))
    T_C = T_K - 273.15
    if not (400 < T_C < 1700):
        return None, None, f"BKN: T={T_C:.0f}°C out of range"
    # ±50 °C is the test on Cpx Mg#>0.75 listed in Thermobar, not the smaller
    # calibration error of the original paper.
    return T_C, 50.0, "Brey & Köhler (1990)"


def therm_putirka2003_two_px(cpx, opx, P_kbar=10.0):
    """Putirka (2008) Eq.36 two-pyroxene thermometer (name kept for callers)."""
    # Putirka (2008) RiMG 69:61 Eq.36, as in Thermobar T_Put2008_eq36:
    # https://github.com/PennyWieser/Thermobar/blob/main/src/Thermobar/two_pyroxene.py
    c = _cpx_components(cpx); o = _opx_components(opx)
    if c['EnFs'] <= 0 or o['Fm2Si2O6'] <= 0:
        return None, None, "P2008 Eq36: EnFs or Fm2Si2O6 <= 0"
    T_C = 1e4 / (11.2 - 1.96 * np.log(c['EnFs'] / o['Fm2Si2O6']) - 3.3 * c['Ca']
                 - 25.8 * c['CrCaTs'] + 33.2 * o['Mn'] - 23.6 * o['Na']
                 - 2.08 * o['En'] - 8.33 * o['Di'] - 0.05 * P_kbar)
    if not (400 < T_C < 1700):
        return None, None, f"P2008 Eq36: T={T_C:.0f}°C out of range"
    return T_C, 45.0, "Putirka (2008) Eq.36"


def therm_putirka2008_cpx_liq(cpx, melt, P_kbar=10.0):
    """Putirka (2008) Eq.33 clinopyroxene-liquid thermometer. SEE ±45°C."""
    # Thermobar T_Put2008_eq33 (returns kelvin):
    # https://github.com/PennyWieser/Thermobar/blob/main/src/Thermobar/clinopyroxene_thermobarometry.py
    c = _cpx_components(cpx); x = _cat_frac(melt)
    need = min(x['Si'], x['Al'], x['Ca'], x['Mg'], x['Na'], x['Ti'])
    if need <= 0:
        return None, None, "P2008 cpx-liq: melt needs SiO2,TiO2,Al2O3,CaO,MgO,Na2O"
    if c['Jd'] <= 0 or c['DiHd'] <= 0 or c['EnFs'] <= 0:
        return None, None, "P2008 cpx-liq: Jd, DiHd or EnFs <= 0"
    dihd = max(0.0, c['DiHd'])
    lnK = np.log(c['Jd'] * x['Ca'] * (x['Fet'] + x['Mg'])
                 / (dihd * x['Na'] * x['Al']))
    mg = melt.get('MgO', 0.0) / MW['MgO']
    mgno = mg / (mg + _feot(melt) / MW['FeO'])
    T_K = 1e4 / (7.53 + 0.07 * melt.get('H2O', 0.0) - 1.1 * mgno
                 - 14.9 * (x['Ca'] * x['Si']) - 0.08 * np.log(x['Ti'])
                 - 3.62 * (x['Na'] + x['K']) - 0.18 * np.log(c['EnFs'])
                 - 0.14 * lnK - 0.027 * P_kbar)
    T_C = T_K - 273.15
    if not (600 < T_C < 1900):
        return None, None, f"P2008 cpx-liq: T={T_C:.0f}°C"
    return T_C, 45.0, "Putirka (2008) Eq.33"


def baro_nimis_taylor_cpx(cpx, T_C=1000.0):
    """
    Nimis & Taylor (2000) cpx-only barometer: not available.

    The published method is a Cr-in-clinopyroxene barometer built on CaCrTs
    activity and Cr# (definitions: https://doi.org/10.1007/s00410-020-01768-z).
    The earlier code here used neither, so it was not that method. It returns
    no pressure until the original equation has been checked.
    """
    return None, None, "Nimis & Taylor (2000) not implemented - no pressure"


# ── FELDSPAR ────────────────────────────────────────────────────────────────

def therm_putirka2008_plag_liq(plag, melt, P_kbar=P_ASSUMED_KBAR):
    """Putirka (2008) Eq.23 plagioclase-liquid thermometer."""
    # Thermobar T_Put2008_eq23 (returns kelvin):
    # https://github.com/PennyWieser/Thermobar/blob/main/src/Thermobar/feldspar.py
    pn = _norm_feldspar(plag); x = _cat_frac(melt)
    An = pn['An'] / 100.0; Ab = pn['Ab'] / 100.0
    if An <= 0 or min(x['Si'], x['Al'], x['Ca']) <= 0:
        return None, None, "P2008 plag-liq: need An, and melt SiO2,Al2O3,CaO"
    T_K = 1e4 / (6.12 + 0.257 * np.log(An / (x['Si']**2 * x['Al']**2 * x['Ca']))
                 - 3.166 * x['Ca'] - 3.137 * (x['Al'] / (x['Al'] + x['Si']))
                 + 1.216 * Ab**2 - 2.475e-2 * P_kbar + 0.2166 * melt.get('H2O', 0.0))
    T_C = T_K - 273.15
    if not (700 < T_C < 1500):
        return None, None, f"P2008 plag-liq: T={T_C:.0f}°C"
    return T_C, 43.0, f"Putirka (2008) Eq.23 (P={P_kbar:g} kbar assumed)"


def hygro_waters_lange_2015(plag, melt, T_C=1000.0, P_kbar=P_ASSUMED_KBAR):
    """
    Waters & Lange (2015) plagioclase-liquid hygrometer.
    Returns H2O (wt%) in melt. SEE ±0.35 wt%.
    """
    # Transcribed from Thermobar H_Waters2015:
    # https://github.com/PennyWieser/Thermobar/blob/main/src/Thermobar/feldspar.py
    pn = _norm_feldspar(plag)
    XAn = pn['An'] / 100.0; XAb = pn['Ab'] / 100.0
    n = {ox: melt.get(ox, 0.0) / MW[ox] for ox in
         ('SiO2', 'TiO2', 'Al2O3', 'MgO', 'CaO', 'Na2O', 'K2O')}
    n['FeOt'] = _feot(melt) / MW['FeO']
    n['Al2O3'] -= n['K2O']
    if min(XAn, XAb, n['SiO2'], n['Al2O3'], n['CaO'], n['Na2O']) <= 0:
        return None, None, "W&L2015: composition incomplete"
    tot = sum(n.values())
    m = {k: v / tot for k, v in n.items()}
    T = T_C + 273.15
    P = P_kbar
    AnTerm1 =( (-0.000000000010696 * ((T - 273.15)**4)) + (0.00000004945054 * ((T - 273.15)**3))
    - (0.00008207491 * ((T - 273.15)**2)) + (0.05275448 * (T - 273.15)) - 7.914622)
    AnTerm2 = ((0.000000000000219441 * ((T - 273.15)**5)) - (0.00000000106298 * ((T - 273.15)**4)) +
        (0.00000200317 * ((T - 273.15)**3)) - (0.00182716 *((T - 273.15)**2)) + (0.811309 * (T - 273.15)) - 146.951)
    AnTerm3 = ((-0.0000000000000002443527 * ((T - 273.15)**6)) + (0.0000000000013185282 * ((T - 273.15)**5))
    - (0.0000000028995878 *((T - 273.15)**4)) + (0.0000033377181 * ((T - 273.15)**3))
    - (0.0021408319 * ((T - 273.15)**2)) + (0.73454132 * (T - 273.15)) - 104.25573)
    AnTerm4 = ((0.00000000000000009642821 * ((T - 273.15)**6)) - (0.0000000000005482202 * ((T - 273.15)**5))
    + (0.000000001280331 *((T - 273.15)**4)) - (0.00000157613 * ((T - 273.15)**3))
    + (0.001084872 * ((T - 273.15)**2)) - (0.3997902 * (T - 273.15)) + 63.39784)
    AnConstant = ((-0.000000000000000006798238 * ((T - 273.15)**6)) + (0.00000000000004008407 * ((T - 273.15)**5))
    - (0.0000000000972437 *((T - 273.15)**4)) + (0.0000001242399 * ((T - 273.15)**3))
    - (0.00008824071 * ((T - 273.15)**2)) + (0.03310392 * (T - 273.15)) - 5.136283)
    AbTerm1 = ((0.0000000000311852 * ((T - 273.15)**4)) - (0.000000124156 * ((T - 273.15)**3))
    + (0.000181664 * ((T - 273.15)**2)) - (0.110128 * (T - 273.15)) + 19.9603)
    AbTerm2 = ((-0.00000000006683324 * ((T - 273.15)**4)) + (0.000000264682 * ((T - 273.15)**3))
    - (0.0003813719 * ((T - 273.15)**2)) + (0.2230349 * (T - 273.15)) - 35.75847)
    AbTerm3 = ((0.000000000045560722 * ((T - 273.15)**4)) - (0.00000017904633 * ((T - 273.15)**3))
    + (0.00025203154 * ((T - 273.15)**2)) - (0.13902056 * (T - 273.15)) + 17.479424)
    AbTerm4 = ((-0.00000000001038026 * ((T - 273.15)**4)) + (0.00000004046137 * ((T - 273.15)**3))
     - (0.00005510837 * ((T - 273.15)**2)) + (0.02766904 * (T - 273.15)) - 0.9465208)
    AbConstant = ((0.00000000000000003664241 * ((T - 273.15)**6)) - (0.0000000000002106807 * ((T - 273.15)**5))
    + (0.0000000004975989 *((T - 273.15)**4)) - (0.0000006178773 * ((T - 273.15)**3))
    + (0.0004252932 * ((T - 273.15)**2)) - (0.1537074 * (T - 273.15)) + 22.74359)
    Aab = (AbTerm1 * (XAb**4)) + (AbTerm2 * (XAb**3)) + \
        (AbTerm3 * (XAb**2)) + (AbTerm4 * XAb) + AbConstant
    Aan = (AnTerm1 * (XAn**4)) + (AnTerm2 * (XAn**3)) + \
        (AnTerm3 * (XAn**2)) + (AnTerm4 * XAn) + AnConstant
    VolAbxtal = 100.570 * np.exp(0.0000268 * (T - 298))
    VolAnxtal = 100.610 * np.exp(0.0000141 * (T - 298))
    VliqAb = 112.715 + (0.00382 * (T - 1373))
    VliqAn = 106.300 + (0.003708 * (T - 1673))
    dVdPliqAb = (0.75 * (-1.843) + 0.125 * (0.685 + 0.0024 * (T - 1673)) + 0.125 * (-2.384 -
                 0.0035 * (T - 1673))) * 4 / 10000
    dVdPliqAn = (0.50 * (-1.906) + 0.250 * (-1.665) + 0.25 *
                 (0.295 - (0.00101 * (T - 1673)))) * 4 / 10000
    deltaValbite_J = 0.1 * (VliqAb - VolAbxtal) * ((P * 1000) - 1)
    deltaValbite2_J = 0.1 * ((dVdPliqAb - 0.0000167) / 2) * ((P * 1000)**2)
    deltaVanorthite_J = 0.1 * (VliqAn - VolAnxtal) * ((P * 1000) - 1)
    deltaVanorthite2_J = 0.1 * ((dVdPliqAn - 0.0000116) / 2) * ((P * 1000)**2)
    intdeltaVAn = deltaVanorthite_J + deltaVanorthite2_J
    intdeltaVAb = deltaValbite_J + deltaValbite2_J
    intdeltaV = - deltaValbite_J - deltaValbite2_J + \
        deltaVanorthite_J + deltaVanorthite2_J
    XAbliq = ((m['Na2O']**0.5) * (m['Al2O3']**0.5) *
              (m['SiO2']**3)) * 18.963
    XAnliq = (m['CaO'] * m['Al2O3'] *
              (m['SiO2']**2)) * 64
    XAn_AnAb_liquid = XAnliq / (XAbliq + XAnliq) * 100
    lnK = (np.log(Aab) - np.log(Aan)) + \
        (np.log(XAnliq) - np.log(XAbliq))
    volterm = intdeltaV / (8.3144 * T)
    intdeltaCp_An = ((-5.77) * (T - 1830)) - ((-3734 / 0.5) * (T**0.5 - 1830**0.5)) - ((317020000 / -2)
     * (T**-2 - 1830**-2))
    deltaHfus_An = 142406 + intdeltaCp_An
    intdeltaCp_Ab = ((-35.64) * (T - 1373)) - ((-2415.5 / 0.5) * (T**0.5 - 1373**0.5)) - \
        ((789280) * ((T**-1) - (1373**-1))) - \
        ((1070640000 / -2) * ((T**-2) - (1373**-2)))
    deltaHfus_Ab = 64500 + intdeltaCp_Ab
    Cap_deltaH_AnAb = deltaHfus_An - deltaHfus_Ab
    Cap_deltaH_RT = Cap_deltaH_AnAb / (8.3144 * T)
    intCp_divdedTfus_An = (-5.77 * (np.log(T) - np.log(1830)) + (3734 / -0.5) * ((T**-0.5) - (
        1830**-0.5)) + (0 / -2) * ((T**-2) - (1830**-2)) - (317020000 / -3) * ((T**-3) - (1830**-3)))
    deltaSfus_An = 77.82 + intCp_divdedTfus_An
    intCp_divdedTfus_Ab = -35.64 * (np.log(T) - np.log(1373)) + (2415.5 / -0.5) * ((T**-0.5) - (
        1373**-0.5)) + (7892800 / -2) * (T**-2 - 1373**-2) - (1070640000 / -3) * ((T**-3) - (1373**-3))
    deltaSfus_Ab = 47 + intCp_divdedTfus_Ab
    CapDeltaS_R = (deltaSfus_An - deltaSfus_Ab) / 8.3144
    H_TdeltaS_An = (deltaHfus_An - (T * deltaSfus_An)) / 1000
    H_TdeltaS_Ab = (deltaHfus_Ab - (T * deltaSfus_Ab)) / 1000
    Gibbs_exchange = H_TdeltaS_An - H_TdeltaS_Ab
    Gibbs_exchange_RT = 1000 * Gibbs_exchange / (8.31441 * T)
    P_T = (P * 1000) / T
    H_RTminusS_R = Cap_deltaH_RT - CapDeltaS_R
    neglnK_V_G = -1 * (lnK + volterm + Gibbs_exchange_RT)
    T_term = 10000 / T
    negSiO2 = -1 * m['SiO2']
    negTiO2 = -1 * m['TiO2']
    negAl2O3 = -1 * m['Al2O3']
    negFeOt = -1 * m['FeOt']
    negMgO = -1 * m['MgO']
    negCaO = -1 * m['CaO']
    negNa2O = -1 * m['Na2O']
    negK2O = -1 * m['K2O']
    wtH2Ocalc = (- 17.3204203938587 + (0.389218669342048 * neglnK_V_G) + (2.98588693659695 * T_term)
    + (7.8289140199477 * negSiO2) - (50.1063951084878 * negAl2O3) +
     (14.114740308799 * negFeOt) + (23.9996276026497 * negMgO)
     - (15.9003801663855 * negCaO) + (18.6326909831708 * negNa2O)
     + (24.0180473651546 * negK2O))
    return float(max(0.0, wtH2Ocalc)), 0.35, "Waters & Lange (2015)"


# Elkins & Grove (1990) Am. Mineral. 75:544, Table 4 (J, K, bar): (WH, WS, WV)
# http://www.minsocam.org/ammin/AM75/AM75_544.pdf
_EG_W = {'AbOr': (18810, 10.3, 0.4602), 'OrAb': (27320, 10.3, 0.3264),
         'AbAn': (7924, 0, 0), 'AnAb': (0, 0, 0), 'OrAn': (40317, 0, 0),
         'AnOr': (38974, 0, -0.1037), 'AbOrAn': (12545, 0, -1.095)}


def _eg_ln_activity(ab, or_, an, T_K, P_bar):
    """ln a of (Ab, Or, An), single-site ideal mixing, Eqs. 7-9."""
    w = {k: h - T_K * s + P_bar * v for k, (h, s, v) in _EG_W.items()}
    q, o = an, or_
    g_ab = (w['OrAb'] * (2*ab*o*(1-ab) + o*q*(0.5-ab))
            + w['AbOr'] * (o*o*(1-2*ab) + o*q*(0.5-ab))
            + w['AbAn'] * (q*q*(1-2*ab) + o*q*(0.5-ab))
            + w['AnAb'] * (2*q*ab*(1-ab) + o*q*(0.5-ab))
            + w['OrAn'] * o*q*(0.5-ab-2*q) + w['AnOr'] * o*q*(0.5-ab-2*o)
            + w['AbOrAn'] * o*q*(1-2*ab))
    g_or = (w['OrAb'] * (ab*ab*(1-2*o) + ab*q*(0.5-o))
            + w['AbOr'] * (2*ab*o*(1-o) + ab*q*(0.5-o))
            + w['AbAn'] * ab*q*(0.5-o-2*q) + w['AnAb'] * ab*q*(0.5-o-2*ab)
            + w['OrAn'] * (q*q*(1-2*o) + ab*q*(0.5-o))
            + w['AnOr'] * (2*o*q*(1-o) + ab*q*(0.5-o))
            + w['AbOrAn'] * q*ab*(1-2*o))
    g_an = (w['OrAb'] * ab*o*(0.5-q-2*ab) + w['AbOr'] * ab*o*(0.5-q-2*o)
            + w['AbAn'] * (2*ab*q*(1-q) + ab*o*(0.5-q))
            + w['AnAb'] * (ab*ab*(1-2*q) + ab*o*(0.5-q))
            + w['OrAn'] * (2*o*q*(1-q) + ab*o*(0.5-q))
            + w['AnOr'] * (o*o*(1-2*q) + ab*o*(0.5-q))
            + w['AbOrAn'] * o*ab*(1-2*q))
    return tuple(np.log(x) + g / (R_GAS * T_K)
                 for x, g in ((ab, g_ab), (or_, g_or), (an, g_an)))


def therm_elkins_grove_two_fsp(plag, kfs, P_kbar=P_ASSUMED_KBAR):
    """
    Elkins & Grove (1990) two-feldspar thermometer.

    Solves a(plag) = a(kfs) for Ab, Or and An (Eqs. 4-6) and returns the mean
    of the three temperatures; the +/- value is half their spread. The authors
    also adjust compositions within analytical error before solving; that
    step is NOT done here, so a large spread means an unreliable result.
    """
    xs = []
    for a in (plag, kfs):
        n = _norm_feldspar(a)
        v = [n.get(k, 0.0) / 100.0 for k in ('Ab', 'Or', 'An')]
        if min(v) <= 0:
            return None, None, "E&G1990: need CaO, Na2O and K2O in both feldspars"
        xs.append(v)

    def diff(T_K, i):
        return (_eg_ln_activity(*xs[0], T_K, P_kbar * 1000.0)[i]
                - _eg_ln_activity(*xs[1], T_K, P_kbar * 1000.0)[i])

    grid = np.linspace(673.15, 1773.15, 221)
    temps = []
    for i, name in enumerate(('Ab', 'Or', 'An')):
        vals = [diff(t, i) for t in grid]
        roots = []
        for k in range(len(grid) - 1):
            if vals[k] * vals[k+1] <= 0:
                lo, hi = grid[k], grid[k+1]
                for _ in range(40):
                    mid = 0.5 * (lo + hi)
                    if diff(lo, i) * diff(mid, i) <= 0:
                        hi = mid
                    else:
                        lo = mid
                roots.append(0.5 * (lo + hi) - 273.15)
        if len(roots) != 1:
            return None, None, f"E&G1990: no unique {name} equilibrium at 400-1500°C"
        temps.append(roots[0])
    return (float(np.mean(temps)), float(np.ptp(temps) / 2.0),
            f"Elkins & Grove (1990) TAb/TOr/TAn={temps[0]:.0f}/{temps[1]:.0f}/"
            f"{temps[2]:.0f}°C, unadjusted (P={P_kbar:g} kbar assumed)")


# ── AMPHIBOLE ───────────────────────────────────────────────────────────────

def _amph_ridolfi(a):
    """13-cation (excluding Ca, Na, K) formula and Ridolfi site allocation."""
    # Thermobar calculate_13cations_amphibole_ridolfi / calculate_sites_ridolfi
    c = _cations(a, ('Si', 'Ti', 'Al', 'Cr', 'Fet', 'Mn', 'Mg', 'Ca', 'Na', 'K'))
    s13 = sum(c[k] for k in ('Si', 'Ti', 'Al', 'Cr', 'Fet', 'Mn', 'Mg'))
    if s13 <= 0 or c['Si'] <= 0 or c['Al'] <= 0:
        return None
    c = {k: v * 13.0 / s13 for k, v in c.items()}
    charge = (4 * (c['Si'] + c['Ti']) + 3 * (c['Al'] + c['Cr'])
              + 2 * (c['Fet'] + c['Mn'] + c['Mg'] + c['Ca']) + c['Na'] + c['K'])
    c['Fe3'] = max(0.0, 46.0 - charge)
    c['Fe2'] = c['Fet'] - c['Fe3']
    c['Al_IV'] = min(max(0.0, 8.0 - c['Si']), c['Al'])
    c['Ti_IV'] = max(0.0, 8.0 - c['Si'] - c['Al_IV'])
    c['Na_B'] = min(max(0.0, 2.0 - c['Ca']), c['Na'])
    c['Na_A'] = c['Na'] - c['Na_B']
    return c


def therm_baro_ridolfi2010(amph):
    """Ridolfi et al. (2010) amphibole thermobarometer. T SEE ±22°C;
    P SEE ±14% below 450 MPa, up to 33% at 1 GPa."""
    # Errors as reported in Erdmann et al. (2014), author manuscript:
    # https://insu.hal.science/insu-01002350v1/file/Manuscript_Erdmann_et_al_revised.pdf
    # Eq.11 uses Al on the 13-cation basis (rows marked 13eCNK in the WinAmptb
    # paper). Thermobar's P_Ridolfi2010 divides by a sum that includes Ca and
    # so reads lower.
    # Eqs. 10, 11 and the Si* index of Ridolfi et al. (2010) as reprinted in
    # open access in Period. Mineral. (WinAmptb paper):
    # https://rosa.uniroma1.it/rosa04/periodico_di_mineralogia/article/download/15902/15287/30787
    c = _amph_ridolfi(amph)
    if c is None:
        return None, None, None, None, "Ridolfi2010: need SiO2 and Al2O3"
    si_star = (c['Si'] + c['Al_IV'] / 15 + 2 * c['Ti_IV']
               - (c['Al'] - c['Al_IV']) / 2 - (c['Ti'] - c['Ti_IV']) / 1.8
               + c['Fe3'] / 9 + c['Fe2'] / 3.3 + c['Mg'] / 26 + c['Ca'] / 5
               + c['Na_B'] / 1.3 - c['Na_A'] / 15
               + (1 - c['Na_A'] - c['K']) / 2.3)
    T_C = -151.487 * si_star + 2041.0
    P_kbar = 19.209 * np.exp(1.438 * c['Al']) / 100.0   # Eq. 11 gives MPa
    if not (700 < T_C < 1200):
        return None, None, None, None, f"Ridolfi2010: T={T_C:.0f}°C"
    return T_C, 22.0, P_kbar, P_kbar * (0.14 if P_kbar < 4.5 else 0.33), "Ridolfi et al. (2010)"


def therm_baro_ridolfi_renzulli2012(amph):
    """Ridolfi & Renzulli (2012) amphibole thermobarometer (Eqs.1a-1e, T Eq.2)."""
    # Coefficients and equation-selection rules from Thermobar
    # P_Ridolfi2012_1a-1e, T_Ridolfi2012, calculate_amp_only_press:
    # https://github.com/PennyWieser/Thermobar/blob/main/src/Thermobar/amphibole.py
    c = _amph_ridolfi(amph)
    if c is None:
        return None, None, None, None, "R&R2012: need SiO2 and Al2O3"
    P1a = 100 * (0.01 * (np.exp(125.9332115 - 9.587571403 * c['Si'] - 10.11615567 * c['Ti']
    - 8.173455128 * c['Al']- 9.226076274 * c['Fet'] - 8.793390507 * c['Mg']
    - 1.6658613 * c['Ca'] + 2.48347198 * c['Na'] + 2.519184959 * c['K'])))   # MPa
    P1b = 100 * ((0.01 * (np.exp(38.722545085 - 2.695663047 * c['Si'] - 2.35647038717941 * c['Ti']
            - 1.30063975020919 * c['Al'] - 2.7779767369382 * c['Fet']
            - 2.48384821395444 * c['Mg']- 0.661386638563983 * c['Ca']
            - 0.270530207793162 * c['Na'] + 0.111696322092308 * c['K']))))   # MPa
    P1c = 100 * ((0.01 * (24023.367332 - 1925.298250* c['Si']
    - 1720.63250944418 * c['Ti'] - 1478.53847391822 * c['Al']
    - 1843.19249824537 * c['Fet'] - 1746.94437497404 * c['Mg']
    - 158.279055907371 * c['Ca'] - 40.4443246813322 * c['Na']
    + 253.51576430265 * c['K'])))   # MPa
    P1d = 100 * ((0.01 * (26105.7092067 - 1991.93398583468 * c['Si']
    - 3034.9724955129 * c['Ti'] - 1472.2242262718 * c['Al'] - 2454.76485311127 * c['Fet']
    - 2125.79095875747 * c['Mg'] - 830.644984403603 * c['Ca']
    + 2708.82902160291 * c['Na'] + 2204.10480275638 * c['K'])))   # MPa
    P1e = 100 * ((0.01 * np.exp(26.5426319326957 - 1.20851740386237 * c['Si']
    - 3.85930939071001 * c['Ti'] - 1.10536070667051 * c['Al']
    - 2.90677947035468 * c['Fet'] - 2.64825741548332 *c['Mg']
    + 0.513357584438019 * c['Ca']
    + 2.9751971464851 * c['Na'] + 1.81467032749331 * c['K'])))   # MPa
    xpae = (P1a - P1e) / P1a
    dpdb = P1d - P1b
    if P1b < 335: P_MPa = P1b
    elif P1b < 399: P_MPa = (P1b + P1c) / 2
    elif P1c < 415 or P1d < 470: P_MPa = P1c
    elif xpae > 0.22: P_MPa = (P1c + P1d) / 2
    elif dpdb > 350: P_MPa = P1e
    elif dpdb > 210: P_MPa = P1d
    elif dpdb < 75: P_MPa = P1c
    elif xpae < -0.2: P_MPa = (P1b + P1c) / 2
    elif xpae > 0.05: P_MPa = (P1c + P1d) / 2
    else: P_MPa = P1a
    if abs(P1a - P_MPa) / (P1a + P_MPa) * 200 > 60:
        return None, None, None, None, "R&R2012: APE > 60, input rejected"
    T_C = ((8899.682 - 691.423 * c['Si'] - 391.548 * c['Ti'] - 666.149 * c['Al']
    - 636.484 * c['Fet'] -584.021 * c['Mg'] - 23.215 * c['Ca']
    + 79.971 * c['Na'] - 104.134 * c['K'] + 78.993 * np.log(P_MPa)))
    return T_C, 23.5, P_MPa / 100.0, 0.115 * P_MPa / 100.0, "Ridolfi & Renzulli (2012)"


def baro_mutch2016(amph):
    """Mutch et al. (2016) Al-in-hornblende barometer."""
    # P(kbar) = 0.5 + 0.331*Al + 0.995*Al^2, Al on the 23 O basis with the
    # Fe3+ normalisation used in the authors' spreadsheet, as in Thermobar:
    # https://github.com/PennyWieser/Thermobar/blob/main/src/Thermobar/amphibole.py
    c = _cations_by_oxygen(amph, 23.0)
    if c['Al'] <= 0 or c['Si'] <= 0 or c['Ca'] <= 0:
        return None, None, "Mutch2016: need SiO2, Al2O3 and CaO"
    Si = c['Si']
    Al_T = min(c['Al'], max(0.0, 8 - Si)) if Si + c['Al'] > 8 else c['Al']
    Al_C = c['Al'] - Al_T
    room = max(0.0, 5 - Al_C - c['Ti'] - c['Cr'])
    Mg_C = min(c['Mg'], room); Mg_B = c['Mg'] - Mg_C
    Fe_C = min(c['Fet'], room - Mg_C); Fe_B = c['Fet'] - Fe_C
    Mn_C = max(0.0, room - Mg_C - Fe_C); Mn_C = min(Mn_C, c['Mn']); Mn_B = c['Mn'] - Mn_C
    Na_B = min(c['Na'], max(0.0, 2 - Mg_B - Fe_B - Mn_B - c['Ca']))
    Na_A = c['Na'] - Na_B
    total = (Si + Al_T + Al_C + c['Ti'] + c['Cr'] + Mg_C + Fe_C + Mn_C + Mg_B
             + Fe_B + Mn_B + Na_B + c['Ca'] + Na_A + c['K'])
    fa = min(16 / total, 8 / Si,
             15 / (total - c['K'] - (Na_A + Na_B) + Mn_B), 2 / c['Ca'], 1.0)
    fb = max(8 / (Si + Al_T + Al_C), 15 / (total - c['K']),
             13 / (total - (c['K'] + Na_A + Na_B) - (Mn_B + Mn_C) - c['Ca']),
             36 / (46 - (Al_T + Al_C) - Si - c['Ti']),
             46 / ((Fe_C + Fe_B) + 46))
    Al = c['Al'] * (2 * fa + fb) / 3
    P_kbar = 0.5 + 0.331 * Al + 0.995 * Al**2
    return P_kbar, 0.16 * P_kbar, "Mutch et al. (2016)"    # their stated ±16 % relative


def therm_baro_putirka2016(amph):
    """Putirka (2016) Eq.5 amphibole-only thermometer. No pressure."""
    # Thermobar T_Put2016_eq5 (23 O basis, total Fe); Eq.6 is a second,
    # pressure-dependent thermometer, not a barometer:
    # https://github.com/PennyWieser/Thermobar/blob/main/src/Thermobar/amphibole.py
    c = _cations_by_oxygen(amph, 23.0)
    if c['Si'] <= 0:
        return None, None, None, None, "Putirka2016: Si=0"
    T_C = (1781 - 132.74 * c['Si'] + 116.6 * c['Ti'] - 69.41 * c['Fet']
           + 101.62 * c['Na'])
    if not (600 < T_C < 1300):
        return None, None, None, None, f"Putirka2016: T={T_C:.0f}°C"
    return T_C, 30.0, None, None, "Putirka (2016) Eq.5 (T only)"


# ── OLIVINE ─────────────────────────────────────────────────────────────────

def therm_putirka2008_ol_liq_eq4(ol, melt, enforce_kd=True, kd_tol=0.03):
    """
    Olivine-liquid Fe-Mg Kd test. No temperature is returned.

    The former "Eq.4" temperature expression gave about 1280-1290°C for any
    equilibrium pair from 5 to 28 wt% MgO melt (Eq.22 and Beattie span
    ~1130-1500°C), and Eq.4 itself could not be checked against Putirka (2008).
    """
    on = _norm_olivine(ol)
    mx = _melt_cat_frac(melt)
    Fe_ol = on['Fe'];  Mg_ol = on['Mg']
    if Mg_ol <= 0:
        return None, None, None, "P2008 Eq4: Mg_ol=0"
    X_FeO = mx.get('FeO', 0.0) + mx.get('Fe2O3', 0.0)
    X_MgO = mx.get('MgO', 0.0)
    if X_MgO <= 0 or X_FeO <= 0:
        return None, None, None, "P2008 Eq4: need melt FeO and MgO"
    Kd = (Fe_ol / Mg_ol) / (X_FeO / X_MgO)
    if enforce_kd and abs(Kd - 0.30) > kd_tol + 1e-9:
        return None, None, Kd, f"Kd={Kd:.3f} outside equilibrium (0.30±{kd_tol})"
    return None, None, Kd, "P2008 Eq4: temperature unavailable (equation unverified)"


def therm_putirka2008_ol_liq_eq22(ol, melt, P_kbar=P_ASSUMED_KBAR):
    """Putirka (2008) Eq.22 olivine-liquid thermometer.
    SEE ±29 °C for hydrous melts, ±45 °C for anhydrous."""
    # Thermobar T_Put2008_eq22:
    # https://github.com/PennyWieser/Thermobar/blob/main/src/Thermobar/olivine_liquid_olivine_spinel_thermometry.py
    pn = _cations(ol, ('Si', 'Ti', 'Al', 'Fet', 'Mn', 'Mg', 'Ca', 'Na', 'K'))
    x = _cat_frac(melt)
    if pn['Mg'] <= 0 or min(x['Si'], x['Mg'], x['Al']) <= 0:
        return None, None, "P2008 Eq22: need olivine MgO and melt SiO2, Al2O3, MgO"
    DMg = (pn['Mg'] / sum(pn.values())) / x['Mg']
    cnml = x['Mg'] + x['Fet'] + x['Ca'] + x['Mn']
    nf = 3.5 * np.log(1 - x['Al']) + 7 * np.log(1 - x['Ti'])
    P = 0.1 * P_kbar   # GPa
    T_C = ((15294.6 + 1318.8 * P + 2.48348 * P**2)
           / (8.048 + 2.8352 * np.log(DMg) + 2.097 * np.log(1.5 * cnml)
              + 2.575 * np.log(3 * x['Si']) - 1.41 * nf
              + 0.222 * melt.get('H2O', 0.0) + 0.5 * P))
    if not (800 < T_C < 2000):
        return None, None, f"P2008 Eq22: T={T_C:.0f}°C"
    err = 29.0 if melt.get('H2O', 0.0) > 0 else 45.0
    return T_C, err, f"Putirka (2008) Eq.22 (P={P_kbar:g} kbar assumed)"


def therm_beattie1993(ol, melt, P_kbar=P_ASSUMED_KBAR):
    """Beattie (1993) olivine-melt thermometer. SEE ±44°C (anhydrous)."""
    # Thermobar T_Beatt93_ol (returns kelvin):
    # https://github.com/PennyWieser/Thermobar/blob/main/src/Thermobar/olivine_liquid_olivine_spinel_thermometry.py
    pn = _cations(ol, ('Si', 'Ti', 'Al', 'Fet', 'Mn', 'Mg', 'Ca', 'Na', 'K'))
    x = _cat_frac(melt)
    if pn['Mg'] <= 0 or min(x['Si'], x['Mg'], x['Al']) <= 0:
        return None, None, "Beattie1993: need olivine MgO and melt SiO2, Al2O3, MgO"
    DMg = (pn['Mg'] / sum(pn.values())) / x['Mg']
    cnml = x['Mg'] + x['Fet'] + x['Ca'] + x['Mn']
    nf = 3.5 * np.log(1 - x['Al']) + 7 * np.log(1 - x['Ti'])
    den = (52.05 / 8.3144 + 2 * np.log(DMg) + 2 * np.log(1.5 * cnml)
           + 2 * np.log(3 * x['Si']) - nf)
    T_K = (113.1e3 / 8.3144
           + (0.1 * P_kbar * 1e9 - 1e5) * 4.11e-6 / 8.3144) / den
    T_C = T_K - 273.15
    if not (900 < T_C < 1900):
        return None, None, f"Beattie1993: T={T_C:.0f}°C"
    return T_C, 44.0, f"Beattie (1993) (P={P_kbar:g} kbar assumed)"


# ── GARNET ──────────────────────────────────────────────────────────────────

def therm_holdaway2001_grt_bt(grt, bt, P_kbar=5.0):
    """
    Holdaway garnet-biotite thermometer: no result is returned.

    The published model (Holdaway 2000, Am. Mineral. 85:881) needs biotite Al
    and Ti Margules terms and a garnet solution model; the former short
    expression had neither and was not that calibration.
    http://www.minsocam.org/msa/ammin/toc/Abstracts/2000_Abstracts/JA00_Abstracts/Holdaway_p881_00.pdf
    """
    return None, None, "Holdaway: no result (calibration not implemented)"


def therm_ravna2000_grt_cpx(grt, cpx, P_kbar=10.0):
    """Ravna (2000) garnet-clinopyroxene Fe2+-Mg thermometer.
    ±100 °C: the paper's statement for the experimental runs it was fitted to."""
    # Krogh Ravna (2000) J. Metamorph. Geol. 18:211, equation as printed in
    # https://scispace.com/pdf/the-garnet-clinopyroxene-fe2-mg-geothermometer-an-updated-fpkyzcgdml.pdf
    # and https://www.jgeosci.org/content/jgeosci.303_Yavuz.pdf (Eq.24)
    gn = _norm_garnet(grt);  cn = _norm_pyroxene(cpx)
    Fe_g = gn['Fe2'];  Mg_g = gn['Mg']
    Fe_c = cn['Fe2'];  Mg_c = cn['Mg']
    if min(Fe_g, Mg_g, Fe_c, Mg_c) <= 0:
        return None, None, "Ravna2000: need Fe and Mg in both minerals"
    Kd = (Fe_g / Mg_g) / (Fe_c / Mg_c)
    ca = gn['X_Grs'];  mn = gn['X_Sps'];  mgn = Mg_g / (Mg_g + Fe_g)
    num = (1939.9 + 3270 * ca - 1396 * ca**2 + 3319 * mn - 3535 * mn**2
           + 1105 * mgn - 3561 * mgn**2 + 2324 * mgn**3
           + 169.4 * (P_kbar / 10.0))
    denom = np.log(Kd) + 1.223
    if denom <= 0:
        return None, None, "Ravna2000: denom<=0"
    T_C = num / denom - 273.0
    if not (400 < T_C < 1200):
        return None, None, f"Ravna2000: T={T_C:.0f}°C"
    return T_C, 100.0, "Ravna (2000)"


def baro_gasp_holland_powell1990(grt, plag, T_C=600.0, polymorph='kyanite'):
    """
    Holland & Powell (1990) GASP barometer: not available.

    The earlier code inverted the equilibrium constant of
    3 An = Grs + 2 Al2SiO5 + Qtz and used a reaction volume about ten times
    too small (Koziol & Newton 1988 give about -6.2 to -6.6 J/bar,
    https://msaweb.org/AmMin/AM73/AM73_216.pdf). Its thermodynamic constants
    could not be checked, so no pressure is returned.
    """
    return None, None, "Holland & Powell (1990) GASP not implemented - no pressure"


def baro_gasp_newton_haselton1981(grt, plag, T_C=600.0, polymorph='kyanite'):
    """
    Newton & Haselton (1981) GASP barometer: not available.

    The earlier code inverted the equilibrium constant of
    3 An = Grs + 2 Al2SiO5 + Qtz and used a reaction volume about ten times
    too small (Koziol & Newton 1988 give about -6.2 to -6.6 J/bar,
    https://msaweb.org/AmMin/AM73/AM73_216.pdf). Its thermodynamic constants
    could not be checked, so no pressure is returned.
    """
    return None, None, "Newton & Haselton (1981) GASP not implemented - no pressure"


# ============================================================================
#  MONTE CARLO UNCERTAINTY PROPAGATION
# ============================================================================

def monte_carlo_pt(therm_func, baro_func, mineral1, mineral2=None,
                   melt=None, n_iter=1000, sigma_pct=1.0,
                   therm_kwargs=None, baro_kwargs=None):
    """
    Monte Carlo uncertainty propagation for any thermometer/barometer pair.
    Perturbs each oxide by Gaussian noise (sigma_pct % of value, min 0.1 wt%).
    Returns (T_mean, T_std, P_mean, P_std).
    """
    if therm_kwargs is None: therm_kwargs = {}
    if baro_kwargs  is None: baro_kwargs  = {}

    def perturb(analysis):
        out = {}
        oxides = ['SiO2','TiO2','Al2O3','Fe2O3','FeO','MnO','MgO',
                  'CaO','Na2O','K2O','Cr2O3','NiO','H2O','P2O5']
        for ox in oxides:
            val = analysis.get(ox, 0.0)
            if val > 0:
                sig = max(val * sigma_pct / 100.0, 0.1)
                out[ox] = max(0.0, np.random.normal(val, sig))
            else:
                out[ox] = val
        for k, v in analysis.items():
            if k not in out:
                out[k] = v
        return out

    T_vals = [];  P_vals = []
    for _ in range(n_iter):
        m1 = perturb(mineral1)
        m2 = perturb(mineral2) if mineral2 is not None else None
        ml = perturb(melt)     if melt     is not None else None
        try:
            args_t = [m1]
            if m2 is not None: args_t.append(m2)
            if ml is not None: args_t.append(ml)
            t_res = therm_func(*args_t, **therm_kwargs)
            T_C   = t_res[0] if t_res[0] is not None else None

            if T_C is not None and baro_func is not None:
                args_b = [m1]
                if m2 is not None: args_b.append(m2)
                if ml is not None: args_b.append(ml)
                bk = dict(baro_kwargs)
                if 'T_C' in baro_func.__code__.co_varnames:
                    bk['T_C'] = T_C
                b_res = baro_func(*args_b, **bk)
                P_kbar = b_res[0] if b_res[0] is not None else None
                if P_kbar is not None:
                    P_vals.append(P_kbar)
            if T_C is not None:
                T_vals.append(T_C)
        except Exception:
            pass

    T_mean = np.mean(T_vals)  if T_vals else None
    T_std  = np.std(T_vals)   if T_vals else None
    P_mean = np.mean(P_vals)  if P_vals else None
    P_std  = np.std(P_vals)   if P_vals else None
    return T_mean, T_std, P_mean, P_std


# ============================================================================
#  MAIN PLUGIN CLASS
# ============================================================================

class ThermobarometrySuitePlugin:
    """
    Thermobarometry Suite v2.0 — Publication-Grade P-T Estimation
    Pyroxene · Feldspar · Amphibole · Olivine · Garnet
    """

    def __init__(self, main_app):
        self.app     = main_app
        self.window  = None
        self.samples = []
        self.pt_results = []

        self.mineral_analyses = {
            'cpx': [], 'opx': [], 'plag': [], 'kfs': [],
            'amph': [], 'ol': [], 'grt': [], 'bt': [], 'melt': []
        }

        # ── UI VARIABLES ──
        self.mineral_type_var = tk.StringVar(value="cpx")

        # Pyroxene
        self.px_therm_var      = tk.StringVar(value="two_px_bkn")
        self.px_baro_var       = tk.StringVar(value="cpx_nimis")
        self.px_P_var          = tk.DoubleVar(value=10.0)

        # Feldspar
        self.fsp_therm_var     = tk.StringVar(value="plag_liq")
        self.fsp_hygro_var     = tk.BooleanVar(value=True)
        self.fsp_two_fsp_var   = tk.BooleanVar(value=False)

        # Amphibole
        self.amph_cal_var      = tk.StringVar(value="ridolfi2010")

        # Olivine
        self.ol_therm_var      = tk.StringVar(value="eq4")
        self.ol_kd_var         = tk.BooleanVar(value=True)
        self.ol_kd_tol_var     = tk.DoubleVar(value=0.03)

        # Garnet
        self.grt_therm_var     = tk.StringVar(value="grt_bt_holdaway")
        self.grt_baro_var      = tk.StringVar(value="gasp_hp")
        self.grt_P_var         = tk.DoubleVar(value=5.0)
        self.grt_poly_var      = tk.StringVar(value="kyanite")

        # Monte Carlo
        self.mc_iter_var       = tk.IntVar(value=500)
        self.mc_sigma_var      = tk.DoubleVar(value=1.0)
        self.mc_enable_var     = tk.BooleanVar(value=False)

        self.status_var        = tk.StringVar(value="Ready")
        self.progress          = None
        self.notebook          = None

        self._check_dependencies()

    def _check_dependencies(self):
        missing = []
        if not HAS_MATPLOTLIB: missing.append("matplotlib")
        if not HAS_SCIPY:      missing.append("scipy")
        self.dependencies_met = len(missing) == 0
        self.missing_deps     = missing

    def _sf(self, v):
        """Safe float."""
        if v is None or v == '': return None
        try: return float(v)
        except: return None

    # ────────────────────────────────────────────────────────────────────────
    def _load_from_main_app(self):
        if not hasattr(self.app, 'samples') or not self.app.samples:
            return False
        self.samples = self.app.samples
        for k in self.mineral_analyses:
            self.mineral_analyses[k] = []

        oxides = ['SiO2','TiO2','Al2O3','Fe2O3','FeO','MnO','MgO',
                  'CaO','Na2O','K2O','P2O5','Cr2O3','NiO','H2O','F','Cl']
        patterns = {
            'cpx':  ['cpx','clinopyroxene','augite','diopside','hedenbergite'],
            'opx':  ['opx','orthopyroxene','enstatite','hypersthene','bronzite'],
            'plag': ['plag','plagioclase','andesine','labradorite','bytownite','oligoclase','albite'],
            'kfs':  ['kfs','k-feldspar','sanidine','orthoclase','microcline','adularia'],
            'amph': ['amph','amphibole','hornblende','actinolite','tremolite','pargasite','kaersutite'],
            'ol':   ['ol','olivine','forsterite','fayalite','chrysolite'],
            'grt':  ['grt','garnet','almandine','pyrope','grossular','spessartine','andradite'],
            'bt':   ['bt','biotite','phlogopite','annite'],
            'melt': ['melt','glass','matrix','groundmass','quenched'],
        }

        for idx, sample in enumerate(self.samples):
            if not isinstance(sample, dict): continue
            sid   = sample.get('Sample_ID', f'S{idx:04d}')
            phase = str(sample.get('Phase', sample.get('Mineral', ''))).lower()
            mtype = None
            for mt, pats in patterns.items():
                if any(p in phase for p in pats):
                    mtype = mt; break

            analysis = {'sample_id': sid}
            for ox in oxides:
                for col in sample:
                    if ox.lower() in col.lower() or col == ox:
                        v = self._sf(sample[col])
                        if v is not None:
                            analysis[ox] = v
                        break

            if mtype and mtype in self.mineral_analyses:
                self.mineral_analyses[mtype].append(analysis)

        self._update_ui_counts()
        total = sum(len(v) for v in self.mineral_analyses.values())
        return total > 0

    def _update_ui_counts(self):
        counts = {k: len(v) for k, v in self.mineral_analyses.items()}
        labels = {
            'px_count_label':   f"CPX: {counts['cpx']} | OPX: {counts['opx']}",
            'fsp_count_label':  f"Plag: {counts['plag']} | Kfs: {counts['kfs']}",
            'amph_count_label': f"Amphibole: {counts['amph']}",
            'ol_count_label':   f"Olivine: {counts['ol']} | Melt: {counts['melt']}",
            'grt_count_label':  f"Grt: {counts['grt']} | Bt: {counts['bt']} | CPX: {counts['cpx']}",
        }
        for attr, txt in labels.items():
            if hasattr(self, attr):
                getattr(self, attr).config(text=txt)

    # ────────────────────────────────────────────────────────────────────────
    #  CALCULATION DISPATCHERS
    # ────────────────────────────────────────────────────────────────────────

    def _calc_pyroxene(self):
        results = []
        cpx_list  = self.mineral_analyses['cpx']
        opx_list  = self.mineral_analyses['opx']
        melt_list = self.mineral_analyses['melt']
        if not cpx_list:
            return "No clinopyroxene data loaded"
        P = self.px_P_var.get()
        therm = self.px_therm_var.get()
        baro  = self.px_baro_var.get()

        for cpx in cpx_list:
            sid = cpx.get('sample_id', '?')

            if therm == "two_px_bkn":
                for opx in opx_list:
                    if opx.get('sample_id') == sid:
                        T, Te, lbl = therm_bkn_two_px(cpx, opx, P)
                        if T:
                            r = {'sample_id': sid, 'mineral': 'cpx+opx',
                                 'T_C': T, 'T_err': Te, 'method': lbl}
                            _flag_kd(r, kd_cpx_opx(cpx, opx))
                            results.append(r)

            elif therm == "two_px_p2003":
                for opx in opx_list:
                    if opx.get('sample_id') == sid:
                        T, Te, lbl = therm_putirka2003_two_px(cpx, opx, P)
                        if T:
                            r = {'sample_id': sid, 'mineral': 'cpx+opx',
                                 'T_C': T, 'T_err': Te, 'method': lbl}
                            _flag_kd(r, kd_cpx_opx(cpx, opx))
                            results.append(r)

            elif therm == "cpx_liq":
                for melt in melt_list:
                    if melt.get('sample_id') == sid:
                        T, Te, lbl = therm_putirka2008_cpx_liq(cpx, melt, P)
                        if T:
                            r = {'sample_id': sid, 'mineral': 'cpx',
                                 'T_C': T, 'T_err': Te, 'method': lbl}
                            if baro == "cpx_nimis":
                                Pb, Pe, bl = baro_nimis_taylor_cpx(cpx, T)
                                if Pb:
                                    r['P_kbar'] = Pb; r['P_err'] = Pe
                                else:
                                    r['method'] = f"{lbl}; {bl}"
                            _flag_kd(r, kd_cpx_liq(cpx, melt))
                            results.append(r)

        if self.mc_enable_var.get() and results:
            self._run_mc_pyroxene(results)
        return results

    def _calc_feldspar(self):
        results   = []
        plag_list = self.mineral_analyses['plag']
        kfs_list  = self.mineral_analyses['kfs']
        melt_list = self.mineral_analyses['melt']
        therm     = self.fsp_therm_var.get()

        if therm == "plag_liq":
            if not plag_list:
                return "No plagioclase data"
            if not melt_list:
                return "No melt data"
            for plag in plag_list:
                sid = plag.get('sample_id', '?')
                for melt in melt_list:
                    if melt.get('sample_id') == sid:
                        T, Te, lbl = therm_putirka2008_plag_liq(plag, melt)
                        if T:
                            r = {'sample_id': sid, 'mineral': 'plag',
                                 'T_C': T, 'T_err': Te, 'method': lbl}
                            if self.fsp_hygro_var.get():
                                H, He, hl = hygro_waters_lange_2015(plag, melt, T)
                                if H is not None:
                                    r['H2O_wt'] = H; r['H2O_err'] = He
                            _flag_kd(r, kd_plag_liq(plag, melt, T))
                            results.append(r)

        elif therm == "two_fsp":
            if not plag_list or not kfs_list:
                return "Need both plagioclase and alkali feldspar"
            for plag in plag_list:
                sid = plag.get('sample_id', '?')
                for kfs in kfs_list:
                    if kfs.get('sample_id') == sid:
                        T, Te, lbl = therm_elkins_grove_two_fsp(plag, kfs)
                        if T:
                            results.append({'sample_id': sid, 'mineral': 'plag+kfs',
                                            'T_C': T, 'T_err': Te, 'method': lbl})

        return results if results else "No results (check sample IDs match)"

    def _calc_amphibole(self):
        results   = []
        amph_list = self.mineral_analyses['amph']
        if not amph_list:
            return "No amphibole data"
        cal = self.amph_cal_var.get()

        for amph in amph_list:
            sid = amph.get('sample_id', '?')
            if cal == "ridolfi2010":
                T, Te, P, Pe, lbl = therm_baro_ridolfi2010(amph)
            elif cal == "ridolfi2012":
                T, Te, P, Pe, lbl = therm_baro_ridolfi_renzulli2012(amph)
            elif cal == "putirka2016":
                T, Te, P, Pe, lbl = therm_baro_putirka2016(amph)
            else:
                T, Te, P, Pe, lbl = therm_baro_ridolfi2010(amph)

            if T:
                r = {'sample_id': sid, 'mineral': 'amph',
                     'T_C': T, 'T_err': Te, 'method': lbl}
                if P:
                    r['P_kbar'] = P; r['P_err'] = Pe

                # Mutch barometer as supplement
                Pb, Pe2, bl = baro_mutch2016(amph)
                if Pb:
                    r['P_mutch'] = Pb

                results.append(r)

        return results if results else "No amphibole results"

    def _calc_olivine(self):
        results  = []
        ol_list  = self.mineral_analyses['ol']
        melt_list= self.mineral_analyses['melt']
        if not ol_list:   return "No olivine data"
        if not melt_list: return "No melt data"
        therm    = self.ol_therm_var.get()
        kd_on    = self.ol_kd_var.get()
        kd_tol   = self.ol_kd_tol_var.get()

        for ol in ol_list:
            sid = ol.get('sample_id', '?')
            for melt in melt_list:
                if melt.get('sample_id') != sid:
                    continue

                if therm == "eq4":
                    T, Te, Kd, lbl = therm_putirka2008_ol_liq_eq4(
                        ol, melt, enforce_kd=kd_on, kd_tol=kd_tol)
                    if T:
                        results.append({'sample_id': sid, 'mineral': 'ol',
                                        'T_C': T, 'T_err': Te,
                                        'Kd': Kd, 'method': lbl})
                elif therm in ("eq22", "beattie"):
                    fn = (therm_putirka2008_ol_liq_eq22 if therm == "eq22"
                          else therm_beattie1993)
                    T, Te, lbl = fn(ol, melt)
                    if T:
                        r = {'sample_id': sid, 'mineral': 'ol',
                             'T_C': T, 'T_err': Te, 'method': lbl}
                        if kd_on:
                            kd = therm_putirka2008_ol_liq_eq4(
                                ol, melt, enforce_kd=False)[2]
                            if kd is not None:
                                _flag_kd(r, (kd, abs(kd - 0.30) <= kd_tol + 1e-9))
                        results.append(r)

        if not results and therm == "eq4":
            return ("Putirka (2008) Eq.4 temperature is unavailable (unverified). "
                    "Use Eq.22 or Beattie (1993).")
        return results if results else "No olivine results (check Kd or sample IDs)"

    def _calc_garnet(self):
        results   = []
        grt_list  = self.mineral_analyses['grt']
        bt_list   = self.mineral_analyses['bt']
        cpx_list  = self.mineral_analyses['cpx']
        plag_list = self.mineral_analyses['plag']
        if not grt_list:
            return "No garnet data"
        therm = self.grt_therm_var.get()
        baro  = self.grt_baro_var.get()
        P0    = self.grt_P_var.get()
        poly  = self.grt_poly_var.get()

        for grt in grt_list:
            sid = grt.get('sample_id', '?')
            T, Te, lbl_t = None, None, None

            if therm == "grt_bt_holdaway":
                for bt in bt_list:
                    if bt.get('sample_id') == sid:
                        T, Te, lbl_t = therm_holdaway2001_grt_bt(grt, bt, P0)
                        break
            elif therm == "grt_cpx_ravna":
                for cpx in cpx_list:
                    if cpx.get('sample_id') == sid:
                        T, Te, lbl_t = therm_ravna2000_grt_cpx(grt, cpx, P0)
                        break

            if T is None:
                continue

            r = {'sample_id': sid, 'mineral': 'grt',
                 'T_C': T, 'T_err': Te, 'method': lbl_t}

            # Barometry — iterate once with T
            for plag in plag_list:
                if plag.get('sample_id') == sid:
                    if baro == "gasp_hp":
                        Pb, Pe, bl = baro_gasp_holland_powell1990(grt, plag, T, poly)
                    else:
                        Pb, Pe, bl = baro_gasp_newton_haselton1981(grt, plag, T, poly)
                    if not Pb:
                        r['method'] = f"{lbl_t}; {bl}"
                    if Pb:
                        r['P_kbar'] = Pb; r['P_err'] = Pe
                        # One P-T iteration — re-run thermometer at new P
                        if therm == "grt_bt_holdaway":
                            for bt in bt_list:
                                if bt.get('sample_id') == sid:
                                    T2, Te2, _ = therm_holdaway2001_grt_bt(grt, bt, Pb)
                                    if T2:
                                        r['T_C'] = T2; r['T_err'] = Te2
                        elif therm == "grt_cpx_ravna":
                            for cpx in cpx_list:
                                if cpx.get('sample_id') == sid:
                                    T2, Te2, _ = therm_ravna2000_grt_cpx(grt, cpx, Pb)
                                    if T2:
                                        r['T_C'] = T2; r['T_err'] = Te2
                    break

            results.append(r)
        if not results and therm == "grt_bt_holdaway":
            return ("Holdaway garnet-biotite thermometer: no result available "
                    "(calibration not implemented). Use Grt-Cpx Ravna (2000).")
        return results if results else "No garnet P-T results"

    def _run_mc_pyroxene(self, results):
        """Overwrite T_err/P_err with Monte Carlo values for pyroxene results."""
        n = self.mc_iter_var.get()
        s = self.mc_sigma_var.get()
        for r in results:
            sid    = r.get('sample_id')
            cpx_d  = next((c for c in self.mineral_analyses['cpx']
                            if c.get('sample_id') == sid), None)
            opx_d  = next((o for o in self.mineral_analyses['opx']
                            if o.get('sample_id') == sid), None)
            melt_d = next((m for m in self.mineral_analyses['melt']
                            if m.get('sample_id') == sid), None)
            if cpx_d is None:
                continue
            # perturb the same thermometer that produced the result
            choice = self.px_therm_var.get()
            therm_fn = {"two_px_bkn": therm_bkn_two_px,
                        "two_px_p2003": therm_putirka2003_two_px}.get(
                            choice, therm_putirka2008_cpx_liq)
            min2  = melt_d if choice == "cpx_liq" else opx_d
            Tm, Ts, Pm, Ps = monte_carlo_pt(
                therm_fn, None, cpx_d, min2, None, n, s,
                therm_kwargs={'P_kbar': self.px_P_var.get()})
            if Ts: r['T_err'] = Ts
            if Ps: r['P_err'] = Ps

    # ────────────────────────────────────────────────────────────────────────
    #  PLOTTING
    # ────────────────────────────────────────────────────────────────────────

    def _plot_pt(self, ax, results, title="P-T Estimates"):
        ax.cla()
        if not results:
            ax.text(0.5, 0.5, "No results", ha='center', va='center',
                    transform=ax.transAxes, fontsize=11, color='gray')
            ax.set_xlabel("T (°C)"); ax.set_ylabel("P (kbar)")
            return

        colors = plt.cm.tab10(np.linspace(0, 0.9, max(len(results), 1)))
        t_all  = [r['T_C'] for r in results if 'T_C' in r]
        p_all  = [r.get('P_kbar') for r in results if r.get('P_kbar')]

        for i, r in enumerate(results):
            T   = r.get('T_C');   Te = r.get('T_err', 30)
            P   = r.get('P_kbar', 0); Pe = r.get('P_err', 0)
            sid = r.get('sample_id', '')
            col = colors[i % len(colors)]

            if P and P > 0:
                ax.errorbar(T, P, xerr=Te, yerr=Pe,
                            fmt='o', color=col, capsize=4,
                            markersize=7, alpha=0.85,
                            label=f"{sid} [{r.get('mineral','')}]")
                # Error ellipse
                if Te and Pe:
                    ell = Ellipse((T, P), width=2*Te, height=2*Pe,
                                  angle=0, color=col, alpha=0.12, zorder=0)
                    ax.add_patch(ell)
            else:
                ax.axvline(T, color=col, alpha=0.4, linestyle='--', linewidth=1)
                ax.scatter([T], [0.5], s=60, marker='v', color=col, zorder=5,
                           label=f"{sid} [{r.get('mineral','')}]")

        ax.set_xlabel("Temperature (°C)", fontsize=9)
        ax.set_ylabel("Pressure (kbar)", fontsize=9)
        ax.set_title(title, fontsize=9, fontweight='bold')
        ax.grid(True, alpha=0.25, linestyle=':')
        if p_all:
            ax.invert_yaxis()
        if len(results) <= 8:
            ax.legend(fontsize=7, loc='best')
        ax.tick_params(labelsize=8)

    # ────────────────────────────────────────────────────────────────────────
    #  UI CONSTRUCTION
    # ────────────────────────────────────────────────────────────────────────

    def open_window(self):
        if self.window and self.window.winfo_exists():
            self.window.lift()
            self._load_from_main_app()
            return
        if not self.dependencies_met:
            messagebox.showerror("Missing",
                f"Install: {', '.join(self.missing_deps)}")
            return
        self.window = tk.Toplevel(self.app.root)
        self.window.title("🌡️ Thermobarometry Suite v2.0")
        self.window.geometry("1150x680")
        self._build_ui()
        loaded = self._load_from_main_app()
        self.status_var.set(f"✅ Data loaded" if loaded else "ℹ️ No mineral data — add Phase/Mineral column")
        self.window.transient(self.app.root)
        self.window.lift()

    def _build_ui(self):
        # ── header ──
        hdr = tk.Frame(self.window, bg="#922b21", height=38)
        hdr.pack(fill=tk.X)
        hdr.pack_propagate(False)
        tk.Label(hdr, text="🌡️  Thermobarometry Suite v2.0",
                 font=("Arial", 13, "bold"), bg="#922b21", fg="white").pack(side=tk.LEFT, padx=10)
        tk.Label(hdr, text="Pyroxene · Feldspar · Amphibole · Olivine · Garnet",
                 font=("Arial", 8), bg="#922b21", fg="#f5b7b1").pack(side=tk.LEFT)

        # ── reload button ──
        tk.Button(hdr, text="↺ Reload Data", font=("Arial", 8),
                  bg="#641e16", fg="white", relief=tk.FLAT,
                  command=self._reload).pack(side=tk.RIGHT, padx=8, pady=5)

        # ── MC controls (compact, top-right) ──
        mc_f = tk.Frame(hdr, bg="#922b21")
        mc_f.pack(side=tk.RIGHT, padx=10)
        tk.Checkbutton(mc_f, text="Monte Carlo", variable=self.mc_enable_var,
                       bg="#922b21", fg="white", activebackground="#922b21",
                       selectcolor="#641e16", font=("Arial", 8)).pack(side=tk.LEFT)
        tk.Label(mc_f, text="n=", bg="#922b21", fg="white",
                 font=("Arial", 8)).pack(side=tk.LEFT)
        tk.Spinbox(mc_f, from_=100, to=10000, increment=100,
                   textvariable=self.mc_iter_var, width=5,
                   font=("Arial", 8)).pack(side=tk.LEFT, padx=2)

        # ── notebook ──
        self.notebook = ttk.Notebook(self.window)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)

        self._tab_pyroxene()
        self._tab_feldspar()
        self._tab_amphibole()
        self._tab_olivine()
        self._tab_garnet()
        self._tab_results()

        # ── status bar ──
        sb = tk.Frame(self.window, bg="#2c3e50", height=22)
        sb.pack(fill=tk.X, side=tk.BOTTOM)
        sb.pack_propagate(False)
        tk.Label(sb, textvariable=self.status_var,
                 font=("Arial", 8), bg="#2c3e50", fg="white").pack(side=tk.LEFT, padx=8)
        self.progress = ttk.Progressbar(sb, mode='indeterminate', length=100)
        self.progress.pack(side=tk.RIGHT, padx=6)

    def _reload(self):
        loaded = self._load_from_main_app()
        self.status_var.set("✅ Data reloaded" if loaded else "⚠️ No mineral data found")

    # ── shared tab layout helper ──
    def _make_tab_panes(self, tab_name, icon):
        tab = tk.Frame(self.notebook, bg="white")
        self.notebook.add(tab, text=f"{icon} {tab_name}")
        paned = tk.PanedWindow(tab, orient=tk.HORIZONTAL, sashwidth=4,
                                bg="#ddd", sashrelief=tk.FLAT)
        paned.pack(fill=tk.BOTH, expand=True)
        left = tk.Frame(paned, bg="#f2f3f4", width=270)
        paned.add(left, width=270, minsize=230)
        right = tk.Frame(paned, bg="white")
        paned.add(right, minsize=400)
        return tab, left, right

    def _make_plot(self, parent):
        fig = plt.Figure(figsize=(6, 5), dpi=88)
        fig.patch.set_facecolor('white')
        ax  = fig.add_subplot(111)
        ax.set_facecolor('#fdfefe')
        canvas  = FigureCanvasTkAgg(fig, parent)
        canvas.draw()
        canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)
        tb_f = tk.Frame(parent, height=22)
        tb_f.pack(fill=tk.X)
        NavigationToolbar2Tk(canvas, tb_f).update()
        return fig, ax, canvas

    # ────────── TAB 1: PYROXENE ──────────────────────────────────────────────
    def _tab_pyroxene(self):
        tab, left, right = self._make_tab_panes("Pyroxene", "🔮")

        s = tk.LabelFrame(left, text="📊 Data", bg="#f2f3f4", pady=3, padx=5)
        s.pack(fill=tk.X, padx=6, pady=4)
        self.px_count_label = tk.Label(s, text="CPX: 0 | OPX: 0",
                                        font=("Arial", 8), bg="#f2f3f4")
        self.px_count_label.pack(anchor=tk.W)

        tf = tk.LabelFrame(left, text="🌡️ Thermometer", bg="#f2f3f4", pady=3, padx=5)
        tf.pack(fill=tk.X, padx=6, pady=2)
        opts = [("Two-pyroxene BKN (1990)",           "two_px_bkn"),
                ("Two-pyroxene Putirka (2008) Eq.36",  "two_px_p2003"),
                ("Cpx-liquid Putirka (2008) Eq.33",   "cpx_liq")]
        for txt, val in opts:
            tk.Radiobutton(tf, text=txt, variable=self.px_therm_var,
                           value=val, bg="#f2f3f4",
                           font=("Arial", 8)).pack(anchor=tk.W)

        bf = tk.LabelFrame(left, text="⚖️ Barometer", bg="#f2f3f4", pady=3, padx=5)
        bf.pack(fill=tk.X, padx=6, pady=2)
        tk.Radiobutton(bf, text="Nimis & Taylor (2000) cpx-only",
                       variable=self.px_baro_var, value="cpx_nimis",
                       bg="#f2f3f4", font=("Arial", 8)).pack(anchor=tk.W)
        tk.Radiobutton(bf, text="None (T only)",
                       variable=self.px_baro_var, value="none",
                       bg="#f2f3f4", font=("Arial", 8)).pack(anchor=tk.W)

        pf = tk.LabelFrame(left, text="Initial P (kbar)", bg="#f2f3f4", pady=3, padx=5)
        pf.pack(fill=tk.X, padx=6, pady=2)
        tk.Scale(pf, from_=0, to=60, resolution=1, orient=tk.HORIZONTAL,
                 variable=self.px_P_var, bg="#f2f3f4", length=180).pack(fill=tk.X)

        tk.Button(left, text="🧮  Calculate",
                  command=lambda: self._run("px"),
                  bg="#7d6608", fg="white", font=("Arial", 10, "bold"),
                  height=2, relief=tk.FLAT).pack(fill=tk.X, padx=6, pady=8)

        self.px_fig, self.px_ax, self.px_canvas = self._make_plot(right)
        self._plot_pt(self.px_ax, [], "Pyroxene P-T")
        self.px_canvas.draw()

    # ────────── TAB 2: FELDSPAR ──────────────────────────────────────────────
    def _tab_feldspar(self):
        tab, left, right = self._make_tab_panes("Feldspar", "🟡")

        s = tk.LabelFrame(left, text="📊 Data", bg="#f2f3f4", pady=3, padx=5)
        s.pack(fill=tk.X, padx=6, pady=4)
        self.fsp_count_label = tk.Label(s, text="Plag: 0 | Kfs: 0",
                                         font=("Arial", 8), bg="#f2f3f4")
        self.fsp_count_label.pack(anchor=tk.W)

        tf = tk.LabelFrame(left, text="🌡️ Thermometer", bg="#f2f3f4", pady=3, padx=5)
        tf.pack(fill=tk.X, padx=6, pady=2)
        tk.Radiobutton(tf, text="Plag-liquid Putirka (2008) Eq.23",
                       variable=self.fsp_therm_var, value="plag_liq",
                       bg="#f2f3f4", font=("Arial", 8)).pack(anchor=tk.W)
        tk.Radiobutton(tf, text="Two-feldspar Elkins & Grove (1990)",
                       variable=self.fsp_therm_var, value="two_fsp",
                       bg="#f2f3f4", font=("Arial", 8)).pack(anchor=tk.W)

        of = tk.LabelFrame(left, text="⚗️ Options", bg="#f2f3f4", pady=3, padx=5)
        of.pack(fill=tk.X, padx=6, pady=2)
        tk.Checkbutton(of, text="Waters & Lange (2015) hygrometer",
                       variable=self.fsp_hygro_var, bg="#f2f3f4",
                       font=("Arial", 8)).pack(anchor=tk.W)

        tk.Button(left, text="🧮  Calculate",
                  command=lambda: self._run("fsp"),
                  bg="#7d6608", fg="white", font=("Arial", 10, "bold"),
                  height=2, relief=tk.FLAT).pack(fill=tk.X, padx=6, pady=8)

        self.fsp_fig, self.fsp_ax, self.fsp_canvas = self._make_plot(right)
        self._plot_pt(self.fsp_ax, [], "Feldspar T")
        self.fsp_canvas.draw()

    # ────────── TAB 3: AMPHIBOLE ─────────────────────────────────────────────
    def _tab_amphibole(self):
        tab, left, right = self._make_tab_panes("Amphibole", "🟤")

        s = tk.LabelFrame(left, text="📊 Data", bg="#f2f3f4", pady=3, padx=5)
        s.pack(fill=tk.X, padx=6, pady=4)
        self.amph_count_label = tk.Label(s, text="Amphibole: 0",
                                          font=("Arial", 8), bg="#f2f3f4")
        self.amph_count_label.pack(anchor=tk.W)

        cf = tk.LabelFrame(left, text="📐 Calibration", bg="#f2f3f4", pady=3, padx=5)
        cf.pack(fill=tk.X, padx=6, pady=2)
        cals = [
            ("Ridolfi et al. (2010)  ±22°C/±14-33% P",      "ridolfi2010"),
            ("Ridolfi & Renzulli (2012)  ±23.5°C/±11.5% P",  "ridolfi2012"),
            ("Putirka (2016) Eq.5  ±30°C (T only)",       "putirka2016"),
        ]
        for txt, val in cals:
            tk.Radiobutton(cf, text=txt, variable=self.amph_cal_var,
                           value=val, bg="#f2f3f4",
                           font=("Arial", 8)).pack(anchor=tk.W)

        nf = tk.Frame(left, bg="#f2f3f4")
        nf.pack(fill=tk.X, padx=6, pady=4)
        tk.Label(nf, text="ℹ️ Mutch (2016) barometer also\ncomputed as cross-check.",
                 bg="#f2f3f4", fg="#555", font=("Arial", 7),
                 justify=tk.LEFT).pack(anchor=tk.W)

        tk.Button(left, text="🧮  Calculate",
                  command=lambda: self._run("amph"),
                  bg="#7d6608", fg="white", font=("Arial", 10, "bold"),
                  height=2, relief=tk.FLAT).pack(fill=tk.X, padx=6, pady=8)

        self.amph_fig, self.amph_ax, self.amph_canvas = self._make_plot(right)
        self._plot_pt(self.amph_ax, [], "Amphibole P-T")
        self.amph_canvas.draw()

    # ────────── TAB 4: OLIVINE ───────────────────────────────────────────────
    def _tab_olivine(self):
        tab, left, right = self._make_tab_panes("Olivine", "🟢")

        s = tk.LabelFrame(left, text="📊 Data", bg="#f2f3f4", pady=3, padx=5)
        s.pack(fill=tk.X, padx=6, pady=4)
        self.ol_count_label = tk.Label(s, text="Olivine: 0 | Melt: 0",
                                        font=("Arial", 8), bg="#f2f3f4")
        self.ol_count_label.pack(anchor=tk.W)

        tf = tk.LabelFrame(left, text="🌡️ Thermometer", bg="#f2f3f4", pady=3, padx=5)
        tf.pack(fill=tk.X, padx=6, pady=2)
        opts = [("Putirka (2008) Eq.4  Kd test only (no T)", "eq4"),
                ("Putirka (2008) Eq.22  Fo-based  ±29/45°C", "eq22"),
                ("Beattie (1993)  ±44°C",                  "beattie")]
        for txt, val in opts:
            tk.Radiobutton(tf, text=txt, variable=self.ol_therm_var,
                           value=val, bg="#f2f3f4",
                           font=("Arial", 8)).pack(anchor=tk.W)

        kf = tk.LabelFrame(left, text="⚖️ Kd Equilibrium Filter", bg="#f2f3f4", pady=3, padx=5)
        kf.pack(fill=tk.X, padx=6, pady=2)
        tk.Checkbutton(kf, text="Apply Fe-Mg Kd test  (Kd = 0.30±tol)",
                       variable=self.ol_kd_var, bg="#f2f3f4",
                       font=("Arial", 8)).pack(anchor=tk.W)
        tk.Label(kf, text="Tolerance:", bg="#f2f3f4", font=("Arial", 8)).pack(anchor=tk.W)
        tk.Scale(kf, from_=0.01, to=0.15, resolution=0.01, orient=tk.HORIZONTAL,
                 variable=self.ol_kd_tol_var, bg="#f2f3f4", length=170).pack(fill=tk.X)

        tk.Button(left, text="🧮  Calculate",
                  command=lambda: self._run("ol"),
                  bg="#7d6608", fg="white", font=("Arial", 10, "bold"),
                  height=2, relief=tk.FLAT).pack(fill=tk.X, padx=6, pady=8)

        self.ol_fig, self.ol_ax, self.ol_canvas = self._make_plot(right)
        self._plot_pt(self.ol_ax, [], "Olivine T")
        self.ol_canvas.draw()

    # ────────── TAB 5: GARNET ────────────────────────────────────────────────
    def _tab_garnet(self):
        tab, left, right = self._make_tab_panes("Garnet", "🔴")

        s = tk.LabelFrame(left, text="📊 Data", bg="#f2f3f4", pady=3, padx=5)
        s.pack(fill=tk.X, padx=6, pady=4)
        self.grt_count_label = tk.Label(s, text="Grt: 0 | Bt: 0 | CPX: 0",
                                         font=("Arial", 8), bg="#f2f3f4")
        self.grt_count_label.pack(anchor=tk.W)

        tf = tk.LabelFrame(left, text="🌡️ Thermometer", bg="#f2f3f4", pady=3, padx=5)
        tf.pack(fill=tk.X, padx=6, pady=2)
        tk.Radiobutton(tf, text="Grt-Bt  Holdaway (unavailable)",
                       variable=self.grt_therm_var, value="grt_bt_holdaway",
                       bg="#f2f3f4", font=("Arial", 8)).pack(anchor=tk.W)
        tk.Radiobutton(tf, text="Grt-Cpx  Ravna (2000)  ±100°C",
                       variable=self.grt_therm_var, value="grt_cpx_ravna",
                       bg="#f2f3f4", font=("Arial", 8)).pack(anchor=tk.W)

        bf = tk.LabelFrame(left, text="⚖️ Barometer (GASP)", bg="#f2f3f4", pady=3, padx=5)
        bf.pack(fill=tk.X, padx=6, pady=2)
        tk.Radiobutton(bf, text="Holland & Powell (1990)",
                       variable=self.grt_baro_var, value="gasp_hp",
                       bg="#f2f3f4", font=("Arial", 8)).pack(anchor=tk.W)
        tk.Radiobutton(bf, text="Newton & Haselton (1981)",
                       variable=self.grt_baro_var, value="gasp_nh",
                       bg="#f2f3f4", font=("Arial", 8)).pack(anchor=tk.W)

        pf = tk.LabelFrame(left, text="Al₂SiO₅ polymorph", bg="#f2f3f4", pady=3, padx=5)
        pf.pack(fill=tk.X, padx=6, pady=2)
        for txt in ["kyanite", "sillimanite", "andalusite"]:
            tk.Radiobutton(pf, text=txt.capitalize(), variable=self.grt_poly_var,
                           value=txt, bg="#f2f3f4",
                           font=("Arial", 8)).pack(anchor=tk.W)

        ip = tk.LabelFrame(left, text="Initial P (kbar)", bg="#f2f3f4", pady=3, padx=5)
        ip.pack(fill=tk.X, padx=6, pady=2)
        tk.Scale(ip, from_=0, to=25, resolution=1, orient=tk.HORIZONTAL,
                 variable=self.grt_P_var, bg="#f2f3f4", length=180).pack(fill=tk.X)

        tk.Button(left, text="🧮  Calculate (with P-T iteration)",
                  command=lambda: self._run("grt"),
                  bg="#7d6608", fg="white", font=("Arial", 10, "bold"),
                  height=2, relief=tk.FLAT).pack(fill=tk.X, padx=6, pady=8)

        self.grt_fig, self.grt_ax, self.grt_canvas = self._make_plot(right)
        self._plot_pt(self.grt_ax, [], "Garnet P-T")
        self.grt_canvas.draw()

    # ────────── TAB 6: RESULTS ───────────────────────────────────────────────
    def _tab_results(self):
        tab = tk.Frame(self.notebook, bg="white")
        self.notebook.add(tab, text="📊 Results")

        # stats bar
        sf = tk.LabelFrame(tab, text="Summary", padx=6, pady=4)
        sf.pack(fill=tk.X, padx=8, pady=4)
        self.stats_text = tk.Text(sf, height=3, font=("Courier", 8),
                                   relief=tk.FLAT, bg="#fdfefe")
        self.stats_text.pack(fill=tk.X)

        # tree
        fr = tk.Frame(tab)
        fr.pack(fill=tk.BOTH, expand=True, padx=8, pady=2)

        cols = ('Sample', 'Mineral', 'T (°C)', '±T', 'P (kbar)', '±P', 'H₂O wt%', 'Method')
        widths = (110, 70, 60, 40, 65, 40, 60, 200)
        self.results_tree = ttk.Treeview(fr, columns=cols, show='headings', height=14)
        for col, w in zip(cols, widths):
            self.results_tree.heading(col, text=col)
            self.results_tree.column(col, width=w, anchor='center')
        vsb = ttk.Scrollbar(fr, orient=tk.VERTICAL,   command=self.results_tree.yview)
        hsb = ttk.Scrollbar(fr, orient=tk.HORIZONTAL, command=self.results_tree.xview)
        self.results_tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        self.results_tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        fr.grid_rowconfigure(0, weight=1); fr.grid_columnconfigure(0, weight=1)

        # buttons
        bf = tk.Frame(tab, bg="white")
        bf.pack(fill=tk.X, padx=8, pady=4)
        btns = [
            ("📤 Export to App",        self._export_to_app,  "#1a5276"),
            ("📋 Copy TSV",             self._copy_tsv,       "#1a5276"),
            ("💾 Save CSV",             self._save_csv,       "#196f3d"),
            ("📈 Combined P-T plot",    self._combined_pt,    "#6e2f1a"),
            ("🗑️ Clear",                self._clear_results,  "#922b21"),
        ]
        for txt, cmd, col in btns:
            tk.Button(bf, text=txt, command=cmd, bg=col, fg="white",
                      font=("Arial", 8), relief=tk.FLAT,
                      padx=6).pack(side=tk.LEFT, padx=2)

    # ────────────────────────────────────────────────────────────────────────
    #  CALCULATE + UPDATE
    # ────────────────────────────────────────────────────────────────────────

    def _run(self, which):
        self.progress.start()
        dispatch = {'px': self._calc_pyroxene, 'fsp': self._calc_feldspar,
                    'amph': self._calc_amphibole, 'ol': self._calc_olivine,
                    'grt': self._calc_garnet}
        axes    = {'px': (self.px_ax,   self.px_canvas,   "Pyroxene P-T"),
                   'fsp':(self.fsp_ax,  self.fsp_canvas,  "Feldspar T"),
                   'amph':(self.amph_ax,self.amph_canvas, "Amphibole P-T"),
                   'ol': (self.ol_ax,   self.ol_canvas,   "Olivine T"),
                   'grt':(self.grt_ax,  self.grt_canvas,  "Garnet P-T")}
        try:
            results = dispatch[which]()
            if isinstance(results, str):
                messagebox.showinfo("Info", results)
                self.status_var.set(f"ℹ️ {results}")
                return
            ax, canvas, title = axes[which]
            self._plot_pt(ax, results, title)
            canvas.draw()
            self.pt_results = results
            self._update_results_tab(results)
            self.status_var.set(f"✅ {len(results)} P-T estimates")
        except Exception as e:
            self.status_var.set(f"❌ Error: {e}")
            messagebox.showerror("Calculation Error", traceback.format_exc())
        finally:
            self.progress.stop()

    def _update_results_tab(self, results):
        for item in self.results_tree.get_children():
            self.results_tree.delete(item)
        if not results:
            return
        t_vals = []; p_vals = []
        for r in results:
            if not isinstance(r, dict): continue
            T   = r.get('T_C');    Te = r.get('T_err')
            P   = r.get('P_kbar'); Pe = r.get('P_err')
            H2O = r.get('H2O_wt')
            vals = (
                r.get('sample_id', '')[:18],
                r.get('mineral', ''),
                f"{T:.0f}" if T else '-',
                f"{Te:.0f}" if Te else '-',
                f"{P:.1f}"  if P  else '-',
                f"{Pe:.1f}" if Pe else '-',
                f"{H2O:.2f}" if H2O else '-',
                r.get('method', '')[:35],
            )
            self.results_tree.insert('', tk.END, values=vals)
            if T:  t_vals.append(T)
            if P:  p_vals.append(P)
        self.stats_text.delete(1.0, tk.END)
        lines = [f"Estimates: {len(results)}"]
        if t_vals:
            lines.append(f"T: {min(t_vals):.0f}–{max(t_vals):.0f} °C  |  "
                         f"mean {np.mean(t_vals):.0f} ± {np.std(t_vals):.0f} °C")
        if p_vals:
            lines.append(f"P: {min(p_vals):.1f}–{max(p_vals):.1f} kbar  |  "
                         f"mean {np.mean(p_vals):.1f} ± {np.std(p_vals):.1f} kbar")
        self.stats_text.insert(1.0, "\n".join(lines))
        self.notebook.tab(5, text=f"📊 Results ({len(results)})")

    # ────────────────────────────────────────────────────────────────────────
    #  EXPORT
    # ────────────────────────────────────────────────────────────────────────

    def _export_to_app(self):
        if not self.pt_results:
            messagebox.showinfo("Export", "No results")
            return
        ts  = datetime.now().strftime('%Y-%m-%d %H:%M')
        recs = []
        for r in self.pt_results:
            rec = {
                'Sample_ID':   r.get('sample_id', '?'),
                'Mineral':     r.get('mineral', ''),
                'Method':      r.get('method', ''),
                'Timestamp':   ts,
                'T_C':         f"{r['T_C']:.0f}" if r.get('T_C') else '',
                'T_err':       f"{r.get('T_err',0):.0f}",
            }
            if r.get('P_kbar'): rec['P_kbar'] = f"{r['P_kbar']:.1f}"
            if r.get('P_err'):  rec['P_err']  = f"{r['P_err']:.1f}"
            if r.get('H2O_wt'): rec['H2O_wt'] = f"{r['H2O_wt']:.2f}"
            recs.append(rec)
        self.app.import_data_from_plugin(recs)
        self.status_var.set(f"✅ Exported {len(recs)} records to app")

    def _copy_tsv(self):
        if not self.pt_results:
            return
        hdr  = "Sample\tMineral\tT(°C)\tT_err\tP(kbar)\tP_err\tH2O_wt\tMethod"
        lines = [hdr]
        for r in self.pt_results:
            lines.append(
                f"{r.get('sample_id','')}\t{r.get('mineral','')}\t"
                f"{r.get('T_C',0):.0f}\t{r.get('T_err',0):.0f}\t"
                f"{r.get('P_kbar','')}\t{r.get('P_err','')}\t"
                f"{r.get('H2O_wt','')}\t{r.get('method','')}")
        self.window.clipboard_clear()
        self.window.clipboard_append("\n".join(lines))
        self.status_var.set(f"✅ Copied {len(self.pt_results)} rows to clipboard")

    def _save_csv(self):
        if not self.pt_results:
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV", "*.csv"), ("All", "*.*")],
            title="Save P-T results")
        if not path: return
        rows = []
        for r in self.pt_results:
            rows.append({
                'sample_id': r.get('sample_id',''),
                'mineral':   r.get('mineral',''),
                'T_C':       r.get('T_C',''),
                'T_err':     r.get('T_err',''),
                'P_kbar':    r.get('P_kbar',''),
                'P_err':     r.get('P_err',''),
                'H2O_wt':    r.get('H2O_wt',''),
                'method':    r.get('method',''),
            })
        pd.DataFrame(rows).to_csv(path, index=False)
        self.status_var.set(f"✅ Saved to {Path(path).name}")

    def _combined_pt(self):
        if not self.pt_results:
            messagebox.showinfo("Plot", "No results to plot")
            return
        fig, ax = plt.subplots(figsize=(7, 5))
        self._plot_pt(ax, self.pt_results, "Combined P-T Diagram")
        fig.tight_layout()
        plt.show()

    def _clear_results(self):
        for item in self.results_tree.get_children():
            self.results_tree.delete(item)
        self.pt_results = []
        self.stats_text.delete(1.0, tk.END)
        self.notebook.tab(5, text="📊 Results")
        self.status_var.set("Results cleared")


# ============================================================================

def setup_plugin(main_app):
    return ThermobarometrySuitePlugin(main_app)
