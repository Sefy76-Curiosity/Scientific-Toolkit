"""
Zooarchaeology statistics and spatial export helpers (no GUI, no Tk).

What is here
  * contingency()            - counts of one recorded field against another
  * test_contingency()       - chi-square, Fisher's exact (2x2) or a Monte Carlo permutation test,
                               whichever suits the expected counts, with the reason stated
  * correspondence_analysis()- simple correspondence analysis (SVD of the standardised residuals)
  * locus_summary()          - one row per area+locus: NISP, taxa, and mark frequencies computed
                               only from specimens that were actually examined for that mark
  * write_qgis_csv()         - the locus summary as a CSV (plus a .csvt type file) that QGIS can
                               join to the excavation plan on Area + Locus

Rules this module follows
  * A blank cell means "not examined / not recorded". It is never counted as "no".
  * Nothing here deletes, edits or guesses a value.
  * Every test says which test was used and why; small samples are flagged, not hidden.
"""
import csv
import math
import re
from collections import Counter, OrderedDict

_YES = {"yes", "y", "true", "t", "x", "present", "1", "1.0"}
_NO = {"no", "n", "false", "f", "absent", "none", "0", "0.0", "-"}


def clean(v):
    s = "" if v is None else str(v).strip()
    return "" if s.lower() in ("nan", "none", "<na>") else s


def _col(rows, names):
    """First column (case-insensitive) among `names` that exists in any row."""
    want = [n.lower() for n in names]
    seen = {}
    for r in rows:
        for k in r:
            seen.setdefault(str(k).strip().lower(), k)
    for n in want:
        if n in seen:
            return seen[n]
    return None


def is_yes(v):
    s = clean(v).lower()
    if s in _YES:
        return True
    try:
        return float(s) > 0
    except ValueError:
        return False


def is_recorded(v):
    """True when the cell holds a value (yes OR no): the specimen was examined for this feature."""
    return clean(v) != ""


# ----------------------------------------------------------------------
# contingency tables and tests
# ----------------------------------------------------------------------
def contingency(rows, row_field, col_field, min_row_total=0):
    """Count specimens by two recorded fields. Rows where either cell is blank are left out
    (and counted in the second return value). Returns ((row_labels, col_labels, matrix), n_left_out)."""
    rk, ck = _col(rows, [row_field]), _col(rows, [col_field])
    if rk is None or ck is None:
        raise KeyError(f"column not found: {row_field if rk is None else col_field}")
    cnt, left_out = Counter(), 0
    for r in rows:
        a, b = clean(r.get(rk)), clean(r.get(ck))
        if not a or not b:
            left_out += 1
            continue
        cnt[(a, b)] += 1
    rl = sorted({a for a, _ in cnt})
    cl = sorted({b for _, b in cnt})
    mat = [[cnt.get((a, b), 0) for b in cl] for a in rl]
    if min_row_total:
        keep = [i for i, row in enumerate(mat) if sum(row) >= min_row_total]
        left_out += sum(sum(mat[i]) for i in range(len(mat)) if i not in keep)
        rl, mat = [rl[i] for i in keep], [mat[i] for i in keep]
    return (rl, cl, mat), left_out


def _chi2_stat(obs, exp):
    return float(((obs - exp) ** 2 / exp).sum())


def test_contingency(matrix, n_perm=10000, seed=12345, small_expected=5.0):
    """Association test for a table of counts.
    - all expected counts >= `small_expected` (the usual rule of thumb): Pearson chi-square
    - otherwise a 2x2 table: Fisher's exact test (scipy)
    - otherwise r x c: a Monte Carlo permutation test of the chi-square statistic
      (scipy has no exact r x c Fisher test; this is stated in the result)
    Empty rows/columns are dropped first. Returns a dict."""
    import numpy as np
    from scipy import stats
    m = np.array(matrix, dtype=float)
    m = m[m.sum(axis=1) > 0][:, m.sum(axis=0) > 0] if m.size else m
    out = {"n": int(m.sum()) if m.size else 0, "shape": tuple(m.shape), "notes": []}
    if m.ndim != 2 or min(m.shape) < 2:
        out.update(test=None, p=None)
        out["notes"].append("Need at least 2 rows and 2 columns with data.")
        return out
    n = m.sum()
    exp = m.sum(axis=1, keepdims=True) @ m.sum(axis=0, keepdims=True) / n
    chi2 = _chi2_stat(m, exp)
    dof = (m.shape[0] - 1) * (m.shape[1] - 1)
    p_asym = float(stats.chi2.sf(chi2, dof))
    low = int((exp < small_expected).sum())
    out.update(chi2=chi2, dof=dof, p_chi2_asymptotic=p_asym, min_expected=float(exp.min()),
               cells_below_threshold=low, cells=int(exp.size),
               cramers_v=float(math.sqrt(chi2 / (n * (min(m.shape) - 1)))))
    if low == 0:
        out.update(test="Pearson chi-square", p=p_asym)
        out["notes"].append(f"All expected counts are at least {small_expected:g}.")
    elif m.shape == (2, 2):
        odds, p = stats.fisher_exact(m.astype(int))
        out.update(test="Fisher's exact (2x2)", p=float(p), odds_ratio=float(odds))
        out["notes"].append(f"{low} of {exp.size} expected counts are below {small_expected:g}, so Fisher's exact test is used.")
    else:
        rng = np.random.default_rng(seed)
        rows_idx = np.repeat(np.arange(m.shape[0]), m.sum(axis=1).astype(int))
        cols_idx = np.repeat(np.arange(m.shape[1]), m.sum(axis=0).astype(int))
        # the margins of `m` fix both label vectors; shuffling one keeps the margins
        hits = 0
        for _ in range(n_perm):
            perm = rng.permutation(cols_idx)
            t = np.zeros_like(m)
            np.add.at(t, (rows_idx, perm), 1)
            if _chi2_stat(t, exp) >= chi2 - 1e-9:
                hits += 1
        out.update(test=f"Monte Carlo permutation test of chi-square ({n_perm} shuffles, seed {seed})",
                   p=(hits + 1) / (n_perm + 1))
        out["notes"].append(f"{low} of {exp.size} expected counts are below {small_expected:g}; "
                            "an exact r x c Fisher test is not available in scipy, so a permutation test is used.")
    if n < 20:
        out["notes"].append("Very small sample: treat the p-value as indicative only.")
    return out


