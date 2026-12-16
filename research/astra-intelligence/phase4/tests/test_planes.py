import json
import unittest

import lab
from astra4.planes import _at_most, _columns, _extreme
from fast_portfolio import patch,variant
from pressure import profiles
from trial_planes import independent


class PlaneTests(unittest.TestCase):
    def compare(self, problem):
        answers=[variant(k).strategy.portfolio(**problem) for k in ("original","ranked","always","hybrid")]
        self.assertEqual(len({json.dumps(x) for x in answers}),1)
        return answers[0]

    def test_patch_generation(self):
        self.assertEqual((lab.ROOT/"patches/portfolio.patch").read_bytes(),patch().encode())

    def test_many_equal_orders(self):
        cfg=next(iter(profiles()))[1]
        answer=self.compare(cfg)
        self.assertEqual(answer["tied_subsets"],3432)
        self.assertEqual(answer["plan"],tuple("ABCDEFG"))

    def test_first_discovered_predecessor_and_deadline(self):
        rows={k:(1,1,(),True,True,False) for k in "ABCD"}
        cfg=dict(rows=rows,budget=4,version="test")
        self.assertEqual(self.compare(cfg)["plan"],tuple("ABCD"))
        cfg["due"]={"D":1,"C":2}
        ans=self.compare(cfg)
        independent(cfg,ans)
        self.assertEqual(ans["plan"],tuple("DCAB"))

    def test_done_negative_precondition_and_joint_gain(self):
        rows={"A":(8,50,(),True,True,True),
              "B":(1,-8,("A",),True,True,False),
              "C":(1,3,("B",),True,True,False),
              "D":(1,6,(),False,True,False)}
        cfg=dict(rows=rows,budget=4,reserve=2,version="frozen",due={"C":8},start=6,
                 benefits=((("A",),88),(("A","B","C"),10),(("C",),-1)))
        ans=self.compare(cfg)
        self.assertEqual((ans["plan"],ans["value"],ans["force_cost"]["D"]),(("B","C"),4,None))
        independent(cfg,ans)
        self.assertEqual(self.compare(dict(cfg,required=("D",)))["status"],"INFEASIBLE")

    def test_low_level_signed_addition(self):
        universe=(1<<8)-1
        terms=[(0b11010011,2**35),(0b11110000,-2**40),(0b01001110,-7),(255,2)]
        base,columns=_columns(terms,universe)
        values=[sum(v for m,v in terms if m>>x & 1) for x in range(8)]
        for threshold in values+[base-1,base,2**50]:
            mask=_at_most(columns,threshold-base,universe)
            self.assertEqual(mask,sum(1<<j for j,v in enumerate(values) if v<=threshold))
        for mode,fn in ((True,max),(False,min)):
            best,mask=_extreme(columns,universe,mode)
            self.assertEqual(base+best,fn(values))
            self.assertEqual(mask,sum(1<<i for i,v in enumerate(values) if v==fn(values)))

    def test_guard_before_reduction(self):
        for mode in ("original","always","hybrid"):
            fn=variant(mode).strategy.portfolio
            for cfg in (dict(budget=True),dict(required=("Z",)),dict(due={"A":True})):
                with self.assertRaises(ValueError):
                    fn(**(next(iter(profiles()))[1] | cfg))
