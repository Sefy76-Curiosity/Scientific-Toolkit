"""
Free Cloud AI - UI Add-on
Chat with free-tier hosted models through OpenRouter (":free" models) or NVIDIA's hosted API (build.nvidia.com).
You bring your own free key; the toolkit never ships one.

What the providers say (checked Dec 2026, they can change):
  * OpenRouter: POST https://openrouter.ai/api/v1/chat/completions, Bearer key, free models have low limits
    (50 requests/day; 1000/day once you hold at least 10 credits) and are "not suitable for production use".
  * NVIDIA: POST https://integrate.api.nvidia.com/v1/chat/completions, trial service, per-model rate limits
    that NVIDIA does not publish (users report about 40 requests/minute).
Only your question (plus, in the chat tab, what you tick) leaves your computer. Do not send unpublished or sensitive data.
Category: add-ons
"""
import json
import queue
import threading
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import messagebox, ttk

try:
    from engines.ai_common import SYSTEM_PROMPT
except Exception:                                   # keep working if the helper module is missing
    SYSTEM_PROMPT = "You are a helpful assistant."

try:
    import requests
    HAS_REQUESTS = True
except ImportError:
    requests = None
    HAS_REQUESTS = False

PLUGIN_INFO = {
    'id': 'free_cloud_ai',
    'name': 'Free Cloud AI (OpenRouter / NVIDIA)',
    'field': 'General',
    'category': 'add-ons',
    'icon': '☁️',
    'version': '1.0',
    'requires': ['requests'],
    'description': 'Free-tier hosted AI assistant: bring your own free OpenRouter or NVIDIA key (limits apply)',
}

PROVIDERS = {
    "OpenRouter (free models)": {
        "base": "https://openrouter.ai/api/v1",
        "models": "/models",
        "chat": "/chat/completions",
        "key_url": "https://openrouter.ai",
        "docs": "https://openrouter.ai/docs/faq",
        "tokens_field": "max_completion_tokens",    # max_tokens is marked deprecated in OpenRouter's reference
        "temp_max": 2.0,
        "token_cap": 8192,
        "default_model": "",                         # free model names change; picked from the live list
        "static_models": [],
        "free_only": True,
        "limits": "Free models: 50 requests/day, or 1000/day once you hold 10+ credits (OpenRouter FAQ).",
    },
    "NVIDIA (build.nvidia.com trial)": {
        "base": "https://integrate.api.nvidia.com/v1",
        "models": "/models",
        "chat": "/chat/completions",
        "key_url": "https://build.nvidia.com",
        "docs": "https://docs.api.nvidia.com/nim/reference/llm-apis",
        "tokens_field": "max_tokens",
        "temp_max": 1.0,                             # NVIDIA documents 0 to 1
        "token_cap": 4096,                           # NVIDIA documents 1 to 4096
        "default_model": "meta/llama-3.3-70b-instruct",
        "static_models": ["meta/llama-3.3-70b-instruct", "meta/llama-3.1-8b-instruct", "openai/gpt-oss-20b",
                          "qwen/qwen3-next-80b-a3b-instruct", "deepseek-ai/deepseek-v4-flash"],
        "free_only": False,
        "limits": "Trial service: rate limits per model, not published (users report about 40 requests/minute).",
    },
}
DEFAULT_PROVIDER = "OpenRouter (free models)"


def parse_models(payload, free_only=False):
    """Model ids from an OpenAI-style /models reply: {"data": [{"id": ..., "pricing": {...}}]}."""
    ids = []
    try:
        for m in payload.get("data", []):
            mid = m.get("id") if isinstance(m, dict) else None
            if not mid:
                continue
            if free_only:
                pr = m.get("pricing") or {}
                zero = pr and all(str(pr.get(k, "1")) in ("0", "0.0", "0.00") for k in ("prompt", "completion"))
                if not (str(mid).endswith(":free") or zero):
                    continue
            ids.append((mid, int(m.get("context_length") or 0)))
    except Exception:
        return []
    return ids


def extract_reply(data):
    """Reply text from an OpenAI-style chat reply; a provider error body becomes a readable message."""
    if isinstance(data, dict):
        err = data.get("error")
        if err:
            msg = err.get("message") if isinstance(err, dict) else str(err)
            return "Error: " + str(msg or err)
        try:
            txt = data["choices"][0]["message"]["content"]
            if isinstance(txt, list):                         # content parts
                txt = "".join(p.get("text", "") for p in txt if isinstance(p, dict))
            return (txt or "").strip() or "(empty answer)"
        except Exception:
            pass
    return "Error: unexpected reply from the provider: " + json.dumps(data)[:400]


