"""
Left panel of the Thermal Analysis & Calorimetry hardware suite
(plugins/hardware/thermal_analysis_calorimetry_unified_suite.py).

What the suite itself can do from module-level code, and so what this panel drives:

  Hot Disk TPS      LIVE: HotDiskDriver (connect / measure / disconnect). The 'hotdisk' vendor package must be installed,
                    otherwise Connect shows the suite's own message. Sensor, measurement time and power are boxes here
                    (the suite has them in its Hot Disk tab); they are not table columns and are removed from the row.
  DSC / TGA / STA / LFA / DMA / Reaction calorimetry
                    The suite has NO live driver for these instruments, only file parsers. So these categories have no
                    Connect: use File import (ThermalParserFactory.parse_file, the same call as the suite's Import File)
                    and the fields below for the summary values of the chosen technique.

The row is built with the suite's own ThermalMeasurement.to_dict(), the same call as 'Send to table' in the full suite.
"""
import queue
import threading
from datetime import datetime

from ui.left_panel_hw import Field, SuitePanelBase

HOTDISK = "Hot Disk TPS (live)"

# The suite keeps this list inside ThermalAnalysisSuitePlugin.__init__ (all_techniques, line ~2569), so it cannot be read
# from the module; it is repeated here, as "Technique - Instrument".
TECHNIQUES = [
    "DSC - TA Instruments", "DSC - Netzsch", "DSC - PerkinElmer", "DSC - Mettler Toledo",
    "TGA - TA Instruments", "TGA - Netzsch", "TGA - PerkinElmer", "TGA - Mettler Toledo",
    "STA - Netzsch STA 449", "STA - TA SDT Q600", "STA - PerkinElmer STA 6000",
    "LFA - Netzsch LFA 467/457", "LFA - TA Discovery LFA",
    "Hot Disk - TPS 2500S/3500/500",
    "DMA - TA DMA Q800/Discovery", "DMA - Mettler DMA 1",
    "Reaction - Mettler RC1mx", "Reaction - HEL Simular",
]
# Hot Disk sensors offered by the suite's Hot Disk tab (line ~2815)
HD_SENSORS = ["5501", "5465", "8563", "4922"]
HD_DEFAULTS = {"Sensor_Type": "5501", "Measurement_Time_s": 20.0, "Power_W": 0.1}   # suite defaults (hd_*_var)
CTRL = ("Sensor_Type", "Measurement_Time_s", "Power_W")                             # panel controls, not columns
QUALITY = ["good", "suspect", "bad", "missing"]                                     # ThermalMeasurement.quality_flag

