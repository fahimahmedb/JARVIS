"""Deterministic tests for the V27 M02→M04 stale grounding revision gate.

Local DEV candidate tests only: synthetic fixtures, no I/O, no network, no
model, no authority, no product qualification claim.  Run from the repository
root exactly as the Controller:

    python3 -m unittest discover -s candidate_next/m02 -p test_v27_m02_m04_stale_grounding_revision_gate.py
"""
from __future__ import annotations

import copy
import pathlib
import sys
import unittest
from dataclasses import FrozenInstanceError

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_m02_m04_stale_grounding_revision_gate import (
    ABSTAINED,
    ACCEPTED,
    GATE_SCHEMA_VERSION,
    GroundingItem,
    JourneyReport,
    LiveSource,
    MAX_CONTENT_BYTES,
    MAX_GROUNDING_ITEMS,
    MAX_ID_LENGTH,
    MAX_LIVE_SOURCES,
    MAX_REVISION_LENGTH,
    ProvenanceRecord,
    REASON_FRESH,
    REASON_INVALID_SOURCE_ID,
    REASON_LIVE_SOURCE_UNKNOWN,
    REASON_INCONSISTENT_HASH,
    REASON_MALFORMED_CONTENT,
    REASON_MALFORMED_HASH,
    REASON_MALFORMED_REVISION,
    REASON_MISSING_CONTENT,
    REASON_MISSING_HASH,
    REASON_MISSING_REVISION,
    REASON_STALE_HASH,
    REASON_STALE_REVISION,
    REJECTED,
    accept_after_gate,
    content_digest,
    emit_grounding_item,
    evaluate_grounding_item,
    make_live_source,
    run_chat_journey,
)

ALPHA = "alpha citation text"
BETA = "beta citation text"


def live(source_id="doc", revision="r1", content=ALPHA):
    return make_live_source(source_id=source_id, revision=revision, content=content)


def item(source_id="doc", source_revision="r1", content=ALPHA):
    return emit_grounding_item(
        source_id=source_id, source_revision=source_revision, content=content
    )


def evaluate(target, sources, **kwargs):
    return evaluate_grounding_item(target, sources, **kwargs)


