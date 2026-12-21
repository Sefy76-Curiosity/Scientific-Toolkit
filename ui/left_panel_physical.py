"""
Left panel of the Physical Properties hardware suite (plugins/hardware/physical_properties_unified_suite.py).

Uses the suite's own drivers, GranulometerParser, MagSusInterpreter, SoilTextureClassifier, PhysicalMeasurement and
collect_data(), so a row made here has the columns that "Send to table" in the full suite makes.

  Magnetic Susceptibility   AGICO / Bartington / ZH / Terraplus / Generic serial; reading 'k' -> MagSus_SI_x10-5 (+ instrument,
                            frequency, field, temperature when the driver gives them); interpretation is added to the row
  Digital Calipers          Mitutoyo Digimatic (USB HID), Generic USB HID, Bluetooth; reading value_mm -> the dimension
                            you pick (Thickness_mm by default, like the full suite)
  Granulometer              no live driver in the suite: file import only (CSV / Excel / TXT, via GranulometerParser);
                            USDA texture and Folk class are computed into the row
Not driven from here (logic only inside the suite window): the TEST button of each driver, the USDA triangle plot.
"""
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

from ui.left_panel_hw import Field, SuitePanelBase

MAGSUS = "Magnetic Susceptibility"
CALIPER = "Digital Calipers"
GRANULO = "Granulometer (file import)"
TARGET = "Reading_goes_into"       # which dimension a caliper reading goes into (not a column)

# Names as in the suite's combo boxes (physical_properties_unified_suite.py, _create_magsus_panel / _create_dimensions_panel)
MAGSUS_DRIVERS = [("AGICO Kappabridge", "AGICOKappabridgeDriver"),
                  ("Bartington MS2/MS3", "BartingtonMS2Driver"),
                  ("ZH Instruments SM-20/30", "ZHInstrumentsDriver"),
                  ("Terraplus KT-10/20", "TerraplusKTDriver"),
                  ("Generic Serial", "GenericSerialMagSusDriver")]
CALIPER_DRIVERS = [("Mitutoyo Digimatic", "MitutoyoDigimaticDriver"),
                   ("Generic USB HID", "GenericHIDCaliperDriver"),
                   ("Bluetooth Caliper", "BluetoothCaliperDriver")]
DIMENSIONS = ["Thickness_mm", "Diameter_mm", "Height_mm", "Width_mm", "Length_mm"]


