from dataclasses import dataclass, replace
from hashlib import sha1
from itertools import combinations, product
from pathlib import Path
import os
import sys
import unittest
from collections import Counter

HERE = Path(__file__).resolve().parent
PINS = {'strategy.part': 'aae75ad4c6de6f1ef23939e8dbdf1958967eb7b4', 'evidence.part': 'f69ed0e52eb2e83efac8e9129be25c50ef8db44a', 'team.part': '92dc437d382e02aaa49f6432d224ebdc920e6118', 'root_loss.py': '391286476bdd0734bde5d858ec67bc2005d2f08b'}

def blob(data):
    return sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()

def check_pins():
    for name, pin in PINS.items():
        assert blob((HERE / name).read_bytes()) == pin, name

check_pins()
ns = dict(dataclass=dataclass)
for name in ("strategy.part", "evidence.part", "team.part"):
    exec(compile((HERE / name).read_bytes(), name, "exec"), ns)
Claim, corroborate = ns["Claim"], ns["corroborate"]
candidate = {}
exec(compile((HERE / "root_loss.py").read_bytes(), "root_loss.py", "exec"), candidate)
diagnose = candidate["diagnose"]

def scenario(groups, minimum, **overrides):
    roots = {str(i): frozenset(g) for i, g in enumerate(groups)}
    rows = tuple(Claim("subject", "v", k, "v1", True, 8, k) for k in roots)
    args = dict(now=1, minimum=minimum, roots=roots, verified=frozenset(roots),
                running=True, current=True)
    versions = dict.fromkeys(roots, "v1")
    rows = overrides.pop("rows", rows)
    versions = overrides.pop("versions", versions)
    args.update(overrides)
    return diagnose(corroborate, "subject", rows, versions, **args)

def oracle(groups, minimum, lost=None):
    eligible = [set(g) for g in groups if lost not in g]
    if len(eligible) < minimum:
        return "INSUFFICIENT"
    for subset in combinations(eligible, minimum):
        if sum(map(len, subset)) == len(set().union(*subset)):
            return "SUPPORTED"
    return "SHARED_ORIGIN"

class RootLoss(unittest.TestCase):
    def test_witnesses(self):
        fragile = scenario(["a", "b"], 2)
        self.assertEqual(fragile["status"], "FRAGILE_SINGLE_LOSS")
        self.assertEqual(fragile["critical_roots"], ("a", "b"))
        robust = scenario(["a", "b", "c"], 2)
        self.assertEqual(robust["status"], "ROBUST_SINGLE_LOSS")
        self.assertEqual(robust["critical_roots"], ())
        bridge = scenario(["a", "ab", "b"], 2)
        self.assertEqual(bridge["nominal"]["witness"], ("0", "2"))
        self.assertEqual(bridge["critical_roots"], ("a", "b"))
        print("WITNESSES fragile=2 robust=3 bridge=fragile", flush=True)

    def test_grid(self):
        sets = [frozenset(c) for n in (1, 2, 3) for c in combinations("abc", n)]
        counts = Counter()
        for groups in product(sets, repeat=4):
            for k in (1, 2, 3):
                result = scenario(groups, k)
                expected = oracle(groups, k)
                self.assertEqual(result["nominal"]["status"], expected)
                self.assertFalse(result["execution_authorized"] or result["promotion"])
                counts["nominal"] += 1
                if expected != "SUPPORTED":
                    self.assertEqual(result["status"], "NOMINAL_NOT_SUPPORTED")
                    self.assertNotIn("losses", result)
                    counts["nominal_not_supported"] += 1
                    continue
                losses = {r: oracle(groups, k, r) for r in set().union(*groups)}
                self.assertEqual({r: v["status"] for r, v in result["losses"].items()}, losses)
                self.assertEqual(result["critical_roots"], tuple(sorted(r for r, v in losses.items() if v != "SUPPORTED")))
                self.assertEqual(result["status"], "ROBUST_SINGLE_LOSS" if all(v == "SUPPORTED" for v in losses.values()) else "FRAGILE_SINGLE_LOSS")
                counts["residual"] += len(losses)
                counts[result["status"]] += 1
                for root, outcome in result["losses"].items():
                    if outcome["status"] == "SUPPORTED":
                        ids = outcome["witness"]
                        parts = [groups[int(i)] for i in ids]
                        self.assertEqual(len(ids), k)
                        self.assertNotIn(root, set().union(*parts))
                        self.assertEqual(sum(map(len, parts)), len(set().union(*parts)))
                        counts["witness"] += 1
        print("GRID", dict(counts), flush=True)

    def test_guards(self):
        rows = (Claim("subject", "v", "0", "v1", True, 8, "0"),
                Claim("subject", "different", "1", "v1", True, 8, "1"))
        conflict = scenario(["a", "b"], 1, rows=rows)
        self.assertEqual(conflict["nominal"]["status"], "CONFLICT")
        self.assertNotIn("losses", conflict)
        self.assertEqual(scenario(["a", "b"], 2, verified=frozenset({"0"}))["status"], "UNKNOWN")
        self.assertEqual(scenario(["a", "b"], 2, roots={"0": frozenset("a")})["status"], "UNKNOWN")
        self.assertEqual(scenario(["a", "b"], 2, running=False)["status"], "STOP")
        self.assertEqual(scenario(["a", "b"], 2, current=False)["status"], "UNKNOWN")
        self.assertEqual(scenario(["a", "b"], 2, now=8)["nominal"]["status"], "INSUFFICIENT")
        expired = (replace(rows[0], value="v"), replace(rows[1], value="v", valid_until=1))
        self.assertEqual(scenario(["a", "b"], 1, rows=expired)["critical_roots"], ("a",))
        big = [frozenset(str(i) for i in range(65))]
        self.assertEqual(scenario(big, 1)["status"], "UNKNOWN")
        print("GUARDS conflict/verification/root/STOP/current/expiry/bounded=8", flush=True)

if __name__ == "__main__":
    print("PID", os.getpid(), "PYTHON", sys.version.split()[0], "PINS", PINS, flush=True)
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(RootLoss)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    check_pins()
    print("POST_PINS_OK", len(PINS), flush=True)
    sys.exit(0 if result.wasSuccessful() else 1)
