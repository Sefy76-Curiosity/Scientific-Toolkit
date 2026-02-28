"""
Zooarchaeology Right Panel
============================
P1 operations:
  Summary  : Total NISP, N taxa, most abundant taxon
  Validate : NISP >= 1, taxon names present, side recorded
  Quick    : MNI estimate, Shannon diversity H', evenness J
"""

import tkinter as tk
from tkinter import ttk
import numpy as np
import math
from collections import Counter
import matplotlib
matplotlib.use('TkAgg')
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

from .right_panel import FieldPanelBase, OK_ICON, WARN_ICON, ERROR_ICON, INFO_ICON


class ZooarchPanel(FieldPanelBase):
    PANEL_ID = "zooarchaeology"
    PANEL_NAME = "Zooarchaeology"
    PANEL_ICON = "🦴"
    DETECT_COLUMNS = ['taxon', 'taxa', 'nisp', 'mni', 'element',
                      'side', 'skeletal', 'species', 'bone']
    is_right_panel = True

    def __init__(self, parent, app):
        super().__init__(parent, app)

        # Initialize data storage
        self.taxa = []
        self.nisp_by_taxon = Counter()
        self.elements = []
        self.sides = []
        self.modifications = []
        self.figures = []
        self.samples = []

        # Load data and compute
        self.refresh()

    def _extract_data(self):
        """Extract zooarchaeological data from samples."""
        self.taxa = []
        self.nisp_by_taxon = Counter()
        self.elements = []
        self.sides = []
        self.modifications = []

        if not self.samples:
            return

        # Find columns
        taxon_col = self._find_column(self.samples, 'taxon', 'taxa', 'species')
        nisp_col = self._find_column(self.samples, 'nisp', 'count')
        element_col = self._find_column(self.samples, 'element', 'bone')
        side_col = self._find_column(self.samples, 'side')
        mod_col = self._find_column(self.samples, 'modification', 'taphonomy')

        for sample in self.samples:
            # Taxon
            if taxon_col:
                taxon = sample.get(taxon_col)
                if taxon and str(taxon).strip():
                    self.taxa.append(str(taxon))

                    # NISP
                    nisp = 1
                    if nisp_col:
                        try:
                            nisp = int(float(sample.get(nisp_col, 1)))
                        except:
                            pass
                    self.nisp_by_taxon[str(taxon)] += nisp

            # Element
            if element_col:
                element = sample.get(element_col)
                if element:
                    self.elements.append(str(element))

            # Side
            if side_col:
                side = sample.get(side_col)
                if side:
                    self.sides.append(str(side).lower())

            # Modifications
            if mod_col:
                mod = sample.get(mod_col)
                if mod:
                    self.modifications.append(str(mod))

    def _calculate_diversity(self):
        """Calculate Shannon diversity index."""
        if not self.nisp_by_taxon:
            return None, None

        total_nisp = sum(self.nisp_by_taxon.values())
        if total_nisp == 0:
            return None, None

        # Shannon index H' = -Σ p_i * ln(p_i)
        H = 0
        for count in self.nisp_by_taxon.values():
            p = count / total_nisp
            if p > 0:
                H -= p * math.log(p)

        # Evenness J = H' / ln(S)
        S = len(self.nisp_by_taxon)
        J = H / math.log(S) if S > 1 else 1

        return H, J

    def _estimate_mni(self):
        """Estimate Minimum Number of Individuals."""
        # This is a simplified MNI calculation
        # Full version would need element-side combinations
        if not self.samples:
            return 0

        # Simple count of unique specimens
        return len(self.samples)

    def _tof(self, v):
        try:
            if v is None:
                return None
            return float(v)
        except:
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
        rows.append(("N specimens", str(n)))

        # Total NISP
        total_nisp = sum(self.nisp_by_taxon.values())
        rows.append(("Total NISP", str(total_nisp)))

        # Number of taxa
        n_taxa = len(self.nisp_by_taxon)
        rows.append(("N taxa (richness)", str(n_taxa)))

        # Most abundant taxon
        if self.nisp_by_taxon:
            most_common = self.nisp_by_taxon.most_common(1)[0]
            rows.append(("Top taxon", f"{most_common[0]} ({most_common[1]})"))

        return rows

    def _calc_validation(self, samples, columns):
        """Data validation."""
        rows = []

        if not samples:
            rows.append((WARN_ICON, "No data"))
            return rows

        # Check for taxon column
        taxon_col = self._find_column(samples, 'taxon', 'taxa', 'species')
        if taxon_col:
            rows.append((OK_ICON, f"Taxon column: {taxon_col}"))

            # Check for missing taxa
            missing = sum(1 for s in samples if not s.get(taxon_col))
            if missing == 0:
                rows.append((OK_ICON, "All specimens identified"))
            else:
                rows.append((WARN_ICON, f"{missing} unidentified specimens"))
        else:
            rows.append((ERROR_ICON, "No taxon column"))

        # Check NISP values
        nisp_col = self._find_column(samples, 'nisp', 'count')
        if nisp_col:
            nisp_vals = []
            for s in samples:
                v = self._tof(s.get(nisp_col))
                if v is not None:
                    nisp_vals.append(v)

            if nisp_vals:
                invalid = sum(1 for v in nisp_vals if v < 1)
                if invalid == 0:
                    rows.append((OK_ICON, "All NISP ≥1"))
                else:
                    rows.append((WARN_ICON, f"{invalid} NISP <1"))

        # Check side recording
        side_col = self._find_column(samples, 'side')
        if side_col:
            side_present = sum(1 for s in samples if s.get(side_col))
            rows.append((INFO_ICON, f"Side recorded for {side_present}/{len(samples)}"))

        return rows

    def _calc_quick(self, samples, columns):
        """Quick calculations - diversity and MNI."""
        rows = []

        # Shannon diversity
        H, J = self._calculate_diversity()
        if H is not None:
            rows.append(("Shannon H'", f"{H:.3f}"))
            if J is not None:
                rows.append(("Evenness J", f"{J:.3f}"))

        # MNI estimate
        mni = self._estimate_mni()
        rows.append(("MNI estimate", str(mni)))

        # Fragmentation (simplified)
        if samples:
            rows.append(("NISP/MNI ratio", f"{len(samples)/mni:.1f}"))

        return rows

    # ----------------------------------------------------------------------
    # Custom UI elements
    # ----------------------------------------------------------------------
    def _add_custom_widgets(self):
        """Add custom widgets after base class sections."""
        self.custom_frame = ttk.Frame(self.frame)
        self.custom_frame.pack(fill=tk.BOTH, expand=True, padx=2, pady=2)

        self._create_abundance_chart()
        self._create_diversity_gauge()
        self._create_data_table()

    def _create_abundance_chart(self):
        """Create bar chart of taxon abundances."""
        frame = ttk.LabelFrame(self.custom_frame, text="Taxon Abundance", padding=10)
        frame.pack(fill="both", expand=True, padx=5, pady=5)

        fig = Figure(figsize=(5, 4), dpi=100)
        ax = fig.add_subplot(111)

        if self.nisp_by_taxon:
            # Get top 10 taxa
            top_taxa = self.nisp_by_taxon.most_common(10)
            names = [t[0][:15] + "..." if len(t[0]) > 15 else t[0] for t in top_taxa]
            counts = [t[1] for t in top_taxa]

            y_pos = range(len(names))
            ax.barh(y_pos, counts, align='center', alpha=0.7, color='steelblue')
            ax.set_yticks(y_pos)
            ax.set_yticklabels(names)
            ax.invert_yaxis()
            ax.set_xlabel('NISP')
            ax.set_title('Top 10 Taxa')

            # Add value labels
            for i, v in enumerate(counts):
                ax.text(v + 0.5, i, str(v), va='center')
        else:
            ax.text(0.5, 0.5, "No abundance data", ha='center', va='center',
                   transform=ax.transAxes)

        fig.tight_layout()
        canvas = FigureCanvasTkAgg(fig, master=frame)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True)
        self.figures.append(fig)

    def _create_diversity_gauge(self):
        """Create gauge for Shannon diversity."""
        frame = ttk.LabelFrame(self.custom_frame, text="Diversity Metrics", padding=10)
        frame.pack(fill="x", padx=5, pady=5)

        fig = Figure(figsize=(5, 2), dpi=100)
        ax = fig.add_subplot(111)

        H, J = self._calculate_diversity()
        S = len(self.nisp_by_taxon)

        if H is not None:
            max_H = math.log(S) if S > 1 else 1

            # Create horizontal bar for H'
            ax.barh(0, H, height=0.3, color='steelblue', alpha=0.7, label=f"H' = {H:.3f}")
            ax.barh(0, max_H, height=0.3, color='lightgray', alpha=0.3, left=0)
            ax.set_xlim(0, max_H * 1.1)
            ax.set_yticks([])
            ax.set_xlabel("Shannon Index H'")
            ax.set_title(f"Richness (S) = {S} | Evenness (J) = {J:.3f}" if J else f"Richness (S) = {S}")
            ax.legend(loc='upper right')
        else:
            ax.text(0.5, 0.5, "Insufficient data", ha='center', va='center',
                   transform=ax.transAxes)

        fig.tight_layout()
        canvas = FigureCanvasTkAgg(fig, master=frame)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True)
        self.figures.append(fig)

    def _create_data_table(self):
        """Create table of specimen data."""
        frame = ttk.LabelFrame(self.custom_frame, text="Specimen Data", padding=10)
        frame.pack(fill="x", padx=5, pady=5)

        cols = ["Sample", "Taxon", "Element", "Side"]
        tree = ttk.Treeview(frame, columns=cols, show="headings", height=6)

        for col in cols:
            tree.heading(col, text=col)
            tree.column(col, width=100, anchor="w")

        # Find columns
        taxon_col = self._find_column(self.samples, 'taxon', 'taxa', 'species')
        element_col = self._find_column(self.samples, 'element', 'bone')
        side_col = self._find_column(self.samples, 'side')

        # Add data (first 20 rows)
        for i, sample in enumerate(self.samples[:20]):
            sample_id = sample.get('Sample_ID', f"Sample {i+1}")
            if len(sample_id) > 10:
                sample_id = sample_id[:8] + "…"

            taxon = sample.get(taxon_col, '')[:15] if taxon_col else ''
            element = sample.get(element_col, '')[:10] if element_col else ''
            side = sample.get(side_col, '')[:5] if side_col else ''

            tree.insert("", "end", values=(sample_id, taxon, element, side))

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
