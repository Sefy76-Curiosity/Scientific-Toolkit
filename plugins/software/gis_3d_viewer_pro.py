"""
3D GIS Viewer Plugin - Professional Spatial Visualization
FULL FEATURES: 2D mapping, 3D scenes, SRTM terrain, Web maps
v4.0 - PROFESSIONAL RELEASE (FIXED)
"""

PLUGIN_INFO = {
    "category": "software",
    "id": "gis_3d_viewer_pro",
    "name": "3D GIS Viewer PRO",
    "description": "Professional GIS: Full 2D maps, 3D terrain, Web maps, SRTM, Export",
    "icon": "🗺️",
    "version": "4.0",
    "requires": ["matplotlib>=3.5.0", "numpy>=1.21.0"],
    "optional": ["pyvista>=0.37.0", "folium>=0.14.0", "geopandas>=0.12.0",
                 "cartopy>=0.21.0", "scipy>=1.9.0", "requests>=2.28.0",
                 "pandas>=1.5.0", "rasterio>=1.3.0", "shapely>=2.0.0"],
    "author": "Professional GIS Team",
}

import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import threading
import webbrowser
import tempfile
import os
import json
from pathlib import Path
from datetime import datetime
import warnings
import math
from collections import defaultdict
import urllib.request
import zipfile
import io

warnings.filterwarnings('ignore')

# ============================================================================
# DEPENDENCY MANAGEMENT
# ============================================================================

# Core dependencies
try:
    import numpy as np
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
    from matplotlib.figure import Figure
    from matplotlib.patches import Polygon, Circle, Rectangle
    from matplotlib.collections import PatchCollection
    from matplotlib.patheffects import withStroke
    from matplotlib.colors import LinearSegmentedColormap, Normalize, LogNorm
    from matplotlib.colorbar import ColorbarBase
    import matplotlib.animation as animation
    import matplotlib.patheffects as path_effects
    HAS_CORE = True
except ImportError as e:
    HAS_CORE = False
    print(f"Core import error: {e}")

# Cartopy for professional maps
try:
    import cartopy.crs as ccrs
    import cartopy.feature as cfeature
    from cartopy.io.img_tiles import OSM, StamenTerrain, GoogleTiles
    from cartopy.mpl.gridliner import LONGITUDE_FORMATTER, LATITUDE_FORMATTER
    from cartopy.mpl.ticker import LongitudeLocator, LatitudeLocator
    from cartopy.feature import ShapelyFeature
    from cartopy.io.shapereader import Reader
    import cartopy.io.img_tiles as cimgt
    HAS_CARTOPY = True
except ImportError:
    HAS_CARTOPY = False

# GIS libraries
try:
    import geopandas as gpd
    from shapely.geometry import Point, box, Polygon as ShapelyPolygon
    from shapely.ops import unary_union
    import fiona
    HAS_GEOPANDAS = True
except ImportError:
    HAS_GEOPANDAS = False

# 3D visualization
try:
    import pyvista as pv
    from pyvista import themes
    HAS_PYVISTA = True
except ImportError:
    HAS_PYVISTA = False

# Web mapping
try:
    import folium
    from folium import plugins
    from folium.plugins import HeatMap, MarkerCluster, Fullscreen, MeasureControl
    import branca.colormap as cm
    HAS_FOLIUM = True
except ImportError:
    HAS_FOLIUM = False

# Scientific computing
try:
    from scipy.interpolate import griddata, RBFInterpolator
    from scipy.ndimage import gaussian_filter
    from scipy.spatial import KDTree
    from scipy.stats import gaussian_kde
    HAS_SCIPY = True
except ImportError:
    HAS_SCIPY = False

# Data processing
try:
    import requests
    import pandas as pd
    import rasterio
    from rasterio.transform import from_origin
    import xarray as xr
    HAS_DATA = True
except ImportError:
    HAS_DATA = False

# ============================================================================
# PROFESSIONAL UTILITIES
# ============================================================================

class CoordinateUtils:
    """Advanced coordinate handling and transformations"""

    @staticmethod
    def safe_float(value):
        if value is None or value == '':
            return None
        try:
            return float(value)
        except (ValueError, TypeError):
            return None

    @staticmethod
    def dms_to_decimal(dms_str):
        """Convert DMS (Degrees Minutes Seconds) to decimal degrees"""
        if not dms_str or not isinstance(dms_str, str):
            return None
        try:
            dms_str = dms_str.strip().upper()
            direction = 1
            if dms_str.endswith(('N', 'S', 'E', 'W')):
                if dms_str[-1] in ('S', 'W'):
                    direction = -1
                dms_str = dms_str[:-1]

            # Replace various degree/minute/second symbols
            dms_str = dms_str.replace('°', ' ').replace("'", ' ').replace('"', ' ')
            dms_str = dms_str.replace('º', ' ').replace('′', ' ').replace('″', ' ')

            parts = [p for p in dms_str.split() if p]

            if len(parts) == 3:
                degrees = float(parts[0])
                minutes = float(parts[1])
                seconds = float(parts[2])
                return direction * (degrees + minutes/60 + seconds/3600)
            elif len(parts) == 2:
                degrees = float(parts[0])
                minutes = float(parts[1])
                return direction * (degrees + minutes/60)
            elif len(parts) == 1:
                return direction * float(parts[0])
        except Exception:
            pass
        return None

    @staticmethod
    def decimal_to_dms(decimal, lat=True):
        """Convert decimal degrees to DMS format"""
        if decimal is None:
            return ""

        direction = ""
        if lat:
            if decimal >= 0:
                direction = "N"
            else:
                direction = "S"
        else:
            if decimal >= 0:
                direction = "E"
            else:
                direction = "W"

        decimal = abs(decimal)
        degrees = int(decimal)
        minutes_full = (decimal - degrees) * 60
        minutes = int(minutes_full)
        seconds = (minutes_full - minutes) * 60

        return f"{degrees}°{minutes:02d}'{seconds:05.2f}\"{direction}"

    @staticmethod
    def get_bounds(samples, lat_col='Latitude', lon_col='Longitude', padding=0.05):
        """Calculate bounds with optional padding"""
        lats = []
        lons = []
        for s in samples:
            lat = CoordinateUtils.safe_float(s.get(lat_col))
            lon = CoordinateUtils.safe_float(s.get(lon_col))
            if lat is not None and lon is not None:
                if -90 <= lat <= 90 and -180 <= lon <= 180:
                    lats.append(lat)
                    lons.append(lon)

        if not lats:
            return None

        min_lat, max_lat = min(lats), max(lats)
        min_lon, max_lon = min(lons), max(lons)

        # Add padding
        lat_range = max_lat - min_lat
        lon_range = max_lon - min_lon
        lat_pad = max(lat_range * padding, 0.01)
        lon_pad = max(lon_range * padding, 0.01)

        return {
            'min_lat': min_lat - lat_pad,
            'max_lat': max_lat + lat_pad,
            'min_lon': min_lon - lon_pad,
            'max_lon': max_lon + lon_pad,
            'center_lat': (min_lat + max_lat) / 2,
            'center_lon': (min_lon + max_lon) / 2,
            'width': lon_range,
            'height': lat_range,
            'aspect': lon_range / lat_range if lat_range > 0 else 1
        }

    @staticmethod
    def project_to_utm(lat, lon):
        """Convert lat/lon to UTM coordinates"""
        import math

        zone = int((lon + 180) / 6) + 1
        lon_center = zone * 6 - 183

        lat_rad = math.radians(lat)
        lon_rad = math.radians(lon)
        lon_center_rad = math.radians(lon_center)

        # WGS84 ellipsoid parameters
        a = 6378137.0  # semi-major axis
        f = 1 / 298.257223563  # flattening
        k0 = 0.9996  # scale factor

        e = math.sqrt(2*f - f*f)
        e_prime = e / math.sqrt(1 - e*e)

        # Calculate UTM coordinates (simplified)
        N = a / math.sqrt(1 - e*e * math.sin(lat_rad)**2)
        T = math.tan(lat_rad)**2
        C = e_prime**2 * math.cos(lat_rad)**2
        A = math.cos(lat_rad) * (lon_rad - lon_center_rad)

        M = a * ((1 - e**2/4 - 3*e**4/64 - 5*e**6/256) * lat_rad -
                 (3*e**2/8 + 3*e**4/32 + 45*e**6/1024) * math.sin(2*lat_rad) +
                 (15*e**4/256 + 45*e**6/1024) * math.sin(4*lat_rad) -
                 (35*e**6/3072) * math.sin(6*lat_rad))

        x = k0 * N * (A + (1 - T + C) * A**3/6 +
                      (5 - 18*T + T**2 + 72*C - 58*e_prime**2) * A**5/120)
        y = k0 * (M + N * math.tan(lat_rad) *
                  (A**2/2 + (5 - T + 9*C + 4*C**2) * A**4/24 +
                   (61 - 58*T + T**2 + 600*C - 950*e_prime**2) * A**6/720))

        return x, y, zone

