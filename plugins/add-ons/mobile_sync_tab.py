"""
Mobile Sync Tab Plugin – Enhanced with remote plugin execution
Provides a full-featured tab for synchronizing samples with mobile devices via local network.
Features: QR code connection, real-time updates, file management, sample preview,
bidirectional classification query, and now remote plugin invocation.

Author: Sefy Levy
License: CC BY-NC-SA 4.0
Version: 3.0
"""

PLUGIN_INFO = {
    "category": "software",
    "id": "mobile_sync_tab",
    "name": "Mobile Sync (Tab)",
    "description": "Full-featured mobile synchronization tab with QR code, file manager, live updates, and remote plugin execution",
    "icon": "📱",
    "version": "3.0",
    "date": "2026-02-18",
    "requires": ["flask", "qrcode", "pillow"],
    "author": "Sefy Levy"
}

import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import threading
import json
import time
import socket
import sys
import os
import base64
import io
import uuid                 # <-- new import for task IDs
from datetime import datetime
from pathlib import Path
from queue import Queue, Empty

# Optional dependencies with graceful fallback
try:
    from flask import Flask, request, jsonify, send_file
    HAS_FLASK = True
except ImportError:
    HAS_FLASK = False

try:
    import qrcode
    from PIL import Image, ImageTk
    HAS_QR = True
except ImportError:
    HAS_QR = False

# For file watching
try:
    from watchdog.observers import Observer
    from watchdog.events import FileSystemEventHandler
    HAS_WATCHDOG = True
except ImportError:
    HAS_WATCHDOG = False


class SyncFileHandler(FileSystemEventHandler):
    """Watchdog handler to detect new files."""
    def __init__(self, callback):
        self.callback = callback

    def on_created(self, event):
        if not event.is_directory:
            self.callback(event.src_path)


