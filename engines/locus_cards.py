"""Reader for "Locus card" PDFs (one card per excavation locus, exported from a field database, with a basket table).

Card layout (verified on 8 sample pages of an Israel Antiquities Authority export, Kfar Kasem 2025):
  title "Locus <id>"; attribute block (Final Locus, Square, Area, Date opening/closing, Upper/Lower level, Loci above/below,
  Type, Subtype, Unit, Phase, Locus cut by / cuts into / adjoins); Description; table of baskets. A locus with many baskets
  continues on further pages that repeat only the title and the table.

The cards have a text layer, so no OCR is involved: words are read with their page positions (pdfplumber) and put into
columns. Nothing is guessed: text that does not fit a known field is kept in the description of the locus or basket.
read_cards(path, progress) -> (loci, baskets, notes); cards_to_rows(...) joins them into one row per basket.
"""
import os
import re

LOCUS_COLS = ["locus", "locus_alt", "plan_image", "photo_image", "area", "square", "final_locus", "date_opening", "date_closing",
              "upper_level", "upper_level_mark", "lower_level", "lower_level_mark", "loci_above", "loci_below",
              "locus_type", "locus_subtype", "unit", "phase", "cut_by", "cuts_into", "adjoins",
              "locus_description", "first_page", "last_page"]
BASKET_COLS = ["locus", "basket", "basket_date", "basket_type", "opening_level", "closing_level", "sifted",
               "sherd_no", "storage", "basket_description", "page"]
ROW_COLS = [c for c in LOCUS_COLS if c not in ("first_page", "last_page")] + BASKET_COLS[1:]

LEFT = {"Final Locus": "final_locus", "Square": "square", "Area": "area", "Date opening": "date_opening",
        "Date closing": "date_closing", "Loci above": "loci_above", "Loci below": "loci_below"}
RIGHT = {"Type": "locus_type", "Subtype": "locus_subtype", "Unit": "unit", "Phase": "phase",
         "Locus cut by": "cut_by", "Locus cuts into": "cuts_into", "Locus adjoins": "adjoins"}
STOP_LABELS = {"Plan", "Attributes", "Basket#", "Photograph"}
# basket table columns (x of the words, in PDF points)
COLS = [("basket", 0, 62), ("basket_date", 62, 115), ("basket_type", 115, 180), ("opening_level", 180, 255),
        ("closing_level", 255, 312), ("sifted", 312, 347), ("sherd_no", 347, 380), ("storage", 380, 428),
        ("basket_description", 428, 10000)]
DATE = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{2}|\d{4})$")
DASHES = {"–", "-", "—", "‒"}


class CardError(Exception):
    pass


class Cancelled(Exception):
    pass


def _iso(s):
    m = DATE.match(s.strip())
    if not m:
        return s.strip()
    d, mo, y = m.groups()
    y = ("20" + y) if len(y) == 2 else y
    return f"{y}-{int(mo):02d}-{int(d):02d}"


def _clean(s):
    s = " ".join(s.split())
    return "" if s in DASHES else s


def _lines(words, tol=3):
    out = []
    for w in sorted(words, key=lambda w: (round(w["top"]), w["x0"])):
        if out and abs(out[-1][0] - w["top"]) <= tol:
            out[-1][1].append(w)
        else:
            out.append([w["top"], [w]])
    return [(t, sorted(ws, key=lambda w: w["x0"])) for t, ws in out]


def _join(ws):
    return " ".join(w["text"] for w in ws)


def _level(text):
    """'69.18 [1×]' -> ('69.18', '1×')"""
    m = re.match(r"^\s*(\S*?)\s*(?:\[(.*?)\])?\s*$", text)
    return (m.group(1), m.group(2) or "") if m else (text, "")


