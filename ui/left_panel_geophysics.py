"""
Left panel of the Geophysics hardware suite (plugins/hardware/geophysics_unified_suite.py).

The suite has no device table: its devices are the driver classes at module level and its instrument files are read
by module-level parsers. This panel lists exactly those, grouped by method, and builds the same rows as
"Send to table" (SeismicTrace / GeophoneData / GPRData / ERTData / EMData / MTData / MagneticData / GravityData /
IMUData / GNSSPosition / EnvironmentalData .to_dict()).

  Live (driver in the suite)
    Seismic & Geophone    SM-24 Geophone + ADS1115 (GeophoneADS1115Driver.read_trace, 2 s trace -> metadata row)
    EM Induction          Geonics EM38/EM31/EM34 (GeonicsEMDriver.read_measurement)
    Magnetics             MARTAS GEM / Geometrics / LEMI (MARTASMagnetometerDriver.read_measurement)
    IMU                   BNO055 (IMUBNO055Driver.read_all)
    GNSS & Total Station  NMEA GNSS receiver (GNSSDriver.get_position), OpenADMS total station serial / TCP
    Environmental         Campbell CR datalogger (CampbellCRDriver.get_data)
  File import only (the suite has a parser, no driver)
    SAC, MiniSEED, GSSI DZT, Sensors & Software DT1, ERTLab .dat/.data, EDI, Bartington CSV, Geometrics G-858, Scintrex CG

Not covered here (the suite itself only has a stub that prints a message): Xdas DAS and QuSpin QZFM. Use Open Full Suite.
"""
import os
from datetime import datetime
from pathlib import Path

from ui.left_panel_hw import Field, SuitePanelBase

FILE_ONLY = None                    # a model with no driver: data comes from a file

# kind -> (dataclass name in the suite, [(column written by to_dict, dataclass attribute, type, unit)])
LAT = ("Latitude", "latitude", "number", "deg")
LON = ("Longitude", "longitude", "number", "deg")
SRC = ("File_Source", "file_source", "text", "")
KINDS = {
    "seismic": ("SeismicTrace", [("Channel", "channel", "text", ""), ("Sampling_Rate_Hz", "sampling_rate", "number", "Hz"),
                                 ("Samples", "npts", "int", ""), LAT, LON, SRC]),
    "geophone": ("GeophoneData", [("Channel", "channel", "text", ""), ("Sampling_Rate_Hz", "sampling_rate", "number", "Hz"),
                                  ("Samples", "npts", "int", ""), ("ADC_Bits", "adc_resolution_bits", "int", "bit")]),
    "gpr": ("GPRData", [("Frequency_MHz", "antenna_frequency_mhz", "number", "MHz"),
                        ("Time_Window_ns", "time_window_ns", "number", "ns"),
                        ("Samples_per_Trace", "samples_per_trace", "int", ""), ("Traces", "traces", "int", ""), SRC]),
    "ert": ("ERTData", [("Measurements", "n_measurements", "int", ""),
                        ("Electrode_Spacing_m", "electrode_spacing", "number", "m"), SRC]),
    "em": ("EMData", [("Conductivity_mS_m", "conductivity_ms_m", "number", "mS/m"),
                      ("Inphase_ppm", "inphase_ppm", "number", "ppm"), ("Quadrature_ppm", "quadrature_ppm", "number", "ppm"),
                      ("Coil_Spacing_m", "coil_spacing_m", "number", "m"), ("Frequency_Hz", "frequency_hz", "number", "Hz"),
                      LAT, LON]),
    "mt": ("MTData", [("Frequencies", "n_frequencies", "int", ""), SRC]),
    "magnetics": ("MagneticData", [("Total_Field_nT", "total_field_nt", "number", "nT"), ("Gradient_nT", "gradient_nt", "number", "nT"), ("X_nT", "x_nt", "number", "nT"),
                                   ("Y_nT", "y_nt", "number", "nT"), ("Z_nT", "z_nt", "number", "nT"), LAT, LON,
                                   ("Altitude_m", "altitude_m", "number", "m"), SRC]),
    "gravity": ("GravityData", [("Gravity_mGal", "gravity_mgal", "number", "mGal"),
                                ("Raw_Reading", "raw_reading", "number", ""), ("Std_Dev", "standard_deviation", "number", ""),
                                LAT, LON, ("Elevation_m", "elevation_m", "number", "m"), SRC]),
    "imu": ("IMUData", [("Accel_X_ms2", "accel_x_ms2", "number", "m/s2"), ("Accel_Y_ms2", "accel_y_ms2", "number", "m/s2"),
                        ("Accel_Z_ms2", "accel_z_ms2", "number", "m/s2"),
                        ("Gyro_X_rad_s", "gyro_x_rad_s", "number", "rad/s"), ("Gyro_Y_rad_s", "gyro_y_rad_s", "number", "rad/s"),
                        ("Gyro_Z_rad_s", "gyro_z_rad_s", "number", "rad/s"),
                        ("Mag_X_nT", "mag_x_nt", "number", "nT"), ("Mag_Y_nT", "mag_y_nt", "number", "nT"),
                        ("Mag_Z_nT", "mag_z_nt", "number", "nT"), ("Temperature_C", "temperature_c", "number", "C")]),
    "gnss": ("GNSSPosition", [LAT, LON, ("Altitude_m", "altitude_m", "number", "m"), ("Fix_Type", "fix_type", "text", ""),
                              ("Satellites", "satellites", "int", ""), ("HDOP", "hdop", "number", "")]),
    "totalstation": ("GNSSPosition", [("Easting_m", "easting_m", "number", "m"), ("Northing_m", "northing_m", "number", "m"),
                                      ("Altitude_m", "altitude_m", "number", "m"), ("Fix_Type", "fix_type", "text", "")]),
    "environmental": ("EnvironmentalData", [("Temperature_C", "temperature_c", "number", "C"),
                                            ("Pressure_hPa", "pressure_hpa", "number", "hPa"),
                                            ("Humidity_pct", "humidity_pct", "number", "%"),
                                            ("Wind_Speed_ms", "wind_speed_ms", "number", "m/s"),
                                            ("Wind_Direction_deg", "wind_direction_deg", "number", "deg"),
                                            ("Rainfall_mm", "rainfall_mm", "number", "mm")]),
}

