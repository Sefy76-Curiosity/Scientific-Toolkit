"""
import_merge_dialog.py - dialogs of the smart import (memory warning, key choice, import preview).

All decisions and texts live in plain functions (no tkinter needed, unit-tested):
    memory_text(verdict, file_name)          default_key_state / key_from_state
    default_decisions(plan)                  decisions_from_state(plan, choices, conflict_mode, overrides)
    format_conflict_rows(plan, limit)        compute_geometry(...)
The Tk code only builds widgets around them.

Public API
    ask_memory_warning(parent, verdict, file_name) -> 'continue' | 'chunked' | 'cancel'
    ask_key(parent, candidates, file_name, existing_count, incoming_count_hint=None) -> list[str] | () | None
    ask_import_plan(parent, plan, file_name, existing_count) -> decisions dict | None
    ask_different_table(parent, file_name, existing_count, incoming_count) -> 'add' | 'replace' | 'cancel'
Layout: buttons in a fixed bottom bar, content in a scrollable middle, text wraps with the window,
window centred on the parent, modal, resizable.
"""
import os

try:
    import tkinter as tk
    from tkinter import ttk
except Exception:          # pure functions stay usable without Tk
    tk = ttk = None

try:
    from ui import theme_colors
except Exception:                       # never let theming stop a window from opening
    class theme_colors:                 # noqa: N801
        bg_kw = staticmethod(lambda widget: {})
        input_kw = staticmethod(lambda widget: {})
        startup_apply = staticmethod(lambda window: 0)

try:
    from import_merge import describe_plan
except Exception:          # pragma: no cover
    def describe_plan(plan):
        return ''

CONFLICT_LIST_LIMIT = 500

# ----------------------------------------------------------------------------- pure logic

def _fmt_mb(mb):
    if mb is None:
        return 'unknown'
    if mb >= 1024:
        return '%.1f GB' % (mb / 1024.0)
    return '%d MB' % round(mb)


def memory_text(verdict, file_name):
    """-> dict(title, heading, lines[list[str]], advice, default 'cancel'|'continue', danger bool)."""
    danger = verdict.level == 'danger'
    name = os.path.basename(str(file_name)) if file_name else 'this file'
    lines = ['File: %s' % name,
             'Memory this import may need: %s to %s' % (_fmt_mb(verdict.est_low_mb), _fmt_mb(verdict.est_high_mb)),
             'Memory available now: %s' % _fmt_mb(verdict.avail_mb)]
    if danger:
        heading = 'This file is probably too big for the free memory'
        title = 'Not enough memory'
    else:
        heading = 'This file needs a lot of memory'
        title = 'Large file'
    return {'title': title, 'heading': heading, 'lines': lines, 'advice': verdict.message or '',
            'default': 'cancel' if danger else 'continue', 'danger': danger}


def default_key_state(candidates):
    """Initial state: first candidate pre-selected, or 'none' when there is no candidate."""
    return {'mode': 'cand:0' if candidates else 'none', 'checked': []}


def key_choice_sentence(c):
    cols = ' + '.join(c.cols)
    pct = int(round(c.uniqueness * 100))
    s = 'Same sample = same %s' % cols
    s += ' (%d%% of the new rows have a distinct value' % pct
    if c.overlap_rows:
        s += ', %d match rows you already have' % c.overlap_rows
    s += ').'
    if getattr(c, 'note', ''):
        s += ' ' + c.note
    return s


NO_KEY_SENTENCE = ('No key: rows are only treated as the same when everything in them is the same; '
                   'otherwise they are added as new rows.')


def shared_columns(candidates):
    out = []
    for c in candidates:
        for col in c.cols:
            if col not in out:
                out.append(col)
    return out


def key_from_state(candidates, mode, checked=()):
    """mode 'cand:<i>' | 'none' | 'custom'. -> list[str] | () . Custom with nothing ticked = ()."""
    if mode == 'none':
        return ()
    if mode.startswith('cand:'):
        return list(candidates[int(mode[5:])].cols)
    if mode == 'custom':
        return list(checked) if checked else ()
    raise ValueError(mode)


IDENTICAL_OPTS = [('skip', 'Skip them (already in your table)'), ('overwrite', 'Overwrite the existing rows'),
                  ('add', 'Add them again as new rows')]
