"""Integration tests wiring gate into real M03 TurnStore + ConversationState."""
import sys, pathlib, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from v27_m03_m04_scoped_tool_truncated_result_resume_gate import (
    GateRefusal, ToolResultStream, ResumeGate, TERMINAL_MARKER,
    REASON_TRUNCATED, REASON_STALE_LEASE, REASON_COMMITTED, REASON_NO_TERMINAL,
)
from v27_m03_conversation_turn_crash_idempotent_rollback import (
    TurnRefusal, TurnStore, ConversationState, SimulatedCrash,
)

def _stream(key='a'*32, epoch=1, chunks=None):
    s = ToolResultStream('search', key, epoch)
    for c in (chunks or []):
        s.append_chunk(c)
    return s

class TestGateIntegration(unittest.TestCase):
    def setUp(self):
        self.store = TurnStore()
        self.state = ConversationState()
        self.gate = ResumeGate(self.store, self.state)

    def test_commit_mutates_state(self):
        s = _stream(chunks=['{"v":1}', TERMINAL_MARKER])
        s.finalize()
        self.gate.commit_stream(s)
        self.assertEqual(self.state.mutation_count, 1)
        self.assertIn('a'*32, self.state.effect_keys)
        self.assertIn('a'*32, self.store.success_receipts)

    def test_no_reexecution_across_restart(self):
        s = _stream(chunks=['{"v":1}', TERMINAL_MARKER])
        s.finalize()
        self.gate.commit_stream(s)
        snap = s.snapshot()
        gate2 = ResumeGate(self.store, ConversationState.from_snapshot(self.state.snapshot()))
        with self.assertRaises(GateRefusal) as ctx:
            gate2.resume_or_rollback(snap)
        self.assertEqual(ctx.exception.reason, REASON_COMMITTED)
        self.assertEqual(self.state.mutation_count, 1)

    def test_truncated_rejected_never_committed(self):
        s = _stream(key='b'*32, chunks=['{"partial":true}'])
        with self.assertRaises(GateRefusal):
            s.finalize()
        r = self.gate.resume_or_rollback(s.snapshot())
        self.assertEqual(r['action'], 'rollback')
        self.assertEqual(len(self.store.success_receipts), 0)
        self.assertEqual(self.state.mutation_count, 0)

    def test_stale_lease_replay(self):
        self.gate.acquire_lease('c'*32, 10, 'n1')
        with self.assertRaises(GateRefusal) as ctx:
            self.gate.commit_stream(_stream(key='c'*32, epoch=5, chunks=['{"x":1}', TERMINAL_MARKER]))
        self.assertEqual(ctx.exception.reason, REASON_STALE_LEASE)
        snap = _stream(key='c'*32, epoch=5).snapshot()
        with self.assertRaises(GateRefusal) as ctx2:
            self.gate.resume_or_rollback(snap)
        self.assertEqual(ctx2.exception.reason, REASON_STALE_LEASE)
        self.assertGreaterEqual(self.gate.replay_count, 1)

    def test_crash_after_effect_rollback(self):
        crash_state = ConversationState(crash_after_effect=True)
        gate_c = ResumeGate(self.store, crash_state)
        s = _stream(key='e'*32, chunks=['{"x":1}', TERMINAL_MARKER])
        s.finalize()
        with self.assertRaises(SimulatedCrash):
            gate_c.commit_stream(s)
        self.assertIn('e'*32, crash_state.effect_keys)
        self.assertEqual(len(self.store.success_receipts), 0)
        new_state = ConversationState.from_snapshot(crash_state.snapshot())
        gate_r = ResumeGate(self.store, new_state)
        with self.assertRaises(GateRefusal) as ctx:
            gate_r.resume_or_rollback(s.snapshot())
        self.assertEqual(ctx.exception.reason, REASON_COMMITTED)
        self.assertEqual(new_state.mutation_count, 1)

    def test_duplicate_effect_count_stays_one(self):
        s = _stream(key='d'*32, chunks=['{"v":1}', TERMINAL_MARKER])
        s.finalize()
        self.gate.commit_stream(s)
        snap = s.snapshot()
        for _ in range(3):
            try:
                self.gate.resume_or_rollback(snap)
            except GateRefusal:
                pass
        self.assertEqual(self.state.mutation_count, 1)
        self.assertEqual(len(self.store.success_receipts), 1)

    def test_gate_refusal_is_turn_refusal(self):
        self.assertTrue(issubclass(GateRefusal, TurnRefusal))
        with self.assertRaises(TurnRefusal):
            ToolResultStream('', 'x'*32, 0)

    def test_no_terminal_marker_rejected(self):
        s = _stream(key='f'*32, chunks=['{"ok":true}'])
        with self.assertRaises(GateRefusal) as ctx:
            s.finalize()
        self.assertEqual(ctx.exception.reason, REASON_NO_TERMINAL)
        self.assertEqual(self.state.mutation_count, 0)

if __name__ == '__main__':
    unittest.main()
