"""Optional: exchange data with the Toolkit on a computer, through its Server Mode (the same API its web page uses).

Send: every row goes with an id made from this phone and its Sample_ID. The desktop ignores ids it already has, so sending again
is harmless; a row changed here since the last send is sent as an edit, and the desktop refuses it when the same cell was also
changed there. Get: the desktop's table comes as CSV through the normal importer, with its usual questions; rows that came from the
desktop are remembered, so a later Send returns only what was changed in them.
"""
import csv
import hashlib
import io
import json
import os
import re
import shutil
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

HEADERS = {"ngrok-skip-browser-warning": "1", "User-Agent": "ScientificToolkit-Android"}


class DesktopError(Exception):
    pass


def _state_file(base):
    return Path(base) / "config" / "desktop_link.json"


def _load_state(base):
    try:
        st = json.loads(_state_file(base).read_text(encoding="utf-8"))
    except Exception:
        st = {}
    st.setdefault("phone_id", uuid.uuid4().hex)
    st.setdefault("sent", {})           # row id -> the values the desktop is known to have
    st.setdefault("got", [])            # row ids that came from the desktop: it has them without knowing these ids
    st.setdefault("address", "")
    return st


def _save_state(base, st):
    f = _state_file(base)
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(st), encoding="utf-8")
    os.replace(tmp, f)


def _same(a, b):
    """The importer reads 13 as 13.0; that is not a change."""
    if a == b:
        return True
    try:
        return float(a) == float(b)
    except ValueError:
        return False


def saved_address(base):
    return _load_state(base)["address"]


def clean_address(text):
    t = text.strip().rstrip("/")
    if not t:
        raise DesktopError("Type the address shown in the desktop's Server Mode window.")
    if "://" not in t:
        t = ("http://" if re.match(r"^(\d+\.){3}\d+(:\d+)?$|^localhost", t) else "https://") + t
    u = urllib.parse.urlsplit(t)
    if u.scheme not in ("http", "https") or not u.netloc:
        raise DesktopError("That is not a web address.")
    return f"{u.scheme}://{u.netloc}"


