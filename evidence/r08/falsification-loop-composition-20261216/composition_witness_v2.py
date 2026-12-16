#!/usr/bin/env python3
"""R08 post-review F01/C11 composition witness; synthetic DEV only."""
from pathlib import Path
import hashlib, platform, sys, types, unittest

ROOT = Path(__file__).resolve().parent
SRC = ROOT.parent / "falsification-loop-20261216"
SCIENCE_BLOB = "71a281f1179d338ce9fe873266b0b865b94824fa"
STRATEGY_SHA256 = "f5e90e835239566815972e37b94442d36b30ea5f3f5de8667df551732c5b0784"

def git_blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()

science_bytes = (SRC / "science.py").read_bytes()
strategy_bytes = (SRC / "strategy.pyfrag").read_bytes()
assert git_blob(science_bytes) == SCIENCE_BLOB
assert hashlib.sha256(strategy_bytes).hexdigest() == STRATEGY_SHA256

pkg = types.ModuleType("astra2"); pkg.__path__ = []; sys.modules["astra2"] = pkg
st = types.ModuleType("astra2.strategy"); st.__package__ = "astra2"; sys.modules["astra2.strategy"] = st
exec(compile(strategy_bytes.decode(), "astra2/strategy.pyfrag", "exec"), st.__dict__)
sc = types.ModuleType("astra2.science"); sc.__package__ = "astra2"; sys.modules["astra2.science"] = sc
exec(compile(science_bytes.decode(), "astra2/science.py", "exec"), sc.__dict__)

MODELS = {
    "mediator": {"load": ((), (True,)), "queue": (("load",), (False, True)),
                 "late": (("queue",), (False, True)), "noise": ((), (False,))},
    "common_cause": {"load": ((), (True,)), "queue": (("load",), (False, True)),
                     "late": (("load",), (False, True)), "noise": ((), (False,))},
}
OBSERVED = {"load": True, "queue": True, "late": True}
EXPERIMENTS = {"queue_cut": ({"queue": False}, "late", 1),
               "placebo_noise": ({"noise": True}, "late", 1)}

def truth(cause, intervention):
    load = True
    queue = intervention.get("queue", load)
    noise = intervention.get("noise", False)
    return {"load": load, "queue": queue, "noise": noise,
            "late": queue if cause == "mediator" else load}

def result(status, selection, **extra):
    out = {"status": status, "selection": selection, "selected_design": None,
           "primary_predictions": {}, "primary_report": {}, "placebo_predictions": {},
           "placebo_report": {}, "placebo_veto": False, "placebo_unknown": False,
           "survivors": [], "winner": None, "primary_confirmation": False,
           "execution_authorized": False, "promotion": False}
    out.update(extra)
    return out

def compose(models, observed, experiments, budget, primary_outcome, placebo_outcome):
    selection = sc.discriminate(models, observed, experiments, budget)
    if not selection["compatible"]:
        return result("MODEL_MISS", selection)
    if "placebo_noise" not in experiments:
        return result("UNKNOWN", selection, placebo_unknown=True)

    p_int, p_read, _ = experiments["placebo_noise"]
    p_key = f"placebo_noise:{p_read}"
    p_predictions = {name: {p_key: sc.predict(models[name], p_int)[p_read]}
                     for name in selection["compatible"]}
    p_report = sc.falsifiers(p_predictions, {p_key: placebo_outcome})
    p_veto = any(row["contradicted"] for row in p_report.values())
    p_unknown = any(row["unknown"] for row in p_report.values())
    common = {"placebo_predictions": p_predictions, "placebo_report": p_report,
              "placebo_veto": p_veto, "placebo_unknown": p_unknown}

    designs = selection["designs"]
    if not designs:
        return result("VETO" if p_veto else "NO_WINNER", selection, **common)
    if len(designs) != 1:
        return result("VETO" if p_veto else "UNKNOWN", selection, **common)

    selected = designs[0]
    intervention, read, _ = experiments[selected]
    key = f"{selected}:{read}"
    # Predictions are derived from the actual selected design, not a static map.
    predictions = {name: {key: sc.predict(models[name], intervention)[read]}
                   for name in selection["compatible"]}
    report = sc.falsifiers(predictions, {key: primary_outcome})
    survivors = [name for name, row in report.items()
                 if not row["contradicted"] and not row["unknown"]]
    if p_veto:
        status, survivors = "VETO", []
    elif type(primary_outcome) is not bool or p_unknown:
        status, survivors = "UNKNOWN", []
    else:
        status = "CONDITIONAL_ONLY"
    return result(status, selection, selected_design=selected,
                  primary_predictions=predictions, primary_report=report,
                  survivors=survivors, **common)

def run_case(cause):
    primary = truth(cause, EXPERIMENTS["queue_cut"][0])["late"]
    placebo = truth(cause, EXPERIMENTS["placebo_noise"][0])["late"]
    return compose(MODELS, OBSERVED, EXPERIMENTS, 1, primary, placebo)


