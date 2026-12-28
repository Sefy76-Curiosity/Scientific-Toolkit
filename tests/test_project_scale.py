#!/usr/bin/env python3
"""
Tests for project save/load at scale (features/project_manager.py): streamed one-row-per-line layout,
streamed verification, load without the old 100 MB cap (advisory memory check instead), old-format files,
corrupt/truncated rejection, atomic save, auto-save skipping when nothing changed.
tkinter/ttkbootstrap are stubbed (real Tk dialogs are NOT exercised: messagebox is a mock).

Run:  python3 -I tests/test_project_scale.py      (prints ALL OK)
"""
import contextlib
import gc
import io
import json
import math
import os
import random
import sys
import tempfile
import time
import tracemalloc
import traceback
from pathlib import Path
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _p in (ROOT, HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from _stubs import import_with_stubs            # noqa: E402
from data_hub import DataHub                    # noqa: E402
from engines import user_data as UD             # noqa: E402

(_pm,), _stubs = import_with_stubs('features.project_manager')
MB = _stubs['tkinter'].messagebox
PM = _pm.ProjectManager


class Env:
    def __init__(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_cwd = os.getcwd()
        os.chdir(self.tmp.name)
        # save_project remembers the dialog folder in the settings file: keep that out of the real config/
        self.old_settings = UD._SETTINGS
        UD._SETTINGS = str(Path(self.tmp.name) / 'config' / 'user_settings.json')
        self.hub = DataHub()
        self.app = SimpleNamespace(data_hub=self.hub, root=SimpleNamespace(geometry=lambda *a: '800x600+0+0'))
        self.pm = PM(self.app)
        self.path = str(Path(self.tmp.name) / 'p.stproj')
        MB.reset_mock()
        MB.askyesno.return_value = True

    def fresh(self):
        h = DataHub()
        return h, PM(SimpleNamespace(data_hub=h, root=SimpleNamespace(geometry=lambda *a: '1x1')))

    def close(self):
        UD._SETTINGS = self.old_settings
        os.chdir(self.old_cwd)
        self.tmp.cleanup()


@contextlib.contextmanager
def env():
    e = Env()
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            yield e
    finally:
        e.close()


def synth(n, start=0, seed=1):
    """30 columns: Sample_ID + 8 text + 21 floats (the shape used for the measurements)."""
    r = random.Random(seed + start)
    out = []
    for i in range(start, start + n):
        d = {'Sample_ID': f'S{i:08d}'}
        for c in range(8):
            d[f'text{c}'] = f'site{r.randrange(500)} unit {r.randrange(10000)}'
        for c in range(21):
            d[f'val{c}'] = round(r.random() * 1000, 5)
        out.append(d)
    return out


def snap(hub):
    return (json.dumps(hub.samples, sort_keys=False), list(hub.column_order), sorted(hub.columns))


def rich_rows():
    return [
        {'Sample_ID': 'a1', 'int': 3, 'float': 2.5, 'one_f': 1.0, 'str': 'x', 'empty': '', 'none': None,
         'he': 'שלום עולם', 'ar': 'مرحبا بالعالم', 'big': 2 ** 70, 'neg': -7, 'nl': 'line1\nline2\t"q"\\'},
        {'Sample_ID': 'a2', 'int': -7, 'extra': 'only here', 'bool': True},
        {'Sample_ID': 'a1', 'dup': 'second a1'},
        {'zebra': 1, 'Sample_ID': 'z', 'apple': 2},
    ]


def write_old_format(path, hub_rows, column_order, ui=None):
    """The file exactly as the ORIGINAL save_project wrote it (json.dump(project_data, indent=2))."""
    data = {'metadata': {'version': '2.0', 'saved_at': '2026-01-01T00:00:00', 'app_version': '2.5'},
            'data': {'samples': hub_rows, 'column_order': column_order},
            'ui_state': ui if ui is not None else {'window': {'geometry': '800x600+0+0'}},
            'settings': {}}
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2)


# ---------------------------------------------------------------------------------------- tests
def test_roundtrip_exact():
    with env() as e:
        e.hub.add_samples(rich_rows())
        e.hub.column_order = ['zebra', 'Sample_ID', 'apple', 'int']
        before = snap(e.hub)
        assert e.pm.save_project(e.path) is True
        assert MB.showinfo.call_args[0][0].endswith('Success')
        h2, pm2 = e.fresh()
        assert pm2.load_project(e.path) is True
        assert snap(h2) == before
        assert [list(r) for r in h2.samples] == [list(r) for r in e.hub.samples]      # key order kept
        r = h2.get_by_id('a1')
        assert type(r['int']) is int and type(r['float']) is float and type(r['one_f']) is float
        assert r['none'] is None and r['empty'] == '' and r['he'] == 'שלום עולם' and r['ar'] == 'مرحبا بالعالم'
        assert r['big'] == 2 ** 70 and r['nl'] == 'line1\nline2\t"q"\\'
        assert h2.samples[1]['bool'] is True and 'empty' not in h2.samples[1]
        assert h2.find_duplicate_ids() == {'a1': [0, 2]}
        assert h2.column_order == ['zebra', 'Sample_ID', 'apple', 'int']
        assert not h2.has_unsaved_changes() and not h2.can_undo()


def test_file_layout_is_plain_json_one_row_per_line():
    with env() as e:
        rows = synth(7)
        rows[3]['he'] = 'ש' * 10
        e.hub.add_samples(rows)
        e.pm.save_project(e.path)
        raw = Path(e.path).read_bytes()
        d = json.loads(raw.decode('utf-8'))                    # what an OLD version does: one json.load
        assert set(d) == {'metadata', 'data', 'ui_state', 'settings', 'integrity'}
        assert d['data']['samples'] == rows and d['metadata']['version'] == '2.0'
        assert d['metadata']['row_count'] == 7 and d['integrity']['rows'] == 7
        lines = raw.decode('utf-8').split('\n')
        assert len(lines) == 1 + 7 + 1 + 1                     # header, 7 rows, tail, trailing newline
        assert all(json.loads(l.rstrip(',')) for l in lines[1:8])
        assert 'ש' * 10 in raw.decode('utf-8') and b'\\u05e9' not in raw       # Hebrew stored as UTF-8, not 6-byte escapes


def test_zero_and_one_row():
    for n in (0, 1, 2):
        with env() as e:
            e.hub.add_samples(synth(n))
            assert e.pm.save_project(e.path) is True
            h2, pm2 = e.fresh()
            assert pm2.load_project(e.path) is True and h2.row_count() == n


def test_block_boundaries():
    """Rows straddling the 1 MiB read blocks and the 5000-row write chunks."""
    with env() as e:
        old = (PM.BLOCK_BYTES, PM.WRITE_CHUNK_ROWS)
        PM.BLOCK_BYTES, PM.WRITE_CHUNK_ROWS = 4096, 7
        try:
            rows = synth(500)
            rows[10]['long'] = 'x' * 10000                    # a row bigger than a block
            e.hub.add_samples(rows)
            assert e.pm.save_project(e.path) is True
            h2, pm2 = e.fresh()
            assert pm2.load_project(e.path) is True
            assert h2.samples == rows
        finally:
            PM.BLOCK_BYTES, PM.WRITE_CHUNK_ROWS = old


def test_nan_inf_surrogate_and_nonstr_keys():
    with env() as e:
        e.hub.add_samples([{'Sample_ID': 'f', 'nan': float('nan'), 'inf': float('inf'), 'tup': (1, 2),
                            'sur': 'bad\ud800char', 1: 'int key'}, {'Sample_ID': 'g', 'v': 1}])
        assert e.pm.save_project(e.path) is True              # mixed str/int keys no longer break the save
        h2, pm2 = e.fresh()
        assert pm2.load_project(e.path) is True
        r = h2.samples[0]
        assert math.isnan(r['nan']) and r['inf'] == float('inf') and r['tup'] == [1, 2]
        assert r['sur'] == 'bad\ud800char' and r['1'] == 'int key'     # JSON turns the int key into '1'
        assert all(isinstance(c, str) for c in h2.column_order)


def test_old_format_file_loads():
    with env() as e:
        rows = rich_rows()
        for i, r in enumerate(rows):
            r.setdefault('Sample_ID', f'x{i}')
        write_old_format(e.path, rows, ['zebra', 'Sample_ID', 'apple'])
        assert Path(e.path).read_text(encoding='utf-8').startswith('{\n  "metadata"')
        assert e.pm.load_project(e.path) is True
        assert e.hub.samples == rows and e.hub.column_order == ['zebra', 'Sample_ID', 'apple']
        # a new save of the loaded table is in the new layout and still loads
        p2 = e.path + '2'
        assert e.pm.save_project(p2) is True and b'"rows-per-line/1"' in Path(p2).read_bytes()[:400]
        h2, pm2 = e.fresh()
        assert pm2.load_project(p2) is True and h2.samples == rows


def test_old_format_minimal_and_bad_structure_rejected_before_hub_touched():
    with env() as e:
        e.hub.add_samples(synth(3))
        before = snap(e.hub)
        p = Path(e.path)
        p.write_text(json.dumps({'metadata': {}, 'data': {'samples': [{'a': 1}, {'Sample_ID': 'q'}]}}))
        assert e.pm.load_project(e.path) is True and [r['Sample_ID'] for r in e.hub.samples] == ['SAMPLE_0001', 'q']
        e.hub.clear_all(); e.hub.add_samples(synth(3)); before = snap(e.hub)
        for text, needle in (('[1,2]', 'Invalid project file format'), ('{"data": {}}', 'Missing metadata'),
                             ('{"metadata": {}}', 'Missing data'), ('{not json', 'Invalid JSON'),
                             ('{"metadata": {}, "data": {"samples": 5}}', 'must be a list'),
                             ('{"metadata": {}, "data": {"samples": [1, 2]}}', 'not an object')):
            p.write_text(text)
            MB.reset_mock()
            assert e.pm.load_project(e.path) is False
            assert needle in MB.showerror.call_args[0][1], (text, MB.showerror.call_args)
            assert snap(e.hub) == before                      # hub untouched by every rejected file


def test_truncated_and_corrupt_rejected_hub_untouched():
    with env() as e:
        e.hub.add_samples(synth(300))
        e.pm.save_project(e.path)
        good = Path(e.path).read_bytes()
        e.hub.clear_all(); e.hub.add_samples(synth(5, start=900))
        before = snap(e.hub)
        events = []
        e.hub.register_observer(SimpleNamespace(on_data_changed=lambda *a: events.append(a)))
        lines = good.split(b'\n')
        cases = {
            'cut mid-row': good[:len(good) // 2],
            'cut before tail': b'\n'.join(lines[:-2]) + b'\n',
            'cut tail in half': good[:-80],
            'header only': lines[0] + b'\n',
            'empty file': b'',
            'row deleted': b'\n'.join(lines[:50] + lines[51:]),
            'digit flipped': good.replace(b'"val3":', b'"val3":9', 1),
            'garbage appended': good + b'garbage',
        }
        for name, blob in cases.items():
            Path(e.path).write_bytes(blob)
            MB.reset_mock()
            assert e.pm.load_project(e.path) is False, name
            assert MB.showerror.called, name
            assert snap(e.hub) == before and events == [], name
        Path(e.path).write_bytes(good)                        # and the intact file still loads
        assert e.pm.load_project(e.path) is True and e.hub.row_count() == 300


def test_verify_detects_damage():
    with env() as e:
        e.hub.add_samples(synth(50))
        data = e.pm._collect_project_data()
        tmp, stats = e.pm._write_atomic(e.path, data, verify=True)
        assert e.pm._verify_project_file(tmp, stats) is True
        raw = bytearray(Path(tmp).read_bytes())
        i = raw.index(b'"text1"') + 12
        raw[i] ^= 0x01                                        # one flipped bit, same length
        Path(tmp).write_bytes(bytes(raw))
        try:
            e.pm._verify_project_file(tmp, stats)
            raise AssertionError('damage not detected')
        except IOError:
            pass


def test_save_does_not_json_load_whole_file():
    with env() as e:
        e.hub.add_samples(synth(200))
        calls = []
        real_load, real_loads = _pm.json.load, _pm.json.loads
        _pm.json.load = lambda *a, **k: calls.append('load') or real_load(*a, **k)
        sizes = []
        _pm.json.loads = lambda s, *a, **k: sizes.append(len(s)) or real_loads(s, *a, **k)
        try:
            assert e.pm.save_project(e.path) is True
        finally:
            _pm.json.load, _pm.json.loads = real_load, real_loads
        assert calls == [] and max(sizes) < 2000               # only the small header/tail records are parsed


def test_save_memory_is_small():
    """Peak Python allocation while saving is bounded by one write chunk, not by the table size."""
    peaks = {}
    for n in (12000, 48000):
        with env() as e:
            e.hub.add_samples(synth(n))
            gc.collect()
            tracemalloc.start()
            try:
                assert e.pm.save_project(e.path) is True
                peaks[n] = tracemalloc.get_traced_memory()[1]
            finally:
                tracemalloc.stop()
            file_size = Path(e.path).stat().st_size
    assert peaks[48000] < 1.3 * peaks[12000] + 1_000_000, peaks    # 4x the rows, (almost) the same peak
    assert peaks[48000] < 0.6 * file_size, (peaks, file_size)       # the old code needed >= 1x the file/table


def test_progress_callbacks():
    with env() as e:
        e.hub.add_samples(synth(20000))
        seen = []
        assert e.pm.save_project(e.path, progress=lambda d, t: seen.append((d, t))) is True
        size = Path(e.path).stat().st_size
        assert len(seen) > 3 and seen[-1] == (size, size) and all(d <= t * 1.0001 + 1 for d, t in seen[-2:])
        seen2 = []
        h2, pm2 = e.fresh()
        assert pm2.load_project(e.path, progress=lambda d, t: seen2.append((d, t))) is True
        assert seen2 and seen2[-1] == (size, size)


def test_atomic_save_failure_leaves_old_file_intact():
    with env() as e:
        e.hub.add_samples(synth(40))
        assert e.pm.save_project(e.path) is True
        good = Path(e.path).read_bytes()
        e.hub.add_samples(synth(40, start=100))
        real = PM._write_project_stream

        def boom(self, fobj, data, progress=None):             # dies half way through the rows
            old = self.WRITE_CHUNK_ROWS
            self.WRITE_CHUNK_ROWS = 10
            try:
                return real(self, _Limited(fobj, 3), data, progress)
            finally:
                self.WRITE_CHUNK_ROWS = old

        class _Limited:
            def __init__(self, f, n): self.f, self.n = f, n
            def write(self, b):
                if self.n == 0:
                    raise OSError('disk full (simulated)')
                self.n -= 1
                return self.f.write(b)

        PM._write_project_stream = boom
        try:
            MB.reset_mock()
            assert e.pm.save_project(e.path) is False
            assert 'disk full' in MB.showerror.call_args[0][1]
        finally:
            PM._write_project_stream = real
        assert Path(e.path).read_bytes() == good
        assert list(Path(e.tmp.name).glob('*.tmp')) == []
        # failure of the final os.replace also keeps the old file
        real_replace = os.replace
        _pm.os.replace = lambda *a: (_ for _ in ()).throw(OSError('replace failed'))
        try:
            assert e.pm.save_project(e.path) is False
        finally:
            _pm.os.replace = real_replace
        assert Path(e.path).read_bytes() == good and list(Path(e.tmp.name).glob('*.tmp')) == []
        # non-JSON value: nothing written, old file intact
        e.hub.add_samples([{'Sample_ID': 'bad', 'v': {1, 2}}])
        assert e.pm.save_project(e.path) is False and Path(e.path).read_bytes() == good


def test_backup_of_previous_version():
    with env() as e:
        e.hub.add_samples(synth(3))
        e.pm.save_project(e.path)
        e.hub.add_samples(synth(2, start=10))
        e.pm.save_project(e.path)
        b = list(Path('backups').glob('p_backup_*.stproj'))
        assert len(b) == 1 and json.loads(b[0].read_text(encoding='utf-8'))['integrity']['rows'] == 3
        assert json.loads(Path(e.path).read_text(encoding='utf-8'))['integrity']['rows'] == 5


def test_load_events_once_unsaved_flag_and_column_order_validation():
    with env() as e:
        e.hub.add_samples(synth(4))
        e.pm.save_project(e.path)
        d = json.loads(Path(e.path).read_text(encoding='utf-8'))
        d['data']['column_order'] = ['val1', 'ghost', 5, 'Sample_ID', 'val1']
        write_old_format(e.path, d['data']['samples'], d['data']['column_order'])
        h2, pm2 = e.fresh()
        h2.add_samples(synth(2, start=50))
        ev = []
        h2.register_observer(SimpleNamespace(on_data_changed=lambda *a: ev.append(a)))
        assert pm2.load_project(e.path) is True
        assert ev == [('samples_cleared',), ('samples_added', 0, 4)]
        assert not h2.has_unsaved_changes() and not h2.can_undo()
        assert h2.column_order == ['val1', 'Sample_ID']          # non-str, unknown and duplicate entries dropped
        write_old_format(e.path, d['data']['samples'], 'nonsense')
        assert pm2.load_project(e.path) is True and h2.column_order == sorted(h2.columns)


def test_manual_save_marks_saved():
    with env() as e:
        e.hub.add_samples(synth(2))
        assert e.hub.has_unsaved_changes()
        e.pm.save_project(e.path)
        assert not e.hub.has_unsaved_changes()


def test_autosave_is_current_tracks_the_table():
    with env() as e:
        e.hub.add_samples(synth(50))
        rec = os.path.join(e.tmp.name, 'auto', 'recovery.stproj')
        assert e.pm.autosave_is_current(rec) is False          # nothing written yet
        e.pm.autosave_project(rec)
        assert e.pm.autosave_is_current(rec) is True
        e.hub.update_row(0, {'val0': -2.0})
        assert e.pm.autosave_is_current(rec) is False          # the table moved on: the backup is out of date
        e.pm.autosave_project(rec)
        assert e.pm.autosave_is_current(rec) is True
        os.remove(rec)
        assert e.pm.autosave_is_current(rec) is False


def _manager(e, rec):
    """An AutoSaveManager without its thread, window or start-up prompt."""
    import threading
    from features.auto_save import AutoSaveManager
    m = object.__new__(AutoSaveManager)
    m.app = e.app; m.recovery_file = Path(rec); m.last_auto_save = None
    m._save_lock = threading.Lock(); m._data_lock = threading.Lock(); m._shutdown_flag = False; m._after_ids = []
    m._safe_after_call = lambda *a, **k: None
    e.app.auto_save = m; e.app.project_manager = e.pm
    return m


def test_autosave_counts_as_saved_and_writes_the_project_file():
    with env() as e:
        e.hub.add_samples(synth(40))
        rec = os.path.join(e.tmp.name, 'auto', 'recovery.stproj')
        m = _manager(e, rec)
        assert e.hub.has_unsaved_changes()
        m._perform_auto_save()                                    # no project file yet: recovery copy, then counts as saved
        assert os.path.exists(rec) and not e.hub.has_unsaved_changes()
        proj = os.path.join(e.tmp.name, 'mine.stproj')
        assert e.pm.save_project(proj, quiet=True) is True
        e.pm.current_project_file = proj
        e.hub.update_row(0, {'val0': -7.0})
        assert e.hub.has_unsaved_changes()
        m._perform_auto_save()                                    # project open: auto-save writes the project file itself
        assert not e.hub.has_unsaved_changes() and not os.path.exists(rec)
        h2, pm2 = e.fresh()
        assert pm2.load_project(proj) is True and h2.get_all()[0]['val0'] == -7.0


def test_autosave_keeps_an_edit_made_while_it_writes():
    with env() as e:
        e.hub.add_samples(synth(20))
        proj = os.path.join(e.tmp.name, 'mine.stproj')
        e.pm.save_project(proj, quiet=True); e.pm.current_project_file = proj
        m = _manager(e, os.path.join(e.tmp.name, 'auto', 'recovery.stproj'))
        e.hub.update_row(0, {'val0': 1.0})
        orig = e.pm._collect_project_data
        def collect():
            d = orig(); time.sleep(0.01); e.hub.update_row(1, {'val0': 2.0}); return d    # an edit lands during the save
        e.pm._collect_project_data = collect
        m._perform_auto_save()
        assert e.hub.has_unsaved_changes()                        # the late edit is still reported as unsaved


def test_autosave_skips_when_unchanged():
    with env() as e:
        e.hub.add_samples(synth(100))
        rec = os.path.join(e.tmp.name, 'auto', 'recovery.stproj')
        assert e.pm.autosave_project(rec) is True
        m1 = os.stat(rec).st_mtime_ns
        time.sleep(0.02)
        assert e.pm.autosave_project(rec) is False and os.stat(rec).st_mtime_ns == m1     # nothing changed
        e.hub.update_row(0, {'val0': -1.0})                                              # a real change
        assert e.pm.autosave_project(rec) is True
        assert json.loads(Path(rec).read_text(encoding='utf-8'))['data']['samples'][0]['val0'] == -1.0
        assert e.pm.autosave_project(rec) is False
        e.hub.mark_saved(); e.hub.mark_unsaved()               # counter back to a value seen before: time stamp differs
        time.sleep(0.01); e.hub.mark_unsaved()
        assert e.pm.autosave_project(rec) is True
        assert e.pm.autosave_project(rec, force=True) is True
        os.remove(rec)
        assert e.pm.autosave_project(rec) is True              # recovery file gone -> rewritten
        meta = json.loads(Path(rec).read_text(encoding='utf-8'))['metadata']
        assert meta['auto_save'] is True and 'auto_save_time' in meta
        assert list(Path(rec).parent.glob('*.tmp')) == []
        h2, pm2 = e.fresh()
        assert pm2.load_project(rec) is True and h2.row_count() == 100


def test_no_size_cap_and_memory_advisory():
    with env() as e:
        n = 250000
        e.hub.add_samples(synth(n))
        t0 = time.time()
        assert e.pm.save_project(e.path) is True
        size = Path(e.path).stat().st_size
        assert size > 100 * 1024 * 1024, size                  # > the old cap (about 150 MB with this shape)
        t_save = time.time() - t0
        # advisory dialog: plenty of RAM -> no question; little RAM -> Yes/No, No = nothing touched
        from engines import memory_guard as mg
        real = mg.available_memory_mb
        h2, pm2 = e.fresh()
        h2.add_samples(synth(3, start=7))
        before = snap(h2)
        try:
            mg.available_memory_mb = lambda: 100.0              # pretend only 100 MB are free
            MB.reset_mock(); MB.askyesno.return_value = False
            assert pm2.load_project(e.path) is False
            assert MB.askyesno.called and 'Load the project anyway' in MB.askyesno.call_args[0][1]
            assert not MB.showerror.called and snap(h2) == before
            mg.available_memory_mb = lambda: 1e9
            MB.reset_mock()
            t0 = time.time()
            assert pm2.load_project(e.path) is True
            t_load = time.time() - t0
            assert not MB.askyesno.called and h2.row_count() == n
            assert h2.samples[0] == e.hub.samples[0] and h2.samples[-1] == e.hub.samples[-1]
            assert h2.samples[123456] == e.hub.samples[123456]
            # Yes after a warning loads too
            mg.available_memory_mb = lambda: 100.0
            MB.askyesno.return_value = True
            h3, pm3 = e.fresh()
            assert pm3.load_project(e.path) is True and h3.row_count() == n and MB.askyesno.called
        finally:
            mg.available_memory_mb = real
        print(f'  [info] {size / 1e6:.0f} MB file, {n} rows: save {t_save:.1f}s load {t_load:.1f}s', file=sys.__stdout__)
        # the same table in the OLD layout (json.load path) above the old cap
        old_path = e.path + '.old'
        with open(old_path, 'w', encoding='utf-8') as f:
            json.dump({'metadata': {}, 'data': {'samples': e.hub.samples, 'column_order': e.hub.column_order}}, f)
        assert Path(old_path).stat().st_size > 100 * 1024 * 1024
        h4, pm4 = e.fresh()
        assert pm4.load_project(old_path) is True and h4.row_count() == n
        assert h4.samples[-1] == e.hub.samples[-1]


TESTS = [(n, f) for n, f in list(globals().items()) if n.startswith('test_') and callable(f)]
TESTS.sort(key=lambda t: t[1].__code__.co_firstlineno)


def run_all():
    fails, t0 = [], time.time()
    for name, fn in TESTS:
        t1 = time.time()
        try:
            fn()
            print(f'  ok   {name} ({time.time() - t1:.1f}s)')
        except Exception:
            fails.append(name)
            print(f'  FAIL {name}\n{traceback.format_exc()}')
    print(f'{len(TESTS)} tests, {len(fails)} failed, {time.time() - t0:.1f}s')
    return not fails


if __name__ == '__main__':
    ok = run_all()
    print('ALL OK' if ok else 'FAILURES')
    sys.exit(0 if ok else 1)
