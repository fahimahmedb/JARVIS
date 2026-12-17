"""An existing-JARVIS queue, bounded to one synthetic M03 ticket per test."""
import os
from pathlib import Path
import unittest

from jarvis.core import canonical, Refusal
from jarvis.model import strict_json
from jarvis.m03_dossier_delivery import signed_shape, has_digest
from dev.m03.run_delivery_queue_witness import build_ticket, run, TEST_DELIVERY


class QueueWitness(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = (Path(__file__).parent / "fixtures" / "historical-readback.synthetic.json").read_bytes()

    def test_existing_scheduler_lifecycle_survives_stop_and_backup(self):
        strict = os.getenv("JARVIS_M03_REQUIRE_QUARANTINE") == "1"
        record = run(self.raw, TEST_DELIVERY, require_ambiguous_quarantine=strict)
        if strict:
            self.assertEqual(record["ambiguous_attempt"],"QUARANTINED_AND_NOT_REPLAYED")
        else:
            self.assertIn(record["ambiguous_attempt"], {"QUARANTINED_AND_NOT_REPLAYED",
                                                        "LEGACY_PENDING_LEFT_STOPPED_BY_HARNESS"})
        self.assertTrue(has_digest(record,"witness_sha256"))
        self.assertEqual(record["status"],"SYNTHETIC_PROOF_TICKET_VERIFIED_AND_RESTORED")
        self.assertEqual(record["events"],["SUBMITTED","STOP","RESUME","LEASED","DONE_VERIFIED"])
        self.assertEqual(record["queue_attempts"],1)
        self.assertEqual(record["queue_receipts"],1)
        self.assertEqual(record["replay_worker_verified"],0)
        self.assertTrue(record["stale_attempt_refused"])
        self.assertFalse(any(record[k] for k in ("document_execution","model_used","authority_granted","production_qualified")))

    def test_different_delivery_or_forged_hash_rejected(self):
        d = strict_json(self.raw.decode())
        d["report"]["mission_qualified"] = True
        with self.assertRaises(Refusal): build_ticket(canonical(d).encode(), TEST_DELIVERY)
        d.pop("delivery_sha256")
        changed = signed_shape(d,"delivery_sha256")
        with self.assertRaises(Refusal):
            build_ticket(canonical(changed).encode(), changed["delivery_sha256"])

    def test_ticket_has_no_corpus_or_authorization(self):
        ticket=build_ticket(self.raw,TEST_DELIVERY)
        self.assertNotIn("report",ticket)
        self.assertNotIn("counts",ticket)
        self.assertFalse(ticket["document_execution"])
        self.assertFalse(ticket["authority_granted"])
        self.assertFalse(ticket["model_used"])


if __name__=="__main__":
    unittest.main()
