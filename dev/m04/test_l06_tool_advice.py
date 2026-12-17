import json
import os
from pathlib import Path
import unittest

from dev.m04.l06_tool_advice import challenge_fixture, historical_advice, TOOLS
from jarvis.core import Refusal, canonical


@unittest.skipUnless(os.getenv("M04_L06_REVIEW"),"a separately pinned redacted review note is required")
class ExactToolEvidence(unittest.TestCase):
    def setUp(self):
        self.note=Path(os.environ["M04_L06_REVIEW"]).read_bytes()

    def test_requirements_delivery_test_and_use_stay_separate(self):
        v=historical_advice(self.note)
        self.assertEqual([x["outil"] for x in v["outils"]],list(TOOLS))
        self.assertEqual(v["journaux_archives_independants"],1)
        for row in v["outils"]:
            self.assertEqual(row["exigence"]["etat"],"SPECIFIE")
            self.assertEqual(row["livraison"]["etat"],"DECLAREE_DANS_LE_DOSSIER_DU_LOT")
            self.assertEqual(row["test"]["refs"],["R02"])
            self.assertEqual(row["usage_prouve"]["etat"],"NON_ETABLI")
        self.assertEqual(v["decision"],"USAGE_REEL_NON_ETABLI")

    def test_new_contradiction_changes_advice_without_fabricating_usage(self):
        before=historical_advice(self.note)
        after=challenge_fixture(self.note)
        self.assertEqual(after["origine"],"CONTRE_EPREUVE_SYNTHETIQUE")
        self.assertEqual(after["decision"],"ABSTENTION_SUR_GIT_SOURCE")
        expected=before["outils"].copy()
        expected[1]=after["outils"][1]
        self.assertEqual(after["outils"],expected)
        self.assertEqual(after["outils"][1]["test"]["refs"],["R02","X01"])
        self.assertEqual(after["outils"][1]["usage_prouve"],before["outils"][1]["usage_prouve"])
        self.assertNotEqual(before["prochaine_action"],after["prochaine_action"])

    def test_counts_only_or_edited_note_are_not_admitted_evidence(self):
        for raw in (b'{"documents":7,"queries":19,"references":19}', self.note+b" "):
            with self.assertRaises(Refusal):
                historical_advice(raw)

    def test_private_paths_and_hashes_absent_from_display(self):
        raw=canonical(historical_advice(self.note))
        for bad in ("github.com","docs/lot-06","sha256","commit_sha","recipient","task_id"):
            self.assertNotIn(bad,raw)
