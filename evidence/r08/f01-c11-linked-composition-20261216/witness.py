#!/usr/bin/env python3
"""Linked DEV witness for F01/C11: discriminate -> selected design -> predict -> falsifiers.

The source and frozen preregistration are pinned byte-for-byte. The protocol-level
placebo veto is deliberately implemented here as a consumer, not added to Astra.
No intervention is executed; outcomes come only from the independent synthetic truth.
"""
from pathlib import Path
import hashlib
import platform
import sys
import types
import unittest
from unittest.mock import patch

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

astra_pkg = types.ModuleType("astra")
astra_pkg.__path__ = []
sys.modules["astra"] = astra_pkg

strategy_mod = types.ModuleType("astra.strategy")
strategy_mod.__package__ = "astra"
sys.modules["astra.strategy"] = strategy_mod
exec(compile(strategy_bytes.decode("utf-8"), "astra/strategy.pyfrag", "exec"),
     strategy_mod.__dict__)

science_mod = types.ModuleType("astra.science")
science_mod.__package__ = "astra"
sys.modules["astra.science"] = science_mod
exec(compile(science_bytes.decode("utf-8"), "astra/science.py", "exec"),
     science_mod.__dict__)


MODELS = {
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
BASELINE = {"load": True, "queue": True, "late": True}
EXPERIMENTS = {
    "queue_cut": ({"queue": False}, "late", 1),
    "placebo_noise": ({"noise": True}, "late", 1),
}
PLACEBO_INTERVENTION = {"noise": True}
PLACEBO_READ = "late"
PLACEBO_KEY = "placebo_late"


def truth(world, intervention):
    """Independent synthetic oracle; does not call science.predict."""
    load = True
    queue = intervention.get("queue", load)
    noise = intervention.get("noise", False)
    late = queue if world == "mediator" else load
    return {"load": load, "queue": queue, "noise": noise, "late": late}


def linked_evaluate(world, *, observed=None, missing_primary=False,
                    placebo_override=None):
    observed = BASELINE if observed is None else observed
    selection = science_mod.discriminate(MODELS, observed, EXPERIMENTS, 1)
    if selection["status"] == "MODEL_MISS":
        return {
            "status": "MODEL_MISS",
            "selected_design": None,
            "report": None,
            "survivors": [],
            "winner": None,
            "execution_authorized": selection["execution_authorized"],
        }

    if selection["execution_authorized"] is not False:
        raise AssertionError("selection must never authorize execution")
    if len(selection["designs"]) != 1:
        return {
            "status": "NO_UNIQUE_DESIGN",
            "selected_design": None,
            "report": None,
            "survivors": [],
            "winner": None,
            "execution_authorized": False,
        }

    selected_design = selection["designs"][0]
    intervention, readout, _cost = EXPERIMENTS[selected_design]
    primary_key = f"{selected_design}_{readout}"

    # Crucial composition: the returned design determines the intervention;
    # every model prediction is freshly derived through the pinned predict().
    predictions = {}
    for name in selection["compatible"]:
        model = MODELS[name]
        predictions[name] = {
            primary_key: science_mod.predict(model, intervention)[readout],
            PLACEBO_KEY: science_mod.predict(
                model, PLACEBO_INTERVENTION
            )[PLACEBO_READ],
        }

    # The independent truth oracle supplies synthetic observations only.
    outcomes = {
        primary_key: truth(world, intervention)[readout],
        PLACEBO_KEY: truth(world, PLACEBO_INTERVENTION)[PLACEBO_READ],
    }
    if missing_primary:
        outcomes[primary_key] = None
    if placebo_override is not None:
        outcomes[PLACEBO_KEY] = placebo_override

    report = science_mod.falsifiers(predictions, outcomes)

    # The primitive emits per-hypothesis contradictions. The consumer owns the
    # already-preregistered protocol rule: a failed placebo vetoes all winners.
    placebo_veto = any(
        PLACEBO_KEY in row["contradicted"] for row in report.values()
    )
    required_unknown = any(
        primary_key in row["unknown"] or PLACEBO_KEY in row["unknown"]
        for row in report.values()
    )
    if placebo_veto:
        status, survivors = "NO_WINNER_PLACEBO_VETO", []
    elif required_unknown:
        status, survivors = "UNKNOWN_NO_WINNER", []
    else:
        survivors = [
            name for name, row in report.items()
            if not row["contradicted"] and not row["unknown"]
        ]
        status = (
            "CONDITIONAL_SYNTHETIC_SUPPORT"
            if len(survivors) == 1
            else "NO_WINNER"
        )
    winner = survivors[0] if status == "CONDITIONAL_SYNTHETIC_SUPPORT" else None

    return {
        "status": status,
        "selected_design": selected_design,
        "primary_key": primary_key,
        "predictions": predictions,
        "outcomes": outcomes,
        "report": report,
        "survivors": survivors,
        "winner": winner,
        "execution_authorized": selection["execution_authorized"],
    }


class LinkedFalsificationComposition(unittest.TestCase):
    def test_pinned_predict_matches_independent_truth_for_baseline_and_controls(self):
        for world, model in MODELS.items():
            self.assertEqual(science_mod.predict(model, {}), truth(world, {}))
            self.assertEqual(
                science_mod.predict(model, EXPERIMENTS["queue_cut"][0]),
                truth(world, EXPERIMENTS["queue_cut"][0]),
            )
            self.assertEqual(
                science_mod.predict(model, PLACEBO_INTERVENTION),
                truth(world, PLACEBO_INTERVENTION),
            )

    def test_selected_design_flows_through_predict_to_falsifiers_mediator(self):
        result = linked_evaluate("mediator")
        self.assertEqual(result["selected_design"], "queue_cut")
        self.assertEqual(result["predictions"]["mediator"]["queue_cut_late"], False)
        self.assertEqual(result["predictions"]["common_cause"]["queue_cut_late"], True)
        self.assertEqual(result["outcomes"]["queue_cut_late"], False)
        self.assertEqual(result["report"]["common_cause"]["contradicted"],
                         ["queue_cut_late"])
        self.assertEqual(result["survivors"], ["mediator"])
        self.assertEqual(result["winner"], "mediator")
        self.assertEqual(result["status"], "CONDITIONAL_SYNTHETIC_SUPPORT")
        self.assertFalse(result["execution_authorized"])

    def test_selected_design_flows_through_predict_to_falsifiers_common_cause(self):
        result = linked_evaluate("common_cause")
        self.assertEqual(result["selected_design"], "queue_cut")
        self.assertEqual(result["outcomes"]["queue_cut_late"], True)
        self.assertEqual(result["report"]["mediator"]["contradicted"],
                         ["queue_cut_late"])
        self.assertEqual(result["survivors"], ["common_cause"])
        self.assertEqual(result["winner"], "common_cause")
        self.assertEqual(result["status"], "CONDITIONAL_SYNTHETIC_SUPPORT")
        self.assertFalse(result["execution_authorized"])

    def test_missing_primary_observation_is_unknown_and_never_a_winner(self):
        result = linked_evaluate("mediator", missing_primary=True)
        self.assertEqual(result["status"], "UNKNOWN_NO_WINNER")
        self.assertEqual(result["survivors"], [])
        self.assertIsNone(result["winner"])
        self.assertTrue(all(
            "queue_cut_late" in row["unknown"]
            for row in result["report"].values()
        ))
        self.assertFalse(result["execution_authorized"])

    def test_placebo_failure_vetoes_apparent_primary_winner(self):
        result = linked_evaluate("mediator", placebo_override=False)
        self.assertEqual(result["report"]["common_cause"]["contradicted"],
                         ["placebo_late", "queue_cut_late"])
        self.assertEqual(result["report"]["mediator"]["contradicted"],
                         ["placebo_late"])
        self.assertEqual(result["status"], "NO_WINNER_PLACEBO_VETO")
        self.assertEqual(result["survivors"], [])
        self.assertIsNone(result["winner"])
        self.assertFalse(result["execution_authorized"])

    def test_incompatible_baseline_stops_before_falsifier_composition(self):
        result = linked_evaluate("mediator", observed={"load": False})
        self.assertEqual(result["status"], "MODEL_MISS")
        self.assertIsNone(result["selected_design"])
        self.assertIsNone(result["report"])
        self.assertEqual(result["survivors"], [])
        self.assertIsNone(result["winner"])
        self.assertFalse(result["execution_authorized"])

    def test_zero_budget_produces_no_design_and_no_execution_authority(self):
        selection = science_mod.discriminate(MODELS, BASELINE, EXPERIMENTS, 0)
        self.assertEqual(selection["designs"], [])
        self.assertFalse(selection["execution_authorized"])

    def test_non_discriminating_selected_design_does_not_create_a_winner(self):
        # Challenge: if a consumer supplied a placebo-only selection, the
        # linked path must derive predictions from that exact selected design,
        # not reuse the former hard-coded queue_cut predictions.
        placebo_only = {
            "compatible": ["common_cause", "mediator"],
            "designs": ["placebo_noise"],
            "execution_authorized": False,
            "status": "CONDITIONAL_ONLY",
        }
        with patch.object(science_mod, "discriminate", return_value=placebo_only):
            result = linked_evaluate("mediator")
        self.assertEqual(result["selected_design"], "placebo_noise")
        self.assertEqual(
            result["predictions"]["mediator"]["placebo_noise_late"], True
        )
        self.assertEqual(
            result["predictions"]["common_cause"]["placebo_noise_late"], True
        )
        self.assertEqual(result["status"], "NO_WINNER")
        self.assertEqual(result["survivors"], ["common_cause", "mediator"])
        self.assertIsNone(result["winner"])
        self.assertFalse(result["execution_authorized"])


if __name__ == "__main__":
    print("PYTHON", platform.python_version())
    print("SCIENCE_GIT_BLOB", git_blob_sha(science_bytes))
    print("STRATEGY_FRAGMENT_SHA256", hashlib.sha256(strategy_bytes).hexdigest())
    print("PRE_REGISTERED_SHA256", hashlib.sha256(preregistered_bytes).hexdigest())
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(
        LinkedFalsificationComposition
    )
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(suite)
    print("SUMMARY tests={} failures={} errors={}".format(
        result.testsRun, len(result.failures), len(result.errors)
    ))
    raise SystemExit(0 if result.wasSuccessful() else 1)
