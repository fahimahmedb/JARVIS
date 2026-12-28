"""Tests for M05 VoiceConfirmDisambigGate."""

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_m05_m06_voice_confirm_disambig_gate import (
    ConfirmDispatchError,
    GateState,
    VoiceConfirmDisambigGate,
)


class TestNominalDisambiguation(unittest.TestCase):
    def setUp(self):
        self.gate = VoiceConfirmDisambigGate()
        self.gate.add_pending("a1", "Send email")
        self.gate.add_pending("a2", "Make call")

    def test_ambiguous_confirm_enters_disambiguation(self):
        r = self.gate.receive("confirm")
        self.assertEqual(self.gate.state, GateState.DISAMBIGUATING)
        self.assertEqual(r.focus_index, 0)
        self.assertIn("Send email", r.prompt)
        self.assertEqual(len(self.gate.pending), 2)

    def test_cancel_during_disambiguation_keeps_both_pending(self):
        self.gate.receive("confirm")
        r = self.gate.receive("cancel")
        self.assertEqual(self.gate.state, GateState.IDLE)
        self.assertEqual(len(self.gate.pending), 2)
        self.assertEqual(r.dispatched, [])

    def test_select_second_dispatches_once(self):
        self.gate.receive("confirm")
        r = self.gate.receive("confirm_2")
        self.assertEqual(len(r.dispatched), 1)
        self.assertEqual(r.dispatched[0].action_id, "a2")
        self.assertEqual(self.gate.total_dispatches, 1)

    def test_handle_voice_command_is_alias(self):
        self.gate.handle_voice_command("confirm")
        self.assertEqual(self.gate.state, GateState.DISAMBIGUATING)

    def test_dispatch_fn_called(self):
        called = []
        gate = VoiceConfirmDisambigGate(dispatch_fn=lambda a: called.append(a.action_id))
        gate.add_pending("z", "Z")
        gate.receive("confirm")
        self.assertEqual(called, ["z"])


class TestBoundaryConditions(unittest.TestCase):
    def test_single_pending_confirms_immediately(self):
        gate = VoiceConfirmDisambigGate()
        gate.add_pending("x", "Only")
        r = gate.receive("confirm")
        self.assertEqual(len(r.dispatched), 1)
        self.assertEqual(gate.state, GateState.IDLE)

    def test_confirm_no_pending_noop(self):
        gate = VoiceConfirmDisambigGate()
        r = gate.receive("confirm")
        self.assertEqual(r.dispatched, [])

    def test_focus_stable_repeated_confirm(self):
        gate = VoiceConfirmDisambigGate()
        gate.add_pending("b1", "First")
        gate.add_pending("b2", "Second")
        r1 = gate.receive("confirm")
        r2 = gate.receive("confirm")
        self.assertEqual(r1.focus_index, r2.focus_index)


class TestNegativeCases(unittest.TestCase):
    def test_ambiguous_confirm_does_not_dispatch(self):
        gate = VoiceConfirmDisambigGate()
        gate.add_pending("n1", "A")
        gate.add_pending("n2", "B")
        r = gate.receive("confirm")
        self.assertEqual(r.dispatched, [])
        self.assertEqual(gate.total_dispatches, 0)

    def test_timeout_cancels_only_focused(self):
        gate = VoiceConfirmDisambigGate()
        gate.add_pending("t1", "Alpha")
        gate.add_pending("t2", "Beta")
        gate.receive("confirm")
        r = gate.receive("timeout")
        self.assertEqual(len(r.cancelled), 1)
        self.assertEqual(r.cancelled[0].action_id, "t1")
        self.assertEqual(gate.total_dispatches, 0)
        self.assertEqual(len(gate.pending), 1)
        self.assertEqual(gate.pending[0].action_id, "t2")

    def test_focused_confirm_n_uses_absolute_indices(self):
        gate = VoiceConfirmDisambigGate()
        gate.add_pending("f1", "One")
        gate.add_pending("f2", "Two")
        gate.add_pending("f3", "Three")
        gate.receive("confirm")
        gate.receive("confirm_1")
        gate.receive("confirm_2")
        self.assertEqual(gate.total_dispatches, 2)
        self.assertEqual(len(gate.pending), 1)

    def test_duplicate_dispatch_raises(self):
        gate = VoiceConfirmDisambigGate()
        gate.add_pending("d1", "Dup")
        gate.add_pending("d2", "Dup2")
        gate.receive("confirm")
        gate.receive("confirm_1")
        with self.assertRaises(ConfirmDispatchError):
            gate.receive("confirm_1")

    def test_zero_duplicate_dispatches_after_full_cycle(self):
        gate = VoiceConfirmDisambigGate()
        gate.add_pending("r1", "R1")
        gate.add_pending("r2", "R2")
        gate.add_pending("r3", "R3")
        gate.receive("confirm")
        gate.receive("confirm_1")
        gate.receive("confirm_2")
        gate.receive("confirm_3")
        self.assertEqual(gate.total_dispatches, 3)
        self.assertEqual(len(gate.pending), 0)
