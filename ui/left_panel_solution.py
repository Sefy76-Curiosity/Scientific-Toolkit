"""
Left panel of the Solution Chemistry hardware suite (plugins/hardware/solution_chemistry_unified_suite.py).

Uses the suite's own InstrumentFactory / drivers. Models in the suite's REMOVED_SUPPORT refuse to connect
(their fields stay for manual entry). It uses the suite's
SolutionMeasurement, DebyeHuckel and BUILTIN_FALLBACK, so a row made here has the columns that "Send to table" in the
full suite makes: SolutionMeasurement.to_dict() (derived indices included) plus 'plugin' and 'calibration'.

  Brand (category) -> model       the brand list of the suite's _on_model_select (suite file, ~line 2237)
  Connect                          InstrumentFactory.create_driver(model, port).connect() -> (ok, message)
  Read                             driver.read_with_retry() -> {'pH', 'EC_dS_m', 'Temp_C', 'ORP_mV', 'DO_mgL', '<ion>_meqL'}
  Fields                           only what the chosen driver's parse() can return (table DRIVER_KEYS, checked by the test)
  Not here                         streaming (the drivers have none), file import (the suite's files are calibration
                                   tables, which change the suite's calibration, not a sample row), calibration, Piper /
                                   Wilcox plots, USGS, PDF reports: use Open Full Suite.
TDS (ppm) and salinity (ppt) are returned by some drivers but the suite stores them nowhere, so they are only shown live.
"""
from datetime import datetime

from ui.left_panel_hw import Field, SuitePanelBase

# suite file, _on_model_select (~line 2237): the models offered for each brand (the suite builds this dict inside a method)
BRANDS = {
    'Mettler Toledo': ['SevenExcellence', 'Seven2Go Pro', 'FiveEasy Plus'],
    'Thermo Orion': ['Star A214', 'Star A329', 'VersaStar'],
    'Hanna': ['HI5221', 'HI98194', 'HI98190', 'pH 212', 'pH 213', 'HI21 controller', 'HI22 controller'],
    'Horiba': ['LAQUAtwin', 'LAQUA Bench', 'F-70 / DS-70'],
    'YSI': ['ProDSS', 'Pro10', 'ProODO'],
    'Hach': ['HQ440d', 'HQ1140', 'sensION+'],
    'WTW': ['Multi 3510', 'inoLab 7110'],
    'Generic': ['Generic USB Multi-meter', 'HM Digital COM-100'],
}

# driver class name -> keys its parse() can return (read from each driver's parse(); the test re-checks them in the source)
_PHYS = ["pH", "EC_dS_m", "DO_mgL", "ORP_mV", "Temp_C"]
DRIVER_KEYS = {
    "MettlerSevenExcellenceDriver": ["pH", "EC_dS_m", "DO_mgL", "Temp_C", "ORP_mV",
                                     "Na", "K", "Ca", "Mg", "Cl", "NO3", "NH4"],
    "MettlerSeven2GoDriver": ["pH", "EC_dS_m", "Temp_C"],
    "ThermoOrionStarDriver": ["pH", "EC_dS_m", "DO_mgL", "ORP_mV", "Temp_C"],
    "HannaPH21xDriver": ["pH", "ORP_mV", "Temp_C"],
    "HannaHI21Driver": ["pH", "Temp_C"],
    "HannaHI22Driver": ["ORP_mV", "Temp_C"],
    "HannaHI5221Driver": ["pH", "EC_dS_m", "DO_mgL", "Temp_C", "Na", "K", "Ca", "Cl", "NO3"],
    "HannaHI98194Driver": ["pH", "EC_dS_m", "DO_mgL", "ORP_mV"],
    "HoribaLaquaDriver": ["pH", "EC_dS_m", "ORP_mV", "Temp_C"],
    "HoribaF7XDriver": ["pH", "EC_dS_m", "ORP_mV", "Temp_C"],
    "HoribaLaquatwinDriver": ["pH", "EC_dS_m", "Temp_C", "Na", "K", "Ca", "Cl", "NO3"],
    "YSIProDSSDriver": _PHYS,
    "HachHQ440dDriver": ["pH", "EC_dS_m", "DO_mgL", "Temp_C"],
    "WTWMulti3510Driver": _PHYS,
    "GenericHIDDriver": ["EC_dS_m", "Temp_C"],
}

# driver key -> (column the suite writes, label, unit, SolutionMeasurement attribute, group)
PHYSICAL = {
    "pH": ("ph", "pH", "", "pH", "Physical"),
    "EC_dS_m": ("ec_ds_m", "EC", "dS/m", "EC_dS_m", "Physical"),
    "Temp_C": ("temp_c", "Temperature", "°C", "Temp_C", "Physical"),
    "ORP_mV": ("orp_mv", "ORP", "mV", "ORP_mV", "Physical"),
    "DO_mgL": ("do_mgl", "Dissolved oxygen", "mg/L", "DO_mgL", "Physical"),
}
ION_LABELS = {"Na": "Na⁺", "K": "K⁺", "Ca": "Ca²⁺", "Mg": "Mg²⁺", "Cl": "Cl⁻", "NO3": "NO₃⁻", "NH4": "NH₄⁺"}
ION_KEYS = ["Na", "K", "Ca", "Mg", "Cl", "NO3", "NH4"]


