"""
R Console Plugin - a persistent R session driven through pipes (no rpy2 needed).

* One R process stays open: variables, packages and models survive between commands.
* `samples` is the toolkit's Data Table and is refreshed whenever the table changed.
* Other parts of the toolkit can hand things over with app.send_to_r(...) (see send_to_r below).
"""
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import os
import subprocess
import sys
import threading
import queue

try:
    from engines.r_session import RSession, find_rscript, r_string
except Exception:                      # pragma: no cover
    RSession = None
    def find_rscript():
        return None
    def r_string(p):
        return '"' + str(p).replace("\\", "/") + '"'

PLUGIN_INFO = {
    'id': 'r_console',
    "name": "R Console",
    "field": "General",
    'category': 'console',
    'icon': '📊',
    'version': '2.0',
    'requires': ['R'],
    'description': 'Run R code on your toolkit data in one persistent session (requires R: Tools > Check dependencies can install it)'
}

try:
    from engines.text_box import fix_box as _fix_box
except Exception:                      # pragma: no cover - the box is only cosmetic
    def _fix_box(t):
        return t

NOT_INSTALLED = """
╔══════════════════════════════════════════════════════════╗
║                    R Not Installed                       ║
╠══════════════════════════════════════════════════════════╣
║                                                          ║
║  The R Console requires R to be installed on your        ║
║  system.                                                 ║
║                                                          ║
║  Easiest: Tools > Check dependencies...  (the toolkit    ║
║  can install R for you), then restart the toolkit.       ║
║                                                          ║
║  Or download R from: https://cran.r-project.org/         ║
║                                                          ║
╚══════════════════════════════════════════════════════════╝
"""


