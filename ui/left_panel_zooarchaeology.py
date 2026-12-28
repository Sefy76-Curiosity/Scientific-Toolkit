"""
Left panel of the Zooarchaeology hardware suite (plugins/hardware/zooarchaeology_unified_suite.py).

Reference implementation of ui/left_panel_hw.SuitePanelBase: it uses the suite's own DEVICE_CATEGORIES, DeviceFactory,
drivers, file drivers, MEASUREMENT_CODES and BoneMeasurement, so a row made here has exactly the columns that
"Send to table" in the full suite makes.

  Digital Calipers      reading -> the von den Driesch measurement you pick (GL by default)
  Precision Balances    reading -> Weight_g
  RTK GNSS              reading -> Latitude, Longitude, Altitude_m, GPS_Quality, GPS_HDOP
  Digital Microscopes   camera id; the frame is kept as the last picture (Image box takes a file path)
  File import           FTIR spectra (OPUS, OMNIC, PerkinElmer, JCAMP-DX, CSV ...) -> spectrum + FTIR indices go into the next row
"""
import inspect
import json
import time
from datetime import datetime
from pathlib import Path

from ui.left_panel_hw import Field, SuitePanelBase

CHOOSE_CODE = "Measurement"            # the box that says which von den Driesch code a caliper reading goes into


