"""
Advanced Normative Calculations Plugin v5.0
Professional-grade implementation of ALL major normative systems.
New in v5: Vol% (density-based), Ternary diagrams, Pie charts, bug fixes, compact UI.
"""

PLUGIN_INFO = {
    "category": "software", "menu": "Advanced",
    "field": "Petrology & Mineralogy",
    "id": "advanced_normative_calculations",
    "name": "Professional Normative Calculator",
    "description": "All industry-standard normative methods: CIPW, Hutchison, Niggli, Catanorm, Rittmann",
    "icon": "⚖️", "version": "5.1",
    "requires": ["pandas", "numpy", "scipy", "matplotlib"],
    "author": "Sefy Levy"
}

import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import pandas as pd
import numpy as np
import json
from enum import Enum
from dataclasses import dataclass, field
from typing import Dict, List, Optional

try:
    import matplotlib
    matplotlib.use("TkAgg")
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
    from matplotlib.patches import FancyArrowPatch
    import matplotlib.tri as tri
    HAS_MPL = True
except ImportError:
    HAS_MPL = False

# ============================================================================
# ENUMS
# ============================================================================

class NormSystem(Enum):
    CIPW_STANDARD       = "CIPW Standard (Cross et al. 1903)"
    CIPW_MATRIX         = "CIPW, Fe ratio set from SiO2 (source unknown)"
    HUTCHISON           = "Hutchison Norm (1974/1975)"
    HUTCHISON_BIOTITE   = "Hutchison with Biotite"
    NIGGLI_CATANORM     = "Niggli Catanorm (1936)"
    MESONORM            = "Mesonorm (Barth 1962)"
    MESONORM_GRANITE    = "Granite Mesonorm (Parslow 1969)"
    RITTMANN            = "Rittmann Saturated Norm (1973, Key 1)"
    SINCLAS             = "SINCLAS Method (Verma et al. 2002)"
    CATANORM_METAMORPHIC= "Catanorm for Metamorphic (Barth 1962)"

class MetamorphicFacies(Enum):
    GRANULITE   = "Granulite Facies"
    AMPHIBOLITE = "Amphibolite Facies"
    GREENSCHIST = "Greenschist Facies"
    ECLOGITE    = "Eclogite Facies"

# ============================================================================
# MINERAL DATABASE
# ============================================================================

@dataclass
class Mineral:
    name: str
    formula: str
    mw: float
    density: float          # g/cm³ for Vol% calculation
    category: str
    systems: List[NormSystem]
    cation_eq: Dict[str, float] = field(default_factory=dict)
    stability: Dict[str, object] = field(default_factory=dict)

_ALL = list(NormSystem)

class MineralDatabase:
    MINERALS: Dict[str, Mineral] = {
        # --- Silica ---
        'Quartz':      Mineral('Quartz',      'SiO2',             60.084,  2.65, 'Tectosilicates', _ALL, {'Si':1.0}),
        'Tridymite':   Mineral('Tridymite',   'SiO2',             60.084,  2.26, 'Tectosilicates', [], {'Si':1.0}),
        'Cristobalite':Mineral('Cristobalite','SiO2',             60.084,  2.20, 'Tectosilicates', [], {'Si':1.0}),
        # --- Feldspars ---
        'Orthoclase':  Mineral('Orthoclase',  'KAlSi3O8',        278.332,  2.56, 'Feldspars', _ALL, {'K':1,'Al':1,'Si':3}),
        'Sanidine':    Mineral('Sanidine',    'KAlSi3O8',        278.332,  2.53, 'Feldspars', [], {'K':1,'Al':1,'Si':3}),
        'Microcline':  Mineral('Microcline',  'KAlSi3O8',        278.332,  2.56, 'Feldspars', [NormSystem.CATANORM_METAMORPHIC], {'K':1,'Al':1,'Si':3}),
        'Albite':      Mineral('Albite',      'NaAlSi3O8',       262.223,  2.62, 'Feldspars', _ALL, {'Na':1,'Al':1,'Si':3}),
        'Oligoclase':  Mineral('Oligoclase',  '(Na0.8Ca0.2)AlSi3O8', 265.0, 2.64, 'Feldspars', [NormSystem.CATANORM_METAMORPHIC], {'Na':0.8,'Ca':0.2,'Al':1.2,'Si':2.8}),
        'Andesine':    Mineral('Andesine',    '(Na0.6Ca0.4)AlSi3O8', 268.0, 2.67, 'Feldspars', [NormSystem.CATANORM_METAMORPHIC], {'Na':0.6,'Ca':0.4,'Al':1.4,'Si':2.6}),
        'Labradorite': Mineral('Labradorite', '(Ca0.6Na0.4)AlSi3O8', 271.0, 2.70, 'Feldspars', [NormSystem.CATANORM_METAMORPHIC], {'Na':0.4,'Ca':0.6,'Al':1.6,'Si':2.4}),
        'Bytownite':   Mineral('Bytownite',   '(Ca0.8Na0.2)AlSi3O8', 274.0, 2.72, 'Feldspars', [NormSystem.CATANORM_METAMORPHIC], {'Na':0.2,'Ca':0.8,'Al':1.8,'Si':2.2}),
        'Anorthite':   Mineral('Anorthite',   'CaAl2Si2O8',      278.207,  2.76, 'Feldspars', _ALL, {'Ca':1,'Al':2,'Si':2}),
        # --- Feldspathoids ---
        'Nepheline':   Mineral('Nepheline',   'NaAlSiO4',        142.054,  2.62, 'Feldspathoids', [NormSystem.CIPW_STANDARD, NormSystem.MESONORM, NormSystem.MESONORM_GRANITE, NormSystem.HUTCHISON, NormSystem.NIGGLI_CATANORM, NormSystem.RITTMANN], {'Na':1,'Al':1,'Si':1}),
        'Kalsilite':   Mineral('Kalsilite',   'KAlSiO4',         158.160,  2.61, 'Feldspathoids', [NormSystem.RITTMANN], {'K':1,'Al':1,'Si':1}),
        'Leucite':     Mineral('Leucite',     'KAlSi2O6',        218.246,  2.47, 'Feldspathoids', [NormSystem.CIPW_STANDARD, NormSystem.MESONORM, NormSystem.MESONORM_GRANITE, NormSystem.HUTCHISON, NormSystem.RITTMANN], {'K':1,'Al':1,'Si':2}),
        'Sodalite':    Mineral('Sodalite',    'Na4Al3Si3O12Cl',  584.665,  2.27, 'Feldspathoids', [NormSystem.RITTMANN], {'Na':4,'Al':3,'Si':3,'Cl':1}),
        'Nosean':      Mineral('Nosean',      'Na8Al6Si6O24SO4', 1068.0,   2.34, 'Feldspathoids', [NormSystem.RITTMANN], {'Na':8,'Al':6,'Si':6,'S':1}),
        'Cancrinite':  Mineral('Cancrinite',  'Na6Ca2Al6Si6O24(CO3)2', 1170.0, 2.52, 'Feldspathoids', [NormSystem.RITTMANN], {'Na':6,'Ca':2,'Al':6,'Si':6}),
        # --- Pyroxenes ---
        'Enstatite':   Mineral('Enstatite',   'MgSiO3',          100.389,  3.21, 'Pyroxenes', [NormSystem.CIPW_STANDARD, NormSystem.MESONORM, NormSystem.MESONORM_GRANITE, NormSystem.HUTCHISON, NormSystem.NIGGLI_CATANORM, NormSystem.CATANORM_METAMORPHIC, NormSystem.RITTMANN], {'Mg':1,'Si':1}),
        'Ferrosilite': Mineral('Ferrosilite', 'FeSiO3',          131.928,  3.96, 'Pyroxenes', [NormSystem.CIPW_STANDARD, NormSystem.MESONORM, NormSystem.MESONORM_GRANITE, NormSystem.HUTCHISON, NormSystem.CATANORM_METAMORPHIC, NormSystem.RITTMANN], {'Fe':1,'Si':1}),
        'Hypersthene': Mineral('Hypersthene', '(Mg,Fe)SiO3',     116.0,    3.40, 'Pyroxenes', [NormSystem.CIPW_STANDARD, NormSystem.MESONORM, NormSystem.MESONORM_GRANITE, NormSystem.HUTCHISON, NormSystem.HUTCHISON_BIOTITE, NormSystem.RITTMANN, NormSystem.SINCLAS], {'Mg':0.5,'Fe':0.5,'Si':1}),
        'Diopside':    Mineral('Diopside',    'CaMgSi2O6',       216.550,  3.27, 'Pyroxenes', [NormSystem.CIPW_STANDARD, NormSystem.MESONORM, NormSystem.MESONORM_GRANITE, NormSystem.HUTCHISON, NormSystem.HUTCHISON_BIOTITE, NormSystem.NIGGLI_CATANORM, NormSystem.RITTMANN, NormSystem.SINCLAS, NormSystem.CATANORM_METAMORPHIC], {'Ca':1,'Mg':1,'Si':2}),
        'Hedenbergite':Mineral('Hedenbergite','CaFeSi2O6',       248.090,  3.65, 'Pyroxenes', [NormSystem.CIPW_STANDARD, NormSystem.MESONORM, NormSystem.MESONORM_GRANITE, NormSystem.HUTCHISON, NormSystem.RITTMANN, NormSystem.CATANORM_METAMORPHIC], {'Ca':1,'Fe':1,'Si':2}),
        'Augite':      Mineral('Augite',      '(Ca,Mg,Fe,Al)2Si2O6', 236.0, 3.30, 'Pyroxenes', [NormSystem.CATANORM_METAMORPHIC, NormSystem.RITTMANN], {}),
        'Pigeonite':   Mineral('Pigeonite',   '(Mg,Fe,Ca)SiO3',  215.0,    3.38, 'Pyroxenes', [], {'Mg':0.6,'Fe':0.3,'Ca':0.1,'Si':1}),
        'Aegirine':    Mineral('Aegirine',    'NaFeSi2O6',       231.001,   3.58, 'Pyroxenes', [NormSystem.RITTMANN], {'Na':1,'Fe':1,'Si':2}),
        'Jadeite':     Mineral('Jadeite',     'NaAlSi2O6',       202.139,   3.34, 'Pyroxenes', [NormSystem.CATANORM_METAMORPHIC], {'Na':1,'Al':1,'Si':2}),
        'Spodumene':   Mineral('Spodumene',   'LiAlSi2O6',       186.090,   3.18, 'Pyroxenes', [NormSystem.HUTCHISON], {'Li':1,'Al':1,'Si':2}),
        # --- Amphiboles ---
        'Tremolite':   Mineral('Tremolite',   'Ca2Mg5Si8O22(OH)2', 812.0,  2.98, 'Amphiboles', [NormSystem.CATANORM_METAMORPHIC], {'Ca':2,'Mg':5,'Si':8}),
        'Actinolite':  Mineral('Actinolite',  'Ca2(Mg,Fe)5Si8O22(OH)2', 835.0, 3.10, 'Amphiboles', [NormSystem.MESONORM], {'Ca':2,'Mg':3,'Fe':2,'Si':8}),
        'Edenite':     Mineral('Edenite',     'NaCa2Mg5AlSi7O22(OH)2', 834.25, 3.05, 'Amphiboles', [NormSystem.MESONORM], {'Na':1,'Ca':2,'Mg':5,'Al':1,'Si':7}),
        'Riebeckite':  Mineral('Riebeckite',  'Na2Fe5Si8O22(OH)2', 935.9, 3.40, 'Amphiboles', [NormSystem.MESONORM], {'Na':2,'Fe':5,'Si':8}),
        'Hornblende':  Mineral('Hornblende',  'Ca2(Mg,Fe,Al)5(Al,Si)8O22(OH)2', 860.0, 3.20, 'Amphiboles', [NormSystem.HUTCHISON_BIOTITE], {'Ca':2,'Mg':2.5,'Fe':1.5,'Al':1.5,'Si':6.5}),
        'Glaucophane': Mineral('Glaucophane', 'Na2Mg3Al2Si8O22(OH)2', 810.0, 3.08, 'Amphiboles', [NormSystem.CATANORM_METAMORPHIC], {'Na':2,'Mg':3,'Al':2,'Si':8}),
        # --- Micas ---
        'Muscovite':   Mineral('Muscovite',   'KAl2(AlSi3O10)(OH)2', 398.308, 2.82, 'Micas', [NormSystem.HUTCHISON_BIOTITE, NormSystem.CATANORM_METAMORPHIC, NormSystem.MESONORM_GRANITE], {'K':1,'Al':3,'Si':3}),
        'Biotite':     Mineral('Biotite',     'K(Mg,Fe)3AlSi3O10(OH)2', 433.0, 3.00, 'Micas', [NormSystem.HUTCHISON_BIOTITE, NormSystem.MESONORM_GRANITE, NormSystem.MESONORM], {'K':1,'Mg':1.5,'Fe':1.5,'Al':1,'Si':3}),
        'Phlogopite':  Mineral('Phlogopite',  'KMg3AlSi3O10(OH)2', 419.0,  2.86, 'Micas', [NormSystem.CATANORM_METAMORPHIC], {'K':1,'Mg':3,'Al':1,'Si':3}),
        'Annite':      Mineral('Annite',      'KFe3AlSi3O10(OH)2', 512.0,  3.30, 'Micas', [NormSystem.HUTCHISON_BIOTITE], {'K':1,'Fe':3,'Al':1,'Si':3}),
        'Lepidolite':  Mineral('Lepidolite',  'K(Li,Al)3(AlSi3O10)(OH,F)2', 390.0, 2.85, 'Micas', [NormSystem.HUTCHISON], {'K':1,'Li':1.5,'Al':2,'Si':3}),
        # --- Clay minerals ---
        'Kaolinite':   Mineral('Kaolinite',   'Al2Si2O5(OH)4',   258.161,  2.60, 'Clay minerals', [], {'Al':2,'Si':2}),
        'Pyrophyllite':Mineral('Pyrophyllite','Al2Si4O10(OH)2',   360.314,  2.82, 'Clay minerals', [], {'Al':2,'Si':4}),
        'Talc':        Mineral('Talc',        'Mg3Si4O10(OH)2',  379.266,  2.75, 'Clay minerals', [], {'Mg':3,'Si':4}),
        'Serpentine':  Mineral('Serpentine',  'Mg3Si2O5(OH)4',   277.112,  2.57, 'Clay minerals', [], {'Mg':3,'Si':2}),
        'Chlorite':    Mineral('Chlorite',    '(Mg,Fe)5Al(AlSi3O10)(OH)8', 630.0, 2.75, 'Clay minerals', [], {'Mg':3,'Fe':2,'Al':2,'Si':3}),
        # --- Oxides ---
        'Magnetite':   Mineral('Magnetite',   'Fe3O4',           231.533,  5.20, 'Oxides', _ALL, {'Fe':3}),
        'Hematite':    Mineral('Hematite',    'Fe2O3',           159.688,  5.26, 'Oxides', [NormSystem.CIPW_STANDARD, NormSystem.MESONORM, NormSystem.MESONORM_GRANITE, NormSystem.HUTCHISON, NormSystem.NIGGLI_CATANORM, NormSystem.RITTMANN, NormSystem.SINCLAS], {'Fe':2}),
        'Ilmenite':    Mineral('Ilmenite',    'FeTiO3',          151.710,  4.72, 'Oxides', _ALL, {'Fe':1,'Ti':1}),
        'Rutile':      Mineral('Rutile',      'TiO2',             79.866,  4.25, 'Oxides', [NormSystem.CIPW_STANDARD, NormSystem.MESONORM, NormSystem.MESONORM_GRANITE, NormSystem.HUTCHISON, NormSystem.CATANORM_METAMORPHIC, NormSystem.RITTMANN], {'Ti':1}),
        'Anatase':     Mineral('Anatase',     'TiO2',             79.866,  3.88, 'Oxides', [], {'Ti':1}),
        'Perovskite':  Mineral('Perovskite',  'CaTiO3',          135.943,  4.03, 'Oxides', [NormSystem.RITTMANN, NormSystem.CATANORM_METAMORPHIC], {'Ca':1,'Ti':1}),
        'Spinel':      Mineral('Spinel',      'MgAl2O4',         142.266,  3.55, 'Oxides', [NormSystem.CATANORM_METAMORPHIC, NormSystem.MESONORM], {'Mg':1,'Al':2}),
        'Chromite':    Mineral('Chromite',    'FeCr2O4',         223.837,  5.09, 'Oxides', [NormSystem.CIPW_STANDARD, NormSystem.MESONORM, NormSystem.MESONORM_GRANITE, NormSystem.HUTCHISON, NormSystem.SINCLAS], {'Fe':1,'Cr':2}),
        'Corundum':    Mineral('Corundum',    'Al2O3',           101.961,  3.99, 'Oxides', [NormSystem.CIPW_STANDARD, NormSystem.MESONORM, NormSystem.MESONORM_GRANITE, NormSystem.HUTCHISON, NormSystem.NIGGLI_CATANORM, NormSystem.CATANORM_METAMORPHIC], {'Al':2}),
        # --- Olivine ---
        'Olivine':     Mineral('Olivine',     '(Mg,Fe)2SiO4',    172.24,   3.32, 'Olivine', [NormSystem.CIPW_STANDARD, NormSystem.MESONORM, NormSystem.MESONORM_GRANITE, NormSystem.HUTCHISON, NormSystem.HUTCHISON_BIOTITE, NormSystem.NIGGLI_CATANORM, NormSystem.RITTMANN], {'Mg':1,'Fe':1,'Si':0.5}),
        'Forsterite':  Mineral('Forsterite',  'Mg2SiO4',         140.694,  3.22, 'Olivine', [NormSystem.CATANORM_METAMORPHIC], {'Mg':2,'Si':1}),
        'Fayalite':    Mineral('Fayalite',    'Fe2SiO4',         203.778,  4.39, 'Olivine', [NormSystem.CATANORM_METAMORPHIC], {'Fe':2,'Si':1}),
        # --- Carbonates ---
        'Calcite':     Mineral('Calcite',     'CaCO3',           100.087,  2.71, 'Carbonates', [NormSystem.CIPW_STANDARD, NormSystem.MESONORM, NormSystem.MESONORM_GRANITE, NormSystem.HUTCHISON, NormSystem.NIGGLI_CATANORM, NormSystem.RITTMANN, NormSystem.SINCLAS], {'Ca':1}),
        'Dolomite':    Mineral('Dolomite',    'CaMg(CO3)2',      184.401,  2.87, 'Carbonates', [NormSystem.CIPW_STANDARD, NormSystem.MESONORM, NormSystem.MESONORM_GRANITE, NormSystem.HUTCHISON], {'Ca':1,'Mg':1}),
        'Magnesite':   Mineral('Magnesite',   'MgCO3',            84.314,  2.96, 'Carbonates', [NormSystem.CIPW_STANDARD, NormSystem.MESONORM, NormSystem.MESONORM_GRANITE], {'Mg':1}),
        'Siderite':    Mineral('Siderite',    'FeCO3',           115.854,   3.96, 'Carbonates', [NormSystem.CIPW_STANDARD, NormSystem.MESONORM, NormSystem.MESONORM_GRANITE], {'Fe':1}),
        'Ankerite':    Mineral('Ankerite',    'Ca(Fe,Mg)(CO3)2', 215.0,    2.93, 'Carbonates', [], {'Ca':1,'Fe':0.5,'Mg':0.5}),
        # --- Sulfates ---
        'Anhydrite':   Mineral('Anhydrite',   'CaSO4',           136.141,  2.96, 'Sulfates', [NormSystem.CIPW_STANDARD, NormSystem.MESONORM, NormSystem.MESONORM_GRANITE, NormSystem.HUTCHISON, NormSystem.SINCLAS, NormSystem.RITTMANN], {'Ca':1,'S':1}),
        'Thenardite':  Mineral('Thenardite',  'Na2SO4',          142.042, 2.66, 'Sulfates', [NormSystem.RITTMANN], {'Na':2,'S':1}),
        'K-acmite':    Mineral('K-acmite',    'KFeSi2O6',        247.107, 3.50, 'Pyroxenes', [NormSystem.RITTMANN], {'K':1,'Fe':1,'Si':2}),
        'Gypsum':      Mineral('Gypsum',      'CaSO4·2H2O',      172.171,  2.32, 'Sulfates', [], {'Ca':1,'S':1}),
        'Barite':      Mineral('Barite',      'BaSO4',           233.391,  4.48, 'Sulfates', [NormSystem.CIPW_STANDARD, NormSystem.MESONORM, NormSystem.MESONORM_GRANITE], {'Ba':1,'S':1}),
        'Pyrite':      Mineral('Pyrite',      'FeS2',            119.975,  5.02, 'Sulfides', [NormSystem.CIPW_STANDARD, NormSystem.MESONORM, NormSystem.MESONORM_GRANITE, NormSystem.HUTCHISON], {'Fe':1,'S':2}),
        # --- Phosphates ---
        'Apatite':     Mineral('Apatite',     'Ca5(PO4)3(F,Cl,OH)', 504.303, 3.19, 'Phosphates', _ALL, {'Ca':5,'P':3}),
        # --- Silicates needed by the CIPW norm (silica-deficient and peralkaline rocks) ---
        'Wollastonite':Mineral('Wollastonite','CaSiO3',          116.164,  2.90, 'Pyroxenes', [NormSystem.CIPW_STANDARD, NormSystem.MESONORM, NormSystem.MESONORM_GRANITE, NormSystem.RITTMANN], {'Ca':1,'Si':1}),
        'Larnite':     Mineral('Larnite',     'Ca2SiO4',         172.243,  3.28, 'Olivine', [NormSystem.CIPW_STANDARD, NormSystem.MESONORM, NormSystem.MESONORM_GRANITE], {'Ca':2,'Si':1}),
        'Sodium metasilicate':   Mineral('Sodium metasilicate',   'Na2SiO3', 122.063, 2.61, 'Accessory', [NormSystem.CIPW_STANDARD, NormSystem.MESONORM, NormSystem.MESONORM_GRANITE, NormSystem.RITTMANN], {'Na':2,'Si':1}),
        'Potassium metasilicate':Mineral('Potassium metasilicate','K2SiO3',  154.280, 2.50, 'Accessory', [NormSystem.CIPW_STANDARD, NormSystem.MESONORM, NormSystem.MESONORM_GRANITE, NormSystem.RITTMANN], {'K':2,'Si':1}),
        # --- Halides ---
        'Halite':      Mineral('Halite',      'NaCl',             58.443,  2.17, 'Halides', [NormSystem.CIPW_STANDARD, NormSystem.MESONORM, NormSystem.MESONORM_GRANITE, NormSystem.SINCLAS], {'Na':1,'Cl':1}),
        'Fluorite':    Mineral('Fluorite',    'CaF2',             78.075,  3.18, 'Halides', [NormSystem.CIPW_STANDARD, NormSystem.MESONORM, NormSystem.MESONORM_GRANITE, NormSystem.HUTCHISON, NormSystem.SINCLAS], {'Ca':1,'F':2}),
        # --- Accessory ---
        'Hercynite':   Mineral('Hercynite',   'FeAl2O4',         173.81,   4.27, 'Oxides', [NormSystem.HUTCHISON, NormSystem.HUTCHISON_BIOTITE, NormSystem.MESONORM], {'Fe':1,'Al':2}),
        # anhydrous oxide-basis minerals of Hutchison (1975), Appendix B; mw is the weight the paper gives per amount
        'Phlogopite (anhydrous)':        Mineral('Phlogopite (anhydrous)',        'K2O.6MgO.Al2O3.6SiO2',            798.50, 2.86, 'Micas', [NormSystem.HUTCHISON_BIOTITE], {}),
        'Annite (anhydrous)':            Mineral('Annite (anhydrous)',            'K2O.6FeO.Al2O3.6SiO2',            987.74, 3.30, 'Micas', [NormSystem.HUTCHISON_BIOTITE], {}),
        'Tremolite (anhydrous)':         Mineral('Tremolite (anhydrous)',         '2CaO.5MgO.8SiO2',                 794.35, 2.98, 'Amphiboles', [NormSystem.HUTCHISON_BIOTITE], {}),
        'Ferro-actinolite (anhydrous)':  Mineral('Ferro-actinolite (anhydrous)',  '2CaO.5FeO.8SiO2',                 952.05, 3.40, 'Amphiboles', [NormSystem.HUTCHISON_BIOTITE], {}),
        'Edenite (anhydrous)':           Mineral('Edenite (anhydrous)',           'Na2O.4CaO.10MgO.Al2O3.14SiO2',    1632.48, 3.05, 'Amphiboles', [NormSystem.HUTCHISON_BIOTITE], {}),
        'Ferro-edenite (anhydrous)':     Mineral('Ferro-edenite (anhydrous)',     'Na2O.4CaO.10FeO.Al2O3.14SiO2',    1947.88, 3.45, 'Amphiboles', [NormSystem.HUTCHISON_BIOTITE], {}),
        'Riebeckite (anhydrous)':        Mineral('Riebeckite (anhydrous)',        'Na2O.Fe2O3.3FeO.8SiO2',           917.87, 3.40, 'Amphiboles', [NormSystem.HUTCHISON_BIOTITE], {}),
        'Zircon':      Mineral('Zircon',      'ZrSiO4',          183.307,  4.65, 'Accessory', _ALL, {'Zr':1,'Si':1}),
        'Titanite':    Mineral('Titanite',    'CaTiSiO5',        196.023,   3.52, 'Accessory', [NormSystem.CATANORM_METAMORPHIC, NormSystem.RITTMANN, NormSystem.MESONORM], {'Ca':1,'Ti':1,'Si':1}),
        'Tourmaline':  Mineral('Tourmaline',  'Na(Mg,Fe)3Al6(BO3)3Si6O18(OH)4', 970.0, 3.10, 'Accessory', [NormSystem.HUTCHISON], {}),
        'Andalusite':  Mineral('Andalusite',  'Al2SiO5',         162.046,  3.15, 'Accessory', [NormSystem.CATANORM_METAMORPHIC], {'Al':2,'Si':1}),
        'Kyanite':     Mineral('Kyanite',     'Al2SiO5',         162.046,  3.60, 'Accessory', [NormSystem.CATANORM_METAMORPHIC], {'Al':2,'Si':1}),
        'Sillimanite': Mineral('Sillimanite', 'Al2SiO5',         162.046,  3.23, 'Accessory', [NormSystem.CATANORM_METAMORPHIC, NormSystem.RITTMANN], {'Al':2,'Si':1}),
        'Staurolite':  Mineral('Staurolite',  'Fe2Al9Si4O23(OH)', 812.0,   3.74, 'Accessory', [NormSystem.CATANORM_METAMORPHIC], {'Fe':2,'Al':9,'Si':4}),
        'Epidote':     Mineral('Epidote',     'Ca2(Al,Fe)3Si3O12(OH)', 519.0, 3.45, 'Accessory', [], {'Ca':2,'Al':2,'Fe':1,'Si':3}),
        'Zoisite':     Mineral('Zoisite',     'Ca2Al3Si3O12(OH)', 454.0,   3.35, 'Accessory', [NormSystem.CATANORM_METAMORPHIC], {'Ca':2,'Al':3,'Si':3}),
        'Lawsonite':   Mineral('Lawsonite',   'CaAl2Si2O7(OH)2·H2O', 314.0, 3.09, 'Accessory', [NormSystem.CATANORM_METAMORPHIC], {'Ca':1,'Al':2,'Si':2}),
        'Prehnite':    Mineral('Prehnite',    'Ca2Al2Si3O10(OH)2', 414.0,  2.87, 'Accessory', [], {'Ca':2,'Al':2,'Si':3}),
        'Pumpellyite': Mineral('Pumpellyite', 'Ca2MgAl2Si3O11(OH)3·H2O', 560.0, 3.21, 'Accessory', [], {'Ca':2,'Mg':1,'Al':2,'Si':3}),
    }

