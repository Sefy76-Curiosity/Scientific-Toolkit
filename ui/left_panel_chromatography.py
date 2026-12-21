"""
Left panel of the Chromatography & Analytical hardware suite (plugins/hardware/chromatography_analytical_unified_suite.py).

The suite has no device table; its live drivers are three module-level classes, and those are what the panel offers:

  Titrators            Metrohm Titrino/Titrando (serial)  Read = read_curve() + get_result()
                       Mettler Toledo T70/T90 (serial)    Read = one MEAS? point via read_continuous()
  Benchtop NMR         Magritek Spinsolve (IP address, needs the Magritek SDK)   Read = 1H or 13C experiment
  File import only     no instrument; chromatograms (CDF, CSV/TXT and the vendor ASCII exports), mzML/mzXML, FCS,
                       plate readers, CE exports - the same parser chain as "Import File" in the full suite

A row is made with the suite's own to_dict() of the object that was read or imported (TitrationCurve, MassSpectrum,
Chromatogram, PlateReaderData, FlowCytometryData), so it has the columns "Send to table" in the full suite makes.

Not here (left to Open Full Suite): Waters Empower (needs a password and a project, the suite keeps those in its
window), plotting, baseline correction, MoNA library search, MS/MS tools, batch folder import.
Read on the NMR and the titrators blocks the window until the instrument answers (the drivers are synchronous).
"""
import re
from datetime import datetime
from pathlib import Path

from ui.left_panel_hw import Field, SuitePanelBase

CAT_TITRATOR = "Titrators"
CAT_NMR = "Benchtop NMR"
CAT_FILES = "File import only"
NMR_EXPERIMENT = "NMR_Experiment"        # not a column: which experiment Read runs
NMR_CHOICES = ["1H Proton", "13C Carbon"]

DEVICES = {
    CAT_TITRATOR: ["Metrohm Titrino/Titrando", "Mettler Toledo T70/T90"],
    CAT_NMR: ["Magritek Spinsolve"],
    CAT_FILES: ["Instrument files"],
}


