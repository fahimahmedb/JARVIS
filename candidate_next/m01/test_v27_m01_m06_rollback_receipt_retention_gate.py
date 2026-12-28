"""Tests for the M01 rollback receipt retention gate consumed by M06 readback.

Nominal, restart/idempotency, boundary and adversarial coverage. Zero skips.
"""
import json
import os
import pathlib
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_m01_m06_rollback_receipt_retention_gate import (
    NEGATIVE_SCHEMA,
    READBACK_SCHEMA,
    RECEIPT_SCHEMA,
    SCHEMA,
    STAGES,
    RollbackReceiptError,
    RollbackReceiptGate,
    RetainedReceiptStore,
    _canonical,
    ledger_key,
    payload_digest,
    readback_receipt,
    receipt_content,
    receipt_digest,
)

RELEASE = "rel-2026-12-28"
STAGE = "M03"
STEP = "undo-deploy"
PAYLOAD = {"release_id": RELEASE, "restore_point": "inv-sha-1234", "files": 3}


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="rb_receipt_test_")
        self.ledger = os.path.join(self.dir, "rollback_ledger.json")
        self.store = RetainedReceiptStore(self.ledger)
        self.gate = RollbackReceiptGate(self.store)

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def restart(self):
        """Simulate a process restart: a fresh consumer of the same ledger."""
        self.store = RetainedReceiptStore(self.ledger)
        self.gate = RollbackReceiptGate(self.store)
        return self.gate

    def ledger_bytes(self):
        with open(self.ledger, "rb") as handle:
            return handle.read()

    def write_ledger_text(self, text):
        with open(self.ledger, "w", encoding="utf-8") as handle:
            handle.write(text)


class TestEmissionNominal(Base):
    def test_emit_returns_retained_receipt_with_exact_digest(self):
        receipt = self.gate.emit_rollback(RELEASE, STAGE, STEP, PAYLOAD)
        self.assertEqual(receipt["schema"], RECEIPT_SCHEMA)
        self.assertEqual(receipt["release_id"], RELEASE)
        self.assertEqual(receipt["stage"], STAGE)
        self.assertEqual(receipt["step"], STEP)
        self.assertEqual(receipt["payload"], PAYLOAD)
        self.assertEqual(receipt["receipt_sha256"], receipt_digest(RELEASE, STAGE, STEP, PAYLOAD))
        self.assertRegex(receipt["receipt_sha256"], r"^[0-9a-f]{64}$")

    def test_receipt_is_retained_in_store_and_on_disk(self):
        self.gate.emit_rollback(RELEASE, STAGE, STEP, PAYLOAD)
        self.assertEqual(self.store.count, 1)
        self.assertEqual(self.store.release_count(RELEASE), 1)
        self.assertTrue(os.path.isfile(self.ledger))
        restored = RetainedReceiptStore(self.ledger)
        self.assertEqual(restored.count, 1)

    def test_count_tracks_retained_receipts_per_release(self):
        self.gate.emit_rollback(RELEASE, STAGE, STEP, PAYLOAD)
        self.gate.emit_rollback("rel-other", STAGE, STEP, {"x": 1})
        self.assertEqual(self.store.count, 2)
        self.assertEqual(self.store.release_count(RELEASE), 1)
        self.assertEqual(self.store.release_count("rel-other"), 1)
        self.assertEqual(self.store.release_count("rel-absent"), 0)

    def test_all_stages_accepted(self):
        for index, stage in enumerate(STAGES):
            self.gate.emit_rollback(RELEASE, stage, f"step-{index}", {"stage": stage})
        self.assertEqual(self.store.count, len(STAGES))
        self.assertEqual(self.store.release_count(RELEASE), len(STAGES))

    def test_distinct_steps_are_distinct_receipts(self):
        first = self.gate.emit_rollback(RELEASE, STAGE, "step-a", {"p": 1})
        second = self.gate.emit_rollback(RELEASE, STAGE, "step-b", {"p": 2})
        self.assertNotEqual(first["receipt_sha256"], second["receipt_sha256"])
        self.assertEqual(self.store.release_count(RELEASE), 2)

    def test_get_receipt_returns_defensive_copy(self):
        self.gate.emit_rollback(RELEASE, STAGE, STEP, PAYLOAD)
        receipt = self.gate.get_receipt(RELEASE, STAGE, STEP)
        receipt["payload"]["tampered"] = True
        again = self.gate.get_receipt(RELEASE, STAGE, STEP)
        self.assertNotIn("tampered", again["payload"])
        self.assertEqual(again["payload"], PAYLOAD)

    def test_receipt_content_projection_excludes_digest(self):
        content = receipt_content(RELEASE, STAGE, STEP, PAYLOAD)
        self.assertEqual(sorted(content), ["payload", "release_id", "stage", "step"])

    def test_unicode_payload_survives_restart_with_same_digest(self):
        payload = {"note": "caf\u00e9 rollback", "n": 1}
        receipt = self.gate.emit_rollback(RELEASE, STAGE, STEP, payload)
        self.restart()
        replayed = self.gate.emit_rollback(RELEASE, STAGE, STEP, payload)
        self.assertEqual(replayed["receipt_sha256"], receipt["receipt_sha256"])


