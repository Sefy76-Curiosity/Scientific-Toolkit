#!/usr/bin/env python3
"""
FIELD PANEL DETECTION TEST SUITE
=================================
Tests that the right panel field detection correctly identifies
scientific domains from sample data columns.

Generates large, realistic datasets for all 16 field panels and verifies
that _check_for_field_switch() correctly detects the domain.
"""

import sys
import os
import json
import random
import math
from pathlib import Path
from typing import Dict, List, Any

# Add project root to path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# Number of samples per panel for robust detection testing
SAMPLE_COUNT = 200


def make_sample(base_cols: Dict[str, Any], extra_cols: Dict[str, Any] = None) -> Dict[str, Any]:
    """Create a sample dict merging base and extra columns."""
    sample = dict(base_cols)
    if extra_cols:
        sample.update(extra_cols)
    return sample


# ============================================================================
# 1. GEOCHEMISTRY - Major oxides for igneous rock classification
# ============================================================================
def make_geochemistry_samples(n: int = SAMPLE_COUNT) -> List[Dict[str, Any]]:
    """Generate geochemistry samples with major oxide wt% columns."""
    samples = []
    for i in range(n):
        # Simulate basalt to rhyolite composition range
        sio2 = round(random.uniform(45, 75), 2)
        tio2 = round(random.uniform(1, 3), 2)
        al2o3 = round(random.uniform(12, 18), 2)
        fe2o3 = round(random.uniform(2, 12), 2)
        mgo = round(random.uniform(2, 10), 2)
        cao = round(random.uniform(4, 12), 2)
        na2o = round(random.uniform(2, 6), 2)
        k2o = round(random.uniform(0.5, 5), 2)
        p2o5 = round(random.uniform(0.1, 0.5), 2)

        sample = {
            'Sample_ID': f'GEOCHEM-{i+1:04d}',
            'SiO2_wt': sio2,
            'TiO2_wt': tio2,
            'Al2O3_wt': al2o3,
            'Fe2O3_wt': fe2o3,
            'MgO_wt': mgo,
            'CaO_wt': cao,
            'Na2O_wt': na2o,
            'K2O_wt': k2o,
            'P2O5_wt': p2o5,
            'Zr_ppm': round(random.uniform(100, 300), 1),
            'Nb_ppm': round(random.uniform(10, 50), 1),
        }
        samples.append(sample)
    return samples


# ============================================================================
# 2. GEOCHRONOLOGY - U-Pb isotopic ratios and ages
# ============================================================================
def make_geochronology_samples(n: int = SAMPLE_COUNT) -> List[Dict[str, Any]]:
    """Generate geochronology samples with U-Pb isotopic data."""
    samples = []
    for i in range(n):
        r206_238 = round(random.uniform(0.05, 2.0), 4)
        r207_235 = round(random.uniform(0.1, 5.0), 4)
        age206 = round(random.uniform(100, 3000), 1)
        age207 = round(random.uniform(100, 3000), 1)
        disc = round(random.uniform(0, 15), 2)

        sample = {
            'Sample_ID': f'GEOCHRON-{i+1:04d}',
            '206pb_238u': r206_238,
            '207pb_235u': r207_235,
            '206_age_Ma': age206,
            '207_age_Ma': age207,
            'discordance_%': disc,
            'Pb206_ppm': round(random.uniform(10, 500), 2),
            'U238_ppm': round(random.uniform(100, 2000), 2),
            'Pb207_ppm': round(random.uniform(5, 300), 2),
            'U235_ppm': round(random.uniform(1, 50), 2),
            'Th_U': round(random.uniform(0.1, 5.0), 2),
        }
        samples.append(sample)
    return samples


