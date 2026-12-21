"""
Left panel of the Physics Test & Measurement hardware suite (plugins/hardware/physics_test_and_measurement_suite.py).

The suite talks SCPI over VISA to bench instruments and keeps one `Measurement` per reading (Timestamp, Instrument,
Resource, Channel, Type, Value, Unit). This panel drives the suite's own wrapper classes and builds the row with the
suite's own `Measurement.to_dict()`, so it has the same columns as "Send to Table" in the full suite.

  Oscilloscope          Rigol DS1000Z (RigolDS1000ZWrapper), Tektronix TBS2000 (TektronixTBS2000Wrapper)
                        Read = fetch the waveform of the chosen channel -> Type Waveform, Value = points, Unit points;
                        Vpp / mean / RMS / duration are shown in the live text
  Digital Multimeter    Keysight 34461A/34460A (Keysight34461AWrapper: DC volts), Keithley 2400 (DC volts, DC current, 2-wire ohms)
  Power Supply          Keithley 2400 (measure_voltage + measure_current), Keysight E3631A (measure per channel)
                        Read gives V and I; V goes in the box, I goes into a second row when you press Add Row
  File import           none (the suite has no instrument file parser)

Left to Open Full Suite (logic only inside the suite's window, or no reading to take): function generator (Rigol DG800
is write-only), setting the voltage / output on-off of a supply, scope run / stop / single / auto-scale, DMM
continuous mode, waveform plot and CSV save, DMM functions other than the ones listed above.
"""
from datetime import datetime

from ui.left_panel_hw import Field, SuitePanelBase

# category -> models -> (suite wrapper class name, what Read does).  The suite has no device table: the instrument is
# recognised from *IDN? in create_instrument_wrapper(); here the model is chosen and its wrapper class is used directly.
DEVICES = {
    "Oscilloscope": {
        "Rigol DS1000Z": ("RigolDS1000ZWrapper", "waveform"),
        "Tektronix TBS2000": ("TektronixTBS2000Wrapper", "waveform"),
    },
    "Digital Multimeter": {
        "Keysight 34461A / 34460A": ("Keysight34461AWrapper", "dmm_keysight"),
        "Keithley 2400": ("Keithley2400Wrapper", "dmm_keithley"),
    },
    "Power Supply / SourceMeter": {
        "Keithley 2400": ("Keithley2400Wrapper", "ps_keithley"),
        "Keysight E3631A": ("KeysightE3631Wrapper", "ps_e3631"),
    },
}
SCOPE_CHANNELS = ["1", "2", "3", "4"]            # suite: ttk.Spinbox(from_=1, to=4), _create_oscilloscope_tab
E3631_CHANNELS = ["1", "2", "3"]                 # suite: KeysightE3631Wrapper.channel_map keys
# Keithley 2400 as a meter: the functions its wrapper can measure -> (method name, unit); unit rule as in _dmm_read
KEITHLEY_FUNCS = {"DCV": ("measure_voltage", "V"), "DCI": ("measure_current", "A"), "2WΩ": ("measure_resistance", "Ω")}


def instrument_name(idn):
    """Same as PhysicsTestMeasurementSuitePlugin._get_instrument_name (suite file): 'Manufacturer Model'."""
    if idn:
        parts = idn.split(",")
        return f"{parts[0]} {parts[1]}".strip() if len(parts) >= 2 else idn[:30]
    return "Unknown"


