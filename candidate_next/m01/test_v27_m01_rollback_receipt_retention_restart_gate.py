"""Tests for the M01 rollback receipt retention across restart gate
(candidate_next/m01/v27_m01_rollback_receipt_retention_restart_gate.py).

Covers the V27-AI-M01-M01-ROLLBACK-RECEIPT-RETEN acceptance, DEV candidate
only (no product/native qualification claim):

* nominal -- a rollback initiated through ``consumer_8f73b84c99a6.py``
  survives a process restart as exactly one receipt with unchanged digest
  and sequence count; readback returns the same rollback id and evidence
  count and appends no duplicate receipt;
* negative -- a missing or truncated retained receipt after restart fails
  closed with an explicit ``missing_receipt`` refusal and is never
  synthesized or repaired; a duplicate restart replay of the same rollback
  id is rejected without increasing the retained receipt count.
"""
from __future__ import annotations

import ast
import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import consumer_8f73b84c99a6 as consumer  # noqa: E402
from consumer_8f73b84c99a6 import Refusal  # noqa: E402
from v27_m01_rollback_receipt_retention_restart_gate import (  # noqa: E402
    CONSUMER_ADAPTER,
    RECEIPT_SCHEMA,
    REASON_DUPLICATE_ROLLBACK,
    REASON_INVALID_VIEW,
    REASON_MISSING_RECEIPT,
    SCHEMA,
    SOURCE_REFS,
    STATUS_RETAINED,
    ReceiptRetentionLedger,
    canonical,
    initiate_rollback,
    readback_after_restart,
    receipt_digest,
    replay_after_restart,
)

GATE_PATH = "candidate_next/m01/v27_m01_rollback_receipt_retention_restart_gate.py"


