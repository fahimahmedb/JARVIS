"""DEV composition: one frozen transfer policy, same parents, net-value advice only."""
from hashlib import sha256
from json import dumps
from astra2.strategy import label, require
from lineage import validate_lineage
from effort_stability import stability, plan_digest


def policy_pin(locked, lineage_pin, cohorts, membership, cost_contract, effort):
    # The controller must attest the actual measurement and frozen contract.
    # Remaining budget is current, not a feature of the historical policy.
    fields = ('target','signature','minimum_net','alpha','reserve','cap')
    return sha256(dumps([locked['pin'], lineage_pin, plan_digest(cohorts,membership),
                         cost_contract, [(k,effort[k]) for k in fields]],
                         separators=(',',':'),ensure_ascii=True,allow_nan=False).encode()).hexdigest()


def compare_policy(train, locked, holdout, observations, *, lineage, cohorts, membership,
                   cost_contract, expected_policy_pin, observations_attested, effort, running):
    """Observations: (parent, material_roots, applied, baseline_ok, policy_ok,
    total_incremental_normalized_cost, critical). Paired bool outcomes are
    stipulated/verified by the caller; exactness and net advice stay separate.
    No result authorizes applying the learned rule, even if both diagnostics pass.
    """
    base = dict(execution_authorized=False,promotion=False)
    def end(status, **extra): return dict(base,status=status,**extra)
    if running is False: return end('STOP')
    if running is not True: return end('UNKNOWN')
    try:
        require(type(lineage) is dict and type(effort) is dict and label(cost_contract)
                and type(observations) is tuple and len(observations)==len(holdout)
                and observations_attested is True and effort.get('independent') is True
                and effort.get('frozen') is True
                and policy_pin(locked,lineage['pin'],cohorts,membership,cost_contract,effort)==expected_policy_pin)
        transfer = validate_lineage(train,locked,holdout,**lineage)
        if transfer['status']=='UNKNOWN': return end('UNKNOWN',transfer=transfer)
        # Never let unknown cost or a favorable average compensate a valid veto.
        if transfer['status']=='VETO': return end('VETO',transfer=transfer,net_status='UNKNOWN')
        parents={e.origin:e for e in holdout}
        roots={p:tuple(sorted(r)) for split,p,_,r in lineage['expected'] if split=='holdout'}
        groups={p:(o,t) for p,o,t in membership}
        require(len(groups)==len(membership) and groups.keys()==roots.keys()==parents.keys())
        rows=[]; seen=set()
        for p,r,applied,b,x,cost,critical in observations:
            require(p in parents and p not in seen and type(r) is tuple
                    and tuple(sorted(r))==roots[p]
                    and all(type(v) is bool for v in (applied,b,x,critical))
                    and type(cost) in (int,float) and 0<=cost<=1)
            seen.add(p); e=parents[p]
            match=e.features.issuperset(locked['when'])
            require(applied is match and b is e.baseline and x is (e.method if match else e.baseline)
                    and critical is e.critical)
            o,t=groups[p]
            rows.append((p,o,t,effort['signature'],int(b),int(x),cost,critical))
        require(seen==parents.keys())
        net=stability(tuple(rows),cohorts=cohorts,membership=membership,
                      expected_digest=plan_digest(cohorts,membership),**effort)
        status=net['status'] if net['status'] in ('UNKNOWN','BLOCK','VETO') else 'DEV_COMPARISON_ONLY'
        return end(status,transfer=transfer,net_status=net['status'],net=net)
    except (ValueError,TypeError,KeyError,AttributeError,IndexError,OverflowError):
        return end('UNKNOWN')
