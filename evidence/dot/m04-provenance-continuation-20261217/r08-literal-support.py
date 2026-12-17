"""R08 DEV contrast: path counts vs exact-content-linked literal support."""
import hashlib
from itertools import product
import json
from pathlib import Path
import sys

PINS={
    "m03-vector.json": {
        "commit": "b058db6d56f4720603cd9c9644e546b3abef36d2",
        "path": "evidence/dot/m03-multisource-20261217/fixture_vector.json",
        "blob": "e805e5053e23449496055b76e8de6807c90b38ff"
    },
    "m04-terminal.log": {
        "commit": "f7ae5ba0f42e71eab64ea64b388653f554099910",
        "path": "evidence/dot/m04-provenance-continuation-20261217/terminal.log",
        "blob": "1510ec293333de369fe6f125620deff7c43b0e66"
    },
    "m04-profiled.json": {
        "commit": "8311e5b30f63b41af908c1e467f660cdf8f2aec6",
        "path": "evidence/dot/m04-provenance-continuation-20261217/profiled-handoff.json",
        "blob": "cfe0d168d7906445c84f1992b338e2624d3d45fb"
    },
    "m06-prior.json": {
        "commit": "387a4de54424ca1cec9cd5f0ea11c5597bfb1bc4",
        "path": "evidence/dot/m06-assurance-continuation-20261217/proof.json",
        "blob": "a6067e01cdc4959e4afbf6f784b1040941d05fd7"
    },
    "wire-a.json": {
        "commit": "f7ae5ba0f42e71eab64ea64b388653f554099910",
        "path": "evidence/dot/m04-provenance-continuation-20261217/wire-a.json",
        "blob": "394209d8bda65e9e4e9f60f0c2d0af9da1747eef"
    },
    "wire-b.json": {
        "commit": "f7ae5ba0f42e71eab64ea64b388653f554099910",
        "path": "evidence/dot/m04-provenance-continuation-20261217/wire-b.json",
        "blob": "3302172287439a10ec41e829547df040cd24f32b"
    },
    "wire-c.json": {
        "commit": "f7ae5ba0f42e71eab64ea64b388653f554099910",
        "path": "evidence/dot/m04-provenance-continuation-20261217/wire-c.json",
        "blob": "fc197c953d26d234ef43398837847c147dec731c"
    },
    "r08-claim-reference.md": {
        "commit": "9611e63b7c0bdd6f8345596f2729b610cf932a19",
        "path": "evidence/r08/claim-level-evidence-oracle-relay-20261216/RECEIPT.md",
        "blob": "cc4c4970e459673563bccced9390fb6a0309123e"
    },
    "r08-independence-reference.md": {
        "commit": "7f53dc2ee7259f4d3e3486951c6e7cb0fcdd8975",
        "path": "evidence/r08/independence-unit-decision-proposal-20261216/DECISION_PROPOSAL.md",
        "blob": "414005e7cdc0bca1df272be7a60373e6a054e314"
    }
}
PATHS=("docs/a.txt","evidence/b.txt","brief.txt")
WIRE=("wire-a.json","wire-b.json","wire-c.json")
CASES=("alpha","gamma","ABSENT_A","ABSENT_B","ABSENT_C")
SEMANTICS="CASE_SENSITIVE_LITERAL_FIRST_MATCH_PER_LINE"

class Refusal(ValueError):
    pass

def need(ok,reason):
    if not ok:
        raise Refusal(reason)

def sha(b):
    return hashlib.sha256(b).hexdigest()

def oid(b):
    return hashlib.sha1(f"blob {len(b)}\0".encode()+b).hexdigest()

def can(row):
    return json.dumps(row,sort_keys=True,separators=(",",":"),ensure_ascii=False,
                      allow_nan=False).encode("utf-8")

def strict(b):
    def pairs(xs):
        obj={}
        for k,v in xs:
            need(k not in obj,"DUPLICATE_OBJECT_KEY")
            obj[k]=v
        return obj
    return json.loads(b,object_pairs_hook=pairs)

