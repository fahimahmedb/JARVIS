"""Verify the independently pinned outputs of two different absent publications."""
from pathlib import Path
import json
import runpy
import sys
import unittest


M=runpy.run_path(str(Path(__file__).with_name("render_m04_publication.py")))
DATA=json.loads(sys.stdin.buffer.read(65_537).decode("utf-8"))
BRIDGE=DATA["bridge"].encode()
HERMES=DATA["hermes"].encode()
PIN=M["BRIDGE_PIN"]


class BridgePublications(unittest.TestCase):
    def test_exact_readback_brief_does_not_adopt_l06_count_or_note(self):
        html=M["render"](BRIDGE,"nominal",PIN)
        self.assertIn("Brief d’une remise de test",html)
        self.assertIn("7 documents et 7 références",html)
        self.assertNotIn("7 documents et 18 références",html)
        self.assertEqual(html.count('data-brief-status="SOURCE_NON_FOURNIE"'),3)

    def test_same_visible_fallback_for_independent_causes(self):
        bridge=M["render"](BRIDGE,"interrupted",PIN)
        other=M["render"](HERMES,"wrong_references",M["PIN"])
        self.assertEqual(bridge,other)
        self.assertIn("Brief non disponible pour cette demande",bridge)
        for word in ("documents et","références","interrupted","data-brief-status="):
            self.assertNotIn(word,bridge)

    def test_no_result_on_wrong_selection_or_wrong_source(self):
        for raw,case,pin in ((BRIDGE,"wrong_references",PIN),(HERMES,"interrupted",M["PIN"]),
                             (BRIDGE,"nominal",M["PIN"]),(BRIDGE+b"\n","nominal",PIN)):
            with self.assertRaises(ValueError):
                M["render"](raw,case,pin)


if __name__=="__main__":
    unittest.main()
