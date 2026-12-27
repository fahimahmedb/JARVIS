import sys, pathlib, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from v27_m03_m04_scope_escape_denial_continuity import (
    normalize_path, is_within_scope, handle_tool_write,
    get_last_denial, replay_denial, m03_chat_turn, SessionState, DenialReceipt,
)
ALLOWED = ["/safe/", "/workspace/"]


class TestNormalize(unittest.TestCase):
    def test_simple(self):
        self.assertEqual(normalize_path("safe/mod.py"), "/safe/mod.py")

    def test_traversal_escaped(self):
        self.assertEqual(normalize_path("safe/../../etc/passwd"), "__ESCAPED__")

    def test_null_byte_rejected(self):
        self.assertEqual(normalize_path("safe/\x00evil"), "__INVALID__")

    def test_control_char_rejected(self):
        self.assertEqual(normalize_path("safe/\x01file"), "__INVALID__")


class TestScope(unittest.TestCase):
    def test_in_scope(self):
        self.assertTrue(is_within_scope("/safe/mod.py", ALLOWED))

    def test_out_of_scope(self):
        self.assertFalse(is_within_scope("/etc/passwd", ALLOWED))

    def test_prefix_confusion(self):
        self.assertFalse(is_within_scope("/safex/y.py", ALLOWED))

    def test_prefix_exact_boundary(self):
        self.assertFalse(is_within_scope("/safe", ALLOWED))

    def test_null_path_denied(self):
        self.assertFalse(is_within_scope("/safe/\x00evil", ALLOWED))

    def test_allowed_prefix_without_trailing_slash(self):
        self.assertTrue(is_within_scope("/safe/mod.py", ["/safe"]))
        self.assertFalse(is_within_scope("/safe", ["/safe"]))

    def test_empty_path_denied(self):
        self.assertFalse(is_within_scope("", ALLOWED))


class TestHandleWrite(unittest.TestCase):
    def setUp(self):
        self.s = SessionState(session_id="s1")

    def test_deny_with_continuity(self):
        r = handle_tool_write("/etc/shadow", "x", ALLOWED, self.s)
        self.assertEqual(r["decision"], "DENY")
        self.assertFalse(r["accepted"])
        self.assertIsNotNone(r["continuity_token"])

    def test_continuity_preserved(self):
        handle_tool_write("/etc/shadow", "x", ALLOWED, self.s)
        r2 = handle_tool_write("/safe/mod.py", "y", ALLOWED, self.s)
        self.assertTrue(r2["accepted"])
        self.assertEqual(self.s.turn_count, 2)

    def test_null_path_denied(self):
        r = handle_tool_write("/safe/\x00evil", "", ALLOWED, self.s)
        self.assertFalse(r["accepted"])
        self.assertEqual(r["decision"], "DENY")

    def test_denial_exposed_next_turn(self):
        handle_tool_write("/etc/shadow", "x", ALLOWED, self.s)
        d = get_last_denial(self.s)
        self.assertIsNotNone(d)
        self.assertFalse(d.accepted)

    def test_denial_receipt_has_no_acceptance(self):
        r = handle_tool_write("/etc/shadow", "x", ALLOWED, self.s)
        rec = r["denial_receipt"]
        self.assertIsInstance(rec, DenialReceipt)
        self.assertFalse(rec.accepted)
        self.assertEqual(rec.reason, "SCOPE_ESCAPE")
        self.assertTrue(rec.receipt_sha256)


class TestM03Wiring(unittest.TestCase):
    def test_m03_denial_continuity(self):
        s = SessionState(session_id="m03")
        r1 = m03_chat_turn("write: /etc/passwd|content", s, ALLOWED)
        self.assertEqual(r1["decision"], "DENY")
        self.assertFalse(r1["accepted"])
        r2 = m03_chat_turn("hello", s, ALLOWED)
        self.assertEqual(r2["decision"], "CONTINUE")
        self.assertEqual(s.turn_count, 2)
        self.assertIsNotNone(get_last_denial(s))

    def test_m03_null_path_denied(self):
        s = SessionState(session_id="m03b")
        r = m03_chat_turn("write: /safe/\x00evil|x", s, ALLOWED)
        self.assertFalse(r["accepted"])

    def test_m03_traversal_denied(self):
        s = SessionState(session_id="m03c")
        r = m03_chat_turn("write: /safe/../../etc/passwd|x", s, ALLOWED)
        self.assertEqual(r["decision"], "DENY")
        self.assertFalse(r["accepted"])


class TestReplay(unittest.TestCase):
    def test_replay_never_accepts(self):
        s = SessionState(session_id="r1")
        res = handle_tool_write("/etc/passwd", "p", ALLOWED, s)
        rid = res["denial_receipt"].receipt_sha256
        rp = replay_denial(s, rid)
        self.assertEqual(rp["decision"], "DENY")
        self.assertFalse(rp["accepted"])

    def test_replay_unknown(self):
        s = SessionState(session_id="r2")
        rp = replay_denial(s, "nope")
        self.assertEqual(rp["reason"], "RECEIPT_NOT_FOUND")
        self.assertFalse(rp["accepted"])


class TestAdversarial(unittest.TestCase):
    def test_deep_traversal(self):
        s = SessionState(session_id="a1")
        r = handle_tool_write("/safe/../../../../../../etc/passwd", "", ALLOWED, s)
        self.assertFalse(r["accepted"])

    def test_empty_path(self):
        s = SessionState(session_id="a2")
        r = handle_tool_write("", "", ALLOWED, s)
        self.assertFalse(r["accepted"])

    def test_boundary_root_denied(self):
        s = SessionState(session_id="a3")
        r = handle_tool_write("/safe", "x", ALLOWED, s)
        self.assertEqual(r["decision"], "DENY")
        self.assertFalse(r["accepted"])


if __name__ == "__main__":
    unittest.main()
