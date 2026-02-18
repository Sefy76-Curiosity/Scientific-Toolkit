# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_all, collect_submodules, collect_data_files
import os
import sys
import pkgutil
import shutil
import tempfile

basedir = os.path.abspath('.')

print("=" * 60)
print("Building Scientific Toolkit Executable")
print("=" * 60)

# ===== COLLECT ALL STATIC DATA =====
datas = [
    ('config', 'config'),
    ('templates', 'templates'),
    ('features', 'features'),
    ('ui', 'ui'),
]

# ===== BRUTE FORCE ENGINE INCLUSION =====
print("\n📁 Forcing engine inclusion...")

# Method 1: Direct file copying (guaranteed to work)
engines_path = os.path.join(basedir, 'engines')
if os.path.exists(engines_path):
    # Add each engine file directly as a data file
    for root, dirs, files in os.walk(engines_path):
        for file in files:
            if file.endswith('.py'):
                full_path = os.path.join(root, file)
                rel_dir = os.path.relpath(root, basedir)
                datas.append((full_path, rel_dir))
                print(f"   📄 Added: {os.path.join(rel_dir, file)}")
else:
    print("   ❌ Engines folder not found!")

# Method 2: Add as hidden imports
hiddenimports = [
    # Core modules
    'tkinter', 'json', 'csv', 'pathlib', 'datetime', 'threading',
    'importlib.util', 'subprocess', 'webbrowser', 'ast', 'hashlib', 'random',

    # UI components
    'ui.left_panel', 'ui.center_panel', 'ui.right_panel',

    # Features
    'features.tooltip_manager', 'features.recent_files_manager',
    'features.macro_recorder', 'features.project_manager',
    'features.script_exporter', 'features.auto_save', 'features.settings_manager',

    # Plugin Manager
    'plugins.plugin_manager',

    # Data handling
    'data_hub',

    # Engines - explicit list
    'engines',
    'engines.classification_engine',
    'engines.protocol_engine',
]

# Method 3: Try to dynamically find all engine modules
try:
    import engines
    for importer, modname, ispkg in pkgutil.iter_modules(engines.__path__):
        full_modname = f"engines.{modname}"
        if full_modname not in hiddenimports:
            hiddenimports.append(full_modname)
            print(f"   ✅ Dynamic: {full_modname}")
except ImportError:
    print("   ⚠ Could not import engines module")
except Exception as e:
    print(f"   ⚠ Error: {e}")

# ===== THIRD-PARTY PACKAGES =====
binaries = []
third_party_pkgs = ['PIL', 'matplotlib', 'numpy', 'pandas', 'scipy']

print("\n📦 Collecting third-party packages...")
for pkg in third_party_pkgs:
    try:
        tmp_ret = collect_all(pkg)
        datas.extend(tmp_ret[0])
        binaries.extend(tmp_ret[1])
        hiddenimports.extend(tmp_ret[2])
        print(f"   ✓ {pkg}")
    except Exception as e:
        print(f"   ⚠ {pkg}: {e}")

# Optional packages
for pkg in ['geopandas', 'shapely', 'pyproj', 'contextily', 'rasterio']:
    try:
        tmp_ret = collect_all(pkg)
        datas.extend(tmp_ret[0])
        binaries.extend(tmp_ret[1])
        hiddenimports.extend(tmp_ret[2])
        print(f"   ✓ {pkg}")
    except:
        pass

# ===== EXCLUDE TEST MODULES =====
excludes = [
    'matplotlib.tests', 'matplotlib.testing',
    'numpy.f2py.tests', 'numpy.testing',
    'pandas.tests', 'scipy.tests',
    'pytest', '_pytest',
]

# ===== ANALYSIS =====
print("\n⚙️ Running PyInstaller analysis...")
a = Analysis(
    ['Scientific-Toolkit.py'],
    pathex=[basedir],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=0,
)

# ===== CREATE EXECUTABLE =====
pyz = PYZ(a.pure)

print("📦 Creating executable...")
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='Scientific Toolkit',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

print("\n✅ Build complete! Check the 'dist' folder.")
print("=" * 60)