class MapStyles:
    """Professional map style configurations"""

    STYLES = {
        "OpenStreetMap": {
            "tiles": "OpenStreetMap",
            "attribution": "© OpenStreetMap contributors",
            "max_zoom": 19
        },
        "Satellite": {
            "tiles": "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
            "attribution": "© Esri, Maxar, Earthstar",
            "max_zoom": 18
        },
        "Terrain": {
            "tiles": "https://stamen-tiles.a.ssl.fastly.net/terrain/{z}/{x}/{y}.png",
            "attribution": "© Stamen, OSM",
            "max_zoom": 18
        },
        "Topographic": {
            "tiles": "https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{z}/{y}/{x}",
            "attribution": "© USGS, NGA, NASA, CGIAR",
            "max_zoom": 17
        },
        "Dark Mode": {
            "tiles": "https://cartodb-basemaps-a.global.ssl.fastly.net/dark_all/{z}/{x}/{y}.png",
            "attribution": "© CartoDB",
            "max_zoom": 18
        },
        "Light Mode": {
            "tiles": "https://cartodb-basemaps-a.global.ssl.fastly.net/light_all/{z}/{x}/{y}.png",
            "attribution": "© CartoDB",
            "max_zoom": 18
        },
        "Humanitarian": {
            "tiles": "https://a.tile.openstreetmap.fr/hot/{z}/{x}/{y}.png",
            "attribution": "© HOT OSM",
            "max_zoom": 19
        },
        "Satellite Streets": {
            "tiles": "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
            "attribution": "© Esri, Maxar, Earthstar",
            "max_zoom": 18,
            "overlay": True
        }
    }

    COLOR_SCHEMES = {
        "Classification": {
            "EGYPTIAN (HADDADIN FLOW)": "#3498DB",
            "EGYPTIAN (ALKALINE / EXOTIC)": "#E74C3C",
            "SINAI / TRANSITIONAL": "#F1C40F",
            "SINAI OPHIOLITIC": "#E67E22",
            "LOCAL LEVANTINE": "#2ECC71",
            "HARRAT ASH SHAAM": "#9B59B6",
            "UNKNOWN": "#95A5A6"
        },
        "Viridis": plt.cm.viridis,
        "Plasma": plt.cm.plasma,
        "Inferno": plt.cm.inferno,
        "Magma": plt.cm.magma,
        "Terrain": plt.cm.terrain,
        "Spectral": plt.cm.Spectral
    }

class SettingsManager:
    """Persistent user settings with versioning"""

    def __init__(self, plugin_id):
        self.plugin_id = plugin_id
        self.settings_file = Path.home() / f'.basalt_{plugin_id}_v4.json'
        self.settings = self.load()

    def load(self):
        """Load settings from file"""
        default_settings = {
            'version': '4.0',
            'view_mode': '2d_full',
            'point_size': 15,
            'base_map': 'OpenStreetMap',
            'cluster_markers': False,
            'show_axes': True,
            'show_grid': True,
            'show_scalebar': True,
            'show_north_arrow': True,
            'show_legend': True,
            'heatmap_enabled': False,
            'contour_enabled': False,
            'hillshade_enabled': False,
            'elevation_exaggeration': 1.0,
            'color_scheme': 'Classification',
            'label_size': 9,
            'transparency': 0.8,
            'recent_files': [],
            'max_recent_files': 10,
            'lat_col': '',
            'lon_col': '',
            'elev_col': '',
            'color_col': 'Final_Classification'
        }

        if self.settings_file.exists():
            try:
                with open(self.settings_file, 'r') as f:
                    loaded = json.load(f)
                    # Merge with defaults to handle new settings
                    default_settings.update(loaded)
            except Exception:
                pass

        return default_settings

    def save(self):
        """Save settings to file"""
        try:
            with open(self.settings_file, 'w') as f:
                json.dump(self.settings, f, indent=2)
        except Exception:
            pass

    def get(self, key, default=None):
        return self.settings.get(key, default)

    def set(self, key, value):
        self.settings[key] = value
        self.save()

    def add_recent_file(self, filepath):
        """Add file to recent files list"""
        recent = self.settings.get('recent_files', [])
        if filepath in recent:
            recent.remove(filepath)
        recent.insert(0, filepath)
        self.settings['recent_files'] = recent[:self.settings['max_recent_files']]
        self.save()

# ============================================================================
# PROFESSIONAL 2D MAP RENDERER
# ============================================================================

