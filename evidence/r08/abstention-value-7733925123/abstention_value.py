"""DEV only: compare frozen deterministic threshold policies, not model runs."""
from json import dumps
from astra2.strategy import require,label
from astra2.evaluation import calibration
from family_effort import compare_family


def policies_for(thresholds):
    require(type(thresholds) is tuple and 2 <= len(thresholds) <= 16)
    out=[]
    for key,t,cap in thresholds:
        require(label(key) and type(t) in (float,int) and 0<=t<=1)
        out.append((key,'threshold-v1:'+dumps(t,allow_nan=False),cap))
    require(len({x[0] for x in out})==len(out) and len({t for _,t,_ in thresholds})==len(out))
    return tuple(out)


def compare_thresholds(rows,*,thresholds,deterministic_attested,score_frozen,**kwargs):
    """Rows: parent, score, correct, answerable, answer utility, abstain utility,
    answer critical, abstain critical, {threshold_id: incremental total cost}.
    Score and outcomes are offline externally attested; baseline always answers.
    Both utility values are contractual, not inferred from correctness. Costs
    must include score/selection/reply overhead even on abstention. Never infer
    saved generation from a score observed after generation. Not valid for
    independent stochastic baseline and treatment runs.
    """
    base=dict(execution_authorized=False,promotion=False)
    def end(status,**extra):return dict(base,status=status,**extra)
    def unit(v):return type(v) in (int,float) and 0<=v<=1
    if kwargs.get('running') is False:return end('STOP')
    if (kwargs.get('running') is not True or deterministic_attested is not True
            or score_frozen is not True):return end('UNKNOWN')
    try:
        policies=policies_for(thresholds);ids={p[0] for p in policies}
        require(kwargs.get('reference')=='always-answer' and type(rows) is tuple
                and 1<=len(rows)<=50000)
        observed=[];projected=[];baseline_critical=0
        for parent,p,correct,answerable,answer,abstain,ac,rc,costs in rows:
            require(label(parent) and all(map(unit,(p,answer,abstain)))
                    and all(type(v) is bool for v in (correct,answerable,ac,rc))
                    and (answerable or not correct) and type(costs) is dict
                    and costs.keys()==ids and all(map(unit,costs.values())))
            observed.append((p,correct,answerable));baseline_critical+=ac
            projected.append((parent,answer,{key:(answer if p>=t else abstain,
                costs[key],ac if p>=t else rc) for key,t,_ in thresholds}))
        net=compare_family(tuple(projected),policies=policies,**kwargs)
        if net['status'] in ('UNKNOWN','STOP'):return end(net['status'])
        descriptive=calibration(tuple(observed),tuple(t for _,t,_ in thresholds))
        return end(net['status'],net=net,calibration=descriptive,baseline_critical=baseline_critical)
    except (ValueError,TypeError,KeyError,AttributeError,IndexError,OverflowError):
        return end('UNKNOWN')
