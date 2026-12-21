"""
Left panel of the Materials Characterization hardware suite (plugins/hardware/materials_characterization_unified_suite.py).

The suite keeps its instrument table, its connection code (_hw_try_connect, _connect_serial / gpib / ethernet / usb_hid),
its acquisition code (_hw_read_from_driver) and all its file parsers (_dispatch_file, _parse_*) as methods of
MaterialsCharacterizationSuitePlugin. Those methods only need a plugin object, not its window, so this panel builds one
headless (self._plug()) and calls them. The row is the suite's own dataclass .to_dict(), the same as "Send to Table".

  Category      the 9 techniques of the suite: AFM, Nanoindentation, Mechanical Testing, BET Surface Area,
                DLS/Zeta Potential, Rheology, Thermal Conductivity, Microhardness, Profilometry
  Model         the suite's instrument list for that technique (table copied from the suite's _build_ui, see MODELS)
  Connect       exactly the suite's routing: GPIB (pyvisa), Ethernet (TCP socket), USB-HID, otherwise serial (pyserial)
  Read          the suite's acquisition (_hw_read_from_driver), in a background thread because it waits for the
                instrument (up to minutes). The suite implements it for Nanoindentation, Mechanical Testing, Rheology,
                Thermal Conductivity, Microhardness and Profilometry. For AFM, BET and DLS it raises
                NotImplementedError; use File import or Open Full Suite for those.
  Fields        the scalar columns of the technique's to_dict() (curves/arrays are kept in the data object and are
                written into the row by to_dict() when the data came from a Read or from File import)
  File import   the suite's own parsers (Bruker SPM, Park NHF, Asylum IBW, JPK, Hysitron HLD, text/Excel sniffing:
                Micromeritics, Quantachrome, Malvern CSV/ZS3, nanoindentation, TA/Anton Paar rheology ...)
"""
import threading
from datetime import datetime
from pathlib import Path

from ui.left_panel_hw import Field, SuitePanelBase, default_scan_ports

# Instrument table: copy of self._hw_instrument_map in MaterialsCharacterizationSuitePlugin._build_ui
# (materials_characterization_unified_suite.py, ~line 5594). The test compares it with the suite file.
MODELS = {
    "AFM": ["Bruker Dimension Icon (SCPI/GPIB)", "Bruker Multimode 8 (SCPI/GPIB)", "Park NX10 (Ethernet)",
            "Asylum MFP-3D (Igor/USB)", "JPK NanoWizard 4 (USB)", "Generic AFM (CSV output)"],
    "Nanoindentation": ["Hysitron TI-980 (USB-HID)", "Hysitron TI-Premier (USB-HID)",
                        "MTS Nano Indenter G200 (GPIB)", "KLA iNano (USB)", "Bruker Hysitron (USB-HID)"],
    "Mechanical Testing": ["Instron 5900 Series (RS-232/USB)", "Instron 68xx Electropuls (Ethernet)",
                           "MTS Criterion (RS-232)", "Zwick/Roell Z series (RS-232)", "Shimadzu AGX-V (RS-232)"],
    "BET Surface Area": ["Micromeritics ASAP 2020 (RS-232)", "Micromeritics TriStar 3020 (RS-232)",
                         "Quantachrome Nova 2200e (RS-232)", "Quantachrome Autosorb-iQ (RS-232)",
                         "Micromeritics ASAP 2460 (Ethernet)"],
    "DLS/Zeta Potential": ["Malvern Zetasizer Nano ZS (USB)", "Malvern Zetasizer Ultra (USB)",
                           "Malvern Nano S (USB)", "Brookhaven NanoBrook (USB)"],
    "Rheology": ["TA Instruments DHR-3 (USB/Ethernet)", "TA Instruments AR-G2 (USB)",
                 "Anton Paar MCR 702 (USB/Ethernet)", "Anton Paar MCR 302 (USB)", "Malvern Kinexus (USB)",
                 "Brookfield DV-III+ (RS-232)"],
    "Thermal Conductivity": ["Netzsch LFA 457 (RS-232/Ethernet)", "Netzsch LFA 467 (Ethernet)", "C-Therm TCi (USB)",
                             "LAMBDA Hot-Disk TPS 2500S (USB)", "TA Instruments DTC-300 (RS-232)"],
    "Microhardness": ["Struers DuraScan 70G5 (USB/Ethernet)", "Wilson VH3300 (USB)", "Buehler Wilson VH1202 (RS-232)",
                      "Leco LM810 (USB)", "Mitutoyo HM-200 (RS-232/USB)"],
    "Profilometry": ["Bruker DektakXT (USB)", "KLA Tencor P-7 (GPIB)", "Mitutoyo SJ-410 (RS-232/USB)",
                     "Taylor Hobson Form Talysurf (RS-232)", "Zygo NewView 9000 (Ethernet)"],
}

