"""
Builds config/zooarch_taxa_curated.json.gz - the taxon list that ships with the zooarchaeology suite.

Two kinds of entries:
  * taxa      - the names below are MY CHOICE of what archaeological fauna commonly contains (Levant, Mediterranean,
                Europe, Near East, North Africa; domestic, wild, fish, birds, small vertebrates, extinct megafauna).
                Every name is then VERIFIED against the GBIF Backbone Taxonomy (a DOI-cited checklist): accepted
                name, synonym resolved to its accepted name (the synonym is kept as an alias), classification and
                common names (English, Hebrew, Arabic, French, Spanish, Italian, German, Turkish ...) are taken from
                GBIF. A name GBIF does not recognise is dropped and listed in the report - never guessed.
  * categories - recording conventions that are not taxa ("Ovis/Capra", "large mammal", "mammalia indet").
                They are flagged kind="category" and carry no taxonomy claim.
"""
import gzip
import json
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date

API = "https://api.gbif.org/v1"
BACKBONE = "d7dddbf4-2cf0-4f39-9b2a-bb099caae36c"
LANGS = ["eng", "heb", "ara", "fra", "spa", "ita", "deu", "tur", "por", "rus", "nld", "ell"]
MAX_PER_LANG = 5

SPECIES = {
    "Domestic and commensal mammals": """
Bos taurus; Bos indicus; Bubalus bubalis; Ovis aries; Capra hircus; Sus domesticus; Equus caballus; Equus asinus;
Camelus dromedarius; Camelus bactrianus; Canis familiaris; Felis catus; Oryctolagus cuniculus; Cavia porcellus;
Lama glama; Vicugna pacos; Mus musculus; Rattus rattus; Rattus norvegicus; Mesocricetus auratus""",
    "Wild ungulates": """
Bos primigenius; Bison bonasus; Bison priscus; Bubalus arnee; Syncerus caffer; Ovis orientalis; Ovis musimon;
Ovis ammon; Capra aegagrus; Capra ibex; Capra nubiana; Capra pyrenaica; Rupicapra rupicapra; Gazella gazella;
Gazella dorcas; Gazella subgutturosa; Gazella leptoceros; Oryx leucoryx; Oryx dammah; Addax nasomaculatus;
Alcelaphus buselaphus; Cervus elaphus; Dama dama; Dama mesopotamica; Capreolus capreolus; Alces alces;
Rangifer tarandus; Sus scrofa; Hippopotamus amphibius; Equus hemionus; Equus africanus; Equus ferus; Equus grevyi;
Equus hydruntinus; Giraffa camelopardalis; Saiga tatarica; Antilope cervicapra; Ammotragus lervia; Tragelaphus""",
    "Carnivores": """
Canis lupus; Canis aureus; Vulpes vulpes; Vulpes zerda; Vulpes rueppellii; Vulpes cana; Hyaena hyaena; Crocuta crocuta;
Panthera leo; Panthera pardus; Panthera tigris; Felis silvestris; Felis chaus; Felis margarita; Lynx lynx;
Lynx pardinus; Caracal caracal; Acinonyx jubatus; Ursus arctos; Ursus spelaeus; Meles meles; Martes foina;
Martes martes; Mustela nivalis; Mustela putorius; Lutra lutra; Genetta genetta; Herpestes ichneumon; Ictonyx libycus;
Vormela peregusna; Mellivora capensis""",
    "Small mammals": """
Lepus europaeus; Lepus capensis; Lepus timidus; Erinaceus europaeus; Hemiechinus auritus; Paraechinus aethiopicus;
Hystrix indica; Hystrix cristata; Sciurus vulgaris; Castor fiber; Myocastor coypus; Acomys cahirinus; Acomys russatus;
Meriones tristrami; Meriones crassus; Gerbillus dasyurus; Spalax ehrenbergi; Microtus guentheri; Apodemus sylvaticus;
Apodemus mystacinus; Glis glis; Eliomys melanurus; Procavia capensis; Crocidura russula; Suncus etruscus;
Rousettus aegyptiacus; Pipistrellus kuhlii; Talpa europaea""",
    "Extinct megafauna": """
Mammuthus primigenius; Palaeoloxodon antiquus; Coelodonta antiquitatis; Megaloceros giganteus; Crocuta spelaea;
Panthera spelaea; Ursus deningeri; Stephanorhinus kirchbergensis; Stephanorhinus hemitoechus; Elasmotherium sibiricum;
Hippopotamus antiquus; Sus scrofa; Bos primigenius; Equus ovodovi; Equus hemionus""",
    "Primates, humans and marine mammals": """
Homo sapiens; Macaca sylvanus; Papio hamadryas; Chlorocebus aethiops; Tursiops truncatus; Delphinus delphis;
Phocoena phocoena; Stenella coeruleoalba; Monachus monachus; Phoca vitulina; Halichoerus grypus; Balaenoptera physalus;
Physeter macrocephalus; Elephas maximus; Loxodonta africana""",
    "Domestic and wild birds": """
Gallus gallus; Gallus domesticus; Meleagris gallopavo; Numida meleagris; Pavo cristatus; Phasianus colchicus;
Alectoris chukar; Alectoris graeca; Alectoris rufa; Ammoperdix heyi; Perdix perdix; Coturnix coturnix; Tetrao urogallus;
Lagopus lagopus; Anser anser; Anser albifrons; Anser fabalis; Branta bernicla; Cygnus olor; Cygnus cygnus;
Anas platyrhynchos; Anas crecca; Anas acuta; Anas penelope; Spatula clypeata; Mareca strepera; Aythya ferina;
Aythya fuligula; Tadorna tadorna; Columba livia; Columba palumbus; Streptopelia turtur; Streptopelia decaocto;
Struthio camelus; Grus grus; Otis tarda; Ciconia ciconia; Ciconia nigra; Phalacrocorax carbo; Pelecanus onocrotalus;
Corvus corax; Corvus corone; Corvus frugilegus; Pica pica; Garrulus glandarius; Turdus merula; Turdus philomelos;
Passer domesticus; Falco tinnunculus; Falco peregrinus; Buteo buteo; Aquila chrysaetos; Aquila heliaca; Bubo bubo;
Strix aluco; Tyto alba; Athene noctua; Gyps fulvus; Neophron percnopterus; Fulica atra; Larus michahellis;
Larus argentatus; Pterocles orientalis; Burhinus oedicnemus; Francolinus francolinus; Ardea cinerea; Platalea leucorodia;
Threskiornis aethiopicus; Phoenicopterus roseus; Upupa epops; Alca torda; Pinguinus impennis""",
    "Fish": """
Sparus aurata; Dentex dentex; Pagrus pagrus; Pagrus major; Pagellus erythrinus; Diplodus sargus; Diplodus vulgaris;
Lithognathus mormyrus; Boops boops; Sarpa salpa; Oblada melanura; Epinephelus marginatus; Epinephelus aeneus;
Epinephelus costae; Mycteroperca rubra; Dicentrarchus labrax; Mugil cephalus; Chelon labrosus; Liza ramada;
Sarda sarda; Thunnus thynnus; Scomber japonicus; Scomber scombrus; Sphyraena sphyraena; Pomatomus saltatrix;
Seriola dumerili; Trachurus mediterraneus; Argyrosomus regius; Umbrina cirrosa; Sciaena umbra; Sciaena umbra;
Lates niloticus; Clarias gariepinus; Oreochromis niloticus; Sarotherodon galilaeus; Tilapia zillii; Coptodon zillii;
Tristramella simonis; Carasobarbus canis; Luciobarbus longiceps; Capoeta damascina; Silurus glanis; Cyprinus carpio;
Anguilla anguilla; Salmo trutta; Salmo salar; Esox lucius; Sander lucioperca; Perca fluviatilis; Abramis brama;
Rutilus rutilus; Tinca tinca; Gadus morhua; Merluccius merluccius; Clupea harengus; Sardina pilchardus;
Engraulis encrasicolus; Conger conger; Muraena helena; Siganus rivulatus; Siganus luridus; Pagrus auriga;
Acanthopagrus bifasciatus; Lutjanus bohar; Lethrinus nebulosus; Scarus ghobban; Balistes capriscus; Xiphias gladius;
Acipenser sturio; Huso huso; Raja clavata; Carcharhinus plumbeus; Mustelus mustelus; Squatina squatina;
Labrus merula; Labrus viridis; Coris julis; Serranus cabrilla; Epinephelus caninus; Zeus faber; Lophius piscatorius;
Solea solea; Pleuronectes platessa; Scophthalmus maximus; Cyprinus carpio""",
    "Reptiles and amphibians": """
Testudo graeca; Testudo hermanni; Testudo kleinmanni; Emys orbicularis; Mauremys rivulata; Mauremys caspica;
Trionyx triunguis; Chelonia mydas; Caretta caretta; Eretmochelys imbricata; Varanus griseus; Varanus niloticus;
Uromastyx aegyptia; Chamaeleo chamaeleon; Laudakia stellio; Agama savignii; Ophisaurus apodus; Natrix natrix;
Natrix tessellata; Vipera palaestinae; Daboia palaestinae; Coluber jugularis; Malpolon monspessulanus;
Hemorrhois nummifer; Crocodylus niloticus; Pelophylax bedriagae; Pelophylax ridibundus; Bufotes viridis; Bufo bufo;
Hyla savignyi; Salamandra infraimmaculata; Rana temporaria""",
}

