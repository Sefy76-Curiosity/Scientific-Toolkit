"""ttkbootstrap 1.x: `ttkbootstrap.LabelFrame` is the classic tk widget, which rejects `padding=`
(Camila's crash, all_schemes_detail_dialog). 2.x made it the themed widget. Use `Labelframe` where a
themed-only option is passed, so both versions work. Static check, so it holds whichever version runs."""
import ast, pathlib, sys
root = pathlib.Path(__file__).resolve().parent.parent
bad = []
for p in root.rglob("*.py"):
    s = p.read_text(encoding="utf-8")
    if "import ttkbootstrap as ttk" not in s:
        continue
    for n in ast.walk(ast.parse(s)):
        if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "LabelFrame"
                and isinstance(n.func.value, ast.Name) and n.func.value.id == "ttk"
                and {k.arg for k in n.keywords} & {"padding", "bootstyle"}):
            bad.append(f"{p.relative_to(root)}:{n.lineno}")
if bad:
    print("FAIL: ttk.LabelFrame with padding/bootstyle:", bad); sys.exit(1)
print("ALL OK")
