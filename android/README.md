# Scientific Toolkit for Android

A sideloadable app that runs the Toolkit on the phone itself. No connection and no desktop are needed; exchanging data with a desktop is an extra.

It works without a connection for: typing in records, photos, attached files, GPS position, importing files (CSV, Excel, ODS, JSON, ...), the table (search, sort, edit, delete, undo), all classification schemes, and the 81 analysis tools of `engines/phone_tools.py`.

Not in it yet: hardware and Bluetooth (the section is hidden), PDF tables and locus-card PDFs, drawings made with matplotlib, and the desktop plugins that are not in `phone_tools.py`.

## How it works

Nothing of the desktop is copied into this folder or changed. At build time the files listed in `toolkit-files.txt` are packed into the APK as they are.

| Part | What it does |
|---|---|
| `app/src/main/java/.../MainActivity.java` | One screen with a WebView; camera, file picker, location permission, saving files, questions as Android dialogs |
| `app/src/main/python/phone/boot.py` | Unpacks the Toolkit files once per version and starts everything |
| `.../phone/standins.py` | Lets plugin files load without tkinter, ttkbootstrap and matplotlib. It does no calculations |
| `.../phone/backend.py` | The desktop's table, importer, classification engine and Server Mode API, without a window. Saves the table a second after each change |
| `.../phone/page.py`, `before.js`, `after.js`, `phone.css` | The page is `INDEX_HTML` of `plugins/add-ons/server_mode.py`, with one script before its own and one after |
| `.../phone/desktop.py` | The optional exchange with a desktop's Server Mode |

The page talks to the Python in the app over 127.0.0.1. Other apps can reach that address, so every request needs a secret that is new at each start and is only given to the app's own page.

## Build

```sh
./build.sh                       # signed app for phones (arm64)
./build.sh debug                 # separate test app
./build.sh debug -Pabi=x86_64    # test app for the emulator
```

Needed, by default in `~/Android` (`build.sh` shows the variables for other places):

- JDK 17 in `jdk17`
- Android SDK in `Sdk`: platform 35 and build-tools 35.0.0
- Python 3.10 in `python3.10`. It must be 3.10: SciPy exists for Android only for that version

The build needs about 1.5 GB of free memory and downloads its packages the first time.

## The signing key

`tools/make_key.sh` makes the key once, in `~/.android-keys/scientific-toolkit/`, outside the repository. **Back that folder up.** Android accepts an update only when it is signed with the same key; if the key is lost, everyone must remove the app, with its data, to install a newer one.

For each release raise `versionCode` (and `versionName`) in `app/build.gradle`.

## Tests

Desktop answers are the reference. A tool counts as working when the phone gives the desktop's answer.

| Test | What it shows |
|---|---|
| `tests/record_cases.py` + `compare_tools.py replay` | Every tool on data that suits it, taken from the desktop's own tests |
| `tests/compare_tools.py run` | Import, every tool and every classification scheme on the files in `samples/` |
| `tests/page_check.py` | The page used like a person does, in Chrome or in the app on a phone |
| `tests/android_check.py` | What only Android can show: permissions, camera, saving a file, force-stop, Back |
| `tests/test_standins.py` | The stand-ins never answer a question by themselves |
| `tests/test_link_and_storage.py` | The table survives a kill; the desktop link never doubles or overwrites |

To check a real phone: install the debug app, connect it by USB with debugging on, open the app, then

```sh
python3 tests/serve_desktop.py /tmp/desk &                              # the reference, with the desktop's Python
~/Android/venv313/bin/python tests/record_cases.py /tmp/cases.json      # needs httpx
python3 tests/compare_tools.py replay /tmp/desk/server.json /tmp/desk.json /tmp/cases.json
python3 tests/page_check.py connect /tmp/phone-server.json
python3 tests/compare_tools.py replay /tmp/phone-server.json /tmp/phone.json /tmp/cases.json
python3 tests/compare_tools.py diff /tmp/desk.json /tmp/phone.json /tmp/report.md
```

This replaces the table in the debug app. The results so far are in `RESULTS.md`.

## Good to know

- Android 7.0 or newer, 64-bit phone.
- The NumPy and SciPy builds for Android are made for 4 KB memory pages. A phone that runs in 16 KB page mode may not be able to start the app.
- Removing the app removes its data. "Save as a project file" makes a copy that the desktop opens with File > Open Project (photos are not inside it).
- Package versions differ from a current desktop (SciPy 1.8.1, NumPy 1.23.3, pandas 2.1.3); `app/requirements.txt` lists them all.
