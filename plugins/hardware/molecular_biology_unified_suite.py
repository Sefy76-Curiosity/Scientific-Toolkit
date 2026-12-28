"""
MOLECULAR BIOLOGY & LAB AUTOMATION UNIFIED SUITE v1.5
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Drivers written from manufacturer documents (protocol source URLs sit above each driver):
  ASI MS-2000/Tiger · Prior ProScan III (stage, filter wheel, shutter) · Sutter MP-285/MPC-200 ·
  CoolLED pE-300/pE-400/pE-4000 · Hamilton STAR / Tecan EVO through PyLabRobot (async API) ·
  Opentrons (Python API simulation, robot HTTP API).
Written from maintained open-source drivers or the maker's manual (URLs above each driver):
  Masterflex L/S, Agilent VSpin, Brooks PreciseFlex (PyLabRobot) · Agrowtek (maker's Modbus manual) ·
  Märzhäuser TANGO, Sutter Lambda, Ludl (Micro-Manager device adapters).
Masterflex commands have no documented acknowledgement and are logged as "unconfirmed".
Nothing here has been tested on real hardware.
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""

# ============================================================================
# PLUGIN METADATA - HARDWARE MENU
# ============================================================================
PLUGIN_INFO = {
    "id": "molecular_biology_unified_suite",
    "name": "Molecular Biology & Lab",
    "field": "Molecular Biology & Clinical Diagnostics",
    "category": "hardware",
    "icon": "🧬",
    "version": "1.5.0",
    "author": "Lab Automation Team",
    "description": "Opentrons · Hamilton · Tecan · Masterflex · ASI · Andor · Nikon · 30+ devices",
    "requires": ["numpy", "pandas", "pyserial", "pyvisa", "opencv-python"],
    "optional": [
        "opentrons",
        "pylabrobot @ git+https://github.com/PyLabRobot/pylabrobot.git",
        "pymmcore-plus",
        "pymmcore-widgets",
        "useq-schema",
        "pylibftdi"
    ],
    "compact": True,
    "window_size": "1100x700"
}

# ============================================================================
# PREVENT DOUBLE REGISTRATION
# ============================================================================
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog
import numpy as np
import pandas as pd
from datetime import datetime
import time
import re
import json
import threading
import queue
import asyncio
import concurrent.futures
import struct
import subprocess
import sys
import os
from pathlib import Path
import platform
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple, Any, Callable, Union
import warnings
warnings.filterwarnings('ignore')

# ============================================================================
# CROSS-PLATFORM CHECK
# ============================================================================
IS_WINDOWS = platform.system() == 'Windows'
IS_LINUX = platform.system() == 'Linux'
IS_MAC = platform.system() == 'Darwin'

# ============================================================================
# DEPENDENCY CHECK - WITH REAL INSTALL BUTTONS
# ============================================================================
def check_dependencies():
    deps = {
        'numpy': False, 'pandas': False, 'pyserial': False, 'pyvisa': False, 'opencv': False,
        'opentrons': False, 'pylabrobot': False, 'pymmcore': False
    }

    try: import numpy; deps['numpy'] = True
    except: pass
    try: import pandas; deps['pandas'] = True
    except: pass
    try: import serial; deps['pyserial'] = True
    except: pass
    try: import pyvisa; deps['pyvisa'] = True
    except: pass
    try: import cv2; deps['opencv'] = True
    except: pass
    try: import opentrons; deps['opentrons'] = True
    except: pass
    try: import pylabrobot; deps['pylabrobot'] = True
    except: pass
    try: import pymmcore_plus; deps['pymmcore'] = True
    except: pass

    return deps

DEPS = check_dependencies()

# Safe imports
if DEPS['numpy']: import numpy as np
if DEPS['pandas']: import pandas as pd
if DEPS['pyserial']: import serial
if DEPS['pyvisa']: import pyvisa
if DEPS['opencv']: import cv2

# REAL DRIVER IMPORTS (only if available)
if DEPS['opentrons']:
    from opentrons import protocol_api
    from opentrons.simulate import simulate
    HAS_OPENTRONS = True
else:
    HAS_OPENTRONS = False

# PyLabRobot: current source (1.0.0b1) keeps the liquid-handler API under pylabrobot.legacy.liquid_handling;
# 0.2.x has it under pylabrobot.liquid_handling. `STAR` and `EVO` are deprecated stubs (EVO raises), use
# STARBackend / EVOBackend. All LiquidHandler methods are `async def`.
_PLR = {}
HAS_PYLABROBOT = False
if DEPS['pylabrobot']:
    try:
        try:
            from pylabrobot.legacy.liquid_handling import LiquidHandler as _LH
            from pylabrobot.legacy.liquid_handling.backends import (STARBackend as _STARB, EVOBackend as _EVOB,
                LiquidHandlerChatterboxBackend as _CHATB)
            from pylabrobot.legacy.liquid_handling.backends.hamilton.STAR_chatterbox import STARChatterboxBackend as _STARCB
        except ImportError:
            from pylabrobot.liquid_handling import LiquidHandler as _LH
            from pylabrobot.liquid_handling.backends import (STARBackend as _STARB, EVOBackend as _EVOB,
                LiquidHandlerChatterboxBackend as _CHATB)
            from pylabrobot.liquid_handling.backends.hamilton.STAR_chatterbox import STARChatterboxBackend as _STARCB
        from pylabrobot.resources import STARLetDeck, STARDeck, EVO100Deck, EVO150Deck, EVO200Deck
        _PLR.update(LiquidHandler=_LH, STARBackend=_STARB, EVOBackend=_EVOB, LiquidHandlerChatterboxBackend=_CHATB,
                    STARChatterboxBackend=_STARCB, STARLetDeck=STARLetDeck, STARDeck=STARDeck,
                    EVO100Deck=EVO100Deck, EVO150Deck=EVO150Deck, EVO200Deck=EVO200Deck)
        HAS_PYLABROBOT = True
    except Exception as _plr_err:          # installed but not the expected layout: report it, do not fake it
        HAS_PYLABROBOT = False

if DEPS['pymmcore']:
    from pymmcore_plus import CMMCorePlus
    from useq import MDASequence
    HAS_PYMMCORE = True
else:
    HAS_PYMMCORE = False

# ============================================================================
# THREAD-SAFE UI QUEUE
# ============================================================================
class ThreadSafeUI:
    def __init__(self, root):
        self.root = root
        self.queue = queue.Queue()
        self._poll()

    def _poll(self):
        try:
            while True:
                callback = self.queue.get_nowait()
                callback()
        except queue.Empty:
            pass
        finally:
            self.root.after(50, self._poll)

    def schedule(self, callback, *args, **kwargs):
        self.queue.put(lambda: callback(*args, **kwargs))

# ============================================================================
# TOOLTIP CLASS
# ============================================================================
class ToolTip:
    def __init__(self, widget, text):
        self.widget = widget
        self.text = text
        self.tip_window = None
        widget.bind('<Enter>', self.show_tip)
        widget.bind('<Leave>', self.hide_tip)

    def show_tip(self, event):
        x = self.widget.winfo_rootx() + 25
        y = self.widget.winfo_rooty() + 25
        self.tip_window = tw = tk.Toplevel(self.widget)
        tw.wm_overrideredirect(True)
        tw.wm_geometry(f"+{x}+{y}")
        label = tk.Label(tw, text=self.text, justify=tk.LEFT,
                        background="#ffffe0", relief=tk.SOLID, borderwidth=1,
                        font=("Arial", "8", "normal"))
        label.pack()

    def hide_tip(self, event):
        if self.tip_window:
            self.tip_window.destroy()
            self.tip_window = None

# ============================================================================
# DEPENDENCY INSTALLATION DIALOG
# ============================================================================
def install_dependencies(parent, packages: List[str], description: str = ""):
    win = tk.Toplevel(parent)
    win.title("📦 Installing Dependencies")
    win.geometry("700x500")
    win.transient(parent)

    header = tk.Frame(win, bg="#3498db", height=40)
    header.pack(fill=tk.X)
    header.pack_propagate(False)

    tk.Label(header, text=f"pip install {' '.join(packages)}",
            font=("Consolas", 10), bg="#3498db", fg="white").pack(pady=8)

    if description:
        tk.Label(win, text=description, font=("Arial", 9),
                fg="#555", wraplength=650).pack(pady=5)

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
            text.insert(tk.END, "\n" + "="*50 + "\n")
            text.insert(tk.END, "✅ SUCCESS! Dependencies installed.\n")
            text.insert(tk.END, "Restart the plugin to use new features.\n")
        else:
            text.insert(tk.END, f"\n❌ FAILED (code {proc.returncode})\n")

    threading.Thread(target=run, daemon=True).start()

# ============================================================================
# SHARED HELPERS (serial reading, background event loop for PyLabRobot)
# ============================================================================
def _read_reply(ser, terminator: bytes = b'\r') -> str:
    """Read one reply that ends with `terminator`.

    Returns the text without the terminator, or "" if nothing complete arrived before
    the serial timeout. A partial reply is NOT returned, so a half-received answer can
    never be parsed as a value.
    """
    raw = ser.read_until(terminator)
    if not raw or not raw.endswith(terminator):
        return ""
    return raw.decode('ascii', 'replace').strip('\r\n \t')


def _flush_input(ser):
    try:
        ser.reset_input_buffer()
    except Exception:
        pass


class _AsyncRunner:
    """Runs PyLabRobot coroutines on one private event loop in a background thread.

    PyLabRobot's LiquidHandler methods are all `async def`; calling them without awaiting
    only creates a coroutine object and sends nothing to the robot. Every call goes
    through run(), which waits for the coroutine to finish and re-raises its error.
    """

    def __init__(self):
        self.loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._main, name="plr-event-loop", daemon=True)
        self._thread.start()

    def _main(self):
        asyncio.set_event_loop(self.loop)
        self.loop.run_forever()

    def run(self, coro, timeout: Optional[float] = None):
        fut = asyncio.run_coroutine_threadsafe(coro, self.loop)
        try:
            return fut.result(timeout)
        except concurrent.futures.TimeoutError:
            fut.cancel()
            raise TimeoutError(f"timed out after {timeout} s")

    def close(self):
        try:
            self.loop.call_soon_threadsafe(self.loop.stop)
            self._thread.join(timeout=5)
        except Exception:
            pass


# ============================================================================
# REAL DRIVER WRAPPERS - NO STUBS
# ============================================================================

# ----------------------------------------------------------------------------
# 1. OPENTRONS - PYTHON API (SIMULATION) AND ROBOT HTTP API (REAL ROBOT)
# ----------------------------------------------------------------------------
# Sources (Opentrons/opentrons repository, branch edge, Apache-2.0, https://github.com/Opentrons/opentrons):
#   api/src/opentrons/simulate.py: get_protocol_api(version, ..., robot_type=...)
#   robot-server/robot_server/health/models.py: GET /health -> name, robot_model, api_version, robot_serial
#   robot-server/robot_server/versioning.py: header Opentrons-Version, minimum 2
#   robot-server/robot_server/maintenance_runs/router/base_router.py: POST /maintenance_runs, DELETE .../{runId}
#   robot-server/robot_server/maintenance_runs/router/commands_router.py:
#       POST /maintenance_runs/{runId}/commands?waitUntilComplete=true&timeout=<ms>, body {"data":{commandType,params}}
#   robot-server/robot_server/instruments/router.py: GET /instruments (partial data on OT-2)
#   api/src/opentrons/protocol_engine/commands/{home,load_pipette,load_labware,pick_up_tip,aspirate,dispense,
#       drop_tip,move_to_well}.py (parameter names; flowRate in uL/s is required), command.py (status values)
# A location is written "slot:labware_load_name:well", e.g. "1:corning_96_wellplate_360ul_flat:A1"
# (Flex slots are like "D1"). Labware is loaded from the "opentrons" namespace, definition version 1.
class OpentronsDriver:
    """Opentrons driver: Python Protocol API in simulation, robot-server HTTP API for a real robot."""

    def __init__(self, host: str = None, simulate: bool = True, robot_type: str = "OT-2"):
        self.host = host  # IP address of a real robot
        self.simulate = simulate
        self.robot_type = "Flex" if "flex" in (robot_type or "").lower() else "OT-2"
        self.connected = False
        self.protocol_context = None
        self.instrument = None
        self.labware = {}
        self.model = "OT-2" if not simulate else "OT-2 (Simulation)"
        self.serial = ""
        self.firmware = ""
        self.last_error = ""
        self.run_id = None          # maintenance run on a real robot
        self.pipette_id = None
        self.flow_rate = None       # uL/s, given by the user (the HTTP API requires it)

    def _fail(self, msg: str):
        self.last_error = msg
        return False

    # ---- real robot: HTTP ---------------------------------------------------
    def _http(self, method: str, path: str, timeout: float = 30, **kw):
        """One robot-server request. Returns (json dict, "") or (None, reason)."""
        try:
            import requests
            resp = getattr(requests, method)(f"http://{self.host}:31950{path}",
                                             headers={"Opentrons-Version": "2"}, timeout=timeout, **kw)
        except Exception as e:
            return None, f"{type(e).__name__}: {e}"
        if resp.status_code not in (200, 201):
            return None, f"HTTP {resp.status_code} for {method.upper()} {path}: {str(getattr(resp, 'text', ''))[:200]}"
        try:
            return resp.json(), ""
        except Exception:
            return None, f"{path} did not return JSON"

    def _command(self, command_type: str, params: dict, timeout: float = 120) -> Optional[dict]:
        """Run one command in the maintenance run. Returns its result only if the robot says 'succeeded'."""
        body, err = self._http("post", f"/maintenance_runs/{self.run_id}/commands", timeout=timeout + 10,
                               params={"waitUntilComplete": "true", "timeout": int(timeout * 1000)},
                               json={"data": {"commandType": command_type, "params": params}})
        if body is None:
            self.last_error = err
            return None
        data = body.get("data", {})
        if data.get("status") != "succeeded":
            detail = (data.get("error") or {}).get("detail") or f"status {data.get('status')!r}"
            self.last_error = f"Opentrons {command_type}: {detail}"
            return None
        return data.get("result") or {}

    def connect(self) -> Tuple[bool, str]:
        """Simulation: build a simulating ProtocolContext. Real robot: /health, then open a maintenance run."""
        if self.simulate:
            if not HAS_OPENTRONS:
                return False, "Opentrons SDK not installed"
            try:
                from opentrons.simulate import get_protocol_api
                from opentrons.protocols.api_support.definitions import MAX_SUPPORTED_VERSION
                self.protocol_context = get_protocol_api(MAX_SUPPORTED_VERSION, robot_type=self.robot_type)
                self.connected = True
                self.model = f"{self.robot_type} (Simulation)"
                return True, f"Opentrons {self.robot_type} simulation ready (no hardware)"
            except Exception as e:
                return False, f"Opentrons simulation error: {type(e).__name__}: {e}"
        if not self.host:
            return False, "Opentrons: enter the robot's IP address"
        data, err = self._http("get", "/health", timeout=5)
        if data is None:
            return False, f"Opentrons connection error: {err}"
        self.model = data.get('robot_model') or data.get('name', '')
        self.serial = data.get('robot_serial') or ''
        self.firmware = data.get('api_version', '')
        run, err = self._http("post", "/maintenance_runs", json={"data": {}})
        if run is None or not (run.get("data") or {}).get("id"):
            return False, f"Opentrons: {self.model} answered /health but no maintenance run could be opened - {err}"
        self.run_id = run["data"]["id"]
        self.pipette_id = None
        self.labware = {}
        self.connected = True
        return True, f"Opentrons {self.model} (SN {self.serial or 'n/a'}, software {self.firmware}) ready"

    def disconnect(self):
        if self.run_id:
            self._http("delete", f"/maintenance_runs/{self.run_id}", timeout=10)
        self.run_id = self.pipette_id = None
        self.connected = False
        self.protocol_context = None
        self.instrument = None
        self.labware = {}

    def _ready(self, need_instrument: bool = False) -> bool:
        if not self.connected or not (self.protocol_context or self.run_id):
            return self._fail("not connected")
        if need_instrument and self.simulate and not self.instrument:
            return self._fail("no pipette loaded - load_instrument first")
        if need_instrument and not self.simulate and not self.pipette_id:
            return self.load_instrument()
        return True

    def load_instrument(self, mount: str = None, instrument_type: str = None):
        """Load a pipette. Real robot: the pipette the robot reports on `mount` (left first). Simulation: by name."""
        if not self.connected:
            return self._fail("not connected")
        if not self.simulate:
            body, err = self._http("get", "/instruments")
            if body is None:
                return self._fail(err)
            pips = [i for i in body.get("data", []) if i.get("instrumentType") == "pipette" and i.get("ok", True)
                    and (mount is None or i.get("mount") == mount)]
            pips.sort(key=lambda i: i.get("mount") != "left")
            if not pips:
                return self._fail("Opentrons: the robot reports no usable pipette")
            res = self._command("loadPipette", {"pipetteName": pips[0]["instrumentName"], "mount": pips[0]["mount"]})
            if not res or not res.get("pipetteId"):
                return False
            self.pipette_id = res["pipetteId"]
            return True
        mount = mount or 'left'
        instrument_type = instrument_type or 'p300_single'
        names = {'p1000': 'p1000_single_gen2', 'p300': 'p300_single_gen2', 'p20': 'p20_single_gen2',
                 'p10': 'p10_single'}
        if self.robot_type == "Flex":
            names = {'p1000': 'flex_1channel_1000'}
        key = next((k for k in names if instrument_type.startswith(k)), None)
        if key is None:
            return self._fail(f"pipette type '{instrument_type}' is not mapped for {self.robot_type}")
        try:
            self.instrument = self.protocol_context.load_instrument(names[key], mount)
            return True
        except Exception as e:
            return self._fail(f"Instrument load error: {e}")

    def load_labware(self, name: str, slot: str, label: str = ""):
        """Load labware onto the deck. Returns the labware (simulation) or its id (robot), or None."""
        if not self._ready():
            return None
        if not self.simulate:
            res = self._command("loadLabware", {"location": {"slotName": str(slot)}, "loadName": name,
                                                "namespace": "opentrons", "version": 1})
            if not res or not res.get("labwareId"):
                return None
            self.labware[label or slot] = res["labwareId"]
            return res["labwareId"]
        try:
            labware = self.protocol_context.load_labware(name, slot, label or None)
            self.labware[label or slot] = labware
            return labware
        except Exception as e:
            self.last_error = f"Labware load error: {e}"
            return None

    def _location(self, location):
        """'slot:loadName:well' -> simulation Well, or (labwareId, wellName) on a robot. None on error."""
        if not isinstance(location, str):
            return location
        parts = [p.strip() for p in location.split(":")]
        if len(parts) != 3 or not all(parts):
            self.last_error = (f"Opentrons: write the location as slot:labware_load_name:well "
                               f"(got {location!r}), e.g. 1:corning_96_wellplate_360ul_flat:A1")
            return None
        slot, name, well = parts
        key = f"{slot}:{name}"
        if key not in self.labware and self.load_labware(name, slot, key) is None:
            return None
        if not self.simulate:
            return self.labware[key], well
        try:
            return self.labware[key][well]
        except Exception as e:
            self.last_error = f"Opentrons: well {well!r}: {e}"
            return None

    def _robot_step(self, command_type: str, location, extra: dict = None) -> bool:
        loc = self._location(location)
        if loc is None:
            return False
        params = {"pipetteId": self.pipette_id, "labwareId": loc[0], "wellName": loc[1]}
        params.update(extra or {})
        return self._command(command_type, params) is not None

    def pick_up_tip(self, location) -> bool:
        if not self._ready(True):
            return False
        if not self.simulate:
            return self._robot_step("pickUpTip", location)
        loc = self._location(location)
        if loc is None:
            return False
        try:
            self.instrument.pick_up_tip(loc)
            return True
        except Exception as e:
            return self._fail(f"Pick up tip error: {e}")

    def drop_tip(self, location=None) -> bool:
        if not self._ready(True):
            return False
        if not self.simulate:
            return self._robot_step("dropTip", location or "")
        loc = self._location(location) if location else None
        if location and loc is None:
            return False
        try:
            if loc is not None:
                self.instrument.drop_tip(loc)
            else:
                self.instrument.drop_tip()
            return True
        except Exception as e:
            return self._fail(f"Drop tip error: {e}")

    def _liquid(self, command_type: str, volume: float, location, rate: float) -> bool:
        if not self.flow_rate or self.flow_rate <= 0:
            return self._fail("Opentrons: no flow rate set (uL/s)")
        return self._robot_step(command_type, location or "",
                                {"volume": float(volume), "flowRate": float(self.flow_rate) * rate})

    def aspirate(self, volume: float, location, rate: float = 1.0) -> bool:
        if not self._ready(True):
            return False
        if not self.simulate:
            return self._liquid("aspirate", volume, location, rate)
        loc = self._location(location)
        if loc is None:
            return False
        try:
            self.instrument.aspirate(volume, loc, rate=rate)
            return True
        except Exception as e:
            return self._fail(f"Aspirate error: {e}")

    def dispense(self, volume: float, location=None, rate: float = 1.0) -> bool:
        if not self._ready(True):
            return False
        if not self.simulate:
            return self._liquid("dispense", volume, location, rate)
        loc = self._location(location) if location else None
        if location and loc is None:
            return False
        try:
            if loc is not None:
                self.instrument.dispense(volume, loc, rate=rate)
            else:
                self.instrument.dispense(volume, rate=rate)
            return True
        except Exception as e:
            return self._fail(f"Dispense error: {e}")

    def move_to(self, location, speed: float = None) -> bool:
        if not self._ready(True):
            return False
        if not self.simulate:
            return self._robot_step("moveToWell", location, {"speed": speed} if speed else None)
        loc = self._location(location)
        if loc is None:
            return False
        try:
            self.instrument.move_to(loc, speed=speed)
            return True
        except Exception as e:
            return self._fail(f"Move error: {e}")

    def home(self) -> bool:
        if not self._ready():
            return False
        if not self.simulate:
            return self._command("home", {}) is not None
        try:
            self.protocol_context.home()
            return True
        except Exception as e:
            return self._fail(f"Home error: {e}")

    def pause(self) -> bool:
        if not self._ready():
            return False
        if not self.simulate:
            return self._fail("Opentrons: commands in a maintenance run cannot be paused")
        try:
            self.protocol_context.pause()
            return True
        except Exception as e:
            return self._fail(f"Pause error: {e}")

    def resume(self) -> bool:
        if not self._ready():
            return False
        if not self.simulate:
            return self._fail("Opentrons: commands in a maintenance run cannot be paused")
        try:
            self.protocol_context.resume()
            return True
        except Exception as e:
            return self._fail(f"Resume error: {e}")

    def comment(self, message: str):
        """Add comment to protocol"""
        if self.protocol_context:
            self.protocol_context.comment(message)


# ----------------------------------------------------------------------------
# 2. HAMILTON - VIA PYLABROBOT
# ----------------------------------------------------------------------------
# Source checked: https://github.com/PyLabRobot/PyLabRobot (main, version 1.0.0b1), legacy API
#   pylabrobot/legacy/liquid_handling/liquid_handler.py   (LiquidHandler: every method is `async def`)
#   pylabrobot/legacy/liquid_handling/backends/hamilton/STAR_backend.py (STARBackend: USB, no `port=` argument;
#       optional device_address / serial_number)
#   pylabrobot/resources/hamilton/star_decks.py (STARLetDeck(), STARDeck())
# LiquidHandler has no home(), move_channel() or send_command()/read_response(); those calls did not exist.
class HamiltonDriver:
    """Hamilton STAR / STARlet driver on top of PyLabRobot.

    * connect() builds LiquidHandler(backend, deck) and awaits lh.setup(). That call opens the USB
      connection AND initialises the instrument (channels move). Connected is reported only after it returns.
    * The Hamilton connects over USB. `port` is not a serial port; if given it is passed to PyLabRobot as the
      instrument's serial_number (only needed with more than one Hamilton on USB).
    * The deck layout must match the physical instrument, so the model name is required for a real connection
      (STARlet -> STARLetDeck, STAR -> STARDeck). Pass `deck=` to override.
    * aspirate/dispense/pick_up_tips/drop_tips need PyLabRobot resources (wells, tip spots). Text such as 'A1'
      cannot be resolved without a labware layout, so those calls fail with a message instead of pretending.
    * `channel` is 1-based here (as in the UI); PyLabRobot counts channels from 0.
    """

    def __init__(self, port: str = None, simulate: bool = False, model_name: str = "", deck=None):
        self.port = port
        self.simulate = simulate
        self.model_name = model_name or ""
        self.deck = deck
        self.lh = None
        self.backend = None
        self._runner = None
        self.connected = False
        self.model = ""
        self.serial = ""
        self.firmware = ""
        self.last_error = ""

    # -- helpers --------------------------------------------------------------
    def _make_deck(self):
        if self.deck is not None:
            return self.deck, ""
        name = self.model_name.lower()
        if "starlet" in name:
            return _PLR['STARLetDeck'](), ""
        if "plus" in name:
            return None, "deck layout for STARplus is not verified - pass deck= explicitly"
        if "star" in name:
            return _PLR['STARDeck'](), ""
        if self.simulate:
            return _PLR['STARLetDeck'](), ""
        return None, "model not given (STAR / STARlet): the deck layout must match the instrument"

    def _fail(self, msg: str):
        self.last_error = msg
        return False

    def _run(self, coro, timeout=600):
        """Run one PyLabRobot coroutine; returns (True, result) or (False, None) with last_error set."""
        try:
            return True, self._runner.run(coro, timeout)
        except Exception as e:
            self.last_error = f"{type(e).__name__}: {e}"
            return False, None

    # -- connection -----------------------------------------------------------
    def connect(self) -> Tuple[bool, str]:
        if not HAS_PYLABROBOT:
            return False, "PyLabRobot not installed"
        deck, why = self._make_deck()
        if deck is None:
            return False, f"Hamilton: {why}"
        runner = None
        try:
            runner = _AsyncRunner()
            if self.simulate:
                backend = _PLR['STARChatterboxBackend']()
            else:
                kwargs = {}
                if self.port:
                    kwargs['serial_number'] = str(self.port)
                backend = _PLR['STARBackend'](**kwargs)
            lh = _PLR['LiquidHandler'](backend=backend, deck=deck)
            runner.run(lh.setup(), timeout=600)      # real USB open + instrument initialisation
        except Exception as e:
            if runner:
                runner.close()
            return False, f"Hamilton connection error: {type(e).__name__}: {e}"
        self._runner, self.backend, self.lh = runner, backend, lh
        self.connected = True
        self.model = "Microlab STAR (Simulation)" if self.simulate else (self.model_name or "Microlab STAR")
        if not self.simulate:
            # best effort identity read; blank when the instrument does not answer
            ok, fw = self._run(backend.request_firmware_version(), timeout=30)
            if ok and fw:
                self.firmware = str(fw).strip()
            ok, sn = self._run(backend.request_device_serial_number(), timeout=30)
            if ok and sn:
                self.serial = str(sn).strip()
            self.last_error = ""
        return True, (f"Hamilton {'simulation (no hardware)' if self.simulate else 'connected over USB'}, "
                      f"instrument initialised ({self.model})")

    def disconnect(self):
        if self.lh is not None and self._runner is not None and self.connected:
            self._run(self.lh.stop(), timeout=60)
        if self._runner is not None:
            self._runner.close()
        self._runner = self.lh = self.backend = None
        self.connected = False

    def setup(self):
        """connect() already ran lh.setup(); true only if the liquid handler finished set-up."""
        return bool(self.connected and self.lh is not None and self.lh.setup_finished)

    # -- operations -----------------------------------------------------------
    def _need_resource(self, position, what: str) -> bool:
        if isinstance(position, str) or position is None:
            return self._fail(f"{what}: '{position}' is text. PyLabRobot needs a resource (well / tip spot) "
                              "from a deck layout; none is defined in this app yet")
        return True

    def home(self) -> bool:
        return self._fail("Hamilton: home is not available - PyLabRobot's LiquidHandler has no home(); "
                          "the instrument is initialised by connect()")

    def aspirate(self, channel: int, volume: float, position) -> bool:
        if not (self.connected and self.lh) or not self._need_resource(position, "aspirate"):
            return False if self.connected else self._fail("not connected")
        ok, _ = self._run(self.lh.aspirate([position], [volume], use_channels=[int(channel) - 1]))
        return ok

    def dispense(self, channel: int, volume: float, position) -> bool:
        if not (self.connected and self.lh) or not self._need_resource(position, "dispense"):
            return False if self.connected else self._fail("not connected")
        ok, _ = self._run(self.lh.dispense([position], [volume], use_channels=[int(channel) - 1]))
        return ok

    def pick_up_tips(self, channel: int, position) -> bool:
        if not (self.connected and self.lh) or not self._need_resource(position, "pick up tips"):
            return False if self.connected else self._fail("not connected")
        ok, _ = self._run(self.lh.pick_up_tips([position], use_channels=[int(channel) - 1]))
        return ok

    def drop_tips(self, channel: int, position) -> bool:
        if not (self.connected and self.lh) or not self._need_resource(position, "drop tips"):
            return False if self.connected else self._fail("not connected")
        ok, _ = self._run(self.lh.drop_tips([position], use_channels=[int(channel) - 1]))
        return ok

    def move_channel(self, channel: int, position) -> bool:
        return self._fail("Hamilton: move_channel is not implemented - no verified collision-safe move sequence")

    def get_status(self) -> Dict:
        if not self.connected:
            return {}
        return {'model': self.model, 'serial': self.serial, 'firmware': self.firmware, 'connected': True}


# ----------------------------------------------------------------------------
# 3. TECAN - VIA PYLABROBOT
# ----------------------------------------------------------------------------
# Source checked: https://github.com/PyLabRobot/PyLabRobot (main)
#   pylabrobot/legacy/liquid_handling/backends/tecan/EVO_backend.py: EVOBackend() (USB 0x0C47:0x4000, no `port=`);
#       `EVO` is a stub that raises RuntimeError("`EVO` is deprecated. Please use `EVOBackend`").
#       Its send_command is `async send_command(module, command, params)` with 2-letter module and 3-letter command
#       (e.g. C5 + RNT), NOT strings such as "S5", "A100", "W", "H".
#   pylabrobot/resources/tecan/tecan_decks.py (EVO100Deck / EVO150Deck / EVO200Deck)
class TecanDriver:
    """Tecan Freedom EVO driver on top of PyLabRobot (USB).

    The deck must match the instrument: give `deck_model` 'EVO100', 'EVO150' or 'EVO200' (the UI passes the
    Port/IP box text). connect() awaits lh.setup(), which opens USB and initialises the arms (they move).
    The old hand-written command letters (S/A/D/W/H) were not Tecan firmware syntax and are gone: set_speed, wash and
    home now fail with a message. aspirate/dispense need a PyLabRobot resource.
    """

    DECKS = {"EVO100": "EVO100Deck", "EVO150": "EVO150Deck", "EVO200": "EVO200Deck"}

    def __init__(self, port: str = None, simulate: bool = False, deck_model: str = None, deck=None):
        self.port = port
        self.simulate = simulate
        self.deck_model = (deck_model or "").upper().replace(" ", "")
        self.deck = deck
        self.lh = None
        self.backend = None
        self._runner = None
        self.connected = False
        self.model = "Freedom EVO"
        self.serial = ""
        self.firmware = ""
        self.last_error = ""

    def _fail(self, msg: str):
        self.last_error = msg
        return False

    def _run(self, coro, timeout=600):
        try:
            return True, self._runner.run(coro, timeout)
        except Exception as e:
            self.last_error = f"{type(e).__name__}: {e}"
            return False, None

    def connect(self) -> Tuple[bool, str]:
        if not HAS_PYLABROBOT:
            return False, "PyLabRobot not installed"
        deck = self.deck
        if deck is None:
            key = self.deck_model if self.deck_model in self.DECKS else ("EVO150" if self.simulate else "")
            if not key:
                return False, ("Tecan: the deck layout must match the instrument. Type EVO100, EVO150 or EVO200 "
                               "in the Port/IP box")
            deck = _PLR[self.DECKS[key]]()
        runner = None
        try:
            runner = _AsyncRunner()
            backend = _PLR['LiquidHandlerChatterboxBackend']() if self.simulate else _PLR['EVOBackend']()
            lh = _PLR['LiquidHandler'](backend=backend, deck=deck)
            runner.run(lh.setup(), timeout=900)      # real USB open + arm initialisation
        except Exception as e:
            if runner:
                runner.close()
            return False, f"Tecan connection error: {type(e).__name__}: {e}"
        self._runner, self.backend, self.lh = runner, backend, lh
        self.connected = True
        self.model = "Freedom EVO (Simulation)" if self.simulate else "Freedom EVO"
        return True, f"Tecan {'simulation (no hardware)' if self.simulate else 'connected over USB'}, arms initialised"

    def disconnect(self):
        if self.lh is not None and self._runner is not None and self.connected:
            self._run(self.lh.stop(), timeout=60)
        if self._runner is not None:
            self._runner.close()
        self._runner = self.lh = self.backend = None
        self.connected = False

    def execute_gemini_command(self, command: str) -> str:
        """Not available: Tecan firmware commands need module/command/params (EVOBackend.send_command)."""
        self.last_error = ("raw text commands are not supported: Tecan firmware commands are "
                           "(module, command, params), e.g. EVOBackend.send_command('C5', 'RNT', [...])")
        return ""

    def set_speed(self, speed: int) -> bool:
        return self._fail("Tecan: set_speed has no verified firmware command here")

    def aspirate(self, volume: float, position=None, channel: int = 1) -> bool:
        if not (self.connected and self.lh):
            return self._fail("not connected")
        if position is None or isinstance(position, str):
            return self._fail("Tecan: aspirate needs a PyLabRobot resource (well); none is defined in this app yet")
        ok, _ = self._run(self.lh.aspirate([position], [volume], use_channels=[int(channel) - 1]))
        return ok

    def dispense(self, volume: float, position=None, channel: int = 1) -> bool:
        if not (self.connected and self.lh):
            return self._fail("not connected")
        if position is None or isinstance(position, str):
            return self._fail("Tecan: dispense needs a PyLabRobot resource (well); none is defined in this app yet")
        ok, _ = self._run(self.lh.dispense([position], [volume], use_channels=[int(channel) - 1]))
        return ok

    def wash(self) -> bool:
        return self._fail("Tecan: wash has no verified firmware command here")

    def home(self) -> bool:
        return self._fail("Tecan: home is not available - the arms are initialised by connect()")


# ----------------------------------------------------------------------------
# 4. MASTERFLEX L/S PERISTALTIC PUMP (SERIAL CONTROL)
# ----------------------------------------------------------------------------
# Source: PyLabRobot (MIT), https://github.com/PyLabRobot/pylabrobot
#   pylabrobot/cole_parmer/masterflex.py (class Masterflex; tested there on 07551-20, listed as same for
#   07522-20/-30, 07551-30, 07575-30/-40): 4800 baud, 7 data bits, odd parity, 1 stop bit;
#   setup: ENQ (0x05), then ENQ "P02" CR; command: STX "P02" <cmd> CR;
#   "S+<n>G0"/"S-<n>G0" run continuously (speed, sign = direction), "H" halt, "V<revolutions>G" run revolutions.
# That source documents no acknowledgement for commands, so they are logged as sent (unconfirmed).
# mL/min and mL need the tubing's mL per revolution, which the user supplies (ml_per_rev).
class MasterflexDriver:
    """Masterflex L/S pump (serial)."""

    def __init__(self, port: str = None):
        self.port = port
        self.serial = None
        self.connected = False
        self.model = ""
        self.serial_num = ""
        self.firmware = ""
        self.direction = 1  # 1 = forward, -1 = reverse
        self.speed_rpm = None
        self.ml_per_rev = None
        self.last_error = ""

    def _fail(self, msg: str):
        self.last_error = msg
        return False

    def connect(self) -> Tuple[bool, str]:
        if not DEPS['pyserial']:
            return False, "pyserial not installed"
        try:
            if not self.port:
                from serial.tools import list_ports as _list_ports
                for p in _list_ports.comports():
                    if 'masterflex' in p.description.lower():
                        self.port = p.device
                        break
            if not self.port:
                return False, "No Masterflex pump found - enter the serial port"
            self.serial = serial.Serial(port=self.port, baudrate=4800, bytesize=7, parity='O',
                                        stopbits=1, timeout=1)
            _flush_input(self.serial)
            self.serial.write(b"\x05")
            reply = self.serial.read_until(b"\r")
            if not reply:
                self.serial.close()
                return False, f"Masterflex: no reply to ENQ on {self.port}"
            self.serial.write(b"\x05P02\r")
            self.serial.read_until(b"\r")
            self.model = "Masterflex L/S"
            self.connected = True
            return True, f"Masterflex answered ENQ on {self.port}: {reply!r}"
        except Exception as e:
            return False, f"Connection error: {str(e)}"

    def disconnect(self):
        if self.serial and self.serial.is_open:
            self.serial.close()
        self.connected = False

    def _send(self, command: str) -> bool:
        if not self.connected:
            return self._fail("not connected")
        try:
            self.serial.write(("\x02P02" + command + "\r").encode('ascii'))
            return True
        except Exception as e:
            return self._fail(f"serial error: {e}")

    def set_speed_rpm(self, rpm: float):
        """Speed used by the next start(). The pump takes whole numbers."""
        if not self.connected:
            return self._fail("not connected")
        if int(abs(rpm)) < 1:
            return self._fail(f"Masterflex: speed {rpm:.2f} is below 1 rpm")
        self.speed_rpm = int(abs(rpm))
        return True

    def set_speed_percent(self, percent: float):
        return self._fail("Masterflex: the protocol used here sets speed in rpm, not percent")

    def start(self):
        if not self.speed_rpm:
            return self._fail("Masterflex: no speed set")
        return self._send(f"S{'+' if self.direction > 0 else '-'}{self.speed_rpm}G0")

    def stop(self):
        return self._send("H")

    def set_direction(self, forward: bool):
        self.direction = 1 if forward else -1
        return True

    def get_speed(self) -> Optional[float]:
        """The speed read-back command is not in the source used, so nothing is reported."""
        self.last_error = "Masterflex: speed read-back is not implemented (no source for the query)"
        return None

    def run_revolutions(self, revolutions: float) -> bool:
        return self._send(f"V{round(revolutions, 2)}G")

    def dispense_volume(self, volume_ml: float, flow_rate_ml_min: float = 0) -> bool:
        """Run volume_ml / ml_per_rev revolutions. The pump uses its current speed."""
        if not self.ml_per_rev or self.ml_per_rev <= 0:
            return self._fail("Masterflex: enter the tubing's mL per revolution first")
        revs = volume_ml / self.ml_per_rev
        if round(revs, 2) <= 0:
            return self._fail("Masterflex: volume too small")
        return self.run_revolutions(revs)

    def prime(self, seconds: float = 5) -> bool:
        """Run at the set speed for `seconds`, then stop."""
        ok = self.start()
        if ok:
            time.sleep(seconds)
        return bool(self.stop() and ok)


# ----------------------------------------------------------------------------
# 5. AGROWTEK GX SERIES PUMP ARRAY (MODBUS RTU)
# ----------------------------------------------------------------------------
# Sources:
#   Agrowtek "MODBUS" instruction manual, https://www.agrowtek.com/doc/im/IM_MODBUS.pdf
#     "LX1 USB AgrowLINK": 115,200 baud 8-N-1 (LX2 ModLINK RS-485 default 19,200 8-N-1); "Connection Types":
#     register 40101 is sent as 100, example frame 01 03 00 64 00 04 05 D6; "All Devices": Address 1-247
#     (254 = broadcast), Device Model 40020 (8 ASCII characters); "Dosing Pumps": motor speed % 40101.. (R/W,
#     0-100), Timeout 41001; function codes 0x03 read, 0x06 write single register.
#   PyLabRobot (MIT) pylabrobot/agrowpumps/agrow_pump_array.py: the third character of the model string is the
#     number of pumps; an idle link is kept alive by reading register 0 every 25 s.
# Port box: "COM3" (broadcast address 254) or "COM3@5" (device address 5); add ",19200" for an LX2 link.
class AgrowtekDriver:
    """Agrowtek dosing pump array over Modbus RTU."""

    def __init__(self, port: str = None):
        self.address, self.baud = 254, 115200
        self.baud_given = False
        if port:
            port, _, baud = port.partition(",")
            port, _, addr = port.partition("@")
            if addr.strip().isdigit():
                self.address = int(addr)
            if baud.strip().isdigit():
                self.baud = int(baud)
                self.baud_given = True
        self.port = port
        self.serial = None
        self.connected = False
        self.num_pumps = 0          # read from the device
        self.speeds = {}            # % last chosen per pump, applied by start_pump
        self.model = "GX Series Pump Array"
        self.last_error = ""
        self._lock = threading.RLock()
        self._alive_stop = None

    def _fail(self, msg: str):
        self.last_error = msg
        return False

    @staticmethod
    def _crc(data: bytes) -> bytes:
        crc = 0xFFFF
        for b in data:
            crc ^= b
            for _ in range(8):
                crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
        return struct.pack('<H', crc)

    def _transact(self, function: int, register: int, value: int, reply_len: int) -> Optional[bytes]:
        """Send one RTU frame; return the reply only if its length, function code and CRC are right."""
        body = struct.pack('>BBHH', self.address, function, register, value)
        with self._lock:
            _flush_input(self.serial)
            self.serial.write(body + self._crc(body))
            reply = self.serial.read(reply_len)
        if len(reply) != reply_len or reply[1] != function or self._crc(reply[:-2]) != reply[-2:]:
            self.last_error = (f"Modbus function {function} register {register}: "
                               + (f"bad reply {reply.hex()}" if reply else "no reply"))
            return None
        return reply

    def _read_registers(self, register: int, count: int) -> Optional[List[int]]:
        reply = self._transact(0x03, register, count, 5 + 2 * count)
        if reply is None:
            return None
        return list(struct.unpack(f'>{count}H', reply[3:-2]))

    def connect(self) -> Tuple[bool, str]:
        if not DEPS['pyserial']:
            return False, "pyserial not installed"
        try:
            if not self.port:
                from serial.tools import list_ports as _list_ports
                for p in _list_ports.comports():
                    if 'agrowtek' in p.description.lower():
                        self.port = p.device
                        break
            if not self.port:
                return False, "No Agrowtek pump array found - enter the serial port"
            # LX1 USB AgrowLINK: 115200. LX2 ModLINK default: 19200 (ADi pump manual); tried when no rate is given.
            for baud in ((self.baud,) if self.baud_given else (self.baud, 19200)):
                self.serial = serial.Serial(port=self.port, baudrate=baud, bytesize=8, parity='N',
                                            stopbits=1, timeout=1)
                regs = self._read_registers(19, 4)
                if regs is not None:
                    self.baud = baud
                    break
                self.serial.close()
            if regs is None:
                return False, f"Agrowtek: {self.last_error} on {self.port} (address {self.address})"
            name = struct.pack('>4H', *regs).decode('ascii', 'replace').strip('\x00 ')
            if not name.upper().startswith("AD"):
                self.serial.close()
                return False, f"Agrowtek: model {name!r} is not an AD dosing pump"
            if len(name) > 2 and name[2].isdigit() and 1 <= int(name[2]) <= 8:
                self.num_pumps = int(name[2])                     # AD2, AD4
            else:
                # ADi: 1-6 heads; a speed register that does not exist answers with an exception
                self.num_pumps = 0
                while self.num_pumps < 6 and self._read_registers(100 + self.num_pumps, 1) is not None:
                    self.num_pumps += 1
            if not self.num_pumps:
                self.serial.close()
                return False, f"Agrowtek: {name!r} has no readable motor speed register"
            self.model = f"Agrowtek {name}"
            self.connected = True
            self._start_keep_alive()
            return True, f"{self.model} answered on {self.port} ({self.num_pumps} pumps)"
        except Exception as e:
            return False, f"Connection error: {str(e)}"

    def _start_keep_alive(self):
        self._alive_stop = stop = threading.Event()

        def ping():
            while not stop.wait(25):
                try:
                    self._read_registers(0, 1)
                except Exception:
                    return
        threading.Thread(target=ping, name="agrowtek-keepalive", daemon=True).start()

    def disconnect(self):
        if self.connected:
            self.stop_all()
        if self._alive_stop:
            self._alive_stop.set()
        if self.serial and self.serial.is_open:
            self.serial.close()
        self.connected = False

    def _write_speed(self, pump: int, speed: int) -> bool:
        if not self.connected:
            return self._fail("not connected")
        if not 1 <= pump <= self.num_pumps:
            return self._fail(f"pump {pump} does not exist (this array has {self.num_pumps})")
        reply = self._transact(0x06, 100 + pump - 1, speed, 8)   # function 6 echoes the request
        if reply is None:
            return False
        if struct.unpack('>HH', reply[2:6]) != (100 + pump - 1, speed):
            return self._fail(f"pump {pump}: the reply does not echo the written value ({reply.hex()})")
        return True

    def set_pump_speed(self, pump: int, speed_percent: float):
        """Choose the speed start_pump will write (writing the register starts the motor)."""
        if not self.connected or not 1 <= pump <= self.num_pumps:
            return self._fail("not connected or no such pump")
        self.speeds[pump] = int(max(0, min(100, speed_percent)))
        return True

    def set_all_speeds(self, speed_percent: float):
        return all([self.set_pump_speed(p, speed_percent) for p in range(1, self.num_pumps + 1)])

    def start_pump(self, pump: int):
        if pump not in self.speeds:
            return self._fail(f"pump {pump}: set a speed first")
        return self._write_speed(pump, self.speeds[pump])

    def stop_pump(self, pump: int):
        return self._write_speed(pump, 0)

    def start_all(self):
        if not self.connected:
            return False
        return all([self.start_pump(p) for p in range(1, self.num_pumps + 1)])

    def stop_all(self):
        if not self.connected:
            return False
        return all([self.stop_pump(p) for p in range(1, self.num_pumps + 1)])   # try every pump

    def get_pump_status(self, pump: int) -> Dict:
        if not self.connected or not 1 <= pump <= self.num_pumps:
            return {}
        regs = self._read_registers(100 + pump - 1, 1)
        return {} if regs is None else {'speed': float(regs[0]), 'running': regs[0] > 0}


# ----------------------------------------------------------------------------
# 6. AGILENT VSPIN / VSPIN ACCESS2 CENTRIFUGE (through PyLabRobot, FTDI USB)
# ----------------------------------------------------------------------------
# Source: PyLabRobot (MIT), https://github.com/PyLabRobot/pylabrobot
#   pylabrobot/agilent/vspin/vspin.py: VSpin(name, device_id), async setup() (homes the rotor), spin(g, duration),
#     stop_spin(), open_door(), close_door(), go_to_bucket1/2() (need the bucket-1 calibration the library stores),
#     request_door_open(), request_tachometer(); spin accepts 1-1000 g
#   pylabrobot/agilent/vspin/_nmc.py: rpm_to_rcf, rotor radius 10 cm, maximum 3000 rpm
#   pylabrobot/agilent/vspin/access2.py: Access2Driver(device_id), setup(), load(teachpoint), unload(teachpoint)
# Port box: the FTDI id of the centrifuge, or "<centrifuge id>,<loader id>" for an Access2
# (list ids with: python -m pylibftdi.examples.list_devices). Empty = first FTDI device.
class AgilentVSpinDriver:
    """Agilent VSpin / VSpin Access2 centrifuge."""

    def __init__(self, port: str = None):
        ids = [s.strip() for s in (port or "").split(",")]
        self.port = ids[0] or None
        self.loader_id = ids[1] if len(ids) > 1 and ids[1] else None
        self.vspin = None
        self.loader = None
        self._runner = None
        self.connected = False
        self.model = ""
        self.has_loader = False
        self.serial_num = ""
        self.speed_rpm = None
        self.seconds = None
        self.last_error = ""

    def _fail(self, msg: str):
        self.last_error = msg
        return False

    def _run(self, coro, timeout: float = 300):
        """(True, result) when the library call finished, (False, None) with last_error otherwise."""
        try:
            return True, self._runner.run(coro, timeout)
        except Exception as e:
            self.last_error = f"{type(e).__name__}: {e}"
            return False, None

    def connect(self) -> Tuple[bool, str]:
        try:
            from pylabrobot.agilent.vspin import VSpin, Access2Driver
        except Exception as e:
            return False, ("VSpin needs PyLabRobot from GitHub (pylabrobot.agilent.vspin) and pylibftdi: "
                           f"{type(e).__name__}: {e}")
        self._runner = _AsyncRunner()
        try:
            self.vspin = VSpin(name="vspin", device_id=self.port)
            self._runner.run(self.vspin.setup(), 300)          # opens USB and homes the rotor
        except Exception as e:
            self._runner.close()
            self._runner = self.vspin = None
            return False, f"VSpin connection error: {type(e).__name__}: {e}"
        self.model, self.connected = "VSpin", True
        note = ""
        if self.loader_id:
            try:
                self.loader = Access2Driver(device_id=self.loader_id)
                self._runner.run(self.loader.setup(), 300)
                self.has_loader, self.model = True, "VSpin Access2"
            except Exception as e:
                self.loader = None
                note = f"; Access2 loader failed: {type(e).__name__}: {e}"
        return True, f"Agilent {self.model} set up and homed{note}"

    def disconnect(self):
        if self._runner is not None:
            for dev in (self.loader, self.vspin):
                if dev is not None:
                    self._run(dev.stop(), 60)
            self._runner.close()
        self._runner = self.vspin = self.loader = None
        self.connected = self.has_loader = False

    def set_speed(self, rpm: int):
        if not self.connected:
            return self._fail("not connected")
        if not 1 <= rpm <= 3000:
            return self._fail("VSpin: speed must be 1-3000 rpm")
        self.speed_rpm = int(rpm)
        return True

    def set_time(self, seconds: int):
        if not self.connected:
            return self._fail("not connected")
        if seconds < 1:
            return self._fail("VSpin: time must be at least 1 s")
        self.seconds = int(seconds)
        return True

    def start(self):
        """Run one spin; returns when the run has finished (stop() can interrupt it from another thread)."""
        if not self.connected:
            return self._fail("not connected")
        if not self.speed_rpm or not self.seconds:
            return self._fail("VSpin: set speed and time first")
        g = min(1000.0, 1.118e-5 * 10.0 * self.speed_rpm ** 2)     # 3000 rpm is capped at the library's 1000 g
        if g < 1:
            return self._fail("VSpin: below 1 g - raise the speed")
        return self._run(self.vspin.spin(g=g, duration=self.seconds), self.seconds + 600)[0]

    def _simple(self, method: str, timeout: float = 120) -> bool:
        if not self.connected:
            return self._fail("not connected")
        return self._run(getattr(self.vspin, method)(), timeout)[0]

    def stop(self):
        return self._simple("stop_spin", 600)

    def open_lid(self):
        return self._simple("open_door")

    def close_lid(self):
        return self._simple("close_door")

    def get_status(self) -> Dict:
        if not self.connected:
            return {}
        ok1, door_open = self._run(self.vspin.request_door_open(), 30)
        ok2, rpm = self._run(self.vspin.request_tachometer(), 30)
        if not (ok1 and ok2):
            return {}
        return {'running': abs(rpm) > 1, 'current_rpm': int(abs(rpm)), 'lid_closed': not door_open}

    def _transfer(self, what: str, position: int) -> bool:
        if not self.connected or not self.has_loader:
            return self._fail("no Access2 loader connected (enter '<centrifuge id>,<loader id>' in Port/IP)")
        if position not in (1, 2):
            return self._fail("VSpin: position is the bucket, 1 or 2")
        from pylabrobot.agilent.vspin import _access2_protocol as a2
        if not self._simple(f"go_to_bucket{position}", 180):
            return False
        teachpoint = a2.TEACHPOINT_BUCKET_1 if position == 1 else a2.TEACHPOINT_BUCKET_2
        return self._run(getattr(self.loader, what)(teachpoint), 300)[0]

    def load_plate(self, position: int):
        return self._transfer("load", position)

    def unload_plate(self, position: int):
        return self._transfer("unload", position)


# ----------------------------------------------------------------------------
# 7. BROOKS PRECISEFLEX PF400 / PF3400 ROBOTIC ARM
# ----------------------------------------------------------------------------
# Source: PyLabRobot (MIT), https://github.com/PyLabRobot/pylabrobot
#   pylabrobot/brooks/precise_flex/driver/master.py: TCP port 10100; one command per line ending LF; reply
#     "<code> <data>", code 0 = success; "mode 0", "hp <0|1> <timeout>", "attach <0|1>", "home", "exit"
#   pylabrobot/brooks/precise_flex/driver/features/arm.py: "state" (0, 1, 10 = not moving), "wherej",
#     "halt", "movetosafe", "Speed <profile> <pct>"
#   pylabrobot 0.2.2 (PyPI) arms/precise_flex/precise_flex_backend.py: "wherec" (x y z yaw pitch roll config),
#     "moveC <profile> x y z yaw pitch roll [config|0x1000]", "Accel <profile> <pct>", "GripOpenPos <w>",
#     "gripper 1", "GripClosePos <w>", "gripper 2"
class BrooksPreciseFlexDriver:
    """Brooks PreciseFlex PF400 / PF3400 arm (TCS over TCP).

    Commands checked against PyLabRobot (MIT) v0.2.1, pylabrobot/arms/precise_flex/precise_flex_backend.py, and
    its current pylabrobot/brooks/precise_flex/ (port 10100, "state" values 0/1/10 = not moving):
    https://github.com/PyLabRobot/pylabrobot
    """

    PROFILE = 1

    def __init__(self, ip: str = None, port: int = 10100):
        self.ip = ip
        self.port = port
        self.socket = None
        self.connected = False
        self.enabled = False
        self.model = ""
        self.serial = ""
        self.firmware = ""
        self.position = None
        self.open_width = None
        self.last_error = ""
        self._buffer = b""
        self._lock = threading.RLock()

    def _fail(self, msg: str):
        self.last_error = msg
        return False

    def _exchange(self, cmd: str, timeout: float = 30.0) -> Optional[str]:
        """Data of a successful ("0 ...") reply, else None with last_error."""
        if self.socket is None:
            self.last_error = "not connected"
            return None
        with self._lock:
            try:
                self.socket.settimeout(timeout)
                self.socket.sendall(f"{cmd}\n".encode('ascii'))
                while b"\n" not in self._buffer:
                    chunk = self.socket.recv(1024)
                    if not chunk:
                        raise ConnectionError("connection closed")
                    self._buffer += chunk
                line, _, self._buffer = self._buffer.partition(b"\n")
            except Exception as e:
                self.last_error = f"'{cmd}': {type(e).__name__}: {e}"
                # a late reply would be read as the answer to the next command: drop the link
                self.disconnect(say_exit=False)
                return None
        code, _, data = line.decode('ascii', 'replace').strip().partition(" ")
        if code != "0":
            self.last_error = f"'{cmd}' -> {code} {data}".strip()
            return None
        return data

    def send_command(self, cmd: str, timeout: float = 30.0) -> Optional[str]:
        if not self.connected:
            self.last_error = "not connected"
            return None
        return self._exchange(cmd, timeout)

    def _ok(self, cmd: str, timeout: float = 30.0) -> bool:
        return self.send_command(cmd, timeout) is not None

    def connect(self) -> Tuple[bool, str]:
        """Open the socket and set PC response mode. Powers nothing and moves nothing."""
        import socket
        if not self.ip:
            return False, "IP address required"
        try:
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.socket.settimeout(5)
            self.socket.connect((self.ip, self.port))
        except Exception as e:
            self.socket = None
            return False, f"Connection error: {str(e)}"
        self._buffer = b""
        if self._exchange("mode 0", 5) is None:
            err = self.last_error
            self.disconnect()
            return False, f"PreciseFlex: no valid reply at {self.ip}:{self.port} - {err}"
        self.model = "PreciseFlex"
        self.connected = True
        return True, f"PreciseFlex controller answered at {self.ip}:{self.port} (arm power is off until enable())"

    def disconnect(self, say_exit: bool = True):
        if self.socket:
            try:
                if say_exit and self.connected:
                    self.socket.sendall(b"exit\n")
                self.socket.close()
            except Exception:
                pass
        self.socket = None
        self.connected = self.enabled = False

    def enable(self) -> bool:
        """High power on and attach the robot (required before any motion)."""
        if not (self._ok("hp 1 20", 30) and self._ok("attach 1")):
            return False
        self.enabled = True
        return True

    def disable(self) -> bool:
        ok = self._ok("attach 0") and self._ok("hp 0")
        if ok:
            self.enabled = False
        return ok

    def _wait_stopped(self, timeout: float = 60.0) -> bool:
        deadline, stopped = time.time() + timeout, 0
        while time.time() < deadline:
            state = self.send_command("state")
            if state is None:
                return False
            stopped = stopped + 1 if state in ("0", "1", "10") else 0
            if stopped == 2:
                return True
            time.sleep(0.05)
        return self._fail(f"motion did not stop within {timeout:.0f} s")

    def home(self):
        return (self.enabled or self.enable()) and self._ok("home", 120)

    def _where(self) -> Optional[List[float]]:
        data = self.send_command("wherec")
        if data is None:
            return None
        parts = data.split()
        try:
            if len(parts) != 7:
                raise ValueError
            return [float(v) for v in parts[:6]] + [int(parts[6])]
        except ValueError:
            self.last_error = f"wherec -> {data!r}"
            return None

    def _move(self, pose: List[float], speed: float) -> bool:
        if speed and not self.set_speed(speed):
            return False
        cmd = f"moveC {self.PROFILE} " + " ".join(f"{v}" for v in pose[:6])
        if pose[6] in (1, 2):
            cmd += f" {pose[6] | 0x1000}"       # keep the elbow side, wrist within +-180 degrees
        return self._ok(cmd) and self._wait_stopped()

    def move_to(self, x: float, y: float, z: float, speed: float = None):
        """Move the tool to x, y, z (mm), keeping the current orientation."""
        if not (self.enabled or self.enable()):
            return False
        here = self._where()
        return here is not None and self._move([x, y, z] + here[3:], speed)

    def move_relative(self, dx: float, dy: float, dz: float, speed: float = None):
        if not (self.enabled or self.enable()):
            return False
        here = self._where()
        return here is not None and self._move([here[0] + dx, here[1] + dy, here[2] + dz] + here[3:], speed)

    def get_position(self) -> Optional[List[float]]:
        """[x, y, z, yaw] or None (never a stale or zero position)."""
        here = self._where()
        if here is None:
            return None
        self.position = here[:4]
        return list(self.position)

    def set_speed(self, speed: float):
        """Profile speed in percent."""
        return self._ok(f"Speed {self.PROFILE} {speed}")

    def set_acceleration(self, accel: float):
        """Profile acceleration in percent."""
        return self._ok(f"Accel {self.PROFILE} {accel}")

    def gripper_width(self, width: float):
        """Width used by the next gripper_open / gripper_close."""
        self.open_width = width
        return True

    def _grip(self, position_command: str, gripper: int) -> bool:
        if self.open_width is None:
            return self._fail("PreciseFlex: set the gripper width first")
        if not (self.enabled or self.enable()):
            return False
        return self._ok(f"{position_command} {self.open_width}") and self._ok(f"gripper {gripper}")

    def gripper_open(self):
        return self._grip("GripOpenPos", 1)

    def gripper_close(self):
        return self._grip("GripClosePos", 2)

    def wait(self, seconds: float):
        time.sleep(seconds)
        return True

    def get_status(self) -> Dict:
        state = self.send_command("state")
        if state is None:
            return {}
        return {'position': self.get_position(), 'moving': state not in ("0", "1", "10"), 'state': state}

    def emergency_stop(self):
        """Stop the current motion (firmware halt). This is not a substitute for the hardware E-stop."""
        return self._ok("halt", 5)

    def resume(self):
        return self._fail("PreciseFlex: there is no resume command; send the move again")


# ----------------------------------------------------------------------------
# 8. ASI STAGE CONTROLLER (MS-2000, Tiger)
# ----------------------------------------------------------------------------
# Source: Applied Scientific Instrumentation, "Serial Commands" (all serial commands, Command Directory and
#   "Command Syntax"/"Reply Syntax"/"A Note Regarding Units"): https://asiimaging.com/docs/all_serial_commands
#   Serial settings: ASI "RS-232 Communication" https://asiimaging.com/docs/tech_note_rs232_comm
#   (8 data bits, no parity; MS-2000 baud set by DIP switch, default 9600; Tiger always 115200).
# Commands used (all end with <CR>; replies end with <CR><LF>; success reply starts with ":A", errors ":N-<code>"):
#   VERSION            -> ":A Version: USB-9.2m"          (read only)
#   WHO                -> ":A ASI-MS2000-XYFR-Z1R-USB"    (read only)
#   UM X? Y? Z?        -> unit multiplier, units per mm (default 10000 = 0.1 um)   (read only)
#   WHERE X            -> ":A 1234.5" in axis units
#   MOVE X=<units>     absolute move, ":A" = command accepted, NOT finished; "/" (STATUS shortcut) returns N when idle, B when busy
#   MOVREL X=<units>   relative move
#   SPEED X=<mm/s>     HOME X Y Z (moves toward the limit switch, see doc)   HALT   JOYSTICK X+ / X-
class ASIStageDriver:
    """ASI MS-2000 / LS-50 (and Tiger) stage driver, from the ASI serial command documentation."""

    BAUD_CANDIDATES = (9600, 115200, 19200, 28800)    # MS-2000 DIP switch settings

    def __init__(self, port: str = None, baudrate: int = None):
        self.port = port
        self.baudrate = baudrate
        self.serial = None
        self.connected = False
        self.model = ""
        self.firmware = ""
        self.axes = ['X', 'Y', 'Z']
        self.units_per_um: Dict[str, float] = {}   # read from UM at connect, never assumed
        self.last_error = ""

    # -- low level -------------------------------------------------------------
    def _txrx(self, cmd: str) -> str:
        """Send one command and return its one-line reply ('' if none came)."""
        _flush_input(self.serial)
        self.serial.write(f"{cmd}\r".encode('ascii'))
        return _read_reply(self.serial, b'\n')

    def send_command(self, cmd: str) -> str:
        if not self.connected:
            return ""
        try:
            return self._txrx(cmd)
        except Exception as e:
            self.last_error = f"serial error: {e}"
            return ""

    def _ok(self, cmd: str) -> bool:
        reply = self.send_command(cmd)
        if reply.startswith(":A"):
            return True
        self.last_error = f"'{cmd}' -> {reply!r}" if reply else f"'{cmd}': no reply"
        return False

    # -- connection ------------------------------------------------------------
    def connect(self) -> Tuple[bool, str]:
        if not DEPS['pyserial']:
            return False, "pyserial not installed"
        try:
            if not self.port:
                from serial.tools import list_ports as _list_ports
                for p in _list_ports.comports():
                    desc = (p.description or "").lower()
                    if re.search(r'\basi\b', desc) or 'ms2000' in desc or 'ms-2000' in desc:
                        self.port = p.device
                        break
            if not self.port:
                return False, "No ASI controller found - enter the serial port"
            bauds = (self.baudrate,) if self.baudrate else self.BAUD_CANDIDATES
            reply = ""
            for baud in bauds:
                self.serial = serial.Serial(port=self.port, baudrate=baud, bytesize=8, parity='N',
                                            stopbits=1, timeout=1)
                self.connected = True
                reply = self.send_command("VERSION")
                if reply.startswith(":A"):
                    self.baudrate = baud
                    break
                self.connected = False
                self.serial.close()
                self.serial = None
            if not reply.startswith(":A"):
                return False, (f"ASI: no valid reply to VERSION on {self.port} at {', '.join(map(str, bauds))} baud")
            self.firmware = reply[2:].strip()
            who = self.send_command("WHO")
            self.model = who[2:].strip() if who.startswith(":A") else ""
            # unit multiplier per axis: units = UM x (mm)  ->  units per um = UM / 1000
            self.units_per_um = {}
            for ax in ['X', 'Y', 'Z']:
                r = self.send_command(f"UM {ax}?")
                m = re.search(rf'{ax}\s*=\s*(-?\d+(?:\.\d+)?)', r) if r.startswith(":A") or r.startswith(ax) else None
                if m and float(m.group(1)) != 0:
                    self.units_per_um[ax] = abs(float(m.group(1))) / 1000.0
            self.axes = [a for a in ['X', 'Y', 'Z'] if a in self.units_per_um]
            if not self.axes:
                self.connected = False
                self.serial.close()
                return False, "ASI: controller answered VERSION but UM (unit multiplier) could not be read"
            return True, f"Connected to ASI {self.model or 'controller'} {self.firmware} ({self.baudrate} baud)"
        except Exception as e:
            self.connected = False
            return False, f"Connection error: {str(e)}"

    def disconnect(self):
        if self.serial and self.serial.is_open:
            self.serial.close()
        self.connected = False

    # -- motion ----------------------------------------------------------------
    def _axis_ok(self, axis: str) -> bool:
        if not self.connected:
            self.last_error = "not connected"
            return False
        if axis.upper() not in self.axes:
            self.last_error = f"axis {axis} not available on this controller"
            return False
        return True

    def move_absolute(self, axis: str, position: float) -> bool:
        """Move axis to an absolute position in micrometres. True = controller accepted the command."""
        if not self._axis_ok(axis):
            return False
        a = axis.upper()
        return self._ok(f"MOVE {a}={position * self.units_per_um[a]:.1f}")

    def move_relative(self, axis: str, distance: float) -> bool:
        if not self._axis_ok(axis):
            return False
        a = axis.upper()
        return self._ok(f"MOVREL {a}={distance * self.units_per_um[a]:.1f}")

    def get_position(self, axis: str = None) -> Union[float, Dict, None]:
        """Position in micrometres. None (never 0) if the controller did not give a valid number."""
        if not self.connected:
            return None
        if axis:
            a = axis.upper()
            if a not in self.axes:
                self.last_error = f"axis {axis} not available"
                return None
            r = self.send_command(f"WHERE {a}")
            m = re.match(r'^:A\s+(?:[A-Z]\s*=\s*)?(-?\d+(?:\.\d+)?)\s*$', r)
            if not m:
                self.last_error = f"WHERE {a} -> {r!r}" if r else f"WHERE {a}: no reply"
                return None
            return float(m.group(1)) / self.units_per_um[a]
        positions = {}
        for a in self.axes:
            v = self.get_position(a)
            if v is None:
                return None
            positions[a] = v
        return positions

    def set_speed(self, axis: str, speed: float) -> bool:
        """Set axis speed, speed given in micrometres per second (the ASI command takes mm/s)."""
        if not self._axis_ok(axis) or speed <= 0:
            return False
        return self._ok(f"SPEED {axis.upper()}={speed / 1000.0:.6f}")

    def home(self, axis: str = None) -> bool:
        """ASI HOME: drives the axis toward its HOME position (default far past the positive limit; it stops at the
        limit switch). This is not the HOME button, which goes to zero."""
        if not self.connected:
            return False
        axes = [axis.upper()] if axis else list(self.axes)
        if any(a not in self.axes for a in axes):
            self.last_error = "unknown axis"
            return False
        return self._ok("HOME " + " ".join(axes))

    def stop(self) -> bool:
        # HALT during a commanded move answers ":N-21" (https://asiimaging.com/docs/commands/halt)
        return self._ok("HALT") or self.last_error == "'HALT' -> ':N-21'"

    def set_joystick(self, enabled: bool) -> bool:
        sign = "+" if enabled else "-"
        return self._ok("JOYSTICK " + " ".join(f"{a}{sign}" for a in self.axes))

    def wait_for_stop(self, timeout: float = 60.0) -> bool:
        """Poll STATUS ('/'): 'N' = not busy. False on timeout or on an unreadable reply."""
        deadline = time.time() + timeout
        while time.time() < deadline:
            r = self.send_command("/")
            if r.startswith("N"):
                return True
            if not r.startswith("B"):
                self.last_error = f"STATUS -> {r!r}" if r else "STATUS: no reply"
                return False
            time.sleep(0.1)
        self.last_error = "timed out waiting for the move to finish"
        return False


# ----------------------------------------------------------------------------
# 9. PRIOR STAGE CONTROLLER (ProScan III)
# ----------------------------------------------------------------------------
# Source: Prior Scientific, "ProScan III Universal Microscope Automation Controller Manual", Version V 1.16,
#   section 4 "Software commands" (4.1-4.3 General/Stage commands, 4.4 Z-axis commands, 4.13 error codes):
#   https://www.prior.com/wp-content/uploads/2026/08/ProScanIII_EN_UK_Manual.pdf
#   (the older URL .../Content/Downloads/ProScanIII_EN_UK_Manual.pdf returned HTTP 404 on 2026-12-28; the same manual
#    is linked from https://www.prior.com/technical-support/downloads/quickstart-guides-and-operating-manuals/ )
# Serial: 9600 baud default (ports also accept 19200/38400/115200 after BAUD), commands and replies end with <CR>.
#   VERSION -> ddd (3 figures, e.g. 100)   DATE -> controller text   RES,X / RES,Y / RES,Z -> resolution in microns
#   P -> "x,y,z" absolute position in user units   G,x,y[,z] -> absolute move   GR,x,y[,z] -> relative move
#   GZ,z -> absolute Z   Movement commands answer "R" at the END of the move; "E,n" = error (see table 4.13)
#   I -> controlled stop (queue emptied)   K -> immediate stop (position may be lost)   $ -> motion status (0 idle)
#   SMS,n,u -> maximum stage speed n microns per second
# User units: 1 um per unit for X/Y by default, but the manual says Z defaults to 0.1 um, so units are read with RES.
class PriorStageDriver:
    """Prior ProScan III stage driver. NanoScanZ uses a command set that is not in the ProScan manual."""

    def __init__(self, port: str = None):
        self.port = port
        self.serial = None
        self.connected = False
        self.model = ""
        self.firmware = ""
        self.res_um: Dict[str, float] = {}      # microns per user unit, read at connect, never assumed
        self.last_error = ""

    # -- low level -------------------------------------------------------------
    def _txrx(self, cmd: str, timeout: float = 2.0) -> str:
        _flush_input(self.serial)
        self.serial.timeout = timeout
        self.serial.write(f"{cmd}\r".encode('ascii'))
        return _read_reply(self.serial, b'\r')

    def send_command(self, cmd: str, timeout: float = 2.0) -> str:
        if not self.connected:
            return ""
        try:
            return self._txrx(cmd, timeout)
        except Exception as e:
            self.last_error = f"serial error: {e}"
            return ""

    def _expect_r(self, cmd: str, timeout: float) -> bool:
        """Movement / set commands: 'R' when the move has ended. 'E,n' is an error."""
        r = self.send_command(cmd, timeout)
        if r == "R":
            return True
        self.last_error = f"'{cmd}' -> {r!r}" if r else f"'{cmd}': no reply within {timeout:.0f} s"
        return False

    # -- connection ------------------------------------------------------------
    def connect(self) -> Tuple[bool, str]:
        if not DEPS['pyserial']:
            return False, "pyserial not installed"
        try:
            if not self.port:
                from serial.tools import list_ports as _list_ports
                for p in _list_ports.comports():
                    desc = (p.description or "").lower()
                    if 'proscan' in desc or re.search(r'\bprior\b', desc):
                        self.port = p.device
                        break
            if not self.port:
                return False, "No Prior controller found - enter the serial port"
            self.serial = serial.Serial(port=self.port, baudrate=9600, bytesize=8, parity='N',
                                        stopbits=1, timeout=2)
            self.connected = True
            ver = self.send_command("VERSION")
            if not re.fullmatch(r'\d{3,}', ver or ""):
                self.connected = False
                self.serial.close()
                return False, f"Prior: no valid reply to VERSION on {self.port} (got {ver!r})"
            self.firmware = ver
            date = self.send_command("DATE")
            self.model = "ProScan III" if 'ProScan' in date else (date or "Prior controller")
            for ax in ('X', 'Y', 'Z'):
                r = self.send_command(f"RES,{ax}")
                try:
                    v = float(r)
                except ValueError:
                    v = 0.0
                if v > 0:
                    self.res_um[ax] = v
            if 'X' not in self.res_um or 'Y' not in self.res_um:
                self.connected = False
                self.serial.close()
                return False, "Prior: controller answered VERSION but the X/Y resolution (RES) could not be read"
            return True, f"Connected to Prior {self.model}, firmware {self.firmware}"
        except Exception as e:
            self.connected = False
            return False, f"Connection error: {str(e)}"

    def disconnect(self):
        if self.serial and self.serial.is_open:
            self.serial.close()
        self.connected = False

    # -- helpers ---------------------------------------------------------------
    def _units(self, axis: str, um: float) -> Optional[int]:
        res = self.res_um.get(axis)
        if not res:
            self.last_error = f"resolution of axis {axis} unknown"
            return None
        return int(round(um / res))

    # -- motion ----------------------------------------------------------------
    def move_xy(self, x: float, y: float) -> bool:
        """Absolute X,Y move in micrometres (G). True only when the controller reports the end of move ('R')."""
        if not self.connected:
            return False
        xu, yu = self._units('X', x), self._units('Y', y)
        if xu is None or yu is None:
            return False
        return self._expect_r(f"G,{xu},{yu}", 60)

    def move_z(self, z: float) -> bool:
        if not self.connected:
            return False
        zu = self._units('Z', z)
        if zu is None:
            return False
        return self._expect_r(f"GZ,{zu}", 60)

    def move_relative(self, dx: float = 0.0, dy: float = 0.0, dz: float = 0.0) -> bool:
        """Relative move (GR) in micrometres."""
        if not self.connected:
            return False
        xu, yu = self._units('X', dx), self._units('Y', dy)
        if xu is None or yu is None:
            return False
        if dz:
            zu = self._units('Z', dz)
            if zu is None:
                return False
            return self._expect_r(f"GR,{xu},{yu},{zu}", 60)
        return self._expect_r(f"GR,{xu},{yu}", 60)

    def get_position(self) -> Optional[Tuple[float, float, Optional[float]]]:
        """(x, y, z) in micrometres, z None if the controller sends only two values.
        Returns None - never (0,0,0) - when the reply is missing or not numeric."""
        if not self.connected:
            return None
        r = self.send_command("P")
        parts = [p.strip() for p in r.split(',')] if r else []
        try:
            vals = [float(p) for p in parts]
        except ValueError:
            vals = []
        if len(vals) not in (2, 3) or r.startswith('E'):
            self.last_error = f"P -> {r!r}" if r else "P: no reply"
            return None
        x = vals[0] * self.res_um['X']
        y = vals[1] * self.res_um['Y']
        z = vals[2] * self.res_um['Z'] if len(vals) == 3 and 'Z' in self.res_um else None
        return (x, y, z)

    def home(self) -> bool:
        """No verified safe 'home': H is the joystick-disable command, SIS redefines the origin, M goes to 0,0,0."""
        self.last_error = ("Prior: home is not implemented - ProScan has no plain home command "
                           "(SIS re-indexes the stage; use go_to_zero() for the stored 0,0,0)")
        return False

    def go_to_zero(self) -> bool:
        """M: moves stage and focus to zero (0,0,0)."""
        return self.connected and self._expect_r("M", 120)

    def set_speed(self, speed: float) -> bool:
        """Maximum stage speed in micrometres per second (SMS,n,u)."""
        if not self.connected or speed < 1:
            return False
        return self.send_command(f"SMS,{int(round(speed))},u") == "0"

    def stop(self) -> bool:
        """I: stops movement in a controlled way and empties the queue."""
        return self.connected and self._expect_r("I", 5)

    def emergency_stop(self) -> bool:
        """K: immediate stop; controller and mechanical position may no longer agree."""
        return self.connected and self._expect_r("K", 5)

    def wait_for_stop(self, timeout: float = 60.0) -> bool:
        deadline = time.time() + timeout
        while time.time() < deadline:
            r = self.send_command("$")
            if r == "0":
                return True
            if not r.isdigit():
                self.last_error = f"$ -> {r!r}" if r else "$: no reply"
                return False
            time.sleep(0.1)
        self.last_error = "timed out waiting for the move to finish"
        return False


# ----------------------------------------------------------------------------
# 10. MARZHAUSER STAGE CONTROLLER (SCAN IM, SCAN Plus)
# ----------------------------------------------------------------------------
class MarzhauserStageDriver:
    """Märzhäuser SCAN stage on a TANGO controller."""

    # Source: Micro-Manager device adapter "Marzhauser" (Märzhäuser SensoTech TANGO controller driver, LGPL),
    #   https://github.com/micro-manager/mmCoreAndDevices/blob/main/DeviceAdapters/Marzhauser/Marzhauser.cpp
    #   CR terminates commands and replies; "?version" contains "TANGO"; "!autostatus 0"; "?det";
    #   "!dim 1 1" (um); "?pos"; "!moa x y"; "!mor dx dy"; "!moa z v" / "!mor z d" / "?pos z"; "?err" (0 = ok);
    #   "?statusaxis" ('M' = moving); "!cal x" / "!cal y" (home); "a x" / "a y" (stop); "!vel x v".
    #   The adapter leaves the baud rate to the port setup, so the usual rates are tried with "?version".
    BAUDS = (57600, 9600, 115200, 38400, 19200)

    def __init__(self, port: str = None):
        self.port = port
        self.serial = None
        self.connected = False
        self.model = ""
        self.has_z = False
        self.last_error = ""

    def _fail(self, msg: str):
        self.last_error = msg
        return False

    def _send(self, cmd: str):
        self.serial.write(f"{cmd}\r".encode('ascii'))

    def _query(self, cmd: str) -> str:
        _flush_input(self.serial)
        self._send(cmd)
        return _read_reply(self.serial, b'\r')

    def connect(self) -> Tuple[bool, str]:
        if not DEPS['pyserial']:
            return False, "pyserial not installed"
        try:
            if not self.port:
                from serial.tools import list_ports as _list_ports
                for p in _list_ports.comports():
                    desc = p.description.lower()
                    if 'marzhauser' in desc or 'märzhäuser' in desc or 'tango' in desc:
                        self.port = p.device
                        break
            if not self.port:
                return False, "No Märzhäuser controller found - enter the serial port"
            for baud in self.BAUDS:
                self.serial = serial.Serial(port=self.port, baudrate=baud, bytesize=8, parity='N',
                                            stopbits=1, timeout=1)
                self._send("")                      # clear the controller's receive buffer
                time.sleep(0.01)
                version = self._query("?version")
                if "TANGO" in version:
                    break
                self.serial.close()
            else:
                return False, f"Märzhäuser: no TANGO reply to ?version on {self.port}"
            self._send("!autostatus 0")
            if not self._query("?det"):
                self.serial.close()
                return False, "Märzhäuser: no reply to ?det"
            self._send("!dim z 1")
            try:
                float(self._query("?pos z"))
                self.has_z = True
            except ValueError:
                self.has_z = False
            self.model = version
            self.connected = True
            return True, f"Märzhäuser {version} on {self.port}" + ("" if self.has_z else " (no Z axis reported)")
        except Exception as e:
            return False, f"Connection error: {str(e)}"

    def disconnect(self):
        if self.serial and self.serial.is_open:
            self.serial.close()
        self.connected = False

    def _check_err(self, cmd: str) -> bool:
        reply = self._query("?err")
        if reply.split() and reply.split()[0] == "0":
            return True
        return self._fail(f"'{cmd}': ?err -> {reply!r}" if reply else f"'{cmd}': no reply to ?err")

    def _axis_command(self, verb: str, x, y, z) -> bool:
        if not self.connected:
            return self._fail("not connected")
        self._send("!dim 1 1")
        cmd = f"!{verb} {x} {y}"
        self._send(cmd)
        if not self._check_err(cmd):
            return False
        if z is not None and self.has_z:
            self._send("!dim z 1")
            cmd = f"!{verb} z {z}"
            self._send(cmd)
            if not self._check_err(cmd):
                return False
        return True

    def move_absolute(self, x: float, y: float, z: float = None):
        """Start an absolute move in um (True = accepted by the controller)."""
        return self._axis_command("moa", x, y, z)

    def move_relative(self, dx: float, dy: float, dz: float = None):
        return self._axis_command("mor", dx, dy, dz)

    def is_busy(self) -> Optional[bool]:
        reply = self._query("?statusaxis") if self.connected else ""
        return None if not reply else 'M' in reply[:2]

    def wait_for_stop(self, timeout: float = 60.0) -> bool:
        deadline = time.time() + timeout
        while time.time() < deadline:
            busy = self.is_busy()
            if busy is None:
                return self._fail("no reply to ?statusaxis")
            if not busy:
                return True
            time.sleep(0.1)
        return self._fail("axis still moving")

    def get_position(self) -> Optional[Dict]:
        """Current position in um, or None (never an empty or zero position)."""
        if not self.connected:
            return None
        self._send("!dim 1 1")
        response = self._query("?pos")
        try:
            parts = response.split()
            pos = {'X': float(parts[0]), 'Y': float(parts[1])}
            if self.has_z:
                self._send("!dim z 1")
                response = self._query("?pos z")
                pos['Z'] = float(response)
            return pos
        except (ValueError, IndexError):
            self.last_error = f"?pos -> {response!r}" if response else "?pos: no reply"
            return None

    def home(self):
        """Calibrate X and Y (drives to the limit switches). Z is not moved."""
        if not self.connected:
            return self._fail("not connected")
        self._send("!cal x")
        self._send("!cal y")
        return self.wait_for_stop(60) and self._check_err("!cal")

    def stop(self):
        if not self.connected:
            return False
        self._send("a x")
        self._send("a y")
        return True

    def set_speed(self, speed: float):
        """X and Y velocity in the controller's mm/s (dimension 9)."""
        if not self.connected:
            return self._fail("not connected")
        for axis in ("x", "y"):
            self._send(f"!dim {axis} 9")
            self._send(f"!vel {axis} {speed}")
            if not self._check_err(f"!vel {axis}"):
                return False
        return True