# column written by ThermalMeasurement.to_dict() -> (attribute, kind)
COLUMN_ATTR = {
    "Tg_C": ("tg_c", "f"), "Tg_Delta_Cp_J_gK": ("tg_delta_cp_J_gK", "f"),
    "Tm_C": ("tm_c", "f"), "Tm_Delta_H_J_g": ("tm_delta_h_J_g", "f"),
    "Tc_C": ("tc_c", "f"), "Tc_Delta_H_J_g": ("tc_delta_h_J_g", "f"),
    "Onset_C": ("onset_c", "f"), "Peak_C": ("tm_peak_c", "f"), "Endset_C": ("endset_c", "f"),
    "Delta_H_J_g": ("delta_h_J_g", "f"), "Purity_%": ("purity_pct", "f"),
    "Decomposition_Onset_C": ("decomposition_onset_c", "f"), "Residual_Mass_%": ("residual_mass_pct", "f"),
    "Step1_Mass_Loss_%": ("step1_mass_loss_pct", "f"), "Step1_DTG_Max_C": ("step1_dtg_max_c", "f"),
    "Thermal_Conductivity_W_mK": ("thermal_conductivity_W_mK", "f"),
    "Thermal_Conductivity_SD": ("thermal_conductivity_sd_W_mK", "f"),
    "Thermal_Diffusivity_mm2_s": ("thermal_diffusivity_mm2_s", "f"),
    "Specific_Heat_J_gK": ("specific_heat_J_gK", "f"), "Fit_R2": ("fit_quality_r2", "f"),
    "TPS_Thermal_Conductivity_W_mK": ("tps_thermal_conductivity_W_mK", "f"),
    "TPS_Thermal_Conductivity_SD": ("tps_thermal_conductivity_sd_W_mK", "f"),
    "TPS_Thermal_Diffusivity_mm2_s": ("tps_thermal_diffusivity_mm2_s", "f"),
    "TPS_Volumetric_Heat_Capacity_MJ_m3K": ("tps_volumetric_heat_capacity_MJ_m3K", "f"),
    "Probing_Depth_mm": ("probing_depth_mm", "f"), "Anisotropy": ("anisotropy", "f"),
    "DMA_Tg_Storage_C": ("dma_tg_storage_c", "f"), "DMA_Tg_Loss_C": ("dma_tg_loss_c", "f"),
    "DMA_Tg_Tan_Delta_C": ("dma_tg_tan_delta_c", "f"), "Activation_Energy_kJ_mol": ("activation_energy_kJ_mol", "f"),
    "Reaction_Enthalpy_kJ": ("reaction_enthalpy_kJ", "f"), "Max_Temperature_C": ("max_temperature_c", "f"),
    "Max_Pressure_bar": ("max_pressure_bar", "f"),
    "Heating_Rate_C_min": ("heating_rate_c_min", "f"), "Sample_Mass_mg": ("sample_mass_mg", "f"),
}

_DSC = [("Tg_C", "°C"), ("Tg_Delta_Cp_J_gK", "J/(g·K)"), ("Tm_C", "°C"), ("Tm_Delta_H_J_g", "J/g"),
        ("Tc_C", "°C"), ("Tc_Delta_H_J_g", "J/g"), ("Onset_C", "°C"), ("Peak_C", "°C"), ("Endset_C", "°C"),
        ("Delta_H_J_g", "J/g"), ("Purity_%", "%")]
_TGA = [("Decomposition_Onset_C", "°C"), ("Residual_Mass_%", "%"), ("Step1_Mass_Loss_%", "%"),
        ("Step1_DTG_Max_C", "°C")]
_LFA = [("Thermal_Conductivity_W_mK", "W/(m·K)"), ("Thermal_Conductivity_SD", "W/(m·K)"),
        ("Thermal_Diffusivity_mm2_s", "mm²/s"), ("Specific_Heat_J_gK", "J/(g·K)"), ("Fit_R2", "")]
_TPS = [("TPS_Thermal_Conductivity_W_mK", "W/(m·K)"), ("TPS_Thermal_Conductivity_SD", "W/(m·K)"),
        ("TPS_Thermal_Diffusivity_mm2_s", "mm²/s"), ("TPS_Volumetric_Heat_Capacity_MJ_m3K", "MJ/(m³·K)"),
        ("Probing_Depth_mm", "mm"), ("Anisotropy", "")]
_DMA = [("DMA_Tg_Storage_C", "°C"), ("DMA_Tg_Loss_C", "°C"), ("DMA_Tg_Tan_Delta_C", "°C"),
        ("Activation_Energy_kJ_mol", "kJ/mol")]
_RXN = [("Reaction_Enthalpy_kJ", "kJ"), ("Max_Temperature_C", "°C"), ("Max_Pressure_bar", "bar")]

GROUPS = {
    "DSC": [("DSC", _DSC)], "TGA": [("TGA", _TGA)],
    "STA": [("DSC", _DSC), ("TGA", _TGA)],
    "LFA": [("Laser flash", _LFA)],
    "DMA": [("DMA", _DMA)],
    "Reaction": [("Reaction calorimetry", _RXN)],
    "Hot Disk": [("Hot Disk TPS", _TPS)],
}
# technique string written by the parsers / suite -> category of this panel
TECH_TO_CAT = {"DSC": "DSC", "TGA": "TGA", "STA": "STA", "LFA": "LFA", "DMA": "DMA", "Reaction": "Reaction",
               "HotDisk": HOTDISK}


