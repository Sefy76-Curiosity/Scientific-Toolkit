"""
Text direction support (Hebrew, Arabic, Persian, Urdu ... and mixes with Latin text/numbers).

Why this exists
---------------
Tk (as shipped with Python) draws a string exactly in the order it is stored, left to right. Right-to-left
languages are stored in *logical* order (the order you read and type them), so Tk shows them letter-reversed.
Browsers and word processors reorder them for display ("bidi algorithm", Unicode UAX #9); Tk does not.

Rules this module follows
-------------------------
* Data is NEVER changed. Only what is drawn is reordered. Sorting, searching, filtering, saving, exporting and
  copying all keep using the original logical text.
* Text with no right-to-left character is returned untouched, so left-to-right data cannot be affected.
* Arabic-script letters are also joined into their connected forms (Tk does not do contextual shaping).

Use `visual(text)` for anything that is only DISPLAYED. Never write its result back into the data.
"""

import unicodedata

try:
    import arabic_reshaper as _reshaper
except Exception:                       # pragma: no cover
    _reshaper = None

_RTL_CLASSES = ("R", "AL")
_STRONG = ("L", "R", "AL")
_MIRROR = {"(": ")", ")": "(", "[": "]", "]": "[", "{": "}", "}": "{", "<": ">", ">": "<", "«": "»", "»": "«"}

#: "auto" (default), "on" (always reorder text that has RTL letters) or "off" (never touch anything).
#: Set the environment variable SCITK_BIDI=off if a Tk build already reorders text by itself
#: (then reordering here would flip it back).
import os
MODE = os.environ.get("SCITK_BIDI", "auto").strip().lower()


def has_rtl(text):
    """True if `text` contains at least one right-to-left letter."""
    for ch in str(text):
        if ord(ch) > 0x58F and unicodedata.bidirectional(ch) in _RTL_CLASSES:
            return True
    return False


def first_strong(text):
    """'rtl', 'ltr' or None: the direction of the first letter that has one (the Unicode rule for a paragraph)."""
    for ch in str(text):
        cls = unicodedata.bidirectional(ch)
        if cls == "L":
            return "ltr"
        if cls in _RTL_CLASSES:
            return "rtl"
    return None


def is_rtl_dominant(values, threshold=0.5):
    """True when more than `threshold` of the non-empty values start with a right-to-left letter."""
    n = rtl = 0
    for v in values:
        d = first_strong(v)
        if d is None:
            continue
        n += 1
        rtl += d == "rtl"
    return n > 0 and rtl / n > threshold


# ----------------------------------------------------------------------------------------------------------
# The reordering engine: the core of the Unicode bidirectional algorithm (UAX #9) written for table cells and
# labels - RTL words, numbers/dates inside RTL text, brackets (mirrored), Latin words inside RTL text.
# Not implemented: explicit embeddings/isolates (invisible control characters, essentially never in data).
# Checked against the `python-bidi` package on randomised strings (see tests); that package is NOT needed to run,
# and it does not mirror brackets in right-to-left text, which tables need, so it is not used.
# ----------------------------------------------------------------------------------------------------------
def _reorder(text):
    chars = list(text)
    cls = [unicodedata.bidirectional(c) for c in chars]
    base_rtl = False
    for c in cls:
        if c == "L":
            break
        if c in _RTL_CLASSES:
            base_rtl = True
            break

    n = len(chars)
    last = None                         # W2: digits after an Arabic letter are Arabic-style numbers
    for i in range(n):
        if cls[i] in _STRONG:
            last = cls[i]
        elif cls[i] == "EN" and last == "AL":
            cls[i] = "AN"
    for i in range(1, n - 1):           # W4: one separator between two numbers (29/12/2019, 3.5, 1,000)
        if cls[i - 1] == cls[i + 1] and cls[i - 1] in ("EN", "AN"):
            if cls[i] == "CS" or (cls[i] == "ES" and cls[i - 1] == "EN"):
                cls[i] = cls[i - 1]
    i = 0
    while i < n:                        # W5: a run of currency/percent signs next to a European digit joins it
        if cls[i] == "ET":
            j = i
            while j < n and cls[j] == "ET":
                j += 1
            if (i > 0 and cls[i - 1] == "EN") or (j < n and cls[j] == "EN"):
                for k in range(i, j):
                    cls[k] = "EN"
            i = j
        else:
            i += 1

    # a number that follows left-to-right letters is left-to-right text (rule W7)
    last_strong = "R" if base_rtl else "L"
    for i in range(n):
        if cls[i] in _STRONG:
            last_strong = "R" if cls[i] in _RTL_CLASSES else "L"
        elif cls[i] == "EN" and last_strong == "L":
            cls[i] = "L"

    # neutrals take the direction of their neighbours when both agree, otherwise the paragraph direction
    def eff(c):
        if c == "L":
            return "L"
        if c in _RTL_CLASSES or c in ("EN", "AN"):
            return "R"
        return None
    res = [eff(c) for c in cls]
    i = 0
    while i < n:
        if res[i] is None:
            j = i
            while j < n and res[j] is None:
                j += 1
            left = res[i - 1] if i > 0 else ("R" if base_rtl else "L")
            right = res[j] if j < n else ("R" if base_rtl else "L")
            fill = left if left == right else ("R" if base_rtl else "L")
            for k in range(i, j):
                res[k] = fill
            i = j
        else:
            i += 1

    base = 1 if base_rtl else 0
    levels = []
    for k in range(n):
        if cls[k] in ("EN", "AN"):
            levels.append(base + 2 if base % 2 == 0 else base + 1)
        elif res[k] == "L":
            levels.append(base if base % 2 == 0 else base + 1)
        else:
            levels.append(base if base % 2 == 1 else base + 1)

    # reorder: reverse every run at each level from the highest down (rule L2)
    order = list(range(n))
    for lvl in range(max(levels, default=0), 0, -1):
        k = 0
        while k < n:
            if levels[order[k]] >= lvl:
                j = k
                while j < n and levels[order[j]] >= lvl:
                    j += 1
                order[k:j] = reversed(order[k:j])
                k = j
            else:
                k += 1
    out = []
    for idx in order:
        ch = chars[idx]
        if levels[idx] % 2 == 1:
            ch = _MIRROR.get(ch, ch)
        out.append(ch)
    return "".join(out)


def visual(text):
    """Return `text` in the order it must be drawn on screen. Display only - never store the result."""
    if text is None:
        return text
    s = text if isinstance(text, str) else str(text)
    if MODE == "off" or not s or not has_rtl(s):
        return s
    try:
        if _reshaper is not None:
            s = _reshaper.reshape(s)
        return _reorder(s)
    except Exception:
        return text if isinstance(text, str) else str(text)


def backend():
    """Which implementation is active (shown in the status/About info)."""
    if MODE == "off":
        return "off (SCITK_BIDI=off)"
    return "built-in bidi" + (" + arabic-reshaper" if _reshaper else " (no Arabic joining: pip install arabic-reshaper)")
