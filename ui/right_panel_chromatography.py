"""
Chromatography Right Panel (GC/HPLC/LC-MS)
=============================================
P1 operations:
  Summary  : N peaks, retention time range, area range
  Validate : Retention time > 0, area > 0, required columns
  Quick    : Area sum, R² of calibration, top peak identity
"""

import tkinter as tk
from tkinter import ttk
import numpy as np
from collections import Counter
import matplotlib
matplotlib.use('TkAgg')
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

from .right_panel import FieldPanelBase, OK_ICON, WARN_ICON, ERROR_ICON, INFO_ICON


class ChromatographyPanel(FieldPanelBase):
    PANEL_ID = "chromatography"
    PANEL_NAME = "Chromatography"
    PANEL_ICON = "🧪"
    DETECT_COLUMNS = ['retention_time', 'rt', 'peak_area', 'area',
                      'concentration', 'analyte', 'compound', 'peak_height']
    is_right_panel = True

    def __init__(self, parent, app):
        super().__init__(parent, app)

        # Initialize data storage
        self.retention_times = []
        self.areas = []
        self.heights = []
        self.compounds = []
        self.concentrations = []
        self.figures = []
        self.samples = []

        # Calibration data
        self.calibration_curve = None
        self.calibration_r2 = None
        self.calibration_slope = None
        self.calibration_intercept = None

        # Load data and compute
        self.refresh()

    def _extract_data(self):
        """Extract chromatographic data from samples."""
        self.retention_times = []
        self.areas = []
        self.heights = []
        self.compounds = []
        self.concentrations = []

        if not self.samples:
            return

        # Find columns
        rt_col = self._find_column(self.samples, 'retention_time', 'rt', 'ret_time', 'time')
        area_col = self._find_column(self.samples, 'peak_area', 'area', 'peak_area')
        height_col = self._find_column(self.samples, 'peak_height', 'height')
        compound_col = self._find_column(self.samples, 'compound', 'analyte', 'peak_name', 'name')
        conc_col = self._find_column(self.samples, 'concentration', 'conc', 'amount')

        for sample in self.samples:
            # Retention time
            if rt_col:
                rt = self._tof(sample.get(rt_col))
                if rt is not None and rt > 0:
                    self.retention_times.append(rt)

            # Peak area
            if area_col:
                area = self._tof(sample.get(area_col))
                if area is not None:
                    self.areas.append(area)

            # Peak height
            if height_col:
                height = self._tof(sample.get(height_col))
                if height is not None:
                    self.heights.append(height)

            # Compound name
            if compound_col:
                compound = sample.get(compound_col)
                if compound:
                    self.compounds.append(str(compound))

            # Concentration
            if conc_col:
                conc = self._tof(sample.get(conc_col))
                if conc is not None:
                    self.concentrations.append(conc)

        # Try to build calibration curve if we have both area and concentration
        if self.areas and self.concentrations and len(self.areas) == len(self.concentrations):
            self._build_calibration()

    def _build_calibration(self):
        """Build linear calibration curve from area vs concentration."""
        if len(self.areas) < 3:
            return

        x = np.array(self.concentrations)
        y = np.array(self.areas)

        # Remove any zeros or negatives
        mask = (x > 0) & (y > 0)
        x = x[mask]
        y = y[mask]

        if len(x) < 3:
            return

        # Linear regression
        from scipy import stats
        try:
            slope, intercept, r_value, p_value, std_err = stats.linregress(x, y)
            self.calibration_slope = slope
            self.calibration_intercept = intercept
            self.calibration_r2 = r_value**2
            self.calibration_curve = (x, y, slope * x + intercept)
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
        rows.append(("N peaks", str(n)))

        if self.retention_times:
            rows.append(("RT range", f"{min(self.retention_times):.2f}-{max(self.retention_times):.2f} min"))

        if self.areas:
            rows.append(("Total area", f"{sum(self.areas):.2e}"))
            rows.append(("Max area", f"{max(self.areas):.2e}"))

        if self.compounds:
            unique_compounds = len(set(self.compounds))
            rows.append(("Unique compounds", str(unique_compounds)))

        return rows

    def _calc_validation(self, samples, columns):
        """Data validation."""
        rows = []

        if not samples:
            rows.append((WARN_ICON, "No data"))
            return rows

        # Check for required columns
        rt_col = self._find_column(samples, 'retention_time', 'rt')
        area_col = self._find_column(samples, 'peak_area', 'area')

        if rt_col:
            rows.append((OK_ICON, f"RT column: {rt_col}"))
        else:
            rows.append((WARN_ICON, "No retention time column"))

        if area_col:
            rows.append((OK_ICON, f"Area column: {area_col}"))
        else:
            rows.append((INFO_ICON, "No area column"))

        # Validate retention times
        if self.retention_times:
            bad_rt = sum(1 for rt in self.retention_times if rt <= 0)
            if bad_rt == 0:
                rows.append((OK_ICON, "All RT > 0"))
            else:
                rows.append((WARN_ICON, f"{bad_rt} RT ≤ 0"))

        # Validate areas
        if self.areas:
            bad_area = sum(1 for a in self.areas if a < 0)
            if bad_area == 0:
                rows.append((OK_ICON, "All areas ≥ 0"))
            else:
                rows.append((ERROR_ICON, f"{bad_area} negative areas"))

        return rows

    def _calc_quick(self, samples, columns):
        """Quick calculations."""
        rows = []

        if self.areas:
            rows.append(("Total area", f"{sum(self.areas):.2e}"))

        # Most abundant peak
        if self.areas and self.compounds and len(self.areas) == len(self.compounds):
            max_idx = np.argmax(self.areas)
            top_compound = self.compounds[max_idx][:15]
            top_area = self.areas[max_idx]
            rows.append(("Top peak", f"{top_compound} ({top_area:.2e})"))
        elif self.areas:
            rows.append(("Max area", f"{max(self.areas):.2e}"))

        # Calibration quality
        if self.calibration_r2 is not None:
            rows.append(("Calibration R²", f"{self.calibration_r2:.4f}"))
            if self.calibration_r2 < 0.99:
                rows.append((WARN_ICON, "R² < 0.99"))

        # Number of compounds detected
        if self.compounds:
            compound_counts = Counter(self.compounds)
            rows.append(("Unique compounds", str(len(compound_counts))))

        return rows

    # ----------------------------------------------------------------------
    # Custom UI elements
    # ----------------------------------------------------------------------
    def _add_custom_widgets(self):
        """Add custom widgets after base class sections."""
        self.custom_frame = ttk.Frame(self.frame)
        self.custom_frame.pack(fill=tk.BOTH, expand=True, padx=2, pady=2)

        self._create_chromatogram()
        self._create_calibration_plot()
        self._create_peak_table()

    def _create_chromatogram(self):
        """Create simulated chromatogram."""
        frame = ttk.LabelFrame(self.custom_frame, text="Chromatogram", padding=10)
        frame.pack(fill="both", expand=True, padx=5, pady=5)

        fig = Figure(figsize=(5, 4), dpi=100)
        ax = fig.add_subplot(111)

        ax.set_xlabel("Retention Time (min)")
        ax.set_ylabel("Intensity")
        ax.set_title("Chromatogram")
        ax.grid(True, linestyle=':', alpha=0.6)

        if self.retention_times and self.areas:
            # Create simulated peaks (Gaussian shapes)
            rt_array = np.linspace(0, max(self.retention_times) * 1.1, 1000)
            signal = np.zeros_like(rt_array)

            for rt, area in zip(self.retention_times, self.areas):
                # Gaussian peak
                width = 0.1  # approximate peak width
                peak = area * np.exp(-((rt_array - rt) ** 2) / (2 * width ** 2))
                signal += peak

            ax.plot(rt_array, signal, 'b-', linewidth=1.5)

            # Mark peak positions
            ax.scatter(self.retention_times, [max(signal)] * len(self.retention_times),
                      c='red', s=20, zorder=5, alpha=0.7)

            # Label major peaks
            for i, (rt, area) in enumerate(zip(self.retention_times[:5], self.areas[:5])):
                if area > max(self.areas) * 0.1:  # Only label significant peaks
                    compound = self.compounds[i] if i < len(self.compounds) else f"Peak {i+1}"
                    ax.annotate(compound[:8], (rt, max(signal) * 0.9),
                               rotation=45, fontsize=8)
        else:
            ax.text(0.5, 0.5, "No chromatographic data", ha='center', va='center',
                   transform=ax.transAxes, fontsize=12)

        canvas = FigureCanvasTkAgg(fig, master=frame)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True)
        self.figures.append(fig)

    def _create_calibration_plot(self):
        """Create calibration curve plot."""
        frame = ttk.LabelFrame(self.custom_frame, text="Calibration Curve", padding=10)
        frame.pack(fill="both", expand=True, padx=5, pady=5)

        fig = Figure(figsize=(5, 3), dpi=100)
        ax = fig.add_subplot(111)

        if self.calibration_curve is not None:
            x, y, y_fit = self.calibration_curve

            ax.scatter(x, y, c='blue', s=50, alpha=0.7, label='Standards')
            ax.plot(x, y_fit, 'r-', linewidth=2,
                   label=f'R² = {self.calibration_r2:.4f}')

            ax.set_xlabel("Concentration")
            ax.set_ylabel("Peak Area")
            ax.set_title("Calibration Curve")
            ax.legend()
            ax.grid(True, linestyle=':', alpha=0.6)

            # Add equation
            if self.calibration_slope and self.calibration_intercept:
                eqn = f"y = {self.calibration_slope:.2e}x + {self.calibration_intercept:.2e}"
                ax.text(0.05, 0.95, eqn, transform=ax.transAxes,
                       fontsize=9, verticalalignment='top',
                       bbox=dict(boxstyle='round', facecolor='white', alpha=0.8))
        else:
            ax.text(0.5, 0.5, "Need area and concentration data\nfor calibration",
                   ha='center', va='center', transform=ax.transAxes,
                   fontsize=11, multialignment='center')

        canvas = FigureCanvasTkAgg(fig, master=frame)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True)
        self.figures.append(fig)

    def _create_peak_table(self):
        """Create table of detected peaks."""
        frame = ttk.LabelFrame(self.custom_frame, text="Peak List", padding=10)
        frame.pack(fill="x", padx=5, pady=5)

        cols = ["RT (min)", "Area", "Height", "Compound"]
        tree = ttk.Treeview(frame, columns=cols, show="headings", height=8)

        for col in cols:
            tree.heading(col, text=col)
            tree.column(col, width=90, anchor="center")

        # Add data
        n = min(len(self.retention_times), len(self.areas), 20)  # Show up to 20 peaks

        for i in range(n):
            rt = f"{self.retention_times[i]:.2f}" if i < len(self.retention_times) else "-"
            area = f"{self.areas[i]:.2e}" if i < len(self.areas) else "-"
            height = f"{self.heights[i]:.2e}" if i < len(self.heights) else "-"
            compound = self.compounds[i][:15] if i < len(self.compounds) else f"Peak {i+1}"

            tree.insert("", "end", values=(rt, area, height, compound))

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
