"""Exact-fixture DEV tests for R09 user-intervention evidence classification.

Deterministic, offline, no external effects. Covers the public synthetic
author fixture, dedup/conflict rejection, unknown-actor separation, and the
rule that savings are never claimed without a matched comparable baseline
plus actual time.
"""

import copy
import unittest

from user_intervention_evidence import (
    SCHEMA,
    EvidenceFixtureError,
    classify,
)

# Public synthetic author fixture, embedded exactly as authored for
# B233-R09-USER-INTERVENTION-EVIDENCE.
AUTHOR_FIXTURE = {
    "events": [
        {"actor": "OWNER", "id": "A", "kind": "REQUIRED_APPROVAL",
         "receipt": "synthetic-A"},
        {"actor": "OWNER", "id": "B", "kind": "CLARIFICATION",
         "receipt": "synthetic-B"},
        {"actor": "JARVIS", "id": "C", "kind": "AUTOMATED_STEP",
         "receipt": "synthetic-C"},
        {"actor": "OWNER", "id": "D", "kind": "TECHNICAL_RETRY",
         "receipt": "synthetic-D"},
        {"actor": "OWNER", "id": "E", "kind": "REQUIRED_APPROVAL",
         "receipt": "synthetic-E"},
        {"actor": "JARVIS", "id": "F", "kind": "AUTOMATED_STEP",
         "receipt": "synthetic-F"},
        {"actor": "OWNER", "id": "E", "kind": "REQUIRED_APPROVAL",
         "receipt": "synthetic-E"},
    ],
    "expected": {
        "automated_steps": 2,
        "clarifications": 1,
        "duplicate_events": 1,
        "owner_actions": 4,
        "proven_avoidable_owner_actions": None,
        "proven_time_saved_s": None,
        "required_approvals": 2,
        "technical_retries": 1,
        "unique_events": 6,
    },
    "journey": "document-dossier",
    "matched_baseline": None,
    "schema": "R09-USER-INTERVENTION-EVIDENCE-FIXTURE/1",
    "scope": "SYNTHETIC_CIVIL_NOT_SAVINGS_PROOF",
    "user_active_seconds": None,
}


def make_event(actor="OWNER", event_id="X", kind="CLARIFICATION",
               receipt="synthetic-X"):
    return {"actor": actor, "id": event_id, "kind": kind, "receipt": receipt}


def make_fixture(events, journey="document-dossier", matched_baseline=None,
                 user_active_seconds=None, scope="SYNTHETIC_CIVIL_NOT_SAVINGS_PROOF"):
    return {
        "events": events,
        "journey": journey,
        "matched_baseline": matched_baseline,
        "schema": SCHEMA,
        "scope": scope,
        "user_active_seconds": user_active_seconds,
    }


class AuthorFixtureTest(unittest.TestCase):
    def test_author_fixture_matches_every_expected_field(self):
        result = classify(copy.deepcopy(AUTHOR_FIXTURE))
        for key, want in AUTHOR_FIXTURE["expected"].items():
            self.assertEqual(result[key], want, "mismatch on %s" % key)

    def test_author_fixture_makes_no_savings_claim(self):
        result = classify(copy.deepcopy(AUTHOR_FIXTURE))
        self.assertIsNone(result["proven_avoidable_owner_actions"])
        self.assertIsNone(result["proven_time_saved_s"])
        self.assertFalse(result["savings_claimed"])

    def test_classification_is_deterministic(self):
        first = classify(AUTHOR_FIXTURE)
        second = classify(AUTHOR_FIXTURE)
        self.assertEqual(first, second)

    def test_input_fixture_is_never_mutated(self):
        frozen = copy.deepcopy(AUTHOR_FIXTURE)
        classify(frozen)
        self.assertEqual(frozen, AUTHOR_FIXTURE)


