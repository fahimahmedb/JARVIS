"""Receipt-bearing multi-project pass, no live target or asynchronous work."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from jarvis.core import Store, Refusal, digest
from jarvis.document_batch_fixture import FixtureBatch
from jarvis.document_bundle_fixture import Authorization, encoded, oid
from jarvis.supervisor import Supervisor
from tools.m03_autonomy_dev import Scenario
from tools.m03_document_cycle_dev import git


class BatchCommands(unittest.TestCase):
    def test_published_command(self):
        out = subprocess.run([sys.executable, "-S", "-B", "-m", "tools.m03_autonomy_dev"],
                             capture_output=True, text=True, timeout=30, cwd=Path(__file__).resolve().parents[1])
        self.assertEqual(out.returncode, 0, out.stderr)
        obs = json.loads(out.stdout)
        self.assertFalse(obs["real_service"])
        self.assertEqual([obs[k] for k in ("leases", "review_count", "receipt_count", "verified_after_reopen",
                                            "same_process_second_poll_steps")], [5, 4, 4, 4, 0])
        self.assertEqual([step["priority"] for step in obs["result"]["steps"]], [90, 50, 20, 80, 10])
        self.assertEqual(obs["result"]["boundary"], "NO_REMAINING_FIXTURE_ORDER")
        for value in ("<html", "confirmed", "annex-", "brief-", "\\n", "no matching line here"):
            self.assertNotIn(value, out.stdout)


class Batch(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.s = Scenario(Path(tmp.name))
        self.db = self.s.store
        self.addCleanup(self.db.close)
        self.sup = self.s.supervisor

    def test_fair_pass_unknown_kept_and_healthy_work_not_replayed(self):
        batch = self.s.batch()
        with patch.object(self.sup, "cycle", wraps=self.sup.cycle) as calls, \
                patch.object(self.sup, "admit_next", wraps=self.sup.admit_next) as planned, \
                patch.object(self.db, "claim", wraps=self.db.claim) as claims:
            result = batch.advance()
            before = self.db.status()
            second = batch.advance()
        self.assertEqual((calls.call_count, planned.call_count, claims.call_count), (5, 5, 5))
        self.assertTrue(all(call.kwargs.keys() == {"fixture_mission"} for call in calls.call_args_list))
        self.assertEqual(self.db.status(), before)
        self.assertEqual(second["steps"], [])
        steps = result["steps"]
        self.assertEqual([(r["project"], r["previous_turn"], r["priority"]) for r in steps],
                         [("analysis", 0, 90), ("integration", 0, 50), ("operations", 0, 20),
                          ("analysis", 1, 80), ("integration", 2, 10)])
        self.assertEqual(result["blocked"], [steps[1]["task_id"]])
        self.assertEqual(second["blocked"], result["blocked"])
        self.assertEqual(steps[1]["stage"], "M06")
        self.assertEqual(steps[1]["observation"], "UNKNOWN")
        self.assertNotIn("archive_sha256", steps[1])
        self.assertNotIn("findings", steps[1])
        done = [r for r in steps if r["status"] == "DONE_VERIFIED"]
        self.assertEqual(len({r["archive_sha256"] for r in done}), 4)
        self.assertEqual(len({r["attempt_id"] for r in done}), 4)
        self.assertTrue(all(r["findings"] == {"MET": 1, "BELOW": 1, "UNKNOWN": 0} for r in done))
        self.assertTrue(all(r["attempts"] == 1 for r in before["tasks"]))
        self.assertFalse(result["authority_granted"])
        self.assertEqual(result["live_mission_finish"], "NOT_EXECUTED")

    def test_explicit_budget_does_not_discard_progress(self):
        batch = self.s.batch()
        for limit in (True, -1, 0, 1.5, 6):
            with self.assertRaisesRegex(Refusal, "INVALID_BUDGET"):
                batch.advance(limit=limit)
        first = batch.advance(limit=2)
        self.assertEqual((first["boundary"], first["unattempted"]), ("YIELD", 3))
        again = batch.advance()
        self.assertEqual([r["priority"] for r in again["steps"]], [20, 80, 10])
        self.assertEqual((again["blocked"], again["consumed"]), (first["blocked"], 4))

    def test_stop_halts_and_resume_is_never_issued_by_dispatch(self):
        batch = self.s.batch()
        self.db.stop()
        with patch.object(self.sup, "admit_next", side_effect=AssertionError("planner on stop")):
            before = self.db.status()
            self.assertEqual(batch.advance()["boundary"], "STOP")
            self.assertEqual(before, self.db.status())
        self.db.stop(value=False)
        self.assertEqual(batch.advance(limit=1)["steps"][0]["priority"], 90)

    def test_project_stop_does_not_freeze_other_projects(self):
        batch = self.s.batch()
        first = batch.advance(limit=1)
        self.db.stop("analysis")
        other = batch.advance()
        self.assertEqual(other["boundary"], "PROJECTS_STOPPED")
        self.assertEqual([step["priority"] for step in other["steps"]], [50, 20, 10])
        self.assertEqual(first["steps"][0]["priority"], 90)
        self.db.stop("analysis", False)
        self.assertEqual([step["priority"] for step in batch.advance()["steps"]], [80])

    def test_short_global_stop_pauses_even_after_resume_before_next_turn(self):
        batch = self.s.batch()
        cycle = self.sup.cycle

        def interrupted(**kwargs):
            result = cycle(**kwargs)
            self.db.stop()
            self.db.stop(value=False)
            return result

        with patch.object(self.sup, "cycle", side_effect=interrupted):
            report = batch.advance()
        self.assertEqual(report["boundary"], "STOP")
        self.assertEqual([s["priority"] for s in report["steps"]], [90])
        self.assertEqual([s["priority"] for s in batch.advance(limit=1)["steps"]], [50])

    def test_lost_ack_after_commit_never_produces_a_second_lease(self):
        batch = self.s.batch()
        cycle = self.sup.cycle

        def drop(**kwargs):
            cycle(**kwargs)
            raise OSError("closed local channel")

        with patch.object(self.sup, "cycle", side_effect=drop):
            with self.assertRaises(OSError):
                batch.advance()
        state = self.db.status()
        self.assertEqual(len(state["receipts"]), 1)
        with self.assertRaisesRegex(Refusal, "RECONCILIATION_REQUIRED"):
            batch.advance()
        with self.assertRaisesRegex(Refusal, "FRESH_QUEUE_REQUIRED"):
            self.s.batch()
        self.assertEqual(state, self.db.status())

    def test_manifest_drift_before_next_admission_latches(self):
        batch = self.s.batch()
        batch.advance(limit=1)
        previous = self.db.status()
        repo = self.s.memories[1].gitdir.parent
        git(repo, "commit", "--allow-empty", "-qm", "changed synthetic revision")
        with self.assertRaisesRegex(Refusal, "HEAD_DRIFT"):
            batch.advance()
        self.assertEqual(previous, self.db.status())
        with self.assertRaisesRegex(Refusal, "RECONCILIATION_REQUIRED"):
            batch.advance()

    def test_tampered_result_stops_pass_even_with_valid_local_receipt(self):
        batch = self.s.batch()
        cycle = self.sup.cycle

        def stale(**kwargs):
            result = cycle(**kwargs)
            result["brief_html"] += "wrong"
            return result

        with patch.object(self.sup, "cycle", side_effect=stale):
            with self.assertRaisesRegex(Refusal, "BATCH_RESULT_DRIFT"):
                batch.advance()
        self.assertEqual(len(self.db.status()["tasks"]), 1)
        with self.assertRaisesRegex(Refusal, "RECONCILIATION_REQUIRED"):
            batch.advance()

    def test_removed_review_stops_remaining_pass(self):
        b = self.s.batch()
        b.advance(limit=1)
        with self.db.tx():
            self.db.db.execute("DELETE FROM events WHERE kind='D04_FIXTURE_REVIEWED'")
        with self.assertRaises(Refusal):
            b.advance()
        self.assertEqual(len(self.db.status()["tasks"]), 1)

    def test_disjoint_catalog_required_before_admission(self):
        with self.assertRaisesRegex(Refusal, "CATALOG_MISMATCH"):
            FixtureBatch(self.sup, tuple(self.s.orders[:-1]))
        with self.assertRaisesRegex(Refusal, "DUPLICATE_ORDER"):
            FixtureBatch(self.sup, tuple(self.s.orders * 2))
        one, two = self.s.orders[:2]
        auth = self.s.resolve(two.project, two.task_id)
        shared = json.loads(self.s.resolve(one.project, one.task_id).request)["manifest"][1]
        rows = [json.loads(auth.request)["manifest"][0], shared]
        request = encoded(dict(json.loads(auth.request), manifest=rows))
        envelope = encoded(dict(json.loads(auth.envelope), sources=rows,
                                manifest_blob=oid(encoded(rows)), request_digest=digest(request)))
        self.s.authorizations[two.project, two.task_id] = Authorization(request, envelope)
        self.s.orders[1] = replace(two, request_digest=digest(request), envelope_sha256=digest(envelope))
        with self.assertRaisesRegex(Refusal, "DEPENDENCY_UNRESOLVED"):
            self.s.batch()
        self.assertFalse(self.db.status()["tasks"])

    def test_no_fresh_batch_from_restored_database(self):
        self.s.batch().advance(limit=1)
        with Store(self.s.db, self.s.cache) as second:
            with self.assertRaisesRegex(Refusal, "FIXTURE_ONLY"):
                FixtureBatch(Supervisor(second, self.s.memories), tuple(self.s.orders))

    def test_other_worker_cannot_be_silently_adopted(self):
        batch = self.s.batch()
        with Store(self.s.db, self.s.cache) as second:
            other = Supervisor(second, self.s.memories)
            other.admit_next()
        state = self.db.status()
        with self.assertRaisesRegex(Refusal, "STATE_DIVERGED"):
            batch.advance()
        self.assertEqual(state, self.db.status())
        self.assertEqual(state["tasks"][0]["status"], "PENDING")

    def test_owner_thread_and_deterministic_backend_only(self):
        batch = self.s.batch()
        with ThreadPoolExecutor(max_workers=1) as pool:
            with self.assertRaisesRegex(Refusal, "OWNER_ONLY"):
                pool.submit(batch.advance).result()
        self.sup.backend = object()
        with self.assertRaisesRegex(Refusal, "BINDING_LOST"):
            batch.advance()
        self.assertFalse(self.db.status()["tasks"])

    def test_orders_rechecked_before_another_admission(self):
        batch = self.s.batch()
        batch.advance(limit=1)
        previous = self.db.status()
        pending = self.s.orders[2]
        del self.s.authorizations[pending.project, pending.task_id]
        with self.assertRaisesRegex(Refusal, "BUNDLE_AUTHORIZATION_UNAVAILABLE"):
            batch.advance()
        self.assertEqual(self.db.status(), previous)
        with self.assertRaisesRegex(Refusal, "RECONCILIATION_REQUIRED"):
            batch.advance()

    def test_global_stop_between_admission_and_claim_never_falls_back_to_generic(self):
        batch = self.s.batch()
        admitted = self.sup.admit_next

        def interrupted(**kwargs):
            result = admitted(**kwargs)
            self.db.stop()
            self.db.stop(value=False)
            return result

        with patch.object(self.sup, "admit_next", side_effect=interrupted):
            with self.assertRaisesRegex(Refusal, "STOP_DURING_ADMISSION"):
                batch.advance()
        state = self.db.status()
        self.assertEqual([(t["status"], t["attempts"]) for t in state["tasks"]], [("PENDING", 0)])
        self.assertFalse(state["receipts"])
        with self.assertRaisesRegex(Refusal, "RECONCILIATION_REQUIRED"):
            batch.advance()

    def test_stop_during_live_review_never_retries_that_task(self):
        from jarvis import m06_review
        batch = self.s.batch()
        review = m06_review.review

        def interrupted(**kwargs):
            report = review(**kwargs)
            self.db.stop()
            return report

        with patch.object(m06_review, "review", side_effect=interrupted):
            result = batch.advance()
        self.assertEqual(result["boundary"], "STOP")
        self.assertEqual(len(result["blocked"]), 1)
        self.assertEqual(result["steps"][0]["reason"], "STOP_EFFECT_OUTCOME_UNKNOWN")
        self.assertFalse(self.db.status()["receipts"])
        self.assertEqual(batch.advance()["steps"], [])
        self.db.stop(value=False)
        after = batch.advance()
        self.assertEqual([x["priority"] for x in after["steps"]], [50, 20, 80, 10])
        self.assertEqual(len(after["blocked"]), 2)
        self.assertEqual(after["consumed"], 3)
        self.assertTrue(all(t["attempts"] == 1 for t in self.db.status()["tasks"]))

    def test_no_block_in_control_with_all_annexes_cited(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = Scenario(Path(tmp), missing_evidence=False)
            with s.store:
                batch = s.batch()
                result = batch.advance()
                self.assertEqual(result["blocked"], [])
                self.assertEqual((result["consumed"], result["unattempted"]), (5, 0))
                self.assertEqual([step["priority"] for step in result["steps"]], [90, 50, 20, 80, 10])
                self.assertEqual(batch.advance()["steps"], [])

    def test_comparison_not_requested_by_first_order_is_not_inferred(self):
        self.s.orders[0] = replace(self.s.orders[0], compare_all=False, minimum_contents=None)
        result = self.s.batch().advance(limit=1)
        self.assertEqual(result["consumed"], 1)
        self.assertNotIn("findings", result["steps"][0])


if __name__ == "__main__":
    unittest.main()