# ============================================================================
# BASE ENGINE
# ============================================================================

class NormEngine:
    OXIDE_MW = {
        'SiO2':60.084,'TiO2':79.866,'Al2O3':101.961,'Fe2O3':159.688,
        'FeO':71.844,'MnO':70.937,'MgO':40.304,'CaO':56.077,
        'Na2O':61.979,'K2O':94.196,'P2O5':141.945,'H2O+':18.015,
        'CO2':44.010,'SO3':80.064,'Cr2O3':151.990,'NiO':74.692,
        'BaO':153.329,'SrO':103.619,'ZrO2':123.218,'F':18.998,'Cl':35.453,
        'Li2O':29.877,'B2O3':69.620
    }

    def oxides_to_mol(self, oxides: Dict[str, float]) -> Dict[str, float]:
        return {k: oxides.get(k, 0) / mw for k, mw in self.OXIDE_MW.items() if mw > 0}

    def _g(self, d: Dict, k: str, default=0.0) -> float:
        """Safe dict get, never negative"""
        return max(0.0, d.get(k, default))

    def _sub(self, d: Dict, k: str, val: float):
        """Subtract from dict, clamp to 0"""
        d[k] = max(0.0, d.get(k, 0.0) - val)

# ============================================================================
# CIPW ENGINE (verified against Pruseth 2009, see tests/test_normative.py)
# ============================================================================

