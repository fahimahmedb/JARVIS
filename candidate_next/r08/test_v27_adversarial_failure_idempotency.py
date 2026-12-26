"""Deterministic acceptance tests for the V27-R08 adversarial failure and idempotency audit.

Run from the repository root exactly as the Controller does:

    python3 -m unittest discover -s candidate_next/r08 -p test_v27_adversarial_failure_idempotency.py

Local DEV candidate tests only: synthetic fixtures, no I/O, no network, no
model, no authority, zero skipped tests.  The suite asserts the acceptance
contract: timeout, partial-response and stale-source failures exercise
deterministic idempotency keys; negative-path evidence is recorded and failed
verification never advances the verified state; replayed corrections with an
altered source digest or an expired freshness window are rejected; and an
ambiguous external response aborts while preserving the prior verified state.
"""
from __future__ import annotations

import copy
import json
import pathlib
import sys
import unittest
from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_adversarial_failure_idempotency import (
    ABORTED,
    ALTERED_REPLAY,
    AMBIGUOUS_EXTERNAL_RESPONSE,
    CorrectionLedger,
    DIGEST_MISMATCH,
    DIGEST_UNATTESTED,
    EXTERNAL_REJECTED,
    EXTERNAL_TIMEOUT,
    FRESHNESS_EXPIRED,
    InvalidCorrection,
    LedgerFull,
    MAX_EVIDENCE,
    MAX_RECEIPTS,
    MAX_SOURCES,
    PARTIAL_RESPONSE,
    REJECTED,
    RESPONSE_AMBIGUOUS,
    RESPONSE_EXTERNAL_REJECTED,
    RESPONSE_OK,
    RESPONSE_PARTIAL,
    RESPONSE_TIMEOUT,
    REVISION_UNATTESTED,
    SOURCE_UNATTESTED,
    STALE_REVISION,
    VERIFIED,
    VERIFIER_ERROR,
    VERIFIER_MALFORMED,
    VERIFIER_REJECTED,
    VerifiedState,
    classify_external_response,
    idempotency_key,
    payload_digest,
)

DA = "a" * 64
DB = "b" * 64
DC = "c" * 64

REF = "2026-12-26T12:00:00Z"
FRESH = "2026-12-31T00:00:00Z"
EXPIRED = "2026-12-25T00:00:00Z"
JUST_PAST_CUTOFF = "2026-12-26T11:59:59.999999Z"

VERIFIER_VERIFIED = {"status": "RECORD_VERIFIED", "defects": []}


def correction(
    cid="corr:v27-1", source="src:cfg", revision="r2", digest=DA, valid_at=FRESH
):
    return {
        "correction": cid,
        "source": source,
        "revision": revision,
        "digest": digest,
        "valid_at": valid_at,
    }


def source(sid, current_revision=None, revisions=None):
    entry = {"source": sid}
    if current_revision is not None:
        entry["current_revision"] = current_revision
    if revisions is not None:
        entry["revisions"] = revisions
    return entry


def registry(*entries):
    return {"sources": list(entries)}


def nominal_registry():
    return registry(source("src:cfg", "r2", {"r1": DB, "r2": DA}))


def applied(cid="corr:v27-1", key=None):
    body = {"status": "applied", "correction": cid}
    if key is not None:
        body["idempotency"] = key
    return body


def submit(ledger, corr, external=None, reg=None, ref=REF):
    return ledger.submit(
        corr, external, registry=reg if reg is not None else nominal_registry(), reference_time=ref
    )


def code_of(verdict):
    return [d["code"] for d in verdict["defects"]]


class RecordingVerifier:
    """Injected verifier double: records calls, returns or raises on demand."""

    def __init__(self, report=None, error=None):
        self.report = report
        self.error = error
        self.calls = []

    def __call__(self, corr, reg):
        self.calls.append((copy.deepcopy(corr), copy.deepcopy(reg)))
        if self.error is not None:
            raise self.error
        return self.report


class IdempotencyKeyTests(unittest.TestCase):
    def test_key_is_deterministic_across_calls_and_copies(self):
        corr = correction()
        first = idempotency_key(corr)
        self.assertEqual(first, idempotency_key(corr))
        self.assertEqual(first, idempotency_key(copy.deepcopy(corr)))
        self.assertRegex(first, r"^[0-9a-f]{64}$")

    def test_key_depends_only_on_identity_fields(self):
        corr = correction()
        key = idempotency_key(corr)
        self.assertEqual(key, idempotency_key(correction(digest=DB)))
        self.assertEqual(key, idempotency_key(correction(valid_at=EXPIRED)))
        self.assertNotEqual(key, idempotency_key(correction(revision="r1")))
        self.assertNotEqual(key, payload_digest(corr))

    def test_key_changes_with_every_identity_field(self):
        base = idempotency_key(correction())
        for variant in (
            correction(cid="corr:v27-2"),
            correction(source="src:other"),
            correction(revision="r9"),
        ):
            with self.subTest(variant=variant["correction"] + variant["source"]):
                self.assertNotEqual(base, idempotency_key(variant))

    def test_payload_digest_normalizes_timestamp_spelling(self):
        self.assertEqual(
            payload_digest(correction(valid_at="2026-12-31T00:00:00Z")),
            payload_digest(correction(valid_at="2026-12-31T00:00:00+00:00")),
        )
        self.assertNotEqual(
            payload_digest(correction(valid_at=FRESH)),
            payload_digest(correction(valid_at=EXPIRED)),
        )

    def test_payload_digest_tracks_altered_source_digest(self):
        self.assertNotEqual(
            payload_digest(correction(digest=DA)), payload_digest(correction(digest=DB))
        )

    def test_public_helpers_refuse_malformed_corrections(self):
        for bad in (None, "corr", [], 42, {"correction": "corr:v27-1"}):
            with self.subTest(bad=bad):
                with self.assertRaises(InvalidCorrection) as ctx:
                    idempotency_key(bad)
                self.assertEqual(ctx.exception.reason, "MALFORMED_CORRECTION")


