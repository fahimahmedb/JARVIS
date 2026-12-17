"""Validation of a purely synthetic two-turn documentary trace."""
from copy import deepcopy
import json
import unittest

from jarvis.core import Refusal, canonical
from dev.m04.document_canary import Case, double_trace, verify


class DocumentCanaryTest(unittest.TestCase):
    def setUp(self):
        self.case = Case(3, "a" * 32)
        self.trace = double_trace(self.case)

    def rejected(self, expected):
        with self.assertRaisesRegex(Refusal, expected):
            verify(self.case, self.trace)

    def final(self, **edits):
        data = {**json.loads(self.trace["client_final"]), **edits}
        wire = canonical(data)
        self.trace["client_final"] = self.trace["assistant_after_tool"]["message"]["content"] = wire

    def test_two_counterfactuals_follow_observed_not_planned_count(self):
        report = verify(self.case, self.trace)
        other = Case(8, "b" * 32)
        modified = verify(other, double_trace(other))
        self.assertEqual((report["turns"], report["document_calls"], report["references"]), (2,1,1))
        self.assertNotEqual(report["trace_sha256"], modified["trace_sha256"])
        self.assertNotEqual(report["source_sha256"], modified["source_sha256"])
        self.assertEqual(report["model_inference"], "NOT_ESTABLISHED_BY_CHECK")
        self.assertNotIn(self.case.witness, canonical(report))
        self.assertEqual(json.loads(double_trace(other)["client_final"])["passed"], 8)

    def test_planned_count_is_not_evidence(self):
        self.final(passed=6)
        self.rejected("DOCUMENT_CANARY_CITATION")

    def test_no_read_is_not_a_pass(self):
        self.trace["assistant_before_tool"]["finish_reason"] = "stop"
        self.rejected("DOCUMENT_CANARY_TOOL_TURN_REQUIRED")

    def test_extra_call_is_refused(self):
        calls = self.trace["assistant_before_tool"]["message"]["tool_calls"]
        calls.append(deepcopy(calls[0]))
        self.rejected("DOCUMENT_CANARY_TOOL_TURN_REQUIRED")

    def test_scope_and_commit_checked(self):
        f = self.trace["assistant_before_tool"]["message"]["tool_calls"][0]["function"]
        args = json.loads(f["arguments"])
        for field, altered in (("commit","b"*40),("project","wrong"),("index", True),
                               ("path","reports/not-granted.txt")):
            with self.subTest(field=field):
                f["arguments"] = canonical({**args,field:altered})
                self.rejected("DOCUMENT_CANARY_SCOPE")

    def test_result_must_reach_second_message(self):
        self.trace["followup_messages"].pop()
        self.rejected("DOCUMENT_CANARY_TOOL_NOT_FORWARDED")

    def test_wrong_call_id(self):
        self.trace["tool_message"]["tool_call_id"]="other"
        self.rejected("DOCUMENT_CANARY_TOOL_RESULT")

    def test_previous_answer_cannot_be_reused_on_counterfactual(self):
        next_case = Case(8, "b"*32)
        self.trace = double_trace(next_case)
        self.final(witness=self.case.witness)
        self.case = next_case
        self.rejected("DOCUMENT_CANARY_CITATION")

    def test_lf_and_blob_freshness(self):
        for fields in ({"line":2},{"source_sha256":"a"*64}):
            with self.subTest(fields=fields):
                self.trace = double_trace(self.case)
                self.final(**fields)
                self.rejected("DOCUMENT_CANARY_CITATION")

    def test_client_cannot_rewrite_wire_answer(self):
        self.trace["client_final"] += " "
        self.rejected("DOCUMENT_CANARY_FINAL_WIRE")

    def test_nonce_cannot_be_in_question(self):
        self.trace["initial_messages"][0]["content"] += self.case.witness
        self.rejected("DOCUMENT_CANARY_PROMPT")
