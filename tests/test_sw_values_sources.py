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
mc = {e["tissue"]: (e["Δ13C_mean"], e["Δ13C_se"]) for e in entries if e["source"].startswith("McCutchan")}
check("McCutchan 2003 Δ13C mean and SE", mc == {"whole": (0.3, 0.14), "muscle": (1.3, 0.30)})
check("every other TDF entry says UNVERIFIED", all("UNVERIFIED" in e["source"] for e in entries))
check("archaeological end-members say UNVERIFIED",
      all(e["citation"].startswith("UNVERIFIED") for e in arch.ARCHAEOLOGICAL_END_MEMBERS.values()))
sys.exit(1 if failed else 0)
