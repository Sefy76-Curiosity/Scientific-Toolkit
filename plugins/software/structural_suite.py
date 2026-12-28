"""
Structural Suite v1.1 - Merged enhanced version
Stereonets · Rose Diagrams · Contouring · Fold Analysis
WITH improved great circles, data list, and modular structure

Author: Sefy Levy & DeepSeek
"""

PLUGIN_INFO = {
    "category": "software",
    "field": "Structural Geology",
    "id": "structural_suite",
    "name": "Structural Suite",
    "description": "Stereonets · Rose Diagrams · Contouring — Complete structural toolkit",
    "icon": "🧭",
    "version": "1.1.0",
    "requires": ["numpy", "scipy", "matplotlib", "pandas"],
    "author": "Sefy Levy & DeepSeek"
}

import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import numpy as np
import pandas as pd
from datetime import datetime
import json
import traceback
from pathlib import Path
import math

try:
    import matplotlib
    matplotlib.use('TkAgg')
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
    from matplotlib.patches import Circle, Polygon
    from matplotlib.collections import LineCollection
    import matplotlib.cm as cm
    HAS_MATPLOTLIB = True
except ImportError:
    HAS_MATPLOTLIB = False

try:
    import numpy as np
    from scipy import stats, optimize
    from scipy.spatial import KDTree
    from scipy.ndimage import gaussian_filter
    HAS_SCIPY = True
except ImportError:
    HAS_SCIPY = False


class StructMath:
    """Pure orientation maths (no window). Conventions: strike by the right-hand rule (the plane dips to the
    right of the strike direction, dip direction = strike + 90); lines as trend (degrees clockwise from north)
    and plunge (degrees below horizontal, positive down). Unit vectors are (North, East, Down)."""

    @staticmethod
    def vec(trend, plunge):
        t, p = np.radians(trend), np.radians(plunge)
        return np.array([np.cos(p) * np.cos(t), np.cos(p) * np.sin(t), np.sin(p)])

    @staticmethod
    def to_line(v, lower=True):
        """(trend, plunge) of a vector; with lower=True the axis is turned into the lower hemisphere."""
        v = np.asarray(v, float)
        v = v / np.linalg.norm(v)
        if lower and v[2] < 0:
            v = -v
        return float(np.degrees(np.arctan2(v[1], v[0])) % 360.0), float(np.degrees(np.arcsin(np.clip(v[2], -1, 1))))

    @staticmethod
    def dip_direction(strike):
        return (strike + 90.0) % 360.0

    @staticmethod
    def pole_of_plane(strike, dip):
        """Trend and plunge of the pole (normal, lower hemisphere): trend = dip direction + 180 = strike - 90."""
        return (strike - 90.0) % 360.0, 90.0 - dip

    @staticmethod
    def great_circle(strike, dip, n=91):
        """Points (N, E, Down) along the lower-hemisphere half of the plane, from one end of the strike line to the other."""
        st, dp = np.radians(strike), np.radians(dip)
        s = np.array([np.cos(st), np.sin(st), 0.0])
        d = np.array([np.cos(dp) * np.cos(st + np.pi / 2), np.cos(dp) * np.sin(st + np.pi / 2), np.sin(dp)])
        phi = np.linspace(0, np.pi, n)
        return np.outer(np.cos(phi), s) + np.outer(np.sin(phi), d)

    @staticmethod
    def fisher(vectors, p=0.05):
        """Fisher (1953) statistics for unit vectors: resultant R, mean direction, k = (N-1)/(N-R) and the
        confidence cone alpha = arccos(1 - (N-R)/R * ((1/p)^(1/(N-1)) - 1)) (Tauxe, Essentials of Paleomagnetism, Eqs 11.14-11.17)."""
        V = np.asarray(vectors, float)
        N = len(V)
        if N < 2:
            raise ValueError("Fisher statistics need at least 2 vectors")
        S = V.sum(axis=0)
        R = float(np.linalg.norm(S))
        if R < 1e-12:
            raise ValueError("The vectors cancel (R = 0): no mean direction")
        k = (N - 1) / (N - R) if N - R > 1e-12 else float("inf")
        arg = 1.0 - (N - R) / R * ((1.0 / p) ** (1.0 / (N - 1)) - 1.0)
        return {"N": N, "R": R, "mean": S / R, "k": k, "alpha": float(np.degrees(np.arccos(np.clip(arg, -1.0, 1.0))))}

    @staticmethod
    def orientation_tensor(vectors):
        """Normalised orientation tensor T = (1/N) sum v v^T; eigenvalues S1>=S2>=S3 (sum 1) and eigenvectors V1,V2,V3 (columns)."""
        V = np.asarray(vectors, float)
        V = V / np.linalg.norm(V, axis=1)[:, None]
        T = V.T @ V / len(V)
        w, vec = np.linalg.eigh(T)
        o = np.argsort(w)[::-1]
        return w[o], vec[:, o]

    @staticmethod
    def woodcock(S):
        """Woodcock shape K = ln(S1/S2)/ln(S2/S3) and strength C = ln(S1/S3); None where undefined."""
        S1, S2, S3 = [float(x) for x in S]
        if S3 <= 1e-15 or S2 <= 0:
            return None, None
        C = math.log(S1 / S3)
        a, b = math.log(S1 / S2), math.log(S2 / S3)
        if b <= 1e-15:
            return (float("inf") if a > 1e-15 else None), C
        return a / b, C

    @staticmethod
    def angle_between(v1, v2):
        """Angle between two axes (acute, 0 to 90 degrees)."""
        return float(np.degrees(np.arccos(np.clip(abs(float(np.dot(v1, v2))), 0.0, 1.0))))

    @staticmethod
    def apparent_dip(strike, dip, direction):
        """Signed apparent dip along a horizontal direction (positive = the plane descends that way, negative = rises).
        Same as tan(a) = tan(dip) sin(direction - strike)."""
        n = StructMath.vec(*StructMath.pole_of_plane(strike, dip))
        t = np.radians(direction)
        return float(np.degrees(np.arctan2(-(n[0] * np.cos(t) + n[1] * np.sin(t)), n[2])))

    @staticmethod
    def rose_counts(azimuths, bin_size, axial=False):
        """Counts per bin [0, b), [b, 2b), ... for azimuths in degrees. Axial data (lines with no sense, such as strikes)
        are entered twice, at az and az + 180."""
        if bin_size <= 0 or abs(360.0 / bin_size - round(360.0 / bin_size)) > 1e-9:
            raise ValueError("The bin size must divide 360")
        a = np.mod(np.asarray(azimuths, float), 360.0)
        if axial:
            a = np.concatenate([a, np.mod(a + 180.0, 360.0)])
        n = int(round(360.0 / bin_size))
        idx = np.minimum(np.floor(a / bin_size).astype(int), n - 1)
        return np.bincount(idx, minlength=n)


