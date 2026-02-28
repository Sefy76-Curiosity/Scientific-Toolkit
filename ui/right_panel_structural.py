"""
Spectroscopy Right Panel (FTIR / Raman / UV-Vis)
===================================================
P1 operations:
  Summary  : N spectra/samples, wavenumber/wavelength range, intensity range
  Validate : Missing intensity data, negative intensities, column check
  Quick    : SNR estimate, mean intensity, data density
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


class SpectroscopyPanel(FieldPanelBase):
    PANEL_ID = "spectroscopy"
    PANEL_NAME = "Spectroscopy"
    PANEL_ICON = "🔬"
    DETECT_COLUMNS = ['wavenumber', 'wavelength', 'absorbance', 'transmittance',
                      'intensity', 'raman_shift', 'counts', 'ftir', 'uv-vis', 'raman']
    is_right_panel = True

    def __init__(self, parent, app):
        super().__init__(parent, app)

        # Initialize data storage
        self.x_values = []
        self.y_values = []
        self.peak_positions = []
        self.peak_heights = []
        self.figures = []
        self.samples = []
        self.x_col = None
        self.y_col = None

        # Load data and compute
        self.refresh()

    def _extract_data(self):
        """Extract spectral data from samples."""
        self.x_values = []
        self.y_values = []

        if not self.samples:
            return

        # Find X-axis column (wavelength/wavenumber)
        x_candidates = ['wavenumber', 'wavelength', 'raman_shift', 'shift', 'nm', 'cm']
        self.x_col = None
        for cand in x_candidates:
            self.x_col = self._find_column(self.samples, cand)
            if self.x_col:
                break

        # Find Y-axis column (intensity/absorbance)
        y_candidates = ['absorbance', 'transmittance', 'intensity', 'counts', 'signal']
        self.y_col = None
        for cand in y_candidates:
            self.y_col = self._find_column(self.samples, cand)
            if self.y_col:
                break

        if not self.x_col or not self.y_col:
            return

        # Extract values
        for sample in self.samples:
            x = self._tof(sample.get(self.x_col))
            y = self._tof(sample.get(self.y_col))
            if x is not None and y is not None:
                self.x_values.append(x)
                self.y_values.append(y)

        # Sort by x for proper plotting
        if self.x_values and self.y_values:
            pairs = sorted(zip(self.x_values, self.y_values))
            self.x_values, self.y_values = zip(*pairs)

    def _find_peaks(self):
        """Simple peak detection."""
        self.peak_positions = []
        self.peak_heights = []

        if len(self.y_values) < 3:
            return

        y = np.array(self.y_values)
        # Simple threshold-based peak detection
        threshold = np.mean(y) + np.std(y)

        for i in range(1, len(y)-1):
            if y[i] > y[i-1] and y[i] > y[i+1] and y[i] > threshold:
                self.peak_positions.append(self.x_values[i])
                self.peak_heights.append(y[i])

    def _calculate_snr(self):
        """Calculate signal-to-noise ratio."""
        if len(self.y_values) < 10:
            return None

        y = np.array(self.y_values)

        # Estimate noise from baseline regions (lowest 10% of points)
        sorted_y = np.sort(y)
        noise_idx = max(1, len(sorted_y) // 10)
        noise_region = sorted_y[:noise_idx]
        noise_std = np.std(noise_region) if len(noise_region) > 1 else 1

        # Signal is maximum peak height
        signal = np.max(y) - np.mean(noise_region)

        return signal / noise_std if noise_std > 0 else None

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

        if self.x_values:
            rows.append(("X range", f"{min(self.x_values):.1f}-{max(self.x_values):.1f}"))
            if self.x_col:
                unit = "cm⁻¹" if 'wave' in self.x_col.lower() else "nm"
                rows.append(("X unit", unit))

        if self.y_values:
            rows.append(("Max intensity", f"{max(self.y_values):.4g}"))
            rows.append(("Mean intensity", f"{np.mean(self.y_values):.4g}"))

        return rows

    def _calc_validation(self, samples, columns):
        """Data validation."""
        rows = []

        if not samples:
            rows.append((WARN_ICON, "No data"))
            return rows

        # Check columns
        if self.x_col:
            rows.append((OK_ICON, f"X-axis: {self.x_col}"))
        else:
            rows.append((ERROR_ICON, "No X-axis column"))

        if self.y_col:
            rows.append((OK_ICON, f"Intensity: {self.y_col}"))
        else:
            rows.append((ERROR_ICON, "No intensity column"))

        # Check for negative intensities
        if self.y_values:
            neg_count = sum(1 for v in self.y_values if v < 0)
            if neg_count == 0:
                rows.append((OK_ICON, "No negative intensities"))
            else:
                rows.append((WARN_ICON, f"{neg_count} negative values"))

        # Check for missing data
        missing = sum(1 for s in samples if s.get(self.y_col) in (None, '', 'nan', 'NaN'))
        if missing == 0:
            rows.append((OK_ICON, "Complete data"))
        else:
            rows.append((WARN_ICON, f"{missing} missing points"))

        return rows

    def _calc_quick(self, samples, columns):
        """Quick calculations."""
        rows = []

        if not self.y_values:
            rows.append(("Status", "No data"))
            return rows

        # Basic stats
        rows.append(("Peak intensity", f"{max(self.y_values):.4g}"))
        rows.append(("Mean intensity", f"{np.mean(self.y_values):.4g}"))

        # SNR
        snr = self._calculate_snr()
        if snr:
            status = "" if snr >= 10 else " ⚠"
            rows.append(("SNR estimate", f"{snr:.1f}{status}"))

        # Peak count
        self._find_peaks()
        if self.peak_positions:
            rows.append(("Peaks detected", str(len(self.peak_positions))))

        return rows

    # ----------------------------------------------------------------------
    # Custom UI elements
    # ----------------------------------------------------------------------
    def _add_custom_widgets(self):
        """Add custom widgets after base class sections."""
        self.custom_frame = ttk.Frame(self.frame)
        self.custom_frame.pack(fill=tk.BOTH, expand=True, padx=2, pady=2)

        self._create_spectrum_plot()
        self._create_peak_table()
        if len(self.samples) > 1:
            self._create_overlay_plot()

    def _create_spectrum_plot(self):
        """Create main spectrum plot."""
        frame = ttk.LabelFrame(self.custom_frame, text="Spectrum Viewer", padding=10)
        frame.pack(fill="both", expand=True, padx=5, pady=5)

        fig = Figure(figsize=(5, 4), dpi=100)
        ax = fig.add_subplot(111)

        xlabel = self.x_col if self.x_col else "X-axis"
        ylabel = self.y_col if self.y_col else "Intensity"

        ax.set_xlabel(xlabel)
        ax.set_ylabel(ylabel)
        ax.set_title("Spectrum")
        ax.grid(True, linestyle=':', alpha=0.6)

        if self.x_values and self.y_values:
            ax.plot(self.x_values, self.y_values, 'b-', linewidth=1.5, label='Spectrum')

            # Mark peaks
            if self.peak_positions and self.peak_heights:
                ax.scatter(self.peak_positions, self.peak_heights,
                          c='red', s=50, zorder=5, label='Peaks')

            ax.legend(loc='best')

            # Add baseline estimate
            y_mean = np.mean(self.y_values)
            ax.axhline(y=y_mean, color='gray', linestyle='--',
                      alpha=0.5, label='Mean baseline')
        else:
            ax.text(0.5, 0.5, "No spectrum data", ha='center', va='center',
                   transform=ax.transAxes, fontsize=12)

        canvas = FigureCanvasTkAgg(fig, master=frame)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True)
        self.figures.append(fig)

    def _create_peak_table(self):
        """Create table of detected peaks."""
        frame = ttk.LabelFrame(self.custom_frame, text="Detected Peaks", padding=10)
        frame.pack(fill="x", padx=5, pady=5)

        cols = ["Position", "Intensity", "Relative %"]
        tree = ttk.Treeview(frame, columns=cols, show="headings", height=5)

        for col in cols:
            tree.heading(col, text=col)
            tree.column(col, width=80, anchor="center")

        if self.peak_positions and self.peak_heights:
            max_height = max(self.peak_heights)
            for pos, height in zip(self.peak_positions, self.peak_heights):
                rel = (height / max_height) * 100
                pos_str = f"{pos:.2f}"
                height_str = f"{height:.4g}"
                rel_str = f"{rel:.1f}%"
                tree.insert("", "end", values=(pos_str, height_str, rel_str))
        else:
            tree.insert("", "end", values=("No peaks", "", ""))

        scrollbar = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scrollbar.set)

        tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

    def _create_overlay_plot(self):
        """Create overlay plot for multiple spectra."""
        frame = ttk.LabelFrame(self.custom_frame, text="Spectra Overlay", padding=10)
        frame.pack(fill="both", expand=True, padx=5, pady=5)

        fig = Figure(figsize=(5, 3), dpi=100)
        ax = fig.add_subplot(111)

        ax.set_xlabel(self.x_col if self.x_col else "X-axis")
        ax.set_ylabel(self.y_col if self.y_col else "Intensity")
        ax.set_title("Multiple Spectra")
        ax.grid(True, linestyle=':', alpha=0.6)

        # This would need to be enhanced to handle multiple spectra
        # For now, just show a message
        ax.text(0.5, 0.5, "Multiple spectra overlay - coming in P2",
               ha='center', va='center', transform=ax.transAxes, fontsize=10)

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
        self._find_peaks()

        # Update base sections
        super().refresh()

        # Rebuild custom UI
        if hasattr(self, 'custom_frame'):
            self.custom_frame.destroy()

        self.custom_frame = ttk.Frame(self.frame)
        self.custom_frame.pack(fill=tk.BOTH, expand=True, padx=2, pady=2)

        self._add_custom_widgets()