class TestIdempotentReplay(Base):
    def test_same_payload_replay_returns_same_receipt(self):
        first = self.gate.emit_rollback(RELEASE, STAGE, STEP, PAYLOAD)
        second = self.gate.emit_rollback(RELEASE, STAGE, STEP, dict(PAYLOAD))
        self.assertEqual(first, second)
        self.assertEqual(self.store.count, 1)
        self.assertEqual(self.store.negative_count, 0)

    def test_restart_replay_preserves_one_retained_receipt(self):
        receipt = self.gate.emit_rollback(RELEASE, STAGE, STEP, PAYLOAD)
        self.restart()
        replayed = self.gate.emit_rollback(RELEASE, STAGE, STEP, PAYLOAD)
        self.assertEqual(replayed["receipt_sha256"], receipt["receipt_sha256"])
        self.assertEqual(self.store.count, 1)
        self.assertEqual(self.store.release_count(RELEASE), 1)
        self.assertEqual(self.store.negative_count, 0)

    def test_replay_is_keyed_per_step(self):
        self.gate.emit_rollback(RELEASE, STAGE, "step-a", PAYLOAD)
        self.gate.emit_rollback(RELEASE, STAGE, "step-b", PAYLOAD)
        self.assertEqual(self.store.count, 2)


class TestDuplicateAppend(Base):
    def test_duplicate_append_with_different_payload_refused(self):
        self.gate.emit_rollback(RELEASE, STAGE, STEP, PAYLOAD)
        with self.assertRaises(RollbackReceiptError) as ctx:
            self.gate.emit_rollback(RELEASE, STAGE, STEP, {"release_id": RELEASE, "restore_point": "other"})
        self.assertEqual(ctx.exception.reason, "DUPLICATE_APPEND")

    def test_duplicate_append_retains_negative_evidence(self):
        receipt = self.gate.emit_rollback(RELEASE, STAGE, STEP, PAYLOAD)
        conflict = {"release_id": RELEASE, "restore_point": "rewritten"}
        with self.assertRaises(RollbackReceiptError):
            self.gate.emit_rollback(RELEASE, STAGE, STEP, conflict)
        negative = self.store.negative()
        self.assertEqual(len(negative), 1)
        record = negative[0]
        self.assertEqual(record["schema"], NEGATIVE_SCHEMA)
        self.assertEqual(record["reason"], "DUPLICATE_APPEND")
        self.assertEqual(record["release_id"], RELEASE)
        self.assertEqual(record["stage"], STAGE)
        self.assertEqual(record["step"], STEP)
        self.assertEqual(record["conflict_payload_sha256"], payload_digest(conflict))
        self.assertEqual(record["retained_receipt_sha256"], receipt["receipt_sha256"])

    def test_duplicate_append_leaves_original_receipt_intact(self):
        receipt = self.gate.emit_rollback(RELEASE, STAGE, STEP, PAYLOAD)
        with self.assertRaises(RollbackReceiptError):
            self.gate.emit_rollback(RELEASE, STAGE, STEP, {"release_id": RELEASE})
        self.assertEqual(self.store.count, 1)
        kept = self.gate.get_receipt(RELEASE, STAGE, STEP)
        self.assertEqual(kept["payload"], PAYLOAD)
        self.assertEqual(kept["receipt_sha256"], receipt["receipt_sha256"])

    def test_duplicate_append_is_idempotent_in_negative_evidence(self):
        self.gate.emit_rollback(RELEASE, STAGE, STEP, PAYLOAD)
        conflict = {"release_id": RELEASE, "restore_point": "rewritten"}
        for _ in range(3):
            with self.assertRaises(RollbackReceiptError) as ctx:
                self.gate.emit_rollback(RELEASE, STAGE, STEP, conflict)
            self.assertEqual(ctx.exception.reason, "DUPLICATE_APPEND")
        self.assertEqual(self.store.negative_count, 1)

    def test_distinct_conflicts_are_retained_separately(self):
        self.gate.emit_rollback(RELEASE, STAGE, STEP, PAYLOAD)
        for tag in ("a", "b"):
            with self.assertRaises(RollbackReceiptError):
                self.gate.emit_rollback(RELEASE, STAGE, STEP, {"tag": tag})
        self.assertEqual(self.store.negative_count, 2)

    def test_different_step_is_not_a_duplicate_append(self):
        self.gate.emit_rollback(RELEASE, STAGE, "step-a", PAYLOAD)
        receipt = self.gate.emit_rollback(RELEASE, STAGE, "step-b", PAYLOAD)
        self.assertEqual(self.store.count, 2)
        self.assertEqual(self.store.negative_count, 0)
        self.assertEqual(receipt["receipt_sha256"], receipt_digest(RELEASE, STAGE, "step-b", PAYLOAD))


