#!/usr/bin/env python3
"""TI07 fail-closed human-reference predicate candidate v2; fixtures only."""
import math
import re

SHA = re.compile(r"^[0-9a-f]{64}$")
def h(ch):
    return ch * 64
def good_sha(value):
    return isinstance(value, str) and SHA.fullmatch(value) is not None

def id_set(values, minimum):
    if not isinstance(values, list) or len(values) < minimum:
        return None
    if any(not isinstance(value, str) or not value.strip() for value in values):
        return None
    if len(set(values)) != len(values):
        return None
    return set(values)

def horizon_guard(claim):
    if not isinstance(claim, dict):
        return "UNKNOWN_FINAL_NOVELTY_OR_HORIZON"
    value = claim.get("human_horizon_hours")
    finite_positive = ((type(value) is int and value > 0)
                       or (type(value) is float and math.isfinite(value) and value > 0))
    if claim.get("novel") is not True or claim.get("representative") is not True or not finite_positive:
        return "UNKNOWN_FINAL_NOVELTY_OR_HORIZON"
    return "PASS"

def rater_guard(raters, author_ids):
    authors = id_set(author_ids, 1)
    if authors is None:
        return "UNKNOWN_CANDIDATE_PROVENANCE"
    if not isinstance(raters, list) or len(raters) < 2 or any(not isinstance(r, dict) for r in raters):
        return "UNKNOWN_INDEPENDENT_BLIND_RATERS"
    ids = [r.get("id") for r in raters]
    rater_ids = id_set(ids, 2)
    if rater_ids is None or rater_ids & authors:
        return "UNKNOWN_HUMAN_RATER_QUALIFICATION_OR_BLINDNESS"
    if any(r.get("blind") is not True or r.get("independent") is not True
           or r.get("identity_hidden") is not True or r.get("variant_order_hidden") is not True
           or r.get("human") is not True or r.get("qualified") is not True
           or not good_sha(r.get("qualification_receipt_sha256")) for r in raters):
        return "UNKNOWN_HUMAN_RATER_QUALIFICATION_OR_BLINDNESS"
    return "PASS"

def adjudicator_guard(adjudication, rater_ids, author_ids):
    authors = id_set(author_ids, 1)
    known_raters = id_set(rater_ids, 2)
    if authors is None:
        return "UNKNOWN_CANDIDATE_PROVENANCE"
    if known_raters is None:
        return "UNKNOWN_ADJUDICATION"
    if not isinstance(adjudication, dict) or type(adjudication.get("disagreement")) is not bool:
        return "UNKNOWN_ADJUDICATION"
    if not adjudication["disagreement"]:
        return "PASS"
    third = adjudication.get("third_rater")
    if not isinstance(third, dict):
        return "UNKNOWN_ADJUDICATOR_BLINDNESS_OR_QUALIFICATION"
    third_id = third.get("id")
    if (not isinstance(third_id, str) or not third_id.strip()
        or third_id in known_raters or third_id in authors
        or third.get("blind") is not True or third.get("independent") is not True
        or third.get("identity_hidden") is not True or third.get("variant_order_hidden") is not True
        or third.get("human") is not True or third.get("qualified") is not True
        or not good_sha(third.get("qualification_receipt_sha256"))):
        return "UNKNOWN_ADJUDICATOR_BLINDNESS_OR_QUALIFICATION"
    return "PASS"

valid_raters = [
    {"id":"r1","blind":True,"independent":True,"identity_hidden":True,"variant_order_hidden":True,"human":True,"qualified":True,"qualification_receipt_sha256":h("1")},
    {"id":"r2","blind":True,"independent":True,"identity_hidden":True,"variant_order_hidden":True,"human":True,"qualified":True,"qualification_receipt_sha256":h("2")}
]
valid_third = {"id":"r3","blind":True,"independent":True,"identity_hidden":True,"variant_order_hidden":True,"human":True,"qualified":True,"qualification_receipt_sha256":h("3")}
authors = ["candidate-author"]
valid_claim = {"novel":True,"representative":True,"human_horizon_hours":8}
cases = []
def add(name, actual, expected):
    assert actual == expected, (name, actual, expected)
    cases.append(name + "=PASS")

add("horizon_int", horizon_guard(valid_claim), "PASS")
add("horizon_float", horizon_guard(dict(valid_claim,human_horizon_hours=1.5)), "PASS")
for name,value in [("bool",True),("nan",float("nan")),("infinity",float("inf")),("zero",0),("negative",-1),("string","8")]:
    add("horizon_"+name, horizon_guard(dict(valid_claim,human_horizon_hours=value)), "UNKNOWN_FINAL_NOVELTY_OR_HORIZON")
add("horizon_non_dict", horizon_guard(None), "UNKNOWN_FINAL_NOVELTY_OR_HORIZON")

add("raters_valid", rater_guard(valid_raters, authors), "PASS")
for name,field,value in [("nonhuman","human",False),("unqualified","qualified",False),("missing_receipt","qualification_receipt_sha256",None),("not_blind","blind",False),("visible_order","variant_order_hidden",False)]:
    altered = [dict(r) for r in valid_raters]
    for r in altered:
        r[field] = value
    add("raters_"+name, rater_guard(altered, authors), "UNKNOWN_HUMAN_RATER_QUALIFICATION_OR_BLINDNESS")