# Labels of the two acquisition parameters per technique: _hw_on_technique_change (suite, ~line 5806)
ACQ_LABELS = {
    "AFM": (("Scan size", "µm"), ("Set point", "V")),
    "Nanoindentation": (("Max load", "mN"), ("Load rate", "mN/s")),
    "Mechanical Testing": (("Test speed", "mm/min"), ("Max force", "N")),
    "BET Surface Area": (("Final pressure", "P/P₀"), ("Dose volume", "cm³")),
    "DLS/Zeta Potential": (("Runs", ""), ("Duration", "s")),
    "Rheology": (("Max shear rate", "1/s"), ("Points/decade", "")),
    "Thermal Conductivity": (("T max", "°C"), ("Ramp rate", "°C/min")),
    "Microhardness": (("Load", "gf"), ("Dwell time", "s")),
    "Profilometry": (("Scan length", "mm"), ("Speed", "mm/s")),
}
# For these two techniques the first acquisition parameter IS a column the row carries (to_dict: Crosshead_mm_min, Scan_mm)
P1_IS_COLUMN = {"Mechanical Testing": "Crosshead_mm_min", "Profilometry": "Scan_mm"}
NOT_IMPLEMENTED = ("AFM", "BET Surface Area", "DLS/Zeta Potential")      # _hw_read_from_driver raises for these
DEFAULT_AVERAGES = 3                                                      # suite default of the Averages box

