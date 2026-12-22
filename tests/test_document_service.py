"""One package call, real temporary Git/SQLite, no HTTP, model or live target."""
from dataclasses import replace
import inspect
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from jarvis import dashboard, m04_mission as m04, m06_review as m06
from jarvis.core import Store, Refusal, canonical, digest
from jarvis.document_bundle_fixture import Bound
from jarvis.document_service import read_fixture_receipt
from jarvis.supervisor import Supervisor
from tools.m03_document_cycle_dev import A, B, C, QUERIES, SOURCES, Scenario, git, run

EXPECTED = ["SUBMITTED", "LEASED", "D04_FIXTURE_ATTEMPT", "D04_FIXTURE_BUNDLE_BOUND",
            "D04_FIXTURE_REVIEWED", "D04_FIXTURE_RENDERED", "DONE_VERIFIED"]


class ServiceEntry(unittest.TestCase):
    def test_existing_cycle_has_explicit_fixture_route(self):
        self.assertIn("fixture_mission", inspect.signature(Supervisor.cycle).parameters)

    def test_cli_pipeline_returns_one_preview_after_reopen(self):
        report, html = run()
        self.assertEqual(report["events"], EXPECTED)
        self.assertEqual(report["source_commit"], "98c75a6fc237ce70d589f29ca2c8e6904d03697b")
        self.assertEqual(report["local_check"]["reason"], "D04_DEV_LOCAL_CHECK_ONLY")
        self.assertEqual(report["service"]["live_mission_finish"], "NOT_EXECUTED")
        self.assertFalse(report["readback"]["replay_allowed"])
        self.assertEqual(report["readback"]["html_sha256"], digest(html.encode()))
        self.assertIn(A, html)
        self.assertIn("alpha", html)
        self.assertIn("ABSENT_A", html)
        self.assertIn("Mission non clôturée", html)
        for absent in (B, C, "ABSENT_B", "ABSENT_C", "<script", "<form", "href=", "src="):
            self.assertNotIn(absent, html)


    def test_published_module_commands_end_to_end(self):
        for args in ([], ["--compare"], ["--compare", "--html"], ["--compare", "--brief-html"]):
            with self.subTest(args=args):
                proc = subprocess.run([sys.executable, "-S", "-B", "-m", "tools.m03_document_cycle_dev", *args],
                                      cwd=Path(__file__).resolve().parents[1], timeout=20,
                                      capture_output=True, text=True)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                if len(args) < 2:
                    obj = json.loads(proc.stdout)
                    self.assertEqual(obj["events"], EXPECTED)
                    self.assertEqual(obj["service"]["archive_sha256"], obj["readback"]["archive_sha256"])
                    self.assertEqual(obj["brief"]["findings"][0]["query"], "proof" if args else "alpha")
                else:
                    self.assertTrue(proc.stdout.startswith("<!doctype html>"))
                    self.assertIn("Mission non clôturée", proc.stdout)
                    if "--html" in args:
                        self.assertIn(A, proc.stdout)
                    else:
                        self.assertIn("Sous le seuil", proc.stdout)
                        self.assertNotIn(A, proc.stdout)

    def test_comparison_example_distinguishes_evidence_gaps(self):
        report, _ = run(compare=True)
        brief = report["brief"]
        self.assertEqual(report["service"]["minimum_contents"], 2)
        self.assertEqual({q["query"]: q["verdict"] for q in brief["findings"]},
                         {"proof": "MET", "alpha": "UNKNOWN", "gamma": "BELOW", "delta": "BELOW"})


