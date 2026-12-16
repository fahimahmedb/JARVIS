#!/usr/bin/env python3
"""Evidence-only composition of TI06 run-shape and single-mechanism guards."""
from pathlib import Path
import copy
import hashlib
import platform
import sys

HERE = Path(__file__).resolve().parent
SOURCE_PATH = HERE / "source_snapshot.py"
SOURCE_COMMIT = "8974c53e76245f7ddee287c9dbf49cb68de9e79d"
SOURCE_ORIGINAL_PATH = "evidence/oracle/m02/ti06-context-cache-memory-evidence-contract-20261216/challenge.py"
EXPECTED_GIT_BLOB = "d6d6b04428c594b593fa32596186c685f57ad604"
EXPECTED_SHA256 = "082b9a5e4d214cbae8107a012088784c048d4a1c7a9f5a0f8243501e625b3bb4"

def git_blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()

raw = SOURCE_PATH.read_bytes()
assert git_blob(raw) == EXPECTED_GIT_BLOB, git_blob(raw)
assert hashlib.sha256(raw).hexdigest() == EXPECTED_SHA256
source = raw.decode("utf-8")

def replace_once(text, old, new, label):
    count = text.count(old)
    assert count == 1, (label, count)
    return text.replace(old, new, 1)

# Two run/pair shape guards from the separately recorded TI06 shape candidate.
patched = replace_once(
    source,
    'def check_run(r):\n    for k in ("run_id", "case_id", "condition", "model_id", "runtime_id"):',
    'def check_run(r):\n    if not isinstance(r, dict): return "UNKNOWN_RUN_SHAPE"\n    for k in ("run_id", "case_id", "condition", "model_id", "runtime_id"):',
    "run-shape guard",
)
patched = replace_once(
    patched,
    '    b, c = p["baseline"], p["candidate"]\n    for r in (b, c):',
    '    b, c = p["baseline"], p["candidate"]\n    if not isinstance(b, dict) or not isinstance(c, dict): return "UNKNOWN_RUN_SHAPE"\n    for r in (b, c):',
    "pair-member shape guard",
)

# Two single-mechanism guards from the TI06 candidate v2's check_mechanism logic.
patched = replace_once(
    patched,
    '    elif m == "cache":\n        c = r.get("cache")',
    '    elif m == "cache":\n        if "memory" in r: return "UNKNOWN_MULTIPLE_MECHANISMS_NOT_ISOLATED"\n        c = r.get("cache")',
    "cache excludes memory",
)
patched = replace_once(
    patched,
    '    elif m == "memory":\n        x = r.get("memory")',
    '    elif m == "memory":\n        if "cache" in r: return "UNKNOWN_MULTIPLE_MECHANISMS_NOT_ISOLATED"\n        x = r.get("memory")',
    "memory excludes cache",
)

ns = {}
exec(compile(patched, "ti06_combined_candidate_scratch.py", "exec"), ns)
ns["main"]()  # exact original source-authored 15 cases + 7 adversarial mutations

def pair(mechanism="cache"):
    return {"baseline": ns["run"]("baseline", "none"),
            "candidate": ns["run"]("candidate", mechanism)}

cases = [
    ("null_run", lambda: ns["check_run"](None), "UNKNOWN_RUN_SHAPE"),
    ("list_run", lambda: ns["check_run"]([]), "UNKNOWN_RUN_SHAPE"),
    ("null_baseline", lambda: ns["check_pair"]({"baseline": None, "candidate": pair()["candidate"]}), "UNKNOWN_RUN_SHAPE"),
    ("list_baseline", lambda: ns["check_pair"]({"baseline": [], "candidate": pair()["candidate"]}), "UNKNOWN_RUN_SHAPE"),
    ("null_candidate", lambda: ns["check_pair"]({"baseline": pair()["baseline"], "candidate": None}), "UNKNOWN_RUN_SHAPE"),
    ("list_candidate", lambda: ns["check_pair"]({"baseline": pair()["baseline"], "candidate": []}), "UNKNOWN_RUN_SHAPE"),
    ("non_dict_pair", lambda: ns["check_pair"](None), "UNKNOWN_PAIR_SHAPE"),
    ("extra_pair_member", lambda: ns["check_pair"]({**pair(), "extra": 1}), "UNKNOWN_PAIR_SHAPE"),
    ("cache_plus_memory_object", lambda: ns["check_run"]({**ns["run"]("candidate", "cache"), "memory": ns["run"]("candidate", "memory")["memory"]}), "UNKNOWN_MULTIPLE_MECHANISMS_NOT_ISOLATED"),
    ("memory_plus_cache_object", lambda: ns["check_run"]({**ns["run"]("candidate", "memory"), "cache": ns["run"]("candidate", "cache")["cache"]}), "UNKNOWN_MULTIPLE_MECHANISMS_NOT_ISOLATED"),
    ("cache_plus_memory_null", lambda: ns["check_run"]({**ns["run"]("candidate", "cache"), "memory": None}), "UNKNOWN_MULTIPLE_MECHANISMS_NOT_ISOLATED"),
    ("memory_plus_cache_null", lambda: ns["check_run"]({**ns["run"]("candidate", "memory"), "cache": None}), "UNKNOWN_MULTIPLE_MECHANISMS_NOT_ISOLATED"),
    ("baseline_with_cache", lambda: ns["check_run"]({**ns["run"]("baseline", "none"), "cache": ns["run"]("candidate", "cache")["cache"]}), "UNKNOWN_BASELINE_MECHANISM_MISMATCH"),
    ("valid_cache_pair", lambda: ns["check_pair"](pair("cache")), "PASS_EVIDENCE_COMPLETE_NO_PERFORMANCE_CLAIM"),
    ("valid_memory_pair", lambda: ns["check_pair"](pair("memory")), "PASS_EVIDENCE_COMPLETE_NO_PERFORMANCE_CLAIM"),
]
for name, fn, expected in cases:
    actual = fn()
    assert actual == expected, (name, actual, expected)

print("TI06_COMBINED_FULL_SOURCE_GUARD_CHALLENGE=PASS")
print(f"PYTHON={sys.version.split()[0]}")
print(f"PLATFORM={platform.platform()}")
print(f"SOURCE_COMMIT={SOURCE_COMMIT}")
print(f"SOURCE_PATH={SOURCE_ORIGINAL_PATH}")
print(f"SOURCE_GIT_BLOB={git_blob(raw)}")
print(f"SOURCE_SHA256={hashlib.sha256(raw).hexdigest()}")
print("ORIGINAL_SOURCE_CASES=15/15")
print("ORIGINAL_SOURCE_MUTATIONS=7/7")
print(f"NEW_COMBINED_GUARD_CASES={len(cases)}/{len(cases)}")
print("SHAPE_GUARDS=2")
print("SINGLE_MECHANISM_GUARDS=2")
print("CACHE_AND_MEMORY_NOMINAL_PAIRS=PRESERVED")
print("MIXED_MECHANISM_FIELDS_OBJECT_AND_NULL=REJECTED")
print("MODEL_RUNTIME_BACKEND_ORACLE=NOT_EXERCISED")
print("C2=STOP_NON_EXECUTED")
print("QUALIFICATION=UNKNOWN")
print("PERFORMANCE_CLAIM=NOT_MADE")