class NominalVerificationTests(unittest.TestCase):
    def test_nominal_correction_verifies_and_advances_state_once(self):
        ledger = CorrectionLedger()
        corr = correction()
        verdict = submit(ledger, corr, applied())
        self.assertEqual(verdict["status"], VERIFIED)
        self.assertTrue(verdict["state_advanced"])
        self.assertFalse(verdict["replayed"])
        self.assertEqual(verdict["defects"], [])
        self.assertEqual(verdict["state_sequence"], 1)
        self.assertEqual(
            set(verdict),
            {
                "status",
                "correction",
                "idempotency_key",
                "payload_digest",
                "state_sequence",
                "state_advanced",
                "replayed",
                "defects",
            },
        )
        self.assertEqual(
            ledger.state,
            VerifiedState(1, "corr:v27-1", idempotency_key(corr), payload_digest(corr), REF),
        )
        self.assertEqual(ledger.receipts, {idempotency_key(corr): payload_digest(corr)})

    def test_fresh_ledger_starts_at_sequence_zero_without_evidence(self):
        ledger = CorrectionLedger()
        self.assertEqual(ledger.state, VerifiedState(0, None, None, None, None))
        self.assertEqual(ledger.evidence, ())
        self.assertEqual(ledger.receipts, {})

    def test_defect_and_evidence_entries_have_fixed_machine_readable_keys(self):
        verdict = submit(CorrectionLedger(), correction(), applied(), nominal_registry())
        self.assertEqual(len(verdict["defects"]), 0)
        rejected = submit(
            CorrectionLedger(), correction(digest=DB), applied(), nominal_registry()
        )
        self.assertEqual(code_of(rejected), [DIGEST_MISMATCH])
        for entry in rejected["defects"]:
            self.assertEqual(set(entry), {"code", "level", "detail"})
            self.assertIn(entry["level"], {"ledger", "external", "freshness", "source", "verifier"})

    def test_source_without_current_revision_skips_staleness_check(self):
        reg = registry(source("src:cfg", revisions={"r1": DB, "r2": DA}))
        verdict = submit(CorrectionLedger(), correction(), applied(), reg)
        self.assertEqual(verdict["status"], VERIFIED)

    def test_sequential_distinct_corrections_each_advance_the_state(self):
        ledger = CorrectionLedger()
        first = submit(ledger, correction(cid="corr:a"), applied("corr:a"))
        second = submit(ledger, correction(cid="corr:b"), applied("corr:b"))
        self.assertEqual([first["state_sequence"], second["state_sequence"]], [1, 2])
        self.assertEqual(ledger.state.correction, "corr:b")