class CIPWEngine(NormEngine):
    """Standard CIPW norm (Cross, Iddings, Pirsson & Washington 1902), worked in oxide moles.

    Every amount returned is moles of the mineral FORMULA in MineralDatabase (e.g. Albite = NaAlSi3O8), so
    mol * mw is the mineral's mass and the norm conserves the mass of the oxides it uses. One mole of K2O or
    Na2O gives TWO moles of orthoclase or albite and uses 6 SiO2; one mole of CaO gives one anorthite (2 SiO2).
    MnO is added to FeO. Diopside/hedenbergite and enstatite/ferrosilite are reported separately (Mg and Fe end
    members), as in the usual CIPW tables. Oxides the CIPW scheme has no mineral for (BaO, SrO, NiO, Li2O,
    B2O3, H2O+) are left out."""

    def calculate(self, oxides: Dict[str, float], **kw) -> Dict[str, float]:
        m = self.oxides_to_mol(oxides)
        g = lambda k: max(0.0, m.get(k, 0.0))
        si, al, fe3 = g('SiO2'), g('Al2O3'), g('Fe2O3')
        fe2, mg, ca = g('FeO') + g('MnO'), g('MgO'), g('CaO')
        na, k, ti, p = g('Na2O'), g('K2O'), g('TiO2'), g('P2O5')
        zr, cl, f, so3, co2, cr = g('ZrO2'), g('Cl'), g('F'), g('SO3'), g('CO2'), g('Cr2O3')
        mins: Dict[str, float] = {}

        def add(name, amount):
            if amount > 1e-12:
                mins[name] = mins.get(name, 0.0) + amount

        # accessory phases first
        z = min(zr, si); add('Zircon', z); si -= z
        ap = p / 1.5; ap_ca = min(ca, ap * 5); add('Apatite', ap_ca / 5); ca -= ap_ca       # Ca5(PO4)3(F,Cl,OH)
        hl = min(cl, 2 * na); add('Halite', hl); na -= hl / 2                                # NaCl
        fl = min(f / 2, ca); add('Fluorite', fl); ca -= fl                                  # CaF2
        py = min(so3 / 2, fe2); add('Pyrite', py); fe2 -= py; so3 -= 2 * py                 # FeS2
        an_s = min(so3, ca); add('Anhydrite', an_s); ca -= an_s
        ch = min(cr, fe2); add('Chromite', ch); fe2 -= ch
        il = min(ti, fe2); add('Ilmenite', il); fe2 -= il; ti -= il

        # alkali feldspars; excess alkalis (peralkaline) go to aegirine, then to metasilicates
        or_ox = min(k, al); al -= or_ox; k_ex = k - or_ox
        ab_ox = min(na, al); al -= ab_ox; na_ex = na - ab_ox
        add('Orthoclase', 2 * or_ox); si -= 6 * or_ox
        add('Albite', 2 * ab_ox); si -= 6 * ab_ox
        ac = min(na_ex, fe3); add('Aegirine', 2 * ac); fe3 -= ac; na_ex -= ac; si -= 4 * ac   # Na2O+Fe2O3+4SiO2
        add('Sodium metasilicate', na_ex); si -= na_ex
        add('Potassium metasilicate', k_ex); si -= k_ex

        # iron oxides, calcite
        mt = min(fe3, fe2); add('Magnetite', mt); fe3 -= mt; fe2 -= mt
        add('Hematite', fe3)
        cc = min(co2, ca); add('Calcite', cc); ca -= cc

        # anorthite, corundum
        an = min(ca, al); add('Anorthite', an); ca -= an; al -= an; si -= 2 * an
        add('Corundum', al)

        # sphene from the CaO left, rutile for the rest of the TiO2 (Kelsey 1965; Hutchison 1975 rule 18)
        tn = min(ca, ti); add('Titanite', tn); ca -= tn; ti -= tn; si -= tn
        add('Rutile', ti)

        # diopside / hedenbergite (CaO with Mg and Fe in the ratio available), wollastonite for the rest of CaO
        mf = mg + fe2
        di = min(ca, mf)
        if di > 0:
            xm = mg / mf
            add('Diopside', di * xm); add('Hedenbergite', di * (1 - xm))
            mg -= di * xm; fe2 -= di * (1 - xm); ca -= di; si -= 2 * di
        add('Wollastonite', ca); si -= ca; ca = 0.0

        # hypersthene as enstatite + ferrosilite
        add('Enstatite', mg); add('Ferrosilite', fe2); si -= mg + fe2

        # silica deficiency (Cross et al. 1902): hypersthene -> olivine, albite -> nepheline,
        # orthoclase -> leucite, diopside -> olivine + larnite; quartz when there is silica to spare
        if si < -1e-12:
            deficit = -si
            hy = mins.get('Enstatite', 0.0) + mins.get('Ferrosilite', 0.0)
            if hy > 0:
                x = min(deficit, hy / 2)                       # 2 hypersthene -> 1 olivine frees 1 SiO2
                fo = x * mins.get('Enstatite', 0.0) / hy; fa = x * mins.get('Ferrosilite', 0.0) / hy
                add('Forsterite', fo); add('Fayalite', fa)
                mins['Enstatite'] = mins.get('Enstatite', 0.0) - 2 * fo
                mins['Ferrosilite'] = mins.get('Ferrosilite', 0.0) - 2 * fa
                deficit -= x
            if deficit > 1e-12 and mins.get('Titanite', 0.0) > 0:
                n = min(deficit, mins['Titanite']); add('Perovskite', n); mins['Titanite'] -= n; deficit -= n   # sphene -> perovskite frees 1 SiO2
            if deficit > 1e-12 and mins.get('Albite', 0.0) > 0:
                n = min(deficit / 2, mins['Albite']); add('Nepheline', n); mins['Albite'] -= n; deficit -= 2 * n
            if deficit > 1e-12 and mins.get('Orthoclase', 0.0) > 0:
                n = min(deficit, mins['Orthoclase']); add('Leucite', n); mins['Orthoclase'] -= n; deficit -= n
            if deficit > 1e-12 and mins.get('Wollastonite', 0.0) > 0:
                n = min(deficit, mins['Wollastonite'] / 2); add('Larnite', n); mins['Wollastonite'] -= 2 * n; deficit -= n   # 2 wollastonite -> larnite + SiO2
            di_t = mins.get('Diopside', 0.0) + mins.get('Hedenbergite', 0.0)
            if deficit > 1e-12 and di_t > 0:
                x = min(deficit, di_t)                          # diopside -> 1/2 olivine + 1/2 larnite frees 1 SiO2
                for src, ol in (('Diopside', 'Forsterite'), ('Hedenbergite', 'Fayalite')):
                    part = x * mins.get(src, 0.0) / di_t
                    mins[src] = mins.get(src, 0.0) - part
                    add(ol, part / 2); add('Larnite', part / 2)
                deficit -= x
            if deficit > 1e-12 and mins.get('Leucite', 0.0) > 0:
                n = min(deficit, mins['Leucite']); add('Kalsilite', n); mins['Leucite'] -= n; deficit -= n   # leucite -> kalsilite frees 1 SiO2
        elif si > 1e-12:
            add('Quartz', si)
        return {name: v for name, v in mins.items() if v > 1e-9}


def norm_mass_balance(oxides: Dict[str, float], mol_minerals: Dict[str, float]) -> float:
    """Mass of the norm minerals divided by the mass of the oxides that the CIPW scheme can place.
    1.00 means every gram of oxide went into a mineral. A norm engine that returns a value far from 1
    creates or loses mass and its result should not be trusted."""
    placed = ['SiO2', 'TiO2', 'Al2O3', 'Fe2O3', 'FeO', 'MnO', 'MgO', 'CaO', 'Na2O', 'K2O', 'P2O5', 'CO2', 'SO3', 'Cr2O3', 'ZrO2']
    ox = sum(max(0.0, oxides.get(o, 0.0)) for o in placed)
    mass = 0.0
    for name, mol in mol_minerals.items():
        info = MineralDatabase.MINERALS.get(name)
        mass += mol * (info.mw if info else 100.0)
    return mass / ox if ox > 0 else 0.0


# ============================================================================
# HUTCHISON ENGINE
# ============================================================================

class HutchisonEngine(NormEngine):
    """Hutchison (1975), Schweiz. Mineral. Petrogr. Mitt. 55:243-256, doi:10.5169/seals-43073.

    include_biotite=False: Appendix A, the standard C.I.P.W. weight % norm (rules 1-32).
    include_biotite=True:  Appendix B, the weight % norm with biotite and hornblende (rules I-XVIII).
    The rules are applied as printed, in oxide moles (formula weights of rule 1); each 'amount' is multiplied by
    the weight given in rule 31 / XVII, so the weights equal the paper's. The result is returned as moles of the
    MineralDatabase formula (weight / database mw), so mw * mol is the paper's weight."""

    # formula weights of rule 1
    FW = {'SiO2': 60.08, 'TiO2': 79.90, 'Al2O3': 101.96, 'ZrO2': 123.22, 'Fe2O3': 159.69, 'MnO': 70.94, 'FeO': 71.85,
          'NiO': 74.71, 'MgO': 40.31, 'BaO': 153.34, 'CaO': 56.08, 'SrO': 103.62, 'Na2O': 61.98, 'Cr2O3': 151.98,
          'K2O': 94.20, 'Cl': 35.45, 'SO3': 80.06, 'P2O5': 141.94, 'F': 19.00, 'CO2': 44.01}
    # weights of rule 31 and XVII (per 'amount') and the name used in MineralDatabase
    W = {'Q': ('Quartz', 60.08), 'C': ('Corundum', 101.96), 'Z': ('Zircon', 183.30), 'OR': ('Orthoclase', 556.64),
         'AB': ('Albite', 524.42), 'AN': ('Anorthite', 278.20), 'LC': ('Leucite', 436.48), 'NE': ('Nepheline', 284.10),
         'KP': ('Kalsilite', 316.32), 'HL': ('Halite', 58.44), 'AC': ('Aegirine', 461.99),
         'NS': ('Sodium metasilicate', 122.06), 'KS': ('Potassium metasilicate', 154.28),
         'Mg-DI': ('Diopside', 216.55), 'Fe-DI': ('Hedenbergite', 248.09), 'WO': ('Wollastonite', 116.16),
         'EN': ('Enstatite', 100.39), 'FS': ('Ferrosilite', 131.93), 'FO': ('Forsterite', 140.70),
         'FA': ('Fayalite', 203.78), 'CS': ('Larnite', 172.24), 'MT': ('Magnetite', 231.54), 'CM': ('Chromite', 223.84),
         'IL': ('Ilmenite', 151.75), 'HM': ('Hematite', 159.69), 'TN': ('Titanite', 196.06), 'PF': ('Perovskite', 135.98),
         'RU': ('Rutile', 79.90), 'AP': ('Apatite', 336.21), 'FR': ('Fluorite', 78.08), 'PR': ('Pyrite', 119.98),
         'CC': ('Calcite', 100.09), 'Mg-SP': ('Spinel', 142.27), 'Fe-SP': ('Hercynite', 173.81),
         'Mg-BI': ('Phlogopite (anhydrous)', 798.50), 'Fe-BI': ('Annite (anhydrous)', 987.74),
         'Mg-ACT': ('Tremolite (anhydrous)', 794.35), 'Fe-ACT': ('Ferro-actinolite (anhydrous)', 952.05),
         'Mg-ED': ('Edenite (anhydrous)', 1632.48), 'Fe-ED': ('Ferro-edenite (anhydrous)', 1947.88),
         'RI': ('Riebeckite (anhydrous)', 917.87)}

    SPINEL = True          # rule 21 (Hutchison only); the Standard Igneous Norm has no spinel step

    def _prepare(self, oxides):
        return oxides

    def _weight(self, key):
        return self.W[key][1]

    def calculate(self, oxides: Dict[str, float], include_biotite: bool = False, **kw) -> Dict[str, float]:
        oxides = self._prepare(oxides)
        o = {k: max(0.0, float(oxides.get(k, 0) or 0)) for k in set(self.FW) | {'MnO', 'NiO', 'BaO', 'SrO'}}
        mol = {k: o[k] / self.FW[k] for k in self.FW}
        # rule 2 and 3
        mol['FeO'] += mol['MnO'] + mol['NiO']
        mol['CaO'] += mol['BaO'] + mol['SrO']
        sio2_wt = o['SiO2']
        s = mol['SiO2']; ti = mol['TiO2']; al = mol['Al2O3']; fe3 = mol['Fe2O3']; fe2 = mol['FeO']
        mg = mol['MgO']; ca = mol['CaO']; na = mol['Na2O']; k = mol['K2O']; p = mol['P2O5']
        f = mol['F']; cl = mol['Cl']; so = mol['SO3']; co = mol['CO2']; cr = mol['Cr2O3']
        A = {n: 0.0 for n in self.W}          # amounts
        A['Z'] = mol['ZrO2']
        y = A['Z']                            # rule 4: silica used so far

        # rules 5-13 (rules 1-11 are also the first step of Appendix B)
        if ca >= 10 / 3 * p:
            A['AP'] = p; ca -= 10 / 3 * p
        else:
            A['AP'] = 0.3 * ca; p -= A['AP']; ca = 0.0
        if f >= 2 / 3 * A['AP']:
            f -= 2 / 3 * A['AP']
        else:
            f = 0.0
        if ca >= 0.5 * f:
            A['FR'] = 0.5 * f; ca -= A['FR']
        else:
            A['FR'] = ca; f -= 2 * A['FR']; ca = 0.0
        if na >= 0.5 * cl:
            A['HL'] = cl; na -= 0.5 * A['HL']
        else:
            A['HL'] = 2 * na; cl -= A['HL']; na = 0.0
        if fe2 >= 0.5 * so:
            A['PR'] = 0.5 * so; fe2 -= A['PR']
        else:
            A['PR'] = fe2; so -= 2 * A['PR']; fe2 = 0.0
        if ca >= co:
            A['CC'] = co; ca -= co
        else:
            A['CC'] = ca; co -= ca; ca = 0.0
        if fe2 >= cr:
            A['CM'] = cr; fe2 -= cr
        else:
            A['CM'] = fe2; cr -= fe2; fe2 = 0.0

        def or_ab():                          # rules 14 and 15
            nonlocal k, al, na, y
            if al >= k:
                A['OR'] = k; al -= k; y += 6 * k; k = 0.0
            else:
                A['OR'] = al; k -= al; al = 0.0; A['KS'] = k; y += 6 * A['OR'] + A['KS']; k = 0.0
            if al >= na:
                A['AB'] = na; al -= na; y += 6 * na; na = 0.0
            else:
                A['AB'] = al; na -= al; y += 6 * al; al = 0.0

        def anorthite():                      # rule 17
            nonlocal al, ca, y
            if al >= ca:
                A['AN'] = ca; al -= ca; y += 2 * ca; ca = 0.0; A['C'] = al; al = 0.0
            else:
                A['AN'] = al; ca -= al; y += 2 * al; al = 0.0

        def magnetite():                      # rule 19
            nonlocal fe3, fe2
            if fe3 >= fe2:
                A['MT'] = fe2; fe3 -= fe2; fe2 = 0.0; A['HM'] = fe3; fe3 = 0.0
            else:
                A['MT'] = fe3; fe2 -= fe3; fe3 = 0.0

        def spinel_ultrabasic():              # rules 20 and 21
            nonlocal mg, fe2
            mf = mg + fe2
            pr_mg = mg / mf if mf > 0 else 0.0
            pr_fe = 1 - pr_mg if mf > 0 else 0.0
            if self.SPINEL and sio2_wt < 45.00 and A['C'] > 0 and mf > 0:
                use = min(mf, A['C'])
                A['Mg-SP'] += pr_mg * use; A['Fe-SP'] += pr_fe * use
                A['C'] -= use; mf -= use
            return mf, pr_mg, pr_fe

        if not include_biotite:
            # 12 ilmenite, 13 cassiterite (no SnO2 input)
            if fe2 >= ti:
                A['IL'] = ti; fe2 -= ti; ti = 0.0
            else:
                A['IL'] = fe2; ti -= fe2; fe2 = 0.0
            or_ab()
            # 16 acmite, sodium metasilicate
            if na >= fe3:
                A['AC'] = fe3; fe3 = 0.0; na -= A['AC']; A['NS'] = na; y += 4 * A['AC'] + A['NS']; na = 0.0
            else:
                A['AC'] = na; fe3 -= na; y += 4 * na; na = 0.0
            anorthite()
            # 18 sphene, perovskite-free: rutile takes the rest
            if ca >= ti:
                A['TN'] = ti; ca -= ti; y += A['TN']; ti = 0.0
            else:
                A['TN'] = ca; ti -= ca; ca = 0.0; A['RU'] = ti; y += A['TN']; ti = 0.0
            magnetite()
            mf, pr_mg, pr_fe = spinel_ultrabasic()
            # 22 diopside, then wollastonite or hypersthene
            if ca >= mf:
                A['Mg-DI'] = pr_mg * mf; A['Fe-DI'] = pr_fe * mf; ca -= mf
                A['WO'] = ca; y += 2 * (A['Mg-DI'] + A['Fe-DI']) + A['WO']; ca = 0.0; mf = 0.0
            else:
                A['Mg-DI'] = pr_mg * ca; A['Fe-DI'] = pr_fe * ca; mf -= ca; ca = 0.0
                A['EN'] = pr_mg * mf; A['FS'] = pr_fe * mf
                y += 2 * (A['Mg-DI'] + A['Fe-DI']) + A['EN'] + A['FS']
            # 23 quartz or desilification
            if s >= y:
                A['Q'] = s - y
            else:
                d = y - s
                # 24 olivine from hypersthene
                if d <= 0.5 * (A['EN'] + A['FS']):
                    A['FO'] = pr_mg * d; A['FA'] = pr_fe * d
                    A['EN'] -= 2 * A['FO']; A['FS'] -= 2 * A['FA']; d = 0.0
                else:
                    A['FO'] = 0.5 * A['EN']; A['FA'] = 0.5 * A['FS']; d -= 0.5 * (A['EN'] + A['FS']); A['EN'] = A['FS'] = 0.0
                # 25 perovskite from sphene
                if d > 0:
                    t = min(d, A['TN']); A['PF'] = t; A['TN'] -= t; d -= t
                # 26 nepheline from albite
                if d > 1e-15:
                    t = min(d / 4, A['AB']); A['NE'] = t; A['AB'] -= t; d -= 4 * t
                # 27 leucite from orthoclase
                if d > 1e-15:
                    t = min(d / 2, A['OR']); A['LC'] = t; A['OR'] -= t; d -= 2 * t
                # 28 larnite from wollastonite
                if d > 1e-15:
                    t = min(d, 0.5 * A['WO']); A['CS'] += t; A['WO'] -= 2 * t; d -= t
                # 29 larnite and olivine from diopside
                if d > 1e-15:
                    dd = A['Mg-DI'] + A['Fe-DI']
                    t = min(d, dd)
                    if dd > 0:
                        A['CS'] += 0.5 * t; A['FO'] += 0.5 * t * A['Mg-DI'] / dd; A['FA'] += 0.5 * t * A['Fe-DI'] / dd
                        A['Mg-DI'] -= t * A['Mg-DI'] / dd; A['Fe-DI'] -= t * A['Fe-DI'] / dd  # uses the old ratio on both
                    d -= t
                # 30 kalsilite from leucite
                if d > 1e-15:
                    t = min(d / 2, A['LC']); A['KP'] = t; A['LC'] -= t; d -= 2 * t
        else:
            # Appendix B
            if ca >= ti:                       # III sphene before ilmenite
                A['TN'] = ti; ca -= ti; y += A['TN']; ti = 0.0
            else:
                A['TN'] = ca; ti -= ca; y += A['TN']; ca = 0.0
            if fe2 >= ti:                      # IV
                A['IL'] = ti; fe2 -= ti; ti = 0.0
            else:
                A['IL'] = fe2; ti -= fe2; fe2 = 0.0; A['RU'] = ti; ti = 0.0
            or_ab()                            # V
            ri = max(0.0, min(na, fe3, fe2 / 3))   # VI riebeckite
            A['RI'] = ri; na -= ri; fe3 -= ri; fe2 -= 3 * ri; y += 8 * ri
            A['NS'] = na; y += na; na = 0.0    # VII
            magnetite()                        # VIII
            mf, pr_mg, pr_fe = spinel_ultrabasic()
            anorthite()                        # IX
            # X biotite from orthoclase
            if mf <= 6 * A['OR']:
                A['Mg-BI'] = pr_mg * mf / 6; A['Fe-BI'] = pr_fe * mf / 6; A['OR'] -= A['Mg-BI'] + A['Fe-BI']; mf = 0.0
            else:
                A['Mg-BI'] = pr_mg * A['OR']; A['Fe-BI'] = pr_fe * A['OR']; mf -= 6 * A['OR']; A['OR'] = 0.0
            # XI actinolite from CaO
            if mf <= 2.5 * ca:
                A['Mg-ACT'] = pr_mg * mf / 5; A['Fe-ACT'] = pr_fe * mf / 5
                ca -= 2 * (A['Mg-ACT'] + A['Fe-ACT']); mf = 0.0
                A['WO'] = ca; y += 8 * (A['Mg-ACT'] + A['Fe-ACT']) + A['WO']; ca = 0.0
            else:
                A['Mg-ACT'] = 0.5 * pr_mg * ca; A['Fe-ACT'] = 0.5 * pr_fe * ca; mf -= 5 * (A['Mg-ACT'] + A['Fe-ACT']); ca = 0.0
                A['EN'] = pr_mg * mf; A['FS'] = pr_fe * mf
                y += 8 * (A['Mg-ACT'] + A['Fe-ACT']) + A['EN'] + A['FS']
            if s >= y:                         # XII
                A['Q'] = s - y
            else:
                d = y - s
                act = A['Mg-ACT'] + A['Fe-ACT']
                t = min(A['AB'], act / 2, d / 8)   # XIII edenite from actinolite + albite
                if t > 0:
                    A['Mg-ED'] = pr_mg * t; A['Fe-ED'] = pr_fe * t
                    A['Mg-ACT'] -= 2 * A['Mg-ED']; A['Fe-ACT'] -= 2 * A['Fe-ED']; A['AB'] -= t; d -= 8 * t
                if d > 1e-15:                  # XIV olivine from hypersthene
                    if d <= 0.5 * (A['EN'] + A['FS']):
                        A['FO'] = pr_mg * d; A['FA'] = pr_fe * d; A['EN'] -= 2 * A['FO']; A['FS'] -= 2 * A['FA']; d = 0.0
                    else:
                        A['FO'] = 0.5 * A['EN']; A['FA'] = 0.5 * A['FS']; d -= 0.5 * (A['EN'] + A['FS']); A['EN'] = A['FS'] = 0.0
                if d > 1e-15 and A['C'] > 0:   # XV spinel from olivine and corundum
                    t = min(d, A['FO'] + A['FA'], A['C'] / 2)
                    A['Mg-SP'] += 2 * pr_mg * t; A['Fe-SP'] += 2 * pr_fe * t; A['C'] -= 2 * t
                    A['FO'] -= pr_mg * t; A['FA'] -= pr_fe * t; d -= t
                if d > 1e-15:                  # XVI nepheline from albite
                    t = min(d / 4, A['AB']); A['NE'] = t; A['AB'] -= t; d -= 4 * t

        out: Dict[str, float] = {}
        for key, amt in A.items():
            if amt > 1e-12:
                name = self.W[key][0]
                info = MineralDatabase.MINERALS[name]
                out[name] = out.get(name, 0.0) + amt * self._weight(key) / info.mw
        return out


