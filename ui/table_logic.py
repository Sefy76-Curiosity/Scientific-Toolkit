"""
table_logic.py - pure (no tkinter) view logic of the main data table.

A "view" is the list of data-row indexes the table shows: rows that match the search text and the
classification filter, in the order given by the active sort.  Everything is index based - no per-row
tuples are built - and the expensive parts are cached so that a refresh costs O(page) when nothing
changed:

  * sort order     list of ints for (column, reverse)          cached, kept up to date on append / cell edit
  * search match   bytearray(n) of 0/1 per query                cached (last few), narrowed from a cached
                                                                shorter query, kept up to date on append / edit
  * view           range(n) | list of ints                      cached per (order, query)

Invalidation (always conservative): any event the logic does not understand, any row-count / hub-stamp
change it was not told about, and every external center._refresh() drops all caches.

Sort rule (shared with CenterPanel._get_sort_value): numbers first, then text (case-insensitive), then
empty / missing, in BOTH directions; 'reverse' only flips inside the numbers and inside the text.
Text that merely parses as nan / inf is text; a native NaN counts as empty.

Search rule (unchanged): the query is lower-cased and stripped by the caller; a row matches when
query in str(value).lower() for any value that is not None.

Not thread safe for concurrent writers, but a build running in a worker thread never stores its result
if an event invalidated the caches meanwhile (generation counter) - the caller then simply refreshes again.
"""

import threading
from bisect import bisect_left
from collections import OrderedDict
from itertools import compress

_INF = float('inf')


# --------------------------------------------------------------------------- sort key
def sort_key(row, col):
    """(group, value): group 0 number, 1 text, 2 empty."""
    if row is None:
        return (2, '')
    v = row.get(col, '')
    if v is None or v == '':
        return (2, '')
    return _classify(v)


def _classify(v):
    if isinstance(v, (int, float)):
        if v != v:                       # native NaN: nothing sensible to compare
            return (2, '')
        return (0, v)
    try:
        f = float(v)
    except (ValueError, TypeError):
        return (1, str(v).lower())
    if f != f or f == _INF or f == -_INF:      # 'nan' / 'inf' typed as text stay text
        return (1, str(v).lower())
    return (0, f)


def _precedes(ka, ia, kb, ib, rev):
    """True when (key a, index a) must come before (key b, index b) in a valid order."""
    if ka[0] != kb[0]:
        return ka[0] < kb[0]
    if ka[0] != 2:
        va, vb = ka[1], kb[1]
        if va != vb:
            return (va > vb) if rev else (va < vb)
    return ia < ib


def build_order(samples, col, rev, indices=None):
    """Indexes (all rows, or `indices`) sorted: numbers, text, empties; stable (ties keep index order)."""
    nums, nkeys, txt, tkeys, emp = [], [], [], [], []
    it = range(len(samples)) if indices is None else indices
    for i in it:
        row = samples[i]
        if row is None:
            emp.append(i)
            continue
        v = row.get(col, '')
        if v is None or v == '':
            emp.append(i)
            continue
        t = type(v)
        if t is int or t is float:
            if v != v:
                emp.append(i)
            else:
                nums.append(i)
                nkeys.append(v)
            continue
        g, k = _classify(v)
        if g == 0:
            nums.append(i)
            nkeys.append(k)
        elif g == 1:
            txt.append(i)
            tkeys.append(k)
        else:
            emp.append(i)
    out = []
    if nums:
        o = sorted(range(len(nums)), key=nkeys.__getitem__, reverse=rev)
        out.extend([nums[j] for j in o])
    if txt:
        o = sorted(range(len(txt)), key=tkeys.__getitem__, reverse=rev)
        out.extend([txt[j] for j in o])
    out.extend(emp)
    return out


# --------------------------------------------------------------------------- search / class
def row_matches(row, q):
    if row is None:
        return False
    for v in row.values():
        if v is None:
            continue
        if type(v) is not str:
            v = str(v)
        if q in v.lower():
            return True
    return False