class TestRestartRetention(Base):
    def test_restart_then_replay_then_duplicate_then_restart(self):
        receipt = self.gate.emit_rollback(RELEASE, STAGE, STEP, PAYLOAD)
        self.restart()
        replayed = self.gate.emit_rollback(RELEASE, STAGE, STEP, PAYLOAD)
        self.assertEqual(replayed["receipt_sha256"], receipt["receipt_sha256"])
        conflict = {"release_id": RELEASE, "restore_point": "rewritten"}
        with self.assertRaises(RollbackReceiptError) as ctx:
            self.gate.emit_rollback(RELEASE, STAGE, STEP, conflict)
        self.assertEqual(ctx.exception.reason, "DUPLICATE_APPEND")
        self.restart()
        self.assertEqual(self.store.count, 1)
        self.assertEqual(self.store.release_count(RELEASE), 1)
        self.assertEqual(self.store.negative_count, 1)
        kept = self.gate.get_receipt(RELEASE, STAGE, STEP)
        self.assertEqual(kept["receipt_sha256"], receipt["receipt_sha256"])
        self.assertEqual(kept["payload"], PAYLOAD)

    def test_replay_of_conflicting_payload_after_restart_stays_idempotent(self):
        self.gate.emit_rollback(RELEASE, STAGE, STEP, PAYLOAD)
        conflict = {"release_id": RELEASE, "restore_point": "rewritten"}
        self.restart()
        for _ in range(2):
            with self.assertRaises(RollbackReceiptError) as ctx:
                self.gate.emit_rollback(RELEASE, STAGE, STEP, conflict)
            self.assertEqual(ctx.exception.reason, "DUPLICATE_APPEND")
        self.assertEqual(self.store.negative_count, 1)
        self.assertEqual(self.store.count, 1)

    def test_negative_evidence_survives_restart(self):
        self.gate.emit_rollback(RELEASE, STAGE, STEP, PAYLOAD)
        conflict = {"release_id": RELEASE}
        with self.assertRaises(RollbackReceiptError):
            self.gate.emit_rollback(RELEASE, STAGE, STEP, conflict)
        self.restart()
        negative = self.store.negative()
        self.assertEqual(len(negative), 1)
        self.assertEqual(negative[0]["conflict_payload_sha256"], payload_digest(conflict))
        self.assertEqual(negative[0]["reason"], "DUPLICATE_APPEND")

    def test_readback_stays_positive_after_duplicate_append_refusal(self):
        receipt = self.gate.emit_rollback(RELEASE, STAGE, STEP, PAYLOAD)
        with self.assertRaises(RollbackReceiptError):
            self.gate.emit_rollback(RELEASE, STAGE, STEP, {"release_id": RELEASE})
        report = readback_receipt(
            self.ledger, release_id=RELEASE, stage=STAGE, step=STEP,
            expected_digest=receipt["receipt_sha256"], expected_count=1)
        self.assertTrue(report["positive"])
        self.assertEqual(report["observed_release_count"], 1)
        self.assertEqual(report["negative_evidence_count"], 1)