class SINEngine(HutchisonEngine):
    """Standard Igneous Norm, option A (the eleven major oxides), Verma, Torres-Alvarado & Velasco-Tapia (2003),
    Schweiz. Mineral. Petrogr. Mitt. 83:197-216 (the method of the SINCLAS program, Verma et al. 2002).
    Steps 4 and 6-37 as printed: the eleven oxides are first recalculated to 100 % (anhydrous), then the CIPW
    sequence is run with the paper's atomic weights (Table 1), the apatite 3CaO.P2O5.1/3CaO (no F in option A),
    and MnO added to FeO with the corrected FeO weight of Tables 3 and 4. Not included: the Fe2O3/FeO adjustment
    of step 4 (Middlemost 1989 or Le Maitre 1976; the measured ratio is used), the minor and trace element
    option B, and the rounding of step 4."""
    SPINEL = False
    ELEVEN = ['SiO2', 'TiO2', 'Al2O3', 'Fe2O3', 'FeO', 'MnO', 'MgO', 'CaO', 'Na2O', 'K2O', 'P2O5']
    FW = {'SiO2': 60.0843, 'TiO2': 79.8658, 'Al2O3': 101.961276, 'ZrO2': 123.2228, 'Fe2O3': 159.6882, 'MnO': 70.937449,
          'FeO': 71.8444, 'NiO': 74.6928, 'MgO': 40.3044, 'BaO': 153.3264, 'CaO': 56.0774, 'SrO': 103.6194,
          'Na2O': 61.97894, 'Cr2O3': 151.9904, 'K2O': 94.1960, 'Cl': 35.4527, 'SO3': 80.0642, 'P2O5': 141.944522,
          'F': 18.9984032, 'CO2': 44.0095}
    W = dict(HutchisonEngine.W)
    W.update({'Q': ('Quartz', 60.0843), 'C': ('Corundum', 101.961276), 'OR': ('Orthoclase', 556.663076),
              'AB': ('Albite', 524.446016), 'AN': ('Anorthite', 278.207276), 'LC': ('Leucite', 436.494476),
              'NE': ('Nepheline', 284.108816), 'KP': ('Kalsilite', 316.325876), 'AC': ('Aegirine', 462.00434),
              'NS': ('Sodium metasilicate', 122.06324), 'KS': ('Potassium metasilicate', 154.2803),
              'Mg-DI': ('Diopside', 216.5504), 'WO': ('Wollastonite', 116.1617), 'EN': ('Enstatite', 100.3887),
              'FO': ('Forsterite', 140.6931), 'CS': ('Larnite', 172.2391), 'HM': ('Hematite', 159.6882),
              'TN': ('Titanite', 196.0275), 'PF': ('Perovskite', 135.9432), 'RU': ('Rutile', 79.8658),
              'AP': ('Apatite', 328.8691887), 'CC': ('Calcite', 100.0869), 'Z': ('Zircon', 183.3071)})

    def _prepare(self, oxides):
        o = {k: max(0.0, float(oxides.get(k, 0) or 0)) for k in self.ELEVEN}
        tot = sum(o.values())
        if tot <= 0:
            return o
        o = {k: v * 100.0 / tot for k, v in o.items()}           # step 4: 100 % anhydrous
        mn, fe = o['MnO'] / self.FW['MnO'], o['FeO'] / self.FW['FeO']
        self._mcorr = (mn * self.FW['MnO'] + fe * self.FW['FeO']) / (mn + fe) if mn + fe > 0 else self.FW['FeO']
        return o

    def _weight(self, key):
        m = getattr(self, '_mcorr', self.FW['FeO'])              # corrected FeO weight, Tables 3 and 4
        return {'FS': m + 60.0843, 'FA': 2 * m + 60.0843, 'MT': m + 159.6882, 'IL': m + 79.8658,
                'Fe-DI': m + 176.2460}.get(key, self.W[key][1])


# ============================================================================
# NIGGLI ENGINE
# ============================================================================

class NiggliEngine(NormEngine):
    """Niggli values (si, al, fm, c, alk, k, mg ...). The catanorm itself is CatanormEngine below."""

    def calculate_niggli_numbers(self, oxides: Dict[str, float]) -> Dict[str, float]:
        m = self.oxides_to_mol(oxides)
        total = sum(m.values())
        if total == 0:
            return {}
        s = lambda k: m.get(k, 0) * 1000 / total
        fe_total = m.get('FeO', 0) + m.get('Fe2O3', 0) * 2
        mg_total = m.get('MgO', 0)
        k_total = m.get('K2O', 0)
        na_total = m.get('Na2O', 0)
        return {
            'si':  s('SiO2'), 'al': s('Al2O3'),
            'fm':  (m.get('FeO',0)+m.get('MgO',0)+m.get('MnO',0))*1000/total,
            'c':   s('CaO'),  'alk': (m.get('Na2O',0)+m.get('K2O',0))*1000/total,
            'ti':  s('TiO2'), 'p':  s('P2O5'),
            'mg':  mg_total/(mg_total+fe_total) if (mg_total+fe_total) > 0 else 0,
            'k':   k_total/(k_total+na_total) if (k_total+na_total) > 0 else 0,
        }


class CatanormEngine(NiggliEngine):
    """Niggli's molecular norm, the catanorm, as given by Barth, Theoretical Petrology (Wiley, 1962), pp. 66-69 and
    338-339. The CIPW rules are applied to cation proportions (rules 1-10 of p. 68); a mineral unit holds ONE cation,
    so MgSiO3 = 2 En, NaAlSi3O8 = 5 Ab, and so on. The result is returned as moles of the MineralDatabase formula
    (cation units / cations in the formula), so mw * mol is the weight of the mineral.

    Checked against Barth's worked example, Table III-9 (olivine basalt, Gough Island), see tests/test_normative.py.
    Rules that Barth's list does not give and that are my reading: diopside is always formed from wollastonite and
    the (En + Fs) of the same Mg:Fe ratio (the standard CIPW convention, Barth writes it under rule 10b); TiO2 left
    over after ilmenite is reported as rutile; alkalis left after Al (K) or after Fe3+ (Na) go to the metasilicates
    (Ks, Ns) as in the CIPW norm, so that no mass is lost in peralkaline rocks. Not covered by the printed rules, and
    so left out: S (pyrite, rule 3) and any silica still missing after kaliophilite."""

    def calculate_catanorm(self, oxides: Dict[str, float], **kw) -> Dict[str, float]:
        m = self.oxides_to_mol(oxides)
        g = lambda k: max(0.0, m.get(k, 0.0))
        si, ti, al, fe3 = g('SiO2'), g('TiO2'), 2 * g('Al2O3'), 2 * g('Fe2O3')   # cation numbers
        fe2, mg, ca = g('FeO') + g('MnO'), g('MgO'), g('CaO')
        na, k, p, c = 2 * g('Na2O'), 2 * g('K2O'), 2 * g('P2O5'), g('CO2')
        mins: Dict[str, float] = {}

        def add(name, amount):
            if amount > 1e-12:
                mins[name] = mins.get(name, 0.0) + amount

        cc = min(c, ca); add('Calcite', cc); ca -= cc                       # rule 1
        ap = min(p, ca / (5.0 / 3.0)); add('Apatite', ap / 3.0); ca -= ap * 5.0 / 3.0   # rule 2: Ca = 1.67 x P
        il = min(ti, fe2); add('Ilmenite', il); ti -= il; fe2 -= il         # rule 4
        add('Rutile', ti)
        o = min(k, al); al -= o; add('Orthoclase', o); si -= 3 * o          # rule 5
        k_ex = k - o; add('Potassium metasilicate', k_ex / 2.0); si -= k_ex / 2.0   # not in Barth's list (see docstring)
        a = min(na, al); al -= a; add('Albite', a); si -= 3 * a
        na_ex = na - a
        if na_ex > 1e-12:                                                   # rule 7a: Na over Al -> acmite, no anorthite
            ac = min(na_ex, fe3); add('Aegirine', ac); fe3 -= ac; si -= 2 * ac
            na_ex -= ac; add('Sodium metasilicate', na_ex / 2.0); si -= na_ex / 2.0   # not in Barth's list (see docstring)
        else:                                                               # rule 6a-6c
            an = min(ca, al / 2.0); add('Anorthite', an); ca -= an; al -= 2 * an; si -= 2 * an
            add('Corundum', al / 2.0)
        mt_fe2 = min(fe3 / 2.0, fe2); mt_fe3 = 2 * mt_fe2                   # rule 7b: 2 Fe3+ with 1 Fe2+
        add('Magnetite', mt_fe2); fe3 -= mt_fe3; fe2 -= mt_fe2
        add('Hematite', fe3 / 2.0)                                          # rule 7c
        wo = ca; si -= wo                                                   # rule 8
        mf = mg + fe2; si -= mf                                             # rule 9, provisional hypersthene
        xm = mg / mf if mf > 0 else 0.0
        di = min(wo, mf)                                                    # rule 10b: Wo + (En + Fs) -> Di
        add('Diopside', di * xm); add('Hedenbergite', di * (1 - xm))
        wo -= di; mf -= di                                                  # the Si of Wo and Hy is the Si of Di
        add('Wollastonite', wo)
        hy = mf
        deficit = max(0.0, -si)
        if deficit > 1e-12 and hy > 0:                                      # rule 10c: 4En = 3Fo + 1Q
            conv = min(2 * deficit, hy)                                     # M cations of hypersthene turned into olivine
            add('Forsterite', conv * xm / 2.0); add('Fayalite', conv * (1 - xm) / 2.0)
            hy -= conv; si += conv / 2.0; deficit = max(0.0, -si)
        add('Enstatite', hy * xm); add('Ferrosilite', hy * (1 - xm))
        if deficit > 1e-12 and mins.get('Albite', 0.0) > 0:                 # rule 10d: 5Ab = 3Ne + 2Q
            x = min(deficit / 2.0, mins['Albite']); mins['Albite'] -= x; add('Nepheline', x); si += 2 * x; deficit = max(0.0, -si)
        if deficit > 1e-12 and mins.get('Orthoclase', 0.0) > 0:             # rule 10e: 5Or = 4Lc + 1Q
            x = min(deficit, mins['Orthoclase']); mins['Orthoclase'] -= x; add('Leucite', x); si += x; deficit = max(0.0, -si)
        if deficit > 1e-12 and mins.get('Leucite', 0.0) > 0:                # rule 10f: 4Lc = 3Kp + 1Q
            x = min(deficit, mins['Leucite']); mins['Leucite'] -= x; add('Kalsilite', x); si += x
        if si > 1e-12:                                                      # rule 10a
            add('Quartz', si)
        return {n: v for n, v in mins.items() if v > 1e-9}


