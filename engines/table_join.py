"""Join two different kinds of table that share a locus column (pure Python, no Tk).

join_to_incoming: every incoming row (a bone, a find) gets the details of its locus card from the open table, and the
    details of its basket as well when its bag/basket number is a basket of that locus. One merged row per incoming row.
summarise_onto_open: every open row (basket or card row) gets the count and taxa of the incoming specimens of its locus
    (and of its basket). One merged row per open row; no incoming row is added.
Nothing is corrected: a bare locus number matches a card locus only when exactly one card locus has the same digits
(646 -> #646); anything else stays unmatched and is counted in the returned notes.
"""
import re
from engines import stratigraphy as S

MERGED_FROM = "merged_from"
BONE_COLS = ("bone_count", "bone_main_taxon", "bone_taxa", "bone_burned", "bone_cut_marks", "bag_bone_count")


def _t(v):
    return str(v if v is not None else "").strip()


def _resolver(open_rows):
    loci = {S.norm_id(r.get("locus")) for r in open_rows if S.norm_id(r.get("locus"))}
    digits = {}
    for l in loci:
        d = re.sub(r"\D", "", l)
        if d and re.sub(r"[#Ww]", "", l) == d:
            digits.setdefault(d, []).append(l)

    def res(l):
        l = S.norm_id(l)
        if l in loci:
            return l
        c = digits.get(l) if l.isdigit() else None
        return c[0] if c and len(c) == 1 else ""
    return res


def join_to_incoming(open_rows, incoming, source=""):
    """-> (merged rows, notes). Incoming values are never overwritten; blank cells are filled from the open table."""
    res = _resolver(open_rows)
    recs = S.locus_records([r for r in open_rows if not S.is_specimen_row(r)])
    baskets = {}
    for r in open_rows:
        l, b = S.norm_id(r.get("locus")), S.norm_id(r.get("basket"))
        if l and b and not r.get(MERGED_FROM):
            baskets.setdefault((l, b), r)
    cols = set()
    for r in open_rows[:500]:
        cols.update(r.keys())
    locus_cols = [c for c in cols if c in S.CARD_COLS or c == "locus_alt"]
    out, hit_l, hit_b, miss = [], 0, 0, 0
    for r in incoming:
        m = dict(r)
        lid = res(r.get("locus"))
        if lid and lid in recs:
            hit_l += 1
            card = recs[lid]
            for c in locus_cols:
                if not _t(m.get(c)) and _t(card.get(c)):
                    m[c] = card[c]
            bag = S.norm_id(r.get("basket")) or S.norm_id(r.get("bag"))
            b = baskets.get((lid, bag)) if bag else None
            if b is not None:
                hit_b += 1
                for c, v in b.items():
                    if _t(v) and not _t(m.get(c)) and c not in ("Sample_ID",):
                        m[c] = v
            if lid != S.norm_id(r.get("locus")):
                m["locus"] = lid
        else:
            miss += 1
        m[MERGED_FROM] = source or "merged"
        out.append(m)
    notes = [f"{hit_l} of {len(incoming)} rows found their locus card; {hit_b} also found their basket; {miss} had no matching locus"]
    return out, notes


def summarise_onto_open(open_rows, incoming):
    """-> (changes [(row index, {col: value})], notes). Only open rows of a locus that has incoming specimens change."""
    res = _resolver(open_rows)
    per, per_bag = {}, {}
    for r in incoming:
        lid = res(r.get("locus"))
        if not lid:
            continue
        per.setdefault(lid, []).append(r)
        bag = S.norm_id(r.get("basket")) or S.norm_id(r.get("bag"))
        if bag:
            per_bag.setdefault((lid, bag), []).append(r)

    def taxon(r):
        for c in ("taxon", "Taxon", "species"):
            v = " ".join(_t(r.get(c)).lower().split())
            if v:
                return v
        return "(blank)"

    def yes(r, c):
        return _t(r.get(c)).lower() in ("yes", "y", "1", "true")

    summ = {}
    for lid, rs in per.items():
        n = {}
        for r in rs:
            n[taxon(r)] = n.get(taxon(r), 0) + 1
        top = sorted(n.items(), key=lambda kv: (-kv[1], kv[0]))
        summ[lid] = {"bone_count": len(rs), "bone_main_taxon": top[0][0],
                     "bone_taxa": "; ".join(f"{k} {v}" for k, v in top[:6]) + ("; ..." if len(top) > 6 else ""),
                     "bone_burned": sum(1 for r in rs if yes(r, "burning")),
                     "bone_cut_marks": sum(1 for r in rs if yes(r, "cut_marks"))}
    changes = []
    for i, r in enumerate(open_rows):
        lid = S.norm_id(r.get("locus"))
        if lid not in summ:
            continue
        u = dict(summ[lid])
        b = S.norm_id(r.get("basket"))
        if b and (lid, b) in per_bag:
            u["bag_bone_count"] = len(per_bag[(lid, b)])
        changes.append((i, u))
    matched = sum(len(v) for v in per.values())
    return changes, [f"{matched} of {len(incoming)} specimens belong to a locus in the open table; "
                     f"{len(summ)} loci, {len(changes)} open rows received bone columns"]
