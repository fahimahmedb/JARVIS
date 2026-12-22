"""Conditional DEV routing is driven by current reviewed evidence, not prose."""
from dataclasses import replace
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from jarvis import dashboard
from jarvis.core import Refusal
from jarvis.document_batch_fixture import FixtureBatch
from jarvis.document_findings_policy import ConditionalPrerequisite, RequiresFinding
from jarvis.document_observation_budget import ObservationBudget
from tools.m03_adaptive_dev import fixture


class Adaptive(unittest.TestCase):
    def live(self, case):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        s, rule = fixture(Path(temp.name), case)
        self.addCleanup(s.store.close)
        return s, rule

    def batch(self, source, rule, **options):
        return FixtureBatch(source.supervisor, tuple(source.orders), conditional_prerequisites=(rule,), **options)

    def nominations(self, s, task_id):
        return [r[0] for r in s.store.db.execute(
            "SELECT kind FROM events WHERE task_id=? ORDER BY seq", (task_id,))]

    def priorities(self, report):
        return [step["priority"] for step in report["steps"]]

    def test_discovered_requirement_activates_one_optional_real_development_task(self):
        s, rule = self.live("required")
        b = self.batch(s, rule)
        first = b.advance(limit=1)
        self.assertEqual(self.priorities(first), [80])
        self.assertFalse(self.nominations(s, rule.source_task_id))
        self.assertFalse(self.nominations(s, rule.dependent_task_id))
        later = b.advance()
        self.assertEqual(self.priorities(later), [50, 20, 100, 10, 90])
        self.assertEqual(self.nominations(s, rule.source_task_id).count("LEASED"), 1)
        self.assertEqual(self.nominations(s, rule.dependent_task_id).count("LEASED"), 1)
        self.assertEqual(later["unattempted"], 0)
        self.assertEqual(later["skipped_by_condition"], [])
        self.assertEqual(b.advance()["steps"], [])

    def test_current_negative_allows_dependent_without_wasting_optional_step(self):
        s, rule = self.live("not_required")
        report = self.batch(s, rule).advance()
        self.assertEqual(self.priorities(report), [80, 50, 20, 90, 10])
        self.assertEqual(report["boundary"], "NO_REQUIRED_FIXTURE_WORK")
        self.assertEqual(report["skipped_by_condition"], [rule.source_task_id])
        self.assertEqual(report["withheld_by_dependency"], {})
        self.assertFalse(self.nominations(s, rule.source_task_id))
        self.assertEqual(self.nominations(s, rule.dependent_task_id).count("LEASED"), 1)

    def test_unknown_does_not_infer_absence_of_additional_work(self):
        s, rule = self.live("unknown")
        report = self.batch(s, rule).advance()
        self.assertEqual(self.priorities(report), [80, 50, 20, 10])
        self.assertEqual(report["withheld_by_dependency"], {
            rule.source_task_id: "DISCOVERY_UNKNOWN", rule.dependent_task_id: "DISCOVERY_UNKNOWN"})
        self.assertEqual(report["boundary"], "DEPENDENCY_NOT_MET")
        self.assertEqual(report["skipped_by_condition"], [])
        self.assertFalse(self.nominations(s, rule.source_task_id))
        self.assertFalse(self.nominations(s, rule.dependent_task_id))

    def test_current_negative_cannot_be_used_after_the_detector_is_withdrawn(self):
        s, rule = self.live("not_required")
        b = self.batch(s, rule)
        self.assertEqual(self.priorities(b.advance(limit=1)), [80])
        detector = next(o for o in s.orders if o.task_id == rule.detector_task_id)
        del s.authorizations[(detector.project, detector.task_id)]
        report = b.advance()
        self.assertEqual(self.priorities(report), [50, 20, 10])
        self.assertEqual(report["withheld_by_dependency"], {k: "DISCOVERY_STALE" for k in (
            rule.source_task_id, rule.dependent_task_id)})
        self.assertEqual(report["skipped_by_condition"], [])

    def test_added_check_below_threshold_does_not_close_the_dependent(self):
        s, rule = self.live("required")
        rule = replace(rule, source_literal="action")
        result = self.batch(s, rule).advance()
        self.assertEqual(self.priorities(result), [80, 50, 20, 100, 10])
        self.assertEqual(result["withheld_by_dependency"][rule.dependent_task_id], "PREREQUISITE_BELOW")
        self.assertFalse(self.nominations(s, rule.dependent_task_id))

    def test_stop_after_review_never_licenses_the_optional_result(self):
        s, rule = self.live("required")
        b = self.batch(s, rule)
        real = dashboard.render_consultation
        project = s.orders[0].project

        def stop_in_extra(*args, **kwargs):
            result = real(*args, **kwargs)
            if kwargs["selection"]["task_id"] == rule.source_task_id:
                s.store.stop(project)
            return result

        with patch.object(dashboard, "render_consultation", side_effect=stop_in_extra):
            result = b.advance()
        self.assertEqual(self.priorities(result), [80, 50, 20, 100, 10])
        self.assertNotIn("D04_FIXTURE_RENDERED", self.nominations(s, rule.source_task_id))
        self.assertFalse(self.nominations(s, rule.dependent_task_id))
        s.store.stop(project, False)
        after = b.advance()
        self.assertFalse(after["steps"])
        self.assertEqual(after["withheld_by_dependency"][rule.dependent_task_id], "DISCOVERY_STALE")

    def test_predeclared_adaptation_never_exceeds_the_observation_budget(self):
        s, rule = self.live("required")
        b = self.batch(s, rule, observation_budget=ObservationBudget(10, 2))
        end = b.advance()
        self.assertEqual(self.priorities(end), [80, 50])
        self.assertEqual(end["observation_budget"]["available"], 0)
        self.assertEqual(end["observation_budget"]["withheld"][rule.source_task_id], 4)
        self.assertEqual(end["withheld_by_dependency"][rule.dependent_task_id], "PREREQUISITE_NOT_REVIEWED")
        self.assertFalse(self.nominations(s, rule.source_task_id))
        self.assertFalse(self.nominations(s, rule.dependent_task_id))

    def test_union_of_possible_branches_has_to_be_acyclic_and_scoped(self):
        s, rule = self.live("required")
        with self.assertRaisesRegex(Refusal, "BATCH_DEPENDENCY_CYCLE"):
            self.batch(s, rule, requirements=(RequiresFinding(rule.dependent_task_id, rule.detector_task_id,
                                                               "confirmed"),))
        for bad in (replace(rule, detector_task_id=rule.source_task_id),
                    replace(rule, dependent_task_id=s.orders[3].task_id),
                    replace(rule, source_task_id="0" * 64), replace(rule, detector_literal="NOT_QUERIED")):
            with self.assertRaisesRegex(Refusal, "BATCH_(CONDITIONAL|DEPENDENCY)_SCOPE"):
                self.batch(s, bad)
        with self.assertRaisesRegex(Refusal, "BATCH_CONDITIONAL_SCOPE"):
            FixtureBatch(s.supervisor, tuple(s.orders), conditional_prerequisites=(rule, rule))
        self.assertFalse(s.store.status()["tasks"])

    def test_cli_exercises_all_three_branches(self):
        result = subprocess.run([sys.executable, "-S", "-B", "-m", "tools.m03_adaptive_dev"],
                                cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True, timeout=45)
        self.assertEqual(result.returncode, 0, result.stderr)
        matrix = json.loads(result.stdout)
        for tag, leases in (("required", (1, 1)), ("not_required", (0, 1)), ("unknown", (0, 0))):
            scenario = matrix[tag]
            self.assertEqual((scenario["extra_leases"], scenario["dependent_leases"]), leases)
            self.assertTrue(scenario["app_in_control"])
            self.assertFalse(scenario["scope_expanded"])
            self.assertFalse(scenario["real_service"])


if __name__ == "__main__":
    unittest.main()
