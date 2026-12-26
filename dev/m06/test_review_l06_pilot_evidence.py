"""Pure M06 tests. Pins below are constructed sentinels, never real evidence."""
from copy import deepcopy
from hashlib import sha256
import unittest
from review_l06_pilot_evidence import COMMON,RUN,review

def h(s):
    return sha256(s.encode()).hexdigest()

def nominal():
    b={k:h(k) for k in COMMON}
    x={**b,"receipt":h("receipt"),"generation":1,"attempt":1}
    d={"decision":h("decision"),"decision_kind":"ADVICE"}
    decision={**x,**d,"facts":h("facts"),"output":h("output"),"evidence":h("decision_witness"),
              "verified_current_question_and_facts":True}
    return {"target":"PRIVATE_IPHONE","stages":{
      "admission":{**b,"evidence":h("admission_witness"),"source_scope_and_signature_checked":True,
                   "authority_current_at_admission":True},
      "execution":{**x,"evidence":h("execution_witness"),"loaded_build_and_source_observed":True,
                   "producer_exit_precedes_worker":True,"signed_reader_verified_same_persisted_receipt":True,
                   "leases":1,"attempts":1,"documents":7,"queries":19},
      "decision":decision,
      "delivery":{**x,**d,"evidence":h("delivery_witness"),"recipient_authenticated":True,
                   "same_receipt_rendered":True,"logical_deliveries":1,
                   "channel":"PHYSICAL_IPHONE_PRIVATE","physical_safari_observed":True,
                   "inside_authorized_window":True},
      "withdrawal":{**x,**d,"evidence":h("withdrawal_witness"),"revocation_or_expiry_observed":True,
                    "fresh_non_cached_access_withheld":True,"no_duplicate_release":True}
    },"independent_score":{**x,**{k:decision[k] for k in ("output","facts","decision_kind")},
             "score_protocol":h("protocol"),"capture":h("capture"),"oracle_commitment":h("oracle"),
             "reviewed_by_independent_evaluator":True,"protocol_and_oracle_frozen":True,
             "first_output_frozen_before_opening":True,"outcome":"SUPPORTED_ADVICE"}}

class Evidence(unittest.TestCase):
    def assert_block(self, fixture, stage, note):
        out=review(fixture)
        self.assertEqual(out["path"],"NOT_DEMONSTRATED")
        self.assertEqual(out["first_gap"],(stage,note))

    def test_complete_shape_is_not_an_attestation(self):
        r=review(nominal())
        self.assertEqual(r["path"],"WITNESSES_JOIN_FOR_REVIEW")
        self.assertEqual(r["judgement"],"SUPPORTED_ADVICE")
        self.assertTrue(r["not_an_attestation"])
        self.assertFalse(r["authority_granted"])

    def test_same_receipt_different_activation(self):
        j=nominal()
        j["stages"]["delivery"]["activation"]=h("other_store_activation")
        self.assert_block(j,"delivery","NO_SHARED_ACTIVATION_SUBJECT_OR_VERSION")

    def test_other_question_source_build_or_original_subject(self):
        for k in ("question","source_manifest","build","task","recipient","audience","attempt"):
            with self.subTest(field=k):
                j=nominal()
                j["stages"]["delivery"][k]=2 if k=="attempt" else h("other_"+k)
                self.assert_block(j,"delivery","NO_SHARED_ACTIVATION_SUBJECT_OR_VERSION")

    def test_old_advice_with_same_receipt_and_subject(self):
        j=nominal()
        j["stages"]["delivery"]["decision"]=h("old_advice_hash")
        self.assert_block(j,"delivery","BOUNDARY_CRITERION_NOT_DEMONSTRATED")

    def test_loopback_is_not_physical_iphone(self):
        j=nominal()
        d=j["stages"]["delivery"]
        d["channel"]="DEV_LOCAL"
        d["physical_safari_observed"]=False
        self.assert_block(j,"delivery","NOT_A_PHYSICAL_IPHONE_PRIVATE_OBSERVATION")
        j["target"]="DEV_LOCAL"
        self.assertEqual(review(j)["path"],"WITNESSES_JOIN_FOR_REVIEW")

    def test_withdrawal_from_cache_or_duplicate(self):
        j=nominal()
        j["stages"]["withdrawal"]["fresh_non_cached_access_withheld"]=False
        self.assert_block(j,"withdrawal","BOUNDARY_CRITERION_NOT_DEMONSTRATED")
        j=nominal()
        j["stages"]["delivery"]["logical_deliveries"]=2
        self.assert_block(j,"delivery","BOUNDARY_CRITERION_NOT_DEMONSTRATED")

    def test_no_blind_score_or_other_response(self):
        for k,v in (("output",h("other")),("reviewed_by_independent_evaluator",False),
                    ("first_output_frozen_before_opening",False)):
            with self.subTest(field=k):
                j=nominal()
                j["independent_score"][k]=v
                r=review(j)
                self.assertEqual(r["path"],"WITNESSES_JOIN_FOR_REVIEW")
                self.assertEqual(r["judgement"],"UNMEASURED_OR_DIFFERENT_SUBJECT")

    def test_judgement_cannot_turn_other_delivery_into_join(self):
        j=nominal()
        j["stages"]["delivery"]["recipient"]=h("other")
        self.assertEqual(review(j)["judgement"],"SUPPORTED_ADVICE")
        self.assert_block(j,"delivery","NO_SHARED_ACTIVATION_SUBJECT_OR_VERSION")

    def test_correct_abstention_is_separate_from_advice(self):
        j=nominal()
        for k in ("decision","delivery","withdrawal"):
            j["stages"][k]["decision_kind"]="ABSTENTION"
        j["independent_score"].update(decision_kind="ABSTENTION",outcome="CORRECT_ABSTENTION")
        r=review(j)
        self.assertEqual(r["judgement"],"CORRECT_ABSTENTION")
        self.assertEqual(r["path"],"WITNESSES_JOIN_FOR_REVIEW")

    def test_native_scope_counts_and_receipt_not_deduced_from_index(self):
        j=nominal()
        j["stages"]["execution"].update(queries=14)
        self.assert_block(j,"execution","BOUNDARY_CRITERION_NOT_DEMONSTRATED")
        j=nominal()
        del j["stages"]["withdrawal"]
        self.assert_block(j,"withdrawal","MISSING_PRIMARY_WITNESS")

    def test_critical_judgement_not_offset_by_path(self):
        j=nominal()
        j["independent_score"].update(outcome="REJECTED")
        r=review(j)
        self.assertEqual(r["path"],"WITNESSES_JOIN_FOR_REVIEW")
        self.assertEqual(r["judgement"],"REJECTED")
        self.assertFalse(r["authority_granted"])
