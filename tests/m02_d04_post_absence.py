from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

from tools import m02_d04_information as astra
from tools import m02_d04_next_observation as d04
from tools.m02_d04_post_absence import assess_followup
import m02_d04_negative_addendum as fixtures

SOURCE = None
CONTROL = None


def call(*, controls=None, report=None, query="alpha", path="brief.txt", wrong_pin=False, wrong_advice=False,
         omit_proof=False, unexpected_request=None, offer="groupe-non-lu"):
    old_basis=fixtures.BASIS
    try:
        if report is not None:
            fixtures.BASIS=report
        basis=fixtures.BASIS
        controls=deepcopy(CONTROL) if controls is None else controls
        controls=dict(controls,basis=d04._hash(basis))
        request,c,body=fixtures.fixture(query,path=path)
        negative,pin=fixtures.stamped(body)
        prior=astra.advise(basis,expected_report_sha256=d04._hash(basis),controls=controls,astra_source=SOURCE)
        return assess_followup(basis,expected_basis_sha256=d04._hash(basis),controls=controls,astra_source=SOURCE,
                               expected_advice_sha256=prior.get("advice_sha256") if not wrong_advice else "0"*64,
                               offer_id=offer,negative=negative if not omit_proof else b"",
                               expected_negative_sha256=pin if not wrong_pin else "0"*64,
                               controller_binding=c,requested_bytes=(request if unexpected_request is None
                                                                       else unexpected_request))
    finally:
        fixtures.BASIS=old_basis


class Tests(unittest.TestCase):
    def assert_no_authority(self, o):
        self.assertFalse(o["authority_granted"] or o["execution_authorized"] or o["automatic_followup"])
        self.assertEqual(o["task_finish"],"NOT_EXECUTED")

    def test_exact_published_case_requires_no_repeat(self):
        r=call()
        self.assertEqual((r["status"],r["covered_original_literals"],r["remaining_original_literals"]),
                         ("NO_RECHECK_NEEDED",1,0))
        self.assertFalse(r["recommend_repeating_same_offer"])
        self.assert_no_authority(r)

    def test_missing_report_wrong_pin_never_signifies_park(self):
        for bad in (dict(wrong_pin=True),dict(omit_proof=True)):
            r=call(**bad)
            self.assertEqual(r["status"],"UNKNOWN")
            self.assert_no_authority(r)

    def test_wrong_document_is_not_a_recheck_decision(self):
        r=call(path="docs/a.txt", query="gamma")
        self.assertEqual(r["reason"],"NEGATIVE_DOES_NOT_MATCH_SELECTED_OFFER")

    def test_unrelated_term_not_shown_as_answered(self):
        r=call(query="delta")
        self.assertEqual(r["reason"],"NEGATIVE_HAS_NO_USEFUL_LITERAL_IN_SELECTED_OFFER")

    def test_changed_offer_or_advice_never_turn_into_recheck(self):
        self.assertEqual(call(wrong_advice=True)["reason"],"ORIGINAL_ADVICE_NOT_CURRENT_OR_PINNED")
        self.assertEqual(call(offer="copie-deja-representee")["reason"],"OFFER_NOT_IN_PINNED_FRONTIER")

    def test_stop_overrides_everything(self):
        r=call(controls=dict(CONTROL,running=False),omit_proof=True,wrong_advice=True)
        self.assertEqual(r["status"],"STOP")
        self.assert_no_authority(r)

    def test_partial_coverage_does_not_close_other_literal(self):
        # A separate synthetic report with a second undecided literal bound to
        # the same served path, and an offer including both unknown questions.
        p=json.loads(fixtures.BASIS)
        old=next(f for f in p["brief"]["findings"] if f["query"]=="alpha")
        p["brief"]["findings"].append(dict(old,query="shared"))
        p["service"]["brief_sha256"]=d04._hash(d04.canonical(p["brief"]))
        c=deepcopy(CONTROL)
        c["offers"][0]["literals"]=["alpha","shared"]
        r=call(controls=c,report=d04.canonical(p))
        self.assertEqual((r["status"],r["covered_original_literals"],r["remaining_original_literals"]),
                         ("SOME_LITERALS_STILL_UNRESOLVED",1,1))
        self.assertFalse(r["recommend_repeating_same_offer"])
        self.assert_no_authority(r)


def run(basis,source,control):
    global SOURCE,CONTROL
    fixtures.BASIS,SOURCE,CONTROL=basis,source,control
    return unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))


if __name__=="__main__":
    if len(sys.argv)!=4:
        raise SystemExit("expects pinned D04 basis, pinned Astra strategy, controls fixture")
    r,a,c=map(Path,sys.argv[1:])
    raise SystemExit(not run(r.read_bytes(),a.read_bytes(),json.loads(c.read_bytes())).wasSuccessful())
