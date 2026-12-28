"""
Universal Exporter Plugin - File Menu Integration
Export sample data, classification results, or plots to CSV, Excel, PDF, PNG, SVG,
JSON, GeoJSON, KML, Shapefile, TIFF, HDF5, NetCDF, and LaTeX.

Author: (Your Name)
Category: software (to appear in the File menu)
"""

import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import csv
import json
import os
from pathlib import Path

# Optional libraries – we'll check availability later
try:
    import pandas as pd
    PANDAS_AVAILABLE = True
except ImportError:
    PANDAS_AVAILABLE = False

try:
    import numpy as np
except ImportError:
    np = None

try:
    import openpyxl
    OPENPYXL_AVAILABLE = True
except ImportError:
    OPENPYXL_AVAILABLE = False

try:
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Spacer, Paragraph
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import inch
    REPORTLAB_AVAILABLE = True
except ImportError:
    REPORTLAB_AVAILABLE = False

try:
    import matplotlib
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    MATPLOTLIB_AVAILABLE = True
except ImportError:
    MATPLOTLIB_AVAILABLE = False

try:
    import PIL
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False

try:
    import geopandas as gpd
    from shapely.geometry import Point
    GEOPANDAS_AVAILABLE = True
except ImportError:
    GEOPANDAS_AVAILABLE = False

try:
    import fiona
    FIONA_AVAILABLE = True
except ImportError:
    FIONA_AVAILABLE = False

try:
    import h5py
    H5PY_AVAILABLE = True
except ImportError:
    H5PY_AVAILABLE = False

try:
    import netCDF4 as nc
    NETCDF4_AVAILABLE = True
except ImportError:
    NETCDF4_AVAILABLE = False

try:
    import rasterio
    HAS_RASTERIO = True
except ImportError:
    HAS_RASTERIO = False

# For KML we might use simplekml as an alternative if geopandas doesn't support KML directly
try:
    import simplekml
    SIMPLEKML_AVAILABLE = True
except ImportError:
    SIMPLEKML_AVAILABLE = False


PLUGIN_INFO = {
    'id': 'universal_exporter',
        "name": "Universal Exporter",
    "field": "General",
    'category': 'software',
    'icon': '💾',
    'version': '2.5',  # Minor version bump for the new features
    'requires': [],
    'description': 'Export samples, results, or plots to many scientific formats.'
}


