"""
ChatGPT AI Assistant - UI Add-on
Powered by OpenAI models
Category: add-ons (provides AI chat functionality)
"""

import tkinter as tk
from tkinter import ttk, messagebox
import json
import webbrowser
from pathlib import Path

try:
    from engines.ai_common import SYSTEM_PROMPT, friendly_model
except Exception:                                   # engines package not importable: plain fallbacks
    SYSTEM_PROMPT = "You are a helpful assistant."
    friendly_model = lambda m: str(m)

HAS_OPENAI = False
try:
    from openai import OpenAI
    HAS_OPENAI = True
except ImportError:
    pass


# developers.openai.com/api/docs/deprecations and .../models (checked 28 Dec 2026): gpt-4o, gpt-4o-mini, gpt-4.1 and
# gpt-4.1-mini shut down 14 Jan 2027 (replacement gpt-6-luna); gpt-3.5-turbo shut down 23 Oct 2026.
DEFAULT_MODEL = "gpt-6-luna"
OLD_MODELS = {"gpt-4o", "gpt-4o-mini", "gpt-4.1", "gpt-4.1-mini", "gpt-3.5-turbo"}

PLUGIN_INFO = {
    "id": "chatgpt_ai",
    "name": "ChatGPT",
    "field": "General",
    "category": "add-ons",
    "icon": "🤖",
    'version': '2.5',
    "requires": ["openai"],
    "description": "ChatGPT AI assistant (requires OpenAI API key)"
}


