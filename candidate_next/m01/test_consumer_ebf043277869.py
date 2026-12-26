"""Tests for the M01 isolated fixture consumer (task ebf043277869).

Covers the acceptance set for consuming the verified B31-R07-CONSUMER-ADAPTER
receipt without rerunning it: nominal consumption preserving the original
evidence digests and project/right scope, explicit UNKNOWN qualification,
idempotent readback, duplicate receipt without double effect, and fail-closed
refusal on missing, revoked, stale, out-of-scope or tampered sources.
Pure fixture tests: no network, no filesystem writes, no external tools.
"""

from __future__ import annotations

import copy
import inspect
import unittest

from consumer_ebf043277869 import (
    CONSUMED_TASK_ID,
    ORIGINAL_CONSUMER_ACK,
    ORIGINAL_FIXTURE,
    ORIGINAL_SCOPE,
    ORIGINAL_SETTLEMENT,
    ORIGINAL_SOURCE_SHA256,
    PINNED_FIXTURE_SHA256,
    ConsumptionRefused,
    Consumer,
    canonical_bytes,
    original_fixture,
    sha256_hex,
)


class PinnedFixtureIntegrityTests(unittest.TestCase):
    def test_pinned_fixture_matches_its_declared_digests(self):
        # The embedded fixture is the exact controller-pinned evidence.
        self.assertEqual(ORIGINAL_FIXTURE["source_sha256"], ORIGINAL_SOURCE_SHA256)
        self.assertEqual(
            sha256_hex(canonical_bytes(ORIGINAL_FIXTURE)),
            PINNED_FIXTURE_SHA256,
        )
        self.assertEqual(ORIGINAL_FIXTURE["receipt"]["task_id"], CONSUMED_TASK_ID)
        self.assertEqual(len(ORIGINAL_FIXTURE["receipt"]["artifact_sha256"]), 6)

    def test_original_fixture_returns_private_copies(self):
        first = original_fixture()
        first["receipt"]["settlement"] = "TAMPERED"
        first["source_sha256"] = "0" * 64
        fresh = original_fixture()
        self.assertEqual(fresh["receipt"]["settlement"], ORIGINAL_SETTLEMENT)
        self.assertEqual(fresh["source_sha256"], ORIGINAL_SOURCE_SHA256)
        self.assertEqual(first["receipt"]["settlement"], "TAMPERED")


class NominalConsumptionTests(unittest.TestCase):
    def test_nominal_consume_preserves_evidence_scope_and_unknowns(self):
        consumer = Consumer()
        result = consumer.consume(original_fixture())
        self.assertEqual(result["status"], "CONSUMED_LOCAL_FIXTURE_NOT_RERUN")
        self.assertFalse(result["duplicate"])
        self.assertFalse(result["rerun"])
        self.assertEqual(result["external_actions"], 0)
        self.assertFalse(result["shared_runtime_changed"])
        self.assertEqual(result["consumer_task"], "B31-M01-CONSUMER-EBF043277869")
        self.assertEqual(result["consumer_role"], "M01")
        self.assertEqual(result["consumed_task_id"], CONSUMED_TASK_ID)
        self.assertEqual(result["evidence_digest"], PINNED_FIXTURE_SHA256)
        # Original evidence digests preserved verbatim.
        self.assertEqual(result["original_source_sha256"], ORIGINAL_SOURCE_SHA256)
        self.assertEqual(
            result["original_log_sha256"],
            "facb5513bb65424372a6e06d12e78e080a7d89acf279ef366d668e036a799500",
        )
        self.assertEqual(result["original_base_sha"], "61ce3728c34bafa7499c798ceb2b5c31b3e5e39d")
        self.assertEqual(
            result["original_artifact_sha256"],
            ORIGINAL_FIXTURE["receipt"]["artifact_sha256"],
        )
        # Original project/right scope preserved verbatim.
        self.assertEqual(result["original_scope"], ORIGINAL_SCOPE)
        self.assertEqual(result["original_settlement"], ORIGINAL_SETTLEMENT)
        self.assertEqual(result["original_consumer_ack"], ORIGINAL_CONSUMER_ACK)
        # Cross-platform evidence preserved verbatim inside the full receipt.
        self.assertEqual(result["original_receipt"], ORIGINAL_FIXTURE["receipt"])
        self.assertEqual(result["original_receipt"]["host_os_arch"], "Linux/x86_64")
        self.assertEqual(result["original_receipt"]["runtime_versions"], "3.12.16")
        # Explicit unknowns: no product/native qualification claimed.
        self.assertEqual(
            result["qualification"],
            {"live": "UNKNOWN", "product": "UNKNOWN", "native": "UNKNOWN"},
        )
        self.assertEqual(result["consumption_seq"], 1)

    def test_readback_is_idempotent_and_deterministic(self):
        consumer = Consumer()
        consumed = consumer.consume(original_fixture())
        first = consumer.readback()
        second = consumer.readback()
        third = consumer.readback()
        self.assertEqual(first, second)
        self.assertEqual(second, third)
        self.assertEqual(first, consumed)
        # Readback returns an isolated copy: mutating it cannot corrupt state.
        first["status"] = "MUTATED_BY_CALLER"
        self.assertNotEqual(consumer.readback()["status"], "MUTATED_BY_CALLER")
        # Deterministic across fresh consumer instances.
        other = Consumer()
        self.assertEqual(other.consume(original_fixture()), consumed)
        usage = consumer.usage()
        self.assertEqual(usage["consumed_unique"], 1)
        self.assertEqual(usage["readback_calls"], 4)
        self.assertEqual(usage["external_actions"], 0)
        self.assertFalse(usage["rerun"])

    def test_consume_accepts_canonical_json_bytes(self):
        consumer = Consumer()
        result = consumer.consume(canonical_bytes(original_fixture()))
        self.assertEqual(result["status"], "CONSUMED_LOCAL_FIXTURE_NOT_RERUN")
        self.assertEqual(result["evidence_digest"], PINNED_FIXTURE_SHA256)


