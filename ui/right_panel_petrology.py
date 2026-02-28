"""
Petrology Right Panel (Modal & Normative Mineralogy)
======================================================
P1 operations:
  Summary  : N samples, total modal %, top mineral
  Validate : Modal totals near 100%, no negatives, key minerals present
  Quick    : Color index M, Q-A-P ratios, silica saturation hint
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


class PetrologyPanel(FieldPanelBase):
    PANEL_ID = "petrology"
    PANEL_NAME = "Petrology"
    PANEL_ICON = "🔥"
    DETECT_COLUMNS = ['quartz', 'feldspar', 'plagioclase', 'orthoclase',
                      'biotite', 'hornblende', 'pyroxene', 'olivine',
                      'modal', 'point_count', 'nepheline', 'muscovite']
    is_right_panel = True

    # Mineral classifications
    MAFIC_MINERALS = ['biotite', 'hornblende', 'pyroxene', 'olivine',
                      'opaque', 'augite', 'hypersthene', 'diopside',
                      'epidote', 'magnetite', 'ilmenite']

    FELSIC_MINERALS = ['quartz', 'feldspar', 'plagioclase', 'orthoclase',
                       'alkali_feldspar', 'k_feldspar', 'albite', 'anorthite',
                       'nepheline', 'leucite', 'muscovite']

    def __init__(self, parent, app):
        super().__init__(parent, app)

        # Initialize data storage
        self.modal_data = {}  # mineral -> list of percentages
        self.sample_totals = []
        self.color_indices = []
        self.qap_ratios = []  # (Q, A, P) normalized
        self.figures = []
        self.samples = []

        # Load data and compute
        self.refresh()

    def _extract_data(self):
        """Extract modal mineralogy data from samples."""
        self.modal_data = {}
        self.sample_totals = []
        self.color_indices = []
        self.qap_ratios = []

        if not self.samples:
            return

        # Initialize data structure for all possible minerals
        all_minerals = self.MAFIC_MINERALS + self.FELSIC_MINERALS
        for mineral in all_minerals:
            self.modal_data[mineral] = []

        # Find mineral columns
        mineral_columns = {}
        for mineral in all_minerals:
            col = self._find_column(self.samples, mineral)
            if col:
                mineral_columns[mineral] = col

        # Extract data
        for sample in self.samples:
            sample_modal = {}
            total = 0

            for mineral, col in mineral_columns.items():
                val = self._tof(sample.get(col))
                if val is not None and val > 0:
                    self.modal_data[mineral].append(val)
                    sample_modal[mineral] = val
                    total += val

            self.sample_totals.append(total)

            # Calculate color index (M) = sum of mafic minerals
            m = sum(sample_modal.get(m, 0) for m in self.MAFIC_MINERALS if m in sample_modal)
            self.color_indices.append(m)

            # Calculate QAP if we have the right minerals
            q = sample_modal.get('quartz', 0)
            a = (sample_modal.get('orthoclase', 0) +
                 sample_modal.get('alkali_feldspar', 0) +
                 sample_modal.get('k_feldspar', 0))
            p = (sample_modal.get('plagioclase', 0) +
                 sample_modal.get('albite', 0) +
                 sample_modal.get('anorthite', 0))

            qap_total = q + a + p
            if qap_total > 0:
                self.qap_ratios.append({
                    'Q': q / qap_total * 100,
                    'A': a / qap_total * 100,
                    'P': p / qap_total * 100,
                    'total': qap_total
                })

    def _classify_qap(self, Q, A, P):
        """Simple QAP classification."""
        if Q > 60:
            if A > P:
                return "Alkali granite"
            else:
                return "Granite"
        elif Q > 20:
            if A > P*2:
                return "Alkali syenite"
            elif A > P/2:
                return "Syenite"
            else:
                return "Monzonite"
        elif Q > 5:
            if A > P*2:
                return "Alkali syenite"
            elif A > P/2:
                return "Syenite"
            else:
                return "Monzonite"
        else:
            if A > P*2:
                return "Alkali syenite"
            elif A > P/2:
                return "Syenite"
            else:
                return "Monzonite"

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

        # Find most abundant mineral
        mineral_means = {}
        for mineral, values in self.modal_data.items():
            if values:
                mineral_means[mineral] = np.mean(values)

        if mineral_means:
            top_mineral = max(mineral_means, key=mineral_means.get)
            rows.append(("Top mineral", top_mineral.capitalize()))
            rows.append((f"{top_mineral} mean", f"{mineral_means[top_mineral]:.1f}%"))

        # Quartz mean
        if self.modal_data.get('quartz'):
            q_mean = np.mean(self.modal_data['quartz'])
            rows.append(("Quartz mean", f"{q_mean:.1f}%"))

        # Mean color index
        if self.color_indices:
            rows.append(("Mean M (color)", f"{np.mean(self.color_indices):.1f}%"))

        return rows

    def _calc_validation(self, samples, columns):
        """Data validation."""
        rows = []

        if not samples:
            rows.append((WARN_ICON, "No data"))
            return rows

        # Count mineral columns found
        mineral_count = sum(1 for m, v in self.modal_data.items() if v)
        if mineral_count > 0:
            rows.append((OK_ICON, f"{mineral_count} minerals detected"))
        else:
            rows.append((WARN_ICON, "No mineral columns found"))

        # Check modal totals
        if self.sample_totals:
            off_total = sum(1 for t in self.sample_totals
                           if t > 0 and not (95 <= t <= 105))
            if off_total == 0:
                rows.append((OK_ICON, "All totals near 100%"))
            else:
                rows.append((WARN_ICON, f"{off_total} samples off 100%"))

        # Check for negative values
        negative_count = 0
        for mineral, values in self.modal_data.items():
            if values:
                negative_count += sum(1 for v in values if v < 0)

        if negative_count == 0:
            rows.append((OK_ICON, "No negative percentages"))
        else:
            rows.append((ERROR_ICON, f"{negative_count} negative values"))

        return rows

    def _calc_quick(self, samples, columns):
        """Quick calculations."""
        rows = []

        # Color index classification
        if self.color_indices:
            mean_m = np.mean(self.color_indices)
            if mean_m < 10:
                rows.append(("Rock type", "Leucocratic"))
            elif mean_m < 35:
                rows.append(("Rock type", "Mesocratic"))
            elif mean_m < 65:
                rows.append(("Rock type", "Melanocratic"))
            else:
                rows.append(("Rock type", "Ultramafic"))

        # QAP summary
        if self.qap_ratios:
            mean_q = np.mean([r['Q'] for r in self.qap_ratios])
            mean_a = np.mean([r['A'] for r in self.qap_ratios])
            mean_p = np.mean([r['P'] for r in self.qap_ratios])

            rows.append(("QAP (mean)", f"{mean_q:.0f}/{mean_a:.0f}/{mean_p:.0f}"))

            # Classification hint
            class_name = self._classify_qap(mean_q, mean_a, mean_p)
            rows.append(("QAP field", class_name))

        # Silica saturation hint
        if self.modal_data.get('quartz'):
            q_mean = np.mean(self.modal_data['quartz'])
            if q_mean > 10:
                rows.append(("Silica", "Oversaturated"))
            elif self.modal_data.get('nepheline'):
                rows.append(("Silica", "Undersaturated"))
            else:
                rows.append(("Silica", "Saturated"))

        return rows

    # ----------------------------------------------------------------------
    # Custom UI elements
    # ----------------------------------------------------------------------
    def _add_custom_widgets(self):
        """Add custom widgets after base class sections."""
        self.custom_frame = ttk.Frame(self.frame)
        self.custom_frame.pack(fill=tk.BOTH, expand=True, padx=2, pady=2)

        self._create_qap_ternary()
        self._create_mineral_bar_chart()
        self._create_modal_table()

    def _create_qap_ternary(self):
        """Create QAP ternary diagram."""
        frame = ttk.LabelFrame(self.custom_frame, text="QAP Diagram", padding=10)
        frame.pack(fill="both", expand=True, padx=5, pady=5)

        fig = Figure(figsize=(5, 4), dpi=100)

        if self.qap_ratios:
            # This would use a proper ternary plot
            # For now, create a simplified version
            ax = fig.add_subplot(111)

            # Plot Q vs A/P ratio
            q_vals = [r['Q'] for r in self.qap_ratios]
            ap_ratio = [r['A']/(r['P']+0.1) for r in self.qap_ratios]

            ax.scatter(q_vals, ap_ratio, c='blue', s=50, alpha=0.7)
            ax.set_xlabel("Q (%)")
            ax.set_ylabel("A/P ratio")
            ax.set_title("QAP Projection")
            ax.grid(True, linestyle=':', alpha=0.6)

            # Add field boundaries (simplified)
            ax.axvline(x=60, color='red', linestyle='--', alpha=0.5)
            ax.axvline(x=20, color='red', linestyle='--', alpha=0.5)
            ax.axhline(y=1, color='red', linestyle='--', alpha=0.5)
            ax.axhline(y=0.5, color='red', linestyle='--', alpha=0.5)
            ax.axhline(y=2, color='red', linestyle='--', alpha=0.5)
        else:
            ax = fig.add_subplot(111)
            ax.text(0.5, 0.5, "Need Q, A, P data", ha='center', va='center',
                   transform=ax.transAxes, fontsize=12)

        canvas = FigureCanvasTkAgg(fig, master=frame)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True)
        self.figures.append(fig)

    def _create_mineral_bar_chart(self):
        """Create bar chart of mean mineral percentages."""
        frame = ttk.LabelFrame(self.custom_frame, text="Mean Mineralogy", padding=10)
        frame.pack(fill="both", expand=True, padx=5, pady=5)

        fig = Figure(figsize=(5, 3), dpi=100)
        ax = fig.add_subplot(111)

        # Calculate means for minerals with data
        minerals = []
        means = []
        for mineral in self.FELSIC_MINERALS + self.MAFIC_MINERALS:
            if self.modal_data.get(mineral) and np.mean(self.modal_data[mineral]) > 0.1:
                minerals.append(mineral.capitalize()[:8])
                means.append(np.mean(self.modal_data[mineral]))

        if minerals:
            colors = ['steelblue' if m in self.FELSIC_MINERALS else 'peru'
                     for m in minerals]

            ax.bar(range(len(minerals)), means, color=colors, alpha=0.7,
                  edgecolor='black')
            ax.set_xticks(range(len(minerals)))
            ax.set_xticklabels(minerals, rotation=45, ha='right')
            ax.set_ylabel('Mean %')
            ax.set_title('Average Mineral Composition')
            ax.grid(True, linestyle=':', alpha=0.3, axis='y')

            # Add legend
            from matplotlib.patches import Patch
            legend_elements = [
                Patch(facecolor='steelblue', label='Felsic'),
                Patch(facecolor='peru', label='Mafic')
            ]
            ax.legend(handles=legend_elements, loc='upper right')
        else:
            ax.text(0.5, 0.5, "No mineral data", ha='center', va='center',
                   transform=ax.transAxes, fontsize=12)

        fig.tight_layout()
        canvas = FigureCanvasTkAgg(fig, master=frame)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True)
        self.figures.append(fig)

    def _create_modal_table(self):
        """Create table of modal mineralogy."""
        frame = ttk.LabelFrame(self.custom_frame, text="Modal Mineralogy", padding=10)
        frame.pack(fill="x", padx=5, pady=5)

        # Get minerals with data
        active_minerals = [m for m, v in self.modal_data.items() if v]

        if active_minerals:
            cols = ["Sample"] + [m.capitalize()[:8] for m in active_minerals[:8]] + ["Total"]
            tree = ttk.Treeview(frame, columns=cols, show="headings", height=6)

            for col in cols:
                tree.heading(col, text=col)
                tree.column(col, width=70, anchor="center")

            # Add data for first 10 samples
            n_samples = min(len(self.samples), 10)
            for i in range(n_samples):
                sample_id = self.samples[i].get('Sample_ID', f"S{i+1:03d}")
                if len(sample_id) > 6:
                    sample_id = sample_id[:6]

                row_values = [sample_id]
                for mineral in active_minerals[:8]:
                    if i < len(self.modal_data[mineral]):
                        val = self.modal_data[mineral][i]
                        row_values.append(f"{val:.1f}" if val > 0 else "-")
                    else:
                        row_values.append("-")

                row_values.append(f"{self.sample_totals[i]:.1f}" if i < len(self.sample_totals) else "-")
                tree.insert("", "end", values=row_values)

            scrollbar = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
            tree.configure(yscrollcommand=scrollbar.set)

            tree.pack(side="left", fill="both", expand=True)
            scrollbar.pack(side="right", fill="y")
        else:
            ttk.Label(frame, text="No modal data available").pack(pady=10)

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
