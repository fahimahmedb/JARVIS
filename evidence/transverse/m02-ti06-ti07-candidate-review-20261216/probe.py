#!/usr/bin/env python3
"""Source-derived probe of M02 TI07 corrected rater predicate; fixtures only."""
import re

SHA = re.compile(r"^[0-9a-f]{64}$")
def good_sha(value):
    return isinstance(value, str) and SHA.fullmatch(value) is not None

# Exact rater_guard logic copied from candidate blob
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

# Minimal defensive correction: validate every identifier before set operations.
def corrected_rater_guard(raters, author_ids):
    unknown = "UNKNOWN_HUMAN_RATER_QUALIFICATION_OR_BLINDNESS"
    if (not isinstance(author_ids, list) or not author_ids
        or any(type(author_id) is not str or not author_id for author_id in author_ids)):
        return unknown
    if not isinstance(raters, list) or len(raters) < 2:
        return "UNKNOWN_INDEPENDENT_BLIND_RATERS"
    ids = []
    for rater in raters:
        if not isinstance(rater, dict):
            return "UNKNOWN_INDEPENDENT_BLIND_RATERS"
        rater_id = rater.get("id")
        if type(rater_id) is not str or not rater_id:
            return unknown
        ids.append(rater_id)
    if len(set(ids)) != len(ids) or set(ids).intersection(author_ids):
        return unknown
    if any(r.get("blind") is not True or r.get("independent") is not True
           or r.get("identity_hidden") is not True or r.get("variant_order_hidden") is not True
           or r.get("human") is not True or r.get("qualified") is not True
           or not good_sha(r.get("qualification_receipt_sha256")) for r in raters):
        return unknown
    return "PASS"

valid = [
    {"id":"r1","blind":True,"independent":True,"identity_hidden":True,"variant_order_hidden":True,"human":True,"qualified":True,"qualification_receipt_sha256":"1"*64},
    {"id":"r2","blind":True,"independent":True,"identity_hidden":True,"variant_order_hidden":True,"human":True,"qualified":True,"qualification_receipt_sha256":"2"*64},
]
authors = ["candidate-author"]

def outcome(fn, raters, author_ids):
    try:
        return fn(raters, author_ids)
    except Exception as exc:
        return f"{type(exc).__name__}: {exc}"

checks = {
    "valid_control": corrected_rater_guard(valid, authors) == "PASS",
    "unhashable_rater_id_rejected": corrected_rater_guard([dict(valid[0], id=[]), dict(valid[1])], authors) == "UNKNOWN_HUMAN_RATER_QUALIFICATION_OR_BLINDNESS",
    "unhashable_author_id_rejected": corrected_rater_guard(valid, [[]]) == "UNKNOWN_HUMAN_RATER_QUALIFICATION_OR_BLINDNESS",
    "nonstring_author_id_rejected": corrected_rater_guard(valid, [123]) == "UNKNOWN_HUMAN_RATER_QUALIFICATION_OR_BLINDNESS",
    "duplicate_id_rejected": corrected_rater_guard([dict(valid[0]), dict(valid[1], id="r1")], authors) == "UNKNOWN_HUMAN_RATER_QUALIFICATION_OR_BLINDNESS",
    "author_overlap_rejected": corrected_rater_guard([dict(valid[0], id="candidate-author"), dict(valid[1])], authors) == "UNKNOWN_HUMAN_RATER_QUALIFICATION_OR_BLINDNESS",
}
assert all(checks.values()), checks

print("TI07_CANDIDATE_BLOB=cb840b19d6f8656ac654b4240ea089568acba37b")
print("CANDIDATE_UNHASHABLE_RATER_ID=" + outcome(candidate_rater_guard, [dict(valid[0], id=[]), dict(valid[1])], authors))
print("CANDIDATE_UNHASHABLE_AUTHOR_ID=" + outcome(candidate_rater_guard, valid, [[]]))
print("CANDIDATE_PEER_NOTES_HIDDEN_FALSE=" + outcome(candidate_rater_guard, [dict(r, peer_notes_hidden=False) for r in valid], authors))
print("CANDIDATE_FAKE_64_HEX_QUALIFICATION_RECEIPT=" + outcome(candidate_rater_guard, [dict(r, qualification_receipt_sha256="0"*64) for r in valid], authors))
print("MINIMAL_GUARD_CASES=6/6 PASS")
print("C2=STOP_NON_EXECUTED")
print("HUMAN_EVALUATORS_FINAL_CORPUS_MODEL_RUNTIME=NOT_EXERCISED")
