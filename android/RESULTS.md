# Phone results against desktop results

Measured on 25 December 2026. Phone: this app (Python 3.10, NumPy 1.23.3, SciPy 1.8.1, pandas 2.1.3) on an Android 13 emulator, x86_64, in flight mode. Desktop: the same Toolkit files with Python 3.13, NumPy 2.5.5, SciPy 1.18.1, pandas 3.1.2 and real tkinter on Linux.

**Not measured yet: a real arm64 phone.** The app for phones holds the same code with libraries compiled for another processor. README.md says how to run the same comparison on a phone.

## Result

- **Import, table and classification: no difference.** All 25 files in `samples/` gave the same table, and all 85 schemes gave the same result on each of them (2125 comparisons). XLSX, ODS, TSV, JSON, XML, GPX, GeoJSON and a semicolon CSV in a Hebrew encoding also gave the same table.
- **All 81 tools load and give the desktop's answer on data that suits them.** In three of them single numbers differ where the data does not determine the number (see the table).
- **On data that does not suit a tool, some fits stop at another point** than on the desktop. The sample files were run that way on purpose: every tool on every file it is offered for.

| | Suitable data | Sample files |
|---|---|---|
| Same answer | 204 | 4744 |
| Same, but for rounding noise around 0 | 23 | 211 |
| Both refuse, same reason | 45 | 2997 |
| Both refuse, SciPy words the reason differently | 0 | 94 |
| Differs | 3 | 141 |

"Suitable data" is every call that the desktop's own tests make (`tests/record_cases.py`). "Same" means equal to 1e-6 relative or one unit in the last printed digit.

## About the earlier test

- With tkinter blocked, 8 of 81 tools load: confirmed.
- With a stand-in all 81 load and 72 run on the sample files: confirmed.
- The other 9: none is broken. Four are not offered because no sample has the columns (three water chemistry tools, air quality), one needs DNA sequences, three refuse with a correct reason, and `phys_diode` stops with SciPy's own error text on unsuitable columns, on the desktop as well. All 9 answer correctly on suitable data.

## Found on the way: two desktop answers that cannot be trusted

The comparison showed them because both sides give different numbers. The cause is in the shared calculation, so the phone has it as well. Nothing was changed.

- **`kr_grid` and `kr_loo` with the Gaussian variogram and a nugget of 0.** On `geochemistry_location.csv` (Longitude, Latitude, Zr_ppm) the desktop estimates Zr from -3.2 million to +6.5 million ppm; the measured values are 167 to 315. The kriging equations are nearly singular for this model without a nugget. No warning is shown.
- **`mv_lda` when columns are nearly copies of each other.** On `solution_test.csv` the first axis is 25.92 on the desktop and 25.71 on the phone (condition number of the within-group matrix 5e11). No warning is shown.

## Every tool

Answers equal to the desktop's, of all answers. "0 of 0" means that this data gave no answer on either side.