def source_join(raw):
    need(type(raw) is dict and raw.keys()==PINS.keys(),"EVIDENCE_FILES")
    for n,v in raw.items():
        need(type(v) is bytes and oid(v)==PINS[n]["blob"],"PIN:"+n)
    vector=strict(raw["m03-vector.json"]);env=vector["envelope"]
    actual=strict(raw["m04-profiled.json"])
    m06=strict(raw["m06-prior.json"])
    lines=raw["m04-terminal.log"].decode().splitlines()
    out=[s[7:] for s in lines if s.startswith("OUTPUT ")]
    need(len(out)==1,"M04_OUTPUT_COUNT")
    old=strict(out[0])
    need([r["path"] for r in env["sources"]]==list(PATHS)
         and env["sources"]==vector["request"]["manifest"]
         and sha(can(vector["request"]))==env["request_digest"]
         and sha(can(env))==actual["envelope_sha256"]==vector["binding_event"]["envelope_sha256"]
         and actual["fence_sha256"]==m06["fence_sha256"]==vector["binding_event"]["fence_sha256"]
         and actual["citation"]=="NEW_REVIEW_OF_THIS_PROFILED_HANDOFF_REQUIRED"
         and actual["clearance_granted"] is False
         and actual["task_finish"]=="NOT_EXECUTED"
         and m06["authority_granted"] is False and m06["claim"]=="UNKNOWN"
         and [r["path"] for r in actual["sources"]]==[r["path"] for r in m06["paths"]]==list(PATHS),
         "EVIDENCE_SUBJECT")
    roster={}
    for s,r,c,n in zip(env["sources"],actual["sources"],m06["paths"],WIRE,strict=True):
        w=strict(raw[n]); p=s["path"]
        need(raw[n].decode()==old["wires"][p] and
             sha(raw[n])==r["wire_sha256"]==c["raw_wire_sha256"] and
             sha(can(w))==r["canonical_sha256"]==c["wire_sha256"] and
             w["commit"]==env["commit"]==actual["commit"]==m06["subject_commit"] and
             (w["path"],w["source_blob"],w["source_sha256"])==
             (p,s["blob_oid"],s["sha256"]) and
             (r["blob"],r["text_sha256"])==(s["blob_oid"],s["sha256"]) and
             w["search_semantics"]==SEMANTICS and w["controller_coverage"]=="COMPLETE_VERIFIED"
             and [x["query"] for x in w["searches"]]==s["queries"] and
             all(type(x["matching_lines"]) is int and x["matching_lines"]>=0 for x in w["searches"]),
             "WIRE_CONTEXT")
        roster[p]={"id":(s["blob_oid"],s["sha256"]),
                   "observed":{x["query"]: int(x["matching_lines"]>0) for x in w["searches"]}}
    return roster,actual,m06

def summarize(rows, states):
    """Finite exact counts conditioned on byte equality and one literal semantics."""
    need(list(rows)==list(states) and bool(rows),"PATHS")
    groups={}
    for p,id_ in rows.items():
        y=states[p]
        need(y is None or type(y) is int and y in (0,1),"STATE")
        groups.setdefault(id_,[]).append((p,y))
    feasible={(0,0)}
    report={}
    for group in groups.values():
        proven={y for _,y in group if y is not None}
        need(len(proven)<=1,"CONFLICT_SAME_BYTES_LITERAL")
        choices=proven or {0,1}
        feasible={(a+y*len(group),b+y) for a,b in feasible for y in choices}
        for path,y in group:
            report[path]=("OBSERVED_PRESENT" if y else "OBSERVED_ABSENT") if y is not None else (
                ("DERIVED_PRESENT_SAME_BYTES" if next(iter(proven)) else "DERIVED_ABSENT_SAME_BYTES")
                if proven else "NOT_OBSERVED")
    known_yes=sum(v==1 for v in states.values())
    unknown=sum(v is None for v in states.values())
    return dict(pairs=sorted([p,c] for p,c in feasible),
                independent_path_bits= list(range(known_yes,known_yes+unknown+1)),
                path_states=report,scientific_independence="UNKNOWN")

def oracle(ids, states):
    """Independent tiny oracle: enumerate candidate assignments to every path."""
    out=set()
    for assignment in product((0,1),repeat=len(ids)):
        if any(s is not None and s!=y for s,y in zip(states,assignment,strict=True)):
            continue
        if any(ids[i]==ids[j] and assignment[i]!=assignment[j]
               for i in range(len(ids)) for j in range(i)):
            continue
        out.add((sum(assignment),len({ids[i] for i,y in enumerate(assignment) if y})))
    return sorted([p,c] for p,c in out)

def decide(pairs,n,unit):
    if unit=="INDEPENDENT_ORIGIN":
        return "UNKNOWN"
    need(unit in {"PATH","DISTINCT_BYTES"} and type(n) is int and n>=0,"UNIT_OR_THRESHOLD")
    j=int(unit=="DISTINCT_BYTES")
    truths={r[j]==n for r in pairs}
    return "UNKNOWN" if len(truths)>1 else ("PROVED" if True in truths else "REFUSED")

