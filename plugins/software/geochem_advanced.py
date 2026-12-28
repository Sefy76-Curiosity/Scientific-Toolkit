"""
Advanced GeoExplorer v5.9 - real geochemical data, no synthetic values
======================================================================

Brings REAL data into the toolkit from the EarthChem PetDB 2.0 database.

1. Live search. The plugin talks to https://api.earthchem.org/v5, the web API
   that the PetDB 2.0 search page (https://earthchem.org/petdb) itself uses. The
   response formats below were taken from real responses of that API.
   NOTE: this API is not covered by a published, versioned contract. EarthChem
   may change it. If it does, use "Test connection" and the Log tab to see what
   changed.

   - Filters: analysis type, variables, data source, laboratory, geographic
     feature, tectonic setting, rock type, expedition, author, publication
     title, sample name, publication years, area, plus a free "extra
     parameters" box for anything else the website can do. Option lists are
     loaded from the service itself.
   - Count, search and paged download (every analysis batch as one row, or one
     row per single measurement).
   - Map of where the matching analyses are.
   - List of the methods / laboratories / units available for a search.
   - Full export by e-mail (EarthChem's export service) and opening the
     downloaded export zip.

2. Open any file you downloaded yourself (GEOROC, USGS NGDB, PANGAEA, ...):
   CSV, TSV, Excel or a zip of such files.

Nothing in this plugin generates, simulates or fills in values. If a service
cannot be reached or returns nothing, you get an error or an empty result.
Units are converted only if you tick the option (exact powers of ten, reported);
otherwise a unit column is added where units differ and a warning is shown.

Please cite the original publications of the data you use (the DOI / reference
columns) and follow the terms of use of EarthChem / PetDB.
"""

PLUGIN_INFO = {
    "category": "software",
    "field": "Geology & Geochemistry",
    "id": "geochem_advanced",
    "name": "Advanced GeoExplorer",
    "description": "Search EarthChem PetDB 2.0 (filters, map, export) or open downloaded database files, then import into the toolkit",
    "icon": "🌐",
    "version": "5.9",
    "requires": ["pandas", "numpy"],
    "author": "Sefy Levy & DeepSeek"
}

import functools
import json
import math
import platform
import queue
import re
import shutil
import sys
import tempfile
import threading
import time
import traceback
import webbrowser
import zipfile
import tkinter as tk
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
from tkinter import ttk, messagebox, scrolledtext, filedialog

import numpy as np
import pandas as pd

try:                                    # shared with the main table (ui/column_fit.py)
    from ui.column_fit import ColumnFitter
except Exception:                       # plugin still works without it
    ColumnFitter = None

API_BASE = "https://api.earthchem.org/v5"
USER_AGENT = "ScientificToolkit/2.5 (open-source desktop app; github.com/Sefy76-Curiosity/Scientific-Toolkit)"
REQUEST_TIMEOUT = 60
DEFAULT_PAGE_SIZE = 100
PAGE_PAUSE = 0.3          # seconds between page requests (be polite to the service)
LIST_SEP = "||"
RETRY_ATTEMPTS = 5       # tries per GET when the gateway answers 502/503/504 (waits 2, 4, 6, 8 s)
MAX_QUERY_CHARS = 6000   # the service answers HTTP 414 above roughly 8 KB; stay well below
# several values of one filter are joined like this
MAX_DOWNLOAD_BYTES = 1024 * 1024 * 1024

WEBSITES = {
    "PetDB 2.0": "https://earthchem.org/petdb",
    "GEOROC": "https://www.georoc.eu/",
    "USGS National Geochemical Database": "https://mrdata.usgs.gov/ngdb/",
}

# (query parameter = vocabulary name, label). The three parameters analysisTypes,
# variables and expeditions were seen in real website requests; the others are
# the names of the website's vocabulary lists and are used the same way
# (checked by "Test connection").
# Same groups, names and ORDER as the PetDB 2.0 website's filter panel. The order matters: each
# pick-list is narrowed by the filters you already set, and the big lists (authors, sample names,
# titles, journals) are only available once earlier filters have narrowed the search.
FACET_GROUPS = (
    ("Analytical Features", (
        ("analysisTypes", "Analyzed materials"),
        ("variables", "Chemical variables"),
        ("laboratories", "Laboratory"),
    )),
    ("Sample Features", (
        ("geoFeatures", "Geo features"),
        ("tectonicSettings", "Tectonic setting"),
        ("taxons", "Sample type"),
    )),
    ("Additional Lookups", (
        ("expeditions", "Expedition"),
        ("sampleNames", "Sample name"),
        ("authors", "Author"),
        ("citationTitles", "Title"),
        ("journals", "Journal"),
        ("dataSources", "Data compilation"),
    )),
)
FACETS = tuple(f for _, group in FACET_GROUPS for f in group)
BIG_LISTS = ("sampleNames", "authors", "citationTitles", "journals")   # need narrowing first
_BBOX_FIELDS = (("north", "North"), ("south", "South"), ("west", "West"), ("east", "East"))
_ID_COLUMNS = ("sample_id", "sampleid", "sample id", "sample")
EXPORT_PURPOSES = ("research", "education", "commercial", "other")
TABLE_EXTENSIONS = (".csv", ".tsv", ".txt", ".xlsx", ".xlsm", ".xls")


class EarthChemError(Exception):
    """The EarthChem service could not be reached or answered unexpectedly."""


def _norm(name):
    return re.sub(r"[^a-z0-9]", "", str(name).lower())


def _preview(text, n=300):
    text = text if isinstance(text, str) else repr(text)
    return repr(text[:n]) + ("..." if len(text) > n else "")


def _to_float(x):
    """Number from a number or a numeric string; None for anything else."""
    if isinstance(x, bool) or x is None:
        return None
    if isinstance(x, (int, float, np.integer, np.floating)):
        return float(x)
    if isinstance(x, str):
        try:
            return float(x.strip())
        except ValueError:
            return None
    return None


