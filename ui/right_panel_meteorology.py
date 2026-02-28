"""
Meteorology / Environmental Right Panel
==========================================
P1 operations:
  Summary  : N records, temp range, precipitation sum
  Validate : Temperature plausibility, missing data %, date column
  Quick    : Mean/max/min temp, HDD/CDD, extreme event count
"""

import tkinter as tk
from tkinter import ttk
import numpy as np
import matplotlib
matplotlib.use('TkAgg')
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
import matplotlib.dates as mdates
from datetime import datetime

from .right_panel import FieldPanelBase, OK_ICON, WARN_ICON, ERROR_ICON, INFO_ICON


class MeteorologyPanel(FieldPanelBase):
    PANEL_ID = "meteorology"
    PANEL_NAME = "Meteorology"
    PANEL_ICON = "🌦️"
    DETECT_COLUMNS = ['temperature', 'temp', 'precipitation', 'rainfall',
                      'humidity', 'wind_speed', 'pressure', 'solar', 'dewpoint']
    is_right_panel = True

    def __init__(self, parent, app):
        super().__init__(parent, app)

        # Initialize data storage
        self.temp = []
        self.precip = []
        self.humidity = []
        self.wind_speed = []
        self.wind_dir = []
        self.pressure = []
        self.solar = []
        self.dates = []
        self.figures = []
        self.samples = []

        # Load data and compute
        self.refresh()

    def _extract_data(self):
        """Extract meteorological data from samples."""
        self.temp = []
        self.precip = []
        self.humidity = []
        self.wind_speed = []
        self.wind_dir = []
        self.pressure = []
        self.solar = []
        self.dates = []

        if not self.samples:
            return

        # Find columns
        temp_col = self._find_column(self.samples, 'temperature', 'temp', 't', 't_mean')
        precip_col = self._find_column(self.samples, 'precipitation', 'rainfall', 'rain', 'precip')
        humid_col = self._find_column(self.samples, 'humidity', 'rh', 'relative_humidity')
        wind_speed_col = self._find_column(self.samples, 'wind_speed', 'ws', 'wind')
        wind_dir_col = self._find_column(self.samples, 'wind_direction', 'wd', 'wind_dir')
        pressure_col = self._find_column(self.samples, 'pressure', 'pres', 'air_pressure')
        solar_col = self._find_column(self.samples, 'solar', 'radiation', 'solar_radiation')
        date_col = self._find_column(self.samples, 'date', 'datetime', 'time', 'timestamp')

        for sample in self.samples:
            # Temperature
            if temp_col:
                t = self._tof(sample.get(temp_col))
                if t is not None:
                    self.temp.append(t)

            # Precipitation
            if precip_col:
                p = self._tof(sample.get(precip_col))
                if p is not None:
                    self.precip.append(p)

            # Humidity
            if humid_col:
                h = self._tof(sample.get(humid_col))
                if h is not None:
                    self.humidity.append(h)

            # Wind
            if wind_speed_col:
                ws = self._tof(sample.get(wind_speed_col))
                if ws is not None:
                    self.wind_speed.append(ws)

            if wind_dir_col:
                wd = self._tof(sample.get(wind_dir_col))
                if wd is not None:
                    self.wind_dir.append(wd)

            # Pressure
            if pressure_col:
                pres = self._tof(sample.get(pressure_col))
                if pres is not None:
                    self.pressure.append(pres)

            # Solar radiation
            if solar_col:
                sol = self._tof(sample.get(solar_col))
                if sol is not None:
                    self.solar.append(sol)

            # Date
            if date_col:
                date_val = sample.get(date_col)
                if date_val:
                    try:
                        # Try to parse date
                        if isinstance(date_val, str):
                            for fmt in ['%Y-%m-%d', '%Y/%m/%d', '%d-%m-%Y', '%Y%m%d']:
                                try:
                                    dt = datetime.strptime(date_val, fmt)
                                    self.dates.append(dt)
                                    break
                                except:
                                    pass
                        elif isinstance(date_val, (int, float)):
                            # Assume Excel serial date or timestamp
                            try:
                                dt = datetime.fromordinal(int(date_val))
                                self.dates.append(dt)
                            except:
                                pass
                    except:
                        pass

    def _calculate_degree_days(self, base_temp=18.0):
        """Calculate heating and cooling degree days."""
        if not self.temp:
            return 0, 0

        hdd = sum(max(0, base_temp - t) for t in self.temp)
        cdd = sum(max(0, t - base_temp) for t in self.temp)

        return hdd, cdd

    def _count_extremes(self):
        """Count extreme weather events."""
        if not self.temp:
            return {}, {}

        extremes = {
            'heat_wave': sum(1 for t in self.temp if t > 35),
            'cold_snap': sum(1 for t in self.temp if t < 0),
            'heavy_rain': sum(1 for p in self.precip if p > 25) if self.precip else 0,
            'strong_wind': sum(1 for w in self.wind_speed if w > 20) if self.wind_speed else 0,
        }

        return extremes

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
        rows.append(("N records", str(n)))

        if self.temp:
            rows.append(("Temp range", f"{min(self.temp):.1f}°C - {max(self.temp):.1f}°C"))
            rows.append(("Mean temp", f"{np.mean(self.temp):.1f}°C"))

        if self.precip:
            total_rain = sum(self.precip)
            rows.append(("Total precip", f"{total_rain:.1f} mm"))
            rows.append(("Max daily", f"{max(self.precip):.1f} mm"))

        if self.humidity:
            rows.append(("Mean humidity", f"{np.mean(self.humidity):.0f}%"))

        return rows

    def _calc_validation(self, samples, columns):
        """Data validation."""
        rows = []

        if not samples:
            rows.append((WARN_ICON, "No data"))
            return rows

        # Check for temperature column
        temp_col = self._find_column(samples, 'temperature', 'temp')
        if temp_col:
            rows.append((OK_ICON, f"Temp column: {temp_col}"))

            # Check for plausible temperatures
            if self.temp:
                implausible = sum(1 for t in self.temp if t < -50 or t > 60)
                if implausible == 0:
                    rows.append((OK_ICON, "Temperatures plausible"))
                else:
                    rows.append((WARN_ICON, f"{implausible} implausible temps"))
        else:
            rows.append((WARN_ICON, "No temperature data"))

        # Check for date column
        date_col = self._find_column(samples, 'date', 'datetime', 'time')
        if date_col:
            rows.append((OK_ICON, f"Date column: {date_col}"))

            # Check temporal coverage
            if len(self.dates) > 1:
                days = (max(self.dates) - min(self.dates)).days
                rows.append((INFO_ICON, f"Span: {days} days"))
        else:
            rows.append((INFO_ICON, "No date column"))

        # Check data completeness
        missing = 0
        for s in samples:
            if temp_col and s.get(temp_col) is None:
                missing += 1

        if missing == 0:
            rows.append((OK_ICON, "Complete data"))
        else:
            pct_missing = (missing / len(samples)) * 100
            rows.append((WARN_ICON, f"{pct_missing:.1f}% missing"))

        return rows

    def _calc_quick(self, samples, columns):
        """Quick calculations."""
        rows = []

        if self.temp:
            rows.append(("Max temp", f"{max(self.temp):.1f}°C"))
            rows.append(("Min temp", f"{min(self.temp):.1f}°C"))
            rows.append(("Mean temp", f"{np.mean(self.temp):.1f}°C"))

            # Degree days
            hdd, cdd = self._calculate_degree_days()
            rows.append(("HDD (18°C)", f"{hdd:.0f}"))
            rows.append(("CDD (18°C)", f"{cdd:.0f}"))

        # Extremes
        extremes = self._count_extremes()
        if extremes.get('heat_wave', 0) > 0:
            rows.append(("Hot days >35°C", str(extremes['heat_wave'])))
        if extremes.get('cold_snap', 0) > 0:
            rows.append(("Cold days <0°C", str(extremes['cold_snap'])))
        if extremes.get('heavy_rain', 0) > 0:
            rows.append(("Heavy rain days", str(extremes['heavy_rain'])))
        if extremes.get('strong_wind', 0) > 0:
            rows.append(("Strong wind days", str(extremes['strong_wind'])))

        return rows

    # ----------------------------------------------------------------------
    # Custom UI elements
    # ----------------------------------------------------------------------
    def _add_custom_widgets(self):
        """Add custom widgets after base class sections."""
        self.custom_frame = ttk.Frame(self.frame)
        self.custom_frame.pack(fill=tk.BOTH, expand=True, padx=2, pady=2)

        self._create_time_series()
        self._create_wind_rose()
        self._create_climate_summary()

    def _create_time_series(self):
        """Create time series plot."""
        frame = ttk.LabelFrame(self.custom_frame, text="Time Series", padding=10)
        frame.pack(fill="both", expand=True, padx=5, pady=5)

        fig = Figure(figsize=(5, 4), dpi=100)
        ax = fig.add_subplot(111)

        ax.set_xlabel("Date")
        ax.set_ylabel("Value")
        ax.set_title("Environmental Time Series")
        ax.grid(True, linestyle=':', alpha=0.6)

        has_data = False

        # Plot temperature
        if self.temp:
            x = self.dates if len(self.dates) == len(self.temp) else range(len(self.temp))
            ax.plot(x, self.temp, 'r-', linewidth=1.5, label='Temperature', alpha=0.7)
            has_data = True

        # Plot precipitation on secondary axis if needed
        if self.precip:
            ax2 = ax.twinx()
            x = self.dates if len(self.dates) == len(self.precip) else range(len(self.precip))
            ax2.bar(x, self.precip, alpha=0.3, color='blue', label='Precipitation', width=0.8)
            ax2.set_ylabel('Precipitation (mm)')
            has_data = True

        if not has_data:
            ax.text(0.5, 0.5, "No time series data", ha='center', va='center',
                   transform=ax.transAxes, fontsize=12)

        # Format dates if available
        if self.dates and len(self.dates) > 1:
            ax.xaxis.set_major_formatter(mdates.DateFormatter('%Y-%m-%d'))
            ax.xaxis.set_major_locator(mdates.AutoDateLocator())
            fig.autofmt_xdate()

        ax.legend(loc='upper left')
        fig.tight_layout()
        canvas = FigureCanvasTkAgg(fig, master=frame)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True)
        self.figures.append(fig)

    def _create_wind_rose(self):
        """Create wind rose diagram."""
        frame = ttk.LabelFrame(self.custom_frame, text="Wind Rose", padding=10)
        frame.pack(fill="both", expand=True, padx=5, pady=5)

        fig = Figure(figsize=(5, 4), dpi=100)

        if self.wind_speed and self.wind_dir:
            # Create polar histogram
            ax = fig.add_subplot(111, projection='polar')

            # Convert directions to radians
            directions = np.radians(self.wind_dir)

            # Create wind speed bins
            speed_bins = [0, 2, 5, 10, 15, 20, 30]
            colors = ['#9ecae1', '#6baed6', '#3182bd', '#08519c', '#08306b']

            # Plot histogram
            n_bins = 16
            theta = np.linspace(0, 2*np.pi, n_bins, endpoint=False)
            width = 2*np.pi / n_bins

            for i, (low, high) in enumerate(zip(speed_bins[:-1], speed_bins[1:])):
                mask = (np.array(self.wind_speed) >= low) & (np.array(self.wind_speed) < high)
                if np.any(mask):
                    dirs = np.array(self.wind_dir)[mask]
                    hist, _ = np.histogram(dirs, bins=n_bins, range=(0, 360))
                    ax.bar(theta, hist, width=width, bottom=0 if i==0 else hist_prev,
                          color=colors[i % len(colors)],
                          label=f'{low}-{high} m/s', alpha=0.7)
                    hist_prev = hist if i==0 else hist_prev + hist

            ax.set_theta_zero_location('N')
            ax.set_theta_direction(-1)
            ax.set_title('Wind Rose')
            ax.legend(loc='lower left', bbox_to_anchor=(-0.3, -0.1))
        else:
            ax = fig.add_subplot(111)
            ax.text(0.5, 0.5, "Wind data required", ha='center', va='center',
                   transform=ax.transAxes, fontsize=12)

        canvas = FigureCanvasTkAgg(fig, master=frame)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True)
        self.figures.append(fig)

    def _create_climate_summary(self):
        """Create climate summary statistics."""
        frame = ttk.LabelFrame(self.custom_frame, text="Climate Summary", padding=10)
        frame.pack(fill="x", padx=5, pady=5)

        # Create two columns
        left_col = ttk.Frame(frame)
        left_col.pack(side=tk.LEFT, fill="both", expand=True, padx=5)

        right_col = ttk.Frame(frame)
        right_col.pack(side=tk.RIGHT, fill="both", expand=True, padx=5)

        # Temperature statistics
        if self.temp:
            ttk.Label(left_col, text="Temperature (°C):",
                     font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=2)
            ttk.Label(left_col, text=f"Mean: {np.mean(self.temp):.1f}").pack(anchor="w")
            ttk.Label(left_col, text=f"Max: {max(self.temp):.1f}").pack(anchor="w")
            ttk.Label(left_col, text=f"Min: {min(self.temp):.1f}").pack(anchor="w")
            ttk.Label(left_col, text=f"Std: {np.std(self.temp):.1f}").pack(anchor="w")

        # Precipitation statistics
        if self.precip:
            ttk.Label(right_col, text="Precipitation (mm):",
                     font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=2)
            ttk.Label(right_col, text=f"Total: {sum(self.precip):.1f}").pack(anchor="w")
            ttk.Label(right_col, text=f"Max daily: {max(self.precip):.1f}").pack(anchor="w")
            ttk.Label(right_col, text=f"Rainy days: {sum(1 for p in self.precip if p>0.1)}").pack(anchor="w")

        # Humidity
        if self.humidity:
            ttk.Label(left_col, text="\nHumidity (%):",
                     font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=2)
            ttk.Label(left_col, text=f"Mean: {np.mean(self.humidity):.0f}").pack(anchor="w")

        # Pressure
        if self.pressure:
            ttk.Label(right_col, text="\nPressure (hPa):",
                     font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=2)
            ttk.Label(right_col, text=f"Mean: {np.mean(self.pressure):.1f}").pack(anchor="w")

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