class ChatGPTAIPlugin:
    def __init__(self, main_app):
        self.app = main_app
        self.name = "ChatGPT"
        self.version = "1.0"

        self.config_file = Path("config/chatgpt_ai_config.json")
        self.config = self.load_config()

        self.api_key = self.config.get("api_key", "")
        self.model = self.config.get("model", DEFAULT_MODEL)
        if self.model in OLD_MODELS:
            self.model = DEFAULT_MODEL
        self.temperature = self.config.get("temperature", 0.7)
        self.max_tokens = self.config.get("max_tokens", 2048)

    # --------------------------------------------------
    # Config
    # --------------------------------------------------

    def load_config(self):
        try:
            if self.config_file.exists():
                with open(self.config_file) as f:
                    return json.load(f)
        except Exception:
            pass
        return {}

    def save_config(self):
        self.config_file.parent.mkdir(parents=True, exist_ok=True)
        with open(self.config_file, "w") as f:
            json.dump(self.config, f, indent=4)

    # --------------------------------------------------
    # Core Query
    # --------------------------------------------------

    def query(self, prompt):
        if not HAS_OPENAI:
            return "Error: openai package not installed.\nRun: pip install openai"

        if not self.api_key:
            return "Error: API Key missing. Go to ChatGPT Settings."

        try:
            client = OpenAI(api_key=self.api_key)

            kwargs = dict(
                model=self.model,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": prompt}
                ],
                max_completion_tokens=self.max_tokens      # max_tokens is the older name; OpenAI's reference uses this one
            )
            try:
                response = client.chat.completions.create(temperature=self.temperature, **kwargs)
            except Exception as first:
                # reasoning models may not accept a temperature setting: ask again without it
                if "temperature" not in str(first).lower():
                    raise
                response = client.chat.completions.create(**kwargs)

            return (response.choices[0].message.content or "").strip() or "(empty answer)"

        except Exception as e:
            msg = str(e)
            if "model" in msg.lower() and ("not found" in msg.lower() or "does not exist" in msg.lower() or "404" in msg):
                return (f"ChatGPT Error: model '{self.model}' was not found for this account. Choose one in Settings "
                        f"(Test API Key fills the list from your account). Models: "
                        f"https://developers.openai.com/api/docs/models\n\n{msg}")
            return f"ChatGPT Error: {msg}"

    # --------------------------------------------------
    # Settings UI
    # --------------------------------------------------

    def show_settings(self):
        dialog = tk.Toplevel(self.app.root)
        dialog.title("ChatGPT Setup")
        dialog.geometry("550x520")
        dialog.transient(self.app.root)
        dialog.grab_set()

        main = ttk.Frame(dialog, padding=20)
        main.pack(fill=tk.BOTH, expand=True)

        ttk.Label(
            main,
            text="ChatGPT Configuration",
            font=("Arial", 12, "bold")
        ).pack(pady=(0, 10))

        if not HAS_OPENAI:
            warn = tk.Frame(main, bg="#fff3cd")
            warn.pack(fill=tk.X, pady=5)
            tk.Label(
                warn,
                text="⚠️ openai not installed\nRun: pip install openai",
                bg="#fff3cd",
                fg="#856404",
                font=("Arial", 9)
            ).pack(pady=8)

        # API Key
        ttk.Label(main, text="API Key:", font=("Arial", 10, "bold")).pack(anchor=tk.W)
        api_entry = ttk.Entry(main, show="*")
        api_entry.insert(0, self.api_key)
        api_entry.pack(fill=tk.X, pady=(0, 5))

        link = ttk.Label(
            main,
            text="🔗 Get API Key from OpenAI",
            foreground="blue",
            cursor="hand2"
        )
        link.pack(anchor=tk.W, pady=(0, 15))
        link.bind("<Button-1>", lambda e: webbrowser.open("https://platform.openai.com/api-keys"))

        # Model
        ttk.Label(main, text="Model:", font=("Arial", 10, "bold")).pack(anchor=tk.W)
        model_var = tk.StringVar(value=self.model)
        models = [
            "gpt-6-luna",
            "gpt-6.1-terra",
            "gpt-6.2-sol",
            "gpt-6.3-astra"
        ]
        model_combo = ttk.Combobox(
            main,
            textvariable=model_var,
            values=models,
            state="normal"          # editable: a model ID can be typed
        )
        model_combo.pack(fill=tk.X, pady=(0, 15))

        # Temperature
        ttk.Label(main, text="Temperature:", font=("Arial", 10, "bold")).pack(anchor=tk.W)
        temp_var = tk.DoubleVar(value=self.temperature)
        ttk.Scale(main, from_=0.0, to=1.0, variable=temp_var).pack(fill=tk.X)

        # Max Tokens
        ttk.Label(main, text="Max Tokens:", font=("Arial", 10, "bold")).pack(anchor=tk.W, pady=(10, 2))
        tokens_var = tk.IntVar(value=self.max_tokens)
        ttk.Spinbox(main, from_=100, to=8192, textvariable=tokens_var).pack(anchor=tk.W)

        # Test
        def test_key():
            try:
                client = OpenAI(api_key=api_entry.get().strip())
                ids = sorted(m.id for m in client.models.list())
                if ids:
                    model_combo["values"] = ids          # the models this account can use
                messagebox.showinfo("Success", f"✅ API key is valid ({len(ids)} models available to this key; "
                                               "the model list above now shows them)")
            except Exception as e:
                messagebox.showerror("Error", str(e))

        ttk.Button(main, text="Test API Key", command=test_key).pack(pady=10)

        # Save / Cancel
        btns = ttk.Frame(main)
        btns.pack(fill=tk.X, pady=20)

        def save():
            self.api_key = api_entry.get().strip()
            self.model = model_var.get().strip() or self.model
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

        ttk.Button(btns, text="Save", command=save).pack(side=tk.RIGHT, padx=5)
        ttk.Button(btns, text="Cancel", command=dialog.destroy).pack(side=tk.RIGHT)

    # --------------------------------------------------
    # Status
    # --------------------------------------------------

    def get_status(self):
        if not HAS_OPENAI:
            return "🤖 ChatGPT (needs: pip install openai)"
        if not self.api_key:
            return "🤖 ChatGPT (needs API key)"
        return f"🤖 ChatGPT ({self.model})"


def register_plugin(main_app):
    return ChatGPTAIPlugin(main_app)
