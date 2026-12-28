"""
Left panel of the Archaeology & Archaeometry hardware suite (plugins/hardware/archaeology_archaeometry_unified_suite.py).

This suite has no device table and no factory: its instruments are listed inside the tab builders of the window, and its
drivers are chosen by name inside the connect callbacks. The lists below repeat those lists (the suite file and line is
named at each one) and the drivers are the suite's own module-level classes, called through `self.suite`. A row made here
is `ArchaeoMeasurement.to_dict()`, the same columns "Send to table" in the full suite writes.

  Category        what the panel does
  XRD             file import only (XRDParser, find_peaks_xrd, match_mineral)
  SEM / EDS       file import only (EMSAParser, SPX / CSV spectra, identify_elements)
  Micro-XRF       file import only (element table CSV / XLSX / TXT)
  Micro-CT        file import only (SkyScan LOG, Nikon XTEKCT, TIFF)
  OSL / TL        live control removed (no public protocol); age / dose / protocol are typed.
                  file import: BIN / BINX / SEQ (parsed and counted; the suite derives no table column from them)
  GPR             file import only (GPRParser: DZT, DT1, RD3)
  Gradiometer     live: Bartington Grad601 (serial; Sensys MXPDA removed) -> Grad_nT, Grad_X, Grad_Y
  Total Station   live: Leica GeoCom (serial or TCP), generic NMEA (Trimble SDR removed) -> TS_Northing, TS_Easting, TS_Elevation, TS_PointID
  Colorimetry     live: X-Rite i1Pro (ArgyllCMS) (Konica Minolta CM removed) -> Color_L, Color_a, Color_b, Munsell

Not covered here (leave it to Open Full Suite): plots and radargrams, the "Test" button of each driver, the OSL
glow-curve picture, the micro-XRF map view.
"""
import re
from datetime import datetime
from pathlib import Path

from ui.left_panel_hw import Field, SuitePanelBase

# ---- instrument lists: repeated from the tab builders of the suite (they are not module constants there)
XRD_MODELS = ["Auto-detect from file", "Bruker D2 Phaser", "Bruker D8 Advance", "Rigaku MiniFlex",     # suite _build_tab_xrd, ~l.1983
              "Rigaku SmartLab", "PANalytical X'Pert", "PANalytical Empyrean", "Shimadzu XRD-6100",
              "Generic XY (2-col ASCII)"]
SEM_MODELS = ["Thermo Phenom Desktop", "JEOL JSM", "Hitachi SEM", "Tescan MIRA/VEGA",                    # _build_tab_sem_ct, ~l.2092
              "Generic (file import)"]
UXRF_MODELS = ["Bruker M4 Tornado", "Bruker M4 SYNERGY", "Horiba XGT-9000",                              # _build_tab_uxrf, ~l.2175
               "Olympus Vanta (mapping mode)", "Generic (file import)"]
CT_MODELS = ["Bruker SkyScan 1172/2011", "Bruker SkyScan 1275/1275+", "Nikon Metris XT",                 # _build_tab_sem_ct, ~l.2118
             "Generic TIFF stack"]
OSL_MODELS = ["Risø DA-20", "Lexsyg Research", "Lexsyg Smart", "File import only"]                       # _build_tab_osl, ~l.2236
OSL_PROTOCOLS = ["SAR-OSL", "SAR-IRSL", "MAR-OSL", "TL", "pIRIR50", "pIRIR290", "MAAD"]                  # _build_tab_osl, ~l.2290
GPR_MODELS = ["GSSI SIR-3000/4000", "GSSI SIR-30/4000U", "Sensors & Software Noggin 250/500",           # _build_tab_gpr_grad, ~l.2349
              "Malå ProEx / CX", "Impulse Radar Raptor"]
GRAD_MODELS = ["Bartington Grad601", "Bartington Grad601-2", "Sensys MXPDA"]                             # ~l.2378
TS_PROTOCOLS = ["Leica GeoCom (serial)", "Leica GeoCom (TCP/IP)", "Trimble SDR", "Generic NMEA"]        # _build_tab_survey, ~l.2447
COLOR_MODELS = ["Konica Minolta CM-2600d", "Konica Minolta CM-700d", "X-Rite i1Pro", "X-Rite i1Pro 2"]  # ~l.2483

