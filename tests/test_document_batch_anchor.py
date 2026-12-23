"""Only the original fixture controller can acknowledge one scoped archive."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from jarvis.core import Refusal
from jarvis.document_batch_fixture import BATCH_ARCHIVE_FIELDS
from jarvis.m06_archive import ARCHIVE_FIELDS
from tools.m03_autonomy_dev import Scenario


class AnchorTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.s = Scenario(Path(temp.name))
        self.db = self.s.store
        self.addCleanup(self.db.close)
        self.b = self.s.batch()
        self.go = self.b.advance

    def anchor(self, row, **overrides):
        args = dict(project=row["project"], task_id=row["task_id"],
                    expected_archive_sha256=row.get("archive_sha256", "0" * 64))
        return self.b.retain_archive_anchor(**dict(args, **overrides))

    def test_scoped_positive_and_unreturned_negative(self):
        steps = self.go()["steps"]
        first, blocked, next_one = steps[:3]
        self.assertEqual(BATCH_ARCHIVE_FIELDS, ARCHIVE_FIELDS)
        for key in ("profiled_fence_sha256", "request_digest", "owner", "objective_version", "generation"):
            self.assertNotIn(key, first)
            self.assertNotIn(key, blocked)
        match = self.anchor(first)
        self.assertEqual(set(match), set(ARCHIVE_FIELDS))
        self.assertTrue(all(match[k] == first[k] for k in (
            "project", "task_id", "attempt_id", "archive_sha256", "review_sha256")))
        match["attempt_id"] = "0" * 64
        self.assertEqual(self.anchor(first)["attempt_id"], first["attempt_id"])
        for row, changes in ((first, {"project": next_one["project"]}),
                             (first, {"expected_archive_sha256": next_one["archive_sha256"]}),
                             (blocked, {"expected_archive_sha256": first["archive_sha256"]})):
            with self.assertRaisesRegex(Refusal, "^BATCH_ARCHIVE_UNAVAILABLE$"):
                self.anchor(row, **changes)

    def test_stop_then_resume_revokes_old_ack_in_only_the_stopped_project(self):
        steps = self.go()["steps"]
        a, b = steps[0], steps[2]
        self.db.stop(a["project"])
        self.db.stop(a["project"], False)
        with self.assertRaisesRegex(Refusal, "ARCHIVE_UNAVAILABLE"):
            self.anchor(a)
        self.assertEqual(self.anchor(b)["archive_sha256"], b["archive_sha256"])
        self.db.stop()
        self.db.stop(value=False)
        with self.assertRaisesRegex(Refusal, "ARCHIVE_UNAVAILABLE"):
            self.anchor(b)

    def test_replaced_authority_refused_without_pub_record_change(self):
        step = self.go(limit=1)["steps"][0]
        key = step["project"], step["task_id"]
        old = self.s.authorizations[key]
        self.s.authorizations[key] = replace(old, envelope=b"{}")
        before = self.db.status()
        with self.assertRaisesRegex(Refusal, "ARCHIVE_UNAVAILABLE"):
            self.anchor(step)
        self.assertEqual(before, self.db.status())

    def test_other_thread_cannot_retain(self):
        step = self.go(limit=1)["steps"][0]
        with ThreadPoolExecutor(max_workers=1) as pool:
            with self.assertRaisesRegex(Refusal, "ARCHIVE_UNAVAILABLE"):
                pool.submit(self.anchor, step).result()

    def test_relabelled_result_cannot_create_anchor(self):
        original = self.s.supervisor.cycle
        def wrong(**kwargs):
            result = original(**kwargs)
            result["document_observation"]["profiled_fence_sha256"] = "0" * 64
            return result
        with patch.object(self.s.supervisor, "cycle", side_effect=wrong):
            with self.assertRaisesRegex(Refusal, "BATCH_ACK_LINEAGE"):
                self.go()

    def test_missing_ack_does_not_retain_from_sqlite(self):
        original = self.s.supervisor.cycle
        def after_commit(**kwargs):
            result = original(**kwargs)
            self.discarded = dict(result["document_observation"])
            raise OSError("closed local result channel")
        with patch.object(self.s.supervisor, "cycle", side_effect=after_commit):
            with self.assertRaises(OSError):
                self.go()
        self.assertEqual(len(self.db.status()["receipts"]), 1)
        with self.assertRaisesRegex(Refusal, "ARCHIVE_UNAVAILABLE"):
            self.anchor(self.discarded)

    def test_published_reopen_command(self):
        p = subprocess.run([sys.executable, "-S", "-B", "-m", "tools.m03_archive_roundtrip_dev"],
                           cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True, timeout=35)
        self.assertEqual(p.returncode, 0, p.stderr)
        proof = json.loads(p.stdout)
        self.assertTrue(proof["reviewed_in_separate_process"])
        self.assertEqual((proof["held_keys"], proof["leases_in_copy"], proof["writes_in_review"]), (10,5,0))
        self.assertEqual(proof["scope"][0], "operations")
        self.assertFalse(any(proof[k] for k in ("fresh_authority", "dispatched", "replayed")))
        self.assertEqual(proof["comparisons"]["matching"], "DEV_ARCHIVE_MATCH_ONLY")
        for key in ("wrong_scope", "wrong_attempt", "no_permission"):
            self.assertEqual(proof["comparisons"][key], "REFUSED")


if __name__ == "__main__":
    unittest.main()
