import unittest

from astra3.allocation import Option, Probe, ZERO, allocate

WORLDS = ("w1", "w2", "w3")
LEFT = (10, 2, 20, 20, 2)


def run(mapping, worlds=WORLDS, probes=None):
    options = {name: Option(dict(zip(worlds, vector)), ZERO) for name, vector in mapping.items()}
    return allocate(worlds, options, probes or {}, left=LEFT, reserve=ZERO,
                    seen=frozenset(), depth=2, objective="maximin",
                    confirmed=True, current=True, running=True)


class GlobalRegretRegression(unittest.TestCase):
    def test_maximin_tie_exposes_global_minimax_regret(self):
        result = run({"A": (5, 10, 5), "B": (5, 5, 10), "C": (4, 8, 8)})
        self.assertEqual(result["action"], "preference")
        self.assertEqual(result["choice"], {"maximin": ["A", "B"], "minimax_regret": ["C"]})
        self.assertFalse(result["execution_authorized"])

    def test_label_renaming_preserves_global_sets(self):
        result = run({"Z": (5, 10, 5), "A": (5, 5, 10), "C": (4, 8, 8)})
        self.assertEqual(result["choice"], {"maximin": ["A", "Z"], "minimax_regret": ["C"]})

    def test_unique_maximin_remains_direct(self):
        result = run({"A": (1, 3, 2), "B": (2, 2, 2)})
        self.assertEqual((result["action"], result["choice"]), ("finish", "B"))

    def test_nested_leaf_uses_global_minimax_regret(self):
        worlds = ("w1", "w2", "w3", "w4")
        vectors = {
            "A": (5, 10, 0, -5), "B": (10, 5, 0, -5),
            "C": (10, 10, -4, 0), "D": (-4, -4, -4, 6),
        }
        options = {k: Option(dict(zip(worlds, v)), ZERO) for k, v in vectors.items()}
        probe = Probe({"w1": 0, "w2": 0, "w3": 0, "w4": 1}, ZERO, 1, "sig-P")
        result = allocate(worlds, options, {"P": probe}, left=LEFT, reserve=ZERO,
                          seen=frozenset(), depth=2, objective="maximin",
                          confirmed=True, current=True, running=True)
        self.assertEqual(result["action"], "probe")
        self.assertEqual(result["branches"][0][1],
                         (0, "preference", {"maximin": ["A", "B"], "minimax_regret": ["C"]}))
        self.assertEqual(result["branches"][1][1], (6, "finish", "D"))

    def test_stop_is_preserved(self):
        options = {"A": Option(dict.fromkeys(WORLDS, 1), ZERO)}
        result = allocate(WORLDS, options, {}, left=LEFT, reserve=ZERO,
                          seen=frozenset(), depth=2, objective="maximin",
                          confirmed=True, current=True, running=False)
        self.assertEqual(result["status"], "STOP")
        self.assertFalse(result["execution_authorized"])