HIGHER = {
    "CLASS": ["Mammalia", "Aves", "Amphibia", "Squamata", "Testudines", "Crocodylia", "Elasmobranchii"],
    "ORDER": ["Artiodactyla", "Perissodactyla", "Carnivora", "Rodentia", "Lagomorpha", "Primates", "Proboscidea",
              "Chiroptera", "Eulipotyphla", "Cetacea", "Hyracoidea", "Galliformes", "Anseriformes", "Columbiformes",
              "Passeriformes", "Accipitriformes", "Falconiformes", "Strigiformes", "Pelecaniformes",
              "Charadriiformes", "Gruiformes", "Cypriniformes", "Perciformes", "Siluriformes", "Salmoniformes",
              "Anguilliformes", "Gadiformes", "Clupeiformes", "Pleuronectiformes", "Tetraodontiformes",
              "Anura", "Caudata"],
    "FAMILY": ["Bovidae", "Cervidae", "Suidae", "Equidae", "Camelidae", "Canidae", "Felidae", "Mustelidae", "Ursidae",
               "Hyaenidae", "Leporidae", "Muridae", "Cricetidae", "Gerbillidae", "Sciuridae", "Erinaceidae",
               "Hominidae", "Hippopotamidae", "Elephantidae", "Giraffidae", "Phasianidae", "Anatidae", "Columbidae",
               "Corvidae", "Accipitridae", "Falconidae", "Strigidae", "Laridae", "Gruidae", "Otididae", "Ciconiidae",
               "Cyprinidae", "Cichlidae", "Clariidae", "Sparidae", "Serranidae", "Mugilidae", "Scombridae",
               "Carangidae", "Salmonidae", "Anguillidae", "Siluridae", "Centrarchidae", "Percidae", "Siganidae",
               "Labridae", "Scaridae", "Haemulidae", "Lutjanidae", "Sciaenidae", "Testudinidae", "Emydidae",
               "Geoemydidae", "Trionychidae", "Cheloniidae", "Viperidae", "Colubridae", "Lacertidae", "Agamidae",
               "Varanidae", "Ranidae", "Bufonidae", "Delphinidae", "Phocidae"],
    "SUBFAMILY": ["Caprinae", "Bovinae", "Antilopinae", "Hippotraginae", "Reduncinae", "Alcelaphinae", "Cervinae",
                  "Capreolinae", "Murinae", "Gerbillinae", "Arvicolinae", "Caninae", "Felinae", "Mustelinae"],
    "GENUS": ["Bos", "Bison", "Bubalus", "Ovis", "Capra", "Sus", "Equus", "Camelus", "Canis", "Vulpes", "Felis",
              "Panthera", "Lepus", "Cervus", "Dama", "Gazella", "Capreolus", "Rattus", "Mus", "Gallus", "Anser", "Anas",
              "Columba", "Testudo", "Sparus", "Mugil", "Clarias", "Tilapia", "Oreochromis", "Epinephelus", "Pagrus",
              "Diplodus", "Thunnus", "Mauremys", "Pelophylax", "Rana", "Bufo"],
}

