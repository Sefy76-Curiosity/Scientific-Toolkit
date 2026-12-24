# Hardware on a phone or tablet (Server Mode)

The phone page of Server Mode (see [SERVER_MODE_GUIDE.md](SERVER_MODE_GUIDE.md)) has a **Hardware** fold-out in the left menu, laid out like the desktop hardware suites: it lists scientific fields, and each field lists the devices a phone can use.

![Hardware menu on a phone](../docs/images/phone_03_hardware_menu.png)

## Honest status: nothing here has been tested on real hardware yet

The author had no device to hand when this was built. Every device below is listed **only** because its maker (or the browser vendor) documents how it can reach a phone, and each card shows those sources. The code was run against *simulated* devices in a headless browser (see `tests/test_server_mode_browser.py`), which proves the page's own logic (parsing, forms, buttons), not that a real device connects.

**If you own one of these devices, please try it and tell us what happened**: [Hardware test report](https://github.com/Sefy76-Curiosity/Scientific-Toolkit/issues/new?title=Hardware%20test) (GitHub) or the GitLab issue tracker. The step-by-step test sheet is in [FIELD_TESTER_GUIDE.md](FIELD_TESTER_GUIDE.md).

## What a phone browser can and cannot do

| Route | How it works | Needs |
|---|---|---|
| Bluetooth keyboard | The device pairs in Android's Bluetooth settings as a keyboard and *types* its reading into a box on the page | nothing special; works on any address |
| Web Bluetooth | The page talks to a Bluetooth Low Energy device itself | Chrome or Edge on Android, **https address** |
| Web Serial | The page reads a serial stream (USB cable or Bluetooth serial) | Chrome or Edge, **https address**; Android support for Bluetooth serial is what testers must confirm |
| Web NFC | Read or write NFC tags | Chrome on Android, **https address** |
| Camera barcode detection | Reads barcode / QR labels | Chrome on Android with Google Play services, **https address** |

iPhones and iPads: their browsers do not offer Web Bluetooth, Web Serial or Web NFC, so only the Bluetooth-keyboard devices can work there. Wi-Fi/UDP instruments (for example weather stations that broadcast on a network) cannot be reached from a phone browser; use the desktop hardware suites for those.

## Devices by scientific field

### Zooarchaeology

- **Emlid Reach GNSS receivers (RS2, RS3, RS4)** (Emlid): Bluetooth serial: the receiver sends its position as NMEA text.
- **iGaging Bluetooth calipers (100-700-B04, B06, B08, B12)** (iGaging): Bluetooth keyboard: it types the reading where the cursor is.

### Archaeology & Archaeometry

- **Emlid Reach GNSS receivers (RS2, RS3, RS4)** (Emlid): Bluetooth serial: the receiver sends its position as NMEA text.
- **Leica DISTO laser distance meters (keyboard mode: X3, X4, X6, D5, D810, S910)** (Leica Geosystems): Bluetooth keyboard: it types the distance where the cursor is.
- **iGaging Bluetooth calipers (100-700-B04, B06, B08, B12)** (iGaging): Bluetooth keyboard: it types the reading where the cursor is.

### Geophysics

- **Emlid Reach GNSS receivers (RS2, RS3, RS4)** (Emlid): Bluetooth serial: the receiver sends its position as NMEA text.
- **Leica DISTO laser distance meters (keyboard mode: X3, X4, X6, D5, D810, S910)** (Leica Geosystems): Bluetooth keyboard: it types the distance where the cursor is.

### Physical Properties

- **iGaging Bluetooth calipers (100-700-B04, B06, B08, B12)** (iGaging): Bluetooth keyboard: it types the reading where the cursor is.

### Solution Chemistry

- **Vernier Go Direct sensors (pH, flat pH, conductivity, optical dissolved oxygen, turbidity, temperature)** (Vernier Science Education): Bluetooth Low Energy, through Vernier's own open-source library.

### Meteorology & Environmental Science

- **Vernier Go Direct sensors (pH, flat pH, conductivity, optical dissolved oxygen, turbidity, temperature)** (Vernier Science Education): Bluetooth Low Energy, through Vernier's own open-source library.

### Any field

- **NFC tags on samples, bags and boxes** (any NFC tag that holds NDEF data): Touch the phone to the tag.
- **Phone camera: barcode and QR labels** (the phone's camera): Point the camera at a label.

## Device details and sources

### Emlid Reach GNSS receivers (RS2, RS3, RS4)

*Fields:* Archaeology & Archaeometry, Zooarchaeology, Geophysics  
*Connection:* Bluetooth serial: the receiver sends its position as NMEA text

Reads the receiver's own position stream and puts latitude, longitude and elevation in the form. Emlid documents NMEA output over Bluetooth to Android apps; this page reads the same stream through the browser's Web Serial support.

> Chrome documents Web Serial over Bluetooth for desktop (Chrome 117). Whether Chrome on your phone lists the receiver is the part we most need testers to confirm.

**Setup**

1. Pair the receiver in Android's Bluetooth settings first.
2. In the Emlid Flow app: Settings, Position streaming, Bluetooth, format NMEA (the GGA message is the one used here).
3. Press Connect below and choose the receiver from the list.

**Sources**

- [Emlid: Reach RS3, position over Bluetooth on Android](https://docs.emlid.com/reachrs3/integration/mock-location/)
- [Emlid: Reach RS2](https://docs.emlid.com/reachrs2/integration/mock-location/)
- [Emlid: Reach RS4](https://docs.emlid.com/reachrs4/integration/mock-location/)
- [Emlid: NMEA messages of the RS3](https://docs.emlid.com/reachrs3/specifications/nmea-format/)
- [Chrome: serial over Bluetooth](https://developer.chrome.com/blog/serial-over-bluetooth)
- [Browser support for Web Serial](https://caniuse.com/web-serial)

### Leica DISTO laser distance meters (keyboard mode: X3, X4, X6, D5, D810, S910)

*Fields:* Archaeology & Archaeometry, Geophysics  
*Connection:* Bluetooth keyboard: it types the distance where the cursor is

In keyboard mode the DISTO sends each measurement as typed text, so no driver is needed. Tap the box below, take a distance, and send it to a form field.

**Setup**

1. Switch the DISTO's Bluetooth keyboard mode on (see Leica's guide) and pair it in Android's Bluetooth settings.
2. Tap the box below, then measure.
3. Press Use to send the number to the field you choose.

**Sources**

- [Leica: keyboard mode of the DISTO X3, D5 and X6](https://data.leica-geosystems.com/jp/measurement-tools/disto/disto-documentation)
- [Leica: keyboard mode on Android (videos for D810/S910 and X3/X4)](https://leica-geosystems.com/sv-se/products/disto-and-leica-lino/learning-centre-for-disto-and-leica-lino)
- [Leica: Bluetooth Smart on Android (keypad mode explained)](https://shop.leica-geosystems.com/sites/default/files/2019-02/leica_disto_bluetooth_and_apps_getting_started_on_android_en.pdf)

### iGaging Bluetooth calipers (100-700-B04, B06, B08, B12)

*Fields:* Zooarchaeology, Archaeology & Archaeometry, Physical Properties  
*Connection:* Bluetooth keyboard: it types the reading where the cursor is

These calipers pair as a “Bluetooth Keyboard” and type the displayed value when you press the Data button. For bone measurements, send each reading to the column you are filling (GL, Bp, SD, Bd, ...).

> iGaging's manual speaks of “your device” without naming Android; keyboard pairing is standard Bluetooth, so we expect it to work, and testers will tell us.

**Setup**

1. Turn Bluetooth discovery on in the phone. Hold the caliper's Data button about 5 seconds until the phone finds “Bluetooth Keyboard”, then pair.
2. Tap the box below, then press Data on the caliper.
3. Press Use to send the number to the field you choose.

**Sources**

- [iGaging manual for the 100-700-B04/B06/B08/B12 (copy on manuals.plus)](https://manuals.plus/igaging/100-700-b04-digital-caliper-with-wireless-output-manual)

### Vernier Go Direct sensors (pH, flat pH, conductivity, optical dissolved oxygen, turbidity, temperature)

*Fields:* Solution Chemistry, Meteorology & Environmental Science  
*Connection:* Bluetooth Low Energy, through Vernier's own open-source library

Connects to a Go Direct sensor with Vernier's official godirect-js library (bundled, so it works without internet once the page is saved) and lets you send any live reading to a form field. Vernier's spectrometers are not supported by that library. Vernier states these products are designed for educational use.

**Setup**

1. Switch the sensor on (its LED blinks).
2. Press Connect below and choose it in the list.
3. Press Use next to a reading to send it to a form field.

**Sources**

- [Vernier: godirect-js library (BSD-3)](https://github.com/VernierST/godirect-js)
- [Vernier: JavaScript examples work on Android with Chrome](https://www.vernier.com/til/?p=10580)
- [Vernier: Go Direct pH Sensor](https://www.vernier.com/gdx-ph)
- [Vernier: Go Direct Conductivity Probe](https://vernier.com/products/sensors/conductivity-probes/gdx-con)
- [Vernier: Go Direct Optical Dissolved Oxygen Probe](https://www.vernier.com/gdx-odo/)
- [Vernier: water-quality sensors incl. turbidity](https://www.vernier.com/water-quality/)
- [Vernier: Go Direct Temperature Probe in the biology set](https://www.vernier.com/blog/complete-biology-solution-using-go-direct-sensors/)

### NFC tags on samples, bags and boxes

*Fields:* Any field  
*Connection:* Touch the phone to the tag

Read a Sample_ID (or any text) from a tag straight into a form field, or write the current Sample_ID onto a blank tag to label a bag or box.

**Setup**

1. Press Read, then hold the back of the phone against the tag.
2. To label a bag: type the text, press Write, then touch a blank tag.

**Sources**

- [Chrome: Web NFC (launched in Chrome 89 for Android)](https://developer.chrome.com/docs/capabilities/nfc)

### Phone camera: barcode and QR labels

*Fields:* Any field  
*Connection:* Point the camera at a label

Reads a barcode or QR label on a sample bag or box into a form field using the browser's built-in detector. On Android this needs Google Play services.

**Setup**

1. Press Scan, allow the camera, and hold the label in view.

**Sources**

- [Chrome: Shape Detection API, barcode detection (Chrome 83, Android needs Google Play services)](https://developer.chrome.com/docs/capabilities/shape-detection)

![Emlid card on a phone](../docs/images/phone_04_hardware_emlid.png)

## Devices deliberately not included

A device is left out when no maker or browser-vendor documentation shows that it can reach a phone browser. In particular:

- **Garant HCT caliper** - its manual lists the no-app (HID) mode for Windows, macOS and Linux only; Android and iOS appear only under its own app.
- **Garmin GLO 2, Bad Elf, Mitutoyo U-WAVE, Ruuvi** - some of these appear in the desktop suites, but no maker documentation was found that describes a phone-browser connection.
- **Vernier spectrometers** - Vernier states its JavaScript library does not support them.
- **Bench instruments** (RS-232, USB-TMC, GPIB) - these stay in the desktop hardware suites.

Know a device that belongs here? Open an issue with a link to the maker's documentation that shows it can talk to a phone browser; without that link it cannot be added.

## Where the code lives

- The registry (`HW`), the drivers and the cards are in `plugins/add-ons/server_mode.py` (search for `Hardware`).
- Vernier's official [godirect-js](https://github.com/VernierST/godirect-js) library (BSD-3-Clause) is bundled in `engines/vendor_godirect.py`; its licence text is reproduced in [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md).
- Vernier states that its products are designed for educational use.