altered = [dict(r) for r in valid_raters]
altered[0]["id"] = "candidate-author"
add("raters_author_overlap", rater_guard(altered, authors), "UNKNOWN_HUMAN_RATER_QUALIFICATION_OR_BLINDNESS")
altered = [dict(r) for r in valid_raters]
altered[1]["id"] = "r1"
add("raters_duplicate_id", rater_guard(altered, authors), "UNKNOWN_HUMAN_RATER_QUALIFICATION_OR_BLINDNESS")
altered = [dict(r) for r in valid_raters]
altered[0]["id"] = []
add("raters_unhashable_id", rater_guard(altered, authors), "UNKNOWN_HUMAN_RATER_QUALIFICATION_OR_BLINDNESS")
add("raters_non_dict", rater_guard([valid_raters[0], []], authors), "UNKNOWN_INDEPENDENT_BLIND_RATERS")
add("raters_empty_author_ids", rater_guard(valid_raters, []), "UNKNOWN_CANDIDATE_PROVENANCE")
add("raters_unhashable_author_id", rater_guard(valid_raters, [{"author":"candidate-author"}]), "UNKNOWN_CANDIDATE_PROVENANCE")
add("raters_none_author_ids", rater_guard(valid_raters, None), "UNKNOWN_CANDIDATE_PROVENANCE")
add("raters_zero_hash_known_limit", rater_guard([dict(valid_raters[0],qualification_receipt_sha256="0"*64),valid_raters[1]],authors), "PASS")

add("adjudicator_valid", adjudicator_guard({"disagreement":True,"third_rater":valid_third},["r1","r2"],authors), "PASS")
for name,field,value in [("nonhuman","human",False),("unqualified","qualified",False),("identity_visible","identity_hidden",False),("order_visible","variant_order_hidden",False),("not_blind","blind",False),("missing_receipt","qualification_receipt_sha256",None)]:
    t = dict(valid_third)
    t[field] = value
    add("adjudicator_"+name, adjudicator_guard({"disagreement":True,"third_rater":t},["r1","r2"],authors), "UNKNOWN_ADJUDICATOR_BLINDNESS_OR_QUALIFICATION")
t = dict(valid_third); t["id"] = "r1"
add("adjudicator_duplicate_id", adjudicator_guard({"disagreement":True,"third_rater":t},["r1","r2"],authors), "UNKNOWN_ADJUDICATOR_BLINDNESS_OR_QUALIFICATION")
t = dict(valid_third); t["id"] = "candidate-author"
add("adjudicator_author_overlap", adjudicator_guard({"disagreement":True,"third_rater":t},["r1","r2"],authors), "UNKNOWN_ADJUDICATOR_BLINDNESS_OR_QUALIFICATION")
add("adjudicator_no_disagreement", adjudicator_guard({"disagreement":False,"third_rater":None},["r1","r2"],authors), "PASS")
add("adjudicator_unhashable_rater_ids", adjudicator_guard({"disagreement":False},[[],"r2"],authors), "UNKNOWN_ADJUDICATION")
add("adjudicator_empty_author_ids", adjudicator_guard({"disagreement":False},["r1","r2"],[]), "UNKNOWN_CANDIDATE_PROVENANCE")
add("adjudicator_unhashable_author_ids", adjudicator_guard({"disagreement":False},["r1","r2"],[{}]), "UNKNOWN_CANDIDATE_PROVENANCE")
add("adjudicator_non_dict_third", adjudicator_guard({"disagreement":True,"third_rater":[]},["r1","r2"],authors), "UNKNOWN_ADJUDICATOR_BLINDNESS_OR_QUALIFICATION")
t = dict(valid_third); t["id"] = []
add("adjudicator_unhashable_third_id", adjudicator_guard({"disagreement":True,"third_rater":t},["r1","r2"],authors), "UNKNOWN_ADJUDICATOR_BLINDNESS_OR_QUALIFICATION")

print("TI07_FAIL_CLOSED_TYPE_GUARD_CANDIDATE_V2=PASS")
print("SOURCE_CANDIDATE_BLOB=cb840b19d6f8656ac654b4240ea089568acba37b")
print(f"CASES={len(cases)}")
print(f"EXPECTED_OUTCOMES_MATCHED={len(cases)}/{len(cases)}")
print("UNHASHABLE_IDS_RETURN_UNKNOWN=PASS")
print("EMPTY_OR_INVALID_AUTHOR_REGISTRY_RETURNS_UNKNOWN=PASS")
print("NOMINAL_BLIND_RATER_AND_ADJUDICATOR_CONTROLS=PASS")
print("ZERO_SHA256_STILL_ONLY_SYNTACTIC=KNOWN_LIMITATION")
print("REAL_HUMAN_QUALIFICATION=UNKNOWN")
print("C2=STOP_NON_EXECUTED")
print("LEVEL_QUALIFICATION=UNKNOWN")
