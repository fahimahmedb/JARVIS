"""DEV only: apply the existing signed contrast width to observed paired totals."""
from hashlib import sha256
from json import dumps
from math import fsum,log,sqrt
from observed_net import project,plan_pin
from astra2.strategy import label,require


def study_pin(projection_pin,cohorts,membership,margin,alpha):
    return sha256(dumps([projection_pin,cohorts,membership,margin,alpha],
                        ensure_ascii=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def signed_report(rows, *, plan,treatment,contract,expected_plan_pin,frozen,
                  independent_sessions,observed_join_attested,cohorts,membership,
                  expected_pin,independent_parents,margin,alpha,running):
    """One fixed contrast, all assigned parents, no prospective decision.
    Reuses the width-four Hoeffding bound of direct_contrast on per-parent
    observed net differences. Pooled is descriptive; cohort coverage and
    independent parent evidence must be verified by the external evaluator.
    """
    base=dict(execution_authorized=False,promotion=False)
    def end(status,**extra):return dict(base,status=status,**extra)
    def unit(v):return type(v) in (float,int) and 0<=v<=1
    if running is False:return end('STOP')
    if running is not True or independent_parents is not True or frozen is not True:
        return end('UNKNOWN')
    try:
        require(type(cohorts) is tuple and 2<=len(cohorts)<=16
                and all(type(c) is tuple and len(c)==2 and all(map(label,c)) for c in cohorts)
                and len(set(cohorts))==len(cohorts) and type(membership) is tuple
                and 1<=len(membership)<=2000 and type(margin) in (float,int) and 0<=margin<=2
                and unit(alpha) and 0<alpha<1
                and study_pin(expected_plan_pin,cohorts,membership,margin,alpha)==expected_pin)
        assigned={}; groups={c:[] for c in cohorts}
        for p,o,t in membership:
            require(label(p) and p not in assigned and (o,t) in groups)
            assigned[p]=(o,t)
        require(set(assigned.values())==set(cohorts)
                and type(plan) is tuple and 1<=len(plan)<=2000
                and all(type(r) is tuple and len(r)==6 for r in plan)
                and assigned.keys()=={r[1] for r in plan})
        projection=project(rows,plan=plan,treatment=treatment,contract=contract,
                           expected_pin=expected_plan_pin,frozen=frozen,
                           independent_sessions=independent_sessions,
                           observed_join_attested=observed_join_attested,running=running)
        if projection['status']!='DEV_PROJECTION_ONLY':
            return end(projection['status'],projection=projection)
        require(projection['parent_n']==len(assigned))
        seen=set()
        for r in projection['parents']:
            p=r['parent']; require(p in assigned and p not in seen)
            seen.add(p)
            bu,bc,xu,xc=(r[k] for k in ('B_utility','B_cost','X_utility','X_cost'))
            require(all(map(unit,(bu,bc,xu,xc))))
            net=fsum((xu,-xc,-bu,bc)); require(-2<=net<=2 and net==r['net_delta'])
            groups[assigned[p]].append(net)
        require(seen==assigned.keys() and all(groups.values()))
        alpha_cell=alpha/len(cohorts)
        reports={}
        for c,values in groups.items():
            n=len(values); net=fsum(values)/n
            lower=max(-2,net-4*sqrt(-log(alpha_cell)/(2*n)))
            reports[c]=dict(n=n,net=net,lower=lower)
        return end('DEV_SIGNED_BOUND_ONLY',projection=projection,by_cohort=reports,
                   bound_status=('SUPPORT_SIGNED_CONTRAST' if all(r['lower']>margin for r in reports.values())
                                 else 'NOT_ESTABLISHED'),alpha_per_cohort=alpha_cell)
    except (ValueError,TypeError,KeyError,AttributeError,IndexError,OverflowError,ZeroDivisionError):
        return end('UNKNOWN')