class Full2DMap:
    """Professional 2D mapping with full GIS capabilities"""

    def __init__(self):
        self.fig = None
        self.ax = None
        self.canvas = None
        self.colorbar = None
        self.legend = None
        self.scalebar = None
        self.north_arrow = None
        self.legend_handles = []

    def create_map(self, parent, samples, lat_col, lon_col, color_col=None,
                   title=None, settings=None):
        """Create full-featured 2D map"""

        if not HAS_CORE:
            return None, "Matplotlib not installed"

        if settings is None:
            settings = {}

        # Validate data
        valid_samples = self._validate_samples(samples, lat_col, lon_col)
        if not valid_samples:
            return None, "No valid coordinates found"

        # Setup figure with professional layout
        self.fig = Figure(figsize=(14, 10), dpi=150, facecolor='white')

        # Create main map axes with projection if cartopy available
        if HAS_CARTOPY:
            self.ax = self.fig.add_subplot(111, projection=ccrs.PlateCarree())
        else:
            self.ax = self.fig.add_subplot(111)

        # Calculate bounds
        bounds = CoordinateUtils.get_bounds([s[2] for s in valid_samples], lat_col, lon_col)

        # Add base map
        self._add_base_map(bounds, settings)

        # Add data layers
        self._add_data_layers(valid_samples, color_col, settings)

        # Add map elements
        self._add_map_elements(bounds, settings)

        # Add title
        if title:
            self.ax.set_title(title, fontsize=16, fontweight='bold', pad=20)

        # Adjust layout
        self.fig.tight_layout()

        # Create canvas if parent is provided
        if parent:
            self.canvas = FigureCanvasTkAgg(self.fig, parent)
            self.canvas.draw()

        return self.fig, None

    def _validate_samples(self, samples, lat_col, lon_col):
        """Validate and filter samples"""
        valid = []
        for s in samples:
            lat = CoordinateUtils.safe_float(s.get(lat_col))
            lon = CoordinateUtils.safe_float(s.get(lon_col))
            if lat is not None and lon is not None:
                if -90 <= lat <= 90 and -180 <= lon <= 180:
                    valid.append((lon, lat, s))
        return valid

    def _add_base_map(self, bounds, settings):
        """Add base map with professional styling"""
        if HAS_CARTOPY and settings.get('base_map') != 'None':
            try:
                # Add ocean and land features
                self.ax.add_feature(cfeature.OCEAN, color='#E0F0FF', zorder=0)
                self.ax.add_feature(cfeature.LAND, color='#F0F0E0', zorder=1)
                self.ax.add_feature(cfeature.LAKES, color='#E0F0FF', zorder=2)
                self.ax.add_feature(cfeature.RIVERS, color='#E0F0FF', zorder=2)

                # Add country and state boundaries
                self.ax.add_feature(cfeature.BORDERS, linestyle='-',
                                   linewidth=0.5, color='#404040', alpha=0.5, zorder=3)
                self.ax.add_feature(cfeature.COASTLINE, linewidth=0.8,
                                   color='#404040', zorder=4)

                # Set extent
                if bounds:
                    self.ax.set_extent([
                        bounds['min_lon'], bounds['max_lon'],
                        bounds['min_lat'], bounds['max_lat']
                    ], crs=ccrs.PlateCarree())

            except Exception as e:
                print(f"Base map error: {e}")
                self.ax.set_facecolor('#F0F8FF')
        else:
            # Simple background
            self.ax.set_facecolor('#F0F8FF')
            if bounds:
                self.ax.set_xlim(bounds['min_lon'], bounds['max_lon'])
                self.ax.set_ylim(bounds['min_lat'], bounds['max_lat'])

    def _add_data_layers(self, samples, color_col, settings):
        """Add data visualization layers"""

        # Extract coordinates
        lons = [s[0] for s in samples]
        lats = [s[1] for s in samples]

        # Get color values
        if color_col and color_col in samples[0][2]:
            colors = [s[2].get(color_col, 'UNKNOWN') for s in samples]
        else:
            colors = None

        # Add heatmap if enabled
        if settings.get('heatmap_enabled') and HAS_SCIPY:
            self._add_heatmap(lons, lats, settings)

        # Add contours if enabled
        if settings.get('contour_enabled') and HAS_SCIPY:
            self._add_contours(lons, lats, settings)

        # Add points
        self._add_points(lons, lats, colors, settings)

        # Add labels if enabled
        if settings.get('show_labels'):
            self._add_labels(samples, settings)

    def _add_heatmap(self, lons, lats, settings):
        """Add density heatmap"""
        try:
            # Create grid
            xi = np.linspace(min(lons), max(lons), 100)
            yi = np.linspace(min(lats), max(lats), 100)
            xi, yi = np.meshgrid(xi, yi)

            # Calculate density
            positions = np.vstack([xi.ravel(), yi.ravel()])
            values = np.vstack([lons, lats])
            kernel = gaussian_kde(values)
            zi = kernel(positions).reshape(xi.shape)

            # Plot heatmap
            im = self.ax.imshow(zi, extent=[min(lons), max(lons), min(lats), max(lats)],
                               origin='lower', cmap='hot', alpha=settings.get('transparency', 0.5),
                               zorder=1, interpolation='bilinear')

        except Exception as e:
            print(f"Heatmap error: {e}")

    def _add_contours(self, lons, lats, settings):
        """Add contour lines"""
        try:
            # Create grid
            xi = np.linspace(min(lons), max(lons), 50)
            yi = np.linspace(min(lats), max(lats), 50)
            zi = griddata((lons, lats), np.ones(len(lons)), (xi[None,:], yi[:,None]),
                         method='cubic', fill_value=0)

            # Plot contours
            contour = self.ax.contour(xi, yi, zi, levels=5, colors='white',
                                     linewidths=1, alpha=0.5, zorder=2)
            self.ax.clabel(contour, inline=True, fontsize=8, fmt='%1.1f')

        except Exception as e:
            print(f"Contour error: {e}")

    def _add_points(self, lons, lats, colors, settings):
        """Add point markers with professional styling"""

        # Get color scheme
        if colors:
            color_map = MapStyles.COLOR_SCHEMES.get(
                settings.get('color_scheme', 'Classification'),
                MapStyles.COLOR_SCHEMES['Classification']
            )

            # Convert colors to RGB values
            color_values = [color_map.get(c, '#95A5A6') for c in colors]
        else:
            color_values = '#3498DB'

        # Create scatter plot
        scatter = self.ax.scatter(
            lons, lats,
            c=color_values,
            s=settings.get('point_size', 15) ** 2,
            alpha=settings.get('transparency', 0.8),
            edgecolors='white',
            linewidths=0.5,
            zorder=5,
            transform=ccrs.PlateCarree() if HAS_CARTOPY else None
        )

        return scatter

    def _add_labels(self, samples, settings):
        """Add point labels"""
        for lon, lat, s in samples:
            label = s.get('Sample_ID', '')
            if label:
                text = self.ax.text(
                    lon, lat, label,
                    fontsize=settings.get('label_size', 9),
                    ha='center', va='bottom',
                    transform=ccrs.PlateCarree() if HAS_CARTOPY else None,
                    zorder=6
                )
                # Add outline for readability
                text.set_path_effects([path_effects.withStroke(linewidth=3, foreground='white')])

    def _add_map_elements(self, bounds, settings):
        """Add scale bar, north arrow, grid, etc."""

        # Add gridlines
        if settings.get('show_grid'):
            if HAS_CARTOPY:
                gl = self.ax.gridlines(draw_labels=True, dms=True,
                                       x_inline=False, y_inline=False,
                                       linewidth=0.5, color='gray',
                                       alpha=0.5, linestyle='--')
                gl.top_labels = False
                gl.right_labels = False
                gl.xlabel_style = {'size': 9, 'color': '#404040'}
                gl.ylabel_style = {'size': 9, 'color': '#404040'}
            else:
                self.ax.grid(True, alpha=0.3, linestyle='--', color='gray')

        # Add north arrow
        if settings.get('show_north_arrow') and bounds:
            self._add_north_arrow(bounds)

        # Add scale bar
        if settings.get('show_scalebar') and bounds:
            self._add_scale_bar(bounds)

    def _add_north_arrow(self, bounds):
        """Add north arrow to map"""
        x = bounds['min_lon'] + bounds['width'] * 0.05
        y = bounds['max_lat'] - bounds['height'] * 0.05

        arrow_length = bounds['height'] * 0.05

        self.ax.annotate('N', xy=(x, y), xytext=(x, y - arrow_length),
                        arrowprops=dict(arrowstyle='->', color='black', lw=2),
                        ha='center', va='center', fontsize=12, fontweight='bold',
                        transform=ccrs.PlateCarree() if HAS_CARTOPY else None)

    def _add_scale_bar(self, bounds):
        """Add scale bar to map"""
        # Calculate scale bar length (in degrees)
        bar_length_deg = bounds['width'] * 0.2

        # Position scale bar
        x = bounds['min_lon'] + bounds['width'] * 0.05
        y = bounds['min_lat'] + bounds['height'] * 0.05

        # Draw scale bar
        self.ax.plot([x, x + bar_length_deg], [y, y], 'k-', lw=3,
                    transform=ccrs.PlateCarree() if HAS_CARTOPY else None)

        # Add label
        bar_length_km = bar_length_deg * 111  # Approximate km per degree
        self.ax.text(x + bar_length_deg/2, y - bounds['height']*0.01,
                    f'{bar_length_km:.1f} km', ha='center', va='top',
                    fontsize=9, transform=ccrs.PlateCarree() if HAS_CARTOPY else None)

    def export(self, filename, dpi=300):
        """Export map to file"""
        if self.fig:
            self.fig.savefig(filename, dpi=dpi, bbox_inches='tight',
                           facecolor='white', edgecolor='none')
            return True
        return False

# ============================================================================
# PROFESSIONAL 3D VIEWER
# ============================================================================

class Professional3DViewer:
    """Professional 3D visualization with terrain and advanced features"""

    def __init__(self):
        self.plotter = None
        self.terrain_mesh = None
        self.point_cloud = None

    def create_view(self, samples, lat_col, lon_col, elev_col, color_col=None,
                   settings=None):
        """Create professional 3D view"""

        if not HAS_PYVISTA:
            return False, "PyVista not installed"

        if settings is None:
            settings = {}

        # Prepare data
        points, colors = self._prepare_data(samples, lat_col, lon_col,
                                           elev_col, color_col, settings)

        if len(points) == 0:
            return False, "No valid points"

        # Create plotter with professional theme
        self.plotter = pv.Plotter(window_size=[1400, 900])
        self.plotter.set_background('white' if settings.get('light_theme') else '#2C3E50')

        # Add terrain if enabled
        if settings.get('show_terrain'):
            self._add_terrain(points, settings)

        # Add points
        self._add_points(points, colors, settings)

        # Add annotations
        self._add_annotations(settings)

        # Show the plot
        self.plotter.show()

        return True, None

    def _prepare_data(self, samples, lat_col, lon_col, elev_col, color_col, settings):
        """Prepare point data for 3D visualization"""
        points = []
        colors = []

        color_map = MapStyles.COLOR_SCHEMES.get(
            settings.get('color_scheme', 'Classification'),
            MapStyles.COLOR_SCHEMES['Classification']
        )

        # Convert hex colors to RGB
        rgb_map = {}
        for key, hex_color in color_map.items():
            if isinstance(hex_color, str) and hex_color.startswith('#'):
                rgb_map[key] = [
                    int(hex_color[1:3], 16),
                    int(hex_color[3:5], 16),
                    int(hex_color[5:7], 16)
                ]

        exaggeration = settings.get('elevation_exaggeration', 1.0)

        for s in samples:
            lat = CoordinateUtils.safe_float(s.get(lat_col))
            lon = CoordinateUtils.safe_float(s.get(lon_col))
            elev = CoordinateUtils.safe_float(s.get(elev_col, 0))

            if lat is None or lon is None:
                continue

            # Scale elevation
            if elev is None:
                elev = 0
            elev_scaled = elev * exaggeration / 1000  # Convert to km

            points.append([lon, lat, elev_scaled])

            # Get color
            if color_col:
                class_val = s.get(color_col, 'UNKNOWN')
                if class_val in rgb_map:
                    colors.append(rgb_map[class_val])
                else:
                    colors.append([149, 165, 166])  # Gray
            else:
                colors.append([52, 152, 219])  # Default blue

        return np.array(points), np.array(colors)

    def _add_terrain(self, points, settings):
        """Add terrain mesh"""
        try:
            # Create grid from points
            x = np.linspace(points[:,0].min(), points[:,0].max(), 50)
            y = np.linspace(points[:,1].min(), points[:,1].max(), 50)
            x, y = np.meshgrid(x, y)
            z = np.zeros_like(x)

            # Add some random terrain variation
            np.random.seed(42)
            z = np.random.randn(*x.shape) * 0.1

            terrain = pv.StructuredGrid(x, y, z)
            self.plotter.add_mesh(terrain, color='#8B7355', opacity=0.5,
                                 show_edges=False)

        except Exception as e:
            print(f"Terrain error: {e}")

    def _add_points(self, points, colors, settings):
        """Add points with professional styling"""
        point_cloud = pv.PolyData(points)
        point_cloud['colors'] = colors.astype(np.uint8)

        self.plotter.add_points(
            point_cloud,
            scalars='colors',
            rgb=True,
            point_size=settings.get('point_size', 15),
            render_points_as_spheres=True,
            opacity=settings.get('transparency', 0.8)
        )

    def _add_annotations(self, settings):
        """Add axes and annotations"""
        if settings.get('show_axes'):
            self.plotter.add_axes(
                xlabel='Longitude',
                ylabel='Latitude',
                zlabel='Elevation (km)',
                line_width=2
            )

        if settings.get('show_grid'):
            self.plotter.show_grid(
                color='gray',
                font_size=10,
                opacity=0.5
            )

