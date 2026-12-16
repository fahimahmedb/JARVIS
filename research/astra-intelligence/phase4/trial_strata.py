"""A02/H/I. Integer allocation, exact finite-population cross-checks, real DEV route."""
from dataclasses import replace
from fractions import Fraction as F
from itertools import combinations, combinations_with_replacement, product
from math import comb
from pathlib import Path
from random import Random
from time import perf_counter_ns
import json
import sys
import gc
import resource

sys.path.insert(0,str(Path(__file__).resolve().parent))
import lab
from astra2 import reasoning
from astra3.allocation import ZERO, spend
from astra4.strata import Group, allocate, binary_variance, draw, report, variance

SOURCE = "0a66a9fcadc7667b0247fc864e7015ee79bfa37b"
REFERENCE = "9bf305e54ccd05f0f34fd534cce2d9c380aa24c2"
REPORT = "b460aae2753fe9048c62e3fa0c114a997ea900e9"


def contract():
    return lab.module("r08_inclusion",lab.source(REPORT,
        "evidence/r08/origin-inclusion-reporting-contract-20261216/witness.py",
        "3bf6babca10c1600a97ba26f624ef451495b985a")).summarize_stratified_binary_risk


def population(sizes,bad):
    return {k:Group(tuple(f"{k}{i:04d}" for i in range(N)),F(N,sum(sizes.values())),
                    min(2,N),N,None if bad is None else binary_variance(N,bad[k]))
            for k,N in sizes.items()}


def cfg(n):
    return dict(envelope=(n,)*5,reserve=ZERO,unit=(1,)*5,current=True,frozen=True,running=True)


def timed(fn):
    gc.collect()
    start=perf_counter_ns()
    result=fn()
    return result,perf_counter_ns()-start


def same_report(groups, config, ranks, observed, sample, full, generic):
    def reference():
        rows=[]
        for k,ids in sample["chosen"]:
            for u in ids:
                rows.append((u,k,observed[u],F(len(ids),len(groups[k].roster))))
        joints={}
        for (u,k,_,p),(v,j,_,q) in combinations_with_replacement(rows,2):
            size=len(groups[k].roster)
            n=dict(sample["design"].counts)[k]
            joints[u,v]=p if u==v else p*q if k!=j else F(n*(n-1),size*(size-1))
        return generic({k:v.weight for k,v in groups.items()},
                       {k:len(v.roster) for k,v in groups.items()},rows,joints)
    def candidate():
        return report(groups,ranks,observed,expected_draw=sample["draw_pin"],**config)
    if full:
        got, t = timed(candidate)
        expected, t2 = timed(reference)
    else:
        got, expected = candidate(),reference()
        t=t2=None
    assert got["weighted"]==expected["weighted_estimate"]
    assert got["estimated_variance"]==expected["pairwise_formula_value"]
    assert got["raw"]==expected["raw"]["pooled_rate"]
    assert got["probability_source_attested"] is expected["inclusion"]["probability_source_attested"] is False
    return got,dict(specialized_ns=t, generic_ns=t2)


def exhaustive():
    groups=population({"A":5,"B":4},{"A":2,"B":1})
    config=cfg(6)
    plan=allocate(groups,**config)["design"]
    config.update(expected=plan.pin)
    counts=dict(plan.counts)
    target=F(3,9)
    generic=contract()
    all_ids = {k:set(combinations(g.roster,counts[k])) for k,g in groups.items()}
    keys=list(groups)
    seen=set()
    estimates=[]
    variances=[]
    for ranks in product(*(range(len(all_ids[k])) for k in keys)):
        d=dict(zip(keys,ranks))
        sample=draw(groups,d,**config)
        take=sample["chosen"]
        assert take not in seen and all(ids in all_ids[k] for k,ids in take)
        seen.add(take)
        values={u:int(u in ("A0000","A0001","B0000")) for _,ids in take for u in ids}
        out,_=same_report(groups,config,d,values,sample,False,generic)
        estimates.append(out["weighted"])
        variances.append(out["estimated_variance"])
    assert sum(estimates)/len(seen)==target
    assert sum((e-target)**2 for e in estimates)/len(seen)==sum(variances)/len(seen)==plan.variance
    return dict(draws=len(seen),mean=str(target),variance=str(plan.variance))