class Composition(unittest.TestCase):
    def test_selected_design_predict_falsifiers_mediator(self):
        r = run_case("mediator")
        self.assertEqual(r["selection"]["designs"], ["queue_cut"])
        self.assertEqual(r["selected_design"], "queue_cut")
        self.assertEqual(r["primary_predictions"], {
            "mediator": {"queue_cut:late": False}, "common_cause": {"queue_cut:late": True}})
        self.assertEqual(r["primary_report"]["common_cause"]["contradicted"], ["queue_cut:late"])
        self.assertEqual(r["survivors"], ["mediator"])
        self.assertFalse(r["execution_authorized"])
        print("MEDIATOR selected→predict→falsifiers PASS")

    def test_selected_design_predict_falsifiers_common_cause(self):
        r = run_case("common_cause")
        self.assertEqual(r["primary_report"]["mediator"]["contradicted"], ["queue_cut:late"])
        self.assertEqual(r["survivors"], ["common_cause"])
        self.assertFalse(r["execution_authorized"])
        print("COMMON_CAUSE selected→predict→falsifiers PASS")

    def test_missing_primary_outcome_unknown(self):
        r = compose(MODELS, OBSERVED, EXPERIMENTS, 1, None, True)
        self.assertEqual(r["status"], "UNKNOWN")
        self.assertTrue(all("queue_cut:late" in x["unknown"] for x in r["primary_report"].values()))
        self.assertEqual(r["survivors"], [])
        self.assertFalse(r["execution_authorized"])
        print("MISSING_PRIMARY UNKNOWN")

    def test_placebo_failure_aggregates_veto(self):
        r = compose(MODELS, OBSERVED, EXPERIMENTS, 1, False, False)
        self.assertTrue(all("placebo_noise:late" in x["contradicted"] for x in r["placebo_report"].values()))
        self.assertTrue(r["placebo_veto"])
        self.assertEqual(r["status"], "VETO")
        self.assertEqual(r["survivors"], [])
        self.assertIsNone(r["winner"])
        self.assertFalse(r["primary_confirmation"])
        self.assertFalse(r["execution_authorized"])
        self.assertFalse(r["promotion"])
        print("PLACEBO_FAILURE aggregate=VETO both_models=2")

    def test_placebo_only_no_winner(self):
        only = {"placebo_noise": EXPERIMENTS["placebo_noise"]}
        r = compose(MODELS, OBSERVED, only, 1, None, True)
        self.assertEqual(r["selection"]["designs"], [])
        self.assertEqual(r["status"], "NO_WINNER")
        self.assertIsNone(r["selected_design"])
        self.assertFalse(r["execution_authorized"])
        print("PLACEBO_ONLY NO_WINNER")

    def test_incompatible_baseline_model_miss(self):
        r = compose(MODELS, {"load": False}, EXPERIMENTS, 1, False, True)
        self.assertEqual(r["status"], "MODEL_MISS")
        self.assertFalse(r["execution_authorized"])
        print("BASELINE MODEL_MISS")

    def test_zero_budget_no_design(self):
        r = compose(MODELS, OBSERVED, EXPERIMENTS, 0, None, True)
        self.assertEqual(r["selection"]["designs"], [])
        self.assertEqual(r["status"], "NO_WINNER")
        self.assertFalse(r["execution_authorized"])
        print("ZERO_BUDGET NO_WINNER")

    def test_missing_placebo_outcome_unknown(self):
        r = compose(MODELS, OBSERVED, EXPERIMENTS, 1, False, None)
        self.assertEqual(r["status"], "UNKNOWN")
        self.assertTrue(all("placebo_noise:late" in x["unknown"] for x in r["placebo_report"].values()))
        self.assertEqual(r["survivors"], [])
        self.assertIsNone(r["winner"])
        self.assertFalse(r["primary_confirmation"])
        self.assertFalse(r["execution_authorized"])
        self.assertFalse(r["promotion"])
        print("MISSING_PLACEBO_OUTCOME UNKNOWN_NO_WINNER_NO_PROMOTION")

    def test_missing_placebo_control_fails_closed(self):
        no_placebo = {"queue_cut": EXPERIMENTS["queue_cut"]}
        r = compose(MODELS, OBSERVED, no_placebo, 1, False, None)
        self.assertEqual(r["status"], "UNKNOWN")
        self.assertIsNone(r["selected_design"])
        self.assertEqual(r["primary_predictions"], {})
        self.assertTrue(r["placebo_unknown"])
        self.assertFalse(r["execution_authorized"])
        print("MISSING_PLACEBO_CONTROL UNKNOWN_FAIL_CLOSED")

    def test_multiple_equivalent_designs_do_not_pick_arbitrarily(self):
        ambiguous = {"queue_cut": EXPERIMENTS["queue_cut"],
                     "queue_cut_alias": EXPERIMENTS["queue_cut"],
                     "placebo_noise": EXPERIMENTS["placebo_noise"]}
        r = compose(MODELS, OBSERVED, ambiguous, 1, False, True)
        self.assertEqual(r["selection"]["designs"], ["queue_cut", "queue_cut_alias"])
        self.assertEqual(r["status"], "UNKNOWN")
        self.assertIsNone(r["selected_design"])
        self.assertEqual(r["primary_predictions"], {})
        self.assertFalse(r["execution_authorized"])
        print("MULTIPLE_DESIGNS UNKNOWN_NO_ARBITRARY_PICK")

if __name__ == "__main__":
    print("PYTHON", platform.python_version())
    print("SCIENCE_GIT_BLOB", git_blob(science_bytes))
    print("STRATEGY_FRAGMENT_SHA256", hashlib.sha256(strategy_bytes).hexdigest())
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(Composition)
    run = unittest.TextTestRunner(verbosity=2).run(suite)
    print("SUMMARY tests={} failures={} errors={}".format(run.testsRun, len(run.failures), len(run.errors)))
    raise SystemExit(0 if run.wasSuccessful() else 1)
