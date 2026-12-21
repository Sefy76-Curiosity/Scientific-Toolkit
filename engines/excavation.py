"""
Excavation analysis for tables made from locus cards / context sheets (one row per basket, locus columns repeated).

Everything here works on the flat table the toolkit already holds. It does not record anything in the field.
The functions are plain Python (no Tk) so they can be tested and reused.

What it computes, and where the idea comes from
  * register()          one row per locus: type, phase, levels, basket and sherd counts, matrix position.
  * matrix_layout()     a layered Harris matrix (rank = longest chain of "later than"; order inside a rank by the
                        barycentre of the neighbours, a standard layered-drawing heuristic). Relations implied by
                        others are not drawn (transitive reduction, as in Dye and Buck 2015, J. Archaeol. Sci. 63:84-93).
  * redundant_relations()  relations that a longer recorded chain already implies.
  * phase_checks()      two tests of the user's phasing against the recorded sequence: (1) a locus above another
                        but placed in an EARLIER phase, (2) the same with dated phases, comparing the two intervals.
                        "Stratigraphy overrules chronology" (Neubauer et al. 2018, Eurographics GCH, doi:10.2312/gch.20181369).
  * quality()           recording gaps and contradictions that can be shown from the table alone.
  * finds_table()       basket and sherd counts grouped by any column, split by basket type.
  * composition_diversity()  Shannon entropy of the basket types in a locus. This is a plain diversity number. It is
                        NOT a palimpsest or redeposition test: the tests in the literature (Cocca et al. 2026,
                        Peer Community Journal 6:e74) need piece-plotted finds with their own coordinates and dates,
                        and the same paper states unit-level recording cannot resolve mixing inside a unit.
  * context_sheet()     a plain-text sheet for one locus.
  * edge_csv(), stratigraphr_csv()  the relations in two layouts other tools document: a from,to edge list (Cocca et al.
                        2026 say palimpsestR's read_harris() reads columns from, to and an optional weight; what
                        direction "from" has is not stated in what was read, so here from = the LATER locus, as in Dye
                        and Buck's start node) and the columns context, above, below, equal shown in the stratigraphr
                        package's own example. Neither export has been loaded into those packages.

Toolkit conventions (no published rule): a locus that "cuts into" another is drawn as an oval (a cut), every other
locus as a rectangle (a deposit); sherd counts are read from the sherd_no column when it is a whole number.
"""
import csv
import io
import math
import re
from datetime import date

from engines import stratigraphy as S

_NATKEY = re.compile(r"(\d+)")


def natkey(text):
    """Sort key that puts 2 before 10 and W5 before W12."""
    return [int(t) if t.isdigit() else t.lower() for t in _NATKEY.split(str(text))]


def _text(v):
    s = "" if v is None else str(v).strip()
    return "" if s.lower() in ("nan", "none", "n.a.") else s


def _num(v):
    s = _text(v).replace(",", "")
    try:
        return float(s)
    except ValueError:
        return None


def _date(v):
    s = _text(v)
    for pat in (r"^(\d{4})-(\d{1,2})-(\d{1,2})", r"^(\d{1,2})/(\d{1,2})/(\d{4})"):
        m = re.match(pat, s)
        if m:
            a, b, c = (int(x) for x in m.groups())
            try:
                return date(a, b, c) if a > 31 else date(c, b, a)
            except ValueError:
                return None
    return None


# ---------------------------------------------------------------- loci and baskets
def loci_of(rows):
    """{locus: first row that names it}, with the alias map used to resolve alternate names."""
    loci, alias = S.locus_records(rows), {}
    for lid, r in loci.items():
        alt = S.norm_id(r.get("locus_alt"))
        if alt:
            alias.setdefault(alt, lid)
    return loci, alias


def _taxon(r):
    for c in ("taxon", "Taxon", "species"):
        v = " ".join(_text(r.get(c)).lower().split())
        if v:
            return v
    return ""


SPECIMEN_SPLITS = ("taxon", "element", "Weathering", "frctr", "burning", "cut_marks", "animal_mod", "abrasion", "root_etching",
                   "completeness_pct", "portion", "side", "fragsize")


def specimen_splits(rows):
    """Columns of merged-in specimen rows that can split a specimens table (only those that hold a value)."""
    have = set()
    for r in rows:
        if S.is_specimen_row(r):
            have.update(k for k in SPECIMEN_SPLITS if _text(r.get(k)))
    return [k for k in SPECIMEN_SPLITS if k in have]


def specimens_table(rows, by="phase", split="taxon", top=14):
    """Specimens of merged-in tables (rows with a locus but no basket) counted by a column of their LOCUS record
    (phase, area, square, unit, locus_type, locus_subtype, locus) and split by one specimen column.
    Taxon names are only trimmed and lower-cased; nothing is merged or corrected. The count is the number of recorded
    specimens, not NISP or MNI. Returns (columns, [(group, {column: n}, total)]); columns beyond `top` become 'other'."""
    loci, _ = loci_of(rows)
    cell, tot = {}, {}
    for r in rows:
        lid = S.norm_id(r.get("locus"))
        if not lid or not S.is_specimen_row(r):
            continue
        g = lid if by == "locus" else (_text(loci[lid].get(by)) or "(none)")
        v = _taxon(r) if split == "taxon" else " ".join(_text(r.get(split)).lower().split())
        v = v or "(blank)"
        cell.setdefault(g, {})
        cell[g][v] = cell[g].get(v, 0) + 1
        tot[v] = tot.get(v, 0) + 1
    order = sorted(tot, key=lambda k: (-tot[k], k))
    keep = order[:top]
    if len(order) > top:
        for g in cell:
            extra = sum(n for k, n in cell[g].items() if k not in keep)
            cell[g] = {k: n for k, n in cell[g].items() if k in keep}
            if extra:
                cell[g]["other"] = extra
        keep = keep + ["other"]
    table = [(g, cell[g], sum(cell[g].values())) for g in sorted(cell, key=natkey)]
    return keep, table