SERIAL = {"kind": "serial", "label": "Port"}
NONE = {"kind": "none", "label": ""}
# the suite's OpenADMS driver takes a host for TCP; the base panel only knows serial/camera/ble/usb/none, 'ble' is just
# "a text address, nothing to scan" there
HOST = {"kind": "ble", "label": "Host (TCP) host:port"}

# category -> [model dict]. driver = class name in the suite, args = constructor arguments, read = method that reads.
CATALOG = {
    "Seismic & Geophone": [
        {"model": "SM-24 Geophone + ADS1115", "kind": "geophone", "driver": "GeophoneADS1115Driver", "read": "read_trace",
         "conn": NONE},
        {"model": "SAC / MiniSEED files", "kind": "seismic", "driver": FILE_ONLY, "need": ["SacParser", "MiniSEEDParser"]},
    ],
    "GPR": [
        {"model": "GSSI DZT / Sensors & Software DT1 files", "kind": "gpr", "driver": FILE_ONLY,
         "need": ["GSSIDZTParser", "SensorsSoftwareDT1Parser"]},
    ],
    "ERT": [
        {"model": "ERT data files (.dat / .data)", "kind": "ert", "driver": FILE_ONLY, "need": ["ElectricalMethodsTab"]},
    ],
    "EM Induction": [
        {"model": "Geonics EM38 / EM31 / EM34", "kind": "em", "driver": "GeonicsEMDriver", "read": "read_measurement",
         "conn": SERIAL},
    ],
    "Magnetotellurics": [
        {"model": "EDI files", "kind": "mt", "driver": FILE_ONLY, "need": ["EDIParser"]},
    ],
    "Magnetics": [
        {"model": "MARTAS GEM GSM19 / GSM90", "kind": "magnetics", "driver": "MARTASMagnetometerDriver",
         "args": {"instrument_type": "gem"}, "read": "read_measurement", "conn": SERIAL},
        {"model": "MARTAS Geometrics G823A", "kind": "magnetics", "driver": "MARTASMagnetometerDriver",
         "args": {"instrument_type": "geometrics"}, "read": "read_measurement", "conn": SERIAL},
        {"model": "MARTAS LEMI variometer", "kind": "magnetics", "driver": "MARTASMagnetometerDriver",
         "args": {"instrument_type": "lemi"}, "read": "read_measurement", "conn": SERIAL},
        {"model": "Bartington Grad601 / Geometrics G-858 files", "kind": "magnetics", "driver": FILE_ONLY,
         "need": ["BartingtonGrad601Parser", "GeometricsG858Parser"]},
    ],
    "Gravity": [
        {"model": "Scintrex CG-5 / CG-6 files", "kind": "gravity", "driver": FILE_ONLY, "need": ["ScintrexCGParser"]},
    ],
    "IMU": [
        {"model": "BNO055 IMU", "kind": "imu", "driver": "IMUBNO055Driver", "read": "read_all", "conn": NONE},
    ],
    "GNSS & Total Station": [
        {"model": "GNSS receiver (NMEA)", "kind": "gnss", "driver": "GNSSDriver", "read": "get_position", "conn": SERIAL},
        {"model": "OpenADMS Total Station (serial)", "kind": "totalstation", "driver": "OpenADMSTotalStationDriver",
         "args": {"connection_type": "serial"}, "read": "read_position", "conn": SERIAL, "param": "port"},
        {"model": "OpenADMS Total Station (TCP)", "kind": "totalstation", "driver": "OpenADMSTotalStationDriver",
         "args": {"connection_type": "tcp"}, "read": "read_position", "conn": HOST, "param": "host"},
    ],
    "Environmental": [
        {"model": "Campbell CR datalogger", "kind": "environmental", "driver": "CampbellCRDriver", "read": "get_data",
         "conn": {"kind": "ble", "label": "Host/Table"}},
    ],
}

