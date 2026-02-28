"""
Physics / Test & Measurement Right Panel
==========================================
P1 operations:
  Summary  : N data points, signal range, sample rate (if present)
  Validate : Non-zero signal, no NaN, sample-rate consistency
  Quick    : Descriptive stats (mean/RMS/peak), SNR, crest factor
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


class PhysicsPanel(FieldPanelBase):
    PANEL_ID = "physics"
    PANEL_NAME = "Physics / Test"
    PANEL_ICON = "📡"
    DETECT_COLUMNS = ['signal', 'amplitude', 'voltage', 'current',
                      'time', 'frequency', 'power', 'acceleration',
                      'force', 'pressure', 'displacement']
    is_right_panel = True

    def __init__(self, parent, app):
        super().__init__(parent, app)

        # Initialize data storage
        self.time = []
        self.signal = []
        self.sample_rate = None
        self.figures = []
        self.samples = []

        # Derived values
        self.mean = None
        self.rms = None
        self.peak = None
        self.crest_factor = None
        self.snr = None
        self.dominant_freq = None

        # Load data and compute
        self.refresh()

    def _extract_data(self):
        """Extract time-series data from samples."""
        self.time = []
        self.signal = []
        self.sample_rate = None

        if not self.samples:
            return

        # Find columns
        time_col = self._find_column(self.samples, 'time', 't', 'timestamp')
        signal_col = self._find_column(self.samples, 'signal', 'amplitude',
                                       'voltage', 'current', 'acceleration',
                                       'force', 'pressure', 'displacement')

        if not signal_col:
            return

        # Extract signal data
        for sample in self.samples:
            s = self._tof(sample.get(signal_col))
            if s is not None:
                self.signal.append(s)

        # Extract time data if available
        if time_col:
            for sample in self.samples:
                t = self._tof(sample.get(time_col))
                if t is not None:
                    self.time.append(t)

            # Calculate sample rate from time differences
            if len(self.time) > 1:
                time_diffs = np.diff(self.time)
                mean_dt = np.mean(time_diffs)
                if mean_dt > 0:
                    self.sample_rate = 1.0 / mean_dt

        # Calculate statistics
        self._calculate_stats()

    def _calculate_stats(self):
        """Calculate signal statistics."""
        if not self.signal:
            return

        signal_array = np.array(self.signal)

        # Basic stats
        self.mean = np.mean(signal_array)
        self.rms = np.sqrt(np.mean(signal_array**2))
        self.peak = np.max(np.abs(signal_array))

        # Crest factor
        if self.rms > 0:
            self.crest_factor = self.peak / self.rms

        # Estimate SNR (simplified)
        # Use standard deviation as noise estimate
        noise_std = np.std(signal_array)
        if noise_std > 0 and self.peak > noise_std * 3:
            self.snr = 20 * math.log10(self.peak / noise_std)

        # Dominant frequency (if we have time data)
        if len(self.signal) > 10 and self.sample_rate:
            try:
                from scipy import signal as scipy_signal
                frequencies, power = scipy_signal.periodogram(
                    signal_array, fs=self.sample_rate
                )
                dominant_idx = np.argmax(power[1:]) + 1  # Skip DC
                self.dominant_freq = frequencies[dominant_idx]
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

        if self.signal:
            rows.append(("Signal range", f"{min(self.signal):.3g} - {max(self.signal):.3g}"))

        if self.sample_rate:
            rows.append(("Sample rate", f"{self.sample_rate:.1f} Hz"))

        if self.time and len(self.time) > 1:
            duration = max(self.time) - min(self.time)
            rows.append(("Duration", f"{duration:.3f} s"))

        return rows

    def _calc_validation(self, samples, columns):
        """Data validation."""
        rows = []

        if not samples:
            rows.append((WARN_ICON, "No data"))
            return rows

        # Check for signal column
        signal_col = self._find_column(samples, 'signal', 'amplitude',
                                      'voltage', 'current')
        if signal_col:
            rows.append((OK_ICON, f"Signal: {signal_col}"))
        else:
            rows.append((ERROR_ICON, "No signal column"))

        # Check for missing values
        if self.signal:
            missing = len(samples) - len(self.signal)
            if missing == 0:
                rows.append((OK_ICON, "Complete data"))
            else:
                rows.append((WARN_ICON, f"{missing} missing values"))

        # Check for zero signal
        if self.signal and all(v == 0 for v in self.signal):
            rows.append((WARN_ICON, "All signal values = 0"))

        # Check time regularity
        if len(self.time) > 2:
            time_diffs = np.diff(self.time)
            mean_dt = np.mean(time_diffs)
            if mean_dt > 0:
                cv = np.std(time_diffs) / mean_dt
                if cv < 0.01:
                    rows.append((OK_ICON, "Regular sampling"))
                else:
                    rows.append((WARN_ICON, "Irregular sampling"))

        return rows

    def _calc_quick(self, samples, columns):
        """Quick calculations."""
        rows = []

        if self.mean is not None:
            rows.append(("Mean", f"{self.mean:.4g}"))

        if self.rms is not None:
            rows.append(("RMS", f"{self.rms:.4g}"))

        if self.peak is not None:
            rows.append(("Peak", f"{self.peak:.4g}"))

        if self.crest_factor is not None:
            status = " ⚠" if self.crest_factor > 3 else ""
            rows.append(("Crest factor", f"{self.crest_factor:.2f}{status}"))

        if self.snr is not None:
            rows.append(("SNR", f"{self.snr:.1f} dB"))

        if self.dominant_freq is not None:
            rows.append(("Dominant freq", f"{self.dominant_freq:.1f} Hz"))

        return rows

    # ----------------------------------------------------------------------
    # Custom UI elements
    # ----------------------------------------------------------------------
    def _add_custom_widgets(self):
        """Add custom widgets after base class sections."""
        self.custom_frame = ttk.Frame(self.frame)
        self.custom_frame.pack(fill=tk.BOTH, expand=True, padx=2, pady=2)

        self._create_time_plot()
        self._create_fft_plot()
        self._create_stats_display()

    def _create_time_plot(self):
        """Create time-domain plot."""
        frame = ttk.LabelFrame(self.custom_frame, text="Time Domain", padding=10)
        frame.pack(fill="both", expand=True, padx=5, pady=5)

        fig = Figure(figsize=(5, 3), dpi=100)
        ax = fig.add_subplot(111)

        ax.set_xlabel("Time (s)" if self.time else "Sample")
        ax.set_ylabel("Amplitude")
        ax.set_title("Signal Waveform")
        ax.grid(True, linestyle=':', alpha=0.6)

        if self.signal:
            x = self.time if self.time and len(self.time) == len(self.signal) else range(len(self.signal))
            ax.plot(x, self.signal, 'b-', linewidth=1.5, alpha=0.7)

            # Add mean line
            if self.mean is not None:
                ax.axhline(y=self.mean, color='r', linestyle='--',
                          alpha=0.5, label=f'Mean = {self.mean:.3g}')

            # Add peak markers
            max_idx = np.argmax(self.signal)
            min_idx = np.argmin(self.signal)
            ax.plot(x[max_idx], self.signal[max_idx], 'ro', markersize=6)
            ax.plot(x[min_idx], self.signal[min_idx], 'go', markersize=6)

            ax.legend()
        else:
            ax.text(0.5, 0.5, "No signal data", ha='center', va='center',
                   transform=ax.transAxes, fontsize=12)

        canvas = FigureCanvasTkAgg(fig, master=frame)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True)
        self.figures.append(fig)

    def _create_fft_plot(self):
        """Create frequency domain plot."""
        frame = ttk.LabelFrame(self.custom_frame, text="Frequency Domain", padding=10)
        frame.pack(fill="both", expand=True, padx=5, pady=5)

        fig = Figure(figsize=(5, 3), dpi=100)
        ax = fig.add_subplot(111)

        if len(self.signal) > 10 and self.sample_rate:
            try:
                from scipy import signal as scipy_signal
                frequencies, power = scipy_signal.periodogram(
                    self.signal, fs=self.sample_rate
                )

                ax.semilogy(frequencies[1:], power[1:], 'b-', linewidth=1.5)
                ax.set_xlabel("Frequency (Hz)")
                ax.set_ylabel("Power Spectral Density")
                ax.set_title("Frequency Spectrum")
                ax.grid(True, linestyle=':', alpha=0.6)

                if self.dominant_freq:
                    ax.axvline(x=self.dominant_freq, color='r', linestyle='--',
                              alpha=0.7, label=f'Dominant: {self.dominant_freq:.1f} Hz')
                    ax.legend()
            except:
                ax.text(0.5, 0.5, "FFT failed", ha='center', va='center',
                       transform=ax.transAxes, fontsize=12)
        else:
            ax.text(0.5, 0.5, "Need more data for FFT", ha='center', va='center',
                   transform=ax.transAxes, fontsize=12)

        canvas = FigureCanvasTkAgg(fig, master=frame)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True)
        self.figures.append(fig)

    def _create_stats_display(self):
        """Create statistics display panel."""
        frame = ttk.LabelFrame(self.custom_frame, text="Signal Statistics", padding=10)
        frame.pack(fill="x", padx=5, pady=5)

        # Create a grid of statistics
        stats_frame = ttk.Frame(frame)
        stats_frame.pack(fill="x")

        stats = [
            ("Mean", f"{self.mean:.4g}" if self.mean is not None else "N/A"),
            ("RMS", f"{self.rms:.4g}" if self.rms is not None else "N/A"),
            ("Peak", f"{self.peak:.4g}" if self.peak is not None else "N/A"),
            ("Peak-Peak", f"{self.peak - (-self.peak):.4g}" if self.peak else "N/A"),
            ("Crest Factor", f"{self.crest_factor:.2f}" if self.crest_factor else "N/A"),
            ("SNR", f"{self.snr:.1f} dB" if self.snr else "N/A"),
            ("Sample Rate", f"{self.sample_rate:.1f} Hz" if self.sample_rate else "N/A"),
            ("Dominant Freq", f"{self.dominant_freq:.1f} Hz" if self.dominant_freq else "N/A"),
        ]

        # Display in two columns
        left_col = ttk.Frame(stats_frame)
        left_col.pack(side=tk.LEFT, fill="both", expand=True, padx=5)

        right_col = ttk.Frame(stats_frame)
        right_col.pack(side=tk.RIGHT, fill="both", expand=True, padx=5)

        for i, (name, value) in enumerate(stats):
            col = left_col if i % 2 == 0 else right_col
            row = ttk.Frame(col)
            row.pack(fill="x", pady=2)

            ttk.Label(row, text=f"{name}:", font=("Segoe UI", 9, "bold"),
                     width=12, anchor="w").pack(side=tk.LEFT)
            ttk.Label(row, text=value, width=12, anchor="w").pack(side=tk.LEFT)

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
