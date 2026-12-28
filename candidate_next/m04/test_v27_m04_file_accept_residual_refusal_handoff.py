"""Tests for v27_m04_file_accept_residual_refusal_handoff."""
import sys
import pathlib
import unittest
from decimal import Decimal

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_m04_file_accept_residual_refusal_handoff import (
    FileAcceptanceRequest, Receipt, process_file_acceptance,
    validate_refusal_receipt, _make_receipt, _is_valid_hex64,
    compute_residual_allocation,
)
from civil_allocation_residual import PhaseInput, allocate_phases


class TestHexValidation(unittest.TestCase):
    def test_valid_hex64(self):
        self.assertTrue(_is_valid_hex64("a" * 64))
        self.assertTrue(_is_valid_hex64("0123456789abcdef" * 4))

    def test_non_hex_chars_rejected(self):
        self.assertFalse(_is_valid_hex64("g" * 64))
        self.assertFalse(_is_valid_hex64("z" + "a" * 63))

    def test_wrong_length_rejected(self):
        self.assertFalse(_is_valid_hex64("ab" * 33))
        self.assertFalse(_is_valid_hex64("ab" * 31))

    def test_uppercase_hex_valid(self):
        self.assertTrue(_is_valid_hex64("ABCDEF0123456789" * 4))


class TestIntegrationWithResidual(unittest.TestCase):
    def test_compute_residual_allocation(self):
        phases = [
            PhaseInput("a", Decimal("1"), "USD", "2024-01-01"),
            PhaseInput("b", Decimal("1"), "USD", "2024-01-01"),
        ]
        allocs, rem = allocate_phases(7, phases)
        total_res = sum(a.residual for a in allocs)
        self.assertEqual(compute_residual_allocation(7, phases), total_res)

    def test_residual_zero_when_even(self):
        phases = [
            PhaseInput("x", Decimal("1"), "EUR", "2024-06-01"),
            PhaseInput("y", Decimal("1"), "EUR", "2024-06-01"),
        ]
        self.assertEqual(compute_residual_allocation(10, phases), 0)

    def test_acceptance_uses_residual_from_allocation(self):
        phases = [
            PhaseInput("p", Decimal("1"), "USD", "2024-01-01"),
            PhaseInput("q", Decimal("1"), "USD", "2024-01-01"),
        ]
        residual = compute_residual_allocation(5, phases)
        self.assertEqual(residual, 1)
        req = FileAcceptanceRequest("f1", 100, "a" * 64, residual)
        r = process_file_acceptance(req, residual, "rc1")
        self.assertTrue(r.accepted)
        self.assertEqual(r.residual_bytes, residual)


class TestAcceptance(unittest.TestCase):
    def test_sufficient_residual_accepts(self):
        req = FileAcceptanceRequest("f1", 1024, "a" * 64, 100)
        r = process_file_acceptance(req, 150, "rc1")
        self.assertTrue(r.accepted)
        self.assertEqual(r.residual_bytes, 100)
        self.assertTrue(r.verify_digest())

    def test_exact_boundary_accepts(self):
        req = FileAcceptanceRequest("f2", 512, "b" * 64, 50)
        r = process_file_acceptance(req, 50, "rc2")
        self.assertTrue(r.accepted)
        self.assertEqual(r.residual_bytes, 50)

    def test_zero_required_accepts(self):
        req = FileAcceptanceRequest("f3", 0, "c" * 64, 0)
        r = process_file_acceptance(req, 10, "rc3")
        self.assertTrue(r.accepted)
        self.assertEqual(r.residual_bytes, 0)


class TestRefusal(unittest.TestCase):
    def test_insufficient_refuses(self):
        req = FileAcceptanceRequest("f4", 2048, "d" * 64, 200)
        r = process_file_acceptance(req, 100, "rc4")
        self.assertFalse(r.accepted)
        self.assertEqual(r.residual_bytes, 0)

    def test_refusal_digest_validates(self):
        req = FileAcceptanceRequest("f6", 1, "f" * 64, 10)
        r = process_file_acceptance(req, 5, "rc6")
        self.assertTrue(validate_refusal_receipt(r, r.digest))

    def test_refusal_digest_mismatch(self):
        req = FileAcceptanceRequest("f7", 1, "1" * 64, 10)
        r = process_file_acceptance(req, 5, "rc7")
        self.assertFalse(validate_refusal_receipt(r, "0" * 64))

    def test_validate_refusal_on_acceptance_raises(self):
        req = FileAcceptanceRequest("f8", 1, "9" * 64, 0)
        r = process_file_acceptance(req, 10, "rc8")
        with self.assertRaises(ValueError):
            validate_refusal_receipt(r, r.digest)


class TestNegativeInputs(unittest.TestCase):
    def test_empty_file_id(self):
        with self.assertRaises(ValueError):
            process_file_acceptance(
                FileAcceptanceRequest("", 1, "a" * 64, 1), 10, "rc")

    def test_negative_content_bytes(self):
        with self.assertRaises(ValueError):
            process_file_acceptance(
                FileAcceptanceRequest("f", -1, "a" * 64, 1), 10, "rc")

    def test_negative_required(self):
        with self.assertRaises(ValueError):
            process_file_acceptance(
                FileAcceptanceRequest("f", 1, "a" * 64, -1), 10, "rc")

    def test_non_hex_digest_rejected(self):
        with self.assertRaises(ValueError):
            process_file_acceptance(
                FileAcceptanceRequest("f", 1, "z" * 64, 1), 10, "rc")

    def test_negative_available(self):
        with self.assertRaises(ValueError):
            process_file_acceptance(
                FileAcceptanceRequest("f", 1, "a" * 64, 0), -1, "rc")


if __name__ == "__main__":
    unittest.main()
