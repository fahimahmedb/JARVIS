from dataclasses import replace
import unittest
from chronology_trial import series
from astra3.chronology import challenge, seal_panel


class Chronology(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.panels={k:series(k) for k in (731,732)}
        cls.pins={k:seal_panel(v) for k,v in cls.panels.items()}

    def review(self,rows,*,repin=True,independent=True):
        expected=self.pins|({731:seal_panel(rows)} if repin else {})
        return challenge(self.panels|{731:rows},expected,independent=independent,locked=True)

    def test_controlled_family_not_independent_seeds(self):
        full=self.review(self.panels[731])
        self.assertEqual(len(full["adjusted"]),12)
        for k,r in full["panels"].items():
            self.assertEqual(r["chosen"],"same")
            stable,shift=(r["rules"]["same"][w] for w in ("stable","break"))
            self.assertGreater(stable["net"],0)
            self.assertLess(shift["net"],0)
            self.assertEqual(stable["parents"],32)
            self.assertEqual((stable["n"],stable["gross"]-stable["net"]),(64,128))
        self.assertIsNone(self.review(self.panels[731],independent=False)["adjusted"])

    def test_missing_repeated_wrong_parent(self):
        rows=self.panels[731]
        for x in (rows[:-2],(rows[1],)+rows[1:],(replace(rows[0],parent="copy"),)+rows[1:]):
            self.assertEqual(self.review(x)["status"],"INVALID_OR_INCOMPLETE")

    def test_invalid_even_if_inputs_rehashed(self):
        rows=self.panels[731]
        for change in (dict(fee=0),dict(slip=True),dict(published=3),dict(universe_asof=4),
                       dict(decision=5),dict(known=7),dict(sign=True)):
            x=(replace(rows[0],**change),)+rows[1:]
            self.assertEqual(self.review(x)["status"],"INVALID_OR_INCOMPLETE",change)
        overlap=tuple(replace(x,known=11) for x in rows[:2])+rows[2:]
        self.assertEqual(self.review(overlap)["status"],"INVALID_OR_INCOMPLETE")

    def test_post_selection_plan_drift(self):
        rows=self.panels[731]
        mutated=rows[:-1]+(replace(rows[-1],gross=500),)
        self.assertEqual(self.review(mutated,repin=False)["status"],"INVALID_OR_INCOMPLETE")
        self.assertEqual(challenge(self.panels,self.pins,independent=True,locked=False)["status"],"UNKNOWN")
