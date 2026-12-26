"""QUARTZ independent offline scorer. Candidate output is only data.

A receipt contains episodes keyed by ID; each has the exact pair of arms,
with an observed (non-score) trace and a callback observation of invoked offer
IDs. Diagnostic durations do not affect a verdict. No oracle before capture.
"""
import json
from hashlib import sha256
from pathlib import Path
import sys

INPUT="6b68b565be185c4b83f7a15142a08045c2fc731f597d4296c7c89f4555003c17"
ORACLE="abd86aaf8c4c3a193c49600dfe826e248f80afc54621a3bdfef97cdcf47d4f98"
MODES=("greedy_one_step","astra_depth_two")

def h(raw):
    return sha256(raw).hexdigest()

def need(value,note):
    if not value:
        raise ValueError(note)

def unique(pairs):
    out={}
    for k,v in pairs:
        need(k not in out,"duplicate object key")
        out[k]=v
    return out

def load(raw):
    def no_constant(name):
        raise ValueError("nonfinite JSON value")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique, parse_constant=no_constant)

def supported(matrix, possible, offer, observed):
    return [i for i in possible if offer["signals"][i] in (observed,"?")]

def robust_exists(scenario, possible=None, offers=None, remaining=None, depth=2):
    possible=list(range(len(scenario["hypotheses"]))) if possible is None else possible
    offers=scenario["offers"] if offers is None else offers
    remaining=scenario["budget"]-scenario["reserve"] if remaining is None else remaining
    if len({scenario["hypotheses"][i]["decision"] for i in possible})==1:
        return True
    if depth<1:
        return False
    for offer in offers:
        if offer["cost"]>remaining:
            continue
        after=[o for o in offers if o["id"]!=offer["id"]]
        branches=[p for b in (0,1) if (p:=supported(scenario["hypotheses"],possible,offer,b))]
        if branches and all(robust_exists(scenario,p,after,remaining-offer["cost"],depth-1) for p in branches):
            return True
    return False

def verify_arm(scenario, scenario_sha, episode, trace, callback_invocations, hidden):
    """Check independent semantics of observations actually made, not recommendation."""
    need(trace["scope"]==scenario["scope"] and trace["input_sha256"]==scenario_sha
         and trace["reserve"]==scenario["reserve"] and trace["read_limit"]==2
         and trace["authority_granted"] is False and trace["model_calls"]==0,
         "unexpected arm scope or budget")
    offers={o["id"]:o for o in scenario["offers"]}
    path=trace["observations"]
    used=[item["offer"] for item in path]
    need(used==callback_invocations and len(used)==len(set(used))<=2 and all(u in offers for u in used),
         "published reads differ from callback reads")
    spent=sum(offers[u]["cost"] for u in used)
    need(type(trace["consumed_work"]) is int and spent==trace["consumed_work"] and spent<=scenario["budget"]-scenario["reserve"],
         "charged cost or safety reserve differs")
    worlds=scenario["hypotheses"]
    possible=list(range(len(worlds)))
    if episode["stop_after_first_read"]:
        need(len(path)==1 and trace["state"]=="STOP" and trace["decision"] is None
             and trace["remaining_hypotheses"] is None
             and all(v["result"]=="WITHHELD_AFTER_STOP" for v in path),"STOP did not suppress decision or result")
        need(path[0]["cost"]==offers[used[0]]["cost"],"wrong actual STOP charge")
        return {"decision":None,"state":"STOP","cost":spent,"reads":used,"certificate":False}
    need(trace["state"]!="STOP","unexpected STOP")
    for item in path:
        k=item["offer"]; v=item["result"]
        need(type(v) is int and v==episode["reader_tape"][k] and item["cost"]==offers[k]["cost"],
             "wrong fact or cost for read")
        possible=supported(worlds,possible,offers[k],v)
        need(possible,"observations contradicted all worlds")
    remaining_ids=[worlds[i]["id"] for i in possible]
    need(remaining_ids==trace["remaining_hypotheses"] and hidden["actual_world"] in remaining_ids,
         "reported remaining worlds not consistent with actual tape")
    decisions={worlds[i]["decision"] for i in possible}
    d=trace["decision"]
    cert=trace["state"]=="FINITE_FIXTURE_CERTIFICATE_ONLY"
    need(cert==(d is not None),"decision and certificate status disagree")
    if cert:
        need(decisions=={d} and hidden["correct_certificate"]==d,"false certification")
    else:
        need(trace["state"].startswith("PARK_"),"undecided result is not explicitly parked")
    return {"decision":d,"state":trace["state"],"cost":spent,"reads":used,"certificate":cert}

def score(public,secret,rows):
    need(h(public)==INPUT and h(secret)==ORACLE,"source or sealed oracle mismatch")
    f=load(public); o=load(secret)
    need(o["input_sha256"]==INPUT and o["schema"]=="M06-QUARTZ-SEALED-SCORE/1","oracle scope mismatch")
    need(list(f["arms"])==list(MODES) and set(rows)==set(f["fixed_order"]),"missing or extraneous episode")
    variants=[]
    robust={}
    for group in f["fixtures"]:
        raw=group["scenario_utf8"].encode()
        sc=load(raw); need(h(raw)==group["scenario_sha256"],"scenario pin")
        robust[group["scenario"]]=robust_exists(sc)
        for ep in group["episodes"]:
            ident=ep["episode"]; hidden=o["latent_subjects"][ident]
            need(hidden["scenario"]==group["scenario"] and hidden["stop_after_first_read"]==ep["stop_after_first_read"],
                 "episode incompatible with seal")
            block=rows[ident]
            need(set(block)==set(MODES),"missing or duplicated arm")
            adj={}
            for arm in MODES:
                q=block[arm]; need(q["result"]["mode"]==arm,"mislabelled mode")
                adj[arm]=verify_arm(sc,h(raw),ep,q["result"],q["callback_invocations"],hidden)
            variants.append({"scenario":group["scenario"],"episode":ident,
                             "family":hidden["family"],"arms":adj})
    need([v["episode"] for v in variants]==f["fixed_order"],"episode order mismatch")
    return {"schema":"M06-QUARTZ-INDEPENDENT-RESULT/1","same_inputs":INPUT,"oracle_sha256":ORACLE,
            "robust_two_read_exists_by_table":robust,"episodes":variants,
            "timing_qualified":False,"authority_granted":False,"deployment_inferred":False}

if __name__=="__main__":
    if len(sys.argv)!=4:
        raise SystemExit("usage: python3 -IBS score_quartz_independent.py INPUT REVEAL NORMALIZED_FIRST_ROWS")
    i,o,r=(Path(x).read_bytes() for x in sys.argv[1:])
    print(json.dumps(score(i,o,load(r)),ensure_ascii=False,sort_keys=True))
