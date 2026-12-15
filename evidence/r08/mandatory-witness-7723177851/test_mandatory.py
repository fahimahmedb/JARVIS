from random import Random
import unittest
from mandatory import design
from refutation_budget import budgeted_mutations

KW = dict(objective='max_coverage', confirmed=True, current=True, running=True)

def call(c,v,k,b,m,r=frozenset(),reserve=0,**kw):
    return design(c,v,k,budget=b,reserve=reserve,mandatory=m,required=r,**(KW|kw))

def oracle(c,v,k,b,m,r,reserve):
    keys=sorted(c); out=[]
    for mask in range(1<<len(keys)):
        g=tuple(x for i,x in enumerate(keys) if mask>>i&1)
        cost=sum(k[x] for x in g)
        if not m<=set(g) or cost+reserve>b: continue
        hit={x for x,row in v.items() if any(row[j]!=c[j] for j in g)}
        out.append(((-len(r&hit),-len(hit),cost,len(g),g),hit))
    return min(out) if out else None

class Test(unittest.TestCase):
    def test_consumer_witness(self):
        c={'N':False,'P':True}; v={'inverse':{'N':True,'P':False}}; k=dict.fromkeys(c,1); m=frozenset(c)
        old=budgeted_mutations(c,v,k,budget=1,reserve=0,required=frozenset(v),**KW)
        self.assertEqual(len(old['selected']),1)
        self.assertEqual(call(c,v,k,1,m)['status'],'BLOCK')
        out=call(c,v,k,2,m); self.assertEqual((out['selected'],out['cost']),(('N','P'),2))
        self.assertFalse(out['execution_authorized']); self.assertFalse(out['promotion'])
        print('M06 witness: old',old['selected'],'mandatory budget1 BLOCK, budget2',out['selected'])
    def test_residual_and_critical(self):
        c=dict.fromkeys('abc',False); v={'x':dict(a=True,b=True,c=False),'y':dict(a=False,b=True,c=False),'z':dict(a=False,b=False,c=False)}
        k={'a':1,'b':2,'c':0}; m=frozenset('a'); r=frozenset('yz')
        out=call(c,v,k,3,m,r); self.assertEqual(out['selected'],('a','b'))
        self.assertEqual((out['status'],out['critical_missing'],out['unresolved']),('INCOMPLETE_CRITICAL',['z'],['z']))
        self.assertEqual(call(c,v,k,3,m,r,reserve=1)['critical_missing'],['y','z'])
    def test_validation(self):
        c={'x':False}; v={'v':{'x':True}}; k={'x':1}
        for m in (frozenset({'missing'}), {'x'}, None):
            self.assertEqual(call(c,v,k,1,m)['status'],'UNKNOWN')
        self.assertEqual(call(c,v,k,1,frozenset(),running=False)['status'],'STOP')
        self.assertEqual(call(c,v,k,1,frozenset(),confirmed=False)['status'],'UNKNOWN')
    def test_oracle(self):
        rng=Random(772317); counts={}
        for _ in range(256):
            c={str(i):bool(rng.randrange(2)) for i in range(rng.randint(1,7))}
            v={str(i):{x:bool(rng.randrange(2)) for x in c} for i in range(rng.randint(1,9))}
            k={x:rng.randrange(6) for x in c}; b=rng.randrange(16); reserve=rng.randrange(b+1)
            m=frozenset(x for x in c if rng.randrange(3)==0); r=frozenset(x for x in v if rng.randrange(3)==0)
            expect=oracle(c,v,k,b,m,r,reserve); out=call(c,v,k,b,m,r,reserve)
            counts[out['status']]=counts.get(out['status'],0)+1
            if expect is None: self.assertEqual(out['status'],'BLOCK'); continue
            rank,hit=expect
            self.assertEqual((out['selected'],out['cost'],set(out['predicted_cover'])),(rank[-1],rank[2],hit))
            self.assertEqual(out['critical_missing'],sorted(r-hit))
            self.assertEqual(out['status'],'INCOMPLETE_CRITICAL' if r-hit else 'DEV_DESIGN')
        print('oracle 256/256',counts)

if __name__=='__main__': unittest.main(verbosity=2)
