#!/usr/bin/env python3
"""
Scientific Toolkit v2.5 - ttkbootstrap Edition
Fully converted to use ttkbootstrap for consistent theming
"""
APP_INFO = {
    "id": "scientific_toolkit",
    "name": "Scientific Toolkit",
    "version": "2.5.0",
    "author": "Sefy Levy",
    "description": "Scientific data analysis platform",
    "min_plugins_version": "2.0",
}

# ============ DEPENDENCY CHECKER (SINGLE VERSION) ============
import subprocess
import sys
import importlib.util
import tkinter as tk
from tkinter import messagebox, scrolledtext, ttk, filedialog
import threading
import os
from pathlib import Path
import ast

# The program reads and writes config/, data/, plugins/ ... by relative paths. Started through a link, a launcher or from
# another folder (e.g. the Desktop) those would be created in the wrong place, so always work from the real program folder.
try:
    os.chdir(os.path.dirname(os.path.realpath(__file__)))
except OSError as _e:               # pragma: no cover
    print(f"Could not switch to the program folder: {_e}")

try:
    from ui import theme_colors
except Exception:                       # the dialogs below must still work without it
    class theme_colors:                 # noqa: N801 - tiny no-op stand-in
        startup_apply = staticmethod(lambda window: 0)
        install = staticmethod(lambda *a, **k: False)


def _load_stdlib_module(name):
    """Import engines/<name>.py by path. engines/__init__ pulls in numpy and friends, which may not be installed yet
    at this point, and these two files use the standard library only."""
    try:
        path = Path(__file__).resolve().parent / "engines" / f"{name}.py"
        spec = importlib.util.spec_from_file_location(f"_pre_{name}", path)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
        return mod
    except Exception as e:                      # pragma: no cover
        print(f"Could not load engines/{name}.py: {e}")
        return None


def _read_dependency_settings():
    """config/dependency_settings.json: {"auto_install": true}. Missing file = automatic install on."""
    try:
        import json as _json
        with open("config/dependency_settings.json", encoding="utf-8") as fh:
            return dict(_json.load(fh))
    except Exception:
        return {}


def _read_enabled_plugins():
    try:
        import json as _json
        with open("config/enabled_plugins.json", encoding="utf-8") as fh:
            return dict(_json.load(fh))
    except Exception:
        return {}


def scan_plugin_imports(plugin_dir, enabled=None):
    """Scan a plugin directory for imports and return detected dependencies.
    enabled: {plugin id: bool}. When given, only plugins that are switched on are looked at (a package for a plugin
    you never enabled is not worth installing). Only imports the plugin cannot load without are reported:
    imports inside try/except or inside functions are optional features."""
    plugin_deps = {}
    rules = _load_stdlib_module("dependency_rules")

    if not plugin_dir.exists():
        return plugin_deps

    # Common mappings from import name to pip package name
    IMPORT_TO_PIP = {
        'ttkbootstrap': 'ttkbootstrap',
        'pandas': 'pandas',
        'odf': 'odfpy',
        'openpyxl': 'openpyxl',
        'xlrd': 'xlrd',
        'numpy': 'numpy',
        'packaging': 'packaging',
        'pyvisa': 'PyVISA',
        'PIL': 'pillow',
        'matplotlib': 'matplotlib',
        'sklearn': 'scikit-learn',
        'scipy': 'scipy',
        'yaml': 'pyyaml',
        'bs4': 'beautifulsoup4',
        'requests': 'requests',
        'serial': 'pyserial',
        'flask': 'flask',
        'dash': 'dash',
        'plotly': 'plotly',
        'seaborn': 'seaborn',
        'statsmodels': 'statsmodels',
        'sympy': 'sympy',
        'xlwings': 'xlwings',
        'reportlab': 'reportlab',
        'pdfkit': 'pdfkit',
        'markdown': 'markdown',
        'jinja2': 'jinja2',
        # Optional scientific dependencies (auto-detected and offered for install)
        'emcee': 'emcee',
        'corner': 'corner',
        'pygimli': 'pygimli',
        'petthermotools': 'petthermotools',
        'nistchempy': 'nistchempy',
        'trimesh': 'trimesh',
        'pyvista': 'pyvista',
        'trame': 'trame',
        # Electrochemistry vendor drivers / file parsers (optional)
        'pypalmsens': 'pypalmsens',
        'easy_biologic': 'easy-biologic',
        'zahner_potentiostat': 'zahner-potentiostat',
        'pyctiarbin': 'pycti-arbin',
        'pyvium': 'pyvium',
        'thales_remote': 'thales-remote',
        'aurora_neware': 'aurora-neware',
        'pymacnet': 'pymacnet',
        'hardpotato': 'hardpotato',
        'nmrglue': 'nmrglue',
        'OptiHPLCHandler': 'opti-hplc-handler',
        'gamry_parser': 'gamry-parser',
        'galvani': 'galvani',
        'NewareNDA': 'NewareNDA',
        'polars': 'polars',
    }

    # Scan each Python file in the plugin directory
    for py_file in plugin_dir.glob("*.py"):
        if py_file.stem in ["__init__", "plugin_manager"]:
            continue
        if enabled is not None and not enabled.get(py_file.stem, False):
            continue

        try:
            with open(py_file, 'r', encoding='utf-8') as f:
                _src = f.read()
                tree = ast.parse(_src)

            plugin_imports = set()
            if rules is not None:
                plugin_imports = set(rules.required_imports(_src))
                _nodes = []
            else:
                _nodes = list(ast.walk(tree))

            for node in _nodes:
                # Handle: import x, y
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        base_import = alias.name.split('.')[0]
                        plugin_imports.add(base_import)

                # Handle: from x import y
                elif isinstance(node, ast.ImportFrom) and node.module:
                    base_import = node.module.split('.')[0]
                    plugin_imports.add(base_import)

            # Check which imports are missing
            missing_for_plugin = []
            for imp in plugin_imports:
                # Skip standard library
                if imp in sys.builtin_module_names:
                    continue

                # Check if it's a third-party package
                spec = importlib.util.find_spec(imp)
                if spec is None and imp in IMPORT_TO_PIP:
                    missing_for_plugin.append({
                        'import_name': imp,
                        'pip_name': IMPORT_TO_PIP[imp],
                        'reason': f'Required by plugin: {py_file.stem}'
                    })

            if missing_for_plugin:
                plugin_deps[py_file.stem] = missing_for_plugin

        except Exception as e:
            print(f"Error scanning {py_file}: {e}")

    return plugin_deps

def check_main_app_dependencies():
    """Check for main app required packages"""
    MAIN_APP_PACKAGES = [
        {'import_name': 'ttkbootstrap', 'pip_name': 'ttkbootstrap',
         'reason': 'Required for modern themed UI'},
        {'import_name': 'pandas', 'pip_name': 'pandas',
         'reason': 'Required for Excel and LibreOffice ODS file import'},
        {'import_name': 'odf', 'pip_name': 'odfpy',
         'reason': 'Required for LibreOffice ODS file import'},
        {'import_name': 'openpyxl', 'pip_name': 'openpyxl',
         'reason': 'Required for modern Excel files (.xlsx)'},
        {'import_name': 'xlrd', 'pip_name': 'xlrd',
         'reason': 'Required for older Excel files (.xls)'},
        {'import_name': 'numpy', 'pip_name': 'numpy',
         'reason': 'Required for numerical operations'},
        {'import_name': 'packaging', 'pip_name': 'packaging',
         'reason': 'Required for version comparison'},
        {'import_name': 'pyvisa', 'pip_name': 'PyVISA',
         'reason': 'Required for hardware communication'},
        {'import_name': 'pypdf', 'pip_name': 'pypdf',
         'reason': 'Required to import PDF files (File > Import)'},
        {'import_name': 'pdfplumber', 'pip_name': 'pdfplumber',
         'reason': 'Required to read text, tables and pictures from PDF files'},
        {'import_name': 'PIL', 'pip_name': 'pillow',
         'reason': 'Required for pictures (PDF card pictures, photos)'},
    ]

    missing = []
    for package in MAIN_APP_PACKAGES:
        spec = importlib.util.find_spec(package['import_name'])
        if spec is None:
            missing.append(package)

    return missing

