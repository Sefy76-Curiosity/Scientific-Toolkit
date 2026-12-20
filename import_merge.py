"""
import_merge.py - merge engine for "smart import" (pure logic, no UI, stdlib only).

Compare an incoming table (already normalized: column names / units standardized)
with the rows already in the DataHub and sort every incoming row into:

    identical  - same content as an existing row (nothing to do)
    matched    - same key as an existing row, different content (fill / conflicts)
    new        - no counterpart
    ambiguous  - key not unique in the existing data, or duplicated inside the incoming data

Nothing is fuzzy-matched and nothing is merged on an auto-generated Sample_ID
(pattern ``auto_id_re``, default ``SAMPLE_0001``-style).

Comparison rules (stored values are never altered):
  * empty = None, '' , whitespace-only, NaN or a missing column
  * text: strip + casefold (Hebrew/Arabic have no case, so they compare exactly)
  * numbers: int/float or numeric strings ("1.00"); equal within ``numeric_tol``
    (relative and absolute).  Strings with a leading zero ("007") stay text.
  * an incoming row that only repeats (a subset of) what the existing row has is "identical"
  * columns 'Contributions' (provenance) and auto-generated Sample_IDs are ignored

Memory: the Planner is fed chunk by chunk and keeps per incoming row only small
tuples (ints) plus, for new/ambiguous rows, the row itself; identical rows cost
one tuple.  Duplicate-key detection keeps one 64-bit hash per key.
Use keep_rows='all' only for files that fit in RAM (needed for decision 'add'
on identical / matched rows).
"""

import math
import os
import re
from dataclasses import dataclass, field
from datetime import date

DEFAULT_AUTO_ID_RE = r'^SAMPLE_\d+$'
PROVENANCE_COL = 'Contributions'
ID_COL = 'Sample_ID'

_NUM_RE = re.compile(r'^[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?$')
_LEADING_ZERO_RE = re.compile(r'^[+-]?0\d')


# --------------------------------------------------------------------------- normalization

def _make_norm(numeric_tol):
    """Return norm(v) -> None (empty) | float | str  (comparison form only)."""
    isfinite = math.isfinite
    num_match = _NUM_RE.match
    lead0 = _LEADING_ZERO_RE.match

    def norm(v):
        if v is None:
            return None
        t = type(v)
        if t is str:
            s = v.strip()
            if not s:
                return None
            c = s[0]
            if (c.isdigit() or c in '+-.') and num_match(s) and not lead0(s):
                try:
                    f = float(s)
                except ValueError:
                    return s.casefold()
                return f + 0.0 if isfinite(f) else s.casefold()
            return s.casefold()
        if t is float:
            return v + 0.0 if isfinite(v) else None
        if t is int:
            return float(v)
        if t is bool:
            return 'true' if v else 'false'
        try:                                   # numpy scalars etc.
            f = float(v)
            return f + 0.0 if isfinite(f) else None
        except (TypeError, ValueError):
            s = str(v).strip()
            return s.casefold() if s else None
    return norm


def _digits_for(tol):
    try:
        d = int(math.ceil(-math.log10(tol))) if tol > 0 else 15
    except ValueError:
        d = 15
    return max(1, min(15, d))


def _make_quant(digits):
    fmt = '.%dg' % digits

    def quant(x):
        if type(x) is float:
            return float(format(x, fmt)) + 0.0
        return x
    return quant


# --------------------------------------------------------------------------- data classes

@dataclass
class KeyCandidate:
    cols: tuple
    uniqueness: float
    overlap_rows: int
    note: str = ''


@dataclass
class Match:
    incoming_i: int
    existing_i: int
    fill: dict = field(default_factory=dict)        # {col: incoming value}
    conflicts: dict = field(default_factory=dict)   # {col: (existing value, incoming value)}
    same_cols: int = 0