def has_card(rec):
    return any(_text(rec.get(c)) for c in ("locus_type", "date_opening") + S.ORDER_COLS)


def locus_suggestions(rows):
    """Specimen loci with no locus card whose number matches exactly one card locus once a prefix such as # or W is
    ignored (specimens say 646, the cards say #646). Returns {specimen locus: card locus}."""
    import re
    loci, _ = loci_of(rows)
    cards = [l for l, r in loci.items() if has_card(r)]
    digits = {}
    for l in cards:
        d = re.sub(r"\D", "", l)
        if d and re.sub(r"[#Ww]", "", l) == d:
            digits.setdefault(d, []).append(l)
    out = {}
    for l, r in loci.items():
        if not has_card(r) and l.isdigit() and len(digits.get(l, [])) == 1:
            out[l] = digits[l][0]
    return out


def locus_rename(rows, mapping):
    """Changes that write the card locus name into specimen rows whose locus has no card ({old: new})."""
    out = []
    for i, r in enumerate(rows):
        lid = S.norm_id(r.get("locus"))
        if lid in mapping and S.is_specimen_row(r):
            out.append((i, {"locus": mapping[lid]}))
    return out


def specimen_counts(rows):
    """Rows of merged-in tables (for example bones) per locus: rows that name a locus but carry no basket number."""
    out = {}
    for r in rows:
        lid = S.norm_id(r.get("locus"))
        if lid and S.is_specimen_row(r):
            out[lid] = out.get(lid, 0) + 1
    return out


def baskets_of(rows):
    """Distinct (locus, basket) rows that carry a basket number."""
    seen, out = set(), []
    for r in rows:
        lid, b = S.norm_id(r.get("locus")), S.norm_id(r.get("basket"))
        if lid and b and (lid, b) not in seen and not _text(r.get("merged_from")):
            seen.add((lid, b))
            out.append(r)
    return out


def edges(rows):
    """Recorded order relations as {(a, b): kind}: a is later than b. kind is 'above' or 'cuts'."""
    loci, alias = loci_of(rows)
    out = {}
    for lid, r in loci.items():
        for col in S.ORDER_COLS:
            for tok in S.parse_ids(r.get(col)):
                other = tok if tok in loci else alias.get(tok)
                if other is None or other == lid:
                    continue
                kind = "cuts" if col in ("cut_by", "cuts_into") else "above"
                pair = (other, lid) if col in ("loci_above", "cut_by") else (lid, other)
                if pair not in out or kind == "cuts":
                    out[pair] = kind
    return out


def _reachability(nodes, adj):
    """descendants as Python-int bitsets; None when the graph has a cycle."""
    order, indeg = [], {n: 0 for n in nodes}
    for a in adj:
        for b in adj[a]:
            indeg[b] += 1
    ready = [n for n in nodes if indeg[n] == 0]
    while ready:
        n = ready.pop()
        order.append(n)
        for b in adj.get(n, ()):
            indeg[b] -= 1
            if indeg[b] == 0:
                ready.append(b)
    if len(order) != len(nodes):
        return None, None
    idx = {n: i for i, n in enumerate(nodes)}
    desc = {}
    for n in reversed(order):
        m = 0
        for b in adj.get(n, ()):
            m |= (1 << idx[b]) | desc[b]
        desc[n] = m
    return desc, idx


def reduce_edges(nodes, edge_pairs):
    """Transitive reduction. Returns (kept, removed). Loci on a loop are left alone (no reduction is defined)."""
    adj = {}
    for a, b in edge_pairs:
        adj.setdefault(a, set()).add(b)
    # work on the acyclic part only
    comp = S._sccs(nodes, adj)
    size = {}
    for n, c in comp.items():
        size[c] = size.get(c, 0) + 1
    loop = {n for n, c in comp.items() if size[c] > 1}
    ok_nodes = [n for n in nodes if n not in loop]
    sub = {a: {b for b in bs if b not in loop} for a, bs in adj.items() if a not in loop}
    desc, idx = _reachability(ok_nodes, sub)
    kept, removed = [], []
    for a, b in edge_pairs:
        if a in loop or b in loop or desc is None:
            kept.append((a, b))
            continue
        via = 0
        for c in sub.get(a, ()):
            if c != b:
                via |= (1 << idx[c]) | desc[c]
        (removed if via >> idx[b] & 1 else kept).append((a, b))
    return kept, removed


def redundant_relations(rows):
    """[(a, b)] recorded as 'a later than b' although a longer recorded chain already says so."""
    loci, _ = loci_of(rows)
    ed = edges(rows)
    _, removed = reduce_edges(sorted(loci, key=natkey), list(ed))
    return sorted(removed, key=lambda p: (natkey(p[0]), natkey(p[1])))


# ---------------------------------------------------------------- register
def composition_diversity(counts):
    """Shannon entropy (bits) of a {category: n} dict; 0 for one category or none."""
    tot = sum(counts.values())
    if tot <= 0 or len(counts) < 2:
        return 0.0
    return -sum((n / tot) * math.log2(n / tot) for n in counts.values() if n)


