"""Status line drawn as a progress bar (real Tk; run under xvfb). Checks colours, text fitting, finish/reset, cancel click."""
import os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
import tkinter as tk
from ui.status_bar import StatusBar, blend

fails = []
def check(c, m):
    print(("ok   " if c else "FAIL ") + m)
    if not c: fails.append(m)

check(blend(0) == "#d64545" and blend(1) == "#2fa55a" and blend(0.5) == "#e6a23c", "colour ramp: red, amber, green")
r = int(blend(0.25)[1:3], 16); g = int(blend(0.75)[3:5], 16)
check(r > 200 and g > 160, "ramp is smooth between the stops")

root = tk.Tk(); root.geometry("700x80")
var = tk.StringVar(value="Ready")
bar = StatusBar(root); bar.configure(textvariable=var); bar.pack(fill=tk.X, padx=6, pady=6)
root.update()
check(not bar.active, "idle at start")
var.set("🔄 Reading cards.pdf: page 141 of 1089  -  13%"); bar.set_progress(0.13); root.update()
rects = [bar.itemcget(i, "fill") for i in bar.find_all() if bar.type(i) == "rectangle"]
check(bar.active and len(rects) > 5, f"progress draws gradient steps ({len(rects)} items)")
texts = [bar.itemcget(i, "text") for i in bar.find_all() if bar.type(i) == "text"]
check(any("page 141" in t for t in texts), "text of what is loading is drawn on the bar")
fired = []
bar.set_cancel(lambda: fired.append(1)); root.update()
class E: pass
e = E(); e.x = bar.winfo_width() - 20
bar._click(e)
check(fired == [1], "click on the Cancel area calls the callback once")
e.x = 30; bar.set_cancel(lambda: fired.append(2)); bar._click(e)
check(fired == [1], "click elsewhere does not cancel")
bar.set_cancel(None)
bar.set_progress(1.0); bar.finish("success", hold_ms=50); root.update()
check(bar._solid == "#2fa55a", "finished: solid green")
root.after(200, root.quit); root.mainloop()
check(not bar.active, "returns to idle after the hold time")
bar.set_progress(0.5); bar.finish("error", hold_ms=20)
check(bar._solid == "#d64545", "error: solid red")
var.set("x" * 400); bar.reset(); root.update()
texts = [bar.itemcget(i, "text") for i in bar.find_all() if bar.type(i) == "text"]
check(texts and texts[0].endswith("…") and bar._font.measure(texts[0]) <= bar.winfo_width(), "long text is shortened to fit, never overflows")
root.geometry("120x80"); root.update()
check(bar.winfo_width() <= 130, "narrow window: the line shrinks")
root.destroy()
print("ALL OK" if not fails else "FAILED %d" % len(fails)); sys.exit(1 if fails else 0)
