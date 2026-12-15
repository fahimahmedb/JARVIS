"""DEV projection only. Observed paired outcomes, never a counterfactual imputation.
The external evaluator freezes the plan and normalization contract before data,
attests session independence and joins complete per-arm utility/cost to Trial.
No inference, action selection, promotion or native admission.
"""
from hashlib import sha256
from json import dumps
from math import fsum
from paired import Trial, summarize, valid


def plan_pin(plan, treatment, contract):
    return sha256(dumps([plan, treatment, contract], ensure_ascii=True,
                        separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def project(rows, *, plan, treatment, contract, expected_pin, frozen,
            independent_sessions, observed_join_attested, running):
    """Plan: (case, parent, B position, invariant, cap, origin) per replicate.
    Rows: (immutable observed Trial, utility, total normalized cost) each arm.
    Costs include selection, rework and failures; an external fixed contract
    supplies common [0,1] utilities and costs. Parent weights are equal; all
    assigned repetitions inside a parent have equal weight. No CI is returned.
    """
    base = dict(execution_authorized=False, promotion=False)
    def end(status, **extra): return dict(base, status=status, **extra)
    def unit(v): return type(v) in (float, int) and 0 <= v <= 1
    if running is False: return end('STOP')
    try:
        if (running is not True or frozen is not True or independent_sessions is not True
                or observed_join_attested is not True or treatment not in ('E','F29')
                or type(contract) is not str or not contract.strip() or len(contract)>256
                or type(plan) is not tuple or not 1<=len(plan)<=2000
                or type(rows) is not tuple or len(rows)!=2*len(plan)
                or type(expected_pin) is not str or plan_pin(plan,treatment,contract)!=expected_pin):
            return end('UNKNOWN')
        expected = {}
        for item in plan:
            if type(item) is not tuple or len(item)!=6: return end('UNKNOWN')
            case, parent, pos, invariant, cap, origin = item
            if (case in expected or type(pos) is not int or pos not in (1,2)
                    or type(cap) is not tuple): return end('UNKNOWN')
            expected[case] = parent,pos,invariant,cap,origin
        joined = {}
        for item in rows:
            if type(item) is not tuple or len(item)!=3: return end('UNKNOWN')
            r,u,c = item
            if not valid(r) or not unit(u) or not unit(c) or r.arm not in ('B',treatment):
                return end('UNKNOWN')
            parent,pos,inv,cap,origin = expected[r.case]
            if (r.cluster,r.position,r.invariant,r.cap,r.origin)!=(parent,pos if r.arm=='B' else 3-pos,inv,cap,origin):
                return end('UNKNOWN')
            key = r.case,r.arm
            if key in joined: return end('UNKNOWN')
            joined[key] = r,u,c
        # Reuse canonical pairing and diagnostics, never the one-draw CI/p-value.
        checked = summarize(tuple(r for r,_,_ in joined.values()),treatment,
                            expected=tuple(expected),draws=1)
        issues = tuple(checked['violations'])
        if issues:
            kinds = {v[2] for v in issues}
            status = 'VETO' if 'critical' in kinds else 'BLOCK' if 'cap' in kinds else 'UNKNOWN'
            return end(status, violations=issues)
        groups = {}
        for case,(parent,*_) in expected.items():
            _,bu,bc = joined[case,'B']
            _,xu,xc = joined[case,treatment]
            groups.setdefault(parent,[]).append((case,bu,bc,xu,xc))
        parents = []
        for parent, observations in groups.items():
            n = len(observations)
            means = tuple(fsum(r[i] for r in observations)/n for i in range(1,5))
            bu,bc,xu,xc = means
            parents.append(dict(parent=parent, cases=tuple(r[0] for r in observations),
                                B_utility=bu, B_cost=bc, X_utility=xu, X_cost=xc,
                                net_delta=fsum((xu,-xc,-bu,bc))))
        return end('DEV_PROJECTION_ONLY', parent_n=len(parents), pair_n=len(expected),
                   parent_net=fsum(r['net_delta'] for r in parents)/len(parents),
                   parents=tuple(parents), contract=contract, plan_pin=expected_pin)
    except (ValueError,TypeError,KeyError,AttributeError,IndexError,OverflowError,ZeroDivisionError):
        return end('UNKNOWN')
