"""Tests for the V27-M01 crash-safe rollback / recovery ledger (M01).

Dimensions map 1:1 to the SFD acceptance lists:

* D1 nominal -- interrupted release apply restarts from the last committed
  ledger entry and restores the prior release without duplicate side effects.
* D2 nominal -- rollback rejects a mismatched manifest digest and leaves the
  active release and the ledger unchanged.
* D3 negative -- a corrupt or truncated recovery journal fails closed with a
  stable error and no partial rollback.
* D4 negative -- repeated rollback requests for the same release are
  idempotent and never mutate state twice.
* D5 contract -- canonical JSON/hash helpers, round-trip, stable payloads,
  typed errors, zero network/process/file effects (pure stdlib only).
* B  boundary -- empty journal, first apply with no prior release, seq/hash
  chain edges, interrupted apply with no prior active release.

DEV_CANDIDATE_ONLY: local fixture tests only, no product/native qualification.
"""
from __future__ import annotations

import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_crash_safe_rollback_recovery as rec  # noqa: E402


def _ledger():
    """Two-release fixture: r1 (stable) and r2 (new candidate)."""
    m1 = {"release": "r1", "files": ["a.py"]}
    m2 = {"release": "r2", "files": ["a.py", "b.py"]}
    d1 = rec.manifest_digest(m1)
    d2 = rec.manifest_digest(m2)
    ledger = rec.RecoveryLedger(
        "",
        releases={"r1": d1, "r2": d2},
    )
    ledger.apply("r1", m1)
    return ledger, m1, m2, d1, d2


class ApplyNominalTests(unittest.TestCase):
    """Nominal baseline: apply is crash-safe and effect-once."""

    def test_first_apply_commits_begin_and_commit_records(self):
        ledger, m1, _m2, d1, _d2 = _ledger()
        result = ledger.apply("r2", m2 := {"release": "r2", "files": ["a.py", "b.py"]})
        kinds = [e.kind for e in ledger.entries]
        self.assertEqual(
            kinds,
            [
                rec.KIND_APPLY_BEGIN, rec.KIND_EFFECT, rec.KIND_APPLY_COMMIT,
                rec.KIND_APPLY_BEGIN, rec.KIND_EFFECT, rec.KIND_APPLY_COMMIT,
            ],
        )
        self.assertTrue(result.applied)
        self.assertEqual(ledger.active_release, "r2")
        self.assertEqual(d1, rec.manifest_digest({"release": "r1", "files": ["a.py"]}))
        # Journal round-trips through strict parsing.
        again = rec.RecoveryLedger(
            ledger.journal_text,
            releases={"r1": d1, "r2": rec.manifest_digest(m2)},
        )
        self.assertEqual(again.active_release, "r2")
        self.assertEqual(again.journal_text, ledger.journal_text)

    def test_apply_with_wrong_manifest_is_rejected_before_any_record(self):
        ledger, _m1, _m2, _d1, _d2 = _ledger()
        before = ledger.journal_text
        with self.assertRaises(rec.RecoveryError) as ctx:
            ledger.apply("r1", {"release": "r1", "files": ["tampered"]})
        self.assertEqual(ctx.exception.reason, rec.REASON_MANIFEST_DIGEST_MISMATCH)
        self.assertEqual(ledger.journal_text, before)

    def test_apply_of_already_active_release_is_noop(self):
        ledger, m1, _m2, _d1, _d2 = _ledger()
        before = ledger.journal_text
        result = ledger.apply("r1", m1)
        self.assertFalse(result.applied)
        self.assertEqual(ledger.journal_text, before)

    def test_applying_unknown_release_raises_stable_reason(self):
        ledger, _m1, _m2, _d1, _d2 = _ledger()
        with self.assertRaises(rec.RecoveryError) as ctx:
            ledger.apply("r9", {"release": "r9"})
        self.assertEqual(ctx.exception.reason, rec.REASON_UNKNOWN_RELEASE)