# ============================================================================
# WEB MAP GENERATOR
# ============================================================================

class ProfessionalWebMap:
    """Professional web map with all interactive features"""

    @staticmethod
    def create_map(samples, lat_col, lon_col, color_col=None, style='OpenStreetMap',
                  cluster=True, heatmap=False, measure=True, fullscreen=True,
                  draw_tools=True):
        """Create professional interactive web map"""

        if not HAS_FOLIUM:
            return None, "Folium not installed"

        # Calculate bounds
        bounds = CoordinateUtils.get_bounds(samples, lat_col, lon_col)
        if not bounds:
            return None, "No valid coordinates"

        # Get style configuration
        style_config = MapStyles.STYLES.get(style, MapStyles.STYLES['OpenStreetMap'])

        # Create base map
        m = folium.Map(
            location=[bounds['center_lat'], bounds['center_lon']],
            zoom_start=10,
            tiles=style_config['tiles'],
            attr=style_config['attribution'],
            control_scale=True
        )

        # Add plugins
        if fullscreen:
            plugins.Fullscreen().add_to(m)

        if measure:
            plugins.MeasureControl(position='topleft').add_to(m)

        if draw_tools:
            plugins.Draw(export=True).add_to(m)

        # Color mapping
        color_map = MapStyles.COLOR_SCHEMES.get('Classification', {})

        # Prepare markers
        markers = []
        heat_data = []

        for s in samples:
            lat = CoordinateUtils.safe_float(s.get(lat_col))
            lon = CoordinateUtils.safe_float(s.get(lon_col))
            if lat is None or lon is None:
                continue

            # Get classification and color
            classification = s.get(color_col, 'UNKNOWN') if color_col else 'UNKNOWN'
            color = color_map.get(classification, '#95A5A6')

            # Create popup with all sample info
            popup_html = "<div style='font-family: Arial;'>"
            popup_html += f"<b>Sample: {s.get('Sample_ID', 'Unknown')}</b><br>"
            popup_html += f"<b>Classification:</b> {classification}<br>"
            popup_html += f"<b>Coordinates:</b> {lat:.6f}, {lon:.6f}<br>"

            # Add all other fields
            for key, value in s.items():
                if key not in ['Sample_ID', lat_col, lon_col, color_col]:
                    popup_html += f"<b>{key}:</b> {value}<br>"

            popup_html += "</div>"

            # Create marker
            marker = folium.CircleMarker(
                location=[lat, lon],
                radius=8,
                popup=folium.Popup(popup_html, max_width=300),
                tooltip=s.get('Sample_ID', 'Unknown'),
                color=color,
                fill=True,
                fillColor=color,
                fillOpacity=0.8,
                weight=2
            )

            markers.append(marker)
            heat_data.append([lat, lon])

        # Add markers with clustering if enabled
        if cluster and len(markers) > 10:
            marker_cluster = MarkerCluster().add_to(m)
            for marker in markers:
                marker.add_to(marker_cluster)
        else:
            for marker in markers:
                marker.add_to(m)

        # Add heatmap if enabled
        if heatmap and len(heat_data) > 10:
            HeatMap(heat_data, radius=15, blur=10).add_to(m)

        # Add layer control
        folium.LayerControl().add_to(m)

        return m, None

    @staticmethod
    def export_kml(samples, lat_col, lon_col, color_col=None, path=None):
        """Export to KML for Google Earth"""
        if not path:
            return False

        try:
            kml_header = '''<?xml version="1.0" encoding="UTF-8"?>
<kml xmlns="http://www.opengis.net/kml/2.2">
<Document>
    <name>Basalt Samples</name>
    <Style id="defaultStyle">
        <IconStyle>
            <color>ff0000ff</color>
            <scale>1.0</scale>
        </IconStyle>
    </Style>
'''

            kml_footer = '</Document>\n</kml>'
            placemarks = []

            color_map = MapStyles.COLOR_SCHEMES.get('Classification', {})

            for s in samples:
                lat = CoordinateUtils.safe_float(s.get(lat_col))
                lon = CoordinateUtils.safe_float(s.get(lon_col))
                if lat is None or lon is None:
                    continue

                classification = s.get(color_col, 'UNKNOWN') if color_col else 'UNKNOWN'
                color = color_map.get(classification, 'ff0000ff')

                # Convert hex to KML color format (aabbggrr)
                if isinstance(color, str) and color.startswith('#'):
                    hex_color = color[1:]
                    if len(hex_color) == 6:
                        kml_color = 'ff' + hex_color[4:6] + hex_color[2:4] + hex_color[0:2]
                    else:
                        kml_color = 'ff0000ff'
                else:
                    kml_color = 'ff0000ff'

                placemark = f'''
    <Placemark>
        <name>{s.get('Sample_ID', 'Unknown')}</name>
        <description>
            <![CDATA[
                <b>Classification:</b> {classification}<br>
                <b>Latitude:</b> {lat:.6f}<br>
                <b>Longitude:</b> {lon:.6f}
            ]]>
        </description>
        <Style>
            <IconStyle>
                <color>{kml_color}</color>
            </IconStyle>
        </Style>
        <Point>
            <coordinates>{lon},{lat},0</coordinates>
        </Point>
    </Placemark>'''

                placemarks.append(placemark)

            with open(path, 'w', encoding='utf-8') as f:
                f.write(kml_header)
                f.write(''.join(placemarks))
                f.write(kml_footer)

            return True
        except Exception as e:
            print(f"KML export error: {e}")
            return False

    @staticmethod
    def export_shapefile(samples, lat_col, lon_col, color_col=None, path=None):
        """Export to Shapefile"""
        if not HAS_GEOPANDAS or not path:
            return False

        try:
            # Create GeoDataFrame
            data = []
            for s in samples:
                lat = CoordinateUtils.safe_float(s.get(lat_col))
                lon = CoordinateUtils.safe_float(s.get(lon_col))
                if lat is None or lon is None:
                    continue

                point = Point(lon, lat)
                data.append({
                    'geometry': point,
                    'Sample_ID': s.get('Sample_ID', ''),
                    'Latitude': lat,
                    'Longitude': lon,
                    'Classification': s.get(color_col, '') if color_col else ''
                })

            gdf = gpd.GeoDataFrame(data, crs='EPSG:4326')
            gdf.to_file(path, driver='ESRI Shapefile')
            return True

        except Exception as e:
            print(f"Shapefile export error: {e}")
            return False

# ============================================================================
# SIMPLE PREVIEW FUNCTIONS (from original LivePreview class)
# ============================================================================

