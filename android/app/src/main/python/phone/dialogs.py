"""Questions and messages the Toolkit would show in a window, shown as Android dialogs.

`bridge` is set by boot.start(). It has  ask(title, text, options_json, cancel_index) -> int  (waits for the person) and
notify(text). Without a bridge every question is answered with its cancel choice, so nothing is ever changed unasked.
"""
import json

bridge = None


def choose(title, text, options, cancel):
    """options: list of labels; returns the index pressed (Back = cancel)."""
    if bridge is None:
        return cancel
    try:
        i = int(bridge.ask(str(title), str(text), json.dumps([str(o) for o in options]), int(cancel)))
    except Exception as e:
        print(f"Dialog failed: {e}")
        return cancel
    return i if 0 <= i < len(options) else cancel


def notify(text):
    if bridge is not None:
        try:
            bridge.notify(str(text))
        except Exception:
            pass


# messages do not wait for an answer: the page's own result line shows them too
def showinfo(title=None, message=None, **k):
    notify(message or title or "")
    return "ok"


showwarning = showerror = showinfo


def askyesno(title=None, message=None, **k):
    return choose(title or "", message or "", ["Yes", "No"], 1) == 0


def askokcancel(title=None, message=None, **k):
    return choose(title or "", message or "", ["OK", "Cancel"], 1) == 0


askretrycancel = askokcancel


def askquestion(title=None, message=None, **k):
    return "yes" if askyesno(title, message) else "no"


def askyesnocancel(title=None, message=None, **k):
    return {0: True, 1: False, 2: None}[choose(title or "", message or "", ["Yes", "No", "Cancel"], 2)]


# ---------------------------------------------------------------- the importer's own questions, with its own texts
def patch_import_dialogs(imd, left_panel_class):
    def ask_different_table(parent, file_name, existing_count, incoming_count):
        t = imd.different_table_text(file_name, existing_count, incoming_count)
        opts = [("add", "Add below the existing rows")]
        if any(str(c).lower() == "locus" for c in imd.LAST_SHARED):
            opts += [("merge_rows", "Merge: one row per file row"), ("merge_cols", "Merge: one row per open-table row")]
        opts += [("replace", "Replace the open table"), ("cancel", "Cancel")]
        lines = [ln.replace("Edit > Undo", "Undo") for ln in t["lines"] if ln and not ln.startswith("Tip:")]
        return opts[choose(t["title"], t["heading"] + "\n\n" + "\n\n".join(lines), [o[1] for o in opts], len(opts) - 1)][0]

    def ask_memory_warning(parent, verdict, file_name):
        t = imd.memory_text(verdict, file_name)
        keys = ["continue", "chunked", "cancel"]
        return keys[choose(t["title"], "\n".join([t["heading"], ""] + t["lines"] + ["", t["advice"]]),
                           ["Import anyway", "Import in small parts (uses less memory)", "Cancel"], 2)]

    def ask_key(parent, candidates, file_name, existing_count, incoming_count_hint=None):
        cands = list(candidates)
        text = (f"You already have {existing_count} row(s). Which column(s) tell that two rows are the same sample? "
                "Rows with the same value are compared, not duplicated.\n\n"
                + "\n\n".join(" + ".join(c.cols) + ": " + imd.key_choice_sentence(c) for c in cands) + "\n\n" + imd.NO_KEY_SENTENCE)
        i = choose("How to recognise the same sample", text,
                   [" + ".join(c.cols) for c in cands] + ["No key (compare whole rows only)", "Cancel"], len(cands) + 1)
        if i == len(cands) + 1:
            return None
        return imd.key_from_state(cands, "none" if i == len(cands) else f"cand:{i}")

    def ask_import_plan(parent, plan, file_name, existing_count):
        text = "\n\n".join([imd.plan_headline(plan, file_name)] + [c[2] for c in imd.categories(plan)])
        if imd.only_identical(plan) or not imd.categories(plan):
            choose("Import", text, ["OK"], 0)
            return None
        text += ("\n\nNew rows are added, identical rows are skipped, and missing values of the same sample are filled in. "
                 "Rows that cannot be matched safely are skipped.")
        if imd.has_conflicts(plan):
            i = choose("Import", text + "\n\nWhere a value differs:", ["Keep my values", "Take the file's values", "Cancel"], 2)
            return None if i == 2 else imd.decisions_from_state(plan, conflict_mode=["keep", "take"][i])
        return imd.default_decisions(plan) if choose("Import", text, ["Import", "Cancel"], 1) == 0 else None

    def ask_label_merges(self, groups):
        lines = [f"{g['column']}: " + ", ".join(f"{v} ({n})" for v, n in g["variants"]) + f"  \u2192 {g['suggested']}" for g in groups]
        if choose("Possible spelling variants", "These labels look like the same thing spelled differently:\n\n" + "\n".join(lines),
                  ["Merge all suggestions", "Keep all as they are"], 1) != 0:
            return []
        return [(g["column"], [v for v, _ in g["variants"] if v != g["suggested"]], g["suggested"]) for g in groups]

    imd.ask_different_table, imd.ask_memory_warning = ask_different_table, ask_memory_warning
    imd.ask_key, imd.ask_import_plan = ask_key, ask_import_plan
    left_panel_class._ask_label_merges = ask_label_merges
