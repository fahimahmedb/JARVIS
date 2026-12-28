"""Adversarial tests for the V27 rollback-safe freshness/lineage candidate.

Covers the four SFD acceptance criteria for
V27-AI-M02-ROLLBACK-FRESHNESS-LINEAGE-63d64b97:

1. Rollback after stale-source rejection restores the prior freshness
   watermark and lineage record (``PlanAppendRollbackTests``).
2. Restart during lineage append preserves atomic ordering and rejects
   orphan entries (``RestartAtomicityTests``).
3. Clock skew or future timestamp cannot advance the freshness watermark
   (``ClockSkewTests``).
4. Partial lineage write is quarantined and never treated as valid
   provenance (``PartialWriteQuarantineTests``).

Plus constructor validation, boundary equalities and journal-forging
adversarial cases.  Pure standard library, hermetic, zero skips.
"""

from __future__ import annotations

import hashlib
import json
import pathlib
import sys
import unittest
from datetime import datetime, timedelta, timezone

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_rollback_freshness_lineage_recovery as rec  # noqa: E402

TERMINATOR = "\x1e"
T0 = datetime(2026, 1, 1, tzinfo=timezone.utc)


def sha(index: int) -> str:
    return hashlib.sha256(f"digest-{index}".encode("utf-8")).hexdigest()


def t(offset_seconds: int) -> datetime:
    return T0 + timedelta(seconds=offset_seconds)


def ts(offset_seconds: int) -> str:
    return t(offset_seconds).isoformat().replace("+00:00", "Z")


_UNSET = object()


def proposal(index: int, observed=_UNSET) -> rec.FreshnessProposal:
    return rec.FreshnessProposal(
        source=f"src-{index}",
        revision=f"rev-{index}",
        digest=sha(index),
        observed_at=t(index) if observed is _UNSET else observed,
    )


def append(store, proposals, reference):
    return rec.plan_append(store, proposals, reference_time=reference)


def committed_store(count: int) -> rec.FreshnessStore:
    store = rec.FreshnessStore.genesis()
    reference = t(count + 1000)
    for index in range(1, count + 1):
        result = append(store, [proposal(index)], reference)
        assert result.status is rec.COMMITTED
        store = result.store
    return store


def journal_lines(store) -> tuple:
    return tuple(rec.encode_lineage_entry(record) for record in store.lineage)


def canonical(payload: dict) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"))


def sealed_line(payload: dict) -> str:
    text = canonical(payload)
    return text + TERMINATOR + hashlib.sha256(text.encode("utf-8")).hexdigest()


class ProposalValidationTests(unittest.TestCase):
    def test_valid_proposal_accepts_str_and_datetime_times(self):
        for observed in (t(5), ts(5), "2026-01-01T01:00:00+02:00"):
            candidate = rec.FreshnessProposal(
                source="src", revision="rev", digest=sha(1), observed_at=observed
            )
            self.assertEqual(candidate.source, "src")

    def test_source_and_revision_reject_blank_or_untrimmed(self):
        for source in ("", "  ", " padded", "padded "):
            with self.assertRaises(ValueError):
                rec.FreshnessProposal(
                    source=source, revision="rev", digest=sha(1), observed_at=t(1)
                )
        with self.assertRaises(ValueError):
            rec.FreshnessProposal(
                source="src", revision="", digest=sha(1), observed_at=t(1)
            )

    def test_source_length_boundary(self):
        rec.FreshnessProposal(
            source="s" * rec.MAX_IDENTIFIER_LENGTH,
            revision="rev",
            digest=sha(1),
            observed_at=t(1),
        )
        with self.assertRaises(ValueError):
            rec.FreshnessProposal(
                source="s" * (rec.MAX_IDENTIFIER_LENGTH + 1),
                revision="rev",
                digest=sha(1),
                observed_at=t(1),
            )

    def test_digest_must_be_64_lowercase_hex(self):
        for bad in (
            sha(1).upper(),
            sha(1)[:-1],
            sha(1) + "0",
            "g" * 64,
            "",
            12345,
            None,
        ):
            with self.assertRaises(ValueError):
                rec.FreshnessProposal(
                    source="src", revision="rev", digest=bad, observed_at=t(1)
                )


