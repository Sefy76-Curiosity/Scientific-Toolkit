"""A device must not be able to type a picture path that makes /api/rowimage read files outside the Toolkit folder."""
import importlib.util, os, sys
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, root)
spec = importlib.util.spec_from_file_location("server_mode", os.path.join(root, "plugins", "add-ons", "server_mode.py"))
mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
cls = next(v for v in vars(mod).values() if isinstance(v, type) and hasattr(v, "_points_outside"))
bad = []
for v, out in (("/home/u/a.jpg", True), ("~/a.PNG", True), ("C:\\x\\a.gif", True), ("photos/../../a.webp", True),
               ("\\\\host\\share\\a.jpg", True), ("photos/abc.jpg", False), ("note about a .jpg file", False), ("12.5", False)):
    ok = cls._points_outside(v) is out
    print(("OK   " if ok else "FAIL ") + repr(v))
    if not ok: bad.append(v)
sys.exit(1 if bad else 0)
