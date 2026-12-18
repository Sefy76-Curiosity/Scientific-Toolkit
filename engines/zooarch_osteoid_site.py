"""
OsteoID bone photos - viewed from the OsteoID website, never stored.

OsteoID (https://boneidentification.com) shows one photograph for each
species/bone page.  The site has no API and names no licence for its images;
its FAQ allows educational use with credit and forbids use "in any way that
would result in commercial gain".  So this module:

  * does NOT bundle, copy, cache on disk or redistribute any OsteoID image;
  * downloads one image only when the user asks to look at it, keeps the bytes
    in memory for that window, and shows it with its credit and a link back;
  * sends at most one request per second, identifies itself, and only reads
    public pages that the site's robots.txt allows;
  * can always fall back to opening the page in the user's own web browser.

If the OsteoID team asks for any of this to change, change it here.
"""
import re
import threading
import time
import urllib.error
import urllib.request

SITE = "https://boneidentification.com"
USER_AGENT = ("Scientific-Toolkit-zooarchaeology-suite/1.0 "
              "(+https://github.com/Sefy76-Curiosity/Scientific-Toolkit)")
MIN_GAP = 1.0                 # seconds between two requests
TIMEOUT = 25
MAX_PAGE = 600_000            # bytes of HTML we are willing to read
MAX_IMAGE = 4_000_000         # bytes of JPEG/PNG we are willing to show

# ---- citations (checked against the Dryad record and the journal page) -----------
CITE_DATA = ("Garvin, H., Dunn, R., Sholts, S. (2021). Postcranial osteometric data from "
             "human and 27 North American faunal species [Dataset]. Dryad. "
             "https://doi.org/10.5061/dryad.73n5tb2z0")
CITE_PAPER = ("Garvin, H.M., Dunn, R., Sholts, S.B., Litten, M.S., Mohamed, M., Kuttickat, N., "
              "Skantz, N. (2022). Forensic Tools for Species Identification of Skeletal "
              "Remains: Metrics, Statistics, and OsteoID. Biology 11(1), 25. "
              "https://doi.org/10.3390/biology11010025")
CITE_SITE = "OsteoID Bone Identification, https://boneidentification.com"
CITE_ALL = f"{CITE_DATA}\n{CITE_PAPER}\n{CITE_SITE}"
CITE_SHORT = ("Measurements: OsteoID (Garvin, Dunn & Sholts 2021, doi:10.5061/dryad.73n5tb2z0; "
              "Garvin et al. 2022, doi:10.3390/biology11010025). Photos: boneidentification.com")
PHOTO_NOTICE = ("Photograph from OsteoID Bone Identification (boneidentification.com), shown "
                "directly from the OsteoID website for study. It is not stored by this program, "
                "and the images may not be used for commercial gain (OsteoID FAQ).")

# ---- which species/bone pages exist on the site (from its public sitemap) -----------
# species page-name -> bones that have a page.  Names are the site's own URL parts.
PAGES = {
    "black-bear": "femur fibula humerus oscoxae radius sacrum scapula tibia ulna",
    "brown-bear": "femur fibula humerus oscoxae radius sacrum scapula tibia ulna",
    "canadian-goose": "femur humerus metacarpal metatarsal oscoxae radius sacrum scapula tibia ulna",
    "cat": "femur fibula humerus oscoxae radio-ulna radius sacrum scapula tibia ulna",
    "chicken": "femur humerus metacarpal metatarsal oscoxae radio-ulna radius sacrum scapula tibia ulna",
    "common-box-turtle": "femur fibula humerus oscoxae radius scapula tibia ulna",
    "common-snapping-turtle": "femur fibula humerus oscoxae radius scapula tibia ulna",
    "cow": "femur humerus metacarpal metatarsal oscoxae radio-ulna radius sacrum scapula tibia",
    "coyote": "femur fibula humerus oscoxae radio-ulna radius sacrum scapula tibia ulna",
    "dog": "femur fibula humerus oscoxae radius sacrum scapula tibia ulna",
    "eastern-cotton-tail": "femur humerus oscoxae radio-ulna radius sacrum scapula tibia ulna",
    "elk": "femur humerus metacarpal metatarsal oscoxae radio-ulna radius sacrum scapula tibia ulna",
    "goat": "femur humerus metacarpal metatarsal oscoxae radio-ulna radius sacrum scapula tibia ulna",
    "golden-eagle": "femur humerus metacarpal metatarsal oscoxae radio-ulna radius sacrum scapula tibia ulna",
    "gray-fox": "femur fibula humerus oscoxae radio-ulna radius sacrum scapula tibia ulna",
    "horse": "femur humerus metacarpal metatarsal oscoxae radio-ulna radius sacrum scapula tibia",
    "human": "femur fibula humerus oscoxae radius sacrum scapula tibia ulna",
    "mallard-duck": "femur humerus metacarpal metatarsal oscoxae radio-ulna radius sacrum scapula tibia ulna",
    "moose": "femur metacarpal metatarsal oscoxae radio-ulna radius sacrum scapula tibia ulna",
    "mule-deer": "femur humerus metacarpal metatarsal oscoxae radio-ulna radius sacrum scapula tibia ulna",
    "opossum": "femur fibula humerus oscoxae radio-ulna radius sacrum scapula tibia ulna",
    "pig": "femur fibula humerus oscoxae radio-ulna radius sacrum scapula tibia ulna",
    "raccoon": "femur fibula humerus oscoxae radius sacrum scapula tibia ulna",
    "red-fox": "femur fibula humerus oscoxae radio-ulna radius sacrum scapula tibia ulna",
    "sheep": "femur humerus metacarpal metatarsal oscoxae radio-ulna radius sacrum scapula tibia ulna",
    "turkey": "femur humerus metacarpal metatarsal oscoxae radius sacrum scapula tibia ulna",
    "white-tailed-deer": "femur humerus metacarpal metatarsal oscoxae radio-ulna radius sacrum scapula tibia ulna",
    "wolf": "femur fibula humerus oscoxae radio-ulna radius sacrum scapula tibia ulna",
}

