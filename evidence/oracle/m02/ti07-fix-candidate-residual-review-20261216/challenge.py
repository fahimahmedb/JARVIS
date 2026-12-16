#!/usr/bin/env python3
"""Residual challenge of the TI07 human-reference correction candidate; fixtures only."""
import re
SHA = re.compile(r"^[0-9a-f]{64}$")
def h(ch): return ch * 64
def good_sha(value): return isinstance(value, str) and SHA.fullmatch(value) is not None

# Exact rater_guard() body copied from TI07 fix-candidate blob cb840b19...
def source_rater_guard(raters, author_ids):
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

def hardened_rater_guard(raters, author_ids):
    if not isinstance(raters, list) or len(raters) < 2:
        return "UNKNOWN_INDEPENDENT_BLIND_RATERS"
    if not isinstance(author_ids, list) or any(not isinstance(a, str) or not a for a in author_ids):
        return "UNKNOWN_CANDIDATE_PROVENANCE"
    if any(not isinstance(r, dict) for r in raters):
        return "UNKNOWN_INDEPENDENT_BLIND_RATERS"
    ids = [r.get("id") for r in raters]
    if any(not isinstance(i, str) or not i for i in ids) or len(set(ids)) != len(ids):
        return "UNKNOWN_HUMAN_RATER_QUALIFICATION_OR_BLINDNESS"
    if set(ids) & set(author_ids):
        return "UNKNOWN_HUMAN_RATER_QUALIFICATION_OR_BLINDNESS"
    for r in raters:
        if (r.get("blind") is not True or r.get("independent") is not True
            or r.get("identity_hidden") is not True or r.get("variant_order_hidden") is not True
            or r.get("human") is not True or r.get("qualified") is not True
            or not good_sha(r.get("qualification_receipt_sha256"))):
            return "UNKNOWN_HUMAN_RATER_QUALIFICATION_OR_BLINDNESS"
    return "PASS"

def outcome(fn, *args):
    try:
        return fn(*args)
    except Exception as exc:
        return f"RAISED:{type(exc).__name__}"

def main():
    raters = [
        {"id":"r1","blind":True,"independent":True,"identity_hidden":True,"variant_order_hidden":True,
         "human":True,"qualified":True,"qualification_receipt_sha256":h("a")},
        {"id":"r2","blind":True,"independent":True,"identity_hidden":True,"variant_order_hidden":True,
         "human":True,"qualified":True,"qualification_receipt_sha256":h("b")},
    ]
    cases = []
    cases.append(("nominal", raters, ["author"], "PASS", "PASS"))
    altered = [dict(r) for r in raters]; altered[0]["id"] = ["r1"]
    cases.append(("unhashable_rater_id", altered, ["author"], "RAISED:TypeError",
                  "UNKNOWN_HUMAN_RATER_QUALIFICATION_OR_BLINDNESS"))
    cases.append(("unhashable_author_id", raters, [{"author":"x"}], "RAISED:TypeError",
                  "UNKNOWN_CANDIDATE_PROVENANCE"))
    cases.append(("missing_author_ids", raters, None, "RAISED:TypeError",
                  "UNKNOWN_CANDIDATE_PROVENANCE"))
    matched = 0
    for name, rs, authors, expected_source, expected_hardened in cases:
        source = outcome(source_rater_guard, rs, authors)
        hardened = outcome(hardened_rater_guard, rs, authors)
        ok = source == expected_source and hardened == expected_hardened
        matched += int(ok)
        print(f"{name}: source={source}; hardened={hardened}; match={'PASS' if ok else 'FAIL'}")
        assert ok
    print(f"CASES={len(cases)}")
    print(f"EXPECTED_OUTCOMES_MATCHED={matched}/{len(cases)}")
    print("RATER_AND_AUTHOR_IDS_VALIDATED_BEFORE_SET=PASS")
    print("NOMINAL_QUALIFIED_HUMAN_RATERS=PASS")
    print("TI07_FIX_CANDIDATE_RESIDUAL=CONFIRMED")
    print("CRITICAL_FAILURE_FIELD_STILL_OUTSIDE_FIX_CANDIDATE=TRUE")
    print("MODEL_HUMAN_REVIEWER_FINAL_CORPUS=NOT_EXERCISED")
    print("C2=STOP_NON_EXECUTED")
    print("LEVEL_QUALIFICATION=UNKNOWN")
    print("EXIT_CODE=0")

if __name__ == "__main__":
    main()
