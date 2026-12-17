"""Unit controls of the L06 direct decision. No provider, Git, Oracle or queue."""
from copy import deepcopy
import unittest

from dev.m02.l06_tool_judgment import direct_judgment, RECONCILE, VERIFY
from jarvis.core import Refusal

INTENT = "L06_NEXT_STEP_FROM_VERIFIED_PROOFS"


def view():
    tools=["git.manifest","git.source","python.syntax","task.verify","project.status"]
    return dict(perimetre="FIXTURE_SYNTHETIQUE_DEV",decision="USAGE_REEL_NON_ETABLI",
                outils=[dict(outil=t,test=dict(etat="POSITIF_CONSIGNE",
                    sources=[dict(source="E03",ligne=i+1)]),usage=dict(etat="NON_ETABLI"))
                    for i,t in enumerate(tools)])


def contrary(v, index=1):
    v["decision"]="ABSTENTION_SUR_PREUVES_CONTRADICTOIRES"
    v["outils"][index]["test"]=dict(etat="RESULTATS_CONTRADICTOIRES",
        sources=[dict(source="E04",ligne=1),*v["outils"][index]["test"]["sources"]])
    return v


class DirectControls(unittest.TestCase):
    def test_exact_verified_action_keeps_citations_without_a_model(self):
        for v,action,n in ((view(),VERIFY,1),(contrary(view()),RECONCILE,2)):
            out=direct_judgment(v,lambda:True,intent=INTENT)
            self.assertEqual((out["decision_route"],out["public_action"],out["wire_calls"]),
                             ("VERIFIED_RULE_NO_MODEL",action,0))
            self.assertEqual(len(out["synthetic_reviewed_evidence"]),n)
            self.assertFalse(out["inferred_live_usage"] or out["new_execution_authority"])

    def test_open_question_is_not_silently_run(self):
        out=direct_judgment(view(),lambda:True,intent="OPEN_ANALYSIS")
        self.assertEqual((out["decision_route"],out["public_action"],out["wire_calls"]),
                         ("UNSUPPORTED_INTENT",None,0))

    def test_unclear_fact_or_additional_conflict_cannot_get_an_automatic_answer(self):
        missing=contrary(view())
        missing["outils"][1]["test"]["sources"].clear()
        multi=contrary(contrary(view()),index=0)
        for v in (missing,multi,contrary(view(),index=2)):
            out=direct_judgment(v,lambda:True,intent=INTENT)
            self.assertEqual((out["decision_route"],out["public_action"]),("RULE_NOT_DETERMINATE",None))

    def test_wrong_expected_decision_does_not_get_overridden_by_local_rule(self):
        v=contrary(view())
        v["decision"]="USAGE_REEL_NON_ETABLI"
        with self.assertRaisesRegex(Refusal,"L06_DIRECT_CONFLICT_OR_STOPPED"):
            direct_judgment(v,lambda:True,intent=INTENT)

    def test_stop_before_and_at_the_final_gate(self):
        with self.assertRaisesRegex(Refusal,"L06_DIRECT_SCOPE_STOPPED"):
            direct_judgment(view(),lambda:False,intent=INTENT)
        flags=iter((True,False))
        with self.assertRaisesRegex(Refusal,"L06_DIRECT_CONFLICT_OR_STOPPED"):
            direct_judgment(view(),lambda:next(flags),intent=INTENT)

    def test_scope_and_current_usage_claim_stay_distinct(self):
        v=deepcopy(view())
        v["outils"][1]["usage"]["etat"]="POSITIF_CONSIGNE"
        self.assertIsNone(direct_judgment(v,lambda:True,intent=INTENT)["public_action"])
        v["perimetre"]="PRODUCTION"
        with self.assertRaisesRegex(Refusal,"L06_NOT_FIVE_PINNED_TOOLS"):
            direct_judgment(v,lambda:True,intent=INTENT)