# ----------------------------------------------------------------------------
# 11. SUTTER FILTER WHEEL (Lambda 10-3, Lambda XL)
# ----------------------------------------------------------------------------
# Source: Micro-Manager device adapter "SutterLambda" (UCSF, BSD),
#   https://github.com/micro-manager/mmCoreAndDevices/blob/main/DeviceAdapters/SutterLambda/SutterLambda.cpp
#   9600 baud 8N1 (USB: 128000, https://micro-manager.org/SutterLambda); single bytes. 238 = go on line (echoed);
#   253 = controller type (echo, then text such as "10-3..." or "SC", CR); 204 = status (echo, data, CR);
#   wheel command = speed(0-7)*16 + position(0-9), +128 for wheel B, 252 prefix for wheel C; the controller
#   echoes the command (or the position) and sends CR when done; shutter A 170 open / 172 close
#   (the echo may be inverted), shutter B 186 / 188.
#   The adapter names 10-2, 10-3 and SC; Lambda XL is not named there and uses the same bytes here.
class SutterFilterWheelDriver:
    """Sutter Lambda 10-3 / Lambda XL filter wheel controller."""

    def __init__(self, port: str = None, wheel: str = "A"):
        self.port = port
        self.serial = None
        self.connected = False
        self.model = ""
        self.num_positions = 10
        self.wheel = wheel
        self.speed = 3              # adapter default
        self.last_error = ""

    def _fail(self, msg: str):
        self.last_error = msg
        return False

    def _bytes(self, data: bytes, timeout: float = 2.0) -> bytes:
        """Write, then read up to the terminating CR (b'' or partial data on timeout)."""
        _flush_input(self.serial)
        self.serial.timeout = timeout
        self.serial.write(data)
        return self.serial.read_until(b"\r")

    def connect(self) -> Tuple[bool, str]:
        if not DEPS['pyserial']:
            return False, "pyserial not installed"
        try:
            if not self.port:
                from serial.tools import list_ports as _list_ports
                for p in _list_ports.comports():
                    desc = p.description.lower()
                    if 'sutter' in desc or 'lambda' in desc:
                        self.port = p.device
                        break
            if not self.port:
                return False, "No Sutter filter wheel found - enter the serial port"
            for baud in (9600, 128000):
                self.serial = serial.Serial(port=self.port, baudrate=baud, bytesize=8, parity='N',
                                            stopbits=1, timeout=0.5)
                _flush_input(self.serial)
                self.serial.write(bytes([238]))
                online = self.serial.read(1) == bytes([238])
                reply = self._bytes(bytes([253]), 1.0)
                if reply[:1] == bytes([253]) or online:
                    break
                self.serial.close()
            else:
                return False, f"Sutter: no echo from a Lambda controller on {self.port}"
            text = reply[1:].decode('ascii', 'replace').strip() if reply[:1] == bytes([253]) else ""
            self.model = f"Lambda {text}" if text else "Lambda (type not reported; 10-2 compatible)"
            self.serial.write(bytes([238]))
            self.connected = True
            return True, f"Sutter {self.model} answered on {self.port}"
        except Exception as e:
            return False, f"Connection error: {str(e)}"

    def disconnect(self):
        if self.serial and self.serial.is_open:
            self.serial.close()
        self.connected = False

    def _command(self, data: bytes, echoes: bytes, timeout: float = 5.0) -> bool:
        if not self.connected:
            return self._fail("not connected")
        try:
            reply = self._bytes(data, timeout)
        except Exception as e:
            return self._fail(f"serial error: {e}")
        if reply.endswith(b"\r") and any(b in reply[:-1] for b in echoes):
            return True
        return self._fail(f"Sutter: command {data.hex()} -> {reply.hex() or 'no reply'}")

    def set_position(self, position: int):
        """Positions are 1-10 here; the controller numbers them 0-9."""
        if not self.connected or not 1 <= position <= self.num_positions:
            return self._fail("not connected or position outside 1-10")
        pos = position - 1
        byte = self.speed * 16 + pos + (128 if self.wheel == "B" else 0)
        data = bytes([252, byte]) if self.wheel == "C" else bytes([byte])
        return self._command(data, bytes([byte, pos]))

    def get_position(self) -> Optional[int]:
        """Position 1-10 from Status (204), Lambda 10-3 only. Source: "Lambda 10-3 Operation Manual" Rev. 3.04B,
        table 5-7 (https://www.sutter.com/manuals/LB10-3_OpMan.pdf): echo, wheel A byte, wheel B byte,
        252 + wheel C byte, shutter bytes, CR; position is the low nibble."""
        if not self.connected or "10-3" not in self.model:
            self.last_error = "Sutter Lambda: position read-back is only implemented for the 10-3"
            return None
        try:
            reply = self._bytes(bytes([204]), 2.0)
            if reply[:1] != bytes([204]):
                raise ValueError
            if self.wheel == "C":
                byte = reply[reply.index(bytes([252]), 3) + 1]
            else:
                byte = reply[2 if self.wheel == "B" else 1]
            if byte & 0x0F > 9 or bool(byte & 0x80) != (self.wheel == "B"):
                raise ValueError
        except Exception:
            self.last_error = "Sutter Lambda: no readable status reply"
            return None
        return (byte & 0x0F) + 1

    def home(self):
        return self._fail("Sutter Lambda: no home command in the source used - select position 1 instead")

    def set_speed(self, speed: int):
        """Speed 0-7, used by the next move."""
        if not 0 <= speed <= 7:
            return self._fail("Sutter: speed is 0-7")
        self.speed = int(speed)
        return True

    def _shutter(self, open_shutter: bool) -> bool:
        return self._command(bytes([170 if open_shutter else 172]), bytes([170, 172]))

    def shutter_open(self) -> bool:
        return self._shutter(True)

    def shutter_close(self) -> bool:
        return self._shutter(False)

    def get_status(self) -> Dict:
        """Raw status bytes (their layout depends on the controller type), {} on no reply."""
        if not self.connected:
            return {}
        reply = self._bytes(bytes([204]), 2.0)
        if reply[:1] == bytes([204]) and reply.endswith(b"\r"):
            return {'raw': reply[1:-1].hex()}
        return {}


