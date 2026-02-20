"""
Mobile Sync Tab Plugin – v9.0 (PeerJS for Remote + Local Direct)
- Local mode: direct WebRTC with signaling server (unchanged, works)
- Remote mode: PeerJS cloud for NAT traversal (no config needed)
"""

PLUGIN_INFO = {
    "category": "software",
    "id": "mobile_sync_tab",
    "name": "Mobile Sync (PeerJS Remote + Local Direct)",
    "description": "Local: direct WebRTC. Remote: PeerJS cloud (no port forwarding)",
    "icon": "📡",
    "version": "9.0",
    "date": "2026-02-21",
    "requires": ["qrcode", "pillow", "aiortc", "websockets", "aiohttp"],
    "author": "Sefy Levy"
}

import tkinter as tk
from tkinter import ttk, messagebox
import threading
import json
import time
import csv
import io
import sys
import os
import uuid
import asyncio
import socket
import base64
import tempfile
import http.server
import socketserver
from http.server import SimpleHTTPRequestHandler
from datetime import datetime
from pathlib import Path
from queue import Queue, Empty
import logging
import websockets
import aiohttp
logging.getLogger('aiortc').setLevel(logging.WARNING)

# Optional dependencies
try:
    import qrcode
    from PIL import Image, ImageTk
    HAS_QR = True
except ImportError:
    HAS_QR = False

try:
    from aiortc import RTCPeerConnection, RTCSessionDescription, RTCDataChannel
    from aiortc import RTCConfiguration, RTCIceServer
    from aiortc.sdp import candidate_from_sdp
    HAS_AIORTC = True
except ImportError:
    HAS_AIORTC = False

try:
    from watchdog.observers import Observer
    from watchdog.events import FileSystemEventHandler
    HAS_WATCHDOG = True
except ImportError:
    HAS_WATCHDOG = False

C = {
    "bg": "#0a0c10",
    "surface": "#161b22",
    "surface_light": "#1f2633",
    "border": "#2d333b",
    "text": "#e6edf3",
    "text_muted": "#8b949e",
    "accent": "#238636",
    "accent_hover": "#2ea043",
    "danger": "#da3633",
    "warning": "#e3b341",
    "info": "#1f6feb",
    "log_bg": "#0a0c10",
    "log_fg": "#8b949e",
    "code_bg": "#1f2633",
}

# ============================================================================
# HTML LOADER
# ============================================================================
def _load_html(app) -> str:
    import sys
    main_mod = sys.modules.get("__main__")
    main_file = getattr(main_mod, "__file__", None)
    if main_file:
        html_path = Path(main_file).parent / "index.html"
    else:
        html_path = Path.cwd() / "index.html"
    if html_path.exists():
        return html_path.read_text(encoding="utf-8")
    return (
        "<!DOCTYPE html><html><body style='background:#0a0c10;color:#e6edf3;"
        "font-family:sans-serif;display:flex;align-items:center;justify-content:center;"
        "height:100vh;margin:0'>"
        "<div style='text-align:center'>"
        "<div style='font-size:48px'>⚠️</div>"
        "<h2>index.html not found</h2>"
        "<p style='color:#8b949e'>Place index.html next to the plugin file:<br>"
        f"<code>{html_path}</code></p>"
        "</div></body></html>"
    )

class SyncFileHandler(FileSystemEventHandler):
    def __init__(self, callback):
        self.callback = callback
    def on_created(self, event):
        if not event.is_directory:
            self.callback(event.src_path)

# ============================================================================
# LOCAL MODE: Signaling Server (unchanged from working version)
# ============================================================================
class LocalSignalingHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, plugin=None, **kwargs):
        self.plugin = plugin
        super().__init__(*args, **kwargs)

    def _send_cors_headers(self):
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.send_header('Access-Control-Max-Age', '3600')

    def do_OPTIONS(self):
        self.send_response(204)
        self._send_cors_headers()
        self.end_headers()

    def do_POST(self):
        content_length = int(self.headers.get('Content-Length', 0))
        post_data = self.rfile.read(content_length)

        if self.path.startswith('/offer/'):
            peer_id = self.path.split('/')[-1]
            try:
                offer = json.loads(post_data)
                if self.plugin:
                    answer = self.plugin.handle_local_offer(peer_id, offer)
                    self.send_response(200)
                    self._send_cors_headers()
                    self.send_header('Content-Type', 'application/json')
                    self.end_headers()
                    self.wfile.write(json.dumps(answer).encode())
                else:
                    self._json_error(500, "No plugin")
            except Exception as e:
                print(f"Local /offer error: {e}")
                self._json_error(500, str(e))
        else:
            self._json_error(404, "Not found")

    def do_GET(self):
        if self.path == '/favicon.ico':
            self.send_response(204)
            self._send_cors_headers()
            self.end_headers()
            return

        self.send_response(200)
        self._send_cors_headers()
        self.send_header('Content-Type', 'text/plain')
        self.end_headers()
        self.wfile.write(b'Local signaling server running')

    def _json_error(self, code, msg):
        self.send_response(code)
        self._send_cors_headers()
        self.send_header('Content-Type', 'application/json')
        self.end_headers()
        self.wfile.write(json.dumps({"error": msg}).encode())

    def log_message(self, format, *args):
        pass