# ------------------------------------------------------------------ HTTP
def api_request(path, params=None, timeout=REQUEST_TIMEOUT, trace=None, method="GET"):
    """Call the API and return the answer text. trace(message) gets every step."""
    say = trace or (lambda msg: None)
    url = f"{API_BASE}/{path.lstrip('/')}"
    if params:
        url += "?" + urllib.parse.urlencode(params)
    say(f"{method} {url}")
    req = urllib.request.Request(
        url, method=method, data=b"" if method == "POST" else None,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    t0 = time.time()
    tries = RETRY_ATTEMPTS if method == "GET" else 1   # never repeat a POST (an export e-mail)
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                status = getattr(resp, "status", "?")
                ctype = resp.headers.get("Content-Type")
            break
        except urllib.error.HTTPError as e:
            body = ""
            try:
                body = e.read().decode("utf-8", errors="replace")
            except Exception:
                pass
            say(f"  -> HTTPError {e.code} {e.reason} after {time.time() - t0:.2f}s; body: {_preview(body)}")
            if e.code in (502, 503, 504) and attempt < tries - 1:
                wait = 2 * (attempt + 1)
                say(f"  -> temporary gateway error, retrying in {wait}s (attempt {attempt + 2} of {tries})")
                time.sleep(wait)
                continue
            raise EarthChemError(f"HTTP {e.code} {e.reason} from {path}: {body[:200]}")
        except (urllib.error.URLError, OSError, ValueError) as e:
            say(f"  -> {type(e).__name__} after {time.time() - t0:.2f}s: {e}")
            raise EarthChemError(f"Could not reach api.earthchem.org: {e}")
    text = raw.decode("utf-8", errors="replace")
    say(f"  -> HTTP {status} in {time.time() - t0:.2f}s, {len(raw)} bytes, Content-Type: {ctype}")
    say(f"  -> body starts: {_preview(text)}")
    return text


def api_get_json(path, params=None, timeout=REQUEST_TIMEOUT, trace=None):
    """GET + parse JSON; raises EarthChemError unless the answer says status success."""
    text = api_request(path, params, timeout=timeout, trace=trace)
    try:
        data = json.loads(text)
    except ValueError:
        raise EarthChemError(f"{path}: the answer is not JSON: {_preview(text, 200)}")
    if not isinstance(data, dict):
        raise EarthChemError(f"{path}: unexpected answer: {_preview(text, 200)}")
    if data.get("status") not in (None, "success"):
        raise EarthChemError(f"{path}: status {data.get('status')!r}: {_preview(text, 200)}")
    return data


# ---------------------------------------------------------------- filters
def build_filter_params(facets, extra=""):
    """Query parameters for the search endpoints (only parameters the PetDB website itself uses,
    plus whatever you type in 'extra': 'name=value&name2=value2'). Raises ValueError."""
    params = {k: collapse_selection(str(v).strip()) for k, v in (facets or {}).items() if str(v).strip()}
    for name, value in urllib.parse.parse_qsl(str(extra or "").strip().lstrip("?"), keep_blank_values=False):
        name = name.strip()
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", name):
            raise ValueError(f"Extra parameter name looks wrong: {name!r}")
        params[name] = value
    total = len(urllib.parse.urlencode(params))
    if total > MAX_QUERY_CHARS:
        raise ValueError(
            f"The filters are too long to send ({total} characters; the service refuses about "
            f"{MAX_QUERY_CHARS}+). Pick whole groups (the group row) instead of every item in them, "
            "or remove some entries.")
    return params


def parse_local_filters(year_from="", year_to="", bbox=None):
    """Checks the optional year / area boxes. These are applied AFTER download (PetDB has
    no such search parameters). Returns a dict, empty when nothing is set. Raises ValueError."""
    out = {}
    yf, yt = str(year_from).strip(), str(year_to).strip()
    if yf or yt:
        for y in (yf, yt):
            if y and not re.fullmatch(r"\d{4}", y):
                raise ValueError(f"Publication year must be 4 digits, not {y!r}.")
        if yf and yt and int(yf) > int(yt):
            raise ValueError("Publication year 'from' is after 'to'.")
        out["years"] = (int(yf) if yf else None, int(yt) if yt else None)
    if bbox is not None and any(str(b).strip() for b in bbox):
        if not all(str(b).strip() for b in bbox):
            raise ValueError("Give all four area values (north, south, west, east) or none.")
        try:
            n, s_, w, e = (float(str(b).strip().replace(",", ".")) for b in bbox)
        except ValueError:
            raise ValueError("Area values must be decimal degrees.")
        if not (-90 <= s_ < n <= 90):
            raise ValueError("Area: south must be below north, both within -90..90.")
        if not (-180 <= w <= 180 and -180 <= e <= 180):
            raise ValueError("Area: west and east must be within -180..180.")
        out["bbox"] = (n, s_, w, e)
    return out


def apply_local_filters(records, local):
    """Keep only the downloaded records inside the year range / area. Records that lack the
    year or the coordinates cannot be judged and are dropped (and counted).
    Returns (kept, {'dropped_outside': n, 'dropped_unknown': n})."""
    if not local:
        return list(records), {"dropped_outside": 0, "dropped_unknown": 0}
    kept, outside, unknown = [], 0, 0
    for rec in records:
        ok = True
        if "years" in local:
            y = _to_float(rec.get("citationPublicationYear"))
            lo, hi = local["years"]
            if y is None:
                unknown += 1
                continue
            ok = (lo is None or y >= lo) and (hi is None or y <= hi)
        if ok and "bbox" in local:
            geom = rec.get("sampleGeometry")
            c = geom.get("coordinates") if isinstance(geom, dict) else None
            lon = lat = None
            if isinstance(c, (list, tuple)) and len(c) >= 2:
                lon, lat = _to_float(c[0]), _to_float(c[1])
            if lon is None or lat is None:
                unknown += 1
                continue
            n, s_, w, e = local["bbox"]
            in_lon = (w <= lon <= e) if w <= e else (lon >= w or lon <= e)   # west > east: crosses 180
            ok = s_ <= lat <= n and in_lon
        if ok:
            kept.append(rec)
        else:
            outside += 1
    return kept, {"dropped_outside": outside, "dropped_unknown": unknown}


def collapse_selection(text):
    """Drop 'GROUP::[child]' entries when the whole GROUP is also chosen ('GROUP' or 'GROUP::[]'):
    the group already covers its children, and the website sends the group alone. Also removes
    duplicates. Keeps the order."""
    parts = [v.strip() for v in str(text).split(LIST_SEP) if v.strip()]
    groups = set()
    for v in parts:
        if v.endswith("::[]"):
            groups.add(v[:-4])
        elif "::[" not in v:
            groups.add(v)
    out = []
    for v in parts:
        if v in out:
            continue
        if "::[" in v and v.endswith("]") and not v.endswith("::[]") and v.split("::[", 1)[0] in groups:
            continue
        out.append(v)
    return LIST_SEP.join(out)


def merge_picked(existing_text, new_values):
    """Add picked values to an entry's text (joined with ||), without duplicates, and without
    children of a group that is also chosen."""
    have = [v.strip() for v in str(existing_text).split(LIST_SEP) if v.strip()]
    for v in new_values:
        if v not in have:
            have.append(v)
    return collapse_selection(LIST_SEP.join(have))


def picked_value(parent, child=None):
    """Filter text for a vocabulary choice: 'MAJ' for a group, 'MAJ::[SiO2]' for an item."""
    return parent if child is None else f"{parent}::[{child}]"


# ------------------------------------------------------------- API calls
def _after_value(resp):
    """Value to send as afterKey for the next page, or None at the end."""
    ak = resp.get("afterKey")
    if ak in (None, "", {}):
        return None
    if isinstance(ak, dict):
        values = [v for v in ak.values() if v not in (None, "")]
        if len(values) != 1:
            raise EarthChemError(f"Unexpected afterKey in the answer: {ak!r}")
        return str(values[0])
    return str(ak)


def get_count(params, getter=api_get_json):
    resp = getter("search/results", dict(params, size=1))
    if "count" not in resp:
        raise EarthChemError(f"The search answer has no 'count': {_preview(resp, 200)}")
    return int(resp["count"])


def fetch_records(params, limit, page_size, getter=api_get_json, progress=None, trace=None,
                  pause=PAGE_PAUSE):
    """Download up to `limit` result records, following afterKey. Returns (records, total)."""
    records, total, after, seen = [], None, None, set()
    while len(records) < limit:
        size = max(1, min(page_size, limit - len(records)))
        query = dict(params, size=size)
        if after is not None:
            query["afterKey"] = after
        resp = getter("search/results", query)
        data = resp.get("data") or []
        if total is None and resp.get("count") is not None:
            total = int(resp["count"])
        records.extend(data)
        if progress:
            progress(len(records), min(limit, total) if total is not None else limit)
        nxt = _after_value(resp)
        if trace:
            trace(f"page: {len(data)} records (total so far {len(records)}), next afterKey={nxt!r}")
        if not data or nxt is None or nxt == after or nxt in seen:
            break
        seen.add(nxt)
        after = nxt
        if pause:
            time.sleep(pause)
    return records[:limit], total


def fetch_vocabulary(name, params, getter=api_get_json, max_pages=5, trace=None, info=None):
    """Option list for one filter, narrowed by the other filters. Returns (items, may_be_partial).
    Each item is {'name', 'docCount', 'subValues': [...]}. The facet itself is left out of the
    filters, as the website does. If `info` (a dict) is given it receives 'large' = the service's
    largeCategoryWarning flag of the first page."""
    query_base = {k: v for k, v in params.items() if k != name}
    items, seen, after, partial = [], set(), None, False
    for page in range(max_pages):
        query = dict(query_base)
        if after is not None:
            query["afterKey"] = after
        try:
            resp = getter(f"vocabularies/{name}", query)
        except EarthChemError as e:
            if page == 0:
                raise
            # the service rejected the continuation key: keep what we have
            if trace:
                trace(f"vocabulary {name}: page {page + 1} refused ({e}); keeping the first {len(items)} entries")
            partial = True
            break
        if page == 0 and info is not None:
            info["large"] = bool(resp.get("largeCategoryWarning"))
        data = resp.get("data") or []
        fresh = [d for d in data if d.get("name") not in seen]
        for d in fresh:
            seen.add(d.get("name"))
        items.extend(fresh)
        nxt = _after_value(resp)
        if trace:
            trace(f"vocabulary {name} page {page + 1}: {len(fresh)} new entries, next afterKey={nxt!r}")
        if not fresh or nxt is None or nxt == after:
            partial = False
            break
        after = nxt
        partial = True
    return items, partial


def fetch_locations(params, getter=api_get_json, size=5000):
    resp = getter("locations", dict(params, size=size))
    pts = []
    for d in resp.get("data") or []:
        p = d.get("point") or {}
        lat, lon, n = _to_float(p.get("lat")), _to_float(p.get("lon")), _to_float(d.get("docCount"))
        if lat is not None and lon is not None and n is not None:
            pts.append((lat, lon, n))
    return pts, resp.get("totalCount", resp.get("count"))


_OUTPUT_COLUMNS = ("variableGroup", "variable", "unit", "displayUnit", "methodCode", "methodName",
                   "laboratory", "stdevType", "analysisActionNum", "analysisActionDescription")


def fetch_outputs(params, getter=api_get_json):
    """Which variable / method / laboratory / unit combinations exist for a search."""
    resp = getter("search/outputs", params)
    rows = resp.get("data") or []
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    cols = [c for c in _OUTPUT_COLUMNS if c in df.columns] + \
           [c for c in df.columns if c not in _OUTPUT_COLUMNS and c not in ("stdevValue", "variableGroupDefinition")]
    return df[cols]


# ------------------------------------------------------ records -> tables
_META_KEYS_USED = {
    "sampleName", "sampleCode", "sampleGeometry", "sampleRockType", "sampleRockClass", "sampleTaxon",
    "sampleMaterialName", "analyzedMaterialName", "mineralName", "analysisType", "methodName",
    "methodCode", "laboratory", "sampleGeoFeatures", "sampleGeologicSettings", "sampleGeologicAgeAge",
    "sampleExpedition", "rootParent", "citationCode", "citationPublicationYear", "citationAuthors",
    "citationTitle", "citationContainerTitle", "citationIdentifiers", "dataSource", "batchId",
    "sampleId", "citationId", "sampleComment", "variables",
}


def _joined(items, fmt):
    out = []
    for it in items or []:
        try:
            out.append(fmt(it))
        except Exception:
            pass
    return "; ".join(x for x in out if x)


def record_metadata(rec, all_fields=False):
    """Sample / analysis / reference information of one result record (never numbers invented)."""
    out = {}
    out["Sample_ID"] = rec.get("sampleName") or rec.get("sampleCode") or ""
    out["Sample_Code"] = rec.get("sampleCode")
    geom = rec.get("sampleGeometry")
    coords = geom.get("coordinates") if isinstance(geom, dict) else None
    lat = lon = None
    if isinstance(coords, (list, tuple)) and len(coords) >= 2:
        lon, lat = _to_float(coords[0]), _to_float(coords[1])   # GeoJSON order: lon, lat
    out["Latitude"], out["Longitude"] = lat, lon
    out["Rock_Type"] = rec.get("sampleRockType")
    out["Rock_Class"] = rec.get("sampleRockClass")
    out["Taxon"] = rec.get("sampleTaxon")
    out["Material"] = rec.get("sampleMaterialName")
    out["Analyzed_Material"] = rec.get("analyzedMaterialName")
    out["Mineral"] = rec.get("mineralName")
    out["Analysis_Type"] = rec.get("analysisType")
    out["Method"] = rec.get("methodName")
    out["Method_Code"] = rec.get("methodCode")
    out["Laboratory"] = rec.get("laboratory")
    out["Geo_Features"] = _joined(rec.get("sampleGeoFeatures"),
                                  lambda f: f"{f.get('type')}: {f.get('name')}")
    out["Geologic_Setting"] = "; ".join(str(s) for s in rec.get("sampleGeologicSettings") or [])
    out["Geologic_Age"] = rec.get("sampleGeologicAgeAge")
    out["Expedition"] = rec.get("sampleExpedition")
    out["Root_Parent"] = rec.get("rootParent")
    out["Reference"] = rec.get("citationCode")
    out["Year"] = rec.get("citationPublicationYear")
    authors = sorted(rec.get("citationAuthors") or [], key=lambda a: a.get("sequence", 0))
    out["Authors"] = _joined(authors, lambda a: f"{a.get('familyName', '')} {a.get('givenName', '')}".strip())
    out["Title"] = rec.get("citationTitle")
    out["Journal"] = rec.get("citationContainerTitle")
    doi = ""
    for ident in rec.get("citationIdentifiers") or []:
        if str(ident.get("identifierType", "")).upper() == "DOI":
            doi = ident.get("identifier") or ""
            break
    out["DOI"] = doi
    out["Data_Source"] = rec.get("dataSource")
    out["Batch_ID"] = rec.get("batchId")
    out["Sample_UUID"] = rec.get("sampleId")
    out["Citation_ID"] = rec.get("citationId")
    out["Comment"] = rec.get("sampleComment")
    if all_fields:
        for key, val in rec.items():
            if key in _META_KEYS_USED:
                continue
            if isinstance(val, (list, dict)):
                val = json.dumps(val, ensure_ascii=False, separators=(",", ":"))
            out[f"EC_{key}"] = val
    return out


def build_tables(records, value_mode="measured", all_fields=False, harmonize=False):
    """Turn result records into (wide DataFrame, long DataFrame, notes).

    wide: one row per analysis batch, one column per variable.
    long: one row per single measurement with value, unit, method, laboratory.
    value_mode 'measured' uses valueMeas + unit; 'display' uses displayValue + displayUnit.
    Values are not converted unless harmonize=True (see harmonize_units). Notes report mixed
    units, non-numeric values and duplicates."""
    if value_mode not in ("measured", "display"):
        raise ValueError("value_mode must be 'measured' or 'display'")
    meta_rows, var_rows, long_rows = [], [], []
    groups_of = {}
    nonnumeric, batch_seen, dup_batches, dup_vars = {}, set(), 0, 0
    for rec in records:
        bid = rec.get("batchId")
        if bid is not None:
            if bid in batch_seen:
                dup_batches += 1
            batch_seen.add(bid)
        meta = record_metadata(rec, all_fields)
        meta_rows.append(meta)
        here = {}
        for v in rec.get("variables") or []:
            name, group = v.get("variable"), v.get("variableGroup")
            if not name:
                continue
            if value_mode == "measured":
                raw, unit = v.get("valueMeas"), v.get("unit")
            else:
                raw, unit = v.get("displayValue"), v.get("displayUnit")
            num = _to_float(raw)
            if num is None and value_mode == "measured":
                num = _to_float(v.get("value"))
            if num is not None and not math.isfinite(num):
                num = None
            if num is None and (v.get("value") not in (None, "") or raw not in (None, "")):
                nonnumeric.setdefault(name, []).append(str(v.get("value", raw)))
            long_rows.append({
                "Sample_ID": meta["Sample_ID"], "Batch_ID": bid,
                "Latitude": meta["Latitude"], "Longitude": meta["Longitude"],
                "Reference": meta["Reference"], "Variable": name, "Variable_Group": group,
                "Value": num, "Value_Text": v.get("value"), "Unit": unit,
                "Display_Value": _to_float(v.get("displayValue")), "Display_Unit": v.get("displayUnit"),
                "Std_Dev": v.get("stdevValue"), "Std_Type": v.get("stdevType"),
                "Method": v.get("methodName", rec.get("methodName")),
                "Laboratory": v.get("laboratory", rec.get("laboratory")),
                "Analysis_Comment": v.get("analysisComment"),
            })
            key, n = (name, group), 1
            while key in here:
                n += 1
                key = (name, group, n)
                dup_vars += 1
            here[key] = (num, unit)
            groups_of.setdefault(name, set()).add(group)
        var_rows.append(here)

    meta_names = {c.lower() for row in meta_rows for c in row}

    def column_for(key):
        name, group = key[0], key[1]
        col = name if len(groups_of[name]) == 1 else f"{name} [{group}]"
        if len(key) == 3:
            col += f"_{key[2]}"
        if col.lower() in meta_names:
            col += " (analysis)"
        return col

    wide_rows, units = [], {}
    for meta, here in zip(meta_rows, var_rows):
        row = dict(meta)
        unit_cells = {}
        for key, (num, unit) in here.items():
            col = column_for(key)
            row[col] = num
            if unit not in (None, ""):
                units.setdefault(col, set()).add(unit)
                unit_cells[f"{col} unit"] = unit
        row.update(unit_cells)
        wide_rows.append(row)
    wide = pd.DataFrame(wide_rows)
    mixed = {c: sorted(u) for c, u in units.items() if len(u) > 1}
    if not wide.empty:
        drop = [f"{c} unit" for c in units if c not in mixed and f"{c} unit" in wide.columns]
        wide = wide.drop(columns=drop)
        order = list(wide.columns)
        # unit columns sit right after the variables, in a stable order
        base = [c for c in order if not c.endswith(" unit") or c[:-5] not in mixed]
        wide = wide[base + [f"{c} unit" for c in mixed if f"{c} unit" in wide.columns]]
    notes = {
        "n_records": len(records), "n_measurements": len(long_rows),
        "value_mode": value_mode, "duplicate_batches": dup_batches, "duplicate_variables": dup_vars,
        "mixed_units": mixed,
        "single_units": {c: next(iter(u)) for c, u in units.items() if len(u) == 1},
        "nonnumeric": {k: v for k, v in nonnumeric.items()},
    }
    long_df = pd.DataFrame(long_rows)
    if harmonize:
        wide, long_df, notes = harmonize_units(wide, long_df, notes)
    return wide, long_df, notes


# ------------------------------------------------ optional unit harmonising
# Powers of ten of the fraction of mass each unit stands for. Only these
# exact, dimensionless mass-fraction units can be converted into each other.
# "%" is READ AS wt% (the service uses both spellings for the same thing; this
# is an assumption and is reported). mol% and vol% are never converted.
_MASS_FRACTION_EXP = {"ppb": -9, "ppm": -6, "wt%": -2, "%": -2}


def convert_value(value, unit_from, unit_to):
    """Exact power-of-ten conversion between ppb, ppm and wt% (% = wt%).
    Returns None when the pair cannot be converted (nothing is guessed)."""
    a = _MASS_FRACTION_EXP.get(str(unit_from).strip().lower())
    b = _MASS_FRACTION_EXP.get(str(unit_to).strip().lower())
    if a is None or b is None or value is None or pd.isna(value):
        return None
    diff = a - b
    return value * 10 ** diff if diff >= 0 else value / 10 ** (-diff)


def _target_unit(units):
    """Most common convertible unit in a sequence (ties: the larger unit wins)."""
    counts = {}
    for u in units:
        if isinstance(u, str) and u.strip().lower() in _MASS_FRACTION_EXP:
            counts[u] = counts.get(u, 0) + 1
    if not counts:
        return None
    return max(counts, key=lambda u: (counts[u], _MASS_FRACTION_EXP[u.strip().lower()]))


def harmonize_units(wide, long_, notes):
    """Opt-in: convert mixed-unit columns to each column's most common unit.

    Wide table: values are converted in place and the '<name> unit' column is
    removed when the column ends up in one unit. Long table: columns Value_Common
    and Unit_Common are added; Value and Unit stay as received. Cells that cannot
    be converted (mol%, vol%, unknown units) are left as received and the column
    keeps its unit column. Returns (wide, long_, notes) with notes['harmonized']."""
    report = {}
    wide = wide.copy()
    for ucol in [c for c in wide.columns if str(c).endswith(" unit")]:
        col = ucol[:-5]
        if col not in wide.columns:
            continue
        units = wide[ucol]
        target = _target_unit(units)
        if target is None:
            continue
        n_conv, n_left = 0, 0
        for idx in wide.index:
            u, v = units.at[idx], wide.at[idx, col]
            if not isinstance(u, str) or pd.isna(v) or u == target:
                continue
            new = convert_value(v, u, target)
            if new is None:
                n_left += 1
                continue
            wide.at[idx, col] = new
            wide.at[idx, ucol] = target
            n_conv += 1
        if n_conv or n_left:
            report[col] = {"to": target, "converted": n_conv, "left_as_received": n_left}
        if wide[ucol].dropna().nunique() <= 1:
            wide = wide.drop(columns=[ucol])
            notes["mixed_units"].pop(col, None)
            notes["single_units"][col] = target
    notes["harmonized"] = report
    if long_ is not None and not long_.empty:
        targets = {}
        for key, grp in long_.groupby(["Variable", "Variable_Group"], dropna=False):
            targets[key] = _target_unit(grp["Unit"])
        vals, units_out = [], []
        for var, grp_name, v, u in zip(long_["Variable"], long_["Variable_Group"], long_["Value"], long_["Unit"]):
            t = targets.get((var, grp_name))
            if t is None or not isinstance(u, str) or pd.isna(v):
                vals.append(v)
                units_out.append(u)
            elif u == t:
                vals.append(v)
                units_out.append(u)
            else:
                new = convert_value(v, u, t)
                vals.append(v if new is None else new)
                units_out.append(u if new is None else t)
        long_ = long_.copy()
        long_["Value_Common"], long_["Unit_Common"] = vals, units_out
    return wide, long_, notes


# -------------------------------------------------- self test (real checks)
def _record_values(rec, facet):
    """Lower-case strings of a record that a filter on `facet` should match."""
    def names(lst):
        out = set()
        for it in lst or []:
            if isinstance(it, dict):
                out.update(str(it.get(k, "")).lower() for k in ("name", "type"))
            else:
                out.add(str(it).lower())
        return out
    if facet == "laboratories":
        labs = {str(rec.get("laboratory", "")).lower()}
        labs.update(str(v.get("laboratory", "")).lower() for v in rec.get("variables") or [])
        return labs
    if facet == "dataSources":
        return {str(rec.get("dataSource", "")).lower()}
    if facet == "expeditions":
        return {str(rec.get("sampleExpedition", "")).lower()}
    if facet == "geoFeatures":
        return names(rec.get("sampleGeoFeatures"))
    if facet == "taxons":
        return names(rec.get("sampleTaxons"))
    if facet == "tectonicSettings":
        return names(rec.get("sampleGeologicSettings"))
    return set()


def run_selftest(getter=api_get_json, trace=None):
    """Ask the real service small questions and CHECK the answers.
    Returns [(check, 'PASS'|'FAIL'|'UNCLEAR', detail)]."""
    say = trace or (lambda m: None)
    out = []

    def rec(name, status, detail):
        out.append((name, status, detail))
        say(f"[{status}] {name}: {detail}")

    base = {"analysisTypes": "rock", "variables": "TE"}
    try:
        v = getter("vocabularies/dataSources", {})
        rec("service reachable", "PASS", f"vocabularies/dataSources answered with {len(v.get('data') or [])} entries")
    except Exception as e:
        rec("service reachable", "FAIL", str(e))
        return out
    try:
        r = getter("search/results", dict(base, size=2))
        total = int(r["count"])
        records = r.get("data") or []
        after = _after_value(r)
        wide, long_, notes = build_tables(records)
        rec("search/results", "PASS", f"count={total}; {len(records)} records -> table {wide.shape[0]}x{wide.shape[1]} "
            f"(long {long_.shape[0]} rows); afterKey={after!r}")
    except Exception as e:
        rec("search/results", "FAIL", f"{e}")
        return out
    if after:
        try:
            r2 = getter("search/results", dict(base, size=2, afterKey=after))
            a = {x.get("batchId") for x in records}
            b = {x.get("batchId") for x in r2.get("data") or []}
            ok = bool(b) and not (a & b)
            rec("paging with afterKey", "PASS" if ok else "FAIL",
                f"page 1 batches {sorted(a)}; page 2 batches {sorted(b)}")
        except Exception as e:
            rec("paging with afterKey", "FAIL", str(e))
    else:
        rec("paging with afterKey", "UNCLEAR", "the first page had no afterKey")

    def check(name, extra, predicate, base_params=None):
        q = dict(base_params if base_params is not None else base)
        q.update(extra)
        try:
            r = getter("search/results", dict(q, size=20))
            cnt = int(r.get("count", -1))
            recs = r.get("data") or []
        except Exception as e:
            rec(name, "FAIL", str(e))
            return
        if cnt == 0 or not recs:
            rec(name, "UNCLEAR", f"filter {extra} returned no records")
            return
        bad = [x for x in recs if not predicate(x)]
        if bad:
            rec(name, "FAIL", f"filter {extra}: {len(bad)} of {len(recs)} returned records do not match it")
        elif cnt >= total and base_params is None:
            rec(name, "UNCLEAR", f"filter {extra}: records match but the count did not drop ({cnt} vs {total})")
        else:
            rec(name, "PASS", f"filter {extra}: count {cnt}; all {len(recs)} checked records match")

    try:
        c_bare = int(getter("search/results", {"dataSources": "EarthD", "taxons": "igneous", "size": 1})["count"])
        c_empty = int(getter("search/results", {"dataSources": "EarthD", "taxons": "igneous::[]", "size": 1})["count"])
        rec("group syntax taxons=igneous vs igneous::[]", "PASS" if c_bare == c_empty else "FAIL",
            f"counts: bare {c_bare}, with ::[] {c_empty} (the website uses ::[])")
    except Exception as e:
        rec("group syntax taxons=igneous vs igneous::[]", "FAIL", str(e))
    try:
        jv, _ = fetch_vocabulary("journals", {"dataSources": "EarthD"}, getter=getter, max_pages=1)
        if jv:
            jname = jv[0]["name"]
            check("filter journals", {"journals": jname},
                  lambda x, t=str(jname).lower(): str(x.get("citationContainerTitle", "")).lower() == t,
                  base_params={"dataSources": "EarthD"})
        else:
            rec("filter journals", "UNCLEAR", "the journals list is empty")
    except Exception as e:
        rec("filter journals", "FAIL", f"vocabulary: {e}")
    check("variables item syntax", {"variables": "MAJ::[SiO2]"},
          lambda x: any(v.get("variable") == "SiO2" for v in x.get("variables") or []),
          base_params={"analysisTypes": "rock", "variables": "MAJ::[SiO2]"})

    for facet, label in (("laboratories", "laboratories"), ("dataSources", "dataSources"),
                         ("expeditions", "expeditions"), ("geoFeatures", "geoFeatures"),
                         ("taxons", "taxons"), ("tectonicSettings", "tectonicSettings")):
        try:
            items, _ = fetch_vocabulary(facet, base, getter=getter, max_pages=1)
        except Exception as e:
            rec(f"filter {label}", "FAIL", f"vocabulary: {e}")
            continue
        if not items:
            rec(f"filter {label}", "UNCLEAR", "the vocabulary list is empty for this search")
            continue
        first = items[0]
        subs = first.get("subValues") or []
        if subs:
            value, target = picked_value(first["name"], subs[0]["name"]), str(subs[0]["name"]).lower()
        else:
            value, target = first["name"], str(first["name"]).lower()
        check(f"filter {label}", {facet: value}, lambda x, f=facet, t=target: t in _record_values(x, f))
    return out


# ---------------------------------------------------------- file reading
def read_table_file(path):
    """Read a CSV / TSV / Excel file exactly as it is."""
    suffix = Path(path).suffix.lower()
    if suffix in (".xlsx", ".xlsm", ".xls"):
        return pd.read_excel(path)
    last = None
    for enc in ("utf-8-sig", "latin-1"):
        try:
            return _decimal_commas_to_numbers(
                pd.read_csv(path, sep=None, engine="python", encoding=enc))
        except UnicodeDecodeError as e:
            last = e
    raise last


def _decimal_commas_to_numbers(df):
    """Text columns that are entirely numbers written with a decimal comma
    (e.g. 50,1) become numeric. Other columns are left untouched."""
    for col in df.columns:
        if df[col].dtype == object or pd.api.types.is_string_dtype(df[col]):
            as_text = df[col].dropna().astype(str).str.strip()
            if len(as_text) and as_text.str.fullmatch(r"-?\d+(,\d+)?").all():
                df[col] = pd.to_numeric(df[col].astype(str).str.strip().str.replace(",", ".", regex=False),
                                        errors="coerce")
    return df


def list_zip_tables(path):
    """[(member name, size)] of the table-like files inside a zip, and all member names."""
    with zipfile.ZipFile(path) as zf:
        infos = zf.infolist()
        tables = [(i.filename, i.file_size) for i in infos
                  if not i.is_dir() and Path(i.filename).suffix.lower() in TABLE_EXTENSIONS]
        return tables, [(i.filename, i.file_size) for i in infos if not i.is_dir()]


def read_zip_member(path, member):
    """Read one table inside a zip (extracted to a temporary file, then read as usual)."""
    tmp = Path(tempfile.mkdtemp(prefix="ec_zip_"))
    try:
        target = tmp / ("member" + Path(member).suffix.lower())
        with zipfile.ZipFile(path) as zf, zf.open(member) as src, open(target, "wb") as dst:
            shutil.copyfileobj(src, dst)
        return read_table_file(target)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def download_export(url, dest_dir, trace=None, max_bytes=MAX_DOWNLOAD_BYTES):
    """Download the export zip whose link EarthChem e-mailed. Only https links to
    EarthChem's own export bucket are accepted."""
    parts = urllib.parse.urlparse(url.strip())
    host = (parts.hostname or "").lower()
    if parts.scheme != "https" or not (host.startswith("earthchem") and host.endswith(".amazonaws.com")) \
            or not parts.path.lower().endswith(".zip"):
        raise EarthChemError("This does not look like the export link from EarthChem's e-mail "
                             "(expected https://earthchem-...amazonaws.com/....zip).")
    target = Path(dest_dir) / Path(parts.path).name
    if trace:
        trace(f"Downloading {url} -> {target}")
    req = urllib.request.Request(url.strip(), headers={"User-Agent": USER_AGENT})
    size = 0
    try:
        with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT) as resp, open(target, "wb") as out:
            while True:
                chunk = resp.read(1024 * 256)
                if not chunk:
                    break
                size += len(chunk)
                if size > max_bytes:
                    raise EarthChemError("The export is larger than the 1 GB safety limit.")
                out.write(chunk)
    except urllib.error.HTTPError as e:
        raise EarthChemError(f"HTTP {e.code} {e.reason} while downloading the export (links may expire).")
    except (urllib.error.URLError, OSError) as e:
        raise EarthChemError(f"Could not download the export: {e}")
    if trace:
        trace(f"Downloaded {size} bytes")
    return target


