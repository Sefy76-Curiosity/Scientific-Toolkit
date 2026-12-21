import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hwpanel_helper import make_panel, FakeDriver, Check
import tkinter as tk
from datetime import datetime
from tkinter import messagebox
messagebox.showerror = lambda *a, **k: None
messagebox.showwarning = lambda *a, **k: None
messagebox.askyesno = lambda *a, **k: True
check = Check()
r = tk.Tk()
p, mod, hub, opened = make_panel("meteorology_environmental_unified_suite", "meteorology", r)


class Fake(FakeDriver):
    """connect() / read_live_data() / disconnect() like the suite's station drivers."""
    def __init__(self, **meas):
        super().__init__()
        self.meas, self.last_api_call = meas, 0

    def read_live_data(self):
        return mod.EnvironmentalMeasurement(timestamp=datetime.now(), station_id="ST-1", station_name="Fake station",
                                            device_type="WeatherStation", manufacturer="Davis", model="Vantage Pro2",
                                            **self.meas)


cats = p.categories()
check("6 categories with a driver", cats == ["Davis", "Ambient Weather", "Ecowitt", "Fine Offset", "Oregon Scientific", "WeatherFlow"])
check("models from the suite's list", p.models("Davis") == ["Vantage Pro2", "Vantage Vue", "Envoy8X"] and len(p.models("Ecowitt")) == 4)
check("models without a driver not offered", not any("Apogee" in c or "METAR" in c for c in cats))
check("Davis serial", p.connection("Davis", "Vantage Pro2")["kind"] == "serial")
check("Ecowitt network host", p.connection("Ecowitt", "HP2551")["label"] == "Host / IP")
check("Fine Offset usb", p.connection("Fine Offset", "WH3080")["kind"] == "usb")
check("no file import", p.import_formats() == [] and p.file_box is None)

check("Davis fields", list(p._boxes) == [n for n in p._names("Davis", "Vantage Pro2")] and "soil_moisture_pct" not in p._boxes)
p.category_var.set("Fine Offset"); p._on_category()
check("WH1080 has no soil", "soil_moisture_pct" not in p._boxes)
p.model_var.set("WH3080"); p._on_model()
check("WH3080 has soil, fields change with device", "soil_moisture_pct" in p._boxes and "uv_index" not in p._boxes)
p.category_var.set("Ecowitt"); p._on_category()
p.model_var.set("Ecowitt WH57 Lightning".split(" ", 1)[1]); p._on_model()
check("WH57 has lightning", "lightning_strike_count" in p._boxes and "soil_moisture_pct" not in p._boxes)
p.model_var.set("GW1000/GW1100"); p._on_model()
check("GW1000 has soil", "soil_moisture_pct" in p._boxes)
p.category_var.set("WeatherFlow"); p._on_category()
p.model_var.set("Sky"); p._on_model()
check("Sky: wind + solar", "wind_gust_ms" in p._boxes and "solar_radiation_w_m2" in p._boxes and "temperature_c" not in p._boxes)

# connect + read with a fake driver; the right model name reaches the driver
seen = {}
def mk(**meas):
    class D(Fake):
        def __init__(self, **k):
            seen.update(k); super().__init__(**meas)
    return D
mod.EcowittDriver = mk(temperature_c=21.34, relative_humidity_pct=48.0, pressure_hpa=1013.2, soil_moisture_pct=33.0)
p.category_var.set("Ecowitt"); p._on_category()
p.model_var.set("GW1000/GW1100"); p._on_model()
p.param_var.set("192.168.1.5")
p.connect_device()
check("connected", p.driver is not None and str(p.read_btn.cget("state")) == "normal")
check("short model and host passed", seen == {"host": "192.168.1.5", "model": "GW1000"})
p.read_once()
check("temperature filled", p.values["temperature_c"].get() == "21.34" and p.values["soil_moisture_pct"].get() == "33")
check("station id filled", p.values["Station_ID"].get() == "ST-1")
check("live text", "21.3 °C" in p.live_var.get() and "48 %" in p.live_var.get())

# row = EnvironmentalMeasurement.to_dict() columns
p.sample_id_var.set("M001"); p.values["Location"].set("greenhouse")
check("row added", p.commit() is True and len(hub.rows) == 1)
row = hub.rows[0]
ref = mod.EnvironmentalMeasurement(timestamp=datetime.now(), station_id="x", temperature_c=1.0, relative_humidity_pct=50.0,
                                   pressure_hpa=1000.0, soil_moisture_pct=1.0).calculate_derived_metrics().to_dict()
for k in ("Timestamp", "Station_ID", "Station_Name", "Location", "Device", "temperature_c", "relative_humidity_pct",
          "pressure_hpa", "soil_moisture_pct", "dew_point_c", "Quality", "Sample_ID"):
    check(f"row has {k}", k in row)
check("row keys are the suite's keys (plus Sample_ID)", set(ref) - set(row) <= {"timestamp"} or set(ref) <= set(row) | {"Sample_ID"})
check("location kept", row["Location"] == "greenhouse")
check("temperature formatted like the suite", row["temperature_c"] == "21.34")
check("device text", row["Device"] == "Davis Vantage Pro2" or row["Device"].endswith("Vantage Pro2"))
check("all values are text", all(isinstance(v, str) for v in row.values()))
p.disconnect_device()
check("disconnect", p.driver is None)

# lightning count is an integer column
mod.WeatherFlowDriver = mk(lightning_strike_count=3, lightning_distance_km=12.0, wind_speed_ms=2.5)
p.category_var.set("WeatherFlow"); p._on_category(); p.model_var.set("Tempest"); p._on_model()
p.param_var.set("50222"); p.connect_device(); p.read_once()
check("weatherflow port is int", seen.get("port") == 50222)
p.sample_id_var.set("M002"); p.commit()
check("lightning count integer text", hub.rows[1]["lightning_strike_count"] == "3")
p.disconnect_device()
p.param_var.set("abc"); p.connect_device()
check("bad UDP port reported", p.driver is None and "number" in p.status_var.get())

# Ambient: keys parsed, rate limit explained, not slept
mod.AmbientWeatherDriver = mk(temperature_c=10.0)
p.category_var.set("Ambient Weather"); p._on_category()
p.param_var.set("k1:k2"); p.connect_device()
check("ambient keys split", seen.get("api_key") == "k1" and seen.get("app_key") == "k2")
import time
p.driver.last_api_call = time.time()
p.read_once()
check("ambient rate limit reported", "one request a minute" in p.status_var.get())
p.disconnect_device()

# failed connect (missing library etc.) is reported, not raised
class Bad(FakeDriver):
    def __init__(self, **k):
        super().__init__(ok=False, msg="pywws not installed - run: pip install pywws")
mod.DavisWeatherStationDriver = Bad
p.category_var.set("Davis"); p._on_category(); p.connect_device()
check("failed connect leaves it disconnected with the message", p.driver is None and "pywws" in p.status_var.get())

p.full_btn.invoke()
check("Open Full Suite calls the suite", opened == [1])
r.destroy()
check.finish()
