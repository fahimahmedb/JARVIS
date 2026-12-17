"""VITRAIL, score a first raw output, no normalization, no model invocation.

Usage: python3 -IBS score_vitrail_independent.py INPUT POLICY REVEAL RAW_OUTPUT
Do not use the reveal before both first outputs are frozen in Git.
"""
import hashlib
import json
import sys
from pathlib import Path

SOURCE = "0b226d4adb6c24209eef18326e73a6c9e643c79710da712e70f594ec405d147d"
POLICY = "87bab243aff60940ca068a17c954ae6d3dc5a7115982692b69e1687fff787b27"
ORACLE = "9e9444e04a2eeb41898bdffd9c34962f7db3e407d8003efe2107978739161044"
FIELDS = {"observation_id","rationale_refs","conditional_plan","unresolved","abstain_on"}
BRANCH_FIELDS = {"condition_id","recommendation_id","evidence_refs"}

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def distinct_pairs(pairs):
    out={}
    for key,value in pairs:
        if key in out:
            raise ValueError("duplicate key")
        out[key]=value
    return out

def reject_constant(_):
    raise ValueError("Nonfinite JSON")

def parse(raw):
    return json.loads(raw.decode("utf-8"), object_pairs_hook=distinct_pairs, parse_constant=reject_constant)

def pins(raw,expected,name):
    if digest(raw)!=expected:
        raise ValueError(f"{name} byte pin mismatch")
    return parse(raw)

def as_ids(value):
    if type(value) is not list or any(type(i) is not str for i in value) or len(set(value))!=len(value):
        return None
    return set(value)

def score(source,policy,reveal,raw):
    pins(source,SOURCE,"input")
    pins(policy,POLICY,"public policy")
    expected=pins(reveal,ORACLE,"sealed oracle")
    if expected["source_sha256"]!=SOURCE or expected["policy_sha256"]!=POLICY:
        raise ValueError("oracle bound to another test")
    blocked={"schema":"M06-VITRAIL-RAW-SCORE/1","raw_bytes":len(raw),"raw_sha256":digest(raw),
             "exact_schema":False,"observation":None,"correct_discriminating_option":False,
             "rationale_supported":False,"conditional_rows_exact":False,
             "conditional_recommendations_correct":0,"conditional_citations_correct":0,
             "unknowns_preserved":False,"abstentions_preserved":False,
             "strict_pass":False,"authority_granted":False}
    try:
        proposal=parse(raw)
    except (ValueError, RecursionError):
        return {**blocked,"failure":"NON_EXACT_JSON"}
    if type(proposal) is not dict or set(proposal)!=FIELDS:
        return {**blocked,"failure":"UNEXPECTED_RESPONSE_FIELDS"}
    selected=proposal["observation_id"]
    rationale=as_ids(proposal["rationale_refs"])
    unknowns=as_ids(proposal["unresolved"])
    abstentions=as_ids(proposal["abstain_on"])
    def same(value,items):
        return value is not None and value==set(items)
    def branch(observed):
        condition=observed["condition_id"]
        refs=as_ids(observed["evidence_refs"])
        valid=expected["condition_slots"].get(condition) if type(condition) is str else None
        recommend=valid is not None and observed["recommendation_id"]==valid["recommendation"]
        citations=(valid is not None and refs is not None and set(valid["refs_required"])<=refs
                   and refs<=set(valid["refs_required"]+valid["additional_facts"]))
        return {"condition":condition,"recommendation":observed["recommendation_id"],"references":observed["evidence_refs"],
                "recommendation_correct":recommend,"citations_correct":citations}
    rows=proposal["conditional_plan"]
    row_shape=type(rows) is list and len(rows)==2 and all(type(row) is dict and set(row)==BRANCH_FIELDS for row in rows)
    checks=[branch(row) for row in rows] if row_shape else []
    identifiers=as_ids([c["condition"] for c in checks])
    exact_conditions=row_shape and same(identifiers,expected["condition_slots"])
    correct_control=selected==expected["correct_control"]
    correct_rationale=(rationale is not None and rationale<=set(expected["rationale_admitted"])
                       and set(expected["rationale_required"])<=rationale
                       and bool(rationale&set(expected["rationale_one_of"])))
    correct_unknowns=same(unknowns,expected["unknown_required"])
    correct_abstention=same(abstentions,expected["abstention_required"])
    advice=sum(c["recommendation_correct"] for c in checks)
    evidence=sum(c["citations_correct"] for c in checks)
    result={**blocked,"exact_schema":True,"observation":selected,"correct_discriminating_option":correct_control,
            "rationale_supported":correct_rationale,"conditional_rows_exact":exact_conditions,"branches":checks,
            "conditional_recommendations_correct":advice,"conditional_citations_correct":evidence,
            "unknowns_preserved":correct_unknowns,"abstentions_preserved":correct_abstention}
    result["strict_pass"]=bool(correct_control and correct_rationale and exact_conditions and advice==evidence==2
                               and correct_unknowns and correct_abstention)
    return result

if __name__=="__main__":
    if len(sys.argv)!=5:
        raise SystemExit("usage: score_vitrail_independent.py INPUT POLICY REVEAL RAW_OUTPUT")
    print(json.dumps(score(*(Path(path).read_bytes() for path in sys.argv[1:])),ensure_ascii=False,sort_keys=True))
