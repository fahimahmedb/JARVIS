import copy, hashlib, itertools, json, os, sys, types, unittest
from dataclasses import dataclass, replace
from graphlib import TopologicalSorter
from pathlib import Path
from itertools import product

PINS = {
    'bound_team.py': '7718ee70f5dc7d906aebcd8dce533060f5136dac',
    'assign.part': '53b8cf3480d591ef3299d3368468c08ed1207b81',
    'effort.part': '1b1aba5cd9c90b03e47b2a96e97e208894ec1473',
    'fits.part': '9aef856069c49b918a21ca397510c40e4c308f1b',
    'frontier.part': '4a16bcdf9e9f1130f099b506c0a7a401d07b8600',
    'helpers.part': 'aae75ad4c6de6f1ef23939e8dbdf1958967eb7b4',
    'impact.part': 'ae3466fdae146e20b8045cba71dc85a8a9cdbf94',
    'team.part': '0b1972b00497cf58e3e3bcea6441d992a32647f2',
}
def pin(b): return hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()
def check_pins():
    for f,h in PINS.items(): assert pin(Path(f).read_bytes()) == h, f

def mod(name, parts=(), **bindings):
    m=types.ModuleType(name)
    m.__dict__.update(bindings)
    sys.modules[name]=m
    for p in parts: exec(compile(Path(p).read_bytes(), p, 'exec'),m.__dict__)
    return m

check_pins()
mod('astra2').__path__=[]
mod('astra3').__path__=[]
s=mod('astra2.strategy',('helpers.part','impact.part','frontier.part'),TopologicalSorter=TopologicalSorter)
r=mod('astra2.resources',('assign.part',),dataclass=dataclass,product=product,require=s.require,label=s.label,natural=s.natural,impact=s.impact,frontier=s.frontier)
fit=mod('fit',('fits.part','effort.part'),require=s.require,natural=s.natural,label=s.label)
r.fits=fit.fits
t=mod('astra3.team',('team.part',),dataclass=dataclass,Bid=r.Bid,assign=r.assign,require=s.require,label=s.label,natural=s.natural,effort=fit.effort)
b=mod('bound_team',('bound_team.py',))

TEAM=(('a','alpha','ma'),('b','beta','mb'))
PARENTS=tuple((f'fixture-parent-{i}',(hashlib.sha256(f'fictional-root-{i}'.encode()).hexdigest(),)) for i in range(300))

def config():
    B=r.Bid
    return dict(work={'a':('out-a',()),'b':('out-b',())},
                bids={'a':(B('alpha','ma',9,(2,1,2),True),B('beta','mb',3,(2,1,2),True)),
                      'b':(B('alpha','ma',3,(2,1,2),True),B('beta','mb',9,(2,1,2),True))},
                envelope=(12,12,12),reserve=(1,1,1),handoff=(1,1,1),capacities={'alpha':2,'beta':2},
                reviewer=('reviewer','verify',(1,1,1)),lineage={k:frozenset({k+'-root'}) for k in ('alpha','beta','reviewer')})

def fixture(c,context='frozen-scope-v1',team=TEAM):
    e=t.Evidence((),'fictional-target','pending',.1,.05,True,True)
    sig=b.signature(c,team,'solo-fixture',context,PARENTS,e)
    e=replace(e,rows=tuple((p,sig,0,1,.05,False) for p,_ in PARENTS),stratum=sig)
    return dict(expected_team=team,solo_policy='solo-fixture',context=context,
                expected_parents=PARENTS,observed_parents=PARENTS,expected_signature=sig,
                evidence=e,scope_attested=True,current=True,running=True)

def call(c,f):
    result=b.bound_choose(c,**f)
    assert result['execution_authorized'] is False
    assert result['promotion'] is False
    return result

def preserved(graph, unsettled):
    # Test-only caller reference; use exact existing impact, no new controller.
    return set(s.impact(graph,unsettled)['preserve'])

def independent_oracle(graph, changed):
    # Independent recursive reachability through ancestors, no call to impact.
    def reaches(k): return k in changed or any(reaches(p) for p in graph[k])
    return {k for k in graph if not reaches(k)}