def oracle():
    rng=Random(161202)
    ties=0
    for _ in range(500):
        sizes={k:rng.randint(2,7) for k in "ABCD"[:rng.randint(2,4)]}
        errors={k:rng.randint(0,N) for k,N in sizes.items()}
        groups=population(sizes,errors)
        slots=rng.randint(2*len(sizes),sum(sizes.values()))
        plan=allocate(groups,**cfg(slots))["design"]
        total=sum(sizes.values())
        def score(nums):
            return sum(F(N*errors[k]*(N-errors[k])*(N-n),total**2*n*N*(N-1))
                       for (k,N),n in zip(sizes.items(),nums))
        all_choices=[(score(nums),nums) for nums in product(*(range(2,N+1) for N in sizes.values()))
                     if sum(nums)==slots]
        optimum=min(all_choices)[0]
        winners=[x for v,x in all_choices if v==optimum]
        assert plan.variance==optimum and tuple(dict(plan.counts).values()) in winners
        assert plan.cutoff_tie==(len(winners)>1), (sizes,errors,slots,plan.counts,plan.cutoff_tie,winners[:4])
        ties+=len(winners)>1
    return dict(panels=500,ties=ties,errors=0)


def r08():
    spec=json.loads(lab.source(SOURCE,
        "evidence/r08/origin-budget-oversubscription-20261216/PRE_REGISTERED.json",
        "4376b24adbe1137a62bdc3562bfd81dc037b60a9"))
    lab.verify(Path(reasoning.__file__).read_bytes(),spec["source_blobs"]["reasoning.py"])
    ref=json.loads(lab.source(REFERENCE,
        "evidence/r08/origin-stratified-estimand-sampling-design-20261216/RESULTS.json",
        "ee2ef87267ee6e29adc2586a601fc749929f0d7c"))["srs_stratified"]
    route=spec["route"]
    fixture=spec["fixture"]
    sizes=fixture["candidate_counts"]
    outcomes={k:N-fixture["success_counts"][k] for k,N in sizes.items()}
    original=population(sizes,outcomes)
    shifted=population(sizes,{"A":270,"B":0})
    conservative=population(sizes,None)
    config=dict(envelope=tuple(route["budget"])+(0,0),reserve=tuple(route["reserve"])+(0,0),
                unit=tuple(route["costs"]["EXPLORE"])+(0,0),current=True,frozen=True,running=True)
    stats={}
    rng=Random(161202)
    for label,groups in (("worst",conservative),("retrospective",original)):
        plan,planning_ns=timed(lambda:allocate(groups,**config)["design"])
        counts=dict(plan.counts)
        ranks={k:rng.randrange(comb(sizes[k],n)) for k,n in counts.items()}
        design=dict(config,expected=plan.pin)
        sample=draw(groups,ranks,**design)
        remaining=config["envelope"]
        observed={}
        for k,ids in sample["chosen"]:
            for u in ids:
                status=reasoning.route(route["stage"],{"EXPLORE":config["unit"][:3]},
                    remaining[:3],config["reserve"][:3],running=True,current=True,seen=(),
                    signature=u,benefit_floor=route["benefit_floor"],cost_ceiling=route["cost_ceiling"])
                assert status==route["decrement_only_on"]
                remaining=spend(remaining,config["unit"])
                observed[u]=int(int(u[1:])%10==9 if k=="A" else int(u[1:])%2==1)
        assert remaining==ZERO and len(observed)==500
        got,time=same_report(groups,design,ranks,observed,sample,True,contract())
        stats[label]=dict(counts=counts,variance=str(variance(original,counts)),
                          shift_variance=str(variance(shifted,counts)),observed=str(got["weighted"]),
                          pooled=str(got["raw"]),estimated_variance=str(got["estimated_variance"]),
                          conditional=True,route_calls=len(observed),remaining=remaining,
                          draw=sample["draw_pin"],planning_ns=planning_ns,**time)
    assert variance(original,ref["n"])==F(*ref["variance_exact"])
    return dict(comparisons=stats,reference=ref["n"],real_effect="UNKNOWN")


if __name__=="__main__":
    print(json.dumps(dict(synthetic=True,oracle=oracle(),exhaustive=exhaustive(),r08=r08(),
                          process_peak_kib_linux=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss),
                     indent=2))
