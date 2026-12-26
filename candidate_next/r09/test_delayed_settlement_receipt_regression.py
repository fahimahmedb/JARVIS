"""Regression tests for the B164-R09 delayed settlement receipt fixture.

Covers the acceptance list from
``controller/evidence/B164-R09-DELAYED-SETTLEMENT-RECEIPT-REGRESSION/negative.json``:
deterministic append-only records from the safe B129/B140 observations,
immutable original receipts, terminal exact-model zero-cost late records as
proposal only (no replay), and the negatives alias mismatch, paid nonzero for
the exact free alias, active key / non-terminal, missing or mismatched output,
and idempotence. Terminal admission is asserted distinct from semantic or
product quality. Local deterministic fixture only; no live runtime, no network.
"""

from __future__ import annotations

import unittest
from copy import deepcopy

from delayed_settlement_receipt_regression import (
    B129_ORIGINAL,
    B129_SETTLEMENT,
    B140_ORIGINAL,
    B140_SETTLEMENT,
    PRODUCT_QUALITY_NOT_ASSESSED,
    TERMINAL_ADMITTED_VERDICT,
    SettlementLedger,
    SettlementRefusal,
    build_fixture_ledger,
)


class PinnedEvidenceTest(unittest.TestCase):
    def test_pinned_b129_b140_observation_values(self):
        self.assertEqual(
            B129_ORIGINAL["reported_sha256"],
            "cd0caf3f6464773ae26f1afc7b442a57701db43857860629297956f60b8a714b")
        self.assertEqual(
            B129_ORIGINAL["raw_sha256"],
            "825bf631fbc947e67d6497ba16c4ff0a036b80677bf76d8a13ab3da29eec04fe")
        self.assertEqual(B129_ORIGINAL["observed_status"], "USAGE_OR_ALIAS_UNKNOWN")
        self.assertEqual(B129_ORIGINAL["http_posts"], 1)
        self.assertEqual(B129_ORIGINAL["initial_rows"], 0)
        self.assertEqual(B129_ORIGINAL["key_state_at_observation"], "revoked")
        self.assertEqual(B129_ORIGINAL["worker_seconds"], 27.789183)
        self.assertEqual(
            B129_SETTLEMENT["output_sha256"],
            "698b4e2b6b18e20c6cdb52e8375de5f5b3cb92d5f1d048a9d7c2fba592dfb861")
        self.assertEqual(
            (B129_SETTLEMENT["cost_usd"], B129_SETTLEMENT["input_tokens"],
             B129_SETTLEMENT["output_tokens"], B129_SETTLEMENT["reasoning_tokens"],
             B129_SETTLEMENT["provider_span_seconds"]),
            (0.0, 4955, 3425, 2888, 26.556))
        self.assertEqual(B129_SETTLEMENT["model_alias"], "Qwenfree")
        self.assertEqual(
            B140_SETTLEMENT["output_sha256"],
            "e1baa812f3d58c8ac17a1c622f84d93f11f7d07f3b7cc963338393af18244135")
        self.assertEqual((B140_ORIGINAL["cost_usd"], B140_SETTLEMENT["cost_usd"]), (0.0, 0.0))
        self.assertEqual(B140_SETTLEMENT["model_alias"], "Qwenfree")


