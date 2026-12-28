# Scientific Toolkit - User Manual

Version 2.5.0 (December 2026). Free, open-source, for students, teachers and researchers. This manual walks through the application from first start to field work on a phone. Pictures were taken from the running application with the Toolkit's own **sample data** (`samples/`), not real finds.

**Contents**
1. [Install and start](#1-install-and-start)
2. [A tour of the window](#2-a-tour-of-the-window)
3. [Getting data in](#3-getting-data-in)
4. [Working with the table](#4-working-with-the-table)
5. [Classification and protocols](#5-classification-and-protocols)
6. [Field panels](#6-field-panels)
7. [Plugins](#7-plugins)
8. [Hardware](#8-hardware)
9. [Consoles and AI assistants](#9-consoles-and-ai-assistants)
10. [Projects, auto-save, macros and export](#10-projects-auto-save-macros-and-export)
11. [Field work on a phone or tablet](#11-field-work-on-a-phone-or-tablet)
12. [Text direction and languages](#12-text-direction-and-languages)
13. [Troubleshooting and reporting problems](#13-troubleshooting-and-reporting-problems)
14. [Responsibility](#14-responsibility)

## 1. Install and start

Requirements: Python 3.8 or newer (3.10+ recommended), Windows 10/11, macOS 10.14+ or Linux, about 2 GB RAM.

```
pip install -r requirements.txt
python Scientific-Toolkit.py
```

The minimum to launch is `pip install numpy pandas matplotlib ttkbootstrap`. Everything else is optional and each plugin tells you what it needs; **Tools > Check dependencies** offers to install what is missing. Platform notes: [INSTALLATION.md](INSTALLATION.md). A first-run wizard appears the first time.

## 2. A tour of the window

![Main window with zooarchaeology data and its field panel](../docs/images/desktop_zooarchaeology_panel.png)

- **Left panel** - *Data Import*, *Manual Entry* (type a record; **Add Row**, **+ Column**), and a *Hardware Devices* button for the desktop hardware suites.
- **Centre** - tabs: **Data Table**, **Plots**, **Statistical Console**, **Toolkit AI**, **Console** (Python, R, Julia, SQL, GIS, Server and others when enabled). Above the table: search, filter, *Clear Sort*, *Reset Columns*.
- **Right panel** - the classification scheme list (*Run All Schemes* is the default) with **Apply**, and the results list; when your data looks like a known field the Toolkit offers *Switch to specialised panel?* (see [Field panels](#6-field-panels)).
- **Bottom bar** - page buttons, row count, status messages, **Select All**, **Delete**, number selected.
- **Menus** - *File* (new/open/save project, import, export CSV, export to Python/R script, recent files), *Edit* (undo, redo, history, delete, select all, find), *Workflow* (macro recorder), *Tools* (Plugin Manager, Check dependencies, Send data to R Console, Switch Engine, Settings, Allowed Columns, Keyboard Shortcuts, Disclaimer, About, Check for Updates), *Advanced*, *Help*.

Keyboard shortcuts: Ctrl+N new project, Ctrl+O open, Ctrl+S save, Ctrl+I import, Ctrl+E export CSV, Ctrl+A select all, Ctrl+F search, Delete deletes the selected rows, Ctrl+R / Ctrl+T start / stop macro recording, Ctrl+M manage macros, F1 shortcut help, F5 refresh, Ctrl+Q quit.

## 3. Getting data in

**File > Import data file...** (Ctrl+I) reads CSV, TSV, Excel (.xlsx, .xls), LibreOffice (.ods) and many other formats; the importer identifies a file by its **content**, not only its extension. Large files are read in chunks, and the Toolkit tells you in plain words before loading if a file may not fit in memory (it never refuses by size).

When the table already has rows, a file that overlaps them is compared first and you see one preview with the choices *skip*, *merge*, *add as new*. Details: [docs/IMPORT.md](../docs/IMPORT.md). Column naming for manual entry: [docs/MANUAL_ENTRY_COLUMNS.md](../docs/MANUAL_ENTRY_COLUMNS.md).

Also possible: type records in *Manual Entry*, receive records from a phone ([section 11](#11-field-work-on-a-phone-or-tablet)), and read instruments through the hardware suites ([section 8](#8-hardware)).

## 4. Working with the table

![Table with data loaded](../docs/images/desktop_geochemistry_panel.png)

- **Sort** by clicking a header; **search** and **filter** above the table; *Reset Columns* restores the default view. Column widths fit their content.
- **Double-click a row** for its details (notes, pictures, every column, and the classification results); a strip at the top switches between *Row details* and *Classifications*.
- **Spreadsheet-style tools**: find and replace, tidy, fill, split and combine columns, filter by value, show or hide columns. Each shows a **preview** first and is one **undo** step.
- **Edit > Undo / Redo / History** cover table changes.
- The **Toolkit AI** tab and the data-questions helper answer plain questions about the loaded table (empty columns, duplicate IDs, spelling variants, outliers) from the rows themselves.

## 5. Classification and protocols

![Run All Schemes in the browser view](../docs/images/browser_wide_view.png)

- **Classification Engine**: rule-based schemes stored as JSON files in `engines/classification/` (87 at the time of writing), for example TAS volcanic classification, Piper water type, Behrensmeyer weathering. Choose a scheme in the right panel and press **Apply**, or leave *Run All Schemes* to run every scheme and see the best result, its confidence and how many schemes agree. The first matching rule wins, so rule order matters.
> **Check which schemes fit your data.** *Run All Schemes* runs every scheme, including ones built for other kinds of material (for example a bone-diagenesis scheme on rock data), and shows the best-scoring result. A confident-looking label from a scheme that does not apply to your samples is meaningless; open the row details to see each scheme's result and read the scheme's description and citation.

- **Protocol Engine** (**Tools > Switch Engine**): multi-stage workflows with conditional logic, 13 at the time of writing (for example Behrensmeyer weathering, EPA sediment quality, Shipman and Rose burning, zooarchaeology fragmentation, butchery marks, dental ageing readiness, pathology detection). Protocols analyse data you already have; they do not drive instruments.
- Add your own scheme: copy `engines/classification/_TEMPLATE.json`, edit, save, then restart or *Refresh*. See `engines/classification/README.md`.

## 6. Field panels

When your columns look like a known field, the Toolkit offers a specialised right panel with live figures. The 16 fields: geochemistry, geochronology, petrology, structural geology, geophysics, spatial / GIS, archaeology, zooarchaeology, spectroscopy, chromatography, electrochemistry, materials science, solution chemistry, molecular biology, meteorology, physics.

Pictures: zooarchaeology panel (section 2) and geochemistry with a TAS diagram:

![Geochemistry panel](../docs/images/desktop_geochemistry_panel.png)

You can answer *No* or *Never* to the offer. The *Field* selector in the left panel chooses which columns Manual Entry suggests.

## 7. Plugins

**Tools > Plugin Manager** lists plugins by category: *software* (analysis suites such as Zooarchaeology, Geochronology, Isotope Mixing Models, GIS viewers, report generator), *add-ons* (plotters, consoles, AI assistants, Server Mode, Universal Exporter) and *hardware*. Enable what you need; plugins that need extra Python packages offer to install them, and programs pip cannot install (Julia, R, Ollama) are installed only after you press **Install** in the dialog.

## 8. Hardware

### Desktop hardware suites

Sixteen suites (archaeology / archaeometry, barcode, chromatography, clinical, electrochemistry, elemental geochemistry, geophysics, materials, meteorology, molecular biology, physical properties, physics test and measurement, solution chemistry, spectroscopy, thermal analysis, zooarchaeology). They talk to instruments through `pyserial`, `pyvisa`, `bleak` and `hidapi` and import instrument files. Install only the libraries your instruments need (see `requirements.txt`).

> **Honesty note.** Not every device in the suites was verified on real hardware on every platform. Report what works and what does not.

### Hardware on a phone

The phone page has its own Hardware section: [HARDWARE_PHONE_GUIDE.md](HARDWARE_PHONE_GUIDE.md).

## 9. Consoles and AI assistants

- **Consoles** (Console tab): Python, R (a persistent R session: variables and models stay alive; needs R installed), Julia (needs Julia), SQL (SQLite built in), GIS, file operations, Statistical Console (plain-language statistics, no scipy needed).
- **Toolkit AI**: built-in, offline, no API key. It knows the Toolkit's plugins, schemes, protocols and diagrams and searches this documentation.
- **External AI assistants** (Claude, ChatGPT, Gemini, DeepSeek, Grok, Copilot, Ollama, and Free Cloud AI via OpenRouter or NVIDIA): need your own key (Ollama needs none). Keys are saved in `config/*_ai_config.json`, which is excluded from git; never share these files. With the *include my data* switch on, your table content is sent to the provider you chose.

## 10. Projects, auto-save, macros and export

- **Projects** (`.stproj`): File > Save/Open Project stores data, columns, classification results, filters and window layout.
- **Auto-save** every 5 minutes with crash recovery at start-up (work less than 24 hours old).
- **Macros** (Workflow menu): record a sequence of actions and replay it.
- **Export**: *Export CSV*, *Export to Python/R Script* (the workflow as a runnable script), the Universal Exporter add-on (many scientific formats), Publication Export and Publication Layouts Pro for figures.

## 11. Field work on a phone or tablet

![Phone page](../docs/images/phone_01_add_data.png)

Server Mode lets a phone record samples, GPS positions and photos with no signal and send them to the Toolkit later; the same page also edits and classifies the table. Read [SERVER_MODE_GUIDE.md](SERVER_MODE_GUIDE.md). Field testers: [FIELD_TESTER_GUIDE.md](FIELD_TESTER_GUIDE.md).

## 12. Text direction and languages

Hebrew, Arabic, Persian and Urdu text displays right-to-left, also mixed with Latin text and numbers. For correctly joined Arabic letters install `arabic-reshaper` (Hebrew needs nothing extra).

## 13. Troubleshooting and reporting problems

- A plugin does not start: **Tools > Check dependencies**, then read the message it gives.
- Something looks wrong in your results: check your input data first (garbage in, garbage out), then the scheme's citations, then report it.
- **Report bugs**: [GitHub Issues](https://github.com/Sefy76-Curiosity/Scientific-Toolkit/issues) or [GitLab Issues](https://gitlab.com/sefy76/scientific-toolkit/-/issues). Include operating system, `python --version`, the ttkbootstrap version, the full error text and what you were doing. Never post keys, passwords or tunnel tokens.
- More answers: [FAQ.md](FAQ.md).

## 14. Responsibility

The software is provided "as is". You are responsible for validating results and for choosing methods suited to your samples. See the Disclaimer in the Tools menu and in the README. Licence: CC BY-NC-SA 4.0 - free to use, not to sell.

## Removed hardware support

Live control of many instruments was removed (AI-fabricated commands), including all nanoindentation, thermal conductivity, microhardness and profilometry models. See [Removed hardware support](REMOVED_HARDWARE_SUPPORT.md).
