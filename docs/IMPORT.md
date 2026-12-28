# Smart import, Undo and memory warnings

## Importing a file that overlaps your table
When the table already has rows, importing a file compares it with them first and shows one preview:

| What the file contains | Choices (first is the default) |
|---|---|
| Rows identical to rows you have | Skip / Overwrite / Add again |
| Rows for samples you already have, with more or different information | Merge into the existing row / Add as new rows / Skip |
| Rows that are not in your table | Add / Skip |
| Rows that cannot be matched safely (the key is not unique) | Skip / Add |

**How samples are recognised.** If the file has its own Sample_ID, that is the key. Otherwise the program suggests columns
(for example site + area + locus + bag) and you confirm or change them. Automatically generated IDs (SAMPLE_0001, IMP_...) are
never used to match. Nothing is matched by similarity: only an exact key.

**Merging a row.** New columns are added to the existing row. Empty cells are filled. Cells that are identical stay as they are.
Where both have a different value that is a *conflict*: by default your value is kept, you can choose to take the new one for
all conflicts, or review them one by one ("Review conflicts..."). A merged row gets a `Contributions` entry such as
`mary.csv 2026-12-20: +Cu_ppm; Bone was 'rib'` so you can see who added what.

Numbers are compared as numbers (1, 1.0 and "1.00" are the same), text ignores case and extra spaces, and an empty cell is
the same as a missing one.

## Undo / Redo
**Edit > Undo** and **Edit > Redo** (Ctrl+Z, Ctrl+Y or Ctrl+Shift+Z; not while you are typing in a field). Each import, merge,
edit and delete is one step, and the menu names it ("Undo: Import data.csv: 31 added, 9 merged"). **Edit > History...** lists
the last operations. The history keeps the last 50 operations (and about 200 MB), and is cleared when you open or start a project.
Plugin and instrument data that arrives row by row is not merged or compared; it is simply added, as before.

## Large files and memory
Before a file is read, its size is compared with the memory that is free. If it probably will not fit, you are told (with the
estimate) and can import anyway, import in small parts, or cancel. CSV/TSV files are read in chunks of 5,000 rows with a progress
bar and a Cancel button, so the window stays usable. Cancel stops after the current chunk.

Memory is the limit to know about: the table keeps every cell in memory (roughly 100 bytes per cell), which is about 15-25 times
the size of the file on disk for typical data. A 100 MB CSV needs about 1.5-2.5 GB; a 1 GB CSV will not fit on most computers
(split it or filter it first). Files in Hebrew saved with the Windows Hebrew encoding (cp1255) are now read correctly.

## Projects and big tables
- Projects are saved row by row (about 610 bytes per row for 30 columns), so saving a million rows takes about 11 seconds and no
  extra memory. The old 100 MB limit on reopening a project is gone: opening a project only warns you (Yes/No) when it probably
  will not fit in the free memory. Hebrew and Arabic text is stored as readable text. Old project files still open.
- Auto-save writes a recovery copy only when something changed. It does not clear the "unsaved changes" mark, so closing the program
  still asks whether to save the project itself.
- The data table now shows a page of 50 rows without going through every row: changing page, editing one cell or typing in the search
  box are fast even at a million rows (measured at about 0.1 ms for a page change, against 1.6 s before).
- **Sorting a column now actually sorts the table** (before, the click had no visible effect). Order: numbers, then text, then empty
  cells last, in both directions. A filtered table now pages by its filtered length.

## Which files can be imported
File > Import looks at what is inside a file, so a wrongly named file still opens (an .xlsx saved as .dat, a zip named .csv).

