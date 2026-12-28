# Windows starter

`ScientificToolkit.exe` holds the core interface only (no plugins). On the first start it downloads a private
Python (pinned version and checksum), installs the core libraries, unpacks the interface into
`%LOCALAPPDATA%\ScientificToolkit` and starts it. Plugins are added from the store as usual.

## Build

    python3 windows/build.py          # needs Go 1.22+; works on Linux too
    -> windows/dist/ScientificToolkit.exe   (not committed)

The build copies a named list of files from `config/` and stops if anything looks like an API key.

## For the person using it

1. Double-click `ScientificToolkit.exe`. If Windows shows "Windows protected your PC", choose
   **More info**, then **Run anyway** (the program is not code-signed).
2. The first start needs the internet and takes a few minutes. Leave the black window open.
3. After that it starts directly. Save your projects wherever you like (Documents, for example).

## If something goes wrong

Send `%LOCALAPPDATA%\ScientificToolkit\setup.log` and `toolkit.log`.
To start over, delete that `ScientificToolkit` folder. This also deletes the automatic backups and settings
inside it, so copy them out first if they matter.

## Tested / not tested

The author has run an earlier build on real Windows. The 3.0 build has not been run there yet.

Under Wine 9 (not real Windows): download, checksum, unpacking, library install, unpacking the interface and
the app's own dependency check all worked. The window could not be shown, because this Wine lacks a maths
function NumPy needs. Downloading plugins from the store was not tested under Wine.
