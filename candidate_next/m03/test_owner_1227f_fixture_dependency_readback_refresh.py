"""Positive and negative tests for the M03 dependency readback refresh.

The candidate under test compares the reference ``FixtureBatch`` retained for a
documentary-batch dependency source with a synthetic observation of
``_recheck_dependency_source``, distinguishing ABSENCE (freshness cannot be
established) from DIVERGENCE (the source changed).  These tests pin both the
nominal report and the refusals: a modified source is never declared up to date
and the report touches neither document bytes nor admission.
"""
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

_HERE = pathlib.Path(__file__).resolve().parent
_ROOT = _HERE.parents[1]
sys.path.insert(0, str(_HERE))
sys.path.insert(0, str(_ROOT))

from owner_1227f_fixture_dependency_readback_refresh import (
    ABSENCE,
    CHECKS,
    DIVERGENCE,
    NOT_UP_TO_DATE,
    SCHEMA,
    UP_TO_DATE,
    gap_report,
    observe_recheck,
    retained_reference,
)
from jarvis.core import Store, _D04_REVIEW, canonical
from jarvis.document_batch_fixture import BATCH_ARCHIVE_FIELDS, FixtureBatch
from jarvis.document_bundle_fixture import Authorization, encoded
from jarvis.document_findings_policy import RequiresFinding
from jarvis.memory import GitMemory
from jarvis.model import strict_json
from jarvis.supervisor import Supervisor
from tools.m03_autonomy_dev import Scenario
from tools.m03_document_cycle_dev import git

CANDIDATE = _HERE / "owner_1227f_fixture_dependency_readback_refresh.py"
SCRATCH = pathlib.Path("/tmp/opencode")
DOCUMENT_TEXT = "confirmed action in brief 90"


def new_fixture(testcase, *, advance=True):
    """One synthetic project catalog plus one acknowledged dependency source."""
    temp = tempfile.TemporaryDirectory(
        prefix="jarvis-m03-readback-", dir=str(SCRATCH) if SCRATCH.is_dir() else None)
    testcase.addCleanup(temp.cleanup)
    scenario = Scenario(pathlib.Path(temp.name))
    testcase.addCleanup(scenario.store.close)
    edge = RequiresFinding(scenario.orders[0].task_id, scenario.orders[1].task_id, "confirmed")
    batch = FixtureBatch(scenario.supervisor, tuple(scenario.orders), requirements=(edge,))
    task_id = scenario.orders[0].task_id
    if advance:
        result = batch.advance(limit=1)
        if [step["task_id"] for step in result["steps"]] != [task_id]:
            raise AssertionError("the dependency source must be acknowledged first")
    return scenario, batch, task_id


class ReadbackAssertions(unittest.TestCase):
    @staticmethod
    def gaps(report):
        return {gap["check"]: gap for gap in report["gaps"]}

    def assertNeverUpToDate(self, report):
        self.assertEqual(report["verdict"], NOT_UP_TO_DATE)
        self.assertNotEqual(report["verdict"], UP_TO_DATE)

    def assertNoFalseFreshness(self, report):
        self.assertNotIn(report["freshness"], ("CURRENT",))
        self.assertNotEqual(report["reason"], "NO_GAP")


