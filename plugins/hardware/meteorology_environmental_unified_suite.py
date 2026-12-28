"""
METEOROLOGY & ENVIRONMENTAL MONITORING UNIFIED SUITE v1.5.0 - PRODUCTION
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
✓ POLISHED: Robust WeatherFlow parsing (obs_air/obs_sky, partial packets)
✓ POLISHED: Fine Offset soil calibration (per-model lookup + user calibration)
✓ POLISHED: Oregon Scientific parsing (weewx-derived, multi-model support)
✓ UI ICONS: Visual indicators for all measurements (🌡️ 💧 🌬️ etc.)
✓ TIMESTAMPS: Per-station last update in selector
✓ STATION PANEL: Connection status, battery, RSSI at a glance
✓ CLOUD: Retry logic + exponential backoff + softwaretype tagging
✓ LOCATION: Indoor/Outdoor/Greenhouse tagging per station
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""

# ============================================================================
# PLUGIN METADATA
# ============================================================================
PLUGIN_INFO = {
    "id": "meteorology_environmental_unified_suite",
    "name": "Meteorology & Environment",
    "field": "Meteorology & Environmental Science",
    "category": "hardware",
    "icon": "🌦️",
    "version": "1.5.0",
    "author": "Environmental Monitoring Team",
    "description": "Multi-station · Soil/Lightning/Gusts · Cloud · Indoor/Outdoor",
    "requires": ["numpy", "pandas", "pyserial", "requests"],
    "optional": [
        "pywws", "ambient-api", "weewx", "meteostat",
        "metpy", "python-metar", "pymodbus", "smbus2",
        "bme280", "bme680", "sensirion-i2c", "pyusb", "hid"
    ],
    "compact": True,
    "window_size": "600x480"
}

# ============================================================================
# PREVENT DOUBLE REGISTRATION
# ============================================================================
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
import numpy as np
import pandas as pd
from datetime import datetime, timedelta
import time
import threading
import queue
import subprocess
import sys
import os
from pathlib import Path
import platform
import struct
import socket
import json
import requests
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple, Any, Set

# ============================================================================
# CROSS-PLATFORM CHECK
# ============================================================================
IS_WINDOWS = platform.system() == 'Windows'
IS_LINUX = platform.system() == 'Linux'
IS_MAC = platform.system() == 'Darwin'

# ============================================================================
# THREAD-SAFE UI QUEUE
# ============================================================================
class ThreadSafeUI:
    """Thread-safe UI updates using queue"""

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
        """Schedule a UI update from any thread"""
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
# DEPENDENCY CHECK
# ============================================================================
def check_dependencies():
    deps = {
        'numpy': False, 'pandas': False, 'pyserial': False, 'requests': False,
        'pywws': False, 'ambient_api': False,
        'meteostat': False, 'metpy': False, 'python_metar': False,
        'pymodbus': False, 'smbus2': False, 'bme280': False,
        'bme680': False, 'sensirion_i2c': False, 'pyusb': False, 'hid': False
    }
    try: import numpy; deps['numpy'] = True
    except: pass
    try: import pandas; deps['pandas'] = True
    except: pass
    try: import serial; deps['pyserial'] = True
    except: pass
    try: import requests; deps['requests'] = True
    except: pass
    try: import pywws; deps['pywws'] = True
    except: pass
    try: from ambient_api import AmbientAPI; deps['ambient_api'] = True
    except: pass
    try: import meteostat; deps['meteostat'] = True
    except: pass
    try: import metpy; deps['metpy'] = True
    except: pass
    try: import metar; deps['python_metar'] = True
    except: pass
    try: from pymodbus.client import ModbusSerialClient; deps['pymodbus'] = True
    except: pass
    try: import smbus2; deps['smbus2'] = True
    except: pass
    try: import bme280; deps['bme280'] = True
    except: pass
    try: import bme680; deps['bme680'] = True
    except: pass
    try: import sensirion_i2c; deps['sensirion_i2c'] = True
    except: pass
    try: import usb.core; deps['pyusb'] = True
    except: pass
    try: import hid; deps['hid'] = True
    except: pass
    return deps

DEPS = check_dependencies()

# ============================================================================
# ENHANCED MEASUREMENT DATA CLASS (with location tagging)
# ============================================================================
@dataclass
class EnvironmentalMeasurement:
    timestamp: datetime
    station_id: str
    station_name: str = ""
    device_type: str = ""
    manufacturer: str = ""
    model: str = ""

    # Location tagging
    location: str = "outdoor"  # "outdoor", "indoor", "greenhouse"

    # Core measurements
    temperature_c: Optional[float] = None
    relative_humidity_pct: Optional[float] = None
    pressure_hpa: Optional[float] = None
    wind_speed_ms: Optional[float] = None
    wind_gust_ms: Optional[float] = None
    wind_direction_deg: Optional[float] = None
    rainfall_mm: Optional[float] = None
    solar_radiation_w_m2: Optional[float] = None
    uv_index: Optional[float] = None

    # Soil and vegetation sensors
    soil_moisture_pct: Optional[float] = None
    soil_temperature_c: Optional[float] = None
    leaf_wetness_pct: Optional[float] = None

    # Lightning detection
    lightning_strike_count: Optional[int] = None
    lightning_distance_km: Optional[float] = None

    # Gas sensors
    co2_ppm: Optional[float] = None
    gas_resistance_ohm: Optional[float] = None
    voc_index: Optional[float] = None
    pm2_5: Optional[float] = None
    pm10: Optional[float] = None

    # Quality
    quality_flag: str = "good"
    battery_voltage: Optional[float] = None
    rssi: Optional[int] = None
    uptime_days: Optional[float] = None

    # only set by drivers whose source provides them
    altimeter_hpa: Optional[float] = None      # sea-level adjusted pressure
    rain_total_mm: Optional[float] = None      # station's cumulative rain counter

    def to_dict(self) -> Dict[str, str]:
        d = {'Timestamp': self.timestamp.isoformat() if self.timestamp else '',
             'Station_ID': self.station_id, 'Station_Name': self.station_name,
             'Location': self.location, 'Device': f"{self.manufacturer} {self.model}".strip()}
        for k, v in self.__dict__.items():
            if v is not None and k not in d and not k.startswith('_') and k != 'quality_flag':
                d[k] = f"{v:.2f}" if isinstance(v, float) else str(v)
        d['Quality'] = self.quality_flag
        return d

    def calculate_derived_metrics(self):
        """Calculate derived meteorological values"""
        # Dew point calculation (Magnus formula)
        if self.temperature_c is not None and self.relative_humidity_pct is not None:
            a = 17.27
            b = 237.7
            alpha = (a * self.temperature_c) / (b + self.temperature_c) + \
                   np.log(self.relative_humidity_pct / 100.0)
            self.dew_point_c = (b * alpha) / (a - alpha)

        # Heat index (if temperature > 27°C)
        if self.temperature_c is not None and self.temperature_c > 27 and self.relative_humidity_pct is not None:
            Tf = self.temperature_c * 9/5 + 32
            hi_f = -42.379 + 2.04901523*Tf + 10.14333127*self.relative_humidity_pct - 0.22475541*Tf*self.relative_humidity_pct - 6.83783e-3*Tf**2 - 5.481717e-2*self.relative_humidity_pct**2 + 1.22874e-3*Tf**2*self.relative_humidity_pct + 8.5282e-4*Tf*self.relative_humidity_pct**2 - 1.99e-6*Tf**2*self.relative_humidity_pct**2
            self.heat_index_c = (hi_f - 32) * 5/9

        # Wind chill (if temperature < 10°C and wind > 1.34 m/s)
        if (self.temperature_c is not None and self.temperature_c < 10 and
            self.wind_speed_ms is not None and self.wind_speed_ms > 1.34):
            self.wind_chill_c = 13.12 + 0.6215*self.temperature_c - 11.37*self.wind_speed_ms**0.16 + 0.3965*self.temperature_c*self.wind_speed_ms**0.16

        return self

# ============================================================================
# ENHANCED CLOUD UPLOADER (with retry logic + softwaretype)
# ============================================================================
class WeatherUndergroundUploader:
    """Upload data to Weather Underground (PWS) with retry logic"""

    def __init__(self, station_id: str, password: str):
        self.station_id = station_id
        self.password = password
        self.base_url = "https://weatherstation.wunderground.com/weatherstation/updateweatherstation.php"
        self.max_retries = 3
        self.backoff_factor = 2

    def upload(self, meas: EnvironmentalMeasurement) -> Tuple[bool, str]:
        """Upload measurement to WU with retry logic"""
        for attempt in range(self.max_retries):
            try:
                params = {
                    'ID': self.station_id,
                    'PASSWORD': self.password,
                    'dateutc': time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime(meas.timestamp.timestamp())),
                    'action': 'updateraw',
                    'softwaretype': 'Sefy%20Meteorology%20Suite%20v1.3.0'
                }

                if meas.temperature_c is not None:
                    params['tempf'] = round(meas.temperature_c * 9/5 + 32, 1)
                if meas.relative_humidity_pct is not None:
                    params['humidity'] = round(meas.relative_humidity_pct)
                if meas.pressure_hpa is not None:
                    params['baromin'] = round(meas.pressure_hpa * 0.02953, 3)
                if meas.wind_speed_ms is not None:
                    params['windspeedmph'] = round(meas.wind_speed_ms * 2.23694, 1)
                if meas.wind_gust_ms is not None:
                    params['windgustmph'] = round(meas.wind_gust_ms * 2.23694, 1)
                if meas.wind_direction_deg is not None:
                    params['winddir'] = round(meas.wind_direction_deg)
                if meas.solar_radiation_w_m2 is not None:
                    params['solarradiation'] = round(meas.solar_radiation_w_m2)
                if meas.uv_index is not None:
                    params['UV'] = round(meas.uv_index, 1)

                response = requests.get(self.base_url, params=params, timeout=10)
                if response.status_code == 200 and 'success' in response.text.lower():
                    return True, f"WU uploaded (attempt {attempt+1})"
                else:
                    if attempt < self.max_retries - 1:
                        time.sleep(self.backoff_factor ** attempt)
                    continue

            except Exception as e:
                if attempt < self.max_retries - 1:
                    time.sleep(self.backoff_factor ** attempt)
                else:
                    return False, f"WU failed: {str(e)}"

        return False, "WU upload failed after retries"


class CWOPUploader:
    """Upload to Citizen Weather Observer Program (CWOP/APRS)

    Login and line format: "Connecting to APRS-IS", https://aprs-is.net/Connecting.aspx
    "# logresp call verified|unverified": https://aprs-is.net/ServerDesign.aspx
    Weather packet: CWOP Guide, section 6b "APRS File Format Protocol",
    https://www.weather.gov/media/epz/mesonet/CWOP-OfficialGuide.pdf
    Passcode -1 for non-ham CW stations and '...' for missing values: weewx src/weewx/restx.py (CWOPThread),
    https://github.com/weewx/weewx
    APRS-IS sends no receipt for individual packets, so delivery is never claimed.
    """

    def __init__(self, station_id: str, passcode: str, server="cwop.aprs.net", port=14580,
                 latitude: Optional[float] = None, longitude: Optional[float] = None):
        self.station_id = station_id.strip().upper()
        self.passcode = str(passcode).strip()
        self.server = server
        self.port = port
        self.latitude = latitude
        self.longitude = longitude
        self.socket = None
        self.last_error = ""

    @staticmethod
    def valid_position(lat, lon) -> bool:
        return (lat is not None and lon is not None and -90 <= lat <= 90 and -180 <= lon <= 180
                and not (lat == 0 and lon == 0))

    @staticmethod
    def _ddmm(value, degree_digits, positive, negative) -> str:
        hundredths = round(abs(value) * 6000)          # hundredths of a minute
        deg, rest = divmod(hundredths, 6000)
        return f"{deg:0{degree_digits}d}{rest / 100:05.2f}{positive if value >= 0 else negative}"

    def build_packet(self, meas: EnvironmentalMeasurement) -> str:
        def three(v):
            return "..." if v is None or not -99 <= round(v) <= 999 else f"{round(v):03d}"
        mph = lambda v: None if v is None else v * 2.23694
        temp_f = None if meas.temperature_c is None else meas.temperature_c * 9 / 5 + 32
        baro = "....." if meas.altimeter_hpa is None else f"{round(meas.altimeter_hpa * 10):05d}"
        hum = ".." if meas.relative_humidity_pct is None else f"{round(meas.relative_humidity_pct) % 100:02d}"
        return (f"{self.station_id}>APRS,TCPIP*:@"
                + time.strftime("%d%H%M", time.gmtime(meas.timestamp.timestamp())) + "z"
                + self._ddmm(self.latitude, 2, "N", "S") + "/" + self._ddmm(self.longitude, 3, "E", "W")
                + f"_{three(meas.wind_direction_deg)}/{three(mph(meas.wind_speed_ms))}"
                + f"g{three(mph(meas.wind_gust_ms))}t{three(temp_f)}b{baro}h{hum}\r\n")

    def _read_line(self, buf: bytearray) -> str:
        while b"\n" not in buf:
            chunk = self.socket.recv(1024)
            if not chunk:
                raise OSError("server closed the connection")
            buf.extend(chunk)
        line, _, rest = bytes(buf).partition(b"\n")
        buf[:] = rest
        return line.decode("ascii", errors="replace").strip()

    def connect(self) -> bool:
        """Connect and log in; True only after the server's logresp line accepts the login."""
        self.last_error = ""
        try:
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.socket.settimeout(10)
            self.socket.connect((self.server, self.port))
            buf = bytearray()
            if not self._read_line(buf).startswith("#"):
                self.last_error = "not an APRS-IS server"
            else:
                login = f"user {self.station_id} pass {self.passcode} vers ScientificToolkit 1.5\r\n"
                self.socket.sendall(login.encode("ascii"))
                for _ in range(10):
                    words = self._read_line(buf).replace(",", " ").split()
                    if words[:2] == ["#", "logresp"] and len(words) >= 4:
                        if words[2].upper() != self.station_id:
                            self.last_error = "login reply was for another station"
                        elif words[3] != "verified" and self.passcode != "-1":
                            self.last_error = "passcode rejected (unverified)"
                        else:
                            return True
                        break
                else:
                    self.last_error = "no login reply from server"
        except Exception as e:
            self.last_error = str(e)
        self.disconnect()
        return False

    def upload(self, meas: EnvironmentalMeasurement) -> Tuple[bool, str]:
        """Send one weather packet. True means handed to a server that accepted the login."""
        if not self.valid_position(self.latitude, self.longitude):
            return False, "CWOP not sent: enter your station's real position first (Test Upload asks for it)"
        if all(v is None for v in (meas.temperature_c, meas.wind_speed_ms, meas.wind_gust_ms,
                                   meas.relative_humidity_pct, meas.altimeter_hpa)):
            return False, "CWOP not sent: the reading has no weather values"
        if not self.connect():
            return False, f"CWOP not sent: {self.last_error}"
        try:
            self.socket.sendall(self.build_packet(meas).encode("ascii"))
            return True, "CWOP packet sent; the server gives no receipt, so delivery is not confirmed"
        except Exception as e:
            return False, f"CWOP failed: {e}"
        finally:
            self.disconnect()

    def disconnect(self):
        if self.socket:
            try:
                self.socket.close()
            except:
                pass
            self.socket = None