def parse_page(page):
    """One PDF page -> dict(title, attrs, description, baskets). attrs is {} on a continuation page."""
    words = page.extract_words(extra_attrs=["size"])
    if not words:
        return None
    lines = _lines(words)
    title = None
    for t, ws in lines:
        if ws[0]["text"] == "Locus" and ws[0]["size"] > 12 and len(ws) > 1:
            title = _join(ws[1:])
            break
    if title is None:
        return None
    attrs, desc_parts = {}, []
    # ----- attribute block
    start = next((i for i, (t, ws) in enumerate(lines) if _join(ws[:2]) == "Final Locus" and ws[0]["x0"] < 40), None)
    if start is not None:
        entries = {}
        cur = None
        for t, ws in lines[start:]:
            lab_l = _join([w for w in ws if w["x0"] < 90])
            if ws[0]["text"] in STOP_LABELS or lab_l == "Description":
                break
            if lab_l in LEFT:
                cur = LEFT[lab_l]
                entries[cur] = []
            vals = [w for w in ws if 90 <= w["x0"] < 295]
            if cur and vals:
                entries[cur].extend(vals)
        for key, ws in entries.items():
            if key in ("date_opening", "date_closing"):
                d = [w for w in ws if w["x0"] < 155]
                rest = [w for w in ws if w["x0"] >= 155 and w["text"].lower() not in ("upper", "lower", "level")]
                attrs[key] = _iso(_join(d))
                v, mark = _level(_join(rest))
                attrs["upper_level" if key == "date_opening" else "lower_level"] = _clean(v)
                attrs[("upper_level" if key == "date_opening" else "lower_level") + "_mark"] = mark
            else:
                attrs[key] = _clean(_join(ws))
        rcur = None
        rent = {}
        for t, ws in lines[start:]:
            lab_r = _join([w for w in ws if 295 <= w["x0"] < 370])
            if lab_r in RIGHT:
                rcur = RIGHT[lab_r]
                rent[rcur] = []
            elif lab_r:
                if lab_r in STOP_LABELS:
                    rcur = None
                continue
            vals = [w for w in ws if w["x0"] >= 370]
            if rcur and vals:
                rent[rcur].extend(vals)
        for k, ws in rent.items():
            attrs[k] = _clean(_join(ws))
    # ----- description
    for i, (t, ws) in enumerate(lines):
        if _join([w for w in ws if w["x0"] < 90]) == "Description" and ws[0]["x0"] < 40:
            for t2, ws2 in lines[i:]:
                if (t2 != t and ws2[0]["text"] in STOP_LABELS and ws2[0]["x0"] < 40) or t2 > 765:
                    break
                if t2 != t and ws2[0]["x0"] < 50 and DATE.match(next((w["text"] for w in ws2 if 62 <= w["x0"] < 115), "")):
                    break
                desc_parts.extend(w for w in ws2 if w["x0"] >= 90)
            break
    description = _clean(_join(desc_parts))
    if description == "[no description available]":
        description = ""
    # ----- baskets
    baskets, cur = [], None
    for t, ws in lines:
        if t > 765:
            break
        first = ws[0]
        is_row = first["x0"] < 50 and re.search(r"\d", first["text"]) and DATE.match(next((w["text"] for w in ws if 62 <= w["x0"] < 115), "") or "x")
        if is_row:
            cur = {c: [] for c, _, _ in COLS}
            baskets.append(cur)
        elif cur is None or first["x0"] < 40:       # header / labels / other text above the table
            cur = None if first["x0"] < 40 else cur
            continue
        for w in ws:
            for name, a, b in COLS:
                if a <= w["x0"] < b:
                    cur[name].append(w["text"])
                    break
    out = []
    for b in baskets:
        row = {k: " ".join(v) for k, v in b.items()}
        row["basket_date"] = _iso(row["basket_date"])
        for k in ("opening_level", "closing_level"):
            row[k] = _clean(row[k])
        # sifted / storage hold + or - marks in the export: kept exactly as printed (a minus is information there)
        out.append(row)
    return {"title": title, "attrs": attrs, "description": description, "baskets": out}


def _safe(name):
    return re.sub(r"[^0-9A-Za-z_.-]+", "_", name).strip("_") or "locus"


def save_images(page, out_dir, locus_id, rel_dir):
    """Save the plan drawing and the photograph of a card as JPEG files. The logo (top of the page) is skipped.
    Returns {'plan_image': full path or '', 'photo_image': ...} (full, so the row-detail window finds the file wherever the program runs from). The page's pictures are Flate-compressed RGB
    bitmaps; they are decoded and saved as JPEG (about a tenth of the size)."""
    from PIL import Image
    found = {"plan_image": "", "photo_image": ""}
    for im in page.images:
        if im["top"] < 90:
            continue                                         # logo
        key = "plan_image" if im["x0"] < 300 else "photo_image"
        if found[key]:
            continue
        w, h = im["srcsize"]
        st = im["stream"]
        bpc = st.attrs.get("BitsPerComponent", 8)
        cs = str(st.attrs.get("ColorSpace"))
        if bpc != 8 or "DeviceRGB" not in cs and "DeviceGray" not in cs:
            continue
        data = st.get_data()
        mode = "RGB" if "RGB" in cs else "L"
        if len(data) < w * h * (3 if mode == "RGB" else 1):
            continue
        img = Image.frombytes(mode, (w, h), data[: w * h * (3 if mode == "RGB" else 1)])
        os.makedirs(out_dir, exist_ok=True)
        fname = f"{_safe(locus_id)}_{'plan' if key == 'plan_image' else 'photo'}.jpg"
        img.save(os.path.join(out_dir, fname), "JPEG", quality=85)
        found[key] = os.path.join(rel_dir, fname)
    return found


