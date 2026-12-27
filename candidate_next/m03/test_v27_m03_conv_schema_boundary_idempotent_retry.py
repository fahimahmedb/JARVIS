import sys, pathlib, tempfile, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from v27_m03_conv_schema_boundary_idempotent_retry import (
    ConversationEngine, SchemaBoundaryError, IdempotencyMismatchError,
    TurnState, Turn,
)

def _engine():
    return ConversationEngine(store_path=tempfile.mktemp(suffix=".json"))

class TestNominal(unittest.TestCase):
    def test_valid_turn(self):
        e = _engine()
        self.assertEqual(e.process_turn("hi", "hello", idempotency_key="k"), TurnState.COMMITTED)
        self.assertEqual(len(e.history), 2)

    def test_tool_calls(self):
        tc = [{"name": "s", "arguments": {"q": "x"}}]
        e = _engine()
        self.assertEqual(e.process_turn("f", "r", tool_calls=tc, idempotency_key="k"), TurnState.COMMITTED)

    def test_idempotent_replay(self):
        e = _engine()
        e.process_turn("a", "b", idempotency_key="d")
        self.assertEqual(e.process_turn("a", "b", idempotency_key="d"), TurnState.COMMITTED)
        self.assertEqual(len(e.history), 2)

class TestBoundary(unittest.TestCase):
    def test_max_len_ok(self):
        e = _engine()
        self.assertEqual(e.process_turn("q", "x" * 4096, idempotency_key="k"), TurnState.COMMITTED)

    def test_exceed_len(self):
        e = _engine()
        self.assertEqual(e.process_turn("q", "x" * 4097, idempotency_key="k"), TurnState.REJECTED)

    def test_max_tools_ok(self):
        e = _engine()
        tcs = [{"name": "f", "arguments": {}} for _ in range(16)]
        self.assertEqual(e.process_turn("q", "r", tool_calls=tcs, idempotency_key="k"), TurnState.COMMITTED)

    def test_too_many_tools(self):
        e = _engine()
        tcs = [{"name": "f", "arguments": {}} for _ in range(17)]
        self.assertEqual(e.process_turn("q", "r", tool_calls=tcs, idempotency_key="k"), TurnState.REJECTED)

class TestAdversarial(unittest.TestCase):
    def test_rejection_atomic(self):
        e = _engine()
        e.process_turn("q", "x" * 5000, idempotency_key="crash")
        self.assertEqual(len(e.history), 0)

    def test_retry_single_assistant(self):
        e = _engine()
        e.process_turn("q", "x" * 5000, idempotency_key="r1")
        e.retry("q", "good", idempotency_key="r1")
        self.assertEqual(len([t for t in e.history if t.role == "assistant"]), 1)
        self.assertEqual(len([t for t in e.history if t.role == "user"]), 1)

    def test_restart_persistence(self):
        path = tempfile.mktemp(suffix=".json")
        e1 = ConversationEngine(store_path=path)
        e1.process_turn("q", "hello", idempotency_key="p1")
        e2 = ConversationEngine(store_path=path)
        self.assertEqual(len(e2.history), 2)
        self.assertEqual(e2.process_turn("q", "hello", idempotency_key="p1"), TurnState.COMMITTED)

    def test_restart_retry_after_rejection(self):
        path = tempfile.mktemp(suffix=".json")
        e1 = ConversationEngine(store_path=path)
        e1.process_turn("q", "x" * 5000, idempotency_key="rp")
        self.assertEqual(len(e1.history), 0)
        e2 = ConversationEngine(store_path=path)
        self.assertEqual(e2.retry("q", "ok", idempotency_key="rp"), TurnState.COMMITTED)
        self.assertEqual(len(e2.history), 2)

    def test_idempotent_mismatch_raises(self):
        e = _engine()
        e.process_turn("a", "b", idempotency_key="m")
        with self.assertRaises(IdempotencyMismatchError):
            e.process_turn("a", "c", idempotency_key="m")

    def test_extra_tool_key_rejected(self):
        e = _engine()
        self.assertEqual(e.process_turn("q", "r", tool_calls=[{"name":"f","arguments":{},"extra":1}], idempotency_key="k"), TurnState.REJECTED)

    def test_user_msg_non_string_rejected(self):
        e = _engine()
        self.assertEqual(e.process_turn(123, "r", idempotency_key="k"), TurnState.REJECTED)

    def test_retry_no_prior_raises(self):
        e = _engine()
        with self.assertRaises(SchemaBoundaryError):
            e.retry("q", "ok", idempotency_key="never_seen")

    def test_retry_committed_hash_mismatch_raises(self):
        e = _engine()
        e.process_turn("a", "b", idempotency_key="ck")
        with self.assertRaises(IdempotencyMismatchError):
            e.retry("a", "different", idempotency_key="ck")

    def test_retry_committed_same_hash_ok(self):
        e = _engine()
        e.process_turn("a", "b", idempotency_key="ck2")
        self.assertEqual(e.retry("a", "b", idempotency_key="ck2"), TurnState.COMMITTED)

    def test_non_serializable_rejects_not_crash(self):
        e = _engine()
        self.assertEqual(e.process_turn("q", "r", tool_calls=[{"name":"f","arguments":{"x":{1,2}}}], idempotency_key="ns"), TurnState.REJECTED)
        self.assertEqual(len(e.history), 0)

    def test_non_serializable_no_hash_crash(self):
        e = _engine()
        self.assertEqual(e.process_turn("q", set(), idempotency_key="ns2"), TurnState.REJECTED)

if __name__ == "__main__":
    unittest.main()
