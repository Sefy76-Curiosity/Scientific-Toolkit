"""
Left panel of the Clinical & Molecular Diagnostics hardware suite (plugins/hardware/clinical_molecular_diagnostics_suite.py).

Uses the suite's own driver classes, result dataclasses (to_dict) and file parsers, so a row made here has the columns
of the matching record in the full suite's "Send to table" (BloodGasResult / ClinicalChemistryResult /
PulseOximetryReading / UrinalysisStrip / SpectrumReading .to_dict()).

  Blood Gas          Radiometer Blood Gas Analyzer (serial)             live control removed: Connect refuses (fields for manual entry)
  Clinical Chemistry HemoCue (serial), Contour Next (USB), FreeStyle Libre (USB HID)   Read -> Test, Result, Flag
  Pulse Oximetry     Contec CMS50E, ChoiceMMed (serial)                 Read / Stream -> SpO2, HR
  Urinalysis         Clinitek Status, Dirui H500 (serial)               Read -> the strip parameters
  Spectrometers      Ocean USB2000+, Ocean STS (USBTMC)                 Read -> Peak (the spectrum itself stays in the full suite)
  File import        PCR/qPCR, digital PCR, ELISA and clinical-chemistry files, with the suite's own parsers; every record
                     of the file becomes one row when Add Row is pressed

Not driven from here (logic only inside the suite window): the Blood Gas "Start" command, flow cytometry (.fcs, nothing
in the suite writes a row for it), plots and the Sample Processors category. Use Open Full Suite for those.
"""
import dataclasses
import queue
import re
import threading
from datetime import datetime
from pathlib import Path

from ui.left_panel_hw import Field, SuitePanelBase

# (category) -> list of devices. 'cls' is the driver class name in the suite module, 'read' the method that reads once,
# 'kind' says which result type it gives, 'instrument' is what the suite writes into the Instrument column.
DEVICES = {
    "Blood Gas": [
        {"model": "Radiometer Blood Gas Analyzer", "cls": "RadiometerBloodGasDriver", "conn": "serial",
         "read": "read_result", "kind": "bloodgas", "instrument": "Radiometer Blood Gas Analyzer"},
    ],
    "Clinical Chemistry": [
        {"model": "HemoCue", "cls": "HemoCueDriver", "conn": "serial", "read": "read_hb", "kind": "chem",
         "instrument": "HemoCue"},
        {"model": "HemoCue HbA1c 501", "cls": "HemoCueHbA1cDriver", "conn": "serial", "read": "read_all",
         "kind": "hba1c", "instrument": "HemoCue HbA1c 501"},
        {"model": "Contour Next", "cls": "ContourNextGlucometer", "conn": "none", "read": "read_glucose",
         "kind": "chem", "instrument": "Contour Next"},
        {"model": "FreeStyle Libre", "cls": "FreestyleLibreReader", "conn": "none", "read": "read_sensor",
         "kind": "chem", "instrument": "FreeStyle Libre"},
    ],
    "Pulse Oximetry": [
        {"model": "Contec CMS50E", "cls": "ContecOximeter", "conn": "serial", "read": "read", "kind": "pulse",
         "instrument": "Contec CMS50E", "stream": True},
        {"model": "ChoiceMMed", "cls": "ChoiceMMedOximeter", "conn": "serial", "read": "read", "kind": "pulse",
         "instrument": "ChoiceMMed", "stream": True},
    ],
    "Urinalysis": [
        {"model": "Clinitek Status", "cls": "ClinitekAnalyzer", "conn": "serial", "read": "read_strip",
         "kind": "urine", "instrument": "Clinitek Status"},
        {"model": "Dirui H500", "cls": "DiruiUrinalyzer", "conn": "serial", "read": "read_strip", "kind": "urine",
         "instrument": "Dirui H500"},
    ],
    "Spectrometers": [
        {"model": "Ocean USB2000+", "cls": "OceanSpectrometer", "conn": "none", "read": "get_spectrum",
         "kind": "spectrum", "instrument": "Ocean USB2000+"},
        {"model": "Ocean STS", "cls": "STSSpectrometer", "conn": "none", "read": "get_spectrum", "kind": "spectrum",
         "instrument": "Ocean STS"},
    ],
}