def install_packages(missing_packages, title="Installing Dependencies", auto_continue=True):
    """Install missing packages with progress dialog"""
    if not missing_packages:
        return True

    install_root = tk.Tk()
    install_root.title(title)
    install_root.geometry("600x400")

    # Center window
    ws = install_root.winfo_screenwidth()
    hs = install_root.winfo_screenheight()
    x = (ws//2) - (600//2)
    y = (hs//2) - (400//2)
    install_root.geometry(f"+{x}+{y}")
    install_root.resizable(False, False)

    # Header
    tk.Label(install_root, text=f"📦 {title}",
             font=("Segoe UI", 14, "bold")).pack(pady=20)

    status_var = tk.StringVar(value="Preparing installation...")
    tk.Label(install_root, textvariable=status_var,
             font=("Segoe UI", 10)).pack(pady=10)

    # Progress bar
    progress = ttk.Progressbar(install_root, mode='indeterminate', length=500)
    progress.pack(pady=10)
    progress.start(10)

    # Output text area
    text_frame = tk.Frame(install_root)
    text_frame.pack(pady=10, padx=20, fill=tk.BOTH, expand=True)

    output_text = scrolledtext.ScrolledText(text_frame, height=12, width=70, font=("Courier", 9))
    output_text.pack(fill=tk.BOTH, expand=True)

    # Status message
    status_message = tk.Label(install_root, text="", font=("Segoe UI", 9), fg="green")
    status_message.pack(pady=5)

    installation_complete = False
    all_success = False

    def auto_continue_msg():
        if auto_continue:
            status_message.config(text="✓ Installation complete! Continuing...")
            install_root.after(1500, install_root.destroy)

    def run_installation():
        nonlocal installation_complete, all_success
        packages_to_install = list({p['pip_name']: p for p in missing_packages}.values())
        all_success = True

        install_root.after(0, lambda: output_text.insert(tk.END,
            f"Starting installation of {len(packages_to_install)} packages...\n\n"))

        for i, package in enumerate(packages_to_install):
            def update_status(pkg, idx):
                status_var.set(f"Installing {pkg['pip_name']} ({idx+1}/{len(packages_to_install)})...")
                output_text.insert(tk.END, f"\n[{idx+1}/{len(packages_to_install)}] Installing {pkg['pip_name']}...\n")
                output_text.see(tk.END)

            install_root.after(0, lambda p=package, idx=i: update_status(p, idx))

            try:
                result = subprocess.run(
                    [sys.executable, "-m", "pip", "install", package['pip_name'], "--quiet"],
                    capture_output=True, text=True, timeout=600
                )

                if result.returncode == 0:
                    install_root.after(0, lambda p=package: output_text.insert(tk.END,
                        f"  ✅ Successfully installed {p['pip_name']}\n"))
                else:
                    error_msg = result.stderr[:200] + "..." if len(result.stderr) > 200 else result.stderr
                    install_root.after(0, lambda p=package, e=error_msg: output_text.insert(tk.END,
                        f"  ❌ Failed to install {p['pip_name']}\n     Error: {e}\n"))
                    all_success = False
            except Exception as e:
                install_root.after(0, lambda p=package, err=str(e): output_text.insert(tk.END,
                    f"  ❌ Error installing {p['pip_name']}: {err}\n"))
                all_success = False

            install_root.after(0, lambda: output_text.see(tk.END))

        install_root.after(0, progress.stop)

        if all_success:
            install_root.after(0, lambda: status_var.set("✅ All packages installed successfully!"))
            install_root.after(0, lambda: output_text.insert(tk.END,
                "\n\n" + "="*50 + "\n✅ ALL PACKAGES INSTALLED SUCCESSFULLY!\n" + "="*50 + "\n"))
            install_root.after(0, auto_continue_msg)
        else:
            install_root.after(0, lambda: status_var.set("⚠️ Some packages failed to install"))
            install_root.after(0, lambda: output_text.insert(tk.END,
                "\n\n" + "="*50 + "\n⚠️ SOME PACKAGES FAILED TO INSTALL\n" + "="*50 + "\n"))
            if auto_continue:
                install_root.after(3000, install_root.destroy)

        installation_complete = True

    threading.Thread(target=run_installation, daemon=True).start()

    def on_closing():
        install_root.destroy()

    install_root.protocol("WM_DELETE_WINDOW", on_closing)
    theme_colors.startup_apply(install_root)     # follow the saved theme; this window exists before the app theme
    install_root.mainloop()

    return all_success


def _ask_install_plugins(all_plugin_deps: dict, unique_needed: list) -> bool:
    """Show a clean, scrollable dialog asking the user to install plugin dependencies.

    Returns True if the user clicks Yes, False otherwise.
    """
    # Create a hidden root window so Toplevel doesn't auto-create a blank "tk" window
    root = tk.Tk()
    root.withdraw()

    dialog = tk.Toplevel(root)
    dialog.title("Plugin Dependencies Found")
    dialog.resizable(False, False)
    dialog.grab_set()

    # Center the dialog on screen
    dialog.update_idletasks()
    w, h = 640, 430
    ws = dialog.winfo_screenwidth()
    hs = dialog.winfo_screenheight()
    x = (ws // 2) - (w // 2)
    y = (hs // 2) - (h // 2)
    dialog.geometry(f"{w}x{h}+{x}+{y}")

    # Header
    header = tk.Frame(dialog, bg="#2563eb")
    header.pack(fill=tk.X, padx=0, pady=0)
    ttk.Label(
        header,
        text="⚙️  Additional Packages Needed",
        font=("Segoe UI", 12, "bold"),
    ).pack(pady=14, padx=16)

    # Intro text
    intro = tk.Frame(dialog, bg="#f8fafc")
    intro.pack(fill=tk.X, padx=16, pady=(10, 6))
    ttk.Label(
        intro,
        text="The following plugins require additional packages to work properly:",
        wraplength=520,
        font=("Segoe UI", 10),
    ).pack(anchor=tk.W)

    # Scrollable list area
    list_frame = ttk.Frame(dialog)
    list_frame.pack(fill=tk.BOTH, expand=False, padx=16, pady=(6, 0))

    canvas = tk.Canvas(list_frame, highlightthickness=0, bg="#ffffff", height=180)
    scrollbar = ttk.Scrollbar(list_frame, orient="vertical", command=canvas.yview)
    scrollable = ttk.Frame(canvas)

    scrollable.bind(
        "<Configure>",
        lambda e: canvas.configure(scrollregion=canvas.bbox("all")),
    )
    canvas.create_window((0, 0), window=scrollable, anchor="nw")
    canvas.configure(yscrollcommand=scrollbar.set)

    canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

    # Count total plugins
    total_plugins = sum(len(plugins) for plugins in all_plugin_deps.values())

    # Build the list grouped by type
    row = 0
    for plugin_type in sorted(all_plugin_deps.keys()):
        plugins = all_plugin_deps[plugin_type]

        # Type header
        ttk.Label(
            scrollable,
            text=f"📁  {plugin_type.upper()}",
            font=("Segoe UI", 10, "bold"),
        ).grid(row=row, column=0, sticky="w", pady=(8, 2), padx=4)
        row += 1

        for plugin_name, deps in sorted(plugins.items()):
            packages = ", ".join(d['pip_name'] for d in deps)
            line = f"  • {plugin_name}  →  {packages}"
            ttk.Label(
                scrollable,
                text=line,
                font=("Segoe UI", 9),
                wraplength=500,
            ).grid(row=row, column=0, sticky="w", padx=20, pady=1)
            row += 1

    # Summary line
    summary_frame = tk.Frame(dialog, bg="#f8fafc")
    summary_frame.pack(fill=tk.X, padx=16, pady=(10, 2))
    ttk.Label(
        summary_frame,
        text=f"Total: {total_plugins} plugins need {len(unique_needed)} additional package(s).",
        font=("Segoe UI", 10, "bold"),
    ).pack(anchor=tk.W)

    # Question
    question_frame = tk.Frame(dialog, bg="#f8fafc")
    question_frame.pack(fill=tk.X, padx=16, pady=(2, 8))
    ttk.Label(
        question_frame,
        text="Would you like to install these packages now?",
        font=("Segoe UI", 10, "bold"),
    ).pack(anchor=tk.W)

    # Separator
    sep = ttk.Separator(dialog, orient="horizontal")
    sep.pack(fill=tk.X, padx=16, pady=(0, 8))

    # Buttons
    btn_frame = tk.Frame(dialog, bg="#f8fafc")
    btn_frame.pack(fill=tk.X, padx=16, pady=(0, 16))

    result = {"value": False}

    def on_yes():
        result["value"] = True
        dialog.destroy()

    def on_no():
        result["value"] = False
        dialog.destroy()

    btn_yes = tk.Button(
        btn_frame,
        text="✅ Yes — Install Now",
        command=on_yes,
        bg="#2563eb",
        fg="white",
        font=("Segoe UI", 10, "bold"),
        relief=tk.RAISED,
        bd=2,
        padx=20,
        pady=6,
        cursor="hand2",
    )
    btn_yes.pack(side=tk.LEFT, padx=(0, 12))

    btn_no = tk.Button(
        btn_frame,
        text="❌ No — Skip",
        command=on_no,
        bg="#e5e7eb",
        fg="#374151",
        font=("Segoe UI", 10),
        relief=tk.RAISED,
        bd=2,
        padx=20,
        pady=6,
        cursor="hand2",
    )
    btn_no.pack(side=tk.LEFT)

    # Handle window close as "No"
    dialog.protocol("WM_DELETE_WINDOW", on_no)

    # Focus the Yes button
    dialog.after(100, lambda: btn_yes.focus_set())

    theme_colors.startup_apply(dialog)           # light palette above -> the saved theme (coloured buttons stay)
    dialog.wait_window()
    root.destroy()
    return result["value"]


def check_and_install_all_dependencies():
    """Main dependency checker - handles main app and plugins"""
    # Step 1: Check main app dependencies
    print("Checking main application dependencies...")
    main_missing = check_main_app_dependencies()

    if main_missing:
        print(f"Found {len(main_missing)} missing main app packages")
        if not install_packages(main_missing, "Installing Main App Dependencies"):
            response = messagebox.askyesno(
                "Installation Issues",
                "Some main app packages failed to install.\n\nContinue anyway?"
            )
            if not response:
                return False
    else:
        print("All main app dependencies satisfied")

    # Step 2: Scan the plugins that are switched on for packages they cannot load without
    print("Scanning enabled plugins for additional dependencies...")
    plugins_base = Path(__file__).parent / "plugins"
    enabled = _read_enabled_plugins()
    all_plugin_deps = {}
    for plugin_type in ['hardware', 'software', 'add-ons']:
        plugin_dir = plugins_base / plugin_type
        if plugin_dir.exists():
            deps = scan_plugin_imports(plugin_dir, enabled)
            if deps:
                all_plugin_deps[plugin_type] = deps

    # Step 3: install what is missing (automatically, unless config/dependency_settings.json says "auto_install": false)
    if all_plugin_deps:
        seen = set()
        unique_needed = []
        for plugins in all_plugin_deps.values():
            for deps in plugins.values():
                for p in deps:
                    if p['pip_name'] not in seen:
                        seen.add(p['pip_name'])
                        unique_needed.append(p)
        # pyvista needs trame for its interactive 3D views, but trame is not imported by the plugins themselves
        if ('pyvista' in seen or importlib.util.find_spec('pyvista') is not None) \
                and importlib.util.find_spec('trame') is None and 'trame' not in seen:
            unique_needed.append({'import_name': 'trame', 'pip_name': 'trame',
                                  'reason': 'Required dependency of pyvista'})
        if _read_dependency_settings().get("auto_install", True):
            print("Installing missing packages for enabled plugins: " + ", ".join(p['pip_name'] for p in unique_needed))
            install_packages(unique_needed, "Installing packages for your enabled plugins")
        elif _ask_install_plugins(all_plugin_deps, unique_needed):
            install_packages(unique_needed, "Installing Plugin Dependencies")

    # Programs that are installed but not on this process's PATH (Julia, R, Ollama): make plugins find them
    try:
        _ext = _load_stdlib_module("external_tools")
        if _ext is not None:
            _ext.add_all_to_path()
    except Exception as _e:
        print(f"External tool path check skipped: {_e}")

    # Step 4: Final verification and cleanup
    importlib.invalidate_caches()

    # One final check for critical packages
    critical_missing = []
    for critical in ['ttkbootstrap', 'numpy']:
        if importlib.util.find_spec(critical) is None:
            critical_missing.append(critical)

    if critical_missing:
        messagebox.showerror(
            "Critical Packages Missing",
            f"Critical packages are still missing: {', '.join(critical_missing)}\n\n"
            "The application cannot run without these.\n"
            "Please install them manually: pip install " + " ".join(critical_missing)
        )
        return False

    return True

# Run dependency check before any third-party imports
if not check_and_install_all_dependencies():
    sys.exit(1)

# Clear any import caches to ensure fresh imports after installation
importlib.invalidate_caches()

# Now safe to import third-party packages
import engines
import engines.classification_engine
import ttkbootstrap as ttk
from ttkbootstrap.constants import *
import sys, traceback



def excepthook(exc_type, exc_value, exc_traceback):
    with open('error.log', 'a') as f:
        traceback.print_exception(exc_type, exc_value, exc_traceback, file=f)
    sys.__excepthook__(exc_type, exc_value, exc_traceback)
sys.excepthook = excepthook

import json
import webbrowser
import csv
from pathlib import Path
from collections import defaultdict
from datetime import datetime

from data_hub import DataHub
from ui.left_panel import LeftPanel
from ui.center_panel import CenterPanel
from ui.right_panel import RightPanel
from ui.plugin_registry import PluginRegistry

from features.tooltip_manager import ToolTipManager
from features.recent_files_manager import RecentFilesManager
from features.macro_recorder import MacroRecorder, MacroManagerDialog
from features.project_manager import ProjectManager
from features.script_exporter import ScriptExporter
from features.auto_save import AutoSaveManager
from features.settings_manager import SettingsManager, SettingsDialog

# ============ MESSAGEBOX PARENT PATCH ============
_messagebox_root = None

def set_messagebox_parent(root_window):
    global _messagebox_root
    _messagebox_root = root_window

original_showinfo = messagebox.showinfo
original_showwarning = messagebox.showwarning
original_showerror = messagebox.showerror
original_askyesno = messagebox.askyesno
original_askokcancel = messagebox.askokcancel
original_askretrycancel = messagebox.askretrycancel
original_askyesnocancel = messagebox.askyesnocancel

def patched_showinfo(title, message, **kwargs):
    if 'parent' not in kwargs and _messagebox_root:
        kwargs['parent'] = _messagebox_root
    return original_showinfo(title, message, **kwargs)

def patched_showwarning(title, message, **kwargs):
    if 'parent' not in kwargs and _messagebox_root:
        kwargs['parent'] = _messagebox_root
    return original_showwarning(title, message, **kwargs)

def patched_showerror(title, message, **kwargs):
    if 'parent' not in kwargs and _messagebox_root:
        kwargs['parent'] = _messagebox_root
    return original_showerror(title, message, **kwargs)

def patched_askyesno(title, message, **kwargs):
    if 'parent' not in kwargs and _messagebox_root:
        kwargs['parent'] = _messagebox_root
    return original_askyesno(title, message, **kwargs)

def patched_askokcancel(title, message, **kwargs):
    if 'parent' not in kwargs and _messagebox_root:
        kwargs['parent'] = _messagebox_root
    return original_askokcancel(title, message, **kwargs)

def patched_askretrycancel(title, message, **kwargs):
    if 'parent' not in kwargs and _messagebox_root:
        kwargs['parent'] = _messagebox_root
    return original_askretrycancel(title, message, **kwargs)

def patched_askyesnocancel(title, message, **kwargs):
    if 'parent' not in kwargs and _messagebox_root:
        kwargs['parent'] = _messagebox_root
    return original_askyesnocancel(title, message, **kwargs)

messagebox.showinfo = patched_showinfo
messagebox.showwarning = patched_showwarning
messagebox.showerror = patched_showerror
messagebox.askyesno = patched_askyesno
messagebox.askokcancel = patched_askokcancel
messagebox.askretrycancel = patched_askretrycancel
messagebox.askyesnocancel = patched_askyesnocancel

# ============ ENGINE MANAGER ============
class EngineManager:
    # Explicit mapping engine_name -> class name. Used so that engine discovery
    # does not depend on the (fragile) str.capitalize() convention, which breaks
    # for engines whose class name is not a simple capitalization of the file stem.
    ENGINE_CLASS_NAMES = {
        'classification': 'ClassificationEngine',
        'protocol': 'ProtocolEngine',
    }

    def __init__(self):
        self.engines_dir = Path("engines")
        self.available_engines = {}
        self._discover_engines()

    def _discover_engines(self):
        if not self.engines_dir.exists():
            self.engines_dir.mkdir(parents=True, exist_ok=True)
            return

        for engine_file in self.engines_dir.glob("*_engine.py"):
            engine_name = engine_file.stem.replace('_engine', '')
            data_folder = self.engines_dir / ("protocols" if engine_name == 'protocol' else engine_name)
            data_folder.mkdir(exist_ok=True)

            self.available_engines[engine_name] = {
                'path': engine_file, 'name': engine_name,
                'loaded': False, 'instance': None, 'data_folder': data_folder
            }

    def load_engine(self, engine_name):
        if engine_name not in self.available_engines:
            return None
        info = self.available_engines[engine_name]
        if info['loaded']:
            return info['instance']
        try:
            spec = importlib.util.spec_from_file_location(engine_name, info['path'])
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            cls = getattr(
                module,
                self.ENGINE_CLASS_NAMES.get(engine_name, f"{engine_name.capitalize()}Engine"),
                None,
            )
            if cls:
                inst = cls(str(info['data_folder']))
                info['loaded'] = True
                info['instance'] = inst
                return inst
        except Exception as e:
            print(f"⚠️ Failed to load engine '{engine_name}': {e}")
        return None

    def get_available_engines(self):
        return list(self.available_engines.keys())

# ============ COLOR MANAGER ============
class ColorManager:
    def __init__(self, config_dir):
        self.config_dir = Path(config_dir)
        self.colors = self._load_colors()

    def _load_colors(self):
        f = self.config_dir / "scatter_colors.json"
        default = {
            "classification_colors": {},
            "default_colors": {"background": "#2b2b2b", "foreground": "#ffffff"}
        }
        if f.exists():
            try:
                with open(f) as fh:
                    return json.load(fh)
            except:
                return default
        return default

    def get_foreground(self, classification):
        c = self.colors.get("classification_colors", {}).get(classification)
        return c.get("foreground", self.colors["default_colors"]["foreground"]) if c else self.colors["default_colors"]["foreground"]

    def get_background(self, classification):
        c = self.colors.get("classification_colors", {}).get(classification)
        return c.get("background", self.colors["default_colors"]["background"]) if c else self.colors["default_colors"]["background"]

    def get_all_classifications(self):
        return list(self.colors.get("classification_colors", {}).keys())

# ============ SCIENTIFIC TOOLKIT ============
class ScientificToolkit:
    def __init__(self, root):
        self.root = root
        self.root.title("Scientific Toolkit")
        self.root.geometry("1400x850")
        self.settings = SettingsManager(self)
        self._is_closing = False

        # Apply theme: ui.theme takes priority; fall back to theme.name
        saved_theme = self.settings.get('ui', 'theme') or self.settings.get('theme', 'name')
        # Map legacy ttkbootstrap 1.x theme names to 2.x equivalents BEFORE calling theme_use
        # (ttkbootstrap emits a DeprecationWarning for legacy names inside theme_use)
        LEGACY_THEME_MAP = {
            'superhero': 'darkly',
            'cyborg': 'bootstrap-dark',
            'solar': 'solarized-dark',
            'flatly': 'bootstrap-light',
            'journal': 'united',
            'lumen': 'minty',
            'yeti': 'sandstone',
        }
        effective_theme = LEGACY_THEME_MAP.get(saved_theme, saved_theme)
        try:
            self.root.style.theme_use(effective_theme)
        except Exception:
            try:
                self.root.style.theme_use('darkly')
            except Exception:
                pass

        # Plain tk widgets and windows (most plugin suites) with hard-coded light colours follow the theme.
        # Switch off: user_settings.json ui.theme_plugin_windows = false, or env TOOLKIT_NO_WINDOW_THEMING=1.
        try:
            theme_colors.install(self.root, enabled=self.settings.get('ui', 'theme_plugin_windows') is not False)
        except Exception as e:
            print(f"⚠️ Window theming unavailable: {e}")

        self.engine_manager = EngineManager()
        self.classification_engine = None
        self.protocol_engine = None
        self._load_initial_engines()

        self.config_dir = Path("config")
        self._load_chemical_elements()
        self.color_manager = ColorManager(self.config_dir)

        self.data_hub = DataHub()
        self.samples = self.data_hub.get_all()
        self.plugin_registry = PluginRegistry(self)
        self._register_right_panels()
        self.menu_bar = None
        self.current_engine_name = 'classification'
        self.current_engine = None

        self.tooltip_manager = ToolTipManager()

        max_recent = self.settings.get('recent_files', 'max_files')
        self.recent_files = RecentFilesManager(max_recent=max_recent)

        self.macro_recorder = MacroRecorder(self) if self.settings.get('macro_recorder', 'enabled') else None
        self.project_manager = ProjectManager(self)
        self.script_exporter = ScriptExporter(self) if self.settings.get('script_exporter', 'enabled') else None

        if self.settings.get('auto_save', 'enabled'):
            self.auto_save = AutoSaveManager(self, auto_save_interval=self.settings.get('auto_save', 'interval'))
        else:
            self.auto_save = None

        self._first_run = not Path("config/enabled_plugins.json").exists()
        self.enabled_plugins = self._load_enabled_plugins()
        if self.enabled_plugins == {} and Path("config/enabled_plugins.json").exists():
            try:
                with open("config/enabled_plugins.json", encoding="utf-8") as _fh:
                    self._first_run = (json.load(_fh) == {})   # empty file, not a corrupt one
            except Exception:
                pass
        self.hardware_plugins = {}
        self._added_plugins = set()
        self.plot_plugin_types = []
        self._loaded_plugin_info = {}
        self._plugin_menu_ids = {}      # plugin file stem -> PLUGIN_INFO id used in the menu
        self._plot_type_owner = {}      # plot type name -> plugin file stem
        self._plugin_load_errors = []   # (kind, plugin_id, message), refreshed by _load_plugins

        # Build menu first, then bottom bar (side=BOTTOM must be packed before
        # the expand=True main panel on Windows or it gets squeezed out), then
        # panels, then wire the bottom bar's commands/variables to the panels.
        self._create_menu_structure()
        self._build_bottom_controls()
        self._create_panels()
        self._wire_bottom_controls()

        if self._first_run:
            self._run_first_run_setup()
        self._load_plugins()
        self.root.after(800, self._report_plugin_errors)
        self._refresh_engine_menu()

        self.data_hub.register_observer(self.center)
        self.data_hub.register_observer(self.right)
        try:
            self.data_hub.register_history_listener(self._refresh_history_menu)
            self._refresh_history_menu()
        except Exception as e:
            print(f"Undo/redo menu not connected: {e}")

        if self.settings.get('tooltips', 'enabled'):
            self.root.after(500, self._add_tooltips_to_panels)

        self._apply_ui_settings()
        self.root.protocol("WM_DELETE_WINDOW", self._on_closing)

    def ensure_bottom_bar(self):
        """Ensure the bottom bar exists and is visible (Windows fix)"""
        if hasattr(self, 'bottom_frame') and self.bottom_frame:
            try:
                self.bottom_frame.winfo_exists()
                self.bottom_frame.pack_forget()
                self.bottom_frame.pack(fill=tk.X, side=tk.BOTTOM, padx=8, pady=(0, 8))
                self.bottom_frame.lift()
                self.bottom_frame.update_idletasks()
                return
            except:
                self.bottom_frame = None

        # If we get here, we need to rebuild
        for child in self.root.winfo_children():
            if isinstance(child, ttk.Frame) and child != getattr(self, 'bottom_frame', None):
                try:
                    for subchild in child.winfo_children():
                        if isinstance(subchild, ttk.Button):
                            text = subchild.cget('text')
                            if text in ['◀ Prev', 'Next ▶', 'Select All', '🗑️ Delete']:
                                child.destroy()
                                break
                except:
                    pass

        self._build_bottom_controls()
        self._wire_bottom_controls()
        self.root.update_idletasks()

    def _load_initial_engines(self):
        engines = self.engine_manager.get_available_engines()
        if 'classification' in engines:
            self.classification_engine = self.engine_manager.load_engine('classification')
        if 'protocol' in engines:
            self.protocol_engine = self.engine_manager.load_engine('protocol')

    def _load_chemical_elements(self):
        elements_file = self.config_dir / "chemical_elements.json"
        if elements_file.exists():
            try:
                with open(elements_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    self.chemical_elements = data.get("elements", {})
                    self.ui_groups = data.get("ui_groups", {})
                    self.element_reverse_map = {}
                    for info in self.chemical_elements.values():
                        for var in info["variations"]:
                            self.element_reverse_map[var] = info["standard"]
            except Exception as e:
                self.chemical_elements = {}
                self.element_reverse_map = {}
        else:
            self.chemical_elements = {}
            self.element_reverse_map = {}

    def _apply_ui_settings(self):
        if hasattr(self, 'unsaved_indicator') and not self.settings.get('ui', 'show_unsaved_indicator'):
            self.unsaved_indicator.configure(text="")

    def _cancel_all_tk_callbacks(self):
        """Aggressively cancel all pending Tkinter after callbacks"""
        try:
            if not hasattr(self, 'root') or not self.root:
                return

            # Method 1: Try to get all after IDs from Tkinter
            try:
                after_ids = self.root.tk.call('after', 'info')
                for after_id in after_ids:
                    try:
                        self.root.after_cancel(after_id)
                        print(f"Cancelled callback: {after_id}")
                    except Exception as e:
                        print(f"Could not cancel {after_id}: {e}")
            except Exception as e:
                print(f"Could not get after info: {e}")

            # Method 2: Track and cancel any stored after_ids
            if hasattr(self, '_after_ids'):
                for after_id in self._after_ids[:]:  # Use copy
                    try:
                        self.root.after_cancel(after_id)
                    except:
                        pass
                self._after_ids.clear()

        except Exception as e:
            print(f"Error cancelling callbacks: {e}")

    def _on_closing(self):
        """Handle application closing"""
        print("🛑 Application closing...")

        # Ask first, before anything is stopped: stopping plugins can touch the table, and a "Cancel" must leave
        # the program exactly as it was (auto-save still running, plugins still alive).
        unsaved = hasattr(self, 'data_hub') and self.data_hub.has_unsaved_changes()
        if unsaved and getattr(self, 'auto_save', None):
            # Auto-save is on: do one last save now (to the open project file, else the recovery copy), no questions.
            try:
                self.auto_save._perform_auto_save()
            except Exception as e:
                print(f"Final auto-save failed: {e}")
            unsaved = self.data_hub.has_unsaved_changes()
        if unsaved:
            response = messagebox.askyesnocancel(
                "Save your work?",
                "Your latest changes have not been saved"
                + (" and the automatic save did not work.\n\n" if getattr(self, 'auto_save', None) else " (auto-save is off).\n\n")
                + "Yes: Save now\nNo: Close without saving\nCancel: Stay open")
            if response is None:  # Cancel: stay open, nothing stopped
                return
            elif response and not self.project_manager.save_project():
                return

        self._is_closing = True

        # Stop all plugins first
        if hasattr(self, 'plugins'):
            plugin_list = list(self.plugins.items())  # Create list to avoid modification during iteration
            for plugin_name, plugin in plugin_list:
                if hasattr(plugin, 'stop'):
                    try:
                        print(f"Stopping plugin: {plugin_name}")
                        plugin.stop()
                    except Exception as e:
                        print(f"⚠️ Error stopping plugin {plugin_name}: {e}")
                elif hasattr(plugin, 'on_closing'):
                    try:
                        plugin.on_closing()
                    except Exception as e:
                        print(f"⚠️ Error in plugin {plugin_name} on_closing: {e}")

        # Stop auto-save
        if hasattr(self, 'auto_save') and self.auto_save:
            try:
                self.auto_save.stop()
            except Exception as e:
                print(f"⚠️ Error stopping auto-save: {e}")

        # Cancel ALL pending after callbacks
        self._cancel_all_tk_callbacks()

        # Final callback cleanup
        self._cancel_all_tk_callbacks()

        # Destroy root
        try:
            self.root.destroy()
        except Exception as e:
            print(f"Error destroying root: {e}")
            import os
            os._exit(0)  # Force exit if normal destruction fails

    def _register_after_callback(self, after_id):
        """Register an after callback ID for later cleanup"""
        if not hasattr(self, '_after_ids'):
            self._after_ids = []
        self._after_ids.append(after_id)
        return after_id

    def _open_settings(self):
        dialog = SettingsDialog(self.root, self.settings)
        self.root.wait_window(dialog.window)
        self._reapply_settings()

    def _reapply_settings(self):
        if hasattr(self, 'recent_files'):
            self.recent_files.max_recent = self.settings.get('recent_files', 'max_files')

        if self.settings.get('auto_save', 'enabled'):
            if not self.auto_save:
                self.auto_save = AutoSaveManager(
                    self, auto_save_interval=self.settings.get('auto_save', 'interval')
                )
            else:
                self.auto_save.auto_save_interval = self.settings.get('auto_save', 'interval')
        else:
            if self.auto_save:
                self.auto_save.stop()
                self.auto_save = None

        if self.settings.get('macro_recorder', 'enabled'):
            if not self.macro_recorder:
                self.macro_recorder = MacroRecorder(self)
        else:
            self.macro_recorder = None

        if self.settings.get('script_exporter', 'enabled'):
            if not self.script_exporter:
                self.script_exporter = ScriptExporter(self)
        else:
            self.script_exporter = None
        try:
            cmd = (self.script_exporter.export_current_workflow if self.script_exporter
                   else lambda: messagebox.showinfo("Feature Disabled", "Script Exporter is disabled in Settings"))
            self.file_menu.entryconfig("🐍 Export to Python/R Script", command=cmd)
        except Exception as e:
            print(f"⚠️ Failed to update script-exporter menu entry: {e}")

        if self.settings.get('tooltips', 'enabled'):
            self.root.after(500, self._add_tooltips_to_panels)
        else:
            self.tooltip_manager.clear_all()

        self._update_macro_menu_state()

    def _update_macro_menu_state(self):
        if not hasattr(self, 'workflow_menu'):
            return
        state = tk.NORMAL if self.settings.get('macro_recorder', 'enabled') else tk.DISABLED
        try:
            self.workflow_menu.entryconfig(0, state=state)
            self.workflow_menu.entryconfig(1, state=state)
            self.workflow_menu.entryconfig(3, state=state)
        except Exception as e:
            print(f"⚠️ Failed to update macro menu state: {e}")

    # ── FIELD ORDER AND ICONS ─────────────────────────────────────────
    _FIELD_ORDER = [
        "Geology & Geochemistry",
        "Geochronology & Dating",
        "Petrology & Mineralogy",
        "Structural Geology",
        "Geophysics",
        "GIS & Spatial Science",
        "Archaeology & Archaeometry",
        "Zooarchaeology",
        "Spectroscopy",
        "Chromatography & Analytical Chemistry",
        "Electrochemistry",
        "Materials Science",
        "Thermal Analysis",
        "Solution Chemistry",
        "Molecular Biology & Clinical Diagnostics",
        "Meteorology & Environmental Science",
        "Physics & Test/Measurement",
        "General",
    ]

    _FIELD_ICONS = {
        "Geology & Geochemistry":                   "🪨",
        "Geochronology & Dating":                   "⏳",
        "Petrology & Mineralogy":                   "🔥",
        "Structural Geology":                       "📐",
        "Geophysics":                               "🌍",
        "GIS & Spatial Science":                    "🗺️",
        "Archaeology & Archaeometry":               "🏺",
        "Zooarchaeology":                           "🦴",
        "Spectroscopy":                             "🔬",
        "Chromatography & Analytical Chemistry":    "⚗️",
        "Electrochemistry":                         "⚡",
        "Materials Science":                        "🧱",
        "Thermal Analysis":                         "🌡️",
        "Solution Chemistry":                       "💧",
        "Molecular Biology & Clinical Diagnostics": "🧬",
        "Meteorology & Environmental Science":      "🌤️",
        "Physics & Test/Measurement":               "📡",
        "General":                                  "📦",
    }

    def _get_plugin_category(self, plugin_info):
        if plugin_info.get('field'):
            return plugin_info['field']
        if plugin_info.get('menu_category'):
            return plugin_info['menu_category']

        search_text = " ".join([
            plugin_info.get('name', '').lower(),
            plugin_info.get('description', '').lower(),
            plugin_info.get('id', '').lower()
        ])
        categories = [
            ("Geology & Geochemistry", [
                'geochem', 'normalization', 'normative', 'element', 'trace',
                'major', 'oxide', 'icp', 'xrf', 'pxrf', 'hg mobility', 'ague',
                'compositional', 'geochemical explorer',
            ]),
            ("Geochronology & Dating", [
                'dating', 'geochronology', 'radiometric', 'u-pb', 'concordia',
                'laicpms', 'la-icp', 'isotope mixing', 'geochronology',
            ]),
            ("Petrology & Mineralogy", [
                'petrology', 'petrogenetic', 'magma', 'mineral', 'thin section',
                'microscopy', 'thermobarom', 'cipw', 'niggli', 'rock',
            ]),
            ("Structural Geology", [
                'structural', 'stereonet', 'rose diagram',
            ]),
            ("Geophysics", [
                'geophysics', 'seismic', 'gravity', 'magnetics', 'ert',
                'electromagnetic',
            ]),
            ("GIS & Spatial Science", [
                'gis', 'spatial', 'kriging', 'google earth', 'quartz gis',
                '3d viewer', 'contouring',
            ]),
            ("Archaeology & Archaeometry", [
                'archaeo', 'lithic', 'museum', 'excavation', 'report generator',
                'morphometrics',
            ]),
            ("Zooarchaeology", [
                'zooarch', 'nisp', 'mni', 'taphon', 'faunal', 'bone',
            ]),
            ("Spectroscopy", [
                'spectroscopy', 'spectral', 'ftir', 'raman', 'uv-vis',
            ]),
            ("Chromatography & Analytical Chemistry", [
                'chromatography', 'hplc', 'gc-ms', 'kovats', 'peak integration', 'nmr',
            ]),
            ("Electrochemistry", [
                'electrochemistry', 'cyclic voltamm', 'eis', 'tafel', 'battery', 'rde',
            ]),
            ("Materials Science", [
                'materials', 'nanoindent', 'bet surface', 'dls', 'rheology', 'tensile',
            ]),
            ("Thermal Analysis", [
                'thermal analysis', 'dsc', 'tga', 'dma', 'calorimetry', 'lfa',
            ]),
            ("Solution Chemistry", [
                'solution chemistry', 'speciation', 'piper', 'stiff', 'wqi', 'water quality',
            ]),
            ("Molecular Biology & Clinical Diagnostics", [
                'molecular biology', 'qpcr', 'elisa', 'flow cytometry', 'pcr', 'clinical',
            ]),
            ("Meteorology & Environmental Science", [
                'meteorology', 'weather', 'aqi', 'wind rose', 'solar radiation',
                'evapotranspiration',
            ]),
            ("Physics & Test/Measurement", [
                'physics', 'oscilloscope', 'dmm', 'function generator', 'lcr',
                'test measurement',
            ]),
        ]
        for name, keywords in categories:
            if any(k in search_text for k in keywords):
                return name

        return 'General'

    def _rebuild_advanced_menu(self):
        self.advanced_menu.delete(0, tk.END)

        if not self._loaded_plugin_info:
            self.advanced_menu.add_command(label="No plugins loaded", state=tk.DISABLED)
            return

        downloaded: set = set()
        dl_file = Path("config/downloaded_plugins.json")
        if dl_file.exists():
            try:
                with open(dl_file) as f:
                    downloaded = set(json.load(f))
            except Exception as e:
                print(f"⚠️ Failed to read downloaded_plugins.json: {e}")

        by_field = defaultdict(list)
        for pid, info in self._loaded_plugin_info.items():
            field = info.get('field', 'General')
            by_field[field].append(info)

        sorted_fields = sorted(by_field.keys())

        for field in sorted_fields:
            plugins = sorted(by_field[field], key=lambda x: x['name'].lower())
            icon    = self._FIELD_ICONS.get(field, "📦")
            sub     = tk.Menu(self.advanced_menu, tearoff=0)

            for info in plugins:
                pid          = info['id']
                badge        = "☁️" if pid in downloaded else "🖥"
                plugin_icon  = info.get('icon', '🔧')
                label        = f"{badge} {plugin_icon} {info['name']}"
                sub.add_command(label=label, command=info['command'])

            self.advanced_menu.add_cascade(label=f"{icon}  {field}", menu=sub)

        self.advanced_menu.add_separator()
        self.advanced_menu.add_command(
            label="🔄 Refresh", command=self._rebuild_advanced_menu)

    def _run_first_run_setup(self):
        """Fresh install: scan the plugin folders and let the user choose."""
        splash = getattr(self.root, '_splash', None)
        try:
            if splash is not None:
                splash.withdraw()      # the splash would cover the dialog
            from features.first_run_wizard import run_first_run_wizard
            config = run_first_run_wizard(self.root)
            if config is not None:
                self.enabled_plugins = config
        except Exception as e:
            print(f"⚠️ First-run setup skipped: {e}")
        finally:
            try:
                if splash is not None:
                    splash.deiconify()
                    self.root.update_idletasks()
            except Exception:
                pass

    def _load_enabled_plugins(self):
        f = Path("config/enabled_plugins.json")
        if f.exists():
            try:
                with open(f) as fh:
                    return json.load(fh)
            except Exception as e:
                print(f"⚠️ Failed to read enabled_plugins.json: {e}")
        return {}

    def validate_plugin_data(self, data_rows):
        if not data_rows:
            return []
        try:
            from unit_standardizer import is_standard_column as _is_std_col
        except Exception:
            def _is_std_col(_name):
                return False
        filtered = []
        for row in data_rows:
            if hasattr(self.left, 'normalize_column_name') and hasattr(self.left, 'column_mappings'):
                clean_row = {}
                notes_parts = []
                seen = set()
                for k, v in row.items():
                    if not k or not k.strip():
                        continue
                    nk = self.left.normalize_column_name(k, self.left.column_mappings)
                    cv = str(v).strip() if v is not None else ''   # 0 / 0.0 are real values
                    if nk == 'Sample_ID' and nk not in seen:
                        clean_row[nk] = cv
                        seen.add(nk)
                    elif nk in self.left.column_mappings.values() and nk not in seen:
                        try:
                            clean_row[nk] = float(cv.replace(',', ''))
                        except ValueError:
                            clean_row[nk] = cv
                        seen.add(nk)
                    elif _is_std_col(nk) and nk not in seen and cv != '':
                        # a standardized concentration column (Pr_ppm, Ge_ppm, ...): its own column
                        try:
                            clean_row[nk] = float(cv.replace(',', ''))
                            seen.add(nk)
                        except ValueError:
                            notes_parts.append(f"{k}: {cv}")
                    else:
                        notes_parts.append(f"{k}: {cv}")
                if notes_parts:
                    clean_row['Notes'] = ' | '.join(notes_parts)
                if clean_row:
                    filtered.append(clean_row)
            else:
                filtered.append(row)
        return filtered

    def import_data_from_plugin(self, data_rows, units=None):
        """Import rows from a plugin. Concentration units are standardized first
        (unit_standardizer: exact conversion to Cu_ppm / SiO2_wt style columns, duplicates merged).
        units: optional {column: unit} for columns that carry no unit in their name."""
        if not data_rows:
            return
        self._last_unit_report = None
        try:
            import unit_standardizer
            data_rows, rep = unit_standardizer.standardize_rows(data_rows, units)
            self._last_unit_report = rep
            for line in unit_standardizer.format_report(rep):
                print(f"📐 {line}")
        except Exception as e:
            print(f"⚠️ Unit standardizing skipped: {e}")
        filtered = self.validate_plugin_data(data_rows)
        if filtered:
            self.data_hub.add_samples(filtered)
            self.samples = self.data_hub.get_all()

    def _create_menu_structure(self):
        self.menu_bar = tk.Menu(self.root)
        self.root.config(menu=self.menu_bar)
        self.advanced_menu = tk.Menu(self.menu_bar, tearoff=0)

        self.file_menu = tk.Menu(self.menu_bar, tearoff=0)
        self.menu_bar.add_cascade(label="File", menu=self.file_menu)
        self.file_menu.add_command(label="🆕 New Project (Ctrl+N)", command=self.project_manager.new_project, accelerator="Ctrl+N")
        self.file_menu.add_command(label="💾 Save Project (Ctrl+S)", command=self.project_manager.save_project, accelerator="Ctrl+S")
        self.file_menu.add_command(label="📂 Open Project (Ctrl+O)", command=self.project_manager.load_project, accelerator="Ctrl+O")
        self.file_menu.add_separator()
        self.file_menu.add_command(label="Import data file... (CSV, Excel, PDF, JSON, XML, ...)", command=lambda: self._import_with_macro(), accelerator="Ctrl+I")
        self.file_menu.add_separator()
        self.file_menu.add_command(label="Export CSV... (Ctrl+E)", command=self._export_csv, accelerator="Ctrl+E")
        self.file_menu.add_command(label="🐍 Export to Python/R Script",
            command=lambda: self.script_exporter.export_current_workflow() if self.script_exporter
            else lambda: messagebox.showinfo("Feature Disabled", "Script Exporter is disabled in Settings"))
        self.file_menu.add_separator()
        self.recent_menu = tk.Menu(self.file_menu, tearoff=0)
        self.file_menu.add_cascade(label="📜 Recent Files", menu=self.recent_menu)
        self._update_recent_files_menu()
        self.file_menu.add_separator()
        self.file_menu.add_command(label="Exit (Ctrl+Q)", command=self._on_closing, accelerator="Ctrl+Q")

        self.edit_menu = tk.Menu(self.menu_bar, tearoff=0)
        self.menu_bar.add_cascade(label="Edit", menu=self.edit_menu)
        # entries 0/1 are Undo/Redo; their text and state follow the data hub's history (_refresh_history_menu)
        self.edit_menu.add_command(label="Undo", command=self._do_undo, accelerator="Ctrl+Z", state=tk.DISABLED)
        self.edit_menu.add_command(label="Redo", command=self._do_redo, accelerator="Ctrl+Y", state=tk.DISABLED)
        self.edit_menu.add_command(label="History...", command=self._show_history)
        self.edit_menu.add_separator()
        self.edit_menu.add_command(label="Delete Selected (Del)", command=self._delete_selected, accelerator="Del")
        self.edit_menu.add_command(label="Select All (Ctrl+A)", command=self._select_all, accelerator="Ctrl+A")
        self.edit_menu.add_separator()
        self.edit_menu.add_command(label="Find... (Ctrl+F)", command=self._focus_search, accelerator="Ctrl+F")

        self.workflow_menu = tk.Menu(self.menu_bar, tearoff=0)
        self.menu_bar.add_cascade(label="Workflow", menu=self.workflow_menu)
        macro_state = tk.NORMAL if self.settings.get('macro_recorder', 'enabled') else tk.DISABLED
        self.workflow_menu.add_command(label="🔴 Start Recording (Ctrl+R)", command=self._start_macro_recording, accelerator="Ctrl+R", state=macro_state)
        self.workflow_menu.add_command(label="⏸️ Stop Recording (Ctrl+T)", command=self._stop_macro_recording, accelerator="Ctrl+T", state=macro_state)
        self.workflow_menu.add_separator()
        self.workflow_menu.add_command(label="📋 Manage Macros (Ctrl+M)", command=self._open_macro_manager, accelerator="Ctrl+M", state=macro_state)

        self.tools_menu = tk.Menu(self.menu_bar, tearoff=0)
        self.menu_bar.add_cascade(label="Tools", menu=self.tools_menu)
        self.tools_menu.add_command(label="Plugin Manager", command=self._open_plugin_manager)
        self.tools_menu.add_command(label="Check dependencies...", command=self._check_dependencies_now)
        self.tools_menu.add_command(label="Send data to R Console", command=lambda: self.center.send_rows_to_r(),
                                    state=tk.DISABLED)
        self._r_menu_index = self.tools_menu.index(tk.END)
        # the entry is only live while the R Console is enabled and R is installed
        self.tools_menu.configure(postcommand=self._update_r_menu_item)
        self.tools_menu.add_separator()
        self.engine_menu = tk.Menu(self.tools_menu, tearoff=0)
        self.tools_menu.add_cascade(label="🔧 Switch Engine", menu=self.engine_menu)
        self.tools_menu.add_separator()
        self.tools_menu.add_separator()
        self.tools_menu.add_command(label="⚙️ Settings", command=self._open_settings)

        self.help_menu = tk.Menu(self.menu_bar, tearoff=0)
        self.help_menu.add_command(label="Allowed Columns", command=self.show_allowed_columns)
        self.help_menu.add_command(label="⌨️ Keyboard Shortcuts", command=self._show_keyboard_shortcuts)
        self.help_menu.add_separator()
        self.help_menu.add_command(label="⚠️ Disclaimer", command=self.show_disclaimer)
        self.help_menu.add_command(label="About", command=self.show_about)
        self.help_menu.add_command(label="🔄 Check for Updates", command=self._check_for_updates)
        self.help_menu.add_separator()
        self.help_menu.add_command(label="❤️ Support the Project", command=self.show_support)

        self._setup_keyboard_shortcuts()

    def _check_for_updates(self):
        from features.update_checker import HTTPUpdateChecker
        HTTPUpdateChecker(self, local_version=APP_INFO["version"]).check()

    def _export_csv(self):
        samples = self.data_hub.get_all()
        if not samples:
            messagebox.showwarning("No Data", "No data to export")
            return
        path = filedialog.asksaveasfilename(defaultextension=".csv",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")])
        if not path:
            return
        try:
            if self.macro_recorder:
                self.macro_recorder.record_action('export_csv', filepath=path)
            with open(path, 'w', newline='', encoding='utf-8') as f:
                writer = csv.DictWriter(f, fieldnames=self.data_hub.get_column_names())
                writer.writeheader()
                writer.writerows(samples)
            self.data_hub.mark_saved()
            messagebox.showinfo("Success", f"Exported {len(samples)} rows to {path}")
        except Exception as e:
            messagebox.showerror("Export Error", str(e))

    def _open_plugin_manager(self):
        self.center.set_status("Opening Plugin Manager...", "processing")
        try:
            from plugins.plugin_manager import PluginManager
            pm = PluginManager(self)
            pm.protocol("WM_DELETE_WINDOW", lambda: (pm.destroy(), self.center.set_status("Ready")))
        except ImportError as e:
            self.center.set_status("Plugin Manager not found", "error")
            messagebox.showerror("Error", f"Plugin Manager not found: {e}")

    def _create_panels(self):
        self.main = ttk.Frame(self.root)
        self.main.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        self.main_pane = ttk.Panedwindow(self.main, orient=tk.HORIZONTAL)
        self.main_pane.pack(fill=tk.BOTH, expand=True)

        self.left = LeftPanel(self.main_pane, self)
        self.main_pane.add(self.left.frame, weight=1)

        self.center = CenterPanel(self.main_pane, self)
        self.main_pane.add(self.center.frame, weight=8)

        self.right = RightPanel(self.main_pane, self)
        self.main_pane.add(self.right.frame, weight=1)

        # Both side panels start at the same width (the right panel's natural one) and,
        # having equal weight, keep sharing extra space equally when the window is resized.
        self._side_sized = False
        self.main_pane.bind("<Configure>", self._equalize_side_panels)

    def _equalize_side_panels(self, event=None):
        """Once, as soon as the window has a real size: left panel width = right panel width."""
        if self._side_sized:
            return
        try:
            total = self.main_pane.winfo_width()
            if total < 400:
                return
            self._side_sized = True
            side = max(self.right.frame.winfo_reqwidth(), 260)
            side = min(side, total // 4)
            self.main_pane.sashpos(0, side)
            self.main_pane.sashpos(1, total - side)
        except Exception:
            self._side_sized = True

    def _wire_bottom_controls(self):
        """Connect bottom bar buttons and labels to the center panel.

        Called after _create_panels() so self.center is guaranteed to exist.
        The bottom bar is built before the panels (for correct Windows pack
        ordering), so commands and textvariable references are set here.
        """
        self.prev_btn.configure(command=self.center.prev_page)
        self.next_btn.configure(command=self.center.next_page)
        self.status_label.configure(textvariable=self.center.status_var)
        self.status_label.bind("<Button-1>", lambda e: self._show_status_details())

    def _toggle_select_all(self):
        total = self.data_hub.row_count()
        all_selected = len(self.center.selected_rows) == total and total > 0
        if all_selected:
            self.center.deselect_all()
            self.select_toggle_btn.configure(text="Select All")
        else:
            self.center.select_all()
            self.select_toggle_btn.configure(text="Deselect All")

    def _delete_selected(self):
        selected = self.center.get_selected_indices()
        if selected and messagebox.askyesno("Confirm", f"Delete {len(selected)} selected row(s)?"):
            self.data_hub.delete_rows(selected)
            self.samples = self.data_hub.get_all()
            if hasattr(self, 'select_toggle_btn'):
                self.select_toggle_btn.configure(text="Select All")

    def auto_size_columns(self, tree, samples, force=False):
        if not samples or not tree.get_children():
            return
        for col in tree["columns"]:
            if col == "☐":
                tree.column(col, width=30)
                continue
            max_width = len(str(col)) * 8
            for item in list(tree.get_children())[:50]:
                values = tree.item(item, "values")
                idx = list(tree["columns"]).index(col)
                if idx < len(values):
                    max_width = max(max_width, len(str(values[idx])) * 7)
            tree.column(col, width=min(max(80, max_width), 300))

    def _build_bottom_controls(self):
        """Build the bottom navigation/status bar.

        This must be called BEFORE _create_panels() on Windows so that the
        side=BOTTOM widget is registered with pack before the expand=True
        main frame claims all available space.  Commands that reference
        self.center are wired up later in _wire_bottom_controls().
        """
        bottom = ttk.Frame(self.root, bootstyle="dark")
        bottom.pack(fill=tk.X, side=tk.BOTTOM, padx=8, pady=(0, 8))
        self.bottom_frame = bottom

        nav = ttk.Frame(bottom, bootstyle="dark")
        nav.pack(side=tk.LEFT, padx=10, pady=6)

        # Commands are placeholders; wired to center panel in _wire_bottom_controls()
        self.prev_btn = ttk.Button(nav, text="◀ Prev", command=lambda: None,
                                   bootstyle="secondary-outline", width=10)
        self.prev_btn.pack(side=tk.LEFT, padx=5, pady=2)

        # "Page 3 of 120" is an indicator; click it to type a page number and jump (Enter = go, Esc / click away = cancel)
        page_box = ttk.Frame(nav, bootstyle="dark")
        page_box.pack(side=tk.LEFT, padx=8, pady=2)
        self._page_box = page_box
        self._page_var = tk.StringVar(value="1")
        self.page_label = ttk.Label(page_box, text="Page 1 of 1", bootstyle="light", width=14, anchor=tk.CENTER,
                                    cursor="xterm")
        self.page_label.pack(side=tk.LEFT)
        self.page_label.bind("<Button-1>", self._edit_page)
        self.page_entry = ttk.Entry(page_box, textvariable=self._page_var, width=14, justify=tk.CENTER)
        self.page_entry.bind("<Return>", self._jump_to_page)
        self.page_entry.bind("<KP_Enter>", self._jump_to_page)
        self.page_entry.bind("<FocusOut>", self._cancel_page_edit)
        self.page_entry.bind("<Escape>", self._cancel_page_edit)

        self.next_btn = ttk.Button(nav, text="Next ▶", command=lambda: None,
                                   bootstyle="secondary-outline", width=10)
        self.next_btn.pack(side=tk.LEFT, padx=5, pady=2)

        self.total_label = ttk.Label(nav, text="Total: 0 rows", bootstyle="light", width=16)
        self.total_label.pack(side=tk.LEFT, padx=12, pady=2)

        sel = ttk.Frame(bottom, bootstyle="dark")
        sel.pack(side=tk.RIGHT, padx=10, pady=6)

        self.unsaved_indicator = ttk.Label(sel, text="", bootstyle="danger", width=2)
        self.unsaved_indicator.pack(side=tk.LEFT, padx=6, pady=2)

        self.select_toggle_btn = ttk.Button(
            sel, text="Select All", command=self._toggle_select_all,
            bootstyle="primary", width=12
        )
        self.select_toggle_btn.pack(side=tk.LEFT, padx=6, pady=2)

        ttk.Button(
            sel, text="🗑️ Delete", command=self._delete_selected,
            bootstyle="danger", width=10
        ).pack(side=tk.LEFT, padx=6, pady=2)

        self.sel_label = ttk.Label(sel, text="Selected: 0", bootstyle="light", width=14)
        self.sel_label.pack(side=tk.LEFT, padx=10, pady=2)

        status_frame = ttk.Frame(bottom, bootstyle="dark")
        # Same row as the page buttons and the Select/Delete buttons: the progress line takes all the width
        # that is left between "Total" (left) and "Select All" (right) and follows the window as it is resized.
        status_frame.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=10, pady=6)

        # textvariable is wired to center.status_var in _wire_bottom_controls()
        self._bottom_status_var = tk.StringVar(value="Starting...")
        try:
            from ui.status_bar import StatusBar
            st = ttk.Style()
            self.status_label = StatusBar(status_frame, width=10, fg=st.lookup("TLabel", "foreground") or "#e6e6e6")
            self.status_label.configure(textvariable=self._bottom_status_var)
            self.status_label.pack(fill=tk.X, padx=6, pady=2)
        except Exception as e:           # keep the plain label if the progress line cannot be drawn
            print(f"Progress status line unavailable: {e}")
            self.status_label = ttk.Label(
                status_frame, textvariable=self._bottom_status_var,
                anchor=tk.W, cursor="hand2", bootstyle="light"
            )
            self.status_label.pack(fill=tk.X, padx=6, pady=2)

        self._check_unsaved_changes()

    def _check_unsaved_changes(self):
        """Check for unsaved changes and update indicator"""
        # CRITICAL: Check if we're closing and don't reschedule
        if self._is_closing:
            return

        if hasattr(self, 'data_hub') and hasattr(self, 'unsaved_indicator'):
            if self.data_hub.has_unsaved_changes():
                self.unsaved_indicator.configure(text="●", bootstyle="danger")
            else:
                self.unsaved_indicator.configure(text="○", bootstyle="secondary")

        # Only reschedule if we're not closing
        if not self._is_closing:
            self.root.after(2000, self._check_unsaved_changes)

    def _show_status_details(self):
        if not hasattr(self.center, 'last_operation'):
            return
        op = self.center.last_operation
        t = op.get('type')
        if t == 'plugin_fetch':
            messagebox.showinfo("Plugin Fetch Details", op.get('warning', 'No details'))
        elif t == 'update_error':
            messagebox.showerror("Update Error", op.get('error', 'Unknown error'))
        elif t == 'update_available':
            if messagebox.askyesno("Update Available",
                f"Version {op['new_version']} is available.\n\nDownload now?"):
                self._check_for_updates()
        elif t == 'app_update':
            from features.update_checker import HTTPUpdateChecker
            HTTPUpdateChecker(self, local_version=APP_INFO["version"]).show_update_dialog(
                changed_files=op['changed'], new_commit=op['new_commit'], new_version=op['new_version'])
        else:
            current = self.center.status_var.get()
            if current and current != "Ready":
                messagebox.showinfo("Status", current)

    def update_pagination(self, current_page, total_pages, total_rows):
        self.current_page = current_page
        self.total_pages = total_pages
        self.page_label.configure(text=f"Page {current_page + 1} of {total_pages}")
        self.total_label.configure(text=f"Total: {total_rows} rows")
        self.prev_btn.configure(state=tk.NORMAL if current_page > 0 else tk.DISABLED)
        self.next_btn.configure(state=tk.NORMAL if current_page < total_pages - 1 else tk.DISABLED)

    def _edit_page(self, event=None):
        """Click on 'Page X of Y': swap the label for a box holding X, ready to be typed over."""
        if self.page_entry.winfo_ismapped():
            return
        self._page_var.set(str(self.current_page + 1))
        self.page_label.pack_forget()
        self.page_entry.pack(side=tk.LEFT)
        self.page_entry.focus_set()
        self.page_entry.select_range(0, tk.END)
        self.page_entry.icursor(tk.END)
        return "break"

    def _cancel_page_edit(self, event=None):
        if self.page_entry.winfo_ismapped():
            self.page_entry.pack_forget()
            self.page_label.pack(side=tk.LEFT)
        if event is not None and event.keysym == "Escape":
            self.root.focus_set()

    def _jump_to_page(self, event=None):
        """Enter in the page box: go to that page (1..last). Not a whole number -> stay where we are."""
        try:
            wanted = int(self._page_var.get().strip())
        except ValueError:
            wanted = None
        self._cancel_page_edit()
        self.root.focus_set()                          # leave the box so the table gets the keys again
        if wanted is None:
            return "break"
        last = max(1, getattr(self, "total_pages", 1))
        if not 1 <= wanted <= last:                   # only a page that exists
            self.center.set_status(f"Page {wanted} does not exist: choose 1 to {last}", "warning")
            return "break"
        try:
            self.center.go_to_page(wanted - 1)
        except Exception as e:
            print(f"Page jump failed: {e}")
        return "break"

    def update_selection(self, count):
        self.sel_label.configure(text=f"Selected: {count}")
        if hasattr(self, 'select_toggle_btn'):
            total = self.data_hub.row_count()
            self.select_toggle_btn.configure(
                text="Deselect All" if count == total and total > 0 else "Select All")

    def _refresh_engine_menu(self):
        self.engine_menu.delete(0, tk.END)
        engines = self.engine_manager.get_available_engines()
        if not engines:
            self.engine_menu.add_command(label="No engines found", state="disabled")
            return
        for name in sorted(engines):
            self.engine_menu.add_command(
                label=f"{'✓ ' if name == self.current_engine_name else '  '}{name.capitalize()} Engine",
                command=lambda e=name: self._switch_engine(e)
            )
        self.engine_menu.add_separator()
        self.engine_menu.add_command(label="⟲ Refresh", command=self._refresh_engine_menu)

    def _switch_engine(self, engine_name):
        try:
            engine = self.engine_manager.load_engine(engine_name)
            if engine:
                self.classification_engine = engine
                self.current_engine = engine
                self.current_engine_name = engine_name
                if engine_name == 'protocol':
                    self.protocol_engine = engine
                if hasattr(self, 'right'):
                    self.right.refresh_for_engine(engine_name)
                self._refresh_engine_menu()
            else:
                messagebox.showerror("Error", f"Failed to load {engine_name} engine")
        except Exception as e:
            messagebox.showerror("Error", f"Engine switch failed: {e}")

    def _report_plugin_errors(self, parent=None):
        """After the plugins are loaded: install the packages that enabled plugins need but cannot import, then
        offer the programs (Julia, R, Ollama) that pip cannot install, then show one short summary of plugins that
        still failed to load."""
        errors = list(getattr(self, '_plugin_load_errors', []))
        parent = parent or self.root

        # Plugins that need a Python package that is not installed. Covers plugins that failed to load AND
        # enabled plugins that loaded but switch features off without it.
        try:
            from features.dependency_installer import (
                find_missing_packages, find_missing_for_enabled, install_packages)
            from engines.dependency_rules import pip_name, split_auto
            missing = find_missing_packages(errors)
            for pid, pkgs in find_missing_for_enabled(self.enabled_plugins).items():
                have = missing.setdefault(pid, [])
                have.extend(p for p in pkgs if p not in have)
            missing = {pid: [pip_name(p) for p in pkgs] for pid, pkgs in missing.items()}
        except Exception:
            missing = {}
        if not hasattr(self, '_dep_install_tried'):
            self._dep_install_tried = set()

        try:
            with open("config/downloaded_plugins.json", encoding="utf-8") as _fh:
                downloaded = set(json.load(_fh))
        except Exception:
            downloaded = set()
        auto_on = bool(self._dependency_settings().get("auto_install", True))
        # automatic: well-known packages wanted by plugins that came with the toolkit.
        # asked first: everything else (hardware drivers, niche packages, anything a downloaded plugin lists),
        # and everything when "auto_install" is switched off in config/dependency_settings.json
        auto_pkgs, ask_pkgs = [], []
        for pid, pkgs in missing.items():
            if pid in downloaded or not auto_on:
                ask_pkgs.extend(pkgs)
            else:
                a_, k_ = split_auto(pkgs)
                auto_pkgs.extend(a_); ask_pkgs.extend(k_)
        auto_pkgs = sorted(set(auto_pkgs) - self._dep_install_tried)
        ask_pkgs = sorted(set(ask_pkgs) - self._dep_install_tried - set(auto_pkgs))
        failed_ids = {e[1] for e in errors}
        silent_ids = {pid for pid in missing if pid not in failed_ids}

        def install(pkgs, then):
            self._dep_install_tried.update(pkgs)

            def cb(ok, tail):
                if not ok:
                    hint = ""
                    if "externally-managed" in tail:
                        hint = ("\n\nYour Python is managed by the system. Install the packages in a "
                                "virtual environment, or run pip yourself with --break-system-packages.")
                    messagebox.showerror("Install failed",
                                         f"pip could not install: {', '.join(pkgs)}\n\n{tail}{hint}", parent=parent)
                then(ok)
            install_packages(parent, pkgs, cb)

        def done(installed_ok):
            if installed_ok and silent_ids:
                messagebox.showinfo(
                    "Restart needed",
                    "Installed. Restart the toolkit so these plugins pick up the new packages:\n\n"
                    + ", ".join(sorted(silent_ids)), parent=parent)
            # Only plugins that failed to load need loading again; reloading everything duplicates tabs and menu entries.
            if installed_ok and failed_ids & set(missing):
                self._load_plugins()
                self._report_plugin_errors(parent)      # packages already tried are not tried again
                return
            self._offer_external_tools(parent)
            self._show_load_errors(errors, parent)

        def ask_step(auto_ok):
            if ask_pkgs and messagebox.askyesno(
                    "Missing packages",
                    "To work fully, these plugins use some less common Python packages, "
                    "so the toolkit asks before installing them:\n\n"
                    + "\n".join(f"• {pid}: {', '.join(sorted(set(pk) & set(ask_pkgs)))}"
                                for pid, pk in sorted(missing.items()) if set(pk) & set(ask_pkgs))
                    + "\n\nInstall them now?", parent=parent):
                install(ask_pkgs, lambda ok: done(ok or auto_ok))
            else:
                done(auto_ok)

        if auto_pkgs:
            install(auto_pkgs, ask_step)
        else:
            ask_step(False)

    def _update_r_menu_item(self):
        try:
            from ui import r_bridge
            self.tools_menu.entryconfigure(self._r_menu_index,
                                           state=tk.NORMAL if r_bridge.available(self) else tk.DISABLED)
        except Exception:
            pass

    def _check_dependencies_now(self):
        """Tools > Check dependencies: look again for missing packages and programs of the enabled plugins."""
        self._dep_install_tried = set()
        try:
            self._offer_external_tools(self.root, force=True)
        finally:
            self._report_plugin_errors(self.root)

    def _dependency_settings(self):
        try:
            with open("config/dependency_settings.json", encoding="utf-8") as fh:
                return dict(json.load(fh))
        except Exception:
            return {}

    def _save_dependency_settings(self, data):
        try:
            Path("config").mkdir(exist_ok=True)
            with open("config/dependency_settings.json", "w", encoding="utf-8") as fh:
                json.dump(data, fh, indent=2)
        except Exception as e:
            print(f"Could not save config/dependency_settings.json: {e}")

    def _offer_external_tools(self, parent=None, force=False):
        """Julia / R / Ollama for the plugins that are switched on and cannot run without them."""
        try:
            from features.external_tools_dialog import offer_missing_tools
            offer_missing_tools(self, parent or self.root, force=force)
        except Exception as e:
            print(f"External tool check skipped: {e}")

    def _show_load_errors(self, errors, parent):
        if not errors:
            return
        lines = [f"• {pid} ({kind}): {str(msg)[:90]}" for kind, pid, msg in errors[:10]]
        if len(errors) > 10:
            lines.append(f"... and {len(errors) - 10} more (see the console)")
        try:
            messagebox.showwarning(
                "Plugins failed to load",
                f"{len(errors)} enabled plugin(s) could not be loaded:\n\n" + "\n".join(lines),
                parent=parent)
        except Exception:
            pass

    def _load_plugins(self):
        self._plugin_load_errors = []
        config_file = Path("config/enabled_plugins.json")
        if config_file.exists():
            try:
                with open(config_file) as f:
                    self.enabled_plugins = json.load(f)
            except:
                self.enabled_plugins = {}

        hw_dir = Path("plugins/hardware")
        if hasattr(self, 'left') and hasattr(self.left, 'remove_hardware_button'):
            for pid, entry in list(self.hardware_plugins.items()):
                info = entry.get('info', {})
                self.left.remove_hardware_button(name=info.get('name', pid), icon=info.get('icon', '🔌'))
        self.hardware_plugins = {}

        # Track which plugin IDs already had buttons added by setup_plugin()
        # to avoid duplicate button creation
        buttons_added_by_setup = set()

        if hw_dir.exists():
            for py_file in hw_dir.glob("*.py"):
                if py_file.stem in ["__init__", "plugin_manager"]:
                    continue
                plugin_id = py_file.stem
                if not self.enabled_plugins.get(plugin_id, False):
                    continue
                try:
                    spec = importlib.util.spec_from_file_location(plugin_id, py_file)
                    module = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(module)
                    try:
                        from ui import embed_mode
                        embed_mode.attach(module, self, plugin_id)   # lets [Open Full Suite] show it in the data table place
                    except Exception as _e:
                        print(f"⚠️ Embed mode unavailable for {plugin_id}: {_e}")
                    if hasattr(module, 'PLUGIN_INFO'):
                        info = module.PLUGIN_INFO
                        inst = None
                        if hasattr(self, 'left'):
                            self.left._loading_hw = (plugin_id, info, module)   # so its button knows which suite it is
                        try:
                            if hasattr(module, 'register_plugin'):
                                inst = module.register_plugin(self)
                            elif hasattr(module, 'setup_plugin'):
                                inst = module.setup_plugin(self)
                        finally:
                            if hasattr(self, 'left'):
                                self.left._loading_hw = None
                        if inst:
                            # Store a reference to the plugin instance with its ID
                            if not hasattr(self, '_plugin_instances'):
                                self._plugin_instances = {}
                            self._plugin_instances[plugin_id] = inst
                            inst._plugin_id = plugin_id

                            # Only add hardware button if setup_plugin() didn't already do it
                            # (setup_plugin functions call add_hardware_button internally)
                            if inst and hasattr(self, 'left'):
                                button_added = getattr(inst, '_button_added', False)
                                if not button_added:
                                    # Enhancement 5: Wrap command to set _active_hw_plugin
                                    # when hardware plugin is activated
                                    base_cmd = getattr(inst, 'open_window', None) or getattr(inst, 'show_interface', None)
                                    if base_cmd:
                                        def make_cmd(pid=plugin_id, cmd=base_cmd):
                                            def wrapped():
                                                self._active_hw_plugin = pid
                                                cmd()
                                            return wrapped
                                    else:
                                        make_cmd = None
                                    self.left._loading_hw = (plugin_id, info, module)
                                    try:
                                        self.left.add_hardware_button(
                                            name=info.get('name', plugin_id),
                                            icon=info.get('icon', '🔌'),
                                            command=make_cmd() if make_cmd else None,
                                        )
                                    finally:
                                        self.left._loading_hw = None
                                    inst._button_added = True
                                    buttons_added_by_setup.add(plugin_id)
                            self.hardware_plugins[plugin_id] = {'instance': inst, 'info': info, 'file': py_file}
                            # Register with plugin registry for cross-layer lookup
                            self.plugin_registry.register_hardware_plugin(plugin_id, info, inst)
                except Exception as e:
                    print(f"⚠️ Failed to load hardware plugin '{plugin_id}': {e}")
                    self._plugin_load_errors.append(("hardware", plugin_id, e))

        software_dirs = [Path("plugins/software"), Path("plugins/add-ons")]
        software_loaded = False

        # Forget software plugins that are no longer enabled, so they do not
        # come back when the Advanced menu is rebuilt from _loaded_plugin_info.
        pruned_any = False
        for stem, menu_id in list(self._plugin_menu_ids.items()):
            if not self.enabled_plugins.get(stem, False):
                self._loaded_plugin_info.pop(menu_id, None)
                self._added_plugins.discard(menu_id)
                self._added_plugins.discard(stem)
                del self._plugin_menu_ids[stem]
                pruned_any = True
        for stem in list(getattr(self.center, '_plugin_tab_frames', {})):
            if not self.enabled_plugins.get(stem, False):
                self.center.remove_tab_plugin(stem)
        stale_plots = {n for n, owner in self._plot_type_owner.items()
                       if not self.enabled_plugins.get(owner, False)}
        if stale_plots:
            self.plot_plugin_types = [p for p in self.plot_plugin_types if p[0] not in stale_plots]
            for n in stale_plots:
                del self._plot_type_owner[n]
            pruned_any = True

        for software_dir in software_dirs:
            if not software_dir.exists():
                continue
            for py_file in software_dir.glob("*.py"):
                if py_file.stem in ["__init__", "plugin_manager"]:
                    continue
                plugin_id = py_file.stem
                if not self.enabled_plugins.get(plugin_id, False):
                    continue
                try:
                    spec = importlib.util.spec_from_file_location(plugin_id, py_file)
                    module = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(module)
                    if software_dir.name == 'software':
                        try:
                            from ui import embed_mode
                            embed_mode.attach(module, self, plugin_id)   # optional: main window inside the toolkit
                        except Exception as _e:
                            print(f"⚠️ Embed mode unavailable for {plugin_id}: {_e}")
                    if hasattr(module, 'PLOT_TYPES') and isinstance(module.PLOT_TYPES, dict):
                        for name, func in module.PLOT_TYPES.items():
                            if name not in [p[0] for p in self.plot_plugin_types]:
                                self.plot_plugin_types.append((name, func))
                                self._plot_type_owner[name] = plugin_id
                    if hasattr(module, 'PLUGIN_INFO'):
                        info = module.PLUGIN_INFO
                        inst = None
                        if hasattr(module, 'register_plugin'):
                            inst = module.register_plugin(self)
                        elif hasattr(module, 'setup_plugin'):
                            inst = module.setup_plugin(self)
                        if inst:
                            software_loaded = True
                            if hasattr(inst, 'create_tab'):
                                if 'console' not in info.get('category', '') and 'console' not in plugin_id:
                                    if hasattr(self.center, 'add_tab_plugin') and not (
                                            hasattr(self.center, 'has_tab_plugin') and self.center.has_tab_plugin(plugin_id)):
                                        self.center.add_tab_plugin(plugin_id, info.get('name', plugin_id), info.get('icon', '🔧'), inst)
                                    continue
                            if plugin_id not in self._added_plugins:
                                self._add_to_advanced_menu(info, inst)
                                self._added_plugins.add(plugin_id)
                                if info.get('id', '') in self._loaded_plugin_info:
                                    self._plugin_menu_ids[plugin_id] = info.get('id', '')
                            # Register with plugin registry for cross-layer lookup
                            self.plugin_registry.register_software_plugin(plugin_id, info, inst)
                            plugin_name = info.get('name', '').lower()
                            plugin_desc = info.get('description', '').lower()
                            ai_kw = ['ai','assistant','chat','gemini','claude','grok','deepseek','ollama','copilot','chatgpt']
                            if any(kw in plugin_name or kw in plugin_id.lower() or kw in plugin_desc for kw in ai_kw):
                                if hasattr(inst, 'query') and hasattr(self.center, 'add_ai_plugin'):
                                    self.center.add_ai_plugin(plugin_name=info.get('name', plugin_id),
                                                               plugin_icon=info.get('icon', '🤖'),
                                                               plugin_instance=inst)
                except Exception as e:
                    print(f"⚠️ Failed to load software plugin '{plugin_id}': {e}")
                    self._plugin_load_errors.append(("software", plugin_id, e))

        if self.plot_plugin_types:
            self.center.update_plot_types(self.plot_plugin_types)
        elif pruned_any:
            try:
                self.center.plot_types = []
                self.center.plot_type_combo['values'] = []
                self.center.plot_type_combo.set("")
            except Exception:
                pass

        tools_index = help_index = None
        advanced_exists = help_exists = False
        try:
            for i in range(self.menu_bar.index("end") + 1):
                try:
                    label = self.menu_bar.entrycget(i, "label")
                    if label == "Tools":     tools_index = i
                    elif label == "Help":    help_exists = True; help_index = i
                    elif label == "Advanced": advanced_exists = True
                except: pass
        except: pass

        if (software_loaded and self._loaded_plugin_info) or pruned_any:
            self._rebuild_advanced_menu()
            if self._loaded_plugin_info and not advanced_exists:
                if tools_index is not None:
                    self.menu_bar.insert_cascade(tools_index + 1, label="Advanced", menu=self.advanced_menu)
                elif help_exists:
                    self.menu_bar.insert_cascade(help_index, label="Advanced", menu=self.advanced_menu)
                else:
                    self.menu_bar.add_cascade(label="Advanced", menu=self.advanced_menu)

        if not help_exists:
            self.menu_bar.add_cascade(label="Help", menu=self.help_menu)

    def _register_right_panels(self):
        """Pre-scan all ui/right_panel_*.py files and register panel classes
        with the plugin registry so hardware/software plugins can find them."""
        import sys as _sys
        from pathlib import Path
        import importlib

        ui_dir = Path("ui").resolve()
        if not ui_dir.exists():
            return

        # Ensure ui package is importable
        ui_parent = str(ui_dir.parent)
        if ui_parent not in _sys.path:
            _sys.path.insert(0, ui_parent)

        import ui as ui_pkg
        if not hasattr(ui_pkg, '__path__'):
            ui_pkg.__path__ = [str(ui_dir)]

        for py_file in sorted(ui_dir.glob("right_panel_*.py")):
            if py_file.stem in ["__init__", "right_panel", "right_panel_patch"]:
                continue
            try:
                field_id = py_file.stem.replace("right_panel_", "")
                module_name = f"ui.{py_file.stem}"
                # Import normally so relative imports (from .right_panel import ...) work
                module = importlib.import_module(module_name)

                # Find the panel class (subclass of FieldPanelBase with is_right_panel=True)
                from ui.right_panel import FieldPanelBase
                for attr_name in dir(module):
                    attr = getattr(module, attr_name)
                    if (isinstance(attr, type) and
                        issubclass(attr, FieldPanelBase) and
                        attr != FieldPanelBase and
                        getattr(attr, 'is_right_panel', False)):
                        panel_id = getattr(attr, 'PANEL_ID', None)
                        if panel_id:
                            self.plugin_registry.register_right_panel_class(panel_id, attr)
                            break
            except Exception as e:
                print(f"⚠️ Failed to register right panel {py_file.stem}: {e}")

    def _busy_open(self, name, fn):
        """Opening a tool on a big table can take a while: show 'Loading <tool> ...' meanwhile."""
        def opener(*a, **k):
            try:
                from ui import busy
            except Exception:
                return fn(*a, **k)
            return busy.run(self.root, f"Loading {name}", fn, *a, **k)
        return opener

    def _add_to_advanced_menu(self, info, inst):
        plugin_id = info.get('id', '')
        if plugin_id in self._added_plugins:
            return
        open_method = getattr(inst, 'open_window', None) or getattr(inst, 'show_interface', None)
        if open_method:
            field = self._get_plugin_category(info)
            self._loaded_plugin_info[plugin_id] = {
                'name':        info.get('name', 'Unknown'),
                'icon':        info.get('icon', '🔧'),
                'command':     self._busy_open(info.get('name', 'tool'), open_method),
                'id':          plugin_id,
                'description': info.get('description', ''),
                'field':       field,
            }
            self._added_plugins.add(plugin_id)

    def _setup_keyboard_shortcuts(self):
        self.root.bind('<Control-n>', lambda e: self.project_manager.new_project())
        self.root.bind('<Control-o>', lambda e: self.project_manager.load_project())
        self.root.bind('<Control-s>', lambda e: self.project_manager.save_project())
        self.root.bind('<Control-i>', lambda e: self._import_with_macro())
        self.root.bind('<Control-e>', lambda e: self._export_csv())
        self.root.bind('<Control-q>', lambda e: self._on_closing())
        self.root.bind('<Delete>', lambda e: self._delete_selected())
        self.root.bind('<Control-a>', lambda e: self._select_all())
        self.root.bind('<Control-A>', lambda e: self._select_all())
        self.root.bind('<Control-f>', lambda e: self._focus_search())
        self.root.bind('<Control-F>', lambda e: self._focus_search())
        if self.root.tk.call('tk', 'windowingsystem') == 'x11':      # other keyboard layouts (Hebrew ...): the F key's own code
            self.root.bind('<Control-Key>', lambda e: self._focus_search() if e.keycode == 41 else None, add='+')
        # Undo / redo of data operations. Not while typing in a text field (those keep their own undo).
        self.root.bind('<Control-z>', self._do_undo)
        self.root.bind('<Control-y>', self._do_redo)
        self.root.bind('<Control-Y>', self._do_redo)
        self.root.bind('<Control-Shift-Z>', self._do_redo)
        if self.macro_recorder:
            self.root.bind('<Control-r>', lambda e: self._start_macro_recording())
            self.root.bind('<Control-t>', lambda e: self._stop_macro_recording())
            self.root.bind('<Control-m>', lambda e: self._open_macro_manager())
        self.root.bind('<F1>', lambda e: self._show_keyboard_shortcuts())
        self.root.bind('<F5>', lambda e: self._refresh_all())

    # ------------------------------------------------------------------ undo / redo
    _TEXT_CLASSES = ("Entry", "TEntry", "Text", "TCombobox", "Combobox", "Spinbox", "TSpinbox")

    def _typing_focus(self):
        try:
            w = self.root.focus_get()
            return w is not None and w.winfo_class() in self._TEXT_CLASSES
        except Exception:
            return False

    def _refresh_history_menu(self):
        """Edit > Undo / Redo: text and enabled state follow the data hub's history."""
        hub = getattr(self, 'data_hub', None)
        menu = getattr(self, 'edit_menu', None)
        if hub is None or menu is None:
            return
        try:
            for idx, word, can, label in ((0, "Undo", hub.can_undo(), hub.undo_label()),
                                          (1, "Redo", hub.can_redo(), hub.redo_label())):
                text = f"{word}: {label}" if can and label else word
                menu.entryconfigure(idx, label=text, state=tk.NORMAL if can else tk.DISABLED)
        except Exception as e:
            print(f"History menu refresh failed: {e}")

    def _do_undo(self, event=None):
        if event is not None and self._typing_focus():
            return None
        return self._replay_history('Undo', self.data_hub.undo)

    def _do_redo(self, event=None):
        if event is not None and self._typing_focus():
            return None
        return self._replay_history('Redo', self.data_hub.redo)

    def _replay_history(self, word, fn):
        label = fn()
        if label is None:
            self.center.set_status(f"Nothing to {word.lower()}", "info")
            return "break"
        # The hub already told the observers (center table + right panel refresh on every event).
        # Re-validate what the table keeps between refreshes: selection, sort order, page.
        center, n = self.center, self.data_hub.row_count()
        center.selected_rows = {i for i in center.selected_rows if i < n}
        if getattr(center, 'sorted_indices', None) and len(center.sorted_indices) != n:
            center.sorted_indices = None
        pages = max(1, -(-n // max(1, center.page_size)))
        if center.current_page >= pages:
            center.current_page = pages - 1
        self.samples = self.data_hub.get_all()
        if hasattr(self, 'select_toggle_btn'):
            self.select_toggle_btn.configure(text="Select All")
        center.set_status(f"{word}: {label}", "success")
        return "break"

    def _show_history(self):
        hub = self.data_hub
        done, undone = hub.history(20), hub.redo_history(20)
        lines = [f"{i + 1}. {t}" for i, t in enumerate(done)] or ["(nothing yet)"]
        text = "Last operations (newest first):\n" + "\n".join(lines)
        if undone:
            text += "\n\nUndone (can be redone):\n" + "\n".join(undone)
        messagebox.showinfo("History", text)

    def _import_with_macro(self):
        filepath = filedialog.askopenfilename(filetypes=self.left._dialog_filetypes())
        if filepath:
            if self.macro_recorder:
                self.macro_recorder.record_action('import_file', filepath=filepath)
            self.recent_files.add(filepath)
            self._update_recent_files_menu()
            self.left.import_csv(filepath)

    def _update_recent_files_menu(self):
        self.recent_menu.delete(0, tk.END)
        items = self.recent_files.get_menu_items()
        if items:
            for item in items:
                self.recent_menu.add_command(label=item['label'],
                    command=lambda p=item['path']: self._open_recent_file(p))
            self.recent_menu.add_separator()
            self.recent_menu.add_command(label="Clear Recent Files", command=self._clear_recent_files)
        else:
            self.recent_menu.add_command(label="(No recent files)", state=tk.DISABLED)

    def _open_recent_file(self, filepath):
        if self.macro_recorder:
            self.macro_recorder.record_action('import_file', filepath=filepath)
        self.left.import_csv(filepath)

    def _clear_recent_files(self):
        if messagebox.askyesno("Clear Recent Files", "Clear all recent files?"):
            self.recent_files.clear()
            self._update_recent_files_menu()

    def _select_all(self):
        """Ctrl+A / Edit > Select All: every row of the table (all pages). Typing fields keep
        their own Ctrl+A (select the text)."""
        focus = self.root.focus_get()
        if focus is not None and focus.winfo_class() in ("Entry", "TEntry", "Text", "TCombobox", "Spinbox", "TSpinbox"):
            try:
                if focus.winfo_class() == "Text":
                    focus.tag_add("sel", "1.0", "end")
                else:
                    focus.select_range(0, "end")
                    focus.icursor("end")
            except Exception:
                pass
            return "break"
        if hasattr(self, 'center'):
            self.center.select_all()
            if hasattr(self, 'select_toggle_btn'):
                self.select_toggle_btn.configure(text="Deselect All")
        return "break"

    def _focus_search(self):
        """Edit > Find / Ctrl+F, anywhere in the toolkit: turn the status line at the bottom into a search box.
        It is the same search as the box above the table (typing filters the rows, any column). Enter keeps the
        filter and gives the status line back; Esc (or the x) also clears the search."""
        c = getattr(self, 'center', None)
        if c is None or not hasattr(c, 'search_var'):
            return "break"
        try:
            bar = getattr(self, '_find_bar', None)
            lab = getattr(self, 'status_label', None)
            if bar is None and lab is not None:
                host = lab.master
                bar = ttk.Frame(host)
                ttk.Label(bar, text="\U0001F50D Find:", bootstyle="light").pack(side=tk.LEFT, padx=(6, 6))
                ent = ttk.Entry(bar, textvariable=c.search_var)
                ent.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))
                ttk.Label(bar, text="any column  |  Enter: keep filter   Esc: clear", bootstyle="secondary").pack(side=tk.LEFT, padx=6)
                ttk.Button(bar, text="\u2715", width=3, bootstyle="secondary",
                           command=lambda: self._close_find(clear=True)).pack(side=tk.LEFT)
                c.search_var.trace_add('write', lambda *a: self._find_changed())
                ent.bind('<Return>', lambda e: self._close_find(clear=False))
                ent.bind('<Escape>', lambda e: self._close_find(clear=True))
                self._find_bar, self._find_entry, self._find_host_label = bar, ent, lab
                try:                                   # a job that shows progress or a result takes the line back (filter stays)
                    lab.on_busy = lambda: self._close_find(clear=False, announce=False)
                except Exception:
                    pass
            if bar is not None:
                self._find_host_label.pack_forget()
                bar.pack(fill=tk.X, padx=6, pady=2)
                self._find_entry.focus_force()
                self._find_entry.select_range(0, 'end')
                self._find_entry.icursor('end')
            else:                                    # no status line to use: fall back to the box above the table
                e = c.search_entry
                e.focus_force()
                e.select_range(0, 'end')
        except Exception as ex:
            print(f"Find: {ex}")
        return "break"

    def _find_changed(self):
        """Tools that list things of their own (the Excavation Analysis Suite ...) add a function to
        self.find_listeners; it gets the search text each time it changes, so one search box serves everything."""
        text = self.center.search_var.get()
        for fn in list(getattr(self, 'find_listeners', [])):
            try:
                fn(text)
            except Exception:
                try:
                    self.find_listeners.remove(fn)
                except Exception:
                    pass

    def _close_find(self, clear=False, announce=True):
        bar = getattr(self, '_find_bar', None)
        if bar is None or not bar.winfo_ismapped():
            return "break"
        try:
            if clear:
                self.center.search_var.set("")
            bar.pack_forget()
            self._find_host_label.pack(fill=tk.X, padx=6, pady=2)
            if announce and not clear and self.center.search_var.get().strip():
                self.center.set_status(f"Filter: '{self.center.search_var.get().strip()}'  (Ctrl+F to change, Esc there to clear)")
        except Exception as ex:
            print(f"Find: {ex}")
        return "break"

    def _refresh_all(self):
        self.data_hub.notify_observers()

    def _start_macro_recording(self):
        if not self.settings.get('macro_recorder', 'enabled') or not self.macro_recorder:
            messagebox.showinfo("Feature Disabled", "Macro Recorder is disabled.")
            return
        self.macro_recorder.start_recording()
        self.workflow_menu.entryconfig(0, label="🔴 Recording... (Ctrl+T to stop)")
        messagebox.showinfo("Recording", "Macro recording started!")

    def _stop_macro_recording(self):
        if not self.macro_recorder or not self.macro_recorder.is_recording:
            messagebox.showwarning("Not Recording", "No macro is currently being recorded")
            return
        macro = self.macro_recorder.stop_recording()
        self.workflow_menu.entryconfig(0, label="🔴 Start Recording (Ctrl+R)")
        if not macro:
            messagebox.showinfo("Empty Macro", "No actions were recorded")
            return
        dialog = ttk.Toplevel(self.root)
        dialog.title("Save Macro")
        dialog.geometry("400x160")
        dialog.transient(self.root)
        ttk.Label(dialog, text="Macro Name:", bootstyle="light").pack(pady=(20, 5))
        name_var = tk.StringVar(value=f"Workflow_{datetime.now().strftime('%Y%m%d_%H%M%S')}")
        entry = ttk.Entry(dialog, textvariable=name_var, width=40, bootstyle="light")
        entry.pack(pady=5)
        entry.focus_set()
        def save():
            name = name_var.get().strip()
            if name:
                self.macro_recorder.save_macro(name, macro)
                dialog.destroy()
        ttk.Button(dialog, text="Save", command=save, bootstyle="primary").pack(pady=8)
        dialog.bind('<Return>', lambda e: save())

    def _open_macro_manager(self):
        if not self.settings.get('macro_recorder', 'enabled') or not self.macro_recorder:
            messagebox.showinfo("Feature Disabled", "Macro Recorder is disabled.")
            return
        MacroManagerDialog(self.root, self.macro_recorder)

    def _show_keyboard_shortcuts(self):
        win = ttk.Toplevel(self.root)
        win.title("⌨️ Keyboard Shortcuts")
        win.geometry("520x580")
        ttk.Label(win, text="Keyboard Shortcuts",
                  font=("Segoe UI", 14, "bold"), bootstyle="light").pack(pady=(20, 10))
        from tkinter.scrolledtext import ScrolledText
        text = ScrolledText(win, wrap=tk.WORD, font=("Courier", 10),
                            relief=tk.FLAT, bd=0)
        text.pack(fill=tk.BOTH, expand=True, padx=20, pady=5)
        text.insert(tk.END, """
FILE OPERATIONS
═══════════════════════════════════════════════════
Ctrl+N          New Project
Ctrl+O          Open Project
Ctrl+S          Save Project
Ctrl+I          Import Data
Ctrl+E          Export CSV
Ctrl+Q          Quit

EDIT OPERATIONS
═══════════════════════════════════════════════════
Delete          Delete Selected Rows
Ctrl+Z          Undo last data operation
Ctrl+Y          Redo (also Ctrl+Shift+Z)
Ctrl+A          Select All
Ctrl+F          Find/Search

WORKFLOW/MACROS
═══════════════════════════════════════════════════
Ctrl+R          Start Recording Macro
Ctrl+T          Stop Recording Macro
Ctrl+M          Manage Macros

OTHER
═══════════════════════════════════════════════════
F1              Show This Help
F5              Refresh All Panels

MOUSE
═══════════════════════════════════════════════════
Double-Click    Show Sample Details
Right-Click     Context Menu (Edit, Copy, Delete)
        """.strip())
        text.configure(state=tk.DISABLED)
        ttk.Button(win, text="Close", command=win.destroy, bootstyle="secondary").pack(pady=12)

    def _add_tooltips_to_panels(self):
        if not hasattr(self, 'tooltip_manager'):
            return
        if hasattr(self, 'left'):
            if hasattr(self.left, 'import_btn'):
                self.tooltip_manager.add(self.left.import_btn, "Import data from CSV or Excel files")
            if hasattr(self.left, 'add_btn'):
                self.tooltip_manager.add(self.left.add_btn, "Add a new sample manually")
        if hasattr(self, 'center') and hasattr(self.center, 'plot_btn'):
            self.tooltip_manager.add(self.center.plot_btn, "Generate visualization")
        if hasattr(self, 'right') and hasattr(self.right, 'apply_btn'):
            self.tooltip_manager.add(self.right.apply_btn, "Apply selected classification scheme")

    def show_allowed_columns(self):
        from tkinter.scrolledtext import ScrolledText
        win = ttk.Toplevel(self.root)
        win.title("🔬 Standardized Columns")
        win.geometry("620x520")
        text = ScrolledText(win, wrap=tk.WORD, font=("Courier", 10), relief=tk.FLAT)
        text.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        text.insert(tk.END, "STANDARDIZED COLUMN NAMES\n" + "="*50 + "\n\nSource: chemical_elements.json\n\n")
        for group_name, columns in getattr(self, 'ui_groups', {}).items():
            text.insert(tk.END, f"\n{group_name}:\n" + "-"*30 + "\n")
            for col in sorted(columns):
                display = col
                for info in self.chemical_elements.values():
                    if info["standard"] == col:
                        display = info.get("display_name", col)
                        break
                text.insert(tk.END, f"  • {display}\n")
        text.configure(state=tk.DISABLED)

    def show_disclaimer(self):
        win = ttk.Toplevel(self.root)
        win.title("⚠️ Important Disclaimer")
        win.transient(self.root)
        frm = ttk.Frame(win, padding=20)
        frm.pack(fill=tk.BOTH, expand=True)
        ttk.Label(frm, text="⚠️", font=("Segoe UI", 40), bootstyle="warning").pack()
        ttk.Label(frm, text="IMPORTANT DISCLAIMER",
                  font=("Segoe UI", 14, "bold"), bootstyle="warning").pack(pady=8)
        style = ttk.Style.get_instance()
        _bg = style.colors.get('dark') if hasattr(style, 'colors') else "#2b2b2b"
        _fg = style.colors.get('light') if hasattr(style, 'colors') else "#dddddd"
        text = tk.Text(frm, wrap=tk.WORD, font=("Segoe UI", 10), height=14, width=60,
                       bg=_bg, fg=_fg, relief=tk.FLAT, padx=10, pady=10)
        text.pack(fill=tk.BOTH, expand=True)
        text.insert("1.0", (
            "This software is intended for RESEARCH and EDUCATIONAL use only.\n\n"
            "• Automated classifications are based on published scientific thresholds.\n\n"
            "• Results MUST be verified by qualified specialists before use in formal conclusions.\n\n"
            "• All classifications should be validated against published reference data.\n\n"
            "• This tool assists analysis — it does not replace expert judgment.\n\n"
            "• Developers assume no responsibility for conclusions without expert validation.\n\n"
            "By using this software, you acknowledge these limitations."
        ))
        text.configure(state=tk.DISABLED)
        ttk.Button(frm, text="OK", command=win.destroy,
                   bootstyle="warning-outline", width=12).pack(pady=12)
        win.update_idletasks()
        w, h = win.winfo_reqwidth() + 40, win.winfo_reqheight() + 40
        win.geometry(f"{w}x{h}+{(win.winfo_screenwidth()-w)//2}+{(win.winfo_screenheight()-h)//2}")

    def show_about(self):
        win = ttk.Toplevel(self.root)
        win.title("About Scientific Toolkit")
        win.transient(self.root)

        main_container = ttk.Frame(win, padding=25)
        main_container.pack(fill=tk.BOTH, expand=True)

        frm = ttk.Frame(main_container)
        frm.pack(fill=tk.BOTH, expand=True)

        header_frame = ttk.Frame(frm)
        header_frame.pack(fill=tk.X, pady=(0, 10))

        ttk.Label(header_frame, text="Scientific Toolkit v2.5",
                font=("Segoe UI", 16, "bold")).pack()
        ttk.Label(header_frame, text="(Based on Basalt Provenance Triage Toolkit v10.2)",
                font=("Segoe UI", 9, "italic")).pack()
        ttk.Label(header_frame, text="© 2026 Sefy Levy  •  All Rights Reserved").pack(pady=2)

        email = ttk.Label(header_frame, text="sefy76@gmail.com", cursor="hand2")
        email.pack()
        email.bind("<Button-1>", lambda e: webbrowser.open("mailto:sefy76@gmail.com"))

        ttk.Label(header_frame, text="DOI: https://doi.org/10.5281/zenodo.18727755",
                cursor="hand2").pack()
        ttk.Label(header_frame, text="CC BY-NC-SA 4.0 — Non-commercial research & education use",
                font=("Segoe UI", 9, "italic")).pack(pady=(6, 4))
        ttk.Label(header_frame, text="A unified platform for scientific data analysis with plugin architecture",
                wraplength=500, justify="center").pack(pady=(0, 8))

        ded = ttk.LabelFrame(frm, text="Dedication")
        ded.pack(pady=8, fill=tk.X)

        ded_content = ttk.Frame(ded, padding=16)
        ded_content.pack(fill=tk.X)

        ttk.Label(ded_content, text="Dedicated to my beloved",
                font=("Segoe UI", 10, "bold")).pack(pady=(0, 2))
        ttk.Label(ded_content, text="Camila",
                font=("Segoe UI", 12, "italic")).pack()
        ttk.Label(ded_content, text="Special thanks to my sister",
                font=("Segoe UI", 9, "bold")).pack(pady=(8, 2))
        ttk.Label(ded_content, text="Or Levy", font=("Segoe UI", 10, "italic")).pack()
        ttk.Label(ded_content, text="In loving memory of my mother").pack(pady=(8, 2))
        ttk.Label(ded_content, text="Chaya Levy", font=("Segoe UI", 10, "italic")).pack()

        footer_frame = ttk.Frame(frm)
        footer_frame.pack(fill=tk.X, pady=(12, 0))

        ttk.Label(footer_frame, text="Development: Sefy Levy (2026)").pack()
        ttk.Label(footer_frame, text="Implementation with generous help from:").pack()
        ttk.Label(footer_frame, text="Gemini • Copilot • ChatGPT • Claude • DeepSeek • Mistral • Grok",
                font=("Segoe UI", 9, "italic")).pack()
        ttk.Label(footer_frame, text="If used in research — please cite:",
                font=("Segoe UI", 9, "bold")).pack(pady=(12, 2))

        citation_frame = ttk.Frame(footer_frame)
        citation_frame.pack(fill=tk.X)
        ttk.Label(citation_frame,
                text="Levy, S. (2026). Scientific Toolkit v2.5.0.\n"
                    "Based on Basalt Provenance Triage Toolkit v10.2.\n"
                    "https://doi.org/10.5281/zenodo.24932845",
                justify="center", wraplength=500).pack()

        button_frame = ttk.Frame(frm)
        button_frame.pack(fill=tk.X, pady=(16, 5))
        ttk.Button(button_frame, text="Close", command=win.destroy, width=12).pack()

        win.update_idletasks()
        width = 600
        height = 650
        win.geometry(f"{width}x{height}+{(win.winfo_screenwidth()-width)//2}+{(win.winfo_screenheight()-height)//2}")
        win.resizable(False, False)

    def show_support(self):
        win = ttk.Toplevel(self.root)
        win.title("Support Scientific Toolkit")
        win.transient(self.root)
        frm = ttk.Frame(win, padding=25)
        frm.pack(fill=tk.BOTH, expand=True)

        ttk.Label(frm, text="Support the Project",
                font=("Segoe UI", 16, "bold")).pack(pady=(0, 6))
        ttk.Label(frm, text="Scientific Toolkit v2.5").pack()
        ttk.Label(frm, text="Based on Basalt Provenance Triage Toolkit v10.2",
                font=("Segoe UI", 9, "italic")).pack(pady=2)
        ttk.Label(frm, text="Created by Sefy Levy • 2026").pack(pady=4)

        email_link = ttk.Label(frm, text="sefy76@gmail.com", cursor="hand2")
        email_link.pack(pady=2)
        email_link.bind("<Button-1>", lambda e: webbrowser.open("mailto:sefy76@gmail.com"))

        ttk.Label(frm, text="This tool is 100% free and open-source (CC BY-NC-SA 4.0)\nfor research and educational use.",
                justify="center", wraplength=400).pack(pady=(12, 16))
        ttk.Separator(frm).pack(fill=tk.X, pady=10)
        ttk.Label(frm,
                text="If this tool has saved you time, helped with your research,\n"
                    "any support is deeply appreciated.",
                justify="center", wraplength=400).pack(pady=(0, 16))

        donate_container = ttk.LabelFrame(frm, text="Ways to Support")
        donate_container.pack(fill=tk.X, pady=8, padx=10)

        donate_frame = ttk.Frame(donate_container, padding=14)
        donate_frame.pack(fill=tk.X)

        for label, url in [
            ("☕ Ko-fi – Buy me a coffee", "https://ko-fi.com/sefy76"),
            ("💳 PayPal.me – Quick one-time donation", "https://paypal.me/sefy76"),
            ("🔁 Liberapay – Recurring (0% fee)", "https://liberapay.com/sefy76"),
        ]:
            ttk.Button(donate_frame, text=label,
                    command=lambda u=url: webbrowser.open(u)).pack(fill=tk.X, pady=4, padx=8)

        ttk.Separator(frm).pack(fill=tk.X, pady=14)
        ttk.Label(frm, text="Thank you for believing in open scientific tools.",
                font=("Segoe UI", 9, "italic")).pack(pady=(0, 8))
        ttk.Button(frm, text="Close", command=win.destroy).pack(pady=6)

        win.update_idletasks()
        w, h = frm.winfo_reqwidth() + 50, frm.winfo_reqheight() + 50
        win.geometry(f"{w}x{h}+{(win.winfo_screenwidth()-w)//2}+{(win.winfo_screenheight()-h)//2}")

# ============ MAIN ============
def main():
    root = ttk.Window(themename="darkly")
    root.withdraw()
    set_messagebox_parent(root)

    splash = tk.Toplevel(root)
    splash.overrideredirect(True)
    w, h = 500, 300
    ws, hs = splash.winfo_screenwidth(), splash.winfo_screenheight()
    splash.geometry(f"{w}x{h}+{(ws-w)//2}+{(hs-h)//2}")
    splash.configure(bg='#2c3e50')
    root._splash = splash   # lets the first-run dialog hide it while it is open

    main_frame = tk.Frame(splash, bg='#2c3e50', padx=30, pady=30)
    main_frame.pack(fill=tk.BOTH, expand=True)

    tk.Label(main_frame, text="🔬", font=("Segoe UI", 48),
             bg='#2c3e50', fg='#3498db').pack(pady=(0, 10))
    tk.Label(main_frame, text="Scientific Toolkit",
             font=("Segoe UI", 18, "bold"),
             bg='#2c3e50', fg='white').pack()

    msg_var = tk.StringVar(value="Loading components...")
    tk.Label(main_frame, textvariable=msg_var,
             font=("Segoe UI", 10),
             bg='#2c3e50', fg='#bdc3c7').pack(pady=(0, 20))

    progress = ttk.Progressbar(main_frame, mode='determinate', length=400, bootstyle="info-striped")
    progress.pack(pady=10)

    percent_var = tk.StringVar(value="0%")
    tk.Label(main_frame, textvariable=percent_var,
             font=("Segoe UI", 10, "bold"),
             bg='#2c3e50', fg='#3498db').pack()

    tk.Label(main_frame, text="v2.5",
             font=("Segoe UI", 8),
             bg='#2c3e50', fg='#7f8c8d').pack(side=tk.BOTTOM, pady=(20, 0))

    splash.update()

    def create_app():
        steps = [
            (10, "Loading engines..."),
            (25, "Loading configuration..."),
            (55, "Building interface..."),
            (80, "Loading plugins..."),
            (95, "Finalizing..."),
            (100, "Ready!")
        ]

        for value, message in steps:
            msg_var.set(message)
            progress['value'] = value
            percent_var.set(f"{value}%")
            splash.update()

        app = ScientificToolkit(root)

        splash.after(300, lambda: (splash.destroy(), root.deiconify()))

    root.after(100, create_app)
    root.mainloop()

if __name__ == "__main__":
    main()
