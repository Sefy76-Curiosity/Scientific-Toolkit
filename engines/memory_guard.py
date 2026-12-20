"""Memory guard: how much RAM is free, how much a file will need, and a plain-language verdict.

No tkinter, stdlib only (psutil is used when importable). Nothing here caps the file size:
the owner wants to import gigabytes, so the only job is to WARN clearly when a file will not
fit in the memory that is actually available, and to say what to do about it.

Two estimators, both MEASURED with build/bench_memory.py (see MEASURED_ON):
  * csv/tsv/txt: a content model. The first MiB of the file is parsed, the per-row cost of Python objects
    (dict + floats + strings, as the app builds them) is computed and multiplied by the estimated row count. It
    follows the real data shape, so the range is narrow (about +-15%). Validated against measured RSS on
    9 file shapes (bench_memory.py --validate); falls back to the size factors below if the sample cannot be read.
  * everything else (xlsx/ods/xls) and the csv fallback: "MB of RAM per MB of file", FACTORS. These vary a lot with
    the data (xlsx 15x..37x, csv 15x..25x with today's reader), hence the (low, high) pair = smallest/largest peak
    seen over numeric-only, mixed chemistry-like and text-heavy test files.
(low, high) always bounds the PEAK memory of the import, which is what decides whether the machine runs out.
mode 'app' = the reader in ui/left_panel.py as it is today (holds the whole text, the raw rows and the cleaned rows
at once); mode 'chunked' = engines/chunked_import.read_rows_chunks (about half the peak for csv).
"""
import os
import sys
from collections import namedtuple

# ---------------------------------------------------------------- thresholds
WARN_FRACTION = 0.50      # estimated peak above this share of available RAM -> 'warn'
DANGER_FRACTION = 0.85    # ... above this share -> 'danger'
HUB_COPY_FRACTION = 0.25  # ASSUMED (not measured): share of the table already loaded that merge/undo/save may
                          # need again as temporary copies while the new file is being added.

# ---------------------------------------------------------------- measured factors
MEASURED_ON = "2026-12-20, CPython 3.x 64-bit Linux, build/bench_memory.py --factors / --validate"
# (low, high) MB of RAM per MB of file. 'app' = the reader in ui/left_panel.py as it is today.
# 'chunked' = engines/chunked_import.read_rows_chunks feeding hub.add_samples chunk by chunk.
FACTORS = {      # measured peak, MB of RAM per MB of file: (smallest, largest) over 3 data shapes
    'csv':  {'app': (15.3, 25.4), 'chunked': (5.0, 9.3)},
    'xlsx': {'app': (15.0, 36.6), 'chunked': (8.6, 18.5)},   # chunked = openpyxl read-only streaming
    'ods':  {'app': (15.0, 40.0), 'chunked': (9.0, 20.0)},   # ASSUMED: no ODS writer here to measure
    'xls':  {'app': (8.0, 25.0), 'chunked': (6.0, 15.0)},    # ASSUMED
}
# content model (csv): bytes -> RAM
MODEL_RETAINED = (0.75, 1.2)       # measured RSS / modelled live bytes of the cleaned rows (chunked reader)
MODEL_APP_PEAK_ROWS = (0.9, 1.2)  # app peak = this x (cleaned rows + raw DictReader rows) ...
MODEL_APP_PEAK_FILE = (3.5, 5.5)    # ... + this x file size (text copies held by the reader)
MODEL_CHUNK_ROWS = 5000             # chunk size assumed for the 'chunked' mode
ASSUMED_FORMATS = ('ods', 'xls')
_EXT_TO_KIND = {'.csv': 'csv', '.tsv': 'csv', '.tab': 'csv', '.txt': 'csv',
                '.xlsx': 'xlsx', '.xlsm': 'xlsx', '.xls': 'xls', '.ods': 'ods'}

Verdict = namedtuple('Verdict', 'level est_low_mb est_high_mb avail_mb message chunked_high_mb total_mb')
Verdict.__new__.__defaults__ = (None, None)


