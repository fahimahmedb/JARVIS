#!/usr/bin/env python3
"""Independent source-derived challenge of the TI07 correction candidate; fixtures only."""
import re

SHA = re.compile(r"^[0-9a-f]{64}$")
def good_sha(x):
    return isinstance(x, str) and SHA.fullmatch(x) is not None

# Exact predicate logic from corrected_predicates.py at blob
# cb840b19d6f8656ac654b4240ea089568acba37b.
def candidate_rater_guard(raters, author_ids):
    if not isinstance(raters,list) or len(raters)<2:
        return "UNKNOWN_INDEPENDENT_BLIND_RATERS"
    ids=[r.get("id") for r in raters if isinstance(r,dict)]
    if (len(ids)!=len(raters) or len(set(ids))!=len(ids)
        or any(not isinstance(i,str) or not i for i in ids)
        or any(r.get("blind") is not True or r.get("independent") is not True
               or r.get("identity_hidden") is not True or r.get("variant_order_hidden") is not True
               or r.get("human") is not True or r.get("qualified") is not True
               or not good_sha(r.get("qualification_receipt_sha256")) for r in raters)
        or set(ids) & set(author_ids)):
        return "UNKNOWN_HUMAN_RATER_QUALIFICATION_OR_BLINDNESS"
    return "PASS"

def candidate_adjudicator_guard(adjudication, rater_ids, author_ids):
    if not isinstance(adjudication,dict) or type(adjudication.get("disagreement")) is not bool:
        return "UNKNOWN_ADJUDICATION"
    if not adjudication["disagreement"]:
        return "PASS"
    third=adjudication.get("third_rater")
    if (not isinstance(third,dict) or not isinstance(third.get("id"),str) or not third["id"]
        or third["id"] in rater_ids or third["id"] in author_ids
        or third.get("blind") is not True or third.get("independent") is not True
        or third.get("identity_hidden") is not True or third.get("variant_order_hidden") is not True
        or third.get("human") is not True or third.get("qualified") is not True
        or not good_sha(third.get("qualification_receipt_sha256"))):
        return "UNKNOWN_ADJUDICATOR_BLINDNESS_OR_QUALIFICATION"
    return "PASS"

# Minimal fail-closed wrapper proposed for review only; not an adopted patch.
def guarded_rater_preconditions(raters, author_ids):
    if (not isinstance(author_ids, list) or not author_ids
        or any(not isinstance(x, str) or not x for x in author_ids)):
        return "UNKNOWN_CANDIDATE_PROVENANCE"
    if not isinstance(raters, list) or len(raters) < 2 or any(not isinstance(r, dict) for r in raters):
        return "UNKNOWN_INDEPENDENT_BLIND_RATERS"
    ids = [r.get("id") for r in raters]
    if any(not isinstance(x, str) or not x for x in ids):
        return "UNKNOWN_HUMAN_RATER_QUALIFICATION_OR_BLINDNESS"
    if len(set(ids)) != len(ids):
        return "UNKNOWN_HUMAN_RATER_QUALIFICATION_OR_BLINDNESS"
    return candidate_rater_guard(raters, author_ids)

valid = {"blind": True, "independent": True, "identity_hidden": True,
         "variant_order_hidden": True, "human": True, "qualified": True,
         "qualification_receipt_sha256": "0" * 64}
raters = [dict(valid, id="r1"), dict(valid, id="r2")]
third = dict(valid, id="r3")
cases = []

assert candidate_rater_guard(raters, ["candidate-author"]) == "PASS"
cases.append("POSITIVE_CONTROL=PASS")

try:
    candidate_rater_guard([dict(valid, id=[]), dict(valid, id="r2")], ["candidate-author"])
    raise AssertionError("unhashable rater id did not raise")
except TypeError:
    cases.append("FINDING_UNHASHABLE_RATER_ID_RAISES_TYPEERROR=REPRODUCED")

try:
    candidate_rater_guard(raters, [{"author": "candidate-author"}])
    raise AssertionError("unhashable author id did not raise")
except TypeError:
    cases.append("FINDING_UNHASHABLE_AUTHOR_ID_RAISES_TYPEERROR=REPRODUCED")

assert candidate_rater_guard([dict(valid, id="candidate-author"), dict(valid, id="r2")], []) == "PASS"
cases.append("FINDING_EMPTY_AUTHOR_REGISTRY_ALLOWS_AUTHOR_OVERLAP=REPRODUCED")

assert candidate_adjudicator_guard({"disagreement": True, "third_rater": dict(valid, id="candidate-author")}, ["r1", "r2"], []) == "PASS"
cases.append("FINDING_EMPTY_AUTHOR_REGISTRY_ALLOWS_ADJUDICATOR_AUTHOR_OVERLAP=REPRODUCED")

assert candidate_rater_guard(raters, ["candidate-author"]) == "PASS"
cases.append("SYNTACTIC_ZERO_HASH_ACCEPTED=CONFIRMED")
cases.append("NOTE_ZERO_HASH_IS_NOT_A_REAL_QUALIFICATION_RECEIPT")

assert guarded_rater_preconditions([dict(valid, id=[]) , dict(valid, id="r2")], ["candidate-author"]) == "UNKNOWN_HUMAN_RATER_QUALIFICATION_OR_BLINDNESS"
cases.append("PROPOSED_TYPE_GUARD_FAILS_CLOSED_FOR_RATER_ID=PASS")
assert guarded_rater_preconditions(raters, [{"author": "candidate-author"}]) == "UNKNOWN_CANDIDATE_PROVENANCE"
cases.append("PROPOSED_TYPE_GUARD_FAILS_CLOSED_FOR_AUTHOR_IDS=PASS")
assert guarded_rater_preconditions(raters, ["candidate-author"]) == "PASS"
cases.append("PROPOSED_GUARD_PRESERVES_NOMINAL_CASE=PASS")

print("TI07_CORRECTION_CANDIDATE_INDEPENDENT_CHALLENGE=PASS")
print("SOURCE_BLOB=cb840b19d6f8656ac654b4240ea089568acba37b")
print("CASE_COUNT=9")
for c in cases:
    print(c)
print("REAL_HUMAN_QUALIFICATION=UNKNOWN")
print("C2=STOP_NON_EXECUTED")
print("NO_MODEL_RUNTIME_FINAL_CORPUS_OR_EXTERNAL_EFFECT=TRUE")