@dataclass
class Plan:
    key_cols: tuple = None
    n_incoming: int = 0
    n_existing: int = 0
    identical: list = field(default_factory=list)   # [(incoming_i, existing_i)]
    matched: list = field(default_factory=list)     # [Match]
    new: list = field(default_factory=list)         # [(incoming_i, row_dict)]
    ambiguous: list = field(default_factory=list)   # [(incoming_i, reason, [existing_i])]
    ambiguous_rows: dict = field(default_factory=dict)   # incoming_i -> row dict or None (not retained)
    kept_rows: dict = field(default_factory=dict)   # keep_rows='all': incoming_i -> row for identical/matched
    auto_id_re: str = DEFAULT_AUTO_ID_RE
    fallback_rows: int = 0     # rows compared by full-content fingerprint (no usable key)

    def stats(self):
        m = self.matched
        with_conf = sum(1 for x in m if x.conflicts)
        return {
            'incoming': self.n_incoming,
            'identical': len(self.identical),
            'matched': len(m),
            'matched_gain_columns': sum(1 for x in m if x.fill and not x.conflicts),
            'matched_with_conflicts': with_conf,
            'conflict_cells': sum(len(x.conflicts) for x in m),
            'fill_cells': sum(len(x.fill) for x in m),
            'new': len(self.new),
            'ambiguous': len(self.ambiguous),
            'fingerprint_rows': self.fallback_rows,
        }


@dataclass
class Result:
    added: int = 0
    skipped: int = 0
    merged: int = 0
    overwritten: int = 0
    conflicts_taken: int = 0
    label: str = ''
    notes: list = field(default_factory=list)


def describe_plan(plan):
    """One-line summary for the UI."""
    s = plan.stats()
    parts = []
    if s['identical']:
        parts.append('%d identical' % s['identical'])
    if s['matched']:
        bits = []
        if s['matched_gain_columns']:
            bits.append('%d gain columns' % s['matched_gain_columns'])
        if s['matched_with_conflicts']:
            bits.append('%d with conflicts' % s['matched_with_conflicts'])
        parts.append('%d match existing%s' % (s['matched'], ' (%s)' % ', '.join(bits) if bits else ''))
    if s['new']:
        parts.append('%d new' % s['new'])
    if s['ambiguous']:
        parts.append('%d ambiguous' % s['ambiguous'])
    return ' - '.join(parts) if parts else 'nothing to import'


# --------------------------------------------------------------------------- helpers

def _is_auto(v, auto_re):
    return type(v) is str and bool(auto_re.match(v.strip()))


def _key_tuple(row, cols, norm, quant, auto_re):
    """Normalized key tuple, or None when unusable (empty part / auto Sample_ID)."""
    out = []
    for c in cols:
        v = row.get(c)
        if c == ID_COL and _is_auto(v, auto_re):
            return None
        n = norm(v)
        if n is None:
            return None
        out.append(quant(n))
    return tuple(out)


def _content_items(row, norm, quant, auto_re):
    """[(col, normalized value)] of non-empty, non-ignored cells."""
    items = []
    for c, v in row.items():
        if c == PROVENANCE_COL:
            continue
        if c == ID_COL and _is_auto(v, auto_re):
            continue
        n = norm(v)
        if n is not None:
            items.append((c, quant(n)))
    return items


def _fingerprint(row, norm, quant, auto_re):
    """64-bit hash of the normalized content (None if the row has no content)."""
    items = _content_items(row, norm, quant, auto_re)
    if not items:
        return None
    return hash(('fp', frozenset(items)))


def build_key_index(existing_rows, key_cols, numeric_tol=1e-9, auto_id_re=DEFAULT_AUTO_ID_RE):
    """{hash(key tuple): [existing row index]} - build once and pass as existing_index."""
    norm = _make_norm(numeric_tol)
    quant = _make_quant(_digits_for(numeric_tol))
    auto_re = re.compile(auto_id_re)
    cols = tuple(key_cols)
    idx = {}
    for i, r in enumerate(existing_rows):
        k = _key_tuple(r, cols, norm, quant, auto_re)
        if k is not None:
            idx.setdefault(hash(k), []).append(i)
    return idx


