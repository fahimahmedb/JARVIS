"""M06 · DEV: real disposable M03 fixtures; synthetic trust and effects."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path
import tempfile
import unittest

from jarvis.core import Store, canonical
from jarvis.document_service import read_fixture_receipt
from jarvis.m06_archive import ARCHIVE_FIELDS, _recount, compare_quarantined_copy
from jarvis.m06_review import ReviewError
from tools.m03_document_cycle_dev import A, B, C, SOURCES, Scenario


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class CopyChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scratch = tempfile.TemporaryDirectory(prefix="m06-quarantine-dev-")
        cls.addClassCleanup(scratch.cleanup)
        cls.root = Path(scratch.name)
        cls.first = Scenario(cls.root / "first")
        cls.addClassCleanup(cls.first.store.close)
        cls.before = cls.first.store.backup(cls.root / "before.sqlite")
        cls.reference = cls.take_anchor(cls.first)
        cls.baseline = sha(cls.first.db)
        cls.second = Scenario(cls.root / "other")
        cls.addClassCleanup(cls.second.store.close)
        cls.other = cls.take_anchor(cls.second)

    @staticmethod
    def take_anchor(scenario):
        scenario.auth = scenario.authorize(queries={
            A: ["proof", "alpha", "gamma", "delta"],
            B: ["proof", "alpha"], C: ["proof", "gamma", "delta"]})
        result = scenario.call()
        # A separate, in-process copy of the consulted bytes for this fixture.
        scenario.retained = dict(sources=SOURCES.copy(),
                                 brief=canonical(result["brief"]).encode(),
                                 consultation=result["consultation"].encode(),
                                 brief_html=result["brief_html"].encode())
        proof = result["document_observation"]
        if (result["execution"]["status"] != "DONE_VERIFIED" or
                proof["live_mission_finish"] != "NOT_EXECUTED" or
                scenario.events().count("LEASED") != 1):
            raise AssertionError("M03 fixture missing local review")
        return {k: proof[k] for k in ARCHIVE_FIELDS}

    def setUp(self):
        path = self.first.store.backup(self.root / (self._testMethodName + ".sqlite"))
        self.store = Store(path, self.first.cache)
        self.addCleanup(self.store.close)
        # Test observations only; never inferred from the snapshot.
        self.anchor = dict(self.reference, stop=False, authority_current=True,
                           lease_invalidated=True, post_snapshot_effects="RECONCILED",
                           quarantined=True)
        self.call_count = 0

    def tearDown(self):
        self.assertEqual(sha(self.first.db), self.baseline)
        self.assertEqual(self.first.events().count("LEASED"), 1)

    def test_refuse_new_store_and_complete_copy_before_first_claim(self):
        params = dict(project=self.anchor["project"], task_id=self.anchor["task_id"],
                      current=self.observe)
        with self.assertRaisesRegex(ReviewError, "M06_QUARANTINE_REQUIRED"):
            compare_quarantined_copy(self.first.store, **params)
        with Store(self.before, self.first.cache) as previous:
            with self.assertRaisesRegex(ReviewError, "M06_PENDING_COPY"):
                compare_quarantined_copy(previous, **params)

    def test_distinct_attempt_identical_profile(self):
        for key in ("project", "task_id", "owner", "generation", "profiled_fence_sha256"):
            self.assertEqual(self.reference[key], self.other[key])
        for key in ("attempt_id", "archive_sha256", "review_sha256"):
            self.assertNotEqual(self.reference[key], self.other[key])
        self.anchor.update(self.other)
        with self.assertRaises(ReviewError):
            self.compare()

    def observe(self, project, task_id):
        self.call_count += 1
        self.assertEqual((project, task_id), (self.anchor["project"], self.anchor["task_id"]))
        return self.anchor.copy()

    def compare(self, callback=None, retained=None):
        return compare_quarantined_copy(
            self.store, project=self.anchor["project"], task_id=self.anchor["task_id"],
            current=self.observe if callback is None else callback, retained=retained)

    def test_checked_original_materials_remain_separate_from_metadata(self):
        self.assertNotIn("retained", self.compare())
        match = self.compare(retained=self.first.retained)
        self.assertEqual(match, dict(status="DEV_ARCHIVE_MATCH_ONLY",
                                     retained="DEV_SOURCE_RENDER_AND_COUNTS_MATCH",
                                     replay_allowed=False, resume_allowed=False,
                                     authority_granted=False))

    def test_materials_cannot_be_substituted_or_partially_available(self):
        right = self.first.retained
        for key in ("consultation", "brief", "brief_html"):
            for wrong in (right[key] + b" ", None):
                with self.subTest(field=key), self.assertRaises(ReviewError):
                    self.compare(retained=dict(right, **{key: wrong}))
        with self.assertRaises(ReviewError):
            self.compare(retained=self.second.retained)
        for sources in ({A: SOURCES[A], C: SOURCES[C]}, {**SOURCES, C: SOURCES[B]},
                        {**SOURCES, "other.txt": SOURCES[A]}):
            with self.assertRaises(ReviewError):
                self.compare(retained=dict(right, sources=sources))

    def test_recount_rejects_artificial_independence_or_assumed_absence(self):
        record = self.store.db.execute(
            "SELECT detail FROM events WHERE kind='D04_FIXTURE_REVIEWED' AND task_id=?",
            (self.anchor["task_id"],)).fetchone()
        h = json.loads(record[0])["handoff"]
        for wrong in (dict(lower_bound=2, verdict="MET"),
                      dict(upper_bound=1, verdict="BELOW")):
            brief = json.loads(self.first.retained["brief"])
            alpha, = (r for r in brief["findings"] if r["query"] == "alpha")
            self.assertEqual((alpha["lower_bound"], alpha["upper_bound"], alpha["verdict"]),
                             (1, 2, "UNKNOWN"))
            alpha.update(wrong)
            with self.assertRaisesRegex(ReviewError, "M06_BASELINE_FINDING"):
                _recount(h, SOURCES, brief, 2)
        changed = json.loads(self.first.retained["brief"])
        changed["findings"][0]["references"][0]["lines_shown"] = [999]
        with self.assertRaisesRegex(ReviewError, "M06_BASELINE_LINES"):
            _recount(h, SOURCES, changed, 2)

    def test_exact_review_and_archive_cannot_resume(self):
        prior = sha(self.store.path)
        writes = self.store.db.total_changes
        self.assertEqual(self.compare(), dict(status="DEV_ARCHIVE_MATCH_ONLY",
                                             replay_allowed=False, resume_allowed=False,
                                             authority_granted=False))
        self.assertEqual(writes, self.store.db.total_changes)
        self.assertEqual(prior, sha(self.store.path))
        self.assertGreaterEqual(self.call_count, 2)

    def test_local_stop_even_after_stop_then_resume(self):
        self.store.stop(self.anchor["project"])
        self.store.stop(self.anchor["project"], False)
        archive = read_fixture_receipt(self.store, self.anchor["task_id"],
                                       expected_anchor=self.anchor["archive_sha256"])
        self.assertEqual(archive["status"], "DEV_ARCHIVE_MATCH_ONLY")
        with self.assertRaisesRegex(ReviewError, "M06_STOP_AFTER_REVIEW"):
            self.compare()

    def test_global_stop_with_clear_external_state(self):
        self.store.stop()
        with self.assertRaisesRegex(ReviewError, "M06_COPY_STOP"):
            self.compare()

    def test_unscoped_intervening_stop_is_not_a_known_foreign_project(self):
        self.store.event("STOP", project="unknown")
        with self.assertRaisesRegex(ReviewError, "M06_STOP_AFTER_REVIEW"):
            self.compare()

    def test_foreign_stop_cannot_erase_the_selected_review(self):
        self.store.db.execute("INSERT INTO projects(id) VALUES ('beta')")
        self.store.stop("beta")
        self.assertFalse(self.compare()["resume_allowed"])

    def test_locally_incomplete_event_is_not_a_good_copy(self):
        with self.store.db:
            self.store.db.execute("UPDATE events SET detail='{}' WHERE kind='D04_FIXTURE_REVIEWED'")
        self.assertEqual(self.store.db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        with self.assertRaises(ReviewError):
            self.compare()

    def test_changed_operation_after_open_is_not_a_good_copy(self):
        with self.store.db:
            self.store.db.execute("UPDATE tasks SET expected='9' WHERE id=?",
                                  (self.anchor["task_id"],))
        with self.assertRaisesRegex(ReviewError, "M06_COPY_OPERATION"):
            self.compare()

    def test_old_done_followed_by_unresolved_event(self):
        self.store.event("RECONCILIATION_REQUIRED", self.anchor["task_id"])
        with self.assertRaisesRegex(ReviewError, "M06_COPY_NONTERMINAL"):
            self.compare()

    def test_second_connection_changes_copy_during_last_observation(self):
        def changed(project, task_id):
            row = self.observe(project, task_id)
            if self.call_count == 3:
                writer = sqlite3.connect(self.store.path)
                try:
                    with writer:
                        writer.execute("UPDATE control SET stopped=1")
                finally:
                    writer.close()
            return row
        with self.assertRaisesRegex(ReviewError, "M06_COPY_CHANGED"):
            self.compare(changed)

    def test_source_disappearing_at_confirmation_is_not_available(self):
        retained = dict(self.first.retained, sources=self.first.retained["sources"].copy())

        def changed(project, task_id):
            row = self.observe(project, task_id)
            if self.call_count == 3:
                del retained["sources"][C]
            return row
        with self.assertRaisesRegex(ReviewError, "M06_RETAINED_CHANGED"):
            self.compare(changed, retained=retained)

    def test_line_count_is_also_supported_without_reopening_a_source(self):
        with tempfile.TemporaryDirectory(dir=self.root) as scratch:
            other = Scenario(Path(scratch) / "lines", op="line_count")
            with other.store:
                proof = self.take_anchor(other)
                replica = other.store.backup(Path(scratch) / "lines.sqlite")
            new = dict(self.anchor, **proof)
            with Store(replica, Path(scratch) / "absent-cache") as copy:
                verdict = compare_quarantined_copy(
                    copy, project=proof["project"], task_id=proof["task_id"],
                    current=lambda p, t: new.copy())
                self.assertEqual(verdict["status"], "DEV_ARCHIVE_MATCH_ONLY")
                self.assertFalse(verdict["authority_granted"])

    def test_separate_proof_mandatory(self):
        for changed in (dict(archive_sha256="e"*64), dict(review_sha256="c"*64),
                        dict(attempt_id="f"*64), dict(generation=True), dict(objective_version=2),
                        dict(authority_current=1), dict(stop=True), dict(lease_invalidated=False),
                        dict(quarantined=False), dict(post_snapshot_effects="UNKNOWN")):
            with self.subTest(field=next(iter(changed))), self.assertRaises(ReviewError):
                self.compare(lambda *args: dict(self.anchor, **changed))
        with self.assertRaises(ReviewError):
            self.compare(lambda *args: None)

    def test_revocation_or_mutation_at_the_last_observation(self):
        def revoked(project, task_id):
            row = self.observe(project, task_id)
            if self.call_count == 3:
                row["stop"] = True
            return row
        with self.assertRaisesRegex(ReviewError, "M06_STOP$"):
            self.compare(revoked)

        self.call_count = 0

        def changed(project, task_id):
            row = self.observe(project, task_id)
            if self.call_count == 3:
                with self.store.db:
                    self.store.db.execute("UPDATE control SET stopped=1")
            return row
        with self.assertRaisesRegex(ReviewError, "M06_COPY_CHANGED"):
            self.compare(changed)


if __name__ == "__main__":
    unittest.main()