class Panel(SuitePanelBase):
    STEM = "chromatography_analytical_unified_suite"

    def __init__(self, *a, **k):
        self._current = None             # the object read or imported; goes into the next row
        super().__init__(*a, **k)

    # ------------------------------------------------------------ devices
    def categories(self):
        return list(DEVICES)

    def models(self, category):
        return list(DEVICES.get(category, []))

    def connection(self, category, model):
        if category == CAT_TITRATOR:
            return {"kind": "serial", "label": "Port (empty = find it)"}
        if category == CAT_NMR:
            return {"kind": "net", "label": "IP address (localhost)"}      # TCP, no scan: scan_ports gives localhost
        return {"kind": "none", "label": ""}

    def scan_ports(self, kind):
        return ["localhost"] if kind == "net" else super().scan_ports(kind)

    def open_device(self, category, model, param):
        s = self.suite
        if category == CAT_TITRATOR:
            deps = getattr(s, "DEPS", {})
            if not deps.get("pyserial", True):
                raise RuntimeError("pyserial is not installed (pip install pyserial).")
            driver = (s.MetrohmTitratorDriver(port=param or None) if model.startswith("Metrohm")
                      else s.MettlerTitratorDriver(port=param or None))
        elif category == CAT_NMR:
            driver = s.MagritekSpinsolveDriver(ip=param or "localhost")
        else:
            raise RuntimeError("No instrument in this category. Use File import.")
        ok, msg = driver.connect()
        if not ok:
            raise RuntimeError(msg)
        return driver, msg

    def read_device(self, driver, category, model):
        s = self.suite
        if category == CAT_TITRATOR:
            if model.startswith("Metrohm"):
                obj = driver.read_curve()
                if obj is not None:
                    res = driver.get_result()
                    if res is not None:
                        obj.result_value = res
            else:
                obj = driver.read_continuous(duration_s=1, interval_s=1)      # one MEAS? point
        elif category == CAT_NMR:
            choice = self.values[NMR_EXPERIMENT].get().strip() if NMR_EXPERIMENT in self.values else ""
            obj = driver.run_experiment_13c() if choice.startswith("13C") else driver.run_experiment_1d_proton()
        else:
            return None
        return {"object": obj} if obj is not None else None

    # ------------------------------------------------------------ fields
    def common_fields(self):
        return [Field("Instrument")]

    def device_fields(self, category, model):
        if category == CAT_TITRATOR:
            return [Field("Titrant", group="Titration"), Field("Method"),
                    Field("Endpoint_mL", "Endpoint", "mL", "number"),
                    Field("Equivalence_Points", "Equivalence points", type="number"),
                    Field("Result", "Result (value unit)", group="Result")]
        if category == CAT_NMR:
            return [Field(NMR_EXPERIMENT, "Read runs", type="choice", choices=NMR_CHOICES, group="Experiment"),
                    Field("Technique", group="Spectrum"), Field("Ionization"),
                    Field("Peaks", type="number")]
        return [Field("Technique", group="Chromatogram / spectrum"), Field("Detector"),
                Field("File"), Field("Peaks", type="number"),
                Field("Largest_Peak_Time_min", "Largest peak time", "min", "number"),
                Field("Largest_Peak_Area", "Largest peak area", type="number")]

    def _fields_of(self, obj):
        """The field values that an object read from the instrument or a file fills in."""
        s = self.suite
        out = {"Instrument": getattr(obj, "instrument", "")}
        if isinstance(obj, s.TitrationCurve):
            if obj.titrant and obj.titrant != "Unknown":
                out["Titrant"] = obj.titrant
            out["Method"] = obj.method
            out["Endpoint_mL"] = obj.endpoint_volume_ml
            out["Equivalence_Points"] = len(obj.equivalence_points)
            if obj.result_value is not None:
                out["Result"] = f"{obj.result_value} {obj.result_unit}".strip()
        else:
            out["Technique"] = getattr(obj, "technique", "")
            out["Peaks"] = len(getattr(obj, "peaks", []) or [])
            if isinstance(obj, s.MassSpectrum):
                out["Ionization"] = obj.ionization
            if isinstance(obj, s.Chromatogram):
                out["Detector"] = obj.detector
                out["File"] = Path(obj.file_source).name if obj.file_source else ""
                if obj.peaks:
                    big = max(obj.peaks, key=lambda x: x["area"])
                    out["Largest_Peak_Time_min"] = round(big["time_min"], 3)
                    out["Largest_Peak_Area"] = round(big["area"], 1)
        return out

    def _live_text(self, obj):
        s = self.suite
        if isinstance(obj, s.TitrationCurve):
            n = 0 if obj.volume_ml is None else len(obj.volume_ml)
            if n == 1:
                return f"{obj.volume_ml[0]:.3f} mL, {obj.signal_mv[0]:.1f} mV"
            ep = f"EP {obj.endpoint_volume_ml:.3f} mL, " if obj.endpoint_volume_ml is not None else ""
            return f"{ep}{n} points"
        if isinstance(obj, s.MassSpectrum):
            n = 0 if obj.intensity is None else len(obj.intensity)
            return f"{obj.technique} spectrum, {n} points"
        if isinstance(obj, s.Chromatogram):
            n = 0 if obj.intensity is None else len(obj.intensity)
            return f"{obj.technique} chromatogram, {n} points"
        return type(obj).__name__

    def map_reading(self, category, model, data):
        obj = data.get("object") if isinstance(data, dict) else None
        if obj is None:
            return {}, str(data)[:40]
        self._current = obj
        return self._fields_of(obj), self._live_text(obj)

    # ------------------------------------------------------------ file import
    def import_formats(self):
        return [("Chromatograms", "*.cdf *.nc *.csv *.txt *.asc *.dat"),
                ("Mass spectrometry", "*.mzML *.mzXML *.cdf"),
                ("Flow cytometry", "*.fcs *.lmd"),
                ("Plate reader / CE exports", "*.csv *.txt")]

    def _parse(self, path):
        """Same order as _import_file in the suite (chromatography_analytical_unified_suite.py, line 2737 ff.),
        but without the worker thread. Returns (object, kind) or (None, '')."""
        s = self.suite
        for parser in (s.NetCDFChromParser, s.AgilentChemStationParser, s.WatersEmpowerParser, s.ShimadzuParser,
                       s.ThermoChromeleonParser, s.CSVChromParser):
            if parser.can_parse(path):
                res = parser.parse(path)
                if res:
                    return res, "Chromatogram"
        for parser in (s.MzMLParser, s.NetCDFMSParser):
            try:
                spectra = parser.parse(path)
            except Exception:
                spectra = []
            if spectra:
                return spectra[0], "Mass spectrum"
        res = s.FCSParser.parse(path)
        if res:
            return res, "Flow cytometry"
        for parser in (s.TecanPlateParser, s.BioTekPlateParser, s.MolecularDevicesParser):
            if parser.can_parse(path):
                res = parser.parse(path)
                if res:
                    return res, "Plate reader"
        for parser in (s.AgilentCEParser, s.BeckmanCEParser):
            if parser.can_parse(path):
                res = parser.parse(path)
                if res:
                    return res, "Chromatogram"
        return None, ""

    def import_file(self, path):
        s = self.suite
        obj, kind = self._parse(path)
        if obj is None:
            ext = Path(path).suffix.lower()
            hint = {".mzml": " (needs pymzml)", ".mzxml": " (needs pymzml)", ".fcs": " (needs fcsparser)",
                    ".cdf": " (needs netCDF4 for NetCDF)", ".nc": " (needs netCDF4 for NetCDF)"}.get(ext, "")
            raise ValueError(f"{Path(path).name} could not be read{hint}. Use Open Full Suite for other formats.")
        if isinstance(obj, s.Chromatogram) and not obj.peaks:
            obj.find_peaks()             # what the suite's "Find peaks" button does; fills the Peaks column
        self._current = obj
        if not self.sample_id_var.get().strip() and getattr(obj, "sample_id", ""):
            self.sample_id_var.set(obj.sample_id)
        self.live_var.set(self._live_text(obj))
        return self._fields_of(obj), f"Loaded {Path(path).name} [{kind}]. It goes into the next row."

    # ------------------------------------------------------------ the row
    @staticmethod
    def _num(v):
        try:
            return float(v)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _text(v):
        if isinstance(v, float):
            return f"{v:g}"
        return "" if v is None else str(v)

    def _stub(self):
        """No reading or file yet: an empty object of the kind of the chosen category, for typed values."""
        s, now = self.suite, datetime.now()
        if self.category == CAT_TITRATOR:
            return s.TitrationCurve(timestamp=now, sample_id="", instrument="")
        if self.category == CAT_NMR:
            return s.MassSpectrum(timestamp=now, sample_id="", technique="NMR", instrument="", ionization="N/A")
        return s.Chromatogram(timestamp=now, sample_id="", technique="", instrument="")

    def build_row(self, values):
        """Same columns as 'Send to table' in the full suite: the to_dict() of the object, typed values on top."""
        s = self.suite
        v = dict(values)
        v.pop(NMR_EXPERIMENT, None)
        obj = self._current if self._current is not None else self._stub()
        obj.sample_id = v.get("Sample_ID", "") or obj.sample_id
        if v.get("Instrument"):
            obj.instrument = self._text(v["Instrument"])
        if isinstance(obj, s.TitrationCurve):
            if v.get("Titrant"):
                obj.titrant = self._text(v["Titrant"])
            if v.get("Method"):
                obj.method = self._text(v["Method"])
            ep = self._num(v.get("Endpoint_mL"))
            if ep is not None:
                obj.endpoint_volume_ml = ep
            res = self._text(v.get("Result", "")).strip()
            m = re.match(r"^\s*([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)\s*(.*)$", res)
            if m:
                obj.result_value, obj.result_unit = float(m.group(1)), m.group(2)
        else:
            if v.get("Technique"):
                obj.technique = self._text(v["Technique"])
            if v.get("Ionization") and isinstance(obj, s.MassSpectrum):
                obj.ionization = self._text(v["Ionization"])
            if v.get("Detector") and isinstance(obj, s.Chromatogram):
                obj.detector = self._text(v["Detector"])
        row = obj.to_dict()
        # counts and peak summaries come from the object; a value typed here replaces them
        for k in ("Peaks", "Equivalence_Points", "Largest_Peak_Time_min", "Largest_Peak_Area", "File"):
            if v.get(k) not in (None, ""):
                num = self._num(v[k])
                row[k] = str(int(num)) if k in ("Peaks", "Equivalence_Points") and num is not None else self._text(v[k])
        if "Result" in v and "Result" in row and not row["Result"]:
            row["Result"] = self._text(v["Result"])
        row["Notes"] = v.get("Notes", "")
        self._current = None
        return {k: ("" if x is None else x if isinstance(x, str) else str(x)) for k, x in row.items()}