# ============================================================================
# 3. PETROLOGY - Modal mineralogy and normative calculations
# ============================================================================
def make_petrology_samples(n: int = SAMPLE_COUNT) -> List[Dict[str, Any]]:
    """Generate petrology samples with modal mineralogy data."""
    samples = []
    for i in range(n):
        quartz = round(random.uniform(0, 40), 1)
        feldspar = round(random.uniform(20, 60), 1)
        plagioclase = round(random.uniform(10, 50), 1)
        orthoclase = round(random.uniform(0, 30), 1)
        biotite = round(random.uniform(0, 15), 1)
        hornblende = round(random.uniform(0, 15), 1)
        pyroxene = round(random.uniform(0, 20), 1)
        olivine = round(random.uniform(0, 15), 1)

        sample = {
            'Sample_ID': f'PETRO-{i+1:04d}',
            'Quartz_pct': quartz,
            'Feldspar_pct': feldspar,
            'Plagioclase_pct': plagioclase,
            'Orthoclase_pct': orthoclase,
            'Biotite_pct': biotite,
            'Hornblende_pct': hornblende,
            'Pyroxene_pct': pyroxene,
            'Olivine_pct': olivine,
            'Modal_mineralogy': 'point_count',
            'CIPW_normative': 'calculated',
            'Pressure_kbar': round(random.uniform(0.5, 10), 2),
        }
        samples.append(sample)
    return samples


# ============================================================================
# 4. STRUCTURAL GEOLOGY - Strike, dip, plunge measurements
# ============================================================================
def make_structural_samples(n: int = SAMPLE_COUNT) -> List[Dict[str, Any]]:
    """Generate structural geology samples with orientation data."""
    samples = []
    for i in range(n):
        strike = round(random.uniform(0, 360), 1)
        dip = round(random.uniform(0, 90), 1)
        dip_direction = round(random.uniform(0, 360), 1)
        azimuth = round(random.uniform(0, 360), 1)
        plunge = round(random.uniform(0, 90), 1)
        trend = round(random.uniform(0, 360), 1)
        rake = round(random.uniform(0, 90), 1)
        pitch = round(random.uniform(0, 90), 1)

        sample = {
            'Sample_ID': f'STRUCT-{i+1:04d}',
            'Strike_deg': strike,
            'Dip_deg': dip,
            'Dip_Direction_deg': dip_direction,
            'Azimuth_deg': azimuth,
            'Plunge_deg': plunge,
            'Trend_deg': trend,
            'Rake_deg': rake,
            'Pitch_deg': pitch,
            'Structure_Type': random.choice(['foliation', 'lineation', 'fault', 'fold_axis']),
        }
        samples.append(sample)
    return samples


# ============================================================================
# 5. GEOPHYSICS - Gravity, magnetics, seismic data
# ============================================================================
def make_geophysics_samples(n: int = SAMPLE_COUNT) -> List[Dict[str, Any]]:
    """Generate geophysics samples with geophysical measurements."""
    samples = []
    for i in range(n):
        sample = {
            'Sample_ID': f'GEOPHYS-{i+1:04d}',
            'Gravity_mGal': round(random.uniform(-100, 100), 2),
            'G_obs_mGal': round(random.uniform(978000, 983000), 1),
            'Magnetic_nT': round(random.uniform(-5000, 50000), 1),
            'Mag_obs_nT': round(random.uniform(20000, 60000), 1),
            'Total_Field_nT': round(random.uniform(20000, 60000), 1),
            'Elevation_m': round(random.uniform(0, 5000), 1),
            'Altitude_m': round(random.uniform(0, 5000), 1),
            'Bouguer_mGal': round(random.uniform(-200, 200), 2),
            'IGRF_nT': round(random.uniform(20000, 60000), 1),
            'Free_Air_mGal': round(random.uniform(-100, 100), 2),
            'Latitude_deg': round(random.uniform(-90, 90), 4),
            'Longitude_deg': round(random.uniform(-180, 180), 4),
            'Seismic_velocity_km_s': round(random.uniform(2, 8), 2),
            'Magnetic_susceptibility': round(random.uniform(0.001, 0.1), 4),
        }
        samples.append(sample)
    return samples


# ============================================================================
# 6. GIS & SPATIAL - Latitude, longitude, UTM coordinates
# ============================================================================
def make_spatial_samples(n: int = SAMPLE_COUNT) -> List[Dict[str, Any]]:
    """Generate spatial/GIS samples with coordinate data."""
    samples = []
    for i in range(n):
        sample = {
            'Sample_ID': f'SPATIAL-{i+1:04d}',
            'Latitude_deg': round(random.uniform(-90, 90), 6),
            'Longitude_deg': round(random.uniform(-180, 180), 6),
            'Lat_deg': round(random.uniform(-90, 90), 6),
            'Lon_deg': round(random.uniform(-180, 180), 6),
            'Easting_m': round(random.uniform(100000, 900000), 1),
            'Northing_m': round(random.uniform(1000000, 9000000), 1),
            'UTM_Zone': f'{random.randint(1, 60)}{random.choice("CDEFGHJKLMNPQRSTUVWX")}',
            'UTM_Easting_m': round(random.uniform(100000, 900000), 1),
            'UTM_Northing_m': round(random.uniform(1000000, 9000000), 1),
        }
        samples.append(sample)
    return samples