# ============================================================================
# PEERJS REMOTE CONNECTION HANDLER (Fixed)
# ============================================================================
class PeerJSConnection:
    def __init__(self, plugin):
        self.plugin = plugin
        self.peer_id = None
        self.conn = None
        self.pc = None
        self.data_channel = None
        self.loop = None
        self.ws = None

    async def connect(self):
        """Connect to PeerJS cloud and wait for mobile connection"""
        self.peer_id = str(uuid.uuid4())[:8]
        self.plugin.peer_id = self.peer_id  # CRITICAL: set the plugin's peer_id
        self.plugin._log(f"🔵 PeerJS remote mode started with ID: {self.peer_id}", "info")

        # Generate QR code immediately with the peer ID
        self.plugin.app.root.after(0, self.plugin._update_qr)
        self.plugin._log("📲 QR code generated with peer ID", "ok")

        try:
            # First, register with PeerJS HTTP API to get a token
            import aiohttp
            import random

            # Generate a random key and token (mimicking PeerJS client)
            key = 'peerjs'
            token = str(random.randint(1000000000, 9999999999))

            async with aiohttp.ClientSession() as session:
                # Register with PeerJS server
                register_url = f"https://0.peerjs.com/{key}/id"
                self.plugin._log(f"📡 Registering with PeerJS...", "info")

                async with session.post(register_url, json={
                    'id': self.peer_id,
                    'token': token
                }) as resp:
                    if resp.status != 200:
                        self.plugin._log(f"❌ PeerJS registration failed: {resp.status}", "err")
                        return

                    # Now connect via WebSocket with proper query parameters
                    ws_url = f"wss://0.peerjs.com/peerjs?key={key}&id={self.peer_id}&token={token}"
                    self.plugin._log(f"🔌 Connecting to WebSocket...", "info")

                    import websockets
                    self.ws = await websockets.connect(ws_url)

                    # Send handshake
                    await self.ws.send(json.dumps({
                        'type': 'OPEN'
                    }))

                    self.plugin._log("✅ Connected to PeerJS cloud, waiting for mobile...", "ok")

                    # Listen for messages
                    async for message in self.ws:
                        data = json.loads(message)
                        msg_type = data.get('type', 'unknown')

                        # Don't log every OPEN message (too noisy)
                        if msg_type not in ['OPEN']:
                            self.plugin._log(f"📨 PeerJS message: {msg_type}", "info")

                        if msg_type == 'OPEN':
                            # This is just signaling channel open, not mobile connected
                            pass

                        elif msg_type == 'OFFER':
                            self.plugin._log("📤 Received WebRTC offer from mobile", "info")
                            await self._handle_offer(data['payload'])

                        elif msg_type == 'CANDIDATE':
                            self.plugin._log("🧊 Received ICE candidate from mobile", "info")
                            await self._handle_candidate(data['payload'])

                        elif msg_type == 'ANSWER':
                            self.plugin._log("📥 Received WebRTC answer from mobile", "info")
                            await self._handle_answer(data['payload'])

        except Exception as e:
            self.plugin._log(f"❌ PeerJS connection error: {e}", "err")
            import traceback
            traceback.print_exc()

    async def _create_peer_connection(self):
        """Create WebRTC peer connection for data channel"""
        config = RTCConfiguration(iceServers=[
            RTCIceServer(urls=["stun:stun.l.google.com:19302"]),
            RTCIceServer(
                urls=["turn:openrelay.metered.ca:80", "turn:openrelay.metered.ca:443?transport=tcp"],
                username="openrelayproject",
                credential="openrelayproject",
            ),
        ])

        self.pc = RTCPeerConnection(configuration=config)

        @self.pc.on("icecandidate")
        def on_ice_candidate(candidate):
            if candidate:
                # Send candidate to mobile via PeerJS
                asyncio.create_task(self._send_candidate(candidate))

        @self.pc.on("datachannel")
        def on_datachannel(channel):
            self.data_channel = channel
            self.plugin.data_channel = channel
            self.plugin._log("📥 Data channel received from mobile", "ok")

            @channel.on("message")
            def on_message(message):
                asyncio.create_task(self.plugin._handle_rpc(message))

            self.plugin.app.root.after(0, self.plugin._on_connection)

    async def _handle_offer(self, offer):
        """Handle WebRTC offer from mobile"""
        rd = RTCSessionDescription(sdp=offer['sdp'], type=offer['type'])
        await self.pc.setRemoteDescription(rd)

        answer = await self.pc.createAnswer()
        await self.pc.setLocalDescription(answer)

        # Wait for ICE gathering
        if self.pc.iceGatheringState != "complete":
            gather_done = asyncio.Event()
            @self.pc.on("icegatheringstatechange")
            def on_gather():
                if self.pc.iceGatheringState == "complete":
                    gather_done.set()
            try:
                await asyncio.wait_for(gather_done.wait(), timeout=5.0)
                self.plugin._log("✅ ICE gathering complete", "ok")
            except asyncio.TimeoutError:
                self.plugin._log("⚠️ ICE gathering timeout", "warn")

        # Send answer back via PeerJS
        await self.ws.send(json.dumps({
            'type': 'ANSWER',
            'payload': {
                'sdp': self.pc.localDescription.sdp,
                'type': self.pc.localDescription.type
            }
        }))
        self.plugin._log("📤 Sent answer to mobile", "ok")

    async def _handle_answer(self, answer):
        """Handle WebRTC answer from mobile"""
        rd = RTCSessionDescription(sdp=answer['sdp'], type=answer['type'])
        await self.pc.setRemoteDescription(rd)
        self.plugin._log("✅ Remote description set from answer", "ok")

    async def _handle_candidate(self, candidate):
        """Handle ICE candidate from mobile"""
        try:
            await self.pc.addIceCandidate(candidate)
        except Exception as e:
            self.plugin._log(f"⚠️ Error adding ICE candidate: {e}", "warn")

    async def _send_candidate(self, candidate):
        """Send ICE candidate to mobile via PeerJS"""
        if self.ws:
            try:
                await self.ws.send(json.dumps({
                    'type': 'CANDIDATE',
                    'payload': {
                        'candidate': candidate.candidate,
                        'sdpMid': candidate.sdpMid,
                        'sdpMLineIndex': candidate.sdpMLineIndex
                    }
                }))
            except Exception as e:
                self.plugin._log(f"⚠️ Error sending candidate: {e}", "warn")

