"""Does a typed column name look like one the table already has?  Pure functions, no Tk.

Three kinds of "looks like", all shown to the user as a question, never applied silently:
  * same letters and digits: "cut marks", "Cut_Marks", "cut-marks" -> "cut_marks"
  * the import profiles' own spellings: "wthr" <-> "Weathering", "rooting" <-> "root_etching"
  * a one- or two-letter slip in a longer name: "frcr" -> "frctr"
"""
import re
import difflib


def norm(name):
    """Letters and digits only, lower case."""
    return re.sub(r"[^0-9a-z\u00c0-\uffff]+", "", str(name).lower())


def _alias_pairs():
    """[(spelling, canonical)] from every import profile's alias table."""
    try:
        import import_profiles as ip
        out = []
        for prof in ip._load_profiles().values():
            for k, v in (prof.get("aliases") or {}).items():
                out.append((k, v))
        return out
    except Exception:
        return []


def similar_columns(name, existing):
    """Existing column names that `name` may be a second spelling of: [(column, why)], best first.
    An exact (case-insensitive) match is not 'similar': the caller already refuses those."""
    n = norm(name)
    if not n:
        return []
    ex = [c for c in existing if c and str(c).lower() != str(name).strip().lower()]
    found, seen = [], set()

    def add(col, why):
        if col not in seen:
            seen.add(col)
            found.append((col, why))

    for c in ex:                                   # same letters/digits
        if norm(c) == n:
            add(c, "same letters, different spacing or capitals")
    pairs = _alias_pairs()                          # the toolkit's own known spellings
    by_norm = {}
    for a, canon in pairs:
        by_norm.setdefault(norm(a), set()).add(canon)
        by_norm.setdefault(norm(canon), set()).add(canon)
    group = by_norm.get(n, set())
    for c in ex:
        nc = norm(c)
        if nc in {norm(g) for g in group} or n in {norm(a) for a, canon in pairs if norm(canon) == nc}:
            add(c, "another spelling the toolkit knows")
    if len(n) >= 4:                                 # a slip of a letter or two
        cand = {norm(c): c for c in ex if len(norm(c)) >= 4}
        for m in difflib.get_close_matches(n, list(cand), n=3, cutoff=0.84):
            add(cand[m], "almost the same spelling")
    return found
