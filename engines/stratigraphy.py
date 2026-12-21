"""
Stratigraphic sequence for excavation tables (Harris matrix).

Excavation records (locus cards, context sheets) say how each unit of stratification relates to its
neighbours: above / below, cuts / cut by, adjoins. This module reads those columns, builds the
"later than" graph and writes, for every row,

    strat_group            which connected set of loci the row belongs to (S001, S002, ...). Loci in
                           different groups have no recorded link, so their levels cannot be compared.
    strat_level            rank in the partial order: 1 = nothing recorded above or later than it; each
                           step down adds 1 (longest chain of "later than" relations above the locus, plus
                           one). Equal rank does NOT mean contemporary, and ranks compare only along a
                           recorded chain. Left empty for loci inside a loop (see CYCLE).
    strat_levels_in_group  the deepest level in that group
    strat_position         LATEST (nothing recorded above it), EARLIEST (nothing recorded below it),
                           INTERMEDIATE, NONE (no above/below/cut relation recorded) or UNDETERMINED (in a loop)
    strat_relations        how many above/below/cut relations name the locus (both directions)
    strat_check            OK, CYCLE, SELF-REFERENCE, UNRESOLVED REFERENCE or ONE-SIDED RELATION
    strat_note             the loci involved, when strat_check is not OK

What is published practice and what is this toolkit's own convention
  Published (Harris 1989, Principles of Archaeological Stratigraphy, 2nd ed., pp. 30-36, 61, 64; Dye and Buck
  2015, J. Archaeol. Sci. 63:84-93, doi:10.1016/j.jas.2015.08.008; Traxler and Neubauer 2008, Harris Matrix Composer):
    * a unit is later than the units below it, a cut is later than what it cuts, and a fill is later than its cut;
    * "above" in a matrix is order in time, not position in space;
    * the matrix is a partial order: units not linked by a chain have no stratigraphic order between them;
    * a loop in the recorded relations is impossible and has to be resolved by the excavator;
    * the sequence is relative only: it gives no dates, durations or phases.
  Toolkit convention (no published rule found): the longest-chain rank used for strat_level, strat_levels_in_group,
  the LATEST / EARLIEST / INTERMEDIATE / NONE labels, and the UNRESOLVED REFERENCE and ONE-SIDED RELATION checks.
  "adjoins" gives no order here. That never invents an order, but it discards information: Harris (p. 50) counts
  a deposit laid against a wall face as superimposed on it. Recorded elevations are not used to order or check
  anything (Harris pp. 22, 31, 61: a lower level is not necessarily earlier).
  Text in [brackets] after a locus number is the locus's own alternate number and is ignored.
"""
import re

ORDER_COLS = ("loci_above", "loci_below", "cut_by", "cuts_into")
OUT_COLS = ("strat_group", "strat_level", "strat_levels_in_group", "strat_position",
            "strat_relations", "strat_check", "strat_note")

_ALT = re.compile(r"\[[^\]]*\]")
_SPLIT = re.compile(r"[,;]| and ")


def applies(columns):
    """True when a table has the locus column and at least one ordering column."""
    cols = set(columns)
    return "locus" in cols and any(c in cols for c in ORDER_COLS)


_NORM = {}


def norm_id(text):
    """'50.0' -> '50'; spaces trimmed. A leading W or # is part of the locus name and is kept."""
    key = text if isinstance(text, str) else None
    if key is not None:
        hit = _NORM.get(key)
        if hit is not None:
            return hit
    t = str(text if text is not None else "").strip()
    out = "" if t.lower() in ("", "nan", "none", "n.a.", "-") else re.sub(r"\.0+$", "", t)
    if key is not None:
        if len(_NORM) > 200000:
            _NORM.clear()
        _NORM[key] = out
    return out


def parse_ids(text):
    """Locus names in a cell such as '#195 [#422], 75, W129'. Text in [brackets] is an alternate name
    written next to the locus and is dropped."""
    s = _ALT.sub("", str(text if text is not None else ""))
    return [i for i in (norm_id(p) for p in _SPLIT.split(s)) if i]


def _sccs(nodes, adj):
    """Strongly connected components (iterative Tarjan). Returns {node: component number}."""
    index, low, on, stack, comp, out = {}, {}, set(), [], {}, 0
    counter = 0
    for root in nodes:
        if root in index:
            continue
        work = [(root, iter(adj.get(root, ())))]
        index[root] = low[root] = counter
        counter += 1
        stack.append(root)
        on.add(root)
        while work:
            v, it = work[-1]
            advanced = False
            for w in it:
                if w not in index:
                    index[w] = low[w] = counter
                    counter += 1
                    stack.append(w)
                    on.add(w)
                    work.append((w, iter(adj.get(w, ()))))
                    advanced = True
                    break
                if w in on:
                    low[v] = min(low[v], index[w])
            if advanced:
                continue
            work.pop()
            if work:
                u = work[-1][0]
                low[u] = min(low[u], low[v])
            if low[v] == index[v]:
                while True:
                    w = stack.pop()
                    on.discard(w)
                    comp[w] = out
                    if w == v:
                        break
                out += 1
    return comp


