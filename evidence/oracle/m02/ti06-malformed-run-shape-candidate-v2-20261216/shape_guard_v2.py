#!/usr/bin/env python3
"""TI06 fail-closed run-shape guard candidate v2; source-derived fragment only."""
import re

SHA = re.compile(r"^[0-9a-f]{64}$")
def good_sha(x):
    return isinstance(x, str) and SHA.fullmatch(x) is not None

# TI06 single-mechanism correction candidate, with an explicit run-shape precondition.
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

def run(condition, mechanism):
    value = {"run_id":"synthetic-"+condition,"case_id":"case-001","condition":condition,
             "model_id":"pinned-model","runtime_id":"pinned-runtime","mechanism":mechanism}
    if mechanism == "cache":
        value["cache"] = {"enabled":True,"hit":True,"key_sha256":"1"*64,"source_sha256":"2"*64,
                          "freshness_receipt_sha256":"3"*64,"invalidation_receipt_sha256":"4"*64}
    if mechanism == "memory":
        value["memory"] = {"enabled":True,"snapshot_sha256":"5"*64,"retrieval_receipt_sha256":"6"*64,
                           "sources_receipt_sha256":"7"*64,"freshness_receipt_sha256":"8"*64}
    return value

cache_candidate = run("candidate","cache")
memory_candidate = run("candidate","memory")
baseline = run("baseline","none")
cases = []
def add(name, actual, expected):
    assert actual == expected, (name,actual,expected)
    cases.append(name+"=PASS")

add("cache_positive",check_mechanism(cache_candidate),"PASS_EVIDENCE_COMPLETE")
add("memory_positive",check_mechanism(memory_candidate),"PASS_EVIDENCE_COMPLETE")
add("mixed_mechanism_rejected",check_mechanism(dict(cache_candidate,memory=memory_candidate["memory"])),"UNKNOWN_MULTIPLE_MECHANISMS_NOT_ISOLATED")
add("null_run",check_mechanism(None),"UNKNOWN_RUN_SHAPE")
add("list_run",check_mechanism([]),"UNKNOWN_RUN_SHAPE")
add("null_check_run",check_run(None),"UNKNOWN_RUN_SHAPE")
add("null_baseline",check_pair({"baseline":None,"candidate":cache_candidate}),"UNKNOWN_RUN_SHAPE")
add("list_candidate",check_pair({"baseline":baseline,"candidate":[]}),"UNKNOWN_RUN_SHAPE")
add("non_dict_pair",check_pair(None),"UNKNOWN_PAIR_SHAPE")
add("missing_pair_member",check_pair({"baseline":baseline}),"UNKNOWN_PAIR_SHAPE")
add("list_baseline",check_pair({"baseline":[],"candidate":cache_candidate}),"UNKNOWN_RUN_SHAPE")
add("null_candidate",check_pair({"baseline":baseline,"candidate":None}),"UNKNOWN_RUN_SHAPE")
add("nominal_pair",check_pair({"baseline":baseline,"candidate":cache_candidate}),"PASS_EVIDENCE_COMPLETE_NO_PERFORMANCE_CLAIM")
add("malformed_identity",check_pair({"baseline":dict(baseline,run_id=None),"candidate":cache_candidate}),"UNKNOWN_UNPINNED_IDENTITY")

print("TI06_FAIL_CLOSED_RUN_SHAPE_CANDIDATE_V2=PASS")
print("SOURCE_CANDIDATE_BLOB=de94a8383aa10b004d9c5cb83ece31eed2e4124c")
print(f"CASES={len(cases)}")
print(f"EXPECTED_OUTCOMES_MATCHED={len(cases)}/{len(cases)}")
print("CACHE_MEMORY_SINGLE_MECHANISM_GUARD_PRESERVED=PASS")
print("NULL_AND_LIST_RUNS_RETURN_UNKNOWN=PASS")
print("PAIR_MEMBER_SHAPE_VALIDATED_BEFORE_CHECK_RUN=PASS")
print("NOMINAL_PAIR_PRESERVED_WITHOUT_PERFORMANCE_CLAIM=PASS")
print("MODEL_RUNTIME_BACKEND_PERFORMANCE=NOT_EXERCISED")
print("C2=STOP_NON_EXECUTED")
print("QUALIFICATION=UNKNOWN")
