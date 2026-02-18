"""
Update Checker for Scientific Toolkit
Updates Python source files directly
"""

import tkinter as tk
from tkinter import messagebox, ttk
import urllib.request
import urllib.error
import json
import hashlib
import tempfile
import os
import sys
import subprocess
import threading
import zipfile
import shutil
from pathlib import Path
import random

class UpdateChecker:
    """Check for and install application updates (Python source version)"""

    UPDATE_URLS = [
        {
            "name": "GitLab",
            "url": "https://gitlab.com/sefy76/scientific-toolkit/-/raw/main/app_version.json"
        },
        {
            "name": "GitHub",
            "url": "https://raw.githubusercontent.com/Sefy76-Curiosity/Basalt-Provenance-Triage-Toolkit/main/app_version.json"
        }
    ]

    # Files/folders to NEVER overwrite (user data)
    PROTECTED_PATHS = [
        'config/enabled_plugins.json',
        'config/user_settings.json',
        'plugins/',  # User-installed plugins
        '*.log',
        '*.backup'
    ]

    def __init__(self, app):
        self.app = app
        self.current_version = app.APP_INFO["version"]
        self.update_info = None
        self.update_window = None
        self.progress_bar = None
        self.status_text = None
        self.downloaded_zip = None

    def check_for_updates(self, silent=False):
        """Check for updates, show notification in status bar"""
        def check():
            try:
                for source in self.UPDATE_URLS:
                    info = self._fetch_version_info(source["url"])
                    if info:
                        self.update_info = info
                        remote_version = info["version"]

                        if self._is_newer(remote_version, self.current_version):
                            # Check if skipped
                            skipped = self.app.settings.get('skipped_updates', {})
                            if remote_version not in skipped:
                                self.app.after(0, lambda: self._show_status_notification(info))
                            return
                        else:
                            if not silent:
                                self.app.after(0, lambda: self.app.center.set_status(
                                    f"✅ Up to date (v{self.current_version})", "success"
                                ))
                            return

                if not silent:
                    self.app.after(0, lambda: self.app.center.show_warning(
                        "update", "Could not check for updates"
                    ))

            except Exception as e:
                if not silent:
                    self.app.after(0, lambda: self.app.center.show_error(
                        "update", str(e)[:50]
                    ))

        threading.Thread(target=check, daemon=True).start()

    def _fetch_version_info(self, url):
        """Fetch version info from URL"""
        try:
            full_url = url + "?nocache=" + str(random.random())
            with urllib.request.urlopen(full_url, timeout=5) as response:
                data = response.read().decode('utf-8')
                return json.loads(data)
        except:
            return None

    def _is_newer(self, remote, current):
        """Compare version strings"""
        try:
            r_parts = [int(x) for x in remote.split('.')]
            c_parts = [int(x) for x in current.split('.')]
            max_len = max(len(r_parts), len(c_parts))
            r_parts += [0] * (max_len - len(r_parts))
            c_parts += [0] * (max_len - len(c_parts))
            return r_parts > c_parts
        except:
            return remote > current

    def _show_status_notification(self, info):
        """Show update notification in status bar"""
        self.app.center.set_status(
            f"🔄 Update v{info['version']} available - Click for details",
            "info"
        )
        self.app.center.last_operation = {
            'type': 'update',
            'update_info': info,
            'callback': self._show_update_window
        }

    def _show_update_window(self):
        """Show update window"""
        if not self.update_info:
            return

        info = self.update_info
        win = tk.Toplevel(self.app.root)
        win.title(f"Update Available: v{info['version']}")
        win.geometry("600x550")
        win.transient(self.app.root)

        main = ttk.Frame(win, padding=15)
        main.pack(fill=tk.BOTH, expand=True)

        # Header
        tk.Label(main, text="🔄 Software Update Available",
                font=("Arial", 16, "bold"), fg="#27ae60").pack(pady=(0,10))

        # Version info
        info_frame = tk.Frame(main, bg="#f0f0f0", padx=10, pady=10)
        info_frame.pack(fill=tk.X, pady=10)

        tk.Label(info_frame, text=f"Current version: {self.current_version}",
                font=("Arial", 10), bg="#f0f0f0").pack(anchor=tk.W)
        tk.Label(info_frame, text=f"New version: {info['version']}",
                font=("Arial", 12, "bold"), bg="#f0f0f0", fg="#27ae60").pack(anchor=tk.W)

        if "release_date" in info:
            tk.Label(info_frame, text=f"Released: {info['release_date']}",
                    font=("Arial", 9), bg="#f0f0f0", fg="#666").pack(anchor=tk.W)

        # What's new
        ttk.Label(main, text="What's New:",
                 font=("Arial", 11, "bold")).pack(anchor=tk.W, pady=(10, 5))

        notes_frame = ttk.Frame(main)
        notes_frame.pack(fill=tk.BOTH, expand=True, pady=5)

        notes_text = tk.Text(notes_frame, wrap=tk.WORD, font=("Courier", 10),
                            bg="#f8f9fa", height=8)
        scrollbar = ttk.Scrollbar(notes_frame, command=notes_text.yview)
        notes_text.configure(yscrollcommand=scrollbar.set)

        notes_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        notes_text.insert("1.0", info.get("release_notes", "No release notes"))
        notes_text.config(state=tk.DISABLED)

        # Progress area
        progress_frame = ttk.LabelFrame(main, text="Download Progress", padding=10)
        progress_frame.pack(fill=tk.X, pady=10)

        self.progress_bar = ttk.Progressbar(progress_frame, mode='determinate', length=400)
        self.progress_bar.pack(fill=tk.X, pady=5)

        self.status_text = ttk.Label(progress_frame, text="Ready to download", font=("Arial", 9))
        self.status_text.pack()

        # Download button
        download_btn = ttk.Button(main, text="📥 Download Update",
                                  command=lambda: self._start_download(win, download_btn))
        download_btn.pack(pady=5)

        # Bottom buttons
        btn_frame = ttk.Frame(main)
        btn_frame.pack(fill=tk.X, pady=10)

        ttk.Button(btn_frame, text="Remind Later",
                  command=win.destroy).pack(side=tk.LEFT, padx=5)

        ttk.Button(btn_frame, text="Skip This Version",
                  command=lambda: self._skip_version(info['version'], win)).pack(side=tk.RIGHT, padx=5)

        self.update_window = win

    def _start_download(self, window, download_btn):
        """Download the update ZIP"""
        download_btn.config(state=tk.DISABLED)
        self.status_text.config(text="Connecting...")

        def download():
            try:
                url = self.update_info.get("download_url")
                if not url:
                    window.after(0, lambda: self.status_text.config(text="❌ No download URL"))
                    return

                # Download ZIP file
                with tempfile.NamedTemporaryFile(mode='wb', delete=False, suffix='.zip') as tmp:
                    with urllib.request.urlopen(url, timeout=30) as response:
                        total_size = int(response.headers.get('Content-Length', 0))
                        downloaded = 0
                        chunk_size = 8192

                        while True:
                            chunk = response.read(chunk_size)
                            if not chunk:
                                break
                            tmp.write(chunk)
                            downloaded += len(chunk)

                            if total_size:
                                percent = int(100 * downloaded / total_size)
                                window.after(0, lambda p=percent: self._update_progress(p))
                            tmp_path = tmp.name

                self.downloaded_zip = tmp_path
                window.after(0, lambda: self._download_complete(window))

            except Exception as e:
                window.after(0, lambda: self.status_text.config(text=f"❌ Failed: {str(e)[:50]}"))
                window.after(0, lambda: download_btn.config(state=tk.NORMAL))

        threading.Thread(target=download, daemon=True).start()

    def _update_progress(self, percent):
        """Update progress display"""
        if self.progress_bar:
            self.progress_bar['value'] = percent
        if self.status_text:
            self.status_text.config(text=f"Downloading... {percent}%")

    def _download_complete(self, window):
        """Handle download completion"""
        self.progress_bar['value'] = 100
        self.status_text.config(text="✅ Download complete!")

        # Show install options
        self._show_install_options(window)

    def _show_install_options(self, window):
        """Show install options after download"""
        # Clear download button
        for widget in window.winfo_children():
            if isinstance(widget, ttk.Button) and widget['text'] == "📥 Download Update":
                widget.destroy()

        # Install options
        options_frame = ttk.Frame(window)
        options_frame.pack(fill=tk.X, pady=10)

        tk.Label(options_frame, text="Update ready to install",
                font=("Arial", 12, "bold"), fg="#27ae60").pack(pady=5)

        tk.Label(options_frame,
                text="This will update all application files except:\n"
                     "• Your settings (config/)\n"
                     "• Your installed plugins (plugins/)\n"
                     "• User data files",
                font=("Arial", 9), justify=tk.CENTER).pack(pady=5)

        btn_frame = ttk.Frame(options_frame)
        btn_frame.pack(pady=10)

        ttk.Button(btn_frame, text="🚀 Install Now",
                  command=lambda: self._install_update(window)).pack(side=tk.LEFT, padx=5)

        ttk.Button(btn_frame, text="⏰ Later",
                  command=window.destroy).pack(side=tk.LEFT, padx=5)

    def _install_update(self, window):
        """Install the update by extracting ZIP"""
        self.status_text.config(text="Installing...")
        window.update()

        try:
            # Create temp directory for extraction
            extract_dir = tempfile.mkdtemp(prefix="scientific_toolkit_update_")

            # Extract ZIP
            with zipfile.ZipFile(self.downloaded_zip, 'r') as zip_ref:
                zip_ref.extractall(extract_dir)

            # Get the app root directory (where Scientific-Toolkit.py is)
            app_root = Path(__file__).parent.parent

            # Create backup of current version
            backup_dir = app_root.parent / f"backup_v{self.current_version}"
            if not backup_dir.exists():
                shutil.copytree(app_root, backup_dir,
                               ignore=shutil.ignore_patterns('*.log', '*.backup', 'plugins', 'config'))

            # Copy new files, preserving protected paths
            for item in Path(extract_dir).iterdir():
                if item.is_file():
                    dest = app_root / item.name
                    # Don't overwrite protected files
                    if not self._is_protected(str(dest.relative_to(app_root))):
                        shutil.copy2(item, dest)
                elif item.is_dir():
                    dest = app_root / item.name
                    if dest.exists():
                        # Merge directories
                        self._merge_directories(item, dest)
                    else:
                        # New directory, copy all
                        shutil.copytree(item, dest,
                                       ignore=shutil.ignore_patterns('*.log', '*.backup'))

            # Clean up
            shutil.rmtree(extract_dir)
            os.unlink(self.downloaded_zip)

            # Mark update as completed
            self.app.settings.set('update_completed', self.update_info['version'])

            # Ask to restart
            response = messagebox.askyesno(
                "Update Complete",
                "Update installed successfully!\n\nRestart now to use the new version?"
            )

            if response:
                self._restart_app(window)
            else:
                self.app.center.set_status(
                    f"✅ Updated to v{self.update_info['version']} - Restart to apply",
                    "success"
                )
                window.destroy()

        except Exception as e:
            messagebox.showerror("Installation Failed", str(e))
            import traceback
            traceback.print_exc()

    def _merge_directories(self, src, dst):
        """Merge source directory into destination"""
        for item in src.iterdir():
            dst_path = dst / item.name
            if item.is_file():
                if not self._is_protected(str(dst_path.relative_to(dst.parent))):
                    shutil.copy2(item, dst_path)
            elif item.is_dir():
                if dst_path.exists():
                    self._merge_directories(item, dst_path)
                else:
                    shutil.copytree(item, dst_path,
                                   ignore=shutil.ignore_patterns('*.log', '*.backup'))

    def _is_protected(self, path):
        """Check if a path should be protected from overwrite"""
        path_str = str(path).replace('\\', '/')
        for pattern in self.PROTECTED_PATHS:
            if pattern.endswith('/'):
                if path_str.startswith(pattern):
                    return True
            elif '*' in pattern:
                import fnmatch
                if fnmatch.fnmatch(path_str, pattern):
                    return True
            elif path_str == pattern:
                return True
        return False

    def _restart_app(self, window):
        """Restart the application"""
        window.destroy()

        # Save any unsaved work
        if self.app.data_hub.has_unsaved_changes():
            self.app.project_manager.save_project()

        # Restart
        python = sys.executable
        script = Path(__file__).parent.parent / "Scientific-Toolkit.py"
        subprocess.Popen([python, str(script)])
        self.app.root.quit()

    def _skip_version(self, version, window):
        """Skip this version"""
        skipped = self.app.settings.get('skipped_updates', {})
        skipped[version] = True
        self.app.settings.set('skipped_updates', skipped)
        window.destroy()
        self.app.center.set_status(f"Skipped v{version}", "info")
