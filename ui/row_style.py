"""
Shared helpers for colouring table rows by classification result.

Why this exists
---------------
In "Run All Schemes" mode every row has 70 results. Status texts such as
"INSUFFICIENT OXIDE DATA" or "NO ERROR DATA" are not classifications, but
they were counted as matches, so every row had "more than one match" and was
painted the same MULTI_MATCH brown.

Rules used now (one place, used by the centre table, the right-hand list and
the All-Schemes dialog):

* A *specific match* is a result whose label is not a status/placeholder text.
* A row is coloured by its best specific match (highest confidence, first wins).
  That is the same class the right-hand list shows, so the colours agree.
* If there is no specific match but a scheme asked for "REVIEW REQUIRED",
  the row gets the review colour.  Otherwise it is neutral grey.
* Colours come from config/scatter_colors.json when the class is listed there;
  any other class gets a stable colour derived from its name (same name ->
  same colour in every session).
"""
import colorsys
import hashlib

_NEUTRAL = ("UNCLASSIFIED", "INVALID_SAMPLE", "SCHEME_NOT_FOUND", "")
_STATUS_PREFIXES = (
    "INSUFFICIENT", "NO ", "NOT ", "UNCLASSIFIED", "UNKNOWN", "INVALID",
    "SCHEME_NOT_FOUND", "ERROR", "N/A", "NA ", "NONE", "MISSING",
)
REVIEW_LABEL = "REVIEW REQUIRED"

TAG_NONE = "ALL_NONE"

NONE_COLORS = ("#3b3b3b", "#d0d0d0")      # background, foreground


def is_specific_match(label):
    """True when `label` is a real classification, not a status text."""
    if label is None:
        return False
    text = str(label).strip().upper()
    if text in _NEUTRAL or text == REVIEW_LABEL:
        return False
    return not text.startswith(_STATUS_PREFIXES)


def _conf(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def summarize_results(results):
    """
    results: iterable of (scheme_name, classification, confidence).
    Returns (best_label, best_conf, n_specific_matches); best_label is None
    when nothing matched.
    """
    best, best_conf, n = None, -1.0, 0
    review = False
    for item in results or ():
        if not item or len(item) < 2:
            continue
        label = item[1]
        conf = _conf(item[2]) if len(item) > 2 else 0.0
        if is_specific_match(label):
            n += 1
            if conf > best_conf:
                best, best_conf = label, conf
        elif str(label).strip().upper() == REVIEW_LABEL:
            review = True
    if best is None and review:
        return REVIEW_LABEL, 0.0, 0
    return best, max(best_conf, 0.0), n


def _generated_colors(label):
    """Dark-theme friendly background + readable text, stable per name."""
    h = int(hashlib.md5(str(label).upper().encode("utf-8")).hexdigest()[:8], 16)
    deg = h % 310                      # skip 10-60 deg: orange/brown reads as "warning"
    if deg >= 10:
        deg += 50
    hue = deg / 360.0
    # Vary lightness a little so neighbours with close hues stay apart.
    light = 0.26 + ((h >> 9) % 3) * 0.04
    r, g, b = colorsys.hls_to_rgb(hue, light, 0.55)
    bg = "#%02x%02x%02x" % (int(r * 255), int(g * 255), int(b * 255))
    return bg, "#ffffff"


def colors_for(color_manager, label):
    """(background, foreground) for a classification label."""
    if label in (None, "", TAG_NONE) or str(label).upper() in _NEUTRAL:
        return NONE_COLORS
    try:
        known = color_manager.colors.get("classification_colors", {})
        entry = known.get(label) or known.get(str(label).upper())
    except Exception:
        entry = None
    if entry:
        return (entry.get("background", NONE_COLORS[0]),
                entry.get("foreground", "#ffffff"))
    return _generated_colors(label)


def ensure_tag(tree, color_manager, label, _cache={}):
    """Make sure `tree` has a tag called `label` with the right colours."""
    key = (id(tree), label)
    if _cache.get(key):
        return
    bg, fg = colors_for(color_manager, label)
    try:
        tree.tag_configure(label, background=bg, foreground=fg)
        _cache[key] = True
    except Exception:
        pass