# recording conventions: NOT taxa. (name, class it belongs to, note, aliases)
CATEGORIES = [
    ("Ovis/Capra", "Mammalia", "sheep or goat, not told apart (the commonest recording convention for caprines)",
     ["ovis capra", "ovis/capra", "o/c", "oc", "sheep/goat", "sheep goat", "caprine", "caprines", "caprini", "ovicaprid",
      "ovicaprine", "ovicaprids", "capra/ovis"]),
    ("Bos/Bison", "Mammalia", "cattle or bison, not told apart", ["bos/bison", "bos bison", "bos/bison sp."]),
    ("Large mammal", "Mammalia", "size class: cattle, horse, large deer or bigger",
     ["large mammal indet", "large mammal indet.", "large ungulate", "large mammals", "lm"]),
    ("Medium mammal", "Mammalia", "size class: sheep, goat, pig, deer, dog size", ["medium mammal indet", "medium mammal indet.",
     "medium ungulate", "medium mammals", "mm", "sheep-sized", "sheep sized"]),
    ("Small mammal", "Mammalia", "size class: hare, cat, small carnivore, rodent size",
     ["small mammal indet", "small mammal indet.", "small mammals", "sm"]),
    ("Micromammal", "Mammalia", "size class: mouse, vole, shrew size", ["micromammal indet", "micromammals", "microfauna",
     "micro-mammal"]),
    ("Mammalia indet.", "Mammalia", "mammal, no further identification",
     ["mammalia indet", "mammalia indet.", "mammal indet", "mammal indet.", "mammalia", "mammal", "mammals", "indet mammal",
      "indeterminate mammal", "unidentified mammal"]),
    ("Large bird", "Aves", "size class: goose, turkey, crane, bustard and bigger", ["large bird indet", "large birds"]),
    ("Medium bird", "Aves", "size class: chicken, duck, pigeon, partridge size", ["medium bird indet", "medium birds"]),
    ("Small bird", "Aves", "size class: thrush, sparrow size", ["small bird indet", "small birds", "passerine"]),
    ("Aves indet.", "Aves", "bird, no further identification",
     ["aves indet", "aves indet.", "aves indert", "aves indert.", "bird indet", "bird indet.", "aves", "bird", "birds",
      "unidentified bird", "indeterminate bird"]),
    ("Pisces indet.", "", "fish, no further identification",
     ["pisces", "pisces indet", "pisces indet.", "pisces indert", "pisces indert.", "fish", "fish indet", "fish indet.",
      "fishes", "unidentified fish", "indeterminate fish"]),
    ("Reptilia indet.", "", "reptile, no further identification", ["reptilia", "reptilia indet", "reptilia indet.", "reptile",
     "reptiles", "reptile indet"]),
    ("Amphibia indet.", "Amphibia", "amphibian, no further identification", ["amphibia indet", "amphibia indet.", "amphibian",
     "amphibians", "frog/toad", "anura indet"]),
    ("Indeterminate", "", "not identified to any group",
     ["indet", "indet.", "indeterminate", "unidentified", "unid", "unid.", "unknown", "nid", "n.i.d.", "ni", "?"]),
    ("Large ungulate (cattle/horse size)", "Mammalia", "size class", ["cattle/horse size", "cattle-sized", "cattle sized"]),
    ("Equus sp. (horse/donkey/hemione)", "Mammalia", "any equid, not told apart",
     ["equus sp", "equus sp.", "equid", "equids", "equid indet", "horse/donkey", "horse/ass"]),
    ("Sus sp. (pig/wild boar)", "Mammalia", "pig or wild boar, not told apart (domestic/wild)",
     ["sus sp", "sus sp.", "sus", "sus domesticus/scrofa", "sus scrofa/domesticus", "pig/boar", "pig/wild boar"]),
    ("Canis sp. (dog/wolf/jackal)", "Mammalia", "dog, wolf or jackal, not told apart",
     ["canis sp", "canis sp.", "canis", "dog/wolf", "canid", "canids", "canid indet"]),
]


