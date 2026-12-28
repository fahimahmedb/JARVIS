"""Unittest suite for the V27-M05 mobile switch-control reconnect gate.

Pure local DEV tests, stdlib only. No network, no subprocess, no production
mutation. Covers nominal resume, idempotent replay, active-scan refusal,
malformed/stale argument rejection with no state mutation, and failed
resume rollback restoring the prior focus.

Zero skipped tests.
"""

import copy
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_m05_mobile_switch_scan_reconnect_resume_gate import (
    MobileSwitchScanReconnectGate,
    ReconnectFailed,
    ReconnectRejected,
    ScanError,
)

CONTROLS = ["bt-volume", "bt-mute", "bt-power"]


def make_gate(hook=None):
    return MobileSwitchScanReconnectGate(list(CONTROLS), resume_hook=hook)


def scanning_gate_to(focus=1, activate=True):
    """Gate in scanning state with focus moved to ``focus`` and activated."""
    gate = make_gate()
    gate.start_scan()
    for _ in range(focus + 1):
        gate.step()
    if activate:
        gate.activate()
    return gate


class TestConstructionAndScanNominal(unittest.TestCase):
    def test_fresh_gate_is_idle_at_epoch_zero(self):
        gate = make_gate()
        self.assertEqual(gate.state, MobileSwitchScanReconnectGate.IDLE)
        self.assertEqual(gate.scan_epoch, 0)
        self.assertEqual(gate.focus_index, -1)
        self.assertIsNone(gate.focus_control)
        self.assertEqual(gate.controls, tuple(CONTROLS))

    def test_start_scan_opens_epoch_and_disconnect_preserves_it(self):
        gate = make_gate()
        self.assertEqual(gate.start_scan(), 1)
        self.assertEqual(gate.state, MobileSwitchScanReconnectGate.SCANNING)
        gate.step()
        info = gate.disconnect()
        self.assertEqual(info, {"scan_epoch": 1, "focus_index": 0})
        self.assertEqual(gate.state, MobileSwitchScanReconnectGate.DISCONNECTED)
        self.assertEqual(gate.scan_epoch, 1)
        self.assertEqual(gate.focus_index, 0)

    def test_step_focus_moves_and_wraps_around(self):
        gate = make_gate()
        gate.start_scan()
        seen = [gate.step() for _ in range(len(CONTROLS) + 2)]
        self.assertEqual(seen[:3], list(CONTROLS))
        self.assertEqual(seen[3:], ["bt-volume", "bt-mute"])
        self.assertEqual(gate.focus_index, 1)

    def test_activate_records_one_activation_and_one_confirm(self):
        gate = make_gate()
        gate.start_scan()
        gate.step()
        receipt = gate.activate()
        self.assertEqual(receipt["control"], "bt-volume")
        self.assertFalse(receipt["duplicate"])
        self.assertEqual(gate.activation_count, 1)
        self.assertEqual(gate.confirm_count, 1)
        confirm = gate.confirm_history()[0]
        self.assertEqual(confirm["event"], "confirm")
        self.assertEqual(confirm["scan_epoch"], 1)
        self.assertEqual(confirm["focus_index"], 0)

    def test_end_scan_returns_to_idle_and_next_scan_gets_new_epoch(self):
        gate = scanning_gate_to(focus=2, activate=False)
        gate.end_scan()
        self.assertEqual(gate.state, MobileSwitchScanReconnectGate.IDLE)
        self.assertEqual(gate.start_scan(), 2)
        self.assertEqual(gate.scan_epoch, 2)

    def test_illegal_transitions_raise_scan_error(self):
        gate = make_gate()
        for bad_call in (gate.step, gate.activate, gate.disconnect, gate.end_scan):
            with self.assertRaises(ScanError):
                bad_call()
        gate.start_scan()
        with self.assertRaises(ScanError):
            gate.start_scan()
        gate.end_scan()
        with self.assertRaises(ScanError):
            gate.end_scan()
        with self.assertRaises(ScanError):
            gate.reconnect(1, 0)

    def test_activate_before_any_step_is_rejected(self):
        gate = make_gate()
        gate.start_scan()
        with self.assertRaises(ScanError):
            gate.activate()
        self.assertEqual(gate.activation_count, 0)
        self.assertEqual(gate.confirm_count, 0)

    def test_constructor_rejects_bad_control_lists(self):
        for bad in ([], (), [""], [1, 2], ["a", "a"], "abc"):
            with self.assertRaises(ValueError):
                MobileSwitchScanReconnectGate(bad)
        with self.assertRaises(ValueError):
            MobileSwitchScanReconnectGate(["a"], resume_hook="not-callable")