class FreeCloudAIPlugin:
    def __init__(self, main_app):
        self.app = main_app
        self.name = PLUGIN_INFO['name']
        self.version = PLUGIN_INFO['version']
        self.config_file = Path("config/free_cloud_ai_config.json")
        self.config = self._load()
        self.provider = self.config.get("provider", DEFAULT_PROVIDER)
        if self.provider not in PROVIDERS:
            self.provider = DEFAULT_PROVIDER
        self.temperature = float(self.config.get("temperature", 0.7))
        self.max_tokens = int(self.config.get("max_tokens", 2048))
        self._model_cache = {}

    # ------------------------------------------------------------------ config (per provider)
    def _load(self):
        try:
            if self.config_file.exists():
                return json.loads(self.config_file.read_text(encoding="utf-8"))
        except Exception:
            pass
        return {}

    def _save(self):
        self.config_file.parent.mkdir(parents=True, exist_ok=True)
        self.config_file.write_text(json.dumps(self.config, indent=2), encoding="utf-8")

    def _prov(self, provider=None):
        return PROVIDERS[provider or self.provider]

    @property
    def api_key(self):
        return (self.config.get("keys") or {}).get(self.provider, "")

    @property
    def model(self):
        return (self.config.get("models") or {}).get(self.provider) or self._prov()["default_model"]

    # ------------------------------------------------------------------ network
    def _headers(self, key=None):
        return {"Authorization": f"Bearer {key or self.api_key}", "Content-Type": "application/json"}

    def fetch_models(self, provider=None, key=None):
        """Live model list for the provider (free ones only for OpenRouter). Falls back to the built-in list."""
        p = self._prov(provider)
        name = provider or self.provider
        if not HAS_REQUESTS:
            return list(p["static_models"])
        try:
            r = requests.get(p["base"] + p["models"], headers=self._headers(key), timeout=20)
            if r.status_code == 200:
                found = parse_models(r.json(), p["free_only"])
                found.sort(key=lambda t: (-t[1], t[0]))     # biggest context window first
                ids = [i for i, _ in found]
                if ids:
                    self._model_cache[name] = ids
                    return ids
        except Exception:
            pass
        return list(p["static_models"])

    def query(self, prompt):
        if not HAS_REQUESTS:
            return "Error: 'requests' is not installed. Run: pip install requests"
        if not self.api_key:
            return ("Error: no API key yet. Open ⚙ Settings, pick OpenRouter or NVIDIA and paste your own free key "
                    f"(get one at {self._prov()['key_url']}).")
        p = self._prov()
        model = self.model
        if not model:                                        # OpenRouter: choose from the live free list
            models = self._model_cache.get(self.provider) or self.fetch_models()
            if not models:
                return "Error: could not load the list of free models. Check your key and connection, or type a model ID in Settings."
            model = models[0]
        body = {
            "model": model,
            "messages": [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": prompt}],
            "temperature": min(max(self.temperature, 0.0), p["temp_max"]),
            p["tokens_field"]: max(16, min(self.max_tokens, p["token_cap"])),
        }
        try:
            r = requests.post(p["base"] + p["chat"], headers=self._headers(), json=body, timeout=120)
        except Exception as e:
            return f"Error: could not reach {self.provider}: {e}"
        try:
            data = r.json()
        except Exception:
            data = {"error": {"message": (r.text or "")[:300]}}
        if r.status_code == 401:
            return f"Error: {self.provider} rejected the key (401). Check it in Settings."
        if r.status_code == 402:
            return f"Error: {self.provider} says payment or credits are required for this model (402). Pick another model."
        if r.status_code == 429:
            return (f"Error: rate limit reached on {self.provider} (429). {p['limits']} Wait, or try another model or provider.")
        if r.status_code == 202:
            return f"Error: {self.provider} accepted the request but the result is still pending (202). Try again in a moment."
        if r.status_code >= 400:
            msg = extract_reply(data)
            return f"Error {r.status_code} from {self.provider}: {msg.replace('Error: ', '', 1)}"
        return extract_reply(data)

    # ------------------------------------------------------------------ settings window
    def show_settings(self):
        dlg = tk.Toplevel(self.app.root)
        dlg.title("☁️ Free Cloud AI - Settings")
        dlg.geometry("620x540")
        dlg.transient(self.app.root)
        dlg.grab_set()
        main = ttk.Frame(dlg, padding=16)
        main.pack(fill=tk.BOTH, expand=True)

        ttk.Label(main, text="Free Cloud AI", font=("Arial", 12, "bold")).pack(anchor=tk.W)
        ttk.Label(main, wraplength=570, justify=tk.LEFT,
                  text="Use a free hosted model with your own free key. Free tiers have limits and the providers can "
                       "change them. Your question is sent to the provider you choose: do not send unpublished or "
                       "sensitive data.").pack(anchor=tk.W, pady=(2, 10))

        prov_var = tk.StringVar(value=self.provider)
        ttk.Label(main, text="Provider:", font=("Arial", 10, "bold")).pack(anchor=tk.W)
        prov_box = ttk.Combobox(main, textvariable=prov_var, values=list(PROVIDERS), state="readonly")
        prov_box.pack(fill=tk.X, pady=(0, 8))

        info = ttk.Label(main, wraplength=570, justify=tk.LEFT)
        info.pack(anchor=tk.W, pady=(0, 6))
        link = ttk.Label(main, text="", foreground="#3b82f6", cursor="hand2")
        link.pack(anchor=tk.W, pady=(0, 8))

        ttk.Label(main, text="API key (yours, free to create):", font=("Arial", 10, "bold")).pack(anchor=tk.W)
        key_var = tk.StringVar()
        key_entry = ttk.Entry(main, textvariable=key_var, show="•")
        key_entry.pack(fill=tk.X)
        show_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(main, text="Show key", variable=show_var,
                        command=lambda: key_entry.config(show="" if show_var.get() else "•")).pack(anchor=tk.W)
        ttk.Label(main, wraplength=570, justify=tk.LEFT, font=("Arial", 8),
                  text="Stored on this computer in config/free_cloud_ai_config.json (plain text, like the other AI "
                       "plugins). Never share that file.").pack(anchor=tk.W, pady=(0, 8))

        ttk.Label(main, text="Model (type any ID, or press Refresh):", font=("Arial", 10, "bold")).pack(anchor=tk.W)
        model_var = tk.StringVar()
        model_box = ttk.Combobox(main, textvariable=model_var, state="normal")
        model_box.pack(fill=tk.X)
        status = ttk.Label(main, text="", wraplength=570, justify=tk.LEFT, font=("Arial", 8))

        def current():
            return prov_var.get()

        def load_fields(*_):
            name = current()
            p = PROVIDERS[name]
            info.config(text=p["limits"])
            link.config(text=f"Get a free key: {p['key_url']}  (sign in, then open the API keys section)")
            link.bind("<Button-1>", lambda e, u=p["key_url"]: webbrowser.open(u))
            key_var.set((self.config.get("keys") or {}).get(name, ""))
            model_var.set((self.config.get("models") or {}).get(name) or p["default_model"])
            model_box["values"] = self._model_cache.get(name) or p["static_models"]
            status.config(text="" if p["default_model"] else
                          "Free model names change often: press Refresh models to list the current free ones "
                          "(or leave blank and the largest free model is used).")

        results = queue.Queue()          # worker threads never call Tk; the dialog polls this

        def poll():
            if not dlg.winfo_exists():
                return
            while not results.empty():
                callback, value = results.get()
                callback(value)
            dlg.after(100, poll)
        poll()

        def refresh():
            name = current()
            status.config(text="Loading the model list...")
            dlg.update_idletasks()

            key = key_var.get().strip() or None

            def work():
                results.put((done, self.fetch_models(name, key)))

            def done(ids):
                try:
                    model_box["values"] = ids
                    status.config(text=f"{len(ids)} models found." if ids else "No models found; type a model ID.")
                except tk.TclError:
                    pass
            threading.Thread(target=work, daemon=True).start()

        def test():
            key = key_var.get().strip()
            if not key:
                messagebox.showwarning("Free Cloud AI", "Paste your key first.", parent=dlg)
                return
            old = (self.provider, dict(self.config.get("keys") or {}), dict(self.config.get("models") or {}))
            self.provider = current()
            self.config.setdefault("keys", {})[self.provider] = key
            self.config.setdefault("models", {})[self.provider] = model_var.get().strip()
            status.config(text="Testing...")
            dlg.update_idletasks()

            def work():
                ans = self.query("Reply with the single word: ready")
                self.provider = old[0]          # restore here: the dialog may be closed before the reply
                self.config["keys"], self.config["models"] = old[1], old[2]
                results.put((done, ans))

            def done(ans):
                try:
                    ok = not ans.startswith("Error")
                    status.config(text=("✅ Works: " + ans[:80]) if ok else ans[:300])
                except tk.TclError:
                    pass
            threading.Thread(target=work, daemon=True).start()

        def save():
            name = current()
            self.provider = name
            self.config["provider"] = name
            self.config.setdefault("keys", {})[name] = key_var.get().strip()
            self.config.setdefault("models", {})[name] = model_var.get().strip()
            self.config["temperature"] = self.temperature
            self.config["max_tokens"] = self.max_tokens
            try:
                self._save()
            except Exception as e:
                messagebox.showerror("Free Cloud AI", f"Could not save: {e}", parent=dlg)
                return
            dlg.destroy()

        prov_box.bind("<<ComboboxSelected>>", load_fields)
        load_fields()
        row = ttk.Frame(main)
        row.pack(fill=tk.X, pady=8)
        ttk.Button(row, text="Refresh models", command=refresh).pack(side=tk.LEFT)
        ttk.Button(row, text="Test key", command=test).pack(side=tk.LEFT, padx=6)
        status.pack(anchor=tk.W, fill=tk.X)
        bottom = ttk.Frame(main)
        bottom.pack(fill=tk.X, side=tk.BOTTOM, pady=(10, 0))
        ttk.Button(bottom, text="Save", command=save).pack(side=tk.RIGHT)
        ttk.Button(bottom, text="Cancel", command=dlg.destroy).pack(side=tk.RIGHT, padx=6)

    def get_status(self):
        if not HAS_REQUESTS:
            return "☁️ Free Cloud AI (needs: pip install requests)"
        if not self.api_key:
            return "☁️ Free Cloud AI (needs a free API key: ⚙ Settings)"
        short = self.provider.split(" ")[0]
        return f"☁️ Free Cloud AI - {short} ({self.model or 'auto-pick free model'})"


def register_plugin(main_app):
    return FreeCloudAIPlugin(main_app)
