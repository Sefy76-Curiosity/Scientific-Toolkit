"""
The toolkit's own folder for things it creates while importing (pictures cut out of a PDF, later: other extracts).

Where it lives (one per user, outside the program folder, so updates never touch it):
    <Documents>/Scientific Toolkit   (Linux: the XDG Documents folder, usually ~/Documents)
    Earlier versions used a hidden application-data folder (Linux ~/.local/share/scientific-toolkit); its pictures are
    copied to the new folder the first time it is used, and the old folder is left as it was.
Change it in Settings > Storage (saved as storage.data_folder in config/user_settings.json); that choice wins over
the environment variable SCIENTIFIC_TOOLKIT_DATA, which wins over the default above.

    <root>/imports/<file name>-<8 hex>/images/...     one folder per imported file; the 8 hex digits come from the
                                                      file's full path, size and date, so importing the same file
                                                      again reuses (and refreshes) the same folder, and two files with
                                                      the same name in different places do not clash.
"""
import hashlib
import json
import os
import re
import shutil
import sys

_SETTINGS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config", "user_settings.json")


def documents_dir():
    """The user's Documents folder (Linux: XDG_DOCUMENTS_DIR from ~/.config/user-dirs.dirs, else ~/Documents)."""
    home = os.path.expanduser("~")
    if sys.platform.startswith("linux"):
        try:
            with open(os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.join(home, ".config"), "user-dirs.dirs"),
                      "r", encoding="utf-8") as f:
                for line in f:
                    m = re.match(r'\s*XDG_DOCUMENTS_DIR="?(.*?)"?\s*$', line)
                    if m:
                        d = m.group(1).replace("$HOME", home)
                        if os.path.isdir(d) and os.path.abspath(d) != os.path.abspath(home):
                            return d
        except OSError:
            pass
    d = os.path.join(home, "Documents")
    return d if os.path.isdir(d) else home


def legacy_root():
    """Where earlier versions kept the toolkit's files (hidden application-data folder)."""
    home = os.path.expanduser("~")
    if sys.platform.startswith("win"):
        return os.path.join(os.environ.get("LOCALAPPDATA") or os.path.join(home, "AppData", "Local"), "ScientificToolkit")
    if sys.platform == "darwin":
        return os.path.join(home, "Library", "Application Support", "ScientificToolkit")
    return os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.join(home, ".local", "share"), "scientific-toolkit")


def default_root():
    """<Documents>/Scientific Toolkit, a folder the user can find, back up and share."""
    return os.path.join(documents_dir(), "Scientific Toolkit")


def _adopt_legacy(new_root):
    """First use of the Documents folder: copy (never move or delete) what earlier versions saved in the hidden
    application-data folder, so pictures of files imported before keep showing."""
    old = legacy_root()
    try:
        if (os.path.abspath(old) != os.path.abspath(new_root) and os.path.isdir(os.path.join(old, "imports"))
                and not os.path.isdir(os.path.join(new_root, "imports"))):
            copy_imports(old, new_root)
    except Exception as e:                                  # never stop the program for a copy
        print(f"Toolkit folder: could not copy the earlier files from {old}: {e}")


def chosen_root():
    """The folder the user picked in Settings > Storage, or ''."""
    try:
        with open(_SETTINGS, "r", encoding="utf-8") as f:
            v = (json.load(f).get("storage") or {}).get("data_folder") or ""
        return os.path.abspath(os.path.expanduser(v)) if str(v).strip() else ""
    except Exception:
        return ""


def start_dir(kind="project"):
    """Folder an open/save dialog should start in: where the user last opened or saved this kind of file, else the
    folder chosen in Settings > Storage, else '' (the system's choice)."""
    try:
        with open(_SETTINGS, "r", encoding="utf-8") as f:
            last = ((json.load(f).get("dialogs") or {}).get(kind) or "")
        if last and os.path.isdir(last):
            return last
    except Exception:
        pass
    chosen = chosen_root()
    return chosen if chosen and os.path.isdir(chosen) else ""