class BarthMesonormEngine(NormEngine):
    """Mesonorm of Barth, Theoretical Petrology (Wiley, 1962, 2nd ed.), pp. 338-342: steps 1-11 of p. 340 and the
    worked example of Table IV-9 (average amphibolite, pre-Cambrian of S. Norway), in cation units (one cation per
    mineral unit; biotite = 1/8 KAlMg3Si3O10(OH)2, actinolite = 1/15 Ca2Mg5Si8O22(OH)2, edenite = 1/16
    NaCa2Mg5AlSi7O22(OH)2, riebeckite = 1/15 Na2Fe3(2+)Fe2(3+)Si8O22(OH)2, sphene = 1/3 CaTiSiO5, spinel = 1/3 MgAl2O4).
    Ferrous iron, Mn and Mg left after magnetite are pooled as Mg'. Minerals with Mg' are returned with the mass of
    their hydrous formula at the analysis's Mg:Fe ratio, as moles of the MineralDatabase formula (mw * mol = weight).

    Checked on Table IV-9 (see tests/test_normative.py), which exercises the actinolite + hypersthene path only.
    The order and the branches follow the rule set of Hutchison & Jeacocke (1971) as printed in Hutchison (1974),
    Laboratory Handbook of Petrographic Techniques, Exercise 13.21 (after Barth 1962a): biotite from the provisional
    orthoclase first, then actinolite (Mg' short: all of it, Ca left over is wollastonite; Ca short: all of the Ca,
    Mg' left over is hypersthene), riebeckite, hematite, rutile, and the metasilicates for K or Na left over. Those
    branches are taken from the printed rules but no printed example exercises them. Pyrite (needs S) and the
    'pyroxene' alternative 2 of that exercise are not done. If silica is still missing after the desilification
    steps of rule 11, the rest is left out."""

    AW = {'Si': 28.086, 'Ti': 47.867, 'Al': 26.982, 'Fe': 55.845, 'Mg': 24.305, 'Ca': 40.078, 'Na': 22.990, 'K': 39.098,
          'P': 30.974, 'O': 15.999, 'H': 1.008, 'C': 12.011}

    def calculate(self, oxides: Dict[str, float], **kw) -> Dict[str, float]:
        m = self.oxides_to_mol(oxides)
        g = lambda k: max(0.0, m.get(k, 0.0))
        A = self.AW
        si, ti, al, fe3 = g('SiO2'), g('TiO2'), 2 * g('Al2O3'), 2 * g('Fe2O3')
        fe2, mg, ca = g('FeO') + g('MnO'), g('MgO'), g('CaO')
        na, k, p, c = 2 * g('Na2O'), 2 * g('K2O'), 2 * g('P2O5'), g('CO2')
        res: Dict[str, float] = {}                         # mineral -> moles of the MineralDatabase formula
        self.cation_units = units = {}                     # mineral -> Barth's cation units (for checking against Table IV-9)
        U = {'Quartz': 1, 'Corundum': 2, 'Orthoclase': 5, 'Albite': 5, 'Anorthite': 5, 'Nepheline': 3, 'Wollastonite': 2,
             'Enstatite': 2, 'Ferrosilite': 2, 'Forsterite': 3, 'Fayalite': 3, 'Diopside': 4, 'Hedenbergite': 4,
             'Magnetite': 3, 'Hematite': 2, 'Rutile': 1, 'Calcite': 2, 'Titanite': 3, 'Biotite': 8, 'Actinolite': 15,
             'Edenite': 16, 'Riebeckite': 15, 'Spinel': 3, 'Hercynite': 3,
             'Potassium metasilicate': 3, 'Sodium metasilicate': 3}

        def put(name, mol_formula, mass_formula):          # moles of formula -> moles of the DB formula
            if mol_formula > 1e-12:
                res[name] = res.get(name, 0.0) + mol_formula * mass_formula / MineralDatabase.MINERALS[name].mw
                units[name] = units.get(name, 0.0) + mol_formula * U[name]
        O, H = A['O'], A['H']
        # 1 calcite, 2 apatite, 4 sphene
        cc = min(c, ca); put('Calcite', cc, A['Ca'] + A['C'] + 3 * O); ca -= cc
        ap = min(p, ca / (5.0 / 3.0)); ca -= ap * 5.0 / 3.0
        res['Apatite'] = ap / 3.0 if ap > 1e-12 else 0.0
        units['Apatite'] = ap * 8.0 / 3.0
        sph = min(ti, ca); put('Titanite', sph, A['Ca'] + A['Ti'] + A['Si'] + 5 * O); ti -= sph; ca -= sph; si -= sph
        put('Rutile', ti, A['Ti'] + 2 * O)
        # 5 alkali feldspars, provisionally
        orr = min(k, al); al -= orr; si -= 3 * orr
        k_ex = k - orr
        put('Potassium metasilicate', k_ex / 2.0, 2 * A['K'] + A['Si'] + 3 * O); si -= k_ex / 2.0
        ab = min(na, al); al -= ab; si -= 3 * ab
        na_ex = na - ab
        # 6a riebeckite from Na over Al, an equal amount of Fe3+ and 1.5 Fe2+ per Na; 6b magnetite
        ri = min(na_ex, fe3, fe2 / 1.5)
        if ri > 1e-12:
            put('Riebeckite', ri / 2.0, 2 * A['Na'] + 5 * A['Fe'] + 8 * A['Si'] + 24 * O + 2 * H)
            na_ex -= ri; fe3 -= ri; fe2 -= 1.5 * ri; si -= 4 * ri
        put('Sodium metasilicate', na_ex / 2.0, 2 * A['Na'] + A['Si'] + 3 * O); si -= na_ex / 2.0; na_ex = 0.0
        mt = min(fe3 / 2.0, fe2); put('Magnetite', mt, 3 * A['Fe'] + 4 * O); fe3 -= 2 * mt; fe2 -= mt
        put('Hematite', fe3 / 2.0, 2 * A['Fe'] + 3 * O)
        # 7 pooled Mg', Al', Ca'
        mp = mg + fe2
        xm = mg / mp if mp > 0 else 1.0
        mM = xm * A['Mg'] + (1 - xm) * A['Fe']
        # 8 anorthite, 9 corundum
        an = min(ca, al / 2.0); put('Anorthite', an, A['Ca'] + 2 * A['Al'] + 2 * A['Si'] + 8 * O)
        ca -= an; al -= 2 * an; si -= 2 * an
        cor = al / 2.0
        # biotite first (Hutchison & Jeacocke 1971, step 9: 5Or + 3Mg' = 8Bi, limited by Mg' or by Or)
        bi = min(3.0 * orr, mp) if mp > 1e-12 else 0.0                    # Mg' cations used: 3 per Or formula
        orr_left = orr - bi / 3.0
        put('Biotite', bi / 3.0, A['K'] + A['Al'] + 3 * mM + 3 * A['Si'] + 12 * O + 2 * H)
        mp_left = mp - bi
        # actinolite from the Ca' and Mg' that remain (Hutchison 1974, Ex. 13.21 step 10, alternative 1); Ca left over is
        # wollastonite, Mg' left over is hypersthene
        act = 0.0                                          # moles of formula Ca2Mg5Si8O22(OH)2
        if ca > 1e-12 and mp_left > 1e-12:
            act = ca / 2.0 if mp_left >= 2.5 * ca else mp_left / 5.0
        ca_left = ca - 2 * act; mp_left -= 5 * act; di = 0.0
        si -= 8 * act
        wo = max(0.0, ca_left)
        if wo > 1e-12:
            put('Wollastonite', wo, A['Ca'] + A['Si'] + 3 * O); si -= wo
        hy = max(0.0, mp_left); si -= hy                                  # hypersthene: Mg' + equal Si
        ol = sp = ed = 0.0
        # 11 desilification, in Barth's order
        deficit = max(0.0, -si)
        if deficit > 1e-12 and ab > 0 and act > 0:                         # 11a: 5Ab + 15Act = 16Ed + 4Q (1 NaAlSi3O8 + 1 Ca2Mg5Si8 -> 1 Ed + 4 SiO2)
            x = min(deficit / 4.0, ab, act); ed = x; ab -= x; act -= x; si += 4 * x; deficit = max(0.0, -si)
        if deficit > 1e-12 and hy > 0:                                     # 11b: 4Hy = 3Ol + Q
            conv = min(2 * deficit, hy); ol = conv / 2.0; hy -= conv; si += conv / 2.0; deficit = max(0.0, -si)
        if deficit > 1e-12 and ol > 0 and cor > 0:                         # 3Ol + 4C = 6Sp + Q (per Mg2SiO4: 2 Al2O3 -> 2 MgAl2O4)
            x = min(deficit, ol, cor / 2.0); ol -= x; sp = 2 * x; cor -= 2 * x; si += x
            deficit = max(0.0, -si)
        if deficit > 1e-12 and ab > 0:                                     # 5Ab = 3Ne + 2Q
            x = min(deficit / 2.0, ab); ab -= x; put('Nepheline', x, A['Na'] + A['Al'] + A['Si'] + 4 * O); si += 2 * x
        put('Corundum', cor, 2 * A['Al'] + 3 * O)
        put('Orthoclase', orr_left, A['K'] + A['Al'] + 3 * A['Si'] + 8 * O)
        put('Albite', ab, A['Na'] + A['Al'] + 3 * A['Si'] + 8 * O)
        put('Actinolite', act, 2 * A['Ca'] + 5 * mM + 8 * A['Si'] + 24 * O + 2 * H)
        put('Edenite', ed, A['Na'] + 2 * A['Ca'] + 5 * mM + A['Al'] + 7 * A['Si'] + 24 * O + 2 * H)
        for (n_mg, n_fe, a_mol, f_mg, f_fe) in (
                ('Diopside', 'Hedenbergite', di, A['Ca'] + A['Mg'] + 2 * A['Si'] + 6 * O, A['Ca'] + A['Fe'] + 2 * A['Si'] + 6 * O),
                ('Enstatite', 'Ferrosilite', hy, A['Mg'] + A['Si'] + 3 * O, A['Fe'] + A['Si'] + 3 * O),
                ('Forsterite', 'Fayalite', ol, 2 * A['Mg'] + A['Si'] + 4 * O, 2 * A['Fe'] + A['Si'] + 4 * O)):
            put(n_mg, a_mol * xm, f_mg); put(n_fe, a_mol * (1 - xm), f_fe)
        put('Spinel', sp * xm, A['Mg'] + 2 * A['Al'] + 4 * O); put('Hercynite', sp * (1 - xm), A['Fe'] + 2 * A['Al'] + 4 * O)
        if si > 1e-12:
            put('Quartz', si, A['Si'] + 2 * O)
        return {n: v for n, v in res.items() if v > 1e-9}


# ============================================================================
# GRANITE MESONORM (Parslow 1969)
# ============================================================================

class ParslowEngine(NormEngine):
    """Granite mesonorm of Parslow (1969), Mineral. Mag. 37:262-269 (biotite-only version).

    Built from the method as the paper describes it in words (the paper's table of results is "available from
    the author" and is not in the paper): a CIPW norm in which a biotite step is introduced after magnetite and
    before the felsic minerals, replacing ilmenite and hypersthene. All TiO2, MgO and FeO (MnO added to FeO;
    after magnetite) go into biotite of the average formula K2(Ti,Mg,Fe2+)6(Si6Al2O20)(OH,F)4, that is
    K2O.6RO.Al2O3.6SiO2.(2H2O) per unit; Ti is counted as one of the six R cations. The K2O, Al2O3 and SiO2 so
    used are no longer available to orthoclase, so orthoclase falls and quartz rises. Biotite is returned
    anhydrous (like Hutchison's biotite), so the norm conserves the mass of the oxides.

    Choices that are mine, because the paper does not say: (1) when K2O, Al2O3 or SiO2 is not enough for all of
    the R cations, the rest of Ti, Mg and Fe go through the standard CIPW steps (ilmenite, diopside, hypersthene);
    (2) magnetite is formed before biotite from FeO and Fe2O3 as in the CIPW norm, but not when alkalis exceed
    alumina (peralkaline), where the CIPW order (aegirine first) is kept. NOT included: primary muscovite, which
    the paper adds from modal data (K2Al4(Si6Al2O20)(OH,F)4), so rocks with primary muscovite keep too much
    orthoclase. It is not checked against numbers from the paper, because there are none to compare with."""

    def calculate(self, oxides: Dict[str, float], **kw) -> Dict[str, float]:
        m = self.oxides_to_mol(oxides)
        g = lambda k: max(0.0, m.get(k, 0.0))
        si, al, fe3 = g('SiO2'), g('Al2O3'), g('Fe2O3')
        fe2, mg, k, ti, na = g('FeO') + g('MnO'), g('MgO'), g('K2O'), g('TiO2'), g('Na2O')
        out: Dict[str, float] = {}
        mt = 0.0
        if k + na <= al:                                   # not peralkaline: magnetite before biotite
            mt = min(fe3, fe2); fe3 -= mt; fe2 -= mt
            if mt > 0: out['Magnetite'] = mt
        r = ti + mg + fe2
        n = min(r / 6.0, k, al, si / 6.0) if r > 0 else 0.0
        if n > 1e-12:
            f = 6.0 * n / r                                # share of each R cation taken by biotite
            ti_b, mg_b, fe_b = ti * f, mg * f, fe2 * f
            mass = (n * (self.OXIDE_MW['K2O'] + self.OXIDE_MW['Al2O3'] + 6 * self.OXIDE_MW['SiO2'])
                    + ti_b * self.OXIDE_MW['TiO2'] + mg_b * self.OXIDE_MW['MgO'] + fe_b * self.OXIDE_MW['FeO'])
            out['Biotite'] = mass / MineralDatabase.MINERALS['Biotite'].mw
            k -= n; al -= n; si -= 6 * n; ti -= ti_b; mg -= mg_b; fe2 -= fe_b
        rest = dict(oxides)
        for ox, mol in (('SiO2', si), ('Al2O3', al), ('Fe2O3', fe3), ('FeO', fe2), ('MgO', mg), ('K2O', k), ('TiO2', ti)):
            rest[ox] = mol * self.OXIDE_MW[ox]
        rest['MnO'] = 0.0
        for name, v in CIPWEngine().calculate(rest).items():
            out[name] = out.get(name, 0.0) + v
        return {a: b for a, b in out.items() if b > 1e-9}


# ============================================================================
# RITTMANN ENGINE
# ============================================================================

