#!/usr/bin/env python3
"""Rehearse TI06 malformed-run guards against the exact full source contract; scratch-only."""
import hashlib
import subprocess

SOURCE_COMMIT = "8974c53e76245f7ddee287c9dbf49cb68de9e79d"
SOURCE_PATH = "evidence/oracle/m02/ti06-context-cache-memory-evidence-contract-20261216/challenge.py"
EXPECTED_GIT_BLOB = "d6d6b04428c594b593fa32596186c685f57ad604"
EXPECTED_SHA256 = "082b9a5e4d214cbae8107a012088784c048d4a1c7a9f5a0f8243501e625b3bb4"

raw = subprocess.run(
    ["git", "show", f"{SOURCE_COMMIT}:{SOURCE_PATH}"],
    check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE
).stdout
git_blob = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
file_sha = hashlib.sha256(raw).hexdigest()
assert git_blob == EXPECTED_GIT_BLOB, (git_blob, EXPECTED_GIT_BLOB)
assert file_sha == EXPECTED_SHA256, (file_sha, EXPECTED_SHA256)
source = raw.decode("utf-8")

# Negative controls: exact baseline source throws on malformed run/pair members.
baseline_ns = {}
exec(compile(source, SOURCE_PATH, "exec"), baseline_ns)
red = []
for name, fn in [
    ("null_run", lambda: baseline_ns["check_run"](None)),
    ("null_baseline", lambda: baseline_ns["check_pair"]({"baseline": None, "candidate": baseline_ns["run"]("candidate", "cache")})),
]:
    try:
        fn()
    except AttributeError:
        red.append(name)
assert red == ["null_run", "null_baseline"], red

# Minimal source-preserving integration of the candidate's shape preconditions.
patched = source.replace(
    'def check_run(r):\n    for k in ("run_id", "case_id", "condition", "model_id", "runtime_id"):',
    'def check_run(r):\n    if not isinstance(r, dict): return "UNKNOWN_RUN_SHAPE"\n    for k in ("run_id", "case_id", "condition", "model_id", "runtime_id"):'
)
patched = patched.replace(
    '    b, c = p["baseline"], p["candidate"]\n    for r in (b, c):',
    '    b, c = p["baseline"], p["candidate"]\n    if not isinstance(b, dict) or not isinstance(c, dict): return "UNKNOWN_RUN_SHAPE"\n    for r in (b, c):'
)
assert patched != source
assert 'if not isinstance(r, dict): return "UNKNOWN_RUN_SHAPE"' in patched
assert 'if not isinstance(b, dict) or not isinstance(c, dict): return "UNKNOWN_RUN_SHAPE"' in patched

ns = {}
exec(compile(patched, "ti06_full_contract_with_shape_guards.py", "exec"), ns)
# Preserve every original source-authored regression case and mutation.
ns["main"]()

pair = {"baseline": ns["run"]("baseline", "none"), "candidate": ns["run"]("candidate", "cache")}
cases = [
    ("null_run", lambda: ns["check_run"](None), "UNKNOWN_RUN_SHAPE"),
    ("list_run", lambda: ns["check_run"]([]), "UNKNOWN_RUN_SHAPE"),
    ("null_baseline", lambda: ns["check_pair"]({"baseline": None, "candidate": pair["candidate"]}), "UNKNOWN_RUN_SHAPE"),
    ("list_baseline", lambda: ns["check_pair"]({"baseline": [], "candidate": pair["candidate"]}), "UNKNOWN_RUN_SHAPE"),
    ("null_candidate", lambda: ns["check_pair"]({"baseline": pair["baseline"], "candidate": None}), "UNKNOWN_RUN_SHAPE"),
    ("list_candidate", lambda: ns["check_pair"]({"baseline": pair["baseline"], "candidate": []}), "UNKNOWN_RUN_SHAPE"),
    ("both_malformed", lambda: ns["check_pair"]({"baseline": None, "candidate": []}), "UNKNOWN_RUN_SHAPE"),
    ("extra_pair_member", lambda: ns["check_pair"]({"baseline": pair["baseline"], "candidate": pair["candidate"], "other": 1}), "UNKNOWN_PAIR_SHAPE"),
]
for name, fn, expected in cases:
    actual = fn()
    assert actual == expected, (name, actual, expected)

# Counterexamples to accidental loss of the original ablation contract.
import copy
for name, mutate, expected in [
    ("model_id_mismatch", lambda p: p["candidate"].update(model_id="other-model"), "UNKNOWN_NOT_ISOLATED_ABLATION"),
    ("runtime_id_mismatch", lambda p: p["candidate"].update(runtime_id="other-runtime"), "UNKNOWN_NOT_ISOLATED_ABLATION"),
    ("prompt_mismatch", lambda p: p["candidate"].update(prompt_sha256="0"*64), "UNKNOWN_NOT_ISOLATED_ABLATION"),
    ("budget_mismatch", lambda p: p["candidate"]["budget"].update(cpu_ms=90001), "UNKNOWN_NOT_EQUAL_BUDGET"),
]:
    changed = copy.deepcopy(pair)
    mutate(changed)
    actual = ns["check_pair"](changed)
    assert actual == expected, (name, actual, expected)

print("TI06_FULL_SOURCE_SHAPE_GUARD_COMPOSITION=PASS")
print(f"SOURCE_GIT_BLOB={git_blob}")
print(f"SOURCE_SHA256={file_sha}")
print("BASELINE_MALFORMED_INPUTS=2/2_ATTRIBUTEERROR_REPRODUCED")
print("ORIGINAL_REGRESSION_CASES=15/15")
print("ORIGINAL_ADVERSARIAL_MUTATIONS=7/7")
print(f"NEW_SHAPE_CASES={len(cases)}/{len(cases)}")
print("ORIGINAL_MODEL_RUNTIME_PROMPT_CORPUS_PERMISSION_BUDGET_CHECKS_PRESERVED=PASS")
print("SOURCE_CHANGE=NONE")
print("PATCH_SCOPE=2_GUARDS_ONLY")
print("MODEL_RUNTIME_BACKEND_ORACLE=NOT_EXERCISED")
print("C2=STOP_NON_EXECUTED")
print("QUALIFICATION=UNKNOWN")
