"""
Chicken body-part representation, MNE / MAU / MNI and chicken ageing reference data.

Only data that was checked against its source is stored here, and every table carries its
source and a verification status:

  PRIMARY   the full text of the source was read for this value
  SECONDARY the formula/definition is stated in peer-reviewed papers that cite the original;
            the original (Binford 1984, Lyman 1994, Ericson 1987) was not read, so check the
            page numbers before citing the original
  ANATOMY   follows from bilateral anatomy; no page-cited table was found

Nothing for sheep/goat/cattle divisors or Payne/Grant/Greenfield & Arnold age tables is stored:
those tables could not be read, and they are deliberately left out rather than typed from memory.
"""
import math
import re
from collections import Counter, defaultdict

# ───────────────────────────── sources ──────────────────────────────────────
SOURCES = {
    "doherty2021": "Doherty, S.P., Foster, A., Best, J., Hamilton-Dyer, S., Morris, J., Sadler, P., "
                   "Skelton, C., Smallman, R., Woldekiros, H., Thomas, R. & Sykes, N. 2021. Estimating "
                   "the age of domestic fowl (Gallus gallus domesticus L. 1758) cockerels through spur "
                   "development. International Journal of Osteoarchaeology 31(5):770-781. "
                   "doi:10.1002/oa.2988",
    "perrygal2015": "Perry-Gal, L., Erlich, A., Gilboa, A. & Bar-Oz, G. 2015. Earliest economic "
                    "exploitation of chicken outside East Asia: Evidence from the Hellenistic Southern "
                    "Levant. PNAS 112(32):9849-9854. doi:10.1073/pnas.1504236112",
    "marom2019": "Marom, N., Meiri, M., Tepper, Y., Erickson-Gini, T., Reshef, H., Weissbrod, L. & "
                 "Bar-Oz, G. 2019. Zooarchaeology of the social and economic upheavals in the Late "
                 "Antique-Early Islamic sequence of the Negev Desert. Scientific Reports 9:6702. "
                 "doi:10.1038/s41598-019-43169-8",
    "bohmer2015": "Bohmer, C., Rauhut, O.W.M. & Worheide, G. 2015. Correlation between Hox code and "
                  "vertebral morphology in archosaurs. Proc. R. Soc. B 282:20150077. "
                  "doi:10.1098/rspb.2015.0077",
    "rashid2020": "Rashid, D.J. et al. 2020. Distal spinal nerve development and divergence of avian "
                  "groups. Scientific Reports 10:6303. doi:10.1038/s41598-020-63264-5",
    "ericson1987": "Ericson, P.G.P. 1987. Interpretations of archaeological bird remains: a taphonomic "
                   "approach. Journal of Archaeological Science 14:65-75.",
    "lyman1994": "Lyman, R.L. 1994. Quantitative units and terminology in zooarchaeology. American "
                 "Antiquity 59(1):36-71. doi:10.2307/3085500",
    "binford1984": "Binford, L.R. 1984. Faunal Remains from Klasies River Mouth. Academic Press.",
}

# ───────────────────── element names and groups ─────────────────────────────
# canonical element -> (group, divisor, divisor_source, status)
#   divisor = number of times the element occurs in one complete bird (None = no verified divisor)
_PAIRED = ("coracoid", "scapula", "humerus", "radius", "ulna", "carpometacarpus",
           "femur", "tibiotarsus", "tarsometatarsus")
CHICKEN_ELEMENTS = {}
for _e in ("humerus", "radius", "ulna", "carpometacarpus"):
    CHICKEN_ELEMENTS[_e] = ("wing", 2, "paired limb bone (bilateral anatomy)", "ANATOMY")
for _e in ("femur", "tibiotarsus", "tarsometatarsus"):
    CHICKEN_ELEMENTS[_e] = ("leg", 2, "paired limb bone (bilateral anatomy)", "ANATOMY")
for _e in ("coracoid", "scapula"):
    CHICKEN_ELEMENTS[_e] = ("girdle", 2, "paired girdle bone (bilateral anatomy)", "ANATOMY")