class StructuralSuitePlugin:
    """
    STRUCTURAL SUITE - Complete structural geology toolkit
    Stereonets · Rose Diagrams · Contouring · Fold Analysis
    """

    # ============================================================================
    # CORE STEREOGRAPHIC PROJECTIONS (static methods, reusable)
    # ============================================================================
    @staticmethod
    def equal_area(plunge, trend):
        """Schmidt net (equal area, Lambert azimuthal) of a lower-hemisphere line: the vertical line (plunge 90)
        is at the centre and a horizontal line (plunge 0) on the primitive circle, r = sqrt(2) sin(c/2) with
        c = 90 - plunge the angle from the vertical. North is up (+y), east right (+x)."""
        c = np.radians(90.0 - np.asarray(plunge, float))
        trend_rad = np.radians(trend)
        r = np.sqrt(2) * np.sin(c / 2)
        return r * np.sin(trend_rad), r * np.cos(trend_rad)

    @staticmethod
    def equal_angle(plunge, trend):
        """Wulff net (equal angle, stereographic): r = tan(c/2), c = 90 - plunge."""
        c = np.radians(90.0 - np.asarray(plunge, float))
        trend_rad = np.radians(trend)
        r = np.tan(c / 2)
        return r * np.sin(trend_rad), r * np.cos(trend_rad)

    def _project(self, trend, plunge):
        """Project a point based on selected projection"""
        if self.projection_var.get() == "equal_area":
            return self.equal_area(plunge, trend)
        else:
            return self.equal_angle(plunge, trend)

    # ============================================================================
    # STEREOGRAPHIC PLOTTING HELPERS (based on structural_geology.py)
    # ============================================================================
    def _draw_net(self, ax):
        """Draw stereonet base with grid (20° intervals for clean look)"""
        ax.clear()
        # Primitive circle
        circle = Circle((0, 0), 1, fill=False, edgecolor='black', linewidth=1.5)
        ax.add_patch(circle)

        if self.show_grid_var.get():
            # Great circles: planes striking north-south, dipping 20, 40, 60, 80 degrees east and west
            for dip in range(20, 90, 20):
                for strike in (0, 180):
                    pts = StructMath.great_circle(strike, dip, 91)
                    xs, ys = self._project(np.degrees(np.arctan2(pts[:, 1], pts[:, 0])),
                                           np.degrees(np.arcsin(np.clip(pts[:, 2], -1, 1))))
                    ax.plot(xs, ys, 'gray', linewidth=0.3, alpha=0.5)

            # Draw small circles (every 20° plunge)
            for plunge in range(20, 90, 20):
                x_small, y_small = [], []
                for trend in np.linspace(0, 360, 181):
                    x, y = self._project(trend, plunge)
                    if not np.isnan(x) and not np.isnan(y):
                        x_small.append(x)
                        y_small.append(y)
                ax.plot(x_small, y_small, 'gray', linewidth=0.3, alpha=0.5)

            # Cardinal directions
            ax.text(1.08, 0, 'E', ha='left', va='center', fontsize=7)
            ax.text(-1.08, 0, 'W', ha='right', va='center', fontsize=7)
            ax.text(0, 1.08, 'N', ha='center', va='bottom', fontsize=7)
            ax.text(0, -1.08, 'S', ha='center', va='top', fontsize=7)

        ax.set_xlim(-1.15, 1.15)
        ax.set_ylim(-1.15, 1.15)
        ax.set_aspect('equal')
        ax.axis('off')

        proj_name = "Schmidt" if self.projection_var.get() == "equal_area" else "Wulff"
        ax.set_title(f'{proj_name} Net', fontsize=9)

    def _plot_great_circle(self, ax, strike, dip, **kwargs):
        """Plot a plane as its lower-hemisphere great circle (exact: points of the plane itself)"""
        pts = StructMath.great_circle(strike, dip, 91)
        xs, ys = self._project(np.degrees(np.arctan2(pts[:, 1], pts[:, 0])) % 360,
                               np.degrees(np.arcsin(np.clip(pts[:, 2], -1, 1))))
        ax.plot(xs, ys, **kwargs)

    def _plot_pole(self, ax, strike, dip, **kwargs):
        """Plot pole to a plane"""
        trend, plunge = StructMath.pole_of_plane(strike, dip)
        x, y = self._project(trend, plunge)
        ax.scatter([x], [y], **kwargs)

    def _plot_line(self, ax, trend, plunge, **kwargs):
        """Plot a linear feature"""
        x, y = self._project(trend, plunge)
        ax.scatter([x], [y], **kwargs)

    # ============================================================================
    # CONTOURING (from structural_suite)
    # ============================================================================
    def _calculate_density(self, points, grid_size=40):
        """Calculate point density on stereonet"""
        if not points:
            return None, None, None
        x = np.linspace(-1, 1, grid_size)
        y = np.linspace(-1, 1, grid_size)
        X, Y = np.meshgrid(x, y)
        density = np.zeros_like(X)
        for px, py in points:
            if px**2 + py**2 <= 1:
                dist = np.sqrt((X - px)**2 + (Y - py)**2)
                weight = 1 / (dist + 0.1)
                density += weight
        mask = X**2 + Y**2 > 1
        density[mask] = np.nan
        if not np.all(np.isnan(density)):
            density = density / np.nanmax(density)
        return X, Y, density

    def _plot_contours(self, ax):
        """Plot density contours"""
        points = []
        for pole in self.poles:
            x, y = self._project(pole['trend'], pole['plunge'])
            points.append((x, y))
        for line in self.lines:
            x, y = self._project(line['trend'], line['plunge'])
            points.append((x, y))
        if len(points) < 5:
            return
        X, Y, density = self._calculate_density(points, grid_size=40)
        if X is not None:
            levels = self.contour_levels_var.get()
            ax.contour(X, Y, density, levels=levels, cmap='hot', alpha=0.6, linewidths=0.8)

    # ============================================================================
    # FOLD ANALYSIS (from structural_suite)
    # ============================================================================
    def _analyze_fold(self):
        """Fold axis (pi-axis) from poles to bedding: the pole to the best-fit plane of the poles, i.e. the eigenvector
        of the smallest eigenvalue of the orientation tensor of the poles. The second value is the mean angle
        between the poles and that axis (90 degrees for poles on a perfect girdle)."""
        if len(self.poles) < 3:
            return None, None
        vectors = np.array([StructMath.vec(p['trend'], p['plunge']) for p in self.poles])
        S, V = StructMath.orientation_tensor(vectors)
        axis = V[:, 2]
        fold_trend, fold_plunge = StructMath.to_line(axis)
        angles = np.degrees(np.arccos(np.clip(np.abs(vectors @ axis), 0.0, 1.0)))
        return (fold_trend, fold_plunge), float(np.mean(angles))

    # ============================================================================
    # ROSE DIAGRAM (enhanced with options from structural_suite + modular)
    # ============================================================================
    def _plot_rose(self, ax):
        """Plot rose diagram from directional data"""
        ax.clear()
        azimuths = []
        for line in self.lines:
            azimuths.append(line['trend'])
        for pole in self.poles:
            azimuths.append(pole['trend'])
        if not azimuths:
            ax.text(0.5, 0.5, "No data", ha='center', va='center', fontsize=9)
            return
        bin_size = self.rose_bin_size_var.get()
        axial = self.rose_axial_var.get()
        try:
            counts = StructMath.rose_counts(azimuths, bin_size, axial).astype(float)
        except ValueError:
            ax.text(0.5, 0.5, "Bin size must divide 360", ha='center', va='center', fontsize=9)
            return
        edges = np.radians(np.arange(0, 360 + bin_size, bin_size))[:len(counts) + 1]
        if self.rose_normalize_var.get() and counts.max() > 0:
            counts = counts / counts.max()
        ax.set_theta_zero_location('N')
        ax.set_theta_direction(-1)
        theta = edges[:-1] + (edges[1] - edges[0]) / 2
        width = edges[1] - edges[0]
        ax.bar(theta, counts, width=width, bottom=0.0,
               color=self.rose_color_var.get(), alpha=0.7,
               edgecolor='black', linewidth=0.3)
        ax.set_ylim(0, counts.max() * 1.1)
        ax.set_title(f'Rose (n={len(azimuths)}{", axial" if axial else ""})', fontsize=9)
        ax.grid(True, alpha=0.2)

    # ============================================================================
    # DATA MANAGEMENT
    # ============================================================================
    def __init__(self, main_app):
        self.app = main_app
        self.window = None
        self.samples = []
        self.planes = []      # list of dicts with 'sample_id', 'strike', 'dip', 'type'
        self.lines = []       # list of dicts with 'sample_id', 'trend', 'plunge', 'type'
        self.poles = []       # auto-calculated
        self.fold_measurements = []  # for fold analysis
        self.fold_axis = None
        self.cone_angle = None
        self.density_grid = None
        self.contour_levels = None

        # UI Variables
        self.projection_var = tk.StringVar(value="equal_area")
        self.strike_var = tk.DoubleVar(value=0)
        self.dip_var = tk.DoubleVar(value=45)
        self.trend_var = tk.DoubleVar(value=0)
        self.plunge_var = tk.DoubleVar(value=30)
        self.show_grid_var = tk.BooleanVar(value=True)
        self.point_size_var = tk.IntVar(value=15)
        self.contour_var = tk.BooleanVar(value=False)
        self.contour_levels_var = tk.IntVar(value=6)
        self.rose_bin_size_var = tk.IntVar(value=10)
        self.rose_normalize_var = tk.BooleanVar(value=True)
        self.rose_axial_var = tk.BooleanVar(value=False)
        self.rose_color_var = tk.StringVar(value="steelblue")
        self.fold_search_radius_var = tk.DoubleVar(value=30)

        self._check_dependencies()

    def _check_dependencies(self):
        missing = []
        if not HAS_MATPLOTLIB: missing.append("matplotlib")
        if not HAS_SCIPY: missing.append("scipy")
        self.dependencies_met = len(missing) == 0
        self.missing_deps = missing

    def _safe_float(self, value):
        if value is None or value == '':
            return None
        try:
            return float(value)
        except (ValueError, TypeError):
            return None

    def _load_from_main_app(self):
        """Load structural data from main app samples"""
        if not hasattr(self.app, 'samples') or not self.app.samples:
            return False
        self.samples = self.app.samples
        self.planes = []
        self.lines = []
        self.fold_measurements = []
        strike_patterns = ['strike', 'Strike', 'azimuth', 'Azimuth']
        dip_patterns = ['dip', 'Dip', 'inclination', 'Inclination']
        trend_patterns = ['trend', 'Trend', 'direction', 'Direction']
        plunge_patterns = ['plunge', 'Plunge', 'plunge_angle', 'Plunge_angle']
        type_patterns = ['type', 'Type', 'structure', 'Structure']
        for idx, sample in enumerate(self.samples):
            if not isinstance(sample, dict):
                continue
            sample_id = sample.get('Sample_ID', f'SAMPLE_{idx:04d}')
            struct_type = None
            for pattern in type_patterns:
                if pattern in sample:
                    val = str(sample.get(pattern, '')).lower()
                    if 'plane' in val or 'bedding' in val or 'foliation' in val:
                        struct_type = 'plane'
                    elif 'line' in val or 'fold' in val or 'lineation' in val:
                        struct_type = 'line'
                    break
            strike = None
            dip = None
            for pattern in strike_patterns:
                if pattern in sample:
                    val = self._safe_float(sample[pattern])
                    if val is not None:
                        strike = val
                        break
            for pattern in dip_patterns:
                if pattern in sample:
                    val = self._safe_float(sample[pattern])
                    if val is not None:
                        dip = val
                        break
            if strike is not None and dip is not None:
                plane = {'sample_id': sample_id, 'strike': strike, 'dip': dip, 'type': struct_type or 'plane'}
                self.planes.append(plane)
                if 'fold' in str(sample.get('Notes', '')).lower():
                    self.fold_measurements.append((strike, dip))
                continue
            trend = None
            plunge = None
            for pattern in trend_patterns:
                if pattern in sample:
                    val = self._safe_float(sample[pattern])
                    if val is not None:
                        trend = val
                        break
            for pattern in plunge_patterns:
                if pattern in sample:
                    val = self._safe_float(sample[pattern])
                    if val is not None:
                        plunge = val
                        break
            if trend is not None and plunge is not None:
                self.lines.append({'sample_id': sample_id, 'trend': trend, 'plunge': plunge, 'type': struct_type or 'line'})
        self._update_poles()
        self._update_ui_counts()
        return True

    def _update_poles(self):
        self.poles = []
        for plane in self.planes:
            trend, plunge = StructMath.pole_of_plane(plane['strike'], plane['dip'])
            self.poles.append({'sample_id': plane['sample_id'], 'trend': trend, 'plunge': plunge, 'source_plane': plane})

    def _update_ui_counts(self):
        if hasattr(self, 'plane_count_label'):
            self.plane_count_label.config(text=f"P: {len(self.planes)} | L: {len(self.lines)} | Po: {len(self.poles)}")
        if hasattr(self, 'data_listbox'):
            self._refresh_listbox()

    def _refresh_listbox(self):
        """Update the data listbox with current planes and lines"""
        if not hasattr(self, 'data_listbox'):
            return
        self.data_listbox.delete(0, tk.END)
        for p in self.planes:
            self.data_listbox.insert(tk.END, f"Plane: {p['strike']:.0f}/{p['dip']:.0f}  [{p.get('sample_id','')}]")
        for l in self.lines:
            self.data_listbox.insert(tk.END, f"Line: {l['plunge']:.0f}→{l['trend']:.0f}  [{l.get('sample_id','')}]")

    # ============================================================================
    # ACTIONS
    # ============================================================================
    def _add_plane_from_entry(self):
        strike = self.strike_var.get()
        dip = self.dip_var.get()
        if 0 <= strike <= 360 and 0 <= dip <= 90:
            self.planes.append({'sample_id': f"M{len(self.planes)+1}", 'strike': strike, 'dip': dip, 'type': 'plane'})
            self._update_poles()
            self._update_ui_counts()
            self._update_stereonet()
            self.status_var.set(f"✅ Added: {strike:.0f}/{dip:.0f}")
        else:
            messagebox.showwarning("Invalid", "Strike:0-360, Dip:0-90")

    def _add_line_from_entry(self):
        trend = self.trend_var.get()
        plunge = self.plunge_var.get()
        if 0 <= trend <= 360 and 0 <= plunge <= 90:
            self.lines.append({'sample_id': f"M{len(self.lines)+1}", 'trend': trend, 'plunge': plunge, 'type': 'line'})
            self._update_ui_counts()
            self._update_stereonet()
            self.status_var.set(f"✅ Added: {trend:.0f}→{plunge:.0f}°")
        else:
            messagebox.showwarning("Invalid", "Trend:0-360, Plunge:0-90")

    def _delete_selected(self):
        """Delete selected item from listbox"""
        if not hasattr(self, 'data_listbox'):
            return
        selection = self.data_listbox.curselection()
        if not selection:
            return
        idx = selection[0]
        if idx < len(self.planes):
            del self.planes[idx]
        else:
            del self.lines[idx - len(self.planes)]
        self._update_poles()
        self._update_ui_counts()
        self._update_stereonet()
        self._update_rose()
        self.status_var.set("🗑️ Deleted item")

    def _clear_all(self):
        self.planes = []
        self.lines = []
        self.poles = []
        self.fold_axis = None
        self._update_ui_counts()
        self._update_stereonet()
        self._update_rose()
        self.status_var.set("🧹 Cleared")

    def _run_fold_analysis(self):
        self.progress.start()
        self.status_var.set("Analyzing fold...")
        axis, cone = self._analyze_fold()
        if axis:
            self.fold_axis = axis
            self.cone_angle = cone
            trend, plunge = axis
            msg = f"Fold Axis: {trend:.0f}° → {plunge:.0f}°\nMean pole-to-axis angle: {cone:.0f}° (90° = perfect girdle)"
            messagebox.showinfo("Fold Analysis", msg)
            self.status_var.set(f"✅ Fold axis: {trend:.0f}°→{plunge:.0f}°")
            self._update_stereonet()
        else:
            messagebox.showwarning("Fold Analysis", "Insufficient data")
            self.status_var.set("❌ Fold analysis failed")
        self.progress.stop()

    def _export_results(self):
        records = []
        timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        for plane in self.planes:
            records.append({
                'Sample_ID': plane.get('sample_id', 'Unknown'),
                'Structure_Type': 'Plane',
                'Strike': f"{plane['strike']:.1f}",
                'Dip': f"{plane['dip']:.1f}",
                'Dip_Direction': f"{(plane['strike']+90)%360:.1f}",
                'Structural_Timestamp': timestamp
            })
        for line in self.lines:
            records.append({
                'Sample_ID': line.get('sample_id', 'Unknown'),
                'Structure_Type': 'Line',
                'Trend': f"{line['trend']:.1f}",
                'Plunge': f"{line['plunge']:.1f}",
                'Structural_Timestamp': timestamp
            })
        if self.fold_axis:
            trend, plunge = self.fold_axis
            records.append({
                'Sample_ID': 'FOLD_AXIS',
                'Structure_Type': 'Fold Axis',
                'Trend': f"{trend:.1f}",
                'Plunge': f"{plunge:.1f}",
                'Cone_Angle': f"{self.cone_angle:.1f}" if self.cone_angle else '',
                'Structural_Timestamp': timestamp
            })
        if records:
            self.app.import_data_from_plugin(records)
            self.status_var.set(f"✅ Exported {len(records)} measurements")

    def _update_stereonet(self):
        self.stereo_ax.clear()
        self._draw_net(self.stereo_ax)
        if self.contour_var.get():
            self._plot_contours(self.stereo_ax)
        max_planes = min(10, len(self.planes))
        for i in range(max_planes):
            plane = self.planes[i]
            color = plt.cm.tab10(i % 10)
            self._plot_great_circle(self.stereo_ax, plane['strike'], plane['dip'],
                                   color=color, linewidth=1, alpha=0.6)
        if self.poles:
            pole_x, pole_y = [], []
            for pole in self.poles:
                x, y = self._project(pole['trend'], pole['plunge'])
                pole_x.append(x); pole_y.append(y)
            self.stereo_ax.scatter(pole_x, pole_y, c='blue', s=self.point_size_var.get(),
                                  alpha=0.6, edgecolor='black', linewidth=0.3)
        if self.lines:
            line_x, line_y = [], []
            for line in self.lines:
                x, y = self._project(line['trend'], line['plunge'])
                line_x.append(x); line_y.append(y)
            self.stereo_ax.scatter(line_x, line_y, c='red', s=self.point_size_var.get(),
                                  marker='^', alpha=0.6, edgecolor='black', linewidth=0.3)
        if self.fold_axis:
            trend, plunge = self.fold_axis
            x, y = self._project(trend, plunge)
            self.stereo_ax.scatter([x], [y], c='green', s=60, marker='*',
                                  edgecolor='black', linewidth=0.5)
        self.stereo_canvas.draw()

    def _update_rose(self):
        self._plot_rose(self.rose_ax)
        self.rose_canvas.draw()

    # ============================================================================
    # UI CONSTRUCTION
    # ============================================================================
    def open_window(self):
        if self.window and self.window.winfo_exists():
            self.window.lift()
            self._load_from_main_app()
            self._update_stereonet()
            self._update_rose()
            return
        if not self.dependencies_met:
            messagebox.showerror("Missing Dependencies", f"Please install: {', '.join(self.missing_deps)}")
            return
        self.window = tk.Toplevel(self.app.root)
        self.window.title("🧭 Structural Suite v1.1")
        self.window.geometry("950x700")  # Slightly taller for listbox
        self._create_interface()
        if self._load_from_main_app():
            self.status_var.set("✅ Loaded structural data")
        else:
            self.status_var.set("ℹ️ No data - add manually")
        self._update_stereonet()
        self._update_rose()
        self.window.transient(self.app.root)
        self.window.lift()
        self.window.focus_force()

    def _create_interface(self):
        # Header
        header = tk.Frame(self.window, bg="#16a085", height=32)
        header.pack(fill=tk.X)
        header.pack_propagate(False)
        tk.Label(header, text="🧭", font=("Arial", 14), bg="#16a085", fg="white").pack(side=tk.LEFT, padx=5)
        tk.Label(header, text="Structural Suite", font=("Arial", 11, "bold"), bg="#16a085", fg="white").pack(side=tk.LEFT, padx=2)
        tk.Label(header, text="v1.1", font=("Arial", 7), bg="#16a085", fg="#f1c40f").pack(side=tk.LEFT, padx=3)
        self.compact_status = tk.Label(header, text="●", font=("Arial", 10), bg="#16a085", fg="#2ecc71")
        self.compact_status.pack(side=tk.RIGHT, padx=5)

        # Notebook
        self.notebook = ttk.Notebook(self.window)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=3, pady=3)

        self._create_stereonet_tab()
        self._create_rose_tab()

        # Status bar
        status = tk.Frame(self.window, bg="#34495e", height=20)
        status.pack(fill=tk.X, side=tk.BOTTOM)
        status.pack_propagate(False)
        self.status_var = tk.StringVar(value="Ready")
        tk.Label(status, textvariable=self.status_var, font=("Arial", 7), bg="#34495e", fg="white").pack(side=tk.LEFT, padx=5)
        tk.Button(status, text="📤 Export", command=self._export_results,
                 bg="#27ae60", fg="white", font=("Arial", 6), height=1, width=8).pack(side=tk.RIGHT, padx=2)
        self.progress = ttk.Progressbar(status, mode='indeterminate', length=80)
        self.progress.pack(side=tk.RIGHT, padx=2)

    def _create_stereonet_tab(self):
        tab = tk.Frame(self.notebook, bg="white")
        self.notebook.add(tab, text="🧭 Stereonet")

        paned = tk.PanedWindow(tab, orient=tk.HORIZONTAL, sashwidth=2)
        paned.pack(fill=tk.BOTH, expand=True, padx=1, pady=1)

        # Left panel: controls + listbox
        left = tk.Frame(paned, bg="#f5f5f5", width=220)
        paned.add(left, width=220, minsize=200)

        # Right panel: plot
        right = tk.Frame(paned, bg="white", width=400, height=400)
        paned.add(right, width=400, minsize=350)

        # Left controls
        summary = tk.LabelFrame(left, text="📊", padx=3, pady=2, bg="#f5f5f5", font=("Arial", 7))
        summary.pack(fill=tk.X, padx=3, pady=1)
        self.plane_count_label = tk.Label(summary, text="P:0 L:0 Po:0", font=("Arial", 7), bg="#f5f5f5")
        self.plane_count_label.pack()

        proj_frame = tk.LabelFrame(left, text="🌐 Proj", padx=3, pady=2, bg="#f5f5f5", font=("Arial", 7))
        proj_frame.pack(fill=tk.X, padx=3, pady=1)
        tk.Radiobutton(proj_frame, text="Schmidt", variable=self.projection_var,
                      value="equal_area", command=self._update_stereonet,
                      bg="#f5f5f5", font=("Arial", 7)).pack(anchor=tk.W)
        tk.Radiobutton(proj_frame, text="Wulff", variable=self.projection_var,
                      value="equal_angle", command=self._update_stereonet,
                      bg="#f5f5f5", font=("Arial", 7)).pack(anchor=tk.W)

        entry_frame = tk.LabelFrame(left, text="✏️ Add", padx=3, pady=2, bg="#f5f5f5", font=("Arial", 7))
        entry_frame.pack(fill=tk.X, padx=3, pady=1)
        p_frame = tk.Frame(entry_frame, bg="#f5f5f5")
        p_frame.pack(fill=tk.X)
        tk.Label(p_frame, text="P:", font=("Arial", 7, "bold"), bg="#f5f5f5").pack(side=tk.LEFT)
        tk.Spinbox(p_frame, from_=0, to=360, increment=1, textvariable=self.strike_var, width=3, font=("Arial", 7)).pack(side=tk.LEFT, padx=1)
        tk.Spinbox(p_frame, from_=0, to=90, increment=1, textvariable=self.dip_var, width=2, font=("Arial", 7)).pack(side=tk.LEFT, padx=1)
        tk.Button(p_frame, text="+", width=1, command=self._add_plane_from_entry,
                 bg="#3498db", fg="white", font=("Arial", 6)).pack(side=tk.LEFT, padx=1)

        l_frame = tk.Frame(entry_frame, bg="#f5f5f5")
        l_frame.pack(fill=tk.X)
        tk.Label(l_frame, text="L:", font=("Arial", 7, "bold"), bg="#f5f5f5").pack(side=tk.LEFT)
        tk.Spinbox(l_frame, from_=0, to=360, increment=1, textvariable=self.trend_var, width=3, font=("Arial", 7)).pack(side=tk.LEFT, padx=1)
        tk.Spinbox(l_frame, from_=0, to=90, increment=1, textvariable=self.plunge_var, width=2, font=("Arial", 7)).pack(side=tk.LEFT, padx=1)
        tk.Button(l_frame, text="+", width=1, command=self._add_line_from_entry,
                 bg="#e67e22", fg="white", font=("Arial", 6)).pack(side=tk.LEFT, padx=1)

        disp_frame = tk.LabelFrame(left, text="🎨 Display", padx=3, pady=2, bg="#f5f5f5", font=("Arial", 7))
        disp_frame.pack(fill=tk.X, padx=3, pady=1)
        tk.Checkbutton(disp_frame, text="Grid", variable=self.show_grid_var,
                      command=self._update_stereonet, bg="#f5f5f5", font=("Arial", 7)).pack(side=tk.LEFT, padx=1)
        tk.Checkbutton(disp_frame, text="Contour", variable=self.contour_var,
                      command=self._update_stereonet, bg="#f5f5f5", font=("Arial", 7)).pack(side=tk.LEFT, padx=1)
        sz_frame = tk.Frame(disp_frame, bg="#f5f5f5")
        sz_frame.pack(fill=tk.X)
        tk.Label(sz_frame, text="Sz:", bg="#f5f5f5", font=("Arial", 7)).pack(side=tk.LEFT)
        tk.Scale(sz_frame, from_=5, to=30, orient=tk.HORIZONTAL,
                variable=self.point_size_var, command=lambda x: self._update_stereonet(),
                length=50, showvalue=0).pack(side=tk.LEFT)

        anal_frame = tk.Frame(left, bg="#f5f5f5")
        anal_frame.pack(fill=tk.X, padx=3, pady=1)
        tk.Button(anal_frame, text="🔍 Fold", command=self._run_fold_analysis,
                 bg="#9b59b6", fg="white", font=("Arial", 7), width=6).pack(side=tk.LEFT, padx=1)
        tk.Button(anal_frame, text="🗑️ Clear", command=self._clear_all,
                 bg="#e74c3c", fg="white", font=("Arial", 7), width=5).pack(side=tk.RIGHT, padx=1)

        # Data listbox (new)
        list_frame = tk.LabelFrame(left, text="📋 Data", padx=3, pady=2, bg="#f5f5f5", font=("Arial", 7))
        list_frame.pack(fill=tk.BOTH, expand=True, padx=3, pady=1)
        listbox_frame = tk.Frame(list_frame, bg="#f5f5f5")
        listbox_frame.pack(fill=tk.BOTH, expand=True)
        scrollbar = tk.Scrollbar(listbox_frame)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.data_listbox = tk.Listbox(listbox_frame, yscrollcommand=scrollbar.set,
                                       font=("Arial", 7), height=6)
        self.data_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.config(command=self.data_listbox.yview)
        btn_frame = tk.Frame(list_frame, bg="#f5f5f5")
        btn_frame.pack(fill=tk.X, pady=1)
        tk.Button(btn_frame, text="🗑️ Delete Sel", command=self._delete_selected,
                 bg="#e74c3c", fg="white", font=("Arial", 6), width=8).pack(side=tk.LEFT, padx=1)
        tk.Button(btn_frame, text="🧹 Clear All", command=self._clear_all,
                 bg="#7f8c8d", fg="white", font=("Arial", 6), width=8).pack(side=tk.RIGHT, padx=1)

        # Right plot
        self.stereo_fig = plt.Figure(figsize=(4, 4), dpi=90)
        self.stereo_fig.patch.set_facecolor('white')
        self.stereo_ax = self.stereo_fig.add_subplot(111)
        self.stereo_canvas = FigureCanvasTkAgg(self.stereo_fig, right)
        self.stereo_canvas.draw()
        self.stereo_canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)
        toolbar_frame = tk.Frame(right, height=18)
        toolbar_frame.pack(fill=tk.X)
        toolbar = NavigationToolbar2Tk(self.stereo_canvas, toolbar_frame)
        toolbar.update()

    def _create_rose_tab(self):
        tab = tk.Frame(self.notebook, bg="white")
        self.notebook.add(tab, text="🌹 Rose")

        paned = tk.PanedWindow(tab, orient=tk.HORIZONTAL, sashwidth=2)
        paned.pack(fill=tk.BOTH, expand=True, padx=1, pady=1)

        left = tk.Frame(paned, bg="#f5f5f5", width=180)
        paned.add(left, width=180, minsize=160)
        right = tk.Frame(paned, bg="white", width=400, height=400)
        paned.add(right, width=400, minsize=350)

        opt_frame = tk.LabelFrame(left, text="⚙️ Options", padx=3, pady=2, bg="#f5f5f5", font=("Arial", 7))
        opt_frame.pack(fill=tk.X, padx=3, pady=1)

        bin_frame = tk.Frame(opt_frame, bg="#f5f5f5")
        bin_frame.pack(fill=tk.X)
        tk.Label(bin_frame, text="Bin:", bg="#f5f5f5", font=("Arial", 7)).pack(side=tk.LEFT)
        tk.Spinbox(bin_frame, values=(5, 10, 15, 20, 30),
                  textvariable=self.rose_bin_size_var, width=3,
                  command=self._update_rose, font=("Arial", 7)).pack(side=tk.LEFT, padx=2)

        tk.Checkbutton(opt_frame, text="Norm", variable=self.rose_normalize_var,
                      command=self._update_rose, bg="#f5f5f5",
                      font=("Arial", 7)).pack(anchor=tk.W)

        tk.Checkbutton(opt_frame, text="Axial (double)", variable=self.rose_axial_var,
                      command=self._update_rose, bg="#f5f5f5",
                      font=("Arial", 7)).pack(anchor=tk.W)

        color_frame = tk.Frame(opt_frame, bg="#f5f5f5")
        color_frame.pack(fill=tk.X)
        tk.Label(color_frame, text="Color:", bg="#f5f5f5", font=("Arial", 7)).pack(side=tk.LEFT)
        colors = ['steelblue', 'red', 'green', 'purple', 'orange']
        ttk.Combobox(color_frame, textvariable=self.rose_color_var,
                    values=colors, width=6, state='readonly',
                    font=("Arial", 7)).pack(side=tk.LEFT, padx=2)

        tk.Button(opt_frame, text="🔄 Update", command=self._update_rose,
                 bg="#3498db", fg="white", font=("Arial", 7), width=8).pack(pady=2)

        self.rose_fig = plt.Figure(figsize=(4, 4), dpi=90)
        self.rose_fig.patch.set_facecolor('white')
        self.rose_ax = self.rose_fig.add_subplot(111, projection='polar')
        self.rose_canvas = FigureCanvasTkAgg(self.rose_fig, right)
        self.rose_canvas.draw()
        self.rose_canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

        toolbar_frame = tk.Frame(right, height=18)
        toolbar_frame.pack(fill=tk.X)
        toolbar = NavigationToolbar2Tk(self.rose_canvas, toolbar_frame)
        toolbar.update()


def setup_plugin(main_app):
    return StructuralSuitePlugin(main_app)