MATCHED_OPTS = [('merge', 'Merge (fill in what is missing)'), ('add', 'Add as new rows'), ('skip', 'Skip them')]
NEW_OPTS = [('add', 'Add them'), ('skip', 'Skip them')]
AMBIGUOUS_OPTS = [('skip', 'Skip them'), ('add', 'Add them as new rows')]
OPTS = {'identical': IDENTICAL_OPTS, 'matched': MATCHED_OPTS, 'new': NEW_OPTS, 'ambiguous': AMBIGUOUS_OPTS}
CONFLICT_OPTS = [('keep', 'Keep mine'), ('take', 'Take the new one')]


def default_decisions(plan):
    return {'identical': 'skip', 'matched': 'merge', 'conflicts': 'keep', 'conflict_overrides': {},
            'new': 'add', 'ambiguous': 'skip'}


def categories(plan):
    """[(name, count, explanation)] of non-empty categories in display order."""
    out = []
    if plan.identical:
        out.append(('identical', len(plan.identical),
                    '%d row(s) are identical to rows you already have.' % len(plan.identical)))
    if plan.matched:
        nc = sum(1 for m in plan.matched if m.conflicts)
        t = '%d row(s) are the same sample as an existing row but contain different information' % len(plan.matched)
        t += ' (%d with values that differ).' % nc if nc else '.'
        out.append(('matched', len(plan.matched), t))
    if plan.new:
        out.append(('new', len(plan.new), '%d row(s) are new samples.' % len(plan.new)))
    if plan.ambiguous:
        out.append(('ambiguous', len(plan.ambiguous),
                    '%d row(s) cannot be matched safely (the same key appears more than once).' % len(plan.ambiguous)))
    return out


def has_conflicts(plan):
    return any(m.conflicts for m in plan.matched)


def only_identical(plan):
    return bool(plan.identical) and not (plan.matched or plan.new or plan.ambiguous)


def plan_headline(plan, file_name=None):
    if only_identical(plan):
        return 'This file is already in your table: every row is identical to a row you have.'
    if not (plan.identical or plan.matched or plan.new or plan.ambiguous):
        return 'There is nothing to import from this file.'
    return describe_plan(plan)


def decisions_from_state(plan, choices=None, conflict_mode='keep', overrides=None):
    """choices = {category: value or displayed label}; overrides = {(i, col): 'keep'|'take'|'default'|label}.
    Unknown / missing values fall back to the defaults; only explicit keep/take overrides are returned."""
    d = default_decisions(plan)
    for cat, val in (choices or {}).items():
        if cat not in OPTS:
            continue
        for v, label in OPTS[cat]:
            if val == v or val == label:
                d[cat] = v
    for v, label in CONFLICT_OPTS:
        if conflict_mode in (v, label):
            d['conflicts'] = v
    ov = {}
    for k, val in (overrides or {}).items():
        for v, label in CONFLICT_OPTS:
            if val in (v, label):
                ov[(k[0], k[1])] = v
    d['conflict_overrides'] = ov
    return d


def _short(v, n=60):
    s = '' if v is None else str(v)
    s = ' '.join(s.split())
    return s if len(s) <= n else s[:n - 1] + '...'


def format_conflict_rows(plan, limit=CONFLICT_LIST_LIMIT):
    """-> (rows, total). rows = [(incoming_i, row_label, col, mine, new)] for at most `limit` cells."""
    rows, total = [], 0
    keys = plan.key_cols or ()
    for m in plan.matched:
        if not m.conflicts:
            continue
        src = plan.kept_rows.get(m.incoming_i) if getattr(plan, 'kept_rows', None) else None
        if src and keys and all(k in src for k in keys):
            label = ', '.join('%s' % _short(src[k], 30) for k in keys)
        else:
            label = 'row %d of the file' % (m.incoming_i + 1)
        for col, (old, new) in m.conflicts.items():
            total += 1
            if limit is None or len(rows) < limit:
                rows.append((m.incoming_i, label, col, _short(old), _short(new)))
    return rows, total