class UniversalExporterPlugin:
    """Add-on that provides a universal export dialog."""

    def __init__(self, parent_app):
        self.app = parent_app

    def show(self):
        """Open the export dialog (called from menu)."""
        self.dialog = tk.Toplevel(self.app.root)
        self.dialog.title("Universal Exporter")
        self.dialog.geometry("550x700")  # Slightly taller to accommodate the format note
        self.dialog.resizable(False, False)

        # Header
        ttk.Label(self.dialog, text="💾 Export Data / Plots",
                 font=("Arial", 14, "bold")).pack(pady=10)

        main_frame = ttk.Frame(self.dialog, padding="10")
        main_frame.pack(fill="both", expand=True)

        # ---------- What to export ----------
        ttk.Label(main_frame, text="Export what?", font=("Arial", 10, "bold")).grid(row=0, column=0, sticky="w", pady=5)
        self.export_var = tk.StringVar(value="samples")
        ttk.Radiobutton(main_frame, text="Sample data only", variable=self.export_var,
                       value="samples").grid(row=1, column=0, sticky="w")
        ttk.Radiobutton(main_frame, text="Classification results (if available)", variable=self.export_var,
                       value="classification").grid(row=2, column=0, sticky="w")
        ttk.Radiobutton(main_frame, text="Both (merged)", variable=self.export_var,
                       value="both").grid(row=3, column=0, sticky="w")
        ttk.Radiobutton(main_frame, text="Current plot (if available)", variable=self.export_var,
                       value="plot").grid(row=4, column=0, sticky="w")

        # ---------- Format selection ----------
        ttk.Label(main_frame, text="Format", font=("Arial", 10, "bold")).grid(row=0, column=1, sticky="w", padx=20, pady=5)
        self.format_var = tk.StringVar(value="csv")

        # Keep a list of (row_index, format_name, var_value, enabled_condition, tooltip)
        formats = [
            (1, "CSV (.csv)", "csv", True, ""),
            (2, "Excel (.xlsx)", "excel", (PANDAS_AVAILABLE or OPENPYXL_AVAILABLE), "Requires pandas/openpyxl"),
            (3, "PDF table", "pdf", REPORTLAB_AVAILABLE, "Requires reportlab"),
            (4, "PNG image", "png", MATPLOTLIB_AVAILABLE, "Requires matplotlib"),
            (5, "SVG image", "svg", MATPLOTLIB_AVAILABLE, "Requires matplotlib"),
            (6, "JSON (.json)", "json", True, ""),
            (7, "GeoJSON (.geojson)", "geojson", GEOPANDAS_AVAILABLE, "Requires geopandas + fiona + shapely"),
            (8, "KML (.kml)", "kml", (GEOPANDAS_AVAILABLE or SIMPLEKML_AVAILABLE), "Requires geopandas or simplekml"),
            (9, "Shapefile (.shp)", "shp", GEOPANDAS_AVAILABLE, "Requires geopandas + fiona + shapely"),
            (10, "GeoTIFF (.tif)", "geotiff", (MATPLOTLIB_AVAILABLE and PIL_AVAILABLE and HAS_RASTERIO), "Requires matplotlib + PIL + rasterio"),
            (11, "TIFF image (.tif)", "tiff", (MATPLOTLIB_AVAILABLE and PIL_AVAILABLE), "Requires matplotlib + PIL"),
            (12, "HDF5 (.h5)", "hdf5", H5PY_AVAILABLE, "Requires h5py"),
            (13, "NetCDF (.nc)", "netcdf", NETCDF4_AVAILABLE, "Requires netCDF4"),
            (14, "LaTeX table (.tex)", "latex", True, ""),
        ]

        for row, label, value, enabled, tooltip in formats:
            rb = ttk.Radiobutton(main_frame, text=label, variable=self.format_var,
                                 value=value, state="normal" if enabled else "disabled")
            rb.grid(row=row, column=1, sticky="w", padx=20, pady=2)
            if not enabled:
                ttk.Label(main_frame, text="(missing library)", foreground="gray").grid(row=row, column=2, sticky="w", padx=5)
            # Optional tooltip (not implemented in basic tkinter, but could be added with a hover label)

        # ---------- Options ----------
        ttk.Label(main_frame, text="Options", font=("Arial", 10, "bold")).grid(row=14, column=0, columnspan=3, sticky="w", pady=(15,5))
        self.include_headers_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(main_frame, text="Include column headers (where applicable)",
                       variable=self.include_headers_var).grid(row=15, column=0, columnspan=3, sticky="w")

        # Spatial note (if no coordinates, spatial formats will be disabled later in do_export)
        self.spatial_note = ttk.Label(main_frame, text="Note: Spatial formats require 'Latitude'/'Longitude' columns.",
                                      foreground="blue", font=("Arial", 8))
        self.spatial_note.grid(row=16, column=0, columnspan=3, sticky="w", pady=5)

        # Format-specific note (e.g., for NetCDF/HDF5 handling)
        self.format_note_var = tk.StringVar()
        self.format_note_label = ttk.Label(main_frame, textvariable=self.format_note_var,
                                           foreground="gray", font=("Arial", 8))
        self.format_note_label.grid(row=17, column=0, columnspan=3, sticky="w", pady=2)

        # Update the note when format changes
        self.format_var.trace_add('write', self.update_format_note)
        self.update_format_note()  # initial update

        # ---------- Buttons ----------
        btn_frame = ttk.Frame(self.dialog)
        btn_frame.pack(pady=20)
        ttk.Button(btn_frame, text="Export", command=self.do_export).pack(side="left", padx=5)
        ttk.Button(btn_frame, text="Cancel", command=self.dialog.destroy).pack(side="left", padx=5)

    def update_format_note(self, *args):
        """Update the format-specific note based on the selected format."""
        fmt = self.format_var.get()
        notes = {
            'netcdf': "Note: In NetCDF export, numeric missing values are stored as NaN, strings as empty text.",
            'hdf5': "Note: Columns with mixed data types will be stored as strings. A warning will appear if detected.",
            'geotiff': "Note: GeoTIFF exports the first numeric column as a raster grid.",
        }
        self.format_note_var.set(notes.get(fmt, ""))

    # ----------------------------------------------------------------------
    # Core export logic
    # ----------------------------------------------------------------------
    open_window = show          # the Advanced menu looks for open_window

    def do_export(self):
        what = self.export_var.get()
        fmt = self.format_var.get()

        # Validate we have something to export
        if what == "plot":
            if not self._has_plot():
                messagebox.showerror("Error", "No plot found to export.")
                return
        else:
            if not self.app.samples:
                messagebox.showerror("Error", "No sample data available.")
                return

        # Special validation for spatial formats
        if fmt in ("geojson", "kml", "shp"):
            if not self._has_coordinates():
                messagebox.showerror("Error",
                    "Spatial format selected but no coordinate columns found.\n"
                    "Please ensure your data has 'Latitude' and 'Longitude' (or 'X'/'Y') columns.")
                return

        # Ask for save location
        file_ext = self._get_extension(fmt)
        if not file_ext:
            return

        filename = filedialog.asksaveasfilename(
            defaultextension=file_ext,
            filetypes=[(fmt.upper(), f"*{file_ext}"), ("All files", "*.*")]
        )
        if not filename:
            return

        # Dispatch to appropriate export method
        try:
            if fmt == "csv":
                self._export_csv(filename, what)
            elif fmt == "excel":
                self._export_excel(filename, what)
            elif fmt == "pdf":
                self._export_pdf(filename, what)
            elif fmt == "png":
                self._export_image(filename, fmt)
            elif fmt == "svg":
                self._export_image(filename, fmt)
            elif fmt == "json":
                self._export_json(filename, what)
            elif fmt == "geojson":
                self._export_geojson(filename, what)
            elif fmt == "kml":
                self._export_kml(filename, what)
            elif fmt == "shp":
                self._export_shapefile(filename, what)
            elif fmt == "geotiff":
                self._export_geotiff(filename, what)
            elif fmt == "tiff":
                self._export_image(filename, "tiff")
            elif fmt == "hdf5":
                self._export_hdf5(filename, what)
            elif fmt == "netcdf":
                self._export_netcdf(filename, what)
            elif fmt == "latex":
                self._export_latex(filename, what)
            else:
                messagebox.showerror("Error", f"Unsupported format: {fmt}")
                return

            messagebox.showinfo("Success", f"Exported successfully to:\n{filename}")
            self.dialog.destroy()
        except Exception as e:
            messagebox.showerror("Export Failed", f"An error occurred:\n{str(e)}")

    def _get_extension(self, fmt):
        extensions = {
            "csv": ".csv", "excel": ".xlsx", "pdf": ".pdf",
            "png": ".png", "svg": ".svg", "json": ".json",
            "geojson": ".geojson", "kml": ".kml", "shp": ".shp",
            "geotiff": ".tif", "tiff": ".tif", "hdf5": ".h5",
            "netcdf": ".nc", "latex": ".tex"
        }
        return extensions.get(fmt)

    def _classification_rows(self):
        """Rows of {Sample_ID, Classification, Confidence} from the classification panel's results."""
        results = getattr(getattr(self.app, 'right', None), 'classification_results', None) or []
        rows = []
        for sample, result in zip(self.app.samples, results):
            if isinstance(result, dict) and result.get('classification'):
                rows.append({'Sample_ID': sample.get('Sample_ID'),
                             'Classification': result.get('classification'),
                             'Confidence': result.get('confidence')})
        return rows

    def _get_data_export(self, what):
        """Get the data to export based on selection. Every row gets every column (None when blank)."""
        samples = self.app.samples

        if what == "samples":
            data = samples
        elif what == "classification":
            data = self._classification_rows()
        else:
            class_dict = {r['Sample_ID']: r for r in self._classification_rows()}
            data = [{**s, **class_dict.get(s.get('Sample_ID'), {})} for s in samples]

        columns = dict.fromkeys(k for row in data for k in row)
        return [{k: row.get(k) for k in columns} for row in data]

    def _find_figure(self):
        """The matplotlib figure shown in the plot tab, if any."""
        area = getattr(getattr(self.app, 'center', None), 'plot_area', None)
        if area is None:
            return None
        try:
            import gc
            from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
        except ImportError:
            return None
        prefix = str(area) + "."
        for obj in gc.get_objects():
            if issubclass(type(obj), FigureCanvasTkAgg):
                widget = obj.get_tk_widget()
                try:
                    if str(widget).startswith(prefix) and widget.winfo_exists():
                        return obj.figure
                except tk.TclError:
                    pass
        return None

    def _has_plot(self):
        """Check if there is a current plot to export."""
        return self._get_figure() is not None

    def _get_figure(self):
        """Retrieve the current matplotlib figure from the app."""
        return self._find_figure()

    def _has_coordinates(self):
        """Check if samples contain coordinate columns."""
        return self._get_coordinate_columns()[0] is not None

    def _get_coordinate_columns(self):
        """Return names of x and y columns if present."""
        keys_lower = {str(k).lower(): k for s in self.app.samples or [] for k in s}
        if 'latitude' in keys_lower and 'longitude' in keys_lower:
            return keys_lower['longitude'], keys_lower['latitude']  # (lon, lat)
        if 'x' in keys_lower and 'y' in keys_lower:
            return keys_lower['x'], keys_lower['y']
        return None, None

    def _located_rows(self, what):
        """(rows that have usable coordinates, lon column, lat column)"""
        lon_col, lat_col = self._get_coordinate_columns()
        samples = {s.get('Sample_ID'): s for s in self.app.samples}
        rows = []
        for row in self._get_data_export(what):
            source = row if lon_col in row else samples.get(row.get('Sample_ID'), {})
            try:
                x, y = float(source[lon_col]), float(source[lat_col])
            except (KeyError, TypeError, ValueError):
                continue
            if -180 <= x <= 180 and -90 <= y <= 90:        # also drops NaN and projected metres
                rows.append({**row, lon_col: x, lat_col: y})
        if not rows:
            raise ValueError("No rows with latitude/longitude in degrees.")
        return rows, lon_col, lat_col

    def _export_csv(self, filename, what):
        data = self._get_data_export(what)
        if not data:
            raise ValueError("No data to export.")
        with open(filename, 'w', newline='', encoding='utf-8') as f:
            if self.include_headers_var.get():
                writer = csv.DictWriter(f, fieldnames=data[0].keys())
                writer.writeheader()
                writer.writerows(data)
            else:
                writer = csv.writer(f)
                for row in data:
                    writer.writerow(row.values())

    def _export_excel(self, filename, what):
        data = self._get_data_export(what)
        if not data:
            raise ValueError("No data to export.")
        if PANDAS_AVAILABLE:
            df = pd.DataFrame(data)
            df.to_excel(filename, index=False, engine='openpyxl', header=self.include_headers_var.get())
        elif OPENPYXL_AVAILABLE:
            wb = openpyxl.Workbook()
            ws = wb.active
            if self.include_headers_var.get():
                ws.append(list(data[0].keys()))
            for row in data:
                ws.append(list(row.values()))
            wb.save(filename)
        else:
            raise ImportError("No Excel library available (pandas or openpyxl).")

    def _export_pdf(self, filename, what):
        if not REPORTLAB_AVAILABLE:
            raise ImportError("reportlab is not installed.")
        data = self._get_data_export(what)
        if not data:
            raise ValueError("No data to export.")
        table_data = []
        if self.include_headers_var.get():
            table_data.append(list(data[0].keys()))
        for row in data:
            table_data.append(['' if v is None else str(v) for v in row.values()])

        doc = SimpleDocTemplate(filename, pagesize=landscape(A4))
        elements = []
        styles = getSampleStyleSheet()
        title = Paragraph(f"Export: {what}", styles['Title'])
        elements.append(title)
        elements.append(Spacer(1, 0.2*inch))

        if table_data:
            num_cols = len(table_data[0])
            col_widths = [doc.width / num_cols] * num_cols
            table = Table(table_data, colWidths=col_widths, repeatRows=1)
            table.setStyle(TableStyle([
                ('BACKGROUND', (0,0), (-1,0), colors.grey),
                ('TEXTCOLOR', (0,0), (-1,0), colors.whitesmoke),
                ('ALIGN', (0,0), (-1,-1), 'CENTER'),
                ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
                ('FONTSIZE', (0,0), (-1,0), 10),
                ('BOTTOMPADDING', (0,0), (-1,0), 8),
                ('BACKGROUND', (0,1), (-1,-1), colors.beige),
                ('GRID', (0,0), (-1,-1), 1, colors.black)
            ]))
            elements.append(table)
        doc.build(elements)

    def _export_image(self, filename, fmt):
        fig = self._get_figure()
        if fig is None:
            raise ValueError("No matplotlib figure found.")
        # fmt can be 'png', 'svg', 'tiff'
        fig.savefig(filename, format=fmt, dpi=300, bbox_inches='tight')   # Agg writes TIFF itself (needs pillow)

    def _export_json(self, filename, what):
        data = self._get_data_export(what)
        if not data:
            raise ValueError("No data to export.")
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

    def _geo_frame(self, what):
        if not GEOPANDAS_AVAILABLE:
            raise ImportError("geopandas not available.")
        rows, lon_col, lat_col = self._located_rows(what)
        df = pd.DataFrame(rows)
        geometry = [Point(x, y) for x, y in zip(df[lon_col], df[lat_col])]
        return gpd.GeoDataFrame(df, geometry=geometry, crs="EPSG:4326")

    def _export_geojson(self, filename, what):
        self._geo_frame(what).to_file(filename, driver='GeoJSON')

    def _export_kml(self, filename, what):
        if SIMPLEKML_AVAILABLE:
            rows, lon_col, lat_col = self._located_rows(what)
            kml = simplekml.Kml()
            for row in rows:
                pnt = kml.newpoint(name=str(row.get('Sample_ID') or ''),
                                   coords=[(row[lon_col], row[lat_col])])
                pnt.description = "\n".join(f"{k}: {v}" for k, v in row.items()
                                            if k not in (lon_col, lat_col) and v is not None)
            kml.save(filename)
        elif GEOPANDAS_AVAILABLE:
            self._geo_frame(what).to_file(filename, driver='KML')
        else:
            raise ImportError("No library available for KML export (geopandas or simplekml).")

    def _export_shapefile(self, filename, what):
        self._geo_frame(what).to_file(filename, driver='ESRI Shapefile')

    def _detect_mixed_types(self, df):
        """Return list of column names that have mixed numeric/string data."""
        mixed_cols = []
        for col in df.columns:
            if df[col].dtype == 'object':
                # Check if values are mostly numbers but some are strings
                # We'll consider a column mixed if after dropping NA, some can be converted to numeric and some can't.
                non_na = df[col].dropna()
                if len(non_na) == 0:
                    continue
                # Try to convert to numeric, coerce errors to NaN
                numeric = pd.to_numeric(non_na, errors='coerce')
                # If some values become NaN, they were non-numeric; if all are NaN, it's all non-numeric
                # We consider mixed if there is at least one numeric and at least one non-numeric
                has_numeric = numeric.notna().any()
                has_non_numeric = numeric.isna().any()
                if has_numeric and has_non_numeric:
                    mixed_cols.append(col)
        return mixed_cols

    def _export_hdf5(self, filename, what):
        if not H5PY_AVAILABLE:
            raise ImportError("h5py not available.")
        data = self._get_data_export(what)
        if not data:
            raise ValueError("No data to export.")
        df = pd.DataFrame(data)

        # Check for mixed types and warn
        mixed = self._detect_mixed_types(df)
        if mixed:
            messagebox.showwarning("Mixed Data Types",
                f"The following columns contain mixed data types (numbers and strings) and will be stored as strings in HDF5:\n"
                f"{', '.join(mixed)}\n\nConsider cleaning the data for better numeric storage.")

        # Create a structured array
        # Structured array: numbers as float64 (blank = NaN), everything else as text
        columns = {}
        for col in df.columns:
            series = df[col]
            if pd.api.types.is_numeric_dtype(series):
                columns[str(col)] = ('f8', series.astype(float).to_numpy())
            else:
                columns[str(col)] = (h5py.string_dtype(encoding='utf-8'),
                                     ['' if pd.isna(v) is True else str(v) for v in series])
        arr = np.empty(len(df), dtype=[(name, kind) for name, (kind, _) in columns.items()])
        for name, (_, values) in columns.items():
            arr[name] = values

        with h5py.File(filename, 'w') as f:
            f.create_dataset('data', data=arr)

    def _export_netcdf(self, filename, what):
        if not NETCDF4_AVAILABLE:
            raise ImportError("netCDF4 not available.")
        data = self._get_data_export(what)
        if not data:
            raise ValueError("No data to export.")
        df = pd.DataFrame(data)
        # Create NetCDF file with a group for the table
        root = nc.Dataset(filename, 'w', format='NETCDF4')
        try:
            root.createDimension('row', len(df))
            for col in df.columns:
                name = str(col).replace('/', '_')       # netCDF names cannot contain '/'
                if pd.api.types.is_numeric_dtype(df[col]):
                    var = root.createVariable(name, 'f8', ('row',))
                    var[:] = df[col].astype(float).to_numpy()     # blanks stay NaN
                else:
                    var = root.createVariable(name, str, ('row',))
                    var[:] = np.array(['' if pd.isna(v) is True else str(v) for v in df[col]], dtype=object)
        finally:
            root.close()

    def _export_latex(self, filename, what):
        data = self._get_data_export(what)
        if not data:
            raise ValueError("No data to export.")
        with open(filename, 'w', encoding='utf-8') as f:
            f.write("\\begin{tabular}{")
            # Determine number of columns and alignment
            num_cols = len(data[0])
            f.write("l" * num_cols)  # left-align all columns
            f.write("}\n")
            f.write("\\hline\n")
            def tex(value):
                special = {'\\': r'\textbackslash{}', '~': r'\textasciitilde{}', '^': r'\textasciicircum{}'}
                return ''.join(special.get(c, '\\' + c if c in '&%$#_{}' else c)
                               for c in ('' if value is None else str(value)))

            if self.include_headers_var.get():
                f.write(" & ".join(tex(k) for k in data[0]) + " \\\\\n")
                f.write("\\hline\n")
            for row in data:
                f.write(" & ".join(tex(v) for v in row.values()) + " \\\\\n")
            f.write("\\hline\n")
            f.write("\\end{tabular}\n")

    def _export_geotiff(self, filename, what):
        """Export as GeoTIFF (requires spatial data and rasterio)"""
        if not HAS_RASTERIO:
            raise ImportError("rasterio not available for GeoTIFF export.")

        data = self._get_data_export(what)
        if not data:
            raise ValueError("No data to export.")

        # Check for coordinates
        rows, lon_col, lat_col = self._located_rows(what)

        # For simplicity, take first numeric column as value
        df = pd.DataFrame(rows)
        numeric_cols = [c for c in df.select_dtypes(include=[np.number]).columns if c not in (lon_col, lat_col)]
        if not numeric_cols:
            raise ValueError("No numeric columns found to rasterize.")

        # For simplicity, use the first numeric column
        value_col = numeric_cols[0]

        # Create a simple raster grid
        from scipy.interpolate import griddata

        # Get points and values
        points = df[[lon_col, lat_col]].values
        values = df[value_col].values
        keep = np.isfinite(values)
        points, values = points[keep], values[keep]
        if len(values) < 4:
            raise ValueError(f"GeoTIFF needs at least 4 located values in {value_col}.")

        # Create grid
        lon_min, lon_max = points[:, 0].min(), points[:, 0].max()
        lat_min, lat_max = points[:, 1].min(), points[:, 1].max()

        # Add small padding
        lon_pad = (lon_max - lon_min) * 0.05
        lat_pad = (lat_max - lat_min) * 0.05

        lon_grid = np.linspace(lon_min - lon_pad, lon_max + lon_pad, 100)
        lat_grid = np.linspace(lat_max + lat_pad, lat_min - lat_pad, 100)     # first raster row is north
        lon_mesh, lat_mesh = np.meshgrid(lon_grid, lat_grid)

        # Interpolate
        grid_z = griddata(points, values, (lon_mesh, lat_mesh), method='cubic')

        # Create GeoTIFF
        transform = rasterio.transform.from_bounds(
            lon_min - lon_pad, lat_min - lat_pad,
            lon_max + lon_pad, lat_max + lat_pad,
            grid_z.shape[1], grid_z.shape[0]
        )

        with rasterio.open(
            filename, 'w',
            driver='GTiff',
            height=grid_z.shape[0],
            width=grid_z.shape[1],
            count=1,
            dtype=grid_z.dtype,
            crs='EPSG:4326',
            transform=transform,
        ) as dst:
            dst.write(grid_z, 1)


# ----------------------------------------------------------------------
# Registration functions (unchanged)
# ----------------------------------------------------------------------
def setup_plugin(main_app):
    plugin = UniversalExporterPlugin(main_app)
    menu_item_id = f"{PLUGIN_INFO['id']}_menu_item"
    if hasattr(main_app, '_added_plugins') and menu_item_id in main_app._added_plugins:
        return plugin

    target_menu = None
    if hasattr(main_app, 'file_menu'):
        target_menu = main_app.file_menu
    elif hasattr(main_app, 'tools_menu'):
        target_menu = main_app.tools_menu
    elif hasattr(main_app, 'advanced_menu'):
        target_menu = main_app.advanced_menu

    if target_menu:
        target_menu.add_command(
            label=f"{PLUGIN_INFO['icon']} Export...",
            command=plugin.show
        )
        if hasattr(main_app, '_added_plugins'):
            main_app._added_plugins.add(menu_item_id)
    else:
        print("Universal Exporter: No suitable menu found.")

    return plugin

def register_plugin(parent_app):
    return UniversalExporterPlugin(parent_app)