def _get(path, params=None, tries=5):
    url = API + path + ("?" + urllib.parse.urlencode(params) if params else "")
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "scientific-toolkit-taxa/1.0"}),
                                        timeout=90) as r:
                return json.load(r)
        except Exception as exc:
            err = exc
            time.sleep(1.5 * (i + 1))
    raise RuntimeError(f"{url}: {err}")


def vernaculars(key):
    out = {}
    offset = 0
    while True:
        page = _get(f"/species/{key}/vernacularNames", {"limit": 500, "offset": offset})
        for v in page.get("results", []):
            lang, name = v.get("language"), (v.get("vernacularName") or "").strip()
            if lang in LANGS and name:
                lst = out.setdefault(lang, [])
                if name.lower() not in {x.lower() for x in lst} and len(lst) < MAX_PER_LANG:
                    lst.append(name)
        if page.get("endOfRecords", True):
            return out
        offset += 500


def resolve(name, rank=None):
    """-> (entry dict or None, note). Entry fields come from GBIF only."""
    params = {"name": name, "kingdom": "Animalia", "strict": "true"}
    if rank:
        params["rank"] = rank
    m = _get("/species/match", params)
    if rank and not (m.get("matchType") == "EXACT" and m.get("rank") == rank and m.get("status") == "ACCEPTED"):
        # GBIF answers with a higher rank when it cannot place a bare genus/family name: retry with a class hint and
        # accept only an EXACT match at the requested rank.
        for cls in ("Mammalia", "Aves", "Actinopterygii", "Amphibia", "Squamata", "Testudines", "Chondrichthyes", ""):
            q = dict(params, phylum="Chordata", strict="false")
            if cls:
                q["class"] = cls
            m2 = _get("/species/match", q)
            if m2.get("matchType") == "EXACT" and m2.get("rank") == rank and m2.get("status") == "ACCEPTED":
                m = m2
                break
    if m.get("matchType") in ("NONE", None) or not m.get("usageKey"):
        return None, f"not found in the GBIF backbone ({m.get('matchType')})"
    if m.get("matchType") not in ("EXACT",):
        return None, f"only a {m.get('matchType')} match ({m.get('scientificName')}) - not accepted"
    if m.get("phylum") != "Chordata":
        return None, f"not a chordate ({m.get('phylum')})"
    key = m.get("acceptedUsageKey") or m["usageKey"]
    status = m.get("status")
    rec = _get(f"/species/{key}")
    if rec.get("taxonomicStatus") != "ACCEPTED":
        return None, f"resolves to {rec.get('canonicalName')} which is {rec.get('taxonomicStatus')}"
    entry = {
        "key": key, "name": rec.get("canonicalName"), "rank": rec.get("rank"),
        "class": rec.get("class") or "", "order": rec.get("order") or "", "family": rec.get("family") or "",
        "genus": rec.get("genus") or "", "extinct": 1 if rec.get("extinct") else 0,
        "names": vernaculars(key),
        "synonym_of_input": name if (rec.get("canonicalName") or "").lower() != name.lower() else "",
    }
    note = "accepted" if not entry["synonym_of_input"] else f"synonym -> {entry['name']}"
    return entry, note


