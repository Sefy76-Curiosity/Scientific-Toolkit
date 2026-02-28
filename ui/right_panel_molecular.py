"""
Molecular Biology / qPCR Right Panel
=======================================
P1 operations:
  Summary  : N reactions, mean Ct reference, mean Ct target
  Validate : NTC check, replicate SD ≤ 0.5, efficiency 90-110%
  Quick    : ΔCt, ΔΔCt, fold-change (2^-ΔΔCt)
"""

import tkinter as tk
from tkinter import ttk
import numpy as np
import math
from collections import defaultdict
import matplotlib
matplotlib.use('TkAgg')
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

from .right_panel import FieldPanelBase, OK_ICON, WARN_ICON, ERROR_ICON, INFO_ICON


class MolecularPanel(FieldPanelBase):
    PANEL_ID = "molecular"
    PANEL_NAME = "Molecular Biology (qPCR)"
    PANEL_ICON = "🧬"
    DETECT_COLUMNS = ['ct', 'cq', 'cycle', 'threshold', 'target',
                      'reference', 'efficiency', 'sample_id', 'gene']
    is_right_panel = True

    def __init__(self, parent, app):
        super().__init__(parent, app)

        # Initialize data storage
        self.ct_values = []
        self.target_ct = defaultdict(list)  # target -> list of Ct values
        self.ref_ct = defaultdict(list)     # reference gene -> list of Ct values
        self.efficiencies = {}
        self.ntc_results = []
        self.figures = []
        self.samples = []

        # Load data and compute
        self.refresh()

    def _extract_data(self):
        """Extract qPCR data from samples."""
        self.ct_values = []
        self.target_ct = defaultdict(list)
        self.ref_ct = defaultdict(list)
        self.efficiencies = {}
        self.ntc_results = []

        if not self.samples:
            return

        # Find columns
        ct_col = self._find_column(self.samples, 'ct', 'cq', 'threshold_cycle')
        target_col = self._find_column(self.samples, 'target', 'gene', 'target_name')
        ref_col = self._find_column(self.samples, 'reference', 'ref_gene', 'housekeeping')
        sample_col = self._find_column(self.samples, 'sample_id', 'sample')
        ntc_col = self._find_column(self.samples, 'ntc', 'control', 'no_template')
        eff_col = self._find_column(self.samples, 'efficiency', 'eff')

        # Extract efficiencies
        if eff_col:
            for sample in self.samples:
                eff = self._tof(sample.get(eff_col))
                if eff is not None:
                    gene = sample.get(target_col, 'unknown')
                    self.efficiencies[gene] = eff

        # Extract Ct values by target/reference
        for sample in self.samples:
            ct = self._tof(sample.get(ct_col))
            if ct is None:
                continue

            self.ct_values.append(ct)

            # Check if NTC
            is_ntc = False
            if ntc_col:
                ntc_val = sample.get(ntc_col)
                is_ntc = str(ntc_val).lower() in ['yes', 'true', '1', 'ntc', 'control']

            if is_ntc:
                self.ntc_results.append(ct)
                continue

            # Determine if target or reference
            gene = sample.get(target_col, 'unknown')
            is_ref = False

            if ref_col:
                ref_val = sample.get(ref_col)
                is_ref = str(ref_val).lower() in ['yes', 'true', '1', 'ref', 'reference']

            if is_ref:
                self.ref_ct[gene].append(ct)
            else:
                self.target_ct[gene].append(ct)

    def _calculate_dct(self, target_gene, ref_gene='reference'):
        """Calculate ΔCt for a target gene relative to reference."""
        if not self.target_ct[target_gene] or not self.ref_ct[ref_gene]:
            return None

        mean_target = np.mean(self.target_ct[target_gene])
        mean_ref = np.mean(self.ref_ct[ref_gene])

        return mean_target - mean_ref

    def _calculate_ddct(self, target_gene, control_samples, ref_gene='reference'):
        """Calculate ΔΔCt and fold change."""
        # This would need control group identification
        # Placeholder for now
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
        rows.append(("N reactions", str(n)))

        if self.ct_values:
            rows.append(("Mean Ct", f"{np.mean(self.ct_values):.2f}"))
            rows.append(("Ct range", f"{min(self.ct_values):.2f}-{max(self.ct_values):.2f}"))

        # Number of targets
        n_targets = len(self.target_ct)
        if n_targets > 0:
            rows.append(("Target genes", str(n_targets)))

        # Reference genes
        n_ref = len(self.ref_ct)
        if n_ref > 0:
            rows.append(("Reference genes", str(n_ref)))

        return rows

    def _calc_validation(self, samples, columns):
        """Data validation."""
        rows = []

        if not samples:
            rows.append((WARN_ICON, "No data"))
            return rows

        # Check for Ct column
        ct_col = self._find_column(samples, 'ct', 'cq')
        if ct_col:
            rows.append((OK_ICON, f"Ct column: {ct_col}"))
        else:
            rows.append((ERROR_ICON, "No Ct column"))

        # NTC check
        if self.ntc_results:
            positive_ntc = sum(1 for ct in self.ntc_results if ct < 35)
            if positive_ntc == 0:
                rows.append((OK_ICON, "NTC negative"))
            else:
                rows.append((ERROR_ICON, f"{positive_ntc} NTC positive!"))
        else:
            rows.append((INFO_ICON, "No NTC controls"))

        # Replicate variability
        all_replicates = []
        for gene, cts in self.target_ct.items():
            if len(cts) > 1:
                all_replicates.extend(cts)
        for gene, cts in self.ref_ct.items():
            if len(cts) > 1:
                all_replicates.extend(cts)

        if all_replicates:
            sd = np.std(all_replicates)
            if sd <= 0.5:
                rows.append((OK_ICON, f"Replicates SD: {sd:.3f}"))
            else:
                rows.append((WARN_ICON, f"High variability SD: {sd:.3f}"))

        # Efficiency check
        if self.efficiencies:
            bad_eff = sum(1 for eff in self.efficiencies.values()
                         if eff < 90 or eff > 110)
            if bad_eff == 0:
                rows.append((OK_ICON, "All efficiencies 90-110%"))
            else:
                rows.append((WARN_ICON, f"{bad_eff} efficiencies out of range"))

        return rows

    def _calc_quick(self, samples, columns):
        """Quick calculations."""
        rows = []

        # ΔCt for first target gene
        if self.target_ct:
            first_target = list(self.target_ct.keys())[0]
            if self.ref_ct:
                first_ref = list(self.ref_ct.keys())[0]
                dct = self._calculate_dct(first_target, first_ref)
                if dct is not None:
                    rows.append((f"ΔCt ({first_target})", f"{dct:.2f}"))

        # Average Ct by group
        for gene, cts in list(self.target_ct.items())[:2]:  # Show first 2 targets
            if cts:
                rows.append((f"Mean Ct ({gene})", f"{np.mean(cts):.2f}"))

        for gene, cts in list(self.ref_ct.items())[:1]:  # Show first reference
            if cts:
                rows.append((f"Ref Ct ({gene})", f"{np.mean(cts):.2f}"))

        # Approximate relative expression (simplified)
        if self.target_ct and self.ref_ct:
            target_mean = np.mean(list(self.target_ct.values())[0])
            ref_mean = np.mean(list(self.ref_ct.values())[0])

            # 2^-ΔCt (assuming 100% efficiency)
            ratio = 2 ** (-(target_mean - ref_mean))
            rows.append(("Relative expr", f"{ratio:.3f}"))

        return rows

    # ----------------------------------------------------------------------
    # Custom UI elements
    # ----------------------------------------------------------------------
    def _add_custom_widgets(self):
        """Add custom widgets after base class sections."""
        self.custom_frame = ttk.Frame(self.frame)
        self.custom_frame.pack(fill=tk.BOTH, expand=True, padx=2, pady=2)

        self._create_ct_plot()
        self._create_expression_table()
        self._create_melt_curve_placeholder()

    def _create_ct_plot(self):
        """Create Ct value bar chart."""
        frame = ttk.LabelFrame(self.custom_frame, text="Ct Values by Gene", padding=10)
        frame.pack(fill="both", expand=True, padx=5, pady=5)

        fig = Figure(figsize=(5, 4), dpi=100)
        ax = fig.add_subplot(111)

        # Collect data for plotting
        genes = []
        means = []
        errors = []
        colors = []

        # Target genes
        for gene, cts in self.target_ct.items():
            if cts:
                genes.append(gene[:10] + "..." if len(gene) > 10 else gene)
                means.append(np.mean(cts))
                errors.append(np.std(cts) if len(cts) > 1 else 0)
                colors.append('steelblue')

        # Reference genes
        for gene, cts in self.ref_ct.items():
            if cts:
                genes.append(gene[:10] + "..." if len(gene) > 10 else gene)
                means.append(np.mean(cts))
                errors.append(np.std(cts) if len(cts) > 1 else 0)
                colors.append('lightcoral')

        if genes:
            x_pos = range(len(genes))
            ax.bar(x_pos, means, yerr=errors, capsize=5,
                  color=colors, alpha=0.7, edgecolor='black')
            ax.set_xticks(x_pos)
            ax.set_xticklabels(genes, rotation=45, ha='right')
            ax.set_ylabel('Ct Value')
            ax.set_title('Mean Ct Values by Gene')
            ax.axhline(y=35, color='red', linestyle='--', alpha=0.5,
                      label='Detection limit')
            ax.legend(['Detection limit'], loc='upper left')
            ax.grid(True, linestyle=':', alpha=0.3, axis='y')

            # Add value labels
            for i, (v, e) in enumerate(zip(means, errors)):
                ax.text(i, v + e + 0.5, f'{v:.1f}',
                       ha='center', va='bottom', fontsize=8)
        else:
            ax.text(0.5, 0.5, "No Ct data", ha='center', va='center',
                   transform=ax.transAxes, fontsize=12)

        fig.tight_layout()
        canvas = FigureCanvasTkAgg(fig, master=frame)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True)
        self.figures.append(fig)

    def _create_expression_table(self):
        """Create table of relative expression."""
        frame = ttk.LabelFrame(self.custom_frame, text="Relative Expression", padding=10)
        frame.pack(fill="x", padx=5, pady=5)

        if self.target_ct and self.ref_ct:
            ref_gene = list(self.ref_ct.keys())[0]
            ref_mean = np.mean(self.ref_ct[ref_gene])

            cols = ["Target", "Mean Ct", "ΔCt", "2^-ΔCt"]
            tree = ttk.Treeview(frame, columns=cols, show="headings", height=5)

            for col in cols:
                tree.heading(col, text=col)
                tree.column(col, width=100, anchor="center")

            for gene, cts in self.target_ct.items():
                if cts:
                    mean_ct = np.mean(cts)
                    dct = mean_ct - ref_mean
                    expr = 2 ** (-dct)

                    gene_short = gene[:15] + "..." if len(gene) > 15 else gene
                    tree.insert("", "end", values=(
                        gene_short,
                        f"{mean_ct:.2f}",
                        f"{dct:.2f}",
                        f"{expr:.3f}"
                    ))

            scrollbar = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
            tree.configure(yscrollcommand=scrollbar.set)

            tree.pack(side="left", fill="both", expand=True)
            scrollbar.pack(side="right", fill="y")
        else:
            ttk.Label(frame, text="Need both target and reference genes for expression analysis"
                     ).pack(pady=10)

    def _create_melt_curve_placeholder(self):
        """Create placeholder for melt curve analysis."""
        frame = ttk.LabelFrame(self.custom_frame, text="Melt Curve Analysis", padding=10)
        frame.pack(fill="both", expand=True, padx=5, pady=5)

        fig = Figure(figsize=(5, 3), dpi=100)
        ax = fig.add_subplot(111)

        ax.text(0.5, 0.5, "Melt Curve Analysis\n(Coming in P2)",
               ha='center', va='center', transform=ax.transAxes,
               fontsize=12, style='italic')
        ax.set_xlabel("Temperature (°C)")
        ax.set_ylabel("-dRFU/dT")
        ax.set_title("Requires raw melt curve data")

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
