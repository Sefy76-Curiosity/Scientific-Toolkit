"""Offline knowledge helpers for Toolkit AI.

* DocIndex   - searches the toolkit's own Markdown docs (docs/, documentation/, README) plus a few short
               built-in notes, and returns the best-matching sections with their source file.
* close_matches - typo-tolerant name matching (difflib) for schemes, plugins, protocols.

Pure Python, no network, no extra packages. Never raises: a missing or unreadable file is skipped.
The docs can lag behind the code, so callers should always show the source file with an answer.
"""
import math
import re
from collections import Counter
from difflib import get_close_matches, SequenceMatcher
from pathlib import Path

# Meta documents that describe the documentation itself, or are long reference lists (not answers).
SKIP_FILES = {"CITATIONS.md", "DELIVERY_SUMMARY.md", "DOCUMENTATION_PACKAGE_README.md"}
SOURCE_GLOBS = ("docs/*.md", "documentation/*.md", "README.md")

# Short notes about recent features. Each statement here was checked against the code of this version.
FEATURE_NOTES = [
    {"title": "R Console: one persistent R session on your data, and Send to R",
     "keywords": "r console rstudio r language rscript send to r script export lm regression ggplot plot samples data frame persistent session variables install r",
     "text": "The Console tab has an R console. One R session stays open, so variables and models stay between commands. "
             "Your Data Table is the data frame samples and is reloaded when the table changes (Refresh data forces it). "
             "Other parts hand things over: right-click a row, Send selected rows (or the table) to R Console; Tools, Send data "
             "to R Console; the Zooarchaeology suite's Send to R button and R-Script export; the Script Exporter's R script. "
             "A script arrives in the input box so you can read it before pressing Run. Plots are saved as PNG files (Open last "
             "plot). R itself is a program: Tools, Check dependencies can install it. Stop interrupts a command, Restart R starts afresh."},
    {"title": "Left panel: Data Import, Manual Entry, Hardware Devices",
     "keywords": "left panel manual entry column pulldown field hardware devices accordion add row free text column data folder storage settings",
     "text": "The left panel has three bars. Data Import opens the importer. Manual Entry unfolds a form: Sample ID, Notes, a Field "
             "box (the scientific field) and rows of [column][value]. The column box lists the columns that the hardware and "
             "software suites of that field read or write (with unit); it is also a free text box, so any column name can be "
             "typed. + Column adds a row, Add Row writes one table row (numbers are stored as numbers), Clear empties the form. "
             "Folding Manual Entry away keeps everything typed. Hardware Devices unfolds the list of hardware suites; Manual "
             "Entry is pushed up and the Hardware bar goes to the bottom while Manual Entry is open. Clicking a hardware suite "
             "gives that suite its own left panel: Sample ID, Notes and one box for every column the suite writes (with a Find "
             "box), Add Row, and Open Full Suite at the bottom, which opens the regular suite in the place of the data table "
             "(Back to Data Table returns). The arrow button at the top returns to the list of suites. Pictures cut from PDFs and "
             "other import extracts are kept in the toolkit data folder, chosen in Settings > Storage."},
    {"title": "Stratigraphic sequence (Harris matrix) for locus tables",
     "keywords": "stratigraphy harris matrix locus above below cuts cut by sequence level latest earliest contradiction loop excavation context strat",
     "text": "A table with a locus column and loci_above / loci_below / cut_by / cuts_into columns (for example the locus-card "
             "PDF import) gets the columns strat_group, strat_level (1 = latest), strat_levels_in_group, strat_position, "
             "strat_relations, strat_check and strat_note when it is imported, or when the Stratigraphic Position / Recording Check scheme is run on rows already loaded (it works the sequence out itself). 'adjoins' gives no order. Schemes: Stratigraphic Position, Stratigraphic Recording "
             "Check (loops, self references, loci not in the table, one-sided relations), Locus Type (recorded), Basket "
             "Material (recorded). Relative order only, no dates. Source: Harris 1979, World Archaeology 11(1), 111-117. "
             "Schemes that have a fallback class now say INSUFFICIENT DATA when a row holds none of their fields, and "
             "those rows are no longer counted as classified. Missing reader packages (pypdf, pdfplumber, pillow) are "
             "installed at start-up, and an import that needs one offers to install it."},
    {"title": "File > Import reads many file types",
     "keywords": "import file formats types json xml gpx kml geojson html word docx sqlite dbf shapefile zip gz pdf parquet stata spss sas numpy text dat prn pickle ocr scanned supported open",
     "text": "File > Import now recognises a file by its content, not only its extension. Besides CSV, TSV, Excel and "
             "ODS it reads: JSON, JSON Lines and GeoJSON; XML, GPX and KML (waypoints and track points); HTML, Markdown "
             "and Word (.docx) tables; SQLite databases; dBase .dbf and shapefile attribute tables; delimited or "
             "column-aligned text (.dat .prn .asc .tab, decimal commas); .zip .gz .bz2 .xz .tar archives (the largest "
             "readable table inside); Stata .dta, SAS, Parquet, SPSS (some need pip install pyarrow / pyreadstat) and "
             "NumPy .npy/.npz; PDF forms with fillable fields, PDF text tables and excavation locus-card PDFs (one row per basket with the locus fields repeated; needs pypdf / pdfplumber). "
             "When a file holds several tables the largest is imported and the others are named in the status line. "
             "Not supported, with a message saying why: scanned PDFs and photos (need OCR and a check by eye), "
             "pickle files (they can run code), old .doc, HDF5, MATLAB .mat. Details: docs/IMPORT.md."},
    {"title": "Open software plugins inside the main window",
     "keywords": "embed embedded inside main window separate windows software plugin tab data table switch setting",
     "text": "Tools > Settings > Interface has the checkbox 'Open software plugins inside the main window (instead of "
             "separate windows)'. It is off by default. When on, an analysis suite opens in the centre area where you "
             "can switch back and forth between it and the data table; small dialogs still open as pop-ups. "
             "If a suite is larger than the centre area, scroll bars appear."},
    {"title": "Plugin windows follow the theme",
     "keywords": "theme dark light colours plugin windows white background restart",
     "text": "Tools > Settings > Interface: 'Plugin windows follow the theme (takes effect after restart)' is on by "
             "default. Plots stay white on purpose. To switch the feature off without the settings, set the "
             "environment variable TOOLKIT_NO_WINDOW_THEMING=1. Details: docs/THEMING.md."},
    {"title": "Schemes and protocols are sorted by name",
     "keywords": "sort sorted order alphabetical name classification scheme protocol list dropdown",
     "text": "Classification schemes and protocols are listed in alphabetical order by name (numbers inside names "
             "sort naturally, so 'Zone 2' comes before 'Zone 10')."},
    {"title": "AI Assistant tab and providers",
     "keywords": "ai assistant chat claude chatgpt gemini grok deepseek ollama copilot api key provider model",
     "text": "The AI Assistant tab has a drop-down of the assistants that are enabled in the Plugin Manager. Toolkit AI "
             "is built in and works offline. Claude, ChatGPT, Gemini, Grok, DeepSeek and the OpenAI-compatible slot "
             "need your own API key (⚙ Settings in the chat panel); Ollama runs a model on your own computer. The "
             "chat panel only sends your table data if you tick 'Include my data'. Model names change often, so type "
             "a current model ID into the Model box if the listed ones stop working."},
    {"title": "Table columns: right-click a column heading",
     "keywords": "column add columns rename delete move drag hide show filter filter by value show only rows by taxon sort find replace fill tidy split combine heading header right-click spreadsheet spelling typos variants inconsistent capitals clean fix",
     "text": "Right-click a column heading to: add one or several columns (type the names separated by commas; the new columns are "
             "placed right after the one you clicked, and a similar existing name such as a typo or a different spelling is "
             "pointed out first); rename a column (if the new name is already a column you can merge them: empty cells take "
             "the other column's value); delete a column (a plain confirmation when it is empty, a warning with the number of "
             "rows when it holds data); filter this column (tick the values to keep; a bar above the table shows active filters "
             "with Clear filters); Find & Replace (this column or all, match case, whole cell, with a preview); Fill (every row, "
             "empty cells only, or empty cells from the row above); Tidy column (trim spaces, collapse double spaces, change "
             "capitals, make listed values such as n.a. empty); Split column (at a separator into new columns); Combine columns "
             "(join several into a new one); Hide this column / Show / hide columns (hidden columns stay in the data); Move "
             "left / right; Reset column order. You can also drag a heading sideways to move the column. A plain click on a "
             "heading sorts; Shift+click adds a second sort key (the headings show 1, 2 ...). Changes to the data are one step for "
             "Undo (Ctrl+Z); hidden columns, column filters and extra sort keys are saved with the project (they do not change the data)."},
    {"title": "Table rows: right-click a row, edit a cell",
     "keywords": "row cell edit duplicate blank add row fill down selected rows dropdown double-click copy delete row",
     "text": "Right-click a row for: Classify This Sample, Edit Cell, Copy Value, Copy Row, Delete Row, Fill selected rows in "
             "this column (one value for all ticked rows), Fill down from the first selected row, Duplicate selected row(s) "
             "(copies get a new Sample_ID and are added at the end of the table) and Add blank row (also at the end). While "
             "you edit a cell, a column that reuses a few words (side, taxon ...) shows a drop-down of those words; anything "
             "else can still be typed. Double-click a row to open its detail view. The AI tab can include a summary of your "
             "data when you tick Include my data, and What will be sent? shows exactly what would leave the computer."}
]