# labels / units of the BloodGasResult columns (the column names are the dataclass attribute names)
BLOOD_GAS_LABELS = {
    "ph": ("pH", ""), "pco2_mmHg": ("pCO2", "mmHg"), "po2_mmHg": ("pO2", "mmHg"), "hco3_mmol_L": ("HCO3", "mmol/L"),
    "be_mmol_L": ("Base excess", "mmol/L"), "so2_pct": ("sO2", "%"), "lactate_mmol_L": ("Lactate", "mmol/L"),
    "glucose_mg_dL": ("Glucose", "mg/dL"), "sodium_mmol_L": ("Sodium", "mmol/L"),
    "potassium_mmol_L": ("Potassium", "mmol/L"), "calcium_mmol_L": ("Calcium", "mmol/L"),
    "hematocrit_pct": ("Hematocrit", "%"), "hemoglobin_g_dL": ("Hemoglobin", "g/dL"),
}
INTEGRATION = "Integration_ms"        # spectrometer setting; not a column, it is removed from the row
_NUM = re.compile(r"^\s*([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)\s*(.*)$")


class _OximeterStream:
    """The suite's oximeters stream into a queue (start_streaming() takes no callback). This gives the panel's
    Stream button what it expects: start_streaming(callback) sends every reading to the callback as a dict."""

    def __init__(self, inner):
        self.inner = inner
        self._run = False
        self._thread = None

    def connect(self, *a, **k):
        return self.inner.connect()

    def disconnect(self):
        self._run = False
        self.inner.disconnect()

    def read(self):
        """The latest reading; when not streaming, stream for up to 3 s to get one (as the suite's Start does)."""
        latest = self.inner.get_latest()
        if latest is None and not self._run:
            self.inner.start_streaming()
            try:
                latest = self.inner.data_queue.get(timeout=3)
            except queue.Empty:
                latest = None
            finally:
                self.inner.stop_streaming()
        return {"reading": latest} if latest is not None else None

    def start_streaming(self, callback):
        self._run = True
        self.inner.start_streaming()

        def pump():
            while self._run:
                try:
                    r = self.inner.data_queue.get(timeout=0.3)
                except queue.Empty:
                    continue
                callback({"reading": r})
        self._thread = threading.Thread(target=pump, daemon=True)
        self._thread.start()

    def stop_streaming(self):
        self._run = False
        self.inner.stop_streaming()