class LineageRecordTests(unittest.TestCase):
    def test_build_normalizes_offset_time_to_utc_z(self):
        record = rec.build_lineage_record(
            seq=1,
            source="src",
            revision="rev",
            digest=sha(1),
            observed_at=datetime(2026, 1, 1, 3, tzinfo=timezone(timedelta(hours=2))),
            prev_digest=None,
        )
        self.assertEqual(record.observed_at, "2026-01-01T01:00:00Z")
        self.assertEqual(record.record_digest, rec.compute_record_digest(record))

    def test_build_rejects_naive_or_invalid_time(self):
        for observed in (datetime(2026, 1, 1), "noon", "", 17):
            with self.assertRaises((ValueError, TypeError)):
                rec.build_lineage_record(
                    seq=1,
                    source="src",
                    revision="rev",
                    digest=sha(1),
                    observed_at=observed,
                    prev_digest=None,
                )

    def test_record_digest_must_seal_the_record(self):
        record = rec.build_lineage_record(
            seq=1,
            source="src",
            revision="rev",
            digest=sha(1),
            observed_at=t(1),
            prev_digest=None,
        )
        with self.assertRaises(ValueError):
            rec.LineageRecord(
                seq=record.seq,
                source=record.source,
                revision=record.revision,
                digest=record.digest,
                observed_at=record.observed_at,
                prev_digest=record.prev_digest,
                record_digest=sha(99),
            )

    def test_record_rejects_bad_seq_and_prev_digest(self):
        for bad_seq in (0, -1, 1.5, "1", True):
            with self.assertRaises(ValueError):
                rec.build_lineage_record(
                    seq=bad_seq,
                    source="src",
                    revision="rev",
                    digest=sha(1),
                    observed_at=t(1),
                    prev_digest=None,
                )
        with self.assertRaises(ValueError):
            rec.build_lineage_record(
                seq=1,
                source="src",
                revision="rev",
                digest=sha(1),
                observed_at=t(1),
                prev_digest="not-a-digest",
            )

    def test_compute_record_digest_is_deterministic(self):
        kwargs = dict(
            seq=4,
            source="src",
            revision="rev",
            digest=sha(1),
            observed_at=t(9),
            prev_digest=sha(2),
        )
        first = rec.build_lineage_record(**kwargs)
        second = rec.build_lineage_record(**kwargs)
        self.assertEqual(first.record_digest, second.record_digest)
        self.assertEqual(rec.compute_record_digest(first), first.record_digest)


class StoreValidationTests(unittest.TestCase):
    def setUp(self):
        self.store = committed_store(2)

    def test_genesis_is_empty(self):
        genesis = rec.FreshnessStore.genesis()
        self.assertIsNone(genesis.watermark)
        self.assertEqual(genesis.lineage, ())
        self.assertIsNone(genesis.head_digest)
        self.assertEqual(genesis.next_seq, 1)

    def test_watermark_must_match_newest_record(self):
        with self.assertRaises(ValueError):
            rec.FreshnessStore(watermark=ts(77), lineage=self.store.lineage)
        with self.assertRaises(ValueError):
            rec.FreshnessStore(watermark=None, lineage=self.store.lineage)

    def test_watermark_requires_lineage(self):
        with self.assertRaises(ValueError):
            rec.FreshnessStore(watermark=ts(1), lineage=())

    def test_lineage_must_be_tuple_of_records(self):
        with self.assertRaises(TypeError):
            rec.FreshnessStore(watermark=ts(1), lineage=list(self.store.lineage))
        with self.assertRaises(TypeError):
            rec.FreshnessStore(watermark=None, lineage=("not-a-record",))

    def test_seq_must_be_contiguous_from_one(self):
        records = self.store.lineage
        with self.assertRaises(ValueError):
            rec.FreshnessStore(watermark=records[1].observed_at, lineage=(records[1],))

    def test_prev_digest_chain_must_be_intact(self):
        first, second = self.store.lineage
        swapped = (second, first)
        with self.assertRaises(ValueError):
            rec.FreshnessStore(watermark=first.observed_at, lineage=swapped)

    def test_observations_must_strictly_increase(self):
        record = rec.build_lineage_record(
            seq=1,
            source="src-a",
            revision="rev-a",
            digest=sha(10),
            observed_at=t(5),
            prev_digest=None,
        )
        twin = rec.build_lineage_record(
            seq=2,
            source="src-b",
            revision="rev-b",
            digest=sha(11),
            observed_at=t(5),
            prev_digest=record.record_digest,
        )
        with self.assertRaises(ValueError):
            rec.FreshnessStore(watermark=twin.observed_at, lineage=(record, twin))

    def test_lineage_capacity_is_enforced(self):
        oversized = (None,) * (rec.MAX_LINEAGE_ENTRIES + 1)
        with self.assertRaises(ValueError):
            rec.FreshnessStore(watermark=None, lineage=oversized)


