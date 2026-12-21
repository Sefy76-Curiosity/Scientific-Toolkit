"""
Left Panel - 10% width, Data Input
Manual Entry takes fixed height, Hardware at bottom with scrollbar for 8+ plugins
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
✓ HARDWARE AT BOTTOM (as designed)
✓ FIXED HEIGHT for 8 buttons (approx 200px for 8 buttons)
✓ SCROLLBAR on left for 16+ plugins
✓ MANUAL ENTRY expands to fill remaining space
FIXED: Added file encoding detection for CSV imports
"""

import tkinter as tk
import ttkbootstrap as ttk
from tkinter import filedialog, messagebox

try:
    from ui import theme_colors
except Exception:                       # never let theming stop a window from opening
    class theme_colors:                 # noqa: N801
        bg_kw = staticmethod(lambda widget: {})
        input_kw = staticmethod(lambda widget: {})
        startup_apply = staticmethod(lambda window: 0)

import re
import json
import os
import queue
import threading
import time
import types
import chardet
from pathlib import Path

# Smart import / undo / memory modules: optional, the app still starts (and imports append-only) without them
try:
    from engines import memory_guard, chunked_import
except Exception as _e:          # pragma: no cover
    memory_guard = chunked_import = None
    print(f"Chunked import / memory guard unavailable: {_e}")
try:
    from engines import stratigraphy
except Exception:
    stratigraphy = None
try:
    from engines import file_readers
except Exception as _e:          # pragma: no cover
    file_readers = None
    print(f"Extra file formats unavailable: {_e}")
try:
    import import_merge
except Exception as _e:          # pragma: no cover
    import_merge = None
    print(f"Merge engine unavailable: {_e}")
try:
    from ui import import_merge_dialog as _imd
except Exception as _e:          # pragma: no cover
    _imd = None
    print(f"Import dialogs unavailable: {_e}")

CHUNK_ROWS = 5000                       # rows per chunk of a streamed import
KEEP_ALL_BYTES = 50 * 1024 * 1024       # up to this file size the Planner keeps every row (allows decision 'add')
AUTO_ID_RE = r'^(SAMPLE|IMP)_\d+$'      # auto-generated IDs (hub SAMPLE_0001, importer IMP_0001): never used as a match key
KEY_SAMPLE_ROWS = 20000                 # existing rows looked at when suggesting a key
_CANCEL = object()


class _RunningCount:
    """len() = rows kept so far. _normalize_row builds 'IMP_0001' IDs from len(existing_rows), so a chunked
    import must hand it the RUNNING total (not the size of the current chunk) or IDs would repeat per chunk."""
    __slots__ = ('n',)

    def __init__(self, n=0):
        self.n = n

    def __len__(self):
        return self.n


