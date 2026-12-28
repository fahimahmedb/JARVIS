"""Positive and negative tests for the ``_head_locked`` selected-row projection.

Acceptance covered here:

* a read-only candidate report of the queue identifiers and the exact
  selection metadata of the ``AuthorizedDocumentSchedule._head_locked``
  contract over fixture rows;
* an entry whose identity changed after observation can never be rendered as
  the current selection — with no admission and no real execution anywhere in
  the candidate path.

Fixture rows are created through the real admission contract once, in test
setup, against a synthetic local Store. Everything the candidate does is read
-only: proven by byte-identical database files, identical status snapshots,
zero verification/reader calls and a network tripwire around observe/render.
"""

from __future__ import annotations

import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from owner_1227g_authorized_schedule_selected_row_projection import (
    CHANGED,
    CURRENT,
    FAIR_ORDER,
    NO_SELECTION,
    OBSERVED,
    SCHEMA,
    observe_selection,
    render_current_selection,
)

from dev.m01.document_ed25519 import make_verifier
from jarvis.authorized_documents import (
    OP,
    AuthorizedDocumentSchedule,
    AuthorizedDocuments,
    build_request,
)
from jarvis.core import Refusal, Store, canonical, digest
from tests.test_m03_authorized_documents import (
    AUDIENCE,
    OWNER,
    RECIPIENT,
    REPO,
    claims,
    setup_key,
    signed,
)

A, B = "fixture-alpha", "fixture-beta"
DRIFTED_AUDIENCE = "fixture-other-audience"


class SelectedRowProjectionTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="m03-1227g-projection-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / "native.db"
        self.fixtures = self.root / "fixtures"
        self.fixtures.mkdir()
        (self.fixtures / "a.txt").write_bytes(b"synthetic ordinary work\n")
        self.private = self.root / "private"
        self.private.mkdir(mode=0o700)
        self.owner_keys, self.recipient_keys = {}, {}
        for project in (A, B):
            self.owner_keys[project] = setup_key(
                self.private, self.root / (project + ".owner.pub"), project + "-owner")
            self.recipient_keys[project] = setup_key(
                self.private, self.root / (project + ".recipient.pub"), project + "-rcpt")
        self.owner_verify_calls, self.recipient_verify_calls, self.reader_calls = [], [], []
        with Store(self.path, self.fixtures, create=True):
            pass

    # --- fixture harness: real admission contracts, synthetic contents -----

    def request(self, project, label):
        files = []
        for i in range(7):
            content = f"fixture {label} file {i}\nalpha\n".encode()
            files.append(dict(path=f"doc/{label}-{i}.txt", blob_oid=digest(content)[:40],
                              sha256=digest(content), terms=["alpha", label]))
        return build_request(project=project, owner=OWNER, recipient=RECIPIENT,
                             repository=REPO, commit="c" * 40, files=files)

    def wire(self, action, project, request, *, audience=AUDIENCE):
        key = self.owner_keys[project] if action == "admit" else self.recipient_keys[project]
        return signed(key, dict(claims(action, request), project=project, audience=audience))

    def controller(self, project, request, *, audience=AUDIENCE):
        info = self.path.stat()
        real_owner = make_verifier(self.root / (project + ".owner.pub"))
        real_recipient = make_verifier(self.root / (project + ".recipient.pub"))
        bound = project

        def owner_verify(payload, signature):
            self.owner_verify_calls.append((bound, len(payload)))
            return real_owner(payload, signature)

        def recipient_verify(payload, signature):
            self.recipient_verify_calls.append((bound, len(payload)))
            return real_recipient(payload, signature)

        def reader_factory(*_args, **_kwargs):
            self.reader_calls.append(1)
            raise AssertionError("projection must not build a source reader")

        return AuthorizedDocuments(
            project=project, request=request, audience=audience,
            db_path=self.path, db_identity=(info.st_dev, info.st_ino),
            service_uid=os.geteuid(), trusted_owner_verify=owner_verify,
            trusted_recipient_verify=recipient_verify, reader_factory=reader_factory)

    def submit(self, store, project, label, *, audience=AUDIENCE):
        request = self.request(project, label)
        ctrl = self.controller(project, request, audience=audience)
        self.assertEqual(ctrl.admit(store, self.wire("admit", project, request,
                                                     audience=audience)),
                         {"status": "PENDING", "task_id": ctrl.task_id})
        return ctrl, request

    # --- assertions helpers ----------------------------------------------

    def db_bytes(self):
        return digest(self.path.read_bytes())

    def head_direct(self, store, schedule):
        """Call the authoritative contract itself, outside the candidate."""
        with store.tx():
            return schedule._head_locked(store)

    def counters(self):
        return (len(self.owner_verify_calls), len(self.recipient_verify_calls),
                len(self.reader_calls))

    def event_count(self, store, *kinds):
        sql = "SELECT count(*) FROM events"
        args = ()
        if kinds:
            sql += " WHERE kind IN (" + ",".join("?" for _ in kinds) + ")"
            args = kinds
        return store.db.execute(sql, args).fetchone()[0]

    # --- positive: exact projection of the contract -----------------------

    def test_head_locked_projection_queue_identifiers_and_selection_metadata(self):
        with Store(self.path, self.fixtures) as store:
            alpha1, _ = self.submit(store, A, "alpha-one")
            alpha2, _ = self.submit(store, A, "alpha-two")
            beta1, _ = self.submit(store, B, "beta-one")
            # Beta already served: fair order ranks the project turn first,
            # so the alpha rows lead regardless of their lexical ids.
            with store.tx():
                store.db.execute("UPDATE projects SET last_served=5 WHERE id=?", (B,))
            schedule = AuthorizedDocumentSchedule((alpha1, alpha2, beta1))

            bytes_before, status_before, counters_before = (
                self.db_bytes(), store.status(), self.counters())
            report = observe_selection(store, schedule)

            self.assertEqual(report["schema"], SCHEMA)
            self.assertEqual(report["status"], OBSERVED)
            self.assertEqual(report["ordering"], FAIR_ORDER)
            self.assertEqual(report["lane"],
                             {"op": OP, "capability": "local",
                              "task_ids": [alpha1.task_id, alpha2.task_id, beta1.task_id]})
            expected_queue = sorted([alpha1.task_id, alpha2.task_id]) + [beta1.task_id]
            self.assertEqual(report["lane"]["task_ids"], expected_queue)
            self.assertEqual([entry["task_id"] for entry in report["queue"]], expected_queue)
            self.assertEqual([entry["position"] for entry in report["queue"]], [0, 1, 2])
            for entry in report["queue"]:
                self.assertTrue(entry["bound"])
                self.assertEqual(entry["status"], "PENDING")
                self.assertEqual(entry["generation"], 0)
                self.assertEqual(entry["attempts"], 0)
                self.assertIsNone(entry["reason"])
            self.assertEqual(report["queue"][0]["project"], A)
            self.assertEqual(report["queue"][0]["project_last_served"], 0)
            self.assertEqual(report["queue"][2]["project"], B)
            self.assertEqual(report["queue"][2]["project_last_served"], 5)

            head_ctrl = alpha1 if alpha1.task_id == expected_queue[0] else alpha2
            selection = report["selection"]
            self.assertIsNotNone(selection)
            self.assertEqual(selection["task_id"], expected_queue[0])
            self.assertEqual(selection["project"], A)
            self.assertEqual(selection["position"], 0)
            self.assertEqual(selection["status"], "PENDING")
            self.assertEqual(selection["generation"], 0)
            self.assertEqual(selection["attempts"], 0)
            self.assertEqual(selection["priority"], 0)
            self.assertIsNone(selection["reason"])
            self.assertEqual(selection["project_last_served"], 0)
            self.assertEqual(selection["audience"], AUDIENCE)
            self.assertEqual(selection["request_sha256"], head_ctrl.request_sha256)
            origin = store.provenance(selection["task_id"])
            self.assertEqual(selection["origin_sha256"],
                             digest(canonical(origin).encode("utf-8")))
            self.assertEqual(selection["identity"], report["identity"])
            self.assertEqual(len(report["identity"]), 64)
            self.assertFalse(report["global_stop"])

            # The authoritative contract itself agrees with the projection.
            self.assertEqual(self.head_direct(store, schedule).task_id,
                             selection["task_id"])
            # Observation is deterministic and strictly read-only.
            self.assertEqual(observe_selection(store, schedule), report)
            self.assertEqual(self.db_bytes(), bytes_before)
            self.assertEqual(store.status(), status_before)
            self.assertEqual(self.counters(), counters_before)
            self.assertEqual(store.status()["receipts"], [])

    def test_render_confirms_unchanged_selection_current(self):
        with Store(self.path, self.fixtures) as store:
            alpha, _ = self.submit(store, A, "alpha-one")
            beta, _ = self.submit(store, B, "beta-one")
            schedule = AuthorizedDocumentSchedule((alpha, beta))
            bytes_before, counters_before = self.db_bytes(), self.counters()

            report = observe_selection(store, schedule)
            result = render_current_selection(store, schedule, report)
            self.assertEqual(result["status"], CURRENT)
            self.assertEqual(result["selection"], report["selection"])
            self.assertEqual(result["current_identity"], report["identity"])
            self.assertEqual(result["observed_identity"], report["identity"])
            # Rendering again from the same unchanged state stays current.
            again = render_current_selection(store, schedule, report)
            self.assertEqual(again, result)
            self.assertEqual(self.db_bytes(), bytes_before)
            self.assertEqual(self.counters(), counters_before)

    def test_project_stop_row_excluded_from_queue_projection(self):
        with Store(self.path, self.fixtures) as store:
            alpha, _ = self.submit(store, A, "alpha-one")
            beta, _ = self.submit(store, B, "beta-one")
            store.stop(B)
            schedule = AuthorizedDocumentSchedule((alpha, beta))

            report = observe_selection(store, schedule)
            self.assertEqual(report["lane"]["task_ids"], [alpha.task_id])
            self.assertEqual(len(report["queue"]), 1)
            self.assertEqual(report["selection"]["task_id"], alpha.task_id)
            self.assertFalse(report["global_stop"])
            # The stopped project's row still exists; it is only excluded.
            beta_row = store.db.execute("SELECT status FROM tasks WHERE id=?",
                                        (beta.task_id,)).fetchone()
            self.assertEqual(beta_row["status"], "PENDING")

    def test_drifted_audience_controller_row_stays_unbound_without_selection(self):
        with Store(self.path, self.fixtures) as store:
            alpha, _ = self.submit(store, A, "alpha-one")
            drifted = self.controller(A, self.request(A, "alpha-one"),
                                      audience=DRIFTED_AUDIENCE)
            schedule = AuthorizedDocumentSchedule((drifted,))

            report = observe_selection(store, schedule)
            self.assertEqual(report["lane"]["task_ids"], [alpha.task_id])
            self.assertEqual(len(report["queue"]), 1)
            self.assertFalse(report["queue"][0]["bound"])
            self.assertEqual(report["queue"][0]["audience"], DRIFTED_AUDIENCE)
            self.assertIsNone(report["selection"])
            self.assertIsNone(report["identity"])
            result = render_current_selection(store, schedule, report)
            self.assertEqual(result["status"], NO_SELECTION)
            self.assertIsNone(result["selection"])

    # --- negative: identity changed after observation is never current ----

    def test_leased_entry_identity_change_after_observation_not_rendered(self):
        with Store(self.path, self.fixtures) as store:
            alpha, _ = self.submit(store, A, "alpha-one")
            beta, _ = self.submit(store, B, "beta-one")
            schedule = AuthorizedDocumentSchedule((alpha, beta))
            report = observe_selection(store, schedule)
            observed = report["identity"]
            observed_task = report["selection"]["task_id"]

            # Fixture-side simulated concurrent change of that entry's
            # identity: raw state mutation only — no admission, no claim
            # API, no LEASED event, no receipt.
            store.db.execute(
                "UPDATE tasks SET status='LEASED', owner='other-worker',"
                " generation=generation+1, attempts=attempts+1, lease_until=?"
                " WHERE id=?", (2_000_000_000.0, observed_task))
            bytes_before, events_before = self.db_bytes(), store.status()["event_count"]
            counters_before = self.counters()

            fresh = observe_selection(store, schedule)
            self.assertNotEqual(fresh["identity"], observed)
            result = render_current_selection(store, schedule, report)
            self.assertEqual(result["status"], CHANGED)
            self.assertIsNone(result["selection"])
            self.assertEqual(result["observed_identity"], observed)
            self.assertNotEqual(result["current_identity"], observed)
            self.assertEqual(result["current_identity"], fresh["identity"])
            # A different entry leads now, yet it is NOT rendered as current.
            self.assertNotEqual(fresh["selection"]["task_id"], observed_task)
            self.assertIsNone(result["selection"])
            # Rendering performed no admission, no execution, no write.
            self.assertEqual(store.status()["event_count"], events_before)
            self.assertEqual(self.db_bytes(), bytes_before)
            self.assertEqual(self.event_count(store, "LEASED", "DONE_VERIFIED"), 0)
            self.assertEqual(store.status()["receipts"], [])
            # No verification/reader call either: only reads and this render.
            self.assertEqual(self.counters(), counters_before)

    def test_requeued_entry_identity_change_same_head_not_rendered(self):
        with Store(self.path, self.fixtures) as store:
            alpha, _ = self.submit(store, A, "alpha-one")
            schedule = AuthorizedDocumentSchedule((alpha,))
            report = observe_selection(store, schedule)
            observed = report["identity"]

            # The entry was claimed and expired back to PENDING: still the
            # head for _head_locked, but a different entry identity.
            store.db.execute(
                "UPDATE tasks SET generation=generation+1, attempts=attempts+1,"
                " reason='LEASE_EXPIRED', owner=NULL, lease_until=NULL WHERE id=?",
                (alpha.task_id,))
            events_before = store.status()["event_count"]

            direct = self.head_direct(store, schedule)
            self.assertEqual(direct.task_id, report["selection"]["task_id"])
            result = render_current_selection(store, schedule, report)
            self.assertEqual(result["status"], CHANGED)
            self.assertIsNone(result["selection"])
            self.assertEqual(result["reason"], "IDENTITY_MISMATCH")
            self.assertNotEqual(result["current_identity"], observed)
            self.assertEqual(store.status()["event_count"], events_before)
            self.assertEqual(store.status()["receipts"], [])

    def test_peer_priority_change_new_head_not_rendered(self):
        with Store(self.path, self.fixtures) as store:
            alpha, _ = self.submit(store, A, "alpha-one")
            beta, _ = self.submit(store, B, "beta-one")
            schedule = AuthorizedDocumentSchedule((alpha, beta))
            report = observe_selection(store, schedule)
            observed = report["identity"]
            head_task = report["selection"]["task_id"]
            peer_task = beta.task_id if head_task == alpha.task_id else alpha.task_id

            store.db.execute("UPDATE tasks SET priority=10 WHERE id=?", (peer_task,))
            bytes_before = self.db_bytes()
            new_head = self.head_direct(store, schedule)
            self.assertEqual(new_head.task_id, peer_task)

            result = render_current_selection(store, schedule, report)
            self.assertEqual(result["status"], CHANGED)
            self.assertEqual(result["reason"], "IDENTITY_MISMATCH")
            self.assertIsNone(result["selection"])
            self.assertNotEqual(result["current_identity"], observed)
            # The replacement head is explicitly not rendered as current.
            fresh = observe_selection(store, schedule)
            self.assertEqual(fresh["selection"]["task_id"], peer_task)
            self.assertEqual(result["current_identity"], fresh["identity"])
            self.assertEqual(self.db_bytes(), bytes_before)

    def test_tampered_admission_provenance_refuses_observation_and_render(self):
        with Store(self.path, self.fixtures) as store:
            alpha, _ = self.submit(store, A, "alpha-one")
            beta, _ = self.submit(store, B, "beta-one")
            schedule = AuthorizedDocumentSchedule((alpha, beta))
            report = observe_selection(store, schedule)

            # The admission origin of the observed entry no longer
            # authenticates: both observation and render must fail closed.
            store.db.execute(
                "UPDATE events SET detail='{}' WHERE kind='SUBMITTED' AND task_id=?",
                (report["selection"]["task_id"],))
            with self.assertRaisesRegex(Refusal, "DOCUMENT_AUTHORIZED_ORIGIN_MISMATCH"):
                observe_selection(store, schedule)
            result = render_current_selection(store, schedule, report)
            self.assertEqual(result["status"], CHANGED)
            self.assertNotEqual(result["status"], CURRENT)
            self.assertIsNone(result["selection"])
            self.assertEqual(result["reason"], "DOCUMENT_AUTHORIZED_ORIGIN_MISMATCH")
            self.assertIsNone(result["current_identity"])
            self.assertEqual(store.status()["receipts"], [])

    # --- candidate path never admits, executes, or reaches the network ----

    def test_projection_performs_no_admission_execution_or_network(self):
        with Store(self.path, self.fixtures) as store:
            alpha, _ = self.submit(store, A, "alpha-one")
            beta, _ = self.submit(store, B, "beta-one")
            schedule = AuthorizedDocumentSchedule((alpha, beta))
            bytes_before, status_before, counters_before = (
                self.db_bytes(), store.status(), self.counters())

            with patch("socket.socket.connect",
                       side_effect=AssertionError("network forbidden")):
                report = observe_selection(store, schedule)
                result = render_current_selection(store, schedule, report)

            self.assertEqual(result["status"], CURRENT)
            self.assertEqual(self.db_bytes(), bytes_before)
            self.assertEqual(store.status(), status_before)
            self.assertEqual(self.counters(), counters_before)
            self.assertFalse(store.db.in_transaction)
            self.assertEqual(self.event_count(store, "LEASED", "DONE_VERIFIED",
                                              "PARK", "BLOCK"), 0)
            self.assertEqual(store.status()["receipts"], [])

    # --- input contracts fail closed --------------------------------------

    def test_invalid_schedule_store_and_observation_inputs_refused(self):
        with Store(self.path, self.fixtures) as store:
            alpha, _ = self.submit(store, A, "alpha-one")
            schedule = AuthorizedDocumentSchedule((alpha,))
            with self.assertRaisesRegex(Refusal, "PROJECTION_SCHEDULE_INVALID"):
                observe_selection(store, object())
            with self.assertRaisesRegex(Refusal, "PROJECTION_STORE_INVALID"):
                observe_selection(object(), schedule)
            with self.assertRaisesRegex(Refusal, "PROJECTION_SCHEDULE_INVALID"):
                render_current_selection(store, object(), {})
            good = observe_selection(store, schedule)

            broken = dict(good)
            broken["identity"] = "abc"
            with self.assertRaisesRegex(Refusal, "PROJECTION_OBSERVATION_INVALID"):
                render_current_selection(store, schedule, broken)
            broken = dict(good)
            del broken["queue"]
            with self.assertRaisesRegex(Refusal, "PROJECTION_OBSERVATION_INVALID"):
                render_current_selection(store, schedule, broken)
            with self.assertRaisesRegex(Refusal, "PROJECTION_OBSERVATION_INVALID"):
                render_current_selection(store, schedule, {"schema": SCHEMA})
            with self.assertRaisesRegex(Refusal, "PROJECTION_OBSERVATION_INVALID"):
                render_current_selection(store, schedule, None)
            # A perfectly valid observation still renders current afterwards.
            self.assertEqual(render_current_selection(store, schedule, good)["status"],
                             CURRENT)


if __name__ == "__main__":
    unittest.main()
