"""Shared rules for deciding which plugin requirements can be offered for installation with pip.

No tkinter and no other toolkit imports, so every part of the toolkit (Plugin Manager, start-up
check, tests) can use the same rules.
"""
import importlib.metadata
import importlib.util

# Listed in some PLUGIN_INFO["requires"] but they are programs or parts of Python itself (the plugin
# runs the julia / Rscript executable), not packages from PyPI. pip must never be asked for them.
# PyPI has an unrelated package called "julia" (a bridge, not the Julia language), so the name alone
# cannot be trusted: this list wins.
NOT_PIP = {"julia", "r", "tkinter", "ctypes"}


def is_not_pip(name):
    """True for a 'requires' entry that is a program or built into Python, never a pip package."""
    return str(name).strip().lower() in NOT_PIP


def is_installed(pkg, mapping=None):
    """True if the pip package `pkg` is installed: looked up by its pip name in the installed-package
    list first (crtomo-tools, python-docx, scikit-learn ...), then by import name via `mapping`."""
    if str(pkg).strip().lower() == "ctypes":
        return True
    try:
        importlib.metadata.version(pkg)
        return True
    except Exception:
        pass
    try:
        return importlib.util.find_spec((mapping or {}).get(pkg, pkg)) is not None
    except Exception:
        return False