def register(rows):
    """One dict per locus, in natural locus order."""
    loci, _ = loci_of(rows)
    per, _summary = S.analyse(rows)
    by_locus = {}
    for r in baskets_of(rows):
        by_locus.setdefault(S.norm_id(r.get("locus")), []).append(r)
    spec = specimen_counts(rows)
    taxa = {}
    for r_ in rows:
        l_ = S.norm_id(r_.get("locus"))
        if l_ and S.is_specimen_row(r_) and _taxon(r_):
            taxa.setdefault(l_, {})
            taxa[l_][_taxon(r_)] = taxa[l_].get(_taxon(r_), 0) + 1
    ed = edges(rows)
    n_up, n_down = {}, {}
    for a, b in ed:
        n_down[a] = n_down.get(a, 0) + 1       # a is later than b: b is below a
        n_up[b] = n_up.get(b, 0) + 1
    out = []
    for lid in sorted(loci, key=natkey):
        r = loci[lid]
        bs = by_locus.get(lid, [])
        types = {}
        sherds, bad_sherd = 0, 0
        for b in bs:
            t = _text(b.get("basket_type")) or "(none)"
            types[t] = types.get(t, 0) + 1
            sn = _text(b.get("sherd_no"))
            if sn:
                v = _num(sn)
                if v is not None and v == int(v):
                    sherds += int(v)
                else:
                    bad_sherd += 1
        lv = [x for x in (_num(r.get("upper_level")), _num(r.get("lower_level"))) if x is not None]
        p = per.get(lid, {})
        out.append({
            "locus": lid, "type": _text(r.get("locus_type")), "subtype": _text(r.get("locus_subtype")),
            "unit": _text(r.get("unit")), "phase": _text(r.get("phase")), "area": _text(r.get("area")),
            "square": _text(r.get("square")),
            "baskets": len(bs), "specimens": spec.get(lid, 0),
            "main_material": (sorted(((t, n) for t, n in types.items() if t != "(none)"), key=lambda kv: (-kv[1], kv[0])) or [("", 0)])[0][0],
            "main_taxon": (sorted(taxa.get(lid, {}).items(), key=lambda kv: (-kv[1], kv[0])) or [("", 0)])[0][0], "sherds": sherds, "sherd_unreadable": bad_sherd,
            "level_high": max(lv) if lv else None, "level_low": min(lv) if lv else None,
            "opened": _text(r.get("date_opening")), "closed": _text(r.get("date_closing")),
            "later_than": n_down.get(lid, 0), "earlier_than": n_up.get(lid, 0),
            "is_cut": bool(S.parse_ids(r.get("cuts_into"))),
            "group": p.get("strat_group", ""), "level": p.get("strat_level", ""),
            "position": p.get("strat_position", ""), "check": p.get("strat_check", ""),
            "diversity": round(composition_diversity(types), 3), "types": types,
            "has_plan": bool(_text(r.get("plan_image"))), "has_photo": bool(_text(r.get("photo_image"))),
        })
    return out


# ---------------------------------------------------------------- Harris matrix layout
def matrix_groups(rows):
    """{group name: [locus,...]} for the groups of loci joined by order relations, largest first."""
    reg = register(rows)
    groups = {}
    for r in reg:
        if r["group"]:
            groups.setdefault(r["group"], []).append(r["locus"])
    return groups


def equal_sets(rows):
    """Loci recorded as the same deposit (column equal_to), as {locus: frozenset of all loci in its set}."""
    loci, alias = loci_of(rows)
    parent = {l: l for l in loci}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for lid, r in loci.items():
        for tok in S.parse_ids(r.get("equal_to")):
            o = tok if tok in loci else alias.get(tok)
            if o and o != lid:
                parent[find(lid)] = find(o)
    sets = {}
    for l in loci:
        sets.setdefault(find(l), set()).add(l)
    return {l: frozenset(sets[find(l)]) for l in loci}


def contemporary_pairs(rows):
    """Pairs of loci recorded as contemporary (column contemporary_with), each pair once."""
    loci, alias = loci_of(rows)
    out = set()
    for lid, r in loci.items():
        for tok in S.parse_ids(r.get("contemporary_with")):
            o = tok if tok in loci else alias.get(tok)
            if o and o != lid:
                out.add(tuple(sorted((lid, o), key=natkey)))
    return sorted(out, key=lambda t: (natkey(t[0]), natkey(t[1])))


def struct_groups(rows):
    """{group name: [loci]} from the column struct_group."""
    loci, _ = loci_of(rows)
    out = {}
    for lid, r in loci.items():
        g = _text(r.get("struct_group"))
        if g:
            out.setdefault(g, []).append(lid)
    return {g: sorted(v, key=natkey) for g, v in sorted(out.items(), key=lambda kv: natkey(kv[0]))}


def node_map(rows, members, collapse=()):
    """Which drawn node each locus belongs to: loci of one equal set share a node, and the loci of a structural group
    named in `collapse` share one node. Returns ({locus: node label}, {node label: [loci]}, {node label: display text})."""
    loci, _ = loci_of(rows)
    eq = equal_sets(rows)
    grp = {l: _text(loci[l].get("struct_group")) for l in loci}
    mem = set(members)
    label, comp, text = {}, {}, {}
    for l in sorted(mem, key=natkey):
        if grp.get(l) in collapse:
            key = "[" + grp[l].replace(" ", "_").replace(",", "_") + "]"
        else:
            ms = sorted(eq[l] & mem, key=natkey)
            key = "=".join(ms)
        label[l] = key
        comp.setdefault(key, []).append(l)
    for key, ms in comp.items():
        ms.sort(key=natkey)
        g = grp.get(ms[0])
        if key.startswith("[") and g in collapse:
            text[key] = f"{g} ({len(ms)})"
        else:
            text[key] = " = ".join(ms)
    return label, comp, text


