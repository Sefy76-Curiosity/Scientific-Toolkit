"""
Macro/Workflow Recorder - Record and replay user actions
Fully converted to ttkbootstrap.
FIXED: Extended to record more action types (plugin calls, plots, settings)
"""

import json
import tkinter as tk
from tkinter import messagebox, filedialog
import ttkbootstrap as ttk
from ttkbootstrap.constants import *
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Any, Callable
import inspect


class MacroAction:
    """Represents a single macro action"""
    def __init__(self, action_type: str, **kwargs):
        self.action_type = action_type
        self.params = kwargs
        self.timestamp = datetime.now().isoformat()

    def to_dict(self) -> Dict:
        return {
            'type': self.action_type,
            'params': self.params,
            'timestamp': self.timestamp
        }

    @staticmethod
    def from_dict(data: Dict) -> 'MacroAction':
        action = MacroAction(data['type'], **data.get('params', {}))
        action.timestamp = data.get('timestamp', datetime.now().isoformat())
        return action


class MacroRecorder:
    """
    Records and replays user workflows
    """
    def __init__(self, app):
        self.app = app
        self.is_recording = False
        self.current_macro: List[MacroAction] = []
        self.saved_macros: Dict[str, List[MacroAction]] = {}
        self.config_dir = Path("config")
        self.macros_file = self.config_dir / "macros.json"
        self._load_macros()

        # Register with main app to capture events
        self._register_with_app()

    def _register_with_app(self):
        """Register with main app to capture events"""
        if hasattr(self.app, 'set_macro_recorder'):
            self.app.set_macro_recorder(self)

    def _load_macros(self):
        if self.macros_file.exists():
            try:
                with open(self.macros_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    for name, actions in data.items():
                        self.saved_macros[name] = [
                            MacroAction.from_dict(a) for a in actions
                        ]
            except Exception as e:
                pass

    def _save_macros(self):
        self.config_dir.mkdir(parents=True, exist_ok=True)
        try:
            data = {}
            for name, actions in self.saved_macros.items():
                data[name] = [a.to_dict() for a in actions]
            with open(self.macros_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            pass

    def start_recording(self):
        self.is_recording = True
        self.current_macro = []

    def stop_recording(self) -> List[MacroAction]:
        self.is_recording = False
        macro = self.current_macro.copy()
        return macro

    def record_action(self, action_type: str, **kwargs):
        if not self.is_recording:
            return
        action = MacroAction(action_type, **kwargs)
        self.current_macro.append(action)

    def save_macro(self, name: str, macro: List[MacroAction] = None):
        if macro is None:
            macro = self.current_macro
        if not macro:
            messagebox.showwarning("Empty Macro", "No actions to save")
            return
        self.saved_macros[name] = macro
        self._save_macros()
        messagebox.showinfo("Success", f"Macro '{name}' saved with {len(macro)} actions")

    def delete_macro(self, name: str):
        if name in self.saved_macros:
            del self.saved_macros[name]
            self._save_macros()

    def get_macro_names(self) -> List[str]:
        return list(self.saved_macros.keys())

    def replay_macro(self, name: str):
        if name not in self.saved_macros:
            messagebox.showerror("Error", f"Macro '{name}' not found")
            return
        self._execute_macro(self.saved_macros[name])

    def _execute_macro(self, macro: List[MacroAction]):
        total_actions = len(macro)
        for i, action in enumerate(macro):
            try:
                self.app.center.set_status(f"Replaying macro: {i+1}/{total_actions}", "processing")
                self._execute_action(action)
            except Exception as e:
                if not messagebox.askyesno("Error", f"Action {i+1} failed: {e}\n\nContinue?"):
                    break
        self.app.center.set_status("Macro replay finished", "complete")
        messagebox.showinfo("Complete", "Macro replay finished")

    def _execute_action(self, action: MacroAction):
        action_type = action.action_type
        params = action.params

        if action_type == "import_file":
            filepath = params.get('filepath')
            if filepath and Path(filepath).exists():
                self.app.left.import_csv(filepath)

        elif action_type == "import_files":
            filepaths = params.get('filepaths', [])
            for filepath in filepaths:
                if Path(filepath).exists():
                    self.app.left.import_csv(filepath, silent=True)

        elif action_type == "classify":
            scheme = params.get('scheme')
            target = params.get('target', 'all')
            if scheme and hasattr(self.app, 'right'):
                self.app.right.scheme_var.set(scheme)
                self.app.right.run_target.set(target)
                self.app.right._run_classification()

        elif action_type == "classify_selected":
            scheme = params.get('scheme')
            indices = params.get('indices', [])
            if scheme and indices:
                self.app.right.scheme_var.set(scheme)
                # Temporarily set selected rows
                original_selection = list(self.app.center.selected_rows)
                self.app.center.selected_rows = set(indices)
                self.app.right.run_target.set("selected")
                self.app.right._run_classification()
                # Restore selection
                self.app.center.selected_rows = set(original_selection)

        elif action_type == "export_csv":
            filepath = params.get('filepath')
            if filepath:
                self.app._export_csv(filepath)

        elif action_type == "export_selected":
            filepath = params.get('filepath')
            if filepath:
                self.app._export_selected_csv(filepath)

        elif action_type == "apply_filter":
            filter_val = params.get('filter')
            search_text = params.get('search', '')
            if hasattr(self.app, 'center'):
                if filter_val:
                    self.app.center.filter_var.set(filter_val)
                if search_text:
                    self.app.center.search_var.set(search_text)
                self.app.center._apply_filter()

        elif action_type == "clear_filter":
            if hasattr(self.app, 'center'):
                self.app.center._clear_filter()

        elif action_type == "delete_selected":
            if hasattr(self.app, 'center'):
                indices = self.app.center.get_selected_indices()
                if indices:
                    self.app.data_hub.delete_rows(indices)

        elif action_type == "delete_all":
            if messagebox.askyesno("Confirm", "Delete all rows?"):
                self.app.data_hub.clear_all()

        elif action_type == "generate_plot":
            plot_type = params.get('plot_type')
            if plot_type and hasattr(self.app, 'center'):
                self.app.center.plot_type_var.set(plot_type)
                self.app.center._generate_plot()

        elif action_type == "add_row":
            sample_id = params.get('sample_id')
            notes = params.get('notes', '')
            if sample_id and hasattr(self.app, 'left'):
                self.app.left.sample_id_var.set(sample_id)
                self.app.left.notes_var.set(notes)
                self.app.left._add_row()

        elif action_type == "update_row":
            index = params.get('index')
            updates = params.get('updates', {})
            if index is not None and hasattr(self.app, 'data_hub'):
                self.app.data_hub.update_row(index, updates)

        elif action_type == "plugin_call":
            plugin_id = params.get('plugin_id')
            method = params.get('method')
            args = params.get('args', [])
            kwargs = params.get('kwargs', {})

            if hasattr(self.app, 'plugins') and plugin_id in self.app.plugins:
                plugin = self.app.plugins[plugin_id]
                if hasattr(plugin, method):
                    getattr(plugin, method)(*args, **kwargs)

        elif action_type == "ai_assistant":
            plugin_name = params.get('plugin_name')
            command = params.get('command')
            if hasattr(self.app, 'center') and hasattr(self.app.center, 'ai_plugins'):
                for name, icon, instance in self.app.center.ai_plugins:
                    if name == plugin_name and hasattr(instance, command):
                        getattr(instance, command)()

        elif action_type == "console_command":
            console_name = params.get('console_name')
            command = params.get('command')
            if hasattr(self.app, 'center') and hasattr(self.app.center, 'console_plugins'):
                for name, icon, instance in self.app.center.console_plugins:
                    if name == console_name and hasattr(instance, 'execute_command'):
                        instance.execute_command(command)

        elif action_type == "select_rows":
            indices = params.get('indices', [])
            if hasattr(self.app, 'center'):
                self.app.center.selected_rows = set(indices)
                self.app.center._refresh()

        elif action_type == "select_all":
            if hasattr(self.app, 'center'):
                self.app.center.select_all()

        elif action_type == "deselect_all":
            if hasattr(self.app, 'center'):
                self.app.center.deselect_all()

        elif action_type == "sort_by":
            column = params.get('column')
            reverse = params.get('reverse', False)
            if hasattr(self.app, 'center'):
                self.app.center.sort_column = column
                self.app.center.sort_reverse = reverse
                self.app.center._refresh()

        elif action_type == "change_page":
            page = params.get('page', 0)
            if hasattr(self.app, 'center'):
                total_pages = (self.app.data_hub.row_count() + self.app.center.page_size - 1) // self.app.center.page_size
                if 0 <= page < total_pages:
                    self.app.center.current_page = page
                    self.app.center._refresh()

        elif action_type == "set_page_size":
            size = params.get('size', 50)
            if hasattr(self.app, 'center'):
                self.app.center.page_size = size
                self.app.center._refresh()

        elif action_type == "save_project":
            filepath = params.get('filepath')
            if filepath:
                self.app.project_manager.save_project(filepath)
            else:
                self.app.project_manager.save_project()

        elif action_type == "load_project":
            filepath = params.get('filepath')
            if filepath:
                self.app.project_manager.load_project(filepath)

        elif action_type == "new_project":
            self.app.project_manager.new_project()

        elif action_type == "wait":
            seconds = params.get('seconds', 1)
            import time
            time.sleep(seconds)

        else:
            logger.warning(f"Unknown action type: {action_type}")


class MacroManagerDialog:
    """
    Dialog for managing macros – fully ttkbootstrap.
    """
    def __init__(self, parent, recorder: MacroRecorder):
        self.recorder = recorder
        self.window = ttk.Toplevel(parent)
        self.window.title("Macro Manager")
        self.window.geometry("700x500")
        self.window.transient(parent)

        self._build_ui()
        self._refresh_list()

    def _build_ui(self):
        main = ttk.Frame(self.window, padding=10)
        main.pack(fill=BOTH, expand=True)

        ttk.Label(
            main,
            text="Workflow Macros",
            font=("TkDefaultFont", 14, "bold"),
            bootstyle="light"
        ).pack(pady=(0, 10))

        # List frame
        list_frame = ttk.Frame(main)
        list_frame.pack(fill=BOTH, expand=True)

        columns = ("Name", "Actions", "Last Modified", "Actions Types")
        self.tree = ttk.Treeview(
            list_frame,
            columns=columns,
            show="headings",
            height=12
        )

        self.tree.heading("Name", text="Macro Name", anchor=W)
        self.tree.heading("Actions", text="Actions", anchor=CENTER)
        self.tree.heading("Last Modified", text="Last Modified", anchor=W)
        self.tree.heading("Actions Types", text="Actions Types", anchor=W)

        self.tree.column("Name", width=150, anchor=W)
        self.tree.column("Actions", width=70, anchor=CENTER)
        self.tree.column("Last Modified", width=150, anchor=W)
        self.tree.column("Actions Types", width=250, anchor=W)

        scrollbar = ttk.Scrollbar(
            list_frame,
            orient="vertical",
            command=self.tree.yview,
            bootstyle="dark-round"
        )
        self.tree.configure(yscrollcommand=scrollbar.set)

        self.tree.pack(side=LEFT, fill=BOTH, expand=True)
        scrollbar.pack(side=RIGHT, fill=Y)

        # Buttons
        btn_frame = ttk.Frame(main)
        btn_frame.pack(fill=X, pady=(10, 0))

        ttk.Button(btn_frame, text="▶️ Run",     command=self._run_macro,     bootstyle="primary").pack(side=LEFT, padx=2)
        ttk.Button(btn_frame, text="📝 Details", command=self._show_details,  bootstyle="secondary").pack(side=LEFT, padx=2)
        ttk.Button(btn_frame, text="💾 Export",  command=self._export_macro,  bootstyle="secondary").pack(side=LEFT, padx=2)
        ttk.Button(btn_frame, text="📥 Import",  command=self._import_macro,  bootstyle="secondary").pack(side=LEFT, padx=2)
        ttk.Button(btn_frame, text="📋 Duplicate", command=self._duplicate_macro, bootstyle="info").pack(side=LEFT, padx=2)
        ttk.Button(btn_frame, text="🗑️ Delete", command=self._delete_macro,  bootstyle="danger").pack(side=LEFT, padx=2)

        ttk.Button(main, text="Close", command=self.window.destroy,
                   bootstyle="secondary", width=10).pack(pady=(10, 0))

    def _refresh_list(self):
        self.tree.delete(*self.tree.get_children())
        for name in self.recorder.get_macro_names():
            macro = self.recorder.saved_macros[name]
            last_modified = macro[-1].timestamp if macro else "Unknown"

            # Count action types
            action_types = {}
            for action in macro:
                action_types[action.action_type] = action_types.get(action.action_type, 0) + 1

            types_str = ", ".join([f"{t}({c})" for t, c in list(action_types.items())[:3]])
            if len(action_types) > 3:
                types_str += f" +{len(action_types)-3} more"

            self.tree.insert("", tk.END, values=(name, len(macro), last_modified, types_str))

    def _run_macro(self):
        selection = self.tree.selection()
        if not selection:
            messagebox.showwarning("No Selection", "Please select a macro")
            return
        name = self.tree.item(selection[0], "values")[0]
        self.recorder.replay_macro(name)

    def _show_details(self):
        selection = self.tree.selection()
        if not selection:
            messagebox.showwarning("No Selection", "Please select a macro")
            return
        name = self.tree.item(selection[0], "values")[0]
        macro = self.recorder.saved_macros[name]

        details = f"Macro: {name}\nActions: {len(macro)}\n\nSteps:\n"
        for i, action in enumerate(macro):
            details += f"{i+1}. {action.action_type}"
            if action.params:
                # Format params nicely
                params_str = []
                for k, v in action.params.items():
                    if isinstance(v, list) and len(v) > 5:
                        params_str.append(f"{k}=[{len(v)} items]")
                    else:
                        params_str.append(f"{k}={v}")
                details += f" ({', '.join(params_str)})"
            details += "\n"
        messagebox.showinfo("Macro Details", details)

    def _delete_macro(self):
        selection = self.tree.selection()
        if not selection:
            messagebox.showwarning("No Selection", "Please select a macro")
            return
        name = self.tree.item(selection[0], "values")[0]
        if messagebox.askyesno("Confirm Delete", f"Delete macro '{name}'?"):
            self.recorder.delete_macro(name)
            self._refresh_list()

    def _duplicate_macro(self):
        selection = self.tree.selection()
        if not selection:
            messagebox.showwarning("No Selection", "Please select a macro")
            return
        name = self.tree.item(selection[0], "values")[0]

        from tkinter.simpledialog import askstring
        new_name = askstring("Duplicate Macro", f"Enter name for duplicated macro:",
                            initialvalue=f"{name}_copy")
        if new_name and new_name != name:
            macro = self.recorder.saved_macros[name]
            # Deep copy
            import copy
            self.recorder.saved_macros[new_name] = copy.deepcopy(macro)
            self.recorder._save_macros()
            self._refresh_list()

    def _export_macro(self):
        selection = self.tree.selection()
        if not selection:
            messagebox.showwarning("No Selection", "Please select a macro")
            return
        name = self.tree.item(selection[0], "values")[0]

        filepath = filedialog.asksaveasfilename(
            defaultextension=".json",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")],
            initialfile=f"{name}.json"
        )
        if filepath:
            try:
                macro = self.recorder.saved_macros[name]
                data = {'name': name, 'actions': [a.to_dict() for a in macro]}
                with open(filepath, 'w', encoding='utf-8') as f:
                    json.dump(data, f, indent=2)
                messagebox.showinfo("Success", f"Macro exported to {filepath}")
            except Exception as e:
                messagebox.showerror("Error", f"Export failed: {e}")

    def _import_macro(self):
        filepath = filedialog.askopenfilename(
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")]
        )
        if filepath:
            try:
                with open(filepath, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                name = data.get('name', Path(filepath).stem)
                actions = [MacroAction.from_dict(a) for a in data['actions']]
                self.recorder.save_macro(name, actions)
                self._refresh_list()
                messagebox.showinfo("Success", f"Macro '{name}' imported")
            except Exception as e:
                messagebox.showerror("Error", f"Import failed: {e}")


# Helper function to create a macro recorder control panel
def create_macro_control_panel(parent, recorder):
    """Create a macro control panel widget"""
    frame = ttk.Frame(parent, bootstyle="dark")

    # Recording controls
    control_frame = ttk.Frame(frame)
    control_frame.pack(fill=tk.X, pady=2)

    recorder.record_var = tk.BooleanVar(value=False)

    def toggle_recording():
        if recorder.record_var.get():
            recorder.start_recording()
            record_btn.config(text="⏹️ Stop Recording", bootstyle="danger")
            status_label.config(text="🔴 Recording...", bootstyle="danger")
        else:
            macro = recorder.stop_recording()
            record_btn.config(text="⏺️ Record", bootstyle="success")
            if macro:
                from tkinter.simpledialog import askstring
                name = askstring("Save Macro", "Enter macro name:")
                if name:
                    recorder.save_macro(name, macro)
                    status_label.config(text=f"✅ Saved: {name}", bootstyle="success")
                else:
                    status_label.config(text="Recording discarded", bootstyle="secondary")
            else:
                status_label.config(text="No actions recorded", bootstyle="secondary")

    record_btn = ttk.Button(control_frame, text="⏺️ Record",
                           command=toggle_recording,
                           bootstyle="success", width=12)
    record_btn.pack(side=tk.LEFT, padx=2)

    status_label = ttk.Label(control_frame, text="Ready", bootstyle="secondary")
    status_label.pack(side=tk.LEFT, padx=5)

    # Action counter
    recorder.action_count_var = tk.StringVar(value="0 actions")
    count_label = ttk.Label(control_frame, textvariable=recorder.action_count_var,
                           bootstyle="info")
    count_label.pack(side=tk.RIGHT, padx=5)

    # Update action count when recording
    def update_count():
        if recorder.is_recording:
            count = len(recorder.current_macro)
            recorder.action_count_var.set(f"{count} actions")
        frame.after(500, update_count)

    update_count()

    # Manager button
    ttk.Button(frame, text="📋 Manage Macros",
              command=lambda: MacroManagerDialog(parent, recorder),
              bootstyle="secondary").pack(fill=tk.X, pady=2)

    return frame
