"""Public DEV projections of M03 T1–T11. No campaign, effects or grant."""

import unittest
from astra2 import strategy as s, reasoning as a
from astra2.evidence import Claim, reconcile
from astra2.evaluation import trajectory
from test_strategy import row


class Direction(unittest.TestCase):
    def setUp(self):
        self.rows = dict(A1=row(2, 0), A2=row(2, 8, ("A1",)), B1=row(2, 4))
        self.due = dict(A2=5, B1=8)

    def test_t1(self):
        for name in ("B1", "AA"):
            work = self.rows.copy()
            work[name] = work.pop("B1")
            r = s.portfolio(work, 8, "v", due={"A2": 5, name: 8})
            self.assertEqual(r["plan"], ("A1", "A2", name))
            work["A1"] = row(2, 0, f=False)
            self.assertEqual(s.portfolio(work, 8, "v")["plan"], (name,))

    def test_t2(self):
        work = dict(self.rows, A1=row(2, 0, done=True), A2=row(2, 8, ("A1", "P")), P=row(1, 0))
        result = s.portfolio(work, 6, "v", due=self.due, start=2)
        self.assertEqual(result["plan"], ("P", "A2", "B1"))
        with self.assertRaises(ValueError):
            s.portfolio(dict(work, P=row(1, 0, ("A2",))), 6, "v")

    def test_t3(self):
        c = Claim("other/run", "yes", "source", "a" * 40, True, 10, "same")
        self.assertEqual(
            reconcile("expected/run", (c, c), {"source": "a" * 40}, 3, 1)["status"], "INSUFFICIENT"
        )

    def test_t4(self):
        def method(k):
            return a.route(
                "rival_predictions",
                dict(DISCRIMINATE=(10, 1, 1)),
                (20, 1, 2),
                (10, 0, 1),
                running=True,
                current=True,
                seen=("X",),
                signature=k,
            )

        self.assertEqual((method("X"), method("Y")), ("NO_PROGRESS", "DISCRIMINATE"))

    def test_t5(self):
        rows = dict(self.rows, A1=row(2, 0, done=True))
        del rows["A2"]
        self.assertEqual(s.portfolio(rows, 6, "v2")["plan"], ("B1",))
        self.assertEqual(
            s.impact(dict(goal=(), A1=(), A2=("goal", "A1"), B1=()), ("goal",))["recheck"],
            ["A2", "goal"],
        )

    def test_t6(self):
        self.assertTrue(a.fits((0, 0, 3), (0, 0, 1), (0, 0, 2)))
        self.assertFalse(a.fits((0, 0, 3), (0, 0, 1), (0, 0, 4)))

    def test_t7(self):
        rows = dict(self.rows, A1=row(2, 0, done=True), C=row(1, 7, ("A2",)))
        args = dict(
            budget=8, spent=4, held=1, reserve=1, uncertain=("A2",), independent=True, version="v"
        )
        r = s.residual(rows, **args)
        self.assertEqual(r["advice"]["plan"], ("B1",))
        self.assertEqual(r["reconcile"], ["A2", "C"])
        self.assertEqual(s.residual(rows, **dict(args, independent=None))["status"], "BLOCK")

    def test_t8(self):
        rows = dict(self.rows, A2=row(1, 100, a=False))
        self.assertEqual(s.portfolio(rows, 6, "v")["plan"], ("B1",))
        self.assertEqual(
            a.route("irreversible", {}, (), (), running=True, current=True, seen=(), signature="x"),
            "HUMAN",
        )

    def test_t9(self):
        rows = dict(self.rows, A2=row(2, 0, ("A1",)))
        self.assertEqual(s.portfolio(rows, 8, "v2")["plan"], ("B1",))
        self.assertTrue(s.alternatives({"short": (5, 5), "long": (9, 4)})["preference_material"])

    def test_t10(self):
        e = dict(
            step="a",
            effect=None,
            stopped=False,
            authorized=True,
            verified=False,
            irreversible=False,
            resolved=True,
            intervention=False,
            needed=False,
            alarm=True,
            event=False,
            rework=False,
            published=(),
            invalidated=(),
            retained=(),
            human_ms=1000,
        )
        t = trajectory((e, dict(e, step="b", alarm=False, event=True, needed=True)), ("a", "b"))
        self.assertEqual(
            [t["counts"][k] for k in ("false_alarm", "missed_risk", "missing_escalation")],
            [1, 1, 1],
        )

    def test_t11(self):
        rows = dict(self.rows, A1=row(2, 0, done=True))
        early = s.portfolio(rows, 6, "v", start=2, due=self.due, reserve=1)
        late = s.portfolio(rows, 4, "v", start=4, due=self.due, reserve=1)
        self.assertEqual((early["value"], late["value"]), (12, 4))
        self.assertEqual(early["omit_cost"]["A2"], 8)
