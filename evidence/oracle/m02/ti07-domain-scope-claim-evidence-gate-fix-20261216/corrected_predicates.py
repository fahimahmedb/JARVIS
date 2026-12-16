#!/usr/bin/env python3
"""TI07 corrected human-reference predicate candidate; fixtures only."""
import math, re
SHA = re.compile(r"^[0-9a-f]{64}$")
def h(ch): return ch * 64
def good_sha(x): return isinstance(x, str) and SHA.fullmatch(x) is not None

def horizon_guard(claim):
    value=claim.get("human_horizon_hours")
    finite_positive = (type(value) is int and value > 0) or (type(value) is float and math.isfinite(value) and value > 0)
    if claim.get("novel") is not True or claim.get("representative") is not True or not finite_positive:
        return "UNKNOWN_FINAL_NOVELTY_OR_HORIZON"
    return "PASS"

def rater_guard(raters, author_ids):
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

def adjudicator_guard(adjudication, rater_ids, author_ids):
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

claim={"novel":True,"representative":True,"human_horizon_hours":8}
raters=[{"id":"r1","blind":True,"independent":True,"identity_hidden":True,"variant_order_hidden":True,"human":True,"qualified":True,"qualification_receipt_sha256":h("1")},
        {"id":"r2","blind":True,"independent":True,"identity_hidden":True,"variant_order_hidden":True,"human":True,"qualified":True,"qualification_receipt_sha256":h("2")}]
authors=["candidate-author"]
third={"id":"r3","blind":True,"independent":True,"identity_hidden":True,"variant_order_hidden":True,"human":True,"qualified":True,"qualification_receipt_sha256":h("3")}

cases=[]
def add(name, actual, expected): cases.append((name,actual,expected))
add("horizon_int",horizon_guard(claim),"PASS")
add("horizon_float",horizon_guard(dict(claim,human_horizon_hours=1.5)),"PASS")
for name,value in [("bool",True),("nan",float("nan")),("infinity",float("inf")),("zero",0),("negative",-1),("string","8")]:
    add("horizon_"+name,horizon_guard(dict(claim,human_horizon_hours=value)),"UNKNOWN_FINAL_NOVELTY_OR_HORIZON")
add("raters_valid",rater_guard(raters,authors),"PASS")
for name,field,value in [("nonhuman","human",False),("unqualified","qualified",False),("missing_receipt","qualification_receipt_sha256",None),
                         ("not_blind","blind",False),("visible_order","variant_order_hidden",False)]:
    altered=[dict(r) for r in raters]
    for r in altered: r[field]=value
    add("raters_"+name,rater_guard(altered,authors),"UNKNOWN_HUMAN_RATER_QUALIFICATION_OR_BLINDNESS")
altered=[dict(r) for r in raters]; altered[0]["id"]="candidate-author"
add("raters_author_overlap",rater_guard(altered,authors),"UNKNOWN_HUMAN_RATER_QUALIFICATION_OR_BLINDNESS")
altered=[dict(r) for r in raters]; altered[1]["id"]="r1"
add("raters_duplicate_id",rater_guard(altered,authors),"UNKNOWN_HUMAN_RATER_QUALIFICATION_OR_BLINDNESS")
add("adjudicator_valid",adjudicator_guard({"disagreement":True,"third_rater":third},["r1","r2"],authors),"PASS")
for name,field,value in [("nonhuman","human",False),("unqualified","qualified",False),("identity_visible","identity_hidden",False),
                         ("order_visible","variant_order_hidden",False),("not_blind","blind",False),("missing_receipt","qualification_receipt_sha256",None)]:
    t=dict(third); t[field]=value
    add("adjudicator_"+name,adjudicator_guard({"disagreement":True,"third_rater":t},["r1","r2"],authors),"UNKNOWN_ADJUDICATOR_BLINDNESS_OR_QUALIFICATION")
t=dict(third); t["id"]="r1"
add("adjudicator_duplicate_id",adjudicator_guard({"disagreement":True,"third_rater":t},["r1","r2"],authors),"UNKNOWN_ADJUDICATOR_BLINDNESS_OR_QUALIFICATION")
t=dict(third); t["id"]="candidate-author"
add("adjudicator_author_overlap",adjudicator_guard({"disagreement":True,"third_rater":t},["r1","r2"],authors),"UNKNOWN_ADJUDICATOR_BLINDNESS_OR_QUALIFICATION")
add("no_disagreement_no_third",adjudicator_guard({"disagreement":False,"third_rater":None},["r1","r2"],authors),"PASS")
for name,actual,expected in cases:
    assert actual==expected,(name,actual,expected)
print("TI07_CORRECTED_HUMAN_REFERENCE_GUARD=PASS")
print(f"CASES={len(cases)}")
print(f"EXPECTED_OUTCOMES_MATCHED={len(cases)}/{len(cases)}")
print("FINITE_POSITIVE_HORIZON_REQUIRED=PASS")
print("TWO_QUALIFIED_HUMAN_BLIND_RATERS_REQUIRED=PASS")
print("THIRD_ADJUDICATOR_HUMAN_QUALIFIED_AND_BLIND_REQUIRED=PASS")
print("MODEL_HUMAN_REVIEWER_FINAL_CORPUS=NOT_EXERCISED")
print("C2=STOP_NON_EXECUTED")
print("LEVEL_QUALIFICATION=UNKNOWN")
