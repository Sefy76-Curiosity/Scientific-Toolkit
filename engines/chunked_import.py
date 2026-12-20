"""Streaming import: read a big CSV/TSV (or xlsx) in chunks of dict rows without ever holding the whole file.

Compatible with ui/left_panel.py (_parse_csv / _parse_excel_ods): same encoding choice, same '#'-comment
skipping, same delimiter sniffing (',', ';', tab, '|'; default ','), same group-label-row skip, same
csv.DictReader raw rows (keys = header text as written, BOM removed, values = unstripped str, short rows give
None, extra cells under key None). Column-name normalisation and number conversion stay in _normalize_row:
feed each chunk through it. Pure stdlib (chardet / openpyxl / import_profiles are optional).

Deliberate differences from the app (all documented, switchable):
  * Hebrew: when chardet is not sure, the app falls back to cp1252, which silently turns cp1255 Hebrew into
    mojibake. Here cp1255 is tried first if the non-ASCII bytes look Hebrew (hebrew_fallback=True).
  * UTF-16 files with a BOM are recognised by the BOM.
"""
import csv
import itertools
import os
import sys
import codecs
import io

csv.field_size_limit(min(sys.maxsize, 2 ** 31 - 1))


class NotStreamable(ValueError):
    """The format cannot be streamed (.xls/.ods): convert to csv/xlsx or use the normal import."""


def _import_profiles():
    try:
        import import_profiles
        return import_profiles
    except Exception:
        pass
    try:
        import importlib.util
        p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'import_profiles.py')
        spec = importlib.util.spec_from_file_location('import_profiles', p)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    except Exception:
        return None


# ------------------------------------------------------------------ encoding
def _decodes_fully(path, enc, block=1 << 22):
    dec = codecs.getincrementaldecoder(enc)(errors='strict')
    try:
        with open(path, 'rb') as fh:
            while True:
                b = fh.read(block)
                if not b:
                    dec.decode(b'', final=True)
                    return True
                dec.decode(b)
    except (UnicodeDecodeError, LookupError):
        return False


def _hebrew_share(sample):
    """Share of Hebrew letters among the non-ASCII characters when `sample` is read as cp1255."""
    txt = sample.decode('cp1255', errors='ignore')
    non = [c for c in txt if ord(c) > 127]
    if not non:
        return 0.0
    return sum(1 for c in non if '\u05d0' <= c <= '\u05ea') / float(len(non))


def detect_encoding(path, hebrew_fallback=True):
    """Same choice as LeftPanel._detect_encoding, but decodes in blocks (never the whole file in memory)."""
    try:
        with open(path, 'rb') as fh:
            head = fh.read(200000)
    except Exception:
        return 'utf-8'
    if head[:2] in (b'\xff\xfe', b'\xfe\xff'):
        return 'utf-16'
    for enc in ('utf-8-sig', 'utf-8'):
        if _decodes_fully(path, enc):
            return enc
    try:
        import chardet
        res = chardet.detect(head)
        enc, conf = res.get('encoding'), res.get('confidence', 0) or 0
        if enc and conf > 0.7 and enc.lower() != 'ascii' and _decodes_fully(path, enc):
            return enc
    except Exception:
        pass
    if hebrew_fallback and _hebrew_share(head) > 0.8 and _decodes_fully(path, 'cp1255'):
        return 'cp1255'
    for enc in ('cp1252', 'latin-1'):
        if _decodes_fully(path, enc):
            return enc
    return 'utf-8'


# ------------------------------------------------------------------ csv
def _sniff(sample, default=','):
    try:
        cand = csv.Sniffer().sniff(sample, delimiters=',;\t|').delimiter
        if cand in (',', ';', '\t', '|'):
            return cand
    except csv.Error:
        pass
    return default