class RittmannEngine(NormEngine):
    """Rittmann's SATURATED NORM, Key 1 of A. Rittmann (1973), Stable Mineral Assemblages of Igneous Rocks
    (Springer, Berlin), pp. 88-91, in his atom units (atoms = 1000 x cation moles per 100 g).
    Only Key 1 is implemented: the further Keys 2-4 (which turn the saturated norm into the stable mineral
    assemblage of a facies, using graphs and about 40 branching steps) are not. A silica-undersaturated rock
    therefore ends with a negative delta-Q: the silica missing is reported through the window's mass-balance
    warning, and no Hy-to-olivine or Ab-to-nepheline step is made.

    Checked against Rittmann's Example No. 1 (Hawaiian tholeiitic basalt, p. 140) and Example No. 2 (alkali basalt,
    p. 143): both are saturated norms of type 7 (anorthite + wollastonite), with Fig. 40 line X2. The other types
    are transcribed from the printed tables but no printed example exercises them here:
      6 sillimanite (Al > 2Ca+Na+K-3.33P), 7 anorthite + wollastonite (Na+K <= Al <= 2Ca+Na+K-3.33P),
      8 acmite (Al < Na+K <= Al+Fe3+), 9 acmite + sodium metasilicate (Na+K > Al+Fe3+, K <= Al),
      10 K-acmite (K > Al). Type 10 is my reading of a table whose lower half was not seen; leftovers there (Fe3+ or K
      that no mineral takes) go to hematite and potassium metasilicate, which is my addition. K > Al is tested before
      the Al < Na+K <= Al+Fe3+ case because type 8 would otherwise need a negative albite.
    Fig. 40 (standardised magnetite factor against Na+K, three straight lines) was read from the printed graph
    (pixel measurement): X1 = 0.103 + 0.000985 (Na+K), X2 = 0.121 + 0.00119 (Na+K), X3 = 0.124 + 0.00178 (Na+K),
    Na+K in atoms as above, the graph ends near 420. X2 reproduces the two printed values (0.212 at 77, 0.258 at 112).
    X1 (types 6 and 8) and X3 (type 7 with Il < 25) have no printed value to check against.
    Cr, Ni, Ba, Sr, Li, Cl, F and sulfide sulfur are not handled (no input of the toolkit is lost silently: they are
    outside the mass-balance oxides, or show up in its warning). Ti beyond Fe goes to rutile (my addition)."""

    FIG40 = {'X1': (0.103, 0.000985), 'X2': (0.121, 0.00119), 'X3': (0.124, 0.001783)}

    def _x(self, line: str, na_k_atoms: float) -> float:
        a, b = self.FIG40[line]
        return a + b * min(max(na_k_atoms, 0.0), 420.0)

    def calculate(self, oxides: Dict[str, float], **kw) -> Dict[str, float]:
        m = self.oxides_to_mol(oxides)
        g = lambda k: max(0.0, m.get(k, 0.0))
        si, ti, al = g('SiO2'), g('TiO2'), 2 * g('Al2O3')
        fe3, fe2, mg = 2 * g('Fe2O3'), g('FeO') + g('MnO'), g('MgO')
        ca, na, k, p = g('CaO'), 2 * g('Na2O'), 2 * g('K2O'), 2 * g('P2O5')
        co2, so3, zr = g('CO2'), g('SO3'), g('ZrO2')
        res: Dict[str, float] = {}

        def put(name, amount):
            if amount > 1e-12:
                res[name] = res.get(name, 0.0) + amount

        # step 4: occasional minerals
        cc = min(co2, ca); put('Calcite', cc); ca -= cc
        ah = min(so3, ca); put('Anhydrite', ah); ca -= ah
        th = min(so3 - ah, na / 2.0); put('Thenardite', th); na -= 2 * th
        z = min(zr, si); put('Zircon', z); si -= z
        # apatite, ilmenite
        c_ap = 5.0 / 3.0 * p
        c1 = 2 * ca + na + k - 2 * c_ap                    # Al limit of type 7, 2Ca + Na + K - 3.33P
        ca -= c_ap; put('Apatite', p / 3.0)
        fe = fe3 + fe2
        il = min(ti, fe); put('Ilmenite', il)
        put('Rutile', ti - il)
        nk = na + k
        il_atoms = 2000.0 * il                            # Rittmann's atoms (x 1000); Il = 2 Ti
        # step 5: which of the five saturated norms
        if k > al:
            typ = 10
        elif al > c1:
            typ = 6
        elif nk <= al:
            typ = 7
        elif nk <= al + fe3:
            typ = 8
        else:
            typ = 9
        self.norm_type = typ
        hy_mg = mg
        if typ in (6, 7):
            x = self._x('X1' if typ == 6 else ('X2' if il_atoms >= 25 else 'X3'), nk * 1000.0)
            mt0 = x * max(fe - il, 0.0); put('Magnetite', mt0 / 3.0)
            fe_s = fe - il - mt0
            put('Orthoclase', k); put('Albite', na)
            al_s = al - nk
            if typ == 7:
                ca_s = ca - 0.5 * al_s
                put('Anorthite', al_s / 2.0); put('Wollastonite', ca_s)
                si_p = 3 * nk + al_s + ca_s + hy_mg + fe_s
            else:
                put('Anorthite', ca)
                al_s = al_s - 2 * ca
                put('Sillimanite', al_s / 2.0)
                si_p = 3 * nk + 2 * ca + 0.5 * al_s + hy_mg + fe_s
        elif typ == 8:
            put('Orthoclase', k)
            ab = al - k; put('Albite', ab)
            na_s = na - ab; put('Aegirine', na_s)
            x = self._x('X1', nk * 1000.0)
            mt0 = x * max(fe - il - na_s, 0.0); put('Magnetite', mt0 / 3.0)
            fe_s = fe - il - na_s - mt0
            put('Wollastonite', ca)
            si_p = 3 * al + 2 * na_s + ca + hy_mg + fe_s
        else:                                             # types 9 and 10: all Fe3+ goes to acmite, Ti to Fe2+ first
            if il >= fe2:                                 # Ti beyond Fe2+ takes Fe3+ as well (printed note under type 9)
                ac_fe3 = fe3 - (il - fe2); fe_s = 0.0
            else:
                ac_fe3 = fe3; fe_s = fe2 - il
            if typ == 9:
                put('Orthoclase', k)
                ab = al - k; put('Albite', ab)
                put('Aegirine', ac_fe3)
                na_s = na - ab - ac_fe3
                put('Sodium metasilicate', na_s / 2.0)
                put('Wollastonite', ca)
                si_p = 3 * (k + ab) + 2 * ac_fe3 + 0.5 * na_s + ca + hy_mg + fe_s
            else:
                put('Orthoclase', al)
                k_s = k - al
                kac = min(k_s, ac_fe3); put('Potassium metasilicate', (k_s - kac) / 2.0)
                f3 = ac_fe3 - kac
                ac = min(f3, na); put('Aegirine', ac)
                put('Hematite', (f3 - ac) / 2.0)
                na_s = na - ac; put('Sodium metasilicate', na_s / 2.0)
                put('Wollastonite', ca)
                si_p = 3 * al + 2 * (kac + ac) + 0.5 * na_s + 0.5 * (k_s - kac) + ca + hy_mg + fe_s
                put('K-acmite', kac)
        put('Enstatite', hy_mg); put('Ferrosilite', fe_s)
        self.delta_q = (si - si_p) * 1000.0               # Rittmann's atoms
        put('Quartz', si - si_p)
        return {n: v for n, v in res.items() if v > 1e-9}


# ============================================================================
# SINCLAS ENGINE
# ============================================================================

class SINCLASEngine(NormEngine):
    def calculate(self, oxides: Dict[str, float], **kw) -> Dict[str, float]:
        oxides = dict(oxides)
        sio2 = oxides.get('SiO2', 0)
        # Optimize Fe ratio
        ratio = (0.2 if sio2 < 45 else 0.3 if sio2 < 52 else 0.4 if sio2 < 57
                 else 0.5 if sio2 < 63 else 0.6 if sio2 < 69 else 0.7)
        fe2o3 = oxides.get('Fe2O3', 0)
        feo = oxides.get('FeO', 0)
        total_fe_fe2o3 = fe2o3 + feo * 159.688 / 143.688
        oxides['Fe2O3'] = total_fe_fe2o3 * ratio
        oxides['FeO'] = (total_fe_fe2o3 - oxides['Fe2O3']) * 143.688 / 159.688
        return CIPWEngine().calculate(oxides)


# ============================================================================
# VOLUME % CALCULATOR
# ============================================================================

def calculate_vol_percent(mineral_wt: Dict[str, float]) -> tuple:
    """Convert wt% to vol% using mineral densities.

    Returns:
        (vol_pct_dict, warnings_list)  — warnings is empty when all densities are known.
    """
    _DEFAULT_DENSITY = 2.70  # g/cm³ – crustal average fallback
    vol = {}
    warnings = []
    for mineral, wt in mineral_wt.items():
        info = MineralDatabase.MINERALS.get(mineral)
        if info is None or info.density <= 0:
            density = _DEFAULT_DENSITY
            warnings.append(
                f"⚠  {mineral}: density unknown, assumed {_DEFAULT_DENSITY} g/cm³ (Vol% approximate)"
            )
        else:
            density = info.density
        vol[mineral] = wt / density
    total_vol = sum(vol.values())
    if total_vol > 0:
        return {k: v / total_vol * 100 for k, v in vol.items()}, warnings
    return vol, warnings


# ============================================================================
# PLOT HELPERS
# ============================================================================

def _ternary_coords(a, b, c):
    """Convert ternary (a,b,c) normalized to Cartesian (x,y)."""
    total = a + b + c
    if total == 0:
        return 0.5, 0.288
    a, b, c = a/total, b/total, c/total
    x = 0.5*(2*b + c)/(a + b + c)
    y = (np.sqrt(3)/2) * c / (a + b + c)
    return x, y

def draw_ternary(ax, title, labels, point, color='red', regions=None):
    """Draw a ternary diagram with a single data point and optional named regions.

    Parameters
    ----------
    regions : list of dict, optional
        Each dict: {'abc': (a, b, c), 'label': str, 'ha': str, 'va': str, 'style': dict}
        abc are un-normalised ternary coordinates of the text anchor.
    """
    verts = np.array([[0, 0], [1, 0], [0.5, np.sqrt(3) / 2]])

    # Background fill for readability
    triangle = plt.Polygon(verts, facecolor='#fafafa', edgecolor='black', linewidth=1.5, zorder=0)
    ax.add_patch(triangle)

    # Grid lines at 20 % intervals
    for pct in [0.2, 0.4, 0.6, 0.8]:
        for i in range(3):
            p1 = (1 - pct) * verts[i] + pct * verts[(i + 1) % 3]
            p2 = (1 - pct) * verts[i] + pct * verts[(i + 2) % 3]
            ax.plot([p1[0], p2[0]], [p1[1], p2[1]], color='#cccccc', lw=0.5, zorder=1)
            # Tick label on first side only (bottom)
            if i == 0 and pct in [0.2, 0.4, 0.6, 0.8]:
                ax.text(p1[0], p1[1] - 0.04, f"{int(pct*100)}", fontsize=5,
                        ha='center', va='top', color='#888')

    # Vertex labels (bold, slightly outside)
    offsets = [(-0.10, -0.06), (1.06, -0.06), (0.5, np.sqrt(3) / 2 + 0.06)]
    ha_list  = ['right', 'left', 'center']
    for lbl, off, ha in zip(labels, offsets, ha_list):
        ax.text(off[0], off[1], lbl, ha=ha, va='center',
                fontsize=9, fontweight='bold', zorder=5)

    # Named rock-field regions (beginner helpers)
    if regions:
        for reg in regions:
            a, b, c = reg['abc']
            rx, ry = _ternary_coords(a, b, c)
            default_style = dict(fontsize=6, color='#444', ha=reg.get('ha','center'),
                                 va=reg.get('va','center'), style='italic',
                                 bbox=dict(boxstyle='round,pad=0.15', fc='white',
                                           ec='none', alpha=0.6))
            default_style.update(reg.get('style', {}))
            ax.text(rx, ry, reg['label'], zorder=4, **default_style)

    # Data point
    a, b, c = point
    x, y = _ternary_coords(a, b, c)
    ax.scatter([x], [y], color=color, s=90, zorder=6, edgecolors='white', linewidths=0.6)
    total = a + b + c
    if total > 0:
        pct = (a/total*100, b/total*100, c/total*100)
        ax.annotate(f"  {pct[0]:.0f}/{pct[1]:.0f}/{pct[2]:.0f}",
                    (x, y), fontsize=6, zorder=7, color=color)

    ax.set_xlim(-0.18, 1.18)
    ax.set_ylim(-0.13, 1.06)
    ax.set_aspect('equal')
    ax.axis('off')
    ax.set_title(title, fontsize=9, pad=4)


# Named regions for standard ternary diagrams
_QORAB_REGIONS = [
    {'abc': (80,10,10), 'label': 'Quartzolite',         'ha': 'center'},
    {'abc': (35,55,10), 'label': 'Alkali granite',      'ha': 'center'},
    {'abc': (35,20,45), 'label': 'Granite',             'ha': 'center'},
    {'abc': (35, 5,60), 'label': 'Granodiorite',        'ha': 'center'},
    {'abc': (15,55,30), 'label': 'Syenite',             'ha': 'center'},
]
_OABAN_REGIONS = [
    {'abc': (80,15, 5), 'label': 'Alkali feldspar',     'ha': 'center'},
    {'abc': (30,55,15), 'label': 'Granite plag.',       'ha': 'center'},
    {'abc': (10,50,40), 'label': 'Andesine field',      'ha': 'center'},
    {'abc': ( 5,20,75), 'label': 'Calcic plag.',        'ha': 'center'},
]
_ENFSWO_REGIONS = [
    {'abc': (80,10,10), 'label': 'Orthopyroxene',       'ha': 'center'},
    {'abc': (40,40,20), 'label': 'Pigeonite',           'ha': 'center'},
    {'abc': (30,15,55), 'label': 'Augite/Diopside',     'ha': 'center'},
    {'abc': (10,60,30), 'label': 'Hedenbergite',        'ha': 'center'},
]
_FOFAEN_REGIONS = [
    {'abc': (80,10,10), 'label': 'Fo-rich olivine',     'ha': 'center'},
    {'abc': (10,80,10), 'label': 'Fa-rich olivine',     'ha': 'center'},
    {'abc': (10,10,80), 'label': 'Enstatite field',     'ha': 'center'},
]


