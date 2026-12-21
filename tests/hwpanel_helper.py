"""Shared helpers for tests/test_left_panel_<slug>.py: load a hardware suite module and build its left panel headless."""
import importlib
import importlib.util
import os
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)


class Hub:
    def __init__(self):
        self.rows = []

    def add_samples(self, rows):
        self.rows += list(rows)


class Check:
    def __init__(self):
        self.ok = True

    def __call__(self, name, cond):
        print(("OK   " if cond else "FAIL ") + name)
        self.ok = self.ok and bool(cond)

    def finish(self):
        print("ALL OK" if self.ok else "SOME FAILED")
        sys.exit(0 if self.ok else 1)


def load_suite(stem):
    """The suite's module, loaded the way the toolkit loads it."""
    spec = importlib.util.spec_from_file_location(stem, ROOT / "plugins" / "hardware" / f"{stem}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def make_panel(stem, slug, root):
    import tkinter as tk  # noqa: F401
    mod = load_suite(stem)
    hub = Hub()
    app = types.SimpleNamespace(data_hub=hub, root=root)
    opened = []
    entry = {"module": mod, "info": getattr(mod, "PLUGIN_INFO", {}), "stem": stem, "name": "x", "icon": "",
             "open_full": lambda: opened.append(1), "panel": None}
    panel_mod = importlib.import_module(f"ui.left_panel_{slug}")
    back = []
    p = panel_mod.Panel(root, app, entry, lambda: back.append(1))
    p.pack(fill="both", expand=True)
    root.update()
    return p, mod, hub, opened


class FakeDriver:
    """connect() / read() / disconnect() like the suites' drivers."""
    def __init__(self, data=None, ok=True, msg="fake connected"):
        self.data, self.ok, self.msg = data or {}, ok, msg
        self.closed = False

    def connect(self, *a, **k):
        return self.ok, self.msg

    def read(self):
        return dict(self.data)

    def disconnect(self):
        self.closed = True
