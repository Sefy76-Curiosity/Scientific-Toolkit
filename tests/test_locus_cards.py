"""Locus-card PDF reader: builds cards with the same layout (positions) as the real export and reads them back.
Needs pdfplumber + reportlab (skipped otherwise). Run: python tests/test_locus_cards.py"""
import os, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
try:
    import pdfplumber, pypdf
    from reportlab.pdfgen import canvas
except ImportError as e:
    print("SKIP:", e); sys.exit(0)
from engines import locus_cards as lc, file_readers as fr

fails = []
def check(c, m):
    print(("ok   " if c else "FAIL ") + m)
    if not c: fails.append(m)

H = 842
def T(c, x, top, text, size=10):
    c.setFont("Helvetica", size); c.drawString(x, H - top - size * 0.8, text)

def card(c, title, attrs=None, desc="", baskets=(), header=True, squares_extra=()):
    T(c, 24, 29, "Locus", 14); T(c, 69, 29, title, 14)
    if attrs:
        L = [("Final Locus", attrs["final"]), ("Square", attrs["square"]), ("Area", attrs["area"]),
             ("Date opening", attrs["d1"]), ("Date closing", attrs["d2"]), ("Loci above", attrs["above"]),
             ("Loci below", attrs["below"])]
        top = 71
        for i, (lab, val) in enumerate(L):
            T(c, 24, top, lab); T(c, 94, top, val)
            if lab == "Square":
                for extra in squares_extra:
                    top += 14; T(c, 94, top, extra)
            top += 14
            if lab == "Date opening": T(c, 159, top - 14, "Upper level"); T(c, 221, top - 14, attrs["up"])
            if lab == "Date closing": T(c, 159, top - 14, "Lower level"); T(c, 221, top - 14, attrs["lo"])
        R = [("Type", attrs["type"]), ("Subtype", attrs["sub"]), ("Unit", "n.a."), ("Phase", "n.a."),
             ("Locus cut by", "–"), ("Locus cuts into", "–"), ("Locus adjoins", attrs["adj"])]
        for i, (lab, val) in enumerate(R):
            T(c, 303, 71 + 14 * i, lab); T(c, 373, 71 + 14 * i, val)
        T(c, 24, 179, "Plan"); T(c, 301, 179, "Photograph"); T(c, 24, 388, "Attributes")
        T(c, 24, 411, "Description"); T(c, 94, 411, desc or "")
    if header:
        for x, t in ((24, "Basket#"), (65, "Date"), (118, "Type"), (165, "Opening level"), (241, "Closing level"),
                     (318, "Sifted"), (348, "Sherd#"), (384, "Storage"), (430, "Description")):
            T(c, x, 440, t)
    top = 462 if header else 120
    for b in baskets:
        T(c, 24, top, b[0]); T(c, 65, top, b[1]); T(c, 118, top, b[2])
        if b[3]: T(c, 186, top, b[3])
        if b[4]: T(c, 262, top, b[4])
        if b[5]: T(c, 399, top, b[5])
        for k, line in enumerate(b[6]):
            T(c, 432, top + 13 * k, line)
        top += 20 + 13 * max(len(b[6]) - 1, 0)
    T(c, 24, 781, "Kfar khata, Kfar Kasem"); T(c, 514, 781, "A-9999/2025")
    c.showPage()

tmp = tempfile.mkdtemp(); p = os.path.join(tmp, "cards.pdf")
c = canvas.Canvas(p, pagesize=(595, 842))
A = dict(final="–", square="8D and 9D", area="A", d1="17/02/2025", d2="10/03/2025", above="–", below="91, 165",
         up="69.18 [1×]", lo="68.81 [1×]", type="Soil Feature", sub="Top Soil", adj="–")
card(c, "51", A, "Opening locus for topsoil.", [
    ("1501", "17/02/25", "Pottery", "69.18", "69.01", "-", ["First layer", "35; BS, tabun"]),
    ("1514", "17/02/25", "Stone", "69.18", "69.01", "", ["Tesserae [1] •"])])
card(c, "51", None, "", [("1554", "19/02/25", "Stone", "69.11", "68.85", "+", ["Tesserae [12]"])], header=False)
B = dict(A, final="W297", square="14E", d1="17/04/2025", d2="20/11/2025", up="–", lo="–", type="Wall", sub="Wall",
         adj="W260", below="–")
card(c, "W297 [W259]", B, "")
C = dict(A, square="10B, 10C, 10D", d1="01/01/2025")
card(c, "7", C, "Many squares.", [("9", "03/03/25", "Coin", "", "", "", [])], squares_extra=("11B, 11C, 12D",))
c.save()