def make_charts(results_wt: Dict[str, float]) -> 'plt.Figure':
    """Generate pie chart + 3 ternary diagrams."""
    fig = plt.figure(figsize=(8, 6))
    fig.suptitle("Normative Diagrams", fontsize=12, fontweight='bold')

    # ---- PIE CHART ----
    ax_pie = fig.add_axes([0.02, 0.52, 0.45, 0.42])
    GROUPS = {
        'Quartz/SiO2': ['Quartz','Tridymite','Cristobalite'],
        'Alkali Fsp':  ['Orthoclase','Sanidine','Microcline'],
        'Plagioclase': ['Albite','Oligoclase','Andesine','Labradorite','Bytownite','Anorthite'],
        'Feldspathoids':['Nepheline','Leucite','Kalsilite','Sodalite','Nosean','Cancrinite'],
        'Pyroxenes':   ['Diopside','Hedenbergite','Hypersthene','Enstatite','Ferrosilite','Augite','Pigeonite','Aegirine','Jadeite'],
        'Amphiboles':  ['Hornblende','Tremolite','Actinolite','Glaucophane'],
        'Micas':       ['Biotite','Muscovite','Phlogopite','Annite','Lepidolite'],
        'Olivine':     ['Olivine','Forsterite','Fayalite'],
        'Oxides':      ['Magnetite','Ilmenite','Hematite','Rutile','Anatase','Chromite','Corundum','Spinel','Perovskite'],
        'Others':      [],  # catch-all
    }
    # Semantic colour palette: geologically meaningful per group
    GROUP_COLORS = {
        'Quartz/SiO2':  '#a8d8ea',   # pale blue  – felsic/silica
        'Alkali Fsp':   '#e8a87c',   # warm salmon – K-feldspar
        'Plagioclase':  '#f4d35e',   # yellow-gold – plagioclase
        'Feldspathoids':'#d4a5e8',   # lavender   – undersaturated
        'Pyroxenes':    '#4a7c59',   # dark green  – mafic
        'Amphiboles':   '#2d6a4f',   # deep green  – mafic
        'Micas':        '#c9a84c',   # ochre       – pelitic
        'Olivine':      '#52b788',   # medium green – ultramafic
        'Oxides':       '#7b2d8b',   # purple      – oxides
        'Others':       '#adb5bd',   # neutral grey
    }
    known = {m for grp in GROUPS.values() for m in grp}
    pie_vals, pie_labels, pie_colors = [], [], []
    for grp, members in GROUPS.items():
        v = sum(results_wt.get(m, 0) for m in members)
        if grp == 'Others':
            v += sum(results_wt.get(m, 0) for m in results_wt if m not in known)
        if v > 0.5:
            pie_vals.append(v)
            pie_labels.append(f"{grp}\n{v:.1f}%")
            pie_colors.append(GROUP_COLORS.get(grp, '#adb5bd'))

    ax_pie.pie(pie_vals, labels=pie_labels, colors=pie_colors,
               startangle=140, textprops={'fontsize': 7},
               wedgeprops={'linewidth':0.7,'edgecolor':'white'},
               pctdistance=0.82)
    ax_pie.set_title("Normative Groups (wt%)", fontsize=9, pad=4)

    # ---- TERNARY 1: Q-Or-Ab (QAPF) ----
    ax_t1 = fig.add_axes([0.50, 0.52, 0.22, 0.42])
    q  = results_wt.get('Quartz', 0) + results_wt.get('Tridymite', 0)
    or_ = (results_wt.get('Orthoclase', 0) + results_wt.get('Sanidine', 0) +
           results_wt.get('Microcline', 0))
    ab = results_wt.get('Albite', 0)
    draw_ternary(ax_t1, "Q–Or–Ab", ['Q','Or','Ab'], (q, or_, ab),
                 color='royalblue', regions=_QORAB_REGIONS)

    # ---- TERNARY 2: Or-Ab-An (Feldspar) ----
    ax_t2 = fig.add_axes([0.74, 0.52, 0.22, 0.42])
    an = sum(results_wt.get(m,0) for m in ['Anorthite','Bytownite','Labradorite','Andesine','Oligoclase'])
    draw_ternary(ax_t2, "Or–Ab–An", ['Or','Ab','An'], (or_, ab, an),
                 color='darkgreen', regions=_OABAN_REGIONS)

    # ---- TERNARY 3: En-Fs-Wo (Pyroxene) ----
    ax_t3 = fig.add_axes([0.02, 0.05, 0.22, 0.42])
    en = results_wt.get('Enstatite', 0) + results_wt.get('Hypersthene', 0)*0.5
    fs = results_wt.get('Ferrosilite', 0) + results_wt.get('Hypersthene', 0)*0.5 + results_wt.get('Hedenbergite',0)*0.5
    wo = results_wt.get('Diopside', 0) + results_wt.get('Hedenbergite', 0)*0.5
    draw_ternary(ax_t3, "En–Fs–Wo (Px)", ['En','Fs','Wo'], (en, fs, wo),
                 color='firebrick', regions=_ENFSWO_REGIONS)

    # ---- TERNARY 4: Fo-Fa-En (Ol-Opx) ----
    ax_t4 = fig.add_axes([0.26, 0.05, 0.22, 0.42])
    fo = results_wt.get('Forsterite',0) + results_wt.get('Olivine',0)*0.5
    fa = results_wt.get('Fayalite',0)  + results_wt.get('Olivine',0)*0.5
    draw_ternary(ax_t4, "Fo–Fa–En (Ol-Opx)", ['Fo','Fa','En'], (fo, fa, en),
                 color='purple', regions=_FOFAEN_REGIONS)

    # ---- BAR CHART: Top minerals ----
    ax_bar = fig.add_axes([0.52, 0.05, 0.44, 0.40])
    top = sorted(results_wt.items(), key=lambda x: x[1], reverse=True)[:12]
    names = [x[0] for x in top]
    vals  = [x[1] for x in top]
    bar_colors = plt.cm.viridis(np.linspace(0.1, 0.9, len(names)))
    bars = ax_bar.barh(names[::-1], vals[::-1], color=bar_colors[::-1])
    ax_bar.set_xlabel('wt%', fontsize=8)
    ax_bar.set_title("Top Normative Minerals", fontsize=9)
    ax_bar.tick_params(labelsize=7)
    for bar, val in zip(bars, vals[::-1]):
        ax_bar.text(bar.get_width()+0.3, bar.get_y()+bar.get_height()/2,
                    f'{val:.1f}', va='center', fontsize=6.5)
    ax_bar.set_xlim(0, max(vals)*1.15 if vals else 10)

    fig.patch.set_facecolor('#f8f9fa')
    return fig


# ============================================================================
# MAIN PLUGIN CLASS
# ============================================================================

METHOD_DESC = {
    NormSystem.CIPW_STANDARD.value:        "Standard CIPW norm (Cross et al. 1903). Anhydrous, low-pressure igneous assemblage.",
    NormSystem.CIPW_MATRIX.value:          "CIPW after replacing FeO/Fe2O3 by a fixed ratio chosen from SiO2 (source of that table unknown). Unverified.",
    NormSystem.HUTCHISON.value:            "Hutchison (1974/1975) modifications for granites & pegmatites.",
    NormSystem.HUTCHISON_BIOTITE.value:    "Hutchison Norm including biotite + muscovite allocation.",
    NormSystem.NIGGLI_CATANORM.value:      "Niggli's molecular norm, the catanorm, in cation units (Niggli 1936; rules and example from Barth 1962, Theoretical Petrology, checked against its Table III-9).",
    NormSystem.MESONORM.value:             "Mesonorm of Barth (1962) for amphibolite-facies (mesozone) metamorphic rocks: biotite, actinolite, edenite, hypersthene. Checked on Barth's Table IV-9.",
    NormSystem.MESONORM_GRANITE.value:     "Granite Mesonorm (Parslow 1969): CIPW norm with a biotite step (all Ti, Mg, Fe2+ into biotite) so orthoclase is not overstated. Biotite only; provisional.",
    NormSystem.RITTMANN.value:             "Rittmann saturated norm, Key 1 of Rittmann (1973): Ap, Il, standardised magnetite, Or, Ab, An, Wo, Hy, acmite. Only Key 1 (no stable-assemblage Keys 2-4): silica-poor rocks end with a silica deficit.",
    NormSystem.SINCLAS.value:              "Standard Igneous Norm, option A (Verma et al. 2003; SINCLAS): oxides recalculated to 100 %, measured Fe2O3/FeO ratio, major elements only.",
    NormSystem.CATANORM_METAMORPHIC.value: "The catanorm for high-grade (catazone) metamorphic rocks (Barth 1962): the same calculation as the Niggli catanorm.",
}

SAMPLES = {
    'Granite (typical)':    [72.0, 0.3, 14.5, 1.2, 1.5, 0.05, 0.5, 1.5, 3.5, 4.2, 0.1, 0.5, 0.1, 0.02, 0.0, 0.0, 0.05, 0.0, 0.02, 0.03, 0.01, 0.0, 0.0],
    'Basalt (MORB)':        [50.5, 1.5, 15.0, 2.0, 8.5, 0.2, 7.5, 11.0, 2.8, 0.2, 0.1, 0.5, 0.1, 0.1, 0.05, 0.01, 0.01, 0.01, 0.01, 0.02, 0.01, 0.0, 0.0],
    'Granulite (felsic)':   [68.5, 0.5, 15.2, 1.5, 2.8, 0.1, 1.8, 3.2, 3.8, 3.0, 0.2, 0.3, 0.1, 0.02, 0.01, 0.0, 0.05, 0.01, 0.03, 0.02, 0.01, 0.0, 0.0],
    'Amphibolite':          [51.2, 1.2, 14.8, 2.5, 7.2, 0.2, 6.8, 9.5, 2.5, 1.2, 0.2, 1.2, 0.2, 0.1, 0.05, 0.01, 0.02, 0.01, 0.01, 0.03, 0.01, 0.0, 0.0],
    'Greenschist':          [48.5, 1.0, 15.5, 3.0, 6.5, 0.2, 5.5, 8.5, 2.2, 1.0, 0.2, 2.5, 1.5, 0.2, 0.05, 0.01, 0.02, 0.01, 0.01, 0.02, 0.01, 0.0, 0.0],
    'Rhyolite':             [73.5, 0.2, 13.5, 1.0, 1.2, 0.05, 0.3, 1.2, 4.0, 4.5, 0.05, 0.3, 0.05, 0.02, 0.0, 0.0, 0.05, 0.0, 0.02, 0.02, 0.01, 0.0, 0.0],
    'Phonolite':            [55.0, 0.5, 20.0, 2.5, 2.0, 0.2, 1.0, 2.5, 9.0, 5.0, 0.2, 1.0, 0.5, 0.3, 0.0, 0.0, 0.1, 0.02, 0.05, 0.05, 0.02, 0.0, 0.0],
    'Carbonatite':          [5.0, 0.1, 1.0, 3.0, 5.0, 0.3, 5.0, 45.0, 0.5, 0.5, 3.0, 1.0, 30.0, 0.5, 0.0, 0.0, 0.2, 0.1, 0.05, 0.1, 0.02, 0.0, 0.0],
}

OXIDES = ["SiO2","TiO2","Al2O3","Fe2O3","FeO","MnO","MgO","CaO","Na2O","K2O",
          "P2O5","H2O+","CO2","SO3","Cr2O3","NiO","BaO","SrO","ZrO2","F","Cl","Li2O","B2O3"]
OXIDE_DEFAULTS = [50.0, 1.0, 15.0, 2.0, 8.0, 0.2, 10.0, 8.0, 3.0, 2.0,
                  0.5, 0.5, 0.1, 0.05, 0.05, 0.01, 0.05, 0.01, 0.02, 0.05, 0.01, 0.0, 0.0]

# Methods whose results have NOT been checked against their published rules or a published worked example.
# Checked (see tests/test_normative.py): the standard CIPW norm and Hutchison Appendix A against Pruseth (2009),
# J. Earth Syst. Sci. 118:101-113; SINCLAS against Pruseth (2009) and Verma et al. (2003); the catanorm against
# Barth (1962), Theoretical Petrology, Table III-9. The window says so every time one of the methods below is run.
UNVERIFIED_SYSTEMS = {NormSystem.CIPW_MATRIX, NormSystem.HUTCHISON_BIOTITE, 
                      NormSystem.MESONORM_GRANITE, NormSystem.RITTMANN}

ENGINE_MAP = {
    NormSystem.CIPW_STANDARD:        (CIPWEngine,      {}),
    NormSystem.CIPW_MATRIX:          (SINCLASEngine,   {}),
    NormSystem.HUTCHISON:            (HutchisonEngine, {'include_biotite': False}),
    NormSystem.HUTCHISON_BIOTITE:    (HutchisonEngine, {'include_biotite': True}),
    NormSystem.NIGGLI_CATANORM:      (CatanormEngine,  {}),
    NormSystem.MESONORM:             (BarthMesonormEngine, {}),
    NormSystem.MESONORM_GRANITE:     (ParslowEngine,   {}),
    NormSystem.RITTMANN:             (RittmannEngine,  {}),
    NormSystem.SINCLAS:              (SINEngine,       {}),
    NormSystem.CATANORM_METAMORPHIC: (CatanormEngine,  {}),
}

