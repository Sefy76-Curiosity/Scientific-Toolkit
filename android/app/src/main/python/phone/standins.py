"""Stand-ins for tkinter, ttkbootstrap and matplotlib, which do not exist (or are not needed) on Android.

The Toolkit's plugin files import these at the top of the file, next to calculations that never touch a window. The
stand-ins let those files load. They draw nothing. Nothing here does any arithmetic: a tool whose result depended on one of
these modules would give a visibly wrong or failed answer in tests/compare_tools.py, which is why every tool is compared.

What is real: tkinter variables (StringVar and friends), TclError, messagebox (shown as Android dialogs, see dialogs.py).
"""
import importlib
import importlib.abc
import importlib.machinery
import sys
import types

ROOTS = ("tkinter", "_tkinter", "ttkbootstrap", "matplotlib", "mpl_toolkits", "seaborn")


class _Meta(type):
    def __getattr__(cls, name):
        if name.startswith("__") and name.endswith("__"):
            raise AttributeError(name)
        return _Widget()


class _Widget(metaclass=_Meta):
    """Any widget, figure, style...: accepts every call and does nothing. Can be used as a base class."""
    def __init__(self, *a, **k):
        pass

    def __getattr__(self, name):
        if name.startswith("__") and name.endswith("__"):
            raise AttributeError(name)
        return _Widget()

    def __call__(self, *a, **k):
        return _Widget()

    def __getitem__(self, k):
        return _Widget()

    def __setitem__(self, k, v):
        pass

    def __iter__(self):
        return iter(())

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class TclError(Exception):
    pass


class Variable:
    _default = ""

    def __init__(self, master=None, value=None, name=None):
        self._v = self._default if value is None else value
        self.changes = 0                    # mainloop.Root.wait_variable watches this

    def get(self):
        return self._v

    def set(self, v):
        self._v = v
        self.changes += 1

    def trace_add(self, *a, **k):
        return ""

    trace = trace_variable = trace_add

    def trace_remove(self, *a, **k):
        pass


class StringVar(Variable):
    pass


class IntVar(Variable):
    _default = 0


class DoubleVar(Variable):
    _default = 0.0


class BooleanVar(Variable):
    _default = False


_REAL = {"TclError": TclError, "Variable": Variable, "StringVar": StringVar, "IntVar": IntVar, "DoubleVar": DoubleVar,
         "BooleanVar": BooleanVar}


class _Module(types.ModuleType):
    def __getattr__(self, name):
        if name.startswith("__") and name.endswith("__"):
            raise AttributeError(name)
        if name in _REAL and self.__name__.split(".")[0] in ("tkinter", "ttkbootstrap"):
            return _REAL[name]
        if self.__name__ == "tkinter" and name in ("messagebox", "filedialog"):      # `from tkinter import messagebox` asks here first
            return importlib.import_module("tkinter." + name)
        if name.isupper():                  # tk.LEFT, tk.END, ...: Tk's constants are lower-case words
            return name.lower()
        cls = _Meta(name, (_Widget,), {})
        setattr(self, name, cls)
        return cls


class _Finder(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split(".")[0] in ROOTS:
            return importlib.machinery.ModuleSpec(fullname, self, is_package=True)
        return None

    def create_module(self, spec):
        return _Module(spec.name)

    def exec_module(self, module):
        module.__version__ = "0 (phone stand-in)"
        if module.__name__ == "tkinter.messagebox":
            from phone import dialogs
            for n in ("showinfo", "showwarning", "showerror", "askyesno", "askokcancel", "askquestion", "askretrycancel", "askyesnocancel"):
                setattr(module, n, getattr(dialogs, n))
        elif module.__name__ == "tkinter.filedialog":
            for n in ("askopenfilename", "asksaveasfilename", "askdirectory"):      # like pressing Cancel
                setattr(module, n, lambda *a, **k: "")
            module.askopenfilenames = lambda *a, **k: ()


def install():
    if not any(isinstance(f, _Finder) for f in sys.meta_path):
        sys.meta_path.insert(0, _Finder())
