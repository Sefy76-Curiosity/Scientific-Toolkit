"""
data_hub.py - The Heart of the application
Holds all data, notifies observers of changes, and keeps an undo/redo history.

HISTORY MODEL
  * Every mutator (add_samples, update_rows, update_row, delete_rows, clear_all,
    column_order setter, merge_rows) records its INVERSE as a small delta
    (rows added, old cell values, removed rows + their positions).  No whole-table
    copies are ever made.
  * `with hub.operation("label"):` groups all mutations inside into ONE entry
    (re-entrant: nested operations are part of the outermost one).
  * undo()/redo() replay the deltas, keep samples / columns / id_to_index /
    column order consistent, and notify observers with the EXISTING events:
        undo of an add          -> 'samples_deleted', n
        redo of an add          -> 'samples_added', start_idx, n
        undo of a clear_all     -> 'samples_added', 0, n
        redo of a clear_all     -> 'samples_cleared'
        anything else           -> 'samples_updated'
    (all current observers just refresh on any event).
  * History changes are announced to `register_history_listener(cb)` callbacks
    (cb() with no arguments) - NOT through observers - so a menu can enable/disable
    its Undo/Redo items without triggering a table refresh.

DUPLICATE Sample_ID RULE
  Duplicate IDs are allowed in `samples` (no data is ever dropped or renamed on
  import).  id_to_index maps an ID to the FIRST (lowest-index) row that has it, so
  get_by_id() is deterministic and removing/changing a later duplicate never
  corrupts the entry of the first one.  find_duplicate_ids() lists them.

AUTO IDS
  Rows without Sample_ID get "SAMPLE_0001"-style IDs from a counter that skips any
  ID already in use, so deleting rows can no longer cause collisions.

Not thread-safe: call from the UI thread (as before).  Code that edits row dicts
directly (bypassing the hub) is not recorded and can make undo of that row's
cells inexact.
"""

import sys
from contextlib import contextmanager
from datetime import datetime

_MISSING = object()          # marks "key did not exist" in cell deltas


class _Entry:
    __slots__ = ('label', 'ops', 'size')

    def __init__(self, label):
        self.label = label
        self.ops = []
        self.size = 0


def _row_bytes(row):
    """Rough byte cost of one row dict (cheap, deliberately approximate)."""
    try:
        return sys.getsizeof(row) + 60 * len(row)
    except Exception:
        return 400


