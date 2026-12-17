from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
import sys
import unittest

from tools import m02_d04_information as astra
from tools import m02_d04_next_observation as d04
from tools.m02_d04_redecision import CoveredAbsence, redecide
import m02_d04_negative_addendum as fixtures

SOURCE = None
CONTROL = None


def make_controls(basis, control=None):
    return dict(deepcopy(CONTROL) if control is None else control, basis=d04._hash(basis))


def witness(basis, query="alpha"):
    saved = fixtures.BASIS
    try:
        fixtures.BASIS = basis
        request, controller, body = fixtures.fixture(query)
        raw, pin = fixtures.stamped(body)
        brief,_,_=d04._open_capture(basis,d04._hash(basis))
        manifest=d04.canonical(dict(schema="JARVIS-M03-D04-ADVISORY-MANIFEST/1",
            **{k:controller[k] for k in ("project","task_id","source_commit","objective_version","request_digest","origin_sha256")},
            queue_order_sha256=controller["queue_contract_sha256"],basis_task_id=brief["task_id"],
            basis_report_sha256=d04._hash(basis),work_budget=2,verification_reserve=1))
        return CoveredAbsence(manifest,d04._hash(manifest),raw,pin,controller,request)
    finally:
        fixtures.BASIS = saved


def call(basis, a, control=None, *, pin=None, source=None):
    return redecide(basis, expected_current_sha256=pin or d04._hash(basis),
                    controls=make_controls(basis,control),
                    astra_source=SOURCE if source is None else source, addendum=a)


def changed_basis(mode):
    p=json.loads(fixtures.BASIS)
    brief, svc, local=(p[k] for k in ("brief","service","local_check"))
    if mode=="commit":
        p["source_commit"]=brief["commit"]=svc["commit"]="1"*40
    elif mode=="new_task":
        brief["task_id"]=svc["task_id"]=local["task_id"]="2"*64
        brief["request_digest"]=svc["request_digest"]="6"*64
    elif mode=="objective_version":
        brief["objective_version"]=svc["objective_version"]=2
    elif mode=="one_more_question":
        prior=next(x for x in brief["findings"] if x["query"]=="alpha")
        brief["findings"].append(dict(prior,query="shared"))
    svc["brief_sha256"]=d04._hash(d04.canonical(brief))
    return d04.canonical(p)


class Tests(unittest.TestCase):
    def assert_no_authority(self, o):
        self.assertFalse(o["authority_granted"] or o["execution_authorized"] or o["automatic_followup"])
        self.assertEqual(o["task_finish"],"NOT_EXECUTED")

    def test_exact_pin_retires_offers_on_that_content_only(self):
        basis=fixtures.BASIS
        r=call(basis,witness(basis))
        self.assertEqual((r["status"],r["context"],r["newly_covered_terms"],r["options"]),
                         ("NO_NEW_LITERAL_READ_NEEDED","CURRENT_EXPORT_WITH_VERIFIED_ADDENDUM",1,[]))
        self.assertEqual(r["skipped"]["groupe-non-lu"],"NO_NEW_LITERAL_INFORMATION")
        self.assert_no_authority(r)

    def test_partial_coverage_reranks_remaining_question_without_repeating_known_term(self):
        basis=changed_basis("one_more_question")
        ctrl=deepcopy(CONTROL)
        ctrl["offers"][0]["literals"]=["alpha","shared"]
        r=call(basis,witness(basis),ctrl)
        self.assertEqual(r["status"],"D04_REDECISION_ADVICE_ONLY")
        only,=r["options"]
        self.assertEqual(only["narrowed_queries"],["shared"])
        self.assertEqual(only["cost_work_units"],1)
        self.assertEqual(r["unresolved_literal_count"],1)
        self.assert_no_authority(r)

    def test_no_suitable_offer_is_not_completion(self):
        basis=changed_basis("one_more_question")
        r=call(basis,witness(basis))
        self.assertEqual((r["status"],r["unresolved_literal_count"]),
                         ("PARK_UNRESOLVED_WITHOUT_USEFUL_OFFER",1))

    def test_commit_task_and_objective_change_each_discard_old_conclusion(self):
        a=witness(fixtures.BASIS)
        for change in ("commit","new_task","objective_version"):
            r=call(changed_basis(change),a)
            self.assertEqual(r["context"],"CHANGED_EXPORT_RECOMPUTED_WITHOUT_OLD_ADDENDUM")
            self.assertEqual((r["status"],r["newly_covered_terms"]),("D04_REDECISION_ADVICE_ONLY",0))
            self.assertIsNone(r["verified_current_addendum_sha256"])
            self.assertEqual([x["narrowed_queries"] for x in r["options"]],[["alpha"]])
            self.assert_no_authority(r)

    def test_changed_controls_cannot_be_retrofitted_from_old_snapshot(self):
        basis=changed_basis("new_task")
        r=redecide(basis,expected_current_sha256=d04._hash(basis),controls=make_controls(fixtures.BASIS),
                   astra_source=SOURCE,addendum=witness(fixtures.BASIS))
        self.assertEqual(r["status"],"UNKNOWN")

    def test_old_manifest_cannot_be_relabelled_for_distinct_task_at_same_commit(self):
        basis=changed_basis("new_task")
        a=witness(fixtures.BASIS)
        # Merely editing the claimed basis, even at the same commit, cannot
        # validate the independently held controller manifest pin.
        hacked=d04.canonical(dict(json.loads(a.manifest),basis_report_sha256=d04._hash(basis)))
        for b in (replace(a,manifest=hacked),
                  replace(a,manifest=hacked,manifest_pin=d04._hash(hacked))):
            r=call(basis,b)
            self.assertEqual(r["status"],"UNKNOWN")
            self.assertNotIn("options",r)

    def test_bad_current_pin_bad_witness_bad_astra_and_stop(self):
        basis=fixtures.BASIS
        a=witness(basis)
        for r in (call(basis,a,pin="1"*64),call(basis,replace(a,witness=b"{}")),
                  call(basis,a,source=b"other")):
            self.assertEqual(r["status"],"UNKNOWN")
            self.assert_no_authority(r)
        self.assertEqual(call(b"{}",a,dict(CONTROL,running=False))["status"],"STOP")

    def test_unchanged_original_frontier_properties(self):
        basis=fixtures.BASIS
        args=dict(controls=make_controls(basis),astra_source=SOURCE)
        old=astra.advise(basis,expected_report_sha256=d04._hash(basis),**args)
        new=redecide(basis,expected_current_sha256=d04._hash(basis),**args)
        self.assertEqual((old["options"],old["skipped"]),(new["options"],new["skipped"]))


def run(basis,source,control):
    global SOURCE,CONTROL
    fixtures.BASIS,SOURCE,CONTROL=basis,source,control
    return unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))


if __name__=="__main__":
    if len(sys.argv)!=4:
        raise SystemExit("expects pinned D04 basis, pinned Astra strategy, controls fixture")
    r,a,c=map(Path,sys.argv[1:])
    raise SystemExit(not run(r.read_bytes(),a.read_bytes(),json.loads(c.read_bytes())).wasSuccessful())