# ----------------------------------------------------------------------------
# 11b. SUTTER MP-285 / MP-285A / MPC-200 MICROMANIPULATOR AND STAGE CONTROLLERS
# ----------------------------------------------------------------------------
# Sources (Sutter Instrument):
#   MP-285 System Reference Manual Rev. 4.09, chapter 8 "External control" (8.1-8.10):
#       https://www.sutter.com/manuals/MP-285A_RefMan.pdf
#   MPC-200 External Control Quick Reference Rev. 3.11b (tables 1-5):
#       https://www.sutter.com/manuals/MPC-200_&_ROE-200_QuickRef_ExternalControl.pdf
# MP-285 / MP-285A: RS-232 9600 8N1 (USB VCP also 9600 8N1, hardware flow control). Every command ends with CR (0x0D);
#   every command answers CR when its task is finished (a move answers after the move). Positions are signed 32-bit
#   little-endian microsteps, three axes at a time.
#   's'+CR -> 33 bytes: status block (STEP_DIV @24, STEP_MUL @26, XSPEED @28, VERSION @30, little-endian words) + CR
#   'c'+CR -> 13 bytes: X,Y,Z microsteps + CR            'm'+X+Y+Z+CR -> CR when finished (absolute if 'a' mode)
#   'a'+CR sets absolute mode (the controller cannot report its mode, so it is set at connect)   0x03 interrupts a move
#   Microsteps -> microns: MP-285 STEP_MUL/100, MP-285A STEP_MUL/10000 (status-block note 2); the two are told apart
#   by consistency (MP-285: STEP_DIV*STEP_MUL = 100, MP-285A: STEP_DIV = STEP_MUL).
# MPC-200: USB VCP 128000 baud 8N1, NO terminators.  'K' -> active device, firmware (4 bytes) + CR;
#   'C' -> 14 bytes: drive number, X,Y,Z unsigned 32-bit microsteps, CR.   'S' + velocity byte(0 slowest..15 fastest),
#   30 ms pause, then X,Y,Z 4 bytes each -> CR when finished.   0x03 interrupts.   'H' -> home position 1 (set on ROE).
#   Microsteps -> microns depends on the connected device (table 2); `device` selects it.
class SutterMicromanipulatorDriver:
    """Sutter MP-285 / MP-285A (variant 'MP-285') or MPC-200 (variant 'MPC-200') controller."""

    MPC200_UM_PER_USTEP = {          # MPC-200 quick reference, Table 2 (microsteps -> microns)
        'MP-285/M': 0.0625, 'MP-265/M': 0.0625, 'MP-225/M': 0.0625,
        'MP-845/M': 0.046875, 'MP-245/M': 0.046875,
        'MT-800/M': 0.078125,
    }
    # Ranges tables: MP-285 origin COT -200000..200000, origin BOT 0..400000 (all within these bounds)
    MP285_RANGE = (-200000, 400000)
    MPC200_RANGE = (0, 400000)

    def __init__(self, port: str = None, variant: str = 'MP-285', device: str = 'MP-285/M'):
        self.port = port
        self.variant = 'MPC-200' if 'MPC' in variant.upper() else 'MP-285'
        self.device = device
        self.serial = None
        self.connected = False
        self.model = ""
        self.firmware = ""
        self.um_per_ustep: Optional[float] = None
        self.velocity_um_s: Optional[float] = None
        self.mpc_velocity = 0               # MPC-200 'S' velocity byte, 0 = slowest
        self.last_error = ""

    # -- low level -------------------------------------------------------------
    def _txrx(self, data: bytes, nbytes: int, timeout: float) -> Optional[bytes]:
        """Send raw bytes, read exactly nbytes. None unless all bytes arrived."""
        try:
            self.serial.reset_input_buffer()
        except Exception:
            pass
        self.serial.timeout = timeout
        self.serial.write(data)
        raw = self.serial.read(nbytes)
        if len(raw) != nbytes:
            self.last_error = f"short reply: {len(raw)} of {nbytes} bytes"
            return None
        return raw

    # -- connection ------------------------------------------------------------
    def connect(self) -> Tuple[bool, str]:
        if not DEPS['pyserial']:
            return False, "pyserial not installed"
        if not self.port:
            return False, "Sutter: enter the serial port"
        try:
            if self.variant == 'MPC-200':
                return self._connect_mpc200()
            return self._connect_mp285()
        except Exception as e:
            self.connected = False
            return False, f"Connection error: {str(e)}"

    def _connect_mp285(self) -> Tuple[bool, str]:
        self.serial = serial.Serial(port=self.port, baudrate=9600, bytesize=8, parity='N', stopbits=1,
                                    timeout=2, rtscts=False)
        self.connected = True
        blk = self._txrx(b's\r', 33, 3)
        if blk is None or blk[32] != 13:
            self.connected = False
            self.serial.close()
            return False, f"MP-285: no valid status block on {self.port} ({self.last_error})"
        step_div, step_mul, xspeed, ver = struct.unpack_from('<HHHH', blk, 24)
        if step_div == step_mul and step_mul > 0:
            self.um_per_ustep = step_mul / 10000.0          # MP-285A, status note 2
        elif step_div * step_mul == 100:
            self.um_per_ustep = step_mul / 100.0            # MP-285, status note 2
        else:
            self.connected = False
            self.serial.close()
            return False, f"MP-285: microstep conversion not recognised (STEP_DIV={step_div}, STEP_MUL={step_mul})"
        self.velocity_um_s = float(xspeed & 0x7FFF)
        self.firmware = f"{ver / 100:.2f}"
        ack = self._txrx(b'a\r', 1, 3)                      # absolute mode: the controller cannot report its mode
        if ack != b'\r':
            self.connected = False
            self.serial.close()
            return False, "MP-285: no acknowledgement of 'set absolute mode'"
        self.model = "MP-285"
        return True, (f"Connected to Sutter MP-285 firmware {self.firmware}, "
                      f"{self.um_per_ustep:.4f} um/microstep, absolute mode set")

    def _connect_mpc200(self) -> Tuple[bool, str]:
        um = self.MPC200_UM_PER_USTEP.get(self.device)
        if um is None:
            return False, f"MPC-200: unknown device '{self.device}' (known: {', '.join(self.MPC200_UM_PER_USTEP)})"
        self.serial = serial.Serial(port=self.port, baudrate=128000, bytesize=8, parity='N', stopbits=1, timeout=2)
        self.connected = True
        self.serial.write(b'K')
        raw = self.serial.read(4)
        # firmware >= 3: 4 bytes (device, minor BCD, major BCD, CR); older firmware: 2 bytes (device, CR)
        if not raw or raw[-1:] != b'\r' or raw[0] not in (1, 2, 3, 4):
            self.connected = False
            self.serial.close()
            return False, f"MPC-200: no valid reply to 'K' on {self.port} (got {raw!r})"
        if len(raw) == 4:
            self.firmware = f"{raw[2]:x}.{raw[1]:02x}"
        self.um_per_ustep = um
        self.model = "MPC-200"
        return True, (f"Connected to Sutter MPC-200 firmware {self.firmware or '<3'}, assuming device {self.device} "
                      f"({um} um/microstep) - set device= if a different one is connected")

    def disconnect(self):
        if self.serial and self.serial.is_open:
            self.serial.close()
        self.connected = False

    # -- position --------------------------------------------------------------
    def get_position(self) -> Optional[Tuple[float, float, float]]:
        """(x, y, z) in micrometres, or None if the reply is missing or malformed. Never (0,0,0) on failure."""
        if not self.connected:
            return None
        try:
            if self.variant == 'MPC-200':
                raw = self._txrx(b'C', 14, 3)
                if raw is None or raw[13] != 13:
                    self.last_error = self.last_error or "bad 'C' reply"
                    return None
                x, y, z = struct.unpack_from('<III', raw, 1)
            else:
                raw = self._txrx(b'c\r', 13, 3)
                if raw is None or raw[12] != 13:
                    self.last_error = self.last_error or "bad 'c' reply"
                    return None
                x, y, z = struct.unpack_from('<iii', raw, 0)
        except Exception as e:
            self.last_error = f"serial error: {e}"
            return None
        return (x * self.um_per_ustep, y * self.um_per_ustep, z * self.um_per_ustep)

    # -- motion ----------------------------------------------------------------
    def move_absolute(self, x: float = None, y: float = None, z: float = None) -> bool:
        """Move to absolute position in micrometres. Axes given as None keep their current value, which is read
        first; if that read fails nothing is sent."""
        if not self.connected:
            return False
        cur = None
        if None in (x, y, z):
            cur = self.get_position()
            if cur is None:
                self.last_error = "position read failed - move blocked: " + self.last_error
                return False
        target = [c if t is None else t for t, c in zip((x, y, z), cur or (0, 0, 0))]
        usteps = [int(round(t / self.um_per_ustep)) for t in target]
        lo, hi = self.MPC200_RANGE if self.variant == 'MPC-200' else self.MP285_RANGE
        if any(u < lo or u > hi for u in usteps):
            self.last_error = f"target {target} um is outside the documented range {lo}..{hi} microsteps"
            return False
        try:
            if self.variant == 'MPC-200':
                self.serial.reset_input_buffer()
                self.serial.write(b'S' + bytes([self.mpc_velocity]))
                time.sleep(0.03)                                   # required 30 ms between velocity byte and rest
                self.serial.timeout = 120
                self.serial.write(struct.pack('<III', *usteps))
                reply = self.serial.read(1)
            else:
                dist = max((abs(t - c) for t, c in zip(target, cur or target)), default=0.0)
                tmo = 10 + (dist / self.velocity_um_s * 1.5 if self.velocity_um_s else 60)
                reply = self._txrx(b'm' + struct.pack('<iii', *usteps) + b'\r', 1, tmo) or b''
        except Exception as e:
            self.last_error = f"serial error: {e}"
            return False
        if reply != b'\r':
            self.last_error = f"no end-of-move acknowledgement (got {reply!r})"
            return False
        return True

    def move_relative(self, dx: float = 0.0, dy: float = 0.0, dz: float = 0.0) -> bool:
        """Relative move computed from the CURRENT position; blocked if the position cannot be read."""
        cur = self.get_position()
        if cur is None:
            self.last_error = "position read failed - relative move blocked: " + self.last_error
            return False
        return self.move_absolute(cur[0] + dx, cur[1] + dy, cur[2] + dz)

    def stop(self) -> bool:
        """0x03: interrupt a move in progress (MP-285 replies '=' + CR or CR; MPC-200 replies CR)."""
        if not self.connected:
            return False
        try:
            self.serial.timeout = 2
            self.serial.write(b'\x03')
            raw = self.serial.read_until(b'\r')
        except Exception as e:
            self.last_error = f"serial error: {e}"
            return False
        return raw.endswith(b'\r')

    def set_velocity(self, value: float, fine: bool = False) -> bool:
        """MP-285: 'V' command, velocity in um/s (coarse 0..3000, fine 0..1310). MPC-200: velocity byte 0..15."""
        if not self.connected:
            return False
        if self.variant == 'MPC-200':
            if not 0 <= value <= 15:
                self.last_error = "MPC-200 velocity must be 0 (slowest) .. 15 (fastest)"
                return False
            self.mpc_velocity = int(value)
            return True
        if not 0 <= value <= (1310 if fine else 3000):
            self.last_error = "velocity out of range (coarse 0..3000, fine 0..1310 um/s)"
            return False
        word = (0x8000 if fine else 0) + int(value)
        ok = self._txrx(b'V' + struct.pack('<H', word) + b'\r', 1, 3) == b'\r'
        if ok:
            self.velocity_um_s = float(value)
        return ok

    def home(self) -> bool:
        """MPC-200 'H' moves to Home position 1 (defined on the ROE-200). The MP-285 has no such external command."""
        if self.variant != 'MPC-200':
            self.last_error = "MP-285: no external home command"
            return False
        if not self.connected:
            return False
        try:
            return self._txrx(b'H', 1, 120) == b'\r'
        except Exception as e:
            self.last_error = f"serial error: {e}"
            return False


