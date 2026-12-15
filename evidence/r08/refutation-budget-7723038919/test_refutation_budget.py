import unittest
from random import Random
from fractions import Fraction
from astra2.science import mutate
from refutation_budget import budgeted_mutations

KW=dict(budget=4,reserve=0,required=frozenset(),objective='max_coverage',
        confirmed=True,current=True,running=True)


def matrix(coverage, equivalent=()):
    checks=dict.fromkeys(coverage,False)
    names=set().union(*coverage.values())|set(equivalent)
    return checks,{v:{k:v in c for k,c in coverage.items()} for v in sorted(names)}


def run(c,v,cost,**kw):
    return budgeted_mutations(c,v,cost,**(KW|kw))


def oracle(checks,variants,costs,budget,reserve,required):
    keys=sorted(checks); best=None
    for mask in range(1<<len(keys)):
        group=tuple(k for i,k in enumerate(keys) if mask>>i&1)
        spend=sum(costs[k] for k in group)
        if spend>budget-reserve: continue
        hit={m for m,row in variants.items() if any(row[k]!=checks[k] for k in group)}
        score=(len(required&hit),len(hit),-spend,-len(group))
        if best is None or score>best[0] or (score==best[0] and group<best[1]):
            best=score,group,hit,spend
    return best[1:]


class Refutation(unittest.TestCase):
    def test_minimum_count_is_not_minimum_cost(self):
        c,v=matrix({'all':{'a','b','c','d'},'left':{'a','b'},'right':{'c','d'}},('equiv',))
        cost={'all':9,'left':2,'right':2}
        ref=mutate(c,v); self.assertEqual(ref['minimal'],('all',))
        out=run(c,v,cost,required=frozenset({'a','d'}))
        self.assertEqual((out['selected'],out['cost'],out['predicted_cover']),
                         (('left','right'),4,['a','b','c','d']))
        self.assertFalse(out['reference_fits']); self.assertEqual(out['unresolved'],['equiv'])
        self.assertFalse(out['execution_authorized']); self.assertFalse(out['promotion'])
        print('COUNT reference_cost=9 candidate_cost=4 coverage=4 unresolved=equiv')

    def test_overlap_defeats_ratio_greedy(self):
        cover={'a':set('12345'),'b':set('123'),'c':set('456')}
        c,v=matrix(cover); cost={'a':3,'b':2,'c':2}
        remaining=4; got=set(); available=set(c)
        while any(cost[k]<=remaining for k in available):
            k=max((k for k in available if cost[k]<=remaining),
                  key=lambda k:(Fraction(len(cover[k]-got),cost[k]),k))
            available.remove(k); remaining-=cost[k]; got|=cover[k]
        out=run(c,v,cost)
        self.assertEqual((len(got),len(out['predicted_cover']),out['selected']),(5,6,('b','c')))
        print('GREEDY coverage=5 exact=6 budget=4')

    def test_critical_priority_and_unresolved(self):
        c,v=matrix({'many':set('abc'),'critical':{'x'}},('z',)); costs=dict.fromkeys(c,1)
        out=run(c,v,costs,budget=1,required=frozenset({'x'}))
        self.assertEqual((out['selected'],out['status']), (('critical',),'DEV_DESIGN'))
        out=run(c,v,costs,budget=1,required=frozenset({'x','z'}))
        self.assertEqual((out['status'],out['critical_missing'],out['unresolved']),('INCOMPLETE_CRITICAL',['z'],['z']))
        out=run(c,v,costs|{'critical':5},budget=1,required=frozenset({'x'}))
        self.assertEqual((out['status'],out['critical_missing'],out['not_selected']),('INCOMPLETE_CRITICAL',['x'],['x']))

    def test_zero_budget_reserve_and_types(self):
        c,v=matrix({'free':{'a'},'paid':{'b'}}); cost={'free':0,'paid':1}
        self.assertEqual(run(c,v,cost,budget=0)['selected'],('free',))
        self.assertEqual(run(c,v,cost,budget=1,reserve=1)['selected'],('free',))
        self.assertEqual(run(c,v,cost,budget=0,reserve=1)['status'],'BLOCK')
        for bad in (-1,True,0.5,None):
            self.assertEqual(run(c,v,cost|{'paid':bad})['status'],'UNKNOWN')
        for kw in (dict(required=frozenset({'absent'})),dict(objective=None),dict(confirmed=False),dict(current=None)):
            self.assertEqual(run(c,v,cost,**kw)['status'],'UNKNOWN')
        self.assertEqual(run(c,v,cost,running=False)['status'],'STOP')

    def test_oracle_256_and_permutation(self):
        rng=Random(1508); incomplete=0
        for case in range(256):
            c={f't{i}':bool(rng.randrange(2)) for i in range(rng.randint(1,8))}
            v={f'v{j}':{k:bool(rng.randrange(2)) for k in c} for j in range(rng.randint(1,10))}
            costs={k:rng.randint(0,5) for k in c}; budget=rng.randint(0,12); reserve=rng.randint(0,budget)
            required=frozenset(k for k in v if rng.randrange(4)==0)
            group,cover,spend=oracle(c,v,costs,budget,reserve,required)
            out=run(c,v,costs,budget=budget,reserve=reserve,required=required)
            self.assertEqual((out['selected'],set(out['predicted_cover']),out['cost']),(group,cover,spend))
            self.assertEqual(out['critical_missing'],sorted(required-cover))
            self.assertEqual(out['status'],'INCOMPLETE_CRITICAL' if required-cover else 'DEV_DESIGN')
            detectable={m for m,row in v.items() if any(row[k]!=c[k] for k in c)}
            self.assertEqual(out['unresolved'],sorted(v.keys()-detectable))
            self.assertEqual(out['not_selected'],sorted(detectable-cover))
            reversed_v={k:dict(reversed(tuple(row.items()))) for k,row in reversed(tuple(v.items()))}
            self.assertEqual(out,run(dict(reversed(tuple(c.items()))),reversed_v,costs,
                                     budget=budget,reserve=reserve,required=required))
            incomplete+=bool(required-cover)
        print('ENUM 256 parity, 256 permutation checks, incomplete_critical',incomplete)

if __name__=='__main__': unittest.main(verbosity=2)