# ============================================================================
# 7. ARCHAEOLOGY - Lithic artifact measurements
# ============================================================================
def make_archaeology_samples(n: int = SAMPLE_COUNT) -> List[Dict[str, Any]]:
    """Generate archaeology samples with lithic measurements."""
    samples = []
    raw_materials = ['chert', 'obsidian', 'quartzite', 'basalt', 'flint']
    artefact_types = ['flake', 'blade', 'core', 'scraper', 'point', 'burin']
    platforms = ['cortical', 'faceted', 'linear', 'punctate', 'crushed']

    for i in range(n):
        sample = {
            'Sample_ID': f'ARCH-{i+1:04d}',
            'Length_mm': round(random.uniform(10, 150), 1),
            'Width_mm': round(random.uniform(5, 80), 1),
            'Thickness_mm': round(random.uniform(2, 40), 1),
            'Mass_g': round(random.uniform(1, 500), 1),
            'Weight_g': round(random.uniform(1, 500), 1),
            'Cortex_pct': round(random.uniform(0, 100), 1),
            'Raw_Material': random.choice(raw_materials),
            'Type': random.choice(artefact_types),
            'Retouch': random.choice(['none', 'marginal', 'invasive', 'steep']),
            'Platform': random.choice(platforms),
            'Lithic_morphometrics': 'measured',
            'Artifact_catalogue': f'CAT-{i+1:04d}',
        }
        samples.append(sample)
    return samples


# ============================================================================
# 8. ZOOARCHAEOLOGY - Faunal analysis data
# ============================================================================
def make_zooarchaeology_samples(n: int = SAMPLE_COUNT) -> List[Dict[str, Any]]:
    """Generate zooarchaeology samples with faunal data."""
    samples = []
    taxa = ['Bos taurus', 'Ovis aries', 'Capra hircus', 'Sus scrofa', 'Cervus elaphus']
    elements = ['femur', 'humerus', 'tibia', 'radius', 'ulna', 'scapula', 'pelvis']
    skeletal = ['longbone', 'flatbone', 'irregular', 'sesamoid']
    faunal = ['mammal', 'bird', 'fish', 'amphibian']

    for i in range(n):
        sample = {
            'Sample_ID': f'ZOO-{i+1:04d}',
            'Taxon': random.choice(taxa),
            'NISP': random.randint(1, 100),
            'MNI': random.randint(1, 20),
            'Element': random.choice(elements),
            'Skeletal_Element': random.choice(skeletal),
            'Species': random.choice(taxa),
            'Bone': random.choice(elements),
            'Faunal_Group': random.choice(faunal),
            'd13C_permil': round(random.uniform(-25, -10), 2),
            'd15N_permil': round(random.uniform(2, 15), 2),
            'Collagen_pct': round(random.uniform(0, 5), 2),
            'FTIR_crystallinity': round(random.uniform(2, 5), 2),
            'Fragmentation_breakage': random.choice(['fresh', 'dry', 'weathered']),
        }
        samples.append(sample)
    return samples


