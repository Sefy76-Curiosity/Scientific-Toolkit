"""
Left panel of the QR/Barcode Scanner hardware suite (plugins/hardware/barcode_scanner_unified_suite.py).

It uses the suite's own scanner classes (FocusedScanner, USBSerialScanner, BluetoothSPPScanner, BluetoothLEScanner,
WebcamScanner), its model tables (BLUETOOTH_SPP_MODELS, BLE_SCANNER_DATABASE, USBSerialScanner.COMMON_BAUDS),
detect_symbology and ScanResult, so a row made here has exactly the columns of "Send to table" in the full suite.

  USB HID Keyboard   no port; the scanner types into the Barcode box and ends with Enter
  USB Serial         port + baud (the model box holds the baud rate, as the suite's baud list does)
  Bluetooth SPP      port (Scan lists the Bluetooth ports the suite finds) + model from BLUETOOTH_SPP_MODELS (its baud)
  Bluetooth LE       address (Scan runs the suite's BLE discovery) + model from BLE_SCANNER_DATABASE
  Webcam             camera id (OpenCV QR, 1D codes when pyzbar works)

These scanners PUSH a code when one is read (there is no read() on them), so Connect starts listening at once and every
scan fills the fields by itself; Read shows the last scan again. There is therefore no Stream button.
What is left to the full suite: BLE device discovery filter lists, the camera preview, settings, the scan log, CSV export.
No file formats: the suite imports no instrument files.
"""
import queue
import re
from datetime import datetime

from ui.left_panel_hw import Field, SuitePanelBase

CAT_HID = "USB HID Keyboard"
CAT_SERIAL = "USB Serial"
CAT_SPP = "Bluetooth SPP"
CAT_BLE = "Bluetooth LE"
CAT_CAM = "Webcam"
# the names the suite itself puts in ScanResult.scanner_type (its active_type)
SCANNER_TYPE = {CAT_HID: "USB HID", CAT_SERIAL: "Serial", CAT_SPP: "Bluetooth SPP", CAT_BLE: "Bluetooth LE",
                CAT_CAM: "Webcam"}
BLE_NAME_HINTS = ['socket', 'zebra', 'honeywell', 'datalogic', 'inateck', 'eyoyo', 'scan', 'bar']   # suite line ~2584


class _ScanDriver:
    """Wraps one of the suite's scanners: collects what it pushes (any thread) and lets the panel read it on the Tk thread."""

    def __init__(self, scanner, scanner_type, port=""):
        self.scanner, self.scanner_type, self.port = scanner, scanner_type, port
        self.pending = queue.Queue()
        self.last = None

    def on_scan(self, barcode, symbology, device):       # the callback the suite's scanners call
        self.pending.put({"barcode": barcode, "symbology": symbology, "device": device,
                          "scanner_type": self.scanner_type, "port": self.port})

    def drain(self):
        out = []
        try:
            while True:
                out.append(self.pending.get_nowait())
        except queue.Empty:
            pass
        if out:
            self.last = out[-1]
        return out

    def read(self):
        self.drain()
        return dict(self.last) if self.last else None

    def disconnect(self):
        if self.scanner is not None:
            self.scanner.disconnect()