# ---------------------------------------------------------------- system memory
def _linux_meminfo(key):
    try:
        with open('/proc/meminfo') as fh:
            for line in fh:
                if line.startswith(key + ':'):
                    return int(line.split()[1]) / 1024.0
    except Exception:
        pass
    return None


def _cgroup_limit_mb():
    """Memory limit of a container/cgroup, if any (MB of headroom), else None."""
    try:
        for lim, use in (('/sys/fs/cgroup/memory.max', '/sys/fs/cgroup/memory.current'),
                         ('/sys/fs/cgroup/memory/memory.limit_in_bytes',
                          '/sys/fs/cgroup/memory/memory.usage_in_bytes')):
            if os.path.exists(lim):
                raw = open(lim).read().strip()
                if raw == 'max' or not raw.isdigit() or int(raw) > (1 << 50):
                    return None
                return max(0.0, (int(raw) - int(open(use).read().strip())) / 1048576.0)
    except Exception:
        pass
    return None


def _win_memstatus():
    import ctypes

    class MS(ctypes.Structure):
        _fields_ = [('dwLength', ctypes.c_ulong), ('dwMemoryLoad', ctypes.c_ulong),
                    ('ullTotalPhys', ctypes.c_ulonglong), ('ullAvailPhys', ctypes.c_ulonglong),
                    ('ullTotalPageFile', ctypes.c_ulonglong), ('ullAvailPageFile', ctypes.c_ulonglong),
                    ('ullTotalVirtual', ctypes.c_ulonglong), ('ullAvailVirtual', ctypes.c_ulonglong),
                    ('sullAvailExtendedVirtual', ctypes.c_ulonglong)]
    ms = MS()
    ms.dwLength = ctypes.sizeof(MS)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms)):
        return None
    return ms


def _mac_sysctl_total():
    import subprocess
    out = subprocess.run(['sysctl', '-n', 'hw.memsize'], capture_output=True, text=True, timeout=5).stdout
    return int(out.strip()) / 1048576.0


def _mac_available():
    import re
    import subprocess
    out = subprocess.run(['vm_stat'], capture_output=True, text=True, timeout=5).stdout
    m = re.search(r'page size of (\d+) bytes', out)
    page = int(m.group(1)) if m else 4096
    pages = 0
    for key in ('Pages free', 'Pages inactive', 'Pages speculative', 'Pages purgeable'):
        m = re.search(key + r':\s+(\d+)', out)
        if m:
            pages += int(m.group(1))
    return pages * page / 1048576.0


def available_memory_mb():
    """MB of RAM a program can still use without swapping, or None if it cannot be found out."""
    val = None
    try:
        import psutil
        val = psutil.virtual_memory().available / 1048576.0
    except Exception:
        try:
            if sys.platform.startswith('linux'):
                val = _linux_meminfo('MemAvailable')
            elif sys.platform == 'win32':
                ms = _win_memstatus()
                val = ms.ullAvailPhys / 1048576.0 if ms else None
            elif sys.platform == 'darwin':
                val = _mac_available()
        except Exception:
            val = None
    if sys.platform.startswith('linux'):
        cg = _cgroup_limit_mb()
        if cg is not None and (val is None or cg < val):
            val = cg
    return val


def total_memory_mb():
    """Installed RAM in MB, or None."""
    try:
        import psutil
        return psutil.virtual_memory().total / 1048576.0
    except Exception:
        pass
    try:
        if sys.platform.startswith('linux'):
            return _linux_meminfo('MemTotal')
        if sys.platform == 'win32':
            ms = _win_memstatus()
            return ms.ullTotalPhys / 1048576.0 if ms else None
        if sys.platform == 'darwin':
            return _mac_sysctl_total()
    except Exception:
        pass
    return None