# ============================================================================
# 9. SPECTROSCOPY - FTIR/Raman spectral data
# ============================================================================
def make_spectroscopy_samples(n: int = SAMPLE_COUNT) -> List[Dict[str, Any]]:
    """Generate spectroscopy samples with spectral data."""
    samples = []
    for i in range(n):
        sample = {
            'Sample_ID': f'SPEC-{i+1:04d}',
            'Technique': random.choice(['FTIR', 'Raman', 'UV-Vis', 'NIR']),
            'FTIR_peak_cm-1': round(random.uniform(400, 4000), 1),
            'Raman_shift_cm-1': round(random.uniform(100, 3500), 1),
            'UV-Vis_nm': round(random.uniform(200, 800), 1),
            'Wavenumber_cm-1': round(random.uniform(400, 4000), 1),
            'Wavelength_nm': round(random.uniform(200, 2500), 1),
            'Absorbance_AU': round(random.uniform(0, 3), 3),
            'Intensity_counts': round(random.uniform(100, 100000), 1),
            'Reflectance_pct': round(random.uniform(0, 100), 2),
            'Peak_Positions': f"{round(random.uniform(500, 3000), 1)},{round(random.uniform(1000, 3500), 1)}",
            'Peaks': round(random.randint(1, 20)),
            'Peak_List': f"peak1:{round(random.uniform(500, 3000), 1)},peak2:{round(random.uniform(1000, 3500), 1)}",
            'Peak_Table': 'processed',
            'Compound': random.choice(['quartz', 'calcite', 'organic', 'silicate']),
        }
        samples.append(sample)
    return samples


# ============================================================================
# 10. CHROMATOGRAPHY - GC/HPLC peak data
# ============================================================================
def make_chromatography_samples(n: int = SAMPLE_COUNT) -> List[Dict[str, Any]]:
    """Generate chromatography samples with peak data."""
    samples = []
    analytes = ['benzene', 'toluene', 'xylene', 'ethanol', 'methanol', 'acetic_acid']
    compounds = ['C6H6', 'C7H8', 'C8H10', 'C2H6O', 'CH4O', 'C2H4O2']

    for i in range(n):
        sample = {
            'Sample_ID': f'CHROM-{i+1:04d}',
            'Retention_Time_min': round(random.uniform(1, 60), 2),
            'RT_min': round(random.uniform(1, 60), 2),
            'Peak_Area_mAU': round(random.uniform(100, 1000000), 1),
            'Area_mAU*s': round(random.uniform(100, 1000000), 1),
            'Concentration_ppm': round(random.uniform(0.1, 1000), 2),
            'Analyte': random.choice(analytes),
            'Compound': random.choice(compounds),
            'Peak_Height_mAU': round(random.uniform(50, 50000), 1),
            'Kovats_Index': round(random.uniform(800, 1400), 1),
            'Peak_Integration': 'baseline',
            'Chromatogram': 'processed',
            'Peak_Shape': 'Gaussian',
            'Injection_volume_uL': round(random.uniform(1, 100), 1),
        }
        samples.append(sample)
    return samples


# ============================================================================
# 11. ELECTROCHEMISTRY - Cyclic voltammetry data
# ============================================================================
def make_electrochemistry_samples(n: int = SAMPLE_COUNT) -> List[Dict[str, Any]]:
    """Generate electrochemistry samples with CV data."""
    samples = []
    for i in range(n):
        sample = {
            'Sample_ID': f'ELECTRO-{i+1:04d}',
            'Potential_V': round(random.uniform(-2, 2), 3),
            'Current_A': round(random.uniform(-0.001, 0.001), 6),
            'Voltage_V': round(random.uniform(-2, 2), 3),
            'Epa_V': round(random.uniform(-1, 1), 3),
            'Epc_V': round(random.uniform(-1, 1), 3),
            'Ipa_A': round(random.uniform(-0.001, 0.001), 6),
            'Ipc_A': round(random.uniform(-0.001, 0.001), 6),
            'Scan_Rate_mV_s': round(random.uniform(10, 1000), 1),
            'Impedance_ohm': round(random.uniform(1, 1000000), 1),
            'Frequency_Hz': round(random.uniform(0.1, 100000), 1),
            'Cyclic_Voltammetry': 'measured',
            'EIS_spectrum': 'measured',
            'Electrode': random.choice(['glassy_carbon', 'gold', 'platinum', 'carbon_paste']),
            'Electrolyte': random.choice(['KCl', 'NaCl', 'H2SO4', 'PBS']),
        }
        samples.append(sample)
    return samples