class DataHub:
    def __init__(self):
        self.samples = []
        self.columns = set()
        self.observers = []
        # Add these for auto-save tracking
        self._unsaved_changes = False
        self._last_change_time = None   # time of last unsaved change
        self._change_count = 0
        self.id_to_index = {}
        self._column_order = []
        # --- history ---
        self.history_enabled = True
        self._undo = []                 # list[_Entry], oldest first
        self._redo = []
        self._cur = None                # entry being built by operation()
        self._depth = 0
        self._hist_limit = 50
        self._hist_max_bytes = 200 * 1024 * 1024
        self._history_listeners = []
        # --- ids ---
        self._auto_ctr = None           # next auto-ID number (lazy: len+1)
        self._dups = False              # True once a duplicate Sample_ID was seen
        self._need_rebuild = False

    # ------------------------------------------------------------------ saved flags
    def mark_unsaved(self):
        """Mark that there are unsaved changes"""
        self._unsaved_changes = True
        self._change_count += 1
        self._last_change_time = datetime.now()  # time of most recent change

    def mark_saved(self):
        """Mark that changes have been saved"""
        self._unsaved_changes = False
        self._change_count = 0

    def has_unsaved_changes(self):
        """Check if there are unsaved changes"""
        return self._unsaved_changes

    # ------------------------------------------------------------------ history API
    @contextmanager
    def operation(self, label="Edit"):
        """Group every mutation inside the block into ONE undo entry (re-entrant)."""
        outer = self._cur is None
        if outer:
            if not self.history_enabled and (self._undo or self._redo):
                self.clear_history()      # untracked changes would make old entries wrong
            self._cur = _Entry(label)
        self._depth += 1
        try:
            yield self
        finally:
            self._depth -= 1
            if outer:
                entry, self._cur = self._cur, None
                self._commit(entry)

    def can_undo(self):
        return bool(self._undo)

    def can_redo(self):
        return bool(self._redo)

    def undo_label(self):
        return self._undo[-1].label if self._undo else None

    def redo_label(self):
        return self._redo[-1].label if self._redo else None

    def history(self, limit=None):
        """Undo labels, newest first."""
        labels = [e.label for e in reversed(self._undo)]
        return labels if limit is None else labels[:limit]

    def redo_history(self, limit=None):
        labels = [e.label for e in reversed(self._redo)]
        return labels if limit is None else labels[:limit]

    def clear_history(self):
        self._undo = []
        self._redo = []
        self._fire_history()

    def set_history_limit(self, n=50, max_mb=200):
        self._hist_limit = max(1, int(n))
        self._hist_max_bytes = int(max_mb * 1024 * 1024)
        self._trim()
        self._fire_history()

    def history_size_mb(self):
        return sum(e.size for e in self._undo + self._redo) / (1024 * 1024)

    def register_history_listener(self, cb):
        """cb() is called (no args) whenever can_undo/can_redo/labels may have changed."""
        self._history_listeners.append(cb)

    def undo(self):
        """Undo the newest entry. Returns its label, or None if nothing to undo."""
        if self._cur is not None or not self._undo:
            return None
        entry = self._undo.pop()
        for op in reversed(entry.ops):
            self._apply(op, forward=False)
        self._finish_replay(entry)
        self._redo.append(entry)
        self._after_replay(entry, forward=False)
        return entry.label

    def redo(self):
        """Redo the newest undone entry. Returns its label, or None."""
        if self._cur is not None or not self._redo:
            return None
        entry = self._redo.pop()
        for op in entry.ops:
            self._apply(op, forward=True)
        self._finish_replay(entry)
        self._undo.append(entry)
        self._after_replay(entry, forward=True)
        return entry.label

    # ---- history internals
    def _fire_history(self):
        for cb in list(self._history_listeners):
            try:
                cb()
            except Exception as e:
                print(f"History listener error: {e}")

    def _rec(self, op, size):
        if self._cur is not None and self.history_enabled:
            self._cur.ops.append(op)
            self._cur.size += size

    def _commit(self, entry):
        if not entry.ops or not self.history_enabled:
            return
        self._undo.append(entry)
        self._redo = []
        self._trim()
        self._fire_history()

    def _trim(self):
        while len(self._undo) > self._hist_limit:
            self._undo.pop(0)
        total = sum(e.size for e in self._undo)
        while len(self._undo) > 1 and total > self._hist_max_bytes:
            total -= self._undo.pop(0).size
        del self._redo[:max(0, len(self._redo) - self._hist_limit)]

    def _finish_replay(self, entry):
        if self._need_rebuild:
            self._rebuild_index()
        self.mark_unsaved()

    def _after_replay(self, entry, forward):
        kinds = {op[0] for op in entry.ops}
        if kinds == {'add'}:
            if forward:
                first = next(op for op in entry.ops if op[0] == 'add')
                n = sum(len(op[2]) for op in entry.ops)
                self._notify('samples_added', first[1], n)
            else:
                self._notify('samples_deleted', sum(len(op[2]) for op in entry.ops))
        elif kinds == {'clear'}:
            if forward:
                self._notify('samples_cleared')
            else:
                self._notify('samples_added', 0, len(self.samples))
        else:
            self._notify('samples_updated')
        self._fire_history()

    # ---- index helpers (duplicate-safe: lowest index wins)
    def _idx_add(self, sid, i):
        if sid is None:
            return
        cur = self.id_to_index.get(sid)
        if cur is None:
            self.id_to_index[sid] = i
        elif cur != i:
            self._dups = True
            if i < cur:
                self.id_to_index[sid] = i

    def _idx_remove(self, sid, i):
        if sid is None:
            return
        if self.id_to_index.get(sid) == i:
            del self.id_to_index[sid]
            if self._dups:
                self._need_rebuild = True     # another row may carry this ID

    def _next_auto_id(self):
        if self._auto_ctr is None:
            self._auto_ctr = len(self.samples) + 1
        idx = self.id_to_index
        while True:
            cid = f"SAMPLE_{self._auto_ctr:04d}"
            self._auto_ctr += 1
            if cid not in idx:
                return cid

    def find_duplicate_ids(self):
        """{Sample_ID: [row indices]} for every ID used by more than one row."""
        seen = {}
        for i, s in enumerate(self.samples):
            sid = s.get('Sample_ID')
            if sid is None:
                continue
            seen.setdefault(sid, []).append(i)
        return {k: v for k, v in seen.items() if len(v) > 1}

    # ---- primitive appliers (used by do-paths, undo and redo)
    def _apply(self, op, forward):
        kind = op[0]
        if kind == 'add':
            _, start, rows, cols, ctr_b, ctr_a = op
            if forward:
                for i, row in enumerate(rows, start):
                    self.samples.append(row)
                    sid = row.get('Sample_ID')
                    if sid is not None:
                        if sid in self.id_to_index:
                            self._dups = True
                        else:
                            self.id_to_index[sid] = i
                self.columns |= cols
                self._auto_ctr = ctr_a
            else:
                removed = self.samples[start:]
                for i, row in enumerate(removed, start):
                    self._idx_remove(row.get('Sample_ID'), i)
                del self.samples[start:]
                self.columns -= cols
                self._auto_ctr = ctr_b
        elif kind == 'cells':
            _, items, cols = op
            seq = items if forward else reversed(items)
            for idx, old, new in seq:
                self._set_cells(idx, new if forward else old)
            if forward:
                self.columns |= cols
            else:
                self.columns -= cols
        elif kind == 'replace':
            _, items, cols = op
            seq = items if forward else reversed(items)
            for i, old, new in seq:
                cur_row, target = (old, new) if forward else (new, old)
                self._idx_remove(cur_row.get('Sample_ID'), i)
                self.samples[i] = target
                self._idx_add(target.get('Sample_ID'), i)
            if forward:
                self.columns |= cols
            else:
                self.columns -= cols
        elif kind == 'delete':
            _, items, cols_removed = op
            if forward:
                self._remove_items(items)
                self.columns -= cols_removed
            else:
                self._insert_items(items)
                self.columns |= cols_removed
            self._need_rebuild = True
        elif kind == 'clear':
            _, samples, columns, index, order, ctr, dups = op
            # change the containers IN PLACE: plugins keep aliases to hub.samples, they must not go stale
            if forward:
                self.samples.clear(); self.columns.clear(); self.id_to_index.clear()
                self._column_order, self._auto_ctr, self._dups = [], None, False
            else:
                self.samples.clear(); self.samples.extend(samples)
                self.columns.clear(); self.columns.update(columns)
                self.id_to_index.clear(); self.id_to_index.update(index)
                self._column_order, self._auto_ctr, self._dups = list(order), ctr, dups
        elif kind == 'order':
            _, old, new = op
            self._column_order = list(new if forward else old)
        elif kind == 'colrename':
            _, items, add_cols, rm_cols = op
            seq = items if forward else reversed(items)
            for idx, old_map, new_map in seq:
                self._set_cells(idx, new_map if forward else old_map)
            if forward:
                self.columns |= add_cols
                self.columns -= rm_cols
            else:
                self.columns -= add_cols
                self.columns |= rm_cols

    def _set_cells(self, idx, mapping):
        row = self.samples[idx]
        touches_id = 'Sample_ID' in mapping
        old_id = row.get('Sample_ID') if touches_id else None
        for k, v in mapping.items():
            if v is _MISSING:
                row.pop(k, None)
            else:
                row[k] = v
        if touches_id:
            new_id = row.get('Sample_ID')
            if new_id != old_id:
                self._idx_remove(old_id, idx)
                self._idx_add(new_id, idx)

    def _remove_items(self, items):
        """Remove rows (items = ascending [(idx, row)]) in place, O(n)."""
        if len(items) <= 8:
            for idx, _ in reversed(items):
                del self.samples[idx]
        else:
            gone = {idx for idx, _ in items}
            self.samples[:] = [r for i, r in enumerate(self.samples) if i not in gone]

    def _insert_items(self, items):
        """Re-insert removed rows at their original positions in place."""
        if len(items) <= 8:
            for idx, row in items:
                self.samples.insert(idx, row)
            return
        old = self.samples
        out = []
        pos = 0
        for idx, row in items:
            take = idx - len(out)
            out.extend(old[pos:pos + take])
            pos += take
            out.append(row)
        out.extend(old[pos:])
        self.samples[:] = out

    # ------------------------------------------------------------------ mutators
    def add_samples(self, new_samples):
        """Add samples - keep column names as-is (already normalized)"""
        if not new_samples:
            return 0
        n = len(new_samples)
        with self.operation(f"Add {n} row{'s' if n != 1 else ''}"):
            start_idx = len(self.samples)
            ctr_before = self._auto_ctr
            cols_before = set(self.columns)
            samples, idx_map, columns = self.samples, self.id_to_index, self.columns
            rows = list(new_samples) if not isinstance(new_samples, list) else new_samples
            for sample in rows:
                sid = sample.get('Sample_ID')
                if 'Sample_ID' not in sample:
                    sid = self._next_auto_id()
                    sample['Sample_ID'] = sid
                if sid is not None:
                    if sid in idx_map:
                        self._dups = True          # first occurrence keeps the entry
                    else:
                        idx_map[sid] = len(samples)
                samples.append(sample)
                columns.update(sample.keys())
            cols_added = columns - cols_before
            # snapshot the list: callers may reuse/mutate their list afterwards
            self._rec(('add', start_idx, list(rows), cols_added, ctr_before, self._auto_ctr),
                      8 * n + 64)
            self.mark_unsaved()
            self._notify('samples_added', start_idx, n)
        return n

    def add_row(self, row):
        """Convenience: add a single row dict."""
        return self.add_samples([row])

    def update_rows(self, updated_samples):
        """Bulk-replace samples by position while keeping id_to_index consistent."""
        label = f"Update {min(len(updated_samples), len(self.samples))} rows"
        with self.operation(label):
            items = []
            cols_added = set()
            cols_before = set(self.columns)
            for i, sample in enumerate(updated_samples):
                if i < len(self.samples):
                    old = self.samples[i]
                    self._idx_remove(old.get('Sample_ID'), i)
                    self.samples[i] = sample
                    self.columns.update(sample.keys())
                    self._idx_add(sample.get('Sample_ID'), i)
                    items.append((i, old, sample))
            cols_added = self.columns - cols_before
            if self._need_rebuild:
                self._rebuild_index()
            if items:
                est = len(items) * (_row_bytes(items[0][1]) + 16)
                self._rec(('replace', items, cols_added), est)
            self.mark_unsaved()
            self._notify('samples_updated')

    def update_row(self, index, updates):
        """Update a row with new values, adding new columns if needed"""
        if 0 <= index < len(self.samples):
            keys = list(updates.keys())
            lab = f"Edit {keys[0]}" if len(keys) == 1 else f"Edit {len(keys)} cells"
            with self.operation(f"{lab} (row {index + 1})"):
                self._do_cells([(index, updates)])
                self.mark_unsaved()
                self._notify('update', index)
            print(f"✅ Updated row {index} with: {keys}")
        else:
            print(f"❌ Index {index} out of range (max: {len(self.samples)-1})")

    def _do_cells(self, pairs):
        """Apply [(idx, {col: val})] recording old values. Returns number of rows touched."""
        items = []
        cols_added = set()
        for idx, upd in pairs:
            if not (0 <= idx < len(self.samples)) or not upd:
                continue
            row = self.samples[idx]
            old = {k: row.get(k, _MISSING) for k in upd}
            new = dict(upd)
            for k in upd:
                if k not in self.columns:
                    cols_added.add(k)
                    self.columns.add(k)
            self._set_cells(idx, new)
            items.append((idx, old, new))
        if self._need_rebuild:
            self._rebuild_index()
        if items:
            self._rec(('cells', items, cols_added),
                      sum(120 + 80 * len(it[2]) for it in items))
        return len(items)

    def delete_rows(self, indices):
        valid = sorted({i for i in indices if 0 <= i < len(self.samples)})
        n = len(valid)
        with self.operation(f"Delete {n} row{'s' if n != 1 else ''}"):
            items = [(i, self.samples[i]) for i in valid]
            old_cols = set(self.columns)
            self._remove_items(items)
            self._rebuild_columns()
            self._rebuild_index()   # re-number remaining rows after deletions shift positions
            if items:
                self._rec(('delete', items, old_cols - self.columns),
                          n * (_row_bytes(items[0][1]) + 16))
            self.mark_unsaved()
            self._notify('samples_deleted', len(indices))

    def merge_rows(self, updates, new_rows, label=None):
        """Apply cell updates [(row_index, {col: value})] and append new_rows as ONE
        undoable operation. Returns (rows_updated, rows_added)."""
        updates = list(updates or [])
        new_rows = list(new_rows or [])
        if not updates and not new_rows:
            return (0, 0)
        with self.operation(label or f"Merge: {len(updates)} updated, {len(new_rows)} added"):
            n_up = self._do_cells(updates) if updates else 0
            if n_up:
                self.mark_unsaved()
                self._notify('samples_updated')
            n_add = self.add_samples(new_rows) if new_rows else 0
        return (n_up, n_add)

    def clear_all(self):
        """Clear all samples and reset state"""
        with self.operation("Clear all data"):
            if self.samples or self.columns:
                self._rec(('clear', list(self.samples), set(self.columns), dict(self.id_to_index),
                           list(self._column_order), self._auto_ctr, self._dups),
                          len(self.samples) * (_row_bytes(self.samples[0]) + 16)
                          if self.samples else 64)
            self.samples.clear()
            self.columns.clear()
            self.id_to_index.clear()
            self._column_order = []
            self._auto_ctr = None
            self._dups = False
            self.mark_unsaved()
            self._notify('samples_cleared')

    # ------------------------------------------------------------------ readers
    def get_all(self):
        return self.samples

    def get_page(self, page, page_size=50):
        start = page * page_size
        end = start + page_size
        return self.samples[start:end]

    def get_by_id(self, sample_id):
        idx = self.id_to_index.get(sample_id)
        return self.samples[idx] if idx is not None else None

    def get_selected(self, indices):
        return [self.samples[i] for i in indices if 0 <= i < len(self.samples)]

    def row_count(self):
        return len(self.samples)

    def get_column_names(self):
        return sorted(list(self.columns))

    def register_observer(self, observer):
        self.observers.append(observer)

    def _notify(self, event, *args):
        for observer in self.observers:
            if hasattr(observer, 'on_data_changed'):
                try:
                    observer.on_data_changed(event, *args)
                except Exception as e:
                    print(f"Observer error: {e}")

    def _rebuild_columns(self):
        self.columns.clear()
        for sample in self.samples:
            self.columns.update(sample.keys())

    def _rebuild_index(self):
        """Rebuild id_to_index from scratch (lowest index wins for duplicate IDs)."""
        d = {}
        dups = False
        for i, sample in enumerate(self.samples):
            sid = sample.get('Sample_ID')
            if sid is None:
                continue
            if sid in d:
                dups = True
            else:
                d[sid] = i
        self.id_to_index = d
        self._dups = dups
        self._need_rebuild = False

    @property
    def column_order(self):
        """Get column order (auto-generates if not set)"""
        if not self._column_order:
            self._column_order = sorted(self.columns)
        return self._column_order

    @column_order.setter
    def column_order(self, order):
        """Set column order (undoable)"""
        with self.operation("Change column order"):
            self._rec(('order', list(self._column_order), list(order)),
                      16 * (len(self._column_order) + len(order)))
            self._column_order = order

    def user_column_order(self):
        """The column order the user chose by dragging, or None while the table uses its default layout.
        An order that is simply alphabetical is what the getter above auto-fills, so it is not a choice."""
        o = self._column_order
        if not o or list(o) == sorted(o):
            return None
        return list(o)

    def set_column_order(self, order, label="Move column"):
        """Undoable, saved with the project, and the table redraws. An empty list restores the default layout."""
        with self.operation(label):
            self._rec(('order', list(self._column_order), list(order)),
                      16 * (len(self._column_order) + len(order)))
            self._column_order = list(order)
            self.mark_unsaved()
            self._notify('samples_updated')

    def column_filled(self, col):
        """How many rows hold something in this column (empty text and None do not count)."""
        return sum(1 for r in self.samples if r.get(col) not in (None, "") and str(r.get(col)).strip() != "")

    def delete_column(self, col, order=None):
        """Remove a column from every row (one undo step). Returns 'ok', 'missing' or 'bad' (Sample_ID)."""
        if col not in self.columns:
            return 'missing'
        if col == 'Sample_ID' or col == '\u2610':
            return 'bad'
        items = [(i, {col: r[col]}, {col: _MISSING}) for i, r in enumerate(self.samples) if col in r]
        with self.operation(f"Delete column {col}"):
            if items:
                self._rec(('colrename', items, set(), {col}), sum(160 + 60 for _ in items))
                for idx, _o, nm in items:
                    self._set_cells(idx, nm)
            self.columns.discard(col)
            if order is not None:
                fixed = [c for c in order if c != col]
                self._rec(('order', list(self._column_order), fixed), 16 * (len(self._column_order) + len(fixed)))
                self._column_order = fixed
            self.mark_unsaved()
            self._notify('samples_updated')
        return 'ok'

    def rename_conflicts(self, old, new):
        """Rows where both columns hold different text: renaming `old` onto the existing `new` keeps new's."""
        n = 0
        for r in self.samples:
            a, b = r.get(old), r.get(new)
            if a not in (None, "") and b not in (None, "") and str(a).strip() != str(b).strip():
                n += 1
        return n

    def rename_column(self, old, new, merge=False, order=None):
        """Rename a column in every row (one undo step). Returns 'ok', 'merged', 'same', 'missing', 'bad' or
        'exists' (the new name is already a column: call again with merge=True to fold the old one into it;
        cells already filled in the existing column win, empty ones take the old column's value).
        `order` = the column order to store afterwards (the caller knows what is on screen)."""
        new = str(new).strip()
        if old not in self.columns:
            return 'missing'
        if not new or new == '☐' or old == 'Sample_ID' or new == 'Sample_ID':
            return 'bad'
        if new == old:
            return 'same'
        target = next((c for c in self.columns if c.lower() == new.lower() and c != old), None)
        if target is not None and not merge:
            return 'exists'
        dest = target or new
        items = []
        for i, row in enumerate(self.samples):
            if old not in row:
                continue
            val = row[old]
            prev = row.get(dest, _MISSING)
            keep = prev if (prev is not _MISSING and str(prev).strip() != "") else val
            items.append((i, {old: val, dest: prev}, {old: _MISSING, dest: keep}))
        add_cols = {dest} - self.columns
        with self.operation(f"Rename column {old} to {dest}"):
            if items:
                self._rec(('colrename', items, add_cols, {old}),
                          sum(160 + 60 * 2 for _ in items))
                for idx, _o, nm in items:
                    self._set_cells(idx, nm)
            self.columns.discard(old)
            self.columns |= {dest}
            if order is not None:
                fixed = []
                for c in order:
                    c = dest if c == old else c
                    if c not in fixed:
                        fixed.append(c)
                self._rec(('order', list(self._column_order), fixed), 16 * (len(self._column_order) + len(fixed)))
                self._column_order = fixed
            self.mark_unsaved()
            self._notify('samples_updated')
        return 'merged' if target is not None else 'ok'

    def add_columns(self, names, default=""):
        """Add empty columns to every row (one undo step). Existing names are left untouched.
        Returns (added, skipped); needs at least one row, since columns live in the rows."""
        seen = {c.lower() for c in self.columns}
        added, skipped = [], []
        for n in names:
            n = str(n).strip()
            if not n:
                continue
            if n.lower() in seen:
                skipped.append(n)
                continue
            seen.add(n.lower())
            added.append(n)
        if not added or not self.samples:
            return [], skipped
        label = f"Add column {added[0]}" if len(added) == 1 else f"Add {len(added)} columns"
        with self.operation(label):
            self._do_cells([(i, {n: default for n in added}) for i in range(len(self.samples))])
            self.mark_unsaved()
            self._notify('samples_updated')
        return added, skipped

    def notify_all_observers(self, event, *args):
        """Public method to notify all observers of a data change"""
        self._notify(event, *args)

    def notify_observers(self, event='samples_updated', *args):
        """Alias used by some callers."""
        self._notify(event, *args)
