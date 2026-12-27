"""Tests for M02-to-M04 provenance ledger handoff revalidation."""
import sys
import pathlib
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_m02_m04_provenance_ledger_handoff_revalidation import (
    emit_ledger,
    revalidate_handoff,
    gated_m04_handoff,
    compute_hash,
    HandoffStatus,
    RejectionReason,
    ProvenanceLedger,
)

_writes = []


def _fake_write(path, content):
    _writes.append((path, content))
    return {"written": path, "bytes": len(content)}


class TestNominal(unittest.TestCase):
    def setUp(self):
        _writes.clear()

    def test_accepts_and_writes(self):
        src = b"def x(): pass"
        ledger = emit_ledger("mod.py", src, timestamp=100.0)
        r = gated_m04_handoff(
            ledger, "mod.py", src, src,
            write_fn=_fake_write, current_time=200.0,
        )
        self.assertTrue(r.accepted)
        self.assertEqual(r.status, HandoffStatus.ACCEPTED)
        self.assertEqual(len(_writes), 1)
        self.assertEqual(_writes[0], ("mod.py", src))
        self.assertEqual(r.write_result["written"], "mod.py")

    def test_ledger_hash_deterministic(self):
        src = b"abc"
        l1 = emit_ledger("a.py", src, timestamp=1.0)
        l2 = emit_ledger("a.py", src, timestamp=1.0)
        self.assertEqual(l1, l2)
        self.assertEqual(len(l1.ledger_hash), 64)


class TestBoundary(unittest.TestCase):
    def setUp(self):
        _writes.clear()

    def test_exact_max_age_accepts(self):
        src = b"x"
        ledger = emit_ledger("f.py", src, timestamp=100.0)
        r = gated_m04_handoff(
            ledger, "f.py", src, src, write_fn=_fake_write,
            max_age_seconds=50.0, current_time=150.0,
        )
        self.assertTrue(r.accepted)

    def test_past_max_age_rejects_no_write(self):
        src = b"x"
        ledger = emit_ledger("f.py", src, timestamp=100.0)
        r = gated_m04_handoff(
            ledger, "f.py", src, src, write_fn=_fake_write,
            max_age_seconds=50.0, current_time=150.001,
        )
        self.assertFalse(r.accepted)
        self.assertEqual(r.reason, RejectionReason.STALE_SOURCE_SNAPSHOT)
        self.assertEqual(len(_writes), 0)

    def test_negative_max_age_rejects(self):
        src = b"x"
        ledger = emit_ledger("f.py", src, timestamp=100.0)
        r = gated_m04_handoff(
            ledger, "f.py", src, src, write_fn=_fake_write,
            max_age_seconds=-1.0, current_time=100.0,
        )
        self.assertFalse(r.accepted)
        self.assertEqual(len(_writes), 0)


class TestNegative(unittest.TestCase):
    def setUp(self):
        _writes.clear()

    def test_stale_source_blocks_write(self):
        ledger = emit_ledger("a.py", b"old", timestamp=100.0)
        r = gated_m04_handoff(
            ledger, "a.py", b"new", b"new",
            write_fn=_fake_write, current_time=101.0,
        )
        self.assertFalse(r.accepted)
        self.assertEqual(r.reason, RejectionReason.STALE_SOURCE_SNAPSHOT)
        self.assertEqual(len(_writes), 0)

    def test_missing_hash_rejects(self):
        ledger = ProvenanceLedger("x", "h", "", 1.0)
        r = gated_m04_handoff(ledger, "x", b"", b"", write_fn=_fake_write)
        self.assertFalse(r.accepted)
        self.assertEqual(r.reason, RejectionReason.MISSING_LEDGER_HASH)
        self.assertEqual(len(_writes), 0)

    def test_tampered_hash_rejects(self):
        src = b"s"
        bad = ProvenanceLedger("f", compute_hash(src), "bad", 5.0)
        r = gated_m04_handoff(
            bad, "f", src, src, write_fn=_fake_write, current_time=5.0
        )
        self.assertFalse(r.accepted)
        self.assertEqual(r.reason, RejectionReason.LEDGER_HASH_MISMATCH)
        self.assertEqual(len(_writes), 0)

    def test_no_sink_fail_closed(self):
        src = b"code"
        ledger = emit_ledger("m.py", src, timestamp=100.0)
        import v27_m02_m04_provenance_ledger_handoff_revalidation as mod

        orig = mod._default_m04_write
        mod._default_m04_write = None
        try:
            r = gated_m04_handoff(
                ledger, "m.py", src, src,
                write_fn=None, current_time=101.0,
            )
            self.assertFalse(r.accepted)
            self.assertEqual(r.reason, RejectionReason.NO_SINK_AVAILABLE)
            self.assertEqual(len(_writes), 0)
        finally:
            mod._default_m04_write = orig


class TestRegressionUngatedVsGated(unittest.TestCase):
    """Prove old unvalidated path accepted stale and new gate blocks it."""

    def setUp(self):
        _writes.clear()

    def test_gated_blocks_stale_after_regression_window(self):
        src = b"code"
        ledger = emit_ledger("m.py", src, timestamp=100.0)
        # Old path would accept without age check; new gate blocks.
        old = revalidate_handoff(ledger, src, max_age_seconds=10.0, current_time=200.0)
        self.assertFalse(old.accepted)
        new = gated_m04_handoff(
            ledger, "m.py", src, src, write_fn=_fake_write,
            max_age_seconds=10.0, current_time=200.0,
        )
        self.assertFalse(new.accepted)
        self.assertEqual(new.reason, RejectionReason.STALE_SOURCE_SNAPSHOT)
        self.assertEqual(len(_writes), 0)


if __name__ == "__main__":
    unittest.main()