class TestResumeAfterReconnect(unittest.TestCase):
    def test_reconnect_receipt_records_epoch_and_focus_index(self):
        gate = scanning_gate_to(focus=2, activate=False)
        gate.disconnect()
        receipt = gate.reconnect(1, 2)
        self.assertEqual(receipt["scan_epoch"], 1)
        self.assertEqual(receipt["focus_index"], 2)
        self.assertEqual(receipt["control"], "bt-power")
        self.assertEqual(receipt["status"], "resumed")
        self.assertEqual(receipt["receipt_id"], "reconnect-1-2")

    def test_resume_lands_on_prior_focus_without_double_activation(self):
        gate = scanning_gate_to(focus=1, activate=True)
        prior = gate.focus_index
        gate.disconnect()
        receipt = gate.reconnect(gate.scan_epoch, prior)
        # Resumed at the prior focus: activation/confirm unchanged by resume.
        self.assertEqual(receipt["focus_index"], prior)
        self.assertEqual(gate.focus_index, prior)
        self.assertEqual(gate.focus_control, "bt-mute")
        self.assertEqual(gate.activation_history(), ["bt-mute"])
        self.assertEqual(gate.activation_count, 1)
        self.assertEqual(gate.confirm_count, 1)
        # Re-activating the resumed focus is absorbed as a duplicate.
        again = gate.activate()
        self.assertTrue(again["duplicate"])
        self.assertEqual(gate.activation_count, 1)
        self.assertEqual(gate.confirm_count, 1)
        # The scan continues from the prior focus.
        self.assertEqual(gate.step(), "bt-power")
        self.assertEqual(gate.state, MobileSwitchScanReconnectGate.SCANNING)

    def test_single_control_scan_wraps_without_second_activation(self):
        gate = MobileSwitchScanReconnectGate(["only"])
        gate.start_scan()
        gate.step()
        first = gate.activate()
        gate.step()
        second = gate.activate()
        self.assertFalse(first["duplicate"])
        self.assertTrue(second["duplicate"])
        self.assertEqual(gate.activation_count, 1)
        self.assertEqual(gate.confirm_count, 1)

    def test_disconnect_requires_active_scan(self):
        gate = make_gate()
        with self.assertRaises(ScanError):
            gate.disconnect()
        gate.start_scan()
        gate.disconnect()
        with self.assertRaises(ScanError):
            gate.disconnect()


class TestReplayIdempotency(unittest.TestCase):
    def test_replay_returns_identical_receipt_and_adds_nothing(self):
        gate = scanning_gate_to(focus=1, activate=True)
        gate.disconnect()
        first = gate.reconnect(1, 1)
        second = gate.reconnect(1, 1)
        third = gate.reconnect(1, 1)
        self.assertEqual(first, second)
        self.assertEqual(second, third)
        self.assertEqual(gate.receipt_count, 1)
        self.assertEqual(gate.replay_count(1, 1), 3)
        self.assertEqual(gate.activation_count, 1)
        self.assertEqual(gate.confirm_count, 1)
        self.assertEqual(gate.scan_epoch, 1)
        self.assertEqual(gate.focus_index, 1)

    def test_replay_after_resume_does_not_reactivate_or_reconfirm(self):
        gate = scanning_gate_to(focus=0, activate=True)
        gate.disconnect()
        gate.reconnect(1, 0)
        before = gate.snapshot()
        gate.reconnect(1, 0)
        after = gate.snapshot()
        self.assertEqual(before["activations"], after["activations"])
        self.assertEqual(before["confirms"], after["confirms"])
        self.assertEqual(before["receipts"], after["receipts"])
        self.assertEqual(after["activations"], ["bt-volume"])
        self.assertEqual(after["confirms"][0]["event"], "confirm")
        # Only the replay counter changes on a replay.
        self.assertEqual(after["replay_counts"], {(1, 0): 2})
        self.assertEqual(before["replay_counts"], {(1, 0): 1})

    def test_receipts_expose_all_reconnect_events_once(self):
        gate = scanning_gate_to(focus=0, activate=False)
        gate.disconnect()
        gate.reconnect(1, 0)
        gate.reconnect(1, 0)
        receipts = gate.receipts()
        self.assertEqual(len(receipts), 1)
        self.assertEqual(receipts[0]["scan_epoch"], 1)


