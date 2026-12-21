"""
Left panel for ONE hardware suite - base class and loader.

Clicking a suite under "Hardware Devices" (left side) shows that suite's own panel in place of the list of suites,
the same idea as the right panel (ui/right_panel_<field>.py): one Python file per suite, ui/left_panel_<slug>.py, each
holding a class `Panel(SuitePanelBase)`. The slug of each suite is in SLUG_FOR_STEM below. A suite whose panel file is
missing or fails to build falls back to the generic column form (ui/hardware_suite_panel.py).

What every panel offers (all of it built here, so a suite file only describes its devices):
    device       category + model pull-downs, port / camera id / address box with Scan, Connect, Disconnect
    reading      Read, Stream / Stop (when the driver can stream), live value and connection status
    fields       Sample ID, Notes, the suite's identification fields, and ONLY the measurement fields of the chosen device
    file import  Choose file + Load, for the suite's own instrument file formats
    Add Row      one row into the data table (hub.add_samples)
    Full Suite   the regular suite plugin, in the place of the data table

What a suite file overrides (everything has a safe default):
    STEM                                   the plugin file name without .py
    categories() -> [str]                  device categories
    models(category) -> [str]
    connection(category, model) -> {'kind': 'serial'|'camera'|'ble'|'usb'|'net'|'none', 'label': 'Port'}   (net = host / IP text box)
    open_device(category, model, param) -> (driver, message)       raise on failure (e.g. missing library)
    read_device(driver, category, model) -> dict | None            default: driver.read()
    close_device(driver)                                           default: driver.disconnect()
    common_fields() -> [Field]             identification fields shown for every device
    device_fields(category, model) -> [Field]    measurement fields of this device (default: the suite's catalogue columns)
    map_reading(category, model, data) -> ({field name: value}, live text)
    import_formats() -> [(label, 'pattern pattern')]  and  import_file(path) -> ({field name: value}, message)
    build_row(values) -> dict              last chance to rename / add columns before the row goes to the table

Pure helpers (no Tk): Field, load_panel_class, default_scan_ports.
"""
import importlib
import os
import threading
import tkinter as tk
from dataclasses import dataclass, field
from tkinter import filedialog, messagebox
from typing import Any, Dict, List, Optional, Tuple

import ttkbootstrap as ttk

from ui.manual_entry_panel import RESERVED, display_label, load_catalogue, parse_value
from ui.hardware_suite_panel import suite_columns

# plugin file stem -> slug of ui/left_panel_<slug>.py
SLUG_FOR_STEM = {
    "archaeology_archaeometry_unified_suite": "archaeology",
    "barcode_scanner_unified_suite": "barcode",
    "chromatography_analytical_unified_suite": "chromatography",
    "clinical_molecular_diagnostics_suite": "clinical",
    "electrochemistry_unified_suite": "electrochemistry",
    "elemental_geochemistry_unified_suite": "geochemistry",
    "geophysics_unified_suite": "geophysics",
    "materials_characterization_unified_suite": "materials",
    "meteorology_environmental_unified_suite": "meteorology",
    "molecular_biology_unified_suite": "molecular",
    "physical_properties_unified_suite": "physical",
    "physics_test_and_measurement_suite": "physics",
    "solution_chemistry_unified_suite": "solution",
    "spectroscopy_unified_suite": "spectroscopy",
    "thermal_analysis_calorimetry_unified_suite": "thermal",
    "zooarchaeology_unified_suite": "zooarchaeology",
}


@dataclass
class Field:
    name: str                       # the column name written to the table
    label: str = ""                 # what the box says (default: the name)
    unit: str = ""
    type: str = "text"              # text | number | choice | boolean
    choices: Optional[List[str]] = None
    group: str = ""

    @property
    def display(self):
        return display_label({"name": self.label or self.name, "unit": self.unit})