class _VisaDriver:
    """connect() / read() / disconnect() around one of the suite's wrapper classes."""

    def __init__(self, suite, wrapper_cls, mode, resource_name):
        self.suite, self.wrapper_cls, self.mode, self.resource_name = suite, wrapper_cls, mode, resource_name
        self.wrapper = None

    def connect(self):
        s = self.suite
        if getattr(s, "pyvisa", None) is None:
            return False, "PyVISA is not installed (pip install pyvisa pyvisa-py)."
        if not self.resource_name:
            return False, "Enter or scan a VISA resource first (for example USB0::0x1AB1::0x0588::DS1ZB245000123::INSTR)."
        rm = getattr(s, "rm", None) or s.pyvisa.ResourceManager()
        res = rm.open_resource(self.resource_name)
        res.close()                     # as create_instrument_wrapper() does: the wrapper opens it itself
        w = self.wrapper_cls(res)
        ok, msg = w.connect()
        if not ok:
            return False, msg
        self.wrapper = w
        errs = 0                        # the suite's check_errors() has no limit; here at most 20 are counted
        for _ in range(20):
            e = w.query(":SYST:ERR?")
            if not e or e.startswith('0,"No error"'):
                break
            errs += 1
        return True, (msg[:60] + (f"  ({errs} error(s) in the instrument queue)" if errs else ""))

    def disconnect(self):
        if self.wrapper is not None:
            self.wrapper.disconnect()
            self.wrapper = None

    def read(self, channel=None, func=None):
        w, mode = self.wrapper, self.mode
        out = {"instrument": instrument_name(w.idn), "resource": self.resource_name}
        if mode == "waveform":
            ch = int(channel or 1)
            x, y = w.get_waveform(channel=ch)           # (None, None) when the instrument did not answer
            if x is None or y is None or len(y) == 0:
                return None
            import numpy as np
            a = np.asarray(y, dtype=float)
            out.update(type="Waveform", value=float(len(a)), unit="points", channel=ch, vpp=float(a.max() - a.min()),
                       vmean=float(a.mean()), vrms=float(np.sqrt(np.mean(a ** 2))),
                       duration=float(x[-1] - x[0]) if len(x) > 1 else 0.0)
        elif mode == "dmm_keysight":                    # as _dmm_read with DCV: configure_dcv(nplc) then read()
            w.configure_dcv(nplc=1.0)
            out.update(type="DCV", value=float(w.read()), unit="V")
        elif mode == "dmm_keithley":
            func = func if func in KEITHLEY_FUNCS else "DCV"
            method, unit = KEITHLEY_FUNCS[func]
            out.update(type=func, value=float(getattr(w, method)()), unit=unit)
        elif mode == "ps_keithley":                     # as _ps_measure
            out.update(type="V", value=float(w.measure_voltage()), unit="V", current=float(w.measure_current()))
        elif mode == "ps_e3631":                        # as _ps_measure: current readback may be unavailable
            ch = str(channel or "1")
            out.update(type="V", value=float(w.measure(ch)), unit="V", channel=int(ch))
            try:
                out["current"] = float(w.query(f"MEAS:CURR? {w.channel_map.get(ch, 'P6V')}"))
            except Exception:
                out["current"] = None
        return out