| Kind | Extensions | Notes |
|---|---|---|
| Spreadsheets | .csv .tsv .xlsx .xlsm .xls .ods | CSV/TSV are read in chunks; other sheets are not imported |
| Amptek spectra | .txt .mca .spec | files containing a `<<DATA>>` section |
| Plain-text tables | .txt .dat .prn .asc .tab .psv .log | comma, semicolon, tab, pipe or aligned columns; title lines above the header are skipped; decimal commas (1,5) are converted |
| JSON | .json .jsonl .ndjson .geojson | nested objects become `parent.child` columns; GeoJSON points get latitude, longitude, elevation |
| XML / GPS | .xml .gpx .kml | GPX waypoints and track points, KML placemarks, other XML: the most repeated element |
| Documents | .docx .html .htm .md | the largest table; tables with identical columns are joined |
| Databases | .sqlite .sqlite3 .db .dbf .shp | largest table, read-only; for .shp only the attribute table (geometry is not read) |
| Statistics | .dta .sas7bdat .xpt .sav .parquet .feather .npy .npz | .sav needs `pip install pyreadstat`, .parquet/.feather need `pip install pyarrow` |
| Archives | .zip .gz .bz2 .xz .tar .tgz | the largest readable file inside is imported; oversized or extremely compressed archives are refused |
| PDF | .pdf | locus cards (see below), fillable forms (one row per file) and text tables; needs `pip install pypdf pdfplumber` |

Refused, with a message: scanned PDFs and photos (they need OCR and a check by eye), pickle files (they can run code),
old .doc/.odt/.pptx, HDF5 and MATLAB files. When a file holds several tables, the largest is imported and the status
line names the others. Every imported file still goes through the usual overlap questions and has its own Undo step.

## Locus-card PDFs (excavation exports)
A PDF made of one card per locus (title "Locus 51", attribute block, description, table of baskets) is recognised
automatically. File > Import reads it page by page, with the page number in the status line (about 2 minutes for 1,000
pages; the window stays usable, with a progress bar and a Cancel button), and loads **one row per basket** with the locus fields repeated on every row
(locus, area, square, dates, levels, loci above/below, type, subtype, adjoins, locus description, then basket, basket date,
type, opening/closing level, sifted, sherd no, storage, basket description, PDF page). A locus without baskets gets one
row of its own, and a locus that continues on several pages is one locus. Dates become YYYY-MM-DD and a dash becomes an
empty cell. The + and - marks in the Sifted and Storage columns are kept exactly as printed. Pages that are not cards
are skipped and listed in the status line. To convert without the toolkit: `python tools/locus_cards_to_csv.py file.pdf`
writes `_loci.csv`, `_baskets.csv` and `_joined.csv` next to the PDF.

Pictures: for every card the plan drawing and the photograph are saved as JPEG files (about 150 KB each instead of 1.4 MB)
in a folder next to the PDF named `<pdf name>_images`, and their relative paths are in the columns `plan_image` and
`photo_image`. The logo is skipped. The PDF is read page by page without loading it into memory, so a 1.5 GB file needs
only a few hundred MB of RAM; the memory warning is not shown for PDFs.


## Stratigraphic sequence (locus tables)

A table with `locus` and at least one of `loci_above`, `loci_below`, `cut_by`, `cuts_into` gets the columns
`strat_group`, `strat_level` (1 = latest), `strat_levels_in_group`, `strat_position` (LATEST / INTERMEDIATE /
EARLIEST / NONE), `strat_relations`, `strat_check` and `strat_note` while it is imported. For rows already loaded
run the **Stratigraphic Position** (or **Stratigraphic Recording Check**) classification scheme: it works the sequence out itself (one undo step). A cut is later than what it cuts; `adjoins`
gives no order (conservative: it never invents an order, but a deposit laid against a wall is, strictly, later than the wall). `strat_level` is a rank in the partial order, not a date: equal rank does not mean contemporary, levels are comparable only along a recorded chain inside one `strat_group`, and loci in a loop get no level (UNDETERMINED). The rank, the group depth, the position labels and the unresolved / one-sided checks are the toolkit's own conventions; the direction rules follow Harris 1989 (Principles of Archaeological Stratigraphy, 2nd ed., pp. 30-36, 61, 64). The check flags loops (CYCLE), a locus naming
itself, loci that are not in the table, and relations only one card lists. Sources read in full for this: Harris (1989) to p. 91; Dye and Buck (2015), https://doi.org/10.1016/j.jas.2015.08.008. Not read: Harris 1977 and 1979, Gasche and Tunca 1983.

## Missing packages

PDF import needs `pypdf` and `pdfplumber` (and `pillow` for card pictures). The start-up check installs them. If an
import still finds one missing, the toolkit asks whether to install it and then continues the import.
