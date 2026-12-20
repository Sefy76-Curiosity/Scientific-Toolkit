"""Helper for tests: import UI modules without tkinter/ttkbootstrap (stubbed with MagicMock).

Stubs live in sys.modules only while the import runs; everything imported during
that window is dropped from sys.modules afterwards so other tests are unaffected.
"""
import importlib
import sys
from unittest.mock import MagicMock

STUB_NAMES = ['tkinter', 'tkinter.ttk', 'tkinter.messagebox', 'tkinter.filedialog', 'tkinter.font',
              'tkinter.simpledialog', 'tkinter.scrolledtext', 'tkinter.colorchooser',
              'ttkbootstrap', 'ttkbootstrap.constants', 'ttkbootstrap.dialogs',
              'ttkbootstrap.tooltip', 'ttkbootstrap.scrolled', 'ttkbootstrap.style']


def import_with_stubs(*modnames):
    before = set(sys.modules)
    saved = {n: sys.modules.get(n) for n in STUB_NAMES}
    stubs = {}
    for n in STUB_NAMES:
        stubs[n] = sys.modules[n] = MagicMock(name=n)
    try:
        mods = [importlib.import_module(m) for m in modnames]
    finally:
        for n in STUB_NAMES:
            if saved[n] is None:
                sys.modules.pop(n, None)
            else:
                sys.modules[n] = saved[n]
        for n in set(sys.modules) - before:
            if n.split('.')[0] in ('ui', 'features'):
                sys.modules.pop(n, None)
    return mods, stubs
