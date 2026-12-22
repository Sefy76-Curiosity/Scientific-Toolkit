"""
All Schemes Detail Dialog
Fully converted to ttkbootstrap with dark theme consistency
Double-click a scheme to see detailed explanation with Back navigation
Now with smart explanation generation from scheme JSON files
"""

import tkinter as tk
import ttkbootstrap as ttk
from ttkbootstrap.constants import *
import os
import json

def generate_explanation_text(app, scheme_name, classification_name, sample):
    """Shared explanation generator used by both single and all‑schemes dialogs."""
    import re, os, json
    from pathlib import Path

    # Clean scheme name (remove emojis)
    emoji_pattern = re.compile("["
        u"\U0001F600-\U0001F64F" u"\U0001F300-\U0001F5FF" u"\U0001F680-\U0001F6FF"
        u"\U0001F1E0-\U0001F1FF" u"\U00002702-\U000027B0" u"\U000024C2-\U0001F251"
        u"\U0001F900-\U0001F9FF" u"\U0001FA70-\U0001FAFF" u"\U00002600-\U000026FF"
        u"\U00002B50" "]+", flags=re.UNICODE)
    clean_scheme_name = emoji_pattern.sub('', scheme_name).strip()
    for emoji in ['✅','🔬','🏛','🌍','🪐','🏺','💎','⚒','🌋','🎯','📊','🧱','🌱','🪨','☄️','⚙️','📈','🧪','🥩','🦴']:
        clean_scheme_name = clean_scheme_name.replace(emoji, '')
    clean_scheme_name = clean_scheme_name.strip()

    # Preferred path: ask the classification engine itself what it saw and decided
    try:
        engine = getattr(app, 'classification_engine', None)
        if engine is not None and hasattr(engine, 'explain_sample'):
            sid = engine.find_scheme_id(clean_scheme_name)
            if sid is not None:
                info = engine.explain_sample(sample, sid)
                if info:
                    return build_explanation_text(info, sample, classification_name)
    except Exception as _e:   # fall back to the older generator below
        print(f"explanation: engine path failed ({_e}); using fallback")

    # Helper to get a value from sample with multiple possible keys
    def get_field_value(field_name):
        possible_keys = {
            'Zr_ppm': ['Zr_ppm', 'Zr', 'zirconium', 'Zirconium'],
            'Nb_ppm': ['Nb_ppm', 'Nb', 'niobium', 'Niobium'],
            'Ba_ppm': ['Ba_ppm', 'Ba', 'barium', 'Barium'],
            'Cr_ppm': ['Cr_ppm', 'Cr', 'chromium', 'Chromium'],
            'Ni_ppm': ['Ni_ppm', 'Ni', 'nickel', 'Nickel'],
        }
        if field_name in possible_keys:
            for key in possible_keys[field_name]:
                if key in sample and sample[key] not in (None, ''):
                    try:
                        return float(sample[key])
                    except:
                        pass
        if field_name in sample and sample[field_name] not in (None, ''):
            try:
                return float(sample[field_name])
            except:
                pass
        return None

    # Determine path to classification schemes
    possible_paths = [
        os.path.join(os.path.dirname(os.path.dirname(__file__)), 'engines', 'classification'),
        os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), 'engines', 'classification'),
        os.path.join(app.app_dir, 'engines', 'classification') if hasattr(app, 'app_dir') else None,
        os.path.join(os.getcwd(), 'engines', 'classification')
    ]
    schemes_dir = None
    for path in possible_paths:
        if path and os.path.exists(path):
            schemes_dir = path
            break
    if not schemes_dir:
        return _fallback_explanation_text(sample, classification_name, "Scheme directory not found")

    # Find the matching scheme JSON
    scheme_data = None
    try:
        for filename in os.listdir(schemes_dir):
            if filename.endswith('.json'):
                with open(os.path.join(schemes_dir, filename), 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    if data.get('scheme_name') == clean_scheme_name:
                        scheme_data = data
                        break
    except Exception as e:
        return _fallback_explanation_text(sample, classification_name, f"Error loading scheme: {str(e)}")

    if not scheme_data:
        return _fallback_explanation_text(sample, classification_name, f"Scheme data not found")

    # Find the matching classification
    classification = None
    for c in scheme_data.get('classifications', []):
        if c['name'] == classification_name:
            classification = c
            break
    if not classification:
        return _fallback_explanation_text(sample, classification_name, f"Classification details not found")

    # Build explanation
    lines = [ "="*50, f"📋 {clean_scheme_name}", f"🎯 Classification: {classification_name}", "="*50, "" ]
    if classification.get('description'):
        lines.append(f"📌 Description: {classification['description']}\n")

    rules = classification.get('rules', [])
    if rules:
        lines.append("⚖️ Classification Criteria:\n")
        for i, rule in enumerate(rules, 1):
            field = rule['field']
            operator = rule['operator']

            # Get value for this field (compute ratios if needed)
            if field == 'Zr_Nb_Ratio':
                zr = get_field_value('Zr_ppm')
                nb = get_field_value('Nb_ppm')
                if zr is not None and nb is not None and nb != 0:
                    val = zr / nb
                    sample_val = f"{val:.3f}".rstrip('0').rstrip('.')
                else:
                    sample_val = 'N/A'
            elif field == 'Cr_Ni_Ratio':
                cr = get_field_value('Cr_ppm')
                ni = get_field_value('Ni_ppm')
                if cr is not None and ni is not None and ni != 0:
                    val = cr / ni
                    sample_val = f"{val:.3f}".rstrip('0').rstrip('.')
                else:
                    sample_val = 'N/A'
            else:
                raw_val = get_field_value(field)
                if raw_val is not None:
                    sample_val = f"{raw_val:.3f}".rstrip('0').rstrip('.')
                else:
                    sample_val = sample.get(field, 'N/A')
                    if isinstance(sample_val, (int, float)):
                        sample_val = f"{sample_val:.3f}".rstrip('0').rstrip('.')

            # Evaluate condition
            condition_met = False
            if operator == '>':
                threshold = rule['value']
                try:
                    v = float(val) if field in ['Zr_Nb_Ratio','Cr_Ni_Ratio'] else float(get_field_value(field))
                    condition_met = v > float(threshold)
                except:
                    pass
            elif operator == '<':
                threshold = rule['value']
                try:
                    v = float(val) if field in ['Zr_Nb_Ratio','Cr_Ni_Ratio'] else float(get_field_value(field))
                    condition_met = v < float(threshold)
                except:
                    pass
            elif operator == 'between':
                min_val = rule.get('min') or rule['value'][0]
                max_val = rule.get('max') or rule['value'][1]
                try:
                    v = float(val) if field in ['Zr_Nb_Ratio','Cr_Ni_Ratio'] else float(get_field_value(field))
                    condition_met = float(min_val) <= v <= float(max_val)
                except:
                    pass
            elif operator == '==':
                threshold = rule['value']
                try:
                    v = float(val) if field in ['Zr_Nb_Ratio','Cr_Ni_Ratio'] else float(get_field_value(field))
                    condition_met = abs(v - float(threshold)) < 0.0001
                except:
                    pass

            # Build rule line
            if operator == '>':
                threshold = rule['value']
                lines.append(f"  {i}. {field} > {threshold}")
                lines.append(f"     Your sample: {sample_val}")
                lines.append("     ✓ Threshold exceeded" if condition_met else "     ✗ Threshold not met")
            elif operator == '<':
                threshold = rule['value']
                lines.append(f"  {i}. {field} < {threshold}")
                lines.append(f"     Your sample: {sample_val}")
                lines.append("     ✓ Below threshold" if condition_met else "     ✗ Threshold not met")
            elif operator == 'between':
                min_val = rule.get('min') or rule['value'][0]
                max_val = rule.get('max') or rule['value'][1]
                lines.append(f"  {i}. {field} between {min_val} and {max_val}")
                lines.append(f"     Your sample: {sample_val}")
                lines.append("     ✓ Within range" if condition_met else "     ✗ Outside range")
            elif operator == '==':
                threshold = rule['value']
                lines.append(f"  {i}. {field} = {threshold}")
                lines.append(f"     Your sample: {sample_val}")
                lines.append("     ✓ Matches exactly" if condition_met else "     ✗ Does not match")
            lines.append("")

    if 'priority' in classification:
        lines.append(f"📊 Priority: {classification['priority']}")
    if 'confidence_score' in classification:
        lines.append(f"📈 Base confidence: {classification['confidence_score']}")
    lines.append("")
    lines.append("="*53)
    if scheme_data.get('reference'):
        lines.append(f"📚 **Reference:** {scheme_data['reference']}")
    if scheme_data.get('author'):
        lines.append(f"👤 **Author:** {scheme_data['author']}")
    if scheme_data.get('date_created'):
        lines.append(f"📅 **Date:** {scheme_data['date_created']}")
    lines.append("="*53)

    return "\n".join(lines)


def _plain_rule(r):
    """One rule as a short sentence."""
    return f"{r['field']} {r['expected']}"


def build_explanation_text(info, sample, classification_name=None):
    """Readable, rule-by-rule account of a classification, built from engine.explain_sample()."""
    W = 56
    result = info.get('result') or classification_name or ''
    classes = info.get('classes', [])
    L = ["=" * W, f"📋 {info.get('scheme_name','')}", f"🎯 Result: {result}"]
    if info.get('confidence') not in (None, ''):
        L.append(f"📈 Confidence: {info['confidence']}")
    L.append("=" * W)
    L.append("")

    sid = sample.get('Sample_ID', '')
    if sid:
        L.append(f"🔖 Specimen: {sid}")
    # fields this scheme reads, with this specimen's recorded values
    seen = []
    for c in classes:
        for r in c['rules']:
            if r['field'] not in seen:
                seen.append(r['field'])
    if seen:
        L.append("🗂 Fields this scheme reads, and what this specimen has:")
        for f in seen:
            v = sample.get(f)
            shown = "(empty)" if v is None or str(v).strip() == '' or str(v).strip().lower() == 'nan' else str(v).strip()
            L.append(f"     {f}: {shown}")
        L.append("")

    if info.get('description'):
        L.append("📌 What this scheme does:")
        L.append(f"   {info['description']}")
        L.append("")

    winner = next((c for c in classes if c.get('is_result')), None)
    if winner:
        L.append(f"✅ Why this specimen is '{winner['name']}'")
        if winner.get('description'):
            L.append(f"   {winner['description']}")
        joiner = "ALL of" if winner['logic'] == 'AND' else ("ANY of" if winner['logic'] == 'OR' else "")
        if winner['rules']:
            L.append(f"   Rule: {joiner} the following must hold ({len(winner['rules'])} test"
                     f"{'s' if len(winner['rules']) != 1 else ''}):")
        else:
            L.append("   Fallback class: used when no other class matched.")
        for i, r in enumerate(winner['rules'], 1):
            mark = "✓" if r['passed'] else "✗"
            L.append(f"   {i}. {r['field']} {r['expected']}")
            L.append(f"        this specimen: {r['actual'] if r['actual'] is not None else '(empty)'}   {mark}")
            if r['note']:
                L.append(f"        note: {r['note']}")
        if winner.get('confidence') is not None:
            L.append(f"   Confidence assigned to this class: {winner['confidence']}")
        L.append("")
        idx = classes.index(winner)
        earlier = classes[:idx]
        later = classes[idx + 1:]
    else:
        L.append(f"⚠ No class of this scheme matched this specimen ({result}).")
        L.append("")
        earlier, later = classes, []

    if earlier:
        L.append("🔎 Classes checked first and why they did not match:" if winner else
                 "🔎 Every class of the scheme and why it did not match:")
        for c in earlier:
            failing = [r for r in c['rules'] if not r['passed']]
            L.append(f"   • {c['name']}  [{c['logic']}]")
            for r in failing[:4]:
                if r['note']:
                    L.append(f"        {r['field']} {r['expected']} — {r['note']}")
                else:
                    L.append(f"        {r['field']} {r['expected']} — this specimen: {r['actual']}")
            if len(failing) > 4:
                L.append(f"        … and {len(failing) - 4} more failed test(s)")
        L.append("")
    if later:
        L.append(f"ℹ {len(later)} further class(es) were not tested because the engine stops at the first match: "
                 + ", ".join(c['name'] for c in later))
        L.append("")

    L.append("=" * W)
    L.append(f"📚 Reference: {info.get('reference') or 'none recorded in the scheme file'}")
    meta = []
    if info.get('author'):
        meta.append(f"Author: {info['author']}")
    if info.get('version'):
        meta.append(f"Scheme version: {info['version']}")
    if info.get('date_created'):
        meta.append(f"Created: {info['date_created']}")
    if meta:
        L.append("👤 " + "   ·   ".join(meta))
    L.append("=" * W)
    return "\n".join(L)



_NOTE_KEYS = ('Notes', 'notes', 'Note', 'note', 'NOTES', 'Comments', 'comments', 'Remarks', 'remarks')


def sample_notes(sample):
    """The free-text notes of a specimen ('' when there are none)."""
    for k in _NOTE_KEYS:
        v = sample.get(k) if hasattr(sample, 'get') else None
        if v is not None and str(v).strip() and str(v).strip().lower() != 'nan':
            return str(v).strip()
    return ''


class NotesToggle:
    """A '📝 Notes' button for a dialog header plus a panel that opens below the header and shows
    the specimen's whole note text (wrapped, scrollable).  Pack `.button` yourself; set `.before`
    to the widget the panel should open above; call set_sample() whenever the specimen changes."""

    def __init__(self, button_parent, panel_parent, before=None):
        self.panel_parent = panel_parent
        self.before = before
        self.open = False
        self.text = ''
        self.button = ttk.Button(button_parent, text="📝 Notes", command=self.toggle,
                                 bootstyle="secondary", width=11)
        self.panel = ttk.Frame(panel_parent)
        inner = ttk.Labelframe(self.panel, text="Notes", padding=6)
        inner.pack(fill=BOTH, expand=True)
        self.widget = tk.Text(inner, wrap=tk.WORD, height=7, font=("TkDefaultFont", 11),
                              relief=tk.FLAT, bd=0, padx=6, pady=4)
        try:
            style = ttk.Style.get_instance()
            self.widget.configure(bg=style.colors.get('dark'), fg=style.colors.get('light'))
        except Exception:
            pass
        sb = ttk.Scrollbar(inner, orient="vertical", command=self.widget.yview)
        self.widget.configure(yscrollcommand=sb.set)
        self.widget.pack(side=LEFT, fill=BOTH, expand=True)
        sb.pack(side=RIGHT, fill=Y)
        # Left/Right inside the notes must move the cursor, not switch specimen
        for key in ("<Left>", "<Right>"):
            self.widget.bind(key, lambda e: "break")

    def set_sample(self, sample):
        self.text = sample_notes(sample)
        self.widget.configure(state=tk.NORMAL)
        self.widget.delete("1.0", tk.END)
        self.widget.insert(tk.END, self.text)
        self.widget.configure(state=tk.DISABLED)
        if self.text:
            self.button.configure(state=NORMAL)
            n = len(self.text)
            self.button.configure(text=("📝 Notes ▾" if self.open else "📝 Notes ▸"))
        else:
            self.button.configure(text="📝 No notes", state=DISABLED)
            self._hide()

    def toggle(self):
        if not self.text:
            return
        if self.open:
            self._hide()
        else:
            self.open = True
            kw = {'fill': X, 'pady': (0, 8)}
            if self.before is not None:
                kw['before'] = self.before
            self.panel.pack(**kw)
        self.button.configure(text=("📝 Notes ▾" if self.open else "📝 Notes ▸"))

    def _hide(self):
        self.open = False
        try:
            self.panel.pack_forget()
        except Exception:
            pass


def _fallback_explanation_text(sample, classification, error_msg=None):
    """Fallback explanation when scheme loading fails."""
    lines = []
    lines.append(f"Classification: {classification}")
    lines.append("")
    lines.append("=" * 50)
    lines.append("")
    if error_msg:
        lines.append(f"⚠️ {error_msg}")
        lines.append("")
        lines.append("Showing available geochemical data instead:")
        lines.append("")
    lines.append("📊 Geochemical Values:")
    relevant = ['Zr_ppm', 'Nb_ppm', 'Ba_ppm', 'Rb_ppm', 'Cr_ppm', 'Ni_ppm',
               'SiO2_wt', 'TiO2_wt', 'Al2O3_wt', 'Fe2O3_T_wt', 'CaO_wt', 'MgO_wt',
               'K2O_wt', 'Na2O_wt', 'P2O5_wt']
    found = False
    for key in relevant:
        if key in sample and sample[key]:
            val = sample[key]
            if isinstance(val, (int, float)):
                val = f"{val:.3f}".rstrip('0').rstrip('.')
            lines.append(f"  {key}: {val}")
            found = True
    if not found:
        for key, val in sample.items():
            if isinstance(val, (int, float)) and val not in (None, ''):
                lines.append(f"  {key}: {val:.3f}")
    lines.append("")
    lines.append("=" * 50)
    return "\n".join(lines)

class AllSchemesDetailDialog:
    def __init__(self, parent, app, samples, all_results, current_index, scheme_names, all_derived=None, origin="class"):
        self.parent = parent
        self.origin = origin                  # which view the user asked for first: it stays the first tab
        self.app = app
        self.samples = samples
        self.all_results = all_results
        self.current_index = current_index
        self.scheme_names = scheme_names
        self.all_derived = all_derived  # New: store derived fields if provided

        self.detail_mode = False
        self.current_scheme = None
        self.current_classification = None

        self.window = ttk.Toplevel(parent)
        self.window.title(f"All Schemes: {self._get_sample_id()}")
        self.window.geometry("780x620")
        self.window.minsize(640, 420)
        self.window.transient(parent)

        main = ttk.Frame(self.window, padding=10)
        main.pack(fill=BOTH, expand=True)

        # Header with navigation
        header = ttk.Frame(main)
        header.pack(fill=X, pady=(0, 8))

        self.back_btn = ttk.Button(
            header,
            text="◀ Back to Overview",
            command=self._return_to_overview,
            bootstyle="secondary",
            width=15
        )
        # Hidden initially

        self.prev_btn = ttk.Button(
            header,
            text="◀ Previous",
            command=self._prev_sample,
            bootstyle="secondary",
            width=10
        )
        self.prev_btn.pack(side=LEFT, padx=2)

        # Right-hand buttons are packed before the expanding label, so a narrow window shortens the label
        # and never cuts a button off.
        self.next_btn = ttk.Button(
            header,
            text="Next ▶",
            command=self._next_sample,
            bootstyle="secondary",
            width=10
        )
        self.next_btn.pack(side=RIGHT, padx=2)

        self.notes = NotesToggle(header, main)
        self.notes.button.pack(side=RIGHT, padx=(0, 6))

        self.sample_label = ttk.Label(
            header,
            text=self._get_header_text(),
            font=("TkDefaultFont", 13, "bold"),
            bootstyle="light"
        )
        self.sample_label.pack(side=LEFT, expand=True, padx=10)

        ttk.Separator(main, bootstyle="secondary").pack(fill=X, pady=(0, 8))
        from ui import row_views

        # Content area
        self.content_frame = ttk.Frame(main)
        self.content_frame.pack(fill=BOTH, expand=True)
        self.notes.before = self.content_frame
        self.notes.set_sample(self.samples[self.current_index])

        # Status bar
        status_frame = ttk.Frame(main)
        status_frame.pack(fill=X, pady=(8, 0))
        self.strip = row_views.build_strip(status_frame, self, row_views.CLASS)   # switch buttons: bottom row, left side
        self.strip.pack(side=LEFT)

        self.status_label = ttk.Label(
            status_frame,
            text="",
            font=("TkDefaultFont", 10),
            bootstyle="light"
        )
        self.status_label.pack(side=RIGHT)

        # Bindings
        self.window.bind("<Left>", lambda e: self._key_nav(-1))
        self.window.bind("<Right>", lambda e: self._key_nav(1))
        self.window.bind("<Escape>", lambda e: self._handle_escape())

        self._center_window()
        self._show_overview()
        self.window.focus_force()
        self.window.grab_set()

    def _get_sample_id(self):
        return self.samples[self.current_index].get('Sample_ID', f'Sample_{self.current_index}')

    def _get_header_text(self):
        sample_id = self._get_sample_id()
        total = len(self.samples)
        return f"Sample: {sample_id}  ({self.current_index + 1} of {total})"

    def _update_nav_buttons(self):
        """Back (detail view only), Previous and Next sit left/right of the sample label in both views."""
        for b in (self.back_btn, self.prev_btn, self.next_btn):
            b.pack_forget()
        if self.detail_mode:
            self.back_btn.pack(side=LEFT, padx=2, before=self.sample_label)
        self.prev_btn.pack(side=LEFT, padx=2, before=self.sample_label)
        self.next_btn.pack(side=RIGHT, padx=2, before=self.notes.button)
        self.prev_btn.configure(state=NORMAL if self.current_index > 0 else DISABLED)
        self.next_btn.configure(
            state=NORMAL if self.current_index < len(self.samples) - 1 else DISABLED)

    def _refresh_header(self):
        """Everything that names the current specimen: header, window title, notes, buttons."""
        self.sample_label.configure(text=self._get_header_text())
        self.window.title(f"All Schemes: {self._get_sample_id()}")
        self.notes.set_sample(self.samples[self.current_index])
        self._update_nav_buttons()

    def _handle_escape(self):
        if self.detail_mode:
            self._return_to_overview()
        else:
            self.window.destroy()

    def _show_overview(self):
        """Show overview table of all schemes"""
        self.detail_mode = False
        self._refresh_header()

        for widget in self.content_frame.winfo_children():
            widget.destroy()

        results_list = None
        if 0 <= self.current_index < len(self.all_results):
            results_list = self.all_results[self.current_index]
        if results_list is None:
            ttk.Label(
                self.content_frame,
                text=("This specimen was not part of the last 'Run All Schemes' run\n"
                      "(the run used only the selected rows).\n\n"
                      "Run it again on 'All Rows' to see every scheme for this specimen."),
                justify=CENTER, font=("TkDefaultFont", 11), bootstyle="warning"
            ).pack(expand=True, pady=40)
            self.status_label.configure(text="⚠️ no classification results for this specimen")
            return

        # Create table
        columns = ("Scheme", "Classification", "Confidence")
        self.tree = ttk.Treeview(
            self.content_frame,
            columns=columns,
            show="headings",
            height=20,
            bootstyle="dark"
        )

        self.tree.heading("Scheme", text="Classification Scheme", anchor=W)
        self.tree.heading("Classification", text="Result", anchor=W)
        self.tree.heading("Confidence", text="Confidence", anchor=CENTER)

        self.tree.column("Scheme", width=310, anchor=W)
        self.tree.column("Classification", width=310, anchor=W)
        self.tree.column("Confidence", width=100, anchor=CENTER)

        scrollbar = ttk.Scrollbar(
            self.content_frame,
            orient="vertical",
            command=self.tree.yview,
            bootstyle="dark-round"
        )
        self.tree.configure(yscrollcommand=scrollbar.set)

        self.tree.pack(side=LEFT, fill=BOTH, expand=True)
        scrollbar.pack(side=RIGHT, fill=Y)

        self.tree.bind("<Double-1>", self._on_scheme_double_click)

        # Populate data
        matched = 0

        for scheme_name, classification, confidence in results_list:
            # Format confidence
            conf_str = ""
            if confidence not in (None, 'N/A', ''):
                try:
                    conf_val = float(confidence)
                    conf_str = f"{conf_val:.2f}" if conf_val <= 1.0 else str(int(conf_val))
                except (ValueError, TypeError):
                    conf_str = str(confidence)

            item_id = self.tree.insert("", tk.END, values=(scheme_name, classification, conf_str))

            from ui import row_style
            if row_style.is_specific_match(classification):
                matched += 1
            if hasattr(self.app, 'color_manager') and (
                    row_style.is_specific_match(classification)
                    or str(classification).upper() == row_style.REVIEW_LABEL):
                row_style.ensure_tag(self.tree, self.app.color_manager, classification)
                try:
                    self.tree.item(item_id, tags=(classification,))
                except Exception:
                    pass

        self.status_label.configure(
            text=f"✅ {matched} of {len(results_list)} schemes gave a specific result for this sample"
        )
        self.window.title(f"All Schemes: {self._get_sample_id()}")

    def _on_scheme_double_click(self, event):
        """Double-click to show scheme details"""
        selection = self.tree.selection()
        if not selection:
            return

        item = selection[0]
        values = self.tree.item(item, 'values')
        if not values or len(values) < 2:
            return

        scheme_name, classification = values[0], values[1]

        if classification in ['UNCLASSIFIED', 'INVALID_SAMPLE', 'SCHEME_NOT_FOUND', '']:
            return

        self.current_scheme = scheme_name
        self.current_classification = classification
        self._show_detail()

    def _show_detail(self):
        """Show detailed explanation for selected scheme"""
        self.detail_mode = True
        self._refresh_header()

        for widget in self.content_frame.winfo_children():
            widget.destroy()

        # Get sample data
        sample = self.samples[self.current_index]

        # Create detail view with notebook for tabs
        notebook = ttk.Notebook(self.content_frame, bootstyle="dark")
        notebook.pack(fill=BOTH, expand=True)

        # Tab 1: Explanation
        explanation_frame = ttk.Frame(notebook, padding=10)
        notebook.add(explanation_frame, text="📝 Explanation")

        style = ttk.Style.get_instance()
        bg = style.colors.get('dark') if hasattr(style, 'colors') else "#2b2b2b"
        fg = style.colors.get('light') if hasattr(style, 'colors') else "#dddddd"

        text_widget = tk.Text(
            explanation_frame,
            wrap=tk.WORD,
            font=("TkDefaultFont", 11),
            height=20,
            bg=bg,
            fg=fg,
            insertbackground=fg,
            relief=tk.FLAT,
            bd=0
        )
        scrollbar = ttk.Scrollbar(
            explanation_frame,
            command=text_widget.yview,
            bootstyle="dark-round"
        )
        text_widget.configure(yscrollcommand=scrollbar.set)

        text_widget.pack(side=LEFT, fill=BOTH, expand=True)
        scrollbar.pack(side=RIGHT, fill=Y)

        # Generate intelligent explanation
        explanation = self._generate_explanation(self.current_scheme, self.current_classification, sample)
        text_widget.insert(tk.END, explanation)
        text_widget.config(state=tk.DISABLED)

        # Tab 2: Raw Data
        raw_frame = ttk.Frame(notebook, padding=10)
        notebook.add(raw_frame, text="📋 All Fields")

        raw_text = tk.Text(
            raw_frame,
            wrap=tk.NONE,
            font=("Courier", 9),
            height=20,
            bg=bg,
            fg=fg,
            relief=tk.FLAT,
            bd=0
        )
        raw_scroll_y = ttk.Scrollbar(
            raw_frame,
            orient=VERTICAL,
            command=raw_text.yview,
            bootstyle="dark-round"
        )
        raw_scroll_x = ttk.Scrollbar(
            raw_frame,
            orient=HORIZONTAL,
            command=raw_text.xview,
            bootstyle="dark-round"
        )
        raw_text.configure(yscrollcommand=raw_scroll_y.set, xscrollcommand=raw_scroll_x.set)

        raw_text.pack(side=LEFT, fill=BOTH, expand=True)
        raw_scroll_y.pack(side=RIGHT, fill=Y)
        raw_scroll_x.pack(side=BOTTOM, fill=X)

        # Show all sample data
        raw_text.insert(tk.END, json.dumps(sample, indent=2))
        raw_text.config(state=tk.DISABLED)

        self.window.title(f"Detail: {self.current_scheme} - {self._get_sample_id()}")

    def _generate_explanation(self, scheme_name, classification_name, sample):
        """Generate detailed explanation using the shared function."""
        return generate_explanation_text(self.app, scheme_name, classification_name, sample)


    def _return_to_overview(self):
        """Return to overview from detail view"""
        self._show_overview()

    def _goto(self, new_index):
        """Show another specimen: header, notes, results and (in the detail view) the same scheme."""
        if not (0 <= new_index < len(self.samples)) or new_index == self.current_index:
            return
        self.current_index = new_index
        if self.detail_mode and self.current_scheme:
            row = None
            if 0 <= new_index < len(self.all_results) and self.all_results[new_index]:
                row = next((r for r in self.all_results[new_index] if r[0] == self.current_scheme), None)
            if row and str(row[1]) not in ('UNCLASSIFIED', 'INVALID_SAMPLE', 'SCHEME_NOT_FOUND', ''):
                self.current_classification = row[1]
                self._show_detail()
                return
        self._show_overview()

    def _prev_sample(self):
        self._goto(self.current_index - 1)

    def _next_sample(self):
        self._goto(self.current_index + 1)

    def _key_nav(self, delta):
        """Arrow keys switch specimen, unless the cursor is in a text box or entry."""
        try:
            if isinstance(self.window.focus_get(), (tk.Text, tk.Entry, ttk.Entry)):
                return
        except Exception:
            pass
        self._goto(self.current_index + delta)

    def _center_window(self):
        self.window.update_idletasks()
        w = self.window.winfo_width()
        h = self.window.winfo_height()
        x = (self.window.winfo_screenwidth() // 2) - (w // 2)
        y = (self.window.winfo_screenheight() // 2) - (h // 2)
        self.window.geometry(f"+{x}+{y}")
