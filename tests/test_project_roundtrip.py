#!/usr/bin/env python3
"""
Behaviour-pinning tests for the DATA part of project save/load
(features/project_manager.py), run against every hub backend from
test_hub_contract.BACKENDS with tkinter/ttkbootstrap stubbed out.

Run:  python3 -I tests/test_project_roundtrip.py     (prints ALL OK)

NOTE: nine tests that pinned the OLD save/load format (indent=2, 100 MB cap, double verify, escaped Hebrew,
shallow validation) were retired when save/load was rewritten on purpose; the new behaviour is covered by
tests/test_project_scale.py.
"""
import contextlib
import io
import json
import os
import sys
import tempfile
import time
import traceback
from pathlib import Path
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _p in (ROOT, HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from _stubs import import_with_stubs            # noqa: E402
from test_hub_contract import BACKENDS, Rec, mk, snap, quiet   # noqa: E402

(_pm,), _stubs = import_with_stubs('features.project_manager')
MB = _stubs['tkinter'].messagebox               # the object project_manager.messagebox points at
PM = _pm.ProjectManager
CAP = 100 * 1024 * 1024


class Env:
    """A ProjectManager on a stub app, run inside a private cwd (it creates ./backups, ./config)."""
    def __init__(self, factory):
        self.hub = factory()
        self.app = SimpleNamespace(data_hub=self.hub, root=SimpleNamespace(geometry=lambda *a: '800x600+0+0'))
        self.tmp = tempfile.TemporaryDirectory()
        self.old = os.getcwd()
        os.chdir(self.tmp.name)
        self.pm = PM(self.app)
        MB.reset_mock()
        self.path = str(Path(self.tmp.name) / 'p.stproj')

    def new_hub(self, factory):
        h = factory()
        pm = PM(SimpleNamespace(data_hub=h, root=SimpleNamespace(geometry=lambda *a: '1x1')))
        return h, pm

    def close(self):
        os.chdir(self.old)
        self.tmp.cleanup()


@contextlib.contextmanager
def env(factory):
    e = Env(factory)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            yield e
    finally:
        e.close()


def rich_rows():
    return [
        {'Sample_ID': 'a1', 'int': 3, 'float': 2.5, 'str': 'x', 'empty': '', 'none': None, 'he': 'שלום', 'ar': 'مرحبا'},
        {'Sample_ID': 'a2', 'int': -7, 'extra': 'only here', 'bool': True},
        {'Sample_ID': 'a1', 'dup': 'second a1'},                       # duplicate ID must survive
        {'zebra': 1, 'Sample_ID': 'z', 'apple': 2},                    # key order not alphabetical
    ]


def _roundtrip(factory, rows, order=None):
    with env(factory) as e:
        e.hub.add_samples(rows)
        if order:
            e.hub.column_order = order
        before = snap(e.hub)
        ok = e.pm.save_project(e.path)
        assert ok is True
        h2, pm2 = e.new_hub(factory)
        assert pm2.load_project(e.path) is True
        return before, snap(h2), h2, e


# ------------------------------------------------------------------------------ tests
def test_roundtrip_rows_columns_order_ids(factory):
    before, after, h2, _ = _roundtrip(factory, rich_rows(), ['zebra', 'Sample_ID', 'apple', 'int'])
    assert after == before
    assert [list(r) for r in h2.samples] == [list(r) for r in
                                              json.loads(json.dumps(rich_rows_with_ids()))]   # key order kept
    assert h2.column_order == ['zebra', 'Sample_ID', 'apple', 'int']
    assert h2.find_duplicate_ids() == {'a1': [0, 2]} and h2.get_by_id('a1')['int'] == 3


def rich_rows_with_ids():
    return rich_rows()


def test_roundtrip_types_and_unicode(factory):
    before, after, h2, e = _roundtrip(factory, rich_rows())
    r = h2.get_by_id('a1')
    assert type(r['int']) is int and type(r['float']) is float and type(r['str']) is str
    assert r['none'] is None and r['empty'] == '' and r['he'] == 'שלום' and r['ar'] == 'مرحبا'
    assert h2.samples[1]['bool'] is True
    assert 'empty' not in h2.samples[1] and 'none' not in h2.samples[1]      # sparse rows stay sparse


def test_roundtrip_float_int_distinction_and_json_limits(factory):
    with env(factory) as e:
        e.hub.add_samples([{'Sample_ID': 'f', 'one_f': 1.0, 'one_i': 1, 'big': 2 ** 70,
                            'nan': float('nan'), 'inf': float('inf'), 'tup': (1, 2)}])
        assert e.pm.save_project(e.path) is True
        h2, pm2 = e.new_hub(factory)
        assert pm2.load_project(e.path) is True
        r = h2.samples[0]
        assert type(r['one_f']) is float and type(r['one_i']) is int and r['big'] == 2 ** 70
        # QUIRK: json.dump writes bare NaN/Infinity (not valid JSON, but Python reads it back)
        assert r['nan'] != r['nan'] and r['inf'] == float('inf')
        # QUIRK: tuples silently become lists
        assert r['tup'] == [1, 2] and type(r['tup']) is list


def test_save_fails_cleanly_on_non_json_values(factory):
    with env(factory) as e:
        e.hub.add_samples([{'Sample_ID': 'x', 'when': {1, 2}}])      # a set is not JSON
        assert e.pm.save_project(e.path) is False
        assert MB.showerror.called and 'Save Error' in MB.showerror.call_args[0][0]
        assert not Path(e.path).exists()
        assert [p.name for p in Path(e.tmp.name).glob('*.tmp')] == []   # temp file cleaned up


def test_collect_uses_live_list_and_copies_column_order(factory):
    with env(factory) as e:
        e.hub.add_samples(mk(3))
        d = e.pm._collect_project_data()
        assert d['data']['samples'] is e.hub.get_all()                 # live list, not a copy
        assert d['data']['column_order'] == e.hub.column_order
        assert d['data']['column_order'] is not e.hub.column_order


def test_load_empty_project(factory):
    with env(factory) as e:
        e.pm.save_project(e.path)
        h2, pm2 = e.new_hub(factory)
        h2.add_samples(mk(2))
        assert pm2.load_project(e.path) is True
        assert h2.row_count() == 0 and h2.columns == set()


def test_load_assigns_ids_to_rows_without_them_and_keeps_given(factory):
    with env(factory) as e:
        Path(e.path).write_text(json.dumps({'metadata': {}, 'data': {'samples': [{'a': 1}, {'Sample_ID': 'q'}, {'a': 3}]}}))
        assert e.pm.load_project(e.path) is True
        assert [r['Sample_ID'] for r in e.hub.samples] == ['SAMPLE_0001', 'q', 'SAMPLE_0002']
        assert e.hub.column_order == ['Sample_ID', 'a']        # no column_order key -> default


def test_save_over_existing_creates_backup_and_prunes(factory):
    with env(factory) as e:
        e.hub.add_samples(mk(1))
        assert e.pm.save_project(e.path) is True
        assert list(Path('backups').glob('*.stproj')) == []     # first save: nothing to back up
        e.hub.add_samples(mk(1, start=5))
        assert e.pm.save_project(e.path) is True
        b = list(Path('backups').glob('p_backup_*.stproj'))
        assert len(b) == 1
        assert len(json.loads(b[0].read_text())['data']['samples']) == 1     # backup = previous version
        assert len(json.loads(Path(e.path).read_text())['data']['samples']) == 2
        for i in range(8):                                      # prune keeps the 5 newest
            Path('backups', f'old{i}.stproj').write_text('{}')
            os.utime(Path('backups', f'old{i}.stproj'), (1000 + i, 1000 + i))
        e.pm._cleanup_old_backups()
        assert len(list(Path('backups').glob('*.stproj'))) == 5
        assert e.pm.current_project_file == str(Path(e.path))


def test_save_returns_false_without_path(factory):
    with env(factory) as e:
        _stubs['tkinter'].filedialog.asksaveasfilename.return_value = ''
        assert e.pm.save_project() is False
        _stubs['tkinter'].filedialog.askopenfilename.return_value = ''
        assert e.pm.load_project() is False


def test_load_large_table_speed(factory):
    with env(factory) as e:
        rows = [{'Sample_ID': f'R{i}', 'v': i, 'f': i / 7, 's': 'txt %d' % i} for i in range(20000)]
        e.hub.add_samples(rows)
        t0 = time.time()
        assert e.pm.save_project(e.path) is True
        h2, pm2 = e.new_hub(factory)
        assert pm2.load_project(e.path) is True
        assert h2.row_count() == 20000 and h2.get_by_id('R19999')['v'] == 19999
        assert h2.samples[123]['f'] == 123 / 7                  # float repr round-trips exactly
        assert time.time() - t0 < 30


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