def correspondence_analysis(matrix, row_labels=None, col_labels=None):
    """Simple correspondence analysis. Returns dict with principal coordinates for rows and
    columns, the share of inertia per axis, and the total inertia (= chi-square / n)."""
    import numpy as np
    m = np.array(matrix, dtype=float)
    keep_r, keep_c = m.sum(axis=1) > 0, m.sum(axis=0) > 0
    rl = [l for l, k in zip(row_labels or range(m.shape[0]), keep_r) if k]
    cl = [l for l, k in zip(col_labels or range(m.shape[1]), keep_c) if k]
    m = m[keep_r][:, keep_c]
    if min(m.shape) < 2:
        raise ValueError("Correspondence analysis needs at least 2 rows and 2 columns with data.")
    P = m / m.sum()
    r, c = P.sum(axis=1), P.sum(axis=0)
    S = (P - np.outer(r, c)) / np.sqrt(np.outer(r, c))
    U, sv, Vt = np.linalg.svd(S, full_matrices=False)
    k = min(m.shape) - 1
    sv, U, V = sv[:k], U[:, :k], Vt.T[:, :k]
    inertia = sv ** 2
    total = float(inertia.sum())
    return {"row_labels": rl, "col_labels": cl,
            "row_coords": (U * sv) / np.sqrt(r)[:, None],
            "col_coords": (V * sv) / np.sqrt(c)[:, None],
            "inertia": inertia, "inertia_pct": 100 * inertia / total if total else inertia,
            "total_inertia": total}


# ----------------------------------------------------------------------
# per-locus summary and QGIS export
# ----------------------------------------------------------------------
MARKS = OrderedDict([
    ("Cut", ("cut_marks", "cut marks", "cutmarks")),
    ("Burnt", ("burning", "burnt")),
    ("Root", ("root_etching", "rooting")),
    ("Tramp", ("trampling",)),
    ("Abras", ("abrasion",)),
    ("Gnaw", ("gnawing",)),
])


def _short(label, used, prefix="T_"):
    base = prefix + re.sub(r"[^A-Za-z0-9]+", "", label.title())[:8]
    name, i = base, 2
    while name in used:
        name = f"{base[:9]}{i}"
        i += 1
    used.add(name)
    return name