N = "number"
# Scalar columns of each technique = the keys of its dataclass to_dict() without Timestamp / Sample_ID / Instrument and
# without the array columns (those are written by to_dict() itself from the data object).
# (name, label, unit, type, choices)
FIELDS = {
    "AFM": [("Scan_Size_um", "Scan size", "µm", N), ("Pixels", "Pixels", "", N), ("Sa_nm", "Sa", "nm", N),
            ("Sq_nm", "Sq", "nm", N), ("Sz_nm", "Sz", "nm", N), ("Ssk", "Ssk", "", N), ("Sku", "Sku", "", N),
            ("Sdr_pct", "Sdr", "%", N), ("Grain_Count", "Grain count", "", N)],
    "Nanoindentation": [("Tip", "Tip", "", "choice", ["Berkovich", "Cube corner", "Conical", "Spherical", "Vickers"]),
                        ("Hardness_GPa", "Hardness", "GPa", N), ("Modulus_GPa", "Modulus", "GPa", N),
                        ("Reduced_Modulus_GPa", "Reduced modulus", "GPa", N), ("Max_Load_mN", "Max load", "mN", N),
                        ("Contact_Depth_nm", "Contact depth", "nm", N), ("Stiffness_mN_nm", "Stiffness", "mN/nm", N),
                        ("Pop_ins", "Pop-ins", "", "text"), ("Fit_R²", "Fit R²", "", N)],
    "Mechanical Testing": [("Test_Type", "Test type", "", "choice", ["Tensile", "Compression", "Flexure"]),
                           ("Sample_Geometry", "Sample geometry", "", "text"),
                           ("Gauge_Length_mm", "Gauge length", "mm", N), ("Crosshead_mm_min", "Crosshead speed", "mm/min", N),
                           ("E_GPa", "Young's modulus", "GPa", N), ("Yield_MPa", "Yield stress", "MPa", N),
                           ("UTS_MPa", "UTS", "MPa", N), ("Elongation_%", "Elongation at break", "%", N),
                           ("Toughness_MJ_m3", "Toughness", "MJ/m³", N), ("File", "File", "", "text")],
    "BET Surface Area": [("Adsorbate", "Adsorbate", "", "choice", ["N2", "Ar", "CO2", "Kr"]),
                         ("Mass_g", "Sample mass", "g", N), ("BET_Surface_m2_g", "BET surface area", "m²/g", N),
                         ("BET_C", "BET C", "", N), ("BET_R²", "BET R²", "", N),
                         ("Micropore_Volume_cc_g", "Micropore volume", "cm³/g", N),
                         ("External_SA_m2_g", "External surface area", "m²/g", N),
                         ("DR_Volume_cc_g", "DR volume", "cm³/g", N), ("DR_Energy_kJ_mol", "DR energy", "kJ/mol", N),
                         ("HK_Pore_Size_nm", "HK pore size", "nm", N), ("BJH_Pore_Size_nm", "BJH pore size", "nm", N),
                         ("BJH_Pore_Volume_cc_g", "BJH pore volume", "cm³/g", N),
                         ("Rouquerol_Passed", "Rouquerol criteria passed", "", "choice", ["Yes", "No"]),
                         ("Rouquerol_Range", "Rouquerol range (P/P₀)", "", "text")],
    "DLS/Zeta Potential": [("Dispersant", "Dispersant", "", "choice", ["water", "ethanol", "PBS"]),
                           ("Temperature_C", "Temperature", "°C", N), ("Z_Average_nm", "Z-average", "nm", N),
                           ("PDI", "PDI", "", N), ("Intercept", "Intercept", "", N), ("Fit_R²", "Fit R²", "", N),
                           ("Peaks", "Peaks", "", "text"), ("D10_nm", "D10", "nm", N), ("D50_nm", "D50", "nm", N),
                           ("D90_nm", "D90", "nm", N), ("Span", "Span", "", N), ("Zeta_mV", "Zeta potential", "mV", N),
                           ("Conductivity_ms_cm", "Conductivity", "mS/cm", N)],
    "Rheology": [("Geometry", "Geometry", "", "text"), ("Model", "Model", "", "text"),
                 ("η₀_Pa_s", "η₀", "Pa·s", N), ("η∞_Pa_s", "η∞", "Pa·s", N), ("n", "n", "", N), ("λ_s", "λ", "s", N),
                 ("τ₀_Pa", "Yield stress τ₀", "Pa", N), ("R²", "R²", "", N),
                 ("Thixotropy_Area", "Thixotropy area", "Pa/s", N)],
    "Thermal Conductivity": [("Method", "Method", "", "text"), ("k_RT_W_mK", "k (room temp.)", "W/m·K", N),
                             ("α_mm2_s", "α (diffusivity)", "mm²/s", N), ("cp_J_gK", "cp", "J/g·K", N),
                             ("Density_g_cm3", "Density", "g/cm³", N), ("T_Range", "Temperature range", "", "text"),
                             ("Fit_R²", "Fit R²", "", N), ("File", "File", "", "text")],
    "Microhardness": [("Scale", "Scale", "", "choice", ["HV", "HK", "HRC", "HRB"]), ("N_Indents", "Indents", "", N),
                      ("Mean_HV", "Mean hardness", "", N), ("Std_HV", "Std. dev.", "", N), ("Min_HV", "Min", "", N),
                      ("Max_HV", "Max", "", N), ("Hardness_MPa", "Hardness", "MPa", N), ("File", "File", "", "text")],
    "Profilometry": [("Mode", "Mode", "", "choice", ["contact", "optical", "confocal", "AFM"]),
                     ("Scan_mm", "Scan length", "mm", N), ("Ra_um", "Ra", "µm", N), ("Rq_um", "Rq", "µm", N),
                     ("Rz_um", "Rz", "µm", N), ("Rsk", "Rsk", "", N), ("Rku", "Rku", "", N),
                     ("Rsm_mm", "Rsm", "mm", N), ("Sa_um", "Sa", "µm", N), ("Sq_um", "Sq", "µm", N),
                     ("File", "File", "", "text")],
}
# the value shown big under the Read button: (field, short label)
HEADLINE = {
    "AFM": [("Sa_nm", "Sa", "nm"), ("Sq_nm", "Sq", "nm")],
    "Nanoindentation": [("Hardness_GPa", "H", "GPa"), ("Modulus_GPa", "E", "GPa")],
    "Mechanical Testing": [("UTS_MPa", "UTS", "MPa"), ("E_GPa", "E", "GPa")],
    "BET Surface Area": [("BET_Surface_m2_g", "BET", "m²/g")],
    "DLS/Zeta Potential": [("Z_Average_nm", "Z-avg", "nm"), ("PDI", "PDI", "")],
    "Rheology": [("η₀_Pa_s", "η₀", "Pa·s"), ("n", "n", "")],
    "Thermal Conductivity": [("k_RT_W_mK", "k", "W/m·K")],
    "Microhardness": [("Mean_HV", "mean", ""), ("N_Indents", "n", "")],
    "Profilometry": [("Ra_um", "Ra", "µm"), ("Rq_um", "Rq", "µm")],
}
ACQ = "Acq_"            # prefix of the acquisition-setting boxes; they are settings, not columns, and never go into a row
AVG = "Acq_Averages"

