"""
Project Manager - Save and load entire project state
Fully converted to ttkbootstrap with dark theme consistency
FIXED: Added transactional saves with backup and recovery
"""

import json
import os
import zlib
import tkinter as tk
from tkinter import messagebox, filedialog
import ttkbootstrap as ttk
from ttkbootstrap.constants import *
from pathlib import Path
from datetime import datetime
from typing import Dict, Any
import shutil
import tempfile

class _CorruptProject(ValueError):
    """The project file is incomplete or fails its integrity check."""


class ProjectManager:
    """
    Manages project save/load functionality
    """
    RECENT_FILE = Path("config") / "recent_projects.json"
    MAX_RECENT = 10

    def __init__(self, app):
        self.app = app
        self.current_project_file = None
        self.backup_dir = Path("backups")
        self.backup_dir.mkdir(parents=True, exist_ok=True)

    # ---- recent projects --------------------------------------------------
    def get_recent_projects(self):
        """Recent project paths (newest first), dropping files that no longer exist."""
        try:
            items = json.loads(self.RECENT_FILE.read_text(encoding="utf-8"))
        except Exception:
            return []
        return [p for p in items if isinstance(p, str) and Path(p).exists()]

    def _remember_project(self, filepath):
        """Put a saved/opened project at the top of the recent list."""
        try:
            fp = str(Path(filepath).resolve())
            items = [p for p in self.get_recent_projects() if p != fp]
            items.insert(0, fp)
            self.RECENT_FILE.parent.mkdir(parents=True, exist_ok=True)
            self.RECENT_FILE.write_text(json.dumps(items[:self.MAX_RECENT], indent=2), encoding="utf-8")
        except Exception as e:
            print(f"Could not update the recent projects list: {e}")

    # ---- project file layout (rows streamed, one JSON object per line) -------------------------
    # The file is still ONE ordinary JSON document (old versions open it with json.load):
    #   {"metadata": {..., "layout": "rows-per-line/1", "row_count": N}, "data": {"samples": [
    #   {row},
    #   {row}
    #   ], "column_order": [...]}, "ui_state": {...}, "settings": {...}, "integrity": {"rows": N, "crc32": C, "row_bytes": B}}
    # crc32/row_bytes cover every byte of the row lines (separators included). Files written by older
    # versions (json.dump indent=2) have no such header and are read with json.load as before.
    STREAM_LAYOUT = "rows-per-line/1"
    _HEADER_START = b'{"metadata": {'
    _HEADER_END = b'"data": {"samples": ['
    WRITE_CHUNK_ROWS = 5000
    # MB of RAM per MB of project file (low, high), MEASURED 2026-12-20 on 30-column tables (9 text + 21 floats):
    # new layout 3.7x (1M rows) .. 4.4x (100k, incl. interpreter); old indent=2 layout peak 3.3x (json.load text + objects).
    # Text-heavy tables cost less per file byte, so the range is deliberately wide.
    LOAD_RAM_FACTOR_STREAM = (3.7, 4.6)
    LOAD_RAM_FACTOR_OLD = (3.3, 4.0)
    _autosave_marker = None

    @staticmethod
    def _enc(ascii_only):
        return json.JSONEncoder(separators=(",", ":"), ensure_ascii=ascii_only).encode   # C encoder (no indent)

    def _write_project_stream(self, fobj, project_data, progress=None):
        """Write project_data to the binary file object in the one-row-per-line layout. Rows come from
        project_data['data']['samples'] and the table is never serialised as one string.
        Returns {'rows', 'crc32', 'row_bytes', 'bytes'}. progress(bytes_done, bytes_total): optional,
        bytes_total is an estimate."""
        enc, enc_a = self._enc(False), self._enc(True)
        data = project_data.get('data', {})
        rows = list(data.get('samples') or [])      # pointer snapshot only (8 B/row); rows are not copied
        n = len(rows)
        meta = dict(project_data.get('metadata', {}))
        meta['layout'] = self.STREAM_LAYOUT
        meta['row_count'] = n
        head = ('{"metadata": ' + enc_a(meta) + ', "data": {"samples": [\n').encode('ascii')
        fobj.write(head)
        written = len(head)
        crc = row_bytes = last_report = 0
        step = self.WRITE_CHUNK_ROWS
        for i in range(0, n, step):
            part = rows[i:i + step]
            sep = ",\n" if i + step < n else "\n"
            try:
                blob = (",\n".join([enc(r) for r in part]) + sep).encode('utf-8')
            except UnicodeEncodeError:               # lone surrogates etc.: escape this chunk instead
                blob = (",\n".join([enc_a(r) for r in part]) + sep).encode('ascii')
            crc = zlib.crc32(blob, crc)
            fobj.write(blob)
            row_bytes += len(blob)
            written += len(blob)
            if progress is not None and written - last_report >= (1 << 20):
                last_report = written
                progress(written, int(written * n / max(1, i + len(part))))
        crc &= 0xffffffff
        tail = "]" + "".join(", " + enc_a(k) + ": " + enc_a(v) for k, v in data.items() if k != 'samples') + "}"
        for k, v in project_data.items():
            if k not in ('metadata', 'data'):
                tail += ", " + enc_a(k) + ": " + enc_a(v)
        tail += ', "integrity": ' + enc_a({'rows': n, 'crc32': crc, 'row_bytes': row_bytes}) + "}\n"
        tb = tail.encode('ascii')
        fobj.write(tb)
        written += len(tb)
        if progress is not None:
            progress(written, written)
        return {'rows': n, 'crc32': crc, 'row_bytes': row_bytes, 'bytes': written}

    BLOCK_BYTES = 1 << 20

    def _scan_row_blocks(self, f, on_rows):
        """Read the row region of the layout in blocks of whole lines. Calls on_rows(blob) for every block of
        row lines (each line ends with a newline) and returns the tail line (the first line that starts with
        ']'), or None if the file ends without one. Rows never start with ']' and JSON strings cannot hold a raw
        newline, so '\\n]' only occurs at the tail."""
        carry = b""
        while True:
            block = f.read(self.BLOCK_BYTES)
            data = carry + block if carry else block
            if not data:
                return None
            if data.startswith(b"]"):
                idx = -1
            else:
                idx = data.find(b"\n]")
            if idx >= 0 or data.startswith(b"]"):
                cut = idx + 1                    # rows end after the newline; tail starts at the ']'
                if cut:
                    on_rows(data[:cut])
                return data[cut:] + f.read()
            if not block:                        # EOF without a tail
                if data:
                    on_rows(data)
                return None
            last = data.rfind(b"\n")
            if last < 0:
                carry = data
                continue
            on_rows(data[:last + 1])
            carry = data[last + 1:]

    def _verify_project_file(self, path, expected, progress=None):
        """Re-read the written file as a stream (the table is NOT json-loaded) and check size, header,
        row count, checksum and the tail record."""
        total = os.path.getsize(path)
        if total != expected['bytes']:
            raise IOError(f"Verification failed: file is {total} bytes, expected {expected['bytes']}")
        st = {'crc': 0, 'rows': 0, 'rb': 0}

        def on_rows(blob):
            st['crc'] = zlib.crc32(blob, st['crc'])
            st['rows'] += blob.count(b"\n")
            st['rb'] += len(blob)
            if progress is not None:
                progress(st['rb'], total)

        with open(path, 'rb', buffering=1 << 20) as f:
            head = f.readline()
            if not (head.startswith(self._HEADER_START) and head.rstrip().endswith(self._HEADER_END)):
                raise IOError("Verification failed: bad header")
            json.loads(head.rstrip() + b"]}}")
            tail = self._scan_row_blocks(f, on_rows)
        crc, rows, rb = st['crc'], st['rows'], st['rb']
        if tail is None or tail.count(b"\n") != 1 or not tail.endswith(b"\n"):
            raise IOError("Verification failed: end of file not found or trailing data")
        info = json.loads(b'{"data": {"samples": [' + tail)['integrity']
        crc &= 0xffffffff
        if not (rows == expected['rows'] == info['rows'] and crc == expected['crc32'] == info['crc32']
                and rb == expected['row_bytes'] == info['row_bytes']):
            raise IOError(f"Verification failed: {rows} of {expected['rows']} rows, checksum mismatch")
        if progress is not None:
            progress(total, total)
        return True

    def _read_project_stream(self, f, first_line, file_size, progress=None):
        """Parse the one-row-per-line layout (binary file `f` positioned after `first_line`).
        Everything (structure, row types, row count, checksum) is validated; the hub is not touched."""
        header = json.loads(first_line.rstrip() + b"]}}")
        meta = header.get('metadata')
        if not isinstance(meta, dict):
            raise _CorruptProject("Missing metadata in project file")
        rows = []
        st = {'crc': 0, 'rb': 0}

        def on_rows(blob):
            st['crc'] = zlib.crc32(blob, st['crc'])
            st['rb'] += len(blob)
            chunk = json.loads(b"[" + blob.rstrip(b"\n").rstrip(b",") + b"]")
            for r in chunk:
                if type(r) is not dict:
                    raise _CorruptProject("Project file is corrupt (a row is not an object)")
            rows.extend(chunk)
            if progress is not None:
                progress(len(first_line) + st['rb'], file_size)

        tail = self._scan_row_blocks(f, on_rows)
        crc, rb = st['crc'], st['rb']
        if tail is None:
            raise _CorruptProject("Project file is incomplete (truncated): end of file not found")
        rest = json.loads(b'{"data": {"samples": [' + tail)
        info = rest.get('integrity')
        if not isinstance(info, dict):
            raise _CorruptProject("Project file is incomplete (no integrity record)")
        if (info.get('rows') != len(rows) or meta.get('row_count') != len(rows)
                or info.get('crc32') != (crc & 0xffffffff) or info.get('row_bytes') != rb):
            raise _CorruptProject(f"Project file is corrupt: {len(rows)} rows read, "
                                  f"{meta.get('row_count')} expected, or checksum mismatch")
        data = dict(rest.get('data') or {})
        data['samples'] = rows
        out = {'metadata': meta, 'data': data}
        for k, v in rest.items():
            if k not in ('data', 'integrity'):
                out[k] = v
        if progress is not None:
            progress(file_size, file_size)
        return out

    def _estimate_load_ram_mb(self, file_size, streaming):
        lo, hi = self.LOAD_RAM_FACTOR_STREAM if streaming else self.LOAD_RAM_FACTOR_OLD
        mb = file_size / 1048576.0
        return mb * lo, mb * hi

    def _confirm_large_load(self, file_size, streaming):
        """Advisory memory check (engines/memory_guard). True = go on. Asks Yes/No only when the estimate is
        a big share of the free RAM; unknown free RAM or any failure of the check -> go on."""
        try:
            try:
                from engines import memory_guard as mg
            except ImportError:
                import memory_guard as mg
            lo, hi = self._estimate_load_ram_mb(file_size, streaming)
            try:
                hub_mb = mg.hub_memory_mb(self.app.data_hub)   # the open table stays until the new one is valid
            except Exception:
                hub_mb = 0.0
            lo, hi = lo + hub_mb, hi + hub_mb
            avail = mg.available_memory_mb()
            if avail is None or hi <= mg.WARN_FRACTION * avail:
                return True
            if lo > mg.DANGER_FRACTION * avail:
                lead = "It will most likely NOT fit: the computer may freeze, swap heavily or close the program."
            elif hi > mg.DANGER_FRACTION * avail:
                lead = "It may not fit and could freeze the computer or close the program."
            else:
                lead = "It will use more than half of the free memory; the computer may become slow."
            msg = (f"This project file is {mg._fmt(file_size / 1048576.0)} and needs about {mg._fmt(lo)} to "
                   f"{mg._fmt(hi)} of memory (including the data already open); about {mg._fmt(avail)} is free now.\n"
                   f"{lead}\nClose other programs first if you can.\n\nLoad the project anyway?")
            return bool(messagebox.askyesno("⚠️ Large project", msg))
        except Exception as e:                      # advisory only: a failing check must never block loading
            print(f"Memory check skipped: {e}")
            return True

    def _write_atomic(self, filepath, project_data, progress=None, verify=True):
        """Stream project_data to a temp file next to filepath and verify it. Returns (temp_path, stats);
        the temp file is removed again if anything fails."""
        with tempfile.NamedTemporaryFile(mode='wb', dir=Path(filepath).parent, suffix='.tmp',
                                         delete=False, buffering=1 << 20) as tf:
            temp_file = Path(tf.name)
            try:
                stats = self._write_project_stream(tf, project_data, progress)
                tf.flush()
                os.fsync(tf.fileno())
            except BaseException:
                tf.close()
                temp_file.unlink(missing_ok=True)
                raise
        try:
            if verify:
                self._verify_project_file(temp_file, stats, progress)
        except BaseException:
            temp_file.unlink(missing_ok=True)
            raise
        return temp_file, stats

    def autosave_project(self, filepath, force=False, progress=None):
        """Write a recovery copy (streamed, atomic, no second copy of the table). Returns False without
        writing when nothing changed since the last call for this hub (hub change counter), True when written.
        Intended for features/auto_save.py in place of its own json.dump(indent=2)."""
        hub = self.app.data_hub
        marker = (id(hub), getattr(hub, '_change_count', None), getattr(hub, '_last_change_time', None),
                  len(hub.samples))
        if not force and marker == self._autosave_marker and Path(filepath).exists():
            return False
        data = self._collect_project_data()
        data['metadata']['auto_save'] = True
        data['metadata']['auto_save_time'] = datetime.now().isoformat()
        Path(filepath).parent.mkdir(parents=True, exist_ok=True)
        temp_file, _ = self._write_atomic(filepath, data, progress, verify=False)
        os.replace(temp_file, filepath)
        self._autosave_marker = marker
        return True

    def autosave_is_current(self, filepath) -> bool:
        """True when the recovery copy at filepath holds the table as it is now (nothing changed since it was written)."""
        try:
            hub = self.app.data_hub
            marker = (id(hub), getattr(hub, '_change_count', None), getattr(hub, '_last_change_time', None),
                      len(hub.samples))
            return marker == self._autosave_marker and Path(filepath).exists()
        except Exception:
            return False

    def save_project(self, filepath: str = None, progress=None, quiet: bool = False) -> bool:
        """
        Save entire project state to file with transactional safety

        Includes:
        - All data samples
        - Current filters and view settings
        - Classification results
        - UI state (selected tab, etc.)
        """
        if filepath is None:
            try:
                from engines import user_data as _ud
                _sd = _ud.start_dir("project")
            except Exception:
                _ud, _sd = None, ""
            filepath = filedialog.asksaveasfilename(
                **({"initialdir": _sd} if _sd else {}),
                defaultextension=".stproj",
                filetypes=[
                    ("Scientific Toolkit Project", "*.stproj"),
                    ("JSON files", "*.json"),
                    ("All files", "*.*")
                ],
                initialfile=f"project_{datetime.now().strftime('%Y%m%d_%H%M%S')}.stproj"
            )

        if not filepath:
            return False
        try:
            from engines import user_data as _ud2
            _ud2.remember_dir("project", str(filepath))
        except Exception:
            pass

        # Transactional save: stream to a temp file, verify it, back up the old file, atomic replace
        temp_file = None
        backup_file = None

        try:
            project_data = self._collect_project_data()
            temp_file, _stats = self._write_atomic(filepath, project_data, progress, verify=True)
            del project_data

            # Create backup of existing file if it exists (hard link: instant, falls back to a copy)
            existing = Path(filepath)
            if existing.exists():
                backup_file = self.backup_dir / f"{existing.stem}_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.stproj"
                try:
                    if backup_file.exists():
                        backup_file.unlink()
                    os.link(existing, backup_file)
                except OSError:
                    shutil.copy2(existing, backup_file)

            os.replace(temp_file, existing)          # atomic on POSIX and Windows
            temp_file = None

            # Notify auto-save that manual save happened
            if hasattr(self.app, 'auto_save') and self.app.auto_save is not None:
                if hasattr(self.app.auto_save, 'manual_save_triggered'):
                    self.app.auto_save.manual_save_triggered()
            try:
                self.app.data_hub.mark_saved()
            except Exception:
                pass

            self.current_project_file = str(existing)
            self._remember_project(existing)

            # Clean up old backups (keep last 5)
            self._cleanup_old_backups()

            if not quiet:
                messagebox.showinfo("✅ Success", f"Project saved to:\n{filepath}")
            return True

        except Exception as e:
            # Clean up temporary file
            if temp_file and temp_file.exists():
                try:
                    temp_file.unlink()
                except:
                    pass

            if quiet:                                    # background save: no dialog from a worker thread
                print(f"Auto-save to the project file failed: {e}")
            else:
                messagebox.showerror("❌ Save Error", f"Failed to save project:\n{e}")
            return False

    def load_project(self, filepath: str = None, progress=None) -> bool:
        """
        Load project from file with validation
        """
        if filepath is None:
            try:
                from engines import user_data as _ud
                _sd = _ud.start_dir("project")
            except Exception:
                _ud, _sd = None, ""
            filepath = filedialog.askopenfilename(
                **({"initialdir": _sd} if _sd else {}),
                filetypes=[
                    ("Scientific Toolkit Project", "*.stproj"),
                    ("JSON files", "*.json"),
                    ("All files", "*.*")
                ]
            )

        if not filepath:
            return False
        try:
            from engines import user_data as _ud2
            _ud2.remember_dir("project", str(filepath))
        except Exception:
            pass

        if not Path(filepath).exists():
            messagebox.showerror("❌ Error", f"File not found:\n{filepath}")
            return False

        # Validate file before loading
        try:
            file_size = Path(filepath).stat().st_size
            with open(filepath, 'rb', buffering=1 << 20) as f:
                first = f.readline(1 << 20)
                streaming = (first.startswith(self._HEADER_START) and first.rstrip().endswith(self._HEADER_END)
                             and self.STREAM_LAYOUT.encode() in first)
                # no size cap any more: advisory memory check instead (Yes/No, never silent)
                if not self._confirm_large_load(file_size, streaming):
                    return False
                if streaming:
                    project_data = self._read_project_stream(f, first, file_size, progress)
                else:
                    project_data = None
            if project_data is None:               # old layout: one json.load
                with open(filepath, 'r', encoding='utf-8') as f:
                    project_data = json.load(f)

            # Validate required fields
            if not isinstance(project_data, dict):
                raise ValueError("Invalid project file format")

            if 'metadata' not in project_data:
                raise ValueError("Missing metadata in project file")

            if 'data' not in project_data:
                raise ValueError("Missing data in project file")

            # Restore the data
            self._restore_project_data(project_data)
            del project_data

            self.current_project_file = filepath
            self._remember_project(filepath)
            messagebox.showinfo("✅ Success", f"Project loaded from:\n{filepath}")
            return True

        except json.JSONDecodeError as e:
            messagebox.showerror("❌ Load Error", f"Invalid JSON in project file:\n{e}")
            return False
        except Exception as e:
            messagebox.showerror("❌ Load Error", f"Failed to load project:\n{e}")
            return False

    def _cleanup_old_backups(self):
        """Keep only the 5 most recent backups"""
        try:
            backups = sorted(self.backup_dir.glob("*.stproj"), key=lambda p: p.stat().st_mtime, reverse=True)
            for old_backup in backups[5:]:
                old_backup.unlink()
        except Exception as e:
            print(f"⚠️ Failed to cleanup old backups: {e}")  # Silently fail on cleanup errors

    def _safe_notebook_index(self, notebook):
        """Return the selected notebook tab index, or 0 if nothing is selected.

        notebook.select() returns an empty string when no tab is selected, and
        calling notebook.index('') raises a TclError. Guard against that here.
        """
        try:
            selection = notebook.select()
            if not selection:
                return 0
            return notebook.index(selection)
        except (tk.TclError, AttributeError):
            return 0

    def _safe_column_order(self):
        """Copy of the hub's column order, all str (JSON turns other key types into str anyway)."""
        hub = self.app.data_hub
        try:
            order = list(hub.column_order)
        except TypeError:                           # mixed key types cannot be sorted
            order = sorted(hub.columns, key=str)
        return [c if isinstance(c, str) else str(c) for c in order]

    def _collect_project_data(self) -> Dict[str, Any]:
        """Collect all project data"""
        data = {
            'metadata': {
                'version': '2.0',
                'saved_at': datetime.now().isoformat(),
                'app_version': '3.0'
            },
            'data': {
                'samples': self.app.data_hub.get_all(),
                'column_order': self._safe_column_order()
            },
            'ui_state': {},
            'settings': {}
        }

        # Collect UI state from center panel
        if hasattr(self.app, 'center'):
            data['ui_state']['center'] = {
                'current_page': self.app.center.current_page,
                'page_size': self.app.center.page_size,
                'search_text': self.app.center.search_var.get(),
                'filter_value': self.app.center.filter_var.get(),
                'hidden_columns': sorted(getattr(self.app.center, 'hidden_columns', ()) or ()),
                'column_filters': {c: sorted(v) for c, v in (getattr(self.app.center, 'col_filters', {}) or {}).items()},
                'extra_sort': [list(k) for k in (getattr(self.app.center, 'extra_sort', []) or [])],
                'selected_tab': self._safe_notebook_index(self.app.center.notebook)
            if self.app.center.notebook else 0
            }

        # Collect classification state from right panel
        if hasattr(self.app, 'right'):
            data['ui_state']['right'] = {
                'selected_scheme': self.app.right.scheme_var.get(),
                'run_target': self.app.right.run_target.get()
            }

        # Collect window geometry
        data['ui_state']['window'] = {
            'geometry': self.app.root.geometry()
        }

        return data

    def _restore_project_data(self, project_data: Dict[str, Any]):
        """Restore project data"""

        self._validate_project_data(project_data)        # before anything in the hub is touched
        hub = self.app.data_hub
        data = project_data.get('data', {})
        samples = data.get('samples') or []

        # One clean replacement: no per-step observer events, no undo records (old table is freed at once)
        saved_obs = saved_hist = None
        if hasattr(hub, 'observers'):
            saved_obs, hub.observers = hub.observers, []
        if hasattr(hub, 'history_enabled'):
            saved_hist, hub.history_enabled = hub.history_enabled, False
        try:
            hub.clear_all()
            if samples:
                hub.add_samples(samples)
            order = self._clean_column_order(data.get('column_order'), hub)
            if order:
                hub.column_order = order
        finally:
            if saved_obs is not None:
                hub.observers = saved_obs
            if saved_hist is not None:
                hub.history_enabled = saved_hist
        del samples

        # Restore UI state
        ui_state = project_data.get('ui_state', {})

        # Restore center panel state
        if 'center' in ui_state and hasattr(self.app, 'center'):
            center_state = ui_state['center']

            if 'search_text' in center_state:
                self.app.center.search_var.set(center_state['search_text'])

            if 'filter_value' in center_state:
                self.app.center.filter_var.set(center_state['filter_value'])

            if 'current_page' in center_state:
                self.app.center.current_page = center_state['current_page']

            # table view: hidden columns, column filters, extra sort keys (older projects have none of these)
            try:
                self.app.center.hidden_columns = set(center_state.get('hidden_columns') or [])
                self.app.center.col_filters = {c: set(v) for c, v in (center_state.get('column_filters') or {}).items()}
                self.app.center.extra_sort = [(k[0], bool(k[1])) for k in (center_state.get('extra_sort') or [])]
            except Exception:
                pass

            if 'selected_tab' in center_state and self.app.center.notebook:
                try:
                    self.app.center.notebook.select(center_state['selected_tab'])
                except:
                    pass

        # Restore right panel state
        if 'right' in ui_state and hasattr(self.app, 'right'):
            right_state = ui_state['right']

            if 'selected_scheme' in right_state:
                self.app.right.scheme_var.set(right_state['selected_scheme'])

            if 'run_target' in right_state:
                self.app.right.run_target.set(right_state['run_target'])

        # Restore window geometry
        if 'window' in ui_state:
            window_state = ui_state['window']
            if 'geometry' in window_state:
                try:
                    self.app.root.geometry(window_state['geometry'])
                except:
                    pass

        # A loaded project replaces everything: older undo steps would refer to rows that no longer exist
        try:
            self.app.data_hub.clear_history()
        except Exception as e:
            print(f"clear_history skipped: {e}")

        # Refresh UI - each event once, after the column order is in place
        if hasattr(hub, '_notify'):
            hub._notify('samples_cleared')
            hub._notify('samples_added', 0, len(hub.samples))
        else:
            if hasattr(self.app, 'center') and hasattr(self.app.center, '_refresh'):
                self.app.center._refresh()
            if hasattr(self.app, 'right') and hasattr(self.app.right, '_update_hud'):
                self.app.right._update_hud()
        try:
            hub.mark_saved()                            # the hub now equals the file
        except Exception:
            pass

    @staticmethod
    def _validate_project_data(project_data):
        data = project_data.get('data', {})
        if not isinstance(data, dict):
            raise ValueError("Invalid 'data' section in project file")
        samples = data.get('samples')
        if samples is None:
            return
        if not isinstance(samples, list):
            raise ValueError("Invalid project file: 'samples' must be a list")
        for i, r in enumerate(samples):
            if not isinstance(r, dict):
                raise ValueError(f"Invalid project file: row {i} is not an object")

    @staticmethod
    def _clean_column_order(order, hub):
        """Saved order -> only str entries that exist as columns (no duplicates, order kept; a partial order stays
        partial, as the hub allows). Missing/invalid/empty after cleaning -> None (hub default)."""
        if not isinstance(order, list):
            return None
        cols = set(hub.columns)
        seen, out = set(), []
        for c in order:
            if isinstance(c, str) and c in cols and c not in seen:
                seen.add(c)
                out.append(c)
        if not out:
            return None
        return out

    def new_project(self):
        """Create a new project (clear everything)"""
        if self.app.data_hub.get_all():
            if not messagebox.askyesno("🆕 New Project",
                "This will clear all current data. Continue?"):
                return False

        self.app.data_hub.clear_all()
        try:
            self.app.data_hub.clear_history()    # a new project starts with an empty undo list
        except Exception as e:
            print(f"clear_history skipped: {e}")
        self.current_project_file = None

        # Reset UI state
        if hasattr(self.app, 'center'):
            self.app.center.search_var.set("")
            self.app.center.filter_var.set("All")
            self.app.center.current_page = 0

        if hasattr(self.app, 'right'):
            self.app.right.run_target.set("all")

        messagebox.showinfo("✅ New Project", "New project created")
        return True

    def get_current_project_name(self) -> str:
        """Get current project filename"""
        if self.current_project_file:
            return Path(self.current_project_file).name
        return "Untitled Project"


