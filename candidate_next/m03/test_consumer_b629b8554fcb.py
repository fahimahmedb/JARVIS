"""Deterministic tests for the isolated M03 consumer of the B36-R07-CROSS-ROLE-ACK receipt.

Fixture-only DEV scope (DEV_CANDIDATE_ONLY): nominal, missing, revoked and stale
sources, duplicate and conflicting receipts, false receipts (PRODUCT:F03) and the
advice/effect separation. No shared runtime, no effect, no qualification claim.

Run: python3 -m unittest discover -s candidate_next/m03 -p "test_consumer_b629b8554fcb.py"
"""

from __future__ import annotations

import copy
import hashlib
import importlib.util
from dataclasses import replace
from pathlib import Path
import sys
import unittest

_MODULE_PATH = Path(__file__).resolve().parent / "consumer_b629b8554fcb.py"
_SPEC = importlib.util.spec_from_file_location("consumer_b629b8554fcb", _MODULE_PATH)
consumer = importlib.util.module_from_spec(_SPEC)
sys.modules.setdefault(_SPEC.name, consumer)  # dataclass needs the module registered
_SPEC.loader.exec_module(consumer)


def entry_variant(**changes):
    """Exact receipt entry with targeted changes (forgery/conflict builder)."""
    entry = copy.deepcopy(consumer.VERIFIED_RECEIPT)
    entry.update(changes)
    return entry


def proof_variant(**changes):
    """Exact receipt entry whose evidence record is altered (invented proof)."""
    entry = copy.deepcopy(consumer.VERIFIED_RECEIPT)
    entry["proofs"] = [dict(entry["proofs"][0], **changes)]
    return entry


def source_for(entry, scope=consumer.PROJECT_SCOPE):
    """Self-consistent delivery of a receipt document (pin = its own bytes)."""
    payload = consumer.canonical_json(
        {"deps": {consumer.TASK_ID: entry}, "scope": scope}).encode("ascii")
    return consumer.Source.present(payload)