# ---------------------------------------------------------------- estimates
def file_kind(path):
    return _EXT_TO_KIND.get(os.path.splitext(str(path).lower())[1])


def _dict_bytes(k):
    return sys.getsizeof({i: None for i in range(k)})


def sample_csv_model(path, sample_bytes=1 << 20, max_rows=3000):
    """Parse the head of a csv-like file and return per-row object costs (bytes) and the estimated number of rows:
    {'rows', 'live_row' (cleaned dict as the app keeps it), 'raw_row' (DictReader dict), 'cols'}; None if unreadable."""
    import csv
    import io
    try:
        size = os.path.getsize(path)
        with open(path, 'rb') as fh:
            b = fh.read(sample_bytes)
        txt = b.decode('utf-8-sig', 'replace')
        if len(b) >= sample_bytes:
            txt = txt[:txt.rfind('\n') + 1]
        lines = [ln for ln in txt.splitlines(True) if not ln.strip().startswith('#')]
        if len(lines) < 2:
            return None
        head = lines[0]
        delim = max(',;\t|', key=head.count)
        rd = csv.reader(lines[1:], delimiter=delim)
        hdr_n = len(next(csv.reader([head], delimiter=delim)))
        n = live = raw = 0
        for r in rd:
            n += 1
            k = lv = rw = 0
            for v in r:
                if v:
                    rw += 49 + len(v) * (1 if v.isascii() else 2)
                    v = v.strip()
                    if v:
                        k += 1
                        try:
                            float(v.replace(',', ''))
                            lv += 24
                        except ValueError:
                            lv += 49 + len(v) * (1 if v.isascii() else 2)
            live += _dict_bytes(k) + lv + 48            # + list slot and id_to_index entry
            raw += _dict_bytes(hdr_n) + rw
            if n >= max_rows:
                break
        if n == 0:
            return None
        consumed = sum(len(ln.encode('utf-8', 'replace')) for ln in lines[1:1 + n])
        if len(b) < sample_bytes:
            rows = n if n < max_rows else size / (consumed / float(n))
        else:
            rows = (size - len(head)) / (consumed / float(n))
        return {'rows': rows, 'live_row': live / float(n), 'raw_row': raw / float(n), 'cols': hdr_n}
    except Exception:
        return None


def estimate_ram_mb(path, mode='app'):
    """(low, high) MB of RAM the PEAK of importing `path` will need. mode 'app' = today's reader, 'chunked' = streaming.
    csv-like files use the content model (narrow range); other types use the measured size factors (wide range)."""
    size = os.path.getsize(path)
    size_mb = size / 1048576.0
    kind = file_kind(path) or 'csv'
    if kind == 'csv':
        m = sample_csv_model(path)
        if m:
            live = m['rows'] * m['live_row'] / 1048576.0
            raw = m['rows'] * m['raw_row'] / 1048576.0
            if mode == 'chunked':
                chunk = MODEL_CHUNK_ROWS * m['raw_row'] / 1048576.0
                return (live * MODEL_RETAINED[0] + chunk, live * MODEL_RETAINED[1] + chunk)
            return ((live + raw) * MODEL_APP_PEAK_ROWS[0] + size_mb * MODEL_APP_PEAK_FILE[0],
                    (live + raw) * MODEL_APP_PEAK_ROWS[1] + size_mb * MODEL_APP_PEAK_FILE[1])
    lo, hi = FACTORS[kind][mode]
    return (size_mb * lo, size_mb * hi)