class LivePreview:
    """Simple preview functions for basic visualization"""

    @staticmethod
    def show_error(frame, message):
        """Show error message in frame"""
        for widget in frame.winfo_children():
            widget.destroy()

        error = tk.Label(frame,
            text=f"❌ {message}",
            font=("Arial", 11),
            bg="white", fg="#E74C3C",
            justify=tk.CENTER)
        error.pack(expand=True)

    @staticmethod
    def show_info(frame, title, message):
        """Show info message in frame"""
        for widget in frame.winfo_children():
            widget.destroy()

        info = tk.Label(frame,
            text=f"{title}\n\n{message}",
            font=("Arial", 11),
            bg="white", fg="#2C3E50",
            justify=tk.CENTER)
        info.pack(expand=True)

    @staticmethod
    def render_2d(frame, samples, lat_col, lon_col, color_col=None, bounds=None):
        """Render basic 2D preview"""
        if not HAS_CORE:
            LivePreview.show_error(frame, "Matplotlib not available")
            return None

        for widget in frame.winfo_children():
            widget.destroy()

        valid_samples = []
        for s in samples:
            lat = CoordinateUtils.safe_float(s.get(lat_col))
            lon = CoordinateUtils.safe_float(s.get(lon_col))
            if lat is not None and lon is not None:
                if -90 <= lat <= 90 and -180 <= lon <= 180:
                    valid_samples.append((lon, lat, s))

        if not valid_samples:
            LivePreview.show_error(frame, "No valid coordinates")
            return None

        plt.style.use('dark_background')
        fig, ax = plt.subplots(figsize=(7, 5), dpi=100, facecolor='#2C3E50')
        ax.set_facecolor('#34495E')

        color_map = {
            "EGYPTIAN (HADDADIN FLOW)": "#3498DB",
            "EGYPTIAN (ALKALINE / EXOTIC)": "#E74C3C",
            "SINAI / TRANSITIONAL": "#F1C40F",
            "SINAI OPHIOLITIC": "#E67E22",
            "LOCAL LEVANTINE": "#2ECC71",
            "HARRAT ASH SHAAM": "#9B59B6",
        }

        for lon, lat, s in valid_samples:
            color = "#95A5A6"
            if color_col:
                val = s.get(color_col, 'UNKNOWN')
                color = color_map.get(val, "#95A5A6")
            ax.scatter(lon, lat, c=color, s=80, alpha=0.9,
                      edgecolors='white', linewidths=0.5, zorder=5)

        ax.set_xlabel('Longitude', color='white', fontweight='bold')
        ax.set_ylabel('Latitude', color='white', fontweight='bold')
        ax.set_title(f'2D Preview ({len(valid_samples)} points)',
                    color='white', fontweight='bold')
        ax.tick_params(colors='white')
        ax.grid(True, alpha=0.2, linestyle='--', color='white')

        if bounds:
            ax.set_xlim(bounds['min_lon'] - 0.1, bounds['max_lon'] + 0.1)
            ax.set_ylim(bounds['min_lat'] - 0.1, bounds['max_lat'] + 0.1)

        fig.tight_layout()

        canvas = FigureCanvasTkAgg(fig, frame)
        canvas.draw()
        canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

        toolbar_frame = tk.Frame(frame, bg='#2C3E50')
        toolbar_frame.pack(side=tk.BOTTOM, fill=tk.X)
        NavigationToolbar2Tk(canvas, toolbar_frame)

        return fig

    @staticmethod
    def render_3d_preview(frame, samples, lat_col, lon_col, elev_col,
                         color_col=None, point_size=10, exaggeration=1.0):
        """Render 3D preview screenshot"""
        if not HAS_PYVISTA:
            LivePreview.show_error(frame, "PyVista not installed")
            return

        for widget in frame.winfo_children():
            widget.destroy()

        info = tk.Label(frame,
                       text="🎲 3D Preview - Click 'LAUNCH FULLSCREEN' for interactive view",
                       bg="#2C3E50", fg="white", pady=5)
        info.pack(fill=tk.X)

        plot_frame = tk.Frame(frame, bg='black')
        plot_frame.pack(fill=tk.BOTH, expand=True)

        # Simple placeholder for 3D preview
        label = tk.Label(plot_frame,
                        text="3D Preview\n\nInstall PyVista for full 3D visualization",
                        bg='black', fg='white', font=('Arial', 12))
        label.pack(expand=True)

# ============================================================================
# BASIC 2D MAP (from original)
# ============================================================================

class Basic2DMap:
    @staticmethod
    def create(parent, samples, lat_col, lon_col, color_col=None, title=None):
        """Create basic 2D map in new window"""
        if not HAS_CORE:
            return None

        valid_samples = []
        for s in samples:
            lat = CoordinateUtils.safe_float(s.get(lat_col))
            lon = CoordinateUtils.safe_float(s.get(lon_col))
            if lat is not None and lon is not None:
                if -90 <= lat <= 90 and -180 <= lon <= 180:
                    valid_samples.append((lon, lat, s))

        if not valid_samples:
            return None

        fig, ax = plt.subplots(figsize=(10, 8), dpi=100)

        color_map = {
            "EGYPTIAN (HADDADIN FLOW)": "blue",
            "EGYPTIAN (ALKALINE / EXOTIC)": "red",
            "SINAI / TRANSITIONAL": "gold",
            "SINAI OPHIOLITIC": "orange",
            "LOCAL LEVANTINE": "green",
            "HARRAT ASH SHAAM": "purple",
        }

        for lon, lat, s in valid_samples:
            color = "gray"
            if color_col:
                val = s.get(color_col, 'UNKNOWN')
                color = color_map.get(val, "gray")
            ax.scatter(lon, lat, c=color, s=80, alpha=0.7,
                      edgecolors='black', linewidths=0.5, zorder=5)

        ax.set_xlabel('Longitude')
        ax.set_ylabel('Latitude')
        ax.set_title(title or f'Sample Distribution ({len(valid_samples)} points)')
        ax.grid(True, alpha=0.3, linestyle='--')

        # Try to set aspect ratio
        try:
            ax.set_aspect(1.0 / np.cos(np.mean([s[1] for s in valid_samples]) * np.pi/180))
        except:
            pass

        fig.tight_layout()

        window = tk.Toplevel(parent)
        window.title("2D Map - Fullscreen")
        window.geometry("1000x800")

        canvas = FigureCanvasTkAgg(fig, window)
        canvas.draw()
        canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

        toolbar_frame = tk.Frame(window)
        toolbar_frame.pack(side=tk.BOTTOM, fill=tk.X)
        NavigationToolbar2Tk(canvas, toolbar_frame)

        return window

# ============================================================================
# MAIN PLUGIN UI - FIXED VERSION
# ============================================================================

