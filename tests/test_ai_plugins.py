"""AI assistant plugins: request shapes against the documented APIs, defaults, migration, shared helpers.
No network, no API keys: `requests` and the SDKs are replaced by fakes. Run: python tests/test_ai_plugins.py"""
import importlib.util, json, os, sys, types, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(tempfile.mkdtemp())          # plugins write config/ relative to the cwd

CALLS = []
class Resp:
    def __init__(self, status=200, body=None):
        self.status_code = status; self._b = body or {}; self.text = json.dumps(self._b)
    def json(self): return self._b
    def raise_for_status(self):
        if self.status_code >= 400:
            import requests; raise requests.exceptions.HTTPError(response=self)
REPLY = {}
fake = types.ModuleType("requests")
class _HE(Exception):
    def __init__(self, *a, response=None): super().__init__(*a); self.response = response
fake.exceptions = types.SimpleNamespace(HTTPError=_HE)
def post(url, **kw):
    CALLS.append((url, kw)); return REPLY["r"]
def get(url, **kw):
    CALLS.append((url, kw)); return Resp(200, {"models": [{"name": "m1"}]})
fake.post, fake.get = post, get
sys.modules["requests"] = fake

def load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "plugins", "add-ons", name + ".py"))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m
APP = types.SimpleNamespace(root=None)
fails = []
def check(c, msg):
    print(("ok   " if c else "FAIL ") + msg)
    if not c: fails.append(msg)

from engines import ai_common as ac
check("basalt" not in ac.SYSTEM_PROMPT.lower(), "shared system prompt is not basalt specific")
check(ac.friendly_model("claude-sonnet-5-5") == "Sonnet 5.5", "friendly_model: %s" % ac.friendly_model("claude-sonnet-5-5"))
check(ac.friendly_model("gemini-3.8-flash") and ac.friendly_model("x"), "friendly_model never fails")
check(ac.looks_like_error("❌ Error: x") or ac.looks_like_error("Error: x"), "looks_like_error")

# Grok
g = load("grok_ai"); p = g.GrokAIPlugin(APP); p.api_key = "k"
REPLY["r"] = Resp(200, {"output_text": " hello "}); CALLS.clear()
check(p.query("q") == "hello", "grok output_text")
url, kw = CALLS[0]
check(url == "https://api.grok.com/v1/responses" and kw["json"]["model"] == "grok-4.7" and "input" in kw["json"]
      and "temperature" not in kw["json"], "grok request: /responses, model, input only")
check(kw["headers"]["Authorization"] == "Bearer k", "grok bearer header")
check(g.extract_text({"output": [{"content": [{"text": "a"}, {"text": "b"}]}]}) == "ab", "grok nested output")
check("not recognise" in g.extract_text({"zzz": 1}), "grok unknown shape is shown, not hidden")
check(not hasattr(p, "get_context"), "grok dead get_context removed")

# DeepSeek
d = load("deepseek_ai"); p = d.DeepSeekAIPlugin(APP); p.api_key = "k"
REPLY["r"] = Resp(200, {"choices": [{"message": {"content": "hi"}}]}); CALLS.clear()
check(p.query("q") == "hi", "deepseek parse")
url, kw = CALLS[0]
check(url == "https://api.deepseek.com/chat/completions" and kw["json"]["model"] == "deepseek-flash", "deepseek endpoint and model")
check(kw["json"]["messages"][0]["role"] == "system" and "basalt" not in kw["json"]["messages"][0]["content"].lower(), "deepseek system prompt")

# Ollama
o = load("ollama_ai"); p = o.OllamaAIPlugin(APP); p.model = "m1"
REPLY["r"] = Resp(200, {"message": {"content": "yo"}}); CALLS.clear()
check(p.query("q") == "yo", "ollama parse")
url, kw = [c for c in CALLS if c[0].endswith("/api/chat")][0]
check(kw["json"]["options"]["temperature"] == p.temperature and "temperature" not in kw["json"], "ollama temperature inside options")
check(kw["json"]["stream"] is False and kw["json"]["messages"][0]["role"] == "system", "ollama chat messages, stream false")
REPLY["r"] = Resp(404, {"error": "model not found"})
check("ollama pull m1" in p.query("q"), "ollama missing model gives pull hint")

# Copilot (generic OpenAI-compatible)
c = load("copilot_ai"); p = c.CopilotAIPlugin(APP); p.api_key = "k"
REPLY["r"] = Resp(200, {"choices": [{"message": {"content": "ok"}}]}); CALLS.clear()
check(p.query("q") == "ok", "copilot parse")
check("max_completion_tokens" in CALLS[0][1]["json"] and "max_tokens" not in CALLS[0][1]["json"], "copilot max_completion_tokens")

# Claude, with a fake SDK: temperature retry, retired model migration
calls = []
class Msgs:
    def create(self, **kw):
        calls.append(kw)
        if "temperature" in kw: raise Exception("temperature is not supported for this model")
        return types.SimpleNamespace(content=[types.SimpleNamespace(text="claude says")])
anth = types.ModuleType("anthropic"); anth.Anthropic = lambda **k: types.SimpleNamespace(messages=Msgs())
sys.modules["anthropic"] = anth
cl = load("claude_ai")
os.makedirs("config", exist_ok=True)
json.dump({"api_key": "k", "model": "claude-sonnet-4-5-20250929"}, open("config/claude_ai_config.json", "w"))
p = cl.ClaudeAIPlugin(APP)
check(p.model == "claude-sonnet-5-5", "claude retired model migrated: %s" % p.model)
check(p.query("q") == "claude says" and len(calls) == 2 and "temperature" not in calls[1], "claude retries without temperature")
check("basalt" not in calls[0]["system"].lower(), "claude system prompt neutral")
check("claude-sonnet-4-5-20250929" not in cl.MODELS, "retired IDs not offered")

# Gemini default/migration
ge = load("gemini_ai")
check(ge.DEFAULT_MODEL == "gemini-3.8-flash" and "gemini-2.0-flash" not in ge.MODELS, "gemini defaults")
print("\nALL OK" if not fails else "\nFAILED: %d" % len(fails)); sys.exit(1 if fails else 0)
