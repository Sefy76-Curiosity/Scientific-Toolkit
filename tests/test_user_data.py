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
print("ALL OK" if not fails else "FAILED"); sys.exit(1 if fails else 0)