class EcowittCloudUploader:
    """Upload to Ecowitt cloud (for Fine Offset/Ecowitt stations)"""

    def __init__(self, station_mac: str, application_key: str):
        self.station_mac = station_mac
        self.application_key = application_key
        self.base_url = "https://api.ecowitt.net/api/v3/device/real_time"
        self.max_retries = 3
        self.backoff_factor = 2

    def upload(self, meas: EnvironmentalMeasurement) -> Tuple[bool, str]:
        """No upload protocol is verified for api.ecowitt.net (the URL above reads data); nothing is sent."""
        return False, "Ecowitt cloud: upload is not implemented yet - no verified protocol"

# ============================================================================
# ENHANCED WEATHERFLOW DRIVER (with obs_air/obs_sky and partial packet handling)
# ============================================================================
class WeatherFlowDriver:
    """
    WeatherFlow Smart Weather stations - ENHANCED PARSING
    - Handles obs_air, obs_sky, obs_st separately
    - Partial packet recovery
    - Separate Tempest modules
    """

    def __init__(self, host="0.0.0.0", port=50222, model="Tempest"):
        self.host = host
        self.port = port
        self.model = model
        self.connected = False
        self.socket = None
        self.listener_thread = None
        self.running = False

        # Separate module data
        self.air_data = {}
        self.sky_data = {}
        self.st_data = {}

        self.last_data = None
        self.last_rapid_wind = None
        self.lightning_strikes = []
        self.station_id = f"WF-{model}-{int(time.time())}"
        self.station_name = f"WeatherFlow {model}"
        self.connect_timeout = 15.0
        self._heard = threading.Event()

    def connect(self) -> Tuple[bool, str]:
        """Start UDP listener for WeatherFlow broadcast"""
        try:
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.socket.settimeout(1.0)
            self.socket.bind((self.host, self.port))

            self.running = True
            self._heard.clear()

            self.listener_thread = threading.Thread(target=self._listen_loop, daemon=True)
            self.listener_thread.start()

            if not self._heard.wait(self.connect_timeout):
                self.disconnect()
                return False, (f"WeatherFlow: no hub broadcast heard on UDP {self.port} "
                               f"within {self.connect_timeout:.0f} s")
            self.connected = True
            return True, f"WeatherFlow {self.model}: hub heard on UDP {self.port}"

        except Exception as e:
            self.disconnect()
            return False, str(e)

    def _listen_loop(self):
        """Each UDP datagram is one JSON message."""
        while self.running and self.socket:
            try:
                data, addr = self.socket.recvfrom(4096)
                message = json.loads(data.decode('utf-8'))
                if isinstance(message, dict) and 'type' in message and 'serial_number' in message:
                    self._heard.set()
                    self._parse_message(message, addr)
            except socket.timeout:
                continue
            except ValueError:
                continue
            except Exception:
                if self.running:
                    time.sleep(0.1)

    def _parse_message(self, message: dict, addr: tuple):
        """Field positions from the "Observation Value Layout" tables of the v171 reference."""
        try:
            msg_type = message.get('type')

            def row(n):
                data = message.get('obs', [[]])[0]
                return data if len(data) >= n else None

            if msg_type == 'obs_st':
                d = row(18)
                if not d:
                    return
                self.st_data = {'time': d[0], 'wind_speed': d[2], 'wind_gust': d[3], 'wind_dir': d[4],
                                'pressure': d[6], 'temp': d[7], 'humidity': d[8], 'uv': d[10], 'solar_rad': d[11],
                                'rain': d[12], 'lightning_dist': d[14], 'lightning_count': d[15], 'battery': d[16]}
            elif msg_type == 'obs_air':
                d = row(8)
                if not d:
                    return
                self.air_data = {'time': d[0], 'pressure': d[1], 'temp': d[2], 'humidity': d[3],
                                 'lightning_count': d[4], 'lightning_dist': d[5], 'battery': d[6]}
            elif msg_type == 'obs_sky':
                d = row(14)
                if not d:
                    return
                self.sky_data = {'time': d[0], 'uv': d[2], 'rain': d[3], 'wind_speed': d[5], 'wind_gust': d[6],
                                 'wind_dir': d[7], 'battery': d[8], 'solar_rad': d[10]}
            elif msg_type == 'rapid_wind':
                d = message.get('ob', [])
                if len(d) >= 3:
                    self.last_rapid_wind = {'speed': d[1], 'direction': d[2], 'timestamp': datetime.now()}
                return
            elif msg_type == 'evt_strike':
                d = message.get('evt', [])
                if len(d) >= 3:
                    self.lightning_strikes.append({'timestamp': datetime.now(), 'distance_km': d[1], 'energy': d[2]})
                    del self.lightning_strikes[:-10]
                return
            else:
                return

            self._combine_data()

        except Exception as e:
            print(f"WeatherFlow parse error: {e}")

    def _combine_data(self):
        """Combine data from all modules into single measurement"""
        sources = [d for d in (self.st_data, self.air_data, self.sky_data) if d]
        if not sources:
            return
        v = {}
        for d in sources:
            for k, val in d.items():
                if v.get(k) is None:
                    v[k] = val
        count = v.get('lightning_count')
        meas = EnvironmentalMeasurement(
            timestamp=datetime.fromtimestamp(max(d['time'] for d in sources)),
            station_id=self.station_id,
            station_name=self.station_name,
            device_type="WeatherStation",
            manufacturer="WeatherFlow",
            model=self.model,
            temperature_c=v.get('temp'),
            relative_humidity_pct=v.get('humidity'),
            pressure_hpa=v.get('pressure'),           # station pressure, MB
            wind_speed_ms=v.get('wind_speed'),        # average over the report interval
            wind_gust_ms=v.get('wind_gust'),
            wind_direction_deg=v.get('wind_dir'),
            rainfall_mm=v.get('rain'),                # amount over the previous minute
            solar_radiation_w_m2=v.get('solar_rad'),
            uv_index=v.get('uv'),
            lightning_strike_count=count,
            lightning_distance_km=v.get('lightning_dist') if count else None,
            battery_voltage=v.get('battery'),
        )
        self.last_data = meas.calculate_derived_metrics()

    def read_live_data(self) -> Optional[EnvironmentalMeasurement]:
        return self.last_data

    def get_rapid_wind(self) -> Optional[Dict]:
        return self.last_rapid_wind

    def get_lightning_strikes(self) -> List[Dict]:
        return self.lightning_strikes

    def disconnect(self):
        self.running = False
        if self.socket:
            try:
                self.socket.close()
            except:
                pass
            self.socket = None
        self.connected = False

# ============================================================================
# ENHANCED FINE OFFSET DRIVER (with soil calibration)
# ============================================================================
class FineOffsetDriver:
    """
    Fine Offset Electronics weather stations
    Enhanced with soil moisture calibration per model
    """

    # USB protocol: WeeWX driver source src/weewx/drivers/fousb.py (FineOffsetUSB; _read_usb_block,
    # reading_format, lo_fix_format), https://github.com/weewx/weewx
    FINE_OFFSET_IDS = [
        (0x1941, 0x8021, "WH1080/2080/3080"),
    ]

    SOIL_CALIBRATION = {
        "WH3080": (0, 200, 0, 100),
        "WH4000": (200, 800, 0, 100),
        "default": (0, 200, 0, 100)
    }

    def __init__(self, port=None, model="WH3080", soil_cal_factor=None):
        self.port = port
        self.model = model
        self.connected = False
        self.serial_conn = None
        self.hid_device = None
        self.station_id = f"FO-{model}-{int(time.time())}"
        self.has_soil_sensors = any(m in str(model) for m in ("WH3080", "WH4000"))
        self.soil_cal_factor = soil_cal_factor

    def _calibrate_soil_moisture(self, raw_value: int) -> Optional[float]:
        """Convert raw soil sensor value to percentage with calibration"""
        if raw_value is None or raw_value == 0xFFFF:
            return None

        cal = next((v for k, v in self.SOIL_CALIBRATION.items() if k != "default" and k in str(self.model)), self.SOIL_CALIBRATION["default"])
        raw_min, raw_max, pct_min, pct_max = cal

        if self.soil_cal_factor is not None:
            raw_max = raw_max * self.soil_cal_factor

        raw_value = max(raw_min, min(raw_max, raw_value))

        if raw_max == raw_min:
            return 0.0
        pct = pct_min + (pct_max - pct_min) * (raw_value - raw_min) / (raw_max - raw_min)

        return round(pct, 1)

    def connect(self) -> Tuple[bool, str]:
        """Open the USB console and read its memory; success needs a real reply."""
        if self.port and "HID" not in self.port.upper() and "USB" != self.port.upper():
            return False, ("Fine Offset: serial-port reading is not implemented - no verified protocol. "
                           "Connect the console by USB and leave Port empty")
        try:
            import usb.core
            import usb.util
        except ImportError:
            return False, "pyusb not installed - run: pip install pyusb"
        try:
            vid, pid, _ = self.FINE_OFFSET_IDS[0]
            dev = usb.core.find(idVendor=vid, idProduct=pid)
            if dev is None:
                return False, "No Fine Offset USB console (1941:8021) found"
            try:
                if dev.is_kernel_driver_active(0):
                    dev.detach_kernel_driver(0)
            except NotImplementedError:
                pass
            usb.util.claim_interface(dev, 0)
            self.hid_device = dev
            self._current_record_address()
            self.connected = True
            return True, f"Fine Offset {self.model} connected via USB"
        except Exception as e:
            self.disconnect()
            return False, f"Fine Offset: {e}"

    def _read_block(self, address: int) -> bytes:
        """32 bytes of console memory: command A1 hi lo 20 A1 hi lo 20, reply on endpoint 0x81."""
        hi, lo = (address >> 8) & 0xFF, address & 0xFF
        previous = None
        for _ in range(3):          # read until stable, the console may be writing
            self.hid_device.ctrl_transfer(0x21, 0x09, 0x200, 0, bytes([0xA1, hi, lo, 0x20] * 2), 1000)
            block = bytes(self.hid_device.read(0x81, 0x20, 5000))
            if len(block) != 0x20:
                raise IOError("short reply from console")
            if block == previous:
                break
            previous = block
        return block

    def _current_record_address(self) -> int:
        fixed = self._read_block(0x0000)
        ptr = fixed[30] | (fixed[31] << 8)      # 'current_pos'
        if not 0x100 <= ptr <= 0xFFFF:
            raise IOError("console memory does not look like a WH1080-family station")
        return ptr

    @staticmethod
    def decode_record(raw: bytes, is_3080: bool) -> Dict:
        """reading_format['1080'] / ['3080']; None = the console marks the value invalid."""
        def us(p):
            v = raw[p] | (raw[p + 1] << 8)
            return None if v == 0xFFFF else v
        def ss(p):                  # sign and magnitude
            v = us(p)
            return None if v is None else (-(v & 0x7FFF) if v & 0x8000 else v)
        def scaled(v, k):
            return None if v is None else round(v * k, 1)
        ave = raw[9] | ((raw[11] & 0x0F) << 8)
        gust = raw[10] | ((raw[11] & 0xF0) << 4)
        out = {
            'hum_out': None if raw[4] == 0xFF else raw[4],
            'temp_out': scaled(ss(5), 0.1),
            'abs_pressure': scaled(us(7), 0.1),
            'wind_ave': None if ave == 0xFFF else round(ave * 0.1, 1),
            'wind_gust': None if gust == 0xFFF else round(gust * 0.1, 1),
            'wind_dir': None if raw[12] & 0x80 else raw[12] * 22.5,
            'rain': scaled(us(13), 0.3),
            'status': raw[15],
        }
        if is_3080:
            lux = raw[16] | (raw[17] << 8) | (raw[18] << 16)
            out['illuminance'] = None if lux == 0xFFFFFF else lux * 0.1
            out['uv'] = None if raw[19] == 0xFF else raw[19]
        if out['status'] & 0x40:     # lost contact with the outdoor sensors
            for k in ('hum_out', 'temp_out', 'wind_ave', 'wind_gust', 'wind_dir', 'rain', 'illuminance', 'uv'):
                if k in out:
                    out[k] = None
        return out

    def read_live_data(self) -> Optional[EnvironmentalMeasurement]:
        """Read the record the console is currently writing."""
        if not self.connected or not self.hid_device:
            return None

        try:
            is_3080 = "3080" in str(self.model)
            size = 20 if is_3080 else 16
            ptr = self._current_record_address()
            start = ptr - (ptr % 0x20)
            data = self._read_block(start)[ptr - start:]
            if len(data) < size:
                data += self._read_block(start + 0x20)
            v = self.decode_record(data[:size], is_3080)

            lux = v.get('illuminance')
            meas = EnvironmentalMeasurement(
                timestamp=datetime.now(),
                station_id=self.station_id,
                station_name=f"Fine Offset {self.model}",
                device_type="WeatherStation",
                manufacturer="Fine Offset",
                model=self.model,
                temperature_c=v['temp_out'],
                relative_humidity_pct=v['hum_out'],
                pressure_hpa=v['abs_pressure'],
                wind_speed_ms=v['wind_ave'],
                wind_gust_ms=v['wind_gust'],
                wind_direction_deg=v['wind_dir'],
                rain_total_mm=v['rain'],
                solar_radiation_w_m2=None if lux is None else round(lux * 0.01075, 1),   # weewx keymap factor
                uv_index=v.get('uv'),
            )
            return meas.calculate_derived_metrics()

        except Exception as e:
            print(f"Fine Offset read error: {e}")
            return None

    def disconnect(self):
        """Disconnect from station"""
        if self.hid_device:
            try:
                import usb.util
                usb.util.dispose_resources(self.hid_device)
            except:
                pass
            self.hid_device = None
        self.connected = False