class Cycle(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.s = Scenario(self.base)
        self.db = self.s.store
        self.addCleanup(self.db.close)

    def refused(self, code, order=None):
        before = self.db.status()
        with self.assertRaisesRegex(Refusal, code):
            self.s.sup.cycle(fixture_mission=order if order is not None else self.s.order())
        self.assertEqual(before, self.db.status())

    def blocked(self, result, *, stage=None):
        self.assertIn(result["execution"]["status"], ("BLOCK", "STOP"))
        for key in ("consultation", "brief", "brief_html"):
            self.assertNotIn(key, result)
        self.assertEqual(self.s.events().count("LEASED"), 1)
        self.assertNotIn("D04_FIXTURE_RENDERED", self.s.events())
        self.assertFalse(self.db.status()["receipts"])
        if stage:
            self.assertEqual(result["document_observation"]["stage"], stage)
        self.assertEqual(self.db.status()["tasks"][0]["status"], "BLOCK")

    def reviewed(self):
        raw = self.db.db.execute("SELECT detail FROM events WHERE kind='D04_FIXTURE_REVIEWED'").fetchone()
        return json.loads(raw[0])

    def test_bad_route_cannot_run_the_local_task_by_accident(self):
        self.refused("INVALID_FIXTURE_MISSION", object())
        with self.assertRaisesRegex(Refusal, "DOCUMENT_ROUTE_CONFLICT"):
            self.s.sup.cycle(fixture_mission=self.s.order(), document_observer=lambda *_: None)
        self.assertEqual(self.s.events(), ["SUBMITTED"])

    def test_one_claim_one_handoff_review_durable_before_render_and_finish(self):
        check = dashboard.render_consultation
        adapter = Bound.adapter_inputs
        links = []

        def observe(bound):
            grant, (lease, polling) = adapter(bound)
            links.append((lease["id"], lease["owner"], lease["generation"]))
            self.assertTrue(polling())
            return grant, (lease, polling)

        def render(*args, **kwargs):
            self.assertEqual(self.s.events(), EXPECTED[:5])
            with Store(self.s.db, self.s.cache) as second:
                self.assertEqual(second.status()["tasks"][0]["status"], "LEASED")
                self.assertEqual(second.status()["receipts"], [])
                proof = second.db.execute("SELECT detail FROM events WHERE kind='D04_FIXTURE_REVIEWED'").fetchone()
                self.assertEqual(json.loads(proof[0])["review"], kwargs["review"])
            return check(*args, **kwargs)

        with patch.object(self.db, "claim", wraps=self.db.claim) as claimed, \
                patch.object(self.db, "finish", wraps=self.db.finish) as finished, \
                patch.object(Bound, "adapter_inputs", observe), \
                patch.object(dashboard, "render_consultation", side_effect=render) as rendered, \
                patch.object(m04, "consume_profiled", wraps=m04.consume_profiled) as consumed, \
                patch.object(m06, "review", wraps=m06.review) as review:
            result = self.s.call(B)
        for call in (claimed, finished, consumed, review, rendered):
            call.assert_called_once()
        self.assertEqual(self.s.events(), EXPECTED)
        self.assertEqual(links, [(self.s.task, "supervisor-worker", 1)])
        self.assertEqual(result["execution"]["status"], "DONE_VERIFIED")
        obs = result["document_observation"]
        self.assertEqual((obs["path_count"], obs["observations"], obs["cited_paths"]), (3, 8, 3))
        self.assertEqual(self.reviewed()["review"]["attempt_id"], obs["attempt_id"])
        self.assertEqual(self.reviewed()["review"]["review_sha256"], obs["review_sha256"])
        self.assertIn("ABSENT_B", result["consultation"])
        self.assertNotIn("ABSENT_A", result["consultation"])
        self.assertEqual(len(self.db.status()["receipts"]), 1)
        self.assertEqual(self.s.sup.cycle()["execution"]["status"], "IDLE_NO_ADMISSIBLE_WORK")
        self.refused("BUNDLE_INITIAL_PENDING_ONLY")
        self.assertEqual(self.s.events(), EXPECTED)

    def test_line_count_local_receipt_is_not_a_mission_clearance(self):
        other = Scenario(self.base / "line-count", op="line_count")
        with other.store:
            result = other.call(C)
            self.assertEqual(result["execution"]["reason"], "D04_DEV_LOCAL_CHECK_ONLY")
            receipt = json.loads(other.store.status()["receipts"][0]["evidence"])
            self.assertEqual(receipt["op"], "line_count")
            self.assertEqual(receipt["result"], len(SOURCES[C].splitlines()))
            self.assertFalse(result["document_observation"]["authority_granted"])

    def test_preclaim_refusal_before_any_observation(self):
        with patch.object(self.s.memory, "read_document", side_effect=AssertionError):
            for name, value in (("objective_version", 2), ("request_digest", "1" * 64),
                                ("envelope_sha256", "0" * 64)):
                self.refused("D04_STALE_ORDER", replace(self.s.order(), **{name: value}))
            self.refused("D04_CITATION_PLAN_REQUIRED", self.s.order("other.txt"))
            self.s.auth = self.s.authorize(queries={**QUERIES, C: []})
            self.refused("D04_CITATION_PLAN_REQUIRED")
            self.s.auth = self.s.authorize(queries={**QUERIES, C: list("abcde")})
            self.refused("M04_QUERY_PROFILE_UNSUPPORTED")
        self.assertEqual(self.s.events(), ["SUBMITTED"])

    def test_profile_drift_does_not_fall_back_to_plain_finish(self):
        with patch.dict(m04.PROFILE, max_queries_per_source=5):
            self.refused("D04_PROFILE_CHANGED")

    def test_different_loaded_projection_cannot_claim_the_pinned_profile(self):
        with patch.object(m04, "document_result", lambda *a, **k: None):
            self.refused("D04_PROFILE_PROJECTION_CHANGED")

    def test_other_task_wins_priority_no_spurious_lease(self):
        data = b"independent\n"
        (self.s.cache / "b.txt").write_bytes(data)
        other = self.db.submit("alpha", "line_count", "b.txt", 1, digest(data), priority=100)
        before = self.db.status()
        result = self.s.call()
        self.assertEqual(result["execution"]["status"], "DEFERRED_DOCUMENT_PLAN_NOT_NEXT")
        self.assertEqual(before, self.db.status())
        self.assertNotIn("consultation", result)
        self.assertEqual(self.db.run_once()["task_id"], other["task_id"])
        self.assertEqual(self.s.call()["execution"]["reason"], "D04_DEV_LOCAL_CHECK_ONLY")
        self.assertEqual(self.s.events(), EXPECTED)

    def test_second_connection_takes_task_between_preflight_and_acquisition(self):
        claim = self.db.claim
        with Store(self.s.db, self.s.cache) as second:
            def before(*args, **kwargs):
                row = second.claim("other")
                self.assertEqual(row["id"], self.s.task)
                return claim(*args, **kwargs)

            with patch.object(self.db, "claim", side_effect=before):
                result = self.s.call()
            self.assertEqual(result["execution"]["status"], "DEFERRED_DOCUMENT_PLAN_NOT_NEXT")
            self.assertEqual(second.status()["tasks"][0]["owner"], "other")
        self.assertEqual(self.s.events(), ["SUBMITTED", "LEASED"])

    def test_stop_before_the_first_lease(self):
        self.db.stop()
        self.refused("BUNDLE_STOP")
        self.assertEqual(self.s.events(), ["SUBMITTED"])

    def test_stop_then_resume_during_read_no_replay(self):
        read = self.s.memory.read_document

        def stop(*args):
            doc = read(*args)
            self.db.stop()
            self.db.stop(value=False)
            return doc

        with patch.object(self.s.memory, "read_document", side_effect=stop) as calls:
            result = self.s.call()
        calls.assert_called_once()
        self.blocked(result, stage="M04")
        self.assertEqual(result["execution"]["reason"], "STOP_EFFECT_OUTCOME_UNKNOWN")
        self.assertIsNone(self.db.claim("retry"))

    def test_goal_revised_after_projection_no_reviewer_or_stale_view(self):
        original = m04.consume_profiled

        def revise(*args, **kwargs):
            result = original(*args, **kwargs)
            self.s.auth = self.s.authorize(version=2)
            return result

        with patch.object(m04, "consume_profiled", side_effect=revise), \
                patch.object(m06, "review", side_effect=AssertionError):
            self.blocked(self.s.call(), stage="M06")

    def test_reviewer_does_not_get_an_archived_attempt_on_same_profile(self):
        other = Scenario(self.base / "other")
        with other.store:
            sibling = other.call()["document_observation"]
            reused = json.loads(other.store.db.execute(
                "SELECT detail FROM events WHERE kind='D04_FIXTURE_REVIEWED'").fetchone()[0])["review"]

        def stale(**kwargs):
            self.assertEqual(kwargs["expected"]["profiled_fence_sha256"], sibling["profiled_fence_sha256"])
            self.assertNotEqual(kwargs["expected"]["attempt_id"], sibling["attempt_id"])
            return reused

        with patch.object(m06, "review", side_effect=stale):
            self.blocked(self.s.call(), stage="M06")
        self.assertNotIn("D04_FIXTURE_REVIEWED", self.s.events())

    def test_no_match_is_not_a_citation(self):
        self.s.auth = self.s.authorize(queries={**QUERIES, B: ["not-in-this-document"]})
        self.blocked(self.s.call(), stage="M06")
        self.assertNotIn("D04_FIXTURE_REVIEWED", self.s.events())

    def test_missing_bytes_cannot_be_substituted_by_old_packet(self):
        with patch.object(m04, "consume_profiled", return_value={"wires": {}}):
            self.blocked(self.s.call(), stage="M04")

    def test_project_stop_after_render_never_returns_or_persists_preview(self):
        original = dashboard.render_consultation

        def stop(*args, **kwargs):
            html = original(*args, **kwargs)
            with Store(self.s.db, self.s.cache) as second:
                second.stop(project="alpha")
            return html

        with patch.object(dashboard, "render_consultation", side_effect=stop):
            self.blocked(self.s.call(), stage="M05")
        self.assertIn("D04_FIXTURE_REVIEWED", self.s.events())

    def test_expiry_after_durable_review_quarantines_even_before_reaper(self):
        def expire(*args, **kwargs):
            with self.db.tx():
                self.db.db.execute("UPDATE tasks SET lease_until=0")
            return "not a permitted result"

        with patch.object(dashboard, "render_consultation", side_effect=expire):
            self.blocked(self.s.call(), stage="M05")
        self.assertIsNone(self.db.claim("retry"))
        self.assertEqual(self.db.status()["tasks"][0]["generation"], 2)

    def test_edited_review_before_finish_withholds_markup(self):
        finish = self.db.finish

        def changed(*args, **kwargs):
            with self.db.tx():
                self.db.db.execute("UPDATE events SET detail='{}' WHERE kind='D04_FIXTURE_REVIEWED'")
            return finish(*args, **kwargs)

        with patch.object(self.db, "finish", side_effect=changed):
            self.blocked(self.s.call(), stage="LOCAL_CHECK")

    def test_source_head_changes_before_final_ledger_write(self):
        finish = self.db.finish

        def changed(*args, **kwargs):
            git(self.s.repo, "commit", "-q", "--allow-empty", "-m", "new objective")
            return finish(*args, **kwargs)

        with patch.object(self.db, "finish", side_effect=changed):
            self.blocked(self.s.call(), stage="LOCAL_CHECK")

    def test_changed_landing_bytes_never_receive_review_credit(self):
        row = self.db.status()["tasks"][0]
        (self.s.cache / row["input"]).write_bytes(b"gamma incorrect proof\n")
        result = self.s.call()
        self.blocked(result)
        self.assertEqual(result["execution"]["reason"], "PROPOSAL_MISMATCH")

    def test_failed_render_leaves_other_work_eligible(self):
        with patch.object(dashboard, "render_consultation", side_effect=Refusal("CANNOT_RENDER")):
            self.blocked(self.s.call(), stage="M05")
        (self.s.cache / "other.txt").write_bytes(b"new")
        other = self.db.submit("beta", "line_count", "other.txt", 1, digest(b"new"))
        self.assertEqual(self.db.run_once()["task_id"], other["task_id"])
        self.assertEqual(self.s.events().count("LEASED"), 1)
        self.assertEqual(self.db.status()["receipts"][0]["task_id"], other["task_id"])


    def test_controller_pins_selection_and_threshold_before_first_observation(self):
        observe = self.s.memory.read_document

        def observe_pinned(grant, path):
            event = self.db.db.execute(
                "SELECT detail FROM events WHERE kind='D04_FIXTURE_BUNDLE_BOUND'").fetchone()
            self.assertEqual(json.loads(event[0])["presentation"],
                             {"minimum_contents": 2, "selected_path": B, "compare_all": True})
            return observe(grant, path)

        with patch.object(self.s.memory, "read_document", side_effect=observe_pinned):
            result = self.s.call(B)
        self.assertEqual(result["brief"]["minimum_distinct_contents"], 2)

    def test_compare_three_paths_only_two_distinct_contents(self):
        self.s.auth = self.s.authorize(queries={
            A: ["proof", "alpha", "gamma", "delta"], B: ["proof", "alpha"],
            C: ["proof", "alpha", "delta"]})
        with patch.object(self.s.memory, "read_document", wraps=self.s.memory.read_document) as reads:
            result = self.s.call()
        self.assertEqual(reads.call_count, 8)
        brief = result["brief"]
        self.assertEqual(brief["distinct_contents"], 2)
        self.assertEqual(brief["semantic_claim"], "UNKNOWN")
        self.assertEqual(brief["independence"], "UNKNOWN")
        proof = result["document_observation"]
        self.assertEqual(proof["brief_sha256"], digest(canonical(brief).encode()))
        by_query = {f["query"]: (f["verdict"], f["lower_bound"], f["upper_bound"])
                    for f in brief["findings"]}
        self.assertEqual(by_query, {"proof": ("MET", 2, 2), "alpha": ("BELOW", 1, 1),
                                    "gamma": ("BELOW", 0, 1), "delta": ("BELOW", 0, 0)})
        self.assertEqual(self.s.events(), EXPECTED)

    def test_no_guessing_unrequested_content_and_invalid_threshold(self):
        self.refused("D04_INVALID_COMPARISON", replace(self.s.order(), minimum_contents=4))
        result = self.s.call()
        row = next(r for r in result["brief"]["findings"] if r["query"] == "alpha")
        self.assertEqual((row["verdict"], row["lower_bound"], row["upper_bound"]),
                         ("UNKNOWN", 1, 2))
        self.assertEqual(row["matching_paths"], [A, B])
        self.assertEqual(row["not_requested_paths"], [C])

    def test_stop_and_resume_after_commit_before_delivery_withhold_result(self):
        original = self.db.finish

        def stop(*args, **kwargs):
            result = original(*args, **kwargs)
            self.db.stop()
            self.db.stop(value=False)
            return result

        with patch.object(self.db, "finish", side_effect=stop):
            result = self.s.call()
        self.assertEqual(result["execution"]["reason"], "D04_DEV_LOCAL_CHECK_ONLY")
        self.assertEqual(result["document_observation"]["status"], "DEV_PREVIEW_WITHHELD")
        self.assertNotIn("consultation", result)
        self.assertNotIn("brief", result)
        self.assertIsNone(self.db.claim("retry"))

    def test_revision_changed_after_commit_no_stale_display(self):
        original = self.db.finish

        def change(*args, **kwargs):
            result = original(*args, **kwargs)
            self.s.auth = self.s.authorize(version=2)
            return result

        with patch.object(self.db, "finish", side_effect=change):
            result = self.s.call()
        self.assertEqual(result["document_observation"]["status"], "DEV_PREVIEW_WITHHELD")
        self.assertNotIn("consultation", result)
        self.assertNotIn("brief", result)
        self.assertEqual(self.s.events(), EXPECTED)

    def test_no_whole_fixture_comparison_without_explicit_selection(self):
        self.refused("D04_INVALID_COMPARISON", replace(self.s.order(), compare_all=False))
        order = replace(self.s.order(), minimum_contents=None, compare_all=False)
        result = self.s.sup.cycle(fixture_mission=order)
        self.assertIn("consultation", result)
        self.assertNotIn("brief", result)
        self.assertNotIn("brief_html", result)
        self.assertEqual(result["execution"]["reason"], "D04_DEV_LOCAL_CHECK_ONLY")

    def test_reviewed_comparison_reaches_a_separate_offline_view(self):
        result = self.s.call()
        html = result["brief_html"]
        self.assertIn("Comparaison documentaire", html)
        self.assertIn("Les copies identiques ne comptent qu’une fois", html)
        self.assertIn("1 à 2 sur 2", html)
        self.assertIn("À compléter", html)
        self.assertEqual(digest(html.encode()), result["document_observation"]["brief_html_sha256"])
        for absent in (A, B, C, "shared proof", "<script", "<form", "href=", "src="):
            self.assertNotIn(absent, html)

    def test_stop_during_comparison_leaves_no_preview(self):
        from dev.m05 import render_brief
        original = render_brief.render_brief

        def stop(*args, **kwargs):
            page = original(*args, **kwargs)
            self.db.stop()
            return page

        with patch.object(render_brief, "render_brief", side_effect=stop):
            self.blocked(self.s.call(), stage="BRIEF")

    def test_generic_finish_cannot_claim_a_document_intent(self):
        lease = self.db.claim("supervisor-worker", allowed_projects=("alpha",),
                              _required_task_id=self.s.task, _fixture_attempt="f" * 64)
        digest_c = digest(SOURCES[C])
        result = self.db.finish(lease, dict(result=digest_c, source_sha256=digest_c, source_bytes=len(SOURCES[C])))
        self.assertEqual(result["reason"], "DOCUMENT_BUNDLE_CITATION_REQUIRED")
        self.assertFalse(self.db.status()["receipts"])

    def test_crash_before_binding_surviving_event_blocks_replay(self):
        with patch.object(Bound, "assert_current", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.s.call()
        self.assertIn("D04_FIXTURE_ATTEMPT", self.s.events())
        with self.db.tx():
            self.db.db.execute("DELETE FROM events WHERE kind='D04_FIXTURE_BUNDLE_BOUND'")
            self.db.db.execute("UPDATE tasks SET reason=NULL,lease_until=0")
        with Store(self.s.db, self.s.cache) as second:
            self.assertIsNone(second.claim("retry"))
            self.assertEqual(second.status()["tasks"][0]["reason"], "DOCUMENT_BUNDLE_EFFECT_OUTCOME_UNKNOWN")

    def test_older_complete_snapshot_cannot_dispatch_or_recover_the_later_receipt(self):
        before = self.db.backup(self.base / "old.sqlite")
        proof = self.s.call()["document_observation"]
        with Store(before, self.s.cache) as restored:
            sup = Supervisor(restored, [self.s.memory])
            with self.assertRaisesRegex(Refusal, "D04_NO_FRESH_LINEAGE"):
                sup.cycle(fixture_mission=self.s.order())
            with self.assertRaises(Refusal):
                read_fixture_receipt(restored, self.s.task, expected_anchor=proof["archive_sha256"])
            self.assertEqual(restored.status()["tasks"][0]["attempts"], 0)

    def test_reopening_valid_snapshot_is_evidence_only(self):
        proof = self.s.call()["document_observation"]
        saved = self.db.backup(self.base / "copy.sqlite")
        with Store(saved, self.s.cache) as restored:
            receipt = read_fixture_receipt(restored, self.s.task, expected_anchor=proof["archive_sha256"])
            self.assertFalse(receipt["resume_allowed"])
            self.assertFalse(receipt["replay_allowed"])
            self.assertNotIn("consultation", receipt)
            self.assertEqual(receipt["attempt_id"], proof["attempt_id"])
            with self.assertRaisesRegex(Refusal, "D04_ARCHIVE_WRONG_ATTEMPT"):
                read_fixture_receipt(restored, self.s.task, expected_anchor="a" * 64)
            with self.assertRaisesRegex(Refusal, "D04_EXTERNAL_ANCHOR_REQUIRED"):
                read_fixture_receipt(restored, self.s.task, expected_anchor=None)
            self.assertIsNone(restored.claim("retry"))

    def test_partial_terminal_restore_cannot_validate(self):
        self.s.call()
        for kind in EXPECTED[1:]:
            with self.subTest(missing=kind):
                saved = self.db.backup(self.base / (kind + ".sqlite"))
                conn = sqlite3.connect(saved)
                try:
                    with conn:
                        conn.execute("DELETE FROM events WHERE kind=?", (kind,))
                finally:
                    conn.close()
                with self.assertRaises(Refusal):
                    Store(saved, self.s.cache)

    def test_restored_projection_relabel_is_refused(self):
        self.s.call()
        event = self.db.db.execute("SELECT detail FROM events WHERE kind='D04_FIXTURE_RENDERED'").fetchone()
        with self.db.tx():
            self.db.db.execute("UPDATE events SET detail=? WHERE kind='D04_FIXTURE_RENDERED'",
                               (canonical(dict(json.loads(event[0]), selected_path=B)),))
        with self.assertRaises(Refusal):
            Store(self.s.db, self.s.cache)


class ProcessCrash(unittest.TestCase):
    def test_hard_exit_between_receipt_insert_and_sql_commit(self):
        # The child has its own new repository and database. It cannot inherit a
        # service lease from this test. Simulate power loss at the final event.
        child = """
import os, sys
from pathlib import Path
from tools.m03_document_cycle_dev import Scenario
s = Scenario(Path(sys.argv[1]))
original = s.store.event
def interrupted(kind, task_id=None, **detail):
    if kind == "DONE_VERIFIED":
        if s.store.db.execute("SELECT count(*) FROM receipts").fetchone()[0] != 1:
            raise RuntimeError("expected uncommitted local receipt")
        if "D04_FIXTURE_RENDERED" not in s.events():
            raise RuntimeError("expected uncommitted render")
        os._exit(74)
    original(kind, task_id, **detail)
s.store.event = interrupted
s.call()
"""
        with tempfile.TemporaryDirectory() as root:
            proc = subprocess.run([sys.executable, "-B", "-S", "-c", child, root],
                                  cwd=Path(__file__).resolve().parents[1], timeout=20,
                                  capture_output=True, text=True)
            self.assertEqual(proc.returncode, 74, proc.stderr)
            with Store(Path(root) / "state.sqlite", Path(root) / "cache") as recovered:
                state = recovered.status()
                lease = state["tasks"][0]
                self.assertEqual(lease["status"], "LEASED")
                self.assertFalse(state["receipts"])
                self.assertEqual([r[0] for r in recovered.db.execute("SELECT kind FROM events ORDER BY seq")],
                                 EXPECTED[:5])
                self.assertIsNone(recovered.claim("replacement", now=lease["lease_until"] + 1))
                self.assertEqual(recovered.status()["tasks"][0]["reason"],
                                 "DOCUMENT_BUNDLE_EFFECT_OUTCOME_UNKNOWN")
                self.assertEqual(recovered.status()["tasks"][0]["attempts"], 1)


if __name__ == "__main__":
    unittest.main()