class M02EmissionTests(unittest.TestCase):
    """M02 emits source revision and content hash with each grounding item."""

    def test_emission_binds_revision_and_sha256_content_hash(self):
        emitted = item()
        self.assertEqual(emitted.source_id, "doc")
        self.assertEqual(emitted.source_revision, "r1")
        self.assertEqual(emitted.content_hash, content_digest(ALPHA))
        self.assertEqual(len(emitted.content_hash), 64)
        self.assertRegex(emitted.content_hash, r"^[0-9a-f]{64}$")

    def test_emission_hashes_utf8_bytes(self):
        text = "citation éé — ✓ 世界"
        emitted = item(content=text)
        import hashlib

        self.assertEqual(
            emitted.content_hash, hashlib.sha256(text.encode("utf-8")).hexdigest()
        )
        self.assertEqual(emitted.content, text)

    def test_every_emitted_field_required_for_the_m04_gate(self):
        for kwargs, exc in (
            ({"source_id": None, "source_revision": "r1", "content": ALPHA}, TypeError),
            ({"source_id": 7, "source_revision": "r1", "content": ALPHA}, TypeError),
            ({"source_id": "", "source_revision": "r1", "content": ALPHA}, ValueError),
            ({"source_id": " doc ", "source_revision": "r1", "content": ALPHA}, ValueError),
            ({"source_id": "doc", "source_revision": None, "content": ALPHA}, TypeError),
            ({"source_id": "doc", "source_revision": "", "content": ALPHA}, ValueError),
            ({"source_id": "doc", "source_revision": " r1", "content": ALPHA}, ValueError),
            ({"source_id": "doc", "source_revision": "r1\n", "content": ALPHA}, ValueError),
            ({"source_id": "doc", "source_revision": "r1", "content": None}, TypeError),
            ({"source_id": "doc", "source_revision": "r1", "content": ""}, ValueError),
            ({"source_id": "doc", "source_revision": "r1", "content": "   "}, ValueError),
            ({"source_id": "doc", "source_revision": "r1", "content": "\ud800"}, ValueError),
        ):
            with self.subTest(kwargs=kwargs, exc=exc.__name__):
                with self.assertRaises(exc):
                    emit_grounding_item(**kwargs)

    def test_content_byte_bound_is_exact_and_counts_bytes(self):
        ascii_ok = "a" * MAX_CONTENT_BYTES
        emitted = item(content=ascii_ok)
        self.assertEqual(len(emitted.content.encode("utf-8")), MAX_CONTENT_BYTES)
        with self.assertRaises(ValueError):
            item(content="a" * (MAX_CONTENT_BYTES + 1))
        # Multi-byte characters count as bytes, not characters.
        with self.assertRaises(ValueError):
            item(content="é" * (MAX_CONTENT_BYTES // 2 + 1))

    def test_identifier_and_revision_bounds(self):
        with self.assertRaises(ValueError):
            item(source_id="d" * (MAX_ID_LENGTH + 1))
        with self.assertRaises(ValueError):
            item(source_revision="r" * (MAX_REVISION_LENGTH + 1))
        self.assertEqual(
            item(source_id="d" * MAX_ID_LENGTH).source_id, "d" * MAX_ID_LENGTH
        )

    def test_emitted_claim_is_frozen(self):
        emitted = item()
        with self.assertRaises(FrozenInstanceError):
            emitted.source_revision = "r2"
        with self.assertRaises(FrozenInstanceError):
            emitted.content_hash = "0" * 64

    def test_live_source_is_strict_and_frozen(self):
        source = live()
        self.assertEqual(source.content_sha256, content_digest(ALPHA))
        with self.assertRaises(FrozenInstanceError):
            source.revision = "r9"
        for bad in ("", " r1", "0" * 63, "A" * 64, "z" * 64, None):
            with self.subTest(bad=bad):
                with self.assertRaises((ValueError, TypeError)):
                    LiveSource(source_id="doc", revision="r1", content_sha256=bad)
        with self.assertRaises(TypeError):
            make_live_source(source_id=None, revision="r1", content=ALPHA)
        with self.assertRaises(ValueError):
            make_live_source(source_id="doc", revision="r1", content="")


class M04AcceptanceGateTests(unittest.TestCase):
    """Nominal, boundary and adversarial behaviour of the M04 gate."""

    def test_fresh_item_is_accepted_with_full_live_provenance(self):
        source = live()
        emitted = item()
        record = evaluate(emitted, {"doc": source})
        self.assertEqual(record.decision, ACCEPTED)
        self.assertEqual(record.reason, REASON_FRESH)
        self.assertTrue(record.accepted)
        self.assertFalse(record.rejected)
        self.assertFalse(record.abstained)
        self.assertEqual(record.source_id, "doc")
        self.assertEqual(record.item_revision, "r1")
        self.assertEqual(record.item_hash, emitted.content_hash)
        self.assertEqual(record.live_revision, source.revision)
        self.assertEqual(record.live_hash, source.content_sha256)
        self.assertEqual(record.attempt, 1)
        self.assertFalse(record.cached_waiver_ignored)

    def test_stale_revision_is_rejected_before_acceptance(self):
        source = live(revision="r2")
        record = evaluate(item(source_revision="r1"), {"doc": source})
        self.assertEqual(record.decision, REJECTED)
        self.assertEqual(record.reason, REASON_STALE_REVISION)
        self.assertFalse(record.accepted)
        self.assertEqual(record.live_revision, "r2")
        self.assertEqual(record.item_revision, "r1")

    def test_content_changed_without_revision_bump_is_stale_hash_rejection(self):
        source = live(revision="r1", content=BETA)
        record = evaluate(item(source_revision="r1", content=ALPHA), {"doc": source})
        self.assertEqual(record.decision, REJECTED)
        self.assertEqual(record.reason, REASON_STALE_HASH)
        self.assertFalse(record.accepted)
        self.assertEqual(record.live_hash, content_digest(BETA))
        self.assertEqual(record.item_hash, content_digest(ALPHA))

    def test_revision_and_hash_stale_together_reports_revision_first(self):
        source = live(revision="r2", content=BETA)
        record = evaluate(item(source_revision="r1", content=ALPHA), {"doc": source})
        self.assertEqual(record.decision, REJECTED)
        self.assertEqual(record.reason, REASON_STALE_REVISION)

    def test_missing_revision_or_hash_causes_abstention_not_acceptance(self):
        source = live()
        for field, reason in (
            ("source_revision", REASON_MISSING_REVISION),
            ("content_hash", REASON_MISSING_HASH),
            ("content", REASON_MISSING_CONTENT),
        ):
            with self.subTest(field=field):
                claim = {"source_id": "doc", "source_revision": "r1",
                         "content_hash": content_digest(ALPHA), "content": ALPHA}
                claim[field] = None
                record = evaluate(GroundingItem(**claim), {"doc": source})
                self.assertEqual(record.decision, ABSTAINED)
                self.assertEqual(record.reason, reason)
                self.assertFalse(record.accepted)

    def test_missing_field_wins_even_when_the_item_is_also_stale(self):
        record = evaluate(
            GroundingItem(source_id="doc", source_revision="r0", content=None),
            {"doc": live()},
        )
        self.assertEqual(record.decision, ABSTAINED)
        self.assertEqual(record.reason, REASON_MISSING_CONTENT)

    def test_malformed_hashes_never_accept(self):
        source = live()
        good = content_digest(ALPHA)
        for bad in (
            None,
            "",
            good.upper(),
            good + "0",
            good[:-1],
            "g" * 64,
            " " + good,
            good + "\n",
            123,
        ):
            with self.subTest(hash=bad):
                record = evaluate(
                    GroundingItem(
                        source_id="doc",
                        source_revision="r1",
                        content_hash=bad,
                        content=ALPHA,
                    ),
                    {"doc": source},
                )
                expected = REASON_MISSING_HASH if bad in (None, "") else REASON_MALFORMED_HASH
                self.assertEqual(record.decision, ABSTAINED)
                self.assertEqual(record.reason, expected)
                self.assertFalse(record.accepted)

    def test_malformed_revisions_never_accept(self):
        source = live()
        for bad in (" r1", "r1 ", "r1\n", "r" * (MAX_REVISION_LENGTH + 1), 5, b"r1"):
            with self.subTest(revision=bad):
                record = evaluate(
                    GroundingItem(
                        source_id="doc",
                        source_revision=bad,
                        content_hash=content_digest(ALPHA),
                        content=ALPHA,
                    ),
                    {"doc": source},
                )
                self.assertEqual(record.decision, ABSTAINED)
                self.assertEqual(record.reason, REASON_MALFORMED_REVISION)
                self.assertFalse(record.accepted)

    def test_malformed_content_never_accepts(self):
        source = live()
        for bad, reason in (
            (5, REASON_MALFORMED_CONTENT),
            (b"alpha", REASON_MALFORMED_CONTENT),
            ("\ud800", REASON_MALFORMED_CONTENT),
            ("a" * (MAX_CONTENT_BYTES + 1), REASON_MALFORMED_CONTENT),
            ("   ", REASON_MISSING_CONTENT),
            ("", REASON_MISSING_CONTENT),
        ):
            with self.subTest(content=bad):
                record = evaluate(
                    GroundingItem(
                        source_id="doc",
                        source_revision="r1",
                        content_hash=content_digest(ALPHA),
                        content=bad,
                    ),
                    {"doc": source},
                )
                self.assertEqual(record.decision, ABSTAINED)
                self.assertEqual(record.reason, reason)
                self.assertFalse(record.accepted)

    def test_self_inconsistent_claim_abstains_even_if_hash_matches_live(self):
        # Claimed hash equals the live hash, but the attached content does not
        # hash to it: a fabricated citation must not become evidence.
        source = live(content=BETA)
        record = evaluate(
            GroundingItem(
                source_id="doc",
                source_revision="r1",
                content_hash=content_digest(BETA),
                content=ALPHA,
            ),
            {"doc": source},
        )
        self.assertEqual(record.decision, ABSTAINED)
        self.assertEqual(record.reason, REASON_INCONSISTENT_HASH)
        self.assertFalse(record.accepted)

    def test_tampered_content_with_rewritten_hash_is_stale(self):
        source = live(revision="r1", content=ALPHA)
        forged = GroundingItem(
            source_id="doc",
            source_revision="r1",
            content_hash=content_digest(BETA),
            content=BETA,
        )
        record = evaluate(forged, {"doc": source})
        self.assertEqual(record.decision, REJECTED)
        self.assertEqual(record.reason, REASON_STALE_HASH)

    def test_invalid_source_id_abstains_without_normalization(self):
        source = live()
        for bad in (None, "", " doc", "doc ", "  ", "d" * (MAX_ID_LENGTH + 1), 7):
            with self.subTest(source_id=bad):
                record = evaluate(
                    GroundingItem(
                        source_id=bad,
                        source_revision="r1",
                        content_hash=content_digest(ALPHA),
                        content=ALPHA,
                    ),
                    {"doc": source},
                )
                self.assertEqual(record.decision, ABSTAINED)
                self.assertEqual(record.reason, REASON_INVALID_SOURCE_ID)
                self.assertFalse(record.accepted)

    def test_unregistered_or_untrusted_live_source_fails_closed(self):
        claim = item()
        for registry in ({}, {"other": live(source_id="other")}, {"doc": "r1"}):
            with self.subTest(registry=registry):
                record = evaluate(claim, registry)
                self.assertEqual(record.decision, ABSTAINED)
                self.assertEqual(record.reason, REASON_LIVE_SOURCE_UNKNOWN)
                self.assertIsNone(record.live_revision)
                self.assertIsNone(record.live_hash)

    def test_source_lookup_precedes_field_inspection(self):
        record = evaluate(
            GroundingItem(source_id="unknown", source_revision=None),
            {"doc": live()},
        )
        self.assertEqual(record.reason, REASON_LIVE_SOURCE_UNKNOWN)

    def test_structural_abstention_precedes_staleness(self):
        record = evaluate(
            GroundingItem(
                source_id="doc",
                source_revision="r0",
                content_hash="nope",
                content=None,
            ),
            {"doc": live(revision="r1")},
        )
        self.assertEqual(record.decision, ABSTAINED)
        self.assertEqual(record.reason, REASON_MISSING_CONTENT)

    def test_evaluation_is_pure_deterministic_and_leaves_inputs_untouched(self):
        source = live()
        claim = item()
        registry = {"doc": source}
        before = copy.deepcopy((claim, registry))
        first = evaluate(claim, registry)
        second = evaluate(claim, registry)
        self.assertEqual(first, second)
        self.assertEqual((claim, registry), before)

    def test_gate_boundary_type_and_value_errors(self):
        with self.assertRaises(TypeError):
            evaluate("not-an-item", {})
        with self.assertRaises(TypeError):
            evaluate(item(), [])
        with self.assertRaises(TypeError):
            evaluate(item(), {}, cached_provenance="accepted")
        for attempt in (0, -1, True, "1", 1.0):
            with self.subTest(attempt=attempt):
                with self.assertRaises(ValueError):
                    evaluate(item(), {}, attempt=attempt)
        oversized = {
            f"s{i}": make_live_source(
                source_id=f"s{i}", revision="r1", content=f"content {i}"
            )
            for i in range(MAX_LIVE_SOURCES + 1)
        }
        with self.assertRaisesRegex(ValueError, "at most"):
            evaluate(item(), oversized)

    def test_records_are_immutable_and_gate_schema_is_declared(self):
        record = evaluate(item(), {"doc": live()})
        with self.assertRaises(FrozenInstanceError):
            record.decision = ACCEPTED
        with self.assertRaises(FrozenInstanceError):
            record.reason = REASON_FRESH
        self.assertIsInstance(GATE_SCHEMA_VERSION, str)
        self.assertTrue(GATE_SCHEMA_VERSION)
        self.assertIsInstance(record, ProvenanceRecord)
        self.assertIsInstance(live(), LiveSource)


class RetryAndCachedProvenanceTests(unittest.TestCase):
    """Negative acceptance: stale citations cannot be waived."""

    def _stale_fixture(self):
        first_live = live(revision="r1", content=ALPHA)
        first = evaluate(item(), {"doc": first_live})
        moved_live = live(revision="r2", content=BETA)
        stale_claim = item(source_revision="r1", content=ALPHA)
        return first, moved_live, stale_claim

    def test_retry_attempts_never_waive_a_stale_citation(self):
        _, moved_live, stale_claim = self._stale_fixture()
        for attempt in (1, 2, 3, 50):
            with self.subTest(attempt=attempt):
                record = evaluate(stale_claim, {"doc": moved_live}, attempt=attempt)
                self.assertEqual(record.decision, REJECTED)
                self.assertEqual(record.reason, REASON_STALE_REVISION)
                self.assertEqual(record.attempt, attempt)
                self.assertFalse(record.accepted)

    def test_cached_accepted_provenance_cannot_waive_a_stale_citation(self):
        first, moved_live, stale_claim = self._stale_fixture()
        self.assertTrue(first.accepted)
        record = evaluate(
            stale_claim,
            {"doc": moved_live},
            attempt=3,
            cached_provenance=first,
        )
        self.assertEqual(record.decision, REJECTED)
        self.assertEqual(record.reason, REASON_STALE_REVISION)
        self.assertTrue(record.cached_waiver_ignored)
        self.assertFalse(record.accepted)

    def test_cached_rejected_provenance_does_not_taint_a_fresh_item(self):
        _, moved_live, _ = self._stale_fixture()
        cached_rejection = evaluate(item(), {"doc": moved_live})
        self.assertEqual(cached_rejection.decision, REJECTED)
        fresh = evaluate(item(), {"doc": live()}, cached_provenance=cached_rejection)
        self.assertEqual(fresh.decision, ACCEPTED)
        self.assertTrue(fresh.cached_waiver_ignored)

    def test_no_waiver_override_or_promotion_api_exists(self):
        import v27_m02_m04_stale_grounding_revision_gate as gate

        offenders = [
            name
            for name in dir(gate)
            if any(
                needle in name.lower()
                for needle in ("waiv", "override", "bypass", "force_accept", "promote")
            )
        ]
        self.assertEqual(offenders, [])


class ConnectedJourneyTests(unittest.TestCase):
    """Connected M02 retrieval → M04 acceptance journey with regression count."""

    def test_fresh_journey_accepts_every_item_and_records_provenance(self):
        sources = {
            "doc": live(source_id="doc", revision="r1", content=ALPHA),
            "other": live(source_id="other", revision="b1", content=BETA),
        }
        claims = [item(), item(source_id="other", source_revision="b1", content=BETA)]
        accepted, report = accept_after_gate(claims, sources)
        self.assertEqual(len(accepted), 2)
        self.assertEqual([entry.source_id for entry in accepted], ["doc", "other"])
        self.assertEqual(report.regression_count, 0)
        self.assertTrue(report.fresh)
        self.assertEqual(report.accepted_count, 2)
        self.assertEqual([r.decision for r in report.records], [ACCEPTED, ACCEPTED])
        self.assertEqual([r.reason for r in report.records], [REASON_FRESH] * 2)

    def test_journey_reports_measurable_regression_count(self):
        sources = {"doc": live(revision="r2", content=BETA)}
        claims = [
            item(source_id="fresh", source_revision="r2", content=BETA),
            item(source_id="stale-rev", source_revision="r1", content=BETA),
            item(source_id="stale-hash", source_revision="r2", content=ALPHA),
            GroundingItem(source_id="missing", source_revision=None),
        ]
        sources["fresh"] = live(source_id="fresh", revision="r2", content=BETA)
        sources["stale-rev"] = live(source_id="stale-rev", revision="r2", content=BETA)
        sources["stale-hash"] = live(source_id="stale-hash", revision="r2", content=BETA)
        report = run_chat_journey(claims, sources)
        self.assertEqual(report.regression_count, 3)
        self.assertEqual(report.accepted_count, 1)
        self.assertEqual(report.rejected_count, 2)
        self.assertEqual(report.abstained_count, 1)
        self.assertEqual(
            report.regression_count,
            len(report.records)
            - report.accepted_count,
        )
        self.assertFalse(report.fresh)
        self.assertEqual(
            [r.decision for r in report.records],
            [ACCEPTED, REJECTED, REJECTED, ABSTAINED],
        )

    def test_regression_count_is_zero_exactly_when_every_item_is_accepted(self):
        sources = {"doc": live()}
        fresh_report = run_chat_journey([item()], sources)
        stale_report = run_chat_journey([item(source_revision="r0")], sources)
        self.assertEqual(fresh_report.regression_count, 0)
        self.assertTrue(fresh_report.fresh)
        self.assertEqual(stale_report.regression_count, 1)
        self.assertFalse(stale_report.fresh)
        self.assertGreater(stale_report.regression_count, 0)

    def test_missing_field_item_counts_as_regression_and_abstention(self):
        report = run_chat_journey(
            [GroundingItem(source_id="doc", content_hash=None)], {"doc": live()}
        )
        self.assertEqual(report.abstained_count, 1)
        self.assertEqual(report.regression_count, 1)
        self.assertEqual(report.records[0].reason, REASON_MISSING_REVISION)

    def test_empty_journey_is_fresh_with_zero_counts(self):
        report = run_chat_journey([], {})
        self.assertEqual(report.records, ())
        self.assertEqual(report.accepted_count, 0)
        self.assertEqual(report.rejected_count, 0)
        self.assertEqual(report.abstained_count, 0)
        self.assertEqual(report.regression_count, 0)
        self.assertTrue(report.fresh)
        self.assertEqual(report.waivers_ignored, 0)

    def test_journey_bounds_cardinality_and_types(self):
        sources = {"doc": live()}
        with self.assertRaisesRegex(ValueError, "at most"):
            run_chat_journey(
                (item() for _ in range(MAX_GROUNDING_ITEMS + 1)), sources
            )
        with self.assertRaisesRegex(ValueError, "at most"):
            accept_after_gate(
                [item() for _ in range(MAX_GROUNDING_ITEMS + 1)], sources
            )
        with self.assertRaises(TypeError):
            run_chat_journey(["not-an-item"], sources)
        with self.assertRaises(ValueError):
            run_chat_journey([], {}, attempt=0)
        with self.assertRaises(TypeError):
            run_chat_journey([], {}, cached_provenance=["x"])
        with self.assertRaises(TypeError):
            run_chat_journey([], {}, cached_provenance={"doc": "accepted"})

    def test_generator_input_is_supported_and_inputs_are_not_mutated(self):
        sources = {"doc": live(), "other": live(source_id="other", revision="b1")}
        claims = [
            item(),
            item(source_id="other", source_revision="r0"),
        ]
        before = copy.deepcopy((claims, sources))
        report = run_chat_journey((claim for claim in claims), sources)
        self.assertEqual(len(report.records), 2)
        self.assertEqual((claims, sources), before)

    def test_journey_is_deterministic(self):
        sources = {"doc": live(revision="r2", content=BETA)}
        claims = [item(source_revision="r1"), item(source_revision="r2", content=BETA)]
        first = run_chat_journey(claims, sources)
        second = run_chat_journey(list(reversed(claims)), sources)
        # Input order is part of the journey, but each item's decision is stable.
        self.assertEqual(
            [r.decision for r in first.records], [REJECTED, ACCEPTED]
        )
        self.assertEqual(
            [r.decision for r in reversed(second.records)],
            [REJECTED, ACCEPTED],
        )
        third = run_chat_journey(claims, sources)
        self.assertEqual(first, third)

    def test_attempt_is_recorded_without_changing_decisions(self):
        sources = {"doc": live(revision="r2", content=BETA)}
        claims = [item(source_revision="r1"), item(source_id="other", source_revision="r1")]
        sources["other"] = live(source_id="other", revision="r2", content=BETA)
        once = run_chat_journey(claims, sources)
        retried = run_chat_journey(claims, sources, attempt=7)
        self.assertEqual([r.attempt for r in retried.records], [7, 7])
        self.assertEqual(
            [r.decision for r in retried.records],
            [r.decision for r in once.records],
        )
        self.assertEqual(retried.regression_count, 2)

    def test_cached_provenance_in_a_journey_is_recorded_but_ignored(self):
        accepted_record = evaluate(item(), {"doc": live()})
        self.assertTrue(accepted_record.accepted)
        sources = {"doc": live(revision="r2", content=BETA)}
        claims = [item(source_revision="r1"), item(source_revision="r1", content=BETA)]
        report = run_chat_journey(
            claims,
            sources,
            attempt=4,
            cached_provenance={"doc": accepted_record},
        )
        self.assertEqual(report.waivers_ignored, 2)
        self.assertEqual(report.accepted_count, 0)
        self.assertEqual(report.regression_count, 2)
        for record in report.records:
            self.assertTrue(record.cached_waiver_ignored)
            self.assertEqual(record.decision, REJECTED)
            self.assertEqual(record.attempt, 4)

    def test_acceptance_happens_only_after_the_gate(self):
        sources = {"doc": live(revision="r1", content=ALPHA)}
        claims = [
            item(source_revision="r1"),
            item(source_revision="r0"),
            GroundingItem(source_id="doc"),
        ]
        accepted, report = accept_after_gate(claims, sources)
        self.assertEqual(len(accepted), 1)
        self.assertEqual(accepted[0].source_revision, "r1")
        self.assertEqual(report.regression_count, 2)
        self.assertEqual(
            [r.decision for r in report.records],
            [ACCEPTED, REJECTED, ABSTAINED],
        )
        self.assertEqual(report, run_chat_journey(claims, sources))

    def test_journey_report_is_frozen(self):
        report = run_chat_journey([], {})
        self.assertIsInstance(report, JourneyReport)
        with self.assertRaises(FrozenInstanceError):
            report.records = ()


if __name__ == "__main__":
    unittest.main(verbosity=2)
