"""Test one real fixture prerequisite and the unchanged fairness selector."""
from dataclasses import replace
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from jarvis import dashboard
from jarvis.core import Store, Refusal, digest
from jarvis.document_batch_fixture import FixtureBatch
from jarvis.document_bundle_fixture import Authorization, encoded, oid
from jarvis.document_findings_policy import RequiresFinding
from tools.m03_autonomy_dev import Scenario
from jarvis.supervisor import Supervisor


class Dependencies(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.s = Scenario(Path(temp.name))
        self.db = self.s.store
        self.addCleanup(self.db.close)
        self.child, self.parent = self.s.orders[:2]

    def edge(self, term):
        return RequiresFinding(self.parent.task_id, self.child.task_id, term)

    def batch(self, which="confirmed", extra=()):
        return FixtureBatch(self.s.supervisor, tuple(self.s.orders), requirements=(self.edge(which), *extra))

    def events(self, order):
        return [r[0] for r in self.db.db.execute(
            "SELECT kind FROM events WHERE task_id=? ORDER BY seq", (order.task_id,))]

    def dispatches(self, result):
        return [r["priority"] for r in result["steps"]]

    def test_matched_lower_priority_precondition_runs_before_dependent(self):
        b = self.batch()
        sup = self.s.supervisor
        with patch.object(sup, "admit_next", wraps=sup.admit_next) as selection:
            result = b.advance()
        self.assertEqual(self.dispatches(result), [80, 50, 20, 90, 10])
        self.assertNotIn(self.child.task_id, selection.call_args_list[0].kwargs["_fixture_eligible"])
        self.assertIn(self.child.task_id, selection.call_args_list[1].kwargs["_fixture_eligible"])
        self.assertEqual(self.events(self.child).count("LEASED"), 1)
        self.assertEqual(result["unattempted"], 0)
        self.assertEqual(result["withheld_by_dependency"], {})
        self.assertEqual(result["consumed"], 4)
        self.assertFalse(result["authority_granted"])

    def test_successful_local_receipt_is_not_sufficient_evidence(self):
        b = self.batch("action")
        result = b.advance()
        self.assertEqual(self.dispatches(result), [80, 50, 20, 10])
        self.assertEqual(result["steps"][0]["status"], "DONE_VERIFIED")
        self.assertEqual(result["withheld_by_dependency"], {self.child.task_id: "PREREQUISITE_BELOW"})
        self.assertEqual(result["boundary"], "DEPENDENCY_NOT_MET")
        self.assertEqual(result["unattempted"], 1)
        self.assertFalse(self.events(self.child))
        self.assertIsNone(self.db.claim("no_generic_worker"))
        self.assertEqual(b.advance()["steps"], [])

    def replace_parent_queries(self, words):
        k = self.parent.project, self.parent.task_id
        a = self.s.authorizations[k]
        env = json.loads(a.envelope)
        env["sources"][1]["queries"] = words
        req = encoded(dict(json.loads(a.request), manifest=env["sources"]))
        envelope = encoded(dict(env, request_digest=digest(req), manifest_blob=oid(encoded(env["sources"]))))
        self.s.authorizations[k] = Authorization(req, envelope)
        self.parent = self.s.orders[1] = replace(self.parent, request_digest=digest(req),
                                                 envelope_sha256=digest(envelope))

    def test_partial_coverage_is_unknown_and_does_not_unlock(self):
        self.replace_parent_queries(["annex"])
        result = self.batch().advance()
        self.assertEqual(self.dispatches(result), [80, 50, 20, 10])
        self.assertEqual(result["steps"][0]["status"], "DONE_VERIFIED")
        self.assertEqual(result["withheld_by_dependency"], {self.child.task_id: "PREREQUISITE_UNKNOWN"})
        self.assertFalse(self.events(self.child))

    def test_one_missing_citation_is_not_a_usable_prerequisite(self):
        self.replace_parent_queries(["missing"])
        result = self.batch().advance()
        self.assertEqual(self.dispatches(result), [80, 50, 20, 10])
        self.assertEqual(result["steps"][0]["status"], "BLOCK")
        self.assertEqual(result["withheld_by_dependency"], {self.child.task_id: "PREREQUISITE_HAS_NO_RESULT"})
        self.assertFalse(self.events(self.child))

    def test_withdrawn_evidence_blocks_only_the_dependency(self):
        b = self.batch()
        first = b.advance(limit=1)
        self.assertEqual(self.dispatches(first), [80])
        key = self.parent.project, self.parent.task_id
        del self.s.authorizations[key]
        result = b.advance()
        self.assertEqual(self.dispatches(result), [50, 20, 10])
        self.assertEqual(result["withheld_by_dependency"], {self.child.task_id: "PREREQUISITE_STALE"})
        self.assertFalse(self.events(self.child))

    def test_stop_then_resume_does_not_make_old_proof_current(self):
        b = self.batch()
        b.advance(limit=1)
        self.db.stop(self.parent.project)
        self.db.stop(self.parent.project, False)
        result = b.advance()
        self.assertEqual(result["withheld_by_dependency"], {self.child.task_id: "PREREQUISITE_STALE"})
        self.assertEqual(self.dispatches(result), [50, 20, 10])
        self.assertFalse(self.events(self.child))

    def test_revocation_during_dependent_render_no_early_release_or_retry(self):
        b = self.batch()
        real = dashboard.render_consultation
        task = self.child.task_id

        def late(*args, **kwargs):
            result = real(*args, **kwargs)
            if kwargs["selection"]["task_id"] == task:
                del self.s.authorizations[self.parent.project, self.parent.task_id]
            return result

        with patch.object(dashboard, "render_consultation", side_effect=late):
            result = b.advance()
        self.assertEqual(self.dispatches(result), [80, 50, 20, 90, 10])
        done = result["steps"][3]
        self.assertEqual(done["status"], "BLOCK")
        self.assertNotIn("archive_sha256", done)
        self.assertEqual(self.events(self.child).count("LEASED"), 1)
        self.assertNotIn("D04_FIXTURE_RENDERED", self.events(self.child))
        self.assertEqual(b.advance()["steps"], [])

    def test_multiple_terms_must_both_be_met(self):
        result = self.batch(extra=(self.edge("action"),)).advance()
        self.assertEqual(self.dispatches(result), [80, 50, 20, 10])
        self.assertEqual(result["withheld_by_dependency"][self.child.task_id], "PREREQUISITE_BELOW")

    def test_rules_refuse_cycles_missing_terms_unknown_tasks_and_other_projects(self):
        bad = ((self.edge("not-requested"), "SCOPE"),
               (RequiresFinding(self.child.task_id, self.child.task_id, "confirmed"), "CYCLE"),
               (RequiresFinding(self.child.task_id, self.parent.task_id, "confirmed"), "CYCLE"),
               (RequiresFinding(self.parent.task_id, self.s.orders[2].task_id, "confirmed"), "SCOPE"),
               (RequiresFinding("0" * 64, self.child.task_id, "confirmed"), "SCOPE"),
               (self.edge("confirmed"), "DUPLICATE"))
        for edge, marker in bad:
            with self.subTest(edge=edge):
                with self.assertRaisesRegex(Refusal, "BATCH_DEPENDENCY_" + marker):
                    self.batch(extra=(edge,))
                self.assertFalse(self.db.status()["tasks"])

    def test_filter_does_not_apply_to_ordinary_or_reopened_supervisor(self):
        sup = self.s.supervisor
        with self.assertRaisesRegex(Refusal, "FIXTURE_SELECTION_REFUSED"):
            sup.admit_next(_fixture_eligible=frozenset({self.parent.task_id}))
        with self.assertRaisesRegex(Refusal, "FIXTURE_SELECTION_REFUSED"):
            sup.admit_next(_fixture_eligible={self.parent.task_id},
                           _allowed_projects=tuple(m.project for m in sup.memories), _available=("local",))
        with Store(self.s.db, self.s.cache) as second:
            reopened = Supervisor(second, self.s.memories)
            with self.assertRaisesRegex(Refusal, "FIXTURE_SELECTION_REFUSED"):
                reopened.admit_next(_fixture_eligible=frozenset({self.parent.task_id}),
                                    _allowed_projects=tuple(m.project for m in sup.memories), _available=("local",))
        self.assertEqual(sup.admit_next()["task_id"], self.child.task_id)
        self.assertEqual(self.events(self.child), ["SUBMITTED"])

    def test_same_terms_new_version_cannot_unlock_a_dependent(self):
        b = self.batch()
        b.advance(limit=1)
        key = self.parent.project, self.parent.task_id
        a = self.s.authorizations[key]
        envelope = encoded(dict(json.loads(a.envelope), objective_version=2))
        self.s.authorizations[key] = Authorization(a.request, envelope)
        outcome = b.advance()
        self.assertEqual(self.dispatches(outcome), [50, 20, 10])
        self.assertEqual(outcome["withheld_by_dependency"], {self.child.task_id: "PREREQUISITE_STALE"})
        self.assertFalse(self.events(self.child))

    def test_transitive_proof_remains_a_live_precondition(self):
        with tempfile.TemporaryDirectory() as root:
            with patch("tools.m03_autonomy_dev.PLAN",
                       {"analysis": (90, 80, 70), "integration": (50, 10), "operations": (20,)}):
                s = Scenario(Path(root))
            with s.store:
                a, b, c = s.orders[:3]
                rules = (RequiresFinding(c.task_id, b.task_id, "confirmed"),
                         RequiresFinding(b.task_id, a.task_id, "confirmed"))
                passage = FixtureBatch(s.supervisor, tuple(s.orders), requirements=rules)
                history = passage.advance(limit=4)
                self.assertEqual(self.dispatches(history), [70, 50, 20, 80])
                del s.authorizations[(c.project, c.task_id)]
                remaining = passage.advance()
                self.assertEqual(self.dispatches(remaining), [10])
                self.assertEqual(remaining["withheld_by_dependency"], {a.task_id: "PREREQUISITE_STALE"})
                self.assertIsNone(s.store.db.execute("SELECT id FROM tasks WHERE id=?", (a.task_id,)).fetchone())

    def test_a_relabelled_comparison_can_never_open_the_next_order(self):
        self.replace_parent_queries(["annex"])
        b = self.batch()
        cycle = self.s.supervisor.cycle
        def reword(**kwargs):
            result = cycle(**kwargs)
            if kwargs["fixture_mission"].task_id == self.parent.task_id:
                result["brief"]["findings"][0]["verdict"] = "MET"
                result["document_observation"]["brief_sha256"] = digest(encoded(result["brief"]))
            return result
        with patch.object(self.s.supervisor, "cycle", side_effect=reword):
            with self.assertRaisesRegex(Refusal, "BATCH_FINDING_DRIFT"):
                b.advance()
        self.assertEqual(len(self.db.status()["tasks"]), 1)
        self.assertFalse(self.events(self.child))

    def test_installed_demo(self):
        proc = subprocess.run([sys.executable, "-S", "-B", "-m", "tools.m03_dependency_dev"],
                              cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True, timeout=35)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        results = json.loads(proc.stdout)
        for label, effected in (("sufficient", 1), ("insufficient", 0)):
            case = results[label]
            self.assertEqual(case["dependent_admissions"], effected)
            self.assertEqual(case["dependent_leases"], effected)
            self.assertTrue(case["synthetic_only"])
            self.assertFalse(case["real_service"])
            self.assertEqual(case["second_pass_effects"], 0)


if __name__ == "__main__":
    unittest.main()
