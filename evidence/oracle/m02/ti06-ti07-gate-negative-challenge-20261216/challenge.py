#!/usr/bin/env python3
"""Source-derived predicate challenge for pinned M02 TI06/TI07 evidence gates.
No model, runtime, final corpus, human assessor, service, or external endpoint is used.
"""
import math
import platform
import re

SHA = re.compile(r"^[0-9a-f]{64}$")
def h(ch): return ch * 64
def good_sha(value): return isinstance(value, str) and SHA.fullmatch(value) is not None

# TI06: source-derived mechanism predicates from the pinned challenge.py.
def ti06_original_mechanism_gate(run):
    mechanism = run.get("mechanism")
    if mechanism == "none":
        if "cache" in run or "memory" in run:
            return "UNKNOWN_BASELINE_MECHANISM_MISMATCH"
    elif mechanism == "cache":
        cache = run.get("cache")
        if not isinstance(cache, dict) or cache.get("enabled") is not True or type(cache.get("hit")) is not bool:
            return "UNKNOWN_CACHE_PROVENANCE"
        if any(not good_sha(cache.get(key)) for key in
               ("key_sha256", "source_sha256", "freshness_receipt_sha256", "invalidation_receipt_sha256")):
            return "UNKNOWN_CACHE_FRESHNESS_PROVENANCE"
    elif mechanism == "memory":
        memory = run.get("memory")
        if not isinstance(memory, dict) or memory.get("enabled") is not True:
            return "UNKNOWN_MEMORY_PROVENANCE"
        if any(not good_sha(memory.get(key)) for key in
               ("snapshot_sha256", "retrieval_receipt_sha256", "sources_receipt_sha256", "freshness_receipt_sha256")):
            return "UNKNOWN_MEMORY_PROVENANCE"
    else:
        return "UNKNOWN_UNDECLARED_MECHANISM"
    return "PASS_EVIDENCE_COMPLETE"

def ti06_corrected_mechanism_gate(run):
    mechanism = run.get("mechanism")
    if mechanism == "cache" and "memory" in run:
        return "UNKNOWN_MULTIPLE_MECHANISMS_NOT_ISOLATED"
    if mechanism == "memory" and "cache" in run:
        return "UNKNOWN_MULTIPLE_MECHANISMS_NOT_ISOLATED"
    return ti06_original_mechanism_gate(run)

# TI07: exact source-derived predicates for horizon, raters, and adjudicator.
def ti07_original_horizon_guard(claim):
    if (claim.get("novel") is not True or claim.get("representative") is not True
        or type(claim.get("human_horizon_hours")) not in (int, float)
        or claim["human_horizon_hours"] <= 0):
        return "UNKNOWN_FINAL_NOVELTY_OR_HORIZON"
    return "PASS"

def ti07_corrected_horizon_guard(claim):
    value = claim.get("human_horizon_hours")
    if (claim.get("novel") is not True or claim.get("representative") is not True
        or type(value) not in (int, float) or not math.isfinite(value) or value <= 0):
        return "UNKNOWN_FINAL_NOVELTY_OR_HORIZON"
    return "PASS"

def ti07_original_rater_guard(raters, author_ids):
    ids = [r.get("id") for r in raters if isinstance(r, dict)]
    if (len(ids) != len(raters) or len(set(ids)) != len(ids)
        or any(not isinstance(identifier, str) or not identifier for identifier in ids)
        or any(r.get("blind") is not True or r.get("independent") is not True
               or r.get("identity_hidden") is not True or r.get("variant_order_hidden") is not True
               for r in raters)
        or set(ids) & set(author_ids)):
        return "UNKNOWN_INDEPENDENT_BLIND_RATERS"
    return "PASS"

def ti07_corrected_rater_guard(raters, author_ids):
    result = ti07_original_rater_guard(raters, author_ids)
    if result != "PASS":
        return result
    if any(r.get("human") is not True or r.get("qualified") is not True
           or not good_sha(r.get("qualification_receipt_sha256")) for r in raters):
        return "UNKNOWN_HUMAN_RATER_QUALIFICATION"
    return "PASS"

def ti07_original_adjudicator_guard(adjudication, rater_ids, author_ids):
    if not isinstance(adjudication, dict) or type(adjudication.get("disagreement")) is not bool:
        return "UNKNOWN_ADJUDICATION"
    if adjudication["disagreement"]:
        third = adjudication.get("third_rater")
        if (not isinstance(third, dict) or not isinstance(third.get("id"), str)
            or not third["id"] or third["id"] in rater_ids
            or third.get("blind") is not True or third.get("independent") is not True
            or third["id"] in author_ids):
            return "UNKNOWN_ADJUDICATION"
    return "PASS"

