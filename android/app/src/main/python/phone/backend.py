"""The Toolkit without a window: the same data table, importer, classification engine and web API as the desktop.

HeadlessApp stands where the desktop's main window object stands. PhoneServer is the desktop's own ServerModePlugin
(plugins/add-ons/server_mode.py) with three differences: the page of this app never has to sign in again, changes made here are
not reported as "changed by the PC", and a few /phone/ routes exist for what only a stand-alone phone needs.
"""
import asyncio
import importlib.util
import json
import os
import re
import secrets
import sys
import tempfile
import threading
import time
import types
from pathlib import Path

from phone import desktop, dialogs
from phone.mainloop import Root


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


class _Center:
    """Receives the status texts the desktop shows at the bottom of its window."""
    def __init__(self):
        self.last = ""

    def set_status(self, text, kind="info"):
        self.last = str(text)

    def show_error(self, where, text=""):
        self.last = str(text)

    show_warning = show_error

    def _nothing(self, *a, **k):
        pass

    show_progress = set_cancel_action = _refresh = _nothing


def make_importer(app):
    """The desktop's own import code (ui/left_panel.py), without building its panel."""
    from ui import import_merge_dialog, left_panel
    left = left_panel.LeftPanel.__new__(left_panel.LeftPanel)
    left.app = app
    left.frame = app.root
    left.column_mappings = left._load_column_mappings()
    dialogs.patch_import_dialogs(import_merge_dialog, left_panel.LeftPanel)
    return left


