"""
Archaeology / Lithic Analysis Right Panel
==========================================
P1 operations:
  Summary  : N artefacts, length/width/mass stats, raw materials
  Validate : Positive dimensions, mass > 0, typology present
  Quick    : Mean L/W ratio (flaking index), cortex % dist, blank type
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


class ArchaeologyPanel(FieldPanelBase):
    PANEL_ID = "archaeology"
    PANEL_NAME = "Archaeology"
    PANEL_ICON = "🏺"
    DETECT_COLUMNS = ['length', 'width', 'thickness', 'mass', 'weight',
                      'cortex', 'raw_material', 'type', 'retouch', 'platform']
    is_right_panel = True

    def __init__(self, parent, app):
        super().__init__(parent, app)

        # Initialize data storage
        self.lengths = []
        self.widths = []
        self.thicknesses = []
        self.masses = []
        self.cortex_pct = []
        self.raw_materials = []
        self.artefact_types = []
        self.platform_types = []
        self.retouch = []
        self.figures = []
        self.samples = []

        # Load data and compute
        self.refresh()

    def _extract_data(self):
        """Extract lithic analysis data from samples."""
        self.lengths = []
        self.widths = []
        self.thicknesses = []
        self.masses = []
        self.cortex_pct = []
        self.raw_materials = []
        self.artefact_types = []
        self.platform_types = []
        self.retouch = []

        if not self.samples:
            return

        # Find columns
        length_col = self._find_column(self.samples, 'length', 'len')
        width_col = self._find_column(self.samples, 'width', 'wid')
        thick_col = self._find_column(self.samples, 'thickness', 'thick')
        mass_col = self._find_column(self.samples, 'mass', 'weight')
        cortex_col = self._find_column(self.samples, 'cortex', 'cortex_pct')
        material_col = self._find_column(self.samples, 'raw_material', 'material', 'lithology')
        type_col = self._find_column(self.samples, 'type', 'artefact_type', 'typology')
        platform_col = self._find_column(self.samples, 'platform', 'platform_type')
        retouch_col = self._find_column(self.samples, 'retouch', 'retouch_type')

        for sample in self.samples:
            # Metrics
            if length_col:
                l = self._tof(sample.get(length_col))
                if l is not None and l > 0:
                    self.lengths.append(l)

            if width_col:
                w = self._tof(sample.get(width_col))
                if w is not None and w > 0:
                    self.widths.append(w)

            if thick_col:
                t = self._tof(sample.get(thick_col))
                if t is not None and t > 0:
                    self.thicknesses.append(t)

            if mass_col:
                m = self._tof(sample.get(mass_col))
                if m is not None and m > 0:
                    self.masses.append(m)

            # Cortex
            if cortex_col:
                c = self._tof(sample.get(cortex_col))
                if c is not None:
                    self.cortex_pct.append(c)

            # Categorical data
            if material_col:
                mat = sample.get(material_col)
                if mat:
                    self.raw_materials.append(str(mat))

            if type_col:
                typ = sample.get(type_col)
                if typ:
                    self.artefact_types.append(str(typ))

            if platform_col:
                plat = sample.get(platform_col)
                if plat:
                    self.platform_types.append(str(plat))

            if retouch_col:
                ret = sample.get(retouch_col)
                if ret:
                    self.retouch.append(str(ret))

    def _classify_blank(self, length, width):
        """Classify blank type based on L/W ratio."""
        if width <= 0:
            return "unknown"

        ratio = length / width
        if ratio >= 2.0:
            return "blade"
        elif ratio >= 1.5:
            return "bladelet"
        else:
            return "flake"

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
        rows.append(("N artefacts", str(n)))

        if self.lengths:
            rows.append(("Length range", f"{min(self.lengths):.1f}-{max(self.lengths):.1f} mm"))
            rows.append(("Mean length", f"{np.mean(self.lengths):.1f} mm"))

        if self.widths:
            rows.append(("Mean width", f"{np.mean(self.widths):.1f} mm"))

        if self.masses:
            rows.append(("Mean mass", f"{np.mean(self.masses):.1f} g"))

        if self.raw_materials:
            unique_mats = len(set(self.raw_materials))
            rows.append(("Raw materials", str(unique_mats)))

        return rows

    def _calc_validation(self, samples, columns):
        """Data validation."""
        rows = []

        if not samples:
            rows.append((WARN_ICON, "No data"))
            return rows

        # Check dimensions
        if self.lengths:
            bad_len = sum(1 for l in self.lengths if l <= 0)
            if bad_len == 0:
                rows.append((OK_ICON, "All lengths > 0"))
            else:
                rows.append((ERROR_ICON, f"{bad_len} invalid lengths"))

        if self.widths:
            bad_wid = sum(1 for w in self.widths if w <= 0)
            if bad_wid == 0:
                rows.append((OK_ICON, "All widths > 0"))
            else:
                rows.append((ERROR_ICON, f"{bad_wid} invalid widths"))

        # Check typology
        type_col = self._find_column(samples, 'type', 'artefact_type')
        if type_col:
            missing_type = sum(1 for s in samples if not s.get(type_col))
            if missing_type == 0:
                rows.append((OK_ICON, "All artefacts typed"))
            else:
                rows.append((WARN_ICON, f"{missing_type} untyped"))
        else:
            rows.append((INFO_ICON, "No typology column"))

        return rows

    def _calc_quick(self, samples, columns):
        """Quick calculations."""
        rows = []

        # Flaking index (L/W ratio)
        if self.lengths and self.widths:
            n = min(len(self.lengths), len(self.widths))
            ratios = [self.lengths[i] / self.widths[i] for i in range(n) if self.widths[i] > 0]

            if ratios:
                mean_ratio = np.mean(ratios)
                rows.append(("Mean L/W", f"{mean_ratio:.2f}"))

                # Blank classification
                blades = sum(1 for r in ratios if r >= 2.0)
                flakes = sum(1 for r in ratios if r < 2.0)
                rows.append(("Blades (≥2.0)", f"{blades} ({100*blades//len(ratios)}%)"))
                rows.append(("Flakes (<2.0)", f"{flakes} ({100*flakes//len(ratios)}%)"))

        # Cortex distribution
        if self.cortex_pct:
            high_cortex = sum(1 for c in self.cortex_pct if c > 50)
            no_cortex = sum(1 for c in self.cortex_pct if c == 0)
            rows.append(("Cortex >50%", f"{high_cortex} ({100*high_cortex//len(self.cortex_pct)}%)"))
            rows.append(("No cortex", f"{no_cortex} ({100*no_cortex//len(self.cortex_pct)}%)"))

        # Raw material diversity
        if self.raw_materials:
            mat_counts = Counter(self.raw_materials)
            dominant = mat_counts.most_common(1)[0]
            rows.append(("Dominant material", f"{dominant[0][:15]} ({dominant[1]})"))

        return rows

    # ----------------------------------------------------------------------
    # Custom UI elements
    # ----------------------------------------------------------------------
    def _add_custom_widgets(self):
        """Add custom widgets after base class sections."""
        self.custom_frame = ttk.Frame(self.frame)
        self.custom_frame.pack(fill=tk.BOTH, expand=True, padx=2, pady=2)

        self._create_metric_scatter()
        self._create_material_pie()
        self._create_cortex_histogram()
        self._create_data_table()

    def _create_metric_scatter(self):
        """Create scatter plot of length vs width."""
        frame = ttk.LabelFrame(self.custom_frame, text="Length vs Width", padding=10)
        frame.pack(fill="both", expand=True, padx=5, pady=5)

        fig = Figure(figsize=(5, 4), dpi=100)
        ax = fig.add_subplot(111)

        ax.set_xlabel("Length (mm)")
        ax.set_ylabel("Width (mm)")
        ax.set_title("Artefact Dimensions")
        ax.grid(True, linestyle=':', alpha=0.6)

        if self.lengths and self.widths:
            n = min(len(self.lengths), len(self.widths))
            ax.scatter(self.lengths[:n], self.widths[:n],
                      c='steelblue', alpha=0.7, edgecolors='black', s=50)

            # Add blade/flake boundary line (L/W = 2)
            max_len = max(self.lengths) * 1.1
            x_line = np.linspace(0, max_len, 100)
            y_line = x_line / 2
            ax.plot(x_line, y_line, 'r--', linewidth=2, label='Blade/Flake boundary')

            ax.legend()

            # Add statistics
            corr = np.corrcoef(self.lengths[:n], self.widths[:n])[0, 1]
            ax.text(0.05, 0.95, f"r = {corr:.3f}", transform=ax.transAxes,
                   fontsize=10, verticalalignment='top',
                   bbox=dict(boxstyle='round', facecolor='white', alpha=0.8))
        else:
            ax.text(0.5, 0.5, "Insufficient metric data", ha='center', va='center',
                   transform=ax.transAxes, fontsize=12)

        canvas = FigureCanvasTkAgg(fig, master=frame)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True)
        self.figures.append(fig)

    def _create_material_pie(self):
        """Create pie chart of raw materials."""
        frame = ttk.LabelFrame(self.custom_frame, text="Raw Materials", padding=10)
        frame.pack(fill="both", expand=True, padx=5, pady=5)

        fig = Figure(figsize=(5, 3), dpi=100)
        ax = fig.add_subplot(111)

        if self.raw_materials:
            material_counts = Counter(self.raw_materials)
            labels = [f"{m[:12]}..." if len(m) > 12 else m for m in material_counts.keys()]
            sizes = list(material_counts.values())

            # Explode smallest slice
            explode = [0.05 if s == min(sizes) else 0 for s in sizes]

            ax.pie(sizes, explode=explode, labels=labels, autopct='%1.1f%%',
                  shadow=True, startangle=90)
            ax.axis('equal')
            ax.set_title('Raw Material Distribution')
        else:
            ax.text(0.5, 0.5, "No material data", ha='center', va='center',
                   transform=ax.transAxes, fontsize=12)

        canvas = FigureCanvasTkAgg(fig, master=frame)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True)
        self.figures.append(fig)

    def _create_cortex_histogram(self):
        """Create histogram of cortex percentage."""
        frame = ttk.LabelFrame(self.custom_frame, text="Cortex Distribution", padding=10)
        frame.pack(fill="both", expand=True, padx=5, pady=5)

        fig = Figure(figsize=(5, 3), dpi=100)
        ax = fig.add_subplot(111)

        if self.cortex_pct:
            ax.hist(self.cortex_pct, bins=10, edgecolor='black',
                   alpha=0.7, color='brown')
            ax.set_xlabel("Cortex %")
            ax.set_ylabel("Frequency")
            ax.set_title("Cortex Preservation")
            ax.grid(True, linestyle=':', alpha=0.6)

            # Add reduction stage indicators
            ax.axvline(x=50, color='red', linestyle='--', alpha=0.7, label='Primary/Secondary')
            ax.axvline(x=5, color='green', linestyle='--', alpha=0.7, label='Tertiary')
            ax.legend()
        else:
            ax.text(0.5, 0.5, "No cortex data", ha='center', va='center',
                   transform=ax.transAxes, fontsize=12)

        canvas = FigureCanvasTkAgg(fig, master=frame)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True)
        self.figures.append(fig)

    def _create_data_table(self):
        """Create table of artefact data."""
        frame = ttk.LabelFrame(self.custom_frame, text="Artefact Inventory", padding=10)
        frame.pack(fill="x", padx=5, pady=5)

        cols = ["ID", "Length", "Width", "L/W", "Material", "Type"]
        tree = ttk.Treeview(frame, columns=cols, show="headings", height=6)

        for col in cols:
            tree.heading(col, text=col)
            tree.column(col, width=80, anchor="center")

        # Add data (first 15 artefacts)
        n = min(len(self.samples), 15)
        for i in range(n):
            sample = self.samples[i]
            sample_id = sample.get('Sample_ID', f"ART-{i+1:03d}")
            if len(sample_id) > 8:
                sample_id = sample_id[:8]

            length = self.lengths[i] if i < len(self.lengths) else 0
            width = self.widths[i] if i < len(self.widths) else 0
            lw_ratio = length/width if width > 0 else 0
            material = self.raw_materials[i][:10] if i < len(self.raw_materials) else "-"
            a_type = self.artefact_types[i][:10] if i < len(self.artefact_types) else "-"

            tree.insert("", "end", values=(
                sample_id,
                f"{length:.1f}" if length > 0 else "-",
                f"{width:.1f}" if width > 0 else "-",
                f"{lw_ratio:.2f}" if lw_ratio > 0 else "-",
                material,
                a_type
            ))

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