def filter_columns(df, wanted_text):
    """Keep all text columns plus the numeric columns named in wanted_text
    (comma / newline separated, case and punctuation insensitive).
    Returns (DataFrame, list of requested names that were not found)."""
    wanted = [w.strip() for w in re.split(r"[,\n;]", wanted_text) if w.strip()]
    if not wanted:
        return df, []
    wanted_norm = {_norm(w): w for w in wanted}
    keep, found = [], set()
    for col in df.columns:
        if not pd.api.types.is_numeric_dtype(df[col]):
            keep.append(col)
        elif _norm(col) in wanted_norm or _norm(re.sub(r"\s*\[.*\]$", "", str(col))) in wanted_norm:
            keep.append(col)
            found.add(_norm(col) if _norm(col) in wanted_norm else _norm(re.sub(r"\s*\[.*\]$", "", str(col))))
    missing = [w for n, w in wanted_norm.items() if n not in found]
    return df[keep], missing


def rows_for_import(df, provenance, timestamp, units=None):
    """Convert a DataFrame into the list of dicts the toolkit imports.
    Values are passed through unchanged (no rounding); empty cells are skipped.
    units: {column: unit} for columns that are all in one unit. They are added to every row as
    '<column> unit' so the main application can convert them to its standard units; columns whose
    units differ between rows already carry their own '<column> unit' cells."""
    units = units or {}
    rows = []
    id_col = next((c for c in df.columns if _norm(c) in {_norm(i) for i in _ID_COLUMNS}), None)
    for _, row in df.iterrows():
        entry = {}
        for col in df.columns:
            val = row[col]
            if val is None or (not isinstance(val, str) and pd.isna(val)):
                continue
            if isinstance(val, (np.integer,)):
                val = int(val)
            elif isinstance(val, (np.floating,)):
                val = float(val)
            entry[str(col)] = val
        for col, unit in units.items():
            if col in entry and f"{col} unit" not in entry:
                entry[f"{col} unit"] = unit
        if id_col is not None and id_col in entry:
            entry["Sample_ID"] = str(entry[id_col])
        entry["Retrieved_From"] = provenance
        entry["Retrieved_On"] = timestamp
        rows.append(entry)
    return rows


