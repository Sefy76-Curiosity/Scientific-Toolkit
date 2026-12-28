"""Phone results against desktop results, for every analysis tool, the importer and all classification schemes.

  run  <server.json> <out.json> <table files...>   ask one server everything it can do with each table
  run  --like=<desktop.json> <server.json> <out.json> <table files...>   the same requests as in an earlier run
  replay <server.json> <out.json> <cases.json>     the suitable inputs collected by record_cases.py (one table per call)
  diff <desktop.json> <phone.json> [report.md]     compare two such files (or comma-joined lists); exit code 1 when anything differs

Each tool runs with its default choices and with other choices of every parameter, one at a time (1 per parameter; 3 with --full), until
BUDGET seconds are used for that tool and table. Run the desktop first and the phone with --like, so both answer the same requests.
Numbers may differ by TOL relative (last digits of a printed number may round differently); words must be identical.
"""
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

TOL = 2e-3 if "--loose" in sys.argv else 1e-6
FULL = "--full" in sys.argv
BUDGET = 1.0 if FULL else 0.4
NUM = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?|\bnan\b|\binf\b")


SAME = "="


class Server:
    def __init__(self, info):
        self.d = json.loads(Path(info).read_text())

    def __call__(self, path, body=None, raw=False):
        h = {"Authorization": "Bearer " + self.d["token"], "Content-Type": "application/json"}
        data = None if body is None else body if isinstance(body, bytes) else json.dumps(body).encode()
        try:
            with urllib.request.urlopen(urllib.request.Request(self.d["url"] + path, data=data, headers=h), timeout=600) as r:
                b = r.read()
                return b.decode() if raw else json.loads(b)
        except urllib.error.HTTPError as e:
            return {"refused": json.loads(e.read())["detail"]} if e.code == 422 else {"http_error": e.code}