FORMATS = [("All supported", "*.spm *.001 *.002 *.003 *.nhf *.ibw *.jpk *.jpk-force *.hld *.txt *.dat *.csv *.xls "
                             "*.xlsx *.asc *.zs3"),
           ("AFM (Bruker/Asylum/Park/JPK)", "*.spm *.001 *.002 *.nhf *.ibw *.jpk *.jpk-force"),
           ("Nanoindentation (Hysitron/MTS/KLA)", "*.hld *.txt *.dat *.csv"),
           ("BET (Micromeritics/Quantachrome)", "*.txt *.csv *.xls *.xlsx *.dat"),
           ("DLS (Malvern Zetasizer)", "*.csv *.zs3 *.txt"),
           ("Rheology (TA/Anton Paar)", "*.txt *.csv *.xls *.xlsx")]


class Panel(SuitePanelBase):
    STEM = "materials_characterization_unified_suite"

    def __init__(self, parent, app, entry, on_back):
        self._plugin = None
        self._item = None               # last data object (from Read or File import) the next row is built from
        self._item_tech = None
        self._busy = False
        super().__init__(parent, app, entry, on_back)

    # ------------------------------------------------------------ the suite's plugin object, headless
    def _plug(self):
        """The suite's MaterialsCharacterizationSuitePlugin without its window: parsers, connection and acquisition
        code of the suite live in its methods (they only use self.status_var / technique_var / hw_model_var)."""
        if self._plugin is None:
            self._plugin = self.suite.MaterialsCharacterizationSuitePlugin(self.app)
        return self._plugin

    # ------------------------------------------------------------ devices
    def categories(self):
        return list(self._plug().techniques)

    def models(self, category):
        return list(MODELS.get(category, []))

    def _route(self, model, port=""):
        """Same order as the suite's _hw_try_connect (materials_characterization_unified_suite.py ~line 6025)."""
        if "GPIB" in model:
            return "gpib"
        if "Ethernet" in model or (port or "").count(".") == 3:
            return "ethernet"
        if "USB-HID" in model or "HID" in model:
            return "hid"
        return "serial"

    def connection(self, category, model):
        r = self._route(model or "")
        if r == "hid":
            return {"kind": "none", "label": ""}            # the suite finds the device by its model name, no address
        if r == "gpib":
            return {"kind": "usb", "label": "GPIB address or VISA resource"}
        if r == "ethernet":
            return {"kind": "usb", "label": "IP address[:port]"}
        return {"kind": "serial", "label": "Serial port"}

    def scan_ports(self, kind):
        r = self._route(self.model or "")
        if r == "gpib":                                     # VISA resources, if pyvisa is installed
            try:
                import pyvisa
                return list(pyvisa.ResourceManager().list_resources())
            except Exception:
                return []
        if r == "ethernet":
            return []
        return default_scan_ports()

    def open_device(self, category, model, param):
        r = self._route(model, param)
        if r != "hid" and not param:
            raise ValueError({"gpib": "Enter the GPIB address (e.g. 5) or a VISA resource name.",
                              "ethernet": "Enter the instrument's IP address (optionally IP:port).",
                              "serial": "Choose or type the serial port (use Scan)."}[r])
        plug = self._plug()
        try:
            ok, msg, driver = plug._hw_try_connect(category, model, param)
        except ImportError as e:
            raise RuntimeError(f"A library for this connection is missing: {e}")
        if not ok or driver is None:
            raise RuntimeError(msg)
        self._set_instrument(model)
        return driver, msg

    def close_device(self, driver):
        """The suite's _hw_disconnect only calls .close(); the Ethernet driver is a dict that holds a socket."""
        if isinstance(driver, dict) and driver.get("socket") is not None:
            driver["socket"].close()
        elif hasattr(driver, "close"):
            driver.close()

    def read_device(self, driver, category, model):
        """One acquisition, as the suite's _hw_acquire does. Blocks until the instrument is done (see read_once)."""
        if category in NOT_IMPLEMENTED:
            raise NotImplementedError(f"The suite has no live acquisition for {category}. Use File import for this "
                                      f"instrument's files, or Open Full Suite.")
        acq = self._acquisition(category)
        plug = self._plug()
        plug.hw_model_var = self._tkvar(model)               # _hw_read_from_driver reads the model name from here
        plug.technique_var.set(category)
        sid = self.sample_id_var.get().strip() or f"HW_{datetime.now().strftime('%H%M%S')}"
        data = plug._hw_read_from_driver(category, driver, sid, acq["n_avg"], acq["p1"], acq["p2"])
        if data is not None:
            self._analyse(data)
        return data

    def _tkvar(self, value):
        import tkinter as tk
        return tk.StringVar(master=self, value=value)

    def _acquisition(self, category):
        """The acquisition settings typed in the boxes: (p1, p2, averages) in the form the suite's code expects."""
        (l1, u1), (l2, u2) = ACQ_LABELS.get(category, (("Parameter 1", ""), ("Parameter 2", "")))
        n1 = P1_IS_COLUMN.get(category, ACQ + "P1")
        p1 = self._var(n1).get().strip()
        p2 = self._var(ACQ + "P2").get().strip()
        if not p1:
            raise ValueError(f"Fill in '{l1}' ({u1}) first.")
        if not p2:
            raise ValueError(f"Fill in '{l2}' ({u2}) first.")
        try:
            float(p1)
            float(p2)
            if category == "Rheology":
                int(float(p2))
        except ValueError:
            raise ValueError(f"'{l1}' and '{l2}' must be numbers.")
        if category == "Rheology":
            p2 = str(int(float(p2)))                         # the suite does int(p2)
        avg = self._var(AVG).get().strip() if category == "Nanoindentation" else ""
        return {"p1": p1, "p2": p2, "n_avg": int(float(avg)) if avg else DEFAULT_AVERAGES}

    def read_once(self):
        """Read in a thread: the suite's acquisition sleeps while the instrument works (seconds to minutes)."""
        if not self.driver or self._busy:
            return
        cat, model, driver = self.category, self.model, self.driver
        try:
            if cat not in NOT_IMPLEMENTED:
                self._acquisition(cat)                       # validate the boxes on the Tk thread
        except ValueError as e:
            self._set_status(str(e), False)
            return
        self._busy = True
        self.read_btn.configure(state="disabled")
        self._set_status("Acquiring... the instrument is working", None)

        def work():
            try:
                res, err = self.read_device(driver, cat, model), None
            except Exception as e:                           # shown in the status line, never raised
                res, err = None, e
            self.scheduler.schedule(lambda: self._read_done(driver, cat, model, res, err))
        threading.Thread(target=work, daemon=True).start()

    def _read_done(self, driver, cat, model, data, err):
        self._busy = False
        if self.driver is not driver:                        # disconnected or device changed meanwhile
            return
        self.read_btn.configure(state="normal")
        if err is not None:
            self._set_status(f"Read failed: {err}", False)
        elif data is None:
            self._set_status("No data returned by the instrument", False)
        else:
            self._set_status("Acquired", True)
            self._on_data(data)

    # ------------------------------------------------------------ fields
    def common_fields(self):
        return [Field("Instrument", "Instrument / model")]

    def _set_instrument(self, name):
        self._var("Instrument").set(name)

    def device_fields(self, category, model):
        out = []
        for spec in FIELDS.get(category, []):
            name, label, unit, typ = spec[:4]
            choices = spec[4] if len(spec) > 4 else None
            out.append(Field(name, label, unit, typ, choices, group="Results (columns of the table)"))
        (l1, u1), (l2, u2) = ACQ_LABELS.get(category, (("Parameter 1", ""), ("Parameter 2", "")))
        if category in NOT_IMPLEMENTED:
            return out
        acq = []
        if category not in P1_IS_COLUMN:
            acq.append(Field(ACQ + "P1", l1, u1, N, group="Acquisition settings (for Read, not written)"))
        else:                                                 # a real column that the Read also uses
            col = P1_IS_COLUMN[category]
            out = [f for f in out if f.name != col]
            acq.append(Field(col, l1, u1, N, group="Acquisition settings (for Read)"))
        acq.append(Field(ACQ + "P2", l2, u2, N))
        if category == "Nanoindentation":
            acq.append(Field(AVG, "Averages", "", N))
        return acq + out

    def map_reading(self, category, model, data):
        """data is one of the suite's data objects (NanoindentationData, MicrohardnessData ...)."""
        row = data.to_dict()
        wanted = {f[0] for f in FIELDS.get(category, [])}
        vals = {k: v for k, v in row.items() if k in wanted and v not in ("", None)}
        if row.get("Instrument") and self._tech_of(data) == category:
            vals["Instrument"] = row["Instrument"]
        if row.get("Sample_ID") and not self.sample_id_var.get().strip():
            self.sample_id_var.set(row["Sample_ID"])
        self._item, self._item_tech = data, category
        parts = []
        for name, short, unit in HEADLINE.get(category, []):
            if row.get(name):
                parts.append(f"{short} {row[name]}{(' ' + unit) if unit else ''}")
        n = self._points(data)
        live = ", ".join(parts) or "data acquired, not analysed"
        return vals, live + (f"  ({n} pts, goes into the next row)" if n else "  (goes into the next row)")

    @staticmethod
    def _points(data):
        for a in ("displacement_nm", "displacement_mm", "relative_pressure", "size_nm", "shear_rate_s",
                  "temperature_c", "hardness_values", "x_um", "height_data"):
            v = getattr(data, a, None)
            if v is not None and hasattr(v, "__len__"):
                return len(v)
        return 0

    def _tech_of(self, data):
        s = self.suite
        for cls, tech in (("AFMImage", "AFM"), ("NanoindentationData", "Nanoindentation"),
                          ("MechanicalTestData", "Mechanical Testing"), ("BETIsotherm", "BET Surface Area"),
                          ("DLSData", "DLS/Zeta Potential"), ("RheologyData", "Rheology"),
                          ("ThermalConductivityData", "Thermal Conductivity"), ("MicrohardnessData", "Microhardness"),
                          ("ProfilometryData", "Profilometry")):
            if isinstance(data, getattr(s, cls)):
                return tech
        return None

    def _on_model(self):
        super()._on_model()
        if self.model:
            self._set_instrument(self.model)
        if self._item_tech != self.category:                  # a loaded file/reading belongs to its technique
            self._item = None

    # ------------------------------------------------------------ analysis: what the suite does when data is registered
    def _analyse(self, data):
        """Same steps as the suite's _register_data (~line 6842) plus the analyses its own test-data path runs, so the
        result columns are filled. A step that fails leaves its columns empty; the names are returned."""
        failed = []

        def run(name, *args):
            try:
                getattr(data, name)(*args)
            except Exception as e:
                failed.append(f"{name}: {e}")
        s = self.suite
        if isinstance(data, s.AFMImage):
            run("calculate_areal_parameters")
        elif isinstance(data, s.NanoindentationData):
            run("extract_unloading")
            run("oliver_pharr")
            run("detect_pop_ins")
        elif isinstance(data, s.MechanicalTestData):
            run("calculate_properties")
        elif isinstance(data, s.BETIsotherm):
            for m in ("check_rouquerol_criteria", "calculate_bet", "t_plot", "dubinin_radushkevich", "bjh"):
                run(m)
        elif isinstance(data, s.DLSData):
            if data.correlation_time_us is not None:
                run("fit_correlation")
                run("calculate_z_average")
            if data.size_nm is not None:
                run("detect_peaks")
                run("calculate_percentiles")
        elif isinstance(data, s.RheologyData):
            run("fit_carreau_yasuda")
        elif isinstance(data, s.MicrohardnessData):
            run("calculate_statistics")
        elif isinstance(data, s.ProfilometryData):
            run("calculate_roughness")
        self._analysis_failed = failed
        return failed

    # ------------------------------------------------------------ file import
    def import_formats(self):
        return list(FORMATS)

    def import_file(self, path):
        plug = self._plug()
        plug.technique_var.set(self.category or "AFM")        # the suite's sniffer uses it as a last-resort hint
        p = Path(path)
        data = plug._dispatch_file(p)
        if not data:
            raise ValueError(f"Could not read {p.name}: {plug.status_var.get() or 'format not recognised'}. "
                             f"Check the file, or choose the technique of the file first.")
        tech = self._tech_of(data)
        if tech is None:
            raise ValueError("The file gave an unknown kind of data.")
        note = ""
        if tech != self.category:                             # the file decides which technique's fields to show
            self.category_var.set(tech)
            self._on_category()
            note = f" Switched to {tech}."
        failed = self._analyse(data)
        vals, live = self.map_reading(tech, self.model, data)
        self.live_var.set(live)
        msg = f"Loaded {p.name} as {tech}.{note}"
        if failed:
            msg += f" Not computed: {'; '.join(failed)[:140]}."
        return vals, msg

    # ------------------------------------------------------------ the row
    def clear_values(self):
        super().clear_values()
        self._item = None
        self._item_tech = None

    def build_row(self, values):
        """Same columns as 'Send to Table' in the full suite: the data object's to_dict() + Data_Source. Without a
        data object (typed values only) the row has the technique's columns that were filled in."""
        v = dict(values)
        cat = self.category
        names = {f[0] for f in FIELDS.get(cat, [])} | {"Instrument"}
        item = self._item if (self._item is not None and self._item_tech == cat) else None
        if item is not None:
            row = {k: ("" if x is None else x if isinstance(x, str) else str(x)) for k, x in item.to_dict().items()}
            row["Data_Source"] = "Measured / imported"
        else:
            row = {"Timestamp": datetime.now().isoformat()}
            row["Data_Source"] = "Manual entry (left panel)"
        row["Sample_ID"] = v.get("Sample_ID", "") or row.get("Sample_ID", "")
        for k, x in v.items():
            if k in ("Sample_ID", "Notes") or k.startswith(ACQ) or k not in names:
                continue
            row[k] = self._keep_or_replace(row.get(k), x)
        if v.get("Notes"):
            row["Notes"] = v["Notes"]
        return {k: ("" if x is None else x if isinstance(x, str) else str(x)) for k, x in row.items()}

    @staticmethod
    def _keep_or_replace(old, new):
        """The suite formats its numbers ('5.000'); keep that text unless the user really changed the value."""
        if old not in (None, ""):
            try:
                if float(old) == float(new):
                    return old
            except (TypeError, ValueError):
                if str(old) == str(new):
                    return old
        return new