def describe_notes(notes):
    """Plain-language lines about what the user should know about a downloaded table."""
    lines = []
    basis = ("as measured (valueMeas, in the column 'unit')" if notes["value_mode"] == "measured"
             else "display values (displayValue, in the website's display unit)")
    lines.append(f"Values are {basis}." + ("" if notes.get("harmonized") else " The plugin does not convert units."))
    lines.append(f"Analysis batches: {notes['n_records']}; single measurements: {notes['n_measurements']}.")
    if notes.get("harmonized"):
        lines.append("UNITS CONVERTED (you asked for this). Each column was converted to its most common unit "
                     "by exact powers of ten (e.g. ppb->ppm: /1000, wt%->ppm: x10000). A unit written as '%' was "
                     "READ AS wt% (assumption). The long table keeps the received Value/Unit and adds "
                     "Value_Common/Unit_Common. Converted columns:")
        for col, r in list(notes["harmonized"].items())[:60]:
            extra = f", {r['left_as_received']} left as received (not convertible)" if r["left_as_received"] else ""
            lines.append(f"   {col}: {r['converted']} value(s) converted to {r['to']}{extra}")
    if notes["mixed_units"]:
        lines.append("WARNING - these columns mix units; each has a '<name> unit' column. Do not average "
                     "them before converting:")
        for col, u in notes["mixed_units"].items():
            lines.append(f"   {col}: {', '.join(map(str, u))}")
    if notes["single_units"]:
        shown = ", ".join(f"{c} [{u}]" for c, u in list(notes["single_units"].items())[:40])
        lines.append("Units (one per column): " + shown + (" ..." if len(notes["single_units"]) > 40 else ""))
    if notes["nonnumeric"]:
        lines.append("Values that are not plain numbers were left empty in the wide table (the long table "
                     "keeps the original text in Value_Text):")
        for col, vals in list(notes["nonnumeric"].items())[:15]:
            lines.append(f"   {col}: {len(vals)} value(s), e.g. {vals[:3]}")
    if notes["duplicate_batches"]:
        lines.append(f"Note: {notes['duplicate_batches']} batch id(s) occurred more than once in the download.")
    if notes["duplicate_variables"]:
        lines.append(f"Note: {notes['duplicate_variables']} variable(s) occurred more than once in one batch "
                     "(extra ones got a _2 suffix).")
    return lines


