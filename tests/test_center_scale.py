#!/usr/bin/env python3
"""
Scale + equivalence tests for the cached view index of the main data table
(ui/table_logic.py, used by ui/center_panel.py).  No tkinter needed (stubbed).

  1. equivalence: random tables x random search / class filter / sort / external order, and random hub
     mutation sequences (events: update, samples_added, samples_updated, deleted, cleared, undo), compared with a
     straightforward reference of the OLD filtering logic (copied from the old code) + an independent
     comparator-based reference of the sort rule.
  2. measurements at 100k and 1M rows (old vs new ms, peak memory), each in its own subprocess.

Run:  python3 -I tests/test_center_scale.py        (prints ALL OK; ~1-2 min)
"""
import gc
import json
import math
import os
import random
import subprocess
import sys
import time
from functools import cmp_to_key
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _p in (ROOT, HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from _stubs import import_with_stubs            # noqa: E402
from data_hub import DataHub                    # noqa: E402

(_cp,), _stubs = import_with_stubs('ui.center_panel')
CP = _cp.CenterPanel
from ui.table_logic import TableLogic          # noqa: E402


# =============================================================================== references
def old_filter_pass(samples, results, search, cf, order=None):
    """OLD _process_filtering (copied), applied to rows in `order` (old code: natural order only)."""
    out = []
    it = enumerate(samples) if order is None else ((i, samples[i]) for i in order)
    for idx, sample in it:
        if search:
            if not any(search in str(v).lower() for v in sample.values() if v is not None):
                continue
        if cf and cf != "All":
            cls = ''
            if idx < len(results) and results[idx]:
                cls = results[idx].get('classification', '')
            if not cls:
                cls = (sample.get('Auto_Classification') or sample.get('Classification') or '')
            if cls != cf:
                continue
        out.append(idx)
    return out


def old_sort_order(samples, col, rev):
    """OLD sort (copied: enumerate + key (0,num)/(1,'')/(2,text), reverse=rev) - only for timing."""
    def key(s):
        if s is None:
            return (1, "")
        v = s.get(col, "")
        if v == "" or v is None:
            return (1, "")
        try:
            if isinstance(v, (int, float)):
                return (0, v)
            return (0, float(v))
        except (ValueError, TypeError):
            return (2, str(v).lower())
    indexed = list(enumerate(samples))
    indexed.sort(key=lambda x: key(x[1]), reverse=rev)
    return [i for i, _ in indexed]


def ref_order(samples, col, rev):
    """Independent reference of the (new, intended) sort rule: numbers, text, empty; reverse inside groups;
    ties by index."""
    def kind(row):
        if row is None:
            return ('E', None)
        v = row.get(col, '')
        if v is None or v == '':
            return ('E', None)
        if isinstance(v, float) and math.isnan(v):
            return ('E', None)
        if isinstance(v, (int, float)):
            return ('N', v)
        try:
            f = float(v)
        except (ValueError, TypeError):
            return ('T', str(v).lower())
        if math.isnan(f) or math.isinf(f):
            return ('T', str(v).lower())
        return ('N', f)
    ks = [kind(r) for r in samples]
    rank = {'N': 0, 'T': 1, 'E': 2}

    def cmp(i, j):
        (ki, vi), (kj, vj) = ks[i], ks[j]
        if ki != kj:
            return rank[ki] - rank[kj]
        if ki != 'E' and vi != vj:
            c = -1 if vi < vj else 1
            return -c if rev else c
        return i - j
    return sorted(range(len(samples)), key=cmp_to_key(cmp))


def ref_view(samples, results, query, cf, col, rev, ext):
    n = len(samples)
    if col is not None:
        order = ref_order(samples, col, rev)
    elif ext is not None and len(ext) == n:
        order = list(ext)
    else:
        order = None
    return old_filter_pass(samples, results, query, cf, order)


# =============================================================================== data
WORDS = ['alpha', 'Beta', 'GAMMA', 'delta', 'kiwi', 'Apple', 'banana', 'cherry', 'שלום', 'עולם', 'אבגד',
         'Σίσυφος', 'ΑΣ', 'x1', '12ab', 'nan', 'inf', '-inf', '1e3', ' 7 ', '   ', 'Ünï', 'ß']


def rand_val(rng):
    r = rng.random()
    if r < 0.18:
        return rng.randint(-5, 50)
    if r < 0.30:
        return round(rng.uniform(-3, 40), 2)
    if r < 0.36:
        return str(rng.randint(0, 30))
    if r < 0.40:
        return rng.choice([float('nan'), float('inf'), -float('inf'), True, False, 0, 0.0])
    if r < 0.46:
        return ''
    if r < 0.52:
        return None
    return rng.choice(WORDS)


def rand_table(rng, n):
    cols = ['Sample_ID', 'a', 'b', 'c', 'Auto_Classification', 'Classification']
    rows = []
    for i in range(n):
        row = {'Sample_ID': f'S{i}'}
        for c in cols[1:4]:
            if rng.random() < 0.93:
                row[c] = rand_val(rng)
        if rng.random() < 0.4:
            row['Auto_Classification'] = rng.choice(['', 'X', 'Y', None])
        if rng.random() < 0.3:
            row['Classification'] = rng.choice(['X', 'Y', 'Z'])
        rows.append(row)
    return rows, cols


def rand_results(rng, n):
    return [rng.choice([None, {}, {'classification': 'X'}, {'classification': 'Z'}, {'classification': ''}])
            for _ in range(n + rng.choice([-3, 0, 5]) if n > 5 else n)]


QUERIES = ['', 'a', 'al', 'alp', 'k', 'ki', 'שלו', 'ש', 'σ', 'ας', '1', '12', '0.', 'nan', 'zzz', 'e', 'x1', '-1', ' ']
CFS = ['All', 'All', 'X', 'Y', 'Z', '']


# =============================================================================== panel helper
class Var:
    def __init__(self, v=''):
        self.v = v

    def get(self):
        return self.v

    def set(self, v):
        self.v = v


def make_panel(hub, results=None, page_size=50):
    cp = CP.__new__(CP)
    cp.col_filters = {}; cp.extra_sort = []; cp.hidden_columns = set()
    cp.app = SimpleNamespace(data_hub=hub, right=SimpleNamespace(classification_results=results or []))
    cp.search_var, cp.filter_var = Var(''), Var('All')
    cp.current_page, cp.page_size = 0, page_size
    cp.sort_column, cp.sort_reverse = None, False
    cp.sorted_indices = None
    cp._tl = TableLogic()
    cp._view_only = False
    cp._bg_again = False
    cp.frame = SimpleNamespace(after=lambda *a, **k: 'id', after_cancel=lambda *a: None)
    hub.register_observer(cp)
    return cp


def got_view(cp):
    v = cp._current_view()
    return list(v.seq), v.total


# =============================================================================== 1. equivalence
def test_equivalence_static(seed=1, scenarios=400):
    rng = random.Random(seed)
    for sc in range(scenarios):
        n = rng.choice([0, 1, 2, 7, 40, 150, 300])
        rows, cols = rand_table(rng, n)
        results = rand_results(rng, n)
        tl = TableLogic()
        for step in range(8):                           # several states on the same (cached) table
            q = rng.choice(QUERIES).lower().strip()
            cf = rng.choice(CFS)
            col = rng.choice([None, None, 'a', 'b', 'c', 'zzz', 'Sample_ID'])
            rev = rng.random() < 0.5
            ext = None
            if col is None and rng.random() < 0.3:
                ext = list(range(n))
                rng.shuffle(ext)
                if rng.random() < 0.2:
                    ext = ext[:-1]                      # wrong length: must be ignored
            want = ref_view(rows, results, q, cf, col, rev, ext)
            v = tl.view(rows, query=q, class_filter=cf, results=results, col=col, rev=rev, ext_order=ext)
            assert list(v.seq) == want, (sc, step, q, cf, col, rev)
            assert v.total == len(want)
            # page slices and positions
            for start in (0, 50, 1000):
                assert v.page(start, 50) == want[start:start + 50]
            for idx in rng.sample(range(n), min(n, 5)) if n else []:
                if idx in want:
                    assert v.position(idx) == want.index(idx)
                else:
                    assert idx not in v
            # a second call must be a cache hit with the same answer
            v2 = tl.view(rows, query=q, class_filter=cf, results=results, col=col, rev=rev, ext_order=ext)
            assert list(v2.seq) == want


def test_sort_rule_samples():
    rows = [{'c': x} for x in ['b', 10, '', 2, 'A', None, '3', 'שלום', 'a', 'nan', 'inf', float('nan'), 1e3]] + [{}]
    o = TableLogic().order(rows, 'c', False)
    assert o == ref_order(rows, 'c', False)
    o = TableLogic().order(rows, 'c', True)
    assert o == ref_order(rows, 'c', True)
    # empties last in both directions, numbers before text in both directions
    for rev in (False, True):
        kinds = [('E' if (rows[i].get('c', '') in ('', None) or rows[i].get('c') != rows[i].get('c'))
                  else 'N' if isinstance(rows[i]['c'], (int, float)) or rows[i]['c'] == '3' else 'T')
                 for i in TableLogic().order(rows, 'c', rev)]
        s = ''.join(kinds)
        assert s == ''.join(sorted(s, key=lambda k: 'NTE'.index(k))), s


def test_equivalence_events(seed=2, scenarios=60):
    """Random hub mutation sequences; the cached view must equal the reference after EVERY event, and the
    incremental paths (update / append) must not throw the caches away."""
    rng = random.Random(seed)
    kept_after_update = kept_after_append = 0
    for sc in range(scenarios):
        n = rng.choice([5, 30, 120, 260])
        rows, cols = rand_table(rng, n)
        hub = DataHub()
        hub.history_enabled = True
        hub.add_samples(rows)
        results = rand_results(rng, n)
        cp = make_panel(hub, results)
        state = dict(q=rng.choice(['', 'a', 'al', 'ki']), cf=rng.choice(['All', 'X']),
                     col=rng.choice([None, 'a', 'b']), rev=rng.random() < 0.5)

        def check(tag):
            cp.search_var.set(state['q'])
            cp.filter_var.set(state['cf'])
            cp.sort_column, cp.sort_reverse = state['col'], state['rev']
            samples = hub.get_all()
            want = ref_view(samples, cp.app.right.classification_results, state['q'], state['cf'],
                            state['col'], state['rev'], None)
            seq, total = got_view(cp)
            assert seq == want and total == len(want), (sc, tag, state)
            if state['col'] is not None:
                assert cp.sorted_indices == ref_order(samples, state['col'], state['rev'])

        check('initial')
        for step in range(14):
            op = rng.choice(['edit', 'edit', 'edit_sortcol', 'append', 'append', 'upd_rows', 'delete', 'undo',
                             'clear_readd', 'state', 'state'])
            tl = cp._tl
            n_now = hub.row_count()
            had_match = bool(tl._matches)
            if op in ('edit', 'edit_sortcol') and n_now:
                i = rng.randrange(n_now)
                c = state['col'] if (op == 'edit_sortcol' and state['col']) else rng.choice(['a', 'b', 'c'])
                hub.update_row(i, {c: rand_val(rng)})
                if had_match and state['q'] and tl._matches:
                    kept_after_update += 1
            elif op == 'append':
                new, _ = rand_table(rng, rng.randint(1, 9))
                for r in new:
                    r.pop('Sample_ID')
                hub.add_samples(new)
                if had_match and tl._matches:
                    kept_after_append += 1
            elif op == 'upd_rows' and n_now:
                rs = [dict(r) for r in hub.get_all()]
                rs[rng.randrange(n_now)]['a'] = rand_val(rng)
                hub.update_rows(rs)
            elif op == 'delete' and n_now > 2:
                hub.delete_rows(rng.sample(range(n_now), rng.randint(1, 2)))
            elif op == 'undo':
                if hub.can_undo():
                    hub.undo()
                if rng.random() < 0.5 and hub.can_redo():
                    hub.redo()
            elif op == 'clear_readd':
                hub.clear_all()
                check('cleared')
                new, _ = rand_table(rng, rng.randint(0, 20))
                for r in new:
                    r.pop('Sample_ID')
                hub.add_samples(new)
            elif op == 'state':
                state = dict(q=rng.choice(QUERIES).lower().strip(), cf=rng.choice(['All', 'X', 'Y']),
                             col=rng.choice([None, 'a', 'b', 'c']), rev=rng.random() < 0.5)
            # class results follow the table length loosely (old code tolerated any length)
            cp.app.right.classification_results = results[:hub.row_count()] if rng.random() < 0.5 \
                else results
            # a classification result list may change in place: that is an EXTERNAL refresh
            cp._tl.invalidate() if cp.app.right.classification_results is not results else None
            check(op)
    assert kept_after_update > 20 and kept_after_append > 20, (kept_after_update, kept_after_append)


def test_external_refresh_and_unnotified_mutation():
    """Rows edited behind the hub's back are picked up by an external _refresh() (full invalidate) and by a
    hub stamp change."""
    hub = DataHub()
    hub.add_samples([{'Sample_ID': f'r{i}', 'a': i} for i in range(50)])
    cp = make_panel(hub)
    cp.search_var.set('r7')
    assert got_view(cp)[0] == [7]
    hub.get_all()[8]['Sample_ID'] = 'r7x'                 # no hub call, no event
    assert got_view(cp)[0] == [7]                         # stale until told: documented contract
    cp._tl.invalidate()                                   # what an external center._refresh() does
    assert got_view(cp)[0] == [7, 8]
    hub.get_all()[9]['Sample_ID'] = 'r7y'
    hub.mark_unsaved()                                    # hub stamp changed without an event
    assert got_view(cp)[0] == [7, 8, 9]


def test_panel_paging_and_page_of():
    hub = DataHub()
    hub.add_samples([{'Sample_ID': f'r{i}', 'k': 'even' if i % 2 == 0 else 'odd', 'n': -i} for i in range(200)])
    cp = make_panel(hub, page_size=10)
    cp.search_var.set('even')
    assert cp._view_total() == 100
    cp.sort_column = 'n'                                   # sorted descending ids: n = -i ascending => i desc
    assert cp._page_of(198) == 0 and cp._page_of(0) == 9
    cp._refresh_view = lambda: None
    cp.current_page = 0
    for _ in range(30):
        cp.next_page()
    assert cp.current_page == 9                            # 100 filtered rows / 10 per page


# =============================================================================== 2. measurements
def build_rows(n, seed=5):
    rng = random.Random(seed)
    words = ['alpha', 'beta', 'gamma', 'delta', 'kiwi', 'apple', 'banana', 'cherry', 'שלום', 'עולם',
             'granite', 'basalt', 'obsidian', 'chert', 'flint', 'quartz']
    rows = []
    for i in range(n):
        rows.append({'Sample_ID': 'S%d' % i, 'n1': rng.random() * 100, 'n2': rng.randint(0, 5000),
                     'Zr_ppm': rng.random() * 400, 't1': words[rng.randrange(16)],
                     't2': words[rng.randrange(16)], 'Notes': '' if i % 3 else words[rng.randrange(16)],
                     'Auto_Classification': words[rng.randrange(6)] if i % 2 else ''})
    return rows


def hwm_reset():
    try:
        with open('/proc/self/clear_refs', 'w') as f:
            f.write('5')
    except Exception:
        pass


def status_kb(key):
    with open('/proc/self/status') as f:
        for line in f:
            if line.startswith(key):
                return int(line.split()[1])
    return 0


def timed(fn):
    # Pay off garbage-collector debt left by EARLIER steps first: with 1M row dicts alive, a pending collection
    # (e.g. of the list a sort just built) takes ~40 ms and would be charged to whichever tiny step allocates next.
    gc.collect()
    t = time.perf_counter()
    r = fn()
    return (time.perf_counter() - t) * 1000.0, r


def worker(mode, n):
    import io
    import contextlib
    rows = build_rows(n)
    hub = DataHub()
    hub.history_enabled = False
    hub.samples = rows
    hub.columns.update(rows[0].keys())
    hub._rebuild_index()
    results = []
    res = {}
    hwm_reset()
    base_kb = status_kb('VmRSS:')
    out = io.StringIO()
    if mode == 'old':
        def passf(search, cf='All'):
            f = old_filter_pass(hub.samples, results, search, cf)
            return len(f), f[100:150]
        res['first_view_nosearch'] = timed(lambda: passf(''))[0]
        res['sort_click'] = timed(lambda: old_sort_order(hub.samples, 'n1', False))[0]
        res['search_pass_a'] = timed(lambda: passf('a'))[0]
        res['search_pass_app'] = timed(lambda: passf('app'))[0]
        res['page_change_with_search'] = res['search_pass_app']      # same full pass again on every refresh
        res['one_cell_edit'] = res['search_pass_app']
        with contextlib.redirect_stdout(out):
            hub.add_samples(build_rows(5000, 9))
        res['append5000'] = res['search_pass_app']
        res['keystroke_avg'] = (res['search_pass_a'] + res['search_pass_app']) / 2
    else:
        cp = make_panel(hub, results)
        P = 50

        def refresh(page=0):
            v = cp._current_view()
            idx = v.page(page * P, P)
            _ = [hub.samples[i] for i in idx]
            return v.total

        res['first_view_nosearch'] = timed(refresh)[0]
        cp.sort_column, cp.sort_reverse = 'n1', False
        res['sort_click'] = timed(refresh)[0]
        res['page_change_sorted'] = timed(lambda: refresh(3))[0]
        res['cache_hit'] = timed(lambda: refresh(3))[0]
        ks = []
        for q in ('a', 'ap', 'app'):
            cp.search_var.set(q)
            ks.append(timed(refresh)[0])
        res['keystrokes_a_ap_app'] = ks
        res['keystroke_avg'] = sum(ks) / len(ks)
        res['page_change_with_search'] = timed(lambda: refresh(5))[0]
        with contextlib.redirect_stdout(out):
            res['one_cell_edit'] = timed(lambda: (hub.update_row(1234, {'n2': 1}), refresh())[1])[0]
            res['one_cell_edit_sortcol'] = timed(lambda: (hub.update_row(4321, {'n1': 50.5}), refresh())[1])[0]
            res['append5000'] = timed(lambda: (hub.add_samples(build_rows(5000, 9)), refresh())[1])[0]
        cp.search_var.set('')
        res['clear_search'] = timed(refresh)[0]
    res['peak_extra_MB'] = (status_kb('VmHWM:') - base_kb) / 1024.0
    res['rows'] = n
    print(json.dumps(res))


def run_worker(mode, n):
    p = subprocess.run([sys.executable, '-I', os.path.abspath(__file__), '--worker', mode, str(n)],
                       capture_output=True, text=True, timeout=600)
    if p.returncode:
        raise RuntimeError(p.stderr[-2000:])
    return json.loads(p.stdout.strip().splitlines()[-1])


def measurements():
    allres = {}
    for n in (100_000, 1_000_000):
        old, new = run_worker('old', n), run_worker('new', n)
        allres[n] = (old, new)
        print(f'\n--- {n:,} rows (ms; peak extra RSS in MB) ---')
        print(f'{"step":28s} {"old":>10s} {"new":>10s}')
        for k in ('first_view_nosearch', 'sort_click', 'page_change_sorted', 'cache_hit', 'keystroke_avg',
                  'page_change_with_search', 'one_cell_edit', 'one_cell_edit_sortcol', 'append5000',
                  'clear_search', 'peak_extra_MB'):
            o, nw = old.get(k), new.get(k)
            print(f'{k:28s} {("%.1f" % o) if o is not None else "-":>10s} {("%.1f" % nw) if nw is not None else "-":>10s}')
        print('new keystrokes a/ap/app:', [round(x, 1) for x in new['keystrokes_a_ap_app']])
    # budget checks: page-proportional operations must not scale with the table
    o1, n1 = allres[1_000_000]
    assert n1['cache_hit'] < 5 and n1['page_change_sorted'] < 50 and n1['page_change_with_search'] < 50
    assert n1['one_cell_edit'] < 500 and n1['append5000'] < 1500
    assert n1['first_view_nosearch'] < 5
    return allres


def main():
    t0 = time.time()
    test_equivalence_static()
    print('equivalence (static): ok')
    test_sort_rule_samples()
    import contextlib
    import io
    with contextlib.redirect_stdout(io.StringIO()):          # the hub prints one line per cell edit
        test_equivalence_events()
    print('equivalence (hub events): ok')
    test_external_refresh_and_unnotified_mutation()
    test_panel_paging_and_page_of()
    print('panel paging / _page_of: ok')
    measurements()
    print('\nALL OK (%.0f s)' % (time.time() - t0))


if __name__ == '__main__':
    if len(sys.argv) >= 4 and sys.argv[1] == '--worker':
        worker(sys.argv[2], int(sys.argv[3]))
    else:
        main()
