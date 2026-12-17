"""DEV R3 status evidence from the real local M03 autonomous pass."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from dev.m05 import r3_blocked as view
from jarvis import dashboard
from jarvis.core import Store, Refusal, digest
from jarvis.document_service import read_fixture_receipt
from jarvis.model import strict_json
from tools.m03_autonomy_dev import Scenario


def fixture():
    with tempfile.TemporaryDirectory(prefix="m05-r3-block-") as directory:
        s = Scenario(Path(directory))
        blocked, = (o for o in s.orders if o.project == "integration" and o.selected_path == "brief-50.txt")
        complete, = (o for o in s.orders if o.project == "integration" and o.selected_path == "brief-10.txt")
        rendered = []
        real = dashboard.render_consultation

        def observe(selected, **options):
            result = real(selected, **options)
            if options["selection"]["task_id"] == complete.task_id:
                raw = selected["projection"].encode("utf-8")
                rendered.append(dict(task_id=complete.task_id, document=strict_json(raw),
                                     document_sha256=digest(raw),
                                     review_sha256=options["expected_review_sha256"]))
            return result

        with s.store:
            with patch.object(dashboard, "render_consultation", side_effect=observe):
                result = s.batch().advance()
            good, = rendered
            assert result["blocked"] == [blocked.task_id] and result["consumed"] == 4
            hold, = (row for row in result["steps"] if row["task_id"] == blocked.task_id)
            nominal, = (row for row in result["steps"] if row["task_id"] == complete.task_id)
            status = s.store.status()
            row, = (row for row in status["tasks"] if row["id"] == blocked.task_id)
            action = dict(project=blocked.project, task_id=blocked.task_id, batch_record=hold, stored_task=row)
            fields = view.blocked_review_fields(**action)
            assert all(receipt["task_id"] != blocked.task_id for receipt in status["receipts"])
            assert good["review_sha256"] == nominal["review_sha256"]
            clean, = (row for row in status["tasks"] if row["id"] == complete.task_id)
            good["raw_task"] = [clean["id"],clean["status"],clean["generation"],clean["reason"],None]
            count = status["event_count"]
        with Store(s.db, s.cache) as reopened:
            anchor = read_fixture_receipt(reopened, complete.task_id, expected_anchor=nominal["archive_sha256"])
            assert anchor["review_sha256"] == good["review_sha256"] and not anchor["resume_allowed"]
            assert reopened.status()["event_count"] == count
        return dict(case="M05_R3_SYNTHETIC_REVIEW_UNKNOWN_ONLY", project=blocked.project,
                    blocked=fields, completed=good, turns=[r["task_id"] for r in result["steps"]],
                    events=count), action


class ReviewGate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.case, cls.action = fixture()

    def test_exact_status_not_a_document_or_closure(self):
        tested = view.blocked_review_fields(**self.action)
        self.assertEqual(tested, self.case["blocked"])
        self.assertEqual(tested["raw_tasks"][0][1], "BLOCK")
        self.assertEqual(tested["document_notice"], view.NOTICE)
        self.assertIsNone(tested["document"])
        self.assertIsNone(tested["document_sha256"])
        self.assertNotEqual(tested["raw_tasks"][0][0], self.case["completed"]["task_id"])

    def test_unknown_status_cannot_borrow_a_row_or_claim_completion(self):
        changes = [
            ("project", "analysis"), ("task_id", self.case["completed"]["task_id"]),
            ("batch_record", {**self.action["batch_record"], "stage":"M04"}),
            ("batch_record", {**self.action["batch_record"], "observation":"LIVE"}),
            ("batch_record", {**self.action["batch_record"], "document":self.case["completed"]["document"]}),
            ("stored_task", {**self.action["stored_task"], "generation":True}),
            ("stored_task", {**self.action["stored_task"], "status":"DONE_VERIFIED"}),
            ("stored_task", {**self.action["stored_task"], "reason":"DOCUMENT_NOT_REQUESTED"}),
            ("stored_task", {**self.action["stored_task"], "attempts":2}),
        ]
        for k, value in changes:
            with self.subTest(k=k), self.assertRaisesRegex(Refusal, "^R3_REVIEW_BLOCK_UNAVAILABLE$"):
                view.blocked_review_fields(**dict(deepcopy(self.action), **{k:value}))


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Run this DEV fixture without optimisation")
    if sys.argv[1:] == ["--fixture"]:
        print(json.dumps(fixture()[0], ensure_ascii=False, separators=(",", ":")), end="")
    else:
        unittest.main()
