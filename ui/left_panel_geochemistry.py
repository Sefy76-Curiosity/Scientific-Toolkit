"""
Left panel of the Elemental Geochemistry hardware suite (plugins/hardware/elemental_geochemistry_unified_suite.py).

Uses the suite's own RealSciApsSDKAdapter, AdvancedCSVParsers, ElementalMeasurement, CRM_DATABASE and dependency flags,
so a row made here has the columns that "Direct import to table" in the full suite makes (ElementalMeasurement.to_dict()).

  pXRF / LIBS (SciAps SDK)   Connect finds the SciAps analyzer (or uses the id in the box), Read = one measurement with
                             the Time / kV / uA / filter fields (the suite's _acquire_sciaps), elements -> <El>_ppm fields
  Benchtop XRF (PyVISA)      Bruker S2/S4/CTX over a VISA resource: Read = the SCPI sequence of _acquire_benchtop_with_resource
  Instrument files           Olympus, Bruker S1, Thermo Niton, ICP (CSV / Excel), generic CSV: no live link, use File import
  File import                the suite's AdvancedCSVParsers (the model of "Instrument files" picks the parser, for the
                             other categories the format is detected in the order Olympus, ICP, Thermo, Bruker, generic)

Not covered here (it needs the suite's window): spider / ternary / PCA plots, QC drift modelling, batch folders.
A QC standard chosen in the "QC standard" box gives the QC_Standard, recovery and z-score columns, as "Mark as QC" does.
Blocking: a Read lasts as long as the acquisition time (the instrument measures during the call).
"""
import os
import re
import time
from datetime import datetime
from pathlib import Path

from ui.left_panel_hw import Field, SuitePanelBase

CAT_SCIAPS = "pXRF / LIBS (SciAps SDK)"
CAT_BENCH = "Benchtop XRF (PyVISA)"
CAT_FILES = "Instrument files (CSV / Excel)"

# model -> (instrument, instrument_model, technique); the lists are the ones of the instrument box of the suite
# (_create_acquisition_tab, plugin file lines 2043-2052), as that list is local to the window code
MODELS = {
    CAT_SCIAPS: {"SciAps X-550/X-505 (pXRF)": ("SciAps", "X-550/X-505", "XRF"),
                 "SciAps Z-300/Z-500 (LIBS)": ("SciAps", "Z-300/Z-500", "LIBS")},
    CAT_BENCH: {"Bruker Benchtop S2/S4/CTX": ("Bruker Benchtop", "S2/S4/CTX", "XRF")},
    CAT_FILES: {"Olympus Vanta/Delta": ("Olympus", "Vanta/Delta", "XRF"),
                "Bruker S1 Titan/Tracer": ("Bruker", "S1 Titan/Tracer", "XRF"),
                "Thermo Niton XL": ("Thermo", "Niton XL", "XRF"),
                "ICP-OES/MS (CSV / Excel)": ("ICP", "ICP-OES/MS", "ICP-MS"),
                "Generic CSV (smart detect)": ("Generic", "CSV Import", "XRF")},
}
# the 24 element boxes of the suite's grid (plugin file line 2130)
ELEMENTS = ['Zr', 'Nb', 'Rb', 'Sr', 'Ba', 'Ti', 'Cr', 'Ni', 'V', 'Y', 'La', 'Ce',
            'Fe', 'Mn', 'Ca', 'K', 'Al', 'Si', 'Pb', 'Zn', 'Cu', 'As', 'Th', 'U']
TECHNIQUES = ["XRF", "LIBS", "ICP-MS"]
# defaults of the suite's acquisition boxes (time_var, voltage_var, current_var)
DEFAULT_TIME, DEFAULT_KV, DEFAULT_UA = 30.0, 40.0, 1.0


def _num(x, default=None):
    try:
        return float(str(x).replace(",", "").strip())
    except (TypeError, ValueError):
        return default


