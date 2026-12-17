"""Prove both exact historical paths and conservative answer scopes."""
import json
import os
from pathlib import Path
import unittest

from dev.m04.documentary_mission import documentary_brief, readback_report
from dev.m04.l06_review_answer import REPORT_PIN
from jarvis.core import Refusal, canonical, digest

SYNTHETIC = dict(request_id="D04-synthetic-readback", attempt=1,
    plan_pin="4872af8202d3fc1087c1aaa30dca04946c3be05a3bb7f5efb9ed88b925e362aa",
    delivery_pin="ce5cd449229cfce6b68440746b1ef39cd0d4a3607ee536a1eb0cf14210da60c7",
    report_pin="cd3d34c99a399ddcf515c37a7153a18046c2811a91f7a7524b4506c5a801355a")


@unittest.skipUnless(os.getenv("M04_L06_REVIEW") and os.getenv("M04_L06_RECEIPT"), "exact inputs needed")
class RealHistoricalMission(unittest.TestCase):
    def setUp(self):
        self.note = Path(os.environ["M04_L06_REVIEW"]).read_bytes()
        self.report = Path(os.environ["M04_L06_RECEIPT"]).read_bytes()

    def brief(self, questions, **kwargs):
        return documentary_brief(questions, **{**dict(report=self.report, report_pin=REPORT_PIN, note=self.note), **kwargs})

    def test_decision_ready_order(self):
        result = self.brief(["actuel", "documents", "perimetre", "tests", "activation"])
        self.assertEqual(["ACTUALITE_NON_VERIFIEE", "COMPTAGE_HISTORIQUE", "PREVU",
                          "TEST_ARCHIVE", "NON_ETABLI"], [row["statut"] for row in result["reponses"]])
        self.assertIn("7 documents et 18 références", result["reponses"][1]["reponse"])
        self.assertIn("ce ne sont pas deux exécutions indépendantes", result["reponses"][3]["reponse"])
        self.assertIsNone(result["reponses"][0]["source"])
        self.assertEqual("R02", result["reponses"][3]["source"]["repere"])
        self.assertFalse(result["nouvelle_lecture"])
        self.assertFalse(result["fraicheur_etablie"])

    def test_no_private_material(self):
        raw = canonical(self.brief(["documents", "perimetre", "tests", "activation", "actuel"]))
        for private in (REPORT_PIN, "f4c015a33d55eaba33e0dae5d721d2738740f29a", "sha256", "github.com",
                        "docs/lot-", "request_id", "tentative", "selection", "private_locator"):
            self.assertNotIn(private, raw)

    def test_outside_contract_refused(self):
        for questions in ([], ["actuel", "actuel"], [True], [["foo"]], ["autre"], "documents"):
            with self.subTest(type=type(questions)), self.assertRaises(Refusal):
                self.brief(questions)
        with self.assertRaises(Refusal):
            self.brief(["documents"], note=self.note+b" ")

    def test_absence_not_confused_with_disproof(self):
        result = self.brief(["tests", "activation", "documents"], note=None)
        self.assertEqual([row["statut"] for row in result["reponses"]],
                         ["SOURCE_NON_FOURNIE", "SOURCE_NON_FOURNIE", "COMPTAGE_HISTORIQUE"])


@unittest.skipUnless(os.getenv("M04_M03_READBACK"), "exact synthetic M03 readback needed")
class RealReadbackContract(unittest.TestCase):
    def setUp(self):
        self.raw = Path(os.environ["M04_M03_READBACK"]).read_bytes()

    def test_exact_upstream_delivery(self):
        out = documentary_brief(["documents", "tests", "actuel"],
                    report=readback_report(self.raw, **SYNTHETIC), report_pin=SYNTHETIC["report_pin"])
        self.assertIn("7 documents et 7 références", out["reponses"][0]["reponse"])
        self.assertEqual("SOURCE_NON_FOURNIE", out["reponses"][1]["statut"])
        self.assertNotIn(SYNTHETIC["request_id"], canonical(out))
        self.assertNotIn(SYNTHETIC["delivery_pin"], canonical(out))

    def test_ordinals_pins_and_synthetic_separation(self):
        for key, value in (("attempt", 2), ("attempt", True), ("plan_pin", "1"*64),
                           ("report_pin", REPORT_PIN), ("request_id", "another"),
                           ("delivery_pin", "2"*64)):
            with self.subTest(key=key), self.assertRaises(Refusal):
                readback_report(self.raw, **{**SYNTHETIC, key: value})
        with self.assertRaises(Refusal):
            documentary_brief(["tests"], report=readback_report(self.raw, **SYNTHETIC),
                       report_pin=SYNTHETIC["report_pin"], note=b"fixture")

    def test_do_not_trust_envelope_to_choose_its_own_pin(self):
        value = json.loads(self.raw)
        value["report"]["counts"]["references"] = 1
        report = value["report"]
        report.pop("report_sha256")
        report["report_sha256"] = digest(canonical(report).encode())
        value.pop("delivery_sha256")
        value["delivery_sha256"] = digest(canonical(value).encode())
        with self.assertRaises(Refusal):
            readback_report(canonical(value).encode(), **SYNTHETIC)