def compute_geometry(req_w, req_h, parent_rect, screen, min_w=520, margin=60):
    """-> (w, h, x, y): fit the screen, centred on parent_rect=(x, y, w, h) (or the screen)."""
    sw, sh = screen
    w = max(min_w, req_w)
    w = min(w, max(200, sw - margin))
    h = min(req_h, max(200, sh - margin))
    if parent_rect and parent_rect[2] > 1 and parent_rect[3] > 1:
        px, py, pw, ph = parent_rect
        x, y = px + (pw - w) // 2, py + (ph - h) // 2
    else:
        x, y = (sw - w) // 2, (sh - h) // 2
    x = max(0, min(x, sw - w))
    y = max(0, min(y, sh - h))
    return int(w), int(h), int(x), int(y)


# ----------------------------------------------------------------------------- Tk plumbing

class _BaseDialog:
    """Modal window: scrollable middle (self.body) + fixed bottom bar (self.bar)."""

    def __init__(self, parent, title, width=620):
        self.parent = parent
        self.result = None
        self.win = tk.Toplevel(parent)
        self.win.configure(**theme_colors.bg_kw(self.win))
        self.win.title(title)
        try:
            self.win.resizable(True, True)
            self.win.minsize(420, 260)
        except Exception:
            pass
        if parent is not None:
            try:
                self.win.transient(parent)
            except Exception:
                pass
        self._req_w = width
        self.bar = ttk.Frame(self.win)
        self.bar.pack(side='bottom', fill='x', padx=10, pady=8)
        ttk.Separator(self.win).pack(side='bottom', fill='x')
        mid = ttk.Frame(self.win)
        mid.pack(side='top', fill='both', expand=True)
        self.canvas = tk.Canvas(mid, highlightthickness=0, borderwidth=0, **theme_colors.bg_kw(mid))
        self.vsb = ttk.Scrollbar(mid, orient='vertical', command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.vsb.set)
        self.vsb.pack(side='right', fill='y')
        self.canvas.pack(side='left', fill='both', expand=True)
        self.body = ttk.Frame(self.canvas, padding=12)
        self._wid = self.canvas.create_window((0, 0), window=self.body, anchor='nw')
        self.canvas.bind('<Configure>', self._on_canvas)
        self.body.bind('<Configure>', lambda e: self.canvas.configure(scrollregion=self.canvas.bbox('all')))
        self.canvas.bind('<Enter>', lambda e: self._wheel(True))
        self.canvas.bind('<Leave>', lambda e: self._wheel(False))
        self.win.protocol('WM_DELETE_WINDOW', self.cancel)
        self.win.bind('<Escape>', lambda e: self.cancel())
        self._wraps = []

    def _on_canvas(self, e):
        self.canvas.itemconfigure(self._wid, width=e.width)
        for lab in self._wraps:
            try:
                lab.configure(wraplength=max(120, e.width - 40))
            except Exception:
                pass

    def _wheel(self, on):
        def scroll(ev):
            d = getattr(ev, 'delta', 0)
            self.canvas.yview_scroll(-1 if d > 0 or getattr(ev, 'num', 0) == 4 else 1, 'units')
        for seq in ('<MouseWheel>', '<Button-4>', '<Button-5>'):
            try:
                if on:
                    self.win.bind_all(seq, scroll)
                else:
                    self.win.unbind_all(seq)
            except Exception:
                pass

    def label(self, text, parent=None, bold=False, pady=(0, 6), indent=0):
        lab = ttk.Label(parent or self.body, text=text, justify='left', wraplength=self._req_w - 60)
        if bold:
            try:
                lab.configure(font='TkDefaultFont 10 bold')
            except Exception:
                pass
        lab.pack(fill='x', anchor='w', pady=pady, padx=(indent, 0))
        self._wraps.append(lab)
        return lab

    def button(self, text, command, default=False):
        b = ttk.Button(self.bar, text=text, command=command)
        b.pack(side='right', padx=(6, 0))
        if default:
            try:
                b.focus_set()
            except Exception:
                pass
        return b

    def finish(self, default_cmd=None):
        """Size to content, centre on the parent."""
        try:
            self.win.update_idletasks()
            req_w = max(self._req_w, self.body.winfo_reqwidth() + 40)
            req_h = self.body.winfo_reqheight() + self.bar.winfo_reqheight() + 30
            pr = None
            if self.parent is not None:
                pr = (self.parent.winfo_rootx(), self.parent.winfo_rooty(),
                      self.parent.winfo_width(), self.parent.winfo_height())
            w, h, x, y = compute_geometry(req_w, req_h, pr, (self.win.winfo_screenwidth(), self.win.winfo_screenheight()))
            self.win.geometry('%dx%d+%d+%d' % (w, h, x, y))
        except Exception:
            pass
        if default_cmd is not None:
            self.win.bind('<Return>', lambda e: default_cmd())

    def close(self):
        try:
            self._wheel(False)
            self.win.grab_release()
        except Exception:
            pass
        try:
            self.win.destroy()
        except Exception:
            pass

    def cancel(self):
        self.result = None
        self.close()