class Panel(SuitePanelBase):
    STEM = "clinical_molecular_diagnostics_suite"

    def __init__(self, *a, **k):
        self._pending = []            # rows from an imported file, added with the next Add Row
        self._spectrum = None         # the last SpectrumReading
        self._urine_extra = {}        # strip parameters that have no box of their own
        self._ref = None              # (Result text, low, high) of the last clinical-chemistry reading
        super().__init__(*a, **k)

    # ------------------------------------------------------------ devices
    def _dev(self, category=None, model=None):
        category = category or self.category
        model = model or self.model
        for d in DEVICES.get(category, []):
            if d["model"] == model:
                return d
        return {}

    def categories(self):
        return list(DEVICES.keys())

    def models(self, category):
        return [d["model"] for d in DEVICES.get(category, [])]

    def connection(self, category, model):
        d = self._dev(category, model)
        if d.get("conn") == "serial":
            return {"kind": "serial", "label": "Port (blank = auto-detect)"}
        return {"kind": "none", "label": ""}

    def _on_model(self):
        super()._on_model()
        d = self._dev()
        if d:                                           # the Instrument box follows the device
            self._var("Instrument").set(d["instrument"])

    def open_device(self, category, model, param):
        d = self._dev(category, model)
        cls = getattr(self.suite, d.get("cls", ""), None)
        if cls is None:
            raise RuntimeError(f"The suite has no driver class for {model}")
        driver = cls(port=param or None) if d["conn"] == "serial" else cls()
        ok, msg = driver.connect()
        if not ok:
            raise RuntimeError(msg)           # e.g. "pyserial not installed", "glucometerutils not installed"
        if d.get("stream"):
            driver = _OximeterStream(driver)
        return driver, msg

    def read_device(self, driver, category, model):
        d = self._dev(category, model)
        self._pending = []                                  # a live reading replaces an imported file
        if d["kind"] == "spectrum":
            try:
                ms = int(float(self.values[INTEGRATION].get())) if self.values.get(INTEGRATION) else 100
            except ValueError:
                ms = 100
            r = driver.get_spectrum(ms)
            return {"spectrum": r} if r is not None else None
        out = getattr(driver, d["read"])()
        if d["kind"] == "pulse":
            return out
        if out is None or out == []:
            return None
        return {"result": out}

    # ------------------------------------------------------------ fields
    def common_fields(self):
        return [Field("Instrument", group="Identification")]

    def device_fields(self, category, model):
        s = self.suite
        kind = self._dev(category, model).get("kind")
        if kind == "bloodgas":
            names = [f.name for f in dataclasses.fields(s.BloodGasResult)
                     if f.name not in ("timestamp", "sample_id", "instrument", "flags")]
            return [Field(n, *BLOOD_GAS_LABELS.get(n, (n, "")), type="number", group="Blood gas" if i == 0 else "")
                    for i, n in enumerate(names)]
        if kind == "hba1c":
            return [Field("Test", group="Result"), Field("Result", "Latest result")]
        if kind == "chem":
            return [Field("Test", group="Result"),
                    Field("Result", "Result (value and unit)"),
                    Field("Flag", type="choice", choices=["LOW", "NORMAL", "HIGH"])]
        if kind == "pulse":
            return [Field("SpO2", "SpO2", "%", "number", group="Pulse oximetry"),
                    Field("HR", "Heart rate", "bpm", "number")]
        if kind == "urine":
            cls = getattr(s, self._dev(category, model)["cls"])
            seen = []
            for v in cls.PARAMETER_MAP.values():
                if v not in seen:
                    seen.append(v)
            return [Field(v, group="Strip parameters" if i == 0 else "") for i, v in enumerate(seen)]
        if kind == "spectrum":
            return [Field("Peak", group="Spectrum"),
                    Field(INTEGRATION, "Integration time", "ms", "number")]
        return []

    def map_reading(self, category, model, data):
        kind = self._dev(category, model).get("kind")
        if kind == "bloodgas":
            r = data["result"]
            vals = {f.name: getattr(r, f.name) for f in self._dev_fields if getattr(r, f.name, None) is not None}
            vals["Instrument"] = r.instrument
            bits = [f"{lab} {getattr(r, n):.2f}" for n, (lab, _) in BLOOD_GAS_LABELS.items()
                    if getattr(r, n, None) is not None][:3]
            return vals, "  ".join(bits) or "no values"
        if kind == "hba1c":
            rows = []
            for r in data["result"]:
                rows.append({"Sample_ID": r["patient"] or f"HbA1c_{r['number']}",
                             "Instrument": "HemoCue HbA1c 501", "Test": "HbA1c",
                             "HbA1c_percent": r["percent"], "HbA1c_mmol_mol": r["mmol_mol"],
                             "Measured": f"{r['date']} {r['time']}".strip(), "Operator": r["operator"]})
            self._pending = rows                        # Add Row puts every downloaded record into the table
            self.sample_id_var.set(rows[0]["Sample_ID"])
            last = rows[-1]
            text = f"{last['HbA1c_percent']} % / {last['HbA1c_mmol_mol']} mmol/mol"
            return ({"Test": "HbA1c", "Result": text, "Instrument": "HemoCue HbA1c 501"},
                    f"{len(rows)} record(s) downloaded; Add Row adds all")
        if kind == "chem":
            r = data["result"]
            if isinstance(r, list):                                 # FreeStyle Libre: newest of the sensor readings
                n = len(r)
                r = max(r, key=lambda x: x.timestamp)
            else:
                n = 1
            r.check_flags()
            text = f"{r.result_value} {r.unit}"
            self._ref = (text, r.reference_range_low, r.reference_range_high)
            vals = {"Test": r.test_name, "Result": text, "Flag": r.flag, "Instrument": r.instrument}
            return vals, f"{text} [{r.flag}]" + (f" ({n} readings)" if n > 1 else "")
        if kind == "pulse":
            r = data["reading"]
            return ({"SpO2": r.spo2, "HR": r.heart_rate, "Instrument": r.instrument},
                    f"SpO₂ {r.spo2}%  HR {r.heart_rate} bpm")
        if kind == "urine":
            strip = data["result"]
            known = {f.name for f in self._dev_fields}
            self._urine_extra = {k: v for k, v in strip.parameters.items() if k not in known}
            vals = {k: v for k, v in strip.parameters.items() if k in known}
            vals["Instrument"] = strip.instrument
            return vals, f"{len(strip.parameters)} parameters"
        if kind == "spectrum":
            r = data["spectrum"]
            self._spectrum = r
            peak = r.to_dict()["Peak"]
            return {"Peak": peak, "Instrument": r.instrument}, f"Peak {peak} ({len(r.intensities)} points)"
        return {}, str(data)[:40]

    # ------------------------------------------------------------ the file import (the suite's own parsers)
    def import_formats(self):
        return [("PCR / qPCR / digital PCR / ELISA / chemistry", "*.csv *.xlsx *.txt *.xml *.h5")]

    def import_file(self, path):
        """Same order as _import_file in the suite (clinical_molecular_diagnostics_suite.py, ~line 2610): PCR parsers,
        then digital PCR, ELISA and clinical chemistry; the first parser that recognises the file and gives data wins."""
        s = self.suite
        chain = [("PCR", ["BioRadCFXParser", "ThermoQuantStudioParser", "RocheLightCyclerParser",
                          "QiagenRotorGeneParser", "AgilentAriaMxParser"]),
                 ("dPCR", ["BioRadQX200Parser", "StillaNaicaParser", "FluidigmBiomarkParser"]),
                 ("ELISA", ["DynexELISAParser", "AwarenessELISAParser"]),
                 ("Clinical chemistry", ["MindrayChemistryParser", "SiemensDimensionParser", "CepheidGeneXpertParser"])]
        for label, names in chain:
            for n in names:
                parser = getattr(s, n)
                if not parser.can_parse(path):
                    continue
                recs = parser.parse(path)
                if recs is None:
                    continue
                recs = recs if isinstance(recs, list) else [recs]
                if not recs:
                    continue
                rows = [r.to_dict() for r in recs]
                self._pending = [{k: ("" if v is None else str(v)) for k, v in row.items()} for row in rows]
                self.sample_id_var.set(self._pending[0].get("Sample_ID", ""))
                cols = ", ".join(k for k in self._pending[0] if k not in ("Timestamp", "Sample_ID"))
                self.hint_var.set(f"File rows: {cols}"[:140])
                return {}, (f"{len(rows)} {label} record(s) from {Path(path).name} [{n.replace('Parser', '')}]. "
                            f"Add Row puts all of them into the table.")
        raise ValueError("No parser of the suite recognised this file (.fcs and other formats: use Open Full Suite).")

    # ------------------------------------------------------------ the row
    def clear_values(self):
        self._pending = []
        self._urine_extra = {}
        super().clear_values()

    def commit(self):
        rest = list(self._pending[1:])
        ok = super().commit()                      # builds the first row via build_row, then clears
        if ok and rest:
            self.app.data_hub.add_samples(rest)
        return ok

    def build_row(self, values):
        """Same columns as the suite's own to_dict() of the matching record."""
        s = self.suite
        v = dict(values)
        sid = v.get("Sample_ID", "")
        notes = v.pop("Notes", "")
        d = self._dev()
        now = datetime.now()

        def num(key):
            try:
                return float(v[key])
            except (KeyError, TypeError, ValueError):
                return None

        if self._pending:                                          # an imported file: its records are the rows
            row = dict(self._pending[0])
            row["Sample_ID"] = sid or row.get("Sample_ID", "")
        else:
            kind = d.get("kind")
            inst = str(v.get("Instrument") or d.get("instrument", ""))
            if kind == "bloodgas":
                nums = {f.name: num(f.name) for f in self._dev_fields if num(f.name) is not None}
                row = s.BloodGasResult(timestamp=now, sample_id=sid, instrument=inst, **nums).to_dict()
            elif kind == "chem":
                text = str(v.get("Result", ""))
                m = _NUM.match(text)
                if m:
                    ref = self._ref if self._ref and self._ref[0] == text else (text, None, None)
                    rec = s.ClinicalChemistryResult(timestamp=now, sample_id=sid, instrument=inst,
                                                    test_name=str(v.get("Test", "")), result_value=float(m.group(1)),
                                                    unit=m.group(2).strip(), reference_range_low=ref[1],
                                                    reference_range_high=ref[2])
                    row = rec.to_dict()
                    if ref[1] is None and ref[2] is None:         # check_flags() says NORMAL without a range: not honest
                        row["Flag"] = str(v.get("Flag", ""))
                else:
                    row = {"Timestamp": now.isoformat(), "Sample_ID": sid, "Instrument": inst,
                           "Test": str(v.get("Test", "")), "Result": text, "Flag": str(v.get("Flag", ""))}
            elif kind == "pulse":
                spo2, hr = num("SpO2"), num("HR")
                row = s.PulseOximetryReading(timestamp=now, spo2=int(spo2) if spo2 is not None else "",
                                             heart_rate=int(hr) if hr is not None else "", instrument=inst).to_dict()
                row["Sample_ID"] = sid
            elif kind == "urine":
                params = {f.name: str(v[f.name]) for f in self._dev_fields if f.name in v and str(v[f.name]) != ""}
                params.update({k: str(x) for k, x in self._urine_extra.items()})
                row = s.UrinalysisStrip(timestamp=now, sample_id=sid, instrument=inst, parameters=params).to_dict()
            elif kind == "spectrum":
                if self._spectrum is not None:
                    self._spectrum.sample_id = sid
                    self._spectrum.instrument = inst
                    row = self._spectrum.to_dict()
                else:
                    row = {"Timestamp": now.isoformat(), "Sample_ID": sid, "Instrument": inst,
                           "Peak": str(v.get("Peak", ""))}
            else:
                row = {"Timestamp": now.isoformat(), "Sample_ID": sid, "Instrument": inst}
            self._spectrum = None
            self._urine_extra = {}
        if notes:
            row["Notes"] = notes
        return {k: ("" if x is None else x if isinstance(x, str) else str(x)) for k, x in row.items()}