# --------------------------------------------------------------------------- Planner

class Planner:
    def __init__(self, existing_rows, key_cols=None, numeric_tol=1e-9,
                 auto_id_re=DEFAULT_AUTO_ID_RE, existing_index=None, keep_rows='new'):
        if keep_rows not in ('new', 'all'):
            raise ValueError("keep_rows must be 'new' or 'all'")
        self.existing = existing_rows
        self.key_cols = tuple(key_cols) if key_cols else (ID_COL,)
        self.explicit_key = bool(key_cols)
        self.tol = numeric_tol
        self.auto_id_re = auto_id_re
        self._auto = re.compile(auto_id_re)
        self._norm = _make_norm(numeric_tol)
        self._quant = _make_quant(_digits_for(numeric_tol))
        self._kidx = existing_index
        self._fidx = None
        self.keep_all = keep_rows == 'all'
        self._seen = {}        # key/fingerprint hash -> first incoming_i
        self._dup_first = set()
        self._n = 0
        self._plan = Plan(key_cols=self.key_cols, n_existing=len(existing_rows), auto_id_re=auto_id_re)
        self._finished = False

    # lazily built existing indexes -------------------------------------------------
    def _key_index(self):
        if self._kidx is None:
            self._kidx = build_key_index(self.existing, self.key_cols, self.tol, self.auto_id_re)
        return self._kidx

    def _fp_index(self):
        if self._fidx is None:
            idx = {}
            norm, quant, auto = self._norm, self._quant, self._auto
            for i, r in enumerate(self.existing):
                h = _fingerprint(r, norm, quant, auto)
                if h is not None:
                    idx.setdefault(h, []).append(i)
            self._fidx = idx
        return self._fidx

    # comparison --------------------------------------------------------------------
    def _compare(self, row, ex):
        norm, tol, auto = self._norm, self.tol, self._auto
        fill, conflicts, same = {}, {}, 0
        isclose = math.isclose
        for c, v in row.items():
            if c == PROVENANCE_COL:
                continue
            a = norm(v)
            if a is None:
                continue
            if c == ID_COL and _is_auto(v, auto):
                continue
            ev = ex.get(c)
            if c == ID_COL and _is_auto(ev, auto):
                ev_n = None
            else:
                ev_n = norm(ev)
            if ev_n is None:
                fill[c] = v
            elif type(a) is float and type(ev_n) is float:
                if a == ev_n or isclose(a, ev_n, rel_tol=tol, abs_tol=tol):
                    same += 1
                else:
                    conflicts[c] = (ev, v)
            elif a == ev_n:
                same += 1
            else:
                conflicts[c] = (ev, v)
        return fill, conflicts, same

    # feeding -----------------------------------------------------------------------
    def feed(self, chunk_rows):
        if self._finished:
            raise RuntimeError('Planner already finished')
        plan = self._plan
        norm, quant, auto = self._norm, self._quant, self._auto
        cols = self.key_cols
        existing = self.existing
        kidx = self._key_index()
        seen = self._seen
        keep_all = self.keep_all
        i = self._n
        for row in chunk_rows:
            k = _key_tuple(row, cols, norm, quant, auto)
            if k is not None:
                h = hash(k)
                first = seen.get(h)
                if first is not None:
                    self._dup_first.add(first)
                    plan.ambiguous.append((i, 'key appears more than once in the incoming data',
                                           list(kidx.get(h, ()))))
                    plan.ambiguous_rows[i] = row
                    i += 1
                    continue
                seen[h] = i
                ex_list = kidx.get(h)
                if not ex_list:
                    plan.new.append((i, row))
                elif len(ex_list) > 1:
                    plan.ambiguous.append((i, 'key matches %d existing rows' % len(ex_list), list(ex_list)))
                    plan.ambiguous_rows[i] = row
                    # also protect against later duplicates re-using this first row
                    self._dup_first.add(i)
                else:
                    ei = ex_list[0]
                    fill, conflicts, same = self._compare(row, existing[ei])
                    if not fill and not conflicts:
                        plan.identical.append((i, ei))
                        if keep_all:
                            plan.kept_rows[i] = row
                    else:
                        plan.matched.append(Match(i, ei, fill, conflicts, same))
                        if keep_all:
                            plan.kept_rows[i] = row
            else:
                # no usable key -> full-content fingerprint, identical-or-new only
                plan.fallback_rows += 1
                fp = _fingerprint(row, norm, quant, auto)
                if fp is None:
                    plan.new.append((i, row))     # empty row: nothing to compare with
                else:
                    first = seen.get(fp)
                    if first is not None:
                        self._dup_first.add(first)
                        plan.ambiguous.append((i, 'identical row appears more than once in the incoming data',
                                               list(self._fp_index().get(fp, ()))))
                        plan.ambiguous_rows[i] = row
                    else:
                        seen[fp] = i
                        hits = self._fp_index().get(fp)
                        if hits:
                            plan.identical.append((i, hits[0]))
                            if keep_all:
                                plan.kept_rows[i] = row
                        else:
                            plan.new.append((i, row))
            i += 1
        self._n = i

    def finish(self):
        plan = self._plan
        if not self._finished:
            self._finished = True
            plan.n_incoming = self._n
            dup = self._dup_first
            if dup:
                self._demote(plan, dup)
            self._seen = {}
        return plan

    def _demote(self, plan, dup):
        """First occurrences of duplicated keys become ambiguous too."""
        existing_ambig = {a[0] for a in plan.ambiguous}
        kidx = self._kidx or {}
        moved = []
        new_keep = []
        for i, row in plan.new:
            if i in dup:
                moved.append((i, 'key appears more than once in the incoming data', []))
                plan.ambiguous_rows[i] = row
            else:
                new_keep.append((i, row))
        plan.new = new_keep
        ident_keep = []
        for i, ei in plan.identical:
            if i in dup:
                moved.append((i, 'key appears more than once in the incoming data', [ei]))
                plan.ambiguous_rows[i] = plan.kept_rows.pop(i, None)
            else:
                ident_keep.append((i, ei))
        plan.identical = ident_keep
        match_keep = []
        for m in plan.matched:
            if m.incoming_i in dup:
                moved.append((m.incoming_i, 'key appears more than once in the incoming data', [m.existing_i]))
                plan.ambiguous_rows[m.incoming_i] = plan.kept_rows.pop(m.incoming_i, None)
            else:
                match_keep.append(m)
        plan.matched = match_keep
        moved = [t for t in moved if t[0] not in existing_ambig]
        plan.ambiguous.extend(moved)
        plan.ambiguous.sort(key=lambda t: t[0])