def matrix_layout(rows, members=None, collapse=()):
    """Layered layout of one set of loci (default: the largest group). Loci recorded as equal share one node, and a
    structural group named in `collapse` is drawn as one node. Ranks are worked out inside the loci given, so a scope
    (one area, square or unit) gets its own compact matrix; relations to loci outside it are not drawn.
    Returns dict(nodes={label: (rank, slot)}, edges=[(a, b, kind)], removed=[(a, b)], ranks=n, loop=[labels], width=n,
    members={label: [loci]}, text={label: display text})."""
    if members is None:
        g = matrix_groups(rows)
        members = next(iter(g.values()), [])
    mem = set(members)
    label, comp, text = node_map(rows, mem, collapse)
    ed = {}
    for (a, b), k in edges(rows).items():
        if a in mem and b in mem and label[a] != label[b]:
            key = (label[a], label[b])
            if key not in ed or k == "cuts":
                ed[key] = k
    synth = []
    for n in comp:
        later = sorted({y for (x, y) in ed if x == n and ed[(x, y)] == "above"}, key=natkey)
        cuts = sorted({y for (x, y) in ed if x == n and ed[(x, y)] == "cuts"}, key=natkey)
        above = sorted({x for (x, y) in ed if y == n and ed[(x, y)] == "above"}, key=natkey)
        cutby = sorted({x for (x, y) in ed if y == n and ed[(x, y)] == "cuts"}, key=natkey)
        synth.append({"locus": n, "loci_below": ",".join(later), "cuts_into": ",".join(cuts),
                      "loci_above": ",".join(above), "cut_by": ",".join(cutby)})
    per, _ = S.analyse(synth)
    loop = sorted((m for m in comp if per[m]["strat_position"] == "UNDETERMINED"), key=natkey)
    rank = {m: int(per[m]["strat_level"]) for m in comp if m not in loop and per[m]["strat_level"]}
    kept, removed = reduce_edges(sorted(comp, key=natkey), list(ed))
    draw = [(a, b, ed[(a, b)]) for a, b in kept if a in rank and b in rank]
    # close up ranks that only loops used
    used = sorted(set(rank.values()))
    squeeze = {r: i + 1 for i, r in enumerate(used)}
    rank = {m: squeeze[r] for m, r in rank.items()}

    layers = {}
    for m in sorted(rank, key=natkey):
        layers.setdefault(rank[m], []).append(m)
    nbr = {m: [] for m in rank}
    for a, b, _k in draw:
        nbr[a].append(b)
        nbr[b].append(a)
    pos = {m: i for ls in layers.values() for i, m in enumerate(ls)}
    ranks = sorted(layers)
    for sweep in range(6):
        seq = ranks if sweep % 2 == 0 else list(reversed(ranks))
        for r in seq:
            def bary(m):
                ps = [pos[n] / max(1, len(layers[rank[n]]) - 1) for n in nbr[m] if rank[n] != r]
                return sum(ps) / len(ps) if ps else pos[m] / max(1, len(layers[r]) - 1)
            layers[r].sort(key=lambda m: (bary(m), natkey(m)))
            for i, m in enumerate(layers[r]):
                pos[m] = i
    widest = max((len(v) for v in layers.values()), default=0)
    nodes = {}
    for r, ls in layers.items():
        off = (widest - len(ls)) / 2.0
        for i, m in enumerate(ls):
            nodes[m] = (r, i + off)
    return {"nodes": nodes, "edges": draw, "removed": removed, "ranks": max(ranks) if ranks else 0,
            "loop": loop, "width": widest, "members": comp, "text": text}


def descendants(edge_pairs, start, below=True):
    """All loci reachable from start going down (below=True) or up."""
    adj = {}
    for a, b in edge_pairs:
        (adj.setdefault(a, set()).add(b) if below else adj.setdefault(b, set()).add(a))
    seen, todo = set(), [start]
    while todo:
        n = todo.pop()
        for m in adj.get(n, ()):
            if m not in seen:
                seen.add(m)
                todo.append(m)
    return seen


# ---------------------------------------------------------------- phases
def phase_names(rows):
    """Distinct phase labels in the table, in natural order."""
    seen = {_text(r.get("phase")) for r in loci_of(rows)[0].values()}
    return sorted((p for p in seen if p), key=natkey)


def phase_checks(rows, order, dates=None):
    """order: phase names from EARLIEST to LATEST. dates: {phase: (start_year, end_year)} (BCE negative).
    Returns a list of dicts {kind, upper, lower, detail}. 'upper' is the later locus (it lies above / cuts the other)."""
    loci, _ = loci_of(rows)
    rank = {p: i for i, p in enumerate(order)}
    ph = {lid: _text(r.get("phase")) for lid, r in loci.items()}
    out = []
    for (a, b), kind in sorted(edges(rows).items(), key=lambda kv: (natkey(kv[0][0]), natkey(kv[0][1]))):
        pa, pb = ph.get(a, ""), ph.get(b, "")
        if pa in rank and pb in rank and rank[pa] < rank[pb]:
            out.append({"kind": "PHASE ORDER", "upper": a, "lower": b,
                        "detail": f"{a} is later than {b} ({kind}) but is in the earlier phase {pa}; {b} is in {pb}"})
        if dates and pa in dates and pb in dates:
            sa, ea = dates[pa]
            sb, eb = dates[pb]
            if ea < sb:
                out.append({"kind": "PHASE DATES", "upper": a, "lower": b,
                            "detail": f"{a} is later than {b} but phase {pa} ({sa} to {ea}) ends before phase {pb} ({sb} to {eb}) starts"})
    return out


