"""DEV candidate. Bind an externally supplied reference to the full instance.
Do not expose a digest, optimum or gold plan to the model. This hash is not
authentication. The trusted evaluator must supply both snapshot and receipt.
Fact schema is the M02 DEV portfolio (serial, additive, DAG, no effects)."""
from hashlib import sha256
import json
import re

def seal(rows,budget,objective_version):
    if (type(rows) is not dict or not 1<=len(rows)<=64 or type(budget) is not int
            or not 0<=budget<=10**9 or type(objective_version) is not str
            or not 1<=len(objective_version)<=120):
        raise ValueError('scope')
    edges={}
    for name,row in rows.items():
        if (type(name) is not str or not re.fullmatch('[A-Z][A-Z0-9_]{0,15}',name)
                or type(row) is not tuple or len(row)!=6):
            raise ValueError('row')
        duration,value,deps,*flags=row
        if (type(duration) is not int or not 1<=duration<=10**9 or
                type(value) is not int or abs(value)>10**9 or
                type(deps) is not tuple or len(deps)>len(rows) or
                any(type(x) is not str or x not in rows for x in deps) or
                len(set(deps))!=len(deps) or any(type(v) is not bool for v in flags)):
            raise ValueError('fields')
        edges[name]=set(deps)
    while edges:
        ready={x for x in edges if not edges[x]}
        if not ready:
            raise ValueError('cycle')
        edges={x:d-ready for x,d in edges.items() if x not in ready}
    obj=['M02-serial-additive-v1',objective_version,budget,rows]
    return sha256(json.dumps(obj,sort_keys=True,ensure_ascii=True,
                             separators=(',',':'),allow_nan=False).encode()).hexdigest()

def assess(feedback, rows, budget, version, ref, proposal):
    """ref=(trusted digest of complete instance, external optimum).
    Call inside evaluator on immutable, previously admitted DEV inputs."""
    unknown=dict(status='UNKNOWN',codes=['UNBOUND_REFERENCE'])
    try:
        # The controller owns this copy. No model-supplied facts or verifier.
        if type(rows) is not dict or len(rows)>64:
            return unknown
        snapshot=rows.copy()
        identity=seal(snapshot,budget,version)
        if (type(ref) is not tuple or len(ref)!=2 or type(ref[0]) is not str or
            ref[0]!=identity or type(ref[1]) is not int or not 0<=ref[1]<=64*10**9):
            return unknown
    except (TypeError,ValueError):
        return unknown
    if type(proposal) is list and (len(proposal)>64 or
            any(type(x) is not str or len(x)>16 for x in proposal)):
        return dict(status='REVISE',codes=['SHAPE'])
    return feedback(snapshot,budget,ref[1],proposal)
