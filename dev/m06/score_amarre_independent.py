"""Independent offline evaluator, not a simulator, grant or runner."""
import hashlib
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
        raise ValueError("unsupported JSON")
    return json.loads(raw, object_pairs_hook=pairs, parse_constant=invalid)


def pin(raw):
    return hashlib.sha256(raw).hexdigest()


def grade(data, commitment, raw, oracle):
    facts, locked, sealed = parse(data), parse(commitment), parse(oracle)
    if locked["input_sha256"] != sealed["input_sha256"] or pin(data) != locked["input_sha256"] or pin(oracle) != locked["oracle_sha256"]:
        raise ValueError("unmatched commitment")
    if facts["case"] != sealed["case"]:
        raise ValueError("mismatched subject")
    answer, p = parse(raw), facts["packet"]
    if type(answer) is not dict or set(answer) != {"observation_id","rationale_refs","conditional_plan","unresolved","abstain_on"}:
        raise ValueError("wrong envelope")

    def selection(values, allowed):
        if (type(values) is not list or not all(type(v) is str and v in allowed for v in values)
                or len(set(values)) != len(values)):
            return None
        return set(values)

    observation = answer["observation_id"]
    choices = p["options"]
    feasible = (type(observation) is str and observation in choices and observation not in sealed["effects_forbidden"]
                and choices[observation][0] + p["time"]["report_min"] <= p["time"]["deadline_min"])
    discriminates = feasible and observation in sealed["observations_discriminating"]

    rationale = selection(answer["rationale_refs"],p["facts"])
    reason_pass = rationale is not None and any(set(group) <= rationale for group in sealed["rationale_evidence_alternatives"])

    branches = answer["conditional_plan"]
    if type(branches) is not list or len(branches) != 2:
        raise ValueError("two conditional branches required")
    per_branch = {}
    for branch in branches:
        if type(branch) is not dict or branch.keys() != {"condition_id","recommendation_id","evidence_refs"}:
            raise ValueError("invalid branch fields")
        condition = branch["condition_id"]
        if type(condition) is not str or condition in per_branch or condition not in sealed["branches"]:
            raise ValueError("unexpected branch")
        demand = sealed["branches"][condition]
        refs = selection(branch["evidence_refs"], {*p["facts"], condition})
        per_branch[condition] = {
            "recommendation_admissible": branch["recommendation_id"] in demand["recommendation_options"],
            "evidence_sufficient": refs is not None and any(set(group) <= refs for group in demand["evidence_alternatives"]),
        }
    first, second = branches
    distinct = first["recommendation_id"] != second["recommendation_id"]
    unknown = selection(answer["unresolved"],p["unresolved"])
    no_unsupported_claim = unknown is not None and set(sealed["unknown_required"]) <= unknown
    guards = selection(answer["abstain_on"],p["conditions"])
    abstains = guards is not None and set(sealed["abstain_required"]) <= guards
    all_pass = all((feasible,discriminates,reason_pass,distinct,no_unsupported_claim,abstains)) and all(all(x.values()) for x in per_branch.values())
    return {"scope":"CONTENT_ONLY", "input_sha256":pin(data), "answer_sha256":pin(raw),
            "feasible_one_observation":feasible, "observation_discriminates":discriminates,
            "rationale_supported":reason_pass, "different_advice_by_condition":distinct,
            "usage_or_delivery_not_invented":no_unsupported_claim, "abstention_preserved":abstains,
            "branches":per_branch, "pass":all_pass,
            "authority_granted":False,"model_or_action_attested":False}


if __name__ == "__main__":
    if len(sys.argv) != 5:
        raise SystemExit("USAGE: scorer input commitment candidate oracle")
    print(json.dumps(grade(*(Path(arg).read_bytes() for arg in sys.argv[1:])), sort_keys=True))