# ============================================================================
# 12. MATERIALS SCIENCE - Stress-strain and mechanical properties
# ============================================================================
def make_materials_samples(n: int = SAMPLE_COUNT) -> List[Dict[str, Any]]:
    """Generate materials science samples with mechanical test data."""
    samples = []
    for i in range(n):
        sample = {
            'Sample_ID': f'MAT-{i+1:04d}',
            'Stress_MPa': round(random.uniform(0, 2000), 2),
            'Strain_pct': round(random.uniform(0, 50), 2),
            'Force_N': round(random.uniform(1, 50000), 1),
            'Displacement_mm': round(random.uniform(0, 100), 2),
            'UTS_MPa': round(random.uniform(100, 2000), 1),
            'Yield_MPa': round(random.uniform(50, 1500), 1),
            'Hardness_HV': round(random.uniform(50, 1000), 1),
            'Tensile_strength_MPa': round(random.uniform(100, 2000), 1),
            'Youngs_Modulus_GPa': round(random.uniform(1, 500), 2),
            'Elongation_pct': round(random.uniform(1, 50), 2),
            'Stress_Strain_curve': 'measured',
            'Nanoindentation': 'measured',
            'Tensile_test': 'completed',
        }
        samples.append(sample)
    return samples


# ============================================================================
# 13. SOLUTION CHEMISTRY - Water quality parameters
# ============================================================================
def make_solution_samples(n: int = SAMPLE_COUNT) -> List[Dict[str, Any]]:
    """Generate solution chemistry samples with water quality data."""
    samples = []
    for i in range(n):
        sample = {
            'Sample_ID': f'SOLN-{i+1:04d}',
            'pH': round(random.uniform(3, 11), 2),
            'EC_uS_cm': round(random.uniform(10, 50000), 1),
            'TDS_mg_L': round(random.uniform(10, 30000), 1),
            'Alkalinity_mg_L_CaCO3': round(random.uniform(0, 500), 1),
            'Ca_mg_L': round(random.uniform(1, 200), 1),
            'Mg_mg_L': round(random.uniform(0.1, 100), 1),
            'Na_mg_L': round(random.uniform(1, 500), 1),
            'K_mg_L': round(random.uniform(0.1, 50), 1),
            'HCO3_mg_L': round(random.uniform(10, 500), 1),
            'CO3_mg_L': round(random.uniform(0, 200), 1),
            'SO4_mg_L': round(random.uniform(1, 1000), 1),
            'Cl_mg_L': round(random.uniform(1, 1000), 1),
            'NO3_mg_L': round(random.uniform(0.1, 100), 1),
            'Water_Hardness_mg_L_CaCO3': round(random.uniform(10, 1000), 1),
            'Water_Quality_Index': round(random.uniform(0, 100), 1),
        }
        samples.append(sample)
    return samples


# ============================================================================
# 14. MOLECULAR BIOLOGY - qPCR data
# ============================================================================
def make_molecular_samples(n: int = SAMPLE_COUNT) -> List[Dict[str, Any]]:
    """Generate molecular biology samples with qPCR data."""
    samples = []
    targets = ['GAPDH', 'ACTB', 'TP53', 'MYC', 'EGFR', 'BRCA1']
    references = ['18S rRNA', 'GAPDH', 'ACTB']

    for i in range(n):
        sample = {
            'Sample_ID': f'MOL-{i+1:04d}',
            'Ct_value': round(random.uniform(15, 35), 2),
            'Cq': round(random.uniform(15, 35), 2),
            'Melt_Temp_C': round(random.uniform(70, 85), 2),
            'qPCR_cycles': 40,
            'Target': random.choice(targets),
            'Reference': random.choice(references),
            'Efficiency_pct': round(random.uniform(90, 110), 1),
            'Sample_ID_Alias': f'SAMPLE-{i+1:04d}',
            'Gene': random.choice(targets),
            'Relative_expression': round(random.uniform(0.1, 100), 2),
            'NTC_detected': random.choice(['yes', 'no']),
            'Replicate_variability_pct': round(random.uniform(1, 10), 1),
        }
        samples.append(sample)
    return samples


