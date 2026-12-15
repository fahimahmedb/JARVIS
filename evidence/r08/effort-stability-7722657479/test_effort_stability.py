import unittest
from fractions import Fraction
from math import log, sqrt
from dataclasses import replace

from astra2.reasoning import effort
from effort_stability import stability, plan_digest

C = (('source-A', 'old'), ('source-B', 'recent'))
KW = dict(target='future', signature='method-v1', minimum_net=.1, alpha=.05,
          independent=True, frozen=True, remaining=(10,3,10), reserve=(1,1,1), cap=(3,2,3))

def fixture(n=(400,100), values=((0,1,.1),(.5,.1,.1))):
    plan = tuple((f'{i}-{j}', *c) for i,c in enumerate(C) for j in range(n[i]))
    rows = tuple((p,o,t,KW['signature'],*values[C.index((o,t))],False) for p,o,t in plan)
    return plan, rows

def call(plan, rows, **overrides):
    args = dict(KW, cohorts=C, membership=plan, expected_digest=plan_digest(C,plan))
    return stability(rows, **(args | overrides))

def oracle(rows, alpha):
    vals = [Fraction(str(x))-Fraction(str(b))-Fraction(str(k)) for _,_,_,_,b,x,k,_ in rows]
    mean = sum(vals)/len(vals)
    return mean, max(-2, float(mean)-3*sqrt(-log(alpha)/(2*len(vals))))

class TestStability(unittest.TestCase):
    def test_shift(self):
        p,r=fixture(); result=call(p,r)
        self.assertEqual(result['pooled']['status'],'CONSIDER')
        self.assertEqual(result['status'],'KEEP_BASELINE')
        m,l=oracle(r,.05); self.assertEqual(m,Fraction(31,50)); self.assertAlmostEqual(result['pooled']['lower'],l)
        for c,expected in zip(C,(Fraction(9,10),Fraction(-1,2))):
            rr=tuple(row for row in r if row[1:3]==c)
            m,l=oracle(rr,.025); self.assertEqual(m,expected)
            self.assertAlmostEqual(result['by_cohort'][c]['lower'],l)
        print('SHIFT',result['pooled']['net'],result['pooled']['lower'],[(k,v['net'],v['lower']) for k,v in result['by_cohort'].items()])
    def test_stable_and_reversed_labels(self):
        p,r=fixture(values=((0,1,.1),(0,1,.1)))
        self.assertEqual(call(p,r)['status'],'CONSIDER')
        p,r=fixture(); swap={C[0]:C[1],C[1]:C[0]}
        q=tuple((a,*swap[b,c]) for a,b,c in p)
        s=tuple((a,*swap[b,c],*tail) for a,b,c,*tail in r)
        self.assertEqual(call(q,s)['status'],'KEEP_BASELINE')
        self.assertEqual(call(p,tuple(reversed(r)))['status'],'KEEP_BASELINE')
    def test_sparse(self):
        p,r=fixture(n=(400,1),values=((0,1,.1),(0,1,.1)))
        self.assertEqual(call(p,r)['status'],'KEEP_BASELINE')
    def test_plan_and_provenance(self):
        p,r=fixture(); pin=plan_digest(C,p)
        self.assertEqual(call(p,r[:-1])['status'],'UNKNOWN')
        self.assertEqual(call(p,r[:-1]+(r[0],))['status'],'UNKNOWN')
        self.assertEqual(call(p,r[:-1]+((r[-1][0],*C[0],*r[-1][3:]),))['status'],'UNKNOWN')
        self.assertEqual(call(p,r,membership=p[:-1]+((p[-1][0],*C[0]),),expected_digest=pin)['status'],'UNKNOWN')
        # Post-result removal of adverse cohort cannot be made valid by retaining original pin.
        self.assertEqual(call(p[:400],r[:400],cohorts=(C[0],),expected_digest=pin)['status'],'UNKNOWN')
        self.assertEqual(call(p,r,independent=False)['status'],'UNKNOWN')
        self.assertEqual(call(p,r,frozen=False)['status'],'UNKNOWN')
    def test_veto_and_reserve(self):
        p,r=fixture(values=((0,1,.1),(0,1,.1)))
        self.assertEqual(call(p,r[:-1]+(r[-1][:-1]+(True,),))['status'],'VETO')
        self.assertEqual(call(p,r,remaining=(2,3,10))['status'],'BLOCK')
        self.assertEqual(call(p,r[:-1]+(r[-1][:-2]+(float('nan'),False),))['status'],'UNKNOWN')
    def test_no_authority(self):
        p,r=fixture(); result=call(p,r)
        self.assertIs(result['execution_authorized'],False)
        self.assertIs(result['promotion'],False)
        self.assertEqual(call(p,r,expected_digest='0'*64)['status'],'UNKNOWN')

if __name__=='__main__': unittest.main(verbosity=2)
