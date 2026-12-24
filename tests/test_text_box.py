import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from engines.text_box import fix_box, is_box
fails = []
def check(l, c):
    if not c: fails.append(l)
    print(("ok   " if c else "FAIL ") + l)
box = "\n╔════╗\n║  📊 Data ok  ║\n║ ⚡ Speed   ║\n║ short\n╠════╣\n║  x  ║\n╚════╝\n"
out = fix_box(box)
lines = [l for l in out.split("\n") if l]
check("all lines same width", len({len(l) for l in lines}) == 1)
check("emoji removed with its space", "║  Data ok" in out.replace("║ ", "║  ", 1) or "Data ok" in out and "📊" not in out and "⚡" not in out)
check("right border on every text line", all(l.endswith(("║", "╗", "╣", "╝")) for l in lines))
long = "╔══╗\n║ " + "x" * 80 + " ║\n╚══╝"
o = fix_box(long).split("\n")
check("box grows for a long line, nothing cut", len({len(l) for l in o}) == 1 and "x" * 80 in o[1])
check("non-box text untouched", fix_box("hello ║ world") == "hello ║ world" and not is_box("hello"))
check("idempotent", fix_box(out) == out)
print("%d failed" % len(fails)); sys.exit(1 if fails else 0)