CARD_COLS = ORDER_COLS + ("locus_alt", "locus_type", "locus_subtype", "unit", "phase", "area", "square", "date_opening", "date_closing",
                          "upper_level", "lower_level", "plan_image", "photo_image", "locus_description", "adjoins",
                          "equal_to", "contemporary_with", "struct_group")


CARD_MARKERS = ("locus_type", "locus_subtype", "locus_alt", "date_opening", "date_closing", "locus_description", "adjoins", "equal_to",
                "contemporary_with", "struct_group", "upper_level", "lower_level", "plan_image", "photo_image") + ORDER_COLS


def is_specimen_row(r):
    """A row of a merged-in table (bones, finds): it names a locus, has no basket number and none of the locus-card
    fields. Columns such as 'area' do not count, because other tables use them for their own meaning."""
    if not norm_id(r.get("locus")):
        return False
    if str(r.get("merged_from") or "").strip():      # a specimen row that was merged with its locus card on import
        return True
    return not norm_id(r.get("basket")) and \
        not any(str(r.get(c) or "").strip() for c in CARD_MARKERS)


_MEMO = {"on": False, "key": None, "val": None}


def memo(on=True):
    """Opt-in cache of locus_records for the one table a window is working on (a window turns it on, and calls
    forget() after every edit). Off by default, so tests and scripts that change rows in place always see fresh values."""
    _MEMO["on"] = bool(on)
    _MEMO["key"] = _MEMO["val"] = None


def forget():
    _MEMO["key"] = _MEMO["val"] = None


def locus_records(rows):
    if _MEMO["on"]:
        import time
        k, now = (id(rows), len(rows)), time.monotonic()
        if _MEMO["key"] == k and now - _MEMO.get("t", 0) < 2.0:      # idle for 2 s: look again, rows may have been edited
            _MEMO["t"] = now
            return _MEMO["val"]
        v = _locus_records(rows)
        _MEMO["key"], _MEMO["val"], _MEMO["t"] = k, v, time.monotonic()
        return v
    return _locus_records(rows)


def _locus_records(rows):
    """One record per locus. When other tables are merged in (bones, finds) several rows name the same locus and only
    some of them carry the locus-card fields, so the record is the row that has them, with any blank card field filled
    from the other rows of that locus. Rows are not changed. Returns {locus: record}."""
    by = {}
    for r in rows:
        lid = norm_id(r.get("locus"))
        if lid:
            by.setdefault(lid, []).append(r)
    out = {}
    for lid, rs in by.items():
        card = None
        for r in rs:
            if not str(r.get("merged_from") or "").strip() and \
                    any(str(r.get(c) or "").strip() for c in ("locus_type",) + ORDER_COLS):
                card = r
                break
        base = card if card is not None else rs[0]
        if card is None and is_specimen_row(base) and not norm_id(base.get("basket")):
            base = {"locus": base.get("locus")}      # a locus known only from merged specimens has no card data
        if len(rs) > 1:
            blank = [c for c in CARD_COLS if not str(base.get(c) or "").strip()]
            m = None
            for r in rs:
                if not blank:
                    break
                if r is base or is_specimen_row(r):
                    continue
                for c in list(blank):
                    v = r.get(c)
                    if str(v or "").strip():
                        if m is None:
                            m = dict(base)
                        m[c] = v
                        blank.remove(c)
            if m is not None:
                base = m
        out[lid] = base
    return out