class LedgerCase(unittest.TestCase):
    """One caller-designated ledger per test inside a private temp dir."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = pathlib.Path(tmp.name)
        self.path = self.dir / "rollback_receipts.json"

    # -- helpers ------------------------------------------------------------
    def make_view(self, source=None):
        return consumer.consume(consumer.ReceiptSource.canonical() if source is None else source)

    def initiate(self, view=None):
        """Record a receipt directly (``view=None`` consumes the canonical one)."""
        return ReceiptRetentionLedger(self.path).record(
            self.make_view() if view is None else view
        )

    def readback(self):
        return readback_after_restart(self.path)

    def ledger_bytes(self):
        return self.path.read_bytes()

    def assert_refused(self, reason, func, *args, **kwargs):
        with self.assertRaises(Refusal) as ctx:
            func(*args, **kwargs)
        self.assertEqual(ctx.exception.reason, reason, str(ctx.exception))
        return ctx.exception


# ------------------------------------------------------------- nominal flow --

class TestNominalRetention(LedgerCase):
    def test_initiate_rollback_retains_exactly_one_receipt(self):
        receipt = initiate_rollback(self.path)
        view = self.make_view()
        self.assertTrue(self.path.is_file())
        ledger = ReceiptRetentionLedger(self.path)
        self.assertEqual(ledger.receipt_count, 1)
        self.assertEqual(ledger.sequence_count, 1)
        self.assertEqual(receipt["schema"], RECEIPT_SCHEMA)
        self.assertEqual(receipt["sequence"], 1)
        self.assertEqual(receipt["rollback_id"], consumer.CANONICAL_TASK_ID)
        self.assertEqual(receipt["evidence"], view["evidence"])
        self.assertEqual(receipt["evidence_count"], len(view["evidence"]))
        self.assertEqual(receipt["digest"], receipt_digest(receipt))

    def test_receipt_binds_to_consumer_adapter_and_source_refs(self):
        view = self.make_view()
        receipt = initiate_rollback(self.path)
        self.assertEqual(receipt["consumer_adapter"], view["adapter"])
        self.assertEqual(receipt["consumer_adapter"], CONSUMER_ADAPTER)
        self.assertEqual(receipt["rollback_id"], view["task_id"])
        self.assertEqual(receipt["source_refs"], list(SOURCE_REFS))
        self.assertEqual(receipt["evidence_count"], 8)

    def test_restart_preserves_digest_and_sequence_count(self):
        # acceptance 1: after a restart exactly one receipt survives with an
        # unchanged digest and sequence count.
        initiate_rollback(self.path)
        before = self.readback()
        restarted = ReceiptRetentionLedger(self.path)
        after = restarted.readback()
        old, new = before["receipts"][0], after["receipts"][0]
        self.assertEqual(before["receipt_count"], 1)
        self.assertEqual(after["receipt_count"], 1)
        self.assertEqual(new["digest"], old["digest"])
        self.assertEqual(new["sequence"], old["sequence"])
        self.assertEqual(before["sequence_count"], 1)
        self.assertEqual(after["sequence_count"], before["sequence_count"])

    def test_readback_same_rollback_id_and_evidence_count_no_duplicate(self):
        # acceptance 2: readback after restart returns the same rollback id
        # and evidence count, and appends no duplicate receipt.
        initiate_rollback(self.path)
        before = self.readback()
        raw_before = self.ledger_bytes()
        after = self.readback()
        raw_after = self.ledger_bytes()
        old, new = before["receipts"][0], after["receipts"][0]
        self.assertEqual(after["receipt_count"], 1)
        self.assertEqual(len(after["receipts"]), 1)
        self.assertEqual(after["rollback_ids"], before["rollback_ids"])
        self.assertEqual(new["rollback_id"], old["rollback_id"])
        self.assertEqual(new["rollback_id"], consumer.CANONICAL_TASK_ID)
        self.assertEqual(new["evidence_count"], old["evidence_count"])
        self.assertEqual(raw_after, raw_before)

    def test_readback_never_appends_a_duplicate_receipt(self):
        initiate_rollback(self.path)
        raw_before = self.ledger_bytes()
        for _ in range(3):
            readback_after_restart(self.path)
        self.assertEqual(self.ledger_bytes(), raw_before)
        self.assertEqual(ReceiptRetentionLedger(self.path).receipt_count, 1)
        self.assertEqual(ReceiptRetentionLedger(self.path).sequence_count, 1)

    def test_readback_is_idempotent_and_canonical(self):
        initiate_rollback(self.path)
        first = self.readback()
        second = self.readback()
        self.assertEqual(first, second)
        self.assertEqual(json.dumps(first, sort_keys=True), json.dumps(second, sort_keys=True))
        self.assertEqual(first, json.loads(json.dumps(first, sort_keys=True)))
        self.assertEqual(first["schema"], SCHEMA)
        self.assertEqual(first["status"], STATUS_RETAINED)
        self.assertEqual(first["rollback_ids"], [consumer.CANONICAL_TASK_ID])

    def test_evidence_preserved_verbatim_across_restart(self):
        initiate_rollback(self.path)
        view = self.make_view()
        retained = self.readback()["receipts"][0]
        self.assertEqual(retained["evidence"], view["evidence"])
        self.assertEqual(retained["evidence_count"], len(view["evidence"]))
        self.assertEqual(retained["evidence"]["fixture_sha256"],
                         consumer.CANONICAL_RECEIPT_FIXTURE_SHA256)

    def test_repeated_restarts_keep_single_receipt(self):
        initiate_rollback(self.path)
        digests, counts, sequences = [], [], []
        for _ in range(3):
            ledger = ReceiptRetentionLedger(self.path)
            readback = ledger.readback()
            digests.append(readback["receipts"][0]["digest"])
            counts.append(readback["receipt_count"])
            sequences.append(readback["sequence_count"])
        self.assertEqual(len(set(digests)), 1)
        self.assertEqual(set(counts), {1})
        self.assertEqual(set(sequences), {1})

    def test_initiate_does_not_mutate_consumer_source(self):
        source = consumer.ReceiptSource.canonical()
        snapshot = source.snapshot()
        view = consumer.consume(source)
        initiate_rollback(self.path)
        self.assertEqual(source.snapshot(), snapshot)
        self.assertEqual(len(source.payloads(consumer.CANONICAL_TASK_ID)), 1)
        self.assertEqual(consumer.readback(consumer.consume(source)), consumer.readback(view))

    def test_recorded_receipt_return_is_an_isolated_copy(self):
        receipt = initiate_rollback(self.path)
        original_digest = receipt["digest"]
        original_archive = receipt["evidence"]["archive_sha256"]
        receipt["digest"] = "0" * 64
        receipt["evidence"]["archive_sha256"] = "f" * 64
        retained = self.readback()["receipts"][0]
        self.assertEqual(retained["digest"], original_digest)
        self.assertEqual(retained["evidence"]["archive_sha256"], original_archive)

    def test_consumer_source_failure_propagates_and_creates_nothing(self):
        err = self.assert_refused(
            consumer.REASON_MISSING_SOURCE,
            initiate_rollback,
            self.path,
            source=consumer.ReceiptSource.empty(),
        )
        self.assertIn(consumer.CANONICAL_TASK_ID, str(err))
        self.assertFalse(self.path.exists())


# ------------------------------------------------- duplicate restart replay --

class TestDuplicateRestartReplay(LedgerCase):
    def test_duplicate_restart_replay_rejected_without_increasing_count(self):
        # acceptance 4: replaying the retained rollback id after a restart is
        # rejected and the retained receipt count stays unchanged.
        initiate_rollback(self.path)
        before = self.readback()
        raw_before = self.ledger_bytes()
        err = self.assert_refused(REASON_DUPLICATE_ROLLBACK, replay_after_restart, self.path)
        self.assertIn(consumer.CANONICAL_TASK_ID, str(err))
        after = self.readback()
        self.assertEqual(after["receipt_count"], 1)
        self.assertEqual(after["sequence_count"], before["sequence_count"])
        self.assertEqual(after["receipts"][0]["digest"], before["receipts"][0]["digest"])
        self.assertEqual(ReceiptRetentionLedger(self.path).receipt_count, 1)
        self.assertEqual(self.ledger_bytes(), raw_before)

    def test_duplicate_restart_replay_via_initiate_rejected(self):
        initiate_rollback(self.path)
        raw_before = self.ledger_bytes()
        self.assert_refused(REASON_DUPLICATE_ROLLBACK, initiate_rollback, self.path)
        self.assertEqual(ReceiptRetentionLedger(self.path).receipt_count, 1)
        self.assertEqual(self.ledger_bytes(), raw_before)

    def test_duplicate_replay_of_freshly_consumed_view_rejected(self):
        initiate_rollback(self.path)
        ledger = ReceiptRetentionLedger(self.path)
        err = self.assert_refused(REASON_DUPLICATE_ROLLBACK, ledger.record, self.make_view())
        self.assertIn("restart replay", str(err))
        self.assertEqual(ledger.receipt_count, 1)
        self.assertEqual(ledger.sequence_count, 1)

    def test_duplicate_replay_rejected_on_same_instance_without_write(self):
        ledger = ReceiptRetentionLedger(self.path)
        ledger.record(self.make_view())
        raw_before = self.ledger_bytes()
        self.assert_refused(REASON_DUPLICATE_ROLLBACK, ledger.record, self.make_view())
        self.assertEqual(ledger.receipt_count, 1)
        self.assertEqual(self.ledger_bytes(), raw_before)


# ------------------------------------- missing / truncated receipt fail close --

class TestMissingReceiptFailsClosed(LedgerCase):
    def test_missing_ledger_readback_fails_closed_without_synthesis(self):
        initiate_rollback(self.path)
        self.path.unlink()
        err = self.assert_refused(REASON_MISSING_RECEIPT, readback_after_restart, self.path)
        self.assertIn("absent", str(err))
        self.assertFalse(self.path.exists())
        # a second attempt still fails closed and still creates nothing
        self.assert_refused(REASON_MISSING_RECEIPT, readback_after_restart, self.path)
        self.assertFalse(self.path.exists())

    def test_missing_ledger_replay_fails_closed_without_synthesis(self):
        initiate_rollback(self.path)
        self.path.unlink()
        self.assert_refused(REASON_MISSING_RECEIPT, replay_after_restart, self.path)
        self.assertFalse(self.path.exists())

    def test_truncated_ledger_readback_fails_closed_without_repair(self):
        initiate_rollback(self.path)
        truncated = self.ledger_bytes()[: self.path.stat().st_size // 2]
        self.path.write_bytes(truncated)
        err = self.assert_refused(REASON_MISSING_RECEIPT, readback_after_restart, self.path)
        self.assertIn("truncated", str(err))
        self.assertEqual(self.ledger_bytes(), truncated)

    def test_truncated_ledger_replay_fails_closed_without_repair(self):
        initiate_rollback(self.path)
        truncated = self.ledger_bytes()[:-10]
        self.path.write_bytes(truncated)
        self.assert_refused(REASON_MISSING_RECEIPT, replay_after_restart, self.path)
        self.assertEqual(self.ledger_bytes(), truncated)

    def test_truncated_ledger_record_refused_without_repair(self):
        initiate_rollback(self.path)
        truncated = self.ledger_bytes()[:40]
        self.path.write_bytes(truncated)
        ledger = ReceiptRetentionLedger(self.path)
        self.assertIsNotNone(ledger.failure)
        self.assert_refused(REASON_MISSING_RECEIPT, ledger.record, self.make_view())
        self.assertEqual(ledger.receipt_count, 0)
        self.assertEqual(self.ledger_bytes(), truncated)

    def test_invalid_bytes_ledger_fails_closed(self):
        self.path.write_bytes(b"\xff\xfe not utf-8 {{{")
        self.assert_refused(REASON_MISSING_RECEIPT, readback_after_restart, self.path)
        self.assertEqual(self.path.read_bytes(), b"\xff\xfe not utf-8 {{{")

    def test_empty_receipts_ledger_fails_closed(self):
        payload = {"schema": SCHEMA, "sequence_count": 0, "receipts": []}
        self.path.write_text(canonical(payload), encoding="utf-8")
        err = self.assert_refused(REASON_MISSING_RECEIPT, readback_after_restart, self.path)
        self.assertIn("empty", str(err))
        self.assert_refused(REASON_MISSING_RECEIPT, replay_after_restart, self.path)
        self.assertEqual(self.path.read_text(encoding="utf-8"), canonical(payload))

    def test_ledger_root_not_object_fails_closed(self):
        self.path.write_text("[1, 2, 3]", encoding="utf-8")
        self.assert_refused(REASON_MISSING_RECEIPT, readback_after_restart, self.path)
        self.assertEqual(self.path.read_text(encoding="utf-8"), "[1, 2, 3]")

    def test_ledger_schema_mismatch_fails_closed(self):
        initiate_rollback(self.path)
        data = json.loads(self.ledger_bytes())
        data["schema"] = "v27.someone.else/1"
        tampered = canonical(data).encode("utf-8")
        self.path.write_bytes(tampered)
        self.assert_refused(REASON_MISSING_RECEIPT, readback_after_restart, self.path)
        self.assertEqual(self.ledger_bytes(), tampered)

    def test_sequence_count_tamper_detected_and_not_repaired(self):
        initiate_rollback(self.path)
        data = json.loads(self.ledger_bytes())
        data["sequence_count"] = 2
        tampered = canonical(data).encode("utf-8")
        self.path.write_bytes(tampered)
        err = self.assert_refused(REASON_MISSING_RECEIPT, readback_after_restart, self.path)
        self.assertIn("sequence_count", str(err))
        self.assertEqual(self.ledger_bytes(), tampered)

    def test_receipt_digest_tamper_detected_and_not_repaired(self):
        initiate_rollback(self.path)
        data = json.loads(self.ledger_bytes())
        data["receipts"][0]["evidence"]["archive_sha256"] = "f" * 64  # valid hex, wrong content
        tampered = canonical(data).encode("utf-8")
        self.path.write_bytes(tampered)
        err = self.assert_refused(REASON_MISSING_RECEIPT, readback_after_restart, self.path)
        self.assertIn("digest", str(err))
        self.assertEqual(self.ledger_bytes(), tampered)

    def test_foreign_rollback_id_ledger_fails_closed(self):
        receipt = {
            "schema": RECEIPT_SCHEMA,
            "rollback_id": "SOME-OTHER-ROLLBACK",
            "consumer_adapter": CONSUMER_ADAPTER,
            "source_refs": list(SOURCE_REFS),
            "evidence": {"fixture_sha256": "a" * 64},
            "evidence_count": 1,
            "sequence": 1,
        }
        receipt["digest"] = receipt_digest(receipt)
        payload = {"schema": SCHEMA, "sequence_count": 1, "receipts": [receipt]}
        self.path.write_text(canonical(payload), encoding="utf-8")
        err = self.assert_refused(REASON_MISSING_RECEIPT, readback_after_restart, self.path)
        self.assertIn("out of scope", str(err))
        self.assert_refused(REASON_MISSING_RECEIPT, replay_after_restart, self.path)
        self.assertEqual(self.path.read_text(encoding="utf-8"), canonical(payload))

    def test_construction_never_creates_nor_repairs(self):
        ledger = ReceiptRetentionLedger(self.path)
        self.assertIsNone(ledger.failure)
        self.assertEqual(ledger.receipt_count, 0)
        self.assertEqual(ledger.sequence_count, 0)
        self.assertFalse(self.path.exists())
        self.path.write_bytes(b"{oops")
        corrupt = ReceiptRetentionLedger(self.path)
        self.assertIsNotNone(corrupt.failure)
        self.assertEqual(corrupt.receipt_count, 0)
        self.assertEqual(self.path.read_bytes(), b"{oops")


# ---------------------------------------------------------- adversarial views --

class TestInvalidViewRefused(LedgerCase):
    def record(self, view):
        return ReceiptRetentionLedger(self.path).record(view)

    def test_non_dict_view_refused(self):
        self.assert_refused(REASON_INVALID_VIEW, self.record, "not a view")
        self.assertFalse(self.path.exists())

    def test_foreign_task_id_refused(self):
        view = self.make_view()
        view["task_id"] = "B30-FOREIGN-TASK"
        err = self.assert_refused(REASON_INVALID_VIEW, self.record, view)
        self.assertIn("out of scope", str(err))
        self.assertFalse(self.path.exists())

    def test_mutated_status_refused(self):
        view = self.make_view()
        view["status"] = "CONSUMED_LIVE"
        err = self.assert_refused(REASON_INVALID_VIEW, self.record, view)
        self.assertIn("CONSUMED_LIVE", str(err))
        self.assertFalse(self.path.exists())

    def test_qualification_claim_refused(self):
        view = self.make_view()
        view["guards"]["native_or_product_qualification_claim"] = "CLAIMED"
        err = self.assert_refused(REASON_INVALID_VIEW, self.record, view)
        self.assertIn("qualification", str(err))
        self.assertFalse(self.path.exists())

    def test_stripped_guard_refused(self):
        view = self.make_view()
        del view["guards"]["shared_runtime_changes"]
        err = self.assert_refused(REASON_INVALID_VIEW, self.record, view)
        self.assertIn("guards", str(err))
        self.assertFalse(self.path.exists())

    def test_forged_adapter_refused(self):
        view = self.make_view()
        view["adapter"] = "candidate_next/m01/consumer_forged.py"
        err = self.assert_refused(REASON_INVALID_VIEW, self.record, view)
        self.assertIn("consumer_8f73b84c99a6", str(err))
        self.assertFalse(self.path.exists())

    def test_missing_evidence_key_refused(self):
        view = self.make_view()
        del view["evidence"]["receipt_sha256"]
        err = self.assert_refused(REASON_INVALID_VIEW, self.record, view)
        self.assertIn("receipt_sha256", str(err))
        self.assertFalse(self.path.exists())

    def test_mutated_evidence_digest_refused(self):
        view = self.make_view()
        view["evidence"]["archive_sha256"] = "f" * 64
        err = self.assert_refused(REASON_INVALID_VIEW, self.record, view)
        self.assertIn("archive_sha256", str(err))
        self.assertFalse(self.path.exists())

    def test_empty_evidence_refused(self):
        view = self.make_view()
        view["evidence"] = {}
        self.assert_refused(REASON_INVALID_VIEW, self.record, view)
        self.assertFalse(self.path.exists())

    def test_non_dict_evidence_refused(self):
        view = self.make_view()
        view["evidence"] = ["fixture_sha256"]
        self.assert_refused(REASON_INVALID_VIEW, self.record, view)
        self.assertFalse(self.path.exists())

    def test_invalid_view_creates_no_ledger(self):
        forged = [
            None,
            [],
            {},
            {**self.make_view(), "task_id": "X"},
        ]
        for view in forged:
            self.assert_refused(REASON_INVALID_VIEW, self.record, view)
        self.assertFalse(self.path.exists())

    def test_invalid_view_does_not_modify_retained_ledger(self):
        initiate_rollback(self.path)
        raw_before = self.ledger_bytes()
        ledger = ReceiptRetentionLedger(self.path)
        view = self.make_view()
        view["evidence"]["log_sha256"] = "0" * 64
        self.assert_refused(REASON_INVALID_VIEW, ledger.record, view)
        self.assertEqual(ledger.receipt_count, 1)
        self.assertEqual(self.ledger_bytes(), raw_before)


# -------------------------------------------- boundaries and structural facts --

class TestBoundaryAndStructural(LedgerCase):
    def test_ledger_path_is_purely_caller_designated(self):
        ledger = ReceiptRetentionLedger(self.path)
        self.assertEqual(ledger.path, self.path)
        self.assertIsNone(ledger.failure)

    def test_atomic_persist_leaves_no_stray_file(self):
        initiate_rollback(self.path)
        entries = sorted(p.name for p in self.dir.iterdir())
        self.assertEqual(entries, [self.path.name])

    def test_persisted_ledger_is_canonical_json(self):
        initiate_rollback(self.path)
        raw = self.ledger_bytes().decode("utf-8")
        self.assertEqual(raw, canonical(json.loads(raw)))

    def test_receipt_sequence_boundary_is_one(self):
        receipt = initiate_rollback(self.path)
        self.assertEqual(receipt["sequence"], 1)
        self.assertEqual(self.readback()["receipts"][0]["sequence"], 1)
        self.assertEqual(ReceiptRetentionLedger(self.path).sequence_count, 1)

    def test_receipt_digest_is_sha256_of_content_without_digest(self):
        receipt = initiate_rollback(self.path)
        expected = consumer.sha256_text(
            canonical({k: v for k, v in receipt.items() if k != "digest"})
        )
        self.assertEqual(receipt["digest"], expected)
        self.assertEqual(receipt_digest({**receipt, "digest": "0" * 64}), expected)

    def test_gate_is_stdlib_only_with_no_network_or_process_surface(self):
        tree = ast.parse(pathlib.Path(GATE_PATH).read_text(encoding="utf-8"))
        allowed = {"__future__", "json", "os", "re", "sys", "tempfile", "pathlib",
                   "copy", "consumer_8f73b84c99a6"}
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                imported.add((node.module or "").split(".")[0])
        self.assertLessEqual(imported, allowed, f"unexpected imports: {imported - allowed}")
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name):
                    self.assertNotIn(
                        node.func.id,
                        {"open", "exec", "eval", "compile", "__import__", "input", "print"},
                        node.func.id,
                    )
                if isinstance(node.func, ast.Attribute):
                    self.assertNotIn(
                        node.func.attr,
                        {"system", "popen", "check_output", "Popen", "run", "call",
                         "spawn", "urlopen", "connect"},
                        node.func.attr,
                    )

    def test_gate_module_carries_no_receipt_or_log_artifact_path(self):
        source = pathlib.Path(GATE_PATH).read_text(encoding="utf-8")
        for forbidden in ("controller/receipts", "receipts/", "/var/log", "secrets"):
            self.assertNotIn(forbidden, source)


if __name__ == "__main__":
    unittest.main()