def _read_csv_chunks(path, chunk_rows, progress, cancel, encoding, delimiter, skip_group_row,
                     hebrew_fallback, report):
    total = os.path.getsize(path)
    enc = encoding or detect_encoding(path, hebrew_fallback)
    report['encoding'] = enc
    raw = open(path, 'rb')
    try:
        text = io.TextIOWrapper(raw, encoding=enc, errors='replace')   # universal newlines, like open()
        lines = (ln for ln in text if not ln.strip().startswith('#'))  # the app drops '#' comment lines
        head, size = [], 0
        for ln in lines:                       # enough lines for the 2048-char sniff sample and the 5-line header check
            head.append(ln)
            size += len(ln)
            if size >= 2048 and len(head) >= 6:
                break
        if not head:
            return
        if delimiter is None:
            default = '\t' if str(path).lower().endswith(('.tsv', '.tab')) else ','
            delimiter = _sniff(''.join(head)[:2048], default)
        report['delimiter'] = delimiter
        k = 0
        if skip_group_row:
            ip = _import_profiles()
            if ip is not None:
                try:
                    htxt = ''.join(head)
                    trimmed = ip.skip_group_row_csv(htxt, delimiter)
                    if trimmed != htxt:
                        cut = len(htxt) - len(trimmed)
                        acc = 0
                        while k < len(head) and acc < cut:
                            acc += len(head[k])
                            k += 1
                        if acc != cut:
                            k = 0
                except Exception:
                    k = 0
        report['skipped_group_rows'] = k
        reader = csv.DictReader(itertools.chain(head[k:], lines), delimiter=delimiter)
        if not reader.fieldnames:
            return
        report['fieldnames'] = list(reader.fieldnames)
        chunk, n_total = [], 0
        for row in reader:
            chunk.append(row)
            if len(chunk) >= chunk_rows:
                n_total += len(chunk)
                if progress:
                    progress(min(raw.tell(), total), total)
                yield chunk
                chunk = []
                if cancel is not None and cancel.is_set():
                    return
            elif cancel is not None and (len(chunk) & 0x3FFF) == 0:
                if cancel.is_set():
                    return
        if chunk:
            n_total += len(chunk)
            yield chunk
        report['rows'] = n_total
        if progress:
            progress(total, total)
    finally:
        raw.close()


# ------------------------------------------------------------------ xlsx
def _read_xlsx_chunks(path, chunk_rows, progress, cancel, report):
    try:
        import openpyxl
    except ImportError:
        raise NotStreamable("Streaming Excel import needs openpyxl (pip install openpyxl).")
    total = os.path.getsize(path)
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        ws = wb.worksheets[0]
        max_row = ws.max_row or 0
        it = ws.iter_rows(values_only=True)
        first = []
        for row in it:
            first.append(row)
            if len(first) >= 4:
                break
        if not first:
            return
        ip = _import_profiles()
        h = 0
        if ip is not None:
            try:
                h = ip.pick_header_row([list(r) for r in first])
            except Exception:
                h = 0
        names, seen = [], {}
        for i, c in enumerate(first[h]):
            nm = 'Unnamed: %d' % i if c is None or str(c).strip() == '' else str(c)
            if nm in seen:                   # pandas style de-duplication: a, a.1, a.2
                seen[nm] += 1
                nm = '%s.%d' % (nm, seen[nm])
            else:
                seen[nm] = 0
            names.append(nm)
        report['fieldnames'] = list(names)
        report['skipped_group_rows'] = h
        ncol = len(names)

        def fix(v):
            return '' if v is None else str(v).strip()

        chunk, done = [], 0
        for r in itertools.chain(first[h + 1:], it):
            vals = list(r[:ncol]) + [None] * (ncol - len(r))
            chunk.append({names[i]: fix(vals[i]) for i in range(ncol)})
            done += 1
            if len(chunk) >= chunk_rows:
                if progress and max_row:
                    progress(min(total, int(total * (done + h + 1) / max_row)), total)
                yield chunk
                chunk = []
                if cancel is not None and cancel.is_set():
                    return
        if chunk:
            yield chunk
        report['rows'] = done
        if progress:
            progress(total, total)
    finally:
        wb.close()


