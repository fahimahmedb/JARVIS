#!/usr/bin/env python3
"""Scratch-only composition of the R08 shape guard with the R09 cache candidate."""
from graphlib import TopologicalSorter
from pathlib import Path
from random import Random
import runpy
import time
import statistics
import json
import hashlib
import sys
import platform

ctx = runpy.run_path(str(Path(__file__).with_name("partition_challenge.py")))
HELPERS = ctx["HELPERS"]
SCIENCE = ctx["SCIENCE"]
CANDIDATE = ctx["CANDIDATE"]
oracle_discriminate = ctx["oracle_discriminate"]
base_models = ctx["models"]
base_observed = ctx["observed"]
base_experiments = ctx["experiments"]
base_oracle = ctx["oracle"]

R08_PATCH_BLOB = "220604f277f6cac1cae688257813daa7ed70a891"
GUARD = "require(all(type(m) is dict for m in models.values()))"
SCIENCE_GUARDED = SCIENCE.replace(
    "    variables = next(iter(models.values())).keys()",
    "    " + GUARD + "\n    variables = next(iter(models.values())).keys()"
)
CANDIDATE_GUARDED = CANDIDATE.replace(
    "        variables = next(iter(models.values())).keys()",
    "        " + GUARD + "\n        variables = next(iter(models.values())).keys()"
)
if SCIENCE_GUARDED == SCIENCE or CANDIDATE_GUARDED == CANDIDATE:
    raise AssertionError("R08_GUARD_INSERTION_FAILED")

ns = {"TopologicalSorter": TopologicalSorter}
exec(compile(HELPERS + "\n" + SCIENCE_GUARDED, "pinned_science_with_r08_guard", "exec"), ns)
guarded_baseline = ns["discriminate"]
guarded_predict = ns["predict"]
candidate_ns = {}
exec(compile(CANDIDATE_GUARDED, "r09_candidate_with_r08_guard", "exec"), candidate_ns)
guarded_candidate, guarded_candidate_predict = candidate_ns["build_candidate"](ns)

oracle = oracle_discriminate(base_models, base_observed, base_experiments, 4)
assert guarded_baseline(base_models, base_observed, base_experiments, 4) == oracle
assert guarded_candidate(base_models, base_observed, base_experiments, 4) == oracle

class ModelDict(dict):
    pass
valid_model = {"A": ((), (False,)), "B": (("A",), (False, True))}
bad_model_sets = [
    {"M1": None},
    {"M1": valid_model, "M2": None},
    {"M1": []},
    {"M1": ModelDict(valid_model)},
]
refusal_rows = []
for index, bad_models in enumerate(bad_model_sets):
    outcomes = []
    for fn in (guarded_baseline, guarded_candidate):
        try:
            fn(bad_models, {"B": False}, {"probe": ({"A": True}, "B", 1)}, 1)
            outcomes.append(("RETURN", None))
        except Exception as exc:
            outcomes.append((type(exc).__name__, str(exc)))
    if outcomes[0] != outcomes[1] or outcomes[0][0] != "ValueError":
        raise AssertionError(("REFUSAL_PARITY", index, outcomes))
    refusal_rows.append({"case": index, "outcome": outcomes[0]})

rng = Random(20261217)
for case in range(64):
    nmodels = rng.randint(3, 10)
    modelset = {}
    for m in range(nmodels):
        out = tuple(bool(rng.getrandbits(1)) for _ in range(3))
        modelset[f"M{m}"] = {
            "A": ((), (False,)),
            "B": ((), (False,)),
            "C": (("A", "B"), (False, out[0], out[1], out[2])),
        }
    exps = {
        "A1B0": ({"A": True, "B": False}, "C", 0),
        "A0B1": ({"A": False, "B": True}, "C", 1),
        "A1B1": ({"A": True, "B": True}, "C", 2),
        "NOOP": ({"A": False, "B": False}, "C", 3),
    }
    oracle_case = oracle_discriminate(modelset, {"A": False, "B": False}, exps, 2)
    if not oracle_case["partitions"]:
        raise AssertionError(("NO_NONTRIVIAL_PARTITION", case))
    if guarded_baseline(modelset, {"A": False, "B": False}, exps, 2) != oracle_case:
        raise AssertionError(("GUARDED_BASELINE_ORACLE", case))
    if guarded_candidate(modelset, {"A": False, "B": False}, exps, 2) != oracle_case:
        raise AssertionError(("GUARDED_CANDIDATE_ORACLE", case))

for _ in range(5):
    guarded_baseline(base_models, base_observed, base_experiments, 4)
    guarded_candidate(base_models, base_observed, base_experiments, 4)

b_times, c_times, paired = [], [], []
for index in range(120):
    if index % 2 == 0:
        start = time.perf_counter_ns()
        rb = guarded_baseline(base_models, base_observed, base_experiments, 4)
        bt = (time.perf_counter_ns() - start) / 1e6
        start = time.perf_counter_ns()
        rc = guarded_candidate(base_models, base_observed, base_experiments, 4)
        ct = (time.perf_counter_ns() - start) / 1e6
    else:
        start = time.perf_counter_ns()
        rc = guarded_candidate(base_models, base_observed, base_experiments, 4)
        ct = (time.perf_counter_ns() - start) / 1e6
        start = time.perf_counter_ns()
        rb = guarded_baseline(base_models, base_observed, base_experiments, 4)
        bt = (time.perf_counter_ns() - start) / 1e6
    if rb != rc or rc != oracle:
        raise AssertionError("TIMING_RESULT_DIVERGENCE")
    b_times.append(bt)
    c_times.append(ct)
    paired.append((bt - ct) / bt * 100)

p95 = lambda xs: sorted(xs)[int(.95 * (len(xs) - 1))]
bm, cm = statistics.median(b_times), statistics.median(c_times)
print(json.dumps({
    "result": "PASS_SCOPE_SCRATCH_COMPOSITION_ONLY",
    "runtime": sys.version.split()[0],
    "platform": platform.platform(),
    "r08_patch_blob": R08_PATCH_BLOB,
    "guard": GUARD,
    "valid_fixture_oracle_equivalence": "PASS",
    "new_seeded_valid_oracle_cases": 64,
    "malformed_model_cases": refusal_rows,
    "candidate_baseline_refusal_parity": "PASS",
    "execution_authorized": False,
    "guarded_discriminating_timing": {
        "pairs": 120,
        "paired_wins": sum(c < b for b, c in zip(b_times, c_times)),
        "baseline_median_ms": round(bm, 6),
        "candidate_median_ms": round(cm, 6),
        "median_gain_pct": round((bm - cm) / bm * 100, 2),
        "median_paired_gain_pct": round(statistics.median(paired), 2),
        "baseline_p95_ms": round(p95(b_times), 6),
        "candidate_p95_ms": round(p95(c_times), 6),
        "saved_ms_per_call": round(bm - cm, 6)
    },
    "source_sha256": {
        "helpers": hashlib.sha256(HELPERS.encode()).hexdigest(),
        "science_original": hashlib.sha256(SCIENCE.encode()).hexdigest(),
        "candidate_original": hashlib.sha256(ctx["MODULE_CANDIDATE"].encode()).hexdigest(),
        "science_guarded": hashlib.sha256(SCIENCE_GUARDED.encode()).hexdigest(),
        "candidate_guarded": hashlib.sha256(CANDIDATE_GUARDED.encode()).hexdigest()
    }
}, sort_keys=True, indent=2))
