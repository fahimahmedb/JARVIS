from dataclasses import replace
import unittest

from astra2.science import (
    Observation,
    discriminate,
    falsifiers,
    mutate,
    predict,
    replication,
    temporal,
)


class Research(unittest.TestCase):
    def test_intervention(self):
        # Same observed saturation and delay; rival explanations: mediator vs common cause.
        a = dict(
            load=((), (True,)), queue=(("load",), (False, True)), late=(("queue",), (False, True))
        )
        b = dict(a, late=(("load",), (False, True)))
        self.assertEqual(predict(a, {}), predict(b, {}))
        options = dict(
            test=({"queue": False}, "late", 1),
            expensive=({"queue": False}, "late", 2),
            repeat=({}, "late", 0),
        )
        result = discriminate(dict(A=a, B=b), dict(late=True), options, 2)
        self.assertEqual(result["designs"], ["test"])
        self.assertEqual(result["partitions"]["test"][False], ["A"])
        self.assertEqual(discriminate(dict(A=a, B=b), dict(late=True), options, 0)["designs"], [])
        self.assertEqual(
            discriminate(dict(A=a), dict(late=False), options, 2)["status"], "MODEL_MISS"
        )
        with self.assertRaises(ValueError):
            predict(dict(a, load=(("late",), (False, True))), {})

    def test_mutation(self):
        truth = dict(a=True, b=False, c=False)
        variants = dict(
            always=dict.fromkeys(truth, True), sometimes=dict(truth, b=True), same=truth
        )
        report = mutate(truth, variants)
        self.assertEqual(report["minimal"], ("b",))
        self.assertEqual(report["unresolved"], ["same"])
        r = falsifiers(variants, dict(a=True, b=False))["always"]
        self.assertEqual(r, dict(contradicted=["b"], unknown=["c"], tested=2))

    def test_time(self):
        a = Observation("a", 1, 2, 2, 3, 7, 5, 0, 0)
        b = Observation("b", 3, 4, 8, 10, 14, 5, 4, 2)
        self.assertEqual(temporal((a,), (b,), 2)["net"], -1)
        for kw in [dict(published=11), dict(universe_asof=11), dict(family="a"), dict(decision=9)]:
            with self.assertRaises(ValueError):
                temporal((a,), (replace(b, **kw),), 2)

    def test_replication(self):
        a = dict(
            claim="c",
            protocol="p",
            source="s",
            author="1",
            verifier="2",
            outcome="+",
            code="x",
            result="r",
        )
        b = dict(a, source="s2", author="3", verifier="4", code="y", result="r2")

        def check(other):
            return replication(a, other, novelty_review=True, useful=True, clean=True)

        self.assertEqual(check(b)["unresolved"], [])
        self.assertEqual(check(b)["N5"], "UNKNOWN")
        self.assertIn("review_overlap", check(a)["unresolved"])