# ---------------------------------------------------------------- quality
def quality(rows):
    """Problems that follow from the table alone: [{check, locus, detail}]."""
    loci, alias = loci_of(rows)
    reg = {r["locus"]: r for r in register(rows)}
    per, _ = S.analyse(rows)
    out = []

    def add(check, lid, detail):
        out.append({"check": check, "locus": lid, "detail": detail})

    for lid in sorted(loci, key=natkey):
        r, g = loci[lid], reg[lid]
        if g["check"] != "OK":
            add("STRATIGRAPHY " + g["check"], lid, per[lid]["strat_note"])
        if g["baskets"] == 0 and not g["specimens"]:
            add("NO BASKETS", lid, "no basket recorded for this locus")
        if not any(_text(r.get(c)) for c in ("locus_type",) + S.ORDER_COLS + ("date_opening",)):
            add("NO LOCUS CARD DATA", lid, "the locus appears in the table but no locus card data (type, relations, dates) was found for it; check its number against the cards")
        if g["sherd_unreadable"]:
            add("SHERD COUNT NOT A NUMBER", lid, f"{g['sherd_unreadable']} basket(s) with a sherd count that is not a whole number")
        o, c = _date(r.get("date_opening")), _date(r.get("date_closing"))
        if o and c and c < o:
            add("CLOSED BEFORE OPENED", lid, f"date closing {c} is before date opening {o}")
        if not g["type"]:
            add("TYPE MISSING", lid, "locus type is empty")
        if not g["phase"]:
            add("PHASE MISSING", lid, "phase is empty")
        if not g["has_plan"]:
            add("PLAN MISSING", lid, "no plan image")
        if not g["has_photo"]:
            add("PHOTO MISSING", lid, "no photograph")
        if g["position"] == "NONE":
            add("NO RELATION", lid, "no above, below or cut relation recorded")
    seen = {}
    for b in baskets_of(rows):
        lid, bn = S.norm_id(b.get("locus")), S.norm_id(b.get("basket"))
        seen.setdefault(bn, []).append(lid)
        r = loci[lid]
        o, c, bd = _date(r.get("date_opening")), _date(r.get("date_closing")), _date(b.get("basket_date"))
        if bd and ((o and bd < o) or (c and bd > c)):
            add("BASKET DATE OUTSIDE LOCUS DATES", lid, f"basket {bn} dated {bd}; locus open {o or '?'} to {c or '?'}")
    for bn, ls in seen.items():
        if len(set(ls)) > 1:
            add("BASKET NUMBER IN TWO LOCI", ls[0], f"basket {bn} appears under loci {', '.join(sorted(set(ls), key=natkey))}")
    for a, b in redundant_relations(rows):
        add("REDUNDANT RELATION", a, f"{a} later than {b} is already implied by a longer recorded chain")
    return out + more_quality(rows)


# ---------------------------------------------------------------- finds
def finds_table(rows, by="phase", metric="baskets"):
    """Cross-table of baskets (or sherds) by a locus column and basket type.
    Returns (columns, table) where table is [(group, {column: n}, total)]."""
    loci, _ = loci_of(rows)
    cell, cols = {}, set()
    for b in baskets_of(rows):
        lid = S.norm_id(b.get("locus"))
        g = _text(loci[lid].get(by)) or "(none)"
        t = _text(b.get("basket_type")) or "(none)"
        n = 1
        if metric == "sherds":
            v = _num(b.get("sherd_no"))
            n = int(v) if v is not None and v == int(v) else 0
        cols.add(t)
        cell.setdefault(g, {})
        cell[g][t] = cell[g].get(t, 0) + n
    cols = sorted(cols, key=natkey)
    table = [(g, cell[g], sum(cell[g].values())) for g in sorted(cell, key=natkey)]
    return cols, table


# ---------------------------------------------------------------- text and exports
def context_sheet(rows, lid):
    """Plain-text sheet for one locus."""
    loci, _ = loci_of(rows)
    if lid not in loci:
        return f"Locus {lid} is not in the table."
    r = loci[lid]
    reg = next(x for x in register(rows) if x["locus"] == lid)
    ed = edges(rows)
    later_than = sorted((b for (a, b) in ed if a == lid), key=natkey)
    earlier_than = sorted((a for (a, b) in ed if b == lid), key=natkey)
    L = [f"LOCUS {lid}" + (f"   (also {_text(r.get('locus_alt'))})" if _text(r.get("locus_alt")) else ""), ""]

    def line(k, v):
        if _text(v):
            L.append(f"{k:<16}{_text(v)}")
    line("Type", " / ".join(x for x in (reg["type"], reg["subtype"]) if x))
    line("Unit", reg["unit"]); line("Phase", reg["phase"]); line("Area / square", " / ".join(x for x in (reg["area"], reg["square"]) if x))
    line("Opened", reg["opened"]); line("Closed", reg["closed"])
    if reg["level_high"] is not None:
        line("Levels", f"{reg['level_high']} to {reg['level_low']}")
    L.append("")
    L.append("STRATIGRAPHY")
    line("Matrix group", reg["group"]); line("Rank", reg["level"]); line("Position", reg["position"]); line("Check", reg["check"])
    line("Later than", ", ".join(later_than)); line("Earlier than", ", ".join(earlier_than))
    line("Cuts into", ", ".join(S.parse_ids(r.get("cuts_into")))); line("Cut by", ", ".join(S.parse_ids(r.get("cut_by"))))
    line("Adjoins", ", ".join(S.parse_ids(r.get("adjoins"))))
    L.append("")
    bs = [b for b in baskets_of(rows) if S.norm_id(b.get("locus")) == lid]
    L.append(f"BASKETS ({len(bs)}, sherds counted: {reg['sherds']})")
    for b in bs:
        L.append("  " + "  ".join(x for x in (S.norm_id(b.get("basket")), _text(b.get("basket_date")), _text(b.get("basket_type")),
                                              "sherds " + _text(b.get("sherd_no")) if _text(b.get("sherd_no")) else "",
                                              "sifted" if _text(b.get("sifted")).lower() in ("yes", "y", "true", "1", "+") else "") if x))
    if reg["specimens"]:
        sp = [x for x in rows if S.norm_id(x.get("locus")) == lid and S.is_specimen_row(x)]
        L += ["", f"SPECIMENS FROM OTHER TABLES ({len(sp)})"]
        for col, lab in (("burning", "burned"), ("cut_marks", "cut marks")):
            n = sum(1 for x in sp if _text(x.get(col)).lower() in ("yes", "y", "1", "true"))
            if n:
                L.append(f"  {lab}: {n}")
        bags = sorted({S.norm_id(x.get("bag")) for x in sp if S.norm_id(x.get("bag"))}, key=natkey)
        if bags:
            L.append("  bags: " + ", ".join(bags))
        for col in ("taxon", "Taxon", "element", "Element"):
            if any(_text(x.get(col)) for x in sp):
                cnt = {}
                for x in sp:
                    v = _text(x.get(col)) or "(blank)"
                    cnt[v] = cnt.get(v, 0) + 1
                top = sorted(cnt.items(), key=lambda kv: (-kv[1], kv[0]))[:6]
                L.append(f"  {col.lower()}: " + ", ".join(f"{k} {n}" for k, n in top) + (" ..." if len(cnt) > 6 else ""))
    if _text(r.get("locus_description")):
        L += ["", "DESCRIPTION", _text(r.get("locus_description"))]
    return "\n".join(L)


