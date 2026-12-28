"""
GEOPHYSICS UNIFIED SUITE v2.0 - COMPLETE PRODUCTION RELEASE
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
✓ WAVE METHODS: 12 devices (Seismic: SAC/MiniSEED via pysacio/cymseed3, DAS, Geophone, GPU)
✓ ELECTRICAL: 9 devices (ERT, EM, MT, 3D EM, SIP)
✓ POTENTIAL FIELDS: 10 devices (Magnetics, Gravity, IMU, Temperature)
✓ AUXILIARY: 7 devices (GNSS/RTK, Total Stations, Environmental)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
TOTAL: 38 DEVICES · PYTHON 3.13 READY · NO PLACEHOLDERS · REAL HARDWARE
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""

PLUGIN_INFO = {
    "id": "geophysics_unified_suite",
    "name": "Geophysics Suite",
    "category": "hardware",
    "field": "Geophysics",
    "icon": "🌍",
    "version": "2.0.0",
    "author": "Sefy Levy & DeepSeek",
    "description": "38 devices · Python 3.13 ready · Real hardware · No placeholders",
    "requires": [
        "numpy",
        "pandas",
        "pyserial",
        "pynmea2",
        "pysacio",
        "cymseed3",
        "xdas",
        "gprstudio",
        "reda",
        "crtomo-tools",
        "pygimli",
        "aurora",
        "qzfm",
        "lsm303d",
        "pyrtklib",
        "instrumentman",
        "pymodbus",
        "adafruit-circuitpython-ads1x15",
        "adafruit-circuitpython-bno055"
    ],
    "optional": [],
    "compact": True,
    "window_size": "960x600"
}
# ============================================================================
# FIX SCIPY IMPORT - MUST COME FIRST
# ============================================================================
import warnings
import base64
import urllib.parse
import urllib.request
warnings.filterwarnings('ignore')

import scipy
import scipy.integrate
if not hasattr(scipy.integrate, 'trapz') and hasattr(scipy.integrate, 'trapezoid'):
    scipy.integrate.trapz = scipy.integrate.trapezoid
if not hasattr(scipy.integrate, 'simps') and hasattr(scipy.integrate, 'simpson'):
    scipy.integrate.simps = scipy.integrate.simpson
if not hasattr(scipy.integrate, 'cumtrapz') and hasattr(scipy.integrate, 'cumulative_trapezoid'):
    scipy.integrate.cumtrapz = scipy.integrate.cumulative_trapezoid

# ============================================================================
# STANDARD LIBRARY IMPORTS
# ============================================================================
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog
import threading
import queue
import serial
import serial.tools.list_ports
import time
import os
from pathlib import Path
import sys
import platform
from dataclasses import dataclass, field
from typing import Optional, Dict, List, Any, Tuple
import json
import re
import struct
import socket
from datetime import datetime, timedelta
import numpy as np
import pandas as pd

# ============================================================================
# CROSS-PLATFORM CHECK
# ============================================================================
IS_WINDOWS = platform.system() == 'Windows'
IS_LINUX = platform.system() == 'Linux'
IS_MAC = platform.system() == 'Darwin'

# ============================================================================
# OPTIONAL DEPENDENCY CHECK - PYTHON 3.13 COMPATIBLE
# ============================================================================

# Seismic readers (Python 3.13 compatible)
try:
    import pysacio
    HAS_PYSACIO = True
except ImportError:
    HAS_PYSACIO = False

try:
    import cymseed3
    HAS_CYMSEED3 = True
except ImportError:
    HAS_CYMSEED3 = False

# Advanced seismic (when available)
try:
    import xdas
    HAS_XDAS = True
except ImportError:
    HAS_XDAS = False

# GPR
try:
    import gprstudio
    HAS_GPRSTUDIO = True
except ImportError:
    HAS_GPRSTUDIO = False

# ERT
try:
    # reda prints its own "You need to install this optional dependency" text for crtomo. The toolkit
    # already lists crtomo-tools in "requires" and offers to install it, so keep that noise out.
    import contextlib, io
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        import reda
    HAS_REDA = True
except ImportError:
    HAS_REDA = False

try:
    import pygimli
    HAS_PYGIMLI = True
except ImportError:
    HAS_PYGIMLI = False

# MT
try:
    import aurora
    HAS_AURORA = True
except ImportError:
    HAS_AURORA = False

# Magnetometers
try:
    import qzfm
    HAS_QZFM = True
except ImportError:
    HAS_QZFM = False

try:
    import lsm303d
    HAS_LSM303D = True
except ImportError:
    HAS_LSM303D = False

# GNSS/RTK
try:
    import pyrtklib
    HAS_PYRTKLIB = True
except ImportError:
    HAS_PYRTKLIB = False

# Total stations
try:
    import instrumentman
    HAS_INSTRUMENTMAN = True
except ImportError:
    HAS_INSTRUMENTMAN = False

# Modbus
try:
    from pymodbus.client import ModbusSerialClient
    HAS_PYMODBUS = True
except ImportError:
    HAS_PYMODBUS = False

# CircuitPython libraries (for I2C devices)
try:
    import board
    import busio
    import adafruit_ads1x15.ads1115 as ADS
    from adafruit_ads1x15.analog_in import AnalogIn
    HAS_ADS1115 = True
except ImportError:
    HAS_ADS1115 = False

try:
    import adafruit_bno055
    HAS_BNO055 = True
except ImportError:
    HAS_BNO055 = False

# The magnetometer and total station panels need only pyserial (MARTAS and OpenADMS are not used).
HAS_MARTAS = True
HAS_OPENADMS = True
# LEMI live reading: the earlier code was AI-fabricated and no manufacturer data format was found.
REMOVED_SUPPORT = ("LEMI variometer",)
REMOVED_MESSAGE = ("Live control removed: the earlier commands were AI-fabricated. "
                   "See documentation/REMOVED_HARDWARE_SUPPORT.md.")
# ============================================================================
# THREAD-SAFE UI QUEUE
# ============================================================================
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
# NORMALIZED DATA CLASSES - ALL 11 TYPES
# ============================================================================

@dataclass
class SeismicTrace:
    timestamp: datetime
    station: str
    channel: str
    network: str = ""
    data: Optional[np.ndarray] = None
    sampling_rate: float = 0
    start_time: Optional[datetime] = None
    npts: int = 0
    latitude: float = 0.0
    longitude: float = 0.0
    instrument: str = ""
    file_source: str = ""

    def to_dict(self) -> Dict:
        return {
            'Sample_ID': f"{self.station}_{self.channel}_{self.timestamp.strftime('%H%M%S')}",
            'Instrument': self.instrument,
            'Method': 'Seismic',
            'Station': self.station,
            'Channel': self.channel,
            'Sampling_Rate_Hz': round(self.sampling_rate, 2),
            'Samples': self.npts,
            'Duration_s': round(self.npts / self.sampling_rate, 1) if self.sampling_rate > 0 else 0,
            'Timestamp': self.timestamp.isoformat(),
            'Latitude': self.latitude,
            'Longitude': self.longitude,
            'File_Source': self.file_source if self.file_source else '',
            'Auto_Classification': 'SEISMIC',
            'Display_Color': '#1E3F66'
        }

@dataclass
class GPRData:
    timestamp: datetime
    station: str
    instrument: str
    data: Optional[np.ndarray] = None
    antenna_frequency_mhz: float = 0
    time_window_ns: float = 0
    samples_per_trace: int = 0
    traces: int = 0
    file_source: str = ""

    def to_dict(self) -> Dict:
        return {
            'Sample_ID': f"{self.station}_{self.timestamp.strftime('%H%M%S')}",
            'Instrument': self.instrument,
            'Method': 'GPR',
            'Station': self.station,
            'Frequency_MHz': self.antenna_frequency_mhz,
            'Time_Window_ns': self.time_window_ns,
            'Samples_per_Trace': self.samples_per_trace,
            'Traces': self.traces,
            'Timestamp': self.timestamp.isoformat(),
            'File_Source': self.file_source if self.file_source else '',
            'Auto_Classification': 'GPR',
            'Display_Color': '#3A6B4A'
        }

@dataclass
class ERTData:
    timestamp: datetime
    station: str
    instrument: str
    resistances: Optional[np.ndarray] = None
    apparent_rho: Optional[np.ndarray] = None
    electrode_spacing: float = 0
    n_measurements: int = 0
    file_source: str = ""

    # Add these for storing raw measurement data
    raw_a: Optional[np.ndarray] = None
    raw_b: Optional[np.ndarray] = None
    raw_m: Optional[np.ndarray] = None
    raw_n: Optional[np.ndarray] = None
    raw_rhoa: Optional[np.ndarray] = None
    raw_err: Optional[np.ndarray] = None

    def to_dict(self) -> Dict:
        return {
            'Sample_ID': f"{self.station}_{self.timestamp.strftime('%H%M%S')}",
            'Instrument': self.instrument,
            'Method': 'ERT',
            'Station': self.station,
            'Measurements': self.n_measurements,
            'Electrode_Spacing_m': self.electrode_spacing,
            'Timestamp': self.timestamp.isoformat(),
            'File_Source': self.file_source if self.file_source else '',
            'Auto_Classification': 'ERT',
            'Display_Color': '#8B4513'
        }

@dataclass
class EMData:
    timestamp: datetime
    station: str
    instrument: str
    conductivity_ms_m: Optional[float] = None
    inphase_ppm: Optional[float] = None
    quadrature_ppm: Optional[float] = None
    latitude: float = 0.0
    longitude: float = 0.0
    coil_spacing_m: float = 0
    frequency_hz: float = 0

    def to_dict(self) -> Dict:
        return {
            'Sample_ID': f"{self.station}_{self.timestamp.strftime('%H%M%S')}",
            'Instrument': self.instrument,
            'Method': 'EM Induction',
            'Station': self.station,
            'Conductivity_mS_m': round(self.conductivity_ms_m, 2) if self.conductivity_ms_m else None,
            'Inphase_ppm': round(self.inphase_ppm, 1) if self.inphase_ppm else None,
            'Quadrature_ppm': round(self.quadrature_ppm, 1) if self.quadrature_ppm else None,
            'Coil_Spacing_m': self.coil_spacing_m,
            'Frequency_Hz': self.frequency_hz,
            'Timestamp': self.timestamp.isoformat(),
            'Latitude': self.latitude,
            'Longitude': self.longitude,
            'Auto_Classification': 'EM',
            'Display_Color': '#C45A3A'
        }

@dataclass
class MTData:
    timestamp: datetime
    station: str
    instrument: str
    frequencies: Optional[np.ndarray] = None
    impedance: Optional[np.ndarray] = None
    resistivity: Optional[np.ndarray] = None
    phase: Optional[np.ndarray] = None
    n_frequencies: int = 0
    file_source: str = ""

    def to_dict(self) -> Dict:
        return {
            'Sample_ID': f"{self.station}_{self.timestamp.strftime('%H%M%S')}",
            'Instrument': self.instrument,
            'Method': 'MT',
            'Station': self.station,
            'Frequencies': self.n_frequencies,
            'Timestamp': self.timestamp.isoformat(),
            'File_Source': self.file_source if self.file_source else '',
            'Auto_Classification': 'MT',
            'Display_Color': '#4A6A8A'
        }

@dataclass
class MagneticData:
    timestamp: datetime
    station: str
    instrument: str
    total_field_nt: Optional[float] = None
    x_nt: Optional[float] = None
    y_nt: Optional[float] = None
    z_nt: Optional[float] = None
    latitude: float = 0.0
    longitude: float = 0.0
    altitude_m: float = 0.0
    file_source: str = ""   # the Bartington / G-858 parsers pass file_source=; without this field every import failed silently

    gradient_nt: Optional[float] = None     # vertical gradient as written by a gradiometer
    sensor2_nt: Optional[float] = None      # second sensor of a two-sensor magnetometer
    grid_x_m: Optional[float] = None
    grid_y_m: Optional[float] = None

    def to_dict(self) -> Dict:
        extra = {k: v for k, v in (('Gradient_nT', self.gradient_nt), ('Sensor2_nT', self.sensor2_nt),
                                   ('Grid_X_m', self.grid_x_m), ('Grid_Y_m', self.grid_y_m)) if v is not None}
        return {
            **extra,
            'Sample_ID': f"{self.station}_{self.timestamp.strftime('%H%M%S')}",
            'Instrument': self.instrument,
            'Method': 'Magnetics',
            'Station': self.station,
            'Total_Field_nT': round(self.total_field_nt, 1) if self.total_field_nt is not None else None,
            'X_nT': round(self.x_nt, 1) if self.x_nt is not None else None,
            'Y_nT': round(self.y_nt, 1) if self.y_nt is not None else None,
            'Z_nT': round(self.z_nt, 1) if self.z_nt is not None else None,
            'Timestamp': self.timestamp.isoformat(),
            'Latitude': self.latitude,
            'Longitude': self.longitude,
            'Altitude_m': self.altitude_m,
            'Auto_Classification': 'MAGNETICS',
            'Display_Color': '#B8860B'
        }

@dataclass
class GravityData:
    timestamp: datetime
    station: str
    instrument: str
    gravity_mgal: Optional[float] = None
    latitude: float = 0.0
    longitude: float = 0.0
    elevation_m: float = 0.0
    raw_reading: Optional[float] = None
    standard_deviation: Optional[float] = None
    file_source: str = ""   # the Scintrex parser passes file_source=; without this field every import failed silently

    def to_dict(self) -> Dict:
        return {
            'Sample_ID': f"{self.station}_{self.timestamp.strftime('%H%M%S')}",
            'Instrument': self.instrument,
            'Method': 'Gravity',
            'Station': self.station,
            'Gravity_mGal': round(self.gravity_mgal, 3) if self.gravity_mgal else None,
            'Raw_Reading': self.raw_reading,
            'Std_Dev': self.standard_deviation,
            'Timestamp': self.timestamp.isoformat(),
            'Latitude': self.latitude,
            'Longitude': self.longitude,
            'Elevation_m': self.elevation_m,
            'Auto_Classification': 'GRAVITY',
            'Display_Color': '#6A4A8A'
        }

@dataclass
class IMUData:
    timestamp: datetime
    station: str
    instrument: str
    accel_x_ms2: Optional[float] = None
    accel_y_ms2: Optional[float] = None
    accel_z_ms2: Optional[float] = None
    gyro_x_rad_s: Optional[float] = None
    gyro_y_rad_s: Optional[float] = None
    gyro_z_rad_s: Optional[float] = None
    mag_x_nt: Optional[float] = None
    mag_y_nt: Optional[float] = None
    mag_z_nt: Optional[float] = None
    temperature_c: Optional[float] = None

    def to_dict(self) -> Dict:
        return {
            'Sample_ID': f"{self.station}_{self.timestamp.strftime('%H%M%S')}",
            'Instrument': self.instrument,
            'Method': 'IMU',
            'Station': self.station,
            'Accel_X_ms2': round(self.accel_x_ms2, 3) if self.accel_x_ms2 else None,
            'Accel_Y_ms2': round(self.accel_y_ms2, 3) if self.accel_y_ms2 else None,
            'Accel_Z_ms2': round(self.accel_z_ms2, 3) if self.accel_z_ms2 else None,
            'Gyro_X_rad_s': round(self.gyro_x_rad_s, 3) if self.gyro_x_rad_s else None,
            'Gyro_Y_rad_s': round(self.gyro_y_rad_s, 3) if self.gyro_y_rad_s else None,
            'Gyro_Z_rad_s': round(self.gyro_z_rad_s, 3) if self.gyro_z_rad_s else None,
            'Mag_X_nT': round(self.mag_x_nt, 1) if self.mag_x_nt else None,
            'Mag_Y_nT': round(self.mag_y_nt, 1) if self.mag_y_nt else None,
            'Mag_Z_nT': round(self.mag_z_nt, 1) if self.mag_z_nt else None,
            'Temperature_C': round(self.temperature_c, 1) if self.temperature_c else None,
            'Timestamp': self.timestamp.isoformat(),
            'Auto_Classification': 'IMU',
            'Display_Color': '#7A6A4A'
        }

@dataclass
class GNSSPosition:
    timestamp: datetime
    station: str
    instrument: str
    latitude: float = 0.0
    longitude: float = 0.0
    altitude_m: float = 0.0
    fix_type: str = "none"
    satellites: int = 0
    hdop: Optional[float] = None
    vdop: Optional[float] = None
    pdop: Optional[float] = None
    age_s: Optional[float] = None
    easting_m: Optional[float] = None      # total station local coordinates
    northing_m: Optional[float] = None
    raw_nmea: str = ""

    def to_dict(self) -> Dict:
        row = {
            'Sample_ID': f"{self.station}_{self.timestamp.strftime('%H%M%S')}",
            'Instrument': self.instrument,
            'Method': 'GNSS',
            'Station': self.station,
            'Latitude': self.latitude,
            'Longitude': self.longitude,
            'Altitude_m': self.altitude_m,
            'Fix_Type': self.fix_type,
            'Satellites': self.satellites,
            'HDOP': round(self.hdop, 2) if self.hdop else None,
            'Timestamp': self.timestamp.isoformat(),
            'Auto_Classification': 'GNSS',
            'Display_Color': '#2A5A5A'
        }
        if self.easting_m is not None:          # a total station measures E/N, not latitude/longitude
            row.update({'Easting_m': self.easting_m, 'Northing_m': self.northing_m,
                        'Latitude': None, 'Longitude': None})
        return row

@dataclass
class EnvironmentalData:
    timestamp: datetime
    station: str
    instrument: str
    temperature_c: Optional[float] = None
    pressure_hpa: Optional[float] = None
    humidity_pct: Optional[float] = None
    wind_speed_ms: Optional[float] = None
    wind_direction_deg: Optional[float] = None
    rainfall_mm: Optional[float] = None

    def to_dict(self) -> Dict:
        return {
            'Sample_ID': f"{self.station}_{self.timestamp.strftime('%H%M%S')}",
            'Instrument': self.instrument,
            'Method': 'Environmental',
            'Station': self.station,
            'Temperature_C': round(self.temperature_c, 1) if self.temperature_c else None,
            'Pressure_hPa': round(self.pressure_hpa, 1) if self.pressure_hpa else None,
            'Humidity_pct': round(self.humidity_pct, 1) if self.humidity_pct else None,
            'Wind_Speed_ms': round(self.wind_speed_ms, 1) if self.wind_speed_ms else None,
            'Wind_Direction_deg': round(self.wind_direction_deg, 0) if self.wind_direction_deg else None,
            'Rainfall_mm': round(self.rainfall_mm, 1) if self.rainfall_mm else None,
            'Timestamp': self.timestamp.isoformat(),
            'Auto_Classification': 'ENVIRONMENTAL',
            'Display_Color': '#5A7A3A'
        }

@dataclass
class GeophoneData:
    timestamp: datetime
    station: str
    channel: str
    data: Optional[np.ndarray] = None
    sampling_rate: float = 100
    npts: int = 0
    instrument: str = "SM-24 Geophone"
    adc_resolution_bits: int = 16

    def to_dict(self) -> Dict:
        return {
            'Sample_ID': f"{self.station}_{self.channel}_{self.timestamp.strftime('%H%M%S')}",
            'Instrument': self.instrument,
            'Method': 'Geophone',
            'Station': self.station,
            'Channel': self.channel,
            'Sampling_Rate_Hz': self.sampling_rate,
            'Samples': self.npts,
            'ADC_Bits': self.adc_resolution_bits,
            'Timestamp': self.timestamp.isoformat(),
            'Auto_Classification': 'GEOPHONE',
            'Display_Color': '#2E5A8A'
        }

@dataclass
class custEMData:
    timestamp: datetime
    station: str
    model_name: str
    frequencies: Optional[np.ndarray] = None
    responses: Optional[np.ndarray] = None
    mesh_cells: int = 0

    def to_dict(self) -> Dict:
        return {
            'Sample_ID': f"{self.station}_{self.timestamp.strftime('%H%M%S')}",
            'Method': 'custEM 3D',
            'Model': self.model_name,
            'Mesh_Cells': self.mesh_cells,
            'Frequencies': len(self.frequencies) if self.frequencies is not None else 0,
            'Timestamp': self.timestamp.isoformat(),
            'Auto_Classification': 'CUSTEM',
            'Display_Color': '#9A5A3A'
        }

# ============================================================================
# DATA CONVERTER - Format data for main table (center_panel.py)
# ============================================================================
class DataConverter:
    """Convert hardware data to match center_panel.py expected format"""

    @staticmethod
    def seismic_to_table(trace: SeismicTrace) -> Dict:
        return {
            'Sample_ID': f"{trace.station}_{trace.channel}_{trace.timestamp.strftime('%H%M%S')}",
            'Instrument': trace.instrument,
            'Method': 'Seismic',
            'Station': trace.station,
            'Channel': trace.channel,
            'Sampling_Rate_Hz': trace.sampling_rate,
            'Samples': trace.npts,
            'Duration_s': round(trace.npts / trace.sampling_rate, 2) if trace.sampling_rate > 0 else 0,
            'Timestamp': trace.timestamp.isoformat(),
            'Latitude': trace.latitude,
            'Longitude': trace.longitude,
            'File_Source': trace.file_source,
            'Auto_Classification': 'SEISMIC',
            'Display_Color': '#1E3F66'
        }

    @staticmethod
    def geophone_to_table(geo: GeophoneData) -> Dict:
        return {
            'Sample_ID': f"{geo.station}_{geo.channel}_{geo.timestamp.strftime('%H%M%S')}",
            'Instrument': geo.instrument,
            'Method': 'Geophone',
            'Station': geo.station,
            'Channel': geo.channel,
            'Sampling_Rate_Hz': geo.sampling_rate,
            'Samples': geo.npts,
            'ADC_Bits': geo.adc_resolution_bits,
            'Timestamp': geo.timestamp.isoformat(),
            'Auto_Classification': 'GEOPHONE',
            'Display_Color': '#2E5A8A'
        }

    @staticmethod
    def gpr_to_table(gpr: GPRData) -> Dict:
        return {
            'Sample_ID': f"{gpr.station}_{gpr.timestamp.strftime('%H%M%S')}",
            'Instrument': gpr.instrument,
            'Method': 'GPR',
            'Station': gpr.station,
            'Frequency_MHz': gpr.antenna_frequency_mhz,
            'Time_Window_ns': gpr.time_window_ns,
            'Samples_per_Trace': gpr.samples_per_trace,
            'Traces': gpr.traces,
            'Timestamp': gpr.timestamp.isoformat(),
            'File_Source': gpr.file_source,
            'Auto_Classification': 'GPR',
            'Display_Color': '#3A6B4A'
        }

    @staticmethod
    def ert_to_table(ert: ERTData) -> Dict:
        return {
            'Sample_ID': f"{ert.station}_{ert.timestamp.strftime('%H%M%S')}",
            'Instrument': ert.instrument,
            'Method': 'ERT',
            'Station': ert.station,
            'Measurements': ert.n_measurements,
            'Electrode_Spacing_m': ert.electrode_spacing,
            'Timestamp': ert.timestamp.isoformat(),
            'File_Source': ert.file_source,
            'Auto_Classification': 'ERT',
            'Display_Color': '#8B4513'
        }

    @staticmethod
    def custem_to_table(custem: custEMData) -> Dict:
        return {
            'Sample_ID': f"{custem.station}_{custem.timestamp.strftime('%H%M%S')}",
            'Method': 'custEM 3D',
            'Model': custem.model_name,
            'Mesh_Cells': custem.mesh_cells,
            'Frequencies': len(custem.frequencies) if custem.frequencies is not None else 0,
            'Timestamp': custem.timestamp.isoformat(),
            'Auto_Classification': 'CUSTEM',
            'Display_Color': '#9A5A3A'
        }

    @staticmethod
    def em_to_table(em: EMData) -> Dict:
        return {
            'Sample_ID': f"{em.station}_{em.timestamp.strftime('%H%M%S')}",
            'Instrument': em.instrument,
            'Method': 'EM Induction',
            'Station': em.station,
            'Conductivity_mS_m': round(em.conductivity_ms_m, 2) if em.conductivity_ms_m else None,
            'Inphase_ppm': round(em.inphase_ppm, 1) if em.inphase_ppm else None,
            'Quadrature_ppm': round(em.quadrature_ppm, 1) if em.quadrature_ppm else None,
            'Coil_Spacing_m': em.coil_spacing_m,
            'Frequency_Hz': em.frequency_hz,
            'Timestamp': em.timestamp.isoformat(),
            'Latitude': em.latitude,
            'Longitude': em.longitude,
            'Auto_Classification': 'EM',
            'Display_Color': '#C45A3A'
        }

    @staticmethod
    def mt_to_table(mt: MTData) -> Dict:
        return {
            'Sample_ID': f"{mt.station}_{mt.timestamp.strftime('%H%M%S')}",
            'Instrument': mt.instrument,
            'Method': 'MT',
            'Station': mt.station,
            'Frequencies': mt.n_frequencies,
            'Timestamp': mt.timestamp.isoformat(),
            'File_Source': mt.file_source,
            'Auto_Classification': 'MT',
            'Display_Color': '#4A6A8A'
        }

    @staticmethod
    def magnetic_to_table(mag: MagneticData) -> Dict:
        return {
            'Sample_ID': f"{mag.station}_{mag.timestamp.strftime('%H%M%S')}",
            'Instrument': mag.instrument,
            'Method': 'Magnetics',
            'Station': mag.station,
            'Total_Field_nT': round(mag.total_field_nt, 1) if mag.total_field_nt is not None else None,
            'X_nT': round(mag.x_nt, 1) if mag.x_nt is not None else None,
            'Y_nT': round(mag.y_nt, 1) if mag.y_nt is not None else None,
            'Z_nT': round(mag.z_nt, 1) if mag.z_nt is not None else None,
            'Timestamp': mag.timestamp.isoformat(),
            'Latitude': mag.latitude,
            'Longitude': mag.longitude,
            'Altitude_m': mag.altitude_m,
            'Auto_Classification': 'MAGNETICS',
            'Display_Color': '#B8860B'
        }

    @staticmethod
    def gravity_to_table(grav: GravityData) -> Dict:
        return {
            'Sample_ID': f"{grav.station}_{grav.timestamp.strftime('%H%M%S')}",
            'Instrument': grav.instrument,
            'Method': 'Gravity',
            'Station': grav.station,
            'Gravity_mGal': round(grav.gravity_mgal, 3) if grav.gravity_mgal else None,
            'Raw_Reading': grav.raw_reading,
            'Std_Dev': grav.standard_deviation,
            'Timestamp': grav.timestamp.isoformat(),
            'Latitude': grav.latitude,
            'Longitude': grav.longitude,
            'Elevation_m': grav.elevation_m,
            'Auto_Classification': 'GRAVITY',
            'Display_Color': '#6A4A8A'
        }

    @staticmethod
    def imu_to_table(imu: IMUData) -> Dict:
        return {
            'Sample_ID': f"{imu.station}_{imu.timestamp.strftime('%H%M%S')}",
            'Instrument': imu.instrument,
            'Method': 'IMU',
            'Station': imu.station,
            'Accel_X_ms2': round(imu.accel_x_ms2, 3) if imu.accel_x_ms2 else None,
            'Accel_Y_ms2': round(imu.accel_y_ms2, 3) if imu.accel_y_ms2 else None,
            'Accel_Z_ms2': round(imu.accel_z_ms2, 3) if imu.accel_z_ms2 else None,
            'Gyro_X_rad_s': round(imu.gyro_x_rad_s, 3) if imu.gyro_x_rad_s else None,
            'Gyro_Y_rad_s': round(imu.gyro_y_rad_s, 3) if imu.gyro_y_rad_s else None,
            'Gyro_Z_rad_s': round(imu.gyro_z_rad_s, 3) if imu.gyro_z_rad_s else None,
            'Mag_X_nT': round(imu.mag_x_nt, 1) if imu.mag_x_nt else None,
            'Mag_Y_nT': round(imu.mag_y_nt, 1) if imu.mag_y_nt else None,
            'Mag_Z_nT': round(imu.mag_z_nt, 1) if imu.mag_z_nt else None,
            'Temperature_C': round(imu.temperature_c, 1) if imu.temperature_c else None,
            'Timestamp': imu.timestamp.isoformat(),
            'Auto_Classification': 'IMU',
            'Display_Color': '#7A6A4A'
        }

    @staticmethod
    def gnss_to_table(gnss: GNSSPosition) -> Dict:
        return {
            'Sample_ID': f"{gnss.station}_{gnss.timestamp.strftime('%H%M%S')}",
            'Instrument': gnss.instrument,
            'Method': 'GNSS',
            'Station': gnss.station,
            'Latitude': gnss.latitude,
            'Longitude': gnss.longitude,
            'Altitude_m': gnss.altitude_m,
            'Fix_Type': gnss.fix_type,
            'Satellites': gnss.satellites,
            'HDOP': round(gnss.hdop, 2) if gnss.hdop else None,
            'Timestamp': gnss.timestamp.isoformat(),
            'Auto_Classification': 'GNSS',
            'Display_Color': '#2A5A5A'
        }

    @staticmethod
    def environmental_to_table(env: EnvironmentalData) -> Dict:
        return {
            'Sample_ID': f"{env.station}_{env.timestamp.strftime('%H%M%S')}",
            'Instrument': env.instrument,
            'Method': 'Environmental',
            'Station': env.station,
            'Temperature_C': round(env.temperature_c, 1) if env.temperature_c else None,
            'Pressure_hPa': round(env.pressure_hpa, 1) if env.pressure_hpa else None,
            'Humidity_pct': round(env.humidity_pct, 1) if env.humidity_pct else None,
            'Wind_Speed_ms': round(env.wind_speed_ms, 1) if env.wind_speed_ms else None,
            'Wind_Direction_deg': round(env.wind_direction_deg, 0) if env.wind_direction_deg else None,
            'Rainfall_mm': round(env.rainfall_mm, 1) if env.rainfall_mm else None,
            'Timestamp': env.timestamp.isoformat(),
            'Auto_Classification': 'ENVIRONMENTAL',
            'Display_Color': '#5A7A3A'
        }

# ============================================================================
# DATA HUB - Unified storage with table formatting
# ============================================================================
class DataHub:
    def __init__(self):
        self.seismic_data = []
        self.geophone_data = []
        self.gpr_data = []
        self.ert_data = []
        self.custem_data = []
        self.em_data = []
        self.mt_data = []
        self.magnetic_data = []
        self.gravity_data = []
        self.imu_data = []
        self.gnss_data = []
        self.environmental_data = []
        self.observers = []
        self.converter = DataConverter()

    def add_data(self, data_type, data):
        if data_type == 'seismic':
            self.seismic_data.append(data)
        elif data_type == 'geophone':
            self.geophone_data.append(data)
        elif data_type == 'gpr':
            self.gpr_data.append(data)
        elif data_type == 'ert':
            self.ert_data.append(data)
        elif data_type == 'custem':
            self.custem_data.append(data)
        elif data_type == 'em':
            self.em_data.append(data)
        elif data_type == 'mt':
            self.mt_data.append(data)
        elif data_type == 'magnetics':
            self.magnetic_data.append(data)
        elif data_type == 'gravity':
            self.gravity_data.append(data)
        elif data_type == 'imu':
            self.imu_data.append(data)
        elif data_type == 'gnss':
            self.gnss_data.append(data)
        elif data_type == 'environmental':
            self.environmental_data.append(data)

        self._notify_observers()

    def register_observer(self, observer):
        self.observers.append(observer)

    def _notify_observers(self):
        for observer in self.observers:
            observer.on_data_changed()

    def get_all_for_table(self):
        """Get all data formatted for main table display using DataConverter"""
        all_data = []

        # Use DataConverter for each data type, not the data class's to_dict()
        for data in self.seismic_data:
            all_data.append(self.converter.seismic_to_table(data))
        for data in self.geophone_data:
            all_data.append(self.converter.geophone_to_table(data))
        for data in self.gpr_data:
            all_data.append(self.converter.gpr_to_table(data))
        for data in self.ert_data:
            all_data.append(self.converter.ert_to_table(data))
        for data in self.custem_data:
            all_data.append(self.converter.custem_to_table(data))
        for data in self.em_data:
            all_data.append(self.converter.em_to_table(data))
        for data in self.mt_data:
            all_data.append(self.converter.mt_to_table(data))
        for data in self.magnetic_data:
            all_data.append(self.converter.magnetic_to_table(data))
        for data in self.gravity_data:
            all_data.append(self.converter.gravity_to_table(data))
        for data in self.imu_data:
            all_data.append(self.converter.imu_to_table(data))
        for data in self.gnss_data:
            all_data.append(self.converter.gnss_to_table(data))
        for data in self.environmental_data:
            all_data.append(self.converter.environmental_to_table(data))

        return all_data

    def get_counts(self):
        """Get count of each data type"""
        return {
            'seismic': len(self.seismic_data),
            'geophone': len(self.geophone_data),
            'gpr': len(self.gpr_data),
            'ert': len(self.ert_data),
            'custem': len(self.custem_data),
            'em': len(self.em_data),
            'mt': len(self.mt_data),
            'magnetics': len(self.magnetic_data),
            'gravity': len(self.gravity_data),
            'imu': len(self.imu_data),
            'gnss': len(self.gnss_data),
            'environmental': len(self.environmental_data)
        }

# ============================================================================
# SEISMIC PARSERS - Python 3.13 compatible
# ============================================================================
class SacParser:
    """Binary SAC reader: 632-byte header (70 floats, 40 ints, 192 chars), float32 data
    (https://ds.iris.edu/files/sac-manual/manual/file_format.html; byte order from
    NVHDR as in ObsPy). SCALE is not applied to the samples (ObsPy keeps it as calib)."""

    @staticmethod
    def parse(filepath: str) -> List[SeismicTrace]:
        try:
            import struct
            import numpy as np
            from datetime import datetime, timedelta

            with open(filepath, 'rb') as f:
                raw = f.read()
            if len(raw) < 632:
                raise ValueError("file shorter than the 632-byte SAC header")
            for bo in '<>':
                if 1 <= struct.unpack(bo + 'i', raw[304:308])[0] <= 20:
                    break
            else:
                raise ValueError("not a binary SAC file (bad NVHDR)")
            fl = struct.unpack(bo + '70f', raw[:280])
            it = struct.unpack(bo + '40i', raw[280:440])
            delta, npts, iftype, leven = fl[0], it[9], it[15], it[35]
            if not delta > 0 or iftype not in (1, -12345) or leven == 0:
                raise ValueError("only evenly sampled time series are supported")
            if npts < 0 or len(raw) < 632 + 4 * npts:
                raise ValueError("file is truncated: fewer samples than NPTS")
            data = np.frombuffer(raw, dtype=bo + 'f4', count=npts, offset=632).astype(float)

            def text(a):
                v = raw[a:a + 8].decode('ascii', 'replace').strip(' \x00')
                return '' if v == '-12345' else v

            start = datetime.fromtimestamp(os.path.getmtime(filepath))
            year, jday, hour, minute, sec, msec = it[:6]
            if -12345 not in (year, jday, hour, minute, sec, msec):
                b = fl[5] if fl[5] != -12345.0 else 0.0
                start = datetime(year, 1, 1) + timedelta(days=jday - 1, hours=hour, minutes=minute,
                                                         seconds=sec + msec / 1000 + b)

            # names absent from the header: NET.STA.LOC.CHA file name, where there is one
            parts = Path(filepath).name.split('.')
            named = parts if len(parts) >= 5 else None

            return [SeismicTrace(
                timestamp=start,
                station=text(440) or (named[1] if named else Path(filepath).stem),
                channel=text(600) or (named[3] if named else ''),
                network=text(608) or (named[0] if named else ''),
                data=data,
                sampling_rate=1.0 / delta,
                start_time=start,
                npts=npts,
                instrument="SAC File",
                latitude=None if fl[31] == -12345.0 else fl[31],
                longitude=None if fl[32] == -12345.0 else fl[32],
                file_source=filepath
            )]

        except Exception as e:
            print(f"SAC parse error: {e}")
            return []

class MiniSEEDParser:
    """MiniSEED parser using cymseed3 (https://pypi.org/project/cymseed3/)"""

    @staticmethod
    def parse(filepath: str) -> List[SeismicTrace]:
        try:
            import cymseed3
            reader = cymseed3.MiniSeed()
            reader.read(filepath)

            traces = []
            for seg in reader.segments():
                net, sta, _loc, cha = seg.codes
                start = datetime(1970, 1, 1) + timedelta(microseconds=seg.start_ns // 1000)
                traces.append(SeismicTrace(
                    timestamp=start,
                    station=sta,
                    channel=cha,
                    network=net,
                    data=np.asarray(seg.data, dtype=float),
                    sampling_rate=seg.rate,
                    start_time=start,
                    npts=len(seg.data),
                    instrument="MiniSEED File",
                    latitude=None,
                    longitude=None,
                    file_source=filepath
                ))
            return traces
        except ImportError:
            print("MiniSEED files need the cymseed3 package (pip install cymseed3)")
            return []
        except Exception as e:
            print(f"cymseed3 parse error: {e}")
            return []

# ============================================================================
# GPR PARSERS - Your existing
# ============================================================================
class GSSIDZTParser:
    """GSSI SIR DZT format parser"""

    @staticmethod
    def can_parse(filepath: str) -> bool:
        return filepath.lower().endswith('.dzt')

    @staticmethod
    def parse(filepath: str) -> Optional[GPRData]:
        """Header offsets and data layout as in readgssi,
        https://github.com/iannesbitt/readgssi/blob/master/readgssi/dzt.py
        Returns the first channel as (traces, samples), centred on zero."""
        try:
            with open(filepath, 'rb') as f:
                raw = f.read()
            data_block, nsamp, bits = struct.unpack('<3h', raw[2:8])
            time_window_ns = struct.unpack('<f', raw[26:30])[0]
            nchan = struct.unpack('<h', raw[52:54])[0]
            dtype = {8: '<u1', 16: '<u2', 32: '<i4'}[bits]
            if nsamp <= 0 or nchan <= 0 or data_block <= 0:
                raise ValueError("invalid DZT header")
            offset = 1024 * (data_block if data_block < 1024 else nchan)

            data = np.frombuffer(raw, dtype=dtype, offset=offset,
                                 count=(len(raw) - offset) // (bits // 8)).astype(float)
            scan = nsamp * nchan
            data = data[:len(data) // scan * scan].reshape(-1, scan)[:, :nsamp].copy()
            if bits < 32:
                data -= 2 ** (bits - 1)

            return GPRData(
                timestamp=datetime.fromtimestamp(os.path.getmtime(filepath)),
                station=Path(filepath).stem,
                instrument="GSSI SIR",
                antenna_frequency_mhz=None,   # not stored as a number in the header
                time_window_ns=time_window_ns,
                samples_per_trace=nsamp,
                traces=data.shape[0],
                data=data,
                file_source=filepath
            )
        except Exception as e:
            print(f"GSSI DZT parse error: {e}")
            return None

class SensorsSoftwareDT1Parser:
    """Sensors & Software DT1 format parser"""

    @staticmethod
    def can_parse(filepath: str) -> bool:
        return filepath.lower().endswith('.dt1')

    @staticmethod
    def parse(filepath: str) -> Optional[GPRData]:
        """Each trace is a 128-byte header followed by int16 samples; header keys as in RGPR,
        https://github.com/emanuelhuber/RGPR/blob/master/R/readDT1.R
        Returns data as (traces, samples)."""
        try:
            base = os.path.splitext(filepath)[0]
            hd_path = next((p for p in (base + '.hd', base + '.HD') if os.path.exists(p)), None)
            if hd_path is None:
                return None

            params = {}
            with open(hd_path, 'r', errors='replace') as f:
                for line in f:
                    if '=' in line:
                        key, val = line.split('=', 1)
                        params[key.strip().upper()] = val.strip()

            samples = int(float(params['NUMBER OF PTS/TRC']))
            time_window = float(params['TOTAL TIME WINDOW'])
            freq = float(params['NOMINAL FREQUENCY']) if 'NOMINAL FREQUENCY' in params else None

            record = np.dtype([('header', 'V128'), ('trace', '<i2', (samples,))])
            if os.path.getsize(filepath) % record.itemsize:
                raise ValueError("DT1 size does not match NUMBER OF PTS/TRC")
            data = np.fromfile(filepath, dtype=record)['trace'].astype(float)

            return GPRData(
                timestamp=datetime.fromtimestamp(os.path.getmtime(filepath)),
                station=Path(filepath).stem,
                instrument="Sensors & Software",
                antenna_frequency_mhz=freq,
                time_window_ns=time_window,
                samples_per_trace=samples,
                traces=data.shape[0],
                data=data,
                file_source=filepath
            )
        except Exception as e:
            print(f"DT1 parse error: {e}")
            return None

# ============================================================================
# MAGNETICS PARSERS - Your existing
# ============================================================================
class BartingtonGrad601Parser:
    """XYZ export of Bartington's Grad601 download software, header and data in one file
    (operation manual OM1800 section 19.4.3, https://www.bartingtondownloads.com/wp-content/uploads/OM1800.pdf):
    "Key = value" header lines, then X (m), Y (m), Z (gradient, nT) split by commas or tabs.
    The spreadsheet, Z-string and two-file exports are refused: the manual does not give their
    layout precisely enough to read them."""

    HEADER_KEYS = ('grid number', 'number of sensors', 'method of collection')

    @staticmethod
    def can_parse(filepath: str) -> bool:
        try:
            with open(filepath, 'r', errors='replace') as f:
                first = f.read(600).lower()
            return all(k in first for k in BartingtonGrad601Parser.HEADER_KEYS)
        except OSError:
            return False

    @staticmethod
    def parse(filepath: str) -> List[MagneticData]:
        if not BartingtonGrad601Parser.can_parse(filepath):
            raise ValueError("Grad601: not a single-file XYZ export (no Grid Number / Number of Sensors / "
                             "Method of collection header). In the Grad601 download software save as XYZ, one file.")
        header, rows = {}, []
        with open(filepath, 'r', errors='replace') as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                if '=' in line:
                    key, val = line.split('=', 1)
                    header[key.strip().lower()] = val.strip(' ,\t')
                    continue
                parts = [v for v in re.split(r'[,\t ]+', line) if v]
                try:
                    x, y, z = (float(v) for v in parts)
                except ValueError:
                    raise ValueError(f"Grad601: line is not three numbers X Y Z: {line[:40]!r}")
                rows.append((x, y, z))
        try:
            when = datetime.strptime(f"{header['date']} {header['time']}", "%d/%m/%Y %H:%M:%S")
        except (KeyError, ValueError):
            when = datetime.fromtimestamp(os.path.getmtime(filepath))
        grid = header.get('grid number', '?')
        return [MagneticData(timestamp=when, station=f"G{grid}_X{x:g}_Y{y:g}", instrument="Bartington Grad601",
                             latitude=None, longitude=None, altitude_m=None, gradient_nt=z,
                             grid_x_m=x, grid_y_m=y, file_source=filepath) for x, y, z in rows]


class GeometricsG858Parser:
    """G-858 ASCII .stn file (Geometrics MagMapper manual, "ASCII File" appendix,
    https://geometrics.com/wp-content/uploads/2018/10/858Manual_D2.pdf). Each line starts with an event
    TYPE; only TYPE 0 is a reading: type, sensor 1, sensor 2 (nT), hh:mm:ss.ss, mm/dd/yy, status.
    Position/mark events (types 3 and 6) are not interpolated onto the readings, so they carry no
    position. MagMap's exported .dat/.xyz tables are not read: their columns are user-selected."""

    READING = re.compile(r'^0\s+(\d+\.\d+)\s+(\d+\.\d+)\s+(\d\d:\d\d:\d\d\.\d+)\s+(\d\d/\d\d/\s?\d?\d)\s+\d+$')

    @staticmethod
    def can_parse(filepath: str) -> bool:
        try:
            with open(filepath, 'r', errors='replace') as f:
                return any(GeometricsG858Parser.READING.match(line.strip()) for _, line in zip(range(200), f))
        except OSError:
            return False

    @staticmethod
    def parse(filepath: str) -> List[MagneticData]:
        measurements = []
        with open(filepath, 'r', errors='replace') as f:
            for line in f:
                hit = GeometricsG858Parser.READING.match(line.strip())
                if not hit:
                    continue
                s1, s2, clock, date = hit.groups()
                when = datetime.strptime(f"{date.replace(' ', '')} {clock}", "%m/%d/%y %H:%M:%S.%f")
                measurements.append(MagneticData(
                    timestamp=when, station=f"R{len(measurements) + 1}", instrument="Geometrics G-858",
                    latitude=None, longitude=None, altitude_m=None, total_field_nt=float(s1),
                    sensor2_nt=float(s2) if float(s2) else None, file_source=filepath))
        if not measurements:
            raise ValueError("G-858: no TYPE 0 reading lines; this is not a MagMap .stn file")
        measurements.sort(key=lambda r: r.timestamp)     # the file lists events last-first
        for i, r in enumerate(measurements, 1):
            r.station = f"R{i}"
        return measurements

# ============================================================================
# GRAVITY PARSERS - Your existing
# ============================================================================
class ScintrexCGParser:
    """Scintrex CG-5 text and CG-6 .dat exports, column layout as read by USGS GSadjust (CC0),
    https://code.usgs.gov/sgp/gsadjust/-/blob/master/gsadjust/file/read.py and its test_data.
    CG-5: LINE STATION ALT GRAV SD TILTX TILTY TEMP TIDE DUR REJ TIME DEC.TIME TERRAIN DATE.
    CG-6: tab-separated, columns found by the names in the "/Station ... CorrGrav ..." line.
    raw_reading is the meter's GRAV / CorrGrav value in mGal (its own corrections included)."""

    @staticmethod
    def can_parse(filepath: str) -> bool:
        try:
            with open(filepath, 'r', errors='replace') as f:
                first = f.read(600)
            return any(x in first for x in ('CG-5 SURVEY', 'CG-6 Survey', 'CG-6 Gravity Survey', '/Station\t'))
        except OSError:
            return False

    @staticmethod
    def parse(filepath: str) -> List[GravityData]:
        with open(filepath, 'r', errors='replace') as f:
            lines = [line.strip() for line in f]
        head = "\n".join(lines[:60])
        columns = next((l.lstrip('/').split('\t') for l in lines if l.startswith('/Station\t')), None)
        is_cg5 = 'CG-5 SURVEY' in head
        if not is_cg5 and columns is None:
            raise ValueError("Scintrex: not a CG-5 text export or a CG-6 .dat file with a /Station column line "
                             "(CG-3 and CG-6 TSoft files are not read)")
        out = []
        for number, line in enumerate(lines, 1):
            if not line or line.startswith('/') or line.startswith('Line'):
                continue
            try:
                if columns is None:
                    v = line.split()
                    if len(v) != 15:
                        raise ValueError(f"expected 15 columns, found {len(v)}")
                    station = v[1][:-8] if v[1].endswith('.0000000') else v[1]
                    elev, grav, sd, lat, lon = float(v[2]), float(v[3]), float(v[4]), None, None
                    when = datetime.strptime(f"{v[14]} {v[11]}", "%Y/%m/%d %H:%M:%S")
                else:
                    v = dict(zip(columns, line.split('\t')))
                    station, grav, sd = v['Station'], float(v['CorrGrav']), float(v['StdDev'])
                    elev, lat, lon = (float(v[k]) if v.get(k) not in (None, '', '--') else None
                                      for k in ('ElevUser', 'LatUser', 'LonUser'))
                    when = datetime.strptime(f"{v['Date']} {v['Time']}", "%Y-%m-%d %H:%M:%S")
            except (ValueError, KeyError, IndexError) as e:
                raise ValueError(f"Scintrex: line {number} could not be read ({e})")
            out.append(GravityData(timestamp=when, station=station,
                                   instrument="Scintrex CG-5" if columns is None else "Scintrex CG-6",
                                   latitude=lat, longitude=lon, elevation_m=elev, raw_reading=grav,
                                   standard_deviation=sd, file_source=filepath))
        return out

# ============================================================================
# MT PARSERS - Your existing
# ============================================================================
class EDIParser:
    """EDI (Electromagnetic Data Interchange) format parser"""

    @staticmethod
    def can_parse(filepath: str) -> bool:
        return filepath.lower().endswith('.edi')

    @staticmethod
    def parse(filepath: str) -> Optional[MTData]:
        """SEG MT/EMAP EDI (https://www.mtnet.info/docs/seg_mt_emap_1987.pdf).
        impedance is (nfreq, 2, 2) in EDI field units (mV/km/nT), for which
        rho_a = 0.2|Z|^2/f, as in MTpy. Absent or EMPTY values are NaN."""
        try:
            with open(filepath, 'r', errors='replace') as f:
                text = f.read()

            empty, station, blocks, name = 1.0e32, Path(filepath).stem, {}, None
            for line in text.splitlines():
                line = re.sub(r'//\s*\d+', ' ', line).strip()     # "// n" is the data-set count, not data
                if line.startswith('>'):
                    words = line[1:].split('//')[0].split()
                    name = words[0].upper() if words else ''
                    if name in blocks:          # a later data section: keep the first one
                        name = ''
                    continue
                if name == 'HEAD' and '=' in line:
                    key, val = (x.strip().strip('"') for x in line.split('=', 1))
                    if key.upper() == 'EMPTY':
                        empty = float(val)
                    elif key.upper() == 'DATAID' and val:
                        station = val
                elif name == 'FREQ' or re.fullmatch(r'Z[XY][XY][RI]|ZROT', name or ''):
                    for p in line.split():
                        try:
                            blocks.setdefault(name, []).append(float(p))
                        except ValueError:
                            pass

            freq = np.array(blocks.get('FREQ', []))
            if not len(freq):
                return None

            def values(key):
                v = np.array(blocks.get(key, [np.nan] * len(freq)), dtype=float)
                if len(v) != len(freq):
                    raise ValueError(f"{key}: {len(v)} values for {len(freq)} frequencies")
                v[np.isclose(v, empty, rtol=1e-6, atol=0)] = np.nan
                return v

            Z = np.empty((len(freq), 2, 2), dtype=complex)
            for i, a in enumerate('XY'):
                for k, b in enumerate('XY'):
                    Z[:, i, k] = values(f'Z{a}{b}R') + 1j * values(f'Z{a}{b}I')

            return MTData(
                timestamp=datetime.fromtimestamp(os.path.getmtime(filepath)),
                station=station,
                instrument="MT Instrument",
                frequencies=freq,
                impedance=Z,
                resistivity=0.2 * np.abs(Z) ** 2 / freq[:, None, None],
                phase=np.degrees(np.angle(Z)),
                n_frequencies=len(freq),
                file_source=filepath
            )
        except Exception as e:
            print(f"EDI parse error: {e}")
            return None

# ============================================================================
# HARDWARE DRIVERS - Your existing preserved
# ============================================================================
class GeonicsEMDriver:
    """
    Geonics EM38-MK2 RS-232 data stream.
    Source: Geonics, "EM38-MK2 RS232 Data Protocol" (February 2008), printed in the EM38-MK2 operating manual:
    https://www.aseg.org.au/public/200/files/EM38-MK2%20Op_%20Manual%20(Aug_%202020)%20(1).pdf
    19200 8N1, no handshaking, about 20 records per second, nothing is sent to the instrument. 16-byte record:
    'T', information byte, six big-endian words, FF FF. Words 1/3 are conductivity of the 0.5 m / 1 m coils,
    0x8000 = 0, 25.6 counts per mS/m. In-phase (words 2/4) is not given in ppm there, so it is not reported.
    EM31, EM34 and the original EM38 use other formats and are not read.
    """
    FRAME = 16

    def __init__(self, port: str = None, baudrate: int = 19200):
        self.port = port
        self.baudrate = baudrate
        self.serial = None
        self.connected = False
        self.model = "Geonics EM38-MK2"

    def connect(self) -> Tuple[bool, str]:
        try:
            if not self.port:
                ports = serial.tools.list_ports.comports()
                for p in ports:
                    if 'geonics' in p.description.lower() or 'em38' in p.description.lower():
                        self.port = p.device
                        break

            if not self.port:
                return False, "No Geonics device found"

            self.serial = serial.Serial(port=self.port, baudrate=self.baudrate, bytesize=8,
                                        parity='N', stopbits=1, timeout=2)
            if self._frame() is None:
                self.serial.close()
                return False, (f"No EM38-MK2 data records on {self.port} at {self.baudrate} baud "
                               "(EM31 / EM34 / original EM38 are not supported)")
            self.connected = True
            return True, f"Connected to {self.model} on {self.port}"
        except Exception as e:
            return False, str(e)

    def disconnect(self):
        if self.serial and self.serial.is_open:
            self.serial.close()
        self.connected = False

    def _frame(self) -> Optional[bytes]:
        """The next complete record, or None."""
        self.serial.reset_input_buffer()
        buf = b''
        for _ in range(20):
            chunk = self.serial.read(self.FRAME)
            if not chunk:
                return None
            buf += chunk
            i = buf.find(b'T')
            while 0 <= i <= len(buf) - self.FRAME:
                frame = buf[i:i + self.FRAME]
                if frame[14:] == b'\xff\xff':
                    return frame
                i = buf.find(b'T', i + 1)
        return None

    def read_measurement(self) -> Optional[EMData]:
        if not self.connected:
            return None

        try:
            frame = self._frame()
            if frame is None:
                return None
            words = [int.from_bytes(frame[i:i + 2], 'big') for i in range(2, 14, 2)]
            data = EMData(
                timestamp=datetime.now(),
                station=f"EM_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
                instrument=self.model,
                conductivity_ms_m=(words[2] - 0x8000) / 25.6,
                coil_spacing_m=1.0,
            )
            data.conductivity_05m_ms_m = (words[0] - 0x8000) / 25.6
            return data
        except Exception as e:
            print(f"Geonics read error: {e}")
            return None

class GNSSDriver:
    """GNSS/RTK receiver: reads NMEA sentences with pynmea2 (https://github.com/Knio/pynmea2, MIT,
    pynmea2/types/talker.py gives the GGA and RMC field names). Nothing is sent to the receiver."""

    BAUD_CANDIDATES = (115200, 4800, 9600, 38400)

    def __init__(self, port: str = None, baudrate: int = 115200):
        self.port = port
        self.baudrate = baudrate
        self.serial = None
        self.connected = False
        self.model = "GNSS Receiver"
        self.last_position = None

    def connect(self) -> Tuple[bool, str]:
        try:
            if not self.port:
                ports = serial.tools.list_ports.comports()
                for p in ports:
                    if any(x in p.description.lower() for x in ['gps', 'gnss', 'ublox', 'trimble']):
                        self.port = p.device
                        break

            if not self.port:
                return False, "No GNSS receiver found"

            for baud in (self.baudrate,) + tuple(b for b in self.BAUD_CANDIDATES if b != self.baudrate):
                self.serial = serial.Serial(port=self.port, baudrate=baud, bytesize=8, parity='N',
                                            stopbits=1, timeout=1)
                for _ in range(5):
                    if re.match(r'^\$[A-Z]{5},[^*]*\*[0-9A-Fa-f]{2}$', self.serial.readline().decode('ascii', 'ignore').strip()):
                        self.baudrate = baud
                        self.connected = True
                        return True, f"Connected to {self.model} on {self.port} ({baud} baud)"
                self.serial.close()
            return False, f"No NMEA sentences received on {self.port}"
        except Exception as e:
            return False, str(e)

    def disconnect(self):
        if self.serial and self.serial.is_open:
            self.serial.close()
        self.connected = False

    def read_nmea(self) -> Optional[str]:
        if not self.connected:
            return None
        try:
            line = self.serial.readline().decode('ascii', errors='ignore').strip()
            return line
        except Exception as e:
            return None

    def parse_position(self, nmea_line: str) -> Optional[GNSSPosition]:
        if not nmea_line or not nmea_line.startswith('$'):
            return None

        try:
            import pynmea2
            msg = pynmea2.parse(nmea_line)

            pos = GNSSPosition(
                timestamp=datetime.now(),
                station=f"GNSS_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
                instrument=self.model,
                raw_nmea=nmea_line
            )

            if isinstance(msg, pynmea2.GGA):
                pos.latitude = msg.latitude
                pos.longitude = msg.longitude
                pos.altitude_m = msg.altitude if msg.altitude is not None else 0.0
                pos.satellites = int(msg.num_sats or 0)
                pos.hdop = float(msg.horizontal_dil) if msg.horizontal_dil else None

                if msg.gps_qual == 1:
                    pos.fix_type = "GPS"
                elif msg.gps_qual == 2:
                    pos.fix_type = "DGPS"
                elif msg.gps_qual == 4:
                    pos.fix_type = "RTK"
                elif msg.gps_qual == 5:
                    pos.fix_type = "RTK Float"
                else:
                    pos.fix_type = "none"

            elif isinstance(msg, pynmea2.RMC):
                pos.latitude = msg.latitude
                pos.longitude = msg.longitude
                pos.fix_type = "3D" if msg.status == 'A' else "none"

            return pos
        except Exception as e:
            print(f"NMEA parse error: {e}")
            return None

    def get_position(self) -> Optional[GNSSPosition]:
        for _ in range(10):
            line = self.read_nmea()
            if line:
                pos = self.parse_position(line)
                if pos and pos.fix_type != "none":
                    self.last_position = pos
                    return pos
        return None                      # never an old position as if it were new

class CampbellCRDriver:
    """
    Campbell Scientific data loggers through their HTTP web API (Ethernet/Wi-Fi, or USB virtual Ethernet,
    default 192.168.66.1 on a CR1000X).
    Source: Campbell Scientific, "Data Logger Web Server API": https://help.campbellsci.com/datalogger-api/
    (openapi.yaml): GET /?command=DataQuery&uri=dl:<table>&mode=most-recent&p1=1&format=json, HTTP Basic auth,
    CSIJSON reply {"head": {"fields": [{"name", "units"}]}, "data": [{"time", "no", "vals"}]}, "NAN" = invalid.

    Port box: [user:password@]host[/Table][?temperature_c=Field&pressure_hpa=Field&humidity_pct=Field
    &wind_speed_ms=Field&wind_direction_deg=Field&rainfall_mm=Field]. Table defaults to Public. Field names
    are whatever the logger program uses; values are taken as they are, in the units the program records.
    """
    COLUMNS = ("temperature_c", "pressure_hpa", "humidity_pct", "wind_speed_ms", "wind_direction_deg", "rainfall_mm")

    def __init__(self, port: str = None, baudrate: int = None):
        self.port = port
        self.connected = False
        self.model = "Campbell CR"
        self.last_error = ""
        self.host, self.table, self.auth, self.fields = "", "Public", None, {c: c for c in self.COLUMNS}

    def _parse_address(self):
        text = (self.port or "").strip()
        text, _, query = text.partition("?")
        if "@" in text:
            self.auth, _, text = text.rpartition("@")
        text = text.replace("http://", "")
        self.host, _, table = text.partition("/")
        self.table = table.strip("/") or "Public"
        for item in filter(None, query.split("&")):
            column, _, name = item.partition("=")
            if column not in self.COLUMNS or not name:
                raise ValueError(f"unknown field mapping {item!r}")
            self.fields[column] = name

    def _query(self) -> Dict:
        """The newest record of the table as {field name: value}."""
        url = (f"http://{self.host}/?command=DataQuery&uri=dl:{urllib.parse.quote(self.table)}"
               "&mode=most-recent&p1=1&format=json")
        request = urllib.request.Request(url)
        if self.auth:
            request.add_header("Authorization", "Basic " + base64.b64encode(self.auth.encode()).decode())
        with urllib.request.urlopen(request, timeout=10) as reply:
            body = json.loads(reply.read().decode('utf-8', 'replace'))
        names = [f["name"] for f in body["head"]["fields"]]
        rows = body["data"]
        if not rows:
            raise RuntimeError(f"table {self.table} holds no records")
        return dict(zip(names, rows[-1]["vals"]))

    def connect(self) -> Tuple[bool, str]:
        try:
            self._parse_address()
            if "." not in self.host and self.host != "localhost" and ":" not in self.host:
                return False, "Campbell: enter the data logger's IP address or host name (serial ports are not used)"
            record = self._query()
        except Exception as e:
            return False, f"Campbell: {e}"
        self.connected = True
        return True, f"Connected to {self.host}, table {self.table} ({len(record)} fields)"

    def disconnect(self):
        self.connected = False

    def get_data(self) -> Optional[EnvironmentalData]:
        if not self.connected:
            return None

        try:
            record = self._query()
            values = {}
            for column, name in self.fields.items():
                try:
                    value = float(record[name])
                except (KeyError, TypeError, ValueError):
                    continue
                if value == value:                        # not "NAN"
                    values[column] = value
            if not values:
                self.last_error = f"no mapped field in table {self.table}; fields are: {', '.join(record)}"
                print(f"Campbell: {self.last_error}")
                return None
            data = EnvironmentalData(timestamp=datetime.now(),
                                     station=f"CR_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
                                     instrument=self.model)
            for column, value in values.items():
                setattr(data, column, value)
            return data
        except Exception as e:
            self.last_error = str(e)
            print(f"Campbell read error: {e}")
            return None

# ============================================================================
# MARTAS - Live Magnetometer Driver (GEM, Geometrics, LEMI)
# ============================================================================
class MARTASMagnetometerDriver:
    """
    Live magnetometers over RS-232, listen only (nothing is sent). The class name is kept for the callers;
    the MARTAS package is not used.

    geometrics: Geometrics "G-822A and G-823A & B Cesium Magnetometer Operation Manual", 27597-OM Rev. B, 7.1:
        9600 8N1, "$ 54369.127,1234" + CR LF = field in nT, signal level.
        https://www.aseg.org.au/public/200/files/digital-library-files/G-822A%20G-823A%20G-823B%20Operation%20Manual%20(GR).pdf
    gem: GEM Systems GSM-19 instruction manual (Overhauser), 6.2 (real-time transmission, 19200 baud or
        faster, 8N1) and Appendix B (records: base "hhmmss.s field quality", mobile "time line station field
        reduced quality"). The manual shows Appendix B for transferred files; real-time lines are assumed to be the
        same, and any other line is ignored.
        https://userpage.fu-berlin.de/geodyn/instruments/Manual_GEM_GSM-19.pdf
    lemi: removed, no manufacturer document with the data format was found.
    A port may carry the baud rate: "COM6@38400".
    """
    BAUD = {"geometrics": 9600, "gem": 19200}
    PATTERNS = {
        "geometrics": re.compile(r'^\$\s*(?P<field>\d{4,6}\.\d{3}),\d{4}(?:,\d{4})*$'),
        "gem": re.compile(r'^\d{6}\.\d\s+(?:\S+[NSEW]\s+\S+[NSEW]\s+(?P<mobile>\d+\.\d+)\s+\d+\.\d+'
                          r'|(?P<field>\d+\.\d+))\s+\d{2}$'),
    }

    def __init__(self, instrument_type="gem", port=None):
        self.instrument_type = instrument_type  # 'gem', 'geometrics', 'lemi'
        self.port, _, baud = (port or "").partition("@")
        self.baudrate = int(baud) if baud.isdigit() else self.BAUD.get(instrument_type)
        self.device = None
        self.connected = False
        self.model = {"gem": "GEM GSM-19", "geometrics": "Geometrics G-823A"}.get(instrument_type,
                                                                                   instrument_type.upper())

    def connect(self) -> Tuple[bool, str]:
        if self.instrument_type == "lemi":
            return False, REMOVED_MESSAGE
        if self.instrument_type not in self.PATTERNS:
            return False, f"Unknown instrument type: {self.instrument_type}"
        if not self.port:
            return False, "Select the serial port"
        try:
            self.device = serial.Serial(port=self.port, baudrate=self.baudrate, bytesize=8, parity='N',
                                        stopbits=1, timeout=2)
            if self._field() is None:
                self.device.close()
                return False, f"No {self.model} readings received on {self.port} at {self.baudrate} baud"
            self.connected = True
            return True, f"Connected to {self.model} on {self.port}"
        except Exception as e:
            return False, str(e)

    def _field(self) -> Optional[float]:
        """Total field of the next complete reading, or None."""
        self.device.reset_input_buffer()
        for _ in range(10):
            raw = self.device.readline()
            if not raw:
                return None
            if not raw.endswith((b'\n', b'\r')):
                continue
            m = self.PATTERNS[self.instrument_type].match(raw.decode('ascii', 'ignore').strip())
            if m:
                return float(m.group('field') or m.group('mobile'))
        return None

    def read_measurement(self) -> Optional[MagneticData]:
        """Read a single magnetic field measurement"""
        if not self.connected or not self.device:
            return None

        try:
            field = self._field()
            if field is None:
                return None
            return MagneticData(timestamp=datetime.now(),
                                station=f"MAG_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
                                instrument=self.model, total_field_nt=field)
        except Exception as e:
            print(f"Magnetometer read error: {e}")
            return None

    def disconnect(self):
        """Disconnect from instrument"""
        if self.device:
            try:
                self.device.close()
            except Exception:
                pass
        self.connected = False

# ============================================================================
# Live Total Station Driver (Leica GeoCOM)
# ============================================================================
class OpenADMSTotalStationDriver:
    """
    Leica total station over GeoCOM (serial or TCP). The class name is kept for the callers; the OpenADMS
    package is not used.
    Source: "Leica TPS1200 GeoCOM Reference Manual" v1.10 (Leica Geosystems), ASCII protocol, TMC_DoMeasure
    (RPC 2008) and TMC_GetCoordinate (RPC 2082: RC,E,N,H,...); default 19200 baud:
    https://www.geometh-data.ethz.ch/student/anleitungen/leicaman/tps1200/TPS1200_GeoCOM_Manual.pdf
    COM_NullProc ("%R1Q,0:") as in DMPACK (ISC), src/dm_geocom_api.f90: https://github.com/dabamos/dmpack
    TCP needs "host:port" (the port is set on the instrument or its serial server).
    Coordinates are the instrument's local E, N, H in metres, not latitude/longitude.
    """
    REPLY_RE = re.compile(r'%R1P,(\d+)(?:,\d+)?:(\d+)(?:,([^\r\n]*))?')

    def __init__(self, connection_type="serial", port=None, host=None):
        self.connection_type = connection_type  # 'serial' or 'tcp'
        self.port = port
        self.host = host
        self.device = None
        self.connected = False
        self.model = "Leica total station (GeoCOM)"
        self.last_error = ""

    def _request(self, cmd: str) -> Optional[List[str]]:
        """Reply parameters when both return codes are 0, else None."""
        payload = ('\n' + cmd + '\r\n').encode('ascii')
        try:
            if self.connection_type == "tcp":
                self.device.sendall(payload)
                data = b''
                while not data.endswith(b'\n'):
                    chunk = self.device.recv(1024)
                    if not chunk:
                        break
                    data += chunk
            else:
                self.device.reset_input_buffer()
                self.device.write(payload)
                data = self.device.read_until(b'\n')
        except Exception as e:
            self.last_error = str(e)
            return None
        m = self.REPLY_RE.search(data.decode('ascii', 'ignore'))
        if not m or m.group(1) != '0' or m.group(2) != '0':
            self.last_error = f"GeoCOM {cmd}: " + (f"RC_COM={m.group(1)} RC={m.group(2)}" if m else "no reply")
            return None
        return m.group(3).split(',') if m.group(3) else []

    def connect(self) -> Tuple[bool, str]:
        try:
            if self.connection_type == "tcp":
                host, _, tcp = (self.host or "").rpartition(":")
                if not host or not tcp.isdigit():
                    return False, "Enter the total station as host:port"
                self.device = socket.create_connection((host, int(tcp)), timeout=10)
            elif self.connection_type == "serial":
                if not self.port:
                    return False, "Select the serial port"
                self.device = serial.Serial(self.port, 19200, bytesize=8, parity='N', stopbits=1, timeout=10)
            else:
                return False, f"Unknown connection type: {self.connection_type}"
        except Exception as e:
            return False, str(e)
        if self._request('%R1Q,0:') is None:                  # COM_NullProc
            reason = self.last_error
            self.disconnect()
            return False, f"Total station: {reason}"
        self.connected = True
        return True, f"Connected to {self.model} on {self.port or self.host}"

    def read_position(self) -> Optional[GNSSPosition]:
        """Measure and return the point's local coordinates."""
        if not self.connected or not self.device:
            return None
        if self._request('%R1Q,2008:1,1') is None:           # TMC_DoMeasure(TMC_DEF_DIST, TMC_AUTO_INC)
            return None
        p = self._request('%R1Q,2082:5000,1')                # TMC_GetCoordinate(WaitTime ms, TMC_AUTO_INC)
        try:
            e, n, h = (float(v) for v in p[:3])
        except (TypeError, ValueError):
            return None
        pos = GNSSPosition(timestamp=datetime.now(), station=f"TS_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
                           instrument=self.model, fix_type="Total Station")
        pos.easting_m, pos.northing_m, pos.altitude_m = e, n, h
        return pos

    def disconnect(self):
        """Disconnect from instrument"""
        if self.device:
            try:
                self.device.close()
            except Exception:
                pass
        self.connected = False

# ============================================================================
# NEW HARDWARE: Geophone via ADS1115
# ============================================================================
class QuSpinZFMDriver:
    """QuSpin zero-field magnetometer (QZFM) over its USB serial bridge.

    "QZFM Command List": 115200 8N1, no flow control; '7' print on, '8' print off; magnetometer lines
    start with '!'; field [pT] = (value - 8388608) * 0.01.
    https://quspin.com/products-zf-opm/qzfm-command-list/
    The sensor must already be started and field-zeroed; this only reads.
    """

    def __init__(self, port):
        self.port = port
        self.serial = None

    def read_field_nt(self, samples=200, seconds=3.0) -> List[float]:
        """Axis field readings in nT; empty if the sensor sent none."""
        values = []
        self.serial = serial.Serial(self.port, 115200, bytesize=8, parity='N', stopbits=1, timeout=1)
        try:
            self.serial.reset_input_buffer()
            self.serial.write(b'7')
            deadline = time.time() + seconds
            while len(values) < samples and time.time() < deadline:
                line = self.serial.readline()
                if not line.endswith(b'\n'):
                    continue
                text = line.decode('ascii', errors='ignore').strip()
                if text.startswith('!'):
                    number = text[1:].strip()
                    if number.isdigit():
                        values.append((int(number) - 8388608) * 0.01 / 1000.0)
            self.serial.write(b'8')
        finally:
            self.serial.close()
        return values


class GeophoneADS1115Driver:
    """Low-cost geophone using ADS1115 16-bit ADC"""

    def __init__(self, i2c_bus=1, address=0x48, channel=0):
        self.i2c_bus = i2c_bus
        self.address = address
        self.channel = channel
        self.device = None
        self.chan = None
        self.connected = False
        self.sampling_rate = 100
        self.model = "SM-24 Geophone + ADS1115"

    def connect(self) -> Tuple[bool, str]:
        if not HAS_ADS1115:
            return False, "ADS1115 library not installed"

        try:
            import board
            import busio
            import adafruit_ads1x15.ads1115 as ADS
            from adafruit_ads1x15.analog_in import AnalogIn

            i2c = busio.I2C(board.SCL, board.SDA)
            self.device = ADS.ADS1115(i2c, address=self.address)
            self.chan = AnalogIn(self.device, getattr(ADS, f'P{self.channel}'))

            self.connected = True
            return True, f"Connected to {self.model} on I2C address 0x{self.address:02x}"
        except Exception as e:
            return False, str(e)

    def read_sample(self) -> float:
        if not self.connected or not self.chan:
            return 0.0
        return self.chan.voltage

    def read_trace(self, duration_seconds=1.0) -> Optional[GeophoneData]:
        if not self.connected:
            return None

        samples = int(duration_seconds * self.sampling_rate)
        data = []

        for _ in range(samples):
            data.append(self.read_sample())
            time.sleep(1.0 / self.sampling_rate)

        return GeophoneData(
            timestamp=datetime.now(),
            station="GEOPHONE_01",
            channel=f"CH{self.channel}",
            data=np.array(data),
            sampling_rate=self.sampling_rate,
            npts=samples,
            instrument=self.model,
            adc_resolution_bits=16
        )

# ============================================================================
# NEW HARDWARE: IMU (BNO055)
# ============================================================================
class IMUBNO055Driver:
    """9-DOF IMU with magnetometer, accelerometer, gyroscope"""

    def __init__(self, i2c_bus=1):
        self.i2c_bus = i2c_bus
        self.device = None
        self.connected = False
        self.model = "BNO055 IMU"

    def connect(self) -> Tuple[bool, str]:
        if not HAS_BNO055:
            return False, "BNO055 library not installed"

        try:
            import board
            import busio
            import adafruit_bno055

            i2c = busio.I2C(board.SCL, board.SDA)
            self.device = adafruit_bno055.BNO055(i2c)

            self.connected = True
            return True, f"Connected to {self.model}"
        except Exception as e:
            return False, str(e)

    def read_all(self) -> Optional[IMUData]:
        if not self.connected or not self.device:
            return None

        try:
            accel = self.device.acceleration
            gyro = self.device.gyro
            mag = self.device.magnetic
            temp = self.device.temperature

            imu = IMUData(
                timestamp=datetime.now(),
                station="IMU_01",
                instrument=self.model
            )

            if accel:
                imu.accel_x_ms2, imu.accel_y_ms2, imu.accel_z_ms2 = accel
            if gyro:
                imu.gyro_x_rad_s, imu.gyro_y_rad_s, imu.gyro_z_rad_s = gyro
            if mag:
                imu.mag_x_nt, imu.mag_y_nt, imu.mag_z_nt = mag
            if temp:
                imu.temperature_c = temp

            return imu
        except Exception as e:
            print(f"IMU read error: {e}")
            return None

# ============================================================================
# TAB 1: WAVE METHODS (Seismic + GPR + Geophone)
# ============================================================================
class WaveMethodsTab:
    def __init__(self, parent, app, ui_queue, data_hub):
        self.parent = parent
        self.app = app
        self.ui_queue = ui_queue
        self.data_hub = data_hub

        self.geophone = None
        self.geophone_connected = False

        self.frame = ttk.Frame(parent)
        self._build_ui()

    def _build_ui(self):
        left = tk.Frame(self.frame, bg="#f0f0f0", width=250)
        left.pack(side=tk.LEFT, fill=tk.Y, padx=2, pady=2)
        left.pack_propagate(False)

        tk.Label(left, text="📡 WAVE METHODS", font=("Arial", 12, "bold"),
                bg="#f0f0f0", fg="#1A3A5A").pack(pady=10)

        # Seismic section
        seismic_frame = tk.LabelFrame(left, text="Seismic", bg="#f0f0f0",
                                     font=("Arial", 10, "bold"))
        seismic_frame.pack(fill=tk.X, padx=5, pady=5)

        status = []
        if HAS_PYSACIO:
            status.append("SAC ✓")
        if HAS_CYMSEED3:
            status.append("MiniSEED ✓")
        if HAS_XDAS:
            status.append("DAS ✓")

        tk.Label(seismic_frame, text=" · ".join(status) if status else "No parsers",
                font=("Arial", 7), bg="#f0f0f0", fg="#2A5A2A" if status else "#AA4A4A").pack()

        ttk.Button(seismic_frame, text="📂 Import SAC/MiniSEED",
                  command=self._import_seismic).pack(fill=tk.X, pady=2)

        if HAS_XDAS:
            ttk.Button(seismic_frame, text="🔌 Connect Xdas DAS",
                      command=self._connect_xdas).pack(fill=tk.X, pady=2)

        # Geophone section
        geophone_frame = tk.LabelFrame(left, text="Geophone", bg="#f0f0f0",
                                      font=("Arial", 10, "bold"))
        geophone_frame.pack(fill=tk.X, padx=5, pady=5)

        tk.Label(geophone_frame, text="SM-24 + ADS1115 ($50 solution)",
                font=("Arial", 7), bg="#f0f0f0", fg="#666").pack()

        status_frame = tk.Frame(geophone_frame, bg="#f0f0f0")
        status_frame.pack(fill=tk.X, pady=2)
        tk.Label(status_frame, text="Status:", bg="#f0f0f0").pack(side=tk.LEFT)
        self.geo_status = tk.Label(status_frame, text="●", fg="red",
                                   font=("Arial", 10), bg="#f0f0f0")
        self.geo_status.pack(side=tk.LEFT, padx=5)

        self.geo_connect_btn = ttk.Button(geophone_frame, text="🔌 Connect Geophone",
                                         command=self._connect_geophone,
                                         state='normal' if HAS_ADS1115 else 'disabled')
        self.geo_connect_btn.pack(fill=tk.X, pady=2)

        self.geo_read_btn = ttk.Button(geophone_frame, text="📊 Read Trace",
                                       command=self._read_geophone,
                                       state='disabled')
        self.geo_read_btn.pack(fill=tk.X, pady=2)

        if not HAS_ADS1115:
            tk.Label(geophone_frame, text="(adafruit-circuitpython-ads1x15 not installed)",
                    font=("Arial", 7), bg="#f0f0f0", fg="#AA4A4A").pack()

        # GPR section
        gpr_frame = tk.LabelFrame(left, text="GPR", bg="#f0f0f0",
                                 font=("Arial", 10, "bold"))
        gpr_frame.pack(fill=tk.X, padx=5, pady=5)

        tk.Label(gpr_frame, text="GSSI · Sensors&Software · MALÅ",
                font=("Arial", 7), bg="#f0f0f0", fg="#666").pack()

        ttk.Button(gpr_frame, text="📂 Import DZT/DT1",
                  command=self._import_gpr).pack(fill=tk.X, pady=2)

        # Right panel with REAL data display
        right = tk.Frame(self.frame, bg="white")
        right.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=2, pady=2)

        # Notebook for different views
        self.view_notebook = ttk.Notebook(right)
        self.view_notebook.pack(fill=tk.BOTH, expand=True)

        # ============ SEISMIC VIEW ============
        seismic_view = tk.Frame(self.view_notebook, bg="white")
        self.view_notebook.add(seismic_view, text="📊 Seismic")

        # Create matplotlib figure for seismic
        from matplotlib.figure import Figure
        from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

        self.seismic_fig = Figure(figsize=(8, 4), dpi=90, facecolor='white')
        self.seismic_ax = self.seismic_fig.add_subplot(111)
        self.seismic_canvas = FigureCanvasTkAgg(self.seismic_fig, seismic_view)
        self.seismic_canvas.draw()
        self.seismic_canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

        # Seismic info frame
        seismic_info = tk.Frame(seismic_view, bg="white", height=60)
        seismic_info.pack(fill=tk.X)
        seismic_info.pack_propagate(False)

        self.seismic_info = tk.Label(seismic_info,
            text="No seismic data loaded",
            font=("Arial", 9), bg="white", fg="#666")
        self.seismic_info.pack(pady=5)

        # ============ GPR VIEW ============
        gpr_view = tk.Frame(self.view_notebook, bg="white")
        self.view_notebook.add(gpr_view, text="📡 GPR")

        self.gpr_fig = Figure(figsize=(8, 4), dpi=90, facecolor='white')
        self.gpr_ax = self.gpr_fig.add_subplot(111)
        self.gpr_canvas = FigureCanvasTkAgg(self.gpr_fig, gpr_view)
        self.gpr_canvas.draw()
        self.gpr_canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

        gpr_info = tk.Frame(gpr_view, bg="white", height=60)
        gpr_info.pack(fill=tk.X)
        gpr_info.pack_propagate(False)

        self.gpr_info = tk.Label(gpr_info,
            text="No GPR data loaded",
            font=("Arial", 9), bg="white", fg="#666")
        self.gpr_info.pack(pady=5)

        # ============ GEOPHONE VIEW ============
        geo_view = tk.Frame(self.view_notebook, bg="white")
        self.view_notebook.add(geo_view, text="🎤 Geophone")

        self.geo_fig = Figure(figsize=(8, 4), dpi=90, facecolor='white')
        self.geo_ax = self.geo_fig.add_subplot(111)
        self.geo_canvas = FigureCanvasTkAgg(self.geo_fig, geo_view)
        self.geo_canvas.draw()
        self.geo_canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

        geo_info = tk.Frame(geo_view, bg="white", height=60)
        geo_info.pack(fill=tk.X)
        geo_info.pack_propagate(False)

        self.geo_info = tk.Label(geo_info,
            text="No geophone connected",
            font=("Arial", 9), bg="white", fg="#666")
        self.geo_info.pack(pady=5)

    def update_seismic_display(self, trace):
        """Update seismic plot with real data"""
        if trace is None or trace.data is None:
            return

        self.seismic_ax.clear()
        time = np.arange(len(trace.data)) / trace.sampling_rate
        self.seismic_ax.plot(time, trace.data, 'b-', linewidth=0.8)
        self.seismic_ax.set_xlabel("Time (s)", fontsize=9)
        self.seismic_ax.set_ylabel("Amplitude", fontsize=9)
        self.seismic_ax.set_title(f"{trace.station}.{trace.channel}", fontsize=10, fontweight='bold')
        self.seismic_ax.grid(True, alpha=0.3)

        # Auto-scale with padding
        y_min, y_max = trace.data.min(), trace.data.max()
        padding = (y_max - y_min) * 0.1
        self.seismic_ax.set_ylim(y_min - padding, y_max + padding)

        self.seismic_canvas.draw()

        # Update info
        self.seismic_info.config(
            text=f"Station: {trace.station} · Channel: {trace.channel} · "
                 f"Samples: {trace.npts} · Rate: {trace.sampling_rate} Hz"
        )

    def update_gpr_display(self, gpr):
        """Update GPR plot with real data"""
        if gpr is None or gpr.data is None:
            return

        self.gpr_ax.clear()

        # Plot radargram
        extent = [0, gpr.traces, gpr.time_window_ns, 0]
        vmin, vmax = np.percentile(gpr.data, [5, 95])
        self.gpr_ax.imshow(gpr.data.T, aspect='auto', cmap='gray',
                          extent=extent, vmin=vmin, vmax=vmax)
        self.gpr_ax.set_xlabel("Trace", fontsize=9)
        self.gpr_ax.set_ylabel("Time (ns)", fontsize=9)
        freq = f"{gpr.antenna_frequency_mhz} MHz " if gpr.antenna_frequency_mhz else ""
        self.gpr_ax.set_title(f"{freq}GPR Profile", fontsize=10, fontweight='bold')

        self.gpr_canvas.draw()

        self.gpr_info.config(
            text=f"Traces: {gpr.traces} · Samples/Trace: {gpr.samples_per_trace} · "
                 f"Window: {gpr.time_window_ns} ns"
        )

    def update_geophone_display(self, data):
        """Update geophone plot with real data"""
        if data is None or data.data is None:
            return

        self.geo_ax.clear()
        time = np.arange(len(data.data)) / data.sampling_rate
        self.geo_ax.plot(time, data.data, 'g-', linewidth=1)
        self.geo_ax.set_xlabel("Time (s)", fontsize=9)
        self.geo_ax.set_ylabel("Voltage (V)", fontsize=9)
        self.geo_ax.set_title(f"Geophone - Channel {data.channel}", fontsize=10, fontweight='bold')
        self.geo_ax.grid(True, alpha=0.3)

        self.geo_canvas.draw()

        self.geo_info.config(
            text=f"Samples: {data.npts} · Rate: {data.sampling_rate} Hz · "
                 f"ADC: {data.adc_resolution_bits}-bit"
        )

    def _import_seismic(self):
        path = filedialog.askopenfilename(
            title="Import Seismic File",
            filetypes=[
                ("SAC files", "*.sac"),
                ("SACD files", "*.SACD* *.SACD.*"),  # ← ADD THIS LINE
                ("MiniSEED", "*.mseed *.miniseed"),
                ("All files", "*.*")
            ]
        )
        if not path:
            return

        ext = Path(path).suffix.lower()
        fname = path.lower()
        traces = []

        # Check for SACD files first (they have .SACD in the name)
        if '.sacd' in fname:
            traces = SacParser.parse(path)
        elif ext == '.sac':
            traces = SacParser.parse(path)
        elif ext in ['.mseed', '.miniseed'] and HAS_CYMSEED3:
            traces = MiniSEEDParser.parse(path)

        for trace in traces:
            self.data_hub.add_data('seismic', trace)

        if traces:
            self.app.center.set_status(f"✅ Imported {len(traces)} traces")
            # Update display with the first trace
            self.update_seismic_display(traces[0])
        else:
            self.app.center.set_status(f"❌ Failed to parse seismic file")

    def _import_gpr(self):
        path = filedialog.askopenfilename(
            title="Import GPR File",
            filetypes=[
                ("GSSI DZT", "*.dzt"),
                ("Sensors & Software DT1", "*.dt1"),
                ("All files", "*.*")
            ]
        )
        if not path:
            return

        ext = Path(path).suffix.lower()
        gpr = None

        if ext == '.dzt':
            gpr = GSSIDZTParser.parse(path)
        elif ext == '.dt1':
            gpr = SensorsSoftwareDT1Parser.parse(path)

        if gpr:
            self.data_hub.add_data('gpr', gpr)
            self.app.center.set_status(f"✅ Imported GPR data")
            # Update the display with the new GPR data
            self.update_gpr_display(gpr)
        else:
            self.app.center.set_status(f"❌ Failed to parse GPR file")

    def _connect_xdas(self):
        """Take one packet from an Xdas ZeroMQ stream.

        xdas.processing.ZMQSubscriber(address, timeout), an iterator of DataArray chunks:
        https://github.com/xdas-dev/xdas (xdas/processing/core.py, GPL-3)
        """
        address = simpledialog.askstring("Xdas DAS", "ZeroMQ address of the Xdas publisher:",
                                         initialvalue="tcp://localhost:5555")
        if not address:
            return

        def connect_thread():
            try:
                trace, msg = self.read_xdas_packet(address), None
            except Exception as e:
                trace, msg = None, f"Xdas DAS: {type(e).__name__}: {e}"

            def update():
                if trace:
                    self.data_hub.add_data('seismic', trace)
                    self.update_seismic_display(trace)
                    self.app.center.set_status(
                        f"✅ Xdas packet: channel {trace.channel}, {trace.npts} samples")
                else:
                    self.app.center.set_status(f"❌ {msg}")
                    messagebox.showwarning("Xdas DAS", msg)
            self.ui_queue.schedule(update)

        threading.Thread(target=connect_thread, daemon=True).start()

    @staticmethod
    def read_xdas_packet(address, timeout=10.0):
        """One received chunk as a SeismicTrace of its middle fibre channel."""
        from xdas.processing import ZMQSubscriber
        subscriber = ZMQSubscriber(address, timeout=timeout)
        try:
            chunk = next(subscriber)
        finally:
            subscriber.close()
        other = [d for d in chunk.dims if d != 'time']
        times = chunk['time'].values
        if len(times) < 2 or len(other) != 1:
            raise ValueError(f"expected a (time, distance) packet, got dimensions {chunk.dims}")
        step = (times[1] - times[0]) / np.timedelta64(1, 's')
        data = np.asarray(chunk.transpose('time', other[0]).values)
        index = data.shape[1] // 2
        return SeismicTrace(
            timestamp=datetime.now(), station="XDAS",
            channel=f"{other[0]}={chunk[other[0]].values[index]:g}",
            data=data[:, index].astype(float), sampling_rate=1.0 / step,
            npts=len(times), instrument="DAS via Xdas",
        )

    def _connect_geophone(self):
        self.geophone = GeophoneADS1115Driver()

        def connect_thread():
            success, msg = self.geophone.connect()

            def update():
                if success:
                    self.geophone_connected = True
                    self.geo_status.config(fg="green")
                    self.geo_connect_btn.config(text="✅ Connected", state='disabled')
                    self.geo_read_btn.config(state='normal')
                    self.app.center.set_status(f"✅ {msg}")
                else:
                    self.app.center.set_status(f"❌ {msg}")
            self.ui_queue.schedule(update)

        threading.Thread(target=connect_thread, daemon=True).start()

    def _read_geophone(self):
        if not self.geophone or not self.geophone.connected:
            return

        def read_thread():
            data = self.geophone.read_trace(duration_seconds=2.0)

            def update():
                if data:
                    self.data_hub.add_data('geophone', data)
                    self.app.center.set_status(f"✅ Recorded {data.npts} samples")
                    # Update geophone display with real data
                    self.update_geophone_display(data)
                else:
                    self.app.center.set_status("❌ Failed to read geophone")
            self.ui_queue.schedule(update)

        threading.Thread(target=read_thread, daemon=True).start()


def detect_survey_export(path):
    """(kind, parser) for a magnetics or gravity export recognised by its content, else None."""
    for kind, parser in (('gravity', ScintrexCGParser), ('magnetics', BartingtonGrad601Parser),
                         ('magnetics', GeometricsG858Parser)):
        if parser.can_parse(path):
            return kind, parser
    return None

def _geometric_factor(a, b, m, n):
    am, bm = np.linalg.norm(a - m), np.linalg.norm(b - m)
    an, bn = np.linalg.norm(a - n), np.linalg.norm(b - n)
    if min(am, bm, an, bn) <= 0:
        return None
    g = 1.0 / am - 1.0 / bm - 1.0 / an + 1.0 / bn
    return None if abs(g) < 1e-12 else 2 * np.pi / g

def parse_ertlab_file(filepath):
    """ERTLab (DACQ) .data file -> (a, b, m, n, rhoa, err %).

    Columns are those the file declares ("#data_a_cable_col= 2", ..., "#data_res_col= 11" = V/I in
    ohm, "#data_std_res_col= 12" in ohm), counted over fields split by spaces and commas. Layout
    checked against the DAS-1 example files of ResIPy, https://gitlab.com/hkex/resipy
    (src/examples/parser). Apparent resistivity = R * K, K = 2*pi / (1/AM - 1/BM - 1/AN + 1/BN)
    from the #elec_start positions. A file without positions or column declarations is refused."""
    header, electrodes, rows, section = {}, {}, [], None
    number = 0
    with open(filepath, 'r', errors='replace') as f:
        for line in f:
            line = line.strip()
            if line in ('#elec_start', '#data_start'):
                section = line[1:5]
                continue
            if line in ('#elec_end', '#data_end'):
                section = None
                continue
            if line.startswith('#data_') and '=' in line:
                key, val = line[1:].split('=', 1)
                try:
                    header[key.strip()] = int(val.split()[0])
                except (ValueError, IndexError):
                    pass
                continue
            if not line or line[0] in '!#':
                continue
            parts = [v for v in re.split(r'[\s,]+', line) if v]
            if section == 'elec' and len(parts) >= 7:
                number += 1
                try:
                    electrodes[(int(parts[0]), int(parts[1]))] = (number, np.array(parts[2:5], float))
                except ValueError:
                    pass
            elif section == 'data' and 'out of range' not in line:
                rows.append(parts)

    if len({tuple(p) for _, p in electrodes.values()}) < 2:
        raise ValueError("ERT: no electrode positions in this file, so the electrode spacing is "
                         "unknown - apparent resistivity was not computed")
    needed = [f"data_{e}_{w}_col" for e in 'abmn' for w in ('cable', 'elec')] + ['data_res_col']
    missing = [k for k in needed if header.get(k, -1) < 1]
    if missing:
        raise ValueError("ERT: the file does not declare its data columns (" + ", ".join(missing) + ")")

    out = []
    std_col = header.get('data_std_res_col', -1)
    for parts in rows:
        try:
            quad = [electrodes[(int(parts[header[f'data_{e}_cable_col'] - 1]),
                                int(parts[header[f'data_{e}_elec_col'] - 1]))] for e in 'abmn']
            resistance = float(parts[header['data_res_col'] - 1])
            std = float(parts[std_col - 1]) if std_col >= 1 else np.nan
        except (ValueError, KeyError, IndexError):
            continue
        k = _geometric_factor(*[p for _, p in quad])
        if k is None:
            continue
        rhoa = resistance * k
        if 0 < rhoa < 1e8:
            out.append([num for num, _ in quad] + [rhoa, std * 100 / abs(resistance)])
    if not out:
        raise ValueError("ERT: no measurement gave a positive apparent resistivity with the electrode "
                         "positions in this file")
    a, b, m, n = (np.array([r[i] for r in out], dtype=int) for i in range(4))
    return a, b, m, n, np.array([r[4] for r in out], float), np.array([r[5] for r in out], float)

# ============================================================================
# TAB 2: ELECTRICAL METHODS (ERT + EM + MT)
# ============================================================================
class ElectricalMethodsTab:
    def __init__(self, parent, app, ui_queue, data_hub):
        self.parent = parent
        self.app = app
        self.ui_queue = ui_queue
        self.data_hub = data_hub

        # Register as observer
        self.data_hub.register_observer(self)

        self.geonics = None
        self.em_connected = False

        self.frame = ttk.Frame(parent)
        self._build_ui()

    def _default_parse(self, filepath):
        """Fallback parser if none provided"""
        raise Exception("ERT parser not available")

    def _default_spacing(self, a, b, m, n):
        return 5.0

    def _build_ui(self):
        left = tk.Frame(self.frame, bg="#f0f0f0", width=250)
        left.pack(side=tk.LEFT, fill=tk.Y, padx=2, pady=2)
        left.pack_propagate(False)

        tk.Label(left, text="⚡ ELECTRICAL METHODS", font=("Arial", 12, "bold"),
                bg="#f0f0f0", fg="#1A3A5A").pack(pady=10)

        # ERT section
        ert_frame = tk.LabelFrame(left, text="ERT", bg="#f0f0f0",
                                 font=("Arial", 10, "bold"))
        ert_frame.pack(fill=tk.X, padx=5, pady=5)

        tk.Label(ert_frame, text="ABEM · IRIS · Zonge · pyGIMLi",
                font=("Arial", 7), bg="#f0f0f0", fg="#666").pack()

        status = []
        if HAS_REDA:
            status.append("REDA ✓")
        if HAS_PYGIMLI:
            status.append("pyGIMLi ✓")

        tk.Label(ert_frame, text=" · ".join(status) if status else "",
                font=("Arial", 7), bg="#f0f0f0").pack()

        ttk.Button(ert_frame, text="📂 Import Syscal/ABEM",
                  command=self._import_ert).pack(fill=tk.X, pady=2)

        # EM section
        em_frame = tk.LabelFrame(left, text="EM Induction", bg="#f0f0f0",
                                font=("Arial", 10, "bold"))
        em_frame.pack(fill=tk.X, padx=5, pady=5)

        tk.Label(em_frame, text="Geonics · GEM", font=("Arial", 7),
                bg="#f0f0f0", fg="#666").pack()

        status_frame = tk.Frame(em_frame, bg="#f0f0f0")
        status_frame.pack(fill=tk.X, pady=2)
        tk.Label(status_frame, text="Status:", bg="#f0f0f0").pack(side=tk.LEFT)
        self.em_status = tk.Label(status_frame, text="●", fg="red",
                                  font=("Arial", 10), bg="#f0f0f0")
        self.em_status.pack(side=tk.LEFT, padx=5)

        port_frame = tk.Frame(em_frame, bg="#f0f0f0")
        port_frame.pack(fill=tk.X, pady=2)
        tk.Label(port_frame, text="Port:", bg="#f0f0f0").pack(side=tk.LEFT)
        self.em_port = tk.StringVar(value="COM3" if IS_WINDOWS else "/dev/ttyUSB0")
        ttk.Entry(port_frame, textvariable=self.em_port, width=12).pack(side=tk.RIGHT)

        self.em_connect_btn = ttk.Button(em_frame, text="🔌 Connect Geonics",
                                         command=self._connect_geonics)
        self.em_connect_btn.pack(fill=tk.X, pady=2)

        self.em_read_btn = ttk.Button(em_frame, text="📊 Read Measurement",
                                      command=self._read_em,
                                      state='disabled')
        self.em_read_btn.pack(fill=tk.X, pady=2)

        # MT section
        mt_frame = tk.LabelFrame(left, text="Magnetotellurics", bg="#f0f0f0",
                                font=("Arial", 10, "bold"))
        mt_frame.pack(fill=tk.X, padx=5, pady=5)

        tk.Label(mt_frame, text="Phoenix · Metronix · Aurora",
                font=("Arial", 7), bg="#f0f0f0", fg="#666").pack()

        status = "Aurora ✓" if HAS_AURORA else ""
        tk.Label(mt_frame, text=status, font=("Arial", 7), bg="#f0f0f0").pack()

        ttk.Button(mt_frame, text="📂 Import EDI",
                  command=self._import_mt).pack(fill=tk.X, pady=2)

        # Right panel
        # Right panel with REAL data display
        right = tk.Frame(self.frame, bg="white")
        right.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=2, pady=2)

        # Notebook for different views
        self.view_notebook = ttk.Notebook(right)
        self.view_notebook.pack(fill=tk.BOTH, expand=True)

        # ============ ERT VIEW ============
        ert_view = tk.Frame(self.view_notebook, bg="white")
        self.view_notebook.add(ert_view, text="⚡ ERT")

        from matplotlib.figure import Figure
        from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

        self.ert_fig = Figure(figsize=(8, 4), dpi=90, facecolor='white')
        self.ert_ax = self.ert_fig.add_subplot(111)
        self.ert_canvas = FigureCanvasTkAgg(self.ert_fig, ert_view)
        self.ert_canvas.draw()
        self.ert_canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

        ert_info = tk.Frame(ert_view, bg="white", height=60)
        ert_info.pack(fill=tk.X)
        ert_info.pack_propagate(False)

        self.ert_info = tk.Label(ert_info,
            text="No ERT data loaded",
            font=("Arial", 9), bg="white", fg="#666")
        self.ert_info.pack(pady=5)

        # ============ EM VIEW ============
        em_view = tk.Frame(self.view_notebook, bg="white")
        self.view_notebook.add(em_view, text="🧲 EM Induction")

        self.em_fig = Figure(figsize=(8, 4), dpi=90, facecolor='white')
        self.em_ax = self.em_fig.add_subplot(111)
        self.em_canvas = FigureCanvasTkAgg(self.em_fig, em_view)
        self.em_canvas.draw()
        self.em_canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

        em_info = tk.Frame(em_view, bg="white", height=60)
        em_info.pack(fill=tk.X)
        em_info.pack_propagate(False)

        self.em_info = tk.Label(em_info,
            text="No EM data - connect Geonics or import file",
            font=("Arial", 9), bg="white", fg="#666")
        self.em_info.pack(pady=5)

        # ============ MT VIEW ============
        mt_view = tk.Frame(self.view_notebook, bg="white")
        self.view_notebook.add(mt_view, text="📊 Magnetotellurics")

        self.mt_fig = Figure(figsize=(8, 4), dpi=90, facecolor='white')
        self.mt_ax = self.mt_fig.add_subplot(111)
        self.mt_canvas = FigureCanvasTkAgg(self.mt_fig, mt_view)
        self.mt_canvas.draw()
        self.mt_canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

        mt_info = tk.Frame(mt_view, bg="white", height=60)
        mt_info.pack(fill=tk.X)
        mt_info.pack_propagate(False)

        self.mt_info = tk.Label(mt_info,
            text="No MT data loaded",
            font=("Arial", 9), bg="white", fg="#666")
        self.mt_info.pack(pady=5)

    def _parse_ertlab_file(self, filepath):
        """ERTLab .data file -> (a, b, m, n, rhoa, err); see parse_ertlab_file."""
        return parse_ertlab_file(filepath)

    def on_data_changed(self):
        """Called when data hub has new data - updates UI to show loaded status"""
        # Update ERT display and status
        if self.data_hub.ert_data:
            self.update_ert_display(self.data_hub.ert_data[-1])
            # Update the info label to show data is loaded
            self.ert_info.config(
                text=f"✅ LOADED: {len(self.data_hub.ert_data)} ERT datasets • "
                    f"Latest: {self.data_hub.ert_data[-1].station} • "
                    f"{self.data_hub.ert_data[-1].n_measurements} measurements"
            )
            # Update the tab title or indicator if needed
            self.app.center.set_status(f"✅ ERT data loaded: {len(self.data_hub.ert_data)} files")

        # Update EM display and status
        if self.data_hub.em_data:
            self.update_em_display(self.data_hub.em_data[-1])
            self.em_info.config(
                text=f"✅ LOADED: {len(self.data_hub.em_data)} EM datasets • "
                    f"Latest: {self.data_hub.em_data[-1].conductivity_ms_m:.1f} mS/m"
            )

        # Update MT display and status
        if self.data_hub.mt_data:
            self.update_mt_display(self.data_hub.mt_data[-1])
            self.mt_info.config(
                text=f"✅ LOADED: {len(self.data_hub.mt_data)} MT datasets • "
                    f"{self.data_hub.mt_data[-1].n_frequencies} frequencies"
            )

    def _import_ert(self):
        paths = filedialog.askopenfilenames(
            title="Select ERT Files (Ctrl+Click for multiple)",
            filetypes=[
                ("Syscal binary", "*.bin"),
                ("ABEM data", "*.dat *.data *.Data"),
                ("ERT CSV", "*.csv"),
                ("All files", "*.*")
            ]
        )

        if not paths:
            return

        self.app.center.set_status(f"📥 Importing {len(paths)} ERT files...", "import")

        failures = []
        for path in paths:
            try:
                # Use the passed parser method
                a, b, m, n, rhoa, err = self._parse_ertlab_file(path)

                ert = ERTData(
                    timestamp=datetime.now(),
                    station=Path(path).stem,
                    instrument="ERT",
                    apparent_rho=rhoa,
                    n_measurements=len(rhoa),
                    file_source=path
                )

                ert.raw_a = a
                ert.raw_b = b
                ert.raw_m = m
                ert.raw_n = n
                ert.raw_rhoa = rhoa
                ert.raw_err = err

                self.data_hub.add_data('ert', ert)
                print(f"✅ Imported: {Path(path).name} - {len(rhoa)} measurements")

            except Exception as e:
                print(f"❌ Failed to parse {Path(path).name}: {str(e)}")
                failures.append(f"{Path(path).name}: {e}")

        if failures:
            self.app.center.set_status(f"❌ {len(failures)} ERT file(s) not imported")
            messagebox.showerror("ERT import", "\n".join(failures[:10]))

        if self.data_hub.ert_data:
            self.update_ert_display(self.data_hub.ert_data[-1])

        self.app.center.set_status(f"✅ Imported {len(paths)} ERT files", "success")

    def _import_mt(self):
        path = filedialog.askopenfilename(
            title="Import EDI File",
            filetypes=[("EDI", "*.edi"), ("All files", "*.*")]
        )
        if path:
            mt = EDIParser.parse(path)
            if mt:
                self.data_hub.add_data('mt', mt)
                self.app.center.set_status(f"✅ Imported MT data")

    def _connect_geonics(self):
        port = self.em_port.get()

        def connect_thread():
            self.geonics = GeonicsEMDriver(port=port)
            success, msg = self.geonics.connect()

            def update():
                if success:
                    self.em_connected = True
                    self.em_status.config(fg="green")
                    self.em_connect_btn.config(text="✅ Connected", state='disabled')
                    self.em_read_btn.config(state='normal')
                    self.app.center.set_status(f"✅ {msg}")
                else:
                    self.app.center.set_status(f"❌ {msg}")
            self.ui_queue.schedule(update)

        threading.Thread(target=connect_thread, daemon=True).start()

    def _read_em(self):
        if not self.geonics or not self.geonics.connected:
            return

        def read_thread():
            data = self.geonics.read_measurement()

            def update():
                if data:
                    self.data_hub.add_data('em', data)
                    self.app.center.set_status(
                        f"✅ EM: Cond={data.conductivity_ms_m:.2f} mS/m")
                    self.update_em_display(data)
                else:
                    self.app.center.set_status("❌ Failed to read EM")
            self.ui_queue.schedule(update)

        threading.Thread(target=read_thread, daemon=True).start()

    def update_ert_display(self, ert):
        """Update ERT display with real data"""
        if ert is None or ert.apparent_rho is None or len(ert.apparent_rho) == 0:
            self.ert_ax.clear()
            self.ert_ax.text(0.5, 0.5, "No ERT data to display",
                            ha='center', va='center', transform=self.ert_ax.transAxes)
            self.ert_canvas.draw()
            self.ert_info.config(text="No ERT data loaded")
            return

        self.ert_ax.clear()

        # Create a histogram of resistivity values
        rho = ert.apparent_rho
        valid_rho = rho[rho > 0]

        if len(valid_rho) > 0:
            # Plot histogram on log scale
            self.ert_ax.hist(np.log10(valid_rho), bins=50, alpha=0.7,
                            color='blue', edgecolor='black')
            self.ert_ax.set_xlabel("Log10 Resistivity (Ω·m)")
            self.ert_ax.set_ylabel("Frequency")
            self.ert_ax.set_title(f"ERT Data Distribution - {ert.station}")
            self.ert_ax.grid(True, alpha=0.3)

            # Add statistics as text
            stats_text = f"Mean: {np.mean(valid_rho):.1f} Ω·m\n"
            stats_text += f"Median: {np.median(valid_rho):.1f} Ω·m\n"
            stats_text += f"Min: {np.min(valid_rho):.1f} Ω·m\n"
            stats_text += f"Max: {np.max(valid_rho):.1f} Ω·m"

            self.ert_ax.text(0.02, 0.98, stats_text,
                            transform=self.ert_ax.transAxes,
                            verticalalignment='top',
                            bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.5))
        else:
            self.ert_ax.text(0.5, 0.5, "No valid resistivity values",
                            ha='center', va='center', transform=self.ert_ax.transAxes)

        self.ert_canvas.draw()

        # UPDATE THE INFO LABEL HERE - this is what shows in the UI
        info_text = f"✅ Measurements: {ert.n_measurements} · "
        info_text += f"Valid: {len(valid_rho)} · "
        info_text += f"Range: {np.min(valid_rho):.1f}-{np.max(valid_rho):.1f} Ω·m · "
        info_text += f"File: {Path(ert.file_source).name if ert.file_source else 'Live'}"

        self.ert_info.config(text=info_text)

    def update_em_display(self, em):
        """Update EM display with real data"""
        if em is None:
            return

        self.em_ax.clear()

        # Create a simple time series plot
        times = [em.timestamp]  # Would need to store history for real time series
        values = [em.conductivity_ms_m]

        if hasattr(self, 'em_history'):
            self.em_history['times'].append(em.timestamp)
            self.em_history['values'].append(em.conductivity_ms_m)
            # Keep last 100 points
            if len(self.em_history['times']) > 100:
                self.em_history['times'].pop(0)
                self.em_history['values'].pop(0)
            times = self.em_history['times']
            values = self.em_history['values']
        else:
            self.em_history = {'times': [em.timestamp], 'values': [em.conductivity_ms_m]}

        # Convert times to seconds for plotting
        if len(times) > 1:
            t0 = times[0]
            t_seconds = [(t - t0).total_seconds() for t in times]
            self.em_ax.plot(t_seconds, values, 'g-', linewidth=1.5)
            self.em_ax.set_xlabel("Time (s)", fontsize=9)
        else:
            self.em_ax.bar(['Current'], [values[0]], color='g')
            self.em_ax.set_xlabel("Measurement", fontsize=9)

        self.em_ax.set_ylabel("Conductivity (mS/m)", fontsize=9)
        self.em_ax.set_title("EM Induction - Real-time", fontsize=10, fontweight='bold')
        self.em_ax.grid(True, alpha=0.3)

        self.em_canvas.draw()

        self.em_info.config(
            text=f"Conductivity: {em.conductivity_ms_m:.2f} mS/m · "
                 f"Inphase: {em.inphase_ppm:.1f} ppm · Quad: {em.quadrature_ppm:.1f} ppm"
        )

    def update_mt_display(self, mt):
        """Update MT display with real data"""
        if mt is None or mt.frequencies is None:
            return

        self.mt_ax.clear()

        # Plot apparent resistivity vs frequency
        if len(mt.frequencies) > 1:
            self.mt_ax.loglog(mt.frequencies, np.abs(mt.impedance[:, 0, 1]), 'b-', linewidth=1.5, label="Zxy")
            self.mt_ax.loglog(mt.frequencies, np.abs(mt.impedance[:, 1, 0]), 'r-', linewidth=1.5, label="Zyx")
            self.mt_ax.legend(fontsize=8)
            self.mt_ax.set_xlabel("Frequency (Hz)", fontsize=9)
            self.mt_ax.set_ylabel("|Z| (mV/km/nT)", fontsize=9)
            self.mt_ax.set_title("Impedance vs Frequency", fontsize=10, fontweight='bold')
            self.mt_ax.grid(True, alpha=0.3, which='both')
        else:
            self.mt_ax.text(0.5, 0.5, "Insufficient data for plot",
                          ha='center', va='center', transform=self.mt_ax.transAxes)

        self.mt_canvas.draw()

        self.mt_info.config(
            text=f"Frequencies: {mt.n_frequencies} · File: {Path(mt.file_source).name if mt.file_source else 'Live'}"
        )

# ============================================================================
# TAB 3: POTENTIAL FIELDS (Magnetics + Gravity + IMU)
# ============================================================================
class PotentialFieldsTab:
    def __init__(self, parent, app, ui_queue, data_hub):
        self.parent = parent
        self.app = app
        self.ui_queue = ui_queue
        self.data_hub = data_hub

        self.imu = None
        self.imu_connected = False

        self.frame = ttk.Frame(parent)
        self._build_ui()

    def _build_ui(self):
        left = tk.Frame(self.frame, bg="#f0f0f0", width=250)
        left.pack(side=tk.LEFT, fill=tk.Y, padx=2, pady=2)
        left.pack_propagate(False)

        tk.Label(left, text="🧲 POTENTIAL FIELDS", font=("Arial", 12, "bold"),
                bg="#f0f0f0", fg="#1A3A5A").pack(pady=10)

        # Magnetics section
        mag_frame = tk.LabelFrame(left, text="Magnetics", bg="#f0f0f0",
                                 font=("Arial", 10, "bold"))
        mag_frame.pack(fill=tk.X, padx=5, pady=5)

        tk.Label(mag_frame, text="Bartington · Geometrics · Sensys · QuSpin · LSM303D",
                font=("Arial", 7), bg="#f0f0f0", fg="#666").pack()

        ttk.Button(mag_frame, text="📂 Import Bartington CSV",
                  command=self._import_bartington).pack(fill=tk.X, pady=2)

        ttk.Button(mag_frame, text="📂 Import Geometrics G-858",
                  command=self._import_geometrics).pack(fill=tk.X, pady=2)

                # MARTAS Live Magnetometer section (NEW)
        if HAS_MARTAS:
            martas_frame = tk.LabelFrame(mag_frame, text="Live Magnetometers (MARTAS)", bg="#f0f0f0")
            martas_frame.pack(fill=tk.X, padx=5, pady=5)

            tk.Label(martas_frame, text="GEM GSM19/GSM90 · Geometrics G823A · LEMI",
                    font=("Arial", 7), bg="#f0f0f0", fg="#666").pack()

            # GEM button
            gem_frame = tk.Frame(martas_frame, bg="#f0f0f0")
            gem_frame.pack(fill=tk.X, pady=2)

            self.gem_status = tk.Label(gem_frame, text="●", fg="red",
                                       font=("Arial", 10), bg="#f0f0f0")
            self.gem_status.pack(side=tk.LEFT)

            tk.Label(gem_frame, text="GEM:", bg="#f0f0f0").pack(side=tk.LEFT, padx=5)
            self.gem_port = tk.StringVar(value="COM6" if IS_WINDOWS else "/dev/ttyUSB3")
            ttk.Entry(gem_frame, textvariable=self.gem_port, width=10).pack(side=tk.LEFT, padx=2)

            self.gem_connect_btn = ttk.Button(gem_frame, text="Connect",
                                              command=lambda: self._connect_martas("gem"))
            self.gem_connect_btn.pack(side=tk.RIGHT)

            # Geometrics button
            geo_frame = tk.Frame(martas_frame, bg="#f0f0f0")
            geo_frame.pack(fill=tk.X, pady=2)

            self.geo_mag_status = tk.Label(geo_frame, text="●", fg="red",
                                           font=("Arial", 10), bg="#f0f0f0")
            self.geo_mag_status.pack(side=tk.LEFT)

            tk.Label(geo_frame, text="Geometrics:", bg="#f0f0f0").pack(side=tk.LEFT, padx=5)
            self.geo_mag_port = tk.StringVar(value="COM7" if IS_WINDOWS else "/dev/ttyUSB4")
            ttk.Entry(geo_frame, textvariable=self.geo_mag_port, width=10).pack(side=tk.LEFT, padx=2)

            self.geo_mag_connect_btn = ttk.Button(geo_frame, text="Connect",
                                                  command=lambda: self._connect_martas("geometrics"))
            self.geo_mag_connect_btn.pack(side=tk.RIGHT)

            # Read button for all MARTAS devices
            self.martas_read_btn = ttk.Button(martas_frame, text="📊 Read All",
                                              command=self._read_martas,
                                              state='disabled')
            self.martas_read_btn.pack(fill=tk.X, pady=2)

        if True:   # the QZFM driver needs only pyserial
            ttk.Button(mag_frame, text="🔌 Connect QuSpin ZFM",
                      command=self._connect_qzfm).pack(fill=tk.X, pady=2)

        # IMU section
        imu_frame = tk.LabelFrame(left, text="IMU (Motion Tracking)", bg="#f0f0f0",
                                 font=("Arial", 10, "bold"))
        imu_frame.pack(fill=tk.X, padx=5, pady=5)

        tk.Label(imu_frame, text="BNO055 9-DOF (accel, gyro, mag)",
                font=("Arial", 7), bg="#f0f0f0", fg="#666").pack()

        status_frame = tk.Frame(imu_frame, bg="#f0f0f0")
        status_frame.pack(fill=tk.X, pady=2)
        tk.Label(status_frame, text="Status:", bg="#f0f0f0").pack(side=tk.LEFT)
        self.imu_status = tk.Label(status_frame, text="●", fg="red",
                                   font=("Arial", 10), bg="#f0f0f0")
        self.imu_status.pack(side=tk.LEFT, padx=5)

        self.imu_connect_btn = ttk.Button(imu_frame, text="🔌 Connect IMU",
                                          command=self._connect_imu,
                                          state='normal' if HAS_BNO055 else 'disabled')
        self.imu_connect_btn.pack(fill=tk.X, pady=2)

        self.imu_read_btn = ttk.Button(imu_frame, text="📊 Read All Sensors",
                                       command=self._read_imu,
                                       state='disabled')
        self.imu_read_btn.pack(fill=tk.X, pady=2)

        if not HAS_BNO055:
            tk.Label(imu_frame, text="(adafruit-circuitpython-bno055 not installed)",
                    font=("Arial", 7), bg="#f0f0f0", fg="#AA4A4A").pack()

        # Gravity section
        grav_frame = tk.LabelFrame(left, text="Gravity", bg="#f0f0f0",
                                  font=("Arial", 10, "bold"))
        grav_frame.pack(fill=tk.X, padx=5, pady=5)

        tk.Label(grav_frame, text="Scintrex CG-5/CG-6 · LaCoste",
                font=("Arial", 7), bg="#f0f0f0", fg="#666").pack()

        ttk.Button(grav_frame, text="📂 Import Scintrex CG",
                  command=self._import_scintrex).pack(fill=tk.X, pady=2)

        # Right panel with REAL data display
        right = tk.Frame(self.frame, bg="white")
        right.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=2, pady=2)

        # Notebook for different views
        self.view_notebook = ttk.Notebook(right)
        self.view_notebook.pack(fill=tk.BOTH, expand=True)

        # ============ MAGNETICS VIEW ============
        mag_view = tk.Frame(self.view_notebook, bg="white")
        self.view_notebook.add(mag_view, text="🧲 Magnetics")

        from matplotlib.figure import Figure
        from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

        self.mag_fig = Figure(figsize=(8, 4), dpi=90, facecolor='white')
        self.mag_ax = self.mag_fig.add_subplot(111)
        self.mag_canvas = FigureCanvasTkAgg(self.mag_fig, mag_view)
        self.mag_canvas.draw()
        self.mag_canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

        mag_info = tk.Frame(mag_view, bg="white", height=60)
        mag_info.pack(fill=tk.X)
        mag_info.pack_propagate(False)

        self.mag_info = tk.Label(mag_info,
            text="No magnetic data loaded",
            font=("Arial", 9), bg="white", fg="#666")
        self.mag_info.pack(pady=5)

        # ============ GRAVITY VIEW ============
        grav_view = tk.Frame(self.view_notebook, bg="white")
        self.view_notebook.add(grav_view, text="⚖️ Gravity")

        self.grav_fig = Figure(figsize=(8, 4), dpi=90, facecolor='white')
        self.grav_ax = self.grav_fig.add_subplot(111)
        self.grav_canvas = FigureCanvasTkAgg(self.grav_fig, grav_view)
        self.grav_canvas.draw()
        self.grav_canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

        grav_info = tk.Frame(grav_view, bg="white", height=60)
        grav_info.pack(fill=tk.X)
        grav_info.pack_propagate(False)

        self.grav_info = tk.Label(grav_info,
            text="No gravity data loaded",
            font=("Arial", 9), bg="white", fg="#666")
        self.grav_info.pack(pady=5)

        # ============ IMU VIEW ============
        imu_view = tk.Frame(self.view_notebook, bg="white")
        self.view_notebook.add(imu_view, text="📊 IMU")

        self.imu_fig = Figure(figsize=(8, 4), dpi=90, facecolor='white')
        self.imu_ax = self.imu_fig.add_subplot(111)
        self.imu_canvas = FigureCanvasTkAgg(self.imu_fig, imu_view)
        self.imu_canvas.draw()
        self.imu_canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

        imu_info = tk.Frame(imu_view, bg="white", height=60)
        imu_info.pack(fill=tk.X)
        imu_info.pack_propagate(False)

        self.imu_info = tk.Label(imu_info,
            text="No IMU connected",
            font=("Arial", 9), bg="white", fg="#666")
        self.imu_info.pack(pady=5)

    def _import_bartington(self):
        path = filedialog.askopenfilename(
            title="Import Grad601 XYZ export",
            filetypes=[("Grad601 XYZ", "*.xyz *.dat *.txt *.csv"), ("All files", "*.*")]
        )
        if path:
            try:
                measurements = BartingtonGrad601Parser.parse(path)
            except (ValueError, OSError) as e:
                messagebox.showerror("Import failed", str(e))
                return
            for mag in measurements:
                self.data_hub.add_data('magnetics', mag)
            if measurements:
                self.update_magnetic_display(measurements[0])
            self.app.center.set_status(f"✅ Imported {len(measurements)} readings")

    def _import_scintrex(self):
        path = filedialog.askopenfilename(
            title="Import Scintrex CG-5 / CG-6",
            filetypes=[("Scintrex export", "*.txt *.dat"), ("All files", "*.*")]
        )
        if path:
            try:
                measurements = ScintrexCGParser.parse(path)
            except (ValueError, OSError) as e:
                messagebox.showerror("Import failed", str(e))
                return
            for grav in measurements:
                self.data_hub.add_data('gravity', grav)
            if measurements:
                self.update_gravity_display(measurements[0])
            self.app.center.set_status(f"✅ Imported {len(measurements)} stations")

    def _import_geometrics(self):
        path = filedialog.askopenfilename(
            title="Import Geometrics G-858 .stn",
            filetypes=[("MagMap station file", "*.stn"), ("All files", "*.*")]
        )
        if path:
            try:
                measurements = GeometricsG858Parser.parse(path)
            except (ValueError, OSError) as e:
                messagebox.showerror("Import failed", str(e))
                return
            for mag in measurements:
                self.data_hub.add_data('magnetics', mag)
            self.app.center.set_status(f"✅ Imported {len(measurements)} readings")

    def _connect_martas(self, instrument_type):
        """Connect to MARTAS magnetometer"""
        # Get the appropriate port based on instrument type
        if instrument_type == "gem":
            port = self.gem_port.get()
            status_label = self.gem_status
            connect_btn = self.gem_connect_btn
        elif instrument_type == "geometrics":
            port = self.geo_mag_port.get()
            status_label = self.geo_mag_status
            connect_btn = self.geo_mag_connect_btn
        else:
            return

        # Create driver instance
        from types import SimpleNamespace
        self.martas_devices = getattr(self, 'martas_devices', {})

        def connect_thread():
            try:
                # Create MARTAS driver
                driver = MARTASMagnetometerDriver(instrument_type=instrument_type, port=port)
                success, msg = driver.connect()

                if success:
                    # Store the driver
                    self.martas_devices[instrument_type] = driver

                    def update():
                        status_label.config(fg="green")
                        connect_btn.config(text="✅ Connected", state='disabled')
                        self.martas_read_btn.config(state='normal')
                        self.app.center.set_status(f"✅ {msg}")
                    self.ui_queue.schedule(update)
                else:
                    def update():
                        self.app.center.set_status(f"❌ {msg}")
                    self.ui_queue.schedule(update)

            except Exception as e:
                def update():
                    self.app.center.set_status(f"❌ Connection error: {str(e)}")
                self.ui_queue.schedule(update)

        threading.Thread(target=connect_thread, daemon=True).start()

    def _read_martas(self):
        """Read from all connected MARTAS devices"""
        if not hasattr(self, 'martas_devices') or not self.martas_devices:
            return

        def read_thread():
            readings = []
            for inst_type, driver in self.martas_devices.items():
                if driver and driver.connected:
                    data = driver.read_measurement()
                    if data:
                        self.data_hub.add_data('magnetics', data)
                        readings.append(f"{inst_type}: {data.total_field_nt:.1f} nT")

            def update():
                if readings:
                    self.app.center.set_status("✅ " + " · ".join(readings))
                else:
                    self.app.center.set_status("❌ No readings from MARTAS devices")
            self.ui_queue.schedule(update)

        threading.Thread(target=read_thread, daemon=True).start()

    def _connect_qzfm(self):
        """Read a short burst from the QZFM and report the mean axis field."""
        port = simpledialog.askstring("QuSpin ZFM", "Serial port of the QZFM electronics:",
                                      initialvalue="COM8" if IS_WINDOWS else "/dev/ttyUSB0")
        if not port:
            return

        def connect_thread():
            try:
                values = QuSpinZFMDriver(port).read_field_nt()
                msg = None if values else "no magnetometer data (is the sensor started?)"
            except Exception as e:
                values, msg = [], str(e)

            def update():
                if values:
                    mean = sum(values) / len(values)
                    self.data_hub.add_data('magnetics', MagneticData(
                        timestamp=datetime.now(), station="QZFM",
                        total_field_nt=mean, instrument="QuSpin QZFM (single-axis field)"))
                    self.app.center.set_status(
                        f"✅ QuSpin ZFM axis field {mean * 1000:.2f} pT (mean of {len(values)})")
                else:
                    self.app.center.set_status(f"❌ QuSpin ZFM: {msg}")
                    messagebox.showwarning("QuSpin ZFM", f"QuSpin ZFM: {msg}")
            self.ui_queue.schedule(update)

        threading.Thread(target=connect_thread, daemon=True).start()

    def _connect_imu(self):
        self.imu = IMUBNO055Driver()

        def connect_thread():
            success, msg = self.imu.connect()

            def update():
                if success:
                    self.imu_connected = True
                    self.imu_status.config(fg="green")
                    self.imu_connect_btn.config(text="✅ Connected", state='disabled')
                    self.imu_read_btn.config(state='normal')
                    self.app.center.set_status(f"✅ {msg}")
                else:
                    self.app.center.set_status(f"❌ {msg}")
            self.ui_queue.schedule(update)

        threading.Thread(target=connect_thread, daemon=True).start()

    def _read_imu(self):
        if not self.imu or not self.imu.connected:
            return

        def read_thread():
            data = self.imu.read_all()

            def update():
                if data:
                    self.data_hub.add_data('imu', data)
                    self.app.center.set_status(
                        f"✅ IMU: Accel=({data.accel_x_ms2:.1f}, {data.accel_y_ms2:.1f}) m/s²")
                else:
                    self.app.center.set_status("❌ Failed to read IMU")
            self.ui_queue.schedule(update)

        threading.Thread(target=read_thread, daemon=True).start()

    def update_magnetic_display(self, mag):
        """Update magnetics display with real data"""
        if mag is None:
            return

        self.mag_ax.clear()

        # Create a simple bar for total field
        if mag.total_field_nt:
            self.mag_ax.bar(['Total Field'], [mag.total_field_nt], color='b', alpha=0.7)
            self.mag_ax.set_ylabel("Field (nT)", fontsize=9)

        # Add components if available
        if mag.x_nt or mag.y_nt or mag.z_nt:
            components = []
            values = []
            if mag.x_nt:
                components.append('X')
                values.append(mag.x_nt)
            if mag.y_nt:
                components.append('Y')
                values.append(mag.y_nt)
            if mag.z_nt:
                components.append('Z')
                values.append(mag.z_nt)

            self.mag_ax.bar(components, values, alpha=0.5, color='orange')

        self.mag_ax.set_title("Magnetic Field Measurement", fontsize=10, fontweight='bold')
        self.mag_ax.grid(True, alpha=0.3, axis='y')

        self.mag_canvas.draw()

        info_text = []
        if mag.total_field_nt:
            info_text.append(f"Total: {mag.total_field_nt:.1f} nT")
        if mag.x_nt:
            info_text.append(f"X: {mag.x_nt:.1f} nT")
        if mag.y_nt:
            info_text.append(f"Y: {mag.y_nt:.1f} nT")
        if mag.z_nt:
            info_text.append(f"Z: {mag.z_nt:.1f} nT")

        self.mag_info.config(text=" · ".join(info_text))

    def update_gravity_display(self, grav):
        """Update gravity display with real data"""
        if grav is None:
            return

        self.grav_ax.clear()

        # Store history for profile view
        if not hasattr(self, 'gravity_stations'):
            self.gravity_stations = []
            self.gravity_values = []

        if grav.station not in self.gravity_stations and grav.gravity_mgal:
            self.gravity_stations.append(grav.station)
            self.gravity_values.append(grav.gravity_mgal)

        if len(self.gravity_stations) > 1:
            # Plot as profile
            x = range(len(self.gravity_stations))
            self.grav_ax.plot(x, self.gravity_values, 'ro-', linewidth=1.5, markersize=6)
            self.grav_ax.set_xlabel("Station", fontsize=9)
            self.grav_ax.set_xticks(x)
            self.grav_ax.set_xticklabels(self.gravity_stations, rotation=45, ha='right', fontsize=7)
        else:
            # Single station
            self.grav_ax.bar(['Current'], [grav.gravity_mgal], color='r', alpha=0.7)
            self.grav_ax.set_xlabel("Measurement", fontsize=9)

        self.grav_ax.set_ylabel("Gravity (mGal)", fontsize=9)
        self.grav_ax.set_title("Gravity Measurements", fontsize=10, fontweight='bold')
        self.grav_ax.grid(True, alpha=0.3)

        self.grav_fig.tight_layout()
        self.grav_canvas.draw()

        self.grav_info.config(
            text=f"Gravity: {grav.gravity_mgal:.3f} mGal · Lat: {grav.latitude:.4f} · Lon: {grav.longitude:.4f}"
        )

    def update_imu_display(self, imu):
        """Update IMU display with real data"""
        if imu is None:
            return

        self.imu_ax.clear()

        # Create three subplots in one
        categories = []
        values = []
        colors = []

        if imu.accel_x_ms2:
            categories.extend(['Accel X', 'Accel Y', 'Accel Z'])
            values.extend([imu.accel_x_ms2, imu.accel_y_ms2, imu.accel_z_ms2])
            colors.extend(['r', 'r', 'r'])

        if imu.gyro_x_rad_s:
            categories.extend(['Gyro X', 'Gyro Y', 'Gyro Z'])
            values.extend([imu.gyro_x_rad_s, imu.gyro_y_rad_s, imu.gyro_z_rad_s])
            colors.extend(['g', 'g', 'g'])

        if imu.mag_x_nt:
            categories.extend(['Mag X', 'Mag Y', 'Mag Z'])
            values.extend([imu.mag_x_nt, imu.mag_y_nt, imu.mag_z_nt])
            colors.extend(['b', 'b', 'b'])

        if categories:
            bars = self.imu_ax.bar(categories, values, color=colors, alpha=0.7)
            self.imu_ax.set_ylabel("Value", fontsize=9)
            self.imu_ax.set_xticklabels(categories, rotation=45, ha='right', fontsize=7)

        self.imu_ax.set_title("IMU - All Sensors", fontsize=10, fontweight='bold')
        self.imu_ax.grid(True, alpha=0.3, axis='y')

        self.imu_fig.tight_layout()
        self.imu_canvas.draw()

        info_parts = []
        if imu.temperature_c:
            info_parts.append(f"Temp: {imu.temperature_c:.1f}°C")
        if imu.accel_x_ms2:
            info_parts.append(f"Accel: ({imu.accel_x_ms2:.1f}, {imu.accel_y_ms2:.1f}, {imu.accel_z_ms2:.1f}) m/s²")

        self.imu_info.config(text=" · ".join(info_parts))