def _present(dlg):
    """Show modally and block until closed (tests replace this)."""
    win = dlg.win
    try:
        win.deiconify()
        win.lift()
        win.focus_force()
        win.grab_set()
    except Exception:
        pass
    win.wait_window()
    return dlg.result


# ----------------------------------------------------------------------------- different kind of table

def tables_differ(existing_rows, incoming_rows, ignore=('Sample_ID',), sample=300):
    """True when the incoming table shares (almost) no columns with the table already loaded, so merging
    row by row makes no sense (for example locus cards imported into a table of bone measurements)."""
    ex, new = set(), set()
    for r in list(existing_rows)[:sample]:
        ex.update(r.keys())
    for r in list(incoming_rows)[:sample]:
        new.update(r.keys())
    ex -= set(ignore)
    new -= set(ignore)
    if not ex or not new:
        return False
    shared = len(ex & new)
    return shared < 3 or shared < 0.2 * min(len(ex), len(new))


LAST_SHARED = []     # columns both tables have, set by the importer just before the question (shown in the text)


def shared_table_columns(existing_rows, incoming_rows, ignore=('Sample_ID',), sample=300):
    ex, new = set(), set()
    for r in list(existing_rows)[:sample]:
        ex.update(r.keys())
    for r in list(incoming_rows)[:sample]:
        new.update(r.keys())
    return sorted((ex & new) - set(ignore), key=str.lower)


def different_table_text(file_name, existing_count, incoming_count):
    """-> dict(title, heading, lines[list[str]])"""
    name = os.path.basename(str(file_name)) if file_name else 'this file'
    inc = ('about %s' % '{:,}'.format(incoming_count)) if incoming_count else 'some'
    return {
        'title': 'This file is a different kind of table',
        'heading': '%s does not look like the table you already have' % name,
        'lines': [
            'The table that is open has %s row(s) with different columns from %s rows in %s.'
            % ('{:,}'.format(existing_count), inc, name),
            ('They share the column%s %s, but one row of one table is not the same sample as one row of the other '
             '(for example many bones belong to one locus), so they cannot be merged row by row.'
             % ('s' if len(LAST_SHARED) > 1 else '', ', '.join(LAST_SHARED[:4])))
            if LAST_SHARED else
            'They share no column that could tell that two rows are the same sample, so they cannot be merged row by row.',
            'Add below the existing rows: both stay in one table (columns of both are kept; cells that do not apply stay empty).'
            + (' This is the way to combine them: analysis tools such as the Excavation Analysis Suite then link the two kinds '
               'of rows through the shared locus column.' if 'locus' in [c.lower() for c in LAST_SHARED] else ''),
            ('Merge: one row per file row. Each row of the file gets the details of its locus card (and of its basket when '
             'its bag number is a basket of that locus) from the open table, so every row holds both. The merged rows are added; '
             'rows that match nothing are kept unmerged.') if any(c.lower() == 'locus' for c in LAST_SHARED) else '',
            ('Merge: one row per open-table row. Each row of the open table gets the number and main taxa of the file rows '
             'of its locus (bone_count, bone_main_taxon, bone_taxa ...). Nothing is added, and the file rows are summarised, '
             'not listed.') if any(c.lower() == 'locus' for c in LAST_SHARED) else '',
            'Replace the open table: the file becomes the table and the current rows are removed. Edit > Undo brings them back.',
            'Tip: to keep two kinds of data apart, save the project first and import the file into a new project (File > New Project).',
        ],
    }


