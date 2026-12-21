"""AIChatTab on a real Tk (skipped without tkinter/display). Run: python tests/test_ai_chat_tab.py"""
import os, sys, types, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
try:
    import tkinter as tk
    root = tk.Tk()
except Exception as e:
    print("SKIP (no tkinter/display):", e); sys.exit(0)
from ui.ai_chat_tab import AIChatTab

class P:
    def __init__(self): self.prompts = []
    def get_status(self): return "🤖 Fake (m)"
    def query(self, p):
        self.prompts.append(p)
        return "❌ Error: nope" if "fail" in p else "answer to: " + p.splitlines()[-1][:20]
    def show_settings(self): pass

def pump(tab, ms=800):
    end = time.time() + ms / 1000
    while time.time() < end: root.update(); time.sleep(0.02)

fails = []
def check(c, m):
    print(("ok   " if c else "FAIL ") + m)
    if not c: fails.append(m)

p = P(); tab = AIChatTab(p, types.SimpleNamespace(center=None, data_hub=None)); f = tab.build(root); f.pack(fill="both", expand=True)
root.update()
check(f.winfo_ismapped(), "chat panel is shown")
tab.entry.insert("1.0", "hello there"); tab.send(); pump(tab)
txt = tab.out.get("1.0", "end")
check("You: hello there" in txt and "Assistant: answer to" in txt, "question and answer appear")
tab.entry.insert("1.0", "fail please"); tab.send(); pump(tab)
check("Error: nope" in tab.out.get("1.0", "end"), "error reply is shown, app survives")
check(len(tab._history) == 1, "failed answer is not kept as history")
tab.include_data.set(True)               # app has no data hub: must degrade, not crash
tab.entry.insert("1.0", "with data"); tab.send(); pump(tab)
check(len(p.prompts) == 3, "send works when the data cannot be read")
print("ALL OK" if not fails else "FAILED"); root.destroy(); sys.exit(1 if fails else 0)
