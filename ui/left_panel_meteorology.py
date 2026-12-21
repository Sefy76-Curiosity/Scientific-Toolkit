"""
Left panel of the Meteorology & Environment hardware suite (plugins/hardware/meteorology_environmental_unified_suite.py).

Uses the suite's own device list (MeteorologyEnvironmentalSuitePlugin.all_devices), its six station drivers and
EnvironmentalMeasurement, so a row made here has exactly the columns that "Send to table" in the full suite makes
(EnvironmentalMeasurement.to_dict()).

Driven live (the suite has a driver for these, the same name matching as the suite's _connect_device, suite lines ~1927-1985):
  Davis            serial port                 (needs pywws)
  Ambient Weather  cloud API keys              (needs ambient-api; enter "API key:App key" or set AMBIENT_* env vars)
  Ecowitt          host / IP of the console    (needs pyecowitt)
  Fine Offset      serial port or HID          (HID needs hid)
  Oregon Scientific serial port
  WeatherFlow      UDP port (default 50222)
Not driven here: Apogee, Kipp & Zonen, Gill, Campbell, Bosch, Sensirion, Meteostat, METAR. The suite lists them but has no
driver for them ("Driver for ... not implemented" in _connect_device), so they are not offered; use Open Full Suite.
The suite has no instrument file format, so there is no file import.
Live streaming is a timer inside the suite window; the drivers have no streaming call, so only Read is offered.
"""
import re
import time
from datetime import datetime

from ui.left_panel_hw import Field, SuitePanelBase, default_scan_ports

# category (= the start of the device name in the suite's list) -> (driver class, connection)
FAMILIES = {
    "Davis": ("DavisWeatherStationDriver", {"kind": "serial", "label": "Port"}),
    "Ambient Weather": ("AmbientWeatherDriver", {"kind": "network", "label": "API key:App key"}),
    "Ecowitt": ("EcowittDriver", {"kind": "network", "label": "Host / IP"}),
    "Fine Offset": ("FineOffsetDriver", {"kind": "usb", "label": "Port or HID"}),
    "Oregon Scientific": ("OregonScientificDriver", {"kind": "serial", "label": "Port"}),
    "WeatherFlow": ("WeatherFlowDriver", {"kind": "network", "label": "UDP port"}),
}

# measurement columns of EnvironmentalMeasurement.to_dict(): (name, label, unit, python type)
M = {
    "temperature_c": ("Temperature", "°C", float),
    "relative_humidity_pct": ("Relative humidity", "%", float),
    "pressure_hpa": ("Pressure", "hPa", float),
    "wind_speed_ms": ("Wind speed", "m/s", float),
    "wind_gust_ms": ("Wind gust", "m/s", float),
    "wind_direction_deg": ("Wind direction", "deg", float),
    "rainfall_mm": ("Rainfall", "mm", float),
    "solar_radiation_w_m2": ("Solar radiation", "W/m2", float),
    "uv_index": ("UV index", "", float),
    "soil_moisture_pct": ("Soil moisture", "%", float),
    "soil_temperature_c": ("Soil temperature", "°C", float),
    "leaf_wetness_pct": ("Leaf wetness", "%", float),
    "lightning_strike_count": ("Lightning strikes", "", int),
    "lightning_distance_km": ("Lightning distance", "km", float),
}
CORE = ["temperature_c", "relative_humidity_pct", "pressure_hpa", "wind_speed_ms", "wind_direction_deg",
        "rainfall_mm", "solar_radiation_w_m2", "uv_index"]
LIGHTNING = ["lightning_strike_count", "lightning_distance_km"]
SOIL = ["soil_moisture_pct", "soil_temperature_c", "leaf_wetness_pct"]
LOCATIONS = ["outdoor", "indoor", "greenhouse"]       # suite line 1677


