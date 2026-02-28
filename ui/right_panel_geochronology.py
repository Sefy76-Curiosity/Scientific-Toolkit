"""
Geochronology Right Panel (U-Pb)
==================================
P1 operations:
  Summary  : N analyses, mean 206Pb/238U age, age range
  Validate : Concordance filter (>±10% flagged), required columns
  Quick    : Mean age ± 2σ, MSWD, % concordant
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

# Decay constants
L238 = 1.55125e-10  # 238U decay constant (a⁻¹)
L235 = 9.8485e-10   # 235U decay constant (a⁻¹)


class GeochronologyPanel(FieldPanelBase):
    PANEL_ID = "geochronology"
    PANEL_NAME = "Geochronology"
    PANEL_ICON = "⏳"
    DETECT_COLUMNS = ['206pb', '238u', '207pb', '235u', 'pb206', 'u238', 'pb207', 'age']
    is_right_panel = True

    def __init__(self, parent, app):
        super().__init__(parent, app)

        # Initialize data storage
        self.ages_206 = []
        self.ages_207 = []
        self.ratios_206 = []
        self.ratios_207 = []
        self.discordance = []
        self.figures = []
        self.samples = []

        # Load data and compute
        self.refresh()

    def _extract_data(self):
        """Extract U-Pb data from samples."""
        self.ages_206 = []
        self.ages_207 = []
        self.ratios_206 = []
        self.ratios_207 = []
        self.discordance = []

        if not self.samples:
            return

        # Find ratio columns
        r206_col = self._find_column(self.samples, '206pb/238', 'pb206_u238', '206_238', 'r206')
        r207_col = self._find_column(self.samples, '207pb/235', 'pb207_u235', '207_235', 'r207')

        # Find direct age columns
        age206_col = self._find_column(self.samples, '206_age', 'age206', 'age_206')
        age207_col = self._find_column(self.samples, '207_age', 'age207', 'age_207')

        for sample in self.samples:
            # Try direct ages first
            if age206_col:
                age = self._tof(sample.get(age206_col))
                if age and age > 0:
                    self.ages_206.append(age)

            # Otherwise calculate from ratios
            if r206_col and not self.ages_206:
                r206 = self._tof(sample.get(r206_col))
                if r206 and r206 > 0:
                    self.ratios_206.append(r206)
                    age = self._calc_age_238(r206)
                    if age:
                        self.ages_206.append(age)

            if r207_col:
                r207 = self._tof(sample.get(r207_col))
                if r207 and r207 > 0:
                    self.ratios_207.append(r207)
                    age = self._calc_age_235(r207)
                    if age:
                        self.ages_207.append(age)

            # Calculate discordance if both ages available
            if len(self.ages_206) > 0 and len(self.ages_207) > 0:
                idx = min(len(self.ages_206), len(self.ages_207)) - 1
                if idx >= 0:
                    disc = abs(1 - self.ages_207[idx] / self.ages_206[idx]) * 100
                    self.discordance.append(disc)

    def _calc_age_238(self, ratio):
        """Calculate 206Pb/238U age in Ma."""
        try:
            return math.log(1 + ratio) / L238 / 1e6
        except:
            return None

    def _calc_age_235(self, ratio):
        """Calculate 207Pb/235U age in Ma."""
        try:
            return math.log(1 + ratio) / L235 / 1e6
        except:
            return None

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
        rows.append(("N analyses", str(n)))

        if self.ages_206:
            mean_age = np.mean(self.ages_206)
            min_age = min(self.ages_206)
            max_age = max(self.ages_206)
            rows.append(("Mean ²⁰⁶Pb/²³⁸U age", f"{mean_age:.1f} Ma"))
            rows.append(("Age range", f"{min_age:.0f}-{max_age:.0f} Ma"))

            if len(self.ages_206) > 1:
                sd = np.std(self.ages_206)
                rows.append(("1σ uncertainty", f"±{sd:.1f} Ma"))

        return rows

    def _calc_validation(self, samples, columns):
        """Data validation."""
        rows = []

        if not samples:
            rows.append((WARN_ICON, "No data"))
            return rows

        # Check for required columns
        r206_col = self._find_column(samples, '206pb/238', 'pb206_u238', '206_238')
        r207_col = self._find_column(samples, '207pb/235', 'pb207_u235', '207_235')

        if r206_col:
            rows.append((OK_ICON, "²⁰⁶Pb/²³⁸U found"))
        else:
            rows.append((WARN_ICON, "No ²⁰⁶Pb/²³⁸U column"))

        if r207_col:
            rows.append((OK_ICON, "²⁰⁷Pb/²³⁵U found"))

        # Check concordance
        if self.discordance:
            discordant = sum(1 for d in self.discordance if d > 10)
            if discordant == 0:
                rows.append((OK_ICON, "All analyses concordant"))
            else:
                rows.append((WARN_ICON, f"{discordant} discordant >10%"))

        return rows

    def _calc_quick(self, samples, columns):
        """Quick calculations."""
        rows = []

        if not self.ages_206:
            rows.append(("Status", "No age data"))
            return rows

        # Weighted mean and MSWD
        n = len(self.ages_206)
        mean_age = np.mean(self.ages_206)
        sd = np.std(self.ages_206) if n > 1 else 0
        se = sd / math.sqrt(n) if n > 1 else 0

        rows.append(("Weighted mean", f"{mean_age:.1f} Ma"))
        rows.append(("2σ (2×SD)", f"±{2*sd:.1f} Ma"))

        if n > 1 and se > 0:
            mswd = (sd / se) ** 2
            rows.append(("MSWD", f"{mswd:.2f}"))

        # % concordant
        if self.discordance:
            concordant = sum(1 for d in self.discordance if d <= 10)
            pct_conc = (concordant / len(self.discordance)) * 100
            rows.append(("% concordant", f"{pct_conc:.0f}%"))

        return rows

    # ----------------------------------------------------------------------
    # Custom UI elements
    # ----------------------------------------------------------------------
    def _add_custom_widgets(self):
        """Add custom widgets after base class sections."""
        self.custom_frame = ttk.Frame(self.frame)
        self.custom_frame.pack(fill=tk.BOTH, expand=True, padx=2, pady=2)

        self._create_concordia_plot()
        self._create_age_histogram()
        self._create_data_table()

    def _create_concordia_plot(self):
        """Create Wetherill concordia plot."""
        frame = ttk.LabelFrame(self.custom_frame, text="Concordia Diagram", padding=10)
        frame.pack(fill="both", expand=True, padx=5, pady=5)

        fig = Figure(figsize=(5, 4), dpi=100)
        ax = fig.add_subplot(111)
        ax.set_xlabel("²⁰⁷Pb/²³⁵U")
        ax.set_ylabel("²⁰⁶Pb/²³⁸U")
        ax.set_title("Wetherill Concordia")
        ax.grid(True, linestyle=':', alpha=0.6)

        # Plot concordia curve
        t_values = np.linspace(10, 4500, 100)  # ages in Ma
        r207 = [np.exp(L235 * t * 1e6) - 1 for t in t_values]
        r206 = [np.exp(L238 * t * 1e6) - 1 for t in t_values]
        ax.plot(r207, r206, 'k-', linewidth=2, label='Concordia')

        # Plot data points
        if self.ratios_206 and self.ratios_207:
            # Need to pair up ratios
            min_len = min(len(self.ratios_206), len(self.ratios_207))
            ax.scatter(self.ratios_207[:min_len], self.ratios_206[:min_len],
                      c='red', edgecolors='black', s=50, zorder=5, alpha=0.7)

            # Add age ticks
            for t in [500, 1000, 2000, 3000]:
                x = np.exp(L235 * t * 1e6) - 1
                y = np.exp(L238 * t * 1e6) - 1
                ax.plot(x, y, 'ko', markersize=3)
                ax.annotate(f"{t} Ma", (x, y), xytext=(5, 5),
                           textcoords='offset points', fontsize=8)
        else:
            ax.text(0.5, 0.5, "No ratio data to plot", ha='center', va='center',
                   transform=ax.transAxes, fontsize=10)

        ax.legend(loc='lower right')

        # Set reasonable axis limits
        if self.ratios_206 and self.ratios_207:
            max_x = max(self.ratios_207) * 1.1
            max_y = max(self.ratios_206) * 1.1
            ax.set_xlim(0, max_x)
            ax.set_ylim(0, max_y)

        canvas = FigureCanvasTkAgg(fig, master=frame)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True)
        self.figures.append(fig)

    def _create_age_histogram(self):
        """Create histogram of ages."""
        frame = ttk.LabelFrame(self.custom_frame, text="Age Distribution", padding=10)
        frame.pack(fill="both", expand=True, padx=5, pady=5)

        fig = Figure(figsize=(5, 3), dpi=100)
        ax = fig.add_subplot(111)
        ax.set_xlabel("Age (Ma)")
        ax.set_ylabel("Frequency")
        ax.set_title("²⁰⁶Pb/²³⁸U Age Distribution")
        ax.grid(True, linestyle=':', alpha=0.6)

        if self.ages_206:
            n_bins = max(5, min(20, len(self.ages_206) // 3))
            ax.hist(self.ages_206, bins=n_bins, edgecolor='black',
                   alpha=0.7, color='steelblue')

            # Add statistics
            stats = (f"n = {len(self.ages_206)}\n"
                    f"mean = {np.mean(self.ages_206):.1f} Ma\n"
                    f"median = {np.median(self.ages_206):.1f} Ma")
            ax.text(0.95, 0.95, stats, transform=ax.transAxes,
                   fontsize=8, verticalalignment='top', horizontalalignment='right',
                   bbox=dict(boxstyle='round', facecolor='white', alpha=0.8))
        else:
            ax.text(0.5, 0.5, "No age data", ha='center', va='center',
                   transform=ax.transAxes, fontsize=10)

        canvas = FigureCanvasTkAgg(fig, master=frame)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True)
        self.figures.append(fig)

    def _create_data_table(self):
        """Create table of ages and discordance."""
        frame = ttk.LabelFrame(self.custom_frame, text="Analysis Details", padding=10)
        frame.pack(fill="x", padx=5, pady=5)

        cols = ["Sample", "²⁰⁶Pb/²³⁸U Age", "²⁰⁷Pb/²³⁵U Age", "Discordance"]
        tree = ttk.Treeview(frame, columns=cols, show="headings", height=6)

        for col in cols:
            tree.heading(col, text=col)
            tree.column(col, width=90, anchor="center")

        # Add data
        n = min(len(self.samples), len(self.ages_206))
        for i in range(n):
            sample_id = self.samples[i].get('Sample_ID', f"Sample {i+1}")
            if len(sample_id) > 10:
                sample_id = sample_id[:8] + "…"

            age206 = f"{self.ages_206[i]:.1f}" if i < len(self.ages_206) else "-"
            age207 = f"{self.ages_207[i]:.1f}" if i < len(self.ages_207) else "-"
            disc = f"{self.discordance[i]:.1f}%" if i < len(self.discordance) else "-"

            tree.insert("", "end", values=(sample_id, age206, age207, disc))

        scrollbar = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scrollbar.set)

        tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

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
