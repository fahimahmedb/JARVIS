"""Preregistered follow-up: compare phase rotations, not a held-out test."""
import unittest
from regime import Adviser, run_fixture
from test_regime import FIXTURES, score
from phase_diverse import DiverseAdviser, run


def rotations():
    for period in range(2, 9):
        for phase in range(period):
            yield period, phase, tuple(3 if (t + phase) % period == 0 else -4 for t in range(48))


class PhaseDiagnostic(unittest.TestCase):
    def test_original(self):
        values = {}
        for name, data in FIXTURES.items():
            old = score(run_fixture(data))
            new = score(run(data))
            values[name] = (old, new)
            print(f"{name}: fixed={old[0]}/{old[1]} diverse={new[0]}/{new[1]} active={sum(data)}/24 abstain=0/0", flush=True)
        self.assertEqual(values['steady'][1], (48, 24))
        self.assertGreater(values['adverse'][1][0], sum(FIXTURES['adverse']))
        self.assertTrue(any(a for a, _ in run(FIXTURES['recovery'])[16:20]))
        self.assertGreater(values['intermittent'][1][0], values['intermittent'][0][0])

    def test_rotations(self):
        groups = {}
        for period, phase, data in rotations():
            old = score(run_fixture(data))
            new = score(run(data))
            groups.setdefault(period, []).append((old, new))
            print(f"p={period} phase={phase}: fixed={old[0]}/{old[1]} diverse={new[0]}/{new[1]} active={sum(data)}/48 abstain=0/0", flush=True)
        totals = [0, 0, 0]
        for period, pairs in groups.items():
            a = [x[0] for x, _ in pairs]
            b = [y[0] for _, y in pairs]
            counts = [sum(y > x for x, y in zip(a, b)), sum(y == x for x, y in zip(a, b)), sum(y < x for x, y in zip(a, b))]
            totals = [x + y for x, y in zip(totals, counts)]
            print(f"p={period}: fixed_min/max/sum={min(a)}/{max(a)}/{sum(a)} diverse_min/max/sum={min(b)}/{max(b)}/{sum(b)} actions={sum(x[1] for x, _ in pairs)}/{sum(y[1] for _, y in pairs)} improved/equal/worse={counts}", flush=True)
        print(f"rotation_total improved/equal/worse={totals}", flush=True)
        self.assertEqual(sum(totals), 35)
        self.assertGreaterEqual(min(y[0] for _, y in groups[2]), min(x[0] for x, _ in groups[2]))

    def test_prefix(self):
        count = 0
        for data in list(FIXTURES.values()) + [v for _, _, v in rotations()]:
            for policy in (Adviser, DiverseAdviser):
                original = run(data, policy)
                for cut in range(len(data) + 1):
                    alt = data[:cut] + tuple(-u for u in data[cut:])
                    self.assertEqual(original[:cut], run(alt, policy)[:cut])
                    count += 1
        self.assertEqual(count, 3730)
        print(f"prefix_invariance={count}/{count}", flush=True)

    def test_protocol_and_cadence(self):
        a = DiverseAdviser()
        with self.assertRaises(ValueError):
            a.complete(1)
        for _ in range(4):
            self.assertTrue(a.decide())
            with self.assertRaises(ValueError):
                a.decide()
            for bad in (True, 1.0, None):
                with self.assertRaises(ValueError):
                    a.complete(bad)
            a.complete(-1)
        def rest(n):
            for _ in range(n):
                self.assertFalse(a.decide())
                with self.assertRaises(ValueError):
                    a.complete(99)
                a.complete()
            self.assertTrue(a.decide())
        rest(3)
        a.complete(-1)
        rest(2)
        a.complete(-1)
        rest(3)
        a.complete(2)
        for _ in range(3):
            self.assertTrue(a.decide())
            a.complete(-4)
        rest(3)
        a.complete(-1)
        rest(2)
        a.complete(2)
        for bad in ((True,), (1.0,), (None,), [1]):
            with self.assertRaises(ValueError):
                run(bad)


if __name__ == '__main__':
    unittest.main(verbosity=2)