class Panel(SuitePanelBase):
    STEM = "solution_chemistry_unified_suite"

    # ------------------------------------------------------------ devices
    def categories(self):
        return list(BRANDS.keys())

    def models(self, category):
        factory = getattr(self.suite, "InstrumentFactory", None)
        known = getattr(factory, "DRIVERS", None)
        mods = BRANDS.get(category, [])
        return [m for m in mods if known is None or m in known]

    def _driver_class(self, model):
        return getattr(self.suite, "InstrumentFactory").DRIVERS.get(model)

    def connection(self, category, model):
        cls = self._driver_class(model) if model else None
        if cls is not None and cls.__name__ == "GenericHIDDriver":
            return {"kind": "usb", "label": "HID device (HID:product name)"}
        return {"kind": "serial", "label": "COM port"}

    def scan_ports(self, kind):
        if kind == "usb":
            try:                                              # the HID driver wants 'HID:<product_string>'
                import hid
                return sorted({"HID:" + d["product_string"] for d in hid.enumerate() if d.get("product_string")})
            except Exception:
                return []
        return super().scan_ports(kind)

    def open_device(self, category, model, param):
        s = self.suite
        if not param:
            raise RuntimeError("Enter or scan the " + self.connection(category, model)["label"] + " first.")
        driver = s.InstrumentFactory.create_driver(model, param)
        if driver is None:
            raise RuntimeError(f"No driver for {model}")
        ok, msg = driver.connect()
        if not ok:
            raise RuntimeError(msg or "Could not connect")
        return driver, msg

    def read_device(self, driver, category, model):
        # same call as the suite's _read_instrument (~line 2278): read with retry
        return driver.read_with_retry()

    # ------------------------------------------------------------ fields
    def common_fields(self):
        return []                         # the suite has no identification columns beyond sample_id / instrument

    def _keys(self, model):
        cls = self._driver_class(model) if model else None
        return DRIVER_KEYS.get(cls.__name__, []) if cls is not None else []

    def device_fields(self, category, model):
        out = []
        keys = self._keys(model)
        for k in ("pH", "EC_dS_m", "Temp_C", "ORP_mV", "DO_mgL"):
            if k in keys:
                col, label, unit, _attr, grp = PHYSICAL[k]
                out.append(Field(col, label, unit, "number", group=grp))
        first = True
        for ion in ION_KEYS:
            if ion in keys:
                out.append(Field(f"{ion}_meqL", ION_LABELS[ion], "meq/L", "number", group="Ions (meq/L)" if first else ""))
                first = False
        return out

    def map_reading(self, category, model, data):
        vals, parts = {}, []
        shown = {f.name for f in self.device_fields(category, model)}
        for key, (col, label, unit, _a, _g) in PHYSICAL.items():
            if key in data and data[key] is not None:
                if col in shown:
                    vals[col] = data[key]
                parts.append(f"{label} {data[key]:.4g}{(' ' + unit) if unit else ''}")
        for ion in ION_KEYS:
            k = f"{ion}_meqL"
            if k in data and data[k] is not None:
                if k in shown:
                    vals[k] = data[k]
                parts.append(f"{ion} {data[k]:.3g}")
        if data.get("TDS_ppm") is not None:                   # the suite stores neither of these: live text only
            parts.append(f"TDS {data['TDS_ppm']:.4g} ppm")
        if data.get("Salinity_ppt") is not None:
            parts.append(f"Sal {data['Salinity_ppt']:.4g} ppt")
        return vals, " · ".join(parts[:3]) + (" …" if len(parts) > 3 else "") if parts else str(data)[:40]

    # ------------------------------------------------------------ the row
    def build_row(self, values):
        """Same columns as 'Send to table' in the full suite: SolutionMeasurement.to_dict() + plugin + calibration."""
        s = self.suite
        v = dict(values)
        m = s.SolutionMeasurement(timestamp=datetime.now(), sample_id=str(v.get("Sample_ID", "")))
        for key, (col, _l, _u, attr, _g) in PHYSICAL.items():
            if col in v:
                setattr(m, attr, float(v.pop(col)))
        for ion in ION_KEYS + ["SO4", "CO3", "PO4", "HCO3"]:
            col = f"{ion}_meqL"
            if col in v:
                setattr(m, col, float(v.pop(col)))
        if self.category and self.model:                     # suite: f"{brand} {model}" (_read_instrument)
            m.instrument = f"{self.category} {self.model}"
        m.calibration_source = s.BUILTIN_FALLBACK["name"]    # the active source of a fresh CalibrationManager
        try:                                                 # as the suite's _calculate_sample does
            m.calculate_all(s.DebyeHuckel(m.Temp_C or 25.0))
        except Exception as e:
            self.hint_var.set(f"Derived values not calculated: {e}")
        row = m.to_dict()
        row["plugin"] = "Solution Chemistry Unified Suite"
        row["calibration"] = m.calibration_source
        row.pop("sample_id", None)
        out = {"Sample_ID": m.sample_id, "Notes": v.get("Notes", "")}
        out.update(row)
        return out