class AdversarialExternalResponseTests(unittest.TestCase):
    def test_classification_table(self):
        corr = correction()
        cid = corr["correction"]
        key = idempotency_key(corr)
        cases = [
            (None, RESPONSE_TIMEOUT),
            ({"error": "timeout"}, RESPONSE_TIMEOUT),
            ({"status": "timeout"}, RESPONSE_TIMEOUT),
            ({"status": "applied", "correction": cid, "error": "timeout"}, RESPONSE_AMBIGUOUS),
            ({"status": "applied", "correction": cid}, RESPONSE_OK),
            ({"status": "applied", "correction": cid, "idempotency": key}, RESPONSE_OK),
            ({"status": "applied", "correction": cid, "idempotency": "f" * 64}, RESPONSE_AMBIGUOUS),
            ({"status": "applied", "correction": cid, "idempotency": None}, RESPONSE_AMBIGUOUS),
            ({"status": "applied", "correction": "corr:other"}, RESPONSE_AMBIGUOUS),
            ({"status": "applied"}, RESPONSE_PARTIAL),
            ({}, RESPONSE_PARTIAL),
            ({"correction": cid}, RESPONSE_PARTIAL),
            ({"status": None, "correction": cid}, RESPONSE_PARTIAL),
            ({"error": "conn_reset"}, RESPONSE_PARTIAL),
            ({"status": "rejected", "correction": cid}, RESPONSE_EXTERNAL_REJECTED),
            ({"status": "rejected", "correction": "corr:other"}, RESPONSE_AMBIGUOUS),
            ({"status": "pending", "correction": cid}, RESPONSE_AMBIGUOUS),
            ({"status": 5, "correction": cid}, RESPONSE_AMBIGUOUS),
            ("garbage", RESPONSE_AMBIGUOUS),
            ([], RESPONSE_AMBIGUOUS),
            (42, RESPONSE_AMBIGUOUS),
        ]
        for response, expected in cases:
            with self.subTest(response=response):
                self.assertEqual(
                    classify_external_response(response, correction=cid, idempotency_key=key),
                    expected,
                )

    def test_timeout_failures_reject_without_state_advance(self):
        for external in (None, {"error": "timeout"}, {"status": "timeout"}):
            with self.subTest(external=external):
                ledger = CorrectionLedger()
                verdict = submit(ledger, correction(), external)
                self.assertEqual(verdict["status"], REJECTED)
                self.assertEqual(code_of(verdict), [EXTERNAL_TIMEOUT])
                self.assertFalse(verdict["state_advanced"])
                self.assertEqual(verdict["state_sequence"], 0)
                self.assertEqual(ledger.state.sequence, 0)
                self.assertEqual(ledger.receipts, {})

    def test_partial_response_rejects_without_state_advance(self):
        ledger = CorrectionLedger()
        verdict = submit(ledger, correction(), {"status": "applied"})
        self.assertEqual(verdict["status"], REJECTED)
        self.assertEqual(code_of(verdict), [PARTIAL_RESPONSE])
        self.assertEqual(ledger.state, VerifiedState(0, None, None, None, None))

    def test_clean_external_rejection_is_rejected_not_aborted(self):
        ledger = CorrectionLedger()
        verdict = submit(ledger, correction(), {"status": "rejected", "correction": "corr:v27-1"})
        self.assertEqual(verdict["status"], REJECTED)
        self.assertEqual(code_of(verdict), [EXTERNAL_REJECTED])
        self.assertEqual(ledger.state.sequence, 0)

    def test_ambiguous_first_attempt_aborts_at_sequence_zero(self):
        ledger = CorrectionLedger()
        verdict = submit(ledger, correction(), {"status": "pending", "correction": "corr:v27-1"})
        self.assertEqual(verdict["status"], ABORTED)
        self.assertEqual(code_of(verdict), [AMBIGUOUS_EXTERNAL_RESPONSE])
        self.assertFalse(verdict["state_advanced"])
        self.assertEqual(ledger.state, VerifiedState(0, None, None, None, None))
        self.assertEqual(ledger.receipts, {})
        self.assertEqual(len(ledger.evidence), 1)
        self.assertEqual(ledger.evidence[0]["outcome"], ABORTED)

    def test_ambiguous_after_verification_preserves_prior_verified_state(self):
        ledger = CorrectionLedger()
        corr = correction()
        first = submit(ledger, corr, applied())
        self.assertEqual(first["status"], VERIFIED)
        state_before = ledger.state
        verdict = submit(ledger, corr, "garbage-response")
        self.assertEqual(verdict["status"], ABORTED)
        self.assertEqual(code_of(verdict), [AMBIGUOUS_EXTERNAL_RESPONSE])
        self.assertFalse(verdict["state_advanced"])
        self.assertEqual(verdict["state_sequence"], 1)
        self.assertIs(ledger.state, state_before)
        self.assertEqual(
            ledger.state,
            VerifiedState(1, "corr:v27-1", idempotency_key(corr), payload_digest(corr), REF),
        )

    def test_ambiguous_variants_all_abort_and_preserve_state(self):
        cases = [
            ({"status": "pending", "correction": "corr:v27-1"}, ABORTED),
            ([], ABORTED),
            (7, ABORTED),
            (b"resp", ABORTED),
            ({"status": "applied"}, REJECTED),
            (None, REJECTED),
        ]
        for external, expected_status in cases:
            with self.subTest(external=external):
                ledger = CorrectionLedger()
                verdict = submit(ledger, correction(), external)
                self.assertEqual(verdict["status"], expected_status)
                self.assertFalse(verdict["state_advanced"])
                self.assertEqual(ledger.state.sequence, 0)
                self.assertEqual(ledger.receipts, {})

    def test_retry_after_abort_completes_when_response_becomes_unambiguous(self):
        ledger = CorrectionLedger()
        corr = correction()
        aborted = submit(ledger, corr, {"status": "pending", "correction": "corr:v27-1"})
        self.assertEqual(aborted["status"], ABORTED)
        self.assertEqual(ledger.receipts, {})
        retried = submit(ledger, corr, applied())
        self.assertEqual(retried["status"], VERIFIED)
        self.assertEqual(retried["state_sequence"], 1)
        entries = ledger.evidence_for(idempotency_key(corr))
        self.assertEqual([e["attempt"] for e in entries], [1, 2])
        self.assertEqual([e["outcome"] for e in entries], [ABORTED, VERIFIED])