def read_rows_chunks(path, chunk_rows=5_000, progress=None, cancel=None, encoding=None,
                     delimiter=None, skip_group_row=True, hebrew_fallback=True, report=None):
    """Generator of list[dict] (at most chunk_rows rows each; default 5000: measured, bigger chunks fragment the heap and cost up to +50% RSS) from a csv/tsv/txt or xlsx file; the file is
    streamed, memory stays near one chunk. progress(bytes_done, bytes_total) is called after every chunk and
    at the end. cancel = threading.Event: when set, the generator stops after the current chunk (it just ends;
    the caller checks cancel.is_set()). `report` (optional dict) is filled with encoding, delimiter, fieldnames,
    skipped_group_rows and, at the end, rows. Rows are RAW csv.DictReader rows (see module docstring); .xls/.ods
    raise NotStreamable."""
    low = str(path).lower()
    if low.endswith(('.xls', '.ods')):
        raise NotStreamable("%s cannot be streamed. Save it as CSV (or .xlsx) for a chunked import." % os.path.basename(path))
    if report is None:
        report = {}
    if chunk_rows < 1:
        raise ValueError("chunk_rows must be >= 1")
    if low.endswith(('.xlsx', '.xlsm')):
        return _read_xlsx_chunks(path, chunk_rows, progress, cancel, report)
    return _read_csv_chunks(path, chunk_rows, progress, cancel, encoding, delimiter, skip_group_row,
                            hebrew_fallback, report)


# ------------------------------------------------------------------ compaction
class RowCompactor:
    """Bounded string interning for rows that will stay in memory.

    Repeated text (site, material, period ...) is stored once instead of once per row, and column names are
    sys.intern-ed. Per-column pools: a column whose values are mostly unique (ids, free text) is detected after
    `probe` values and dropped from interning, so the pool never fills with useless entries. Bounds:
    max_unique per column, max_total over all pools, max_len characters per value. Floats are only pooled with
    intern_floats=True (off by default: measured saving is small).
    compact_row returns a NEW dict (dict keys cannot be swapped in place); compact_rows replaces the items of a list."""

    def __init__(self, max_unique=4096, max_total=200_000, max_len=64, probe=2000, unique_ratio=0.5,
                 intern_floats=False):
        self.max_unique, self.max_total, self.max_len = max_unique, max_total, max_len
        self.probe, self.unique_ratio, self.intern_floats = probe, unique_ratio, intern_floats
        self._pools = {}      # col -> dict value -> canonical value
        self._seen = {}       # col -> values seen while probing
        self._off = set()     # columns not worth interning
        self._total = 0
        self._keys = {}
        self.hits = self.misses = 0

    def _key(self, k):
        c = self._keys.get(k)
        if c is None:
            c = self._keys[k] = sys.intern(k) if isinstance(k, str) else k
        return c

    def _val(self, k, v):
        t = type(v)
        if t is str:
            if not v or len(v) > self.max_len or k in self._off:
                return v
        elif t is float and self.intern_floats:
            if k in self._off:
                return v
        else:
            return v
        pool = self._pools.get(k)
        if pool is None:
            pool = self._pools[k] = {}
            self._seen[k] = [0, 0]                    # [values seen, of which new] while probing
        pr = self._seen.get(k)
        c = pool.get(v)
        if c is not None:
            self.hits += 1
            if pr is not None:
                pr[0] += 1
                if pr[0] >= self.probe:
                    self._end_probe(k, pr)
            return c
        self.misses += 1
        if pr is not None:
            pr[0] += 1
            pr[1] += 1
            if pr[0] >= self.probe and self._end_probe(k, pr):
                return v
        if len(pool) < self.max_unique and self._total < self.max_total:
            pool[v] = v
            self._total += 1
        return v

    def _end_probe(self, k, pr):
        """After `probe` values: a column that is mostly unique is switched off and its pool freed. True if switched off."""
        self._seen[k] = None
        if pr[1] > self.unique_ratio * pr[0]:
            self._off.add(k)
            self._total -= len(self._pools.pop(k, ()))
            return True
        return False

    def compact_row(self, row):
        key, val = self._key, self._val
        return {key(k): val(k, v) for k, v in row.items()}

    def compact_rows(self, rows):
        key, val = self._key, self._val
        for i, row in enumerate(rows):
            rows[i] = {key(k): val(k, v) for k, v in row.items()}
        return rows

    def stats(self):
        return {'columns_interned': len(self._pools), 'columns_skipped': len(self._off),
                'pool_entries': self._total, 'hits': self.hits, 'misses': self.misses}