# ============================================================================
# ENHANCED OREGON SCIENTIFIC DRIVER (weewx-derived parsing)
# ============================================================================
class OregonScientificDriver:
    """
    Oregon Scientific weather stations
    Enhanced with weewx-derived parsing for multiple models
    """

    MESSAGE_TYPES = {
        b'\xD4': {
            'len': 12,
            'sensors': ['TH1', 'TH2', 'TH3', 'TH4', 'TH5', 'TH6', 'TH7', 'TH8']
        },
        b'\x46': {
            'len': 11,
            'sensors': ['wind']
        },
        b'\x42': {
            'len': 10,
            'sensors': ['rain']
        },
        b'\x48': {
            'len': 10,
            'sensors': ['pressure']
        },
        b'\x4E': {
            'len': 9,
            'sensors': ['uv']
        },
        b'\x4C': {
            'len': 11,
            'sensors': ['soil']
        }
    }

    def __init__(self, port=None, model="WMR200"):
        self.port = port
        self.model = model
        self.connected = False
        self.serial_conn = None     # no serial protocol is verified; connect() never opens one
        self.usb_dev = None
        self.station_id = f"OS-{model}-{int(time.time())}"
        self.buffer = bytearray()

        self.sensor_data = {
            'temperature': {},
            'humidity': {},
            'pressure': None,
            'wind_speed': None,
            'wind_dir': None,
            'rain': None,
            'uv': None,
            'soil_moisture': None,
            'soil_temp': None
        }

    # WMR88 over USB: WeeWX driver source src/weewx/drivers/wmr100.py (init report, packet framing,
    # checksum, _*_packet decoders), https://github.com/weewx/weewx ; hardware list naming WMR88:
    # https://www.weewx.com/docs/5.1/hardware/drivers/
    USB_ID = (0x0FDE, 0xCA01)

    # WMR89: tkeffer/weewx-wmr89 (LGPL-3), bin/user/wmr89.py: serial 128000 8N1, request D1 00, packets
    # separated by F2 F2, types B2 wind, B4 pressure, B5 temperature/humidity, B1 rain.
    # https://github.com/tkeffer/weewx-wmr89
    # WMR200: weewx/weewx-wmr200, bin/user/wmr200.py (WeeWX, GPL-3): USB 0fde:ca01, reset 20 00 08 01 and
    # heartbeat 01 D0 by HID Set_Report (wValue 0x0220), reports [count, bytes], packets [type, length,
    # ..., 16-bit byte sum], D3 wind, D4 rain, D5 UV, D6 pressure, D7 temperature.
    # https://github.com/weewx/weewx-wmr200
    WMR89_BAUD = 128000
    WMR200_LENGTHS = {0xD3: 14, 0xD4: 22, 0xD5: 10, 0xD6: 13, 0xD7: 16}     # shortest usable packet

    def connect(self) -> Tuple[bool, str]:
        """Success needs a decoded packet or report from the console."""
        if "WMR89" in str(self.model):
            return self._connect_wmr89()
        if "WMR200" in str(self.model):
            return self._connect_wmr200()
        if "WMR88" not in str(self.model):
            return False, f"{self.model}: live reading is not implemented yet - no verified protocol"
        try:
            import usb.core
            import usb.util
        except ImportError:
            return False, "pyusb not installed - run: pip install pyusb"
        try:
            dev = usb.core.find(idVendor=self.USB_ID[0], idProduct=self.USB_ID[1])
            if dev is None:
                return False, "No Oregon Scientific USB console (0fde:ca01) found"
            try:
                if dev.is_kernel_driver_active(0):
                    dev.detach_kernel_driver(0)
            except NotImplementedError:
                pass
            usb.util.claim_interface(dev, 0)
            self.usb_dev = dev
            dev.ctrl_transfer(0x21, 0x09, 0x200, 0, bytes([0x20, 0x00, 0x08, 0x01, 0, 0, 0, 0]), 1000)
            self.buffer = bytearray()
            self.buffer.extend(self._read_report(10000))
            self.connected = True
            return True, f"Oregon Scientific {self.model} connected via USB"
        except Exception as e:
            self.disconnect()
            return False, f"Oregon Scientific: {e}"

    def _connect_wmr89(self) -> Tuple[bool, str]:
        if not self.port:
            return False, "WMR89: enter the console's serial port"
        try:
            import serial
            self.serial_conn = serial.Serial(self.port, self.WMR89_BAUD, bytesize=8, parity='N',
                                             stopbits=1, timeout=2)
            self.serial_conn.reset_input_buffer()
            if not self._poll_wmr89(20):
                self.disconnect()
                return False, "WMR89: no data packet from the console (check port and cable)"
            self.connected = True
            return True, f"Oregon Scientific {self.model} connected on {self.port}"
        except Exception as e:
            self.disconnect()
            return False, f"Oregon Scientific: {e}"

    def _poll_wmr89(self, seconds: float) -> bool:
        deadline = time.time() + seconds
        while True:
            if not self.serial_conn.in_waiting:
                self.serial_conn.write(b'\xd1\x00')
                time.sleep(0.5)
            buf = bytearray()
            while self.serial_conn.in_waiting:
                buf += self.serial_conn.read(self.serial_conn.in_waiting)
            got = False
            for packet in bytes(buf).split(b'\xf2\xf2'):
                got = self._decode_wmr89(packet) or got
            if got or time.time() > deadline:
                return got

    def _decode_wmr89(self, p: bytes) -> bool:
        data = self.sensor_data
        if len(p) >= 9 and p[0] == 0xB2:
            data['wind_speed'] = p[3] / 10.0                    # driver: *0.36 = km/h, so 0.1 m/s
            data['wind_gust'] = p[5] / 10.0
            data['wind_dir'] = p[7] * 22.5
        elif len(p) >= 6 and p[0] == 0xB4:
            data['pressure'] = ((p[2] << 8) + p[3]) / 10.0       # station pressure, hPa
            data['altimeter'] = ((p[4] << 8) + p[5]) / 10.0      # sea level
        elif len(p) >= 8 and p[0] == 0xB5:
            raw = (p[3] << 8) + p[4]
            data['temperature'][p[2]] = (raw - 65536 if raw >= 32768 else raw) / 10.0
            data['humidity'][p[2]] = {254: 95, 252: 25}.get(p[6], p[6])
        elif len(p) >= 10 and p[0] == 0xB1:
            data['rain_total'] = ((p[8] << 8) + p[9]) / 100.0 * 25.4      # inches -> mm
        else:
            return False
        return True

    def _wmr200_write(self, report: List[int]):
        self.usb_dev.ctrl_transfer(0x21, 0x09, 0x220, 0, bytes(report), 1000)

    def _connect_wmr200(self) -> Tuple[bool, str]:
        try:
            import usb.core
            import usb.util
        except ImportError:
            return False, "pyusb not installed - run: pip install pyusb"
        try:
            dev = usb.core.find(idVendor=self.USB_ID[0], idProduct=self.USB_ID[1])
            if dev is None:
                return False, "No Oregon Scientific USB console (0fde:ca01) found"
            try:
                if dev.is_kernel_driver_active(0):
                    dev.detach_kernel_driver(0)
            except NotImplementedError:
                pass
            usb.util.claim_interface(dev, 0)
            self.usb_dev = dev
            self._wmr200_write([0x20, 0x00, 0x08, 0x01, 0, 0, 0, 0])
            time.sleep(1)
            self.buffer = bytearray()
            if not self._poll_wmr200(30):
                self.disconnect()
                return False, "WMR200: no sensor packet from the console"
            self.connected = True
            return True, f"Oregon Scientific {self.model} connected via USB"
        except Exception as e:
            self.disconnect()
            return False, f"Oregon Scientific: {e}"

    def _poll_wmr200(self, seconds: float) -> bool:
        deadline = time.time() + seconds
        beat = 0.0
        while True:
            if time.time() - beat > 10:                          # keeps the console sending live data
                self._wmr200_write([0x01, 0xD0, 0, 0, 0, 0, 0, 0])
                beat = time.time()
            try:
                self.buffer.extend(self._read_report(2000))
            except Exception as e:
                if 'time' not in str(e).lower():
                    raise
            got = self._take_wmr200_packets()
            if got or time.time() > deadline:
                return got

    def _take_wmr200_packets(self) -> bool:
        got = False
        while self.buffer:
            kind = self.buffer[0]
            if kind not in self.WMR200_LENGTHS and kind not in (0xD2, 0xD9):
                del self.buffer[0]                               # D1/DB control bytes or resync
                continue
            if len(self.buffer) < 2:
                break
            size = self.buffer[1]
            if not 4 <= size <= 0x80:
                del self.buffer[0]
                continue
            if len(self.buffer) < size:
                break
            p = bytes(self.buffer[:size])
            if sum(p[:-2]) != p[-2] | (p[-1] << 8):
                del self.buffer[0]
                continue
            del self.buffer[:size]
            if size >= self.WMR200_LENGTHS.get(kind, 0x81):
                got = self._decode_wmr200(p) or got
        return got

    def _decode_wmr200(self, p: bytes) -> bool:
        data, kind, d = self.sensor_data, p[0], p[7:]
        if kind == 0xD3:
            gust = (((d[3] & 0x0F) << 8) | d[2]) / 10.0           # m/s
            speed = ((d[3] >> 4) | (d[4] << 4)) / 10.0
            data['wind_speed'] = speed
            data['wind_gust'] = gust if gust >= speed else None
            data['wind_dir'] = (d[0] & 0x0F) * 22.5
        elif kind == 0xD4:
            data['rain_total'] = ((d[7] << 8) | d[6]) / 100.0 * 25.4      # inches -> mm
        elif kind == 0xD5:
            data['uv'] = float(d[0] & 0x0F)
        elif kind == 0xD6:
            data['pressure'] = float(((d[1] & 0x0F) << 8) | d[0])
            data['altimeter'] = float(((d[3] & 0x0F) << 8) | d[2])
        elif kind == 0xD7:
            channel = d[0] & 0x0F
            temp = (((d[2] & 0x0F) << 8) | d[1]) / 10.0
            data['temperature'][channel] = -temp if d[2] & 0x80 else temp
            data['humidity'][channel] = d[3]
        else:
            return False
        return True

    def _measurement(self) -> EnvironmentalMeasurement:
        d = self.sensor_data
        meas = EnvironmentalMeasurement(
            timestamp=datetime.now(), station_id=self.station_id,
            station_name=f"Oregon Scientific {self.model}", device_type="WeatherStation",
            manufacturer="Oregon Scientific", model=self.model,
            temperature_c=d['temperature'].get(1),                # channel 1 = outdoor, 0 = indoor
            relative_humidity_pct=d['humidity'].get(1),
            pressure_hpa=d['pressure'], altimeter_hpa=d.get('altimeter'),
            wind_speed_ms=d['wind_speed'], wind_gust_ms=d.get('wind_gust'),
            wind_direction_deg=d['wind_dir'], uv_index=d['uv'], rain_total_mm=d.get('rain_total'),
        )
        return meas.calculate_derived_metrics()

    def _read_report(self, timeout_ms: int) -> bytes:
        report = bytes(self.usb_dev.read(0x81, 8, timeout_ms))
        if not report or report[0] > len(report) - 1:
            raise IOError("bad USB report")
        return report[1:1 + report[0]]

    def _take_packets(self) -> List[bytes]:
        """Records end with FF FF; the last two bytes before that are a little-endian byte sum."""
        parts = bytes(self.buffer).split(b"\xff\xff")
        self.buffer = bytearray(parts.pop())
        return [p for p in parts if len(p) > 4 and sum(p[:-2]) == p[-2] | (p[-1] << 8)]

    def _decode_usb_packet(self, p: bytes) -> bool:
        kind, data = p[1], self.sensor_data
        try:
            if kind in (0x42, 0x44):
                t = (((p[4] & 0x7F) << 8) + p[3]) / 10.0
                data['temperature'][p[2] & 0x0F] = -t if p[4] & 0x80 else t
                if kind == 0x42:
                    data['humidity'][p[2] & 0x0F] = p[5]
            elif kind == 0x46:
                data['pressure'] = float(((p[3] & 0x0F) << 8) + p[2])      # station pressure, hPa
            elif kind == 0x47:
                data['uv'] = float(p[3])
            elif kind == 0x48:
                speed = ((p[6] << 4) + (p[5] >> 4)) / 10.0                 # m/s
                gust = (((p[5] & 0x0F) << 8) + p[4]) / 10.0
                data['wind_speed'] = speed
                data['wind_gust'] = gust if gust >= speed else None
                data['wind_dir'] = (p[2] & 0x0F) * 360.0 / 16.0
            elif kind == 0x41:
                data['rain_total'] = ((p[9] << 8) + p[8]) / 100.0 * 25.4    # inches -> mm
            else:
                return False
        except IndexError:
            return False
        return True

    def _read_usb(self) -> Optional[EnvironmentalMeasurement]:
        deadline = time.time() + 5
        got = False
        try:
            while True:
                for packet in self._take_packets():
                    got = self._decode_usb_packet(packet) or got
                if got or time.time() > deadline:
                    break
                self.buffer.extend(self._read_report(2000))
        except Exception as e:
            print(f"Oregon read error: {e}")
        if not got:
            return None
        d = self.sensor_data
        meas = EnvironmentalMeasurement(
            timestamp=datetime.now(),
            station_id=self.station_id,
            station_name=f"Oregon Scientific {self.model}",
            device_type="WeatherStation",
            manufacturer="Oregon Scientific",
            model=self.model,
            temperature_c=d['temperature'].get(1),          # channel 1 = outdoor, 0 = indoor
            relative_humidity_pct=d['humidity'].get(1),
            pressure_hpa=d['pressure'],
            wind_speed_ms=d['wind_speed'],
            wind_gust_ms=d.get('wind_gust'),
            wind_direction_deg=d['wind_dir'],
            uv_index=d['uv'],
            rain_total_mm=d.get('rain_total'),
        )
        return meas.calculate_derived_metrics()

    def _parse_wmr_packet(self, packet: bytes) -> Optional[EnvironmentalMeasurement]:
        """Parse Oregon Scientific WMR protocol packet"""
        try:
            if len(packet) < 2:
                return None

            msg_type = packet[0:1]
            msg_len = len(packet)

            if msg_type in self.MESSAGE_TYPES:
                info = self.MESSAGE_TYPES[msg_type]

                if msg_len >= info['len']:
                    if msg_type == b'\xD4':
                        channel = (packet[2] & 0xF0) >> 4
                        temp_raw = (packet[4] << 8) | packet[5]
                        humid_raw = packet[6]

                        if temp_raw != 0xFFFF:
                            temp_c = (temp_raw - 400) / 10.0
                            self.sensor_data['temperature'][channel] = temp_c

                        if humid_raw != 0xFF:
                            self.sensor_data['humidity'][channel] = humid_raw

                    elif msg_type == b'\x46':
                        wind_speed_raw = (packet[3] << 8) | packet[4]
                        wind_dir_raw = (packet[5] << 8) | packet[6]

                        if wind_speed_raw != 0xFFFF:
                            self.sensor_data['wind_speed'] = wind_speed_raw / 10.0

                        if wind_dir_raw != 0xFFFF:
                            self.sensor_data['wind_dir'] = wind_dir_raw / 10.0

                    elif msg_type == b'\x42':
                        rain_raw = (packet[3] << 8) | packet[4]
                        if rain_raw != 0xFFFF:
                            self.sensor_data['rain'] = rain_raw * 0.2

                    elif msg_type == b'\x48':
                        pressure_raw = (packet[3] << 8) | packet[4]
                        if pressure_raw != 0xFFFF:
                            self.sensor_data['pressure'] = pressure_raw / 10.0

                    elif msg_type == b'\x4C':
                        soil_moisture_raw = packet[3]
                        soil_temp_raw = packet[4]

                        if soil_moisture_raw != 0xFF:
                            self.sensor_data['soil_moisture'] = soil_moisture_raw
                        if soil_temp_raw != 0xFF:
                            self.sensor_data['soil_temp'] = (soil_temp_raw - 40) / 2.0

            meas = EnvironmentalMeasurement(
                timestamp=datetime.now(),
                station_id=self.station_id,
                station_name=f"Oregon Scientific {self.model}",
                device_type="WeatherStation",
                manufacturer="Oregon Scientific",
                model=self.model,
                temperature_c=self.sensor_data['temperature'].get(1),
                relative_humidity_pct=self.sensor_data['humidity'].get(1),
                pressure_hpa=self.sensor_data['pressure'],
                wind_speed_ms=self.sensor_data['wind_speed'],
                wind_direction_deg=self.sensor_data['wind_dir'],
                rainfall_mm=self.sensor_data['rain'],
                soil_moisture_pct=self.sensor_data['soil_moisture'],
                soil_temperature_c=self.sensor_data['soil_temp']
            )
            return meas.calculate_derived_metrics()

        except Exception as e:
            print(f"Oregon parse error: {e}")
            return None

    def read_live_data(self) -> Optional[EnvironmentalMeasurement]:
        """Read and parse Oregon Scientific data"""
        if self.connected and ("WMR89" in str(self.model) or "WMR200" in str(self.model)):
            try:
                got = self._poll_wmr89(5) if "WMR89" in str(self.model) else self._poll_wmr200(5)
            except Exception as e:
                print(f"Oregon read error: {e}")
                return None
            return self._measurement() if got else None
        if self.connected and getattr(self, 'usb_dev', None) is not None:
            return self._read_usb()
        if not self.connected or not self.serial_conn:
            return None

        try:
            if self.serial_conn.in_waiting > 0:
                data = self.serial_conn.read(self.serial_conn.in_waiting)
                self.buffer.extend(data)

                while len(self.buffer) >= 3:
                    head = bytes(self.buffer[0:1])
                    info = self.MESSAGE_TYPES.get(head)
                    if info is None:
                        self.buffer = self.buffer[1:]          # not a known message type: resynchronise
                        continue
                    if len(self.buffer) < info['len']:
                        break                                  # wait for the rest of the message
                    packet = bytes(self.buffer[:info['len']])
                    self.buffer = self.buffer[info['len']:]
                    meas = self._parse_wmr_packet(packet)
                    if meas:
                        return meas

            return None

        except Exception as e:
            print(f"Oregon read error: {e}")
            return None

    def disconnect(self):
        if self.serial_conn:
            try:
                self.serial_conn.close()
            except:
                pass
        if self.usb_dev is not None:
            try:
                import usb.util
                usb.util.dispose_resources(self.usb_dev)
            except:
                pass
            self.usb_dev = None
        self.connected = False

