"""Toolkit AI: docs retrieval, how-to routing, typo suggestions, optional provider hand-off. Run from any folder."""
import importlib.util, os, sys, types, tempfile, shutil
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
try:
    import tkinter  # noqa
except Exception:
    print("SKIP (no tkinter)"); sys.exit(0)
os.chdir(ROOT)
tmp = tempfile.mkdtemp()
fails = []
def check(c, m):
    print(("ok   " if c else "FAIL ") + m)
    if not c: fails.append(m)

from engines.ai_knowledge import DocIndex, close_matches
d = DocIndex(ROOT)
check(len(d.chunks) > 50, "doc index built (%d sections)" % len(d.chunks))
check(not d.search("asdf qwerty zzzz"), "nonsense finds nothing")
check(d.search("how do I undo an import", k=1)[0]["source"].endswith("IMPORT.md"), "undo question -> docs/IMPORT.md")
check(close_matches("zooarch suit", ["Zooarchaeology Suite", "TAS"]) == ["Zooarchaeology Suite"], "typo suggestion")

spec = importlib.util.spec_from_file_location("toolkit_ai", os.path.join(ROOT, "plugins", "add-ons", "toolkit_ai.py"))
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
m.ToolkitAIPlugin._start_store_fetch = lambda self: None            # no network
m.ToolkitAIPlugin._start_learning_thread = lambda self: None
app = types.SimpleNamespace(root=None, center=types.SimpleNamespace(ai_plugins=[]), data_hub=None)
ai = m.ToolkitAIPlugin(app)
ai.data_dir = type(ai.data_dir)(tmp); ai.config = {"enabled": True}
ai._save_config = lambda: None
ai.record_action = lambda *a, **k: None

r = ai.query("How do I undo an import?")
check("Undo" in r and "IMPORT.md" in r, "how-to answered from docs with source shown")
r = ai.query("how do I run out of memory warnings")
check("memory" in r.lower(), "'how do I run ...' is treated as a question, not as the command 'run ...'")
r = ai.query("what's new")
check("inside the main window" in r, "what's new lists recent features")
r = ai.query("open zooarch suit")
ai._action_exec = object()
names = ai._all_names(); real = next(n for n in names if len(n) > 8 and " " not in n)
typo = real[:-1] + ("x" if real[-1] != "x" else "y")
check(real in ai._with_suggestions("not found", typo), "typo '%s' -> suggests '%s'" % (typo, real))
r = ai.query("xqzv blorptastic")
check("not sure" in r and "Tip:" in r, "unknown question falls back, mentions the optional hand-off")

# optional provider hand-off: off by default, sends only the question + doc notes
seen = []
prov = types.SimpleNamespace(query=lambda p: seen.append(p) or "provider answer")
app.center.ai_plugins = [("Fake", "🤖", prov)]
check(ai._ask_provider("xqzv blorptastic") is None and not seen, "hand-off off by default: nothing sent")
ai.config["llm_fallback"] = True; ai.config["llm_provider"] = "🤖 Fake"
r = ai.query("xqzv blorptastic")
check("provider answer" in r and "not verified" in r, "hand-off answers when enabled")
check(len(seen) == 1 and "xqzv blorptastic" in seen[0], "provider got the question (and %d chars in all)" % len(seen[0]))
shutil.rmtree(tmp, ignore_errors=True)
print("ALL OK" if not fails else "FAILED %d" % len(fails)); sys.exit(1 if fails else 0)
