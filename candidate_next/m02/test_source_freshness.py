"""B42 synthetic fixtures: provenance/freshness only, never fact aggregation."""

from __future__ import annotations

import copy
from dataclasses import FrozenInstanceError, asdict
from datetime import datetime
import unittest

from candidate_next.m02.source_freshness import (
    CONFLICTING,
    CURRENT,
    INACCESSIBLE,
    MAX_SOURCE_REFS,
    STALE,
    SourceRef,
    judge_source_freshness,
    select_current_evidence,
)

REFERENCE = "2026-12-25T12:00:00Z"
VALID = "2026-12-26T12:00:00Z"
OBSERVED = "2026-12-25T11:00:00Z"


def source(
    identity="doc",
    version="v1",
    *,
    valid_at=VALID,
    observed_at=OBSERVED,
    superseded=False,
):
    return SourceRef(identity, version, valid_at, observed_at, superseded)


def judge(refs, *, versions=None, acl=None, at=REFERENCE):
    refs = list(refs)
    if versions is None:
        versions = {ref.identity: ref.version for ref in refs}
    if acl is None:
        acl = {ref.identity: True for ref in refs}
    return judge_source_freshness(
        refs,
        current_versions=versions,
        current_acl=acl,
        reference_time=at,
    )


def reasons(result):
    return {(item.status, item.reason): item.count for item in result.rejections}