def hub_memory_mb(hub, sample=400):
    """Approximate RAM held by hub.samples (+ id_to_index), in MB. Deep-sizes a sample of rows and extrapolates.
    Uses the MARGINAL cost of a second block of rows (objects already counted in the first block - shared
    strings, interned keys - are not counted again), so shared data is not extrapolated as if it were per row."""
    rows = getattr(hub, 'samples', None)
    if not rows:
        return 0.0
    n = len(rows)
    total = sys.getsizeof(rows)
    ids = getattr(hub, 'id_to_index', None)
    if ids is not None:
        total += sys.getsizeof(ids)
    seen = set()

    def deep(obj):
        oid = id(obj)
        if oid in seen:
            return 0
        seen.add(oid)
        size = sys.getsizeof(obj)
        if isinstance(obj, dict):
            for k, v in obj.items():
                size += deep(k) + deep(v)
        elif isinstance(obj, (list, tuple, set, frozenset)):
            for v in obj:
                size += deep(v)
        return size

    half = max(1, min(sample // 2, n // 2)) if n > 1 else 1
    step = max(1, n // (2 * half))
    idx = list(range(0, n, step))[:2 * half]
    a, b = idx[:len(idx) // 2 or 1], idx[len(idx) // 2:] or idx
    for i in a:
        deep(rows[i])
    cost_b = sum(deep(rows[i]) for i in b)
    per_row = cost_b / float(len(b))
    return (total + per_row * n) / 1048576.0


def _fmt(mb):
    return "%.1f GB" % (mb / 1024.0) if mb >= 1024 else "%d MB" % round(mb)


def check_import(path, hub_mb=0, mode='app'):
    """Verdict for importing `path` now. level: 'ok' | 'warn' | 'danger'.
    hub_mb = RAM the table already loaded takes (see hub_memory_mb); a share of it (HUB_COPY_FRACTION) is
    reserved for temporary copies. Unknown free memory -> 'ok' with a note. Never blocks anything."""
    lo, hi = estimate_ram_mb(path, mode)
    ch_lo, ch_hi = estimate_ram_mb(path, 'chunked')
    reserve = HUB_COPY_FRACTION * (hub_mb or 0)
    lo, hi, ch_hi = lo + reserve, hi + reserve, ch_hi + reserve
    avail, total = available_memory_mb(), total_memory_mb()
    kind = file_kind(path) or 'csv'
    assumed = ' (rough guess for this file type)' if kind in ASSUMED_FORMATS else ''
    size_mb = os.path.getsize(path) / 1048576.0
    if avail is None:
        msg = ("This file is %s. Importing it may need about %s to %s of memory%s, but this computer would not tell "
               "how much memory is free, so it cannot be checked. If the program becomes very slow, close other "
               "programs or import the file in parts." % (_fmt(size_mb), _fmt(lo), _fmt(hi), assumed))
        return Verdict('ok', lo, hi, None, msg, ch_hi, total)
    if hi > DANGER_FRACTION * avail:
        level = 'danger'
    elif hi > WARN_FRACTION * avail:
        level = 'warn'
    else:
        level = 'ok'
    head = "This file is %s and needs about %s to %s of memory%s; about %s is free now." % (
        _fmt(size_mb), _fmt(lo), _fmt(hi), assumed, _fmt(avail))
    if level == 'ok':
        msg = head + " That fits."
    else:
        will_not = lo > DANGER_FRACTION * avail
        if will_not:
            lead = "It will most likely NOT fit: the computer may freeze, swap heavily or close the program."
        elif level == 'danger':
            lead = "It may not fit and could freeze the computer or close the program."
        else:
            lead = "It will use more than half of the free memory; the computer may become slow."
        tips = ["close other programs (browser, other spreadsheets) and try again",
                "import the file in parts (split it into several smaller files)"]
        if kind == 'csv' and ch_hi <= WARN_FRACTION * avail:
            tips.insert(1, "use the chunked import, which needs only about %s" % _fmt(ch_hi))
        elif kind == 'csv':
            tips.insert(1, "use the chunked import, which needs less memory (about %s at the peak)" % _fmt(ch_hi))
        elif kind in ('xlsx', 'xls', 'ods'):
            tips.append("save the sheet as CSV first: CSV files need far less memory than Excel files")
        msg = head + " " + lead + " You can: " + "; ".join(tips) + "."
    return Verdict(level, lo, hi, avail, msg, ch_hi, total)