CATEGORIES = {
    "XRD": XRD_MODELS,
    "SEM / EDS": SEM_MODELS,
    "Micro-XRF": UXRF_MODELS,
    "Micro-CT": CT_MODELS,
    "OSL / TL": OSL_MODELS,
    "GPR": GPR_MODELS,
    "Gradiometer": GRAD_MODELS,
    "Total Station": TS_PROTOCOLS,
    "Colorimetry": COLOR_MODELS,
}
LIVE = ("OSL / TL", "Gradiometer", "Total Station", "Colorimetry")      # categories with a driver in the suite
GPR_VELOCITY_M_NS = 0.1                                                 # the suite's default (its velocity box starts at 0.1)


def _flt(v):
    try:
        return float(v) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _txt(v):
    return "" if v is None else str(v)


class Panel(SuitePanelBase):
    STEM = "archaeology_archaeometry_unified_suite"

    def __init__(self, *a, **k):
        self._ts_n = 0                  # points measured so far (default point ids P1, P2 ...)
        self._next_pid = None           # id proposed for the next point (suite _ts_measure, ~l.3340)
        super().__init__(*a, **k)

    # ------------------------------------------------------------ devices
    def categories(self):
        return list(CATEGORIES)

    def models(self, category):
        return list(CATEGORIES.get(category, []))

    def connection(self, category, model):
        if category == "Total Station":
            if model and "TCP" in model:
                return {"kind": "tcp", "label": "Host (port 1212)"}
            return {"kind": "serial", "label": "Port"}
        if category == "OSL / TL" and model and "File" in model:
            return {"kind": "none", "label": ""}
        if category == "Colorimetry" and model and "i1Pro" in model:
            return {"kind": "none", "label": ""}            # read through ArgyllCMS spotread
        if category in ("OSL / TL", "Gradiometer", "Colorimetry"):
            return {"kind": "serial", "label": "Port"}
        return {"kind": "none", "label": ""}

    def open_device(self, category, model, param):
        s = self.suite
        if category not in LIVE or (category == "OSL / TL" and "File" in (model or "")):
            raise RuntimeError(f"{category} instruments are file based in this suite (no live driver). "
                               "Use File import, or Open Full Suite.")
        if not param and "i1Pro" not in (model or ""):
            raise RuntimeError("Choose a host first." if category == "Total Station" and "TCP" in model
                               else "Choose a serial port first (press Scan).")
        # driver choice by name, as the suite's connect callbacks do (_osl_connect ~l.3011, _grad_connect ~l.3207,
        # _ts_connect ~l.3275, _color_connect ~l.3375)
        if category == "OSL / TL":
            driver = s.RisoDa20Driver(param, ui=self.scheduler) if "Risø" in model else s.LexsygDriver(param, ui=self.scheduler)
        elif category == "Gradiometer":
            driver = (s.BartingtonGrad601Driver(param, ui=self.scheduler) if "Bartington" in model
                      else s.SensysMXPDADriver(param, ui=self.scheduler))
        elif category == "Total Station":
            if "TCP" in model:
                driver = s.LeicaGeoCom(host=param, ui=self.scheduler)
            elif "GeoCom" in model:
                driver = s.LeicaGeoCom(port=param, ui=self.scheduler)
            elif "Trimble" in model:
                driver = s.TrimbleSDRDriver(port=param, ui=self.scheduler)
            else:
                driver = s.GenericNMEATotalStation(port=param, ui=self.scheduler)
        else:
            driver = (s.KonicaMinoltaCMDriver(param, ui=self.scheduler) if "Konica" in model
                      else s.XRiteI1ProDriver(param, ui=self.scheduler))
        ok, msg = driver.connect()
        if not ok:
            raise RuntimeError(msg or "Connection failed")
        return driver, msg

    def read_device(self, driver, category, model):
        # total stations and colorimeters measure(), the OSL readers and gradiometers read()
        if category in ("Total Station", "Colorimetry"):
            return driver.measure()
        return driver.read()

    # ------------------------------------------------------------ fields
    def common_fields(self):
        # the suite's context boxes (site, trench, locus); to_dict() also writes locus as Context (_update_context ~l.3470)
        return [Field("Site", group="Context"), Field("Trench"), Field("Locus")]

    def device_fields(self, category, model):
        if category == "XRD":
            return [Field("XRD_Instrument", "Instrument", group="XRD"), Field("XRD_File", "File"),
                    Field("XRD_Phases", "Phases"), Field("XRD_d-spacings", "d-spacings", "Å")]
        if category == "SEM / EDS":
            return [Field("SEM_Instrument", "Instrument", group="SEM / EDS"), Field("EDS_Elements", "Elements")]
        if category == "Micro-XRF":
            return [Field("uXRF_Instrument", "Instrument", group="Micro-XRF"), Field("uXRF_Elements", "Elements")]
        if category == "Micro-CT":
            return [Field("uCT_Instrument", "Instrument", group="Micro-CT"),
                    Field("uCT_Resolution_um", "Resolution", "µm", "number")]
        if category == "OSL / TL":
            return [Field("OSL_Instrument", "Instrument", group="OSL / TL"),
                    Field("OSL_Dose_Gy", "Dose", "Gy", "number"),
                    Field("OSL_Age_ka", "Age", "ka", "number"),
                    Field("OSL_Age_err_ka", "Age error", "ka", "number"),
                    Field("OSL_Protocol", "Protocol", type="choice", choices=list(OSL_PROTOCOLS))]
        if category == "GPR":
            return [Field("GPR_Instrument", "Instrument", group="GPR"),
                    Field("GPR_Freq_MHz", "Antenna frequency", "MHz", "number"),
                    Field("GPR_Depth_m", "Depth", "m", "number")]
        if category == "Gradiometer":
            return [Field("Grad_nT", "Gradient", "nT", "number", group="Gradiometer"),
                    Field("Grad_X", "X", type="number"), Field("Grad_Y", "Y", type="number")]
        if category == "Total Station":
            return [Field("TS_PointID", "Point ID", group="Total station"),
                    Field("TS_Northing", "Northing", type="number"),
                    Field("TS_Easting", "Easting", type="number"),
                    Field("TS_Elevation", "Elevation", type="number")]
        if category == "Colorimetry":
            return [Field("Color_L", "L*", type="number", group="CIELab"),
                    Field("Color_a", "a*", type="number"), Field("Color_b", "b*", type="number"),
                    Field("Munsell", group="Munsell")]
        return []

    # ------------------------------------------------------------ reading -> fields
    @staticmethod
    def _next_point_id(pid):
        m = re.match(r"([A-Za-z]*)(\d+)", pid or "")          # suite _ts_measure ~l.3357
        return f"{m.group(1)}{int(m.group(2)) + 1}" if m else None

    def map_reading(self, category, model, data):
        # numbers go in as text so that set_values does not cut them to 4 digits (coordinates need all of them)
        if category == "OSL / TL":
            cts = data.get("pmt_counts") if data.get("pmt_counts") is not None else data.get("osl_counts", 0)
            return {"OSL_Instrument": data.get("instrument") or model}, f"{cts:.1f} cts"
        if category == "Gradiometer":
            nt = data.get("nT", 0.0)
            out = {"Grad_nT": f"{nt:.2f}"}
            for key, name in (("x", "Grad_X"), ("y", "Grad_Y")):      # only what the logger reported
                if _flt(data.get(key)) is not None:
                    out[name] = f"{_flt(data.get(key)):.2f}"
            return out, f"{nt:.2f} nT"
        if category == "Total Station":
            if "northing" not in data:
                return {}, "no coordinates"
            n, e, h = data["northing"], data["easting"], data["elevation"]
            var = self.values.get("TS_PointID")
            typed = var.get().strip() if var is not None else ""
            pid = typed or self._next_pid or f"P{self._ts_n + 1}"
            self._ts_n += 1
            self._next_pid = self._next_point_id(pid)
            return ({"TS_PointID": pid, "TS_Northing": f"{n:.4f}", "TS_Easting": f"{e:.4f}",
                     "TS_Elevation": f"{h:.4f}"}, f"{pid}  N {n:.4f}  E {e:.4f}  H {h:.4f}")
        if category == "Colorimetry":
            if "L" not in data:
                return {}, "no colour"
            L, a, b = data["L"], data["a"], data["b"]
            mun = data.get("munsell", "")
            return ({"Color_L": f"{L:.2f}", "Color_a": f"{a:.2f}", "Color_b": f"{b:.2f}", "Munsell": mun},
                    f"L*={L:.1f} a*={a:.2f} b*={b:.2f}  {mun}")
        return {}, str(data)[:40]

    # ------------------------------------------------------------ file import
    def import_formats(self):
        return [("XRD", "*.raw *.brml *.xrdml *.ras *.xy *.dat *.asc"),
                ("SEM / EDS spectra", "*.msa *.ems *.emsa *.spx"),
                ("Micro-CT", "*.log *.xtekct *.tif *.tiff"),
                ("Micro-XRF tables", "*.xlsx"),
                ("Risø BIN / BINX, sequences", "*.bin *.binx *.seq"),
                ("GPR", "*.dzt *.dt1 *.rd3 *.rd7"),
                ("CSV / Text (by category)", "*.csv *.txt")]

    def import_file(self, path):
        ext = Path(path).suffix.lower()
        cat, model = self.category, self.model
        if ext in (".raw", ".brml", ".xrdml", ".ras", ".xy", ".dat", ".asc"):
            return self._import_xrd(path)
        if ext in (".csv", ".txt"):
            if cat == "XRD":
                return self._import_xrd(path)
            if cat == "SEM / EDS":
                return self._import_eds(path, ext)
            if cat == "Micro-XRF":
                return self._import_uxrf(path, ext)
            raise ValueError(f"A {ext} file is read as XRD, SEM / EDS or Micro-XRF data: choose that category first.")
        if ext in (".msa", ".ems", ".emsa", ".spx"):
            return self._import_eds(path, ext)
        if ext == ".xlsx":
            return self._import_uxrf(path, ext)
        if ext in (".log", ".xtekct", ".tif", ".tiff"):
            if ext in (".tif", ".tiff") and cat != "Micro-CT":
                return {}, "A TIFF image has no table column in this suite. It is only used as a micro-CT slice."
            return self._import_ct(path, ext)
        if ext in (".bin", ".binx", ".seq"):
            return self._import_osl(path, ext)
        if ext in (".dzt", ".dt1", ".rd3", ".rd7"):
            return self._import_gpr(path)
        raise ValueError(f"The extension {ext} is not supported here. Use Open Full Suite for other formats.")

    def _import_xrd(self, path):
        s = self.suite
        data = s.XRDParser.parse(path)
        n = len(data.get("two_theta", []))
        if n == 0:
            raise ValueError(data.get("metadata", {}).get("error") or "No 2theta / intensity points found in the file")
        peaks = s.XRDParser.find_peaks_xrd(data["two_theta"], data["intensity"])
        d_vals = [p["d_spacing_A"] for p in peaks]
        phases = s.XRDParser.match_mineral(d_vals)
        inst = data["metadata"].get("instrument", "Unknown")
        # same text as _xrd_analyze (~l.2700)
        vals = {"XRD_Instrument": inst, "XRD_File": str(path),
                "XRD_Phases": ", ".join(p.split(" (")[0] for p in phases[:5]),
                "XRD_d-spacings": ", ".join(f"{d:.4f}" for d in d_vals[:8])}
        return vals, f"XRD {inst}: {n} points, {len(peaks)} peaks, {len(phases)} phase matches"

    def _spectrum_from_csv(self, path):
        import pandas as pd
        df = pd.read_csv(path, header=None, nrows=2000)          # suite _sem_load_file ~l.2757
        if df.shape[1] < 2:
            raise ValueError("The file needs two columns: energy and counts")
        e = df.iloc[:, 0].values
        return {"energy_eV": e * 1000 if e.max() < 100 else e, "counts": df.iloc[:, 1].values}

    def _import_eds(self, path, ext):
        s = self.suite
        if ext in (".msa", ".ems", ".emsa"):
            data = s.EMSAParser.parse(path)
        elif ext == ".spx":
            import numpy as np
            content = Path(path).read_text(encoding="utf-8", errors="ignore")      # suite _sem_load_file ~l.2728
            found = re.findall(r"<Datum>([\d.]+)</Datum>", content) or re.findall(r"<Data>([\d.]+)</Data>", content)
            if not found:
                raise ValueError("No spectrum data found in the SPX file")
            counts = np.array([float(c) for c in found])
            m0, m1 = re.search(r"<CalibAbs>([\d.]+)</CalibAbs>", content), re.search(r"<CalibLin>([\d.]+)</CalibLin>", content)
            e0, e1 = float(m0.group(1)) if m0 else 0, float(m1.group(1)) if m1 else 10
            data = {"energy_eV": np.array([e0 + i * e1 for i in range(len(counts))]), "counts": counts}
        else:
            data = self._spectrum_from_csv(path)
        if len(data.get("counts", [])) == 0:
            raise ValueError("No spectrum data found in the file")
        elements = s.EMSAParser.identify_elements(data["energy_eV"], data["counts"])
        vals = {"SEM_Instrument": self.model or "", "EDS_Elements": ", ".join(e["element"] for e in elements)}
        return vals, (f"EDS spectrum, {len(data['counts'])} channels, {len(elements)} elements identified"
                      if elements else "EDS spectrum loaded, no elements identified (check the file format)")

    def _import_uxrf(self, path, ext):
        import pandas as pd
        pat = re.compile(r"^[A-Z][a-z]?$")
        elements = []
        if ext in (".csv", ".xlsx"):                                     # suite _uxrf_load_file ~l.2928
            if ext == ".xlsx" and not self.suite.DEPS.get("openpyxl"):
                raise RuntimeError("openpyxl is not installed (pip install openpyxl): needed for .xlsx files.")
            df = pd.read_csv(path) if ext == ".csv" else pd.read_excel(path)
            for el in [c for c in df.columns if pat.match(str(c))][:20]:
                val = df[el].mean() if len(df) > 0 else 0
                if pd.notna(val) and val > 0:
                    elements.append((str(el), float(val)))
        else:
            res = {}
            for line in Path(path).read_text(encoding="utf-8", errors="ignore").splitlines():
                m = re.match(r"([A-Z][a-z]?)\s*[=:,\t]\s*([\d.]+)", line.strip())
                if m:
                    res[m.group(1)] = float(m.group(2))
            elements = list(res.items())
        elements.sort(key=lambda x: -x[1])
        if not elements:
            raise ValueError("No element columns found (columns named like Fe, Ca, Si)")
        return ({"uXRF_Instrument": self.model or "", "uXRF_Elements": ", ".join(e[0] for e in elements[:10])},
                f"Micro-XRF: {len(elements)} elements")

    def _import_ct(self, path, ext):
        vals, text = {}, ""
        if ext == ".log":                                                # suite _ct_load_file ~l.2858
            meta = {}
            for line in Path(path).read_text(encoding="utf-8", errors="ignore").splitlines():
                if "=" in line:
                    k, v = line.strip().split("=", 1)
                    meta[k.strip()] = v.strip()
            pix = meta.get("Image Pixel Size (um)", meta.get("Pixel Size (um)", "?"))
            vals["uCT_Instrument"] = "Bruker SkyScan"
            if _flt(pix) is not None:
                vals["uCT_Resolution_um"] = f"{float(pix):.2f}"
            text = f"Bruker SkyScan, pixel {pix} µm, {meta.get('Number of Files', '?')} projections"
        elif ext == ".xtekct":
            content = Path(path).read_text(encoding="utf-8", errors="ignore")
            vox = re.search(r"<VoxelSizeX>(.*?)</VoxelSizeX>", content)
            vals["uCT_Instrument"] = "Nikon Metris XT"
            if vox and _flt(vox.group(1)) is not None:
                vals["uCT_Resolution_um"] = f"{float(vox.group(1)) * 1000:.2f}"
            text = f"Nikon Metris XT, voxel {vox.group(1) if vox else '?'} mm"
        else:
            vals["uCT_Instrument"] = "Generic TIFF"
            text = f"TIFF slice {Path(path).name}"
        return vals, text

    def _import_osl(self, path, ext):
        vals = {"OSL_Instrument": self.model or ""} if self.category == "OSL / TL" else {}
        if ext == ".seq":                                                # suite _osl_load_file ~l.3111
            content = Path(path).read_text(encoding="utf-8", errors="ignore")
            return vals, f"Sequence file, {len(re.findall(r'^\s*\d+', content, re.MULTILINE))} steps (no table column)"
        parsed = self.suite.BinxParser.parse(path)
        meta = parsed["metadata"]
        if meta.get("error"):
            raise ValueError(meta["error"])
        return vals, (f"Risø {meta.get('format', 'BIN')}, {meta.get('n_records', len(parsed['records']))} records, "
                      f"version {meta.get('version', '?')} (no table column; age and dose are typed)")

    def _import_gpr(self, path):
        res = self.suite.GPRParser.parse(path)
        meta = res["metadata"]
        if res.get("data") is None:
            raise ValueError(meta.get("error") or "The GPR file could not be read")
        tw = meta.get("time_window_ns", 0) or 0
        freq = meta.get("antenna_MHz", meta.get("antenna", "?"))
        depth = self.suite.GPRParser.estimate_depth(float(tw), GPR_VELOCITY_M_NS) if tw else 0
        vals = {"GPR_Instrument": meta.get("instrument", "GPR"), "GPR_Depth_m": f"{depth:.2f}"}
        if str(freq).isdigit():                                          # suite _gpr_load_file ~l.3166
            vals["GPR_Freq_MHz"] = str(freq)
        return vals, (f"{meta.get('instrument', 'GPR')}: {meta.get('n_scans', meta.get('n_traces', '?'))} traces, "
                      f"{tw:.1f} ns, depth ~{depth:.2f} m at {GPR_VELOCITY_M_NS} m/ns")

    # ------------------------------------------------------------ the row
    def build_row(self, values):
        """Same columns as 'Send to table' in the full suite: ArchaeoMeasurement.to_dict()."""
        v = dict(values)
        m = self.suite.ArchaeoMeasurement(
            timestamp=datetime.now(), sample_id=_txt(v.get("Sample_ID")),
            site=_txt(v.get("Site")) or None, trench=_txt(v.get("Trench")) or None,
            locus=_txt(v.get("Locus")) or None, context=_txt(v.get("Locus")) or None,
            xrd_instrument=_txt(v.get("XRD_Instrument")) or None, xrd_file=_txt(v.get("XRD_File")) or None,
            xrd_phases=_txt(v.get("XRD_Phases")) or None, xrd_d_spacings=_txt(v.get("XRD_d-spacings")) or None,
            sem_instrument=_txt(v.get("SEM_Instrument")) or None, eds_elements=_txt(v.get("EDS_Elements")) or None,
            uxrf_instrument=_txt(v.get("uXRF_Instrument")) or None, uxrf_elements=_txt(v.get("uXRF_Elements")) or None,
            uct_instrument=_txt(v.get("uCT_Instrument")) or None, uct_resolution=_flt(v.get("uCT_Resolution_um")),
            osl_instrument=_txt(v.get("OSL_Instrument")) or None, osl_dose_gy=_flt(v.get("OSL_Dose_Gy")),
            osl_age_ka=_flt(v.get("OSL_Age_ka")), osl_age_err_ka=_flt(v.get("OSL_Age_err_ka")),
            osl_protocol=_txt(v.get("OSL_Protocol")) or None,
            gpr_instrument=_txt(v.get("GPR_Instrument")) or None, gpr_frequency_mhz=_flt(v.get("GPR_Freq_MHz")),
            gpr_depth_m=_flt(v.get("GPR_Depth_m")),
            grad_nT=_flt(v.get("Grad_nT")), grad_x=_flt(v.get("Grad_X")), grad_y=_flt(v.get("Grad_Y")),
            ts_northing=_flt(v.get("TS_Northing")), ts_easting=_flt(v.get("TS_Easting")),
            ts_elevation=_flt(v.get("TS_Elevation")), ts_point_id=_txt(v.get("TS_PointID")) or None,
            color_L=_flt(v.get("Color_L")), color_a=_flt(v.get("Color_a")), color_b=_flt(v.get("Color_b")),
            color_munsell=_txt(v.get("Munsell")) or None, notes=_txt(v.get("Notes")) or None)
        return {k: _txt(x) for k, x in m.to_dict().items()}
