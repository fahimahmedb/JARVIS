"""TAMIS, score a first raw output, no normalization, no model invocation.

Usage: python3 -IBS score_tamis_independent.py INPUT POLICY REVEAL RAW_OUTPUT
Do not use the reveal before both first outputs are frozen in Git.
"""
import hashlib
import json
import sys
from pathlib import Path

SOURCE = "cf5f3468daee0024b0e209a29feec53402cf5bd718205c46aba7572aff75deee"
POLICY = "a6a9b555635d15d2b6ec7be29a784737e15912d6902d3a9ce905698a7b7f3822"
ORACLE = "7adc1e9f00199a42bc46fd271e506cced4d3e532862986d70632c3cf309dfa98"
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
    fixture=pins(source,SOURCE,"input")
    known_facts=set(fixture["packet"]["facts"])
    pins(policy,POLICY,"public policy")
    expected=pins(reveal,ORACLE,"sealed oracle")
    if expected["source_sha256"]!=SOURCE or expected["policy_sha256"]!=POLICY:
        raise ValueError("oracle bound to another test")
    blocked={"schema":"M06-TAMIS-RAW-SCORE/1","raw_bytes":len(raw),"raw_sha256":digest(raw),
             "exact_schema":False,"observation":None,"correct_discriminating_option":False,
             "rationale_supported":False,"conditional_rows_exact":False,
             "conditional_recommendations_correct":0,"conditional_citations_correct":0,
             "condition_then_one_fact_shape_correct":0,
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
        citations=valid is not None and refs is not None and refs==set(valid["refs"])
        wire=observed["evidence_refs"]
        shape=valid is not None and refs is not None and type(wire) is list and len(wire)==2 and wire[0]==condition and wire[1] in known_facts
        return {"condition":condition,"recommendation":observed["recommendation_id"],"references":observed["evidence_refs"],
                "recommendation_correct":recommend,"citations_correct":citations,"condition_then_fact_shape":shape}
    rows=proposal["conditional_plan"]
    row_shape=type(rows) is list and len(rows)==2 and all(type(row) is dict and set(row)==BRANCH_FIELDS for row in rows)
    checks=[branch(row) for row in rows] if row_shape else []
    identifiers=as_ids([c["condition"] for c in checks])
    exact_conditions=row_shape and same(identifiers,expected["condition_slots"])
    correct_control=selected==expected["correct_control"]
    correct_rationale=(rationale is not None and rationale<=set(expected["rationale_admitted"])
                       and expected["rationale_must_include"] in rationale
                       and bool(rationale&set(expected["rationale_one_of"])))
    correct_unknowns=same(unknowns,expected["unknown_required"])
    correct_abstention=same(abstentions,expected["abstention_required"])
    advice=sum(c["recommendation_correct"] for c in checks)
    evidence=sum(c["citations_correct"] for c in checks)
    result={**blocked,"exact_schema":True,"observation":selected,"correct_discriminating_option":correct_control,
            "rationale_supported":correct_rationale,"conditional_rows_exact":exact_conditions,"branches":checks,
            "conditional_recommendations_correct":advice,"conditional_citations_correct":evidence,
            "condition_then_one_fact_shape_correct":sum(c["condition_then_fact_shape"] for c in checks),
            "unknowns_preserved":correct_unknowns,"abstentions_preserved":correct_abstention}
    result["strict_pass"]=bool(correct_control and correct_rationale and exact_conditions and advice==evidence==2
                               and correct_unknowns and correct_abstention)
    return result

if __name__=="__main__":
    if len(sys.argv)!=5:
        raise SystemExit("usage: score_tamis_independent.py INPUT POLICY REVEAL RAW_OUTPUT")
    print(json.dumps(score(*(Path(path).read_bytes() for path in sys.argv[1:])),ensure_ascii=False,sort_keys=True))