def ti07_corrected_adjudicator_guard(adjudication, rater_ids, author_ids):
    result = ti07_original_adjudicator_guard(adjudication, rater_ids, author_ids)
    if result != "PASS" or not adjudication["disagreement"]:
        return result
    third = adjudication["third_rater"]
    if (third.get("human") is not True or third.get("qualified") is not True
        or third.get("identity_hidden") is not True or third.get("variant_order_hidden") is not True
        or not good_sha(third.get("qualification_receipt_sha256"))):
        return "UNKNOWN_ADJUDICATOR_BLINDNESS_OR_QUALIFICATION"
    return "PASS"

# Positive controls: one mechanism; finite positive horizon; qualified blinded human raters.
cache_only = {"mechanism": "cache", "cache": {"enabled": True, "hit": True,
    "key_sha256": h("1"), "source_sha256": h("2"), "freshness_receipt_sha256": h("3"),
    "invalidation_receipt_sha256": h("4")}}
cache_and_memory = dict(cache_only, memory={"enabled": True, "snapshot_sha256": h("5"),
    "retrieval_receipt_sha256": h("6"), "sources_receipt_sha256": h("7"), "freshness_receipt_sha256": h("8")})
claim = {"novel": True, "representative": True, "human_horizon_hours": 8}
raters = [{"id": "r1", "blind": True, "independent": True, "identity_hidden": True,
           "variant_order_hidden": True, "human": True, "qualified": True, "qualification_receipt_sha256": h("9")},
          {"id": "r2", "blind": True, "independent": True, "identity_hidden": True,
           "variant_order_hidden": True, "human": True, "qualified": True, "qualification_receipt_sha256": h("a")}]
authors = ["candidate-author"]
adjudication = {"disagreement": True, "third_rater": {"id": "r3", "blind": True,
    "independent": True, "identity_hidden": True, "variant_order_hidden": True,
    "human": True, "qualified": True, "qualification_receipt_sha256": h("b")}}

assert ti06_original_mechanism_gate(cache_only) == "PASS_EVIDENCE_COMPLETE"
assert ti06_corrected_mechanism_gate(cache_only) == "PASS_EVIDENCE_COMPLETE"
assert ti07_original_horizon_guard(claim) == "PASS" and ti07_corrected_horizon_guard(claim) == "PASS"
assert ti07_corrected_rater_guard(raters, authors) == "PASS"
assert ti07_corrected_adjudicator_guard(adjudication, ["r1", "r2"], authors) == "PASS"

# Counterexamples accepted by the current gates.
assert ti06_original_mechanism_gate(cache_and_memory) == "PASS_EVIDENCE_COMPLETE"
for invalid_horizon in (float("nan"), float("inf")):
    bad = dict(claim, human_horizon_hours=invalid_horizon)
    assert ti07_original_horizon_guard(bad) == "PASS"
    assert ti07_corrected_horizon_guard(bad) == "UNKNOWN_FINAL_NOVELTY_OR_HORIZON"

unqualified_nonhuman = [{k: v for k, v in r.items() if k not in
    ("human", "qualified", "qualification_receipt_sha256")} for r in raters]
for r in unqualified_nonhuman:
    r["human"] = False
    r["qualified"] = False
assert ti07_original_rater_guard(unqualified_nonhuman, authors) == "PASS"
assert ti07_corrected_rater_guard(unqualified_nonhuman, authors) == "UNKNOWN_HUMAN_RATER_QUALIFICATION"

unblinded_third = {"disagreement": True, "third_rater": {"id": "r3", "blind": True,
    "independent": True, "identity_hidden": False, "variant_order_hidden": False,
    "human": False, "qualified": False}}
assert ti07_original_adjudicator_guard(unblinded_third, ["r1", "r2"], authors) == "PASS"
assert ti07_corrected_adjudicator_guard(unblinded_third, ["r1", "r2"], authors) == "UNKNOWN_ADJUDICATOR_BLINDNESS_OR_QUALIFICATION"

print("SOURCE_DERIVED_PREDICATE_CHALLENGE=PASS")
print("TI06_SINGLE_MECHANISM_POSITIVE_CONTROL=PASS")
print("TI06_CACHE_PLUS_MEMORY_ACCEPTED_BY_CURRENT_GATE=FINDING")
print("TI06_CORRECTED_SINGLE_MECHANISM_GUARD=PASS")
print("TI07_FINITE_HORIZON_POSITIVE_CONTROL=PASS")
print("TI07_NAN_HORIZON_ACCEPTED_BY_CURRENT_GATE=FINDING")
print("TI07_INFINITY_HORIZON_ACCEPTED_BY_CURRENT_GATE=FINDING")
print("TI07_UNQUALIFIED_NONHUMAN_RATERS_ACCEPTED_BY_CURRENT_GATE=FINDING")
print("TI07_UNBLINDED_UNQUALIFIED_THIRD_ADJUDICATOR_ACCEPTED_BY_CURRENT_GATE=FINDING")
print("CORRECTED_TI07_PREDICATES_REJECT_ALL_FOUR_COUNTEREXAMPLES=PASS")
print("C2=STOP_NON_EXECUTED")
print("MODEL_RUNTIME_FINAL_CORPUS=NOT_EXERCISED")
print("QUALIFICATION=UNKNOWN")