# ----------------------------------------------------------------------------
# 12. COOLLED LIGHT ENGINE (pE-300 white/ultra, pE-340fura, pE-4000)
# ----------------------------------------------------------------------------
# Source: CoolLED, "CoolLED Commands Manual - For the pE-4000, pE-300 Series and pE-340fura", DOC-038 Iss 1,
#   sections 3, 4 and 5 (Full Command Set): https://www.coolled.com/wp-content/uploads/2018/09/CoolLED-Commands-Manual-DOC-038-Iss-2.pdf
# USB virtual serial port, recommended 57600 baud (section 4.3). Commands are upper case, end with CR; replies end
# with CR LF. One command is executed at a time and the reply is sent after the action is complete (4.4).
#   CSS?          -> "CSSAXF050BSF050CSF050"  status of all channels, per channel: letter, S/X (selected/not),
#                    N/F (on/off), intensity in integer percent (pE-300: A-C, pE-4000: A-D)
#   CSSASN010     -> sets channel A selected, on, 10 %; reply echoes the CSS state
#   CSN / CSF     -> global on / off of the SELECTED channels (the manual calls it a shutter); reply is one
#                    "C<ch><int><N|F>" line per channel followed by the CSS line
#   LAMS          -> "LAM:A:365" ... wavelength ready for use per channel
#   XVER          -> firmware/hardware version lines
# DOC-038 has no temperature or LED-hours command; DOC-072 (pE-400) has both.
class CoolLEDDriver:
    """
    CoolLED pE-300 / pE-4000 (DOC-038) and pE-400 / pE-400max (DOC-072 Rev 02,
    https://www.coolled.com/wp-content/uploads/2020/12/pE-400-Series-Essential-Commands-Manual-Doc-072-Rev2.pdf).
    The pE-400 uses the same CSS / CSN / CSF / LAMS / XVER commands, ends them with CR LF, and also
    reports XMODEL, TEMP:<ch>? and USAGES. Not tested on a light source.
    """

    _CH = re.compile(r'([A-H])([SX])([NF])(\d{2,3})')

    def __init__(self, port: str = None, baudrate: int = 57600):
        self.port = port
        self.baudrate = baudrate
        self.serial = None
        self.connected = False
        self.model = ""
        self.firmware = ""
        self.channels = 0                 # taken from the CSS? reply, not assumed
        self.last_error = ""
        self.is_400 = False
        self.eol = "\r"

    # -- low level -------------------------------------------------------------
    def _lines_until(self, prefix: str, max_lines: int = 12) -> List[str]:
        """Read CRLF lines until one starts with `prefix`; [] if it never arrives."""
        lines = []
        for _ in range(max_lines):
            line = _read_reply(self.serial, b'\n')
            if not line:
                return []
            lines.append(line)
            if line.startswith(prefix):
                return lines
        return []

    def _txrx(self, cmd: str, prefix: str) -> Optional[str]:
        _flush_input(self.serial)
        self.serial.write(f"{cmd}{self.eol}".encode('ascii'))
        lines = self._lines_until(prefix)
        if not lines:
            self.last_error = f"'{cmd}': no '{prefix}...' reply"
            return None
        return lines[-1]

    def _parse_css(self, line: str) -> Optional[Dict[str, Tuple[bool, bool, int]]]:
        """'CSSAXF050BSN010' -> {'A': (selected, on, intensity), ...}; None if it does not parse completely."""
        if not line or not line.startswith("CSS"):
            return None
        body = line[3:]
        out, pos = {}, 0
        while pos < len(body):
            m = self._CH.match(body, pos)
            if not m:
                return None
            out[m.group(1)] = (m.group(2) == 'S', m.group(3) == 'N', int(m.group(4)))
            pos = m.end()
        return out or None

    def read_state(self) -> Optional[Dict[str, Tuple[bool, bool, int]]]:
        if not self.connected:
            return None
        try:
            st = self._parse_css(self._txrx("CSS?", "CSS") or "")
        except Exception as e:
            self.last_error = f"serial error: {e}"
            return None
        if st is None and not self.last_error:
            self.last_error = "CSS? reply could not be parsed"
        return st

    # -- connection ------------------------------------------------------------
    def connect(self) -> Tuple[bool, str]:
        if not DEPS['pyserial']:
            return False, "pyserial not installed"
        try:
            if not self.port:
                from serial.tools import list_ports as _list_ports
                for p in _list_ports.comports():
                    desc = (p.description or "").lower()
                    if 'coolled' in desc or 'cooled' in desc:
                        self.port = p.device
                        break
            if not self.port:
                return False, "No CoolLED device found - enter the serial port"
            self.serial = serial.Serial(port=self.port, baudrate=self.baudrate, bytesize=8, parity='N',
                                        stopbits=1, timeout=2)
            self.connected = True
            self._probe_400()
            st = self.read_state()
            if st is None:
                self.connected = False
                self.serial.close()
                return False, f"CoolLED: no valid reply to CSS? on {self.port} at {self.baudrate} baud ({self.last_error})"
            self.channels = len([c for c in st if c in 'ABCD'])
            if not self.is_400:
                self.model = "pE-4000" if self.channels >= 4 else "pE-300 series"
            try:
                fw = self._txrx("XVER", "XFW_VER")
                self.firmware = fw.split('=', 1)[1] if fw and '=' in fw else ""
            except Exception:
                pass
            return True, f"Connected to CoolLED {self.model} ({self.channels} channels) on {self.port}"
        except Exception as e:
            self.connected = False
            return False, f"Connection error: {str(e)}"

    def _probe_400(self):
        """XMODEL is a pE-400 command; other models do not answer it with XMODEL=."""
        self.is_400, self.eol = False, "\r"
        normal, self.serial.timeout = self.serial.timeout, 0.5
        try:
            _flush_input(self.serial)
            self.serial.write(b"XMODEL\r\n")
            reply = _read_reply(self.serial, b'\n')
        finally:
            self.serial.timeout = normal
        if reply.upper().startswith("XMODEL=") and "400" in reply:
            self.is_400, self.eol = True, "\r\n"
            self.model = "pE-400max" if "MAX" in reply.upper() else "pE-400"

    def disconnect(self):
        if self.serial and self.serial.is_open:
            self.serial.close()
        self.connected = False

    # -- control ---------------------------------------------------------------
    def set_intensity(self, channel: int, percent: float) -> bool:
        """Set intensity of channel 1..N (A..) in percent, keeping the channel's select and on/off state.
        Fails if the current state cannot be read (never writes a guessed state)."""
        if not self.connected or channel < 1 or channel > self.channels:
            self.last_error = self.last_error if not self.connected else f"channel {channel} not available"
            return False
        letter = "ABCD"[channel - 1]
        st = self.read_state()
        if st is None or letter not in st:
            return False
        sel, on, _ = st[letter]
        pct = int(round(max(0, min(100, percent))))
        cmd = f"CSS{letter}{'S' if sel else 'X'}{'N' if on else 'F'}{pct:03d}"
        try:
            reply = self._txrx(cmd, "CSS")
        except Exception as e:
            self.last_error = f"serial error: {e}"
            return False
        new = self._parse_css(reply or "")
        if new is None or letter not in new or new[letter][2] != pct:
            self.last_error = f"'{cmd}' not confirmed by the reply {reply!r}"
            return False
        return True

    def set_all_intensities(self, intensities: List[float]) -> bool:
        ok = True
        for i, intensity in enumerate(intensities, 1):
            if i <= self.channels:
                ok = self.set_intensity(i, intensity) and ok
        return ok

    def get_intensity(self, channel: int) -> float:
        """Intensity in percent, NaN if it cannot be read."""
        st = self.read_state()
        if st is None or channel < 1 or channel > len(st) or "ABCD"[channel - 1] not in st:
            return float('nan')
        return float(st["ABCD"[channel - 1]][2])

    def _global(self, cmd: str) -> bool:
        if not self.connected:
            return False
        try:
            _flush_input(self.serial)
            self.serial.write(f"{cmd}{self.eol}".encode('ascii'))
            lines = self._lines_until("CSS")
        except Exception as e:
            self.last_error = f"serial error: {e}"
            return False
        if not lines:
            self.last_error = f"'{cmd}': no CSS reply"
            return False
        return True

    def shutter_open(self) -> bool:
        """CSN: switches ON the selected channels (the light turns on)."""
        return self._global("CSN")

    def shutter_close(self) -> bool:
        """CSF: switches OFF the selected channels."""
        return self._global("CSF")

    def get_wavelengths(self) -> Optional[Dict[str, str]]:
        """LAMS: wavelength ready for use per channel, e.g. {'A': '365'}."""
        if not self.connected:
            return None
        try:
            _flush_input(self.serial)
            self.serial.write(f"LAMS{self.eol}".encode('ascii'))
            out = {}
            for _ in range(4):
                m = re.match(r'LAM:([A-H]):(.+)', _read_reply(self.serial, b'\n'))
                if not m:
                    return out or None
                out[m.group(1)] = m.group(2)
            return out
        except Exception as e:
            self.last_error = f"serial error: {e}"
            return None

    def get_temperature(self) -> float:
        """Hottest LED channel in degrees C (pE-400 only; NaN where it cannot be read)."""
        if not (self.connected and self.is_400):
            return float('nan')
        temps = []
        for letter in "ABCD"[:self.channels]:
            try:
                m = re.match(rf'TEMP:{letter}=(-?\d+)', self._txrx(f"TEMP:{letter}?", f"TEMP:{letter}=") or "")
            except Exception:
                return float('nan')
            if not m:
                return float('nan')
            temps.append(float(m.group(1)))
        return max(temps) if temps else float('nan')

    def get_hours(self) -> float:
        """Light source hours from USAGES (pE-400 only; NaN otherwise)."""
        if not (self.connected and self.is_400):
            return float('nan')
        try:
            m = re.search(r'SYSTEM USAGE:([\d.]+)HR', self._txrx("USAGES", "SYSTEM USAGE:") or "")
        except Exception:
            m = None
        return float(m.group(1)) if m else float('nan')


