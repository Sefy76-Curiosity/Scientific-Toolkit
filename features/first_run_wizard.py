"""
First-run setup: scan the plugin folders and let the user choose what to enable.

Runs only when config/enabled_plugins.json does not exist (or is empty), i.e. on
a fresh download. Nothing here changes an existing configuration.
"""
import json
from pathlib import Path

try:
    from ui import theme_colors
except Exception:                       # never let theming stop a window from opening
    class theme_colors:                 # noqa: N801
        bg_kw = staticmethod(lambda widget: {})
        input_kw = staticmethod(lambda widget: {})
        startup_apply = staticmethod(lambda window: 0)

PLUGIN_DIRS = ("hardware", "software", "add-ons")
_SKIP = {"__init__", "plugin_manager"}


def scan_installed_plugins(base_dir="plugins"):
    """Return {plugin_id: folder} for every plugin file that exists on disk."""
    found = {}
    for folder in PLUGIN_DIRS:
        d = Path(base_dir) / folder
        if not d.is_dir():
            continue
        for py_file in sorted(d.glob("*.py")):
            if py_file.stem not in _SKIP:
                found[py_file.stem] = folder
    return found


def load_recommended(installed, path="config/recommended_plugins.json"):
    """Recommended plugin ids, limited to those that really exist on disk."""
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception:
        return set()
    if isinstance(data, dict):
        wanted = [pid for pid, on in data.items() if on]
    else:
        wanted = list(data)
    return {pid for pid in wanted if pid in installed}


def build_config(installed, enabled_ids):
    """Config dict covering every installed plugin: True if enabled, else False."""
    return {pid: (pid in enabled_ids) for pid in sorted(installed)}


def save_config(config, path="config/enabled_plugins.json"):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(config, fh, indent=2)
    tmp.replace(p)


def run_first_run_wizard(root):
    """Show the welcome dialog. Returns the chosen config dict (already saved,
    if saving worked), or None if no plugins were found."""
    import tkinter as tk
    from tkinter import ttk

    installed = scan_installed_plugins()
    if not installed:
        return None
    recommended = load_recommended(installed)
    counts = {f: sum(1 for v in installed.values() if v == f) for f in PLUGIN_DIRS}

    choice = {"ids": None}
    dlg = tk.Toplevel(root)
    dlg.title("Welcome to Scientific Toolkit")
    dlg.resizable(False, False)
    # At startup the main window is still hidden behind the splash screen, so
    # the dialog must not be tied to it (a dialog tied to a hidden window is
    # invisible) and has to be forced on top.
    try:
        dlg.attributes("-topmost", True)
    except Exception:
        pass

    frame = ttk.Frame(dlg, padding=20)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, text="Welcome to Scientific Toolkit",
              font=("Arial", 14, "bold")).pack(anchor="w")
    ttk.Label(
        frame, justify="left",
        text=(f"\nFound {len(installed)} plugins on this computer:\n"
              f"   • {counts['hardware']} hardware\n"
              f"   • {counts['software']} software\n"
              f"   • {counts['add-ons']} add-ons\n\n"
              "Choose what to switch on. You can change this at any time\n"
              "in the Plugin Manager.\n")).pack(anchor="w")

    def pick(ids):
        choice["ids"] = set(ids)
        dlg.destroy()

    if recommended:
        ttk.Button(frame, text=f"Recommended set ({len(recommended)} plugins)",
                   command=lambda: pick(recommended)).pack(fill="x", pady=3)
    ttk.Button(frame, text=f"Enable everything found ({len(installed)})",
               command=lambda: pick(installed)).pack(fill="x", pady=3)
    ttk.Button(frame, text="Start with nothing enabled",
               command=lambda: pick(())).pack(fill="x", pady=3)

    # Closing the window with the X means "start with nothing enabled".
    dlg.protocol("WM_DELETE_WINDOW", lambda: pick(()))
    dlg.update_idletasks()
    try:
        x = (dlg.winfo_screenwidth() - dlg.winfo_reqwidth()) // 2
        y = (dlg.winfo_screenheight() - dlg.winfo_reqheight()) // 3
        dlg.geometry(f"+{max(x, 0)}+{max(y, 0)}")
    except Exception:
        pass
    dlg.deiconify()
    dlg.lift()
    dlg.focus_force()
    dlg.wait_visibility()
    theme_colors.startup_apply(dlg)      # bare Toplevel: follow the saved theme
    dlg.grab_set()
    root.wait_window(dlg)

    config = build_config(installed, choice["ids"] or set())
    try:
        save_config(config)
    except Exception as e:
        print(f"⚠️ Could not save enabled_plugins.json: {e}")
    return config
