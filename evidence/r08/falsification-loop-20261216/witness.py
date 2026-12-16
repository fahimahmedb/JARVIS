#!/usr/bin/env python3
"""Self-contained DEV witness for the preregistered F01/C11 falsification loop."""

from pathlib import Path
import hashlib
import sys
import types
import unittest
import platform

ROOT = Path(__file__).resolve().parent
SCIENCE_GIT_BLOB = "71a281f1179d338ce9fe873266b0b865b94824fa"
STRATEGY_FRAGMENT_SHA256 = "f5e90e835239566815972e37b94442d36b30ea5f3f5de8667df551732c5b0784"
PRE_REGISTERED_SHA256 = "96c684648811f3ea5f5e9f56de8aac752efe3f19e7625d7ccd650590e3705bd9"


def git_blob_sha(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


science_bytes = (ROOT / "science.py").read_bytes()
strategy_bytes = (ROOT / "strategy.pyfrag").read_bytes()
preregistered_bytes = (ROOT / "PRE_REGISTERED.md").read_bytes()

assert git_blob_sha(science_bytes) == SCIENCE_GIT_BLOB
assert hashlib.sha256(strategy_bytes).hexdigest() == STRATEGY_FRAGMENT_SHA256
assert hashlib.sha256(preregistered_bytes).hexdigest() == PRE_REGISTERED_SHA256

# Load the exact pinned science module with only its exact imported helper fragment.
astra2_pkg = types.ModuleType("astra2")
astra2_pkg.__path__ = []
sys.modules["astra2"] = astra2_pkg

strategy_mod = types.ModuleType("astra2.strategy")
strategy_mod.__package__ = "astra2"
sys.modules["astra2.strategy"] = strategy_mod
exec(compile(strategy_bytes.decode("utf-8"), "astra2/strategy.pyfrag", "exec"),
     strategy_mod.__dict__)

science_mod = types.ModuleType("astra2.science")
science_mod.__package__ = "astra2"
sys.modules["astra2.science"] = science_mod
exec(compile(science_bytes.decode("utf-8"), "astra2/science.py", "exec"),
     science_mod.__dict__)


class FalsificationLoop(unittest.TestCase):
    def setUp(self):
        self.models = {
            "mediator": {
                "load": ((), (True,)),
                "queue": (("load",), (False, True)),
                "late": (("queue",), (False, True)),
                "noise": ((), (False,)),
            },
            "common_cause": {
                "load": ((), (True,)),
                "queue": (("load",), (False, True)),
                "late": (("load",), (False, True)),
                "noise": ((), (False,)),
            },
        }
        self.observed = {"load": True, "queue": True, "late": True}
        self.experiments = {
            "queue_cut": ({"queue": False}, "late", 1),
            "placebo_noise": ({"noise": True}, "late", 1),
        }
        self.predictions = {
            "mediator": {
                "queue_cut_late": False,
                "placebo_late": True,
                "delayed_late": False,
            },
            "common_cause": {
                "queue_cut_late": True,
                "placebo_late": True,
                "delayed_late": True,
            },
        }

    @staticmethod
    def truth(cause, intervention):
        # Independent reference implementation; never calls science.predict.
        load = True
        queue = intervention.get("queue", load)
        noise = intervention.get("noise", False)
        late = queue if cause == "mediator" else load
        return {"load": load, "queue": queue, "noise": noise, "late": late}

    def test_primary_design_separates_rivals(self):
        result = science_mod.discriminate(self.models, self.observed,
                                          self.experiments, 1)
        self.assertEqual(result["compatible"], ["common_cause", "mediator"])
        self.assertEqual(result["designs"], ["queue_cut"])
        self.assertEqual(result["partitions"]["queue_cut"], {
            False: ["mediator"], True: ["common_cause"]
        })
        self.assertFalse(result["execution_authorized"])

    def test_model_predictions_match_independent_oracle(self):
        for cause, model in self.models.items():
            for intervention in ({"queue": False}, {"noise": True}):
                self.assertEqual(
                    science_mod.predict(model, intervention),
                    self.truth(cause, intervention),
                )

    def test_mediator_truth_falsifies_common_cause(self):
        outcomes = {
            "queue_cut_late": self.truth("mediator", {"queue": False})["late"],
            "placebo_late": self.truth("mediator", {"noise": True})["late"],
        }
        report = science_mod.falsifiers(self.predictions, outcomes)
        self.assertEqual(report["mediator"]["contradicted"], [])
        self.assertEqual(report["common_cause"]["contradicted"], ["queue_cut_late"])
        self.assertEqual(report["mediator"]["unknown"], ["delayed_late"])

    def test_common_cause_truth_falsifies_mediator(self):
        outcomes = {
            "queue_cut_late": self.truth("common_cause", {"queue": False})["late"],
            "placebo_late": self.truth("common_cause", {"noise": True})["late"],
        }
        report = science_mod.falsifiers(self.predictions, outcomes)
        self.assertEqual(report["common_cause"]["contradicted"], [])
        self.assertEqual(report["mediator"]["contradicted"], ["queue_cut_late"])
        self.assertEqual(report["common_cause"]["unknown"], ["delayed_late"])

    def test_placebo_failure_invalidates_both_models(self):
        report = science_mod.falsifiers(
            self.predictions, {"queue_cut_late": False, "placebo_late": False}
        )
        self.assertTrue(all("placebo_late" in row["contradicted"]
                            for row in report.values()))

    def test_censored_outcome_stays_unknown(self):
        report = science_mod.falsifiers(
            self.predictions, {"queue_cut_late": None, "placebo_late": True}
        )
        self.assertTrue(all("queue_cut_late" in row["unknown"]
                            for row in report.values()))
        self.assertTrue(all(not row["contradicted"] for row in report.values()))

    def test_placebo_alone_is_not_discriminating(self):
        result = science_mod.discriminate(
            self.models, self.observed,
            {"placebo_noise": self.experiments["placebo_noise"]}, 1
        )
        self.assertEqual(result["designs"], [])
        self.assertEqual(result["partitions"], {})

    def test_incompatible_baseline_returns_model_miss(self):
        result = science_mod.discriminate(
            self.models, {"load": False}, self.experiments, 1
        )
        self.assertEqual(result["status"], "MODEL_MISS")
        self.assertEqual(result["designs"], [])

    def test_exhausted_budget_selects_nothing(self):
        result = science_mod.discriminate(
            self.models, self.observed, self.experiments, 0
        )
        self.assertEqual(result["designs"], [])
        self.assertFalse(result["execution_authorized"])


if __name__ == "__main__":
    print("PYTHON", platform.python_version())
    print("SCIENCE_GIT_BLOB", git_blob_sha(science_bytes))
    print("STRATEGY_FRAGMENT_SHA256", hashlib.sha256(strategy_bytes).hexdigest())
    print("PRE_REGISTERED_SHA256", hashlib.sha256(preregistered_bytes).hexdigest())
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(FalsificationLoop)
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(suite)
    print("SUMMARY tests={} failures={} errors={}".format(
        result.testsRun, len(result.failures), len(result.errors)
    ))
    raise SystemExit(0 if result.wasSuccessful() else 1)