CHICKEN_ELEMENTS.update({
    "furcula":      ("girdle", 1, "single bone (anatomy)", "ANATOMY"),
    "sternum":      ("axial", 1, "single bone (anatomy)", "ANATOMY"),
    "synsacrum":    ("axial", 1, "single fused bone (anatomy)", "ANATOMY"),
    "pygostyle":    ("axial", 1, "Rashid et al. 2020 (pygostyle, fused from 4 vertebrae)", "PRIMARY"),
    "cervical vertebra": ("axial", 14, "Bohmer et al. 2015 (14 cervical vertebrae)", "PRIMARY"),
    "caudal vertebra":   ("axial", 5, "Rashid et al. 2020 (5 free caudal vertebrae; authors note breed variability)",
                          "PRIMARY"),
    # no verified divisor (sources conflict or none found) - counted, but no MAU
    "thoracic vertebra": ("axial", None, "NOT VERIFIED: sources disagree (7 vs 11); needs Baumel et al. 1993", "PROVISIONAL"),
    "vertebra":          ("axial", None, "level not recorded - no divisor", "PROVISIONAL"),
    "rib":               ("axial", None, "NOT FOUND in a citable source", "PROVISIONAL"),
    "phalanx":           ("unassigned", None, "NOT FOUND in a citable source", ""),
    "cranium":           ("axial", 1, "single bone (anatomy)", "ANATOMY"),
    "mandible":          ("axial", None, "no verified divisor", ""),
    "pelvis":            ("pelvic", None, "pelvic girdle is fused to the synsacrum; no verified divisor", ""),
    "fibula":            ("leg", 2, "paired bone (anatomy)", "ANATOMY"),
})

_ELEMENT_WORDS = [  # (regex, canonical)
    (r"carpometacarp|\bcmc\b",           "carpometacarpus"),
    (r"tarsometatars|\btmt\b",           "tarsometatarsus"),
    (r"tibiotars|\btibia\b",             "tibiotarsus"),
    (r"humer",                           "humerus"),
    (r"\bradius",                        "radius"),
    (r"\bulna",                          "ulna"),
    (r"femur|femora",                    "femur"),
    (r"fibula",                          "fibula"),
    (r"coracoid",                        "coracoid"),
    (r"scapula",                         "scapula"),
    (r"furcula|wishbone",                "furcula"),
    (r"sternum|keel",                    "sternum"),
    (r"synsacr|sacrum",                  "synsacrum"),
    (r"pygostyle",                       "pygostyle"),
    (r"cervical",                        "cervical vertebra"),
    (r"thoracic|dorsal vert",            "thoracic vertebra"),
    (r"caudal",                          "caudal vertebra"),
    (r"vertebra",                        "vertebra"),
    (r"\brib",                           "rib"),
    (r"phalan",                          "phalanx"),
    (r"skull|crani",                     "cranium"),
    (r"mandib",                          "mandible"),
    (r"pelvis|ilium|ischium|pubis",      "pelvis"),
]


def is_chicken(taxon):
    return bool(re.search(r"\bgallus\b|chicken|\bfowl\b", str(taxon or "").lower()))


def canonical_element(raw):
    """Canonical chicken element name, or None (blank / 'long bone' / unknown)."""
    t = str(raw or "").lower().strip()
    if not t:
        return None
    for pat, name in _ELEMENT_WORDS:
        if re.search(pat, t):
            return name
    return None


def zones_from_portion(raw):
    """Which of proximal / shaft / distal a 'portion' note covers. Free text is accepted:
    'Proximal + shaft', 'distal +end', 'complete'.  Unreadable notes give {'unspecified'}."""
    t = str(raw or "").lower()
    if not t.strip():
        return {"unspecified"}
    if re.search(r"complete|whole|entire", t) and not re.search(r"in ?complete", t):
        return {"proximal", "shaft", "distal"}
    z = set()
    if re.search(r"prox", t):
        z.add("proximal")
    if re.search(r"dist", t):
        z.add("distal")
    if re.search(r"shaft|middle|mid", t):
        z.add("shaft")
    return z or {"unspecified"}


def _side(raw):
    t = str(raw or "").lower().strip()
    if t in ("l", "left", "lt", "sin", "sinistral"):
        return "L"
    if t in ("r", "right", "rt", "dex", "dextral"):
        return "R"
    return ""


