from dataclasses import replace
from fractions import Fraction as F
from itertools import combinations
from math import comb
import unittest

from astra4.strata import allocate, draw, report, _unrank
from trial_strata import cfg, exhaustive, population


class Strata(unittest.TestCase):
    def setUp(self):
        self.groups = population({"A":5,"B":4},None)
        self.controls = cfg(6)
        self.plan = allocate(self.groups,**self.controls)["design"]
        self.inputs = dict(self.controls,expected=self.plan.pin)
        self.ranks = dict(A=0,B=0)
        self.panel = draw(self.groups,self.ranks,**self.inputs)

    def test_strict_order_and_census(self):
        g = population({"one":1,"two":2},None)
        c = cfg(10)
        plan = allocate(g,**c)["design"]
        panel = draw(g,dict(one=0,two=0),expected=plan.pin,**c)
        self.assertEqual((plan.cost, plan.variance), ((3,)*5, 0))
        values = {u: 1 for k,ids in panel["chosen"] for u in ids}
        out = report(g,dict(one=0,two=0),values,expected_draw=panel["draw_pin"],
                     expected=plan.pin,**c)
        self.assertEqual((out["weighted"],out["estimated_variance"]),(1,0))
        self.assertIsNone(out["by_origin"]["one"]["distinct_pair"])
        self.assertFalse(out["promotion"] or out["execution_authorized"]
                         or out["probability_source_attested"])

    def test_sampling_without_replacement(self):
        for size in range(1,9):
            ids = tuple(range(size))
            for n in range(1,size+1):
                self.assertEqual([_unrank(ids,n,r) for r in range(comb(size,n))],
                                 list(combinations(ids,n)))
        self.assertEqual(exhaustive()["variance"], "4/243")

    def test_tied_occurrences_are_not_tied_groups(self):
        seen = population(dict(A=5,B=6,C=6,D=2),dict(A=3,B=0,C=2,D=1))
        self.assertFalse(allocate(seen,**cfg(18))["design"].cutoff_tie)
        distinct = population(dict(A=4,B=4),dict(A=0,B=0))
        self.assertTrue(allocate(distinct,**cfg(5))["design"].cutoff_tie)

    def test_input_order_is_irrelevant(self):
        backwards = {k:replace(g,roster=g.roster[::-1]) for k,g in reversed(list(self.groups.items()))}
        self.assertEqual(draw(backwards,self.ranks,**self.inputs), self.panel)
        for rank in (True,-1,1000):
            self.assertEqual(draw(backwards,dict(A=rank,B=0),**self.inputs)["status"],"UNKNOWN")

    def test_no_invented_target_or_allocation(self):
        for change in (dict(weight=0.5),dict(variance=F(5)),dict(minimum=True),
                       dict(roster=("bad",)*5),dict(roster=self.groups["B"].roster)):
            invalid = dict(self.groups,A=replace(self.groups["A"],**change))
            self.assertEqual(allocate(invalid,**self.controls)["status"],"UNKNOWN")
        self.assertEqual(allocate(self.groups,**cfg(3))["status"],"BLOCK")
        controls = dict(self.controls,unit=(0,0,0,0,2),reserve=(0,0,0,0,1))
        self.assertEqual(allocate(self.groups,**controls)["status"],"BLOCK")
        controls.update(unit=(0,0,0,0,1))
        self.assertEqual(allocate(self.groups,**controls)["design"].cost[-1],5)
        self.assertEqual(draw(self.groups,self.ranks,expected=self.plan.pin,**controls)["status"],"UNKNOWN")
        self.assertEqual(allocate(None,**dict(self.controls,running=False))["status"],"STOP")

    def test_outcome_or_design_mismatch(self):
        pin = self.panel["draw_pin"]
        values = {k:0 for _,ids in self.panel["chosen"] for k in ids}
        for data in ({}, dict(values,extra=0),dict(values,A0000=True)):
            self.assertEqual(report(self.groups,self.ranks,data,expected_draw=pin,
                                    **self.inputs)["status"],"UNKNOWN")
        self.assertEqual(report(self.groups,self.ranks,values,expected_draw="other",
                                **self.inputs)["status"],"UNKNOWN")