def locus_summary(rows, include_status=None, status_field="context_status", min_n=10, top_taxa=8):
    """One output row per (Area, Locus).
    include_status: None = every specimen; or a collection of context_status values to keep
                    (needs a `context_status` column; specimens without a value are dropped then).
    min_n: loci with fewer specimens than this get SmallN = 1 (a toolkit setting, not a published rule).
    Mark columns give: examined count, count with the mark, and % of the EXAMINED specimens."""
    ak = _col(rows, ["Area_Final", "Area_Letter", "area"])
    lk = _col(rows, ["locus", "loci"])
    if lk is None:
        raise KeyError("no locus column")
    tk = _col(rows, ["taxon", "taxa", "species", "animal"])
    sk = _col(rows, [status_field])
    wk = _col(rows, ["weathering", "wthr", "weathering_stage"])
    marks = {lab: _col(rows, names) for lab, names in MARKS.items()}
    keep = None if include_status is None else {clean(s).lower() for s in include_status}
    groups = OrderedDict()
    dropped = 0
    for r in rows:
        if keep is not None and (sk is None or clean(r.get(sk)).lower() not in keep):
            dropped += 1
            continue
        loc = clean(r.get(lk))
        if re.fullmatch(r"-?\d+\.0+", loc):
            loc = loc.split(".")[0]
        if not loc:
            dropped += 1
            continue
        area = clean(r.get(ak)) if ak else ""
        groups.setdefault((area, loc), []).append(r)
    taxa_all = Counter(clean(r.get(tk)).lower() for g in groups.values() for r in g if tk and clean(r.get(tk)))
    top = [t for t, _ in taxa_all.most_common(top_taxa)]
    used, tnames = set(), {}
    out = []
    for (area, loc), g in sorted(groups.items(), key=lambda kv: (kv[0][0], (0, int(kv[0][1])) if kv[0][1].isdigit() else (1, kv[0][1]))):
        row = OrderedDict(Area=area, Locus=loc, NISP=len(g), SmallN=1 if len(g) < min_n else 0)
        if sk:
            c = Counter(clean(r.get(sk)) for r in g if clean(r.get(sk)))
            row["Status"] = c.most_common(1)[0][0] if c else ""
        tc = Counter(clean(r.get(tk)).lower() for r in g if tk) if tk else Counter()
        for t in top:
            tnames.setdefault(t, _short(t, used))
            row[tnames[t]] = tc.get(t, 0)
        row["T_other"] = sum(v for k, v in tc.items() if k and k not in top)
        row["T_blank"] = tc.get("", 0)
        for lab, col in marks.items():
            if col is None:
                continue
            ex = [r for r in g if is_recorded(r.get(col))]
            yes = sum(1 for r in ex if is_yes(r.get(col)))
            row[f"{lab}_ex"] = len(ex)
            row[f"{lab}_yes"] = yes
            row[f"{lab}_pct"] = round(100.0 * yes / len(ex), 1) if ex else ""
        if wk:
            vals = []
            for r in g:
                try:
                    vals.append(float(clean(r.get(wk))))
                except ValueError:
                    pass
            row["Wthr_n"] = len(vals)
            row["Wthr_mean"] = round(sum(vals) / len(vals), 2) if vals else ""
        out.append(row)
    return out, {"loci": len(out), "specimens": sum(r["NISP"] for r in out), "dropped": dropped,
                 "taxa_columns": {v: k for k, v in tnames.items()}}


def write_qgis_csv(summary, path):
    """Write the locus summary as CSV (UTF-8) plus a .csvt file with column types, so QGIS's
    'Add Delimited Text Layer' reads numbers as numbers. Join to the plan layer on Area + Locus
    (check the plan layer stores Locus as text or whole number, the same as here)."""
    if not summary:
        raise ValueError("nothing to write")
    cols = list(summary[0].keys())
    for r in summary:
        for k in r:
            if k not in cols:
                cols.append(k)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in summary:
            w.writerow({k: r.get(k, "") for k in cols})
    types = []
    for k in cols:
        vals = [r.get(k, "") for r in summary if r.get(k, "") != ""]
        if k in ("Area", "Status") or k == "Locus" and not all(str(v).isdigit() for v in vals):
            types.append('"String"')
        elif all(isinstance(v, int) or str(v).lstrip("-").isdigit() for v in vals):
            types.append('"Integer"')
        else:
            types.append('"Real"')
    with open(path[:-4] + ".csvt" if path.lower().endswith(".csv") else path + "t", "w", encoding="utf-8") as f:
        f.write(",".join(types) + "\n")
    return cols


# ----------------------------------------------------------------------
# helpers shared with the add-on window (kept here so they can be tested without Tk)
# ----------------------------------------------------------------------
STATUS_CHOICES = ["secure Byzantine", "probably Byzantine", "mixed Byzantine-Early Islamic",
                  "secondary fill", "disturbed or modern", "undated", "excluded"]


def _norm_status(v):
    return " ".join(clean(v).replace("\u2013", "-").split()).lower()


def filter_by_status(rows, statuses, status_field="context_status"):
    """Keep specimens whose context_status is one of `statuses`. statuses=None -> keep all.
    Returns (kept_rows, n_dropped). Specimens with no status are dropped when a filter is given."""
    if statuses is None:
        return list(rows), 0
    k = _col(rows, [status_field])
    if k is None:
        return list(rows), 0
    want = {_norm_status(s) for s in statuses}
    kept = [r for r in rows if _norm_status(r.get(k)) in want]
    return kept, len(rows) - len(kept)


def describe_test(res, row_label, col_label, left_out=0):
    """Plain-text report of a test_contingency() result."""
    lines = [f"{row_label}  x  {col_label}    (n = {res.get('n', 0)} specimens, {left_out} left out because one value was blank)"]
    if res.get("test") is None:
        lines += ["  " + n for n in res["notes"]]
        return "\n".join(lines)
    lines.append(f"  table: {res['shape'][0]} rows x {res['shape'][1]} columns after dropping empty ones")
    lines.append(f"  test used: {res['test']}")
    lines.append(f"  p = {res['p']:.4g}      chi-square = {res['chi2']:.3f}, df = {res['dof']}, Cramer's V = {res['cramers_v']:.3f}")
    if "odds_ratio" in res:
        lines.append(f"  odds ratio = {res['odds_ratio']:.3g}")
    lines.append(f"  smallest expected count = {res['min_expected']:.2f}")
    lines += ["  note: " + n for n in res["notes"]]
    return "\n".join(lines)
