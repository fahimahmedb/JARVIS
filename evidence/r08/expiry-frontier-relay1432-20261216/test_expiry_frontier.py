import hashlib
import itertools as it
import pathlib
import sys
import time
from dataclasses import dataclass

P = pathlib.Path(__file__).parent
pins = {'strategy.part':'aae75ad4c6de6f1ef23939e8dbdf1958967eb7b4',
        'evidence.part':'f69ed0e52eb2e83efac8e9129be25c50ef8db44a',
        'team.part':'92dc437d382e02aaa49f6432d224ebdc920e6118'}

def gitsha(b):
    return hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()

for name, sha in pins.items():
    b = (P/name).read_bytes()
    assert gitsha(b) == sha, name
    print('PIN', name, sha)
    exec(compile(b, name, 'exec'), globals())
exec(compile((P/'expiry_frontier.py').read_bytes(), 'expiry_frontier.py', 'exec'), globals())


def run(claims, roots, minimum, now=0, **kwargs):
    versions = kwargs.pop('versions', {c.source:c.version for c in claims})
    verified = kwargs.pop('verified', frozenset(versions))
    return expiry_frontier('k', claims, versions, now=now, minimum=minimum,
                           roots=roots, verified=verified,
                           **(dict(snapshot_attested=True, running=True)|kwargs))


def row(b, end, source=None, value='yes', key='k', visible=True):
    return Claim(key,value,source or b,'v',visible,end,b)

# Independent oracle for the frozen regular grid. It enumerates witnesses by
# union cardinality, rather than calling corroborate or binary-searching time.
def exists(roots, expiries, minimum, tick):
    active = [i for i,e in enumerate(expiries) if e > tick]
    for subset in it.combinations(active, minimum):
        pieces = [roots[i] for i in subset]
        if len(set().union(*pieces)) == sum(map(len,pieces)):
            return True
    return False

start=time.perf_counter()
n=nominal=extended=0
for groups in it.product((frozenset('x'),frozenset('y'),frozenset('xy')), repeat=4):
    roots=dict(zip('abcd',groups))
    for expiries in it.product((1,2,3), repeat=4):
        claims=tuple(row(b,t) for b,t in zip('abcd',expiries))
        for minimum in range(1,5):
            n+=1
            out=run(claims,roots,minimum)
            truth=[exists(groups,expiries,minimum,t) for t in range(4)]
            assert (out['current']['status']=='SUPPORTED') == truth[0]
            assert not out['execution_authorized'] and not out['promotion']
            if not truth[0]:
                assert out['status']=='NOT_APPLICABLE' and out['first_loss'] is None
                continue
            nominal+=1
            loss=truth.index(False)
            assert out['status']=='FIXED_SNAPSHOT_ONLY' and out['first_loss']==loss, (groups,expiries,minimum,out,truth)
            witness=out['last_supported_witness']
            assert len(witness)==minimum and all(expiries['abcd'.index(b)]>=loss for b in witness)
            assert len(set().union(*(roots[b] for b in witness)))==sum(len(roots[b]) for b in witness)
            assert out['loss_status'] in ('INSUFFICIENT','SHARED_ORIGIN')
            first=out['current']['witness']
            extended+=loss>min(expiries['abcd'.index(b)] for b in first)
assert n==26244
print('GRID',n,'nominal_supported',nominal,'alternative_witness_extends',extended,'oracle_ticks',4*n)

# Targeted contrasts, not part of the grid total.
roots={'a':frozenset('x'),'b':frozenset('y'),'c':frozenset('x')}
a,b,c=row('a',1),row('b',3),row('c',3)
out=run((a,b,c),roots,2)
assert out['current']['witness']==('a','b') and out['first_loss']==3 and out['last_supported_witness']==('b','c')
print('ALTERNATE_WITNESS first=1 frontier=3')
assert run((a,row('a',3,'a2'),b),roots,2)['first_loss']==3
assert run((a,b,row('c',1,value='no')),roots,2)['status']=='NOT_APPLICABLE'
assert run((a,),roots,2)['status']=='NOT_APPLICABLE'
assert run((a,b),roots,2,snapshot_attested=False)['status']=='UNKNOWN'
assert run((a,b),roots,2,running=False)['status']=='STOP'
assert run((a,b),roots,2,running=None)['status']=='UNKNOWN'
assert run((a,b,row('c',3,'stale'),row('c',3,'invis',visible=False),row('c',3,'other',key='other')),roots,2,versions={'a':'v','b':'v','stale':'v2','invis':'v','other':'v'})['first_loss']==1
assert run((a,b),roots,2,verified=frozenset({'a'}))['current']['status']=='UNKNOWN'
assert run((a,b),roots,2,now=1)['status']=='NOT_APPLICABLE'
v={'a':'v','b':'v','c':'v'}; old=(v.copy(),roots.copy())
run((a,b,c),roots,2,versions=v)
assert (v,roots)==old
print('TARGETED 11/11 assertions groups PASS')
for name,sha in pins.items():
    assert gitsha((P/name).read_bytes())==sha
print('PASS_SCOPE_FIXED_SNAPSHOT_EXPIRY_FRONTIER_DEV; elapsed_test_seconds=%.3f' % (time.perf_counter()-start))
