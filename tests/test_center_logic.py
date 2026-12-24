#!/usr/bin/env python3
"""
Behaviour-pinning tests for the non-widget logic of ui/center_panel.CenterPanel
(search/class filter, sort key + sort driver, paging), with tkinter stubbed out.
A CenterPanel is built with __new__ (no widgets) and only the attributes the
tested methods touch.

NOT testable without a display: _refresh_ui_with_filtered (writes into a ttk.Treeview;
the page slice `filtered[start:start+page_size]` is inline there), auto column sizing,
selection / reveal_row scrolling, the tab/plugin machinery.

Run:  python3 -I tests/test_center_logic.py     (prints ALL OK)
"""
import math
import os
import sys
import time
import traceback
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _p in (ROOT, HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from _stubs import import_with_stubs            # noqa: E402
from test_hub_contract import BACKENDS, mk      # noqa: E402

(_cp,), _stubs = import_with_stubs('ui.center_panel')
CP = _cp.CenterPanel


class Var:
    def __init__(self, v=''):
        self.v = v

    def get(self):
        return self.v

    def set(self, v):
        self.v = v


class InlineThread:
    """threading.Thread replacement that runs the target synchronously on start()."""
    def __init__(self, target=None, daemon=None, **k):
        self.target = target

    def start(self):
        self.target()

    def is_alive(self):
        return False


def make_panel(hub, results=None, page_size=3):
    cp = CP.__new__(CP)
    cp.col_filters = {}; cp.extra_sort = []; cp.hidden_columns = set()
    cp.app = SimpleNamespace(data_hub=hub, right=SimpleNamespace(classification_results=results or []))
    cp.search_var, cp.filter_var = Var(''), Var('All')
    cp.current_page, cp.page_size = 0, page_size
    cp.sort_column, cp.sort_reverse, cp.sorted_indices = None, False, None
    cp.refreshes = 0
    cp._refresh = lambda: setattr(cp, 'refreshes', cp.refreshes + 1)
    cp.frame = SimpleNamespace(after=lambda ms, fn=None, *a: fn() if fn else None)
    cp.set_status = lambda *a, **k: None
    cp.clear_status = lambda: None
    cp._update_header_indicators = lambda: None
    return cp


def hub_with(factory, rows):
    h = factory()
    h.add_samples(rows)
    return h


def idxs(filtered):
    return [i for i, _ in filtered]


def run_sort(cp, col):
    real = _cp.threading.Thread
    _cp.threading.Thread = InlineThread
    try:
        cp._sort_by_column(col)
    finally:
        _cp.threading.Thread = real
    return cp.sorted_indices


# ---------------------------------------------------------------------------- search / filter
def test_search_filter(factory):
    h = hub_with(factory, [{'Sample_ID': 'A1', 'name': 'Basalt', 'n': 12, 'f': 1.5, 'none': None},
                           {'Sample_ID': 'A2', 'name': 'granite', 'n': 7},
                           {'Sample_ID': 'B3', 'name': 'שלום עולם', 'n': 100},
                           {'Sample_ID': 'B4', 'name': 'مرحبا', 'n': 0}])
    cp = make_panel(h)
    f = lambda s, c='All': idxs(cp._process_filtering(h.get_all(), [], s, c))
    assert f('') == [0, 1, 2, 3]                                   # no search -> everything, natural order
    assert f('basalt') == [0]                                      # case-insensitive on the DATA side
    assert f('gran') == [1] and f('a') == [0, 1]
    assert f('a1') == [0] and f('b') == [0, 2, 3]                  # 'Basalt' + IDs B3/B4
    assert f('12') == [0] and f('1.5') == [0]                      # numbers are matched as text
    assert f('00') == [2]
    assert f('שלום') == [2] and f('عا') == [] and f('مرحبا') == [3]
    assert f('none') == []                                         # None values are skipped, not 'None'
    assert f('zzz') == []
    assert f('sample') == []                                       # column NAMES are not searched
    # QUIRK: the function expects an ALREADY lower-cased search; callers do .lower().strip()
    assert f('BASALT') == []
    assert f(' basalt') == []                                      # and already stripped
    res = cp._process_filtering(h.get_all(), [], 'gran', 'All')
    assert res[0][1] is h.samples[1]                               # returns (index, row object)


def test_search_matches_any_column_incl_id_and_substring(factory):
    h = hub_with(factory, [{'Sample_ID': 'x', 'a': 'alpha'}, {'Sample_ID': 'y', 'a': 'beta', 'b': 'ALPHA-2'}])
    cp = make_panel(h)
    assert idxs(cp._process_filtering(h.get_all(), [], 'alpha', 'All')) == [0, 1]
    assert idxs(cp._process_filtering(h.get_all(), [], 'x', 'All')) == [0]


def test_class_filter_sources_and_precedence(factory):
    rows = [{'Sample_ID': 'a', 'Auto_Classification': 'AutoX'},
            {'Sample_ID': 'b', 'Classification': 'Manual'},
            {'Sample_ID': 'c', 'Auto_Classification': 'AutoX', 'Classification': 'Manual'},
            {'Sample_ID': 'd'},
            {'Sample_ID': 'e', 'Auto_Classification': ''}]
    h = hub_with(factory, rows)
    results = [None, {'classification': 'FromEngine'}, {'classification': ''}, {'classification': 'FromEngine'}]
    cp = make_panel(h, results)
    f = lambda c, s='': idxs(cp._process_filtering(h.get_all(), results, s, c))
    assert f('All') == [0, 1, 2, 3, 4] and f('') == [0, 1, 2, 3, 4] and f(None) == [0, 1, 2, 3, 4]
    assert f('FromEngine') == [1, 3]                               # engine results win over row columns
    assert f('AutoX') == [0, 2]                                    # falls back to Auto_Classification first
    assert f('Manual') == []                                       # QUIRK: Auto_Classification shadows Classification
    #   (row c has both; 'Auto' wins, so a row cannot be found under its manual class when Auto is set;
    #    row b is found only if engine result is empty - here the engine says FromEngine)
    assert f('Nope') == []
    assert f('AutoX', 'a') == [0, 2]                               # search AND class
    assert f('AutoX', 'c') == [2]
    cp2 = make_panel(h, [])
    assert idxs(cp2._process_filtering(h.get_all(), [], '', 'Manual')) == [1]   # no engine results
    # results list shorter than table: extra rows fall back to columns without error
    assert idxs(cp2._process_filtering(h.get_all(), [None], 'x', 'Unknown')) == []


# ---------------------------------------------------------------------------- sort key
def test_sort_value_key(factory):
    g = CP._get_sort_value
    cp = make_panel(factory())
    v = lambda x: g(cp, {'c': x}, 'c')
    assert g(cp, None, 'c') == (2, '') and g(cp, {}, 'c') == (2, '')          # missing key == empty (group 2 = last)
    assert v('') == (2, '') and v(None) == (2, '')
    assert v(5) == (0, 5) and v(2.5) == (0, 2.5) and v(0) == (0, 0)
    assert v('10') == (0, 10.0) and v(' 7 ') == (0, 7.0) and v('1e3') == (0, 1000.0)
    assert v('abc') == (1, 'abc') and v('ABC') == (1, 'abc') and v('שלום') == (1, 'שלום')   # text = group 1
    assert v(True) == (0, True)                                                 # bool counts as number
    assert v('inf') == (1, 'inf') and v(float('inf')) == (0, float('inf'))        # CHANGED: 'inf'/'nan' TEXT is text
    assert v('0x10') == (1, '0x10') and v('1,5') == (1, '1,5')                  # no hex / decimal comma
    assert v('   ') == (1, '   ')                                               # whitespace-only is TEXT, not empty
    assert v('nan') == (1, 'nan')                                               # CHANGED: 'nan' text sorts as text
    assert v(float('nan')) == (2, '')                                           # CHANGED: a native NaN counts as empty
    assert v(0.0) != (2, '')                                                    # zero is a value, not empty


def test_sort_numbers_text_empty_ordering(factory):
    vals = ['b', 10, '', 2, 'A', None, '3', 'שלום', 'a']
    h = hub_with(factory, [{'Sample_ID': f'r{i}', 'c': x} for i, x in enumerate(vals)] + [{'Sample_ID': 'nokey'}])
    cp = make_panel(h)
    order = run_sort(cp, 'c')
    got = [h.samples[i].get('c', '<missing>') for i in order]
    # CHANGED rule: numbers, THEN text (case-insensitive, Hebrew after Latin), THEN empties/missing (stable) - both directions
    assert got == [2, '3', 10, 'A', 'a', 'b', 'שלום', '', None, '<missing>']
    assert cp.sort_column == 'c' and cp.sort_reverse is False
    order = run_sort(cp, 'c')                                                   # same column again -> reverse
    got = [h.samples[i].get('c', '<missing>') for i in order]
    # CHANGED: reverse flips inside the groups only: numbers desc, text desc (ties keep order), empties still last
    assert got == [10, '3', 2, 'שלום', 'b', 'A', 'a', '', None, '<missing>']
    assert sorted(order) == list(range(10))                                     # permutation of all rows
    run_sort(cp, 'c')
    assert cp.sort_reverse is False                                             # third click toggles back


def test_sort_is_stable_and_toggles_per_column(factory):
    h = hub_with(factory, [{'Sample_ID': f'r{i}', 'g': i % 2, 'n': 10 - i} for i in range(6)])
    cp = make_panel(h)
    assert run_sort(cp, 'g') == [0, 2, 4, 1, 3, 5]                              # stable within equal keys
    assert run_sort(cp, 'n') == [5, 4, 3, 2, 1, 0]
    assert cp.sort_column == 'n' and cp.sort_reverse is False
    assert run_sort(cp, 'n') == [0, 1, 2, 3, 4, 5] and cp.sort_reverse is True
    assert run_sort(cp, 'g') == [0, 2, 4, 1, 3, 5] and cp.sort_reverse is False  # new column resets direction


def test_sort_empty_table_is_noop(factory):
    cp = make_panel(factory())
    assert run_sort(cp, 'c') is None and cp.sorted_indices is None
    assert cp.sort_column == 'c'                                                # state flips before the guard


def test_sort_applies_to_displayed_order(factory):
    """CHANGED (was a QUIRK): the sort now reaches the displayed order (before, _refresh_ui built
    `ordered_indices` and never used it, so the table stayed in natural order)."""
    h = hub_with(factory, [{'Sample_ID': f'r{i}', 'n': 5 - i} for i in range(5)])
    cp = make_panel(h)
    seen = []
    cp._refresh_ui_with_filtered = lambda view: seen.append(view.page(0, 100))
    run_sort(cp, 'n')
    assert cp.sorted_indices == [4, 3, 2, 1, 0]
    cp._refresh_ui()
    assert seen == [[4, 3, 2, 1, 0]]
    cp.search_var.set('r')
    cp._refresh_ui()
    assert seen[-1] == [4, 3, 2, 1, 0]                                      # search keeps the sorted order


def test_clear_sort(factory):
    h = hub_with(factory, mk(3))
    cp = make_panel(h)
    run_sort(cp, 'v')
    cp.clear_sort()
    assert cp.sort_column is None and cp.sort_reverse is False and cp.sorted_indices is None
    assert cp.refreshes == 2                                                    # one from the sort, one from clear


# ---------------------------------------------------------------------------- paging
def pages_for(factory, n, size=50):
    h = hub_with(factory, mk(n))
    cp = make_panel(h, page_size=size)
    return cp


def test_next_prev_page_boundaries(factory):
    for n, size, expect_pages in ((0, 50, 1), (1, 50, 1), (50, 50, 1), (51, 50, 2), (100, 50, 2), (101, 50, 3), (7, 3, 3)):
        cp = pages_for(factory, n, size)
        cp.prev_page()
        assert cp.current_page == 0 and cp.refreshes == 0                       # no refresh when blocked
        for _ in range(expect_pages + 3):
            cp.next_page()
        assert cp.current_page == expect_pages - 1, (n, size)
        assert cp.refreshes == expect_pages - 1
        before = cp.refreshes
        cp.next_page()
        assert cp.refreshes == before
        for _ in range(expect_pages + 3):
            cp.prev_page()
        assert cp.current_page == 0


def test_next_page_follows_active_filter(factory):
    h = hub_with(factory, [{'Sample_ID': f'r{i}', 'k': 'hit' if i == 0 else 'miss'} for i in range(10)])
    cp = make_panel(h, page_size=3)
    cp.search_var.set('hit')
    assert idxs(cp._process_filtering(h.get_all(), [], 'hit', 'All')) == [0]    # 1 filtered row => 1 page
    cp.next_page()
    cp.next_page()
    cp.next_page()
    # CHANGED: the page count follows the FILTERED rows (1 row => 1 page), no empty pages
    assert cp.current_page == 0


def test_apply_and_clear_filter_reset_page(factory):
    cp = pages_for(factory, 20, 3)
    cp.current_page = 4
    cp._apply_filter()
    assert cp.current_page == 0 and cp.refreshes == 1
    cp.current_page = 2
    cp.search_var.set('x')
    cp.filter_var.set('Foo')
    cp._clear_filter()
    assert (cp.search_var.get(), cp.filter_var.get(), cp.current_page) == ('', 'All', 0)


def test_page_of_with_and_without_filter(factory):
    h = hub_with(factory, [{'Sample_ID': f'r{i}', 'k': 'even' if i % 2 == 0 else 'odd'} for i in range(10)])
    cp = make_panel(h, page_size=3)
    assert [cp._page_of(i) for i in (0, 2, 3, 6, 9)] == [0, 0, 1, 2, 3]
    cp.search_var.set('even')
    assert cp._page_of(0) == 0 and cp._page_of(8) == 1                         # position inside the FILTERED list
    assert cp.search_var.get() == 'even'
    assert cp._page_of(3) == 1                                                  # hidden row: filter is cleared
    assert cp.search_var.get() == '' and cp.filter_var.get() == 'All'
    assert cp._page_of(99) is None                                              # unknown row (prints a warning)


def test_filter_perf_20k_rows(factory):
    h = hub_with(factory, [{'Sample_ID': f'r{i}', 'v': i, 't': 'abc %d' % i} for i in range(20000)])
    cp = make_panel(h)
    t0 = time.time()
    res = cp._process_filtering(h.get_all(), [], '1999', 'All')
    assert idxs(res)[0] == 1999 and len(res) > 10
    assert time.time() - t0 < 10


try:                                            # pytest integration (optional)
    import pytest

    @pytest.fixture(params=list(BACKENDS))
    def factory(request):
        return BACKENDS[request.param]
except ImportError:
    pass


TESTS = [(n, f) for n, f in list(globals().items()) if n.startswith('test_') and callable(f)]
TESTS.sort(key=lambda t: t[1].__code__.co_firstlineno)


def run_all():
    fails, ran, t0 = [], 0, time.time()
    for bname, factory in BACKENDS.items():
        for name, fn in TESTS:
            try:
                fn(factory)
                ran += 1
            except Exception:
                fails.append((bname, name))
                print(f'  FAIL [{bname}] {name}\n{traceback.format_exc()}')
    print(f'{ran} test runs, {len(fails)} failed, {time.time() - t0:.1f}s')
    return not fails


if __name__ == '__main__':
    ok = run_all()
    print('ALL OK' if ok else 'FAILURES')
    sys.exit(0 if ok else 1)