class DifferentTableDialog(_BaseDialog):
    def __init__(self, parent, file_name, existing_count, incoming_count):
        info = different_table_text(file_name, existing_count, incoming_count)
        super().__init__(parent, info['title'], 600)
        self.result = 'cancel'
        self.label(info['heading'], bold=True)
        for ln in info['lines']:
            if ln:
                self.label(ln, pady=(0, 4), indent=10)
        self.button('Cancel', lambda: self._pick('cancel'))
        self.button('Replace the open table', lambda: self._pick('replace'))
        self.button('Add below the existing rows', lambda: self._pick('add'))
        if any(c.lower() == 'locus' for c in LAST_SHARED):
            self.button('Merge: one row per open-table row', lambda: self._pick('merge_cols'))
            self.button('Merge: one row per file row', lambda: self._pick('merge_rows'), True)
        self.finish(lambda: self._pick('cancel'))

    def _pick(self, what):
        self.result = what
        self.close()

    def cancel(self):
        self._pick('cancel')


def ask_different_table(parent, file_name, existing_count, incoming_count):
    """-> 'add' | 'replace' | 'cancel'"""
    dlg = DifferentTableDialog(parent, file_name, existing_count, incoming_count)
    r = _present(dlg)
    return r if r in ('add', 'replace', 'merge_rows', 'merge_cols', 'cancel') else 'cancel'


# ----------------------------------------------------------------------------- memory warning

class MemoryDialog(_BaseDialog):
    def __init__(self, parent, verdict, file_name):
        info = memory_text(verdict, file_name)
        super().__init__(parent, info['title'], 560)
        self.info = info
        self.result = 'cancel'
        self.label(info['heading'], bold=True)
        for ln in info['lines']:
            self.label(ln, pady=(0, 2), indent=10)
        self.label(info['advice'], pady=(8, 4))
        if info['danger']:
            self.label('Continuing anyway may make the computer very slow or close the program. '
                       'Save your work first, or choose the smaller-parts option.', pady=(4, 4))
        dflt = info['default']
        self.btn_cancel = self.button('Cancel', lambda: self._pick('cancel'), dflt == 'cancel')
        self.btn_chunked = self.button('Import in small parts (uses less memory)', lambda: self._pick('chunked'))
        self.btn_continue = self.button('Import anyway', lambda: self._pick('continue'), dflt == 'continue')
        self.finish(lambda: self._pick(dflt))

    def _pick(self, what):
        self.result = what
        self.close()

    def cancel(self):
        self._pick('cancel')


def ask_memory_warning(parent, verdict, file_name):
    dlg = MemoryDialog(parent, verdict, file_name)
    r = _present(dlg)
    return r if r in ('continue', 'chunked', 'cancel') else 'cancel'


# ----------------------------------------------------------------------------- key choice

class KeyDialog(_BaseDialog):
    def __init__(self, parent, candidates, file_name, existing_count, incoming_count_hint=None):
        super().__init__(parent, 'How to recognise the same sample', 620)
        self.candidates = list(candidates)
        st = default_key_state(self.candidates)
        name = os.path.basename(str(file_name)) if file_name else 'the file'
        txt = 'You already have %d row(s)' % existing_count
        if incoming_count_hint:
            txt += ' and %s contains about %s' % (name, '{:,}'.format(incoming_count_hint))
            txt += ' rows.'
        else:
            txt += '; %s is being imported.' % name
        self.label(txt)
        self.label('Which column(s) tell that two rows are the same sample? Rows with the same value are compared, '
                   'not duplicated.', bold=True)
        self.mode = tk.StringVar(value=st['mode'])
        for i, c in enumerate(self.candidates):
            f = ttk.Frame(self.body)
            f.pack(fill='x', anchor='w')
            ttk.Radiobutton(f, text=' + '.join(c.cols), variable=self.mode, value='cand:%d' % i).pack(anchor='w')
            self.label(key_choice_sentence(c), parent=f, indent=24, pady=(0, 6))
        f = ttk.Frame(self.body)
        f.pack(fill='x', anchor='w')
        ttk.Radiobutton(f, text='Choose the columns myself', variable=self.mode, value='custom').pack(anchor='w')
        self.checks = {}
        for col in shared_columns(self.candidates):
            v = tk.BooleanVar(value=False)
            self.checks[col] = v
            ttk.Checkbutton(f, text=col, variable=v, command=lambda: self.mode.set('custom')).pack(anchor='w', padx=(24, 0))
        f = ttk.Frame(self.body)
        f.pack(fill='x', anchor='w', pady=(6, 0))
        ttk.Radiobutton(f, text='No key (compare whole rows only)', variable=self.mode, value='none').pack(anchor='w')
        self.label(NO_KEY_SENTENCE, parent=f, indent=24)
        self.button('Cancel', self.cancel)
        self.button('Continue', self.ok, True)
        self.finish(self.ok)

    def checked(self):
        return [c for c, v in self.checks.items() if v.get()]

    def ok(self):
        self.result = key_from_state(self.candidates, self.mode.get(), self.checked())
        self.close()


