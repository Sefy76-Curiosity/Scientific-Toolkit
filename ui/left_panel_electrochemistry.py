"""
Left panel of the Electrochemistry hardware suite (plugins/hardware/electrochemistry_unified_suite.py).

Built on ui/left_panel_hw.SuitePanelBase. It uses the suite's own create_instrument() factory, its instrument wrappers,
EchemMeasurement and parse_echem_file(), so a row made here has the columns that "Send to table" in the full suite makes
(EchemMeasurement.to_dict()).

  Live control        PalmSens, BioLogic, Zahner, Arbin, Ivium, Gamry (CV), Neware, Maccor, CHI: connect through a vendor or
                      open-source Python package (a missing package / DLL / non-Windows system is the connect message)
  File import only    Gamry .DTA files (the live Gamry entry above runs CV only)
  Read                the wrappers have no read(): Read takes a snapshot (fetch_status + fetch_data) of what the connected
                      instrument has recorded so far (identification, V/I extremes, capacity, safety state)
  File import         .dta .mpr .nda .ndax .pssession .csv .txt .xlsx .xls via parse_echem_file()

NOT driven from here: setting up and starting an experiment (CV, LSV, CA, CP, Pulse, EIS, CCCV, Arbin schedule, Ivium
method, safety-limit boxes, temperature probe). That logic lives in the suite window's callbacks
(_apply_technique, _choose_program, _start_experiment, _acquisition_loop): use Open Full Suite for it.
"""
import re
from datetime import datetime
from pathlib import Path

import numpy as np

from ui.left_panel_hw import Field, SuitePanelBase

LIVE = "Live control"
FILE_ONLY = "File import only"
# Gamry: CV only; Neware, Maccor and CHI are driven through their open-source libraries
LIVE_MODELS = ["PalmSens", "BioLogic", "Zahner", "Arbin", "Ivium", "Gamry", "Neware", "Maccor", "CHI"]
FILE_MODELS = ["Gamry"]
# the technique tabs of the suite window (_apply_technique) and what the file parsers write
TECHNIQUES = ["CV", "LSV", "CA", "CP", "Pulse", "EIS", "CCCV"]
CYCLERS = ("Arbin", "Neware", "Maccor")          # battery cyclers: capacity / coulombic efficiency make sense
# safety limits the suite window starts with (_init_ui_vars: 5 / -5 / 1 / 60), applied on connect (line ~1983)
DEFAULT_LIMITS = (5.0, -5.0, 1.0, 60.0)
_HOSTPORT = re.compile(r"^[A-Za-z0-9_.\-]+:\d+$")
_IPV4 = re.compile(r"^\d{1,3}(\.\d{1,3}){3}$")