class RConsolePlugin:
    def __init__(self, main_app):
        self.app = main_app
        self.history = []
        self.history_index = -1
        self.rscript = find_rscript()
        self.has_r = bool(self.rscript) and RSession is not None
        self.r_version = self._get_r_version() if self.has_r else "Not installed"
        self.session = None
        self.transcript = []             # (text, is_error): survives the tab being rebuilt
        self.data_dirty = True
        self.busy = False
        self.last_plot = None
        self.output = None
        self.input = None
        self._events = queue.Queue()
        try:
            main_app.data_hub.register_observer(self)
        except Exception:
            pass

    # the data hub calls this on every change of the table
    def on_data_changed(self, event=None, *args):
        self.data_dirty = True

    def _get_r_version(self):
        try:
            r = subprocess.run([self.rscript, "--version"], capture_output=True, text=True, timeout=10)
            line = ((r.stdout or "") + (r.stderr or "")).strip().splitlines()
            return line[0].strip() if line else "R"
        except Exception:
            return "R"

    # ------------------------------------------------------------------ UI
    def _ui_alive(self):
        try:
            return self.output is not None and bool(self.output.winfo_exists())
        except Exception:
            return False

    def create_tab(self, parent):
        if not self.has_r and RSession is not None:       # R may have been installed since the toolkit started
            self.rscript = find_rscript()
            self.has_r = bool(self.rscript)
            if self.has_r:
                self.r_version = self._get_r_version()
        if not self.has_r:
            frame = ttk.Frame(parent)
            frame.pack(fill=tk.BOTH, expand=True)
            label = tk.Label(frame, text=_fix_box(NOT_INSTALLED), font=('Consolas', 10), justify=tk.LEFT,
                             bg='#1e1e1e', fg='#d4d4d4')
            label.pack(expand=True)
            ttk.Button(frame, text="Check dependencies...",
                       command=lambda: getattr(self.app, '_check_dependencies_now', lambda: None)()).pack(pady=10)
            return

        output_frame = ttk.Frame(parent)
        output_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        self.output = tk.Text(output_frame, bg='#1e1e1e', fg='#d4d4d4', font=('Consolas', 10), wrap=tk.WORD,
                              state=tk.DISABLED)
        self.output.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb = ttk.Scrollbar(output_frame, orient=tk.VERTICAL, command=self.output.yview)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        self.output.configure(yscrollcommand=sb.set)
        self.output.tag_config('error', foreground='#f48771')
        self.output.tag_config('note', foreground='#7fb2e5')

        self.status = ttk.Label(parent, text="")
        self.status.pack(fill=tk.X, padx=7)

        quick = ttk.Frame(parent)
        quick.pack(fill=tk.X, padx=5, pady=2)
        for text, code in (("Summary", "summary(samples)"), ("Head", "head(samples)"), ("Structure", "str(samples)"),
                           ("Columns", "names(samples)")):
            ttk.Button(quick, text=text, command=lambda c=code: self.execute(c)).pack(side=tk.LEFT, padx=2)

        pkg = ttk.Frame(parent)
        pkg.pack(fill=tk.X, padx=5, pady=2)
        ttk.Label(pkg, text="Install package:").pack(side=tk.LEFT, padx=2)
        self.pkg_var = tk.StringVar()
        ttk.Entry(pkg, textvariable=self.pkg_var, width=20).pack(side=tk.LEFT, padx=2)
        ttk.Button(pkg, text="Install", command=self._install_package).pack(side=tk.LEFT, padx=2)

        inp = ttk.Frame(parent)
        inp.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(inp, text="R>", font=('Consolas', 10, 'bold')).pack(side=tk.LEFT, padx=2)
        self.input = tk.Text(inp, height=3, bg='#2d2d2d', fg='#ffffff', font=('Consolas', 10),
                             insertbackground='white', wrap=tk.WORD)
        self.input.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        self.input.bind('<Return>', self._on_enter)
        self.input.bind('<Shift-Return>', self._insert_newline)
        self.input.bind('<Up>', self._history_up)
        self.input.bind('<Down>', self._history_down)
        self.input.bind('<Control-l>', self._clear_screen)

        bf = ttk.Frame(parent)
        bf.pack(fill=tk.X, padx=5, pady=5)
        for text, cmd in (("Run", self.execute), ("Stop", self.stop), ("Clear", self._clear_screen),
                          ("Refresh data", self.refresh_data), ("Restart R", self.restart),
                          ("Load file...", self.load_file_dialog), ("Open last plot", self.open_last_plot),
                          ("Help", self._show_help)):
            ttk.Button(bf, text=text, command=cmd).pack(side=tk.LEFT, padx=2)

        # replay what was printed before the tab was rebuilt, or the welcome text the first time
        if self.transcript:
            self.output.config(state=tk.NORMAL)
            for text, err in self.transcript:
                self.output.insert(tk.END, text, 'error' if err else ())
            self.output.see(tk.END)
            self.output.config(state=tk.DISABLED)
        else:
            self._print_welcome()
        self._set_status()
        self._poll_events()

    def _set_status(self, text=None):
        if not self._ui_alive():
            return
        if text is None:
            if self.busy:
                text = "R is working..."
            elif self.session is not None and self.session.alive:
                text = "R session running: variables stay between commands.  " + (
                    "Data table changed: it is reloaded before the next command." if self.data_dirty else
                    "`samples` is up to date.")
            else:
                text = "R session starts with your first command."
        try:
            self.status.config(text=text)
        except Exception:
            pass

    def _print_welcome(self):
        if not self.has_r:
            return
        welcome = f"""
╔══════════════════════════════════════════════════════════╗
║                      R Console                           ║
║              {self.r_version:<36} ║
╠══════════════════════════════════════════════════════════╣
║  One R session stays open: variables and models are      ║
║  kept between commands (Restart R starts afresh).        ║
║                                                          ║
║  Your Data Table is the data frame 'samples'. It is      ║
║  reloaded automatically when the table changes.          ║
║                                                          ║
║  Other tools can send you data and scripts (look for     ║
║  "Send to R" buttons and menu items); a script arrives   ║
║  in the input box for you to read before you run it.     ║
║                                                          ║
║  Examples:                                               ║
║    > summary(samples)                                    ║
║    > fit <- lm(Nb_ppm ~ Zr_ppm, data = samples)          ║
║    > summary(fit)                                        ║
║    > plot(fit)         (plots are saved as pictures)     ║
║                                                          ║
╚══════════════════════════════════════════════════════════╝
"""
        self._print_output(welcome)

    def _show_help(self):
        self._print_output("""
R CONSOLE HELP
===========================================================
 * One R session stays open, so  fit <- lm(...)  and then  summary(fit)  work as in RStudio.
 * samples            your Data Table (reloaded when it changes; Refresh data forces it)
 * Send to R          buttons and menu entries elsewhere in the toolkit hand data or scripts to this console
 * Plots              are saved as PNG files; the path is printed and "Open last plot" shows the newest
 * Stop               interrupts a running command (Windows: restarts R, variables are lost)
 * Restart R          a fresh session
 * Load file...       put an .R script in the input box, or read a .csv as a data frame
 * Install package    install.packages(...) from CRAN
 * Up / Down          command history      Shift+Enter  new line
""")

    # ------------------------------------------------------------------ output
    def _print_output(self, text, error=False):
        text = _fix_box(text)
        self.transcript.append((text, error))
        if len(self.transcript) > 2000:
            del self.transcript[:500]
        if not self._ui_alive():
            return
        self.output.config(state=tk.NORMAL)
        self.output.insert(tk.END, text, 'error' if error else ())
        self.output.see(tk.END)
        self.output.config(state=tk.DISABLED)

    # ------------------------------------------------------------------ session
    def _ensure_session(self):
        if self.session is None:
            self.session = RSession(self.rscript)
        return self.session

    def _data_rows(self):
        try:
            return self.app.data_hub.get_all()
        except Exception:
            return []

    def _work(self, jobs, label=""):
        """Run [(kind, payload)] one after another in a background thread. kinds: 'code', 'table'.
        Results come back through self._events so that Tk is only touched from the main thread."""
        if self.busy:
            self._print_output("R is still working on the previous command (press Stop to interrupt it).\n", True)
            return False
        self.busy = True
        self._set_status()
        session = self._ensure_session()

        def run():
            for kind, payload in jobs:
                if kind == "table":
                    rows, name = payload
                    if not rows:
                        self._events.put(("note", f"(the data table is empty, so no '{name}' data frame)\n"))
                        continue
                    text, ok, plots = session.load_table(rows, name)
                    self._events.put(("note", f"{name}: {len(rows)} rows loaded into R\n" if ok else text))
                    if name == "samples" and ok:
                        self.data_dirty = False
                else:
                    text, ok, plots = session.run(payload, timeout=self.timeout_s(payload))
                    self._events.put(("out", text, not ok or text.startswith("Error")))
                    for p in plots:
                        self._events.put(("plot", p))
            self._events.put(("done",))
        threading.Thread(target=run, daemon=True).start()
        self._poll_events()
        return True

    @staticmethod
    def timeout_s(code):
        return 900 if "install.packages" in code else 180

    def _poll_events(self):
        try:
            while True:
                ev = self._events.get_nowait()
                kind = ev[0]
                if kind == "out":
                    if ev[1].strip():
                        self._print_output(ev[1] if ev[1].endswith("\n") else ev[1] + "\n", ev[2])
                elif kind == "note":
                    self._print_output(ev[1])
                elif kind == "plot":
                    self.last_plot = ev[1]
                    self._print_output(f"[plot saved: {ev[1]}]  (Open last plot shows it)\n")
                elif kind == "done":
                    self.busy = False
                    self._set_status()
        except queue.Empty:
            pass
        if self.busy and self._ui_alive():
            try:
                self.output.after(150, self._poll_events)
            except Exception:
                pass

    def _jobs_for(self, code):
        jobs = []
        if self.data_dirty or self.session is None or not self.session.alive:
            jobs.append(("table", (self._data_rows(), "samples")))
        jobs.append(("code", code))
        return jobs

    def execute(self, code=None, event=None):
        if code is None:
            if self.input is None:
                return
            code = self.input.get("1.0", tk.END).strip()
        if not code:
            return
        self.history.append(code)
        self.history_index = len(self.history)
        self._print_output("R> " + code + "\n")
        if self.input is not None and self._ui_alive():
            self.input.delete("1.0", tk.END)
        self._work(self._jobs_for(code))

    def refresh_data(self):
        self._work([("table", (self._data_rows(), "samples"))])

    def restart(self):
        if self.busy:
            self.stop()
        if self.session is not None:
            self.session.close()
        self.session = None
        self.data_dirty = True
        self._print_output("[R session restarted: all variables were cleared]\n")
        self._set_status()

    def stop(self):
        if self.session is None or not self.busy:
            return
        res = self.session.interrupt()
        if res == "killed":
            self._print_output("[R was stopped; the session ended, variables are lost]\n", True)
            self.data_dirty = True

    def _install_package(self):
        pkg = self.pkg_var.get().strip()
        if pkg:
            self.execute(f'install.packages("{pkg}")')
            self.pkg_var.set("")

    def open_last_plot(self):
        if not self.last_plot or not os.path.exists(self.last_plot):
            self._print_output("No plot yet.\n", True)
            return
        try:
            if sys.platform.startswith("win"):
                os.startfile(self.last_plot)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", self.last_plot])
            else:
                subprocess.Popen(["xdg-open", self.last_plot])
        except Exception as e:
            self._print_output(f"Could not open the picture: {e}\n", True)

    # ------------------------------------------------------------------ hand-over from the rest of the toolkit
    def load_file_dialog(self):
        path = filedialog.askopenfilename(title="Load into R",
                                          filetypes=[("R scripts and tables", "*.R *.r *.csv *.tsv *.txt"), ("All files", "*.*")])
        if path:
            self.send_to_r(path=path)

    def send_to_r(self, code=None, rows=None, name="data", path=None, label="", run=False):
        """Hand something to the R Console and bring it to the front.
          rows  list of dicts -> becomes the data frame `name` in the R session
          code  R source      -> put in the input box (run=True runs it at once)
          path  an .R file    -> its text goes to the input box;  a .csv/.tsv -> read into `name`
        Returns True when the console took it."""
        if not self.has_r:
            return False
        self._show_console()
        jobs = []
        if rows is not None:
            jobs.append(("table", (rows, name)))
        if path:
            ext = os.path.splitext(path)[1].lower()
            if ext in (".csv", ".tsv", ".txt"):
                sep = "\t" if ext == ".tsv" else ","
                code = (code or "") + f'{name} <- read.csv({r_string(path)}, sep = "{sep}", stringsAsFactors = FALSE)\n'
                run = True
            else:
                try:
                    with open(path, encoding="utf-8", errors="replace") as fh:
                        code = fh.read()
                except Exception as e:
                    self._print_output(f"Could not read {path}: {e}\n", True)
                    return False
        if label:
            self._print_output(f"[from the toolkit: {label}]\n")
        if code and run:
            self._print_output("R> " + code.strip() + "\n")
            jobs.append(("code", code))
        elif code and self.input is not None and self._ui_alive():
            self.input.delete("1.0", tk.END)
            self.input.insert("1.0", code)
            self._print_output("[a script is waiting in the input box: read it, then press Run]\n")
        if jobs:
            self._work(jobs)
        return True

    def _show_console(self):
        """Bring the Console tab to the front with R selected."""
        center = getattr(self.app, 'center', None)
        if center is None:
            return
        try:
            center.notebook.select(center.console_tab)
            for name, icon, inst in center.console_plugins:
                if inst is self:
                    center.console_var.set(f"{icon} {name}")
                    if not self._ui_alive():
                        center._switch_console()
                    break
        except Exception as e:
            print(f"R console could not be shown: {e}")

    # ------------------------------------------------------------------ input handling
    def _on_enter(self, event):
        if not (event.state & 0x1):
            self.execute()
            return "break"
        return None

    def _insert_newline(self, event):
        self.input.insert(tk.INSERT, "\n")
        return "break"

    def _history_up(self, event):
        if self.history and self.history_index > 0:
            self.history_index -= 1
            self.input.delete("1.0", tk.END)
            self.input.insert("1.0", self.history[self.history_index])
        return "break"

    def _history_down(self, event):
        if self.history and self.history_index < len(self.history) - 1:
            self.history_index += 1
            self.input.delete("1.0", tk.END)
            self.input.insert("1.0", self.history[self.history_index])
        elif self.history_index == len(self.history) - 1:
            self.history_index = len(self.history)
            self.input.delete("1.0", tk.END)
        return "break"

    def _clear_screen(self, event=None):
        self.transcript.clear()
        if self._ui_alive():
            self.output.config(state=tk.NORMAL)
            self.output.delete("1.0", tk.END)
            self.output.config(state=tk.DISABLED)
        self._print_welcome()
        return "break"

    def close(self):
        if self.session is not None:
            self.session.close()


def register_plugin(main_app):
    """Register this plugin"""
    plugin = RConsolePlugin(main_app)
    # The rest of the toolkit finds R through these two names (see ui/r_bridge.py).
    main_app.r_console = plugin
    main_app.send_to_r = plugin.send_to_r
    if hasattr(main_app.center, 'add_console_plugin'):
        main_app.center.add_console_plugin(console_name="R", console_icon="📊", console_instance=plugin)
    return None  # Important! Return None so it doesn't go to Advanced menu
