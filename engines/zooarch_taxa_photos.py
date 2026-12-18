"""
Photos for taxa in the zooarchaeology suite - fetched on demand from iNaturalist, kept on disk, shown offline afterwards.

Source: the public iNaturalist API (https://api.inaturalist.org/v1). For a taxon it takes the first photo in
iNaturalist's own photo list for that taxon that carries an OPEN licence (CC0, CC BY, CC BY-SA, CC BY-NC,
CC BY-NC-SA - never "all rights reserved" and never no-derivatives); only when none of those is open does it look at
the best-voted research-grade observation photo with an open licence (that answer is large, a few MB). Photos are
fetched in medium size. The photographer's credit and the licence are stored next to every photo and must be shown
with it. Photos are never part of the program or the repository: they live in the user's cache folder
(config/taxa/photos).

Manners the API asks for (https://www.inaturalist.org/pages/api+recommended+practices): about 1 request per second,
about 10,000 requests a day, a User-Agent that names the application. This module waits at least MIN_GAP seconds
between requests, and remembers "no photo found" for NEGATIVE_DAYS so that nothing is asked twice.

Photos show living animals (or, for some, museum specimens); they help to recognise a taxon, not to replace a bone
reference. Extinct taxa mostly have none.

Standard library only.
"""
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime

API_BASE = "https://api.inaturalist.org/v1"
USER_AGENT = "Scientific-Toolkit-zooarchaeology-suite/1.0 (+https://github.com/Sefy76-Curiosity/Scientific-Toolkit)"
OPEN_LICENCES = ("cc0", "cc-by", "cc-by-sa", "cc-by-nc", "cc-by-nc-sa")
LICENCE_NAMES = {"cc0": "CC0", "cc-by": "CC BY", "cc-by-sa": "CC BY-SA", "cc-by-nc": "CC BY-NC",
                 "cc-by-nc-sa": "CC BY-NC-SA"}
MIN_GAP = 1.1                  # seconds between requests
NEGATIVE_DAYS = 30             # "no photo found" is not asked again for this long
TIMEOUT = 30
MAX_BYTES = 3_000_000          # a medium photo is ~50-150 KB; anything larger is not what we asked for
MAX_JSON = 12_000_000          # an observations answer can be several MB; a taxon answer is ~50 KB

_gap_lock = threading.Lock()
_last_request = [0.0]


class Offline(Exception):
    """The network could not be reached (nothing is cached about this, so it is tried again later)."""


class PhotoError(Exception):
    """The service answered, but not with something usable (nothing is cached about this either)."""


def _slug(text):
    return re.sub(r"[^A-Za-z0-9._-]+", "_", str(text)).strip("_")[:80] or "taxon"


def _wait_turn():
    with _gap_lock:
        wait = MIN_GAP - (time.time() - _last_request[0])
        if wait > 0:
            time.sleep(wait)
        _last_request[0] = time.time()


def _open(url, as_json=True, limit=None):
    _wait_turn()
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    limit = limit or (MAX_JSON if as_json else MAX_BYTES)
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            body = resp.read(limit + 1)
    except urllib.error.HTTPError as exc:
        if exc.code == 429:
            raise Offline("iNaturalist asks to slow down (HTTP 429) - try again in a few minutes")
        raise Offline(f"iNaturalist answered HTTP {exc.code}")
    except Exception as exc:                                  # no network, DNS, timeout ...
        raise Offline(str(exc))
    if len(body) > limit:
        raise PhotoError("the answer is larger than expected")
    try:
        return json.loads(body.decode("utf-8")) if as_json else body
    except ValueError:
        raise PhotoError("the answer is not readable")


def _binomial_aliases(aliases):
    return [a for a in aliases or [] if re.fullmatch(r"[A-Z][a-z]+ [a-z]+", a or "")]


