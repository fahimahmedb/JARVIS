import unittest

from astra3.value import best_value


def solve(pairs,budget,**overrides):
    rows={chr(65+i):(cost,score,(),True,True,False) for i,(cost,score) in enumerate(pairs)}
    opts=dict(confirmed=True,current=True,running=True,cell_limit=100)
    return best_value(rows,budget,**(opts|overrides))


class Exact(unittest.TestCase):
    def test_capacity_is_not_reusable(self):
        for budget in (9,10,11):
            a=solve([(2,10),(9,2)],budget)
            self.assertEqual(a["value"],12 if budget==11 else 10)
            self.assertEqual(len(set(a["plan"])),len(a["plan"]))

    def test_huge_nondivisible_budget_and_fallback(self):
        a=solve([(300000000,3),(400000000,5),(1000000000,8)],999999999)
        self.assertEqual((a["method"],a["value"]),("capacity",8))
        b=solve([(500000001,5),(500000002,6)],1000000000)
        self.assertEqual((b["method"],b["value"]),("general",6))

    def test_empty_eligible_and_unsupported(self):
        self.assertEqual(solve([(10,3)],0)["value"],0)
        self.assertEqual(solve([(10,0)],0)["status"],"UNKNOWN")
        self.assertEqual(solve([(1,3)],1,cell_limit=True)["status"],"UNKNOWN")
        self.assertEqual(solve([(1,3)],1,running=False)["status"],"STOP")
        self.assertEqual(solve([(1,3)],1,confirmed=None)["status"],"UNKNOWN")

    def test_exact_value_not_a_joint_planner(self):
        rows={"A":(1,2,(),True,True,False),"B":(1,7,("A",),True,True,False)}
        out=best_value(rows,1,current=True,confirmed=True,running=True,cell_limit=10)
        self.assertEqual(out["status"],"UNKNOWN")
        self.assertFalse(out["execution_authorized"])
