from pathlib import Path
from runpy import run_path
from itertools import product
from copy import deepcopy
from collections import Counter
import sys
root=Path(__file__).resolve().parent
recourse=run_path(str(root/'source.py'))['recourse']
info=run_path(str(root/'candidate.py'))['information_price']
flags=dict(confirmed=True,current=True,running=True)

def oracle(u,c,s,first):
    allowed=[k for k in u if c[first][k] is not None]
    return max(min(u[policy[y]][w]-c[first][policy[y]]
                   for w,possible in enumerate(s) for y in (0,1)
                   if possible in (y,'?')) for policy in product(allowed,repeat=2))

def expect(b,a,p):
    return dict(blind=b,informed=a,gross=a-b,net=a-b-p,
                advice={-1:'NEGATIVE',0:'TIE',1:'POSITIVE'}[(a-b>p)-(a-b<p)])

cases=0; differences=0; counts=Counter(); witness=None; invariants=0
for vals in product((-2,0,2),repeat=4):
    u={'A':vals[:2],'B':vals[2:]}
    for ab,ba in product((None,0,1,3),repeat=2):
        c={'A':{'A':0,'B':ab},'B':{'A':ba,'B':0}}
        for s in product((0,1,'?'),repeat=2):
            b={k:oracle(u,c,('?', '?'),k) for k in u}
            a={k:oracle(u,c,s,k) for k in u}
            original=deepcopy((u,c,s))
            for p in range(5):
                got=info(recourse,u,c,s,p,**flags)
                wanted={k:expect(b[k],a[k],p) for k in u}
                free=expect(max(b.values()),max(a.values()),p)
                assert got==dict(status='DEV_ADVICE',execution_authorized=False,by_commitment=wanted,free_choice=free)
                gains=[v['gross'] for v in wanted.values()]
                assert 0<=min(gains)<=free['gross']<=max(gains)
                assert (u,c,s)==original
                invariants+=1
                counts[free['advice']]+=1
                if any(v['advice']!=free['advice'] for v in wanted.values()):
                    differences+=1
                    if witness is None and p>0 and any(v['advice']=='POSITIVE' and free['advice']=='NEGATIVE' for v in wanted.values()):
                        witness=(deepcopy(u),deepcopy(c),s,p,wanted,free)
                cases+=1
assert cases==81*16*9*5 and differences>0 and witness is not None
u={'A':(0,0)}; c={'A':{'A':0}}; s=(0,1)
for flag in ('confirmed','current','running'):
    for v in (False,None):
        f=flags|{flag:v}; got=info(recourse,u,c,s,0,**f)
        assert got=={'status':'STOP' if flag=='running' and v is False else 'UNKNOWN','execution_authorized':False}
for p in (-1,True,0.5,10**9+1):
    assert info(recourse,u,c,s,p,**flags)=={'status':'UNKNOWN','execution_authorized':False}
print('Python',sys.version.split()[0]);print('oracle parity',cases,'/',cases,'invariants',invariants)
print('free choice counts',dict(counts),'differences',differences)
print('witness (utilities, costs, signal, price, fixed, free):',witness)
print('guards 10/10; PASS_SCOPE_R08_INFORMATION_PRICE_DEV')