# --------------------------------------------------------------------------- suggest_keys

def suggest_keys(existing_rows, incoming_rows, auto_id_re=DEFAULT_AUTO_ID_RE, numeric_tol=1e-9,
                 max_combo_cols=8, limit=8):
    """Rank candidate key columns (or pairs) present in both tables."""
    norm = _make_norm(numeric_tol)
    quant = _make_quant(_digits_for(numeric_tol))
    auto = re.compile(auto_id_re)
    n_in = len(incoming_rows)
    if not n_in or not existing_rows:
        return []

    def colvals(rows, c):
        out = []
        for r in rows:
            v = r.get(c)
            if c == ID_COL and _is_auto(v, auto):
                out.append(None)
                continue
            n = norm(v)
            out.append(None if n is None else quant(n))
        return out

    ex_cols, in_cols = set(), set()
    for r in existing_rows:
        ex_cols.update(r.keys())
    for r in incoming_rows:
        in_cols.update(r.keys())
    common = [c for c in in_cols & ex_cols if c != PROVENANCE_COL]

    infos = {}
    for c in common:
        iv = colvals(incoming_rows, c)
        filled = [v for v in iv if v is not None]
        if len(filled) < 0.5 * n_in:
            continue
        ev = set(v for v in colvals(existing_rows, c) if v is not None)
        distinct = len(set(filled))
        overlap = sum(1 for v in iv if v is not None and v in ev)
        fracs = sum(1 for v in filled if type(v) is float and v != int(v)) if filled else 0
        infos[c] = (iv, distinct / len(filled) * (len(filled) / n_in), overlap, fracs / len(filled), len(filled))

    cands = []

    def note_for(c, info):
        bits = []
        if info[4] < n_in:
            bits.append('%d empty' % (n_in - info[4]))
        if info[3] > 0.5:
            bits.append('looks like a measurement, not an identifier')
        return '; '.join(bits)

    for c, info in infos.items():
        if info[2] <= 0:
            continue
        cands.append(KeyCandidate((c,), round(info[1], 4), info[2], note_for(c, info)))

    best_single = max((k.uniqueness for k in cands), default=0)
    if best_single < 0.999:
        pool = sorted((c for c in infos if infos[c][3] <= 0.5 and infos[c][2] > 0),
                      key=lambda c: -infos[c][1])[:max_combo_cols]
        ex_tuples_cache = {}
        for a in range(len(pool)):
            for b in range(a + 1, len(pool)):
                ca, cb = pool[a], pool[b]
                ia, ib = infos[ca][0], infos[cb][0]
                combo = [(x, y) for x, y in zip(ia, ib) if x is not None and y is not None]
                if len(combo) < 0.5 * n_in:
                    continue
                uni = len(set(combo)) / n_in
                if uni < 0.9:
                    continue
                exs = set()
                for r_a, r_b in zip(colvals(existing_rows, ca), colvals(existing_rows, cb)):
                    if r_a is not None and r_b is not None:
                        exs.add((r_a, r_b))
                ov = sum(1 for t in combo if t in exs)
                if ov > 0:
                    cands.append(KeyCandidate((ca, cb), round(uni, 4), ov, 'combination of two columns'))

    def rank(k):
        real_id = k.cols == (ID_COL,)
        usable = k.uniqueness >= 0.99
        meas = 'measurement' in k.note
        return (not real_id, not usable, meas, len(k.cols), -k.overlap_rows, -k.uniqueness)

    cands.sort(key=rank)
    for k in cands:
        if k.cols == (ID_COL,) and not k.note:
            k.note = 'real Sample_ID (auto-generated IDs ignored)'
    return cands[:limit]


