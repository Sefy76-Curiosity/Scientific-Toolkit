"""Classification schemes and protocols are listed by name. Run: python3 tests/test_name_sort.py"""
import json, os, sys, tempfile, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); os.chdir(ROOT)
from engines.name_sort import name_sort_key
from engines import classification_engine as ce
from engines import protocol_engine as pe


def ordered(names):
    return sorted(names, key=name_sort_key)


class Key(unittest.TestCase):
    def test_case_insensitive(self):
        self.assertEqual(ordered(["b", "A", "c", "B"]), ["A", "b", "B", "c"])

    def test_numbers_are_natural(self):
        self.assertEqual(ordered(["Part 10", "Part 2", "Part 1"]), ["Part 1", "Part 2", "Part 10"])
        self.assertEqual(ordered(["TAS 2", "TAS", "TAS 10"]), ["TAS", "TAS 2", "TAS 10"])

    def test_leading_symbols_and_icons_are_ignored(self):
        self.assertEqual(ordered(["(b) Beta", "Alpha", "'Gamma'", "🔬 Delta"]),
                         ["Alpha", "(b) Beta", "🔬 Delta", "'Gamma'"])

    def test_mixed_digit_and_text_never_raises(self):
        names = ["", "1", "a", "10a", "a10", "  ", "9", "Zr/Y", "Th-Co", "Ünder", None]
        self.assertEqual(len(ordered(names)), len(names))

    def test_hebrew_and_latin_sort_without_error(self):
        self.assertEqual(len(ordered(["שלום", "Alpha", "בדיקה"])), 3)


class Schemes(unittest.TestCase):
    def test_engine_lists_schemes_by_name_whatever_the_load_order(self):
        eng = object.__new__(ce.ClassificationEngine)
        eng.schemes = {i: {"scheme_name": n, "icon": ic} for i, (n, ic) in enumerate(
            [("Zr/Y discrimination", "🔬"), ("AFM diagram", "🧪"), ("Total alkali silica", "⚗️"),
             ("TAS 10", "x"), ("TAS 2", "y"), ("batch check", "📊")])}
        names = [s["name"] for s in eng.get_available_schemes()]
        self.assertEqual(names, ["AFM diagram", "batch check", "TAS 2", "TAS 10", "Total alkali silica", "Zr/Y discrimination"])


class Protocols(unittest.TestCase):
    def test_protocols_load_in_name_order_not_file_order(self):
        with tempfile.TemporaryDirectory() as d:
            for fname, name, icon in [("a.json", "Zircon screening", "🔬"), ("b.json", "alloy check", "🧪"),
                                      ("c.json", "Basalt triage 10", "🪨"), ("d.json", "Basalt triage 2", "📋")]:
                (Path(d) / fname).write_text(json.dumps({"protocol_name": name, "icon": icon, "stages": []}), encoding="utf-8")
            eng = object.__new__(pe.ProtocolEngine)
            eng.protocols_dir = Path(d)
            eng._verify_protocol = lambda pid, content: True
            eng.load_all_protocols()
            self.assertEqual([p["protocol_name"] for p in eng.protocols.values()],
                             ["alloy check", "Basalt triage 2", "Basalt triage 10", "Zircon screening"])


class Panels(unittest.TestCase):
    def test_dropdowns_sort_by_name_not_by_icon_text(self):
        src = (ROOT / "ui/right_panel.py").read_text(encoding="utf-8")
        self.assertNotIn("self.protocol_list.sort(key=lambda x: x[0])", src)       # used to sort by icon first
        self.assertNotIn("x[0].split(' ', 1)[-1].lower()", src)
        self.assertGreaterEqual(src.count("name_sort_key"), 3)


if __name__ == "__main__":
    unittest.main(verbosity=1)
