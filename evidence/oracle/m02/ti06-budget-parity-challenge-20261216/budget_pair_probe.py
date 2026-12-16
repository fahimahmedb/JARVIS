#!/usr/bin/env python3
"""Source-derived TI06 candidate pair-budget boundary probe; fixtures only."""
import re
SHA = re.compile(r"^[0-9a-f]{64}$")
def good_sha(x):
    return isinstance(x, str) and SHA.fullmatch(x) is not None

def check_mechanism(run):
    if not isinstance(run, dict):
        return "UNKNOWN_RUN_SHAPE"
    mechanism = run.get("mechanism")
    if mechanism == "none":
        if "cache" in run or "memory" in run:
            return "UNKNOWN_BASELINE_MECHANISM_MISMATCH"
    elif mechanism == "cache":
        if "memory" in run:
            return "UNKNOWN_MULTIPLE_MECHANISMS_NOT_ISOLATED"
        cache = run.get("cache")
        if not isinstance(cache, dict) or cache.get("enabled") is not True or type(cache.get("hit")) is not bool:
            return "UNKNOWN_CACHE_PROVENANCE"
        if any(not good_sha(cache.get(k)) for k in ("key_sha256", "source_sha256", "freshness_receipt_sha256", "invalidation_receipt_sha256")):
            return "UNKNOWN_CACHE_FRESHNESS_PROVENANCE"
    elif mechanism == "memory":
        if "cache" in run:
            return "UNKNOWN_MULTIPLE_MECHANISMS_NOT_ISOLATED"
        memory = run.get("memory")
        if not isinstance(memory, dict) or memory.get("enabled") is not True:
            return "UNKNOWN_MEMORY_PROVENANCE"
        if any(not good_sha(memory.get(k)) for k in ("snapshot_sha256", "retrieval_receipt_sha256", "sources_receipt_sha256", "freshness_receipt_sha256")):
            return "UNKNOWN_MEMORY_PROVENANCE"
    else:
        return "UNKNOWN_UNDECLARED_MECHANISM"
    return "PASS_EVIDENCE_COMPLETE"

def check_run(run):
    if not isinstance(run, dict):
        return "UNKNOWN_RUN_SHAPE"
    for key in ("run_id", "case_id", "condition", "model_id", "runtime_id"):
        if not isinstance(run.get(key), str) or not run[key].strip():
            return "UNKNOWN_UNPINNED_IDENTITY"
    return check_mechanism(run)

def check_pair(pair):
    if not isinstance(pair, dict) or set(pair) != {"baseline", "candidate"}:
        return "UNKNOWN_PAIR_SHAPE"
    baseline, candidate = pair["baseline"], pair["candidate"]
    if not isinstance(baseline, dict) or not isinstance(candidate, dict):
        return "UNKNOWN_RUN_SHAPE"
    for run in (baseline, candidate):
        verdict = check_run(run)
        if verdict != "PASS_EVIDENCE_COMPLETE":
            return verdict
    if baseline["mechanism"] != "none" or candidate["mechanism"] not in {"cache", "memory"}:
        return "UNKNOWN_MECHANISM_PAIR"
    if baseline["condition"] != "baseline" or candidate["condition"] != "candidate":
        return "UNKNOWN_PAIR_CONDITION"
    if baseline["case_id"] != candidate["case_id"]:
        return "UNKNOWN_UNPAIRED_CASE"
    return "PASS_EVIDENCE_COMPLETE_NO_PERFORMANCE_CLAIM"

baseline = {"run_id":"b-001", "case_id":"case-001", "condition":"baseline",
            "model_id":"model-A", "runtime_id":"runtime-A", "mechanism":"none"}
candidate = {"run_id":"c-001", "case_id":"case-001", "condition":"candidate",
             "model_id":"model-A", "runtime_id":"runtime-A", "mechanism":"cache",
             "cache":{"enabled":True,"hit":True,"key_sha256":"1"*64,"source_sha256":"2"*64,
                      "freshness_receipt_sha256":"3"*64,"invalidation_receipt_sha256":"4"*64}}
expected = "PASS_EVIDENCE_COMPLETE_NO_PERFORMANCE_CLAIM"
assert check_pair({"baseline":baseline,"candidate":candidate}) == expected
assert check_pair({"baseline":dict(baseline,budget_units=1),"candidate":dict(candidate,budget_units=1000)}) == expected
assert check_pair({"baseline":dict(baseline,budget_units=1),"candidate":dict(candidate,budget_units=1)}) == expected
print("TI06_EQUAL_BUDGET_BOUNDARY_PROBE=PASS")
print("CANDIDATE_BLOB=50b7118abd7e79166bd5be1214a9332f1dddf66f")
print("NO_BUDGET_FIELDS=PASS_EVIDENCE_COMPLETE_NO_PERFORMANCE_CLAIM")
print("UNEQUAL_BUDGET_1_VS_1000=PASS_EVIDENCE_COMPLETE_NO_PERFORMANCE_CLAIM")
print("EQUAL_BUDGET_1_VS_1=PASS_EVIDENCE_COMPLETE_NO_PERFORMANCE_CLAIM")
print("BUDGET_FIELD_REQUIRED_OR_EQUALITY_CHECKED=FALSE")
print("MODEL_RUNTIME_AND_CASE_HELD_EQUAL_IN_PROBE=TRUE")
print("NO_MODEL_RUNTIME_BACKEND_OR_PERFORMANCE_TEST=TRUE")
print("C2=STOP_NON_EXECUTED")