def site_summary(rows):
    reg = register(rows)
    if not reg:
        return "No loci in the table."
    per, s = S.analyse(rows)
    ed = edges(rows)
    red = redundant_relations(rows)
    ph = {}
    for r in reg:
        ph[r["phase"] or "(none)"] = ph.get(r["phase"] or "(none)", 0) + 1
    deepest = max((int(r["level"]) for r in reg if r["level"]), default=0)
    L = [f"{len(reg)} loci, {sum(r['baskets'] for r in reg)} baskets, {sum(r['sherds'] for r in reg)} sherds counted",
         f"{len(ed)} order relations ({sum(1 for k in ed.values() if k == 'cuts')} of them cuts); {len(red)} are implied by longer chains",
         f"{s['groups']} matrix group(s), largest {s['largest_group']} loci, longest chain {deepest} loci deep",
         f"{s['unordered']} loci without any relation, {s['undetermined']} on a loop",
         "Loci per phase: " + ", ".join(f"{k} {v}" for k, v in sorted(ph.items(), key=lambda kv: natkey(kv[0])))]
    return "\n".join(L)


def edge_csv(rows):
    """from,to with from = the later locus (direction convention of this toolkit; see the module note)."""
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["from", "to"])
    for a, b in sorted(edges(rows), key=lambda p: (natkey(p[0]), natkey(p[1]))):
        w.writerow([a, b])
    return buf.getvalue()


def stratigraphr_csv(rows):
    """context,above,below,equal as in the stratigraphr example (above/below hold comma lists). Not loaded into that package."""
    loci, _ = loci_of(rows)
    ed = edges(rows)
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["context", "above", "below", "equal"])
    for lid in sorted(loci, key=natkey):
        above = sorted((a for (a, b) in ed if b == lid), key=natkey)
        below = sorted((b for (a, b) in ed if a == lid), key=natkey)
        w.writerow([lid, ", ".join(above), ", ".join(below), ", ".join(sorted(equal_sets(rows)[lid] - {lid}, key=natkey))])
    return buf.getvalue()


# ---------------------------------------------------------------- editing (returns changes; the caller applies them)
NEW_COLUMNS = ("equal_to", "contemporary_with", "struct_group", "phase_rank", "phase_start", "phase_end")


def _rows_of(rows, lid):
    return [i for i, r in enumerate(rows) if S.norm_id(r.get("locus")) == lid]


def _fmt_ids(ids):
    return ", ".join(sorted(set(ids), key=natkey))


def set_columns(rows, loci_ids, col, value):
    """Changes [(row index, {col: value})] that set one column on every row of the given loci."""
    out = []
    for lid in loci_ids:
        for i in _rows_of(rows, S.norm_id(lid)):
            if _text(rows[i].get(col)) != _text(value):
                out.append((i, {col: value}))
    return out


def would_loop(rows, later, earlier):
    """True when recording `later` as later than `earlier` would make a loop (earlier is already later than later)."""
    pairs = list(edges(rows))
    return later in descendants(pairs, earlier, below=True) or later == earlier


def relation_edit(rows, later, earlier, kind="above", add=True):
    """Changes that add or remove one order relation in BOTH loci's records, so the table stays consistent.
    kind 'above': later lies above earlier. kind 'cuts': later cuts earlier. Raises ValueError for unknown loci."""
    loci, _ = loci_of(rows)
    later, earlier = S.norm_id(later), S.norm_id(earlier)
    if later not in loci or earlier not in loci:
        raise ValueError("both loci must exist in the table")
    if later == earlier:
        raise ValueError("a locus cannot be related to itself")
    cols = {"above": ("loci_below", "loci_above"), "cuts": ("cuts_into", "cut_by")}[kind]
    out = []
    for lid, col, other in ((later, cols[0], earlier), (earlier, cols[1], later)):
        for i in _rows_of(rows, lid):
            ids = S.parse_ids(rows[i].get(col))
            new = ids + [other] if add and other not in ids else [x for x in ids if x != other] if not add else ids
            if new != ids:
                out.append((i, {col: _fmt_ids(new)}))
    return out


def link_edit(rows, a, b, col, add=True):
    """Changes that add or remove a symmetric link (col is equal_to or contemporary_with) between two loci."""
    loci, _ = loci_of(rows)
    a, b = S.norm_id(a), S.norm_id(b)
    if a not in loci or b not in loci or a == b:
        raise ValueError("two different loci from the table are needed")
    out = []
    for lid, other in ((a, b), (b, a)):
        for i in _rows_of(rows, lid):
            ids = S.parse_ids(rows[i].get(col))
            new = ids + [other] if add and other not in ids else [x for x in ids if x != other] if not add else ids
            if new != ids:
                out.append((i, {col: _fmt_ids(new)}))
    return out


# ---------------------------------------------------------------- phases kept in the table
def phase_store(rows, order, dates=None):
    """Changes that write the phase order and dates into the table (columns phase_rank, phase_start, phase_end on
    every row whose locus has that phase), so they are saved with it."""
    rank = {p: i + 1 for i, p in enumerate(order)}
    out = []
    for i, r in enumerate(rows):
        p = _text(r.get("phase"))
        if p in rank:
            d = (dates or {}).get(p, ("", ""))
            want = {"phase_rank": rank[p], "phase_start": d[0], "phase_end": d[1]}
            if any(_text(r.get(k)) != _text(v) for k, v in want.items()):
                out.append((i, want))
    return out


