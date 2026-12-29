"""Optional: exchange data with the Toolkit on a computer, through its Server Mode (the same API its web page uses).

Send: every row goes with an id made from this phone and its Sample_ID. The desktop ignores ids it already has, so sending again
is harmless; a row changed here since the last send is sent as an edit, and the desktop refuses it when the same cell was also
changed there. Get: the desktop's table comes as CSV through the normal importer, with its usual questions; rows that came from the
desktop are remembered, so a later Send returns only what was changed in them.

A Sample_ID alone does not say that two rows are the same record. After Get, a row counts as the desktop's only when it holds what
the desktop's row holds. An edit is never sent when the ID is used by more than one row on either side, or was removed here since.
"""
import csv
import hashlib
import io
import json
import os
import re
import shutil
import tempfile
from collections import Counter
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
    st.setdefault("renamed", {})        # row id -> the desktop's Sample_ID, when the import gave the row another one
    st.setdefault("held", [])           # row ids that differ from the desktop's record with the same Sample_ID
    st.setdefault("removed", [])        # Sample_IDs taken off this phone: the same ID may now mean another record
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


def ids_of(rows):
    return Counter(str(r.get("Sample_ID", "")) for r in rows)


def snapshot(rows):
    """The rows of the table as they are now, to compare after a job: each row object with a copy of its values."""
    return [(r, dict(r)) for r in rows]


def _content(row):
    return tuple(sorted((str(k), str(v)) for k, v in row.items()))


def note_removed(base, before, rows):
    """Remember the IDs that lost a row (delete, empty, undo, open a project, an import that replaces the table).
    before is a snapshot() taken before the job, rows the table after it. A row is lost when it is no longer there
    and no row holds the same values, even when another row now carries its Sample_ID."""
    alive, contents = {id(r) for r in rows}, {_content(r) for r in rows}
    gone = set(ids_of(old for _, old in before) - ids_of(rows))
    gone |= {str(old.get("Sample_ID", "")) for r, old in before if id(r) not in alive and _content(old) not in contents}
    if gone:
        st = _load_state(base)
        st["removed"] = sorted(set(st["removed"]) | gone)
        _save_state(base, st)


def _has_values(row, wanted):
    """True when every value of `wanted` is in `row`, whatever the column is called (the importer renames columns)."""
    left = list(row.values())
    for v in wanted:
        i = next((i for i, x in enumerate(left) if _same(x, v)), None)
        if i is None:
            return False
        del left[i]
    return True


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
        theirs = ids_of(self._desktop_rows(self._call("/api/export.csv", timeout=120).decode("utf-8")))
        records = self._records(st)
        mine = Counter(r[1] for r in records)
        held, removed = set(st["held"]), set(st["removed"])
        n = {"added": 0, "edited": 0, "same": 0}
        problems = []
        got = set(st["got"])
        locked = set(self.plugin.locked_columns(self.plugin._columns(self.plugin._rows())))
        for k in range(0, len(records), 100):
            part = records[k:k + 100]
            rows = []
            for cid, sid, values, photos, files in part:
                if cid in got or cid in held:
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
                if cid in held:
                    problems.append(f"{sid}: differs from the desktop's record with this ID; not sent")
                    continue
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
                    their_sid = st["renamed"].get(cid, sid)
                    if ch and (mine[sid] > 1 or theirs[their_sid] > 1):
                        problems.append(f"{sid}: more than one record has this ID, so the change was not sent; "
                                        "give each record its own ID, or make the change on the desktop")
                    elif ch and sid in removed:
                        problems.append(f"{sid}: a row with this ID was removed here, so this may be another record; not sent")
                    elif ch:
                        eid = hashlib.sha1(json.dumps([cid, old, values], sort_keys=True).encode("utf-8")).hexdigest()
                        edits.append((cid, values, {"cid": eid, "sid": their_sid, "index": None, "base": {c: old.get(c, "") for c in ch}, "values": ch}))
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
        before = []
        try:
            raw = self._call("/api/export.csv", timeout=120)
            f.write_bytes(raw)
            app = self.plugin.app

            def job():
                before.extend(dict(r) for r in app.data_hub.get_all())
                app.left._last_import_result = None
                app.left.import_csv(str(f), silent=True)
                res = app.left._last_import_result
                return {"label": res.label if res else "", "error": "" if res else (app.center.last or "Nothing was imported")}
            r = self.plugin.call_on_tk(job).result()            # waits for the importer's questions
        finally:
            shutil.rmtree(folder, ignore_errors=True)
        if r["error"]:
            raise DesktopError(r["error"])
        st["removed"] = _load_state(self.base)["removed"]       # the import may have replaced rows
        self._remember(st, raw.decode("utf-8"), before)
        return {"label": r["label"], "photos": self._get_photos()}

    def _desktop_rows(self, text):
        return [self.plugin._clean_values(row) for row in csv.DictReader(io.StringIO(text))]

    def _remember(self, st, text, before):
        """Note which rows of this table are the desktop's rows. A shared Sample_ID is not enough: the values must be there."""
        records = self._records(st)
        old = [self.plugin._clean_values(r) for r in before]
        untouched = []                                  # rows the import left as they were
        for cid, sid, values, _, _ in records:
            row = {k: v for k, v in values.items() if k not in ("Photo", "Files")}
            same = next((o for o in old if {k: v for k, v in o.items() if k not in ("Photo", "Files")} == row), None)
            untouched.append(same is not None)
            if same is not None:
                old.remove(same)
        free, waiting = set(range(len(records))), []

        def link(i, their):
            cid, sid, values = records[i][0], records[i][1], records[i][2]
            free.discard(i)
            # a column the importer renamed or added is not the desktop's: only later changes in it count
            st["sent"][cid] = {c: their.get(c, v) for c, v in values.items()}
            if cid not in st["got"]:
                st["got"].append(cid)
            if cid in st["held"]:
                st["held"].remove(cid)
            st["renamed"].pop(cid, None)
            if their.get("Sample_ID", sid) != sid:
                st["renamed"][cid] = their["Sample_ID"]

        def find(their, by_id):
            wanted = [v for c, v in their.items() if c not in ("Sample_ID", "Photo", "Files")]
            hits = []
            for i in free:
                _, sid, values, _, _ = records[i]
                if by_id and sid != their.get("Sample_ID", ""):
                    continue
                if not by_id and (untouched[i] or not wanted):
                    continue
                mine = {c: v for c, v in values.items() if c not in ("Sample_ID", "Photo", "Files")}
                # a row the import did not touch is the desktop's only when it holds nothing more either
                if _has_values(mine, wanted) and (not untouched[i] or len(mine) == len(wanted)):
                    hits.append(i)
            return min(hits, key=lambda i: (untouched[i], i)) if hits else None

        for their in self._desktop_rows(text):
            i = find(their, True)
            if i is None:
                waiting.append(their)
            else:
                link(i, their)
        for their in list(waiting):                     # the importer gives its own numbers to automatic IDs
            i = find(their, False) if re.match(r"^(SAMPLE|IMP)_\d+$", their.get("Sample_ID", "")) else None
            if i is not None:
                link(i, their)
                waiting.remove(their)
        for their in waiting:
            hits = [i for i in free if records[i][1] == their.get("Sample_ID", "")]
            if len(hits) == 1:
                cid = records[hits[0]][0]
                if cid not in st["sent"] and cid not in st["held"]:     # a known row keeps what it knew: a clash is then reported
                    st["held"].append(cid)
        present = {r[1] for r in records}
        st["removed"] = [s for s in st["removed"] if s not in present]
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
