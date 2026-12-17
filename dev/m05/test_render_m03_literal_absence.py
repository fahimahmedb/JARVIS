"""Exercise the pinned negative proof and the closed transport shape for withheld results."""
from __future__ import annotations

import json
from pathlib import Path
import runpy
import sys
import unittest


M=runpy.run_path(str(Path(__file__).with_name("render_m03_literal_absence.py")))
DATA=sys.stdin.buffer.read(32_769)
PIN=M["PIN"]
render=M["render"]


class LiteralAbsence(unittest.TestCase):
    def test_exact_zero_is_not_a_completed_mission(self):
        html=render(DATA,"history",PIN)
        self.assertIn("Aucune occurrence dans les recherches couvertes",html)
        self.assertIn("ni une mission terminée",html)
        self.assertIn("<dt>Pièces couvertes</dt><dd>3</dd>",html)
        self.assertIn("<dt>Recherches couvertes</dt><dd>3</dd>",html)
        self.assertIn("<dt>Occurrences</dt><dd>0</dd>",html)
        self.assertNotIn(json.loads(DATA)["observation"]["report_sha256"],html)

    def test_changed_receipt_or_untrusted_pin_fail(self):
        for raw in (DATA+b"\n",DATA.replace(b'"matched_lines":0',b'"matched_lines":1'),b"{}"):
            with self.assertRaises(ValueError):
                render(raw,"history",PIN)
        with self.assertRaises(ValueError):
            render(DATA,"history","a"*64)

    def test_withheld_discards_even_a_prior_receipt_in_the_envelope(self):
        message={"document_observation":M["CONTROL"],"old_observation":json.loads(DATA)}
        html=render(json.dumps(message).encode(),"withheld")
        self.assertIn("Lecture suspendue",html)
        self.assertNotIn("Aucune occurrence",html)
        self.assertNotIn("data-literal-counts",html)
        self.assertNotIn("D04_LITERAL_ABSENCE_REVIEWED_NO_FINISH",html)
        self.assertNotIn(json.loads(DATA)["observation"]["report_sha256"],html)

    def test_only_exact_withheld_signal_maps_to_withheld(self):
        malformed=(b'{"document_observation":{"status":"DEV_NEGATIVE_WITHHELD"}}',DATA,
                   json.dumps({"document_observation":dict(M["CONTROL"],authority_granted=0)}).encode(),
                   json.dumps({"document_observation":dict(M["CONTROL"],extra="prohibited")}).encode())
        for raw in malformed:
            with self.assertRaises(ValueError):
                render(raw,"withheld")


if __name__=="__main__":
    unittest.main()