# ============================================================================
# ECOWITT DRIVER (with soil/lightning support)
# ============================================================================
def _ecowitt_items() -> Dict[int, Tuple[Optional[int], str]]:
    """Item id -> (byte length, meaning) of CMD_GW1000_LIVEDATA (ITEM_* list of the protocol document)."""
    items = {i: (2, '') for i in (0x01, 0x03, 0x04, 0x05, 0x0D, 0x0E, 0x0F, 0x11, 0x16, 0x19, 0x80, 0x81, 0x82)}
    items.update({0x06: (1, ''), 0x02: (2, 'temp'), 0x07: (1, 'hum'), 0x08: (2, 'abs'), 0x09: (2, 'rel'),
                  0x0A: (2, 'dir'), 0x0B: (2, 'wind'), 0x0C: (2, 'gust'), 0x10: (2, 'rainday'), 0x83: (4, 'piezoday'),
                  0x15: (4, 'light'), 0x17: (1, 'uvi'), 0x18: (6, ''), 0x2C: (1, 'soil'), 0x4C: (16, ''),
                  0x60: (1, 'ldist'), 0x61: (4, ''), 0x62: (4, 'lcount'), 0x6B: (24, ''), 0x6C: (4, ''),
                  0x70: (16, ''), 0x72: (1, 'leaf'), 0x7A: (1, ''), 0x7B: (1, ''), 0x87: (20, ''), 0x88: (3, '')})
    for i in (0x12, 0x13, 0x14, 0x84, 0x85, 0x86):
        items[i] = (4, '')
    for ch in range(8):
        items[0x1A + ch] = (2, '')          # ITEM_TEMP1..8
        items[0x22 + ch] = (1, '')          # ITEM_HUMI1..8
        items[0x63 + ch] = (3, '')          # ITEM_TF_USR1..8
        items.setdefault(0x72 + ch, (1, ''))
    for ch in range(16):
        items[0x2B + 2 * ch] = (2, '')      # ITEM_SOILTEMPn
        items.setdefault(0x2C + 2 * ch, (1, ''))
    for i in (0x2A, 0x4D, 0x4E, 0x4F, 0x50, 0x51, 0x52, 0x53):
        items[i] = (2, '')                  # PM2.5
    for i in (0x58, 0x59, 0x5A, 0x5B):
        items[i] = (1, '')                  # leak
    return items


