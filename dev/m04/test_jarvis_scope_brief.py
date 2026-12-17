import json
import os
from pathlib import Path
import unittest

from dev.m04.jarvis_scope_brief import PINS, compose
from jarvis.core import Refusal, canonical


@unittest.skipUnless(os.getenv("M04_SCOPE_RECEIPTS"), "exact scope evidence required")
class ExactProjectEvidence(unittest.TestCase):
    def setUp(self):
        base=Path(os.environ["M04_SCOPE_RECEIPTS"])
        self.raw={k:(base/(k+".json")).read_bytes() for k in PINS}

    def test_scopes_stay_distinct_even_with_all_receipts(self):
        result=compose(self.raw)
        self.assertEqual(len(result["acquis"]),5)
        self.assertIn("Aucun appel d’outil",result["acquis"][0]["limite"])
        self.assertIn("simulé",result["acquis"][1]["limite"])
        self.assertIn("iPhone",result["acquis"][-1]["limite"])
        self.assertEqual(result["statut_actuel"],"NON_VERIFIE_PAR_CETTE_RELECTURE")
        self.assertEqual(len(result["preuves_manquantes"]),3)

    def test_one_missing_or_different_receipt_does_not_upgrade(self):
        for key in self.raw:
            with self.subTest(key=key):
                with self.assertRaises(Refusal):
                    compose({k:v for k,v in self.raw.items() if k!=key})
                with self.assertRaises(Refusal):
                    compose({**self.raw,key:self.raw[key]+b" "})

    def test_merging_the_mock_count_into_the_oracle_receipt_is_not_evidence(self):
        altered=json.loads(self.raw["oracle_text"])
        altered["result"]["tool_calls"]=1
        with self.assertRaises(Refusal):
            compose({**self.raw,"oracle_text":canonical(altered).encode()})
        with self.assertRaises(Refusal):
            compose({**self.raw,"oracle_text":self.raw["editorial_tool"]})
