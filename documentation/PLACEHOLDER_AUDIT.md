# Placeholder audit (v5.28)

Every placeholder, stub, fake-data fallback and "coming soon" message found in the toolkit was either replaced
by a working function or is listed below with the reason it could not be.

## Replaced by working code
| File | Was | Now |
|---|---|---|
| plugins/software/chromatography_analysis_suite.py | MS loader returned random numbers | ANDI-MS (.cdf), mzML, matrix CSV and Agilent .D (needs optional `rainbow`) readers; clear error otherwise |
| plugins/software/laicpms_pro.py | random scatter on the U-Pb diagram | blank-corrected spot ratios; correct Tera-Wasserburg concordia |
| plugins/software/advanced_spectroscopy_suite.py | random ENVI cube, PLS/PCR returning zeros | ENVI header+binary reader (BSQ/BIL/BIP); real sklearn PLS/PCR |
| plugins/software/clinical_diagnostics_analysis_suite.py | synthetic FCS fallback | built-in FCS 2.0/3.0/3.1 reader |
| plugins/software/gis_3d_viewer_pro.py | fractal fake terrain | AWS Terrarium elevation tiles; none offline |
| plugins/software/spectroscopy_analysis_suite.py | invented demo spectra; fixed-step JCAMP parser; NIST "to be implemented" | user spectral libraries (JCAMP/CSV/JSON); correct JCAMP parser; NIST spectrum export |
| features/project_manager.py | no recent-projects list | recent-projects list |
| features/script_exporter.py | generated scripts contained stubs | working Python and R scripts (search, class filter, classification, plot) |
| plugins/add-ons/server_mode.py | /api/import stub | imports posted CSV |
| plugins/software/publication_layouts.py | undo/redo stubs | real undo/redo |
| plugins/software/google_earth_pro.py | "selected rows" sent the first 10 rows | sends the selected rows |
| plugins/software/lithic_morphometrics.py | Thickness Profile stub | thickness profile along the long axis |
| plugins/software/petrogenetic_modeling_suite.py | "Coming soon" branch | unreachable branch now an error |
| plugins/software/materials_science_analysis_suite.py | DLS error "± ???", DSC enthalpy with fixed 10 mg mass, empty conductivity frame, thermal uncertainty "coming soon" | covariance-based errors; enthalpy from mass, heating rate and window; k = α·ρ·Cp calculator; Monte-Carlo uncertainty. Also fixes the cumulant PDI (used the intercept) |
| plugins/software/uncertainty_propagation.py | three-source mixing returned its first argument | exact 3-end-member / 2-isotope solution |
| plugins/software/quartz_gis_pro.py | scale bar fixed at 10 km; Attributes tab only text | computed from extent and latitude; button opens the table |
| plugins/software/solution_chemistry_suite.py | window had no tabs | 7 working tabs; engine fixes (constants from the USGS PHREEQC database, Langelier/Ryznar, class gaps, SciPy import, mixing scaling) |
| plugins/software/thermal_analysis_suite.py | "Cape-Lehman" used an invented coefficient and the model choice was ignored | fitted Cape-Lehman model (α, Biot number, pulse width) |
| plugins/hardware/geophysics_unified_suite.py | total station reported 1 satellite | 0 / "n/a" |

## Not replaced, and why
See the message that accompanied this package.