_STOP = set("""a an the of to in on for and or is are was were be been it its this that these those with as at by from
do does did can could should would will how what which when where why who i my me we you your our not no yes if then
than so into about there here have has had get use used using please toolkit""".split())


def _stem(w):
    for suf in ("ing", "ed", "es", "s"):
        if len(w) > len(suf) + 3 and w.endswith(suf):
            return w[: -len(suf)]
    return w


def tokens(text):
    out = []
    for w in re.findall(r"[a-z0-9_+#]+", (text or "").lower()):
        if len(w) < 2 or w in _STOP:
            continue
        out.append(_stem(w))
        if "_" in w:                              # scheme_ids also match their parts
            out.extend(_stem(p) for p in w.split("_") if len(p) > 1 and p not in _STOP)
    return out


class DocIndex:
    """BM25-style index over document sections."""

    def __init__(self, root=".", extra_notes=FEATURE_NOTES):
        self.chunks = []                          # {source, heading, text, tf, len}
        self._df = Counter()
        self._avg = 1.0
        try:
            self._load(Path(root), extra_notes)
        except Exception:
            pass                                  # an index that is empty is fine; answers fall back

    # ---------------------------------------------------------------- build
    def _add(self, source, heading, text):
        body = re.sub(r"\s+", " ", text).strip()
        if len(body) < 40:
            return
        toks = tokens(heading) * 3 + tokens(body)     # heading words count more
        if not toks:
            return
        self.chunks.append({"source": source, "heading": heading, "text": body, "tf": Counter(toks), "len": len(toks)})

    def _load(self, root, extra_notes):
        for pattern in SOURCE_GLOBS:
            for path in sorted(root.glob(pattern)):
                if path.name in SKIP_FILES:
                    continue
                try:
                    raw = path.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
                self._split(path.as_posix(), raw)
        for n in extra_notes:
            self._add("built-in note", n["title"], n["title"] + ". " + n["keywords"] + ". " + n["text"])
            self.chunks[-1]["text"] = n["text"]
        for c in self.chunks:
            for t in c["tf"]:
                self._df[t] += 1
        if self.chunks:
            self._avg = sum(c["len"] for c in self.chunks) / len(self.chunks)

    def _split(self, source, raw, max_chars=1400):
        heading, buf = Path(source).stem.replace("_", " "), []

        def flush():
            text = "\n".join(buf).strip()
            while len(text) > max_chars:          # long sections: cut at a paragraph or sentence end
                cut = max(text.rfind("\n\n", 0, max_chars), text.rfind(". ", 0, max_chars))
                cut = cut if cut > 300 else max_chars
                self._add(source, heading, text[:cut])
                text = text[cut:].lstrip(". \n")
            self._add(source, heading, text)

        in_code = False
        for line in raw.splitlines():
            if line.strip().startswith("```"):
                in_code = not in_code
            m = None if in_code else re.match(r"^#{1,4}\s+(.*)", line)
            if m:
                flush(); buf = []
                heading = m.group(1).strip("# ").strip() or heading
            else:
                buf.append(line)
        flush()

    # ---------------------------------------------------------------- query
    def search(self, query, k=3, min_score=2.0):
        q = tokens(query)
        if not q or not self.chunks:
            return []
        n, scored = len(self.chunks), []
        for c in self.chunks:
            s = 0.0
            for t in set(q):
                f = c["tf"].get(t, 0)
                if not f:
                    continue
                idf = math.log(1 + (n - self._df[t] + 0.5) / (self._df[t] + 0.5))
                s += idf * f * 2.5 / (f + 1.5 * (0.25 + 0.75 * c["len"] / self._avg))
            if s >= min_score:
                scored.append((s, c))
        scored.sort(key=lambda x: -x[0])
        out, seen = [], set()
        for s, c in scored:
            key = (c["source"], c["heading"])
            if key in seen:
                continue
            seen.add(key)
            out.append({"score": round(s, 2), "source": c["source"], "heading": c["heading"], "text": c["text"]})
            if len(out) >= k:
                break
        return out


def close_matches(query, candidates, n=3, cutoff=0.6):
    """Typo-tolerant suggestions: returns up to n candidate names that look like `query`."""
    q = (query or "").lower().strip()
    if not q:
        return []
    names = {}
    for c in candidates:
        names.setdefault(str(c).lower(), str(c))
    hits = get_close_matches(q, list(names), n=n, cutoff=cutoff)
    for low, orig in names.items():                # also word-level: 'zooarch suit' ~ 'zooarchaeology suite'
        if low not in hits and any(SequenceMatcher(None, q, w).ratio() >= max(cutoff, 0.75) for w in low.split()):
            hits.append(low)
    return [names[h] for h in hits[:n]]