class FreshnessTests(unittest.TestCase):
    def test_freshness_boundary_is_inclusive(self):
        verdict = submit(CorrectionLedger(), correction(valid_at=REF), applied())
        self.assertEqual(verdict["status"], VERIFIED)
        self.assertEqual(verdict["state_sequence"], 1)

    def test_one_microsecond_past_the_cutoff_is_expired(self):
        verdict = submit(CorrectionLedger(), correction(valid_at=JUST_PAST_CUTOFF), applied())
        self.assertEqual(verdict["status"], REJECTED)
        self.assertEqual(code_of(verdict), [FRESHNESS_EXPIRED])
        self.assertFalse(verdict["state_advanced"])

    def test_expired_correction_rejects_before_any_external_consumption(self):
        for external in (None, {"status": "pending", "correction": "corr:v27-1"}, {"error": "timeout"}):
            with self.subTest(external=external):
                verdict = submit(CorrectionLedger(), correction(valid_at=EXPIRED), external)
                self.assertEqual(verdict["status"], REJECTED)
                self.assertEqual(code_of(verdict), [FRESHNESS_EXPIRED])

    def test_expired_correction_records_evidence_without_state_advance(self):
        ledger = CorrectionLedger()
        corr = correction(valid_at=EXPIRED)
        verdict = submit(ledger, corr, applied())
        self.assertEqual(code_of(verdict), [FRESHNESS_EXPIRED])
        entries = ledger.evidence_for(idempotency_key(corr))
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["code"], FRESHNESS_EXPIRED)
        self.assertEqual(entries[0]["state_sequence_before"], 0)
        self.assertEqual(entries[0]["state_sequence_after"], 0)
        self.assertFalse(entries[0]["state_advanced"])
        self.assertEqual(entries[0]["reference_time"], REF)

    def test_datetime_inputs_are_accepted_and_normalized(self):
        valid_at = datetime(2026, 12, 31, tzinfo=timezone.utc)
        reference = datetime(2026, 12, 26, 12, tzinfo=timezone.utc)
        verdict = submit(
            CorrectionLedger(), correction(valid_at=valid_at), applied(), ref=reference
        )
        self.assertEqual(verdict["status"], VERIFIED)

    def test_naive_or_missing_times_are_structurally_refused(self):
        for bad in (None, "", "garbage", "2026-12-31T00:00:00", 123, "z" * 65):
            with self.subTest(valid_at=bad):
                with self.assertRaises(InvalidCorrection) as ctx:
                    idempotency_key(correction(valid_at=bad))
                self.assertEqual(ctx.exception.reason, "MALFORMED_CORRECTION")

    def test_invalid_reference_time_is_refused_with_its_own_reason(self):
        ledger = CorrectionLedger()
        for bad in (None, "garbage", datetime(2026, 12, 26), 123, ["2026-12-26T00:00:00Z"]):
            with self.subTest(reference_time=bad):
                with self.assertRaises(InvalidCorrection) as ctx:
                    submit(ledger, correction(), applied(), ref=bad)
                self.assertEqual(ctx.exception.reason, "MALFORMED_REFERENCE_TIME")
        self.assertEqual(ledger.evidence, ())


class ReplayAndIdempotencyTests(unittest.TestCase):
    def test_timeout_partial_and_stale_source_share_one_deterministic_key(self):
        corr = correction()
        expected_key = idempotency_key(corr)
        stale_registry = registry(
            source("src:cfg", "r3", {"r1": DB, "r2": DA, "r3": DC})
        )
        ledger = CorrectionLedger()
        attempts = [
            submit(ledger, corr, None),
            submit(ledger, corr, {"status": "applied"}),
            submit(ledger, corr, applied(), reg=stale_registry),
        ]
        expected_codes = [EXTERNAL_TIMEOUT, PARTIAL_RESPONSE, STALE_REVISION]
        for verdict, expected_code in zip(attempts, expected_codes):
            self.assertEqual(verdict["status"], REJECTED)
            self.assertEqual(verdict["idempotency_key"], expected_key)
            self.assertEqual(code_of(verdict), [expected_code])
            self.assertFalse(verdict["state_advanced"])
            self.assertEqual(verdict["state_sequence"], 0)
        entries = ledger.evidence_for(expected_key)
        self.assertEqual(len(entries), 3)
        self.assertEqual([e["attempt"] for e in entries], [1, 2, 3])
        self.assertEqual([e["code"] for e in entries], expected_codes)
        self.assertTrue(all(not e["state_advanced"] for e in entries))
        self.assertTrue(all(e["state_sequence_before"] == 0 for e in entries))
        self.assertTrue(all(e["state_sequence_after"] == 0 for e in entries))
        self.assertEqual(ledger.state, VerifiedState(0, None, None, None, None))

    def test_clean_retry_after_failures_succeeds_then_replays_without_advance(self):
        corr = correction()
        ledger = CorrectionLedger()
        submit(ledger, corr, None)
        retried = submit(ledger, corr, applied())
        self.assertEqual(retried["status"], VERIFIED)
        self.assertEqual(retried["state_sequence"], 1)
        replayed = submit(ledger, corr, applied())
        self.assertEqual(replayed["status"], VERIFIED)
        self.assertTrue(replayed["replayed"])
        self.assertFalse(replayed["state_advanced"])
        self.assertEqual(replayed["state_sequence"], 1)
        self.assertEqual(ledger.state.sequence, 1)
        self.assertEqual(len(ledger.receipts), 1)
        entries = ledger.evidence_for(idempotency_key(corr))
        self.assertEqual([e["attempt"] for e in entries], [1, 2, 3])
        self.assertEqual([e["state_advanced"] for e in entries], [False, True, False])

    def test_replayed_correction_with_altered_source_digest_is_rejected(self):
        corr = correction()
        ledger = CorrectionLedger()
        submit(ledger, corr, applied())
        state_before = ledger.state
        altered = correction(digest=DB)
        verdict = submit(ledger, altered, None)
        self.assertEqual(verdict["status"], REJECTED)
        self.assertEqual(code_of(verdict), [ALTERED_REPLAY])
        self.assertEqual(verdict["idempotency_key"], idempotency_key(corr))
        self.assertEqual(verdict["state_sequence"], 1)
        self.assertIs(ledger.state, state_before)
        entries = ledger.evidence_for(idempotency_key(corr))
        self.assertEqual([e["code"] for e in entries], [None, ALTERED_REPLAY])

    def test_replayed_correction_with_altered_freshness_window_is_rejected(self):
        corr = correction()
        ledger = CorrectionLedger()
        submit(ledger, corr, applied())
        altered = correction(valid_at="2027-06-01T00:00:00Z")
        verdict = submit(ledger, altered, applied())
        self.assertEqual(verdict["status"], REJECTED)
        self.assertEqual(code_of(verdict), [ALTERED_REPLAY])
        self.assertEqual(ledger.state.sequence, 1)

    def test_replayed_correction_with_expired_freshness_window_is_rejected(self):
        corr = correction(valid_at=FRESH)
        ledger = CorrectionLedger()
        first = submit(ledger, corr, applied())
        self.assertEqual(first["status"], VERIFIED)
        later_reference = "2027-01-01T00:00:00Z"
        replay = submit(ledger, corr, applied(), ref=later_reference)
        self.assertEqual(replay["status"], REJECTED)
        self.assertEqual(code_of(replay), [FRESHNESS_EXPIRED])
        self.assertEqual(replay["state_sequence"], 1)
        self.assertEqual(ledger.state.sequence, 1)
        entries = ledger.evidence_for(idempotency_key(corr))
        self.assertEqual([e["code"] for e in entries], [None, FRESHNESS_EXPIRED])

    def test_changed_identity_fields_create_a_new_key_not_a_replay(self):
        ledger = CorrectionLedger()
        submit(ledger, correction(cid="corr:a"), applied("corr:a"))
        other_registry = registry(
            source("src:cfg", "r2", {"r2": DA}), source("src:other", "r2", {"r2": DA})
        )
        verdict = submit(
            ledger,
            correction(cid="corr:a", source="src:other"),
            applied("corr:a"),
            reg=other_registry,
        )
        self.assertEqual(verdict["status"], VERIFIED)
        self.assertEqual(verdict["state_sequence"], 2)
        self.assertNotEqual(verdict["idempotency_key"], idempotency_key(correction(cid="corr:a")))

    def test_retry_after_verification_failure_can_carry_a_corrected_payload(self):
        corr = correction(digest=DB)
        ledger = CorrectionLedger()
        first = submit(ledger, corr, applied())
        self.assertEqual(code_of(first), [DIGEST_MISMATCH])
        self.assertEqual(ledger.receipts, {})
        corrected = correction(digest=DA)
        second = submit(ledger, corrected, applied())
        self.assertEqual(second["status"], VERIFIED)
        self.assertEqual(second["idempotency_key"], idempotency_key(corr))
        self.assertEqual(ledger.state.sequence, 1)

    def test_replay_is_tolerated_when_external_echo_is_absent_or_matching(self):
        corr = correction()
        ledger = CorrectionLedger()
        submit(ledger, corr, applied(key=idempotency_key(corr)))
        for external in (applied(), applied(key=idempotency_key(corr))):
            with self.subTest(external=external):
                verdict = submit(ledger, corr, external)
                self.assertEqual(verdict["status"], VERIFIED)
                self.assertTrue(verdict["replayed"])
                self.assertEqual(ledger.state.sequence, 1)