class SharedReadback(ReadbackAssertions):
    """Read-only reports over one acknowledged dependency source."""

    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(
            prefix="jarvis-m03-shared-", dir=str(SCRATCH) if SCRATCH.is_dir() else None)
        cls.addClassCleanup(cls.temp.cleanup)
        cls.scenario = Scenario(pathlib.Path(cls.temp.name))
        cls.addClassCleanup(cls.scenario.store.close)
        edge = RequiresFinding(cls.scenario.orders[0].task_id,
                                cls.scenario.orders[1].task_id, "confirmed")
        cls.batch = FixtureBatch(cls.scenario.supervisor, tuple(cls.scenario.orders),
                                 requirements=(edge,))
        cls.task_id = cls.scenario.orders[0].task_id
        result = cls.batch.advance(limit=1)
        if [step["task_id"] for step in result["steps"]] != [cls.task_id]:
            raise AssertionError("the dependency source must be acknowledged first")

    def test_fresh_dependency_is_up_to_date_and_agrees_with_the_recheck(self):
        report = gap_report(self.batch, self.task_id)
        self.assertEqual(report["schema"], SCHEMA)
        self.assertEqual(report["project"], self.scenario.orders[0].project)
        self.assertEqual(report["task_id"], self.task_id)
        self.assertEqual(report["gaps"], [])
        self.assertEqual(report["summary"], {"gaps": 0, "absence": 0, "divergence": 0,
                                             "revocations": 0})
        self.assertEqual(report["verdict"], UP_TO_DATE)
        self.assertEqual(report["freshness"], "CURRENT")
        self.assertEqual(report["reason"], "NO_GAP")
        self.assertEqual(report["gap_verdict"], UP_TO_DATE)
        self.assertEqual(report["recheck"], {"performed": True, "outcome": "FRESH",
                                              "refusal": None})
        self.assertTrue(report["agreement"])
        self.assertFalse(report["downgraded"])
        self.assertEqual(report["revocations"], [])
        # Declared edges are reported, never decided: no admission in this report.
        self.assertEqual(report["dependents"], [self.scenario.orders[1].task_id])
        self.assertEqual(strict_json(canonical(report).encode()), report)

    def test_report_reads_no_document_and_takes_no_admission(self):
        before = self.scenario.store.status()
        with patch.object(GitMemory, "read_document", side_effect=AssertionError("document read")), \
                patch.object(GitMemory, "_blob", side_effect=AssertionError("blob read")), \
                patch.object(GitMemory, "snapshot", side_effect=AssertionError("snapshot read")), \
                patch.object(Supervisor, "admit_next", side_effect=AssertionError("admission")), \
                patch.object(Supervisor, "cycle", side_effect=AssertionError("cycle")), \
                patch.object(Store, "claim", side_effect=AssertionError("claim")):
            report = gap_report(self.batch, self.task_id)
        self.assertEqual(report["verdict"], UP_TO_DATE)
        self.assertEqual(self.scenario.store.status(), before)
        self.assertEqual(self.batch._halted, False)
        self.assertEqual(report["authority_granted"], False)
        self.assertEqual(report["live_mission_finish"], "NOT_EXECUTED")
        self.assertEqual(report["admission"], "NOT_CONSULTED")
        self.assertEqual(report["document_access"], "NONE")
        rendered = canonical(report)
        self.assertNotIn("ADMITTED", rendered)
        for text in (DOCUMENT_TEXT, "brief-90.txt", "annex-", "PENDING", "LEASED"):
            self.assertNotIn(text, rendered)

    def test_retained_reference_and_observation_cover_the_recheck_inputs(self):
        order = self.scenario.orders[0]
        reference = retained_reference(self.batch, self.task_id)
        self.assertTrue(reference["present"])
        self.assertIsNone(reference["reason"])
        self.assertEqual(reference["project"], order.project)
        self.assertEqual(reference["binding"], {"request_digest": order.request_digest,
                                               "envelope_sha256": order.envelope_sha256})
        self.assertEqual(reference["revision"],
                         {"commit": self.batch._snapshots[order.project].commit})
        self.assertEqual(set(reference["anchor"]), set(BATCH_ARCHIVE_FIELDS))
        observation = observe_recheck(self.batch, self.task_id)
        self.assertEqual(list(observation), ["resolver", "revision", "archive", "subject",
                                             "stops"])
        for part in observation:
            self.assertEqual(observation[part]["status"], "OBSERVED")
        self.assertEqual(observation["archive"]["archive_sha256"],
                          reference["anchor"]["archive_sha256"])
        self.assertEqual(observation["subject"]["review_sha256"],
                          reference["anchor"]["review_sha256"])
        self.assertEqual(observation["stops"]["applicable"], [])
        self.assertEqual(gap_report(self.batch, self.task_id)["checks"], list(CHECKS))

    def test_report_is_fail_closed_when_the_underlying_recheck_reports_stale(self):
        with patch.object(self.batch, "_recheck_dependency_source", return_value=False):
            report = gap_report(self.batch, self.task_id)
        self.assertEqual(report["gaps"], [])
        self.assertEqual(report["verdict"], NOT_UP_TO_DATE)
        self.assertEqual(report["freshness"], "UNDETERMINED")
        self.assertEqual(report["reason"], "RECHECK_NOT_FRESH")
        self.assertTrue(report["downgraded"])
        self.assertFalse(report["agreement"])
        self.assertEqual(report["recheck"]["outcome"], "STALE")

    def test_a_retained_reference_divergence_survives_a_fresh_recheck_claim(self):
        raw = self.batch._acknowledged[self.task_id]
        anchor = strict_json(raw)
        self.batch._acknowledged[self.task_id] = canonical(
            dict(anchor, archive_sha256="0" * 64))
        try:
            with patch.object(self.batch, "_recheck_dependency_source", return_value=True):
                report = gap_report(self.batch, self.task_id)
        finally:
            self.batch._acknowledged[self.task_id] = raw
        self.assertNeverUpToDate(report)
        self.assertEqual(report["freshness"], "STALE")
        self.assertEqual(report["recheck"]["outcome"], "FRESH")
        self.assertFalse(report["agreement"])
        gap = self.gaps(report)["archive"]
        self.assertEqual(gap["kind"], DIVERGENCE)
        self.assertEqual(gap["fields"], ["archive_sha256"])

    def test_candidate_executes_as_a_standalone_program(self):
        process = subprocess.run([sys.executable, str(CANDIDATE)], cwd=str(_ROOT),
                                 capture_output=True, text=True, timeout=120)
        self.assertEqual(process.returncode, 0, process.stderr)
        emitted = json.loads(process.stdout)
        self.assertEqual(emitted["schema"], SCHEMA)
        self.assertEqual(emitted["verdict"], UP_TO_DATE)
        self.assertEqual(emitted["gaps"], [])
        self.assertEqual(emitted["admission"], "NOT_CONSULTED")
        self.assertEqual(emitted["document_access"], "NONE")
        self.assertNotIn(DOCUMENT_TEXT, process.stdout)


