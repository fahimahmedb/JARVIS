"""Cross-cutting integration over the shared synthetic dev Store."""
import unittest

from jarvis.core import canonical, digest
from tools.m03_controlled_delivery_dev import run, TERM


class ControlledDelivery(unittest.TestCase):
    def assert_shared_limits(self, value):
        self.assertEqual(value["native_queue"],{"local_success_receipts":1,"legacy_ambiguous_retry":False,
                                                "d04_leases":1,"d04_success_receipts":0})
        self.assertTrue(value["preclaim"]["transient_stop_expires_old_advice"])
        self.assertFalse(value["model_used"] or value["real_documents_read"] or value["production_qualified"])
        self.assertNotIn(TERM,canonical(value))
        raw=canonical({k:v for k,v in value.items() if k!="smoke_sha256"}).encode("utf-8")
        self.assertEqual(value["smoke_sha256"],digest(raw))

    def test_artifact_delivered_from_reserved_task_not_a_success_receipt(self):
        value=run()
        self.assert_shared_limits(value)
        report=value["audience_result"]["document_observation"]
        self.assertTrue(value["historical_readback_checked"])
        self.assertEqual(report["status"],"DEV_REQUESTED_LITERALS_ABSENT")
        self.assertEqual((report["paths"],report["literals_checked"],report["matched_lines"]), (1,1,0))
        self.assertEqual(report["task_finish"],"NOT_EXECUTED")
        self.assertTrue(report["queue_contract_sha256"])

    def test_transient_stop_before_release_gives_exact_redacted_unavailable_shape(self):
        value=run(withhold=True)
        self.assert_shared_limits(value)
        self.assertFalse(value["historical_readback_checked"])
        out=value["audience_result"]
        self.assertEqual(out["document_observation"],dict(status="DEV_NEGATIVE_WITHHELD",stage="READBACK",
                          authority_granted=False,live_mission_finish="NOT_EXECUTED"))
        self.assertNotIn("consultation",out)


if __name__=="__main__":
    unittest.main()
