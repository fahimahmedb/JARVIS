import sys
import pathlib
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_m04_file_accept_casefold_collision_gate import (
    FileAcceptanceGate, AcceptanceReceipt, readback, replay,
)


class TestCasefoldCollisionGate(unittest.TestCase):
    def test_first_accept_succeeds(self):
        gate = FileAcceptanceGate()
        ok, digest = gate.accept("Report.PDF", b"hello")
        self.assertTrue(ok)
        self.assertIsInstance(digest, str)
        self.assertEqual(len(digest), 64)

    def test_casefold_collision_rejects(self):
        gate = FileAcceptanceGate()
        ok1, _ = gate.accept("Report.PDF", b"hello")
        ok2, reason = gate.accept("report.pdf", b"world")
        self.assertTrue(ok1)
        self.assertFalse(ok2)
        self.assertIn("COLLISION", reason)

    def test_receipt_counts(self):
        gate = FileAcceptanceGate()
        gate.accept("A.txt", b"a")
        gate.accept("a.TXT", b"b")
        gate.accept("b.txt", b"c")
        r = gate.receipt()
        self.assertEqual(r.accepted_count, 2)
        self.assertEqual(r.rejected_count, 1)

    def test_digest_preserved_after_rejection(self):
        gate = FileAcceptanceGate()
        _, d1 = gate.accept("F.TXT", b"first")
        gate.accept("f.txt", b"second")
        r = gate.receipt()
        self.assertEqual(r.accepted_digests[0], d1)

    def test_readback_returns_counts(self):
        gate = FileAcceptanceGate()
        gate.accept("X", b"1")
        gate.accept("x", b"2")
        rb = readback(gate.receipt())
        self.assertEqual(rb["accepted_count"], 1)
        self.assertEqual(rb["rejected_count"], 1)
        self.assertEqual(rb["total_processed"], 2)

    def test_replay_no_duplicate(self):
        gate = FileAcceptanceGate()
        gate.accept("M.txt", b"m")
        gate.accept("m.TXT", b"m2")
        r = gate.receipt()
        counts = replay(gate, [r, r])
        self.assertEqual(counts["accepted_count"], 2)
        self.assertEqual(counts["rejected_count"], 2)

    def test_empty_filename_raises(self):
        gate = FileAcceptanceGate()
        with self.assertRaises(ValueError):
            gate.accept("", b"x")

    def test_non_bytes_content_raises(self):
        gate = FileAcceptanceGate()
        with self.assertRaises(TypeError):
            gate.accept("ok.txt", "not bytes")

    def test_no_collision_distinct_names(self):
        gate = FileAcceptanceGate()
        ok1, _ = gate.accept("alpha.txt", b"1")
        ok2, _ = gate.accept("beta.txt", b"2")
        self.assertTrue(ok1)
        self.assertTrue(ok2)
        self.assertEqual(gate.receipt().accepted_count, 2)


if __name__ == "__main__":
    unittest.main()
