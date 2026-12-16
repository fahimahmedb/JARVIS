#!/usr/bin/env python3
"""Scratch-only minimal TI06 correction against pinned synthetic source."""
import json
import hashlib
import subprocess

COMMIT = "8974c53e76245f7ddee287c9dbf49cb68de9e79d"
PATH = "evidence/oracle/m02/ti06-context-cache-memory-evidence-contract-20261216/challenge.py"
BLOB = "d6d6b04428c594b593fa32596186c685f57ad604"
SHA256 = "082b9a5e4d214cbae8107a012088784c048d4a1c7a9f5a0f8243501e625b3bb4"

raw = subprocess.run(["git", "show", f"{COMMIT}:{PATH}"], check=True,
                     stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout
blob = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
assert blob == BLOB
assert hashlib.sha256(raw).hexdigest() == SHA256
source = raw.decode("utf-8")

cost_old = '    if type(cost) not in (int, float) or not math.isfinite(cost): return "UNKNOWN_COST_ACCOUNTING"\n    if cost != 0.0: return "BLOCK_NONZERO_EXTERNAL_COST"'
cost_new = '''    if type(cost) is int:
        if cost != 0: return "BLOCK_NONZERO_EXTERNAL_COST"
    elif type(cost) is float:
        if not math.isfinite(cost): return "UNKNOWN_COST_ACCOUNTING"
        if cost != 0.0: return "BLOCK_NONZERO_EXTERNAL_COST"
    else:
        return "UNKNOWN_COST_ACCOUNTING"'''
cache_old = '    elif m == "cache":\n        c = r.get("cache")'
cache_new = '    elif m == "cache":\n        if "memory" in r: return "UNKNOWN_MULTIPLE_MECHANISMS_NOT_ISOLATED"\n        c = r.get("cache")'
memory_old = '    elif m == "memory":\n        x = r.get("memory")'
memory_new = '    elif m == "memory":\n        if "cache" in r: return "UNKNOWN_MULTIPLE_MECHANISMS_NOT_ISOLATED"\n        x = r.get("memory")'

for old in (cost_old, cache_old, memory_old):
    assert source.count(old) == 1
patched = source.replace(cost_old, cost_new, 1)
patched = patched.replace(cache_old, cache_new, 1)
patched = patched.replace(memory_old, memory_new, 1)

run_needle = 'def check_run(r):\n    for k in ("run_id", "case_id", "condition", "model_id", "runtime_id"):'
pair_needle = '    b, c = p["baseline"], p["candidate"]\n    for r in (b, c):'
assert patched.count(run_needle) == 1 and patched.count(pair_needle) == 1
patched = patched.replace(
    run_needle,
    'def check_run(r):\n    if not isinstance(r, dict): return "UNKNOWN_RUN_SHAPE"\n    for k in ("run_id", "case_id", "condition", "model_id", "runtime_id"):',
    1
)
patched = patched.replace(
    pair_needle,
    '    b, c = p["baseline"], p["candidate"]\n    if not isinstance(b, dict) or not isinstance(c, dict): return "UNKNOWN_RUN_SHAPE"\n    for r in (b, c):',
    1
)

ns = {}
exec(compile(patched, "ti06_minimal_correction_scratch.py", "exec"), ns)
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
assert all(fn() == expected for _, fn, expected in shape_cases)

for mechanism, other in (("cache", "memory"), ("memory", "cache")):
    p = {"baseline": ns["run"]("baseline", "none"),
         "candidate": ns["run"]("candidate", mechanism)}
    p["candidate"][other] = ns["run"]("candidate", other)[other]
    assert ns["check_pair"](p) == "UNKNOWN_MULTIPLE_MECHANISMS_NOT_ISOLATED"

huge = json.loads("1" + "0" * 400)
cost_cases = [
    (huge, "BLOCK_NONZERO_EXTERNAL_COST"),
    (0, "PASS_EVIDENCE_COMPLETE"),
    (0.0, "PASS_EVIDENCE_COMPLETE"),
    (0.01, "BLOCK_NONZERO_EXTERNAL_COST"),
    (float("inf"), "UNKNOWN_COST_ACCOUNTING"),
    (True, "UNKNOWN_COST_ACCOUNTING"),
]
for value, expected in cost_cases:
    actual = ns["check_run"](dict(ns["run"]("baseline", "none"), external_cost_eur=value))
    assert actual == expected, (type(value).__name__, actual, expected)

print("MINIMAL_CORRECTION=PASS")
print("ORIGINAL_REGRESSION_CASES=15/15")
print("ORIGINAL_ADVERSARIAL_MUTATIONS=7/7")
print("MALFORMED_SHAPE_CASES=8/8")
print("MIXED_MECHANISM_BOTH_DIRECTIONS=2/2_REJECTED")
print("COST_CASES=6/6_STRUCTURED_VERDICTS")
print("SOURCE_CHANGE=NONE_SCRATCH_ONLY")
print("C2=STOP_NON_EXECUTED")