def analyse(rows):
    """Compute the sequence for a table. Returns (per_locus, summary).
    per_locus maps locus name -> dict of the OUT_COLS values; summary holds counts for a status line."""
    loci = locus_records(rows)
    alias = {}
    for lid, r in loci.items():
        alt = norm_id(r.get("locus_alt"))
        if alt:
            alias.setdefault(alt, lid)

    def resolve(tok):
        if tok in loci:
            return tok
        return alias.get(tok)

    later = {}          # a -> {b}: a is later than b (a above b, or a cuts b)
    declared = {}       # (a, b) -> set of loci that wrote the relation (for the one-sided test)
    unresolved = {}     # locus -> [names not in the table]
    selfref = set()
    n_rel = {lid: 0 for lid in loci}

    def add(a, b, writer):
        if a == b:
            selfref.add(writer)
            return
        later.setdefault(a, set()).add(b)
        declared.setdefault((a, b), set()).add(writer)

    for lid, r in loci.items():
        for col in ORDER_COLS:
            for tok in parse_ids(r.get(col)):
                other = resolve(tok)
                if other is None:
                    unresolved.setdefault(lid, []).append(tok)
                    continue
                if other == lid:
                    selfref.add(lid)
                    continue
                if col == "loci_above" or col == "cut_by":
                    add(other, lid, lid)        # other is above / cuts this locus: later than it
                else:
                    add(lid, other, lid)        # this locus is above / cuts the other
                n_rel[lid] += 1
                n_rel[other] += 1

    nodes = list(loci)
    comp = _sccs(nodes, later)
    members = {}
    for n, c in comp.items():
        members.setdefault(c, []).append(n)
    in_cycle = {n for c, m in members.items() if len(m) > 1 for n in m}

    # level = longest chain of "later than" above the locus, on the graph with each cycle merged
    cadj, indeg = {}, {c: 0 for c in members}
    for a, bs in later.items():
        for b in bs:
            ca, cb = comp[a], comp[b]
            if ca != cb and cb not in cadj.setdefault(ca, set()):
                cadj[ca].add(cb)
                indeg[cb] += 1
    level = {c: 1 for c in members}
    ready = [c for c, d in indeg.items() if d == 0]
    while ready:
        c = ready.pop()
        for d in cadj.get(c, ()):
            level[d] = max(level[d], level[c] + 1)
            indeg[d] -= 1
            if indeg[d] == 0:
                ready.append(d)

    # groups = sets of loci joined by any ordering relation (either direction)
    parent = {n: n for n in nodes}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, bs in later.items():
        for b in bs:
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[ra] = rb
    gmembers = {}
    for n in nodes:
        gmembers.setdefault(find(n), []).append(n)
    big_first = sorted((g for g, m in gmembers.items() if len(m) > 1), key=lambda g: -len(gmembers[g]))
    gname = {g: f"S{i + 1:03d}" for i, g in enumerate(big_first)}

    has_up = {n for bs in later.values() for n in bs}
    has_down = set(later)

    # one-sided: A says "B is below me" but B never says "A is above me" (or the other way round).
    # Only meaningful when the other locus is in the table and writes any above/below at all.
    wrote_order = {lid for lid, r in loci.items()
                   if any(parse_ids(r.get(c)) for c in ("loci_above", "loci_below"))}
    onesided = {}
    for (a, b), writers in declared.items():
        for w in writers:
            other = b if w == a else a
            if other in wrote_order and other not in writers:
                onesided.setdefault(w, set()).add(other)

    per = {}
    for lid in loci:
        c = comp[lid]
        g = find(lid)
        in_group = len(gmembers[g]) > 1
        up, down = lid in has_up, lid in has_down
        if not in_group:
            pos = "NONE"
        elif not up:
            pos = "LATEST"
        elif not down:
            pos = "EARLIEST"
        else:
            pos = "INTERMEDIATE"
        check, note = "OK", ""
        if lid in in_cycle:
            check = "CYCLE"
            note = "in a loop with " + ", ".join(sorted(m for m in members[c] if m != lid)[:8])
        elif lid in selfref:
            check, note = "SELF-REFERENCE", "names itself"
        elif lid in unresolved:
            check = "UNRESOLVED REFERENCE"
            note = "not in table: " + ", ".join(unresolved[lid][:8])
        elif lid in onesided:
            check = "ONE-SIDED RELATION"
            note = "other side does not list it: " + ", ".join(sorted(onesided[lid])[:8])
        if lid in in_cycle:                 # a loop cannot be ranked: the excavator has to resolve it first
            pos = "UNDETERMINED"
        per[lid] = {
            "strat_group": gname.get(g, ""),
            "strat_level": str(level[c]) if in_group and lid not in in_cycle else "",
            "strat_levels_in_group": str(max(level[comp[m]] for m in gmembers[g])) if in_group else "",
            "strat_position": pos,
            "strat_relations": str(n_rel[lid]),
            "strat_check": check,
            "strat_note": note,
        }

    checks = {}
    for v in per.values():
        checks[v["strat_check"]] = checks.get(v["strat_check"], 0) + 1
    summary = {
        "loci": len(loci),
        "groups": len(big_first),
        "largest_group": len(gmembers[big_first[0]]) if big_first else 0,
        "unordered": sum(1 for v in per.values() if v["strat_position"] == "NONE"),
        "undetermined": sum(1 for v in per.values() if v["strat_position"] == "UNDETERMINED"),
        "checks": checks,
    }
    return per, summary


def annotate_rows(rows):
    """Add the OUT_COLS to every row (in place). Rows without a locus get none. Returns the summary."""
    per, summary = analyse(rows)
    for r in rows:
        v = per.get(norm_id(r.get("locus")))
        if v:
            r.update(v)
    return summary


def updates_for(rows):
    """For rows already in the hub: [(row_index, {column: value})] and the summary, without touching rows."""
    per, summary = analyse(rows)
    ups = []
    for i, r in enumerate(rows):
        v = per.get(norm_id(r.get("locus")))
        if v:
            ups.append((i, dict(v)))
    return ups, summary


def status_text(s):
    """One short line for the status bar."""
    bad = {k: n for k, n in s["checks"].items() if k != "OK"}
    txt = (f"stratigraphy: {s['loci']} loci in {s['groups']} groups (largest {s['largest_group']}), "
           f"{s['unordered']} without any above/below/cut relation")
    if bad:
        txt += "; to check: " + ", ".join(f"{n} {k.lower()}" for k, n in sorted(bad.items(), key=lambda kv: -kv[1]))
    return txt