def read_cards(path, progress=None, max_pages=None, images_dir=None, cancel=None):
    """Read every card. progress(done, total) is called now and then; cancel() returning True stops with Cancelled.
    images_dir: when given, the plan and photograph of each card are saved there as JPEG (paths go into the locus row).
    Memory stays small: pdfminer keeps every object it has read, so that cache is emptied after each page."""
    try:
        import pdfplumber
    except ImportError:
        raise ImportError("pdfplumber")
    loci, baskets, notes = [], [], []
    cur = None
    skipped = []
    img_fail = []
    with pdfplumber.open(path) as pdf:
        total = len(pdf.pages) if max_pages is None else min(max_pages, len(pdf.pages))
        for i in range(total):
            if cancel is not None and cancel():
                raise Cancelled()
            page = pdf.pages[i]
            try:
                res = parse_page(page)
            except Exception as e:           # one bad page must not lose the other 1,000
                res = None
                skipped.append((i + 1, type(e).__name__))
            else:
                if res is not None and images_dir:
                    try:
                        res["images"] = save_images(page, images_dir, res["title"].split()[0], os.path.abspath(images_dir))
                    except Exception as e:
                        res["images"] = {}
                        img_fail.append((i + 1, type(e).__name__))
            finally:
                if hasattr(page, "flush_cache"):
                    page.flush_cache()
                try:
                    pdf.doc._cached_objs.clear()
                except Exception:
                    pass
            if res is None:
                if not skipped or skipped[-1][0] != i + 1:
                    skipped.append((i + 1, "no locus title"))
            else:
                title = res["title"]
                m = re.match(r"^(\S+)\s*(?:\[(.*?)\])?\s*$", title)
                lid, alt = (m.group(1), m.group(2) or "") if m else (title, "")
                if cur is not None and cur["locus"] == lid and not res["attrs"]:
                    cur["last_page"] = i + 1                      # continuation of the same locus
                else:
                    cur = {c: "" for c in LOCUS_COLS}
                    cur.update(res["attrs"])
                    cur.update(res.get("images", {}))
                    cur.update(locus=lid, locus_alt=alt, locus_description=res["description"],
                               first_page=i + 1, last_page=i + 1)
                    loci.append(cur)
                for b in res["baskets"]:
                    b.update(locus=lid, page=i + 1)
                    baskets.append(b)
            if progress and (i % 10 == 0 or i + 1 == total):
                progress(i + 1, total)
    if skipped:
        pages = ", ".join(str(p) for p, _ in skipped[:15]) + (" ..." if len(skipped) > 15 else "")
        notes.append(f"{len(skipped)} page(s) were not locus cards or could not be read and were skipped: pages {pages}.")
    if img_fail:
        notes.append(f"Pictures could not be saved on {len(img_fail)} page(s) (first: page {img_fail[0][0]}).")
    if images_dir:
        n_img = sum(1 for l in loci if l["plan_image"] or l["photo_image"])
        notes.append(f"Pictures: plan and photograph of {n_img} cards saved as JPEG in {images_dir}.")
    return loci, baskets, notes


def cards_to_rows(loci, baskets):
    """One row per basket with its locus fields repeated; a locus with no baskets gets one row of its own."""
    by = {}
    for b in baskets:
        by.setdefault(b["locus"], []).append(b)
    rows = []
    for L in loci:
        bl = by.get(L["locus"], [])
        base = {c: L.get(c, "") for c in LOCUS_COLS if c not in ("first_page", "last_page")}
        if not bl:
            r = dict(base); r.update({c: "" for c in BASKET_COLS[1:]}); r["page"] = str(L["first_page"]); rows.append(r)
        for b in bl:
            r = dict(base); r.update({c: b.get(c, "") for c in BASKET_COLS[1:]}); r["page"] = str(b.get("page", "")); rows.append(r)
    return rows


def looks_like_cards(reader):
    """True when the first pages of an open pypdf reader look like locus cards (cheap check used for detection)."""
    try:
        for i in range(min(3, len(reader.pages))):
            t = reader.pages[i].extract_text() or ""
            if re.match(r"\s*Locus\s+\S+", t) and ("Final Locus" in t or "Basket#" in t or "Loci above" in t):
                return True
    except Exception:
        return False
    return False
