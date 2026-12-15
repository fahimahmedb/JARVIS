"""DEV only: bind team evidence to a frozen routing/comparator policy."""
from hashlib import sha256
from json import dumps
from astra2.strategy import label, require
from astra2.resources import Bid
from astra3.team import Evidence, choose


def _roots(rows):
    require(type(rows) is tuple and 1 <= len(rows) <= 50000)
    used, parents, out = set(), set(), []
    for p, roots in rows:
        require(label(p) and p not in parents and type(roots) is tuple and 1 <= len(roots) <= 32
                and all(type(r) is str and len(r)==64 and not set(r)-set('0123456789abcdef') for r in roots)
                and len(set(roots))==len(roots) and used.isdisjoint(roots))
        parents.add(p); used.update(roots); out.append((p,tuple(sorted(roots))))
    return tuple(sorted(out))


def signature(config, expected_team, solo_policy, context, parents, evidence):
    """The external frozen context identifies actual method/runtime and cost contract.
    Bid order is intentional: equal-score witnesses in assign use first occurrence.
    """
    fields={'work','bids','envelope','reserve','handoff','capacities','reviewer','lineage'}
    require(type(config) is dict and config.keys()==fields and all(map(label,(solo_policy,context)))
            and type(evidence) is Evidence and type(expected_team) is tuple
            and all(type(r) is tuple and len(r)==3 and all(map(label,r)) for r in expected_team)
            and len({r[0] for r in expected_team})==len(expected_team)
            and {r[0] for r in expected_team}==config['work'].keys()
            and type(config['bids']) is dict and type(config['lineage']) is dict
            and all(type(v) is tuple and all(type(b) is Bid for b in v) for v in config['bids'].values())
            and all(type(v) is frozenset and v and all(map(label,v)) for v in config['lineage'].values()))
    raw={**config,'bids':{k:[(b.producer,b.method,b.quality_floor,b.cost,b.qualified) for b in v]
                         for k,v in config['bids'].items()},
         'lineage':{k:sorted(v) for k,v in config['lineage'].items()}}
    return sha256(dumps([raw,expected_team,solo_policy,context,_roots(parents),
                         evidence.target,evidence.margin,evidence.alpha],sort_keys=True,
                         ensure_ascii=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def bound_choose(config, *, expected_team, solo_policy, context, expected_parents, observed_parents,
                 expected_signature, evidence, scope_attested, current, running):
    base=dict(execution_authorized=False,promotion=False)
    def end(status,**extra): return dict(base,status=status,**extra)
    if running is False: return end('STOP')
    if running is not True or current is not True or scope_attested is not True:
        return end('UNKNOWN')
    try:
        require(type(evidence) is Evidence and evidence.independent is True and evidence.frozen is True
                and signature(config,expected_team,solo_policy,context,expected_parents,evidence)==expected_signature
                and evidence.stratum==expected_signature
                and _roots(expected_parents)==_roots(observed_parents)
                and type(evidence.rows) is tuple and len(evidence.rows)==len(expected_parents))
        seen=set(); parents={p for p,_ in expected_parents}
        for p,s,b,x,c,critical in evidence.rows:
            require(p in parents and p not in seen and s==expected_signature and p!=evidence.target
                    and all(type(v) in (float,int) and 0<=v<=1 for v in (b,x,c)) and type(critical) is bool)
            seen.add(p)
        require(seen==parents)
        out=choose(**config,evidence=evidence,current=current,running=running)
        require(out['execution_authorized'] is False)
        if out['status']=='CONSIDER_TEAM': require(out['team']==expected_team)
        return dict(out,**base,policy_signature=expected_signature)
    except (ValueError,TypeError,KeyError,AttributeError,IndexError,OverflowError):
        return end('UNKNOWN')