# =============================================================== the plugin
class GeochemAdvancedPlugin:
    def __init__(self, main_app):
        self.app = main_app
        self.window = None
        self.df = pd.DataFrame()
        self.tables = {}
        self.provenance = ""
        self.is_fetching = False
        self.progress = None
        self._debug_on = True
        self._notes_lines = []
        self._map_canvas = None
        self._temp_dirs = []
        self._getter = functools.partial(api_get_json, trace=self._trace)
        self._ui_queue = queue.Queue()

    # ------------------------------------------------------------------ UI
    def open_window(self):
        if self.window and self.window.winfo_exists():
            self.window.lift()
            return
        self.window = tk.Toplevel(self.app.root)
        self.window.title(f"{PLUGIN_INFO['icon']} {PLUGIN_INFO['name']} v{PLUGIN_INFO['version']}")
        self.window.geometry("1320x840")
        self._create_ui()
        self._ui_queue = queue.Queue()  # fresh: drops messages meant for a closed window
        self._pump_ui(self.window)
        self._log_environment()

    def _create_ui(self):
        header = tk.Frame(self.window, bg="#2c3e50")
        header.pack(fill=tk.X)
        tk.Label(header, text="🌐 Geochemical Data Explorer (real data only)",
                 font=("Arial", 16, "bold"), bg="#2c3e50", fg="white", pady=10).pack()

        paned = tk.PanedWindow(self.window, orient=tk.HORIZONTAL, sashwidth=8)
        paned.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        left = tk.Frame(paned, bg="#ecf0f1", relief=tk.RAISED, borderwidth=1)
        paned.add(left, minsize=460)
        right = tk.Frame(paned, bg="white")
        paned.add(right, minsize=600)
        self._setup_left_panel(left)
        self._setup_right_panel(right)

    def _scrollable(self, parent, bg):
        canvas = tk.Canvas(parent, bg=bg, highlightthickness=0)
        vsb = ttk.Scrollbar(parent, orient="vertical", command=canvas.yview)
        inner = tk.Frame(canvas, bg=bg)
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        win = canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(win, width=e.width))
        canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)
        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        def wheel(event):
            canvas.yview_scroll(-1 if (getattr(event, "delta", 0) > 0 or getattr(event, "num", 0) == 4) else 1, "units")
        canvas.bind("<Enter>", lambda e: (canvas.bind_all("<MouseWheel>", wheel),
                                          canvas.bind_all("<Button-4>", wheel), canvas.bind_all("<Button-5>", wheel)))
        canvas.bind("<Leave>", lambda e: (canvas.unbind_all("<MouseWheel>"),
                                          canvas.unbind_all("<Button-4>"), canvas.unbind_all("<Button-5>")))
        return inner

    def _setup_left_panel(self, parent):
        bottom = tk.Frame(parent, bg="#ecf0f1")
        bottom.pack(side=tk.BOTTOM, fill=tk.X)
        tabs = ttk.Notebook(parent)
        tabs.pack(side=tk.TOP, fill=tk.BOTH, expand=True, padx=4, pady=4)
        search_tab = tk.Frame(tabs, bg="#ecf0f1")
        files_tab = tk.Frame(tabs, bg="#ecf0f1")
        tabs.add(search_tab, text="🔍 Search")
        tabs.add(files_tab, text="📂 Files & export")
        self._build_search_tab(self._scrollable(search_tab, "#ecf0f1"))
        self._build_files_tab(self._scrollable(files_tab, "#ecf0f1"))

        action = tk.Frame(bottom, bg="#ecf0f1", pady=4)
        action.pack(fill=tk.X, padx=8)
        tk.Button(action, text="📥 Import all to toolkit", bg="#3498db", fg="white",
                  width=20, command=self._import_to_main).pack(side=tk.LEFT, padx=3)
        tk.Button(action, text="💾 Save table as CSV...", command=self._save_table).pack(side=tk.LEFT, padx=3)
        web = tk.Frame(bottom, bg="#ecf0f1")
        web.pack(fill=tk.X, padx=8)
        for name, url in WEBSITES.items():
            tk.Button(web, text=f"↗ {name}", font=("Arial", 8),
                      command=lambda u=url: webbrowser.open(u)).pack(side=tk.LEFT, padx=2)
        self.status_label = tk.Label(bottom, text="Ready", bg="#ecf0f1", fg="#7f8c8d",
                                     wraplength=430, justify=tk.LEFT)
        self.status_label.pack(fill=tk.X, padx=8, pady=3)
        self.progress = ttk.Progressbar(bottom, mode="indeterminate")
        self.progress.pack(fill=tk.X, padx=8, pady=3)

    def _build_search_tab(self, tab):
        tk.Label(tab, text="Set the filters from the top down, like on the PetDB website: each list is "
                           "narrowed by what you chose before. Empty = no restriction.",
                 bg="#ecf0f1", fg="#7f8c8d", wraplength=420, justify=tk.LEFT).pack(fill=tk.X, padx=8, pady=(4, 0))
        self.facet_vars = {}
        for title, group in FACET_GROUPS:
            outer = tk.Frame(tab, bg="#ecf0f1")
            outer.pack(fill=tk.X, padx=6, pady=3)
            body = tk.Frame(outer, bg="#ecf0f1", padx=6, pady=2)
            head = tk.Button(outer, text=f"▾ {title}", anchor="w", relief=tk.FLAT, bg="#d5dbdb",
                             font=("Arial", 10, "bold"))
            head.pack(fill=tk.X)
            body.pack(fill=tk.X)

            def toggle(h=head, b=body, t=title):
                if b.winfo_ismapped():
                    b.pack_forget()
                    h.config(text=f"▸ {t}")
                else:
                    b.pack(fill=tk.X)
                    h.config(text=f"▾ {t}")
            head.config(command=toggle)
            for i, (key, label) in enumerate(group):
                tk.Label(body, text=label, bg="#ecf0f1", anchor="w").grid(row=i, column=0, sticky="w", pady=1)
                var = tk.StringVar()
                ttk.Entry(body, textvariable=var, width=24).grid(row=i, column=1, sticky="ew", padx=3, pady=1)
                tk.Button(body, text="Pick…", font=("Arial", 8),
                          command=lambda k=key, l=label: self._pick(k, l)).grid(row=i, column=2, padx=1)
                tk.Button(body, text="✕", font=("Arial", 8), width=2,
                          command=lambda v=var: v.set("")).grid(row=i, column=3, padx=1)
                self.facet_vars[key] = var
            body.grid_columnconfigure(1, weight=1)

        years = tk.LabelFrame(tab, text="Publication year - applied AFTER download (PetDB has no year search)", padx=6, pady=4, bg="#ecf0f1")
        years.pack(fill=tk.X, padx=6, pady=4)
        self.year_from, self.year_to = tk.StringVar(), tk.StringVar()
        tk.Label(years, text="From", bg="#ecf0f1").pack(side=tk.LEFT)
        ttk.Entry(years, textvariable=self.year_from, width=7).pack(side=tk.LEFT, padx=4)
        tk.Label(years, text="to", bg="#ecf0f1").pack(side=tk.LEFT)
        ttk.Entry(years, textvariable=self.year_to, width=7).pack(side=tk.LEFT, padx=4)

        area = tk.LabelFrame(tab, text="🗺 Area - applied AFTER download (PetDB has no area search)", padx=6, pady=4, bg="#ecf0f1")
        area.pack(fill=tk.X, padx=6, pady=4)
        self.bbox_vars = {}
        for i, (key, label) in enumerate(_BBOX_FIELDS):
            tk.Label(area, text=label, bg="#ecf0f1").grid(row=i // 2, column=(i % 2) * 2, sticky="e")
            var = tk.StringVar()
            ttk.Entry(area, textvariable=var, width=9).grid(row=i // 2, column=(i % 2) * 2 + 1, padx=4, pady=1)
            self.bbox_vars[key] = var

        extra = tk.LabelFrame(tab, text="Extra parameters (advanced: name=value&name2=value2)",
                              padx=6, pady=4, bg="#ecf0f1")
        extra.pack(fill=tk.X, padx=6, pady=4)
        self.extra_var = tk.StringVar()
        ttk.Entry(extra, textvariable=self.extra_var).pack(fill=tk.X)

        opts = tk.LabelFrame(tab, text="Download options", padx=6, pady=4, bg="#ecf0f1")
        opts.pack(fill=tk.X, padx=6, pady=4)
        row = tk.Frame(opts, bg="#ecf0f1")
        row.pack(fill=tk.X)
        tk.Label(row, text="Max analyses:", bg="#ecf0f1").pack(side=tk.LEFT)
        self.max_rows = tk.IntVar(value=500)
        tk.Spinbox(row, from_=10, to=200000, increment=100, textvariable=self.max_rows,
                   width=8).pack(side=tk.LEFT, padx=4)
        tk.Label(row, text="per request:", bg="#ecf0f1").pack(side=tk.LEFT, padx=(8, 0))
        self.page_size = tk.IntVar(value=DEFAULT_PAGE_SIZE)
        tk.Spinbox(row, from_=10, to=1000, increment=10, textvariable=self.page_size,
                   width=6).pack(side=tk.LEFT, padx=4)
        row2 = tk.Frame(opts, bg="#ecf0f1")
        row2.pack(fill=tk.X, pady=2)
        tk.Label(row2, text="Value:", bg="#ecf0f1").pack(side=tk.LEFT)
        self.value_mode = tk.StringVar(value="measured")
        ttk.Combobox(row2, textvariable=self.value_mode, state="readonly", width=34,
                     values=("measured", "display")).pack(side=tk.LEFT, padx=4)
        tk.Label(row2, text="(measured = original unit; display = website unit)", bg="#ecf0f1",
                 fg="#7f8c8d", font=("Arial", 8)).pack(side=tk.LEFT)
        row3 = tk.Frame(opts, bg="#ecf0f1")
        row3.pack(fill=tk.X, pady=2)
        tk.Label(row3, text="Table:", bg="#ecf0f1").pack(side=tk.LEFT)
        self.layout_var = tk.StringVar(value="wide")
        self.layout_box = ttk.Combobox(row3, textvariable=self.layout_var, state="readonly", width=10,
                                       values=("wide", "long"))
        self.layout_box.pack(side=tk.LEFT, padx=4)
        self.layout_box.bind("<<ComboboxSelected>>", lambda e: self._apply_layout())
        tk.Label(row3, text="wide = one row per analysis; long = one row per measurement",
                 bg="#ecf0f1", fg="#7f8c8d", font=("Arial", 8)).pack(side=tk.LEFT)
        self.harmonize_var = tk.BooleanVar(value=False)
        tk.Checkbutton(opts, text="Convert mixed units (ppb→ppm→wt%, exact; % read as wt%)",
                       variable=self.harmonize_var, bg="#ecf0f1").pack(anchor="w")
        self.all_meta_var = tk.BooleanVar(value=False)
        tk.Checkbutton(opts, text="Include every metadata field of the service (EC_ columns)",
                       variable=self.all_meta_var, bg="#ecf0f1").pack(anchor="w")

        btns = tk.Frame(tab, bg="#ecf0f1")
        btns.pack(fill=tk.X, padx=6, pady=4)
        self.count_btn = tk.Button(btns, text="🔢 Count", width=9, command=self._start_count)
        self.count_btn.pack(side=tk.LEFT, padx=2)
        self.fetch_btn = tk.Button(btns, text="⬇ Search & download", bg="#27ae60", fg="white",
                                   font=("Arial", 10, "bold"), width=19, command=self._start_fetch)
        self.fetch_btn.pack(side=tk.LEFT, padx=2)
        self.map_btn = tk.Button(btns, text="🗺 Map", width=7, command=self._start_map)
        self.map_btn.pack(side=tk.LEFT, padx=2)
        self.outputs_btn = tk.Button(btns, text="🧪 Methods/labs", width=13, command=self._start_outputs)
        self.outputs_btn.pack(side=tk.LEFT, padx=2)

        colbox = tk.LabelFrame(tab, text="🧪 Keep only these numeric columns (optional)",
                               padx=6, pady=4, bg="#ecf0f1")
        colbox.pack(fill=tk.X, padx=6, pady=4)
        self.elements_text = scrolledtext.ScrolledText(colbox, height=3)
        self.elements_text.pack(fill=tk.X)
        tk.Label(colbox, text="Leave empty to keep every column. Text columns (IDs, references) are always kept.",
                 bg="#ecf0f1", fg="#7f8c8d", wraplength=400, justify=tk.LEFT).pack(anchor="w")

    def _build_files_tab(self, tab):
        filebox = tk.LabelFrame(tab, text="📂 Open a file you downloaded (CSV / TSV / Excel / zip)",
                                padx=8, pady=6, bg="#ecf0f1")
        filebox.pack(fill=tk.X, padx=6, pady=6)
        row = tk.Frame(filebox, bg="#ecf0f1")
        row.pack(fill=tk.X)
        tk.Label(row, text="Database it came from:", bg="#ecf0f1").pack(side=tk.LEFT)
        self.file_db_name = tk.StringVar()
        ttk.Entry(row, textvariable=self.file_db_name, width=22).pack(side=tk.LEFT, padx=4)
        tk.Button(filebox, text="📂 Open file...", command=self._open_file).pack(anchor="w", pady=4)

        exp = tk.LabelFrame(tab, text="📧 Full export by e-mail (uses the filters of the Search tab)",
                            padx=8, pady=6, bg="#ecf0f1")
        exp.pack(fill=tk.X, padx=6, pady=6)
        tk.Label(exp, text="EarthChem prepares a complete export and e-mails you a download link.\n"
                           "Your address is sent to EarthChem for this request only; the toolkit does not store it.",
                 bg="#ecf0f1", fg="#7f8c8d", justify=tk.LEFT, wraplength=400).pack(anchor="w")
        r1 = tk.Frame(exp, bg="#ecf0f1")
        r1.pack(fill=tk.X, pady=2)
        tk.Label(r1, text="E-mail:", bg="#ecf0f1").pack(side=tk.LEFT)
        self.email_var = tk.StringVar()
        ttk.Entry(r1, textvariable=self.email_var, width=30).pack(side=tk.LEFT, padx=4)
        r2 = tk.Frame(exp, bg="#ecf0f1")
        r2.pack(fill=tk.X, pady=2)
        tk.Label(r2, text="Purpose:", bg="#ecf0f1").pack(side=tk.LEFT)
        self.purpose_var = tk.StringVar(value="research")
        ttk.Combobox(r2, textvariable=self.purpose_var, state="readonly", width=14,
                     values=EXPORT_PURPOSES).pack(side=tk.LEFT, padx=4)
        self.export_btn = tk.Button(exp, text="📧 Request export...", command=self._start_export)
        self.export_btn.pack(anchor="w", pady=4)

        link = tk.LabelFrame(tab, text="⬇ Open an export: paste the link from the e-mail",
                             padx=8, pady=6, bg="#ecf0f1")
        link.pack(fill=tk.X, padx=6, pady=6)
        self.link_var = tk.StringVar()
        ttk.Entry(link, textvariable=self.link_var).pack(fill=tk.X)
        self.link_btn = tk.Button(link, text="⬇ Download & open", command=self._start_link_download)
        self.link_btn.pack(anchor="w", pady=4)
        tk.Label(link, text="Or download the zip in your browser and use 'Open file...'.",
                 bg="#ecf0f1", fg="#7f8c8d", wraplength=400, justify=tk.LEFT).pack(anchor="w")

    def _setup_right_panel(self, parent):
        self.notebook = ttk.Notebook(parent)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        self.tab_data = tk.Frame(self.notebook)
        self.notebook.add(self.tab_data, text="📊 Data")
        self.tree = self._make_tree(self.tab_data)

        self.tab_map = tk.Frame(self.notebook)
        self.notebook.add(self.tab_map, text="🗺 Map")
        self.map_frame = tk.Frame(self.tab_map, bg="white")
        self.map_frame.pack(fill=tk.BOTH, expand=True)
        tk.Label(self.map_frame, text="Use the 🗺 Map button to show where the matching analyses are.",
                 bg="white", fg="#7f8c8d").pack(pady=30)

        self.tab_outputs = tk.Frame(self.notebook)
        self.notebook.add(self.tab_outputs, text="🧪 Methods / labs")
        self.outputs_tree = self._make_tree(self.tab_outputs)

        self.tab_info = tk.Frame(self.notebook)
        self.notebook.add(self.tab_info, text="ℹ️ Info")
        self.info_text = scrolledtext.ScrolledText(self.tab_info, wrap=tk.WORD, font=("Courier", 10))
        self.info_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        self.tab_log = tk.Frame(self.notebook)
        self.notebook.add(self.tab_log, text="📝 Log")
        bar = tk.Frame(self.tab_log)
        bar.pack(fill=tk.X, padx=5, pady=(5, 0))
        self.debug_var = tk.BooleanVar(value=True)
        tk.Checkbutton(bar, text="🐞 Debug", variable=self.debug_var,
                       command=lambda: setattr(self, "_debug_on", bool(self.debug_var.get()))
                       ).pack(side=tk.LEFT)
        self.test_btn = tk.Button(bar, text="🩺 Test connection", command=self._start_selftest)
        self.test_btn.pack(side=tk.LEFT, padx=6)
        tk.Button(bar, text="📋 Copy log", command=self._copy_log).pack(side=tk.LEFT, padx=2)
        tk.Button(bar, text="💾 Save log...", command=self._save_log).pack(side=tk.LEFT, padx=2)
        tk.Button(bar, text="🗑 Clear", command=lambda: self.log_text.delete(1.0, tk.END)).pack(side=tk.LEFT, padx=2)
        self.log_text = scrolledtext.ScrolledText(self.tab_log, wrap=tk.WORD, font=("Courier", 9))
        self.log_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

    def _make_tree(self, parent):
        frame = tk.Frame(parent)
        frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        vsb = ttk.Scrollbar(frame, orient="vertical")
        hsb = ttk.Scrollbar(frame, orient="horizontal")
        tree = ttk.Treeview(frame, yscrollcommand=vsb.set, xscrollcommand=hsb.set,
                            selectmode="extended", show="headings")
        vsb.config(command=tree.yview)
        hsb.config(command=tree.xview)
        hsb.pack(side=tk.BOTTOM, fill=tk.X)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)
        tree.pack(fill=tk.BOTH, expand=True)
        tree._fitter = ColumnFitter(tree, fixed={}) if ColumnFitter else None
        return tree

    # ------------------------------------------------------------- helpers
    def _log(self, msg):
        try:
            self.log_text.insert(tk.END, f"[{datetime.now().strftime('%H:%M:%S')}] {msg}\n")
            self.log_text.see(tk.END)
        except tk.TclError:
            pass

    def _trace(self, msg):
        """Debug output: console + Log tab (safe to call from worker threads)."""
        if not self._debug_on:
            return
        print(f"[geochem_advanced] {msg}")
        self._ui(lambda m=msg: self._log(m))

    def _log_environment(self):
        self._trace(f"Python {sys.version.split()[0]} on {platform.platform()}; "
                    f"pandas {pd.__version__}; numpy {np.__version__}")
        self._trace(f"API: {API_BASE}; default page size {DEFAULT_PAGE_SIZE}; timeout {REQUEST_TIMEOUT}s")

    def _copy_log(self):
        text = self.log_text.get(1.0, tk.END)
        self.window.clipboard_clear()
        self.window.clipboard_append(text)
        self._set_status("Log copied to the clipboard", "green")

    def _save_log(self):
        path = filedialog.asksaveasfilename(
            parent=self.window, defaultextension=".txt", initialfile="geochem_advanced_log.txt",
            filetypes=[("Text", "*.txt"), ("All files", "*.*")])
        if path:
            Path(path).write_text(self.log_text.get(1.0, tk.END), encoding="utf-8")
            self._set_status(f"Log saved to {path}", "green")

    def _ui(self, fn):
        """Run fn in the Tk thread. Safe from worker threads: they only queue it;
        _pump_ui (Tk thread) runs it."""
        self._ui_queue.put(fn)

    def _pump_ui(self, window):
        if window is not self.window or not window.winfo_exists():
            return
        try:
            while True:
                fn = self._ui_queue.get_nowait()
                try:
                    fn()
                except Exception:
                    traceback.print_exc()
        except queue.Empty:
            pass
        self.app.root.after(50, self._pump_ui, window)

    def _set_status(self, text, color="#7f8c8d"):
        self.status_label.config(text=text, fg=color)

    def _set_busy(self, busy, text=""):
        self.is_fetching = busy
        state = tk.DISABLED if busy else tk.NORMAL
        self.fetch_btn.config(state=state, text="Working..." if busy else "⬇ Search & download")
        for b in (self.count_btn, self.map_btn, self.outputs_btn, self.test_btn, self.export_btn, self.link_btn):
            b.config(state=state)
        if busy:
            self.progress.start()
            self._set_status(text, "orange")
        else:
            self.progress.stop()

    def _fail(self, title, error):
        self._set_busy(False)
        self._set_status(f"{title}: {error}", "#c0392b")
        self._log(f"{title}: {error}")
        try:
            self.window.lift()
            messagebox.showerror(title, str(error), parent=self.window)
        except tk.TclError:
            pass

    def _filter_params(self, exclude=None, tolerant=False):
        """Query parameters from the Search tab. tolerant=True ignores input errors."""
        try:
            facets = {k: v.get() for k, v in self.facet_vars.items() if k != exclude}
            return build_filter_params(facets, self.extra_var.get())
        except ValueError:
            if tolerant:
                return {}
            raise

    def _local_filters(self):
        bbox = tuple(self.bbox_vars[k].get() for k, _ in _BBOX_FIELDS)
        return parse_local_filters(self.year_from.get(), self.year_to.get(), bbox)

    def _describe_params(self, params):
        return urllib.parse.urlencode(params) if params else "(no filters)"

    # --------------------------------------------------------------- pickers
    def _pick(self, key, label):
        if self.is_fetching:
            return
        try:
            params = self._filter_params(exclude=key)
        except ValueError as e:
            messagebox.showwarning("Pick", str(e), parent=self.window)
            return
        if key in BIG_LISTS and not params:
            # the website offers no options here until other filters narrow the search
            self._open_picker(key, label, [], False, unavailable=True)
            return
        self._set_busy(True, f"Loading the {label} list...")

        def work():
            info = {}
            try:
                items, partial = fetch_vocabulary(key, params, getter=self._getter, trace=self._trace, info=info)
                self._ui(lambda: (self._set_busy(False),
                                  self._open_picker(key, label, items, partial, large=info.get("large", False))))
            except EarthChemError as e:
                if "HTTP 5" in str(e) or "HTTP 414" in str(e):
                    # like the website's "No options available": the service cannot build this list
                    # (usually because it is too large for the current filters)
                    self._trace(f"{label} list unavailable: {str(e)[:120]}")
                    self._ui(lambda: (self._set_busy(False), self._open_picker(key, label, [], False, unavailable=True)))
                else:
                    self._trace(traceback.format_exc())
                    self._ui(lambda e=e: self._fail(f"Could not load the {label} list", e))
            except Exception as e:
                self._trace(traceback.format_exc())
                self._ui(lambda e=e: self._fail(f"Could not load the {label} list", e))

        threading.Thread(target=work, daemon=True).start()

    def _open_picker(self, key, label, items, partial, large=False, unavailable=False):
        dlg = tk.Toplevel(self.window)
        dlg.title(f"Pick: {label}")
        dlg.geometry("520x560")
        dlg.transient(self.window)
        top = tk.Frame(dlg)
        top.pack(fill=tk.X, padx=8, pady=6)
        tk.Label(top, text="Search list:").pack(side=tk.LEFT)
        search_var = tk.StringVar()
        ttk.Entry(top, textvariable=search_var).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=4)
        note = f"{len(items)} entries (narrowed by your other filters)."
        if unavailable:
            note = ("No options available right now. The service did not return this list, usually because it "
                    "is too large for the current filters (the website shows 'No options available' too). "
                    "Narrow the search with other filters first (for example a data source, rock type, "
                    "geographic feature or expedition) and try again, or type a value below.")
        elif large:
            note += (" The service flags this as a very large list, so it may be cut off; "
                     "narrowing with other filters shows the rest.")
        if partial:
            note += " The list may be incomplete: type a value below if it is missing."
        tk.Label(dlg, text=note, fg="#7f8c8d", wraplength=490, justify=tk.LEFT).pack(anchor="w", padx=8)
        frame = tk.Frame(dlg)
        frame.pack(fill=tk.BOTH, expand=True, padx=8, pady=4)
        tree = ttk.Treeview(frame, columns=("n",), selectmode="extended")
        tree.heading("#0", text="name")
        tree.heading("n", text="records")
        tree.column("n", width=90, anchor=tk.E)
        vsb = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)
        tree.pack(fill=tk.BOTH, expand=True)
        values = {}
        limit = 3000

        def fill(*_):
            tree.delete(*tree.get_children())
            values.clear()
            needle = search_var.get().strip().lower()
            shown = 0
            for it in items:
                name = str(it.get("name"))
                subs = it.get("subValues") or []
                matching = [s for s in subs if needle in str(s.get("name")).lower()]
                if needle and needle not in name.lower() and not matching:
                    continue
                if shown >= limit:
                    break
                shown += 1
                pid = tree.insert("", tk.END, text=name, values=(it.get("docCount", ""),),
                                  open=bool(needle and matching))
                values[pid] = name + "::[]" if key == "taxons" else picked_value(name)
                for s in (matching if needle and needle not in name.lower() else subs):
                    cid = tree.insert(pid, tk.END, text=str(s.get("name")), values=(s.get("docCount", ""),))
                    values[cid] = picked_value(name, str(s.get("name")))
        search_var.trace_add("write", fill)
        fill()

        typed = tk.Frame(dlg)
        typed.pack(fill=tk.X, padx=8, pady=2)
        tk.Label(typed, text="Or type a value:").pack(side=tk.LEFT)
        typed_var = tk.StringVar()
        ttk.Entry(typed, textvariable=typed_var).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=4)

        def accept():
            chosen = [values[i] for i in tree.selection() if i in values]
            if typed_var.get().strip():
                chosen.append(typed_var.get().strip())
            if chosen:
                var = self.facet_vars[key]
                var.set(merge_picked(var.get(), chosen))
            dlg.destroy()
        btns = tk.Frame(dlg)
        btns.pack(fill=tk.X, padx=8, pady=8)
        tk.Button(btns, text="Add selected", bg="#27ae60", fg="white", command=accept).pack(side=tk.LEFT)
        tk.Button(btns, text="Cancel", command=dlg.destroy).pack(side=tk.LEFT, padx=6)

    # ------------------------------------------------------------ search I/O
    def _start_count(self):
        if self.is_fetching:
            return
        try:
            params = self._filter_params()
        except ValueError as e:
            messagebox.showwarning("Search", str(e), parent=self.window)
            return
        self._set_busy(True, "Counting matches...")

        def work():
            try:
                self._trace(f"Count request, params: {params}")
                n = get_count(params, getter=self._getter)
                self._ui(lambda: (self._set_busy(False),
                                  self._set_status(f"{n} matching analyses in PetDB", "green"),
                                  self._log(f"Count for {self._describe_params(params)}: {n}")))
            except Exception as e:
                self._trace(traceback.format_exc())
                self._ui(lambda e=e: self._fail("Count failed", e))

        threading.Thread(target=work, daemon=True).start()

    def _start_fetch(self):
        if self.is_fetching:
            return
        try:
            params = self._filter_params()
            local = self._local_filters()
            limit, page = int(self.max_rows.get()), int(self.page_size.get())
        except (ValueError, tk.TclError) as e:
            messagebox.showwarning("Search", str(e), parent=self.window)
            return
        if not params:
            messagebox.showwarning("Search", "Set at least one PetDB filter (otherwise this asks for the whole database).",
                                   parent=self.window)
            return
        value_mode, all_meta = self.value_mode.get(), bool(self.all_meta_var.get())
        harmonize = bool(self.harmonize_var.get())
        wanted_cols = self.elements_text.get(1.0, tk.END)
        self._set_busy(True, "Contacting PetDB...")

        def work():
            try:
                t0 = time.time()
                self._trace(f"Search request, params: {params}; max {limit}; page {page}")
                records, total = fetch_records(
                    params, limit, page, getter=self._getter, trace=self._trace,
                    progress=lambda got, want: self._ui(
                        lambda: self._set_status(f"Downloaded {got} of {want} analyses...", "orange")))
                if not records:
                    self._ui(lambda: (self._set_busy(False),
                                      self._set_status("No analyses match this search.", "#c0392b"),
                                      self._log(f"No results for {self._describe_params(params)}")))
                    return
                self._trace(f"Downloaded {len(records)} records (of {total}) in {time.time() - t0:.1f}s")
                n_downloaded = len(records)
                records, drop = apply_local_filters(records, local)
                if local:
                    self._trace(f"Local filter {local}: kept {len(records)} of {n_downloaded}; "
                                f"{drop['dropped_outside']} outside, {drop['dropped_unknown']} without year/coordinates")
                    if not records:
                        self._ui(lambda: (self._set_busy(False),
                                          self._set_status(f"None of the {n_downloaded} downloaded analyses is inside "
                                                           "your year/area limits.", "#c0392b")))
                        return
                wide, long_, notes = build_tables(records, value_mode, all_meta, harmonize)
                wide, missing = filter_columns(wide, wanted_cols)
                provenance = (f"EarthChem PetDB 2.0 API v5 ({self._describe_params(params)})")
                if local:
                    provenance += f" + local filter {local} on {n_downloaded} downloaded analyses"
                self._ui(lambda: self._show_result({"wide": wide, "long": long_}, provenance,
                                                   total if total is not None else len(records),
                                                   missing, notes))
            except Exception as e:
                self._trace(traceback.format_exc())
                self._ui(lambda e=e: self._fail("Search failed", e))

        threading.Thread(target=work, daemon=True).start()

    def _start_map(self):
        if self.is_fetching:
            return
        try:
            params = self._filter_params()
        except ValueError as e:
            messagebox.showwarning("Search", str(e), parent=self.window)
            return
        self._set_busy(True, "Loading the map data...")

        def work():
            try:
                pts, total = fetch_locations(params, getter=self._getter)
                self._ui(lambda: (self._set_busy(False), self._draw_map(pts, total, params)))
            except Exception as e:
                self._trace(traceback.format_exc())
                self._ui(lambda e=e: self._fail("Map failed", e))

        threading.Thread(target=work, daemon=True).start()

    def _draw_map(self, pts, total, params):
        try:
            from matplotlib.figure import Figure
            from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
        except Exception as e:
            self._fail("Map unavailable", f"matplotlib is needed for the map ({e})")
            return
        for w in self.map_frame.winfo_children():
            w.destroy()
        if not pts:
            tk.Label(self.map_frame, text="No locations for this search.", bg="white").pack(pady=30)
            self.notebook.select(self.tab_map)
            return
        arr = np.array(pts, dtype=float)
        lat, lon, cnt = arr[:, 0], arr[:, 1], arr[:, 2]
        fig = Figure(figsize=(7, 4.2), dpi=100)
        ax = fig.add_subplot(111)
        sizes = 10 + 90 * np.sqrt(cnt / cnt.max())
        sc = ax.scatter(lon, lat, s=sizes, c=np.log10(np.maximum(cnt, 1)), cmap="viridis",
                        alpha=0.75, linewidths=0)
        fig.colorbar(sc, ax=ax, label="log10(records per map cell)")
        df = self.df
        if not df.empty and "Latitude" in df.columns and "Longitude" in df.columns:
            ax.scatter(df["Longitude"], df["Latitude"], s=6, c="black", label="downloaded analyses")
            ax.legend(loc="lower left", fontsize=8)
        ax.set_xlabel("Longitude")
        ax.set_ylabel("Latitude")
        ax.grid(alpha=0.3)
        ax.set_title(f"PetDB: {len(pts)} map cells" + (f" (of {total})" if total is not None else ""), fontsize=10)
        canvas = FigureCanvasTkAgg(fig, master=self.map_frame)
        canvas.draw()
        canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)
        self._map_canvas = canvas
        self._log(f"Map: {len(pts)} cells for {self._describe_params(params)}")
        self.notebook.select(self.tab_map)
        self._set_status(f"Map drawn ({len(pts)} cells)", "green")

    def _start_outputs(self):
        if self.is_fetching:
            return
        try:
            params = self._filter_params()
        except ValueError as e:
            messagebox.showwarning("Search", str(e), parent=self.window)
            return
        self._set_busy(True, "Listing methods, laboratories and units...")

        def work():
            try:
                df = fetch_outputs(params, getter=self._getter)
                self._ui(lambda: self._show_outputs(df))
            except Exception as e:
                self._trace(traceback.format_exc())
                self._ui(lambda e=e: self._fail("Listing failed", e))

        threading.Thread(target=work, daemon=True).start()

    def _show_outputs(self, df):
        self._set_busy(False)
        self._fill_tree(self.outputs_tree, df, limit=3000)
        self.notebook.select(self.tab_outputs)
        self._set_status(f"{len(df)} variable/method/laboratory combinations for this search", "green")
        self._log(f"Methods/labs list: {len(df)} rows")

    # ------------------------------------------------------------- export
    def _start_export(self):
        if self.is_fetching:
            return
        try:
            params = self._filter_params()
        except ValueError as e:
            messagebox.showwarning("Export", str(e), parent=self.window)
            return
        email = self.email_var.get().strip()
        if not params:
            messagebox.showwarning("Export", "Set at least one filter first.", parent=self.window)
            return
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            messagebox.showwarning("Export", "Enter a valid e-mail address.", parent=self.window)
            return
        purpose = self.purpose_var.get()
        if not messagebox.askyesno(
                "Request export",
                f"Send this export request to EarthChem?\n\nFilters: {self._describe_params(params)}\n"
                f"Purpose: {purpose}\nA download link will be e-mailed to {email}.",
                parent=self.window):
            return
        query = dict(params, outputMetadata="default", exportPurpose=purpose, email=email,
                     mailingListOptIn="false", exportFeedback="")
        self._set_busy(True, "Sending the export request...")

        def work():
            try:
                text = api_request("exports/submit", query, trace=self._trace, method="POST")
                self._ui(lambda: (self._set_busy(False),
                                  self._log(f"Export request answered: {_preview(text, 500)}"),
                                  self._set_status("Export requested - watch your e-mail for the link", "green"),
                                  messagebox.showinfo(
                                      "Export requested",
                                      "EarthChem answered the request (see the Log tab). When the e-mail "
                                      "arrives, paste its link into 'Open an export'.", parent=self.window)))
            except Exception as e:
                self._trace(traceback.format_exc())
                self._ui(lambda e=e: self._fail("Export request failed", e))

        threading.Thread(target=work, daemon=True).start()

    def _start_link_download(self):
        if self.is_fetching:
            return
        url = self.link_var.get().strip()
        if not url:
            messagebox.showwarning("Export", "Paste the link from the e-mail first.", parent=self.window)
            return
        self._set_busy(True, "Downloading the export...")

        def work():
            try:
                tmp = Path(tempfile.mkdtemp(prefix="ec_export_"))
                self._temp_dirs.append(tmp)
                path = download_export(url, tmp, trace=self._trace)
                self._ui(lambda: (self._set_busy(False), self._open_path(str(path))))
            except Exception as e:
                self._trace(traceback.format_exc())
                self._ui(lambda e=e: self._fail("Download failed", e))

        threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------------------ test
    def _start_selftest(self):
        """Ask the service small questions, CHECK the answers and show the result."""
        if self.is_fetching:
            return
        self._set_busy(True, "Testing the connection (about a dozen small requests)...")

        def work():
            lines = []
            trace = lambda m: (lines.append(m), self._trace(m))
            try:
                trace("--- self-test ---")
                results = run_selftest(api_get_json, trace=trace)
            except Exception:
                trace("--- self-test CRASHED ---\n" + traceback.format_exc())
                results = [("self-test", "FAIL", "see the log")]
            summary = ["Self-test of the PetDB API:"]
            for name, status, detail in results:
                summary.append(f"  [{status}] {name} - {detail}")
            fails = sum(1 for r in results if r[1] == "FAIL")

            def done():
                self._set_busy(False)
                self._set_status("Test finished: all checks passed" if not fails else
                                 f"Test finished: {fails} check(s) FAILED - see Info / Log",
                                 "green" if not fails else "#c0392b")
                self.info_text.delete(1.0, tk.END)
                self.info_text.insert(1.0, "\n".join(summary))
                self.notebook.select(self.tab_log)
                self._log("\n".join(summary))
            self._ui(done)

        threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------------------- files
    def _open_file(self):
        path = filedialog.askopenfilename(
            parent=self.window, title="Open a downloaded geochemical data file",
            filetypes=[("Data files", "*.csv *.tsv *.txt *.xlsx *.xlsm *.xls *.zip"), ("All files", "*.*")])
        if path:
            self._open_path(path)

    def _open_path(self, path):
        self._trace(f"Opening file {path}")
        member = None
        try:
            if Path(path).suffix.lower() == ".zip":
                tables, everything = list_zip_tables(path)
                self._trace("Zip contents: " + ", ".join(f"{n} ({s} bytes)" for n, s in everything))
                if not tables:
                    raise EarthChemError("The zip contains no CSV / TSV / Excel tables "
                                         f"(files: {[n for n, _ in everything][:10]}).")
                member = tables[0][0] if len(tables) == 1 else self._choose_member(tables)
                if member is None:
                    return
                df = read_zip_member(path, member)
            else:
                df = read_table_file(path)
            self._trace(f"Read {df.shape[0]} rows x {df.shape[1]} columns; columns: {list(df.columns)[:15]}")
        except Exception as e:
            self._trace(traceback.format_exc())
            self._fail("Could not read file", e)
            return
        if df.empty:
            self._fail("Could not read file", "The file contains no rows.")
            return
        df, missing = filter_columns(df, self.elements_text.get(1.0, tk.END))
        db = self.file_db_name.get().strip()
        provenance = f"File {Path(path).name}" + (f" / {member}" if member else "") + (f" ({db})" if db else "")
        self._show_result({"wide": df, "long": None}, provenance, len(df), missing, None)

    def _choose_member(self, tables):
        """Let the user pick one of several tables inside a zip."""
        dlg = tk.Toplevel(self.window)
        dlg.title("Which file inside the zip?")
        dlg.transient(self.window)
        dlg.grab_set()
        lb = tk.Listbox(dlg, width=70, height=min(12, len(tables)), exportselection=False)
        for name, size in tables:
            lb.insert(tk.END, f"{name}   ({size} bytes)")
        lb.selection_set(0)
        lb.pack(padx=10, pady=10)
        chosen = {"name": None}

        def ok():
            sel = lb.curselection()
            if sel:
                chosen["name"] = tables[sel[0]][0]
            dlg.destroy()
        tk.Button(dlg, text="Open", command=ok).pack(pady=(0, 10))
        self.window.wait_window(dlg)
        return chosen["name"]

    # ----------------------------------------------------------- display
    def _show_result(self, tables, provenance, total_available, missing_columns, notes):
        self._set_busy(False)
        self.tables = tables
        self.notes = notes
        self.provenance = provenance
        self.layout_box.config(state="readonly" if tables.get("long") is not None else tk.DISABLED)
        self.layout_var.set("wide")
        self.df = tables["wide"]
        self._refresh_tree()
        df = self.df
        info = [f"Provenance: {provenance}",
                f"Rows loaded: {len(df)}" + (f" (of {total_available} matches)" if total_available != len(df) else ""),
                f"Columns: {len(df.columns)}",
                f"Loaded at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
                "",
                "Values are shown exactly as received. Cite the original publications (the Reference,",
                "Title and DOI columns, when present) and follow the terms of use of the source database.",
                ""]
        if notes:
            info += describe_notes(notes) + [""]
        info += ["Columns:", ", ".join(map(str, df.columns))]
        if missing_columns:
            info += ["", "Requested numeric columns not found: " + ", ".join(missing_columns)]
        self.info_text.delete(1.0, tk.END)
        self.info_text.insert(1.0, "\n".join(info))
        self._log(f"Loaded {len(df)} rows from {provenance}")
        if notes and notes["mixed_units"]:
            self._log("WARNING: mixed units in " + ", ".join(notes["mixed_units"]))
        if missing_columns:
            self._log("Not found: " + ", ".join(missing_columns))
        self.notebook.select(self.tab_data)
        self._set_status(f"Loaded {len(df)} rows", "green")

    def _apply_layout(self):
        table = self.tables.get(self.layout_var.get())
        if table is None:
            return
        self.df = table
        self._refresh_tree()
        self._set_status(f"Showing the {self.layout_var.get()} table: {len(table)} rows", "green")

    def _fill_tree(self, tree, df, limit=500):
        for item in tree.get_children():
            tree.delete(item)
        if df is None or df.empty:
            return
        columns = [str(c) for c in df.columns]
        tree["columns"] = columns
        for col, orig in zip(columns, df.columns):
            tree.heading(col, text=col)
            numeric = pd.api.types.is_numeric_dtype(df[orig])
            tree.column(col, width=90 if numeric else 140, anchor=tk.E if numeric else tk.W)
        for _, row in df.head(limit).iterrows():
            tree.insert("", tk.END, values=["" if (not isinstance(v, str) and pd.isna(v)) else str(v)
                                            for v in row])
        fitter = getattr(tree, "_fitter", None)
        if fitter:
            fitter.fit()

    def _refresh_tree(self, limit=500):
        self._fill_tree(self.tree, self.df, limit)

    def _save_table(self):
        if self.df.empty:
            messagebox.showwarning("No Data", "Search or open a file first.", parent=self.window)
            return
        path = filedialog.asksaveasfilename(
            parent=self.window, defaultextension=".csv", initialfile="geochem_data.csv",
            filetypes=[("CSV", "*.csv"), ("All files", "*.*")])
        if path:
            self.df.to_csv(path, index=False)
            self._set_status(f"Saved {len(self.df)} rows to {path}", "green")

    # ------------------------------------------------------------ import
    def _import_to_main(self):
        if self.df.empty:
            messagebox.showwarning("No Data", "Search or open a file first.", parent=self.window)
            return
        if not hasattr(self.app, "import_data_from_plugin"):
            messagebox.showerror("Error", "The main application does not support plugin data import.",
                                 parent=self.window)
            return
        try:
            notes = getattr(self, "notes", None) or {}
            units = notes.get("single_units", {}) if self.layout_var.get() == "wide" else {}
            rows = rows_for_import(self.df, self.provenance, datetime.now().strftime("%Y-%m-%d %H:%M:%S"), units)
            self._trace(f"Importing {len(rows)} rows; first row: {rows[0] if rows else None}")
            before = len(getattr(self.app, "samples", []) or [])
            self.app.import_data_from_plugin(rows)
            after = len(getattr(self.app, "samples", []) or [])
            self._trace(f"Main table rows: {before} -> {after}")
        except Exception as e:
            self._trace(traceback.format_exc())
            self._fail("Import failed", e)
            return
        self._set_status(f"Imported {len(rows)} rows", "green")
        self._log(f"Imported {len(rows)} rows to the main table")
        extra = ""
        rep = getattr(self.app, "_last_unit_report", None)
        if rep:
            try:
                from unit_standardizer import format_report
                lines = format_report(rep)
                for line in lines:
                    self._log(line)
                if lines:
                    extra = "\n\nUnits (see the log for details):\n" + "\n".join(l[:160] for l in lines[:5])
            except Exception:
                pass
        self.window.lift()
        messagebox.showinfo("Imported", f"{len(rows)} rows imported to the main table." + extra,
                            parent=self.window)


def setup_plugin(main_app):
    """Plugin setup function"""
    return GeochemAdvancedPlugin(main_app)