class EcowittDriver:
    """Ecowitt gateway local TCP API (port 45000).

    Frame FF FF CMD SIZE DATA CHECKSUM, checksum = sum of CMD..DATA, and the item ids:
    "TCP API Interface Communication Protocol" V1.7.0 sections 1-3 and 24,
    https://oss.ecowitt.net/uploads/20260112/TCP%20API%20Interface%20Communication%20Protocol%20V1.7.0.pdf
    The document states live data is supported by GW1000 and WH2650.
    It does not state every scale factor; scaling and big-endian order follow the maintained WeeWX driver
    bin/user/weewx-EcowittGateway.py (EcowittTcpApi, EcowittTcpDevice._value, _tcp_live_items),
    https://github.com/weewx-packages/weewx-ecowittGateway
    """
    CMD_LIVEDATA = bytes([0xFF, 0xFF, 0x27, 0x03, 0x2A])
    ITEMS = _ecowitt_items()

    def __init__(self, host=None, port=45000, model="GW1000"):
        self.host = (host or "").strip()
        self.port = port
        self.model = model
        self.listener = None
        self.connected = False
        self.station_id = f"Ecowitt-{self.host}"
        self.has_soil_sensors = any(m in str(model) for m in ("GW1000", "GW1100"))
        self.has_lightning = "WH57" in str(model)

    def _request(self) -> bytes:
        """Send CMD_GW1000_LIVEDATA and return the validated data bytes."""
        with socket.create_connection((self.host, self.port), timeout=5) as sock:
            sock.sendall(self.CMD_LIVEDATA)
            resp, total = b"", None
            while total is None or len(resp) < total:
                chunk = sock.recv(4096)
                if not chunk:
                    break
                resp += chunk
                if total is None and len(resp) >= 5:
                    total = 2 + int.from_bytes(resp[3:5], 'big')     # this reply has a 2-byte SIZE
        if total is None or len(resp) < total or total < 6 or resp[:3] != b"\xff\xff\x27":
            raise IOError("no valid live-data reply")
        resp = resp[:total]
        if sum(resp[2:-1]) % 256 != resp[-1]:
            raise IOError("bad checksum in live-data reply")
        return resp[5:-1]

    def parse(self, payload: bytes) -> Dict[str, float]:
        out, i = {}, 0
        while i < len(payload):
            code = payload[i]
            if code == 0x71:                        # a length byte, then that many bytes
                i += 2 + (payload[i + 1] if i + 1 < len(payload) else 0)
                continue
            if code not in self.ITEMS:
                print(f"Ecowitt: unknown item 0x{code:02X}; rest of the packet ignored")
                break
            length, key = self.ITEMS[code]
            raw = payload[i + 1:i + 1 + length]
            i += 1 + length
            if len(raw) < length or not key:
                continue
            number = int.from_bytes(raw, 'big')
            if key == 'temp':
                out[key] = int.from_bytes(raw, 'big', signed=True) / 10
            elif key in ('hum', 'dir', 'uvi', 'soil', 'leaf', 'lcount'):
                out[key] = number
            elif key == 'ldist':
                if 0 < number <= 40:
                    out[key] = number
            elif key == 'light':
                out[key] = round(number / 10 / 126.7, 1)     # lux -> W/m2, factor of the WeeWX driver
            else:
                out[key] = number / 10
        return out

    def connect(self) -> Tuple[bool, str]:
        if not self.host:
            return False, "Ecowitt: enter the gateway's IP address"
        try:
            if not self.parse(self._request()):
                return False, "Ecowitt: the gateway replied but reported no sensor values"
            self.connected = True
            return True, f"Ecowitt {self.model} at {self.host}:{self.port}"
        except Exception as e:
            return False, f"Ecowitt {self.host}: {e}"

    def read_live_data(self) -> Optional[EnvironmentalMeasurement]:
        if not self.connected:
            return None
        try:
            d = self.parse(self._request())
        except Exception as e:
            print(f"Ecowitt read error: {e}")
            return None
        if not d:
            return None
        meas = EnvironmentalMeasurement(
            timestamp=datetime.now(),
            station_id=self.station_id,
            station_name=f"Ecowitt {self.model}",
            device_type="WeatherStation",
            manufacturer="Ecowitt",
            model=self.model,
            temperature_c=d.get('temp'),
            relative_humidity_pct=d.get('hum'),
            pressure_hpa=d.get('abs'),
            altimeter_hpa=d.get('rel'),
            wind_speed_ms=d.get('wind'),
            wind_gust_ms=d.get('gust'),
            wind_direction_deg=d.get('dir'),
            rainfall_mm=d.get('rainday', d.get('piezoday')),    # rain today
            solar_radiation_w_m2=d.get('light'),
            uv_index=d.get('uvi'),
            soil_moisture_pct=d.get('soil'),                    # soil channel 1
            leaf_wetness_pct=d.get('leaf'),                     # leaf channel 1
            lightning_strike_count=d.get('lcount'),
            lightning_distance_km=d.get('ldist'),
        )
        return meas.calculate_derived_metrics()

    def disconnect(self):
        self.connected = False

# ============================================================================
# DAVIS DRIVER (preserved)
# ============================================================================
class DavisWeatherStationDriver:
    """Davis Vantage Pro/Pro2/Vue through WeeWX's vantage driver (GPL-3), used as a library.

    weewx.drivers.vantage.Vantage(type=..., port/host=...), genDavisLoopPackets(); LOOP packets are in US
    units. https://github.com/weewx/weewx (src/weewx/drivers/vantage.py)
    """

    def __init__(self, port=None, model="Vantage Pro2"):
        self.port = (port or "").strip()
        self.model = model
        self.connected = False
        self.station = None
        self.serial_num = f"Davis-{self.port}"

    def _packet(self) -> Optional[dict]:
        return next(iter(self.station.genDavisLoopPackets(1)), None)

    def connect(self) -> Tuple[bool, str]:
        if not self.port:
            return False, "Davis: enter the serial port (or WeatherLinkIP address)"
        try:
            from weewx.drivers.vantage import Vantage
        except ImportError:
            return False, "weewx not installed - run: pip install weewx"
        try:
            is_ip = self.port.count('.') == 3 and self.port.replace('.', '').isdigit()
            target = {'type': 'ethernet', 'host': self.port} if is_ip else {'type': 'serial', 'port': self.port}
            self.station = Vantage(max_tries=2, **target)
            if not self._packet():
                self.disconnect()
                return False, "Davis: no LOOP packet from the console"
            self.connected = True
            return True, f"Davis {self.station.hardware_name} connected"
        except Exception as e:
            self.disconnect()
            return False, f"Davis: {e}"

    def read_live_data(self) -> Optional[EnvironmentalMeasurement]:
        if not self.connected:
            return None
        try:
            d = self._packet()
        except Exception as e:
            print(f"Davis read error: {e}")
            return None
        if not d:
            return None

        def conv(key, func):
            value = d.get(key)
            return None if value is None else func(value)

        meas = EnvironmentalMeasurement(
            timestamp=datetime.now(), station_id=self.serial_num,
            station_name=self.model, device_type="WeatherStation",
            manufacturer="Davis", model=self.model,
            temperature_c=conv('outTemp', lambda f: (f - 32) * 5 / 9),
            relative_humidity_pct=d.get('outHumidity'),
            pressure_hpa=conv('barometer', lambda x: x * 33.8639),      # console's sea-level barometer
            wind_speed_ms=conv('windSpeed', lambda x: x * 0.44704),
            wind_direction_deg=d.get('windDir'),
            rainfall_mm=conv('dayRain', lambda x: x * 25.4),
            solar_radiation_w_m2=d.get('radiation'),
            uv_index=d.get('UV'),
        )
        return meas.calculate_derived_metrics()

    def disconnect(self):
        if self.station:
            try:
                self.station.closePort()
            except Exception:
                pass
            self.station = None
        self.connected = False

# ============================================================================
# AMBIENT WEATHER DRIVER
# ============================================================================
class AmbientWeatherDriver:
    """Ambient Weather REST API.

    GET https://rt.ambientweather.net/v1/devices?applicationKey=..&apiKey=.. returns a list of
    {macAddress, info, lastData}; 1 request/second per apiKey.
    https://github.com/ambient-weather/api-docs (apiary.apib, docs/device-data.md)
    """
    URL = "https://rt.ambientweather.net/v1/devices"

    def __init__(self, api_key=None, app_key=None):
        self.api_key = api_key
        self.app_key = app_key
        self.mac = None
        self.name = "Ambient"
        self.station_id = "ambient"
        self.connected = False
        self.last_api_call = 0

    def _device(self) -> dict:
        wait = 1.1 - (time.time() - self.last_api_call)
        if wait > 0:
            time.sleep(wait)
        self.last_api_call = time.time()
        response = requests.get(self.URL, timeout=15,
                                params={'applicationKey': self.app_key, 'apiKey': self.api_key})
        if response.status_code != 200:
            # not raise_for_status(): its message holds the URL with both keys
            raise IOError(f"HTTP {response.status_code} from the Ambient Weather API")
        devices = response.json()
        if not devices:
            raise IOError("no stations on this account")
        return next((d for d in devices if d.get('macAddress') == self.mac), devices[0])

    def connect(self) -> Tuple[bool, str]:
        self.api_key = self.api_key or os.environ.get('AMBIENT_API_KEY', '')
        self.app_key = self.app_key or os.environ.get('AMBIENT_APPLICATION_KEY', '')
        if not self.api_key or not self.app_key:
            return False, "API keys required"
        try:
            device = self._device()
            self.mac = self.station_id = device['macAddress']
            self.name = (device.get('info') or {}).get('name') or "Ambient"
            self.connected = True
            return True, f"Ambient {self.name} connected"
        except requests.RequestException as e:
            return False, f"Ambient: network error ({type(e).__name__})"
        except Exception as e:
            return False, f"Ambient: {e}"

    def read_live_data(self) -> Optional[EnvironmentalMeasurement]:
        if not self.connected:
            return None
        try:
            latest = self._device().get('lastData') or {}
        except Exception as e:
            print(f"Ambient read error: {type(e).__name__}")
            return None
        if not latest:
            return None

        def conv(key, func=lambda x: x):
            value = latest.get(key)
            return None if value is None else func(value)

        stamp = latest.get('dateutc')
        meas = EnvironmentalMeasurement(
            timestamp=datetime.fromtimestamp(stamp / 1000) if stamp else datetime.now(),
            station_id=self.station_id, station_name=self.name,
            device_type="WeatherStation", manufacturer="Ambient Weather", model="Ambient",
            temperature_c=conv('tempf', lambda f: (f - 32) * 5 / 9),
            relative_humidity_pct=conv('humidity'),
            pressure_hpa=conv('baromabsin', lambda x: x * 33.8639),
            altimeter_hpa=conv('baromrelin', lambda x: x * 33.8639),
            wind_speed_ms=conv('windspeedmph', lambda x: x * 0.44704),
            wind_gust_ms=conv('windgustmph', lambda x: x * 0.44704),
            wind_direction_deg=conv('winddir'),
            rainfall_mm=conv('dailyrainin', lambda x: x * 25.4),
            solar_radiation_w_m2=conv('solarradiation'),
            uv_index=conv('uv'),
        )
        return meas.calculate_derived_metrics()

    def disconnect(self):
        self.connected = False

# ============================================================================
# FIXED PLUGIN BROWSER (preserved)
# ============================================================================
class FixedPluginBrowser:
    def __init__(self, parent):
        self.parent = parent
        self.window = None
        self.current_canvas = None
        self.canvas_refs = set()

    def show_browser(self):
        if self.window and self.window.winfo_exists():
            self.window.lift()
            return

        self.window = tk.Toplevel(self.parent)
        self.window.title("Plugin Browser")
        self.window.geometry("700x500")
        self.window.minsize(600, 400)

        header = tk.Frame(self.window, bg="#2c3e50", height=40)
        header.pack(fill=tk.X)
        header.pack_propagate(False)
        tk.Label(header, text="🧩 Plugin Manager", font=("Arial", 12, "bold"),
                bg="#2c3e50", fg="white").pack(side=tk.LEFT, padx=10)

        notebook = ttk.Notebook(self.window)
        notebook.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        hardware_tab = tk.Frame(notebook, bg="white")
        notebook.add(hardware_tab, text="Hardware")

        container = tk.Frame(hardware_tab, bg="white")
        container.pack(fill=tk.BOTH, expand=True)

        canvas = tk.Canvas(container, bg="white", highlightthickness=0)
        scrollbar = ttk.Scrollbar(container, orient="vertical", command=canvas.yview)
        scroll_frame = tk.Frame(canvas, bg="white")

        scroll_frame.bind("<Configure>", lambda e: canvas.configure(
            scrollregion=canvas.bbox("all")
        ))

        canvas.create_window((0, 0), window=scroll_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)

        self.current_canvas = canvas
        self.canvas_refs.add(str(canvas))

        def _on_mousewheel(event):
            if not canvas.winfo_exists():
                return
            try:
                if event.delta:
                    canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
                else:
                    if event.num == 4:
                        canvas.yview_scroll(-1, "units")
                    elif event.num == 5:
                        canvas.yview_scroll(1, "units")
            except tk.TclError:
                pass

        def _on_enter(e):
            canvas.bind_all("<MouseWheel>", _on_mousewheel)
            canvas.bind_all("<Button-4>", _on_mousewheel)
            canvas.bind_all("<Button-5>", _on_mousewheel)

        def _on_leave(e):
            canvas.unbind_all("<MouseWheel>")
            canvas.unbind_all("<Button-4>")
            canvas.unbind_all("<Button-5>")

        canvas.bind("<Enter>", _on_enter)
        canvas.bind("<Leave>", _on_leave)

        def _on_destroy(e):
            if str(canvas) in self.canvas_refs:
                self.canvas_refs.remove(str(canvas))
            canvas.unbind_all("<MouseWheel>")

        canvas.bind("<Destroy>", _on_destroy)

        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        plugins = [
            ("🌦️ Meteorology & Environment", "Multi-station · Soil/Lightning/Gusts · Cloud"),
            ("🧬 Molecular Biology", "Liquid handling · Imaging · Stages"),
            ("🔬 Elemental Geochemistry", "pXRF · LIBS · ICP"),
            ("⚡ Electrochemistry", "CV · EIS · CCCV"),
            ("📷 Barcode Scanner", "USB HID · Serial · Bluetooth · Webcam"),
        ]

        for name, desc in plugins:
            self._create_plugin_row(scroll_frame, name, desc)

    def _create_plugin_row(self, parent, name, desc):
        row = tk.Frame(parent, bg="white", relief=tk.FLAT, bd=0)
        row.pack(fill=tk.X, padx=5, pady=2)

        def on_enter(e): row.config(bg="#f8f9fa")
        def on_leave(e): row.config(bg="white")
        row.bind("<Enter>", on_enter)
        row.bind("<Leave>", on_leave)

        tk.Label(row, text=name, font=("Arial", 10, "bold"),
                bg=row.cget("bg")).pack(side=tk.LEFT, padx=5)
        tk.Label(row, text=desc, font=("Arial", 8),
                bg=row.cget("bg"), fg="#7f8c8d").pack(side=tk.LEFT, padx=10)

        btn = tk.Button(row, text="Open", font=("Arial", 7, "bold"),
                       bg="#3498db", fg="white", bd=0, padx=8, pady=0)
        btn.pack(side=tk.RIGHT, padx=5)

