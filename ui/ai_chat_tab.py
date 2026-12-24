"""Chat panel for the AI assistant plugins (Claude, ChatGPT, Gemini, Grok, DeepSeek, Copilot, Ollama).

Those plugins only provide `query(prompt) -> str` and `show_settings()`. This panel gives them the conversation view,
input box, Send/Clear/Settings buttons and an optional 'include my data' switch, so the AI Assistant tab is not empty.
The request runs in a worker thread; the answer is picked up on the Tk thread.
"""
import queue
import threading
import tkinter as tk
from tkinter import ttk

try:
    from engines.ai_common import build_prompt, data_context, looks_like_error, toolkit_context, DATA_LEVELS
except Exception:                                      # pragma: no cover - engines package missing
    build_prompt = lambda q, history=None, context=None, toolkit=None: q
    data_context = lambda app, level="selected": ""
    toolkit_context = lambda app: ""
    DATA_LEVELS = [("selected", "Selected rows")]
    looks_like_error = lambda t: str(t).startswith("Error")


class AIChatTab:
    HISTORY_TURNS = 3

    def __init__(self, plugin, app):
        self.plugin, self.app = plugin, app
        self._q = queue.Queue()
        self._busy = False
        self._history = []
        self._alive = True

    # ------------------------------------------------------------------ UI
    def build(self, parent):
        self.frame = ttk.Frame(parent)
        self.frame.pack(fill=tk.BOTH, expand=True)
        self.frame.bind("<Destroy>", lambda e: setattr(self, "_alive", e.widget is not self.frame and self._alive))

        top = ttk.Frame(self.frame)
        top.pack(fill=tk.X, padx=6, pady=(6, 2))
        self.status = ttk.Label(top, text="")
        self.status.pack(side=tk.LEFT)
        ttk.Button(top, text="⚙ Settings", command=self._settings).pack(side=tk.RIGHT, padx=2)
        ttk.Button(top, text="Clear", command=self._clear).pack(side=tk.RIGHT, padx=2)

        opts = ttk.Frame(self.frame)
        opts.pack(fill=tk.X, padx=6)
        self.include_toolkit = tk.BooleanVar(value=True)
        ttk.Checkbutton(opts, text="Include Toolkit knowledge (what it is, its panels, schemes and suites - no data)",
                        variable=self.include_toolkit).pack(side=tk.LEFT)
        self.keep_history = tk.BooleanVar(value=True)
        ttk.Checkbutton(opts, text="Remember the last few turns", variable=self.keep_history).pack(side=tk.LEFT, padx=12)
        opts2 = ttk.Frame(self.frame)
        opts2.pack(fill=tk.X, padx=6, pady=(2, 0))
        self.include_data = tk.BooleanVar(value=False)
        ttk.Checkbutton(opts2, text="Include my data:", variable=self.include_data).pack(side=tk.LEFT)
        self._levels = {label: key for key, label in DATA_LEVELS}
        self.data_level = tk.StringVar(value=DATA_LEVELS[1][1] if len(DATA_LEVELS) > 1 else DATA_LEVELS[0][1])
        ttk.Combobox(opts2, textvariable=self.data_level, values=[l for _, l in DATA_LEVELS], state="readonly",
                     width=62).pack(side=tk.LEFT, padx=6)
        ttk.Button(opts2, text="What will be sent?", command=self._preview_sent).pack(side=tk.LEFT)

        mid = ttk.Frame(self.frame)
        mid.pack(fill=tk.BOTH, expand=True, padx=6, pady=4)
        self.out = tk.Text(mid, wrap="word", state="disabled", height=10, borderwidth=1, relief="flat")
        sb = ttk.Scrollbar(mid, orient="vertical", command=self.out.yview)
        self.out.configure(yscrollcommand=sb.set)
        self.out.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        self.out.tag_configure("you", font=("TkDefaultFont", 10, "bold"))
        self.out.tag_configure("ai", lmargin1=6, lmargin2=6)
        self.out.tag_configure("system", foreground="#888888", font=("TkDefaultFont", 9, "italic"))
        self.out.tag_configure("error", foreground="#e74c3c")

        bottom = ttk.Frame(self.frame)
        bottom.pack(fill=tk.X, padx=6, pady=(0, 6))
        self.entry = tk.Text(bottom, height=4, wrap="word", borderwidth=1)
        self.entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.entry.bind("<Control-Return>", lambda e: (self.send(), "break")[1])
        self.send_btn = ttk.Button(bottom, text="Send\n(Ctrl+Enter)", command=self.send)
        self.send_btn.pack(side=tk.LEFT, padx=(6, 0), fill=tk.Y)

        self._refresh_status()
        self._say("Each answer comes from the provider you configured; nothing is sent until you press Send. "
                  "Check important results yourself.", "system")
        self.entry.focus_set()
        self.frame.after(100, self._poll)
        return self.frame

    # ------------------------------------------------------------------ helpers
    def _refresh_status(self):
        try:
            text = self.plugin.get_status() if hasattr(self.plugin, "get_status") else getattr(self.plugin, "name", "AI")
        except Exception:
            text = getattr(self.plugin, "name", "AI")
        self.status.config(text=text)

    def _say(self, text, tag):
        self.out.configure(state="normal")
        self.out.insert(tk.END, text + "\n\n", tag)
        self.out.configure(state="disabled")
        self.out.see(tk.END)

    def _clear(self):
        self._history.clear()
        self.out.configure(state="normal")
        self.out.delete("1.0", tk.END)
        self.out.configure(state="disabled")

    def _settings(self):
        try:
            self.plugin.show_settings()
            self.frame.after(500, self._refresh_status)
        except Exception as e:
            self._say(f"Could not open the settings: {e}", "error")

    def _contexts(self):
        """(data text, toolkit text) for the ticked boxes - the same text 'What will be sent?' shows."""
        ctx = tk_ctx = None
        if self.include_data.get():
            try:
                ctx = data_context(self.app, level=self._levels.get(self.data_level.get(), "summary"))
            except Exception as e:
                self._say(f"Could not read the data ({e}); sending the question without it.", "system")
        if self.include_toolkit.get():
            try:
                tk_ctx = toolkit_context(self.app)
            except Exception as e:
                self._say(f"Could not read the toolkit state ({e}); sending the question without it.", "system")
        return ctx, tk_ctx

    def _preview_sent(self):
        ctx, tk_ctx = self._contexts()
        text = build_prompt("(your question goes here)", None, ctx, tk_ctx)
        win = tk.Toplevel(self.frame)
        win.title("What will be sent with your question")
        ttk.Label(win, text=f"{len(text):,} characters go to the provider you configured when you press Send. "
                            "Nothing else from the toolkit is sent.", wraplength=620).pack(anchor="w", padx=8, pady=6)
        box = tk.Text(win, width=90, height=26, wrap="word")
        box.pack(fill=tk.BOTH, expand=True, padx=8)
        box.insert("1.0", text); box.configure(state="disabled")
        ttk.Button(win, text="Close", command=win.destroy).pack(pady=6)

    # ------------------------------------------------------------------ send / receive
    def send(self):
        if self._busy:
            return
        question = self.entry.get("1.0", tk.END).strip()
        if not question:
            return
        self.entry.delete("1.0", tk.END)
        self._say("You: " + question, "you")
        ctx, tk_ctx = self._contexts()
        hist = self._history[-self.HISTORY_TURNS:] if self.keep_history.get() else None
        prompt = build_prompt(question, hist, ctx, tk_ctx)
        self._busy = True
        self.send_btn.state(["disabled"])
        self._say("⏳ Waiting for the answer…", "system")

        def work():
            try:
                ans = self.plugin.query(prompt)
            except Exception as e:                     # a plugin must never take the app down
                ans = f"Error: {e}"
            self._q.put((question, ans))
        threading.Thread(target=work, daemon=True).start()

    def _poll(self):
        if not self._alive:
            return
        try:
            while True:
                question, ans = self._q.get_nowait()
                self._busy = False
                self.send_btn.state(["!disabled"])
                ans = "" if ans is None else str(ans).strip() or "(empty answer)"
                bad = looks_like_error(ans)
                self._say(("" if bad else "Assistant: ") + ans, "error" if bad else "ai")
                if not bad:
                    self._history.append((question, ans))
        except queue.Empty:
            pass
        except tk.TclError:
            return                                    # the tab was closed
        try:
            self.frame.after(100, self._poll)
        except tk.TclError:
            pass
