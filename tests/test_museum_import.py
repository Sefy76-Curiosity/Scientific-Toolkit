"""Museum import: Met v1.1 paging, switched-off sources say so, the search thread never touches Tk."""
import os, sys, types, time, importlib.util
root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(root_dir); sys.path.insert(0, root_dir)
import tkinter as tk
spec = importlib.util.spec_from_file_location("mi", "plugins/software/museum_import.py")
M = importlib.util.module_from_spec(spec); spec.loader.exec_module(M)

fails = []
def check(l, c):
    if not c: fails.append(l)
    print(("ok   " if c else "FAIL ") + l)

calls = []
def fake(method, url, **kw):
    calls.append((url, kw.get("params")))
    if url.endswith("/search"): return True, {"total": 45, "objectIDs": [1, 2]}, None
    return True, {"title": "T" + url[-1]}, None
arts, more, total = M.MetHandler(types.SimpleNamespace(request=fake)).search("vase", 1)
check("the Met is searched with v1.1 and server paging",
      calls[0][0].endswith("/v1.1/search") and (calls[0][1]["offset"], calls[0][1]["limit"]) == (20, 20)
      and [a["title"] for a in arts] == ["T1", "T2"] and more and total == 45)
off = [M.RijksHandler, M.LouvreHandler, M.IsraelMuseumHandler, M.IAAHandler, M.NLIHandler, M.DeadSeaScrollsHandler]
check("switched-off sources give one notice and no request",
      all((r := h(None).search("x")[0]) and len(r) == 1 and r[0]["info"] and r[0]["title"].startswith("Not available") for h in off))

root = tk.Tk()
d = M.MuseumImportDialog(root, types.SimpleNamespace(root=root))
d.museum_combo.current(1); d._on_museum_select(); d._start_search()
t0 = time.time()
while not d.results and time.time() - t0 < 5: root.update(); time.sleep(0.05)
check("the search result reaches the window through the queue", len(d.tree.get_children()) == 1)
d.destroy(); root.destroy()
print(f"{len(fails)} failed"); sys.exit(1 if fails else 0)
