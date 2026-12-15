import unittest
from itertools import product
from astra2.science import discriminate
from astra3.allocation import allocate, Option, Probe, ZERO
from causal_route import causal_route

W=tuple(str(i) for i in range(6))
CAP=(1,1,1,1,1)
RELEVANT=(0,0,1,1,1,1)
BALANCED=(0,1,0,0,1,1)
OPTIONS={'a':Option({w:10 if i<2 else -8 for i,w in enumerate(W)},ZERO),
         'b':Option({w:-8 if i<2 else 10 for i,w in enumerate(W)},ZERO),
         'safe':Option(dict.fromkeys(W,3),ZERO)}
KW=dict(expected_worlds=W,scope_attested=True,left=CAP,reserve=ZERO,seen=frozenset(),
        depth=1,objective='maximin',confirmed=True,current=True,running=True)


def fixture(relevant=RELEVANT, balanced=BALANCED):
    models={w:{'X':((),(False,)), 'Y':(('X',),(False,bool(y))),
               'Z':(('X',),(False,bool(z)))} for w,y,z in zip(W,relevant,balanced)}
    experiments={'useful':({'X':True},'Y',CAP,1,'useful-v1'),
                 'count':({'X':True},'Z',CAP,1,'count-v1')}
    return models, {'X':False,'Y':False,'Z':False}, OPTIONS, experiments


def run(data=None, **kw):
    return causal_route(*(data or fixture()),**(KW|kw))


def oracle(bits, options=OPTIONS):
    # Exhaustive maps from outcome to terminal action; independent of allocator.
    direct=max(min(o.net.values()) for o in options.values())
    policies=product(options,repeat=2)
    return max([direct]+[min(options[p[b]].net[w]-1 for w,b in zip(W,bits)) for p in policies])


class Causal(unittest.TestCase):
    def test_decision_relevance_vs_hypothesis_count(self):
        m,obs,opts,ex=fixture()
        count=discriminate(m,obs,{k:(iv,read,1) for k,(iv,read,*_) in ex.items()},1)
        self.assertEqual(count['designs'],['count'])
        baseline=max(oracle(BALANCED),3)
        out=run(); a=out['advice']
        self.assertEqual((baseline,a['choice'],a['guarantee'],a['direct']),(3,'useful',9,3))
        self.assertEqual(a['branches'],((0,(10,'finish','a')),(1,(10,'finish','b'))))
        self.assertFalse(out['execution_authorized']); self.assertFalse(out['promotion'])
        print('RELEVANCE count_design=count count_value=3 chosen=useful decision_value=9')

    def test_all_binary_partitions(self):
        cases=benefit=0
        for bits in product((0,1),repeat=6):
            m,o,a,e=fixture(bits)
            result=run((m,o,a,{'useful':e['useful']}))
            self.assertEqual(result['status'],'DEV_ADVICE')
            expected=oracle(bits)
            self.assertEqual(result['advice']['guarantee'],expected)
            benefit+=expected>3; cases+=1
        self.assertEqual(cases,64); self.assertEqual(benefit,2)
        print('ENUM',cases,'strict_benefit',benefit)

    def test_missing_world_and_model_miss(self):
        m,o,a,e=fixture()
        self.assertEqual(run((m|{'extra':m['0']},o,a,e))['status'],'UNKNOWN')
        self.assertEqual(run(expected_worlds=W[:-1])['status'],'UNKNOWN')
        self.assertEqual(run((m,{'X':True},a,e))['status'],'MODEL_MISS')
        m=m.copy(); m['0']=m['0']|{'Y':(('X',),(True,False))}
        out=run((m,o,a,e)); self.assertEqual(out['compatible'],W[1:]); self.assertEqual(out['status'],'DEV_ADVICE')
        bad=a|{'a':Option({'0':10},ZERO)}
        self.assertEqual(run((m,o,bad,e))['status'],'UNKNOWN')

    def test_budget_reserve_and_seen(self):
        for j in range(5):
            reserve=tuple(int(i==j) for i in range(5))
            out=run(reserve=reserve)['advice']; self.assertEqual((out['action'],out['guarantee']),('finish',3))
        self.assertEqual(run(left=ZERO,reserve=CAP)['status'],'BLOCK')
        out=run(seen=frozenset({'useful-v1'}))['advice']; self.assertEqual(out['guarantee'],3)
        m,o,a,e=fixture(); iv,rd,c,f,_=e['count']
        self.assertEqual(run((m,o,a,e|{'count':(iv,rd,c,f,'useful-v1')}))['status'],'UNKNOWN')
        costs={k:Option(v.net,CAP) for k,v in a.items()}
        self.assertEqual(run((m,o,costs,e),left=ZERO)['status'],'BLOCK')

    def test_stop_and_preference(self):
        self.assertEqual(run(running=False)['status'],'STOP')
        for kw in (dict(confirmed=False),dict(current=None),dict(scope_attested=False),dict(objective=None)):
            self.assertEqual(run(**kw)['status'],'UNKNOWN')
        m,o,a,e=fixture(); same={'safe':Option(dict.fromkeys(W,3),ZERO)}
        out=run((m,o,same,e))['advice']; self.assertEqual((out['action'],out['guarantee']),('finish',3))
        self.assertEqual(run((m,o,a,{'bad':({'X':True},'MISSING',CAP,1,'bad')}))['status'],'UNKNOWN')

if __name__=='__main__': unittest.main(verbosity=2)