class TestReconnectDuringActiveScan(unittest.TestCase):
    def test_reconnect_while_scanning_is_refused_without_activation(self):
        gate = scanning_gate_to(focus=1, activate=True)
        before = gate.snapshot()
        with self.assertRaises(ReconnectRejected) as ctx:
            gate.reconnect(1, 1)
        self.assertIn("active", str(ctx.exception))
        after = gate.snapshot()
        self.assertEqual(before, after)
        self.assertEqual(gate.activation_count, 1)
        self.assertEqual(gate.confirm_count, 1)
        self.assertEqual(gate.receipt_count, 0)
        self.assertEqual(gate.state, MobileSwitchScanReconnectGate.SCANNING)

    def test_reconnect_on_unscanned_focus_does_not_emit_confirm(self):
        gate = make_gate()
        gate.start_scan()
        before = gate.snapshot()
        with self.assertRaises(ReconnectRejected):
            gate.reconnect(1, 0)
        self.assertEqual(gate.snapshot(), before)
        self.assertEqual(gate.confirm_count, 0)
        self.assertEqual(gate.activation_count, 0)

    def test_reconnect_after_end_scan_is_refused_outside_disconnected(self):
        gate = scanning_gate_to(focus=1, activate=False)
        gate.end_scan()
        with self.assertRaises(ReconnectRejected) as ctx:
            gate.reconnect(1, 1)
        self.assertIn("outside a disconnected scan", str(ctx.exception))
        self.assertEqual(gate.receipt_count, 0)
        self.assertEqual(gate.state, MobileSwitchScanReconnectGate.IDLE)


class TestMalformedAndStaleArguments(unittest.TestCase):
    def _assert_reject_no_mutation(self, gate, epoch, focus, needle):
        before = gate.snapshot()
        with self.assertRaises(ReconnectRejected) as ctx:
            gate.reconnect(epoch, focus)
        self.assertIn(needle, str(ctx.exception))
        self.assertEqual(gate.snapshot(), before)

    def test_malformed_scan_epoch_is_rejected_without_mutation(self):
        hook_calls = []

        def hook(g):
            hook_calls.append(True)

        gate = MobileSwitchScanReconnectGate(list(CONTROLS), resume_hook=hook)
        gate.start_scan()
        gate.step()
        gate.disconnect()
        for bad in (None, True, False, 0, -1, "1", 1.0, [1], {}):
            self._assert_reject_no_mutation(gate, bad, 0, "scan epoch")
        self.assertEqual(hook_calls, [])
        # The untouched gate can still reconnect normally.
        self.assertEqual(gate.reconnect(1, 0)["status"], "resumed")
        self.assertEqual(hook_calls, [True])
        self.assertEqual(gate.receipt_count, 1)

    def test_unknown_future_and_stale_past_epoch_are_rejected(self):
        gate = scanning_gate_to(focus=0, activate=False)
        gate.end_scan()
        gate.start_scan()  # epoch 2
        gate.step()
        gate.disconnect()
        self._assert_reject_no_mutation(gate, 3, 0, "unknown scan epoch")
        self._assert_reject_no_mutation(gate, 1, 0, "stale scan epoch")
        self.assertEqual(gate.scan_epoch, 2)

    def test_malformed_focus_index_is_rejected_without_mutation(self):
        gate = scanning_gate_to(focus=1, activate=True)
        gate.disconnect()
        for bad in (None, True, False, -1, 3, 99, "1", 1.0, ()):
            self._assert_reject_no_mutation(gate, 1, bad, "focus index")

    def test_stale_focus_index_is_rejected_without_mutation(self):
        gate = scanning_gate_to(focus=2, activate=True)
        gate.disconnect()
        self.assertEqual(gate.focus_index, 2)
        for stale in (0, 1):
            self._assert_reject_no_mutation(gate, 1, stale, "stale focus index")
        self.assertEqual(gate.focus_index, 2)
        self.assertEqual(gate.activation_count, 1)
        self.assertEqual(gate.confirm_count, 1)
        self.assertEqual(gate.receipt_count, 0)
        # The valid focus still reconnects afterwards.
        self.assertEqual(gate.reconnect(1, 2)["focus_index"], 2)


