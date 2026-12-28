"""One thread that owns the Data Table, the way the window's thread owns it on the desktop."""
import queue
import threading
import traceback


class Root:
    """The few methods of a Tk root window that the importer uses: after, update, wait_variable."""
    def __init__(self):
        self.q = queue.Queue()
        threading.Thread(target=self._run, name="toolkit", daemon=True).start()

    def _step(self, timeout=None):
        try:
            fn = self.q.get(timeout=timeout)
        except queue.Empty:
            return
        try:
            fn()
        except Exception:
            traceback.print_exc()

    def _run(self):
        while True:
            self._step()

    def after(self, ms, fn=None, *args):
        if fn is None:
            return ""
        job = (lambda: fn(*args)) if args else fn
        if ms <= 0:
            self.q.put(job)
        else:
            t = threading.Timer(ms / 1000.0, self.q.put, [job])
            t.daemon = True
            t.start()
        return ""

    after_idle = lambda self, fn, *a: self.after(0, fn, *a)

    def update(self):
        while not self.q.empty():
            self._step(0.01)

    update_idletasks = lambda self: None

    def wait_variable(self, var):
        n = var.changes
        while var.changes == n:
            self._step(0.2)

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        from phone.standins import _Widget
        return _Widget()
