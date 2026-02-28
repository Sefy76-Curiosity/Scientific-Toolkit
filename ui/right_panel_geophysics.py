"""
Geophysics Right Panel
========================
P1 operations:
  Summary  : N stations, elevation range, gravity/mag range
  Validate : Required columns, elevation data, no NaN values
  Quick    : Free-air correction, Bouguer anomaly stats, IGRF removal
"""

import tkinter as tk
from tkinter import ttk
import numpy as np
import matplotlib
matplotlib.use('TkAgg')
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

from .right_panel import FieldPanelBase, OK_ICON, WARN_ICON, ERROR_ICON, INFO_ICON


class GeophysicsPanel(FieldPanelBase):
    PANEL_ID = "geophysics"
    PANEL_NAME = "Geophysics"
    PANEL_ICON = "🌍"
    DETECT_COLUMNS = ['gravity', 'g_obs', 'magnetic', 'mag_obs', 'total_field',
                      'elevation', 'altitude', 'bouguer', 'igrf', 'free_air']
    is_right_panel = True

    def __init__(self, parent, app):
        super().__init__(parent, app)

        # Initialize data storage
        self.elevation = []
        self.gravity_obs = []
        self.magnetic_obs = []
        self.igrf = []
        self.latitude = []
        self.longitude = []
        self.station_id = []
        self.figures = []
        self.samples = []

        # Derived anomalies
        self.free_air_anomaly = []
        self.bouguer_anomaly = []
        self.magnetic_anomaly = []

        # Load data and compute
        self.refresh()

    def _extract_data(self):
        """Extract geophysical data from samples."""
        self.elevation = []
        self.gravity_obs = []
        self.magnetic_obs = []
        self.igrf = []
        self.latitude = []
        self.longitude = []
        self.station_id = []

        self.free_air_anomaly = []
        self.bouguer_anomaly = []
        self.magnetic_anomaly = []

        if not self.samples:
            return

        # Find columns
        elev_col = self._find_column(self.samples, 'elevation', 'altitude', 'z', 'height')
        grav_col = self._find_column(self.samples, 'gravity', 'g_obs', 'grav')
        mag_col = self._find_column(self.samples, 'magnetic', 'mag_obs', 'total_field', 't')
        igrf_col = self._find_column(self.samples, 'igrf', 'reference_field', 'igrf_value')
        lat_col = self._find_column(self.samples, 'latitude', 'lat')
        lon_col = self._find_column(self.samples, 'longitude', 'lon', 'long')
        id_col = self._find_column(self.samples, 'station_id', 'station', 'id')

        for sample in self.samples:
            # Station ID
            if id_col:
                sid = sample.get(id_col)
                if sid:
                    self.station_id.append(str(sid))

            # Coordinates
            if lat_col:
                lat = self._tof(sample.get(lat_col))
                if lat is not None:
                    self.latitude.append(lat)

            if lon_col:
                lon = self._tof(sample.get(lon_col))
                if lon is not None:
                    self.longitude.append(lon)

            # Elevation
            if elev_col:
                elev = self._tof(sample.get(elev_col))
                if elev is not None:
                    self.elevation.append(elev)

            # Gravity
            if grav_col:
                g = self._tof(sample.get(grav_col))
                if g is not None:
                    self.gravity_obs.append(g)

            # Magnetic
            if mag_col:
                m = self._tof(sample.get(mag_col))
                if m is not None:
                    self.magnetic_obs.append(m)

            # IGRF
            if igrf_col:
                igrf_val = self._tof(sample.get(igrf_col))
                if igrf_val is not None:
                    self.igrf.append(igrf_val)

        # Calculate anomalies
        self._calculate_anomalies()

    def _calculate_anomalies(self):
        """Calculate geophysical anomalies."""
        # Free-air correction: +0.3086 mGal/m
        if self.gravity_obs and self.elevation and len(self.gravity_obs) == len(self.elevation):
            self.free_air_anomaly = [
                g + 0.3086 * h for g, h in zip(self.gravity_obs, self.elevation)
            ]

        # Simple Bouguer correction (assuming density 2.67 g/cm³)
        if self.free_air_anomaly and self.elevation:
            self.bouguer_anomaly = [
                fa - 0.0419 * 2.67 * h for fa, h in zip(self.free_air_anomaly, self.elevation)
            ]

        # Magnetic anomaly (T_obs - IGRF)
        if self.magnetic_obs and self.igrf and len(self.magnetic_obs) == len(self.igrf):
            self.magnetic_anomaly = [
                m - i for m, i in zip(self.magnetic_obs, self.igrf)
            ]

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
        rows.append(("N stations", str(n)))

        if self.elevation:
            rows.append(("Elevation range", f"{min(self.elevation):.0f}-{max(self.elevation):.0f} m"))

        if self.gravity_obs:
            rows.append(("Gravity range", f"{min(self.gravity_obs):.2f}-{max(self.gravity_obs):.2f} mGal"))

        if self.magnetic_obs:
            rows.append(("Magnetic range", f"{min(self.magnetic_obs):.0f}-{max(self.magnetic_obs):.0f} nT"))

        if self.bouguer_anomaly:
            rows.append(("Bouguer range", f"{min(self.bouguer_anomaly):.2f}-{max(self.bouguer_anomaly):.2f} mGal"))

        return rows

    def _calc_validation(self, samples, columns):
        """Data validation."""
        rows = []

        if not samples:
            rows.append((WARN_ICON, "No data"))
            return rows

        # Check for critical columns
        if self.elevation:
            rows.append((OK_ICON, f"Elevation data: {len(self.elevation)} points"))
        else:
            rows.append((WARN_ICON, "No elevation data"))

        if self.gravity_obs:
            rows.append((OK_ICON, f"Gravity data: {len(self.gravity_obs)} points"))
        else:
            rows.append((INFO_ICON, "No gravity data"))

        if self.magnetic_obs:
            rows.append((OK_ICON, f"Magnetic data: {len(self.magnetic_obs)} points"))
        else:
            rows.append((INFO_ICON, "No magnetic data"))

        # Check data completeness
        if self.latitude and self.longitude:
            rows.append((OK_ICON, "Coordinates present"))

        return rows

    def _calc_quick(self, samples, columns):
        """Quick calculations."""
        rows = []

        # Free-air anomaly stats
        if self.free_air_anomaly:
            rows.append(("Free-air mean", f"{np.mean(self.free_air_anomaly):.2f} mGal"))

        # Bouguer anomaly stats
        if self.bouguer_anomaly:
            rows.append(("Bouguer mean", f"{np.mean(self.bouguer_anomaly):.2f} mGal"))

        # Magnetic anomaly stats
        if self.magnetic_anomaly:
            rows.append(("Mag anomaly mean", f"{np.mean(self.magnetic_anomaly):.1f} nT"))
            rows.append(("Mag anomaly range",
                        f"{min(self.magnetic_anomaly):.0f}-{max(self.magnetic_anomaly):.0f} nT"))

        # Regional gradient (if we have coordinates)
        if len(self.bouguer_anomaly) > 1 and len(self.latitude) > 1:
            # Very simplified gradient estimate
            grad = (max(self.bouguer_anomaly) - min(self.bouguer_anomaly)) / len(self.bouguer_anomaly)
            rows.append(("Regional gradient", f"{grad:.3f} mGal/km"))

        return rows

    # ----------------------------------------------------------------------
    # Custom UI elements
    # ----------------------------------------------------------------------
    def _add_custom_widgets(self):
        """Add custom widgets after base class sections."""
        self.custom_frame = ttk.Frame(self.frame)
        self.custom_frame.pack(fill=tk.BOTH, expand=True, padx=2, pady=2)

        self._create_anomaly_profile()
        self._create_station_map()
        self._create_correction_comparison()

    def _create_anomaly_profile(self):
        """Create anomaly profile plot."""
        frame = ttk.LabelFrame(self.custom_frame, text="Anomaly Profiles", padding=10)
        frame.pack(fill="both", expand=True, padx=5, pady=5)

        fig = Figure(figsize=(5, 4), dpi=100)
        ax = fig.add_subplot(111)

        ax.set_xlabel("Station")
        ax.set_ylabel("Anomaly (mGal)")
        ax.set_title("Gravity Anomalies")
        ax.grid(True, linestyle=':', alpha=0.6)

        x = range(len(self.samples))

        if self.free_air_anomaly:
            ax.plot(x[:len(self.free_air_anomaly)], self.free_air_anomaly,
                   'b-', linewidth=1.5, label='Free-air', alpha=0.7)

        if self.bouguer_anomaly:
            ax.plot(x[:len(self.bouguer_anomaly)], self.bouguer_anomaly,
                   'r-', linewidth=1.5, label='Bouguer', alpha=0.7)

        if self.magnetic_anomaly:
            ax2 = ax.twinx()
            ax2.plot(x[:len(self.magnetic_anomaly)], self.magnetic_anomaly,
                    'g-', linewidth=1.5, label='Magnetic', alpha=0.7)
            ax2.set_ylabel('Magnetic Anomaly (nT)')

        ax.legend(loc='upper left')
        fig.tight_layout()

        if not (self.free_air_anomaly or self.bouguer_anomaly or self.magnetic_anomaly):
            ax.text(0.5, 0.5, "No anomaly data", ha='center', va='center',
                   transform=ax.transAxes, fontsize=12)

        canvas = FigureCanvasTkAgg(fig, master=frame)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True)
        self.figures.append(fig)

    def _create_station_map(self):
        """Create simple station map."""
        frame = ttk.LabelFrame(self.custom_frame, text="Station Map", padding=10)
        frame.pack(fill="both", expand=True, padx=5, pady=5)

        fig = Figure(figsize=(5, 4), dpi=100)
        ax = fig.add_subplot(111)

        if self.latitude and self.longitude:
            scatter = ax.scatter(self.longitude, self.latitude,
                                c=self.bouguer_anomaly if self.bouguer_anomaly else 'blue',
                                s=50, cmap='viridis', edgecolors='black')

            ax.set_xlabel("Longitude")
            ax.set_ylabel("Latitude")
            ax.set_title("Station Locations")
            ax.grid(True, linestyle=':', alpha=0.6)

            if self.bouguer_anomaly:
                plt.colorbar(scatter, ax=ax, label='Bouguer Anomaly (mGal)')

            # Add station labels
            for i, sid in enumerate(self.station_id[:10]):  # Label first 10
                if i < len(self.longitude) and i < len(self.latitude):
                    ax.annotate(sid, (self.longitude[i], self.latitude[i]),
                               xytext=(5, 5), textcoords='offset points', fontsize=8)
        else:
            ax.text(0.5, 0.5, "No coordinate data", ha='center', va='center',
                   transform=ax.transAxes, fontsize=12)

        canvas = FigureCanvasTkAgg(fig, master=frame)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True)
        self.figures.append(fig)

    def _create_correction_comparison(self):
        """Create comparison of gravity corrections."""
        frame = ttk.LabelFrame(self.custom_frame, text="Gravity Corrections", padding=10)
        frame.pack(fill="x", padx=5, pady=5)

        if self.gravity_obs and self.free_air_anomaly and self.bouguer_anomaly:
            # Create a simple table of corrections
            cols = ["Station", "Observed", "Free-air", "Bouguer"]
            tree = ttk.Treeview(frame, columns=cols, show="headings", height=5)

            for col in cols:
                tree.heading(col, text=col)
                tree.column(col, width=90, anchor="center")

            n = min(len(self.station_id) if self.station_id else 999, 10)
            for i in range(n):
                sid = self.station_id[i] if i < len(self.station_id) else f"S{i+1}"
                obs = f"{self.gravity_obs[i]:.2f}" if i < len(self.gravity_obs) else "-"
                fa = f"{self.free_air_anomaly[i]:.2f}" if i < len(self.free_air_anomaly) else "-"
                bg = f"{self.bouguer_anomaly[i]:.2f}" if i < len(self.bouguer_anomaly) else "-"

                tree.insert("", "end", values=(sid, obs, fa, bg))

            scrollbar = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
            tree.configure(yscrollcommand=scrollbar.set)

            tree.pack(side="left", fill="both", expand=True)
            scrollbar.pack(side="right", fill="y")
        else:
            ttk.Label(frame, text="Insufficient gravity data for corrections"
                     ).pack(pady=10)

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