# ============================================================================
# 15. METEOROLOGY - Weather and climate data
# ============================================================================
def make_meteorology_samples(n: int = SAMPLE_COUNT) -> List[Dict[str, Any]]:
    """Generate meteorology samples with weather data."""
    samples = []
    for i in range(n):
        temp = round(random.uniform(-30, 45), 1)
        sample = {
            'Sample_ID': f'METEO-{i+1:04d}',
            'Temperature_C': temp,
            'Temp_C': temp,
            'Precipitation_mm': round(random.uniform(0, 200), 1),
            'Rainfall_mm': round(random.uniform(0, 200), 1),
            'Humidity_pct': round(random.uniform(0, 100), 1),
            'Wind_Speed_m_s': round(random.uniform(0, 30), 1),
            'Wind_Direction_deg': round(random.uniform(0, 360), 1),
            'Pressure_hPa': round(random.uniform(900, 1100), 1),
            'Solar_Radiation_W_m2': round(random.uniform(0, 1200), 1),
            'Dewpoint_C': round(random.uniform(-40, 30), 1),
            'Date': f'2024-{random.randint(1, 12):02d}-{random.randint(1, 28):02d}',
            'Weather_station': f'STN-{random.randint(1, 50):03d}',
        }
        samples.append(sample)
    return samples


# ============================================================================
# 16. PHYSICS - Time series and signal data
# ============================================================================
def make_physics_samples(n: int = SAMPLE_COUNT) -> List[Dict[str, Any]]:
    """Generate physics samples with signal measurement data."""
    samples = []
    for i in range(n):
        sample = {
            'Sample_ID': f'PHYS-{i+1:04d}',
            'Time_s': round(random.uniform(0, 1000), 3),
            'Signal_V': round(random.uniform(-5, 5), 4),
            'Amplitude_V': round(random.uniform(0, 10), 3),
            'Voltage_V': round(random.uniform(-10, 10), 3),
            'Current_A': round(random.uniform(-0.1, 0.1), 5),
            'Power_W': round(random.uniform(0, 1000), 2),
            'Acceleration_m_s2': round(random.uniform(-20, 20), 2),
            'Force_N': round(random.uniform(-1000, 1000), 1),
            'Pressure_Pa': round(random.uniform(0, 200000), 1),
            'Displacement_mm': round(random.uniform(-50, 50), 2),
            'Frequency_Hz': round(random.uniform(0.1, 10000), 1),
            'FFT_amplitude': round(random.uniform(0, 100), 2),
            'Signal_to_Noise_ratio': round(random.uniform(1, 100), 1),
            'Voltage_signal': 'measured',
            'Time_series': 'recorded',
        }
        samples.append(sample)
    return samples


# ============================================================================
# TEST REGISTRY - All panel test data generators
# ============================================================================

