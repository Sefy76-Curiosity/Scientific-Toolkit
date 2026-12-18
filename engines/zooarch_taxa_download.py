"""
Full taxon list (fish, amphibians, reptiles, birds, mammals; living and fossil) for the zooarchaeology suite - downloaded on demand, not bundled (it is several MB).

Source: the GBIF Backbone Taxonomy (https://doi.org/10.15468/39omei), a versioned, DOI-cited checklist that GBIF
publishes through a stable public API. Licence: CC BY 4.0 - keep the citation that is stored in the file.
Scope: every accepted species of the phylum Chordata in the backbone (fish, amphibians, reptiles, birds, mammals,
extinct ones included - Pleistocene fauna is in there), with its class / order / family / genus and up to three
English common names.

Standard library only (the toolkit must run without extra packages).

    python3 -I engines/zooarch_taxa_download.py out.json.gz [cache_dir]   # maintainer: build the file (about an hour)
or, inside the suite: Taxa... > Download full list.
"""
import gzip
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import date

API = "https://api.gbif.org/v1"
BACKBONE = "d7dddbf4-2cf0-4f39-9b2a-bb099caae36c"      # GBIF Backbone Taxonomy
CHORDATA = 44
PAGE = 1000
MAX_GROUP = 4000        # a group with more descendants than this is split into its children (deep paging is slow)
USER_AGENT = "scientific-toolkit-taxa/1.0 (zooarchaeology suite; open source)"
FORMAT = 1

# Where the app fetches the finished file (tried in order). The file is built with this script and stored somewhere
# permanent - a Zenodo record (DOI) or a GitHub release asset. Users can add mirrors in config/taxa/sources.json.
DOWNLOAD_URLS = [
    "https://github.com/Sefy76-Curiosity/Scientific-Toolkit/releases/download/taxa-data-1/taxa_chordata.json.gz",
]

COLUMNS = ["key", "name", "rank", "class", "order", "family", "genus", "extinct", "english"]

# GBIF's phylum Chordata also holds tunicates (sea squirts, salps, larvaceans) and lancelets. The backbone has no
# "Vertebrata" node, so they are removed by naming their groups. Anything not listed here stays in the file.
NON_VERTEBRATE_CLASSES = {"Ascidiacea", "Thaliacea", "Leptocardii", "Appendicularia", "Larvacea"}
NON_VERTEBRATE_ORDERS = {"Copelata", "Aplousobranchia", "Phlebobranchia", "Stolidobranchia", "Salpida", "Doliolida",
                         "Pyrosomida"}


def vertebrates_only(content):
    """Drop the tunicate and lancelet groups from a crawl result (a dict as returned by build())."""
    ci, oi = content["columns"].index("class"), content["columns"].index("order")
    keep = [r for r in content["rows"] if r[ci] not in NON_VERTEBRATE_CLASSES and r[oi] not in NON_VERTEBRATE_ORDERS]
    out = dict(content, rows=keep, count=len(keep))
    out["source"] = dict(content["source"], scope=(
        "accepted species of Chordata in the backbone, extinct included, without tunicates and lancelets; "
        "fossil entries are as GBIF holds them (they include conodonts and trace-fossil names); "
        "hybrid formulas such as 'Anas acuta x platyrhynchos' are not included"))
    return out


class Cancelled(Exception):
    pass


def _get(path, params=None, retries=5):
    url = API + path + ("?" + urllib.parse.urlencode(params) if params else "")
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=300) as resp:
                return json.load(resp)
        except Exception as exc:                          # network hiccup: wait and retry
            last = exc
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"GBIF request failed after {retries} tries: {last}")


def _english(rec):
    out = []
    for v in rec.get("vernacularNames") or []:
        if v.get("language") == "eng":
            name = (v.get("vernacularName") or "").strip()
            if name and name.lower() not in {o.lower() for o in out}:
                out.append(name)
        if len(out) == 3:
            break
    return out


def _row(rec):
    return [rec.get("key"), rec.get("canonicalName") or rec.get("scientificName"), rec.get("rank", "SPECIES"),
            rec.get("class") or "", rec.get("order") or "", rec.get("family") or "", rec.get("genus") or "",
            1 if rec.get("extinct") else 0, _english(rec)]


def _children(key):
    """Accepted and doubtful direct children of a taxon, every rank (synonyms excluded)."""
    out, offset = [], 0
    while True:
        page = _get(f"/species/{key}/children", {"limit": 1000, "offset": offset})
        # DOUBTFUL parents are kept: they hold accepted species (e.g. an uncertain genus with one valid species)
        out += [c for c in page.get("results", []) if c.get("taxonomicStatus") in ("ACCEPTED", "DOUBTFUL")]
        if page.get("endOfRecords", True):
            return out
        offset += 1000


