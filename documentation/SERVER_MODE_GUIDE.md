# Server Mode: use the Toolkit from a browser, and collect field data on a phone

Server Mode (add-on plugin `server_mode`, version 2.1.0) starts a small web server inside the Toolkit. Any browser can then open the Data Table; on a phone or tablet the same page becomes a **field data collector** that keeps working with no signal and sends everything to the Toolkit when it is reachable again.

![Phone: add data](../docs/images/phone_01_add_data.png)

> **Status.** The page, the offline queue, editing, classification and the Hardware section were tested in a headless Chrome and with simulated phones. What has **not** been tested is listed in [What is not tested](#what-is-not-tested). Please report problems.

## 1. Start it on the computer

1. **Tools > Plugin Manager > Add-Ons > Server Mode (Web Access) > Enable**. If packages are missing, **Tools > Check dependencies** offers to install them (`fastapi`, `uvicorn`, `pyngrok`, `segno`).
2. Open the **Console** tab and choose **Server**.
3. Set a **password**. A password is always required, also on the same computer: choose your own or use the generated one. It is typed on the phone, never stored in the page.
4. Press **Start server**. The address appears with **Open**, **Copy** and **QR code for a phone** buttons.

### Ways to reach it from a phone

| Situation | Use | Notes |
|---|---|---|
| Phone and computer on the same Wi-Fi | tick *Allow other computers on my network (LAN)* | The connection is **not encrypted** (plain http): use only on networks you trust. Offline start-up, GPS and the Hardware section need https and will say so. |
| Phone anywhere (recommended) | **Start free tunnel** (Cloudflare quick tunnel) | No account. Gives an https address that changes each time. |
| Phone anywhere, fixed address | **ngrok tunnel** | Needs a free ngrok account and an authtoken; the phone sees ngrok's warning page once. The token you paste is used for this session only and is not saved. A fixed address ("domain") is optional. |

**Why https matters.** Browsers allow GPS, the service worker (offline start-up, installable app), Web Bluetooth/Serial/NFC and the camera only on secure addresses. The https tunnel addresses qualify; a plain LAN address does not.

Security notes: sign-in failures are rate-limited (5 wrong passwords per minute and address); a sign-in lasts one hour; the password is not in the page code. A tunnel makes the Toolkit reachable from the internet for as long as it runs: stop it when you are done.

## 2. Use it on the phone

Open the address (scan the QR code), and **Sign in**. On a phone one panel shows at a time; switch with the bar at the bottom: **Add data**, **Table**, **Classify**. On a wide screen all three show side by side.

![Wide browser view](../docs/images/browser_wide_view.png)

### Add data

![Add data sections](../docs/images/phone_02_import.png)

- **Manual Entry** - fill the fields and press **Save record**. **Use my location** fills Latitude and Longitude from the phone's GPS (https only). **Take photo** / **Choose photos** attach pictures; **Attach files** attaches other files (not over 50 MB). **Add field** creates a column; **Use the table's columns** copies the desktop table's column names. *Keep the values for the next record* keeps the form filled and counts the Sample_ID up.
- **Data Import** - send a whole file (CSV, Excel and the other formats the desktop importer reads) from the phone; the Toolkit imports it with its own importer. Files over 50 MB are refused.
- **Hardware** - see [HARDWARE_PHONE_GUIDE.md](HARDWARE_PHONE_GUIDE.md).
- **Waiting to send** - everything saved while offline waits here. Press **Send to the Toolkit** when you are online. **Save a backup file** / **Restore a backup...** protect against the browser clearing its storage or changing phone.

![Record filled in](../docs/images/phone_07_record_filled.png) ![Waiting to send](../docs/images/phone_08_waiting_to_send.png)

### Making room for the table (computer, tablet, or a phone in the desktop view)

The two side panels are kept narrow on touch screens so the table gets most of the width. Each side panel also has a small **‹ / ›** button in its title bar: it folds the panel into a thin rail at the edge of the screen, and the table takes the space. Tap the rail's button to bring the panel back. The choice is remembered on that device. The phone's one-panel view has no side panels, so the buttons do not appear there.

### Table and Classify

![Classify](../docs/images/phone_12_classify.png) ![Table](../docs/images/phone_10_table.png) ![Row details](../docs/images/phone_11_row_details.png)

- Search, page through, tick rows, tap a row for its details and photos; **Edit** changes cells.
- **Edits are checked against the Toolkit.** If the same cell changed on the computer in the meantime, a **Resolve** button lets you pick yours or theirs for each clashing cell. Cells that did not clash are kept.
- **Classify** runs a scheme (default: **Run All Schemes**) on all rows or the selected ones, using the Toolkit's own classification engine; rows are tinted with the Toolkit's colours.
- *Run All Schemes* runs every scheme, including ones built for other kinds of material, so check which schemes apply to your samples (the row details list each scheme's result). The pictures here use the Toolkit's geochemistry sample data, where a bone scheme naturally does not fit.
- **Download the table as CSV** works offline from the copy kept on the phone.

### Analysis tools

![Harris matrix on a computer](../docs/images/browser_tools_matrix.png)
![Both side panels folded](../docs/images/browser_tools_matrix_folded.png)
![Analysis menu on a phone](../docs/images/phone_13_tools_menu.png) ![Harris matrix on a phone](../docs/images/phone_14_tools_matrix.png) ![Recording checks on a phone](../docs/images/phone_15_tools_checks.png)

The **Analysis** fold-out (in *Add data*, next to Hardware) lists, **by scientific field**, the plugins whose calculations can run on the Toolkit computer **without opening a window**. Choose a plugin and it opens **in the middle panel, in place of the table**, with that plugin's tools as buttons along the top. There is no Run button: a tool runs as soon as it opens and again whenever you change one of its selections. The **Table / Analysis** switch in the middle panel's title bar goes back and forth; the last result stays where you left it. Fold the two side panels (see above) and the result gets the whole width. The tools need a connection to the Toolkit and work on the table it currently holds; the section and the switch are hidden when you are offline or when the Toolkit has no such tools.

Available now, from two plugins. **Excavation Analysis Suite** (field: Archaeology; these need a table made from locus cards or context sheets; otherwise the buttons are greyed out and say what is missing):

- **Site report**, **Loci register**, **Recording checks**, **Finds table** (baskets or sherds, grouped by phase, area, unit and so on), **Context sheet** (one locus).
- **Harris matrix.** The matrix uses the full width of the panel. Rectangle = deposit, oval = cut, dashed line = cuts, colour = phase. **Tap a locus** to light up everything above and below it (the rest fades) and to see its context sheet in the space below the matrix. **+ / − / Fit** zoom it, **Show all** clears the highlight, and **Save picture** saves it as an SVG file.

**Zooarchaeology Suite** (field: Zooarchaeology), from the same statistics code as the desktop window:

- **Cross-tabulation and test**: pick any two columns of the table (for example Taxon and Element); you get the counts, the test the program chose (chi-square, Fisher or permutation) with the reason, and the sample size. A blank cell means "not recorded" and is left out, never counted as "no".
- **Locus summary**: one row per area and locus with NISP, main taxa and mark frequencies from the specimens examined for each mark (needs a `locus` column).

**Solution Chemistry Suite** (field: Solution Chemistry & Water Quality). The calculations are the plugin's own functions, one row per water sample; columns must be in **mg/L** (a column in meq/L or mmol/L is never read as mg/L) and Ca, Mg, Na, Cl, SO4 and HCO3 (or CO3) must be present; K, pH, EC, TDS and temperature are used when present.

- **Charge balance and water type**: cations and anions in meq/L, the charge error with a within-5-% flag, the Piper water type and ionic strength.
- **Water quality indices**: hardness, SAR, Na %, Kelley ratio, permeability index, RSC and, with pH and EC or TDS, the USSL class, LSI and RSI.
- **Mineral saturation**: saturation indices of calcite, aragonite, dolomite, gypsum, anhydrite and halite (needs pH; ion pairs are not modelled).

**Advanced Normative Calculations** (field: Petrology & Mineralogy): **CIPW norm** per sample from oxide columns in wt % (SiO2, Al2O3, CaO, MgO, Na2O, K2O and FeO or Fe2O3), with a mass-balance column that should read 100. Only the standard CIPW norm is offered; it is checked against a published worked example (Pruseth 2009). The other methods in that plugin are not verified yet (see the changelog).

Limits: the phasing checks are not included, because they need your phase order and dates, which are set in the Toolkit window. You cannot edit relations from the phone. Tables are cut at 2000 rows in the answer. Only these four plugins are connected so far; most other plugins keep their calculations inside their windows and would each need to be separated first. The zooarchaeology correspondence analysis is not on the phone yet. A small made-up example, `samples/excavation_test.csv`, is included for trying it: it is **example data, not a real site**.

### Working with no connection

1. Open the address **once while online**. The page installs itself (service worker) and keeps a copy of the table.
2. From then on it opens with no connection, from the phone's home screen if you use **Install this app** (or the browser's *Add to Home screen*).
3. Records, edits, photos and attached files are saved on the phone and listed under **Waiting to send**.
4. Back online, press **Send to the Toolkit**. Records are sent once only (no duplicates).

The status badge at the top says **Online** only when the Toolkit itself is reachable; if the computer is off or the server stopped, it says **Offline** even though the phone has internet.

**After a Toolkit update**, the page is designed to update itself the next time it is opened online, so the home-screen icon should not need reinstalling. This has not yet been verified on a real installed app: if you still see the old page, close the app completely and open it again online, and tell us.

## 3. What is not tested

State of testing, plainly:

- Tested: the page and server logic in headless Chrome with a simulated phone screen, the offline queue, sync without duplicates, editing and conflicts, classification, CSV, backup/restore, installability checks, the Hardware section with *simulated* devices, and the Analysis tools (the six Excavation tools, checked against the engine's own results on a made-up table).
- **Not tested**: any real phone; real Android/iOS browsers; a real Cloudflare quick tunnel and a real ngrok fixed address from the author's computer; Tk 8.6 on every platform; behaviour of the service worker update on a real installed app; every Hardware device on real hardware; the Analysis tools on a real excavation table from a real site and on a real phone.

## 4. Not built (yet)

Analysis tools for plugins other than the Excavation, Zooarchaeology and Solution Chemistry suites; running a tool on selected rows only; Deleting rows from the phone; adding columns to the desktop table from the phone; classification while offline (the last run is kept and shown, marked as old); a local offline password; files over 50 MB.

## 5. Troubleshooting

| Symptom | What to check |
|---|---|
| Phone cannot connect | Same Wi-Fi? *Allow other computers on my network* ticked? Firewall? For anywhere-access use the tunnel. |
| "Offline start-up needs https" | You are on a plain LAN address. Use a tunnel address. |
| Location button says it needs https | Same reason. |
| Import fails with a message about `<!DOCTYPE` | The address answered with a web page instead of the Toolkit (for example a tunnel warning page). Update to the latest version and report the HTTP status shown. |
| Hardware card says the browser has no Web ... | Use Chrome or Edge on Android; iPhone/iPad browsers do not offer it. |
