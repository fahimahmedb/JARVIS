"""DEV only: prespecified oriented net contrasts, no preference or selector."""
from hashlib import sha256
from json import dumps
from math import fsum,log,sqrt
from astra2.strategy import require,label
from family_effort import compare_family


def contrast_pin(family_pin,pairs,margin,alpha_total):
    return sha256(dumps([family_pin,pairs,margin,alpha_total],ensure_ascii=True,
                        separators=(',',':'),allow_nan=False).encode()).hexdigest()


def compare_direct(rows,*,pairs,margin,alpha_total,expected_contrast_pin,family_args):
    """For each oriented pair (A,B), estimate net_A minus net_B on all parents.
    Same frozen utility/cost contract and observed scope. Half the family error
    budget goes to baseline comparisons, half to prespecified contrasts. Pooled
    baseline metrics are descriptive. No independence across contrasts needed
    for the union bound; independent parents and all external attestations are
    still required. A and B are alternatives, not a simultaneous resource plan.
    """
    base=dict(execution_authorized=False,promotion=False)
    def end(status,**extra):return dict(base,status=status,**extra)
    try:
        require(type(family_args) is dict)
        if family_args.get('running') is False:return end('STOP')
        require(type(alpha_total) in (float,int) and 0<alpha_total<1
                and type(margin) in (float,int) and 0<=margin<=2
                and family_args.get('alpha')==alpha_total/2
                and type(pairs) is tuple and 1<=len(pairs)<=16
                and all(type(p) is tuple and len(p)==2 and all(map(label,p)) and p[0]!=p[1] for p in pairs)
                and len(set(pairs))==len(pairs)
                and contrast_pin(family_args['expected_pin'],pairs,margin,alpha_total)==expected_contrast_pin)
        ids={p[0] for p in family_args['policies']}
        require(all(a in ids and b in ids for a,b in pairs)
                and type(rows) is tuple and 1<=len(rows)<=50000)
        # Preserve the same observed snapshot for both evaluators.
        require(all(type(r) is tuple and len(r)==3 and type(r[2]) is dict for r in rows))
        snapshot=tuple((p,b,outcomes.copy()) for p,b,outcomes in rows)
        baseline=compare_family(snapshot,**family_args)
        if baseline['status'] in ('UNKNOWN','STOP'):return end(baseline['status'])
        cohorts=family_args['cohorts']; membership=family_args['membership']
        alpha_cell=alpha_total/(2*len(pairs)*len(cohorts))
        parent={p:(o,t) for p,o,t in membership}
        reports={}
        for a,b in pairs:
            states={baseline['reports'][k]['status'] for k in (a,b)}
            if 'BLOCK' in states:reports[a,b]=dict(status='BLOCK');continue
            if 'VETO' in states:reports[a,b]=dict(status='VETO');continue
            groups={c:[] for c in cohorts}
            for p,_,outcomes in snapshot:
                x,cx,_=outcomes[a];y,cy,_=outcomes[b]
                groups[parent[p]].append((x-cx)-(y-cy))
            cell={}
            for c,values in groups.items():
                n=len(values);net=fsum(values)/n
                lower=max(-2,net-4*sqrt(-log(alpha_cell)/(2*n)))
                cell[c]=dict(n=n,net=net,lower=lower)
            reports[a,b]=dict(status='SUPPORT_ORIENTED_CONTRAST' if all(r['lower']>margin for r in cell.values()) else 'NOT_ESTABLISHED',by_cohort=cell)
        return end('BLOCK' if baseline['status']=='BLOCK' else 'DEV_CONTRAST_ONLY',baseline=baseline,contrasts=reports,alpha_per_contrast_cohort=alpha_cell)
    except (ValueError,TypeError,KeyError,AttributeError,IndexError,OverflowError,ZeroDivisionError):
        return end('UNKNOWN')