class TestLedgerValidation(Base):
    def test_unreadable_json_refused_as_corrupt_snapshot(self):
        self.write_ledger_text("{bad")
        with self.assertRaises(RollbackReceiptError) as ctx:
            RetainedReceiptStore(self.ledger)
        self.assertEqual(ctx.exception.reason, "CORRUPT_SNAPSHOT")

    def test_non_object_json_refused_as_corrupt_snapshot(self):
        self.write_ledger_text("[]")
        with self.assertRaises(RollbackReceiptError) as ctx:
            RetainedReceiptStore(self.ledger)
        self.assertEqual(ctx.exception.reason, "CORRUPT_SNAPSHOT")

    def test_wrong_ledger_schema_refused(self):
        self.gate.emit_rollback(RELEASE, STAGE, STEP, PAYLOAD)
        parsed = json.loads(self.ledger_bytes().decode("utf-8"))
        parsed["schema"] = "someone.else.v9"
        self.write_ledger_text(_canonical(parsed))
        with self.assertRaises(RollbackReceiptError) as ctx:
            RetainedReceiptStore(self.ledger)
        self.assertEqual(ctx.exception.reason, "CORRUPT_SNAPSHOT")

    def test_tampered_payload_refused_by_digest_recomputation(self):
        self.gate.emit_rollback(RELEASE, STAGE, STEP, PAYLOAD)
        parsed = json.loads(self.ledger_bytes().decode("utf-8"))
        key = ledger_key(RELEASE, STAGE, STEP)
        parsed["receipts"][key]["payload"]["files"] = 999
        self.write_ledger_text(_canonical(parsed))
        with self.assertRaises(RollbackReceiptError) as ctx:
            RetainedReceiptStore(self.ledger)
        self.assertEqual(ctx.exception.reason, "CORRUPT_SNAPSHOT")

    def test_tampered_digest_refused_by_recomputation(self):
        self.gate.emit_rollback(RELEASE, STAGE, STEP, PAYLOAD)
        parsed = json.loads(self.ledger_bytes().decode("utf-8"))
        key = ledger_key(RELEASE, STAGE, STEP)
        parsed["receipts"][key]["receipt_sha256"] = "0" * 64
        self.write_ledger_text(_canonical(parsed))
        with self.assertRaises(RollbackReceiptError) as ctx:
            RetainedReceiptStore(self.ledger)
        self.assertEqual(ctx.exception.reason, "CORRUPT_SNAPSHOT")

    def test_tampered_negative_record_refused(self):
        self.gate.emit_rollback(RELEASE, STAGE, STEP, PAYLOAD)
        with self.assertRaises(RollbackReceiptError):
            self.gate.emit_rollback(RELEASE, STAGE, STEP, {"conflict": True})
        parsed = json.loads(self.ledger_bytes().decode("utf-8"))
        parsed["negative"][0]["reason"] = "SOMETHING_ELSE"
        self.write_ledger_text(_canonical(parsed))
        with self.assertRaises(RollbackReceiptError) as ctx:
            RetainedReceiptStore(self.ledger)
        self.assertEqual(ctx.exception.reason, "CORRUPT_SNAPSHOT")

    def test_bad_stage_in_loaded_record_refused(self):
        self.gate.emit_rollback(RELEASE, STAGE, STEP, PAYLOAD)
        parsed = json.loads(self.ledger_bytes().decode("utf-8"))
        key = ledger_key(RELEASE, STAGE, STEP)
        parsed["receipts"][key]["stage"] = "M99"
        self.write_ledger_text(_canonical(parsed))
        with self.assertRaises(RollbackReceiptError) as ctx:
            RetainedReceiptStore(self.ledger)
        self.assertEqual(ctx.exception.reason, "CORRUPT_SNAPSHOT")

    def test_put_with_unbound_key_refused(self):
        record = {
            "schema": RECEIPT_SCHEMA,
            "release_id": RELEASE,
            "stage": STAGE,
            "step": STEP,
            "payload": PAYLOAD,
            "receipt_sha256": receipt_digest(RELEASE, STAGE, STEP, PAYLOAD),
        }
        with self.assertRaises(RollbackReceiptError) as ctx:
            self.store.put("not-the-bound-key", record)
        self.assertEqual(ctx.exception.reason, "INVALID_RECORD")

    def test_put_with_wrong_digest_refused(self):
        record = {
            "schema": RECEIPT_SCHEMA,
            "release_id": RELEASE,
            "stage": STAGE,
            "step": STEP,
            "payload": PAYLOAD,
            "receipt_sha256": "f" * 64,
        }
        with self.assertRaises(RollbackReceiptError) as ctx:
            self.store.put(ledger_key(RELEASE, STAGE, STEP), record)
        self.assertEqual(ctx.exception.reason, "INVALID_RECORD")


