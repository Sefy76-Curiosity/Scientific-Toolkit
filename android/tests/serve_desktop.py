"""The reference: the desktop's own files, Python, packages and tkinter, answering the same requests as the phone.
python serve_desktop.py <work folder> [port]   (use the Python that runs the desktop Toolkit; the window stays hidden)"""
import importlib.util
import json
import os
import sys
import tkinter as tk
import types
from pathlib import Path

sys.dont_write_bytecode = True
repo, work = Path(__file__).resolve().parents[2], Path(sys.argv[1])
port = int(sys.argv[2]) if len(sys.argv) > 2 else 17700
work.mkdir(parents=True, exist_ok=True)
os.chdir(repo)
sys.path.insert(0, str(repo))

from data_hub import DataHub  # noqa: E402
from engines.classification_engine import ClassificationEngine  # noqa: E402
from ui import left_panel  # noqa: E402
import uvicorn  # noqa: E402

spec = importlib.util.spec_from_file_location("server_mode", repo / "plugins/add-ons/server_mode.py")
sm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sm)

root = tk.Tk()
root.withdraw()
quiet = lambda *a, **k: None
app = types.SimpleNamespace(root=root, base_dir=str(work), data_hub=DataHub(), classification_engine=ClassificationEngine(),
                            center=types.SimpleNamespace(set_status=quiet, show_error=quiet, show_warning=quiet, show_progress=quiet,
                                                         set_cancel_action=quiet, _refresh=quiet))
left = left_panel.LeftPanel.__new__(left_panel.LeftPanel)
left.app, left.frame, left.column_mappings = app, root, left._load_column_mappings()
left._ask_label_merges = lambda groups: []                 # "Keep all as they are"
left_panel.messagebox = types.SimpleNamespace(showerror=quiet, showwarning=quiet, showinfo=quiet, askyesno=lambda *a, **k: False)
app.left = left

plugin = sm.ServerModePlugin(app)
plugin.password = "reference"
plugin.running = True
plugin._ensure_pump()
api = plugin._create_app()


@api.post("/phone/clear")
async def clear():
    import asyncio
    await asyncio.wrap_future(plugin.call_on_tk(app.data_hub.clear_all))
    return {}


@api.post("/phone/open_project")
async def open_project(doc: dict):
    import asyncio

    def job():
        app.data_hub.clear_all()
        app.data_hub.add_samples(doc["data"]["samples"])
        app.data_hub.clear_history()
    await asyncio.wrap_future(plugin.call_on_tk(job))
    return {}

import secrets  # noqa: E402
import threading  # noqa: E402
token = secrets.token_urlsafe(16)
plugin.tokens[token] = float("inf")
server = uvicorn.Server(uvicorn.Config(api, host="127.0.0.1", port=port, log_level="warning", access_log=False))
threading.Thread(target=server.run, daemon=True).start()
(work / "server.json").write_text(json.dumps({"url": f"http://127.0.0.1:{port}/", "token": token}))
root.mainloop()