class SourceAttestationTests(unittest.TestCase):
    def _reject(self, corr, reg):
        ledger = CorrectionLedger()
        verdict = submit(ledger, corr, applied(), reg=reg)
        self.assertEqual(verdict["status"], REJECTED)
        self.assertFalse(verdict["state_advanced"])
        self.assertEqual(ledger.state.sequence, 0)
        self.assertEqual(ledger.receipts, {})
        self.assertEqual(len(ledger.evidence), 1)
        return verdict

    def test_unknown_source_is_source_unattested(self):
        verdict = self._reject(
            correction(source="src:ghost"), registry(source("src:cfg", "r2", {"r2": DA}))
        )
        self.assertEqual(code_of(verdict), [SOURCE_UNATTESTED])

    def test_unknown_revision_is_revision_unattested(self):
        verdict = self._reject(
            correction(revision="r9"), registry(source("src:cfg", "r2", {"r2": DA}))
        )
        self.assertEqual(code_of(verdict), [REVISION_UNATTESTED])

    def test_stale_source_revision_is_rejected(self):
        verdict = self._reject(
            correction(revision="r1", digest=DB),
            registry(source("src:cfg", "r2", {"r1": DB, "r2": DA})),
        )
        self.assertEqual(code_of(verdict), [STALE_REVISION])

    def test_unattested_digest_is_rejected(self):
        verdict = self._reject(
            correction(), registry(source("src:cfg", "r2", {"r2": None}))
        )
        self.assertEqual(code_of(verdict), [DIGEST_UNATTESTED])

    def test_digest_mismatch_is_rejected(self):
        verdict = self._reject(correction(digest=DC), nominal_registry())
        self.assertEqual(code_of(verdict), [DIGEST_MISMATCH])

    def test_attestation_failure_never_advances_state_object(self):
        ledger = CorrectionLedger()
        state_before = ledger.state
        verdict = submit(ledger, correction(digest=DC), applied())
        self.assertEqual(code_of(verdict), [DIGEST_MISMATCH])
        self.assertIs(ledger.state, state_before)
        entry = ledger.evidence[0]
        self.assertEqual(entry["code"], DIGEST_MISMATCH)
        self.assertFalse(entry["state_advanced"])
        self.assertEqual(
            (entry["state_sequence_before"], entry["state_sequence_after"]), (0, 0)
        )