class MobileSyncTabPlugin:

    def __init__(self, main_app):
        self.app = main_app
        self.pc = None
        self.data_channel = None
        self.loop = None
        self.thread = None
        self.running = False
        self.peer_id = None
        self.mode = "local"  # "local" or "remote"

        # Local mode components
        self.local_signaling_server = None
        self.local_signaling_thread = None
        self.http_server = None
        self.http_thread = None
        self.http_port = 8000
        self.local_signaling_port = 9000
        self.local_url = None
        self.temp_html_file = None

        # Remote mode components
        self.peerjs = None

        # File sync
        self.sync_dir = Path.home() / "ScientificToolkit" / "mobile_sync"
        self.json_dir = self.sync_dir / "json"
        self.image_dir = self.sync_dir / "images"
        for d in [self.sync_dir, self.json_dir, self.image_dir]:
            d.mkdir(parents=True, exist_ok=True)

        self.update_queue = Queue()
        self._active = True
        self.current_preview_image = None
        self.current_preview_text = None

        self.local_server_var = tk.BooleanVar(value=True)  # True = local, False = remote
        self.public_url_var = tk.StringVar(value="https://scientific-toolkit-1d0e0d.gitlab.io/")
        self.local_port_var = tk.IntVar(value=8000)
        self.auto_import_var = tk.BooleanVar(value=True)
        self.file_filter_var = tk.StringVar(value="all")

        self.parent = None
        self.conn_dot = None
        self.peer_id_lbl = None
        self.qr_label = None
        self.qr_image = None
        self.log_text = None
        self.start_stop_btn = None
        self.file_listbox = None
        self.preview_notebook = None
        self.preview_text = None
        self.preview_image_label = None
        self.preview_canvas = None
        self.toolkit_status_lbl = None
        self.observer = None

        self._check_dependencies()

    def _check_dependencies(self):
        missing = []
        if not HAS_QR: missing.append("qrcode + pillow")
        if not HAS_AIORTC: missing.append("aiortc")
        self.dependencies_met = len(missing) == 0
        self.missing_deps = missing

    def deactivate(self):
        self._active = False
        self._stop_webrtc()
        self._stop_http_server()
        self._stop_local_signaling()
        if self.observer:
            try:
                self.observer.stop()
                self.observer.join(timeout=1)
            except Exception:
                pass

    @property
    def _data_hub(self):
        return getattr(self.app, "data_hub", None)

    @property
    def _cls_engine(self):
        return getattr(self.app, "classification_engine", None)

    def _get_samples(self):
        dh = self._data_hub
        return dh.get_all() if dh else []

    def _get_sample_by_id(self, sample_id):
        for i, s in enumerate(self._get_samples()):
            if str(s.get("Sample_ID", "")) == str(sample_id):
                return i, s
        return None, None

    def _add_samples(self, rows: list):
        if hasattr(self.app, "import_data_from_plugin"):
            self.app.import_data_from_plugin(rows)
        elif self._data_hub:
            self._data_hub.add_samples(rows)

    def _columns(self):
        dh = self._data_hub
        return sorted(dh.columns) if dh else []

    # ============================================================================
    # UI Creation (unchanged from your working version)
    # ============================================================================
    def create_tab(self, parent):
        self.parent = parent
        root = tk.Frame(parent, bg=C["bg"])
        root.pack(fill=tk.BOTH, expand=True)
        main_panel = tk.Frame(root, bg=C["bg"])
        main_panel.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)
        left_panel = tk.Frame(main_panel, bg=C["surface"],
                              highlightbackground=C["border"], highlightthickness=1)
        left_panel.pack(side=tk.LEFT, fill=tk.BOTH, expand=False, padx=(0, 3))
        left_panel.config(width=400)
        left_panel.pack_propagate(False)
        right_panel = tk.Frame(main_panel, bg=C["surface"],
                               highlightbackground=C["border"], highlightthickness=1)
        right_panel.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(3, 0))
        self._build_left_panel(left_panel)
        self._build_right_panel(right_panel)
        if HAS_WATCHDOG:
            self._start_watchdog()
        self._process_queue()
        self._refresh_toolkit_status()

    def _build_left_panel(self, parent):
        header = tk.Frame(parent, bg=C["surface"], height=40)
        header.pack(fill=tk.X, padx=10, pady=(10, 5))
        tk.Label(header, text="📡 MOBILE SYNC",
                font=("Segoe UI", 12, "bold"), fg=C["accent"], bg=C["surface"]).pack(side=tk.LEFT)
        status_frame = tk.Frame(header, bg=C["surface"])
        status_frame.pack(side=tk.RIGHT)
        self.conn_dot = tk.Canvas(status_frame, width=12, height=12, bg=C["surface"], highlightthickness=0)
        self.conn_dot.create_oval(2, 2, 10, 10, fill=C["danger"], outline="")
        self.conn_dot.pack(side=tk.LEFT, padx=(0, 5))
        tk.Label(status_frame, text="Disconnected", font=("Segoe UI", 8),
                fg=C["text_muted"], bg=C["surface"]).pack(side=tk.LEFT)

        # ========== TOP SECTION ==========
        top_section = tk.Frame(parent, bg=C["surface"])
        top_section.pack(fill=tk.X, padx=10, pady=5)

        # Left column - Server Control
        left_col = tk.Frame(top_section, bg=C["surface"])
        left_col.pack(side=tk.LEFT, fill=tk.X, expand=True)

        tk.Label(left_col, text="⚙️ SERVER CONTROL", font=("Segoe UI", 8, "bold"),
                fg=C["accent"], bg=C["surface"]).pack(anchor=tk.W)

        # LAN/Remote radio
        radio_frame = tk.Frame(left_col, bg=C["surface"])
        radio_frame.pack(anchor=tk.W, pady=2)
        tk.Radiobutton(radio_frame, text="Local (LAN)", variable=self.local_server_var,
                      value=True, command=self._on_mode_change,
                      bg=C["surface"], fg=C["text"], selectcolor=C["surface_light"],
                      activebackground=C["surface"]).pack(side=tk.LEFT, padx=(0, 10))
        tk.Radiobutton(radio_frame, text="Remote (Cloud)", variable=self.local_server_var,
                      value=False, command=self._on_mode_change,
                      bg=C["surface"], fg=C["text"], selectcolor=C["surface_light"],
                      activebackground=C["surface"]).pack(side=tk.LEFT)

        # Port (local mode only)
        self.port_frame = tk.Frame(left_col, bg=C["surface"])
        self.port_frame.pack(anchor=tk.W, pady=2, fill=tk.X)
        tk.Label(self.port_frame, text="Port:", font=("Segoe UI", 8),
                fg=C["text_muted"], bg=C["surface"], width=4).pack(side=tk.LEFT)
        tk.Spinbox(self.port_frame, from_=1024, to=65535, textvariable=self.local_port_var,
                  width=8, bg=C["surface_light"], fg=C["text"],
                  buttonbackground=C["border"], relief=tk.FLAT).pack(side=tk.LEFT)

        # Public URL (remote mode only)
        self.url_frame = tk.Frame(left_col, bg=C["surface"])
        tk.Label(self.url_frame, text="URL:", font=("Segoe UI", 8),
                fg=C["text_muted"], bg=C["surface"], width=4).pack(side=tk.LEFT)
        tk.Entry(self.url_frame, textvariable=self.public_url_var,
                bg=C["surface_light"], fg=C["text"],
                insertbackground=C["text"], relief=tk.FLAT).pack(side=tk.LEFT, fill=tk.X, expand=True)

        # START/STOP button
        self.start_stop_btn = tk.Button(left_col, text="▶ START", command=self._toggle_webrtc,
                                       bg=C["accent"], fg="white", font=("Segoe UI", 9, "bold"),
                                       relief=tk.FLAT, padx=15, pady=4, cursor="hand2")
        self.start_stop_btn.pack(fill=tk.X, pady=5)

        # Update visibility based on mode
        self._update_mode_ui()

        # Vertical separator
        separator = tk.Frame(top_section, bg=C["border"], width=1)
        separator.pack(side=tk.LEFT, fill=tk.Y, padx=10)

        # Right column - Toolkit Status
        right_col = tk.Frame(top_section, bg=C["surface"], width=140)
        right_col.pack(side=tk.RIGHT, fill=tk.BOTH, padx=(0, 0))
        right_col.pack_propagate(False)

        tk.Label(right_col, text="📊 TOOLKIT STATUS", font=("Segoe UI", 8, "bold"),
                fg=C["accent"], bg=C["surface"]).pack(anchor=tk.W)

        tk.Checkbutton(right_col, text="Auto-import", variable=self.auto_import_var,
                      bg=C["surface"], fg=C["text"], selectcolor=C["surface_light"],
                      activebackground=C["surface"]).pack(anchor=tk.W, pady=2)

        self.toolkit_status_lbl = tk.Label(right_col, text="Loading...",
                                          font=("Segoe UI", 8), fg=C["text"],
                                          bg=C["surface"], justify=tk.LEFT)
        self.toolkit_status_lbl.pack(anchor=tk.W, pady=2)

        tk.Button(right_col, text="🔄 REFRESH", command=self._refresh_toolkit_status,
                 bg=C["surface_light"], fg=C["text"], font=("Segoe UI", 8),
                 relief=tk.FLAT, padx=8, pady=2, cursor="hand2").pack(anchor=tk.W, pady=5)

        # ========== QR CODE SECTION ==========
        self._create_section(parent, "📲 QR CODE")
        qr_section = tk.Frame(parent, bg=C["surface"])
        qr_section.pack(fill=tk.X, padx=10, pady=5)

        id_frame = tk.Frame(qr_section, bg=C["surface"])
        id_frame.pack(fill=tk.X, pady=2)
        tk.Label(id_frame, text="Peer ID:", font=("Segoe UI", 8, "bold"),
                fg=C["text_muted"], bg=C["surface"]).pack(side=tk.LEFT)
        self.peer_id_lbl = tk.Label(id_frame, text="—", font=("Segoe UI", 8, "bold"),
                                    fg=C["accent"], bg=C["surface"], cursor="hand2")
        self.peer_id_lbl.pack(side=tk.LEFT, padx=(5, 0))
        self.peer_id_lbl.bind("<Button-1>", lambda e: self._copy_text(self.peer_id))

        qr_container = tk.Frame(qr_section, bg=C["surface_light"],
                                highlightbackground=C["border"], highlightthickness=1)
        qr_container.pack(pady=10)
        self.qr_label = tk.Label(qr_container, text="Start server\nto generate QR code",
                                 font=("Segoe UI", 9), fg=C["text_muted"],
                                 bg=C["surface_light"], width=30, height=8)
        self.qr_label.pack(padx=10, pady=10)

        tk.Button(qr_section, text="📋 COPY URL", command=self._copy_current_url,
                 bg=C["surface_light"], fg=C["text"], font=("Segoe UI", 8),
                 relief=tk.FLAT, padx=10, pady=3, cursor="hand2").pack(pady=5)

        # ========== ACTIVITY LOG ==========
        self._create_section(parent, "📋 ACTIVITY LOG")
        log_section = tk.Frame(parent, bg=C["surface"])
        log_section.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)

        self.log_text = tk.Text(log_section, font=("Consolas", 8),
                                bg=C["log_bg"], fg=C["log_fg"],
                                insertbackground=C["log_fg"], wrap=tk.WORD,
                                relief=tk.FLAT, bd=0, height=4)
        scrollbar = tk.Scrollbar(log_section, orient=tk.VERTICAL, command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=scrollbar.set)
        self.log_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        for tag, color in [("ok", "#238636"), ("err", "#da3633"),
                          ("info", "#1f6feb"), ("warn", "#e3b341")]:
            self.log_text.tag_config(tag, foreground=color)

    def _build_right_panel(self, parent):
        # Same as your existing right panel
        top_frame = tk.Frame(parent, bg=C["surface"])
        top_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 3))
        bottom_frame = tk.Frame(parent, bg=C["surface"])
        bottom_frame.pack(fill=tk.BOTH, expand=True, pady=(3, 0))

        top_notebook = ttk.Notebook(top_frame)
        top_notebook.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        files_frame = tk.Frame(top_notebook, bg=C["surface"])
        top_notebook.add(files_frame, text="📁 Received Files")
        self._build_files_tab(files_frame)

        bottom_notebook = ttk.Notebook(bottom_frame)
        bottom_notebook.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        text_frame = tk.Frame(bottom_notebook, bg=C["code_bg"])
        bottom_notebook.add(text_frame, text="📄 Text/JSON")
        self.preview_text = tk.Text(text_frame, font=("Consolas", 9),
                                    bg=C["code_bg"], fg=C["text"],
                                    insertbackground=C["text"], wrap=tk.WORD,
                                    relief=tk.FLAT, bd=0)
        text_scroll = tk.Scrollbar(text_frame, orient=tk.VERTICAL, command=self.preview_text.yview)
        self.preview_text.configure(yscrollcommand=text_scroll.set)
        self.preview_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        text_scroll.pack(side=tk.RIGHT, fill=tk.Y)

        image_frame = tk.Frame(bottom_notebook, bg=C["surface"])
        bottom_notebook.add(image_frame, text="🖼️ Image")
        h_scroll = tk.Scrollbar(image_frame, orient=tk.HORIZONTAL)
        v_scroll = tk.Scrollbar(image_frame, orient=tk.VERTICAL)
        self.preview_canvas = tk.Canvas(image_frame, bg=C["surface"],
                                        xscrollcommand=h_scroll.set,
                                        yscrollcommand=v_scroll.set,
                                        highlightthickness=0)
        h_scroll.config(command=self.preview_canvas.xview)
        v_scroll.config(command=self.preview_canvas.yview)
        self.preview_canvas.grid(row=0, column=0, sticky="nsew")
        h_scroll.grid(row=1, column=0, sticky="ew")
        v_scroll.grid(row=0, column=1, sticky="ns")
        image_frame.grid_rowconfigure(0, weight=1)
        image_frame.grid_columnconfigure(0, weight=1)
        self.preview_image_label = tk.Label(self.preview_canvas, bg=C["surface"])
        self.preview_canvas.create_window(0, 0, window=self.preview_image_label, anchor="nw")

    def _build_files_tab(self, parent):
        # Same as your existing files tab
        filter_frame = tk.Frame(parent, bg=C["surface"])
        filter_frame.pack(fill=tk.X, padx=5, pady=5)
        tk.Label(filter_frame, text="Show:", font=("Segoe UI", 8),
                fg=C["text_muted"], bg=C["surface"]).pack(side=tk.LEFT, padx=(0, 5))
        for text, value in [("All", "all"), ("JSON", "json"), ("Images", "images")]:
            tk.Radiobutton(filter_frame, text=text, variable=self.file_filter_var,
                          value=value, command=self._refresh_file_list,
                          bg=C["surface"], fg=C["text"], selectcolor=C["surface_light"],
                          activebackground=C["surface"]).pack(side=tk.LEFT, padx=5)

        list_frame = tk.Frame(parent, bg=C["surface"])
        list_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        self.file_listbox = tk.Listbox(list_frame, font=("Consolas", 9),
                                       bg=C["surface_light"], fg=C["text"],
                                       selectbackground=C["accent"], selectforeground="white",
                                       relief=tk.FLAT, bd=0, selectmode=tk.EXTENDED)
        scrollbar = tk.Scrollbar(list_frame, orient=tk.VERTICAL, command=self.file_listbox.yview)
        self.file_listbox.configure(yscrollcommand=scrollbar.set)
        self.file_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.file_listbox.bind("<<ListboxSelect>>", self._on_file_select)

        btn_frame = tk.Frame(parent, bg=C["surface"])
        btn_frame.pack(fill=tk.X, padx=5, pady=5)
        for text, cmd, color in [
            ("⬇ Import", self._import_selected, C["accent"]),
            ("⬇ All", self._import_all, C["accent"]),
            ("🗑 Delete", self._delete_selected, C["danger"]),
            ("📂 Folder", self._open_folder, C["surface_light"]),
            ("🔄 Refresh", self._refresh_file_list, C["surface_light"])
        ]:
            tk.Button(btn_frame, text=text, command=cmd,
                     bg=color, fg="white" if color != C["surface_light"] else C["text"],
                     font=("Segoe UI", 8), relief=tk.FLAT,
                     padx=8, pady=4, cursor="hand2").pack(side=tk.LEFT, padx=2)

    def _create_section(self, parent, title):
        frame = tk.Frame(parent, bg=C["surface"])
        frame.pack(fill=tk.X, padx=10, pady=(10, 2))
        tk.Label(frame, text=title, font=("Segoe UI", 8, "bold"),
                fg=C["accent"], bg=C["surface"]).pack(anchor=tk.W)
        tk.Frame(parent, bg=C["border"], height=1).pack(fill=tk.X, padx=10)

    def _on_mode_change(self):
        """Handle switching between local and remote mode"""
        self._update_mode_ui()
        self._update_qr()

    def _update_mode_ui(self):
        """Show/hide UI elements based on mode"""
        if self.local_server_var.get():
            # Local mode
            self.port_frame.pack(anchor=tk.W, pady=2, fill=tk.X)
            self.url_frame.pack_forget()
        else:
            # Remote mode
            self.port_frame.pack_forget()
            self.url_frame.pack(anchor=tk.W, pady=2, fill=tk.X)

    def _toggle_webrtc(self):
        if self.running:
            self._stop_webrtc()
            self.start_stop_btn.config(text="▶ START", bg=C["accent"])
        else:
            self._start_webrtc()
            self.start_stop_btn.config(text="■ STOP", bg=C["danger"])

    # ============================================================================
    # LOCAL MODE (unchanged from working version)
    # ============================================================================
    def _start_local_signaling(self):
        try:
            handler = lambda *args, **kwargs: LocalSignalingHandler(*args, plugin=self, **kwargs)
            self.local_signaling_server = socketserver.TCPServer(("", self.local_signaling_port), handler)
            self.local_signaling_server.allow_reuse_address = True
            self.local_signaling_thread = threading.Thread(
                target=self.local_signaling_server.serve_forever, daemon=True)
            self.local_signaling_thread.start()
            self._log(f"Local signaling server started on port {self.local_signaling_port}", "ok")
        except Exception as e:
            self._log(f"Failed to start local signaling: {e}", "err")

    def _stop_local_signaling(self):
        if self.local_signaling_server:
            self.local_signaling_server.shutdown()
            self.local_signaling_server.server_close()
            self.local_signaling_server = None

    def handle_local_offer(self, peer_id, offer):
        """Handle incoming WebRTC offer from mobile (local mode)"""
        config = RTCConfiguration(iceServers=[
            RTCIceServer(urls=["stun:stun.l.google.com:19302"]),
            RTCIceServer(
                urls=["turn:openrelay.metered.ca:80", "turn:openrelay.metered.ca:443?transport=tcp"],
                username="openrelayproject",
                credential="openrelayproject",
            ),
        ])
        self.pc = RTCPeerConnection(configuration=config)

        @self.pc.on("datachannel")
        def on_datachannel(channel):
            self.data_channel = channel
            self._log("📥 Data channel received from mobile", "ok")
            @channel.on("message")
            def on_message(message):
                asyncio.run_coroutine_threadsafe(self._handle_rpc(message), self.loop)
            self.app.root.after(0, self._on_connection)

        rd = RTCSessionDescription(sdp=offer["sdp"], type=offer["type"])
        future = asyncio.run_coroutine_threadsafe(self._create_local_answer(rd), self.loop)
        answer = future.result(timeout=15)
        return {"type": answer.type, "sdp": answer.sdp}

    async def _create_local_answer(self, offer):
        """Create answer with vanilla ICE (local mode)"""
        await self.pc.setRemoteDescription(offer)
        answer = await self.pc.createAnswer()
        await self.pc.setLocalDescription(answer)

        if self.pc.iceGatheringState != "complete":
            gather_done = asyncio.Event()
            @self.pc.on("icegatheringstatechange")
            def on_gather():
                if self.pc.iceGatheringState == "complete":
                    gather_done.set()
            try:
                await asyncio.wait_for(gather_done.wait(), timeout=10.0)
            except asyncio.TimeoutError:
                self._log("ICE gathering timeout", "warn")

        return self.pc.localDescription

    # ============================================================================
    # REMOTE MODE (PeerJS)
    # ============================================================================
    async def _remote_task(self):
        """Remote mode: connect to PeerJS cloud"""
        self.peerjs = PeerJSConnection(self)
        await self.peerjs.connect()

    # ============================================================================
    # HTTP Server (serves HTML - same for both modes)
    # ============================================================================
    def _start_http_server(self):
        port = self.local_port_var.get()
        try:
            self.temp_html_file = tempfile.NamedTemporaryFile(
                mode='w', suffix='.html', delete=False, encoding='utf-8')
            self.temp_html_file.write(_load_html(self.app))
            self.temp_html_file.close()
            html_path = Path(self.temp_html_file.name)
            html_dir = str(html_path.parent)
            html_filename = html_path.name

            class Handler(SimpleHTTPRequestHandler):
                def __init__(self, *args, **kwargs):
                    super().__init__(*args, directory=html_dir, **kwargs)
                def do_GET(self):
                    if self.path == '/favicon.ico':
                        self.send_response(204)
                        self.end_headers()
                        return
                    if self.path in ('/', ''):
                        self.send_response(302)
                        self.send_header('Location', f'/{html_filename}')
                        self.end_headers()
                        return
                    super().do_GET()
                def log_message(self, format, *args):
                    pass

            self.http_server = socketserver.TCPServer(("", port), Handler)
            self.http_server.allow_reuse_address = True
            self.http_thread = threading.Thread(target=self.http_server.serve_forever, daemon=True)
            self.http_thread.start()
            ip = self._get_local_ip()
            self.local_url = f"http://{ip}:{port}"
            self._log(f"HTML server running at {self.local_url}", "ok")
            self._update_qr()
        except Exception as e:
            self._log(f"Failed to start HTTP server: {e}", "err")
            self.local_url = None

    def _stop_http_server(self):
        if self.http_server:
            self.http_server.shutdown()
            self.http_server.server_close()
            self.http_server = None
        if self.temp_html_file:
            try:
                os.unlink(self.temp_html_file.name)
            except Exception:
                pass

    # ============================================================================
    # WebRTC Core
    # ============================================================================
    def _start_webrtc(self):
        if not self.dependencies_met:
            messagebox.showerror("Missing", f"Install: {', '.join(self.missing_deps)}")
            return

        self._start_http_server()
        self.mode = "local" if self.local_server_var.get() else "remote"

        if self.mode == "local":
            self._start_local_signaling()
            task = self._local_task
            self._log("Starting LOCAL mode...", "info")
        else:
            task = self._remote_task
            self._log("Starting REMOTE mode (PeerJS)...", "info")

        self.running = True
        if hasattr(self, 'start_stop_btn'):
            self.start_stop_btn.config(text="■ STOP", bg=C["danger"])
        self.loop = asyncio.new_event_loop()
        self.thread = threading.Thread(target=self._run_async, args=(task,), daemon=True)
        self.thread.start()

    async def _local_task(self):
        """Local mode: just generate peer ID and wait"""
        self.peer_id = str(uuid.uuid4())[:8]
        self.app.root.after(0, self._on_peer_created)
        while self.running:
            await asyncio.sleep(1)

    def _run_async(self, coro_func):
        asyncio.set_event_loop(self.loop)
        self.loop.run_until_complete(coro_func())

    def _on_peer_created(self):
        self.peer_id_lbl.config(text=self.peer_id, fg=C["accent"])
        self._update_qr()
        self._set_connection_status("waiting")
        self._log(f"Peer ID: {self.peer_id} — Ready for connection", "ok")

    def _on_connection(self):
        self._set_connection_status("connected")
        self._log("✅ Mobile connected!", "ok")

    def _stop_webrtc(self):
        if self.pc and self.loop:
            asyncio.run_coroutine_threadsafe(self.pc.close(), self.loop)
        self.running = False
        self.pc = None
        self.data_channel = None
        self.peer_id = None
        self.peerjs = None
        self._stop_http_server()
        self._stop_local_signaling()
        self.peer_id_lbl.config(text="—", fg=C["text_muted"])
        self.qr_label.config(image="", text="Start server\nto generate QR code", width=30, height=8)
        self._set_connection_status("disconnected")
        self._log("Server stopped.", "warn")
        if hasattr(self, 'start_stop_btn'):
            self.start_stop_btn.config(text="▶ START", bg=C["accent"])

    def _set_connection_status(self, status):
        colors = {"disconnected": C["danger"], "waiting": C["warning"], "connected": C["accent"]}
        texts = {"disconnected": "Disconnected", "waiting": "Waiting for connection", "connected": "Connected"}
        if self.conn_dot:
            self.conn_dot.delete("all")
            self.conn_dot.create_oval(2, 2, 10, 10, fill=colors.get(status, C["danger"]), outline="")
        for widget in self.conn_dot.master.winfo_children():
            if isinstance(widget, tk.Label):
                widget.config(text=texts.get(status, "Disconnected"))

    def _update_qr(self):
        if not self.peer_id:
            return
        if self.local_server_var.get():
            # Local mode: simple URL with peer ID
            url = f"{self.local_url}#{self.peer_id}"
        else:
            # Remote mode: GitLab URL with peer ID (no IP, no offer)
            url = f"{self.public_url_var.get().rstrip('/')}#{self.peer_id}"
        self._generate_qr(url)

    def _generate_qr(self, url):
        if not HAS_QR:
            self.qr_label.config(text="QR module not installed\npip install qrcode[pil] pillow")
            return
        print(f"Generating QR for URL: {url}")
        try:
            import PIL.Image
            qr = qrcode.QRCode(box_size=8, border=4)
            qr.add_data(url)
            qr.make(fit=True)
            img = qr.make_image(fill_color=C["accent"], back_color=C["surface_light"])
            img = img.resize((125, 125), Image.Resampling.LANCZOS)
            self.qr_image = ImageTk.PhotoImage(img)
            self.qr_label.config(image=self.qr_image, text="", width=125, height=125)
            print("QR displayed successfully")
        except Exception as e:
            print(f"QR generation error: {e}")
            self.qr_label.config(text=f"QR failed: {str(e)[:40]}")

    # ============================================================================
    # RPC Handlers (unchanged)
    # ============================================================================
    async def _handle_rpc(self, data):
        try:
            req = json.loads(data)
            method = req.get("method")
            params = req.get("params", {})
            req_id = req.get("id")
        except Exception as e:
            self._log(f"Invalid RPC: {e}", "err")
            return
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(None, self._dispatch_rpc, method, params)
        if req_id is not None and self.data_channel and self.data_channel.readyState == "open":
            self.data_channel.send(json.dumps({"jsonrpc": "2.0", "id": req_id, "result": result}))

    def _dispatch_rpc(self, method, params):
        try:
            if method == 'list_samples':
                return self._rpc_list_samples(params.get('page', 0), params.get('size', 50), params.get('search', ''))
            elif method == 'get_sample':
                return self._rpc_get_sample(params.get('sample_id', ''))
            elif method == 'add_samples':
                return self._rpc_add_samples(params.get('samples', []))
            elif method == 'delete_sample':
                return self._rpc_delete_sample(params.get('sample_id', ''))
            elif method == 'apply_scheme_all':
                return self._rpc_apply_scheme_all(params.get('scheme_id', ''))
            elif method == 'list_schemes':
                return self._rpc_list_schemes()
            elif method == 'upload_image':
                return self._rpc_upload_image(params)
            elif method == 'get_status':
                return self._rpc_get_status()
            elif method.endswith('_post'):
                return self._handle_rest_post(params.get('path', ''), params.get('body', {}))
            elif method.endswith('_put'):
                return self._handle_rest_put(params.get('path', ''), params.get('body', {}))
            elif method.endswith('_delete'):
                return self._handle_rest_delete(params.get('path', ''))
            else:
                path = params.get('path', '')
                if path:
                    return self._handle_rest_get(path)
                return {"error": f"Unknown method: {method}"}
        except Exception as e:
            self._log(f"RPC error [{method}]: {e}", "err")
            return {"error": str(e)}

    def _handle_rest_get(self, path):
        if path == '/ping':
            return {"status": "ok", "server": "ScientificToolkit MobileSync v9.0"}
        elif path == '/api/status':
            return self._rpc_get_status()
        elif path.startswith('/api/samples/export/csv'):
            return self._rpc_export_csv()
        elif path.startswith('/api/samples/'):
            return self._rpc_get_sample(path.split('/')[-1])
        elif path == '/api/samples':
            return self._rpc_list_samples(0, 50, '')
        elif path == '/api/columns':
            return self._rpc_get_columns()
        elif path == '/api/classify/schemes':
            return self._rpc_list_schemes()
        elif path.startswith('/api/classify/schemes/'):
            return self._rpc_scheme_info(path.split('/')[-1])
        else:
            return {"error": f"Unknown path: {path}"}

    def _handle_rest_post(self, path, body):
        if path == '/api/samples':
            return self._rpc_add_samples(body if isinstance(body, list) else [body])
        elif path == '/api/classify/sample':
            scheme_id = body.pop('scheme_id', None)
            return self._rpc_classify_sample(body, scheme_id)
        elif path.startswith('/api/classify/apply/'):
            return self._rpc_apply_scheme_all(path.split('/')[-1])
        else:
            return {"error": f"Unknown POST path: {path}"}

    def _handle_rest_put(self, path, body):
        if path.startswith('/api/samples/'):
            return self._rpc_update_sample(path.split('/')[-1], body)
        return {"error": f"Unknown PUT path: {path}"}

    def _handle_rest_delete(self, path):
        if path.startswith('/api/samples/'):
            return self._rpc_delete_sample(path.split('/')[-1])
        return {"error": f"Unknown DELETE path: {path}"}

    # RPC implementations (unchanged)
    def _rpc_get_status(self):
        dh = self._data_hub
        ce = self._cls_engine
        return {
            "rows": len(dh.get_all()) if dh else 0,
            "columns": self._columns(),
            "engine": getattr(self.app, "current_engine_name", None),
            "classification_schemes": ([s["id"] for s in ce.get_available_schemes()] if ce else []),
            "timestamp": datetime.now().isoformat()
        }

    def _rpc_list_samples(self, page, size, search):
        samples = self._get_samples()
        if search:
            sl = search.lower()
            samples = [s for s in samples if any(sl in str(v).lower() for v in s.values())]
        total = len(samples)
        start = page * size
        return {
            "total": total, "page": page, "size": size,
            "pages": max(1, (total + size - 1) // size),
            "samples": samples[start:start + size]
        }

    def _rpc_get_sample(self, sample_id):
        _, s = self._get_sample_by_id(sample_id)
        return s if s is not None else {"error": "Not found"}

    def _rpc_add_samples(self, samples):
        if not samples:
            return {"error": "No samples provided"}
        rows = samples if isinstance(samples, list) else [samples]
        ts = datetime.now().isoformat()
        for r in rows:
            r.setdefault("_source", "mobile_p2p")
            r.setdefault("_synced", ts)
        fn = self.json_dir / f"p2p_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        with open(fn, "w") as f:
            json.dump(rows, f, indent=2)
        self.app.root.after(0, lambda: self._add_samples(rows))
        self.update_queue.put({"type": "new_file"})
        return {"status": "accepted", "count": len(rows), "ids": [r.get("Sample_ID") for r in rows]}

    def _rpc_update_sample(self, sample_id, updates):
        idx, existing = self._get_sample_by_id(sample_id)
        if existing is None:
            return {"error": "Not found"}
        updates["_updated_via"] = "mobile_p2p"
        updates["_updated_at"] = datetime.now().isoformat()
        dh = self._data_hub
        if dh:
            self.app.root.after(0, lambda: dh.update_row(idx, updates))
        return {"status": "updated", "Sample_ID": sample_id}

    def _rpc_delete_sample(self, sample_id):
        idx, existing = self._get_sample_by_id(sample_id)
        if existing is None:
            return {"error": "Not found"}
        dh = self._data_hub
        if dh:
            self.app.root.after(0, lambda: dh.delete_rows([idx]))
        return {"status": "deleted", "Sample_ID": sample_id}

    def _rpc_export_csv(self):
        samples = self._get_samples()
        if not samples:
            return {"error": "No samples"}
        cols = self._columns()
        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=cols, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(samples)
        return {"csv": output.getvalue(), "filename": f"samples_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"}

    def _rpc_get_columns(self):
        cols = self._columns()
        return {"columns": cols, "count": len(cols)}

    def _rpc_list_schemes(self):
        ce = self._cls_engine
        if not ce:
            return []
        try:
            return ce.get_available_schemes() or []
        except Exception:
            return []

    def _rpc_scheme_info(self, scheme_id):
        ce = self._cls_engine
        if not ce:
            return {"error": "Engine not loaded"}
        info = ce.get_scheme_info(scheme_id)
        return info if info else {"error": "Scheme not found"}

    def _rpc_classify_sample(self, sample, scheme_id):
        ce = self._cls_engine
        if not ce:
            return {"error": "Engine not loaded"}
        classification, confidence, color = ce.classify_sample(sample, scheme_id)
        return {"Sample_ID": sample.get("Sample_ID"), "scheme_id": scheme_id,
                "classification": classification, "confidence": confidence, "color": color}

    def _rpc_apply_scheme_all(self, scheme_id):
        ce = self._cls_engine
        dh = self._data_hub
        if not ce:
            return {"error": "Engine not loaded"}
        if not dh:
            return {"error": "DataHub not available"}
        samples = dh.get_all()
        if not samples:
            return {"error": "No samples loaded"}
        ce.classify_all_samples(samples, scheme_id)
        def _notify():
            dh._rebuild_columns()
            dh.mark_unsaved()
            dh._notify("samples_updated")
        self.app.root.after(0, _notify)
        return {"status": "classified", "scheme_id": scheme_id, "count": len(samples)}

    def _rpc_upload_image(self, params):
        filename = params.get("filename", "image.jpg")
        data_b64 = params.get("data")
        sample_id = params.get("sample_id", "unknown")
        if not data_b64:
            return {"error": "No image data"}
        try:
            img_data = base64.b64decode(data_b64)
            safe = "".join(c for c in sample_id if c.isalnum() or c in ("-", "_")).rstrip() or "unknown"
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            ext = Path(filename).suffix or ".jpg"
            new_filename = f"{safe}_{ts}{ext}"
            filepath = self.image_dir / new_filename
            with open(filepath, "wb") as f:
                f.write(img_data)
            meta = {"sample_id": sample_id, "filename": new_filename,
                    "timestamp": ts, "_source": "mobile_p2p"}
            with open(self.json_dir / f"{safe}_{ts}_meta.json", "w") as f:
                json.dump(meta, f, indent=2)
            self.update_queue.put({"type": "new_file"})
            return {"status": "accepted", "filename": new_filename}
        except Exception as e:
            return {"error": str(e)}

    # ============================================================================
    # File Management (unchanged)
    # ============================================================================
    def _refresh_file_list(self):
        if not self.file_listbox:
            return
        self.file_listbox.delete(0, tk.END)
        self.file_listbox.file_paths = []
        ft = self.file_filter_var.get()
        files = []
        if ft in ("all", "json"):
            files += sorted(self.json_dir.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
        if ft in ("all", "images"):
            for ext in ["*.jpg", "*.jpeg", "*.png", "*.gif", "*.bmp"]:
                files += sorted(self.image_dir.glob(ext), key=lambda p: p.stat().st_mtime, reverse=True)
        files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        for f in files:
            icon = "🖼️" if f.suffix.lower() in [".jpg", ".jpeg", ".png", ".gif", ".bmp"] else "📄"
            size = f.stat().st_size
            size_str = (f"{size}B" if size < 1024 else f"{size/1024:.1f}KB" if size < 1024*1024 else f"{size/1024/1024:.1f}MB")
            mtime = datetime.fromtimestamp(f.stat().st_mtime).strftime("%H:%M")
            self.file_listbox.insert(tk.END, f" {icon} {f.name:<40} {size_str:>8} {mtime}")
            self.file_listbox.file_paths.append(f)

    def _get_selected_paths(self):
        sel = self.file_listbox.curselection()
        paths = getattr(self.file_listbox, "file_paths", [])
        return [paths[i] for i in sel if i < len(paths)]

    def _on_file_select(self, event):
        sel = self._get_selected_paths()
        if not sel:
            return
        fp = sel[0]
        if fp.suffix.lower() in [".jpg", ".jpeg", ".png", ".gif", ".bmp"]:
            self._preview_image(fp)
        else:
            self._preview_text(fp)

    def _preview_text(self, fp):
        try:
            with open(fp, 'r', encoding='utf-8') as f:
                content = json.dumps(json.load(f), indent=2) if fp.suffix == '.json' else f.read()
            self.preview_text.delete(1.0, tk.END)
            self.preview_text.insert(1.0, content)
        except Exception as e:
            self.preview_text.delete(1.0, tk.END)
            self.preview_text.insert(1.0, f"Error loading preview: {e}")

    def _preview_image(self, fp):
        try:
            img = Image.open(fp)
            img.thumbnail((400, 400), Image.Resampling.LANCZOS)
            self.current_preview_image = ImageTk.PhotoImage(img)
            self.preview_image_label.config(image=self.current_preview_image)
            self.preview_canvas.configure(scrollregion=self.preview_canvas.bbox("all"))
        except Exception as e:
            self._log(f"Preview error: {e}", "err")

    def _import_selected(self):
        for fp in self._get_selected_paths():
            self._import_sample_file(fp)
        self._refresh_file_list()

    def _import_all(self):
        for fp in getattr(self.file_listbox, "file_paths", []):
            self._import_sample_file(fp)
        self._refresh_file_list()

    def _import_sample_file(self, fp):
        try:
            if fp.suffix.lower() == '.json':
                with open(fp, 'r') as f:
                    data = json.load(f)
                rows = data if isinstance(data, list) else [data]
                self._add_samples(rows)
                self._log(f"Imported {fp.name} ({len(rows)} rows)", "ok")
            elif fp.suffix.lower() in ['.jpg', '.jpeg', '.png', '.gif', '.bmp']:
                self._add_samples([{"Sample_ID": fp.stem, "Image_File": str(fp), "Image_Size": fp.stat().st_size}])
                self._log(f"Imported image ref: {fp.name}", "ok")
        except Exception as e:
            self._log(f"Import failed: {fp.name} - {e}", "err")

    def _delete_selected(self):
        paths = self._get_selected_paths()
        if not paths:
            return
        if messagebox.askyesno("Delete", f"Delete {len(paths)} file(s)?"):
            for fp in paths:
                try:
                    fp.unlink()
                    self._log(f"Deleted: {fp.name}", "warn")
                except Exception as e:
                    self._log(f"Delete error: {e}", "err")
            self._refresh_file_list()

    def _open_folder(self):
        path = str(self.sync_dir)
        if sys.platform == "win32":
            os.startfile(path)
        elif sys.platform == "darwin":
            import subprocess; subprocess.run(["open", path])
        else:
            import subprocess; subprocess.run(["xdg-open", path])

    def _start_watchdog(self):
        handler = SyncFileHandler(self._on_file_created)
        self.observer = Observer()
        self.observer.schedule(handler, str(self.sync_dir), recursive=True)
        self.observer.start()

    def _on_file_created(self, filepath):
        self.app.root.after(0, self._refresh_file_list)
        self._log(f"File received: {Path(filepath).name}", "ok")

    # ============================================================================
    # Utilities
    # ============================================================================
    def _process_queue(self):
        if not self._active:
            return
        try:
            while True:
                msg = self.update_queue.get_nowait()
                if msg.get("type") == "log":
                    self._log(msg.get("message", ""), msg.get("level", "info"))
                elif msg.get("type") == "new_file":
                    self._refresh_file_list()
                    self._refresh_toolkit_status()
        except Empty:
            pass
        finally:
            self.app.root.after(150, self._process_queue)

    def _log(self, message, level="info"):
        if not self.log_text:
            return
        icons = {"ok": "✅", "err": "❌", "info": "ℹ️", "warn": "⚠️"}
        ts = datetime.now().strftime("%H:%M:%S")
        self.log_text.insert(tk.END, f"[{ts}] {icons.get(level, '•')} {message}\n", level)
        self.log_text.see(tk.END)

    def _copy_text(self, text):
        if text and self.parent:
            self.parent.clipboard_clear()
            self.parent.clipboard_append(text)
            self._log("Copied to clipboard", "info")

    def _copy_current_url(self):
        if not self.peer_id:
            return
        if self.local_server_var.get():
            base = self.local_url
            url = f"{base}#{self.peer_id}"
        else:
            base = self.public_url_var.get().rstrip('/')
            url = f"{base}#{self.peer_id}"
        self._copy_text(url)

    def _get_local_ip(self):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
        except Exception:
            return "127.0.0.1"
        finally:
            s.close()

    def _refresh_toolkit_status(self):
        if not self.toolkit_status_lbl:
            return
        dh = self._data_hub
        ce = self._cls_engine
        rows = len(dh.get_all()) if dh else 0
        cols = len(self._columns())
        engine = getattr(self.app, "current_engine_name", "—")
        schemes = len(ce.schemes) if ce else 0
        self.toolkit_status_lbl.config(
            text=f"📊 Samples: {rows}\n📋 Columns: {cols}\n🔬 Engine: {engine}\n📐 Schemes: {schemes}"
        )

# ============================================================================
# Plugin Registration
# ============================================================================
def register_plugin(main_app):
    _ATTR = "_mobile_sync_tab_instance"
    existing = getattr(main_app, _ATTR, None)
    if existing is not None:
        try:
            existing._refresh_toolkit_status()
            print("🔄 Mobile Sync tab: refreshed on existing instance")
        except Exception as e:
            print(f"⚠️ Mobile Sync tab refresh failed: {e}")
        return None
    plugin = MobileSyncTabPlugin(main_app)
    if hasattr(main_app.center, "add_tab_plugin"):
        main_app.center.add_tab_plugin(
            plugin_id="mobile_sync_tab",
            plugin_name="Mobile Sync (WebRTC)",
            plugin_icon="📡",
            plugin_instance=plugin
        )
        setattr(main_app, _ATTR, plugin)
        print("✅ Mobile Sync v9.0 (PeerJS) registered")
    else:
        print("⚠️ CenterPanel does not have add_tab_plugin")
    return None
