"""Dialog for programs that enabled plugins need but pip cannot install (Julia, R, Ollama).

Opened after start-up when something is missing, and from Tools > Check dependencies. Nothing is installed without a
click on Install; programs that need an administrator password are shown as a command to run, never run silently.
"""
import json
import re
import sys
import threading
import webbrowser
from pathlib import Path

from engines import external_tools as xt

SETTINGS = Path("config/dependency_settings.json")


def _settings():
    try:
        return dict(json.loads(SETTINGS.read_text(encoding="utf-8")))
    except Exception:
        return {}


def _save(data):
    try:
        SETTINGS.parent.mkdir(exist_ok=True)
        SETTINGS.write_text(json.dumps(data, indent=2), encoding="utf-8")
    except Exception as e:
        print(f"Could not save {SETTINGS}: {e}")


def needed_tools(enabled, requires_of, plugin_exists=lambda pid: True):
    """{tool id: [plugin ids]} for the plugins that are switched on. `requires_of(pid)` = the plugin's 'requires'."""
    out = {}
    for pid, on in (enabled or {}).items():
        if not on or not plugin_exists(pid):
            continue
        try:
            req = requires_of(pid)
        except Exception:
            req = []
        for t in xt.tools_needed(pid, req):
            out.setdefault(t, []).append(pid)
    return out


def missing_tools(enabled, requires_of, plugin_exists=lambda pid: True, find=xt.find_tool, skip=()):
    """Subset of needed_tools whose program cannot be found and that the user did not say to stop asking about."""
    return {t: pids for t, pids in needed_tools(enabled, requires_of, plugin_exists).items()
            if t not in skip and not find(t)}


def _plugin_requires(pid):
    from features.dependency_installer import _plugin_requires as pr
    return pr(pid)


def _plugin_exists(pid):
    return any((Path("plugins") / f / f"{pid}.py").exists() for f in ("hardware", "software", "add-ons"))


def offer_missing_tools(app, parent, force=False):
    """Show the dialog for missing programs. `force` (menu) also lists the ones the user earlier said no to."""
    skip = [] if force else _settings().get("skip_tools", [])
    miss = missing_tools(getattr(app, "enabled_plugins", {}), _plugin_requires, _plugin_exists, skip=skip)
    if not miss:
        if force:
            from tkinter import messagebox
            messagebox.showinfo("Programs", "Every program that your enabled plugins need is installed "
                                            "(or none is needed).", parent=parent)
        return None
    return show_dialog(parent, miss)