class DedupAndConflictTest(unittest.TestCase):
    def test_exact_duplicate_collapses_once(self):
        events = [
            make_event(event_id="E", kind="REQUIRED_APPROVAL",
                       receipt="synthetic-E"),
            make_event(event_id="E", kind="REQUIRED_APPROVAL",
                       receipt="synthetic-E"),
        ]
        result = classify(make_fixture(events))
        self.assertEqual(result["unique_events"], 1)
        self.assertEqual(result["duplicate_events"], 1)
        self.assertEqual(result["required_approvals"], 1)
        self.assertEqual(result["owner_actions"], 1)

    def test_altered_duplicate_same_receipt_is_rejected(self):
        events = [
            make_event(event_id="E", kind="REQUIRED_APPROVAL",
                       receipt="synthetic-E"),
            make_event(event_id="E", kind="CLARIFICATION",
                       receipt="synthetic-E"),
        ]
        with self.assertRaises(EvidenceFixtureError) as caught:
            classify(make_fixture(events))
        self.assertEqual(caught.exception.code, "duplicate_id_conflict")

    def test_altered_duplicate_same_id_new_receipt_is_rejected(self):
        events = [
            make_event(event_id="E", kind="REQUIRED_APPROVAL",
                       receipt="synthetic-E"),
            make_event(event_id="E", kind="REQUIRED_APPROVAL",
                       receipt="synthetic-E-TAMPERED"),
        ]
        with self.assertRaises(EvidenceFixtureError) as caught:
            classify(make_fixture(events))
        self.assertEqual(caught.exception.code, "duplicate_id_conflict")

    def test_receipt_shared_by_distinct_ids_is_rejected(self):
        events = [
            make_event(event_id="A", receipt="synthetic-shared"),
            make_event(event_id="B", receipt="synthetic-shared"),
        ]
        with self.assertRaises(EvidenceFixtureError) as caught:
            classify(make_fixture(events))
        self.assertEqual(caught.exception.code, "receipt_conflict")


class CategorySeparationTest(unittest.TestCase):
    def test_all_categories_are_distinguished(self):
        events = [
            make_event(event_id="A", kind="REQUIRED_APPROVAL",
                       receipt="r-a"),
            make_event(event_id="B", kind="CLARIFICATION", receipt="r-b"),
            make_event(event_id="C", actor="JARVIS", kind="AUTOMATED_STEP",
                       receipt="r-c"),
            make_event(event_id="D", kind="TECHNICAL_RETRY", receipt="r-d"),
            make_event(event_id="S", kind="STOP", receipt="r-s"),
        ]
        result = classify(make_fixture(events))
        self.assertEqual(result["required_approvals"], 1)
        self.assertEqual(result["clarifications"], 1)
        self.assertEqual(result["automated_steps"], 1)
        self.assertEqual(result["technical_retries"], 1)
        self.assertEqual(result["stop_events"], 1)
        # Every OWNER event counts as an owner action, including the retry.
        self.assertEqual(result["owner_actions"], 4)
        self.assertEqual(result["unique_events"], 5)
        self.assertEqual(result["duplicate_events"], 0)

    def test_unknown_actor_counted_separately(self):
        events = [
            make_event(event_id="A", kind="REQUIRED_APPROVAL", receipt="r-a"),
            make_event(event_id="U", actor="GUEST", kind="CLARIFICATION",
                       receipt="r-u"),
        ]
        result = classify(make_fixture(events))
        self.assertEqual(result["unknown_actor_events"], 1)
        self.assertEqual(result["clarifications"], 0)
        self.assertEqual(result["owner_actions"], 1)
        self.assertEqual(result["unique_events"], 2)
        self.assertFalse(result["savings_claimed"])


