"""Fixture-only unit tests; the second test harness uses the real M03 service."""
import json
from pathlib import Path
import sys
import unittest

from tools import m02_d04_next_observation as d04
from tools import m02_d04_negative_addendum as addendum

BASIS = None


def fixture(query="alpha", path="brief.txt"):
    old=json.loads(BASIS)["brief"]
    ref=next(r for row in old["findings"] for r in row["references"] if r["path"]==path)
    request=d04.canonical({"task":"D04-v1","objective":"One synthetic count",
                            "manifest":[dict(path=path,blob_oid=ref["blob"],sha256=ref["source_sha256"],queries=[query])]})
    binding=dict(task_id="a"*64,project=old["project"], source_commit=old["commit"],
                 attempt_id="b"*64,generation=1,request_digest=d04._hash(request),
                 objective_version=old["objective_version"], envelope_sha256="c"*64,
                 origin_sha256="d"*64, queue_contract_sha256="e"*64)
    body=dict(binding, schema=addendum.ABSENCE_SCHEMA, status="DEV_REQUESTED_LITERALS_ABSENT",
              profiled_fence_sha256="d"*64,review_sha256="e"*64,observations_sha256="f"*64,scope_sha256="c"*64,
              paths=1,literals_checked=1,matched_lines=0,citations=0,authority_granted=False,
              task_finish="NOT_EXECUTED",live_mission_finish="NOT_EXECUTED",semantic_claim="UNKNOWN",no_retry=True)
    return request,binding,body


def stamped(body):
    pin=d04._hash(d04.canonical(body))
    return d04.canonical(dict(body,report_sha256=pin)),pin


def compare(*, query="alpha", path="brief.txt", change=lambda body:None, binding_change=lambda b:None,
            request_override=None, dial=None):
    req, binding, body=fixture(query,path)
    change(body)
    binding_change(binding)
    report,pin=stamped(body)
    return addendum.narrow_absence(BASIS,expected_basis_sha256=d04._hash(BASIS),negative=report,
                                  expected_negative_sha256=pin if dial is None else dial,
                                  controller_binding=binding,requested_bytes=req if request_override is None else request_override)


class NegativeBounds(unittest.TestCase):
    def assert_no_authority(self, p):
        self.assertIs(p["authority_granted"],False)
        self.assertIs(p["execution_authorized"],False)
        self.assertIs(p["automatic_followup"],False)
        self.assertEqual(p["task_finish"],"NOT_EXECUTED")

    def test_one_report_one_unresolved_group(self):
        r=compare()
        self.assertEqual((r["status"],r["previous"],r["observed"],r["literal_verdict"]),
                         ("LITERAL_BOUNDS_NARROWED",[1,2],[1,1],"BELOW"))
        self.assertNotIn("brief.txt",json.dumps(r))
        self.assert_no_authority(r)

    def test_unrelated_attempt_not_reused(self):
        self.assertEqual(compare(binding_change=lambda x:x.update(attempt_id="0"*64))["reason"],
                         "NEGATIVE_WRONG_CONTROLLER_ATTEMPT")

    def test_queue_and_origin_are_bound_independently(self):
        for name in ("origin_sha256","queue_contract_sha256"):
            self.assertEqual(compare(binding_change=lambda x:x.update({name:"0"*64}))["reason"],
                             "NEGATIVE_WRONG_CONTROLLER_ATTEMPT")

    def test_report_id_must_be_pinned_independently(self):
        self.assertEqual(compare(dial="0"*64)["reason"],"NEGATIVE_REPORT_CHANGED")

    def test_wrong_request_cannot_supply_a_different_term(self):
        other,_,_=fixture(query="proof")
        self.assertEqual(compare(request_override=other)["reason"],"NEGATIVE_REQUEST_BYTES_CHANGED")

    def test_legacy_or_forged_finish_never_promoted(self):
        for mutation in (dict(task_finish="DONE_VERIFIED"),dict(authority_granted=True),
                         dict(no_retry=False),dict(live_mission_finish="DONE_VERIFIED")):
            r=compare(change=lambda b:b.update(mutation))
            self.assertEqual(r["status"],"UNKNOWN")
            self.assert_no_authority(r)

    def test_no_multi_path_or_bools(self):
        for mutation in (dict(paths=2),dict(literals_checked=2),dict(paths=True),dict(matched_lines=False)):
            self.assertEqual(compare(change=lambda b:b.update(mutation))["reason"],"NEGATIVE_NOT_ONE_EXACT_LITERAL")

    def test_same_content_cannot_override_a_positive_through_duplicate(self):
        self.assertEqual(compare(path="evidence/b.txt")["reason"],"NEGATIVE_CONTRADICTS_POSITIVE")

    def test_repeated_known_negative_does_not_reduce_upper_bound_again(self):
        r=compare(path="docs/a.txt",query="gamma")
        # In this pinned fixture gamma on docs/a.txt was already checked; the
        # exact outcome is absence (the other unique file holds gamma).
        self.assertEqual(r["status"],"NO_NEW_LITERAL_INFORMATION")
        self.assertNotIn("observed",r)
        self.assert_no_authority(r)

    def test_old_attempt_cannot_be_renamed_new(self):
        old=json.loads(BASIS)["brief"]
        r=compare(change=lambda b:b.update(task_id=old["task_id"]),
                  binding_change=lambda b:b.update(task_id=old["task_id"]))
        self.assertEqual(r["reason"],"NEGATIVE_WRONG_BASIS_OR_REUSED_ATTEMPT")

    def test_wrong_source_and_project(self):
        r=compare(change=lambda b:b.update(project="different"),
                  binding_change=lambda b:b.update(project="different"))
        self.assertEqual(r["reason"],"NEGATIVE_WRONG_BASIS_OR_REUSED_ATTEMPT")

    def test_status_is_never_action_or_business_claim(self):
        r=compare()
        self.assertEqual(r["semantic_claim"],"UNKNOWN")
        self.assert_no_authority(r)


def run(basis):
    global BASIS
    BASIS=basis
    return unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromTestCase(NegativeBounds))


if __name__=="__main__":
    if len(sys.argv)!=2:
        raise SystemExit("expects the published synthetic D04 basis")
    raise SystemExit(not run(Path(sys.argv[1]).read_bytes()).wasSuccessful())
