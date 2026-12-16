from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from itertools import product
from copy import deepcopy
from source import Read,Outcome,premortem
from guard import checked_delayed as old
from candidate import checked_delayed as new

FLAGS=dict(as_of=4,frozen=True,independent=True)
UNKNOWN=dict(status='UNKNOWN',execution_authorized=False,promotion=False)

def fixture(shared,now,due,rev,values,present):
    defs={k:(k,'shared' if shared else k,'consequence','mitigate',d,r)
          for k,d,r in zip(('A','B'),due,rev)}
    rows={}
    for (k,definition),v in zip(defs.items(),values):
        obs={} if v is None else {definition[1]:v}
        row=premortem({k:()},{k:definition},obs,now)[k]
        row.update(impact_status='SCOPED_GRAPH_ONLY',signal_observed=v)
        rows[k]=row
    report=dict(status='DEV_GRAPH_ONLY',execution_authorized=False,
                risk_status='DEV_RISK_ADVICE_ONLY',risk_by_id=rows)
    outcomes={k:Outcome(p,3 if p else None,4,False,False,0) for k,p in zip(defs,present)}
    return (Read(now,f'snapshot-{now}',report),),defs,outcomes

nominal=conflict=cases=0
for shared,now,due,rev,values,present in product((False,True),range(3),
        tuple(product(range(3),repeat=2)),tuple(product((False,True),repeat=2)),
        tuple(product((True,False,None),repeat=2)),tuple(product((False,True),repeat=2))):
    args=fixture(shared,now,due,rev,values,present)
    before=deepcopy(args)
    previous=old(*args,**FLAGS)
    assert previous['status']=='DESCRIPTIVE'
    got=new(*args,**FLAGS)
    if not shared or values[0] is values[1]:
        assert got==previous
        nominal+=1
    else:
        assert got==UNKNOWN
        conflict+=1
    assert args==before
    cases+=1
assert (cases,nominal,conflict)==(7776,5184,2592)

# Same observation, different risk status due to different reversibility.
args=fixture(True,1,(2,2),(True,False),(True,True),(True,True))
assert [r['status'] for r in args[0][0].report['risk_by_id'].values()]==['ALERT','REVIEW']
assert new(*args,**FLAGS)==old(*args,**FLAGS)
# Changing shared observation across different snapshots is legitimate.
first=fixture(True,0,(2,2),(True,True),(False,False),(True,True))
second=fixture(True,1,(2,2),(True,True),(True,True),(True,True))
args=(first[0]+second[0],first[1],first[2])
assert new(*args,**FLAGS)==old(*args,**FLAGS) and new(*args,**FLAGS)['status']=='DESCRIPTIVE'
# Censored outcome remains censored, not a second independently scored risk.
partial=(args[0],args[1],{'A':args[2]['A']})
assert new(*partial,**FLAGS)==old(*partial,**FLAGS) and new(*partial,**FLAGS)['status']=='CENSORED'
# Concrete impossible observation changes missed-risk count under prior guard.
bad=fixture(True,1,(2,2),(True,True),(True,False),(True,True))
good=fixture(True,1,(2,2),(True,True),(True,True),(True,True))
assert old(*bad,**FLAGS)['diagnostics']['counts']['missed_risk']==1
assert old(*good,**FLAGS)['diagnostics']['counts']['missed_risk']==0
assert new(*bad,**FLAGS)==UNKNOWN
# Preserve STOP after an otherwise individually valid inconsistent observation.
stop=(bad[0]+(Read(2,'stop',{'status':'STOP'}),),bad[1],bad[2])
assert new(*stop,**FLAGS)==old(*stop,**FLAGS) and new(*stop,**FLAGS)['status']=='STOP'
assert new(*good,**dict(FLAGS,frozen=False))==UNKNOWN
assert new(*good,**dict(FLAGS,independent=False))==UNKNOWN
print('Python',sys.version.split()[0]);print(f'grid={cases} nominal_parity={nominal} conflicts_rejected={conflict} prior_accepts={cases} input_invariants={cases}')
print('witness shared True/False, same time, both risks occur: previous missed_risk=1 vs consistent True/True=0; candidate UNKNOWN')
print('targeted groups=7/7 PASS (different status, changing snapshots, censoring, witness, STOP, frozen, independent)')
print('PASS_SCOPE_R08_SHARED_SIGNAL_COHERENCE_DEV')
