"""Tests for the M03 isolated pure fixture adapter (consumer of
``B53-R07-EVENT-DECISION-HANDOFF``).

Coverage required by the lot acceptance:
  * nominal consumption of the already verified local fixture receipt;
  * missing / revoked / stale source;
  * duplicate receipt (idempotent readback);
  * PRODUCT:F18 — "Même changement une seule veille, non-événement zéro appel,
    interruption/reprise/STOP et preuve consommée";
  * original evidence digest, project/right scope preserved verbatim, explicit
    unknowns, no producer replay, no product/native qualification claim.

DEV_CANDIDATE_ONLY: these are fixture tests.  They do not re-run the producer
task, do not touch a shared runtime and perform no external action.
"""

from __future__ import annotations

import ast
import copy
import hashlib
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import consumer_57795198cc7f as consumer  # noqa: E402


def build_variant(mutate):
    """A self-consistent but different record (own declared digest)."""
    payload = json.loads(consumer.CANONICAL_RECEIPT_TEXT)
    mutate(payload)
    text = json.dumps(payload)
    return consumer.FixtureSource(
        receipt_text=text,
        declared_evidence_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
        state=consumer.STATE_CURRENT,
    )


class EvidenceDigestTests(unittest.TestCase):
    """Preserve original evidence digest — the receipt bytes are pinned."""

    def test_canonical_receipt_bytes_match_original_evidence_digest(self):
        self.assertEqual(
            consumer.digest_of(consumer.CANONICAL_RECEIPT_TEXT),
            consumer.ORIGINAL_EVIDENCE_SHA256,
        )
        self.assertEqual(len(consumer.CANONICAL_RECEIPT_TEXT.encode("utf-8")), 2127)
        self.assertEqual(
            consumer.ORIGINAL_EVIDENCE_SHA256,
            "fcb030adb57b3b233a84da1906d2ccf37dc2b34c2464281d03a47c89d888f53c",
        )
        self.assertEqual(
            consumer.PRODUCER_BASE_SHA,
            "61ce3728c34bafa7499c798ceb2b5c31b3e5e39d",
        )


class NominalTests(unittest.TestCase):
    def setUp(self):
        self.consumer = consumer.VeilleConsumer()
        self.source = consumer.FixtureSource.canonical()
        self.record = json.loads(consumer.CANONICAL_RECEIPT_TEXT)
        self.entry = self.record["deps"][consumer.SOURCE_TASK_ID]

    def test_nominal_consumes_verified_receipt_exactly_once(self):
        """Nominal: consume the already verified local fixture receipt."""
        result = self.consumer.consume(self.source)
        self.assertEqual(result.status, consumer.CONSUMED)
        self.assertEqual(result.veille_events, 1)
        self.assertEqual(result.downstream_calls, 1)
        self.assertEqual(result.change_id, consumer.canonical_change_id())
        self.assertIsNotNone(result.proof)
        self.assertTrue(result.proof["consumed_once"])
        self.assertEqual(result.proof["veille_events"], 1)

    def test_nominal_preserves_original_evidence_digest(self):
        proof = self.consumer.consume(self.source).proof
        self.assertEqual(proof["original_evidence_sha256"], consumer.ORIGINAL_EVIDENCE_SHA256)
        self.assertTrue(proof["evidence_digest_preserved"])
        self.assertEqual(proof["artifact_sha256"], self.entry["artifact_sha256"])
        self.assertEqual(proof["producer_base_sha"], self.entry["base_sha"])
        self.assertEqual(proof["source_log_sha256"], self.entry["log_sha256"])

    def test_nominal_preserves_project_and_right_scope(self):
        proof = self.consumer.consume(self.source).proof
        self.assertEqual(proof["consumer_project_scope"], "JARVIS")
        self.assertEqual(proof["consumer_claim"], consumer.ALLOWED_CLAIM)
        self.assertEqual(
            proof["source_scope_text"], "local input readiness, not product qualification"
        )
        self.assertEqual(proof["source_settlement"], "DONE_LOCAL_NOT_LIVE_NOT_QUALIFIED")
        self.assertEqual(proof["source_consumer_ack"], "PENDING M03/M02/M04/M05/R07/M06")
        self.assertEqual(proof["source_lease_epoch"], "LOCAL_ISOLATED_NO_LIVE_LEASE")
        self.assertEqual(proof["source_do_not_replay_local"], True)

    def test_nominal_claims_no_qualification_and_no_replay_no_external_action(self):
        proof = self.consumer.consume(self.source).proof
        self.assertEqual(proof["qualification_claims"], ())
        self.assertEqual(proof["external_actions_performed"], ())
        self.assertEqual(proof["producer_replay"], "NOT_PERFORMED_DO_NOT_REPLAY_LOCAL")
        self.assertEqual(proof["source_model_calls"], 0)
        self.assertEqual(proof["source_spend_usd"], 0)

    def test_nominal_records_explicit_unknowns(self):
        result = self.consumer.consume(self.source)
        unknowns = result.proof["explicit_unknowns"]
        self.assertTrue(unknowns)
        for key, value in unknowns.items():
            self.assertTrue(value.startswith("UNKNOWN"), (key, value))
        self.assertIn("live_lease_state", unknowns)
        self.assertIn("product_qualification", unknowns)
        self.assertIn("native_qualification_on_consumer_host", unknowns)
        self.assertIn("other_consumers_ack", unknowns)
        # Cross-platform evidence (Darwin/x86_64) consumed as record, never replayed.
        self.assertEqual(result.proof["source_host_os_arch"], "Darwin/x86_64")

    def test_nominal_absent_artifact_bytes_stay_explicitly_unknown(self):
        proof = self.consumer.consume(self.source).proof
        self.assertEqual(sorted(proof["artifact_verification"]), sorted(self.entry["artifact_sha256"]))
        for name, status in proof["artifact_verification"].items():
            self.assertEqual(status, consumer.ARTIFACT_UNKNOWN, name)
        self.assertIn("artifact_bytes", proof["explicit_unknowns"])


