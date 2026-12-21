#!/usr/bin/env python3
"""Look inside ONE huge PDF without opening it all, and cut a small sample file you can send to Claude.

    python tools/pdf_probe.py "C:/Users/you/Downloads/tik_hafira_A_9999_2025_LOCUS_CARDS.pdf"

Needs:  pip install pypdf
Writes next to the PDF's folder (or --out):
    probe_samples.pdf   a few pages (first 3 + 5 spread through the file), usually a few MB
    probe_report.txt    page count, what each sampled page contains (typed text / scanned image / empty / form fields)
Nothing is changed in the original. Reads pages one at a time, so memory stays small even for 1.5 GB.
"""
import argparse, os, sys, time

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf")
    ap.add_argument("--out", default=".", help="folder for the two output files (default: current folder)")
    ap.add_argument("--pages", type=int, default=40, help="how many pages to inspect for the report (default 40)")
    ap.add_argument("--max-mb", type=float, default=25.0, help="stop adding sample pages above this size")
    a = ap.parse_args()
    try:
        from pypdf import PdfReader, PdfWriter
    except ImportError:
        sys.exit("Needs pypdf:  pip install pypdf")
    size = os.path.getsize(a.pdf) / 1e6
    t0 = time.time()
    fh = open(a.pdf, 'rb')            # an open file keeps pypdf from loading the whole PDF into memory
    r = PdfReader(fh, strict=False)
    if r.is_encrypted:
        try:
            r.decrypt("")
        except Exception:
            sys.exit("The PDF is password protected.")
    n = len(r.pages)
    lines = [f"File: {os.path.basename(a.pdf)}", f"Size: {size:,.0f} MB", f"Pages: {n}",
             f"Average per page: {size / max(n, 1):.2f} MB", f"Opened in {time.time() - t0:.1f} s"]
    try:
        md = r.metadata or {}
        for k in ("/Producer", "/Creator", "/CreationDate"):
            if md.get(k):
                lines.append(f"{k[1:]}: {md.get(k)}")
    except Exception:
        pass
    k = max(1, min(a.pages, n))
    idx = sorted({int(i * (n - 1) / max(k - 1, 1)) for i in range(k)})
    lines.append("")
    lines.append("page | typed-text chars | images | form fields | verdict")
    kinds = {"typed text": 0, "scanned image": 0, "empty": 0, "unreadable": 0}
    for i in idx:
        try:
            p = r.pages[i]
            txt = (p.extract_text() or "").strip()
            try:
                imgs = len(p.images)
            except Exception:
                imgs = -1
            try:
                ff = len(p.get("/Annots") or [])
            except Exception:
                ff = 0
            if len(txt) > 40:
                v = "typed text"
            elif imgs != 0:
                v = "scanned image"
            else:
                v = "empty"
            kinds[v] += 1
            lines.append(f"{i + 1:>5} | {len(txt):>16} | {imgs:>6} | {ff:>11} | {v}")
        except Exception as e:
            kinds["unreadable"] += 1
            lines.append(f"{i + 1:>5} | unreadable: {type(e).__name__}")
    lines += ["", "Summary of inspected pages: " + ", ".join(f"{v} {c}" for k2, v in [(k2, k2) for k2 in kinds] for c in [kinds[k2]] if c) if False else
              "Summary of inspected pages: " + ", ".join(f"{c} x {k2}" for k2, c in kinds.items() if c)]
    # sample file
    pick = sorted({0, min(1, n - 1), min(2, n - 1)} | {int(n * f) for f in (0.2, 0.4, 0.6, 0.8)} | {n - 1})
    w = PdfWriter()
    out_pdf = os.path.join(a.out, "probe_samples.pdf")
    total = 0
    used = []
    for i in pick:
        w.add_page(r.pages[i]); used.append(i + 1)
        with open(out_pdf, "wb") as f:
            w.write(f)
        total = os.path.getsize(out_pdf) / 1e6
        if total > a.max_mb:
            break
    lines += ["", f"Sample file: {out_pdf}  ({total:.1f} MB, pages {used} of the original)"]
    if total > 25:
        lines.append("The sample is big (scans are heavy). If you cannot upload it, run again with --max-mb 10 "
                     "or send just the report.")
    rep = os.path.join(a.out, "probe_report.txt")
    open(rep, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("\n".join(lines)); print(f"\nReport saved: {rep}")

if __name__ == "__main__":
    main()