class InterruptedApplyRecoveryTests(unittest.TestCase):
    """D1 nominal: resume from last committed entry, no duplicate effects."""

    def _interrupted(self):
        """Build a ledger whose r2 apply crashed after begin + effect."""
        m1 = {"release": "r1", "files": ["a.py"]}
        m2 = {"release": "r2", "files": ["a.py", "b.py"]}
        d1, d2 = rec.manifest_digest(m1), rec.manifest_digest(m2)
        ledger = rec.RecoveryLedger("", releases={"r1": d1, "r2": d2})
        ledger.apply("r1", m1)
        # Crash simulation: replay a journal that stops mid-transaction.
        entries = list(ledger.entries)
        entries.append(
            rec.JournalEntry.build(
                seq=len(entries) + 1,
                kind=rec.KIND_APPLY_BEGIN,
                release="r2",
                manifest=d2,
                prev=entries[-1].entry_sha256,
            )
        )
        entries.append(
            rec.JournalEntry.build(
                seq=len(entries) + 1,
                kind=rec.KIND_EFFECT,
                release="r2",
                manifest=d2,
                prev=entries[-1].entry_sha256,
                effect="apply:r2",
            )
        )
        text = rec.dump_journal(entries)
        reopened = rec.RecoveryLedger(text, releases={"r1": d1, "r2": d2})
        return reopened, m1, m2, d1, d2

    def test_interrupted_apply_is_detected_and_resumes_from_last_commit(self):
        ledger, m1, m2, d1, d2 = self._interrupted()
        self.assertTrue(ledger.open_transaction)
        # Before resume the active release is still the last committed one.
        self.assertEqual(ledger.active_release, "r1")
        result = ledger.resume()
        self.assertIsNotNone(result)
        self.assertEqual(result.release, "r2")
        self.assertEqual(result.restored, "r1")
        self.assertEqual(ledger.active_release, "r1")
        self.assertFalse(ledger.open_transaction)
        # No partial apply state leaked: the release never committed.
        self.assertEqual(ledger.active_release, "r1")
        # The effect record written before the crash stays committed exactly
        # once (it is reused verbatim on re-apply, never duplicated).
        effect_records = [
            e for e in ledger.entries
            if e.kind == rec.KIND_EFFECT and e.effect == "apply:r2"
        ]
        self.assertEqual(len(effect_records), 1)

    def test_reapply_after_resume_commits_exactly_once(self):
        ledger, m1, m2, d1, d2 = self._interrupted()
        ledger.resume()
        result = ledger.apply("r2", m2)
        self.assertTrue(result.applied)
        # The crash happened after the effect record was written, so the
        # replayed apply reuses it instead of committing it a second time.
        self.assertEqual(result.effects_committed, ())
        count = sum(
            1 for e in ledger.entries
            if e.kind == rec.KIND_EFFECT and e.effect == "apply:r2"
        )
        self.assertEqual(count, 1)
        self.assertEqual(ledger.active_release, "r2")
        # Re-reopening the resumed journal yields identical state.
        reopened = rec.RecoveryLedger(
            ledger.journal_text,
            releases={"r1": d1, "r2": d2},
        )
        self.assertEqual(reopened.active_release, "r2")
        self.assertFalse(reopened.open_transaction)

    def test_resume_of_clean_ledger_is_noop(self):
        ledger, _m1, _m2, _d1, _d2 = _ledger()
        before = ledger.journal_text
        self.assertIsNone(ledger.resume())
        self.assertEqual(ledger.journal_text, before)

    def test_resume_with_no_prior_release_restores_empty_state(self):
        m2 = {"release": "r2", "files": ["b.py"]}
        d2 = rec.manifest_digest(m2)
        entries = [
            rec.JournalEntry.build(
                seq=1, kind=rec.KIND_APPLY_BEGIN, release="r2",
                manifest=d2, prev=rec.genesis_prev(),
            ),
            rec.JournalEntry.build(
                seq=2, kind=rec.KIND_EFFECT, release="r2",
                manifest=d2, prev=rec.JournalEntry.build(
                    1, rec.KIND_APPLY_BEGIN, "r2", d2, rec.genesis_prev()
                ).entry_sha256,
                effect="apply:r2",
            ),
        ]
        ledger = rec.RecoveryLedger(rec.dump_journal(entries), releases={"r2": d2})
        self.assertIsNone(ledger.active_release)
        result = ledger.resume()
        self.assertEqual(result.release, "r2")
        self.assertEqual(result.restored, "")
        self.assertIsNone(ledger.active_release)