def class_of(idx, row, results):
    cls = ''
    if idx < len(results) and results[idx]:
        cls = results[idx].get('classification', '')
    if not cls and row is not None:
        cls = (row.get('Auto_Classification') or row.get('Classification') or '')
    return cls


# --------------------------------------------------------------------------- view
class View:
    """Ordered sequence of row indexes. `seq` is a range or list; `natural` = ascending index order."""
    __slots__ = ('seq', 'total', 'natural', 'gen')

    def __init__(self, seq, natural, gen=0):
        self.seq = seq
        self.total = len(seq)
        self.natural = natural
        self.gen = gen

    def page(self, start, size):
        return list(self.seq[start:start + size])

    def position(self, idx):
        """Position of row idx in the view; ValueError if it is not shown."""
        seq = self.seq
        if isinstance(seq, range):
            if idx in seq:
                return idx - seq.start
            raise ValueError(idx)
        if self.natural:
            p = bisect_left(seq, idx)
            if p < len(seq) and seq[p] == idx:
                return p
            raise ValueError(idx)
        return seq.index(idx)

    def __len__(self):
        return self.total

    def __contains__(self, idx):
        try:
            self.position(idx)
            return True
        except ValueError:
            return False


class TableLogic:
    MAX_MATCH = 4
    MAX_ORDERS = 2
    MAX_VIEWS = 6

    def __init__(self):
        self._lock = threading.RLock()
        self.gen = 0
        self._n = None
        self._stamp = None
        self._matches = OrderedDict()     # query -> bytearray
        self._orders = OrderedDict()      # (col, rev) -> list
        self._views = OrderedDict()       # (okey, query) -> (ext_ref, View)
        self._cls = None                  # (key, results_ref, View)

    # ---- invalidation
    def invalidate(self):
        with self._lock:
            self.gen += 1
            self._matches.clear()
            self._orders.clear()
            self._views.clear()
            self._cls = None

    def _sync(self, n, stamp):
        if self._n is not None and (self._n != n or (
                stamp is not None and self._stamp is not None and stamp != self._stamp)):
            self.invalidate()
        self._n = n
        self._stamp = stamp

    # ---- observer events
    def on_event(self, event, args, samples, stamp=None):
        """Called by the table for every hub event, after the hub applied the change."""
        n = len(samples)
        with self._lock:
            self._cls = None
            old_n = self._n
            ok = old_n is not None
            if ok and event == 'samples_added' and len(args) >= 2 and args[1] > 0 \
                    and args[0] == old_n and n == args[0] + args[1]:
                self.gen += 1
                self._append(samples, old_n, n)
            elif ok and event == 'update' and len(args) >= 1 and isinstance(args[0], int) \
                    and old_n == n and 0 <= args[0] < n:
                self.gen += 1
                self._edit(samples, args[0])
            else:
                self.invalidate()
            self._n = n
            self._stamp = stamp

    def _append(self, samples, start, n):
        new_idx = range(start, n)
        for q, m in list(self._matches.items()):
            add = bytearray(n - start)
            for i in new_idx:
                if row_matches(samples[i], q):
                    add[i - start] = 1
            m.extend(add)
        merged = {}
        kcs = {}                                    # (col) -> {row: sort key} memo shared by all merges below
        for (col, rev), order in list(self._orders.items()):
            merged[(col, rev)] = self._orders[(col, rev)] = self._merge(
                samples, order, col, rev, build_order(samples, col, rev, new_idx), kcs.setdefault(col, {}))
        for key in list(self._views):
            okey, q = key
            ref, v = self._views[key]
            if okey is None:
                if isinstance(v.seq, range):
                    self._views[key] = (ref, View(range(n), True, self.gen))
                elif q in self._matches:
                    m = self._matches[q]
                    v.seq.extend([i for i in new_idx if m[i]])
                    v.total = len(v.seq)
                    v.gen = self.gen
                else:
                    del self._views[key]
            elif okey[0] == 'c' and (okey[1], okey[2]) in merged:
                col, rev = okey[1], okey[2]
                if not q:
                    self._views[key] = (ref, View(merged[(col, rev)], False, self.gen))
                elif q in self._matches:
                    m = self._matches[q]
                    sub = build_order(samples, col, rev, [i for i in new_idx if m[i]])
                    nv = View(self._merge(samples, v.seq, col, rev, sub, kcs.setdefault(col, {})), False, self.gen)
                    self._views[key] = (ref, nv)
                else:
                    del self._views[key]
            else:
                del self._views[key]

    @staticmethod
    def _insert_pos(samples, seq, col, rev, r, lo=0, kc=None):
        """Position where row r (any index; ties go after equal keys of smaller index) belongs in sorted seq."""
        kr = sort_key(samples[r], col)
        a, b = lo, len(seq)
        while a < b:
            mid = (a + b) // 2
            j = seq[mid]
            if kc is None:
                kj = sort_key(samples[j], col)
            else:                                   # memo: the same top-level probes repeat for every new row
                kj = kc.get(j)
                if kj is None:
                    kj = kc[j] = sort_key(samples[j], col)
            if _precedes(kr, r, kj, j, rev):
                b = mid
            else:
                a = mid + 1
        return a

    @classmethod
    def _merge(cls, samples, order, col, rev, new_sorted, kc=None):
        """Merge rows `new_sorted` (sorted, all with larger indexes than `order`) into the sorted `order`."""
        out, prev, lo = [], 0, 0
        for r in new_sorted:
            lo = cls._insert_pos(samples, order, col, rev, r, lo, kc)
            out.extend(order[prev:lo])
            out.append(r)
            prev = lo
        out.extend(order[prev:])
        return out

    def _edit(self, samples, i):
        row = samples[i]
        changed = set()
        for q, m in self._matches.items():
            new = 1 if row_matches(row, q) else 0
            if m[i] != new:
                m[i] = new
                changed.add(q)
        moved = set()
        for (col, rev), order in list(self._orders.items()):
            if not self._order_ok(samples, order, i, col, rev):
                # re-position the edited row inside the (shared, in place) order list
                del order[order.index(i)]
                order.insert(self._insert_pos(samples, order, col, rev, i), i)
                moved.add((col, rev))
        for key in list(self._views):
            okey, q = key
            ref, v = self._views[key]
            if okey is None:
                if q in changed and not isinstance(v.seq, range):
                    p = bisect_left(v.seq, i)
                    if self._matches[q][i]:
                        v.seq.insert(p, i)
                    elif p < len(v.seq) and v.seq[p] == i:
                        del v.seq[p]
                    v.total = len(v.seq)
                v.gen = self.gen
            elif okey[0] == 'c':
                col, rev = okey[1], okey[2]
                if (col, rev) not in self._orders:
                    del self._views[key]
                elif not q:
                    v.seq = self._orders[(col, rev)]       # the order itself (edited in place)
                    v.total = len(v.seq)
                    v.gen = self.gen
                elif q in changed or (col, rev) in moved:
                    m = self._matches.get(q)
                    if m is None:
                        del self._views[key]
                        continue
                    try:
                        del v.seq[v.seq.index(i)]
                    except ValueError:
                        pass
                    if m[i]:
                        v.seq.insert(self._insert_pos(samples, v.seq, col, rev, i), i)
                    v.total = len(v.seq)
                    v.gen = self.gen
                else:
                    v.gen = self.gen
            else:
                if q in changed:
                    del self._views[key]
                else:
                    v.gen = self.gen

    @staticmethod
    def _order_ok(samples, order, i, col, rev):
        try:
            p = order.index(i)
        except ValueError:
            return False
        k = sort_key(samples[i], col)
        if p > 0:
            j = order[p - 1]
            if not _precedes(sort_key(samples[j], col), j, k, i, rev):
                return False
        if p + 1 < len(order):
            j = order[p + 1]
            if not _precedes(k, i, sort_key(samples[j], col), j, rev):
                return False
        return True

    # ---- building blocks
    def order(self, samples, col, rev, stamp=None):
        """Full sorted index list for (col, rev); cached."""
        with self._lock:
            self._sync(len(samples), stamp)
            g0 = self.gen
            o = self._orders.get((col, rev))
        if o is not None:
            return o
        o = build_order(samples, col, rev)
        with self._lock:
            if self.gen == g0:
                self._orders[(col, rev)] = o
                while len(self._orders) > self.MAX_ORDERS:
                    self._orders.popitem(last=False)
        return o

    def peek_order(self, col, rev):
        return self._orders.get((col, rev))

    def match(self, samples, q, stamp=None):
        """bytearray(n): 1 where the row matches q (cached, narrowed from a cached substring query)."""
        n = len(samples)
        with self._lock:
            self._sync(n, stamp)
            g0 = self.gen
            m = self._matches.get(q)
            if m is not None:
                self._matches.move_to_end(q)
                return m
            base = None
            for p, pm in self._matches.items():
                if p and p in q and (base is None or len(p) > len(base[0])):
                    base = (p, pm)
            base_m = base[1] if base else None
        out = bytearray(n)
        cand = compress(range(n), base_m) if base_m is not None else range(n)
        for i in cand:
            row = samples[i]
            if row is None:
                continue
            for v in row.values():
                if v is None:
                    continue
                if type(v) is not str:
                    v = str(v)
                if q in v.lower():
                    out[i] = 1
                    break
        with self._lock:
            if self.gen == g0:
                self._matches[q] = out
                while len(self._matches) > self.MAX_MATCH:
                    self._matches.popitem(last=False)
        return out

    # ---- the view
    def view(self, samples, query='', class_filter='All', results=None, col=None, rev=False,
             ext_order=None, stamp=None, build=True):
        """The View for the given state.  build=False returns None instead of doing heavy work."""
        n = len(samples)
        results = results if results is not None else []
        with self._lock:
            self._sync(n, stamp)
            g0 = self.gen
        if col is not None:
            okey, ext = ('c', col, rev), None
        elif ext_order is not None and len(ext_order) == n:
            okey, ext = ('x', id(ext_order)), ext_order
        else:
            okey, ext = None, None
        vkey = (okey, query)
        with self._lock:
            hit = self._views.get(vkey)
            if hit is not None and hit[0] is ext:
                base = hit[1]
            else:
                base = None
        if base is None:
            order_ready = okey is None or okey[0] == 'x' or (okey[1], okey[2]) in self._orders
            if not build and not (order_ready and not query):
                return None                    # a list would have to be built: not "cached"
            order = None
            if okey is not None:
                order = ext if ext is not None else self.order(samples, col, rev, stamp)
            if query:
                m = self.match(samples, query, stamp)
                if order is None:
                    seq = list(compress(range(n), m))
                else:
                    seq = list(compress(order, map(m.__getitem__, order)))
                base = View(seq, order is None, g0)
            elif order is None:
                base = View(range(n), True, g0)
            else:
                base = View(order, False, g0)
            with self._lock:
                if self.gen == g0:
                    self._views[vkey] = (ext, base)
                    while len(self._views) > self.MAX_VIEWS:
                        self._views.popitem(last=False)
        if not class_filter or class_filter == 'All':
            return base
        ckey = (vkey, id(results), len(results), class_filter)
        with self._lock:
            c = self._cls
            if c is not None and c[0] == ckey and c[1] is results and c[3] == base.gen:
                return c[2]
        if not build:
            return None
        out = [i for i in base.seq
               if class_of(i, samples[i], results) == class_filter]
        v = View(out, base.natural, g0)
        with self._lock:
            if self.gen == g0:
                self._cls = (ckey, results, v, base.gen)
        return v