class TestFailedResumeRollback(unittest.TestCase):
    def test_failed_resume_hook_restores_prior_focus(self):
        calls = []

        def hook(g):
            calls.append(True)
            if len(calls) == 1:
                g._focus = 99
                raise RuntimeError("link lost during resume")

        gate = MobileSwitchScanReconnectGate(list(CONTROLS), resume_hook=hook)
        gate.start_scan()
        gate.step()
        gate.step()
        gate.step()
        gate.disconnect()
        with self.assertRaises(ReconnectFailed) as ctx:
            gate.reconnect(1, 2)
        self.assertIn("rolled back", str(ctx.exception))
        self.assertEqual(gate.state, MobileSwitchScanReconnectGate.DISCONNECTED)
        self.assertEqual(gate.focus_index, 2)
        self.assertEqual(gate.focus_control, "bt-power")
        self.assertEqual(gate.scan_epoch, 1)
        self.assertEqual(gate.receipt_count, 0)
        # The rollback left the gate usable: a retry succeeds.
        receipt = gate.reconnect(1, 2)
        self.assertEqual(receipt["status"], "resumed")
        self.assertEqual(gate.focus_index, 2)
        self.assertEqual(gate.state, MobileSwitchScanReconnectGate.SCANNING)
        self.assertEqual(gate.activation_count, 0)
        self.assertEqual(gate.confirm_count, 0)

    def test_resume_hook_mutation_without_exception_is_rolled_back(self):
        def hook(g):
            g._focus = 99

        gate = MobileSwitchScanReconnectGate(list(CONTROLS), resume_hook=hook)
        gate.start_scan()
        gate.step()
        gate.disconnect()
        with self.assertRaises(ReconnectFailed):
            gate.reconnect(1, 0)
        self.assertEqual(gate.focus_index, 0)
        self.assertEqual(gate.focus_control, "bt-volume")
        self.assertEqual(gate.state, MobileSwitchScanReconnectGate.DISCONNECTED)
        self.assertEqual(gate.receipt_count, 0)
        self.assertEqual(gate.replay_count(1, 0), 0)

    def test_rejected_reconnect_never_calls_resume_hook(self):
        calls = []

        def hook(g):
            calls.append(True)

        gate = MobileSwitchScanReconnectGate(list(CONTROLS), resume_hook=hook)
        gate.start_scan()
        gate.step()
        gate.disconnect()
        for epoch, focus in ((0, 0), ("1", 0), (1, -1), (1, 9), (1, 1)):
            with self.assertRaises(ReconnectRejected):
                gate.reconnect(epoch, focus)
        self.assertEqual(calls, [])
        self.assertEqual(gate.focus_index, 0)
        self.assertEqual(gate.receipt_count, 0)
        # The hook only runs for a fully valid, unanswered reconnect.
        self.assertEqual(gate.reconnect(1, 0)["status"], "resumed")
        self.assertEqual(calls, [True])

    def test_rejection_leaves_every_observable_field_identical(self):
        gate = scanning_gate_to(focus=1, activate=True)
        gate.disconnect()
        before = gate.snapshot()
        with self.assertRaises(ReconnectRejected):
            gate.reconnect("bad-epoch", 1)
        after = gate.snapshot()
        self.assertEqual(after, before)
        self.assertEqual(after["state"], MobileSwitchScanReconnectGate.DISCONNECTED)
        self.assertEqual(after["focus_index"], 1)
        self.assertEqual(after["receipts"], [])
        self.assertEqual(after["replay_counts"], {})
        self.assertEqual(after["activated_keys"], [(1, 1)])
        self.assertEqual(after["confirms"], copy.deepcopy(gate.confirm_history()))
        self.assertEqual(after["activations"], ["bt-mute"])


if __name__ == "__main__":
    unittest.main()
