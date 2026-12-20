"""One sort order for names shown to the user (classification schemes, protocols, ...).

Case-insensitive, "natural" (Part 2 before Part 10), ignores leading punctuation or symbols. The icon is never
part of the name, so lists are ordered by what the user reads, not by an emoji's code point.
"""
import re

_SPLIT = re.compile(r"(\d+)")
_LEADING = re.compile(r"^[\W_]+", re.UNICODE)


def name_sort_key(name):
    text = _LEADING.sub("", str(name or "").strip()).casefold()
    parts = _SPLIT.split(text)           # always [text, digits, text, digits, ...], so positions compare alike
    return [int(p) if i % 2 else p for i, p in enumerate(parts)]
