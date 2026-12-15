from dataclasses import replace
from fractions import Fraction
import unittest

from astra2.evidence import Episode
from astra3.learning import (
    CONTRACT, learn, validate, tail, exact_value, estimate, statement, recall,
)


def episode(i, group="s", **opts):
    record=Episode(str(i),group,CONTRACT,frozenset({"slack"}),False,True,False,False,False)
    return replace(record,**opts)


def train_set():
    return (episode(1),episode(2),episode(3,baseline=True,features=frozenset()),
            episode(4,baseline=True,features=frozenset()))


class Transfer(unittest.TestCase):
    def test_instruction_and_seen_answer_are_not_experience(self):
        for flag in ("human_hint","exposed","critical"):
            data=(episode(1,**{flag:True}),)+train_set()[1:]
            self.assertEqual(learn(data)["status"],"NO_RULE")
        self.assertEqual(learn(train_set())["when"],("slack",))

    def test_critical_transfers_revoke_and_no_p_hacking(self):
        rows=train_set()
        locked=learn(rows)
        held=(episode(5,"new",critical=True),)
        v=validate(rows,locked,held,independent=True,frozen=True)
        self.assertEqual(v["status"],"VETO")
        self.assertIsNone(v["conditional_p"])
        for bad in (episode(1,"new"),episode(7),episode(6,"new",exposed=True)):
            with self.assertRaises(ValueError):
                validate(rows,locked,(bad,),independent=True,frozen=True)
        with self.assertRaises(ValueError):
            validate(rows,locked|{"when":("fills",)},held,independent=True,frozen=True)

    def test_tail_exact(self):
        self.assertEqual(tail(3,1,Fraction(1,2)),Fraction(1,2))
        self.assertEqual(tail(3,3,Fraction(1,2)),1)
        self.assertGreater(tail(58,0,Fraction(1,20)),Fraction(1,20))
        self.assertLess(tail(59,0,Fraction(1,20)),Fraction(1,20))

    def test_no_context_shift_authority(self):
        rule=learn(train_set())
        location=("test","commit","file","blob")
        proof=dict(project="test",commit="commit",path="file",blob="blob",
                   authority_granted=False,claim_status="UNKNOWN",controller_coverage="COMPLETE_VERIFIED",
                   context=statement(rule))
        sequence=iter([True,False])
        out=recall(rule,expected=location,receipt=proof,current=lambda loc:next(sequence))
        self.assertEqual(out["status"],"UNCONFIRMED")
        self.assertFalse(out["promotion"])

    def test_agree_on_wrong_solution(self):
        rows={"A":(6,12,(),True,True,False),"B":(5,9,(),True,True,False),
              "C":(5,9,(),True,True,False)}
        greedy=estimate(rows,10)
        self.assertIn("equal",greedy["features"])
        self.assertEqual(greedy["value"],12)
        opts=dict(current=True,confirmed=True,running=True)
        out=exact_value(rows,10,**opts)
        self.assertEqual(out["value"],18)
        self.assertFalse(out["certificate"])
        self.assertEqual(exact_value(rows,16,**opts)["value"],30)
        for row in [(1,2,("A",),True,True,False),(1,2,(),False,True,False),(1,-1,(),True,True,False)]:
            self.assertEqual(exact_value(rows|{"B":row},10,**opts)["status"],"UNKNOWN")