class MissingSourceTests(unittest.TestCase):
    def test_missing_or_malformed_source_fails_closed(self):
        consumer = Consumer()
        for bad in (None, {}, [], 42, "text", b"", b"not json", b"\xff\xfe", b'{"receipt": 1}'):
            with self.assertRaises(ConsumptionRefused) as ctx:
                consumer.consume(bad)
            self.assertEqual(ctx.exception.reason, "SOURCE_MISSING")
        # Incomplete structures are missing sources too.
        for removal in ("receipt", "scope", "source_sha256"):
            fixture = original_fixture()
            del fixture[removal]
            with self.assertRaises(ConsumptionRefused) as ctx:
                consumer.consume(fixture)
            self.assertEqual(ctx.exception.reason, "SOURCE_MISSING")
        for removal in ("artifact_sha256", "task_id", "settlement", "consumer_ack", "spend_usd"):
            fixture = original_fixture()
            del fixture["receipt"][removal]
            with self.assertRaises(ConsumptionRefused) as ctx:
                consumer.consume(fixture)
            self.assertEqual(ctx.exception.reason, "SOURCE_MISSING")
        fixture = original_fixture()
        fixture["receipt"]["artifact_sha256"] = "flat"
        with self.assertRaises(ConsumptionRefused) as ctx:
            consumer.consume(fixture)
        self.assertEqual(ctx.exception.reason, "SOURCE_MISSING")

    def test_nothing_recorded_after_missing_sources(self):
        consumer = Consumer()
        with self.assertRaises(ConsumptionRefused):
            consumer.consume(None)
        readback = consumer.readback()
        self.assertEqual(readback["status"], "NO_CONSUMPTION_FAIL_CLOSED")
        self.assertIsNone(readback["evidence_digest"])
        self.assertEqual(
            readback["qualification"],
            {"live": "UNKNOWN", "product": "UNKNOWN", "native": "UNKNOWN"},
        )
        self.assertEqual(consumer.usage()["consumed_unique"], 0)


class RevokedSourceTests(unittest.TestCase):
    def test_explicit_revocation_marker_refused(self):
        consumer = Consumer()
        fixture = original_fixture()
        fixture["revoked"] = True
        with self.assertRaises(ConsumptionRefused) as ctx:
            consumer.consume(fixture)
        self.assertEqual(ctx.exception.reason, "REVOKED_SOURCE")

    def test_revoked_settlement_refused(self):
        consumer = Consumer()
        fixture = original_fixture()
        fixture["receipt"]["settlement"] = "REVOKED_DONE_LOCAL"
        with self.assertRaises(ConsumptionRefused) as ctx:
            consumer.consume(fixture)
        self.assertEqual(ctx.exception.reason, "REVOKED_SOURCE")
        self.assertEqual(consumer.readback()["status"], "NO_CONSUMPTION_FAIL_CLOSED")


class StaleSourceTests(unittest.TestCase):
    def test_declared_digest_other_than_original_is_stale(self):
        consumer = Consumer()
        fixture = original_fixture()
        fixture["source_sha256"] = "0" * 64
        with self.assertRaises(ConsumptionRefused) as ctx:
            consumer.consume(fixture)
        self.assertEqual(ctx.exception.reason, "STALE_SOURCE")

    def test_wrong_task_identity_refused(self):
        consumer = Consumer()
        fixture = original_fixture()
        fixture["receipt"]["task_id"] = "B31-OTHER-TASK"
        with self.assertRaises(ConsumptionRefused) as ctx:
            consumer.consume(fixture)
        self.assertEqual(ctx.exception.reason, "WRONG_TASK")
        self.assertEqual(consumer.usage()["consumed_unique"], 0)


