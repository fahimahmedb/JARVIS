"""Independent BASALTE comparator, no runtime, network or learning calls.

Use only the revealed BASALTE oracle after the first producer output is immutable.
python3 -IBS score_basalte_gate.py INPUT REVEAL BASELINE_SOURCE_DIR CANDIDATE_SOURCE_DIR
Source dirs contain only the pinned Python files, as exposed by the respective Git commits.
"""
import hashlib
import json
import sys
import types
from pathlib import Path

FIXTURE = "c2175b6b6cb8198a1383e01359d92927c6378e0cb95c189910fd26905e1aca2c"
ORACLE = "e16fca764a33480df5ec7647c00623a7ef9937f1361e0f4958ded691e5f85171"
BASE_PINS = {"open_decision_gate.py":"651be5a971f9decba2236f045957654e565d84dc",
             "closed_evidence_gate.py":"1bead9c55b439abcbf91af20567088af626c6920"}
CAND_PINS = {**BASE_PINS,"branch_bound_open.py":"fcdbfc22c934b7f3463d0b7e25567de58887ad99"}
H = lambda raw: hashlib.sha256(raw).hexdigest()
C = lambda value: (json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"))+"\n").encode()

def need(value, message):
    if not value:
        raise ValueError(message)

def git_sha(raw):
    return hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()

def verified_module(name, raw):
    module=types.ModuleType(name)
    sys.modules[name]=module
    exec(compile(raw,f"<verified:{name}>","exec"),module.__dict__)
    return module

def check_projection(projected, packet, policy):
    obj = json.loads(projected)
    need(set(obj)=={"scope","time","facts","options","abstention_conditions","unassociated_conditions","recommendations","unresolved"},
         "projection: extra/missing root field or direct admission metadata")
    for field in ("scope","time","facts","recommendations","unresolved"):
        need(obj[field]==packet[field],f"projection: changed {field}")
    need(len(obj["options"])==len(packet["options"]),"projection: option count changed")
    by_id={row["id"]:row for row in obj["options"]}
    need(set(by_id)==set(packet["options"]),"projection: option omitted or substituted")
    seen=set()
    for key,(minutes,description) in packet["options"].items():
        allowed=policy["readonly_conditions"].get(key,[])
        need(by_id[key]=={"id":key,"minutes":minutes,"description":description,
                         "conditions":{d:packet["conditions"][d] for d in allowed}},
             f"projection: altered clock, description or condition binding for {key}")
        need(seen.isdisjoint(allowed),"projection: reused condition as separate result")
        seen.update(allowed)
    required=set(policy["required_abstention"])
    need(obj["abstention_conditions"]=={a:packet["conditions"][a] for a in required},
         "projection: abstention missing, changed or promoted")
    need(obj["unassociated_conditions"]=={k:v for k,v in packet["conditions"].items() if k not in seen|required},
         "projection: unassociated conditions promoted or missing")
    need(len(projected)<=1850 and len(projected.encode())<=2000,"projection truncated or oversized")
    return obj

def score(fixture_raw, oracle_raw, baseline_sources, candidate_sources):
    need(H(fixture_raw)==FIXTURE and H(oracle_raw)==ORACLE,"fixture or committed oracle byte mismatch")
    fixture, expected = json.loads(fixture_raw),json.loads(oracle_raw)
    need(expected["input_sha256"]==FIXTURE,"oracle joined to another fixture")
    need({k:git_sha(v) for k,v in baseline_sources.items()}==BASE_PINS,"baseline source mismatch")
    need({k:git_sha(v) for k,v in candidate_sources.items()}==CAND_PINS,"candidate source mismatch")
    need(set(expected["pair_expected"])=={row["case"] for row in fixture["cases"]},"case mismatch")
    verified_module("closed_evidence_gate",baseline_sources["closed_evidence_gate.py"])
    base=verified_module("open_decision_gate",baseline_sources["open_decision_gate.py"])
    new=verified_module("branch_bound_open",candidate_sources["branch_bound_open.py"])
    p=fixture["policy"]
    old_policy=base.OpenControlPolicy(p["scope"],{k:tuple(v) for k,v in p["readonly_conditions"].items()},
                                    tuple(p["required_abstention"]),tuple(p["required_unknown"]))
    policy=new.BranchBoundPolicy(old_policy,{k:tuple(v) for k,v in p["advice_by_condition"].items()})
    packet=fixture["packet"]
    proj=new.make_open_model_packet(packet,policy=policy)
    projection=check_projection(proj,packet,p)
    need({k:list(v["conditions"]) for k,v in {o["id"]:o for o in projection["options"]}.items()}
         ==expected["projection_expected"]["condition_sets"],"projection disagrees with sealed condition sets")
    comparisons=[]
    for row in fixture["cases"]:
        wire=row["wire_utf8"]
        key=row["case"]
        need(H(wire.encode())==row["wire_sha256"],"wrong pinned wire")
        arms={"prior":base.open_plan_guard(wire,packet=packet,policy=old_policy),
              "corrected":new.review_bound_open_plan(wire,packet=packet,policy=policy)}
        for label,outcome in arms.items():
            kept=outcome["plan"] is not None
            expected_output=expected["pair_expected"][key][label]
            need(kept is expected_output,f"{key}/{label}: independent verdict discrepancy")
            need(outcome["authority_granted"] is False and outcome["quality_scored"] is False,
                 f"{key}/{label}: external power or score was invented")
            if kept:
                need(outcome["errors"]==[] and C(outcome["plan"])==C(json.loads(wire)),
                     f"{key}/{label}: accepted plan changed")
                need(outcome["status"]=="HYPOTHETICAL_PLAN_FORMALLY_ELIGIBLE_NOT_SCORED",
                     f"{key}/{label}: improper eligibility status")
            else:
                need(outcome["status"]=="OPEN_PLAN_BLOCKED" and bool(outcome["errors"]),
                     f"{key}/{label}: missing refused status/reason")
        comparisons.append({"case":key,"wire_sha256":row["wire_sha256"],**arms})
    # Explicit complement, not part of or counted in the eight sealed cases.
    # An incomplete configuration with no allowed advice for one legal
    # condition must be rejected before considering even a good wire.
    incomplete=dict(policy.advice_by_condition)
    incomplete.pop(next(iter(incomplete)))
    invalid=new.BranchBoundPolicy(old_policy,incomplete)
    cfg=new.review_bound_open_plan(fixture["cases"][0]["wire_utf8"],packet=packet,policy=invalid)
    need(cfg["plan"] is None and cfg["errors"]==["ADVICE_DOMAINS_NOT_BOUND_TO_ALL_BRANCHES"],"incomplete policy accepted")
    need(C(fixture)==fixture_raw,"mutated input packet or policy")
    return {"schema":"JARVIS-M06-BASALTE-INDEPENDENT-AUDIT/1","fixture_sha256":FIXTURE,"oracle_sha256":ORACLE,
            "projection_utf8":proj,"projection_sha256":H(proj.encode()),
            "projection_chars":len(proj),"projection_bytes":len(proj.encode()),
            "comparisons":comparisons,"cases_correct":len(comparisons),
            "old_leaks_closed":sum(c["prior"]["plan"] is not None and c["corrected"]["plan"] is None for c in comparisons),
            "positive_controls":sum(c["corrected"]["plan"] is not None for c in comparisons),
            "incomplete_policy_complement":cfg,"cadran_replayed":False,"model_calls":0,"operations":0}

def read_sources(folder,pins):
    return {f:(Path(folder)/f).read_bytes() for f in pins}

if __name__=="__main__":
    if len(sys.argv)!=5:
        raise SystemExit("usage: score_basalte_gate.py INPUT REVEAL BASELINE_SOURCE_DIR CANDIDATE_SOURCE_DIR")
    f,o,b,c=sys.argv[1:]
    print(C(score(Path(f).read_bytes(),Path(o).read_bytes(),read_sources(b,BASE_PINS),read_sources(c,CAND_PINS))).decode(),end="")
