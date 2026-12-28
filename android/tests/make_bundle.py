"""Copy the files of toolkit-files.txt into a folder, as the APK build does: tests then see only what the phone has."""
import shutil
import sys
from pathlib import Path

android = Path(__file__).resolve().parents[1]


def make(dest):
    dest = Path(dest)
    for line in (android / "toolkit-files.txt").read_text().splitlines():
        if not line or line.startswith("#"):
            continue
        hits = [p for p in android.parent.glob(line) if p.is_file()]
        if not hits:
            raise SystemExit(f"toolkit-files.txt: nothing matches {line}")
        for p in hits:
            t = dest / p.relative_to(android.parent)
            t.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(p, t)
    return dest


if __name__ == "__main__":
    make(sys.argv[1])