class Panel(SuitePanelBase):
    STEM = "electrochemistry_unified_suite"

    # ------------------------------------------------------------ devices
    def categories(self):
        return [LIVE, FILE_ONLY]

    def models(self, category):
        return list(LIVE_MODELS if category == LIVE else FILE_MODELS if category == FILE_ONLY else [])

    def connection(self, category, model):
        if category != LIVE:
            return {"kind": "none", "label": ""}
        if model == "PalmSens":
            return {"kind": "serial", "label": "Serial port or IP (blank = auto-discover)"}
        if model == "BioLogic":
            return {"kind": "tcp", "label": "IP address (blank = USB)"}
        if model == "Arbin":
            return {"kind": "tcp", "label": "Host PC IP[:port]"}
        if model in ("Neware", "Maccor"):
            return {"kind": "tcp", "label": "Server IP[:port]"}
        if model == "CHI":
            return {"kind": "tcp", "label": "Path to chi760e.exe (or other CHI program)"}
        if model == "Gamry":
            return {"kind": "tcp", "label": "Path to Gamry's python.exe"}
        return {"kind": "none", "label": ""}            # Zahner searches by itself, Ivium talks to IviumSoft

    def _kwargs(self, model, param):
        """Same mapping as the suite's _connect_instrument (lines 1931-1957): USB / TCP ip[:port] / Serial port."""
        p = (param or "").strip()
        if not p:
            return {} if model == "Arbin" else {"connection_type": "usb"}
        is_net = bool(_HOSTPORT.match(p) or _IPV4.match(p)) or model in ("BioLogic", "Arbin", "Neware", "Maccor")
        if is_net:
            if ":" in p:
                ip, port = p.rsplit(":", 1)
                return {"ip": ip, "port": int(port)}
            return {"ip": p}
        return {"port": p}

    def open_device(self, category, model, param):
        s = self.suite
        try:
            kwargs = self._kwargs(model, param)
        except ValueError:
            raise ValueError(f"'{param}' is not a valid address (use ip or ip:port)")
        if model in ("Neware", "Maccor") and "ip" not in kwargs:
            raise ValueError(f"Enter the {model} server IP address")
        if model == "CHI" and not (param or "").strip():
            raise ValueError("Enter the path to the CHI program")
        if model == "Gamry" and category == "Live control":
            if not (param or "").strip():
                raise ValueError("Enter the path to Gamry's python.exe")
            kwargs = {"port": param.strip()}
        if category != "Live control":
            kwargs = {}                                   # file entries take no address
        drv = s.create_instrument(model, **kwargs)
        if drv is None:
            raise RuntimeError(f"No driver for {model}")
        ok, msg = drv.connect()                          # a missing vendor package / DLL comes back as the message
        if not ok:
            raise RuntimeError(msg or f"Could not connect to {model}")
        try:                                             # the suite applies its safety boxes right after connecting
            drv.set_safety_limits(*DEFAULT_LIMITS)
        except Exception:
            pass
        return drv, msg or f"Connected to {model}"

    def read_device(self, driver, category, model):
        status = driver.fetch_status() if hasattr(driver, "fetch_status") else {}
        data = driver.fetch_data() if hasattr(driver, "fetch_data") else {}
        return {"status": status or {}, "data": data or {},
                "instrument": f"{getattr(driver, 'manufacturer', '')} {getattr(driver, 'model', '')}".strip(),
                "channel": getattr(driver, "current_channel", None), "channels": getattr(driver, "channels", 1),
                "violation": getattr(driver, "violation_reason", "") if getattr(driver, "safety_violation", False) else "",
                "error": getattr(driver, "last_error", "")}

    # ------------------------------------------------------------ fields
    def common_fields(self):
        return [Field("Instrument", group="Run"),
                Field("Technique", type="text"),
                Field("Channel", type="number"),
                Field("Status")]

    def device_fields(self, category, model):
        f = [Field("V_max", "V max", "V", "number", group="Voltage / current"),
             Field("V_min", "V min", "V", "number"),
             Field("I_max", "I max", "A", "number"),
             Field("I_min", "I min", "A", "number"),
             Field("Scan_rate_mV_s", "Scan rate", "mV/s", "number", group="Method")]
        if model in CYCLERS:
            f += [Field("Capacity_Ah", "Capacity", "Ah", "number", group="Battery cycler"),
                  Field("CE_%", "Coulombic efficiency", "%", "number"),
                  Field("Temp_max_C", "Max temperature", "°C", "number")]
        if category == LIVE:
            f.append(Field("Safety_Violation", "Safety violation", group="Safety"))
        return f

    def map_reading(self, category, model, data):
        data = data or {}
        arrays = data.get("data") or {}
        status = data.get("status") or {}
        out = {"Instrument": data.get("instrument") or None}
        ch = data.get("channel")
        if ch and (data.get("channels") or 1) > 1:
            out["Channel"] = ch
        if status.get("technique"):
            out["Technique"] = status["technique"]
        n = max([len(a) for a in arrays.values()] or [0])
        if n:
            m = self.suite.EchemMeasurement(
                timestamp=datetime.now(), sample_id="", instrument="", time_s=arrays.get("time_s"),
                voltage_V=arrays.get("voltage_V"), current_A=arrays.get("current_A"),
                capacity_Ah=arrays.get("capacity_Ah"), temperature_C=arrays.get("temperature_C"))
            d = m.to_dict()
            for k in ("V_max", "V_min", "I_max", "I_min", "Capacity_Ah", "Temp_max_C"):
                if k in d:
                    out[k] = d[k]
        if data.get("violation"):
            out["Safety_Violation"] = data["violation"]
        if n:
            v = arrays.get("voltage_V")
            vtxt = f", V {float(np.min(v)):.3g} to {float(np.max(v)):.3g}" if v is not None and len(v) else ""
            live = f"{n} points{vtxt}"
        elif status.get("running"):
            live = "running, no data yet"
        else:
            live = "connected, no data recorded"
        if data.get("violation"):
            live += f" | SAFETY {data['violation']}"
        if data.get("error"):
            live += f" | {str(data['error'])[:40]}"
        return {k: v for k, v in out.items() if v not in (None, "")}, live

    # ------------------------------------------------------------ file import
    def import_formats(self):
        s = self.suite
        up = lambda exts: " ".join(f"*{e} *{e.upper()}" for e in exts)
        native = getattr(s, "NATIVE_EXTENSIONS", ())
        generic = getattr(s, "GENERIC_EXTENSIONS", ())
        return [("All electrochemistry files", up(tuple(native) + tuple(generic))),
                ("Gamry DTA", up([e for e in native if e == ".dta"])),
                ("BioLogic MPR", up([e for e in native if e == ".mpr"])),
                ("Neware NDA / NDAX", up([e for e in native if e in (".nda", ".ndax")])),
                ("PalmSens session", up([e for e in native if e == ".pssession"])),
                ("CSV / TXT / Excel (Arbin, Maccor, CHI ...)", up(generic))]

    def import_file(self, path):
        meas = self.suite.parse_echem_file(path)         # raises ValueError / ImportError with the reason
        if not meas:
            raise ValueError("No measurement found in the file")
        m = meas[0]
        d = m.to_dict()
        if not self.sample_id_var.get().strip():
            self.sample_id_var.set(m.sample_id)
        vals = {k: v for k, v in d.items() if k not in ("Timestamp", "Sample_ID")}
        more = f" The file holds {len(meas)} curves; the first is loaded, use Open Full Suite for all." if len(meas) > 1 else ""
        return vals, f"Loaded {Path(path).name}: {m.instrument} {m.technique}.{more}".replace("  ", " ")

    # ------------------------------------------------------------ the row
    def build_row(self, values):
        """Same columns as 'Send to table' in the full suite: EchemMeasurement.to_dict() (empty values are dropped)."""
        s = self.suite
        v = dict(values)

        def flt(k):
            try:
                return float(v[k]) if k in v and str(v[k]).strip() != "" else None
            except (TypeError, ValueError):
                return None

        def pair(lo, hi):
            vals = [x for x in (flt(lo), flt(hi)) if x is not None]
            return np.array(vals) if vals else None
        ch = flt("Channel")
        violation = str(v.get("Safety_Violation", "")).strip()
        m = s.EchemMeasurement(
            timestamp=datetime.now(), sample_id=v.get("Sample_ID", ""), instrument=str(v.get("Instrument", "")).strip(),
            technique=str(v.get("Technique", "")).strip(), channel=int(ch) if ch else 1,
            voltage_V=pair("V_min", "V_max"), current_A=pair("I_min", "I_max"),
            capacity_Ah=np.array([flt("Capacity_Ah")]) if flt("Capacity_Ah") is not None else None,
            temperature_C=np.array([flt("Temp_max_C")]) if flt("Temp_max_C") is not None else None,
            coulombic_efficiency_pct=flt("CE_%"), scan_rate_mV_s=flt("Scan_rate_mV_s"),
            safety_violation=bool(violation), violation_reason=violation,
            status=str(v.get("Status", "")).strip() or "complete")
        row = m.to_dict()
        for k in ("V_max", "V_min", "I_max", "I_min"):       # only the extremes that were really entered
            if flt(k) is None:
                row.pop(k, None)
        if str(v.get("Notes", "")).strip():
            row["Notes"] = str(v["Notes"]).strip()
        return {k: ("" if x is None else x if isinstance(x, str) else str(x)) for k, x in row.items()}
