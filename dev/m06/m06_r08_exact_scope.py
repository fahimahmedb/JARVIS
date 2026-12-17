"""M06 independent scorer on the preregistered scope/time boundary, no telemetry."""
from pathlib import Path
import hashlib
import json

from dev.m04 import decision_read_scope as candidate
from jarvis.core import Refusal, canonical, digest

EXPECTED_INPUT="40f13bf3833c3fc6ba436347c1de9b26274a1844449c7fd2bee1b80ead250316"
PIN="d60356c3a9f8ddc2f3ef86c05a2bead8cf08fd62"


def need(ok):
    if not ok:
        raise AssertionError("independent case differs from preregistered result")


def material(case, request):
    rows={}
    offers=[]
    for r in case["rows"]:
        actual = r.copy()
        if case.get("fault")=="different_substantive_scope":
            actual["subject"]="livraison-distincte"
        body=canonical(actual).encode()
        rows[r["ref"]]=body
        offers.append({k:v for k,v in r.items() if k!="result"}|{"sha256":digest(body)})
    return canonical(request|{"offers":offers}).encode(),rows


def exercise(raw):
    need(hashlib.sha256(raw).hexdigest()==EXPECTED_INPUT)
    source=Path(candidate.__file__).read_bytes()
    need(hashlib.sha1(f"blob {len(source)}\0".encode()+source).hexdigest()==PIN)
    spec=json.loads(raw)
    need(spec["scope"]=="SYNTHETIC_QUALITY_ONLY" and spec["candidate_blob"]==PIN and spec["target"]["budget"]==1)
    results={}
    for case in spec["cases"]:
        request,rows=material(case,spec["target"])
        arms={}
        for mode in ("latest","scoped"):
            reads=[]
            guard=[case.get("fault")!="stopped_before"]
            def fetch(ref):
                reads.append(ref)
                if case.get("fault")=="stop_inside_load":
                    guard[0]=False
                return rows[ref]
            try:
                result=candidate.decide(request,digest(request),fetch,lambda: guard[0],mode=mode)
                need(result["permit_deploy"] is False and result["service_now"]=="NON_VERIFIE")
                if result["citation"] is not None:
                    need(result["citation"] in reads and result["citation"]==result["read_ref"])
                observed=dict(action=result["action"],reads=reads,citation=result["citation"],evidence=result["evidence_state"])
            except Refusal:
                observed={"refused":True,"reads":reads}
            need(len(reads)<=spec["target"]["budget"])
            need(observed==case["expected"][mode])
            arms[mode]=observed
        results[case["id"]]=arms
    modes=("latest","scoped")
    totals={mode:sum(len(v[mode]["reads"]) for v in results.values() if not v[mode].get("refused")) for mode in modes}
    qualified={mode:sum(v[mode].get("evidence") in ("PASS","FAIL") for v in results.values()) for mode in modes}
    refused=sum(arm.get("refused",False) for v in results.values() for arm in v.values())
    need(totals=={"latest":4,"scoped":3} and qualified=={"latest":1,"scoped":3} and refused==6)
    return dict(scope="INDEPENDENT_FROZEN_DEV_INPUT_NO_ASTRA_NO_RUNTIME",
        fixture_sha256=EXPECTED_INPUT,candidate_blob=PIN,budget_per_operation=1,arms=len(results)*len(modes),
        checked_refusals=refused,successful_mode_total_reads=totals,contextually_supported_findings=qualified,
        release_authority=False,actual_usage=False,case_results=results)


if __name__=="__main__":
    path=Path("dev/m06/holdout/r08-read-boundary.synthetic.json")
    print(json.dumps(exercise(path.read_bytes()),sort_keys=True))