class Panel(SuitePanelBase):
    STEM = "barcode_scanner_unified_suite"

    def __init__(self, parent, app, entry, on_back):
        super().__init__(parent, app, entry, on_back)
        self._poll_id = self.after(150, self._poll)

    # ------------------------------------------------------------ devices
    def categories(self):
        return [CAT_HID, CAT_SERIAL, CAT_SPP, CAT_BLE, CAT_CAM]

    def models(self, category):
        s = self.suite
        if category == CAT_HID:
            return ["USB HID Keyboard Scanner"]                       # FocusedScanner.model
        if category == CAT_SERIAL:
            return [f"{b} baud" for b in s.USBSerialScanner.COMMON_BAUDS]
        if category == CAT_SPP:
            return list(s.BLUETOOTH_SPP_MODELS)
        if category == CAT_BLE:
            return list(s.BLE_SCANNER_DATABASE)
        if category == CAT_CAM:
            return ["Webcam (OpenCV QR, pyzbar 1D)"]
        return []

    def connection(self, category, model):
        return {CAT_HID: {"kind": "none", "label": ""},
                CAT_SERIAL: {"kind": "serial", "label": "Port"},
                CAT_SPP: {"kind": "serial", "label": "Bluetooth port"},
                CAT_BLE: {"kind": "ble", "label": "Bluetooth address"},
                CAT_CAM: {"kind": "camera", "label": "Camera id"}}.get(category, {"kind": "none", "label": ""})

    def scan_ports(self, kind):
        if self.category == CAT_SPP:                  # as _refresh_bluetooth_spp_ports: "port - model"
            try:
                return [f"{d['port']} - {d['model']}" for d in self.suite.BluetoothSPPScanner.discover_ports()]
            except Exception:
                return []
        if self.category == CAT_BLE:
            return self._discover_ble()
        return super().scan_ports(kind)

    def _discover_ble(self):
        """Suite's BLE discovery (_scan_ble_devices, line ~2578): 5 s with BleakScanner; address + name per device."""
        s = self.suite
        if not s.DEPS.get("bleak"):
            return []
        try:
            import asyncio

            async def run():
                found = await s.BleakScanner().discover(timeout=5)
                return [f"{d.address} - {d.name}" for d in found
                        if d.name and any(x in d.name.lower() for x in BLE_NAME_HINTS)]
            loop = asyncio.new_event_loop()
            try:
                return loop.run_until_complete(run())
            finally:
                loop.close()
        except Exception:
            return []

    def open_device(self, category, model, param):
        s = self.suite
        param = (param or "").strip()
        stype = SCANNER_TYPE[category]
        if category == CAT_HID:
            drv = _ScanDriver(None, stype)
            drv.scanner = s.FocusedScanner(drv.on_scan)
            return drv, "USB HID active: click in the Barcode box and scan (the scanner ends with Enter)"
        if category in (CAT_SERIAL, CAT_SPP):
            port = param.split(" - ")[0].strip()
            if not port:
                raise ValueError("Enter or scan for a port first.")
            if not s.DEPS.get("pyserial"):
                raise RuntimeError("pyserial is not installed (pip install pyserial).")
            if category == CAT_SERIAL:
                baud = int(model.split()[0])
                cls = s.USBSerialScanner
            else:
                baud = int(s.BLUETOOTH_SPP_MODELS[model]["default_baud"])
                cls = s.BluetoothSPPScanner
            drv = _ScanDriver(None, stype, port)
            drv.scanner = cls(port, baud, drv.on_scan, self.scheduler)
        elif category == CAT_BLE:
            if not param:
                raise ValueError("Enter or scan for the Bluetooth address first.")
            if not s.DEPS.get("bleak"):
                raise RuntimeError("bleak is not installed (pip install bleak).")
            address = param.split(" - ")[0].strip()
            info = dict(s.BLE_SCANNER_DATABASE[model], address=address, model=model)
            drv = _ScanDriver(None, stype, address)
            drv.scanner = s.BluetoothLEScanner(address, info, drv.on_scan, self.scheduler)
        elif category == CAT_CAM:
            if not s.DEPS.get("opencv"):
                raise RuntimeError("OpenCV is not installed (pip install opencv-python).")
            cam = param or "0"
            m = re.search(r"\d+", cam)       # "Camera 1" and "1" both work
            drv = _ScanDriver(None, stype, "")
            drv.scanner = s.WebcamScanner(int(m.group()) if m else 0, drv.on_scan, self.scheduler, None)
        else:
            raise RuntimeError(f"Unknown category {category}")
        ok, msg = drv.scanner.connect()
        if not ok:
            raise RuntimeError(msg)
        drv.scanner.start()
        return drv, (msg or "Connected") + ". Scans appear here by themselves."

    def read_device(self, driver, category, model):
        return driver.read()

    def close_device(self, driver):
        driver.disconnect()

    def _poll(self):
        """Scans pushed by the scanner threads are shown here, on the Tk thread."""
        try:
            d = self.driver
            if d is not None and hasattr(d, "drain"):
                for data in d.drain():
                    self._on_data(data)
        finally:
            try:
                self._poll_id = self.after(150, self._poll)
            except Exception:
                pass

    # ------------------------------------------------------------ HID: the scanner types into the Barcode box
    def _build_device_fields(self):
        super()._build_device_fields()
        b = self._boxes.get("Barcode")
        if b:
            for w in b["frame"].winfo_children():
                if w.winfo_class() in ("TEntry", "Entry"):
                    w.bind("<KeyPress>", self._on_barcode_key, add="+")

    def _on_barcode_key(self, event):
        """Same as the suite's _on_key_press (fixed there to pass the typed character, '\\r' for Enter)."""
        d = self.driver
        if d is None or self.category != CAT_HID or not isinstance(getattr(d, "scanner", None), self.suite.FocusedScanner):
            return
        key = event.char if event.char else ("\r" if event.keysym in ("Return", "KP_Enter") else event.keysym)
        code = d.scanner.process_key(key)
        if code:
            d.on_scan(code, "HID", "USB HID Scanner")

    # ------------------------------------------------------------ fields (the columns of ScanResult.to_dict)
    def common_fields(self):
        return [Field("Batch_ID", "Batch ID"), Field("Context")]

    def device_fields(self, category, model):
        return [Field("Barcode", "Barcode (scan or type)", group="Scan"),
                Field("Symbology"),
                Field("Scanner_Type", "Scanner type"),
                Field("Scanner_Model", "Scanner model"),
                Field("Port")]

    def map_reading(self, category, model, data):
        code = str(data.get("barcode", ""))
        return ({"Barcode": code, "Symbology": self.suite.detect_symbology(code) or data.get("symbology", ""),
                 "Scanner_Type": data.get("scanner_type", ""), "Scanner_Model": data.get("device", ""),
                 "Port": data.get("port", "")},
                f"{code[:30]}  [{self.suite.detect_symbology(code)}]")

    # ------------------------------------------------------------ the row
    def build_row(self, values):
        """Same columns as 'Send to table' in the full suite: ScanResult.to_dict()."""
        v = values
        code = str(v.get("Barcode", ""))
        r = self.suite.ScanResult(
            timestamp=datetime.now(), barcode=code,
            symbology=str(v.get("Symbology", "")) or self.suite.detect_symbology(code),
            scanner_type=str(v.get("Scanner_Type", "")),
            scanner_model=str(v.get("Scanner_Model", "")) or ("Manual Entry" if code else ""),
            port=str(v.get("Port", "")), batch_id=str(v.get("Batch_ID", "")),
            sample_id=str(v.get("Sample_ID", "")), context=str(v.get("Context", "")),
            notes=str(v.get("Notes", "")))
        return {k: ("" if x is None else str(x)) for k, x in r.to_dict().items()}

    def destroy(self):
        try:
            self.after_cancel(self._poll_id)
        except Exception:
            pass
        super().destroy()