# ─────────────────────────── MNE / MAU / MNI ────────────────────────────────
def mne_table(rows):
    """
    One row per chicken element.

    NISP  specimens identified to the element.
    MNE   minimum number of elements: the larger of
            (a) the count of the most frequent zone (proximal / shaft / distal / unspecified),
                sides ignored, and
            (b) the most frequent zone on the left plus the most frequent zone on the right,
                when sides are recorded.
          Both are lower bounds; the larger is the tighter one.  A specimen that covers two
          zones (proximal + shaft) counts once in each zone.
    MAU   MNE / divisor (the number of times the element occurs in one bird); blank when no
          verified divisor exists.
    %MAU  MAU / largest MAU x 100.
    MNI_blind  ceil(MAU): number of birds needed if no side information is used.
    MNI_sided  larger of the left and right zone counts (needs recorded sides).

    Formula status: SECONDARY (see module docstring).
    """
    per = defaultdict(lambda: {"nisp": 0, "zone": Counter(), "L": Counter(), "R": Counter(),
                               "sided": 0})
    skipped = Counter()
    for r in rows:
        if not is_chicken(r.get("taxon") or r.get("species")):
            continue
        el = canonical_element(r.get("element"))
        if el is None:
            skipped[str(r.get("element") or "(no element recorded)")] += 1
            continue
        d = per[el]
        d["nisp"] += 1
        zones = zones_from_portion(r.get("portion"))
        side = _side(r.get("side"))
        for z in zones:
            d["zone"][z] += 1
            if side:
                d[side][z] += 1
        if side:
            d["sided"] += 1
    out = []
    for el, d in per.items():
        blind = max(d["zone"].values()) if d["zone"] else 0
        sided = (max(d["L"].values()) if d["L"] else 0) + (max(d["R"].values()) if d["R"] else 0)
        mne = max(blind, sided)
        group, divisor, dsrc, status = CHICKEN_ELEMENTS.get(el, ("unassigned", None, "", ""))
        mau = (mne / divisor) if divisor else None
        out.append({
            "element": el, "group": group, "NISP": d["nisp"], "MNE": mne,
            "divisor": divisor, "MAU": mau, "divisor_source": dsrc, "divisor_status": status,
            "MNE_left": max(d["L"].values()) if d["L"] else 0,
            "MNE_right": max(d["R"].values()) if d["R"] else 0,
            "sided_specimens": d["sided"],
            "zones": dict(d["zone"]),
        })
    top = max((r["MAU"] for r in out if r["MAU"] is not None), default=0)
    for r in out:
        r["pctMAU"] = (r["MAU"] / top * 100.0) if (r["MAU"] is not None and top) else None
        r["MNI_blind"] = math.ceil(r["MAU"]) if r["MAU"] is not None else None
        r["MNI_sided"] = max(r["MNE_left"], r["MNE_right"]) if r["sided_specimens"] else None
    out.sort(key=lambda x: (-x["NISP"], x["element"]))
    return out, dict(skipped)


def mni_summary(table):
    blind = [r["MNI_blind"] for r in table if r["MNI_blind"] is not None]
    sided = [r["MNI_sided"] for r in table if r["MNI_sided"] is not None]
    return {
        "MNI_blind": max(blind) if blind else None,
        "MNI_sided": max(sided) if sided else None,
        "note": "MNI is for chicken as one group, with no age or size refinement. "
                "Without recorded sides the blind figure is the only one available.",
    }


# ───────────────────────── Ericson wing:leg ratio ───────────────────────────
def ericson_wing_ratio(rows):
    """
    Wing% = NISP(humerus + ulna + carpometacarpus) / [that + NISP(femur + tibiotarsus +
    tarsometatarsus)] x 100  (Ericson 1987; formula confirmed in peer-reviewed secondary
    sources - SECONDARY).  The anatomically expected value is 50%.
    The test used here (exact two-sided binomial against 50%, Wilson 95% interval) is this
    toolkit's choice; the secondary literature uses a Z test or chi-square on the same counts.
    """
    wing_el = {"humerus", "ulna", "carpometacarpus"}
    leg_el = {"femur", "tibiotarsus", "tarsometatarsus"}
    w = l = 0
    for r in rows:
        if not is_chicken(r.get("taxon") or r.get("species")):
            continue
        el = canonical_element(r.get("element"))
        if el in wing_el:
            w += 1
        elif el in leg_el:
            l += 1
    n = w + l
    res = {"wing_NISP": w, "leg_NISP": l, "n": n, "wing_pct": None, "p_vs_50": None,
           "ci95": None, "source": SOURCES["ericson1987"]}
    if n:
        res["wing_pct"] = w / n * 100.0
        try:
            from scipy.stats import binomtest
            res["p_vs_50"] = float(binomtest(w, n, 0.5).pvalue)
        except Exception:
            pass
        z = 1.959964
        ph = w / n
        den = 1 + z * z / n
        cen = (ph + z * z / (2 * n)) / den
        half = z * math.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / den
        res["ci95"] = ((cen - half) * 100.0, (cen + half) * 100.0)
    return res


