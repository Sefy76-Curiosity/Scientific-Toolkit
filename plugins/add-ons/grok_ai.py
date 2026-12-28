"""
xAI Grok AI Assistant - UI Add-on
Powered by xAI's Grok models (OpenAI-compatible API)
Category: add-ons
"""
import tkinter as tk
from tkinter import ttk, messagebox
import threading
import json
import requests
from pathlib import Path

try:
    from engines.ai_common import SYSTEM_PROMPT, friendly_model
except Exception:                                   # engines package not importable: plain fallbacks
    SYSTEM_PROMPT = "You are a helpful assistant."
    friendly_model = lambda m: str(m)

# ────────────────────────────────────────────────
PLUGIN_INFO = {
    'id': 'grok_ai',
        "name": "Grok (xAI)",
    "field": "General",
    'category': 'add-ons',
    'icon': '🚀',
    'version': '2.5',
    'requires': ['requests'],
    'description': 'xAI Grok AI assistant (needs an xAI API key)'
}


# docs.grok.com quickstart (Dec 2026): base https://api.grok.com/v1, POST /responses with {"model", "input"}.
# The docs do not show a response body, so extract_text() tries the documented SDK field name first, then the
# usual nested layout, and otherwise shows the raw reply so nothing is silently lost.
API_URL = "https://api.grok.com/v1/responses"
DEFAULT_MODEL = "grok-4.7"
MODELS = ["grok-4.7"]
OLD_MODELS = {"grok-2-1212", "grok-2", "grok-beta"}


def extract_text(data):
    if isinstance(data, dict):
        if isinstance(data.get("output_text"), str) and data["output_text"].strip():
            return data["output_text"].strip()
        parts = []
        for item in data.get("output") or []:
            for c in (item.get("content") or []) if isinstance(item, dict) else []:
                if isinstance(c, dict) and isinstance(c.get("text"), str):
                    parts.append(c["text"])
        if parts:
            return "".join(parts).strip()
        try:
            return data["choices"][0]["message"]["content"].strip()      # OpenAI chat style, just in case
        except Exception:
            pass
    return "Grok replied in a format this plugin does not recognise:\n" + json.dumps(data)[:1500]


class GrokAIPlugin:
    def __init__(self, main_app):
        self.app = main_app
        self.name = "Grok (xAI)"
        self.version = "1.0"

        # Config
        self.config_file = Path("config/grok_ai_config.json")
        self.config = self.load_config()

        self.api_key = self.config.get("api_key", "")
        self.model = self.config.get("model", DEFAULT_MODEL)
        if self.model in OLD_MODELS:
            self.model = DEFAULT_MODEL
        self.temperature = self.config.get("temperature", 0.7)
        self.max_tokens = self.config.get("max_tokens", 8192)

    def load_config(self):
        try:
            if self.config_file.exists():
                with open(self.config_file, encoding="utf-8") as f:
                    return json.load(f)
        except Exception:
            pass
        return {}

    def save_config(self):
        self.config_file.parent.mkdir(parents=True, exist_ok=True)
        with open(self.config_file, 'w', encoding="utf-8") as f:
            json.dump(self.config, f, indent=4)

    # ────────────────────────────────────────────────
    # Main query method (used by AI tab)
    # ────────────────────────────────────────────────
    def query(self, user_prompt: str) -> str:
        if not self.api_key:
            return "Error: No Grok API key configured.\nGo to Grok Settings → Enter API key."

        full_prompt = SYSTEM_PROMPT + "\n\n" + user_prompt

        try:
            resp = requests.post(
                API_URL,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json"
                },
                json={"model": self.model, "input": full_prompt},
                timeout=90
            )
            resp.raise_for_status()
            return extract_text(resp.json())

        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 401:
                return "Error: Invalid or expired Grok API key."
            elif e.response.status_code == 429:
                return "Error: Rate limit reached. Please wait a moment."
            else:
                return f"HTTP {e.response.status_code}: {e.response.text[:300]}"
        except Exception as e:
            return f"Grok API error: {str(e)}"

    # ────────────────────────────────────────────────
    # Settings dialog (mirrors Gemini style)
    # ────────────────────────────────────────────────
    def show_settings(self):
        dialog = tk.Toplevel(self.app.root)
        dialog.title("Grok (xAI) Settings")
        dialog.geometry("570x520")
        dialog.transient(self.app.root)
        dialog.grab_set()

        main = ttk.Frame(dialog, padding=20)
        main.pack(fill=tk.BOTH, expand=True)

        ttk.Label(main, text="🚀 Grok (xAI) Configuration",
                 font=("Arial", 13, "bold")).pack(pady=(0, 15))

        # API Key
        ttk.Label(main, text="API Key", font=("Arial", 10, "bold")).pack(anchor="w")
        api_entry = ttk.Entry(main, width=60, show="*")
        api_entry.insert(0, self.api_key)
        api_entry.pack(fill=tk.X, pady=(2, 8))

        link = ttk.Label(main, text="🔗 Get API key → https://console.x.ai",
                        foreground="blue", cursor="hand2")
        link.pack(anchor="w")
        link.bind("<Button-1>", lambda e: webbrowser.open("https://console.x.ai"))

        # Model
        ttk.Label(main, text="Model", font=("Arial", 10, "bold")).pack(anchor="w", pady=(12, 2))
        model_var = tk.StringVar(value=self.model)
        models = list(MODELS)
        combo = ttk.Combobox(main, textvariable=model_var, values=models, state="normal")   # editable
        combo.pack(fill=tk.X, pady=(0, 12))

        # Temperature
        ttk.Label(main, text="Temperature", font=("Arial", 10, "bold")).pack(anchor="w")
        temp_var = tk.DoubleVar(value=self.temperature)
        ttk.Scale(main, from_=0.0, to=1.0, variable=temp_var, orient="horizontal").pack(fill=tk.X, pady=4)
        temp_lbl = ttk.Label(main, text=f"{temp_var.get():.1f}")
        temp_lbl.pack(anchor="w")
        def update_lbl(*_): temp_lbl.config(text=f"{temp_var.get():.1f}")
        temp_var.trace_add("write", update_lbl)

        # Max tokens
        ttk.Label(main, text="Max Tokens", font=("Arial", 10, "bold")).pack(anchor="w", pady=(12, 2))
        tokens_var = tk.IntVar(value=self.max_tokens)
        ttk.Spinbox(main, from_=512, to=32768, textvariable=tokens_var, width=15).pack(anchor="w")

        # Buttons
        btn_frame = ttk.Frame(main)
        btn_frame.pack(fill=tk.X, pady=25)

        def save():
            self.api_key = api_entry.get().strip()
            self.model = model_var.get().strip() or DEFAULT_MODEL
            self.temperature = temp_var.get()
            self.max_tokens = tokens_var.get()

            self.config.update({
                "api_key": self.api_key,
                "model": self.model,
                "temperature": self.temperature,
                "max_tokens": self.max_tokens
            })
            self.save_config()
            dialog.destroy()

            if hasattr(self.app, 'ai_status_var'):
                self.app.ai_status_var.set(f"Using Grok ({self.model})")

        ttk.Button(btn_frame, text="Save", command=save, width=12).pack(side="right", padx=5)
        ttk.Button(btn_frame, text="Cancel", command=dialog.destroy, width=12).pack(side="right", padx=5)


def register_plugin(main_app):
    """Called by your plugin loader"""
    return GrokAIPlugin(main_app)