class TestReadbackNominal(Base):
    def test_positive_readback_from_path_with_exact_digest_and_count(self):
        receipt = self.gate.emit_rollback(RELEASE, STAGE, STEP, PAYLOAD)
        report = readback_receipt(
            self.ledger, release_id=RELEASE, stage=STAGE, step=STEP,
            expected_digest=receipt["receipt_sha256"], expected_count=1)
        self.assertTrue(report["positive"])
        self.assertIsNone(report["reason"])
        self.assertEqual(report["schema"], READBACK_SCHEMA)
        self.assertTrue(report["digest_match"])
        self.assertTrue(report["count_match"])
        self.assertEqual(report["observed_digest"], receipt["receipt_sha256"])
        self.assertEqual(report["observed_release_count"], 1)
        self.assertEqual(report["retained_count"], 1)
        self.assertTrue(report["evidence_retained"])
        self.assertFalse(report["product_qualified"])
        self.assertEqual(report["receipt"]["payload_sha256"], payload_digest(PAYLOAD))
        self.assertEqual(report["receipt"]["receipt_sha256"], receipt["receipt_sha256"])

    def test_positive_readback_from_store_instance(self):
        receipt = self.gate.emit_rollback(RELEASE, STAGE, STEP, PAYLOAD)
        report = readback_receipt(
            self.store, release_id=RELEASE, stage=STAGE, step=STEP,
            expected_digest=receipt["receipt_sha256"], expected_count=1)
        self.assertTrue(report["positive"])

    def test_positive_readback_after_restart(self):
        receipt = self.gate.emit_rollback(RELEASE, STAGE, STEP, PAYLOAD)
        self.restart()
        report = readback_receipt(
            self.ledger, release_id=RELEASE, stage=STAGE, step=STEP,
            expected_digest=receipt["receipt_sha256"], expected_count=1)
        self.assertTrue(report["positive"])
        self.assertEqual(report["receipt"]["step"], STEP)

    def test_positive_readback_with_multiple_retained_receipts(self):
        receipt = self.gate.emit_rollback(RELEASE, STAGE, STEP, PAYLOAD)
        self.gate.emit_rollback("rel-other", "M02", "undo", {"x": 1})
        report = readback_receipt(
            self.ledger, release_id=RELEASE, stage=STAGE, step=STEP,
            expected_digest=receipt["receipt_sha256"], expected_count=1)
        self.assertTrue(report["positive"])
        self.assertEqual(report["retained_count"], 2)
        self.assertEqual(report["observed_release_count"], 1)


class TestReadbackDigestBoundary(Base):
    def setUp(self):
        super().setUp()
        self.receipt = self.gate.emit_rollback(RELEASE, STAGE, STEP, PAYLOAD)
        self.good = self.receipt["receipt_sha256"]

    def readback(self, expected_digest, expected_count=1):
        return readback_receipt(
            self.ledger, release_id=RELEASE, stage=STAGE, step=STEP,
            expected_digest=expected_digest, expected_count=expected_count)

    def test_missing_digest_none_fails_schema_boundary(self):
        report = self.readback(None)
        self.assertFalse(report["positive"])
        self.assertEqual(report["reason"], "MISSING_DIGEST")
        self.assertIsNone(report["digest_match"])

    def test_missing_digest_empty_fails_schema_boundary(self):
        report = self.readback("")
        self.assertFalse(report["positive"])
        self.assertEqual(report["reason"], "MISSING_DIGEST")

    def test_truncated_digest_fails_schema_boundary(self):
        report = self.readback(self.good[:63])
        self.assertFalse(report["positive"])
        self.assertEqual(report["reason"], "TRUNCATED_DIGEST")

    def test_short_hex_fragment_is_truncated(self):
        report = self.readback("abcd")
        self.assertFalse(report["positive"])
        self.assertEqual(report["reason"], "TRUNCATED_DIGEST")

    def test_overlong_digest_is_malformed(self):
        report = self.readback(self.good + "aa")
        self.assertFalse(report["positive"])
        self.assertEqual(report["reason"], "MALFORMED_DIGEST")

    def test_non_hex_digest_is_malformed(self):
        report = self.readback("g" * 64)
        self.assertFalse(report["positive"])
        self.assertEqual(report["reason"], "MALFORMED_DIGEST")

    def test_uppercase_digest_is_malformed(self):
        report = self.readback(self.good.upper())
        self.assertFalse(report["positive"])
        self.assertEqual(report["reason"], "MALFORMED_DIGEST")

    def test_non_string_digest_is_malformed(self):
        report = self.readback(123)
        self.assertFalse(report["positive"])
        self.assertEqual(report["reason"], "MALFORMED_DIGEST")

    def test_different_valid_digest_fails_mismatch(self):
        report = self.readback("a" * 64)
        self.assertFalse(report["positive"])
        self.assertEqual(report["reason"], "DIGEST_MISMATCH")
        self.assertFalse(report["digest_match"])
        self.assertEqual(report["observed_digest"], self.good)

    def test_digest_boundary_checked_before_count(self):
        report = self.readback(None, expected_count=99)
        self.assertEqual(report["reason"], "MISSING_DIGEST")