GROUP_NOTE = ("Wing / leg / girdle / axial grouping is this toolkit's operational scheme built on the "
              "verified six-bone Ericson core; the published sources checked do not define "
              "'girdle' or 'axial' for chicken.")


def body_group_counts(rows):
    c = Counter()
    unassigned = Counter()
    for r in rows:
        if not is_chicken(r.get("taxon") or r.get("species")):
            continue
        el = canonical_element(r.get("element"))
        if el is None:
            unassigned[str(r.get("element") or "(blank)")] += 1
            continue
        c[CHICKEN_ELEMENTS.get(el, ("unassigned",))[0]] += 1
    return dict(c), dict(unassigned)


# ───────────────────────────── ageing data ──────────────────────────────────
# Doherty et al. 2021, Table 1 (p. 771): timing of proximal tarsometatarsus fusion in
# known-age domestic fowl.  PRIMARY (full text read).
TARSOMETATARSUS_FUSION = [
    # breed, n, sex, method, months, original study
    ("Golden Comet", 45, "F", "X-ray", "2.7-3.7", "Hogg 1982"),
    ("Ross broiler", 10, "M", "X-ray", "3.2", "Breugelmans et al. 2007"),
    ("White Leghorn", None, "F", "X-ray", "3.2-3.4", "Hogg 1982"),
    ("White Leghorn", None, "M", "X-ray", "3.7-3.9", "Hogg 1982"),
    ("Rhode Island", None, "M", "X-ray", "3.9-4.6", "Bruce et al. 1946"),
    ("New Hampshire x Barred Rock", 30, "M&F", "X-ray", "4", "Church & Johnson 1964"),
    ("White Leghorn", None, "F", "Gross", "4.5", "Latimer 1927"),
    ("Rhode Island x Light Sussex", 101, "M&F", "Gross", "4.5", "Wilson 1954"),
    ("Rhode Island", 1, "F", "X-ray", "5", "Breugelmans et al. 2007"),
    ("Cross-bred red junglefowl", 17, "F", "Gross", "5", "Thomas et al. 2016"),
    ("Cross-bred red junglefowl", 25, "M", "Gross", "5.9", "Thomas et al. 2016"),
    ("White Leghorn", None, "M", "Gross", "6.5", "Latimer 1927"),
]
TARSOMETATARSUS_FUSION_TEXT = ("Cessation of longitudinal growth and disappearance of the proximal "
                               "growth plate occur between 3 and 6 months, depending on breed "
                               "(Doherty et al. 2021, p. 771). Perry-Gal et al. 2015 cite 19-27 weeks "
                               "for full ossification of the proximal tarsometatarsus (Methods).")

# Doherty et al. 2021, Table 3 (p. 775): known-age MALE tarsometatarsi with spur scar or spur.
# PRIMARY.  (age range in months, n, unspurred, scar, spur)
SPUR_BY_AGE = [
    ("5-6", 7, 6, 1, 0),
    ("7-9", 37, 31, 1, 5),
    ("10-12", 25, 18, 0, 7),
    ("13-15", 9, 6, 0, 3),
    ("18-24", 13, 2, 0, 11),
    ("26-34", 6, 0, 1, 5),
    ("48-60", 5, 1, 1, 3),
    ("72-120", 4, 0, 0, 4),
]
SPUR_NOTES = [
    "Only 14.3% of known-age cockerels aged 5-6 months had a scar or spur; 84.6% at 18-24 months "
    "(Doherty et al. 2021, Table 3). A tarsometatarsus without a spur is therefore NOT evidence of a hen.",
    "Meat cockerels killed at about 4-6 months 'would show no hint of a spur or even a scar' (p. 777).",
    "Spurs also occur in hens (nine small spurred tarsometatarsi in the modern sample suggested females "
    "or bantams).",
    "Medullary bone indicates a laying female; its absence does not identify a male "
    "(Driver 1982; see Doherty et al. 2021).",
    "Data are from modern, mostly British breeds (n = 71 known-age birds).",
    "Bird long bones have no epiphyseal centres of ossification (Doherty et al. 2021, p. 770, citing "
    "Silver 1969): record 'porous / ossified' for the bone ends, not mammal-style fused / unfused.",
]


