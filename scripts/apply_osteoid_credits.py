#!/usr/bin/env python3
"""Adds the OsteoID / GBIF / iNaturalist credits to README.md and documentation/CITATIONS.md.

Safe to run more than once: it changes a file only if the credit is missing, and it touches nothing else.
Usage (from the repository folder):  python3 scripts/apply_osteoid_credits.py
"""
import sys
from pathlib import Path

SECTION = '## 🐑 Zooarchaeology: Species Identification, Taxa & Photos\n\n### OsteoID (bone measurements and bone photographs)\n\nThe Identity tab\'s *OsteoID Bone Calculator* uses the OsteoID reference measurements (`config/osteoid_database.json.gz`).\n**Please cite the dataset, and the paper or the website, whenever you use its results.**\n\n**Garvin, H., Dunn, R., & Sholts, S. (2021).**  \nPostcranial osteometric data from human and 27 North American faunal species [Dataset]. Dryad.  \nDOI: [10.5061/dryad.73n5tb2z0](https://doi.org/10.5061/dryad.73n5tb2z0)\n\n**Garvin, H.M., Dunn, R., Sholts, S.B., Litten, M.S., Mohamed, M., Kuttickat, N., & Skantz, N. (2022).**  \nForensic Tools for Species Identification of Skeletal Remains: Metrics, Statistics, and OsteoID.  \n*Biology*, 11(1), 25. DOI: [10.3390/biology11010025](https://doi.org/10.3390/biology11010025)\n\n**OsteoID Bone Identification.** [boneidentification.com](https://boneidentification.com)\n\n**Original sources inside the data.** OsteoID combines measurements from many earlier studies, and each specimen row\ncarries its own `Citation` field. The most frequent sources in the bundled file are:\nAuerbach, B.M., *Goldman Osteometric Data Set* (https://web.utk.edu/~auerbach/GOLD.htm);\nKnoest, J.J.T., *On the Morphology of the Domesticated Dog in Medieval Norway: An Osteometric Study* (Master\'s thesis, University of Bergen);\nSaulsman, B., *Long Bone Morphometrics for Human from Non-human Discrimination* (Master\'s thesis, The University of Western Australia);\nDavis, S.J.M., *Measurements of a group of adult female Shetland sheep skeletons from a single flock: a baseline for zooarchaeologists* (J. Archaeol. Sci.).\nIf your result rests on one species or collection, cite the original source listed for those rows too.\n\n**Photographs.** The photographs belong to OsteoID. The suite never bundles or stores them: the 🖼 *Photo* button shows the\nphoto of one species and bone straight from the OsteoID website while you look at it, with its credit and a link back.\nOsteoID\'s FAQ allows educational use with credit and does not allow use that results in commercial gain; Scientific Toolkit\nis free and non-commercial, and you must keep it that way if you use these photos.\nSee [OSTEOID.md](../docs/OSTEOID.md).\n\n**Implemented in:** `plugins/software/zooarchaeology_analysis_suite.py`, `engines/zooarch_osteoid_site.py`\n\n### Taxon list (GBIF Backbone Taxonomy)\n\n**GBIF Secretariat.** GBIF Backbone Taxonomy. Checklist dataset.  \nDOI: [10.15468/39omei](https://doi.org/10.15468/39omei). Licence: CC BY 4.0.\n\nThe built-in curated taxon list (`config/zooarch_taxa_curated.json.gz`) was checked against, and the optional full list\n(downloaded from the *Taxa* dialog) was built from, this checklist.\n\n**Implemented in:** `engines/zooarch_taxa.py`, `engines/zooarch_taxa_download.py`, `scripts/build_curated_taxa.py`\n\n### Taxon photographs (iNaturalist)\n\nThe *Taxa* dialog can fetch one example photograph per taxon from the iNaturalist public API and keep it in a local cache.\nEach photograph belongs to the observer who took it and carries its own open licence (CC0, CC BY, CC BY-SA, CC BY-NC,\nCC BY-NC-SA); the credit and licence are stored with the photo and shown under it. Photos with all rights reserved or\n"no derivatives" licences are never used.\n\n**Implemented in:** `engines/zooarch_taxa_photos.py`\n\n---\n\n'
README_PAR = 'Zooarchaeology data credits: the OsteoID Bone Calculator uses OsteoID measurements\n(Garvin, Dunn & Sholts 2021, doi:10.5061/dryad.73n5tb2z0; Garvin et al. 2022, doi:10.3390/biology11010025;\n[boneidentification.com](https://boneidentification.com)); taxon names follow the GBIF Backbone Taxonomy\n(doi:10.15468/39omei, CC BY 4.0); taxon photographs come from iNaturalist observers under their own open licences.\nDetails in [CITATIONS.md](documentation/CITATIONS.md).\n\n'
CIT_ANCHOR = "## \U0001F9B4 Bioarchaeology & Forensic Taphonomy"
RD_ANCHOR = "Built with: NumPy, Pandas, Matplotlib, ttkbootstrap"

def patch(path, marker, anchor, text, label):
    p = Path(path)
    if not p.exists():
        print("MISSING  %s  (not changed)" % path); return 1
    s = p.read_text(encoding="utf-8")
    if marker in s:
        print("already has the credits: %s" % path); return 0
    if s.count(anchor) != 1:
        print("CANNOT PLACE the %s in %s (anchor found %d times); add it by hand from docs/OSTEOID.md" % (label, path, s.count(anchor))); return 1
    p.write_text(s.replace(anchor, text + anchor), encoding="utf-8")
    print("added the %s to %s" % (label, path)); return 0

bad = patch("documentation/CITATIONS.md", "10.5061/dryad.73n5tb2z0", CIT_ANCHOR, SECTION, "citations section")
bad += patch("README.md", "Zooarchaeology data credits:", RD_ANCHOR, README_PAR, "credits paragraph")
sys.exit(1 if bad else 0)
