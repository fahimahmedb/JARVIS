"""Contradictions found in the candidate itself, retained as regressions."""

import unittest
from dataclasses import replace
from astra2 import evidence, reasoning, strategy, evaluation, resources, protocol
from test_evaluation import example


class Challenge(unittest.TestCase):
    def test_duplicate_adjustment(self):
        rows = dict(A=(1, 3, (), True, True, False), B=(1, 2, (), True, True, False))
        x = strategy.strategic_review(
            rows,
            2,
            "v",
            reserve=0,
            due={},
            shared={"x": (("A", "B"), -2), "y": (("B", "A"), -2)},
            confirmed_scope=strategy.seal(rows, 2, "v"),
            running=True,
            current=True,
            additive=True,
            evidence={},
        )
        self.assertEqual(x["status"], "UNKNOWN")

    def test_overlapping_authority(self):
        x = reasoning.select((("x", True, 10), ("x", True, 9), ("y", True, 9)))
        self.assertTrue(x["conflict"])
        self.assertEqual(x["checked"], [])

    def test_source_disagreement(self):
        a = evidence.Claim("p", "no", "doc", "v1", True, 7, "a")
        b = replace(a, basis="b")
        self.assertNotEqual(
            evidence.reconcile("p", (a, b), {"doc": "v1"}, 1, 2)["status"], "SUPPORTED"
        )

    def test_host_invalid(self):
        with self.assertRaises(ValueError):
            resources.eligible(
                {"dev": (True, 10, 12, 10, True, "unknown")},
                now=1,
                ram=1,
                storage=1,
                inference=False,
            )

    def test_slot_cost_conflict(self):
        plan, rows = example()
        data = [replace(rows[0], used=(1, 1, 0))] + rows[1:]
        self.assertIsNone(evaluation.factorial(plan, data)["effects"])

    def test_blind_family(self):
        p = protocol.Subject("x", "a", "f", "s", "h", "dev")
        group = (p, replace(p, case="y", family="g", parent="b", structure="t"))
        with self.assertRaises(ValueError):
            protocol.partitions(group)

    def test_nonliteral_approval(self):
        self.assertEqual(
            evidence.snapshot_status(
                None, None, current_scope="v", expected_scope="v", admitted=True
            ),
            "UNKNOWN",
        )
        self.assertEqual(
            evidence.snapshot_status(
                b"x", b"x", current_scope="v", expected_scope="v", admitted="yes"
            ),
            "BLOCK",
        )

    def test_false_dominance(self):
        r = strategy.alternatives({"bad": (3, 3), "better": (3, 7), "other": (8, 1)})
        self.assertNotIn("bad", r["maximin"])