class VerifierHookTests(unittest.TestCase):
    def test_verifier_reported_verdict_passes_and_advances(self):
        verifier = RecordingVerifier(report=dict(VERIFIER_VERIFIED))
        ledger = CorrectionLedger(verifier=verifier)
        verdict = submit(ledger, correction(), applied())
        self.assertEqual(verdict["status"], VERIFIED)
        self.assertEqual(verdict["state_sequence"], 1)
        self.assertEqual(len(verifier.calls), 1)

    def test_verifier_rejection_records_negative_evidence_without_state_advance(self):
        verifier = RecordingVerifier(
            report={
                "status": "RECORD_REJECTED",
                "defects": [{"code": "DIGEST_MISMATCH"}, {"code": "MISSING_CITATION"}],
            }
        )
        ledger = CorrectionLedger(verifier=verifier)
        state_before = ledger.state
        verdict = submit(ledger, correction(), applied())
        self.assertEqual(verdict["status"], REJECTED)
        self.assertEqual(code_of(verdict), [VERIFIER_REJECTED])
        self.assertIn("2 defect(s)", verdict["defects"][0]["detail"])
        self.assertIn("DIGEST_MISMATCH", verdict["defects"][0]["detail"])
        self.assertIs(ledger.state, state_before)
        self.assertEqual(ledger.receipts, {})
        self.assertEqual(ledger.evidence[0]["code"], VERIFIER_REJECTED)

    def test_verifier_exception_fails_closed(self):
        verifier = RecordingVerifier(error=ValueError("boom"))
        ledger = CorrectionLedger(verifier=verifier)
        state_before = ledger.state
        verdict = submit(ledger, correction(), applied())
        self.assertEqual(verdict["status"], REJECTED)
        self.assertEqual(code_of(verdict), [VERIFIER_ERROR])
        self.assertEqual(verdict["defects"][0]["detail"], "ValueError raised during verification")
        self.assertIs(ledger.state, state_before)
        self.assertEqual(ledger.receipts, {})
        self.assertEqual(len(verifier.calls), 1)

    def test_malformed_verifier_reports_are_refused(self):
        for report in ([], None, "ok", 42, {"defects": []}, {"status": None}):
            with self.subTest(report=report):
                verifier = RecordingVerifier(report=report)
                ledger = CorrectionLedger(verifier=verifier)
                verdict = submit(ledger, correction(), applied())
                expected = VERIFIER_REJECTED if report == {"status": None} else VERIFIER_MALFORMED
                self.assertEqual(code_of(verdict), [expected])
                self.assertFalse(verdict["state_advanced"])
                self.assertEqual(ledger.state.sequence, 0)

    def test_verifier_is_not_called_when_earlier_gates_fail(self):
        verifier = RecordingVerifier(report=dict(VERIFIER_VERIFIED))
        ledger = CorrectionLedger(verifier=verifier)
        corr = correction()
        submit(ledger, corr, applied(), reg=registry(source("src:cfg", "r2", {"r2": None})))
        self.assertEqual(len(verifier.calls), 0)
        submit(ledger, corr, None)
        self.assertEqual(len(verifier.calls), 0)
        submit(ledger, corr, {"status": "pending", "correction": "corr:v27-1"})
        self.assertEqual(len(verifier.calls), 0)
        verdict = submit(ledger, corr, applied())
        self.assertEqual(verdict["status"], VERIFIED)
        self.assertEqual(len(verifier.calls), 1)

    def test_verifier_is_not_called_on_idempotent_replay(self):
        verifier = RecordingVerifier(report=dict(VERIFIER_VERIFIED))
        ledger = CorrectionLedger(verifier=verifier)
        corr = correction()
        submit(ledger, corr, applied())
        replay = submit(ledger, corr, applied())
        self.assertTrue(replay["replayed"])
        self.assertEqual(len(verifier.calls), 1)

    def test_verifier_receives_the_original_inputs_unmutated(self):
        verifier = RecordingVerifier(report=dict(VERIFIER_VERIFIED))
        ledger = CorrectionLedger(verifier=verifier)
        corr = correction()
        reg = nominal_registry()
        corr_before, reg_before = copy.deepcopy(corr), copy.deepcopy(reg)
        submit(ledger, corr, applied(), reg=reg)
        self.assertEqual(verifier.calls, [(corr_before, reg_before)])
        self.assertEqual(corr, corr_before)
        self.assertEqual(reg, reg_before)

    def test_non_callable_verifier_is_refused(self):
        with self.assertRaises(TypeError):
            CorrectionLedger(verifier="verify")


class EvidenceAndStateTests(unittest.TestCase):
    def test_failed_verification_records_evidence_and_keeps_the_state_object(self):
        ledger = CorrectionLedger()
        state_before = ledger.state
        verdict = submit(ledger, correction(digest=DC), applied())
        self.assertEqual(verdict["status"], REJECTED)
        self.assertIs(ledger.state, state_before)
        self.assertEqual(ledger.state.sequence, 0)
        entry = ledger.evidence[0]
        self.assertEqual(
            set(entry),
            {
                "index",
                "idempotency_key",
                "correction",
                "outcome",
                "code",
                "state_sequence_before",
                "state_sequence_after",
                "state_advanced",
                "attempt",
                "reference_time",
            },
        )
        self.assertEqual(entry["index"], 0)
        self.assertEqual(entry["attempt"], 1)
        self.assertEqual(entry["correction"], "corr:v27-1")
        self.assertEqual(entry["outcome"], REJECTED)

    def test_evidence_for_unknown_key_is_empty(self):
        ledger = CorrectionLedger()
        submit(ledger, correction(), applied())
        self.assertEqual(ledger.evidence_for("f" * 64), ())

    def test_evidence_property_returns_defensive_copies(self):
        ledger = CorrectionLedger()
        submit(ledger, correction(), applied())
        entries = ledger.evidence
        entries[0]["code"] = "TAMPERED"
        ledger.receipts.clear()
        self.assertNotEqual(ledger.evidence[0]["code"], "TAMPERED")
        self.assertEqual(len(ledger.receipts), 1)

    def test_state_is_frozen_and_comparable(self):
        ledger = CorrectionLedger()
        state = ledger.state
        with self.assertRaises(FrozenInstanceError):
            state.sequence = 5
        self.assertEqual(state, VerifiedState(0, None, None, None, None))
        self.assertNotEqual(state, VerifiedState(1, None, None, None, None))

    def test_evidence_records_attempt_numbers_per_key(self):
        ledger = CorrectionLedger()
        corr_a = correction(cid="corr:a")
        corr_b = correction(cid="corr:b")
        submit(ledger, corr_a, None)
        submit(ledger, corr_b, None)
        submit(ledger, corr_a, None)
        self.assertEqual(
            [e["attempt"] for e in ledger.evidence_for(idempotency_key(corr_a))], [1, 2]
        )
        self.assertEqual(
            [e["attempt"] for e in ledger.evidence_for(idempotency_key(corr_b))], [1]
        )

    def test_sequence_only_increases_on_verified_outcomes(self):
        ledger = CorrectionLedger()
        outcomes = [
            submit(ledger, correction(cid="corr:a"), None)["state_sequence"],
            submit(ledger, correction(cid="corr:b"), None)["state_sequence"],
            submit(ledger, correction(cid="corr:c"), applied("corr:c"))["state_sequence"],
            submit(ledger, correction(cid="corr:d", digest=DC), applied("corr:d"))["state_sequence"],
        ]
        self.assertEqual(outcomes, [0, 0, 1, 1])
        self.assertEqual(ledger.state.sequence, 1)


