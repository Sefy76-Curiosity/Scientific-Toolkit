"""
Taxon handling for the zooarchaeology suite (pure logic, no Tk).

The suite's selectors used to offer only the taxa of the reference database (the animals that have a published
standard for the Log Size Index). Everything recorded in the table but not in that database - chicken, rat, fish,
"mammalia indet" ... - was missing. This module lists EVERY taxon that is in the data, merges spelling variants
of the same entry, and says which of them have a reference standard.

Nothing here edits the data: the table keeps exactly what was typed. Merging is for counting and listing only.
"""
import re
from collections import Counter


def clean(raw):
    """Trim and collapse blanks. '' for None."""
    return re.sub(r"\s+", " ", str(raw or "")).strip()


def _key(text):
    return clean(text).lower()


def _elements_in(samples):
    out = set()
    for s in samples:
        e = _key(s.get("element") or s.get("bone"))
        if e:
            out.add(e)
    return out


def _tail_is_element(tail, elements):
    """True when the text after a taxon name is just a bone name ('coracoid', '.Long bone')."""
    t = re.sub(r"^[\s.,;:/\-]+|[\s.,;:/\-]+$", "", tail.lower())
    return bool(t) and (t in elements or any(t == e or t.startswith(e + " ") for e in elements))


def canonical_map(samples):
    """{recorded taxon text: name used for listing/counting}.

    * 'Bos taurus', 'bos taurus ' and 'BOS TAURUS' are one taxon (most frequent spelling is shown).
    * 'gallus domesticus coracoid' folds into 'gallus domesticus' when 'gallus domesticus' is itself recorded and
      the extra word is a bone name that occurs in the element column (the bone was typed into the taxon cell).
      Species epithets are never folded: 'sus' and 'sus scrofa' stay two entries.
    """
    spelled = {}                                   # key -> Counter of spellings
    for s in samples:
        raw = clean(s.get("taxon") or s.get("species"))
        if raw:
            spelled.setdefault(raw.lower(), Counter())[raw] += 1
    shown = {k: c.most_common(1)[0][0] for k, c in spelled.items()}
    elements = _elements_in(samples)
    fold = {}
    for k in shown:
        best = None
        for p in shown:
            if p != k and len(p) >= 3 and k.startswith(p) and _tail_is_element(k[len(p):], elements):
                if best is None or len(p) > len(best):
                    best = p
        fold[k] = best or k
    # a folded target could itself be folded (chain): resolve to the end
    for k in list(fold):
        seen = 0
        while fold[fold[k]] != fold[k] and seen < 5:
            fold[k] = fold[fold[k]]
            seen += 1
    out = {}
    for s in samples:
        raw = clean(s.get("taxon") or s.get("species"))
        if raw:
            out[raw] = shown[fold[raw.lower()]]
    return out


def canonical(raw, cmap):
    raw = clean(raw)
    return cmap.get(raw, raw)


def taxa_in_data(samples):
    """[(taxon, number of specimens)] - every taxon recorded, most frequent first."""
    cmap = canonical_map(samples)
    counts = Counter()
    for s in samples:
        raw = clean(s.get("taxon") or s.get("species"))
        if raw:
            counts[cmap.get(raw, raw)] += 1
    return sorted(counts.items(), key=lambda kv: (-kv[1], kv[0].lower()))


def merge_choices(reference_taxa, samples):
    """Selector list: the reference taxa first (they can be calculated), then every other taxon in the data.
    Returns (choices, data_counts, without_reference) where without_reference is the set of data taxa that have no
    reference standard."""
    refs = sorted(reference_taxa, key=str.lower)
    ref_keys = {r.lower() for r in refs}
    in_data = taxa_in_data(samples)
    counts = dict(in_data)
    extra = [t for t, _ in in_data if t.lower() not in ref_keys]
    return refs + extra, counts, set(extra)


_BIRD = {"gallus", "chicken", "fowl", "aves", "avian", "bird", "anser", "goose", "anas", "duck", "columba", "pigeon",
         "phasianidae", "galliformes", "meleagris", "turkey", "struthio"}
_FISH = {"pisces", "fish", "lates", "siluriformes", "cyprinidae", "sparidae", "clarias", "tilapia", "mugil", "perciformes"}
_MAMMAL = {"mammalia", "mammal", "bos", "bovine", "cattle", "ovis", "capra", "sheep", "goat", "caprine", "ovicaprid",
           "sus", "pig", "boar", "equus", "horse", "donkey", "equid", "canis", "dog", "wolf", "felis", "cat", "cervus",
           "dama", "deer", "gazella", "rattus", "rat", "mus", "rodentia", "lepus", "oryctolagus", "rabbit", "vulpes",
           "camelus", "camel", "homo"}