class PlanAppendRollbackTests(unittest.TestCase):
    """SFD criterion: stale-source rejection restores prior watermark/lineage."""

    def setUp(self):
        self.store = committed_store(2)
        self.prior_watermark = self.store.watermark
        self.prior_lineage = self.store.lineage

    def test_nominal_append_advances_watermark_and_chains(self):
        result = append(self.store, [proposal(3), proposal(4)], t(50))
        self.assertIs(result.status, rec.COMMITTED)
        self.assertIsNone(result.reason)
        self.assertEqual(len(result.records), 2)
        first, second = result.records
        self.assertEqual(first.seq, 3)
        self.assertEqual(first.prev_digest, self.store.head_digest)
        self.assertEqual(second.prev_digest, first.record_digest)
        self.assertEqual(result.store.watermark, second.observed_at)
        self.assertEqual(result.store.lineage, self.prior_lineage + (first, second))
        self.assertIsNot(result.store, self.store)

    def test_stale_source_rejection_restores_prior_watermark_and_lineage(self):
        result = append(self.store, [proposal(9, observed=t(1))], t(99))
        self.assertIs(result.status, rec.REJECTED_ROLLED_BACK)
        self.assertEqual(result.reason, "STALE_OBSERVATION")
        self.assertEqual(result.rejected_index, 0)
        self.assertIs(result.store, self.store)
        self.assertEqual(result.store.watermark, self.prior_watermark)
        self.assertEqual(result.store.lineage, self.prior_lineage)
        self.assertEqual(result.records, ())

    def test_stale_rejection_then_valid_append_keeps_sequence_contiguous(self):
        append(self.store, [proposal(9, observed=t(2))], t(99))
        result = append(self.store, [proposal(3)], t(99))
        self.assertIs(result.status, rec.COMMITTED)
        self.assertEqual(result.records[0].seq, 3)
        self.assertEqual(result.store.next_seq, 4)

    def test_observation_exactly_at_watermark_is_stale(self):
        boundary = self.prior_watermark
        result = append(self.store, [proposal(3, observed=boundary)], t(99))
        self.assertEqual(result.reason, "STALE_OBSERVATION")
        self.assertIs(result.store, self.store)

    def test_partial_batch_rejection_is_all_or_nothing(self):
        result = append(
            self.store, [proposal(3), proposal(4, observed=t(1))], t(99)
        )
        self.assertIs(result.status, rec.REJECTED_ROLLED_BACK)
        self.assertEqual(result.reason, "STALE_OBSERVATION")
        self.assertEqual(result.rejected_index, 1)
        self.assertIs(result.store, self.store)
        self.assertEqual(result.store.watermark, self.prior_watermark)
        self.assertEqual(result.store.next_seq, 3)

    def test_non_monotonic_within_batch_is_rejected(self):
        result = append(self.store, [proposal(3, observed=t(50)), proposal(4, observed=t(40))], t(99))
        self.assertEqual(result.reason, "STALE_OBSERVATION")
        self.assertEqual(result.rejected_index, 1)

    def test_empty_batch_commits_without_state_change(self):
        result = append(self.store, [], t(99))
        self.assertIs(result.status, rec.COMMITTED)
        self.assertEqual(result.records, ())
        self.assertEqual(result.store.watermark, self.prior_watermark)
        self.assertEqual(result.store.lineage, self.prior_lineage)

    def test_append_rejects_non_store(self):
        for bad in (None, "store", self.store.lineage):
            with self.assertRaises(TypeError):
                append(bad, [proposal(3)], t(99))

    def test_append_rejects_bad_proposal_types(self):
        with self.assertRaises(TypeError):
            append(self.store, ["src"], t(99))
        with self.assertRaises(TypeError):
            append(self.store, [proposal(3), "x"], t(99))

    def test_batch_size_boundary(self):
        batch = tuple(proposal(index, observed=t(index + 100)) for index in range(1, rec.MAX_PROPOSALS_PER_APPEND + 1))
        result = append(self.store, batch, t(100000))
        self.assertIs(result.status, rec.COMMITTED)
        with self.assertRaises(ValueError):
            append(self.store, batch + (proposal(999, observed=t(10000)),), t(100000))

    def test_capacity_exceeded_rolls_back_whole_append(self):
        full = rec.FreshnessStore.genesis()
        reference = t(1000000)
        for chunk in range(4):
            batch = tuple(
                proposal(chunk * 64 + index, observed=t(chunk * 64 + index))
                for index in range(1, rec.MAX_PROPOSALS_PER_APPEND + 1)
            )
            result = append(full, batch, reference)
            self.assertIs(result.status, rec.COMMITTED)
            full = result.store
        self.assertEqual(len(full.lineage), rec.MAX_LINEAGE_ENTRIES)
        result = append(full, [proposal(9999, observed=t(999999))], reference)
        self.assertIs(result.status, rec.REJECTED_ROLLED_BACK)
        self.assertEqual(result.reason, "LINEAGE_CAPACITY_EXCEEDED")
        self.assertIs(result.store, full)