def partitions():
    """Groups to page through, as (key, name, rank) plus the species that sit directly under a split group.
    Starts from the children of Chordata; any group with more than MAX_GROUP descendants is split into its own
    children (offsets stay small: deep paging on the API is slow and capped at 100,000)."""
    leaves, direct = [], []
    stack = [(c["key"], c.get("scientificName", ""), c.get("rank", ""), c.get("numDescendants") or 0)
             for c in _children(CHORDATA)]
    while stack:
        key, name, rank, nd = stack.pop()
        if rank == "SPECIES":
            continue
        if nd <= 0:
            continue
        if nd <= MAX_GROUP:
            leaves.append((key, name, rank))
            continue
        kids = _children(key)
        sub = [k for k in kids if k.get("rank") != "SPECIES" and (k.get("numDescendants") or 0) > 0]
        if not sub:                                   # nothing to split into: page it whole
            leaves.append((key, name, rank))
            continue
        direct += [k for k in kids if k.get("rank") == "SPECIES"]
        stack += [(k["key"], k.get("scientificName", ""), k.get("rank", ""), k.get("numDescendants") or 0) for k in sub]
    return leaves, direct


def _crawl_group(key, cache_dir=None):
    cache = os.path.join(cache_dir, f"{key}.json") if cache_dir else None
    if cache and os.path.exists(cache):
        with open(cache, encoding="utf-8") as f:
            return [tuple(r) for r in json.load(f)]
    rows, offset = [], 0
    while True:
        page = _get("/species/search", {"datasetKey": BACKBONE, "highertaxon_key": key, "rank": "SPECIES",
                                          "status": "ACCEPTED", "limit": PAGE, "offset": offset})
        for rec in page.get("results", []):
            if rec.get("canonicalName"):
                rows.append((rec.get("key"), _row(rec)))
        offset += PAGE
        if page.get("endOfRecords", True) or not page.get("results"):
            if cache:
                os.makedirs(cache_dir, exist_ok=True)
                with open(cache + ".part", "w", encoding="utf-8") as f:
                    json.dump(rows, f, ensure_ascii=False)
                os.replace(cache + ".part", cache)
            return rows


def build(progress=None, cancel=None, workers=6, cache_dir=None):
    """Crawl GBIF and return the file content as a dict. progress(done, total, text); cancel() -> True to stop.
    This is the maintainer's route (minutes, hundreds of MB over the wire); the app downloads the finished file."""
    from concurrent.futures import ThreadPoolExecutor, as_completed

    def say(done, total, text):
        if progress:
            progress(done, total, text)

    meta = _get(f"/dataset/{BACKBONE}")
    say(0, 1, "Listing groups ...")
    parts, direct = partitions()
    rows, seen = [], set()
    for rec in direct:                                # species attached straight to a split group (no common names here)
        if rec.get("canonicalName") and rec.get("key") not in seen:
            seen.add(rec["key"])
            rows.append(_row(rec))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(_crawl_group, key, cache_dir): name for key, name, _ in parts}
        for n, fut in enumerate(as_completed(futures), 1):
            if cancel and cancel():
                for f in futures:
                    f.cancel()
                raise Cancelled()
            for key, row in fut.result():
                if key not in seen:
                    seen.add(key)
                    rows.append(row)
            say(n, len(parts), f"{futures[fut]}: {len(rows):,} species so far")
    rows.sort(key=lambda r: r[1].lower())
    return vertebrates_only({
        "format": FORMAT,
        "columns": COLUMNS,
        "source": {
            "name": meta.get("title", "GBIF Backbone Taxonomy"),
            "doi": "https://doi.org/" + str(meta.get("doi", "10.15468/39omei")),
            "licence": "CC BY 4.0 (" + str(meta.get("license", "")) + ")",
            "published": str(meta.get("pubDate", ""))[:10],
            "citation": (meta.get("citation") or {}).get("text", ""),
            "scope": "accepted species of Chordata in the backbone (extinct included)",
            "retrieved": date.today().isoformat(),
            "api": API,
        },
        "count": len(rows),
        "rows": rows,
    })


def save(content, path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".part"
    with gzip.open(tmp, "wt", encoding="utf-8") as f:
        json.dump(content, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, path)


def load(path):
    with gzip.open(path, "rt", encoding="utf-8") as f:
        data = json.load(f)
    if data.get("format") != FORMAT:
        raise ValueError("unknown taxon file format")
    return data


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "taxa_chordata.json.gz"
    last = [0.0]

    def show(done, total, text):
        if time.time() - last[0] > 2:
            last[0] = time.time()
            print(f"[{done}/{total}] {text}", flush=True)
    data = build(progress=show, cache_dir=sys.argv[2] if len(sys.argv) > 2 else None)
    save(data, target)
    print(f"{data['count']:,} species -> {target} ({os.path.getsize(target) / 1e6:.1f} MB)")