class DivergentReadback(ReadbackAssertions):
    """A modified source is never declared up to date."""

    def test_modified_envelope_is_a_divergence_and_never_up_to_date(self):
        scenario, batch, task_id = new_fixture(self)
        key = (scenario.orders[0].project, task_id)
        auth = scenario.authorizations[key]
        envelope = json.loads(auth.envelope)
        envelope["objective_version"] = 2
        scenario.authorizations[key] = Authorization(auth.request, encoded(envelope))
        report = gap_report(batch, task_id)
        gap = self.gaps(report)["binding"]
        self.assertEqual((gap["kind"], gap["side"], gap["reason"]),
                         (DIVERGENCE, "both", "SOURCE_BINDING_CHANGED"))
        self.assertEqual(gap["fields"], ["envelope_sha256"])
        self.assertEqual(set(gap["reference"]), {"envelope_sha256"})
        binding = report["reference"]["binding"]
        resolved = report["observation"]["resolver"]
        self.assertEqual(binding["request_digest"], resolved["request_digest"])
        self.assertNotEqual(binding["envelope_sha256"], resolved["envelope_sha256"])
        self.assertNeverUpToDate(report)
        self.assertEqual(report["freshness"], "STALE")
        self.assertEqual(report["summary"]["divergence"], 1)
        self.assertEqual(report["recheck"]["outcome"], "STALE")
        self.assertTrue(report["agreement"])

    def test_modified_request_diverges_on_the_request_digest_only(self):
        scenario, batch, task_id = new_fixture(self)
        key = (scenario.orders[0].project, task_id)
        auth = scenario.authorizations[key]
        scenario.authorizations[key] = Authorization(auth.request + b" ", auth.envelope)
        report = gap_report(batch, task_id)
        gap = self.gaps(report)["binding"]
        self.assertEqual((gap["kind"], gap["fields"]), (DIVERGENCE, ["request_digest"]))
        self.assertEqual(set(gap["observed"]), {"request_digest"})
        binding = report["reference"]["binding"]
        resolved = report["observation"]["resolver"]
        self.assertEqual(binding["envelope_sha256"], resolved["envelope_sha256"])
        self.assertNotEqual(binding["request_digest"], resolved["request_digest"])
        self.assertNeverUpToDate(report)
        self.assertEqual(report["freshness"], "STALE")
        self.assertEqual(report["recheck"]["outcome"], "STALE")

    def test_committed_source_change_is_a_divergence_and_never_up_to_date(self):
        scenario, batch, task_id = new_fixture(self)
        repo = scenario.memories[0].gitdir.parent
        (repo / "brief-90.txt").write_bytes(b"changed synthetic source\n")
        git(repo, "add", "-A")
        git(repo, "commit", "-qm", "changed synthetic source")
        report = gap_report(batch, task_id)
        gap = self.gaps(report)["revision"]
        self.assertEqual((gap["kind"], gap["fields"], gap["reason"]),
                         (DIVERGENCE, ["commit"], "SOURCE_REVISION_CHANGED"))
        self.assertNotEqual(gap["reference"]["commit"], gap["observed"]["commit"])
        # The bare boolean does not inspect HEAD, so the report is deliberately
        # stricter than it and still never declares the modified source current.
        self.assertEqual(report["recheck"]["outcome"], "FRESH")
        self.assertFalse(report["agreement"])
        self.assertNeverUpToDate(report)
        self.assertEqual(report["freshness"], "STALE")
        self.assertEqual(set(self.gaps(report)) - {"revision"}, set())

    def test_tampered_retained_anchor_reports_archive_divergence(self):
        scenario, batch, task_id = new_fixture(self)
        raw = batch._acknowledged[task_id]
        batch._acknowledged[task_id] = canonical(
            dict(strict_json(raw), archive_sha256="f" * 64))
        report = gap_report(batch, task_id)
        gap = self.gaps(report)["archive"]
        self.assertEqual((gap["kind"], gap["fields"]), (DIVERGENCE, ["archive_sha256"]))
        self.assertEqual(gap["reference"]["archive_sha256"], "f" * 64)
        self.assertNotEqual(gap["reference"]["archive_sha256"], gap["observed"]["archive_sha256"])
        self.assertNeverUpToDate(report)
        self.assertEqual(report["freshness"], "STALE")
        self.assertEqual(report["recheck"]["outcome"], "REFUSED")
        self.assertEqual(report["recheck"]["refusal"], "BATCH_FINDING_DRIFT")
        self.assertTrue(report["agreement"])
        self.assertNotIn("subject", self.gaps(report))

    def test_tampered_retained_subject_reports_subject_divergence(self):
        scenario, batch, task_id = new_fixture(self)
        raw = batch._acknowledged[task_id]
        anchor = strict_json(raw)
        batch._acknowledged[task_id] = canonical(
            dict(anchor, objective_version=anchor["objective_version"] + 1))
        report = gap_report(batch, task_id)
        gap = self.gaps(report)["subject"]
        self.assertEqual((gap["kind"], gap["fields"]), (DIVERGENCE, ["objective_version"]))
        self.assertNeverUpToDate(report)
        self.assertEqual(report["freshness"], "STALE")
        self.assertEqual(report["recheck"]["outcome"], "REFUSED")
        self.assertEqual(report["recheck"]["refusal"], "BATCH_ACK_LINEAGE")
        self.assertNotIn("archive", self.gaps(report))

    def test_duplicated_review_lineage_is_a_divergence(self):
        scenario, batch, task_id = new_fixture(self)
        detail = scenario.store.db.execute(
            "SELECT detail FROM events WHERE kind=? AND task_id=?",
            (_D04_REVIEW, task_id)).fetchone()[0]
        with scenario.store.tx():
            scenario.store.event(_D04_REVIEW, task_id, **strict_json(detail))
        report = gap_report(batch, task_id)
        gap = self.gaps(report)["subject"]
        self.assertEqual((gap["kind"], gap["reason"], gap["side"]),
                         (DIVERGENCE, "SUBJECT_LINEAGE_DUPLICATED", "observation"))
        self.assertEqual(gap["reference"], {"review_event_count": 1})
        self.assertEqual(gap["observed"], {"review_event_count": 2})
        self.assertNeverUpToDate(report)
        self.assertEqual(report["freshness"], "STALE")
        self.assertEqual(report["recheck"]["outcome"], "REFUSED")
        self.assertEqual(report["recheck"]["refusal"], "D04_EVENT_CARDINALITY")
        self.assertTrue(report["agreement"])


