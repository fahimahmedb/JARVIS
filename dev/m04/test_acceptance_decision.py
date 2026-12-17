import unittest

from dev.m04.acceptance_decision import AcceptanceDecision
from dev.m04.evidence_synthesis_fixture import exact_inputs
from jarvis.core import Refusal, canonical


def propose(offers):
    refs=[r["ref"] for r in offers if r["critique"] and
          (r["usage_date"]!="POSITIF_CONSIGNE" or r["tests_archives"] in
           ("IDENTITE_CONTRADICTOIRE","RESULTATS_CONTRADICTOIRES","ECHEC_CONSIGNE"))]
    return {"critique_reste":len(refs),"priorites":refs}


def encoded(x):
    return canonical(x).encode()


class DecisionProof(unittest.TestCase):
    def test_change_in_source_changes_decision_references(self):
        for variant,count in ((None,4),("required_pass",3)):
            case=AcceptanceDecision(*exact_inputs(variant))
            candidate=propose(case.observe())
            brief=case.publish(encoded(candidate))
            self.assertEqual(brief["blocages_documentaires_critiques"],count)
            for ref in candidate["priorites"]:
                self.assertNotIn(ref,canonical(brief))

    def test_unobserved_or_stale_count_does_not_publish(self):
        variant=AcceptanceDecision(*exact_inputs("required_pass"))
        with self.assertRaises(Refusal):
            variant.publish(encoded({"critique_reste":0,"priorites":[]}))
        candidate=propose(variant.observe())
        with self.assertRaises(Refusal):
            variant.publish(encoded({**candidate,"critique_reste":4}))

    def test_same_document_another_view_cannot_borrow_tokens(self):
        first=AcceptanceDecision(*exact_inputs())
        second=AcceptanceDecision(*exact_inputs())
        old=propose(first.observe())
        second.observe()
        with self.assertRaises(Refusal):
            second.publish(encoded(old))

    def test_closed_view_and_second_read_refuse(self):
        case=AcceptanceDecision(*exact_inputs())
        case.observe()
        with self.assertRaises(Refusal):
            case.observe()
        case.close()
        with self.assertRaises(Refusal):
            case.observe()