# where a file goes after it is read: the model whose fields show it
FILE_MODEL = {"seismic": ("Seismic & Geophone", "SAC / MiniSEED files"),
              "gpr": ("GPR", "GSSI DZT / Sensors & Software DT1 files"),
              "ert": ("ERT", "ERT data files (.dat / .data)"),
              "mt": ("Magnetotellurics", "EDI files"),
              "magnetics": ("Magnetics", "Bartington Grad601 / Geometrics G-858 files"),
              "gravity": ("Gravity", "Scintrex CG-5 / CG-6 files")}


def _num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def _txt(x):
    """Text for a box. Floats keep their digits (coordinates need 7 decimals; the base would cut them to 4 digits)."""
    if x is None:
        return None
    if isinstance(x, float):
        return format(x, ".10g")
    return str(x)


class Panel(SuitePanelBase):
    STEM = "geophysics_unified_suite"

    def __init__(self, *a, **k):
        self._pending = None            # (kind, [records]) from the last imported file, goes into the next Add Row
        super().__init__(*a, **k)

    # ------------------------------------------------------------ devices
    def _entries(self, category):
        """Models of a category that this suite file really has (driver class or parsers present)."""
        out = []
        for e in CATALOG.get(category, []):
            if e["driver"] is not None and not hasattr(self.suite, e["driver"]):
                continue
            if any(not hasattr(self.suite, n) for n in e.get("need", [])):
                continue
            out.append(e)
        return out

    def _entry(self, category, model):
        for e in CATALOG.get(category, []):
            if e["model"] == model:
                return e
        return {}

    def categories(self):
        return [c for c in CATALOG if self._entries(c)]

    def models(self, category):
        return [e["model"] for e in self._entries(category)]

    def _kind(self, category=None, model=None):
        return self._entry(category or self.category, model or self.model).get("kind")

    def connection(self, category, model):
        return dict(self._entry(category, model).get("conn") or NONE)

    def open_device(self, category, model, param):
        e = self._entry(category, model)
        if e.get("driver") is None:
            raise RuntimeError(f"{model} is read from files: use Choose file, then Load.")
        kw = dict(e.get("args") or {})
        if e.get("param") == "host":
            if not param:
                raise ValueError("Enter the host name or IP address of the total station.")
            kw["host"] = param
        elif e.get("param") == "port" or e["conn"]["kind"] == "serial" or e["driver"] == "CampbellCRDriver":
            kw["port"] = param or None           # None: the driver looks for the device itself
        driver = getattr(self.suite, e["driver"])(**kw)
        ok, msg = driver.connect()
        if not ok:
            raise RuntimeError(msg or f"Could not connect to {model}")
        return driver, msg

    def read_device(self, driver, category, model):
        e = self._entry(category, model)
        if e.get("read") == "read_trace":
            return driver.read_trace(duration_seconds=2.0)      # same 2 s trace as the suite's Read Trace button (line ~2150)
        return getattr(driver, e["read"])()

    def close_device(self, driver):
        if hasattr(driver, "disconnect"):
            driver.disconnect()
        else:                                    # the geophone and IMU drivers have no disconnect()
            driver.connected = False

    def _on_model(self):
        self._pending = None                     # an imported file belongs to the model it was read for
        super()._on_model()

    def _select(self, category, model):
        self.category_var.set(category)
        self._on_category()
        self.model_var.set(model)
        self._on_model()

    # ------------------------------------------------------------ fields
    def common_fields(self):
        return [Field("Station", group="Station"), Field("Instrument")]

    def device_fields(self, category, model):
        kind = self._kind(category, model)
        if kind not in KINDS:
            return []
        return [Field(col, unit=unit, type="number" if typ in ("number", "int") else "text", group=category)
                for col, attr, typ, unit in KINDS[kind][1]]

    def _record_values(self, kind, obj):
        """Field name -> value of a record of the suite (live reading or one record of a file)."""
        vals = {"Station": getattr(obj, "station", None), "Instrument": getattr(obj, "instrument", None)}
        for col, attr, typ, unit in KINDS[kind][1]:
            vals[col] = getattr(obj, attr, None)
        return {k: _txt(v) for k, v in vals.items() if v is not None and v != ""}

    def map_reading(self, category, model, data):
        kind = self._kind(category, model)
        vals = self._record_values(kind, data)
        g = lambda a: getattr(data, a, None)

        def f(v, fmt):
            return format(v, fmt) if isinstance(v, (int, float)) else "n/a"
        if kind == "em":
            live = f"{f(g('conductivity_ms_m'), '.2f')} mS/m"
        elif kind == "magnetics":
            live = f"{f(g('total_field_nt'), '.1f')} nT"
        elif kind == "imu":
            live = f"a=({f(g('accel_x_ms2'), '.1f')}, {f(g('accel_y_ms2'), '.1f')}, {f(g('accel_z_ms2'), '.1f')}) m/s2"
        elif kind == "gnss":
            live = f"{f(g('latitude'), '.5f')}, {f(g('longitude'), '.5f')} [{g('fix_type')}]"
        elif kind == "totalstation":
            live = f"E {f(g('easting_m'), '.3f')}, N {f(g('northing_m'), '.3f')} m"
        elif kind == "environmental":
            live = f"{f(g('temperature_c'), '.1f')} C, {f(g('pressure_hpa'), '.1f')} hPa"
        elif kind == "geophone":
            arr = g("data")
            peak = f" peak {max(abs(float(x)) for x in arr):.4g} V" if arr is not None and len(arr) else ""
            live = f"{g('npts')} samples @ {g('sampling_rate')} Hz{peak}"
        else:
            live = str(data)[:40]
        return vals, live

    # ------------------------------------------------------------ file import
    def import_formats(self):
        # the file types of the suite's own unified import (_import_files, line ~3590)
        return [("Seismic SAC/SACD", "*.sac *.SACD*"), ("MiniSEED", "*.mseed *.miniseed"), ("GPR DZT", "*.dzt"),
                ("GPR DT1", "*.dt1"), ("ERT data", "*.dat *.data *.Data"), ("MT EDI", "*.edi"),
                ("Grad601 XYZ / G-858 .stn", "*.xyz *.stn *.dat *.csv"), ("Scintrex CG-5 / CG-6", "*.txt *.dat")]

    def _parse(self, path):
        """-> (kind, [records], source) with the suite's own parsers."""
        s = self.suite
        name = os.path.basename(path).lower()
        ext = Path(path).suffix.lower()
        if ".sac" in name:                                       # SAC / SACD (pure-Python parser, no pysacio needed)
            return "seismic", s.SacParser.parse(path), "SAC"
        if ext in (".mseed", ".miniseed"):
            if not getattr(s, "HAS_CYMSEED3", False):
                raise RuntimeError("MiniSEED needs the cymseed3 package, which is not installed.")
            return "seismic", s.MiniSEEDParser.parse(path), "MiniSEED"
        if ext == ".dzt":
            g = s.GSSIDZTParser.parse(path)
            return "gpr", [g] if g else [], "GSSI DZT"
        if ext == ".dt1":
            g = s.SensorsSoftwareDT1Parser.parse(path)
            return "gpr", [g] if g else [], "Sensors & Software DT1 (needs the .hd file beside it)"
        found = s.detect_survey_export(path)     # .dat / .txt / .csv are shared, so look inside
        if found:
            kind, parser = found
            return kind, parser.parse(path), parser.__name__.replace("Parser", "")
        if ext in (".csv", ".txt", ".xyz", ".stn"):
            raise ValueError("Not a Grad601 XYZ export, a G-858 .stn file or a Scintrex CG-5 / CG-6 export.")
        if ext in (".dat", ".data"):
            # the ERTLab reader uses no state of the tab (suite line ~2331); the same call the suite's own import makes
            a, b, m, n, rhoa, err = s.ElectricalMethodsTab._parse_ertlab_file(None, path)
            ert = s.ERTData(timestamp=datetime.now(), station=Path(path).stem, instrument="ERT", apparent_rho=rhoa,
                            n_measurements=len(rhoa), file_source=path)
            ert.raw_a, ert.raw_b, ert.raw_m, ert.raw_n, ert.raw_rhoa, ert.raw_err = a, b, m, n, rhoa, err
            return "ert", [ert] if len(rhoa) else [], "ERTLab"
        if ext == ".edi":
            mt = s.EDIParser.parse(path)
            return "mt", [mt] if mt else [], "EDI"
        raise ValueError(f"The extension {ext or '(none)'} is not supported here. Use Open Full Suite.")

    def import_file(self, path):
        kind, records, source = self._parse(path)
        if not records:
            raise ValueError(f"No {source} data could be read from {os.path.basename(path)}.")
        self._select(*FILE_MODEL[kind])
        self._pending = (kind, records)
        vals = self._record_values(kind, records[0])
        if not self.sample_id_var.get().strip():
            self.sample_id_var.set(f"{vals.get('Station') or Path(path).stem}")
        more = f" ({len(records)} records, Add Row sends all of them)" if len(records) > 1 else ""
        return vals, f"Loaded {os.path.basename(path)} [{source}]{more}"

    # ------------------------------------------------------------ the row
    def clear_values(self):
        self._pending = None
        super().clear_values()

    def _suite_row(self, kind, obj):
        """One record exactly as the suite's send_to_table writes it (line ~3847)."""
        row = obj.to_dict()
        if kind in ("ert", "mt", "magnetics", "gravity") and getattr(obj, "file_source", ""):
            row["File_Source"] = obj.file_source
        if kind == "ert" and getattr(obj, "raw_a", None) is not None:
            for k in ("a", "b", "m", "n", "rhoa", "err"):
                row[f"ert_raw_{k}"] = getattr(obj, f"raw_{k}").tolist()
        return self._plain(row)

    @staticmethod
    def _plain(row):
        return {k: (x if isinstance(x, list) else "" if x is None else x if isinstance(x, str) else str(x))
                for k, x in row.items()}

    def build_row(self, values):
        s = self.suite
        kind = self._kind()
        pend = self._pending
        if pend and pend[0] == kind and len(pend[1]) > 1:
            # a file with many records (magnetics, gravity, seismic): all of them, as the suite sends them
            rows = [self._suite_row(kind, o) for o in pend[1]]
            self._pending = None
            if self.app is not None and len(rows) > 1:
                self.app.data_hub.add_samples(rows[:-1])
            return rows[-1]
        v = dict(values)
        cls = getattr(s, KINDS[kind][0])
        kw = {}
        for col, attr, typ, unit in KINDS[kind][1]:
            if v.get(col) in (None, ""):
                continue
            if typ == "text":
                kw[attr] = str(v[col])
            else:
                x = _num(v[col])
                if x is not None:
                    kw[attr] = int(x) if typ == "int" else x
        if kind in ("seismic", "geophone"):
            kw.setdefault("channel", "")
        obj = cls(timestamp=datetime.now(), station=str(v.get("Station", "")),
                  instrument=str(v.get("Instrument") or self.model or ""), **kw)
        row = obj.to_dict()
        if kind in ("ert", "mt", "magnetics", "gravity") and kw.get("file_source"):
            row["File_Source"] = kw["file_source"]
        if pend and pend[0] == kind and len(pend[1]) == 1 and kind == "ert":
            src = pend[1][0]
            for k in ("a", "b", "m", "n", "rhoa", "err"):
                if getattr(src, f"raw_{k}", None) is not None:
                    row[f"ert_raw_{k}"] = getattr(src, f"raw_{k}").tolist()
        self._pending = None
        row["Sample_ID"] = v.get("Sample_ID") or row["Sample_ID"]       # the ID typed in the panel replaces the generated one
        if v.get("Notes"):
            row["Notes"] = v["Notes"]
        return self._plain(row)
