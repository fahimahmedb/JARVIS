"""R08 DEV-only targeted regression for holdout family uniqueness and critical VETO."""
from dataclasses import dataclass, asdict
from fractions import Fraction
from hashlib import sha1, sha256
from itertools import combinations
from math import comb
import json
from pathlib import Path
import sys
import types
import unittest

ROOT = Path(__file__).resolve().parent
PINS = {
    "learning.pyfrag": "b309c414a7574c3353586c3f979a07d4dd4b4063",
    "evidence.pyfrag": "2017400e576fdba875828985c008c2f082e07ab8",
    "strategy.pyfrag": "b87b73c18389157c0b8dd3d2f1ace903921c953e",
    "evidence_family_guard.pyfrag": "84131a1a887c6a8a907b7507bde96bb96c4a60a0",
}

def git_blob(data):
    return sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()

def load_fragments():
    out = {}
    for name, expected in PINS.items():
        data = (ROOT / name).read_bytes()
        actual = git_blob(data)
        if actual != expected:
            raise ValueError(f"fragment mismatch {name}: {actual}")
        print(f"PIN {name} {actual}")
        out[name] = data.decode("utf-8")
    return out

def build_module(name, fragments, evidence_text):
    mod = types.ModuleType(name)
    sys.modules[name] = mod
    mod.__dict__.update(
        dataclass=dataclass, asdict=asdict, combinations=combinations,
        Fraction=Fraction, comb=comb, sha256=sha256, json=json,
    )
    exec(compile(fragments["strategy.pyfrag"], "strategy.pyfrag", "exec"), mod.__dict__)
    exec(compile(evidence_text, "evidence-candidate.pyfrag", "exec"), mod.__dict__)
    exec(compile(fragments["learning.pyfrag"], "learning.pyfrag", "exec"), mod.__dict__)
    return mod

def train_rows(mod):
    return tuple(
        mod.Episode(f"train-{i}", "train-family", mod.CONTRACT,
                    frozenset({"slack"}) if i < 2 else frozenset(),
                    i >= 2, True, False, False, False)
        for i in range(4)
    )

def duplicate_holdout(mod):
    return (
        mod.Episode("hold-1", "shared-holdout-family", mod.CONTRACT,
                    frozenset({"slack"}), False, True, False, False, False),
        mod.Episode("hold-2", "shared-holdout-family", mod.CONTRACT,
                    frozenset(), True, False, False, False, False),
    )

def unique_holdout(mod):
    return (
        mod.Episode("hold-1", "holdout-family-1", mod.CONTRACT,
                    frozenset({"slack"}), False, True, False, False, False),
        mod.Episode("hold-2", "holdout-family-2", mod.CONTRACT,
                    frozenset(), True, False, False, False, False),
    )

class FamilyGuardRegression(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fragments = load_fragments()
        base = cls.fragments["evidence.pyfrag"]
        expected = base.replace(
            '    used = set(discovery["parents"])\n',
            '    used = set(discovery["parents"])\n    holdout_families = set()\n', 1,
        ).replace(
            '            and e.family not in discovery["families"]\n',
            '            and e.family not in discovery["families"]\n            and e.family not in holdout_families\n', 1,
        ).replace(
            '        used.add(e.origin)\n',
            '        used.add(e.origin)\n        holdout_families.add(e.family)\n', 1,
        )
        candidate_bytes = (ROOT / "evidence_family_guard.pyfrag").read_bytes()
        assert candidate_bytes.decode("utf-8") == expected
        cls.baseline_evidence = base
        cls.candidate_evidence = candidate_bytes.decode("utf-8")
        cls.candidate_blob = git_blob(candidate_bytes)
        cls.baseline = build_module("r08_mixed_baseline", cls.fragments, base)
        cls.candidate = build_module("r08_mixed_candidate", cls.fragments, cls.candidate_evidence)
        cls.baseline_train = train_rows(cls.baseline)
        cls.candidate_train = train_rows(cls.candidate)
        cls.baseline_locked = cls.baseline.learn(cls.baseline_train)
        cls.candidate_locked = cls.candidate.learn(cls.candidate_train)
        print("CANDIDATE_EVIDENCE_GIT_BLOB", cls.candidate_blob)
        print("PATCH_SCOPE=transfer_only; validate_and_learning_fragments_unchanged")

    def test_baseline_counterexample_reproduces_duplicate_family_acceptance(self):
        result = self.baseline.transfer(
            self.baseline_locked["discovery"], self.baseline_locked["index"],
            duplicate_holdout(self.baseline),
        )
        self.assertEqual(result["n"], 2)
        self.assertEqual(result["applied"], 1)
        print("BASELINE_DUPLICATE_FAMILY_ACCEPTED CONFIRMED")

    def test_candidate_rejects_duplicate_family(self):
        with self.assertRaisesRegex(ValueError, "leakage or drift"):
            self.candidate.transfer(
                self.candidate_locked["discovery"], self.candidate_locked["index"],
                duplicate_holdout(self.candidate),
            )
        print("CANDIDATE_DUPLICATE_FAMILY_REJECTED PASS")

    def test_candidate_accepts_unique_families(self):
        result = self.candidate.transfer(
            self.candidate_locked["discovery"], self.candidate_locked["index"],
            unique_holdout(self.candidate),
        )
        self.assertEqual((result["n"], result["applied"], result["wins"], result["losses"]), (2, 1, 1, 0))
        self.assertIs(result["promotion"], False)
        print("CANDIDATE_UNIQUE_FAMILY_POSITIVE_CONTROL PASS")

    def test_critical_veto_suppresses_conditional_p(self):
        row = self.candidate.Episode(
            "critical-1", "critical-family", self.candidate.CONTRACT,
            frozenset({"slack"}), False, True, False, False, True,
        )
        result = self.candidate.validate(
            self.candidate_train, self.candidate_locked, (row,), independent=True, frozen=True,
        )
        self.assertEqual(result["status"], "VETO")
        self.assertEqual(result["critical"], 1)
        self.assertIsNone(result["conditional_p"])
        self.assertIs(result["promotion"], False)
        print("CRITICAL_VETO_NO_P_VALUE PASS")

def main():
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(FamilyGuardRegression)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        raise SystemExit(1)
    print(f"SUMMARY family_guard={result.testsRun}/{result.testsRun} critical_veto=PASS baseline_counterexample=REPRODUCED")
    print("LIMITATION=synthetic DEV only; family-label uniqueness does not prove true independence")

if __name__ == "__main__":
    print("PYTHON", sys.version.split()[0])
    main()
