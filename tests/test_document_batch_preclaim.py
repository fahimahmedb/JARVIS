"""Preclaim segregation for the same DEV queue; no service or privileged path."""
from dataclasses import replace
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from jarvis.core import Store, Refusal, digest, _D04_CATALOG, _D04_PRECLAIM, _D04_QUEUED
from jarvis.document_batch_fixture import FixtureBatch
from jarvis.document_service import fixture_order_queue_sha, read_fixture_receipt
from tools.m03_autonomy_dev import Scenario


class Preclaim(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.s = Scenario(self.base)
        self.db = self.s.store
        self.addCleanup(self.db.close)
        self.sup = self.s.supervisor
        self.order = self.s.orders[0]

    def admit(self, order=None):
        order = self.order if order is None else order
        return self.sup.admit_next(_allowed_projects=tuple(m.project for m in self.sup.memories),
                                   _available=("local",), _fixture_eligible=frozenset({order.task_id}),
                                   _fixture_reservations={order.task_id: fixture_order_queue_sha(order)})

    def test_exact_reservation_is_written_before_lease_and_archive_covers_it(self):
        self.assertEqual(self.admit()["task_id"], self.order.task_id)
        row = self.db.status()["tasks"][0]
        self.assertEqual((row["status"], row["reason"], row["generation"]), ("PENDING", _D04_PRECLAIM, 0))
        result = self.sup.cycle(fixture_mission=replace(self.order, require_queued=True))
        self.assertEqual(result["execution"]["status"], "DONE_VERIFIED")
        events = [r[0] for r in self.db.db.execute("SELECT kind FROM events ORDER BY seq")]
        self.assertEqual(events[:5], [_D04_CATALOG, "SUBMITTED", _D04_QUEUED, "LEASED", "D04_FIXTURE_ATTEMPT"])
        pin = result["document_observation"]["archive_sha256"]
        self.assertFalse(read_fixture_receipt(self.db, self.order.task_id, expected_anchor=pin)["resume_allowed"])
        saved = self.db.backup(self.base / "copy.sqlite")
        with sqlite3.connect(saved) as copy:
            copy.execute("DELETE FROM events WHERE kind=?", (_D04_QUEUED,))
        with self.assertRaisesRegex(Refusal, "D04_CATALOG_ROW_MISMATCH"):
            Store(saved, self.s.cache)
        changed = self.db.backup(self.base / "changed-catalogue.sqlite")
        with sqlite3.connect(changed) as copy:
            copy.execute("UPDATE events SET detail=? WHERE kind=?",
                         ('{"projects":["analysis","integration","operations","other"]}', _D04_CATALOG))
        with self.assertRaisesRegex(Refusal, "D04_LOCAL_ARCHIVE_CHANGED"):
            Store(changed, self.s.cache)

    def test_ordinary_or_legacy_route_never_takes_the_reserved_task(self):
        self.admit()
        before = self.db.status()
        self.assertIsNone(self.db.claim("default_worker"))
        self.assertIsNone(self.db.claim("scoped_worker", allowed_projects=(self.order.project,)))
        self.assertIsNone(self.db.claim("other_capability", available=("mac",)))
        result = self.sup.cycle(fixture_mission=self.order)
        self.assertEqual(result["execution"]["status"], "DEFERRED_DOCUMENT_PLAN_NOT_NEXT")
        self.assertEqual(before, self.db.status())

    def test_mismatch_refuses_before_claim_and_has_no_fallback(self):
        self.admit()
        altered = replace(self.order, require_queued=True, selected_path="annex-90.txt")
        before = self.db.status()
        with self.assertRaisesRegex(Refusal, "D04_QUEUE_ORDER_MISMATCH"):
            self.sup.cycle(fixture_mission=altered)
        self.assertEqual(before, self.db.status())
        self.assertIsNone(self.db.claim("no_fallback"))

    def test_a_legacy_submission_cannot_be_relabelled_into_a_reserved_order(self):
        result = self.sup.admit_next()
        self.assertEqual(result["task_id"], self.order.task_id)
        before = self.db.status()
        with self.assertRaisesRegex(Refusal, "D04_QUEUE_ORDER_MISMATCH"):
            self.sup.cycle(fixture_mission=replace(self.order, require_queued=True))
        self.assertEqual(before, self.db.status())
        self.assertIsNone(self.db.status()["tasks"][0]["reason"])

    def test_other_worker_cannot_take_it_between_admission_and_consumer(self):
        b = self.s.batch()
        original = self.sup.cycle
        snapshots = []

        def observe_other(*args, **kwargs):
            with Store(self.s.db, self.s.cache) as second:
                self.assertEqual(second.run_once()["status"], "IDLE_NO_ADMISSIBLE_WORK")
                pending = [row for row in second.status()["tasks"] if row["status"] == "PENDING"]
                self.assertEqual([(t["reason"], t["attempts"]) for t in pending], [(_D04_PRECLAIM, 0)])
                snapshots.append(pending[0]["id"])
            return original(*args, **kwargs)

        with patch.object(self.sup, "cycle", side_effect=observe_other):
            result = b.advance()
        self.assertEqual(snapshots, [step["task_id"] for step in result["steps"]])
        self.assertEqual(result["consumed"], 4)

    def test_ordinary_supervisor_cannot_discover_a_protected_candidacy(self):
        self.admit()
        protected = self.db.status()["tasks"][0]
        cycle = self.sup.cycle()
        self.assertEqual(cycle["admission"]["status"], "IDLE_NO_ADMISSIBLE_WORK")
        self.assertEqual(cycle["execution"]["status"], "IDLE_NO_ADMISSIBLE_WORK")
        self.assertEqual(self.db.status()["tasks"], [protected])

    def test_later_plain_submissions_have_to_belong_to_an_independent_project(self):
        self.admit()
        before = self.db.status()
        raw = b"ordinary\\n"
        (self.s.cache / "ordinary.txt").write_bytes(raw)
        with self.assertRaisesRegex(Refusal, "D04_CATALOG_RESERVED"):
            self.db.submit("integration", "line_count", "ordinary.txt", 1, digest(raw))
        self.assertEqual(self.db.status(), before)
        result = self.db.submit("independent", "line_count", "ordinary.txt", 1, digest(raw))
        observed = self.db.run_once()
        self.assertEqual(observed["task_id"], result["task_id"])
        self.assertEqual(observed["status"], "DONE_VERIFIED")

    def test_two_markers_are_atomic_at_admission(self):
        stamp = self.db.event

        def fail_queue(kind, *args, **kwargs):
            if kind == _D04_QUEUED:
                raise Refusal("FIXTURE_QUEUE_IO_LOST")
            return stamp(kind, *args, **kwargs)

        original = self.db.status()
        with patch.object(self.db, "event", side_effect=fail_queue):
            result = self.admit()
        self.assertEqual(result["reason"], "FIXTURE_QUEUE_IO_LOST")
        self.assertEqual(self.db.status(), original)

    def test_single_surviving_marker_blocks_and_copy_cannot_enroll_itself(self):
        self.admit()
        for change in (
                "DELETE FROM events WHERE kind='D04_FIXTURE_QUEUE_ENROLLED'",
                "UPDATE tasks SET reason=NULL"):
            separate = self.db.backup(self.base / ("event.sqlite" if change.startswith("DELETE") else "row.sqlite"))
            with sqlite3.connect(separate) as copy:
                copy.execute(change)
            with self.assertRaisesRegex(Refusal, "D04_QUEUE_MARKER_MISMATCH"):
                Store(separate, self.s.cache)
        catalogue_copy = self.db.backup(self.base / "catalogue.sqlite")
        with sqlite3.connect(catalogue_copy) as conn:
            conn.execute("DELETE FROM events WHERE kind=?", (_D04_CATALOG,))
        with self.assertRaisesRegex(Refusal, "D04_QUEUE_MARKER_MISMATCH"):
            Store(catalogue_copy, self.s.cache)
        with Store(self.s.db, self.s.cache) as second:
            self.assertIsNone(second.claim("ordinary"))
            with self.assertRaisesRegex(Refusal, "BATCH_FIXTURE_ONLY"):
                from jarvis.supervisor import Supervisor
                FixtureBatch(Supervisor(second, self.s.memories), tuple(self.s.orders))

    def test_cli_process_exit_in_the_reserved_window(self):
        p = subprocess.run([sys.executable, "-S", "-B", "-m", "tools.m03_preclaim_dev"],
                           cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        proof = json.loads(p.stdout)
        self.assertEqual((proof["original_exit"], proof["document_attempts"], proof["document_receipts"]),
                         (74, 0, 0))
        self.assertEqual((proof["document_status"], proof["ordinary_result"]), ("PENDING", "DONE_VERIFIED"))
        self.assertFalse(proof["real_service"])
        self.assertEqual((proof['held_catalogues'], proof['ordinary_admission']), (1, 'ADMITTED'))


if __name__ == "__main__":
    unittest.main()
