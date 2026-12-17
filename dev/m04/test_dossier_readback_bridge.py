from pathlib import Path
import tempfile
import unittest

from dev.m04.dossier_readback_bridge import HistoricalReadback, historical_readback_brief
from jarvis.core import Refusal, canonical, digest
from jarvis.m03_dossier_delivery import Delivery
from tests.test_m06_literal_archive import archived_fixture


class ReadbackWithoutTaskReplay(unittest.TestCase):
    def setUp(self):
        state = tempfile.TemporaryDirectory()
        self.addCleanup(state.cleanup)
        self.w = Delivery(Path(state.name)/"data")
        with tempfile.TemporaryDirectory() as sources:
            root, _, _, raw = archived_fixture(Path(sources))
            self.pin = digest(raw)
            result = self.w.run("bridge", raw, self.pin, root=root, mode="HISTORICAL_CAPTURE_ONLY")
        self.ctx = HistoricalReadback("bridge", 1, self.pin, result["delivery_sha256"],
                                       result["report"]["report_sha256"])

    def test_real_readback_works_after_source_removal_without_replaying(self):
        self.assertEqual(self.w.status("bridge")["attempts"], 1)
        result = historical_readback_brief(self.w, self.ctx, ["documents", "tests", "actuel"])
        self.assertIn("7 documents et 7 références", result["reponses"][0]["reponse"])
        self.assertEqual(result["reponses"][1]["statut"], "SOURCE_NON_FOURNIE")
        self.assertEqual(result["reponses"][2]["statut"], "ACTUALITE_NON_VERIFIEE")
        self.assertFalse(result["nouvelle_lecture"])
        self.assertEqual(self.w.status("bridge")["attempts"], 1)
        self.assertNotIn(self.ctx.delivery_pin,canonical(result))

    def test_current_stop_refuses_readback(self):
        self.w.set_stop(True)
        with self.assertRaises(Refusal):
            historical_readback_brief(self.w,self.ctx,["documents"])

    def test_stop_resume_between_readback_and_return_discards_candidate(self):
        owner = self.w

        class GateTransitions:
            status = staticmethod(owner.status)

            def readback(self, *args, **kwargs):
                data = owner.readback(*args, **kwargs)
                owner.set_stop(True)
                owner.set_stop(False)
                return data

        with self.assertRaises(Refusal):
            historical_readback_brief(GateTransitions(),self.ctx,["documents"])
        self.assertEqual(self.w.status("bridge")["attempts"],1)

    def test_missing_or_changed_reference_cannot_fallback(self):
        for changed in (
            HistoricalReadback("other",1,self.pin,self.ctx.delivery_pin,self.ctx.report_pin),
            HistoricalReadback("bridge",2,self.pin,self.ctx.delivery_pin,self.ctx.report_pin),
            HistoricalReadback("bridge",1,self.pin,self.ctx.delivery_pin,"a"*64),
        ):
            with self.subTest(changed=changed), self.assertRaises(Refusal):
                historical_readback_brief(self.w,changed,["documents"])