class NoSavingsWithoutBaselineTest(unittest.TestCase):
    def test_comparable_baseline_without_actual_time_keeps_unknowns(self):
        baseline = {"journey": "document-dossier", "user_active_seconds": 900}
        events = [make_event(event_id="D", kind="TECHNICAL_RETRY",
                             receipt="r-d")]
        result = classify(make_fixture(events, matched_baseline=baseline,
                                       user_active_seconds=None))
        self.assertIsNone(result["proven_avoidable_owner_actions"])
        self.assertIsNone(result["proven_time_saved_s"])
        self.assertFalse(result["savings_claimed"])

    def test_actual_time_without_baseline_keeps_unknowns(self):
        events = [make_event(event_id="D", kind="TECHNICAL_RETRY",
                             receipt="r-d")]
        result = classify(make_fixture(events, matched_baseline=None,
                                       user_active_seconds=120))
        self.assertIsNone(result["proven_avoidable_owner_actions"])
        self.assertIsNone(result["proven_time_saved_s"])
        self.assertFalse(result["savings_claimed"])

    def test_non_comparable_journey_baseline_keeps_unknowns(self):
        baseline = {"journey": "other-journey", "user_active_seconds": 900}
        events = [make_event(event_id="D", kind="TECHNICAL_RETRY",
                             receipt="r-d")]
        result = classify(make_fixture(events, matched_baseline=baseline,
                                       user_active_seconds=120))
        self.assertIsNone(result["proven_avoidable_owner_actions"])
        self.assertIsNone(result["proven_time_saved_s"])
        self.assertFalse(result["savings_claimed"])

    def test_matched_baseline_computes_only_avoidable_technical_retries(self):
        baseline = {"journey": "document-dossier", "user_active_seconds": 900}
        events = [
            make_event(event_id="A", kind="REQUIRED_APPROVAL", receipt="r-a"),
            make_event(event_id="S", kind="STOP", receipt="r-s"),
            make_event(event_id="B", kind="CLARIFICATION", receipt="r-b"),
            make_event(event_id="D", kind="TECHNICAL_RETRY", receipt="r-d"),
            make_event(event_id="J", kind="TECHNICAL_RETRY", receipt="r-j",
                       actor="JARVIS"),
        ]
        result = classify(make_fixture(events, matched_baseline=baseline,
                                       user_active_seconds=600))
        # Approvals, STOP and clarifications are never avoidable; only the
        # single OWNER technical retry is attributable.
        self.assertEqual(result["proven_avoidable_owner_actions"], 1)
        self.assertEqual(result["proven_time_saved_s"], 300)
        self.assertTrue(result["savings_claimed"])

    def test_regression_vs_baseline_is_never_claimed_as_saving(self):
        baseline = {"journey": "document-dossier", "user_active_seconds": 100}
        events = [make_event(event_id="D", kind="TECHNICAL_RETRY",
                             receipt="r-d")]
        result = classify(make_fixture(events, matched_baseline=baseline,
                                       user_active_seconds=400))
        self.assertEqual(result["proven_avoidable_owner_actions"], 1)
        self.assertEqual(result["proven_time_saved_s"], 0)


class RejectionTest(unittest.TestCase):
    def test_bad_schema_rejected(self):
        fixture = make_fixture([make_event()])
        fixture["schema"] = "R09-USER-INTERVENTION-EVIDENCE-FIXTURE/2"
        with self.assertRaises(EvidenceFixtureError) as caught:
            classify(fixture)
        self.assertEqual(caught.exception.code, "fixture_bad_schema")

    def test_empty_events_rejected(self):
        with self.assertRaises(EvidenceFixtureError) as caught:
            classify(make_fixture([]))
        self.assertEqual(caught.exception.code, "fixture_bad_events")

    def test_unknown_kind_rejected(self):
        with self.assertRaises(EvidenceFixtureError) as caught:
            classify(make_fixture([make_event(kind="AUTO_APPROVE")]))
        self.assertEqual(caught.exception.code, "event_unknown_kind")

    def test_missing_event_field_rejected(self):
        event = make_event()
        del event["receipt"]
        with self.assertRaises(EvidenceFixtureError) as caught:
            classify(make_fixture([event]))
        self.assertEqual(caught.exception.code, "event_missing_field")

    def test_extra_event_field_rejected(self):
        event = make_event()
        event["severity"] = "high"
        with self.assertRaises(EvidenceFixtureError) as caught:
            classify(make_fixture([event]))
        self.assertEqual(caught.exception.code, "event_unknown_field")

    def test_negative_user_active_seconds_rejected(self):
        with self.assertRaises(EvidenceFixtureError) as caught:
            classify(make_fixture([make_event()], user_active_seconds=-5))
        self.assertEqual(caught.exception.code,
                         "fixture_bad_user_active_seconds")

    def test_non_string_actor_rejected(self):
        with self.assertRaises(EvidenceFixtureError) as caught:
            classify(make_fixture([make_event(actor=7)]))
        self.assertEqual(caught.exception.code, "event_bad_actor")


if __name__ == "__main__":
    unittest.main()
