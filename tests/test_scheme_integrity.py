"""Classification scheme files: every file loads, display names are unique, and no two files are the same scheme
saved under two spellings of the filename (e.g. 'x_(ec).json' and 'x__ec_.json')."""
import glob, hashlib, json, os, re, sys, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIR = os.path.join(ROOT, "engines", "classification")


def load_all():
    out = {}
    for f in sorted(glob.glob(os.path.join(DIR, "*.json"))):
        with open(f, encoding="utf-8") as fh:
            out[os.path.basename(f)] = json.load(fh)
    return out


class Schemes(unittest.TestCase):
    def test_names_are_unique(self):
        seen = {}
        for fn, d in load_all().items():
            name = str(d.get("scheme_name") or d.get("name") or fn).strip().casefold()
            seen.setdefault(name, []).append(fn)
        self.assertEqual({k: v for k, v in seen.items() if len(v) > 1}, {})

    def test_filenames_do_not_differ_only_in_punctuation(self):
        seen = {}
        for fn in load_all():
            key = re.sub(r"[^a-z0-9]+", "", fn[:-5].lower())
            seen.setdefault(key, []).append(fn)
        self.assertEqual({k: v for k, v in seen.items() if len(v) > 1}, {})

    def test_no_two_files_with_the_same_content(self):
        seen = {}
        for fn, d in load_all().items():
            key = hashlib.sha1(json.dumps({k: v for k, v in d.items() if k != "field"}, sort_keys=True).encode()).hexdigest()
            seen.setdefault(key, []).append(fn)
        self.assertEqual({k: v for k, v in seen.items() if len(v) > 1}, {})


if __name__ == "__main__":
    unittest.main(verbosity=1)
