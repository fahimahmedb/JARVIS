"""Cross-project recovery check using M03's unmodified five-order fixture."""
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from dev.m06.batch_anchors import STEP_FIELDS, retain_batch_anchor
from jarvis.core import Store, canonical, digest
from jarvis.m06_archive import ARCHIVE_FIELDS, compare_quarantined_copy
from jarvis.m06_review import ReviewError
from jarvis.model import strict_json
from tools.m03_autonomy_dev import Scenario


def observed_step(step):
    # Synthetic controller-side scope, not a permission provider.
    return dict({k: step[k] for k in STEP_FIELDS if k in step},
                authority_current=True, stop=False)


class ProjectChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scratch = TemporaryDirectory(prefix="m06-batch-")
        cls.addClassCleanup(scratch.cleanup)
        cls.root = Path(scratch.name)
        cls.s = Scenario(cls.root)
        cls.addClassCleanup(cls.s.store.close)
        cls.orders = {o.task_id: o for o in cls.s.orders}
        batch = cls.s.batch()
        result = batch.advance()
        if result["authority_granted"] is not False or result["live_mission_finish"] != "NOT_EXECUTED":
            raise ValueError("fixture scope")
        cls.good = [r for r in result["steps"] if r["status"] == "DONE_VERIFIED"]
        cls.blocked, = [r for r in result["steps"] if r["status"] == "BLOCK"]
        cls.pair = [r for r in cls.good if r["project"] == "analysis"]
        if len(cls.pair) != 2 or len(cls.good) != 4 or len(cls.orders) != 5:
            raise ValueError("fixture shape")
        cls.original = digest(cls.s.db.read_bytes())
        cls.records = {}
        for step in cls.good:
            order = cls.orders[step["task_id"]]
            retained = retain_batch_anchor(cls.s.store, order=order,
                                           current=lambda p, t: observed_step(step))
            cls.records[(order.project, order.task_id)] = canonical(retained)

    def setUp(self):
        path = self.s.store.backup(self.root / (self._testMethodName + ".sqlite"))
        self.copy = Store(path, self.root / "no-fixtures")
        self.addCleanup(self.copy.close)

    def tearDown(self):
        self.assertEqual(self.original, digest(self.s.db.read_bytes()))
        self.assertEqual(self.s.store.db.execute(
            "SELECT count(*) FROM events WHERE kind='LEASED'").fetchone()[0], 5)

    def compare(self, step, grant=None):
        def outside(p, t):
            identity = (p, t) if grant is None else (grant["project"], grant["task_id"])
            row = strict_json(self.records[identity])
            return dict(row, authority_current=True, stop=False, quarantined=True,
                        lease_invalidated=True, post_snapshot_effects="RECONCILED")
        return compare_quarantined_copy(self.copy, project=step["project"],
                                        task_id=step["task_id"], current=outside)

    def test_four_quarantined_receipts_no_transfer_of_text_or_rights(self):
        self.assertEqual({p for p, _ in self.records}, {"analysis", "integration", "operations"})
        self.assertEqual(len(self.records), 4)
        for step in self.good:
            kept = self.records[step["project"], step["task_id"]]
            self.assertEqual(set(strict_json(kept)), set(ARCHIVE_FIELDS))
            self.assertEqual(self.compare(step), dict(status="DEV_ARCHIVE_MATCH_ONLY",
                                                      resume_allowed=False, replay_allowed=False,
                                                      authority_granted=False))

    def test_block_cannot_be_promoted_or_borrow_sibling_receipt(self):
        blocked = self.blocked
        self.assertNotIn((blocked["project"], blocked["task_id"]), self.records)
        with self.assertRaises(ReviewError):
            retain_batch_anchor(self.s.store, order=self.orders[blocked["task_id"]],
                                current=lambda p, t: observed_step(blocked))
        sibling, = (r for r in self.good if r["project"] == blocked["project"])
        self.assertFalse(self.compare(sibling)["resume_allowed"])
        with self.assertRaises(ReviewError):
            self.compare(blocked, grant=sibling)

    def test_restore_cannot_self_enroll_even_with_the_original_ack(self):
        row = self.good[0]
        with self.assertRaisesRegex(ReviewError, "M06_ORIGINAL_CONTROLLER_REQUIRED"):
            retain_batch_anchor(self.copy, order=self.orders[row["task_id"]],
                                current=lambda p, t: observed_step(row))

    def test_other_project_and_other_task_are_not_substitutes(self):
        first, second = self.pair
        outside = next(r for r in self.good if r["project"] != first["project"])
        for wrong in (outside, second):
            with self.assertRaises(ReviewError):
                self.compare(first, grant=wrong)
            with self.assertRaises(ReviewError):
                retain_batch_anchor(self.s.store, order=self.orders[first["task_id"]],
                                    current=lambda p, t: observed_step(wrong))
            drift = dict(observed_step(first), archive_sha256=wrong["archive_sha256"])
            with self.assertRaises(ReviewError):
                retain_batch_anchor(self.s.store, order=self.orders[first["task_id"]],
                                    current=lambda p, t: drift)

    def test_current_order_includes_presentation_and_request(self):
        first, second = self.pair
        order = self.orders[first["task_id"]]
        for changed in (dict(objective_version=True), dict(minimum_contents=1),
                        dict(compare_all=False), dict(selected_path=self.orders[second["task_id"]].selected_path),
                        dict(resolve=lambda p, t: None)):
            with self.assertRaises(ReviewError):
                retain_batch_anchor(self.s.store, order=replace(order, **changed),
                                    current=lambda p, t: observed_step(first))

    def test_lost_ack_or_intervening_stop_must_not_release_an_anchor(self):
        row = self.good[0]
        for change in (dict(stop=True), dict(authority_current=1), dict(extra="not requested"),
                       dict(archive_sha256="b"*64), dict(review_sha256="e"*64)):
            replies = iter([observed_step(row), dict(observed_step(row), **change)])
            with self.assertRaises(ReviewError):
                retain_batch_anchor(self.s.store, order=self.orders[row["task_id"]],
                                    current=lambda p, t: next(replies))

    def test_stop_preserved_without_freezing_unrelated_tasks(self):
        self.copy.stop("analysis")
        self.copy.stop("analysis", False)
        for row in self.good:
            if row["project"] == "analysis":
                with self.assertRaisesRegex(ReviewError, "M06_STOP_AFTER_REVIEW"):
                    self.compare(row)
            else:
                self.assertFalse(self.compare(row)["authority_granted"])


if __name__ == "__main__":
    unittest.main()
