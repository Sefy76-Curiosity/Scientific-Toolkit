"""Free Cloud AI plugin (OpenRouter / NVIDIA): request shapes, error mapping, model lists, settings window.
Fake `requests`, no network, no key. Run: python tests/test_free_cloud_ai.py"""
import importlib.util, json, os, sys, tempfile, types
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
try:
    import tkinter as tk
except Exception:
    print("SKIP (no tkinter)"); sys.exit(0)
os.chdir(tempfile.mkdtemp())

class R:
    def __init__(s, code=200, body=None): s.status_code, s._b, s.text = code, body or {}, json.dumps(body or {})
    def json(s): return s._b
CALLS, NEXT = [], {}
fake = types.ModuleType("requests")
fake.post = lambda url, **kw: (CALLS.append(("POST", url, kw)), NEXT["post"])[1]
fake.get = lambda url, **kw: (CALLS.append(("GET", url, kw)), NEXT["get"])[1]
sys.modules["requests"] = fake
spec = importlib.util.spec_from_file_location("fc", os.path.join(ROOT, "plugins", "add-ons", "free_cloud_ai.py"))
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
fails = []
def check(c, msg):
    print(("ok   " if c else "FAIL ") + msg)
    if not c: fails.append(msg)

p = m.FreeCloudAIPlugin(types.SimpleNamespace(root=None))
check("needs a free API key" in p.get_status(), "status asks for a key when none is set")
check(p.query("hi").startswith("Error: no API key"), "no key -> clear message, no network call")
check(not CALLS, "nothing was sent without a key")

# OpenRouter: model picked from the live free list (largest context), documented endpoint and fields
p.config = {"keys": {m.DEFAULT_PROVIDER: "k1"}}
NEXT["get"] = R(200, {"data": [
    {"id": "a/paid", "context_length": 999999, "pricing": {"prompt": "0.001", "completion": "0.002"}},
    {"id": "b/small:free", "context_length": 8000, "pricing": {"prompt": "0", "completion": "0"}},
    {"id": "c/big:free", "context_length": 128000, "pricing": {"prompt": "0", "completion": "0"}}]})
NEXT["post"] = R(200, {"choices": [{"message": {"content": " hello "}}]})
CALLS.clear(); ans = p.query("question")
check(ans == "hello", "openrouter reply parsed")
get, post = CALLS[0], CALLS[1]
check(get[1] == "https://openrouter.ai/api/v1/models", "model list from /api/v1/models")
check(post[1] == "https://openrouter.ai/api/v1/chat/completions" and post[2]["json"]["model"] == "c/big:free",
      "chat completions, largest free model auto-picked, paid model skipped")
check(post[2]["headers"]["Authorization"] == "Bearer k1", "bearer header")
body = post[2]["json"]
check("max_completion_tokens" in body and "max_tokens" not in body and body["messages"][0]["role"] == "system",
      "openrouter uses max_completion_tokens, system message first")

# NVIDIA: documented limits are respected (temperature <= 1, max_tokens <= 4096)
p.provider = "NVIDIA (build.nvidia.com trial)"; p.config["keys"][p.provider] = "k2"
p.temperature, p.max_tokens = 1.7, 100000
CALLS.clear(); p.query("q")
url, body = CALLS[0][1], CALLS[0][2]["json"]
check(url == "https://integrate.api.nvidia.com/v1/chat/completions" and body["model"] == "meta/llama-3.3-70b-instruct", "nvidia endpoint and default model")
check(body["temperature"] == 1.0 and body["max_tokens"] == 4096 and "max_completion_tokens" not in body, "nvidia temperature/max_tokens clamped to documented ranges")

# error mapping
for code, needle in ((401, "rejected the key"), (402, "payment or credits"), (429, "rate limit"), (202, "pending")):
    NEXT["post"] = R(code, {"error": {"message": "x"}}); check(needle in p.query("q"), f"HTTP {code} -> readable message")
NEXT["post"] = R(500, {"error": {"message": "upstream down"}}); check("upstream down" in p.query("q"), "provider error text is shown")
NEXT["post"] = R(200, {"weird": 1}); check(p.query("q").startswith("Error: unexpected reply"), "unknown reply shape is reported, not hidden")
check(m.parse_models({"data": "bad"}) == [] and m.parse_models(None) == [], "model parsing never raises")

# settings window: opens, saves the key per provider, writes the config file
root = tk.Tk(); p.app = types.SimpleNamespace(root=root); p.provider = m.DEFAULT_PROVIDER
p.show_settings(); root.update()
dlg = [w for w in root.winfo_children() if isinstance(w, tk.Toplevel)][0]
def walk(w):
    yield w
    for c in w.winfo_children(): yield from walk(c)
entries = [w for w in walk(dlg) if w.winfo_class() == "TEntry"]
entries[0].delete(0, "end"); entries[0].insert(0, "my-secret-key")
save = [w for w in walk(dlg) if w.winfo_class() == "TButton" and w.cget("text") == "Save"][0]
save.invoke(); root.update()
saved = json.load(open("config/free_cloud_ai_config.json"))
check(saved["keys"][m.DEFAULT_PROVIDER] == "my-secret-key" and saved["provider"] == m.DEFAULT_PROVIDER, "settings save the key under its provider")
check(p.api_key == "my-secret-key", "plugin uses the saved key")
root.destroy()
print("ALL OK" if not fails else "FAILED %d" % len(fails)); sys.exit(1 if fails else 0)
