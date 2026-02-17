"""
Plugin Manager v2.0 - Unified Store
Author: Sefy Levy

3 TABS · 3 CATEGORIES · SMART TOGGLE · REAL REMOVAL · SECURE INSTALL
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
✓ CHECK → Enable + Add to menu
✗ UNCHECK → Disable + REMOVE FROM MENU instantly
⚡ Smart button: ENABLE N / DISABLE N
🛡️ SHA‑256 verification for downloaded plugins (if provided)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""

PLUGIN_MANAGER_INFO = {
    "id": "plugin_manager",
    "name": "🔌 Plugin Manager",
    "version": "2.0",
    "author": "Sefy Levy"
}

import tkinter as tk
from tkinter import ttk, messagebox
import json
import subprocess
import threading
import importlib.util
import ast
import sys
from pathlib import Path
import urllib.request
import urllib.error
import hashlib

class PluginManager(tk.Toplevel):
    # Import name → pip package name (extended)
    IMPORT_MAPPING = {
        "google-generativeai": "google.generativeai",
        "numpy": "numpy",
        "pandas": "pandas",
        "matplotlib": "matplotlib",
        "scipy": "scipy",
        "scikit-learn": "sklearn",
        "scikit-image": "skimage",
        "opencv-python": "cv2",
        "opencv-contrib-python": "cv2",
        "pyserial": "serial",
        "pillow": "PIL",
        "ctypes": "ctypes",
        "umap-learn": "umap",
        "python-docx": "docx",
        "simplekml": "simplekml",
        "pyvista": "pyvista",
        "geopandas": "geopandas",
        "pynmea2": "pynmea2",
        "watchdog": "watchdog",
        "pythonnet": "clr",
        "earthengine-api": "ee",
        "pybaselines": "pybaselines",
        "lmfit": "lmfit",
        "contextily": "contextily",
        "shapely": "shapely",
        "pyproj": "pyproj",
        "descartes": "descartes",
        "mapclassify": "mapclassify",
        "rasterio": "rasterio",
        "rioxarray": "rioxarray",
        "osmnx": "osmnx",
        "trimesh": "trimesh",
        "emcee": "emcee",
        "corner": "corner",
        "joblib": "joblib",
        "openpyxl": "openpyxl",
        "pyrolite": "pyrolite",
        "seaborn": "seaborn",
        "missingno": "missingno",
        "bs4": "bs4",
        "requests": "requests",
        "anthropic": "anthropic",
        "openai": "openai",
    }

    STORE_INDEX_URL = "https://gitlab.com/sefy76/scientific-toolkit/-/raw/main/plugins/plugins.json?ref_type=heads"

    def __init__(self, parent_app):
        super().__init__(parent_app.root)
        self.app = parent_app

        self.title("🔌 Plugin Manager v2.0")
        self.geometry("620x500")
        self.minsize(580, 450)
        self.transient(parent_app.root)

        self.config_dir = Path("config")
        self.config_dir.mkdir(exist_ok=True)
        self.enabled_file = self.config_dir / "enabled_plugins.json"

        # Local plugins
        self.local_plugins_by_category = self._discover_all()
        self.enabled_plugins = self._load_enabled()
        self.plugin_vars = {}          # only for local plugins
        self.plugin_rows = {}

        # Remote plugins (will be fetched)
        self.remote_plugins_by_category = {"add-on": [], "software": [], "hardware": []}
        self.remote_fetched = False

        self._build_ui()
        self._update_button_state()
        self._center_window()
        self.grab_set()

        # Start fetching remote index in background
        self._fetch_remote_index()

    # ────────────────────────────────────────────────────────────
    # DISCOVERY · READ ONLY · NO MENU CREATION
    # ────────────────────────────────────────────────────────────
    def _discover_all(self):
        """Scan folders, extract PLUGIN_INFO, sort by category."""
        categories = {"add-on": [], "software": [], "hardware": []}
        folder_map = {
            "add-on": Path("plugins/add-ons"),
            "software": Path("plugins/software"),
            "hardware": Path("plugins/hardware")
        }
        for category, folder in folder_map.items():
            if not folder.exists():
                folder.mkdir(parents=True, exist_ok=True)
                continue
            for py_file in folder.glob("*.py"):
                if py_file.stem in ["__init__", "plugin_manager"]:
                    continue
                info = self._extract_info(py_file, category)
                if info:
                    categories[category].append(info)
        for cat in categories:
            categories[cat].sort(key=lambda x: x.get('name', x['id']))
        return categories

    def _extract_info(self, py_file, default_category):
        """Extract PLUGIN_INFO via import (preferred) or AST fallback."""
        # Method 1: Import
        try:
            spec = importlib.util.spec_from_file_location(py_file.stem, py_file)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            if hasattr(module, 'PLUGIN_INFO'):
                info = module.PLUGIN_INFO.copy()
                info['category'] = default_category
                info['path'] = str(py_file)
                info['module'] = py_file.stem
                return info
        except:
            pass
        # Method 2: AST
        try:
            with open(py_file, 'r', encoding='utf-8') as f:
                tree = ast.parse(f.read())
            for node in ast.walk(tree):
                if isinstance(node, ast.Assign):
                    for target in node.targets:
                        if isinstance(target, ast.Name) and target.id == 'PLUGIN_INFO':
                            info = ast.literal_eval(node.value)
                            info['category'] = default_category
                            info['path'] = str(py_file)
                            info['module'] = py_file.stem
                            return info
        except:
            pass
        return None

    # ────────────────────────────────────────────────────────────
    # REMOTE INDEX FETCH
    # ────────────────────────────────────────────────────────────
    def _fetch_remote_index(self):
        """Fetch remote plugin index in background."""
        def fetch():
            try:
                with urllib.request.urlopen(self.STORE_INDEX_URL, timeout=10) as response:
                    data = response.read().decode('utf-8')
                    all_remote = json.loads(data)
                # Organise by category, excluding the plugin manager itself
                for cat in self.remote_plugins_by_category:
                    self.remote_plugins_by_category[cat] = [
                        p for p in all_remote if p.get('category') == cat and p.get('id') != 'plugin_manager'
                    ]
                self.remote_fetched = True
                # Refresh current category if it's visible
                current = self.category_var.get()
                if current in self.frames:
                    self._refresh_category(current)
            except Exception as e:
                print(f"⚠️ Failed to fetch remote index: {e}")

        threading.Thread(target=fetch, daemon=True).start()

    # ────────────────────────────────────────────────────────────
    # STATE MANAGEMENT
    # ────────────────────────────────────────────────────────────
    def _load_enabled(self):
        if self.enabled_file.exists():
            try:
                with open(self.enabled_file) as f:
                    return json.load(f)
            except:
                return {}
        return {}

    def _save_enabled(self):
        enabled = {pid: var.get() for pid, var in self.plugin_vars.items()}
        with open(self.enabled_file, 'w') as f:
            json.dump(enabled, f, indent=2)
        return enabled

    # ────────────────────────────────────────────────────────────
    # DEPENDENCY CHECK
    # ────────────────────────────────────────────────────────────
    def _check_deps(self, requires):
        if not requires:
            return True, []
        missing = []
        for pkg in requires:
            if pkg == 'ctypes':
                continue
            import_name = self.IMPORT_MAPPING.get(pkg, pkg)
            try:
                if importlib.util.find_spec(import_name) is None:
                    missing.append(pkg)
            except:
                missing.append(pkg)
        return len(missing) == 0, missing

    def _install_deps(self, plugin_name, packages):
        """Spawn pip install in a non-blocking window, then refresh category."""
        win = tk.Toplevel(self)
        win.title(f"📦 Installing: {plugin_name}")
        win.geometry("600x400")
        win.transient(self)

        header = tk.Frame(win, bg="#2196F3", height=32)
        header.pack(fill=tk.X)
        header.pack_propagate(False)
        tk.Label(header, text=f"pip install {' '.join(packages)}",
                font=("Consolas", 9), bg="#2196F3", fg="white").pack(pady=6)

        text = tk.Text(win, wrap=tk.WORD, font=("Consolas", 9),
                      bg="#1e1e1e", fg="#d4d4d4")
        scroll = tk.Scrollbar(win, command=text.yview)
        text.configure(yscrollcommand=scroll.set)
        text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=5, pady=5)
        scroll.pack(side=tk.RIGHT, fill=tk.Y, pady=5)

        def run():
            text.insert(tk.END, f"$ pip install {' '.join(packages)}\n\n")
            proc = subprocess.Popen(
                [sys.executable, "-m", "pip", "install"] + packages,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1
            )
            for line in proc.stdout:
                text.insert(tk.END, line)
                text.see(tk.END)
                win.update()
            proc.wait()
            if proc.returncode == 0:
                text.insert(tk.END, "\n✅ SUCCESS! Dependencies installed.\n")
                text.insert(tk.END, "Dependencies installed. Refreshing view...\n")
                # Refresh the current category after successful install
                current = self.category_var.get()
                self.after(0, lambda: self._refresh_category(current))
            else:
                text.insert(tk.END, f"\n❌ FAILED (code {proc.returncode})\n")

        threading.Thread(target=run, daemon=True).start()

    # ────────────────────────────────────────────────────────────
    # UI · 3 TABS · UNIFIED LOCAL + REMOTE
    # ────────────────────────────────────────────────────────────
    def _build_ui(self):
        # Header
        header = tk.Frame(self, bg="#2c3e50", height=40)
        header.pack(fill=tk.X)
        header.pack_propagate(False)
        tk.Label(header, text="🔌", font=("Arial", 16),
                bg="#2c3e50", fg="white").pack(side=tk.LEFT, padx=10)
        tk.Label(header, text="PLUGIN MANAGER v2.0", font=("Arial", 12, "bold"),
                bg="#2c3e50", fg="white").pack(side=tk.LEFT, padx=5)

        # Tabs
        tab_frame = tk.Frame(self, bg="#34495e", height=45)
        tab_frame.pack(fill=tk.X)
        tab_frame.pack_propagate(False)
        tab_frame.columnconfigure(0, weight=1)
        tab_frame.columnconfigure(1, weight=1)
        tab_frame.columnconfigure(2, weight=1)

        self.category_var = tk.StringVar(value="add-on")

        self.btn_addons = tk.Button(tab_frame, text="🎨 ADD-ONS",
                                   font=("Arial", 11, "bold"),
                                   bg="#2c3e50", fg="white",
                                   relief=tk.FLAT,
                                   command=lambda: self._switch_category("add-on"))
        self.btn_addons.grid(row=0, column=0, sticky="nsew", padx=1, pady=2)

        self.btn_software = tk.Button(tab_frame, text="📦 SOFTWARE",
                                     font=("Arial", 11, "bold"),
                                     bg="#34495e", fg="#bdc3c7",
                                     relief=tk.FLAT,
                                     command=lambda: self._switch_category("software"))
        self.btn_software.grid(row=0, column=1, sticky="nsew", padx=1, pady=2)

        self.btn_hardware = tk.Button(tab_frame, text="🔌 HARDWARE",
                                     font=("Arial", 11, "bold"),
                                     bg="#34495e", fg="#bdc3c7",
                                     relief=tk.FLAT,
                                     command=lambda: self._switch_category("hardware"))
        self.btn_hardware.grid(row=0, column=2, sticky="nsew", padx=1, pady=2)

        # Content area
        self.content_frame = tk.Frame(self, bg="white")
        self.content_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # Frames for each category
        self.frames = {
            "add-on": tk.Frame(self.content_frame, bg="white"),
            "software": tk.Frame(self.content_frame, bg="white"),
            "hardware": tk.Frame(self.content_frame, bg="white")
        }

        # Show default category
        self._switch_category("add-on")

        # Footer
        footer = tk.Frame(self, bg="#ecf0f1", height=55)
        footer.pack(fill=tk.X, side=tk.BOTTOM)
        footer.pack_propagate(False)
        self.status_var = tk.StringVar(value="⚡ Ready")
        status = tk.Label(footer, textvariable=self.status_var,
                         font=("Arial", 9), bg="#ecf0f1", fg="#7f8c8d")
        status.pack(side=tk.LEFT, padx=15)
        self.action_btn = tk.Button(footer, text="✅ APPLY CHANGES",
                                   font=("Arial", 11, "bold"),
                                   bg="#27ae60", fg="white",
                                   padx=25, pady=8,
                                   command=self._apply)
        self.action_btn.pack(side=tk.RIGHT, padx=15, pady=8)

    def _switch_category(self, category):
        self.category_var.set(category)
        # Update button colors
        self.btn_addons.config(bg="#2c3e50" if category == "add-on" else "#34495e",
                              fg="white" if category == "add-on" else "#bdc3c7")
        self.btn_software.config(bg="#2c3e50" if category == "software" else "#34495e",
                                fg="white" if category == "software" else "#bdc3c7")
        self.btn_hardware.config(bg="#2c3e50" if category == "hardware" else "#34495e",
                                fg="white" if category == "hardware" else "#bdc3c7")

        for cat, frame in self.frames.items():
            if cat == category:
                frame.pack(fill=tk.BOTH, expand=True)
                self._refresh_category(cat)
            else:
                frame.pack_forget()

    def _refresh_category(self, category):
        """Rebuild the view for a specific category (local + remote)."""
        frame = self.frames[category]
        # Clear frame
        for widget in frame.winfo_children():
            widget.destroy()

        # Get merged list for this category
        merged = self._get_merged_plugins(category)
        if not merged:
            empty = tk.Frame(frame, bg="white")
            empty.pack(fill=tk.BOTH, expand=True)
            tk.Label(empty, text="✨ No plugins found",
                    font=("Arial", 11), bg="white", fg="#95a5a6").pack(expand=True)
            return

        # Create scrollable area (same as before)
        canvas = tk.Canvas(frame, bg="white", highlightthickness=0)
        scrollbar = ttk.Scrollbar(frame, orient="vertical", command=canvas.yview)
        scroll_frame = tk.Frame(canvas, bg="white")

        scroll_frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=scroll_frame, anchor="nw", width=canvas.winfo_width())

        def _on_canvas_configure(event):
            canvas.itemconfig(1, width=event.width)
        canvas.bind("<Configure>", _on_canvas_configure)
        canvas.configure(yscrollcommand=scrollbar.set)

        # Mouse wheel
        def _on_mousewheel(event):
            if event.delta:
                canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
            else:
                if event.num == 4:
                    canvas.yview_scroll(-1, "units")
                elif event.num == 5:
                    canvas.yview_scroll(1, "units")
        def _on_enter(event):
            canvas.bind_all("<MouseWheel>", _on_mousewheel)
            canvas.bind_all("<Button-4>", _on_mousewheel)
            canvas.bind_all("<Button-5>", _on_mousewheel)
        def _on_leave(event):
            canvas.unbind_all("<MouseWheel>")
            canvas.unbind_all("<Button-4>")
            canvas.unbind_all("<Button-5>")
        canvas.bind("<Enter>", _on_enter)
        canvas.bind("<Leave>", _on_leave)

        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # Create rows
        for plugin in merged:
            self._create_unified_row(scroll_frame, plugin)

    def _get_merged_plugins(self, category):
        """Combine local and remote plugins for a category."""
        local = {p['id']: p for p in self.local_plugins_by_category.get(category, []) if p['id'] != 'plugin_manager'}
        remote = {p['id']: p for p in self.remote_plugins_by_category.get(category, []) if p['id'] != 'plugin_manager'}

        merged = []
        # First add all local plugins (they appear first)
        for pid, info in local.items():
            merged.append({
                'id': pid,
                'local': info,
                'remote': remote.get(pid),
                'type': 'local'  # base type, may have remote too
            })
        # Then add remote-only plugins
        for pid, info in remote.items():
            if pid not in local:
                merged.append({
                    'id': pid,
                    'local': None,
                    'remote': info,
                    'type': 'remote'
                })
        # Sort: local first, then remote, both by name
        merged.sort(key=lambda x: (x['local'] is None, x.get('local', x.get('remote', {})).get('name', x['id'])))
        return merged

    def _create_unified_row(self, parent, plugin):
        """Create a row that may represent a local, remote, or both plugin."""
        local_info = plugin['local']
        remote_info = plugin['remote']
        pid = plugin['id']

        # Determine display name and icon
        if local_info:
            name = local_info.get('name', pid)
            icon = local_info.get('icon', '📦')
            local_version = local_info.get('version', '0.0.0')
            author = local_info.get('author', 'Unknown')
            description = local_info.get('description', '')
            requires = local_info.get('requires', [])
        else:
            name = remote_info.get('name', pid)
            icon = remote_info.get('icon', '📦')
            local_version = None
            author = remote_info.get('author', 'Unknown')
            description = remote_info.get('description', '')
            requires = remote_info.get('requires', [])

        remote_version = remote_info.get('version') if remote_info else None  # None if missing

        # Row container
        row = tk.Frame(parent, bg="white", relief=tk.GROOVE, borderwidth=1)
        row.pack(fill=tk.X, padx=3, pady=2)

        # Left side (main info)
        left = tk.Frame(row, bg="white")
        left.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=8, pady=6)

        # Title with version(s)
        if local_info and remote_version:
            title_text = f"{icon} {name}  v{local_version}  (remote v{remote_version})"
        elif local_info:
            title_text = f"{icon} {name}  v{local_version}"
        elif remote_version:
            title_text = f"{icon} {name}  v{remote_version}"
        else:
            title_text = f"{icon} {name}"

        tk.Label(left, text=title_text, font=("Arial", 10, "bold"),
                 bg="white", anchor="w").pack(anchor=tk.W)

        # Description
        if description:
            tk.Label(left, text=f"  {description}", font=("Arial", 8),
                     fg="#5e6c84", bg="white", anchor="w").pack(anchor=tk.W)

        # Author
        tk.Label(left, text=f"  by {author}", font=("Arial", 7),
                 fg="#7f8c8d", bg="white", anchor="w").pack(anchor=tk.W)

        # Dependencies (right side)
        if requires:
            deps_frame = tk.Frame(row, bg="white")
            deps_frame.pack(side=tk.RIGHT, padx=10)

            met, missing = self._check_deps(requires)
            if met:
                tk.Label(deps_frame, text="✓✓", font=("Arial", 9),
                        fg="#27ae60", bg="white").pack(side=tk.LEFT, padx=2)
                deps_text = ", ".join(requires[:2])
                if len(requires) > 2:
                    deps_text += f" +{len(requires)-2}"
                tk.Label(deps_frame, text=deps_text,
                        font=("Arial", 7), fg="#27ae60",
                        bg="white").pack(side=tk.LEFT)
            else:
                tk.Label(deps_frame, text="⚠️", font=("Arial", 9),
                        fg="#e67e22", bg="white").pack(side=tk.LEFT, padx=2)
                tk.Label(deps_frame, text=f"missing: {missing[0]}",
                        font=("Arial", 7), fg="#e67e22",
                        bg="white").pack(side=tk.LEFT)
                btn = tk.Button(deps_frame, text="INSTALL DEPS",
                               font=("Arial", 7, "bold"),
                               bg="#f39c12", fg="white",
                               padx=6, pady=0,
                               command=lambda pname=name, pkgs=missing: self._install_deps(pname, pkgs))
                btn.pack(side=tk.LEFT, padx=5)

        # Rightmost actions
        action_frame = tk.Frame(row, bg="white")
        action_frame.pack(side=tk.RIGHT, padx=10)

        if local_info:
            # Local plugin: add checkbox for enable/disable
            var = tk.BooleanVar(value=self.enabled_plugins.get(pid, False))
            var.trace('w', lambda *args: self._update_button_state())
            self.plugin_vars[pid] = var
            cb = tk.Checkbutton(action_frame, text="", variable=var,
                               bg="white")
            cb.pack(side=tk.LEFT, padx=2)

            # If remote version exists and is newer, show Update button
            if remote_version and self._is_newer(remote_version, local_version):
                update_btn = tk.Button(action_frame, text="UPDATE", font=("Arial", 8, "bold"),
                                       bg="#f39c12", fg="white", padx=8, pady=0,
                                       command=lambda: self._install_from_store(remote_info, update=True))
                update_btn.pack(side=tk.LEFT, padx=5)
            else:
                tk.Label(action_frame, text="✓ INSTALLED", font=("Arial", 8, "bold"),
                         fg="#27ae60", bg="white").pack(side=tk.LEFT, padx=5)
        else:
            # Remote only: show Install button
            if remote_info:
                install_btn = tk.Button(action_frame, text="INSTALL", font=("Arial", 8, "bold"),
                                        bg="#3498db", fg="white", padx=10, pady=2,
                                        command=lambda: self._install_from_store(remote_info))
                install_btn.pack(side=tk.LEFT, padx=5)

    def _is_newer(self, remote_version, local_version):
        """Compare two version strings (e.g., '1.2.3' > '1.2.0')."""
        # Strip any whitespace
        rv = remote_version.strip()
        lv = local_version.strip()
        # Simple tuple comparison for dotted versions
        try:
            r_parts = [int(x) for x in rv.split('.')]
            l_parts = [int(x) for x in lv.split('.')]
            # Pad with zeros to compare
            max_len = max(len(r_parts), len(l_parts))
            r_parts += [0] * (max_len - len(r_parts))
            l_parts += [0] * (max_len - len(l_parts))
            return r_parts > l_parts
        except:
            # Fallback to string compare
            return rv > lv

    # ────────────────────────────────────────────────────────────
    # INSTALL / UPDATE FROM STORE (with SHA‑256 verification)
    # ────────────────────────────────────────────────────────────
    def _install_from_store(self, info, update=False):
        """Download and install a plugin from the store. If update=True, overwrite existing."""
        pid = info['id']
        category = info.get('category', 'add-on')
        download_url = info.get('download_url', '')
        expected_sha256 = info.get('sha256')  # optional
        if not download_url:
            messagebox.showerror("Error", "No download URL for this plugin.")
            return

        folder_map = {
            'add-on': Path("plugins/add-ons"),
            'software': Path("plugins/software"),
            'hardware': Path("plugins/hardware")
        }
        target_folder = folder_map.get(category)
        if not target_folder:
            messagebox.showerror("Error", f"Unknown category: {category}")
            return
        target_folder.mkdir(parents=True, exist_ok=True)
        target_file = target_folder / f"{pid}.py"

        action = "Updating" if update else "Installing"
        progress = tk.Toplevel(self)
        progress.title(f"{action} {info.get('name', pid)}")
        progress.geometry("400x150")
        progress.transient(self)
        tk.Label(progress, text=f"{action} {info.get('name', pid)}...",
                 font=("Arial", 10)).pack(pady=10)
        status = tk.Label(progress, text="", font=("Arial", 8))
        status.pack()

        def download():
            try:
                status.config(text="Connecting...")
                with urllib.request.urlopen(download_url, timeout=15) as response:
                    total_size = int(response.headers.get('Content-Length', 0))
                    downloaded = 0
                    chunk_size = 8192
                    sha256 = hashlib.sha256()
                    with open(target_file, 'wb') as f:
                        while True:
                            chunk = response.read(chunk_size)
                            if not chunk:
                                break
                            f.write(chunk)
                            sha256.update(chunk)
                            downloaded += len(chunk)
                            if total_size:
                                percent = int(100 * downloaded / total_size)
                                status.config(text=f"Downloaded {percent}%")
                            else:
                                status.config(text=f"Downloaded {downloaded} bytes")
                            progress.update()

                # Verify SHA‑256 if provided
                if expected_sha256:
                    file_hash = sha256.hexdigest()
                    if file_hash.lower() != expected_sha256.lower():
                        # Hash mismatch – delete file and abort
                        target_file.unlink()
                        progress.destroy()
                        messagebox.showerror("Security Error",
                                             f"SHA‑256 hash mismatch!\nExpected: {expected_sha256}\nGot: {file_hash}\n\nInstallation aborted.")
                        return

                progress.destroy()
                # Refresh local plugins
                self.local_plugins_by_category = self._discover_all()
                # Refresh current category view
                current = self.category_var.get()
                self._refresh_category(current)
                messagebox.showinfo("Success", f"Plugin '{info.get('name', pid)}' {action.lower()}d.\nYou can now enable it.")
            except Exception as e:
                progress.destroy()
                messagebox.showerror("Installation Failed", f"Error downloading plugin:\n{e}")

        threading.Thread(target=download, daemon=True).start()

    # ────────────────────────────────────────────────────────────
    # SMART BUTTON & MENU REMOVAL (unchanged)
    # ────────────────────────────────────────────────────────────
    def _update_button_state(self):
        to_enable = 0
        to_disable = 0
        for pid, var in self.plugin_vars.items():
            was_enabled = self.enabled_plugins.get(pid, False)
            is_enabled = var.get()
            if is_enabled and not was_enabled:
                to_enable += 1
            elif not is_enabled and was_enabled:
                to_disable += 1
        if to_enable > 0 and to_disable > 0:
            self.action_btn.config(text=f"⚡ APPLY ({to_enable} ENABLE / {to_disable} DISABLE)", bg="#e67e22")
        elif to_enable > 0:
            self.action_btn.config(text=f"✅ ENABLE {to_enable}", bg="#27ae60")
        elif to_disable > 0:
            self.action_btn.config(text=f"🔥 DISABLE {to_disable}", bg="#e74c3c")
        else:
            self.action_btn.config(text="✅ APPLY CHANGES", bg="#27ae60")

    def _remove_from_menu(self, plugin_id: str, info: dict):
        category = info.get('category', '')
        name = info.get('name', plugin_id)
        print(f"🗑️ Removing: {name}")
        menus_to_check = []
        if hasattr(self.app, 'advanced_menu'):
            menus_to_check.append(('Advanced', self.app.advanced_menu))
        if category == 'hardware':
            for menu_name in ['xrf_menu', 'chemistry_menu', 'mineralogy_menu']:
                if hasattr(self.app, menu_name):
                    menus_to_check.append((menu_name, getattr(self.app, menu_name)))
        for menu_name, menu in menus_to_check:
            try:
                last = menu.index('end')
                for i in range(last, -1, -1):
                    try:
                        label = menu.entrycget(i, 'label')
                        if name in label or plugin_id in label:
                            menu.delete(i)
                            print(f"  ✓ Removed from {menu_name} menu")
                    except:
                        continue
            except:
                pass

    def _apply(self):
        changes = 0
        for pid, var in self.plugin_vars.items():
            was_enabled = self.enabled_plugins.get(pid, False)
            is_enabled = var.get()
            if is_enabled != was_enabled:
                changes += 1
                self.enabled_plugins[pid] = is_enabled
                info = None
                for cat in self.local_plugins_by_category.values():
                    for p in cat:
                        if p['id'] == pid:
                            info = p
                            break
                    if info:
                        break
                if info:
                    if is_enabled:
                        print(f"✅ Enabling: {info.get('name', pid)}")
                    else:
                        self._remove_from_menu(pid, info)
        self._save_enabled()
        if hasattr(self.app, '_load_plugins'):
            self.app._load_plugins()
        if changes > 0:
            self.status_var.set(f"✅ Applied {changes} changes")
            self.action_btn.config(text="✅ DONE", bg="#27ae60")
            self.after(1500, self.destroy)
        else:
            self.status_var.set("⚡ No changes")
            self.after(500, self.destroy)

    def _center_window(self):
        self.update_idletasks()
        x = (self.winfo_screenwidth() // 2) - (self.winfo_width() // 2)
        y = (self.winfo_screenheight() // 2) - (self.winfo_height() // 2)
        self.geometry(f"+{x}+{y}")

def setup_plugin(main_app):
    return PluginManager(main_app)