def variants(tool):
    base = {p["name"]: p["default"] for p in tool["params"]}
    yield base
    for p in tool["params"]:
        ch = [c for c in p["choices"] if c != p["default"]]
        for c in dict.fromkeys(([ch[len(ch) // 2]] + ([ch[0], ch[-1]] if FULL else [])) if ch else []):
            yield {**base, p["name"]: c}


def timed(s, tool):
    out, t0 = [], time.time()
    for v in variants(tool):
        out.append([v, s("api/tools/run", {"tool": tool["id"], "params": v})])
        if time.time() - t0 > BUDGET:
            break
    return out


def run(info, out, tables, like=None):
    s, res = Server(info), {}
    like = json.loads(Path(like).read_text()) if like else None
    for t in tables:
        t0, name = time.time(), Path(t).name
        s("phone/clear", {})
        r = res[name] = {"import": s("api/import_file?name=" + urllib.parse.quote(name), Path(t).read_bytes())}
        r["table"] = s("api/export.csv", raw=True)
        tools = s("api/tools")
        r["offered"] = [[x["id"], x["available"], x["why"], x["params"]] for x in tools]
        if like:
            # an answer identical to the earlier run's is kept as SAME, so a long run needs little memory
            r["tools"] = {i: [[v, SAME if (y := s("api/tools/run", {"tool": i, "params": v})) == x else y] for v, x in runs]
                          for i, runs in like[name]["tools"].items()}
        else:
            r["tools"] = {x["id"]: timed(s, x) for x in tools if x["available"]}
        if len(res) == 1:                      # "Run all schemes" repeats the single schemes below: once is enough
            job = s("api/classify", {"scheme": "__ALL__"})["job"]
            while (j := s("api/classify_job/" + job))["state"] == "running":
                time.sleep(0.05)
            r["classification"] = j
        r["schemes"] = {x["id"]: s("api/classify", {"scheme": x["id"]}) for x in s("api/schemes")}
        print(f"{name}: {len(r['tools'])} tools, {sum(map(len, r['tools'].values()))} runs, {time.time() - t0:.1f} s", flush=True)
        Path(out).write_text(json.dumps(res))


def replay(info, out, cases):
    s, res, last = Server(info), {}, None
    for n, (tool, rows, params, _) in enumerate(json.loads(Path(cases).read_text())):
        if rows != last:
            s("phone/open_project", {"data": {"samples": rows}})
            last = rows
        if not res:
            res["cases"] = {"offered": [[x["id"]] for x in s("api/tools")], "tools": {}, "schemes": {}}
        res["cases"]["tools"].setdefault(tool, []).append([params, s("api/tools/run", {"tool": tool, "params": params})])
    Path(out).write_text(json.dumps(res))
    print(f"{n + 1} calls replayed")


def leaves(a, b, where=""):
    """Every value that differs, as (place, desktop, phone, relative difference or None for words)."""
    if isinstance(a, dict) and isinstance(b, dict) and a.keys() == b.keys():
        for k in a:
            yield from leaves(a[k], b[k], f"{where}.{k}")
        return
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        for i, (x, y) in enumerate(zip(a, b)):
            yield from leaves(x, y, f"{where}[{i}]")
        return
    if a == b:
        return
    x, y = str(a), str(b)
    if NUM.sub("#", x) != NUM.sub("#", y):
        yield where, x[:200], y[:200], None
        return
    worst = 0.0
    for p, q in zip(NUM.findall(x), NUM.findall(y)):
        if p == q:
            continue
        u, v = float(p), float(q)
        if _last_digit(p, u, v):
            continue
        worst = max(worst, abs(u - v) / max(abs(u), abs(v), 1e-300))
    if worst > TOL:
        yield where, x[:200], y[:200], worst


def judge(want, got):
    """What one answer is, and its differing values:
    same | refused | wording (both refuse, the reason is worded differently) | noise | differs.
    noise: every differing number is, on both sides, below 1e-10 of the answer's largest number, such as a residual of 2e-15
    against 3e-15 where the true value is 0. They are listed in the report too, so a small number that matters can be spotted."""
    if got == SAME:
        got = want
    if "refused" in want and "refused" in got:
        return ("refused" if want == got else "wording"), []
    d = list(leaves(want, got))
    if not d:
        return "same", d
    top = max((abs(float(n)) for n in NUM.findall(json.dumps(want)) if n not in ("nan", "inf") and abs(float(n)) < 1e300), default=0)
    for w, x, y, rel in d:
        if rel is None:
            return "differs", d
        for p, q in zip(NUM.findall(x), NUM.findall(y)):
            u, v = float(p), float(q)
            if abs(u - v) > TOL * max(abs(u), abs(v)) and max(abs(u), abs(v)) > 1e-10 * top and not _last_digit(p, u, v):
                return "differs", d
    return "noise", d


def _last_digit(p, u, v):
    """True when u (printed as p) and v differ by at most one unit in the last printed digit of a number with 3 or more digits."""
    mantissa, exp = (re.split("[eE]", p) + ["0"])[:2]
    unit = 10.0 ** (int(exp) - len(mantissa.partition(".")[2]))
    return abs(u - v) <= 1.001 * unit and unit < abs(u) * 0.01


KINDS = ("same", "noise", "refused", "wording", "differs")


def load(names):
    """One result file, or several of one side joined with commas."""
    return {k: v for n in names.split(",") for k, v in json.loads(Path(n).read_text()).items()}


def diff(fa, fb, report=None):
    A, B = load(fa), load(fb)
    names = [x[0] for x in next(iter(A.values()))["offered"]]
    stat, detail, other = {n: dict.fromkeys(KINDS, 0) for n in names}, [], []
    for t in sorted(set(A) ^ set(B)):
        other.append(f"{t}: only on one side")
    n_schemes = 0
    for t in [t for t in A if t in B]:
        a, b = A[t], B[t]
        for part in ("import", "table", "offered", "classification"):
            if part == "classification" and not (a.get(part) and b.get(part)):
                continue                       # "Run all schemes" is only asked once per run
            other += [f"{t}: {part}{w}: {x!r} / {y!r}" for w, x, y, _ in list(leaves(a.get(part), b.get(part)))[:5]]
        for s in a["schemes"]:
            n_schemes += 1
            other += [f"{t}: scheme {s}{w}: {x!r} / {y!r}" for w, x, y, _ in list(leaves(a["schemes"][s], b["schemes"].get(s)))[:5]]
        for tool, runs in ((k, r) for k, r in a["tools"].items() if k in stat):
            theirs = b["tools"].get(tool, [])
            for k, (v, x) in enumerate(runs):
                if k >= len(theirs) or theirs[k][0] != v:
                    kind, d = "differs", [("", "asked", "not asked", None)]
                else:
                    kind, d = judge(x, theirs[k][1])
                stat[tool][kind] += 1
                if d:
                    detail.append((kind, tool, t, v, d))
    differ = [n for n in names if stat[n]["differs"]]
    good = [n for n in names if (stat[n]["same"] or stat[n]["noise"]) and not stat[n]["differs"]]
    lines = [f"{len(names)} tools: {len(good)} give the desktop's answer every time, {len(differ)} differ somewhere, "
             f"{len(names) - len(good) - len(differ)} never gave an answer with these tables (on either side)",
             "calls: " + ", ".join(f"{sum(s[k] for s in stat.values())} {k}" for k in KINDS),
             f"tables: {len(A)}; classification results compared: {n_schemes}; differences in import, tool list or classification: {len(other)}",
             "differ: " + (", ".join(f"{n} ({stat[n]['differs']} of {sum(stat[n].values())})" for n in differ) or "none"),
             "never answered: " + (", ".join(n for n in names if n not in good and n not in differ) or "none")] + other[:20]
    print("\n".join(lines))
    text = []
    for kind, tool, t, v, d in sorted(detail, key=lambda x: x[0]):
        worst = max((x[3] for x in d if x[3] is not None), default=None)
        text.append(f"- {kind}: `{tool}` {t} {json.dumps(v)}: {len(d)} value(s)" + (f", worst relative difference {worst:.1e}" if worst is not None else ", words differ")
                    + "".join(f"\n  - `{w}` {x} / {y}" for w, x, y, _ in d[:4]))
    if report:
        rows = [f"| {n} | " + " | ".join(str(stat[n][k]) for k in KINDS) + " |" for n in names]
        Path(report).write_text("\n\n".join(lines) + "\n\n| tool | same answer | same, but for rounding noise around 0 | same refusal | refusal worded differently | differs |\n|---|---|---|---|---|---|\n"
                                + "\n".join(rows) + "\n\n" + "\n".join(text) + "\n", encoding="utf-8")
    elif text:
        print("\n".join(text[:25]))
    return 1 if differ or other else 0


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if args[0] == "run":
        run(args[1], args[2], args[3:], next((a[7:] for a in sys.argv if a.startswith("--like=")), None))
    elif args[0] == "replay":
        replay(*args[1:])
    else:
        sys.exit(diff(*args[1:]))
