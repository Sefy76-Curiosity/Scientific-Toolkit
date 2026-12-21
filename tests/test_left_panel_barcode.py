import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hwpanel_helper import make_panel, FakeDriver, Check
import tkinter as tk
from tkinter import messagebox
messagebox.showerror = lambda *a, **k: None
messagebox.showwarning = lambda *a, **k: None
messagebox.askyesno = lambda *a, **k: True
check = Check()
r = tk.Tk()
p, mod, hub, opened = make_panel("barcode_scanner_unified_suite", "barcode", r)

check("5 categories", p.categories() == ["USB HID Keyboard", "USB Serial", "Bluetooth SPP", "Bluetooth LE", "Webcam"])
check("serial models are the suite's bauds", p.models("USB Serial") == [f"{b} baud" for b in mod.USBSerialScanner.COMMON_BAUDS])
check("SPP models = suite table", p.models("Bluetooth SPP") == list(mod.BLUETOOTH_SPP_MODELS) and len(p.models("Bluetooth SPP")) == 36)
check("BLE models = suite table", p.models("Bluetooth LE") == list(mod.BLE_SCANNER_DATABASE))
check("connection kinds", [p.connection(c, "x")["kind"] for c in p.categories()] == ["none", "serial", "serial", "ble", "camera"])
check("HID has no port box", not p.param_frame.winfo_ismapped())
check("fields = ScanResult columns", list(p._boxes) == ["Barcode", "Symbology", "Scanner_Type", "Scanner_Model", "Port"])

# every category: fake the suite's scanner class, push a code through the suite's own callback path
class FakeScanner:
    last = None
    def __init__(self, *args, **k):
        self.args = args; FakeScanner.last = self
        self.cb = next(a for a in args if callable(a))
        self.started = False; self.closed = False
    def connect(self): return True, "fake connected"
    def start(self): self.started = True
    def disconnect(self): self.closed = True
for name in ("USBSerialScanner", "BluetoothSPPScanner", "BluetoothLEScanner", "WebcamScanner"):
    setattr(mod, name, type(name, (FakeScanner,), {"COMMON_BAUDS": [9600, 19200, 38400, 57600, 115200]}))
mod.DEPS.update({"pyserial": True, "bleak": True, "opencv": True})

p.category_var.set("USB Serial"); p._on_category(); p.model_var.set("115200 baud"); p._on_model()
p.param_var.set("/dev/ttyUSB0"); p.connect_device()
check("serial connected, listening started", p.driver is not None and FakeScanner.last.started and FakeScanner.last.args[:2] == ("/dev/ttyUSB0", 115200))
check("no stream button (scanner pushes)", str(p.stream_btn.cget("state")) == "disabled")
FakeScanner.last.cb("4006381333931", "SERIAL", "Serial Scanner (/dev/ttyUSB0)")
for _ in range(20):
    r.update(); import time; time.sleep(0.05)
check("pushed scan fills fields", p.values["Barcode"].get() == "4006381333931" and p.values["Symbology"].get() == "EAN-13"
      and p.values["Scanner_Type"].get() == "Serial" and p.values["Port"].get() == "/dev/ttyUSB0")
check("live text", "4006381333931" in p.live_var.get())
FakeScanner.last.cb("*ABC*", "SERIAL", "m"); p.read_once()
check("Read shows the last scan", p.values["Barcode"].get() == "*ABC*" and p.values["Symbology"].get() == "CODE39")
scanner = FakeScanner.last
p.disconnect_device()
check("disconnect closes the scanner", p.driver is None and scanner.closed)

# SPP uses the model's baud, BLE address + info, webcam id
p.category_var.set("Bluetooth SPP"); p._on_category(); p.model_var.set("Honeywell 1990i"); p._on_model()
p.param_var.set("COM5 - Honeywell 1990i"); p.connect_device()
check("SPP port parsed, model baud 115200", FakeScanner.last.args[:2] == ("COM5", 115200))
p.disconnect_device()
p.category_var.set("Bluetooth LE"); p._on_category(); p.model_var.set("Socket S740"); p._on_model()
p.param_var.set("AA:BB:CC:DD:EE:FF"); p.connect_device()
check("BLE gets address + db entry", FakeScanner.last.args[0] == "AA:BB:CC:DD:EE:FF" and FakeScanner.last.args[1]["rx_char"] == mod.BLE_CHAR_UUIDS["SOCKET_RX"])
p.disconnect_device()
p.category_var.set("Webcam"); p._on_category(); p.param_var.set("Camera 1"); p.connect_device()
check("webcam id parsed", FakeScanner.last.args[0] == 1)
p.disconnect_device()

# USB HID: typed into the Barcode box, Enter ends the code
p.category_var.set("USB HID Keyboard"); p._on_category(); p.connect_device()
check("HID connected without port", p.driver is not None and p.driver.scanner.__class__.__name__ == "FocusedScanner")
ent = [w for w in p._boxes["Barcode"]["frame"].winfo_children() if w.winfo_class() in ("TEntry", "Entry")][0]
ent.focus_force(); r.update()
for ch in "HID-42":
    ent.event_generate("<KeyPress>", keysym={"-": "minus"}.get(ch, ch))
ent.event_generate("<KeyPress>", keysym="Return")
for _ in range(20):
    r.update(); time.sleep(0.05)
check("HID scan accepted on Enter", p.values["Barcode"].get() == "HID-42" and p.values["Scanner_Type"].get() == "USB HID")
p.disconnect_device()

# row = ScanResult.to_dict columns
p.sample_id_var.set("S1"); p.values["Batch_ID"].set("B7"); p.values["Context"].set("Trench A"); p.notes_var.set("n")
check("row added", p.commit() is True and len(hub.rows) == 1)
row = hub.rows[0]
cols = list(mod.ScanResult(datetime := __import__("datetime").datetime.now(), "x", "y", "z").to_dict())
check("same columns as the suite", list(row) == cols)
check("values", row["Barcode"] == "HID-42" and row["Batch_ID"] == "B7" and row["Sample_ID"] == "S1" and row["Context"] == "Trench A" and row["Notes"] == "n")
check("all text", all(isinstance(v, str) for v in row.values()))
p.sample_id_var.set("S2"); p.values["Barcode"].set("12345678"); p.values["Scanner_Model"].set(""); p.values["Symbology"].set("")
p.commit()
check("typed barcode: symbology detected, Manual Entry", hub.rows[1]["Symbology"] == "EAN-8" and hub.rows[1]["Scanner_Model"] == "Manual Entry")

# failed connect / missing library are reported, not raised
mod.DEPS["pyserial"] = False
p.category_var.set("USB Serial"); p._on_category(); p.param_var.set("COM1"); p.connect_device()
check("missing pyserial reported", p.driver is None and "pyserial" in p.status_var.get())
mod.DEPS["pyserial"] = True
mod.USBSerialScanner = type("Bad", (FakeScanner,), {"COMMON_BAUDS": [9600], "connect": lambda self: (False, "could not open port")})
p.connect_device()
check("failed connect reported", p.driver is None and "could not open port" in p.status_var.get())
p.param_var.set(""); p.connect_device()
check("no port reported", p.driver is None and "port" in p.status_var.get().lower())
mod.DEPS["opencv"] = False
p.category_var.set("Webcam"); p._on_category(); p.connect_device()
check("missing OpenCV reported", p.driver is None and "OpenCV" in p.status_var.get())

check("no file formats", p.import_formats() == [] and p.file_box is None)
p.full_btn.invoke()
check("Open Full Suite calls the suite", opened == [1])
r.destroy()
check.finish()