def phase_load(rows):
    """Phase order and dates read back from the table: (order earliest to latest, {phase: (start, end)})."""
    rk, dates = {}, {}
    for r in rows:
        p, k = _text(r.get("phase")), _num(r.get("phase_rank"))
        if p and k is not None:
            rk[p] = k
            s_, e_ = _num(r.get("phase_start")), _num(r.get("phase_end"))
            if s_ is not None and e_ is not None:
                dates[p] = (int(s_) if s_ == int(s_) else s_, int(e_) if e_ == int(e_) else e_)
    return [p for p, _k in sorted(rk.items(), key=lambda kv: (kv[1], natkey(kv[0])))], dates


def inherit_phase(rows, order):
    """Phase of every locus; a locus without a phase takes the earliest-ranked phase among the dated loci below it
    (earlier than it), following the convention that an undated unit takes the track of its oldest dated predecessor.
    Returns {locus: phase or ''}."""
    loci, _ = loci_of(rows)
    rank = {p: i for i, p in enumerate(order)}
    own = {l: _text(r.get("phase")) for l, r in loci.items()}
    own = {l: (p if p in rank else "") for l, p in own.items()}
    pairs = list(edges(rows))
    out = {}
    for l in loci:
        if own[l]:
            out[l] = own[l]
            continue
        below = descendants(pairs, l, below=True)
        cand = [own[x] for x in below if own.get(x)]
        out[l] = min(cand, key=lambda p: rank[p]) if cand else ""
    return out


def lane_positions(layout, phase_of, order):
    """Rows for a matrix drawn in phase bands, latest phase at the top. phase_of: {node label: phase or ''}.
    Returns ({label: (row, slot)}, [(phase, first row, last row)])."""
    lanes = [""] + list(reversed(order))
    pos, bands, nxt = {}, [], 0
    for ph in lanes:
        ns = [n for n in layout["nodes"] if phase_of.get(n, "") == ph]
        if not ns:
            continue
        rs = sorted({layout["nodes"][n][0] for n in ns})
        first = nxt
        for n in ns:
            pos[n] = (first + rs.index(layout["nodes"][n][0]), layout["nodes"][n][1])
        nxt += len(rs)
        bands.append((ph or "(no phase)", first, nxt - 1))
    return pos, bands


def phase_graph(rows, order):
    """Chronological graph: for each pair of different phases, how many recorded relations run between their loci.
    [{later, earlier, count, consistent}] where consistent means the later locus's phase comes later in the order."""
    loci, _ = loci_of(rows)
    rank = {p: i for i, p in enumerate(order)}
    ph = {l: _text(r.get("phase")) for l, r in loci.items()}
    cnt = {}
    for (a, b), _k in edges(rows).items():
        pa, pb = ph.get(a, ""), ph.get(b, "")
        if pa and pb and pa != pb:
            cnt[(pa, pb)] = cnt.get((pa, pb), 0) + 1
    out = []
    for (pa, pb), n in sorted(cnt.items(), key=lambda kv: (natkey(kv[0][0]), natkey(kv[0][1]))):
        ok = (rank[pa] > rank[pb]) if pa in rank and pb in rank else None
        out.append({"later": pa, "earlier": pb, "count": n, "consistent": ok})
    return out


