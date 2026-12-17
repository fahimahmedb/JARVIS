"""Run against the published D04 fixture and the already pinned Astra source."""
import json
from pathlib import Path
import sys
import unittest

from tools import m02_d04_preclaim_consumer as gate

REPORT = SOURCE = CONTROLS = None
MANIFEST = "e"*64


def snapshot(**changes):
    old = json.loads(REPORT)["brief"]
    return dict({
        "task_id":"a"*64, "request_digest":"b"*64, "project":old["project"],
        "source_commit":old["commit"], "objective_version":old["objective_version"],
        "generation":0, "attempts":0, "phase":"PENDING_PRECLAIM",
        "global_stop":False, "project_stop":False, "work_budget":2, "verification_reserve":1,
        "admission_manifest_sha256":MANIFEST, "basis_task_id":old["task_id"],
        "basis_report_sha256":CONTROLS["basis"],
    }, **changes)


def choose(s=None, controls=None, report=None, pin=MANIFEST):
    return gate.advise_preclaim(REPORT if report is None else report, snapshot=snapshot() if s is None else s,
                                 expected_manifest_sha256=pin, controls=CONTROLS if controls is None else controls,
                                 astra_source=SOURCE)


def recheck(a, *, s=None, controls=None):
    return gate.still_same_preclaim(a, report=REPORT, fresh_snapshot=snapshot() if s is None else s,
                                   expected_manifest_sha256=MANIFEST,
                                   controls=CONTROLS if controls is None else controls, astra_source=SOURCE)


class TestPreclaimAdvice(unittest.TestCase):
    def assert_no_authority(self, out):
        self.assertIs(out["execution_authorized"], False)
        self.assertIs(out["authority_granted"], False)
        self.assertEqual(out["task_finish"], "NOT_EXECUTED")

    def test_exact_published_case_one_useful_read(self):
        out = choose()
        self.assertEqual(out["status"],"D04_PRECLAIM_OBSERVATION_ADVICE")
        self.assert_no_authority(out)
        self.assertEqual(len(out["options"]),1)
        self.assertEqual(out["options"][0]["offer_id"],"groupe-non-lu")
        self.assertEqual(out["options"][0]["prior_positive_terms_on_same_path"],["proof"])
        self.assertFalse(out["options"][0]["negative_delivery_guaranteed"])
        self.assertTrue(recheck(out))

    def test_no_same_file_positive_term_is_inferred_or_added(self):
        plan = dict(CONTROLS, offers=[dict(CONTROLS["offers"][0], literals=["alpha"])])
        out = choose(controls=plan)
        self.assert_no_authority(out)
        self.assertEqual(out["options"][0]["prior_positive_terms_on_same_path"],[])
        self.assertFalse(out["options"][0]["negative_delivery_guaranteed"])
        self.assertEqual(out["options"][0]["narrowed_queries"],["alpha"])
        self.assertTrue(recheck(out,controls=plan))

    def test_each_stop_is_respected_first(self):
        for key in ("global_stop","project_stop"):
            with self.subTest(key=key):
                out=choose(snapshot(**{key:True}), report=b"malformed")
                self.assertEqual(out["status"],"STOP")
                self.assert_no_authority(out)
                self.assertFalse(recheck(choose(),s=snapshot(**{key:True})))

    def test_resume_new_generation_requires_new_advice(self):
        old = choose()
        self.assertFalse(recheck(old,s=snapshot(generation=1)))
        new = choose(snapshot(generation=1))
        self.assertTrue(recheck(new,s=snapshot(generation=1)))
        self.assertNotEqual(new["projection_sha256"],old["projection_sha256"])

    def test_ledger_not_started(self):
        for s in (snapshot(phase="RUNNING"),snapshot(attempts=1),snapshot(attempts=False)):
            self.assertEqual(choose(s)["reason"],"NOT_UNSTARTED_DOCUMENT_PRECLAIM")

    def test_corridor_pins(self):
        self.assertEqual(choose(pin="c"*64)["reason"],"ADMISSION_MANIFEST_CHANGED")
        self.assertFalse(recheck(choose(),s=snapshot(admission_manifest_sha256="c"*64)))

    def test_wrong_project_source_version_or_old_task(self):
        for s in (snapshot(project="another"),snapshot(source_commit="c"*40),snapshot(objective_version=2),
                  snapshot(basis_task_id="c"*64)):
            self.assertEqual(choose(s)["reason"],"WRONG_DOCUMENT_BASIS")

    def test_cannot_reuse_source_task_as_new_task(self):
        self.assertEqual(choose(snapshot(task_id=snapshot()["basis_task_id"]))["reason"],"UNKNOWN_OR_REUSED_TASK_IDENTITY")

    def test_budget_not_stretched(self):
        for override in ({"work_budget":99},{"verification_reserve":0},{"verification_reserve":True}):
            self.assertEqual(choose(controls={**CONTROLS,**override})["reason"],"ADVICE_BUDGET_NOT_ADMITTED")

    def test_options_changed(self):
        a = choose()
        a["options"][0]["path"]="other.txt"
        self.assertFalse(recheck(a))
        self.assertFalse(recheck(choose(),controls={**CONTROLS,"offers":[]}))

    def test_snapshot_bool_generation_rejected(self):
        self.assertNotEqual(choose(snapshot(generation=False))["status"],"D04_PRECLAIM_OBSERVATION_ADVICE")

    def test_report_byte_tamper(self):
        self.assertNotEqual(choose(report=REPORT+b"\n")["status"],"D04_PRECLAIM_OBSERVATION_ADVICE")


def run(report, source, controls):
    global REPORT, SOURCE, CONTROLS
    REPORT, SOURCE, CONTROLS = report, source, controls
    return unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromTestCase(TestPreclaimAdvice))


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit("expects exact D04 report, Astra strategy source, M02 offer fixture")
    r, a, c = map(Path, sys.argv[1:])
    raise SystemExit(not run(r.read_bytes(), a.read_bytes(), json.loads(c.read_bytes())).wasSuccessful())
