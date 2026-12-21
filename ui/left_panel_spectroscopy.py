"""
Left panel of the Spectroscopy hardware suite (plugins/hardware/spectroscopy_unified_suite.py).

The suite has no device table: its instrument list is built inside the window (all_techniques, line ~2790) and the
driver choice is an if/elif chain in _connect_instrument (line ~3076). DEVICES below is a copy of those two, nothing else.

What can really be driven (read the driver code before trusting a spectrum):
  PerkinElmer FTIR (serial)      acquire_spectrum() talks to the instrument, only when a COM port is given/found
  B&W Tek Raman (serial)         same
  Ocean Insight Raman / UV-Vis   seabreeze, only when seabreeze finds a spectrometer
Every other driver (Thermo, Bruker, Agilent, Horiba, Metrohm, Avantes, Thorlabs, Viavi, TI DLP) has an acquire_spectrum()
that returns a SYNTHETIC spectrum (or None) whatever the connection says, and a driver in its "Demo Mode" (no port / no
device found) does the same. The panel refuses those: no simulated spectrum is ever put into the data table from here.

  reading     -> a Spectrum of the suite; peaks are found and compounds identified with the suite's own methods
                 (as Find Peaks + Identify Compounds do), and the columns of 'Send to table' fill the boxes
  file import -> CSV / ASCII (UniversalFileParser). The suite's SPA parser is a placeholder that makes random noise and
                 WDF / JDX / DX / OPJ / DPT / NGS have no parser method, so those are left to Open Full Suite.
"""
import json
from pathlib import Path

from ui.left_panel_hw import Field, SuitePanelBase

# category -> [(model, driver class name in the suite, connection kind, connection label)]
# copy of all_techniques (spectroscopy_unified_suite.py ~2790) and the chain in _connect_instrument (~3076-3150)
DEVICES = {
    "FTIR": [
        ("Thermo Nicolet", "ThermoFTIRDriver", "network", "Instrument IP address"),
        ("PerkinElmer", "PerkinElmerFTIRDriver", "serial", "Port"),
        ("Bruker", "BrukerFTIRDriver", "network", "Instrument IP address"),
        ("Agilent Handheld", "AgilentFTIRDriver", "serial", "Port"),
    ],
    "Raman": [
        ("B&W Tek", "BWTekRamanDriver", "serial", "Port"),
        ("Ocean Insight", "OceanRamanDriver", "usb", "Spectrometer index (0 = first)"),
        ("Horiba", "HoribaRamanDriver", "visa", "VISA resource"),
        ("Metrohm Mira", "MetrohmMiraDriver", "ble", "Bluetooth address"),
    ],
    "UV-Vis / UV-Vis-NIR": [
        ("Ocean Insight", "OceanUVVisDriver", "usb", "Spectrometer index (0 = first)"),
        ("Avantes", "AvantesDriver", "serial", "Port"),
        ("Thorlabs", "ThorlabsCCSDriver", "visa", "VISA resource"),
    ],
    "NIR": [
        ("Viavi MicroNIR", "ViaviMicroNIRDriver", "network", "Instrument IP address"),
        ("TI DLP", "TIDLPNIRDriver", "none", ""),
    ],
}

# drivers whose acquire_spectrum() never reads an instrument: class name -> line of acquire_spectrum in the suite
NO_ACQUISITION = {
    "ThermoFTIRDriver": 532, "BrukerFTIRDriver": 739, "AgilentFTIRDriver": 813, "HoribaRamanDriver": 1139,
    "MetrohmMiraDriver": 1218, "AvantesDriver": 1375, "ThorlabsCCSDriver": 1443, "ViaviMicroNIRDriver": 1511,
    "TIDLPNIRDriver": 1558,
}
# drivers that read an instrument only when this attribute is set (otherwise they are in Demo Mode)
NEEDS_ATTR = {"PerkinElmerFTIRDriver": "serial", "BWTekRamanDriver": "serial", "OceanRamanDriver": "device",
              "OceanUVVisDriver": "device"}

# identification / result columns, as written by send_to_table (suite lines ~3548-3640)
RESULT_COLS = ("Peaks", "Peak_Positions", "Compound", "Group", "Formula", "Confidence", "Peaks_Hit")
CSV_EXT = (".csv", ".txt", ".asc", ".dat")