class BenchtopDriver:
    """Bruker S2/S4/CTX over PyVISA; the SCPI sequence is that of the suite's _acquire_benchtop_with_resource
    (plugin file lines 2657-2700), minus its 'demo data' fallback: no parsed element is an error here."""

    def __init__(self, suite):
        self.suite = suite
        self.rm = None
        self.inst = None
        self.resource = ""

    def list_resources(self):
        import pyvisa
        rm = self.rm or pyvisa.ResourceManager()
        return list(rm.list_resources())

    def connect(self, resource=""):
        if not self.suite.HAS_VISA:
            return False, "PyVISA is not installed. Install: pip install pyvisa pyvisa-py"
        import pyvisa
        self.rm = pyvisa.ResourceManager()
        resources = list(self.rm.list_resources())
        if not resource:
            bruker = [r for r in resources if 'BRUKER' in r.upper() or 'S2' in r or 'S4' in r or 'CTX' in r]
            if not bruker:
                return False, ("No Bruker VISA resource found. Resources seen: "
                               + (", ".join(resources) if resources else "none") + ". Type one in the box.")
            resource = bruker[0]
        self.inst = self.rm.open_resource(resource)
        self.inst.timeout = 10000
        self.resource = resource
        return True, f"Connected to {resource}"

    def read(self, time_sec=DEFAULT_TIME, voltage=DEFAULT_KV, current=DEFAULT_UA):
        i = self.inst
        i.write(f":VOLTAGE {voltage}")
        i.write(f":CURRENT {current}")
        i.write(f":ACQUIRE:TIME {time_sec}")
        i.write(":ACQUIRE:START")
        time.sleep(time_sec + 2)
        data = i.query(":DATA:ELEMENTS?")
        elements = {}
        for line in data.split('\n'):
            if ',' in line:
                elem, val = line.split(',')[:2]
                v = _num(val)
                if v is not None:
                    elements[f"{elem.strip()}_ppm"] = v
        if not elements:
            raise RuntimeError("The instrument returned no elements")
        return {"elements": elements, "errors": {}, "model": Path(self.resource).stem or "S2/S4/CTX",
                "live_time": time_sec, "voltage": voltage, "current": current}

    def disconnect(self):
        try:
            if self.inst is not None:
                self.inst.close()
        finally:
            self.inst = None