class ReferenceTimeTests(unittest.TestCase):
    def setUp(self):
        self.store = committed_store(1)

    def test_missing_reference_time_is_rejected(self):
        result = rec.plan_append(self.store, [proposal(2)], reference_time=None)
        self.assertIs(result.status, rec.REJECTED_ROLLED_BACK)
        self.assertEqual(result.reason, "MISSING_REFERENCE_TIME")
        self.assertIs(result.store, self.store)

    def test_invalid_or_naive_reference_time_is_rejected(self):
        for bad in ("yesterday", datetime(2026, 1, 1), "2026-01-01T00:00:00"):
            result = rec.plan_append(self.store, [proposal(2)], reference_time=bad)
            self.assertIs(result.status, rec.REJECTED_ROLLED_BACK)
            self.assertEqual(result.reason, "INVALID_REFERENCE_TIME")
            self.assertIs(result.store, self.store)

    def test_observation_exactly_at_reference_is_accepted(self):
        reference = t(500)
        result = append(self.store, [proposal(2, observed=reference)], reference)
        self.assertIs(result.status, rec.COMMITTED)
        self.assertEqual(result.store.watermark, ts(500))

    def test_bad_observation_times_are_rejected_rolled_back(self):
        cases = {
            None: "MISSING_OBSERVATION_TIME",
            "someday": "INVALID_OBSERVATION_TIME",
            datetime(2026, 1, 1): "INVALID_OBSERVATION_TIME",
        }
        for observed, reason in cases.items():
            result = append(self.store, [proposal(2, observed=observed)], t(99))
            self.assertIs(result.status, rec.REJECTED_ROLLED_BACK)
            self.assertEqual(result.reason, reason)
            self.assertIs(result.store, self.store)