class StructuralAdmissionTests(unittest.TestCase):
    def _reason(self, corr, reg=None, ref=REF):
        with self.assertRaises(InvalidCorrection) as ctx:
            submit(CorrectionLedger(), corr, applied(), reg=reg, ref=ref)
        return ctx.exception.reason

    def test_correction_key_set_is_exact(self):
        good = correction()
        missing = dict(good)
        del missing["digest"]
        self.assertEqual(self._reason(missing), "MALFORMED_CORRECTION")
        self.assertEqual(self._reason(good | {"extra": 1}), "MALFORMED_CORRECTION")

    def test_correction_must_be_a_mapping(self):
        for bad in (None, "corr", [], 42, True):
            with self.subTest(bad=bad):
                self.assertEqual(self._reason(bad), "MALFORMED_CORRECTION")

    def test_identifiers_are_strict(self):
        for field, bad in (
            ("cid", ""),
            ("cid", "has space"),
            ("cid", "x" * 97),
            ("cid", 123),
            ("source", None),
            ("source", "bad fam"),
            ("revision", "-leading"),
        ):
            with self.subTest(field=field, bad=bad):
                self.assertEqual(self._reason(correction(**{field: bad})), "MALFORMED_CORRECTION")

    def test_digest_format_is_strict_lowercase_sha256(self):
        for bad in ("A" * 64, "a" * 63, "a" * 65, "z" * 64, 123, None):
            with self.subTest(digest=bad):
                self.assertEqual(self._reason(correction(digest=bad)), "MALFORMED_CORRECTION")

    def test_registry_shape_is_validated(self):
        good = correction()
        bad_registries = [
            {"entries": []},
            {"sources": "nope"},
            {"sources": [{"source": "bad fam"}]},
            {"sources": [{"source": "src:a", "current_revision": 5}]},
            {"sources": [{"source": "src:a", "revisions": []}]},
            {"sources": [{"source": "src:a", "revisions": {"r1": "nope"}}]},
            {"sources": [{"source": "src:a", "revisions": {"bad fam": DA}}]},
            {"sources": [{"source": "src:a", "rights": "ACTIVE"}]},
        ]
        for bad in bad_registries:
            with self.subTest(bad=bad):
                self.assertEqual(self._reason(good, reg=bad), "MALFORMED_REGISTRY")
        duplicate = registry(
            source("src:a", "r2", {"r2": DA}), source("src:a", "r2", {"r2": DB})
        )
        self.assertEqual(self._reason(good, reg=duplicate), "DUPLICATE_IDENTITY")

    def test_registry_source_count_is_bounded(self):
        sources = [
            source(f"src:{i}", "r1", {"r1": DA}) for i in range(MAX_SOURCES + 1)
        ]
        self.assertEqual(self._reason(correction(), reg=registry(*sources)), "MALFORMED_REGISTRY")

    def test_admission_failure_leaves_the_ledger_untouched(self):
        ledger = CorrectionLedger()
        with self.assertRaises(InvalidCorrection):
            ledger.submit(
                {"correction": "corr:v27-1"},
                applied(),
                registry=nominal_registry(),
                reference_time=REF,
            )
        self.assertEqual(ledger.evidence, ())
        self.assertEqual(ledger.state, VerifiedState(0, None, None, None, None))
        with self.assertRaises(InvalidCorrection):
            ledger.submit(
                correction(digest="A" * 64),
                applied(),
                registry=nominal_registry(),
                reference_time=REF,
            )
        self.assertEqual(ledger.evidence, ())
        self.assertEqual(ledger.receipts, {})

    def test_invalid_record_exposes_reason_and_detail(self):
        with self.assertRaises(InvalidCorrection) as ctx:
            idempotency_key({"correction": "corr:v27-1"})
        err = ctx.exception
        self.assertIsInstance(err, ValueError)
        self.assertEqual(err.reason, "MALFORMED_CORRECTION")
        self.assertIn("MALFORMED_CORRECTION", str(err))


