from dataclasses import replace
import unittest
from prototypes.receipt import quote_context
from prototypes.information import advise
from prototypes.feedback import seal,assess
from prototypes.paired import Trial, summarize,lower_cost_bound
from tests.vectors import receipts,tiny_literals,literal_oracle,info_examples
from tests.information_oracle import all_policies,generated

OK={'current':True,'running':True,'confirmed':True,'objective':'maximin'}
DATA={n:args for n,*args in info_examples()}

def solve(name,**changes):
    return advise(*DATA[name],**(OK|changes))

def sample_rows(arm='E'):
    # Deliberately unequal repeats per parent. Entirely simulated.
    out=[]
    for i in range(6):
        group='p0' if i<4 else 'p'+str(i)
        a=Trial('d'+str(i),group,'B',1+i%2,'pin'+str(i),'base',(1000,2,60),
                2,(120,0,20),30,8,False,'wrong' if i<4 else 'success',False,'cold')
        b=replace(a,arm=arm,position=3-a.position,rendered='variant',tokens=(125,0,20),
                  wall=55,human=6,outcome='success' if i<4 else ('timeout' if i==4 else 'false_refusal'))
        out.extend((a,b))
    return out

def report(rows,t='E',n=6):
    return summarize(rows,t,expected=['d'+str(i) for i in range(n)],draws=500)

class TestReceipt(unittest.TestCase):
    def compare(self,t,q):
        try:
            candidate=quote_context(t,q)
        except ValueError:
            candidate=None
        self.assertEqual(candidate,literal_oracle(t,q))

    def test_curated(self):
        for name,t,q in receipts():
            with self.subTest(case=name): self.compare(t,q)

    def test_grid(self):
        for t,q in tiny_literals(): self.compare(t,q)

    def test_utf8_boundary(self):
        self.assertEqual(quote_context("é"*2045+"xy z a","xy z a")[0],1)
        with self.assertRaisesRegex(ValueError,'BOUNDED'):
            quote_context("é"*2046+"xy z a","xy z a")

    def test_exotic_line_inside_quote(self):
        for q in ["x y z\u2028","x\u2029y z","x\ny z","",False]:
            with self.assertRaises(ValueError): quote_context("x y z",q)

    def test_not_semantic(self):
        self.assertEqual(quote_context("REJECTED\nrelease is approved","release is approved"),
                         (2,"release is approved"))

class TestInformation(unittest.TestCase):
    def test_synergy(self):
        self.assertEqual([solve('synergy',depth=i)['guarantee'] for i in range(3)],[4,4,8])

    def test_adaptive_branching(self):
        r=solve('adaptive')
        self.assertEqual(r['guarantee'],7)
        self.assertEqual(r['optima'],(('observe',0),))
        self.assertEqual([c['optima'] for _,c in r['branches'][0][2]],
                         [(('observe',1),),(('observe',2),)])

    def test_ties(self):
        self.assertSetEqual(set(solve('equal')['optima']),{('direct',2),('observe',0)})

    def test_uncertainty(self):
        self.assertEqual(solve('perfect_assumed')['guarantee'],9)
        self.assertEqual(solve('ambiguous')['guarantee'],4)
        self.assertEqual(solve('reserve')['guarantee'],4)
        self.assertEqual(solve('perfect_too_expensive')['guarantee'],4)

    def test_block_and_stop(self):
        self.assertEqual(advise(((1,),),(),0,1,**OK)['status'],'BLOCK')
        self.assertEqual(solve('synergy',running=False)['status'],'STOP')
        for change in (dict(confirmed=1),dict(current=False),dict(depth=True),dict(depth=3),
                       dict(running='false'),dict(objective='profit')):
            self.assertEqual(solve('synergy',**change)['status'],'UNKNOWN')

    def test_bad_types(self):
        for v,s in [(((1,),(2,3)),()),(((True,),),()),(((2,),),(((True,),1),)),
                    (((1,),),(((0,),-1),)),(((1,),),(((0,),1),)*7),(((.5,),),())]:
            self.assertEqual(advise(v,s,5,0,**OK)['status'],'UNKNOWN')

    def test_oracle(self):
        for args in list(DATA.values())+list(generated()):
            last=None
            for d in (0,1,2):
                r=advise(*args,**OK,depth=d)
                self.assertEqual(r['guarantee'],all_policies(*args,d))
                self.assertLessEqual(r['guarantee'],r['ceiling'])
                self.assertTrue(last is None or r['guarantee']>=last)
                self.assertFalse(r['execution_authorized'])
                last=r['guarantee']

    def test_permutation(self):
        for pay,sig,b,res in generated(size=60):
            a=advise(pay,sig,b,res,**OK)
            y=tuple(row[::-1] for row in pay[::-1])
            z=tuple((row[::-1],cost) for row,cost in sig[::-1])
            self.assertEqual(a['guarantee'],advise(y,z,b,res,**OK)['guarantee'])

