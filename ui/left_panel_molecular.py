"""
Left panel of the Molecular Biology & Lab hardware suite (plugins/hardware/molecular_biology_unified_suite.py).

Built on ui/left_panel_hw.SuitePanelBase. The device table is the suite's own device_categories: it is filled by
MolecularBiologyUnifiedSuitePlugin._init_ui_vars (~2474), which needs no window, so it is called on an instance made
without __init__. Drivers and LabAutomationMeasurement are the suite's own, so a row made here has exactly the columns
of "Send to Table" in the full suite (LabAutomationMeasurement.to_dict).

This suite is a lab-automation suite: its drivers COMMAND devices (aspirate, start pump, move stage ...) and have no
read() method. "Read" therefore asks the device what it can report:
    Liquid handlers   identity / state of the driver (model, serial, firmware)       -> live text only
    Masterflex        speed in RPM                                                    -> live text only
    Agrowtek          speed and on/off of each pump                                   -> live text only
    Agilent VSpin     status: running, rpm, time left, lid                            -> Speed_rpm
    Brooks PF400      position (controller units, the suite never logs it)            -> live text only
    Stages            ASI, Prior, Marzhauser, Micro-Manager position                  -> X_um, Y_um, Z_um
    Filter wheels     Sutter position / status, Prior filter                          -> live text only
    CoolLED           intensity of each channel, temperature, hours                   -> live text only
    Micro-Manager     exposure, XY and Z position                                     -> Exposure_ms, X_um, Y_um, Z_um
Motion and dispensing commands, snapping/saving images, live view and protocol sequences are logic inside the full
suite window's callbacks and are left to "Open Full Suite". There is no instrument file format in this suite.
"""
from datetime import datetime

from ui.left_panel_hw import Field, SuitePanelBase

SIMULATE = "simulate"


def device_type(model):
    """Same name matching as _connect_device in the suite (molecular_biology_unified_suite.py ~3140-3225)."""
    if model.startswith("Opentrons"):
        return "opentrons"
    if "Hamilton" in model:
        return "hamilton"
    if "Tecan" in model:
        return "tecan"
    if "Masterflex" in model:
        return "masterflex"
    if "Agrowtek" in model:
        return "agrowtek"
    if "VSpin" in model:
        return "vspin"
    if "PreciseFlex" in model:
        return "brooks"
    if "ASI" in model:
        return "asi"
    if "Prior" in model and ("ProScan" in model or "NanoScan" in model):
        return "prior_stage"
    if "Märzhäuser" in model or "Marzhauser" in model:
        return "marzhauser"
    if "Sutter" in model:
        return "sutter"
    if "Prior Filter" in model:
        return "prior_filter"
    if "Ludl" in model:
        return "ludl"
    if "CoolLED" in model:
        return "cooled"
    if "Micro-Manager" in model:
        return "mmcore"
    return ""


