"""DEV only: simultaneous advice on a frozen family of optional policies."""
from hashlib import sha256
from json import dumps
from astra2.strategy import require, label
from effort_stability import stability, plan_digest


def family_pin(policies, cohorts, membership, *, reference, contract, target,
               signature, minimum_net, alpha, reserve):
    return sha256(dumps([policies, plan_digest(cohorts, membership), reference,
                         contract, target, signature, minimum_net, alpha, reserve],
                        ensure_ascii=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def compare_family(rows, *, policies, cohorts, membership, expected_pin, reference,
                   contract, target, signature, minimum_net, alpha, reserve, remaining,
                   independent, frozen, observations_attested, running):
    """One baseline per parent; outcomes={policy_id: (utility,cost,critical)}.
    policies=(id, method identity, prospective cap) tuples. Alpha is family-wide;
    each existing stability call further divides by cohort count. The pooled
    fields remain descriptive. The policies are alternatives, not a joint plan.
    The external evaluator must attest actual policies, costs, roots and freeze.
    """
    base = dict(execution_authorized=False, promotion=False)
    def end(status, **extra): return dict(base, status=status, **extra)
    def unit(v): return type(v) in (float, int) and 0 <= v <= 1
    if running is False: return end('STOP')
    if running is not True or independent is not True or frozen is not True or observations_attested is not True:
        return end('UNKNOWN')
    try:
        require(type(policies) is tuple and 2 <= len(policies) <= 16
                and all(type(p) is tuple and len(p)==3 and label(p[0]) and label(p[1]) for p in policies)
                and all(map(label,(reference,contract,target,signature)))
                and unit(alpha) and 0 < alpha < 1 and unit(minimum_net))
        ids = {p[0] for p in policies}
        require(len(ids)==len(policies) and reference not in ids
                and type(membership) is tuple and 1 <= len(membership) <= 50000
                and type(rows) is tuple and len(rows)==len(membership)
                and family_pin(policies,cohorts,membership,reference=reference,contract=contract,
                    target=target,signature=signature,minimum_net=minimum_net,alpha=alpha,reserve=reserve)==expected_pin)
        planned = {p:(o,t) for p,o,t in membership}
        require(len(planned)==len(membership))
        snapshot=[]; seen=set()
        for p,b,outcomes in rows:
            require(p in planned and p not in seen and unit(b)
                    and type(outcomes) is dict and outcomes.keys()==ids)
            seen.add(p); o,t=planned[p]
            values=tuple(outcomes[k] for k,_,_ in policies)
            for value in values:
                x,c,critical=value
                require(type(value) is tuple and unit(x) and unit(c) and type(critical) is bool)
            snapshot.append((p,o,t,b,values))
        require(seen==planned.keys())
        reports={k:stability(tuple((p,o,t,signature,b,*values[i]) for p,o,t,b,values in snapshot),
                    cohorts=cohorts,membership=membership,
                    expected_digest=plan_digest(cohorts,membership),target=target,signature=signature,
                    minimum_net=minimum_net,alpha=alpha/len(policies),independent=independent,
                    frozen=frozen,remaining=remaining,reserve=reserve,cap=cap)
                 for i,(k,_,cap) in enumerate(policies)}
        statuses={r['status'] for r in reports.values()}
        if 'UNKNOWN' in statuses: return end('UNKNOWN')
        return end('BLOCK' if statuses=={'BLOCK'} else 'DEV_FAMILY_ONLY',
                   reports=reports,alpha_per_cohort_policy=alpha/(len(policies)*len(cohorts)))
    except (ValueError,TypeError,KeyError,AttributeError,IndexError,OverflowError,ZeroDivisionError):
        return end('UNKNOWN')
