# Taxon lists and photos in the Zooarchaeology suite

Everything is in the suite's **Taxa** toolbar button (and the camera button beside the taxon boxes in the Individual tab).

## Lists
- Built in: `config/zooarch_taxa_curated.json.gz` - 485 entries (466 taxa, 19 recording categories), every taxon checked
  against the GBIF Backbone Taxonomy (doi 10.15468/39omei, CC BY 4.0). Rebuild with `scripts/build_curated_taxa.py`.
- Full list (116,862 species of fish, amphibians, reptiles, birds, mammals; living and fossil; hybrid formulas, tunicates
  and lancelets not included): a download into `config/taxa/taxa_chordata.json.gz`, or "Load from file...". Build it with
  `python3 -I engines/zooarch_taxa_download.py taxa_chordata.json.gz some_cache_folder` (about 20 minutes), upload it as a
  GitHub release asset (tag `taxa-data-1`, same file name) or to Zenodo, and set the address in
  `DOWNLOAD_URLS` (engines/zooarch_taxa_download.py) or in `config/taxa/sources.json`.

## Photos
- Source: iNaturalist public API. Only photos with an open licence (CC0, CC BY, CC BY-SA, CC BY-NC, CC BY-NC-SA); never
  all-rights-reserved or no-derivatives. The photographer and licence are stored with each photo and shown under it.
- Cache: `config/taxa/photos/` (one .jpg and one .json per taxon; "no photo found" is remembered for 30 days). After the
  first look a photo shows without internet. "Get photos for the taxa in my data" fetches them all at once.
- Manners: at most 1 request per second (iNaturalist asks for about 1 per second and about 10,000 a day), a User-Agent that
  names the application. Needs Pillow (already in requirements.txt).
- Genus/family entries show one example species; extinct taxa mostly have no photo.

## Git
`config/taxa/` (full list and photos) is a user cache and is listed in .gitignore - it is not committed.