def taxon_class(raw):
    """'Mammal', 'Bird', 'Fish' or '' - the class the isotope (TDF) tables are organised by."""
    words = set(re.findall(r"[a-z]+", str(raw or "").lower()))
    if words & _BIRD:
        return "Bird"
    if words & _FISH:
        return "Fish"
    if words & _MAMMAL:
        return "Mammal"
    return ""


# ======================================================================================================
# The taxon book: names of animals that can be recognised, searched and classified
# ======================================================================================================
import gzip
import json
import os

_CLASS_TO_ANIMAL = {
    "Mammalia": "Mammal", "Aves": "Bird", "Amphibia": "Amphibian",
    "Squamata": "Reptile", "Testudines": "Reptile", "Crocodylia": "Reptile", "Sphenodontia": "Reptile",
    "Elasmobranchii": "Fish", "Holocephali": "Fish", "Petromyzonti": "Fish", "Myxini": "Fish",
    "Coelacanthi": "Fish", "Dipneusti": "Fish",
}
_NOISE_WORDS = {"cf", "cf.", "aff", "aff.", "sp", "sp.", "spp", "spp.", "?", "indet", "indet.", "sensu", "lato"}


def animal_class(entry):
    """'Mammal', 'Bird', 'Fish', 'Reptile', 'Amphibian' or '' for a book entry (dict)."""
    if not entry:
        return ""
    cls = entry.get("class") or ""
    if cls in _CLASS_TO_ANIMAL:
        return _CLASS_TO_ANIMAL[cls]
    if entry.get("order", "").endswith("iformes") or entry.get("rank") == "CATEGORY" and entry["name"].startswith("Pisces"):
        return "Fish"
    if entry.get("rank") == "CATEGORY" and entry["name"].startswith("Reptilia"):
        return "Reptile"
    return ""


def _norm(text):
    t = re.sub(r"[\s_]+", " ", str(text or "").lower()).strip()
    return t


def _strip_noise(text):
    words = [w for w in _norm(text).replace("(", " ").replace(")", " ").split(" ")]
    return " ".join(w for w in words if w and w not in _NOISE_WORDS)