def run(data):
    roster,bound,old_m06=source_join(data)
    ids=[r["id"] for r in roster.values()]
    need(len(set(ids))==2 and ids[0]==ids[1] and ids[1]!=ids[2],"CALIBRATION_ROSTER")
    r_id=dict(zip(PATHS,ids,strict=True))

    # These bytes are used only by the independent fixture oracle, never to
    # turn an unrequested archived query into an observed or authorized query.
    x=b"alpha shared proof\n"+b"x"*(17000-19)
    z=b"gamma unique proof\n"+b"y"*(80-19)
    contents=dict(zip(PATHS,(x,x,z),strict=True))
    need(all((oid(b),sha(b))==roster[p]["id"] for p,b in contents.items()),"ORACLE_BYTES")

    evidence={}
    for q in CASES:
        states={p:r["observed"].get(q) for p,r in roster.items()}
        y={p:int(q.encode("utf-8") in b) for p,b in contents.items()}
        observed=summarize(r_id,states)
        need(observed["pairs"]==oracle(ids,list(states.values())),"FIXTURE_ENUM_ORACLE")
        scope_pair=[sum(y.values()),len({r_id[p] for p,z in y.items() if z})]
        need(scope_pair in observed["pairs"] and
             all(s is None or s==y[p] for p,s in states.items()),"BYTE_ORACLE_COHERENCE")
        evidence[q]={**observed,"exactly_two_paths":decide(observed["pairs"],2,"PATH"),
                     "exactly_two_distinct_contents":decide(observed["pairs"],2,"DISTINCT_BYTES"),
                     "observations_are_not_new_queries":True}
        print("LITERAL",q,"PATH_BASELINE",",".join(map(str,observed["independent_path_bits"])),
              "COUPLED",can(observed["pairs"]).decode(),"ORACLE_WITHHELD",scope_pair)
    need(evidence["gamma"]["pairs"]==[[1,1],[3,2]] and
         evidence["gamma"]["exactly_two_paths"]=="REFUSED",
         "DISCRIMINATING_CANDIDATE")
    need(evidence["ABSENT_A"]["path_states"][PATHS[1]]=="DERIVED_ABSENT_SAME_BYTES"
        and evidence["ABSENT_A"]["path_states"][PATHS[2]]=="NOT_OBSERVED",
        "ABSENCE_ONLY_ON_SHARED_CONTENT")
    need(decide(evidence["alpha"]["pairs"],2,"INDEPENDENT_ORIGIN")=="UNKNOWN" and
         "profiled_fence_sha256" not in old_m06,"INDEPENDENCE_OR_OLD_REVIEW_NOT_PROVED")

    ok=bad=strict_gain=0
    for ss in product((None,0,1),repeat=3):
        expect=oracle(ids,ss)
        try:
            actual=summarize(r_id,dict(zip(PATHS,ss,strict=True)))
        except Refusal as r:
            need(not expect and str(r)=="CONFLICT_SAME_BYTES_LITERAL","UNEXPECTED_CONFLICT")
            bad+=1
        else:
            need(actual["pairs"]==expect,"EXACT_ASSIGNMENT_ORACLE")
            need({a for a,_ in expect}<=set(actual["independent_path_bits"]),"BASELINE_CONTAINS")
            strict_gain+=int({a for a,_ in expect}<set(actual["independent_path_bits"]))
            ok+=1
    need(ok==21 and bad==6 and strict_gain>0,"DETERMINISTIC_ENUMERATION_SCOPE")
    print("SYNTHETIC_TERNARY_ROSTERS",ok+bad,"COHERENT",ok,"REFUSED_CONFLICTS",bad,
          "TIGHTER_THAN_PATH_BITS",strict_gain)
    print("OUTPUT "+can(dict(profiled_fence_sha256=bound["profiled_fence_sha256"],
                             authorization="NONE",citation_adoption="NOT_ASSERTED",
                             new_document_queries=0,claim_truth="NOT_ASSESSED",
                             exact_literal_support=evidence)).decode("utf-8"))
    print("RESULT DEV_ONLY NO_MODEL_GAIN NO_ORIGIN_INDEPENDENCE NO_CLOSURE")

if __name__=="__main__":
    if sys.argv[1:]==["--stdin"]:
        data={n:v.encode() for n,v in strict(sys.stdin.read()).items()}
    elif len(sys.argv)==2:
        data={n:(Path(sys.argv[1])/n).read_bytes() for n in PINS}
    else:
        raise SystemExit("usage: r08_literal_support.py EVIDENCE_DIR")
    run(data)
