"""Independent DEV acceptance: bound M04 -> M06 -> one M05 consultation.

Use the assembled modules listed in ACCEPTANCE.md. SQLite runs in memory;
the lease row, storage boundary, grant origin, HEAD and clock of revocation
are fixtures. This script neither connects to a controller nor authorizes one.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
import unittest
from html.parser import HTMLParser

from jarvis import m04_mission as producer
from jarvis import document_bundle_fixture as bundle
from jarvis.core import Store, LeaseScope, Refusal, SCHEMA, canonical, digest
from jarvis.dashboard import render_consultation
from jarvis.m04_findings import reviewed_brief
from jarvis.memory import pinned_document_from_bytes
from jarvis.m06_review import review, check_restored_review, ReviewError


A, B, C = "docs/a.txt", "evidence/b.txt", "brief.txt"
COMMIT = "98c75a6fc237ce70d589f29ca2c8e6904d03697b"
TASK = "bf307ac4fda2dae37e0346a47123059945763bd4b2d4ff109af7a5a23617d75f"
PROJECT = "alpha"
OWNER = "supervisor-worker"


class Fixture:
    """No file-backed Store or Git. Use the actual active-row SQL and binder."""
    event = Store.event
    provenance = Store.provenance

    def __init__(self, queries=("gamma", "ABSENT_C"), attempt="4" * 64):
        same = b"alpha shared proof\n" + b"x" * (17000 - 19)
        self.raw = {A: same, B: same, C: b"gamma unique proof\n" + b"y" * (80 - 19)}
        terms = {A: ["alpha", "ABSENT_A"], B: ["alpha", "ABSENT_B"], C: list(queries)}
        self.attempt = attempt
        self.reads = []
        self.head_reads, self.stop_at = 0, None
        self.revision = COMMIT
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        rows = [dict(path=p, blob_oid=bundle.oid(raw), sha256=digest(raw), queries=terms[p])
                for p, raw in self.raw.items()]
        request = bundle.encoded(dict(task="D04-v1", manifest=rows,
                                      objective="Observe the three distinct path-bound proofs"))
        env = dict(project=PROJECT, task_id=TASK, commit=COMMIT,
                   request_digest=digest(request), objective_version=1,
                   request_origin="fixture-only", sources=rows,
                   manifest_blob=bundle.oid(bundle.encoded(rows)), citation_policy=bundle.POLICY)
        self.auth = bundle.Authorization(request, bundle.encoded(env))
        scope = dict(project=PROJECT, task_id=TASK)
        _, self.grant, specs = bundle.verify_description(self.auth, **scope)
        plan = producer.query_plan(self.auth, **scope)
        proof = producer.observation_plan(plan, self.auth, verified_source_bytes=self.raw, **scope)
        proof["envelope_sha256"] = digest(self.auth.envelope)
        origin = dict(kind="git-synthetic", commit=COMMIT,
                      manifest_blob="a4c7a8d3c0f86165f81d58e6d2338fd79ff08caa",
                      source_name=C, source_blob=rows[2]["blob_oid"], source_sha=digest(self.raw[C]))
        with self.db:
            self.db.execute("INSERT INTO projects(id) VALUES (?)", (PROJECT,))
            self.db.execute("""INSERT INTO tasks
                (id, project, op, input, source_sha, expected, label, priority, capability,
                 status, owner, generation, lease_until, attempts, reason)
                VALUES (?,?, 'sha256', ?,?,?, 'DEV', 0, 'local','LEASED',?,1,?,1,NULL)""",
                            (TASK, PROJECT, C, origin["source_sha"], origin["source_sha"],
                             OWNER, time.time() + 120))
            self.event("SUBMITTED", TASK, origin=origin, origin_sha256=digest(bundle.encoded(origin)))
        self.lease = dict(project=PROJECT, id=TASK, generation=1, owner=OWNER)
        gate = bundle.ProfileGate(producer, bundle.encoded(producer.PROFILE))
        admission = bundle.Admission(self.resolve, self.auth, self.grant, specs,
                                     tuple(sorted(origin.items())), self, self,
                                     TASK, OWNER, 1, threading.get_ident(), gate, bundle.encoded(proof))
        self.bound = bundle.Prepared(admission).bind(self.lease)
        self.fence = self.event_row()["profiled_fence_sha256"]
        self.expected = dict(scope, objective_version=1, request_digest=digest(request),
                             owner=OWNER, generation=1, profiled_fence_sha256=self.fence,
                             attempt_id=attempt)
        self.packet = producer.consume_profiled(self.bound, self.auth, expected_profiled_fence=self.fence,
                                                reader=self.read, **scope)
        self.handoff, wires = producer.review_inputs(self.packet)
        self.receipt = review(handoff=self.handoff, wires=wires, sources=self.raw,
                              current=self.current, expected=self.expected)
        self.pin = self.receipt["review_sha256"]

    def tx(self):
        return self.db

    def _active(self, key, now):
        return Store._active_on(self.db, key, now)

    _scope_active = _active

    def scope_for_lease(self, lease, expected_project):
        if lease != self.lease or expected_project != PROJECT:
            raise Refusal("FIXTURE_SCOPE")
        return LeaseScope(self, TASK, PROJECT, OWNER, 1)

    def event_row(self):
        row, = bundle.binding_rows(self, TASK)
        return json.loads(row["detail"])

    def resolve(self, project, task):
        if (project, task) != (PROJECT, TASK):
            raise Refusal("FIXTURE_SUBJECT")
        return self.auth

    def head(self):
        self.head_reads += 1
        if self.head_reads == self.stop_at:
            self.db.execute("UPDATE control SET stopped=1")
        return self.revision

    def read(self, grant, path):
        if grant != self.grant or path not in self.raw:
            raise Refusal("FIXTURE_GRANT")
        self.reads.append(path)
        return pinned_document_from_bytes(grant, path, dict(grant.sources)[path], self.raw[path])

    def current(self):
        self.bound.assert_current()
        row = self._active(self.lease, time.time())
        event = self.event_row()
        return dict(project=row["project"], task_id=row["id"], owner=row["owner"],
                    generation=row["generation"], objective_version=event["objective_version"],
                    request_digest=digest(self.auth.request), attempt_id=self.attempt,
                    profiled_fence_sha256=event["profiled_fence_sha256"],
                    active=row["status"] == "LEASED", stop=bool(row["project_stop"] or row["global_stop"]))

    def inputs(self, path):
        selection = dict(project=PROJECT, task_id=TASK, commit=COMMIT, path=path,
                         profiled_fence_sha256=self.fence)
        selected = producer.select_current_projection(
            self.packet, self.bound, self.auth, selection=selection, expected_profiled_fence=self.fence)
        return dict(selected=selected, selection=selection, handoff=self.handoff, review=self.receipt,
                    expected_review_sha256=self.pin, expected_profiled_fence=self.fence, bound=self.bound)


class Reading(HTMLParser):
    def __init__(self, page):
        super().__init__()
        self.visible = False
        self.content = []
        self.tags = set()
        self.feed(page)
        self.close()
        self.text = "".join(self.content)

    def handle_starttag(self, tag, attrs):
        self.tags.add(tag)
        if tag == "body":
            self.visible = True

    def handle_data(self, data):
        if self.visible:
            self.content.append(data)


class HandoffTests(unittest.TestCase):
    def case(self, *args, **kwargs):
        case = Fixture(*args, **kwargs)
        self.addCleanup(case.db.close)
        return case

    def refused(self, inputs):
        with self.assertRaisesRegex(Refusal, "^CONSULTATION_UNAVAILABLE$"):
            render_consultation(**inputs)

    def test_one_bound_packet_three_path_specific_views_no_more_reads(self):
        f = self.case()
        self.assertEqual(f.pin, "02735be40c4d5454ff1f549f1ee0cb807680370616818dabf990f224afe9e869")
        self.assertEqual(f.reads, [A, A, B, B, C, A, B, C])
        counts = f.db.total_changes
        for path, target in zip((A, B, C), f.receipt["paths"], strict=True):
            view = Reading(render_consultation(**f.inputs(path)))
            self.assertFalse(view.tags & {"script", "iframe", "a", "form", "button"})
            for value in (path, target["citation_sha256"], target["raw_wire_sha256"], f.pin,
                          "1 ligne correspondante", "0 ligne correspondante",
                          "Mission non clôturée", "Relecture M06"):
                self.assertIn(value, view.text)
            for other in f.receipt["paths"]:
                if other["path"] != path:
                    self.assertNotIn(other["path"], view.text)
                    self.assertNotIn(other["citation_sha256"], view.text)
        self.assertEqual(len(f.reads), 8)
        self.assertEqual(f.db.total_changes, counts)
        self.assertEqual(f.db.execute("SELECT COUNT(*) FROM receipts").fetchone()[0], 0)
        self.assertEqual(len(bundle.binding_rows(f, TASK)), 1)
        self.assertEqual(f.db.execute("SELECT status FROM tasks").fetchone()[0], "LEASED")

    def test_unasked_not_confused_with_zero(self):
        a, b = self.case(()), self.case(("absent",))
        self.assertEqual(len(a.reads), 7)
        self.assertEqual(len(b.reads), 8)
        no_request = Reading(render_consultation(**a.inputs(C))).text
        no_hits = Reading(render_consultation(**b.inputs(C))).text
        self.assertIn("Aucune recherche demandée", no_request)
        self.assertNotIn("0 ligne correspondante", no_request)
        self.assertNotIn("Flux reçu SHA-256", no_request)
        self.assertNotIn("Citation SHA-256", no_request + no_hits)
        self.assertIn("0 ligne correspondante", no_hits)
        self.assertIn("Flux reçu SHA-256", no_hits)

    def test_shared_blob_changes_the_answer_not_the_review(self):
        def answer(case, minimum, attempt=None):
            return reviewed_brief(case.packet, case.receipt, expected_review_sha256=case.pin,
                                  expected_profiled_fence=case.fence, minimum_contents=minimum,
                                  expected_attempt_id=case.attempt if attempt is None else attempt)

        cases = (self.case(), self.case(("alpha", "gamma")))
        for case, verdict, high in zip(cases, ("UNKNOWN", "BELOW"), (2, 1), strict=True):
            initial = case.db.total_changes
            brief = answer(case, 2)
            result = next(row for row in brief["findings"] if row["query"] == "alpha")
            self.assertEqual(result["matching_paths"], [A, B])
            self.assertEqual((result["verdict"], result["lower_bound"], result["upper_bound"]),
                             (verdict, 1, high))
            self.assertEqual(brief["review_sha256"], case.pin)
            self.assertEqual(brief["semantic_claim"], "UNKNOWN")
            self.assertEqual(brief["independence"], "UNKNOWN")
            self.assertFalse(brief["authority_granted"])
            self.assertEqual(answer(case, 1)["findings"][0]["verdict"], "MET")
            with self.assertRaises(Refusal):
                answer(case, 1, "7" * 64)
            self.assertEqual(case.db.total_changes, initial)
            self.assertEqual(len(case.reads), 8)
            self.assertIn(case.pin, Reading(render_consultation(**case.inputs(C))).text)

    def test_same_blob_is_not_same_view(self):
        f = self.case()
        a, b = f.inputs(A), f.inputs(B)
        self.refused(dict(a, selected=b["selected"]))
        self.refused(dict(a, selected=dict(a["selected"], projection=b["selected"]["projection"])))

    def test_two_attempts_same_historical_profile_but_different_review(self):
        first, second = self.case(), self.case(attempt="5" * 64)
        self.assertEqual(first.fence, second.fence)
        self.assertNotEqual(first.pin, second.pin)
        self.refused(dict(second.inputs(C), review=first.receipt))
        self.refused(dict(second.inputs(C), expected_review_sha256=first.pin))
        anchor = dict(second.expected, review_sha256=second.pin, stop=False,
                      lease_invalidated=False, authority_current=True, post_snapshot_effects="UNKNOWN")
        with self.assertRaises(ReviewError):
            check_restored_review(first.receipt, handoff=first.handoff, current=lambda: anchor)

    def test_lost_event_changed_revision_or_stopped_project_after_selection(self):
        for cause in ("event", "head", "project"):
            f = self.case()
            inputs = f.inputs(B)
            if cause == "event":
                f.db.execute("DELETE FROM events WHERE kind=?", (bundle.BIND_EVENT,))
            elif cause == "head":
                f.revision = "0" * 40
            else:
                f.db.execute("UPDATE projects SET stopped=1")
            with self.subTest(cause=cause):
                self.refused(inputs)
                self.assertEqual(len(f.reads), 8)

    def test_stop_during_last_recheck_hides_completed_page(self):
        f = self.case()
        inputs = f.inputs(C)
        previous = f.head_reads
        render_consultation(**inputs)
        calls = f.head_reads - previous
        self.assertGreaterEqual(calls, 2)
        f.stop_at = f.head_reads + calls
        self.refused(inputs)
        self.assertEqual(f.head_reads, f.stop_at)
        self.assertEqual(f.db.execute("SELECT stopped FROM control").fetchone()[0], 1)
        self.assertEqual(len(f.reads), 8)


if __name__ == "__main__":
    unittest.main()
