"""
Center Panel - 80% width, Dynamic Table with Tabs
Includes status bar between navigation and selection controls
Fully converted to ttkbootstrap with minimal borders
FIXED: Added null checks and background processing for large datasets
ADDED: Copy/Paste functionality (Ctrl+C, Ctrl+V)
FIXED: Field panel selection sync — notifies active field panel on every selection change
"""

import sys
import tkinter as tk
from tkinter import messagebox
import ttkbootstrap as ttk
from ttkbootstrap.constants import *
from collections import Counter
import os
import json
import threading
import time
from ui.all_schemes_detail_dialog import generate_explanation_text
from ui import row_style
from ui.row_detail_dialog import short_name
from ui import text_direction as td
from ui.column_fit import ColumnFitter
from ui.table_logic import TableLogic, sort_key as _tl_sort_key

class CenterPanel:
    # Icon map shared by set_status / show_progress / show_operation_complete
    STATUS_ICONS = {
        "info":       "ℹ️",
        "success":    "✅",
        "warning":    "⚠️",
        "error":      "❌",
        "processing": "🔄",
        "import":     "📥",
        "export":     "📤",
        "classification": "🔬",
        "save":       "💾",
        "load":       "📂",
        "delete":     "🗑️",
        "filter":     "🔍",
        "plot":       "📈",
        "macro":      "🎬",
        "plugin":     "🔌",
        "complete":   "✅",
    }

    def __init__(self, parent, app):
        self.app = app
        self.frame = ttk.Frame(parent, bootstyle="dark")

        # State
        self.current_page = 0
        self.page_size = 50
        self.selected_rows = set()
        self.filtered_indices = None

        # >>> COLUMNS SORTING <<<
        self.sort_column = None
        self.sort_reverse = False
        self.sorted_indices = None      # see the property below (column sort -> cached order; else an external order)
        self._tl = TableLogic()         # cached view index (search / class filter / sort), see ui/table_logic.py
        self._view_only = False         # True while an INTERNAL refresh runs (data unchanged, caches stay valid)
        self._bg_again = False

        # Track if this is the first refresh (for auto-sizing columns)
        self._first_refresh = True

        # 🔧 Background processing
        self._refresh_in_progress = False
        self._pending_refresh = False
        self._background_thread = None

        # UI elements
        self.notebook = None
        self.tree = None
        self.search_var = tk.StringVar()
        self.filter_var = tk.StringVar(value="All")

        # Plot types
        self.plot_types = []
        self.ai_plugins = []
        self.current_ai_plugin = None
        self.ai_tab_created = False
        self.console_plugins = []
        self.console_tab_created = False
        self._is_syncing_scroll = False

        # Status bar
        self.status_var = tk.StringVar(value="Ready")
        self.last_classification_summary = ""
        self.last_operation = {'type': 'none'}
        self.last_classification_details = None

        self._build_ui()

    def _build_ui(self):
        """Build center panel with tabs"""
        self.notebook = ttk.Notebook(self.frame, bootstyle="dark")
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=1, pady=1)

        # Area that replaces the notebook while a tool (e.g. the zooarchaeology suite) is open inside the window.
        # It always carries a visible way back to the table.
        self.embed_host = ttk.Frame(self.frame, bootstyle="dark")
        _bar = ttk.Frame(self.embed_host, bootstyle="dark")
        _bar.pack(fill=tk.X, padx=2, pady=2)
        self.embed_back_btn = ttk.Button(_bar, text="◀  Back to Data Table", command=self.hide_embedded,
                                         bootstyle="primary")
        self.embed_back_btn.pack(side=tk.LEFT, padx=2)
        self.embed_title_lbl = ttk.Label(_bar, text="", bootstyle="light", font=("Arial", 10, "bold"))
        self.embed_title_lbl.pack(side=tk.LEFT, padx=12)
        self.embed_area = ttk.Frame(self.embed_host, bootstyle="dark")
        self.embed_area.pack(fill=tk.BOTH, expand=True)

        # Tab 1: Data Table
        self.table_tab = ttk.Frame(self.notebook, bootstyle="dark")
        self.notebook.add(self.table_tab, text="📊 Data Table")
        self._build_table_tab()

        # Tab 2: Plots
        self.plots_tab = ttk.Frame(self.notebook, bootstyle="dark")
        self.notebook.add(self.plots_tab, text="📈 Plots")
        self._build_plots_tab()

    def _build_table_tab(self):
        """Build the data table tab with minimal borders"""
        # ============ FILTER BAR ============
        filter_frame = ttk.Frame(self.table_tab, bootstyle="dark")
        filter_frame.pack(fill=tk.X, padx=1, pady=1)

        ttk.Label(
            filter_frame,
            text="🔍 Search:",
            bootstyle="light"
        ).pack(side=tk.LEFT)

        self.search_var.trace("w", lambda *a: self._schedule_filter())
        self.search_entry = ttk.Entry(
            filter_frame,
            textvariable=self.search_var,
            width=30,
            bootstyle="light"
        )
        self.search_entry.pack(side=tk.LEFT, padx=5)

        ttk.Label(
            filter_frame,
            text="Filter:",
            bootstyle="light"
        ).pack(side=tk.LEFT, padx=5)

        ttk.Button(
            filter_frame,
            text="↺ Clear Sort",
            command=self.clear_sort,
            bootstyle="secondary"
        ).pack(side=tk.LEFT, padx=5)

        self.filter_combo = ttk.Combobox(
            filter_frame,
            textvariable=self.filter_var,
            values=["All"],
            state="readonly",
            width=15,
            bootstyle="light"
        )
        self.filter_combo.pack(side=tk.LEFT, padx=5)
        self.filter_combo.bind('<<ComboboxSelected>>', lambda e: self._schedule_filter())

        ttk.Button(
            filter_frame,
            text="Clear",
            command=self._clear_filter,
            bootstyle="secondary"
        ).pack(side=tk.LEFT, padx=5)

        ttk.Button(
            filter_frame,
            text="↔ Reset Columns",
            command=self._reset_column_widths,
            bootstyle="secondary"
        ).pack(side=tk.LEFT, padx=5)

        self.sel_label = ttk.Label(
            filter_frame,
            text="Selected: 0",
            bootstyle="light"
        )
        self.sel_label.pack(side=tk.RIGHT, padx=10)

        # ============ TABLE with MINIMAL BORDERS ============
        table_container = ttk.Frame(self.table_tab, bootstyle="dark")
        table_container.pack(fill=tk.BOTH, expand=True, padx=1, pady=1)

        # Create treeview with minimal border
        self.tree = ttk.Treeview(
            table_container,
            show="headings",
            height=20
        )

        self.tree.bind("<Button-1>", self._on_tree_click)

        # Scrollbars - minimal styling
        vsb = ttk.Scrollbar(
            table_container,
            orient="vertical",
            command=self.tree.yview,
            bootstyle="dark-round"
        )
        hsb = ttk.Scrollbar(
            table_container,
            orient="horizontal",
            command=self.tree.xview,
            bootstyle="dark-round"
        )
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)

        # Grid layout with no extra borders
        self.tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")

        table_container.grid_rowconfigure(0, weight=1)
        table_container.grid_columnconfigure(0, weight=1)

        # Bindings
        self.tree.bind("<ButtonRelease-3>", self._show_context_menu)      # Windows / Linux
        self.tree.bind("<ButtonRelease-2>", self._show_context_menu)      # macOS alt
        if sys.platform == "darwin":
            # macOS ctrl-click = right-click. On Windows / Linux Ctrl+click adds to the selection.
            self.tree.bind("<Control-ButtonRelease-1>", self._show_context_menu)
        self.tree.bind("<<TreeviewSelect>>", self._on_tree_select)   # keyboard / native selection
        self.tree.bind("<Double-1>", self._on_double_click)

        # Mouse wheel for scroll sync
        self.tree.bind("<MouseWheel>", self._on_tree_mousewheel)
        self.tree.bind("<Button-4>", self._on_tree_mousewheel)
        self.tree.bind("<Button-5>", self._on_tree_mousewheel)

        # ============ COPY/PASTE KEYBOARD SHORTCUTS ============
        self._setup_copy_paste()

        self._configure_row_colors()

        # Columns fit their content and the window; manual drags are kept.
        self.fitter = ColumnFitter(self.tree)
        self._fit_sig = None
        self._selection_listeners = []   # callables(rows, source) told whenever the selection changes
        self._embedded_current = None    # tool shown in place of the table (see show_embedded)
        self._logical_cells = {}      # row iid -> the cells as stored (the tree shows them reordered for RTL)
        self._default_anchor = {}     # column -> its normal alignment (RTL columns are right-aligned)

    def _setup_copy_paste(self):
        """Setup keyboard shortcuts for copy/paste"""
        self.tree.bind("<Control-c>", self.copy_selection)
        self.tree.bind("<Control-C>", self.copy_selection)
        self.tree.bind("<Control-v>", self.paste_from_clipboard)
        self.tree.bind("<Control-V>", self.paste_from_clipboard)

        # Also bind to the frame for when tree doesn't have focus
        self.frame.bind("<Control-c>", self.copy_selection)
        self.frame.bind("<Control-C>", self.copy_selection)
        self.frame.bind("<Control-v>", self.paste_from_clipboard)
        self.frame.bind("<Control-V>", self.paste_from_clipboard)

    def copy_selection(self, event=None):
        """Copy selected rows to clipboard in tab-separated format (excel-friendly)"""
        if not self.selected_rows:
            # If no rows selected, copy the current page
            self._copy_current_page()
            return

        # Get all samples
        all_samples = self.app.data_hub.get_all()
        columns = self.tree["columns"][1:]  # Skip checkbox column

        # Build data rows
        rows = []

        for idx in sorted(self.selected_rows):
            if idx < len(all_samples):
                sample = all_samples[idx]
                row_data = []
                for col in columns:
                    value = sample.get(col, "")
                    # Format numbers nicely
                    if isinstance(value, (int, float)):
                        if abs(value) < 0.01 or abs(value) > 1000:
                            row_data.append(f"{value:.2e}")
                        elif value == int(value):
                            row_data.append(str(int(value)))
                        else:
                            row_data.append(f"{value:.2f}")
                    else:
                        row_data.append(str(value) if value is not None else "")
                rows.append("\t".join(row_data))

        # Copy to clipboard
        if rows:
            clipboard_text = "\n".join(rows)
            self.tree.clipboard_clear()
            self.tree.clipboard_append(clipboard_text)
            self.set_status(f"📋 Copied {len(rows)} rows to clipboard", "success")
        else:
            self.set_status("No data to copy", "warning")

    def _copy_current_page(self):
        """Copy current page data to clipboard"""
        all_samples = self.app.data_hub.get_all()
        columns = self.tree["columns"][1:]

        # Get current page indices
        start = self.current_page * self.page_size
        end = min(start + self.page_size, len(all_samples))

        rows = []
        # Add header
        rows.append("\t".join(columns))

        for idx in range(start, end):
            if idx < len(all_samples):
                sample = all_samples[idx]
                row_data = []
                for col in columns:
                    value = sample.get(col, "")
                    if isinstance(value, (int, float)):
                        if abs(value) < 0.01 or abs(value) > 1000:
                            row_data.append(f"{value:.2e}")
                        elif value == int(value):
                            row_data.append(str(int(value)))
                        else:
                            row_data.append(f"{value:.2f}")
                    else:
                        row_data.append(str(value) if value is not None else "")
                rows.append("\t".join(row_data))

        if rows:
            clipboard_text = "\n".join(rows)
            self.tree.clipboard_clear()
            self.tree.clipboard_append(clipboard_text)
            self.set_status(f"📋 Copied page {self.current_page + 1} to clipboard", "success")

    def paste_from_clipboard(self, event=None):
        """Paste tab-separated data from clipboard into the table"""
        try:
            # Get clipboard content
            clipboard_text = self.tree.clipboard_get()
            if not clipboard_text.strip():
                return

            # Parse the data
            lines = clipboard_text.strip().split('\n')
            if not lines:
                return

            # Get columns (excluding checkbox)
            columns = self.tree["columns"][1:]

            # Check if first line might be headers
            first_line = lines[0].split('\t')
            start_line = 0

            # If first line contains non-numeric headers, skip it
            if len(first_line) == len(columns) and not all(self._is_number(x) for x in first_line):
                start_line = 1

            # Get selected rows or use current page
            target_indices = sorted(self.selected_rows) if self.selected_rows else []

            if not target_indices:
                # If no selection, ask where to paste
                self._show_paste_dialog(lines, columns, start_line)
                return

            # Paste to selected rows
            self._paste_to_rows(lines, columns, target_indices, start_line)

        except tk.TclError:
            self.set_status("Clipboard is empty", "warning")
        except Exception as e:
            self.set_status(f"Paste failed: {str(e)[:50]}", "error")

    def _is_number(self, s):
        """Check if string can be converted to number"""
        try:
            float(s)
            return True
        except ValueError:
            return False

    def _show_paste_dialog(self, lines, columns, start_line):
        """Show dialog to choose paste location"""
        dialog = ttk.Toplevel(self.app.root)
        dialog.title("Paste Options")
        dialog.geometry("400x200")
        dialog.transient(self.app.root)
        dialog.grab_set()

        frame = ttk.Frame(dialog, padding=20)
        frame.pack(fill=tk.BOTH, expand=True)

        ttk.Label(
            frame,
            text="Where would you like to paste the data?",
            font=("Arial", 11, "bold")
        ).pack(pady=10)

        data_rows = len(lines) - start_line
        ttk.Label(
            frame,
            text=f"Clipboard contains {data_rows} rows of data"
        ).pack(pady=5)

        def paste_at_cursor():
            """Paste at current position (append)"""
            total_rows = self.app.data_hub.row_count()
            target_indices = list(range(total_rows, total_rows + data_rows))
            self._paste_to_rows(lines, columns, target_indices, start_line)
            dialog.destroy()

        def paste_replace():
            """Replace current page"""
            start = self.current_page * self.page_size
            target_indices = list(range(start, start + data_rows))
            self._paste_to_rows(lines, columns, target_indices, start_line)
            dialog.destroy()

        def paste_new():
            """Create new rows"""
            self._paste_as_new_rows(lines, columns, start_line)
            dialog.destroy()

        button_frame = ttk.Frame(frame)
        button_frame.pack(pady=20)

        ttk.Button(
            button_frame,
            text="Append as New Rows",
            command=paste_new,
            bootstyle="primary",
            width=20
        ).pack(pady=5)

        ttk.Button(
            button_frame,
            text="Replace Current Page",
            command=paste_replace,
            bootstyle="secondary",
            width=20
        ).pack(pady=5)

        ttk.Button(
            button_frame,
            text="Cancel",
            command=dialog.destroy,
            bootstyle="secondary",
            width=20
        ).pack(pady=5)

    def _paste_to_rows(self, lines, columns, target_indices, start_line):
        """Paste data to specific rows"""
        updated_count = 0

        for i, line in enumerate(lines[start_line:start_line + len(target_indices)]):
            if i >= len(target_indices):
                break

            values = line.split('\t')
            target_idx = target_indices[i]

            # Update each column
            updates = {}
            for j, col in enumerate(columns):
                if j < len(values) and values[j].strip():
                    # Try to convert to appropriate type
                    val = values[j].strip()
                    if self._is_number(val):
                        if '.' in val:
                            updates[col] = float(val)
                        else:
                            updates[col] = int(val)
                    else:
                        updates[col] = val

            if updates:
                self.app.data_hub.update_row(target_idx, updates)
                updated_count += 1

        self._refresh_view()
        self.set_status(f"📋 Pasted {updated_count} rows", "success")

    def _paste_as_new_rows(self, lines, columns, start_line):
        """Create new rows from pasted data"""
        new_rows = []

        for line in lines[start_line:]:
            if not line.strip():
                continue

            values = line.split('\t')
            new_row = {}

            for j, col in enumerate(columns):
                if j < len(values) and values[j].strip():
                    val = values[j].strip()
                    if self._is_number(val):
                        if '.' in val:
                            new_row[col] = float(val)
                        else:
                            new_row[col] = int(val)
                    else:
                        new_row[col] = val

            if new_row:
                new_rows.append(new_row)

        if new_rows:
            # Add to data hub
            for row in new_rows:
                self.app.data_hub.add_row(row)

            self._refresh_view()
            self.set_status(f"📋 Added {len(new_rows)} new rows", "success")

    def _configure_row_colors(self):
        """Configure row colors from color manager"""
        configured_tags = set()
        for classification in self.app.color_manager.get_all_classifications():
            bg_color = self.app.color_manager.get_background(classification)
            fg_color = self.app.color_manager.get_foreground(classification)

            if classification not in configured_tags:
                self.tree.tag_configure(
                    classification,
                    background=bg_color,
                    foreground=fg_color
                )
                configured_tags.add(classification)

            upper = classification.upper()
            if upper not in configured_tags:
                self.tree.tag_configure(
                    upper,
                    background=bg_color,
                    foreground=fg_color
                )
                configured_tags.add(upper)

        # Configure special tags
        self.tree.tag_configure('ALL_MATCHED', background='#1a4a2e', foreground='white')
        self.tree.tag_configure('ALL_NONE', background=row_style.NONE_COLORS[0], foreground=row_style.NONE_COLORS[1])
        self.tree.tag_configure('UNCLASSIFIED', background='#3b3b3b', foreground='white')

    def _build_plots_tab(self):
        """Build the plots tab with immediate plotter UI loading"""
        ctrl_frame = ttk.Frame(self.plots_tab, bootstyle="dark")
        ctrl_frame.pack(fill=tk.X, padx=2, pady=2)

        ttk.Label(
            ctrl_frame,
            text="Plot type:",
            bootstyle="light"
        ).pack(side=tk.LEFT, padx=5)

        self.plot_type_var = tk.StringVar()
        self.plot_type_combo = ttk.Combobox(
            ctrl_frame,
            textvariable=self.plot_type_var,
            state="readonly",
            width=30,
            bootstyle="light"
        )
        self.plot_type_combo.pack(side=tk.LEFT, padx=5)

        # Generate Plot button
        self.plot_btn = ttk.Button(
            ctrl_frame,
            text="🎨 Generate Plot",
            command=self._generate_plot,
            bootstyle="primary"
        )
        self.plot_btn.pack(side=tk.LEFT, padx=5)

        # Bind selection to immediately load the plotter UI
        self.plot_type_combo.bind('<<ComboboxSelected>>', self._load_plotter_ui)

        self.plot_area = ttk.Frame(
            self.plots_tab,
            bootstyle="dark"
        )
        self.plot_area.pack(fill=tk.BOTH, expand=True, padx=2, pady=2)

    def _create_console_tab(self):
        """Create the console tab with dropdown selector"""
        self.console_tab = ttk.Frame(self.notebook, bootstyle="dark")
        self.notebook.add(self.console_tab, text="💻 Console")

        selector_frame = ttk.Frame(self.console_tab, bootstyle="dark")
        selector_frame.pack(fill=tk.X, padx=2, pady=2)

        ttk.Label(
            selector_frame,
            text="Console:",
            bootstyle="light"
        ).pack(side=tk.LEFT, padx=5)

        self.console_var = tk.StringVar()
        self.console_combo = ttk.Combobox(
            selector_frame,
            textvariable=self.console_var,
            state="readonly",
            width=30,
            bootstyle="light"
        )
        self.console_combo.pack(side=tk.LEFT, padx=5)
        self.console_combo.bind('<<ComboboxSelected>>', self._switch_console)

        self.console_container = ttk.Frame(self.console_tab, bootstyle="dark")
        self.console_container.pack(fill=tk.BOTH, expand=True, padx=2, pady=2)

        self.console_tab_created = True
        self._update_console_dropdown()

    def _update_console_dropdown(self):
        """Update the console dropdown with available consoles"""
        if not self.console_tab_created or not self.console_plugins:
            return

        values = [f"{icon} {name}" for name, icon, _ in self.console_plugins]
        self.console_combo['values'] = values
        if values:
            self.console_combo.current(0)
            self._switch_console()

    def _switch_console(self, event=None):
        """Switch to selected console"""
        if not self.console_plugins or not self.console_var.get():
            return

        selected = self.console_var.get()
        for name, icon, instance in self.console_plugins:
            if f"{icon} {name}" == selected:
                for widget in self.console_container.winfo_children():
                    widget.destroy()
                instance.create_tab(self.console_container)
                break

    def _create_ai_tab(self):
        """Create AI assistant tab"""
        self.ai_tab = ttk.Frame(self.notebook, bootstyle="dark")
        self.notebook.add(self.ai_tab, text="🤖 AI Assistant")

        selector_frame = ttk.Frame(self.ai_tab, bootstyle="dark")
        selector_frame.pack(fill=tk.X, padx=2, pady=2)

        ttk.Label(
            selector_frame,
            text="Assistant:",
            bootstyle="light"
        ).pack(side=tk.LEFT, padx=5)

        self.ai_var = tk.StringVar()
        self.ai_combo = ttk.Combobox(
            selector_frame,
            textvariable=self.ai_var,
            state="readonly",
            width=30,
            bootstyle="light"
        )
        self.ai_combo.pack(side=tk.LEFT, padx=5)
        self.ai_combo.bind('<<ComboboxSelected>>', self._switch_ai)

        self.ai_container = ttk.Frame(self.ai_tab, bootstyle="dark")
        self.ai_container.pack(fill=tk.BOTH, expand=True, padx=2, pady=2)

        self.ai_tab_created = True
        self._update_ai_dropdown()

    def _update_ai_dropdown(self):
        """Update AI assistant dropdown"""
        if not self.ai_tab_created or not self.ai_plugins:
            return

        values = [f"{icon} {name}" for name, icon, _ in self.ai_plugins]
        self.ai_combo['values'] = values
        if values:
            self.ai_combo.current(0)
            self._switch_ai()

    def _switch_ai(self, event=None):
        """Switch AI assistant"""
        if not self.ai_plugins or not self.ai_var.get():
            return

        selected = self.ai_var.get()
        for name, icon, instance in self.ai_plugins:
            if f"{icon} {name}" == selected:
                for widget in self.ai_container.winfo_children():
                    widget.destroy()
                if hasattr(instance, 'create_tab'):
                    instance.create_tab(self.ai_container)
                elif hasattr(instance, 'query'):
                    # provider plugins (Claude, ChatGPT, Gemini ...) only supply query() and show_settings()
                    from ui.ai_chat_tab import AIChatTab
                    AIChatTab(instance, self.app).build(self.ai_container)
                break

    def add_tab_plugin(self, plugin_id, plugin_name, plugin_icon, plugin_instance):
        """Add a plugin that gets its own dedicated tab (replaces its old tab if it already has one,
        e.g. when plugins are loaded a second time)"""
        if self.has_tab_plugin(plugin_id):
            self.remove_tab_plugin(plugin_id)
        tab_frame = ttk.Frame(self.notebook, bootstyle="dark")
        plugin_instance.create_tab(tab_frame)
        tab_text = f"{plugin_icon} {plugin_name}"

        tab_count = self.notebook.index("end")
        if tab_count > 1:
            insert_pos = 2
        else:
            insert_pos = tab_count

        try:
            self.notebook.insert(insert_pos, tab_frame, text=tab_text)
        except tk.TclError:
            self.notebook.add(tab_frame, text=tab_text)
        if not hasattr(self, '_plugin_tab_frames'):
            self._plugin_tab_frames = {}
        self._plugin_tab_frames[plugin_id] = tab_frame

    def has_tab_plugin(self, plugin_id):
        return plugin_id in getattr(self, '_plugin_tab_frames', {})

    def remove_tab_plugin(self, plugin_id):
        """Remove a tab previously added by add_tab_plugin."""
        frame = getattr(self, '_plugin_tab_frames', {}).pop(plugin_id, None)
        if frame is None:
            return
        try:
            self.notebook.forget(frame)
            frame.destroy()
        except Exception:
            pass

    def add_console_plugin(self, console_name, console_icon, console_instance):
        """Add a console plugin to the console dropdown"""
        for existing_name, existing_icon, _ in self.console_plugins:
            if existing_name == console_name and existing_icon == console_icon:
                return

        self.console_plugins.append((console_name, console_icon, console_instance))

        if not self.console_tab_created:
            self._create_console_tab()
        else:
            self._update_console_dropdown()

    def add_ai_plugin(self, plugin_name, plugin_icon, plugin_instance):
        """Add an AI plugin to the AI assistant dropdown"""
        for existing_name, existing_icon, _ in self.ai_plugins:
            if existing_name == plugin_name and existing_icon == plugin_icon:
                return

        self.ai_plugins.append((plugin_name, plugin_icon, plugin_instance))

        if not self.ai_tab_created:
            self._create_ai_tab()
        else:
            self._update_ai_dropdown()

    # ------------------------------------------------------------------
    # Cached view index (ui/table_logic.py)
    # ------------------------------------------------------------------
    def _logic(self):
        tl = self.__dict__.get('_tl')
        if tl is None:
            tl = self._tl = TableLogic()
        return tl

    @property
    def sorted_indices(self):
        """Master row order: the cached order of the active column sort, else an order set from outside
        (e.g. the HUD sort of the right panel), else None."""
        col = getattr(self, 'sort_column', None)
        if col is not None:
            tl = self._logic()
            rev = getattr(self, 'sort_reverse', False)
            o = tl.peek_order(col, rev)
            if o is None:
                samples = self.app.data_hub.get_all()
                if 0 < len(samples) <= 20000:
                    o = tl.order(samples, col, rev, self._hub_stamp())
            return o
        return self.__dict__.get('_si')

    @sorted_indices.setter
    def sorted_indices(self, value):
        self._si = value

    def _hub_stamp(self):
        return getattr(self.app.data_hub, '_last_change_time', None)

    def _view_state(self):
        """Everything the view depends on, read on the calling (main) thread."""
        right = self.app.right
        return dict(
            query=self.search_var.get().lower().strip(),
            class_filter=self.filter_var.get(),
            results=getattr(right, 'classification_results', []),
            col=getattr(self, 'sort_column', None),
            rev=getattr(self, 'sort_reverse', False),
            ext_order=self.__dict__.get('_si'),
            stamp=self._hub_stamp())

    def _compute_view(self, state, build=True):
        return self._logic().view(self.app.data_hub.get_all(), build=build, **state)

    def _current_view(self):
        return self._compute_view(self._view_state())

    def _view_total(self):
        return self._current_view().total

    def _refresh_view(self):
        """Refresh after a change of view state only (page, search, filter, sort): caches stay valid."""
        self._view_only = True
        try:
            self._refresh()
        finally:
            self._view_only = False

    def on_data_changed(self, event, *args):
        hub = self.app.data_hub
        self._logic().on_event(event, args, hub.get_all(), self._hub_stamp())
        self._schedule_refresh()

    def _schedule_filter(self):
        """Schedule filter operation with debouncing"""
        if hasattr(self, '_filter_after_id'):
            self.frame.after_cancel(self._filter_after_id)
        self._filter_after_id = self.frame.after(300, self._apply_filter)

    def _schedule_refresh(self):
        """Schedule refresh with debouncing"""
        if hasattr(self, '_refresh_after_id'):
            self.frame.after_cancel(self._refresh_after_id)
        self._refresh_after_id = self.frame.after(100, self._refresh_view)

    def _refresh(self):
        """Refresh table with background processing for large datasets"""
        # 🔧 Prevent concurrent refreshes
        if self._refresh_in_progress:
            self._pending_refresh = True
            return

        self._refresh_in_progress = True

        try:
            if not self._view_only:
                # called from outside (plugins, right panels ...): rows may have changed without an event
                self._logic().invalidate()

            # Get total row count
            total_rows = self.app.data_hub.row_count()

            # Large dataset: heavy processing in background, unless the view is already cached (O(page))
            if total_rows > 1000 and self._compute_view(self._view_state(), build=False) is None:
                self._refresh_background()
            else:
                self._refresh_ui()
        finally:
            self._refresh_in_progress = False

        # Check if another refresh was requested while we were busy
        if self._pending_refresh:
            self._pending_refresh = False
            self.frame.after(10, self._refresh)

    def _refresh_background(self):
        """Build the view in a background thread (cache miss on a large table)"""
        self.set_status("Processing data...", "processing")

        # A build is already running: run once more when it is done (the state may have changed)
        if self._background_thread and self._background_thread.is_alive():
            self._bg_again = True
            return

        state = self._view_state()          # read widgets on the main thread

        def worker():
            view = self._compute_view(state)
            # Schedule UI update on main thread
            self.frame.after(0, lambda: self._update_ui_with_filtered(view))

        self._background_thread = threading.Thread(target=worker, daemon=True)
        self._background_thread.start()

    def _process_filtering(self, all_samples, all_results, search, filter_class):
        """Reference (old) filtering: [(idx, sample)] in natural order. Not used by the table any more
        (see ui/table_logic.py); kept because tests and callers pin its behaviour.
        `search` must already be lower-cased and stripped."""
        filtered = []

        for idx, sample in enumerate(all_samples):
            # Search filter
            if search:
                if not any(search in str(v).lower() for v in sample.values() if v is not None):
                    continue

            # Classification filter
            if filter_class and filter_class != "All":
                cls = ''
                if idx < len(all_results) and all_results[idx]:
                    cls = all_results[idx].get('classification', '')
                if not cls:
                    cls = (sample.get('Auto_Classification') or
                          sample.get('Classification') or '')
                if cls != filter_class:
                    continue

            filtered.append((idx, sample))

        return filtered

    def _update_ui_with_filtered(self, view):
        """Update UI with the view built by the background thread"""
        self.filtered_indices = view.seq
        self._refresh_ui_with_filtered(view)
        self.clear_status()
        if self._bg_again or view.gen != self._logic().gen:
            self._bg_again = False
            self._refresh_view()

    def _refresh_ui(self):
        """Refresh UI directly (small datasets, or a cached view)"""
        view = self._current_view()
        self.filtered_indices = view.seq
        self._refresh_ui_with_filtered(view)

    def _refresh_ui_with_filtered(self, view):
        """Common UI update: renders only the current page of `view` (a table_logic.View)"""
        total = view.total

        # =====================================================
        # PAGINATION (O(page))
        # =====================================================
        start = self.current_page * self.page_size
        page_actual_indices = view.page(start, self.page_size)
        all_rows = self.app.data_hub.get_all()
        samples = [all_rows[i] for i in page_actual_indices]

        all_columns = self.app.data_hub.get_column_names()

        # ============ PRIORITY COLUMN ORDER ============
        priority_order = [
            "Sample_ID", "Notes", "Museum_Code", "Date", "Latitude", "Longitude",
        ]

        early_metadata = [
            "Depth_cm", "C14_age_BP", "C14_error",
            "Zr_ppm", "Nb_ppm", "Ba_ppm", "Rb_ppm", "Cr_ppm", "Ni_ppm",
            "SiO2_wt", "TiO2_wt", "Al2O3_wt", "Fe2O3_T_wt",
        ]

        classification_columns = [
            "Auto_Classification", "TAS_Classification", "Weathering_State",
            "Enrichment_Status", "Planetary_Analog", "Provenance_Fingerprint",
            "CIPW_Category", "Anomaly_Status", "Eruption_Style",
            "Slag_Basicity_Class", "Magmatic_Series", "Collagen_Status",
            "Apatite_Classification", "Trophic_Level", "Estimated_Firing_Temp",
            "Chondrite_Class", "Carbonate_Type", "Bone_Preservation_Status",
            "Pollution_Grade_Igeo", "Glass_Family_Type", "Shock_Stage",
            "Weathering_Grade", "Exploration_Priority", "REE_Pattern_Type",
            "Wentworth_Class", "Salinity_Class", "Sodicity_Class",
            "USDA_Texture_Class", "Full_USDA_Class", "Hardness_Level",
            "Dietary_Group", "IUGS_Volcanic_Class", "TAS_Magmatic_Series",
            "Auto_Confidence", "Flag_For_Review", "Display_Color"
        ]

        final_cols = ["☐"]

        for col in priority_order:
            if col in all_columns and col not in final_cols:
                final_cols.append(col)

        for col in early_metadata:
            if col in all_columns and col not in final_cols:
                final_cols.append(col)

        for col in classification_columns:
            if col in all_columns and col not in final_cols:
                final_cols.append(col)

        remaining = sorted([
            col for col in all_columns
            if col not in final_cols
            and col not in ["☐", "Display_Color", "Auto_Classification_Color"]
        ])

        final_cols.extend(remaining)

        # Update tree columns if needed
        if list(self.tree["columns"]) != final_cols:
            self._update_tree_columns(final_cols, priority_order, classification_columns)

        # Clear existing items
        self.tree.delete(*self.tree.get_children())

        # Insert new items with null checks
        self._logical_cells = {}
        page_logical = []
        for i, sample in enumerate(samples):
            # 🔐 Null check for sample
            if sample is None:
                continue

            actual_idx = page_actual_indices[i]
            checkbox = "☑" if actual_idx in self.selected_rows else "☐"
            values = [checkbox]
            shown = None                      # cells as displayed (picture paths shortened to the file name)

            for col in final_cols[1:]:
                # 🔐 Null check for value
                val = sample.get(col)
                if val is None or val == "":
                    values.append("")
                elif isinstance(val, (int, float)):
                    if abs(val) < 0.01 or abs(val) > 1000:
                        values.append(f"{val:.2e}")
                    elif val == int(val):
                        values.append(str(int(val)))
                    else:
                        values.append(f"{val:.2f}")
                else:
                    if col in classification_columns and len(str(val)) > 30:
                        values.append(str(val)[:27] + "...")
                    else:
                        values.append(str(val))

            # Tag logic with null checks
            tag = self._get_row_tag(actual_idx, sample)
            row_style.ensure_tag(self.tree, self.app.color_manager, tag)

            item_id = f"row_{actual_idx}"
            try:
                # Tk draws text left to right, so right-to-left text is reordered for display only; the stored
                # (logical) text is kept for editing, copying, sorting and saving.
                self._logical_cells[item_id] = tuple(values)
                page_logical.append(values)
                # a picture column shows just the file name; the full path stays in the data and in the row view
                # (double-click), and editing / copying use the stored text
                shown = [short_name(v) for v in values]
                self.tree.insert("", tk.END, iid=item_id, values=tuple(td.visual(v) for v in shown), tags=(tag,))
            except tk.TclError:
                # Item might already exist, skip
                pass

        self._align_rtl_columns(final_cols, page_logical)

        sig = (tuple(final_cols), total)
        if sig != self._fit_sig:
            self._fit_sig = sig
            self.fitter.fit()
        else:
            self.fitter.reflow()
        self._first_refresh = False

        self._sync_selection_visuals()
        pages = (total + self.page_size - 1) // self.page_size if total > 0 else 1
        self.app.update_pagination(self.current_page, pages, total)
        self._notify_selection_changed()

    def _update_tree_columns(self, final_cols, priority_order, classification_columns):
        """Update tree columns with proper configuration"""
        self.tree["columns"] = final_cols
        for col in final_cols:
            if col == "☐":
                self.tree.heading(col, text="")
                self.tree.column(col, width=30, anchor=tk.CENTER, stretch=False)
            else:
                display_name = self._get_display_name(col)
                self.tree.heading(col, text=td.visual(display_name), anchor=tk.CENTER)

                if col in priority_order[:2]:
                    self.tree.column(col, width=150, anchor=tk.W, minwidth=100)
                elif col in priority_order[2:]:
                    self.tree.column(col, width=120, anchor=tk.W, minwidth=80)
                elif col in classification_columns:
                    self.tree.column(col, width=130, anchor=tk.W, minwidth=100)
                elif col == "Auto_Confidence":
                    self.tree.column(col, width=70, anchor=tk.CENTER, minwidth=50)
                elif col == "Flag_For_Review":
                    self.tree.column(col, width=50, anchor=tk.CENTER, minwidth=40)
                else:
                    self.tree.column(col, width=100, anchor=tk.CENTER, minwidth=60)
            self._default_anchor[col] = str(self.tree.column(col, "anchor"))

    def _align_rtl_columns(self, columns, rows):
        """Right-align a column when most of its visible cells are right-to-left text (Hebrew, Arabic ...)."""
        for ci, col in enumerate(columns):
            if col == "☐":
                continue
            rtl = td.is_rtl_dominant(r[ci] for r in rows if ci < len(r))
            want = tk.E if rtl else self._default_anchor.get(col, tk.CENTER)
            try:
                if str(self.tree.column(col, "anchor")) != str(want):
                    self.tree.column(col, anchor=want)
            except tk.TclError:
                pass

    def _logical_value(self, item, col_idx, fallback=""):
        """The cell text as stored (not the reordered display text)."""
        cells = self._logical_cells.get(item)
        if cells is not None and 0 <= col_idx < len(cells):
            return cells[col_idx]
        return fallback

    def _get_row_tag(self, actual_idx, sample):
        """Tag (= colour) for a row: its best *specific* classification."""
        right = self.app.right
        if hasattr(right, 'all_mode') and right.all_mode:
            all_results = getattr(right, 'all_results', None)
            if all_results and actual_idx < len(all_results) and all_results[actual_idx] is not None:
                best, _conf, _n = row_style.summarize_results(all_results[actual_idx])
                return best if best else row_style.TAG_NONE
            return row_style.TAG_NONE

        tag = "UNCLASSIFIED"
        if hasattr(right, 'classification_results') and actual_idx < len(right.classification_results):
            result = right.classification_results[actual_idx]
            if result and result.get('classification'):
                tag = result['classification']
        if tag == "UNCLASSIFIED":
            for class_col in ["Auto_Classification", "TAS_Classification", "Weathering_State"]:
                if class_col in sample and sample[class_col] and sample[class_col] != "UNCLASSIFIED":
                    tag = sample[class_col]
                    break
        if tag != "UNCLASSIFIED" and not row_style.is_specific_match(tag) \
                and str(tag).upper() != row_style.REVIEW_LABEL:
            tag = "UNCLASSIFIED"          # "INSUFFICIENT DATA" etc. is not a class
        return tag

    def auto_size_columns(self, tree, samples, force=False):
        """Auto-size columns based on content with null checks"""
        if not samples or not tree.get_children():
            return

        columns = tree["columns"]
        col_index = {col: i for i, col in enumerate(columns)}

        for col in columns:
            if col == "☐":
                tree.column(col, width=30, minwidth=30)
                continue

            header_text = self._get_display_name(col)
            max_width = len(header_text) * 8

            idx = col_index[col]
            for item in tree.get_children()[:50]:
                values = tree.item(item, "values")
                if idx < len(values):
                    text = str(values[idx])
                    width = len(text) * 7
                    if width > max_width:
                        max_width = width

            if col in ["Sample_ID", "Notes"]:
                new_width = min(max(100, max_width), 300)
            else:
                new_width = min(max(80, max_width), 200)

            tree.column(col, width=new_width)

    def _on_tree_click(self, event):
        """
        Unified <Button-1> handler for the main treeview.
          heading region  -> column sort
          cell region     -> plain click selects that row only;
                             Ctrl+click adds / removes the row;
                             Shift+click selects the range from the last clicked row.
        """
        region = self.tree.identify("region", event.x, event.y)
        if region == "heading":
            column = self.tree.identify_column(event.x)
            if column and column != "#1":
                col_index = int(column[1:]) - 1
                cols = self.tree["columns"]
                if col_index < len(cols):
                    self._sort_by_column(cols[col_index])
        elif region == "cell":
            item = self.tree.identify_row(event.y)
            if item:
                ctrl = bool(event.state & 0x0004)
                shift = bool(event.state & 0x0001)
                self._toggle_row(item, "range" if shift else "toggle" if ctrl else "replace")
                self.tree.focus(item)
                return "break"   # we manage the selection ourselves

    def _on_column_resize(self, event):
        region = self.tree.identify("region", event.x, event.y)
        if region == "separator":
            self.tree._columns_manually_sized = True

    @staticmethod
    def _row_index(item_id):
        if item_id and str(item_id).startswith('row_'):
            try:
                return int(str(item_id).split('_')[1])
            except (ValueError, IndexError):
                return None
        return None

    def _toggle_row(self, item_id, mode="replace"):
        """Change the row selection.
        mode 'replace': only this row; 'toggle': add/remove this row (Ctrl+click);
        'range': every row between the last clicked row and this one (Shift+click).
        The center table, the checkbox column and the right panel stay in sync."""
        actual_idx = self._row_index(item_id)
        if actual_idx is None:
            return

        if mode == "toggle":
            if actual_idx in self.selected_rows:
                self.selected_rows.discard(actual_idx)
            else:
                self.selected_rows.add(actual_idx)
            self._anchor_idx = actual_idx
        elif mode == "range" and getattr(self, "_anchor_idx", None) is not None:
            order = [self._row_index(c) for c in self.tree.get_children()]
            order = [i for i in order if i is not None]
            if self._anchor_idx in order and actual_idx in order:
                a, b = sorted((order.index(self._anchor_idx), order.index(actual_idx)))
                self.selected_rows = set(order[a:b + 1])
            else:
                self.selected_rows = {actual_idx}
        else:
            self.selected_rows = {actual_idx}
            self._anchor_idx = actual_idx

        self._sync_selection_visuals()
        self._notify_selection_changed()

    def _sync_selection_visuals(self):
        """Make the table (checkbox column + highlighted rows) show self.selected_rows."""
        highlighted = []
        for child in self.tree.get_children():
            idx = self._row_index(child)
            if idx is None:
                continue
            on = idx in self.selected_rows
            values = list(self.tree.item(child, "values"))
            if values and values[0] != ("☑" if on else "☐"):
                values[0] = "☑" if on else "☐"
                self.tree.item(child, values=tuple(values))
            if on:
                highlighted.append(child)
        try:
            self.tree.selection_set(highlighted)
        except tk.TclError:
            pass
        self.sel_label.config(text=f"Selected: {len(self.selected_rows)}")

    def _on_tree_select(self, event=None):
        """Native selection (keyboard arrows, Shift+arrows) -> selected_rows. Rows on other
        pages stay selected. Does nothing when the table already shows selected_rows."""
        page = {self._row_index(c) for c in self.tree.get_children()} - {None}
        shown = {self._row_index(c) for c in self.tree.selection()} - {None}
        if shown == (self.selected_rows & page):
            return
        self.selected_rows = (self.selected_rows - page) | shown
        self._sync_selection_visuals()
        self._notify_selection_changed()

    def select_all(self):
        total = self.app.data_hub.row_count()
        self.selected_rows.update(range(total))
        self._notify_selection_changed()
        self._refresh_view()

    def deselect_all(self):
        self.selected_rows.clear()
        self._notify_selection_changed()
        self._refresh_view()

    def _notify_selection_changed(self, source=None):
        """Notify all listeners of selection change, including active field panels."""
        count = len(self.selected_rows)

        # If in all-schemes mode, show multi-match count
        if hasattr(self.app.right, 'all_mode') and self.app.right.all_mode:
            multi_count = 0
            for idx in self.selected_rows:
                if (hasattr(self.app.right, 'all_results') and
                    idx < len(self.app.right.all_results) and
                    self.app.right.all_results[idx]):
                    for r in self.app.right.all_results[idx]:
                        if r and len(r) > 1 and r[1] not in ['UNCLASSIFIED', 'INVALID_SAMPLE', 'SCHEME_NOT_FOUND', '']:
                            multi_count += 1
                            break
            self.sel_label.config(text=f"Selected: {count} ({multi_count} multi-match)")
        else:
            self.sel_label.config(text=f"Selected: {count}")

        self.app.update_selection(count)

        # ── NEW: push selection to any active field panel ──────────────────
        self._notify_field_panel_selection(self.selected_rows)

        # tools that registered with add_selection_listener (the zooarchaeology suite, ...)
        for cb in list(self._selection_listeners):
            try:
                cb(set(self.selected_rows), source)
            except Exception as exc:                      # a broken listener must not break the table
                print(f"selection listener failed: {exc}")

    def _notify_field_panel_selection(self, selected_rows):
        """
        Tell the currently active field panel (if any) that the row selection
        has changed.  Works for panels loaded via _load_field_panel() as well
        as SpectroscopyPanel / other FieldPanelBase subclasses that live
        directly in app.right.
        """
        # Path 1: a panel was dynamically loaded via _load_field_panel()
        if hasattr(self.app, 'right'):
            active = getattr(self.app.right, '_active_field_panel', None)
            if active is not None and hasattr(active, 'on_selection_changed'):
                try:
                    active.on_selection_changed(set(selected_rows))
                except Exception:
                    pass
                return  # don't double-fire

            # Path 2: right panel itself IS a field panel (e.g. SpectroscopyPanel
            # was set as app.right directly, or it's the panel object stored there)
            if hasattr(self.app.right, 'on_selection_changed'):
                try:
                    self.app.right.on_selection_changed(set(selected_rows))
                except Exception:
                    pass

    # ------------------------------------------------------------------
    # One selection for the whole application
    # ------------------------------------------------------------------
    def add_selection_listener(self, callback):
        """callback(rows: set[int], source) is called after every selection change."""
        if callback not in self._selection_listeners:
            self._selection_listeners.append(callback)

    def remove_selection_listener(self, callback):
        if callback in self._selection_listeners:
            self._selection_listeners.remove(callback)

    def set_selection(self, rows, source=None, reveal=True):
        """Select rows from anywhere (a tool's own specimen list, a plot ...). The table, the right-hand panel and every
        listening tool follow. With a single row the table moves to the page that shows it (when the table is
        hidden behind a tool, it does so as soon as you come back to it)."""
        rows = {int(r) for r in rows}
        if rows == self.selected_rows:
            return
        self.selected_rows = rows
        if len(rows) == 1:
            self._anchor_idx = next(iter(rows))
        if reveal and len(rows) == 1 and self._embedded_current is None:
            self.reveal_row(next(iter(rows)))          # refreshes the table, which also notifies
            return
        if self._embedded_current is None:
            self._sync_selection_visuals()
        self._notify_selection_changed(source=source)

    def _page_of(self, idx):
        """Page of the table that shows data row `idx`; a filter that hides the row is cleared. None if unknown."""
        try:
            view = self._current_view()
            if idx not in view:
                self.search_var.set("")
                self.filter_var.set("All")
                view = self._current_view()
            return view.position(idx) // self.page_size
        except Exception as exc:
            print(f"page lookup failed: {exc}")
            return None

    def reveal_row(self, idx):
        """Show the page that holds data row `idx` and scroll to it."""
        page = self._page_of(idx)
        if page is None:
            return
        if page != self.current_page:
            self.current_page = page
            self._refresh_view()
        else:
            self._sync_selection_visuals()
            self._notify_selection_changed()
        item = f"row_{idx}"
        try:
            if self.tree.exists(item):
                self.tree.see(item)
        except Exception:
            pass

    # ------------------------------------------------------------------
    # Tools shown inside this window instead of the table
    # ------------------------------------------------------------------
    def show_embedded(self, win):
        """Show `win` (an ui.embedded_window.EmbeddedWindow) in place of the notebook."""
        self._embedded_current = win
        for child in self.embed_area.winfo_children():
            child.pack_forget()
        win.pack(fill=tk.BOTH, expand=True)
        try:
            self.embed_title_lbl.config(text=win.title())
        except Exception:
            pass
        self.notebook.pack_forget()
        self.embed_host.pack(fill=tk.BOTH, expand=True, padx=1, pady=1)

    def hide_embedded(self):
        """Back to the data table. The tool keeps its state and reopens where it was."""
        if self._embedded_current is None and not self.embed_host.winfo_ismapped():
            return
        self._embedded_current = None
        self.embed_host.pack_forget()
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=1, pady=1)
        if len(self.selected_rows) == 1:                  # show the specimen that was picked inside the tool
            page = self._page_of(next(iter(self.selected_rows)))
            if page is not None:
                self.current_page = page
        self._refresh()
        if len(self.selected_rows) == 1:
            try:
                item = f"row_{next(iter(self.selected_rows))}"
                if self.tree.exists(item):
                    self.tree.see(item)
            except Exception:
                pass

    def get_selected_indices(self):
        return list(self.selected_rows)

    def prev_page(self):
        if self.current_page > 0:
            self.current_page -= 1
            self._refresh_view()
            if hasattr(self.app.right, '_update_hud'):
                self.app.right._update_hud()

    def go_to_page(self, page):
        """Jump to 0-based `page` (clamped to the pages of the filtered table)."""
        total = self._view_total()
        pages = (total + self.page_size - 1) // self.page_size if total > 0 else 1
        page = max(0, min(int(page), pages - 1))
        if page != self.current_page:
            self.current_page = page
            self._refresh_view()
            if hasattr(self.app.right, '_update_hud'):
                self.app.right._update_hud()

    def next_page(self):
        total = self._view_total()          # rows of the FILTERED table, not of the whole data set
        pages = (total + self.page_size - 1) // self.page_size if total > 0 else 1
        if self.current_page < pages - 1:
            self.current_page += 1
            self._refresh_view()
            if hasattr(self.app.right, '_update_hud'):
                self.app.right._update_hud()

    def _get_display_name(self, column_name):
        if hasattr(self.app, 'chemical_elements'):
            for elem_info in self.app.chemical_elements.values():
                if elem_info.get('standard') == column_name:
                    return elem_info.get('display_name', column_name.replace('_', ' '))

        name = column_name
        if name.endswith('_ppm'):
            return name[:-4] + ' (ppm)'
        elif name.endswith('_pct'):
            return name[:-4] + '%'
        elif name.endswith('_wt'):
            return name[:-3] + '%'
        else:
            return name.replace('_', ' ')

    def _apply_filter(self):
        self.current_page = 0
        self._refresh_view()
        if hasattr(self.app.right, '_update_hud'):
            self.app.right._update_hud()

    def _clear_filter(self):
        self.search_var.set("")
        self.filter_var.set("All")
        self.current_page = 0
        self._refresh_view()
        if hasattr(self.app.right, '_update_hud'):
            self.app.right._update_hud()

    def _on_header_click(self, event):
        """Handle click on column header for sorting"""
        region = self.tree.identify("region", event.x, event.y)
        if region == "heading":
            column = self.tree.identify_column(event.x)
            if column and column != "#1":
                col_index = int(column[1:]) - 1
                col_name = self.tree["columns"][col_index]
                self._sort_by_column(col_name)

    def _sort_by_column(self, column_name):
        """Sort all data by the given column — runs in background thread"""
        if self.sort_column == column_name:
            self.sort_reverse = not self.sort_reverse
        else:
            self.sort_column = column_name
            self.sort_reverse = False

        all_samples = self.app.data_hub.get_all()
        if not all_samples:
            return

        col_snapshot = column_name
        rev_snapshot = self.sort_reverse

        self.set_status("Sorting...", "processing")

        if getattr(self, '_sort_thread', None) and self._sort_thread.is_alive():
            self._sort_generation = getattr(self, '_sort_generation', 0) + 1

        current_gen = getattr(self, '_sort_generation', 0)

        stamp = self._hub_stamp()

        def worker():
            # index-only sort, cached in the table logic (the view uses the same cached list)
            sorted_indices = self._logic().order(all_samples, col_snapshot, rev_snapshot, stamp)
            self.frame.after(0, lambda: self._apply_sort_result(sorted_indices, current_gen))

        self._sort_thread = threading.Thread(target=worker, daemon=True)
        self._sort_thread.start()

    def _apply_sort_result(self, sorted_indices, generation):
        """Called on the main thread once background sort finishes"""
        if generation != getattr(self, '_sort_generation', 0):
            return

        self._update_header_indicators()
        self._refresh_view()        # sorted_indices now reads the cached order of (sort_column, sort_reverse)
        self.clear_status()

        if hasattr(self.app, "right") and hasattr(self.app.right, "update_hud_with_sort"):
            self.app.right.update_hud_with_sort(self.sorted_indices, is_sorted=True)

    def _get_sort_value(self, sample, column_name):
        """Sort key (group, value): 0 number, 1 text (lower-case), 2 empty/missing. Groups always come in this
        order, in both directions; text that parses as nan/inf is text, a native NaN is empty."""
        return _tl_sort_key(sample, column_name)

    def _update_header_indicators(self):
        """Update column headers to show sort direction"""
        for col in self.tree["columns"]:
            if col == "☐":
                continue

            display_name = self._get_display_name(col)
            if col == self.sort_column:
                indicator = " ↑" if not self.sort_reverse else " ↓"
                self.tree.heading(col, text=td.visual(display_name) + indicator)
            else:
                self.tree.heading(col, text=td.visual(display_name))

    def clear_sort(self):
        """Clear sorting and restore natural order"""
        self.sort_column = None
        self.sort_reverse = False
        self.sorted_indices = None

        self._update_header_indicators()
        self._refresh_view()

        if hasattr(self.app, "right") and hasattr(self.app.right, "update_hud_with_sort"):
            self.app.right.update_hud_with_sort(None, False)

    def _reset_column_widths(self):
        """Forget manually dragged widths; fit to content and window again."""
        self.fitter.reset()

    def _on_double_click(self, event):
        """Handle double-click on table"""
        region = self.tree.identify("region", event.x, event.y)
        if region != "cell":
            return

        item = self.tree.identify_row(event.y)
        if not item:
            return

        if item and item.startswith('row_'):
            try:
                sample_idx = int(item.split('_')[1])
            except (ValueError, IndexError):
                return
        else:
            return

        samples = self.app.data_hub.get_all()

        if sample_idx >= len(samples):
            return

        # A field panel decides for itself; otherwise the row view opens: notes, pictures, every field and, below,
        # the classification (with a button for the all-schemes detail).
        if getattr(self.app.right, '_active_field_panel', None) is not None:
            self.app.right._open_sample_detail(sample_idx, samples)
        else:
            from ui.row_detail_dialog import RowDetailDialog
            RowDetailDialog(self.app.root, self.app, samples, sample_idx)

        return "break"

    def _show_classification_explanation(self, sample, classification=None, confidence=None, color=None, derived=None, flag=False):
        """Show detailed explanation for single scheme classification"""
        scheme_name = "Unknown Scheme"
        if hasattr(self.app.right, 'scheme_var'):
            scheme_name = self.app.right.scheme_var.get()

        win = ttk.Toplevel(self.app.root)
        win.title(f"Classification: {sample.get('Sample_ID', 'Unknown')}")
        win.geometry("700x600")
        win.transient(self.app.root)
        win.deiconify()

        def set_grab():
            try:
                win.grab_set()
                win.focus_force()
            except tk.TclError:
                pass
        win.after(100, set_grab)

        main = ttk.Frame(win, padding=10)
        main.pack(fill=tk.BOTH, expand=True)

        header_frame = ttk.Frame(main)
        header_frame.pack(fill=tk.X, pady=(0, 10))

        ttk.Label(
            header_frame,
            text=f"Sample: {sample.get('Sample_ID', 'Unknown')}",
            font=("Arial", 14, "bold"),
            bootstyle="light"
        ).pack(anchor=tk.W)

        if classification is None:
            classification = (sample.get('Final_Classification') or
                            sample.get('Auto_Classification') or
                            sample.get('Classification') or
                            "UNCLASSIFIED")
        if confidence is None:
            confidence = sample.get('Auto_Confidence', 'N/A')
        if color is None:
            color = '#A9A9A9'

        class_frame = ttk.Frame(main)
        class_frame.pack(fill=tk.X, pady=5)

        ttk.Label(
            class_frame,
            text="Classification:",
            font=("Arial", 11, "bold"),
            bootstyle="light"
        ).pack(side=tk.LEFT)

        style = ttk.Style()
        bg = style.colors.get('dark') if hasattr(style, 'colors') else "#2b2b2b"
        fg = self.app.color_manager.get_foreground(classification)

        class_value_label = tk.Label(
            class_frame,
            text=classification,
            font=("Arial", 11),
            bg=bg,
            fg=fg
        )
        class_value_label.pack(side=tk.LEFT, padx=10)

        ttk.Label(
            class_frame,
            text=f"Confidence: {confidence}",
            font=("Arial", 10),
            bootstyle="light"
        ).pack(side=tk.RIGHT)

        ttk.Separator(main, orient=tk.HORIZONTAL, bootstyle="secondary").pack(fill=tk.X, pady=10)

        notebook = ttk.Notebook(main, bootstyle="dark")
        notebook.pack(fill=tk.BOTH, expand=True)

        explanation_frame = ttk.Frame(notebook, padding=10)
        notebook.add(explanation_frame, text="📝 Explanation")

        bg = style.colors.get('dark') if hasattr(style, 'colors') else "#2b2b2b"
        fg = style.colors.get('light') if hasattr(style, 'colors') else "#dddddd"

        text_widget = tk.Text(
            explanation_frame,
            wrap=tk.WORD,
            font=("TkDefaultFont", 11),
            height=20,
            bg=bg,
            fg=fg,
            insertbackground=fg,
            relief=tk.FLAT,
            bd=0
        )
        scrollbar = ttk.Scrollbar(
            explanation_frame,
            command=text_widget.yview,
            bootstyle="dark-round"
        )
        text_widget.configure(yscrollcommand=scrollbar.set)

        text_widget.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        explanation = self._generate_single_scheme_explanation(scheme_name, classification, sample)
        text_widget.insert(tk.END, explanation)
        text_widget.config(state=tk.DISABLED)

        raw_frame = ttk.Frame(notebook, padding=10)
        notebook.add(raw_frame, text="📋 All Fields")

        raw_text = tk.Text(
            raw_frame,
            wrap=tk.NONE,
            font=("Courier", 9),
            height=20,
            bg=bg,
            fg=fg,
            relief=tk.FLAT,
            bd=0
        )
        raw_scroll_y = ttk.Scrollbar(
            raw_frame,
            orient=tk.VERTICAL,
            command=raw_text.yview,
            bootstyle="dark-round"
        )
        raw_scroll_x = ttk.Scrollbar(
            raw_frame,
            orient=tk.HORIZONTAL,
            command=raw_text.xview,
            bootstyle="dark-round"
        )
        raw_text.configure(yscrollcommand=raw_scroll_y.set, xscrollcommand=raw_scroll_x.set)

        raw_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        raw_scroll_y.pack(side=tk.RIGHT, fill=tk.Y)
        raw_scroll_x.pack(side=tk.BOTTOM, fill=tk.X)

        raw_text.insert(tk.END, json.dumps(sample, indent=2))
        raw_text.config(state=tk.DISABLED)

        ttk.Button(
            main,
            text="Close",
            command=win.destroy,
            bootstyle="primary",
            width=15
        ).pack(pady=10)

    def _generate_single_scheme_explanation(self, scheme_name, classification_name, sample):
        """Generate detailed explanation using the shared function."""
        return generate_explanation_text(self.app, scheme_name, classification_name, sample)

    def _classify_selected_sample(self, sample_idx):
        """Classify a single sample using the current scheme."""
        self.selected_rows = {sample_idx}
        self._refresh_view()
        self.app.right.run_target.set("selected")
        self.app.right._run_classification()

    def _show_context_menu(self, event):
        """Show right-click context menu with correct sample index"""
        item = self.tree.identify_row(event.y)
        if not item:
            return
        sample_idx = self._row_index(item)
        if sample_idx is None:
            return
        if sample_idx not in self.selected_rows:      # right-click on an unselected row selects it
            self._toggle_row(item, "replace")

        sample = self.app.data_hub.get_all()[sample_idx]
        clicked_col = self.tree.identify_column(event.x)

        menu = tk.Menu(self.tree, tearoff=0)
        menu.add_command(label="🔍 Classify This Sample",
                        command=lambda: self._classify_selected_sample(sample_idx))
        try:
            self._add_suite_menu(menu, sample_idx, clicked_col)
        except Exception as e:
            print(f"⚠️ Could not build the suite menu: {e}")
        menu.add_command(label="Edit Cell",
                        command=lambda: self._edit_selected_cell(event, item, sample_idx))
        menu.add_separator()
        menu.add_command(label="Copy Value", command=lambda: self._copy_cell_value(item, clicked_col))
        menu.add_command(label="Copy Row", command=lambda: self._copy_row(sample))
        menu.add_separator()
        menu.add_command(label="Delete Row", command=lambda: self._delete_row(sample_idx))

        menu.tk_popup(event.x_root, event.y_root)
        return "break"

    def _add_suite_menu(self, menu, sample_idx=None, clicked_col=None):
        """Add 'Send to suite' for the detected scientific field, if it has loaded suites."""
        right = getattr(self.app, 'right', None)
        registry = getattr(self.app, 'plugin_registry', None)
        if right is None or registry is None:
            return
        field_id = getattr(right, '_detected_field', None)
        if not field_id:
            current = getattr(right, '_current_field_panel', 'classification')
            field_id = None if current == 'classification' else current
        if not field_id:
            return

        entries = []
        for entry in registry.get_software_for_field(field_id):
            inst = entry.get('instance')
            info = entry.get('info', {})
            opener = getattr(inst, 'open_window', None) or getattr(inst, 'show_interface', None)
            if opener:
                def _busy_opener(fn=opener, nm=info.get('name', 'tool')):
                    def go(*a, **k):
                        try:
                            from ui import busy
                            return busy.run(self.tree.winfo_toplevel(), f"Loading {nm}", fn, *a, **k)
                        except ImportError:
                            return fn(*a, **k)
                    return go
                entries.append((info.get('name', 'Plugin'), info.get('icon', '🔧'), inst, _busy_opener()))
        if not entries:
            return

        col_name = None
        try:
            cols = self.tree["columns"]
            ci = int(str(clicked_col)[1:]) - 1
            if 0 < ci < len(cols):
                col_name = cols[ci]
        except (TypeError, ValueError):
            pass

        detected = getattr(right, '_FIELD_DETECTION', {}).get(field_id)
        title = f"{detected[1]} {detected[0]}" if detected else field_id
        sub = tk.Menu(menu, tearoff=0)
        for name, icon, inst, opener in sorted(entries, key=lambda x: x[0].lower()):
            sub.add_command(
                label=f"{icon} {name}",
                command=lambda n=name, i=inst, o=opener: self._send_to_plugin(n, i, o, sample_idx, col_name))
        menu.add_cascade(label=f"🚀 Send to suite - {title}", menu=sub)
        menu.add_separator()

    # loaders a suite may already have for reading the main table, tried in this order
    _PLUGIN_LOADERS = ("receive_selection", "receive_data", "_load_from_main_app", "_import_from_main",
                       "refresh_from_main", "_refresh_data", "_load_samples")

    def _send_to_plugin(self, name, inst, opener, sample_idx, col_name):
        """Open a suite and hand it the table, the selected rows and the clicked cell.

        The context is also left on the app as app.send_context so a suite can read it.
        Suites differ, so the hand-off uses the first loader the suite offers; the status
        bar says which one worked, or that the suite only opened."""
        samples = self.app.data_hub.get_all()
        rows = sorted(self.selected_rows) or ([sample_idx] if sample_idx is not None else [])
        cell = None
        if sample_idx is not None and 0 <= sample_idx < len(samples) and col_name:
            cell = {"row": sample_idx, "column": col_name, "value": samples[sample_idx].get(col_name),
                    "sample_id": samples[sample_idx].get("Sample_ID")}
        context = {"source": "center_table", "rows": rows, "cell": cell, "n_total": len(samples)}
        self.app.send_context = context

        try:
            opener()
        except Exception as e:
            messagebox.showerror("Send to suite", f"{name} could not be opened:\n{e}")
            return

        used = None
        for method in self._PLUGIN_LOADERS:
            fn = getattr(inst, method, None)
            if not callable(fn):
                continue
            try:
                if method == "receive_selection":
                    fn(context)
                elif method == "receive_data":
                    fn([samples[i] for i in rows if i < len(samples)], context)
                else:
                    fn()
                used = method
                break
            except Exception as e:
                print(f"⚠️ {name}.{method} failed during Send to: {e}")
        if used:
            what = f"{len(rows)} selected row(s)" if rows else "the table"
            where = f", cell {col_name}" if cell else ""
            self.set_status(f"Sent {what}{where} to {name} (via {used})", "success")
        else:
            self.set_status(f"{name} opened (it has no hand-off hook; it may read the main table itself)", "info")

    def _edit_selected_cell(self, event, item, sample_idx):
        column = self.tree.identify_column(event.x)
        if column == "#1":
            return
        col_idx = int(column[1:]) - 1
        columns = self.tree["columns"]
        if col_idx >= len(columns):
            return
        col_name = columns[col_idx]
        values = self.tree.item(item, "values")
        if col_idx < len(values):
            current = self._logical_value(item, col_idx, values[col_idx])
            self._create_edit_popup(event, item, col_name, current, sample_idx)

    def _create_edit_popup(self, event, item, col_name, current_value, sample_idx):
        x, y, width, height = self.tree.bbox(item, column=col_name)
        entry = ttk.Entry(self.tree, bootstyle="light")
        entry.place(x=x, y=y, width=width, height=height)
        entry.insert(0, current_value)
        entry.select_range(0, tk.END)
        entry.focus()

        def save_edit(event=None):
            new_value = entry.get().strip()
            entry.destroy()
            if new_value != current_value:
                self.app.data_hub.update_row(sample_idx, {col_name: new_value})

        def cancel_edit(event=None):
            entry.destroy()

        entry.bind("<Return>", save_edit)
        entry.bind("<Escape>", cancel_edit)
        entry.bind("<FocusOut>", save_edit)

    def _copy_cell_value(self, item, column="#2"):
        """Copy the value of the right-clicked cell to the clipboard."""
        if not item:
            return

        values = self.tree.item(item, "values")
        if not values:
            return
        try:
            col_idx = int(column[1:]) - 1
            if 0 <= col_idx < len(values):
                self.tree.clipboard_clear()
                self.tree.clipboard_append(str(self._logical_value(item, col_idx, values[col_idx])))
        except (ValueError, IndexError):
            pass

    def _copy_row(self, sample):
        text = json.dumps(sample, indent=2)
        self.tree.clipboard_clear()
        self.tree.clipboard_append(text)

    def _delete_row(self, sample_idx):
        if messagebox.askyesno("Confirm Delete", "Delete this row?"):
            self.app.data_hub.delete_rows([sample_idx])

    def show_classification_status(self, scheme_name, total_samples, classified_count, classification_counts):
        self.last_classification_details = {
            'scheme': scheme_name,
            'total': total_samples,
            'classified': classified_count,
            'breakdown': classification_counts
        }

        console_lines = []
        console_lines.append(f"📊 Classification Results for '{scheme_name}':")
        console_lines.append(f"   Total samples: {total_samples}")
        console_lines.append(f"   New classifications: {classified_count}")
        console_lines.append(f"   Unclassified: {total_samples - classified_count}")
        if classification_counts:
            console_lines.append("   Breakdown:")
            for class_name, count in sorted(classification_counts.items(), key=lambda x: x[1], reverse=True):
                console_lines.append(f"     • {class_name}: {count}")
        self.last_console_output = "\n".join(console_lines)

        if classified_count == 0:
            self.status_var.set(f"⚠️ No matches found for {scheme_name} (click for details)")
        else:
            counter = Counter(classification_counts)
            top_classes = counter.most_common(3)
            summary_parts = []
            for class_name, count in top_classes:
                short_name = class_name[:20] + "..." if len(class_name) > 20 else class_name
                summary_parts.append(f"{short_name}: {count}")

            if len(counter) > 3:
                summary_parts.append(f"+{len(counter)-3} more")

            summary = " | ".join(summary_parts)
            self.status_var.set(f"✅ {classified_count}/{total_samples} classified: {summary} (click for details)")

        self.app.root.update_idletasks()

    def _bar(self):
        """The graphical status line (ui/status_bar.StatusBar) when the app has one."""
        bar = getattr(self.app, 'status_label', None)
        return bar if hasattr(bar, 'set_progress') else None

    def set_cancel_action(self, callback):
        """Show (callback) or hide (None) a Cancel button at the right end of the status line."""
        bar = self._bar()
        if bar is not None:
            bar.set_cancel(callback)

    def set_status(self, message, message_type="info"):
        icon = self.STATUS_ICONS.get(message_type, "ℹ️")
        bar = self._bar()
        if message_type in ("success", "warning", "error"):      # a result must be seen: the find bar gives the line back
            try:
                self.app._close_find(clear=False, announce=False)
            except Exception:
                pass
        if bar is not None and bar.active and message_type in ("success", "warning", "error"):
            bar.finish(message_type)

        if message_type not in ["success"] or "classified" not in message.lower():
            self.last_classification_details = None
            self.last_console_output = None

        self.status_var.set(f"{icon} {message}")
        self.app.root.update_idletasks()

    def clear_status(self):
        self.status_var.set("Ready")
        bar = self._bar()
        if bar is not None and bar.active:
            bar.reset()

    def show_progress(self, operation, current=None, total=None, message=""):
        icon = self.STATUS_ICONS.get(operation, "🔄")

        bar = self._bar()
        if bar is not None and current is not None and total is not None and total > 0:
            percentage = (current / total) * 100
            bar.set_progress(current / total)
            status = f"{icon} {percentage:.0f}%  {message or operation.title()}"
        elif current is not None and total is not None and total > 0:
            percentage = (current / total) * 100
            bar_length = 20
            filled = int(bar_length * current // total)
            bar = "█" * filled + "░" * (bar_length - filled)
            status = f"{icon} {operation.title()}: [{bar}] {current}/{total} ({percentage:.1f}%)"
            if message:
                status += f" - {message}"
        else:
            if message:
                status = f"{icon} {message}"
            else:
                status = f"{icon} {operation.title()} in progress..."

        self.status_var.set(status)
        self.last_operation = {
            'type': operation, 'current': current, 'total': total,
            'message': message, 'icon': icon
        }
        self.app.root.update_idletasks()

    def show_operation_complete(self, operation, details=""):
        icon = self.STATUS_ICONS.get(operation, "✅")

        if details:
            status = f"{icon} {operation.title()} complete: {details}"
        else:
            status = f"{icon} {operation.title()} complete"

        self.status_var.set(status)
        bar = self._bar()
        if bar is not None:
            bar.finish("success")
        self.last_operation = {'type': operation, 'complete': True, 'details': details}
        self.app.root.update_idletasks()
        self.app.root.after(5000, self._clear_if_complete)

    def _clear_if_complete(self):
        current = self.status_var.get()
        if "complete" in current.lower() or "✅" in current:
            self.clear_status()

    def show_error(self, operation, error_message):
        self.status_var.set(f"❌ {operation} failed: {error_message[:50]}...")
        bar = self._bar()
        if bar is not None:
            bar.finish("error")
        self.last_operation = {'type': operation, 'error': error_message}
        self.app.root.update_idletasks()

    def show_warning(self, operation, warning_message):
        self.status_var.set(f"⚠️ {operation}: {warning_message[:50]}...")
        self.last_operation = {'type': operation, 'warning': warning_message}
        self.app.root.update_idletasks()

    def _on_tree_mousewheel(self, event):
        if self._is_syncing_scroll:
            return
        if event.delta:
            self.tree.yview_scroll(int(-1 * (event.delta / 120)), "units")
        else:
            if event.num == 4:
                self.tree.yview_scroll(-1, "units")
            elif event.num == 5:
                self.tree.yview_scroll(1, "units")
        first, last = self.tree.yview()
        if hasattr(self.app, 'right') and hasattr(self.app.right, 'hud_tree'):
            self._is_syncing_scroll = True
            self.app.right.hud_tree.yview_moveto(first)
            self._is_syncing_scroll = False
        return "break"

    def update_plot_types(self, plot_types):
        self.plot_types = plot_types
        if plot_types:
            values = [name for name, func in plot_types]
            self.plot_type_combo['values'] = values
            if values:
                self.plot_type_combo.set("")
                for widget in self.plot_area.winfo_children():
                    widget.destroy()
                placeholder = ttk.Label(
                    self.plot_area,
                    text="Select a plot type from the dropdown above",
                    font=("Arial", 12),
                    bootstyle="secondary"
                )
                placeholder.pack(expand=True)
                self.plot_placeholder = placeholder

    def _load_plotter_ui(self, event=None):
        if not self.plot_types or not self.plot_type_var.get():
            return
        selected = self.plot_type_var.get()
        plot_func = next((func for name, func in self.plot_types if name == selected), None)
        if plot_func:
            for widget in self.plot_area.winfo_children():
                widget.destroy()
            samples = self.app.data_hub.get_page(self.current_page, self.page_size)
            try:
                plot_func(self.plot_area, samples)
            except Exception as e:
                error_label = ttk.Label(
                    self.plot_area,
                    text=f"Error loading plotter: {e}",
                    bootstyle="danger"
                )
                error_label.pack(expand=True)

    def _generate_plot(self):
        if not self.plot_types or not self.plot_type_var.get():
            return
        selected = self.plot_type_var.get()
        plot_func = next((func for name, func in self.plot_types if name == selected), None)
        if plot_func:
            samples = self.app.data_hub.get_page(self.current_page, self.page_size)
            for widget in self.plot_area.winfo_children():
                widget.destroy()
            try:
                plot_func(self.plot_area, samples)
            except Exception as e:
                error_label = ttk.Label(
                    self.plot_area,
                    text=f"Plot error: {e}",
                    bootstyle="danger"
                )
                error_label.pack(expand=True)