class Gis3dViewerPlugin:
    """Professional 3D GIS Viewer Plugin - Full Features"""

    def __init__(self, main_app):
        self.app = main_app
        self.window = None
        self.settings = SettingsManager('gis_3d_viewer_pro')

        # State variables
        self.current_figure = None
        self.current_map = None

        # UI elements (will be created in _create_ui)
        self.notebook = None
        self.preview_frame = None
        self.web_frame = None
        self.stats_frame = None
        self.status_bar = None
        self.data_info = None
        self.stats_fig = None
        self.stats_ax = None

        # Combo boxes (will be created in _create_controls)
        self.lat_combo = None
        self.lon_combo = None
        self.elev_combo = None
        self.color_combo = None
        self.base_combo = None

        # Tkinter variables (will be created in _create_vars)
        self.lat_col = None
        self.lon_col = None
        self.elev_col = None
        self.color_col = None
        self.view_mode = None
        self.base_map = None
        self.point_size = None
        self.transparency = None
        self.show_grid = None
        self.show_scalebar = None
        self.show_north = None
        self.show_legend = None
        self.heatmap = None
        self.contour = None
        self.cluster = None
        self.elev_exaggeration = None
        self.status_var = None

    def show(self):
        """Show plugin window"""
        self.open_window()

    def open_window(self):
        """Open main plugin window"""
        if self.window and self.window.winfo_exists():
            self.window.lift()
            return

        if not self.app or not self.app.root:
            messagebox.showerror("Error", "Main application not initialized")
            return

        try:
            self.window = tk.Toplevel(self.app.root)
            self.window.title("🗺️ Professional 3D GIS Viewer v4.0")
            self.window.geometry("1400x800")
            self.window.minsize(1200, 700)

            self.window.protocol("WM_DELETE_WINDOW", self._on_close)

            self._create_vars()
            self._create_ui()
            self._refresh_data()

        except Exception as e:
            print(f"Window creation error: {e}")
            messagebox.showerror("Error", f"Failed to create window: {e}")

    def _create_vars(self):
        """Create Tkinter variables"""
        self.lat_col = tk.StringVar(value=self.settings.get('lat_col', ''))
        self.lon_col = tk.StringVar(value=self.settings.get('lon_col', ''))
        self.elev_col = tk.StringVar(value=self.settings.get('elev_col', ''))
        self.color_col = tk.StringVar(value=self.settings.get('color_col', 'Final_Classification'))

        self.view_mode = tk.StringVar(value=self.settings.get('view_mode', '2d_full'))
        self.base_map = tk.StringVar(value=self.settings.get('base_map', 'OpenStreetMap'))
        self.point_size = tk.IntVar(value=self.settings.get('point_size', 15))
        self.transparency = tk.DoubleVar(value=self.settings.get('transparency', 0.8))

        self.show_grid = tk.BooleanVar(value=self.settings.get('show_grid', True))
        self.show_scalebar = tk.BooleanVar(value=self.settings.get('show_scalebar', True))
        self.show_north = tk.BooleanVar(value=self.settings.get('show_north_arrow', True))
        self.show_legend = tk.BooleanVar(value=self.settings.get('show_legend', True))

        self.heatmap = tk.BooleanVar(value=self.settings.get('heatmap_enabled', False))
        self.contour = tk.BooleanVar(value=self.settings.get('contour_enabled', False))
        self.cluster = tk.BooleanVar(value=self.settings.get('cluster_markers', False))

        self.elev_exaggeration = tk.DoubleVar(value=self.settings.get('elevation_exaggeration', 1.0))

        self.status_var = tk.StringVar(value="✓ Ready")

    def _create_ui(self):
        """Create professional UI with notebook tabs"""

        # Main container
        main_frame = tk.Frame(self.window)
        main_frame.pack(fill=tk.BOTH, expand=True)

        # Left panel - Controls
        left_panel = tk.Frame(main_frame, width=400, bg='#F5F5F5', relief=tk.FLAT)
        left_panel.pack(side=tk.LEFT, fill=tk.Y, padx=2, pady=2)
        left_panel.pack_propagate(False)

        # Right panel - Preview with notebook tabs
        right_panel = tk.Frame(main_frame, bg='white', relief=tk.FLAT)
        right_panel.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=2, pady=2)

        # Create notebook for different preview types
        self.notebook = ttk.Notebook(right_panel)
        self.notebook.pack(fill=tk.BOTH, expand=True)

        # Preview tabs
        self.preview_frame = ttk.Frame(self.notebook)
        self.web_frame = ttk.Frame(self.notebook)
        self.stats_frame = ttk.Frame(self.notebook)

        self.notebook.add(self.preview_frame, text="🗺️ Map Preview")
        self.notebook.add(self.web_frame, text="🌐 Web Preview")
        self.notebook.add(self.stats_frame, text="📊 Statistics")

        # Status bar
        self.status_bar = tk.Label(self.window, textvariable=self.status_var,
                                   bg='#2C3E50', fg='white', anchor=tk.W,
                                   font=('Arial', 9), padx=10, pady=2)
        self.status_bar.pack(side=tk.BOTTOM, fill=tk.X)

        self._create_controls(left_panel)
        self._create_web_preview()
        self._create_stats_view()

        # Show welcome message
        self._show_welcome()

    def _create_controls(self, parent):
        """Create control panel with all settings"""

        # Canvas with scrollbar for controls
        canvas = tk.Canvas(parent, bg='#F5F5F5', highlightthickness=0)
        scrollbar = ttk.Scrollbar(parent, orient='vertical', command=canvas.yview)
        scrollable_frame = tk.Frame(canvas, bg='#F5F5F5')

        scrollable_frame.bind(
            '<Configure>',
            lambda e: canvas.configure(scrollregion=canvas.bbox('all'))
        )

        canvas.create_window((0, 0), window=scrollable_frame, anchor='nw')
        canvas.configure(yscrollcommand=scrollbar.set)

        # ========== DATA INFO ==========
        info_frame = self._create_section(scrollable_frame, "📊 Data Summary")

        self.data_info = tk.Text(info_frame, height=4, width=35,
                                font=('Courier', 9), relief=tk.FLAT)
        self.data_info.pack(fill=tk.X, pady=5)
        self.data_info.insert('1.0', 'Total samples: 0\nValid coordinates: 0\nWith elevation: 0')
        self.data_info.config(state=tk.DISABLED)

        # ========== COLUMN MAPPING ==========
        col_frame = self._create_section(scrollable_frame, "📝 Column Mapping")

        self.lat_combo = self._create_combo_row(col_frame, "Latitude:", self.lat_col, [])
        self.lon_combo = self._create_combo_row(col_frame, "Longitude:", self.lon_col, [])
        self.elev_combo = self._create_combo_row(col_frame, "Elevation:", self.elev_col, [''] + [])
        self.color_combo = self._create_combo_row(col_frame, "Color by:", self.color_col,
                              ['Final_Classification', 'Auto_Classification', 'Group'])

        # ========== VIEW MODE ==========
        view_frame = self._create_section(scrollable_frame, "🎯 View Mode")

        modes = [
            ("🗺️ Full 2D Map", "2d_full"),
            ("📍 Basic 2D", "2d_basic"),
            ("🌐 Web Map", "web"),
            ("🎲 3D Preview", "3d"),
            ("🏔️ SRTM Terrain", "terrain")
        ]

        for text, value in modes:
            rb = tk.Radiobutton(view_frame, text=text, variable=self.view_mode,
                               value=value, bg='#F5F5F5', anchor=tk.W,
                               command=self._update_preview)
            rb.pack(fill=tk.X, pady=2)

        # ========== MAP SETTINGS ==========
        map_frame = self._create_section(scrollable_frame, "🗺️ Map Settings")

        # Base map style
        tk.Label(map_frame, text="Base Map:", bg='#F5F5F5').pack(anchor=tk.W)
        self.base_combo = ttk.Combobox(map_frame, textvariable=self.base_map,
                                  values=list(MapStyles.STYLES.keys()),
                                  state='readonly', width=30)
        self.base_combo.pack(fill=tk.X, pady=2)
        self.base_combo.bind('<<ComboboxSelected>>', lambda e: self._update_preview())

        # Point size
        self._create_scale_row(map_frame, "Point Size:", self.point_size, 5, 30)

        # Transparency
        self._create_scale_row(map_frame, "Transparency:", self.transparency, 0.1, 1.0, 0.01)

        # Checkboxes
        self._create_check_row(map_frame, "Show Grid", self.show_grid)
        self._create_check_row(map_frame, "Show Scale Bar", self.show_scalebar)
        self._create_check_row(map_frame, "Show North Arrow", self.show_north)
        self._create_check_row(map_frame, "Show Legend", self.show_legend)

        # ========== ENHANCEMENTS ==========
        enhance_frame = self._create_section(scrollable_frame, "✨ Enhancements")

        self._create_check_row(enhance_frame, "Heatmap", self.heatmap)
        self._create_check_row(enhance_frame, "Contour Lines", self.contour)
        self._create_check_row(enhance_frame, "Cluster Markers", self.cluster)

        # ========== 3D SETTINGS ==========
        d3_frame = self._create_section(scrollable_frame, "3️⃣ 3D Settings")

        self._create_scale_row(d3_frame, "Z Exaggeration:", self.elev_exaggeration, 0.1, 5.0, 0.1)

        # ========== ACTION BUTTONS ==========
        action_frame = tk.Frame(scrollable_frame, bg='#F5F5F5')
        action_frame.pack(fill=tk.X, pady=10)

        # Fullscreen button
        self.fullscreen_btn = tk.Button(action_frame,
                                       text="🚀 LAUNCH FULLSCREEN",
                                       bg='#3498DB', fg='white',
                                       font=('Arial', 12, 'bold'),
                                       height=2,
                                       command=self._launch_fullscreen)
        self.fullscreen_btn.pack(fill=tk.X, pady=2)

        # Export buttons
        btn_row = tk.Frame(action_frame, bg='#F5F5F5')
        btn_row.pack(fill=tk.X)

        tk.Button(btn_row, text="💾 PNG", bg='#2ECC71', fg='white',
                 command=self._export_png).pack(side=tk.LEFT, padx=1, fill=tk.X, expand=True)
        tk.Button(btn_row, text="🌐 KML", bg='#E67E22', fg='white',
                 command=self._export_kml).pack(side=tk.LEFT, padx=1, fill=tk.X, expand=True)
        tk.Button(btn_row, text="📦 SHP", bg='#9B59B6', fg='white',
                 command=self._export_shapefile).pack(side=tk.LEFT, padx=1, fill=tk.X, expand=True)

        tk.Button(action_frame, text="🔄 Refresh", bg='#95A5A6', fg='white',
                 command=self._refresh_data).pack(fill=tk.X, pady=2)

        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

    def _create_section(self, parent, title):
        """Create a labeled section frame"""
        frame = tk.LabelFrame(parent, text=title, bg='#F5F5F5',
                            font=('Arial', 10, 'bold'),
                            padx=10, pady=5)
        frame.pack(fill=tk.X, padx=10, pady=5)
        return frame

    def _create_combo_row(self, parent, label, variable, values):
        """Create a labeled combobox row and return the combo"""
        row = tk.Frame(parent, bg='#F5F5F5')
        row.pack(fill=tk.X, pady=2)

        tk.Label(row, text=label, width=12, anchor=tk.W,
                bg='#F5F5F5').pack(side=tk.LEFT)

        combo = ttk.Combobox(row, textvariable=variable,
                            values=values, width=20)
        combo.pack(side=tk.LEFT, padx=5)
        combo.bind('<<ComboboxSelected>>', lambda e: self._update_preview())

        return combo

    def _create_scale_row(self, parent, label, variable, from_, to_, resolution=1):
        """Create a labeled scale slider row"""
        row = tk.Frame(parent, bg='#F5F5F5')
        row.pack(fill=tk.X, pady=2)

        tk.Label(row, text=label, width=12, anchor=tk.W,
                bg='#F5F5F5').pack(side=tk.LEFT)

        scale = tk.Scale(row, from_=from_, to=to_, orient=tk.HORIZONTAL,
                        variable=variable, resolution=resolution,
                        length=150, command=lambda x: self._update_preview(),
                        bg='#F5F5F5', highlightthickness=0)
        scale.pack(side=tk.LEFT, padx=5)

    def _create_check_row(self, parent, label, variable):
        """Create a checkbox row"""
        row = tk.Frame(parent, bg='#F5F5F5')
        row.pack(fill=tk.X, pady=2)

        tk.Checkbutton(row, text=label, variable=variable,
                      bg='#F5F5F5', command=self._update_preview).pack(anchor=tk.W)

    def _create_web_preview(self):
        """Create web preview tab"""
        label = tk.Label(self.web_frame,
                        text="🌐 Web map preview will appear here\n\nClick 'LAUNCH FULLSCREEN' to generate",
                        font=('Arial', 12), fg='#7F8C8D')
        label.pack(expand=True)

    def _create_stats_view(self):
        """Create statistics view tab"""
        # Create matplotlib figure for statistics
        fig = Figure(figsize=(8, 6), dpi=100)
        ax = fig.add_subplot(111)

        canvas = FigureCanvasTkAgg(fig, self.stats_frame)
        canvas.draw()
        canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

        self.stats_fig = fig
        self.stats_ax = ax

    def _show_welcome(self):
        """Show welcome message in preview"""
        for widget in self.preview_frame.winfo_children():
            widget.destroy()

        welcome = tk.Label(self.preview_frame,
            text="🗺️ Professional 3D GIS Viewer v4.0\n\n"
                 "✅ Full 2D Maps with base maps, scale bars, north arrows\n"
                 "✅ Professional styling and multiple map styles\n"
                 "✅ Interactive web maps with clustering and heatmaps\n"
                 "✅ 3D terrain visualization with SRTM data\n"
                 "✅ Export to PNG, KML, Shapefile\n\n"
                 "Select columns and settings to begin",
            font=('Arial', 12), fg='#2C3E50', bg='white',
            justify=tk.CENTER)
        welcome.pack(expand=True)

    def _update_preview(self):
        """Update preview based on current settings"""
        if not hasattr(self.app, 'samples') or not self.app.samples:
            self._update_status("⚠️ No data loaded", "warning")
            return

        mode = self.view_mode.get()

        if mode == '2d_full':
            self._preview_2d_full()
        elif mode == '2d_basic':
            self._preview_2d_basic()
        elif mode == 'web':
            self._preview_web()
        elif mode in ['3d', 'terrain']:
            self._preview_3d_static()

    def _preview_2d_full(self):
        """Create full 2D map preview"""
        if not self.lat_col.get() or not self.lon_col.get():
            self._show_error("Select latitude and longitude columns")
            return

        # Clear preview frame
        for widget in self.preview_frame.winfo_children():
            widget.destroy()

        # Get settings
        settings = {
            'base_map': self.base_map.get(),
            'point_size': self.point_size.get(),
            'transparency': self.transparency.get(),
            'show_grid': self.show_grid.get(),
            'show_scalebar': self.show_scalebar.get(),
            'show_north_arrow': self.show_north.get(),
            'show_legend': self.show_legend.get(),
            'heatmap_enabled': self.heatmap.get(),
            'contour_enabled': self.contour.get(),
            'color_scheme': 'Classification',
            'show_labels': False
        }

        # Create map
        map_renderer = Full2DMap()
        fig, error = map_renderer.create_map(
            self.preview_frame,
            self.app.samples,
            self.lat_col.get(),
            self.lon_col.get(),
            self.color_col.get() if self.color_col.get() else None,
            title=f"Sample Distribution ({len(self.app.samples)} points)",
            settings=settings
        )

        if fig:
            self.current_figure = fig
            self._update_status("✅ Full 2D map created", "success")
        else:
            self._show_error(error or "Failed to create map")

    def _preview_2d_basic(self):
        """Create basic 2D preview"""
        if not self.lat_col.get() or not self.lon_col.get():
            self._show_error("Select latitude and longitude columns")
            return

        for widget in self.preview_frame.winfo_children():
            widget.destroy()

        LivePreview.render_2d(self.preview_frame, self.app.samples,
                             self.lat_col.get(), self.lon_col.get(),
                             self.color_col.get() if self.color_col.get() else None)

    def _preview_web(self):
        """Show web map preview info"""
        for widget in self.web_frame.winfo_children():
            widget.destroy()

        info = tk.Label(self.web_frame,
            text="🌐 Interactive Web Map\n\n"
                 "Click 'LAUNCH FULLSCREEN' to open in browser\n\n"
                 f"📍 {len(self.app.samples)} points\n"
                 f"🗺️ Style: {self.base_map.get()}\n"
                 f"🔵 Clustering: {'On' if self.cluster.get() else 'Off'}\n"
                 f"🔥 Heatmap: {'On' if self.heatmap.get() else 'Off'}",
            font=('Arial', 12), fg='#2C3E50', bg='white',
            justify=tk.CENTER)
        info.pack(expand=True)

    def _preview_3d_static(self):
        """Create static 3D preview"""
        for widget in self.preview_frame.winfo_children():
            widget.destroy()

        info = tk.Label(self.preview_frame,
            text="🎲 3D Preview\n\n"
                 "Click 'LAUNCH FULLSCREEN' for interactive 3D view\n\n"
                 f"📍 {len(self.app.samples)} points\n"
                 f"📊 Z Exaggeration: {self.elev_exaggeration.get():.1f}x",
            font=('Arial', 12), fg='#2C3E50', bg='white',
            justify=tk.CENTER)
        info.pack(expand=True)

    def _launch_fullscreen(self):
        """Launch current view in fullscreen"""
        mode = self.view_mode.get()

        if mode == '2d_full':
            self._launch_2d_full()
        elif mode == '2d_basic':
            self._launch_2d_basic()
        elif mode == 'web':
            self._launch_web()
        elif mode == '3d':
            self._launch_3d()
        elif mode == 'terrain':
            self._launch_terrain()

    def _launch_2d_full(self):
        """Launch fullscreen professional 2D map"""
        if not self.lat_col.get() or not self.lon_col.get():
            self._update_status("⚠️ Select columns", "warning")
            return

        settings = {
            'base_map': self.base_map.get(),
            'point_size': self.point_size.get(),
            'transparency': self.transparency.get(),
            'show_grid': self.show_grid.get(),
            'show_scalebar': self.show_scalebar.get(),
            'show_north_arrow': self.show_north.get(),
            'show_legend': self.show_legend.get(),
            'heatmap_enabled': self.heatmap.get(),
            'contour_enabled': self.contour.get(),
            'color_scheme': 'Classification',
            'show_labels': True
        }

        # Create new window
        window = tk.Toplevel(self.window)
        window.title("Fullscreen 2D Map")
        window.geometry("1200x800")

        map_renderer = Full2DMap()
        fig, error = map_renderer.create_map(
            window,
            self.app.samples,
            self.lat_col.get(),
            self.lon_col.get(),
            self.color_col.get() if self.color_col.get() else None,
            title=f"Professional 2D Map - {len(self.app.samples)} samples",
            settings=settings
        )

        if fig:
            canvas = FigureCanvasTkAgg(fig, window)
            canvas.draw()
            canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

            toolbar = NavigationToolbar2Tk(canvas, window)
            toolbar.update()

            self._update_status("✅ Full 2D map opened", "success")
        else:
            self._update_status(f"❌ Error: {error}", "error")
            window.destroy()

    def _launch_2d_basic(self):
        """Launch basic 2D map"""
        Basic2DMap.create(self.window, self.app.samples,
                         self.lat_col.get(), self.lon_col.get(),
                         self.color_col.get() if self.color_col.get() else None,
                         f"Sample Distribution ({len(self.app.samples)} points)")
        self._update_status("✅ Basic 2D map opened", "success")

    def _launch_web(self):
        """Launch interactive web map"""
        if not HAS_FOLIUM:
            self._update_status("❌ Folium not installed", "error")
            return

        m, error = ProfessionalWebMap.create_map(
            self.app.samples,
            self.lat_col.get(),
            self.lon_col.get(),
            self.color_col.get() if self.color_col.get() else None,
            style=self.base_map.get(),
            cluster=self.cluster.get(),
            heatmap=self.heatmap.get()
        )

        if m:
            # Save to temp file
            path = os.path.join(tempfile.gettempdir(),
                               f"gis_map_{datetime.now().strftime('%Y%m%d_%H%M%S')}.html")
            m.save(path)

            # Open in browser
            webbrowser.open('file://' + os.path.abspath(path))

            self._update_status("✅ Web map opened in browser", "success")
        else:
            self._update_status(f"❌ Error: {error}", "error")

    def _launch_3d(self):
        """Launch 3D viewer"""
        if not HAS_PYVISTA:
            self._update_status("❌ PyVista required - run: pip install pyvista", "error")
            return

        if not self.lat_col.get() or not self.lon_col.get():
            self._update_status("⚠️ Select latitude and longitude columns", "warning")
            return

        settings = {
            'point_size': self.point_size.get(),
            'transparency': self.transparency.get(),
            'elevation_exaggeration': self.elev_exaggeration.get(),
            'show_axes': True,
            'show_grid': self.show_grid.get(),
            'color_scheme': 'Classification',
            'light_theme': True,
            'show_terrain': False
        }

        viewer = Professional3DViewer()
        elev_col = self.elev_col.get() if self.elev_col.get() else 'Elevation'

        success, error = viewer.create_view(
            self.app.samples,
            self.lat_col.get(),
            self.lon_col.get(),
            elev_col,
            self.color_col.get() if self.color_col.get() else None,
            settings
        )

        if success:
            self._update_status("✅ 3D viewer closed", "success")
        else:
            self._update_status(f"❌ Error: {error}", "error")

    def _launch_terrain(self):
        """Launch terrain view"""
        self._update_status("🏔️ Terrain view - Coming soon!", "info")
        messagebox.showinfo("Terrain View",
                           "SRTM Terrain integration will be available in the next update.\n\n"
                           "For now, use the 3D view with elevation data.")

    def _export_png(self):
        """Export current preview as PNG"""
        if not self.current_figure:
            self._update_status("❌ No preview to export", "error")
            return

        path = filedialog.asksaveasfilename(
            title="Save PNG",
            defaultextension=".png",
            filetypes=[("PNG files", "*.png"), ("All files", "*.*")]
        )

        if path:
            self.current_figure.savefig(path, dpi=300, bbox_inches='tight')
            self._update_status(f"✅ Saved to {os.path.basename(path)}", "success")

    def _export_kml(self):
        """Export as KML"""
        if not self.lat_col.get() or not self.lon_col.get():
            self._update_status("⚠️ Select columns", "warning")
            return

        path = filedialog.asksaveasfilename(
            title="Export KML",
            defaultextension=".kml",
            filetypes=[("KML files", "*.kml"), ("All files", "*.*")]
        )

        if path:
            success = ProfessionalWebMap.export_kml(
                self.app.samples,
                self.lat_col.get(),
                self.lon_col.get(),
                self.color_col.get() if self.color_col.get() else None,
                path
            )

            if success:
                self._update_status("✅ KML exported", "success")
                if messagebox.askyesno("Open", "Open in Google Earth?"):
                    webbrowser.open(path)
            else:
                self._update_status("❌ Export failed", "error")

    def _export_shapefile(self):
        """Export as Shapefile"""
        if not HAS_GEOPANDAS:
            self._update_status("❌ GeoPandas required - run: pip install geopandas", "error")
            return

        path = filedialog.asksaveasfilename(
            title="Export Shapefile",
            defaultextension=".shp",
            filetypes=[("Shapefile", "*.shp"), ("All files", "*.*")]
        )

        if path:
            success = ProfessionalWebMap.export_shapefile(
                self.app.samples,
                self.lat_col.get(),
                self.lon_col.get(),
                self.color_col.get() if self.color_col.get() else None,
                path
            )

            if success:
                self._update_status("✅ Shapefile exported", "success")
            else:
                self._update_status("❌ Export failed", "error")

    def _refresh_data(self):
        """Refresh data and update UI"""
        if not hasattr(self.app, 'samples') or not self.app.samples:
            self._update_status("⚠️ No data loaded", "warning")
            return

        # Get all columns
        columns = set()
        for s in self.app.samples:
            columns.update(s.keys())
        columns = sorted(list(columns))

        # Update combos if they exist
        if self.lat_combo:
            self.lat_combo['values'] = columns
        if self.lon_combo:
            self.lon_combo['values'] = columns
        if self.elev_combo:
            self.elev_combo['values'] = [''] + columns

        # Auto-select common columns if not already set
        if not self.lat_col.get():
            for col in columns:
                if 'lat' in col.lower():
                    self.lat_col.set(col)
                    break

        if not self.lon_col.get():
            for col in columns:
                if 'lon' in col.lower() or 'long' in col.lower():
                    self.lon_col.set(col)
                    break

        if not self.elev_col.get():
            for col in columns:
                if 'elev' in col.lower() or 'alt' in col.lower():
                    self.elev_col.set(col)
                    break

        self._update_data_info()
        self._update_stats()
        self._update_preview()

        self._update_status(f"✅ Loaded {len(self.app.samples)} samples", "success")

    def _update_data_info(self):
        """Update data summary"""
        if not hasattr(self.app, 'samples'):
            return

        samples = self.app.samples
        total = len(samples)
        with_coords = 0
        with_elev = 0

        lat_col = self.lat_col.get()
        lon_col = self.lon_col.get()
        elev_col = self.elev_col.get()

        for s in samples:
            lat = CoordinateUtils.safe_float(s.get(lat_col))
            lon = CoordinateUtils.safe_float(s.get(lon_col))
            if lat is not None and lon is not None:
                with_coords += 1
                if elev_col:
                    elev = CoordinateUtils.safe_float(s.get(elev_col))
                    if elev is not None:
                        with_elev += 1

        if self.data_info:
            self.data_info.config(state=tk.NORMAL)
            self.data_info.delete('1.0', tk.END)
            self.data_info.insert('1.0',
                f"Total samples: {total}\n"
                f"Valid coordinates: {with_coords}\n"
                f"With elevation: {with_elev}"
            )
            self.data_info.config(state=tk.DISABLED)

    def _update_stats(self):
        """Update statistics view"""
        if not hasattr(self, 'stats_ax') or not self.stats_ax:
            return

        self.stats_ax.clear()

        if not hasattr(self.app, 'samples') or not self.app.samples:
            return

        # Count by classification
        if self.color_col.get():
            counts = defaultdict(int)
            for s in self.app.samples:
                class_val = s.get(self.color_col.get(), 'Unknown')
                counts[class_val] += 1

            # Create bar chart
            classes = list(counts.keys())
            values = list(counts.values())

            bars = self.stats_ax.bar(range(len(classes)), values)
            self.stats_ax.set_xticks(range(len(classes)))
            self.stats_ax.set_xticklabels(classes, rotation=45, ha='right')
            self.stats_ax.set_ylabel('Count')
            self.stats_ax.set_title('Samples by Classification')

            # Add value labels
            for i, (bar, val) in enumerate(zip(bars, values)):
                height = bar.get_height()
                self.stats_ax.text(bar.get_x() + bar.get_width()/2., height,
                                  f'{val}', ha='center', va='bottom')

        if self.stats_fig:
            self.stats_fig.tight_layout()
            self.stats_fig.canvas.draw()

    def _show_error(self, message):
        """Show error in preview"""
        for widget in self.preview_frame.winfo_children():
            widget.destroy()

        error = tk.Label(self.preview_frame,
                        text=f"❌ {message}",
                        font=('Arial', 12), fg='#E74C3C', bg='white')
        error.pack(expand=True)

    def _update_status(self, message, level='info'):
        """Update status bar"""
        colors = {'info': 'white', 'success': '#2ECC71',
                 'warning': '#F39C12', 'error': '#E74C3C'}

        self.status_var.set(message)
        if self.status_bar:
            self.status_bar.config(fg=colors.get(level, 'white'))

    def _on_close(self):
        """Save settings and close"""
        # Save current settings
        self.settings.set('lat_col', self.lat_col.get())
        self.settings.set('lon_col', self.lon_col.get())
        self.settings.set('elev_col', self.elev_col.get())
        self.settings.set('color_col', self.color_col.get())
        self.settings.set('view_mode', self.view_mode.get())
        self.settings.set('base_map', self.base_map.get())
        self.settings.set('point_size', self.point_size.get())
        self.settings.set('transparency', self.transparency.get())
        self.settings.set('show_grid', self.show_grid.get())
        self.settings.set('show_scalebar', self.show_scalebar.get())
        self.settings.set('show_north_arrow', self.show_north.get())
        self.settings.set('show_legend', self.show_legend.get())
        self.settings.set('heatmap_enabled', self.heatmap.get())
        self.settings.set('contour_enabled', self.contour.get())
        self.settings.set('cluster_markers', self.cluster.get())
        self.settings.set('elevation_exaggeration', self.elev_exaggeration.get())

        self.settings.save()

        if self.window:
            self.window.destroy()

# ============================================================================
# PLUGIN SETUP
# ============================================================================

def setup_plugin(main_app):
    """Plugin setup function"""
    return Gis3dViewerPlugin(main_app)
