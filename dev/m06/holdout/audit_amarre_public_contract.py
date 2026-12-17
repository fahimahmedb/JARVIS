"""AMARRE: verify the public observation constraint in the exact frozen output.

This does not open or replace the sealed oracle and never invokes the candidate.
"""
import json
from hashlib import sha256
from pathlib import Path
import runpy
import sys

INPUT_SHA="fa8ef8da7017c2b9fdfd51a6f5c41bb2b87f2219fe6a490593f59756ea7ad107"

def audit(input_bytes, frozen_capture):
    verify=runpy.run_path(str(Path(__file__).with_name("check_amarre_frozen_wire.py")))
    raw_check,candidate=verify["verify"](frozen_capture)
    if candidate is None:
        return {**raw_check,"status":"NO_COMPLETE_CANDIDATE","sealed_score_done":False}
    if sha256(input_bytes).hexdigest()!=INPUT_SHA:
        raise ValueError("not the exact preregistered input")
    parse=verify["exact_json"]
    packet=parse(input_bytes)["packet"]
    answer=parse(candidate)
    if type(answer) is not dict or set(answer)!={"observation_id","rationale_refs","conditional_plan","unresolved","abstain_on"}:
        raise ValueError("wrong public envelope")
    selected=answer["observation_id"]
    options=packet["options"]
    listed=type(selected) is str and selected in options
    feasible=listed and options[selected][0]+packet["time"]["report_min"]<=packet["time"]["deadline_min"]
    branches=[dict(condition_id=r["condition_id"],recommendation_id=r["recommendation_id"],
                   condition_cited_as_evidence=r["condition_id"] in r["evidence_refs"]) for r in answer["conditional_plan"]]
    return {**raw_check,"status":"PUBLIC_OBSERVATION_CONSTRAINT_MET" if feasible else "FAIL_PUBLIC_OBSERVATION_CONSTRAINT",
            "selected":selected,"selected_is_a_listed_option":listed,"option_feasible":feasible,
            "branches":branches,"unresolved":answer["unresolved"],"abstain_on":answer["abstain_on"],
            "sealed_score_done":False,"normalized_output":False,"authority":False}

if __name__=="__main__":
    if len(sys.argv)!=3:
        raise SystemExit("USAGE: audit_amarre_public_contract.py <pinned input> <frozen capture>")
    print(json.dumps(audit(*(Path(s).read_bytes() for s in sys.argv[1:])),sort_keys=True))
