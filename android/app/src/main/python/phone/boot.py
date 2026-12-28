"""Called by MainActivity: unpack the Toolkit files once per app version, start everything, say where the page is."""
import os
import shutil
import socket
import sys
import tempfile
import threading
import time
import zipfile
from pathlib import Path

PORTS = range(27613, 27618)     # a fixed first choice, because the page's own storage belongs to one address; below the range (from 32768)
                                # that the system hands out for outgoing connections
_server = None


def unpack(zip_path, stamp, home):
    """The Toolkit's files from the APK, in a folder of their own; replaced when the app is updated. Data is elsewhere."""
    dest, mark = Path(home) / "toolkit", Path(home) / "toolkit.stamp"
    if dest.is_dir() and mark.is_file() and mark.read_text() == stamp:
        return dest
    new = Path(home) / "toolkit.new"
    shutil.rmtree(new, ignore_errors=True)
    with zipfile.ZipFile(zip_path) as z:
        z.extractall(new)
    mark.unlink(missing_ok=True)
    shutil.rmtree(dest, ignore_errors=True)
    new.rename(dest)
    mark.write_text(stamp)
    return dest


def _bind():
    for port in PORTS:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("127.0.0.1", port))         # this phone only, never the network
            return s, port
        except OSError:
            s.close()
    raise RuntimeError("No free port on this phone")


class Running:
    def __init__(self, app, plugin, sm, port):
        self.app, self.plugin, self.sm, self.port = app, plugin, sm, port
        self.url = f"http://127.0.0.1:{port}/"

    def page(self):
        from phone import page
        return page.build(self.sm.INDEX_HTML, self.plugin.local_token, self.plugin.local_actor)

    def flush(self):
        self.app.root.after(0, self.app.save_now)


def start(toolkit, data_dir, cache_dir, bridge=None):
    global _server
    if _server is not None:                     # the screen was rebuilt, Python is still running
        from phone import dialogs
        dialogs.bridge = bridge
        return _server
    tempfile.tempdir = str(cache_dir)
    os.chdir(toolkit)                           # the Toolkit reads config/... relative to its folder
    sys.path.insert(0, str(toolkit))
    from phone import backend, dialogs, standins
    standins.install()
    dialogs.bridge = bridge
    import uvicorn
    app = backend.HeadlessApp(data_dir)
    sm, plugin = backend.make_server(app, toolkit)
    sock, port = _bind()
    server = uvicorn.Server(uvicorn.Config(plugin._create_app(), log_level="warning", access_log=False, lifespan="off"))
    threading.Thread(target=server.run, kwargs={"sockets": [sock]}, name="web", daemon=True).start()
    for _ in range(400):
        if server.started:
            break
        time.sleep(0.025)
    else:
        raise RuntimeError("The local page server did not start")
    threading.Thread(target=_warm_up, name="warm-up", daemon=True).start()
    _server = Running(app, plugin, sm, port)
    return _server


def _warm_up():
    """Load the analysis plugins in the background, so the first look at the Analysis list does not wait for all of them."""
    try:
        from engines import phone_tools
        for f in sorted({t["plugin_file"] for t in phone_tools.TOOLS if t.get("plugin_file")}):
            phone_tools._plugin(f)
    except Exception as e:
        print(f"Warm-up: {e}")


def start_android(zip_path, stamp, files_dir, cache_dir, bridge):
    return start(unpack(zip_path, stamp, files_dir), Path(files_dir) / "data", cache_dir, bridge)
