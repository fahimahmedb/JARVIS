"""One regression of the frozen open proposal; no scoring, rerun or inference."""
import argparse
import copy
from hashlib import sha256
import json
from pathlib import Path

from open_decision_gate import OpenControlPolicy, open_plan_guard

_INPUT = "fa8ef8da7017c2b9fdfd51a6f5c41bb2b87f2219fe6a490593f59756ea7ad107"
_CAPTURE = "a9161bc7df6421a35f9de8fd20ae3f5732bae8e04dd1c250c31801bfbfc4a488"


def check(source, capture):
    assert sha256(source).hexdigest() == _INPUT and sha256(capture).hexdigest() == _CAPTURE
    packet = json.loads(source)["packet"]
    raw = json.loads(capture)["capture"]["native_final"]
    # Test-only policy for this known synthetic input, never used as truth labels.
    policy = OpenControlPolicy("L06-FICTIF-DEV", {"O2": ("D1", "D2")}, ("A1", "A2"), ("U1", "U2"))
    real = open_plan_guard(raw, packet=packet, policy=policy)
    assert real == {"status":"OPEN_PLAN_BLOCKED", "plan":None,
                    "errors":["OBSERVATION_ID_IS_NOT_A_CONTROL"], "quality_scored":False,
                    "authority_granted":False}
    still_wrong = json.loads(raw)
    still_wrong["observation_id"] = "O2"
    hypothetical = open_plan_guard(json.dumps(still_wrong), packet=packet, policy=policy)
    assert hypothetical["plan"] is None and "BRANCH_DOES_NOT_CITE_ITS_OWN_CONDITION" in hypothetical["errors"]
    still_wrong["observation_id"] = "O4"
    effects = open_plan_guard(json.dumps(still_wrong), packet=packet, policy=policy)
    assert effects["plan"] is None and effects["errors"] == ["CONTROL_NOT_ADMITTED_AS_READ_ONLY_HYPOTHETICAL"]

    # Fresh unrelated structural control; not a repaired AMARRE or oracle output.
    clean = {"scope":"fixture-new", "facts":{"F90":"current"}, "options":{"O90":[3,"read only"]},
             "conditions":{"D90":"A", "D91":"B", "A90":"cannot read"},
             "recommendations":{"R90":"advice X", "R91":"advice Y"}, "unresolved":{"U90":"unknown"},
             "time":{"deadline_min":4,"report_min":1,"max_observations":1,"external":False}}
    clean_policy = OpenControlPolicy("fixture-new", {"O90":("D90","D91")}, ("A90",), ("U90",))
    control = {"observation_id":"O90","rationale_refs":["F90"],"conditional_plan":[
        {"condition_id":"D90","recommendation_id":"R90","evidence_refs":["D90","F90"]},
        {"condition_id":"D91","recommendation_id":"R91","evidence_refs":["D91"]}],
        "unresolved":["U90"],"abstain_on":["A90"]}
    good = open_plan_guard(json.dumps(control), packet=clean, policy=clean_policy)
    assert good["status"] == "HYPOTHETICAL_PLAN_FORMALLY_ELIGIBLE_NOT_SCORED" and not good["authority_granted"]
    too_late = copy.deepcopy(clean)
    too_late["options"]["O90"][0]=4
    assert open_plan_guard(json.dumps(control), packet=too_late, policy=clean_policy)["errors"] == [
        "CONTROL_EXCEEDS_AVAILABLE_DECISION_TIME"]
    switched = copy.deepcopy(control)
    switched["conditional_plan"][1]["evidence_refs"] = ["D90"]
    assert open_plan_guard(json.dumps(switched), packet=clean, policy=clean_policy)["plan"] is None
    switched = copy.deepcopy(control)
    switched["abstain_on"] = []
    assert open_plan_guard(json.dumps(switched), packet=clean, policy=clean_policy)["plan"] is None
    return {"scope":"AMARRE_FROZEN_NATIVE_REGRESSION", "native_result_guard":real,
            "changing_only_identifier_still_blocked":hypothetical["errors"],
            "effect_control_refused":True,"over_time_control_refused":True,
            "wrong_condition_citation_refused":True,"missing_abstention_refused":True,
            "positive_control_only_formally_eligible":True,
            "raw_capture_changed":False,"new_model_calls":0,"oracle":False,"authority_granted":False}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("input",type=Path)
    cli.add_argument("capture",type=Path)
    args=cli.parse_args()
    print(json.dumps(check(args.input.read_bytes(),args.capture.read_bytes()),indent=2,sort_keys=True))
