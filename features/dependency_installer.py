"""
Offer to install Python packages that enabled plugins need but cannot import.

Used after plugins are loaded: any plugin that failed with ModuleNotFoundError
is looked up, its PLUGIN_INFO "requires" list is checked, and the missing
packages can be installed with pip after the user agrees.
"""
import ast
import importlib.util
import subprocess
import sys
import threading
from pathlib import Path

from engines.dependency_rules import NOT_PIP as _NOT_PIP, is_not_pip, is_installed as _rule_is_installed

_FOLDERS = ("hardware", "software", "add-ons")


def is_installed(pkg):
    """True if the pip package `pkg` is installed (checked by pip name first, then by import name)."""
    return _is_installed(pkg, _import_mapping())


def _import_mapping():
    """pip name -> import name, as used by the Plugin Manager."""
    try:
        from plugins.plugin_manager import PluginManager
        return dict(PluginManager.IMPORT_MAPPING)
    except Exception:
        return {}


def _plugin_requires(plugin_id):
    for folder in _FOLDERS:
        f = Path("plugins") / folder / f"{plugin_id}.py"
        if not f.exists():
            continue
        try:
            tree = ast.parse(f.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Assign) and any(
                        isinstance(t, ast.Name) and t.id == "PLUGIN_INFO" for t in node.targets):
                    return list(ast.literal_eval(node.value).get("requires", []))
        except Exception:
            return []
    return []


def _is_installed(pkg, mapping):
    return _rule_is_installed(pkg, mapping)


def find_missing_packages(errors):
    """errors: list of (kind, plugin_id, exception).
    Returns {plugin_id: [pip package, ...]} for plugins that failed because a
    module could not be imported."""
    mapping = _import_mapping()
    result = {}
    for _kind, pid, exc in errors:
        if not isinstance(exc, ModuleNotFoundError):
            continue
        missing = [p for p in _plugin_requires(pid) if not is_not_pip(p) and not _is_installed(p, mapping)]
        if not missing and getattr(exc, "name", None):
            missing = [exc.name.split(".")[0]]
        if missing:
            result[pid] = missing
    return result


def find_missing_for_enabled(enabled):
    """enabled: {plugin_id: bool}. Returns {plugin_id: [pip package, ...]} for every ENABLED add-on
    (plots, consoles, AI helpers), hardware suite and software suite whose PLUGIN_INFO 'requires' lists a package that
    cannot be imported. This catches plugins that load without error but quietly switch features off
    when an import fails (the Geopandas and Missingno plots, the Geophysics suite). Nothing is
    installed without the user's yes. Components that are not pip packages (Julia, R) are skipped."""
    mapping = _import_mapping()
    result = {}
    for pid, on in (enabled or {}).items():
        if not on or not any((Path("plugins") / folder / f"{pid}.py").exists()
                             for folder in _FOLDERS):
            continue
        missing = [p for p in _plugin_requires(pid)
                   if not is_not_pip(p) and not _is_installed(p, mapping)]
        if missing:
            result[pid] = missing
    return result


def run_pip(packages, extra_args=()):
    """Run pip install. Returns (success, last lines of output). If installing everything at once
    fails (one bad package name fails the lot), each package is tried on its own and the result
    says which ones failed."""
    def _run(pkgs):
        proc = subprocess.run(
            [sys.executable, "-m", "pip", "install", *extra_args, *pkgs],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        return proc.returncode == 0, "\n".join(proc.stdout.strip().splitlines()[-8:])

    ok, tail = _run(packages)
    if ok or len(packages) == 1:
        return ok, tail
    failed = []
    for pkg in packages:
        if not _run([pkg])[0]:
            failed.append(pkg)
    if not failed:
        return True, "Installed one by one."
    return False, f"Could not install: {', '.join(failed)}\n\n{tail}"


def install_packages(parent, packages, on_done):
    """Install in a background thread with a small progress window, then call
    on_done(success, output_tail) in the Tk thread."""
    import tkinter as tk
    from tkinter import ttk

    win = tk.Toplevel(parent)
    win.title("Installing packages")
    win.resizable(False, False)
    # A plain Toplevel keeps Tk's light grey even when the rest of the window is themed dark: paint it
    # with the active theme's frame colour and put the contents on a themed frame.
    try:
        _bg = ttk.Style(win).lookup("TFrame", "background")
        if _bg:
            win.configure(bg=_bg)
    except Exception:
        pass
    body = ttk.Frame(win)
    body.pack(fill="both", expand=True)
    ttk.Label(body, padding=20, justify="left",
              text="Installing:\n   " + ", ".join(packages) +
                   "\n\nThis can take a minute...").pack()
    bar = ttk.Progressbar(body, mode="indeterminate", length=300)
    bar.pack(padx=20, pady=(0, 20))
    bar.start(15)
    win.update_idletasks()
    try:
        win.geometry("+%d+%d" % ((win.winfo_screenwidth() - win.winfo_reqwidth()) // 2,
                                 (win.winfo_screenheight() - win.winfo_reqheight()) // 3))
        win.attributes("-topmost", True)
    except Exception:
        pass
    win.protocol("WM_DELETE_WINDOW", lambda: None)   # cannot be closed mid-install

    outcome = {}

    def work():
        try:
            outcome["result"] = run_pip(packages)
        except Exception as e:
            outcome["result"] = (False, str(e))

    threading.Thread(target=work, daemon=True).start()

    def poll():
        if "result" in outcome:
            bar.stop()
            win.destroy()
            on_done(*outcome["result"])
        else:
            win.after(200, poll)

    win.after(200, poll)
