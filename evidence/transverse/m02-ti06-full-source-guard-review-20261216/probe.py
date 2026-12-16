#!/usr/bin/env python3
"""Independent, scratch-only TI06 review. Run from a clone with the pinned commits fetched."""
import copy
import hashlib
import json
import math
import subprocess

SOURCE_COMMIT = "8974c53e76245f7ddee287c9dbf49cb68de9e79d"
SOURCE_PATH = "evidence/oracle/m02/ti06-context-cache-memory-evidence-contract-20261216/challenge.py"
SOURCE_BLOB = "d6d6b04428c594b593fa32596186c685f57ad604"
SOURCE_SHA256 = "082b9a5e4d214cbae8107a012088784c048d4a1c7a9f5a0f8243501e625b3bb4"

V2_COMMIT = "44ee964f297e937e8518c4e155d5e3d04725d911"
V2_PATH = "evidence/oracle/m02/ti06-malformed-run-shape-candidate-v2-20261216/shape_guard_v2.py"
V2_BLOB = "50b7118abd7e79166bd5be1214a9332f1dddf66f"

def git_show(commit, path, expected_blob):
    raw = subprocess.run(
        ["git", "show", f"{commit}:{path}"],
        check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE
    ).stdout
    actual = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
    assert actual == expected_blob, (actual, expected_blob)
    return raw

raw = git_show(SOURCE_COMMIT, SOURCE_PATH, SOURCE_BLOB)
assert hashlib.sha256(raw).hexdigest() == SOURCE_SHA256
source = raw.decode("utf-8")

v2_raw = git_show(V2_COMMIT, V2_PATH, V2_BLOB)
v2_source = v2_raw.decode("utf-8")

# Reproduce the exact two shape guards used by the M02 full-source composition.
run_needle = 'def check_run(r):\n    for k in ("run_id", "case_id", "condition", "model_id", "runtime_id"):'
pair_needle = '    b, c = p["baseline"], p["candidate"]\n    for r in (b, c):'
assert source.count(run_needle) == 1
assert source.count(pair_needle) == 1
patched = source.replace(
    run_needle,
    'def check_run(r):\n    if not isinstance(r, dict): return "UNKNOWN_RUN_SHAPE"\n    for k in ("run_id", "case_id", "condition", "model_id", "runtime_id"):',
    1
)
patched = patched.replace(
    pair_needle,
    '    b, c = p["baseline"], p["candidate"]\n    if not isinstance(b, dict) or not isinstance(c, dict): return "UNKNOWN_RUN_SHAPE"\n    for r in (b, c):',
    1
)
assert patched != source

ns = {}
exec(compile(patched, "ti06_full_source_with_shape_guards.py", "exec"), ns)
ns["main"]()

pair = {"baseline": ns["run"]("baseline", "none"),
        "candidate": ns["run"]("candidate", "cache")}
shape_cases = [
    ("null_run", lambda: ns["check_run"](None), "UNKNOWN_RUN_SHAPE"),
    ("list_run", lambda: ns["check_run"]([]), "UNKNOWN_RUN_SHAPE"),
    ("null_baseline", lambda: ns["check_pair"]({"baseline": None, "candidate": pair["candidate"]}), "UNKNOWN_RUN_SHAPE"),
    ("list_baseline", lambda: ns["check_pair"]({"baseline": [], "candidate": pair["candidate"]}), "UNKNOWN_RUN_SHAPE"),
    ("null_candidate", lambda: ns["check_pair"]({"baseline": pair["baseline"], "candidate": None}), "UNKNOWN_RUN_SHAPE"),
    ("list_candidate", lambda: ns["check_pair"]({"baseline": pair["baseline"], "candidate": []}), "UNKNOWN_RUN_SHAPE"),
    ("both_malformed", lambda: ns["check_pair"]({"baseline": None, "candidate": []}), "UNKNOWN_RUN_SHAPE"),
    ("extra_pair_member", lambda: ns["check_pair"]({"baseline": pair["baseline"], "candidate": pair["candidate"], "other": 1}), "UNKNOWN_PAIR_SHAPE"),
]
for name, fn, expected in shape_cases:
    actual = fn()
    assert actual == expected, (name, actual, expected)
print("SHAPE_CASES=8/8")

def source_pair_with_extra(mechanism, other):
    baseline = ns["run"]("baseline", "none")
    candidate = ns["run"]("candidate", mechanism)
    candidate[other] = ns["run"]("candidate", other)[other]
    return {"baseline": baseline, "candidate": candidate}

for mechanism, other in (("cache", "memory"), ("memory", "cache")):
    verdict = ns["check_pair"](source_pair_with_extra(mechanism, other))
    assert verdict == "PASS_EVIDENCE_COMPLETE_NO_PERFORMANCE_CLAIM", (mechanism, other, verdict)
    print(f"SOURCE_MIXED_{mechanism.upper()}_PLUS_{other.upper()}={verdict}")

# Static candidate-v2 pins plus executable mixed-mechanism guard.
v2_ns = {}
exec(compile(v2_source, V2_PATH, "exec"), v2_ns)
for mechanism, other in (("cache", "memory"), ("memory", "cache")):
    baseline = v2_ns["run"]("baseline", "none")
    candidate = v2_ns["run"]("candidate", mechanism)
    candidate[other] = v2_ns["run"]("candidate", other)[other]
    verdict = v2_ns["check_pair"]({"baseline": baseline, "candidate": candidate})
    assert verdict == "UNKNOWN_MULTIPLE_MECHANISMS_NOT_ISOLATED", (mechanism, other, verdict)
    print(f"V2_MIXED_{mechanism.upper()}_PLUS_{other.upper()}={verdict}")

# A 401-digit integer is valid JSON and parses as int; math.isfinite overflows.
cost = json.loads("1" + "0" * 400)
assert type(cost) is int and len(str(cost)) == 401
try:
    ns["check_run"](dict(ns["run"]("baseline", "none"), external_cost_eur=cost))
except OverflowError:
    print("COST_INTEGER_401_DIGITS=OVERFLOWERROR_REPRODUCED")
else:
    raise AssertionError("Expected the current source to expose OverflowError")

print("SOURCE_CHANGE=NONE")
print("MODEL_RUNTIME_BACKEND_ORACLE=NOT_EXERCISED")
print("C2=STOP_NON_EXECUTED")
