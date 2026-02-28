"""
Spatial / GIS Right Panel
===========================
P1 operations:
  Summary  : N points, lat/lon bounding box, coordinate system hint
  Validate : Lat -90 to 90, lon -180 to 180, no duplicates
  Quick    : Bounding box area (km²), centroid, nearest-neighbour mean dist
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


class SpatialPanel(FieldPanelBase):
    PANEL_ID = "spatial"
    PANEL_NAME = "Spatial / GIS"
    PANEL_ICON = "🗺️"
    DETECT_COLUMNS = ['latitude', 'longitude', 'lat', 'lon', 'long',
                      'easting', 'northing', 'x_coord', 'y_coord', 'utm']
    is_right_panel = True

    def __init__(self, parent, app):
        super().__init__(parent, app)

        # Initialize data storage
        self.latitude = []
        self.longitude = []
        self.easting = []
        self.northing = []
        self.utm_zone = []
        self.sample_id = []
        self.figures = []
        self.samples = []

        # Derived values
        self.centroid = None
        self.bounding_box = None
        self.bounding_box_area = None
        self.mean_nn_distance = None

        # Load data and compute
        self.refresh()

    def _extract_data(self):
        """Extract spatial data from samples."""
        self.latitude = []
        self.longitude = []
        self.easting = []
        self.northing = []
        self.utm_zone = []
        self.sample_id = []

        if not self.samples:
            return

        # Find columns
        lat_col = self._find_column(self.samples, 'latitude', 'lat')
        lon_col = self._find_column(self.samples, 'longitude', 'lon', 'long')
        east_col = self._find_column(self.samples, 'easting', 'x', 'x_coord')
        north_col = self._find_column(self.samples, 'northing', 'y', 'y_coord')
        utm_col = self._find_column(self.samples, 'utm_zone', 'zone', 'utm')
        id_col = self._find_column(self.samples, 'sample_id', 'id', 'point_id')

        for sample in self.samples:
            # Sample ID
            if id_col:
                sid = sample.get(id_col)
                if sid:
                    self.sample_id.append(str(sid))

            # Geographic coordinates
            if lat_col:
                lat = self._tof(sample.get(lat_col))
                if lat is not None:
                    self.latitude.append(lat)

            if lon_col:
                lon = self._tof(sample.get(lon_col))
                if lon is not None:
                    self.longitude.append(lon)

            # Projected coordinates
            if east_col:
                east = self._tof(sample.get(east_col))
                if east is not None:
                    self.easting.append(east)

            if north_col:
                north = self._tof(sample.get(north_col))
                if north is not None:
                    self.northing.append(north)

            # UTM zone
            if utm_col:
                zone = sample.get(utm_col)
                if zone:
                    self.utm_zone.append(str(zone))

        # Calculate derived values
        self._calculate_spatial_metrics()

    def _haversine(self, lat1, lon1, lat2, lon2):
        """Calculate great-circle distance between two points in km."""
        R = 6371.0  # Earth's radius in km

        lat1_rad = math.radians(lat1)
        lat2_rad = math.radians(lat2)
        dlat = math.radians(lat2 - lat1)
        dlon = math.radians(lon2 - lon1)

        a = (math.sin(dlat/2)**2 +
             math.cos(lat1_rad) * math.cos(lat2_rad) * math.sin(dlon/2)**2)
        c = 2 * math.atan2(math.sqrt(a), math.sqrt(1-a))

        return R * c

    def _calculate_spatial_metrics(self):
        """Calculate spatial metrics like centroid, bounding box, etc."""
        self.centroid = None
        self.bounding_box = None
        self.bounding_box_area = None
        self.mean_nn_distance = None

        if len(self.latitude) < 2 or len(self.longitude) < 2:
            return

        # Centroid
        self.centroid = (np.mean(self.latitude), np.mean(self.longitude))

        # Bounding box
        self.bounding_box = {
            'min_lat': min(self.latitude),
            'max_lat': max(self.latitude),
            'min_lon': min(self.longitude),
            'max_lon': max(self.longitude)
        }

        # Approximate bounding box area (km²)
        lat_center = (self.bounding_box['min_lat'] + self.bounding_box['max_lat']) / 2
        lon_center = (self.bounding_box['min_lon'] + self.bounding_box['max_lon']) / 2

        width = self._haversine(lat_center, self.bounding_box['min_lon'],
                               lat_center, self.bounding_box['max_lon'])
        height = self._haversine(self.bounding_box['min_lat'], lon_center,
                                self.bounding_box['max_lat'], lon_center)

        self.bounding_box_area = width * height

        # Mean nearest neighbour distance (sample for speed if >100 points)
        n_points = len(self.latitude)
        if n_points > 100:
            # Sample 100 random points
            indices = np.random.choice(n_points, 100, replace=False)
        else:
            indices = range(n_points)

        nn_distances = []
        for i in indices:
            min_dist = float('inf')
            for j in range(n_points):
                if i == j:
                    continue
                dist = self._haversine(self.latitude[i], self.longitude[i],
                                      self.latitude[j], self.longitude[j])
                if dist < min_dist:
                    min_dist = dist
            if min_dist != float('inf'):
                nn_distances.append(min_dist)

        if nn_distances:
            self.mean_nn_distance = np.mean(nn_distances)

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
        rows.append(("N points", str(n)))

        if self.latitude and self.longitude:
            rows.append(("Lat range", f"{min(self.latitude):.4f} - {max(self.latitude):.4f}"))
            rows.append(("Lon range", f"{min(self.longitude):.4f} - {max(self.longitude):.4f}"))

        if self.centroid:
            rows.append(("Centroid", f"({self.centroid[0]:.4f}, {self.centroid[1]:.4f})"))

        if self.bounding_box_area:
            rows.append(("BBox area", f"{self.bounding_box_area:.1f} km²"))

        if self.utm_zone:
            # Most common UTM zone
            zone_counts = Counter(self.utm_zone)
            common_zone = zone_counts.most_common(1)[0]
            rows.append(("UTM zone", common_zone[0]))

        return rows

    def _calc_validation(self, samples, columns):
        """Data validation."""
        rows = []

        if not samples:
            rows.append((WARN_ICON, "No data"))
            return rows

        # Check for coordinate columns
        lat_col = self._find_column(samples, 'latitude', 'lat')
        lon_col = self._find_column(samples, 'longitude', 'lon', 'long')

        if lat_col:
            rows.append((OK_ICON, f"Latitude: {lat_col}"))
        else:
            rows.append((ERROR_ICON, "No latitude column"))

        if lon_col:
            rows.append((OK_ICON, f"Longitude: {lon_col}"))
        else:
            rows.append((ERROR_ICON, "No longitude column"))

        # Validate coordinate ranges
        if self.latitude:
            bad_lat = sum(1 for lat in self.latitude if not (-90 <= lat <= 90))
            if bad_lat == 0:
                rows.append((OK_ICON, "All latitudes valid"))
            else:
                rows.append((ERROR_ICON, f"{bad_lat} latitudes out of range"))

        if self.longitude:
            bad_lon = sum(1 for lon in self.longitude if not (-180 <= lon <= 180))
            if bad_lon == 0:
                rows.append((OK_ICON, "All longitudes valid"))
            else:
                rows.append((ERROR_ICON, f"{bad_lon} longitudes out of range"))

        # Check for duplicate coordinates
        if self.latitude and self.longitude:
            coords = list(zip(self.latitude, self.longitude))
            unique_coords = set(coords)
            if len(coords) != len(unique_coords):
                duplicates = len(coords) - len(unique_coords)
                rows.append((WARN_ICON, f"{duplicates} duplicate coordinates"))

        return rows

    def _calc_quick(self, samples, columns):
        """Quick calculations."""
        rows = []

        if self.mean_nn_distance:
            rows.append(("Mean NN dist", f"{self.mean_nn_distance:.2f} km"))

        if self.bounding_box_area:
            rows.append(("BBox area", f"{self.bounding_box_area:.1f} km²"))

        # Point density
        if self.bounding_box_area and self.bounding_box_area > 0:
            density = len(self.latitude) / self.bounding_box_area
            rows.append(("Point density", f"{density:.2f} pts/km²"))

        # Coordinate precision (estimated)
        if self.latitude:
            lat_precision = np.std(self.latitude)
            rows.append(("Lat spread", f"{lat_precision:.4f}°"))

        if self.longitude:
            lon_precision = np.std(self.longitude)
            rows.append(("Lon spread", f"{lon_precision:.4f}°"))

        return rows

    # ----------------------------------------------------------------------
    # Custom UI elements
    # ----------------------------------------------------------------------
    def _add_custom_widgets(self):
        """Add custom widgets after base class sections."""
        self.custom_frame = ttk.Frame(self.frame)
        self.custom_frame.pack(fill=tk.BOTH, expand=True, padx=2, pady=2)

        self._create_location_map()
        self._create_distance_matrix()
        self._create_coordinate_table()

    def _create_location_map(self):
        """Create simple location map."""
        frame = ttk.LabelFrame(self.custom_frame, text="Location Map", padding=10)
        frame.pack(fill="both", expand=True, padx=5, pady=5)

        fig = Figure(figsize=(5, 4), dpi=100)
        ax = fig.add_subplot(111)

        if self.latitude and self.longitude:
            ax.scatter(self.longitude, self.latitude, c='red', s=50,
                      alpha=0.7, edgecolors='black')

            ax.set_xlabel("Longitude")
            ax.set_ylabel("Latitude")
            ax.set_title(f"Sample Locations (n={len(self.latitude)})")
            ax.grid(True, linestyle=':', alpha=0.6)

            # Add bounding box
            if self.bounding_box:
                x_box = [self.bounding_box['min_lon'], self.bounding_box['max_lon'],
                        self.bounding_box['max_lon'], self.bounding_box['min_lon'],
                        self.bounding_box['min_lon']]
                y_box = [self.bounding_box['min_lat'], self.bounding_box['min_lat'],
                        self.bounding_box['max_lat'], self.bounding_box['max_lat'],
                        self.bounding_box['min_lat']]
                ax.plot(x_box, y_box, 'b--', linewidth=1, alpha=0.7, label='Bounding box')

            # Add centroid
            if self.centroid:
                ax.plot(self.centroid[1], self.centroid[0], 'g*', markersize=15,
                       label='Centroid')

            ax.legend()
        else:
            ax.text(0.5, 0.5, "No coordinate data", ha='center', va='center',
                   transform=ax.transAxes, fontsize=12)

        canvas = FigureCanvasTkAgg(fig, master=frame)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True)
        self.figures.append(fig)

    def _create_distance_matrix(self):
        """Create distance matrix heatmap."""
        frame = ttk.LabelFrame(self.custom_frame, text="Distance Matrix", padding=10)
        frame.pack(fill="both", expand=True, padx=5, pady=5)

        fig = Figure(figsize=(5, 4), dpi=100)
        ax = fig.add_subplot(111)

        n_points = len(self.latitude)
        if n_points >= 2 and n_points <= 50:  # Limit to reasonable size
            # Calculate distance matrix
            dist_matrix = np.zeros((n_points, n_points))
            for i in range(n_points):
                for j in range(n_points):
                    dist_matrix[i, j] = self._haversine(
                        self.latitude[i], self.longitude[i],
                        self.latitude[j], self.longitude[j]
                    )

            im = ax.imshow(dist_matrix, cmap='YlOrRd', aspect='auto')
            plt.colorbar(im, ax=ax, label='Distance (km)')

            ax.set_xlabel("Point Index")
            ax.set_ylabel("Point Index")
            ax.set_title("Pairwise Distances")
        else:
            if n_points < 2:
                msg = "Need at least 2 points"
            else:
                msg = f"Too many points ({n_points}) for matrix display"
            ax.text(0.5, 0.5, msg, ha='center', va='center',
                   transform=ax.transAxes, fontsize=12)

        canvas = FigureCanvasTkAgg(fig, master=frame)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True)
        self.figures.append(fig)

    def _create_coordinate_table(self):
        """Create table of coordinates."""
        frame = ttk.LabelFrame(self.custom_frame, text="Coordinate List", padding=10)
        frame.pack(fill="x", padx=5, pady=5)

        cols = ["ID", "Latitude", "Longitude"]
        tree = ttk.Treeview(frame, columns=cols, show="headings", height=6)

        for col in cols:
            tree.heading(col, text=col)
            tree.column(col, width=100, anchor="center")

        # Add data
        n = min(len(self.samples), 20)
        for i in range(n):
            sid = self.sample_id[i] if i < len(self.sample_id) else f"P{i+1:03d}"
            lat = f"{self.latitude[i]:.6f}" if i < len(self.latitude) else "-"
            lon = f"{self.longitude[i]:.6f}" if i < len(self.longitude) else "-"

            tree.insert("", "end", values=(sid, lat, lon))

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
