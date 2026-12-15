import os, sys
from pinned import Read, Outcome, delayed
from bounds import bounds


def reads(ids):
    out = []
    for t in (1, 3):
        rows = {}
        for k in ids:
            signal = k == 'b' or (k == 'a' and t == 3)
            rows[k] = dict(impact_status='SCOPED_GRAPH_ONLY', execution_authorized=False,
                           downstream=[k], signal='signal', consequence='cost', proposed='check',
                           reversible=True, slack=4-t, signal_observed=signal,
                           status='ALERT' if signal else 'CLEAR')
        out.append(Read(t, f's{t}', dict(status='DEV_GRAPH_ONLY', execution_authorized=False,
                                         risk_status='DEV_RISK_ADVICE_ONLY', risk_by_id=rows)))
    return tuple(out)


def observe(ids, outcomes, as_of, **kw):
    definitions = {k:(k,'signal','cost','check',4,True) for k in ids}
    return delayed(reads(ids), definitions, outcomes, as_of=as_of,
                   frozen=True, independent=kw.get('independent',True))


def main():
    print(f'PYTHON={sys.version.split()[0]} PID={os.getpid()}')
    ids = ('a','b','c')
    known = {'a':Outcome(True,3,4,False,False,0), 'b':Outcome(False,None,5,False,False,0)}
    early = observe(ids,known,5)
    early_bounds = bounds(early)
    assert early['status']=='CENSORED' and early['pending']==['c']
    assert early['details']['a']['post_event_signals']==1 and early['details']['a']['first_warning'] is None
    assert early['details']['b']['first_warning']==1
    assert early_bounds['any_error']==(2,3) and early_bounds['assigned']==3
    print('EARLY',early_bounds['any_error'],'EXACT_EVENT_SIGNAL_EXCLUDED',early['details']['a']['post_event_signals'])
    later = observe(ids,dict(known,c=Outcome(True,3,6,False,False,0)),6)
    end = bounds(later)
    assert later['status']=='DESCRIPTIVE' and end['any_error']==(3,3)
    assert end['missed']==(2,2) and end['false']==(1,1)
    assert early_bounds['any_error'][0]<=end['any_error'][0]<=early_bounds['any_error'][1]
    print('LATER',end['any_error'])
    empty = bounds(observe(ids,{},5))
    assert empty['any_error']==(0,3) and empty['resolved']==0
    print('ALL_CENSORED',empty['any_error'])
    # The report-only consumer cannot detect deletion from the whole upstream scope.
    truncated = observe(('a','b'),known,5)
    narrowed = bounds(truncated)
    assert narrowed['any_error']==(2,2) and narrowed['assigned']==2
    assert set(truncated['pending']) | truncated['details'].keys() != set(ids)
    assert set(early['pending']) | early['details'].keys() == set(ids)
    print('OMISSION_COUNTEREXAMPLE',narrowed['any_error'],'EXTERNAL_IDENTITY_CHECK=REJECT')
    premature = observe(ids,dict(known,c=Outcome(True,3,6,False,False,0)),5)
    assert bounds(premature)['status']=='UNKNOWN'
    assert bounds(observe(ids,known,5,independent=False))['status']=='UNKNOWN'
    stop = delayed((Read(1,'stop',{'status':'STOP'}),),{'a':('a','signal','cost','check',4,True)}, {},as_of=5,frozen=True,independent=True)
    assert bounds(stop)['status']=='STOP'
    assert all(x['execution_authorized'] is False and x['promotion'] is False for x in (early_bounds,end,empty,narrowed,bounds(stop)))
    print('GUARDS 3 PASS; NO_AUTHORITY')
    print('PASS_SCOPE_EXACT_EXCERPT_COMPOSITION; NO_NATIVE_EXECUTION')


if __name__ == '__main__':
    main()