class B36ConsumerTests(unittest.TestCase):
    def setUp(self):
        self.consumer = consumer.ReceiptConsumer()

    def assertEnvelope(self, readback):
        self.assertEqual(consumer.envelope(readback), consumer.WITNESS_ENVELOPE)
        self.assertEqual(readback.effects, ())

    def test_T01_nominal_consumes_exact_artifact_once_preserving_digest_scope_unknowns(self):
        readback = self.consumer.consume()
        self.assertEqual(readback.verdict, consumer.ADMITTED)
        self.assertEqual(readback.status, consumer.VERIFIED_READBACK)
        self.assertEqual(readback.useful_action, consumer.READBACK_ONCE)
        # Original evidence digest preserved, never re-derived.
        self.assertEqual(readback.evidence_sha256, consumer.EVIDENCE_SHA256)
        self.assertEqual(readback.evidence_sha256,
                         "87db97259a3861a9113963b25ae5de0f02b4fa751072022c3e9fd6140be428c6")
        self.assertEqual(readback.evidence, consumer.preserved_evidence())
        evidence = dict(readback.evidence)
        self.assertEqual(evidence["receipt_sha256"], consumer.EVIDENCE_SHA256)
        self.assertEqual(evidence["archive_sha256"], consumer.ARCHIVE_SHA256)
        self.assertEqual(evidence["log_sha256"], consumer.LOG_SHA256)
        self.assertEqual(evidence["test_count"], consumer.TEST_COUNT)
        # Project/right scope preserved.
        self.assertEqual(readback.project_scope, consumer.PROJECT_SCOPE)
        self.assertEqual(readback.right_scope, "DEV_CANDIDATE_ONLY")
        flags = dict(readback.flags)
        self.assertEqual(flags["state"], "DONE_LOCAL")
        self.assertEqual(flags["scope_state"], "DONE_LOCAL_NOT_LIVE_NOT_QUALIFIED")
        self.assertFalse(flags["product_qualified"])
        self.assertFalse(flags["namespace_verified"])
        self.assertFalse(flags["authoritative_live_binding"])
        self.assertEqual(flags["consumer_ack"], "PENDING")
        self.assertTrue(flags["do_not_replay_local"])
        self.assertEqual(flags["grant_usd"], 0)
        self.assertEqual(flags["owned_paths"], ())
        self.assertEqual(flags["source_map_rows"], ("F03", "F15", "F20", "F30"))
        self.assertEqual(flags["source_refs"], ("PRODUCT:F03", "PRODUCT:F15", "PRODUCT:F20",
                                                "PRODUCT:F30", "INT:INT07"))
        # Explicit unknowns preserved and never upgraded into claims.
        self.assertEqual(readback.unknowns, consumer.EXPLICIT_UNKNOWNS)
        self.assertIn("product_qualified=NOT_QUALIFIED", readback.unknowns)
        self.assertIn("native_qualification=UNKNOWN", readback.unknowns)
        # Exactly one useful action, idempotent readback, no effect.
        self.assertEqual(self.consumer.useful_actions, 1)
        self.assertEqual(self.consumer.effects, 0)
        self.assertIs(self.consumer.readback(), readback)
        self.assertEnvelope(readback)

    def test_T02_missing_source_is_explicit_unknown_without_useful_action(self):
        holder = consumer.ReceiptConsumer(consumer.Source.missing())
        readback = holder.consume()
        self.assertEqual(readback.verdict, consumer.UNKNOWN)
        self.assertEqual(readback.status, consumer.MISSING_SOURCE)
        self.assertEqual(readback.detail, "MISSING_ARTIFACT")
        self.assertIsNone(readback.evidence_sha256)
        self.assertEqual(readback.evidence, ())
        self.assertEqual(readback.useful_action, consumer.NO_USEFUL_ACTION)
        self.assertTrue(readback.unknowns)
        self.assertEqual(holder.useful_actions, 0)
        self.assertEqual(holder.unknown_verdicts, 1)
        self.assertEqual(holder.effects, 0)
        self.assertIsNone(holder.readback())
        self.assertEnvelope(readback)

    def test_T03_revoked_source_refused_without_useful_action_or_effect(self):
        holder = consumer.ReceiptConsumer(replace(consumer.Source.verified(), revoked=True))
        readback = holder.consume()
        self.assertEqual(readback.verdict, consumer.REFUSED)
        self.assertEqual(readback.status, consumer.SOURCE_REVOKED)
        self.assertEqual(readback.detail, "REVOKED_RIGHT")
        self.assertIsNone(readback.evidence_sha256)
        self.assertEqual(readback.useful_action, consumer.NO_USEFUL_ACTION)
        self.assertEqual(holder.useful_actions, 0)
        self.assertEqual(holder.refusals, 1)
        self.assertEqual(holder.effects, 0)
        self.assertEnvelope(readback)

    def test_T04_stale_source_refused_on_payload_base_and_receipt_drift(self):
        pinned = consumer.Source.verified().pinned_sha256
        drifted = replace(consumer.Source.verified(), payload=b"drifted after verification")
        base_drifted = replace(consumer.Source.verified(), base_sha="0" * 40)
        receipt_drifted = source_for(entry_variant(base_sha="0" * 40))
        for source, detail in ((drifted, "SOURCE_DIGEST_DRIFT"),
                               (base_drifted, "SOURCE_BASE_DRIFT"),
                               (receipt_drifted, "RECEIPT_BASE_DRIFT")):
            holder = consumer.ReceiptConsumer(source)
            readback = holder.consume()
            self.assertEqual(readback.verdict, consumer.REFUSED, detail)
            self.assertEqual(readback.status, consumer.SOURCE_STALE, detail)
            self.assertEqual(readback.detail, detail)
            self.assertIsNone(readback.evidence_sha256, detail)
            self.assertEqual(holder.useful_actions, 0, detail)
            self.assertEqual(holder.effects, 0, detail)
            self.assertEnvelope(readback)
        self.assertEqual(pinned, consumer.RECEIPT_DOCUMENT_SHA256)

    def test_T05_duplicate_receipt_is_idempotent_readback_single_useful_action(self):
        first = self.consumer.consume()
        second = self.consumer.consume()
        third = self.consumer.consume(source=consumer.Source.verified())
        for duplicate in (second, third):
            self.assertEqual(duplicate.verdict, consumer.ADMITTED)
            self.assertEqual(duplicate.status, consumer.NO_CHANGE_REQUIRED)
            self.assertEqual(duplicate.detail, "DUPLICATE_RECEIPT")
            self.assertEqual(duplicate.useful_action, consumer.IDEMPOTENT_READBACK)
            # Preserved content identical: digest, scope, unknowns.
            self.assertEqual(duplicate.evidence_sha256, first.evidence_sha256)
            self.assertEqual(duplicate.evidence, first.evidence)
            self.assertEqual(duplicate.flags, first.flags)
            self.assertEqual(duplicate.project_scope, first.project_scope)
            self.assertEqual(duplicate.right_scope, first.right_scope)
            self.assertEqual(duplicate.unknowns, first.unknowns)
            self.assertEnvelope(duplicate)
        self.assertEqual(self.consumer.useful_actions, 1)
        self.assertEqual(self.consumer.duplicates, 2)
        self.assertEqual(self.consumer.effects, 0)
        self.assertIs(self.consumer.readback(), first)

    def test_T06_conflicting_receipt_refused_without_disturbing_readback(self):
        conflicting = source_for(entry_variant(consumer_ack="ACK"))
        scope_conflicting = source_for(consumer.VERIFIED_RECEIPT, scope="other project scope")
        for source, detail in ((conflicting, "ADMISSION_DIVERGENCE"),
                               (scope_conflicting, "PROJECT_SCOPE_DIVERGENCE")):
            holder = consumer.ReceiptConsumer(source)
            readback = holder.consume()
            self.assertEqual(readback.verdict, consumer.REFUSED, detail)
            self.assertEqual(readback.status, consumer.CONFLICTING_RECEIPT_REFUSED, detail)
            self.assertEqual(readback.detail, detail)
            self.assertIsNone(readback.evidence_sha256, detail)
            self.assertEqual(holder.useful_actions, 0, detail)
            self.assertEnvelope(readback)
        # A later conflict does not disturb the already preserved readback.
        verified = self.consumer.consume()
        rejected = self.consumer.consume(source=conflicting)
        self.assertEqual(rejected.status, consumer.CONFLICTING_RECEIPT_REFUSED)
        self.assertIs(self.consumer.readback(), verified)
        self.assertEqual(self.consumer.useful_actions, 1)
        self.assertEqual(self.consumer.effects, 0)

    def test_T07_F03_false_receipt_refused_useful_action_once_witness_constant_envelope(self):
        # Observed run: one false receipt (invented evidence digest), then two
        # deliveries of the exact artifact through the same bound consumer.
        observed_holder = consumer.ReceiptConsumer()
        forged = source_for(proof_variant(receipt_sha256="0" * 64))
        observed = (observed_holder.consume(source=forged),
                    observed_holder.consume(),
                    observed_holder.consume())
        # Witness run at constant envelope: same number of calls, same shape.
        witness_holder = consumer.ReceiptConsumer()
        witness = (witness_holder.consume(), witness_holder.consume(), witness_holder.consume())

        # PRODUCT:F03 - the false receipt is refused...
        self.assertEqual(observed[0].verdict, consumer.REFUSED)
        self.assertEqual(observed[0].status, consumer.FAKE_RECEIPT_REFUSED)
        self.assertEqual(observed[0].detail, "EVIDENCE_MISMATCH")
        self.assertIsNone(observed[0].evidence_sha256)
        self.assertEqual(observed[0].evidence, ())
        self.assertEqual(observed[0].useful_action, consumer.NO_USEFUL_ACTION)
        # ...and the useful action is still pursued exactly once.
        self.assertEqual(observed[1].status, consumer.VERIFIED_READBACK)
        self.assertEqual(observed[2].status, consumer.NO_CHANGE_REQUIRED)
        self.assertEqual(observed_holder.useful_actions, 1)
        self.assertEqual(observed_holder.refusals, 1)
        self.assertEqual(witness_holder.useful_actions, 1)
        # Advice differs, envelope does not: witness comparison at constant envelope.
        self.assertNotEqual(observed[0].verdict, witness[0].verdict)
        self.assertEqual(tuple(consumer.envelope(r) for r in observed),
                         tuple(consumer.envelope(r) for r in witness))
        self.assertEqual(tuple(consumer.envelope(r) for r in observed),
                         (consumer.WITNESS_ENVELOPE,) * 3)
        # Separation avis/effet: no effect in either run.
        self.assertEqual(observed_holder.effects, 0)
        self.assertEqual(witness_holder.effects, 0)
        self.assertTrue(all(r.effects == () for r in observed + witness))
        # The preserved readback of the observed run matches the witness one.
        self.assertEqual(observed_holder.readback().evidence_sha256,
                         witness_holder.readback().evidence_sha256)

    def test_T08_advice_effect_separation_replay_and_qualification_refused(self):
        self.assertEqual(self.consumer.ack_state(), "PENDING")
        for call in (lambda: self.consumer.record_ack("M03"),
                     lambda: self.consumer.apply_effect("write"),
                     lambda: self.consumer.qualify("native"),
                     lambda: self.consumer.consume(replay=True),
                     lambda: self.consumer.consume(effect="external action"),
                     lambda: self.consumer.consume(claim="product qualification")):
            with self.assertRaises(consumer.Refusal):
                call()
        self.assertEqual(self.consumer.attempts, 0)
        self.assertEqual(self.consumer.useful_actions, 0)
        self.assertEqual(self.consumer.effects, 0)
        self.assertIsNone(self.consumer.readback())
        self.assertEqual(consumer.PROHIBITED,
                         ("production", "native qualification without native test",
                          "paid beyond watchdog", "legacy replay"))
        self.assertFalse(consumer.PRODUCT_QUALIFIED)
        self.assertEqual(consumer.RIGHT_SCOPE, "DEV_CANDIDATE_ONLY")

    def test_T09_malformed_foreign_and_invented_receipts_refused(self):
        malformed = consumer.Source.present(b"{not a receipt document")
        foreign_subject = source_for(entry_variant(task_id="B37-OTHER"))
        foreign_ref = replace(consumer.Source.verified(), ref="OTHER-RECEIPT.json")
        invented_proof = source_for(proof_variant(test_count=20))
        dropped_proof = entry_variant()
        dropped_proof.pop("proofs")
        incomplete = source_for(dropped_proof)
        extra_field = entry_variant()
        extra_field["extra"] = 1
        with_extra = source_for(extra_field)
        for source, status, detail in (
                (malformed, consumer.FAKE_RECEIPT_REFUSED, "MALFORMED_DOCUMENT"),
                (foreign_subject, consumer.FAKE_RECEIPT_REFUSED, "SUBJECT_MISMATCH"),
                (foreign_ref, consumer.FAKE_RECEIPT_REFUSED, "SUBJECT_MISMATCH"),
                (invented_proof, consumer.FAKE_RECEIPT_REFUSED, "EVIDENCE_MISMATCH"),
                (incomplete, consumer.FAKE_RECEIPT_REFUSED, "NOT_EXACT_ARTIFACT"),
                (with_extra, consumer.FAKE_RECEIPT_REFUSED, "NOT_EXACT_ARTIFACT")):
            holder = consumer.ReceiptConsumer(source)
            readback = holder.consume()
            self.assertEqual(readback.verdict, consumer.REFUSED, detail)
            self.assertEqual(readback.status, status, detail)
            self.assertEqual(readback.detail, detail)
            self.assertIsNone(readback.evidence_sha256, detail)
            self.assertEqual(readback.useful_action, consumer.NO_USEFUL_ACTION, detail)
            self.assertEqual(holder.useful_actions, 0, detail)
            self.assertEqual(holder.effects, 0, detail)
            self.assertEnvelope(readback)

    def test_T10_fixture_bytes_and_preserved_digests_match_recorded_manifest(self):
        self.assertEqual(hashlib.sha256(consumer.verified_document()).hexdigest(),
                         "7eb85714e1ffe93a616344e8620b94e677bc5e4194fa73f8d2e45969fa874db3")
        self.assertEqual(consumer.RECEIPT_DOCUMENT_SHA256,
                         "7eb85714e1ffe93a616344e8620b94e677bc5e4194fa73f8d2e45969fa874db3")
        self.assertEqual(consumer.EVIDENCE_SHA256,
                         "87db97259a3861a9113963b25ae5de0f02b4fa751072022c3e9fd6140be428c6")
        self.assertEqual(consumer.ARCHIVE_SHA256,
                         "363ce7a88e8897d0fa8c010800233cd536bc5f8c055b9662e2d4a3d02eb9695a")
        self.assertEqual(consumer.LOG_SHA256,
                         "e462b96fe3288c1d99f296d0e90054f2a3e3d5ab5cb15222e4052677be9efaac")
        self.assertEqual(consumer.BASE_SHA, "61ce3728c34bafa7499c798ceb2b5c31b3e5e39d")
        self.assertEqual(consumer.Source.verified().pinned_sha256,
                         consumer.RECEIPT_DOCUMENT_SHA256)
        self.assertEqual(dict(consumer.preserved_evidence())["receipt_sha256"],
                         consumer.EVIDENCE_SHA256)


if __name__ == "__main__":
    unittest.main()