class SourceFreshnessTests(unittest.TestCase):
    def test_nominal_current_reference_and_select_only_boundary(self):
        refs = [source()]
        result = judge(refs)
        self.assertEqual(result.reference_time, REFERENCE)
        self.assertEqual(result.rejections, ())
        self.assertEqual(result.rejected_count, 0)
        self.assertEqual(len(result.references), 1)
        evidence = result.references[0]
        self.assertEqual(evidence.status, CURRENT)
        self.assertEqual(
            asdict(evidence),
            {
                "identity": "doc",
                "version": "v1",
                "valid_at": VALID,
                "observed_at": OBSERVED,
            },
        )
        selected = select_current_evidence(
            refs,
            current_versions={"doc": "v1"},
            current_acl={"doc": True},
            reference_time=REFERENCE,
        )
        self.assertEqual(selected, result.references)

    def test_timezone_offsets_are_normalized_without_naive_assumptions(self):
        ref = source(
            valid_at="2026-12-26T13:00:00+01:00",
            observed_at="2026-12-25T16:30:00+05:30",
        )
        result = judge([ref], at="2026-12-25T17:00:00+05:00")
        self.assertEqual(result.rejections, ())
        self.assertEqual(result.reference_time, REFERENCE)
        self.assertEqual(result.references[0].valid_at, VALID)
        self.assertEqual(result.references[0].observed_at, "2026-12-25T11:00:00Z")

    def test_naive_datetimes_and_strings_are_not_guessed_as_utc(self):
        naive = datetime(2026, 12, 25, 12, 0, 0)
        for ref, at, expected in (
            (source(valid_at=naive), REFERENCE, "INVALID_VALIDITY_CUTOFF"),
            (source(observed_at="2026-12-25T11:00:00"), REFERENCE, "INVALID_OBSERVATION_TIME"),
            (source(), naive, "INVALID_REFERENCE_TIME"),
            (source(), "2026-12-25T12:00:00", "INVALID_REFERENCE_TIME"),
        ):
            with self.subTest(expected=expected, type=type(at).__name__):
                result = judge([ref], at=at)
                self.assertEqual(result.references, ())
                self.assertEqual(reasons(result), {(CONFLICTING, expected): 1})

    def test_missing_reference_and_validity_cutoffs_never_invent_freshness(self):
        missing_reference = judge([source()], at=None)
        self.assertEqual(missing_reference.references, ())
        self.assertEqual(
            reasons(missing_reference), {(CONFLICTING, "MISSING_REFERENCE_TIME"): 1}
        )
        missing_validity = judge([source(valid_at=None)])
        self.assertEqual(missing_validity.references, ())
        self.assertEqual(
            reasons(missing_validity), {(STALE, "MISSING_VALIDITY_CUTOFF"): 1}
        )

    def test_validity_cutoff_is_inclusive_then_stale(self):
        at_cutoff = judge([source(valid_at=REFERENCE)])
        self.assertEqual(at_cutoff.rejections, ())
        self.assertEqual(len(at_cutoff.references), 1)
        past_cutoff = judge([source(valid_at="2026-12-25T11:59:59Z")])
        self.assertEqual(past_cutoff.references, ())
        self.assertEqual(
            reasons(past_cutoff), {(STALE, "VALIDITY_CUTOFF_PASSED"): 1}
        )

    def test_missing_or_future_observation_is_not_current(self):
        missing = judge([source(observed_at=None)])
        self.assertEqual(missing.references, ())
        self.assertEqual(
            reasons(missing), {(CONFLICTING, "MISSING_OBSERVATION_TIME"): 1}
        )
        future = judge([source(observed_at="2026-12-25T12:00:01Z")])
        self.assertEqual(future.references, ())
        self.assertEqual(reasons(future), {(CONFLICTING, "FUTURE_OBSERVATION"): 1})

    def test_stale_revision_does_not_pass_even_with_future_validity(self):
        result = judge([source(version="v1")], versions={"doc": "v2"})
        self.assertEqual(result.references, ())
        self.assertEqual(reasons(result), {(STALE, "CURRENT_VERSION_NOT_PRESENT"): 1})

    def test_trusted_current_version_selects_history_without_latest_guess(self):
        old = source(version="v10", valid_at="2099-01-01T00:00:00Z")
        current = source(version="v2", valid_at=VALID)
        result = judge([old, current], versions={"doc": "v2"})
        self.assertEqual([item.version for item in result.references], ["v2"])
        self.assertEqual(result.rejections, ())

    def test_missing_current_version_registry_entry_is_conflicting(self):
        result = judge([source()], versions={})
        self.assertEqual(result.references, ())
        self.assertEqual(reasons(result), {(CONFLICTING, "CURRENT_VERSION_UNKNOWN"): 1})
        malformed = judge([source()], versions={"doc": 2})
        self.assertEqual(malformed.references, ())
        self.assertEqual(reasons(malformed), {(CONFLICTING, "CURRENT_VERSION_UNKNOWN"): 1})

    def test_explicit_superseded_status_wins_over_other_fresh_fields(self):
        result = judge([source(superseded=True)])
        self.assertEqual(result.references, ())
        self.assertEqual(reasons(result), {(STALE, "EXPLICITLY_SUPERSEDED"): 1})

    def test_contradictory_same_id_and_version_suppresses_identity(self):
        first = source(valid_at=VALID)
        contradictory = source(valid_at="2026-12-27T12:00:00Z")
        result = judge([first, contradictory])
        self.assertEqual(result.references, ())
        self.assertEqual(
            reasons(result), {(CONFLICTING, "CONTRADICTORY_SAME_ID_VERSION"): 1}
        )

    def test_equivalent_duplicate_is_idempotent_even_across_timezones(self):
        utc = source()
        offset = source(
            valid_at="2026-12-26T13:00:00+01:00",
            observed_at="2026-12-25T16:30:00+05:30",
        )
        result = judge([utc, offset])
        self.assertEqual(result.rejections, ())
        self.assertEqual(result.references, judge([utc]).references)

    def test_revoked_source_is_inaccessible_and_its_metadata_does_not_leak(self):
        secret = source(
            identity="private-revoked-id",
            valid_at="2099-02-03T04:05:06Z",
            observed_at="2098-02-03T04:05:06Z",
        )
        result = judge([secret], acl={"private-revoked-id": False})
        self.assertEqual(result.references, ())
        self.assertEqual(
            reasons(result), {(INACCESSIBLE, "CURRENT_ACL_NOT_GRANTED"): 1}
        )
        public_output = repr(result)
        self.assertNotIn("private-revoked-id", public_output)
        self.assertNotIn("2099-02-03", public_output)
        self.assertNotIn("2098-02-03", public_output)

    def test_acl_is_default_deny_and_requires_literal_true(self):
        for acl in ({}, {"doc": False}, {"doc": 1}, {"doc": "yes"}, {"doc": None}):
            with self.subTest(acl=acl):
                result = judge([source()], acl=acl)
                self.assertEqual(result.references, ())
                self.assertEqual(
                    reasons(result), {(INACCESSIBLE, "CURRENT_ACL_NOT_GRANTED"): 1}
                )

    def test_acl_precedes_parsing_of_unauthorized_claims(self):
        ref = source(valid_at="not-a-timestamp", observed_at="also-invalid")
        result = judge([ref], acl={"doc": False}, at="not-a-reference-time")
        self.assertEqual(
            reasons(result), {(INACCESSIBLE, "CURRENT_ACL_NOT_GRANTED"): 1}
        )
        self.assertNotIn("doc", repr(result.references))

    def test_authorized_current_and_revoked_sources_are_separate(self):
        refs = [source("public"), source("revoked")]
        result = judge(refs, acl={"public": True, "revoked": False})
        self.assertEqual([item.identity for item in result.references], ["public"])
        self.assertEqual(
            reasons(result), {(INACCESSIBLE, "CURRENT_ACL_NOT_GRANTED"): 1}
        )
        self.assertNotIn("revoked", repr(result))

    def test_rejections_are_aggregated_without_source_identifiers(self):
        refs = [source("private-a"), source("private-b")]
        result = judge(refs, acl={"private-a": False, "private-b": False})
        self.assertEqual(result.rejected_count, 2)
        self.assertEqual(
            reasons(result), {(INACCESSIBLE, "CURRENT_ACL_NOT_GRANTED"): 2}
        )
        self.assertNotIn("private-a", repr(result))
        self.assertNotIn("private-b", repr(result))

    def test_output_order_and_repeated_judgment_are_deterministic(self):
        refs = [source("z-last"), source("a-first")]
        versions = {"z-last": "v1", "a-first": "v1"}
        acl = {"z-last": True, "a-first": True}
        before = copy.deepcopy((refs, versions, acl))
        first = judge(refs, versions=versions, acl=acl)
        second = judge(list(reversed(refs)), versions=versions, acl=acl)
        self.assertEqual(first, second)
        self.assertEqual(
            [item.identity for item in first.references], ["a-first", "z-last"]
        )
        self.assertEqual((refs, versions, acl), before)

    def test_frozen_evidence_cannot_be_promoted_or_relabelled(self):
        result = judge([source()])
        with self.assertRaises(FrozenInstanceError):
            result.references[0].identity = "other"
        self.assertFalse(hasattr(result, "learning_promotion"))
        self.assertFalse(hasattr(result, "alert"))

    def test_source_structure_is_bounded_and_strictly_typed(self):
        with self.assertRaises(TypeError):
            source(superseded=1)
        with self.assertRaises(ValueError):
            source(identity=" doc ")
        with self.assertRaises(ValueError):
            source(version="")
        with self.assertRaises(TypeError):
            judge_source_freshness(
                [{"identity": "doc"}],
                current_versions={},
                current_acl={},
                reference_time=REFERENCE,
            )

    def test_input_cardinality_is_bounded(self):
        too_many = [source(f"doc-{i}") for i in range(MAX_SOURCE_REFS + 1)]
        with self.assertRaisesRegex(ValueError, "at most"):
            judge(too_many)
        with self.assertRaisesRegex(ValueError, "at most"):
            judge([], versions={str(i): "v1" for i in range(MAX_SOURCE_REFS + 1)})

    def test_generator_input_is_supported_without_wall_clock(self):
        refs = (source(identity) for identity in ("b", "a"))
        result = judge(refs)
        self.assertEqual([item.identity for item in result.references], ["a", "b"])
        self.assertEqual(result.reference_time, REFERENCE)


if __name__ == "__main__":
    unittest.main(verbosity=2)