class SourceRefusalTests(unittest.TestCase):
    """Missing / revoked / stale source — always refused with zero call."""

    def setUp(self):
        self.consumer = consumer.VeilleConsumer()

    def assert_refused(self, result, status):
        self.assertEqual(result.status, status)
        self.assertEqual(result.veille_events, 0)
        self.assertEqual(result.downstream_calls, 0)
        self.assertIsNone(result.proof)
        self.assertEqual(self.consumer.stats()["downstream_calls_total"], 0)
        self.assertEqual(self.consumer.readback()["consumed"], ())

    def test_missing_source_is_explicit_and_emits_zero_call(self):
        self.assert_refused(
            self.consumer.consume(consumer.FixtureSource.missing()), consumer.SOURCE_MISSING
        )

    def test_missing_source_blank_text_is_also_missing(self):
        blank = consumer.FixtureSource(
            receipt_text="", declared_evidence_sha256=consumer.ORIGINAL_EVIDENCE_SHA256
        )
        self.assert_refused(self.consumer.consume(blank), consumer.SOURCE_MISSING)

    def test_revoked_source_is_refused(self):
        revoked = consumer.FixtureSource(
            receipt_text=consumer.CANONICAL_RECEIPT_TEXT,
            declared_evidence_sha256=consumer.ORIGINAL_EVIDENCE_SHA256,
            state=consumer.STATE_REVOKED,
        )
        self.assert_refused(self.consumer.consume(revoked), consumer.SOURCE_REVOKED)

    def test_stale_source_superseded_state_is_refused(self):
        superseded = consumer.FixtureSource(
            receipt_text=consumer.CANONICAL_RECEIPT_TEXT,
            declared_evidence_sha256=consumer.ORIGINAL_EVIDENCE_SHA256,
            state=consumer.STATE_SUPERSEDED,
        )
        self.assert_refused(self.consumer.consume(superseded), consumer.SOURCE_STALE)

    def test_stale_source_older_record_is_refused(self):
        def older(payload):
            payload["deps"][consumer.SOURCE_TASK_ID]["test_count"] = 11

        self.assert_refused(self.consumer.consume(build_variant(older)), consumer.SOURCE_STALE)

    def test_stale_source_producer_revision_drift_is_refused(self):
        def drift(payload):
            payload["deps"][consumer.SOURCE_TASK_ID]["base_sha"] = "0" * 40

        self.assert_refused(self.consumer.consume(build_variant(drift)), consumer.SOURCE_STALE)

    def test_tampered_evidence_is_refused(self):
        tampered = consumer.FixtureSource(
            receipt_text=consumer.CANONICAL_RECEIPT_TEXT,
            declared_evidence_sha256=hashlib.sha256(b"something else").hexdigest(),
            state=consumer.STATE_CURRENT,
        )
        self.assert_refused(self.consumer.consume(tampered), consumer.EVIDENCE_TAMPERED)

    def test_unknown_evidence_digest_is_refused_not_waived(self):
        undeclared = consumer.FixtureSource(
            receipt_text=consumer.CANONICAL_RECEIPT_TEXT,
            declared_evidence_sha256=None,
            state=consumer.STATE_CURRENT,
        )
        result = self.consumer.consume(undeclared)
        self.assert_refused(result, consumer.EVIDENCE_DIGEST_UNKNOWN)
        self.assertIn("evidence_digest", result.unknowns())
        self.assertTrue(result.unknowns()["evidence_digest"].startswith("UNKNOWN"))

    def test_malformed_record_is_refused(self):
        def broken(payload):
            del payload["deps"][consumer.SOURCE_TASK_ID]["settlement"]

        self.assert_refused(self.consumer.consume(build_variant(broken)), consumer.SOURCE_INVALID)

    def test_unbound_log_sha_is_refused(self):
        def broken(payload):
            payload["deps"][consumer.SOURCE_TASK_ID]["log_sha256"] = "0" * 64

        self.assert_refused(self.consumer.consume(build_variant(broken)), consumer.SOURCE_INVALID)

    def test_foreign_task_record_is_out_of_consumer_scope(self):
        def other_task(payload):
            entry = payload["deps"].pop(consumer.SOURCE_TASK_ID)
            entry["task_id"] = "B53-SOME-OTHER-TASK"
            payload["deps"]["B53-SOME-OTHER-TASK"] = entry

        self.assert_refused(
            self.consumer.consume(build_variant(other_task)), consumer.TASK_OUT_OF_SCOPE
        )

    def test_tampered_artifact_is_refused(self):
        source = consumer.FixtureSource.canonical(
            artifacts={"B53-MAC-tests.log": b"not the real log"}
        )
        self.assert_refused(self.consumer.consume(source), consumer.ARTIFACT_TAMPERED)

    def test_undeclared_artifact_is_refused(self):
        source = consumer.FixtureSource.canonical(artifacts={"stray.bin": b"payload"})
        self.assert_refused(self.consumer.consume(source), consumer.ARTIFACT_UNDECLARED)

    def test_excess_project_right_or_claim_is_refused(self):
        attempts = [
            consumer.ConsumptionRequest(project="OTHER-PROJECT"),
            consumer.ConsumptionRequest(rights=frozenset({"production"})),
            consumer.ConsumptionRequest(
                rights=consumer.GRANTED_RIGHTS | {"native_qualification"}
            ),
            consumer.ConsumptionRequest(rights=frozenset({"external_action"})),
            consumer.ConsumptionRequest(claim="native_qualification"),
            consumer.ConsumptionRequest(claim="product_qualification"),
        ]
        for request in attempts:
            with self.subTest(request=request):
                self.assert_refused(
                    self.consumer.consume(consumer.FixtureSource.canonical(), request),
                    consumer.SCOPE_EXCEEDED,
                )


