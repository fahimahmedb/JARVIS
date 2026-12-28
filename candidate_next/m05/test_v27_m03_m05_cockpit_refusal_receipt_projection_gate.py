import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_m03_m05_cockpit_refusal_receipt_projection_gate import (
    CockpitConversationState,
    RefusalReceipt,
    project_receipt,
    send_turn,
)


class TestRefusalProjection(unittest.TestCase):
    def test_nominal_refusal_clears_spinner_and_blocks_retry(self):
        state = send_turn(
            CockpitConversationState(),
            "turn-1",
            lambda tid: {"turn_id": tid, "kind": "refusal", "issued_at": 1000, "reason": "policy"},
            now=1001,
        )
        self.assertFalse(state.spinner_active)
        self.assertIsNone(state.active_turn_id)
        self.assertTrue(state.retry_blocked)
        self.assertEqual(state.last_receipt["kind"], "refusal")

    def test_measured_regression_no_optimistic_active_state_after_refusal(self):
        seen = []

        def m03(tid):
            seen.append(tid)
            return RefusalReceipt(turn_id=tid, kind="refusal", issued_at=10.0, reason="blocked")

        state = send_turn(CockpitConversationState(), "t-reg", m03, now=10.5)
        self.assertEqual(seen, ["t-reg"])
        self.assertFalse(state.spinner_active)
        self.assertIsNone(state.active_turn_id)
        self.assertTrue(state.retry_blocked)

    def test_success_clears_spinner_but_does_not_clear_valid_active_turn(self):
        initial = CockpitConversationState(active_turn_id="turn-ok", spinner_active=True)
        state = project_receipt(
            initial,
            {"turn_id": "turn-ok", "kind": "success", "issued_at": 50, "reason": ""},
            expected_turn_id="turn-ok",
            now=51,
        )
        self.assertFalse(state.spinner_active)
        self.assertEqual(state.active_turn_id, "turn-ok")
        self.assertFalse(state.retry_blocked)

    def test_missing_receipt_clears_active_state_and_blocks_retry(self):
        state = send_turn(CockpitConversationState(), "turn-missing", lambda tid: None, now=20)
        self.assertFalse(state.spinner_active)
        self.assertIsNone(state.active_turn_id)
        self.assertTrue(state.retry_blocked)
        self.assertIsNone(state.last_receipt)

    def test_stale_refusal_receipt_clears_active_state_and_blocks_retry(self):
        state = project_receipt(
            CockpitConversationState(active_turn_id="a", spinner_active=True),
            {"turn_id": "a", "kind": "refusal", "issued_at": 1, "reason": "old"},
            expected_turn_id="a",
            now=400,
            ttl=300,
        )
        self.assertFalse(state.spinner_active)
        self.assertIsNone(state.active_turn_id)
        self.assertTrue(state.retry_blocked)

    def test_boundary_age_equal_ttl_is_fresh(self):
        state = project_receipt(
            CockpitConversationState(active_turn_id="a", spinner_active=True),
            {"turn_id": "a", "kind": "refusal", "issued_at": 100, "reason": "edge"},
            expected_turn_id="a",
            now=400,
            ttl=300,
        )
        self.assertTrue(state.retry_blocked)
        self.assertEqual(state.last_receipt["kind"], "refusal")

    def test_age_over_ttl_is_stale_and_blocks(self):
        state = project_receipt(
            CockpitConversationState(active_turn_id="a", spinner_active=True),
            {"turn_id": "a", "kind": "success", "issued_at": 100, "reason": ""},
            expected_turn_id="a",
            now=400.001,
            ttl=300,
        )
        self.assertTrue(state.retry_blocked)
        self.assertIsNone(state.active_turn_id)

    def test_mismatched_turn_id_does_not_project_success(self):
        state = project_receipt(
            CockpitConversationState(active_turn_id="a", spinner_active=True),
            {"turn_id": "other", "kind": "success", "issued_at": 10, "reason": ""},
            expected_turn_id="a",
            now=11,
        )
        self.assertTrue(state.retry_blocked)
        self.assertIsNone(state.active_turn_id)

    def test_retry_blocked_prevents_m03_call(self):
        calls = []
        state = send_turn(
            CockpitConversationState(retry_blocked=True),
            "blocked-turn",
            lambda tid: calls.append(tid),
            now=5,
        )
        self.assertEqual(calls, [])
        self.assertTrue(state.retry_blocked)

    def test_adversarial_invalid_timestamps_and_kind_block_retry(self):
        for receipt in (
            {"turn_id": "a", "kind": "refusal", "issued_at": True},
            {"turn_id": "a", "kind": "refusal", "issued_at": "10"},
            {"turn_id": "a", "kind": "unknown", "issued_at": 10},
            {"turn_id": "", "kind": "refusal", "issued_at": 10},
        ):
            state = project_receipt(
                CockpitConversationState(active_turn_id="a", spinner_active=True),
                receipt,
                expected_turn_id="a",
                now=11,
            )
            self.assertTrue(state.retry_blocked, receipt)
            self.assertIsNone(state.active_turn_id)
            self.assertFalse(state.spinner_active)


if __name__ == "__main__":
    unittest.main()