def main(out_path, report_path):
    wanted = []                                    # (group, name, rank)
    for group, text in SPECIES.items():
        for n in [x.strip() for x in text.replace("\n", " ").split(";") if x.strip()]:
            wanted.append((group, n, None))
    for rank, names in HIGHER.items():
        for n in names:
            wanted.append((f"Higher taxa ({rank.lower()})", n, rank))
    seen, jobs = set(), []
    for g, n, r in wanted:
        if (n.lower(), r) not in seen:
            seen.add((n.lower(), r))
            jobs.append((g, n, r))
    print(len(jobs), "names to verify", flush=True)

    def work(job):
        g, n, r = job
        try:
            return job, resolve(n, r)
        except Exception as exc:
            return job, (None, f"lookup failed: {exc}")

    results = []
    with ThreadPoolExecutor(max_workers=5) as pool:
        for i, res in enumerate(pool.map(work, jobs), 1):
            results.append(res)
            if i % 50 == 0:
                print(i, "done", flush=True)

    entries, by_key, report = [], {}, []
    for (g, n, r), (entry, note) in results:
        if entry is None:
            report.append(f"DROPPED  {n:34s} ({g}): {note}")
            continue
        report.append(f"{'OK      ' if not entry['synonym_of_input'] else 'SYNONYM '} {n:34s} -> {entry['name']} [{entry['rank']}] ({g}) {note}")
        k = entry["key"]
        if k in by_key:
            e = by_key[k]
            if entry["synonym_of_input"] and entry["synonym_of_input"].lower() not in [a.lower() for a in e["aliases"]]:
                e["aliases"].append(entry["synonym_of_input"])
            if g not in e["groups"]:
                e["groups"].append(g)
            continue
        e = {k2: entry[k2] for k2 in ("key", "name", "rank", "class", "order", "family", "genus", "extinct", "names")}
        e["kind"] = "taxon"
        e["groups"] = [g]
        e["aliases"] = [entry["synonym_of_input"]] if entry["synonym_of_input"] else []
        by_key[k] = e
        entries.append(e)
    for name, cls, note, aliases in CATEGORIES:
        entries.append({"key": None, "name": name, "rank": "CATEGORY", "class": cls, "order": "", "family": "",
                        "genus": "", "extinct": 0, "names": {}, "kind": "category", "groups": ["Recording categories"],
                        "aliases": aliases, "note": note})
    meta = _get(f"/dataset/{BACKBONE}")
    content = {
        "format": 1,
        "source": {"name": meta.get("title"), "doi": "https://doi.org/" + str(meta.get("doi")),
                   "licence": "CC BY 4.0 (" + str(meta.get("license")) + ")", "published": str(meta.get("pubDate"))[:10],
                   "citation": (meta.get("citation") or {}).get("text", ""), "verified": date.today().isoformat(),
                   "note": "Names chosen by the toolkit's author; every taxon verified against the GBIF backbone. "
                           "Entries of kind 'category' are recording conventions, not taxa."},
        "count": len(entries),
        "entries": entries,
    }
    with gzip.open(out_path, "wt", encoding="utf-8") as f:
        json.dump(content, f, ensure_ascii=False, separators=(",", ":"))
    with open(report_path, "w", encoding="utf-8") as f:
        f.write("\n".join(sorted(report)))
    nd = sum(1 for x in report if x.startswith("DROPPED"))
    ns = sum(1 for x in report if x.startswith("SYNONYM"))
    print(f"{len(entries)} entries ({len(entries) - len(CATEGORIES)} taxa + {len(CATEGORIES)} categories); "
          f"{nd} names dropped, {ns} synonyms resolved")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