| Tool | Suitable data | Sample files | Where it differs |
|---|---|---|---|
| exc_report | 0 of 0 | 1 of 1 |  |
| exc_register | 2 of 2 | 1 of 1 |  |
| exc_matrix | 2 of 2 | 1 of 1 |  |
| exc_checks | 1 of 1 | 1 of 1 |  |
| exc_finds | 1 of 1 | 3 of 3 |  |
| exc_context | 1 of 1 | 2 of 2 |  |
| zoo_cross | 1 of 1 | 36 of 36 |  |
| zoo_locus | 1 of 1 | 2 of 2 |  |
| sc_balance | 1 of 1 | 0 of 0 |  |
| sc_quality | 1 of 1 | 0 of 0 |  |
| sc_sat | 1 of 1 | 0 of 0 |  |
| nr_cipw | 19 of 19 | 6 of 6 |  |
| pm_allan | 1 of 1 | 49 of 49 |  |
| pp_grain | 1 of 1 | 25 of 25 |  |
| met_aqi | 1 of 1 | 0 of 0 |  |
| ms_bet | 1 of 1 | 0 of 0 |  |
| th_kissinger | 1 of 1 | 75 of 75 |  |
| th_isoconv | 2 of 2 | 0 of 0 |  |
| ch_calibration | 2 of 2 | 121 of 124 | a column against a copy of itself (coefficients of 1e-8 and smaller), and once the sixth digit of a very small coefficient |
| ec_randles_sevcik | 1 of 1 | 175 of 175 |  |
| ec_tafel | 1 of 1 | 1 of 9 | no Tafel region: also on Potential and Current of `electrochem_test.csv`, whose rows are 200 separate samples, not a sweep (correlation 0.04) |
| ec_eis | 2 of 2 | 22 of 34 | rows that are not one impedance spectrum |
| phys_spectrum | 2 of 2 | 6 of 6 |  |
| phys_solar | 2 of 2 | 9 of 9 |  |
| phys_diode | 1 of 1 | 0 of 0 |  |
| pp_settling | 1 of 1 | 125 of 125 |  |
| pp_psd | 3 of 3 | 24 of 24 |  |
| pp_shape | 1 of 1 | 91 of 91 |  |
| met_wind | 2 of 2 | 96 of 96 |  |
| met_solar | 3 of 3 | 150 of 150 |  |
| met_ra | 1 of 1 | 63 of 63 |  |
| met_hargreaves | 1 of 1 | 57 of 57 |  |
| met_penman | 1 of 1 | 28 of 28 |  |
| spec_baseline | 1 of 2 | 124 of 125 | suitable data: a perfectly straight line, where the corrected signal is 0; a difference of 1e-11 |
| spec_savgol | 3 of 3 | 110 of 110 |  |
| spec_peaks | 4 of 4 | 37 of 73 | columns that are not a spectrum (separate samples in row order); the fit stops elsewhere |
| spec_beer | 2 of 2 | 75 of 75 |  |
| spec_calib | 1 of 1 | 125 of 125 |  |
| spec_normalize | 4 of 4 | 83 of 83 |  |
| rh_flow | 8 of 9 | 57 of 102 | suitable data: only parameters whose own standard error is thousands of times the value (Carreau-Yasuda and Cross fitted to a material that is neither); R squared and all other parameters agree |
| rh_tensile | 5 of 5 | 11 of 11 |  |
| rh_shiftfit | 3 of 3 | 0 of 0 |  |
| rh_tts | 2 of 3 | 3 of 4 | suitable data: only WLF C1 and C2 when the data does not determine them (both near 1e8); shifts, activation energy and R squared agree |
| mol_oligo | 1 of 1 | 0 of 0 |  |
| mol_dilution | 1 of 1 | 94 of 94 |  |
| mol_pipette | 4 of 4 | 125 of 125 |  |
| mol_qpcr_std | 2 of 2 | 36 of 36 |  |
| mol_livak | 1 of 1 | 57 of 57 |  |
| mol_zprime | 3 of 3 | 75 of 75 |  |
| mol_hemo | 2 of 2 | 124 of 124 |  |
| mol_cfu | 1 of 1 | 100 of 100 |  |
| mol_doubling | 2 of 2 | 45 of 45 |  |
| mv_pca | 3 of 3 | 75 of 75 |  |
| mv_lda | 5 of 5 | 64 of 71 | only when columns are (nearly) copies of each other: then the axes are rounding noise on the desktop too |
| cs_transform | 6 of 6 | 73 of 73 |  |
| cs_distance | 1 of 1 | 60 of 60 |  |
| cs_pca | 1 of 1 | 60 of 60 |  |
| kr_variogram | 1 of 1 | 86 of 94 | a nugget that is practically 0 (2.3e-6 of a sill of 4848), or columns that are not coordinates |
| kr_grid | 1 of 1 | 102 of 115 | **Gaussian model with a nugget of 0**, also on real coordinates: the result is meaningless on the desktop too, see below. Default model: same |
| kr_loo | 1 of 1 | 99 of 106 | **Gaussian model with a nugget of 0**, see below. Default model: same, except the order of samples at equal distance |
| kr_idw | 1 of 1 | 110 of 110 |  |
| st_planes | 2 of 2 | 90 of 90 |  |
| st_fisher | 1 of 1 | 111 of 111 |  |
| st_tensor | 4 of 4 | 89 of 89 |  |
| st_angle | 2 of 2 | 62 of 62 |  |
| st_apparent | 37 of 37 | 90 of 90 |  |
| st_rose | 2 of 2 | 85 of 85 |  |
| im_binary | 3 of 3 | 86 of 86 |  |
| im_hyper | 3 of 3 | 120 of 120 |  |
| im_ternary | 6 of 6 | 119 of 119 |  |
| im_rayleigh | 2 of 2 | 23 of 23 |  |
| un_typea | 1 of 1 | 75 of 75 |  |
| un_typeb | 4 of 4 | 75 of 75 |  |
| un_budget | 4 of 4 | 25 of 25 |  |
| un_mc | 6 of 6 | 20 of 20 |  |
| un_mixing | 4 of 4 | 64 of 64 |  |
| gc_isochron | 5 of 5 | 167 of 167 |  |
| gc_wmean | 2 of 2 | 100 of 100 |  |
| gc_age | 4 of 4 | 125 of 125 |  |
| gc_upb | 2 of 2 | 100 of 100 |  |
| gc_arar | 1 of 1 | 149 of 149 |  |
