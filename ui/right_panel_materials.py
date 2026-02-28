"""
Materials Characterisation Right Panel
=========================================
P1 operations:
  Summary  : N tests, mean UTS, mean elongation
  Validate : Stress > 0, strain > 0, no missing values
  Quick    : Young's modulus E, UTS, yield strength (0.2% offset)
"""

import tkinter as tk
from tkinter import ttk
import numpy as np
import matplotlib
matplotlib.use('TkAgg')
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

from .right_panel import FieldPanelBase, OK_ICON, WARN_ICON, ERROR_ICON, INFO_ICON


class MaterialsPanel(FieldPanelBase):
    PANEL_ID = "materials"
    PANEL_NAME = "Materials Characterisation"
    PANEL_ICON = "🔩"
    DETECT_COLUMNS = ['stress', 'strain', 'force', 'displacement',
                      'uts', 'yield', 'hardness', 'elongation', 'youngs']
    is_right_panel = True

    def __init__(self, parent, app):
        super().__init__(parent, app)

        # Initialize data storage
        self.stress = []
        self.strain = []
        self.uts = None
        self.yield_stress = None
        self.youngs_modulus = None
        self.elongation = None
        self.figures = []
        self.samples = []

        # Load data and compute
        self.refresh()

    def _extract_data(self):
        """Extract mechanical testing data from samples."""
        self.stress = []
        self.strain = []
        self.uts = None
        self.yield_stress = None
        self.youngs_modulus = None
        self.elongation = None

        if not self.samples:
            return

        # Find columns
        stress_col = self._find_column(self.samples, 'stress', 'sigma')
        strain_col = self._find_column(self.samples, 'strain', 'epsilon')
        force_col = self._find_column(self.samples, 'force', 'load')
        disp_col = self._find_column(self.samples, 'displacement', 'disp')

        # Pre-calculated parameters
        uts_col = self._find_column(self.samples, 'uts', 'tensile_strength')
        yield_col = self._find_column(self.samples, 'yield', 'yield_strength')
        youngs_col = self._find_column(self.samples, 'youngs', 'modulus', 'e')
        elongation_col = self._find_column(self.samples, 'elongation', 'strain_at_break')

        # Extract stress-strain data
        if stress_col and strain_col:
            for sample in self.samples:
                s = self._tof(sample.get(stress_col))
                e = self._tof(sample.get(strain_col))
                if s is not None and e is not None:
                    self.stress.append(s)
                    self.strain.append(e)

        # Sort by strain for proper curve
        if self.stress and self.strain:
            pairs = sorted(zip(self.strain, self.stress))
            self.strain, self.stress = zip(*pairs)

        # Extract pre-calculated parameters
        if uts_col:
            uts_vals = [self._tof(s.get(uts_col)) for s in self.samples if self._tof(s.get(uts_col)) is not None]
            self.uts = np.mean(uts_vals) if uts_vals else None

        if yield_col:
            yield_vals = [self._tof(s.get(yield_col)) for s in self.samples if self._tof(s.get(yield_col)) is not None]
            self.yield_stress = np.mean(yield_vals) if yield_vals else None

        if youngs_col:
            e_vals = [self._tof(s.get(youngs_col)) for s in self.samples if self._tof(s.get(youngs_col)) is not None]
            self.youngs_modulus = np.mean(e_vals) if e_vals else None

        if elongation_col:
            el_vals = [self._tof(s.get(elongation_col)) for s in self.samples if self._tof(s.get(elongation_col)) is not None]
            self.elongation = np.mean(el_vals) if el_vals else None

        # Calculate parameters if not provided
        if self.uts is None and self.stress:
            self.uts = max(self.stress)

        if self.youngs_modulus is None and len(self.stress) > 10:
            self._calculate_youngs_modulus()

        if self.elongation is None and self.strain:
            self.elongation = max(self.strain)

    def _calculate_youngs_modulus(self):
        """Calculate Young's modulus from elastic region."""
        if len(self.stress) < 10 or len(self.strain) < 10:
            return

        # Assume first 20% of strain is elastic
        strain_array = np.array(self.strain)
        stress_array = np.array(self.stress)

        max_strain = max(strain_array)
        elastic_limit = max_strain * 0.2

        # Get elastic region data
        elastic_indices = strain_array <= elastic_limit
        if sum(elastic_indices) < 3:
            return

        e_strain = strain_array[elastic_indices]
        e_stress = stress_array[elastic_indices]

        # Linear regression
        from scipy import stats
        try:
            slope, intercept, r_value, p_value, std_err = stats.linregress(e_strain, e_stress)
            self.youngs_modulus = slope / 1000  # Convert MPa to GPa if needed
            self.modulus_r2 = r_value**2
        except:
            pass

    def _calculate_yield_strength(self):
        """Calculate 0.2% offset yield strength."""
        if self.youngs_modulus is None or len(self.stress) < 10:
            return

        # 0.2% offset line
        offset = 0.002  # 0.2% strain
        stress_array = np.array(self.stress)
        strain_array = np.array(self.strain)

        # Find intersection of stress-strain curve with offset line
        offset_line = self.youngs_modulus * 1000 * (strain_array - offset)

        # Find where curve crosses above offset line
        diff = stress_array - offset_line
        crossover = np.where(diff > 0)[0]

        if len(crossover) > 0:
            idx = crossover[0]
            self.yield_stress = stress_array[idx]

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

        if self.uts:
            rows.append(("UTS", f"{self.uts:.1f} MPa"))

        if self.youngs_modulus:
            rows.append(("Young's modulus", f"{self.youngs_modulus:.1f} GPa"))

        if self.elongation:
            rows.append(("Elongation", f"{self.elongation*100:.1f}%"))

        if self.yield_stress:
            rows.append(("Yield strength", f"{self.yield_stress:.1f} MPa"))

        return rows

    def _calc_validation(self, samples, columns):
        """Data validation."""
        rows = []

        if not samples:
            rows.append((WARN_ICON, "No data"))
            return rows

        # Check for required columns
        stress_col = self._find_column(samples, 'stress')
        strain_col = self._find_column(samples, 'strain')

        if stress_col:
            rows.append((OK_ICON, f"Stress column: {stress_col}"))
        else:
            rows.append((INFO_ICON, "No stress column"))

        if strain_col:
            rows.append((OK_ICON, f"Strain column: {strain_col}"))
        else:
            rows.append((INFO_ICON, "No strain column"))

        # Validate values
        if self.stress:
            neg_stress = sum(1 for v in self.stress if v < 0)
            if neg_stress == 0:
                rows.append((OK_ICON, "All stress ≥0"))
            else:
                rows.append((WARN_ICON, f"{neg_stress} negative stress"))

        if self.strain:
            neg_strain = sum(1 for v in self.strain if v < 0)
            if neg_strain == 0:
                rows.append((OK_ICON, "All strain ≥0"))
            else:
                rows.append((WARN_ICON, f"{neg_strain} negative strain"))

        # Check for missing data
        missing = sum(1 for s in samples
                     if s.get(stress_col) is None and s.get(strain_col) is None)
        if missing > 0:
            rows.append((WARN_ICON, f"{missing} empty rows"))

        return rows

    def _calc_quick(self, samples, columns):
        """Quick calculations."""
        rows = []

        if self.youngs_modulus:
            rows.append(("Young's modulus", f"{self.youngs_modulus:.1f} GPa"))
            if hasattr(self, 'modulus_r2'):
                rows.append(("R²", f"{self.modulus_r2:.4f}"))

        if self.uts:
            rows.append(("UTS", f"{self.uts:.1f} MPa"))

        if self.yield_stress:
            rows.append(("Yield strength", f"{self.yield_stress:.1f} MPa"))
        elif self.youngs_modulus:
            # Try to calculate yield strength
            self._calculate_yield_strength()
            if self.yield_stress:
                rows.append(("Yield (0.2%)", f"{self.yield_stress:.1f} MPa"))

        if self.elongation:
            rows.append(("Elongation", f"{self.elongation*100:.1f}%"))

        # Toughness (area under curve)
        if len(self.stress) > 1 and len(self.strain) > 1:
            try:
                toughness = np.trapz(self.stress, self.strain)
                rows.append(("Toughness", f"{toughness:.2f} MJ/m³"))
            except:
                pass

        return rows

    # ----------------------------------------------------------------------
    # Custom UI elements
    # ----------------------------------------------------------------------
    def _add_custom_widgets(self):
        """Add custom widgets after base class sections."""
        self.custom_frame = ttk.Frame(self.frame)
        self.custom_frame.pack(fill=tk.BOTH, expand=True, padx=2, pady=2)

        self._create_stress_strain_plot()
        self._create_parameters_table()
        self._create_hardness_converter()

    def _create_stress_strain_plot(self):
        """Create stress-strain curve plot."""
        frame = ttk.LabelFrame(self.custom_frame, text="Stress-Strain Curve", padding=10)
        frame.pack(fill="both", expand=True, padx=5, pady=5)

        fig = Figure(figsize=(5, 4), dpi=100)
        ax = fig.add_subplot(111)

        ax.set_xlabel("Strain")
        ax.set_ylabel("Stress (MPa)")
        ax.set_title("Tensile Test")
        ax.grid(True, linestyle=':', alpha=0.6)

        if self.stress and self.strain:
            ax.plot(self.strain, self.stress, 'b-', linewidth=2, label='Stress-Strain')

            # Mark UTS
            if self.uts:
                idx = np.argmax(self.stress)
                ax.plot(self.strain[idx], self.stress[idx], 'ro', markersize=8, label='UTS')
                ax.annotate(f'UTS: {self.uts:.0f} MPa',
                           (self.strain[idx], self.stress[idx]),
                           xytext=(10, 10), textcoords='offset points')

            # Mark yield strength
            if self.yield_stress:
                idx = np.argmin(np.abs(np.array(self.stress) - self.yield_stress))
                ax.plot(self.strain[idx], self.stress[idx], 'go', markersize=8, label='Yield')
                ax.annotate(f'Yield: {self.yield_stress:.0f} MPa',
                           (self.strain[idx], self.stress[idx]),
                           xytext=(10, -15), textcoords='offset points')

            # Show elastic region
            if self.youngs_modulus:
                max_strain = max(self.strain) * 0.2
                e_strain = np.linspace(0, max_strain, 100)
                e_stress = self.youngs_modulus * 1000 * e_strain
                ax.plot(e_strain, e_stress, 'r--', linewidth=1,
                       label=f'E = {self.youngs_modulus:.1f} GPa')

            ax.legend(loc='lower right')
        else:
            ax.text(0.5, 0.5, "No stress-strain data", ha='center', va='center',
                   transform=ax.transAxes, fontsize=12)

        canvas = FigureCanvasTkAgg(fig, master=frame)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True)
        self.figures.append(fig)

    def _create_parameters_table(self):
        """Create table of mechanical properties."""
        frame = ttk.LabelFrame(self.custom_frame, text="Mechanical Properties", padding=10)
        frame.pack(fill="x", padx=5, pady=5)

        # Create a grid of parameters
        params_frame = ttk.Frame(frame)
        params_frame.pack(fill="x")

        properties = [
            ("Young's modulus", f"{self.youngs_modulus:.1f} GPa" if self.youngs_modulus else "N/A"),
            ("UTS", f"{self.uts:.1f} MPa" if self.uts else "N/A"),
            ("Yield strength", f"{self.yield_stress:.1f} MPa" if self.yield_stress else "N/A"),
            ("Elongation", f"{self.elongation*100:.1f}%" if self.elongation else "N/A"),
        ]

        for i, (prop, value) in enumerate(properties):
            row = ttk.Frame(params_frame)
            row.pack(fill="x", pady=2)

            ttk.Label(row, text=f"{prop}:", font=("Segoe UI", 9, "bold"),
                     width=20, anchor="w").pack(side=tk.LEFT, padx=5)
            ttk.Label(row, text=value, width=15, anchor="w").pack(side=tk.LEFT, padx=5)

    def _create_hardness_converter(self):
        """Create hardness converter tool."""
        frame = ttk.LabelFrame(self.custom_frame, text="Hardness Converter", padding=10)
        frame.pack(fill="x", padx=5, pady=5)

        # Find hardness column
        hardness_col = self._find_column(self.samples, 'hardness', 'hv', 'hrc', 'hb')

        if hardness_col:
            # Show average hardness
            hardness_vals = []
            for s in self.samples:
                h = self._tof(s.get(hardness_col))
                if h is not None:
                    hardness_vals.append(h)

            if hardness_vals:
                avg_hardness = np.mean(hardness_vals)

                row = ttk.Frame(frame)
                row.pack(fill="x", pady=2)

                ttk.Label(row, text=f"Mean {hardness_col}:",
                         font=("Segoe UI", 9, "bold")).pack(side=tk.LEFT, padx=5)
                ttk.Label(row, text=f"{avg_hardness:.1f}").pack(side=tk.LEFT, padx=5)

                # Rough conversions (approximate)
                if 'hv' in hardness_col.lower() or 'vickers' in hardness_col.lower():
                    uts_est = avg_hardness * 3.2  # Rough HV to MPa
                    ttk.Label(row, text=f"≈ {uts_est:.0f} MPa UTS").pack(side=tk.LEFT, padx=20)
        else:
            ttk.Label(frame, text="Enter hardness value to convert:").pack(anchor="w", pady=2)

            input_frame = ttk.Frame(frame)
            input_frame.pack(fill="x", pady=2)

            self.hardness_entry = ttk.Entry(input_frame, width=10)
            self.hardness_entry.pack(side=tk.LEFT, padx=5)

            self.hardness_scale = ttk.Combobox(input_frame, values=["HV", "HRC", "HB"],
                                               state="readonly", width=5)
            self.hardness_scale.set("HV")
            self.hardness_scale.pack(side=tk.LEFT, padx=5)

            ttk.Button(input_frame, text="Convert",
                      command=self._convert_hardness).pack(side=tk.LEFT, padx=5)

            self.hardness_result = ttk.Label(frame, text="")
            self.hardness_result.pack(anchor="w", pady=2)

    def _convert_hardness(self):
        """Convert hardness values (simplified approximations)."""
        try:
            value = float(self.hardness_entry.get())
            scale = self.hardness_scale.get()

            if scale == "HV":
                uts = value * 3.2  # HV to MPa (approximate)
                result = f"≈ {uts:.0f} MPa UTS"
            elif scale == "HRC":
                # Complex conversion, simplified
                result = f"HRC {value} ≈ {value*10:.0f} ksi (approx)"
            else:  # HB
                uts = value * 3.5  # HB to MPa (approximate)
                result = f"≈ {uts:.0f} MPa UTS"

            self.hardness_result.config(text=result)
        except:
            self.hardness_result.config(text="Invalid input")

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
