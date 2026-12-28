"""
ELECTROCHEMISTRY UNIFIED SUITE
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Live control (through each vendor's own Python package):
  PalmSens  (pypalmsens)          CV · LSV · CA · CP · EIS
  BioLogic  (easy-biologic)       CV · CA · CP · EIS   [Windows, EC-Lab DLL]
  Zahner    (zahner-potentiostat) CV · LSV · CA · CP           [external potentiostats]
            (thales-remote, TCP)  CA · CP · EIS                [Zennium with Thales]
  Arbin     (pycti-arbin)         run a schedule built in Arbin software
  Ivium     (pyvium)              run an IviumSoft .imf method [Windows]
  Neware    (aurora-neware, TCP)  run a BTS XML protocol       [BTS 8.0, API activated]
  Maccor    (pymacnet, TCP)       run a Maccor test procedure  [MacNet]
  CHI       (hardpotato)          CV · LSV · CA via CHI's software macro [Windows]
File import only (no control):
  (also how Neware/Maccor/CHI data are read without a connection)
  Gamry .DTA · BioLogic .mpr · Neware .nda/.ndax · PalmSens .pssession
  CSV / TXT / XLSX exports (Arbin, Maccor, CHI, ...)
Safety limits · Real-time data · Batch import · Direct to table
Drivers were written from the vendor packages' source and have NOT been run
against real instruments by the author; test on a dummy cell first.
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""

# ============================================================================
# PLUGIN METADATA
# ============================================================================
PLUGIN_INFO = {
    "id": "electrochemistry_unified_suite",
    "name": "Electrochemistry Suite",
    "field": "Electrochemistry",
    "category": "hardware",
    "icon": "⚡",
    "version": "1.5.0",
    "author": "Electrochemistry Unified Team",
    "description": "Live control (PalmSens, BioLogic, Zahner, Arbin, Ivium, Gamry CV, Neware, Maccor, CHI) and file import · Safety limits",
    "requires": ["numpy", "pandas"],
    "optional": ["pypalmsens", "easy-biologic", "zahner-potentiostat", "thales-remote", "pycti-arbin", "pyvium", "aurora-neware", "pymacnet", "hardpotato", "gamry-parser", "galvani", "NewareNDA", "openpyxl"],
    "compact": True,
    "window_size": "800x600"
}

# ============================================================================
# PREVENT DOUBLE REGISTRATION
# ============================================================================
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import numpy as np
import pandas as pd
from datetime import datetime
import time
import re
import json
import threading
import queue
import platform
import sys
import subprocess
import os
import socket
import math
import importlib.util
from pathlib import Path
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple, Any, Callable, Union
import warnings
warnings.filterwarnings('ignore')

# ============================================================================
# CROSS-PLATFORM CHECK
# ============================================================================
IS_WINDOWS = platform.system() == 'Windows'
IS_LINUX = platform.system() == 'Linux'
IS_MAC = platform.system() == 'Darwin'

# ============================================================================
# DEPENDENCY CHECK
# ============================================================================
def _have(module_name: str) -> bool:
    """True if a module can be imported, without importing it (the .NET / DLL based
    vendor packages are slow to import or fail on some machines)."""
    try:
        return importlib.util.find_spec(module_name) is not None
    except (ImportError, ValueError):
        return False


def check_dependencies():
    """Import names of the vendor packages (pip name -> import name in comments)."""
    return {
        'numpy': _have('numpy'), 'pandas': _have('pandas'),
        'pypalmsens': _have('pypalmsens'),              # pip: pypalmsens
        'easy_biologic': _have('easy_biologic'),        # pip: easy-biologic
        'zahner_potentiostat': _have('zahner_potentiostat'),  # pip: zahner-potentiostat
        'pyctiarbin': _have('pyctiarbin'),              # pip: pycti-arbin
        'pyvium': _have('pyvium'),                      # pip: pyvium
        'thales_remote': _have('thales_remote'),        # pip: thales-remote
        'aurora_neware': _have('aurora_neware'),        # pip: aurora-neware
        'pymacnet': _have('pymacnet'),                  # pip: pymacnet
        'hardpotato': _have('hardpotato'),              # pip: hardpotato
        'gamry_parser': _have('gamry_parser'),          # pip: gamry-parser
        'galvani': _have('galvani'),                    # pip: galvani
        'NewareNDA': _have('NewareNDA'),                # pip: NewareNDA
    }

DEPS = check_dependencies()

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
# ELECTROCHEMICAL MEASUREMENT DATA CLASS
# ============================================================================
@dataclass
class EchemMeasurement:
    timestamp: datetime
    sample_id: str
    instrument: str
    instrument_model: str = ""
    technique: str = ""
    channel: int = 1

    # Time-series data
    time_s: Optional[np.ndarray] = None
    voltage_V: Optional[np.ndarray] = None
    current_A: Optional[np.ndarray] = None
    capacity_Ah: Optional[np.ndarray] = None
    temperature_C: Optional[np.ndarray] = None

    # EIS specific
    frequency_Hz: Optional[np.ndarray] = None
    impedance_real_Ohm: Optional[np.ndarray] = None
    impedance_imag_Ohm: Optional[np.ndarray] = None

    # CV specific
    scan_rate_mV_s: Optional[float] = None
    cycles: Optional[int] = None

    # Battery cycler specific
    cycle_number: Optional[int] = None
    step_number: Optional[int] = None
    step_type: Optional[str] = None
    coulombic_efficiency_pct: Optional[float] = None

    # Safety
    safety_limits: Dict[str, float] = field(default_factory=dict)
    safety_violation: bool = False
    violation_reason: str = ""
    status: str = "complete"

    # File source
    file_source: str = ""

    def to_dict(self) -> Dict[str, str]:
        d = {
            'Timestamp': self.timestamp.isoformat(),
            'Sample_ID': self.sample_id,
            'Instrument': f"{self.instrument} {self.instrument_model}".strip(),
            'Technique': self.technique,
            'Channel': str(self.channel),
            'Status': self.status,
        }

        if self.safety_violation:
            d['Safety_Violation'] = self.violation_reason

        if self.voltage_V is not None and len(self.voltage_V) > 0:
            d['V_max'] = f"{np.max(self.voltage_V):.4f}"
            d['V_min'] = f"{np.min(self.voltage_V):.4f}"

        if self.current_A is not None and len(self.current_A) > 0:
            d['I_max'] = f"{np.max(self.current_A):.4f}"
            d['I_min'] = f"{np.min(self.current_A):.4f}"

        if self.capacity_Ah is not None and len(self.capacity_Ah) > 0:
            d['Capacity_Ah'] = f"{self.capacity_Ah[-1]:.4f}"

        if self.temperature_C is not None and len(self.temperature_C) > 0:
            d['Temp_max_C'] = f"{np.max(self.temperature_C):.1f}"

        if self.coulombic_efficiency_pct is not None:
            d['CE_%'] = f"{self.coulombic_efficiency_pct:.1f}"

        if self.scan_rate_mV_s:
            d['Scan_rate_mV_s'] = f"{self.scan_rate_mV_s:.2f}"

        if self.frequency_Hz is not None and len(self.frequency_Hz) > 0:
            d['EIS_points'] = str(len(self.frequency_Hz))
            d['Freq_max_Hz'] = f"{np.max(self.frequency_Hz):.6g}"
            d['Freq_min_Hz'] = f"{np.min(self.frequency_Hz):.6g}"
            if self.impedance_real_Ohm is not None and len(self.impedance_real_Ohm) > 0:
                d['Zreal_min_Ohm'] = f"{np.min(self.impedance_real_Ohm):.6g}"
                d['Zreal_max_Ohm'] = f"{np.max(self.impedance_real_Ohm):.6g}"

        return {k: v for k, v in d.items() if v}

# ============================================================================
# BASE INSTRUMENT WRAPPER (COMPACT)
# ============================================================================
class EchemInstrumentWrapper:
    """Base wrapper with all required hardware control methods"""

    def __init__(self):
        self.connected = False
        self.idn = ""
        self.manufacturer = ""
        self.model = ""
        self.serial = ""
        self.firmware = ""
        self.channels = 1
        self.current_channel = 1
        self.safety_limits = {'v_max': 10, 'v_min': -10, 'i_max': 1, 't_max': 60}
        self.temp_probe_enabled = False
        self.current_sequence = []
        self.last_error = ""
        self.safety_violation = False
        self.violation_reason = ""

    def connect(self) -> Tuple[bool, str]:
        raise NotImplementedError

    def disconnect(self):
        self.connected = False

    def select_channel(self, channel: int) -> bool:
        if 1 <= channel <= self.channels:
            self.current_channel = channel
            return True
        return False

    def set_cv_params(self, start_V: float, vertex1_V: float, vertex2_V: float,
                      scan_rate_mV_s: float, cycles: int = 1) -> bool:
        return False

    def set_lsv_params(self, start_V: float, end_V: float,
                       scan_rate_mV_s: float) -> bool:
        return False

    def set_ca_params(self, setpoint_V: float, duration_s: float,
                      sampling_rate_Hz: float = 10) -> bool:
        return False

    def set_cp_params(self, setpoint_A: float, duration_s: float,
                      sampling_rate_Hz: float = 10) -> bool:
        return False

    def set_pulse_params(self, pulse_V: float, width_ms: float,
                         duty_cycle: float = 0.5, cycles: int = 1) -> bool:
        return False

    def set_eis_params(self, freq_start_Hz: float, freq_end_Hz: float,
                       points_per_decade: int = 10, amplitude_V: float = 0.01,
                       bias_V: float = 0.0, mode: str = "PEIS") -> bool:
        return False

    def set_cccv_params(self, charge_current_A: float, charge_voltage_V: float,
                        discharge_current_A: float, discharge_voltage_V: float,
                        cycles: int = 1, rest_time_s: int = 60) -> bool:
        return False

    def load_sequence(self, steps: List[Dict]) -> bool:
        self.current_sequence = steps
        return True

    def set_cycle_count(self, cycles: int) -> bool:
        return True

    def set_safety_limits(self, v_max: float = None, v_min: float = None,
                          i_max: float = None, t_max: float = None) -> bool:
        if v_max is not None: self.safety_limits['v_max'] = v_max
        if v_min is not None: self.safety_limits['v_min'] = v_min
        if i_max is not None: self.safety_limits['i_max'] = i_max
        if t_max is not None: self.safety_limits['t_max'] = t_max
        return True

    def check_safety_violation(self, voltage: float, current: float,
                               temperature: float = None) -> Tuple[bool, str]:
        if voltage > self.safety_limits['v_max']:
            return True, f"V>{self.safety_limits['v_max']}V"
        if voltage < self.safety_limits['v_min']:
            return True, f"V<{self.safety_limits['v_min']}V"
        if abs(current) > self.safety_limits['i_max']:
            return True, f"I>{self.safety_limits['i_max']}A"
        if temperature and temperature > self.safety_limits['t_max']:
            return True, f"T>{self.safety_limits['t_max']}°C"
        return False, ""

    def enable_temperature_probe(self, enabled: bool = True) -> bool:
        self.temp_probe_enabled = enabled
        return True

    def fetch_temperature(self) -> Optional[float]:
        return None

    def start(self):
        return False

    def stop(self):
        return False

    def abort(self):
        return False

    def fetch_data(self) -> Dict:
        return {}

    def fetch_eis_data(self) -> Dict:
        return {}

    def fetch_status(self) -> Dict:
        return {}

    def check_errors(self) -> List[str]:
        return []

# ============================================================================
# VENDOR DRIVERS
# ----------------------------------------------------------------------------
# Every driver below calls ONLY functions that exist in the vendor's own
# published Python package (read from the package source, not guessed):
#
#   PalmSens  -> pypalmsens            (PalmSens' official package, .NET SDK)
#   BioLogic  -> easy-biologic         (wraps BioLogic's EC-Lab Development
#                                       Package DLL; Windows only)
#   Zahner    -> zahner-potentiostat   (Zahner's official SCPI package)
#                thales-remote         (Zahner's official Thales remote package)
#   Arbin     -> pycti-arbin           (Arbin CTI over TCP; schedule based)
#   Ivium     -> pyvium                (IviumSoft driver DLL; Windows only)
#   Neware    -> aurora-neware         (Empa; Neware BTS API over TCP)
#   Maccor    -> pymacnet              (BattGenie; Maccor MacNet over TCP)
#   CHI       -> hardpotato            (macro for CHI's own software)
#
#   Gamry     -> ToolkitPy (CV only, in Gamry's own Python; see GamryWrapper)
#
# Nothing here has been
# run against real hardware by the author of this file; see the notes in each
# class for what is assumed.
# ============================================================================

class _RunWrapper(EchemInstrumentWrapper):
    """Shared run/threading logic for the vendor drivers.

    A set_*_params() call validates the parameters and arms a job (a callable).
    start() runs that job in a worker thread; fetch_data() returns everything
    recorded so far as numpy arrays.  Only quantities the vendor library really
    delivers are filled in (e.g. no time axis is invented for a PalmSens CV).
    """

    program_kind = None      # None | 'file' | 'schedule' (see _choose_program)
    supported = ()           # technique names this driver implements

    def __init__(self, **kwargs):
        super().__init__()
        self.kwargs = kwargs
        self.last_error = ""
        self.warnings: List[str] = []
        self.safety_violation = False
        self.violation_reason = ""
        self._lock = threading.Lock()
        self._buf = {'time_s': [], 'voltage_V': [], 'current_A': [], 'capacity_Ah': []}
        self._eis = {'frequency_Hz': [], 'impedance_real_Ohm': [], 'impedance_imag_Ohm': [],
                     'impedance_modulus_Ohm': [], 'impedance_phase_raw': []}
        self._job: Optional[Callable[[], None]] = None
        self._job_name = ""
        self._thread: Optional[threading.Thread] = None
        self._running = False
        self._stop_requested = False

    # ---- helpers -----------------------------------------------------------
    def _unsupported(self, what: str) -> bool:
        self.last_error = (f"{what} is not implemented for {self.manufacturer or 'this instrument'}"
                           f" (supported: {', '.join(self.supported) or 'none'})")
        return False

    def _arm(self, name: str, job: Callable[[], None]) -> bool:
        self._job = job
        self._job_name = name
        self.last_error = ""
        return True

    def _fail(self, exc: Exception) -> bool:
        self.last_error = f"{type(exc).__name__}: {exc}"
        return False

    def _limit_violation(self, v: Optional[float], i: Optional[float]) -> Tuple[bool, str]:
        lim = self.safety_limits
        if v is not None:
            if v > lim['v_max']:
                return True, f"V>{lim['v_max']}V"
            if v < lim['v_min']:
                return True, f"V<{lim['v_min']}V"
        if i is not None and abs(i) > lim['i_max']:
            return True, f"I>{lim['i_max']}A"
        return False, ""

    def _push(self, t=None, v=None, i=None, q=None):
        with self._lock:
            if t is not None:
                self._buf['time_s'].append(float(t))
            if v is not None:
                self._buf['voltage_V'].append(float(v))
            if i is not None:
                self._buf['current_A'].append(float(i))
            if q is not None:
                self._buf['capacity_Ah'].append(float(q))
        bad, why = self._limit_violation(v, i)
        if bad and not self.safety_violation:
            self.safety_violation = True
            self.violation_reason = why
            self._stop_requested = True
            try:
                self._request_stop()
            except Exception as exc:  # the UI shows the violation either way
                self.warnings.append(f"stop after safety violation failed: {exc}")

    def _clear(self):
        with self._lock:
            for k in self._buf:
                self._buf[k] = []
            for k in self._eis:
                self._eis[k] = []
        self.safety_violation = False
        self.violation_reason = ""
        self._stop_requested = False

    # ---- hooks for subclasses ---------------------------------------------
    def _request_stop(self):
        """Ask the vendor library to stop the running measurement."""
        raise NotImplementedError

    def _close(self):
        """Release the vendor connection."""

    # ---- unsupported by default -------------------------------------------
    def set_cv_params(self, *a, **k) -> bool:
        return self._unsupported("CV")

    def set_lsv_params(self, *a, **k) -> bool:
        return self._unsupported("LSV")

    def set_ca_params(self, *a, **k) -> bool:
        return self._unsupported("CA")

    def set_cp_params(self, *a, **k) -> bool:
        return self._unsupported("CP")

    def set_pulse_params(self, *a, **k) -> bool:
        return self._unsupported("Pulse")

    def set_eis_params(self, *a, **k) -> bool:
        return self._unsupported("EIS")

    def set_cccv_params(self, *a, **k) -> bool:
        return self._unsupported("CCCV")

    # ---- run control -------------------------------------------------------
    def start(self) -> bool:
        if not self.connected:
            self.last_error = "Not connected"
            return False
        if self._job is None:
            self.last_error = ("No experiment configured. " + (
                "Choose the program/method with the 📄 button." if self.program_kind
                else "Press 'Apply' on a technique tab first."))
            return False
        if self._running:
            self.last_error = "A measurement is already running"
            return False
        self._clear()
        self.last_error = ""
        self._running = True
        self._thread = threading.Thread(target=self._worker, daemon=True)
        self._thread.start()
        return True

    def _worker(self):
        try:
            self._job()
        except Exception as exc:
            self.last_error = f"{type(exc).__name__}: {exc}"
        finally:
            self._running = False

    def stop(self):
        self._stop_requested = True
        if self._running:
            try:
                self._request_stop()
            except Exception as exc:
                self.last_error = f"stop failed: {type(exc).__name__}: {exc}"

    def abort(self):
        self.stop()

    def disconnect(self):
        self.stop()
        try:
            self._close()
        finally:
            self.connected = False

    def fetch_data(self) -> Dict:
        with self._lock:
            return {k: np.asarray(v, dtype=float) for k, v in self._buf.items() if v}

    def fetch_eis_data(self) -> Dict:
        with self._lock:
            return {k: np.asarray(v, dtype=float) for k, v in self._eis.items() if v}

    def fetch_status(self) -> Dict:
        return {'connected': self.connected, 'running': self._running,
                'error': self.last_error, 'technique': self._job_name,
                'channel': self.current_channel}

    def check_errors(self) -> List[str]:
        errs = list(self.warnings)
        if self.last_error:
            errs.append(self.last_error)
        return errs


# ----------------------------------------------------------------------------
# PalmSens  (pypalmsens)
# Source: PalmSens SDK, PyPalmSens, https://dev.palmsens.com/sdk/index.html
# ----------------------------------------------------------------------------
class PalmSensWrapper(_RunWrapper):
    """PalmSens / EmStat / Sensit via the official `pypalmsens` package.

    Verified from the package source: ps.discover(), ps.Instrument.from_port /
    from_ip, ps.InstrumentManager(...).connect() / .measure(method, callback=) /
    .abort() / .disconnect(), and the technique classes CyclicVoltammetry,
    LinearSweepVoltammetry, ChronoAmperometry, ChronoPotentiometry,
    ElectrochemicalImpedanceSpectroscopy with the field names used below.
    Units from the package: potentials V, scan rate V/s, times s, current
    arrays in uA (converted to A here).
    Design choices made here (not vendor defaults): CV/LSV step potential is
    5 mV; the EIS amplitude entered in the UI is treated as a PEAK value and
    converted to the RMS value pypalmsens expects (amplitude / sqrt(2)).
    """

    supported = ("CV", "LSV", "CA", "CP", "EIS (PEIS)")
    CV_STEP_V = 0.005
    # (pypalmsens range name, full-scale amps) - names verified in AllowedCurrentRanges
    _CP_RANGES = (('1uA', 1e-6), ('10uA', 1e-5), ('100uA', 1e-4),
                  ('1mA', 1e-3), ('10mA', 1e-2), ('100mA', 1e-1))

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.manufacturer = "PalmSens"
        self._mgr = None
        self._ps = None

    def connect(self) -> Tuple[bool, str]:
        if not _have('pypalmsens'):
            return False, "pypalmsens is not installed (pip install pypalmsens)"
        try:
            import pypalmsens as ps
        except Exception as exc:
            return False, f"pypalmsens could not load its .NET SDK: {exc}"
        try:
            if 'ip' in self.kwargs:
                inst = ps.Instrument.from_ip(str(self.kwargs['ip']),
                                             int(self.kwargs.get('port', 49152)))
            elif 'port' in self.kwargs:
                inst = ps.Instrument.from_port(str(self.kwargs['port']))
            else:
                found = ps.discover(ignore_errors=True)
                if not found:
                    return False, "No PalmSens instrument discovered"
                if len(found) > 1:
                    return False, ("More than one PalmSens instrument found: "
                                   + ", ".join(repr(f) for f in found)
                                   + ". Choose 'Serial' and enter the port.")
                inst = found[0]
            mgr = ps.InstrumentManager(inst)
            mgr.connect()
            if not mgr.is_connected():
                return False, "PalmSens connection was not established"
            self._ps, self._mgr = ps, mgr
            self.model = str(getattr(inst, 'name', ''))
            try:
                self.serial = str(mgr.get_instrument_serial())
            except Exception:
                self.serial = ""
            self.idn = f"PalmSens {self.model} {self.serial}".strip()
            self.channels = 1
            self.connected = True
            return True, f"Connected to {self.idn}"
        except Exception as exc:
            return False, f"{type(exc).__name__}: {exc}"

    def _close(self):
        if self._mgr is not None:
            try:
                self._mgr.disconnect()
            finally:
                self._mgr = None

    def _request_stop(self):
        if self._mgr is not None:
            self._mgr.abort()

    # ---- technique set-up (pydantic validates the field values) ------------
    def set_cv_params(self, start_V, vertex1_V, vertex2_V, scan_rate_mV_s, cycles=1) -> bool:
        try:
            m = self._ps.CyclicVoltammetry(
                begin_potential=start_V, vertex1_potential=vertex1_V,
                vertex2_potential=vertex2_V, step_potential=self.CV_STEP_V,
                scanrate=scan_rate_mV_s / 1000.0, n_scans=int(cycles))
            return self._arm("CV", lambda: self._measure(m))
        except Exception as exc:
            return self._fail(exc)

    def set_lsv_params(self, start_V, end_V, scan_rate_mV_s) -> bool:
        try:
            m = self._ps.LinearSweepVoltammetry(
                begin_potential=start_V, end_potential=end_V,
                step_potential=self.CV_STEP_V, scanrate=scan_rate_mV_s / 1000.0)
            return self._arm("LSV", lambda: self._measure(m))
        except Exception as exc:
            return self._fail(exc)

    def set_ca_params(self, setpoint_V, duration_s, sampling_rate_Hz=10) -> bool:
        try:
            m = self._ps.ChronoAmperometry(
                potential=setpoint_V, run_time=duration_s,
                interval_time=1.0 / float(sampling_rate_Hz))
            return self._arm("CA", lambda: self._measure(m))
        except Exception as exc:
            return self._fail(exc)

    def set_cp_params(self, setpoint_A, duration_s, sampling_rate_Hz=10) -> bool:
        # pypalmsens: `current` is a multiplier of `applied_current_range`
        try:
            amps = abs(float(setpoint_A))
            for name, full_scale in self._CP_RANGES:
                if amps <= full_scale:
                    break
            else:
                return self._fail(ValueError("|current| above 100 mA is not supported here"))
            m = self._ps.ChronoPotentiometry(
                current=float(setpoint_A) / full_scale, applied_current_range=name,
                run_time=duration_s, interval_time=1.0 / float(sampling_rate_Hz))
            return self._arm("CP", lambda: self._measure(m))
        except Exception as exc:
            return self._fail(exc)

    def set_eis_params(self, freq_start_Hz, freq_end_Hz, points_per_decade=10,
                       amplitude_V=0.01, bias_V=0.0, mode="PEIS") -> bool:
        if str(mode).upper() != "PEIS":
            return self._unsupported(f"EIS mode {mode}")
        try:
            fmax, fmin = max(freq_start_Hz, freq_end_Hz), min(freq_start_Hz, freq_end_Hz)
            n = max(2, int(round(math.log10(fmax / fmin) * points_per_decade)) + 1)
            m = self._ps.ElectrochemicalImpedanceSpectroscopy(
                frequency_type='scan', scan_type='fixed', dc_potential=bias_V,
                ac_potential=amplitude_V / math.sqrt(2.0),
                min_frequency=fmin, max_frequency=fmax, n_frequencies=n)
            return self._arm("EIS", lambda: self._measure(m, eis=True))
        except Exception as exc:
            return self._fail(exc)

    # ---- running -----------------------------------------------------------
    def _measure(self, method, eis=False):
        self._mgr.measure(method, callback=self._eis_cb if eis else self._cb)

    def _cb(self, data):
        for idx in range(data.start, data.index + 1):
            t = v = i = None
            for arr in (data.x_array, data.y_array):
                kind, val = arr.type, arr[idx]
                if kind == 'Time':
                    t = val
                elif kind == 'Potential':
                    v = val
                elif kind == 'Current':
                    i = val * 1e-6          # CurrentArray is in uA
            self._push(t=t, v=v, i=i)

    def _eis_cb(self, data):
        arrays = {a.type: a for a in data.data.arrays()}
        for idx in range(data.start, data.index + 1):
            with self._lock:
                if 'Frequency' in arrays:
                    self._eis['frequency_Hz'].append(float(arrays['Frequency'][idx]))
                if 'ZRe' in arrays:
                    self._eis['impedance_real_Ohm'].append(float(arrays['ZRe'][idx]))
                if 'ZIm' in arrays:
                    self._eis['impedance_imag_Ohm'].append(float(arrays['ZIm'][idx]))


# ----------------------------------------------------------------------------
# BioLogic  (easy-biologic, EC-Lab Development Package DLL, Windows only)
# ----------------------------------------------------------------------------
# Source: easy-biologic (GPL-3) package source, BiologicDevice / base_programs.
# BioLogic's own SDK: https://www.biologic.net/softwares/ec-lab-oem-development-package/
class BioLogicWrapper(_RunWrapper):
    """BioLogic potentiostats/galvanostats via `easy_biologic`.

    Verified from the package source: BiologicDevice(address) (connects once to
    read device info), easy_biologic.lib.ec_find.find_devices('usb'|'eth'),
    base_programs CV / CA / CP / PEIS with the parameter names used below,
    program.run(), program.on_data(), device.stop_channels().
    Requires BioLogic's EC-Lab Development Package (EClib DLL) on Windows.
    Assumptions that could not be checked without an instrument:
      * CV 'N_Cycles' is treated as the number of ADDITIONAL cycles (cycles-1).
      * PEIS 'duration' (time before the sweep) is set to 1 s.
      * CV record step is 5 mV; current range is the library default.
    Channels are 0-based inside the library; the UI channel is 1-based.
    The library's own stop_event path contains a bug (it logs self.channel),
    so stopping is done through device.stop_channels() instead.
    """

    supported = ("CV", "CA", "CP", "EIS (PEIS)")
    CV_STEP_V = 0.005

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.manufacturer = "BioLogic"
        self._device = None
        self._prog = None
        self._seen = 0
        self._ch = 0

    def connect(self) -> Tuple[bool, str]:
        if not IS_WINDOWS:
            return False, "BioLogic control needs the EC-Lab DLL and runs on Windows only"
        if not _have('easy_biologic'):
            return False, "easy-biologic is not installed (pip install easy-biologic)"
        try:
            import easy_biologic as ebl
            from easy_biologic.lib import ec_find as ecf
            if 'ip' in self.kwargs:
                address = str(self.kwargs['ip'])
            else:
                devices = ecf.find_devices('usb')
                if not devices:
                    return False, "No BioLogic USB device found"
                address = devices[0].connection_string
            dev = ebl.BiologicDevice(address, timeout=5)   # connects+disconnects to read info
            self._device = dev
            self.channels = int(dev.info.NumberOfChannels)
            try:
                self.model = dev.kind.name
            except Exception:
                self.model = ""
            self.idn = f"BioLogic {self.model} @ {address}"
            self.connected = True
            return True, f"Connected to {self.idn}"
        except Exception as exc:
            return False, f"{type(exc).__name__}: {exc}"

    def _close(self):
        dev, self._device = self._device, None
        if dev is not None and dev.is_connected():
            dev.disconnect()

    def _request_stop(self):
        if self._device is not None and self._device.is_connected():
            self._device.stop_channels([self._ch])

    def select_channel(self, channel: int) -> bool:
        ok = super().select_channel(channel)
        if ok:
            self._ch = channel - 1
        return ok

    # ---- technique set-up --------------------------------------------------
    def set_cv_params(self, start_V, vertex1_V, vertex2_V, scan_rate_mV_s, cycles=1) -> bool:
        params = {'start': start_V, 'end': vertex1_V, 'E2': vertex2_V, 'Ef': start_V,
                  'step': self.CV_STEP_V, 'rate': scan_rate_mV_s / 1000.0,
                  'N_Cycles': max(0, int(cycles) - 1)}
        return self._arm("CV", lambda: self._run_program('CV', params))

    def set_ca_params(self, setpoint_V, duration_s, sampling_rate_Hz=10) -> bool:
        params = {'voltages': [setpoint_V], 'durations': [duration_s],
                  'time_interval': 1.0 / float(sampling_rate_Hz)}
        return self._arm("CA", lambda: self._run_program('CA', params))

    def set_cp_params(self, setpoint_A, duration_s, sampling_rate_Hz=10) -> bool:
        params = {'currents': [setpoint_A], 'durations': [duration_s],
                  'time_interval': 1.0 / float(sampling_rate_Hz)}
        return self._arm("CP", lambda: self._run_program('CP', params))

    def set_eis_params(self, freq_start_Hz, freq_end_Hz, points_per_decade=10,
                       amplitude_V=0.01, bias_V=0.0, mode="PEIS") -> bool:
        if str(mode).upper() != "PEIS":
            return self._unsupported(f"EIS mode {mode}")
        n = max(2, int(round(math.log10(max(freq_start_Hz, freq_end_Hz) /
                                        min(freq_start_Hz, freq_end_Hz)) * points_per_decade)) + 1)
        # 'sweep' is deliberately NOT passed: easy_biologic's own handling of that key is buggy;
        # its default is logarithmic spacing.
        params = {'voltage': bias_V, 'amplitude_voltage': amplitude_V,
                  'initial_frequency': freq_start_Hz, 'final_frequency': freq_end_Hz,
                  'frequency_number': n, 'duration': 1.0}
        return self._arm("EIS", lambda: self._run_program('PEIS', params))

    # ---- running -----------------------------------------------------------
    def _run_program(self, name: str, params: dict):
        import easy_biologic.base_programs as bp
        self._ch = self.current_channel - 1
        prog = getattr(bp, name)(self._device, params, channels=[self._ch])
        self._prog = prog
        self._seen = 0
        prog.on_data(self._on_data)
        prog.run(retrieve_data=True)       # blocks until the channel stops

    def _on_data(self, segment, program):
        rows = program.data[self._ch]
        new, self._seen = rows[self._seen:], len(rows)
        for r in new:
            if hasattr(r, 'process'):      # PEIS rows: process 1 holds the impedance points
                if r.process == 1:
                    with self._lock:
                        self._eis['frequency_Hz'].append(float(r.frequency))
                        self._eis['impedance_modulus_Ohm'].append(float(r.impedance_modulus))
                        self._eis['impedance_phase_raw'].append(float(r.impedance_phase))
                continue
            self._push(t=r.time, v=r.voltage, i=r.current)


# ----------------------------------------------------------------------------
# Zahner  (zahner-potentiostat, SCPI over USB serial)
# ----------------------------------------------------------------------------
class ZahnerWrapper(_RunWrapper):
    """Zahner external potentiostats (PP2x2, PP2xx, ...) via `zahner_potentiostat`.

    Verified from the package source: SCPIDeviceSearcher.searchZahnerDevices /
    selectDevice, SCPIDevice(SerialCommandInterface, SerialDataInterface),
    IDN(), setCoupling, setVoltageParameterRelation, setVoltageParameter,
    setCurrentParameter, setMaximumTimeParameter, setSamplingFrequency,
    setVoltageValue, measurePolarization, measureRampValueInScanRate,
    abortCommand, DataReceiver.getCompleteAndOnlinePoints.
    Over USB/serial (external potentiostats, SCPI) EIS is not available.

    Zahner Zennium workstations are controlled through Thales instead: choose TCP
    and enter the address of the PC running Thales and its "Term" program.
    Source: Zahner `thales_remote` (MIT), connection.py, script_wrapper.py and
    Examples/BasicIntroduction, https://github.com/Zahner-elektrik/Thales-Remote-Python
    Supported there: CA, CP, potentiostatic EIS (CV is saved by Thales on its own
    PC only, so it is not offered here).  Time stamps are this computer's clock.
    CV is composed of consecutive ramp primitives; the vendor documents a short
    dead time after every primitive, so the CV has small gaps at the vertices.
    Global voltage/current limits are applied from the safety panel before each
    run (values passed as V and A).
    """

    supported = ("CV", "LSV", "CA", "CP")

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.manufacturer = "Zahner"
        self._dev = None
        self._z = None        # imported zahner modules
        self._thales = None   # ThalesRemoteScriptWrapper when connected over TCP
        self._term = None

    def _connect_thales(self) -> Tuple[bool, str]:
        if not _have('thales_remote'):
            return False, "thales-remote is not installed (pip install thales-remote)"
        host = str(self.kwargs['ip'])
        try:
            from thales_remote.connection import ThalesRemoteConnection
            from thales_remote.script_wrapper import PotentiostatMode, ThalesRemoteScriptWrapper
            term = ThalesRemoteConnection()
            term.connectToTerm(host)
            self._term = term
            z = ThalesRemoteScriptWrapper(term)
            z.forceThalesIntoRemoteScript()
            self.serial = str(z.getSerialNumber()).strip()
            self.model = str(z.getDeviceName()).strip() or "Zennium"
            self._thales, self._mode = z, PotentiostatMode
            self.supported = ("CA", "CP", "EIS")
            self.idn = f"Zahner {self.model} {self.serial}"
            self.channels = 1
            self.connected = True
            return True, f"Connected to {self.idn} via Thales at {host}"
        except Exception as exc:
            self._close()
            return False, f"Thales at {host}: {type(exc).__name__}: {exc}"

    # ---- Thales runs ------------------------------------------------------
    def _thales_hold(self, galvanostatic: bool, setpoint: float, duration_s: float, rate_Hz: float):
        z = self._thales
        z.setPotentiostatMode(self._mode.POTMODE_GALVANOSTATIC if galvanostatic
                              else self._mode.POTMODE_POTENTIOSTATIC)
        if galvanostatic:
            z.setCurrent(setpoint)
        else:
            z.setPotential(setpoint)
        period = 1.0 / rate_Hz if rate_Hz > 0 else 1.0
        try:
            z.enablePotentiostat()
            start = time.monotonic()
            while not self._stop_requested:
                t = time.monotonic() - start
                if t > duration_s:
                    break
                self._push(t=t, v=z.getPotential(), i=z.getCurrent())
                time.sleep(max(0.0, period - (time.monotonic() - start - t)))
        finally:
            z.disablePotentiostat()

    def _thales_eis(self, frequencies, amplitude_V: float, bias_V: float):
        z = self._thales
        z.setPotentiostatMode(self._mode.POTMODE_POTENTIOSTATIC)
        z.setPotential(bias_V)
        z.setAmplitude(amplitude_V)
        try:
            z.enablePotentiostat()
            for f in frequencies:
                if self._stop_requested:
                    break
                bad, why = self._limit_violation(z.getPotential(), z.getCurrent())
                if bad:
                    self.safety_violation, self.violation_reason = True, why
                    break
                value = z.getImpedance(float(f))
                with self._lock:
                    self._eis['frequency_Hz'].append(float(f))
                    self._eis['impedance_real_Ohm'].append(float(value.real))
                    self._eis['impedance_imag_Ohm'].append(float(value.imag))
                    self._eis['impedance_modulus_Ohm'].append(float(abs(value)))
        finally:
            z.disablePotentiostat()

    def set_eis_params(self, freq_start_Hz, freq_end_Hz, points_per_decade=10,
                       amplitude_V=0.01, bias_V=0.0, mode="PEIS") -> bool:
        if self._thales is None:
            return self._unsupported("EIS")
        if str(mode).upper() != "PEIS":
            return self._unsupported(f"{mode} (only PEIS)")
        if min(freq_start_Hz, freq_end_Hz) <= 0 or points_per_decade < 1:
            self.last_error = "Frequencies must be positive and points per decade at least 1"
            return False
        n = int(round(abs(math.log10(freq_start_Hz / freq_end_Hz)) * points_per_decade)) + 1
        freqs = np.logspace(math.log10(freq_start_Hz), math.log10(freq_end_Hz), n)
        return self._arm("EIS", lambda: self._thales_eis(freqs, amplitude_V, bias_V))

    def connect(self) -> Tuple[bool, str]:
        if self.kwargs.get('ip'):
            return self._connect_thales()
        if not _have('zahner_potentiostat'):
            return False, "zahner-potentiostat is not installed (pip install zahner-potentiostat)"
        import builtins
        original_input = builtins.input

        def _no_prompt(*_a, **_k):
            raise RuntimeError("The device firmware is older than this zahner-potentiostat "
                               "package requires; update it with Zahner's updater tool")
        try:
            from zahner_potentiostat.scpi_control.searcher import SCPIDeviceSearcher
            from zahner_potentiostat.scpi_control.serial_interface import (
                SerialCommandInterface, SerialDataInterface)
            from zahner_potentiostat.scpi_control import control as zc
            from zahner_potentiostat.scpi_control.datareceiver import TrackTypes
            searcher = SCPIDeviceSearcher()
            serials = searcher.searchZahnerDevices()
            if not serials:
                return False, "No Zahner device found"
            cmd_port, data_port = searcher.selectDevice(serials[0])
            builtins.input = _no_prompt     # the library calls input() on a firmware mismatch
            try:
                dev = zc.SCPIDevice(SerialCommandInterface(cmd_port),
                                    SerialDataInterface(data_port),
                                    enablePackageUpdateWarning=False)
            finally:
                builtins.input = original_input
            idn = dev.IDN()
            self._dev = dev
            self._z = {'zc': zc, 'TrackTypes': TrackTypes}
            parts = [p.strip() for p in idn.split(',')]
            self.model = parts[1] if len(parts) > 1 else ""
            self.serial = parts[2] if len(parts) > 2 else ""
            self.idn = idn
            self.channels = 1
            self.connected = True
            extra = f" (first of {len(serials)} devices)" if len(serials) > 1 else ""
            return True, f"Connected to Zahner {self.model} {self.serial}{extra}"
        except SystemExit:
            return False, "Zahner library requested exit (firmware mismatch)"
        except Exception as exc:
            return False, f"{type(exc).__name__}: {exc}"
        finally:
            builtins.input = original_input

    def _close(self):
        dev, self._dev = self._dev, None
        if dev is not None:
            dev.close()
        term, self._term = self._term, None
        self._thales = None
        if term is not None:
            if self._thread is not None and self._thread is not threading.current_thread():
                self._thread.join(timeout=30)     # let the run switch the potentiostat off
            term.disconnectFromTerm()

    def _request_stop(self):
        # Thales runs poll _stop_requested and switch the potentiostat off themselves
        if self._dev is not None:
            self._dev.abortCommand()

    # ---- limits ------------------------------------------------------------
    def _apply_limits(self):
        d, lim = self._dev, self.safety_limits
        steps = (('setMaximumVoltageGlobal', lim['v_max']), ('setMinimumVoltageGlobal', lim['v_min']),
                 ('setMaximumCurrentGlobal', lim['i_max']), ('setMinimumCurrentGlobal', -lim['i_max']),
                 ('setGlobalVoltageCheckEnabled', True), ('setGlobalCurrentCheckEnabled', True))
        for name, value in steps:
            try:
                getattr(d, name)(value)
            except Exception as exc:
                self.warnings.append(f"{name}({value}) failed: {exc}")

    # ---- technique set-up --------------------------------------------------
    def set_ca_params(self, setpoint_V, duration_s, sampling_rate_Hz=10) -> bool:
        if self._thales is not None:
            return self._arm("CA", lambda: self._thales_hold(False, setpoint_V, duration_s, sampling_rate_Hz))

        def job():
            zc, d = self._z['zc'], self._dev
            self._apply_limits()
            d.setCoupling("pot")
            d.setVoltageParameterRelation(zc.RELATION.ZERO)
            d.setVoltageParameter(setpoint_V)
            d.setMaximumTimeParameter(duration_s)
            d.setSamplingFrequency(float(sampling_rate_Hz))
            d.measurePolarization()
        return self._arm("CA", job)

    def set_cp_params(self, setpoint_A, duration_s, sampling_rate_Hz=10) -> bool:
        if self._thales is not None:
            return self._arm("CP", lambda: self._thales_hold(True, setpoint_A, duration_s, sampling_rate_Hz))

        def job():
            d = self._dev
            self._apply_limits()
            d.setCoupling("gal")
            d.setCurrentParameter(setpoint_A)
            d.setMaximumTimeParameter(duration_s)
            d.setSamplingFrequency(float(sampling_rate_Hz))
            d.measurePolarization()
        return self._arm("CP", job)

    def _ramps(self, start_V, targets, scan_rate_mV_s):
        zc, d = self._z['zc'], self._dev
        self._apply_limits()
        d.setCoupling("pot")
        d.setVoltageParameterRelation(zc.RELATION.ZERO)
        d.setVoltageValue(start_V)
        for target in targets:
            if self._stop_requested:
                break
            d.measureRampValueInScanRate(target, scan_rate_mV_s / 1000.0)

    def set_lsv_params(self, start_V, end_V, scan_rate_mV_s) -> bool:
        if self._thales is not None:
            return self._unsupported("LSV")
        return self._arm("LSV", lambda: self._ramps(start_V, [end_V], scan_rate_mV_s))

    def set_cv_params(self, start_V, vertex1_V, vertex2_V, scan_rate_mV_s, cycles=1) -> bool:
        if self._thales is not None:
            return self._unsupported("CV")
        targets = [vertex1_V, vertex2_V] * int(cycles) + [start_V]
        return self._arm("CV", lambda: self._ramps(start_V, targets, scan_rate_mV_s))

    # ---- data --------------------------------------------------------------
    def start(self) -> bool:
        if self._dev is not None and self._dev.getDataReceiver() is not None:
            self._dev.getDataReceiver().deletePoints()
        return super().start()

    def fetch_data(self) -> Dict:
        if self._thales is not None:
            return super().fetch_data()
        rx = self._dev.getDataReceiver() if self._dev is not None else None
        if rx is None:
            return {}
        try:
            pts = rx.getCompleteAndOnlinePoints()
            tt = self._z['TrackTypes']
            out = {}
            for key, track in (('time_s', tt.TIME), ('voltage_V', tt.VOLTAGE), ('current_A', tt.CURRENT)):
                vals = pts.get(track.toString())
                if vals:
                    out[key] = np.asarray(vals, dtype=float)
            n = min((len(v) for v in out.values()), default=0)
            out = {k: v[:n] for k, v in out.items()}
            if n and not self.safety_violation:
                bad, why = self._limit_violation(out.get('voltage_V', [None])[-1] if 'voltage_V' in out else None,
                                                 out.get('current_A', [None])[-1] if 'current_A' in out else None)
                if bad:
                    self.safety_violation, self.violation_reason = True, why
                    self._stop_requested = True
                    self._request_stop()
            return out
        except Exception as exc:
            self.last_error = f"{type(exc).__name__}: {exc}"
            return {}

    def fetch_temperature(self) -> Optional[float]:
        if self._dev is None or self._running:
            return None
        try:
            return float(self._dev.getTemperature())
        except Exception:
            return None


# ----------------------------------------------------------------------------
# Arbin  (pycti-arbin: Arbin CTI over TCP, schedule based)
# ----------------------------------------------------------------------------
class ArbinWrapper(_RunWrapper):
    """Arbin battery cyclers via `pycti-arbin` (import name: pyctiarbin).

    Verified from the package source: CyclerInterface(config, env_path) logs in
    with ARBIN_CTI_USERNAME / ARBIN_CTI_PASSWORD read from a .env file (never
    typed into this program); ChannelInterface(config).assign_schedule(),
    start_test(), stop_test(), read_channel_status() with keys status,
    test_time_s, voltage_v, current_a, charge_capacity_ah.
    An Arbin channel runs a SCHEDULE built in Arbin's own software, so the CV/CA/
    CP/EIS/CCCV parameter panels do not apply: choose the schedule and test name
    with the 📄 button, then press Start.
    Source: BattGenie pycti (MIT), https://github.com/BattGenie/pycti - its README
    says the CyclerInterface port is generally 9031 and the ChannelInterface port
    generally 7031; 7031 is used only when no port is entered (try ip:9031 if the
    connection fails).  The .env path may be given with the 'env_path' kwarg
    (default: .env in the working directory).
    """

    program_kind = 'schedule'
    supported = ("Arbin schedule run",)
    DEFAULT_PORT = 7031
    _ENDED = {'Idle', 'Finished', 'Empty', 'Error', 'Unsafe', 'Idle from MCU'}
    POLL_S = 1.0

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.manufacturer = "Arbin"
        self._cycler = None
        self._chan = None
        self._schedule = ""
        self._test = ""
        self._cfg = None
        self._env = kwargs.get('env_path', os.path.join(os.getcwd(), '.env'))
        self._last_poll = 0.0
        self._io = threading.RLock()     # the stop button and the poll share one socket

    def connect(self) -> Tuple[bool, str]:
        if not _have('pyctiarbin'):
            return False, "pycti-arbin is not installed (pip install pycti-arbin)"
        ip = self.kwargs.get('ip')
        if not ip:
            return False, "Arbin needs the host PC's IP address: choose TCP and enter it"
        try:
            from pyctiarbin import CyclerInterface
            self._cfg = {'ip_address': str(ip), 'port': int(self.kwargs.get('port', self.DEFAULT_PORT))}
            self._cycler = CyclerInterface(self._cfg, self._env)   # TCP connect + login (asserts)
            self.channels = int(self._cycler.get_num_channels())
            self.idn = f"Arbin CTI @ {ip}:{self._cfg['port']}"
            self.model = "CTI"
            self.connected = True
            return True, f"Connected to {self.idn} ({self.channels} channels)"
        except AssertionError:
            return False, ("Arbin TCP connection or login failed (check IP/port, that the CTI "
                           "server is running, and the credentials in " + self._env + ")")
        except Exception as exc:
            return False, f"{type(exc).__name__}: {exc}"

    def _close(self):
        self._cycler = None
        self._chan = None

    def set_schedule(self, schedule_name: str, test_name: str) -> bool:
        if not schedule_name or not test_name:
            self.last_error = "Schedule name and test name are both required"
            return False
        self._schedule, self._test = schedule_name, test_name
        return self._arm(f"Schedule {schedule_name}", self._run_schedule)

    def _channel_interface(self):
        from pyctiarbin import ChannelInterface
        cfg = dict(self._cfg, channel=self.current_channel,
                   schedule_name=self._schedule, test_name=self._test)
        return ChannelInterface(cfg, self._env)

    def _run_schedule(self):
        self._chan = self._channel_interface()
        with self._io:
            accepted = self._chan.start_test()
        if not accepted:
            raise RuntimeError("Arbin refused to start the test (see log; name already used? "
                               "channel busy?)")
        started = time.time()
        while not self._stop_requested:
            with self._io:
                st = self._chan.read_channel_status() or {}
            label = st.get('status')
            self._sample(st)
            if label in self._ENDED and time.time() - started > 5.0:
                break
            time.sleep(self.POLL_S)

    def _sample(self, st: dict):
        if 'voltage_v' in st:
            self._push(t=st.get('test_time_s'), v=st.get('voltage_v'), i=st.get('current_a'),
                       q=st.get('charge_capacity_ah'))

    def _request_stop(self):
        with self._io:
            chan = self._chan or self._channel_interface()
            stopped = chan.stop_test()
        if not stopped:
            raise RuntimeError("Arbin did not confirm the stop")

    def start(self) -> bool:
        if not self._schedule:
            self.last_error = "Choose the schedule and test name with the 📄 button first"
            return False
        return super().start()


# ----------------------------------------------------------------------------
# Ivium  (pyvium, IviumSoft driver DLL, Windows only)
# ----------------------------------------------------------------------------
class IviumWrapper(_RunWrapper):
    """Ivium potentiostats via `pyvium` (needs IviumSoft running, Windows only).

    Verified from the package source: Pyvium.open_driver(), get_device_status(),
    connect_device(), load/start/abort_method(), get_available_data_points_number(),
    get_data_point() (1-based), close_driver().  Experiments are IviumSoft method
    files (.imf) made in IviumSoft: choose one with the 📄 button.
    Source: pyvium (Apache-2.0), get_data_point documentation and the bundled
    Ivium header IVIUM_remdriver.h; Ivium product note
    https://www.ivium.com/wp-content/uploads/2017/05/Product_note_Ivium_labview_driver_1-0.pdf
    Live data: LSV/CV methods return (E, I, 0) per point, transient methods
    (time, I/E, 0) and impedance methods (Z1, Z2, frequency).  A non-zero third
    value is stored as impedance; otherwise the first two values are voltage and
    current, which is correct for LSV/CV methods only.  Current is taken as A.
    """

    program_kind = 'file'
    supported = ("IviumSoft .imf method run (live mapping valid for LSV/CV and impedance)",)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.manufacturer = "Ivium"
        self._pv = None
        self._method = ""

    def connect(self) -> Tuple[bool, str]:
        if not IS_WINDOWS:
            return False, "Ivium control uses the IviumSoft DLL and runs on Windows only"
        if not _have('pyvium'):
            return False, "pyvium is not installed (pip install pyvium)"
        try:
            from pyvium import Pyvium
            Pyvium.open_driver()                  # raises if IviumSoft is not running
            code, label = Pyvium.get_device_status()
            if code == 0:
                Pyvium.connect_device()
                code, label = Pyvium.get_device_status()
            if code not in (1, 2):
                Pyvium.close_driver()
                return False, f"Ivium device not available (status {code}: {label})"
            self._pv = Pyvium
            try:
                self.serial = str(Pyvium.get_device_serial_number())
            except Exception:
                self.serial = ""
            self.model = "Ivium"
            self.idn = f"Ivium {self.serial}".strip()
            self.channels = 1
            self.connected = True
            return True, f"Connected to {self.idn} ({label})"
        except Exception as exc:
            return False, f"{type(exc).__name__}: {exc}"

    def _close(self):
        pv, self._pv = self._pv, None
        if pv is not None:
            pv.close_driver()

    def set_method_file(self, path: str) -> bool:
        if not path or not path.lower().endswith('.imf') or not os.path.isfile(path):
            self.last_error = "Choose an existing IviumSoft method file (.imf)"
            return False
        self._method = path
        return self._arm(f"Method {os.path.basename(path)}", self._run_method)

    def _run_method(self):
        pv = self._pv
        pv.start_method(self._method)
        n, seen_busy, started = 0, False, time.time()
        while not self._stop_requested:
            code, _ = pv.get_device_status()
            avail = pv.get_available_data_points_number()
            while n < avail:
                n += 1
                e, i, third = pv.get_data_point(n)
                if third:                      # impedance method: (Z1, Z2, frequency)
                    with self._lock:
                        self._eis['frequency_Hz'].append(float(third))
                        self._eis['impedance_real_Ohm'].append(float(e))
                        self._eis['impedance_imag_Ohm'].append(float(i))
                else:
                    self._push(v=e, i=i)
            if code == 2:
                seen_busy = True
            elif code == 1 and (seen_busy or time.time() - started > 5.0):
                break
            time.sleep(0.2)

    def _request_stop(self):
        if self._pv is not None:
            self._pv.abort_method()

    def start(self) -> bool:
        if not self._method:
            self.last_error = "Choose an IviumSoft .imf method file with the 📄 button first"
            return False
        return super().start()


# ----------------------------------------------------------------------------
# Neware  (aurora-neware: Neware BTS API over TCP)
# ----------------------------------------------------------------------------
class _SocketGuard:
    """aurora-neware loops forever if the server closes the socket; raise instead."""

    def __init__(self, sock):
        self._sock = sock

    def recv(self, size):
        data = self._sock.recv(size)
        if not data:
            raise ConnectionError("Neware BTS server closed the connection")
        return data

    def __getattr__(self, name):
        return getattr(self._sock, name)


class NewareWrapper(_RunWrapper):
    """Neware cyclers through the BTS server, via `aurora-neware` (Empa, MIT).

    Source: aurora_neware/neware.py (NewareAPI connect/getdevinfo/start/stop/
    inquire), https://github.com/EmpaEconversion/aurora-neware
    Needs BTS 8.0 with its API activated (Help -> Mode settings; Neware may have
    to supply an activation key).  The library logs in with Neware's factory
    default API account, which it has built in.  Default port 502.
    A channel runs a protocol XML made in the BTS software (📄 button); the XML
    path is handed to BTS, so run on the BTS PC or use a path both can open.
    Channels are the pipelines "device-subdevice-channel" in numeric order.
    """

    program_kind = 'neware'
    supported = ("Neware protocol run",)
    DEFAULT_PORT = 502
    _ENDED = {'finish', 'stop', 'protect'}
    POLL_S = 1.0
    START_GRACE_S = 15.0

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.manufacturer = "Neware"
        self._nw = None
        self.pipelines: List[str] = []
        self._protocol = ""
        self._sample_id = ""
        self.pipeline = ""
        self._active = ""
        self._io = threading.RLock()

    def connect(self) -> Tuple[bool, str]:
        if not _have('aurora_neware'):
            return False, "aurora-neware is not installed (pip install aurora-neware)"
        ip = str(self.kwargs.get('ip'))
        port = int(self.kwargs.get('port', self.DEFAULT_PORT))
        try:
            from aurora_neware import NewareAPI
            nw = NewareAPI(ip, port)
            nw.neware_socket.settimeout(10)
            nw.neware_socket = _SocketGuard(nw.neware_socket)
            self._nw = nw
            nw.connect()
            self.pipelines = sorted(nw.channel_map,
                                    key=lambda p: [int(x) if x.isdigit() else 0 for x in p.split('-')])
            if not self.pipelines:
                raise RuntimeError("the BTS server reports no channels")
            self.channels = len(self.pipelines)
            self.model, self.idn = "BTS", f"Neware BTS @ {ip}:{port}"
            self.connected = True
            return True, f"Connected to {self.idn} ({self.channels} channels)"
        except Exception as exc:
            self._close()
            return False, f"Neware {ip}:{port}: {type(exc).__name__}: {exc}"

    def _close(self):
        nw, self._nw = self._nw, None
        if nw is not None:
            nw.disconnect()

    def default_pipeline(self, channel: int) -> str:
        return self.pipelines[channel - 1] if 1 <= channel <= len(self.pipelines) else ""

    def set_protocol(self, xml_path: str, sample_id: str, pipeline: str) -> bool:
        if not (xml_path and xml_path.lower().endswith('.xml') and os.path.isfile(xml_path)):
            self.last_error = "Choose an existing BTS protocol file (.xml)"
            return False
        if pipeline not in self.pipelines:
            self.last_error = f"Unknown channel {pipeline!r} (e.g. {self.default_pipeline(1)})"
            return False
        if not sample_id or any(c in sample_id for c in '<>"&'):
            self.last_error = 'A sample ID without < > " & is required'
            return False
        self._protocol, self._sample_id, self.pipeline = xml_path, sample_id, pipeline
        return self._arm(f"Protocol {os.path.basename(xml_path)} on {pipeline}", self._run_protocol)

    def _run_protocol(self):
        pid = self._active = self.pipeline
        with self._io:
            reply = self._nw.start(pid, self._sample_id, self._protocol)
        if not reply or reply[0].get('start') != 'ok':
            raise RuntimeError(f"Neware did not start the job: {reply}")
        began, seen_working = time.monotonic(), False
        while not self._stop_requested:
            with self._io:
                rec = self._nw.inquire(pid)[pid]
            state = rec.get('workstatus')
            seen_working = seen_working or state == 'working'
            v, i = rec.get('voltage'), rec.get('current')
            elapsed = time.monotonic() - began
            if state == 'working' and isinstance(v, (int, float)) and isinstance(i, (int, float)):
                self._push(t=elapsed, v=v, i=i)          # host clock; V and A
            if state in self._ENDED and (seen_working or elapsed > self.START_GRACE_S):
                if state == 'protect':
                    self.warnings.append("channel ended in protection state")
                    self.last_error = "Neware channel went into protection"
                elif not seen_working:
                    self.last_error = f"the channel never started working (state {state!r})"
                break
            time.sleep(self.POLL_S)

    def _request_stop(self):
        pid = self._active or self.pipeline
        with self._io:
            reply = self._nw.stop(pid)
        if not reply or reply[0].get('stop') != 'ok':
            raise RuntimeError(f"Neware did not confirm the stop: {reply}")


# ----------------------------------------------------------------------------
# Maccor  (pymacnet: MacNet over TCP)
# ----------------------------------------------------------------------------
class MaccorWrapper(_RunWrapper):
    """Maccor cyclers via `pymacnet` (BattGenie, MIT).

    Source: pymacnet/cycler_interface.py and channel_interface.py,
    https://github.com/BattGenie/pymacnet
    Ports: JSON 57570 (or ip:port), binary 57560.  The channel runs a test
    procedure that exists on the Maccor PC: enter it with the 📄 button.  The
    safety panel limits are sent as the channel's safety limits.
    """

    program_kind = 'maccor'
    supported = ("Maccor procedure run",)
    JSON_PORT, BIN_PORT = 57570, 57560
    _ENDED = {'Available', 'Completed', 'Problem', 'Reset', 'PWR Fail', 'ShutDown'}
    POLL_S = 1.0
    START_GRACE_S = 15.0

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.manufacturer = "Maccor"
        self._cfg = None
        self._chan = None
        self._procedure = ""
        self._test = ""
        self._c_rate_ah = 1.0
        self._io = threading.RLock()

    def connect(self) -> Tuple[bool, str]:
        if not _have('pymacnet'):
            return False, "pymacnet is not installed (pip install pymacnet)"
        ip = str(self.kwargs.get('ip'))
        cfg = {'server_ip': ip, 'json_msg_port': int(self.kwargs.get('port', self.JSON_PORT)),
               'bin_msg_port': self.BIN_PORT, 'msg_buffer_size_bytes': 1024}
        try:
            from pymacnet import CyclerInterface
            self.channels = int(CyclerInterface(cfg).get_num_channels())
            self._cfg = cfg
            self.model, self.idn = "MacNet", f"Maccor MacNet @ {ip}:{cfg['json_msg_port']}"
            self.connected = True
            return True, f"Connected to {self.idn} ({self.channels} channels)"
        except (AssertionError, TypeError):
            return False, f"Maccor: no MacNet reply from {ip}:{cfg['json_msg_port']}/{self.BIN_PORT}"
        except Exception as exc:
            return False, f"{type(exc).__name__}: {exc}"

    def _close(self):
        self._chan = None

    def set_procedure(self, procedure: str, test_name: str, c_rate_ah: float) -> bool:
        if not procedure or not test_name:
            self.last_error = "Procedure name and a unique test name are both required"
            return False
        if not c_rate_ah > 0:
            self.last_error = "C-rate capacity (Ah) must be positive"
            return False
        self._procedure, self._test, self._c_rate_ah = procedure, test_name, float(c_rate_ah)
        return self._arm(f"Procedure {procedure}", self._run_procedure)

    def _channel_interface(self):
        from pymacnet import ChannelInterface
        lim = self.safety_limits
        power = max(abs(lim['v_max']), abs(lim['v_min'])) * abs(lim['i_max'])
        cfg = dict(self._cfg, channel=self.current_channel,
                   test_name=self._test, test_procedure=self._procedure, c_rate_ah=self._c_rate_ah,
                   v_max_safety_limit_v=lim['v_max'], v_min_safety_limit_v=lim['v_min'],
                   i_max_safety_limit_a=abs(lim['i_max']), i_min_safety_limit_a=abs(lim['i_max']),
                   power_safety_limit_chg_w=power, power_safety_limit_dsg_w=power,
                   v_max_v=lim['v_max'], v_min_v=lim['v_min'],
                   data_record_time_s=0, data_record_voltage_delta_vbys=0,
                   data_record_current_delta_abys=0)
        return ChannelInterface(cfg)

    def _run_procedure(self):
        from pymacnet.messages import status_dictionary
        with self._io:
            self._chan = chan = self._channel_interface()
            accepted = chan.start_test_with_procedure()
        if not accepted:
            raise RuntimeError("Maccor did not start the test (see log: channel busy, "
                               "test name used, or procedure not found)")
        began, seen_active = time.monotonic(), False
        while not self._stop_requested:
            with self._io:
                st = chan.read_channel_status()
            if not st:
                raise RuntimeError("no status reply from Maccor")
            label = status_dictionary.get(st.get('Stat'), str(st.get('Stat')))
            seen_active = seen_active or label == 'Active'
            if seen_active and 'Voltage' in st:
                self._push(t=st.get('TestTime'), v=st.get('Voltage'), i=st.get('Current'))
            if label in self._ENDED and (seen_active or time.monotonic() - began > self.START_GRACE_S):
                if label not in ('Completed', 'Available'):
                    self.last_error = f"Maccor channel status: {label}"
                elif not seen_active:
                    self.last_error = f"the test never became active (status {label})"
                break
            time.sleep(self.POLL_S)

    def _request_stop(self):
        with self._io:
            chan = self._chan or self._channel_interface()
            stopped = chan.reset_channel()
        if not stopped:
            raise RuntimeError("Maccor did not confirm the stop")

    def start(self) -> bool:
        if not self._procedure:
            self.last_error = "Enter the procedure and test name with the 📄 button first"
            return False
        return super().start()


# ----------------------------------------------------------------------------
# CH Instruments  (hardpotato: macro run by CHI's own software)
# ----------------------------------------------------------------------------
class CHIWrapper(_RunWrapper):
    """CH Instruments potentiostats through CHI's Windows software.

    Source: hardpotato (GPL-3), potentiostat.py (`"chi.exe" /runmacro:"file.mcr"`),
    chi760e/chi1205b/chi601e/chi1242b.py (macro text) and load_data.py,
    https://github.com/jrlLAB/hardpotato
    Choose "Serial" and enter the full path of the CHI program (e.g.
    C:\\CHI\\chi760e.exe).  Data arrive when the run ends, not live.  The current
    sensitivity is the decade at or above the safety panel's current limit (at
    most 0.1 A/V).  hardpotato reverses CHI's current sign.  STOP ends the CHI
    program; whether that switches the cell off has not been verified.
    """

    supported = ("CV", "LSV", "CA")
    MODELS = ('760e', '1205b', '601e', '1242b')

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.manufacturer = "CHI"
        self._exe = ""
        self._tech = None
        self._proc = None
        self.folder = kwargs.get('folder', "")

    def connect(self) -> Tuple[bool, str]:
        if not IS_WINDOWS:
            return False, "CHI control runs CHI's Windows software, so it needs Windows"
        if not _have('hardpotato'):
            return False, "hardpotato is not installed (pip install hardpotato)"
        path = str(self.kwargs.get('port', '')).strip().strip('"')
        if not os.path.isfile(path):
            return False, f"CHI program not found: {path!r}"
        found = [m for m in self.MODELS if m in path.lower()]
        if not found:
            return False, ("The path does not name a supported model (chi760e, chi1205b, "
                           "chi601e, chi1242b)")
        try:
            self._tech = importlib.import_module(f"hardpotato.chi{found[-1]}")
        except Exception as exc:
            return False, f"{type(exc).__name__}: {exc}"
        self._exe = path
        self.model = f"CHI{found[-1]}"
        self.idn = f"{self.model} software"
        self.channels = 1
        self.connected = True
        return True, (f"{self.model} program found; the instrument itself is contacted "
                      "only when a run starts")

    def _sensitivity(self) -> float:
        limit = abs(self.safety_limits['i_max']) or 0.1
        return min(0.1, max(1e-12, 10.0 ** math.ceil(math.log10(limit))))

    def _run_macro(self, technique: str, args: tuple):
        import tempfile
        from hardpotato import load_data
        folder = self.folder or tempfile.mkdtemp(prefix="chi_")
        name = f"{technique.lower()}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        model = self.model.lower()
        macro = getattr(self._tech, technique)(*args, self._sensitivity(), folder, name,
                                               name, self._exe)
        macro_path = f"{folder}/{name}.mcr"
        with open(macro_path, 'wb') as fh:
            fh.write(macro.text.encode('ascii'))
        if self._stop_requested:
            return
        self._proc = subprocess.Popen(f'"{self._exe}" /runmacro:"{macro_path}"')
        try:
            while self._proc.poll() is None:
                time.sleep(0.2)
        finally:
            self._proc = None
        if self._stop_requested:
            return
        if not os.path.isfile(f"{folder}/{name}.txt"):
            raise RuntimeError(f"CHI software wrote no data file in {folder} (check the "
                               "instrument connection in the CHI program)")
        data = getattr(load_data, technique)(name + '.txt', folder, model)
        x = np.ravel(data.t if technique == 'CA' else data.E)
        current = np.asarray(data.i, dtype=float)
        current = current[:, 0] if current.ndim == 2 else np.ravel(current)
        if not len(x):
            raise RuntimeError(f"no data found in {folder}/{name}.txt")
        for a, b in zip(x, current):
            if technique == 'CA':
                self._push(t=a, i=b)
            else:
                self._push(v=a, i=b)

    def set_cv_params(self, start_V, vertex1_V, vertex2_V, scan_rate_mV_s, cycles=1) -> bool:
        args = (start_V, vertex1_V, vertex2_V, start_V, scan_rate_mV_s / 1000.0, 0.001, int(cycles))
        return self._arm("CV", lambda: self._run_macro("CV", args))

    def set_lsv_params(self, start_V, end_V, scan_rate_mV_s) -> bool:
        args = (start_V, end_V, scan_rate_mV_s / 1000.0, 0.001)
        return self._arm("LSV", lambda: self._run_macro("LSV", args))

    def set_ca_params(self, setpoint_V, duration_s, sampling_rate_Hz=10) -> bool:
        if not sampling_rate_Hz > 0:
            self.last_error = "Sampling rate must be positive"
            return False
        args = (setpoint_V, 1.0 / sampling_rate_Hz, duration_s)
        return self._arm("CA", lambda: self._run_macro("CA", args))

    def _request_stop(self):
        proc = self._proc
        if proc is not None:
            proc.terminate()


# ----------------------------------------------------------------------------
# Gamry: cyclic voltammetry through ToolkitPy
# ----------------------------------------------------------------------------
GAMRY_WORKER = r'''
# Runs inside Gamry's own 32-bit Python 3.7 (keep it 3.7 compatible).
import csv, json, os, sys, time
import toolkitpy as tkp

job = json.load(open(sys.argv[1]))
tkp.toolkitpy_init("scientific_toolkit_cv.py")
pstats = tkp.enum_sections()
if not pstats:
    sys.exit("no Gamry potentiostat found")
if job.get("probe"):
    print(str(pstats[0]))
    sys.exit(0)
pstat = tkp.Pstat(pstats[0])
e0, e1, e2, rate = job["start"], job["v1"], job["v2"], job["rate"]
signal = pstat.signal_r_up_dn([e0, e1, e2, e0], [rate] * 3, [0, 0, 0], 0.002, job["cycles"], tkp.PSTATMODE)
pstat.set_signal_r_up_dn(signal)
pstat.init_signal()
curve = tkp.RcvCurve(pstat, 250000)


def column(names, wanted):
    for name in names:
        if name.lower() in wanted:
            return name
    sys.exit("unknown ToolkitPy data columns: " + ", ".join(names))


def save(data):
    names = data.dtype.names
    with open(job["out"], "w", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(names)
        writer.writerows([[row[n] for n in names] for row in data])


data = None
try:
    pstat.set_cell(True)
    curve.run(True)
    while curve.running():
        time.sleep(0.2)
        data = curve.acq_data()
        if len(data):
            names = data.dtype.names
            v = float(data[-1][column(names, ("vf",))])
            i = float(data[-1][column(names, ("im",))])
            if v > job["v_max"] or v < job["v_min"] or abs(i) > job["i_max"]:
                print("SAFETY", v, i)
                break
        if os.path.exists(job["stop"]):
            break
finally:
    pstat.set_cell(False)
data = curve.acq_data()
save(data)
'''


class GamryWrapper(_RunWrapper):
    """Gamry potentiostats (Interface / Reference), cyclic voltammetry only.

    Source: Gamry, "Electrochemistry ToolkitPy" brochure Rev. 1.0 (11/4/2024),
    https://www.gamry.com/assets/uploads/ToolKitPy-Brochure_final.pdf
    ToolkitPy runs in the 32-bit Python 3.7 that Gamry's Software Suite installs, so the run is a
    separate process of that Python: choose "Serial" and enter the full path of its python.exe.
    The brochure does not list the data column names; Vf and Im (as in Gamry's .DTA files) are
    expected, and the run stops with the cell off if they differ. Data arrive when the run ends.
    Not tested on an instrument.
    """

    supported = ("CV",)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.manufacturer = "Gamry"
        self._python = ""
        self._stop_file = ""

    def _prepare(self, job):
        import json, tempfile
        folder = tempfile.mkdtemp(prefix="gamry_")
        script = os.path.join(folder, "gamry_cv.py")
        with open(script, "w") as fh:
            fh.write(GAMRY_WORKER)
        job = dict(job, stop=os.path.join(folder, "stop"), out=os.path.join(folder, "cv.csv"))
        with open(os.path.join(folder, "job.json"), "w") as fh:
            json.dump(job, fh)
        return [self._python, script, os.path.join(folder, "job.json")], job

    def connect(self) -> Tuple[bool, str]:
        if not IS_WINDOWS:
            return False, "Gamry ToolkitPy needs Windows"
        self._python = str(self.kwargs.get('port', '')).strip().strip('"')
        if not os.path.isfile(self._python):
            return False, f"Gamry's python.exe not found: {self._python!r}"
        try:
            done = subprocess.run(self._prepare({"probe": True})[0], capture_output=True, text=True, timeout=60)
        except Exception as exc:
            return False, f"{type(exc).__name__}: {exc}"
        if done.returncode:
            return False, (done.stderr or done.stdout).strip()[-300:]
        self.idn = self.model = f"Gamry {done.stdout.strip().splitlines()[-1]}"
        self.channels = 1
        self.connected = True
        return True, f"Connected: {self.model} (CV only)"

    def set_cv_params(self, start_V, vertex1_V, vertex2_V, scan_rate_mV_s, cycles=1) -> bool:
        job = {"start": float(start_V), "v1": float(vertex1_V), "v2": float(vertex2_V),
               "rate": scan_rate_mV_s / 1000.0, "cycles": int(cycles)}
        return self._arm("CV", lambda: self._run_cv(job))

    def _run_cv(self, job):
        import csv
        limits = {k: self.safety_limits[k] for k in ("v_max", "v_min", "i_max")}
        command, job = self._prepare(dict(job, **limits))
        self._stop_file = job["stop"]
        if self._stop_requested:
            return
        done = subprocess.run(command, capture_output=True, text=True)
        self._stop_file = ""
        if done.returncode:
            raise RuntimeError((done.stderr or done.stdout).strip()[-300:])
        with open(job["out"], newline="") as fh:
            rows = csv.DictReader(fh)
            names = {n.lower(): n for n in rows.fieldnames or []}
            if "vf" not in names or "im" not in names:
                raise RuntimeError(f"unknown ToolkitPy data columns in {job['out']}")
            time_name = names.get("time", names.get("t"))
            for row in rows:
                self._push(t=row[time_name] if time_name else None,
                           v=float(row[names["vf"]]), i=float(row[names["im"]]))

    def _request_stop(self):
        if self._stop_file:
            open(self._stop_file, "w").close()


# ----------------------------------------------------------------------------
# File-import-only instruments
# ----------------------------------------------------------------------------
class FileImportOnlyWrapper(EchemInstrumentWrapper):
    """Instruments whose data the toolkit reads from exported/native files only."""

    # Gamry / Neware / Maccor / CHI get this class only when no address or program path is given.
    NOTES = {
        'Gamry': "Gamry: for live cyclic voltammetry choose Serial in the full suite and enter the path "
                 "of Gamry's python.exe. Otherwise import the .DTA file.",
        'Neware': "Neware: for live control choose TCP in the full suite and enter the BTS "
                  "server address. Otherwise import .nda/.ndax files.",
        'CHI': "CH Instruments: for live control choose Serial in the full suite and enter the "
               "path of the CHI program. Otherwise import the text/CSV export.",
        'Maccor': "Maccor: for live control choose TCP in the full suite and enter the MacNet "
                  "server address. Otherwise import exported CSV/XLSX/TXT files.",
    }

    def __init__(self, manufacturer='Generic', **kwargs):
        super().__init__()
        self.manufacturer = manufacturer
        self.last_error = ""

    def connect(self) -> Tuple[bool, str]:
        self.connected = False
        return False, (self.NOTES.get(self.manufacturer, f"{self.manufacturer}: file import only")
                       + " Use the IMPORT button.")

    def _no(self, *_a, **_k) -> bool:
        return False

    set_cv_params = set_lsv_params = set_ca_params = set_cp_params = _no
    set_pulse_params = set_eis_params = set_cccv_params = _no

    def start(self):
        return False


# ============================================================================
# INSTRUMENT FACTORY
# ============================================================================
def create_instrument(manufacturer: str, **kwargs) -> Optional[EchemInstrumentWrapper]:
    mfg = manufacturer.lower()

    if 'biologic' in mfg:
        return BioLogicWrapper(**kwargs)
    if 'palmsens' in mfg:
        return PalmSensWrapper(**kwargs)
    if 'zahner' in mfg:
        return ZahnerWrapper(**kwargs)
    if 'arbin' in mfg:
        return ArbinWrapper(**kwargs)
    if 'ivium' in mfg:
        return IviumWrapper(**kwargs)
    if 'gamry' in mfg:
        return GamryWrapper(**kwargs) if kwargs.get('port') else FileImportOnlyWrapper('Gamry')
    if 'neware' in mfg:
        return NewareWrapper(**kwargs) if kwargs.get('ip') else FileImportOnlyWrapper('Neware')
    if 'maccor' in mfg:
        return MaccorWrapper(**kwargs) if kwargs.get('ip') else FileImportOnlyWrapper('Maccor')
    if mfg.startswith('chi'):
        return CHIWrapper(**kwargs) if kwargs.get('port') else FileImportOnlyWrapper('CHI')
    return None


# ============================================================================
# FILE IMPORT
# ----------------------------------------------------------------------------
# Native formats are read with the libraries that exist for them:
#   .dta          Gamry              -> gamry-parser (>=1.1, polars based)
#   .mpr          BioLogic           -> galvani
#   .nda / .ndax  Neware             -> NewareNDA
#   .pssession    PalmSens           -> pypalmsens (needs its .NET SDK)
#   .csv .txt .xlsx .xls             -> generic column detection (Arbin / Maccor
#                                       exports and anything similar)
# Units are converted to V, A, s, Ah from the unit text found in the file.
# A file that cannot be understood raises ValueError with the reason; nothing
# is guessed.
# ============================================================================
NATIVE_EXTENSIONS = ('.dta', '.mpr', '.nda', '.ndax', '.pssession')
GENERIC_EXTENSIONS = ('.csv', '.txt', '.xlsx', '.xls')
IMPORT_EXTENSIONS = NATIVE_EXTENSIONS + GENERIC_EXTENSIONS


def _unit_factor(text: str, kind: str) -> float:
    """Factor converting a value with unit text `text` (e.g. 'mA', 'Current(mA)')
    to V / A / s / Ah.  Defaults to 1 when no prefix is present."""
    t = (text or "").lower()
    if kind == 'current':
        table = ((r'(?<![a-z])ma(?![a-z])', 1e-3), (r'(?<![a-z])[µμu]a(?![a-z])', 1e-6),
                 (r'(?<![a-z])na(?![a-z])', 1e-9))
    elif kind == 'voltage':
        table = ((r'(?<![a-z])mv(?![a-z])', 1e-3), (r'(?<![a-z])[µμu]v(?![a-z])', 1e-6))
    elif kind == 'time':
        table = ((r'(?<![a-z])ms(?![a-z])', 1e-3), (r'(?<![a-z])min(?![a-z])', 60.0),
                 (r'(?<![a-z])h(?![a-z])', 3600.0))
    else:  # capacity
        table = ((r'(?<![a-z])mah(?![a-z])', 1e-3), (r'(?<![a-z])[µμu]ah(?![a-z])', 1e-6))
    for pattern, factor in table:
        if re.search(pattern, t):
            return factor
    return 1.0


def _pick_column(columns, kind: str, used: set) -> Optional[str]:
    patterns = {
        'time': r'^(test[_ ]?)?time(?!stamp)|^t($|[\s/\(\[_])|^elapsed',
        'voltage': r'volt|potential|^ewe|^<ewe>|^vf($|[\s/\(\[_])|^e($|[\s/\(\[_])|^v($|[\s/\(\[_])',
        'current': r'curr|^<?i>?($|[\s/\(\[_])|^im($|[\s/\(\[_])',
        'capacity': r'capacity',
    }
    rx = re.compile(patterns[kind])
    for col in columns:
        if col in used:
            continue
        name = str(col).strip().lower()
        if kind != 'current' and 'curr' in name:
            continue
        if kind == 'voltage' and ('_ce' in name or 'aux' in name):
            continue
        if rx.search(name):
            used.add(col)
            return col
    return None


def _measurement_from_arrays(path, instrument, model, technique, **arrays) -> 'EchemMeasurement':
    p = Path(path)
    return EchemMeasurement(
        timestamp=arrays.pop('timestamp', None) or datetime.now(), sample_id=p.stem,
        instrument=instrument, instrument_model=model, technique=technique,
        file_source=str(p), **arrays)


def _parse_generic_table(path) -> List['EchemMeasurement']:
    p = Path(path)
    if p.suffix.lower() in ('.xlsx', '.xls'):
        sheets = pd.read_excel(p, sheet_name=None)
    else:
        sheets = {'': pd.read_csv(p, sep=None, engine='python')}
    seen_columns = []
    out = []
    for sheet_name, df in sheets.items():
        used: set = set()
        tcol = _pick_column(df.columns, 'time', used)
        vcol = _pick_column(df.columns, 'voltage', used)
        icol = _pick_column(df.columns, 'current', used)
        qcol = _pick_column(df.columns, 'capacity', used)
        seen_columns.append(f"{sheet_name or p.name}: {list(map(str, df.columns))[:12]}")
        if vcol is None and icol is None:
            continue

        def num(col, kind):
            if col is None:
                return None
            vals = pd.to_numeric(df[col], errors='coerce').to_numpy(dtype=float)
            return vals * _unit_factor(str(col), kind)

        cyc = next((c for c in df.columns if re.search(r'cycle', str(c), re.I)), None)
        cycle_vals = pd.to_numeric(df[cyc], errors='coerce').dropna() if cyc is not None else None
        m = _measurement_from_arrays(
            p, "Imported file", "", "Imported", time_s=num(tcol, 'time'),
            voltage_V=num(vcol, 'voltage'), current_A=num(icol, 'current'),
            capacity_Ah=num(qcol, 'capacity'),
            cycle_number=int(cycle_vals.iloc[-1]) if cycle_vals is not None and len(cycle_vals) else None)
        out.append(m)
        break
    if not out:
        raise ValueError("No voltage or current column recognised. Columns seen: "
                         + "; ".join(seen_columns))
    return out


def _parse_gamry(path) -> List['EchemMeasurement']:
    import gamry_parser
    exp = gamry_parser.read(path)
    t, v, i, freq, zre, zim = [], [], [], [], [], []
    for k in range(exp.curve_count):
        df = exp.curve(k)
        cols = df.columns

        def col(name, kind, bucket):
            if name in cols:
                factor = _unit_factor(str(exp.units.get(name, '')), kind)
                bucket.append(df[name].to_numpy().astype(float) * factor)
        col('T', 'time', t)
        col('Vf', 'voltage', v)
        col('Im', 'current', i)
        col('Freq', 'other', freq)
        col('Zreal', 'other', zre)
        col('Zimag', 'other', zim)

    def cat(parts):
        return np.concatenate(parts) if parts else None
    tag = exp.experiment_type or "DTA"
    scan = getattr(exp, 'scan_rate', None)
    return [_measurement_from_arrays(
        path, "Gamry", str(exp.header.get('PSTAT', '') or ''), tag,
        timestamp=exp.start_time, time_s=cat(t), voltage_V=cat(v), current_A=cat(i),
        frequency_Hz=cat(freq), impedance_real_Ohm=cat(zre), impedance_imag_Ohm=cat(zim),
        scan_rate_mV_s=float(scan) if scan else None,
        cycles=exp.curve_count if tag == 'CV' else None)]


def _parse_biologic_mpr(path) -> List['EchemMeasurement']:
    from galvani import BioLogic
    mpr = BioLogic.MPRfile(str(path))
    data = mpr.data
    names = list(data.dtype.names or ())

    def first(*cands):
        return next((n for n in cands if n in names), None)
    tn = first('time/s')
    vn = first('Ewe/V', '<Ewe>/V', 'Ece/V')
    inn = first('I/mA', '<I>/mA', 'I/A', '<I>/A', 'I/uA', '<I>/uA')
    fn, zr, zi = first('freq/Hz'), first('Re(Z)/Ohm'), first('-Im(Z)/Ohm')
    cyc = first('cycle number')
    if not any((vn, inn, fn)):
        raise ValueError(f"No recognised columns in .mpr; columns: {names[:15]}")
    start = None
    try:
        start = datetime.combine(mpr.startdate, datetime.min.time())
    except Exception:
        pass
    arr = lambda n, kind=None: (np.asarray(data[n], dtype=float) * _unit_factor(n, kind)) if n else None
    return [_measurement_from_arrays(
        path, "BioLogic", "", "mpr", timestamp=start, time_s=arr(tn, 'time'),
        voltage_V=arr(vn, 'voltage'), current_A=arr(inn, 'current'),
        frequency_Hz=arr(fn, 'other'), impedance_real_Ohm=arr(zr, 'other'),
        impedance_imag_Ohm=(-np.asarray(data[zi], dtype=float)) if zi else None,
        cycle_number=int(np.max(data[cyc])) if cyc and len(data[cyc]) else None)]


def _parse_neware(path) -> List['EchemMeasurement']:
    import NewareNDA
    df = NewareNDA.read(str(path))
    required = ('Voltage', 'Current(mA)')
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"NewareNDA output lacks {missing}; columns: {list(df.columns)[:15]}")
    t = None
    if 'Timestamp' in df.columns:
        stamps = pd.to_datetime(df['Timestamp'], errors='coerce')
        t = (stamps - stamps.iloc[0]).dt.total_seconds().to_numpy(dtype=float)
    cyc = int(df['Cycle'].max()) if 'Cycle' in df.columns and len(df) else None
    return [_measurement_from_arrays(
        path, "Neware", "", "Cycler file", time_s=t,
        voltage_V=df['Voltage'].to_numpy(dtype=float),
        current_A=df['Current(mA)'].to_numpy(dtype=float) * 1e-3,
        cycle_number=cyc, cycles=cyc)]


def _parse_palmsens_session(path) -> List['EchemMeasurement']:
    import pypalmsens as ps
    out = []
    for meas in ps.load_session_file(path):
        for curve in meas.curves:
            x, y = curve.x_array, curve.y_array
            t = v = i = None
            for arr in (x, y):
                vals = np.asarray(arr.to_list(), dtype=float)
                if arr.type == 'Time':
                    t = vals
                elif arr.type == 'Potential':
                    v = vals
                elif arr.type == 'Current':
                    i = vals * 1e-6           # CurrentArray is in uA
            out.append(_measurement_from_arrays(
                path, "PalmSens", "", str(meas.title), time_s=t, voltage_V=v, current_A=i))
    if not out:
        raise ValueError("No curves found in session file (impedance-only sessions are not imported)")
    return out


def parse_echem_file(path) -> List['EchemMeasurement']:
    """Read one data file into EchemMeasurement objects (raises ValueError/ImportError)."""
    ext = Path(path).suffix.lower()
    needs = {'.dta': ('gamry_parser', 'gamry-parser'), '.mpr': ('galvani', 'galvani'),
             '.nda': ('NewareNDA', 'NewareNDA'), '.ndax': ('NewareNDA', 'NewareNDA'),
             '.pssession': ('pypalmsens', 'pypalmsens')}
    if ext in needs and not _have(needs[ext][0]):
        raise ImportError(f"{ext} files need the '{needs[ext][1]}' package (pip install {needs[ext][1]})")
    if ext == '.dta':
        return _parse_gamry(path)
    if ext == '.mpr':
        return _parse_biologic_mpr(path)
    if ext in ('.nda', '.ndax'):
        return _parse_neware(path)
    if ext == '.pssession':
        return _parse_palmsens_session(path)
    if ext in GENERIC_EXTENSIONS:
        return _parse_generic_table(path)
    raise ValueError(f"Unsupported file type '{ext}'")


# ============================================================================
# MAIN PLUGIN - COMPACT 800x600 UI
# ============================================================================
class ElectrochemistryUnifiedSuitePlugin:

    def __init__(self, main_app):
        self.app = main_app
        self.window = None
        self.ui_queue = None

        self.deps = DEPS

        # Instruments
        self.current_instrument: Optional[EchemInstrumentWrapper] = None
        self.measurements: List[EchemMeasurement] = []
        self.current_measurement: Optional[EchemMeasurement] = None

        # Thread control
        self.acquisition_active = False
        self.safety_monitor_active = False

        # UI Variables
        self.status_var = tk.StringVar(value="Electrochemistry v1.0 - Ready")
        self.progress_var = tk.DoubleVar(value=0)

        # Manufacturers
        self.manufacturers = [
            "PalmSens", "BioLogic", "Zahner", "Arbin", "Ivium",      # live control
            "Gamry", "Neware", "Maccor", "CHI"      # Gamry: CV only live
        ]

        self._init_ui_vars()

    def _init_ui_vars(self):
        """Initialize all tkinter variables"""
        # Instrument
        self.instrument_var = tk.StringVar()
        self.connection_var = tk.StringVar(value="USB")
        self.address_var = tk.StringVar()
        self.channel_var = tk.IntVar(value=1)
        self.sample_id_var = tk.StringVar(value=f"EC-{datetime.now().strftime('%Y%m%d')}-001")

        # CV
        self.cv_start_var = tk.StringVar(value="0")
        self.cv_vertex1_var = tk.StringVar(value="1")
        self.cv_vertex2_var = tk.StringVar(value="0")
        self.cv_scanrate_var = tk.StringVar(value="100")
        self.cv_cycles_var = tk.StringVar(value="3")

        # LSV
        self.lsv_start_var = tk.StringVar(value="0")
        self.lsv_end_var = tk.StringVar(value="1")
        self.lsv_scanrate_var = tk.StringVar(value="100")

        # CA
        self.ca_setpoint_var = tk.StringVar(value="1")
        self.ca_duration_var = tk.StringVar(value="60")
        self.ca_samplerate_var = tk.StringVar(value="10")

        # CP
        self.cp_setpoint_var = tk.StringVar(value="0.1")
        self.cp_duration_var = tk.StringVar(value="60")
        self.cp_samplerate_var = tk.StringVar(value="10")

        # Pulse
        self.pulse_voltage_var = tk.StringVar(value="1")
        self.pulse_width_var = tk.StringVar(value="100")
        self.pulse_duty_var = tk.StringVar(value="0.5")
        self.pulse_cycles_var = tk.StringVar(value="10")

        # EIS
        self.eis_fstart_var = tk.StringVar(value="100000")
        self.eis_fend_var = tk.StringVar(value="0.1")
        self.eis_ppd_var = tk.StringVar(value="10")
        self.eis_amp_var = tk.StringVar(value="0.01")
        self.eis_bias_var = tk.StringVar(value="0")
        self.eis_mode_var = tk.StringVar(value="PEIS")

        # CCCV
        self.cccv_charge_i_var = tk.StringVar(value="1")
        self.cccv_charge_v_var = tk.StringVar(value="4.2")
        self.cccv_discharge_i_var = tk.StringVar(value="1")
        self.cccv_discharge_v_var = tk.StringVar(value="2.5")
        self.cccv_cycles_var = tk.StringVar(value="10")
        self.cccv_rest_var = tk.StringVar(value="60")

        # Sequence
        self.sequence_steps = []
        self.sequence_cycles_var = tk.StringVar(value="1")

        # Safety
        self.safety_vmax_var = tk.StringVar(value="5")
        self.safety_vmin_var = tk.StringVar(value="-5")
        self.safety_imax_var = tk.StringVar(value="1")
        self.safety_tmax_var = tk.StringVar(value="60")
        self.safety_enabled_var = tk.BooleanVar(value=True)

        # Temperature
        self.temp_enabled_var = tk.BooleanVar(value=False)

        # Parsing
        self.parse_file_var = tk.StringVar(value="No file selected")

    def show_interface(self):
        self.open_window()

    def open_window(self):
        if self.window and self.window.winfo_exists():
            self.window.lift()
            return

        self.window = tk.Toplevel(self.app.root)
        self.window.title("Electrochemistry Suite - live control: PalmSens · BioLogic · Zahner · Arbin · Ivium")
        self.window.geometry("800x600")
        self.window.minsize(780, 580)
        self.window.transient(self.app.root)

        self.ui_queue = ThreadSafeUI(self.window)
        self._build_compact_ui()

        self.window.lift()
        self.window.focus_force()
        self.window.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_compact_ui(self):
        """COMPACT 800x600 UI - All features, no scrolling needed"""

        # ============ HEADER (40px) ============
        header = tk.Frame(self.window, bg="#9b59b6", height=35)
        header.pack(fill=tk.X)
        header.pack_propagate(False)

        tk.Label(header, text="⚡", font=("Arial", 14),
                bg="#9b59b6", fg="white").pack(side=tk.LEFT, padx=5)
        tk.Label(header, text="ELECTROCHEMISTRY UNIFIED", font=("Arial", 11, "bold"),
                bg="#9b59b6", fg="white").pack(side=tk.LEFT)
        tk.Label(header, text="v1.0", font=("Arial", 8),
                bg="#9b59b6", fg="#f1c40f").pack(side=tk.LEFT, padx=5)

        self.status_indicator = tk.Label(header, textvariable=self.status_var,
                                        font=("Arial", 8), bg="#9b59b6", fg="#2ecc71")
        self.status_indicator.pack(side=tk.RIGHT, padx=5)

        # ============ INSTRUMENT TOOLBAR (35px) ============
        toolbar = tk.Frame(self.window, bg="#ecf0f1", height=35)
        toolbar.pack(fill=tk.X)
        toolbar.pack_propagate(False)

        tk.Label(toolbar, text="Instrument:", font=("Arial", 8, "bold"),
                bg="#ecf0f1").pack(side=tk.LEFT, padx=2)

        self.manufacturer_combo = ttk.Combobox(toolbar, textvariable=self.instrument_var,
                                               values=self.manufacturers, width=12)
        self.manufacturer_combo.pack(side=tk.LEFT, padx=2)

        self.connection_combo = ttk.Combobox(toolbar, textvariable=self.connection_var,
                                             values=['USB', 'TCP', 'Serial'], width=6)
        self.connection_combo.pack(side=tk.LEFT, padx=2)

        self.address_entry = ttk.Entry(toolbar, textvariable=self.address_var, width=12)
        self.address_entry.pack(side=tk.LEFT, padx=2)

        tk.Label(toolbar, text="Ch:", font=("Arial", 8, "bold"),
                bg="#ecf0f1").pack(side=tk.LEFT, padx=2)
        self.channel_combo = ttk.Combobox(toolbar, textvariable=self.channel_var,
                                          values=list(range(1, 17)), width=2)
        self.channel_combo.pack(side=tk.LEFT, padx=2)

        self.connect_btn = ttk.Button(toolbar, text="🔌 Connect",
                                      command=self._connect_instrument, width=8)
        self.connect_btn.pack(side=tk.LEFT, padx=2)

        self.conn_indicator = tk.Label(toolbar, text="●", fg="red",
                                       font=("Arial", 10), bg="#ecf0f1")
        self.conn_indicator.pack(side=tk.LEFT, padx=2)

        self.idn_label = tk.Label(toolbar, text="Not connected",
                                  font=("Arial", 7), bg="#ecf0f1", fg="#7f8c8d")
        self.idn_label.pack(side=tk.LEFT, padx=5)

        # ============ TECHNIQUE NOTEBOOK (300px) ============
        self.notebook = ttk.Notebook(self.window)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=3, pady=2)

        self._create_technique_tabs()

        # ============ DATA DISPLAY (120px) ============
        data_frame = tk.Frame(self.window, bg="white", height=120)
        data_frame.pack(fill=tk.X, padx=3, pady=2)
        data_frame.pack_propagate(False)

        columns = ('Time', 'V (V)', 'I (A)', 'Cycle')
        self.data_tree = ttk.Treeview(data_frame, columns=columns, show='headings', height=4)
        for col in columns:
            self.data_tree.heading(col, text=col)
            self.data_tree.column(col, width=70)

        vsb = ttk.Scrollbar(data_frame, orient=tk.VERTICAL, command=self.data_tree.yview)
        self.data_tree.configure(yscrollcommand=vsb.set)
        self.data_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)

        # ============ CONTROL BAR (40px) ============
        ctrl_bar = tk.Frame(self.window, bg="#f8f9fa", height=40)
        ctrl_bar.pack(fill=tk.X)
        ctrl_bar.pack_propagate(False)

        self.start_btn = ttk.Button(ctrl_bar, text="▶ START", command=self._start_experiment,
                                    state='disabled', width=7)
        self.start_btn.pack(side=tk.LEFT, padx=2)

        self.stop_btn = ttk.Button(ctrl_bar, text="⏹ STOP", command=self._stop_experiment,
                                   state='disabled', width=7)
        self.stop_btn.pack(side=tk.LEFT, padx=2)

        self.abort_btn = ttk.Button(ctrl_bar, text="⏸ ABORT", command=self._abort_experiment,
                                    state='disabled', width=7)
        self.abort_btn.pack(side=tk.LEFT, padx=2)

        # Safety status
        tk.Label(ctrl_bar, text="Safety:", font=("Arial", 7, "bold"),
                bg="#f8f9fa").pack(side=tk.LEFT, padx=5)
        self.safety_status_label = tk.Label(ctrl_bar, text="● OK", fg="#2ecc71",
                                           font=("Arial", 7, "bold"), bg="#f8f9fa")
        self.safety_status_label.pack(side=tk.LEFT)

        # Temperature
        tk.Label(ctrl_bar, text="Temp:", font=("Arial", 7, "bold"),
                bg="#f8f9fa").pack(side=tk.LEFT, padx=5)
        self.temp_label = tk.Label(ctrl_bar, text="--°C",
                                   font=("Arial", 7), bg="#f8f9fa")
        self.temp_label.pack(side=tk.LEFT)

        # Send button
        self.send_btn = ttk.Button(ctrl_bar, text="📊 SEND", command=self.send_to_table, width=6)
        self.send_btn.pack(side=tk.RIGHT, padx=2)

        # Import button
        ttk.Button(ctrl_bar, text="📂 IMPORT", command=self._select_files, width=6).pack(side=tk.RIGHT, padx=2)
        ttk.Button(ctrl_bar, text="📄 PROGRAM", command=self._choose_program, width=9).pack(side=tk.RIGHT, padx=2)

        # Progress
        self.progress_bar = ttk.Progressbar(ctrl_bar, variable=self.progress_var,
                                           mode='determinate', length=80)
        self.progress_bar.pack(side=tk.RIGHT, padx=2)

        # Sample counter
        self.sample_counter = tk.Label(ctrl_bar,
                                       text=f"📊 {len(self.measurements)}",
                                       font=("Arial", 7), bg="#f8f9fa")
        self.sample_counter.pack(side=tk.RIGHT, padx=5)

        # ============ STATUS BAR (20px) ============
        status_bar = tk.Frame(self.window, bg="#34495e", height=20)
        status_bar.pack(fill=tk.X, side=tk.BOTTOM)
        status_bar.pack_propagate(False)

        tk.Label(status_bar,
                text="BioLogic · Gamry · PalmSens · Zahner · Neware · Arbin · Maccor · Ivium/CHI",
                font=("Arial", 7), bg="#34495e", fg="white").pack(side=tk.LEFT, padx=5)

    def _create_technique_tabs(self):
        """Create compact technique tabs (4 tabs)"""

        # Tab 1: CV/LSV
        tab1 = tk.Frame(self.notebook, bg="white")
        self.notebook.add(tab1, text="CV/LSV")

        f1 = tk.Frame(tab1, bg="white")
        f1.pack(padx=5, pady=5, fill=tk.X)

        row = 0
        tk.Label(f1, text="Start(V):", font=("Arial", 7), bg="white").grid(row=row, column=0, sticky=tk.W)
        ttk.Entry(f1, textvariable=self.cv_start_var, width=6).grid(row=row, column=1, padx=2)
        tk.Label(f1, text="V1(V):", font=("Arial", 7), bg="white").grid(row=row, column=2, sticky=tk.W, padx=5)
        ttk.Entry(f1, textvariable=self.cv_vertex1_var, width=6).grid(row=row, column=3, padx=2)
        tk.Label(f1, text="V2(V):", font=("Arial", 7), bg="white").grid(row=row, column=4, sticky=tk.W, padx=5)
        ttk.Entry(f1, textvariable=self.cv_vertex2_var, width=6).grid(row=row, column=5, padx=2)

        row += 1
        tk.Label(f1, text="Rate(mV/s):", font=("Arial", 7), bg="white").grid(row=row, column=0, sticky=tk.W)
        ttk.Entry(f1, textvariable=self.cv_scanrate_var, width=6).grid(row=row, column=1, padx=2)
        tk.Label(f1, text="Cycles:", font=("Arial", 7), bg="white").grid(row=row, column=2, sticky=tk.W, padx=5)
        ttk.Entry(f1, textvariable=self.cv_cycles_var, width=6).grid(row=row, column=3, padx=2)

        ttk.Button(tab1, text="Apply CV", command=lambda: self._apply_technique('CV')).pack(pady=2)

        tk.Frame(tab1, bg="#bdc3c7", height=1).pack(fill=tk.X, pady=5)

        f2 = tk.Frame(tab1, bg="white")
        f2.pack(padx=5, pady=5, fill=tk.X)

        tk.Label(f2, text="LSV Start(V):", font=("Arial", 7), bg="white").grid(row=0, column=0, sticky=tk.W)
        ttk.Entry(f2, textvariable=self.lsv_start_var, width=6).grid(row=0, column=1, padx=2)
        tk.Label(f2, text="End(V):", font=("Arial", 7), bg="white").grid(row=0, column=2, sticky=tk.W, padx=5)
        ttk.Entry(f2, textvariable=self.lsv_end_var, width=6).grid(row=0, column=3, padx=2)
        tk.Label(f2, text="Rate(mV/s):", font=("Arial", 7), bg="white").grid(row=0, column=4, sticky=tk.W, padx=5)
        ttk.Entry(f2, textvariable=self.lsv_scanrate_var, width=6).grid(row=0, column=5, padx=2)

        ttk.Button(tab1, text="Apply LSV", command=lambda: self._apply_technique('LSV')).pack(pady=2)

        # Tab 2: CA/CP/Pulse
        tab2 = tk.Frame(self.notebook, bg="white")
        self.notebook.add(tab2, text="CA/CP/Pulse")

        # CA
        f3 = tk.Frame(tab2, bg="white")
        f3.pack(padx=5, pady=5, fill=tk.X)

        tk.Label(f3, text="CA Set(V):", font=("Arial", 7), bg="white").grid(row=0, column=0, sticky=tk.W)
        ttk.Entry(f3, textvariable=self.ca_setpoint_var, width=6).grid(row=0, column=1, padx=2)
        tk.Label(f3, text="Dur(s):", font=("Arial", 7), bg="white").grid(row=0, column=2, sticky=tk.W, padx=5)
        ttk.Entry(f3, textvariable=self.ca_duration_var, width=6).grid(row=0, column=3, padx=2)
        tk.Label(f3, text="Hz:", font=("Arial", 7), bg="white").grid(row=0, column=4, sticky=tk.W, padx=5)
        ttk.Entry(f3, textvariable=self.ca_samplerate_var, width=4).grid(row=0, column=5, padx=2)

        ttk.Button(tab2, text="Apply CA", command=lambda: self._apply_technique('CA')).pack(pady=2)

        tk.Frame(tab2, bg="#bdc3c7", height=1).pack(fill=tk.X, pady=5)

        # CP
        f4 = tk.Frame(tab2, bg="white")
        f4.pack(padx=5, pady=5, fill=tk.X)

        tk.Label(f4, text="CP Set(A):", font=("Arial", 7), bg="white").grid(row=0, column=0, sticky=tk.W)
        ttk.Entry(f4, textvariable=self.cp_setpoint_var, width=6).grid(row=0, column=1, padx=2)
        tk.Label(f4, text="Dur(s):", font=("Arial", 7), bg="white").grid(row=0, column=2, sticky=tk.W, padx=5)
        ttk.Entry(f4, textvariable=self.cp_duration_var, width=6).grid(row=0, column=3, padx=2)
        tk.Label(f4, text="Hz:", font=("Arial", 7), bg="white").grid(row=0, column=4, sticky=tk.W, padx=5)
        ttk.Entry(f4, textvariable=self.cp_samplerate_var, width=4).grid(row=0, column=5, padx=2)

        ttk.Button(tab2, text="Apply CP", command=lambda: self._apply_technique('CP')).pack(pady=2)

        tk.Frame(tab2, bg="#bdc3c7", height=1).pack(fill=tk.X, pady=5)

        # Pulse
        f5 = tk.Frame(tab2, bg="white")
        f5.pack(padx=5, pady=5, fill=tk.X)

        tk.Label(f5, text="Pulse(V):", font=("Arial", 7), bg="white").grid(row=0, column=0, sticky=tk.W)
        ttk.Entry(f5, textvariable=self.pulse_voltage_var, width=6).grid(row=0, column=1, padx=2)
        tk.Label(f5, text="W(ms):", font=("Arial", 7), bg="white").grid(row=0, column=2, sticky=tk.W, padx=5)
        ttk.Entry(f5, textvariable=self.pulse_width_var, width=6).grid(row=0, column=3, padx=2)
        tk.Label(f5, text="Duty:", font=("Arial", 7), bg="white").grid(row=0, column=4, sticky=tk.W, padx=5)
        ttk.Entry(f5, textvariable=self.pulse_duty_var, width=4).grid(row=0, column=5, padx=2)
        tk.Label(f5, text="Cyc:", font=("Arial", 7), bg="white").grid(row=1, column=0, sticky=tk.W)
        ttk.Entry(f5, textvariable=self.pulse_cycles_var, width=4).grid(row=1, column=1, padx=2, sticky=tk.W)

        ttk.Button(tab2, text="Apply Pulse", command=lambda: self._apply_technique('Pulse')).pack(pady=2)

        # Tab 3: EIS/CCCV
        tab3 = tk.Frame(self.notebook, bg="white")
        self.notebook.add(tab3, text="EIS/CCCV")

        # EIS
        f6 = tk.Frame(tab3, bg="white")
        f6.pack(padx=5, pady=5, fill=tk.X)

        tk.Label(f6, text="EIS Start(Hz):", font=("Arial", 7), bg="white").grid(row=0, column=0, sticky=tk.W)
        ttk.Entry(f6, textvariable=self.eis_fstart_var, width=8).grid(row=0, column=1, padx=2)
        tk.Label(f6, text="End(Hz):", font=("Arial", 7), bg="white").grid(row=0, column=2, sticky=tk.W, padx=5)
        ttk.Entry(f6, textvariable=self.eis_fend_var, width=8).grid(row=0, column=3, padx=2)

        row = 1
        tk.Label(f6, text="PPD:", font=("Arial", 7), bg="white").grid(row=row, column=0, sticky=tk.W)
        ttk.Entry(f6, textvariable=self.eis_ppd_var, width=4).grid(row=row, column=1, padx=2, sticky=tk.W)
        tk.Label(f6, text="Amp(mV):", font=("Arial", 7), bg="white").grid(row=row, column=2, sticky=tk.W, padx=5)
        ttk.Entry(f6, textvariable=self.eis_amp_var, width=4).grid(row=row, column=3, padx=2, sticky=tk.W)
        tk.Label(f6, text="Bias(V):", font=("Arial", 7), bg="white").grid(row=row, column=4, sticky=tk.W, padx=5)
        ttk.Entry(f6, textvariable=self.eis_bias_var, width=4).grid(row=row, column=5, padx=2, sticky=tk.W)

        ttk.Button(tab3, text="Apply EIS", command=lambda: self._apply_technique('EIS')).pack(pady=2)

        tk.Frame(tab3, bg="#bdc3c7", height=1).pack(fill=tk.X, pady=5)

        # CCCV
        f7 = tk.Frame(tab3, bg="white")
        f7.pack(padx=5, pady=5, fill=tk.X)

        tk.Label(f7, text="Chg I(A):", font=("Arial", 7), bg="white").grid(row=0, column=0, sticky=tk.W)
        ttk.Entry(f7, textvariable=self.cccv_charge_i_var, width=6).grid(row=0, column=1, padx=2)
        tk.Label(f7, text="Chg V(V):", font=("Arial", 7), bg="white").grid(row=0, column=2, sticky=tk.W, padx=5)
        ttk.Entry(f7, textvariable=self.cccv_charge_v_var, width=6).grid(row=0, column=3, padx=2)

        row = 1
        tk.Label(f7, text="Dis I(A):", font=("Arial", 7), bg="white").grid(row=row, column=0, sticky=tk.W)
        ttk.Entry(f7, textvariable=self.cccv_discharge_i_var, width=6).grid(row=row, column=1, padx=2)
        tk.Label(f7, text="Dis V(V):", font=("Arial", 7), bg="white").grid(row=row, column=2, sticky=tk.W, padx=5)
        ttk.Entry(f7, textvariable=self.cccv_discharge_v_var, width=6).grid(row=row, column=3, padx=2)

        row = 2
        tk.Label(f7, text="Cycles:", font=("Arial", 7), bg="white").grid(row=row, column=0, sticky=tk.W)
        ttk.Entry(f7, textvariable=self.cccv_cycles_var, width=4).grid(row=row, column=1, padx=2, sticky=tk.W)
        tk.Label(f7, text="Rest(s):", font=("Arial", 7), bg="white").grid(row=row, column=2, sticky=tk.W, padx=5)
        ttk.Entry(f7, textvariable=self.cccv_rest_var, width=4).grid(row=row, column=3, padx=2, sticky=tk.W)

        ttk.Button(tab3, text="Apply CCCV", command=lambda: self._apply_technique('CCCV')).pack(pady=2)

        # Tab 4: Safety/Import
        tab4 = tk.Frame(self.notebook, bg="white")
        self.notebook.add(tab4, text="Safety/Import")

        # Safety limits
        sf = tk.Frame(tab4, bg="white")
        sf.pack(padx=5, pady=5, fill=tk.X)

        tk.Label(sf, text="Safety Limits:", font=("Arial", 8, "bold"),
                bg="white").pack(anchor=tk.W)

        f8 = tk.Frame(sf, bg="white")
        f8.pack(fill=tk.X, pady=2)

        tk.Label(f8, text="Vmax(V):", font=("Arial", 7), bg="white").pack(side=tk.LEFT)
        ttk.Entry(f8, textvariable=self.safety_vmax_var, width=5).pack(side=tk.LEFT, padx=2)
        tk.Label(f8, text="Vmin(V):", font=("Arial", 7), bg="white").pack(side=tk.LEFT, padx=5)
        ttk.Entry(f8, textvariable=self.safety_vmin_var, width=5).pack(side=tk.LEFT, padx=2)
        tk.Label(f8, text="Imax(A):", font=("Arial", 7), bg="white").pack(side=tk.LEFT, padx=5)
        ttk.Entry(f8, textvariable=self.safety_imax_var, width=5).pack(side=tk.LEFT, padx=2)
        tk.Label(f8, text="Tmax(°C):", font=("Arial", 7), bg="white").pack(side=tk.LEFT, padx=5)
        ttk.Entry(f8, textvariable=self.safety_tmax_var, width=5).pack(side=tk.LEFT, padx=2)

        ttk.Checkbutton(tab4, text="Enable safety monitoring",
                       variable=self.safety_enabled_var).pack(anchor=tk.W, pady=2)
        ttk.Checkbutton(tab4, text="Enable temperature probe",
                       variable=self.temp_enabled_var,
                       command=self._toggle_temperature).pack(anchor=tk.W, pady=2)

        tk.Frame(tab4, bg="#bdc3c7", height=1).pack(fill=tk.X, pady=5)

        # Quick import
        imp = tk.Frame(tab4, bg="white")
        imp.pack(padx=5, pady=5, fill=tk.X)

        tk.Label(imp, text="Import Files:", font=("Arial", 8, "bold"),
                bg="white").pack(anchor=tk.W)

        btn_frame = tk.Frame(imp, bg="white")
        btn_frame.pack(fill=tk.X, pady=2)

        ttk.Button(btn_frame, text="📁 Select Files",
                  command=self._select_files, width=12).pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_frame, text="📂 Batch Folder",
                  command=self._batch_process, width=12).pack(side=tk.LEFT, padx=2)

        self.parse_file_var = tk.StringVar(value="No file selected")
        tk.Label(imp, textvariable=self.parse_file_var,
                font=("Arial", 7), bg="white", fg="#7f8c8d").pack(anchor=tk.W, pady=2)

    def _connect_instrument(self):
        """Connect to selected instrument"""
        selection = self.instrument_var.get()
        if not selection:
            messagebox.showwarning("No Selection", "Select an instrument")
            return

        connection = self.connection_var.get()
        address = self.address_var.get().strip()

        kwargs = {}
        if connection == 'USB':
            kwargs = {'connection_type': 'usb'}
        elif connection == 'TCP':
            if not address:
                messagebox.showwarning("No Address", "Enter IP address")
                return
            if ':' in address:
                ip, port = address.split(':')
                kwargs = {'ip': ip, 'port': int(port)}
            else:
                kwargs = {'ip': address}
        elif connection == 'Serial':
            if not address:
                messagebox.showwarning("No Port", "Enter serial port")
                return
            kwargs = {'port': address}

        if self.current_instrument:
            self.current_instrument.disconnect()

        self.current_instrument = create_instrument(selection, **kwargs)

        if not self.current_instrument:
            messagebox.showerror("Error", f"No driver for {selection}")
            return

        def connect_thread():
            self.ui_queue.schedule(lambda: self.connect_btn.config(state='disabled'))
            self._update_status(f"Connecting...")

            success, msg = self.current_instrument.connect()

            def update_ui():
                self.connect_btn.config(state='normal')
                if success:
                    self.conn_indicator.config(fg="#2ecc71")
                    self.idn_label.config(text=msg[:20])
                    self.start_btn.config(state='normal')

                    if self.current_instrument.channels > 1:
                        self.channel_combo['values'] = list(range(1, min(17, self.current_instrument.channels + 1)))

                    if self.safety_enabled_var.get():
                        vmax = float(self.safety_vmax_var.get())
                        vmin = float(self.safety_vmin_var.get())
                        imax = float(self.safety_imax_var.get())
                        tmax = float(self.safety_tmax_var.get())
                        self.current_instrument.set_safety_limits(vmax, vmin, imax, tmax)

                    self._start_safety_monitor()
                    self._update_status(f"✅ Connected")
                else:
                    self.conn_indicator.config(fg="red")
                    self.current_instrument = None
                    messagebox.showerror("Connection Failed", msg)
                    self._update_status("❌ Failed")

            self.ui_queue.schedule(update_ui)

        threading.Thread(target=connect_thread, daemon=True).start()

    def _apply_technique(self, technique: str):
        """Apply technique parameters"""
        if not self.current_instrument:
            messagebox.showwarning("Not Connected", "Connect first")
            return

        try:
            if technique == 'CV':
                success = self.current_instrument.set_cv_params(
                    float(self.cv_start_var.get()),
                    float(self.cv_vertex1_var.get()),
                    float(self.cv_vertex2_var.get()),
                    float(self.cv_scanrate_var.get()),
                    int(self.cv_cycles_var.get())
                )
            elif technique == 'LSV':
                success = self.current_instrument.set_lsv_params(
                    float(self.lsv_start_var.get()),
                    float(self.lsv_end_var.get()),
                    float(self.lsv_scanrate_var.get())
                )
            elif technique == 'CA':
                success = self.current_instrument.set_ca_params(
                    float(self.ca_setpoint_var.get()),
                    float(self.ca_duration_var.get()),
                    float(self.ca_samplerate_var.get())
                )
            elif technique == 'CP':
                success = self.current_instrument.set_cp_params(
                    float(self.cp_setpoint_var.get()),
                    float(self.cp_duration_var.get()),
                    float(self.cp_samplerate_var.get())
                )
            elif technique == 'Pulse':
                success = self.current_instrument.set_pulse_params(
                    float(self.pulse_voltage_var.get()),
                    float(self.pulse_width_var.get()),
                    float(self.pulse_duty_var.get()),
                    int(self.pulse_cycles_var.get())
                )
            elif technique == 'EIS':
                success = self.current_instrument.set_eis_params(
                    float(self.eis_fstart_var.get()),
                    float(self.eis_fend_var.get()),
                    int(self.eis_ppd_var.get()),
                    float(self.eis_amp_var.get()) / 1000,  # mV to V
                    float(self.eis_bias_var.get()),
                    self.eis_mode_var.get()
                )
            elif technique == 'CCCV':
                success = self.current_instrument.set_cccv_params(
                    float(self.cccv_charge_i_var.get()),
                    float(self.cccv_charge_v_var.get()),
                    float(self.cccv_discharge_i_var.get()),
                    float(self.cccv_discharge_v_var.get()),
                    int(self.cccv_cycles_var.get()),
                    int(self.cccv_rest_var.get())
                )
            else:
                success = False

            if success:
                self._update_status(f"✅ {technique} set")
                self.start_btn.config(state='normal')
            else:
                reason = getattr(self.current_instrument, 'last_error', '') or "not supported by this instrument"
                messagebox.showerror("Error", f"Failed to set {technique}: {reason}")

        except ValueError as e:
            messagebox.showerror("Invalid Input", str(e))

    def _toggle_temperature(self):
        """Toggle temperature probe"""
        if self.current_instrument:
            self.current_instrument.enable_temperature_probe(self.temp_enabled_var.get())

    def _start_safety_monitor(self):
        """Start safety monitoring"""
        if self.safety_monitor_active:
            return

        self.safety_monitor_active = True
        threading.Thread(target=self._safety_monitor_loop, daemon=True).start()

    def _safety_monitor_loop(self):
        """Monitor safety limits"""
        while self.safety_monitor_active and self.current_instrument:
            try:
                if self.current_instrument.temp_probe_enabled:
                    temp = self.current_instrument.fetch_temperature()
                    if temp is not None:
                        self.ui_queue.schedule(lambda t=temp: self.temp_label.config(text=f"{t:.0f}°C"))

                        if self.safety_enabled_var.get():
                            violated, reason = self.current_instrument.check_safety_violation(0, 0, temp)
                            if violated:
                                self.ui_queue.schedule(lambda r=reason: self._handle_safety_violation(r))

                time.sleep(2)
            except:
                pass

    def _handle_safety_violation(self, reason: str):
        """Handle safety violation"""
        self.safety_status_label.config(text=f"⚠️ {reason}", fg="#e74c3c")
        self._abort_experiment()
        messagebox.showerror("Safety Violation", f"Aborted: {reason}")

    def _choose_program(self):
        """Arbin: schedule + test name; Ivium: .imf file; Neware: protocol XML;
        Maccor: procedure, test name and C-rate capacity."""
        inst = self.current_instrument
        if not inst:
            messagebox.showwarning("Not Connected", "Connect first")
            return
        kind = getattr(inst, 'program_kind', None)
        if kind == 'file':
            path = filedialog.askopenfilename(
                title="IviumSoft method file", filetypes=[("IviumSoft method", "*.imf"), ("All", "*.*")])
            if not path:
                return
            ok = inst.set_method_file(path)
        elif kind == 'schedule':
            from tkinter import simpledialog
            schedule = simpledialog.askstring("Arbin", "Schedule file name (as in Arbin software):",
                                              parent=self.window)
            if not schedule:
                return
            test = simpledialog.askstring("Arbin", "Test name to create for this run:",
                                          parent=self.window)
            if not test:
                return
            ok = inst.set_schedule(schedule.strip(), test.strip())
        elif kind == 'neware':
            from tkinter import simpledialog
            path = filedialog.askopenfilename(
                title="Neware BTS protocol", filetypes=[("BTS protocol XML", "*.xml"), ("All", "*.*")])
            if not path:
                return
            pipeline = simpledialog.askstring(
                "Neware", "Channel (device-subdevice-channel):", parent=self.window,
                initialvalue=inst.default_pipeline(self.channel_var.get()))
            if not pipeline:
                return
            ok = inst.set_protocol(path, self.sample_id_var.get().strip(), pipeline.strip())
        elif kind == 'maccor':
            from tkinter import simpledialog
            procedure = simpledialog.askstring("Maccor", "Test procedure name (on the Maccor PC):",
                                               parent=self.window)
            if not procedure:
                return
            test = simpledialog.askstring("Maccor", "Unique test name for this run:", parent=self.window)
            if not test:
                return
            capacity = simpledialog.askfloat("Maccor", "Capacity used for C-rates (Ah):",
                                             parent=self.window)
            if capacity is None:
                return
            ok = inst.set_procedure(procedure.strip(), test.strip(), capacity)
        else:
            messagebox.showinfo("Not needed", "This instrument is configured on the technique tabs.")
            return
        if ok:
            self._update_status("✅ Program set")
            self.start_btn.config(state='normal')
        else:
            messagebox.showerror("Error", inst.last_error or "Could not set program")

    def _start_experiment(self):
        """Start experiment"""
        if not self.current_instrument:
            return
        inst = self.current_instrument

        inst.select_channel(self.channel_var.get())

        if self.safety_enabled_var.get():
            try:
                inst.set_safety_limits(float(self.safety_vmax_var.get()),
                                       float(self.safety_vmin_var.get()),
                                       float(self.safety_imax_var.get()),
                                       float(self.safety_tmax_var.get()))
            except ValueError:
                messagebox.showerror("Invalid Input", "Safety limits must be numbers")
                return

        if self.temp_enabled_var.get():
            inst.enable_temperature_probe(True)

        if inst.start() is False:
            messagebox.showerror("Cannot start", getattr(inst, 'last_error', '') or "Start failed")
            return

        self.current_measurement = None
        self.acquisition_active = True
        self.start_btn.config(state='disabled')
        self.stop_btn.config(state='normal')
        self.abort_btn.config(state='normal')
        self.safety_status_label.config(text="● RUN", fg="#f39c12")

        threading.Thread(target=self._acquisition_loop, daemon=True).start()
        self._update_status("▶ Running...")

    def _acquisition_loop(self):
        """Poll the instrument wrapper until its run finishes, is stopped, or fails."""
        inst = self.current_instrument
        problem = ""
        while self.acquisition_active and inst is not None:
            try:
                status = inst.fetch_status()
                still_running = status.get('running', True)      # read BEFORE the final fetch
                data = inst.fetch_data()
                eis = inst.fetch_eis_data() if hasattr(inst, 'fetch_eis_data') else None
                eis = eis if isinstance(eis, dict) else {}

                if (data and any(len(data.get(k, ())) > 0 for k in ('time_s', 'voltage_V', 'current_A'))) \
                        or len(eis.get('frequency_Hz', ())) > 0:
                    cycle = data.get('cycle')
                    meas = EchemMeasurement(
                        timestamp=datetime.now(),
                        sample_id=self.sample_id_var.get(),
                        instrument=inst.manufacturer,
                        instrument_model=inst.model,
                        technique=status.get('technique') or "Exp",
                        channel=inst.current_channel,
                        time_s=data.get('time_s'),
                        voltage_V=data.get('voltage_V'),
                        current_A=data.get('current_A'),
                        capacity_Ah=data.get('capacity_Ah'),
                        temperature_C=data.get('temperature_C'),
                        frequency_Hz=eis.get('frequency_Hz'),
                        impedance_real_Ohm=eis.get('impedance_real_Ohm'),
                        impedance_imag_Ohm=eis.get('impedance_imag_Ohm'),
                        cycle_number=int(cycle[0]) if cycle is not None and len(cycle) else None,
                        safety_limits=dict(inst.safety_limits),
                        safety_violation=getattr(inst, 'safety_violation', False),
                        violation_reason=getattr(inst, 'violation_reason', '')
                    )
                    self.current_measurement = meas
                    self.ui_queue.schedule(lambda m=meas: self._update_data_display(m))

                if getattr(inst, 'safety_violation', False):
                    reason = inst.violation_reason
                    self.ui_queue.schedule(lambda r=reason: self._handle_safety_violation(r))
                    break
                if still_running is False:
                    problem = getattr(inst, 'last_error', '')
                    break
                time.sleep(0.1)
            except Exception as exc:
                problem = f"{type(exc).__name__}: {exc}"
                break

        self.acquisition_active = False
        if problem:
            self.ui_queue.schedule(lambda p=problem: messagebox.showerror("Instrument error", p))
        self.ui_queue.schedule(self._acquisition_stopped)

    def _update_data_display(self, meas: EchemMeasurement):
        """Update data tree with the last few points (quantities the run did not record show '-')"""
        for item in self.data_tree.get_children():
            self.data_tree.delete(item)

        series = (meas.time_s, meas.voltage_V, meas.current_A)
        lengths = [len(a) for a in series if a is not None]
        if not lengths:
            return

        def cell(arr, i, fmt):
            if arr is None or len(arr) < -i:
                return "-"
            return format(float(arr[i]), fmt)

        for i in range(-min(10, max(lengths)), 0):
            self.data_tree.insert('', 0, values=(
                cell(meas.time_s, i, ".1f"),
                cell(meas.voltage_V, i, ".3f"),
                cell(meas.current_A, i, ".4g"),
                str(meas.cycle_number) if meas.cycle_number else "-"
            ))

    def _acquisition_stopped(self):
        """Handle acquisition stop"""
        self.acquisition_active = False
        self.start_btn.config(state='normal')
        self.stop_btn.config(state='disabled')
        self.abort_btn.config(state='disabled')
        self.safety_status_label.config(text="● OK", fg="#2ecc71")

        if self.current_measurement:
            self.measurements.append(self.current_measurement)
            self.current_measurement = None
            self.sample_counter.config(text=f"📊 {len(self.measurements)}")
            self._update_status("✅ Complete")
        else:
            self._update_status("Finished - no data recorded")

    def _stop_experiment(self):
        """Stop experiment"""
        if self.current_instrument:
            self.current_instrument.stop()
        self.acquisition_active = False
        self._update_status("⏹ Stopped")

    def _abort_experiment(self):
        """Abort experiment"""
        if self.current_instrument:
            self.current_instrument.abort()
        self.acquisition_active = False
        self._update_status("⏸ Aborted")

    def _select_files(self):
        """Select files for import"""
        patterns = " ".join(f"*{e} *{e.upper()}" for e in IMPORT_EXTENSIONS)
        files = filedialog.askopenfilenames(
            filetypes=[("Data files", patterns), ("All", "*.*")]
        )

        if files:
            self.parse_file_var.set(f"{len(files)} files")
            threading.Thread(target=self._parse_files, args=(files,), daemon=True).start()

    def _parse_files(self, files):
        """Parse files with parse_echem_file; report every file that could not be read"""
        parsed = 0
        errors = []
        for i, f in enumerate(files):
            self.ui_queue.schedule(lambda p=(i+1)/len(files)*100: self.progress_bar.config(value=p))
            try:
                measurements = parse_echem_file(f)
            except Exception as exc:
                errors.append(f"{Path(f).name}: {exc}")
                continue
            if measurements:
                self.measurements.extend(measurements)
                parsed += 1

        def update():
            self.progress_bar.config(value=100)
            self.parse_file_var.set(f"Parsed {parsed}/{len(files)}")
            self.sample_counter.config(text=f"📊 {len(self.measurements)}")
            if errors:
                shown = "\n".join(errors[:8]) + (f"\n... and {len(errors) - 8} more" if len(errors) > 8 else "")
                messagebox.showwarning("Import problems", shown)

        self.ui_queue.schedule(update)

    def _batch_process(self):
        """Batch process folder"""
        folder = filedialog.askdirectory()
        if not folder:
            return

        files = sorted(p for p in Path(folder).iterdir()
                       if p.is_file() and p.suffix.lower() in IMPORT_EXTENSIONS)

        if files:
            self.parse_file_var.set(f"Found {len(files)} files")
            threading.Thread(target=self._parse_files, args=(files,), daemon=True).start()

    def _update_status(self, msg):
        self.status_var.set(msg)

    def send_to_table(self):
        """Send to main table"""
        if not self.measurements:
            messagebox.showwarning("No Data", "No measurements to send")
            return

        data = [m.to_dict() for m in self.measurements]

        try:
            self.app.import_data_from_plugin(data)
            self._update_status(f"✅ Sent {len(data)} measurements")
        except Exception as e:
            messagebox.showerror("Error", str(e))

    def collect_data(self) -> List[Dict]:
        return [m.to_dict() for m in self.measurements]

    def _on_close(self):
        self.acquisition_active = False
        self.safety_monitor_active = False
        if self.current_instrument:
            self.current_instrument.disconnect()
        if self.window:
            self.window.destroy()
            self.window = None

# ============================================================================
# SIMPLE PLUGIN REGISTRATION - NO DUPLICATES
# ============================================================================

def setup_plugin(main_app):
    """Register plugin - simple, no duplicates"""

    # Create plugin instance
    plugin = ElectrochemistryUnifiedSuitePlugin(main_app)

    # Add to left panel if available
    if hasattr(main_app, 'left') and main_app.left is not None:
        main_app.left.add_hardware_button(
            name=PLUGIN_INFO.get("name", "Electrochemistry Suite"),
            icon=PLUGIN_INFO.get("icon", "⚡"),
            command=plugin.show_interface
        )
        print(f"✅ Added: {PLUGIN_INFO.get('name')}")

    return plugin