class TestReadbackCountBoundary(Base):
    def setUp(self):
        super().setUp()
        self.receipt = self.gate.emit_rollback(RELEASE, STAGE, STEP, PAYLOAD)
        self.good = self.receipt["receipt_sha256"]

    def readback(self, expected_count, expected_digest=None):
        return readback_receipt(
            self.ledger, release_id=RELEASE, stage=STAGE, step=STEP,
            expected_digest=self.good if expected_digest is None else expected_digest,
            expected_count=expected_count)

    def test_missing_count_claim_fails(self):
        report = self.readback(None)
        self.assertFalse(report["positive"])
        self.assertEqual(report["reason"], "MISSING_COUNT")

    def test_boolean_count_is_malformed(self):
        report = self.readback(True)
        self.assertFalse(report["positive"])
        self.assertEqual(report["reason"], "MALFORMED_COUNT")

    def test_negative_count_is_malformed(self):
        report = self.readback(-1)
        self.assertFalse(report["positive"])
        self.assertEqual(report["reason"], "MALFORMED_COUNT")

    def test_string_count_is_malformed(self):
        report = self.readback("1")
        self.assertFalse(report["positive"])
        self.assertEqual(report["reason"], "MALFORMED_COUNT")

    def test_wrong_count_fails_mismatch(self):
        report = self.readback(2)
        self.assertFalse(report["positive"])
        self.assertEqual(report["reason"], "COUNT_MISMATCH")
        self.assertFalse(report["count_match"])
        self.assertTrue(report["digest_match"])

    def test_count_mismatch_does_not_hide_exact_digest(self):
        report = self.readback(7)
        self.assertEqual(report["observed_digest"], self.good)
        self.assertEqual(report["observed_release_count"], 1)


class TestReadbackNegative(Base):
    def test_missing_receipt_reported(self):
        self.gate.emit_rollback(RELEASE, STAGE, STEP, PAYLOAD)
        report = readback_receipt(
            self.ledger, release_id=RELEASE, stage=STAGE, step="no-such-step",
            expected_digest="a" * 64, expected_count=1)
        self.assertFalse(report["positive"])
        self.assertEqual(report["reason"], "MISSING_RECEIPT")
        self.assertIsNone(report["observed_digest"])
        self.assertFalse(report["evidence_retained"])

    def test_missing_release_reported(self):
        self.gate.emit_rollback(RELEASE, STAGE, STEP, PAYLOAD)
        report = readback_receipt(
            self.ledger, release_id="rel-absent", stage=STAGE, step=STEP,
            expected_digest="a" * 64, expected_count=1)
        self.assertFalse(report["positive"])
        self.assertEqual(report["reason"], "MISSING_RECEIPT")

    def test_corrupt_ledger_reported_not_raised(self):
        self.gate.emit_rollback(RELEASE, STAGE, STEP, PAYLOAD)
        self.write_ledger_text("{corrupt")
        report = readback_receipt(
            self.ledger, release_id=RELEASE, stage=STAGE, step=STEP,
            expected_digest="a" * 64, expected_count=1)
        self.assertFalse(report["positive"])
        self.assertEqual(report["reason"], "CORRUPT_LEDGER")
        self.assertIsNotNone(report["detail"])

    def test_invalid_source_raises_typed_error(self):
        with self.assertRaises(RollbackReceiptError) as ctx:
            readback_receipt(42, release_id=RELEASE, stage=STAGE, step=STEP,
                             expected_digest="a" * 64, expected_count=1)
        self.assertEqual(ctx.exception.reason, "INVALID_SOURCE")

    def test_invalid_slot_arguments_raise(self):
        for kwargs in (
            {"release_id": "", "stage": STAGE, "step": STEP},
            {"release_id": RELEASE, "stage": "M99", "step": STEP},
            {"release_id": RELEASE, "stage": STAGE, "step": ""},
        ):
            with self.assertRaises(RollbackReceiptError):
                readback_receipt(self.ledger, expected_digest="a" * 64, expected_count=1, **kwargs)


