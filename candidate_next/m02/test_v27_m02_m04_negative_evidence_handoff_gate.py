import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_m02_m04_negative_evidence_handoff_gate as gate


class NegativeEvidenceGateTests(unittest.TestCase):
    def test_negative_receipt_blocks_and_preserves_id_reason(self):
        r = {"receipt_id": "neg-42", "reason": "file missing", "negative": True}
        result = gate.chat_handoff([r])
        self.assertEqual(result["status"], "error")
        self.assertFalse(result["allowed"] if "allowed" in result else False)
        self.assertEqual(result["error"]["code"], gate.NEGATIVE_EVIDENCE)
        self.assertEqual(result["error"]["receipt_id"], "neg-42")
        self.assertEqual(result["error"]["reason"], "file missing")
        self.assertFalse(result["grounding_qualified"])
        self.assertFalse(result["file_acceptance_confirmed"])
        self.assertIn("neg-42", str(result["handoff"]["trace"]))

    def test_override_cannot_waive_negative(self):
        result = gate.chat_handoff(
            [{"receipt_id": "n1", "reason": "bad", "negative": True}],
            override={"allow": True, "waive": True},
        )
        self.assertEqual(result["status"], "error")
        self.assertFalse(result["grounding_qualified"])
        trace = result["handoff"]["trace"]
        self.assertTrue(trace[0]["override_attempted"])
        self.assertFalse(trace[0]["override_honored"])

    def test_missing_receipt_id_does_not_waive(self):
        result = gate.chat_handoff([{"reason": "unidentified negative", "negative": True}])
        self.assertEqual(result["status"], "error")
        self.assertEqual(result["error"]["code"], gate.NEGATIVE_EVIDENCE_MISSING_ID)
        self.assertEqual(result["error"]["reason"], "unidentified negative")

    def test_empty_receipt_list_not_a_waiver_of_negative_marker(self):
        # A receipt marked negative with empty fields must still block.
        result = gate.chat_handoff([{"receipt_id": "", "reason": "", "negative": True}])
        self.assertEqual(result["status"], "error")
        self.assertEqual(result["error"]["code"], gate.NEGATIVE_EVIDENCE_MISSING_ID)
        self.assertFalse(result["grounding_qualified"])

    def test_non_negative_receipts_allow_handoff(self):
        result = gate.chat_handoff([{"receipt_id": "p1", "reason": "ok", "negative": False}])
        self.assertEqual(result["status"], "qualified")
        self.assertTrue(result["grounding_qualified"])
        self.assertFalse(result["file_acceptance_confirmed"])
        self.assertIsNone(result["error"])

    def test_empty_list_allows_handoff(self):
        result = gate.chat_handoff([])
        self.assertEqual(result["status"], "qualified")
        self.assertTrue(result["grounding_qualified"])

    def test_m04_never_qualifies_from_error_decision(self):
        decision = gate.evaluate_handoff(
            [{"receipt_id": "x", "reason": "r", "negative": True}]
        )
        response = gate.m04_grounding_response(decision)
        self.assertEqual(response["status"], "error")
        self.assertFalse(response["grounding_qualified"])
        self.assertFalse(response["file_acceptance_confirmed"])

    def test_mixed_negative_and_positive_preserves_negative(self):
        receipts = [
            gate.EvidenceReceipt("ok-1", "fine", negative=False),
            gate.EvidenceReceipt("neg-2", "contradiction", negative=True),
        ]
        decision = gate.evaluate_handoff(receipts)
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.error.receipt_id, "neg-2")
        self.assertEqual(len(decision.trace), 1)

    def test_negative_acceptance_no_silent_conversion(self):
        result = gate.chat_handoff([{"id": "legacy-id", "message": "neg", "status": "negative"}])
        self.assertEqual(result["status"], "error")
        self.assertEqual(result["error"]["receipt_id"], "legacy-id")
        self.assertFalse(result["grounding_qualified"])
        self.assertFalse(result["file_acceptance_confirmed"])


if __name__ == "__main__":
    unittest.main()