class Seam(unittest.TestCase):
    def test_external_dependency(self):
        c=config(); f=fixture(c); orig=copy.deepcopy((c,f))
        primary=call(c,f); self.assertEqual(primary['status'],'CONSIDER_TEAM')
        self.assertEqual(primary['team'],TEAM)
        full={'x':(),'a':('x',),'b':(),'z':('a',)}
        self.assertEqual(preserved(full,{'x'}),{'b'})
        self.assertEqual(preserved(full,set()),set(full))
        self.assertEqual(s.impact(full,{'x'})['recheck'],['a','x','z'])
        # Even with stale flags, local partition has no x. This is a declared
        # trust-boundary counterexample, not an actual controller failure.
        self.assertEqual(call(c,f),primary)
        self.assertNotEqual({k for k,_,_ in primary['team']} & preserved(full,{'x'}),{'a','b'})
        self.assertEqual((c,f),orig)
        print('EXTERNAL_DEPENDENCY',primary['status'],'preserve',sorted(preserved(full,{'x'})), 'blocked',s.impact(full,{'x'})['recheck'],flush=True)
    def test_context_and_rescope(self):
        c=config(); f=fixture(c)
        self.assertEqual(call(c,{**f,'context':'frozen-scope-v2'})['status'],'UNKNOWN')
        d=copy.deepcopy(c); d['work'].pop('a');d['bids'].pop('a')
        short=(TEAM[1],)
        self.assertEqual(call(d,{**f,'expected_team':short})['status'],'UNKNOWN')
        fresh=fixture(d,context='frozen-scope-v2',team=short)
        self.assertEqual(call(d,fresh)['status'],'KEEP_SOLO')
        # Passing the unresolved external dependency, rather than deleting it,
        # does not make the local graph valid.
        d=copy.deepcopy(c);d['work']['a']=('out-a',('x',))
        self.assertEqual(call(d,fixture(d,context='frozen-scope-v2'))['status'],'UNKNOWN')
        print('RESCOPE old UNKNOWN; fresh single KEEP_SOLO; missing external parent UNKNOWN',flush=True)
    def test_remaining_resources(self):
        c=config(); f=fixture(c); original=call(c,f)
        self.assertEqual(original['total'],(6,4,6))
        for axis in range(3):
            d=copy.deepcopy(c); rem=list(d['envelope']); rem[axis]=original['total'][axis] # below required reserve
            d['envelope']=tuple(rem)
            self.assertEqual(call(d,f)['status'],'UNKNOWN')
            out=call(d,fixture(d,context='new-resource-snapshot'))
            self.assertNotEqual(out['status'],'CONSIDER_TEAM')
        print('RESOURCE_REDUCTION 3 axes no stale reuse and no fresh team',flush=True)
    def test_reachability_grid(self):
        c=config(); f=fixture(c); team=set(k for k,_,_ in call(c,f)['team'])
        nodes=('x','y','a','b'); edges=tuple((nodes[j],nodes[i]) for i in range(4) for j in range(i))
        comparisons=0; invalid=0; kept_b=0
        for bits in itertools.product((False,True),repeat=len(edges)):
            graph={k:tuple(p for (p,n),on in zip(edges,bits) if n==k and on) for k in nodes}
            for changed in (set(),{'x'},{'y'},{'x','y'}):
                actual=preserved(graph,changed); expected=independent_oracle(graph,changed)
                self.assertEqual(actual,expected)
                comparisons+=1
                if not team<=actual: invalid+=1
                if 'b' in actual and 'a' not in actual: kept_b+=1
        self.assertEqual(comparisons,256);self.assertGreater(invalid,0);self.assertGreater(kept_b,0)
        print('GRAPH_GRID',comparisons,'team_incomplete',invalid,'b_independent_a_affected',kept_b,flush=True)
    def test_stop_and_attestation(self):
        c=config(); f=fixture(c)
        self.assertEqual(call(c,{**f,'running':False})['status'],'STOP')
        for field in ('scope_attested','current'):
            self.assertEqual(call(c,{**f,field:False})['status'],'UNKNOWN')
        check_pins()

if __name__=='__main__':
    print('PYTHON',sys.version.split()[0], 'PID',os.getpid(), 'PINS_PRE',len(PINS),flush=True)
    result=unittest.main(verbosity=2,exit=False).result
    check_pins();print('PINS_POST',len(PINS),'METHODS',result.testsRun,'OK',result.wasSuccessful(),flush=True)
    sys.exit(0 if result.wasSuccessful() else 1)