def ask_key(parent, candidates, file_name, existing_count, incoming_count_hint=None):
    dlg = KeyDialog(parent, candidates, file_name, existing_count, incoming_count_hint)
    r = _present(dlg)
    if r is None:
        return None
    return list(r) if r else ()


# ----------------------------------------------------------------------------- import plan

class ConflictReview(_BaseDialog):
    """Per-cell override list. self.vars[(i, col)] holds 'default' | 'keep' | 'take'."""

    def __init__(self, parent, plan, vars_, global_mode):
        super().__init__(parent, 'Review conflicts', 700)
        self.vars = vars_
        rows, total = format_conflict_rows(plan)
        self.label('Each line is a value that differs between your table and the file. "Default" follows the choice '
                   'in the import window (currently: %s).' % dict(CONFLICT_OPTS)[global_mode].lower(), bold=True)
        if total > len(rows):
            self.label('Showing the first %d of %d differences; the others follow the default.' % (len(rows), total))
        labels = ['Default', 'Keep mine', 'Take the new one']
        for (i, rowlabel, col, mine, new) in rows:
            f = ttk.Frame(self.body)
            f.pack(fill='x', pady=2)
            self.label('%s - %s\nmine: %s\nnew: %s' % (rowlabel, col, mine, new), parent=f, pady=0)
            v = self.vars.setdefault((i, col), tk.StringVar(value='default'))
            cb = ttk.Combobox(f, state='readonly', values=labels, width=18,
                              textvariable=v)
            cb.pack(anchor='w')
            ttk.Separator(self.body).pack(fill='x', pady=2)
        self.button('Done', self.close, True)
        self.finish()


class PlanDialog(_BaseDialog):
    def __init__(self, parent, plan, file_name, existing_count):
        super().__init__(parent, 'Import preview', 660)
        self.plan = plan
        name = os.path.basename(str(file_name)) if file_name else 'the file'
        self.label(plan_headline(plan, name), bold=True)
        self.label('%s into a table of %d row(s). Nothing is changed until you press Import, and Edit > Undo '
                   'reverts the whole import.' % (name, existing_count))
        self.cat_vars = {}
        dflt = default_decisions(plan)
        for cat, n, expl in categories(plan):
            f = ttk.LabelFrame(self.body, text=cat.capitalize() if cat != 'new' else 'New', padding=8)
            f.pack(fill='x', pady=4)
            self.label(expl, parent=f)
            v = tk.StringVar(value=dict(OPTS[cat])[dflt[cat]])
            self.cat_vars[cat] = v
            ttk.Combobox(f, state='readonly', values=[l for _, l in OPTS[cat]], textvariable=v).pack(anchor='w', fill='x')
        self.conflict_mode = tk.StringVar(value='keep')
        self.overrides = {}
        if has_conflicts(plan):
            f = ttk.LabelFrame(self.body, text='When both have a different value', padding=8)
            f.pack(fill='x', pady=4)
            for v, lab in CONFLICT_OPTS:
                ttk.Radiobutton(f, text=lab, variable=self.conflict_mode, value=v).pack(anchor='w')
            ttk.Button(f, text='Review conflicts...', command=self.review).pack(anchor='w', pady=(6, 0))
        self.button('Cancel', self.cancel)
        self.button('Import', self.ok, True)
        self.finish()

    def review(self):
        dlg = ConflictReview(self.win, self.plan, self.overrides, self.conflict_mode.get())
        _present(dlg)

    def ok(self):
        choices = {c: v.get() for c, v in self.cat_vars.items()}
        ov = {k: v.get() for k, v in self.overrides.items()}
        self.result = decisions_from_state(self.plan, choices, self.conflict_mode.get(), ov)
        self.close()


def ask_import_plan(parent, plan, file_name, existing_count):
    dlg = PlanDialog(parent, plan, file_name, existing_count)
    return _present(dlg)