def spur_index(spur_length_mm, tarsometatarsus_gl_mm):
    """Spur index = (SP / GL) x 100 (Doherty et al. 2021, Equation 1, p. 776).
    SP: spur length up to the shaft, shield excluded; GL: greatest length (Cohen & Serjeantson 1996).
    Correlates with age (r = 0.68) but the paper prints no regression equation, so it is a descriptive
    index, not an age estimator."""
    sp, gl = float(spur_length_mm), float(tarsometatarsus_gl_mm)
    if gl <= 0 or sp < 0:
        raise ValueError("SP must be >= 0 and GL > 0")
    return sp / gl * 100.0


def tarsometatarsus_checklist(rows):
    """How many chicken tarsometatarsi there are and which ageing/sexing columns are missing."""
    tmt = [r for r in rows if is_chicken(r.get("taxon") or r.get("species"))
           and canonical_element(r.get("element")) == "tarsometatarsus"]
    needed = {"spur": "spur / scar / none", "ossification": "ossified / porous",
              "medullary_bone": "present / absent / not checked", "SP": "spur length (mm)",
              "GL": "greatest length (mm)"}
    have = {k: any(str(r.get(k) or "").strip() for r in tmt) for k in needed}
    return {"n_tarsometatarsi": len(tmt), "columns": {k: (needed[k], have[k]) for k in needed}}


def _field(r, *names):
    for n in names:
        v = str(r.get(n) or "").strip().lower()
        if v:
            return v
    return ""


def tarsometatarsus_ageing_summary(rows):
    """
    Tallies of the recorded ageing / sexing columns on chicken tarsometatarsi.
    Reports counts only. 'No spur' is NOT assigned to hens: unspurred specimens are listed as
    'unspurred (sex undetermined)' because young cockerels have no spur or scar (Doherty et al. 2021,
    Table 3). Medullary bone present = laying female; absent is not evidence of a male.
    """
    tmt = [r for r in rows if is_chicken(r.get("taxon") or r.get("species"))
           and canonical_element(r.get("element")) == "tarsometatarsus"]
    out = {"n": len(tmt), "spur": Counter(), "ossification": Counter(), "medullary_bone": Counter(),
           "spur_index": []}
    for r in tmt:
        sp = _field(r, "spur")
        if sp:
            key = ("spur (incl. unfused core)" if "core" in sp or "fused" in sp or sp in ("yes", "present", "spur")
                   else "scar" if "scar" in sp else "unspurred (sex undetermined)"
                   if sp in ("none", "absent", "no") else sp)
            out["spur"][key] += 1
        o = _field(r, "ossification")
        if o:
            out["ossification"][o] += 1
        m = _field(r, "medullary_bone", "medullary bone")
        if m:
            out["medullary_bone"][m] += 1
        try:
            si = spur_index(float(str(r.get("SP")).replace(",", ".")), float(str(r.get("GL")).replace(",", ".")))
            out["spur_index"].append(si)
        except (TypeError, ValueError):
            pass
    return out


def density_test_possible(table, minimum=8):
    """
    Whether a density-mediated attrition test (MAU vs bone density) is reasonable: it needs
    enough element categories with a non-zero count. The cut-off of 8 is a rule of thumb of this
    toolkit, not a published threshold, and no verified chicken bone-density values are shipped,
    so the correlation itself is not computed.
    """
    k = sum(1 for r in table if r.get("MAU") not in (None, 0))
    return {"categories": k, "minimum": minimum, "ok": k >= minimum}


