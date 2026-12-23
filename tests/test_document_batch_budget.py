"""Verify bounded DEV planning and actual reader usage, not external quotas."""
from dataclasses import replace
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from jarvis import m04_mission
from jarvis.core import Refusal
from jarvis.document_batch_fixture import FixtureBatch
from jarvis.document_findings_policy import RequiresFinding
from jarvis.document_observation_budget import ObservationAllowance, ObservationBudget
from tools.m03_autonomy_dev import Scenario


class Budget(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.s = Scenario(Path(work.name), extra_first_annex=81_920)
        self.db = self.s.store
        self.addCleanup(self.db.close)
        self.sup = self.s.supervisor
        self.expensive = self.s.orders[0]
        self.parent = self.s.orders[1]

    def batch(self, total, reserved=2, **options):
        return FixtureBatch(self.sup, tuple(self.s.orders),
                            observation_budget=ObservationBudget(total, reserved), **options)

    def test_limit_with_reserve_uses_cheaper_exact_work(self):
        b = self.batch(10)
        before = self.db.status()
        with patch.object(m04_mission, "consume_profiled", wraps=m04_mission.consume_profiled) as used:
            result = b.advance()
        self.assertFalse(before["tasks"])
        self.assertEqual(used.call_count, 2)
        self.assertEqual(result["boundary"], "OBSERVATION_LIMIT")
        self.assertEqual(result["unattempted"], 3)
        self.assertEqual([x["priority"] for x in result["steps"]], [80, 50])
        self.assertEqual([x["observations_charged"] for x in result["steps"]], [4, 4])
        self.assertEqual(result["observation_budget"]["withheld"][self.expensive.task_id], 9)
        self.assertEqual(result["observation_budget"]["available"], 0)
        self.assertEqual(result["observation_budget"]["charged"], 8)
        self.assertEqual(result["observation_budget"]["reserved"], 2)
        self.assertEqual(result["steps"][1]["observation"], "UNKNOWN")
        self.assertEqual(len(result["blocked"]), 1)
        self.assertNotIn("observations", result["steps"][1])
        self.assertIsNone(self.db.claim("no_fallback"))
        self.assertEqual(b.advance()["steps"], [])

    def test_exact_capacity_keeps_original_priority(self):
        result = self.batch(11).advance()
        self.assertEqual(len(result["steps"]), 1)
        step = result["steps"][0]
        self.assertEqual((step["priority"], step["observations"], step["observations_charged"]), (90, 9, 9))
        self.assertEqual(result["observation_budget"]["available"], 0)

    def test_zero_effect_budget_does_not_exercise_the_reader_or_admit(self):
        with patch.object(self.sup, "admit_next", side_effect=AssertionError("planner on no budget")), \
                patch.object(m04_mission, "consume_profiled", side_effect=AssertionError("reader on no budget")):
            before = self.db.status()
            result = self.batch(2).advance()
            self.assertEqual(self.db.status(), before)
        self.assertEqual((result["boundary"], result["steps"]), ("OBSERVATION_LIMIT", []))
        self.assertEqual(result["observation_budget"]["charged"], 0)

    def test_resume_of_the_same_pass_does_not_refill_or_refund(self):
        b = self.batch(10)
        start = b.advance(limit=1)
        self.assertEqual(start["boundary"], "YIELD")
        self.assertEqual(start["observation_budget"]["available"], 4)
        later = b.advance(limit=1)
        self.assertEqual(later["steps"][0]["status"], "BLOCK")
        self.assertEqual(later["observation_budget"]["available"], 0)
        after = b.advance()
        self.assertEqual(after["steps"], [])
        self.assertEqual(after["observation_budget"]["charged"], 8)

    def test_no_overrun_even_if_local_caller_asks_again(self):
        b = self.batch(11)
        consume = m04_mission.consume_profiled
        observed = []
        memory = self.s.memories[0]
        read_document = memory.read_document

        def read(grant, path):
            observed.append(path)
            return read_document(grant, path)

        def extra(bound, authorize, **args):
            consume(bound, authorize, **args)
            args["reader"](bound._admission.grant, bound.describe()["sources"][0].path)

        with patch.object(memory, "read_document", side_effect=read), \
                patch.object(m04_mission, "consume_profiled", side_effect=extra):
            result = b.advance()
        self.assertEqual(len(observed), 9)
        self.assertEqual(result["steps"][0]["status"], "BLOCK")
        self.assertEqual(result["observation_budget"]["charged"], 9)
        self.assertFalse(self.db.status()["receipts"])

    def test_budget_pin_mismatch_declines_before_the_first_lease(self):
        self.assertEqual(self.sup.admit_next()["task_id"], self.expensive.task_id)
        bad = replace(self.expensive, observation_allowance=ObservationAllowance(1, "0" * 64))
        before = self.db.status()
        with self.assertRaisesRegex(Refusal, "D04_ALLOWANCE_CHANGED"):
            self.sup.cycle(fixture_mission=bad)
        self.assertEqual(self.db.status(), before)
        self.assertIsNone(self.db.db.execute("SELECT seq FROM events WHERE kind='LEASED'").fetchone())

    def test_dependencies_and_budget_must_both_allow_work(self):
        rule = RequiresFinding(self.parent.task_id, self.expensive.task_id, "confirmed")
        b = self.batch(10, requirements=(rule,))
        head = b.advance(limit=1)
        self.assertEqual(head["steps"][0]["priority"], 80)
        self.assertNotIn(self.expensive.task_id, head["withheld_by_dependency"])
        self.assertEqual(head["observation_budget"]["withheld"][self.expensive.task_id], 9)
        end = b.advance()
        self.assertEqual(end["steps"][0]["priority"], 50)
        self.assertEqual(end["observation_budget"]["available"], 0)
        self.assertIsNone(self.db.db.execute("SELECT id FROM tasks WHERE id=?", (self.expensive.task_id,)).fetchone())

    def test_bad_values_and_external_allowance_are_not_admitted(self):
        for total, reserve in ((True, 1), (10.0, 0), (3, 4), (0, -1), (25_601, 0)):
            with self.assertRaisesRegex(Refusal, "BATCH_OBSERVATION_BUDGET"):
                self.batch(total, reserve)
        bad = replace(self.expensive, observation_allowance=ObservationAllowance(9, "0" * 64))
        with self.assertRaisesRegex(Refusal, "BATCH_ORDERS"):
            FixtureBatch(self.sup, (bad, *self.s.orders[1:]), observation_budget=ObservationBudget(11, 2))
        self.assertEqual(self.db.status()["tasks"], [])

    def test_stop_never_causes_budgeted_work_to_be_admitted(self):
        b = self.batch(10)
        self.db.stop()
        result = b.advance()
        self.assertEqual(result["boundary"], "STOP")
        self.assertEqual(result["observation_budget"]["charged"], 0)
        self.assertEqual(self.db.status()["tasks"], [])

    def test_command(self):
        cmd = [sys.executable, "-S", "-B", "-m", "tools.m03_budget_dev"]
        p = subprocess.run(cmd, cwd=Path(__file__).resolve().parents[1], capture_output=True,
                           text=True, timeout=40)
        self.assertEqual(p.returncode, 0, p.stderr)
        output = json.loads(p.stdout)
        for key, times in (("local_cap_10", 2), ("local_cap_11", 1)):
            case = output[key]
            self.assertEqual(case["leases"], times)
            self.assertFalse(case["runtime_quota_measured"])
            self.assertEqual(case["fresh_after_repeat"], 0)
            self.assertEqual(case["budget"]["total"] - case["budget"]["charged"], 2)


if __name__ == "__main__":
    unittest.main()