# --------------------------------------------------------------------------- apply

def _short(v, n=40):
    s = str(v)
    return s if len(s) <= n else s[:n - 1] + '...'


def apply_plan(hub, plan, decisions=None, source=None, today=None, provenance='merges'):
    """Apply a Plan to the hub in ONE operation (one undo step). See module docstring.

    provenance: 'merges' (default) | 'all' (also new rows) | 'off'.
    """
    d = {'identical': 'skip', 'matched': 'merge', 'conflicts': 'keep', 'conflict_overrides': {},
         'new': 'add', 'ambiguous': 'skip'}
    d.update(decisions or {})
    for key, ok in (('identical', ('skip', 'overwrite', 'add')), ('matched', ('merge', 'add', 'skip')),
                    ('conflicts', ('keep', 'take')), ('new', ('add', 'skip')), ('ambiguous', ('skip', 'add'))):
        if d[key] not in ok:
            raise ValueError('decision %r: %r not in %r' % (key, d[key], ok))
    if provenance not in ('merges', 'all', 'off'):
        raise ValueError("provenance must be 'merges', 'all' or 'off'")
    if len(hub.samples) != plan.n_existing:
        raise ValueError('the data changed since the plan was made (%d rows then, %d now); plan again'
                         % (plan.n_existing, len(hub.samples)))
    if d['identical'] == 'add' and plan.identical and any(i not in plan.kept_rows for i, _ in plan.identical):
        raise ValueError("decision identical='add' needs Planner(keep_rows='all')")
    if d['matched'] == 'add' and plan.matched and any(m.incoming_i not in plan.kept_rows for m in plan.matched):
        raise ValueError("decision matched='add' needs Planner(keep_rows='all')")

    src = os.path.basename(str(source)) if source else 'import'
    stamp = str(today) if today else date.today().isoformat()
    auto_re = re.compile(plan.auto_id_re)
    res = Result()
    updates, new_rows = [], []
    overrides = d['conflict_overrides'] or {}

    # merges ----------------------------------------------------------------------
    for m in plan.matched:
        if d['matched'] == 'skip':
            res.skipped += 1
            continue
        if d['matched'] == 'add':
            new_rows.append(dict(plan.kept_rows[m.incoming_i]))
            continue
        upd = dict(m.fill)
        taken = []
        for c, (old, new) in m.conflicts.items():
            choice = overrides.get((m.incoming_i, c), d['conflicts'])
            if choice == 'take':
                upd[c] = new
                taken.append((c, old))
        if not upd:
            res.skipped += 1
            continue
        if provenance != 'off':
            parts = []
            if m.fill:
                parts.append('+' + ','.join(m.fill))
            for c, old in taken:
                parts.append("%s was '%s'" % (c, _short(old)))
            entry = '%s %s: %s' % (src, stamp, '; '.join(parts))
            prev = hub.samples[m.existing_i].get(PROVENANCE_COL)
            prev = '' if prev is None else str(prev).strip()
            upd[PROVENANCE_COL] = prev + ' | ' + entry if prev else entry
        updates.append((m.existing_i, upd))
        if taken:
            res.overwritten += 1
            res.conflicts_taken += len(taken)
        else:
            res.merged += 1

    # identical ---------------------------------------------------------------------
    if d['identical'] == 'add':
        for i, _ei in plan.identical:
            new_rows.append(dict(plan.kept_rows[i]))
    else:
        res.skipped += len(plan.identical)   # 'overwrite': contents are equal, nothing to write

    # new / ambiguous ----------------------------------------------------------------
    if d['new'] == 'add':
        for _i, row in plan.new:
            r = dict(row)
            if provenance == 'all':
                r[PROVENANCE_COL] = '%s %s: added' % (src, stamp)
            new_rows.append(r)
    else:
        res.skipped += len(plan.new)
    if d['ambiguous'] == 'add':
        lost = 0
        for i, _reason, _ex in plan.ambiguous:
            row = plan.ambiguous_rows.get(i)
            if row is None:
                lost += 1
            else:
                new_rows.append(dict(row))
        if lost:
            res.skipped += lost
            res.notes.append('%d ambiguous rows could not be added (their data was not retained; '
                             "use Planner(keep_rows='all'))" % lost)
    else:
        res.skipped += len(plan.ambiguous)

    # never let an incoming auto-ID collide with an existing/other ID
    used = set(getattr(hub, 'id_to_index', {}) or ())
    for r in new_rows:
        sid = r.get(ID_COL)
        if sid is None:
            continue
        if _is_auto(sid, auto_re) and sid in used:
            del r[ID_COL]            # hub assigns a fresh, collision-free auto ID
        else:
            used.add(sid)
    res.added = len(new_rows)

    bits = []
    if res.added:
        bits.append('%d added' % res.added)
    if res.merged:
        bits.append('%d merged' % res.merged)
    if res.overwritten:
        bits.append('%d overwritten' % res.overwritten)
    res.label = 'Import %s: %s' % (src, ', '.join(bits) if bits else 'nothing changed')

    if updates or new_rows:
        with hub.operation(res.label):
            hub.merge_rows(updates, new_rows, label=res.label)
    return res