class HeadlessApp:
    def __init__(self, data_dir):
        from data_hub import DataHub
        from engines.classification_engine import ClassificationEngine
        self.base_dir = Path(data_dir)              # ServerModePlugin keeps photos, files and its state under this folder
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self.root = Root()
        self.center = _Center()
        self.data_hub = DataHub()
        self.classification_engine = ClassificationEngine()
        self.left = make_importer(self)
        self.table_file = self.base_dir / "table.stproj.json"
        self._save_lock = threading.Lock()
        self._timer = None
        self._changes = 0
        self.load_error = ""
        self._load_table()
        self.data_hub.register_observer(self)

    # ------------------------------------------------------------ the table survives the app being closed at any time
    def project(self):
        """The desktop's project layout (features/project_manager.py), so File > Open Project reads it there."""
        return {"metadata": {"version": "2.0", "created": time.strftime("%Y-%m-%dT%H:%M:%S"), "app_version": "3.0", "made_on": "Android app"},
                "data": {"samples": list(self.data_hub.get_all()), "column_order": self.data_hub.user_column_order() or []}}

    @staticmethod
    def _plain(v):
        return v.item() if hasattr(v, "item") else str(v)          # numpy numbers -> numbers, dates -> text

    def write_project(self, path):
        text = json.dumps(self.project(), ensure_ascii=False, default=self._plain)
        tmp = Path(str(path) + ".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)

    def _load_table(self):
        if not self.table_file.is_file():
            return
        try:
            self.set_project(json.loads(self.table_file.read_text(encoding="utf-8")))
        except Exception as e:                     # never lose it: put it aside, start empty, tell the person
            bad = self.table_file.with_name(f"table-unreadable-{int(time.time())}.json")
            os.replace(self.table_file, bad)
            self.load_error = f"The saved table could not be read ({e}). It was kept as {bad.name}."
        self.data_hub.clear_history()

    def set_project(self, doc):
        data = doc.get("data") if isinstance(doc, dict) else None
        rows = data.get("samples") if isinstance(data, dict) else None
        if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
            raise ValueError("this is not a Toolkit project file")
        with self.data_hub.operation("Open project"):
            self.data_hub.clear_all()
            self.data_hub.add_samples(rows)
            if data.get("column_order"):
                self.data_hub.set_column_order([c for c in data["column_order"] if isinstance(c, str)])
        return len(rows)

    def on_data_changed(self, event=None, *args):
        self._changes += 1
        if self._timer is None:
            self._timer = threading.Timer(1.0, lambda: self.root.after(0, self.save_now))
            self._timer.daemon = True
            self._timer.start()

    def save_now(self):
        """Write the table if it changed since the last write. Called a second after a change and when the app is left."""
        with self._save_lock:
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None
            if not self._changes:
                return
            n = self._changes
            try:
                self.write_project(self.table_file)
                self._changes -= n
            except Exception as e:
                dialogs.notify(f"The table could not be saved on this phone: {e}")


def make_server(app, toolkit_dir):
    sm = _load("server_mode", Path(toolkit_dir) / "plugins" / "add-ons" / "server_mode.py")

    class PhoneServer(sm.ServerModePlugin):
        def __init__(self, main_app):
            self.local_actor = ""
            super().__init__(main_app)
            self._ui_q = main_app.root.q                    # work for the table goes to its thread
            self.password = secrets.token_urlsafe(32)       # nobody signs in with a password here
            self.local_token = secrets.token_urlsafe(32)    # only this app's own page is given this (see page.py)
            self.tokens[self.local_token] = float("inf")
            self.local_actor = self._actor_id(self.local_token)

        def call_on_tk(self, fn):
            """Every table job, imports that replace the table included, notes which Sample_IDs lost a row,
            so the desktop link never sends another record's values as an edit of the old one."""
            def job(*args):
                hub = self.app.data_hub
                before = desktop.snapshot(hub.get_all())
                try:
                    return fn(*args)
                finally:
                    desktop.note_removed(self.app.base_dir, before, list(hub.get_all()))
            return super().call_on_tk(job)

        def on_data_changed(self, event=None, *args):
            super().on_data_changed(event, *args)
            self.changes[-1]["by"] = self.local_actor

        def _create_app(self):
            api = super()._create_app()
            add_phone_routes(api, self, app, sm)
            return api

    return sm, PhoneServer(app)


def add_phone_routes(api, plugin, app, sm):
    from fastapi import Header, HTTPException, Request
    out_dir = Path(tempfile.gettempdir()) / "tk_out"
    hub = app.data_hub

    def authed(authorization):
        if authorization != "Bearer " + plugin.local_token:
            raise HTTPException(401, "Only for this app")

    async def on_table(fn, timeout=60):
        try:
            return await asyncio.wait_for(asyncio.wrap_future(plugin.call_on_tk(fn)), timeout)
        except asyncio.TimeoutError:
            raise HTTPException(503, "The Toolkit is busy; try again")

    def out_file(name):
        out_dir.mkdir(parents=True, exist_ok=True)
        for old in out_dir.iterdir():                       # only files handed over for saving earlier
            if time.time() - old.stat().st_mtime > 3600:
                old.unlink()
        return out_dir / sm.safe_filename(name)


    def state():
        return {"rows": hub.row_count(), "can_undo": bool(hub.can_undo()), "undo": hub.undo_label() if hub.can_undo() else "",
                "desktop": desktop.saved_address(app.base_dir), "load_error": app.load_error}

    @api.get("/phone/state")
    async def phone_state(authorization: str = Header(None)):
        authed(authorization)
        return state()

    @api.post("/phone/out")
    async def phone_out(request: Request, name: str = "file", authorization: str = Header(None)):
        """The page hands over a file it made (CSV, backup, attachment); the app then asks where to save it."""
        authed(authorization)
        f = out_file(name)
        with open(f, "wb") as fh:
            async for part in request.stream():
                fh.write(part)
        return {"path": str(f), "name": f.name}

    @api.post("/phone/project")
    async def phone_project(authorization: str = Header(None)):
        authed(authorization)
        f = out_file(time.strftime("toolkit-project-%Y%m%d-%H%M.json"))
        await on_table(lambda: app.write_project(f))
        return {"path": str(f), "name": f.name}

    @api.post("/phone/open_project")
    async def phone_open_project(request: Request, authorization: str = Header(None)):
        authed(authorization)
        body = await request.body()

        def job():
            try:
                return {"rows": app.set_project(json.loads(body.decode("utf-8-sig")))}
            except (ValueError, UnicodeDecodeError) as e:
                return {"error": f"Could not open it: {e}"}
        r = await on_table(job)
        if "error" in r:
            raise HTTPException(422, r["error"])
        return r

    @api.post("/phone/clear")
    async def phone_clear(authorization: str = Header(None)):
        authed(authorization)
        await on_table(hub.clear_all)
        return state()

    @api.post("/phone/undo")
    async def phone_undo(authorization: str = Header(None)):
        authed(authorization)
        await on_table(hub.undo)
        return state()

    @api.post("/phone/delete")
    async def phone_delete(data: dict, authorization: str = Header(None)):
        """Delete rows. Each row is named by position and Sample_ID, so a table that changed meanwhile loses nothing else."""
        authed(authorization)
        want = data.get("rows") if isinstance(data.get("rows"), list) else []

        def job():
            rows = hub.get_all()
            idx = [i for i, sid in want if isinstance(i, int) and 0 <= i < len(rows) and str(rows[i].get("Sample_ID", "")) == str(sid)]
            if len(idx) != len(want):
                return {"error": "The table changed meanwhile. Tick the rows again."}
            hub.delete_rows(idx)
            return {"deleted": len(idx)}
        r = await on_table(job)
        if "error" in r:
            raise HTTPException(409, r["error"])
        return r

    @api.post("/phone/desktop/{what}")
    async def phone_desktop(what: str, data: dict, authorization: str = Header(None)):
        authed(authorization)
        if what not in ("send", "get"):
            raise HTTPException(404, "No such action")
        loop = asyncio.get_running_loop()
        link = desktop.Link(plugin, str(data.get("address", "")), str(data.get("password", "")))
        try:
            return await loop.run_in_executor(None, link.send if what == "send" else link.get)
        except desktop.DesktopError as e:
            raise HTTPException(422, str(e))
