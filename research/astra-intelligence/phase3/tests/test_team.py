from dataclasses import replace
import unittest

from astra2.evidence import Claim, reconcile
from astra2.resources import Bid, assign
from astra3.team import Evidence, choose, corroborate


def fixture(n=256):
    work={"left":("deliver-A",()),"right":("deliver-B",())}
    def pairs(one,other):
        return (Bid(one,"method1",9,(1,1,1),True),Bid(other,"method2",6,(1,1,1),True))
    return dict(work=work,bids={"left":pairs("alpha","beta"), "right":pairs("beta","alpha")},
                envelope=(9,5,8),reserve=(2,1,1),handoff=(2,1,2),capacities={"alpha":2,"beta":2},
                reviewer=("review","verify",(1,1,1)),
                lineage={k:frozenset({k}) for k in ("alpha","beta","review")},
                evidence=Evidence(tuple((str(i),"split",0.1,0.7,0.1,False) for i in range(n)),
                                  "new","split",0.02,0.05,True,True),
                running=True,current=True)


def raw(a):
    return assign(**{k:v for k,v in a.items() if k not in ("evidence","lineage","running","current")})


class Team(unittest.TestCase):
    def test_strongest_solo_joint_and_review_charges(self):
        a=fixture()
        out=choose(**a)
        self.assertEqual(out["status"],"CONSIDER_TEAM")
        self.assertEqual((out["quality"],out["solo_upper"]),((9,9),(9,9)))
        self.assertEqual(out["total"],(5,4,5))
        self.assertFalse(out["execution_authorized"])
        self.assertEqual(choose(**(a|dict(handoff=(6,1,1))))["status"],"KEEP_SOLO")
        self.assertEqual(choose(**(a|dict(envelope=(9,4,8))))["status"],"KEEP_SOLO")

    def test_new_names_do_not_supply_independence(self):
        a=fixture()
        a["lineage"]["review"]=a["lineage"]["alpha"]
        self.assertTrue(any(x[-1] for x in raw(a)["options"]))
        self.assertEqual(choose(**a)["status"],"KEEP_SOLO")
        a=fixture()
        a["lineage"]["alpha"]=a["lineage"]["beta"]
        self.assertEqual(choose(**a)["status"],"RECONCILE_ORIGINS")

    def test_calibration_inconclusive_adverse_or_unfrozen(self):
        self.assertEqual(choose(**fixture(3))["status"],"KEEP_SOLO")
        a=fixture()
        e=a["evidence"]
        rows=e.rows[:-1]+(("last","split",1,1,0,True),)
        for kw in (dict(frozen=False),dict(rows=rows),dict(stratum="unseen"),dict(independent=False)):
            self.assertEqual(choose(**(a|dict(evidence=replace(e,**kw))))["status"],"KEEP_SOLO")
        self.assertEqual(choose(**(a|dict(evidence=replace(e,target="1"))))["status"],"UNKNOWN")

    def test_dependent_deliverables_and_capacity(self):
        a=fixture()
        a["work"]["right"]=("deliver-B",("left",))
        self.assertEqual(choose(**a)["status"],"KEEP_SOLO")
        a["work"]["right"]=("deliver-A",())
        self.assertEqual(choose(**a)["status"],"UNKNOWN")
        self.assertEqual(choose(**(fixture()|dict(capacities={"alpha":1,"beta":1})))["status"],
                         "NO_SOLO_COMPARISON")

    def test_two_independent_witnesses_despite_bridge(self):
        key="amount EUR net 2026"
        claims=tuple(Claim(key,"7",k,"v",True,8,k) for k in "abc")
        versions=dict.fromkeys("abc","v")
        roots={"a":frozenset("x"),"b":frozenset("xy"),"c":frozenset("y")}
        def combine(rows,minimum=2,now=1):
            return corroborate(key,rows,versions,now=now,minimum=minimum,roots=roots,
                               verified=frozenset("abc"))
        self.assertEqual(reconcile(key,claims,versions,1,3)["status"],"SUPPORTED")
        self.assertEqual(combine(claims,3)["status"],"SHARED_ORIGIN")
        self.assertEqual(combine(claims)["witness"],("a","c"))
        self.assertEqual(combine(claims[:2])["status"],"SHARED_ORIGIN")
        self.assertEqual(combine(claims[:2]+(replace(claims[-1],value="8"),))["status"],"CONFLICT")
        self.assertEqual(combine(claims,now=8)["status"],"INSUFFICIENT")
