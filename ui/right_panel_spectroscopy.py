"""
Spectroscopy Right Panel (FTIR / Raman / UV-Vis)
===================================================
Enhanced to handle both:
  - Long-form: one row per wavelength/intensity point
  - Wide-form: summary with peak lists (like library search results)

Features:
  - Dynamic updates when rows are selected in main table
  - Scrollable interface for all content
  - Shows data for selected row(s)
"""

import tkinter as tk
from tkinter import ttk
import numpy as np
import math
import matplotlib
matplotlib.use('TkAgg')
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
import re
from collections import Counter
import json  # Add this with the other imports
from .right_panel import FieldPanelBase, OK_ICON, WARN_ICON, ERROR_ICON, INFO_ICON


class SpectroscopyPanel(FieldPanelBase):
    PANEL_ID = "spectroscopy"
    PANEL_NAME = "Spectroscopy"
    PANEL_ICON = "🔬"
    DETECT_COLUMNS = [
        # X-axis columns
        'wavenumber', 'wavelength', 'raman_shift', 'shift', 'nm', 'cm-1', 'cm^-1',
        # Y-axis columns
        'absorbance', 'transmittance', 'intensity', 'counts', 'signal', 'reflectance',
        # Instrument/model identifiers
        'ftir', 'raman', 'uv-vis', 'uv_vis', 'uvvis', 'ir', 'near_ir', 'nir',
        # Peak list columns (for summary format)
        'peak_positions', 'peaks', 'peak_list', 'peak_table', 'peak'
    ]
    is_right_panel = True

    def __init__(self, parent, app):
        super().__init__(parent, app)

        # Initialize data storage
        self.data_format = None  # 'long' or 'peak_list'
        self.x_values = []
        self.y_values = []
        self.peak_positions = []
        self.peak_heights = []
        self.spectra_summary = []  # For peak list format
        self.figures = []
        self.samples = []
        self.x_col = None
        self.y_col = None
        self.peak_col = None
        self.spectrum_id_col = None
        self.compound_col = None
        self.technique = None
        self.confidence_col = None

        # Selection tracking
        self.current_selection = None
        self.selected_indices = set()

        # UI elements that need updating
        self.peak_histogram_frame = None
        self.spectra_table = None
        self.current_spectrum_label = None
        self.compound_chart_canvas = None
        self.peak_histogram_canvas = None

        # Create scrollable container FIRST
        self._create_scrollable_container()

        # Load data and compute
        self.refresh()

        # Bind to selection changes
        self._bind_selection_events()

    def _create_scrollable_container(self):
        """Create a scrollable container for all content."""
        # Create a canvas and scrollbar
        self.canvas = tk.Canvas(self.frame, borderwidth=0, highlightthickness=0)
        self.scrollbar = ttk.Scrollbar(self.frame, orient="vertical", command=self.canvas.yview)
        self.scrollable_frame = ttk.Frame(self.canvas)

        self.scrollable_frame.bind(
            "<Configure>",
            lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        )

        self.canvas.create_window((0, 0), window=self.scrollable_frame, anchor="nw")
        self.canvas.configure(yscrollcommand=self.scrollbar.set)

        # Bind mouse wheel for scrolling
        self._bind_mousewheel()

        # Pack canvas and scrollbar
        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y")

        # Update canvas width when frame resizes
        def _configure_canvas(event):
            if self.canvas.winfo_width() > 0:
                self.canvas.itemconfig(1, width=event.width)
        self.canvas.bind('<Configure>', _configure_canvas)

    def _bind_mousewheel(self):
        """Bind mouse wheel for scrolling."""
        def _on_mousewheel(event):
            if event.delta:
                self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
            elif event.num == 4:
                self.canvas.yview_scroll(-1, "units")
            elif event.num == 5:
                self.canvas.yview_scroll(1, "units")
            return "break"

        self.canvas.bind_all("<MouseWheel>", _on_mousewheel)
        self.canvas.bind_all("<Button-4>", _on_mousewheel)
        self.canvas.bind_all("<Button-5>", _on_mousewheel)

    def _unbind_mousewheel(self):
        """Unbind mouse wheel when panel is destroyed."""
        self.canvas.unbind_all("<MouseWheel>")
        self.canvas.unbind_all("<Button-4>")
        self.canvas.unbind_all("<Button-5>")

    def _bind_selection_events(self):
        """Bind to main table selection events."""
        if hasattr(self.app, 'center') and hasattr(self.app.center, 'tree'):
            # Bind to selection changes in the main table
            self.app.center.tree.bind('<<TreeviewSelect>>', self._on_main_selection_changed)

    def _on_main_selection_changed(self, event=None):
        """Handle selection changes in the main table."""
        if not hasattr(self.app, 'center') or not hasattr(self.app.center, 'tree'):
            return

        # Get selected indices from center panel
        self.selected_indices = set(self.app.center.get_selected_indices())

        # Update the display based on selection
        self._update_for_selection()

    def _update_for_selection(self):
        """Update the display based on current selection."""
        if not self.selected_indices:
            # No selection - show all data
            self._update_display_for_all()
        elif len(self.selected_indices) == 1:
            # Single selection - show that spectrum
            idx = next(iter(self.selected_indices))
            if 0 <= idx < len(self.spectra_summary):
                self._update_display_for_spectrum(idx)
        else:
            # Multiple selection - show summary of selected
            self._update_display_for_selected()

    def _update_display_for_all(self):
        """Show all spectra in the display."""
        if hasattr(self, 'current_spectrum_label') and self.current_spectrum_label:
            self.current_spectrum_label.config(text="Showing: ALL spectra", foreground="black")

        # Rebuild the peak histogram with all peaks
        self._rebuild_peak_histogram()

        # Refresh table to update highlighting
        self._refresh_table()

    def _update_display_for_spectrum(self, idx):
        """Show only the selected spectrum."""
        if idx >= len(self.spectra_summary):
            return

        spec = self.spectra_summary[idx]

        # Safely update label if it exists
        if hasattr(self, 'current_spectrum_label') and self.current_spectrum_label:
            try:
                # Check if widget still exists
                if self.current_spectrum_label.winfo_exists():
                    self.current_spectrum_label.config(
                        text=f"Showing: {spec['id']} - {spec['compound']}",
                        foreground="blue",
                        font=("Segoe UI", 9, "bold")
                    )
            except tk.TclError:
                # Widget was destroyed, we'll recreate it later
                self.current_spectrum_label = None

        # Rebuild the peak histogram with only this spectrum's peaks
        self._rebuild_peak_histogram(selected_idx=idx)

        # Refresh table to update highlighting
        self._refresh_table()

        # FORCE SPECTRUM VIEWER TO REDRAW with this selection
        if hasattr(self, 'spectrum_viewer_canvas') and self.spectrum_viewer_canvas:
            try:
                # Find the parent frame
                parent = self.spectrum_viewer_canvas.get_tk_widget().master
                # Check if parent still exists
                if parent.winfo_exists():
                    # Clear and recreate
                    for widget in parent.winfo_children():
                        widget.destroy()
                    self._create_spectrum_viewer(parent)
            except (tk.TclError, AttributeError):
                # Widget was destroyed, we'll recreate in refresh
                self.spectrum_viewer_canvas = None

    def _update_display_for_selected(self):
        """Show only the selected spectra."""
        # Safely update label if it exists
        if hasattr(self, 'current_spectrum_label') and self.current_spectrum_label:
            try:
                if self.current_spectrum_label.winfo_exists():
                    self.current_spectrum_label.config(
                        text=f"Showing: {len(self.selected_indices)} selected spectra",
                        foreground="green",
                        font=("Segoe UI", 9, "bold")
                    )
            except tk.TclError:
                self.current_spectrum_label = None

        # Rebuild the peak histogram with selected peaks
        self._rebuild_peak_histogram(selected_indices=self.selected_indices)

        # Refresh table to update highlighting
        self._refresh_table()

        # FORCE SPECTRUM VIEWER TO REDRAW with this selection
        if hasattr(self, 'spectrum_viewer_canvas') and self.spectrum_viewer_canvas:
            try:
                parent = self.spectrum_viewer_canvas.get_tk_widget().master
                if parent.winfo_exists():
                    for widget in parent.winfo_children():
                        widget.destroy()
                    self._create_spectrum_viewer(parent)
            except (tk.TclError, AttributeError):
                self.spectrum_viewer_canvas = None

    def _rebuild_peak_histogram(self, selected_idx=None, selected_indices=None):
        """Rebuild the peak histogram with filtered data."""
        if not hasattr(self, 'peak_histogram_frame') or not self.peak_histogram_frame:
            return

        # Clear existing content
        for widget in self.peak_histogram_frame.winfo_children():
            widget.destroy()

        # Create new histogram
        self._create_peak_histogram(self.peak_histogram_frame, selected_idx, selected_indices)

    def _detect_format(self):
        """Detect whether data is long-form or peak-list format."""
        if not self.samples:
            return None

        # Check for peak list column
        peak_candidates = ['peak_positions', 'peaks', 'peak_list', 'peak_table', 'peak']
        for cand in peak_candidates:
            col = self._find_column(self.samples, cand)
            if col:
                self.peak_col = col
                return 'peak_list'

        # Check for intensity column (long format)
        intensity_candidates = ['absorbance', 'intensity', 'transmittance', 'counts', 'signal']
        for cand in intensity_candidates:
            if self._find_column(self.samples, cand):
                return 'long'

        # Check for technique column indicating FTIR
        tech_col = self._find_column(self.samples, 'technique', 'instrument', 'instrument_type')
        if tech_col:
            # Safely get the value
            tech_val = ""
            if self.samples and len(self.samples) > 0:
                val = self.samples[0].get(tech_col)
                if val:
                    tech_val = str(val).lower()
            if 'ftir' in tech_val or 'ir' in tech_val or 'raman' in tech_val:
                return 'peak_list'  # Assume peak list format for library results

        return None

    def _parse_peak_list(self, peak_str):
        """Parse a peak list string like '471.3, 1091.5, 2704.9' into list of floats."""
        if not peak_str:
            return []

        try:
            # If it's already a number (single peak)
            if isinstance(peak_str, (int, float)):
                return [float(peak_str)]

            # If it's a string, try to parse
            if isinstance(peak_str, str):
                # Remove brackets and quotes
                peak_str = re.sub(r'[\[\]"\'(){}]', '', peak_str)
                # Split by commas and clean
                peaks = []
                for p in peak_str.split(','):
                    p = p.strip()
                    if p:
                        # Try to extract number
                        try:
                            # Handle cases like "471.3" or "471.3,"
                            num_match = re.search(r'-?\d+\.?\d*', p)
                            if num_match:
                                peaks.append(float(num_match.group()))
                        except:
                            pass
                return peaks
        except Exception as e:
            print(f"Spectroscopy: Error parsing peaks: {e}")
        return []

    def _extract_data(self):
        """Extract spectral data based on detected format."""
        self.data_format = self._detect_format()
        self.x_values = []
        self.y_values = []
        self.peak_positions = []
        self.peak_heights = []
        self.spectra_summary = []

        if not self.samples:
            return

        # Find common columns (with None checks)
        self.spectrum_id_col = self._find_column(self.samples, 'sample_id', 'spectrum_id', 'id', 'Sample_ID')
        self.compound_col = self._find_column(self.samples, 'compound', 'Compound', 'mineral', 'material', 'name')
        self.confidence_col = self._find_column(self.samples, 'confidence', 'Confidence', 'match', 'quality')

        technique_col = self._find_column(self.samples, 'technique', 'instrument_type', 'instrument', 'Technique')
        if technique_col and self.samples and len(self.samples) > 0:
            tech_val = self.samples[0].get(technique_col)
            if tech_val:
                self.technique = str(tech_val).lower()

        if self.data_format == 'long':
            self._extract_long_format()
        elif self.data_format == 'peak_list':
            self._extract_peak_list_format()
        else:
            # Try to extract whatever we can
            self._extract_generic()

    def _extract_long_format(self):
        """Extract data from long format (one row per point)."""
        # Find X and Y columns
        x_candidates = ['wavenumber', 'wavelength', 'raman_shift', 'shift', 'nm', 'cm-1', 'cm^-1']
        for cand in x_candidates:
            self.x_col = self._find_column(self.samples, cand)
            if self.x_col:
                break

        y_candidates = ['absorbance', 'intensity', 'transmittance', 'counts', 'signal']
        for cand in y_candidates:
            self.y_col = self._find_column(self.samples, cand)
            if self.y_col:
                break

        if not self.x_col or not self.y_col:
            return

        for sample in self.samples:
            x = self._tof(sample.get(self.x_col))
            y = self._tof(sample.get(self.y_col))
            if x is not None and y is not None:
                self.x_values.append(x)
                self.y_values.append(y)

        # Sort by x for proper plotting
        if self.x_values and self.y_values:
            pairs = sorted(zip(self.x_values, self.y_values))
            self.x_values, self.y_values = zip(*pairs) if pairs else ([], [])

    def _extract_peak_list_format(self):
        """Extract data from peak list format (summary per spectrum)."""
        for i, sample in enumerate(self.samples):
            # Safely get values with defaults
            spec_id = f"Spectrum {i+1}"
            if self.spectrum_id_col:
                val = sample.get(self.spectrum_id_col)
                if val:
                    spec_id = str(val)

            compound = "Unknown"
            if self.compound_col:
                val = sample.get(self.compound_col)
                if val:
                    compound = str(val)

            confidence = None
            if self.confidence_col:
                val = sample.get(self.confidence_col)
                if val:
                    confidence = val

            spectrum = {
                'index': i,
                'id': spec_id,
                'compound': compound,
                'confidence': confidence,
                'technique': self.technique or 'FTIR',
                'peaks': [],
                'raw_data': sample
            }

            # Parse peak list if column exists
            if self.peak_col:
                peak_str = sample.get(self.peak_col)
                if peak_str:
                    peaks = self._parse_peak_list(peak_str)
                    if peaks:
                        spectrum['peaks'] = peaks
                        # Add to global peak list for display
                        self.peak_positions.extend(peaks)

            self.spectra_summary.append(spectrum)

    def _extract_generic(self):
        """Try to extract any numeric data we can find."""
        if not self.samples or len(self.samples) == 0:
            return

        # Look for any column that might contain peak data
        for key in self.samples[0].keys():
            key_lower = key.lower()
            if any(term in key_lower for term in ['peak', 'position', 'wave', 'cm']):
                self.peak_col = key
                self._extract_peak_list_format()
                break

    def _find_peaks(self):
        """Simple peak detection for continuous data."""
        if self.data_format == 'long' and len(self.y_values) > 3:
            y = np.array(self.y_values)
            threshold = np.mean(y) + np.std(y)

            for i in range(1, len(y)-1):
                if y[i] > y[i-1] and y[i] > y[i+1] and y[i] > threshold:
                    self.peak_positions.append(self.x_values[i])
                    self.peak_heights.append(y[i])

    def _calculate_snr(self):
        """Calculate signal-to-noise ratio for continuous data."""
        if self.data_format != 'long' or len(self.y_values) < 10:
            return None

        y = np.array(self.y_values)

        # Estimate noise from baseline regions (lowest 10% of points)
        sorted_y = np.sort(y)
        noise_idx = max(1, len(sorted_y) // 10)
        noise_region = sorted_y[:noise_idx]
        noise_std = np.std(noise_region) if len(noise_region) > 1 else 1

        # Signal is maximum peak height
        signal = np.max(y) - np.mean(noise_region)

        return signal / noise_std if noise_std > 0 else None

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
                # Handle percentages like "25%"
                if '%' in v:
                    v = v.replace('%', '')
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
        rows.append(("N rows", str(n)))

        if self.data_format == 'peak_list':
            rows.append(("Format", "Peak List"))
            rows.append(("N spectra", str(len(self.spectra_summary))))

            if self.peak_positions:
                rows.append(("Total peaks", str(len(self.peak_positions))))
                if self.peak_positions:
                    rows.append(("Peak range", f"{min(self.peak_positions):.1f} - {max(self.peak_positions):.1f} cm⁻¹"))

        elif self.data_format == 'long':
            rows.append(("Format", "Continuous"))
            if self.x_values:
                rows.append(("X range", f"{min(self.x_values):.1f} - {max(self.x_values):.1f}"))
            if self.y_values:
                rows.append(("Max intensity", f"{max(self.y_values):.4g}"))

        # Instrument detection
        if self.technique:
            rows.append(("Technique", self.technique.upper()))
        elif any('ftir' in str(v).lower() for v in samples[0].values() if v):
            rows.append(("Technique", "FTIR"))

        return rows

    def _calc_validation(self, samples, columns):
        """Data validation."""
        rows = []

        if not samples:
            rows.append((WARN_ICON, "No data"))
            return rows

        # Check format
        if self.data_format == 'peak_list':
            rows.append((OK_ICON, f"Peak list format"))
            if self.peak_col:
                rows.append((OK_ICON, f"Peak column: {self.peak_col}"))

            # Check if we have compound names
            if self.compound_col and self.spectra_summary:
                identified = sum(1 for s in self.spectra_summary if s['compound'] != "Unknown")
                rows.append((OK_ICON, f"{identified}/{len(self.spectra_summary)} identified"))

        elif self.data_format == 'long':
            rows.append((OK_ICON, "Continuous format"))
            if self.x_col:
                rows.append((OK_ICON, f"X-axis: {self.x_col}"))
            if self.y_col:
                rows.append((OK_ICON, f"Intensity: {self.y_col}"))

                # Check for negative intensities
                if self.y_values:
                    neg_count = sum(1 for v in self.y_values if v < 0)
                    if neg_count == 0:
                        rows.append((OK_ICON, "No negative intensities"))
                    else:
                        rows.append((WARN_ICON, f"{neg_count} negative values"))

        else:
            rows.append((WARN_ICON, "Unknown data format"))

        return rows

    def _calc_quick(self, samples, columns):
        """Quick calculations."""
        rows = []

        if self.data_format == 'peak_list':
            if self.peak_positions:
                rows.append(("Total peaks", str(len(self.peak_positions))))

                # Most common peak region
                if len(self.peak_positions) > 5:
                    peak_array = np.array(self.peak_positions)
                    mean_peak = np.mean(peak_array)
                    rows.append(("Mean peak", f"{mean_peak:.1f} cm⁻¹"))

            # Number of unique compounds
            if self.spectra_summary:
                compounds = set(s['compound'] for s in self.spectra_summary if s['compound'] != "Unknown")
                if compounds:
                    rows.append(("Unique compounds", str(len(compounds))))

        elif self.data_format == 'long':
            if self.y_values:
                rows.append(("Peak intensity", f"{max(self.y_values):.4g}"))
                rows.append(("Mean intensity", f"{np.mean(self.y_values):.4g}"))

                # SNR
                snr = self._calculate_snr()
                if snr:
                    status = "" if snr >= 10 else " ⚠"
                    rows.append(("SNR estimate", f"{snr:.1f}{status}"))

        return rows

    # ----------------------------------------------------------------------
    # Custom UI elements
    # ----------------------------------------------------------------------
    def _add_custom_widgets(self):
        """Add custom widgets after base class sections."""
        # Use scrollable_frame instead of self.frame
        container = self.scrollable_frame

        # Add selection info label
        info_frame = ttk.Frame(container)
        info_frame.pack(fill=tk.X, padx=5, pady=5)

        self.current_spectrum_label = ttk.Label(info_frame,
                                                text="Click rows in main table to see details",
                                                font=("Segoe UI", 9, "italic"))
        self.current_spectrum_label.pack(side=tk.LEFT)

        # ALWAYS try to extract and show the full spectrum first
        self._extract_spectrum_data()

        # Create spectrum viewer (this will show the actual waveform)
        self._create_spectrum_viewer(container)

        if self.data_format == 'peak_list':
            self._create_compound_chart(container)

            # Create a frame for the peak histogram (secondary)
            self.peak_histogram_frame = ttk.Frame(container)
            self.peak_histogram_frame.pack(fill="both", expand=True, padx=5, pady=5)
            self._create_peak_histogram(self.peak_histogram_frame)

            # Create spectra table
            table_frame = ttk.Frame(container)
            table_frame.pack(fill="both", expand=True, padx=5, pady=5)
            self._create_spectra_table(table_frame)
        else:
            self._create_peak_table(container)

    def _create_spectrum_viewer(self, parent):
        """Create spectrum viewer showing actual waveform."""
        frame = ttk.LabelFrame(parent, text="Spectrum Viewer", padding=10)
        frame.pack(fill="both", expand=True, padx=5, pady=5)

        fig = Figure(figsize=(6, 4), dpi=100)
        ax = fig.add_subplot(111)

        # Determine axis labels
        if self.x_label_col and self.samples:
            xlabel = self.samples[0].get(self.x_label_col, "X Axis")
        else:
            xlabel = "Wavenumber (cm⁻¹)" if self.technique and 'ftir' in self.technique else "Wavelength (nm)"

        if self.y_label_col and self.samples:
            ylabel = self.samples[0].get(self.y_label_col, "Intensity")
        else:
            ylabel = "Intensity"

        ax.set_xlabel(xlabel, fontweight='bold')
        ax.set_ylabel(ylabel, fontweight='bold')
        ax.grid(True, linestyle=':', alpha=0.6)

        # Check if we have spectrum data
        if hasattr(self, 'spectrum_x_data') and self.spectrum_x_data:

            if len(self.selected_indices) == 1:
                # SINGLE SELECTION - show ONLY that spectrum
                idx = next(iter(self.selected_indices))

                # Find the spectrum data for this index
                found = False
                # Create dictionaries for quick lookup
                x_dict = dict(self.spectrum_x_data)
                y_dict = dict(self.spectrum_y_data)

                x_data = x_dict.get(idx)
                y_data = y_dict.get(idx)

                if x_data is not None and y_data is not None:
                    ax.plot(x_data, y_data, 'b-', linewidth=2.5, alpha=1.0)

                    # Mark peaks if available
                    if idx < len(self.spectra_summary) and self.spectra_summary[idx]['peaks']:
                        peaks = self.spectra_summary[idx]['peaks']
                        # Find y-values at peak positions
                        peak_ys = []
                        for peak in peaks:
                            closest_idx = np.argmin(np.abs(x_data - peak))
                            peak_ys.append(y_data[closest_idx])

                        ax.scatter(peaks, peak_ys, c='red', s=40, zorder=5,
                                alpha=0.8, label=f'{len(peaks)} peaks')
                        ax.legend()

                    ax.set_title(f"Spectrum: {self.spectra_summary[idx]['id']} - {self.spectra_summary[idx]['compound']}",
                                fontweight='bold')
                    found = True

                if not found:
                    ax.text(0.5, 0.5, f"Selected spectrum not found",
                        ha='center', va='center', transform=ax.transAxes, fontsize=12)

            elif len(self.selected_indices) > 1:
                # MULTIPLE SELECTION - show only selected spectra
                colors = plt.cm.tab10(np.linspace(0, 1, len(self.selected_indices)))
                color_idx = 0
                spectra_plotted = 0

                # Create dictionaries for quick lookup
                x_dict = dict(self.spectrum_x_data)
                y_dict = dict(self.spectrum_y_data)

                for idx in sorted(self.selected_indices):
                    x_data = x_dict.get(idx)
                    y_data = y_dict.get(idx)

                    if x_data is not None and y_data is not None:
                        color = colors[color_idx % len(colors)]
                        label = self.spectra_summary[idx]['id'] if idx < len(self.spectra_summary) else f"Spectrum {idx}"
                        ax.plot(x_data, y_data, color=color, linewidth=1.5, alpha=0.8, label=label)
                        color_idx += 1
                        spectra_plotted += 1

                ax.set_title(f"Spectra: {spectra_plotted} selected", fontweight='bold')
                if spectra_plotted <= 8:
                    ax.legend(fontsize=8, loc='upper right')

            else:
                # NO SELECTION - show message
                ax.text(0.5, 0.5, "Select a row in the main table to view spectrum",
                    ha='center', va='center', transform=ax.transAxes,
                    fontsize=12, multialignment='center', style='italic')
        else:
            ax.text(0.5, 0.5, "No spectrum data available\nMake sure to send data from hardware plugin",
                ha='center', va='center', transform=ax.transAxes,
                fontsize=12, multialignment='center', color='red')

        fig.tight_layout()
        canvas = FigureCanvasTkAgg(fig, master=frame)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True)
        self.figures.append(canvas.figure)

        # Store reference to canvas
        self.spectrum_viewer_canvas = canvas
        self.spectrum_viewer_frame = frame

        return frame

    def _extract_spectrum_data(self):
        """Extract full spectrum data from samples if available."""
        # Look for x and y data columns (JSON strings)
        x_data_candidates = ['x_data', 'X_Data', 'xdata', 'wavenumber_array', 'wavelength_array']
        y_data_candidates = ['y_data', 'Y_Data', 'ydata', 'intensity_array', 'absorbance_array']

        self.x_data_col = None
        self.y_data_col = None
        self.x_label_col = None
        self.y_label_col = None

        # Find X data column
        for cand in x_data_candidates:
            self.x_data_col = self._find_column(self.samples, cand)
            if self.x_data_col:
                print(f"Found X data column: {self.x_data_col}")
                break

        # Find Y data column
        for cand in y_data_candidates:
            self.y_data_col = self._find_column(self.samples, cand)
            if self.y_data_col:
                print(f"Found Y data column: {self.y_data_col}")
                break

        # Find label columns
        self.x_label_col = self._find_column(self.samples, 'x_label', 'X_Label', 'xaxis')
        self.y_label_col = self._find_column(self.samples, 'y_label', 'Y_Label', 'yaxis')

        if self.x_data_col and self.y_data_col:
            # Clear existing data
            self.x_values = []
            self.y_values = []

            # Also store per-spectrum data for filtering
            self.spectrum_x_data = []
            self.spectrum_y_data = []

            # Extract and parse JSON data for each sample
            for i, sample in enumerate(self.samples):
                x_json = sample.get(self.x_data_col)
                y_json = sample.get(self.y_data_col)

                if x_json and y_json:
                    try:
                        # Parse JSON strings back to lists
                        x_list = json.loads(x_json)
                        y_list = json.loads(y_json)

                        # Store per-spectrum
                        self.spectrum_x_data.append((i, np.array(x_list)))
                        self.spectrum_y_data.append((i, np.array(y_list)))

                        # Also add to combined arrays for all-data view
                        self.x_values.extend(x_list)
                        self.y_values.extend(y_list)

                        # Store in spectra_summary for reference
                        if i < len(self.spectra_summary):
                            self.spectra_summary[i]['x_data'] = np.array(x_list)
                            self.spectra_summary[i]['y_data'] = np.array(y_list)

                    except Exception as e:
                        print(f"Error parsing JSON for sample {i}: {e}")

            print(f"Extracted spectrum data: {len(self.spectrum_x_data)} spectra with {len(self.x_values)} total points")

    def _create_compound_chart(self, parent):
        """Create bar chart of top compounds."""
        frame = ttk.LabelFrame(parent, text="Top Compounds", padding=10)
        frame.pack(fill="both", expand=True, padx=5, pady=5)

        fig = Figure(figsize=(5, 3), dpi=100)
        ax = fig.add_subplot(111)

        if self.compound_col and self.samples:
            compounds = []
            for s in self.samples:
                comp = s.get(self.compound_col)
                if comp and str(comp).strip():
                    compounds.append(str(comp))

            if compounds:
                compound_counts = Counter(compounds)
                top_compounds = compound_counts.most_common(10)

                names = [c[0][:15] + "..." if len(c[0]) > 15 else c[0] for c in top_compounds]
                counts = [c[1] for c in top_compounds]

                if names:
                    y_pos = range(len(names))
                    ax.barh(y_pos, counts, align='center', alpha=0.7, color='steelblue')
                    ax.set_yticks(y_pos)
                    ax.set_yticklabels(names)
                    ax.invert_yaxis()
                    ax.set_xlabel('Frequency')
                    ax.set_title('Most Common Compounds')

                    # Add value labels
                    for i, v in enumerate(counts):
                        ax.text(v + 0.1, i, str(v), va='center')
                else:
                    ax.text(0.5, 0.5, "No compound data", ha='center', va='center',
                           transform=ax.transAxes, fontsize=12)
            else:
                ax.text(0.5, 0.5, "No compound data", ha='center', va='center',
                       transform=ax.transAxes, fontsize=12)
        else:
            ax.text(0.5, 0.5, "No compound column", ha='center', va='center',
                   transform=ax.transAxes, fontsize=12)

        fig.tight_layout()
        canvas = FigureCanvasTkAgg(fig, master=frame)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True)
        self.figures.append(canvas.figure)
        self.compound_chart_canvas = canvas

    def _create_peak_histogram(self, parent_frame, selected_idx=None, selected_indices=None):
        """Create histogram of peak positions for peak list format."""
        frame = ttk.LabelFrame(parent_frame, text="Peak Distribution", padding=10)
        frame.pack(fill="both", expand=True)

        fig = Figure(figsize=(5, 3), dpi=100)
        ax = fig.add_subplot(111)

        ax.set_xlabel("Wavenumber (cm⁻¹)")
        ax.set_ylabel("Frequency")
        ax.grid(True, linestyle=':', alpha=0.6)

        # Get peaks based on selection
        peaks_to_plot = []
        title_text = ""

        if selected_idx is not None and selected_idx < len(self.spectra_summary):
            # Show only selected spectrum
            spec = self.spectra_summary[selected_idx]
            peaks_to_plot = spec['peaks']
            title_text = f"Peaks: {spec['id']} - {spec['compound']} ({len(peaks_to_plot)} peaks)"
        elif selected_indices is not None:
            # Show selected spectra
            for idx in selected_indices:
                if idx < len(self.spectra_summary):
                    peaks_to_plot.extend(self.spectra_summary[idx]['peaks'])
            title_text = f"Selected Spectra ({len(selected_indices)} spectra, {len(peaks_to_plot)} peaks)"
        else:
            # Show all peaks
            for spec in self.spectra_summary:
                peaks_to_plot.extend(spec['peaks'])
            title_text = f"All Spectra ({len(self.spectra_summary)} spectra, {len(peaks_to_plot)} peaks)"

        ax.set_title(title_text)

        if peaks_to_plot:
            ax.hist(peaks_to_plot, bins=20, edgecolor='black',
                   alpha=0.7, color='steelblue')

            # Add common mineral peak regions
            mineral_regions = {
                'Quartz': 1100,
                'Kaolinite': 3600,
                'Gypsum': 3400,
                'Carbonate': 1450
            }
            for mineral, pos in mineral_regions.items():
                if peaks_to_plot and min(peaks_to_plot) <= pos <= max(peaks_to_plot):
                    ax.axvline(x=pos, color='red', linestyle='--', alpha=0.5)
                    ax.text(pos, ax.get_ylim()[1]*0.9, mineral,
                           rotation=90, fontsize=8, alpha=0.7)
        else:
            ax.text(0.5, 0.5, "No peak data", ha='center', va='center',
                   transform=ax.transAxes, fontsize=12)

        canvas = FigureCanvasTkAgg(fig, master=frame)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True)
        self.figures.append(canvas.figure)
        self.peak_histogram_canvas = canvas

    def _create_spectra_table(self, parent_frame):
        """Create table of spectra information."""
        frame = ttk.LabelFrame(parent_frame, text="Spectra Details", padding=10)
        frame.pack(fill="both", expand=True)

        # Create treeview with scrollbar
        tree_frame = ttk.Frame(frame)
        tree_frame.pack(fill="both", expand=True)

        cols = ["Index", "Sample ID", "Compound", "Confidence", "# Peaks"]
        tree = ttk.Treeview(tree_frame, columns=cols, show="headings", height=8)

        for col in cols:
            tree.heading(col, text=col)
            if col == "Index":
                tree.column(col, width=40, anchor="center")
            elif col == "# Peaks":
                tree.column(col, width=60, anchor="center")
            elif col == "Confidence":
                tree.column(col, width=70, anchor="center")
            else:
                tree.column(col, width=120, anchor="w")

        # Add scrollbar
        scrollbar = ttk.Scrollbar(tree_frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scrollbar.set)

        tree.grid(row=0, column=0, sticky="nsew")
        scrollbar.grid(row=0, column=1, sticky="ns")
        tree_frame.grid_columnconfigure(0, weight=1)
        tree_frame.grid_rowconfigure(0, weight=1)

        # Add data
        for i, spec in enumerate(self.spectra_summary):
            conf = spec['confidence'] if spec['confidence'] else "-"
            if conf and not isinstance(conf, str):
                conf = f"{conf}%"
            elif isinstance(conf, str) and '%' not in conf and conf != "-":
                try:
                    conf = f"{float(conf):.0f}%"
                except:
                    pass

            # Highlight if selected
            tags = ()
            if i in self.selected_indices:
                tags = ('selected',)

            tree.insert("", "end", iid=str(i), tags=tags, values=(
                str(i+1),
                str(spec['id'])[:20],
                str(spec['compound'])[:25],
                conf,
                len(spec['peaks'])
            ))

        # Configure tag for selected rows
        tree.tag_configure('selected', background='#cce5ff')

        # Bind double-click to select in main table
        tree.bind('<Double-1>', lambda e: self._on_table_select(e, tree))

        self.spectra_tree = tree

    def _on_table_select(self, event, tree):
        """Handle double-click on spectra table to select in main table."""
        item = tree.identify_row(event.y)
        if not item:
            return

        # Get the index from the item
        try:
            idx = int(item)
            if hasattr(self.app, 'center') and hasattr(self.app.center, 'selected_rows'):
                # Clear current selection and select this row
                self.app.center.selected_rows = {idx}
                self.app.center._refresh()
                # Force update
                self._on_main_selection_changed()
        except:
            pass

    def _refresh_table(self):
        """Refresh the spectra table with current data."""
        if not hasattr(self, 'spectra_tree') or not self.spectra_tree:
            return

        # Clear and rebuild
        for item in self.spectra_tree.get_children():
            self.spectra_tree.delete(item)

        for i, spec in enumerate(self.spectra_summary):
            conf = spec['confidence'] if spec['confidence'] else "-"
            if conf and not isinstance(conf, str):
                conf = f"{conf}%"
            elif isinstance(conf, str) and '%' not in conf and conf != "-":
                try:
                    conf = f"{float(conf):.0f}%"
                except:
                    pass

            tags = ()
            if i in self.selected_indices:
                tags = ('selected',)

            self.spectra_tree.insert("", "end", iid=str(i), tags=tags, values=(
                str(i+1),
                str(spec['id'])[:20],
                str(spec['compound'])[:25],
                conf,
                len(spec['peaks'])
            ))

    def _create_spectrum_plot(self, parent, filter_indices=None):
        """Create spectrum plot."""
        frame = ttk.LabelFrame(parent, text="Spectrum Viewer", padding=10)
        frame.pack(fill="both", expand=True, padx=5, pady=5)

        fig = Figure(figsize=(5, 3), dpi=100)
        ax = fig.add_subplot(111)

        # Determine axis labels
        if self.technique:
            if 'ftir' in self.technique or 'raman' in self.technique:
                xlabel = "Wavenumber (cm⁻¹)"
            else:
                xlabel = "Wavelength (nm)"
        else:
            xlabel = self.x_col if self.x_col else "X Axis"

        ylabel = self.y_col if self.y_col else "Intensity"

        ax.set_xlabel(xlabel)
        ax.set_ylabel(ylabel)
        ax.grid(True, linestyle=':', alpha=0.6)

        # Filter data based on selection
        if filter_indices is not None and hasattr(self, 'spectra_summary'):
            # Show only selected spectra
            colors = plt.cm.tab10(np.linspace(0, 1, len(filter_indices)))
            for idx, color in zip(filter_indices, colors):
                if idx < len(self.spectra_summary):
                    spec = self.spectra_summary[idx]
                    if 'x_data' in spec and 'y_data' in spec:
                        ax.plot(spec['x_data'], spec['y_data'],
                            color=color, linewidth=1.5, alpha=0.8,
                            label=f"{spec['id']}")
                    elif hasattr(self, 'x_values') and hasattr(self, 'y_values'):
                        # Try to filter by sample ID
                        sample_id = spec['id']
                        # This would need proper filtering logic
                        pass

            if len(filter_indices) <= 5:
                ax.legend(fontsize=8)
            ax.set_title(f"Spectra: {len(filter_indices)} selected")

        elif hasattr(self, 'x_values') and hasattr(self, 'y_values') and self.x_values and self.y_values:
            # Show all data
            ax.plot(self.x_values, self.y_values, 'b-', linewidth=1.5, alpha=0.7)

            # Mark peaks if available
            if self.peak_positions and self.peak_heights:
                ax.scatter(self.peak_positions, self.peak_heights,
                        c='red', s=30, zorder=5, alpha=0.7, label='Peaks')
                ax.legend()

            ax.set_title("Full Spectrum")
        else:
            ax.text(0.5, 0.5, "No spectrum data available",
                ha='center', va='center', transform=ax.transAxes, fontsize=12)

        fig.tight_layout()
        canvas = FigureCanvasTkAgg(fig, master=frame)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True)
        self.figures.append(canvas.figure)

        return frame

    def _create_peak_table(self, parent):
        """Create table of detected peaks for long format."""
        frame = ttk.LabelFrame(parent, text="Detected Peaks", padding=10)
        frame.pack(fill="x", padx=5, pady=5)

        cols = ["Position (cm⁻¹)", "Intensity", "Relative %"]
        tree = ttk.Treeview(frame, columns=cols, show="headings", height=5)

        for col in cols:
            tree.heading(col, text=col)
            tree.column(col, width=90, anchor="center")

        if self.peak_positions and self.peak_heights:
            max_height = max(self.peak_heights) if self.peak_heights else 1
            for pos, height in zip(self.peak_positions, self.peak_heights):
                rel = (height / max_height) * 100
                tree.insert("", "end", values=(
                    f"{pos:.1f}",
                    f"{height:.4g}",
                    f"{rel:.1f}%"
                ))
        else:
            tree.insert("", "end", values=("No peaks detected", "", ""))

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

        if self.data_format == 'long':
            self._find_peaks()

        # Update base sections
        super().refresh()

        # Clear existing custom UI from scrollable frame
        for widget in self.scrollable_frame.winfo_children():
            widget.destroy()

        # Rebuild custom UI
        self._add_custom_widgets()

        # Re-bind selection events
        self._bind_selection_events()
