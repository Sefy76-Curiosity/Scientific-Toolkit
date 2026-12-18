# Taxon lists in the Zooarchaeology suite (drop-in v5.33)

Copy these over the toolkit folder (same paths):
- engines/zooarch_taxa.py, engines/zooarch_taxa_download.py
- plugins/software/zooarchaeology_analysis_suite.py   (new "Taxa" button in the suite toolbar)
- config/zooarch_taxa_curated.json.gz                 (built-in list: 485 entries, verified against GBIF)
- scripts/build_curated_taxa.py                       (rebuilds that list; needs internet)

Add to .gitignore (the downloaded full list is a user file, not source):
    config/taxa/

Full list (116,862 species, GBIF Backbone Taxonomy, CC BY 4.0), file: taxa_chordata.json.gz
1. Upload it to a permanent place. The app's default address (engines/zooarch_taxa_download.py, DOWNLOAD_URLS) is
   https://github.com/Sefy76-Curiosity/Scientific-Toolkit/releases/download/taxa-data-1/taxa_chordata.json.gz
   i.e. a GitHub release with the tag taxa-data-1 and this exact file name. A Zenodo deposit (DOI) is more permanent;
   then put its file address in DOWNLOAD_URLS or in config/taxa/sources.json  (["https://.../taxa_chordata.json.gz"]).
2. Until then, "Taxa > Load from file..." installs it from disk, or copy it to config/taxa/taxa_chordata.json.gz.
3. To rebuild it (about 20 minutes, 250 MB of traffic):
   python3 -I engines/zooarch_taxa_download.py taxa_chordata.json.gz some_cache_folder
