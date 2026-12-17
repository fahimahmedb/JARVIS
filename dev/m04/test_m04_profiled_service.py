"""M04 offline check against M03's profiled DEV Store. No service access."""
from contextlib import contextmanager
from copy import deepcopy
import json
import unittest
from unittest.mock import patch

from jarvis.core import Refusal, canonical, digest
from jarvis import document_bundle_fixture as bundle
from jarvis import m04_mission as mission
import test_document_bundle_fixture as cases


def setUpModule():
    cases.setUpModule()


@contextmanager
def subject(queries=None):
    f = cases.BundleTests("runTest")
    f.setUp()
    try:
        f.init()
        if queries is not None:
            rows = [dict(row, queries=queries.get(row["path"], row["queries"])) for row in f.rows]
            f.authorization = f.make_auth(rows=rows)
        a = f.authorization
        gate = bundle.prepare_profiled_fixture_document_bundle(
            f.store, f.memory, task_id=f.ident, expected_owner=cases.OWNER, resolve=f.resolve,
            profile_bytes=canonical(mission.PROFILE).encode())
        gate.assert_ready()
        bound = gate.bind(f.lease())
        event = f.events()[0]
        prior = f.store.status()
        with patch.object(f.store, "claim", side_effect=AssertionError("second claim")), \
                patch.object(f.store, "finish", side_effect=AssertionError("M04 finish")), \
                patch.object(f.store, "renew", side_effect=AssertionError("M04 renew")):
            yield f, bound, a, event
        f.assertEqual(f.store.status(), prior)
        f.assertEqual(f.events(), [event])
    finally:
        f.tearDown()


def read(f, bound, a, event, reader=None):
    return mission.consume_profiled(bound, a, project="alpha", task_id=f.ident,
                                    expected_profiled_fence=event["profiled_fence_sha256"],
                                    reader=reader or f.memory.read_document)


def select(packet, bound, a, path):
    key = {k: packet[k] for k in ("project", "task_id", "commit", "profiled_fence_sha256")}
    return mission.select_current_projection(
        packet, bound, a, selection=dict(key, path=path),
        expected_profiled_fence=packet["profiled_fence_sha256"])


class M04ServiceCycle(unittest.TestCase):
    def test_exact_wire_and_handoff_identity_and_single_consumer(self):
        with subject() as (f, bound, a, event):
            with patch.object(f.memory, "read_document", wraps=f.memory.read_document) as reader:
                packet = read(f, bound, a, event, reader)
                handoff, wires = mission.review_inputs(packet)
                self.assertEqual(handoff["observed_read_count"], 8)
                for path, wire in wires.items():
                    self.assertEqual(select(packet, bound, a, path)["projection"].encode(), wire)
                self.assertEqual(len(wires), 3)
                self.assertEqual(handoff["profiled_fence_sha256"], event["profiled_fence_sha256"])
                self.assertNotIn("wires", handoff)
                self.assertEqual(handoff["task_finish"], "NOT_EXECUTED")
                if handoff["commit"] == "98c75a6fc237ce70d589f29ca2c8e6904d03697b":
                    raw = json.dumps(handoff, ensure_ascii=False, separators=(",", ":")).encode()
                    self.assertEqual(digest(raw), "22bcf0dc5b624a5272486cfdf2a1e4b68b0d0bbfa5fd08b0992f474ddf1d5e76")
                handoff["sources"].clear()
                self.assertEqual(len(packet["sources"]), 3)
                with self.assertRaisesRegex(Refusal, "ALREADY_EMITTED"):
                    read(f, bound, a, event, reader)
                self.assertEqual(reader.call_count, 8)

    def test_blank_plan_has_no_lingering_projection(self):
        with subject({cases.C: []}) as (f, bound, a, event):
            packet = read(f, bound, a, event)
            self.assertEqual(packet["observed_read_count"], 7)
            view = select(packet, bound, a, cases.C)
            self.assertEqual(view["status"], "NOT_REQUESTED")
            self.assertIsNone(view["projection"])
            packet["wires"][cases.C] = packet["wires"][cases.A]
            with self.assertRaisesRegex(Refusal, "UNREQUESTED"):
                mission.review_inputs(packet)

    def test_pages_only_does_not_make_an_empty_search(self):
        with subject({p: [] for p in cases.SOURCES}) as (f, bound, a, event):
            handoff, wires = mission.review_inputs(read(f, bound, a, event))
            self.assertEqual(handoff["observed_read_count"], 5)
            self.assertEqual(wires, {})

    def test_unmatched_term_not_equivalent_to_no_search(self):
        with subject({cases.A: ["missing"]}) as (f, bound, a, event):
            packet = read(f, bound, a, event)
            wire = select(packet, bound, a, cases.A)["projection"]
            self.assertEqual(json.loads(wire)["searches"][0]["matching_lines"], 0)

    def test_no_laundering_mutated_metadata(self):
        with subject() as (f, bound, a, event):
            packet = read(f, bound, a, event)
            bad = deepcopy(packet)
            bad["observations"].reverse()
            with self.assertRaisesRegex(Refusal, "OPERATION_ORDER"):
                mission.review_inputs(bad)
            for updates in ({"objective_version": True}, {"clearance_granted": True},
                            {"observed_read_count": 8.0}, {"task_finish": "DONE"},
                            {"profiled_fence_sha256": event["fence_sha256"]},
                            {"another": "field"}):
                with self.subTest(updates=updates), self.assertRaises(Refusal):
                    mission.review_inputs(dict(packet, **updates))
            swapped = deepcopy(packet)
            swapped["wires"][cases.B] = packet["wires"][cases.A]
            for k in ("wire_sha256", "canonical_sha256", "request_sha256"):
                swapped["sources"][1][k] = packet["sources"][0][k]
            with self.assertRaises(Refusal):
                select(swapped, bound, a, cases.B)
            with self.assertRaises(Refusal):
                select(dict(packet, request_digest="0" * 64), bound, a, cases.A)

    def test_foreign_fence_refused_before_any_reader(self):
        with subject() as (f, bound, a, event):
            with patch.object(f.memory, "read_document", side_effect=AssertionError("foreign read")) as reader:
                with self.assertRaisesRegex(Refusal, "PROFILED_FENCE_MISMATCH"):
                    read(f, bound, a, dict(event, profiled_fence_sha256=event["fence_sha256"]), reader)
                reader.assert_not_called()

    def test_request_changes_between_two_operations(self):
        with subject() as (f, bound, a, event):
            attempts = []

            def reader(grant, path):
                attempts.append(path)
                f.authorization = f.make_auth(objective_version=2)
                return f.memory.read_document(grant, path)

            with self.assertRaisesRegex(Refusal, "AUTHORIZATION_CHANGED"):
                read(f, bound, a, event, reader)
            self.assertEqual(attempts, [cases.A])
            f.authorization = a
            with self.assertRaisesRegex(Refusal, "REVOKED"):
                read(f, bound, a, event)

    def test_request_changes_before_selection(self):
        with subject() as (f, bound, a, event):
            packet = read(f, bound, a, event)
            f.authorization = f.make_auth(objective_version=2)
            with self.assertRaisesRegex(Refusal, "AUTHORIZATION_CHANGED"):
                select(packet, bound, a, cases.A)

    def test_five_queries_fail_before_claim(self):
        with self.assertRaisesRegex(Refusal, "QUERY_PROFILE_UNSUPPORTED"):
            with subject({cases.A: ["1", "2", "3", "4", "5"]}):
                self.fail("unsupported queries reached a lease")


if __name__ == "__main__":
    unittest.main()
