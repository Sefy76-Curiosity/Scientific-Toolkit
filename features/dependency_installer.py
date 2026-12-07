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

_FOLDERS = ("hardware", "software", "add-ons")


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
    if pkg == "ctypes":
        return True
    try:
        return importlib.util.find_spec(mapping.get(pkg, pkg)) is not None
    except Exception:
        return False


def find_missing_packages(errors):
    """errors: list of (kind, plugin_id, exception).
    Returns {plugin_id: [pip package, ...]} for plugins that failed because a
    module could not be imported."""
    mapping = _import_mapping()
    result = {}
    for _kind, pid, exc in errors:
        if not isinstance(exc, ModuleNotFoundError):
            continue
        missing = [p for p in _plugin_requires(pid) if not _is_installed(p, mapping)]
        if not missing and getattr(exc, "name", None):
            missing = [exc.name.split(".")[0]]
        if missing:
            result[pid] = missing
    return result


def run_pip(packages, extra_args=()):
    """Run pip install. Returns (success, last lines of output)."""
    proc = subprocess.run(
        [sys.executable, "-m", "pip", "install", *extra_args, *packages],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    tail = "\n".join(proc.stdout.strip().splitlines()[-8:])
    return proc.returncode == 0, tail


def install_packages(parent, packages, on_done):
    """Install in a background thread with a small progress window, then call
    on_done(success, output_tail) in the Tk thread."""
    import tkinter as tk
    from tkinter import ttk

    win = tk.Toplevel(parent)
    win.title("Installing packages")
    win.resizable(False, False)
    ttk.Label(win, padding=20, justify="left",
              text="Installing:\n   " + ", ".join(packages) +
                   "\n\nThis can take a minute...").pack()
    bar = ttk.Progressbar(win, mode="indeterminate", length=300)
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
