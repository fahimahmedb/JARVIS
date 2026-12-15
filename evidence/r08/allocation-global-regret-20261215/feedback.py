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
