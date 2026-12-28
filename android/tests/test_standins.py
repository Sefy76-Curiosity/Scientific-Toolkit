"""The stand-ins must never answer a question by themselves. python test_standins.py"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app/src/main/python"))
from phone import dialogs, standins  # noqa: E402

standins.install()
import tkinter as tk  # noqa: E402
import tkinter.messagebox as direct  # noqa: E402
from tkinter import filedialog, messagebox, ttk  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg  # noqa: E402

fails = []


def check(label, ok):
    print(("ok   " if ok else "FAIL ") + label)
    fails.extend([] if ok else [label])


check("both ways to import messagebox give the real one", messagebox is direct and messagebox.askyesno is dialogs.askyesno)
check("without a person to ask, the answer is no", messagebox.askyesno("t", "m") is False and messagebox.askokcancel("t", "m") is False
      and messagebox.askyesnocancel("t", "m") is None and messagebox.askquestion("t", "m") == "no")
check("file pickers answer like Cancel", filedialog.askopenfilename() == "" and filedialog.askopenfilenames() == ())


class Bridge:
    told = []

    def ask(self, title, text, options, cancel):
        return 0

    def notify(self, text):
        self.told.append(text)


dialogs.bridge = Bridge()
check("a person's yes arrives", messagebox.askyesno("t", "m") is True)
messagebox.showerror("Error", "why it failed")
check("an error message is shown", Bridge.told == ["why it failed"])
v = tk.BooleanVar(value=False)
v.set(True)
check("variables hold their value", v.get() is True and tk.StringVar().get() == "" and issubclass(tk.TclError, Exception))


class Panel(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent)
        self.pack()


check("widgets can be base classes, figures accept every call", Panel(None) is not None and plt.subplots(2, 1) is not None and FigureCanvasTkAgg(None) is not None)
print(f"{len(fails)} failed")
sys.exit(1 if fails else 0)