class F18VeilleSemanticsTests(unittest.TestCase):
    """PRODUCT:F18: même changement une seule veille, non-événement zéro appel,
    interruption/reprise/STOP et preuve consommée."""

    def setUp(self):
        self.consumer = consumer.VeilleConsumer()
        self.source = consumer.FixtureSource.canonical()

    def test_same_change_alerted_only_once_and_duplicate_receipt_is_no_op(self):
        first = self.consumer.consume(self.source)
        self.assertEqual(first.status, consumer.CONSUMED)
        self.assertEqual(first.veille_events, 1)

        # Duplicate receipt: same change, same evidence digest.
        for _ in range(3):
            duplicate = self.consumer.consume(consumer.FixtureSource.canonical())
            self.assertEqual(duplicate.status, consumer.DUPLICATE_NO_OP)
            self.assertEqual(duplicate.veille_events, 0)
            self.assertEqual(duplicate.downstream_calls, 0)
            self.assertEqual(duplicate.proof, first.proof)

        stats = self.consumer.stats()
        self.assertEqual(stats["veille_events_total"], 1)
        self.assertEqual(stats["downstream_calls_total"], 1)
        self.assertEqual(stats["consumed_proofs"], 1)
        self.assertEqual(len(stats["veille_log"]), 1)
        self.assertEqual(stats["veille_log"][0]["change_id"], first.change_id)

    def test_non_event_tick_makes_zero_call_and_changes_nothing(self):
        before = self.consumer.readback()
        for _ in range(3):
            result = self.consumer.consume()
            self.assertEqual(result.status, consumer.NO_EVENT)
            self.assertEqual(result.veille_events, 0)
            self.assertEqual(result.downstream_calls, 0)
        self.assertEqual(self.consumer.readback(), before)
        self.assertEqual(self.consumer.stats()["downstream_calls_total"], 0)

    def test_interruption_before_commit_then_resume_alerts_exactly_once(self):
        interrupted = self.consumer.consume(self.source, interrupt=consumer.INTERRUPT_PRE_COMMIT)
        self.assertEqual(interrupted.status, consumer.INTERRUPTED)
        self.assertEqual(interrupted.veille_events, 0)
        self.assertEqual(interrupted.downstream_calls, 0)
        self.assertIsNone(interrupted.proof)
        self.assertEqual(self.consumer.readback()["consumed"], ())

        resumed = self.consumer.consume(self.source)
        self.assertEqual(resumed.status, consumer.CONSUMED)
        self.assertEqual(resumed.veille_events, 1)

        again = self.consumer.consume(self.source)
        self.assertEqual(again.status, consumer.DUPLICATE_NO_OP)
        self.assertEqual(self.consumer.stats()["veille_events_total"], 1)

    def test_unknown_interruption_model_is_rejected(self):
        with self.assertRaises(ValueError):
            self.consumer.consume(self.source, interrupt="SOME_OTHER_MODEL")

    def test_stop_halts_consumption_until_explicit_resume(self):
        self.consumer.stop()
        blocked = self.consumer.consume(self.source)
        self.assertEqual(blocked.status, consumer.STOPPED)
        self.assertEqual(blocked.veille_events, 0)
        self.assertEqual(blocked.downstream_calls, 0)
        self.assertEqual(self.consumer.readback()["consumed"], ())

        self.consumer.resume()
        resumed = self.consumer.consume(self.source)
        self.assertEqual(resumed.status, consumer.CONSUMED)
        self.assertEqual(resumed.veille_events, 1)

        self.consumer.stop()
        stopped_again = self.consumer.consume(self.source)
        self.assertEqual(stopped_again.status, consumer.STOPPED)
        self.assertEqual(stopped_again.downstream_calls, 0)

        self.consumer.resume()
        after = self.consumer.consume(self.source)
        self.assertEqual(after.status, consumer.DUPLICATE_NO_OP)
        self.assertEqual(after.downstream_calls, 0)
        self.assertEqual(self.consumer.stats()["veille_events_total"], 1)

    def test_stop_persists_across_attempts(self):
        self.consumer.stop()
        for _ in range(3):
            self.assertTrue(self.consumer.stopped)
            self.assertEqual(self.consumer.consume(self.source).status, consumer.STOPPED)
        self.assertTrue(self.consumer.readback()["stopped"])

    def test_consumed_proof_readback_is_idempotent(self):
        result = self.consumer.consume(self.source)
        reads = [self.consumer.readback() for _ in range(3)]
        self.assertEqual(reads[0], reads[1])
        self.assertEqual(reads[1], reads[2])
        for read in reads:
            self.assertEqual(read["status"], consumer.IDEMPOTENT_READBACK)
            self.assertEqual(read["consumed"], (result.proof,))
            self.assertEqual(read["veille_events_total"], 1)
            self.assertEqual(read["downstream_calls_total"], 1)

        targeted = self.consumer.readback(result.change_id)
        self.assertEqual(targeted["status"], consumer.IDEMPOTENT_READBACK)
        self.assertEqual(targeted["consumed"], (result.proof,))

    def test_readback_of_unknown_change_is_explicit_unknown(self):
        read = self.consumer.readback("B53-R07-EVENT-DECISION-HANDOFF@%s" % ("0" * 64))
        self.assertEqual(read["status"], consumer.UNKNOWN_CHANGE)
        self.assertEqual(read["consumed"], ())

    def test_readback_returns_isolated_copies(self):
        result = self.consumer.consume(self.source)
        exposed = self.consumer.readback()["consumed"][0]
        exposed["original_evidence_sha256"] = "tampered-by-caller"
        exposed["artifact_sha256"].clear()
        fresh = self.consumer.readback()["consumed"][0]
        self.assertEqual(fresh["original_evidence_sha256"], consumer.ORIGINAL_EVIDENCE_SHA256)
        self.assertEqual(fresh["artifact_sha256"], result.proof["artifact_sha256"])

    def test_consumption_is_deterministic_across_fresh_consumers(self):
        self.consumer.consume(self.source)
        other = consumer.VeilleConsumer()
        other.consume(consumer.FixtureSource.canonical())
        self.assertEqual(self.consumer.readback(), other.readback())
        self.assertEqual(self.consumer.stats(), other.stats())


