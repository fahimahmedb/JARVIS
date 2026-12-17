"""Synthetic shape cases, not a replay of Oracle, Hermes, or the real model."""
from copy import deepcopy
import unittest

from dev.m06.hermes_evidence_matrix import assess
from jarvis.core import Refusal, canonical, digest

H = "a"*40
D = "b"*64
ONE = {
    "scope":"Observed isolated Oracle ARM64 non-admin text canary, not historical tool-loop parity",
    "result":{
        "text_canary":"PASS","final_equals_wire":True,"socket_peer_matches_process":True,
        "pinned_model_mapped_by_process":True,"hermes_commit":H,"runtime_sha256":D,
        "model_sha256":D,"request_sha256":D,"response_sha256":D,"wire_calls":1,"tool_calls":0},
    "server":{"completed_tasks":1,"generated_tokens":13,"total_ms":100},
    "supervisor":{"wall_seconds":0.5,"exit_code":0,"remaining_fixture_processes":0,"socket_removed":True},
}


def positive(count, s, t, u):
    return {"actual_pinned_hermes":True,"mock_provider":True,"model_executed":False,
            "result":{"scope":"tool canary observations only","wire_calls":2,"tool_calls":1,
                      "mock_count":count,"fixture_sha256":s*64,"wire_sha256":[[D,D],[t*64,u*64]],
                      "final_equals_tool_result":True,"fixture_registry_removed":True,
                      "mock_reply_derived_from_received_tool_message":True}}


TWO = {
    "scope":"real pinned Hermes, simulated HTTP provider echoes only wire-received tool result, negative control refuses forged result",
    "source_commit":H,"harness_commit":"b"*40,"model_executed":False,"server_started":False,
    "legacy_launcher_or_c2_used":False,"exit_code":0,
    "observed":[positive(3,"c","b","a"),positive(8,"d","e","f"),
                {"actual_pinned_hermes":True,"mock_provider":True,"model_executed":False,
                 "prior_or_forged_result_rejected":True,"fixture_registry_removed":True}],
}


def assess_pair(first=ONE,second=TWO):
    a,b = [canonical(x).encode() for x in (first,second)]
    return assess(a,digest(a),b,digest(b))


class ScopePairTest(unittest.TestCase):
    def test_components_do_not_compose_qualification(self):
        r = assess_pair()
        self.assertEqual(r["status"],"PINNED_SCOPES_CONSISTENT")
        self.assertEqual(r["tool_and_real_model_same_trial"],"NOT_ESTABLISHED")
        self.assertFalse(r["permissions_granted"] or r["underlying_logs_rechecked"])
        self.assertEqual(r["negative_control"],"REPORTED_REJECTED_REASON_NOT_ATTESTED")

    def test_wrong_bytes_or_scope_rejected(self):
        a,b = [canonical(x).encode() for x in (ONE,TWO)]
        with self.assertRaisesRegex(Refusal,"SOURCE_PIN_MISMATCH"):
            assess(a,digest(b),b,digest(b))
        with self.assertRaisesRegex(Refusal,"TEXT_RECEIPT_SCOPE_OR_COUNTS"):
            assess_pair(first=TWO,second=ONE)
        t = deepcopy(TWO)
        t["source_commit"] = "0"*40
        with self.assertRaisesRegex(Refusal,"MOCK_RECEIPT_SCOPE_OR_RUNTIME"):
            assess_pair(second=t)

    def test_positive_round_trip_needs_both_different_causal_results(self):
        t = deepcopy(TWO)
        t["observed"][0]["result"]["mock_reply_derived_from_received_tool_message"] = False
        with self.assertRaisesRegex(Refusal,"MOCK_EVENT_COUNTS"):
            assess_pair(second=t)
        t = deepcopy(TWO)
        t["observed"][0]["result"]["wire_sha256"][1] = t["observed"][1]["result"]["wire_sha256"][1]
        with self.assertRaisesRegex(Refusal,"MOCK_COUNTERFACTUAL_NOT_DISTINCT"):
            assess_pair(second=t)

    def test_absence_of_negative_result_does_not_count_as_rejection(self):
        t = deepcopy(TWO)
        t["observed"][2].pop("prior_or_forged_result_rejected")
        with self.assertRaisesRegex(Refusal,"MOCK_NEGATIVE_CONTROL_MISSING"):
            assess_pair(second=t)


if __name__ == "__main__":
    unittest.main()
