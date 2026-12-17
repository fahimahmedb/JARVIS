"""Independent offline check of the M03 -> M04 historical delivery bridge."""
from dataclasses import replace
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from dev.m04.dossier_readback_bridge import HistoricalReadback, historical_readback_brief
from jarvis.core import Refusal, canonical, digest
from jarvis.m03_dossier_delivery import Delivery
from tests.test_m06_literal_archive import archived_fixture


QUESTIONS = ["documents", "actuel", "tests"]


class IndependentHistoricalBridge(unittest.TestCase):
    def setUp(self):
        state = tempfile.TemporaryDirectory()
        self.addCleanup(state.cleanup)
        self.state = Path(state.name) / "delivery"
        producer = Delivery(self.state)
        self.bindings = {}
        with tempfile.TemporaryDirectory() as sources:
            root, _, _, raw = archived_fixture(Path(sources))
            self.source_root = root
            plan_pin = digest(raw)
            for name in ("fixture-alpha", "fixture-beta"):
                out = producer.run(name, raw, plan_pin, root=root, mode="HISTORICAL_CAPTURE_ONLY")
                self.bindings[name] = HistoricalReadback(name, 1, plan_pin, out["delivery_sha256"],
                                                         out["report"]["report_sha256"])
        self.assertFalse(self.source_root.exists())
        self.a, self.b = self.bindings.values()

    def test_completed_work_survives_reopen_but_does_not_read_again(self):
        self.assertEqual(self.a.report_pin, self.b.report_pin)
        self.assertNotEqual(self.a.delivery_pin, self.b.delivery_pin)
        with patch("jarvis.m03_dossier_delivery.read_and_review", side_effect=AssertionError("unexpected source read")):
            owner = Delivery(self.state)
            results = [historical_readback_brief(owner, subject, QUESTIONS) for subject in (self.a, self.b)]
            self.assertEqual(results[0], results[1])
            for subject, result in zip((self.a, self.b), results, strict=True):
                self.assertEqual(owner.status(subject.request_id)["attempts"], 1)
                self.assertEqual(result["portee"], "RESTITUTION_HISTORIQUE")
                self.assertFalse(result["nouvelle_lecture"])
                self.assertFalse(result["fraicheur_etablie"])
                self.assertEqual([r["statut"] for r in result["reponses"]],
                                 ["COMPTAGE_HISTORIQUE", "ACTUALITE_NON_VERIFIEE", "SOURCE_NON_FOURNIE"])
                for internal in (subject.request_id, subject.plan_pin, subject.delivery_pin, subject.report_pin):
                    self.assertNotIn(internal, canonical(result))

    def test_equal_inner_report_does_not_accept_other_request_delivery(self):
        owner = Delivery(self.state)
        self.assertEqual(self.a.report_pin, self.b.report_pin)
        self.assertNotEqual(self.a.delivery_pin, self.b.delivery_pin)
        for this, other in ((self.a, self.b), (self.b, self.a)):
            with self.subTest(name=this.request_id), self.assertRaisesRegex(Refusal, "M03_DELIVERY_REPORT_PIN"):
                historical_readback_brief(owner, replace(this, delivery_pin=other.delivery_pin), QUESTIONS)
            self.assertEqual(owner.status(this.request_id)["attempts"], 1)

    def test_stop_persists_across_reopen_then_resume_exposes_history_only(self):
        first = Delivery(self.state)
        first.set_stop(True)
        stopped = Delivery(self.state)
        self.assertTrue(stopped.status(self.a.request_id)["stopped"])
        with self.assertRaises(Refusal):
            historical_readback_brief(stopped, self.a, QUESTIONS)
        stopped.set_stop(False)
        historical_only = Delivery(self.state)
        result = historical_readback_brief(historical_only, self.a, QUESTIONS)
        self.assertFalse(result["fraicheur_etablie"])
        self.assertEqual(historical_only.status(self.a.request_id)["attempts"], 1)


if __name__ == "__main__":
    unittest.main()