# the suite's bone codes -> the site's bone names
BONE_CODES = {"hum": "humerus", "fem": "femur", "tib": "tibia", "rad": "radius", "uln": "ulna",
              "scap": "scapula", "oscox": "oscoxae", "fib": "fibula",
              "metac": "metacarpal", "metat": "metatarsal"}

# names in the bundled OsteoID data that the site spells differently
NAME_ALIASES = {"america black bear": "black-bear", "canada goose": "canadian-goose",
                "domestic cat": "cat", "domestic dog": "dog", "grey fox": "gray-fox",
                "eastern cottontail rabbit": "eastern-cotton-tail"}


def species_page(common_name):
    """The site's name for a common name from the data, or None if it has no page."""
    if not common_name:
        return None
    key = re.sub(r"\s+", " ", str(common_name).strip().lower())
    slug = NAME_ALIASES.get(key) or re.sub(r"[^a-z0-9]+", "-", key).strip("-")
    return slug if slug in PAGES else None


def bone_name(bone_selection):
    """'Hum(1234)' / 'Hum' / 'humerus' -> 'humerus' (the site's name), or None."""
    if not bone_selection:
        return None
    b = str(bone_selection).split("(")[0].strip().lower()
    b = BONE_CODES.get(b, b)
    known = {x for v in PAGES.values() for x in v.split()}
    return b if b in known else None


def page_url(common_name, bone_selection):
    """Address of the single species+bone page, or None when the site has none."""
    sp, bone = species_page(common_name), bone_name(bone_selection)
    if sp and bone and bone in PAGES[sp].split():
        return f"{SITE}/bones/{sp}-{bone}/"
    return None


def fallback_url(bone_selection=None):
    """What to open when there is no species+bone page: the bone-type list, else the site."""
    bone = bone_name(bone_selection)
    return f"{SITE}/bones/?_bone_type={bone}" if bone else f"{SITE}/bones/"


class SiteError(Exception):
    """The page or image could not be read (offline, moved, unexpected content)."""


_lock = threading.Lock()
_last = [0.0]
_memory = {}                  # url -> (bytes, image address): lives only until the program closes


def _get(url, limit):
    with _lock:                                   # one request per second, in this program
        wait = MIN_GAP - (time.time() - _last[0])
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.time()
    if not url.startswith(SITE + "/"):
        raise SiteError("address outside the OsteoID site")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            data = r.read(limit + 1)
    except urllib.error.HTTPError as e:
        raise SiteError("the site answered %s" % e.code)
    except Exception as e:
        raise SiteError("could not reach boneidentification.com (%s)" % type(e).__name__)
    if len(data) > limit:
        raise SiteError("the answer was larger than expected")
    return data


def image_address(html):
    """The page's photograph (the large picture block), or None."""
    for tag in re.findall(r"<img\b[^>]*>", html):
        if "fl-photo-img" in tag:
            m = re.search(r'\bsrc="(%s/wp-content/uploads/[^"]+\.(?:jpe?g|png))"' % re.escape(SITE), tag)
            if m:
                return m.group(1)
    return None


def fetch_photo(common_name, bone_selection):
    """(image bytes, page address, image address) for one bone; the bytes are not written anywhere.

    Raises SiteError when there is no page or it cannot be read."""
    url = page_url(common_name, bone_selection)
    if not url:
        raise SiteError("OsteoID has no page for this species and bone")
    if url in _memory:
        data, img = _memory[url]
        return data, url, img
    html = _get(url, MAX_PAGE).decode("utf-8", "replace")
    img = image_address(html)
    if not img:
        raise SiteError("the page has no photograph")
    data = _get(img, MAX_IMAGE)
    if not (data[:3] == b"\xff\xd8\xff" or data[:8] == b"\x89PNG\r\n\x1a\n"):
        raise SiteError("the file is not a picture")
    if len(_memory) >= 12:                         # keep only a few in memory
        _memory.pop(next(iter(_memory)))
    _memory[url] = (data, img)
    return data, url, img
