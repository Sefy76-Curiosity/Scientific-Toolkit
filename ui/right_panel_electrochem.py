"""
Electrochemistry Right Panel (Cyclic Voltammetry / EIS)
=========================================================
P1 operations:
  Summary  : N scans, potential range, peak current range
  Validate : Potential columns, current columns, scan rate
  Quick    : Formal potential E0', ΔEp, ipa/ipc ratio
"""

import tkinter as tk
from tkinter import ttk
import numpy as np
import math
import matplotlib
matplotlib.use('TkAgg')
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

from .right_panel import FieldPanelBase, OK_ICON, WARN_ICON, ERROR_ICON, INFO_ICON


class ElectrochemPanel(FieldPanelBase):
    PANEL_ID = "electrochemistry"
    PANEL_NAME = "Electrochemistry"
    PANEL_ICON = "⚡"
    DETECT_COLUMNS = ['potential', 'current', 'voltage', 'epa', 'epc',
                      'ipa', 'ipc', 'scan_rate', 'impedance', 'frequency']
    is_right_panel = True

    def __init__(self, parent, app):
        super().__init__(parent, app)

        # Initialize data storage
        self.potential = []
        self.current = []
        self.scan_rate = None
        self.epa = None  # anodic peak potential
        self.epc = None  # cathodic peak potential
        self.ipa = None  # anodic peak current
        self.ipc = None  # cathodic peak current
        self.figures = []
        self.samples = []

        # Load data and compute
        self.refresh()

    def _extract_data(self):
        """Extract electrochemical data from samples."""
        self.potential = []
        self.current = []
        self.epa = None
        self.epc = None
        self.ipa = None
        self.ipc = None

        if not self.samples:
            return

        # Find columns
        potential_col = self._find_column(self.samples, 'potential', 'voltage', 'e', 'v')
        current_col = self._find_column(self.samples, 'current', 'i', 'current_density')
        scan_rate_col = self._find_column(self.samples, 'scan_rate', 'scanrate', 'nu')

        # Peak columns (if already computed)
        epa_col = self._find_column(self.samples, 'epa', 'e_pa', 'anodic_peak')
        epc_col = self._find_column(self.samples, 'epc', 'e_pc', 'cathodic_peak')
        ipa_col = self._find_column(self.samples, 'ipa', 'i_pa', 'anodic_current')
        ipc_col = self._find_column(self.samples, 'ipc', 'i_pc', 'cathodic_current')

        # Extract scan rate (assumed constant)
        if scan_rate_col and self.samples:
            self.scan_rate = self._tof(self.samples[0].get(scan_rate_col))

        # Extract potential and current data
        if potential_col and current_col:
            for sample in self.samples:
                e = self._tof(sample.get(potential_col))
                i = self._tof(sample.get(current_col))
                if e is not None and i is not None:
                    self.potential.append(e)
                    self.current.append(i)

        # Sort by potential for proper CV plotting
        if self.potential and self.current:
            pairs = sorted(zip(self.potential, self.current))
            self.potential, self.current = zip(*pairs)

        # Extract peak values if available
        if epa_col and self.samples:
            epa_vals = [self._tof(s.get(epa_col)) for s in self.samples if self._tof(s.get(epa_col)) is not None]
            self.epa = np.mean(epa_vals) if epa_vals else None

        if epc_col and self.samples:
            epc_vals = [self._tof(s.get(epc_col)) for s in self.samples if self._tof(s.get(epc_col)) is not None]
            self.epc = np.mean(epc_vals) if epc_vals else None

        if ipa_col and self.samples:
            ipa_vals = [self._tof(s.get(ipa_col)) for s in self.samples if self._tof(s.get(ipa_col)) is not None]
            self.ipa = np.mean(ipa_vals) if ipa_vals else None

        if ipc_col and self.samples:
            ipc_vals = [self._tof(s.get(ipc_col)) for s in self.samples if self._tof(s.get(ipc_col)) is not None]
            self.ipc = np.mean(ipc_vals) if ipc_vals else None

        # If peaks not provided, try to detect them
        if self.epa is None and self.potential and self.current:
            self._detect_peaks()

    def _detect_peaks(self):
        """Simple peak detection for CV."""
        if len(self.current) < 10:
            return

        # Find local maxima (anodic peaks) and minima (cathodic peaks)
        current = np.array(self.current)
        potential = np.array(self.potential)

        # Smooth the data slightly
        from scipy.ndimage import gaussian_filter1d
        try:
            current_smooth = gaussian_filter1d(current, sigma=2)
        except:
            current_smooth = current

        # Find peaks
        from scipy.signal import find_peaks
        try:
            # Anodic peaks (positive current)
            anodic_peaks, _ = find_peaks(current_smooth, height=np.std(current)*0.5)
            if len(anodic_peaks) > 0:
                idx = anodic_peaks[np.argmax(current_smooth[anodic_peaks])]
                self.epa = potential[idx]
                self.ipa = current[idx]

            # Cathodic peaks (negative current - find minima)
            cathodic_peaks, _ = find_peaks(-current_smooth, height=np.std(current)*0.5)
            if len(cathodic_peaks) > 0:
                idx = cathodic_peaks[np.argmax(-current_smooth[cathodic_peaks])]
                self.epc = potential[idx]
                self.ipc = current[idx]
        except:
            pass

    def _tof(self, v):
        try:
            if v is None:
                return None
            if isinstance(v, (int, float)):
                return float(v)
            if isinstance(v, str):
                v = v.strip()
                if not v or v.lower() in ['nan', 'na', 'none', 'null', '']:
                    return None
                return float(v)
            return None
        except (TypeError, ValueError):
            return None

    # ----------------------------------------------------------------------
    # Base class overrides
    # ----------------------------------------------------------------------
    def _calc_summary(self, samples, columns):
        """Summary statistics."""
        rows = []

        if not samples:
            rows.append(("Status", "No samples loaded"))
            return rows

        n = len(samples)
        rows.append(("N data points", str(n)))

        if self.potential:
            rows.append(("E range (V)", f"{min(self.potential):.3f}-{max(self.potential):.3f}"))

        if self.current:
            rows.append(("i range (A)", f"{min(self.current):.3e}-{max(self.current):.3e}"))
            rows.append(("Peak current", f"{max(abs(np.array(self.current))):.3e} A"))

        if self.scan_rate:
            rows.append(("Scan rate", f"{self.scan_rate:.0f} mV/s"))

        return rows

    def _calc_validation(self, samples, columns):
        """Data validation."""
        rows = []

        if not samples:
            rows.append((WARN_ICON, "No data"))
            return rows

        # Check for required columns
        potential_col = self._find_column(samples, 'potential', 'voltage')
        current_col = self._find_column(samples, 'current')

        if potential_col:
            rows.append((OK_ICON, f"Potential: {potential_col}"))
        else:
            rows.append((ERROR_ICON, "No potential column"))

        if current_col:
            rows.append((OK_ICON, f"Current: {current_col}"))
        else:
            rows.append((ERROR_ICON, "No current column"))

        # Check scan rate
        scan_rate_col = self._find_column(samples, 'scan_rate', 'scanrate')
        if scan_rate_col:
            rows.append((OK_ICON, "Scan rate found"))
        else:
            rows.append((INFO_ICON, "No scan rate (optional)"))

        # Check for peak data
        if self.epa and self.epc:
            rows.append((OK_ICON, "Peaks detected"))
        else:
            rows.append((INFO_ICON, "Could not detect peaks"))

        return rows

    def _calc_quick(self, samples, columns):
        """Quick calculations."""
        rows = []

        if self.epa and self.epc:
            # Formal potential E⁰' = (Epa + Epc)/2
            e0 = (self.epa + self.epc) / 2
            rows.append(("E⁰' formal", f"{e0:.4f} V"))

            # Peak separation ΔEp
            dep = abs(self.epa - self.epc) * 1000  # in mV
            rows.append(("ΔEp", f"{dep:.1f} mV"))

            # Reversibility check
            if dep <= 70:
                rows.append((OK_ICON, "Reversible"))
            elif dep <= 200:
                rows.append((WARN_ICON, "Quasi-reversible"))
            else:
                rows.append((ERROR_ICON, "Irreversible"))

        if self.ipa and self.ipc:
            # Peak current ratio
            if abs(self.ipc) > 0:
                ratio = abs(self.ipa / self.ipc)
                rows.append(("ipa/ipc", f"{ratio:.3f}"))

                # Check for chemical complications
                if 0.9 <= ratio <= 1.1:
                    rows.append((OK_ICON, "Simple redox"))
                else:
                    rows.append((WARN_ICON, "Coupled reaction"))

        return rows

    # ----------------------------------------------------------------------
    # Custom UI elements
    # ----------------------------------------------------------------------
    def _add_custom_widgets(self):
        """Add custom widgets after base class sections."""
        self.custom_frame = ttk.Frame(self.frame)
        self.custom_frame.pack(fill=tk.BOTH, expand=True, padx=2, pady=2)

        self._create_cv_plot()
        self._create_parameters_table()
        self._create_scan_rate_analysis()

    def _create_cv_plot(self):
        """Create cyclic voltammogram plot."""
        frame = ttk.LabelFrame(self.custom_frame, text="Cyclic Voltammogram", padding=10)
        frame.pack(fill="both", expand=True, padx=5, pady=5)

        fig = Figure(figsize=(5, 4), dpi=100)
        ax = fig.add_subplot(111)

        ax.set_xlabel("Potential (V)")
        ax.set_ylabel("Current (A)")
        ax.set_title("Cyclic Voltammetry")
        ax.grid(True, linestyle=':', alpha=0.6)

        if self.potential and self.current:
            ax.plot(self.potential, self.current, 'b-', linewidth=1.5, label='CV')

            # Mark peaks if detected
            if self.epa and self.ipa:
                ax.plot(self.epa, self.ipa, 'ro', markersize=8, label='Epa')
                ax.annotate(f'Epa', (self.epa, self.ipa),
                           xytext=(5, 5), textcoords='offset points')

            if self.epc and self.ipc:
                ax.plot(self.epc, self.ipc, 'go', markersize=8, label='Epc')
                ax.annotate(f'Epc', (self.epc, self.ipc),
                           xytext=(5, -10), textcoords='offset points')

            # Add zero current line
            ax.axhline(y=0, color='gray', linestyle='-', linewidth=0.5, alpha=0.5)

            ax.legend(loc='best')
        else:
            ax.text(0.5, 0.5, "No CV data", ha='center', va='center',
                   transform=ax.transAxes, fontsize=12)

        canvas = FigureCanvasTkAgg(fig, master=frame)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True)
        self.figures.append(fig)

    def _create_parameters_table(self):
        """Create table of electrochemical parameters."""
        frame = ttk.LabelFrame(self.custom_frame, text="Electrochemical Parameters", padding=10)
        frame.pack(fill="x", padx=5, pady=5)

        # Create a simple grid of parameters
        params_frame = ttk.Frame(frame)
        params_frame.pack(fill="x")

        # Row 1
        row1 = ttk.Frame(params_frame)
        row1.pack(fill="x", pady=2)

        ttk.Label(row1, text="Epa:", font=("Segoe UI", 9, "bold")).pack(side=tk.LEFT, padx=5)
        ttk.Label(row1, text=f"{self.epa:.4f} V" if self.epa else "N/A").pack(side=tk.LEFT, padx=5)

        ttk.Label(row1, text="Epc:", font=("Segoe UI", 9, "bold")).pack(side=tk.LEFT, padx=20)
        ttk.Label(row1, text=f"{self.epc:.4f} V" if self.epc else "N/A").pack(side=tk.LEFT, padx=5)

        # Row 2
        row2 = ttk.Frame(params_frame)
        row2.pack(fill="x", pady=2)

        ttk.Label(row2, text="ipa:", font=("Segoe UI", 9, "bold")).pack(side=tk.LEFT, padx=5)
        ttk.Label(row2, text=f"{self.ipa:.3e} A" if self.ipa else "N/A").pack(side=tk.LEFT, padx=5)

        ttk.Label(row2, text="ipc:", font=("Segoe UI", 9, "bold")).pack(side=tk.LEFT, padx=20)
        ttk.Label(row2, text=f"{self.ipc:.3e} A" if self.ipc else "N/A").pack(side=tk.LEFT, padx=5)

        # Row 3 - Derived parameters
        if self.epa and self.epc:
            row3 = ttk.Frame(params_frame)
            row3.pack(fill="x", pady=2)

            e0 = (self.epa + self.epc) / 2
            dep = abs(self.epa - self.epc) * 1000

            ttk.Label(row3, text="E⁰':", font=("Segoe UI", 9, "bold")).pack(side=tk.LEFT, padx=5)
            ttk.Label(row3, text=f"{e0:.4f} V").pack(side=tk.LEFT, padx=5)

            ttk.Label(row3, text="ΔEp:", font=("Segoe UI", 9, "bold")).pack(side=tk.LEFT, padx=20)
            ttk.Label(row3, text=f"{dep:.1f} mV").pack(side=tk.LEFT, padx=5)

    def _create_scan_rate_analysis(self):
        """Create scan rate analysis plot (placeholder for P2)."""
        frame = ttk.LabelFrame(self.custom_frame, text="Scan Rate Analysis", padding=10)
        frame.pack(fill="both", expand=True, padx=5, pady=5)

        fig = Figure(figsize=(5, 3), dpi=100)
        ax = fig.add_subplot(111)

        ax.text(0.5, 0.5, "Randles-Ševčík Analysis\n(Coming in P2)",
               ha='center', va='center', transform=ax.transAxes,
               fontsize=12, style='italic')
        ax.set_xlabel("√(scan rate)")
        ax.set_ylabel("Peak current")
        ax.set_title("Multiple Scan Rates Required")

        canvas = FigureCanvasTkAgg(fig, master=frame)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True)
        self.figures.append(fig)

    # ----------------------------------------------------------------------
    # Refresh method
    # ----------------------------------------------------------------------
    def refresh(self):
        """Refresh all data and rebuild UI."""
        self.samples = self.app.data_hub.get_all() if hasattr(self.app, 'data_hub') else []
        self._extract_data()

        # Update base sections
        super().refresh()

        # Rebuild custom UI
        if hasattr(self, 'custom_frame'):
            self.custom_frame.destroy()

        self.custom_frame = ttk.Frame(self.frame)
        self.custom_frame.pack(fill=tk.BOTH, expand=True, padx=2, pady=2)

        self._add_custom_widgets()