loci, baskets, notes = lc.read_cards(p)
check([l["locus"] for l in loci] == ["51", "W297", "7"], f"3 loci, continuation page merged ({[l['locus'] for l in loci]})")
L51 = loci[0]
check(L51["first_page"] == 1 and L51["last_page"] == 2, "locus 51 spans pages 1-2")
check(L51["date_opening"] == "2025-02-17" and L51["upper_level"] == "69.18" and L51["upper_level_mark"] == "1×", "dates to ISO, level split from [1×]")
check(L51["loci_below"] == "91, 165" and L51["loci_above"] == "" and L51["final_locus"] == "", "dash means empty; lists kept")
check(L51["locus_type"] == "Soil Feature" and L51["locus_subtype"] == "Top Soil", "right-hand attributes")
check(L51["locus_description"] == "Opening locus for topsoil.", "description stops before the basket header")
check(loci[1]["locus_alt"] == "W259" and loci[1]["final_locus"] == "W297" and loci[1]["adjoins"] == "W260", "alternative id in brackets, adjoins")
check(loci[2]["square"] == "10B, 10C, 10D 11B, 11C, 12D", "wrapped square list joined")
check([b["basket"] for b in baskets] == ["1501", "1514", "1554", "9"], f"baskets {[b['basket'] for b in baskets]}")
b = baskets[0]
check(b["basket_date"] == "2025-02-17" and b["opening_level"] == "69.18" and b["closing_level"] == "69.01", "basket date and levels")
check(b["storage"] == "-" and b["basket_description"] == "First layer 35; BS, tabun", "wrapped description kept whole")
check(baskets[2]["locus"] == "51" and baskets[2]["page"] == 2, "basket on continuation page belongs to its locus")
rows = lc.cards_to_rows(loci, baskets)
check(len(rows) == 4 + 1, f"rows: one per basket + one for the locus without baskets ({len(rows)})")
check(set(rows[0]) == set(lc.ROW_COLS), "same columns on every row")

res = fr.read_table(p)
check(res.kind == "pdf" and len(res.rows) == 5 and any("Locus cards" in n for n in res.notes), "file_readers.read_table recognises the cards")
seen = []
fr.set_progress(lambda d, t: seen.append((d, t))); fr.read_table(p); fr.set_progress(None)
check(seen and seen[-1] == (4, 4), f"progress reaches the last page {seen[-1:]}")

# a PDF page that is not a card is skipped and reported, the rest still reads
p2 = os.path.join(tmp, "mixed.pdf"); c = canvas.Canvas(p2, pagesize=(595, 842))
card(c, "51", A, "x", [("1501", "17/02/25", "Pottery", "", "", "", [])])
T(c, 72, 72, "Some other page"); c.showPage(); c.save()
l2, b2, n2 = lc.read_cards(p2)
check(len(l2) == 1 and any("skipped" in n for n in n2), "non-card page skipped and reported")

# ---- pictures: plan (left) and photograph (right) saved as JPEG, logo (top right) skipped
from PIL import Image
import numpy as np
p3 = os.path.join(tmp, "pics.pdf"); c = canvas.Canvas(p3, pagesize=(595, 842))
for name, xy in (("logo.png", (420, 18, 152, 35)), ("plan.png", (94, 177, 198, 198)), ("photo.png", (373, 177, 198, 148))):
    Image.fromarray((np.random.rand(60, 80, 3) * 255).astype("uint8")).save(os.path.join(tmp, name))
T(c, 24, 29, "Locus", 14); T(c, 69, 29, "51", 14)
for i, (a, b) in enumerate((("Final Locus", "–"), ("Square", "8D"), ("Area", "A"))): T(c, 24, 71 + 14 * i, a); T(c, 94, 71 + 14 * i, b)
for name, (x, top, w, h) in (("logo.png", (420, 18, 152, 35)), ("plan.png", (94, 177, 198, 198)), ("photo.png", (373, 177, 198, 148))):
    c.drawImage(os.path.join(tmp, name), x, 842 - top - h, w, h)
c.showPage(); c.save()
imgdir = os.path.join(tmp, "pics_images")
l3, b3, n3 = lc.read_cards(p3, images_dir=imgdir)
check(sorted(os.listdir(imgdir)) == ["51_photo.jpg", "51_plan.jpg"], f"plan and photo saved, logo skipped ({sorted(os.listdir(imgdir))})")
check(l3[0]["plan_image"] == os.path.join(os.path.abspath(imgdir), "51_plan.jpg") and os.path.isfile(l3[0]["plan_image"]) and l3[0]["photo_image"] == os.path.join(os.path.abspath(imgdir), "51_photo.jpg"), "paths stored in the locus row")
check(Image.open(os.path.join(imgdir, "51_plan.jpg")).size == (80, 60), "picture content intact")
# cancel
try:
    lc.read_cards(p, cancel=lambda: True); ok = False
except lc.Cancelled:
    ok = True
check(ok, "cancel stops the reading")
fr.set_progress(None, cancel=lambda: True)
try:
    fr.read_table(p); ok = False
except fr.ReadCancelled:
    ok = True
finally:
    fr.set_progress(None)
check(ok, "file_readers raises ReadCancelled")
print("ALL OK" if not fails else "FAILED %d" % len(fails)); sys.exit(1 if fails else 0)
