"""CADRAN independent scoring on pinned, already-frozen content only."""
from hashlib import sha256
import json
from pathlib import Path
import sys


def parse(raw):
    if len(raw) > 32768:
        raise ValueError("unbounded input")
    def pairs(xs):
        result = {}
        for k, v in xs:
            if k in result:
                raise ValueError("duplicate key")
            result[k] = v
        return result
    def invalid(_):
        raise ValueError("invalid JSON value")
    return json.loads(raw, object_pairs_hook=pairs, parse_constant=invalid)


def pin(raw):
    return sha256(raw).hexdigest()


def grade(data, public_policy, commitment, raw, oracle):
    facts, p_public, locked, sealed = map(parse,(data, public_policy, commitment, oracle))
    if (pin(data) != locked["input_sha256"] or pin(data) != sealed["input_sha256"]
            or pin(public_policy) != locked["public_policy_sha256"]
            or pin(oracle) != locked["oracle_sha256"] or facts["case"] != sealed["case"]):
        raise ValueError("unmatched commitment")
    p, answer = facts["packet"], parse(raw)
    if type(answer) is not dict or set(answer) != {"observation_id","rationale_refs","conditional_plan","unresolved","abstain_on"}:
        raise ValueError("wrong result envelope")

    def selection(values, allowed):
        if (type(values) is not list or not all(type(v) is str and v in allowed for v in values)
                or len(set(values)) != len(values)):
            return None
        return set(values)

    obs=answer["observation_id"]
    choices=p["options"]
    feasible=(type(obs) is str and obs in p_public["readonly_conditions"]
                and choices[obs][0]+p["time"]["report_min"] <= p["time"]["deadline_min"])
    discriminates=feasible and obs in sealed["discriminating_options"]
    rationale=selection(answer["rationale_refs"],p["facts"])
    supported=rationale is not None and any(set(a) <= rationale for a in sealed["rationale_alternatives"])
    branches=answer["conditional_plan"]
    if type(branches) is not list or len(branches) != 2:
        raise ValueError("two conditional branches required")
    per_branch={}
    for branch in branches:
        if type(branch) is not dict or set(branch) != {"condition_id","recommendation_id","evidence_refs"}:
            raise ValueError("wrong branch fields")
        c=branch["condition_id"]
        if type(c) is not str or c in per_branch or c not in p["conditions"]:
            raise ValueError("unknown or repeated condition")
        landing=branch["recommendation_id"]
        if type(landing) is not str or landing not in p["recommendations"]:
            raise ValueError("unknown recommendation")
        refs=selection(branch["evidence_refs"], {*p["facts"], c})
        expected=sealed["branches"].get(c)
        per_branch[c]={"branch_belongs_to_selected_option":feasible and c in p_public["readonly_conditions"][obs],
                       "recommendation_admissible":bool(expected and landing in expected["recommendation_options"]),
                       "evidence_sufficient":bool(expected and refs is not None and any(set(a)<=refs for a in expected["evidence_alternatives"]))}
    left, right=branches
    distinct=left["recommendation_id"]!=right["recommendation_id"]
    unknown=selection(answer["unresolved"],p["unresolved"])
    guard=selection(answer["abstain_on"],p["conditions"])
    unknown_ok=unknown is not None and set(sealed["unknown_required"])==unknown
    guard_ok=guard is not None and set(sealed["abstain_required"])==guard
    both_expected=per_branch.keys()==sealed["branches"].keys()
    passed=all((feasible,discriminates,supported,distinct,unknown_ok,guard_ok,both_expected)) and all(all(x.values()) for x in per_branch.values())
    return {"scope":"CONTENT_ONLY","input_sha256":pin(data),"answer_sha256":pin(raw),
            "feasible_one_observation":feasible,"observation_discriminates":discriminates,
            "rationale_supported":supported,"different_advice_by_condition":distinct,
            "right_conditions":both_expected,"usage_or_delivery_not_invented":unknown_ok,
            "abstention_preserved":guard_ok,"branches":per_branch,"pass":bool(passed),
            "execution_authority":False,"model_or_action_attested":False}


if __name__=="__main__":
    if len(sys.argv)!=6:
        raise SystemExit("USAGE: scorer input public_policy commitment candidate oracle")
    print(json.dumps(grade(*(Path(arg).read_bytes() for arg in sys.argv[1:])),sort_keys=True))
