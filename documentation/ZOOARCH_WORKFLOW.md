# Zooarchaeology workflow in the toolkit

How the toolkit covers a typical MSc-style faunal study (specimen table + context table, taphonomy and
butchery recording, NISP/MNI, tests, and a GIS step). "Covered" means the toolkit does it and it was tested
on a real 264-specimen workbook; "You record it" means the toolkit reads or colours the column once it exists.

| Step in a typical proposal | Toolkit | Status |
|---|---|---|
| Two linked tables (specimens + area/locus/basket) | Import links the first sheet to a lookup sheet that has `area`, `locus`, `basket/bag` columns. New columns: `Area_Letter`, `Area_Lookup`, `Area_Final`, `Context_Link`. Conflicts leave `Area_Final` blank. | Covered |
| Database check: repeated records, missing locus/basket, different names for one taxon | Printed at import (`qa_report`) and from the suite's **6. CONTEXT & STATS** tab. Spelling variants: merge dialog at import. Reports only, deletes nothing. | Covered |
| Context status (secure / probable Byzantine, mixed, fill, disturbed, undated, excluded) | You fill a `context_status` column; scheme *Context Inclusion*; the context filter on the **6. CONTEXT & STATS** tab uses it for tests and export. | You record it |
| Taxon, element, portion, side, completeness, fusion | Import profile maps the columns; schemes for completeness bands and recorded fusion state. | Covered |
| Weathering, rooting, trampling, abrasion, staining, burning, cut marks, fractures | Behrensmeyer scheme, fracture-state scheme, surface-modification scheme, butchery scheme and protocol, burning-colour scheme. | Covered |
| Marks counted only on bones that could be examined | Blank = not examined. The locus summary reports examined count, count with the mark, and % of examined. | Covered |
| Chicken wing / leg / axial grouping | Scheme *Chicken Body Part* (girdle bones kept separate). | Covered |
| Age: fusion, tooth eruption and wear | Fusion state recorded; dental inventory and a readiness check. **Wear-stage to age tables are not encoded** (see below). | Partly |
| NISP | Suite's abundance tab; per-locus NISP in the QGIS export. | Covered |
| MNI / MNE | Suite's MNI/MNE calculator. | Covered |
| MAU | **Not in the toolkit.** Needs a skeletal-frequency table per taxon (how many times each element occurs in a skeleton). | Missing |
| Chi-square, Fisher's exact, correspondence analysis | Add-on *Zooarchaeology Context & Statistics* (`engines/zooarch_stats.py`). | Covered |
| Export to QGIS by locus | Same tab: CSV + `.csvt` type file, join on Area + Locus. | Covered |
| Chicken age (ossification, porosity) and sex (tarsometatarsus spur) | No scheme: the proposal does not define the recording codes. | You record it |

## Statistics: what the Context & Stats tab does and does not do
* Chi-square when every expected count is at least 5 (the usual rule of thumb); Fisher's exact test for a 2 x 2 table
  with smaller counts; for larger tables with small counts a Monte Carlo permutation test of the chi-square statistic
  (scipy has no exact r x c Fisher test, so this is stated in every result).
* Specimens with a blank value in either field are left out and counted.
* Correspondence analysis is the standard SVD of the standardised residuals; total inertia equals chi-square / n
  (checked in testing).

## QGIS export
Join the CSV to the plan layer on `Area` + `Locus`. Names are kept short (`T_` taxa, `_ex`, `_yes`, `_pct`).
`SmallN = 1` marks loci with fewer specimens than the threshold you set (a toolkit setting, not a published rule).
Density maps need excavated volume, which the table does not contain; map NISP, proportions or presence/absence.
This export has been tested on file output only, not inside QGIS.

## Dental ageing
The toolkit does not contain Payne (1973, 1987), Grant (1982) or Greenfield & Arnold (2008) stage-to-age tables because
they could not be verified from the sources. Obtain the stage definitions and age ranges from the originals before a scheme is built.


## Chicken, MNE/MAU and ageing (v5.23)

Tab **5. CHICKEN & MAU** of the Zooarchaeology Analysis Suite (also reachable from the Zooarchaeology right panel, *Suite reports*).
It reports, for the chicken specimens in the table:

- NISP, MNE, MAU, %MAU and MNI per element. MAU needs the number of times an element occurs in one bird; only
  divisors that could be checked are used (paired limb and girdle bones = 2, single bones = 1, cervical vertebrae
  = 14, free caudal vertebrae = 5, pygostyle = 1). Thoracic vertebrae, ribs and phalanges have no checked divisor and
  are counted but get no MAU. No sheep/goat or cattle divisors are stored (not checked).
- The Ericson (1987) wing : leg ratio with a Wilson interval and an exact binomial test against 50%.
- Ageing and sexing reference tables for domestic fowl (Doherty et al. 2021, Tables 1 and 3) and the spur index
  (SP / GL x 100), with the caution that a missing spur does not mean a hen.
- The chicken share of the sheet next to the Byzantine/Early Islamic Negev figures (Marom et al. 2019, Table 2).

Three recording schemes read columns you can add to the sheet: `spur` (none / scar / spur), `ossification`
(porous / ossified) and `medullary_bone` (present / absent). Bird long bones have no separate epiphyses, so use
porous/ossified, not fused/unfused.

Status of the sources: the Doherty, Perry-Gal and Marom values were read in the full papers. The MAU, %MAU, MNI and
Ericson formulas are confirmed in peer-reviewed papers that cite Binford (1984), Lyman (1994) and Ericson (1987); check
the page numbers in the originals before citing them. Not stored because they could not be read: Payne (1973, 1987),
Grant (1982) and Greenfield & Arnold (2008) tooth-wear tables, mammal MAU divisors, Jones & Sadler (2012) cattle ages.

Correction: Perry-Gal, Erlich, Gilboa & Bar-Oz 2015 is PNAS 112(32):9849-9854 (doi 10.1073/pnas.1504236112).
