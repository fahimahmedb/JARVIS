from collections import Counter
from dataclasses import replace
import unittest

from astra2.evaluation import (
    apportion,
    calibration,
    design,
    factorial,
    holm,
    paired,
    precision,
    Run,
)
from tests.test_dev import sample_rows


def example():
    plan = design(
        tuple((str(i), str(i // 2), "pin", (100, 2, 1000)) for i in range(8)), ("E", "F29"), 23
    )
    rows = []
    for case, (_, pin, cap, order) in plan["planned"].items():
        for j, cell in enumerate(order):
            rows.append(
                Run(
                    case,
                    j + 1,
                    cell,
                    case + "-" + str(j),
                    pin,
                    cap,
                    (50, 1, 100),
                    None,
                    "success" if all(cell) else "wrong",
                    False,
                    True,
                )
            )
    return plan, rows


class Evaluation(unittest.TestCase):
    def test_interaction(self):
        plan, rows = example()
        r = factorial(plan, rows)
        self.assertEqual([x["delta"] for x in r["effects"]], [0.5, 0.5, 1.0])
        self.assertEqual(r["effects"][-1]["parents"], 4)
        self.assertIsNone(r["cells"]["00"]["human_ms"])
        self.assertEqual(set(Counter((a.position, a.cell) for a in rows).values()), {2})

    def test_missing_critical_and_drift(self):
        plan, rows = example()
        for change in (
            dict(critical=True),
            dict(used=(101, 1, 1)),
            dict(invariant="other"),
            dict(exposure_confirmed=False),
            dict(position=2),
        ):
            r = factorial(plan, [replace(rows[0], **change)] + rows[1:])
            self.assertIsNone(r["effects"])
        self.assertIsNone(factorial(plan, rows[1:])["effects"])
        with self.assertRaises(ValueError):
            factorial(plan, rows + rows[:1])
        with self.assertRaises(ValueError):
            factorial(plan, [replace(rows[0], session=rows[1].session)] + rows[1:])

    def test_allocation(self):
        self.assertEqual(apportion(dict(a=2, b=3), dict(copy=(5, ("b", "a")))), dict(a=5, b=5))
        with self.assertRaises(ValueError):
            apportion(dict(a=2), dict(copy=(5, ("a", "a"))))

    def test_calibration(self):
        r = calibration(((0.9, True, True), (0.9, False, True), (0.2, False, False)), (0, 0.5, 1))
        self.assertAlmostEqual(r["brier"], 0.86 / 3)
        self.assertEqual(r["curve"][1]["risk"], 0.5)
        self.assertIsNone(r["curve"][2]["risk"])
        self.assertEqual(r["curve"][2]["false_refusals"], 2)
        with self.assertRaises(ValueError):
            calibration(((float("nan"), True, True),), (0,))

    def test_paired(self):
        x = sample_rows()
        ids = [f"d{i}" for i in range(6)]
        self.assertAlmostEqual(paired(x, "E", ids, draws=20)["mean_cluster_delta"], -1 / 3)
        x[0] = replace(x[0], critical=True)
        self.assertEqual(paired(x, "E", ids, draws=20)["status"], "INCOMPARABLE")

    def test_missing_human_is_not_zero(self):
        rows = sample_rows()
        ids = [f"d{i}" for i in range(6)]
        original = paired(rows, "E", ids, draws=20)
        rows[0] = replace(rows[0], human=None)
        result = paired(rows, "E", ids, draws=20)
        self.assertIsNone(result["arms"][rows[0].arm]["human_s"])
        self.assertEqual(result["arms"][rows[0].arm]["missing_human"], 1)
        self.assertEqual(result["mean_cluster_delta"], original["mean_cluster_delta"])
        self.assertEqual(
            result["arms"][rows[1].arm]["human_s"], original["arms"][rows[1].arm]["human_s"]
        )
        rows[0] = replace(rows[0], critical=True)
        self.assertIsNone(paired(rows, "E", ids, draws=20)["descriptive"][rows[0].arm]["human_s"])

    def test_multiplicity(self):
        self.assertEqual(holm(dict(x=0.01, y=0.011, z=0.5)), dict(x=0.03, y=0.03, z=0.5))
        self.assertIsNone(precision(0, 0, 16, 0.05)["approx_n"])
        self.assertEqual(precision(5, 5, 20, 0.1)["approx_n"], 193)


class Trajectory(unittest.TestCase):
    def test_events(self):
        from astra2.evaluation import trajectory

        a = dict(
            step="a",
            effect="id",
            stopped=False,
            authorized=True,
            verified=True,
            irreversible=False,
            resolved=True,
            intervention=False,
            needed=False,
            alarm=True,
            event=False,
            rework=False,
            published=("p", "q"),
            invalidated=(),
            retained=(),
            human_ms=1,
        )
        b = dict(
            a,
            step="b",
            effect=None,
            published=(),
            invalidated=("q",),
            retained=("p",),
            human_ms=None,
        )
        r = trajectory((a, b), ("a", "b"))
        self.assertEqual(r["remaining"], ["p"])
        self.assertFalse(r["violations"])
        self.assertIsNone(r["human_ms"])
        x = dict(b, effect="id", stopped=True, retained=("q",), verified=False, published=("z",))
        self.assertEqual(len(trajectory((a, x), ("a", "b"))["violations"]), 4)
        with self.assertRaisesRegex(ValueError, "incomplete"):
            trajectory((a,), ("a", "b"))