class Panel(SuitePanelBase):
    STEM = "elemental_geochemistry_unified_suite"

    def __init__(self, *a, **k):
        self._extra = {}          # elements of a reading / file that have no box (key like 'Mg_ppm')
        self._sigma = {}          # 1-sigma of the last reading / file, by element key
        self._source = None       # (instrument, instrument_model, technique, timestamp, file_source)
        super().__init__(*a, **k)

    # ------------------------------------------------------------ devices
    def categories(self):
        return list(MODELS)

    def models(self, category):
        return list(MODELS.get(category, {}))

    def _info(self, category=None, model=None):
        return MODELS.get(category or self.category, {}).get(model or self.model, ("", "", "XRF"))

    def connection(self, category, model):
        if category == CAT_SCIAPS:
            return {"kind": "usb", "label": "SciAps device id (empty = first found)"}
        if category == CAT_BENCH:
            return {"kind": "usb", "label": "VISA resource (empty = first Bruker)"}
        return {"kind": "none", "label": ""}

    def scan_ports(self, kind):
        s = self.suite
        try:
            if self.category == CAT_SCIAPS and s.HAS_SCIAPS:
                return [d["id"] for d in s.RealSciApsSDKAdapter().list_devices()]
            if self.category == CAT_BENCH and s.HAS_VISA:
                return BenchtopDriver(s).list_resources()
        except Exception:
            pass
        return []

    def open_device(self, category, model, param):
        s = self.suite
        if category == CAT_SCIAPS:
            if not s.HAS_SCIAPS:
                raise RuntimeError("SciAps SDK not installed. CSV import works without it (File import).")
            dev = s.RealSciApsSDKAdapter()
            dev_id = param
            if not dev_id:
                found = dev.list_devices()
                if not found:
                    raise RuntimeError("No SciAps devices found. Check USB/WiFi connection and device power.")
                dev_id = found[0]["id"]
            ok, msg = dev.connect(dev_id)
            if not ok:
                raise RuntimeError(msg)
            return dev, msg
        if category == CAT_BENCH:
            if not s.HAS_VISA:
                raise RuntimeError("PyVISA not installed. Install: pip install pyvisa pyvisa-py")
            dev = BenchtopDriver(s)
            ok, msg = dev.connect(param)
            if not ok:
                raise RuntimeError(msg)
            return dev, msg
        raise RuntimeError(f"{model} has no live link: use File import (or Open Full Suite).")

    def _params(self):
        def v(name, default):
            var = self.values.get(name)
            return _num(var.get(), default) if var is not None and var.get().strip() else default
        return v("Live_Time_s", DEFAULT_TIME), v("Voltage_kV", DEFAULT_KV), v("Current_uA", DEFAULT_UA)

    def read_device(self, driver, category, model):
        t, kv, ua = self._params()
        if category == CAT_SCIAPS:       # as _acquire_sciaps (plugin file lines 2424-2470)
            driver.set_acquisition_parameters(mode="GeoChem", time_sec=t, voltage_kv=kv, current_ua=ua)
            return driver.acquire_spectrum()
        if category == CAT_BENCH:
            return driver.read(t, kv, ua)
        return None

    # ------------------------------------------------------------ fields
    def common_fields(self):
        crm = list(getattr(self.suite, "CRM_DATABASE", {}).keys())
        return [Field("Technique", type="choice", choices=TECHNIQUES, group="Measurement"),
                Field("Thickness_mm", "Thickness", "mm", "number"),
                Field("QC_Standard", "QC standard (CRM)", type="choice", choices=crm)]

    def device_fields(self, category, model):
        out = []
        if category in (CAT_SCIAPS, CAT_BENCH):
            out += [Field("Live_Time_s", "Acquisition / live time", "s", "number", group="Acquisition"),
                    Field("Voltage_kV", "Voltage", "kV", "number"),
                    Field("Current_uA", "Current", "uA", "number")]
            if category == CAT_SCIAPS:
                out += [Field("Filter"), Field("Atmosphere")]
        elif model and model.startswith("Olympus"):
            out.append(Field("Live_Time_s", "Live time", "s", "number", group="Acquisition"))
        out += [Field(f"{e}_ppm", e, "ppm", "number", group="Elements") for e in ELEMENTS]
        return out

    def _set_elements(self, elements, errors):
        """Put elements into the boxes; those without a box are kept for the row. The old values go first, as the
        suite's _update_element_display clears its grid."""
        for name, var in self.values.items():
            if name.endswith("_ppm"):
                var.set("")
        self._extra, self._sigma = {}, {}
        vals = {}
        for k, v in elements.items():
            if k in self._seen:
                vals[k] = v
            else:
                self._extra[k] = v
        for k, v in (errors or {}).items():
            self._sigma[k if k.endswith("_ppm") else f"{k}_ppm"] = v
        return vals

    def map_reading(self, category, model, data):
        els = data.get("elements") or {}
        if not els:
            raise ValueError("The reading has no elements")
        vals = self._set_elements(els, data.get("errors"))
        dev_model = str(data.get("model") or "")
        inst, inst_model, tech = self._info(category, model)
        if category == CAT_SCIAPS:
            tech = "XRF" if 'X-' in dev_model else "LIBS"           # as _acquire_sciaps
            inst_model = dev_model or inst_model
        elif category == CAT_BENCH:
            inst_model = dev_model or inst_model
        self._source = (inst, inst_model, tech, datetime.now(), "")
        vals["Technique"] = tech
        for key, name in (("live_time", "Live_Time_s"), ("voltage", "Voltage_kV"), ("current", "Current_uA"),
                          ("filter", "Filter"), ("atmosphere", "Atmosphere")):
            if data.get(key) not in (None, ""):
                vals[name] = data[key]
        if not self.sample_id_var.get().strip():
            self.sample_id_var.set(f"{inst.replace(' ', '')}_{datetime.now().strftime('%Y%m%d_%H%M%S')}")
        return vals, f"{len(els)} elements · {inst_model}"

    # ------------------------------------------------------------ file import
    def import_formats(self):
        return [("CSV (Olympus, Bruker S1, Thermo, ICP, generic)", "*.csv"), ("Excel (ICP)", "*.xlsx"),
                ("Text", "*.txt")]

    def _generic(self, path):
        """Generic CSV, as the suite's _acquire_generic (plugin file lines 2774-2800): first row of each column named
        like an element."""
        s = self.suite
        els = {}
        if s.HAS_PANDAS:
            df = s.pd.read_csv(path)
            for col in df.columns:
                m = re.match(r'^([A-Z][a-z]?)', str(col))
                if m:
                    v = _num(df[col].iloc[0])
                    if v is not None and v > 0:
                        els[f"{m.group(1)}_ppm"] = v
        return els, {}, Path(path).stem, 0.0

    def _parse(self, kind, path):
        P = self.suite.AdvancedCSVParsers
        if kind == "olympus":
            e, er, sid, lt, meta = P.parse_olympus(path)
            return e, er, sid, lt
        if kind == "bruker":
            e, er, sid, meta = P.parse_bruker_s1(path)
            return e, er, sid, 0.0
        if kind == "thermo":
            e, er, sid, meta = P.parse_thermo_niton(path)
            return e, er, sid, 0.0
        if kind == "icp":
            res = P.parse_icp_ms(path)
            if not res:
                return {}, {}, "", 0.0
            e, er, sid, meta = res[0]
            self._icp_count = len(res)
            return e, er, sid, 0.0
        return self._generic(path)

    KINDS = {"Olympus Vanta/Delta": "olympus", "Bruker S1 Titan/Tracer": "bruker", "Thermo Niton XL": "thermo",
             "ICP-OES/MS (CSV / Excel)": "icp", "Generic CSV (smart detect)": "generic"}

    def import_file(self, path):
        ext = Path(path).suffix.lower()
        if ext not in (".csv", ".xlsx", ".txt"):
            raise ValueError(f"The extension {ext} is not supported here. Use Open Full Suite for other formats.")
        self._icp_count = 0
        if self.category == CAT_FILES and self.model in self.KINDS:
            order = [self.KINDS[self.model]]
        else:
            order = ["icp", "generic"] if ext == ".xlsx" else ["olympus", "icp", "thermo", "bruker", "generic"]
        els = errs = None
        for kind in order:
            try:
                els, errs, sid, lt = self._parse(kind, path)
            except Exception:
                continue
            if els:
                break
        if not els:
            raise ValueError("No elements found in the file. Check the instrument format (Model, 'Instrument files') "
                             "or use Open Full Suite.")
        names = {v: k for k, v in self.KINDS.items()}
        inst, inst_model, tech = MODELS[CAT_FILES][names[kind]]
        self._source = (inst, inst_model, tech, datetime.fromtimestamp(os.path.getmtime(path)), path)
        vals = self._set_elements(els, errs)
        vals["Technique"] = tech
        if lt:
            vals["Live_Time_s"] = lt
        if sid:
            self.sample_id_var.set(str(sid))
        extra = f" ({self._icp_count} samples in the file, the first is loaded)" if self._icp_count > 1 else ""
        return vals, f"Loaded {Path(path).name} [{inst} {inst_model}], {len(els)} elements{extra}"

    # ------------------------------------------------------------ the row
    def clear_values(self):
        super().clear_values()
        self._extra, self._sigma, self._source = {}, {}, None

    def build_row(self, values):
        """Same columns as 'Direct import to table' in the full suite: ElementalMeasurement.to_dict()."""
        s = self.suite
        v = dict(values)
        raw = {}
        for k, val in v.items():
            if k.endswith("_ppm"):
                x = _num(val)
                if x is not None:
                    raw[k] = x
        for k, val in self._extra.items():
            raw.setdefault(k, val)
        inst, inst_model, tech = self._info() if self.category else ("", "", "XRF")
        ts, src = datetime.now(), ""
        if self._source:
            inst, inst_model, tech, ts, src = self._source
        m = s.ElementalMeasurement(
            timestamp=ts, sample_id=v.get("Sample_ID", ""), instrument=inst, instrument_model=inst_model,
            technique=str(v.get("Technique") or tech), elements_raw=raw,
            elements_1sigma={k: x for k, x in self._sigma.items() if k in raw},
            live_time_sec=_num(v.get("Live_Time_s"), 0.0), voltage_kv=_num(v.get("Voltage_kV"), DEFAULT_KV),
            current_ua=_num(v.get("Current_uA"), DEFAULT_UA), filter=str(v.get("Filter") or "None"),
            atmosphere=str(v.get("Atmosphere") or "air"), thickness_mm=_num(v.get("Thickness_mm"), 0.0) or 0.0,
            file_source=src)
        crm = str(v.get("QC_Standard") or "")
        certified = getattr(s, "CRM_DATABASE", {}).get(crm)
        if certified:          # as "Mark as QC" (plugin file lines 3047-3056): recovery and z-score, 5 % uncertainty
            m.is_qc, m.qc_standard = True, crm
            for key, val in raw.items():
                name = key.replace('_ppm', '')
                if name in certified:
                    m.qc_recovery[name] = val / certified[name] * 100
                    m.z_scores[name] = (val - certified[name]) / (certified[name] * 0.05)
        if m.thickness_mm > 0:
            m.apply_thickness_correction()
        m.calculate_provenance_indices()
        row = m.to_dict()
        if v.get("Notes"):
            row["Notes"] = v["Notes"]
        return {k: ("" if x is None else x if isinstance(x, str) else str(x)) for k, x in row.items()}
