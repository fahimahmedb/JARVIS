import unittest
from itertools import product
from dataclasses import replace
from astra2.evidence import Claim
from astra3.allocation import Option, Probe, ZERO, allocate
from signal_evidence import probe_from_claims

W=('A','B')
KEYS={'A':'instrument/world-A/v1','B':'instrument/world-B/v1'}
CAP=(1,1,1,1,1)
A={'A':Option({'A':10,'B':-8},ZERO), 'B':Option({'A':-8,'B':10},ZERO),
   'safe':Option({'A':3,'B':3},ZERO)}
KW=dict(left=(2,2,2,2,2),reserve=ZERO,seen=frozenset(),depth=1,
        objective='maximin',confirmed=True,current=True,running=True)

def fixture(*predictions):
    names=tuple(f's{i}' for i in range(len(predictions)))
    rows=tuple(Claim(KEYS[w],str(v),s,'v1',True,10,s)
               for s,bits in zip(names,predictions) for w,v in zip(W,bits))
    return dict(worlds=W,keys=KEYS,claims=rows,versions=dict.fromkeys(names,'v1'),
                now=1,minimum=2,roots={s:frozenset({s}) for s in names},
                verified=frozenset(names),cap=CAP,fee=1,signature='signal-v1')

def routed(probe):
    out=allocate(W,A,{'sense':probe},**KW)
    assert out['status']=='DEV_ADVICE' and out['execution_authorized'] is False
    return out

def realized(out, truth):
    if out['action']=='finish': return min(A[out['choice']].net.values())
    branches=dict(out['branches'])
    # No model or real sensor: truth is a predeclared synthetic outcome vector.
    if any(v not in branches for v in truth): return None
    return min(A[branches[v][2]].net[w]-1 for w,v in zip(W,truth))

def brute(codes):
    # Independent exhaustive enumeration of all terminal maps (no original planner).
    base=max(min(a.net.values()) for a in A.values())
    possibilities=[tuple((0,1) if c=='?' else (c,)) for c in codes]
    actual=list(product(*possibilities))
    return max([base]+[min(A[policy[b]].net[w]-1 for bits in actual
                          for w,b in zip(W,bits)) for policy in product(A,repeat=2)])

class TestSignal(unittest.TestCase):
    def test_conflict_prevents_false_gain(self):
        raw=routed(Probe(dict(zip(W,(1,0))),CAP,1,'signal-v1'))
        self.assertEqual((raw['guarantee'],realized(raw,(0,1))),(9,-9))
        compiled=probe_from_claims(**fixture((1,0),(0,1)))
        self.assertEqual(tuple(compiled['probe'].outcomes.values()),('?','?'))
        out=routed(compiled['probe'])
        self.assertEqual((out['action'],out['guarantee'],realized(out,(0,1))),('finish',3,3))
        print('CONFLICT raw_predicted=9 raw_realized=-9 corrected=3 no_probe')
    def test_good_and_wrong_agreement(self):
        for bits,actual in [((0,1),9),((1,0),-9)]:
            compiled=probe_from_claims(**fixture(bits,bits)); out=routed(compiled['probe'])
            self.assertEqual((out['guarantee'],realized(out,(0,1))),(9,actual))
            self.assertFalse(compiled['execution_authorized']); self.assertFalse(compiled['promotion'])
        print('COUNTEREXAMPLE unanimous_distinct_wrong=-9; no truth guarantee')
    def test_origin_stale_and_unverified(self):
        f=fixture((0,1),(0,1))
        mutations=[dict(roots={'s0':frozenset({'shared'}),'s1':frozenset({'shared'})}),
                   dict(versions={'s0':'v1','s1':'v2'}),dict(verified=frozenset({'s0'})),
                   dict(now=10),dict(claims=tuple(replace(c,basis='s0') for c in f['claims']))]
        for change in mutations:
            out=probe_from_claims(**(f|change))
            self.assertEqual(tuple(out['probe'].outcomes.values()),('?','?'),change)
            self.assertEqual(routed(out['probe'])['guarantee'],3)
        alias=fixture((1,0),(1,0),(0,1))
        self.assertEqual(tuple(probe_from_claims(**alias)['probe'].outcomes.values()),('?','?'))
    def test_exhaustive_conditional_bound(self):
        good=bad=violations=0
        for x,y,z in product(product((0,1),repeat=2),repeat=3):
            table=probe_from_claims(**fixture(x,y)); p=table['probe']
            codes=tuple(p.outcomes.values())
            self.assertEqual(codes,tuple(a if a==b else '?' for a,b in zip(x,y)))
            out=routed(p); self.assertEqual(out['guarantee'],brute(codes))
            actual=realized(out,z)
            if all(c in (a,b) for a,b,c in zip(x,y,z)):
                good+=1; self.assertIsNotNone(actual); self.assertLessEqual(out['guarantee'],actual)
            else:
                bad+=1; violations+=actual is None or actual<out['guarantee']
        self.assertEqual((good,bad),(36,28)); self.assertGreater(violations,0)
        print('ENUM',good,bad,'outside_hypothesis_counterexamples',violations)
    def test_scope_and_binary_domain(self):
        f=fixture((0,1),(0,1))
        self.assertEqual(probe_from_claims(**(f|dict(keys={'A':'same','B':'same'})))['status'],'UNKNOWN')
        rows=tuple(replace(c,value='2') for c in f['claims'])
        self.assertEqual(tuple(probe_from_claims(**(f|dict(claims=rows)))['probe'].outcomes.values()),('?','?'))
        self.assertEqual(probe_from_claims(**(f|dict(minimum=True)))['status'],'UNKNOWN')

if __name__=='__main__': unittest.main(verbosity=2)