class Panel(SuitePanelBase):
    STEM = "molecular_biology_unified_suite"

    # ------------------------------------------------------------ devices
    def _table(self):
        if not hasattr(self, "_tbl"):
            plugin = self.suite.MolecularBiologyUnifiedSuitePlugin.__new__(self.suite.MolecularBiologyUnifiedSuitePlugin)
            plugin._init_ui_vars()
            self._tbl = plugin.device_categories
        return self._tbl

    def categories(self):
        return list(self._table())

    def models(self, category):
        return list(self._table().get(category, []))

    def connection(self, category, model):
        t = device_type(model or "")
        if t == "opentrons":
            return {"kind": "network", "label": "IP address (or 'simulate')"}
        if t in ("hamilton", "tecan"):
            return {"kind": "serial", "label": "Port (or 'simulate')"}
        if t == "brooks":
            return {"kind": "network", "label": "IP address"}
        if t == "mmcore":
            return {"kind": "file", "label": "Micro-Manager config file (optional)"}
        return {"kind": "serial", "label": "Port"}

    def scan_ports(self, kind):
        ports = super().scan_ports(kind)
        if kind == "serial" and device_type(self.model or "") in ("hamilton", "tecan"):
            ports = ports + [SIMULATE]
        if kind == "network" and device_type(self.model or "") == "opentrons":
            ports = [SIMULATE]
        return ports

    def open_device(self, category, model, param):
        s = self.suite
        t = device_type(model)
        param = (param or "").strip()
        sim = param.lower() in ("sim", SIMULATE)
        port = None if sim else (param or None)
        # Same constructors as _connect_device in the suite. The suite's "Simulate" tick box is replaced by typing
        # 'simulate' in the address box (liquid handlers only).
        if t == "opentrons":
            d = s.OpentronsDriver(host=None if sim else (param or "localhost"), simulate=sim)
        elif t == "hamilton":
            d = s.HamiltonDriver(port=port, simulate=sim)
        elif t == "tecan":
            d = s.TecanDriver(port=port, simulate=sim)
        elif t == "masterflex":
            d = s.MasterflexDriver(port=port)
        elif t == "agrowtek":
            d = s.AgrowtekDriver(port=port)
        elif t == "vspin":
            d = s.AgilentVSpinDriver(port=port)
        elif t == "brooks":
            d = s.BrooksPreciseFlexDriver(ip=param or "192.168.1.100")
        elif t == "asi":
            d = s.ASIStageDriver(port=port)
        elif t == "prior_stage":
            d = s.PriorStageDriver(port=port)
        elif t == "marzhauser":
            d = s.MarzhauserStageDriver(port=port)
        elif t == "sutter":
            d = s.SutterFilterWheelDriver(port=port)
        elif t == "prior_filter":
            d = s.PriorFilterWheelDriver(port=port)
        elif t == "ludl":
            d = s.LudlFilterWheelDriver(port=port)
        elif t == "cooled":
            d = s.CoolLEDDriver(port=port)
        elif t == "mmcore":
            import os
            d = s.PyMMCoreDriver(config_file=param if param and os.path.exists(param) else None)
        else:
            raise RuntimeError(f"No driver for {model}")
        ok, msg = d.connect()
        if not ok:
            raise RuntimeError(msg or f"Could not connect to {model}")
        if t == "hamilton" and not sim and hasattr(d, "setup"):
            d.setup()                                  # as the suite does for a real Hamilton
        self._dtype = t
        return d, msg

    # ------------------------------------------------------------ reading
    def read_device(self, driver, category, model):
        t = device_type(model)
        if t in ("opentrons", "hamilton", "tecan"):
            st = driver.get_status() if hasattr(driver, "get_status") else {}
            return {"kind": "liquid", "model": st.get("model") or getattr(driver, "model", ""),
                    "serial": st.get("serial") or getattr(driver, "serial", ""),
                    "firmware": st.get("firmware") or getattr(driver, "firmware", ""),
                    "connected": bool(getattr(driver, "connected", False))}
        if t == "masterflex":
            return {"kind": "masterflex", "rpm": driver.get_speed()}
        if t == "agrowtek":
            pumps = {}
            for i in range(1, int(getattr(driver, "num_pumps", 4)) + 1):
                st = driver.get_pump_status(i)
                if st:
                    pumps[i] = st
            return {"kind": "agrowtek", "pumps": pumps} if pumps else None
        if t == "vspin":
            st = driver.get_status()
            return dict(st, kind="vspin") if st else None
        if t == "brooks":
            return {"kind": "brooks", "position": list(driver.get_position())}
        if t == "asi":
            pos = driver.get_position()
            return {"kind": "stage", "X": pos.get("X"), "Y": pos.get("Y"), "Z": pos.get("Z")}
        if t == "prior_stage":
            x, y, z = driver.get_position()
            return {"kind": "stage", "X": x, "Y": y, "Z": z}
        if t == "marzhauser":
            pos = driver.get_position()
            return {"kind": "stage", "X": pos.get("X"), "Y": pos.get("Y"), "Z": pos.get("Z")} if pos else None
        if t == "sutter":
            st = driver.get_status()
            return dict(st, kind="sutter") if st else None
        if t == "prior_filter":
            return {"kind": "prior_filter", "filter": driver.get_filter()}
        if t == "ludl":
            return {"kind": "ludl"}          # the Ludl driver has no read-back command
        if t == "cooled":
            n = int(getattr(driver, "channels", 4))
            return {"kind": "cooled", "intensity": {i: driver.get_intensity(i) for i in range(1, n + 1)},
                    "temperature": driver.get_temperature(), "hours": driver.get_hours()}
        if t == "mmcore":
            x, y = driver.get_xy_position()
            return {"kind": "mmcore", "exposure": driver.get_exposure(), "X": x, "Y": y, "Z": driver.get_z_position()}
        return None

    # ------------------------------------------------------------ fields
    def common_fields(self):
        # the columns Protocol, Step, Success, Error of LabAutomationMeasurement.to_dict
        return [Field("Protocol", group="Step"), Field("Step"),
                Field("Success", type="boolean"), Field("Error")]

    def device_fields(self, category, model):
        if category == "Liquid Handling":
            return [Field("Volume_uL", "Volume", "µL", "number", group="Liquid handling"),
                    Field("Source"), Field("Destination")]
        if category == "Peristaltic Pumps":
            return [Field("FlowRate_mL_min", "Flow rate", "mL/min", "number", group="Pump"),
                    Field("Duration_sec", "Duration", "s", "number")]
        if category == "Centrifuges":
            return [Field("Speed_rpm", "Speed", "rpm", "number", group="Centrifuge")]
        if category == "Microscope Stages":
            return [Field("X_um", "X", "µm", "number", group="Position"), Field("Y_um", "Y", "µm", "number"),
                    Field("Z_um", "Z", "µm", "number")]
        if category in ("Filter Wheels & Shutters", "Light Sources"):
            return [Field("Channel", group="Imaging")]
        if category == "Micro-Manager Imaging":
            return [Field("Channel", group="Imaging"), Field("Exposure_ms", "Exposure", "ms", "number"),
                    Field("X_um", "X", "µm", "number", group="Position"), Field("Y_um", "Y", "µm", "number"),
                    Field("Z_um", "Z", "µm", "number")]
        return []                              # robotic arms: the suite writes no measurement columns for them

    def map_reading(self, category, model, data):
        k = data.get("kind")
        if k == "liquid":
            state = "ready" if data.get("connected") else "not ready"
            return {}, f"{data.get('model') or model}: {state}"
        if k == "masterflex":
            return {}, f"{data['rpm']:.1f} RPM"
        if k == "agrowtek":
            txt = ", ".join(f"P{i} {'ON' if p.get('running') else 'off'} {p.get('speed', 0):.0f}%"
                            for i, p in data["pumps"].items())
            return {}, txt
        if k == "vspin":
            run = "running" if data.get("running") else "stopped"
            return ({"Speed_rpm": data.get("current_rpm")},
                    f"{run} {data.get('current_rpm', 0)} rpm, {data.get('time_remaining', 0)} s left, "
                    f"lid {'closed' if data.get('lid_closed', True) else 'open'}")
        if k == "brooks":
            return {}, "XYZ " + ", ".join(f"{v:.1f}" for v in data["position"][:3])
        if k == "stage":
            vals = {"X_um": data.get("X"), "Y_um": data.get("Y"), "Z_um": data.get("Z")}
            txt = " ".join(f"{a}={data[a]:.0f}" for a in "XYZ" if data.get(a) is not None)
            return vals, f"{txt} µm"
        if k == "sutter":
            return {}, f"position {data.get('position')}" + (" (moving)" if data.get("moving") else "") + \
                (" ERROR" if data.get("error") else "")
        if k == "prior_filter":
            return {}, f"filter {data['filter']}"
        if k == "ludl":
            return {}, "Ludl has no read-back"
        if k == "cooled":
            ch = ", ".join(f"CH{i} {v:g}" for i, v in data["intensity"].items())
            return {}, f"{ch}; {data['temperature']:.1f} °C; {data['hours']:.0f} h"
        if k == "mmcore":
            return ({"Exposure_ms": data["exposure"], "X_um": data["X"], "Y_um": data["Y"], "Z_um": data["Z"]},
                    f"exp {data['exposure']:.0f} ms, XYZ {data['X']:.0f}/{data['Y']:.0f}/{data['Z']:.0f} µm")
        return {}, str(data)[:40]

    # ------------------------------------------------------------ the row
    def build_row(self, values):
        """Same columns as 'Send to Table' in the full suite: LabAutomationMeasurement.to_dict()."""
        s = self.suite
        v = dict(values)
        model = self.model or ""
        t = device_type(model)
        drv = self.driver

        def flt(k):
            try:
                return float(v[k]) if k in v and v[k] != "" else 0.0
            except (TypeError, ValueError):
                return 0.0
        # device / device_model as the suite logs them: the type key and the driver's own model string
        # (Micro-Manager and VSpin are logged with their display name, see the suite's _imaging_snap / _centrifuge_command)
        dev = {"mmcore": "Micro-Manager", "vspin": "Agilent VSpin"}.get(t, t)
        dmodel = getattr(drv, "camera_model", "") if t == "mmcore" else getattr(drv, "model", "")
        err = str(v.get("Error", "")).strip()
        ok = str(v.get("Success", "")).strip().lower() not in ("no", "n", "false", "0") and not err
        m = s.LabAutomationMeasurement(
            timestamp=datetime.now(), protocol_name=str(v.get("Protocol", "")).strip() or "Manual",
            step_name=str(v.get("Step", "")), device=dev, device_model=dmodel or ("" if drv else model),
            volume_ul=flt("Volume_uL"), source=str(v.get("Source", "")), destination=str(v.get("Destination", "")),
            flow_rate_ml_min=flt("FlowRate_mL_min"), duration_sec=flt("Duration_sec"),
            speed_rpm=int(flt("Speed_rpm")), channel=str(v.get("Channel", "")), exposure_ms=flt("Exposure_ms"),
            x_um=flt("X_um"), y_um=flt("Y_um"), z_um=flt("Z_um"), success=ok, error_message=err)
        row = {k: ("" if x is None else x if isinstance(x, str) else str(x)) for k, x in m.to_dict().items()}
        out = {"Sample_ID": v.get("Sample_ID", ""), "Notes": v.get("Notes", "")}
        out.update(row)
        return out