# ----------------------------------------------------------------------------
# 13. PRIOR FILTER WHEEL / SHUTTER (connected to a ProScan III controller)
# ----------------------------------------------------------------------------
# Source: Prior Scientific "ProScan III Universal Microscope Automation Controller Manual" V 1.16,
#   4.5 Filter Wheel Commands and 4.6 Shutter Commands
#   (https://www.prior.com/wp-content/uploads/2026/08/ProScanIII_EN_UK_Manual.pdf):
#   7,w,f   w = wheel 1..3, f = position number -> "R"; f = 'F' reports the position; f = 'H' homes.
#           No wheel fitted -> "E,17".
#   8,s,c   s = shutter 1..3, c = 0 opens, 1 closes -> "R"; "8,s" reports state; not fitted -> "E,20".
# Same serial link as the stage (9600 baud, <CR>). The old commands F n / F? / SHUTTER O|C are not in the manual.
class PriorFilterWheelDriver:
    """Prior filter wheel / shutter driven through a ProScan III controller."""

    def __init__(self, port: str = None, wheel: int = 1, shutter: int = 1):
        self.port = port
        self.serial = None
        self.connected = False
        self.has_shutter = False
        self.wheel = wheel
        self.shutter = shutter
        self.firmware = ""
        self.last_error = ""

    def _txrx(self, cmd: str, timeout: float = 5.0) -> str:
        _flush_input(self.serial)
        self.serial.timeout = timeout
        self.serial.write(f"{cmd}\r".encode('ascii'))
        return _read_reply(self.serial, b'\r')

    def send_command(self, cmd: str, timeout: float = 5.0) -> str:
        if not self.connected:
            return ""
        try:
            return self._txrx(cmd, timeout)
        except Exception as e:
            self.last_error = f"serial error: {e}"
            return ""

    def connect(self) -> Tuple[bool, str]:
        if not DEPS['pyserial']:
            return False, "pyserial not installed"
        try:
            if not self.port:
                from serial.tools import list_ports as _list_ports
                for p in _list_ports.comports():
                    desc = (p.description or "").lower()
                    if 'proscan' in desc or re.search(r'\bprior\b', desc):
                        self.port = p.device
                        break
            if not self.port:
                return False, "No Prior controller found - enter the serial port"
            self.serial = serial.Serial(port=self.port, baudrate=9600, bytesize=8, parity='N',
                                        stopbits=1, timeout=2)
            self.connected = True
            ver = self.send_command("VERSION", 2)
            if not re.fullmatch(r'\d{3,}', ver or ""):
                self.connected = False
                self.serial.close()
                return False, f"Prior: no valid reply to VERSION on {self.port} (got {ver!r})"
            self.firmware = ver
            state = self.send_command(f"8,{self.shutter}", 2)
            self.has_shutter = state in ("0", "1")
            return True, f"Connected to Prior ProScan controller, firmware {ver}"
        except Exception as e:
            self.connected = False
            return False, f"Connection error: {str(e)}"

    def disconnect(self):
        if self.serial and self.serial.is_open:
            self.serial.close()
        self.connected = False

    def _expect_r(self, cmd: str, timeout: float = 30.0) -> bool:
        r = self.send_command(cmd, timeout)
        if r == "R":
            return True
        self.last_error = f"'{cmd}' -> {r!r}" if r else f"'{cmd}': no reply"
        return False

    def set_filter(self, position: int) -> bool:
        if not self.connected:
            return False
        return self._expect_r(f"7,{self.wheel},{int(position)}")

    def get_filter(self) -> Optional[int]:
        """Current position, or None if the controller did not return a number."""
        r = self.send_command(f"7,{self.wheel},F", 5)
        if r.isdigit():
            return int(r)
        self.last_error = f"7,{self.wheel},F -> {r!r}" if r else "7,w,F: no reply"
        return None

    def shutter_open(self) -> bool:
        return self.connected and self._expect_r(f"8,{self.shutter},0", 10)

    def shutter_close(self) -> bool:
        return self.connected and self._expect_r(f"8,{self.shutter},1", 10)


# ----------------------------------------------------------------------------
# 14. LUDL FILTER WHEEL / SHUTTER
# ----------------------------------------------------------------------------
# Source: Micro-Manager device adapter "Ludl" (UCSF, LGPL),
#   https://github.com/micro-manager/mmCoreAndDevices/blob/main/DeviceAdapters/Ludl/Ludl.cpp
#   and https://micro-manager.org/Ludl: 9600 baud, 2 stop bits; CR ends a command, LF ends a reply; "VER" (if the
#   answer is empty or ':N', bytes 255,65 select the high-level command set and VER is repeated);
#   "Rotat S<dev> M|A <pos>" (wheel 1|2; position 10 is sent as 0), "Rotat S<dev> M|A H", "OPEN S<dev> <n>",
#   "CLOSE S<dev> <n>", accepted = ":A"; "STATUS S" -> one byte, 'B' busy / 'N' not busy.
#   The adapter names MAC2000/5000 controllers; MAC 6000 is assumed to use the same commands.
class LudlFilterWheelDriver:
    """Ludl filter wheel and shutter."""

    def __init__(self, port: str = None, device: int = 1, shutter: int = 1):
        self.port = port
        self.serial = None
        self.connected = False
        self.model = "Ludl MAC"
        self.device = device
        self.shutter = shutter
        self.last_error = ""

    def _fail(self, msg: str):
        self.last_error = msg
        return False

    def _query(self, cmd: str, timeout: float = 2.0) -> str:
        _flush_input(self.serial)
        self.serial.timeout = timeout
        self.serial.write(f"{cmd}\r".encode('ascii'))
        return _read_reply(self.serial, b"\n")

    def connect(self) -> Tuple[bool, str]:
        if not DEPS['pyserial']:
            return False, "pyserial not installed"
        try:
            if not self.port:
                from serial.tools import list_ports as _list_ports
                for p in _list_ports.comports():
                    if 'ludl' in p.description.lower():
                        self.port = p.device
                        break
            if not self.port:
                return False, "No Ludl controller found - enter the serial port"
            self.serial = serial.Serial(port=self.port, baudrate=9600, bytesize=8, parity='N',
                                        stopbits=2, timeout=1)
            version = self._query("VER")
            if len(version) < 2 or version[1] == 'N':
                self.serial.write(bytes([255, 65]))
                version = self._query("VER")
            extra = "" if version.startswith(":A") else _read_reply(self.serial, b"\n")
            if not (version.startswith(":A") or extra.startswith(":A")):
                self.serial.close()
                return False, f"Ludl: no valid reply to VER on {self.port} (got {version!r})"
            self.connected = True
            return True, f"Ludl controller answered on {self.port}: {version}"
        except Exception as e:
            return False, f"Connection error: {str(e)}"

    def disconnect(self):
        if self.serial and self.serial.is_open:
            self.serial.close()
        self.connected = False

    def _accepted(self, cmd: str) -> bool:
        if not self.connected:
            return self._fail("not connected")
        try:
            reply = self._query(cmd)
        except Exception as e:
            return self._fail(f"serial error: {e}")
        if reply.startswith(":A"):
            return True
        return self._fail(f"'{cmd}' -> {reply!r}" if reply else f"'{cmd}': no reply")

    def _wait_idle(self, timeout: float = 10.0) -> bool:
        deadline = time.time() + timeout
        while time.time() < deadline:
            _flush_input(self.serial)
            self.serial.write(b"STATUS S\r")
            state = self.serial.read(1)
            if state == b"N":
                return True
            if state != b"B":
                return self._fail(f"STATUS S -> {state!r}")
            time.sleep(0.2)
        return self._fail("Ludl: wheel still busy")

    def set_filter(self, position: int, wheel: int = 1):
        if not 1 <= position <= 10 or wheel not in (1, 2):
            return self._fail("Ludl: position 1-10, wheel 1 or 2")
        letter = "M" if wheel == 1 else "A"
        return self._accepted(f"Rotat S{self.device} {letter} {position % 10}") and self._wait_idle()

    def home(self, wheel: int = 1):
        letter = "M" if wheel == 1 else "A"
        return self._accepted(f"Rotat S{self.device} {letter} H") and self._wait_idle()

    def shutter_open(self):
        return self._accepted(f"OPEN S{self.device} {self.shutter}")

    def shutter_close(self):
        return self._accepted(f"CLOSE S{self.device} {self.shutter}")