class ArtifactVerificationTests(unittest.TestCase):
    def test_verify_artifacts_reports_verified_tampered_unknown(self):
        declared = {"a.bin": hashlib.sha256(b"alpha").hexdigest(), "b.bin": "0" * 64}
        statuses, refusal = consumer.verify_artifacts(
            declared, {"a.bin": b"alpha", "b.bin": b"wrong"}
        )
        self.assertEqual(statuses["a.bin"], consumer.ARTIFACT_VERIFIED)
        self.assertEqual(statuses["b.bin"], consumer.ARTIFACT_TAMPERED_MARK)
        self.assertEqual(refusal[0], consumer.ARTIFACT_TAMPERED)

        statuses, refusal = consumer.verify_artifacts(declared, {"a.bin": b"alpha"})
        self.assertIsNone(refusal)
        self.assertEqual(statuses["a.bin"], consumer.ARTIFACT_VERIFIED)
        self.assertEqual(statuses["b.bin"], consumer.ARTIFACT_UNKNOWN)

        statuses, refusal = consumer.verify_artifacts(declared, {"stray": b"x"})
        self.assertEqual(statuses["stray"], consumer.ARTIFACT_UNDECLARED_MARK)
        self.assertEqual(refusal[0], consumer.ARTIFACT_UNDECLARED)

    def test_artifact_content_cannot_launder_an_unverified_record(self):
        # Self-consistent artifact bytes in a *variant* record do not make it
        # consumable: the evidence pin governs, so the record stays STALE and
        # nothing is emitted.
        payload = json.loads(consumer.CANONICAL_RECEIPT_TEXT)
        entry = payload["deps"][consumer.SOURCE_TASK_ID]
        blob = b"cross-platform evidence bytes"
        entry["artifact_sha256"]["extra-fixture.bin"] = hashlib.sha256(blob).hexdigest()
        text = json.dumps(payload)
        source = consumer.FixtureSource(
            receipt_text=text,
            declared_evidence_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
            state=consumer.STATE_CURRENT,
            artifacts={"extra-fixture.bin": blob},
        )
        result = consumer.VeilleConsumer().consume(source)
        self.assertEqual(result.status, consumer.SOURCE_STALE)
        self.assertEqual(result.veille_events, 0)
        self.assertEqual(result.downstream_calls, 0)

    def test_absent_artifact_bytes_never_upgrade_to_verified(self):
        # Cross-platform evidence consumed with current permissions: digests are
        # preserved, bytes are unavailable, the verdict stays explicit UNKNOWN.
        statuses, refusal = consumer.verify_artifacts({"a.bin": "0" * 64}, {})
        self.assertIsNone(refusal)
        self.assertEqual(statuses["a.bin"], consumer.ARTIFACT_UNKNOWN)
        self.assertNotEqual(statuses["a.bin"], consumer.ARTIFACT_VERIFIED)