class TaxonBook:
    """Curated list (ships with the suite) + optional full vertebrate list (downloaded). Read-only lookups."""

    def __init__(self):
        self.entries = []              # list of dict (see _make)
        self.by_name = {}              # lower-case accepted name -> entry
        self.by_alias = {}             # lower-case alias / synonym / common name -> entry
        self.sources = {}              # 'curated' / 'full' -> source info dict
        self._search_index = None

    # ---- loading --------------------------------------------------------------------------------------
    def load_curated(self, path):
        with gzip.open(path, "rt", encoding="utf-8") as f:
            data = json.load(f)
        for e in data.get("entries", []):
            names = e.get("names") or {}
            english = list(names.get("eng", []))
            other = [n for lang, lst in names.items() if lang != "eng" for n in lst]
            self._add({"key": e.get("key"), "name": e["name"], "rank": e.get("rank", ""), "class": e.get("class", ""),
                       "order": e.get("order", ""), "family": e.get("family", ""), "genus": e.get("genus", ""),
                       "extinct": e.get("extinct", 0), "english": english, "names": names, "other_names": other,
                       "aliases": e.get("aliases", []), "kind": e.get("kind", "taxon"), "groups": e.get("groups", []),
                       "note": e.get("note", ""), "source": "curated"}, overwrite=True)
        self.sources["curated"] = data.get("source", {})
        self.sources["curated"]["count"] = data.get("count", 0)
        self._search_index = None

    def load_full(self, path):
        with gzip.open(path, "rt", encoding="utf-8") as f:
            data = json.load(f)
        cols = data["columns"]
        ix = {c: i for i, c in enumerate(cols)}
        added = 0
        for r in data["rows"]:
            name = r[ix["name"]]
            if _norm(name) in self.by_name:          # the curated entry (more detail) stays
                continue
            self._add({"key": r[ix["key"]], "name": name, "rank": r[ix["rank"]], "class": r[ix["class"]],
                       "order": r[ix["order"]], "family": r[ix["family"]], "genus": r[ix["genus"]],
                       "extinct": r[ix["extinct"]], "english": list(r[ix["english"]]), "names": {}, "other_names": [],
                       "aliases": [], "kind": "taxon", "groups": [], "note": "", "source": "full"})
            added += 1
        self.sources["full"] = dict(data.get("source", {}), count=data.get("count", added))
        self._search_index = None

    def unload_full(self):
        keep = [e for e in self.entries if e["source"] != "full"]
        self.entries = []
        self.by_name, self.by_alias = {}, {}
        for e in keep:
            self._add(e, overwrite=True)
        self.sources.pop("full", None)
        self._search_index = None

    def _add(self, e, overwrite=False):
        self.entries.append(e)
        self.by_name.setdefault(_norm(e["name"]), e)
        for a in list(e.get("aliases", [])) + list(e.get("english", [])) + list(e.get("other_names", [])):
            k = _norm(a)
            if not k:
                continue
            cur = self.by_alias.get(k)
            # a name shared by several entries (e.g. 'sheep'): prefer the species, and a taxon over a recording category
            if cur is None or (e["rank"] == "SPECIES" and cur["rank"] != "SPECIES" and e["kind"] == "taxon"):
                self.by_alias[k] = e

    # ---- recognising a recorded name --------------------------------------------------------------------
    def lookup(self, raw):
        """(entry, how) for a name as recorded ('gallus domesticus', 'Lates cf. Niloticus', 'ovis/capra' ...);
        (None, '') when the book does not know it. how: 'name', 'alias' or 'cleaned'."""
        text = _norm(raw)
        if not text:
            return None, ""
        for probe, tag in ((text, ""), (_strip_noise(text), "cleaned")):
            if not probe:
                continue
            if probe in self.by_name:
                return self.by_name[probe], tag or "name"
            if probe in self.by_alias:
                return self.by_alias[probe], tag or "alias"
        return None, ""

    # ---- searching -----------------------------------------------------------------------------------------
    def _index(self):
        if self._search_index is None:
            self._search_index = [(e, " | ".join([e["name"], e["family"], " ".join(e.get("aliases", [])),
                                                 " ".join(e.get("english", [])), " ".join(e.get("other_names", []))]).lower())
                                  for e in self.entries]
        return self._search_index

    def search(self, text, limit=300, animal=None, only_names=None):
        """Entries whose scientific name, family, synonym or common name (any language) contains every word of `text`.
        Best matches first (name starts with the text, then whole-word, then the rest)."""
        words = [w for w in _norm(text).split(" ") if w]
        if not words and not animal and not only_names:
            return []
        hits = []
        q = " ".join(words)
        for e, hay in self._index():
            if animal and animal_class(e) != animal:
                continue
            if only_names is not None and _norm(e["name"]) not in only_names:
                continue
            if all(w in hay for w in words):
                name = e["name"].lower()
                rank = 0 if name == q else 1 if name.startswith(q) else 2 if any(
                    n.lower() == q for n in e.get("english", []) + e.get("aliases", [])) else 3
                hits.append((rank, e["kind"] != "taxon", e["rank"] != "SPECIES", name, e))
        hits.sort(key=lambda h: h[:4])
        return [h[4] for h in hits[:limit]]

    def describe(self, e):
        lines = [f"{e['name']}" + (f"  ({e['rank'].lower()})" if e.get("rank") and e["rank"] != "CATEGORY" else "")]
        if e["kind"] == "category":
            lines.append("Recording category - a convention, not a taxon. " + e.get("note", ""))
        else:
            chain = [x for x in (e.get("class"), e.get("order"), e.get("family"), e.get("genus")) if x]
            if chain:
                lines.append("Classification: " + " > ".join(chain))
            if e.get("extinct"):
                lines.append("Extinct")
        if e.get("english"):
            lines.append("English: " + ", ".join(e["english"]))
        for lang, lst in (e.get("names") or {}).items():
            if lang != "eng" and lst:
                lines.append(f"{lang}: " + ", ".join(lst))
        if e.get("aliases"):
            lines.append("Also recorded as: " + ", ".join(e["aliases"][:12]))
        src = self.sources.get(e["source"], {})
        if src.get("doi"):
            lines.append(f"Source: {src.get('name', '')} {src['doi']} ({src.get('licence', '')})")
        return "\n".join(lines)


def taxon_class_with_book(raw, book=None):
    """Class of animal for a recorded taxon: the book first, the word lists as a fallback."""
    if book is not None:
        entry, _ = book.lookup(raw)
        cls = animal_class(entry)
        if cls:
            return cls
    return taxon_class(raw)