class ProjectDialog:
    """
    Project management dialog for creating/loading/saving projects
    """
    def __init__(self, parent, project_manager):
        self.project_manager = project_manager
        self.app = project_manager.app
        self.window = ttk.Toplevel(parent)
        self.window.title("📁 Project Manager")
        self.window.geometry("500x400")
        self.window.transient(parent)
        self.window.grab_set()

        self._build_ui()
        self._center_window()

    def _center_window(self):
        """Center the window on screen"""
        self.window.update_idletasks()
        w = self.window.winfo_width()
        h = self.window.winfo_height()
        x = (self.window.winfo_screenwidth() // 2) - (w // 2)
        y = (self.window.winfo_screenheight() // 2) - (h // 2)
        self.window.geometry(f"+{x}+{y}")

    def _build_ui(self):
        """Build the project management UI"""
        # Main container
        main = ttk.Frame(self.window, padding=20)
        main.pack(fill=BOTH, expand=True)

        # Title
        ttk.Label(main, text="Project Manager",
                 font=("TkDefaultFont", 16, "bold")).pack(pady=(0, 20))

        # Current project info
        info_frame = ttk.Labelframe(main, text="Current Project", padding=10)
        info_frame.pack(fill=X, pady=(0, 20))

        current_name = self.project_manager.get_current_project_name()
        ttk.Label(info_frame, text=f"Project: {current_name}",
                 font=("TkDefaultFont", 11)).pack(anchor=W)

        if self.project_manager.current_project_file:
            ttk.Label(info_frame,
                     text=f"Location: {self.project_manager.current_project_file}",
                     bootstyle="secondary",
                     wraplength=400).pack(anchor=W, pady=(5, 0))

        # Action buttons
        btn_frame = ttk.Frame(main)
        btn_frame.pack(fill=X, pady=10)

        # New Project
        new_btn = ttk.Button(btn_frame, text="🆕 New Project",
                            command=self._new_project,
                            bootstyle="info-outline", width=20)
        new_btn.pack(pady=5, fill=X)

        # Open Project
        open_btn = ttk.Button(btn_frame, text="📂 Open Project",
                             command=self._open_project,
                             bootstyle="primary-outline", width=20)
        open_btn.pack(pady=5, fill=X)

        # Save Project
        save_btn = ttk.Button(btn_frame, text="💾 Save Project",
                             command=self._save_project,
                             bootstyle="success-outline", width=20)
        save_btn.pack(pady=5, fill=X)

        # Save As
        saveas_btn = ttk.Button(btn_frame, text="💾 Save Project As...",
                               command=self._save_project_as,
                               bootstyle="warning-outline", width=20)
        saveas_btn.pack(pady=5, fill=X)

        # Recent projects (if implemented)
        recent_frame = ttk.Labelframe(main, text="Recent Projects", padding=10)
        recent_frame.pack(fill=BOTH, expand=True, pady=(20, 10))

        recent = self.project_manager.get_recent_projects()
        if not recent:
            ttk.Label(recent_frame, text="No recent projects yet. Saved and opened projects are listed here.",
                      bootstyle="secondary").pack(expand=True)
        else:
            lb_frame = ttk.Frame(recent_frame)
            lb_frame.pack(fill=BOTH, expand=True)
            self._recent_paths = recent
            self._recent_list = tk.Listbox(lb_frame, height=min(8, len(recent)), activestyle="none",
                                           exportselection=False)
            sb = ttk.Scrollbar(lb_frame, orient="vertical", command=self._recent_list.yview)
            self._recent_list.configure(yscrollcommand=sb.set)
            for pth in recent:
                self._recent_list.insert(tk.END, f"{Path(pth).name}    —    {Path(pth).parent}")
            self._recent_list.pack(side=LEFT, fill=BOTH, expand=True)
            sb.pack(side=RIGHT, fill=Y)
            self._recent_list.bind("<Double-Button-1>", lambda e: self._open_recent())
            ttk.Button(recent_frame, text="Open selected", command=self._open_recent,
                       bootstyle="info-outline").pack(pady=(6, 0))

        # Close button
        ttk.Button(main, text="Close", command=self.window.destroy,
                  bootstyle="secondary", width=15).pack(pady=(10, 0))

    def _new_project(self):
        """Create a new project"""
        if self.project_manager.new_project():
            self.window.destroy()

    def _open_project(self):
        """Open a project"""
        if self.project_manager.load_project():
            self.window.destroy()

    def _save_project(self):
        """Save current project"""
        if self.project_manager.current_project_file:
            if self.project_manager.save_project(self.project_manager.current_project_file):
                self.window.destroy()
        else:
            self._save_project_as()

    def _save_project_as(self):
        """Save project with new filename"""
        if self.project_manager.save_project():
            self.window.destroy()

    def _open_recent(self):
        """Open the project selected in the recent list."""
        sel = self._recent_list.curselection() if hasattr(self, "_recent_list") else ()
        if not sel:
            messagebox.showinfo("Recent projects", "Select a project in the list first.", parent=self.window)
            return
        if self.project_manager.load_project(self._recent_paths[sel[0]]):
            self.window.destroy()


class ProjectInfoBar(ttk.Frame):
    """
    Project information bar for main window status area
    """
    def __init__(self, master, project_manager, **kwargs):
        super().__init__(master, **kwargs)
        self.project_manager = project_manager

        self._build_ui()
        self._update_display()

    def _build_ui(self):
        """Build the info bar UI"""
        # Project icon
        ttk.Label(self, text="📁", font=("TkDefaultFont", 12)).pack(side=LEFT, padx=(5, 2))

        # Project name
        self.name_label = ttk.Label(self, text="", font=("TkDefaultFont", 10, "bold"))
        self.name_label.pack(side=LEFT, padx=2)

        # Save indicator (if unsaved changes)
        self.save_indicator = ttk.Label(self, text="", font=("TkDefaultFont", 12))
        self.save_indicator.pack(side=LEFT, padx=2)

        # Project buttons
        ttk.Button(self, text="Save", command=self._quick_save,
                  bootstyle="success-link", width=6).pack(side=LEFT, padx=5)

        ttk.Button(self, text="Open", command=self._open_project_dialog,
                  bootstyle="primary-link", width=6).pack(side=LEFT, padx=2)

        ttk.Button(self, text="Manage", command=self._open_project_dialog,
                  bootstyle="info-link", width=8).pack(side=LEFT, padx=2)

    def _quick_save(self):
        """Quick save current project"""
        if self.project_manager.current_project_file:
            self.project_manager.save_project(self.project_manager.current_project_file)
        else:
            self.project_manager.save_project()
        self._update_display()

    def _open_project_dialog(self):
        """Open the full project manager dialog"""
        ProjectDialog(self, self.project_manager)

    def _update_display(self):
        """Update the display with current project info"""
        name = self.project_manager.get_current_project_name()
        self.name_label.config(text=name)

        # Check for unsaved changes
        if hasattr(self.project_manager.app, 'data_hub'):
            if self.project_manager.app.data_hub.has_unsaved_changes():
                self.save_indicator.config(text="●", bootstyle="danger")
            else:
                self.save_indicator.config(text="○", bootstyle="secondary")

        # Schedule next update
        self.after(1000, self._update_display)
