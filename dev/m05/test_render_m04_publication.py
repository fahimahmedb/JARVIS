"""Exercise the actual M04 proof-selector receipt on stdin, not an outcome guess."""
from pathlib import Path
import runpy
import sys
import unittest


M=runpy.run_path(str(Path(__file__).with_name("render_m04_publication.py")))
DATA=sys.stdin.buffer.read(32_769)
PIN=M["PIN"]
render=M["render"]


class Publication(unittest.TestCase):
    def test_nominal_is_unchanged_typed_brief(self):
        html=render(DATA,"nominal",PIN)
        self.assertIn("Brief du lot 06",html)
        self.assertIn("7 documents et 18 références",html)
        self.assertEqual(html.split("<body>",1)[1].count("data-brief-status="),5)

    def test_refused_publication_is_neutral_not_a_zero_or_failed_mission(self):
        html=render(DATA,"wrong_references",PIN)
        self.assertIn("Brief non disponible pour cette demande",html)
        for word in ("documents et", "références", "projet", "R02", "preuves_permutees", "count", "data-brief-status=", "échec", "occurrence"):
            self.assertNotIn(word,html)

    def test_changed_receipt_and_wrong_pins_are_refused(self):
        for raw,case,pin in ((DATA,"unknown",PIN),(DATA+b"\n","nominal",PIN),
                             (DATA,"wrong_references","a"*64),(b"{}","wrong_references",PIN)):
            with self.assertRaises(ValueError):
                render(raw,case,pin)


if __name__=="__main__":
    unittest.main()