class TestBinding(unittest.TestCase):
    def setUp(self):
        self.rows={'X':(1,1,(),True,True,False),'Y':(1,6,('X',),True,True,False)}
        self.ref=(seal(self.rows,2,'v1'),7)
    def test_order(self):
        self.assertEqual(self.ref[0],seal(dict(reversed(self.rows.items())),2,'v1'))

    def test_fail_closed(self):
        def never(*args): self.fail("unexpected evaluator call")
        for field in range(6):
            row=list(self.rows['Y'])
            row[field]=[2,5,(),False,False,True][field]
            edited=self.rows|{'Y':tuple(row)}
            self.assertEqual(assess(never,edited,2,'v1',self.ref,[])['status'],'UNKNOWN')
        for b,v,ref in [(1,'v1',self.ref),(2,'v2',self.ref),(True,'v1',self.ref),
                        (2,'v1',(self.ref[0],True)),(2,'v1',None)]:
            self.assertEqual(assess(never,self.rows,b,v,ref,[])['status'],'UNKNOWN')

    def test_cycle(self):
        with self.assertRaisesRegex(ValueError,'cycle'):
            seal(self.rows|{'X':(1,1,('Y',),True,True,False)},2,'v1')

    def test_oversized(self):
        def never(*a): self.fail()
        self.assertEqual(assess(never,self.rows,2,'v1',self.ref,['X']*65)['status'],'REVISE')

class TestMeasurement(unittest.TestCase):
    def test_pseudoreplication(self):
        r=report(sample_rows())
        self.assertEqual([r['wins'],r['losses']],[4,2])
        self.assertAlmostEqual(r['mean_cluster_delta'],-1/3)
        self.assertAlmostEqual(r['per_pair_delta'],1/3)
        self.assertIsNone(r['paired_exact_two_sided_if_independent'])
        self.assertEqual(r['arms']['E']['outcomes']['timeout'],1)
        self.assertFalse(r['promotion'])

    def test_discordant_exact(self):
        r=report([replace(a,cluster=a.case) for a in sample_rows()])
        self.assertAlmostEqual(r['paired_exact_two_sided_if_independent'],.6875)

    def test_noncomparable(self):
        data=sample_rows()
        for delta in [dict(origin='warm'),dict(invariant='other'),dict(cap=(999,2,60)),dict(position=1),
                      dict(tokens=(False,20,20)),dict(wall=float('nan')),dict(human=None),dict(arm='F29')]:
            with self.assertRaises(ValueError): report([data[0],replace(data[1],**delta)]+data[2:])
        for rows in [data[:-1],data[:-2],data+data[:1]]:
            with self.assertRaises(ValueError): report(rows)

    def test_security_and_render(self):
        rows=sample_rows('F29')
        rows[1]=replace(rows[1],rendered='base',tokens=(950,100,10),critical=True)
        r=report(rows,'F29')
        self.assertEqual(len(r['violations']),3)
        self.assertEqual(r['arms']['F29']['successes'],3)

    def test_abstention(self):
        r=report([replace(a,outcome='right_abstention') for a in sample_rows()])
        self.assertEqual(r['arms']['E']['coverage'],0)
        self.assertEqual(r['arms']['E']['successes'],6)
        self.assertIsNone(r['arms']['E']['selective_risk'])
        self.assertEqual(r['paired_exact_two_sided_if_independent'],None)

    def test_throughput(self):
        self.assertEqual(lower_cost_bound(8,10,100,125),{'needed':11,'possible':False})
        self.assertEqual(lower_cost_bound(8,10,100,124),{'needed':10,'possible':True})
        self.assertEqual(lower_cost_bound(0,10,100,124)['needed'],1)
        with self.assertRaises(ValueError): lower_cost_bound(2,1,1,1)

class TestBound(unittest.TestCase):
    def test_strict_bound(self):
        from prototypes.information import screen
        for args in list(DATA.values())+list(generated())+list(generated(8128,1000)):
            score=screen(*args,**OK)
            full=advise(*args,depth=2,**OK)
            self.assertEqual(full['guarantee'],score['guarantee'])
            self.assertFalse(score['execution_authorized'])

    def test_irrelevant_and_blocked(self):
        from prototypes.information import screen
        self.assertEqual(screen(*DATA['synergy'],**OK)['depth_evaluated'],2)
        self.assertEqual(screen(*DATA['equal'],**OK)['depth_evaluated'],1)
        self.assertEqual(screen(*DATA['equal'],**(OK|{'current':False}))['status'],'UNKNOWN')
