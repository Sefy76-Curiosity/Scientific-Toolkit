"""Values checked against a source stay put; unchecked ones say UNVERIFIED."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'plugins', 'software'))
import arch_isotope_mixing as arch
import laicpms_pro as la

failed = []
def check(name, ok):
    print(("PASS " if ok else "FAIL ") + name)
    if not ok:
        failed.append(name)

# NIST SRM 610 / 612 certificates of analysis, mg/kg
for std, want in (("NIST 610", (458, 426, 425.7, 515.5, 457.2, 461.5)),
                  ("NIST 612", (51, 38.57, 31.4, 78.4, 37.79, 37.38))):
    v = la.LAICPMSProPlugin.REFERENCE_MATERIALS[std]["values"]
    check(std + " certificate values", tuple(v[e] for e in ("Fe", "Pb", "Rb", "Sr", "Th", "U")) == want)
check("91500 has no unsourced Lu", "Lu" not in la.LAICPMSProPlugin.REFERENCE_MATERIALS["91500 (Zircon)"]["values"])

entries = arch.create_default_tdf_database()["tdf_entries"]
mc = {(e["tissue"], e["Δ13C_mean"], e["Δ13C_se"]) for e in entries if e["source"] == "McCutchan2003" and e["taxon"] == "all"}
check("McCutchan Δ13C: muscle and whole", {("muscle", 1.3, 0.30), ("whole", 0.3, 0.14)} <= mc)
# Stephens et al. (2023) model estimates, Zenodo 10.5281/zenodo.8122263, all_mean_sd_all_taxa_15_Mar_2023.csv
s = {(e["taxon"], e["tissue"], e["trophic_level"], e["diet_type"]): e for e in entries if e["source"] == "Stephens2023"}
m = s.get(("mammal", "muscle", "herbivore", "C3"), {})
check("Stephens mammal muscle herbivore C3", (m.get("Δ13C_mean"), m.get("Δ15N_mean")) == (2.84, 3.9))
li = s.get(("mammal", "liver", "herbivore", "C3"), {})
check("Stephens mammal liver herbivore C3", (li.get("Δ13C_mean"), li.get("Δ15N_mean")) == (2.56, 4.63))
check("disabled rows are not offered", not any(e.get("disabled") for e in entries))
check("archaeological end-members say UNVERIFIED",
      all(e["citation"].startswith("UNVERIFIED") for e in arch.ARCHAEOLOGICAL_END_MEMBERS.values()))
import zooarchaeology_analysis_suite as zoo
db = zoo.TDFDatabase()
db.load_from_file(os.path.join(os.path.dirname(__file__), '..', 'config', 'tdf_database.json'))
check("zooarchaeology skips disabled rows", db.entries and not any(e.get("disabled") for e in db.find()))
best = db.get_best_match("mammal", "muscle", "herbivore")
check("zooarchaeology uses the Stephens estimate", (best.get("Δ15N_mean"), best.get("verified")) == (3.9, True))
from types import SimpleNamespace
def source(taxon, tissue, diet=None, level=None):
    host = SimpleNamespace(tdf_db=arch.create_default_tdf_database())
    cls = next(c for c in vars(arch).values() if isinstance(c, type) and "_get_tdf" in vars(c))
    return cls._get_tdf(host, taxon, tissue, diet, level)[2]
check("mixing results name unchecked TDF rows as unverified", source("mammal", "kidney").endswith(", unverified"))
check("mixing results do not mark the Stephens rows", source("mammal", "muscle", "C3", "herbivore") == "Stephens2023")
sys.exit(1 if failed else 0)