def load_panel_class(stem):
    """The Panel class of ui/left_panel_<slug>.py for this suite, or None (missing file or an error in it)."""
    slug = SLUG_FOR_STEM.get(stem)
    if not slug:
        return None
    try:
        mod = importlib.import_module(f"ui.left_panel_{slug}")
        return getattr(mod, "Panel", None)
    except Exception as e:                       # a broken panel file must never break the toolkit
        print(f"⚠️ Left panel for {stem} could not be loaded: {e}")
        return None


def default_scan_ports():
    try:
        from serial.tools import list_ports
        return [p.device for p in list_ports.comports()]
    except Exception:
        return []


class _Scheduler:
    """What the suites' drivers call (`ui_scheduler.schedule(fn)`), possibly from a worker thread: fn runs on the Tk
    thread. Calling widget.after() from another thread is not safe (it may never run), so callbacks go into a queue
    that the Tk thread empties every 50 ms."""

    def __init__(self, widget):
        import queue
        self.widget = widget
        self.q = queue.Queue()
        self._job = None
        self._dead = False
        self._tick()

    def schedule(self, callback):
        if self._dead:
            return
        if threading.current_thread() is threading.main_thread():
            try:
                self.widget.after(0, callback)
                return
            except Exception:
                pass
        self.q.put(callback)

    def _tick(self):
        try:
            while True:
                cb = self.q.get_nowait()
                try:
                    cb()
                except Exception as e:
                    print(f"⚠️ panel callback failed: {e}")
        except Exception:
            pass
        if not self._dead:
            try:
                self._job = self.widget.after(50, self._tick)
            except Exception:
                self._dead = True

    def stop(self):
        self._dead = True


