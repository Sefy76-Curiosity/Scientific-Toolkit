"""How the rest of the toolkit talks to the R Console.

The R Console add-on, when it is enabled and R is installed, puts `send_to_r` on the main app. Everything else goes
through these helpers, so a plugin needs no knowledge of the console:

    r_bridge.send(app, rows=my_rows, name="results", code=my_script, label="Zooarchaeology suite")
    r_bridge.offer(app, "Open this script in the R Console now?", code=script, rows=rows, name="data")
    r_bridge.add_button(parent_frame, app, lambda: dict(rows=..., code=...), text="Send to R")
"""
from tkinter import messagebox, ttk


def available(app):
    """True when the R Console is enabled and R was found."""
    c = getattr(app, "r_console", None)
    enabled = getattr(app, "enabled_plugins", None)
    if isinstance(enabled, dict) and not enabled.get("r_console", True):
        return False                                   # switched off in the Plugin Manager
    return bool(c is not None and getattr(c, "has_r", False) and callable(getattr(app, "send_to_r", None)))


def _why_not(app):
    if getattr(app, "r_console", None) is None:
        return ("The R Console add-on is not enabled.\n\nTurn it on in Tools > Plugin Manager (add-ons), then try again.")
    return ("R is not installed on this computer.\n\nTools > Check dependencies... can install it for you; "
            "then restart the toolkit.")


def send(app, parent=None, **kw):
    """Hand rows / code / a file path to the R Console. Explains what is missing when it cannot."""
    if not available(app):
        messagebox.showinfo("R Console", _why_not(app), parent=parent)
        return False
    return bool(app.send_to_r(**kw))


def offer(app, question, parent=None, **kw):
    """After an export: if the R Console is there, ask whether to open the result in it. Silent when it is not."""
    if not available(app):
        return False
    if messagebox.askyesno("R Console", question, parent=parent):
        return bool(app.send_to_r(**kw))
    return False


def add_button(parent, app, payload, text="Send to R", **pack):
    """A button that calls payload() -> dict(rows=..., code=..., name=..., label=...) and sends it to R.
    Returns None and adds nothing unless the R Console is enabled and R is installed."""
    if not available(app):
        return None
    def go():
        try:
            kw = payload()
        except Exception as e:
            messagebox.showerror("Send to R", str(e), parent=parent)
            return
        if kw:
            send(app, parent=parent, **kw)
    b = ttk.Button(parent, text=text, command=go)
    b.pack(**(pack or dict(side="left", padx=2)))
    return b
