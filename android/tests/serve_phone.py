"""Run the phone side on this computer (same Python and package versions as the app): python serve_phone.py <work folder>
Prints {"url", "token"} as JSON and writes the app's page to <work folder>/page.html."""
import json
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
here = Path(__file__).resolve()
sys.path[:0] = [str(here.parent), str(here.parents[1] / "app/src/main/python")]
from make_bundle import make  # noqa: E402
from phone import boot  # noqa: E402



class Person:
    """Answers the app's questions: a different kind of table is added below, everything else is cancelled."""
    def ask(self, title, text, options, cancel):
        print("asked:", title, options, flush=True)
        if "different kind of table" not in title:
            return cancel
        return json.loads(options).index("Replace the open table") if "swap" in text else 0

    def notify(self, text):
        print("told:", text, flush=True)


work = Path(sys.argv[1])
(work / "cache").mkdir(parents=True, exist_ok=True)
t = time.time()
s = boot.start(make(work / "toolkit"), work / "data", work / "cache", Person())
(work / "page.html").write_text(s.page(), encoding="utf-8")
(work / "server.json").write_text(json.dumps({"url": s.url, "token": s.plugin.local_token, "seconds": round(time.time() - t, 1)}))
print((work / "server.json").read_text(), flush=True)
while True:
    time.sleep(60)
