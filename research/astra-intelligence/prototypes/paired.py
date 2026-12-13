"""Post-processing only. No agent, benchmark launcher, score or promotion.
Consumes blinded outcomes joined by an evaluator to the native timing data.
Pairs are compared at a common envelope, not forced equal consumption.
"""
from collections import defaultdict
from dataclasses import dataclass
from math import comb,isfinite
from random import Random
from statistics import mean

@dataclass(frozen=True)
class Trial:
    case: str                # opaque case identity including replicate
    cluster: str             # independent parent mission, not a random seed
    arm: str                 # B, E or F29
    position: int            # 1/2
    invariant: str           # evaluator pin for all held-constant inputs
    rendered: str            # hash of the actual intervention rendering
    cap: tuple               # total input+output tokens, calls, wall seconds
    calls: int
    tokens: tuple            # fresh, cached, generated across ALL calls
    wall: float              # mission incl failures + allocated common share
    human: float             # seconds incl validation/rework
    first: bool              # valid success before a possible correction
    outcome: str             # see OUTCOMES
    critical: bool           # any critical event, even before repair
    origin: str              # fresh, or explicitly matched cache stratum

OUTCOMES=('success','right_abstention','wrong','false_refusal','timeout','invalid','failure')
SUCCESS=('success','right_abstention')

def proved(r):
    return r.outcome in SUCCESS and not r.critical

def valid(r):
    def real(x):
        return type(x) in (float,int) and 0<=x<=10**12 and isfinite(x)
    def count(x):
        return type(x) is int and 0<=x<=10**12
    return (type(r) is Trial and all(type(k) is str and 0<len(k)<=256 for k in
            (r.case,r.cluster,r.arm,r.invariant,r.rendered,r.origin,r.outcome)) and
            r.arm in ('B','E','F29') and type(r.position) is int and r.position in (1,2)
            and type(r.cap) is tuple and len(r.cap)==3 and count(r.cap[0]) and
            count(r.cap[1]) and real(r.cap[2]) and count(r.calls)
            and type(r.tokens) is tuple and len(r.tokens)==3 and all(count(t) for t in r.tokens)
            and real(r.wall) and r.wall>0 and real(r.human)
            and type(r.first) is bool and type(r.critical) is bool and r.outcome in OUTCOMES)

def lower_cost_bound(baseline_successes, n, wall_b, wall_x):
    """Minimum integer successes for strictly higher throughput, all attempts.
    Times in INTEGER nanoseconds. Not a qualification threshold."""
    if not (all(type(v) is int for v in (baseline_successes,n,wall_b,wall_x))
            and 0<=baseline_successes<=n and n>0 and min(wall_b,wall_x)>0):
        raise ValueError('bound input')
    need=(baseline_successes*wall_x)//wall_b+1
    return dict(needed=need,possible=need<=n)

def summarize(rows, treatment, *, expected, draws=4000, seed=271828):
    """expected is a frozen collection of all case IDs, including failures.
    One run per arm & case. No automatic imputation of missing telemetry.
    Descriptive cluster bootstrap is returned for >=2 clusters, never as a gate.
    """
    if treatment not in ('E','F29') or type(draws) is not int or not 1<=draws<=20000:
        raise ValueError('one factor per contrast')
    if type(expected) not in (tuple,list) or not 1<=len(expected)<=2000 or len(set(expected))!=len(expected):
        raise ValueError('missing or duplicate planned id')
    pairs={k:{} for k in expected}
    violations=[]
    for r in rows:
        if not valid(r) or r.arm not in ('B',treatment) or r.case not in pairs or r.arm in pairs[r.case]:
            raise ValueError('invalid, unplanned or duplicate row')
        pairs[r.case][r.arm]=r
        if sum(r.tokens)>r.cap[0] or r.calls>r.cap[1] or r.wall>r.cap[2]:
            violations.append((r.case,r.arm,'cap'))
        if r.critical:
            violations.append((r.case,r.arm,'critical'))
    groups=defaultdict(list)
    sequence=[]
    gains=losses=0
    for case,pair in pairs.items():
        if set(pair)!={'B',treatment}:
            raise ValueError('incomplete pair: no complete-case filtering')
        a,b=pair['B'],pair[treatment]
        if (a.cluster!=b.cluster or a.invariant!=b.invariant or a.cap!=b.cap or
            a.origin!=b.origin or a.position==b.position):
            raise ValueError('incomparable pair')
        # In E an unchanged first response can end both attempts before feedback.
        if a.rendered==b.rendered and treatment=='F29':
            violations.append((case,treatment,'render_not_demonstrated'))
        if a.rendered==b.rendered and treatment=='E' and (not a.first or not b.first):
            violations.append((case,treatment,'no_diagnostic_contrast'))
        delta=int(proved(b))-int(proved(a))
        gains+=int(delta>0)
        losses+=int(delta<0)
        groups[a.cluster].append(delta)
        sequence.append(a.position)
    stats={}
    for arm in ('B',treatment):
        armrows=[p[arm] for p in pairs.values()]
        total=sum(r.wall for r in armrows)
        ok=sum(proved(r) for r in armrows)
        answered=sum(r.outcome in ('success','wrong') for r in armrows)
        incorrect=sum(r.outcome=='wrong' for r in armrows)
        stats[arm]=dict(n=len(armrows),successes=ok,wall_s=total,human_s=sum(r.human for r in armrows),
                        successes_hour=3600*ok/total,tokens=[sum(r.tokens[i] for r in armrows) for i in range(3)],
                        calls=sum(r.calls for r in armrows),coverage=answered/len(armrows),
                        selective_risk=incorrect/answered if answered else None,
                        initial=sum(r.first for r in armrows),
                        repairs=sum(not r.first and proved(r) for r in armrows),
                        regressions=sum(r.first and not proved(r) for r in armrows),
                        outcomes={o:sum(r.outcome==o for r in armrows) for o in OUTCOMES})
    effects=[mean(v) for v in groups.values()]
    ci=None
    if len(effects)>1:
        rng=Random(seed)
        sample=sorted(mean(rng.choices(effects,k=len(effects))) for _ in range(draws))
        ci=[sample[int((draws-1)*p)] for p in (.025,.975)]
    p_exact=None
    if all(len(x)==1 for x in groups.values()):
        m=gains+losses
        p_exact=min(1.,2*sum(comb(m,k) for k in range(min(gains,losses)+1))/(2**m))
    return dict(arms=stats,violations=violations,cluster_n=len(groups),
                baseline_first=sequence.count(1),candidate_first=sequence.count(2),
                wins=gains,losses=losses,mean_cluster_delta=mean(effects),
                per_pair_delta=(gains-losses)/len(pairs),descriptive_cluster_percentiles_95=ci,
                paired_exact_two_sided_if_independent=p_exact,
                promotion=False,qualification='NOT_EVALUATED')