class _ImportSink:
    """Receives normalized rows (chunk by chunk) and, at the end, changes the hub in ONE undo step."""

    def __init__(self, panel, name, file_size=0):
        self.p, self.name, self.file_size = panel, name, file_size
        self.hub = panel.app.data_hub
        self.existing_n = len(self.hub.samples)
        self.rows = []                  # plain append mode (empty hub / merge engine unavailable)
        self.planner = None
        self.keep = 'new'
        self.n_in = 0
        self.separate = None            # None = not asked yet; '' = same kind of table; 'add' / 'replace'

    def _parent(self):
        try:
            return self.p.frame.winfo_toplevel()
        except Exception:
            return None

    def merge_mode(self):
        return bool(self.existing_n and import_merge is not None and _imd is not None)

    def feed(self, rows, hint=None):
        """False = the user cancelled (key question)."""
        if not rows:
            return True
        self.n_in += len(rows)
        if not self.merge_mode():
            self.rows.extend(rows)
            return True
        if self.planner is None and self.separate is None:
            if getattr(_imd, 'tables_differ', None) and _imd.tables_differ(self.hub.samples, rows):
                try:
                    _imd.LAST_SHARED[:] = _imd.shared_table_columns(self.hub.samples, rows)
                except Exception:
                    pass
                ans = _imd.ask_different_table(self._parent(), self.name, self.existing_n, hint or len(rows))
                if ans not in ('add', 'replace', 'merge_rows', 'merge_cols'):
                    return False
                self.separate = ans
            else:
                self.separate = ''
        if self.separate:
            self.rows.extend(rows)          # a different kind of table: no row matching, plain append / replace
            return True
        if self.planner is None:
            key = self._choose_key(rows, hint)
            if key is _CANCEL:
                return False
            self.keep = 'all' if self.file_size <= KEEP_ALL_BYTES else 'new'
            self.planner = import_merge.Planner(self.hub.samples, key_cols=key, auto_id_re=AUTO_ID_RE,
                                                keep_rows=self.keep)
        self.planner.feed(rows)
        return True

    def _choose_key(self, rows, hint):
        ex = self.hub.samples
        step = max(1, len(ex) // KEY_SAMPLE_ROWS)
        try:
            cands = import_merge.suggest_keys(ex[::step], rows[:KEY_SAMPLE_ROWS], auto_id_re=AUTO_ID_RE)
        except Exception as e:
            print(f"Key suggestion skipped: {e}")
            cands = []
        if not any(getattr(c, 'overlap_rows', 0) > 0 for c in cands):
            return None                 # nothing in common: compare whole rows (fingerprints), do not ask
        ans = _imd.ask_key(self._parent(), cands, self.name, len(ex), hint)
        if ans is None:
            return _CANCEL
        return list(ans) or None

    def finish(self):
        """Apply. Returns a Result-like object, or None when the user cancelled (hub untouched)."""
        hub = self.hub
        if self.planner is None and self.separate in ('merge_rows', 'merge_cols'):
            from engines import table_join as TJ
            ex = hub.samples
            if self.separate == 'merge_rows':
                merged, notes = TJ.join_to_incoming(ex, self.rows, self.name)
                self.rows = merged
                self.separate = 'add'
                self._join_notes = notes
            else:
                changes, notes = TJ.summarise_onto_open(ex, self.rows)
                if not changes:
                    return types.SimpleNamespace(added=0, skipped=0, merged=0, overwritten=0, conflicts_taken=0,
                                                 notes=notes, label=f"Merge {self.name}: no locus in common, nothing changed")
                with hub.operation(f"Merge {self.name} into the open rows"):
                    hub._do_cells(changes)
                hub.mark_unsaved()
                for i, _u in changes:
                    hub._notify("update", i)
                return types.SimpleNamespace(added=0, skipped=0, merged=len(changes), overwritten=0, conflicts_taken=0,
                                             notes=notes, label=f"Merge {self.name}: {notes[0]}")
        if self.planner is None:
            n = len(self.rows)
            replaced = bool(n and self.separate == 'replace' and hub.samples)
            if n:
                self.p._add_stratigraphy(self.rows)      # whole table in memory here: locus tables get their sequence columns
                with hub.operation(f"Import {self.name}"):
                    if replaced:
                        hub.clear_all()
                    elif self.separate == 'add':
                        for r in self.rows:              # imported auto ids must not collide with ids already in the table
                            sid = r.get('Sample_ID')
                            if sid in hub.id_to_index and re.match(AUTO_ID_RE, str(sid)):
                                r['Sample_ID'] = hub._next_auto_id()
                    hub.add_samples(self.rows)
            label = f"Import {self.name}: {n} added" if n else "nothing to import"
            if replaced:
                label += " (the previous table was replaced; Edit > Undo brings it back)"
            elif n and self.separate == 'add':
                label += " below the existing rows"
                if getattr(self, '_join_notes', None):
                    label = f"Merged {self.name}: {self._join_notes[0]}; added as new rows (Edit > Undo reverts)"
            return types.SimpleNamespace(added=n, skipped=0, merged=0, overwritten=0, conflicts_taken=0, notes=[],
                                         label=label)
        plan = self.planner.finish()
        decisions = _imd.ask_import_plan(self._parent(), plan, self.name, self.existing_n)
        if decisions is None:
            return None
        decisions = dict(decisions)
        if self.keep != 'all':          # 'add' of identical/matched rows needs their rows: not kept for big files
            for k, bad in (('identical', 'add'), ('matched', 'add')):
                if decisions.get(k) == bad:
                    decisions[k] = 'skip'
        return import_merge.apply_plan(hub, plan, decisions, source=self.name)


class _ImportJob:
    """One streamed file: a worker thread reads chunks into a bounded queue (it never touches Tk); the Tk thread
    polls the queue with after()."""

    def __init__(self, path):
        self.path = path
        self.q = queue.Queue(maxsize=2)
        self.cancel = threading.Event()
        self.prog = (0, 0)
        self.report = {}
        self.thread = None
        self.done = False

    def _put(self, item):
        while not self.cancel.is_set():
            try:
                self.q.put(item, timeout=0.1)
                return
            except queue.Full:
                continue
        try:
            self.q.put_nowait(item)     # make room for the final marker
        except queue.Full:
            pass

    def start(self):
        def work():
            try:
                def progress(done, total):
                    self.prog = (done, total)
                for chunk in chunked_import.read_rows_chunks(self.path, CHUNK_ROWS, progress=progress,
                                                             cancel=self.cancel, report=self.report):
                    if self.cancel.is_set():
                        break
                    self._put(('chunk', chunk))
                self._put(('end', None))
            except BaseException as e:      # reported to the Tk thread
                try:
                    self.q.put(('error', e), timeout=2)
                except Exception:
                    pass
        self.thread = threading.Thread(target=work, name="import-reader", daemon=True)
        self.thread.start()


class _ImportProgress:
    """Progress for a long import: the bottom status line itself fills up (red to green, text on top) and shows a Cancel
    button at its right end, so nothing depends on the window width. Best effort: never breaks an import."""

    def __init__(self, panel, job, name):
        self.panel, self.name = panel, name
        try:
            panel.app.center.set_cancel_action(job.cancel.set)
        except Exception as e:
            print(f"Progress widgets unavailable: {e}")

    def update(self, prog, rows, label=None):
        done, total = prog
        try:
            if total:
                self.panel.app.center.show_progress('import', done, total, label or f"{self.name}: {rows:,} rows read")
            else:
                self.panel.app.center.show_progress('import', 0, 100, label or f"{self.name}: {rows:,} rows read")
        except Exception:
            pass

    def close(self):
        try:
            self.panel.app.center.set_cancel_action(None)
        except Exception:
            pass


class LeftPanel:
    def __init__(self, parent, app):
        self.app = app
        self.frame = ttk.Frame(parent, relief=tk.RAISED, borderwidth=1)

        # Load column mappings from JSON
        self.column_mappings = self._load_column_mappings()

        # Entry variables
        self.sample_id_var = tk.StringVar()
        self.notes_var = tk.StringVar()

        # Hardware buttons container
        self.hw_container = None
        self.hw_buttons = []
        self.visible_button_count = 8  # Show 8 buttons at a time

        # Track panel height for dynamic sizing
        self.frame.bind("<Configure>", self._on_frame_resize)

        self._build_ui()

    def _load_column_mappings(self):
        """Load column mappings from chemical_elements.json"""
        config_file = Path("config/chemical_elements.json")
        if config_file.exists():
            try:
                with open(config_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    elements = data.get("elements", {})

                    # Build mappings dictionary
                    mappings = {}
                    for elem, info in elements.items():
                        standard = info["standard"]
                        for var in info["variations"]:
                            mappings[var.lower()] = standard

                    return mappings
            except Exception as e:
                return {}
        else:
            return {}

    @staticmethod
    def normalize_column_name(name, mappings=None):
        """
        Normalize column names using JSON mappings

        Strategy:
        1. Strip whitespace
        2. Convert to lowercase for lookup
        3. Match against loaded JSON mappings
        4. If no match, preserve original with minimal cleanup
        """
        if not name:
            return name

        # Strip whitespace from ends
        cleaned = str(name).strip()

        # Create lookup key (lowercase, normalized spacing)
        lookup_key = cleaned.lower()
        lookup_key = re.sub(r'\s+', ' ', lookup_key)  # Normalize multiple spaces

        # Try with spaces
        if mappings and lookup_key in mappings:
            return mappings[lookup_key]

        # Try with underscores (replace spaces with underscores)
        lookup_key_underscore = lookup_key.replace(' ', '_')
        if mappings and lookup_key_underscore in mappings:
            return mappings[lookup_key_underscore]

        # Try without any separators
        lookup_key_nosep = re.sub(r'[\s_]+', '', lookup_key)
        if mappings and lookup_key_nosep in mappings:
            return mappings[lookup_key_nosep]

        # If no mapping found, preserve original but clean it up minimally
        # Just replace multiple spaces with single underscore
        result = re.sub(r'\s+', '_', cleaned)

        return result

    def _detect_encoding(self, filepath):
        """Pick the encoding of a text file: UTF-8 (with/without BOM) first, then chardet, then Hebrew cp1255
        when the bytes read as Hebrew, then cp1252/latin-1 (engines/chunked_import.detect_encoding).
        A plain single-byte Hebrew file used to be read as cp1252 mojibake."""
        if chunked_import is not None:
            try:
                return chunked_import.detect_encoding(filepath, hebrew_fallback=True)
            except Exception as e:
                print(f"Encoding detection fell back to the basic method: {e}")
        try:
            with open(filepath, 'rb') as f:
                raw_data = f.read()
        except Exception:
            return 'utf-8'
        for enc in ('utf-8-sig', 'utf-8'):
            try:
                raw_data.decode(enc)
                return enc
            except UnicodeDecodeError:
                pass
        try:
            result = chardet.detect(raw_data[:200000])
            enc, conf = result.get('encoding'), result.get('confidence', 0) or 0
            if enc and conf > 0.7 and enc.lower() not in ('ascii',):
                raw_data.decode(enc)
                return enc
        except Exception:
            pass
        for enc in ('cp1252', 'latin-1'):
            try:
                raw_data.decode(enc)
                return enc
            except UnicodeDecodeError:
                continue
        return 'utf-8'

    def _build_ui(self):
        """Left panel: three stacked bars. Data Import is a plain button; Manual Entry and Hardware Devices each unfold
        into the space below (one at a time). Folding Manual Entry away only hides it, so nothing typed is lost."""
        # ---- 1. Data Import: static
        self.import_btn = ttk.Button(self.frame, text="📂 Data Import", command=self._import_file_dialog)
        self.import_btn.pack(fill=tk.X, padx=2, pady=2, side=tk.TOP)

        # ---- 2. Manual Entry bar + body
        self.manual_bar = ttk.Button(self.frame, command=lambda: self._toggle_section('manual'),
                                     bootstyle="secondary")
        self.entry_frame = ttk.Frame(self.frame)             # body of the Manual Entry section
        try:
            from ui.manual_entry_panel import ManualEntryPanel
            self.manual = ManualEntryPanel(self.entry_frame, self.app)
            self.manual.pack(fill=tk.BOTH, expand=True)
            self.sample_id_var, self.notes_var = self.manual.sample_id_var, self.manual.notes_var
            self.sample_id_entry, self.notes_entry = self.manual.sample_id_entry, self.manual.notes_entry
            self.add_btn = self.manual.add_btn
        except Exception as e:                               # keep the old two-field form if the new panel fails
            print(f"Manual Entry panel unavailable, using the simple form: {e}")
            self.manual = None
            ttk.Label(self.entry_frame, text="Sample ID:", font=("TkDefaultFont", 8)).grid(row=0, column=0, sticky="w")
            self.sample_id_entry = ttk.Entry(self.entry_frame, textvariable=self.sample_id_var, width=15)
            self.sample_id_entry.grid(row=0, column=1, padx=2, sticky="ew")
            self.sample_id_entry.bind("<Return>", lambda e: self.notes_entry.focus())
            ttk.Label(self.entry_frame, text="Notes:", font=("TkDefaultFont", 8)).grid(row=1, column=0, sticky="w")
            self.notes_entry = ttk.Entry(self.entry_frame, textvariable=self.notes_var, width=15)
            self.notes_entry.grid(row=1, column=1, padx=2, sticky="ew")
            self.notes_entry.bind("<Return>", lambda e: self._add_row())
            self.add_btn = ttk.Button(self.entry_frame, text="➕ Add Row", command=self._add_row)
            self.add_btn.grid(row=2, column=0, columnspan=2, pady=3, sticky="ew")
            self.entry_frame.columnconfigure(1, weight=1)

        # ---- 3. Hardware Devices bar + body (the scrolling list of hardware suites)
        self.hw_bar = ttk.Button(self.frame, command=lambda: self._toggle_section('hardware'), bootstyle="secondary")
        self.hw_container = ttk.Frame(self.frame, relief=tk.SUNKEN, borderwidth=1)
        self.hw_canvas = tk.Canvas(self.hw_container, highlightthickness=0, **theme_colors.bg_kw(self.hw_container))
        self.hw_scrollbar = ttk.Scrollbar(self.hw_container, orient="vertical", command=self.hw_canvas.yview)
        self.hw_button_frame = ttk.Frame(self.hw_canvas)
        self.hw_canvas.configure(yscrollcommand=self.hw_scrollbar.set)
        self.canvas_window = self.hw_canvas.create_window((0, 0), window=self.hw_button_frame,
                                                          anchor="nw", width=self.hw_canvas.winfo_width())
        self.hw_scrollbar.pack(side=tk.LEFT, fill=tk.Y)
        self.hw_canvas.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)
        self.hw_button_frame.bind("<Configure>", self._on_frame_configure)
        self.hw_canvas.bind("<Configure>", self._on_canvas_configure)

        def _on_mousewheel(event):
            if hasattr(self, 'hw_canvas') and self.hw_canvas.winfo_exists():
                if event.delta:
                    self.hw_canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
                elif event.num == 4:
                    self.hw_canvas.yview_scroll(-1, "units")
                elif event.num == 5:
                    self.hw_canvas.yview_scroll(1, "units")

        def _on_enter(e):
            self.hw_canvas.bind_all("<MouseWheel>", _on_mousewheel)
            self.hw_canvas.bind_all("<Button-4>", _on_mousewheel)
            self.hw_canvas.bind_all("<Button-5>", _on_mousewheel)

        def _on_leave(e):
            self.hw_canvas.unbind_all("<MouseWheel>")
            self.hw_canvas.unbind_all("<Button-4>")
            self.hw_canvas.unbind_all("<Button-5>")

        self.hw_canvas.bind("<Enter>", _on_enter)
        self.hw_canvas.bind("<Leave>", _on_leave)
        self._placeholder = ttk.Label(self.hw_button_frame, text="No hardware plugins installed",
                                      font=("TkDefaultFont", 7), foreground="gray")
        self._placeholder.pack(fill=tk.X, pady=5, padx=2)

        self.hw_entries = {}          # button text -> suite entry (name, icon, file stem, info, command, panel)
        self.current_suite = None
        self.open_section = 'manual'
        self._layout_sections()

    SECTION_TITLES = {'manual': "📝 Manual Entry", 'hardware': "🔌 Hardware Devices"}

    def _toggle_section(self, name):
        """Open a section (closing the other); clicking the open one folds it back."""
        self.open_section = None if self.open_section == name else name
        self._layout_sections()

    def _layout_sections(self):
        """Manual Entry open: its bar, its body, and the Hardware bar pushed to the bottom.
        Hardware open: both bars at the top and the hardware list below them. Both folded: just the bars."""
        for w in (self.manual_bar, self.entry_frame, self.hw_bar, self.hw_container):
            w.pack_forget()
        mark = lambda n: ("▾ " if self.open_section == n else "▸ ") + self.SECTION_TITLES[n]
        self.manual_bar.configure(text=mark('manual'))
        self.hw_bar.configure(text=mark('hardware'))
        self.manual_bar.pack(fill=tk.X, padx=2, pady=2, side=tk.TOP)
        if self.open_section == 'manual':
            self.hw_bar.pack(fill=tk.X, padx=2, pady=2, side=tk.BOTTOM)
            self.entry_frame.pack(fill=tk.BOTH, expand=True, padx=2, pady=2, side=tk.TOP)
        elif self.open_section == 'hardware':
            self.hw_bar.pack(fill=tk.X, padx=2, pady=2, side=tk.TOP)
            self.hw_container.pack(fill=tk.BOTH, expand=True, padx=2, pady=2, side=tk.TOP)
        else:
            self.hw_bar.pack(fill=tk.X, padx=2, pady=2, side=tk.TOP)

    def _on_frame_configure(self, event):
        """Reset the scroll region to encompass the inner frame"""
        self.hw_canvas.configure(scrollregion=self.hw_canvas.bbox("all"))

    def _on_canvas_configure(self, event):
        """Resize the inner frame to match canvas width"""
        self.hw_canvas.itemconfig(self.canvas_window, width=event.width)

    def _on_frame_resize(self, event):
        """Section heights are laid out by pack now; nothing to adjust."""
        return

    def _import_file_dialog(self):
        """Open file dialog with multi-file selection support."""
        filetypes = self._dialog_filetypes()
        paths = filedialog.askopenfilenames(
            title="Import Data Files (Ctrl+Click to select multiple)",
            filetypes=filetypes
        )
        if not paths:
            return

        total = len(paths)
        done = added = merged = 0
        for i, path in enumerate(paths):
            self.app.center.set_status(
                f"Importing file {i+1} of {total}: {Path(path).name}",
                "processing"
            )
            self.import_csv(path, silent=True)   # one question set and ONE undo step per file
            res = getattr(self, '_last_import_result', None)
            if res is not None:
                done += 1
                added += getattr(res, 'added', 0)
                merged += getattr(res, 'merged', 0)
        # No "apply my choice to the remaining files": every file gets its own questions.
        self.app.center.set_status(
            f"Imported {done} of {total} files: {added} rows added, {merged} merged", "success")

    _SUPPORTED_EXT = ('.csv', '.tsv', '.xlsx', '.xls', '.ods', '.txt', '.mca', '.spec')

    @staticmethod
    def _dialog_filetypes():
        if file_readers is not None:
            try:
                return file_readers.dialog_filetypes()
            except Exception as e:     # pragma: no cover
                print(f"File type list fallback: {e}")
        return [
            ("All supported files", "*.csv *.tsv *.xlsx *.xls *.ods *.txt *.mca *.spec"),
            ("CSV files", "*.csv *.tsv"), ("Excel files", "*.xlsx *.xls"),
            ("LibreOffice Calc", "*.ods"), ("Amptek spectra", "*.txt *.mca *.spec"), ("All files", "*.*")]

    def _can_import(self, path):
        if path.lower().endswith(self._SUPPORTED_EXT + ('.xlsm',)):
            return True
        return file_readers is not None and file_readers.supports(path)

    def _unsupported_message(self, path):
        if file_readers is not None:
            try:
                file_readers.read_table(path)
            except file_readers.ReadError as e:
                return str(e)
            except Exception:
                pass
        return f"Unsupported file format: {path}"

    _AMPTEK_MARK = b'<<DATA>>'

    def _use_registry(self, path):
        """True when the file should go through engines/file_readers instead of the classic CSV / Excel / Amptek
        parsers: the classic parsers keep every file they have always handled, the registry takes the rest
        (and any file whose content does not match its extension, e.g. an .xlsx that is really a zip)."""
        if file_readers is None:
            return False
        low = path.lower()
        try:
            kind = file_readers.detect(path)
        except Exception:
            kind = None
        if low.endswith(('.csv', '.tsv')):
            return kind not in (None, 'text')
        if low.endswith(('.xlsx', '.xlsm', '.xls', '.ods')):
            return kind != 'excel'
        if low.endswith(('.txt', '.mca', '.spec')):
            try:
                with open(path, 'rb') as f:
                    if self._AMPTEK_MARK in f.read(1 << 16):
                        return False
            except OSError:
                return False
            return low.endswith('.txt')
        return True

    def _read_table_with_progress(self, path):
        """Big PDFs (locus cards run to 1,000+ pages) are read in a worker thread so the window stays alive, with a
        progress bar, the page being read and a Cancel button. Everything else is read directly."""
        big_pdf = path.lower().endswith('.pdf') and os.path.getsize(path) > 5 * 1024 * 1024
        if not big_pdf:
            return file_readers.read_table(path)
        name = Path(path).name
        state = {'res': None, 'err': None, 'done': 0, 'total': 0}
        job = types.SimpleNamespace(cancel=threading.Event())

        def work():
            try:
                file_readers.set_progress(lambda d, t: state.update(done=d, total=t), cancel=job.cancel.is_set,
                                          images=True)
                state['res'] = file_readers.read_table(path)
            except BaseException as e:      # handed to the Tk thread below
                state['err'] = e
            finally:
                file_readers.set_progress(None)
        root, center = self.app.root, self.app.center
        ui = _ImportProgress(self, job, name)
        center.set_status(f"Opening {name} (large PDF: opening can take a minute)...", "processing")
        th = threading.Thread(target=work, daemon=True)
        th.start()
        try:
            last = None
            while th.is_alive():
                if state['total'] and state['done'] != last:
                    last = state['done']
                    ui.update((state['done'], state['total']), 0,
                              f"Reading {name}: page {state['done']} of {state['total']}")
                try:
                    root.update()
                except Exception:
                    pass
                time.sleep(0.05)
            th.join()
        finally:
            ui.close()
        if state['err'] is not None:
            raise state['err']
        return state['res']

    def _offer_package_install(self, exc, path, silent):
        """A reader needs a Python package that is not installed: offer to install it now and, when pip
        succeeds, read the file again. Returns True when the install was started (the import continues
        from its callback), False when the user declined or the installer is unavailable."""
        pip_name = getattr(exc, 'pip_name', '')
        if not pip_name:
            return False
        try:
            from features import dependency_installer
        except Exception:
            return False
        name = Path(path).name
        if not messagebox.askyesno(
                "Install a missing package?",
                f"{name} needs the Python package '{pip_name}', which is not installed.\n\n"
                f"Install it now? (pip install {pip_name}; needs an internet connection) "
                f"The import then continues by itself.", parent=self.frame.winfo_toplevel()):
            return False

        def done(ok, tail):
            import importlib
            importlib.invalidate_caches()
            if ok:
                self.app.center.set_status(f"Installed {pip_name}: reading {name} now", "success")
                self.import_csv(path, silent=silent)
            else:
                messagebox.showerror("Could not install " + pip_name,
                                     f"{tail}\n\nInstall it yourself with:  pip install {pip_name}",
                                     parent=self.frame.winfo_toplevel())

        dependency_installer.install_packages(self.frame.winfo_toplevel(), [pip_name], done)
        return True

    def _add_stratigraphy(self, rows):
        """Locus tables (locus + above/below/cut columns) get the stratigraphic sequence columns while importing."""
        if stratigraphy is None or not rows:
            return
        try:
            cols = set()
            for r in rows[:2000]:          # empty cells are left out of a row, so one row may lack the column
                cols.update(r.keys())
            if not stratigraphy.applies(cols):
                return
            summary = stratigraphy.annotate_rows(rows)
            self._reader_notes = list(getattr(self, '_reader_notes', None) or []) + [stratigraphy.status_text(summary)]
        except Exception as e:
            print(f"Stratigraphic sequence skipped: {e}")

    def _parse_with_readers(self, path):
        """Read any other supported file through engines/file_readers, then clean the rows like every import."""
        res = self._read_table_with_progress(path)
        self._reader_notes = list(res.notes)
        if not res.rows:
            return []
        rows = []
        self._run_csv_rows(list(res.rows[0].keys()), res.rows, rows)
        return rows

    def import_csv(self, path=None, silent=False):
        """
        Unified import dispatcher (smart import: memory check, chunked read, key/merge questions, ONE undo step).
        If silent=True, suppress warning messageboxes (errors still shown).
        """
        if path is None:
            path = filedialog.askopenfilename(
                title="Import Data File",
                filetypes=self._dialog_filetypes()
            )
            if not path:
                return
            silent = False   # when user picks a single file, show dialogs

        if getattr(self, '_import_busy', False):
            self.app.center.set_status("An import is already running - wait for it or press Cancel", "warning")
            return
        self._import_silent = bool(silent)
        self._last_import_result = None
        if not self._can_import(str(path)):
            self.app.center.show_error('import', f"Unsupported file format: {path}")
            messagebox.showerror("Error", self._unsupported_message(str(path)))
            return
        self._import_busy = True
        try:
            self._smart_import(str(path), silent)
        except Exception as e:
            if file_readers is not None and isinstance(e, file_readers.ReadCancelled):
                self.app.center.set_status(f"Import cancelled: {Path(str(path)).name} (nothing changed)", "warning")
                return
            self.app.center.show_error('import', str(e))
            if file_readers is not None and isinstance(e, file_readers.NeedsPackage):
                if self._offer_package_install(e, str(path), silent):
                    return
            if file_readers is not None and isinstance(e, file_readers.ReadError):
                messagebox.showerror("Cannot import this file", f"{Path(str(path)).name}\n\n{e}")
            else:
                messagebox.showerror("Error", f"Failed to import {path}: {e}")
        finally:
            self._import_busy = False
            self._import_profile = None

    # ------------------------------------------------------------------
    # Smart import internals
    # ------------------------------------------------------------------
    def _ask_memory(self, verdict, name):
        """'continue' | 'chunked' | 'cancel'"""
        if _imd is not None:
            try:
                return _imd.ask_memory_warning(self.frame.winfo_toplevel(), verdict, name)
            except Exception as e:
                print(f"Memory dialog failed: {e}")
        ok = messagebox.askyesno("Large file", f"{verdict.message}\n\nContinue anyway?")
        return 'continue' if ok else 'cancel'

    def _smart_import(self, path, silent):
        center, hub = self.app.center, self.app.data_hub
        name, low = Path(path).name, path.lower()
        streamable = chunked_import is not None and low.endswith(('.csv', '.tsv', '.xlsx', '.xlsm'))
        registry = self._use_registry(path)
        self._reader_notes = []
        use_chunks = chunked_import is not None and low.endswith(('.csv', '.tsv')) and not registry

        verdict = None
        # a PDF is read page by page (text only), so the table-size estimate of the memory guard does not apply
        if memory_guard is not None and not low.endswith('.pdf'):
            try:
                verdict = memory_guard.check_import(path, hub_mb=memory_guard.hub_memory_mb(hub))
            except Exception as e:
                print(f"Memory check skipped: {e}")
        if verdict is not None and verdict.level in ('warn', 'danger'):
            choice = self._ask_memory(verdict, name)
            if choice == 'cancel':
                center.set_status(f"Import cancelled: {name} (nothing changed)", "warning")
                return
            if choice == 'chunked':
                if streamable:
                    use_chunks = True
                else:
                    center.set_status(f"{name} cannot be read in parts (save it as CSV or .xlsx); reading it whole",
                                      "warning")

        sink = _ImportSink(self, name, os.path.getsize(path))
        if use_chunks:
            completed = self._run_chunked(path, name, sink)
        else:
            if registry:
                rows = self._parse_with_readers(path)
            elif low.endswith(('.xlsx', '.xlsm', '.xls', '.ods')):
                rows = self._parse_excel_ods(path)
            elif low.endswith(('.txt', '.mca', '.spec')):
                rows = self._parse_amptek_spectrum(path)
            else:
                rows = self._parse_csv(path)
            completed = sink.feed(rows, len(rows) if rows else None)

        if not completed:
            center.set_status(f"Import cancelled: {name} (nothing changed)", "warning")
            return
        if sink.n_in == 0:
            center.show_warning('import', "No data found in file")
            if not silent:
                messagebox.showwarning("Warning", f"No data found in {path}")
            return
        res = sink.finish()
        if res is None:
            center.set_status(f"Import cancelled: {name} (nothing changed)", "warning")
            return
        self._last_import_result = res
        msg = res.label
        extra = list(getattr(res, 'notes', None) or []) + list(self._reader_notes)
        if extra:
            msg += " - " + "; ".join(extra)
        center.set_status(msg, "success")

    def _run_chunked(self, path, name, sink):
        """Stream `path` in chunks through the normal row cleaning into `sink`. The reading runs in a worker
        thread; this (Tk) thread polls with after(), so the window stays responsive. Returns False if cancelled."""
        root = self.app.root
        job = _ImportJob(path)
        st = {'first': True, 'buffer_all': False, 'buf': [], 'ok': True, 'err': None,
              'count': _RunningCount(sink.existing_n), 'rows_seen': 0, 'hinted': False,
              'compactor': chunked_import.RowCompactor()}
        ui = _ImportProgress(self, job, name)
        var = tk.BooleanVar(master=root, value=False)

        def finish(ok, err=None):
            if job.done:
                return
            job.done = True
            st['ok'], st['err'] = ok, err
            if not ok:
                job.cancel.set()
            var.set(True)

        def poll():
            if job.done:
                return
            try:
                if job.cancel.is_set():
                    finish(False)
                    return
                try:
                    kind, payload = job.q.get_nowait()
                except queue.Empty:
                    root.after(30, poll)
                    return
                if kind == 'error':
                    finish(False, payload)
                elif kind == 'chunk':
                    if not self._consume_chunk(payload, job, sink, st):
                        finish(False)
                        return
                    ui.update(job.prog, st['rows_seen'])
                    root.after(1, poll)          # yield to the UI between chunks
                else:
                    if st['buffer_all'] and not self._feed_buffered(sink, st):
                        finish(False)
                    else:
                        finish(True)
            except BaseException as e:
                finish(False, e)

        job.start()
        root.after(0, poll)
        try:
            while not job.done:
                root.wait_variable(var)
        except tk.TclError:                       # window closed while importing
            job.cancel.set()
            job.done = True
            st['ok'] = False
        finally:
            ui.close()
            self._import_profile = None
        if st['err'] is not None:
            raise st['err']
        return st['ok']

    def _consume_chunk(self, raw_chunk, job, sink, st):
        """Normalize one raw chunk exactly like the whole-file path, compact it, hand it to the sink."""
        if st['first']:
            st['first'] = False
            self._import_profile = None
            self._begin_profile(job.report.get('fieldnames') or [])
            # label harmonising / context linking work on the whole table: such (small, curated) files are
            # buffered and processed once at the end
            st['buffer_all'] = bool(getattr(self, '_import_profile', None))
            enc = job.report.get('encoding')
            if enc:
                print(f"Reading {Path(job.path).name} as {enc}")
        cnt, norm = st['count'], self._normalize_row
        n_raw = len(raw_chunk)
        rows = []
        for raw in raw_chunk:
            clean = norm(raw, cnt)
            if clean:
                rows.append(clean)
                cnt.n += 1
        st['rows_seen'] += n_raw
        rows = st['compactor'].compact_rows(rows)
        if st['buffer_all']:
            st['buf'].extend(rows)
            return True
        hint = None
        done, total = job.prog
        if not st['hinted'] and done and total:
            hint = int(n_raw * total / float(done))
            if hint <= n_raw:
                hint = None             # whole file already buffered: no usable estimate
        st['hinted'] = True
        return sink.feed(rows, hint)

    def _feed_buffered(self, sink, st):
        buf, st['buf'] = st['buf'], []
        self._end_profile(buf)
        for i in range(0, len(buf), CHUNK_ROWS):
            if not sink.feed(buf[i:i + CHUNK_ROWS], len(buf) if i == 0 else None):
                return False
        return True


    def _parse_excel_ods(self, path):
        """Parse Excel or LibreOffice ODS file, return list of row dictionaries."""
        try:
            import pandas as pd
        except ImportError:
            self.app.center.show_error('import', "pandas not installed")
            messagebox.showerror(
                "Error",
                "Excel/ODS import requires pandas. Install with:\n"
                "pip install pandas openpyxl odfpy"
            )
            return []

        rows = []
        ext = path.lower()
        engine = 'odf' if ext.endswith('.ods') else None

        # Read without a header first: some sheets start with a row of group labels
        # ("excavation information", "measurements", ...) above the real column names.
        try:
            import import_profiles
        except Exception as e:
            import_profiles = None
            print(f"⚠️ import_profiles unavailable: {e}")
        raw_df = pd.read_excel(path, engine=engine, header=None, dtype=object)
        header_row = 0
        if import_profiles is not None and len(raw_df):
            header_row = import_profiles.pick_header_row(raw_df.head(4).values.tolist())
        if header_row:
            print(f"ℹ️ {Path(path).name}: row {header_row} is a group-label row - using row {header_row + 1} as column names")
            self.app.center.show_progress('import', 0, 1, f"Using row {header_row + 1} as column names")
        df = pd.read_excel(path, engine=engine, header=header_row)
        # drop columns that have neither a name nor any data
        df = df.loc[:, [not (str(c).startswith('Unnamed:') and df[c].isna().all()) for c in df.columns]]

        total_rows = len(df)
        self.app.center.show_progress('import', 0, total_rows, f"Found {total_rows} rows")

        data_rows = []
        for _, row in df.iterrows():
            row_dict = {}
            for col in df.columns:
                val = row[col]
                row_dict[str(col)] = '' if pd.isna(val) else str(val).strip()
            data_rows.append(row_dict)

        self._import_lookup = None
        if import_profiles is not None:
            try:
                self._import_lookup = import_profiles.read_context_lookup(path, engine)
            except Exception as e:
                print(f"⚠️ Context lookup sheet not read: {e}")
        self._begin_profile(df.columns)
        try:
            for i, raw_row in enumerate(data_rows):
                if i % 10 == 0 or i == total_rows - 1:
                    self.app.center.show_progress('import', i+1, total_rows,
                                                f"Processing row {i+1}")

                clean_row = self._normalize_row(raw_row, rows)
                if clean_row:
                    rows.append(clean_row)
            self._end_profile(rows)
        finally:
            self._import_profile = None

        return rows

    # ------------------------------------------------------------------
    # Import profiles (e.g. zooarchaeology): see import_profiles.py
    # ------------------------------------------------------------------
    def _begin_profile(self, columns):
        self._import_profile = None
        try:
            import import_profiles
            prof = import_profiles.detect_profile([str(c) for c in columns])
            self._import_profile = prof
            if prof:
                print(f"ℹ️ Recognised a {prof} dataset - archaeology columns are mapped, not read as chemistry")
        except Exception as e:
            print(f"⚠️ Import profile detection skipped: {e}")

    def _end_profile(self, rows):
        prof = getattr(self, '_import_profile', None)
        if not prof:
            return
        try:
            import import_profiles
            rep = import_profiles.harmonise_labels(rows, import_profiles.label_columns(prof))
            for col, n in rep.items():
                print(f"ℹ️ {col}: {n} spelling variant(s) differing only in case/spacing were merged")
            groups = import_profiles.suggest_label_merges(rows, import_profiles.label_columns(prof))
            if groups:
                decisions = self._ask_label_merges(groups)
                if decisions:
                    n = import_profiles.apply_label_merges(rows, decisions)
                    print(f"ℹ️ {n} cell(s) changed by the spelling merges you approved")
        except Exception as e:
            print(f"⚠️ Label harmonising skipped: {e}")
        try:
            import import_profiles
            lookup = getattr(self, '_import_lookup', None)
            if lookup:
                st = import_profiles.link_context(rows, lookup)
                print(f"ℹ️ Linked specimens to the locus/basket sheet found in the workbook "
                      f"({len(lookup)} lookup rows) - new columns: Area_Letter, Area_Lookup, Area_Final, Context_Link")
            for line in import_profiles.qa_report(rows):
                print(f"ℹ️ {line}")
        except Exception as e:
            print(f"⚠️ Context link / database check skipped: {e}")
        self._import_lookup = None

    def _ask_label_merges(self, groups):
        """Modal dialog: tick the suggested merges to apply and choose the spelling to keep.
        Returns [(column, [old spellings], final spelling)] - empty if cancelled."""
        try:
            parent = self.frame.winfo_toplevel()
            dlg = tk.Toplevel(parent)
            dlg.configure(**theme_colors.bg_kw(dlg))
        except Exception as e:
            print(f"⚠️ Spelling-merge dialog unavailable: {e}")
            return []
        dlg.withdraw()                      # build hidden, size to the content, then show
        dlg.title("Possible spelling variants")
        dlg.transient(parent)
        # everything lives in one themed frame so the window matches the app (no grey/dark patches)
        body = ttk.Frame(dlg, padding=10)
        body.pack(fill="x", anchor="n")
        ttk.Label(body, text=("These labels look like the same thing spelled differently. Tick the merges "
                              "you want and pick the spelling to keep (you can also type your own). "
                              "Nothing is changed unless you tick it; your original file is never modified."),
                  wraplength=700, justify="left").pack(anchor="w", pady=(0, 8))

        # the window is only as big as its content; a scrollbar appears only for long lists
        need_scroll = len(groups) > 10
        outer = ttk.Frame(body)
        outer.pack(fill="x")
        if need_scroll:
            try:
                bg = ttk.Style().lookup("TFrame", "background") or None
            except Exception:
                bg = None
            canvas = tk.Canvas(outer, highlightthickness=0, height=10, **({"bg": bg} if bg else {}))
            sb = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
            inner = ttk.Frame(canvas)
            inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all"),
                                                                 width=inner.winfo_reqwidth()))
            canvas.create_window((0, 0), window=inner, anchor="nw")
            canvas.configure(yscrollcommand=sb.set)
            canvas.pack(side="left", fill="x", expand=True)
            sb.pack(side="right", fill="y")
            _wheel = lambda e: canvas.yview_scroll(-1 if (getattr(e, "num", 0) == 4 or getattr(e, "delta", 0) > 0) else 1, "units")
            for _seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
                canvas.bind(_seq, _wheel)
                inner.bind(_seq, _wheel)
        else:
            inner = ttk.Frame(outer)
            inner.pack(fill="x")

        for c, h in enumerate(("Merge", "Column", "Spellings found (count)", "Keep as", "Why")):
            ttk.Label(inner, text=h, font=("Segoe UI", 9, "bold")).grid(row=0, column=c, sticky="w", padx=6, pady=2)
        rows_ui = []
        for i, g in enumerate(groups, start=1):
            use = tk.BooleanVar(value=False)
            keep = tk.StringVar(value=g["suggested"])
            found = "  |  ".join(f"{v!r} ({n})" for v, n in g["variants"])
            choices = [v for v, _ in g["variants"]]
            if g["suggested"] not in choices:
                choices.append(g["suggested"])
            ttk.Checkbutton(inner, variable=use).grid(row=i, column=0, padx=6, pady=2)
            ttk.Label(inner, text=g["column"]).grid(row=i, column=1, sticky="w", padx=6)
            ttk.Label(inner, text=found, wraplength=260, justify="left").grid(row=i, column=2, sticky="w", padx=6)
            ttk.Combobox(inner, textvariable=keep, values=choices, width=28).grid(row=i, column=3, padx=6)
            ttk.Label(inner, text=g["reason"], wraplength=200, justify="left").grid(row=i, column=4, sticky="w", padx=6)
            rows_ui.append((g, use, keep))

        result = {"d": []}

        def _collect(all_rows):
            out = []
            for g, use, keep in rows_ui:
                if all_rows or use.get():
                    final = keep.get().strip()
                    if final:
                        olds = [v for v, _ in g["variants"] if v != final]
                        if olds:
                            out.append((g["column"], olds, final))
            result["d"] = out
            dlg.destroy()

        bar = ttk.Frame(body)
        bar.pack(fill="x", pady=(10, 0))
        ttk.Button(bar, text="Merge ticked", command=lambda: _collect(False)).pack(side="right", padx=4)
        ttk.Button(bar, text="Merge all suggestions", command=lambda: _collect(True)).pack(side="right", padx=4)
        ttk.Button(bar, text="Keep all as they are", command=dlg.destroy).pack(side="right", padx=4)
        try:   # exact size of the content (never stretched); at most 10 rows visible, then a scrollbar
            dlg.update_idletasks()
            if need_scroll:
                row_h = max(1, inner.winfo_reqheight() // (len(groups) + 1))
                canvas.configure(height=min(inner.winfo_reqheight(), row_h * 11),   # header + 10 rows
                                 width=inner.winfo_reqwidth())
                dlg.update_idletasks()
            w = max(dlg.winfo_reqwidth(), 640)
            h = dlg.winfo_reqheight()
            x = parent.winfo_rootx() + max(0, (parent.winfo_width() - w) // 2)
            y = parent.winfo_rooty() + max(0, (parent.winfo_height() - h) // 3)
            dlg.geometry(f"{w}x{h}+{x}+{y}")
            dlg.resizable(False, False)
        except Exception as e:
            print(f"⚠️ Could not size the merge dialog: {e}")
        try:
            dlg.deiconify()
        except Exception:
            pass
        try:
            dlg.grab_set()
        except Exception:
            pass
        parent.wait_window(dlg)
        return result["d"]

    def _parse_pptx(self, path):
        """Parse PowerPoint file and extract tables as data rows"""
        # Check if python-pptx is installed
        try:
            from pptx import Presentation
            from pptx.enum.shapes import MSO_SHAPE_TYPE
        except ImportError:
            self.app.center.show_error('import', "python-pptx not installed")
            # Show installation dialog
            self._show_pptx_install_dialog()
            return []

        rows = []
        try:
            prs = Presentation(path)
            total_tables = 0
            total_rows = 0

            # First pass: count tables for progress reporting
            for slide in prs.slides:
                for shape in slide.shapes:
                    if shape.has_table:
                        total_tables += 1
                        total_rows += len(shape.table.rows) - 1  # -1 for header

            if total_tables == 0:
                self.app.center.show_warning('import', "No tables found in PowerPoint")
                messagebox.showwarning("No Tables", f"No tables found in {Path(path).name}")
                return []

            self.app.center.show_progress('import', 0, total_rows,
                                        f"Found {total_tables} tables in {Path(path).name}")

            processed_rows = 0
            table_counter = 0

            # Second pass: extract data
            for slide_idx, slide in enumerate(prs.slides):
                for shape_idx, shape in enumerate(slide.shapes):
                    if shape.has_table:
                        table_counter += 1
                        table_data = []
                        headers = None

                        # Extract table
                        for row_idx, row in enumerate(shape.table.rows):
                            row_data = []
                            for cell in row.cells:
                                # Clean cell text
                                text = cell.text.strip()
                                # Remove common PowerPoint formatting artifacts
                                text = text.replace('\r', ' ').replace('\n', ' ')
                                text = ' '.join(text.split())  # Normalize whitespace
                                row_data.append(text)

                            if row_idx == 0:
                                # Use first row as headers - clean them up
                                headers = []
                                for j, h in enumerate(row_data):
                                    if not h.strip():
                                        h = f"Column_{j+1}"
                                    # Clean header for use as column name
                                    clean_h = self.normalize_column_name(h, self.column_mappings)
                                    if not clean_h or clean_h == h.lower().replace(' ', '_'):
                                        # If normalize didn't change it, do basic cleaning
                                        clean_h = re.sub(r'[^\w\s]', '', h)
                                        clean_h = clean_h.replace(' ', '_').lower()
                                        if not clean_h:
                                            clean_h = f"col_{j+1}"
                                    headers.append(clean_h)
                            else:
                                # Create sample row
                                sample_id = f"PPTX_S{slide_idx+1}_T{table_counter}_R{row_idx}"

                                # Build notes with context
                                notes = [
                                    f"From: {Path(path).name}",
                                    f"Slide: {slide_idx+1}",
                                    f"Table: {table_counter}",
                                    f"Row: {row_idx}"
                                ]

                                sample = {
                                    'Sample_ID': sample_id,
                                    'Notes': ' | '.join(notes)
                                }

                                # Add table data
                                for j, value in enumerate(row_data):
                                    if j < len(headers):
                                        col_name = headers[j]

                                        # Try to convert to number
                                        try:
                                            # Remove commas and try float conversion
                                            clean_val = value.replace(',', '').strip()
                                            if clean_val and clean_val.replace('.', '').replace('-', '').replace('e', '').replace('E', '').isdigit():
                                                value = float(clean_val)
                                                # If it's an integer, store as int
                                                if value.is_integer():
                                                    value = int(value)
                                        except:
                                            pass

                                        sample[col_name] = value

                                rows.append(sample)
                                processed_rows += 1

                                # Update progress every 10 rows
                                if processed_rows % 10 == 0:
                                    self.app.center.show_progress('import', processed_rows, total_rows,
                                                                f"Table {table_counter}/{total_tables}")

            self.app.center.show_progress('import', processed_rows, total_rows, "Processing complete")

            # Show summary
            if rows:
                summary = (
                    f"✅ Imported {len(rows)} rows from {total_tables} tables\n"
                    f"📊 Columns found: {len(set().union(*[set(r.keys()) for r in rows])) - 2}"  # -2 for Sample_ID, Notes
                )
                self.app.center.set_status(summary, "success")

            return rows

        except Exception as e:
            self.app.center.show_error('import', f"PPTX parsing failed: {str(e)[:50]}")
            messagebox.showerror("PPTX Error", f"Failed to parse {path}:\n{e}")
            return []

    def _parse_amptek_spectrum(self, path):
        """
        Parse an Amptek spectrum file (.txt, .mca, .spec) and return a list
        with one dictionary representing the spectrum.
        Handles various encodings gracefully.
        """
        # Try multiple encodings in order of likelihood
        encodings = ['utf-8', 'latin-1', 'cp1252']
        lines = None
        for enc in encodings:
            try:
                with open(path, 'r', encoding=enc) as f:
                    lines = f.readlines()
                break
            except UnicodeDecodeError:
                continue

        if lines is None:
            with open(path, 'rb') as f:
                raw = f.read()
                lines = raw.decode('utf-8', errors='ignore').splitlines()

        data_start = None
        data_end = None
        calibration = None
        metadata = {}
        data_counts = []

        for i, line in enumerate(lines):
            line = line.strip()
            if line == '<<DATA>>':
                data_start = i + 1
            elif line == '<<END>>':
                data_end = i
            elif line == '<<CALIBRATION>>':
                if i + 2 < len(lines):
                    parts1 = lines[i+1].strip().split()
                    parts2 = lines[i+2].strip().split()
                    if len(parts1) == 2 and len(parts2) == 2:
                        calibration = {
                            'ch1': float(parts1[0]), 'e1': float(parts1[1]),
                            'ch2': float(parts2[0]), 'e2': float(parts2[1])
                        }
            elif line.startswith('LIVE_TIME'):
                metadata['Live_Time'] = line.split('-')[-1].strip()
            elif line.startswith('REAL_TIME'):
                metadata['Real_Time'] = line.split('-')[-1].strip()
            elif line.startswith('START_TIME'):
                metadata['Start_Time'] = line.split('-')[-1].strip()
            elif line.startswith('SERIAL_NUMBER'):
                metadata['Serial_Number'] = line.split('-')[-1].strip()

        if data_start is None or data_end is None:
            raise ValueError("Could not find <<DATA>> section in spectrum file")

        for line in lines[data_start:data_end]:
            line = line.strip()
            if line:
                try:
                    data_counts.append(int(line))
                except ValueError:
                    continue

        sample = {
            'Sample_ID': Path(path).stem,
            'Notes': f"Amptek spectrum, {len(data_counts)} channels",
            'Channel_Count': len(data_counts),
            'Spectrum_Data': ','.join(str(c) for c in data_counts),
        }

        if calibration:
            sample['Calib_Ch1'] = calibration['ch1']
            sample['Calib_e1']  = calibration['e1']
            sample['Calib_Ch2'] = calibration['ch2']
            sample['Calib_e2']  = calibration['e2']
            slope = (calibration['e2'] - calibration['e1']) / (calibration['ch2'] - calibration['ch1'])
            intercept = calibration['e1'] - slope * calibration['ch1']
            sample['keV_per_channel'] = slope
            sample['keV_offset'] = intercept

        sample.update(metadata)

        return [sample]

    def _normalize_row(self, raw_row, existing_rows):
        """
        Apply column name normalization, type conversion, and ensure Sample_ID.
        raw_row: dict from parser
        existing_rows: list of already processed rows (used for generating IMP_ IDs)
        Returns a cleaned dictionary or None if row is empty.
        Unmapped columns are kept under their original key so they appear as
        their own columns in the table (e.g. Museum_Code, Date, Latitude, …).
        """
        clean_row = {}
        seen_standards = set()
        sample_id_found = False
        protected = set()

        profile = getattr(self, '_import_profile', None)
        if profile:
            # Archaeology etc.: map columns to the names the suites read; osteometric codes such as
            # MS / GL / Bd must not be mistaken for chemistry, so no chemistry/unit handling here.
            try:
                import import_profiles
                raw_row, protected = import_profiles.apply_profile(raw_row, profile)
            except Exception as e:
                print(f"⚠️ Import profile skipped: {e}")
                protected = set()
        else:
            # Units written in the header ("Cu (ppb)", "SiO2 wt%") are converted exactly to the
            # standard column (Cu_ppm, SiO2_wt); duplicates of one analyte are merged.
            try:
                from unit_standardizer import standardize_row
                raw_row = {k: (repr(v) if isinstance(v, float) else v)
                           for k, v in standardize_row(raw_row).items()}
            except Exception as e:
                print(f"⚠️ Unit standardizing skipped: {e}")

        for k, v in raw_row.items():
            if not k or not k.strip():
                continue
            raw_key = k.strip()
            clean_val = v.strip() if v else ''
            if not clean_val:
                continue

            normalized_key = raw_key if raw_key in protected else self.normalize_column_name(raw_key, self.column_mappings)

            if normalized_key == 'Sample_ID':
                if normalized_key not in seen_standards:
                    clean_row[normalized_key] = clean_val
                    seen_standards.add(normalized_key)
                    sample_id_found = True
            elif normalized_key in self.column_mappings.values():
                if normalized_key not in seen_standards:
                    try:
                        # test a comma-free COPY: the text itself must keep its commas
                        num_val = float(clean_val.replace(',', ''))
                        clean_row[normalized_key] = num_val
                    except ValueError:
                        clean_row[normalized_key] = clean_val
                    seen_standards.add(normalized_key)
            else:
                if raw_key not in seen_standards:
                    try:
                        # test a comma-free COPY: the text itself must keep its commas
                        num_val = float(clean_val.replace(',', ''))
                        clean_row[raw_key] = num_val
                    except ValueError:
                        clean_row[raw_key] = clean_val
                    seen_standards.add(raw_key)

        if not sample_id_found:
            clean_row['Sample_ID'] = f"IMP_{len(existing_rows)+1:04d}"

        return clean_row if clean_row else None

    def _parse_csv(self, path):
        """Parse a CSV file with automatic encoding detection"""
        import csv
        import io

        # 🔐 Detect file encoding
        encoding = self._detect_encoding(path)

        rows = []
        try:
            with open(path, 'r', encoding=encoding) as f:
                # Skip comment lines (lines starting with #)
                non_comment_lines = []
                for line in f:
                    if not line.strip().startswith('#'):
                        non_comment_lines.append(line)

                # Create a StringIO object from filtered lines
                filtered_file = io.StringIO(''.join(non_comment_lines))

                # Try different delimiters
                sample = filtered_file.read(2048)
                filtered_file.seek(0)

                # Detect delimiter — validate sniffer result against known candidates
                delimiter = ','  # safe default
                try:
                    dialect = csv.Sniffer().sniff(sample, delimiters=',;\t|')
                    candidate = dialect.delimiter
                    # Only accept the sniffer's result if it's a plausible delimiter
                    if candidate in (',', ';', '\t', '|'):
                        delimiter = candidate
                except csv.Error:
                    pass  # keep default comma

                # Reopen with detected delimiter
                filtered_file.seek(0)
                text_all = filtered_file.read()
                try:   # a leading row of group labels above the real column names is skipped
                    import import_profiles
                    trimmed = import_profiles.skip_group_row_csv(text_all, delimiter)
                    if trimmed != text_all:
                        print(f"ℹ️ {Path(path).name}: first row is a group-label row - skipped")
                        text_all = trimmed
                except Exception as e:
                    print(f"⚠️ Header-row check skipped: {e}")
                reader = csv.DictReader(io.StringIO(text_all), delimiter=delimiter)

                if not reader.fieldnames:
                    return rows

                data_rows = list(reader)
                total_rows = len(data_rows)
                self.app.center.show_progress('import', 0, total_rows, f"Found {total_rows} rows")

                self._begin_profile(reader.fieldnames)
                try:
                    for i, raw_row in enumerate(data_rows):
                        if i % 10 == 0 or i == total_rows - 1:
                            self.app.center.show_progress('import', i+1, total_rows,
                                                        f"Processing row {i+1}")

                        clean_row = self._normalize_row(raw_row, rows)
                        if clean_row:
                            rows.append(clean_row)
                    self._end_profile(rows)
                finally:
                    self._import_profile = None

        except UnicodeDecodeError:
            # Fallback to binary mode with error handling
            with open(path, 'rb') as f:
                raw_data = f.read()
                # Try to decode with error replacement
                text = raw_data.decode('utf-8', errors='replace')
                filtered_file = io.StringIO(text)
                reader = csv.DictReader(filtered_file)
                data_rows = list(reader)
                self._run_csv_rows(reader.fieldnames, data_rows, rows)
        except csv.Error as e:
            # Try with default settings if sniffing fails
            with open(path, 'r', encoding=encoding) as f:
                non_comment_lines = [line for line in f if not line.strip().startswith('#')]
                filtered_file = io.StringIO(''.join(non_comment_lines))
                reader = csv.DictReader(filtered_file)
                data_rows = list(reader)
                self._run_csv_rows(reader.fieldnames, data_rows, rows)

        return rows

    def _run_csv_rows(self, fieldnames, data_rows, rows):
        """Normalise CSV rows WITH dataset-profile handling (used by the fallback read paths,
        so a fallback never silently drops the zooarchaeology column mapping)."""
        self._begin_profile(fieldnames or [])
        try:
            for raw_row in data_rows:
                clean_row = self._normalize_row(raw_row, rows)
                if clean_row:
                    rows.append(clean_row)
            self._end_profile(rows)
        finally:
            self._import_profile = None

    def _add_row(self):
        """Add manual row - preserves column order"""
        sample_id = self.sample_id_var.get().strip()
        notes = self.notes_var.get().strip()

        if not sample_id:
            messagebox.showerror("Error", "Sample ID is required")
            self.sample_id_entry.focus()
            return

        row = {
            'Sample_ID': sample_id,
            'Notes': notes
        }

        self.app.data_hub.add_samples([row])

        self.sample_id_var.set("")
        self.notes_var.set("")
        self.sample_id_entry.focus()

    def add_hardware_button(self, name, icon, command, plugin_id=None):
        """Add hardware plugin button - with scrollable area.

        plugin_id: optional filename stem (e.g. 'spectroscopy_unified_suite').
            When provided the button command stamps self.app._active_hw_plugin
            before opening the plugin window, allowing the right panel to switch
            automatically to the matching field panel (v3.0).
        """
        # Check if this button already exists
        button_text = f"{icon} {name}"
        for btn in self.hw_buttons:
            if hasattr(btn, 'cget') and btn.cget('text') == button_text:
                return

        # Remove placeholder if it exists
        if hasattr(self, '_placeholder') and self._placeholder.winfo_exists():
            self._placeholder.destroy()
            delattr(self, '_placeholder')

        # The loader says which suite file is being set up; that is how the dock panel finds the suite's columns.
        loading = tuple(getattr(self, '_loading_hw', None) or ()) + (None, {}, None)
        stem = plugin_id or loading[0]
        info = loading[1] or {}
        module = loading[2]

        # v3.0: wrap command to stamp active hardware plugin on the app so
        # the right panel knows which field panel to suggest switching to.
        if plugin_id is not None:
            _original_cmd = command
            def command(_pid=plugin_id, _cmd=_original_cmd):
                self.app._active_hw_plugin = _pid
                _cmd()

        # Clicking the button opens the suite's own left panel; [Open Full Suite] in it runs the real command.
        entry = {'name': name, 'icon': icon, 'stem': stem, 'info': info, 'module': module, 'command': command, 'panel': None}
        entry['open_full'] = (lambda _e=entry: self.open_full_suite(_e))
        self.hw_entries[button_text] = entry
        command = (lambda _e=entry: self.show_suite(_e))

        # Create button in scrollable frame
        btn = ttk.Button(self.hw_button_frame,
                         text=button_text,
                         command=command,
                         bootstyle="secondary",
                         width=22)
        btn.pack(fill=tk.X, pady=3, padx=4)
        self.hw_buttons.append(btn)

        # Update scroll region
        self.hw_button_frame.update_idletasks()
        self.hw_canvas.configure(scrollregion=self.hw_canvas.bbox("all"))

    # ---- dedicated panel per hardware suite
    def show_suite(self, entry):
        """Replace the list of suites by this suite's own panel (built once, kept hidden when you go back)."""
        try:
            from ui.hardware_suite_panel import HardwareSuitePanel, suite_columns
            from ui.manual_entry_panel import load_catalogue
        except Exception as e:                      # never lose the old behaviour
            print(f"⚠️ Suite panel unavailable ({e}); opening the full suite")
            return self.open_full_suite(entry)
        if entry.get('stem'):
            self.app._active_hw_plugin = entry['stem']      # the right panel follows the active suite
        if entry['panel'] is None:
            entry['panel'] = self._build_suite_panel(entry, HardwareSuitePanel, suite_columns, load_catalogue)
        self._hide_suite_panels()
        self.hw_scrollbar.pack_forget()
        self.hw_canvas.pack_forget()
        entry['panel'].pack(fill=tk.BOTH, expand=True)
        self.current_suite = entry

    def _build_suite_panel(self, entry, HardwareSuitePanel, suite_columns, load_catalogue):
        """The suite's own panel (ui/left_panel_<slug>.py); the generic column form if that file is missing or fails."""
        try:
            from ui.left_panel_hw import load_panel_class
            cls = load_panel_class(entry.get('stem'))
            if cls is not None:
                return cls(self.hw_container, self.app, entry, self.show_suite_list)
        except Exception as e:
            print(f"⚠️ Panel of {entry['name']} failed to build ({e}); using the generic form")
        cols = suite_columns(load_catalogue(), entry.get('stem'))
        title = entry.get('info', {}).get('name') or entry['name']
        desc = entry.get('info', {}).get('description', '')
        return HardwareSuitePanel(self.hw_container, self.app, title, entry['icon'], desc, cols,
                                  entry['open_full'], self.show_suite_list)

    def _hide_suite_panels(self):
        for e in self.hw_entries.values():
            if e.get('panel') is not None:
                e['panel'].pack_forget()

    def show_suite_list(self):
        """Back to the list of hardware suites."""
        self._hide_suite_panels()
        self.current_suite = None
        self.hw_scrollbar.pack(side=tk.LEFT, fill=tk.Y)
        self.hw_canvas.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

    def open_full_suite(self, entry):
        """The regular suite plugin. It opens in the place of the data table (like the software suites) when it can;
        a suite that cannot live there opens as its own window, as before."""
        self.app._embed_next = True
        try:
            entry['command']()
        finally:
            self.app._embed_next = False

    def remove_hardware_button(self, name, icon):
        """Remove a hardware plugin button by name and icon."""
        button_text = f"{icon} {name}"
        gone = self.hw_entries.pop(button_text, None)
        if gone and gone.get('panel') is not None:
            if getattr(self, 'current_suite', None) is gone:
                self.show_suite_list()
            gone['panel'].destroy()
        for btn in self.hw_buttons:
            if hasattr(btn, 'cget') and btn.cget('text') == button_text:
                btn.destroy()
                self.hw_buttons.remove(btn)
                break

        # Restore placeholder if no buttons remain
        if not self.hw_buttons and not hasattr(self, '_placeholder'):
            self._placeholder = ttk.Label(self.hw_button_frame,
                                          text="No hardware plugins installed",
                                          foreground="gray")
            self._placeholder.pack(pady=4)

        # Update scroll region
        self.hw_button_frame.update_idletasks()
        self.hw_canvas.configure(scrollregion=self.hw_canvas.bbox("all"))

    def clear_form(self):
        """Clear the manual entry form"""
        self.sample_id_var.set("")
        self.notes_var.set("")
        if getattr(self, 'manual', None) is not None:
            self.manual.clear_values()