class MobileSyncTabPlugin:
    """
    Full-featured mobile sync tab with server control, QR code, file manager,
    live updates, and now remote plugin execution (sync & async).
    """

    def __init__(self, main_app):
        self.app = main_app
        self.window = None
        self.flask_app = None
        self.server_thread = None
        self.running = False
        self.host = '0.0.0.0'
        self.port = 5000
        self.sync_dir = Path.home() / "ScientificToolkit" / "mobile_sync"
        self.sync_dir.mkdir(parents=True, exist_ok=True)

        # Create subdirectories for different file types
        self.json_dir = self.sync_dir / "json"
        self.image_dir = self.sync_dir / "images"
        self.json_dir.mkdir(exist_ok=True)
        self.image_dir.mkdir(exist_ok=True)

        # Data from main app
        self.samples = []
        self.numeric_columns = []

        # Queue for communication between Flask thread and UI
        self.update_queue = Queue()

        # UI elements
        self.parent = None
        self.status_var = None
        self.url_var = None
        self.qr_label = None
        self.file_listbox = None
        self.log_text = None
        self.auto_import_var = None
        self.port_var = None
        self.token_var = None

        # Preview area widgets
        self.preview_notebook = None
        self.preview_text = None
        self.preview_image_label = None
        self.current_preview_image = None  # To keep reference

        # Watchdog observer
        self.observer = None

        # Cached QR image
        self.qr_image = None

        # ---- NEW for remote plugin execution ----
        self.tasks = {}               # task_id -> task info
        self.tasks_lock = threading.Lock()   # protect tasks dict

        self._check_dependencies()

    def _check_dependencies(self):
        """Check required packages"""
        missing = []
        if not HAS_FLASK: missing.append("flask")
        if not HAS_QR: missing.append("qrcode + pillow")
        self.dependencies_met = len(missing) == 0
        self.missing_deps = missing

    # ============================================================================
    # DATA LOADING FROM MAIN APP
    # ============================================================================
    def _load_from_main_app(self):
        """Load data from main app samples"""
        if not hasattr(self.app, 'samples') or not self.app.samples:
            print("❌ No samples in main app")
            return False

        self.samples = self.app.samples
        print(f"📊 Mobile Sync: Loaded {len(self.samples)} samples from main app")

        # Detect numeric columns
        self.numeric_columns = []
        if self.samples and len(self.samples) > 0:
            first_sample = self.samples[0]
            for col in first_sample.keys():
                try:
                    val = first_sample[col]
                    if val and val != '':
                        float(val)
                        self.numeric_columns.append(col)
                except (ValueError, TypeError):
                    pass

        return True

    # ============================================================================
    # IMPORT TO MAIN APP
    # ============================================================================
    def _import_to_main_app(self, sample_data, source_file=None):
        """Import a sample to main app"""
        if not hasattr(self.app, 'import_data_from_plugin'):
            print("❌ Main app doesn't have import_data_from_plugin method")
            return False

        try:
            records = []

            if isinstance(sample_data, dict):
                sample_data.pop('_source', None)
                sample_data.pop('_synced', None)
                sample_data.pop('_image_data', None)  # Remove image data if present
                sample_data['_imported_via'] = 'mobile_sync'
                sample_data['_imported_at'] = datetime.now().isoformat()
                records.append(sample_data)
            elif isinstance(sample_data, list):
                for s in sample_data:
                    s.pop('_source', None)
                    s.pop('_synced', None)
                    s.pop('_image_data', None)
                    s['_imported_via'] = 'mobile_sync'
                    s['_imported_at'] = datetime.now().isoformat()
                records = sample_data
            else:
                return False

            self.app.import_data_from_plugin(records)

            if hasattr(self.app, 'refresh_table'):
                self.app.refresh_table()

            self._log(f"✅ Imported {len(records)} sample(s) to main app")
            return True

        except Exception as e:
            self._log(f"❌ Failed to import to main app: {e}")
            return False

    # ============================================================================
    # SAFE FLOAT CONVERSION
    # ============================================================================
    def _safe_float(self, value):
        """Safely convert to float"""
        if value is None or value == '':
            return None
        try:
            return float(value)
        except (ValueError, TypeError):
            return None

    # ============================================================================
    # SERVER METHODS
    # ============================================================================
    def create_tab(self, parent):
        """Create the full tab UI"""
        self.parent = parent

        # Load data from main app first
        self._load_from_main_app()

        # Main container with padding
        main = ttk.Frame(parent, padding=5)
        main.pack(fill=tk.BOTH, expand=True)

        # Left panel: Server control + QR + logs
        left_panel = ttk.Frame(main)
        left_panel.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=2)

        # Right panel: File manager + preview
        right_panel = ttk.Frame(main)
        right_panel.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=2)

        # ---------- Left panel ----------
        # Server control frame
        server_frame = ttk.LabelFrame(left_panel, text="Server Control", padding=5)
        server_frame.pack(fill=tk.X, pady=2)

        # Port and token row
        row1 = ttk.Frame(server_frame)
        row1.pack(fill=tk.X, pady=2)
        ttk.Label(row1, text="Port:").pack(side=tk.LEFT)
        self.port_var = tk.IntVar(value=self.port)
        port_spin = ttk.Spinbox(row1, from_=1024, to=65535, textvariable=self.port_var, width=6)
        port_spin.pack(side=tk.LEFT, padx=5)

        ttk.Label(row1, text="Token (optional):").pack(side=tk.LEFT, padx=(10,0))
        self.token_var = tk.StringVar(value="")
        token_entry = ttk.Entry(row1, textvariable=self.token_var, width=12, show="*")
        token_entry.pack(side=tk.LEFT, padx=5)

        # Auto-import checkbox
        self.auto_import_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(server_frame, text="Auto-import received samples",
                        variable=self.auto_import_var).pack(anchor=tk.W, pady=2)

        # Buttons
        btn_row = ttk.Frame(server_frame)
        btn_row.pack(pady=5)
        self.start_btn = ttk.Button(btn_row, text="▶ Start Server",
                                    command=self._start_server, width=12)
        self.start_btn.pack(side=tk.LEFT, padx=2)
        self.stop_btn = ttk.Button(btn_row, text="■ Stop Server",
                                   command=self._stop_server, width=12,
                                   state=tk.DISABLED)
        self.stop_btn.pack(side=tk.LEFT, padx=2)

        # Status display
        status_frame = ttk.LabelFrame(left_panel, text="Status", padding=5)
        status_frame.pack(fill=tk.X, pady=2)

        self.status_var = tk.StringVar(value="Server not running")
        ttk.Label(status_frame, textvariable=self.status_var,
                  foreground="gray").pack(anchor=tk.W)

        self.url_var = tk.StringVar(value="")
        url_label = ttk.Label(status_frame, textvariable=self.url_var,
                              foreground="blue", cursor="hand2")
        url_label.pack(anchor=tk.W, pady=2)
        url_label.bind("<Button-1>", self._copy_url)

        # QR Code (if available)
        qr_frame = ttk.LabelFrame(left_panel, text="QR Code (scan with mobile)", padding=5)
        qr_frame.pack(fill=tk.BOTH, expand=True, pady=2)

        self.qr_label = ttk.Label(qr_frame, text="[QR code will appear here when server starts]",
                                   anchor=tk.CENTER, justify=tk.CENTER)
        self.qr_label.pack(fill=tk.BOTH, expand=True, pady=5)

        # Log area
        log_frame = ttk.LabelFrame(left_panel, text="Server Log", padding=5)
        log_frame.pack(fill=tk.BOTH, expand=True, pady=2)

        self.log_text = tk.Text(log_frame, height=8, font=("Consolas", 8),
                                bg='#1e1e1e', fg='#d4d4d4', wrap=tk.WORD)
        log_scroll = ttk.Scrollbar(log_frame, orient=tk.VERTICAL, command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=log_scroll.set)
        self.log_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        log_scroll.pack(side=tk.RIGHT, fill=tk.Y)

        # ---------- Right panel ----------
        # File manager
        files_frame = ttk.LabelFrame(right_panel, text="Received Files", padding=5)
        files_frame.pack(fill=tk.BOTH, expand=True, pady=2)

        listbox_frame = ttk.Frame(files_frame)
        listbox_frame.pack(fill=tk.BOTH, expand=True)

        self.file_listbox = tk.Listbox(listbox_frame, height=8,
                                       selectmode=tk.EXTENDED)
        file_scroll = ttk.Scrollbar(listbox_frame, orient=tk.VERTICAL,
                                    command=self.file_listbox.yview)
        self.file_listbox.config(yscrollcommand=file_scroll.set)
        self.file_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        file_scroll.pack(side=tk.RIGHT, fill=tk.Y)

        self.file_listbox.bind('<<ListboxSelect>>', self._on_file_select)

        # Buttons for file actions
        file_btn_row = ttk.Frame(files_frame)
        file_btn_row.pack(fill=tk.X, pady=2)
        ttk.Button(file_btn_row, text="Import Selected",
                   command=self._import_selected).pack(side=tk.LEFT, padx=1)
        ttk.Button(file_btn_row, text="Import All",
                   command=self._import_all).pack(side=tk.LEFT, padx=1)
        ttk.Button(file_btn_row, text="Delete Selected",
                   command=self._delete_selected).pack(side=tk.LEFT, padx=1)
        ttk.Button(file_btn_row, text="Open Folder",
                   command=self._open_folder).pack(side=tk.LEFT, padx=1)
        ttk.Button(file_btn_row, text="Refresh",
                   command=self._refresh_file_list).pack(side=tk.LEFT, padx=1)

        # File type filter
        filter_frame = ttk.Frame(files_frame)
        filter_frame.pack(fill=tk.X, pady=2)
        ttk.Label(filter_frame, text="Show:").pack(side=tk.LEFT)
        self.file_filter_var = tk.StringVar(value="all")
        ttk.Radiobutton(filter_frame, text="All", variable=self.file_filter_var,
                       value="all", command=self._refresh_file_list).pack(side=tk.LEFT, padx=2)
        ttk.Radiobutton(filter_frame, text="JSON", variable=self.file_filter_var,
                       value="json", command=self._refresh_file_list).pack(side=tk.LEFT, padx=2)
        ttk.Radiobutton(filter_frame, text="Images", variable=self.file_filter_var,
                       value="images", command=self._refresh_file_list).pack(side=tk.LEFT, padx=2)

        # Preview area with notebook for tabs (text/image)
        preview_frame = ttk.LabelFrame(right_panel, text="Preview", padding=5)
        preview_frame.pack(fill=tk.BOTH, expand=True, pady=2)

        self.preview_notebook = ttk.Notebook(preview_frame)
        self.preview_notebook.pack(fill=tk.BOTH, expand=True)

        # Text preview tab
        text_tab = ttk.Frame(self.preview_notebook)
        self.preview_notebook.add(text_tab, text="Text/JSON")

        self.preview_text = tk.Text(text_tab, font=("Consolas", 9), wrap=tk.WORD)
        text_scroll = ttk.Scrollbar(text_tab, orient=tk.VERTICAL, command=self.preview_text.yview)
        self.preview_text.config(yscrollcommand=text_scroll.set)
        self.preview_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        text_scroll.pack(side=tk.RIGHT, fill=tk.Y)

        # Image preview tab
        image_tab = ttk.Frame(self.preview_notebook)
        self.preview_notebook.add(image_tab, text="Image")

        # Canvas with scrollbars for image
        canvas_frame = ttk.Frame(image_tab)
        canvas_frame.pack(fill=tk.BOTH, expand=True)

        h_scroll = ttk.Scrollbar(canvas_frame, orient=tk.HORIZONTAL)
        v_scroll = ttk.Scrollbar(canvas_frame, orient=tk.VERTICAL)
        self.preview_canvas = tk.Canvas(canvas_frame, bg='#2d2d2d',
                                       xscrollcommand=h_scroll.set,
                                       yscrollcommand=v_scroll.set)
        h_scroll.config(command=self.preview_canvas.xview)
        v_scroll.config(command=self.preview_canvas.yview)

        self.preview_canvas.grid(row=0, column=0, sticky="nsew")
        h_scroll.grid(row=1, column=0, sticky="ew")
        v_scroll.grid(row=0, column=1, sticky="ns")

        canvas_frame.grid_rowconfigure(0, weight=1)
        canvas_frame.grid_columnconfigure(0, weight=1)

        self.preview_image_label = ttk.Label(self.preview_canvas)
        self.preview_canvas.create_window(0, 0, window=self.preview_image_label, anchor='nw')

        # Initial file list refresh
        self._refresh_file_list()

        # Start watchdog if available
        if HAS_WATCHDOG:
            self._start_watchdog()

        # Start periodic queue processing
        self._process_queue()

    def _start_watchdog(self):
        """Start watchdog observer to watch sync directory."""
        event_handler = SyncFileHandler(self._on_file_created)
        self.observer = Observer()
        self.observer.schedule(event_handler, str(self.sync_dir), recursive=True)
        self.observer.start()

    def _on_file_created(self, filepath):
        """Callback when a new file is created."""
        self.app.root.after(0, self._refresh_file_list)
        self._log(f"New file received: {Path(filepath).name}")

    def _process_queue(self):
        """Process messages from Flask thread."""
        try:
            while True:
                msg = self.update_queue.get_nowait()
                if msg['type'] == 'log':
                    self._log(msg['message'])
                elif msg['type'] == 'new_file':
                    self._refresh_file_list()
        except Empty:
            pass
        finally:
            self.app.root.after(100, self._process_queue)

    def _log(self, message):
        """Add message to log text widget."""
        self.log_text.insert(tk.END, f"[{datetime.now().strftime('%H:%M:%S')}] {message}\n")
        self.log_text.see(tk.END)

    def _copy_url(self, event=None):
        """Copy server URL to clipboard."""
        url = self.url_var.get().replace("Server URL: ", "").replace("  (click to copy)", "")
        if url:
            self.parent.clipboard_clear()
            self.parent.clipboard_append(url)
            self.status_var.set("URL copied to clipboard!")

    def _start_server(self):
        """Start Flask server in background thread."""
        if not HAS_FLASK:
            messagebox.showerror("Error", "Flask is not installed.")
            return

        if not self.dependencies_met:
            messagebox.showerror("Missing Dependencies",
                               f"Please install: {', '.join(self.missing_deps)}")
            return

        self.port = self.port_var.get()
        self.token = self.token_var.get().strip() or None

        self.flask_app = Flask(__name__)
        self._register_routes()

        def run_server():
            try:
                self.flask_app.run(host=self.host, port=self.port, threaded=True)
            except Exception as e:
                self.update_queue.put({'type': 'log', 'message': f"Server error: {e}"})
                self.app.root.after(0, self._server_stopped)

        self.server_thread = threading.Thread(target=run_server, daemon=True)
        self.server_thread.start()
        self.running = True

        # Update UI
        self.start_btn.config(state=tk.DISABLED)
        self.stop_btn.config(state=tk.NORMAL)
        local_ip = self._get_local_ip()
        url = f"http://{local_ip}:{self.port}"
        if self.token:
            url += f"?token={self.token}"
        self.url_var.set(f"Server URL: {url}  (click to copy)")
        self.status_var.set("Server running. Waiting for connections...")
        self._log(f"Server started at {url}")

        # Generate QR code
        self._generate_qr(url)

    def _generate_qr(self, url):
        """Generate QR code image and display in label."""
        if not HAS_QR:
            self.qr_label.config(text="Install 'qrcode' and 'pillow' to see QR code.")
            return

        try:
            qr = qrcode.QRCode(box_size=5, border=2)
            qr.add_data(url)
            qr.make(fit=True)
            img = qr.make_image(fill_color="black", back_color="white")
            img = img.resize((150, 150), Image.Resampling.LANCZOS)
            self.qr_image = ImageTk.PhotoImage(img)
            self.qr_label.config(image=self.qr_image, text="")
        except Exception as e:
            self.qr_label.config(text=f"QR generation failed: {e}")

    def _stop_server(self):
        """Stop the Flask server."""
        if not self.running:
            return
        try:
            import requests
            local_ip = self._get_local_ip()
            url = f"http://{local_ip}:{self.port}/shutdown"
            requests.post(url, timeout=1)
        except:
            pass
        self.running = False
        self._server_stopped()

    def _server_stopped(self):
        """Update UI after server stops."""
        self.start_btn.config(state=tk.NORMAL)
        self.stop_btn.config(state=tk.DISABLED)
        self.status_var.set("Server stopped.")
        self.url_var.set("")
        self.qr_label.config(image='', text="[QR code will appear here when server starts]")
        self._log("Server stopped.")

    # ---------- Helper for token authentication ----------
    def _authorize_request(self):
        """Check token in request args or headers."""
        if not self.token:
            return True  # no token required
        token = request.args.get('token') or request.headers.get('X-Auth-Token')
        return token == self.token

    # ---------- New Flask routes for remote plugin execution ----------
    def _register_routes(self):
        """Define Flask routes, including new plugin API endpoints."""

        # Existing routes (keep them)
        @self.flask_app.route('/ping', methods=['GET'])
        def ping():
            return jsonify({"status": "ok", "message": "Scientific Toolkit server running"})

        @self.flask_app.route('/shutdown', methods=['POST'])
        def shutdown():
            func = request.environ.get('werkzeug.server.shutdown')
            if func is None:
                return jsonify({"error": "Not running with Werkzeug server"}), 500
            func()
            return jsonify({"status": "shutting down"})

        @self.flask_app.route('/api/sample', methods=['POST'])
        def add_sample():
            """Receive a sample from mobile and save as JSON."""
            if not self._authorize_request():
                return jsonify({"error": "Unauthorized"}), 401

            data = request.get_json()
            if not data:
                return jsonify({"error": "No data"}), 400

            # Add sync metadata
            data['_source'] = 'mobile'
            data['_synced'] = datetime.now().isoformat()

            # Generate filename
            sample_id = data.get('Sample_ID', f"MOBILE_{int(time.time())}")
            safe_id = "".join(c for c in sample_id if c.isalnum() or c in ('-', '_')).rstrip()
            if not safe_id:
                safe_id = f"mobile_{int(time.time())}"
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"{safe_id}_{timestamp}.json"
            filepath = self.json_dir / filename

            with open(filepath, 'w') as f:
                json.dump(data, f, indent=2)

            self.update_queue.put({'type': 'log', 'message': f"Received JSON sample: {sample_id}"})
            self.update_queue.put({'type': 'new_file'})

            if self.auto_import_var.get():
                self.app.root.after(0, lambda: self._import_to_main_app(data, filepath))

            return jsonify({"status": "accepted", "sample_id": sample_id}), 201

        @self.flask_app.route('/api/image', methods=['POST'])
        def upload_image():
            """Receive an image from mobile and save it."""
            if not self._authorize_request():
                return jsonify({"error": "Unauthorized"}), 401

            # Check if image is in request files
            if 'image' not in request.files:
                return jsonify({"error": "No image file"}), 400

            file = request.files['image']
            if file.filename == '':
                return jsonify({"error": "Empty filename"}), 400

            # Get optional metadata
            sample_id = request.form.get('sample_id', f"IMG_{int(time.time())}")
            description = request.form.get('description', '')

            # Sanitize filename
            safe_id = "".join(c for c in sample_id if c.isalnum() or c in ('-', '_')).rstrip()
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

            # Preserve original extension
            ext = Path(file.filename).suffix
            filename = f"{safe_id}_{timestamp}{ext}"
            filepath = self.image_dir / filename

            # Save the image
            file.save(filepath)

            # Also save metadata as JSON companion file
            metadata = {
                'sample_id': sample_id,
                'description': description,
                'filename': filename,
                'original_filename': file.filename,
                'timestamp': timestamp,
                '_source': 'mobile',
                '_synced': datetime.now().isoformat(),
                '_image_file': str(filepath)
            }

            meta_path = self.json_dir / f"{safe_id}_{timestamp}_metadata.json"
            with open(meta_path, 'w') as f:
                json.dump(metadata, f, indent=2)

            self.update_queue.put({'type': 'log', 'message': f"Received image: {filename}"})
            self.update_queue.put({'type': 'new_file'})

            return jsonify({
                "status": "accepted",
                "sample_id": sample_id,
                "filename": filename,
                "url": f"/api/image/{filename}"
            }), 201

        @self.flask_app.route('/api/image/<filename>', methods=['GET'])
        def get_image(filename):
            """Serve an image file."""
            filepath = self.image_dir / filename
            if not filepath.exists():
                return jsonify({"error": "Image not found"}), 404
            return send_file(str(filepath), mimetype='image/jpeg')

        @self.flask_app.route('/api/classification/<sample_id>', methods=['GET'])
        def get_classification(sample_id):
            """Return classification for a previously synced sample."""
            if not self._authorize_request():
                return jsonify({"error": "Unauthorized"}), 401

            if not hasattr(self.app, 'samples'):
                return jsonify({"error": "Data not available"}), 503

            sample = None
            for s in self.app.samples:
                if s.get('Sample_ID') == sample_id:
                    sample = s
                    break

            if not sample:
                return jsonify({"error": "Sample not found"}), 404

            classification = sample.get('Final_Classification',
                                       sample.get('Auto_Classification', 'Unknown'))
            confidence = sample.get('Auto_Confidence', 'N/A')
            return jsonify({
                "Sample_ID": sample_id,
                "classification": classification,
                "confidence": confidence
            })

        # ---------- NEW ROUTES: Plugin discovery and execution ----------

        @self.flask_app.route('/api/plugins', methods=['GET'])
        def list_plugins():
            """Return a list of all registered plugins with their metadata."""
            if not self._authorize_request():
                return jsonify({"error": "Unauthorized"}), 401

            if not hasattr(self.app, 'plugins'):
                return jsonify({"error": "Plugin system not available"}), 503

            plugins_list = []
            for plugin_id, plugin in self.app.plugins.items():
                # Expect each plugin to be a dict with at least 'name' and optionally 'description', 'input_schema'
                info = {
                    'id': plugin_id,
                    'name': plugin.get('name', plugin_id),
                    'description': plugin.get('description', ''),
                    'input_schema': plugin.get('input_schema', {})  # can be any JSON-serializable structure
                }
                plugins_list.append(info)

            return jsonify(plugins_list)

        @self.flask_app.route('/api/plugins/<plugin_id>/run', methods=['POST'])
        def run_plugin_sync(plugin_id):
            """Execute a plugin synchronously and return the result."""
            if not self._authorize_request():
                return jsonify({"error": "Unauthorized"}), 401

            if not hasattr(self.app, 'plugins') or plugin_id not in self.app.plugins:
                return jsonify({"error": "Plugin not found"}), 404

            plugin = self.app.plugins[plugin_id]
            if not callable(plugin.get('run')):
                return jsonify({"error": "Plugin does not have a callable 'run' method"}), 500

            data = request.get_json() or {}
            try:
                result = plugin['run'](data)
                return jsonify({"status": "success", "result": result})
            except Exception as e:
                return jsonify({"error": str(e)}), 500

        @self.flask_app.route('/api/plugins/<plugin_id>/run_async', methods=['POST'])
        def run_plugin_async(plugin_id):
            """Start a plugin asynchronously and return a task ID."""
            if not self._authorize_request():
                return jsonify({"error": "Unauthorized"}), 401

            if not hasattr(self.app, 'plugins') or plugin_id not in self.app.plugins:
                return jsonify({"error": "Plugin not found"}), 404

            plugin = self.app.plugins[plugin_id]
            if not callable(plugin.get('run')):
                return jsonify({"error": "Plugin does not have a callable 'run' method"}), 500

            data = request.get_json() or {}
            task_id = str(uuid.uuid4())

            # Store initial task info
            with self.tasks_lock:
                self.tasks[task_id] = {
                    'status': 'pending',
                    'result': None,
                    'error': None,
                    'plugin_id': plugin_id
                }

            def worker():
                with self.tasks_lock:
                    self.tasks[task_id]['status'] = 'running'
                try:
                    result = plugin['run'](data)
                    with self.tasks_lock:
                        self.tasks[task_id]['result'] = result
                        self.tasks[task_id]['status'] = 'done'
                except Exception as e:
                    with self.tasks_lock:
                        self.tasks[task_id]['error'] = str(e)
                        self.tasks[task_id]['status'] = 'error'

            threading.Thread(target=worker, daemon=True).start()
            return jsonify({"task_id": task_id, "status": "accepted"}), 202

        @self.flask_app.route('/api/tasks/<task_id>', methods=['GET'])
        def task_status(task_id):
            """Return the status and result (if done) of an asynchronous task."""
            if not self._authorize_request():
                return jsonify({"error": "Unauthorized"}), 401

            with self.tasks_lock:
                task = self.tasks.get(task_id)
            if not task:
                return jsonify({"error": "Task not found"}), 404

            response = {
                "status": task['status'],
                "plugin_id": task.get('plugin_id')
            }
            if task['status'] == 'done':
                response["result"] = task['result']
            elif task['status'] == 'error':
                response["error"] = task['error']
            return jsonify(response)

    def _get_local_ip(self):
        """Get local IP address."""
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(('10.255.255.255', 1))
            ip = s.getsockname()[0]
        except Exception:
            ip = '127.0.0.1'
        finally:
            s.close()
        return ip

    # ============================================================================
    # FILE MANAGEMENT (unchanged)
    # ============================================================================
    def _refresh_file_list(self):
        """Update the listbox with received files based on filter."""
        self.file_listbox.delete(0, tk.END)

        filter_type = self.file_filter_var.get()
        files = []

        if filter_type == 'all' or filter_type == 'json':
            files.extend(sorted(self.json_dir.glob("*.json"),
                              key=lambda p: p.stat().st_mtime, reverse=True))

        if filter_type == 'all' or filter_type == 'images':
            for ext in ['*.jpg', '*.jpeg', '*.png', '*.gif', '*.bmp']:
                files.extend(sorted(self.image_dir.glob(ext),
                                  key=lambda p: p.stat().st_mtime, reverse=True))

        # Sort all files by modification time
        files.sort(key=lambda p: p.stat().st_mtime, reverse=True)

        for f in files:
            # Add type indicator
            if f.suffix.lower() in ['.jpg', '.jpeg', '.png', '.gif', '.bmp']:
                display = f"🖼️ {f.name}"
            else:
                display = f"📄 {f.name}"
            self.file_listbox.insert(tk.END, display)
            # Store actual path as hidden data
            self.file_listbox.file_paths = getattr(self.file_listbox, 'file_paths', []) + [f]

    def _get_selected_paths(self):
        """Get full paths of selected files."""
        selected = self.file_listbox.curselection()
        paths = getattr(self.file_listbox, 'file_paths', [])
        return [paths[i] for i in selected if i < len(paths)]

    def _on_file_select(self, event):
        """When a file is selected, show preview."""
        selected = self._get_selected_paths()
        if not selected:
            self.preview_text.delete(1.0, tk.END)
            self.preview_image_label.config(image='')
            self.current_preview_image = None
            return

        filepath = selected[0]

        # Check if it's an image
        if filepath.suffix.lower() in ['.jpg', '.jpeg', '.png', '.gif', '.bmp']:
            self._preview_image(filepath)
        else:
            self._preview_text(filepath)

    def _preview_text(self, filepath):
        """Show text/JSON preview."""
        self.preview_notebook.select(0)  # Switch to text tab

        try:
            with open(filepath, 'r') as f:
                if filepath.suffix.lower() == '.json':
                    # Pretty print JSON
                    data = json.load(f)
                    preview = json.dumps(data, indent=2)
                else:
                    # Just show text
                    preview = f.read()

            self.preview_text.delete(1.0, tk.END)
            self.preview_text.insert(1.0, preview)
        except Exception as e:
            self.preview_text.delete(1.0, tk.END)
            self.preview_text.insert(1.0, f"Error loading file: {e}")

    def _preview_image(self, filepath):
        """Show image preview."""
        self.preview_notebook.select(1)  # Switch to image tab

        try:
            # Load and resize image for display
            pil_image = Image.open(filepath)

            # Calculate display size (max 400x400)
            display_size = (400, 400)
            pil_image.thumbnail(display_size, Image.Resampling.LANCZOS)

            # Convert to PhotoImage
            self.current_preview_image = ImageTk.PhotoImage(pil_image)

            # Update canvas
            self.preview_image_label.config(image=self.current_preview_image)
            self.preview_canvas.configure(scrollregion=self.preview_canvas.bbox('all'))

        except Exception as e:
            self.preview_image_label.config(image='')
            self.current_preview_image = None
            self._log(f"Error previewing image: {e}")

    def _import_sample(self, filepath):
        """Import a single file into main app."""
        try:
            if filepath.suffix.lower() == '.json':
                with open(filepath, 'r') as f:
                    data = json.load(f)
                self._import_to_main_app(data, filepath)
            elif filepath.suffix.lower() in ['.jpg', '.jpeg', '.png', '.gif', '.bmp']:
                # For images, we need to create a sample record
                sample = {
                    'Sample_ID': filepath.stem,
                    'Image_File': str(filepath),
                    'Image_Size': filepath.stat().st_size,
                    '_imported_via': 'mobile_sync',
                    '_imported_at': datetime.now().isoformat()
                }
                self._import_to_main_app(sample, filepath)

            self._log(f"✅ Imported {filepath.name}")
        except Exception as e:
            self._log(f"❌ Failed to import {filepath.name}: {e}")

    def _import_selected(self):
        """Import selected files."""
        selected = self._get_selected_paths()
        if not selected:
            return

        for filepath in selected:
            self._import_sample(filepath)

        self._refresh_file_list()

    def _import_all(self):
        """Import all files."""
        paths = getattr(self.file_listbox, 'file_paths', [])
        for filepath in paths:
            self._import_sample(filepath)
        self._refresh_file_list()

    def _delete_selected(self):
        """Delete selected files."""
        selected = self._get_selected_paths()
        if not selected:
            return

        if not messagebox.askyesno("Confirm Delete", f"Delete {len(selected)} file(s)?"):
            return

        for filepath in selected:
            try:
                filepath.unlink()
                self._log(f"Deleted {filepath.name}")
            except Exception as e:
                self._log(f"Error deleting {filepath.name}: {e}")

        self._refresh_file_list()
        self.preview_text.delete(1.0, tk.END)
        self.preview_image_label.config(image='')
        self.current_preview_image = None

    def _open_folder(self):
        """Open sync folder in file explorer."""
        path = str(self.sync_dir)
        if sys.platform == 'win32':
            os.startfile(path)
        elif sys.platform == 'darwin':
            import subprocess
            subprocess.run(['open', path])
        else:
            import subprocess
            subprocess.run(['xdg-open', path])


# Plugin registration
def register_plugin(main_app):
    """Register this plugin as a tab."""
    plugin = MobileSyncTabPlugin(main_app)

    if hasattr(main_app.center, 'add_tab_plugin'):
        main_app.center.add_tab_plugin(
            plugin_id="mobile_sync_tab",
            plugin_name="Mobile Sync",
            plugin_icon="📱",
            plugin_instance=plugin
        )
        print("✅ Mobile Sync tab plugin registered successfully (v3.0 with remote plugin execution)")
    else:
        print("⚠️ CenterPanel does not have add_tab_plugin method")

    return None