class PhotoCache:
    """Folder of photos: <key>.jpg plus <key>.json (credit, licence, links) - or <key>.json alone when none exists."""

    def __init__(self, folder):
        self.folder = str(folder)

    # ---- what is on disk -----------------------------------------------------------------------------------
    def _base(self, key):
        return os.path.join(self.folder, _slug(key))

    def cached(self, key):
        """dict(status 'ok'|'none', file, credit, licence, ...) or None when nothing is known (or a 'none' is old)."""
        try:
            with open(self._base(key) + ".json", encoding="utf-8") as f:
                info = json.load(f)
        except (OSError, ValueError):
            return None
        if info.get("status") == "ok":
            path = self._base(key) + ".jpg"
            if not os.path.exists(path):
                return None
            info["file"] = path
            return info
        if info.get("status") == "none":
            try:
                age = (date.today() - datetime.strptime(info.get("checked", ""), "%Y-%m-%d").date()).days
            except ValueError:
                return None
            return info if age < NEGATIVE_DAYS else None
        return None

    def count(self):
        try:
            return sum(1 for n in os.listdir(self.folder) if n.endswith(".jpg"))
        except OSError:
            return 0

    def size_bytes(self):
        try:
            return sum(os.path.getsize(os.path.join(self.folder, n)) for n in os.listdir(self.folder))
        except OSError:
            return 0

    def clear(self):
        n = 0
        try:
            for name in os.listdir(self.folder):
                if name.endswith((".jpg", ".json", ".part")):
                    os.remove(os.path.join(self.folder, name))
                    n += 1
        except OSError:
            pass
        return n

    # ---- asking iNaturalist -----------------------------------------------------------------------------------
    def _find_taxon_id(self, name, inat_rank):
        params = {"q": name, "per_page": 30}
        if inat_rank:
            params["rank"] = inat_rank
        data = _open(API_BASE + "/taxa?" + urllib.parse.urlencode(params))
        for r in data.get("results", []):
            if (r.get("name") or "").lower() == name.lower():          # exact scientific name only - no guessing
                return r["id"], r.get("name")
        return None, None

    def _best_photo(self, taxon_id):
        """-> (link to the page the photo comes from, photo dict) or (None, None).
        First the taxon's own photo list (small answer, ordered by iNaturalist), then - only if none of those is openly
        licensed - the best-voted research-grade observation (a large answer, a few MB)."""
        data = _open(f"{API_BASE}/taxa/{int(taxon_id)}")
        for res in data.get("results", []):
            for tp in res.get("taxon_photos") or []:
                ph = tp.get("photo") or {}
                if ph.get("license_code") in OPEN_LICENCES and ph.get("url"):
                    return f"https://www.inaturalist.org/taxa/{int(taxon_id)}", ph
        params = {"taxon_id": taxon_id, "photo_license": ",".join(OPEN_LICENCES), "quality_grade": "research",
                  "photos": "true", "order_by": "votes", "per_page": 1}
        data = _open(API_BASE + "/observations?" + urllib.parse.urlencode(params))
        for obs in data.get("results", []):
            for ph in obs.get("photos") or []:
                if ph.get("license_code") in OPEN_LICENCES and ph.get("url"):
                    return obs.get("uri") or f"https://www.inaturalist.org/observations/{obs.get('id')}", ph
        return None, None

    def fetch(self, key, name, rank="SPECIES", aliases=None, force=False):
        """Make sure a photo for this taxon is on disk. Returns the cached() dict ('ok' or 'none').
        Raises Offline when the network is not reachable (nothing is stored then)."""
        if not force:
            have = self.cached(key)
            if have:
                return have
        os.makedirs(self.folder, exist_ok=True)
        inat_rank = {"SPECIES": "species", "SUBSPECIES": "subspecies", "GENUS": "genus", "FAMILY": "family",
                     "ORDER": "order", "SUBFAMILY": "subfamily", "CLASS": "class"}.get((rank or "SPECIES").upper())
        names = [name] + [a for a in _binomial_aliases(aliases) if a.lower() != name.lower()]
        link = ph = tid = tname = None
        for n in names:
            tid, tname = self._find_taxon_id(n, inat_rank)
            if tid:
                link, ph = self._best_photo(tid)
                if ph:
                    break
        base = self._base(key)
        if not ph:
            info = {"status": "none", "checked": date.today().isoformat(), "name": name,
                    "reason": "taxon not found in iNaturalist under this name" if not tid else
                              "no research-grade photo with an open licence"}
            self._write_json(base + ".json", info)
            return self.cached(key) or info
        url = ph["url"].replace("/square.", "/medium.").replace("/small.", "/medium.")
        body = _open(url, as_json=False)
        if not (body[:3] == b"\xff\xd8\xff" or body[:8] == b"\x89PNG\r\n\x1a\n"):
            raise Offline("the downloaded file is not a photo")
        part = base + ".part"
        with open(part, "wb") as f:
            f.write(body)
        os.replace(part, base + ".jpg")                                   # (PNG bytes keep the name; Pillow reads both)
        licence = ph.get("license_code")
        info = {"status": "ok", "name": name, "rank": (rank or "SPECIES").upper(), "inat_taxon": tname, "inat_taxon_id": tid,
                "licence": licence, "licence_name": LICENCE_NAMES.get(licence, licence),
                "credit": ph.get("attribution") or "", "photo_url": url,
                "page": link,
                "source": "iNaturalist", "fetched": date.today().isoformat()}
        self._write_json(base + ".json", info)
        return self.cached(key)

    @staticmethod
    def _write_json(path, info):
        tmp = path + ".part"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(info, f, ensure_ascii=False, indent=1)
        os.replace(tmp, path)


def credit_line(info):
    """Text to show under a photo."""
    if not info or info.get("status") != "ok":
        return ""
    line = f"{info.get('credit') or 'photographer unknown'} - {info.get('licence_name', '')} - via iNaturalist"
    if info.get("rank") not in (None, "SPECIES"):                  # a genus, family ... : the picture shows one member
        line = "Example photo - shows one species of this group. " + line
    return line