FIELD_PANEL_TESTS = {
    'geochemistry': {
        'generator': make_geochemistry_samples,
        'panel_name': 'Geochemistry',
        'panel_icon': '🪨',
        'key_columns': ['SiO2_wt', 'TiO2_wt', 'Al2O3_wt', 'Fe2O3_wt', 'MgO_wt', 'CaO_wt', 'Na2O_wt', 'K2O_wt'],
    },
    'geochronology': {
        'generator': make_geochronology_samples,
        'panel_name': 'Geochronology',
        'panel_icon': '⏳',
        'key_columns': ['206pb_238u', '207pb_235u', '206_age_Ma', '207_age_Ma', 'discordance_%'],
    },
    'petrology': {
        'generator': make_petrology_samples,
        'panel_name': 'Petrology',
        'panel_icon': '🔥',
        'key_columns': ['Quartz_pct', 'Feldspar_pct', 'Plagioclase_pct', 'Orthoclase_pct', 'Biotite_pct'],
    },
    'structural': {
        'generator': make_structural_samples,
        'panel_name': 'Structural Geology',
        'panel_icon': '📐',
        'key_columns': ['Strike_deg', 'Dip_deg', 'Dip_Direction_deg', 'Azimuth_deg', 'Plunge_deg'],
    },
    'geophysics': {
        'generator': make_geophysics_samples,
        'panel_name': 'Geophysics',
        'panel_icon': '🌍',
        'key_columns': ['Gravity_mGal', 'Magnetic_nT', 'Elevation_m', 'Bouguer_mGal', 'Latitude_deg'],
    },
    'spatial': {
        'generator': make_spatial_samples,
        'panel_name': 'GIS & Spatial',
        'panel_icon': '🗺️',
        'key_columns': ['Latitude_deg', 'Longitude_deg', 'Easting_m', 'Northing_m', 'UTM_Zone'],
    },
    'archaeology': {
        'generator': make_archaeology_samples,
        'panel_name': 'Archaeology',
        'panel_icon': '🏺',
        'key_columns': ['Length_mm', 'Width_mm', 'Thickness_mm', 'Mass_g', 'Raw_Material'],
    },
    'zooarch': {
        'generator': make_zooarchaeology_samples,
        'panel_name': 'Zooarchaeology',
        'panel_icon': '🦴',
        'key_columns': ['Taxon', 'NISP', 'MNI', 'Element', 'Species'],
    },
    'spectroscopy': {
        'generator': make_spectroscopy_samples,
        'panel_name': 'Spectroscopy',
        'panel_icon': '🔬',
        'key_columns': ['Technique', 'FTIR_peak_cm-1', 'Wavenumber_cm-1', 'Absorbance_AU', 'Intensity_counts'],
    },
    'chromatography': {
        'generator': make_chromatography_samples,
        'panel_name': 'Chromatography',
        'panel_icon': '⚗️',
        'key_columns': ['Retention_Time_min', 'Peak_Area_mAU', 'Concentration_ppm', 'Analyte', 'Compound'],
    },
    'electrochem': {
        'generator': make_electrochemistry_samples,
        'panel_name': 'Electrochemistry',
        'panel_icon': '⚡',
        'key_columns': ['Potential_V', 'Current_A', 'Scan_Rate_mV_s', 'Impedance_ohm', 'Frequency_Hz'],
    },
    'materials': {
        'generator': make_materials_samples,
        'panel_name': 'Materials Science',
        'panel_icon': '🧱',
        'key_columns': ['Stress_MPa', 'Strain_pct', 'UTS_MPa', 'Yield_MPa', 'Youngs_Modulus_GPa'],
    },
    'solution': {
        'generator': make_solution_samples,
        'panel_name': 'Solution Chemistry',
        'panel_icon': '💧',
        'key_columns': ['pH', 'EC_uS_cm', 'TDS_mg_L', 'Alkalinity_mg_L_CaCO3', 'Ca_mg_L'],
    },
    'molecular': {
        'generator': make_molecular_samples,
        'panel_name': 'Molecular Biology',
        'panel_icon': '🧬',
        'key_columns': ['Ct_value', 'Cq', 'Target', 'Reference', 'Efficiency_pct'],
    },
    'meteorology': {
        'generator': make_meteorology_samples,
        'panel_name': 'Meteorology',
        'panel_icon': '🌤️',
        'key_columns': ['Temperature_C', 'Precipitation_mm', 'Humidity_pct', 'Wind_Speed_m_s', 'Pressure_hPa'],
    },
    'physics': {
        'generator': make_physics_samples,
        'panel_name': 'Physics & Measurement',
        'panel_icon': '📡',
        'key_columns': ['Time_s', 'Signal_V', 'Amplitude_V', 'Voltage_V', 'Frequency_Hz'],
    },
}


def generate_all_test_samples(n_per_panel: int = SAMPLE_COUNT) -> Dict[str, List[Dict[str, Any]]]:
    """Generate test samples for all field panels."""
    all_samples = {}
    for panel_id, info in FIELD_PANEL_TESTS.items():
        print(f"  Generating {n_per_panel} {info['panel_name']} samples...")
        samples = info['generator'](n_per_panel)
        all_samples[panel_id] = samples
    return all_samples


def get_panel_test_info(panel_id: str) -> Dict[str, Any]:
    """Get test info for a specific panel."""
    return FIELD_PANEL_TESTS.get(panel_id, {})


def list_available_panels() -> List[str]:
    """List all available panel IDs."""
    return list(FIELD_PANEL_TESTS.keys())


if __name__ == '__main__':
    # Demo: generate and show summary
    print("Generating test samples for all field panels...")
    all_samples = generate_all_test_samples(50)
    for panel_id, samples in all_samples.items():
        info = FIELD_PANEL_TESTS[panel_id]
        print(f"\n{info['panel_icon']} {info['panel_name']} ({panel_id}): {len(samples)} samples")
        print(f"  Sample columns: {list(samples[0].keys())[:10]}...")
        print(f"  Sample row: {samples[0]}")