class Panel(SuitePanelBase):
    STEM = "physical_properties_unified_suite"

    # ------------------------------------------------------------ devices
    def categories(self):
        return [MAGSUS, CALIPER, GRANULO]

    def _granulometers(self):
        sig = getattr(self.suite.GranulometerParser, "INSTRUMENT_SIGNATURES", {})
        return [k.capitalize() for k in sig] + ["Generic"]       # the names GranulometerParser.detect_instrument returns

    def models(self, category):
        if category == MAGSUS:
            return [m for m, _ in MAGSUS_DRIVERS]
        if category == CALIPER:
            return [m for m, _ in CALIPER_DRIVERS]
        if category == GRANULO:
            return self._granulometers()
        return []

    def connection(self, category, model):
        if category == MAGSUS:
            return {"kind": "serial", "label": "Serial port"}
        # HID calipers are found by vendor id, the Bluetooth caliper scans by name: neither takes a port
        return {"kind": "none", "label": ""}

    def open_device(self, category, model, param):
        s = self.suite
        if category == GRANULO:
            raise RuntimeError("Granulometers have no live driver in this suite. Use File import.")
        table = MAGSUS_DRIVERS if category == MAGSUS else CALIPER_DRIVERS
        cls_name = dict(table).get(model)
        if not cls_name or not hasattr(s, cls_name):
            raise RuntimeError(f"No driver for {model}")
        if category == MAGSUS:
            if not param:
                raise ValueError("Choose a serial port first (Scan).")
            driver = getattr(s, cls_name)(param, self.scheduler)
        else:
            driver = getattr(s, cls_name)(self.scheduler)
        ok, msg = driver.connect()
        if not ok:
            raise RuntimeError(msg)             # includes "pyserial / hidapi / bleak / tdmagsus not installed"
        return driver, msg

    def read_device(self, driver, category, model):
        if category == MAGSUS and hasattr(driver, "read_with_retry"):
            return driver.read_with_retry()     # what the suite's READ button calls
        return driver.read()

    # ------------------------------------------------------------ fields
    def common_fields(self):
        return [Field("Location", group="Context"), Field("Depth_cm", "Depth", "cm", "number"), Field("Project")]

    def device_fields(self, category, model):
        if category == MAGSUS:
            return [Field("MagSus_SI_x10-5", "Susceptibility", "x10^-5 SI", "number", group="Magnetic susceptibility"),
                    Field("MagSus_Instrument", "Instrument"),
                    Field("MagSus_Frequency", "Frequency"),
                    Field("MagSus_Field_mT", "Field", "mT", "number"),
                    Field("MagSus_Temp_C", "Temperature", "C", "number")]
        if category == CALIPER:
            return [Field(TARGET, "Reading goes into", type="choice", choices=list(DIMENSIONS), group="Dimensions"),
                    Field("Thickness_mm", "Thickness", "mm", "number"), Field("Diameter_mm", "Diameter", "mm", "number"),
                    Field("Height_mm", "Height", "mm", "number"), Field("Width_mm", "Width", "mm", "number"),
                    Field("Length_mm", "Length", "mm", "number"), Field("Caliper")]
        if category == GRANULO:
            return [Field("Sand_%", "Sand", "%", "number", group="Grain size"), Field("Silt_%", "Silt", "%", "number"),
                    Field("Clay_%", "Clay", "%", "number"), Field("Gravel_%", "Gravel", "%", "number"),
                    Field("Granulometer", type="choice", choices=self._granulometers())]
        return []

    def _classify(self, v):
        """USDA texture and Folk class from sand/silt/clay/gravel, as the suite's _classify_texture does."""
        def f(k):
            try:
                return float(v[k]) if v.get(k) not in (None, "") else None
            except (TypeError, ValueError):
                return None
        sand, silt, clay, gravel = f("Sand_%"), f("Silt_%"), f("Clay_%"), f("Gravel_%") or 0
        if sand and silt and clay:
            u = self.suite.SoilTextureClassifier.classify(sand, silt, clay)
            folk = self.suite.SoilTextureClassifier.folk_classify(gravel, sand, silt + clay)
            return u["texture"], u["confidence"], folk
        return None, None, None

    def map_reading(self, category, model, data):
        if category == MAGSUS and "k" in data:
            k = data["k"]
            out = {"MagSus_SI_x10-5": k, "MagSus_Instrument": data.get("instrument"),
                   "MagSus_Frequency": data.get("frequency"), "MagSus_Field_mT": data.get("field"),
                   "MagSus_Temp_C": data.get("temperature")}
            interp = self.suite.MagSusInterpreter.interpret(k)
            return out, f"{k:.1f} x10^-5 SI  {interp['category']}"
        if category == CALIPER and "value_mm" in data:
            tv = self.values.get(TARGET)
            target = tv.get().strip() if tv is not None else ""
            target = target if target in DIMENSIONS else "Thickness_mm"      # the suite's default when no box has focus
            return {target: data["value_mm"], "Caliper": data.get("instrument")}, f"{data['value_mm']:.2f} mm -> {target}"
        return {}, str(data)[:40]

    # ------------------------------------------------------------ file import (granulometer)
    def import_formats(self):
        return [("Granulometer files", "*.csv *.xls *.xlsx *.txt"), ("CSV", "*.csv"), ("Excel", "*.xls *.xlsx"),
                ("Text", "*.txt")]

    def import_file(self, path):
        sand, silt, clay, meta = self.suite.GranulometerParser.parse_file(str(path))
        if meta.get("error"):
            raise ValueError(meta["error"])
        if sand is None and silt is None and clay is None:
            raise ValueError("No sand / silt / clay values found in this file. Use Open Full Suite or type them in.")
        vals = {"Sand_%": sand, "Silt_%": silt, "Clay_%": clay, "Granulometer": meta.get("instrument") or "CSV Import"}
        tex, _, folk = self._classify({"Sand_%": sand, "Silt_%": silt, "Clay_%": clay})
        extra = f" USDA {tex}, Folk {folk}." if tex else ""
        return vals, f"Loaded {Path(path).name} [{vals['Granulometer']}].{extra}"

    # ------------------------------------------------------------ the row
    def build_row(self, values):
        """Same columns as 'Send to table' in the full suite: PhysicalMeasurement.to_dict() through collect_data()."""
        s = self.suite
        v = dict(values)
        v.pop(TARGET, None)

        def flt(k):
            try:
                return float(v[k]) if v.get(k) not in (None, "") else None
            except (TypeError, ValueError):
                return None

        def txt(k):
            return str(v[k]) if v.get(k) not in (None, "") else None
        k = flt("MagSus_SI_x10-5")
        interp = s.MagSusInterpreter.interpret(k) if k else None
        tex, conf, folk = self._classify(v)
        m = s.PhysicalMeasurement(
            timestamp=datetime.now(), sample_id=str(v.get("Sample_ID", "")), location=txt("Location"),
            depth_cm=flt("Depth_cm"), project=txt("Project"),
            magsus_k=k, magsus_instrument=txt("MagSus_Instrument"), magsus_frequency=txt("MagSus_Frequency"),
            magsus_field=flt("MagSus_Field_mT"), magsus_temp=flt("MagSus_Temp_C"),
            magsus_interpretation=interp["description"] if interp else None,
            magsus_mineralogy=list(interp["mineralogy"]) if interp else [],
            magsus_confidence=interp["confidence"] if interp else None,
            sand_pct=flt("Sand_%"), silt_pct=flt("Silt_%"), clay_pct=flt("Clay_%"), gravel_pct=flt("Gravel_%"),
            granulometer_model=txt("Granulometer"), usda_texture=tex, usda_confidence=conf, folk_class=folk,
            thickness_mm=flt("Thickness_mm"), diameter_mm=flt("Diameter_mm"), height_mm=flt("Height_mm"),
            width_mm=flt("Width_mm"), length_mm=flt("Length_mm"), caliper_model=txt("Caliper"), notes=txt("Notes"))
        # collect_data only reads self.measurements, so the suite's own function is called without opening its window
        rows = s.PhysicalPropertiesUnifiedSuitePlugin.collect_data(SimpleNamespace(measurements=[m]))
        return {key: ("" if x is None else x if isinstance(x, str) else str(x)) for key, x in rows[0].items()}
