"""
Right Panel - 10% width, Classification Hub
Redesigned with compact top controls and full-height HUD
Now supports "Run All Schemes" via dropdown option.
Fully converted to ttkbootstrap
"""

import tkinter as tk
from tkinter import messagebox
import ttkbootstrap as ttk
from ttkbootstrap.constants import *
from collections import Counter
import json
from pathlib import Path
from .all_schemes_detail_dialog import AllSchemesDetailDialog
from . import row_style
from engines.name_sort import name_sort_key

class RightPanel:
    def __init__(self, parent, app):
        self.app = app
        self.frame = ttk.Frame(parent, bootstyle="dark")

        # UI elements (will be created in _build_ui)
        self.hud_tree = None

        # HUD sort state
        self.hud_headings = {
            "ID": "ID",
            "Class": "Classification",
            "Conf": "Conf",
            "Flag": "🚩"
        }
        self.hud_sort_column = None
        self.hud_sort_reverse = False

        self.scheme_var = tk.StringVar()
        self.protocol_var = tk.StringVar()
        self.run_target = tk.StringVar(value="all")
        self.scheme_list = []
        self.protocol_list = []
        self.sorted_indices = None
        self.is_sorted = False
        self.classification_results = []

        self.all_results = None
        self.all_derived_fields = None
        self.all_mode = False
        self.all_schemes_list = []
        self._selected_rows = set()
        # Guard flag to prevent infinite sync loops between center <-> right
        self._is_syncing_selection = False

        # Build the UI
        self._build_ui()
        self.hud_tree.bind("<Button-1>", self._on_hud_header_click)
        self.hud_tree.bind("<<TreeviewSelect>>", self._on_hud_select)
        self._refresh_results_cache()

    def _on_hud_header_click(self, event):
        region = self.hud_tree.identify("region", event.x, event.y)
        if region == "heading":
            column = self.hud_tree.identify_column(event.x)
            col_index = int(column[1:]) - 1
            col_name = list(self.hud_headings.keys())[col_index]
            self._sort_by_hud_column(col_name)

    def _sort_by_hud_column(self, col_name):
        if self.hud_sort_column == col_name:
            self.hud_sort_reverse = not self.hud_sort_reverse
        else:
            self.hud_sort_column = col_name
            self.hud_sort_reverse = False

        all_samples = self.app.data_hub.get_all()
        if not all_samples:
            return

        total = len(all_samples)

        def get_key(idx):
            sample = all_samples[idx]

            if col_name == "ID":
                return sample.get('Sample_ID', '')

            elif col_name == "Class":
                if self.all_mode and self.all_results and self.all_results[idx]:
                    best, _c, _n = row_style.summarize_results(self.all_results[idx])
                    return best or "UNCLASSIFIED"
                else:
                    if idx < len(self.classification_results) and self.classification_results[idx]:
                        return self.classification_results[idx].get('classification', 'UNCLASSIFIED')
                    return 'UNCLASSIFIED'

            elif col_name == "Conf":
                if self.all_mode and self.all_results and self.all_results[idx]:
                    return row_style.summarize_results(self.all_results[idx])[1]
                else:
                    if idx < len(self.classification_results) and self.classification_results[idx]:
                        return self.classification_results[idx].get('confidence', 0.0)
                    return 0.0

            elif col_name == "Flag":
                if self.all_mode and self.all_results and self.all_results[idx]:
                    return row_style.summarize_results(self.all_results[idx])[2]
                else:
                    if idx < len(self.classification_results) and self.classification_results[idx]:
                        return 1 if self.classification_results[idx].get('flag_for_review', False) else 0
                    return 0

        indexed = list(range(total))
        indexed.sort(key=get_key, reverse=self.hud_sort_reverse)

        self.app.center.sorted_indices = indexed
        self.app.center.sort_column = None
        self.app.center.sort_reverse = False
        self.app.center._update_header_indicators()
        self.app.center._refresh()

        self._update_hud()
        self._update_hud_header_indicators()

    def _update_hud_header_indicators(self):
        for i, col_name in enumerate(self.hud_headings.keys(), start=1):
            base = self.hud_headings[col_name]
            if col_name == self.hud_sort_column:
                arrow = " ↑" if not self.hud_sort_reverse else " ↓"
                self.hud_tree.heading(f"#{i}", text=base + arrow)
            else:
                self.hud_tree.heading(f"#{i}", text=base)

    def _build_ui(self):
        """Build right panel with compact top and full-height HUD"""
        # ============ ENGINE FRAME ============
        self.engine_frame = ttk.Frame(self.frame, bootstyle="dark")
        self.engine_frame.pack(fill=tk.X, padx=1, pady=1)

        self.refresh_for_engine(getattr(self.app, 'current_engine_name', 'classification'))

        # ============ RUN OPTIONS ============
        self.row2_frame = ttk.Frame(self.frame, bootstyle="dark")
        self.row2_frame.pack(fill=tk.X, padx=1, pady=1)

        self.all_rows_radio = ttk.Radiobutton(
            self.row2_frame,
            text="All Rows",
            variable=self.run_target,
            value="all",
            bootstyle="primary-toolbutton"
        )
        self.all_rows_radio.pack(side=tk.LEFT, padx=2)

        self.selected_radio = ttk.Radiobutton(
            self.row2_frame,
            text="Selected",
            variable=self.run_target,
            value="selected",
            bootstyle="primary-toolbutton"
        )
        self.selected_radio.pack(side=tk.LEFT, padx=2)

        # Manual access to the specialised field panels (also works after
        # "← Back", "No" or "Never", when the automatic offer is not shown).
        self.panels_btn = ttk.Menubutton(
            self.row2_frame, text="🔬 Panels ▾", bootstyle="secondary-outline")
        self.panels_menu = tk.Menu(
            self.panels_btn, tearoff=0, postcommand=self._rebuild_panels_menu)
        self.panels_btn["menu"] = self.panels_menu
        self.panels_btn.pack(side=tk.RIGHT, padx=2)

        # ============ HUD ============
        self.hud_frame = ttk.Frame(self.frame, bootstyle="dark")
        self.hud_frame.pack(fill=tk.BOTH, expand=True, padx=1, pady=1)

        tree_frame = ttk.Frame(self.hud_frame, bootstyle="dark")
        tree_frame.pack(fill=tk.BOTH, expand=True)

        self.hud_tree = ttk.Treeview(
            tree_frame,
            columns=("ID", "Class", "Conf", "Flag"),
            show='headings',
            height=1,
            bootstyle="dark"
        )

        self.hud_tree.heading("ID", text="ID")
        self.hud_tree.heading("Class", text="Classification")
        self.hud_tree.heading("Conf", text="Conf")
        self.hud_tree.heading("Flag", text="🚩")

        self.hud_tree.column("ID", width=60, anchor="center")
        self.hud_tree.column("Class", width=150, anchor="w")
        self.hud_tree.column("Conf", width=45, anchor="center")
        self.hud_tree.column("Flag", width=30, anchor="center")

        vsb = ttk.Scrollbar(
            tree_frame,
            orient="vertical",
            command=self._on_hud_scroll,
            bootstyle="dark-round"
        )
        hsb = ttk.Scrollbar(
            tree_frame,
            orient="horizontal",
            command=self.hud_tree.xview,
            bootstyle="dark-round"
        )
        self.hud_tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)

        self.hud_tree.bind("<MouseWheel>", self._on_hud_mousewheel)
        self.hud_tree.bind("<Button-4>", self._on_hud_mousewheel)
        self.hud_tree.bind("<Button-5>", self._on_hud_mousewheel)
        self.hud_tree.bind("<Double-1>", self._on_hud_double_click)

        self.hud_tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")

        tree_frame.grid_rowconfigure(0, weight=1)
        tree_frame.grid_columnconfigure(0, weight=1)

        self._configure_hud_colors()

    def update_hud_with_sort(self, sorted_indices, is_sorted):
        self.sorted_indices = sorted_indices
        self.is_sorted = is_sorted

        self.hud_sort_column = None
        self.hud_sort_reverse = False
        self._update_hud_header_indicators()
        self._update_hud()

    # ============ ENGINE SWITCHING ============

    def refresh_for_engine(self, engine_type):
        """Switch UI based on engine type"""
        for widget in self.engine_frame.winfo_children():
            widget.destroy()

        if engine_type == 'protocol':
            self.protocol_combo = ttk.Combobox(
                self.engine_frame,
                textvariable=self.protocol_var,
                state="readonly",
                width=15,
                bootstyle="light"
            )
            self.protocol_combo.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 2))

            self.run_protocol_btn = ttk.Button(
                self.engine_frame,
                text="Run",
                width=6,
                command=self._run_protocol,
                bootstyle="primary"
            )
            self.run_protocol_btn.pack(side=tk.RIGHT)

            self._refresh_protocols()
        else:
            self.scheme_combo = ttk.Combobox(
                self.engine_frame,
                textvariable=self.scheme_var,
                state="readonly",
                width=15,
                bootstyle="light"
            )
            self.scheme_combo.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 2))

            self.apply_btn = ttk.Button(
                self.engine_frame,
                text="Apply",
                width=6,
                command=self._run_classification,
                bootstyle="primary"
            )
            self.apply_btn.pack(side=tk.RIGHT)

            self._refresh_schemes()

    def _refresh_protocols(self):
        """Refresh protocol dropdown"""
        if not hasattr(self.app, 'protocol_engine') or self.app.protocol_engine is None:
            self.protocol_combo['values'] = ["⚠️ Protocol engine not found"]
            self.protocol_combo.set("⚠️ Protocol engine not found")
            return

        try:
            self.protocol_list = []
            protocol_items = []

            named = []
            for pid, protocol_data in self.app.protocol_engine.protocols.items():
                display_name = protocol_data.get('protocol_name', protocol_data.get('name', pid))
                icon = protocol_data.get('icon', '📋')
                named.append((name_sort_key(display_name), f"{icon} {display_name}", pid))
            for _key, display, pid in sorted(named, key=lambda t: t[0]):      # by name, not by icon
                self.protocol_list.append((display, pid))
                protocol_items.append(display)

            if self.protocol_list:
                self.protocol_list.insert(0, ("🔁 Run All Protocols", "__ALL__"))

            if protocol_items:
                self.protocol_combo['values'] = [p[0] for p in self.protocol_list]
                self.protocol_combo.current(0)
            else:
                self.protocol_combo['values'] = ["No protocols found"]
                self.protocol_combo.set("No protocols found")

        except Exception as e:
            self.protocol_combo['values'] = ["Error loading protocols"]
            self.protocol_combo.set("Error loading protocols")

    def _run_protocol(self):
        """Run selected protocol."""
        if not hasattr(self.app, 'protocol_engine') or self.app.protocol_engine is None:
            messagebox.showerror("Error", "Protocol engine not available", parent=self.app.root)
            return

        # Get selected protocol from dropdown by index
        protocol_index = self.protocol_combo.current()
        if protocol_index is None or protocol_index < 0:
            messagebox.showwarning("No Protocol", "Please select a protocol first", parent=self.app.root)
            return

        # Find the protocol ID from the dropdown index
        if protocol_index >= len(self.protocol_list):
            messagebox.showerror("Error", "Invalid protocol selection", parent=self.app.root)
            return
        protocol_id = self.protocol_list[protocol_index][1]
        protocol_display = self.protocol_list[protocol_index][0]

        # Get samples to run protocol on
        samples = self.app.data_hub.get_all()
        if not samples:
            messagebox.showwarning("No Data", "No samples loaded", parent=self.app.root)
            return

        if protocol_id == "__ALL__":
            self._run_all_protocols(samples)
            return

        total = len(samples)
        self.app.center.show_progress('protocol', 0, total, f"Running {protocol_display}...")

        try:
            # Run protocol via protocol engine
            # Note: run_protocol signature is run_protocol(samples, protocol_id)
            results = self.app.protocol_engine.run_protocol(samples, protocol_id)

            processed = 0
            for result in results:
                processed += 1
                self.app.center.show_progress('protocol', processed, total,
                                              f"Completed {processed}/{total} samples")

            self.app.center.show_operation_complete('protocol',
                                                    f"Protocol '{protocol_display}' completed on {processed} samples")
            messagebox.showinfo("Protocol Complete",
                                f"Protocol '{protocol_display}' completed successfully on {processed} samples.",
                                parent=self.app.root)

        except Exception as e:
            self.app.center.show_error('protocol', str(e)[:50])
            messagebox.showerror("Protocol Error", f"Failed to run protocol: {e}", parent=self.app.root)

    def _run_all_protocols(self, samples):
        """Run every loaded protocol, one after the other, on all samples.

        Each protocol writes its own output columns into the rows, so a protocol that does not apply to the
        data (missing fields) simply adds its own 'not recorded' / review results. A failing protocol is
        reported and does not stop the others.
        """
        protocols = [(d, pid) for d, pid in self.protocol_list if pid != "__ALL__"]
        total = len(protocols)
        done, failed = [], []
        for i, (display, pid) in enumerate(protocols):
            self.app.center.show_progress('protocol', i, total, f"Running {display} ({i + 1}/{total})...")
            try:
                self.app.protocol_engine.run_protocol(samples, pid)
                done.append(display)
            except Exception as e:
                failed.append((display, str(e)[:120]))
            try:
                self.app.root.update_idletasks()
            except Exception:
                pass
        try:
            self.app.center._refresh()
        except Exception:
            pass
        self.app.center.show_operation_complete('protocol', f"Ran {len(done)}/{total} protocols on {len(samples)} samples")
        msg = f"Ran {len(done)} of {total} protocols on {len(samples)} samples."
        if failed:
            msg += "\n\nFailed:\n" + "\n".join(f"• {n}: {e}" for n, e in failed)
        (messagebox.showwarning if failed else messagebox.showinfo)("Run All Protocols", msg, parent=self.app.root)

    # ============ SCROLL SYNC ============

    def _sync_center_scroll(self):
        """Sync center table scroll position to match HUD."""
        center = getattr(self.app, 'center', None)
        if not center:
            return
        first, _ = self.hud_tree.yview()
        center._is_syncing_scroll = True
        center.tree.yview_moveto(first)
        center._is_syncing_scroll = False

    def _on_hud_scroll(self, *args):
        """Sync HUD scroll with main table."""
        center = getattr(self.app, 'center', None)
        if center and getattr(center, '_is_syncing_scroll', False):
            return
        self.hud_tree.yview(*args)
        self._sync_center_scroll()

    def _on_hud_mousewheel(self, event):
        """Handle mouse wheel on HUD."""
        center = getattr(self.app, 'center', None)
        if center and getattr(center, '_is_syncing_scroll', False):
            return
        if event.delta:
            self.hud_tree.yview_scroll(int(-1 * (event.delta / 120)), "units")
        elif event.num == 4:
            self.hud_tree.yview_scroll(-1, "units")
        elif event.num == 5:
            self.hud_tree.yview_scroll(1, "units")
        self._sync_center_scroll()
        return "break"

    def _on_hud_select(self, event):
        """Handle HUD treeview selection change - sync ALL selected HUD rows to the center panel.

        Fired by Tkinter's native <<TreeviewSelect>> virtual event. The event is delivered after
        the guard flag of _sync_hud_selection() is already cleared, so programmatic changes arrive
        here too: when the HUD already shows the center selection nothing is done (this is what
        used to collapse "Select All" to a single row). Rows of the center selection that are not in
        the HUD are kept.
        Does not call _update_hud() so HUD items are not deleted/recreated.
        Does not return "break" so <Double-1> still reaches _on_hud_double_click.
        """
        if getattr(self, '_is_syncing_selection', False):
            return

        def _num(item):
            try:
                return int(item)
            except (ValueError, TypeError):
                return None

        shown = {i for i in (_num(x) for x in self.hud_tree.selection()) if i is not None}
        in_hud = {i for i in (_num(x) for x in self.hud_tree.get_children()) if i is not None}
        center = self.app.center
        if shown == (center.selected_rows & in_hud):
            return                                   # already in sync
        if not shown and not (center.selected_rows & in_hud):
            return

        center.selected_rows = (center.selected_rows - in_hud) | shown
        self._selected_rows = set(center.selected_rows)
        center._sync_selection_visuals()             # checkboxes + highlight + "Selected: n"
        center.app.update_selection(len(center.selected_rows))

    # ============ COLORS ============

    def _configure_hud_colors(self):
        """Configure HUD colors from color manager"""
        configured_tags = set()
        for classification in self.app.color_manager.get_all_classifications():
            bg_color = self.app.color_manager.get_background(classification)
            fg_color = self.app.color_manager.get_foreground(classification)

            if classification not in configured_tags:
                self.hud_tree.tag_configure(
                    classification,
                    background=bg_color,
                    foreground=fg_color
                )
                configured_tags.add(classification)

            upper = classification.upper()
            if upper not in configured_tags:
                self.hud_tree.tag_configure(
                    upper,
                    background=bg_color,
                    foreground=fg_color
                )
                configured_tags.add(upper)

        self.hud_tree.tag_configure('UNCLASSIFIED', background='#3b3b3b', foreground='white')

    # ============ DOUBLE CLICK ============

    def _open_sample_detail(self, sample_idx, samples=None):
        """Open the appropriate detail dialog for a given sample index."""
        if samples is None:
            samples = self.app.data_hub.get_all()
        if sample_idx >= len(samples):
            return

        # If a field panel is active, delegate to it
        if hasattr(self, '_active_field_panel') and self._active_field_panel is not None:
            if hasattr(self._active_field_panel, 'on_sample_double_click'):
                self._active_field_panel.on_sample_double_click(sample_idx)
                return

        if self.all_mode and self.all_results is not None:
            AllSchemesDetailDialog(self.app.root, self.app, samples, self.all_results, sample_idx, self.all_schemes_list)
            return
        if sample_idx < len(self.classification_results):
            result = self.classification_results[sample_idx]
            if result:
                classification = result.get('classification', 'UNCLASSIFIED')
                confidence = result.get('confidence', 0.0)
                color = result.get('color', '#A9A9A9')
                derived = result.get('derived_fields', {})
                flag = result.get('flag_for_review', False)
                self.app.center._show_classification_explanation(
                    samples[sample_idx], classification, confidence, color, derived, flag
                )
                return
        self.app.center._show_classification_explanation(samples[sample_idx])

    def _on_hud_double_click(self, event):
        """Show appropriate detail dialog based on mode."""
        # If a field panel is active, delegate to it
        if hasattr(self, '_active_field_panel') and self._active_field_panel is not None:
            item = self.hud_tree.identify_row(event.y)
            if not item:
                return

            values = self.hud_tree.item(item, "values")
            if not values or len(values) < 1:
                return

            short_id = values[0]
            samples = self.app.data_hub.get_all()
            target_idx = None

            for idx, sample in enumerate(samples):
                full_id = sample.get('Sample_ID', '')
                if full_id.endswith(short_id) or full_id == short_id:
                    target_idx = idx
                    break

            if target_idx is not None and hasattr(self._active_field_panel, 'on_sample_double_click'):
                self._active_field_panel.on_sample_double_click(target_idx)
                return "break"
        # Original double-click behavior for classification mode
        item = self.hud_tree.identify_row(event.y)
        if not item:
            return

        values = self.hud_tree.item(item, "values")
        if not values or len(values) < 1:
            return

        short_id = values[0]
        samples = self.app.data_hub.get_all()
        target_idx = None

        for idx, sample in enumerate(samples):
            full_id = sample.get('Sample_ID', '')
            if full_id.endswith(short_id) or full_id == short_id:
                target_idx = idx
                break

        if target_idx is None:
            return

        if self.all_mode and self.all_results is not None:
            from ui.all_schemes_detail_dialog import AllSchemesDetailDialog
            AllSchemesDetailDialog(
                self.app.root,
                self.app,
                samples,
                self.all_results,
                target_idx,
                self.all_schemes_list,
                all_derived=self.all_derived_fields
            )
            return

        self._open_sample_detail(target_idx, samples)
        return "break"

    # ============ SCHEMES ============

    def _refresh_schemes(self):
        """Refresh scheme dropdown from classification engine, adding a "Run All" option."""
        if getattr(self.app, 'current_engine_name', 'classification') == 'protocol':
            return

        if not hasattr(self.app, 'classification_engine') or self.app.classification_engine is None:
            self.scheme_combo['values'] = ["No engine"]
            self.scheme_combo.set("No engine")
            return

        try:
            all_schemes = self.app.classification_engine.get_available_schemes()
            disabled = self._load_disabled_schemes()
            schemes = [s for s in all_schemes if s['id'] not in disabled]

            self.scheme_list = []
            self.all_schemes_list = ["🔁 Run All Schemes"]

            self.scheme_list.append(("🔁 Run All Schemes", "__ALL__"))

            normal_schemes = []
            for scheme in sorted(schemes, key=lambda s: name_sort_key(s['name'])):   # by name, icon ignored
                display = f"{scheme.get('icon', '📊')} {scheme['name']}"
                normal_schemes.append((display, scheme['id']))
                self.all_schemes_list.append(display)

            self.scheme_list.extend(normal_schemes)

            if self.scheme_list:
                self.scheme_combo['values'] = [s[0] for s in self.scheme_list]
                self.scheme_combo.current(0)
            else:
                self.scheme_combo['values'] = ["No schemes"]
                self.scheme_combo.set("No schemes")
        except Exception as e:
            self.scheme_combo['values'] = ["No schemes"]
            self.scheme_combo.set("No schemes")

    def _load_disabled_schemes(self):
        """Return set of disabled scheme ids from config/disabled_schemes.json."""
        config = Path("config/disabled_schemes.json")
        if config.exists():
            try:
                with open(config, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    return set(data) if isinstance(data, list) else set()
            except Exception:
                pass
        return set()

    def on_selection_changed(self, selected_indices):
        """Handle selection change from center panel.

        The HUD always shows all (filtered/paginated) rows; selected rows are
        highlighted so center and right stay in sync. Never filters the HUD
        down to only the selected row.
        """
        if getattr(self, '_is_syncing_selection', False):
            return
        self._selected_rows = set(selected_indices) if selected_indices else set()
        self._update_hud()

    # ============ DATA OBSERVER ============

    def on_data_changed(self, event, *args):
        """When data changes, reset all caches and refresh HUD."""
        self._refresh_results_cache()
        self.all_results = None
        self.all_mode = False

        samples = self.app.data_hub.get_all()

        # If data was cleared and we're on a field panel, go back to classification
        if not samples:
            current = getattr(self, '_current_field_panel', 'classification')
            if current != 'classification':
                self._restore_classification_panel()
            self._update_hud()  # always clear the HUD when data is gone
            return

        self._update_hud()
        self.app.root.after(300, lambda: self._check_for_field_switch(samples))

    def _refresh_results_cache(self):
        """Reset single‑scheme cache to empty."""
        num_rows = self.app.data_hub.row_count()
        self.classification_results = [None] * num_rows

    # ============ HUD MANAGEMENT ============

    def _update_hud(self):
        """Update HUD with EXACT same rows shown in CenterPanel (fully synced)"""

        if not self.hud_tree:
            return

        for item in self.hud_tree.get_children():
            self.hud_tree.delete(item)

        center = self.app.center
        all_samples = self.app.data_hub.get_all()

        if hasattr(center, "sorted_indices") and center.sorted_indices:
            ordered_indices = center.sorted_indices
        else:
            ordered_indices = list(range(len(all_samples)))

        search = center.search_var.get().lower().strip()
        filter_class = center.filter_var.get()
        all_results = getattr(self, 'classification_results', [])

        filtered_indices = []

        for idx in ordered_indices:
            if idx >= len(all_samples):
                continue

            s = all_samples[idx]

            if search:
                if not any(search in str(v).lower() for v in s.values()):
                    continue

            if filter_class and filter_class != "All":
                cls = ''
                if idx < len(all_results) and all_results[idx]:
                    cls = all_results[idx].get('classification', '')
                if not cls:
                    cls = (s.get('Auto_Classification') or s.get('Classification') or '')
                if cls != filter_class:
                    continue

            filtered_indices.append(idx)

        start = center.current_page * center.page_size
        page_indices = filtered_indices[start:start + center.page_size]

        if not page_indices:
            return

        for actual_idx in page_indices:

            sample = all_samples[actual_idx]
            sample_id = sample.get('Sample_ID', 'N/A')
            if len(sample_id) > 8:
                sample_id = sample_id[:8]

            if self.all_mode and self.all_results is not None and actual_idx < len(self.all_results):
                results_list = self.all_results[actual_idx]
                if results_list:
                    best, best_conf, match_count = row_style.summarize_results(results_list)
                    best_class = best or "UNCLASSIFIED"

                    if match_count > 0:
                        flag = f"🎯 {match_count}"
                        classification_tag = best_class
                    elif best:                       # only "REVIEW REQUIRED"
                        flag = "0"
                        classification_tag = best_class
                    else:
                        flag = "0"
                        classification_tag = row_style.TAG_NONE

                    classification = best_class
                    confidence = f"{best_conf:.2f}" if best_conf > 0 else ""
                else:
                    classification = "UNCLASSIFIED"
                    confidence = ""
                    flag = "0"
                    classification_tag = 'ALL_NONE'
            else:
                result = self.classification_results[actual_idx] if actual_idx < len(self.classification_results) else None
                if result:
                    classification = result.get('classification', 'UNCLASSIFIED')
                    confidence = result.get('confidence', '')
                    flag = "🚩" if result.get('flag_for_review', False) else ""
                    classification_tag = classification if classification not in ['UNCLASSIFIED'] else 'UNCLASSIFIED'
                else:
                    classification = "UNCLASSIFIED"
                    confidence = ""
                    flag = ""
                    classification_tag = 'UNCLASSIFIED'

                if confidence and confidence not in ('', 'N/A'):
                    try:
                        conf_val = float(confidence)
                        confidence = f"{conf_val:.2f}" if conf_val <= 1.0 else str(int(conf_val))
                    except (ValueError, TypeError):
                        confidence = str(confidence)

            item_id = self.hud_tree.insert(
                "",
                tk.END,
                iid=str(actual_idx),
                values=(sample_id, classification[:20], confidence, flag)
            )

            if classification_tag not in ['UNCLASSIFIED', 'INVALID_SAMPLE', 'SCHEME_NOT_FOUND', '']:
                row_style.ensure_tag(self.hud_tree, self.app.color_manager, classification_tag)
                self.hud_tree.item(item_id, tags=(classification_tag,))

        self._auto_size_hud_columns()

        # Sync HUD treeview selection to match center selection (bi-directional sync)
        self._sync_hud_selection()

    def _sync_hud_selection(self):
        """Highlight HUD rows that are selected in the center panel.

        Called at the end of _update_hud so the HUD selection always mirrors
        center.selected_rows. Guard flag prevents loops when
        _on_hud_select() fires from programmatic HUD selection changes.
        """
        if getattr(self, '_is_syncing_selection', False):
            return
        self._is_syncing_selection = True
        try:
            current_sel = set(self.hud_tree.selection())
            new_sel = set()
            for item in self.hud_tree.get_children():
                try:
                    idx = int(item)
                except (ValueError, TypeError):
                    continue
                if idx in self._selected_rows:
                    new_sel.add(item)
            to_add = new_sel - current_sel
            to_remove = current_sel - new_sel
            if to_add:
                self.hud_tree.selection_add(*to_add)
            if to_remove:
                self.hud_tree.selection_remove(*to_remove)
        finally:
            self._is_syncing_selection = False

    def _auto_size_hud_columns(self):
        """Auto-size HUD columns based on content"""
        if not self.hud_tree or not self.hud_tree.get_children():
            return

        self.hud_tree.column('#0', width=50)
        self.hud_tree.column('#1', width=80)
        self.hud_tree.column('#2', width=150)
        self.hud_tree.column('#3', width=60)
        self.hud_tree.column('#4', width=60)

        for col in ['#1', '#2', '#3', '#4']:
            max_width = 0
            for item in self.hud_tree.get_children():
                text = self.hud_tree.item(item, 'values')[int(col[1:])-1]
                width = len(str(text)) * 8
                if width > max_width:
                    max_width = width

            max_width = min(max(max_width, 50), 200)
            self.hud_tree.column(col, width=max_width)

    # ============ CLASSIFICATION ============

    def _run_classification(self):
        """Run selected classification scheme."""
        if not hasattr(self.app, 'classification_engine') or self.app.classification_engine is None:
            self.app.center.show_error('classification', "Classification engine not available")
            messagebox.showerror("Error", "Classification engine not available", parent=self.app.root)
            return

        if not self.scheme_list or not self.scheme_var.get():
            self.app.center.show_warning('classification', "No scheme selected")
            messagebox.showwarning("No Scheme", "Please select a classification scheme", parent=self.app.root)
            return

        selected_display = self.scheme_var.get()
        scheme_id = None
        for display, sid in self.scheme_list:
            if display == selected_display:
                scheme_id = sid
                break

        if not scheme_id:
            return

        if scheme_id == "__ALL__":
            self._run_all_classifications()
            return

        if not self._ensure_strat_columns([scheme_id]):
            messagebox.showinfo(
                "Stratigraphic sequence",
                "This scheme needs a table with a 'locus' column and at least one of loci_above, loci_below, "
                "cut_by or cuts_into (for example from the locus-card PDF import).", parent=self.app.root)
            return

        if self.run_target.get() == "all":
            samples = self.app.data_hub.get_all()
            indices = list(range(len(samples)))
        else:
            all_samples = self.app.data_hub.get_all()
            indices = self.app.center.get_selected_indices()
            samples = [all_samples[i] for i in indices if i < len(all_samples)]

        if not samples:
            self.app.center.show_warning('classification', "No samples to classify")
            messagebox.showinfo("Info", "No samples to classify", parent=self.app.root)
            return

        try:
            total_samples = len(samples)
            self.app.center.show_progress('classification', 0, total_samples,
                                        f"Starting classification with {selected_display}...")

            results = self.app.classification_engine.classify_all_samples(samples, scheme_id)

            for i, idx in enumerate(indices):
                if i < len(results) and idx < len(self.classification_results):
                    self.classification_results[idx] = results[i]

            classified_count = sum(1 for r in results if self.app.classification_engine.is_classified_label(r.get('classification')))

            classification_counts = Counter(
                r['classification'] for r in results
                if r.get('classification') not in ['UNCLASSIFIED', 'INVALID_SAMPLE', 'SCHEME_NOT_FOUND', '']
            )

            self.app.center.show_classification_status(
                scheme_name=selected_display,
                total_samples=len(samples),
                classified_count=classified_count,
                classification_counts=dict(classification_counts)
            )
            self.app.center.show_operation_complete('classification',
                                                f"{classified_count}/{total_samples} classified")

            self.all_mode = False
            self._update_hud()
            self.app.center._refresh()

        except Exception as e:
            self.app.center.show_error('classification', str(e)[:50])
            messagebox.showerror("Classification Error", f"Failed to classify: {e}", parent=self.app.root)

    def _ensure_strat_columns(self, scheme_ids):
        """Schemes that read the strat_* columns (Stratigraphic Position, Recording Check) work out the sequence
        themselves when the table has a locus column and loci_above / loci_below / cut_by / cuts_into: one undo step,
        no menu to find. Returns False when such a scheme was asked for but the table has no such columns."""
        eng = getattr(self.app, 'classification_engine', None)
        needs = False
        for sid in scheme_ids:
            req = (getattr(eng, 'schemes', {}).get(sid) or {}).get('requires_fields') or []
            if any(str(f).startswith('strat_') for f in req):
                needs = True
                break
        if not needs:
            return True
        try:
            from engines import stratigraphy
        except Exception:
            return True
        hub = self.app.data_hub
        if not hub.samples or not stratigraphy.applies(hub.get_column_names()):
            return False
        updates, summary = stratigraphy.updates_for(hub.samples)
        hub.merge_rows(updates, [], "Stratigraphic sequence (Harris matrix)")
        try:
            self.app.center.set_status(stratigraphy.status_text(summary), "info")
        except Exception:
            pass
        return True

    def _run_all_classifications(self):
        """Run all available classification schemes."""
        if not hasattr(self.app, 'classification_engine') or self.app.classification_engine is None:
            self.app.center.show_error('classification', "Classification engine not available")
            messagebox.showerror("Error", "Classification engine not available", parent=self.app.root)
            return

        schemes = self.app.classification_engine.get_available_schemes()
        disabled = self._load_disabled_schemes()
        schemes = [s for s in schemes if s['id'] not in disabled]
        if not schemes:
            messagebox.showinfo("No Schemes", "No classification schemes available", parent=self.app.root)
            return

        self._ensure_strat_columns([s['id'] for s in schemes])    # a table without locus columns simply skips them

        if self.run_target.get() == "all":
            samples = self.app.data_hub.get_all()
            indices = list(range(len(samples)))
        else:
            all_samples = self.app.data_hub.get_all()
            indices = self.app.center.get_selected_indices()
            samples = [all_samples[i] for i in indices if i < len(all_samples)]

        if not samples:
            self.app.center.show_warning('classification', "No samples to classify")
            messagebox.showinfo("Info", "No samples to classify", parent=self.app.root)
            return

        total_samples = len(samples)
        total_schemes = len(schemes)
        self.app.center.show_progress('classification', 0, total_samples * total_schemes,
                                      f"Running {total_schemes} schemes on {total_samples} samples...")

        all_results = [[] for _ in range(len(samples))]
        all_derived = [{} for _ in range(len(samples))]

        processed = 0
        for s_idx, scheme in enumerate(schemes):
            scheme_id = scheme['id']
            scheme_name = f"{scheme.get('icon', '📊')} {scheme['name']}"

            results = self.app.classification_engine.classify_all_samples(samples, scheme_id)

            for samp_idx, res in enumerate(results):
                classification = res.get('classification', 'UNCLASSIFIED')
                confidence = res.get('confidence', 0.0)
                derived = res.get('derived_fields', {})
                all_results[samp_idx].append((scheme_name, classification, confidence))
                all_derived[samp_idx][scheme_name] = derived

            processed += len(samples)
            self.app.center.show_progress('classification', processed, total_samples * total_schemes,
                                          f"Completed {s_idx+1}/{total_schemes} schemes")

        total_data_rows = self.app.data_hub.row_count()
        self.all_results = [None] * total_data_rows
        self.all_derived_fields = [None] * total_data_rows
        for batch_idx, global_idx in enumerate(indices):
            self.all_results[global_idx] = all_results[batch_idx]
            self.all_derived_fields[global_idx] = all_derived[batch_idx]

        self.all_mode = True
        self._update_hud()
        self.app.center._refresh()

        self.app.center.show_operation_complete('classification',
                                                f"Ran {total_schemes} schemes on {total_samples} samples")
        messagebox.showinfo("Batch Complete",
                            f"Ran {total_schemes} schemes on {total_samples} samples.\n"
                            "Double‑click any row in the HUD to see full details.",
                            parent=self.app.root)

    # ============ v3.0 FIELD DETECTION & PANEL SWITCHING ============

    _HARDWARE_PLUGIN_MAP = {
        "archaeology_archaeometry_unified_suite":     "archaeology",
        "barcode_scanner_unified_suite":              "archaeology",
        "chromatography_analytical_unified_suite":    "chromatography",
        "clinical_molecular_diagnostics_suite":       "molecular",
        "electrochemistry_unified_suite":             "electrochem",
        "elemental_geochemistry_unified_suite":       "geochemistry",
        "geochronology_unified_suite":                "geochronology",
        "geophysics_unified_suite":                   "geophysics",
        "materials_characterization_unified_suite":   "materials",
        "meteorology_environmental_unified_suite":    "meteorology",
        "molecular_biology_unified_suite":            "molecular",
        "petrology_unified_suite":                    "petrology",
        "physical_properties_unified_suite":          "physics",
        "physics_test_and_measurement_suite":         "physics",
        "solution_chemistry_unified_suite":           "solution",
        "spatial_unified_suite":                      "spatial",
        "spectroscopy_unified_suite":                  "spectroscopy",
        "structural_unified_suite":                   "structural",
        "thermal_analysis_calorimetry_unified_suite": "materials",
        "zooarchaeology_unified_suite":               "zooarch",
    }

    _FIELD_DETECTION = {
        # Format: field_id -> (display_name, icon, [(fragment, weight), ...])
        # Weight: higher = more specific/important fragment
        "geochemistry":   ("Geochemistry",          "🪨", [("sio2", 3), ("tio2", 2), ("al2o3", 2), ("fe2o3", 2), ("mgo", 2), ("cao", 2), ("na2o", 2), ("k2o", 2)]),
        # Geochronology: isotope columns are written as 206pb_ppm / 238u_ppm (number first),
        # so fragments must also be number-first.  Also catch Ar-Ar and age columns.
        "geochronology":  ("Geochronology",         "⏳", [("206pb", 3), ("207pb", 3), ("238u", 3), ("ar40", 3), ("ar39", 3),
                                                            ("discordance", 3), ("age206", 3), ("age207", 3), ("th_u", 3)]),
        # Petrology expanded to also catch thermobarometry data (pressure_kbar, mineralpair, etc.)
        "petrology":      ("Petrology",             "🔥", [("quartz", 3), ("plagioclase", 3), ("feldspar", 3), ("modal", 2),
                                                            ("normative", 3), ("cipw", 3), ("pressure", 2), ("kbar", 2), ("mineralpair", 3)]),
        "structural":     ("Structural Geology",    "📐", [("strike", 3), ("dip", 3), ("plunge", 3), ("trend", 3), ("azimuth", 3)]),
        "geophysics":     ("Geophysics",            "🌍", [
            ("resistivity", 3), ("velocity", 2), ("gravity", 3), ("mgal", 2),
            ("susceptibility", 3), ("bouguer", 3), ("igrf", 3), ("anom", 2),
            ("seismic", 3), ("refract", 2), ("tomograph", 3), ("magnetic", 3),
            ("grav", 2), ("g_obs", 3), ("free_air", 2), ("elevation", 2), ("altitude", 2),
            ("channel", 2), ("station", 2), ("sampling_rate", 1), ("samples", 1), ("duration", 1),
            ("trace", 2), ("sac", 3), ("mseed", 3), ("seism", 3)
        ]),
        "spatial":        ("GIS & Spatial",         "🗺️", [("latitude", 3), ("longitude", 3), ("easting", 3), ("northing", 3), ("utm", 3)]),
        "archaeology":    ("Archaeology",           "🏺", [("length_mm", 3), ("width_mm", 3), ("platform", 2), ("lithic", 3), ("artifact", 3)]),
        "zooarch":        ("Zooarchaeology",        "🦴", [("taxon", 3), ("nisp", 3), ("mni", 3), ("faunal", 3),
                                                            ("epifusion", 2), ("weathering", 2), ("cut_marks", 2),
                                                            ("root_etching", 2), ("completeness_pct", 1), ("portion", 1)]),
        "spectroscopy":   ("Spectroscopy",          "🔬", [
            ("technique", 2), ("ftir", 3), ("raman", 3), ("uv-vis", 3), ("nir", 2),
            ("peak_positions", 3), ("peaks", 2), ("peak", 1), ("compound", 2),
            ("wavenumber", 3), ("wavelength", 3), ("absorbance", 3), ("intensity", 2)
        ]),
        # Chromatography: real-world columns use abbreviated names (RTime_min, IntArea_mAU,
        # Analyte, Plates, TailFact, Resol) — match those instead of long canonical names.
        "chromatography": ("Chromatography",        "⚗️", [("analyte", 3), ("rtime", 3), ("intarea", 3), ("retention", 3),
                                                             ("peak_area", 3), ("abundance", 2), ("plate", 2), ("tailfact", 3),
                                                             ("resol", 3), ("chromatog", 3), ("elution", 3), ("inject", 3)]),
        # Electrochemistry: ScanRate_mVs has no underscore before Rate; also match current & electrode.
        "electrochem":    ("Electrochemistry",      "⚡", [("potential", 3), ("scan", 2), ("current", 3), ("electrode", 3),
                                                            ("impedance", 3), ("voltamm", 3), ("epa", 3), ("epc", 3),
                                                            ("coulomb", 2), ("electrolyte", 3)]),
        "materials":      ("Materials Science",     "🧱", [("stress", 3), ("strain", 3), ("modulus", 3), ("hardness", 3), ("tensile", 3)]),
        "solution":       ("Solution Chemistry",    "💧", [("conductivity", 3), ("tds", 3), ("alkalinity", 3), ("turbidity", 3)]),
        "molecular":      ("Molecular Biology",     "🧬", [("ct_value", 3), ("cq", 3), ("melt_temp", 3), ("qpcr", 3), ("copies", 3)]),
        "meteorology":    ("Meteorology",           "🌤️", [("humidity", 3), ("rainfall", 3), ("dew", 3), ("wind_speed", 3)]),
        "physics":        ("Physics & Measurement", "📡", [("time_s", 3), ("fft", 3), ("signal", 3), ("amplitude", 3)]),
    }

    def _check_for_field_switch(self, samples):
        """Two-stage detection: hardware source or column scoring.

        Enhancements (v2.0):
        1. Weighted scoring - fragments have weights (more specific = higher weight)
        2. Multi-sample confidence - samples ALL rows, computes match percentage
        3. Confidence threshold - requires weighted confidence >= threshold
        4. User preferences memory - saves/loads per-field-panel preferences
        5. Hardware plugin auto-detection - sets _active_hw_plugin when activated
        """
        if self.app._is_closing:
            return

        if not hasattr(self, '_current_field_panel'):
            self._current_field_panel = 'classification'
        if not hasattr(self, '_never_ask'):
            self._never_ask = set()
        if not hasattr(self, '_panel_preferences'):
            self._panel_preferences = self._load_panel_preferences()

        # ---------------------------------------------------------
        # Enhancement 5: Hardware plugin auto-detection
        # ---------------------------------------------------------
        hw_plugin = getattr(self.app, '_active_hw_plugin', None)
        if hw_plugin:
            self.app._active_hw_plugin = None  # consume
            field_id = self._HARDWARE_PLUGIN_MAP.get(hw_plugin)
            if field_id and field_id != self._current_field_panel:
                if field_id not in self._never_ask:
                    # Guard against field_id not in _FIELD_DETECTION
                    if field_id in self._FIELD_DETECTION:
                        name, icon, _ = self._FIELD_DETECTION[field_id]
                        self._show_switch_notification(field_id, name, icon, source="hardware")
                    else:
                        print(f"⚠️ Hardware plugin '{hw_plugin}' maps to unknown field '{field_id}'")
            return

        # ---------------------------------------------------------
        # Enhancements 1-4: Column-based detection with weighted scoring,
        # multi-sample confidence, confidence threshold, and user memory
        # ---------------------------------------------------------
        # Sample ALL rows (or up to 200 for performance) for robust detection
        sample_limit = min(200, len(samples))
        sample_rows = samples[:sample_limit]

        # Build set of all lowercase column names across sampled rows
        all_columns = set()
        for s in sample_rows:
            all_columns.update(k.lower() for k in s.keys())

        if not all_columns:
            return

        best_field = None
        best_score = 0.0
        best_total_weight = 0.0

        for field_id, (name, icon, fragments) in self._FIELD_DETECTION.items():
            # Enhancement 1: Weighted scoring
            matched_weight = 0.0
            total_weight = sum(w for _, w in fragments)
            matched_fragments = 0

            for frag, weight in fragments:
                if any(frag in col for col in all_columns):
                    matched_weight += weight
                    matched_fragments += 1

            # Compute confidence: fraction of total possible weight matched
            if total_weight > 0:
                confidence = matched_weight / total_weight
            else:
                confidence = 0.0

            # Only consider fields with at least 2 matched fragments AND confidence >= 0.3
            if matched_fragments < 2 or confidence < 0.3:
                continue

            score = matched_weight
            if score > best_score:
                best_score = score
                best_field = field_id
                best_total_weight = total_weight

        # Remembered for the right-click "Open suite" menu in the center panel.
        self._detected_field = best_field

        if best_field is None:
            return

        # Enhancement 2: Multi-sample confidence already computed above
        # Enhancement 3: Confidence threshold already applied (confidence >= 0.3)

        # Spatial columns are routine metadata - defer to other science fields
        if best_field == "spatial":
            for field_id, (name, icon, fragments) in self._FIELD_DETECTION.items():
                if field_id == "spatial":
                    continue
                matched_weight = 0.0
                matched_fragments = 0
                total_weight = sum(w for _, w in fragments)
                for frag, weight in fragments:
                    if any(frag in col for col in all_columns):
                        matched_weight += weight
                        matched_fragments += 1
                if matched_fragments >= 2 and total_weight > 0:
                    conf = matched_weight / total_weight
                    if conf >= 0.3:
                        best_field = field_id
                        best_score = matched_weight
                        best_total_weight = total_weight
                        break

        self._detected_field = best_field

        if best_field == self._current_field_panel:
            return

        # Enhancement 4: User preferences memory
        if best_field in self._never_ask:
            return

        # Check if user has previously dismissed this field for similar data
        pref_key = self._preference_key_from_columns(all_columns)
        if pref_key in self._panel_preferences:
            if self._panel_preferences[pref_key] == best_field:
                # User previously accepted this field for similar data - auto-switch
                self._dismiss_notification()
                self._load_field_panel(best_field)
                return

        name, icon, _ = self._FIELD_DETECTION[best_field]
        # Store columns for preference tracking in notification callbacks
        self._last_columns = all_columns
        self._show_switch_notification(best_field, name, icon, source="columns")

    def _preference_key_from_columns(self, columns):
        """Create a stable key from column set for preference storage."""
        # Sort columns for deterministic key
        sorted_cols = sorted(columns)
        # Use first few columns as key prefix
        prefix = '|'.join(sorted_cols[:5])
        return prefix[:100]  # Limit key length

    def _load_panel_preferences(self):
        """Load panel preference mappings from config."""
        import json
        from pathlib import Path
        config_path = Path("config/panel_preferences.json")
        if config_path.exists():
            try:
                with open(config_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception:
                pass
        return {}

    def _save_panel_preferences(self):
        """Save panel preference mappings to config."""
        import json
        from pathlib import Path
        config_path = Path("config/panel_preferences.json")
        config_path.parent.mkdir(exist_ok=True)
        try:
            with open(config_path, 'w', encoding='utf-8') as f:
                json.dump(self._panel_preferences, f, indent=2)
        except Exception:
            pass

    def _record_panel_preference(self, field_id, columns):
        """Record user's choice to accept a field panel for given columns."""
        pref_key = self._preference_key_from_columns(columns)
        self._panel_preferences[pref_key] = field_id
        self._save_panel_preferences()

    def _show_switch_notification(self, field_id, name, icon, source="columns"):
        """Show a compact yes/no/never notification bar"""
        if hasattr(self, '_notification_frame') and self._notification_frame:
            try:
                self._notification_frame.destroy()
            except tk.TclError:
                pass
            self._notification_frame = None

        notif = ttk.Frame(self.frame, bootstyle="info", relief=tk.RIDGE)
        self._notification_frame = notif

        if source == "hardware":
            detail_text = f"{icon} {name} device active"
        else:
            detail_text = f"{icon} {name} detected"

        ttk.Label(
            notif,
            text=detail_text,
            font=("Segoe UI", 8, "bold"),
            bootstyle="inverse-info",
            anchor="center",
        ).pack(fill=tk.X, padx=4, pady=(4, 1))

        ttk.Label(
            notif,
            text="Switch to specialised panel?",
            font=("Segoe UI", 8),
            bootstyle="info",
            anchor="center",
        ).pack(fill=tk.X, padx=4)

        btn_row = ttk.Frame(notif, bootstyle="info")
        btn_row.pack(fill=tk.X, padx=4, pady=(3, 4))

        # Capture columns for preference tracking
        current_columns = getattr(self, '_last_columns', set())

        def on_yes():
            self._dismiss_notification()
            # Enhancement 4: Record user preference
            if current_columns:
                self._record_panel_preference(field_id, current_columns)
            self._load_field_panel(field_id)

        def on_no():
            self._dismiss_notification()
            if not hasattr(self, '_never_ask'):
                self._never_ask = set()
            self._never_ask.add(field_id)
            # Enhancement 4: Record that user dismissed this field for these columns
            if current_columns:
                pref_key = self._preference_key_from_columns(current_columns)
                self._panel_preferences[pref_key] = f"__SKIP__{field_id}"
                self._save_panel_preferences()

        def on_never():
            self._dismiss_notification()
            if not hasattr(self, '_never_ask'):
                self._never_ask = set()
            self._never_ask.add(field_id)
            self._save_never_ask(field_id)
            # Enhancement 4: Record permanent dismissal
            if current_columns:
                pref_key = self._preference_key_from_columns(current_columns)
                self._panel_preferences[pref_key] = f"__SKIP__{field_id}"
                self._save_panel_preferences()

        ttk.Button(
            btn_row, text="Yes",
            command=on_yes,
            bootstyle="success",
            width=5,
        ).pack(side=tk.LEFT, padx=2)

        ttk.Button(
            btn_row, text="No",
            command=on_no,
            bootstyle="secondary",
            width=5,
        ).pack(side=tk.LEFT, padx=2)

        ttk.Button(
            btn_row, text="Never",
            command=on_never,
            bootstyle="danger-link",
            width=5,
        ).pack(side=tk.LEFT, padx=2)

        notif.pack(side=tk.BOTTOM, fill=tk.X, padx=1, pady=1)

        self._notif_after_id = self.app.root.after(
            20000, self._dismiss_notification
        )

    def _dismiss_notification(self):
        """Remove the notification bar cleanly."""
        if hasattr(self, '_notif_after_id') and self._notif_after_id:
            try:
                self.app.root.after_cancel(self._notif_after_id)
            except Exception:
                pass
            self._notif_after_id = None

        if hasattr(self, '_notification_frame') and self._notification_frame:
            try:
                self._notification_frame.destroy()
            except tk.TclError:
                pass
            self._notification_frame = None

    def _load_field_panel(self, field_id):
        """
        Dynamically import right_panel_<field_id>.py and render it
        """
        import importlib.util
        from pathlib import Path

        this_dir = Path(__file__).parent
        stub_path = this_dir / f"right_panel_{field_id}.py"

        if not stub_path.exists():
            messagebox.showwarning(
                "Panel Not Found",
                f"Panel file not found:\n{stub_path.name}",
                parent=self.app.root
            )
            return

        try:
            import sys as _sys
            full_name = f"ui.right_panel_{field_id}"
            spec = importlib.util.spec_from_file_location(full_name, stub_path)
            module = importlib.util.module_from_spec(spec)
            module.__package__ = "ui"
            _sys.modules[full_name] = module
            spec.loader.exec_module(module)

            panel_class = None
            for attr_name in dir(module):
                attr = getattr(module, attr_name)
                if (isinstance(attr, type) and
                    issubclass(attr, FieldPanelBase) and
                    attr != FieldPanelBase and
                    getattr(attr, 'is_right_panel', False)):
                    panel_class = attr
                    break

            if panel_class is None:
                messagebox.showwarning(
                    "Panel Error",
                    f"No valid panel class found in {stub_path.name}",
                    parent=self.app.root
                )
                return

            # Hide current classification UI
            for widget in self.frame.winfo_children():
                widget.pack_forget()

            back_bar = ttk.Frame(self.frame, bootstyle="dark")
            back_bar.pack(fill=tk.X, padx=1, pady=1)

            name, icon, _ = self._FIELD_DETECTION[field_id]

            ttk.Label(
                back_bar,
                text=f"{icon} {name}",
                font=("Segoe UI", 8, "bold"),
                bootstyle="light",
            ).pack(side=tk.LEFT, padx=4)

            ttk.Button(
                back_bar,
                text="← Back",
                command=self._restore_classification_panel,
                bootstyle="secondary-link",
                width=7,
            ).pack(side=tk.RIGHT, padx=2)

            panel_container = ttk.Frame(self.frame, bootstyle="dark")
            panel_container.pack(fill=tk.BOTH, expand=True, padx=1, pady=1)

            self._active_field_panel = panel_class(panel_container, self.app)
            self._current_field_panel = field_id
            self._back_bar = back_bar
            self._panel_container = panel_container

            self.app.center.set_status(
                f"Switched to {name} panel", "success"
            )

        except Exception as e:
            messagebox.showerror(
                "Panel Load Error",
                f"Could not load {field_id} panel:\n{e}",
                parent=self.app.root
            )

    def _rebuild_panels_menu(self):
        """Fill the Panels menu: the panel last left (if any), then every available field panel."""
        from pathlib import Path
        menu = self.panels_menu
        menu.delete(0, tk.END)
        this_dir = Path(__file__).parent
        available = [fid for fid in self._FIELD_DETECTION
                     if (this_dir / f"right_panel_{fid}.py").exists()]
        last = getattr(self, '_last_field_panel', None)
        if last in available:
            name, icon, _ = self._FIELD_DETECTION[last]
            menu.add_command(label=f"↩ Back to {icon} {name}",
                             command=lambda f=last: self._load_field_panel(f))
            menu.add_separator()
        if not available:
            menu.add_command(label="No field panels found", state=tk.DISABLED)
        for fid in available:
            name, icon, _ = self._FIELD_DETECTION[fid]
            menu.add_command(label=f"{icon} {name}",
                             command=lambda f=fid: self._load_field_panel(f))

    def _restore_classification_panel(self):
        """Put the original classification UI back."""
        prev = getattr(self, '_current_field_panel', None)
        if prev and prev != 'classification':
            self._last_field_panel = prev
        # Clean up active field panel first
        if hasattr(self, '_active_field_panel') and self._active_field_panel:
            try:
                # Call destroy if it exists
                if hasattr(self._active_field_panel, 'destroy'):
                    self._active_field_panel.destroy()
            except Exception as e:
                print(f"Error cleaning up field panel: {e}")
            self._active_field_panel = None

        if hasattr(self, '_back_bar') and self._back_bar:
            try:
                self._back_bar.destroy()
            except tk.TclError:
                pass
            self._back_bar = None

        if hasattr(self, '_panel_container') and self._panel_container:
            try:
                self._panel_container.destroy()
            except tk.TclError:
                pass
            self._panel_container = None

        for widget in self.frame.winfo_children():
            widget.pack_forget()

        self.engine_frame.pack(fill=tk.X, padx=1, pady=1)
        self.row2_frame.pack(fill=tk.X, padx=1, pady=1)
        self.hud_frame.pack(fill=tk.BOTH, expand=True, padx=1, pady=1)

        self._current_field_panel = 'classification'

        # Force a refresh of the center panel
        if hasattr(self.app, 'center'):
            if hasattr(self.app.center, '_refresh'):
                self.app.center._refresh()
            self.app.center.frame.update_idletasks()

        self.app.root.update_idletasks()
        self.app.center.set_status("Restored Classification panel", "info")

    def _save_never_ask(self, field_id):
        """Persist a 'never ask' preference for a field to config."""
        config_path = Path("config/panel_preferences.json")
        try:
            prefs = {}
            if config_path.exists():
                with open(config_path, 'r', encoding='utf-8') as f:
                    prefs = json.load(f)
            never = prefs.get('never_ask', [])
            if field_id not in never:
                never.append(field_id)
            prefs['never_ask'] = never
            config_path.parent.mkdir(exist_ok=True)
            with open(config_path, 'w', encoding='utf-8') as f:
                json.dump(prefs, f, indent=2)
        except Exception:
            pass


# ============================================================================
# FIELD PANEL BASE CLASS
# ============================================================================

OK_ICON    = "✅"
WARN_ICON  = "⚠️"
ERROR_ICON = "❌"
INFO_ICON  = "ℹ️"

_SECTION_FONT      = ("Segoe UI", 8, "bold")
_VALUE_FONT        = ("Segoe UI", 8)
_LABEL_FONT        = ("Segoe UI", 8)
_PLACEHOLDER_COLOR = "#666666"
_COMING_SOON_TEXT  = "Coming soon"


class FieldPanelBase:
    """
    Base class for all 16 field-specific right panels.
    """

    PANEL_ID       = "base"
    PANEL_NAME     = "Base Panel"
    PANEL_ICON     = "📊"
    DETECT_COLUMNS = []
    is_right_panel = True

    def __init__(self, parent, app):
        self.parent = parent
        self.app    = app

        self.frame = ttk.Frame(parent, bootstyle="dark")
        self.frame.pack(fill=tk.BOTH, expand=True)

        self._collapsed = {
            "summary":    False,
            "validation": False,
            "quick":      False,
        }

        self._build_ui()

    def on_sample_double_click(self, sample_idx):
        """
        Double-click on a sample in the table/HUD: open the full row (notes, classification, every field).
        Field panels may override this for something more specific.
        """
        samples = self.app.data_hub.get_all()
        if 0 <= sample_idx < len(samples):
            from ui.row_detail_dialog import RowDetailDialog
            RowDetailDialog(self.app.root, self.app, samples, sample_idx, getattr(self, 'PANEL_ICON', '🔎'))

    def _build_ui(self):
        self._summary_outer, self._summary_body = self._make_section(
            self.frame, "📊 Summary Statistics", "summary"
        )
        self._validation_outer, self._validation_body = self._make_section(
            self.frame, "✅ Data Validation", "validation"
        )
        self._quick_outer, self._quick_body = self._make_section(
            self.frame, "⚡ Quick Calculation", "quick"
        )

    def _make_section(self, parent, title, key):
        outer = ttk.Frame(parent, bootstyle="dark")
        outer.pack(fill=tk.X, padx=2, pady=(2, 0))

        header = ttk.Button(
            outer,
            text=f"▼  {title}",
            command=lambda k=key: self._toggle_section(k),
            bootstyle="secondary-link",
            width=26,
        )
        header.pack(fill=tk.X)

        setattr(self, f"_{key}_header", header)
        setattr(self, f"_{key}_title",  title)

        body = ttk.Frame(outer, bootstyle="dark")
        body.pack(fill=tk.X, padx=4, pady=(0, 4))

        ttk.Separator(parent, orient="horizontal").pack(
            fill=tk.X, padx=2, pady=(0, 2)
        )
        return outer, body

    def _toggle_section(self, key):
        self._collapsed[key] = not self._collapsed[key]
        body   = getattr(self, f"_{key}_body")
        header = getattr(self, f"_{key}_header")
        title  = getattr(self, f"_{key}_title")
        if self._collapsed[key]:
            body.pack_forget()
            header.config(text=f"▶  {title}")
        else:
            body.pack(fill=tk.X, padx=4, pady=(0, 4))
            header.config(text=f"▼  {title}")

    def refresh(self):
        samples = self.app.data_hub.get_all() if hasattr(self.app, 'data_hub') else []
        columns = self._get_columns(samples)
        self._render_summary(samples, columns)
        self._render_validation(samples, columns)
        self._render_quick(samples, columns)

    def on_data_changed(self, event=None, *args):
        self.refresh()

    def _render_summary(self, samples, columns):
        self._clear(self._summary_body)
        if not samples:
            self._placeholder(self._summary_body, "No data loaded")
            return
        rows = self._calc_summary(samples, columns)
        if not rows:
            self._placeholder(self._summary_body)
            return
        for label, value in rows:
            self._kv_row(self._summary_body, label, value)

    def _render_validation(self, samples, columns):
        self._clear(self._validation_body)
        if not samples:
            self._placeholder(self._validation_body, "No data loaded")
            return
        rows = self._calc_validation(samples, columns)
        if not rows:
            self._placeholder(self._validation_body)
            return
        for icon, message in rows:
            self._status_row(self._validation_body, icon, message)

    def _render_quick(self, samples, columns):
        self._clear(self._quick_body)
        if not samples:
            self._placeholder(self._quick_body, "No data loaded")
            return
        rows = self._calc_quick(samples, columns)
        if not rows:
            self._placeholder(self._quick_body)
            return
        for label, value in rows:
            self._kv_row(self._quick_body, label, value)

    def _clear(self, frame):
        for w in frame.winfo_children():
            w.destroy()

    def _kv_row(self, parent, label, value):
        row = ttk.Frame(parent, bootstyle="dark")
        row.pack(fill=tk.X, pady=1)
        ttk.Label(
            row, text=str(label)[:18],
            font=_LABEL_FONT, bootstyle="secondary",
            anchor="w", width=14,
        ).pack(side=tk.LEFT)
        ttk.Label(
            row, text=str(value)[:16],
            font=_VALUE_FONT, bootstyle="light",
            anchor="e",
        ).pack(side=tk.RIGHT)

    def _status_row(self, parent, icon, message):
        row = ttk.Frame(parent, bootstyle="dark")
        row.pack(fill=tk.X, pady=1)
        ttk.Label(row, text=icon, font=_LABEL_FONT).pack(
            side=tk.LEFT, padx=(0, 3)
        )
        ttk.Label(
            row, text=str(message)[:22],
            font=_VALUE_FONT, bootstyle="light", anchor="w",
        ).pack(side=tk.LEFT, fill=tk.X, expand=True)

    def _placeholder(self, parent, text=_COMING_SOON_TEXT):
        ttk.Label(
            parent, text=text,
            font=_LABEL_FONT, foreground=_PLACEHOLDER_COLOR,
        ).pack(anchor="w", pady=2)

    def _get_columns(self, samples):
        if not samples:
            return set()
        cols = set()
        for s in samples[:5]:
            cols.update(k.lower() for k in s.keys())
        return cols

    def _numeric_values(self, samples, key):
        vals = []
        for s in samples:
            v = s.get(key)
            if v is None:
                continue
            try:
                vals.append(float(v))
            except (ValueError, TypeError):
                pass
        return vals

    def _find_column(self, samples, *fragments):
        if not samples:
            return None
        # Rows only carry the columns they have values for, so look at the columns of many rows,
        # not just the first one (a first row without e.g. 'side' hid the column for everything).
        keys = list(samples[0].keys())
        seen = set(keys)
        for row in samples[1:2000]:
            for key in row.keys():
                if key not in seen:
                    seen.add(key)
                    keys.append(key)
        for key in keys:
            kl = str(key).lower()
            for frag in fragments:
                if frag in kl:
                    return key
        return None

    def _safe_mean(self, vals):
        return round(sum(vals) / len(vals), 3) if vals else None

    def _safe_min(self, vals):
        return round(min(vals), 3) if vals else None

    def _safe_max(self, vals):
        return round(max(vals), 3) if vals else None

    def _fmt(self, val, decimals=2):
        if val is None:
            return "—"
        try:
            return f"{float(val):.{decimals}f}"
        except (ValueError, TypeError):
            return str(val)

    def _calc_summary(self, samples, columns):
        return []

    def _calc_validation(self, samples, columns):
        return []

    def _calc_quick(self, samples, columns):
        return []

    def destroy(self):
        """Clean up resources when panel is removed.
        
        Unbinds all global mousewheel handlers and closes matplotlib figures
        to prevent memory leaks when switching between field panels.
        Override in subclasses for additional cleanup, calling super().destroy()
        first.
        """
        # Unbind all global mousewheel handlers registered by this panel
        for event in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            try:
                self.frame.unbind_all(event)
            except (tk.TclError, AttributeError):
                pass
        
        # Close all matplotlib figures created by this panel
        figures = getattr(self, 'figures', [])
        for fig in figures:
            try:
                import matplotlib.pyplot as plt
                plt.close(fig)
            except Exception:
                pass
        self.figures = []
