#!/usr/bin/env python3
"""Builds windows/dist/ScientificToolkit.exe (run from anywhere; needs Go 1.22+). Only the core goes in: no plugins,
no personal settings, no keys."""
import os, re, shutil, subprocess, sys, zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
LAUNCHER = HERE / "launcher"
FILES = ["Scientific-Toolkit.py", "data_hub.py", "import_merge.py", "import_profiles.py", "unit_standardizer.py",
         "favicon.ico", "LICENSE", "plugins/__init__.py", "plugins/plugin_manager.py",
         "plugins/software/__init__.py", "plugins/add-ons/__init__.py", "plugins/hardware/__init__.py"]
FOLDERS = ["ui", "engines", "features", "templates"]
CONFIG = ["chemical_elements.json", "column_mapper.json", "derived_fields.json", "import_profiles.json",
          "manual_entry_fields.json", "morphological_keys.json", "unit_conversions.json", "recommended_plugins.json",
          "scatter_colors.json", "tdf_database.json", "osteoid_database.json.gz", "zooarch_database.json.gz",
          "zooarch_reference.json", "zooarch_taxa_curated.json.gz"]       # a named list: config/ also holds personal files
SECRET = re.compile(rb"sk-or-v1-[0-9a-f]{20}|sk-ant-[A-Za-z0-9_-]{20}|sk-proj-[A-Za-z0-9_-]{20}|ghp_[A-Za-z0-9]{30}|glpat-[A-Za-z0-9_-]{20}|AIza[0-9A-Za-z_-]{35}")

def members():
    for rel in FILES:
        if (ROOT / rel).is_file():
            yield rel
        elif not rel.endswith("__init__.py"):
            sys.exit(f"missing core file: {rel}")
    for folder in FOLDERS:
        for p in sorted((ROOT / folder).rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc":
                yield p.relative_to(ROOT).as_posix()
    for name in CONFIG:
        if (ROOT / "config" / name).is_file():
            yield f"config/{name}"

def main():
    names = list(members())
    with zipfile.ZipFile(LAUNCHER / "core.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for rel in names:
            data = (ROOT / rel).read_bytes()
            if SECRET.search(data):
                sys.exit(f"STOP: something that looks like an API key is in {rel}")
            info = zipfile.ZipInfo(rel, date_time=(2020, 1, 1, 0, 0, 0))      # same files -> same zip -> no needless re-unpack
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, data)
    shutil.copy2(HERE / "requirements-core.txt", LAUNCHER / "requirements-core.txt")
    shutil.rmtree(LAUNCHER / "wheels", ignore_errors=True)
    shutil.copytree(HERE / "wheels", LAUNCHER / "wheels")
    out = HERE / "dist" / "ScientificToolkit.exe"
    out.parent.mkdir(exist_ok=True)
    env = dict(os.environ, GOOS="windows", GOARCH="amd64", CGO_ENABLED="0")
    subprocess.run(["go", "build", "-trimpath", "-ldflags", "-s -w -H windowsgui", "-o", str(out), "."],
                   cwd=LAUNCHER, env=env, check=True)
    print(f"{len(names)} core files -> {out} ({out.stat().st_size / 1e6:.1f} MB)")

if __name__ == "__main__":
    main()
