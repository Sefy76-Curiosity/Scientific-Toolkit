# Taxon lists in the Zooarchaeology suite

The suite's **Taxa** button offers two lists:

- **Built-in curated list**: 485 entries, verified against GBIF (`config/zooarch_taxa_curated.json.gz`; rebuild with `scripts/build_curated_taxa.py`, which needs internet).
- **Full list**: 116,862 species, GBIF Backbone Taxonomy (doi:10.15468/39omei, CC BY 4.0), file `taxa_chordata.json.gz`. It is a user file, not source code: `config/taxa/` is git-ignored.

## Getting the full list

The app's default download address (`engines/zooarch_taxa_download.py`, `DOWNLOAD_URLS`) is the GitHub release asset
`https://github.com/Sefy76-Curiosity/Scientific-Toolkit/releases/download/taxa-data-1/taxa_chordata.json.gz`
(release tag `taxa-data-1`, exactly that file name). A Zenodo deposit with a DOI is more permanent: put its file address in `DOWNLOAD_URLS` or in `config/taxa/sources.json` as `["https://.../taxa_chordata.json.gz"]`.

Until the file is published there, **Taxa > Load from file...** installs it from disk, or copy it to `config/taxa/taxa_chordata.json.gz`.

To rebuild it (about 20 minutes, 250 MB of traffic):

```
python3 -I engines/zooarch_taxa_download.py taxa_chordata.json.gz some_cache_folder
```