# ─────────────────────────── regional comparison data ───────────────────────
# Perry-Gal et al. 2015 (Maresha, Hellenistic).  PRIMARY.
MARESHA = {
    "chicken NISP": 1092, "share of livestock NISP": "29% (Capra, Ovis, Bos, Sus, Equidae)",
    "average completeness": "85%", "mature (ossification and porosity)": "80.6%",
    "hens (spur criteria)": "64%", "males (cock/capon/cockerel)": "36%",
    "medullary bone": "3 of 30 tested mature bones",
    "cut marks": "6% of remains, mostly dismemberment",
    "body parts": "'relatively high representation of elements from different parts of the body, "
                  "including leg bones, wings, and axial parts' - no counts given",
    "source": SOURCES["perrygal2015"],
}

# Marom et al. 2019, Table 2.  PRIMARY.  (assemblage, period, total NISP, chicken NISP)
NEGEV_CHICKEN = [
    ("Nessana", "Late Byzantine", 141, 10),
    ("Nessana", "Early Islamic", 394, 34),
    ("Halutza (Elusa)", "Byzantine", 443, 20),
    ("Avdat", "Late Roman-Early Byzantine", 486, 45),
    ("Shivta", "Late Byzantine", 143, 5),
    ("Shivta", "Early Islamic", 84, 9),
]


def negev_comparison(rows):
    """Chicken share of this assemblage next to the Negev Byzantine/Early Islamic figures."""
    total = len(rows)
    ch = sum(1 for r in rows if is_chicken(r.get("taxon") or r.get("species")))
    return {
        "this_assemblage": (ch, total, (ch / total * 100.0) if total else None),
        "negev": [(a, p, t, c, c / t * 100.0) for a, p, t, c in NEGEV_CHICKEN],
        "caveat": "Compare only after checking sieving/recovery and context type; counts here are "
                  "specimens in the sheet, not necessarily the whole assemblage.",
        "source": SOURCES["marom2019"],
    }


