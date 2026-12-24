"""Re-draw a text box (╔═╗ ║ ║ ╚═╝) so its right edge is straight whatever the lines inside it hold.

The consoles' welcome banners were padded by hand, and emoji (which are wider than a letter and whose width differs
between fonts) pushed the right border out of line. This removes emoji inside the box and pads every line by its real
character count; the box grows if a line (a version string, a long path) is longer than the box.
"""
import unicodedata

_MIN_INNER = 58


def _is_pictograph(ch):
    o = ord(ch)
    if o in (0xFE0F, 0xFE0E, 0x200D, 0x20E3):
        return True
    if o >= 0x1F000:
        return True
    if 0x2600 <= o <= 0x27BF or 0x2B00 <= o <= 0x2BFF:
        return unicodedata.east_asian_width(ch) in ("W", "F") or unicodedata.category(ch) == "So"
    return unicodedata.east_asian_width(ch) in ("W", "F")


def _clean(s):
    out, skip_space = [], False
    for ch in s:
        if _is_pictograph(ch):
            skip_space = True            # the space that followed the emoji goes with it
            continue
        if skip_space and ch == " ":
            skip_space = False
            continue
        skip_space = False
        out.append(ch)
    out = "".join(out)
    return out.rstrip() if out.strip() else ""


def is_box(text):
    lines = [l for l in str(text).splitlines() if l.strip()]
    return bool(lines) and lines[0].lstrip().startswith("╔") and lines[-1].rstrip().endswith("╝")


def fix_box(text):
    """Return `text` with its box redrawn; text that is not a box is returned unchanged."""
    if not is_box(text):
        return text
    raw = str(text).split("\n")
    rows = []
    for line in raw:
        st = line.strip()
        if st.startswith("║"):
            inner = st[1:]
            if inner.endswith("║"):
                inner = inner[:-1]
            rows.append(("text", _clean(inner)))
        elif st.startswith("╔"):
            rows.append(("top", ""))
        elif st.startswith("╠"):
            rows.append(("mid", ""))
        elif st.startswith("╚"):
            rows.append(("bottom", ""))
        else:
            rows.append(("other", line))
    inner_w = max([_MIN_INNER] + [len(t) + 1 for k, t in rows if k == "text"])
    bar = "═" * inner_w
    out = []
    for k, t in rows:
        if k == "text":
            out.append("║" + t.ljust(inner_w) + "║")
        elif k == "top":
            out.append("╔" + bar + "╗")
        elif k == "mid":
            out.append("╠" + bar + "╣")
        elif k == "bottom":
            out.append("╚" + bar + "╝")
        else:
            out.append(t)
    return "\n".join(out)