class Panel(SuitePanelBase):
    STEM = "physics_test_and_measurement_suite"

    def __init__(self, *a, **k):
        self._read_time = None
        self._extra_rows = []
        self._pending_current = None
        super().__init__(*a, **k)

    # ------------------------------------------------------------ devices
    def categories(self):
        return list(DEVICES.keys())

    def models(self, category):
        return list(DEVICES.get(category, {}).keys())

    def _spec(self, category=None, model=None):
        return DEVICES.get(category or self.category, {}).get(model or self.model)

    def connection(self, category, model):
        # VISA resource strings (USB / GPIB / TCPIP / ASRL); scan_ports() lists what VISA finds
        return {"kind": "usb", "label": "VISA resource"}

    def scan_ports(self, kind):
        s = self.suite
        try:
            if getattr(s, "pyvisa", None) is None:
                return []
            rm = getattr(s, "rm", None) or s.pyvisa.ResourceManager()
            return list(rm.list_resources())
        except Exception:
            return []

    def open_device(self, category, model, param):
        s = self.suite
        if getattr(s, "pyvisa", None) is None:
            raise RuntimeError("PyVISA is not installed. Install it with: pip install pyvisa pyvisa-py")
        cls_name, mode = self._spec(category, model)
        driver = _VisaDriver(s, getattr(s, cls_name), mode, param)
        ok, msg = driver.connect()
        if not ok:
            raise RuntimeError(msg or "Could not connect")
        return driver, msg

    def read_device(self, driver, category, model):
        ch = self.values.get("Channel").get().strip() if self.values.get("Channel") else ""
        fn = self.values.get("Type").get().strip() if self.values.get("Type") else ""
        data = driver.read(channel=ch or None, func=fn or None)
        if data is not None:
            self._read_time = datetime.now()
        return data

    # ------------------------------------------------------------ fields (column names of Measurement.to_dict())
    def common_fields(self):
        return [Field("Instrument", group="Instrument"), Field("Resource")]

    def device_fields(self, category, model):
        spec = self._spec(category, model)
        if not spec:
            return []
        mode = spec[1]
        f = []
        if mode == "waveform":
            f += [Field("Channel", type="choice", choices=SCOPE_CHANNELS, group="Measurement"),
                  Field("Type", type="choice", choices=["Waveform"]),
                  Field("Value", "Points", "points", "number"), Field("Unit", type="choice", choices=["points"])]
        elif mode == "dmm_keysight":
            f += [Field("Type", type="choice", choices=["DCV"], group="Measurement"),
                  Field("Value", unit="V", type="number"), Field("Unit", type="choice", choices=["V"])]
        elif mode == "dmm_keithley":
            f += [Field("Type", "Function", type="choice", choices=list(KEITHLEY_FUNCS), group="Measurement"),
                  Field("Value", type="number"), Field("Unit", type="choice", choices=["V", "A", "Ω"])]
        elif mode == "ps_keithley":
            f += [Field("Type", type="choice", choices=["V", "I"], group="Measurement"),
                  Field("Value", type="number"), Field("Unit", type="choice", choices=["V", "A"])]
        elif mode == "ps_e3631":
            f += [Field("Channel", type="choice", choices=E3631_CHANNELS, group="Measurement"),
                  Field("Type", type="choice", choices=["V", "I"]),
                  Field("Value", type="number"), Field("Unit", type="choice", choices=["V", "A"])]
        return f

    def map_reading(self, category, model, data):
        vals = {"Instrument": data.get("instrument"), "Resource": data.get("resource"), "Type": data.get("type"),
                "Value": data.get("value"), "Unit": data.get("unit"), "Channel": data.get("channel")}
        if "Channel" not in self._boxes:
            self._var("Channel").set("")                 # a channel typed for another instrument must not leak in
        self._pending_current = data.get("current")
        t, v, u = data.get("type"), data.get("value"), data.get("unit")
        if t == "Waveform":
            live = (f"CH{data.get('channel')}: {int(v)} pts  Vpp {data['vpp']:.4g} V  mean {data['vmean']:.4g} V  "
                    f"RMS {data['vrms']:.4g} V  {data['duration']:.4g} s")
        else:
            live = f"{v:.6g} {u}"
            if data.get("current") is not None:
                live += f"   {data['current']:.6g} A"
            elif "current" in data:
                live += "   (current readback not available)"
        return vals, live

    # ------------------------------------------------------------ the row
    def build_row(self, values):
        """Same columns as 'Send to Table' (collect_data): Measurement.to_dict() of the suite. A supply reading
        with a current value adds a second row (Type I, Unit A) after this one, as _ps_measure logs V and I."""
        s = self.suite
        v = dict(values)

        def flt(k):
            try:
                return float(v[k]) if v.get(k, "") != "" else None
            except (TypeError, ValueError):
                return None

        ch = flt("Channel")
        stamp = self._read_time or datetime.now()

        def meas(type_, value, unit):
            m = s.Measurement(timestamp=stamp, instrument=str(v.get("Instrument", "")),
                              resource=str(v.get("Resource", "")), channel=int(ch) if ch else None,
                              measurement_type=type_, value=value, unit=unit)
            row = {"Sample_ID": v.get("Sample_ID", ""), "Notes": v.get("Notes", "")}
            row.update(m.to_dict())
            return row

        main = meas(str(v.get("Type", "")), flt("Value"), str(v.get("Unit", "")))
        self._extra_rows = []
        if self._pending_current is not None and str(v.get("Type", "")) == "V":
            self._extra_rows.append(meas("I", float(self._pending_current), "A"))
        return main

    def commit(self):
        self._extra_rows = []
        ok = super().commit()
        if ok and self._extra_rows:
            self.app.data_hub.add_samples(self._extra_rows)
        self._extra_rows = []
        return ok

    def clear_values(self):
        self._pending_current = None
        self._read_time = None
        super().clear_values()
