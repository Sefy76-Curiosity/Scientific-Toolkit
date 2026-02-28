"""
Solution / Water Chemistry Right Panel
========================================
P1 operations:
  Summary  : N samples, pH range, TDS range
  Validate : Charge Balance Error, pH 0-14, required ions
  Quick    : CBE%, hardness (mg/L CaCO3), water type hint
"""

import tkinter as tk
from tkinter import ttk
import numpy as np
import matplotlib
matplotlib.use('TkAgg')
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

from .right_panel import FieldPanelBase, OK_ICON, WARN_ICON, ERROR_ICON, INFO_ICON

# Equivalent weights (g/eq) for common ions
_EW = {
    'ca': 20.04, 'mg': 12.15, 'na': 22.99, 'k': 39.10,
    'hco3': 61.02, 'co3': 30.00, 'so4': 48.03, 'cl': 35.45, 'no3': 62.00,
}


class SolutionPanel(FieldPanelBase):
    PANEL_ID = "solution"
    PANEL_NAME = "Solution Chemistry"
    PANEL_ICON = "💧"
    DETECT_COLUMNS = ['ph', 'ec', 'tds', 'ca', 'mg', 'na', 'k',
                      'hco3', 'alkalinity', 'so4', 'cl', 'no3']
    is_right_panel = True

    def __init__(self, parent, app):
        super().__init__(parent, app)

        # Initialize data storage
        self.ph_vals = []
        self.ec_vals = []
        self.tds_vals = []
        self.cations = {'ca': [], 'mg': [], 'na': [], 'k': []}
        self.anions = {'hco3': [], 'co3': [], 'so4': [], 'cl': [], 'no3': []}
        self.cbe_vals = []
        self.hardness_vals = []
        self.figures = []
        self.samples = []

        # Load data and compute
        self.refresh()

    def _extract_data(self):
        """Extract water chemistry data from samples."""
        self.ph_vals = []
        self.ec_vals = []
        self.tds_vals = []
        for ion in self.cations:
            self.cations[ion] = []
        for ion in self.anions:
            self.anions[ion] = []
        self.cbe_vals = []
        self.hardness_vals = []

        if not self.samples:
            return

        # Find columns
        ph_col = self._find_column(self.samples, 'ph')
        ec_col = self._find_column(self.samples, 'ec', 'conductivity')
        tds_col = self._find_column(self.samples, 'tds', 'total_dissolved')

        # Cation columns
        ca_col = self._find_column(self.samples, 'ca')
        mg_col = self._find_column(self.samples, 'mg')
        na_col = self._find_column(self.samples, 'na')
        k_col = self._find_column(self.samples, 'k')

        # Anion columns
        hco3_col = self._find_column(self.samples, 'hco3', 'bicarbonate')
        co3_col = self._find_column(self.samples, 'co3', 'carbonate')
        so4_col = self._find_column(self.samples, 'so4', 'sulfate')
        cl_col = self._find_column(self.samples, 'cl', 'chloride')
        no3_col = self._find_column(self.samples, 'no3', 'nitrate')

        for sample in self.samples:
            # Basic parameters
            if ph_col:
                ph = self._tof(sample.get(ph_col))
                if ph is not None:
                    self.ph_vals.append(ph)

            if ec_col:
                ec = self._tof(sample.get(ec_col))
                if ec is not None:
                    self.ec_vals.append(ec)

            if tds_col:
                tds = self._tof(sample.get(tds_col))
                if tds is not None:
                    self.tds_vals.append(tds)

            # Cations (mg/L)
            if ca_col:
                ca = self._tof(sample.get(ca_col))
                if ca is not None:
                    self.cations['ca'].append(ca)

            if mg_col:
                mg = self._tof(sample.get(mg_col))
                if mg is not None:
                    self.cations['mg'].append(mg)

            if na_col:
                na = self._tof(sample.get(na_col))
                if na is not None:
                    self.cations['na'].append(na)

            if k_col:
                k = self._tof(sample.get(k_col))
                if k is not None:
                    self.cations['k'].append(k)

            # Anions (mg/L)
            if hco3_col:
                hco3 = self._tof(sample.get(hco3_col))
                if hco3 is not None:
                    self.anions['hco3'].append(hco3)

            if co3_col:
                co3 = self._tof(sample.get(co3_col))
                if co3 is not None:
                    self.anions['co3'].append(co3)

            if so4_col:
                so4 = self._tof(sample.get(so4_col))
                if so4 is not None:
                    self.anions['so4'].append(so4)

            if cl_col:
                cl = self._tof(sample.get(cl_col))
                if cl is not None:
                    self.anions['cl'].append(cl)

            if no3_col:
                no3 = self._tof(sample.get(no3_col))
                if no3 is not None:
                    self.anions['no3'].append(no3)

        # Calculate derived parameters
        self._calculate_cbe()
        self._calculate_hardness()

    def _calculate_cbe(self):
        """Calculate Charge Balance Error for each sample."""
        self.cbe_vals = []

        n_samples = len(self.samples)
        for i in range(n_samples):
            cations_meq = 0.0
            anions_meq = 0.0

            # Sum cations (meq/L)
            for ion, values in self.cations.items():
                if i < len(values):
                    mg_l = values[i]
                    cations_meq += mg_l / _EW.get(ion, 1)

            # Sum anions (meq/L)
            for ion, values in self.anions.items():
                if i < len(values):
                    mg_l = values[i]
                    anions_meq += mg_l / _EW.get(ion, 1)

            total = cations_meq + anions_meq
            if total > 0:
                cbe = 100 * (cations_meq - anions_meq) / total
                self.cbe_vals.append(cbe)

    def _calculate_hardness(self):
        """Calculate total hardness as mg/L CaCO3."""
        self.hardness_vals = []

        n = min(len(self.cations['ca']), len(self.cations['mg']))
        for i in range(n):
            ca = self.cations['ca'][i]
            mg = self.cations['mg'][i]

            # Hardness = (Ca/20.04 + Mg/12.15) * 50.045
            hardness = (ca/20.04 + mg/12.15) * 50.045
            self.hardness_vals.append(hardness)

    def _get_hardness_class(self, hardness):
        """Classify water hardness."""
        if hardness < 75:
            return "Soft"
        elif hardness < 150:
            return "Moderately hard"
        elif hardness < 300:
            return "Hard"
        else:
            return "Very hard"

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
        rows.append(("N samples", str(n)))

        if self.ph_vals:
            rows.append(("pH range", f"{min(self.ph_vals):.2f}-{max(self.ph_vals):.2f}"))
            rows.append(("Mean pH", f"{np.mean(self.ph_vals):.2f}"))

        if self.tds_vals:
            rows.append(("TDS range", f"{min(self.tds_vals):.0f}-{max(self.tds_vals):.0f} mg/L"))
            rows.append(("Mean TDS", f"{np.mean(self.tds_vals):.0f} mg/L"))

        if self.ec_vals:
            rows.append(("Mean EC", f"{np.mean(self.ec_vals):.0f} µS/cm"))

        return rows

    def _calc_validation(self, samples, columns):
        """Data validation."""
        rows = []

        if not samples:
            rows.append((WARN_ICON, "No data"))
            return rows

        # Check pH
        if self.ph_vals:
            bad_ph = sum(1 for v in self.ph_vals if not (0 <= v <= 14))
            if bad_ph == 0:
                rows.append((OK_ICON, "All pH values valid"))
            else:
                rows.append((ERROR_ICON, f"{bad_ph} pH out of range"))
        else:
            rows.append((INFO_ICON, "No pH data"))

        # Check CBE
        if self.cbe_vals:
            bad_cbe = sum(1 for v in self.cbe_vals if abs(v) > 5)
            if bad_cbe == 0:
                rows.append((OK_ICON, "All CBE ≤5%"))
            else:
                rows.append((WARN_ICON, f"{bad_cbe} samples CBE >5%"))

            mean_cbe = np.mean(self.cbe_vals)
            rows.append((INFO_ICON, f"Mean CBE: {mean_cbe:.2f}%"))
        else:
            rows.append((INFO_ICON, "Insufficient ions for CBE"))

        # Check ion completeness
        ion_count = sum(1 for ion in self.cations.values() if ion) + \
                    sum(1 for ion in self.anions.values() if ion)
        rows.append((INFO_ICON, f"{ion_count} ion types detected"))

        return rows

    def _calc_quick(self, samples, columns):
        """Quick calculations."""
        rows = []

        # Mean CBE
        if self.cbe_vals:
            rows.append(("Mean CBE", f"{np.mean(self.cbe_vals):.2f}%"))

        # Hardness
        if self.hardness_vals:
            mean_hardness = np.mean(self.hardness_vals)
            hardness_class = self._get_hardness_class(mean_hardness)
            rows.append(("Mean hardness", f"{mean_hardness:.0f} mg/L CaCO3"))
            rows.append(("Hardness class", hardness_class))

        # Dominant ions (simplified)
        cation_totals = [np.mean(v) if v else 0 for v in self.cations.values()]
        anion_totals = [np.mean(v) if v else 0 for v in self.anions.values()]

        if cation_totals and max(cation_totals) > 0:
            cation_names = list(self.cations.keys())
            dominant_cation = cation_names[np.argmax(cation_totals)]
            rows.append(("Dominant cation", dominant_cation.upper()))

        if anion_totals and max(anion_totals) > 0:
            anion_names = list(self.anions.keys())
            dominant_anion = anion_names[np.argmax(anion_totals)]
            rows.append(("Dominant anion", dominant_anion.upper()))

        return rows

    # ----------------------------------------------------------------------
    # Custom UI elements
    # ----------------------------------------------------------------------
    def _add_custom_widgets(self):
        """Add custom widgets after base class sections."""
        self.custom_frame = ttk.Frame(self.frame)
        self.custom_frame.pack(fill=tk.BOTH, expand=True, padx=2, pady=2)

        self._create_piper_diagram()
        self._create_stiff_diagrams()
        self._create_ion_bar_chart()

    def _create_piper_diagram(self):
        """Create Piper diagram for water classification."""
        frame = ttk.LabelFrame(self.custom_frame, text="Piper Diagram", padding=10)
        frame.pack(fill="both", expand=True, padx=5, pady=5)

        fig = Figure(figsize=(6, 5), dpi=100)

        # Create three subplots: cation triangle, anion triangle, diamond
        ax_cat = fig.add_subplot(221)
        ax_an = fig.add_subplot(222)
        ax_dia = fig.add_subplot(223)

        # This is a simplified version - full Piper diagram is complex
        # Would need proper ternary plotting

        ax_cat.text(0.5, 0.5, "Cation Triangle\n(P2)",
                   ha='center', va='center', transform=ax_cat.transAxes)
        ax_an.text(0.5, 0.5, "Anion Triangle\n(P2)",
                   ha='center', va='center', transform=ax_an.transAxes)
        ax_dia.text(0.5, 0.5, "Diamond Plot\n(P2)",
                   ha='center', va='center', transform=ax_dia.transAxes)

        ax_cat.set_title("Simplified Piper")
        ax_an.set_title("(Full version in P2)")
        ax_dia.set_title("")

        canvas = FigureCanvasTkAgg(fig, master=frame)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True)
        self.figures.append(fig)

    def _create_stiff_diagrams(self):
        """Create Stiff diagrams for selected samples."""
        frame = ttk.LabelFrame(self.custom_frame, text="Stiff Diagrams", padding=10)
        frame.pack(fill="x", padx=5, pady=5)

        # Show first 3 samples
        n_samples = min(3, len(self.samples))

        fig = Figure(figsize=(6, 2*n_samples), dpi=100)

        for i in range(n_samples):
            ax = fig.add_subplot(n_samples, 1, i+1)

            if i < len(self.cations['ca']) and i < len(self.anions['hco3']):
                # Get ion concentrations
                cations = [
                    self.cations['na'][i] if i < len(self.cations['na']) else 0,
                    self.cations['ca'][i],
                    self.cations['mg'][i]
                ]
                anions = [
                    self.anions['cl'][i] if i < len(self.anions['cl']) else 0,
                    self.anions['hco3'][i],
                    self.anions['so4'][i] if i < len(self.anions['so4']) else 0
                ]

                # Create Stiff diagram
                y_pos = [0, 1, 2]
                ax.plot([-c for c in cations], y_pos, 'b-', linewidth=2)
                ax.plot(anions, y_pos, 'r-', linewidth=2)
                ax.fill_betweenx(y_pos, [-c for c in cations], 0, alpha=0.3, color='blue')
                ax.fill_betweenx(y_pos, 0, anions, alpha=0.3, color='red')

                ax.set_xlim(-max(cations+anions)-10, max(cations+anions)+10)
                ax.set_ylim(-0.5, 2.5)
                ax.set_yticks(y_pos)
                ax.set_yticklabels(['Na+K', 'Ca', 'Mg'])
                ax.axvline(x=0, color='black', linewidth=1)

                sample_id = self.samples[i].get('Sample_ID', f"Sample {i+1}")
                ax.set_title(sample_id)
            else:
                ax.text(0.5, 0.5, "Insufficient data",
                       ha='center', va='center', transform=ax.transAxes)

        fig.tight_layout()
        canvas = FigureCanvasTkAgg(fig, master=frame)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True)
        self.figures.append(fig)

    def _create_ion_bar_chart(self):
        """Create bar chart of mean ion concentrations."""
        frame = ttk.LabelFrame(self.custom_frame, text="Mean Ion Concentrations", padding=10)
        frame.pack(fill="x", padx=5, pady=5)

        fig = Figure(figsize=(5, 3), dpi=100)
        ax = fig.add_subplot(111)

        # Calculate means
        cation_means = [np.mean(v) if v else 0 for v in self.cations.values()]
        anion_means = [np.mean(v) if v else 0 for v in self.anions.values()]

        cation_names = ['Ca²⁺', 'Mg²⁺', 'Na⁺', 'K⁺']
        anion_names = ['HCO₃⁻', 'CO₃²⁻', 'SO₄²⁻', 'Cl⁻', 'NO₃⁻']

        x1 = range(len(cation_names))
        x2 = range(len(anion_names))

        ax.bar(x1, cation_means, alpha=0.7, color='blue', label='Cations')
        ax.bar(x2, anion_means, alpha=0.7, color='red', label='Anions')

        ax.set_xticks(list(x1) + list(x2))
        ax.set_xticklabels(cation_names + anion_names, rotation=45, ha='right')
        ax.set_ylabel('Concentration (mg/L)')
        ax.set_title('Mean Ion Concentrations')
        ax.legend()
        ax.grid(True, linestyle=':', alpha=0.6)

        fig.tight_layout()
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
