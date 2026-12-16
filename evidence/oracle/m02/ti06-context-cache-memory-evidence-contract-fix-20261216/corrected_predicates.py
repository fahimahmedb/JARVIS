#!/usr/bin/env python3
"""TI06 corrected single-mechanism predicate candidate; fixtures only."""
import re
SHA = re.compile(r"^[0-9a-f]{64}$")
def h(ch): return ch * 64
def good_sha(x): return isinstance(x, str) and SHA.fullmatch(x) is not None

def check_mechanism(run):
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

def cache_run():
    return {"mechanism":"cache", "cache":{"enabled":True,"hit":True,"key_sha256":h("1"),"source_sha256":h("2"),"freshness_receipt_sha256":h("3"),"invalidation_receipt_sha256":h("4")}}
def memory_run():
    return {"mechanism":"memory", "memory":{"enabled":True,"snapshot_sha256":h("5"),"retrieval_receipt_sha256":h("6"),"sources_receipt_sha256":h("7"),"freshness_receipt_sha256":h("8")}}

def main():
    cases = [
        ("baseline_clean", {"mechanism":"none"}, "PASS_EVIDENCE_COMPLETE"),
        ("cache_only", cache_run(), "PASS_EVIDENCE_COMPLETE"),
        ("memory_only", memory_run(), "PASS_EVIDENCE_COMPLETE"),
        ("cache_plus_memory", dict(cache_run(), memory=memory_run()["memory"]), "UNKNOWN_MULTIPLE_MECHANISMS_NOT_ISOLATED"),
        ("memory_plus_cache", dict(memory_run(), cache=cache_run()["cache"]), "UNKNOWN_MULTIPLE_MECHANISMS_NOT_ISOLATED"),
        ("baseline_with_cache", {"mechanism":"none", "cache":cache_run()["cache"]}, "UNKNOWN_BASELINE_MECHANISM_MISMATCH"),
        ("baseline_with_memory", {"mechanism":"none", "memory":memory_run()["memory"]}, "UNKNOWN_BASELINE_MECHANISM_MISMATCH"),
        ("cache_disabled", {"mechanism":"cache", "cache":{"enabled":False,"hit":False}}, "UNKNOWN_CACHE_PROVENANCE"),
        ("memory_disabled", {"mechanism":"memory", "memory":{"enabled":False}}, "UNKNOWN_MEMORY_PROVENANCE"),
    ]
    for name, run, expected in cases:
        actual=check_mechanism(run)
        assert actual==expected, (name,actual,expected)
    print("TI06_CORRECTED_SINGLE_MECHANISM_GUARD=PASS")
    print(f"CASES={len(cases)}")
    print(f"EXPECTED_OUTCOMES_MATCHED={len(cases)}/{len(cases)}")
    print("CACHE_ONLY_AND_MEMORY_ONLY_POSITIVE_CONTROLS=PASS")
    print("MIXED_MECHANISM_AND_BASELINE_BYPASSES_REJECTED=PASS")
    print("MODEL_RUNTIME_BACKEND_PERFORMANCE=NOT_EXERCISED")
    print("C2=STOP_NON_EXECUTED")
if __name__ == "__main__": main()
