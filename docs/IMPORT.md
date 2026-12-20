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
