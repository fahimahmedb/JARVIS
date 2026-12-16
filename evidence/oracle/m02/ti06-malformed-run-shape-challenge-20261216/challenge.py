#!/usr/bin/env python3
"""Independent source-derived malformed-run-shape challenge for TI06; fixtures only."""
import re

SHA = re.compile(r"^[0-9a-f]{64}$")
def good_sha(x):
    return isinstance(x, str) and SHA.fullmatch(x) is not None

# Exact mechanism guard from TI06 correction candidate blob de94a838...
def candidate_check_mechanism(run):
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

# Source-derived check_run/check_pair call path from TI06 challenge.py blob d6d6b044...
def source_check_run(r):
    for k in ("run_id", "case_id", "condition", "model_id", "runtime_id"):
        if not isinstance(r.get(k), str) or not r[k].strip():
            return "UNKNOWN_UNPINNED_IDENTITY"
    return candidate_check_mechanism(r)

def source_check_pair(p):
    if not isinstance(p, dict) or set(p) != {"baseline", "candidate"}:
        return "UNKNOWN_PAIR_SHAPE"
    b, c = p["baseline"], p["candidate"]
    for r in (b, c):
        v = source_check_run(r)
        if v != "PASS_EVIDENCE_COMPLETE":
            return v
    return "PASS_EVIDENCE_COMPLETE_NO_PERFORMANCE_CLAIM"

# Minimal fail-closed wrapper proposed for review only; not an adopted patch.
def safe_check_mechanism(run):
    if not isinstance(run, dict):
        return "UNKNOWN_RUN_SHAPE"
    return candidate_check_mechanism(run)

def safe_check_pair(p):
    if not isinstance(p, dict) or set(p) != {"baseline", "candidate"}:
        return "UNKNOWN_PAIR_SHAPE"
    if not isinstance(p["baseline"], dict) or not isinstance(p["candidate"], dict):
        return "UNKNOWN_RUN_SHAPE"
    return source_check_pair(p)

valid_cache = {
    "run_id": "candidate-1", "case_id": "case-1", "condition": "candidate",
    "model_id": "local-model", "runtime_id": "local-runtime",
    "mechanism": "cache",
    "cache": {"enabled": True, "hit": True, "key_sha256": "1"*64,
              "source_sha256": "2"*64, "freshness_receipt_sha256": "3"*64,
              "invalidation_receipt_sha256": "4"*64}
}
valid_memory = {
    "run_id": "candidate-1", "case_id": "case-1", "condition": "candidate",
    "model_id": "local-model", "runtime_id": "local-runtime",
    "mechanism": "memory",
    "memory": {"enabled": True, "snapshot_sha256": "5"*64,
               "retrieval_receipt_sha256": "6"*64, "sources_receipt_sha256": "7"*64,
               "freshness_receipt_sha256": "8"*64}
}
cases = []
assert candidate_check_mechanism(valid_cache) == "PASS_EVIDENCE_COMPLETE"
cases.append("POSITIVE_CACHE_CONTROL=PASS")
assert candidate_check_mechanism(valid_memory) == "PASS_EVIDENCE_COMPLETE"
cases.append("POSITIVE_MEMORY_CONTROL=PASS")
assert candidate_check_mechanism(dict(valid_cache, memory={"enabled": True})) == "UNKNOWN_MULTIPLE_MECHANISMS_NOT_ISOLATED"
cases.append("MIXED_MECHANISM_STILL_REJECTED=PASS")

for name, fn, arg in [
    ("candidate_guard_none", candidate_check_mechanism, None),
    ("source_pair_null_baseline", source_check_pair, {"baseline": None, "candidate": valid_cache}),
    ("source_pair_list_candidate", source_check_pair, {"baseline": valid_cache, "candidate": []}),
]:
    try:
        fn(arg)
        raise AssertionError(name + " did not raise")
    except (AttributeError, TypeError) as e:
        cases.append("FINDING_" + name.upper() + "_UNSTRUCTURED_EXCEPTION=REPRODUCED:" + type(e).__name__)

assert safe_check_mechanism(None) == "UNKNOWN_RUN_SHAPE"
cases.append("PROPOSED_GUARD_NULL_RUN_RETURNS_UNKNOWN=PASS")
assert safe_check_pair({"baseline": None, "candidate": valid_cache}) == "UNKNOWN_RUN_SHAPE"
cases.append("PROPOSED_PAIR_GUARD_NULL_BASELINE_RETURNS_UNKNOWN=PASS")
assert safe_check_pair({"baseline": valid_cache, "candidate": []}) == "UNKNOWN_RUN_SHAPE"
cases.append("PROPOSED_PAIR_GUARD_LIST_CANDIDATE_RETURNS_UNKNOWN=PASS")

print("TI06_MALFORMED_RUN_SHAPE_CHALLENGE=PASS")
print("SOURCE_BLOB=d6d6b04428c594b593fa32596186c685f57ad604")
print("CANDIDATE_BLOB=de94a8383aa10b004d9c5cb83ece31eed2e4124c")
print(f"CASE_COUNT={len(cases)}")
for case in cases:
    print(case)
print("MODEL_RUNTIME_BACKEND_PERFORMANCE=NOT_EXERCISED")
print("C2=STOP_NON_EXECUTED")
print("NO_PRODUCT_OR_EXTERNAL_EFFECT=TRUE")