class TestReadbackNeverDeletesEvidence(Base):
    def test_failed_readbacks_leave_ledger_bytes_unchanged(self):
        receipt = self.gate.emit_rollback(RELEASE, STAGE, STEP, PAYLOAD)
        before = self.ledger_bytes()
        for claim in (None, "", receipt["receipt_sha256"][:63], "g" * 64, "b" * 64):
            report = readback_receipt(
                self.ledger, release_id=RELEASE, stage=STAGE, step=STEP,
                expected_digest=claim, expected_count=1)
            self.assertFalse(report["positive"])
        self.assertEqual(self.ledger_bytes(), before)
        self.assertEqual(self.store.count, 1)
        self.assertEqual(self.gate.get_receipt(RELEASE, STAGE, STEP)["receipt_sha256"],
                         receipt["receipt_sha256"])

    def test_failed_readback_via_store_instance_does_not_flush(self):
        receipt = self.gate.emit_rollback(RELEASE, STAGE, STEP, PAYLOAD)
        before = self.ledger_bytes()
        report = readback_receipt(
            self.store, release_id=RELEASE, stage=STAGE, step=STEP,
            expected_digest=None, expected_count=None)
        self.assertFalse(report["positive"])
        self.assertEqual(self.ledger_bytes(), before)
        self.assertEqual(self.store.count, 1)

    def test_evidence_retained_flag_true_on_all_negative_outcomes(self):
        self.gate.emit_rollback(RELEASE, STAGE, STEP, PAYLOAD)
        cases = (
            {"expected_digest": None, "expected_count": 1},
            {"expected_digest": "a" * 64, "expected_count": None},
            {"expected_digest": "a" * 64, "expected_count": 5},
        )
        for case in cases:
            report = readback_receipt(
                self.ledger, release_id=RELEASE, stage=STAGE, step=STEP, **case)
            self.assertFalse(report["positive"])
            self.assertTrue(report["evidence_retained"])
        self.assertEqual(self.store.count, 1)


class TestGateVerification(Base):
    def test_verify_digest_true_on_exact_match(self):
        receipt = self.gate.emit_rollback(RELEASE, STAGE, STEP, PAYLOAD)
        self.assertTrue(self.gate.verify_digest(RELEASE, STAGE, STEP, receipt["receipt_sha256"]))

    def test_verify_digest_false_on_different_valid_digest(self):
        self.gate.emit_rollback(RELEASE, STAGE, STEP, PAYLOAD)
        self.assertFalse(self.gate.verify_digest(RELEASE, STAGE, STEP, "a" * 64))

    def test_verify_digest_malformed_refused(self):
        self.gate.emit_rollback(RELEASE, STAGE, STEP, PAYLOAD)
        with self.assertRaises(RollbackReceiptError) as ctx:
            self.gate.verify_digest(RELEASE, STAGE, STEP, "zz")
        self.assertEqual(ctx.exception.reason, "INVALID_DIGEST")

    def test_verify_digest_missing_receipt_refused(self):
        with self.assertRaises(RollbackReceiptError) as ctx:
            self.gate.verify_digest(RELEASE, STAGE, STEP, "a" * 64)
        self.assertEqual(ctx.exception.reason, "NOT_FOUND")


