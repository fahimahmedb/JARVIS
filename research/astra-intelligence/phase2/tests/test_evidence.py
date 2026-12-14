from dataclasses import replace
import unittest

from astra2.evidence import Claim, Episode, derive, exposure, reconcile, transfer, visibility


class Evidence(unittest.TestCase):
    def test_conflict(self):
        c = Claim("price EUR", "3", "a", "v2", True, 10, "report")
        b = replace(c, source="b")

        def check(d):
            return reconcile(c.key, (c, d), {"a": "v2", "b": "v2"}, 5, 2)

        self.assertEqual(check(b)["status"], "INSUFFICIENT")
        self.assertEqual(check(replace(b, basis="receipt"))["status"], "SUPPORTED")
        self.assertEqual(check(replace(b, value="4"))["status"], "CONFLICT")
        for change in (
            dict(version="v1"),
            dict(visible=False),
            dict(valid_until=5),
            dict(key="price USD"),
        ):
            self.assertEqual(check(replace(b, **change))["excluded"], ["b"])

    def test_no_splice(self):
        s = dict(matches=[dict(excerpt=x, excerpt_truncated=False) for x in ("a", "b")], omitted=0)
        self.assertFalse(visibility(s, ("ab",))["visible"])

    def test_learning(self):
        e = Episode(
            "1", "training", "v", frozenset(["late", "partial"]), False, True, False, False, False
        )
        data = (
            e,
            replace(e, origin="2"),
            replace(e, origin="3", features=frozenset(["late"]), baseline=True, method=False),
            replace(e, origin="4", features=frozenset(["partial"]), critical=True),
        )

        def mine(seq):
            return derive(seq, "v", e.features)

        d = mine(data)
        self.assertEqual(
            d["candidates"], [dict(when=("late", "partial"), wins=["1", "2"], support=2)]
        )
        for kw in [dict(human_hint=True), dict(exposed=True), dict(contract="old")]:
            self.assertFalse(mine((replace(e, **kw), *data[1:]))["candidates"])
        h = replace(e, origin="5", family="quant")
        result = transfer(
            d,
            0,
            (
                h,
                replace(h, origin="6", method=False, baseline=True),
                replace(h, origin="7", features=frozenset()),
            ),
        )
        self.assertEqual((result["wins"], result["losses"], result["missed"]), (1, 1, 1))
        for kw in [
            dict(family="training"),
            dict(origin="2"),
            dict(contract="old"),
            dict(exposed=True),
        ]:
            with self.assertRaises(ValueError):
                transfer(d, 0, (replace(h, **kw),))

    def test_residual_recall(self):
        a, b, c = ("a", "v", (), ()), ("b", "v", ("s",), ("s",)), ("c", "v", (), ())
        self.assertEqual(exposure("s", (a, b, c)), "EXPOSURE_ONLY")
        self.assertEqual(exposure("s", (a, b, a)), "INCOMPARABLE")
        self.assertEqual(exposure("s", (a, b, ("c", "v", (), ("s",)))), "DRIFT")
        self.assertEqual(exposure("s", (a, ("b", "v", ("s", "s"), ("s",)), c)), "DRIFT")