class SuitePanelBase(ttk.Frame):
    STEM = ""
    TITLE = ""
    ICON = ""
    CONNECTED_COLOR = "#2ecc71"
    IDLE_COLOR = "#7f8c8d"
    ERROR_COLOR = "#e74c3c"

    def __init__(self, parent, app, entry, on_back):
        super().__init__(parent)
        self.app = app
        self.entry = entry
        self.suite = entry.get("module")             # the suite's own module: its drivers, factories and constants
        self.info = entry.get("info") or {}
        self.on_back = on_back
        self.scheduler = _Scheduler(self)
        self.driver = None
        self.category = None
        self.model = None
        self.streaming = False
        self.values: Dict[str, tk.StringVar] = {}    # field name -> variable; kept when the device changes
        self._boxes: Dict[str, Dict[str, Any]] = {}
        self._dev_fields: List[Field] = []
        self._seen: Dict[str, Field] = {}            # every field that was ever shown: its value stays in the row
        self.file_path = ""
        self.category_var = tk.StringVar()
        self.model_var = tk.StringVar()
        self.param_var = tk.StringVar()
        self.sample_id_var = tk.StringVar()
        self.notes_var = tk.StringVar()
        self.filter_var = tk.StringVar()
        self.live_var = tk.StringVar(value="---")
        self.status_var = tk.StringVar(value="Not connected")
        self.hint_var = tk.StringVar()
        self.file_var = tk.StringVar(value="No file selected")
        self._build()
        self._fill_categories()

    # ------------------------------------------------------------------ to override
    def categories(self) -> List[str]:
        return []

    def models(self, category) -> List[str]:
        return []

    def connection(self, category, model) -> Dict[str, str]:
        return {"kind": "serial", "label": "Port"}

    def open_device(self, category, model, param) -> Tuple[Any, str]:
        raise NotImplementedError("This suite has no live device driver in its panel.")

    def read_device(self, driver, category, model) -> Optional[Dict]:
        return driver.read()

    def close_device(self, driver):
        if hasattr(driver, "disconnect"):
            driver.disconnect()

    def common_fields(self) -> List[Field]:
        return []

    def device_fields(self, category, model) -> List[Field]:
        cat = load_catalogue()
        return [Field(c["name"], c.get("label") or c["name"], c.get("unit") or "", c.get("type") or "text",
                      c.get("choices"), c.get("group") or "")
                for c in suite_columns(cat, self.STEM)]

    def map_reading(self, category, model, data) -> Tuple[Dict[str, Any], str]:
        return {}, str(data)[:60]

    def import_formats(self) -> List[Tuple[str, str]]:
        return []

    def import_file(self, path) -> Tuple[Dict[str, Any], str]:
        raise NotImplementedError

    def build_row(self, values: Dict[str, Any]) -> Dict[str, Any]:
        return values

    def scan_ports(self, kind) -> List[str]:
        if kind == "camera":
            return ["0", "1", "2", "3"]
        if kind in ("serial", "usb"):
            return default_scan_ports()
        return []

    # ------------------------------------------------------------------ layout
    def _build(self):
        head = ttk.Frame(self)
        head.pack(fill=tk.X, padx=2, pady=(2, 0))
        ttk.Button(head, text="← All devices", command=self._back, bootstyle="secondary").pack(fill=tk.X)
        title = self.info.get("name") or self.TITLE or self.STEM
        ttk.Label(head, text=f"{self.info.get('icon') or self.ICON} {title}", font=("TkDefaultFont", 9, "bold"),
                  wraplength=170, justify=tk.LEFT).pack(fill=tk.X, pady=(4, 0))

        bottom = ttk.Frame(self)
        bottom.pack(side=tk.BOTTOM, fill=tk.X, padx=2, pady=2)
        self.full_btn = ttk.Button(bottom, text="🖥 Open Full Suite", command=self._open_full, bootstyle="primary")
        self.full_btn.pack(side=tk.BOTTOM, fill=tk.X, pady=(4, 0))
        ttk.Button(bottom, text="Clear", command=self.clear_values, bootstyle="secondary").pack(
            side=tk.BOTTOM, fill=tk.X)
        self.add_btn = ttk.Button(bottom, text="➕ Add Row", command=self.commit)
        self.add_btn.pack(side=tk.BOTTOM, fill=tk.X, pady=1)
        self.hint = ttk.Label(self, textvariable=self.hint_var, font=("TkDefaultFont", 7), foreground="gray",
                              wraplength=170, justify=tk.LEFT)
        self.hint.pack(side=tk.BOTTOM, fill=tk.X, padx=4)

        mid = ttk.Frame(self)
        mid.pack(fill=tk.BOTH, expand=True, padx=2, pady=2)
        self.canvas = tk.Canvas(mid, highlightthickness=0)
        sb = ttk.Scrollbar(mid, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=sb.set)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.inner = ttk.Frame(self.canvas)
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", self._on_canvas)
        self.canvas.bind("<Enter>", lambda e: self._wheel(True))
        self.canvas.bind("<Leave>", lambda e: self._wheel(False))

        # ---- device section
        self.device_box = self._section("Device")
        self.category_box = self._combo(self.device_box, "Category", self.category_var, readonly=True)
        self.category_box.bind("<<ComboboxSelected>>", lambda e: self._on_category())
        self.model_box = self._combo(self.device_box, "Model", self.model_var, readonly=True)
        self.model_box.bind("<<ComboboxSelected>>", lambda e: self._on_model())
        self.param_frame = ttk.Frame(self.device_box)
        self.param_label = ttk.Label(self.param_frame, text="Port", font=("TkDefaultFont", 8))
        self.param_label.pack(anchor="w", padx=2)
        prow = ttk.Frame(self.param_frame)
        prow.pack(fill=tk.X)
        self.param_box = ttk.Combobox(prow, textvariable=self.param_var, width=10)
        self.param_box.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=2)
        ttk.Button(prow, text="Scan", width=5, command=self.scan, bootstyle="secondary").pack(side=tk.LEFT, padx=2)
        self.param_frame.pack(fill=tk.X, pady=1)
        crow = ttk.Frame(self.device_box)
        crow.pack(fill=tk.X, pady=2)
        self.connect_btn = ttk.Button(crow, text="Connect", command=self.connect_device)
        self.connect_btn.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(2, 1))
        self.disconnect_btn = ttk.Button(crow, text="Disconnect", command=self.disconnect_device,
                                         bootstyle="secondary", state=tk.DISABLED)
        self.disconnect_btn.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(1, 2))
        rrow = ttk.Frame(self.device_box)
        rrow.pack(fill=tk.X, pady=2)
        self.read_btn = ttk.Button(rrow, text="Read", command=self.read_once, state=tk.DISABLED)
        self.read_btn.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(2, 1))
        self.stream_btn = ttk.Button(rrow, text="▶ Stream", command=self.toggle_stream, bootstyle="secondary",
                                     state=tk.DISABLED)
        self.stream_btn.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(1, 2))
        srow = ttk.Frame(self.device_box)
        srow.pack(fill=tk.X)
        self.dot = tk.Label(srow, text="●", fg=self.IDLE_COLOR, font=("TkDefaultFont", 9))
        self.dot.pack(side=tk.LEFT, padx=(2, 0))
        self.status_label = ttk.Label(srow, textvariable=self.status_var, font=("TkDefaultFont", 8),
                                      wraplength=160, justify=tk.LEFT)
        self.status_label.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=3)
        ttk.Label(self.device_box, textvariable=self.live_var, font=("TkDefaultFont", 12, "bold")).pack(
            fill=tk.X, padx=4, pady=(2, 0))

        # ---- file import section (only when the suite has file formats)
        self.file_box = None
        if self.import_formats():
            self.file_box = self._section("File import")
            frow = ttk.Frame(self.file_box)
            frow.pack(fill=tk.X)
            ttk.Button(frow, text="📂 Choose file…", command=self.choose_file, bootstyle="secondary").pack(
                side=tk.LEFT, fill=tk.X, expand=True, padx=(2, 1))
            self.load_btn = ttk.Button(frow, text="Load", command=self.load_file, state=tk.DISABLED)
            self.load_btn.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(1, 2))
            ttk.Label(self.file_box, textvariable=self.file_var, font=("TkDefaultFont", 7), foreground="gray",
                      wraplength=160, justify=tk.LEFT).pack(fill=tk.X, padx=4)

        # ---- sample + fields
        self.sample_box = self._section("Sample")
        for label, var in (("Sample ID", self.sample_id_var), ("Notes", self.notes_var)):
            ttk.Label(self.sample_box, text=label, font=("TkDefaultFont", 8)).pack(anchor="w", padx=2)
            e = ttk.Entry(self.sample_box, textvariable=var, width=10)
            e.pack(fill=tk.X, padx=2)
            if var is self.sample_id_var:
                self.sample_id_entry = e
        self.common_box = ttk.Frame(self.sample_box)
        self.common_box.pack(fill=tk.X)
        self.fields_box = self._section("Measurement fields")
        self.filter_row = ttk.Frame(self.fields_box)
        ttk.Label(self.filter_row, text="Find", font=("TkDefaultFont", 8)).pack(side=tk.LEFT, padx=2)
        ttk.Entry(self.filter_row, textvariable=self.filter_var, width=10).pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.filter_var.trace_add("write", lambda *a: self._apply_filter())
        self.fields_inner = ttk.Frame(self.fields_box)
        self.fields_inner.pack(fill=tk.X)

        self._build_common()

    def _section(self, title):
        ttk.Label(self.inner, text=title.upper(), font=("TkDefaultFont", 7, "bold"), foreground="gray").pack(
            fill=tk.X, padx=2, pady=(8, 1))
        f = ttk.Frame(self.inner, relief=tk.GROOVE, borderwidth=1)
        f.pack(fill=tk.X, padx=1, pady=1)
        return f

    def _combo(self, parent, label, var, readonly=False):
        ttk.Label(parent, text=label, font=("TkDefaultFont", 8)).pack(anchor="w", padx=2)
        c = ttk.Combobox(parent, textvariable=var, state="readonly" if readonly else "normal", width=10)
        c.pack(fill=tk.X, padx=2, pady=(0, 2))
        return c

    def _on_canvas(self, e):
        self.canvas.itemconfig(self._win, width=e.width)
        for w in (self.hint, self.status_label):
            w.configure(wraplength=max(80, e.width - 24))

    def _wheel(self, on):
        def scroll(e):
            if e.num == 4 or (e.delta and e.delta > 0):
                self.canvas.yview_scroll(-1, "units")
            elif e.num == 5 or (e.delta and e.delta < 0):
                self.canvas.yview_scroll(1, "units")
        for ev in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            if on:
                self.canvas.bind_all(ev, scroll)
            else:
                self.canvas.unbind_all(ev)

    # ------------------------------------------------------------------ fields
    def _var(self, name):
        if name not in self.values:
            self.values[name] = tk.StringVar()
        return self.values[name]

    def _field_box(self, parent, f: Field):
        fr = ttk.Frame(parent)
        fr.pack(fill=tk.X, pady=1)
        ttk.Label(fr, text=f.display, font=("TkDefaultFont", 8)).pack(anchor="w", padx=2)
        var = self._var(f.name)
        if f.type == "choice" and f.choices:
            w = ttk.Combobox(fr, textvariable=var, values=list(f.choices), width=10)
        elif f.type == "boolean":
            w = ttk.Combobox(fr, textvariable=var, values=["Yes", "No"], width=10)
        else:
            w = ttk.Entry(fr, textvariable=var, width=10)
        w.pack(fill=tk.X, padx=2)
        w.bind("<FocusIn>", lambda e, ff=f: self._show_hint(ff))
        return fr

    def _show_hint(self, f: Field):
        self.hint_var.set(" · ".join(b for b in (f.unit, f.type) if b))

    def _build_common(self):
        for w in self.common_box.winfo_children():
            w.destroy()
        self._common = list(self.common_fields())
        for f in self._common:
            self._seen[f.name] = f
            self._field_box(self.common_box, f)

    def _build_device_fields(self):
        for w in self.fields_inner.winfo_children():
            w.destroy()
        self._boxes = {}
        common = {f.name for f in self._common}
        self._dev_fields = [f for f in self.device_fields(self.category, self.model) if f.name not in common
                            and f.name not in RESERVED]
        group = None
        for f in self._dev_fields:
            self._seen.setdefault(f.name, f)
            if f.group and f.group != group:
                group = f.group
                ttk.Label(self.fields_inner, text=group, font=("TkDefaultFont", 7, "bold"),
                          foreground="gray").pack(fill=tk.X, padx=2, pady=(5, 0))
            self._boxes[f.name] = {"frame": self._field_box(self.fields_inner, f), "field": f}
        if len(self._dev_fields) > 10:
            self.filter_row.pack(fill=tk.X, before=self.fields_inner)
        else:
            self.filter_row.pack_forget()
        self.filter_var.set("")
        if not self._dev_fields:
            ttk.Label(self.fields_inner, text="No measurement fields known for this device.\nUse Open Full Suite.",
                      font=("TkDefaultFont", 8), foreground="gray", justify=tk.LEFT).pack(fill=tk.X, padx=4, pady=4)

    def _apply_filter(self):
        typed = self.filter_var.get().strip().lower()
        for b in self._boxes.values():
            shown = (not typed) or typed in b["field"].display.lower()
            if shown and not b["frame"].winfo_ismapped():
                b["frame"].pack(fill=tk.X, pady=1)
            elif not shown and b["frame"].winfo_ismapped():
                b["frame"].pack_forget()

    # ------------------------------------------------------------------ device selection
    def _fill_categories(self):
        cats = list(self.categories())
        self.category_box.configure(values=cats)
        if cats:
            self.category_var.set(cats[0])
            self._on_category()
        else:
            self.category = self.model = None
            self._build_device_fields()
            self._show_connection()

    def _on_category(self):
        if self.driver:
            self.disconnect_device()
        self.category = self.category_var.get() or None
        mods = list(self.models(self.category)) if self.category else []
        self.model_box.configure(values=mods)
        self.model_var.set(mods[0] if mods else "")
        self._on_model()

    def _on_model(self):
        if self.driver:
            self.disconnect_device()
        self.model = self.model_var.get() or None
        self._build_device_fields()
        self._show_connection()

    def _show_connection(self):
        conn = self.connection(self.category, self.model) if self.category else {"kind": "none"}
        self._conn = conn
        kind = conn.get("kind", "serial")
        if kind == "none":
            self.param_frame.pack_forget()
        else:
            self.param_label.configure(text=conn.get("label") or "Port")
            self.param_frame.pack(fill=tk.X, pady=1, before=self.connect_btn.master)
            self.param_box.configure(values=self.scan_ports(kind))
        can = bool(self.category and self.model)
        self.connect_btn.configure(state=tk.NORMAL if can and not self.driver else tk.DISABLED)

    def scan(self):
        kind = (getattr(self, "_conn", {}) or {}).get("kind", "serial")
        ports = self.scan_ports(kind)
        self.param_box.configure(values=ports)
        if ports and not self.param_var.get():
            self.param_var.set(ports[0])
        self._set_status(f"{len(ports)} found" if ports else "Nothing found", None)

    # ------------------------------------------------------------------ connect / read / stream
    def _set_status(self, text, ok):
        self.status_var.set(text)
        self.dot.configure(fg=self.CONNECTED_COLOR if ok else (self.ERROR_COLOR if ok is False else self.IDLE_COLOR))

    def connect_device(self):
        if not (self.category and self.model):
            messagebox.showwarning("No device", "Choose a category and a model first.", parent=self.winfo_toplevel())
            return
        if self.driver:
            self.disconnect_device()
        try:
            driver, msg = self.open_device(self.category, self.model, self.param_var.get().strip())
        except Exception as e:
            self.driver = None
            self._set_status(f"{e}", False)
            messagebox.showerror("Connection failed", str(e), parent=self.winfo_toplevel())
            return
        if driver is None:
            self._set_status(msg or "Could not create the driver", False)
            return
        self.driver = driver
        self._set_status(msg or "Connected", True)
        self.connect_btn.configure(state=tk.DISABLED)
        self.disconnect_btn.configure(state=tk.NORMAL)
        self.read_btn.configure(state=tk.NORMAL)
        self.stream_btn.configure(state=tk.NORMAL if hasattr(driver, "start_streaming") else tk.DISABLED)

    def disconnect_device(self):
        if self.streaming:
            self.toggle_stream()
        d, self.driver = self.driver, None
        if d is not None:
            try:
                self.close_device(d)
            except Exception:
                pass
        self._set_status("Not connected", None)
        self.live_var.set("---")
        self.connect_btn.configure(state=tk.NORMAL if (self.category and self.model) else tk.DISABLED)
        self.disconnect_btn.configure(state=tk.DISABLED)
        self.read_btn.configure(state=tk.DISABLED)
        self.stream_btn.configure(state=tk.DISABLED, text="▶ Stream")

    def read_once(self):
        if not self.driver:
            return
        try:
            data = self.read_device(self.driver, self.category, self.model)
        except Exception as e:
            self._set_status(f"Read failed: {e}", False)
            return
        if not data:
            self._set_status("No data received", False)
            return
        self._on_data(data)

    def toggle_stream(self):
        if not self.driver or not hasattr(self.driver, "start_streaming"):
            return
        if not self.streaming:
            self.driver.start_streaming(lambda d: self.scheduler.schedule(lambda: self._on_data(d)))
            self.streaming = True
            self.stream_btn.configure(text="⏹ Stop")
        else:
            if hasattr(self.driver, "stop_streaming"):
                self.driver.stop_streaming()
            self.streaming = False
            self.stream_btn.configure(text="▶ Stream")

    def _on_data(self, data):
        """A reading arrived: show it live and put what it maps to into the fields."""
        try:
            vals, live = self.map_reading(self.category, self.model, data)
        except Exception as e:
            self._set_status(f"Could not read the data: {e}", False)
            return
        if live:
            self.live_var.set(live)
        self.set_values(vals)

    def set_values(self, vals):
        for k, v in (vals or {}).items():
            if v is None or v == "":
                continue
            self._var(k).set(v if isinstance(v, str) else (f"{v:.4g}" if isinstance(v, float) else str(v)))

    # ------------------------------------------------------------------ file import
    def choose_file(self):
        fmts = list(self.import_formats())
        types = [(lab, pat) for lab, pat in fmts] + [("All files", "*.*")]
        path = filedialog.askopenfilename(title="Choose an instrument file", filetypes=types,
                                          parent=self.winfo_toplevel())
        if path:
            self.file_path = path
            self.file_var.set(os.path.basename(path))
            self.load_btn.configure(state=tk.NORMAL)

    def load_file(self):
        if not self.file_path:
            return
        try:
            vals, msg = self.import_file(self.file_path)
        except Exception as e:
            self._set_status(f"Import failed: {e}", False)
            messagebox.showerror("Import failed", str(e), parent=self.winfo_toplevel())
            return
        self.set_values(vals)
        self._set_status(msg or "File loaded", True if vals else None)

    # ------------------------------------------------------------------ the row
    def all_fields(self):
        """Every field shown so far, not only those of the selected device: a sample is usually measured with several
        devices (calipers, then a balance, then GNSS) and the row must keep what was typed or read for all of them."""
        return list(self._seen.values())

    def collect(self):
        row, problems = {}, []
        for f in self.all_fields():
            v = self.values.get(f.name)
            val = v.get().strip() if v is not None else ""
            if not val:
                continue
            ptype = f.type if f.type in ("number", "boolean", "choice") else "text"
            value, why = parse_value(val, ptype, f.choices if ptype == "choice" else None)
            if why:
                problems.append(f"{f.name}: '{val[:20]}' {why}")
            row[f.name] = value
        return row, problems

    def commit(self):
        sid = self.sample_id_var.get().strip()
        if not sid:
            messagebox.showerror("Error", "Sample ID is required", parent=self.winfo_toplevel())
            self.sample_id_entry.focus()
            return False
        extra, problems = self.collect()
        if problems and not messagebox.askyesno(
                "Hardware entry", "Some values do not look right:\n\n" + "\n".join(problems[:6])
                + "\n\nAdd the row anyway?", parent=self.winfo_toplevel()):
            return False
        row = {"Sample_ID": sid, "Notes": self.notes_var.get().strip()}
        row.update({k: v for k, v in extra.items() if k not in RESERVED})
        row = self.build_row(row)
        self.app.data_hub.add_samples([row])
        self.clear_values()
        self.sample_id_entry.focus()
        return True

    def clear_values(self):
        self.sample_id_var.set("")
        self.notes_var.set("")
        for v in self.values.values():
            v.set("")
        self.live_var.set("---" if not self.driver else self.live_var.get())
        self.hint_var.set("")

    # ------------------------------------------------------------------ navigation
    def _back(self):
        self.on_back()

    def _open_full(self):
        self.entry["open_full"]()

    def destroy(self):
        try:
            if self.driver:
                self.disconnect_device()
        except Exception:
            pass
        self.scheduler.stop()
        super().destroy()