class ClockSkewTests(unittest.TestCase):
    """SFD criterion: clock skew or future timestamps never advance the watermark."""

    def setUp(self):
        self.store = committed_store(1)

    def test_future_observation_cannot_advance_watermark(self):
        result = append(self.store, [proposal(2, observed=t(500))], t(100))
        self.assertIs(result.status, rec.REJECTED_ROLLED_BACK)
        self.assertEqual(result.reason, "FUTURE_OBSERVATION")
        self.assertIs(result.store, self.store)
        self.assertEqual(result.store.watermark, ts(1))
        self.assertEqual(len(result.store.lineage), 1)

    def test_future_observation_rolls_back_prior_valid_batch_items(self):
        result = append(
            self.store,
            [proposal(2, observed=t(50)), proposal(3, observed=t(500))],
            t(100),
        )
        self.assertEqual(result.reason, "FUTURE_OBSERVATION")
        self.assertEqual(result.rejected_index, 1)
        self.assertIs(result.store, self.store)

    def test_timezone_shifted_future_is_still_future(self):
        future = datetime(2026, 1, 1, 0, 5, tzinfo=timezone(timedelta(hours=-2)))
        result = append(self.store, [proposal(2, observed=future)], t(100))
        self.assertEqual(result.reason, "FUTURE_OBSERVATION")

    def test_recovery_reference_time_quarantines_future_journal_head(self):
        store = committed_store(3)
        lines = list(journal_lines(store))
        report = rec.recover(lines, reference_time=t(2))
        self.assertEqual(
            report.quarantined, (rec.Quarantine(2, "FUTURE_BEYOND_REFERENCE"),)
        )
        self.assertEqual(report.store.watermark, ts(2))
        self.assertEqual(len(report.store.lineage), 2)
        for record in report.store.lineage:
            self.assertLessEqual(record.observed_at, ts(2))

    def test_recovery_without_reference_still_blocks_non_monotonic(self):
        store = committed_store(1)
        first = store.lineage[0]
        backdated = rec.build_lineage_record(
            seq=2,
            source="src-skew",
            revision="rev-skew",
            digest=sha(77),
            observed_at=t(1),
            prev_digest=first.record_digest,
        )
        report = rec.recover(
            list(journal_lines(store)) + [rec.encode_lineage_entry(backdated)]
        )
        self.assertEqual(
            report.quarantined, (rec.Quarantine(1, "NON_MONOTONIC_WATERMARK"),)
        )
        self.assertEqual(report.store.watermark, ts(1))
        self.assertEqual(len(report.store.lineage), 1)

    def test_invalid_reference_time_in_recover_raises(self):
        store = committed_store(1)
        with self.assertRaises(ValueError):
            rec.recover(list(journal_lines(store)), reference_time="soon")


