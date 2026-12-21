import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
tmp = tempfile.mkdtemp(); os.environ["SCIENTIFIC_TOOLKIT_DATA"] = os.path.join(tmp, "data")
from engines import user_data as ud
fails = []
def ok(c, m):
    print(("ok   " if c else "FAIL ") + m); (not c) and fails.append(m)
a = os.path.join(tmp, "x", "cards.pdf"); b = os.path.join(tmp, "y", "cards.pdf")
for f in (a, b):
    os.makedirs(os.path.dirname(f)); open(f, "wb").write(b"%PDF" + f.encode())
fa, fb = ud.import_folder(a), ud.import_folder(b)
ok(fa != fb and fa.startswith(ud.data_root()) and os.path.isdir(fa), "one folder per imported file, same name elsewhere does not clash")
ok(ud.import_folder(a) == fa, "same file again -> same folder")
img = os.path.join(ud.images_folder(a), "50_plan.jpg"); open(img, "wb").write(b"x")
ok(ud.find_old_relative_image("cards_images/50_plan.jpg") == img, "old relative path is found in the toolkit folder")
ok(ud.find_old_relative_image("cards_images/99_plan.jpg") is None and ud.find_old_relative_image("plain.jpg") is None, "no false hits")
from ui.row_detail_dialog import resolve_image
ok(str(resolve_image("cards_images/50_plan.jpg")) == img, "row-detail resolver uses it")
from engines import file_readers
file_readers.set_progress(None, images=True)
ok(True, "reader import ok")

# --- chosen folder from settings wins; copy + rebase
import json
cfg = os.path.join(tmp, "user_settings.json"); ud._SETTINGS = cfg
new = os.path.join(tmp, "mine"); json.dump({"storage": {"data_folder": new}}, open(cfg, "w"))
ok(ud.data_root() == new, "setting wins over environment variable")
ok(ud.check_writable(new) == "" and ud.check_writable("/proc/nope/x") != "", "writable check")
old_root = os.path.join(tmp, "data")
ok(ud.copy_imports(old_root, new) == 2 and os.path.isfile(os.path.join(new, "imports", os.path.basename(fa), "images", "50_plan.jpg")), "existing imports copied")
ud.remove_imports(old_root)
ok(not os.path.isdir(os.path.join(old_root, "imports")), "old copy removed")
stale = img                                   # absolute path from before the move
ok(not os.path.isfile(stale) and ud.rebase_image(stale) == os.path.join(new, "imports", os.path.basename(fa), "images", "50_plan.jpg"), "stale absolute path is re-rooted")
ok(str(resolve_image(stale)).startswith(new), "row-detail finds the moved picture")
json.dump({}, open(cfg, "w")); ok(ud.data_root() == os.path.join(tmp, "data"), "empty setting -> environment / default")

# --- the Settings tab itself
import tkinter as tk, ttkbootstrap as tb
from unittest import mock
os.chdir(tmp)
from features import settings_manager as sm
root = tb.Window(); root.withdraw()
mgr = sm.SettingsManager(type("A", (), {"root": root})())
dlg = sm.SettingsDialog(root, mgr)
ok(hasattr(dlg, "storage_var"), "Storage tab built")
target = os.path.join(tmp, "picked"); dlg.storage_var.set(target)
with mock.patch.object(sm.messagebox, "askyesnocancel", return_value=False), mock.patch.object(sm.messagebox, "showerror"):
    ok(dlg._save_storage() is True and mgr.get("storage", "data_folder") == target, "choice saved")
ok(json.load(open(os.path.join(tmp, "config", "user_settings.json")))["storage"]["data_folder"] == target, "written to user_settings.json")
dlg.storage_var.set("/proc/nope/x")
with mock.patch.object(sm.messagebox, "showerror") as err:
    ok(dlg._save_storage() is False and err.called, "unwritable folder refused")
dlg.window.destroy(); root.destroy()

# ---- default folder is <Documents>/Scientific Toolkit; the old hidden folder's pictures are copied, never moved
if sys.platform.startswith("linux"):
    _home = tempfile.mkdtemp()
    _keys = ("HOME", "XDG_DATA_HOME", "XDG_CONFIG_HOME", "SCIENTIFIC_TOOLKIT_DATA")
    _saved = {k: os.environ.get(k) for k in _keys}
    _saved_settings = ud._SETTINGS
    try:
        os.environ["HOME"] = _home
        for k in _keys[1:]:
            os.environ.pop(k, None)
        ud._SETTINGS = os.path.join(_home, "no_settings.json")                 # no folder chosen
        os.makedirs(os.path.join(_home, "Documents"))
        ok(ud.default_root() == os.path.join(_home, "Documents", "Scientific Toolkit"), "default is Documents/Scientific Toolkit")
        old_img = os.path.join(ud.legacy_root(), "imports", "x-12345678", "images", "p.jpg")
        os.makedirs(os.path.dirname(old_img)); open(old_img, "wb").write(b"jpg")
        root_now = ud.data_root()
        new_img = os.path.join(root_now, "imports", "x-12345678", "images", "p.jpg")
        ok(root_now == ud.default_root() and os.path.isfile(new_img), "pictures of earlier versions copied to the new folder")
        ok(os.path.isfile(old_img), "the old folder is left as it was")
        ok(ud.open_folder("/proc/nope/x") != "", "open_folder reports a folder it cannot create")
    finally:
        ud._SETTINGS = _saved_settings
        for k, v in _saved.items():
            if v is None: os.environ.pop(k, None)
            else: os.environ[k] = v
# ---- open/save dialogs start where the user last was, else in the chosen toolkit folder
import tempfile, json as _json
_t = tempfile.mkdtemp(); _proj = os.path.join(_t, "my projects"); os.makedirs(_proj)
_keep = ud._SETTINGS
ud._SETTINGS = os.path.join(_t, "s.json")
try:
    ok(ud.start_dir("project") == "", "no setting, nothing remembered: the system decides")
    _json.dump({"storage": {"data_folder": _proj}}, open(ud._SETTINGS, "w"))
    ok(ud.start_dir("project") == _proj, "chosen toolkit folder is the start folder")
    _other = os.path.join(_t, "elsewhere"); os.makedirs(_other)
    ud.remember_dir("project", os.path.join(_other, "a.stproj"))
    ok(ud.start_dir("project") == _other, "the folder of the last project opened or saved wins")
    ok(_json.load(open(ud._SETTINGS))["storage"]["data_folder"] == _proj, "remembering does not touch the other settings")
finally:
    ud._SETTINGS = _keep
print("ALL OK" if not fails else "FAILED"); sys.exit(1 if fails else 0)
