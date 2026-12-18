# OsteoID in the Zooarchaeology Suite

The Identity tab's **OsteoID Bone Calculator** compares your measurements with the OsteoID reference data.

## Please cite
- Garvin, H., Dunn, R., & Sholts, S. (2021). Postcranial osteometric data from human and 27 North American faunal species [Dataset]. Dryad. https://doi.org/10.5061/dryad.73n5tb2z0
- Garvin, H.M., Dunn, R., Sholts, S.B., Litten, M.S., Mohamed, M., Kuttickat, N., & Skantz, N. (2022). Forensic Tools for Species Identification of Skeletal Remains: Metrics, Statistics, and OsteoID. *Biology*, 11(1), 25. https://doi.org/10.3390/biology11010025
- OsteoID Bone Identification, https://boneidentification.com

The citations are shown under the calculator, and **Copy full citations** puts them on the clipboard. Each specimen in the
data also names its original source in a `Citation` field; cite those too when your result rests on them.

## The 🖼 Photo button
Choose a common name and a bone type, then press **🖼 Photo**. The suite reads the species/bone page on boneidentification.com and
shows its photograph in a window, with a credit, the citations, and a button that opens the page in your web browser.

How it behaves, on purpose:
- **Nothing is stored.** The picture is held in memory while the program runs. It is not saved to disk, not bundled with the toolkit, and not added to any cache or export.
- **Light on their server.** One request per second at most, only when you press the button, identified as Scientific Toolkit, only public pages that the site's robots.txt allows.
- **Non-commercial only.** OsteoID's FAQ allows educational use with credit and does not allow use that results in commercial gain. The toolkit is free and open source; do not use these photos in anything commercial.
- **Not every species has a page.** OsteoID has photo pages for 28 species and 12 bone types (278 pages in all), so some species/bone pairs (for example sheep/goat, or the cow fibula) show a message and offer the site's bone list instead. The bundled measurements cover more species than the site has photos for.
- **No internet, no photo.** The calculator itself works offline; only the photo needs the connection.

If the OsteoID team asks for any of this to change, the single place to change it is `engines/zooarch_osteoid_site.py`.