class Link:
    def __init__(self, plugin, address, password):
        self.plugin, self.base, self.password = plugin, plugin.app.base_dir, password
        self.address, self.token = address, None

    def _call(self, path, body=None, ctype="application/json", timeout=60):
        h = dict(HEADERS)
        if self.token:
            h["Authorization"] = "Bearer " + self.token
        data = body
        if body is not None:
            h["Content-Type"] = ctype
            if not isinstance(body, bytes):
                data = json.dumps(body).encode("utf-8")
        try:
            with urllib.request.urlopen(urllib.request.Request(self.address + path, data=data, headers=h), timeout=timeout) as r:
                raw, kind = r.read(), r.headers.get("Content-Type", "")
        except urllib.error.HTTPError as e:
            try:
                msg = json.loads(e.read().decode("utf-8")).get("detail") or e.reason
            except Exception:
                msg = e.reason
            raise DesktopError(f"The desktop answered: {msg}")
        except (OSError, ValueError) as e:
            raise DesktopError(f"Cannot reach the desktop at {self.address} ({getattr(e, 'reason', e)}). "
                               "Is Server Mode running, and is the phone on the same network?")
        if "text/html" in kind:
            raise DesktopError("That address answered with a web page, not the Toolkit.")
        return json.loads(raw.decode("utf-8")) if "json" in kind else raw

    def _sign_in(self):
        self.address = clean_address(self.address)
        self.token = self._call("/api/login", {"password": self.password}, timeout=15)["token"]
        st = _load_state(self.base)
        st["address"] = self.address
        _save_state(self.base, st)
        return st

    def _names(self, cell, folder, pattern):
        """File names in a Photo or Files cell that are files of this app; None when the cell holds something else."""
        names = [p.strip().split("/")[-1] for p in str(cell or "").split(";") if p.strip()]
        return names if names and all(pattern.match(n) and (folder / n).is_file() for n in names) else None

    def _records(self, st):
        from server_mode import ATTACH_NAME_RE, PHOTO_NAME_RE
        out, seen = [], {}
        for row in list(self.plugin.app.data_hub.get_all()):
            sid = str(row.get("Sample_ID", ""))
            seen[sid] = seen.get(sid, 0) + 1
            cid = hashlib.sha1(f"{st['phone_id']}|{sid}|{seen[sid]}".encode("utf-8")).hexdigest()
            values = dict(row)
            photos = self._names(row.get("Photo"), self.plugin.photo_dir, PHOTO_NAME_RE)
            files = self._names(row.get("Files"), self.plugin.attach_dir, ATTACH_NAME_RE)
            if photos:
                values.pop("Photo")
            if files:
                values.pop("Files")
            out.append((cid, sid, self.plugin._clean_values(values), photos or [], files or []))
        return out

    def send(self):
        st = self._sign_in()
        records = self._records(st)
        n = {"added": 0, "edited": 0, "same": 0}
        problems = []
        got = set(st["got"])
        locked = set(self.plugin.locked_columns(self.plugin._columns(self.plugin._rows())))
        for k in range(0, len(records), 100):
            part = records[k:k + 100]
            rows = []
            for cid, sid, values, photos, files in part:
                if cid in got:
                    continue
                if cid not in st["sent"]:                       # pictures first: the desktop refuses a record without them
                    for name in photos:
                        self._call("/api/photo/" + name.rsplit(".", 1)[0], (self.plugin.photo_dir / name).read_bytes(), "image/jpeg", 120)
                    for name in files:
                        aid, shown = name.split("__", 1)
                        self._call(f"/api/attach/{aid}?name=" + urllib.parse.quote(shown), (self.plugin.attach_dir / name).read_bytes(),
                                   "application/octet-stream", 120)
                rows.append({"cid": cid, "values": values, "photos": [p.rsplit(".", 1)[0] for p in photos],
                             "attachments": [f.split("__", 1)[0] for f in files]})
            answers = {r["cid"]: r for r in self._call("/api/append", {"rows": rows})["results"]} if rows else {}
            edits = []
            for cid, sid, values, photos, files in part:
                a = {"status": "duplicate"} if cid in got else answers.get(cid, {"status": "error", "error": "no answer"})
                if a["status"] == "added":
                    n["added"] += 1
                    st["sent"][cid] = values
                    if a.get("warning"):
                        problems.append(a["warning"])
                elif a["status"] == "duplicate":
                    old = st["sent"].get(cid)
                    if old is None:                             # it was added, but the answer never arrived here
                        old = st["sent"][cid] = values
                    ch = {c: values.get(c, "") for c in {**old, **values}
                          if not _same(values.get(c, ""), old.get(c, "")) and c != "Sample_ID" and c not in locked}
                    if ch:
                        eid = hashlib.sha1(json.dumps([cid, old, values], sort_keys=True).encode("utf-8")).hexdigest()
                        edits.append((cid, values, {"cid": eid, "sid": sid, "index": None, "base": {c: old.get(c, "") for c in ch}, "values": ch}))
                    else:
                        n["same"] += 1
                else:
                    problems.append(f"{sid}: {a.get('error', a['status'])}")
            if edits:
                answers = {r["cid"]: r for r in self._call("/api/edit", {"edits": [e[2] for e in edits]})["results"]}
                for cid, values, e in edits:
                    a = answers.get(e["cid"], {"status": "error", "error": "no answer"})
                    if a["status"] in ("applied", "duplicate"):
                        n["edited"] += 1
                        st["sent"][cid] = values
                    elif a["status"] == "conflict":
                        problems.append(f"{e['sid']}: also changed on the desktop ({', '.join(a['conflicts'])}); not sent")
                    else:
                        problems.append(f"{e['sid']}: {a.get('error', a['status'])}")
            _save_state(self.base, st)
        return {**n, "problems": problems[:50], "more": max(0, len(problems) - 50)}

    def get(self):
        st = self._sign_in()
        folder = Path(tempfile.mkdtemp(prefix="tk_get_"))
        f = folder / "desktop_table.csv"
        try:
            raw = self._call("/api/export.csv", timeout=120)
            f.write_bytes(raw)
            app = self.plugin.app

            def job():
                app.left._last_import_result = None
                app.left.import_csv(str(f), silent=True)
                res = app.left._last_import_result
                return {"label": res.label if res else "", "error": "" if res else (app.center.last or "Nothing was imported")}
            r = self.plugin.call_on_tk(job).result()            # waits for the importer's questions
        finally:
            shutil.rmtree(folder, ignore_errors=True)
        if r["error"]:
            raise DesktopError(r["error"])
        self._remember(st, raw.decode("utf-8"))
        return {"label": r["label"], "photos": self._get_photos()}

    def _remember(self, st, text):
        """Note what the desktop has for each of its rows that is now in this table (matched by Sample_ID)."""
        theirs = {}
        for row in csv.DictReader(io.StringIO(text)):
            theirs.setdefault(row.get("Sample_ID", ""), self.plugin._clean_values(row))
        for cid, sid, values, _, _ in self._records(st):
            if sid in theirs:
                # a column the importer renamed or added is not the desktop's: only later changes in it count
                st["sent"][cid] = {c: theirs[sid].get(c, v) for c, v in values.items()}
                if cid not in st["got"]:
                    st["got"].append(cid)
        _save_state(self.base, st)

    def _get_photos(self):
        from server_mode import PHOTO_NAME_RE
        n = 0
        for row in list(self.plugin.app.data_hub.get_all()):
            for part in str(row.get("Photo") or "").split(";"):
                name = part.strip().split("/")[-1]
                if PHOTO_NAME_RE.match(name) and not (self.plugin.photo_dir / name).is_file():
                    try:
                        data = self._call("/api/photofile/" + name, timeout=120)
                    except DesktopError:
                        continue
                    self.plugin.photo_dir.mkdir(parents=True, exist_ok=True)
                    (self.plugin.photo_dir / name).write_bytes(data)
                    n += 1
        return n