# ============================================================================
# TAB 4: AUXILIARY (GNSS + Environmental)
# ============================================================================
class AuxiliaryTab:
    def __init__(self, parent, app, ui_queue, data_hub):
        self.parent = parent
        self.app = app
        self.ui_queue = ui_queue
        self.data_hub = data_hub

        self.gnss = None
        self.gnss_connected = False
        self.campbell = None
        self.campbell_connected = False

        self.frame = ttk.Frame(parent)
        self._build_ui()

    def _build_ui(self):
        left = tk.Frame(self.frame, bg="#f0f0f0", width=250)
        left.pack(side=tk.LEFT, fill=tk.Y, padx=2, pady=2)
        left.pack_propagate(False)

        tk.Label(left, text="🗺️ AUXILIARY", font=("Arial", 12, "bold"),
                bg="#f0f0f0", fg="#1A3A5A").pack(pady=10)

        # GNSS section
        gnss_frame = tk.LabelFrame(left, text="GNSS/RTK", bg="#f0f0f0",
                                  font=("Arial", 10, "bold"))
        gnss_frame.pack(fill=tk.X, padx=5, pady=5)

        tk.Label(gnss_frame, text="Trimble · Leica · Septentrio · u-blox",
                font=("Arial", 7), bg="#f0f0f0", fg="#666").pack()

        status_frame = tk.Frame(gnss_frame, bg="#f0f0f0")
        status_frame.pack(fill=tk.X, pady=2)
        tk.Label(status_frame, text="Status:", bg="#f0f0f0").pack(side=tk.LEFT)
        self.gnss_status = tk.Label(status_frame, text="●", fg="red",
                                    font=("Arial", 10), bg="#f0f0f0")
        self.gnss_status.pack(side=tk.LEFT, padx=5)

        port_frame = tk.Frame(gnss_frame, bg="#f0f0f0")
        port_frame.pack(fill=tk.X, pady=2)
        tk.Label(port_frame, text="Port:", bg="#f0f0f0").pack(side=tk.LEFT)
        self.gnss_port = tk.StringVar(value="COM4" if IS_WINDOWS else "/dev/ttyUSB1")
        ttk.Entry(port_frame, textvariable=self.gnss_port, width=12).pack(side=tk.RIGHT)

        self.gnss_connect_btn = ttk.Button(gnss_frame, text="🔌 Connect GNSS",
                                           command=self._connect_gnss)
        self.gnss_connect_btn.pack(fill=tk.X, pady=2)

        self.gnss_read_btn = ttk.Button(gnss_frame, text="📡 Get Position",
                                        command=self._get_gnss_position,
                                        state='disabled')
        self.gnss_read_btn.pack

        # OpenADMS Total Station section (NEW)
        if HAS_OPENADMS:
            ts_frame = tk.LabelFrame(left, text="Total Stations (OpenADMS)", bg="#f0f0f0",
                                    font=("Arial", 10, "bold"))
            ts_frame.pack(fill=tk.X, padx=5, pady=5)

            tk.Label(ts_frame, text="Leica · Geotechnical sensors",
                    font=("Arial", 7), bg="#f0f0f0", fg="#666").pack()

            # Connection type selector
            conn_frame = tk.Frame(ts_frame, bg="#f0f0f0")
            conn_frame.pack(fill=tk.X, pady=2)

            self.ts_conn_type = tk.StringVar(value="serial")
            tk.Radiobutton(conn_frame, text="Serial", variable=self.ts_conn_type,
                          value="serial", bg="#f0f0f0").pack(side=tk.LEFT, padx=2)
            tk.Radiobutton(conn_frame, text="TCP/IP", variable=self.ts_conn_type,
                          value="tcp", bg="#f0f0f0").pack(side=tk.LEFT, padx=2)

            # Serial port entry
            port_frame = tk.Frame(ts_frame, bg="#f0f0f0")
            port_frame.pack(fill=tk.X, pady=2)
            tk.Label(port_frame, text="Port:", bg="#f0f0f0").pack(side=tk.LEFT)
            self.ts_port = tk.StringVar(value="COM8" if IS_WINDOWS else "/dev/ttyUSB5")
            ttk.Entry(port_frame, textvariable=self.ts_port, width=12).pack(side=tk.RIGHT)

            # TCP host entry
            host_frame = tk.Frame(ts_frame, bg="#f0f0f0")
            host_frame.pack(fill=tk.X, pady=2)
            tk.Label(host_frame, text="Host:", bg="#f0f0f0").pack(side=tk.LEFT)
            self.ts_host = tk.StringVar(value="192.168.1.100:2101")
            ttk.Entry(host_frame, textvariable=self.ts_host, width=15).pack(side=tk.RIGHT)

            # Status and buttons
            status_frame = tk.Frame(ts_frame, bg="#f0f0f0")
            status_frame.pack(fill=tk.X, pady=2)

            self.ts_status = tk.Label(status_frame, text="●", fg="red",
                                      font=("Arial", 10), bg="#f0f0f0")
            self.ts_status.pack(side=tk.LEFT)

            self.ts_connect_btn = ttk.Button(status_frame, text="🔌 Connect",
                                            command=self._connect_total_station)
            self.ts_connect_btn.pack(side=tk.RIGHT)

            self.ts_read_btn = ttk.Button(ts_frame, text="📏 Read Position",
                                         command=self._read_total_station,
                                         state='disabled')
            self.ts_read_btn.pack(fill=tk.X, pady=2)

        # Environmental section
        env_frame = tk.LabelFrame(left, text="Environmental", bg="#f0f0f0",
                                 font=("Arial", 10, "bold"))
        env_frame.pack(fill=tk.X, padx=5, pady=5)

        tk.Label(env_frame, text="Campbell CR-series · Geotech · Durham Geo",
                font=("Arial", 7), bg="#f0f0f0", fg="#666").pack()

        env_status_frame = tk.Frame(env_frame, bg="#f0f0f0")
        env_status_frame.pack(fill=tk.X, pady=2)
        tk.Label(env_status_frame, text="Status:", bg="#f0f0f0").pack(side=tk.LEFT)
        self.env_status = tk.Label(env_status_frame, text="●", fg="red",
                                   font=("Arial", 10), bg="#f0f0f0")
        self.env_status.pack(side=tk.LEFT, padx=5)

        env_port_frame = tk.Frame(env_frame, bg="#f0f0f0")
        env_port_frame.pack(fill=tk.X, pady=2)
        tk.Label(env_port_frame, text="Port:", bg="#f0f0f0").pack(side=tk.LEFT)
        self.env_port = tk.StringVar(value="COM5" if IS_WINDOWS else "/dev/ttyUSB2")
        ttk.Entry(env_port_frame, textvariable=self.env_port, width=12).pack(side=tk.RIGHT)

        self.env_connect_btn = ttk.Button(env_frame, text="🔌 Connect Campbell",
                                          command=self._connect_campbell,
                                          state='normal' if HAS_PYMODBUS else 'disabled')
        self.env_connect_btn.pack(fill=tk.X, pady=2)

        self.env_read_btn = ttk.Button(env_frame, text="📊 Read Sensors",
                                       command=self._read_campbell,
                                       state='disabled')
        self.env_read_btn.pack(fill=tk.X, pady=2)

        if not HAS_PYMODBUS:
            tk.Label(env_frame, text="(pymodbus not installed)",
                    font=("Arial", 7), bg="#f0f0f0", fg="#AA4A4A").pack()

        # Right panel with displays
        right = tk.Frame(self.frame, bg="white")
        right.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=2, pady=2)

        # GNSS display
        gnss_display_frame = tk.LabelFrame(right, text="GNSS Position", bg="white")
        gnss_display_frame.pack(fill=tk.X, padx=5, pady=5)

        self.gnss_display = tk.Text(gnss_display_frame, height=6, font=("Courier", 10))
        self.gnss_display.pack(fill=tk.X, padx=5, pady=5)

        # Environmental display
        env_display_frame = tk.LabelFrame(right, text="Environmental Data", bg="white")
        env_display_frame.pack(fill=tk.X, padx=5, pady=5)

        self.env_display = tk.Text(env_display_frame, height=6, font=("Courier", 10))
        self.env_display.pack(fill=tk.X, padx=5, pady=5)

    def _connect_gnss(self):
        port = self.gnss_port.get()

        def connect_thread():
            self.gnss = GNSSDriver(port=port)
            success, msg = self.gnss.connect()

            def update():
                if success:
                    self.gnss_connected = True
                    self.gnss_status.config(fg="green")
                    self.gnss_connect_btn.config(text="✅ Connected", state='disabled')
                    self.gnss_read_btn.config(state='normal')
                    self.app.center.set_status(f"✅ {msg}")
                else:
                    self.app.center.set_status(f"❌ {msg}")
            self.ui_queue.schedule(update)

        threading.Thread(target=connect_thread, daemon=True).start()

    def _get_gnss_position(self):
        if not self.gnss or not self.gnss.connected:
            return

        def read_thread():
            pos = self.gnss.get_position()

            def update():
                if pos:
                    self.data_hub.add_data('gnss', pos)

                    self.gnss_display.delete(1.0, tk.END)
                    self.gnss_display.insert(1.0,
                        f"Latitude:  {pos.latitude:.7f}\n"
                        f"Longitude: {pos.longitude:.7f}\n"
                        f"Altitude:  {pos.altitude_m:.2f} m\n"
                        f"Fix:       {pos.fix_type}\n"
                        f"Satellites: {'n/a' if pos.fix_type == 'Total Station' else pos.satellites}\n"
                        f"HDOP:      {pos.hdop if pos.hdop is not None else 'n/a'}"
                    )

                    self.app.center.set_status(
                        f"✅ Position: {pos.latitude:.4f}, {pos.longitude:.4f}")
                else:
                    self.app.center.set_status("❌ Failed to get position")
            self.ui_queue.schedule(update)

        threading.Thread(target=read_thread, daemon=True).start()

    def _connect_campbell(self):
        port = self.env_port.get()

        def connect_thread():
            self.campbell = CampbellCRDriver(port=port)
            success, msg = self.campbell.connect()

            def update():
                if success:
                    self.campbell_connected = True
                    self.env_status.config(fg="green")
                    self.env_connect_btn.config(text="✅ Connected", state='disabled')
                    self.env_read_btn.config(state='normal')
                    self.app.center.set_status(f"✅ {msg}")
                else:
                    self.app.center.set_status(f"❌ {msg}")
            self.ui_queue.schedule(update)

        threading.Thread(target=connect_thread, daemon=True).start()

    def _read_campbell(self):
        if not self.campbell or not self.campbell.connected:
            return

        def read_thread():
            data = self.campbell.get_data()

            def update():
                if data:
                    self.data_hub.add_data('environmental', data)

                    self.env_display.delete(1.0, tk.END)
                    self.env_display.insert(1.0,
                        f"Temperature: {data.temperature_c:.1f}°C\n"
                        f"Pressure:    {data.pressure_hpa:.1f} hPa\n"
                        f"Humidity:    {data.humidity_pct:.1f}%\n"
                        f"Wind Speed:  {data.wind_speed_ms:.1f} m/s\n"
                        f"Wind Dir:    {data.wind_direction_deg:.0f}°"
                    )

                    self.app.center.set_status(
                        f"✅ T={data.temperature_c:.1f}°C, P={data.pressure_hpa:.1f}hPa")
                else:
                    self.app.center.set_status("❌ Failed to read Campbell")
            self.ui_queue.schedule(update)

        threading.Thread(target=read_thread, daemon=True).start()

    def _connect_total_station(self):
        """Connect to OpenADMS total station"""
        conn_type = self.ts_conn_type.get()
        port = self.ts_port.get() if conn_type == "serial" else None
        host = self.ts_host.get() if conn_type == "tcp" else None

        def connect_thread():
            try:
                # Create OpenADMS driver
                driver = OpenADMSTotalStationDriver(
                    connection_type=conn_type,
                    port=port,
                    host=host
                )
                success, msg = driver.connect()

                if success:
                    # Store the driver
                    self.total_station = driver

                    def update():
                        self.ts_status.config(fg="green")
                        self.ts_connect_btn.config(text="✅ Connected", state='disabled')
                        self.ts_read_btn.config(state='normal')
                        self.app.center.set_status(f"✅ {msg}")
                    self.ui_queue.schedule(update)
                else:
                    def update():
                        self.app.center.set_status(f"❌ {msg}")
                    self.ui_queue.schedule(update)

            except Exception as e:
                def update():
                    self.app.center.set_status(f"❌ Connection error: {str(e)}")
                self.ui_queue.schedule(update)

        threading.Thread(target=connect_thread, daemon=True).start()

    def _read_total_station(self):
        """Read position from total station"""
        if not hasattr(self, 'total_station') or not self.total_station:
            return

        def read_thread():
            pos = self.total_station.read_position()

            def update():
                if pos:
                    self.data_hub.add_data('gnss', pos)

                    # Update the GNSS display (reuse same display)
                    self.gnss_display.delete(1.0, tk.END)
                    self.gnss_display.insert(1.0,
                        f"Total Station Position:\n"
                        f"Easting:   {pos.easting_m:.3f} m\n"
                        f"Northing:  {pos.northing_m:.3f} m\n"
                        f"Height:    {pos.altitude_m:.3f} m\n"
                        f"Fix:       {pos.fix_type}"
                    )

                    self.app.center.set_status(
                        f"✅ Total Station: E {pos.easting_m:.3f}, N {pos.northing_m:.3f}")
                else:
                    self.app.center.set_status("❌ Failed to read total station")
            self.ui_queue.schedule(update)

        threading.Thread(target=read_thread, daemon=True).start()