class Panel(SuitePanelBase):
    STEM = "zooarchaeology_unified_suite"

    # ------------------------------------------------------------ devices
    def _cats(self):
        return getattr(self.suite, "DEVICE_CATEGORIES", {})

    def categories(self):
        return list(self._cats().keys())

    def models(self, category):
        return [d["model"] for d in self._cats().get(category, {}).get("devices", [])]

    def _device(self, category, model):
        for d in self._cats().get(category, {}).get("devices", []):
            if d["model"] == model:
                return d
        return {}

    def connection(self, category, model):
        if category == "Digital Microscopes (UVC)":
            return {"kind": "camera", "label": "Camera id"}
        if "Mitutoyo" in (model or ""):          # IT-007R / U-WAVE-R are serial
            return {"kind": "net", "label": "COM port"}
        conns = [c.lower() for c in self._device(category, model).get("connection", [])]
        if "bluetooth serial port" in conns:
            return {"kind": "serial", "label": "Bluetooth COM port"}
        if any("bluetooth" in c for c in conns):
            return {"kind": "ble", "label": "Bluetooth address"}
        if "usb hid" in conns:
            return {"kind": "none", "label": ""}
        return {"kind": "serial", "label": "Port"}

    def open_device(self, category, model, param):
        s = self.suite
        params = {"ui_scheduler": self.scheduler, "port": param or None}
        if category == "Digital Microscopes (UVC)":
            params["camera_id"] = param or 0
        driver = s.DeviceFactory.create_driver(category, model, params)
        if driver is None:
            raise RuntimeError(f"No driver for {model}")
        # Bluetooth drivers need the address as an argument; the others take the port from the constructor
        sig = inspect.signature(driver.connect)
        needs_arg = any(p.default is inspect.Parameter.empty and p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)
                        for p in sig.parameters.values())
        ok, msg = driver.connect(param) if needs_arg else driver.connect()
        if not ok:
            raise RuntimeError(msg)
        return driver, msg

    def read_device(self, driver, category, model):
        data = driver.read() if hasattr(driver, "read") else None
        if category == "Digital Microscopes (UVC)" and getattr(driver, "last_frame", None) is not None:
            data = dict(data or {}, frame=True)
        return data

    # ------------------------------------------------------------ fields
    def _codes(self):
        return getattr(self.suite, "MEASUREMENT_CODES", {})

    def common_fields(self):
        s = self.suite
        return [
            Field("Site", group="Context"),
            Field("Context"),
            Field("Bag"),
            Field("Taxon", type="choice", choices=list(getattr(s, "TAXA", [])), group="Identification"),
            Field("Element", type="choice", choices=list(getattr(s, "ELEMENTS", []))),
            Field("Side", type="choice", choices=list(getattr(s, "SIDES", []))),
            Field("Portion"),
            Field("Fusion", type="choice", choices=list(getattr(s, "FUSION_STAGES", {}).keys()), group="Age"),
            Field("Tooth_Eruption"),
            Field("Burning", group="Taphonomy"),
            Field("Gnawing"),
            Field("Cut_Marks", type="boolean"),
            Field("Butchery"),
            Field("NISP", type="number", group="Counts"),
        ]

    def device_fields(self, category, model):
        if category == "Digital Calipers":
            return [Field(CHOOSE_CODE, "Reading goes into", type="choice", choices=list(self._codes().keys()))] + \
                   [Field(c, f"{c}  {d}", "mm", "number", group="von den Driesch (mm)") for c, d in self._codes().items()]
        if category == "Precision Balances":
            return [Field("Weight_g", "Weight", "g", "number", group="Weight")]
        if category == "RTK GNSS":
            return [Field("Latitude", unit="deg", type="number", group="Position"),
                    Field("Longitude", unit="deg", type="number"),
                    Field("Altitude_m", "Altitude", "m", "number"),
                    Field("GPS_Quality", type="number"),
                    Field("GPS_HDOP", type="number")]
        if category == "Digital Microscopes (UVC)":
            return [Field("Image", "Picture file (path)", group="Picture")]
        return []

    def map_reading(self, category, model, data):
        if category == "Digital Calipers" and "value_mm" in data:
            code = self.values.get(CHOOSE_CODE).get().strip() if self.values.get(CHOOSE_CODE) else ""
            code = code if code in self._codes() else "GL"
            return {code: data["value_mm"]}, f"{data['value_mm']:.2f} mm → {code}"
        if category == "Precision Balances" and "value_g" in data:
            st = " (stable)" if data.get("stable") else ""
            return {"Weight_g": data["value_g"]}, f"{data['value_g']:.2f} g{st}"
        if category == "RTK GNSS" and "latitude" in data:
            return ({"Latitude": data.get("latitude"), "Longitude": data.get("longitude"),
                     "Altitude_m": data.get("altitude"), "GPS_Quality": data.get("quality"),
                     "GPS_HDOP": data.get("hdop")},
                    f"{data['latitude']:.5f}, {data['longitude']:.5f}")
        if category == "Digital Microscopes (UVC)":
            return {}, "frame captured" if data.get("frame") else "no frame"
        return {}, str(data)[:40]

    # ------------------------------------------------------------ file import (spectra)
    def import_formats(self):
        return [("Bruker OPUS", "*.0 *.1 *.2 *.3 *.4 *.5 *.6 *.7 *.8 *.9"), ("Thermo OMNIC", "*.spa *.spg"),
                ("PerkinElmer / Agilent", "*.sp *.prf *.asc"), ("Shimadzu / Jasco", "*.jws"),
                ("JCAMP-DX", "*.jdx *.dx"), ("CSV / Text", "*.csv *.txt *.dat")]

    def _file_driver(self, ext):
        s = self.suite
        if ext in {f".{i}" for i in range(10)}:
            return s.BrukerFTIRFileDriver(), "Bruker OPUS"
        if ext in {".spa", ".spg"}:
            return s.ThermoFTIRFileDriver(), "Thermo SPA"
        if ext in {".sp", ".prf"}:
            return s.PerkinElmerFTIRFileDriver(), "PerkinElmer"
        if ext in {".csv", ".txt", ".dat", ".asc"}:
            return s.CSVFTIRFileDriver(), "CSV"
        if ext in {".jdx", ".dx"}:
            return s.JCAMPFTIRFileDriver(), "JCAMP-DX"
        if ext == ".jws":
            return s.ShimadzuFTIRFileDriver(), "Shimadzu"
        return None, ""

    def import_file(self, path):
        ext = Path(path).suffix.lower()
        driver, source = self._file_driver(ext)
        if driver is None:
            raise ValueError(f"The extension {ext} is not supported here. Use Open Full Suite for other formats.")
        result = driver.import_file(path)
        if not result or "error" in result:
            raise ValueError((result or {}).get("error", "File could not be read"))
        wn, ab = result["wavenumbers"], result["intensities"]
        idx = self.suite.calculate_ftir_indices(wn, ab)
        idx["source"] = source
        self._spectrum = {"wavenumbers": wn, "intensities": ab, "indices": idx}
        # the spectrum is kept for the next row (as the full suite does); the indices are shown in the hint
        self.hint_var.set("FTIR " + ", ".join(f"{k}={v}" for k, v in idx.items() if k != "source")[:120])
        return {}, f"Loaded {Path(path).name} [{source}], {len(wn)} points. It goes into the next row."

    # ------------------------------------------------------------ the row
    def build_row(self, values):
        """Same columns as 'Send to table' in the full suite: BoneMeasurement.to_dict() plus its extra packages."""
        s = self.suite
        v = dict(values)
        codes = self._codes()
        meas = {}
        for c in list(codes):
            if c in v:
                try:
                    meas[c] = float(v.pop(c))
                except (TypeError, ValueError):
                    pass
        v.pop(CHOOSE_CODE, None)

        def flt(k):
            try:
                return float(v[k]) if k in v and v[k] != "" else None
            except (TypeError, ValueError):
                return None
        m = s.BoneMeasurement(
            timestamp=datetime.now(), sample_id=v.get("Sample_ID", ""),
            site=str(v.get("Site", "")), context=str(v.get("Context", "")), bag_number=str(v.get("Bag", "")),
            taxon=str(v.get("Taxon", "")), element=str(v.get("Element", "")), side=str(v.get("Side", "")),
            portion=str(v.get("Portion", "")), measurements=meas,
            fusion_stage=str(v.get("Fusion", "")), tooth_eruption=str(v.get("Tooth_Eruption", "")),
            burning=str(v.get("Burning", "")), gnawing=str(v.get("Gnawing", "")),
            cut_marks=str(v.get("Cut_Marks", "")).strip().lower() in ("yes", "y", "true", "1"),
            butchery_notes=str(v.get("Butchery", "")), weight_g=flt("Weight_g"),
            latitude=flt("Latitude"), longitude=flt("Longitude"), altitude=flt("Altitude_m"),
            gps_quality=int(flt("GPS_Quality")) if flt("GPS_Quality") is not None else None,
            gps_hdop=flt("GPS_HDOP"), image_path=str(v.get("Image", "")) or None,
            nisp_count=int(flt("NISP") or 1), notes=str(v.get("Notes", "")))
        spec = getattr(self, "_spectrum", None)
        if spec:
            m.ftir_wavenumbers, m.ftir_intensities, m.ftir_indices = spec["wavenumbers"], spec["intensities"], spec["indices"]
        row = m.to_dict()
        if spec:
            row["FTIR_Data"] = json.dumps({"wavenumbers": spec["wavenumbers"], "intensities": spec["intensities"],
                                           "indices": spec["indices"]})
            for k, val in spec["indices"].items():
                row[f"FTIR_{k}"] = str(val)
            self._spectrum = None
        if meas:
            row["Biometric_Data"] = json.dumps(meas)
            for c, val in meas.items():
                row[f"Meas_{c}"] = str(val)
        taph = {"burning": m.burning, "gnawing": m.gnawing, "cut_marks": m.cut_marks, "butchery_notes": m.butchery_notes,
                "weathering": ""}
        if any(taph.values()):
            row["Taphonomy_Data"] = json.dumps(taph)
        age = {"fusion_stage": m.fusion_stage, "tooth_eruption": m.tooth_eruption}
        if any(age.values()):
            row["Age_Data"] = json.dumps(age)
        row["NISP_Count"] = str(m.nisp_count)
        row["MNI_Contribution"] = str(m.mni_contribution)
        return {k: ("" if x is None else x if isinstance(x, str) else str(x)) for k, x in row.items()}
