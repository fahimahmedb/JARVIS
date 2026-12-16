"""Frozen synthetic fixtures and protocol tests, stdlib only."""
import unittest
from regime import Adviser, run_fixture

FIXTURES = {
    "steady": (2,) * 24,
    "adverse": (2,) * 8 + (-3,) * 16,
    "recovery": (2,) * 8 + (-3,) * 8 + (2,) * 8,
    "intermittent": (3, -4, 3, -4) * 6,
    "late_recovery": (-3,) * 20 + (2,) * 4,
    "zero": (0,) * 24,
}


def score(trace):
    return sum(u for a, u in trace if a), sum(a for a, _ in trace)


class Diagnostic(unittest.TestCase):
    def test_frozen_criteria(self):
        traces = {k: run_fixture(v) for k, v in FIXTURES.items()}
        self.assertEqual(score(traces["steady"]), (sum(FIXTURES["steady"]), 24))
        self.assertGreater(score(traces["adverse"])[0], sum(FIXTURES["adverse"]))
        self.assertTrue(any(a for a, _ in traces["recovery"][16:20]))
        for name, data in FIXTURES.items():
            net, actions = score(traces[name])
            ticks = "".join("A" if a else "." for a, _ in traces[name])
            print(f"{name}: candidate={net}/{actions} active={sum(data)}/24 abstain=0/0 trace={ticks}", flush=True)

    def test_prefix_invariance(self):
        count = 0
        for data in FIXTURES.values():
            baseline = run_fixture(data)
            for cut in range(25):
                alt = data[:cut] + tuple(-u for u in data[cut:])
                self.assertEqual(baseline[:cut], run_fixture(alt)[:cut])
                count += 1
        print(f"prefix_invariance={count}/{count}", flush=True)

    def test_protocol(self):
        a = Adviser()
        with self.assertRaises(ValueError):
            a.complete(1)
        self.assertTrue(a.decide())
        with self.assertRaises(ValueError):
            a.decide()
        for bad in (True, 1.0, None):
            with self.assertRaises(ValueError):
                a.complete(bad)
        a.complete(-1)
        for _ in range(3):
            self.assertTrue(a.decide())
            a.complete(-1)
        for _ in range(3):
            self.assertFalse(a.decide())
            with self.assertRaises(ValueError):
                a.complete(99)
            a.complete()
        self.assertTrue(a.decide())
        a.complete(-1)
        self.assertFalse(a.decide())
        a.complete()

    def test_invalid_fixtures(self):
        for bad in ((True,), (1.0,), (None,), [1]):
            with self.assertRaises(ValueError):
                run_fixture(bad)


if __name__ == "__main__":
    unittest.main(verbosity=2)