class RestartAtomicityTests(unittest.TestCase):
    """SFD criterion: restart during append keeps atomic ordering, no orphans."""

    def test_full_journal_replays_to_identical_store(self):
        store = committed_store(4)
        report = rec.recover(list(journal_lines(store)))
        self.assertTrue(report.fully_recovered)
        self.assertEqual(report.quarantined, ())
        self.assertEqual(report.store, store)
        self.assertEqual(report.store.watermark, store.watermark)
        self.assertEqual(
            [r.seq for r in report.committed], [1, 2, 3, 4]
        )

    def test_restart_after_partial_append_rolls_back_to_last_valid(self):
        store = committed_store(3)
        lines = list(journal_lines(store))
        crash_journal = lines[:2] + [lines[2][: len(lines[2]) // 2]]
        report = rec.recover(crash_journal)
        self.assertEqual(report.store.watermark, ts(2))
        self.assertEqual(len(report.store.lineage), 2)
        self.assertFalse(report.fully_recovered)

    def test_orphan_entries_after_first_failure_are_never_admitted(self):
        store = committed_store(3)
        lines = list(journal_lines(store))
        crashed = lines[0] + "corruption"
        report = rec.recover([crashed] + lines[1:])
        self.assertEqual(
            report.quarantined,
            (
                rec.Quarantine(0, "TRUNCATED_ENTRY"),
                rec.Quarantine(1, "AFTER_DISCONTINUITY"),
                rec.Quarantine(2, "AFTER_DISCONTINUITY"),
            ),
        )
        self.assertEqual(report.committed, ())
        self.assertIsNone(report.store.watermark)
        self.assertEqual(report.store.lineage, ())

    def test_duplicate_replay_of_committed_entry_is_rejected(self):
        store = committed_store(2)
        lines = list(journal_lines(store))
        report = rec.recover(lines + [lines[1]])
        self.assertEqual(report.quarantined, (rec.Quarantine(2, "SEQ_DISCONTINUITY"),))
        self.assertEqual(report.store, store)

    def test_base_continuation_admits_only_the_suffix(self):
        store = committed_store(3)
        lines = list(journal_lines(store))
        report = rec.recover(lines[2:], base=committed_store(2))
        self.assertTrue(report.fully_recovered)
        self.assertEqual(report.store, store)
        self.assertEqual([r.seq for r in report.committed], [3])

    def test_base_with_restarting_journal_is_quarantined(self):
        with self.assertRaises(TypeError):
            rec.recover(list(journal_lines(committed_store(1))), base="not-a-store")
        report = rec.recover(
            list(journal_lines(committed_store(1))), base=committed_store(1)
        )
        self.assertEqual(report.quarantined, (rec.Quarantine(0, "SEQ_DISCONTINUITY"),))
        self.assertEqual(report.store, committed_store(1))

    def test_recover_rejects_non_string_lines_and_oversized_journals(self):
        with self.assertRaises(TypeError):
            rec.recover([b"bytes-not-str"])
        with self.assertRaises(TypeError):
            rec.recover([None])
        oversized = ["x"] * (rec.MAX_JOURNAL_LINES + 1)
        with self.assertRaises(ValueError):
            rec.recover(oversized)
        rec.recover(["x"] * rec.MAX_JOURNAL_LINES)

    def test_empty_journal_recovers_genesis_or_base(self):
        empty = rec.recover([])
        self.assertTrue(empty.fully_recovered)
        self.assertEqual(empty.store, rec.FreshnessStore.genesis())
        based = rec.recover([], base=committed_store(2))
        self.assertEqual(based.store, committed_store(2))


class PartialWriteQuarantineTests(unittest.TestCase):
    """SFD criterion: partial writes are quarantined, never valid provenance."""

    def setUp(self):
        self.store = committed_store(2)
        self.lines = list(journal_lines(self.store))

    def test_truncated_payload_without_terminator(self):
        report = rec.recover(self.lines + [self.lines[0][:5]])
        self.assertEqual(report.quarantined, (rec.Quarantine(2, "TRUNCATED_ENTRY"),))
        self.assertEqual(report.store, self.store)

    def test_partial_tail_shorter_than_digest(self):
        partial = self.lines[0][: len(self.lines[0]) - 10]
        self.assertIn(TERMINATOR, partial)
        report = rec.recover([partial, self.lines[1]])
        self.assertEqual(
            report.quarantined,
            (
                rec.Quarantine(0, "TRUNCATED_ENTRY"),
                rec.Quarantine(1, "AFTER_DISCONTINUITY"),
            ),
        )
        self.assertEqual(report.store, rec.FreshnessStore.genesis())

    def test_quarantined_entry_never_becomes_watermark_or_chain(self):
        forged = rec.build_lineage_record(
            seq=1,
            source="evil",
            revision="evil",
            digest=sha(66),
            observed_at=t(999999999),
            prev_digest=None,
        )
        report = rec.recover([rec.encode_lineage_entry(forged) + "tailcut"])
        self.assertIsNone(report.store.watermark)
        self.assertEqual(report.store.lineage, ())
        self.assertEqual(len(report.committed), 0)

    def test_recover_never_advances_past_quarantine(self):
        report = rec.recover(self.lines + ["garbage-no-terminator", self.lines[1]])
        self.assertEqual(report.store, self.store)
        self.assertEqual(report.quarantined[0].reason, "TRUNCATED_ENTRY")


class JournalForgeryTests(unittest.TestCase):
    """Adversarial: sealed-line format must refuse every forging attempt."""

    def setUp(self):
        self.store = committed_store(1)
        self.first = self.store.lineage[0]
        self.lines = list(journal_lines(self.store))
        self.second = self._craft_second()

    def _craft_second(self, **overrides) -> str:
        payload = {
            "seq": 2,
            "source": "src-2",
            "revision": "rev-2",
            "digest": sha(2),
            "observed_at": ts(2),
            "prev_digest": self.first.record_digest,
        }
        payload.update(overrides)
        return sealed_line(payload)

    def _expect(self, extra_line: str, reason: str) -> None:
        report = rec.recover(self.lines + [extra_line])
        self.assertEqual(report.quarantined, (rec.Quarantine(1, reason),))
        self.assertEqual(report.store, self.store)
        self.assertNotIn(extra_line, report.committed)

    def test_seq_gap(self):
        self._expect(self._craft_second(seq=3), "SEQ_DISCONTINUITY")

    def test_seq_duplicate(self):
        self._expect(self._craft_second(seq=1), "SEQ_DISCONTINUITY")

    def test_seq_bool_is_malformed(self):
        self._expect(self._craft_second(seq=True), "MALFORMED_ENTRY")

    def test_prev_digest_mismatch(self):
        self._expect(self._craft_second(prev_digest=sha(42)), "PREV_DIGEST_MISMATCH")

    def test_prev_digest_none_mismatch(self):
        self._expect(self._craft_second(prev_digest=None), "PREV_DIGEST_MISMATCH")

    def test_backdated_observation(self):
        self._expect(self._craft_second(observed_at=ts(1)), "NON_MONOTONIC_WATERMARK")

    def test_edited_payload_keeps_old_tail(self):
        tampered = self.second.replace("src-2", "src-X")
        self.assertNotEqual(tampered, self.second)
        self._expect(tampered, "TAMPERED_RECORD")

    def test_flipped_tail_digit(self):
        head, _, tail = self.second.rpartition(TERMINATOR)
        flipped = "0" if tail[0] != "0" else "1"
        self._expect(head + TERMINATOR + flipped + tail[1:], "TAMPERED_RECORD")

    def test_corrupt_json_body(self):
        _, term, tail = self.lines[0].partition(TERMINATOR)
        self._expect("{not json" + term + tail, "CORRUPT_ENTRY")

    def test_non_canonical_key_order(self):
        payload = {
            "seq": 2,
            "source": "src-2",
            "revision": "rev-2",
            "digest": sha(2),
            "observed_at": ts(2),
            "prev_digest": self.first.record_digest,
        }
        reordered = json.dumps(payload, separators=(",", ":"))
        reordered_line = (
            reordered + TERMINATOR + hashlib.sha256(reordered.encode()).hexdigest()
        )
        self.assertNotEqual(canonical(payload), reordered)
        self._expect(reordered_line, "CORRUPT_ENTRY")

    def test_missing_and_extra_keys(self):
        payload = {
            "seq": 1,
            "source": "x",
            "revision": "r",
            "digest": sha(3),
            "observed_at": ts(1),
            "prev_digest": None,
        }
        missing = dict(payload)
        del missing["digest"]
        extra = dict(payload, bonus=1)
        self._expect(sealed_line(missing), "MALFORMED_ENTRY")
        self._expect(sealed_line(extra), "MALFORMED_ENTRY")

    def test_non_dict_payload(self):
        self._expect(
            "[1, 2, 3]" + TERMINATOR + sha(1),
            "MALFORMED_ENTRY",
        )

    def test_naive_or_offset_observed_in_payload(self):
        self._expect(
            self._craft_second(observed_at="2026-01-01T00:00:00"), "MALFORMED_ENTRY"
        )
        self._expect(
            self._craft_second(observed_at="2025-12-31T19:00:00-05:00"),
            "CORRUPT_ENTRY",
        )

    def test_non_hex_tail(self):
        text, _, _ = self.lines[0].rpartition(TERMINATOR)
        self._expect(text + TERMINATOR + "zz" * 32, "TRUNCATED_ENTRY")


class EncodingTests(unittest.TestCase):
    def test_line_is_self_verifying(self):
        store = committed_store(1)
        record = store.lineage[0]
        line = rec.encode_lineage_entry(record)
        body, term, tail = line.partition(TERMINATOR)
        self.assertEqual(term, TERMINATOR)
        self.assertEqual(tail, record.record_digest)
        self.assertEqual(hashlib.sha256(body.encode()).hexdigest(), tail)
        self.assertEqual(json.loads(body)["seq"], 1)

    def test_encode_line_type_guard(self):
        with self.assertRaises(TypeError):
            rec.encode_lineage_entry("not-a-record")

    def test_committed_lines_match_records(self):
        store = committed_store(1)
        commit = append(store, [proposal(2)], t(99))
        lines = rec.encode_append_lines(commit)
        self.assertEqual(len(lines), 1)
        self.assertEqual(lines[0], rec.encode_lineage_entry(commit.records[0]))

    def test_rolled_back_commit_has_no_lines(self):
        commit = append(store := committed_store(1), [proposal(3, observed=t(1))], t(99))
        self.assertIs(commit.status, rec.REJECTED_ROLLED_BACK)
        with self.assertRaises(ValueError):
            rec.encode_append_lines(commit)
        with self.assertRaises(TypeError):
            rec.encode_append_lines("not-a-commit")


class ValueObjectGuardTests(unittest.TestCase):
    def test_commit_status_guards(self):
        store = rec.FreshnessStore.genesis()
        with self.assertRaises(ValueError):
            rec.FreshnessCommit(status="MAYBE", store=store)
        with self.assertRaises(TypeError):
            rec.FreshnessCommit(status=rec.COMMITTED, store="store")
        with self.assertRaises(ValueError):
            rec.FreshnessCommit(
                status=rec.REJECTED_ROLLED_BACK,
                store=store,
                records=committed_store(1).lineage,
                reason="X",
            )
        with self.assertRaises(ValueError):
            rec.FreshnessCommit(
                status=rec.REJECTED_ROLLED_BACK, store=store, reason=None
            )
        with self.assertRaises(TypeError):
            rec.FreshnessCommit(
                status=rec.COMMITTED, store=store, records=["x"]
            )

    def test_quarantine_guards(self):
        rec.Quarantine(0, "X" * 64)
        for index in (-1, "0", None):
            with self.assertRaises((ValueError, TypeError)):
                rec.Quarantine(index, "REASON")
        for reason in ("", "R" * 65, None):
            with self.assertRaises((ValueError, TypeError)):
                rec.Quarantine(0, reason)

    def test_recovery_report_guards(self):
        store = rec.FreshnessStore.genesis()
        with self.assertRaises(TypeError):
            rec.RecoveryReport(store=store, committed=[], quarantined=())
        with self.assertRaises(TypeError):
            rec.RecoveryReport(
                store=store, committed=(), quarantined=["not-a-quarantine"]
            )
        with self.assertRaises(TypeError):
            rec.RecoveryReport(store="store", committed=(), quarantined=())

    def test_module_never_reads_a_clock(self):
        import inspect

        source = inspect.getsource(rec)
        for forbidden in (
            "time.time",
            "datetime.now",
            "utcnow",
            "open(",
            "socket",
            "subprocess",
        ):
            self.assertNotIn(forbidden, source)


if __name__ == "__main__":
    unittest.main()
