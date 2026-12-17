from pathlib import Path
import json
import unittest

from controller_diagnostic_ref import (DiagnosticRejected, dev_tool_reference,
                                       NATIVE_RECEIPT_FILE, verified_hermes_mock_reference,
                                       verified_oracle_native_tool_reference, verified_text_reference)


def proper_dev():
    return {
        "scope": "tool canary evidence, cleanup pending",
        "identity": {"attested": True},
        "server": {"scope": "server generation observations only", "completed_tasks": 2, "generations": [{}, {}]},
        "native": {"scope": "tool canary observations only", "wire_calls": 2, "tool_calls": 1,
                   "final_equals_tool_result": True, "fixture_sha256": "e"*64,
                   "wire_sha256": [["a"*64, "b"*64],["c"*64, "d"*64]]},
        "production_qualified": False,
    }


def raw(obj):
    return json.dumps(obj).encode()


class ReferenceTests(unittest.TestCase):
    def test_exact_published_oracle_receipt(self):
        received = Path(__file__).with_name("oracle-arm-text-canary-20261217.json").read_bytes()
        ref = verified_text_reference(received)
        self.assertEqual(ref["evidence_kind"], "PINNED_HISTORICAL_ORACLE_TEXT")
        self.assertTrue(ref["text_roundtrip_observed"])
        self.assertEqual((ref["wire_calls"],ref["tool_calls"]), (1,0))
        self.assertFalse(ref["eligible_as_mission_result"])
        self.assertEqual(ref["authority"], "NONE")
        with self.assertRaises(DiagnosticRejected):
            verified_text_reference(received + b"\n")

    def test_exact_published_oracle_native_tool_receipt(self):
        received = Path(__file__).with_name(NATIVE_RECEIPT_FILE).read_bytes()
        ref = verified_oracle_native_tool_reference(received)
        self.assertEqual(ref["evidence_kind"], "PINNED_HISTORICAL_ORACLE_NATIVE_TOOL")
        self.assertTrue(ref["model_executed"] and ref["cleanup_attested"]
                        and ref["tool_cycle_validated_on_oracle"] and ref["final_equals_tool_result"])
        self.assertEqual((ref["wire_calls"],ref["tool_calls"]), (2,1))
        self.assertFalse(ref["production_qualified"] or ref["eligible_as_mission_result"])
        self.assertEqual(ref["authority"], "NONE")
        self.assertNotIn("identity", ref)
        for classify in (verified_text_reference,verified_hermes_mock_reference,dev_tool_reference):
            with self.assertRaises(DiagnosticRejected):
                classify(received)
        with self.assertRaises(DiagnosticRejected):
            verified_oracle_native_tool_reference(received+b"\n")

    def test_prior_receipts_and_untrusted_claim_cannot_promote_to_live_tool(self):
        for name in ("oracle-arm-text-canary-20261217.json","native-tool-mock-causal-20261217.json"):
            with self.assertRaises(DiagnosticRejected):
                verified_oracle_native_tool_reference(Path(__file__).with_name(name).read_bytes())
        with self.assertRaises(DiagnosticRejected):
            verified_oracle_native_tool_reference(raw(dict(proper_dev(),status="PASS")))

    def test_native_hermes_mock_does_not_promote_model(self):
        received = Path(__file__).with_name("native-tool-mock-causal-20261217.json").read_bytes()
        ref = verified_hermes_mock_reference(received)
        self.assertEqual(ref["evidence_kind"], "PINNED_NATIVE_HERMES_TOOL_WITH_MOCK_PROVIDER")
        self.assertTrue(ref["hermes_tool_handler_observed"])
        self.assertTrue(ref["stale_or_forged_result_refused"])
        self.assertFalse(ref["model_executed"])
        self.assertFalse(ref["tool_cycle_validated_on_oracle"])
        self.assertFalse(ref["eligible_as_mission_result"])
        with self.assertRaises(DiagnosticRejected):
            verified_text_reference(received)
        with self.assertRaises(DiagnosticRejected):
            verified_hermes_mock_reference(received + b"\n")

    def test_live_claim_in_simulated_receipt_is_not_promoted(self):
        ref = dev_tool_reference(raw(proper_dev()))
        self.assertEqual(ref["evidence_kind"],"DEV_TOOL_DIAGNOSTIC_NOT_LIVE")
        self.assertFalse(ref["tool_cycle_validated_on_oracle"])
        self.assertFalse(ref["cleanup_attested"])
        self.assertFalse(ref["eligible_as_mission_result"])
        self.assertNotIn("identity", ref)
        self.assertEqual(ref["authority"],"NONE")

    def test_reject_caller_supplied_previous_text_receipt(self):
        with self.assertRaises(DiagnosticRejected):
            verified_text_reference(raw({"result":{"text_canary":"PASS"}}))
        with self.assertRaises(DiagnosticRejected):
            verified_text_reference(raw(proper_dev()))

    def test_refuse_admission_piggyback(self):
        report = proper_dev()
        report["task_id"] = "literal-task"
        with self.assertRaises(DiagnosticRejected):
            dev_tool_reference(raw(report))

    def test_refuse_declared_production(self):
        report = proper_dev()
        report["production_qualified"] = True
        with self.assertRaises(DiagnosticRejected):
            dev_tool_reference(raw(report))

    def test_refuse_ambiguous_generation_count(self):
        report = proper_dev()
        report["server"]["completed_tasks"] = True
        with self.assertRaises(DiagnosticRejected):
            dev_tool_reference(raw(report))

    def test_refuse_duplicate_json_keys(self):
        with self.assertRaises(DiagnosticRejected):
            dev_tool_reference(b'{"scope":"x","scope":"tool canary evidence, cleanup pending"}')

    def test_refuse_replayed_hashes(self):
        report = proper_dev()
        report["native"]["wire_sha256"][1] = report["native"]["wire_sha256"][0]
        with self.assertRaises(DiagnosticRejected):
            dev_tool_reference(raw(report))

    def test_refuse_unsigned_nonstandard_hex(self):
        report = proper_dev()
        report["native"]["fixture_sha256"] = "G"*64
        with self.assertRaises(DiagnosticRejected):
            dev_tool_reference(raw(report))


if __name__ == "__main__":
    unittest.main()
