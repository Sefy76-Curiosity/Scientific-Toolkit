"""
Literature Comparison Plugin for Basalt Provenance Toolkit v10.2+
FIND PUBLISHED SAMPLES SIMILAR TO YOURS - DYNAMIC, COMPACT, PROFESSIONAL

Author: Sefy Levy
License: CC BY-NC-SA 4.0
Version: 2.3 - Reference data is loaded by the user from CSV; none is built in
"""

PLUGIN_INFO = {
    "category": "software",
    "field": "Archaeology & Archaeometry",
    "id": "literature_comparison",
    "name": "Literature Comparison",
    "description": "Compare your basalt samples with published values you load from CSV",
    "icon": "📚",
    "version": "2.3",
    "requires": ["numpy"],
    "author": "Sefy Levy"
}

import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import csv
import math
from datetime import datetime

try:
    import numpy as np
    HAS_NUMPY = True
except ImportError:
    HAS_NUMPY = False

class LiteratureComparisonPlugin:
    """
    REDESIGNED v2.2 - COPY ALL, COLOR-CODED
    - No built-in reference values (see REFERENCE_DATABASE)
    - Added "Copy All Matches" button
    - Color-coded similarity (green >80%, orange 60-80%, red <60%)
    """

    # ============ REFERENCE DATA ============
    # None is built in: the former example sets could not be traced to any publication and were
    # removed. Load your own, typed or exported from the publications you trust (load_reference_csv).
    REFERENCE_DATABASE = {}

    # Element weightings based on discriminating power
    ELEMENT_WEIGHTS = {
        'Zr': 1.5,   # Best for mantle source discrimination
        'Nb': 1.5,   # Complementary to Zr
        'Cr': 1.3,   # Mantle depletion indicator
        'Ni': 1.3,   # Olivine fractionation
        'Ba': 1.0,   # Alteration sensitive - lower weight
        'Rb': 1.0,   # Alteration sensitive - lower weight
    }

    def __init__(self, main_app):
        """Initialize plugin with dynamic table support"""
        self.app = main_app
        self.REFERENCE_DATABASE = {}
        self.stats_label = None
        self.window = None
        self.comparison_results = []
        self.displayed_results = []
        self.current_sample_id = None
        self.current_sample_data = {}
        self.available_elements = []

        # UI elements - initialize to None
        self.preview_text = None
        self.results_tree = None
        self.sample_combo = None
        self.status_indicator = None
        self.result_count_label = None
        self.citation_preview = None

    def _get_sample_elements(self, sample):
        """SMART ELEMENT DETECTION - Works with ANY column naming convention"""
        elements = {}

        if not sample:
            return elements

        # Define all possible element patterns
        element_patterns = {
            'Zr': ['Zr', 'Zr_ppm', 'zr', 'zr_ppm', 'ZR', 'ZR_PPM', 'Zirconium'],
            'Nb': ['Nb', 'Nb_ppm', 'nb', 'nb_ppm', 'NB', 'NB_PPM', 'Niobium'],
            'Cr': ['Cr', 'Cr_ppm', 'cr', 'cr_ppm', 'CR', 'CR_PPM', 'Chromium'],
            'Ni': ['Ni', 'Ni_ppm', 'ni', 'ni_ppm', 'NI', 'NI_PPM', 'Nickel'],
            'Ba': ['Ba', 'Ba_ppm', 'ba', 'ba_ppm', 'BA', 'BA_PPM', 'Barium'],
            'Rb': ['Rb', 'Rb_ppm', 'rb', 'rb_ppm', 'RB', 'RB_PPM', 'Rubidium'],
            'Sr': ['Sr', 'Sr_ppm', 'sr', 'sr_ppm', 'SR', 'SR_PPM', 'Strontium'],
            'Y': ['Y', 'Y_ppm', 'y', 'y_ppm', 'Y', 'Y_PPM', 'Yttrium'],
        }

        for element, patterns in element_patterns.items():
            for pattern in patterns:
                if pattern in sample:
                    try:
                        val = float(sample.get(pattern, 0) or 0)
                        if val > 0:
                            elements[element] = val
                            break
                    except (ValueError, TypeError):
                        continue

        return elements

    def load_reference_csv(self, path):
        """Add reference samples from a CSV with columns Reference, Sample_ID, optional Source and
        DOI, and at least two of Zr, Nb, Cr, Ni, Ba, Rb (ppm). Returns the number of samples read."""
        loaded = {}
        with open(path, newline='', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            missing = {'Reference', 'Sample_ID'} - set(reader.fieldnames or [])
            if missing:
                raise ValueError("missing column(s): " + ", ".join(sorted(missing)))
            for row in reader:
                citation = (row.get('Reference') or '').strip()
                sample_id = (row.get('Sample_ID') or '').strip()
                values = {k: v for k, v in self._get_sample_elements(row).items() if k in self.ELEMENT_WEIGHTS}
                if not citation or not sample_id or len(values) < 2:
                    continue
                ref = loaded.setdefault(citation, {"citation": citation,
                                                   "doi": (row.get('DOI') or '').strip(), "samples": []})
                ref['samples'].append({"id": sample_id, "source": (row.get('Source') or '').strip(), **values})
        if not loaded:
            raise ValueError("no row has a Reference, a Sample_ID and two element values")
        self.REFERENCE_DATABASE.update(loaded)
        return sum(len(v['samples']) for v in loaded.values())

    def _load_reference_dialog(self):
        path = filedialog.askopenfilename(parent=self.window, title="Load reference samples (CSV)",
                                          filetypes=[("CSV", "*.csv"), ("All files", "*.*")])
        if not path:
            return
        try:
            count = self.load_reference_csv(path)
        except (OSError, ValueError, csv.Error) as e:
            messagebox.showerror("Reference CSV", str(e), parent=self.window)
            return
        self.stats_label.config(text=self._stats_text())
        self.citation_preview.config(text=f"Loaded {count} reference samples", fg="#27ae60")

    def _stats_text(self):
        samples = sum(len(v['samples']) for v in self.REFERENCE_DATABASE.values())
        return f"📊 {len(self.REFERENCE_DATABASE)} refs • {samples} samples"

    def open_literature_comparison_window(self):
        """Open the REDESIGNED compact literature comparison interface"""
        if not HAS_NUMPY:
            messagebox.showerror(
                "Missing Dependency",
                "Literature Comparison requires numpy:\n\n"
                "pip install numpy"
            )
            return

        if self.window and self.window.winfo_exists():
            self.window.lift()
            return

        # COMPACT DESIGN - 950x580 (slightly larger for more features)
        self.window = tk.Toplevel(self.app.root)
        self.window.title("📚 Literature Comparison v2.3")
        self.window.geometry("950x580")
        self.window.transient(self.app.root)

        self._create_compact_interface()
        self.window.lift()
        self.window.focus_force()

    def _create_compact_interface(self):
        """Create a SLEEK, COMPACT, dual-panel interface"""

        # ============ TOP BANNER ============
        header = tk.Frame(self.window, bg="#2c3e50", height=45)
        header.pack(fill=tk.X)
        header.pack_propagate(False)

        tk.Label(header, text="📚", font=("Arial", 18),
                bg="#2c3e50", fg="white").pack(side=tk.LEFT, padx=10)

        tk.Label(header, text="Literature Comparison",
                font=("Arial", 14, "bold"), bg="#2c3e50", fg="white").pack(side=tk.LEFT, padx=5)

        tk.Label(header, text="v2.3 • your reference data",
                font=("Arial", 8), bg="#2c3e50", fg="#bdc3c7").pack(side=tk.LEFT, padx=15)

        # Status indicator
        self.status_indicator = tk.Label(header, text="● READY",
                                        font=("Arial", 8, "bold"),
                                        bg="#2c3e50", fg="#2ecc71")
        self.status_indicator.pack(side=tk.RIGHT, padx=15)

        # ============ MAIN CONTENT ============
        main_paned = tk.PanedWindow(self.window, orient=tk.HORIZONTAL,
                                   sashwidth=4, sashrelief=tk.RAISED)
        main_paned.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)

        # ============ LEFT PANEL ============
        left_panel = tk.Frame(main_paned, bg="#ecf0f1", relief=tk.RAISED, borderwidth=1)
        main_paned.add(left_panel, width=350)

        # Sample selector
        sample_frame = tk.LabelFrame(left_panel, text="🎯 SELECT SAMPLE",
                                    font=("Arial", 9, "bold"),
                                    bg="#ecf0f1", padx=8, pady=6)
        sample_frame.pack(fill=tk.X, padx=8, pady=8)

        tk.Label(sample_frame, text="Your sample:",
                font=("Arial", 8), bg="#ecf0f1").pack(anchor=tk.W)

        combo_frame = tk.Frame(sample_frame, bg="#ecf0f1")
        combo_frame.pack(fill=tk.X, pady=4)

        sample_ids = [s.get('Sample_ID', f'Sample {i}')
                     for i, s in enumerate(self.app.samples)] if self.app.samples else []

        self.sample_combo = ttk.Combobox(combo_frame, values=sample_ids,
                                        state="readonly", font=("Arial", 9),
                                        width=32)
        self.sample_combo.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.sample_combo.bind('<<ComboboxSelected>>', self._on_sample_selected)

        tk.Button(combo_frame, text="↻", font=("Arial", 8, "bold"),
                 command=self._refresh_sample_list,
                 width=2, relief=tk.FLAT, bg="#bdc3c7").pack(side=tk.RIGHT, padx=2)

        # Sample preview
        preview_frame = tk.LabelFrame(left_panel, text="🔬 SAMPLE PREVIEW",
                                     font=("Arial", 9, "bold"),
                                     bg="#ecf0f1", padx=8, pady=6)
        preview_frame.pack(fill=tk.X, padx=8, pady=8)

        self.preview_text = tk.Text(preview_frame, height=5, width=35,
                                   font=("Consolas", 8), bg="#ffffff",
                                   relief=tk.FLAT, borderwidth=1,
                                   padx=6, pady=6)
        self.preview_text.pack(fill=tk.X)
        self.preview_text.config(state=tk.DISABLED)

        # Matching parameters
        param_frame = tk.LabelFrame(left_panel, text="⚙️ MATCHING",
                                   font=("Arial", 9, "bold"),
                                   bg="#ecf0f1", padx=8, pady=6)
        param_frame.pack(fill=tk.X, padx=8, pady=8)

        method_row = tk.Frame(param_frame, bg="#ecf0f1")
        method_row.pack(fill=tk.X, pady=2)

        tk.Label(method_row, text="Method:", font=("Arial", 8, "bold"),
                bg="#ecf0f1").pack(side=tk.LEFT, padx=2)

        self.method = tk.StringVar(value="weighted")

        tk.Radiobutton(method_row, text="⚡ Weighted", variable=self.method,
                      value="weighted", font=("Arial", 8), bg="#ecf0f1").pack(side=tk.LEFT, padx=5)
        tk.Radiobutton(method_row, text="📏 Euclidean", variable=self.method,
                      value="euclidean", font=("Arial", 8), bg="#ecf0f1").pack(side=tk.LEFT, padx=5)

        limit_row = tk.Frame(param_frame, bg="#ecf0f1")
        limit_row.pack(fill=tk.X, pady=2)

        tk.Label(limit_row, text="Show top:", font=("Arial", 8, "bold"),
                bg="#ecf0f1").pack(side=tk.LEFT, padx=2)

        self.limit_var = tk.StringVar(value="10")
        limit_combo = ttk.Combobox(limit_row, values=['5', '10', '15', '20', 'All'],
                                  textvariable=self.limit_var, width=6, state="readonly")
        limit_combo.pack(side=tk.LEFT, padx=5)

        # SEARCH BUTTON
        tk.Button(left_panel, text="🔍 FIND SIMILAR SAMPLES",
                 command=self._find_similar,
                 bg="#3498db", fg="white",
                 font=("Arial", 11, "bold"),
                 height=2, relief=tk.RAISED,
                 borderwidth=2).pack(fill=tk.X, padx=8, pady=8)

        # ============ RIGHT PANEL ============
        right_panel = tk.Frame(main_paned, bg="white", relief=tk.RAISED, borderwidth=1)
        main_paned.add(right_panel, width=550)

        # Results header
        result_header = tk.Frame(right_panel, bg="#34495e", height=32)
        result_header.pack(fill=tk.X)
        result_header.pack_propagate(False)

        tk.Label(result_header, text="📋 MATCHING RESULTS",
                font=("Arial", 10, "bold"), bg="#34495e", fg="white").pack(side=tk.LEFT, padx=10)

        self.result_count_label = tk.Label(result_header, text="0 matches",
                                          font=("Arial", 9), bg="#34495e", fg="#bdc3c7")
        self.result_count_label.pack(side=tk.RIGHT, padx=10)

        # Results tree
        tree_container = tk.Frame(right_panel)
        tree_container.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)

        scrollbar = ttk.Scrollbar(tree_container)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        self.results_tree = ttk.Treeview(tree_container,
                                        columns=('Rank', 'Reference', 'Sample', 'Similarity'),
                                        show='headings',
                                        height=16,
                                        yscrollcommand=scrollbar.set)
        scrollbar.config(command=self.results_tree.yview)

        # Configure columns
        self.results_tree.heading('Rank', text='#')
        self.results_tree.heading('Reference', text='Reference')
        self.results_tree.heading('Sample', text='Sample ID')
        self.results_tree.heading('Similarity', text='Match')

        self.results_tree.column('Rank', width=35, anchor='center')
        self.results_tree.column('Reference', width=160, anchor='w')
        self.results_tree.column('Sample', width=100, anchor='w')
        self.results_tree.column('Similarity', width=90, anchor='center')

        self.results_tree.pack(fill=tk.BOTH, expand=True)

        # Configure similarity tags for color coding
        self.results_tree.tag_configure('high_sim', foreground='#27ae60')  # Green
        self.results_tree.tag_configure('medium_sim', foreground='#e67e22')  # Orange
        self.results_tree.tag_configure('low_sim', foreground='#e74c3c')  # Red

        # Bind events
        self.results_tree.bind('<ButtonRelease-1>', self._on_result_selected)
        self.results_tree.bind('<Double-Button-1>', self._show_citation_dialog)

        # ============ ACTION BAR ============
        action_bar = tk.Frame(self.window, bg="#ecf0f1", height=45)
        action_bar.pack(fill=tk.X, side=tk.BOTTOM)
        action_bar.pack_propagate(False)

        # Left side - citation preview
        self.citation_preview = tk.Label(action_bar, text="Select a match to see citation",
                                        font=("Arial", 8, "italic"),
                                        bg="#ecf0f1", fg="#7f8c8d")
        self.citation_preview.pack(side=tk.LEFT, padx=10)

        # Database stats
        self.stats_label = tk.Label(action_bar, text=self._stats_text(),
                                    font=("Arial", 7), bg="#ecf0f1", fg="#95a5a6")
        self.stats_label.pack(side=tk.LEFT, padx=20)

        # Right side - action buttons
        btn_frame = tk.Frame(action_bar, bg="#ecf0f1")
        btn_frame.pack(side=tk.RIGHT, padx=10)

        tk.Button(btn_frame, text="📂 Load CSV",
                 command=self._load_reference_dialog,
                 font=("Arial", 8), bg="#34495e", fg="white",
                 padx=8, pady=2).pack(side=tk.LEFT, padx=2)

        # NEW: Copy All Matches button
        tk.Button(btn_frame, text="📋 Copy All",
                 command=self._copy_all_matches,
                 font=("Arial", 8), bg="#3498db", fg="white",
                 padx=10, pady=2).pack(side=tk.LEFT, padx=2)

        tk.Button(btn_frame, text="📋 Copy Citation",
                 command=self._copy_citation,
                 font=("Arial", 8), bg="#27ae60", fg="white",
                 padx=8, pady=2).pack(side=tk.LEFT, padx=2)

        tk.Button(btn_frame, text="📊 Compare",
                 command=self._show_comparison_dialog,
                 font=("Arial", 8), bg="#e67e22", fg="white",
                 padx=8, pady=2).pack(side=tk.LEFT, padx=2)

        tk.Button(btn_frame, text="✗ Close",
                 command=self.window.destroy,
                 font=("Arial", 8), bg="#95a5a6", fg="white",
                 padx=8, pady=2).pack(side=tk.LEFT, padx=2)

        # Initial preview update
        if self.app.samples and self.sample_combo.get():
            self._update_sample_preview()

    def _refresh_sample_list(self):
        """Refresh the sample dropdown"""
        if self.app.samples:
            sample_ids = [s.get('Sample_ID', f'Sample {i}')
                         for i, s in enumerate(self.app.samples)]
            self.sample_combo['values'] = sample_ids
            if sample_ids:
                self.sample_combo.current(0)
                self._on_sample_selected()

    def _on_sample_selected(self, event=None):
        """Update preview when sample is selected"""
        if self.preview_text:
            self._update_sample_preview()

        # Clear previous results
        if self.results_tree:
            for item in self.results_tree.get_children():
                self.results_tree.delete(item)
        if self.result_count_label:
            self.result_count_label.config(text="0 matches")
        if self.citation_preview:
            self.citation_preview.config(text="Select a match to see citation")

    def _update_sample_preview(self):
        """Update the sample preview panel"""
        if not self.app.samples or not self.sample_combo or self.sample_combo.current() < 0:
            return

        idx = self.sample_combo.current()
        sample = self.app.samples[idx]

        sample_id = sample.get('Sample_ID', f'Sample {idx}')
        elements = self._get_sample_elements(sample)

        preview = f"ID: {sample_id}\n"

        classification = sample.get('Final_Classification',
                                   sample.get('Auto_Classification', 'Not classified'))
        preview += f"Class: {str(classification)[:20]}\n"

        elem_str = []
        for elem in ['Zr', 'Nb', 'Cr', 'Ni']:
            if elem in elements:
                elem_str.append(f"{elem}={elements[elem]:.0f}")

        if elem_str:
            preview += f"Data: {'  '.join(elem_str)}"

        if self.preview_text:
            self.preview_text.config(state=tk.NORMAL)
            self.preview_text.delete(1.0, tk.END)
            self.preview_text.insert(1.0, preview)
            self.preview_text.config(state=tk.DISABLED)

        self.current_sample_id = sample_id
        self.current_sample_data = elements

    def _find_similar(self):
        """Find similar samples among the loaded reference samples"""
        if not self.app.samples or not self.sample_combo or self.sample_combo.current() < 0:
            messagebox.showwarning("No Data", "Please select a sample first")
            return

        idx = self.sample_combo.current()
        sample = self.app.samples[idx]

        sample_data = self._get_sample_elements(sample)

        if len(sample_data) < 2:
            messagebox.showwarning("Insufficient Data",
                                 "Selected sample needs at least Zr, Nb, Cr, or Ni data")
            return

        if not self.REFERENCE_DATABASE:
            messagebox.showwarning("No Reference Data",
                                   "No reference samples are built in. Load your own with 'Load CSV'\n"
                                   "(columns: Reference, Sample_ID, Source, DOI, Zr, Nb, Cr, Ni, Ba, Rb).")
            return

        # Update status
        if self.status_indicator:
            self.status_indicator.config(text="● MATCHING...", fg="#f39c12")
        self.window.update()

        # Compare with all loaded reference samples
        comparisons = []

        for ref_key, ref_data in self.REFERENCE_DATABASE.items():
            for ref_sample in ref_data['samples']:
                distance = self._calculate_distance_fast(sample_data, ref_sample)
                if distance == 999:  # no element in common
                    continue

                # Convert distance to similarity percentage
                similarity = max(0, 100 - distance)

                comparisons.append({
                    'reference_key': ref_key,
                    'citation': ref_data['citation'],
                    'doi': ref_data.get('doi', ''),
                    'sample_id': ref_sample['id'],
                    'source': ref_sample['source'],
                    'ref_data': ref_sample,
                    'distance': distance,
                    'similarity': similarity
                })

        # Sort by similarity
        comparisons.sort(key=lambda x: x['similarity'], reverse=True)
        self.comparison_results = comparisons

        # Apply limit
        limit_val = self.limit_var.get()
        if limit_val != 'All':
            limit = int(limit_val)
            display_results = comparisons[:limit]
        else:
            display_results = comparisons

        # Display results with color coding
        self._display_results_fast(display_results)

        # Update status
        if self.status_indicator:
            self.status_indicator.config(text="● READY", fg="#2ecc71")
        if self.result_count_label:
            self.result_count_label.config(text=f"{len(comparisons)} matches")

    def _calculate_distance_fast(self, sample1, sample2):
        """OPTIMIZED distance calculation"""
        common_elements = set(sample1.keys()) & {k for k in sample2.keys()
                                                if isinstance(k, str) and k in self.ELEMENT_WEIGHTS}

        if not common_elements:
            return 999

        sum_sq = 0
        weight_sum = 0

        for elem in common_elements:
            val1 = sample1.get(elem, 0)
            val2 = sample2.get(elem, 0)

            if val1 > 0 and val2 > 0:
                weight = self.ELEMENT_WEIGHTS.get(elem, 1.0) if self.method.get() == "weighted" else 1.0

                max_val = max(val1, val2)
                if max_val > 0:
                    diff = (val1 - val2) / max_val
                    sum_sq += weight * (diff * 100) ** 2
                    weight_sum += weight

        if weight_sum == 0:
            return 999

        return math.sqrt(sum_sq / weight_sum)

    def _display_results_fast(self, results):
        """Display results with COLOR-CODED similarity"""
        if not self.results_tree:
            return

        # Clear tree
        for item in self.results_tree.get_children():
            self.results_tree.delete(item)

        # Batch insert
        for i, result in enumerate(results, 1):
            ref_short = result['reference_key'].replace('_', ' ').title()
            if len(ref_short) > 20:
                ref_short = ref_short[:18] + '…'

            sim = result['similarity']
            sim_str = f"{sim:.0f}%"

            item_id = self.results_tree.insert('', tk.END, values=(
                i,
                ref_short,
                result['sample_id'],
                sim_str
            ))

            # ============ COLOR CODING ============
            if sim >= 80:
                self.results_tree.item(item_id, tags=('high_sim',))
            elif sim >= 60:
                self.results_tree.item(item_id, tags=('medium_sim',))
            else:
                self.results_tree.item(item_id, tags=('low_sim',))

            # Store index
            self.results_tree.item(item_id, tags=self.results_tree.item(item_id, 'tags') + (str(i-1),))

        self.displayed_results = results

    def _copy_all_matches(self):
        """NEW: Copy all displayed matches to clipboard as formatted table"""
        if not self.displayed_results:
            messagebox.showwarning("No Results", "No matches to copy")
            return

        # Build formatted table
        lines = []
        lines.append("📚 LITERATURE COMPARISON RESULTS")
        lines.append(f"Sample: {self.current_sample_id}")
        lines.append(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
        lines.append("=" * 80)
        lines.append(f"{'Rank':<4} {'Similarity':<10} {'Reference':<25} {'Sample ID':<12} {'Source':<25}")
        lines.append("-" * 80)

        for i, result in enumerate(self.displayed_results, 1):
            sim = f"{result['similarity']:.0f}%"
            ref = result['reference_key'].replace('_', ' ').title()[:23]
            sample = result['sample_id']
            source = result['source'][:23]

            lines.append(f"{i:<4} {sim:<10} {ref:<25} {sample:<12} {source:<25}")

        lines.append("=" * 80)
        lines.append(f"Total matches: {len(self.displayed_results)}")

        # Add citation info
        lines.append("\n📖 REFERENCES:")
        refs_added = set()
        for result in self.displayed_results:
            if result['citation'] not in refs_added:
                lines.append(f"• {result['citation']}")
                if result['doi']:
                    lines.append(f"  DOI: {result['doi']}")
                refs_added.add(result['citation'])

        full_text = "\n".join(lines)

        # Copy to clipboard
        self.window.clipboard_clear()
        self.window.clipboard_append(full_text)

        # Feedback
        self.citation_preview.config(text=f"✓ Copied {len(self.displayed_results)} matches to clipboard!",
                                    fg="#27ae60")
        self.window.after(3000, lambda: self.citation_preview.config(
            text="Select a match to see citation", fg="#7f8c8d"))

        messagebox.showinfo("Copied",
                          f"✓ {len(self.displayed_results)} matches copied to clipboard!\n\n"
                          f"Formatted table with references ready to paste.")

    def _on_result_selected(self, event):
        """Show citation preview when result is selected"""
        if not self.results_tree or not self.citation_preview or not self.displayed_results:
            return

        selection = self.results_tree.selection()
        if not selection:
            return

        item = selection[0]
        tags = self.results_tree.item(item, 'tags')

        if tags and self.displayed_results:
            # Find the index tag (last one)
            idx_tag = None
            for tag in tags:
                try:
                    idx_tag = int(tag)
                    break
                except:
                    continue

            if idx_tag is not None and idx_tag < len(self.displayed_results):
                result = self.displayed_results[idx_tag]
                preview = f"{result['citation']} — Sample {result['sample_id']}"
                self.citation_preview.config(text=preview[:70] + "…" if len(preview) > 70 else preview,
                                           fg="#2c3e50", font=("Arial", 8, "normal"))

    def _show_citation_dialog(self, event):
        """Show full citation in dialog"""
        if not self.results_tree or not self.displayed_results:
            return

        selection = self.results_tree.selection()
        if not selection:
            return

        item = selection[0]
        tags = self.results_tree.item(item, 'tags')

        if tags and self.displayed_results:
            idx_tag = None
            for tag in tags:
                try:
                    idx_tag = int(tag)
                    break
                except:
                    continue

            if idx_tag is not None and idx_tag < len(self.displayed_results):
                result = self.displayed_results[idx_tag]

                dialog = tk.Toplevel(self.window)
                dialog.title("📚 Full Citation")
                dialog.geometry("550x350")
                dialog.transient(self.window)

                frame = tk.Frame(dialog, padx=20, pady=20)
                frame.pack(fill=tk.BOTH, expand=True)

                tk.Label(frame, text="📖 Reference",
                        font=("Arial", 12, "bold")).pack(anchor=tk.W)

                text = tk.Text(frame, height=8, wrap=tk.WORD,
                              font=("Arial", 10), bg="#f8f9fa")
                text.pack(fill=tk.BOTH, expand=True, pady=10)

                # Color-coded similarity
                sim_color = "#27ae60" if result['similarity'] >= 80 else "#e67e22" if result['similarity'] >= 60 else "#e74c3c"

                citation = f"{result['citation']}\n\n"
                if result['doi']:
                    citation += f"DOI: {result['doi']}\n"
                citation += f"Sample: {result['sample_id']} ({result['source']})\n"
                citation += f"Similarity: "

                text.insert('1.0', citation)
                text.insert('end', f"{result['similarity']:.1f}%", ('sim',))
                text.insert('end', "\n\nElement comparison:\n")

                # Configure tag for colored similarity
                text.tag_configure('sim', foreground=sim_color, font=("Arial", 10, "bold"))

                # Add element comparison
                for elem in ['Zr', 'Nb', 'Cr', 'Ni', 'Ba', 'Rb']:
                    if elem in self.current_sample_data and elem in result['ref_data']:
                        your_val = self.current_sample_data[elem]
                        ref_val = result['ref_data'][elem]
                        diff = your_val - ref_val
                        diff_pct = (diff / ref_val) * 100 if ref_val != 0 else 0

                        diff_color = "green" if abs(diff_pct) < 15 else "orange" if abs(diff_pct) < 30 else "red"
                        line = f"  {elem}: {your_val:.0f} vs {ref_val:.0f} ppm ({diff:+.0f}, {diff_pct:+.0f}%)\n"

                        text.insert('end', line)

                text.config(state=tk.DISABLED)

                btn_frame = tk.Frame(frame)
                btn_frame.pack(fill=tk.X, pady=10)

                tk.Button(btn_frame, text="📋 Copy",
                         command=lambda: self._copy_citation_text(citation + f"Similarity: {result['similarity']:.1f}%", dialog),
                         bg="#27ae60", fg="white", width=10).pack(side=tk.LEFT, padx=5)

                tk.Button(btn_frame, text="Close",
                         command=dialog.destroy, width=10).pack(side=tk.LEFT, padx=5)

    def _copy_citation(self):
        """Copy citation of selected result"""
        if not self.results_tree or not self.displayed_results or not self.citation_preview:
            return

        selection = self.results_tree.selection()
        if not selection:
            messagebox.showwarning("No Selection", "Please select a result first")
            return

        item = selection[0]
        tags = self.results_tree.item(item, 'tags')

        if tags and self.displayed_results:
            idx_tag = None
            for tag in tags:
                try:
                    idx_tag = int(tag)
                    break
                except:
                    continue

            if idx_tag is not None and idx_tag < len(self.displayed_results):
                result = self.displayed_results[idx_tag]

                citation = f"{result['citation']}. Sample {result['sample_id']} ({result['source']}). "
                if result['doi']:
                    citation += f"DOI: {result['doi']}"

                self.window.clipboard_clear()
                self.window.clipboard_append(citation)

                # Flash feedback
                self.citation_preview.config(text="✓ Copied to clipboard!", fg="#27ae60")
                self.window.after(2000, lambda: self.citation_preview.config(
                    text=f"{result['citation'][:50]}…", fg="#2c3e50"))

    def _copy_citation_text(self, citation, dialog):
        """Copy citation text to clipboard"""
        self.window.clipboard_clear()
        self.window.clipboard_append(citation)

        msg = tk.Label(dialog, text="✓ Copied!", fg="green", font=("Arial", 9, "bold"))
        msg.place(relx=0.5, rely=0.9, anchor=tk.CENTER)
        dialog.after(1500, msg.destroy)

    def _show_comparison_dialog(self):
        """Show detailed comparison dialog"""
        if not self.results_tree or not self.displayed_results:
            return

        selection = self.results_tree.selection()
        if not selection:
            messagebox.showwarning("No Selection", "Please select a result first")
            return

        item = selection[0]
        tags = self.results_tree.item(item, 'tags')

        if tags and self.displayed_results:
            idx_tag = None
            for tag in tags:
                try:
                    idx_tag = int(tag)
                    break
                except:
                    continue

            if idx_tag is not None and idx_tag < len(self.displayed_results):
                result = self.displayed_results[idx_tag]

                dialog = tk.Toplevel(self.window)
                dialog.title(f"📊 Comparison: {self.current_sample_id} vs {result['sample_id']}")
                dialog.geometry("500x400")
                dialog.transient(self.window)

                frame = tk.Frame(dialog, padx=20, pady=20)
                frame.pack(fill=tk.BOTH, expand=True)

                # Header with color-coded similarity
                sim_color = "#27ae60" if result['similarity'] >= 80 else "#e67e22" if result['similarity'] >= 60 else "#e74c3c"

                tk.Label(frame, text="Element Comparison",
                        font=("Arial", 12, "bold")).pack(anchor=tk.W, pady=(0, 5))

                tk.Label(frame, text=f"Overall Similarity: {result['similarity']:.1f}%",
                        font=("Arial", 11, "bold"),
                        fg=sim_color).pack(anchor=tk.W, pady=(0, 15))

                # Comparison table
                table = tk.Frame(frame)
                table.pack(fill=tk.BOTH, expand=True)

                # Headers
                tk.Label(table, text="Element", font=("Arial", 10, "bold"),
                        width=10).grid(row=0, column=0, padx=5, pady=5)
                tk.Label(table, text="Your Sample", font=("Arial", 10, "bold"),
                        width=15).grid(row=0, column=1, padx=5, pady=5)
                tk.Label(table, text="Literature", font=("Arial", 10, "bold"),
                        width=15).grid(row=0, column=2, padx=5, pady=5)
                tk.Label(table, text="Diff", font=("Arial", 10, "bold"),
                        width=12).grid(row=0, column=3, padx=5, pady=5)

                elements = ['Zr', 'Nb', 'Cr', 'Ni', 'Ba', 'Rb']
                row = 1
                for elem in elements:
                    your_val = self.current_sample_data.get(elem)
                    ref_val = result['ref_data'].get(elem)

                    if your_val and ref_val:
                        diff = your_val - ref_val
                        diff_pct = (diff / ref_val) * 100 if ref_val != 0 else 0

                        tk.Label(table, text=elem, font=("Arial", 9),
                                width=10).grid(row=row, column=0, padx=5, pady=2)
                        tk.Label(table, text=f"{your_val:.0f}", font=("Arial", 9),
                                width=15).grid(row=row, column=1, padx=5, pady=2)
                        tk.Label(table, text=f"{ref_val:.0f}", font=("Arial", 9),
                                width=15).grid(row=row, column=2, padx=5, pady=2)

                        diff_color = "green" if abs(diff_pct) < 15 else "orange" if abs(diff_pct) < 30 else "red"
                        diff_text = f"{diff:+.0f} ({diff_pct:+.0f}%)"
                        tk.Label(table, text=diff_text, font=("Arial", 9),
                                fg=diff_color, width=12).grid(row=row, column=3, padx=5, pady=2)

                        row += 1

                tk.Button(frame, text="Close", command=dialog.destroy,
                         width=15).pack(pady=15)

def setup_plugin(main_app):
    plugin = LiteratureComparisonPlugin(main_app)  # ← CORRECT CLASS NAME
    return plugin