class PurityTests(unittest.TestCase):
    """Isolated pure fixture adapter: no external capability, stdlib only."""

    ALLOWED_IMPORTS = {
        "__future__",
        "copy",
        "dataclasses",
        "hashlib",
        "json",
        "typing",
    }

    def test_adapter_imports_only_pure_stdlib_modules(self):
        source_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "consumer_57795198cc7f.py")
        with open(source_path, "r", encoding="utf-8") as handle:
            source_text = handle.read()
        tree = ast.parse(source_text)
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imported.add(alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    imported.add(node.module.split(".")[0])
        self.assertTrue(imported <= self.ALLOWED_IMPORTS, imported - self.ALLOWED_IMPORTS)
        for banned in ("socket", "subprocess", "urllib", "http", "requests", "time", "random"):
            self.assertNotIn(banned, imported)

    def test_proof_carries_no_external_action_and_no_qualification_claim(self):
        result = consumer.VeilleConsumer().consume(consumer.FixtureSource.canonical())
        self.assertEqual(result.proof["external_actions_performed"], ())
        self.assertEqual(result.proof["qualification_claims"], ())
        self.assertEqual(result.proof["producer_replay"], "NOT_PERFORMED_DO_NOT_REPLAY_LOCAL")


if __name__ == "__main__":
    unittest.main()
