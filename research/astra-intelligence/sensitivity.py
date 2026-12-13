"""Exploratory follow-up fixed after observing two free-signal examples.
Run per seed and budget. Never pool scenarios as independent trials."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import json
from tests.information_oracle import generated,all_policies
from prototypes.information import advise,screen
from tests.test_dev import OK

def measure(seed,n,mode):
    first=extra=miss=units=skipped=0
    witnesses=[]
    for i,(v,g,b,r) in enumerate(generated(seed,n)):
        if mode!='original':
            g=tuple((s,max(1,c)) for s,c in g)
        if mode=='floor1_plus2':
            b+=2
        args=(v,g,b,r)
        limits=[advise(*args,**OK,depth=d)['guarantee'] for d in (0,1,2)]
        filtered=screen(*args,**OK)
        if limits[2]!=all_policies(*args,2) or filtered['guarantee']!=limits[2]:
            raise RuntimeError((seed,mode,i))
        a,c,d=limits
        skipped+=int(filtered['depth_evaluated']==1)
        first+=int(c>a)
        extra+=int(d>c)
        miss+=int(d>c==a)
        units+=d-c
        if d>c:
            witnesses.append({'index':i,'input':args,'guarantees':limits})
    return dict(seed=seed,n=n,mode=mode,one_over_zero=first,two_over_one=extra,
                lost_if_stop_on_zero_gain=miss,incremental_units=units,
                skips=skipped,oracle_mismatch=0,all_increments=witnesses)

if __name__=='__main__':
    print(json.dumps([measure(seed,n,mode) for seed,n in ((271828,240),(8128,1000))
                      for mode in ('original','floor1','floor1_plus2')],indent=2))