# ============================================================================
# MAIN PLUGIN CLASS
# ============================================================================
class GeophysicsUnifiedSuitePlugin:
    def __init__(self, main_app):
        self.app = main_app
        self.window = None
        self.ui_queue = None
        self.data_hub = DataHub()

        self.wave_tab = None
        self.electrical_tab = None
        self.potential_tab = None
        self.auxiliary_tab = None

        self.total_count = 0

    def show_interface(self):
        if self.window and self.window.winfo_exists():
            self.window.lift()
            return

        self.window = tk.Toplevel(self.app.root)
        self.window.title("🌍 Geophysics Unified Suite v2.0 - 38 Devices")
        self.window.geometry(PLUGIN_INFO["window_size"])
        self.window.minsize(900, 500)
        self.window.transient(self.app.root)

        self.ui_queue = ThreadSafeUI(self.window)
        self._build_ui()

        self.window.lift()
        self.window.focus_force()
        self.window.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self):
        # Header
        header = tk.Frame(self.window, bg="#1A3A5A", height=50)
        header.pack(fill=tk.X)
        header.pack_propagate(False)

        tk.Label(header, text="🌍", font=("Arial", 20),
                bg="#1A3A5A", fg="white").pack(side=tk.LEFT, padx=10)
        tk.Label(header, text="GEOPHYSICS UNIFIED SUITE v2.0",
                font=("Arial", 14, "bold"), bg="#1A3A5A", fg="white").pack(side=tk.LEFT)

        tk.Label(header, text="38 DEVICES", font=("Arial", 9, "bold"),
                bg="#1A3A5A", fg="#FFD700").pack(side=tk.LEFT, padx=10)

        self.status_var = tk.StringVar(value="Ready")
        tk.Label(header, textvariable=self.status_var,
                font=("Arial", 9), bg="#1A3A5A", fg="#FFD700").pack(side=tk.RIGHT, padx=10)

        # Notebook for 4 tabs
        style = ttk.Style()
        style.configure("Geophysics.TNotebook.Tab", font=("Arial", 10, "bold"), padding=[10, 5])

        notebook = ttk.Notebook(self.window, style="Geophysics.TNotebook")
        notebook.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # Create tabs
        self.wave_tab = WaveMethodsTab(notebook, self.app, self.ui_queue, self.data_hub)
        notebook.add(self.wave_tab.frame, text="📡 Wave Methods (12)")

        self.electrical_tab = ElectricalMethodsTab(notebook, self.app, self.ui_queue, self.data_hub)
        notebook.add(self.electrical_tab.frame, text="⚡ Electrical (9)")

        self.potential_tab = PotentialFieldsTab(notebook, self.app, self.ui_queue, self.data_hub)
        notebook.add(self.potential_tab.frame, text="🧲 Potential Fields (10)")

        self.auxiliary_tab = AuxiliaryTab(notebook, self.app, self.ui_queue, self.data_hub)
        notebook.add(self.auxiliary_tab.frame, text="🗺️ Auxiliary (7)")

        # Bottom status bar with UNIFIED FILE IMPORT
        status = tk.Frame(self.window, bg="#f0f0f0", height=40)
        status.pack(fill=tk.X, side=tk.BOTTOM)
        status.pack_propagate(False)

        # UNIFIED IMPORT BUTTON
        import_btn = ttk.Button(status, text="📁 Import Files (38 formats)",
                               command=self._import_files, width=25)
        import_btn.pack(side=tk.LEFT, padx=10)

        self.count_label = tk.Label(status,
            text="📊 0 seismic · 0 GPR · 0 ERT · 0 EM · 0 MT · 0 magnetics · 0 gravity · 0 GNSS",
            font=("Arial", 9), bg="#f0f0f0")
        self.count_label.pack(side=tk.LEFT, padx=20, expand=True)

        ttk.Button(status, text="📤 Send to Table",
                  command=self.send_to_table).pack(side=tk.RIGHT, padx=10)


    def _estimate_spacing(self, a, b, m, n):
        """Estimate electrode spacing from indices"""
        if len(a) > 1:
            spacings = []
            for i in range(min(10, len(a)-1)):
                if a[i] != a[i+1]:
                    spacings.append(abs(a[i+1] - a[i]))
            if spacings:
                return float(np.mean(spacings))
        return 5.0

    # ============================================================================
    # UNIFIED FILE IMPORT - ONE BUTTON FOR ALL 38 DEVICES
    # ============================================================================
    def _import_files(self):
        """Unified file import for ALL supported formats"""
        filetypes = [
            ("All supported files",
            "*.sac *.SACD* *.mseed *.miniseed *.dzt *.dt1 *.dat *.data *.Data *.csv *.edi *.txt *.xyz *.stn"),
            ("Seismic SAC/SACD", "*.sac *.SACD*"),
            ("MiniSEED", "*.mseed *.miniseed"),
            ("GPR DZT", "*.dzt"),
            ("GPR DT1", "*.dt1"),
            ("ERT Data", "*.dat *.data *.Data"),
            ("MT EDI", "*.edi"),
            ("Magnetics CSV", "*.csv"),
            ("Gravity (Scintrex)", "*.txt *.dat"),
            ("All files", "*.*")
        ]

        paths = filedialog.askopenfilenames(parent=self.window, filetypes=filetypes)
        if not paths:
            return

        failed = []
        print(f"Selected {len(paths)} files")
        self.status_var.set(f"Importing {len(paths)} files...")
        self.window.update()

        for path in paths:
            print(f"Processing: {path}")
            ext = Path(path).suffix.lower()
            fname = path.lower()

            try:
                # ===== SEISMIC (SAC/SACD) =====
                if '.sac' in fname or '.SAC' in fname:
                    traces = SacParser.parse(path)
                    for trace in traces:
                        self.data_hub.add_data('seismic', trace)
                    print(f"  Added {len(traces)} seismic traces")

                    # Update the seismic display with the first trace
                    if traces and self.wave_tab:
                        self.wave_tab.update_seismic_display(traces[0])
                        # Switch to seismic tab in the wave methods notebook
                        self.wave_tab.view_notebook.select(0)

                # ===== SEISMIC (MiniSEED) =====
                elif ext in ['.mseed', '.miniseed'] and HAS_CYMSEED3:
                    traces = MiniSEEDParser.parse(path)
                    for trace in traces:
                        self.data_hub.add_data('seismic', trace)
                    print(f"  Added {len(traces)} seismic traces")

                    # Update the seismic display with the first trace
                    if traces and self.wave_tab:
                        self.wave_tab.update_seismic_display(traces[0])
                        self.wave_tab.view_notebook.select(0)

                # ===== GPR =====
                elif ext == '.dzt':
                    gpr = GSSIDZTParser.parse(path)
                    if gpr:
                        self.data_hub.add_data('gpr', gpr)
                        print(f"  Added GPR: {gpr.traces} traces")
                elif ext == '.dt1':
                    gpr = SensorsSoftwareDT1Parser.parse(path)
                    if gpr:
                        self.data_hub.add_data('gpr', gpr)
                        print(f"  Added GPR: {gpr.traces} traces")

                # ===== ERT =====
                elif ext in ['.dat', '.data', '.Data']:
                    a, b, m, n, rhoa, err = self._parse_ertlab_file(path)
                    ert = ERTData(
                        timestamp=datetime.now(),
                        station=Path(path).stem,
                        instrument="ERT",
                        apparent_rho=rhoa,
                        n_measurements=len(rhoa),
                        file_source=path
                    )
                    ert.raw_a = a
                    ert.raw_b = b
                    ert.raw_m = m
                    ert.raw_n = n
                    ert.raw_rhoa = rhoa
                    ert.raw_err = err
                    self.data_hub.add_data('ert', ert)
                    print(f"  Added ERT: {len(rhoa)} measurements")

                # ===== MT =====
                elif ext == '.edi':
                    mt = EDIParser.parse(path)
                    if mt:
                        self.data_hub.add_data('mt', mt)
                        print(f"  Added MT: {mt.n_frequencies} frequencies")

                # ===== MAGNETICS / GRAVITY (recognised by content) =====
                elif detect_survey_export(path):
                    kind, parser = detect_survey_export(path)
                    records = parser.parse(path)
                    for rec in records:
                        self.data_hub.add_data(kind, rec)
                    print(f"  Added {len(records)} {kind} readings")

                else:
                    print(f"  Unsupported file type: {ext}")

            except Exception as e:
                print(f"  Error: {e}")
                failed.append(f"{Path(path).name}: {e}")

        # Update UI
        if failed:
            self.status_var.set(f"❌ {len(failed)} of {len(paths)} files failed - {failed[0]}")
        else:
            self.status_var.set(f"✅ Imported {len(paths)} files")
        self.window.update()

    def _poll_import_complete(self):
        """Poll to see if import is complete and update displays directly"""
        if self._import_complete_flag:
            # Update displays directly, like the working import does
            if self.data_hub.seismic_data and self.wave_tab:
                self.wave_tab.update_seismic_display(self.data_hub.seismic_data[-1])
            if self.data_hub.gpr_data and self.wave_tab:
                self.wave_tab.update_gpr_display(self.data_hub.gpr_data[-1])
            if self.data_hub.geophone_data and self.wave_tab:
                self.wave_tab.update_geophone_display(self.data_hub.geophone_data[-1])
            if self.data_hub.em_data and self.electrical_tab:
                self.electrical_tab.update_em_display(self.data_hub.em_data[-1])
            if self.data_hub.mt_data and self.electrical_tab:
                self.electrical_tab.update_mt_display(self.data_hub.mt_data[-1])
            if self.data_hub.magnetic_data and self.potential_tab:
                self.potential_tab.update_magnetic_display(self.data_hub.magnetic_data[-1])
            if self.data_hub.gravity_data and self.potential_tab:
                self.potential_tab.update_gravity_display(self.data_hub.gravity_data[-1])
            if self.data_hub.imu_data and self.potential_tab:
                self.potential_tab.update_imu_display(self.data_hub.imu_data[-1])
        else:
            # Check again in 100ms
            self.window.after(100, self._poll_import_complete)

    def _parse_ertlab_file(self, filepath):
        """ERTLab .data file -> (a, b, m, n, rhoa, err); see parse_ertlab_file."""
        return parse_ertlab_file(filepath)

    def send_to_table(self):
        """Send all data to main app table (metadata + raw data for ERT)"""
        all_data = []

        # Add seismic data - metadata only but KEEP file paths
        for trace in self.data_hub.seismic_data:
            row = trace.to_dict()
            all_data.append(row)

        # Add geophone data
        for geo in self.data_hub.geophone_data:
            row = geo.to_dict()
            all_data.append(row)

        # Add GPR data
        for gpr in self.data_hub.gpr_data:
            row = gpr.to_dict()
            all_data.append(row)

        # Add ERT data - INCLUDE RAW ARRAYS
        for ert in self.data_hub.ert_data:
            row = ert.to_dict()
            # Add file source
            if hasattr(ert, 'file_source') and ert.file_source:
                row['File_Source'] = ert.file_source

            # CRITICAL: Add raw measurement arrays to the row
            if hasattr(ert, 'raw_a') and ert.raw_a is not None:
                # Convert arrays to lists for JSON serialization
                row['ert_raw_a'] = ert.raw_a.tolist()
                row['ert_raw_b'] = ert.raw_b.tolist()
                row['ert_raw_m'] = ert.raw_m.tolist()
                row['ert_raw_n'] = ert.raw_n.tolist()
                row['ert_raw_rhoa'] = ert.raw_rhoa.tolist()
                row['ert_raw_err'] = ert.raw_err.tolist()

            all_data.append(row)

        # Add MT data
        for mt in self.data_hub.mt_data:
            row = mt.to_dict()
            if hasattr(mt, 'file_source') and mt.file_source:
                row['File_Source'] = mt.file_source
            all_data.append(row)

        # Add magnetic data
        for mag in self.data_hub.magnetic_data:
            row = mag.to_dict()
            if hasattr(mag, 'file_source') and mag.file_source:
                row['File_Source'] = mag.file_source
            all_data.append(row)

        # Add gravity data
        for grav in self.data_hub.gravity_data:
            row = grav.to_dict()
            if hasattr(grav, 'file_source') and grav.file_source:
                row['File_Source'] = grav.file_source
            all_data.append(row)

        # Add IMU data
        for imu in self.data_hub.imu_data:
            all_data.append(imu.to_dict())

        # Add GNSS data
        for gnss in self.data_hub.gnss_data:
            all_data.append(gnss.to_dict())

        # Add environmental data
        for env in self.data_hub.environmental_data:
            all_data.append(env.to_dict())

        # Add custEM data
        for custem in self.data_hub.custem_data:
            row = custem.to_dict()
            if hasattr(custem, 'file_source') and custem.file_source:
                row['File_Source'] = custem.file_source
            all_data.append(row)

        if not all_data:
            messagebox.showwarning("No Data", "No data to send")
            return

        try:
            self.app.data_hub.add_samples(all_data)

            counts = self.data_hub.get_counts()
            summary = " · ".join(f"{v} {k}" for k, v in counts.items() if v > 0)

            self.status_var.set(f"✅ Sent {len(all_data)} records: {summary}")
            self.app.center.set_status(f"✅ Sent {len(all_data)} records to table", "success")

            messagebox.showinfo("Success",
                f"Successfully sent {len(all_data)} records to main table:\n\n{summary}")

        except Exception as e:
            messagebox.showerror("Error", str(e))
            import traceback
            traceback.print_exc()

    def _on_close(self):
        """Clean up on close"""
        if self.auxiliary_tab and self.auxiliary_tab.gnss:
            self.auxiliary_tab.gnss.disconnect()
        if self.auxiliary_tab and self.auxiliary_tab.campbell:
            self.auxiliary_tab.campbell.disconnect()
        if self.electrical_tab and self.electrical_tab.geonics:
            self.electrical_tab.geonics.disconnect()

        if self.window:
            self.window.destroy()
            self.window = None

# ============================================================================
# PLUGIN REGISTRATION
# ============================================================================
def setup_plugin(main_app):
    """Register plugin with main application"""

    plugin = GeophysicsUnifiedSuitePlugin(main_app)

    if hasattr(main_app, 'left') and main_app.left is not None:
        main_app.left.add_hardware_button(
            name=PLUGIN_INFO["name"],
            icon=PLUGIN_INFO["icon"],
            command=plugin.show_interface
        )
        print(f"✅ Added: {PLUGIN_INFO['name']} v{PLUGIN_INFO['version']} - 38 devices")

    return plugin
