"""Prospective synthetic factorial design comparison; no model, no effect."""
from pathlib import Path
from hashlib import sha1,sha256
from itertools import product
from collections import Counter
from fractions import Fraction
from datetime import datetime,timezone
import json,sys,platform

def blob(data):
    return sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()

def load_source():
    data=Path(__file__).with_name("source.pyfrag").read_bytes()
    if len(sys.argv)!=2 or blob(data)!=sys.argv[1]:
        raise SystemExit("source pin mismatch")
    ns={}
    exec(compile(data,"source.pyfrag","exec"),ns)
    return ns["design"],blob(data)

def prospective(cases,factors,seed,*,new_plan,observations_exist,objective,design):
    """Reuse the original randomization, change only future within-case order."""
    base=dict(execution_authorized=False,promotion=False)
    if new_plan is not True or observations_exist is not False or objective!="BALANCE_DISTINCT_PREDECESSORS":
        return dict(base,status="UNKNOWN")
    try:
        original=design(cases,factors,seed)
        n=2**len(original["factors"])
        pattern=tuple(0 if i==0 else (i+1)//2 if i%2 else n-i//2 for i in range(n))
        planned={k:(p,pin,cap,tuple(order[i] for i in pattern))
                 for k,(p,pin,cap,order) in original["planned"].items()}
        complete,residual=divmod(len(planned),n)
        return dict(base,status="DEV_PROSPECTIVE_PLAN",plan=dict(factors=original["factors"],planned=planned),
                    complete_blocks=complete,residual_cases=residual)
    except (ValueError,TypeError,KeyError,AttributeError,IndexError):
        return dict(base,status="UNKNOWN")

def positions(orders):
    return Counter((i,x) for order in orders for i,x in enumerate(order))

def pairs(orders):
    return Counter((a,b) for order in orders for a,b in zip(order,order[1:]))

def spread(orders,cells,predecessor):
    wins=Counter(b for order in orders for a,b in zip(order,order[1:]) if a==predecessor)
    means={c:Fraction(wins[c],len(orders)) for c in cells}
    return max(means.values())-min(means.values()),means

def main():
    design,source_blob=load_source()
    def run(cases,factors,seed,**kw):
        opts=dict(new_plan=True,observations_exist=False,objective="BALANCE_DISTINCT_PREDECESSORS")
        return prospective(cases,factors,seed,design=design,**(opts|kw))
    count=complete_count=residual_count=0
    for nf in (1,2,3):
        factors=tuple("ABC"[:nf])
        cells=tuple(product((0,1),repeat=nf))
        n=len(cells)
        expected_pos=Counter({(i,c):1 for i in range(n) for c in cells})
        expected_pairs=Counter({(a,b):1 for a in cells for b in cells if a!=b})
        for seed in range(16):
            for blocks in (1,2):
                for rem in range(n):
                    cases=tuple((f"c{i}",f"p{i//3}",f"pin{i}",(100,2,1000))
                                for i in range(blocks*n+rem))
                    raw=design(cases,factors,seed)
                    result=run(cases,factors,seed)
                    assert result["status"]=="DEV_PROSPECTIVE_PLAN"
                    assert result["execution_authorized"] is False and result["promotion"] is False
                    assert (result["complete_blocks"],result["residual_cases"])==(blocks,rem)
                    plan=result["plan"]
                    assert raw["factors"]==plan["factors"] and tuple(raw["planned"])==tuple(plan["planned"])
                    orig=[]; changed=[]
                    for k,v in raw["planned"].items():
                        w=plan["planned"][k]
                        assert v[:3]==w[:3] and set(w[3])==set(cells) and len(w[3])==n
                        orig.append(v[3]); changed.append(w[3])
                    if n==2: assert raw==plan
                    for j in range(blocks):
                        a=orig[j*n:(j+1)*n]; b=changed[j*n:(j+1)*n]
                        assert positions(a)==positions(b)==expected_pos
                        assert len(pairs(a))==n and set(pairs(a).values())=={n-1}
                        assert pairs(b)==expected_pairs
                        complete_count+=1
                    if rem:
                        b=changed[blocks*n:]
                        assert len(b)==rem and all(v==1 for v in positions(b).values())
                        assert all(v==1 for v in pairs(b).values())
                        residual_count+=1
                    count+=1
        if n>2:
            cases=tuple((f"c{i}",f"p{i}",f"pin{i}",(100,2,1000)) for i in range(n))
            raw=design(cases,factors,0)
            proposed=run(cases,factors,0)["plan"]
            a=[v[3] for v in raw["planned"].values()]
            b=[v[3] for v in proposed["planned"].values()]
            for predecessor in cells:
                r,_=spread(a,cells,predecessor)
                q,m=spread(b,cells,predecessor)
                assert r==Fraction(n-1,n) and q==Fraction(1,n)
                assert m[predecessor]==0 and all(m[c]==Fraction(1,n) for c in cells if c!=predecessor)
            print(f"n={n}: adjacency {n}->{n*(n-1)}, pure carryover spread {Fraction(n-1,n)}->{Fraction(1,n)} (not zero)",flush=True)
    assert (count,complete_count,residual_count)==(448,672,352)
    cases=(("c","p","pin",(100,2,1000)),)
    for result in (run(cases,("A",),0,new_plan=False),run(cases,("A",),0,observations_exist=True),
                   run(cases,("A",),0,objective="OTHER"),run((),("A",),0)):
        assert result==dict(execution_authorized=False,promotion=False,status="UNKNOWN")
    print(f"plans={count} complete_blocks={complete_count} residual_blocks={residual_count} guards=4 PASS",flush=True)
    data=Path(__file__).read_bytes()
    print(json.dumps(dict(source_blob=source_blob,runner_blob=blob(data),runner_sha256=sha256(data).hexdigest(),
                          python=platform.python_version(),producer_utc=datetime.now(timezone.utc).isoformat(),
                          plans=count,complete_blocks=complete_count,residual_blocks=residual_count,
                          guards=4,status="PASS_SCOPE_DEV"),sort_keys=True),flush=True)

if __name__=="__main__":
    main()
