"""Tests for M01/M04 inventory allocation residual gate."""
import sys
import pathlib
import unittest
from decimal import Decimal

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from v27_m01_m04_inventory_allocation_residual_gate import (
    compute_rollback_evidence,
    validate_rollback_evidence,
    gated_allocate,
    RollbackEvidenceError,
)


def _make_inventory(files=None, source_version="v1.0"):
    return {"source_version": source_version, "files": files or [{"path": "a.txt", "sha256": "a" * 64, "size": 10}]}


class TestComputeRollbackEvidence(unittest.TestCase):
    def test_nominal(self):
        inv = _make_inventory()
        digest = compute_rollback_evidence(inv)
        self.assertEqual(len(digest), 64)
        self.assertTrue(all(c in "0123456789abcdef" for c in digest))

    def test_deterministic(self):
        inv = _make_inventory()
        self.assertEqual(compute_rollback_evidence(inv), compute_rollback_evidence(inv))

    def test_different_inventory_different_digest(self):
        inv1 = _make_inventory(source_version="v1.0")
        inv2 = _make_inventory(source_version="v2.0")
        self.assertNotEqual(compute_rollback_evidence(inv1), compute_rollback_evidence(inv2))

    def test_invalid_inventory_raises(self):
        with self.assertRaises(RollbackEvidenceError):
            compute_rollback_evidence("not a mapping")

    def test_missing_source_version(self):
        with self.assertRaises(RollbackEvidenceError):
            compute_rollback_evidence({"files": []})


class TestValidateRollbackEvidence(unittest.TestCase):
    def test_valid(self):
        inv = _make_inventory()
        digest = compute_rollback_evidence(inv)
        result = validate_rollback_evidence(inv, None, digest)
        self.assertEqual(result, digest)

    def test_missing_evidence(self):
        inv = _make_inventory()
        with self.assertRaises(RollbackEvidenceError) as ctx:
            validate_rollback_evidence(inv, None, None)
        self.assertEqual(ctx.exception.reason, "MISSING_ROLLBACK_EVIDENCE")

    def test_empty_string_evidence(self):
        inv = _make_inventory()
        with self.assertRaises(RollbackEvidenceError) as ctx:
            validate_rollback_evidence(inv, None, "")
        self.assertEqual(ctx.exception.reason, "MISSING_ROLLBACK_EVIDENCE")

    def test_mismatched_digest(self):
        inv = _make_inventory()
        with self.assertRaises(RollbackEvidenceError) as ctx:
            validate_rollback_evidence(inv, None, "0" * 64)
        self.assertEqual(ctx.exception.reason, "MISMATCHED_ROLLBACK_EVIDENCE")

    def test_expected_digest_mismatch(self):
        inv = _make_inventory()
        digest = compute_rollback_evidence(inv)
        with self.assertRaises(RollbackEvidenceError) as ctx:
            validate_rollback_evidence(inv, "f" * 64, digest)
        self.assertEqual(ctx.exception.reason, "MISMATCHED_ROLLBACK_EVIDENCE")

    def test_invalid_type(self):
        inv = _make_inventory()
        with self.assertRaises(RollbackEvidenceError) as ctx:
            validate_rollback_evidence(inv, None, 12345)
        self.assertEqual(ctx.exception.reason, "INVALID_DIGEST_TYPE")


class TestGatedAllocate(unittest.TestCase):
    def test_missing_evidence_blocks(self):
        inv = _make_inventory()
        with self.assertRaises(RollbackEvidenceError) as ctx:
            gated_allocate(inv, None, 100, [])
        self.assertEqual(ctx.exception.reason, "MISSING_ROLLBACK_EVIDENCE")

    def test_mismatched_evidence_blocks(self):
        inv = _make_inventory()
        with self.assertRaises(RollbackEvidenceError) as ctx:
            gated_allocate(inv, "x" * 64, 100, [])
        self.assertEqual(ctx.exception.reason, "MISMATCHED_ROLLBACK_EVIDENCE")

    def test_valid_evidence_delegates(self):
        from candidate_next.m04.civil_allocation_residual import PhaseInput
        inv = _make_inventory()
        digest = compute_rollback_evidence(inv)
        phases = [PhaseInput("A", Decimal(1), "USD", "2024-01-01"), PhaseInput("B", Decimal(1), "USD", "2024-01-01")]
        allocations, residual = gated_allocate(inv, digest, 10, phases)
        self.assertEqual(sum(a.allocated_units for a in allocations), 10)
        self.assertEqual(residual, 0)


if __name__ == "__main__":
    unittest.main()
