from dataclasses import replace
from fractions import Fraction
import unittest

from astra3.learning import validate
from astra4.curtail import Slot, design, last_acceptable, review
from astra4.stages import bonferroni, evaluate, spending
from trial_e03 import fixture, small


def errors(rows, count):
    return tuple(replace(e, baseline=False) if i<count else e for i,e in enumerate(rows))


class EarlyRejection(unittest.TestCase):
    def setUp(self):
        self.rows, self.cfg = fixture()

    def before(self, prefix, **changes):
        decision = review(**(self.cfg | changes), prefix=prefix)
        self.assertFalse(decision["complete"] or decision["promotion"]
                         or decision["execution_authorized"])
        self.assertNotIn("final", decision)
        self.assertNotIn("conditional_p", decision)
        return decision["status"]

    def test_one_inspection_only(self):
        self.assertEqual(self.before(self.rows[:64]), "CONTINUE")
        self.assertEqual(self.before(self.rows[:-1]), "CONTINUE")
        for count in (0,1,6,7,128,256):
            seq = errors(self.rows,count)
            got = review(**self.cfg, prefix=seq)
            actual = validate(self.cfg["train"],self.cfg["rule"],seq,independent=True,frozen=True)
            self.assertEqual(got["final"],actual)
            self.assertTrue(got["complete"])
            self.assertFalse(got["promotion"] or got["execution_authorized"])

    def test_no_inference_about_unseen_harm(self):
        self.assertEqual(self.before(errors(self.rows[:6],6)), "CONTINUE")
        bad = errors(self.rows,7)
        self.assertEqual(self.before(bad[:7]), "FUTILE")
        self.assertEqual(review(**self.cfg,prefix=bad)["status"], "NOT_ESTABLISHED")
        hurt = bad[:-1]+(replace(bad[-1],critical=True),)
        self.assertEqual(review(**self.cfg,prefix=hurt)["status"], "VETO")
        late = self.rows[:-1]+(replace(self.rows[-1],critical=True),)
        self.assertEqual(review(**self.cfg,prefix=late)["status"], "VETO")

    def test_mixed_denominator_and_losses(self):
        rows, cfg = fixture(59,12)
        self.assertEqual(review(**cfg,prefix=rows[:59])["status"],"CONTINUE")
        loss = rows[:59]+(replace(rows[59],method=False),)
        self.assertEqual(review(**cfg,prefix=loss)["status"],"VETO_OBSERVED")
        self.assertEqual(review(**cfg,prefix=errors(rows[:1],1))["status"],"FUTILE")
        for n in (0,1,58):
            _, cfg = fixture(n,12)
            self.assertEqual(review(**cfg,prefix=())["status"],"FUTILE")

    def test_contamination_and_regime(self):
        first = self.rows[0]
        self.assertEqual(self.before(self.rows[1:3]),"UNKNOWN")
        self.assertEqual(self.before((first,first)),"UNKNOWN")
        for override in (dict(human_hint=True), dict(exposed=True), dict(contract="other"),
                         dict(family="train"), dict(features=frozenset({"slack"}))):
            self.assertEqual(self.before((replace(first,**override),)), "UNKNOWN")
        for key in ("current","frozen","independent","prefix_attested","running"):
            self.assertEqual(self.before((),**{key:1}),"UNKNOWN")
        self.assertEqual(self.before(None, running=False), "STOP")
        self.assertEqual(self.before((),expected="stale"), "UNKNOWN")

    def test_plan_and_roster(self):
        cfg=self.cfg
        a,b,*_ = cfg["slots"]
        self.assertEqual(self.before((),slots=cfg["slots"][::-1]),"UNKNOWN")
        self.assertEqual(self.before((),rule=cfg["rule"]|dict(when=("fills",))),"UNKNOWN")
        for other in (a, Slot(b.origin,"train",b.features), replace(b,origin="0"),
                      replace(b,features=frozenset({"unseen"}))):
            with self.assertRaises(ValueError):
                design(cfg["train"],cfg["rule"],(a,other))


class ExactPlanning(unittest.TestCase):
    def test_sequences_and_cuts(self):
        self.assertEqual(small(),512)
        looks = (64,128,192,256)
        self.assertEqual(tuple(map(last_acceptable,looks)), (0,2,4,6))
        self.assertEqual(bonferroni(looks), (-1,1,3,5))
        self.assertEqual(spending(looks), (-1,1,3,6))
        self.assertEqual(spending((256,)), (6,))
        for k,n in enumerate(looks,1):
            p,_ = evaluate(looks[:k],spending(looks)[:k],Fraction(1,20),futile=False)
            self.assertLessEqual(p,Fraction(k,80))

    def test_invalid_integer_shapes(self):
        for bad in ((0,), (True,), (1,1), (64,32), (513,), [64]):
            with self.assertRaises(ValueError):
                spending(bad)
        with self.assertRaises(ValueError):
            evaluate((64,),(False,),Fraction(1,2),futile=True)