class NominalAppendTest(unittest.TestCase):
    def setUp(self):
        self.ledger = build_fixture_ledger()
        self.assertEqual(len(self.ledger), 2)
        self.originals_before = [self.ledger.original_digest("b129-original"),
                                 self.ledger.original_digest("b140-final-1")]
        self.head_before = self.ledger.head_digest

    def test_b129_terminal_exact_zero_cost_late_record(self):
        result = self.ledger.record_delayed_settlement(deepcopy(B129_SETTLEMENT))
        self.assertEqual(result["status"], "APPENDED")
        self.assertEqual(result["verdict"], TERMINAL_ADMITTED_VERDICT)
        self.assertIs(result["terminal_recorded"], True)
        self.assertIs(result["replay_performed"], False)
        self.assertIs(result["replay_scheduled"], False)
        self.assertEqual(len(self.ledger), 3)
        self.ledger.verify_chain()

    def test_b140_terminal_exact_zero_cost_late_record(self):
        result = self.ledger.record_delayed_settlement(deepcopy(B140_SETTLEMENT))
        self.assertEqual(result["status"], "APPENDED")
        self.assertEqual(result["verdict"], TERMINAL_ADMITTED_VERDICT)
        self.ledger.verify_chain()

    def test_original_receipt_immutable_after_settlement(self):
        self.ledger.record_delayed_settlement(deepcopy(B129_SETTLEMENT))
        self.assertEqual([self.ledger.original_digest("b129-original"),
                          self.ledger.original_digest("b140-final-1")],
                         self.originals_before)
        self.assertNotEqual(self.ledger.head_digest, self.head_before)
        original = self.ledger.original_receipt("b129-original")
        self.assertEqual(original["observed_status"], "USAGE_OR_ALIAS_UNKNOWN")
        with self.assertRaises(TypeError):
            original["observed_status"] = "success"
        with self.assertRaisesRegex(SettlementRefusal, "ORIGINAL_IMMUTABLE"):
            self.ledger.record_delayed_settlement(
                {**deepcopy(B129_SETTLEMENT), "amend_original": True})
        self.ledger.verify_chain()


class NegativeAdmissionTest(unittest.TestCase):
    def setUp(self):
        self.ledger = build_fixture_ledger()
        self.head = self.ledger.head_digest
        self.size = len(self.ledger)

    def refuse(self, candidate, reason):
        with self.assertRaisesRegex(SettlementRefusal, reason):
            self.ledger.record_delayed_settlement(candidate)
        self.assertEqual(self.ledger.head_digest, self.head)
        self.assertEqual(len(self.ledger), self.size)

    def test_alias_mismatch_refused(self):
        self.refuse({**deepcopy(B129_SETTLEMENT), "model_alias": "qwen-free"}, "ALIAS_MISMATCH")
        self.refuse({**deepcopy(B129_SETTLEMENT), "model_alias": "QwenFree"}, "ALIAS_MISMATCH")

    def test_paid_nonzero_for_exact_free_refused(self):
        self.refuse({**deepcopy(B129_SETTLEMENT), "cost_usd": 0.000001}, "PAID_NONZERO_FOR_FREE")

    def test_active_key_refused(self):
        self.refuse({**deepcopy(B129_SETTLEMENT), "key_state": "active"}, "ACTIVE_KEY")

    def test_nonterminal_refused(self):
        self.refuse({**deepcopy(B129_SETTLEMENT), "terminal_status": "in_progress"}, "NON_TERMINAL")

    def test_missing_output_refused(self):
        self.refuse({**deepcopy(B129_SETTLEMENT), "output_sha256": ""}, "MISSING_OUTPUT")

    def test_mismatched_output_refused(self):
        self.refuse({**deepcopy(B129_SETTLEMENT), "output_sha256": "0" * 64}, "OUTPUT_MISMATCH")

    def test_replay_request_refused(self):
        self.refuse({**deepcopy(B129_SETTLEMENT), "replay_requested": True}, "REPLAY_NOT_ADMITTED")

    def test_unknown_original_refused(self):
        self.refuse({**deepcopy(B129_SETTLEMENT), "original_receipt_id": "b999-ghost"},
                    "UNKNOWN_ORIGINAL")

    def test_malformed_records_refused(self):
        base = deepcopy(B129_SETTLEMENT)
        self.refuse({**base, "unexpected": 1}, "MALFORMED_RECORD")
        self.refuse({k: v for k, v in base.items() if k != "cost_usd"}, "MALFORMED_RECORD")
        self.refuse({**base, "cost_usd": -1.0}, "MALFORMED_RECORD")
        self.refuse({**base, "cost_usd": float("nan")}, "MALFORMED_RECORD")
        self.refuse({**base, "cost_usd": True}, "MALFORMED_RECORD")
        self.refuse({**base, "input_tokens": -5}, "MALFORMED_RECORD")
        self.refuse("not-a-mapping", "MALFORMED_RECORD")

    def test_no_replay_or_retry_api_exists(self):
        for name in dir(self.ledger):
            token = name.lower()
            self.assertNotIn("replay", token, name)
            self.assertNotIn("retry", token, name)
            self.assertFalse(token.startswith("delete") or token.startswith("remove"), name)
            self.assertNotIn("update", token, name)
            self.assertNotIn("amend", token, name)