def show_dialog(parent, miss):
    import tkinter as tk
    from tkinter import ttk

    win = tk.Toplevel(parent)
    win.title("Programs your plugins need")
    try:
        _bg = ttk.Style(win).lookup("TFrame", "background")
        if _bg:
            win.configure(bg=_bg)
        win.transient(parent)
    except Exception:
        pass
    body = ttk.Frame(win, padding=14)
    body.pack(fill="both", expand=True)
    ttk.Label(body, wraplength=560, justify="left",
              text="These plugins are switched on but need a program that is not installed on this computer. "
                   "Python's pip cannot install programs, so the toolkit can use your system's installer for you. "
                   "Nothing happens until you press Install.").pack(anchor="w")

    state = {}
    for tool_id, pids in miss.items():
        t = xt.TOOLS[tool_id]
        plan = xt.plan_install(tool_id)
        box = ttk.LabelFrame(body, text=t["label"], padding=8)
        box.pack(fill="x", pady=(10, 0))
        ttk.Label(box, wraplength=540, justify="left",
                  text="Needed by: " + ", ".join(sorted(pids))).pack(anchor="w")
        if "cmd" in plan:
            extra = ""
            if plan.get("admin"):
                extra = {"pkexec": "\nNeeds administrator rights: your system will open its own password window.",
                         "sudo": "\nNeeds administrator rights: the toolkit will ask for your password and pass it to sudo, "
                                 "without storing it.",
                         "root": ""}.get(plan.get("method"), "")
            ttk.Label(box, wraplength=540, justify="left", foreground="#888888",
                      text=f"{plan.get('note', '')}{extra}\nCommand: {plan['text']}").pack(anchor="w", pady=(4, 0))
        else:
            ttk.Label(box, wraplength=540, justify="left", text=plan["manual"]).pack(anchor="w", pady=(4, 0))
        status = ttk.Label(box, text="", wraplength=540, justify="left")
        status.pack(anchor="w", pady=(4, 0))
        bar = ttk.Progressbar(box, mode="indeterminate", length=300)      # shown only while installing
        detail = ttk.Label(box, text="", wraplength=540, justify="left", foreground="#888888")
        row = ttk.Frame(box)
        row.pack(fill="x", pady=(6, 0))
        skip_var = tk.BooleanVar(value=False)
        state[tool_id] = {"status": status, "skip": skip_var}
        if "cmd" in plan:
            btn = ttk.Button(row, text=f"Install {t['label']}")
            btn.pack(side="left")
            btn.configure(command=lambda tid=tool_id, p=plan, b=btn, pb=bar, dl=detail: _install(win, tid, p, b, state[tid]["status"], pb, dl))
        ttk.Button(row, text="Open download page", command=lambda u=plan.get("url") or t["url"]: webbrowser.open(u)).pack(side="left", padx=6)
        ttk.Checkbutton(row, text="Don't ask again", variable=skip_var).pack(side="right")

    def close():
        s = _settings()
        skip = set(s.get("skip_tools", []))
        for tid, st in state.items():
            if st["skip"].get():
                skip.add(tid)
        s["skip_tools"] = sorted(skip)
        _save(s)
        win.destroy()

    ttk.Button(body, text="Close", command=close).pack(anchor="e", pady=(12, 0))
    win.protocol("WM_DELETE_WINDOW", close)
    try:
        win.update_idletasks()
        win.geometry("+%d+%d" % ((win.winfo_screenwidth() - win.winfo_reqwidth()) // 2, 80))
    except Exception:
        pass
    return win


def ask_password(parent, label="Administrator password"):
    """Small modal password window. Returns the text, or None if cancelled."""
    import tkinter as tk
    from tkinter import ttk
    win = tk.Toplevel(parent)
    win.title("Administrator password")
    win.transient(parent)
    out = {"v": None}
    f = ttk.Frame(win, padding=14)
    f.pack(fill="both", expand=True)
    ttk.Label(f, text=label + " (used once for this install, never saved):", wraplength=360, justify="left").pack(anchor="w")
    var = tk.StringVar()
    e = ttk.Entry(f, textvariable=var, show="*", width=34)
    e.pack(fill="x", pady=8)
    row = ttk.Frame(f)
    row.pack(fill="x")

    def ok(_=None):
        out["v"] = var.get()
        win.destroy()
    ttk.Button(row, text="Cancel", command=win.destroy).pack(side="right")
    ttk.Button(row, text="OK", command=ok).pack(side="right", padx=6)
    e.bind("<Return>", ok)
    e.focus_set()
    try:
        win.grab_set()
    except Exception:
        pass
    parent.wait_window(win)
    return out["v"]


def parse_percent(line):
    """0-100 from an installer's output line ('######## 45.2%', ' 37%', 'Downloading ... 12.5 %'), or None."""
    m = re.findall(r"(\d{1,3}(?:\.\d+)?)\s*%", line or "")
    if not m:
        return None
    v = float(m[-1])
    return v if 0 <= v <= 100 else None


def _install(win, tool_id, plan, button, status, bar=None, detail=None):
    password = None
    if plan.get("admin") and plan.get("method") == "sudo":
        password = ask_password(win)
        if password is None:
            return
    button.state(["disabled"])
    if sys.platform.startswith("win"):
        status.configure(text="Installing... this can take several minutes. Windows may ask you to approve it.")
    elif plan.get("method") == "pkexec":
        status.configure(text="Installing... your system is asking for your password in its own window. "
                              "This can take several minutes.")
    else:
        status.configure(text="Installing... this can take several minutes.")
    result = {}
    latest = {"line": "", "pct": None}
    if bar is not None:
        bar.pack(anchor="w", pady=(6, 0), fill="x")
        bar.configure(mode="indeterminate", maximum=100)
        bar.start(12)
    if detail is not None:
        detail.pack(anchor="w")

    def on_line(text):
        t = text.strip().replace("#", "").strip() if parse_percent(text) is not None else text.strip()
        if t:
            latest["line"] = t[-120:]
        pc = parse_percent(text)
        if pc is not None:
            latest["pct"] = pc

    def work():
        result["r"] = xt.run_install(plan, on_line=on_line, password=password)

    def refresh():
        if "r" in result:
            return
        try:
            if bar is not None and latest["pct"] is not None:
                if str(bar.cget("mode")) != "determinate":
                    bar.stop()
                    bar.configure(mode="determinate")
                bar["value"] = latest["pct"]
            if detail is not None:
                pct = f"{latest['pct']:.0f}%  " if latest["pct"] is not None else ""
                detail.configure(text=(pct + latest["line"]).strip())
            win.after(400, refresh)
        except Exception:
            pass
    refresh()

    threading.Thread(target=work, daemon=True).start()

    def poll():
        if "r" not in result:
            win.after(300, poll)
            return
        ok, tail = result["r"]
        if bar is not None:
            bar.stop()
            if ok:
                bar.configure(mode="determinate")
                bar["value"] = 100
            else:
                bar.pack_forget()
        found = xt.add_to_path(tool_id) if ok else None
        if ok and found:
            status.configure(text=f"Installed ({found}). Restart the toolkit so the plugin notices it.")
        elif ok:
            status.configure(text="The installer finished, but the program was not found yet. Restart the toolkit, "
                                  "or open a new terminal window, then check again.")
        else:
            status.configure(text="The installer did not finish:\n" + tail[-400:])
            button.state(["!disabled"])
    win.after(300, poll)