# ============================================================================
# MAIN PLUGIN CLASS - ULTRA COMPACT 600x480 UI
# ============================================================================
class MeteorologyEnvironmentalSuitePlugin:

    def __init__(self, main_app):
        self.app = main_app
        self.window = None
        self.ui_queue = None
        self.deps = DEPS

        # Multi-station support with location tagging
        self.devices: Dict[str, Dict] = {}
        self.active_station = None

        # Measurements per station
        self.measurements: Dict[str, List[EnvironmentalMeasurement]] = {}
        self.last_measurement: Dict[str, EnvironmentalMeasurement] = {}

        # Cloud uploaders
        self.wu_uploader = None
        self.cwop_uploader = None
        self.ecowitt_uploader = None
        self.cwop_position = None
        self.upload_queue = queue.Queue()
        self.upload_thread = None
        self.upload_active = False

        # Device instances
        self.davis = None
        self.ambient = None
        self.ecowitt = None
        self.fine_offset = None
        self.oregon = None
        self.weatherflow = None

        # UI Variables
        self.status_var = tk.StringVar(value="Meteorology v1.3 - Ready")
        self.device_var = tk.StringVar()
        self.port_var = tk.StringVar()
        self.api_key_var = tk.StringVar()
        self.app_key_var = tk.StringVar()
        self.station_id_var = tk.StringVar()
        self.interval_var = tk.StringVar(value="60")

        # Cloud upload variables
        self.wu_id_var = tk.StringVar()
        self.wu_password_var = tk.StringVar()
        self.cwop_id_var = tk.StringVar()
        self.cwop_passcode_var = tk.StringVar()
        self.ecowitt_mac_var = tk.StringVar()
        self.ecowitt_app_key_var = tk.StringVar()
        self.upload_enabled_var = tk.BooleanVar(value=False)

        # Location tagging
        self.location_var = tk.StringVar(value="outdoor")

        # Soil calibration factor
        self.soil_cal_var = tk.StringVar(value="1.0")

        # All devices
        self.all_devices = [
            "Davis Vantage Pro2", "Davis Vantage Vue", "Davis Envoy8X",
            "Ambient Weather WS-2902", "Ambient Weather WS-2000", "Ambient Weather WS-5000",
            "Ecowitt GW1000/GW1100", "Ecowitt HP2551", "Ecowitt WS6006", "Ecowitt WH57 Lightning",
            "Fine Offset WH1080", "Fine Offset WH2080", "Fine Offset WH3080",
            "Oregon Scientific WMR88", "Oregon Scientific WMR89", "Oregon Scientific WMR200",
            "WeatherFlow Tempest", "WeatherFlow Air", "WeatherFlow Sky",
            "Apogee SP-110/230", "Kipp & Zonen CMP3/6/10",
            "Gill WindMaster", "Campbell CSAT3",
            "Bosch BME280/680", "Sensirion SHT31/SCD30",
            "Meteostat (Global)", "METAR (Aviation)"
        ]

    def show_interface(self):
        self.open_window()

    def open_window(self):
        if self.window and self.window.winfo_exists():
            self.window.lift()
            return

        self.window = tk.Toplevel(self.app.root)
        self.window.title("Meteorology v1.3")
        self.window.geometry("600x480")
        self.window.minsize(580, 460)
        self.window.transient(self.app.root)

        self.ui_queue = ThreadSafeUI(self.window)
        self._build_compact_ui()

        self.upload_active = True
        self.upload_thread = threading.Thread(target=self._upload_loop, daemon=True)
        self.upload_thread.start()

        self.window.lift()
        self.window.focus_force()
        self.window.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_compact_ui(self):
        """600x480 UI - Enhanced with icons and station panel"""
        # ============ HEADER ============
        header = tk.Frame(self.window, bg="#3498db", height=35)
        header.pack(fill=tk.X)
        header.pack_propagate(False)

        tk.Label(header, text="🌦️", font=("Arial", 14),
                bg="#3498db", fg="white").pack(side=tk.LEFT, padx=5)
        tk.Label(header, text="METEOROLOGY", font=("Arial", 10, "bold"),
                bg="#3498db", fg="white").pack(side=tk.LEFT)
        tk.Label(header, text="v1.3", font=("Arial", 7),
                bg="#3498db", fg="#f1c40f").pack(side=tk.LEFT, padx=3)

        self.status_indicator = tk.Label(header, textvariable=self.status_var,
                                        font=("Arial", 7), bg="#3498db", fg="white")
        self.status_indicator.pack(side=tk.RIGHT, padx=5)

        # ============ DEVICE TOOLBAR ============
        toolbar = tk.Frame(self.window, bg="#ecf0f1", height=60)
        toolbar.pack(fill=tk.X)
        toolbar.pack_propagate(False)

        # Row 1: Device selection
        row1 = tk.Frame(toolbar, bg="#ecf0f1")
        row1.pack(fill=tk.X, pady=2)

        tk.Label(row1, text="Device:", font=("Arial", 7, "bold"),
                bg="#ecf0f1").pack(side=tk.LEFT, padx=2)
        self.device_combo = ttk.Combobox(row1, textvariable=self.device_var,
                                        values=self.all_devices, width=25)
        self.device_combo.pack(side=tk.LEFT, padx=2)
        self.device_combo.bind('<<ComboboxSelected>>', self._on_device_select)

        self.connect_btn = ttk.Button(row1, text="🔌 Connect",
                                      command=self._connect_device, width=8)
        self.connect_btn.pack(side=tk.LEFT, padx=2)

        self.conn_indicator = tk.Label(row1, text="●", fg="red",
                                       font=("Arial", 10), bg="#ecf0f1")
        self.conn_indicator.pack(side=tk.LEFT, padx=2)

        # Row 2: Connection parameters
        self.param_frame = tk.Frame(toolbar, bg="#ecf0f1")
        self.param_frame.pack(fill=tk.X, pady=2)

        tk.Label(self.param_frame, text="Port:", font=("Arial", 7),
                bg="#ecf0f1").pack(side=tk.LEFT, padx=2)
        ttk.Entry(self.param_frame, textvariable=self.port_var, width=12).pack(side=tk.LEFT, padx=2)

        self.search_btn = ttk.Button(self.param_frame, text="🔍 Search",
                                     command=self._search_stations, width=6)
        self.search_btn.pack(side=tk.LEFT, padx=2)

        tk.Label(self.param_frame, text="Station:", font=("Arial", 7),
                bg="#ecf0f1").pack(side=tk.LEFT, padx=2)
        self.station_selector = ttk.Combobox(self.param_frame, values=[], width=8)
        self.station_selector.pack(side=tk.LEFT, padx=2)
        self.station_selector.bind('<<ComboboxSelected>>', self._switch_station)

        self.last_reading_label = tk.Label(toolbar, text="No data",
                                          font=("Arial", 7, "bold"),
                                          bg="#ecf0f1", fg="#7f8c8d")
        self.last_reading_label.pack(side=tk.BOTTOM, pady=2)

        # ============ MAIN CONTENT - NOTEBOOK ============
        notebook = ttk.Notebook(self.window)
        notebook.pack(fill=tk.BOTH, expand=True, padx=3, pady=2)

        # Tab 1: Live Data (with icons)
        live_tab = tk.Frame(notebook, bg="white")
        notebook.add(live_tab, text="Live")

        grid = tk.Frame(live_tab, bg="white")
        grid.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        measurements = [
            ("🌡️ Temperature", "---°C", 0, 0),
            ("💧 Humidity", "---%", 0, 1),
            ("📊 Pressure", "---hPa", 0, 2),
            ("🌬️ Wind", "---m/s", 1, 0),
            ("💨 Gust", "---m/s", 1, 1),
            ("🧭 Direction", "---°", 1, 2),
            ("☔ Rain", "---mm", 2, 0),
            ("☀️ Solar", "---W/m²", 2, 1),
            ("🕶️ UV", "---", 2, 2),
            ("🌱 Soil Moisture", "---%", 3, 0),
            ("🌡️ Soil Temp", "---°C", 3, 1),
            ("⚡ Lightning", "---km", 3, 2),
        ]

        self.meas_labels = {}
        for label, default, r, c in measurements:
            f = tk.Frame(grid, bg="white", relief=tk.GROOVE, bd=1)
            f.grid(row=r, column=c, padx=2, pady=2, sticky="nsew")
            tk.Label(f, text=label, font=("Arial", 7, "bold"),
                    bg="#f0f0f0").pack(fill=tk.X)
            val = tk.Label(f, text=default, font=("Arial", 8, "bold"),
                          bg="white", fg="#2c3e50")
            val.pack(expand=True)
            self.meas_labels[label.split(' ', 1)[1]] = val

        for i in range(4): grid.rowconfigure(i, weight=1)
        for i in range(3): grid.columnconfigure(i, weight=1)

        # Tab 2: Station Info
        station_tab = tk.Frame(notebook, bg="white")
        notebook.add(station_tab, text="Stations")

        self.station_frame = tk.Frame(station_tab, bg="white")
        self.station_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        header_frame = tk.Frame(self.station_frame, bg="#f0f0f0")
        header_frame.pack(fill=tk.X, pady=2)
        for col, text in enumerate(["Station", "Location", "Last Update", "Battery", "RSSI", "Uptime"]):
            tk.Label(header_frame, text=text, font=("Arial", 7, "bold"),
                    bg="#f0f0f0").grid(row=0, column=col, padx=4, sticky=tk.W)

        self.station_canvas = tk.Canvas(self.station_frame, bg="white", height=100)
        scrollbar = ttk.Scrollbar(self.station_frame, orient="vertical",
                                  command=self.station_canvas.yview)
        self.station_list_frame = tk.Frame(self.station_canvas, bg="white")

        self.station_list_frame.bind(
            "<Configure>",
            lambda e: self.station_canvas.configure(
                scrollregion=self.station_canvas.bbox("all")
            )
        )

        self.station_canvas.create_window((0, 0), window=self.station_list_frame, anchor="nw")
        self.station_canvas.configure(yscrollcommand=scrollbar.set)

        self.station_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        loc_frame = tk.Frame(station_tab, bg="white")
        loc_frame.pack(fill=tk.X, padx=5, pady=5)

        tk.Label(loc_frame, text="Default Location:", font=("Arial", 7, "bold"),
                bg="white").pack(side=tk.LEFT, padx=2)
        ttk.Combobox(loc_frame, textvariable=self.location_var,
                     values=["outdoor", "indoor", "greenhouse"],
                     width=10, state="readonly").pack(side=tk.LEFT, padx=2)

        tk.Label(loc_frame, text="Soil Cal:", font=("Arial", 7, "bold"),
                bg="white").pack(side=tk.LEFT, padx=(10,2))
        ttk.Entry(loc_frame, textvariable=self.soil_cal_var, width=5).pack(side=tk.LEFT)
        tk.Label(loc_frame, text="(cal factor)", font=("Arial", 6),
                bg="white", fg="#888").pack(side=tk.LEFT, padx=2)

        # Tab 3: Log
        log_tab = tk.Frame(notebook, bg="white")
        notebook.add(log_tab, text="Log")

        self.log_listbox = tk.Listbox(log_tab, font=("Courier", 8), height=10)
        scroll = ttk.Scrollbar(log_tab, orient=tk.VERTICAL, command=self.log_listbox.yview)
        self.log_listbox.configure(yscrollcommand=scroll.set)
        self.log_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=5, pady=5)
        scroll.pack(side=tk.RIGHT, fill=tk.Y, pady=5)

        # Tab 4: Controls
        ctrl_tab = tk.Frame(notebook, bg="white")
        notebook.add(ctrl_tab, text="Controls")

        ttk.Button(ctrl_tab, text="📊 Read Now",
                  command=self._read_now,
                  width=15).pack(pady=5)

        self.live_btn = ttk.Button(ctrl_tab, text="▶ Start Live",
                                   command=self._toggle_live,
                                   width=15)
        self.live_btn.pack(pady=2)

        int_frame = tk.Frame(ctrl_tab, bg="white")
        int_frame.pack(pady=5)
        tk.Label(int_frame, text="Interval (s):", font=("Arial", 7),
                bg="white").pack(side=tk.LEFT)
        ttk.Entry(int_frame, textvariable=self.interval_var, width=5).pack(side=tk.LEFT, padx=2)

        # Cloud Upload Section
        cloud_frame = tk.LabelFrame(ctrl_tab, text="☁️ Cloud Upload", bg="white",
                                   font=("Arial", 8, "bold"), fg="#3498db")
        cloud_frame.pack(fill=tk.X, padx=5, pady=5)

        tk.Checkbutton(cloud_frame, text="Enable Auto-Upload",
                      variable=self.upload_enabled_var,
                      bg="white").pack(anchor=tk.W, padx=5)

        wu_frame = tk.Frame(cloud_frame, bg="white")
        wu_frame.pack(fill=tk.X, pady=2)
        tk.Label(wu_frame, text="WU ID:", font=("Arial", 7),
                bg="white").pack(side=tk.LEFT, padx=2)
        ttk.Entry(wu_frame, textvariable=self.wu_id_var, width=8).pack(side=tk.LEFT, padx=2)
        tk.Label(wu_frame, text="Key:", font=("Arial", 7),
                bg="white").pack(side=tk.LEFT, padx=2)
        ttk.Entry(wu_frame, textvariable=self.wu_password_var, width=8, show="*").pack(side=tk.LEFT, padx=2)

        cwop_frame = tk.Frame(cloud_frame, bg="white")
        cwop_frame.pack(fill=tk.X, pady=2)
        tk.Label(cwop_frame, text="CWOP ID:", font=("Arial", 7),
                bg="white").pack(side=tk.LEFT, padx=2)
        ttk.Entry(cwop_frame, textvariable=self.cwop_id_var, width=8).pack(side=tk.LEFT, padx=2)
        tk.Label(cwop_frame, text="Code:", font=("Arial", 7),
                bg="white").pack(side=tk.LEFT, padx=2)
        ttk.Entry(cwop_frame, textvariable=self.cwop_passcode_var, width=8, show="*").pack(side=tk.LEFT, padx=2)

        eco_frame = tk.Frame(cloud_frame, bg="white")
        eco_frame.pack(fill=tk.X, pady=2)
        tk.Label(eco_frame, text="MAC:", font=("Arial", 7),
                bg="white").pack(side=tk.LEFT, padx=2)
        ttk.Entry(eco_frame, textvariable=self.ecowitt_mac_var, width=8).pack(side=tk.LEFT, padx=2)
        tk.Label(eco_frame, text="App Key:", font=("Arial", 7),
                bg="white").pack(side=tk.LEFT, padx=2)
        ttk.Entry(eco_frame, textvariable=self.ecowitt_app_key_var, width=8, show="*").pack(side=tk.LEFT, padx=2)

        # Horizontal button row
        button_row = tk.Frame(ctrl_tab, bg="white")
        button_row.pack(pady=5)

        ttk.Button(button_row, text="📤 Test Upload",
                  command=self._test_upload,
                  width=12).pack(side=tk.LEFT, padx=2)

        ttk.Button(button_row, text="📤 Send to Table",
                  command=self.send_to_table,
                  width=12).pack(side=tk.LEFT, padx=2)

        ttk.Button(button_row, text="🗑️ Clear Log",
                  command=self._clear_log,
                  width=12).pack(side=tk.LEFT, padx=2)

        # ============ STATUS BAR ============
        status = tk.Frame(self.window, bg="#34495e", height=20)
        status.pack(fill=tk.X, side=tk.BOTTOM)
        status.pack_propagate(False)

        self.count_label = tk.Label(status,
            text=f"📊 0 readings · 0 stations",
            font=("Arial", 7), bg="#34495e", fg="white")
        self.count_label.pack(side=tk.LEFT, padx=5)

        self.status_icons = tk.Label(status,
            text="",
            font=("Arial", 7), bg="#34495e", fg="#bdc3c7")
        self.status_icons.pack(side=tk.RIGHT, padx=5)

        self.live_active = False
        self.live_thread = None

    def _on_device_select(self, event=None):
        """Update parameter fields based on device"""
        device = self.device_var.get()

        for widget in self.param_frame.winfo_children():
            if widget not in [self.station_selector]:
                widget.destroy()

        if "Davis" in device:
            tk.Label(self.param_frame, text="Port:", font=("Arial", 7),
                    bg="#ecf0f1").pack(side=tk.LEFT, padx=2)
            ttk.Entry(self.param_frame, textvariable=self.port_var, width=12).pack(side=tk.LEFT, padx=2)

        elif "Ambient" in device:
            tk.Label(self.param_frame, text="API Key:", font=("Arial", 7),
                    bg="#ecf0f1").pack(side=tk.LEFT, padx=2)
            ttk.Entry(self.param_frame, textvariable=self.api_key_var, width=10, show="*").pack(side=tk.LEFT, padx=2)
            tk.Label(self.param_frame, text="App Key:", font=("Arial", 7),
                    bg="#ecf0f1").pack(side=tk.LEFT, padx=2)
            ttk.Entry(self.param_frame, textvariable=self.app_key_var, width=10, show="*").pack(side=tk.LEFT, padx=2)

        elif "Ecowitt" in device:
            tk.Label(self.param_frame, text="Host/IP:", font=("Arial", 7),
                    bg="#ecf0f1").pack(side=tk.LEFT, padx=2)
            ttk.Entry(self.param_frame, textvariable=self.port_var, width=12).pack(side=tk.LEFT, padx=2)

        elif "Fine Offset" in device:
            tk.Label(self.param_frame, text="Port/HID:", font=("Arial", 7),
                    bg="#ecf0f1").pack(side=tk.LEFT, padx=2)
            ttk.Entry(self.param_frame, textvariable=self.port_var, width=12).pack(side=tk.LEFT, padx=2)

        elif "Oregon" in device:
            tk.Label(self.param_frame, text="Port:", font=("Arial", 7),
                    bg="#ecf0f1").pack(side=tk.LEFT, padx=2)
            ttk.Entry(self.param_frame, textvariable=self.port_var, width=12).pack(side=tk.LEFT, padx=2)

        elif "WeatherFlow" in device:
            tk.Label(self.param_frame, text="UDP Port:", font=("Arial", 7),
                    bg="#ecf0f1").pack(side=tk.LEFT, padx=2)
            ttk.Entry(self.param_frame, textvariable=self.port_var, width=8).pack(side=tk.LEFT, padx=2)
            tk.Label(self.param_frame, text="(50222)", font=("Arial", 6),
                    bg="#ecf0f1", fg="#7f8c8d").pack(side=tk.LEFT, padx=2)

        elif "Meteostat" in device or "METAR" in device:
            tk.Label(self.param_frame, text="Station ID:", font=("Arial", 7),
                    bg="#ecf0f1").pack(side=tk.LEFT, padx=2)
            ttk.Entry(self.param_frame, textvariable=self.station_id_var, width=8).pack(side=tk.LEFT, padx=2)

        else:
            tk.Label(self.param_frame, text="Port:", font=("Arial", 7),
                    bg="#ecf0f1").pack(side=tk.LEFT, padx=2)
            ttk.Entry(self.param_frame, textvariable=self.port_var, width=12).pack(side=tk.LEFT, padx=2)

    def _search_stations(self):
        """Enhanced station search with auto-discovery"""
        device = self.device_var.get()

        if "Meteostat" in device:
            try:
                import meteostat
                from meteostat import Stations
                stations = Stations()
                nearby = list(stations.region(40.0, -100.0, 200))[:5]
                if nearby:
                    stations_list = "\n".join([f"{s.get('id')}: {s.get('name')}" for s in nearby])
                    messagebox.showinfo("Nearby Stations", f"Found stations:\n\n{stations_list}")
                else:
                    messagebox.showinfo("No Stations", "No stations found in region")
            except:
                messagebox.showerror("Error", "Meteostat not installed")

        elif "METAR" in device:
            messagebox.showinfo("METAR", "Enter ICAO code (e.g., KJFK, KLAX, EGLL)")

        elif "Fine Offset" in device:
            try:
                import usb.core
                found = [f"{name} (VID:{vid:04x} PID:{pid:04x})"
                         for vid, pid, name in FineOffsetDriver.FINE_OFFSET_IDS
                         if usb.core.find(idVendor=vid, idProduct=pid) is not None]
                msg = ("Found Fine Offset devices:\n\n" + "\n".join(found)) if found else \
                      "No Fine Offset USB console found."
                messagebox.showinfo("Scan Results", msg)
            except Exception as e:
                messagebox.showinfo("USB Scan", f"USB scan not possible: {e}")

        elif "WeatherFlow" in device:
            msg = "WeatherFlow stations broadcast on UDP port 50222\n\n"
            msg += "To discover stations:\n"
            msg += "1. Ensure station is on same network\n"
            msg += "2. Start listening (connect)\n"
            msg += "3. Check logs for 'evt_strike' or 'obs_st' messages"
            messagebox.showinfo("WeatherFlow Discovery", msg)

        elif "Oregon" in device:
            try:
                import serial.tools.list_ports
                ports = serial.tools.list_ports.comports()
                oregon_ports = []
                for p in ports:
                    if any(x in p.description.lower() for x in ['oregon', 'wmr', 'cp210']):
                        oregon_ports.append(f"{p.device}: {p.description}")

                if oregon_ports:
                    msg = "Found Oregon Scientific devices:\n\n" + "\n".join(oregon_ports)
                else:
                    msg = "No Oregon Scientific devices found.\nTry entering port manually (e.g., COM3, /dev/ttyUSB0)"
                messagebox.showinfo("Scan Results", msg)
            except:
                messagebox.showinfo("Port Scan", "Enter port manually (e.g., COM3, /dev/ttyUSB0)")

        else:
            try:
                import serial.tools.list_ports
                ports = serial.tools.list_ports.comports()
                if ports:
                    port_list = "\n".join([f"{p.device}: {p.description}" for p in ports[:10]])
                    messagebox.showinfo("Available Ports", f"Found ports:\n\n{port_list}")
                else:
                    messagebox.showinfo("No Ports", "No serial ports found")
            except:
                messagebox.showinfo("Port Scan", "Enter port manually")

    def _connect_device(self):
        """Connect to selected device"""
        device = self.device_var.get()
        if not device:
            messagebox.showwarning("No Selection", "Select a device first")
            return

        self.connect_btn.config(state='disabled')
        self._update_status(f"Connecting...", "#f39c12")

        def connect_thread():
            success = False
            msg = ""
            driver = None
            device_type = ""
            station_id = ""

            try:
                if "Davis" in device:
                    driver = DavisWeatherStationDriver(port=self.port_var.get(), model=device)
                    success, msg = driver.connect()
                    device_type = "davis"
                    station_id = driver.serial_num

                elif "Ambient" in device:
                    driver = AmbientWeatherDriver(
                        api_key=self.api_key_var.get(),
                        app_key=self.app_key_var.get()
                    )
                    success, msg = driver.connect()
                    device_type = "ambient"
                    station_id = driver.station_id

                elif "Ecowitt" in device:
                    driver = EcowittDriver(host=self.port_var.get(), model=device)
                    success, msg = driver.connect()
                    device_type = "ecowitt"
                    station_id = driver.station_id

                elif "Fine Offset" in device:
                    try:
                        soil_cal = float(self.soil_cal_var.get())
                    except:
                        soil_cal = None
                    driver = FineOffsetDriver(port=self.port_var.get(), model=device, soil_cal_factor=soil_cal)
                    success, msg = driver.connect()
                    device_type = "fine_offset"
                    station_id = driver.station_id

                elif "Oregon" in device:
                    driver = OregonScientificDriver(port=self.port_var.get(), model=device)
                    success, msg = driver.connect()
                    device_type = "oregon"
                    station_id = driver.station_id

                elif "WeatherFlow" in device:
                    port = int(self.port_var.get()) if self.port_var.get() else 50222
                    driver = WeatherFlowDriver(port=port, model=device)
                    success, msg = driver.connect()
                    device_type = "weatherflow"
                    station_id = driver.station_id

                else:
                    success = False
                    msg = f"Driver for {device} not implemented"

            except Exception as e:
                success = False
                msg = str(e)

            def update_ui():
                self.connect_btn.config(state='normal')
                if success:
                    self.devices[station_id] = {
                        'driver': driver,
                        'type': device_type,
                        'model': device,
                        'name': f"{device} ({station_id[:8]})",
                        'connected': True,
                        'location': self.location_var.get()
                    }

                    if station_id not in self.measurements:
                        self.measurements[station_id] = []

                    self.station_selector['values'] = [d['name'] for d in self.devices.values()]
                    self.station_selector.set(self.devices[station_id]['name'])
                    self.active_station = station_id

                    self.conn_indicator.config(fg="#2ecc71")
                    self._update_status(f"✅ Connected: {len(self.devices)} stations", "#27ae60")
                    self._update_station_list()
                else:
                    self.conn_indicator.config(fg="red")
                    self._update_status(f"❌ {msg[:30]}", "#e74c3c")
                    messagebox.showerror("Connection Failed", msg)

            self.ui_queue.schedule(update_ui)

        threading.Thread(target=connect_thread, daemon=True).start()

    def _switch_station(self, event=None):
        """Switch active station in UI"""
        station_name = self.station_selector.get()
        for sid, info in self.devices.items():
            if info['name'] == station_name:
                self.active_station = sid
                if sid in self.last_measurement:
                    self._update_display(self.last_measurement[sid])
                break

    def _update_station_list(self):
        """Update the station info panel"""
        for widget in self.station_list_frame.winfo_children():
            widget.destroy()

        for row, (station_id, info) in enumerate(self.devices.items()):
            frame = tk.Frame(self.station_list_frame, bg="white")
            frame.pack(fill=tk.X, pady=1)

            tk.Label(frame, text=info['name'][:15], font=("Arial", 7),
                    bg="white", width=15, anchor=tk.W).grid(row=0, column=0, padx=2)

            location = info.get('location', 'outdoor')
            loc_icon = "🏠" if location == "indoor" else "🌳" if location == "outdoor" else "🌱"
            tk.Label(frame, text=f"{loc_icon} {location}", font=("Arial", 7),
                    bg="white", width=10, anchor=tk.W).grid(row=0, column=1, padx=2)

            if station_id in self.last_measurement:
                last = self.last_measurement[station_id].timestamp
                time_str = last.strftime("%H:%M:%S")
            else:
                time_str = "---"
            tk.Label(frame, text=time_str, font=("Arial", 7),
                    bg="white", width=8, anchor=tk.W).grid(row=0, column=2, padx=2)

            battery = ""
            if station_id in self.last_measurement:
                meas = self.last_measurement[station_id]
                if meas.battery_voltage:
                    batt = meas.battery_voltage
                    if batt > 2.8:
                        battery = "🔋 Good"
                    elif batt > 2.5:
                        battery = "🪫 Low"
                    else:
                        battery = "⚠️ Critical"
            tk.Label(frame, text=battery, font=("Arial", 7),
                    bg="white", width=8, anchor=tk.W).grid(row=0, column=3, padx=2)

            rssi = ""
            if station_id in self.last_measurement:
                rssi_val = self.last_measurement[station_id].rssi
                if rssi_val:
                    rssi = f"{rssi_val} dBm"
            tk.Label(frame, text=rssi, font=("Arial", 7),
                    bg="white", width=8, anchor=tk.W).grid(row=0, column=4, padx=2)

            uptime = ""
            if station_id in self.last_measurement:
                uptime_val = self.last_measurement[station_id].uptime_days
                if uptime_val:
                    uptime = f"{uptime_val:.1f}d"
            tk.Label(frame, text=uptime, font=("Arial", 7),
                    bg="white", width=6, anchor=tk.W).grid(row=0, column=5, padx=2)

    def _read_now(self):
        """Read current data from all connected stations"""
        if not self.devices:
            messagebox.showwarning("Not Connected", "Connect a device first")
            return

        def read_thread():
            for station_id, info in self.devices.items():
                try:
                    driver = info['driver']
                    device_type = info['type']

                    if device_type == "davis":
                        meas = driver.read_live_data()
                    elif device_type == "ambient":
                        meas = driver.read_live_data()
                    elif device_type == "ecowitt":
                        meas = driver.read_live_data()
                    elif device_type == "fine_offset":
                        meas = driver.read_live_data()
                    elif device_type == "oregon":
                        meas = driver.read_live_data()
                    elif device_type == "weatherflow":
                        meas = driver.read_live_data()
                    else:
                        meas = None

                    if meas:
                        meas.station_id = station_id
                        meas.location = info.get('location', 'outdoor')
                        self.measurements[station_id].append(meas)
                        self.last_measurement[station_id] = meas

                        if self.upload_enabled_var.get():
                            self.upload_queue.put(meas)

                        if station_id == self.active_station:
                            self.ui_queue.schedule(self._update_display, meas)

                except Exception as e:
                    print(f"Read error for {station_id}: {e}")

        threading.Thread(target=read_thread, daemon=True).start()

    def _update_display(self, meas: EnvironmentalMeasurement):
        """Update UI with new measurement"""
        self.meas_labels["Temperature"].config(
            text=f"{meas.temperature_c:.1f}°C" if meas.temperature_c else "---°C")
        self.meas_labels["Humidity"].config(
            text=f"{meas.relative_humidity_pct:.0f}%" if meas.relative_humidity_pct else "---%")
        self.meas_labels["Pressure"].config(
            text=f"{meas.pressure_hpa:.1f}hPa" if meas.pressure_hpa else "---hPa")
        self.meas_labels["Wind"].config(
            text=f"{meas.wind_speed_ms:.1f}m/s" if meas.wind_speed_ms else "---m/s")
        self.meas_labels["Gust"].config(
            text=f"{meas.wind_gust_ms:.1f}m/s" if meas.wind_gust_ms else "---m/s")
        self.meas_labels["Direction"].config(
            text=f"{meas.wind_direction_deg:.0f}°" if meas.wind_direction_deg else "---°")
        self.meas_labels["Rain"].config(
            text=f"{meas.rainfall_mm:.1f}mm" if meas.rainfall_mm else "---mm")
        self.meas_labels["Solar"].config(
            text=f"{meas.solar_radiation_w_m2:.0f}" if meas.solar_radiation_w_m2 else "---")
        self.meas_labels["UV"].config(
            text=f"{meas.uv_index:.1f}" if meas.uv_index else "---")

        self.meas_labels["Soil Moisture"].config(
            text=f"{meas.soil_moisture_pct:.0f}%" if meas.soil_moisture_pct else "---%")
        self.meas_labels["Soil Temp"].config(
            text=f"{meas.soil_temperature_c:.1f}°C" if meas.soil_temperature_c else "---°C")

        lightning_text = "---"
        if meas.lightning_distance_km:
            lightning_text = f"{meas.lightning_distance_km:.1f}km"
            if meas.lightning_strike_count:
                lightning_text += f" ({meas.lightning_strike_count})"
        self.meas_labels["Lightning"].config(text=lightning_text)

        temp_str = f"{meas.temperature_c:.1f}°C" if meas.temperature_c else "---"
        station_name = self.devices.get(meas.station_id, {}).get('name', '')
        self.last_reading_label.config(text=f"{station_name}: {temp_str}")

        if meas.quality_flag != "good":
            self.status_indicator.config(fg="#e74c3c")
        else:
            self.status_indicator.config(fg="white")

        timestamp = meas.timestamp.strftime("%H:%M:%S")
        temp = f"{meas.temperature_c:.1f}°C" if meas.temperature_c else "---"
        humid = f"{meas.relative_humidity_pct:.0f}%" if meas.relative_humidity_pct else "---"
        soil = f"Soil:{meas.soil_moisture_pct:.0f}%" if meas.soil_moisture_pct else ""
        lightning = f"⚡{meas.lightning_distance_km:.0f}km" if meas.lightning_distance_km else ""

        log_entry = f"[{timestamp}] {station_name[:10]}: {temp} {humid} {soil} {lightning}"
        self.log_listbox.insert(0, log_entry)
        if self.log_listbox.size() > 50:
            self.log_listbox.delete(50, tk.END)

        self._update_station_list()

        station_icons = []
        for station_id, info in self.devices.items():
            if station_id in self.last_measurement:
                icon = "✅" if info.get('connected') else "❌"
                station_icons.append(icon)

        self.status_icons.config(text=" ".join(station_icons))

        total_readings = sum(len(v) for v in self.measurements.values())
        outdoor = sum(1 for sid in self.devices if self.devices[sid].get('location') == 'outdoor')
        indoor = sum(1 for sid in self.devices if self.devices[sid].get('location') == 'indoor')

        self.count_label.config(
            text=f"📊 {total_readings} readings · {outdoor}🌳 {indoor}🏠"
        )

    def _test_upload(self):
        """Test cloud upload with last measurement"""
        if not self.last_measurement:
            messagebox.showwarning("No Data", "Collect data first")
            return

        if self.cwop_id_var.get() and not self.cwop_position:
            self._ask_cwop_position()
        self._upload_to_clouds(self.last_measurement.get(self.active_station))

    def _ask_cwop_position(self):
        text = simpledialog.askstring(
            "Station position", "CWOP publishes your station's position.\n"
            "Latitude, longitude in decimal degrees (south and west negative):", parent=self.window)
        if not text:
            return
        try:
            lat, lon = (float(x) for x in text.split(","))
        except ValueError:
            lat = lon = None
        if CWOPUploader.valid_position(lat, lon):
            self.cwop_position = (lat, lon)
        else:
            messagebox.showerror("Station position", "Not a valid position. Example: 40.7580, -73.9855")

    def _upload_to_clouds(self, meas: EnvironmentalMeasurement):
        """Upload measurement to all configured cloud services"""
        if not meas:
            return

        if self.wu_id_var.get() and self.wu_password_var.get():
            if not self.wu_uploader:
                self.wu_uploader = WeatherUndergroundUploader(
                    self.wu_id_var.get(),
                    self.wu_password_var.get()
                )
            success, msg = self.wu_uploader.upload(meas)
            self.ui_queue.schedule(self._log_message, f"WU: {msg}")

        if self.cwop_id_var.get() and self.cwop_passcode_var.get():
            if not self.cwop_uploader:
                self.cwop_uploader = CWOPUploader(
                    self.cwop_id_var.get(),
                    self.cwop_passcode_var.get()
                )
            self.cwop_uploader.latitude, self.cwop_uploader.longitude = self.cwop_position or (None, None)
            success, msg = self.cwop_uploader.upload(meas)
            self.ui_queue.schedule(self._log_message, f"CWOP: {msg}")

        if self.ecowitt_mac_var.get() and self.ecowitt_app_key_var.get():
            if not self.ecowitt_uploader:
                self.ecowitt_uploader = EcowittCloudUploader(
                    self.ecowitt_mac_var.get(),
                    self.ecowitt_app_key_var.get()
                )
            success, msg = self.ecowitt_uploader.upload(meas)
            self.ui_queue.schedule(self._log_message, f"Ecowitt: {msg}")

    def _upload_loop(self):
        """Background thread for cloud uploads with change detection"""
        last_uploaded = {}

        while self.upload_active:
            try:
                meas = self.upload_queue.get(timeout=1)

                if meas and self.upload_enabled_var.get():
                    station_id = meas.station_id

                    value_hash = hash((
                        round(meas.temperature_c or 0, 1),
                        round(meas.relative_humidity_pct or 0),
                        round(meas.wind_speed_ms or 0, 1),
                        meas.lightning_strike_count or 0
                    ))

                    last_hash = last_uploaded.get(station_id)
                    if last_hash != value_hash or meas.lightning_strike_count:
                        self._upload_to_clouds(meas)
                        last_uploaded[station_id] = value_hash

            except queue.Empty:
                continue
            except:
                pass

    def _log_message(self, msg: str):
        """Add message to log"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.log_listbox.insert(0, f"[{timestamp}] {msg}")
        if self.log_listbox.size() > 50:
            self.log_listbox.delete(50, tk.END)

    def _toggle_live(self):
        """Toggle live data streaming"""
        if not self.devices:
            messagebox.showwarning("Not Connected", "Connect a device first")
            return

        if self.live_active:
            self.live_active = False
            self.live_btn.config(text="▶ Start Live")
            self._update_status("Live stopped", "#3498db")
        else:
            self.live_active = True
            self.live_btn.config(text="⏹ Stop Live")
            self._update_status("Live streaming", "#27ae60")
            self._start_live_thread()

    def _start_live_thread(self):
        """Start live data thread for all stations"""
        def live_loop():
            interval = int(self.interval_var.get())
            while self.live_active:
                self._read_now()
                time.sleep(interval)

        self.live_thread = threading.Thread(target=live_loop, daemon=True)
        self.live_thread.start()

    def _clear_log(self):
        """Clear the log"""
        self.log_listbox.delete(0, tk.END)

    def _update_status(self, message, color=None):
        self.status_var.set(message)
        if color and self.status_indicator:
            self.status_indicator.config(fg=color)

    def send_to_table(self):
        """Send measurements from all stations to main table"""
        if not self.measurements:
            messagebox.showwarning("No Data", "No measurements to send")
            return

        all_data = []
        for station_id, meas_list in self.measurements.items():
            for meas in meas_list:
                all_data.append(meas.to_dict())

        try:
            self.app.import_data_from_plugin(all_data)
            self._update_status(f"✅ Sent {len(all_data)} measurements")
        except AttributeError:
            messagebox.showwarning("Integration", "Main app: import_data_from_plugin() required")
        except Exception as e:
            messagebox.showerror("Error", str(e))

    def collect_data(self) -> List[Dict]:
        """Collect all measurements for external use"""
        all_data = []
        for station_id, meas_list in self.measurements.items():
            for meas in meas_list:
                all_data.append(meas.to_dict())
        return all_data

    def _on_close(self):
        """Clean shutdown"""
        self.live_active = False
        self.upload_active = False

        for station_id, info in self.devices.items():
            driver = info['driver']
            if driver and hasattr(driver, 'disconnect'):
                try:
                    driver.disconnect()
                except:
                    pass

        if self.window:
            self.window.destroy()
            self.window = None

# ============================================================================
# SIMPLE PLUGIN REGISTRATION
# ============================================================================
def setup_plugin(main_app):
    """Register plugin"""
    plugin = MeteorologyEnvironmentalSuitePlugin(main_app)

    if hasattr(main_app, 'left') and main_app.left is not None:
        main_app.left.add_hardware_button(
            name=PLUGIN_INFO.get("name", "Meteorology & Environment"),
            icon=PLUGIN_INFO.get("icon", "🌦️"),
            command=plugin.show_interface
        )
        print(f"✅ Added: {PLUGIN_INFO.get('name')} v1.3.0")

    return plugin