class IdempotenceTest(unittest.TestCase):
    def setUp(self):
        self.ledger = build_fixture_ledger()

    def test_identical_resubmission_appends_nothing(self):
        first = self.ledger.record_delayed_settlement(deepcopy(B129_SETTLEMENT))
        head, size = self.ledger.head_digest, len(self.ledger)
        second = self.ledger.record_delayed_settlement(deepcopy(B129_SETTLEMENT))
        self.assertEqual(second["status"], "NO_CHANGE_REQUIRED")
        self.assertEqual(second["settlement_id"], first["settlement_id"])
        self.assertEqual(self.ledger.head_digest, head)
        self.assertEqual(len(self.ledger), size)
        self.ledger.verify_chain()

    def test_conflicting_second_settlement_refused(self):
        self.ledger.record_delayed_settlement(deepcopy(B140_SETTLEMENT))
        head, size = self.ledger.head_digest, len(self.ledger)
        with self.assertRaisesRegex(SettlementRefusal, "CONFLICTING_AMENDMENT"):
            self.ledger.record_delayed_settlement({**deepcopy(B140_SETTLEMENT), "input_tokens": 7})
        self.assertEqual(self.ledger.head_digest, head)
        self.assertEqual(len(self.ledger), size)


class TerminalVersusQualityTest(unittest.TestCase):
    def test_terminal_admission_is_not_product_quality(self):
        ledger = build_fixture_ledger()
        result = ledger.record_delayed_settlement(deepcopy(B129_SETTLEMENT))
        self.assertEqual(result["verdict"], "PROPOSAL_ONLY_OBSERVED")
        self.assertEqual(result["product_quality"], PRODUCT_QUALITY_NOT_ASSESSED)
        stored = ledger.settlement_for("b129-original")
        self.assertEqual(stored["verdict"], "PROPOSAL_ONLY_OBSERVED")
        self.assertEqual(stored["product_quality"], PRODUCT_QUALITY_NOT_ASSESSED)
        self.assertIs(stored["replay_performed"], False)
        # The late terminal record does not retroactively qualify the original.
        self.assertEqual(ledger.original_receipt("b129-original")["observed_status"],
                         "USAGE_OR_ALIAS_UNKNOWN")


class DeterminismTest(unittest.TestCase):
    def full_sequence(self, ledger, with_refusals=False):
        if with_refusals:
            for bad in ({"**": 0},
                        {**deepcopy(B129_SETTLEMENT), "model_alias": "other"},
                        {**deepcopy(B140_SETTLEMENT), "cost_usd": 0.5}):
                try:
                    ledger.record_delayed_settlement(bad)
                except SettlementRefusal:
                    pass
        ledger.record_delayed_settlement(deepcopy(B129_SETTLEMENT))
        ledger.record_delayed_settlement(deepcopy(B140_SETTLEMENT))
        return ledger.head_digest

    def test_same_sequence_same_digest_and_refusals_do_not_advance(self):
        first = self.full_sequence(build_fixture_ledger())
        second = self.full_sequence(build_fixture_ledger(), with_refusals=True)
        self.assertEqual(first, second)

    def test_append_order_changes_digest(self):
        ordered = SettlementLedger()
        ordered.register_original(B140_ORIGINAL)
        ordered.register_original(B129_ORIGINAL)
        self.assertNotEqual(ordered.head_digest, build_fixture_ledger().head_digest)

    def test_tampered_chain_detected(self):
        ledger = build_fixture_ledger()
        ledger.record_delayed_settlement(deepcopy(B129_SETTLEMENT))
        entries = ledger.export_entries()
        entries[0]["record"]["cost_usd"] = 99.0
        with self.assertRaisesRegex(SettlementRefusal, "LEDGER_TAMPERED"):
            SettlementLedger.verify_entries(entries)
        moved = ledger.export_entries()[::-1]
        with self.assertRaisesRegex(SettlementRefusal, "LEDGER_TAMPERED"):
            SettlementLedger.verify_entries(moved)


if __name__ == "__main__":
    unittest.main()
