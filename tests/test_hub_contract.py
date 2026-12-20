#!/usr/bin/env python3
"""
Behaviour-pinning CONTRACT suite for data_hub.DataHub.

Every test receives a hub made by a backend factory, so the SAME file must pass
unchanged against any storage backend (list today, SQLite later).

Backends
    BACKENDS = {'list': lambda: DataHub()}
    Extra backends are picked up from (first found wins per name):
      * the module attribute  EXTRA_BACKENDS  (dict name -> zero-arg factory),
        e.g. set by an importing runner:  test_hub_contract.EXTRA_BACKENDS['sqlite'] = ...
      * env var  HUB_EXTRA_BACKENDS="package.module"  or  "package.module:ATTR"
        (ATTR defaults to EXTRA_BACKENDS; it is a dict name -> factory)
      * an optional module  tests/hub_backends_extra.py  exposing EXTRA_BACKENDS.
    Only HUB_BACKENDS=name1,name2 (env) restricts which backends run.

Run:   python3 -I tests/test_hub_contract.py      (prints ALL OK)
       pytest tests/test_hub_contract.py          (fixtures `hub` / `make` are parametrised)

Comments starting with  # QUIRK:  mark behaviour that looks like a bug but is
asserted AS IT IS TODAY (so a refactor cannot change it silently).
"""
import contextlib
import copy
import importlib
import inspect
import io
import json
import os
import sys
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _p in (ROOT, HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from data_hub import DataHub  # noqa: E402

try:
    import pandas as pd
except Exception:       # pragma: no cover
    pd = None

# --------------------------------------------------------------------------- backends
BACKENDS = {'list': lambda: DataHub()}
EXTRA_BACKENDS = {}


def _load_extra_backends():
    found = dict(EXTRA_BACKENDS)
    spec = os.environ.get('HUB_EXTRA_BACKENDS', '').strip()
    if spec:
        modname, _, attr = spec.partition(':')
        mod = importlib.import_module(modname)
        found.update(getattr(mod, attr or 'EXTRA_BACKENDS'))
    try:
        mod = importlib.import_module('hub_backends_extra')
        for k, v in getattr(mod, 'EXTRA_BACKENDS', {}).items():
            found.setdefault(k, v)
    except ImportError:
        pass
    return found


BACKENDS.update(_load_extra_backends())
_only = os.environ.get('HUB_BACKENDS', '').strip()
if _only:
    BACKENDS = {k: v for k, v in BACKENDS.items() if k in _only.split(',')}


# --------------------------------------------------------------------------- helpers
class Rec:
    """Observer that records (event, *args)."""
    def __init__(self):
        self.events = []

    def on_data_changed(self, event, *args):
        self.events.append((event,) + args)

    def pop(self):
        e, self.events = self.events, []
        return e


def watch(hub):
    r = Rec()
    hub.register_observer(r)
    return r


def mk(n, start=0, **extra):
    return [dict({'Sample_ID': f'S{i}', 'v': i}, **extra) for i in range(start, start + n)]


def ids(hub):
    return [r.get('Sample_ID') for r in hub.samples]


def snap(hub):
    """Full observable state of a hub, for before/after-undo comparisons."""
    return (copy.deepcopy(list(hub.samples)), sorted(hub.columns),
            list(hub.column_order), {k: hub.get_by_id(k) is not None for k in
                                     [r.get('Sample_ID') for r in hub.samples]})


@contextlib.contextmanager
def quiet():
    """update_row prints progress; swallow it."""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        yield buf


def raises(exc, fn, *a, **k):
    try:
        fn(*a, **k)
    except exc:
        return True
    except Exception as e:     # wrong exception type
        raise AssertionError(f"expected {exc}, got {type(e).__name__}: {e}")
    raise AssertionError(f"expected {exc}, nothing raised")


# =========================================================================== add_samples
def test_add_samples_basic_and_return(hub):
    rec = watch(hub)
    assert hub.add_samples([]) == 0
    assert hub.add_samples(None) == 0
    assert rec.pop() == [] and not hub.can_undo()      # empty add is a pure no-op
    assert hub.add_samples(mk(3)) == 3
    assert hub.row_count() == 3 and len(hub.samples) == 3
    assert ids(hub) == ['S0', 'S1', 'S2']
    assert rec.pop() == [('samples_added', 0, 3)]
    assert hub.add_samples(mk(2, start=3)) == 2
    assert rec.pop() == [('samples_added', 3, 2)]       # start index = old length
    assert hub.add_row({'Sample_ID': 'X', 'v': 9}) == 1
    assert rec.pop() == [('samples_added', 5, 1)]
    assert hub.has_unsaved_changes()


def test_add_samples_accepts_tuple_but_not_generator(hub):
    assert hub.add_samples(tuple(mk(2))) == 2
    # QUIRK: a generator has no len(); add_samples raises TypeError before touching anything
    assert raises(TypeError, hub.add_samples, (r for r in mk(2, start=5)))
    assert hub.row_count() == 2


def test_add_samples_auto_ids(hub):
    hub.add_samples([{'a': 1}, {'a': 2}, {'a': 3}])
    assert ids(hub) == ['SAMPLE_0001', 'SAMPLE_0002', 'SAMPLE_0003']
    hub.delete_rows([0])
    hub.add_samples([{'a': 4}])
    # counter keeps counting; a deleted ID is not re-used even though it is free
    assert ids(hub) == ['SAMPLE_0002', 'SAMPLE_0003', 'SAMPLE_0004']


def test_auto_id_counter_starts_at_len_plus_one_and_skips_used(hub):
    hub.add_samples([{'Sample_ID': 'keep'}, {'Sample_ID': 'SAMPLE_0004'}])
    hub.add_samples([{'a': 1}, {'a': 2}])
    # counter starts lazily at len+1 == 3 -> SAMPLE_0003, then 0004 is taken -> SAMPLE_0005
    assert ids(hub) == ['keep', 'SAMPLE_0004', 'SAMPLE_0003', 'SAMPLE_0005']


def test_auto_id_counter_reset_by_clear_and_restored_by_undo(hub):
    hub.add_samples([{'a': 1}, {'a': 2}])
    hub.clear_all()
    hub.add_samples([{'a': 1}])
    assert ids(hub) == ['SAMPLE_0001']
    hub.undo()                                           # undo the add
    hub.add_samples([{'a': 9}])
    assert ids(hub) == ['SAMPLE_0001']                   # undo restored the counter
    hub.undo()
    hub.undo()                                           # undo the clear
    assert ids(hub) == ['SAMPLE_0001', 'SAMPLE_0002']
    hub.add_samples([{'a': 3}])
    assert ids(hub)[-1] == 'SAMPLE_0003'


def test_existing_ids_kept_and_types_preserved(hub):
    hub.add_samples([{'Sample_ID': 5}, {'Sample_ID': '5'}, {'Sample_ID': 'a b'}, {'Sample_ID': ''}])
    assert ids(hub) == [5, '5', 'a b', '']
    assert hub.get_by_id(5)['Sample_ID'] == 5 and isinstance(hub.get_by_id(5)['Sample_ID'], int)
    assert hub.get_by_id('5') is hub.samples[1]          # int 5 and str '5' are different IDs
    assert hub.get_by_id('') is hub.samples[3]           # empty string is a real, indexed ID
    assert hub.get_by_id('nope') is None
    assert hub.find_duplicate_ids() == {}


def test_sample_id_none_is_kept_and_unindexed(hub):
    hub.add_samples([{'Sample_ID': None, 'v': 1}, {'v': 2}])
    assert ids(hub) == [None, 'SAMPLE_0002']             # key present with None -> NOT auto-filled
    assert hub.get_by_id(None) is None
    assert hub.find_duplicate_ids() == {}                # None ids are never duplicates
    hub.add_samples([{'Sample_ID': None}])
    assert hub.find_duplicate_ids() == {}


def test_sample_id_collisions_kept_first_wins(hub):
    rec = watch(hub)
    hub.add_samples([{'Sample_ID': 'D', 'v': 1}, {'Sample_ID': 'x'}, {'Sample_ID': 'D', 'v': 2}])
    assert hub.row_count() == 3                          # nothing dropped or renamed
    assert ids(hub) == ['D', 'x', 'D']
    assert hub.get_by_id('D')['v'] == 1                  # lowest index wins
    assert hub.find_duplicate_ids() == {'D': [0, 2]}
    hub.add_samples([{'Sample_ID': 'D', 'v': 3}])
    assert hub.find_duplicate_ids() == {'D': [0, 2, 3]}
    assert hub.get_by_id('D')['v'] == 1
    assert rec.events[-1] == ('samples_added', 3, 1)


def test_collision_second_wins_after_first_deleted(hub):
    hub.add_samples([{'Sample_ID': 'D', 'v': 1}, {'Sample_ID': 'x'}, {'Sample_ID': 'D', 'v': 2}])
    hub.delete_rows([0])
    assert hub.get_by_id('D')['v'] == 2 and hub.get_by_id('D') is hub.samples[1]
    assert hub.find_duplicate_ids() == {}
    hub.undo()
    assert hub.get_by_id('D')['v'] == 1
    assert hub.find_duplicate_ids() == {'D': [0, 2]}


def test_columns_set_and_column_names(hub):
    assert hub.columns == set() and hub.get_column_names() == []
    hub.add_samples([{'b': 1, 'Sample_ID': 'a'}, {'a': 2, 'zz': 3, 'Sample_ID': 'b'}])
    assert hub.columns == {'Sample_ID', 'a', 'b', 'zz'}
    assert isinstance(hub.columns, set)
    assert hub.get_column_names() == ['Sample_ID', 'a', 'b', 'zz']     # sorted, a NEW list
    names = hub.get_column_names()
    names.append('q')
    assert 'q' not in hub.get_column_names()
    hub.add_samples([{'Sample_ID': 'c', 'k': None}])                    # None-valued key is a column
    assert 'k' in hub.columns


def test_column_order_default_sorted_then_cached(hub):
    hub.add_samples([{'b': 1, 'Sample_ID': 'a', 'a': 0}])
    assert hub.column_order == ['Sample_ID', 'a', 'b']
    hub.add_samples([{'Sample_ID': 'z', 'c': 1}])
    # QUIRK: once the default order has been generated it is cached; columns added
    #        afterwards are NOT appended to it
    assert hub.column_order == ['Sample_ID', 'a', 'b']
    assert 'c' in hub.columns


def test_column_order_regenerates_after_clear(hub):
    hub.add_samples([{'b': 1}])
    assert hub.column_order == ['Sample_ID', 'b']
    hub.clear_all()
    hub.add_samples([{'a': 1}])
    assert hub.column_order == ['Sample_ID', 'a']


def test_add_samples_row_identity_and_caller_mutation(hub):
    r = {'v': 1}
    lst = [r]
    hub.add_samples(lst)
    # QUIRK: the caller's dict object IS stored and gets 'Sample_ID' injected
    assert hub.samples[0] is r and r['Sample_ID'] == 'SAMPLE_0001'
    lst.append({'v': 2})                                 # later caller mutation of the list is harmless
    assert hub.row_count() == 1
    hub.undo()
    hub.redo()
    assert hub.row_count() == 1 and hub.samples[0] is r


def test_add_samples_bad_row_leaves_partial_state(hub):
    rec = watch(hub)
    assert raises(AttributeError, hub.add_samples, [{'Sample_ID': 'ok'}, 5])
    # QUIRK: rows before the bad one stay in the hub, with no undo entry and no event
    assert ids(hub) == ['ok'] and not hub.can_undo() and rec.pop() == []
    assert 'Sample_ID' in hub.columns


def test_add_samples_label_and_undo_redo(hub):
    rec = watch(hub)
    hub.add_samples(mk(1))
    assert hub.undo_label() == 'Add 1 row'
    hub.add_samples(mk(2, start=1))
    assert hub.undo_label() == 'Add 2 rows'
    rec.pop()
    assert hub.undo() == 'Add 2 rows'
    assert rec.pop() == [('samples_deleted', 2)]
    assert ids(hub) == ['S0'] and hub.get_by_id('S1') is None
    assert hub.redo() == 'Add 2 rows'
    assert rec.pop() == [('samples_added', 1, 2)]
    assert ids(hub) == ['S0', 'S1', 'S2'] and hub.get_by_id('S2') is hub.samples[2]


def test_undo_add_removes_columns_it_introduced(hub):
    hub.add_samples([{'Sample_ID': 'a', 'x': 1}])
    hub.add_samples([{'Sample_ID': 'b', 'y': 1, 'x': 2}])
    assert 'y' in hub.columns
    hub.undo()
    assert hub.columns == {'Sample_ID', 'x'}
    hub.redo()
    assert hub.columns == {'Sample_ID', 'x', 'y'}


# =========================================================================== update_row(s)
def test_update_row_basic_and_event(hub):
    hub.add_samples(mk(3))
    rec = watch(hub)
    with quiet():
        hub.update_row(1, {'v': 'new', 'extra': 7})
    assert hub.samples[1] == {'Sample_ID': 'S1', 'v': 'new', 'extra': 7}
    assert 'extra' in hub.columns
    assert rec.pop() == [('update', 1)]
    assert hub.undo_label() == 'Edit 2 cells (row 2)'
    with quiet():
        hub.update_row(0, {'v': 5})
    assert hub.undo_label() == 'Edit v (row 1)'


def test_update_row_out_of_range_is_silent_noop(hub):
    hub.add_samples(mk(2))
    hub.mark_saved()
    rec = watch(hub)
    with quiet() as buf:
        hub.update_row(2, {'v': 1})
        hub.update_row(-1, {'v': 1})
    assert rec.pop() == [] and not hub.has_unsaved_changes()
    assert hub.samples[1]['v'] == 1
    assert 'out of range' in buf.getvalue()              # reports on stdout, does not raise


def test_update_row_empty_updates(hub):
    hub.add_samples(mk(1))
    hub.undo()
    hub.redo()
    n_hist = len(hub.history())
    rec = watch(hub)
    with quiet():
        hub.update_row(0, {})
    # QUIRK: empty update still fires 'update' and marks unsaved, but records no history
    assert rec.pop() == [('update', 0)]
    assert len(hub.history()) == n_hist


def test_update_row_undo_redo_removes_new_column_and_restores_missing_key(hub):
    hub.add_samples([{'Sample_ID': 'a', 'x': 1}, {'Sample_ID': 'b'}])
    with quiet():
        hub.update_row(1, {'x': 5, 'newcol': 'n'})
    hub.undo()
    assert hub.samples[1] == {'Sample_ID': 'b'}          # key removed again, not set to None
    assert 'x' not in hub.samples[1]
    assert hub.columns == {'Sample_ID', 'x'}             # newcol gone, x still used by row a
    hub.redo()
    assert hub.samples[1] == {'Sample_ID': 'b', 'x': 5, 'newcol': 'n'}
    assert 'newcol' in hub.columns


def test_update_row_changes_sample_id_reindexes(hub):
    hub.add_samples(mk(3))
    with quiet():
        hub.update_row(1, {'Sample_ID': 'NEW'})
    assert hub.get_by_id('S1') is None
    assert hub.get_by_id('NEW') is hub.samples[1]
    hub.undo()
    assert hub.get_by_id('NEW') is None and hub.get_by_id('S1') is hub.samples[1]


def test_update_row_creates_and_resolves_duplicate_ids(hub):
    hub.add_samples(mk(3))
    with quiet():
        hub.update_row(2, {'Sample_ID': 'S0'})
    assert hub.find_duplicate_ids() == {'S0': [0, 2]}
    assert hub.get_by_id('S0') is hub.samples[0]
    with quiet():
        hub.update_row(0, {'Sample_ID': 'other'})        # first dup renamed -> second takes over
    assert hub.get_by_id('S0') is hub.samples[2]
    assert hub.find_duplicate_ids() == {}
    hub.undo()
    assert hub.get_by_id('S0') is hub.samples[0]
    assert hub.find_duplicate_ids() == {'S0': [0, 2]}


def test_update_row_sample_id_to_none(hub):
    hub.add_samples(mk(2))
    with quiet():
        hub.update_row(0, {'Sample_ID': None})
    assert hub.samples[0]['Sample_ID'] is None
    assert hub.get_by_id('S0') is None and hub.get_by_id(None) is None
    hub.undo()
    assert hub.get_by_id('S0') is hub.samples[0]


def test_update_rows_replaces_by_position(hub):
    hub.add_samples(mk(3))
    rec = watch(hub)
    new = [{'Sample_ID': 'N0', 'v': 100, 'q': 1}, {'Sample_ID': 'N1'}]
    hub.update_rows(new)                                 # shorter than table: rest untouched
    assert ids(hub) == ['N0', 'N1', 'S2']
    assert hub.samples[0] is new[0]                      # stored by reference
    assert rec.pop() == [('samples_updated',)]
    assert hub.undo_label() == 'Update 2 rows'
    assert hub.get_by_id('S0') is None and hub.get_by_id('N0') is hub.samples[0]
    assert 'q' in hub.columns
    hub.undo()
    assert ids(hub) == ['S0', 'S1', 'S2'] and 'q' not in hub.columns
    assert hub.get_by_id('S0') is hub.samples[0] and hub.get_by_id('N0') is None
    hub.redo()
    assert ids(hub) == ['N0', 'N1', 'S2']


def test_update_rows_longer_than_table_extra_ignored(hub):
    hub.add_samples(mk(2))
    hub.update_rows(mk(5, start=10))
    assert ids(hub) == ['S10', 'S11'] and hub.row_count() == 2
    assert hub.undo_label() == 'Update 2 rows'


def test_update_rows_does_not_autoid_and_columns_only_grow(hub):
    hub.add_samples([{'Sample_ID': 'a', 'x': 1}])
    hub.update_rows([{'y': 2}])
    # QUIRK: replacement row has no Sample_ID (no auto id), and 'x' stays in .columns
    assert hub.samples[0] == {'y': 2}
    assert hub.columns == {'Sample_ID', 'x', 'y'}
    assert hub.get_by_id('a') is None


def test_update_rows_empty_fires_event_no_history(hub):
    hub.add_samples(mk(2))
    hub.clear_history()
    rec = watch(hub)
    hub.update_rows([])
    assert rec.pop() == [('samples_updated',)] and not hub.can_undo()


# =========================================================================== delete_rows
def test_delete_rows_positions_shift_and_index_rebuilt(hub):
    hub.add_samples(mk(6))
    rec = watch(hub)
    hub.delete_rows([1, 3])
    assert ids(hub) == ['S0', 'S2', 'S4', 'S5']
    assert [hub.get_by_id(i) is hub.samples[k] for k, i in enumerate(ids(hub))] == [True] * 4
    assert hub.get_by_id('S1') is None and hub.get_by_id('S3') is None
    assert hub.id_to_index == {'S0': 0, 'S2': 1, 'S4': 2, 'S5': 3}
    assert rec.pop() == [('samples_deleted', 2)]
    assert hub.undo_label() == 'Delete 2 rows'


def test_delete_rows_invalid_duplicate_unsorted_indices(hub):
    hub.add_samples(mk(5))
    rec = watch(hub)
    hub.delete_rows([4, 99, -1, 1, 1])
    assert ids(hub) == ['S0', 'S2', 'S3']
    # QUIRK: the event carries len(indices) of the RAW argument (5), not the 2 rows removed
    assert rec.pop() == [('samples_deleted', 5)]
    assert hub.undo_label() == 'Delete 2 rows'


def test_delete_rows_empty_marks_unsaved_but_no_history(hub):
    hub.add_samples(mk(2))
    hub.mark_saved()
    hub.clear_history()
    rec = watch(hub)
    hub.delete_rows([])
    hub.delete_rows([50])
    # QUIRK: no-op deletes still notify and mark unsaved
    assert rec.pop() == [('samples_deleted', 0), ('samples_deleted', 1)]
    assert hub.has_unsaved_changes() and not hub.can_undo()
    assert hub.undo_label() is None and hub.undo() is None


def test_delete_rows_accepts_set_and_tuple_not_generator(hub):
    hub.add_samples(mk(6))
    hub.delete_rows({0, 1})
    hub.delete_rows((0,))
    assert ids(hub) == ['S3', 'S4', 'S5']
    # QUIRK: a generator is consumed by sorted({..}) and then len(indices) raises
    #        AFTER the rows were already removed (state changed, no event)
    rec = watch(hub)
    assert raises(TypeError, hub.delete_rows, (i for i in [0]))
    assert ids(hub) == ['S4', 'S5'] and rec.pop() == []


def test_delete_rows_columns_rebuilt_and_restored_on_undo(hub):
    hub.add_samples([{'Sample_ID': 'a', 'x': 1}, {'Sample_ID': 'b', 'y': 1}])
    hub.delete_rows([1])
    assert hub.columns == {'Sample_ID', 'x'}
    hub.undo()
    assert hub.columns == {'Sample_ID', 'x', 'y'}
    hub.redo()
    assert hub.columns == {'Sample_ID', 'x'}


def test_delete_rows_undo_restores_exact_positions_small_and_large(hub):
    for n, victims in ((12, [0, 5, 11]), (40, list(range(0, 40, 3)))):    # <=8 and >8 code paths
        hub.clear_all()
        hub.clear_history()
        hub.add_samples(mk(n))
        before = snap(hub)
        hub.delete_rows(victims)
        assert hub.row_count() == n - len(victims)
        after = snap(hub)
        hub.undo()
        assert snap(hub) == before
        assert [hub.get_by_id(f'S{i}') is hub.samples[i] for i in range(n)] == [True] * n
        hub.redo()
        assert snap(hub) == after
        assert hub.id_to_index == {r['Sample_ID']: i for i, r in enumerate(hub.samples)}


def test_delete_all_rows(hub):
    hub.add_samples(mk(3))
    hub.delete_rows([0, 1, 2])
    assert hub.row_count() == 0 and hub.columns == set() and hub.id_to_index == {}
    hub.undo()
    assert ids(hub) == ['S0', 'S1', 'S2'] and hub.columns == {'Sample_ID', 'v'}


# =========================================================================== clear_all
def test_clear_all_resets_everything_and_notifies(hub):
    hub.add_samples(mk(3))
    hub.column_order = ['v', 'Sample_ID']
    rec = watch(hub)
    hub.clear_all()
    assert hub.samples == [] and hub.columns == set() and hub.id_to_index == {}
    assert hub.row_count() == 0 and hub.get_by_id('S0') is None
    assert hub.column_order == []                         # regenerates from (empty) columns
    assert rec.pop() == [('samples_cleared',)]
    assert hub.undo_label() == 'Clear all data'


def test_clear_all_on_empty_hub(hub):
    rec = watch(hub)
    hub.clear_all()
    # QUIRK: fires 'samples_cleared' and marks unsaved even though nothing changed; no history
    assert rec.pop() == [('samples_cleared',)] and hub.has_unsaved_changes() and not hub.can_undo()


def test_clear_all_undo_redo_restores_everything(hub):
    hub.add_samples(mk(4, extra='e'))
    hub.column_order = ['v', 'extra', 'Sample_ID']
    before = snap(hub)
    rec = watch(hub)
    hub.clear_all()
    assert hub.undo() == 'Clear all data'
    assert rec.pop() == [('samples_cleared',), ('samples_added', 0, 4)]
    assert snap(hub) == before
    assert hub.redo() == 'Clear all data'
    assert rec.pop() == [('samples_cleared',)]
    assert hub.samples == [] and hub.column_order == []


# =========================================================================== alias identity
def test_get_all_is_live_list_and_aliases_stay_stable(hub):
    s_alias, c_alias = hub.samples, hub.columns
    assert hub.get_all() is hub.samples                   # LIVE list, not a copy
    hub.add_samples(mk(10))
    assert hub.get_all() is s_alias
    with quiet():
        hub.update_row(0, {'zz': 1})
    hub.update_rows(mk(2, start=20))
    hub.delete_rows([0, 1, 2])
    hub.delete_rows(list(range(0, 7)))                    # the "large" in-place path
    hub.clear_all()
    assert hub.samples is s_alias and hub.get_all() is s_alias and hub.columns is c_alias
    assert len(s_alias) == 0
    n_undo = 0
    while hub.can_undo():
        hub.undo()
        n_undo += 1
        assert hub.samples is s_alias and hub.get_all() is s_alias and hub.columns is c_alias
    assert n_undo >= 5 and hub.row_count() == 0
    while hub.can_redo():
        hub.redo()
        assert hub.samples is s_alias and hub.columns is c_alias
    assert hub.row_count() == 0                           # redo of the clear last
    hub.undo()
    assert hub.samples is s_alias and len(s_alias) == hub.row_count() > 0   # alias sees restored rows
    # QUIRK: id_to_index is REPLACED (not mutated) by delete/rebuild paths - do not alias it.


def test_get_all_alias_sees_rows_added_later(hub):
    a = hub.get_all()
    hub.add_samples(mk(2))
    assert len(a) == 2 and a[0] is hub.samples[0]


# =========================================================================== readers
def test_get_page_get_selected_row_count(hub):
    hub.add_samples(mk(7))
    assert [r['v'] for r in hub.get_page(0, 3)] == [0, 1, 2]
    assert [r['v'] for r in hub.get_page(2, 3)] == [6]
    assert hub.get_page(3, 3) == [] and hub.get_page(-1, 3) == []
    assert len(hub.get_page(0)) == 7                      # default page size 50
    pg = hub.get_page(0, 3)
    assert pg is not hub.samples and pg[0] is hub.samples[0]     # new list, same row objects
    assert [r['v'] for r in hub.get_selected([5, 99, -1, 0, 5])] == [5, 0, 5]
    assert hub.get_selected([]) == []
    assert hub.row_count() == 7


def test_get_by_id_returns_row_object(hub):
    hub.add_samples(mk(3))
    r = hub.get_by_id('S1')
    assert r is hub.samples[1]
    r['v'] = 'changed'                                    # direct mutation is visible (untracked)
    assert hub.samples[1]['v'] == 'changed'


# =========================================================================== merge_rows
def test_merge_rows_updates_and_adds_one_operation(hub):
    hub.add_samples(mk(3))
    hub.clear_history()
    rec = watch(hub)
    res = hub.merge_rows([(0, {'v': 'u', 'n': 1}), (2, {'v': 'w'}), (99, {'v': 'bad'}), (1, {})],
                         [{'Sample_ID': 'N1', 'v': 'new'}, {'Sample_ID': 'N2'}])
    assert res == (2, 2)                                  # out-of-range / empty updates not counted
    assert hub.row_count() == 5 and ids(hub) == ['S0', 'S1', 'S2', 'N1', 'N2']
    assert hub.samples[0]['v'] == 'u' and hub.samples[2]['v'] == 'w' and 'n' in hub.columns
    assert rec.pop() == [('samples_updated',), ('samples_added', 3, 2)]
    assert hub.history() == ['Merge: 4 updated, 2 added']   # label counts the REQUESTED updates
    assert hub.undo() == 'Merge: 4 updated, 2 added'
    assert ids(hub) == ['S0', 'S1', 'S2'] and hub.samples[0]['v'] == 0 and 'n' not in hub.columns
    assert rec.pop() == [('samples_updated',)]
    hub.redo()
    assert hub.row_count() == 5 and hub.samples[0]['v'] == 'u'


def test_merge_rows_variants(hub):
    hub.add_samples(mk(2))
    rec = watch(hub)
    assert hub.merge_rows([], []) == (0, 0) and hub.merge_rows(None, None) == (0, 0)
    assert rec.pop() == []
    assert hub.merge_rows([(0, {'v': 'a'})], []) == (1, 0)
    assert rec.pop() == [('samples_updated',)]
    assert hub.merge_rows([], [{'Sample_ID': 'Z'}], label='custom') == (0, 1)
    assert rec.pop() == [('samples_added', 2, 1)]
    assert hub.undo_label() == 'custom'
    assert hub.merge_rows([(99, {'v': 1})], []) == (0, 0)
    # QUIRK: only-invalid updates: no event from the update branch and no history entry
    assert rec.pop() == [] and hub.undo_label() == 'custom'


def test_merge_rows_inside_outer_operation_outer_label_wins(hub):
    hub.add_samples(mk(2))
    hub.clear_history()
    with hub.operation('Import merge'):                   # how import_merge.py calls it
        hub.merge_rows([(0, {'v': 'm'})], [{'Sample_ID': 'N'}], label='inner')
    assert hub.history() == ['Import merge']
    hub.undo()
    assert ids(hub) == ['S0', 'S1'] and hub.samples[0]['v'] == 0


def test_merge_rows_sample_id_change_updates_index(hub):
    hub.add_samples(mk(2))
    hub.merge_rows([(1, {'Sample_ID': 'M1'})], [])
    assert hub.get_by_id('M1') is hub.samples[1] and hub.get_by_id('S1') is None
    hub.undo()
    assert hub.get_by_id('S1') is hub.samples[1] and hub.get_by_id('M1') is None


# =========================================================================== operation()
def test_operation_groups_into_one_entry(hub):
    rec = watch(hub)
    with hub.operation('Big edit'):
        hub.add_samples(mk(3))
        with quiet():
            hub.update_row(0, {'v': 'x'})
        with hub.operation('nested'):                     # re-entrant
            hub.delete_rows([2])
        assert hub.undo() is None and hub.redo() is None  # no undo/redo while building
        assert not hub.can_undo()
    # events are NOT deferred: each mutator fires immediately
    assert rec.pop() == [('samples_added', 0, 3), ('update', 0), ('samples_deleted', 1)]
    assert hub.history() == ['Big edit'] and hub.undo_label() == 'Big edit'
    assert hub.undo() == 'Big edit'
    assert hub.row_count() == 0 and hub.columns == set()
    assert rec.pop() == [('samples_updated',)]            # mixed kinds -> generic event
    assert hub.redo() == 'Big edit'
    assert ids(hub) == ['S0', 'S1'] and hub.samples[0]['v'] == 'x'


def test_operation_empty_makes_no_entry_and_label_default(hub):
    with hub.operation():
        pass
    assert not hub.can_undo()
    with hub.operation():
        hub.add_samples(mk(1))
    assert hub.history() == ['Edit']                       # outer default label wins over 'Add 1 row'


def test_operation_commits_even_if_block_raises(hub):
    try:
        with hub.operation('boom'):
            hub.add_samples(mk(2))
            raise ValueError('x')
    except ValueError:
        pass
    assert hub.history() == ['boom'] and hub.row_count() == 2     # QUIRK: no rollback, still undoable
    hub.undo()
    assert hub.row_count() == 0


def test_operation_add_then_add_event_args_on_undo_redo(hub):
    with hub.operation('two adds'):
        hub.add_samples(mk(2))
        hub.add_samples(mk(3, start=2))
    rec = watch(hub)
    hub.undo()
    assert rec.pop() == [('samples_deleted', 5)]
    hub.redo()
    assert rec.pop() == [('samples_added', 0, 5)]
    assert ids(hub) == ['S0', 'S1', 'S2', 'S3', 'S4']


def test_operation_clear_then_add_undo(hub):
    hub.add_samples(mk(3))
    before = snap(hub)
    with hub.operation('replace all'):
        hub.clear_all()
        hub.add_samples(mk(2, start=10))
    assert ids(hub) == ['S10', 'S11']
    hub.undo()
    assert snap(hub) == before
    hub.redo()
    assert ids(hub) == ['S10', 'S11']


# =========================================================================== column_order
def test_column_order_setter_is_undoable_and_silent(hub):
    hub.add_samples([{'Sample_ID': 'a', 'x': 1, 'y': 2}])
    rec = watch(hub)
    hub.mark_saved()
    hub.column_order = ['y', 'x', 'Sample_ID']
    assert hub.column_order == ['y', 'x', 'Sample_ID']
    # QUIRK: setter fires NO observer event and does NOT mark the hub unsaved
    assert rec.pop() == [] and not hub.has_unsaved_changes()
    assert hub.undo_label() == 'Change column order'
    hub.undo()
    assert rec.pop() == [('samples_updated',)]
    assert hub.column_order == ['Sample_ID', 'x', 'y']    # old value was never set -> regenerated sorted
    hub.redo()
    assert hub.column_order == ['y', 'x', 'Sample_ID']
    assert rec.pop() == [('samples_updated',)]


def test_column_order_setter_aliases_callers_list_and_accepts_anything(hub):
    hub.add_samples([{'a': 1}])
    o = ['Sample_ID', 'a']
    hub.column_order = o
    o.append('ghost')
    # QUIRK: the caller's list is stored by reference; no validation against columns
    assert hub.column_order == ['Sample_ID', 'a', 'ghost']
    assert hub.column_order is o


def test_column_order_undo_to_previous_explicit_order(hub):
    hub.add_samples([{'a': 1, 'b': 2}])
    hub.column_order = ['b', 'a', 'Sample_ID']
    hub.column_order = ['a', 'b', 'Sample_ID']
    hub.undo()
    assert hub.column_order == ['b', 'a', 'Sample_ID']
    hub.undo()
    hub.redo()
    hub.redo()
    assert hub.column_order == ['a', 'b', 'Sample_ID']


# =========================================================================== history
def test_undo_redo_empty_and_redo_cleared_by_new_edit(hub):
    assert hub.undo() is None and hub.redo() is None
    assert hub.undo_label() is None and hub.redo_label() is None
    assert hub.history() == [] and hub.redo_history() == []
    hub.add_samples(mk(1))
    hub.add_samples(mk(1, start=1))
    hub.undo()
    assert hub.can_redo() and hub.redo_label() == 'Add 1 row' and hub.redo_history() == ['Add 1 row']
    hub.add_samples(mk(1, start=7))
    assert not hub.can_redo() and hub.redo() is None


def test_history_labels_newest_first_and_limit_arg(hub):
    for i in range(4):
        hub.add_samples(mk(i + 1, start=100 * i))
    assert hub.history() == ['Add 4 rows', 'Add 3 rows', 'Add 2 rows', 'Add 1 row']
    assert hub.history(2) == ['Add 4 rows', 'Add 3 rows']
    assert hub.history(0) == []


def test_history_limit_default_50_and_set_history_limit(hub):
    for i in range(60):
        hub.add_samples([{'Sample_ID': f'k{i}'}])
    assert len(hub.history()) == 50                        # default limit
    assert hub.history()[-1] == 'Add 1 row'
    hub.set_history_limit(3)
    assert len(hub.history()) == 3
    n = 0
    while hub.undo():
        n += 1
    assert n == 3 and hub.row_count() == 57               # older steps are gone for good
    hub.set_history_limit(0)                              # clamped to >= 1
    hub.add_samples([{'Sample_ID': 'p'}])
    hub.add_samples([{'Sample_ID': 'q'}])
    assert len(hub.history()) == 1


def test_history_limit_also_trims_redo_stack(hub):
    for i in range(5):
        hub.add_samples([{'Sample_ID': f'k{i}'}])
    while hub.undo():
        pass
    assert len(hub.redo_history()) == 5
    hub.set_history_limit(2)
    assert len(hub.redo_history()) == 2 and hub.history() == []


def test_history_byte_budget_keeps_at_least_one(hub):
    hub.set_history_limit(50, 0)                           # 0 MB budget
    for i in range(5):
        hub.add_samples(mk(20, start=i * 20))
    assert len(hub.history()) == 1                         # newest entry always survives
    assert hub.history_size_mb() >= 0
    hub.set_history_limit(50, 200)
    for i in range(3):
        hub.add_samples([{'Sample_ID': f'z{i}'}])
    assert len(hub.history()) == 4
    assert hub.history_size_mb() > 0


def test_history_disabled(hub):
    hub.add_samples(mk(2))
    assert hub.can_undo()
    hub.history_enabled = False
    hub.add_samples(mk(1, start=5))                        # untracked
    # any mutator enters operation(): with history off that WIPES the old history
    assert hub.row_count() == 3 and not hub.can_undo() and not hub.can_redo()
    hub.history_enabled = True
    hub.add_samples(mk(1, start=7))
    assert hub.can_undo()
    hub.history_enabled = False
    with hub.operation('x'):
        pass
    assert not hub.can_undo() and not hub.can_redo()
    hub.delete_rows([0])
    assert hub.undo() is None and hub.row_count() == 3
    hub.history_enabled = True
    hub.add_samples(mk(1, start=9))
    assert hub.can_undo()


def test_clear_history(hub):
    hub.add_samples(mk(1))
    hub.add_samples(mk(1, start=1))
    hub.undo()
    hub.clear_history()
    assert not hub.can_undo() and not hub.can_redo()
    assert hub.row_count() == 1                            # data untouched


def test_every_mutator_undo_redo_roundtrip(hub):
    hub.add_samples(mk(5, g='a'))
    hub.clear_history()
    steps = [
        lambda: hub.add_samples([{'Sample_ID': 'N', 'new': 1}]),
        lambda: hub.add_row({'Sample_ID': 'N2'}),
        lambda: hub.update_row(1, {'v': 'u', 'c2': 1}),
        lambda: hub.update_rows([{'Sample_ID': 'R0', 'rr': 1}, {'Sample_ID': 'R1'}]),
        lambda: hub.delete_rows([0, 3]),
        lambda: hub.merge_rows([(0, {'mm': 1})], [{'Sample_ID': 'M'}]),
        lambda: setattr(hub, 'column_order', ['Sample_ID', 'v']),
        lambda: hub.clear_all(),
    ]
    states = [snap(hub)]
    for s in steps:
        with quiet():
            s()
        states.append(snap(hub))
    for i in range(len(steps), 0, -1):
        assert hub.undo() is not None
        assert snap(hub) == states[i - 1], f'undo step {i}'
        assert hub.id_to_index == {r['Sample_ID']: j for j, r in reversed(list(enumerate(hub.samples)))}
    assert hub.undo() is None
    for i in range(1, len(steps) + 1):
        assert hub.redo() is not None
        assert snap(hub) == states[i], f'redo step {i}'
    assert hub.redo() is None


def test_undo_marks_unsaved(hub):
    hub.add_samples(mk(1))
    hub.mark_saved()
    assert not hub.has_unsaved_changes()
    hub.undo()
    assert hub.has_unsaved_changes()


# =========================================================================== listeners / observers
def test_history_listener_calls(hub):
    calls = []
    hub.register_history_listener(lambda: calls.append(1))
    rec = watch(hub)
    hub.add_samples(mk(2))
    assert len(calls) == 1 and rec.events                  # one commit -> one call, no args
    with hub.operation('g'):
        hub.add_samples(mk(1, start=2))
        with quiet():
            hub.update_row(0, {'v': 1})
    assert len(calls) == 2                                 # grouped -> single call
    hub.undo()
    assert len(calls) == 3
    hub.redo()
    assert len(calls) == 4
    hub.set_history_limit(10)
    assert len(calls) == 5
    hub.clear_history()
    assert len(calls) == 6
    hub.delete_rows([])                                    # no entry committed
    hub.undo()                                             # nothing to undo
    assert len(calls) == 6


def test_history_listener_not_an_observer_and_errors_swallowed(hub):
    rec = watch(hub)
    good = []

    def bad():
        raise RuntimeError('listener boom')
    hub.register_history_listener(bad)
    hub.register_history_listener(lambda: good.append(1))
    with quiet():
        hub.add_samples(mk(1))
    assert good == [1]                                     # later listeners still run
    n = len(rec.events)
    hub.undo()
    assert len(rec.events) == n + 1                        # only the data event, nothing extra from history


def test_observers_exact_events(hub):
    rec = watch(hub)
    hub.add_samples(mk(3))
    with quiet():
        hub.update_row(0, {'v': 'x'})
    hub.update_rows([{'Sample_ID': 'S0', 'v': 1}])
    hub.delete_rows([1])
    hub.merge_rows([(0, {'v': 2})], [{'Sample_ID': 'N'}])
    hub.clear_all()
    assert rec.pop() == [('samples_added', 0, 3), ('update', 0), ('samples_updated',),
                         ('samples_deleted', 1), ('samples_updated',), ('samples_added', 2, 1),
                         ('samples_cleared',)]
    # undo/redo event table (see module docstring of data_hub)
    hub.undo()                                             # clear
    assert rec.pop() == [('samples_added', 0, 3)]          # rows left before the clear: S0, S2, N
    hub.undo()                                             # merge (cells+add -> generic)
    assert rec.pop() == [('samples_updated',)]
    hub.undo()                                             # delete
    assert rec.pop() == [('samples_updated',)]
    hub.undo()                                             # update_rows
    hub.undo()                                             # update_row
    assert rec.pop() == [('samples_updated',), ('samples_updated',)]
    hub.undo()                                             # add
    assert rec.pop() == [('samples_deleted', 3)]
    hub.redo()
    assert rec.pop() == [('samples_added', 0, 3)]


def test_notify_helpers_and_observer_robustness(hub):
    rec = watch(hub)

    class NoHandler:
        pass

    class Boom:
        def on_data_changed(self, *a):
            raise RuntimeError('observer boom')
    hub.observers.append(NoHandler())
    hub.register_observer(Boom())
    rec2 = watch(hub)
    with quiet():
        hub.notify_all_observers('custom', 1, 2)
        hub.notify_observers()
        hub.notify_observers('e2', 'a')
        hub.add_samples(mk(1))
    assert rec.events == [('custom', 1, 2), ('samples_updated',), ('e2', 'a'), ('samples_added', 0, 1)]
    assert rec2.events == rec.events                       # an exploding observer does not block later ones


def test_unsaved_flags(hub):
    assert not hub.has_unsaved_changes()
    hub.add_samples(mk(1))
    assert hub.has_unsaved_changes()
    hub.mark_saved()
    assert not hub.has_unsaved_changes()
    hub.mark_unsaved()
    assert hub.has_unsaved_changes()


# =========================================================================== rows are dicts
def _row_hub(make):
    h = make()
    h.add_samples([
        {'Sample_ID': 'r1', 'int': 3, 'float': 2.5, 'str': 'x', 'empty': '', 'none': None, 'zero': 0,
         'bool': True, 'he': 'שלום עולם', 'ar': 'مرحبا بالعالم', 'mix': 'abc שלום 123'},
        {'Sample_ID': 'r2', 'int': 4},
    ])
    return h


def test_row_is_dict_like(make):
    hub = _row_hub(make)
    r = hub.samples[0]
    assert isinstance(r, dict)
    assert list(r) == ['Sample_ID', 'int', 'float', 'str', 'empty', 'none', 'zero', 'bool', 'he', 'ar', 'mix']
    assert list(r.keys()) == list(r) and len(r) == 11
    assert [k for k, _ in r.items()] == list(r) and len(list(r.values())) == 11
    assert r.get('int') == 3 and r.get('nope') is None and r.get('nope', 'd') == 'd'
    assert 'int' in r and 'nope' not in r
    assert r['Sample_ID'] == 'r1'
    assert raises(KeyError, lambda: r['nope'])
    c = r.copy()
    assert c == r and c is not r and type(c) is dict
    assert dict(r) == r and {**r} == r
    assert dict(r) is not r
    r2 = dict(r)
    r2['int'] = 99
    assert r['int'] == 3
    assert list(hub.samples[1]) == ['Sample_ID', 'int']
    assert hub.samples[0] == dict(hub.samples[0])


def test_row_missing_vs_empty_vs_none(make):
    hub = _row_hub(make)
    r = hub.samples[0]
    assert 'empty' in r and r['empty'] == '' and r['empty'] is not None
    assert 'none' in r and r['none'] is None
    assert 'zero' in r and r['zero'] == 0 and r['zero'] is not None and r['zero'] != ''
    assert 'missing' not in r and r.get('missing') is None
    r2 = hub.samples[1]
    assert 'none' not in r2 and 'empty' not in r2          # sparse rows stay sparse (no padding)
    assert r2.get('empty', 'dflt') == 'dflt'
    assert {'none', 'empty'} <= hub.columns                # but the columns exist table-wide
    assert len(r2) == 2


def test_row_value_types_preserved(make):
    hub = _row_hub(make)
    r = hub.samples[0]
    assert type(r['int']) is int and r['int'] == 3
    assert type(r['float']) is float and r['float'] == 2.5
    assert type(r['str']) is str
    assert type(r['bool']) is bool and r['bool'] is True   # bool is not coerced to int
    assert r['none'] is None
    big = 2 ** 70
    hub.add_samples([{'Sample_ID': 'b', 'big': big, 'tiny': 1e-300, 'neg': -0.0, 'ws': '  pad \n'}])
    b = hub.get_by_id('b')
    assert b['big'] == big and type(b['big']) is int
    assert b['tiny'] == 1e-300 and b['ws'] == '  pad \n'     # whitespace is never stripped
    hub.add_samples([{'Sample_ID': 'n', 'nan': float('nan')}])
    assert hub.get_by_id('n')['nan'] != hub.get_by_id('n')['nan']      # NaN survives as NaN


def test_row_unicode_roundtrip_through_update_and_json(make):
    hub = _row_hub(make)
    r = hub.get_by_id('r1')
    assert r['he'] == 'שלום עולם' and r['ar'] == 'مرحبا بالعالم' and r['mix'] == 'abc שלום 123'
    with quiet():
        hub.update_row(1, {'he2': 'עברית', 'ar2': 'عربى', 'e': 'é😀'})
    r2 = hub.get_by_id('r2')
    assert (r2['he2'], r2['ar2'], r2['e']) == ('עברית', 'عربى', 'é😀')
    txt = json.dumps(list(hub.samples), ensure_ascii=False)
    assert 'שלום עולם' in txt
    assert json.loads(txt) == list(hub.samples)
    assert json.loads(json.dumps(list(hub.samples))) == list(hub.samples)      # ascii-escaped too
    assert hub.get_by_id('r1')['he'] == 'שלום עולם'
    hub.add_samples([{'Sample_ID': 'שלום', 'v': 1}])
    assert hub.get_by_id('שלום')['v'] == 1                 # unicode IDs index fine


def test_row_json_dumps_and_equality(make):
    hub = _row_hub(make)
    r = hub.samples[1]
    assert json.dumps(r) == '{"Sample_ID": "r2", "int": 4}'
    assert json.dumps(hub.samples[0], sort_keys=True).startswith('{"Sample_ID": "r1"')
    assert json.loads(json.dumps(hub.samples[0])) == hub.samples[0]
    assert hub.samples[1] == {'Sample_ID': 'r2', 'int': 4}
    assert hub.samples[1] == {'int': 4, 'Sample_ID': 'r2'}  # key order does not affect ==
    assert list(hub.samples[1].items()) == [('Sample_ID', 'r2'), ('int', 4)]    # but is observable


def test_row_key_order_insertion_after_update(make):
    hub = make()
    hub.add_samples([{'z': 1, 'Sample_ID': 'a', 'b': 2}])
    assert list(hub.samples[0]) == ['z', 'Sample_ID', 'b']
    with quiet():
        hub.update_row(0, {'b': 3, 'new': 4})
    assert list(hub.samples[0]) == ['z', 'Sample_ID', 'b', 'new']     # existing keys keep position
    hub.undo()
    assert list(hub.samples[0]) == ['z', 'Sample_ID', 'b']
    hub.redo()
    assert list(hub.samples[0]) == ['z', 'Sample_ID', 'b', 'new']


def test_row_mutation_in_place_is_visible(make):
    hub = make()
    hub.add_samples(mk(2))
    hub.samples[0]['v'] = 'direct'
    assert hub.get_by_id('S0')['v'] == 'direct'
    hub.samples[0]['brand_new'] = 1
    # QUIRK: direct edits bypass hub bookkeeping -> columns/history unaware
    assert 'brand_new' not in hub.columns and len(hub.history()) == 1


# =========================================================================== samples is a list
def test_samples_list_read_api(make):
    hub = make()
    hub.add_samples(mk(5))
    s = hub.samples
    assert len(s) == 5 and bool(s) is True and s
    assert s[0]['v'] == 0 and s[-1]['v'] == 4 and s[-5]['v'] == 0
    assert raises(IndexError, lambda: s[5]) and raises(IndexError, lambda: s[-6])
    assert [r['v'] for r in s[1:3]] == [1, 2] and [r['v'] for r in s[::2]] == [0, 2, 4]
    assert [r['v'] for r in s[::-1]] == [4, 3, 2, 1, 0] and s[10:] == [] and s[-2:] == s[3:]
    assert isinstance(s[1:3], list) and s[1:3][0] is s[1]
    assert [r['v'] for r in s] == [0, 1, 2, 3, 4]
    assert s[2] in s and {'Sample_ID': 'S2', 'v': 2} in s and {'nope': 1} not in s
    assert list(enumerate(s))[3] == (3, s[3])
    assert [r['v'] for r in sorted(s, key=lambda r: -r['v'])] == [4, 3, 2, 1, 0]
    assert sorted(s, key=lambda r: r['v']) == list(s)
    assert [r['v'] for r in reversed(s)] == [4, 3, 2, 1, 0]
    assert list(s) == s and list(s) is not s and len(list(s)) == 5
    assert (s + [{'x': 1}])[-1] == {'x': 1} and len(s + s) == 10
    assert s.index(s[3]) == 3 and s.count(s[3]) == 1
    assert [r['v'] for r in list(map(dict, s))] == [0, 1, 2, 3, 4]
    assert any(r['v'] == 4 for r in s) and all('Sample_ID' in r for r in s)
    assert max(s, key=lambda r: r['v'])['v'] == 4
    assert s == list(s) and s != []
    assert isinstance(s, list)
    assert hub.get_all() is s


def test_samples_empty_hub_is_falsy(make):
    hub = make()
    assert len(hub.samples) == 0 and not hub.samples and list(hub.samples) == [] and hub.samples == []
    assert raises(IndexError, lambda: hub.samples[0])
    assert hub.samples[:] == [] and list(reversed(hub.samples)) == [] and sorted(hub.samples) == []


def test_samples_list_mutating_api_bypasses_hub(make):
    """Direct list mutation WORKS on the list backend but is untracked (no ids/columns/history/events)."""
    hub = make()
    hub.add_samples(mk(3))
    rec = watch(hub)
    s = hub.samples
    s.append({'Sample_ID': 'A', 'q': 1})
    assert len(s) == 4 and rec.pop() == []
    # QUIRK: bypassed rows are invisible to the id index and column set
    assert hub.get_by_id('A') is None and 'q' not in hub.columns and hub.row_count() == 4
    s.extend([{'Sample_ID': 'B'}, {'Sample_ID': 'C'}])
    s.insert(0, {'Sample_ID': 'I'})
    assert ids(hub) == ['I', 'S0', 'S1', 'S2', 'A', 'B', 'C']
    last = s.pop()
    assert last['Sample_ID'] == 'C' and s.pop(0)['Sample_ID'] == 'I'
    s.remove(s[-1])
    s.sort(key=lambda r: r['Sample_ID'], reverse=True)
    assert ids(hub) == ['S2', 'S1', 'S0', 'A']
    s[0] = {'Sample_ID': 'rep'}
    del s[1]
    s[:] = s[:2]
    assert ids(hub) == ['rep', 'S0']
    s.reverse()
    assert ids(hub) == ['S0', 'rep']
    s.clear()
    assert hub.row_count() == 0 and hub.get_all() == [] and hub.samples is s


# =========================================================================== pandas
def test_pandas_roundtrip(make):
    if pd is None:
        return 'skip'
    hub = make()
    hub.add_samples([{'Sample_ID': 'a', 'n': 1, 'f': 1.5, 's': 'x', 'he': 'שלום'},
                     {'Sample_ID': 'b', 'n': 2, 'f': 2.5, 's': 'y', 'he': 'עולם'},
                     {'Sample_ID': 'c', 'n': 3, 'f': 3.5, 's': 'z', 'he': ''}])
    df = pd.DataFrame(hub.samples)
    assert list(df.columns) == ['Sample_ID', 'n', 'f', 's', 'he']
    assert df.shape == (3, 5) and df['n'].dtype.kind == 'i' and df['f'].dtype.kind == 'f'
    assert df.loc[0, 'he'] == 'שלום' and df.loc[2, 'he'] == ''
    back = df.to_dict('records')
    assert back == list(hub.samples)
    assert type(back[0]['n']) is int or int(back[0]['n']) == 1      # numpy scalar acceptable
    h2 = make()
    h2.add_samples(back)
    assert [dict(r) for r in h2.samples] == [dict(r) for r in hub.samples]
    # sparse rows -> NaN fill, union of columns in first-seen order
    hub.add_samples([{'Sample_ID': 'd', 'extra': 1}])
    df = pd.DataFrame(hub.samples)
    assert list(df.columns) == ['Sample_ID', 'n', 'f', 's', 'he', 'extra']
    assert df['n'].isna().tolist() == [False, False, False, True]
    assert pd.DataFrame(hub.get_page(1, 2)).shape[0] == 2
    assert len(pd.DataFrame(list(hub.samples))) == len(pd.DataFrame(hub.samples)) == 4


# =========================================================================== runner
def _params(fn):
    return list(inspect.signature(fn).parameters)


try:                                                       # pytest integration (optional)
    import pytest

    @pytest.fixture(params=list(BACKENDS))
    def make(request):
        return BACKENDS[request.param]

    @pytest.fixture
    def hub(make):
        return make()
except ImportError:
    pytest = None


def run_all(verbose=False):
    tests = [(n, f) for n, f in sorted(globals().items(), key=lambda kv: _lineno(kv[1]))
             if n.startswith('test_') and callable(f)]
    failures, ran, skipped = [], 0, 0
    t0 = time.time()
    for bname, factory in BACKENDS.items():
        for name, fn in tests:
            arg = _params(fn)[0]
            try:
                res = fn(factory() if arg == 'hub' else factory)
                if res == 'skip':
                    skipped += 1
                ran += 1
                if verbose:
                    print(f'  ok   [{bname}] {name}')
            except Exception:
                failures.append((bname, name, traceback.format_exc()))
                print(f'  FAIL [{bname}] {name}\n{traceback.format_exc()}')
    dt = time.time() - t0
    print(f'{ran} test runs over backends {list(BACKENDS)}: {len(failures)} failed, '
          f'{skipped} skipped, {dt:.1f}s')
    return not failures


def _lineno(f):
    try:
        return f.__code__.co_firstlineno
    except AttributeError:
        return 0


if __name__ == '__main__':
    ok = run_all(verbose='-v' in sys.argv)
    print('ALL OK' if ok else 'FAILURES')
    sys.exit(0 if ok else 1)