# ───────────────────────────── the report ───────────────────────────────────
def build_report(rows):
    """Plain-text report of everything above for the specimens given."""
    L = []
    ch = [r for r in rows if is_chicken(r.get("taxon") or r.get("species"))]
    L += ["CHICKEN BODY-PART, MNE / MAU AND AGEING REPORT", "=" * 60,
          f"Specimens in table: {len(rows)}   chicken: {len(ch)}", ""]

    tab, skipped = mne_table(rows)
    L += ["1. ELEMENT REPRESENTATION (MNE, MAU, %MAU)", "-" * 60,
          "MNE = most frequent zone (proximal / shaft / distal), sides summed when recorded.",
          "MAU = MNE / number of times the element occurs in one bird. Elements without a verified",
          "divisor are counted but get no MAU (marked 'n/a').", ""]
    L.append(f"{'element':20}{'NISP':>6}{'MNE':>6}{'divisor':>9}{'MAU':>8}{'%MAU':>8}  status")
    for r in tab:
        mau = f"{r['MAU']:.2f}" if r["MAU"] is not None else "n/a"
        pm = f"{r['pctMAU']:.0f}" if r["pctMAU"] is not None else "n/a"
        dv = str(r["divisor"]) if r["divisor"] else "n/a"
        L.append(f"{r['element']:20}{r['NISP']:>6}{r['MNE']:>6}{dv:>9}{mau:>8}{pm:>8}  "
                 f"{r['divisor_status'] or 'no verified divisor'}")
    if skipped:
        L.append("")
        L.append("Chicken specimens with no usable element name (not in the table): "
                 + ", ".join(f"{k} x{v}" for k, v in skipped.items()))
    dt = density_test_possible(tab)
    L += ["", f"Density-mediated attrition: {dt['categories']} element categories with MAU > 0 "
              f"(rule of thumb: at least {dt['minimum']}); "
              + ("a density correlation is possible but no verified chicken density values are shipped."
                 if dt["ok"] else "too few for a meaningful MAU-density correlation, so none is computed.")]
    m = mni_summary(tab)
    L += ["", f"MNI (chicken, no age/size refinement): {m['MNI_blind']} from MAU (sides ignored)"
          + (f"; {m['MNI_sided']} from recorded sides" if m["MNI_sided"] else
             "; side-based MNI unavailable (no sides recorded)"),
          "Divisors: paired and single bones follow anatomy; cervical vertebrae 14 (Bohmer et al. 2015);",
          "free caudal vertebrae 5 and pygostyle 1 (Rashid et al. 2020). Thoracic vertebrae, ribs and",
          "phalanges have NO verified divisor, so they are counted but not converted to MAU.",
          "Formulas: SECONDARY sources (Binford 1984; Lyman 1994) - confirm page numbers before citing.", ""]

    e = ericson_wing_ratio(rows)
    L += ["2. WING : LEG RATIO (Ericson 1987)", "-" * 60]
    if e["n"]:
        L.append(f"wing NISP (humerus+ulna+carpometacarpus) = {e['wing_NISP']}; "
                 f"leg NISP (femur+tibiotarsus+tarsometatarsus) = {e['leg_NISP']}; n = {e['n']}")
        L.append(f"wing = {e['wing_pct']:.1f}%  (Wilson 95% interval {e['ci95'][0]:.1f}-{e['ci95'][1]:.1f}%)"
                 + (f"; exact binomial p vs 50% = {e['p_vs_50']:.4f}" if e["p_vs_50"] is not None else ""))
        L.append("Anatomically expected: 50%. Ericson read a low wing share as human selection, but later "
                 "work shows anthropogenic assemblages can also be wing-rich: do not treat the ratio alone as proof.")
    else:
        L.append("no chicken wing or leg elements with a recognised name")
    g, un = body_group_counts(rows)
    L += ["", "Body-part groups (NISP): " + ", ".join(f"{k} {v}" for k, v in sorted(g.items())),
          GROUP_NOTE, ""]

    L += ["3. AGEING AND SEXING DATA AVAILABLE", "-" * 60]
    chk = tarsometatarsus_checklist(rows)
    L.append(f"Chicken tarsometatarsi in the table: {chk['n_tarsometatarsi']}")
    for k, (what, have) in chk["columns"].items():
        L.append(f"  column '{k}' ({what}): {'present' if have else 'NOT RECORDED yet'}")
    L += ["", TARSOMETATARSUS_FUSION_TEXT, "", "Spur and spur scar in known-age males (Doherty et al. 2021, Table 3):",
          f"{'age (months)':>14}{'n':>5}{'none':>7}{'scar':>6}{'spur':>6}{'with scar/spur %':>18}"]
    for a, n, u, sc, sp in SPUR_BY_AGE:
        L.append(f"{a:>14}{n:>5}{u:>7}{sc:>6}{sp:>6}{(sc + sp) / n * 100:>17.1f}%")
    sm = tarsometatarsus_ageing_summary(rows)
    if sm["spur"] or sm["ossification"] or sm["medullary_bone"] or sm["spur_index"]:
        L += ["", "Recorded on this sheet (chicken tarsometatarsi):"]
        for k in ("spur", "ossification", "medullary_bone"):
            if sm[k]:
                L.append(f"  {k}: " + ", ".join(f"{a} {b}" for a, b in sm[k].most_common()))
        if sm["spur_index"]:
            si = sm["spur_index"]
            L.append(f"  spur index (SP/GL x 100): n = {len(si)}, mean {sum(si) / len(si):.1f}, "
                     f"range {min(si):.1f}-{max(si):.1f}")
        L.append("  Unspurred specimens cannot be called hens; compare with Table 3 above.")
    L += [""] + [f"- {x}" for x in SPUR_NOTES] + ["Spur index = (SP / GL) x 100 (Doherty et al. 2021, Eq. 1)."]

    L += ["", "4. COMPARANDA", "-" * 60]
    c = negev_comparison(rows)
    a, t, p = c["this_assemblage"]
    L.append(f"This sheet: chicken {a} of {t} specimens = {p:.1f}%" if p is not None else "no specimens")
    for asm, per, tot, cc, pc in c["negev"]:
        L.append(f"  {asm:18}{per:28} chicken {cc:>3} of {tot:>3} = {pc:4.1f}%")
    L.append(c["caveat"])
    L += ["", "Maresha (Hellenistic) - Perry-Gal et al. 2015: chicken NISP 1,092 (29% of livestock); "
          "80.6% mature; hens 64%; medullary bone in 3 of 30 tested bones; average completeness 85%.", ""]

    L += ["SOURCES", "-" * 60] + [f"- {SOURCES[k]}" for k in
          ("lyman1994", "binford1984", "ericson1987", "doherty2021", "perrygal2015", "marom2019",
           "bohmer2015", "rashid2020")]
    return "\n".join(L)