def _split(entry):
    tech, _, inst = entry.partition(" - ")
    return tech, inst


class Panel(SuitePanelBase):
    STEM = "thermal_analysis_calorimetry_unified_suite"

    def __init__(self, *a, **k):
        self._busy = False
        self._done = queue.Queue()
        super().__init__(*a, **k)

    # ------------------------------------------------------------ devices
    def categories(self):
        cats = [HOTDISK]
        for t in TECHNIQUES:
            tech = _split(t)[0]
            if tech != "Hot Disk" and tech not in cats:
                cats.append(tech)
        return cats

    def models(self, category):
        tech = "Hot Disk" if category == HOTDISK else category
        return [_split(t)[1] for t in TECHNIQUES if _split(t)[0] == tech]

    def connection(self, category, model):
        if category == HOTDISK:
            return {"kind": "serial", "label": "Port"}      # HotDiskDriver(port=...), the suite's Hot Disk tab says Port
        return {"kind": "none", "label": ""}

    def open_device(self, category, model, param):
        if category != HOTDISK:
            raise RuntimeError(f"{category} - {model}: the suite reads this instrument from files only "
                               f"(no live driver). Use File import, or Open Full Suite.")
        driver = self.suite.HotDiskDriver(port=param or None)
        ok, msg = driver.connect()
        if not ok:
            raise RuntimeError(msg)       # e.g. "hotdisk package not installed - contact Hot Disk AB for SDK"
        return driver, msg

    def _ctrl(self, name):
        v = self.values.get(name)
        txt = v.get().strip() if v is not None else ""
        if not txt:
            return HD_DEFAULTS[name]
        if name == "Sensor_Type":
            return txt
        try:
            return float(txt)
        except ValueError:
            raise ValueError(f"{name}: '{txt}' is not a number")

    def read_device(self, driver, category, model):
        """Hot Disk: one TPS measurement (HotDiskDriver.measure, same call as the suite's Measure button)."""
        meas = driver.measure(sensor_type=self._ctrl("Sensor_Type"), measurement_time=self._ctrl("Measurement_Time_s"),
                              power=self._ctrl("Power_W"))
        if meas is None:
            raise RuntimeError("Hot Disk measurement failed")
        return {"measurement": meas}

    def read_once(self):
        """A TPS measurement takes the set measurement time (20 s by default): run it off the Tk thread, as the suite does."""
        if not self.driver or self._busy:
            return
        driver, cat, mod = self.driver, self.category, self.model
        self._busy = True
        self.read_btn.configure(state="disabled")
        self._set_status("Measuring...", None)

        def work():
            data, err = None, None
            try:
                data = self.read_device(driver, cat, mod)
            except Exception as e:
                err = e
            self._done.put((data, err))
        threading.Thread(target=work, daemon=True).start()
        self.after(50, self._poll_done)

    def _poll_done(self):
        # the worker hands its result over through a queue that the Tk thread polls (as the suite's ThreadSafeUI does):
        # widget.after() called from another thread is not reliable
        try:
            data, err = self._done.get_nowait()
        except queue.Empty:
            if self._busy:
                self.after(50, self._poll_done)
            return
        self._finished(data, err)

    def _finished(self, data, err):
        self._busy = False
        if self.driver is not None:
            self.read_btn.configure(state="normal")
        if err is not None:
            self._set_status(f"Read failed: {err}", False)
        elif not data:
            self._set_status("No data received", False)
        else:
            self._set_status("Measurement done", True)
            self._on_data(data)

    # ------------------------------------------------------------ fields
    def common_fields(self):
        return [
            Field("Technique", group="Identification"),
            Field("Manufacturer"),
            Field("Model"),
            Field("Method"),
            Field("Atmosphere"),
            Field("Heating_Rate_C_min", "Heating rate", "°C/min", "number", group="Conditions"),
            Field("Sample_Mass_mg", "Sample mass", "mg", "number"),
            Field("Quality", type="choice", choices=list(QUALITY)),
        ]

    def device_fields(self, category, model):
        tech = "Hot Disk" if category == HOTDISK else category
        out = []
        if category == HOTDISK:
            out += [Field("Sensor_Type", "Sensor", type="choice", choices=list(HD_SENSORS), group="Hot Disk settings"),
                    Field("Measurement_Time_s", "Measurement time", "s", "number"),
                    Field("Power_W", "Power", "W", "number")]
        for group, cols in GROUPS.get(tech, []):
            out += [Field(n, unit=u, type="number", group=group) for n, u in cols]
        if tech in ("Reaction",):
            out.append(Field("Safety_Violation", "Safety violation (reason)"))
        return out

    def map_reading(self, category, model, data):
        meas = data.get("measurement") if isinstance(data, dict) else None
        if meas is None:
            return {}, str(data)[:40]
        row = meas.to_dict()
        vals = {k: v for k, v in row.items() if k not in ("Timestamp", "Sample_ID")}
        k = row.get("TPS_Thermal_Conductivity_W_mK")
        live = f"k = {float(k):.4f} W/m·K" if k else "measured"
        return vals, live

    # ------------------------------------------------------------ file import
    def import_formats(self):
        # the suite's Import File dialog: "*.txt;*.csv;*.xls;*.xlsx;*.dat"
        return [("Thermal analysis files", "*.txt *.csv *.dat *.xls *.xlsx")]

    def import_file(self, path):
        meas = self.suite.ThermalParserFactory.parse_file(path)
        if meas is None:
            raise ValueError("The file could not be parsed by any of the suite's parsers")
        row = meas.to_dict()
        # show the fields of the technique that was found, as long as no instrument is connected
        cat = TECH_TO_CAT.get(meas.technique)
        if cat and cat != self.category and not self.driver and cat in self.categories():
            self.category_var.set(cat)
            self._on_category()
        for name in row:                                    # every column of the row stays in the next row
            if name not in self._seen and name not in ("Timestamp", "Sample_ID"):
                self._seen[name] = Field(name)
        if meas.sample_id and not self.sample_id_var.get().strip():
            self.sample_id_var.set(meas.sample_id)
        vals = {k: v for k, v in row.items() if k not in ("Timestamp", "Sample_ID")}
        return vals, f"Loaded {meas.sample_id} [{meas.technique}], {len(vals)} summary values"

    # ------------------------------------------------------------ the row
    def build_row(self, values):
        """Same columns as 'Send to table' in the full suite: ThermalMeasurement.to_dict()."""
        s = self.suite
        v = {k: x for k, x in values.items() if k not in CTRL}
        tech = str(v.get("Technique", "")).strip()
        if not tech and self.category:
            tech = "HotDisk" if self.category == HOTDISK else self.category
        m = s.ThermalMeasurement(
            timestamp=datetime.now(), sample_id=str(v.get("Sample_ID", "")), technique=tech,
            manufacturer=str(v.get("Manufacturer", "")), model=str(v.get("Model", "")),
            method_name=str(v.get("Method", "")), atmosphere=str(v.get("Atmosphere", "")) or "N2",
            quality_flag=str(v.get("Quality", "")) or "good")
        extra = {}
        for k, x in v.items():
            if k in COLUMN_ATTR:
                attr, _ = COLUMN_ATTR[k]
                try:
                    setattr(m, attr, float(x))
                except (TypeError, ValueError):
                    pass
            elif k == "Safety_Violation":
                m.safety_violation, m.violation_reason = True, str(x)
            elif k not in ("Sample_ID", "Technique", "Manufacturer", "Model", "Method", "Atmosphere", "Quality"):
                extra[k] = x                                # Notes and anything imported from a file
        row = m.to_dict()
        for k, x in extra.items():
            if k not in row and x not in ("", None):
                row[k] = x
        row.setdefault("Notes", "")
        return {k: ("" if x is None else x if isinstance(x, str) else str(x)) for k, x in row.items()}