class TamperedEvidenceTests(unittest.TestCase):
    def test_artifact_digest_tampering_refused(self):
        consumer = Consumer()
        fixture = original_fixture()
        fixture["receipt"]["artifact_sha256"]["README.md"] = "0" * 64
        with self.assertRaises(ConsumptionRefused) as ctx:
            consumer.consume(fixture)
        self.assertEqual(ctx.exception.reason, "EVIDENCE_DIGEST_MISMATCH")

    def test_any_other_field_drift_refused(self):
        consumer = Consumer()
        for mutate in (
            lambda f: f["receipt"].__setitem__("test_count", 11),
            lambda f: f["receipt"].__setitem__("host_os_arch", "Linux/aarch64"),
            lambda f: f.__setitem__("extra_field", 1),
        ):
            fixture = original_fixture()
            mutate(fixture)
            with self.assertRaises(ConsumptionRefused) as ctx:
                consumer.consume(fixture)
            self.assertEqual(ctx.exception.reason, "EVIDENCE_DIGEST_MISMATCH")


class ScopeRightsTests(unittest.TestCase):
    def test_scope_or_right_deviation_refused(self):
        consumer = Consumer()
        mutations = (
            lambda f: f.__setitem__("scope", "PRODUCT_Q"),
            lambda f: f["receipt"].__setitem__("settlement", "DONE_NATIVE_QUALIFIED"),
            lambda f: f["receipt"].__setitem__("consumer_ack", "ACTUAL_PENDING M03/M06"),
            lambda f: f["receipt"].__setitem__("consumer_ack", "DONE M01/M03/M06"),
            lambda f: f["receipt"].__setitem__("spend_usd", 1),
            lambda f: f["receipt"].__setitem__("model_calls", 2),
            lambda f: f["receipt"].__setitem__("rc", 1),
        )
        for mutate in mutations:
            fixture = original_fixture()
            mutate(fixture)
            with self.assertRaises(ConsumptionRefused) as ctx:
                consumer.consume(fixture)
            self.assertEqual(ctx.exception.reason, "SCOPE_RIGHTS_REFUSED")
        # Fail closed: no consumption recorded by any scope deviation.
        self.assertEqual(consumer.readback()["status"], "NO_CONSUMPTION_FAIL_CLOSED")


class DuplicateReceiptTests(unittest.TestCase):
    def test_duplicate_receipt_is_idempotent_without_double_effect(self):
        consumer = Consumer()
        first = consumer.consume(original_fixture())
        second = consumer.consume(original_fixture())
        self.assertFalse(first["duplicate"])
        self.assertTrue(second["duplicate"])
        # The duplicate is the same single consumption, not a second one.
        normalized = copy.deepcopy(second)
        normalized["duplicate"] = False
        self.assertEqual(normalized, first)
        self.assertEqual(second["consumption_seq"], 1)
        self.assertEqual(first["consumption_seq"], 1)
        # Stored readback unaffected by the duplicate presentation.
        self.assertEqual(consumer.readback(), first)
        self.assertEqual(consumer.usage()["consumed_unique"], 1)
        self.assertEqual(consumer.usage()["consume_calls"], 2)

    def test_duplicate_via_bytes_presentation_is_same_consumption(self):
        consumer = Consumer()
        first = consumer.consume(original_fixture())
        again = consumer.consume(canonical_bytes(original_fixture()))
        self.assertTrue(again["duplicate"])
        self.assertEqual(again["evidence_digest"], first["evidence_digest"])
        self.assertEqual(consumer.usage()["consumed_unique"], 1)

    def test_refusals_do_not_disturb_existing_consumption(self):
        consumer = Consumer()
        first = consumer.consume(original_fixture())
        with self.assertRaises(ConsumptionRefused):
            consumer.consume(None)
        stale = original_fixture()
        stale["source_sha256"] = "1" * 64
        with self.assertRaises(ConsumptionRefused):
            consumer.consume(stale)
        self.assertEqual(consumer.readback(), first)
        self.assertEqual(consumer.usage()["consumed_unique"], 1)


class IsolationTests(unittest.TestCase):
    def test_module_has_no_external_action_surface(self):
        import consumer_ebf043277869 as module

        source = inspect.getsource(module)
        for forbidden in (
            "import socket",
            "import subprocess",
            "import os",
            "import sys",
            "urllib",
            "requests",
            "open(",
            "exec(",
            "eval(",
            "__import__",
            "import candidate_next",
            "from candidate_next",
        ):
            self.assertNotIn(forbidden, source)
        # The previous task is not rerun: R07 code is only pinned data here.
        self.assertIn("candidate_next/r07/consumer_ack_adapter.py", source)  # artifact name, data only
        result = Consumer().consume(original_fixture())
        self.assertFalse(result["rerun"])
        self.assertEqual(result["external_actions"], 0)


if __name__ == "__main__":
    unittest.main()
