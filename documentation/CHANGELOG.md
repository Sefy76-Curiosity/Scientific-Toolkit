# Changelog

Version numbers: the application is **2.5.0** (December 2026). Individual files carry their own plugin versions (for example Server Mode 2.1.0). This log covers the large batch of changes made since the documentation was last published. Items are described from the code's own documentation; for exact details see the commit history.

## Field data on phones and tablets (Server Mode 2.1.0)

- **Phone field collector.** The browser page of Server Mode is now a three-panel interface on a computer (Add data, Data Table, Classification) and one panel at a time on a phone. Guide: [SERVER_MODE_GUIDE.md](SERVER_MODE_GUIDE.md).
- **Works with no connection.** Records, edits, photos and attached files are kept on the phone (IndexedDB) and sent when the Toolkit is reachable; installable as an app; offline copy of the table; offline CSV download; backup file and restore.
- **Import any file** from the phone through the desktop importer; **attach files** to records.
- **Editing in the browser** with conflict detection and a per-cell *mine / theirs* resolver.
- **Classification from the phone** with *Run All Schemes* as the default; results mirrored to the phone.
- **Tunnels:** free Cloudflare quick tunnel (recommended, no account), ngrok alternative with optional fixed address; QR code for the phone; password always required; sign-in rate limit.
- **Hardware section** for phones: Emlid Reach GNSS (Web Serial over Bluetooth), Bluetooth-keyboard calipers and laser meters (iGaging, Leica DISTO), Vernier Go Direct sensors (bundled godirect-js), NFC tags, camera barcode/QR. **All untested on real hardware.** Guide: [HARDWARE_PHONE_GUIDE.md](HARDWARE_PHONE_GUIDE.md).
- **Analysis** on the phone is a fold-out by scientific field; each plugin opens in the middle panel, tools run at once (no Run button, they re-run when a selection changes), the Harris matrix uses the full width with the selection's details below it. Added the Zooarchaeology Suite's cross-tabulation with test and locus summary (the same `engines/zooarch_stats.py` as the desktop window).
- **Analysis tools** on the phone: the Excavation suite's report, loci register, recording checks, finds table, context sheet and Harris matrix run on the Toolkit computer and the result is shown in the middle panel in place of the table, with a Table / Analysis switch; the Harris matrix can be tapped, zoomed and saved as SVG (`engines/phone_tools.py`, routes `/api/tools` and `/api/tools/run`). Example table: `samples/excavation_test.csv` (made up). Not yet tried on a real excavation table or a real phone.
- **Side panels** are narrower on touch screens, and each can be **folded** to a thin rail (state remembered), so the table gets the width.
- Fix: the phone's row-details view no longer shows *Save changes / Cancel* when you are not editing.

## Table and spreadsheet tools

- Spreadsheet-style dialogs on the main table: find and replace, tidy, fill, split / combine, filter by value, show / hide columns. Every change is *plan, preview, apply* and can be undone (`ui/column_tools.py`, `engines/column_ops.py`).
- Column auto-fit measured with the table's own font; "Loading..." notice with busy cursor for slow tools.
- Right-to-left text (Hebrew, Arabic, Persian, Urdu) displays correctly, also mixed with Latin text and numbers; `arabic-reshaper` is optional for Arabic letter joining.
- Plain-language answers to questions about the loaded table (empty columns, duplicate IDs, spelling variants, outliers, counts), computed from the rows with no model and no network (`engines/data_questions.py`).

## Importing

- **File > Import detects what a file really is** by content (not only its extension) and reads many formats (`engines/file_readers.py`); see [docs/IMPORT.md](../docs/IMPORT.md).
- Streaming import of big CSV/TSV/xlsx files in chunks, and a memory check that gives a plain-language verdict before loading (`engines/chunked_import.py`, `engines/memory_guard.py`). The toolkit does not cap file size.
- Import preview, key choice and merge dialogs (`ui/import_merge_dialog.py`).
- Locus-card PDF reader, stratigraphic sequence (Harris matrix) and excavation analysis for context-sheet tables; joining a bone or find table to its locus and basket details (`engines/locus_cards.py`, `stratigraphy.py`, `excavation.py`, `table_join.py`).

## Zooarchaeology

- **Taxa**: built-in list of 485 verified entries plus an optional full GBIF Chordata list (116,862 species, CC BY 4.0) - see [docs/TAXA.md](../docs/TAXA.md).
- Chicken body-part representation, MNE / MAU / MNI and ageing reference data with source and verification status for every table; contingency tests and spatial export helpers.
- Additional protocols (butchery marks, dental ageing readiness, pathology detection, fragmentation) - 13 protocols in total.
- OsteoID calculator and taxon photographs - see [docs/OSTEOID.md](../docs/OSTEOID.md).

## Consoles, dependencies and AI

- **R Console** runs a persistent R session (variables, packages and models stay alive between commands) and other parts of the Toolkit can *Send data to R Console*.
- **External programs** (Julia, R, Ollama) are detected and, only after you press **Install**, installed with the computer's own package manager when there is a safe way; **Tools > Check dependencies**.
- Plugin requirements that pip can install are offered for installation using shared rules (`engines/dependency_rules.py`).
- **AI assistants** (Claude, ChatGPT, Gemini, Grok, DeepSeek, Copilot, Ollama) share one chat panel with conversation view, Send / Clear / Settings and an optional *include my data* switch; new **Free Cloud AI (OpenRouter / NVIDIA)** add-on (bring your own free key; keys are stored in `config/*_ai_config.json`, which is git-ignored).
- **Toolkit AI** searches the Toolkit's own Markdown documentation (`docs/`, `documentation/`, README) and answers with the source file.
- Consoles' welcome boxes draw with straight edges whatever emoji they contain.

## Documentation and repository

- New: user manual, Server Mode guide, hardware guide, field-tester guide, this changelog, third-party notices, issue templates for bug and hardware-test reports, `scripts/repo_stats.py`.
- README, FAQ, installation notes and the landing page refreshed; counts verified with `scripts/repo_stats.py`.
- 87 classification schemes, 13 protocols, 45 diagram definitions, 27 derived-field calculators, 51 software plugins, 27 add-ons, 16 hardware suites.
