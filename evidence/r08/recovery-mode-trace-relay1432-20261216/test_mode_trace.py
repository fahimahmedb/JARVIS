import hashlib
import itertools as it
import pathlib
import sys
import time

P=pathlib.Path(__file__).parent
b=(P/'regime.py').read_bytes()
assert hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()=='8f01305b3d1399f5fe060abb5cfa037061e800b3'
print('PIN regime.py 8f01305b3d1399f5fe060abb5cfa037061e800b3')
sys.path.insert(0,str(P))
from regime import Adviser, run_fixture
from mode_trace import observe

# Reference uses a list and explicit next-probe tick, rather than a cooldown
# decrement or observing the original class. Only active feedback is used.
def reference(xs):
    next_probe, in_probe, history = None, False, []
    trace=[]
    for i,x in enumerate(xs):
        if in_probe and i<next_probe:
            trace.append(('WAIT',None,False,True))
        elif in_probe:
            if x>0:
                in_probe=False
                history=[x]
            else:
                next_probe=i+4
            trace.append(('PROBE',x,not in_probe,in_probe))
        else:
            history=(history+[x])[-4:]
            if len(history)==4 and sum(history)<=0:
                in_probe=True
                next_probe=i+4
                history=[]
            trace.append(('ACTIVE',x,False,in_probe))
    return tuple(trace)


def episode_reference(trace):
    out=[]
    for i,(mode,u,entered,_) in enumerate(trace):
        if not entered:
            continue
        assert mode=='PROBE'
        stop=next((j for j in range(i+1,len(trace)) if trace[j][3]),None)
        following=trace[i+1:stop+1 if stop is not None else len(trace)]
        assert all(r[0]=='ACTIVE' for r in following)
        out.append(dict(entry_tick=i,probe_utility=u,active_count=len(following),
                        active_net=sum(r[1] for r in following),relapse_tick=stop,
                        right_censored=stop is None))
    return tuple(out)


def check(xs):
    o=observe(xs)
    t=o['trace']
    assert tuple((m!='WAIT',u) for m,u,_,_ in t)==run_fixture(xs)
    ref=reference(xs)
    assert t==ref, (xs,t,ref)
    assert o['episodes']==episode_reference(ref)
    assert not o['execution_authorized'] and not o['promotion']
    return o


start=time.perf_counter()
n=ticks=episodes=relapses=censored=zero=0
for length in range(11):
    for xs in it.product((-2,0,2),repeat=length):
        o=check(xs)
        n+=1; ticks+=length
        for e in o['episodes']:
            episodes+=1; relapses+=e['relapse_tick'] is not None
            censored+=e['right_censored']; zero+=e['active_count']==0
assert n==88573 and episodes==relapses+censored
print('GRID',n,'ticks',ticks,'episodes',episodes,'relapses',relapses,'censored',censored,'zero_followup',zero)

class ProbeOnly(Adviser):
    def complete(self,utility=None):
        was_probe=self.probe and self.pending
        super().complete(utility)
        if was_probe:
            self.probe=True
            self.cooldown=3
            self.history.clear()

xs=(-2,)*4+(9,)*3+(2,)*5
true=check(xs)
negative=observe(xs,ProbeOnly)
assert true['episodes']==(dict(entry_tick=7,probe_utility=2,active_count=4,active_net=8,relapse_tick=None,right_censored=True),)
assert any(m=='PROBE' and u>0 for m,u,_,_ in negative['trace']) and negative['episodes']==()
print('TARGET sustained',true['episodes'],'probe_only_entries',len(negative['episodes']))
last=check((-2,)*4+(999,)*3+(2,))
assert last['episodes'][0]['active_count']==0 and last['episodes'][0]['right_censored']
relapse=(-2,)*4+(8,)*3+(2,)+(-2,)*3
rr=check(relapse)['episodes'][0]
assert rr['relapse_tick']==10 and rr['active_count']==3 and rr['active_net']==-6 and not rr['right_censored']
two=check(relapse+(9,)*3+(2,)+(2,)*2)['episodes']
assert len(two)==2 and two[1]['entry_tick']==14 and two[1]['active_count']==2
for bad in ([2],(True,),(2.0,)):
    try:
        observe(bad)
    except ValueError:
        pass
    else:
        raise AssertionError('invalid fixture accepted')
assert observe(xs)==observe(xs[:4]+(-999,)*3+xs[7:])
print('TARGETED sustained, probe-only, terminal-entry, relapse, second-entry, 3 invalid, hidden-wait parity PASS')
assert (P/'regime.py').read_bytes()==b
print('PASS_SCOPE_RECOVERY_MODE_TRACE_DEV; elapsed_test_seconds=%.3f' % (time.perf_counter()-start))