class Panel(SuitePanelBase):
    STEM = "spectroscopy_unified_suite"

    def __init__(self, *a, **k):
        self._spec = None                      # the Spectrum of the last reading / imported file, goes into the next row
        super().__init__(*a, **k)

    # ------------------------------------------------------------ devices
    def categories(self):
        return list(DEVICES.keys())

    def models(self, category):
        return [m[0] for m in DEVICES.get(category, [])]

    def _device(self, category, model):
        for m in DEVICES.get(category, []):
            if m[0] == model:
                return m
        return None

    def connection(self, category, model):
        d = self._device(category, model)
        return {"kind": d[2], "label": d[3]} if d else {"kind": "none", "label": ""}

    def scan_ports(self, kind):
        try:
            if kind == "serial":
                return super().scan_ports("serial")
            if kind == "usb":                                   # seabreeze spectrometers, by index
                import seabreeze.spectrometers as sb
                return [str(i) for i, _ in enumerate(sb.list_devices())]
            if kind == "visa":
                import pyvisa
                return list(pyvisa.ResourceManager().list_resources())
        except Exception:
            return []
        return []

    def _on_model(self):
        super()._on_model()
        d = self._device(self.category, self.model) if self.category else None
        if d and d[1] in NO_ACQUISITION:
            self._set_status("No live acquisition in the suite for this model (see Connect)", None)

    @staticmethod
    def _simulated(driver):
        """True when the driver is in Demo Mode: its acquire_spectrum() would make up the spectrum."""
        attr = NEEDS_ATTR.get(type(driver).__name__)
        return bool(attr) and getattr(driver, attr, None) is None

    def open_device(self, category, model, param):
        d = self._device(category, model)
        if d is None:
            raise RuntimeError(f"Unknown device {model}")
        cls_name, kind = d[1], d[2]
        if cls_name in NO_ACQUISITION:
            raise RuntimeError(
                f"The suite's {cls_name} has no code that reads the instrument: its acquire_spectrum() returns a "
                f"simulated spectrum (spectroscopy_unified_suite.py line {NO_ACQUISITION[cls_name]}). Nothing was "
                "connected, so no simulated data can reach the table. Import a spectrum file, or use Open Full Suite.")
        cls = getattr(self.suite, cls_name, None)
        if cls is None:
            raise RuntimeError(f"{cls_name} is missing from the suite")
        param = (param or "").strip()
        if kind == "serial":
            driver = cls(port=param or None)
        elif kind == "usb":
            try:
                driver = cls(device_index=int(param or 0))
            except ValueError:
                raise RuntimeError("The spectrometer index must be a whole number (0 = first).")
        else:
            driver = cls()
        ok, msg = driver.connect()
        if not ok:
            raise RuntimeError(msg)
        if self._simulated(driver):
            try:
                driver.disconnect()
            except Exception:
                pass
            raise RuntimeError(
                f"No instrument was found ({msg}). The suite would continue in Demo Mode with a simulated spectrum; "
                "that is not used here. Give the port / index of a connected instrument.")
        return driver, msg

    def read_device(self, driver, category, model):
        return driver.acquire_spectrum()          # a Spectrum, or None (PerkinElmer / B&W Tek swallow errors -> None)

    # ------------------------------------------------------------ fields
    def common_fields(self):
        s = self.suite
        techniques = [t.value for t in s.InstrumentType]
        return [Field("Technique", type="choice", choices=techniques, group="Instrument"),
                Field("Instrument"), Field("Manufacturer"), Field("Model"), Field("Source", "Source file")]

    def device_fields(self, category, model):
        f = []
        if category == "FTIR":
            f.append(Field("Resolution_cm1", "Resolution", "cm-1", "number", group="Acquisition"))
        if model == "B&W Tek":
            f.append(Field("Integration_ms", "Integration time", "ms", "number", group="Acquisition"))
            f.append(Field("Laser_Power_mW", "Laser power", "mW", "number"))
        elif category in ("Raman", "UV-Vis / UV-Vis-NIR") and model == "Ocean Insight":
            f.append(Field("Integration_ms", "Integration time", "ms", "number", group="Acquisition"))
        f += [Field("Peaks", "Peaks found", type="number", group="Peaks and identification"),
              Field("Peak_Positions", "Peak positions"), Field("Compound"), Field("Group"), Field("Formula"),
              Field("Confidence"), Field("Peaks_Hit", "Peaks hit")]
        return f

    # ------------------------------------------------------------ spectrum -> columns
    def _analyse(self, spec):
        """Find Peaks + Identify Compounds as the suite does (find_peaks(); _identify_compounds() tolerances ~3480)."""
        s = self.suite
        if getattr(s, "HAS_SCIPY", False):
            spec.find_peaks(spec.technique)
        T = s.InstrumentType
        tol = {T.RAMAN: 5.0, T.FTIR: 10.0, T.UVVIS: 3.0, T.UVVIS_NIR: 3.0, T.NIR: 8.0}.get(spec.technique, 5.0)
        if spec.peaks:
            spec.identify_compounds(tolerance=tol)

    def _spectrum_row(self, spec):
        """The columns 'Send to table' of the suite writes for one spectrum (spectroscopy_unified_suite.py ~3560-3630)."""
        row = {"Sample_ID": spec.sample_id}
        if spec.technique:
            row["Technique"] = spec.technique.value
        if spec.instrument:
            row["Instrument"] = spec.instrument
        if spec.manufacturer:
            row["Manufacturer"] = spec.manufacturer
        if spec.model:
            row["Model"] = spec.model
        if spec.file_source:
            row["Source"] = Path(spec.file_source).name
        if spec.timestamp:
            row["Date"] = spec.timestamp.strftime("%Y-%m-%d %H:%M:%S")
        if spec.x_data is not None:
            row[spec.x_label.strip() if spec.x_label else "X_Data"] = json.dumps(spec.x_data.tolist())
        if spec.y_data is not None:
            row[spec.y_label.strip() if spec.y_label else "Y_Data"] = json.dumps(spec.y_data.tolist())
        if spec.peaks:
            row["Peaks"] = str(len(spec.peaks))
            row["Peak_Positions"] = ", ".join(f"{p:.1f}" for p in spec.peaks[:10])
        else:
            row["Peaks"] = "0"
        if spec.identifications:
            ids = spec.identifications[:5]
            row["Compound"] = ", ".join(i.get("name", "") for i in ids)
            row["Group"] = ", ".join(i.get("group", "") for i in ids)
            row["Formula"] = ", ".join(i.get("formula", "") for i in ids)
            row["Confidence"] = ", ".join(f"{i.get('confidence', 0):.0f}%" for i in ids)
            row["Peaks_Hit"] = ", ".join(f"{i.get('matches', 0)}/{i.get('total', 0)}" for i in ids)
        if spec.resolution_cm1:
            row["Resolution_cm1"] = spec.resolution_cm1
        if spec.integration_time_ms:
            row["Integration_ms"] = spec.integration_time_ms
        if spec.laser_power_mW:
            row["Laser_Power_mW"] = spec.laser_power_mW
        return row

    def _take_spectrum(self, spec):
        """Keep the spectrum for the next row; return (field values, live text)."""
        self._analyse(spec)
        self._spec = spec
        if not self.sample_id_var.get().strip():
            self.sample_id_var.set(spec.sample_id)
        row = self._spectrum_row(spec)
        vals = {k: v for k, v in row.items() if k in {f.name for f in self.all_fields()}}
        n = len(spec.x_data) if spec.x_data is not None else 0
        live = f"{n} points, {len(spec.peaks)} peaks"
        if spec.identifications:
            top = spec.identifications[0]
            live += f", {top.get('name', '')} {top.get('confidence', 0):.0f}%"
        return vals, live

    def map_reading(self, category, model, data):
        if not hasattr(data, "x_data"):
            return {}, str(data)[:40]
        return self._take_spectrum(data)

    # ------------------------------------------------------------ file import
    def import_formats(self):
        return [("CSV / ASCII spectrum", "*.csv *.txt *.asc *.dat")]

    def import_file(self, path):
        ext = Path(path).suffix.lower()
        if ext not in CSV_EXT:
            raise ValueError(f"{ext or 'This file'} is not read here: the suite's parser for it is a placeholder or "
                             "missing. Only CSV / ASCII files are imported. Use Open Full Suite for other formats.")
        res = self.suite.SpectroscopyParserFactory.parse_file(str(path))
        if res is None:
            raise ValueError("No spectrum could be read from the file (needs two numeric columns, x then y).")
        specs = res if isinstance(res, list) else [res]
        vals, live = self._take_spectrum(specs[0])
        extra = f" The file has {len(specs)} spectra; the first ({specs[0].sample_id}) is used, the rest only in the full suite." \
            if len(specs) > 1 else ""
        self.live_var.set(live)
        return vals, f"Loaded {Path(path).name}: {live}.{extra}"

    # ------------------------------------------------------------ the row
    def build_row(self, values):
        """Same columns as 'Send to table' of the suite for one spectrum; what was typed in the boxes wins."""
        v = dict(values)
        spec = self._spec
        row = self._spectrum_row(spec) if spec is not None else {}
        if spec is not None and v.get("Sample_ID"):
            row["Sample_ID"] = v["Sample_ID"]
        for k, x in v.items():
            if x is None or x == "":
                continue
            if k == "Notes" and spec is None and not x:
                continue
            row[k] = x
        row.setdefault("Notes", "")
        row.setdefault("Sample_ID", v.get("Sample_ID", ""))
        return {k: ("" if x is None else x if isinstance(x, str) else str(x)) for k, x in row.items()}

    def clear_values(self):
        super().clear_values()
        self._spec = None