class TestInputValidation(Base):
    def test_empty_release_id_refused(self):
        with self.assertRaises(RollbackReceiptError) as ctx:
            self.gate.emit_rollback("", STAGE, STEP, PAYLOAD)
        self.assertEqual(ctx.exception.reason, "INVALID_RELEASE_ID")

    def test_non_string_release_id_refused(self):
        with self.assertRaises(RollbackReceiptError) as ctx:
            self.gate.emit_rollback(7, STAGE, STEP, PAYLOAD)
        self.assertEqual(ctx.exception.reason, "INVALID_RELEASE_ID")

    def test_invalid_stage_refused(self):
        with self.assertRaises(RollbackReceiptError) as ctx:
            self.gate.emit_rollback(RELEASE, "M99", STEP, PAYLOAD)
        self.assertEqual(ctx.exception.reason, "INVALID_STAGE")

    def test_non_stage_stage_refused(self):
        with self.assertRaises(RollbackReceiptError) as ctx:
            self.gate.emit_rollback(RELEASE, None, STEP, PAYLOAD)
        self.assertEqual(ctx.exception.reason, "INVALID_STAGE")

    def test_empty_step_refused(self):
        with self.assertRaises(RollbackReceiptError) as ctx:
            self.gate.emit_rollback(RELEASE, STAGE, "", PAYLOAD)
        self.assertEqual(ctx.exception.reason, "INVALID_STEP")

    def test_non_dict_payload_refused(self):
        for bad in ("text", 42, None, ["list"]):
            with self.assertRaises(RollbackReceiptError) as ctx:
                self.gate.emit_rollback(RELEASE, STAGE, STEP, bad)
            self.assertEqual(ctx.exception.reason, "INVALID_PAYLOAD")
        self.assertEqual(self.store.count, 0)

    def test_nan_payload_refused(self):
        with self.assertRaises(RollbackReceiptError) as ctx:
            self.gate.emit_rollback(RELEASE, STAGE, STEP, {"value": float("nan")})
        self.assertEqual(ctx.exception.reason, "INVALID_PAYLOAD")

    def test_mixed_type_keys_payload_refused(self):
        with self.assertRaises(RollbackReceiptError) as ctx:
            self.gate.emit_rollback(RELEASE, STAGE, STEP, {1: "a", "b": "c"})
        self.assertEqual(ctx.exception.reason, "INVALID_PAYLOAD")

    def test_empty_payload_is_valid(self):
        receipt = self.gate.emit_rollback(RELEASE, STAGE, STEP, {})
        self.assertEqual(receipt["payload"], {})
        self.assertEqual(self.store.count, 1)

    def test_invalid_store_refused(self):
        with self.assertRaises(RollbackReceiptError) as ctx:
            RollbackReceiptGate(42)
        self.assertEqual(ctx.exception.reason, "INVALID_STORE")

    def test_gate_accepts_ledger_path(self):
        gate = RollbackReceiptGate(self.ledger)
        receipt = gate.emit_rollback(RELEASE, STAGE, STEP, PAYLOAD)
        self.assertEqual(gate.store.count, 1)
        self.assertEqual(RetainedReceiptStore(self.ledger).count, 1)
        self.assertEqual(receipt["receipt_sha256"], receipt_digest(RELEASE, STAGE, STEP, PAYLOAD))


class TestAtomicLedger(Base):
    def test_flush_leaves_no_temporary_files(self):
        self.gate.emit_rollback(RELEASE, STAGE, STEP, PAYLOAD)
        leftovers = [name for name in os.listdir(self.dir) if name.startswith(".rb_receipt_")]
        self.assertEqual(leftovers, [])

    def test_ledger_is_canonical_json(self):
        self.gate.emit_rollback(RELEASE, STAGE, STEP, PAYLOAD)
        with self.assertRaises(RollbackReceiptError):
            self.gate.emit_rollback(RELEASE, STAGE, STEP, {"conflict": 1})
        text = self.ledger_bytes().decode("utf-8")
        parsed = json.loads(text)
        self.assertEqual(_canonical(parsed), text)
        self.assertEqual(parsed["schema"], SCHEMA)
        self.assertIn("receipts", parsed)
        self.assertIn("negative", parsed)

    def test_unwritable_ledger_path_is_a_typed_refusal(self):
        blocked = os.path.join(self.dir, "missing-dir", "ledger.json")
        gate = RollbackReceiptGate(RetainedReceiptStore(blocked))
        with self.assertRaises(RollbackReceiptError) as ctx:
            gate.emit_rollback(RELEASE, STAGE, STEP, PAYLOAD)
        self.assertEqual(ctx.exception.reason, "IO_WRITE_FAILED")


class TestDigestHelpers(Base):
    def test_receipt_digest_is_deterministic_and_order_independent(self):
        left = receipt_digest(RELEASE, STAGE, STEP, {"a": 1, "b": 2})
        right = receipt_digest(RELEASE, STAGE, STEP, {"b": 2, "a": 1})
        self.assertEqual(left, right)
        self.assertRegex(left, r"^[0-9a-f]{64}$")

    def test_receipt_digest_changes_with_payload(self):
        left = receipt_digest(RELEASE, STAGE, STEP, {"a": 1})
        right = receipt_digest(RELEASE, STAGE, STEP, {"a": 2})
        self.assertNotEqual(left, right)

    def test_receipt_digest_binds_release_stage_and_step(self):
        base = receipt_digest(RELEASE, STAGE, STEP, PAYLOAD)
        self.assertNotEqual(base, receipt_digest("rel-2", STAGE, STEP, PAYLOAD))
        self.assertNotEqual(base, receipt_digest(RELEASE, "M04", STEP, PAYLOAD))
        self.assertNotEqual(base, receipt_digest(RELEASE, STAGE, "other", PAYLOAD))

    def test_payload_digest_is_independent_of_slot(self):
        self.assertEqual(payload_digest(PAYLOAD), payload_digest(dict(PAYLOAD)))
        self.assertNotEqual(payload_digest(PAYLOAD), receipt_digest(RELEASE, STAGE, STEP, PAYLOAD))


if __name__ == "__main__":
    unittest.main()
