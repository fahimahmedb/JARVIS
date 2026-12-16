from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from itertools import product
from copy import deepcopy
from source import Read, Outcome, delayed, premortem
from guard import checked_delayed

FLAGS = dict(as_of=5, frozen=True, independent=True)
LABELS = ('UNKNOWN','WATCH','LATE','REVIEW','ALERT','malformed',None)


def truth(now, due, rev, value):
    if value is None: return 'UNKNOWN'
    if value is False: return 'WATCH'
    if now > due: return 'LATE'
    if rev is False: return 'REVIEW'
    return 'ALERT'


def fixture(now, due, rev, value, present):
    defs = {'r': ('node','signal','consequence','mitigate',due,rev)}
    obs = {} if value is None else {'signal':value}
    row = premortem({'node':()},defs,obs,now)['r']
    assert row['status'] == truth(now,due,rev,value)
    row.update(impact_status='SCOPED_GRAPH_ONLY',signal_observed=value)
    report = dict(status='DEV_GRAPH_ONLY',execution_authorized=False,
                  risk_status='DEV_RISK_ADVICE_ONLY',risk_by_id={'r':row})
    outcomes = {'r':Outcome(present,4 if present else None,5,False,False,0)}
    return (Read(now,'fixture',report),),defs,outcomes


def run():
    nominal = contradictions = source_accepts = changed = 0
    for now,due,rev,value,present in product(range(4),range(4),(True,False),(True,False,None),(True,False)):
        args = fixture(now,due,rev,value,present)
        before = deepcopy(args)
        orig = delayed(*args,**FLAGS)
        assert orig['status'] == 'DESCRIPTIVE'
        assert checked_delayed(*args,**FLAGS) == orig and args == before
        nominal += 1
        expected = truth(now,due,rev,value)
        for label in LABELS:
            if label == expected: continue
            bad = deepcopy(args)
            bad[0][0].report['risk_by_id']['r']['status'] = label
            before_bad = deepcopy(bad)
            observed = delayed(*bad,**FLAGS)
            source_accepts += observed['status'] == 'DESCRIPTIVE'
            changed += observed.get('diagnostics') != orig['diagnostics']
            got = checked_delayed(*bad,**FLAGS)
            assert got == dict(status='UNKNOWN', execution_authorized=False, promotion=False)
            assert bad == before_bad
            contradictions += 1
    assert nominal == 192 and contradictions == 1152
    args = fixture(1,3,True,True,True)
    bad = deepcopy(args)
    bad[0][0].report['risk_by_id']['r']['status'] = 'WATCH'
    good = delayed(*args,**FLAGS)
    wrong = delayed(*bad,**FLAGS)
    assert good['diagnostics']['counts']['missed_risk'] == 0
    assert wrong['diagnostics']['counts']['missed_risk'] == 1
    assert checked_delayed(*bad,**FLAGS)['status'] == 'UNKNOWN'
    stop = (Read(2,'stop',{'status':'STOP'}),)
    assert checked_delayed(stop,args[1],args[2],**FLAGS)['status'] == 'STOP'
    assert checked_delayed(bad[0]+stop,args[1],args[2],**FLAGS)['status'] == 'STOP'
    assert checked_delayed(*args,**dict(FLAGS,frozen=False))['status'] == 'UNKNOWN'
    assert checked_delayed(*args,**dict(FLAGS,independent=False))['status'] == 'UNKNOWN'
    print(f'nominal={nominal} contradictions_rejected={contradictions} source_accepts={source_accepts} changed_diagnostics={changed}')
    print('RED missed_risk=0->1 from ALERT->WATCH with same observation; GREEN=UNKNOWN')
    print('guards=3 groups PASS; inputs preserved; no authority or promotion')
    print('PASS_SCOPE_R08_RISK_STATUS_CONSISTENCY_DEV')

if __name__ == '__main__':
    run()