# ----------------------------------------------------------------------------
# 15. PYMMCORE-PLUS (MICRO-MANAGER) WRAPPER
# ----------------------------------------------------------------------------
class PyMMCoreDriver:
    """Micro-Manager driver via pymmcore-plus (https://github.com/pymmcore-plus/pymmcore-plus, BSD); the method
    signatures are those of MMCore.h (https://github.com/micro-manager/mmCoreAndDevices)."""

    def __init__(self, config_file: str = None):
        self.config_file = config_file
        self.mmcore = None
        self.connected = False
        self.devices = {}
        self.camera_model = ""
        self.stage_model = ""
        self.focus_model = ""
        self.filter_model = ""
        self.last_error = ""

    def connect(self) -> Tuple[bool, str]:
        """Initialize Micro-Manager core"""
        if not HAS_PYMMCORE:
            return False, "pymmcore-plus not installed"

        if not self.config_file:
            return False, "Choose a Micro-Manager configuration (.cfg) file"

        try:
            from pymmcore_plus import DeviceType
            self.mmcore = CMMCorePlus()
            self.mmcore.loadSystemConfiguration(self.config_file)

            # Enumerate devices
            of_type = lambda t: list(self.mmcore.getLoadedDevicesOfType(t))
            self.devices = {
                'cameras': of_type(DeviceType.Camera),
                'stages': of_type(DeviceType.XYStage),
                'focus': of_type(DeviceType.Stage),
                'shutters': of_type(DeviceType.Shutter),
                'states': of_type(DeviceType.State),           # filter wheels, turrets
            }
            self.devices['wheels'] = self.devices['states']

            # Identify main devices
            if self.devices['cameras']:
                self.camera_model = self.devices['cameras'][0]
            if self.devices['stages']:
                self.stage_model = self.devices['stages'][0]
            if self.devices['focus']:
                self.focus_model = self.devices['focus'][0]
            if self.devices['wheels']:
                self.filter_model = self.devices['wheels'][0]

            self.connected = True
            return True, f"Micro-Manager initialized with {len(self.devices['cameras'])} cameras, {len(self.devices['stages'])} stages"

        except Exception as e:
            return False, f"Micro-Manager initialization error: {str(e)}"

    def disconnect(self):
        if self.mmcore:
            try:
                self.mmcore.unloadAllDevices()
            except:
                pass
        self.connected = False

    # ------------------------------------------------------------------------
    # CAMERA METHODS
    # ------------------------------------------------------------------------
    def snap_image(self) -> np.ndarray:
        """Snap a single image"""
        if not self.connected:
            return np.array([])
        try:
            self.mmcore.snapImage()
            return self.mmcore.getImage()
        except Exception as e:
            print(f"Snap image error: {e}")
            return np.array([])

    def start_live(self):
        """Start live mode"""
        if not self.connected:
            return
        self.mmcore.startContinuousSequenceAcquisition()

    def stop_live(self):
        """Stop live mode"""
        if not self.connected:
            return
        self.mmcore.stopSequenceAcquisition()

    def get_live_image(self) -> np.ndarray:
        """Get latest live image"""
        if not self.connected or not self.mmcore.isSequenceRunning():
            return np.array([])
        try:
            if self.mmcore.getRemainingImageCount() > 0:
                return self.mmcore.popNextImage()
        except:
            pass
        return np.array([])

    def set_exposure(self, ms: float):
        """Set camera exposure time in ms"""
        if not self.connected or not self.devices['cameras']:
            return
        try:
            self.mmcore.setExposure(ms)
        except Exception as e:
            print(f"Set exposure error: {e}")

    def get_exposure(self) -> Optional[float]:
        """Current exposure in ms, None if it cannot be read."""
        if not self.connected:
            return None
        try:
            return self.mmcore.getExposure()
        except Exception:
            return None

    def set_binning(self, binning: str):
        """Set camera binning (1x1, 2x2, 4x4)"""
        if not self.connected:
            return
        try:
            self.mmcore.setProperty(self.mmcore.getCameraDevice(), 'Binning', binning)
        except Exception as e:
            print(f"Set binning error: {e}")

    def set_roi(self, x: int, y: int, width: int, height: int):
        """Set camera ROI"""
        if not self.connected:
            return
        try:
            self.mmcore.setROI(x, y, width, height)
        except Exception as e:
            print(f"Set ROI error: {e}")

    def get_image_size(self) -> Tuple[int, int]:
        """Get current image dimensions"""
        if not self.connected:
            return (0, 0)
        try:
            return (self.mmcore.getImageWidth(), self.mmcore.getImageHeight())
        except:
            return (0, 0)

    # ------------------------------------------------------------------------
    # STAGE METHODS
    # ------------------------------------------------------------------------
    def set_xy_position(self, x: float, y: float, stage: str = None) -> bool:
        """Set XY stage position (microns). True if the call raised no error."""
        if not self.connected:
            return False
        try:
            if stage:
                self.mmcore.setXYPosition(stage, x, y)
            else:
                self.mmcore.setXYPosition(x, y)
            return True
        except Exception as e:
            self.last_error = f"Set XY position error: {e}"
            return False

    def get_xy_position(self, stage: str = None) -> Optional[Tuple[float, float]]:
        """XY stage position, or None if it cannot be read (never (0, 0))."""
        if not self.connected:
            return None
        try:
            if stage:
                return tuple(self.mmcore.getXYPosition(stage))
            else:
                return tuple(self.mmcore.getXYPosition())
        except Exception as e:
            self.last_error = f"Get XY position error: {e}"
            return None

    def set_z_position(self, z: float, focus: str = None) -> bool:
        """Set Z position. True if the call raised no error."""
        if not self.connected:
            return False
        try:
            if focus:
                self.mmcore.setPosition(focus, z)
            else:
                self.mmcore.setPosition(z)
            return True
        except Exception as e:
            self.last_error = f"Set Z position error: {e}"
            return False

    def get_z_position(self, focus: str = None) -> Optional[float]:
        """Z position, or None if it cannot be read (never 0)."""
        if not self.connected:
            return None
        try:
            if focus:
                return self.mmcore.getPosition(focus)
            else:
                return self.mmcore.getPosition()
        except Exception as e:
            self.last_error = f"Get Z position error: {e}"
            return None

    def home(self, stage: str = None) -> bool:
        """Home stage. Needs a device label (CMMCore.home(label)); the XY stage is used if none is given."""
        if not self.connected:
            return False
        try:
            label = stage or self.mmcore.getXYStageDevice()
            if not label:
                self.last_error = "no XY stage device loaded"
                return False
            self.mmcore.home(label)
            return True
        except Exception as e:
            self.last_error = f"Home error: {e}"
            return False

    def stop_stage(self):
        """Stop stage motion"""
        if not self.connected:
            return
        for label in (self.mmcore.getXYStageDevice(), self.mmcore.getFocusDevice()):
            if label:
                try:
                    self.mmcore.stop(label)
                except Exception as e:
                    self.last_error = f"Stop error: {e}"

    # ------------------------------------------------------------------------
    # FILTER WHEEL METHODS
    # ------------------------------------------------------------------------
    def set_filter_position(self, position: int, wheel: str = None) -> bool:
        """Set filter wheel position. True if the call raised no error."""
        if not self.connected:
            return False
        try:
            label = wheel or self.filter_model
            if not label:
                self.last_error = "no filter wheel loaded"
                return False
            self.mmcore.setState(label, int(position))
            return True
        except Exception as e:
            self.last_error = f"Set filter position error: {e}"
            return False

    def get_filter_position(self, wheel: str = None) -> Optional[int]:
        """Filter wheel position, None if it cannot be read (never 0)."""
        if not self.connected:
            return None
        try:
            label = wheel or self.filter_model
            return self.mmcore.getState(label) if label else None
        except Exception:
            return None

    # ------------------------------------------------------------------------
    # SHUTTER METHODS
    # ------------------------------------------------------------------------
    def set_shutter_open(self, open: bool, shutter: str = None) -> bool:
        """Set shutter state. True if the call raised no error."""
        if not self.connected:
            return False
        try:
            if shutter:
                self.mmcore.setShutterOpen(shutter, open)
            else:
                self.mmcore.setShutterOpen(open)
            return True
        except Exception as e:
            self.last_error = f"Set shutter error: {e}"
            return False

    def get_shutter_open(self, shutter: str = None) -> bool:
        """Get shutter state"""
        if not self.connected:
            return False
        try:
            if shutter:
                return self.mmcore.getShutterOpen(shutter)
            else:
                return self.mmcore.getShutterOpen()
        except:
            return False

    # ------------------------------------------------------------------------
    # MULTI-DIMENSIONAL ACQUISITION
    # ------------------------------------------------------------------------
    def run_mda(self, sequence: Dict):
        """Run multi-dimensional acquisition"""
        if not self.connected:
            return

        try:
            from useq import MDASequence
            mda_seq = MDASequence(**sequence)
            self.mmcore.run_mda(mda_seq)
        except Exception as e:
            print(f"MDA error: {e}")


# ============================================================================
# LAB AUTOMATION DATA CLASS
# ============================================================================
@dataclass
class LabAutomationMeasurement:
    """Lab automation measurement/step data"""

    timestamp: datetime
    protocol_name: str
    step_name: str
    device: str
    device_model: str

    # Liquid handling
    volume_ul: float = 0
    source: str = ""
    destination: str = ""
    tip_used: bool = False

    # Pump
    flow_rate_ml_min: float = 0
    duration_sec: float = 0

    # Centrifuge
    speed_rpm: int = 0
    time_sec: int = 0

    # Imaging
    channel: str = ""
    exposure_ms: float = 0
    z_position_um: float = 0
    image_path: str = ""

    # Position
    x_um: float = 0
    y_um: float = 0
    z_um: float = 0

    # Status
    success: bool = True
    error_message: str = ""

    def to_dict(self) -> Dict[str, str]:
        d = {
            'Timestamp': self.timestamp.isoformat(),
            'Protocol': self.protocol_name,
            'Step': self.step_name,
            'Device': f"{self.device} {self.device_model}",
            'Volume_uL': f"{self.volume_ul:.1f}",
            'Source': self.source,
            'Destination': self.destination,
            'FlowRate_mL_min': f"{self.flow_rate_ml_min:.2f}",
            'Duration_sec': f"{self.duration_sec:.1f}",
            'Speed_rpm': str(self.speed_rpm),
            'Channel': self.channel,
            'Exposure_ms': f"{self.exposure_ms:.1f}",
            'X_um': f"{self.x_um:.1f}",
            'Y_um': f"{self.y_um:.1f}",
            'Z_um': f"{self.z_um:.1f}",
            'Success': "✓" if self.success else "✗",
        }
        if self.error_message:
            d['Error'] = self.error_message
        return {k: v for k, v in d.items() if v and v != "0.0" and v != "0"}


