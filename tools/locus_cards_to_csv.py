#!/usr/bin/env python3
"""Turn a locus-card PDF into two CSV files (loci and baskets) without opening the toolkit.

    python tools/locus_cards_to_csv.py "C:/Users/you/Downloads/tik_hafira_A_9999_2025_LOCUS_CARDS.pdf"

Needs:  pip install pdfplumber pypdf
Writes next to the PDF:  <name>_loci.csv (one row per locus), <name>_baskets.csv (one row per basket), <name>_joined.csv
(one row per basket with its locus fields repeated: what File > Import loads). Excel-friendly (UTF-8 with BOM).
The PDF is only read, never changed. Takes about 2 minutes for 1,000 pages.
"""
import csv, os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from engines import locus_cards as lc


def write(path, cols, rows):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader(); w.writerows(rows)


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    pdf = sys.argv[1]
    base = os.path.splitext(pdf)[0]
    t0 = time.time()

    def prog(i, n):
        print(f"\r  page {i} of {n}   {time.time() - t0:5.0f} s", end="", flush=True)
    try:
        loci, baskets, notes = lc.read_cards(pdf, progress=prog)
    except ImportError:
        sys.exit("Needs pdfplumber:  pip install pdfplumber pypdf")
    print()
    write(base + "_loci.csv", lc.LOCUS_COLS, loci)
    write(base + "_baskets.csv", lc.BASKET_COLS, baskets)
    write(base + "_joined.csv", lc.ROW_COLS, lc.cards_to_rows(loci, baskets))
    print(f"{len(loci)} loci, {len(baskets)} baskets")
    for n in notes:
        print("NOTE:", n)
    print("Written:", base + "_loci.csv", base + "_baskets.csv", base + "_joined.csv", sep="\n  ")


if __name__ == "__main__":
    main()