class AdvancedNormativeCalculationsPlugin:
    def __init__(self, app):
        self.app = app
        self.window = None
        self.results_wt = None
        self.results_vol = None
        self.results_mol = None
        self.niggli = None
        self.current_system = None
        self.entries: Dict[str, tk.Entry] = {}
        self.chart_fig = None
        self.chart_canvas = None
        self._vol_warnings: List[str] = []

    def open_window(self):
        if self.window and self.window.winfo_exists():
            self.window.lift(); self.window.focus_force(); return
        self.window = tk.Toplevel(self.app.root)
        self.window.title("Normative Calculator v5")
        self.window.geometry("820x620")
        self._build_ui()

    def _build_ui(self):
        win = self.window
        win.columnconfigure(0, weight=1)
        win.rowconfigure(0, weight=1)

        pw = ttk.PanedWindow(win, orient=tk.HORIZONTAL)
        pw.grid(row=0, column=0, sticky='nsew', padx=4, pady=4)

        # ---- LEFT PANEL ----
        left = ttk.Frame(pw, width=270)
        pw.add(left, weight=0)
        left.columnconfigure(0, weight=1)

        # Method
        mf = ttk.LabelFrame(left, text="Method", padding=4)
        mf.grid(row=0, column=0, sticky='ew', pady=(0,3))
        mf.columnconfigure(1, weight=1)

        self.method_var = tk.StringVar(value=NormSystem.CIPW_STANDARD.value)
        ttk.Label(mf, text="System:").grid(row=0, column=0, sticky='w')
        cb = ttk.Combobox(mf, textvariable=self.method_var,
                          values=[m.value for m in NormSystem],
                          state='readonly', width=30)
        cb.grid(row=0, column=1, sticky='ew', padx=(3,0))
        cb.bind('<<ComboboxSelected>>', self._on_method_change)

        self.desc_var = tk.StringVar()
        ttk.Label(mf, textvariable=self.desc_var, wraplength=255,
                  foreground='#555', font=('TkDefaultFont', 7)).grid(
            row=1, column=0, columnspan=2, sticky='w', pady=(2,0))
        self._on_method_change()

        ttk.Label(mf, text="Facies:").grid(row=2, column=0, sticky='w', pady=(3,0))
        self.facies_var = tk.StringVar(value=MetamorphicFacies.AMPHIBOLITE.value)
        ttk.Combobox(mf, textvariable=self.facies_var,
                     values=[f.value for f in MetamorphicFacies],
                     state='readonly', width=20).grid(row=2, column=1, sticky='w', padx=(3,0), pady=(3,0))

        # Oxide entries in scrollable frame
        inp = ttk.LabelFrame(left, text="Oxides (wt%)", padding=3)
        inp.grid(row=1, column=0, sticky='nsew', pady=(0,3))
        inp.columnconfigure(0, weight=1)
        left.rowconfigure(1, weight=1)

        canvas = tk.Canvas(inp, highlightthickness=0)
        sb = ttk.Scrollbar(inp, orient='vertical', command=canvas.yview)
        canvas.configure(yscrollcommand=sb.set)
        sf = ttk.Frame(canvas)
        sf.bind('<Configure>', lambda e: canvas.configure(scrollregion=canvas.bbox('all')))
        canvas.create_window((0,0), window=sf, anchor='nw')
        canvas.pack(side='left', fill='both', expand=True)
        sb.pack(side='right', fill='y')

        for i, (oxide, val) in enumerate(zip(OXIDES, OXIDE_DEFAULTS)):
            r, c = i % 12, i // 12
            f = ttk.Frame(sf)
            f.grid(row=r, column=c*2, padx=3, pady=1, sticky='w')
            ttk.Label(f, text=f"{oxide}:", width=6, anchor='e').pack(side='left')
            e = ttk.Entry(f, width=8)
            e.insert(0, str(val))
            e.pack(side='left', padx=(2,0))
            self.entries[oxide] = e

        # Buttons
        bf = ttk.Frame(left)
        bf.grid(row=2, column=0, sticky='ew', pady=2)
        for text, cmd in [("Calculate", self.calculate_norm),
                          ("Sample", self.load_sample),
                          ("Export", self.export_results),
                          ("Charts", self.show_charts),
                          ("Clear", self.clear)]:
            ttk.Button(bf, text=text, command=cmd, width=8).pack(side='left', padx=1)

        # ---- RIGHT PANEL ----
        right = ttk.Frame(pw)
        pw.add(right, weight=1)
        right.columnconfigure(0, weight=1)
        right.rowconfigure(0, weight=1)

        nb = ttk.Notebook(right)
        nb.grid(row=0, column=0, sticky='nsew')

        # Tab 1: Minerals table
        tab_min = ttk.Frame(nb)
        nb.add(tab_min, text="Minerals")
        cols = ("Mineral", "Category", "Wt%", "Vol%", "Mol prop")
        self.tree = ttk.Treeview(tab_min, columns=cols, show='headings', height=22)
        widths = [150, 100, 65, 65, 70]
        for col, w in zip(cols, widths):
            self.tree.heading(col, text=col)
            self.tree.column(col, width=w, anchor='w' if w > 80 else 'center')
        sb2 = ttk.Scrollbar(tab_min, orient='vertical', command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb2.set)
        self.tree.pack(side='left', fill='both', expand=True)
        sb2.pack(side='right', fill='y')

        # Tab 2: Niggli
        tab_nig = ttk.Frame(nb)
        nb.add(tab_nig, text="Niggli")
        self.nig_tree = ttk.Treeview(tab_nig, columns=('Par','Val','Desc'), show='headings')
        for col, w, lbl in [('Par',60,'Param'),('Val',80,'Value'),('Desc',250,'Meaning')]:
            self.nig_tree.heading(col, text=lbl)
            self.nig_tree.column(col, width=w)
        self.nig_tree.pack(fill='both', expand=True)

        # Tab 3: Classification
        tab_cls = ttk.Frame(nb)
        nb.add(tab_cls, text="Classification")
        self.cls_text = tk.Text(tab_cls, wrap='word', font=('Courier', 8))
        sb3 = ttk.Scrollbar(tab_cls, orient='vertical', command=self.cls_text.yview)
        self.cls_text.configure(yscrollcommand=sb3.set)
        self.cls_text.pack(side='left', fill='both', expand=True)
        sb3.pack(side='right', fill='y')

        # Tab 4: Charts (embedded)
        tab_chart = ttk.Frame(nb)
        nb.add(tab_chart, text="Charts")
        self.chart_frame = tab_chart

        self.notebook = nb

    def _on_method_change(self, event=None):
        self.desc_var.set(METHOD_DESC.get(self.method_var.get(), ''))

    def _get_system(self) -> Optional[NormSystem]:
        for m in NormSystem:
            if m.value == self.method_var.get():
                return m
        return None

    def _get_oxides(self) -> Dict[str, float]:
        return {ox: max(0.0, float(self.entries[ox].get() or 0)) for ox in OXIDES}

    def calculate_norm(self):
        try:
            oxides = self._get_oxides()
            system = self._get_system()
            if not system:
                messagebox.showerror("Error", "Invalid method"); return

            EngClass, kw = ENGINE_MAP[system]
            engine = EngClass()

            if system in (NormSystem.NIGGLI_CATANORM, NormSystem.CATANORM_METAMORPHIC):
                mol_mins = engine.calculate_catanorm(oxides, **kw)
                self.niggli = engine.calculate_niggli_numbers(oxides)
            else:
                mol_mins = engine.calculate(oxides, **kw)
                self.niggli = None

            # Convert mol proportions -> wt%
            wt_raw = {}
            mol_raw = {}
            for mineral, mol_prop in mol_mins.items():
                info = MineralDatabase.MINERALS.get(mineral)
                if info and mol_prop > 1e-9:
                    wt_raw[mineral] = mol_prop * info.mw
                    mol_raw[mineral] = mol_prop
                elif mol_prop > 1e-9:
                    wt_raw[mineral] = mol_prop * 100  # fallback
                    mol_raw[mineral] = mol_prop

            self._balance = norm_mass_balance(oxides, mol_mins)
            total_wt = sum(wt_raw.values())
            if total_wt > 0:
                self.results_wt = {k: v/total_wt*100 for k, v in wt_raw.items()}
            else:
                self.results_wt = {}

            self.results_vol, self._vol_warnings = calculate_vol_percent(self.results_wt)
            total_mol = sum(mol_raw.values())
            self.results_mol = {k: v/total_mol for k, v in mol_raw.items()} if total_mol > 0 else {}
            self.current_system = system

            self._update_display()
            n = len(self.results_wt)
            msg = f"{system.value}\n{n} minerals | Total wt: {sum(self.results_wt.values()):.1f}%"
            if system in UNVERIFIED_SYSTEMS:
                msg += ("\n\nNOT VERIFIED: this method has not yet been checked against its published rules or a published "
                        "worked example. Only the standard CIPW norm has been (against Pruseth 2009). Treat these numbers as provisional.")
                if system in (NormSystem.CIPW_MATRIX, NormSystem.SINCLAS):
                    msg += ("\nThis entry replaces the FeO / Fe2O3 you entered by a fixed ratio chosen from the SiO2 content, "
                            "a table whose source has not been found. It is not the SINCLAS procedure of Verma et al.")
            if abs(self._balance - 1.0) > 0.03:
                msg += (f"\n\nWARNING: the norm minerals weigh {self._balance*100:.0f}% of the oxides they were made from "
                        "(they should be within 3%). This method gains or loses mass for this composition, so do not rely on "
                        "its percentages without checking them.")
                messagebox.showwarning("Check this norm", msg)
            elif system in UNVERIFIED_SYSTEMS:
                messagebox.showwarning("Provisional norm", msg)
            else:
                messagebox.showinfo("Done", msg)

        except Exception as e:
            import traceback; traceback.print_exc()
            messagebox.showerror("Error", str(e))

    def _update_display(self):
        # Clear
        for item in self.tree.get_children(): self.tree.delete(item)
        for item in self.nig_tree.get_children(): self.nig_tree.delete(item)
        self.cls_text.delete('1.0', 'end')

        if not self.results_wt: return

        # Minerals table
        for mineral, wt in sorted(self.results_wt.items(), key=lambda x: x[1], reverse=True):
            if wt < 0.01: continue
            info = MineralDatabase.MINERALS.get(mineral)
            cat = info.category if info else 'Unknown'
            vol = self.results_vol.get(mineral, 0) if self.results_vol else 0
            mol = self.results_mol.get(mineral, 0) if self.results_mol else 0
            self.tree.insert('', 'end', values=(
                mineral, cat, f"{wt:.2f}", f"{vol:.2f}", f"{mol:.5f}"
            ))

        # Niggli
        niggli_descs = {
            'si': 'Silica saturation', 'al': 'Alumina index',
            'fm': 'Fe+Mg index', 'c': 'Calcic index',
            'alk': 'Alkali index', 'ti': 'Titanium index',
            'p': 'Phosphorus index', 'mg': 'Mg# (0-1)', 'k': 'K/(K+Na)'
        }
        if self.niggli:
            for k, v in self.niggli.items():
                self.nig_tree.insert('', 'end', values=(k.upper(), f"{v:.3f}", niggli_descs.get(k,'')))

        # Classification
        self.cls_text.insert('1.0', self._build_classification())

        # Auto-refresh embedded chart
        self._embed_chart()

    def _build_classification(self) -> str:
        R = self.results_wt
        sys_name = self.current_system.value if self.current_system else 'Unknown'
        q  = R.get('Quartz',0)+R.get('Tridymite',0)
        or_= R.get('Orthoclase',0)+R.get('Sanidine',0)+R.get('Microcline',0)
        ab = R.get('Albite',0)
        an = sum(R.get(m,0) for m in ['Anorthite','Bytownite','Labradorite','Andesine','Oligoclase'])
        ne = R.get('Nepheline',0)+R.get('Leucite',0)+R.get('Kalsilite',0)
        ol = R.get('Olivine',0)+R.get('Forsterite',0)+R.get('Fayalite',0)
        cor= R.get('Corundum',0)
        aeg= R.get('Aegirine',0)
        mafics = sum(R.get(m,0) for m in ['Olivine','Diopside','Hypersthene','Hedenbergite',
                                            'Augite','Hornblende','Biotite','Magnetite','Ilmenite',
                                            'Forsterite','Fayalite','Pigeonite'])
        total_fsp = or_ + ab + an
        lines = [f"Method: {sys_name}", "="*48, ""]

        # QAPF
        total_qapf = q + or_ + ab + an + ne
        if total_qapf > 0:
            q_p = q/total_qapf*100; or_p = or_/total_qapf*100
            ab_p = ab/total_qapf*100; an_p = an/total_qapf*100; ne_p = ne/total_qapf*100
            lines += [f"QAPF: Q={q_p:.1f} Or={or_p:.1f} Ab={ab_p:.1f} An={an_p:.1f} Ne={ne_p:.1f}", ""]

        # Saturation
        if ne > 5:
            lines.append(f"► SILICA-UNDERSATURATED  (Ne/Lc = {ne:.1f}%)")
        elif q > 20:
            lines.append(f"► SILICA-OVERSATURATED   (Q = {q:.1f}%)")
        elif q > 0:
            lines.append(f"► Quartz-normative       (Q = {q:.1f}%)")
        elif ol > 0:
            lines.append(f"► Olivine-normative      (Ol = {ol:.1f}%)")

        # Al saturation
        if cor > 5:    lines.append(f"► PERALUMINOUS           (Cor = {cor:.1f}%)")
        elif aeg > 0:  lines.append(f"► PERALKALINE            (Aeg present)")
        else:          lines.append("► Metaluminous")

        # Color index
        lines.append(f"\nColor Index M = {mafics:.1f}%")
        ci_desc = ("Leucocratic" if mafics < 10 else "Mesocratic" if mafics < 35
                   else "Melanocratic" if mafics < 65 else "Ultramafic")
        lines.append(f"→ {ci_desc}")

        # Feldspar comp
        if total_fsp > 5:
            Or = or_/total_fsp*100; Ab = ab/total_fsp*100; An = an/total_fsp*100
            lines.append(f"\nFeldspar: Or{Or:.0f} Ab{Ab:.0f} An{An:.0f}")

        # Vol% density warnings
        if getattr(self, '_vol_warnings', []):
            lines.append("\n" + "─"*48)
            lines.append("Vol% density fallbacks:")
            for w in self._vol_warnings:
                lines.append(f"  {w}")

        return "\n".join(lines)

    def _embed_chart(self):
        if not HAS_MPL or not self.results_wt: return
        # Clear old
        for w in self.chart_frame.winfo_children():
            w.destroy()
        try:
            fig = make_charts(self.results_wt)
            plt.close(fig)  # pyplot must not keep one figure per calculation alive
            canvas = FigureCanvasTkAgg(fig, master=self.chart_frame)
            canvas.draw()
            canvas.get_tk_widget().pack(fill='both', expand=True)
            self.chart_canvas = canvas
            self.chart_fig = fig
        except Exception as e:
            ttk.Label(self.chart_frame, text=f"Chart error: {e}").pack()

    def show_charts(self):
        """Open charts in a separate window for better viewing + PNG export."""
        if not HAS_MPL:
            messagebox.showerror("Error", "matplotlib not installed"); return
        if not self.results_wt:
            messagebox.showerror("Error", "Calculate a norm first"); return
        win = tk.Toplevel(self.window)
        win.title("Normative Diagrams")
        win.geometry("850x650")

        fig = make_charts(self.results_wt)
        plt.close(fig)  # the window's canvas holds it from here on

        # Toolbar frame (top)
        toolbar_frame = ttk.Frame(win)
        toolbar_frame.pack(side='top', fill='x')

        canvas = FigureCanvasTkAgg(fig, master=win)
        canvas.draw()
        canvas.get_tk_widget().pack(fill='both', expand=True)

        try:
            from matplotlib.backends.backend_tkagg import NavigationToolbar2Tk
            toolbar = NavigationToolbar2Tk(canvas, toolbar_frame)
            toolbar.update()
        except Exception:
            pass

        # Save PNG button (right-aligned in toolbar frame)
        def save_png():
            fp = filedialog.asksaveasfilename(
                title="Save diagram as PNG",
                defaultextension=".png",
                filetypes=[("PNG image","*.png"),("SVG vector","*.svg"),
                           ("PDF","*.pdf"),("All","*.*")],
                initialfile="normative_diagrams.png",
            )
            if fp:
                try:
                    fig.savefig(fp, dpi=180, bbox_inches='tight', facecolor=fig.get_facecolor())
                    messagebox.showinfo("Saved", fp, parent=win)
                except Exception as e:
                    messagebox.showerror("Save error", str(e), parent=win)

        ttk.Button(toolbar_frame, text="💾 Save PNG/SVG/PDF", command=save_png).pack(
            side='right', padx=6, pady=2)

    def load_sample(self):
        dlg = tk.Toplevel(self.window)
        dlg.title("Load Sample")
        dlg.geometry("280x260")
        lb = tk.Listbox(dlg, selectmode='single')
        for s in SAMPLES: lb.insert('end', s)
        lb.pack(fill='both', expand=True, padx=8, pady=8)

        def do_load():
            sel = lb.curselection()
            if sel:
                vals = SAMPLES[lb.get(sel[0])]
                for i, ox in enumerate(OXIDES):
                    self.entries[ox].delete(0, 'end')
                    self.entries[ox].insert(0, str(vals[i] if i < len(vals) else 0.0))
                dlg.destroy()

        ttk.Button(dlg, text="Load", command=do_load).pack(pady=4)

    def export_results(self):
        if not self.results_wt:
            messagebox.showerror("Error", "No results to export"); return
        fp = filedialog.asksaveasfilename(
            defaultextension='.csv',
            filetypes=[("CSV","*.csv"),("JSON","*.json"),("Text","*.txt"),("All","*.*")])
        if not fp: return
        try:
            if fp.endswith('.json'):
                out = {
                    'method': self.method_var.get(),
                    'timestamp': pd.Timestamp.now().isoformat(),
                    'minerals': [
                        {'name': m, 'formula': (MineralDatabase.MINERALS[m].formula if m in MineralDatabase.MINERALS else ''),
                         'category': (MineralDatabase.MINERALS[m].category if m in MineralDatabase.MINERALS else ''),
                         'wt_pct': self.results_wt.get(m, 0),
                         'vol_pct': self.results_vol.get(m, 0),
                         'mol_prop': self.results_mol.get(m, 0)}
                        for m in self.results_wt
                    ]
                }
                if self.niggli: out['niggli'] = self.niggli
                with open(fp, 'w') as f: json.dump(out, f, indent=2)
            elif fp.endswith('.csv'):
                rows = []
                for m, wt in self.results_wt.items():
                    info = MineralDatabase.MINERALS.get(m)
                    rows.append({'Mineral': m,
                                 'Formula': info.formula if info else '',
                                 'Category': info.category if info else '',
                                 'Wt%': round(wt, 4),
                                 'Vol%': round(self.results_vol.get(m, 0), 4),
                                 'Mol_prop': round(self.results_mol.get(m, 0), 6)})
                pd.DataFrame(rows).to_csv(fp, index=False)
            else:
                with open(fp, 'w') as f:
                    f.write(f"Method: {self.method_var.get()}\n")
                    f.write(f"{'Mineral':<22}{'Wt%':>8}{'Vol%':>8}{'Mol':>12}\n")
                    f.write("-"*50 + "\n")
                    for m, wt in sorted(self.results_wt.items(), key=lambda x: x[1], reverse=True):
                        vol = self.results_vol.get(m, 0)
                        mol = self.results_mol.get(m, 0)
                        f.write(f"{m:<22}{wt:>8.2f}{vol:>8.2f}{mol:>12.5f}\n")
                    if self.niggli:
                        f.write("\nNiggli Numbers:\n")
                        for k, v in self.niggli.items():
                            f.write(f"  {k.upper()} = {v:.3f}\n")
            messagebox.showinfo("Exported", fp)
        except Exception as e:
            messagebox.showerror("Export Error", str(e))

    def clear(self):
        for item in self.tree.get_children(): self.tree.delete(item)
        for item in self.nig_tree.get_children(): self.nig_tree.delete(item)
        self.cls_text.delete('1.0', 'end')
        for w in self.chart_frame.winfo_children(): w.destroy()
        self.results_wt = self.results_vol = self.results_mol = self.niggli = None


def setup_plugin(main_app):
    plugin = AdvancedNormativeCalculationsPlugin(main_app)
    return plugin
