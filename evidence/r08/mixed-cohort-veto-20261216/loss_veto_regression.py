"""R08 DEV-only regression: a VETO must not expose a conditional p-value."""
from dataclasses import dataclass, asdict
from fractions import Fraction
from hashlib import sha1, sha256
from itertools import combinations
from math import comb
from pathlib import Path
import json
import sys
import types
import unittest

ROOT = Path(__file__).resolve().parent
PINS = {
    "learning.pyfrag": "b309c414a7574c3353586c3f979a07d4dd4b4063",
    "evidence.pyfrag": "2017400e576fdba875828985c008c2f082e07ab8",
    "strategy.pyfrag": "b87b73c18389157c0b8dd3d2f1ace903921c953e",
    "learning_loss_veto.pyfrag": "381a81fa8eada5d6c38cd30c004152b84f529ff2",
}

def git_blob(data):
    return sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()

def load(name, expected):
    data = (ROOT / name).read_bytes()
    actual = git_blob(data)
    if actual != expected:
        raise ValueError(f"{name} blob mismatch: {actual} != {expected}")
    print(f"PIN {name} {actual}")
    return data.decode("utf-8")

def build_module(name, learning_text, evidence_text, strategy_text):
    mod = types.ModuleType(name)
    sys.modules[name] = mod
    mod.__dict__.update(dataclass=dataclass, asdict=asdict, combinations=combinations,
                        Fraction=Fraction, comb=comb, sha256=sha256, json=json)
    exec(compile(strategy_text, "strategy.pyfrag", "exec"), mod.__dict__)
    exec(compile(evidence_text, "evidence.pyfrag", "exec"), mod.__dict__)
    exec(compile(learning_text, "learning.pyfrag", "exec"), mod.__dict__)
    return mod

def train_rows(mod):
    return tuple(
        mod.Episode(f"train-{i}", "train-family", mod.CONTRACT,
                    frozenset({"slack"}) if i < 2 else frozenset(),
                    i >= 2, True, False, False, False)
        for i in range(4)
    )

def holdout_rows(mod, mode):
    rows = []
    for i in range(60):
        if i == 0:
            baseline, method, critical = {
                "loss": (True, False, False),
                "win": (False, True, False),
                "critical": (False, True, True),
            }[mode]
            features = frozenset({"slack"})
        else:
            baseline, method, critical = True, True, False
            features = frozenset()
        rows.append(mod.Episode(f"{mode}-{i}", f"{mode}-family-{i}", mod.CONTRACT,
                                features, baseline, method, False, False, critical))
    return tuple(rows)

class LossVetoRegression(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base_learning = load("learning.pyfrag", PINS["learning.pyfrag"])
        cls.evidence = load("evidence.pyfrag", PINS["evidence.pyfrag"])
        cls.strategy = load("strategy.pyfrag", PINS["strategy.pyfrag"])
        cls.candidate_learning = load("learning_loss_veto.pyfrag", PINS["learning_loss_veto.pyfrag"])
        expected = cls.base_learning.replace(
            '    eligible=bool(avoided) and independent is True and frozen is True and not metrics["critical"]\n',
            '    eligible=bool(avoided) and independent is True and frozen is True and not metrics["critical"] and not metrics["losses"]\n',
            1,
        )
        assert cls.candidate_learning == expected
        cls.baseline = build_module("r08_loss_veto_baseline", cls.base_learning, cls.evidence, cls.strategy)
        cls.candidate = build_module("r08_loss_veto_candidate", cls.candidate_learning, cls.evidence, cls.strategy)
        cls.baseline_train = train_rows(cls.baseline)
        cls.candidate_train = train_rows(cls.candidate)
        cls.baseline_locked = cls.baseline.learn(cls.baseline_train)
        cls.candidate_locked = cls.candidate.learn(cls.candidate_train)
        print("PATCH_SCOPE=validate_p_eligibility_only; evidence_and_strategy_unchanged")

    def test_baseline_loss_veto_reproduces_numeric_conditional_p(self):
        result = self.baseline.validate(
            self.baseline_train, self.baseline_locked, holdout_rows(self.baseline, "loss"),
            independent=True, frozen=True,
        )
        self.assertEqual((result["status"], result["losses"], result["avoided"]), ("VETO", 1, 59))
        self.assertAlmostEqual(result["conditional_p"], 0.048494525249423236, places=15)
        self.assertIs(result["promotion"], False)
        print("BASELINE_LOSS_VETO_NUMERIC_P REPRODUCED")

    def test_candidate_loss_veto_suppresses_conditional_p(self):
        result = self.candidate.validate(
            self.candidate_train, self.candidate_locked, holdout_rows(self.candidate, "loss"),
            independent=True, frozen=True,
        )
        self.assertEqual((result["status"], result["losses"], result["avoided"]), ("VETO", 1, 59))
        self.assertIsNone(result["conditional_p"])
        self.assertIs(result["promotion"], False)
        print("CANDIDATE_LOSS_VETO_NO_P PASS")

    def test_candidate_valid_win_retains_same_conditional_p(self):
        base = self.baseline.validate(
            self.baseline_train, self.baseline_locked, holdout_rows(self.baseline, "win"),
            independent=True, frozen=True,
        )
        candidate = self.candidate.validate(
            self.candidate_train, self.candidate_locked, holdout_rows(self.candidate, "win"),
            independent=True, frozen=True,
        )
        self.assertEqual((candidate["status"], candidate["losses"]), ("BELOW_5PCT_ON_ASSUMPTIONS", 0))
        self.assertAlmostEqual(candidate["conditional_p"], base["conditional_p"], places=15)
        print("VALID_WIN_P_VALUE_PRESERVED PASS")

    def test_candidate_critical_veto_remains_without_p(self):
        result = self.candidate.validate(
            self.candidate_train, self.candidate_locked, holdout_rows(self.candidate, "critical"),
            independent=True, frozen=True,
        )
        self.assertEqual((result["status"], result["critical"]), ("VETO", 1))
        self.assertIsNone(result["conditional_p"])
        print("CRITICAL_VETO_NO_P_RETAINED PASS")

def main():
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(LossVetoRegression)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        raise SystemExit(1)
    print(f"SUMMARY loss_veto={result.testsRun}/{result.testsRun}; valid_win_preserved=PASS; promotion=False")
    print("LIMITATION=synthetic DEV only; independent/frozen are fixture inputs, not custody proof")

if __name__ == "__main__":
    print("PYTHON", sys.version.split()[0])
    main()
