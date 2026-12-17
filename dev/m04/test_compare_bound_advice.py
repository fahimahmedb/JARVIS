import unittest

from dev.m04.compare_bound_advice import compare_companions
from dev.m04 import test_bound_tool_advice as support
from jarvis.core import Refusal,canonical


class ChangeSinceLastVerifiedAdvice(unittest.TestCase):
    def built(self,mode):
        # Reuse the runner which really reads a physical Git repository.
        case=support.JustificationFromTheSameRead()
        self.addCleanup(case.doCleanups)
        return case.bundle(mode)

    def test_duplicates_do_not_create_change_even_if_citation_coordinate_moves(self):
        before,a=self.built("nominal")
        after,b=self.built("copy")
        v=compare_companions(before,after,previous_authority=a,current_authority=b)
        self.assertFalse(v["changement"])
        self.assertEqual(v["changements_outils"],[])

    def test_new_conflict_identifies_the_exact_changed_tool_and_no_others(self):
        before,a=self.built("nominal")
        after,b=self.built("contradiction")
        v=compare_companions(before,after,previous_authority=a,current_authority=b)
        self.assertTrue(v["changement"])
        self.assertEqual(v["decision_apres"],"ABSTENTION_SUR_PREUVES_CONTRADICTOIRES")
        self.assertEqual(v["changements_outils"],[dict(outil="git.source",etapes=[
            dict(etape="test",avant="POSITIF_CONSIGNE",apres="RESULTATS_CONTRADICTOIRES",
                 reperes_actuels=[{"source":"E04","ligne":1},{"source":"E03","ligne":2}])])])
        for private in (before["receipt_sha256"],after["observation_sha256"],"task_id","lease_id","github.com"):
            self.assertNotIn(private,canonical(v))

    def test_cannot_compare_against_a_revoked_previous_view(self):
        before,a=self.built("nominal")
        after,b=self.built("contradiction")
        with self.assertRaises(Refusal):
            compare_companions(before,after,previous_authority={**a,"may_release":lambda:False},current_authority=b)