class AbsentReadback(ReadbackAssertions):
    """An unobservable side is an absence, never a divergence, and never current."""

    def test_withdrawn_authorization_is_an_observation_absence(self):
        scenario, batch, task_id = new_fixture(self)
        del scenario.authorizations[scenario.orders[0].project, task_id]
        report = gap_report(batch, task_id)
        gap = self.gaps(report)["binding"]
        self.assertEqual((gap["kind"], gap["side"], gap["reason"]),
                         (ABSENCE, "observation", "BUNDLE_AUTHORIZATION_UNAVAILABLE"))
        self.assertNeverUpToDate(report)
        self.assertEqual(report["freshness"], "UNDETERMINED")
        self.assertEqual(report["summary"]["absence"], 1)
        self.assertEqual(report["summary"]["divergence"], 0)
        self.assertEqual(report["recheck"]["outcome"], "STALE")
        self.assertTrue(report["agreement"])

    def test_missing_acknowledgement_is_a_reference_absence(self):
        scenario, batch, task_id = new_fixture(self, advance=False)
        reference = retained_reference(batch, task_id)
        self.assertFalse(reference["present"])
        self.assertEqual(reference["reason"], "ACKNOWLEDGEMENT_NOT_RETAINED")
        report = gap_report(batch, task_id)
        self.assertEqual({gap["kind"] for gap in report["gaps"]}, {ABSENCE})
        self.assertEqual({gap["check"] for gap in report["gaps"]}, {"archive", "subject"})
        self.assertNeverUpToDate(report)
        self.assertEqual(report["freshness"], "UNDETERMINED")
        self.assertEqual(report["recheck"]["outcome"], "REFERENCE_ABSENT")
        self.assertEqual(report["recheck"]["refusal"], "ACKNOWLEDGEMENT_NOT_RETAINED")
        self.assertTrue(report["agreement"])
        self.assertEqual(report["dependents"], [scenario.orders[1].task_id])

    def test_missing_review_event_is_an_observation_absence(self):
        scenario, batch, task_id = new_fixture(self)
        with scenario.store.tx():
            scenario.store.db.execute(
                "DELETE FROM events WHERE kind=? AND task_id=?", (_D04_REVIEW, task_id))
        report = gap_report(batch, task_id)
        gap = self.gaps(report)["subject"]
        self.assertEqual((gap["kind"], gap["side"], gap["reason"]),
                         (ABSENCE, "observation", "SUBJECT_NOT_RECORDED"))
        self.assertEqual(gap["reference"]["task_id"], task_id)
        self.assertNeverUpToDate(report)
        self.assertEqual(report["freshness"], "UNDETERMINED")
        self.assertEqual(report["summary"]["divergence"], 0)
        self.assertEqual(report["revocations"], [])
        self.assertEqual(report["recheck"]["outcome"], "REFUSED")
        self.assertEqual(report["recheck"]["refusal"], "D04_EVENT_CARDINALITY")
        self.assertTrue(report["agreement"])

    def test_stop_then_resume_is_a_revocation_and_not_a_gap(self):
        scenario, batch, task_id = new_fixture(self)
        scenario.store.stop(scenario.orders[0].project)
        scenario.store.stop(scenario.orders[0].project, False)
        report = gap_report(batch, task_id)
        self.assertEqual(report["gaps"], [])
        self.assertEqual(report["summary"], {"gaps": 0, "absence": 0, "divergence": 0,
                                             "revocations": 1})
        self.assertEqual(report["revocations"],
                         [{"seq": report["revocations"][0]["seq"],
                           "project": scenario.orders[0].project}])
        self.assertNeverUpToDate(report)
        self.assertEqual(report["reason"], "STOP_AFTER_SUBJECT")
        self.assertEqual(report["freshness"], "STALE")
        self.assertEqual(report["recheck"]["outcome"], "STALE")
        self.assertTrue(report["agreement"])

    def test_unknown_task_is_an_absence_not_a_divergence(self):
        scenario, batch, task_id = new_fixture(self, advance=False)
        reference = retained_reference(batch, "f" * 64)
        self.assertEqual(reference["reason"], "ORDER_NOT_RETAINED")
        self.assertIsNone(reference["binding"])
        report = gap_report(batch, "f" * 64)
        self.assertEqual({gap["kind"] for gap in report["gaps"]}, {ABSENCE})
        self.assertNeverUpToDate(report)
        self.assertEqual(report["freshness"], "UNDETERMINED")
        self.assertEqual(report["recheck"]["outcome"], "REFERENCE_ABSENT")
        with self.assertRaisesRegex(Exception, "READBACK_BATCH_REQUIRED"):
            retained_reference(batch, 7)

    def test_absence_and_divergence_are_reported_as_distinct_kinds(self):
        scenario, batch, task_id = new_fixture(self)
        raw = batch._acknowledged[task_id]
        anchor = strict_json(raw)
        batch._acknowledged[task_id] = canonical(
            dict(anchor, objective_version=anchor["objective_version"] + 1))
        del scenario.authorizations[scenario.orders[0].project, task_id]
        report = gap_report(batch, task_id)
        kinds = {gap["kind"] for gap in report["gaps"]}
        self.assertEqual(kinds, {ABSENCE, DIVERGENCE})
        self.assertEqual(self.gaps(report)["subject"]["kind"], DIVERGENCE)
        self.assertEqual(self.gaps(report)["binding"]["kind"], ABSENCE)
        self.assertNotIn("archive", self.gaps(report))
        # A divergence is stronger evidence than an unobservable side.
        self.assertEqual(report["freshness"], "STALE")
        self.assertNeverUpToDate(report)
        self.assertEqual(report["summary"]["absence"], 1)
        self.assertEqual(report["summary"]["divergence"], 1)


if __name__ == "__main__":
    unittest.main()