class ManifestDigestRejectionTests(unittest.TestCase):
    """D2 nominal: mismatched manifest digest rejected, state unchanged."""

    def test_rollback_rejects_mismatched_manifest_digest(self):
        ledger, _m1, _m2, _d1, _d2 = _ledger()
        ledger.apply("r2", {"release": "r2", "files": ["a.py", "b.py"]})
        before_journal = ledger.journal_text
        before_active = ledger.active_release
        before_len = len(ledger.entries)
        with self.assertRaises(rec.RecoveryError) as ctx:
            ledger.rollback("r2", {"release": "r2", "files": ["evil.py"]})
        self.assertEqual(ctx.exception.reason, rec.REASON_MANIFEST_DIGEST_MISMATCH)
        self.assertEqual(ledger.journal_text, before_journal)
        self.assertEqual(ledger.active_release, before_active)
        self.assertEqual(len(ledger.entries), before_len)

    def test_rollback_accepts_matching_manifest_digest(self):
        ledger, m1, m2, _d1, _d2 = _ledger()
        ledger.apply("r2", m2)
        result = ledger.rollback("r2", m2)
        self.assertTrue(result.applied)
        self.assertEqual(result.restored, "r1")
        self.assertEqual(ledger.active_release, "r1")

    def test_rollback_without_manifest_matches_registered_release(self):
        ledger, _m1, m2, _d1, _d2 = _ledger()
        ledger.apply("r2", m2)
        result = ledger.rollback("r2")
        self.assertTrue(result.applied)
        self.assertEqual(ledger.active_release, "r1")

    def test_manifest_digest_is_deterministic_and_order_independent(self):
        a = rec.manifest_digest({"b": 1, "a": [1, 2]})
        b = rec.manifest_digest({"a": [1, 2], "b": 1})
        self.assertEqual(a, b)
        self.assertNotEqual(a, rec.manifest_digest({"a": [1, 2], "b": 2}))