# ============================================================================
# MAIN PLUGIN - MOLECULAR BIOLOGY & LAB AUTOMATION UNIFIED SUITE
# ============================================================================
class MolecularBiologyUnifiedSuitePlugin:
    """Molecular Biology & Lab Automation Unified Suite v1.0"""

    def __init__(self, main_app):
        self.app = main_app
        self.window = None
        self.ui_queue = None

        self.deps = DEPS

        # Device instances
        self.opentrons = None
        self.hamilton = None
        self.tecan = None
        self.masterflex = None
        self.agrowtek = None
        self.agilent_vspin = None
        self.brooks = None
        self.asi_stage = None
        self.prior_stage = None
        self.marzhauser = None
        self.sutter_filter = None
        self.cooled_led = None
        self.prior_filter = None
        self.ludl_filter = None
        self.mmcore = None
        self.sutter_mp = None

        # Current active device
        self.current_device = None
        self.device_type = ""

        # Measurements log
        self.measurements: List[LabAutomationMeasurement] = []
        self.current_protocol = "Untitled Protocol"

        # UI Variables
        self.status_var = tk.StringVar(value="Molecular Biology v1.0 - Ready")
        self.progress_var = tk.DoubleVar(value=0)
        self.device_status_var = tk.StringVar(value="⚪ Disconnected")

        # Device variables
        self.device_var = tk.StringVar()
        self.port_var = tk.StringVar()
        self.ip_var = tk.StringVar()
        self.simulate_var = tk.BooleanVar(value=True)

        # Liquid handling
        self.volume_var = tk.StringVar(value="100")
        self.source_var = tk.StringVar(value="A1")
        self.dest_var = tk.StringVar(value="B1")
        self.tip_var = tk.BooleanVar(value=True)

        # Pump
        self.flow_rate_var = tk.StringVar(value="10")
        self.duration_var = tk.StringVar(value="5")

        # Centrifuge
        self.speed_var = tk.StringVar(value="3000")
        self.time_var = tk.StringVar(value="60")

        # Imaging
        self.exposure_var = tk.StringVar(value="100")
        self.binning_var = tk.StringVar(value="1x1")
        self.filter_var = tk.StringVar(value="1")
        self.led_intensity_var = tk.StringVar(value="50")

        # Stage
        self.x_pos_var = tk.StringVar(value="0")
        self.y_pos_var = tk.StringVar(value="0")
        self.z_pos_var = tk.StringVar(value="0")

        # UI elements
        self.notebook = None
        self.log_listbox = None
        self.preview_label = None
        self.status_indicator = None
        self.conn_indicator = None
        self.device_listbox = None

        self._init_ui_vars()

    def _init_ui_vars(self):
        """Initialize all device selection variables"""
        self.device_categories = {
            "Liquid Handling": [
                "Opentrons OT-2",
                "Opentrons Flex",
                "Hamilton Microlab STAR",
                "Hamilton Microlab STARlet",
                "Hamilton Microlab STARplus",
                "Tecan Freedom EVO"
            ],
            "Peristaltic Pumps": [
                "Masterflex L/S Series",
                "Agrowtek GX Series Pump Array"
            ],
            "Centrifuges": [
                "Agilent VSpin",
                "Agilent VSpin Access2"
            ],
            "Robotic Arms": [
                "Brooks PreciseFlex PF400",
                "Brooks PreciseFlex PF3400"
            ],
            "Microscope Stages": [
                "ASI MS-2000",
                "ASI LS-50",
                "Prior ProScan III",
                "Prior NanoScanZ",
                "Märzhäuser SCAN IM",
                "Märzhäuser SCAN Plus"
            ],
            "Filter Wheels & Shutters": [
                "Sutter Lambda 10-3",
                "Sutter Lambda XL",
                "Prior Filter Wheel",
                "Ludl MAC 6000"
            ],
            "Light Sources": [
                "CoolLED pE-series"
            ],
            "Micro-Manager Imaging": [
                "Micro-Manager (All supported devices)"
            ]
        }

        # Flatten for combobox
        self.all_devices = []
        for cat in self.device_categories.values():
            self.all_devices.extend(cat)

    def show_interface(self):
        self.open_window()

    def open_window(self):
        if self.window and self.window.winfo_exists():
            self.window.lift()
            return

        self.window = tk.Toplevel(self.app.root)
        self.window.title("Molecular Biology & Lab Automation Unified Suite v1.0")
        self.window.geometry("1100x700")
        self.window.minsize(1000, 650)
        self.window.transient(self.app.root)

        self.ui_queue = ThreadSafeUI(self.window)
        self._build_ui()

        self.window.lift()
        self.window.focus_force()
        self.window.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self):
        """Build the complete 1100x700 interface"""

        # ============ HEADER (45px) ============
        header = tk.Frame(self.window, bg="#2ecc71", height=45)
        header.pack(fill=tk.X)
        header.pack_propagate(False)

        tk.Label(header, text="🧬", font=("Arial", 18),
                bg="#2ecc71", fg="white").pack(side=tk.LEFT, padx=8)

        tk.Label(header, text="MOLECULAR BIOLOGY & LAB AUTOMATION",
                font=("Arial", 12, "bold"), bg="#2ecc71", fg="white").pack(side=tk.LEFT, padx=2)

        tk.Label(header, text="v1.0 · PRODUCTION",
                font=("Arial", 8), bg="#2ecc71", fg="#f1c40f").pack(side=tk.LEFT, padx=8)

        self.status_indicator = tk.Label(header, textvariable=self.status_var,
                                        font=("Arial", 8), bg="#2ecc71", fg="white")
        self.status_indicator.pack(side=tk.RIGHT, padx=10)

        # ============ DEVICE TOOLBAR (45px) ============
        toolbar = tk.Frame(self.window, bg="#ecf0f1", height=45)
        toolbar.pack(fill=tk.X)
        toolbar.pack_propagate(False)

        tk.Label(toolbar, text="Device:", font=("Arial", 9, "bold"),
                bg="#ecf0f1").pack(side=tk.LEFT, padx=5)

        self.device_combo = ttk.Combobox(toolbar, textvariable=self.device_var,
                                        values=self.all_devices, width=35)
        self.device_combo.pack(side=tk.LEFT, padx=2)
        ToolTip(self.device_combo, "Select your lab automation device")

        tk.Label(toolbar, text="Port/IP:", font=("Arial", 8),
                bg="#ecf0f1").pack(side=tk.LEFT, padx=5)

        self.port_entry = ttk.Entry(toolbar, textvariable=self.port_var, width=12)
        self.port_entry.pack(side=tk.LEFT, padx=2)
        ToolTip(self.port_entry, "Serial port (COM3, /dev/ttyUSB0) or IP address")

        ttk.Checkbutton(toolbar, text="Simulate", variable=self.simulate_var,
                       onvalue=True, offvalue=False).pack(side=tk.LEFT, padx=5)

        self.connect_btn = ttk.Button(toolbar, text="🔌 Connect",
                                      command=self._connect_device, width=10)
        self.connect_btn.pack(side=tk.LEFT, padx=2)

        self.conn_indicator = tk.Label(toolbar, text="●", fg="red",
                                       font=("Arial", 12), bg="#ecf0f1")
        self.conn_indicator.pack(side=tk.LEFT, padx=2)

        self.device_status_label = tk.Label(toolbar, text="Disconnected",
                                           font=("Arial", 8), bg="#ecf0f1", fg="#7f8c8d")
        self.device_status_label.pack(side=tk.LEFT, padx=5)

        # ============ MAIN SPLIT (PanedWindow) ============
        main_pane = ttk.PanedWindow(self.window, orient=tk.HORIZONTAL)
        main_pane.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # LEFT PANEL - Device Controls (350px)
        left_panel = tk.Frame(main_pane, bg="white", width=350)
        main_pane.add(left_panel, weight=1)

        # RIGHT PANEL - Log + Preview (remaining)
        right_panel = tk.Frame(main_pane, bg="white")
        main_pane.add(right_panel, weight=2)

        # ============ LEFT PANEL - NOTEBOOK WITH TABS ============
        self.notebook = ttk.Notebook(left_panel)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        self._create_liquid_tab()
        self._create_pump_tab()
        self._create_centrifuge_tab()
        self._create_stage_tab()
        self._create_imaging_tab()
        self._create_sequence_tab()

        # ============ RIGHT PANEL - LOG + PREVIEW ============
        # Log section
        log_frame = tk.LabelFrame(right_panel, text="📋 Protocol Log",
                                   font=("Arial", 9, "bold"), bg="white")
        log_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        log_controls = tk.Frame(log_frame, bg="white")
        log_controls.pack(fill=tk.X, pady=2)

        tk.Button(log_controls, text="🗑️ Clear", command=self._clear_log,
                 bg="#e74c3c", fg="white", font=("Arial", 7),
                 width=8).pack(side=tk.RIGHT, padx=2)
        tk.Button(log_controls, text="📋 Copy", command=self._copy_log,
                 bg="#3498db", fg="white", font=("Arial", 7),
                 width=8).pack(side=tk.RIGHT, padx=2)
        tk.Button(log_controls, text="📊 Send to Table", command=self.send_to_table,
                 bg="#27ae60", fg="white", font=("Arial", 7),
                 width=12).pack(side=tk.RIGHT, padx=2)

        self.log_listbox = tk.Listbox(log_frame, font=("Courier", 9), height=15)
        log_scroll = ttk.Scrollbar(log_frame, orient=tk.VERTICAL, command=self.log_listbox.yview)
        self.log_listbox.configure(yscrollcommand=log_scroll.set)
        self.log_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        log_scroll.pack(side=tk.RIGHT, fill=tk.Y)

        # Preview section (for imaging)
        preview_frame = tk.LabelFrame(right_panel, text="🔍 Live Preview",
                                       font=("Arial", 9, "bold"), bg="white")
        preview_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        self.preview_label = tk.Label(preview_frame, bg="black", fg="white",
                                       text="Preview unavailable", font=("Arial", 10),
                                       height=10)
        self.preview_label.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # ============ STATUS BAR ============
        status_bar = tk.Frame(self.window, bg="#34495e", height=22)
        status_bar.pack(fill=tk.X, side=tk.BOTTOM)
        status_bar.pack_propagate(False)

        # Device count
        self.stats_label = tk.Label(status_bar,
            text=f"📊 {len(self.measurements)} steps logged",
            font=("Arial", 7), bg="#34495e", fg="white")
        self.stats_label.pack(side=tk.LEFT, padx=8)

        # Progress bar
        self.progress_bar = ttk.Progressbar(status_bar, variable=self.progress_var,
                                            mode='determinate', length=150)
        self.progress_bar.pack(side=tk.RIGHT, padx=5)

        # Supported devices
        tk.Label(status_bar,
                text="Opentrons · Hamilton · Tecan · Masterflex · Agilent · Brooks · ASI · Prior · Sutter · CoolLED · Micro-Manager",
                font=("Arial", 7), bg="#34495e", fg="#bdc3c7").pack(side=tk.LEFT, padx=20)

    def _create_liquid_tab(self):
        """Tab 1: Liquid Handling"""
        tab = tk.Frame(self.notebook, bg="white")
        self.notebook.add(tab, text="💧 Liquid Handling")

        # Volume
        vol_frame = tk.LabelFrame(tab, text="Dispense", bg="white", font=("Arial", 8, "bold"))
        vol_frame.pack(fill=tk.X, padx=5, pady=5)

        row1 = tk.Frame(vol_frame, bg="white")
        row1.pack(fill=tk.X, pady=2)

        tk.Label(row1, text="Volume (µL):", font=("Arial", 8),
                bg="white", width=12).pack(side=tk.LEFT)
        ttk.Entry(row1, textvariable=self.volume_var, width=8).pack(side=tk.LEFT, padx=2)

        row2 = tk.Frame(vol_frame, bg="white")
        row2.pack(fill=tk.X, pady=2)

        tk.Label(row2, text="Source:", font=("Arial", 8),
                bg="white", width=12).pack(side=tk.LEFT)
        ttk.Entry(row2, textvariable=self.source_var, width=8).pack(side=tk.LEFT, padx=2)

        tk.Label(row2, text="Dest:", font=("Arial", 8),
                bg="white", width=6).pack(side=tk.LEFT, padx=5)
        ttk.Entry(row2, textvariable=self.dest_var, width=8).pack(side=tk.LEFT, padx=2)

        ttk.Checkbutton(vol_frame, text="Use tip", variable=self.tip_var).pack(anchor=tk.W, pady=2)

        # Buttons
        btn_frame = tk.Frame(vol_frame, bg="white")
        btn_frame.pack(fill=tk.X, pady=5)

        ttk.Button(btn_frame, text="Aspirate",
                  command=lambda: self._liquid_command('aspirate'),
                  width=12).pack(side=tk.LEFT, padx=2)

        ttk.Button(btn_frame, text="Dispense",
                  command=lambda: self._liquid_command('dispense'),
                  width=12).pack(side=tk.LEFT, padx=2)

        ttk.Button(btn_frame, text="Mix",
                  command=lambda: self._liquid_command('mix'),
                  width=8).pack(side=tk.LEFT, padx=2)

        ttk.Button(btn_frame, text="Home",
                  command=lambda: self._liquid_command('home'),
                  width=8).pack(side=tk.RIGHT, padx=2)

        # Tip handling
        tip_frame = tk.LabelFrame(tab, text="Tips", bg="white", font=("Arial", 8, "bold"))
        tip_frame.pack(fill=tk.X, padx=5, pady=5)

        ttk.Button(tip_frame, text="Pick Up Tip",
                  command=lambda: self._liquid_command('pick_up_tip'),
                  width=15).pack(side=tk.LEFT, padx=5, pady=5)

        ttk.Button(tip_frame, text="Drop Tip",
                  command=lambda: self._liquid_command('drop_tip'),
                  width=15).pack(side=tk.LEFT, padx=5, pady=5)

        # Transfer presets
        preset_frame = tk.LabelFrame(tab, text="Quick Transfers", bg="white", font=("Arial", 8, "bold"))
        preset_frame.pack(fill=tk.X, padx=5, pady=5)

        ttk.Button(preset_frame, text="10 µL",
                  command=lambda: self._quick_transfer(10)).pack(side=tk.LEFT, padx=2, pady=2)
        ttk.Button(preset_frame, text="50 µL",
                  command=lambda: self._quick_transfer(50)).pack(side=tk.LEFT, padx=2, pady=2)
        ttk.Button(preset_frame, text="100 µL",
                  command=lambda: self._quick_transfer(100)).pack(side=tk.LEFT, padx=2, pady=2)
        ttk.Button(preset_frame, text="200 µL",
                  command=lambda: self._quick_transfer(200)).pack(side=tk.LEFT, padx=2, pady=2)

    def _create_pump_tab(self):
        """Tab 2: Peristaltic Pumps"""
        tab = tk.Frame(self.notebook, bg="white")
        self.notebook.add(tab, text="🔄 Pumps")

        # Masterflex controls
        mf_frame = tk.LabelFrame(tab, text="Masterflex L/S", bg="white", font=("Arial", 8, "bold"))
        mf_frame.pack(fill=tk.X, padx=5, pady=5)

        row1 = tk.Frame(mf_frame, bg="white")
        row1.pack(fill=tk.X, pady=2)

        tk.Label(row1, text="Flow Rate (mL/min):", font=("Arial", 8),
                bg="white", width=15).pack(side=tk.LEFT)
        ttk.Entry(row1, textvariable=self.flow_rate_var, width=8).pack(side=tk.LEFT, padx=2)

        row2 = tk.Frame(mf_frame, bg="white")
        row2.pack(fill=tk.X, pady=2)

        tk.Label(row2, text="Duration (sec):", font=("Arial", 8),
                bg="white", width=15).pack(side=tk.LEFT)
        ttk.Entry(row2, textvariable=self.duration_var, width=8).pack(side=tk.LEFT, padx=2)

        btn_frame = tk.Frame(mf_frame, bg="white")
        btn_frame.pack(fill=tk.X, pady=5)

        ttk.Button(btn_frame, text="▶ Start",
                  command=lambda: self._pump_command('start', 'masterflex'),
                  width=8).pack(side=tk.LEFT, padx=2)

        ttk.Button(btn_frame, text="⏹ Stop",
                  command=lambda: self._pump_command('stop', 'masterflex'),
                  width=8).pack(side=tk.LEFT, padx=2)

        ttk.Button(btn_frame, text="Forward",
                  command=lambda: self._pump_command('forward', 'masterflex'),
                  width=8).pack(side=tk.LEFT, padx=2)

        ttk.Button(btn_frame, text="Reverse",
                  command=lambda: self._pump_command('reverse', 'masterflex'),
                  width=8).pack(side=tk.LEFT, padx=2)

        ttk.Button(btn_frame, text="Dispense",
                  command=lambda: self._pump_command('dispense', 'masterflex'),
                  width=10).pack(side=tk.RIGHT, padx=2)

        # Agrowtek pump array
        ag_frame = tk.LabelFrame(tab, text="Agrowtek GX Series Pump Array", bg="white", font=("Arial", 8, "bold"))
        ag_frame.pack(fill=tk.X, padx=5, pady=5)

        pump_row = tk.Frame(ag_frame, bg="white")
        pump_row.pack(fill=tk.X, pady=2)

        tk.Label(pump_row, text="Pump #:", font=("Arial", 8),
                bg="white").pack(side=tk.LEFT, padx=2)

        self.pump_num_var = tk.StringVar(value="1")
        pump_spin = ttk.Spinbox(pump_row, from_=1, to=8, textvariable=self.pump_num_var, width=3)
        pump_spin.pack(side=tk.LEFT, padx=2)

        tk.Label(pump_row, text="Speed (%):", font=("Arial", 8),
                bg="white").pack(side=tk.LEFT, padx=10)
        ttk.Entry(pump_row, textvariable=self.flow_rate_var, width=5).pack(side=tk.LEFT, padx=2)

        ag_btn_frame = tk.Frame(ag_frame, bg="white")
        ag_btn_frame.pack(fill=tk.X, pady=5)

        ttk.Button(ag_btn_frame, text="Start Pump",
                  command=lambda: self._pump_command('start', 'agrowtek'),
                  width=12).pack(side=tk.LEFT, padx=2)

        ttk.Button(ag_btn_frame, text="Stop Pump",
                  command=lambda: self._pump_command('stop', 'agrowtek'),
                  width=12).pack(side=tk.LEFT, padx=2)

        ttk.Button(ag_btn_frame, text="Start All",
                  command=lambda: self._pump_command('start_all', 'agrowtek'),
                  width=12).pack(side=tk.LEFT, padx=2)

        ttk.Button(ag_btn_frame, text="Stop All",
                  command=lambda: self._pump_command('stop_all', 'agrowtek'),
                  width=12).pack(side=tk.RIGHT, padx=2)

    def _create_centrifuge_tab(self):
        """Tab 3: Centrifuges"""
        tab = tk.Frame(self.notebook, bg="white")
        self.notebook.add(tab, text="🧪 Centrifuges")

        # VSpin controls
        vs_frame = tk.LabelFrame(tab, text="Agilent VSpin", bg="white", font=("Arial", 8, "bold"))
        vs_frame.pack(fill=tk.X, padx=5, pady=5)

        row1 = tk.Frame(vs_frame, bg="white")
        row1.pack(fill=tk.X, pady=2)

        tk.Label(row1, text="Speed (RPM):", font=("Arial", 8),
                bg="white", width=12).pack(side=tk.LEFT)
        ttk.Entry(row1, textvariable=self.speed_var, width=8).pack(side=tk.LEFT, padx=2)

        tk.Label(row1, text="Time (sec):", font=("Arial", 8),
                bg="white", width=10).pack(side=tk.LEFT, padx=5)
        ttk.Entry(row1, textvariable=self.time_var, width=8).pack(side=tk.LEFT, padx=2)

        btn_frame = tk.Frame(vs_frame, bg="white")
        btn_frame.pack(fill=tk.X, pady=5)

        ttk.Button(btn_frame, text="▶ Start",
                  command=lambda: self._centrifuge_command('start'),
                  width=10).pack(side=tk.LEFT, padx=2)

        ttk.Button(btn_frame, text="⏹ Stop",
                  command=lambda: self._centrifuge_command('stop'),
                  width=10).pack(side=tk.LEFT, padx=2)

        ttk.Button(btn_frame, text="Open Lid",
                  command=lambda: self._centrifuge_command('open'),
                  width=10).pack(side=tk.LEFT, padx=2)

        ttk.Button(btn_frame, text="Close Lid",
                  command=lambda: self._centrifuge_command('close'),
                  width=10).pack(side=tk.LEFT, padx=2)

        # Access2 Loader (if available)
        loader_frame = tk.LabelFrame(tab, text="VSpin Access2 Loader", bg="white", font=("Arial", 8, "bold"))
        loader_frame.pack(fill=tk.X, padx=5, pady=5)

        pos_row = tk.Frame(loader_frame, bg="white")
        pos_row.pack(fill=tk.X, pady=2)

        tk.Label(pos_row, text="Position:", font=("Arial", 8),
                bg="white").pack(side=tk.LEFT, padx=2)

        self.loader_pos_var = tk.StringVar(value="1")
        pos_spin = ttk.Spinbox(loader_frame, from_=1, to=8, textvariable=self.loader_pos_var, width=3)
        pos_spin.pack(side=tk.LEFT, padx=2)

        ttk.Button(loader_frame, text="Load Plate",
                  command=lambda: self._centrifuge_command('load'),
                  width=12).pack(side=tk.LEFT, padx=5, pady=5)

        ttk.Button(loader_frame, text="Unload Plate",
                  command=lambda: self._centrifuge_command('unload'),
                  width=12).pack(side=tk.LEFT, padx=5, pady=5)

    def _create_stage_tab(self):
        """Tab 4: Microscope Stages"""
        tab = tk.Frame(self.notebook, bg="white")
        self.notebook.add(tab, text="🎯 Stages")

        # Position entry
        pos_frame = tk.LabelFrame(tab, text="Position Control", bg="white", font=("Arial", 8, "bold"))
        pos_frame.pack(fill=tk.X, padx=5, pady=5)

        grid = tk.Frame(pos_frame, bg="white")
        grid.pack(pady=5)

        tk.Label(grid, text="X (µm):", font=("Arial", 8),
                bg="white").grid(row=0, column=0, padx=2, pady=2)
        ttk.Entry(grid, textvariable=self.x_pos_var, width=10).grid(row=0, column=1, padx=2, pady=2)

        tk.Label(grid, text="Y (µm):", font=("Arial", 8),
                bg="white").grid(row=0, column=2, padx=10, pady=2)
        ttk.Entry(grid, textvariable=self.y_pos_var, width=10).grid(row=0, column=3, padx=2, pady=2)

        tk.Label(grid, text="Z (µm):", font=("Arial", 8),
                bg="white").grid(row=1, column=0, padx=2, pady=2)
        ttk.Entry(grid, textvariable=self.z_pos_var, width=10).grid(row=1, column=1, padx=2, pady=2)

        # Move buttons
        move_frame = tk.Frame(pos_frame, bg="white")
        move_frame.pack(fill=tk.X, pady=5)

        ttk.Button(move_frame, text="Move Absolute",
                  command=self._stage_move_absolute,
                  width=15).pack(side=tk.LEFT, padx=2)

        ttk.Button(move_frame, text="Get Position",
                  command=self._stage_get_position,
                  width=15).pack(side=tk.LEFT, padx=2)

        ttk.Button(move_frame, text="Home",
                  command=self._stage_home,
                  width=10).pack(side=tk.RIGHT, padx=2)

        # Jog controls
        jog_frame = tk.LabelFrame(tab, text="Jog", bg="white", font=("Arial", 8, "bold"))
        jog_frame.pack(fill=tk.X, padx=5, pady=5)

        jog_grid = tk.Frame(jog_frame, bg="white")
        jog_grid.pack(pady=5)

        # Jog step size
        tk.Label(jog_grid, text="Step (µm):", font=("Arial", 8),
                bg="white").grid(row=0, column=0, padx=2)
        self.jog_step_var = tk.StringVar(value="100")
        ttk.Entry(jog_grid, textvariable=self.jog_step_var, width=6).grid(row=0, column=1, padx=2)

        # Jog buttons
        jog_btns = tk.Frame(jog_frame, bg="white")
        jog_btns.pack(pady=5)

        ttk.Button(jog_btns, text="← X-", width=5,
                  command=lambda: self._stage_jog('X', -float(self.jog_step_var.get()))).pack(side=tk.LEFT, padx=1)
        ttk.Button(jog_btns, text="X+ →", width=5,
                  command=lambda: self._stage_jog('X', float(self.jog_step_var.get()))).pack(side=tk.LEFT, padx=1)

        ttk.Button(jog_btns, text="↓ Y-", width=5,
                  command=lambda: self._stage_jog('Y', -float(self.jog_step_var.get()))).pack(side=tk.LEFT, padx=5)
        ttk.Button(jog_btns, text="Y+ ↑", width=5,
                  command=lambda: self._stage_jog('Y', float(self.jog_step_var.get()))).pack(side=tk.LEFT, padx=1)

        ttk.Button(jog_btns, text="Z- ↓", width=5,
                  command=lambda: self._stage_jog('Z', -float(self.jog_step_var.get()))).pack(side=tk.LEFT, padx=5)
        ttk.Button(jog_btns, text="Z+ ↑", width=5,
                  command=lambda: self._stage_jog('Z', float(self.jog_step_var.get()))).pack(side=tk.LEFT, padx=1)

    def _create_imaging_tab(self):
        """Tab 5: Imaging (Micro-Manager)"""
        tab = tk.Frame(self.notebook, bg="white")
        self.notebook.add(tab, text="📸 Imaging")

        # Camera controls
        cam_frame = tk.LabelFrame(tab, text="Camera", bg="white", font=("Arial", 8, "bold"))
        cam_frame.pack(fill=tk.X, padx=5, pady=5)

        row1 = tk.Frame(cam_frame, bg="white")
        row1.pack(fill=tk.X, pady=2)

        tk.Label(row1, text="Exposure (ms):", font=("Arial", 8),
                bg="white", width=12).pack(side=tk.LEFT)
        ttk.Entry(row1, textvariable=self.exposure_var, width=8).pack(side=tk.LEFT, padx=2)

        tk.Label(row1, text="Binning:", font=("Arial", 8),
                bg="white", width=8).pack(side=tk.LEFT, padx=5)
        bin_combo = ttk.Combobox(row1, textvariable=self.binning_var,
                                 values=['1x1', '2x2', '4x4'], width=5)
        bin_combo.pack(side=tk.LEFT, padx=2)

        btn_frame = tk.Frame(cam_frame, bg="white")
        btn_frame.pack(fill=tk.X, pady=5)

        ttk.Button(btn_frame, text="Snap Image",
                  command=self._imaging_snap,
                  width=12).pack(side=tk.LEFT, padx=2)

        ttk.Button(btn_frame, text="Live On/Off",
                  command=self._imaging_live,
                  width=12).pack(side=tk.LEFT, padx=2)

        # Filter wheel
        filter_frame = tk.LabelFrame(tab, text="Filter Wheel", bg="white", font=("Arial", 8, "bold"))
        filter_frame.pack(fill=tk.X, padx=5, pady=5)

        filter_row = tk.Frame(filter_frame, bg="white")
        filter_row.pack(fill=tk.X, pady=2)

        tk.Label(filter_row, text="Position:", font=("Arial", 8),
                bg="white", width=8).pack(side=tk.LEFT)
        ttk.Entry(filter_row, textvariable=self.filter_var, width=5).pack(side=tk.LEFT, padx=2)

        ttk.Button(filter_row, text="Set Filter",
                  command=self._imaging_set_filter,
                  width=10).pack(side=tk.LEFT, padx=5)

        # Light source
        light_frame = tk.LabelFrame(tab, text="Light Source (CoolLED)", bg="white", font=("Arial", 8, "bold"))
        light_frame.pack(fill=tk.X, padx=5, pady=5)

        light_row = tk.Frame(light_frame, bg="white")
        light_row.pack(fill=tk.X, pady=2)

        tk.Label(light_row, text="Channel:", font=("Arial", 8),
                bg="white").pack(side=tk.LEFT, padx=2)

        self.led_channel_var = tk.StringVar(value="1")
        led_spin = ttk.Spinbox(light_row, from_=1, to=4, textvariable=self.led_channel_var, width=3)
        led_spin.pack(side=tk.LEFT, padx=2)

        tk.Label(light_row, text="Intensity (%):", font=("Arial", 8),
                bg="white").pack(side=tk.LEFT, padx=10)
        ttk.Entry(light_row, textvariable=self.led_intensity_var, width=5).pack(side=tk.LEFT, padx=2)

        ttk.Button(light_row, text="Set",
                  command=self._imaging_set_led,
                  width=6).pack(side=tk.LEFT, padx=5)

        # Shutter
        shutter_frame = tk.LabelFrame(tab, text="Shutter", bg="white", font=("Arial", 8, "bold"))
        shutter_frame.pack(fill=tk.X, padx=5, pady=5)

        shutter_row = tk.Frame(shutter_frame, bg="white")
        shutter_row.pack(fill=tk.X, pady=2)

        ttk.Button(shutter_row, text="Open",
                  command=lambda: self._imaging_shutter(True),
                  width=8).pack(side=tk.LEFT, padx=2)

        ttk.Button(shutter_row, text="Close",
                  command=lambda: self._imaging_shutter(False),
                  width=8).pack(side=tk.LEFT, padx=2)

    def _create_sequence_tab(self):
        """Tab 6: Protocol Sequences"""
        tab = tk.Frame(self.notebook, bg="white")
        self.notebook.add(tab, text="📋 Sequences")

        # Protocol name
        name_frame = tk.Frame(tab, bg="white")
        name_frame.pack(fill=tk.X, padx=5, pady=5)

        tk.Label(name_frame, text="Protocol Name:", font=("Arial", 8, "bold"),
                bg="white").pack(side=tk.LEFT, padx=2)

        self.protocol_name_var = tk.StringVar(value="My Protocol")
        ttk.Entry(name_frame, textvariable=self.protocol_name_var, width=30).pack(side=tk.LEFT, padx=5)

        # Sequence list
        seq_frame = tk.LabelFrame(tab, text="Sequence Steps", bg="white", font=("Arial", 8, "bold"))
        seq_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        self.sequence_listbox = tk.Listbox(seq_frame, height=12)
        seq_scroll = ttk.Scrollbar(seq_frame, orient=tk.VERTICAL, command=self.sequence_listbox.yview)
        self.sequence_listbox.configure(yscrollcommand=seq_scroll.set)
        self.sequence_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        seq_scroll.pack(side=tk.RIGHT, fill=tk.Y)

        # Step controls
        step_frame = tk.Frame(tab, bg="white")
        step_frame.pack(fill=tk.X, padx=5, pady=5)

        ttk.Button(step_frame, text="Add Current Step",
                  command=self._add_to_sequence,
                  width=15).pack(side=tk.LEFT, padx=2)

        ttk.Button(step_frame, text="Remove Selected",
                  command=self._remove_from_sequence,
                  width=15).pack(side=tk.LEFT, padx=2)

        ttk.Button(step_frame, text="Clear All",
                  command=self._clear_sequence,
                  width=10).pack(side=tk.LEFT, padx=2)

        # Run controls
        run_frame = tk.Frame(tab, bg="white")
        run_frame.pack(fill=tk.X, padx=5, pady=5)

        ttk.Button(run_frame, text="▶ Run Protocol",
                  command=self._run_protocol,
                  style="Accent.TButton",
                  width=15).pack(side=tk.LEFT, padx=2)

        ttk.Button(run_frame, text="⏹ Stop",
                  command=self._stop_protocol,
                  width=10).pack(side=tk.LEFT, padx=2)

        ttk.Button(run_frame, text="Save Protocol",
                  command=self._save_protocol,
                  width=12).pack(side=tk.RIGHT, padx=2)

        ttk.Button(run_frame, text="Load Protocol",
                  command=self._load_protocol,
                  width=12).pack(side=tk.RIGHT, padx=2)

    # ========================================================================
    # DEVICE CONNECTION METHODS
    # ========================================================================

    def _connect_device(self):
        """Connect to selected device"""
        device = self.device_var.get()
        if not device:
            messagebox.showwarning("No Selection", "Select a device first")
            return

        port = self.port_var.get().strip()
        simulate = self.simulate_var.get()

        self.connect_btn.config(state='disabled')
        self._update_status(f"Connecting to {device}...", "#f39c12")

        def connect_thread():
            success = False
            msg = ""

            try:
                # LIQUID HANDLING
                if device.startswith("Opentrons"):
                    ip = port if port else "localhost"
                    self.opentrons = OpentronsDriver(host=ip if not simulate else None, simulate=simulate,
                                                     robot_type="Flex" if "Flex" in device else "OT-2")
                    success, msg = self.opentrons.connect()
                    if success:
                        self.current_device = self.opentrons
                        self.device_type = "opentrons"

                elif "Hamilton" in device:
                    self.hamilton = HamiltonDriver(port=port if port else None, simulate=simulate, model_name=device)
                    success, msg = self.hamilton.connect()      # also runs lh.setup() (USB open + initialisation)
                    if success:
                        self.current_device = self.hamilton
                        self.device_type = "hamilton"

                elif "Tecan" in device:
                    # Tecan is USB: the Port box carries the deck model (EVO100 / EVO150 / EVO200)
                    self.tecan = TecanDriver(simulate=simulate, deck_model=port if port else None)
                    success, msg = self.tecan.connect()
                    if success:
                        self.current_device = self.tecan
                        self.device_type = "tecan"

                # PUMPS
                elif "Masterflex" in device:
                    self.masterflex = MasterflexDriver(port=port if port else None)
                    success, msg = self.masterflex.connect()
                    if success:
                        self.current_device = self.masterflex
                        self.device_type = "masterflex"

                elif "Agrowtek" in device:
                    self.agrowtek = AgrowtekDriver(port=port if port else None)
                    success, msg = self.agrowtek.connect()
                    if success:
                        self.current_device = self.agrowtek
                        self.device_type = "agrowtek"

                # CENTRIFUGES
                elif "VSpin" in device:
                    self.agilent_vspin = AgilentVSpinDriver(port=port if port else None)
                    success, msg = self.agilent_vspin.connect()
                    if success:
                        self.current_device = self.agilent_vspin
                        self.device_type = "vspin"

                # ROBOTIC ARMS
                elif "PreciseFlex" in device:
                    ip, _, tcp = (port if port else "192.168.1.100").partition(":")
                    self.brooks = BrooksPreciseFlexDriver(ip=ip, port=int(tcp) if tcp.isdigit() else 10100)
                    success, msg = self.brooks.connect()
                    if success:
                        self.current_device = self.brooks
                        self.device_type = "brooks"

                # STAGES
                elif "ASI" in device:
                    self.asi_stage = ASIStageDriver(port=port if port else None)
                    success, msg = self.asi_stage.connect()
                    if success:
                        self.current_device = self.asi_stage
                        self.device_type = "asi"

                elif "Prior" in device and ("ProScan" in device or "NanoScan" in device):
                    self.prior_stage = PriorStageDriver(port=port if port else None)
                    success, msg = self.prior_stage.connect()
                    if success:
                        self.current_device = self.prior_stage
                        self.device_type = "prior_stage"

                elif "Märzhäuser" in device or "Marzhauser" in device:
                    self.marzhauser = MarzhauserStageDriver(port=port if port else None)
                    success, msg = self.marzhauser.connect()
                    if success:
                        self.current_device = self.marzhauser
                        self.device_type = "marzhauser"

                # FILTER WHEELS
                elif "MP-285" in device or "MPC-200" in device:
                    self.sutter_mp = SutterMicromanipulatorDriver(
                        port=port if port else None, variant="MPC-200" if "MPC-200" in device else "MP-285")
                    success, msg = self.sutter_mp.connect()
                    if success:
                        self.current_device = self.sutter_mp
                        self.device_type = "sutter_mp"

                elif "Sutter" in device:
                    self.sutter_filter = SutterFilterWheelDriver(port=port if port else None)
                    success, msg = self.sutter_filter.connect()
                    if success:
                        self.current_device = self.sutter_filter
                        self.device_type = "sutter"

                elif "Prior Filter" in device:
                    self.prior_filter = PriorFilterWheelDriver(port=port if port else None)
                    success, msg = self.prior_filter.connect()
                    if success:
                        self.current_device = self.prior_filter
                        self.device_type = "prior_filter"

                elif "Ludl" in device:
                    self.ludl_filter = LudlFilterWheelDriver(port=port if port else None)
                    success, msg = self.ludl_filter.connect()
                    if success:
                        self.current_device = self.ludl_filter
                        self.device_type = "ludl"

                # LIGHT SOURCES
                elif "CoolLED" in device:
                    self.cooled_led = CoolLEDDriver(port=port if port else None)
                    success, msg = self.cooled_led.connect()
                    if success:
                        self.current_device = self.cooled_led
                        self.device_type = "cooled"

                # MICRO-MANAGER
                elif "Micro-Manager" in device:
                    config_file = port if port and os.path.exists(port) else None
                    self.mmcore = PyMMCoreDriver(config_file=config_file)
                    success, msg = self.mmcore.connect()
                    if success:
                        self.current_device = self.mmcore
                        self.device_type = "mmcore"

                else:
                    success = False
                    msg = f"No driver for {device}"

            except Exception as e:
                success = False
                msg = str(e)

            def update_ui():
                self.connect_btn.config(state='normal')
                if success:
                    self.conn_indicator.config(fg="#2ecc71")
                    self.device_status_label.config(text=f"Connected", fg="#27ae60")
                    self._update_status(f"✅ {msg}", "#27ae60")
                else:
                    self.conn_indicator.config(fg="red")
                    self.device_status_label.config(text="Disconnected", fg="#7f8c8d")
                    self._update_status(f"❌ {msg}", "#e74c3c")
                    messagebox.showerror("Connection Failed", msg)

            self.ui_queue.schedule(update_ui)

        threading.Thread(target=connect_thread, daemon=True).start()

    # ========================================================================
    # COMMAND METHODS
    # ========================================================================
    # Device types whose protocol source documents no reply to a command. A command to
    # one of them can be written, but nothing confirms the device acted, so it is logged as "sent (unconfirmed)"
    # and the row is stored with Success = false.
    UNCONFIRMED_TYPES = ("masterflex",)

    def _proto_name(self):
        return self.protocol_name_var.get() if hasattr(self, 'protocol_name_var') else "Manual"

    def _finish_step(self, ok, step_name, ok_msg, fail_msg="", log_tag="", device=None, unconfirmed=False, **fields):
        """Log one step truthfully and store its row. ok False -> logged as failed, row has Success = false."""
        err = ""
        if ok and unconfirmed:
            text = f"sent (UNCONFIRMED - no reply checked): {ok_msg}"
            err = "unconfirmed: the device sends no documented acknowledgement"
            success = False
        elif ok:
            text, success = ok_msg, True
        else:
            err = fail_msg or "command failed"
            text, success = f"FAILED: {err}", False
        meas = LabAutomationMeasurement(
            timestamp=datetime.now(), protocol_name=self._proto_name(), step_name=step_name,
            device=device or self.device_type,
            device_model=getattr(self.current_device, 'model', '') or '',
            success=success, error_message=err, **fields)
        self.measurements.append(meas)
        self.ui_queue.schedule(self._add_to_log, f"[{log_tag or step_name}] {text}")
        return success

    def _drv_error(self, drv, default="command failed"):
        return getattr(drv, 'last_error', '') or default

    def _liquid_command(self, command, then=None):
        """Execute liquid handling command"""
        if not self.current_device:
            messagebox.showwarning("Not Connected", "Connect a device first")
            return

        volume = float(self.volume_var.get())
        source = self.source_var.get()
        dest = self.dest_var.get()

        ot = self.opentrons
        if (self.device_type == "opentrons" and command in ('aspirate', 'dispense', 'mix')
                and not ot.simulate and not ot.flow_rate):
            ot.flow_rate = simpledialog.askfloat("Opentrons flow rate", "Pipette flow rate in µL/s:",
                                                 parent=self.window, minvalue=0.01)

        def execute():
            ok = False
            msg = ""
            drv = self.current_device
            unsupported = f"{command} is not available for {self.device_type}"

            try:
                if self.device_type == "opentrons":
                    if command == 'aspirate':
                        ok = self.opentrons.aspirate(volume, source)
                        msg = f"Aspirated {volume}µL from {source}"
                    elif command == 'dispense':
                        ok = self.opentrons.dispense(volume, dest)
                        msg = f"Dispensed {volume}µL to {dest}"
                    elif command == 'pick_up_tip':
                        ok = self.opentrons.pick_up_tip(source)
                        msg = f"Picked up tip from {source}"
                    elif command == 'drop_tip':
                        ok = self.opentrons.drop_tip(dest)
                        msg = f"Dropped tip at {dest}"
                    elif command == 'home':
                        ok = self.opentrons.home()
                        msg = "Homed all axes"
                    elif command == 'mix':
                        ok = True
                        for _ in range(3):
                            ok = self.opentrons.aspirate(volume, source) and self.opentrons.dispense(volume, source)
                            if not ok:
                                break
                        msg = f"Mixed {volume}µL at {source}"

                elif self.device_type == "hamilton":
                    # needs PyLabRobot resources; text positions fail with a message (see HamiltonDriver)
                    if command == 'aspirate':
                        ok = self.hamilton.aspirate(1, volume, source)
                    elif command == 'dispense':
                        ok = self.hamilton.dispense(1, volume, dest)
                    elif command == 'pick_up_tip':
                        ok = self.hamilton.pick_up_tips(1, source)
                    elif command == 'drop_tip':
                        ok = self.hamilton.drop_tips(1, dest)
                    elif command == 'home':
                        ok = self.hamilton.home()
                    else:
                        self.hamilton.last_error = unsupported
                    msg = f"Hamilton {command}"

                elif self.device_type == "tecan":
                    if command == 'aspirate':
                        ok = self.tecan.aspirate(volume, source)
                    elif command == 'dispense':
                        ok = self.tecan.dispense(volume, dest)
                    elif command == 'home':
                        ok = self.tecan.home()
                    else:
                        self.tecan.last_error = unsupported
                    msg = f"Tecan {command}"
                else:
                    drv = None

                self._finish_step(bool(ok), command, msg, self._drv_error(drv, unsupported) if drv else unsupported,
                                  log_tag=command, volume_ul=volume, source=source, destination=dest,
                                  tip_used=self.tip_var.get())
                if ok and then:
                    then()

            except Exception as e:
                self.ui_queue.schedule(messagebox.showerror, "Command Error", str(e))

        threading.Thread(target=execute, daemon=True).start()

    def _quick_transfer(self, volume):
        """Quick transfer preset: aspirate, then dispense only if the aspirate succeeded."""
        self.volume_var.set(str(volume))
        self._liquid_command('aspirate', then=lambda: self._liquid_command('dispense'))

    def _pump_command(self, command, pump_type):
        """Execute pump command"""
        if not self.current_device:
            messagebox.showwarning("Not Connected", "Connect a pump first")
            return

        flow_rate = float(self.flow_rate_var.get())
        duration = float(self.duration_var.get())

        mf = self.masterflex
        if pump_type == "masterflex" and mf and command != 'stop' and not mf.ml_per_rev:
            mf.ml_per_rev = simpledialog.askfloat(
                "Tubing calibration", "mL delivered per pump revolution (from your tubing / calibration):",
                parent=self.window, minvalue=0.0001)

        def execute():
            ok = False
            msg = ""
            err = ""

            try:
                if pump_type == "masterflex" and self.masterflex:
                    pump = self.masterflex
                    if command == 'stop':
                        ok, msg = pump.stop(), "Stop command"
                    elif not pump.ml_per_rev:
                        ok, pump.last_error = False, "Masterflex: no tubing calibration (mL per revolution) entered"
                    elif command in ('start', 'forward', 'reverse'):
                        if command != 'start':
                            pump.set_direction(command == 'forward')
                        ok = pump.set_speed_rpm(flow_rate / pump.ml_per_rev) and pump.start()
                        msg = f"{command.capitalize()} at {pump.speed_rpm} rpm (target {flow_rate} mL/min)"
                    elif command == 'dispense':
                        volume_ml = duration * flow_rate / 60
                        ok, msg = pump.dispense_volume(volume_ml, flow_rate), f"Dispense {volume_ml:.3f} mL"
                    err = self._drv_error(pump)

                elif pump_type == "agrowtek" and self.agrowtek:
                    pump_num = int(self.pump_num_var.get() if hasattr(self, 'pump_num_var') else 1)
                    if command == 'start':
                        ok = self.agrowtek.set_pump_speed(pump_num, flow_rate) and self.agrowtek.start_pump(pump_num)
                        msg = f"Start pump {pump_num} at {flow_rate}%"
                    elif command == 'stop':
                        ok, msg = self.agrowtek.stop_pump(pump_num), f"Stop pump {pump_num}"
                    elif command == 'start_all':
                        ok = self.agrowtek.set_all_speeds(flow_rate) and self.agrowtek.start_all()
                        msg = f"Start all pumps at {flow_rate}%"
                    elif command == 'stop_all':
                        ok, msg = self.agrowtek.stop_all(), "Stop all pumps"
                    err = self._drv_error(self.agrowtek)
                else:
                    err = "no pump driver connected"

                self._finish_step(bool(ok), f"pump_{command}", msg or command, err, log_tag=pump_type,
                                  device=pump_type, unconfirmed=pump_type in self.UNCONFIRMED_TYPES,
                                  flow_rate_ml_min=flow_rate, duration_sec=duration)

            except Exception as e:
                self.ui_queue.schedule(messagebox.showerror, "Command Error", str(e))

        threading.Thread(target=execute, daemon=True).start()

    def _centrifuge_command(self, command):
        """Execute centrifuge command"""
        if not self.current_device or self.device_type != "vspin":
            messagebox.showwarning("Not Connected", "Connect VSpin first")
            return

        speed = int(self.speed_var.get())
        duration = int(self.time_var.get())

        def execute():
            try:
                v = self.agilent_vspin
                msg, ok = command, False
                if command == 'start':
                    ok = v.set_speed(speed) and v.set_time(duration) and v.start()
                    msg = f"Start: {speed} RPM for {duration} s"
                elif command == 'stop':
                    ok, msg = v.stop(), "Stop"
                elif command == 'open':
                    ok, msg = v.open_lid(), "Open lid"
                elif command == 'close':
                    ok, msg = v.close_lid(), "Close lid"
                elif command in ('load', 'unload') and hasattr(self, 'loader_pos_var'):
                    pos = int(self.loader_pos_var.get())
                    ok = v.load_plate(pos) if command == 'load' else v.unload_plate(pos)
                    msg = f"{command.capitalize()} plate, position {pos}"
                    if not v.has_loader:
                        ok, v.last_error = False, "no Access2 loader reported"
                self._finish_step(bool(ok), f"centrifuge_{command}", msg, self._drv_error(v), log_tag="centrifuge",
                                  device="Agilent VSpin", speed_rpm=speed, time_sec=duration)
            except Exception as e:
                self.ui_queue.schedule(messagebox.showerror, "Command Error", str(e))

        threading.Thread(target=execute, daemon=True).start()

    # ---- stage helpers ------------------------------------------------------
    def _stage_read(self):
        """Read the current position of the active stage as {'X','Y','Z': float or None}, or None if the read failed.
        A failed read is never turned into 0,0,0."""
        t, d = self.device_type, self.current_device
        if t == "asi" and self.asi_stage:
            pos = self.asi_stage.get_position()
            return None if pos is None else {'X': pos.get('X'), 'Y': pos.get('Y'), 'Z': pos.get('Z')}
        if t == "prior_stage" and self.prior_stage:
            pos = self.prior_stage.get_position()
            return None if pos is None else {'X': pos[0], 'Y': pos[1], 'Z': pos[2]}
        if t == "sutter_mp" and self.sutter_mp:
            pos = self.sutter_mp.get_position()
            return None if pos is None else {'X': pos[0], 'Y': pos[1], 'Z': pos[2]}
        if t == "marzhauser" and self.marzhauser:
            pos = self.marzhauser.get_position()
            return None if not pos else {'X': pos.get('X'), 'Y': pos.get('Y'), 'Z': pos.get('Z')}
        if t == "mmcore" and self.mmcore:
            xy = self.mmcore.get_xy_position()
            z = self.mmcore.get_z_position()
            return None if xy is None else {'X': xy[0], 'Y': xy[1], 'Z': z}
        return None

    def _stage_move_absolute(self):
        """Move stage to absolute position"""
        if not self.current_device:
            messagebox.showwarning("Not Connected", "Connect a stage first")
            return

        x = float(self.x_pos_var.get())
        y = float(self.y_pos_var.get())
        z = float(self.z_pos_var.get())

        def execute():
            try:
                ok, note = False, ""
                t = self.device_type
                if t == "asi" and self.asi_stage:
                    ok = all(self.asi_stage.move_absolute(a, v) for a, v in (('X', x), ('Y', y), ('Z', z)))
                    if ok and not self.asi_stage.wait_for_stop(120):
                        note = " (accepted; end of move not confirmed)"
                elif t == "prior_stage" and self.prior_stage:
                    ok = self.prior_stage.move_xy(x, y)
                    if ok and 'Z' in self.prior_stage.res_um:
                        ok = self.prior_stage.move_z(z)
                    elif ok:
                        note = " (Z skipped: the controller reports no Z axis)"
                elif t == "sutter_mp" and self.sutter_mp:
                    ok = self.sutter_mp.move_absolute(x, y, z)
                elif t == "marzhauser" and self.marzhauser:
                    ok = self.marzhauser.move_absolute(x, y, z)
                    if ok and not self.marzhauser.has_z:
                        note = " (Z skipped: the controller reports no Z axis)"
                elif t == "mmcore" and self.mmcore:
                    ok = self.mmcore.set_xy_position(x, y) and self.mmcore.set_z_position(z)
                drv = self.current_device
                self._finish_step(bool(ok), "move_absolute",
                                  f"Moved to X={x:.0f}, Y={y:.0f}, Z={z:.0f} µm{note}",
                                  self._drv_error(drv), log_tag="stage",
                                  unconfirmed=(t in self.UNCONFIRMED_TYPES), x_um=x, y_um=y, z_um=z)
            except Exception as e:
                self.ui_queue.schedule(messagebox.showerror, "Command Error", str(e))

        threading.Thread(target=execute, daemon=True).start()

    def _stage_get_position(self):
        """Get current stage position"""
        if not self.current_device:
            messagebox.showwarning("Not Connected", "Connect a stage first")
            return

        def execute():
            try:
                pos = self._stage_read()
                if pos is None:
                    self.ui_queue.schedule(self._add_to_log,
                                           f"[stage] FAILED: position read failed - {self._drv_error(self.current_device, 'no data')}")
                    return
                for axis, var in (('X', self.x_pos_var), ('Y', self.y_pos_var), ('Z', self.z_pos_var)):
                    if pos.get(axis) is not None:
                        self.ui_queue.schedule(var.set, f"{pos[axis]:.0f}")
                txt = ", ".join(f"{a}={pos[a]:.0f}" if pos.get(a) is not None else f"{a}=n/a" for a in 'XYZ')
                self.ui_queue.schedule(self._add_to_log, f"[stage] Position: {txt} µm")
            except Exception as e:
                self.ui_queue.schedule(messagebox.showerror, "Command Error", str(e))

        threading.Thread(target=execute, daemon=True).start()

    def _stage_home(self):
        """Home stage"""
        if not self.current_device:
            return

        def execute():
            try:
                t, ok = self.device_type, False
                if t == "asi" and self.asi_stage:
                    ok = self.asi_stage.home()
                elif t == "prior_stage" and self.prior_stage:
                    ok = self.prior_stage.home()
                elif t == "sutter_mp" and self.sutter_mp:
                    ok = self.sutter_mp.home()
                elif t == "marzhauser" and self.marzhauser:
                    ok = self.marzhauser.home()
                elif t == "mmcore" and self.mmcore:
                    ok = self.mmcore.home()
                self._finish_step(bool(ok), "home", "Home command", self._drv_error(self.current_device),
                                  log_tag="stage", unconfirmed=(t in self.UNCONFIRMED_TYPES))
            except Exception as e:
                self.ui_queue.schedule(messagebox.showerror, "Command Error", str(e))

        threading.Thread(target=execute, daemon=True).start()

    def _stage_jog(self, axis, distance):
        """Jog stage. A relative move is only sent after the current position was read successfully."""
        if not self.current_device:
            return

        def execute():
            try:
                t = self.device_type
                cur = self._stage_read()
                if cur is None:
                    self._finish_step(False, "jog", "", "position read failed - relative move blocked: "
                                      + self._drv_error(self.current_device, "no position"), log_tag="stage")
                    return
                if cur.get(axis) is None:
                    self._finish_step(False, "jog", "", f"{axis} position unknown - relative move blocked", log_tag="stage")
                    return
                ok = False
                if t == "asi" and self.asi_stage:
                    ok = self.asi_stage.move_relative(axis, distance)
                elif t == "prior_stage" and self.prior_stage:
                    d = {'X': 0.0, 'Y': 0.0, 'Z': 0.0}
                    d[axis] = distance
                    ok = self.prior_stage.move_relative(d['X'], d['Y'], d['Z'])
                elif t == "sutter_mp" and self.sutter_mp:
                    d = {'X': 0.0, 'Y': 0.0, 'Z': 0.0}
                    d[axis] = distance
                    ok = self.sutter_mp.move_relative(d['X'], d['Y'], d['Z'])
                elif t == "marzhauser" and self.marzhauser:
                    tgt = dict(cur)
                    tgt[axis] = cur[axis] + distance
                    ok = self.marzhauser.move_absolute(tgt['X'], tgt['Y'], tgt['Z'])   # Z None -> not sent
                elif t == "mmcore" and self.mmcore:
                    if axis == 'Z':
                        ok = self.mmcore.set_z_position(cur['Z'] + distance)
                    else:
                        ok = self.mmcore.set_xy_position(cur['X'] + (distance if axis == 'X' else 0),
                                                         cur['Y'] + (distance if axis == 'Y' else 0))
                self._finish_step(bool(ok), "jog", f"Jog {axis} {distance:+.0f} µm", self._drv_error(self.current_device),
                                  log_tag="stage", unconfirmed=(t in self.UNCONFIRMED_TYPES))
                if ok:
                    self._stage_get_position()

            except Exception as e:
                self.ui_queue.schedule(messagebox.showerror, "Command Error", str(e))

        threading.Thread(target=execute, daemon=True).start()

    def _imaging_snap(self):
        """Snap image with Micro-Manager"""
        if not self.current_device or self.device_type != "mmcore":
            messagebox.showwarning("Not Connected", "Connect Micro-Manager first")
            return

        exposure = float(self.exposure_var.get())

        def execute():
            try:
                self.mmcore.set_exposure(exposure)
                image = self.mmcore.snap_image()
                saved, filename, err = False, "", "image capture failed"

                if image.size > 0:
                    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                    filename = f"snap_{timestamp}.tif"
                    err = "no image library available (opencv-python or Pillow) - image not saved"
                    if DEPS['opencv']:
                        import cv2
                        saved = bool(cv2.imwrite(filename, image))
                        err = "" if saved else "cv2.imwrite failed"
                    else:
                        try:
                            from PIL import Image
                            Image.fromarray(image).save(filename)
                            saved = True
                            err = ""
                        except ImportError:
                            pass
                        except Exception as e:
                            err = f"image save failed: {e}"
                    saved = saved and os.path.exists(filename)
                self._finish_step(saved, "snap", f"Image captured: {filename}", err, log_tag="imaging",
                                  device="Micro-Manager", exposure_ms=exposure,
                                  image_path=filename if saved else "")
                self.measurements[-1].device_model = self.mmcore.camera_model

            except Exception as e:
                self.ui_queue.schedule(messagebox.showerror, "Command Error", str(e))

        threading.Thread(target=execute, daemon=True).start()

    def _imaging_live(self):
        """Toggle live mode"""
        if not self.current_device or self.device_type != "mmcore":
            return

        def execute():
            try:
                if hasattr(self, '_live_active') and self._live_active:
                    self.mmcore.stop_live()
                    self._live_active = False
                    self.ui_queue.schedule(self._add_to_log, "[imaging] Live stopped")
                else:
                    self.mmcore.start_live()
                    self._live_active = True
                    self.ui_queue.schedule(self._add_to_log, "[imaging] Live started")

                    # Start live update loop
                    self._update_live_preview()

            except Exception as e:
                self.ui_queue.schedule(messagebox.showerror, "Command Error", str(e))

        threading.Thread(target=execute, daemon=True).start()

    def _update_live_preview(self):
        """Update live preview (called periodically)"""
        if not hasattr(self, '_live_active') or not self._live_active:
            return

        if self.mmcore and self.device_type == "mmcore":
            try:
                image = self.mmcore.get_live_image()
                if image.size > 0:
                    # Convert to PhotoImage and update preview
                    # This is simplified - real implementation would use PIL
                    pass
            except:
                pass

        self.window.after(100, self._update_live_preview)

    def _imaging_set_filter(self):
        """Set filter wheel position"""
        if not self.current_device:
            return

        position = int(self.filter_var.get())

        def execute():
            try:
                t, ok, drv = self.device_type, False, self.current_device
                if t == "sutter" and self.sutter_filter:
                    ok = self.sutter_filter.set_position(position)
                elif t == "prior_filter" and self.prior_filter:
                    ok = self.prior_filter.set_filter(position)
                elif t == "ludl" and self.ludl_filter:
                    ok = self.ludl_filter.set_filter(position)
                elif t == "mmcore" and self.mmcore:
                    ok = self.mmcore.set_filter_position(position)
                else:
                    drv = None
                self._finish_step(bool(ok), "set_filter", f"Set to position {position}",
                                  self._drv_error(drv, f"{t} has no filter wheel"), log_tag="filter",
                                  unconfirmed=(t in self.UNCONFIRMED_TYPES), channel=str(position))

            except Exception as e:
                self.ui_queue.schedule(messagebox.showerror, "Command Error", str(e))

        threading.Thread(target=execute, daemon=True).start()

    def _imaging_set_led(self):
        """Set LED intensity"""
        if not self.current_device or self.device_type != "cooled":
            return

        channel = int(self.led_channel_var.get())
        intensity = float(self.led_intensity_var.get())

        def execute():
            try:
                ok = self.cooled_led.set_intensity(channel, intensity)
                self._finish_step(bool(ok), "set_led", f"Channel {channel} set to {intensity}%",
                                  self._drv_error(self.cooled_led), log_tag="LED", channel=str(channel))
            except Exception as e:
                self.ui_queue.schedule(messagebox.showerror, "Command Error", str(e))

        threading.Thread(target=execute, daemon=True).start()

    def _imaging_shutter(self, open_shutter):
        """Open/close shutter"""
        if not self.current_device:
            return

        def execute():
            try:
                t, ok, err = self.device_type, False, ""
                if t == "sutter" and self.sutter_filter:
                    ok = self.sutter_filter.shutter_open() if open_shutter else self.sutter_filter.shutter_close()
                    err = self._drv_error(self.sutter_filter)
                elif t == "prior_filter" and self.prior_filter:
                    ok = self.prior_filter.shutter_open() if open_shutter else self.prior_filter.shutter_close()
                    err = self._drv_error(self.prior_filter)
                elif t == "ludl" and self.ludl_filter:
                    ok = self.ludl_filter.shutter_open() if open_shutter else self.ludl_filter.shutter_close()
                    err = self._drv_error(self.ludl_filter)
                elif t == "cooled" and self.cooled_led:
                    ok = self.cooled_led.shutter_open() if open_shutter else self.cooled_led.shutter_close()
                    err = self._drv_error(self.cooled_led)
                elif t == "mmcore" and self.mmcore:
                    ok = self.mmcore.set_shutter_open(open_shutter)
                    err = self._drv_error(self.mmcore)
                else:
                    err = f"{t or 'this device'} has no shutter"

                state = "opened" if open_shutter else "closed"
                self._finish_step(bool(ok), "shutter", f"Shutter {state}", err, log_tag="shutter",
                                  unconfirmed=(t in self.UNCONFIRMED_TYPES))

            except Exception as e:
                self.ui_queue.schedule(messagebox.showerror, "Command Error", str(e))

        threading.Thread(target=execute, daemon=True).start()

    # ========================================================================
    # SEQUENCE METHODS
    # ========================================================================

    def _add_to_sequence(self):
        """Add current step to sequence"""
        step_desc = f"{datetime.now().strftime('%H:%M:%S')} - {self.device_type}: {self.volume_var.get()}µL from {self.source_var.get()} to {self.dest_var.get()}"
        self.sequence_listbox.insert(tk.END, step_desc)
        self._add_to_log(f"Added to sequence: {step_desc}")

    def _remove_from_sequence(self):
        """Remove selected step from sequence"""
        selection = self.sequence_listbox.curselection()
        if selection:
            self.sequence_listbox.delete(selection[0])

    def _clear_sequence(self):
        """Clear all steps from sequence"""
        self.sequence_listbox.delete(0, tk.END)

    def _run_protocol(self):
        """Running a sequence is not implemented: the list holds text descriptions only (no stored parameters
        and no step interpreter), so nothing can be sent to a device. Say so instead of simulating a run."""
        steps = self.sequence_listbox.get(0, tk.END)
        if not steps:
            messagebox.showwarning("Empty Sequence", "Add steps to the sequence first")
            return
        msg = ("Protocol NOT run: sequence steps are text descriptions only; running them is not implemented, "
               "nothing was sent to any device")
        self._update_status(f"❌ {msg}", "#e74c3c")
        self._add_to_log(msg)
        messagebox.showwarning("Protocol not run", msg)

    def _stop_protocol(self):
        """Nothing runs a protocol, so there is nothing to stop. Stop a device from its own tab."""
        self._update_status("No protocol is running (protocol execution is not implemented)", "#e74c3c")

    def _save_protocol(self):
        """Save protocol to file"""
        steps = self.sequence_listbox.get(0, tk.END)
        if not steps:
            return

        filename = filedialog.asksaveasfilename(
            defaultextension=".json",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")]
        )

        if filename:
            protocol = {
                'name': self.protocol_name_var.get(),
                'timestamp': datetime.now().isoformat(),
                'steps': list(steps)
            }
            with open(filename, 'w') as f:
                json.dump(protocol, f, indent=2)
            self._add_to_log(f"Protocol saved: {filename}")

    def _load_protocol(self):
        """Load protocol from file"""
        filename = filedialog.askopenfilename(
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")]
        )

        if filename:
            with open(filename, 'r') as f:
                protocol = json.load(f)

            self.protocol_name_var.set(protocol.get('name', 'Loaded Protocol'))
            self._clear_sequence()
            for step in protocol.get('steps', []):
                self.sequence_listbox.insert(tk.END, step)

            self._add_to_log(f"Protocol loaded: {filename}")

    # ========================================================================
    # LOGGING METHODS
    # ========================================================================

    def _add_to_log(self, message):
        """Add message to log listbox"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.log_listbox.insert(0, f"[{timestamp}] {message}")
        if self.log_listbox.size() > 100:
            self.log_listbox.delete(100, tk.END)
        self.stats_label.config(text=f"📊 {len(self.measurements)} steps logged")

    def _clear_log(self):
        """Clear the log"""
        self.log_listbox.delete(0, tk.END)

    def _copy_log(self):
        """Copy log to clipboard"""
        items = self.log_listbox.get(0, tk.END)
        if items:
            text = '\n'.join(items)
            self.window.clipboard_clear()
            self.window.clipboard_append(text)
            self._update_status("Log copied to clipboard")

    def _update_status(self, message, color=None):
        """Update status bar"""
        self.status_var.set(message)
        if color and self.status_indicator:
            self.status_indicator.config(fg=color)

    # ========================================================================
    # DATA EXPORT
    # ========================================================================

    def send_to_table(self):
        """Send measurements to main table"""
        if not self.measurements:
            messagebox.showwarning("No Data", "No measurements to send")
            return

        data = [m.to_dict() for m in self.measurements]

        try:
            self.app.import_data_from_plugin(data)
            self._update_status(f"✅ Sent {len(data)} steps to main table")
        except AttributeError:
            messagebox.showwarning("Integration", "Main app: import_data_from_plugin() required")
        except Exception as e:
            messagebox.showerror("Error", str(e))

    def collect_data(self) -> List[Dict]:
        return [m.to_dict() for m in self.measurements]

    def _on_close(self):
        """Clean up on close"""
        # Disconnect all devices
        for device in [self.opentrons, self.hamilton, self.tecan, self.masterflex,
                      self.agrowtek, self.agilent_vspin, self.brooks, self.asi_stage,
                      self.prior_stage, self.marzhauser, self.sutter_filter,
                      self.cooled_led, self.prior_filter, self.ludl_filter, self.mmcore, self.sutter_mp]:
            if device and hasattr(device, 'disconnect'):
                try:
                    device.disconnect()
                except:
                    pass

        if self.window:
            self.window.destroy()
            self.window = None

# ============================================================================
# SIMPLE PLUGIN REGISTRATION - NO DUPLICATES
# ============================================================================

def setup_plugin(main_app):
    """Register plugin - simple, no duplicates"""

    # Create plugin instance
    plugin = MolecularBiologyUnifiedSuitePlugin(main_app)

    # Add to left panel if available
    if hasattr(main_app, 'left') and main_app.left is not None:
        main_app.left.add_hardware_button(
            name=PLUGIN_INFO.get("name", "Molecular Biology & Lab"),
            icon=PLUGIN_INFO.get("icon", "🧬"),
            command=plugin.show_interface
        )
        print(f"✅ Added: {PLUGIN_INFO.get('name')}")

    return plugin
