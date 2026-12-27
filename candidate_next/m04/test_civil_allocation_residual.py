"""Unit tests for civil_allocation_residual - synthetic data only."""
import unittest
from decimal import Decimal
from candidate_next.m04.civil_allocation_residual import PhaseInput, allocate_phases


class TestNominal(unittest.TestCase):
    def test_even_split(self):
        phases = [PhaseInput("A", Decimal("1"), "EUR", "2024-01-01"),
                  PhaseInput("B", Decimal("1"), "EUR", "2024-01-02")]
        allocs, rem = allocate_phases(100, phases)
        self.assertEqual(sum(a.allocated_units for a in allocs), 100)
        self.assertEqual(rem, 0)

    def test_uneven_exact(self):
        phases = [PhaseInput("X", Decimal("3"), "USD", "2024-01-01"),
                  PhaseInput("Y", Decimal("7"), "USD", "2024-01-02")]
        allocs, rem = allocate_phases(1000, phases)
        self.assertEqual(sum(a.allocated_units for a in allocs), 1000)
        self.assertEqual(rem, 0)

    def test_single_phase(self):
        phases = [PhaseInput("ONLY", Decimal("5"), "GBP", "2024-06-01")]
        allocs, rem = allocate_phases(777, phases)
        self.assertEqual(allocs[0].allocated_units, 777)


class TestLargestRemainder(unittest.TestCase):
    def test_tie_equal_fractions(self):
        # 1:1:1 split of 10 -> floor=3 each, remainder=1, all fracs equal -> A wins tie
        phases = [PhaseInput("A", Decimal("1"), "EUR", "2024-01-01"),
                  PhaseInput("B", Decimal("1"), "EUR", "2024-01-02"),
                  PhaseInput("C", Decimal("1"), "EUR", "2024-01-03")]
        allocs, rem = allocate_phases(10, phases)
        self.assertEqual(rem, 1)
        m = {a.phase_id: a.allocated_units for a in allocs}
        self.assertEqual(m["A"], 4)  # tie-break by id
        self.assertEqual(m["B"], 3)
        self.assertEqual(m["C"], 3)

    def test_unequal_fractions_largest_gets_remainder(self):
        # weights 1:2:4, total=7 -> shares: 1, 2, 4 exactly? No.
        # total=10, weights 1:2:4, total_weight=7
        # shares: 10/7=1.428..., 20/7=2.857..., 40/7=5.714...
        # floors: 1, 2, 5 sum=8, remainder=2
        # fracs: 0.428, 0.857, 0.714 -> order by frac desc: C(0.714), B(0.857)
        # Actually sort desc: B(0.857) > C(0.714) > A(0.428)
        # remainder=2 -> B and C get +1
        phases = [PhaseInput("A", Decimal("1"), "EUR", "2024-01-01"),
                  PhaseInput("B", Decimal("2"), "EUR", "2024-01-02"),
                  PhaseInput("C", Decimal("4"), "EUR", "2024-01-03")]
        allocs, rem = allocate_phases(10, phases)
        self.assertEqual(rem, 2)
        self.assertEqual(sum(a.allocated_units for a in allocs), 10)
        m = {a.phase_id: a.allocated_units for a in allocs}
        self.assertEqual(m["B"], 3)  # 2+1 largest frac
        self.assertEqual(m["C"], 6)  # 5+1 second largest frac
        self.assertEqual(m["A"], 1)  # 1+0 smallest frac

    def test_remainder_priority_over_id(self):
        # If a later-ID has bigger frac, it gets remainder over earlier ID
        # weights: A=1, B=5, total_weight=6, total=7
        # A: 7/6=1.1666 frac=0.1666, B: 35/6=5.8333 frac=0.8333
        # floor sum=1+5=6, remainder=1 -> B gets it (larger frac)
        phases = [PhaseInput("A", Decimal("1"), "EUR", "2024-01-01"),
                  PhaseInput("B", Decimal("5"), "EUR", "2024-01-02")]
        allocs, rem = allocate_phases(7, phases)
        self.assertEqual(rem, 1)
        m = {a.phase_id: a.allocated_units for a in allocs}
        self.assertEqual(m["B"], 6)  # gets remainder despite later id
        self.assertEqual(m["A"], 1)


class TestConservation(unittest.TestCase):
    def test_reorder_same_result(self):
        p1 = [PhaseInput("B", Decimal("2"), "EUR", "2024-01-01"),
              PhaseInput("A", Decimal("3"), "EUR", "2024-01-02")]
        p2 = [PhaseInput("A", Decimal("3"), "EUR", "2024-01-02"),
              PhaseInput("B", Decimal("2"), "EUR", "2024-01-01")]
        a1, _ = allocate_phases(999, p1)
        a2, _ = allocate_phases(999, p2)
        m1 = sorted((a.phase_id, a.allocated_units) for a in a1)
        m2 = sorted((a.phase_id, a.allocated_units) for a in a2)
        self.assertEqual(m1, m2)


class TestRejections(unittest.TestCase):
    def test_mixed_currency(self):
        with self.assertRaises(ValueError):
            allocate_phases(100, [PhaseInput("A", Decimal("1"), "EUR", "2024-01-01"),
                                  PhaseInput("B", Decimal("1"), "USD", "2024-01-02")])

    def test_duplicate_ids(self):
        with self.assertRaises(ValueError):
            allocate_phases(100, [PhaseInput("A", Decimal("1"), "EUR", "2024-01-01"),
                                  PhaseInput("A", Decimal("1"), "EUR", "2024-01-02")])

    def test_missing_date(self):
        with self.assertRaises(ValueError):
            allocate_phases(100, [PhaseInput("A", Decimal("1"), "EUR", "")])

    def test_negative_weight(self):
        with self.assertRaises(ValueError):
            allocate_phases(100, [PhaseInput("A", Decimal("-1"), "EUR", "2024-01-01")])

    def test_zero_weight(self):
        with self.assertRaises(ValueError):
            allocate_phases(100, [PhaseInput("A", Decimal("0"), "EUR", "2024-01-01")])

    def test_non_finite_weight(self):
        with self.assertRaises(ValueError):
            allocate_phases(100, [PhaseInput("A", Decimal("Infinity"), "EUR", "2024-01-01")])

    def test_empty_phases(self):
        with self.assertRaises(ValueError):
            allocate_phases(100, [])