class Panel(SuitePanelBase):
    STEM = "meteorology_environmental_unified_suite"

    # ------------------------------------------------------------ devices
    def _all_devices(self):
        """The suite's own device list; it lives in the plugin object, so one is made (it only builds variables)."""
        if getattr(self, "_devices_cache", None) is None:
            try:
                self._devices_cache = list(self.suite.MeteorologyEnvironmentalSuitePlugin(self.app).all_devices)
            except Exception:
                self._devices_cache = []
        return self._devices_cache

    def categories(self):
        cats = []
        for d in self._all_devices():
            for fam in FAMILIES:
                if d.startswith(fam + " ") and fam not in cats:
                    cats.append(fam)
        return cats

    def models(self, category):
        return [d[len(category) + 1:] for d in self._all_devices() if d.startswith(category + " ")]

    def connection(self, category, model):
        return dict(FAMILIES[category][1])

    def scan_ports(self, kind):
        if kind == "usb":
            return default_scan_ports() + ["HID"]
        return super().scan_ports(kind)

    @staticmethod
    def _driver_model(category, model):
        # the suite passes the whole list entry as "model", which breaks its own checks (has_soil_sensors,
        # has_lightning, SOIL_CALIBRATION use the short names); the short name is passed here instead.
        if category == "Ecowitt":
            return re.split(r"[ /]", model)[0]              # "GW1000/GW1100" -> GW1000, "WH57 Lightning" -> WH57
        return model

    def open_device(self, category, model, param):
        s = self.suite
        cls = getattr(s, FAMILIES[category][0])
        m = self._driver_model(category, model)
        if category == "Davis":
            driver = cls(port=param or None, model=m)
        elif category == "Ambient Weather":
            api, _, app = param.partition(":")
            driver = cls(api_key=api.strip() or None, app_key=app.strip() or None)
        elif category == "Ecowitt":
            driver = cls(host=param or None, model=m)
        elif category == "Fine Offset":
            driver = cls(port=param or None, model=m)       # empty or "HID" -> HID, otherwise a serial port
        elif category == "Oregon Scientific":
            driver = cls(port=param or None, model=m)
        else:                                               # WeatherFlow
            try:
                port = int(param) if param else 50222
            except ValueError:
                raise ValueError("The UDP port must be a number (default 50222).")
            driver = cls(port=port, model=m)
        ok, msg = driver.connect()
        if not ok:
            try:
                driver.disconnect()
            except Exception:
                pass
            raise RuntimeError(msg or "Could not connect")
        self._ident = {}
        return driver, msg

    def read_device(self, driver, category, model):
        if category == "Ambient Weather":
            # the suite's driver sleeps up to 60 s between calls; do not freeze the window, say so instead
            wait = 60 - (time.time() - getattr(driver, "last_api_call", 0))
            if wait > 0:
                raise RuntimeError(f"Ambient Weather allows one request a minute. Wait {wait:.0f} s.")
        return driver.read_live_data()

    # ------------------------------------------------------------ fields
    def common_fields(self):
        return [Field("Station_ID", "Station ID", group="Station"),
                Field("Station_Name", "Station name"),
                Field("Location", type="choice", choices=list(LOCATIONS))]

    def _names(self, category, model):
        m = self._driver_model(category, model) if category and model else ""
        if category in ("Davis", "Ambient Weather"):
            return list(CORE)
        if category == "Ecowitt":                           # EcowittDriver: soil on GW1000/GW1100, lightning on WH57
            return CORE + (SOIL if m in ("GW1000", "GW1100") else []) + (LIGHTNING if m == "WH57" else [])
        if category == "Fine Offset":                       # HID packet: no solar / UV; soil on WH3080 / WH4000
            base = ["temperature_c", "relative_humidity_pct", "pressure_hpa", "wind_speed_ms", "wind_direction_deg",
                    "rainfall_mm"]
            return base + (["soil_moisture_pct", "soil_temperature_c"] if m in ("WH3080", "WH4000") else [])
        if category == "Oregon Scientific":
            return ["temperature_c", "relative_humidity_pct", "pressure_hpa", "wind_speed_ms", "wind_direction_deg",
                    "rainfall_mm", "soil_moisture_pct", "soil_temperature_c"]
        if category == "WeatherFlow":                       # _combine_data: Tempest = obs_st, Air = obs_air, Sky = obs_sky
            if m == "Air":
                return ["temperature_c", "relative_humidity_pct", "pressure_hpa"] + LIGHTNING
            if m == "Sky":
                return ["wind_speed_ms", "wind_gust_ms", "wind_direction_deg", "solar_radiation_w_m2", "uv_index"] + LIGHTNING
            return ["temperature_c", "relative_humidity_pct", "pressure_hpa", "wind_speed_ms", "wind_gust_ms",
                    "wind_direction_deg"] + LIGHTNING
        return []

    def device_fields(self, category, model):
        return [Field(n, M[n][0], M[n][1], "number", group="Measurements") for n in self._names(category, model)]

    def map_reading(self, category, model, data):
        vals = {n: getattr(data, n, None) for n in self._names(category, model)}
        vals["Station_ID"] = getattr(data, "station_id", "") or ""
        vals["Station_Name"] = getattr(data, "station_name", "") or ""
        self._ident = {"model": getattr(data, "model", ""), "manufacturer": getattr(data, "manufacturer", ""),
                       "device_type": getattr(data, "device_type", "")}
        parts = []
        for n, fmt in (("temperature_c", "{:.1f} °C"), ("relative_humidity_pct", "{:.0f} %"),
                       ("pressure_hpa", "{:.0f} hPa"), ("wind_speed_ms", "{:.1f} m/s")):
            if vals.get(n) is not None:
                parts.append(fmt.format(vals[n]))
        if not parts:
            parts = [f"{n.split('_')[0]} {vals[n]:.4g}" for n in vals if isinstance(vals.get(n), (int, float))][:3]
        return vals, "  ".join(parts) or "no values"

    # ------------------------------------------------------------ the row
    def build_row(self, values):
        """Same columns as 'Send to table' in the full suite: EnvironmentalMeasurement.to_dict()."""
        s = self.suite
        v = dict(values)
        ident = getattr(self, "_ident", {}) or {}
        cat = self.category or ""
        kw = {}
        for n, (_, _, typ) in M.items():
            if n in v and v[n] != "":
                try:
                    kw[n] = int(round(float(v[n]))) if typ is int else float(v[n])
                except (TypeError, ValueError):
                    pass
        model = ident.get("model") or (self._driver_model(cat, self.model) if cat and self.model else "")
        manuf = ident.get("manufacturer") or cat
        meas = s.EnvironmentalMeasurement(
            timestamp=datetime.now(), station_id=str(v.get("Station_ID", "")),
            station_name=str(v.get("Station_Name", "")) or f"{manuf} {model}".strip(),
            device_type=ident.get("device_type") or "WeatherStation", manufacturer=manuf, model=model,
            location=str(v.get("Location", "")) or "outdoor", **kw)
        # the drivers always finish a reading with this; it needs a humidity above 0 for the dew point
        if meas.relative_humidity_pct is None or meas.relative_humidity_pct > 0:
            meas.calculate_derived_metrics()
        row = meas.to_dict()
        row["Sample_ID"] = v.get("Sample_ID", "")
        if v.get("Notes"):
            row["Notes"] = v["Notes"]
        return {k: "" if x is None else str(x) for k, x in row.items()}