def remember_dir(kind, path):
    """Remember the folder of a file the user just opened or saved (only that key of the settings file is changed)."""
    try:
        folder = path if os.path.isdir(path) else os.path.dirname(path)
        if not folder or not os.path.isdir(folder):
            return
        try:
            with open(_SETTINGS, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            data = {}
        d = data.setdefault("dialogs", {})
        if d.get(kind) == folder:
            return
        d[kind] = folder
        os.makedirs(os.path.dirname(_SETTINGS), exist_ok=True)
        tmp = _SETTINGS + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        os.replace(tmp, _SETTINGS)
    except Exception:
        pass


def data_root():
    chosen = chosen_root()
    if chosen:
        return chosen
    env = os.environ.get("SCIENTIFIC_TOOLKIT_DATA")
    if env:
        return os.path.abspath(os.path.expanduser(env))
    root = default_root()
    if check_writable(root):                                 # Documents not writable: keep using the old place
        return legacy_root()
    _adopt_legacy(root)
    return root


def _safe(name):
    return re.sub(r"[^0-9A-Za-z_.-]+", "_", name).strip("_.") or "import"


def import_folder(path, create=True):
    """The folder that belongs to this imported file."""
    path = os.path.abspath(str(path))
    try:
        st = os.stat(path)
        sig = f"{path}|{st.st_size}|{int(st.st_mtime)}"
    except OSError:
        sig = path
    h = hashlib.sha1(sig.encode("utf-8", "replace")).hexdigest()[:8]
    stem = _safe(os.path.splitext(os.path.basename(path))[0])[:60]
    folder = os.path.join(data_root(), "imports", f"{stem}-{h}")
    if create:
        os.makedirs(folder, exist_ok=True)
    return folder


def images_folder(path):
    d = os.path.join(import_folder(path), "images")
    os.makedirs(d, exist_ok=True)
    return d


def find_old_relative_image(rel):
    """Pictures imported by an earlier version carry a relative path like 'name_images/50_plan.jpg' (the folder sat
    beside the PDF). If the file now lives in the toolkit folder, return it; else None."""
    rel = str(rel).replace("\\", "/")
    parts = [p for p in rel.split("/") if p]
    if len(parts) < 2 or not parts[-2].endswith("_images"):
        return None
    stem = _safe(parts[-2][:-len("_images")])[:60]
    base = os.path.join(data_root(), "imports")
    try:
        for d in sorted(os.listdir(base)):
            if d.startswith(stem + "-"):
                c = os.path.join(base, d, "images", parts[-1])
                if os.path.isfile(c):
                    return c
    except OSError:
        pass
    return None


def rebase_image(path):
    """A stored full path whose file is gone (the data folder was moved or changed): if its last three parts are
    imports/<folder>/images/<file>, look for the same file under the current data folder."""
    parts = [p for p in str(path).replace("\\", "/").split("/") if p]
    if len(parts) >= 4 and parts[-2] == "images" and parts[-4] == "imports":
        for base in (data_root(), legacy_root()):
            c = os.path.join(base, "imports", parts[-3], "images", parts[-1])
            if os.path.isfile(c):
                return c
    return None


def check_writable(folder):
    """-> '' when files can be created in folder (made if missing), else a short reason."""
    try:
        os.makedirs(folder, exist_ok=True)
        probe = os.path.join(folder, ".write_test")
        with open(probe, "w") as f:
            f.write("ok")
        os.remove(probe)
        return ""
    except OSError as e:
        return str(e)


def copy_imports(old_root, new_root):
    """Copy <old>/imports into <new>/imports (existing files are kept). -> number of import folders copied."""
    src = os.path.join(old_root, "imports")
    if not os.path.isdir(src) or os.path.abspath(old_root) == os.path.abspath(new_root):
        return 0
    n = 0
    for d in os.listdir(src):
        if os.path.isdir(os.path.join(src, d)):
            shutil.copytree(os.path.join(src, d), os.path.join(new_root, "imports", d), dirs_exist_ok=True)
            n += 1
    return n


def remove_imports(old_root):
    shutil.rmtree(os.path.join(old_root, "imports"), ignore_errors=True)


def open_folder(path):
    """Show a folder in the system file manager. -> '' or a short reason."""
    import subprocess
    try:
        os.makedirs(path, exist_ok=True)
        if sys.platform.startswith("win"):
            os.startfile(path)                                # noqa: S606
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
        return ""
    except Exception as e:
        return str(e)