# ---------------------------------------------------------------- more checks
def more_quality(rows):
    """Further recording checks: [{check, locus, detail}]."""
    loci, alias = loci_of(rows)
    reg = {r["locus"]: r for r in register(rows)}
    out = []

    def add(check, lid, detail):
        out.append({"check": check, "locus": lid, "detail": detail})
    sug = locus_suggestions(rows)
    for lid, new in sorted(sug.items(), key=lambda kv: natkey(kv[0])):
        add("LOCUS NAME DIFFERS FROM CARDS", lid, f"specimens say {lid}; the locus cards have {new} (Checks > Match locus names fixes this)")
    bnum = {}
    for b in baskets_of(rows):
        bnum.setdefault(S.norm_id(b.get("basket")), set()).add(S.norm_id(b.get("locus")))
    seen_bag = set()
    for r in rows:
        lid, bag = S.norm_id(r.get("locus")), S.norm_id(r.get("bag"))
        if not lid or not bag or not S.is_specimen_row(r) or (lid, bag) in seen_bag or not has_card(loci[lid]):
            continue
        seen_bag.add((lid, bag))
        where = bnum.get(bag)
        if where and lid not in where:
            add("BAG IN ANOTHER LOCUS", lid, f"specimens of locus {lid} name bag {bag}, which the cards list as a basket of locus {', '.join(sorted(where, key=natkey))}")
        elif not where and bnum:
            add("BAG NOT IN LOCUS CARDS", lid, f"specimens of locus {lid} name bag {bag}, which is not a basket number on any card")
    for lid in sorted(loci, key=natkey):
        if not _date(loci[lid].get("date_closing")) and has_card(loci[lid]):
            add("LOCUS NOT CLOSED", lid, "no closing date")
    bl = {}
    for b in baskets_of(rows):
        bl.setdefault(S.norm_id(b.get("locus")), []).append(b)
        t = _text(b.get("basket_type"))
        bn = S.norm_id(b.get("basket"))
        if not t:
            add("BASKET WITHOUT TYPE", S.norm_id(b.get("locus")), f"basket {bn} has no basket type")
        elif t.lower().startswith("pott") and not _text(b.get("sherd_no")):
            add("POTTERY BASKET WITHOUT SHERD COUNT", S.norm_id(b.get("locus")), f"basket {bn} is pottery but has no sherd count")
    for lid, bs in bl.items():
        seq = [(_num(S.norm_id(b.get("basket"))), _date(b.get("basket_date")), S.norm_id(b.get("basket"))) for b in bs]
        seq = sorted((x for x in seq if x[0] is not None and x[1]), key=lambda x: x[0])
        for (n1, d1, b1), (n2, d2, b2) in zip(seq, seq[1:]):
            if d2 < d1:
                add("BASKET NUMBERS OUT OF SEQUENCE", lid, f"basket {b2} is dated {d2}, before basket {b1} ({d1}) which has a lower number")
                break
    for (a, b), k in sorted(edges(rows).items(), key=lambda kv: (natkey(kv[0][0]), natkey(kv[0][1]))):
        ha, lb = reg[a]["level_high"], reg[b]["level_low"]
        if k == "above" and ha is not None and lb is not None and ha < lb:
            add("LEVELS DISAGREE WITH RELATION", a,
                f"{a} lies above {b} but its highest level ({ha}) is below the lowest level of {b} ({lb}); levels are a warning only, the relation stands")
    eq = equal_sets(rows)
    for lid in sorted(loci, key=natkey):
        others = sorted(eq[lid] - {lid}, key=natkey)
        for o in others:
            if natkey(o) > natkey(lid):
                pa, pb = reg[lid]["phase"], reg[o]["phase"]
                if pa and pb and pa != pb:
                    add("EQUAL LOCI IN DIFFERENT PHASES", lid, f"{lid} and {o} are recorded as the same deposit but are in phases {pa} and {pb}")
                ta, tb = reg[lid]["type"], reg[o]["type"]
                if ta and tb and ta != tb:
                    add("EQUAL LOCI OF DIFFERENT TYPE", lid, f"{lid} and {o} are recorded as the same deposit but are {ta} and {tb}")
        for col in ("equal_to", "contemporary_with"):
            for tok in S.parse_ids(loci[lid].get(col)):
                if tok not in loci and tok not in alias:
                    add("UNRESOLVED " + col.upper().replace("_", " "), lid, f"{col} names {tok}, which is not in the table")
    for a, b in contemporary_pairs(rows):
        pa, pb = reg[a]["phase"], reg[b]["phase"]
        if pa and pb and pa != pb:
            add("CONTEMPORARY LOCI IN DIFFERENT PHASES", a, f"{a} and {b} are recorded as contemporary but are in phases {pa} and {pb}")
    for (a, b), _k in edges(rows).items():
        if b in eq[a]:
            add("EQUAL LOCI ORDERED", a, f"{a} and {b} are recorded as the same deposit and also as above/below each other")
    return out


# ---------------------------------------------------------------- reports
def site_report(rows, order=(), dates=None, area=None):
    """A plain-text report of the whole site, or of one area (relations are still read from the whole table)."""
    reg = register(rows)
    if area:
        reg = [r for r in reg if r["area"] == area]
    ids = {r["locus"] for r in reg}
    L = [f"EXCAVATION REPORT{' - AREA ' + area if area else ''}", "=" * 60, ""]
    if area:
        L.append(f"{len(reg)} loci, {sum(r['baskets'] for r in reg)} baskets, {sum(r['sherds'] for r in reg)} sherds counted")
    else:
        L.append(site_summary(rows))
    L += ["", "LOCI BY PHASE"]
    names = list(order) + [p for p in sorted({r["phase"] for r in reg} - set(order), key=natkey)]
    for p in names:
        ms = [r for r in reg if r["phase"] == p]
        if not ms and p not in order:
            continue
        d = (dates or {}).get(p)
        L.append(f"  {p or '(no phase)':<12} {len(ms):>4} loci  {sum(r['baskets'] for r in ms):>5} baskets  {sum(r['sherds'] for r in ms):>6} sherds"
                 + (f"   {d[0]} to {d[1]}" if d else ""))
    sub = [r for r in rows if S.norm_id(r.get("locus")) in ids]
    L += ["", "BASKETS BY TYPE AND PHASE"]
    cols, tab = finds_table(sub, "phase", "baskets")
    L.append("  " + "phase".ljust(12) + "".join(c[:12].rjust(13) for c in cols) + "total".rjust(8))
    for g, cell, tot in tab:
        L.append("  " + (g or "(none)").ljust(12) + "".join(str(cell.get(c, 0)).rjust(13) for c in cols) + str(tot).rjust(8))
    sub_sp = [r for r in sub if S.is_specimen_row(r)]
    if sub_sp:
        L += ["", "SPECIMENS BY PHASE AND TAXON (recorded specimens, not NISP or MNI)"]
        cols, tab = specimens_table(sub, "phase", "taxon", top=8)
        L.append("  " + "phase".ljust(12) + "".join(c[:14].rjust(15) for c in cols) + "total".rjust(8))
        for g, cell, tot in tab:
            L.append("  " + (g or "(none)").ljust(12) + "".join(str(cell.get(c, 0)).rjust(15) for c in cols) + str(tot).rjust(8))
    qs = [q for q in quality(rows) + phase_checks_as_quality(rows, order, dates) if q["locus"] in ids]
    L += ["", "RECORDING CHECKS (count of loci affected)"]
    kinds = {}
    for q in qs:
        kinds.setdefault(q["check"], set()).add(q["locus"])
    for k, v in sorted(kinds.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        L.append(f"  {k:<42}{len(v):>5}")
    if not kinds:
        L.append("  none")
    sg = struct_groups(rows)
    if sg:
        L += ["", "STRUCTURAL GROUPS"]
        for g, ms in sg.items():
            mm = [m for m in ms if m in ids]
            if mm:
                L.append(f"  {g}: {', '.join(mm)}")
    return "\n".join(L)


def phase_checks_as_quality(rows, order, dates=None):
    return [{"check": c["kind"], "locus": c["upper"], "detail": c["detail"]} for c in phase_checks(rows, order, dates)]