class LedgerBoundsTests(unittest.TestCase):
    def test_evidence_cap_boundary(self):
        ledger = CorrectionLedger()
        corr = correction()
        for _ in range(MAX_EVIDENCE):
            self.assertEqual(submit(ledger, corr, None)["status"], REJECTED)
        self.assertEqual(len(ledger.evidence), MAX_EVIDENCE)
        with self.assertRaises(LedgerFull) as ctx:
            submit(ledger, corr, applied())
        self.assertEqual(ctx.exception.reason, "EVIDENCE_FULL")
        self.assertEqual(ledger.state.sequence, 0)
        self.assertEqual(len(ledger.evidence), MAX_EVIDENCE)

    def test_receipts_cap_boundary(self):
        ledger = CorrectionLedger()
        for i in range(MAX_RECEIPTS):
            verdict = submit(
                ledger, correction(cid=f"corr:{i}"), applied(f"corr:{i}")
            )
            self.assertEqual(verdict["status"], VERIFIED)
        self.assertEqual(len(ledger.receipts), MAX_RECEIPTS)
        self.assertEqual(ledger.state.sequence, MAX_RECEIPTS)
        evidence_before = len(ledger.evidence)
        with self.assertRaises(LedgerFull) as ctx:
            submit(ledger, correction(cid="corr:overflow"), applied("corr:overflow"))
        self.assertEqual(ctx.exception.reason, "RECEIPTS_FULL")
        self.assertEqual(ledger.state.sequence, MAX_RECEIPTS)
        self.assertEqual(ledger.state.correction, f"corr:{MAX_RECEIPTS - 1}")
        self.assertEqual(len(ledger.receipts), MAX_RECEIPTS)
        self.assertEqual(len(ledger.evidence), evidence_before)

    def test_receipts_cap_does_not_block_idempotent_replay(self):
        ledger = CorrectionLedger()
        first = correction(cid="corr:0")
        for i in range(MAX_RECEIPTS):
            submit(ledger, correction(cid=f"corr:{i}"), applied(f"corr:{i}"))
        replay = submit(ledger, first, applied("corr:0"))
        self.assertEqual(replay["status"], VERIFIED)
        self.assertTrue(replay["replayed"])
        self.assertEqual(ledger.state.sequence, MAX_RECEIPTS)

    def test_receipts_cap_allows_failures_of_new_keys(self):
        ledger = CorrectionLedger()
        for i in range(MAX_RECEIPTS):
            submit(ledger, correction(cid=f"corr:{i}"), applied(f"corr:{i}"))
        verdict = submit(
            ledger, correction(cid="corr:new", digest=DC), applied("corr:new")
        )
        self.assertEqual(verdict["status"], REJECTED)
        self.assertEqual(code_of(verdict), [DIGEST_MISMATCH])


class DeterminismAndImmutabilityTests(unittest.TestCase):
    def test_identical_scenarios_produce_identical_verdicts_and_evidence(self):
        def scenario():
            ledger = CorrectionLedger()
            corr = correction()
            verdicts = [
                submit(ledger, corr, None),
                submit(ledger, corr, {"status": "pending", "correction": "corr:v27-1"}),
                submit(ledger, corr, applied()),
                submit(ledger, corr, applied()),
            ]
            return verdicts, ledger.evidence

        first_verdicts, first_evidence = scenario()
        second_verdicts, second_evidence = scenario()
        self.assertEqual(
            json.dumps(first_verdicts, sort_keys=True), json.dumps(second_verdicts, sort_keys=True)
        )
        self.assertEqual(
            json.dumps(first_evidence, sort_keys=True), json.dumps(second_evidence, sort_keys=True)
        )

    def test_verdicts_are_json_serializable(self):
        for verdict in (
            submit(CorrectionLedger(), correction(), applied()),
            submit(CorrectionLedger(), correction(), None),
            submit(CorrectionLedger(), correction(), {"status": "pending"}),
            submit(CorrectionLedger(), correction(digest=DC), applied()),
        ):
            with self.subTest(status=verdict["status"]):
                self.assertEqual(json.loads(json.dumps(verdict)), verdict)

    def test_inputs_are_not_mutated(self):
        verifier = RecordingVerifier(report=dict(VERIFIER_VERIFIED))
        ledger = CorrectionLedger(verifier=verifier)
        corr = correction()
        reg = nominal_registry()
        external = applied(key=idempotency_key(corr))
        snapshots = copy.deepcopy((corr, reg, external))
        submit(ledger, corr, external, reg=reg)
        self.assertEqual((corr, reg, external), snapshots)

    def test_reference_time_is_normalized_in_state_and_evidence(self):
        ledger = CorrectionLedger()
        verdict = submit(
            ledger,
            correction(),
            applied(),
            ref=datetime(2026, 12, 26, 12, 0, 0, tzinfo=timezone(timedelta(hours=1))),
        )
        self.assertEqual(verdict["status"], VERIFIED)
        self.assertEqual(ledger.state.reference_time, "2026-12-26T11:00:00Z")
        self.assertEqual(ledger.evidence[0]["reference_time"], "2026-12-26T11:00:00Z")

    def test_multiple_failures_accumulate_deterministic_evidence_indices(self):
        ledger = CorrectionLedger()
        for _ in range(5):
            submit(ledger, correction(), None)
        self.assertEqual([e["index"] for e in ledger.evidence], [0, 1, 2, 3, 4])
        self.assertEqual(len(ledger.receipts), 0)
        self.assertEqual(ledger.state.sequence, 0)


if __name__ == "__main__":
    unittest.main()