class CorruptJournalTests(unittest.TestCase):
    """D3 negative: corrupt journal fails closed with a stable error."""

    def _crash_journal(self):
        ledger, m1, m2, d1, d2 = _ledger()
        ledger.apply("r2", m2)
        return ledger, d1, d2

    def test_modified_record_hash_is_rejected(self):
        ledger, d1, d2 = self._crash_journal()
        lines = ledger.journal_text.splitlines(keepends=True)
        record = json.loads(lines[0])
        record["release"] = "r9"  # tamper with the payload only
        lines[0] = json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n"
        with self.assertRaises(rec.RecoveryError) as ctx:
            rec.parse_journal("".join(lines))
        self.assertEqual(ctx.exception.reason, rec.REASON_JOURNAL_CORRUPT)

    def test_seq_gap_is_rejected(self):
        ledger, _d1, _d2 = self._crash_journal()
        lines = ledger.journal_text.splitlines(keepends=True)
        del lines[1]
        with self.assertRaises(rec.RecoveryError) as ctx:
            rec.parse_journal("".join(lines))
        self.assertEqual(ctx.exception.reason, rec.REASON_JOURNAL_CORRUPT)

    def test_broken_hash_chain_is_rejected(self):
        ledger, _d1, _d2 = self._crash_journal()
        lines = ledger.journal_text.splitlines(keepends=True)
        record = json.loads(lines[2])
        record["prev"] = rec.digest(b"not-the-chain")  # valid hex, wrong chain
        lines[2] = json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n"
        with self.assertRaises(rec.RecoveryError) as ctx:
            rec.parse_journal("".join(lines))
        self.assertEqual(ctx.exception.reason, rec.REASON_JOURNAL_CORRUPT)
        self.assertIn("chain", str(ctx.exception))

    def test_invalid_json_mid_journal_is_corrupt(self):
        ledger, _d1, _d2 = self._crash_journal()
        text = ledger.journal_text
        broken = text.replace("\n", "{oops}\n", 1)
        with self.assertRaises(rec.RecoveryError) as ctx:
            rec.parse_journal(broken)
        self.assertEqual(ctx.exception.reason, rec.REASON_JOURNAL_CORRUPT)

    def test_unknown_kind_is_corrupt(self):
        ledger, _d1, _d2 = self._crash_journal()
        lines = ledger.journal_text.splitlines(keepends=True)
        record = json.loads(lines[0])
        record["kind"] = "self_destruct"
        with self.assertRaises(rec.RecoveryError) as ctx:
            rec.parse_journal(json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n")
        self.assertEqual(ctx.exception.reason, rec.REASON_JOURNAL_CORRUPT)

    def test_commit_without_begin_is_corrupt(self):
        m1 = {"release": "r1"}
        d1 = rec.manifest_digest(m1)
        entry = rec.JournalEntry.build(
            seq=1, kind=rec.KIND_APPLY_COMMIT, release="r1",
            manifest=d1, prev=rec.genesis_prev(),
        )
        with self.assertRaises(rec.RecoveryError) as ctx:
            rec.RecoveryLedger(rec.dump_journal([entry]), releases={"r1": d1})
        self.assertEqual(ctx.exception.reason, rec.REASON_JOURNAL_CORRUPT)

    def test_duplicate_effect_is_corrupt(self):
        m1 = {"release": "r1"}
        d1 = rec.manifest_digest(m1)
        entries = [
            rec.JournalEntry.build(
                seq=1, kind=rec.KIND_APPLY_BEGIN, release="r1",
                manifest=d1, prev=rec.genesis_prev(),
            ),
        ]
        e1 = entries[0]
        e2 = rec.JournalEntry.build(
            seq=2, kind=rec.KIND_EFFECT, release="r1", manifest=d1,
            prev=e1.entry_sha256, effect="apply:r1",
        )
        e3 = rec.JournalEntry.build(
            seq=3, kind=rec.KIND_EFFECT, release="r1", manifest=d1,
            prev=e2.entry_sha256, effect="apply:r1",  # same effect twice
        )
        with self.assertRaises(rec.RecoveryError) as ctx:
            rec.RecoveryLedger(rec.dump_journal([e1, e2, e3]), releases={"r1": d1})
        self.assertEqual(ctx.exception.reason, rec.REASON_JOURNAL_CORRUPT)

    def test_corrupt_journal_never_yields_partial_rollback(self):
        """Fail closed: the constructor raises before any operation exists."""
        ledger, d1, d2 = self._crash_journal()
        good = ledger.journal_text
        tampered = good.replace("\n", "", 1)  # merge two records -> corrupt
        with self.assertRaises(rec.RecoveryError) as ctx:
            rec.RecoveryLedger(tampered, releases={"r1": d1, "r2": d2})
        self.assertEqual(ctx.exception.reason, rec.REASON_JOURNAL_CORRUPT)
        # The pristine journal still opens: nothing was mutated in place.
        self.assertEqual(rec.parse_journal(good)[-1].kind, rec.KIND_APPLY_COMMIT)

    def test_blanked_journal_content_is_rejected(self):
        with self.assertRaises(rec.RecoveryError) as ctx:
            rec.parse_journal("\n")
        self.assertEqual(ctx.exception.reason, rec.REASON_JOURNAL_CORRUPT)

    def test_non_utf8_bytes_are_rejected(self):
        with self.assertRaises(rec.RecoveryError) as ctx:
            rec.parse_journal(b"\xff\xfe not utf8 \n")
        self.assertEqual(ctx.exception.reason, rec.REASON_JOURNAL_CORRUPT)


class TruncatedJournalTests(unittest.TestCase):
    """D3 negative: truncated journal fails closed with a stable error."""

    def test_missing_final_newline_is_truncated(self):
        ledger, _m1, _m2, _d1, _d2 = _ledger()
        text = ledger.journal_text.rstrip("\n")
        with self.assertRaises(rec.RecoveryError) as ctx:
            rec.parse_journal(text)
        self.assertEqual(ctx.exception.reason, rec.REASON_JOURNAL_TRUNCATED)

    def test_half_written_final_record_is_truncated(self):
        ledger, _m1, _m2, _d1, _d2 = _ledger()
        text = ledger.journal_text
        with self.assertRaises(rec.RecoveryError) as ctx:
            rec.parse_journal(text + '{"seq":99,"kind":"eff')
        self.assertEqual(ctx.exception.reason, rec.REASON_JOURNAL_TRUNCATED)

    def test_truncated_journal_cannot_construct_a_ledger(self):
        ledger, _m1, _m2, d1, d2 = _ledger()
        with self.assertRaises(rec.RecoveryError) as ctx:
            rec.RecoveryLedger(ledger.journal_text.rstrip("\n"), releases={"r1": d1, "r2": d2})
        self.assertEqual(ctx.exception.reason, rec.REASON_JOURNAL_TRUNCATED)

    def test_stable_error_is_reported_twice_identically(self):
        text = '{"seq":1,"kind":"apply_begin"'
        reasons = []
        for _ in range(2):
            with self.assertRaises(rec.RecoveryError) as ctx:
                rec.parse_journal(text)
            reasons.append(ctx.exception.reason)
        self.assertEqual(reasons[0], reasons[1])
        self.assertEqual(reasons[0], rec.REASON_JOURNAL_TRUNCATED)


class IdempotentRollbackTests(unittest.TestCase):
    """D4 negative: repeated rollback never mutates state twice."""

    def _rolled_back(self):
        ledger, m1, m2, d1, d2 = _ledger()
        ledger.apply("r2", m2)
        first = ledger.rollback("r2", m2)
        return ledger, m1, m2, d1, d2, first

    def test_repeated_rollback_is_a_noop(self):
        ledger, _m1, _m2, _d1, _d2, first = self._rolled_back()
        self.assertTrue(first.applied)
        snapshot = ledger.journal_text
        second = ledger.rollback("r2")
        self.assertFalse(second.applied)
        self.assertTrue(second.already_rolled_back)
        self.assertEqual(ledger.journal_text, snapshot)
        third = ledger.rollback("r2", _m2)
        self.assertTrue(third.already_rolled_back)
        self.assertEqual(ledger.journal_text, snapshot)

    def test_rollback_effect_is_committed_exactly_once(self):
        ledger, _m1, _m2, _d1, _d2, _first = self._rolled_back()
        count = sum(
            1 for e in ledger.entries
            if e.kind == rec.KIND_EFFECT and e.effect == "rollback:r2"
        )
        self.assertEqual(count, 1)
        self.assertIn("rollback:r2", ledger.effects_committed)

    def test_rollback_replay_across_crash_is_idempotent(self):
        ledger, _m1, _m2, d1, d2, _first = self._rolled_back()
        reopened = rec.RecoveryLedger(ledger.journal_text, releases={"r1": d1, "r2": d2})
        self.assertEqual(reopened.active_release, "r1")
        result = reopened.rollback("r2")
        self.assertTrue(result.already_rolled_back)
        self.assertEqual(reopened.journal_text, ledger.journal_text)

    def test_rollback_of_registered_but_non_active_release_is_refused(self):
        ledger, _m1, _m2, _d1, _d2, _first = self._rolled_back()
        ledger.register_release("r3", {"release": "r3", "files": ["c.py"]})
        before = ledger.journal_text
        with self.assertRaises(rec.RecoveryError) as ctx:
            ledger.rollback("r3")
        self.assertEqual(ctx.exception.reason, rec.REASON_UNKNOWN_RELEASE)
        self.assertEqual(ledger.journal_text, before)
        # The active release after rollback still accepts rollback requests.
        self.assertEqual(ledger.active_release, "r1")

    def test_rollback_of_unknown_release_is_refused(self):
        ledger, *_ = self._rolled_back()
        with self.assertRaises(rec.RecoveryError) as ctx:
            ledger.rollback("r99")
        self.assertEqual(ctx.exception.reason, rec.REASON_UNKNOWN_RELEASE)


class InterruptedRollbackFailsClosedTests(unittest.TestCase):
    """A rollback interrupted mid-transaction never silently completes."""

    def test_open_rollback_transaction_fails_closed_on_reopen(self):
        m1 = {"release": "r1", "files": ["a.py"]}
        d1 = rec.manifest_digest(m1)
        entries = [
            rec.JournalEntry.build(1, rec.KIND_APPLY_BEGIN, "r1", d1, rec.genesis_prev()),
        ]
        entries.append(
            rec.JournalEntry.build(2, rec.KIND_EFFECT, "r1", d1,
                                   entries[-1].entry_sha256, effect="apply:r1")
        )
        entries.append(
            rec.JournalEntry.build(3, rec.KIND_APPLY_COMMIT, "r1", d1,
                                   entries[-1].entry_sha256)
        )
        # Crash after rollback_begin and before its commit record.
        entries.append(
            rec.JournalEntry.build(4, rec.KIND_ROLLBACK_BEGIN, "r1", d1,
                                   entries[-1].entry_sha256, restore="")
        )
        text = rec.dump_journal(entries)
        with self.assertRaises(rec.RecoveryError) as ctx:
            rec.RecoveryLedger(text, releases={"r1": d1})
        self.assertEqual(ctx.exception.reason, rec.REASON_JOURNAL_CORRUPT)
        self.assertIn("rollback", str(ctx.exception))
        # The parse itself is structurally valid: the failure is explicit.
        self.assertEqual(len(rec.parse_journal(text)), 4)

    def test_operation_while_transaction_open_is_refused(self):
        m2 = {"release": "r2"}
        d2 = rec.manifest_digest(m2)
        begin = rec.JournalEntry.build(1, rec.KIND_APPLY_BEGIN, "r2", d2, rec.genesis_prev())
        ledger = rec.RecoveryLedger(rec.dump_journal([begin]), releases={"r2": d2})
        self.assertTrue(ledger.open_transaction)
        with self.assertRaises(rec.RecoveryError) as ctx:
            ledger.rollback("r2")
        self.assertEqual(ctx.exception.reason, rec.REASON_INVALID_ARGUMENT)
        with self.assertRaises(rec.RecoveryError):
            ledger.apply("r2", m2)
        # Only the recovery path may touch it.
        result = ledger.resume()
        self.assertEqual(result.release, "r2")


class BoundaryTests(unittest.TestCase):
    """B: empty journal, digest hex casing, registration edges."""

    def test_empty_journal_is_valid_and_starts_fresh(self):
        ledger = rec.RecoveryLedger("", releases={"r1": rec.manifest_digest({"release": "r1"})})
        self.assertEqual(ledger.entries, ())
        self.assertIsNone(ledger.active_release)
        self.assertEqual(ledger.journal_text, "")

    def test_none_journal_is_empty(self):
        self.assertEqual(rec.parse_journal(None), [])

    def test_uppercase_hex_digest_is_normalized(self):
        d = rec.manifest_digest({"release": "r1"}).upper()
        ledger = rec.RecoveryLedger("", releases={"r1": d})
        self.assertEqual(ledger.registered_releases()["r1"], d.lower())

    def test_invalid_manifest_digest_argument_is_rejected(self):
        for bad in ("", "abc", 123, None, "z" * 64):
            with self.assertRaises(rec.RecoveryError) as ctx:
                rec.RecoveryLedger("", releases={"r1": bad})
            self.assertEqual(ctx.exception.reason, rec.REASON_INVALID_ARGUMENT)

    def test_unknown_active_release_is_rejected(self):
        with self.assertRaises(rec.RecoveryError) as ctx:
            rec.RecoveryLedger("", releases={}, active="r1")
        self.assertEqual(ctx.exception.reason, rec.REASON_UNKNOWN_RELEASE)

    def test_duplicate_registration_is_rejected(self):
        ledger = rec.RecoveryLedger(
            "", releases={"r1": rec.manifest_digest({"a": 1})}
        )
        with self.assertRaises(rec.RecoveryError) as ctx:
            ledger.register_release("r1", {"a": 2})
        self.assertEqual(ctx.exception.reason, rec.REASON_INVALID_ARGUMENT)
        # The original registration is untouched.
        self.assertEqual(ledger.registered_releases()["r1"], rec.manifest_digest({"a": 1}))

    def test_empty_release_id_is_rejected(self):
        ledger = rec.RecoveryLedger("", releases={"r1": rec.manifest_digest({"a": 1})})
        with self.assertRaises(rec.RecoveryError) as ctx:
            ledger.apply("  ", {"a": 1})
        self.assertEqual(ctx.exception.reason, rec.REASON_INVALID_ARGUMENT)

    def test_rollback_result_payload_is_stable_json(self):
        ledger, _m1, m2, _d1, _d2 = _ledger()
        ledger.apply("r2", m2)
        payload = ledger.rollback("r2", m2).to_payload()
        self.assertEqual(
            sorted(payload),
            ["already_rolled_back", "applied", "effects_committed", "release", "restored"],
        )
        json.dumps(payload, sort_keys=True)  # must be JSON-serializable


class ContractTests(unittest.TestCase):
    """D5 contract: schema, refs, purity, typed errors."""

    def test_schema_and_source_refs(self):
        self.assertEqual(rec.SCHEMA, "jarvis.v27_crash_safe_recovery/1")
        self.assertEqual(rec.SOURCE_REFS, ("PRODUCT:F09", "PRODUCT:F10", "PRODUCT:F11"))

    def test_recovery_error_is_typed_and_stable(self):
        err = rec.RecoveryError(rec.REASON_JOURNAL_CORRUPT, "boom")
        self.assertIsInstance(err, RuntimeError)
        self.assertEqual(err.reason, rec.REASON_JOURNAL_CORRUPT)
        self.assertEqual(err.detail, "boom")
        self.assertEqual(str(err), "JOURNAL_CORRUPT: boom")

    def test_canonical_is_sorted_key_compact_json(self):
        self.assertEqual(rec.canonical({"b": 1, "a": 2}), '{"a":2,"b":1}')

    def test_all_failure_reasons_are_distinct_stable_strings(self):
        reasons = [
            rec.REASON_JOURNAL_CORRUPT,
            rec.REASON_JOURNAL_TRUNCATED,
            rec.REASON_EMPTY_JOURNAL,
            rec.REASON_MANIFEST_DIGEST_MISMATCH,
            rec.REASON_UNKNOWN_RELEASE,
            rec.REASON_INVALID_ENTRY,
            rec.REASON_INVALID_ARGUMENT,
        ]
        self.assertEqual(len(reasons), len(set(reasons)))
        for reason in reasons:
            self.assertEqual(reason, reason.upper())

    def test_module_imports_no_process_or_network_primitives(self):
        source = pathlib.Path(rec.__file__).read_text(encoding="utf-8")
        for forbidden in ("subprocess", "socket", "urllib", "requests", "shutil", "os.system"):
            self.assertNotIn(forbidden, source)

    def test_journal_entries_are_hash_chained_end_to_end(self):
        ledger, _m1, m2, _d1, _d2 = _ledger()
        ledger.apply("r2", m2)
        prev = rec.genesis_prev()
        for entry in ledger.entries:
            self.assertEqual(entry.prev, prev)
            self.assertEqual(entry.entry_sha256, rec._hash_payload(entry.payload()))
            prev = entry.entry_sha256

    def test_parse_rejects_non_object_records(self):
        with self.assertRaises(rec.RecoveryError) as ctx:
            rec.parse_journal('"just a string"\n')
        self.assertEqual(ctx.exception.reason, rec.REASON_JOURNAL_CORRUPT)


if __name__ == "__main__":
    unittest.main()
