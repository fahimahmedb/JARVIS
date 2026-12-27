"""Synthetic V27 tests for bounded schema boundaries and idempotent replay."""

from __future__ import annotations

from copy import deepcopy
import importlib
import json
import pathlib
import sys
import unittest

_HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))

import v27_schema_boundary_idempotent_replay as replay  # noqa: E402
from structured_intent_schema import SCHEMA_VERSION  # noqa: E402


def _wired_base_module():
    """Return the single validator module object the replay layer delegates to.

    Resolution follows the replay module's own binding, so the wiring proof is
    checked against what production code actually calls, whether it resolved
    the sibling as a bare module or through the repository package path.
    """

    module = sys.modules.get(replay.validate_structured_intent.__module__)
    if module is None:  # pragma: no cover - binding is always a loaded module
        module = importlib.import_module(replay.validate_structured_intent.__module__)
    return module


base_schema = _wired_base_module()
BASE_SCHEMA_FILE = (_HERE / "structured_intent_schema.py").resolve()

RECEIPT = {"trial": "synthetic", "lot": "V27-AI-M02-SCHEMA-BOUNDARY-IDEMPOTENT"}


def make_intent(index: int = 1, **changes):
    intent = {
        "intent_id": f"intent-{index}",
        "intent": "summarize",
        "source": "doc",
        "revision": f"rev-{index}",
        "right": f"right-{index}",
        "evidence_needs": [],
        "actual_effect": "none",
    }
    intent.update(changes)
    return intent


def make_pair(count: int = 1, intent_changes=None, receipt=None):
    """Build a proposal/envelope pair that the base validator accepts."""

    intents = [
        make_intent(index + 1, **(intent_changes or {})) for index in range(count)
    ]
    proposal = {
        "schema_version": SCHEMA_VERSION,
        "intents": intents,
        "receipt": deepcopy(RECEIPT if receipt is None else receipt),
    }
    envelope = {
        "schema_version": SCHEMA_VERSION,
        "allowed_intents": [
            {
                name: intent[name]
                for name in ("intent_id", "intent", "source", "revision", "right")
            }
            for intent in intents
        ],
        "minimal_evidence_needs": {intent["intent_id"]: [] for intent in intents},
        "sources": {},
        "current_rights": {},
    }
    for intent in intents:
        revisions = envelope["sources"].setdefault(intent["source"], [])
        if intent["revision"] not in revisions:
            revisions.append(intent["revision"])
        envelope["current_rights"][intent["right"]] = {
            "intent": intent["intent"],
            "source": intent["source"],
            "revision": intent["revision"],
            "status": "active",
        }
    return proposal, envelope


def reorder(value):
    """Deep-copy a JSON-like value with every object's keys reversed."""

    if type(value) is dict:
        return {key: reorder(value[key]) for key in reversed(list(value))}
    if type(value) is list:
        return [reorder(item) for item in value]
    return deepcopy(value)


class RefusalCase(unittest.TestCase):
    """Shared helper asserting a submission raises one stable refusal."""

    def setUp(self):
        self.guard = replay.IntentReplayGuard()

    def assert_refused(self, proposal, envelope, key="key-1", code=None, path=None):
        before_records = self.guard.record_count
        before_effects = self.guard.effects
        with self.assertRaises(replay.SchemaBoundaryError) as caught:
            self.guard.submit(proposal, envelope, key)
        self.assertEqual(before_records, self.guard.record_count)
        self.assertEqual(before_effects, self.guard.effects)
        if code is not None:
            self.assertEqual(code, caught.exception.code)
        if path is not None:
            self.assertEqual(path, caught.exception.path)
        return caught.exception

    def assert_same_result(self, expected, actual):
        """Assert every identity field matches; only the status flag differs."""

        self.assertEqual(expected.idempotency_key, actual.idempotency_key)
        self.assertEqual(expected.request_digest, actual.request_digest)
        self.assertEqual(expected.decision_bytes, actual.decision_bytes)
        self.assertEqual(expected.sequence, actual.sequence)
        self.assertEqual(expected.effect_sequence, actual.effect_sequence)
        self.assertEqual(expected.intent_count, actual.intent_count)


class TestNominalAcceptance(RefusalCase):
    def test_single_intent_commits_once(self):
        proposal, envelope = make_pair()
        outcome = self.guard.submit(proposal, envelope, "key-1")
        self.assertEqual(replay.COMMITTED, outcome.status)
        self.assertTrue(outcome.committed)
        self.assertFalse(outcome.duplicate)
        self.assertTrue(outcome.should_emit)
        self.assertEqual(1, outcome.intent_count)
        self.assertEqual(0, outcome.sequence)
        self.assertEqual(0, outcome.effect_sequence)
        self.assertEqual(1, self.guard.record_count)
        self.assertEqual(1, self.guard.effect_count)
        self.assertIn(b'"execution_status":"NOT_EXECUTED"', outcome.decision_bytes)
        self.assertIn(b'"execution_admitted":false', outcome.decision_bytes)

    def test_min_boundary_inputs_accepted(self):
        proposal, envelope = make_pair(
            1, intent_changes={"intent_id": "a", "source": "s", "right": "r"}
        )
        outcome = self.guard.submit(proposal, envelope, "a")
        self.assertEqual(replay.COMMITTED, outcome.status)

    def test_max_boundary_inputs_accepted(self):
        long_id = "i" * replay.MAX_INTENT_ID_LENGTH
        long_need = "n" * replay.MAX_EVIDENCE_NEED_LENGTH
        proposal, envelope = make_pair(
            1,
            intent_changes={
                "intent_id": long_id,
                "source": "s" * replay.MAX_TOKEN_LENGTH,
                "right": "r" * replay.MAX_TOKEN_LENGTH,
                "revision": "v" * replay.MAX_TOKEN_LENGTH,
                "intent": "t" * replay.MAX_TOKEN_LENGTH,
            },
        )
        # Distinct max-length needs: the base schema forbids duplicates, so
        # every item keeps the maximum length with a unique two-digit suffix.
        needs = [
            long_need[:-2] + f"{index:02d}"
            for index in range(replay.MAX_EVIDENCE_NEEDS)
        ]
        proposal["intents"][0]["evidence_needs"] = needs
        envelope["minimal_evidence_needs"][long_id] = list(needs)
        outcome = self.guard.submit(
            proposal, envelope, "k" * replay.MAX_IDEMPOTENCY_KEY_LENGTH
        )
        self.assertEqual(replay.COMMITTED, outcome.status)

    def test_max_intents_list_accepted(self):
        proposal, envelope = make_pair(replay.MAX_INTENTS)
        outcome = self.guard.submit(proposal, envelope, "key-many")
        self.assertEqual(replay.COMMITTED, outcome.status)
        self.assertEqual(replay.MAX_INTENTS, outcome.intent_count)

    def test_distinct_keys_commit_separately(self):
        first, envelope = make_pair(1, intent_changes={"intent_id": "intent-a"})
        second, envelope_b = make_pair(
            1, intent_changes={"intent_id": "intent-b", "right": "right-b",
                              "revision": "rev-b"}
        )
        one = self.guard.submit(first, envelope, "key-1")
        two = self.guard.submit(second, envelope_b, "key-2")
        self.assertEqual((0, 1), (one.sequence, two.sequence))
        self.assertEqual((0, 1), (one.effect_sequence, two.effect_sequence))
        self.assertEqual(2, self.guard.record_count)
        self.assertEqual(2, self.guard.effect_count)

    def test_constructor_rejects_bad_capacity(self):
        for bad in (0, -1, replay.MAX_REPLAY_RECORDS + 1, "10", True, None):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    replay.IntentReplayGuard(max_records=bad)


class TestBoundaryLengths(RefusalCase):
    def test_idempotency_key_edges(self):
        proposal, envelope = make_pair()
        cases = [
            ("", "KEY_EMPTY"),
            ("a" * (replay.MAX_IDEMPOTENCY_KEY_LENGTH + 1), "KEY_OVERSIZED"),
            ("_leading", "KEY_MALFORMED"),
            ("has space", "KEY_MALFORMED"),
            ("trailing ", "KEY_MALFORMED"),
            ("ünïcode", "KEY_MALFORMED"),
            (None, "KEY_NOT_TEXT"),
            (7, "KEY_NOT_TEXT"),
            (["key"], "KEY_NOT_TEXT"),
        ]
        for key, code in cases:
            with self.subTest(key=key):
                self.assert_refused(proposal, envelope, key=key, code=code)

    def test_intent_id_over_max(self):
        proposal, envelope = make_pair(
            1, intent_changes={"intent_id": "i" * (replay.MAX_INTENT_ID_LENGTH + 1)}
        )
        error = self.assert_refused(
            proposal, envelope, code="FIELD_OVERSIZED", path="$.intents[0].intent_id"
        )
        self.assertIn(str(replay.MAX_INTENT_ID_LENGTH), error.message)

    def test_token_over_max(self):
        proposal, envelope = make_pair(
            1, intent_changes={"source": "s" * (replay.MAX_TOKEN_LENGTH + 1)}
        )
        self.assert_refused(
            proposal, envelope, code="FIELD_OVERSIZED", path="$.intents[0].source"
        )

    def test_evidence_need_over_max(self):
        proposal, envelope = make_pair(
            1,
            intent_changes={
                "evidence_needs": ["n" * (replay.MAX_EVIDENCE_NEED_LENGTH + 1)]
            },
        )
        self.assert_refused(
            proposal,
            envelope,
            code="FIELD_OVERSIZED",
            path="$.intents[0].evidence_needs[0]",
        )

    def test_evidence_list_over_max(self):
        needs = [f"need-{index}" for index in range(replay.MAX_EVIDENCE_NEEDS + 1)]
        proposal, envelope = make_pair(1, intent_changes={"evidence_needs": needs})
        self.assert_refused(
            proposal,
            envelope,
            code="LIST_OVERSIZED",
            path="$.intents[0].evidence_needs",
        )

    def test_intents_list_over_max(self):
        proposal, envelope = make_pair(replay.MAX_INTENTS + 1)
        self.assert_refused(
            proposal, envelope, code="LIST_OVERSIZED", path="$.intents"
        )

    def test_intents_list_empty_refused(self):
        proposal, envelope = make_pair(1)
        proposal["intents"] = []
        envelope["allowed_intents"] = [
            {
                name: "x"
                for name in ("intent_id", "intent", "source", "revision", "right")
            }
        ]
        envelope["minimal_evidence_needs"] = {"x": []}
        envelope["sources"] = {"x": ["x"]}
        envelope["current_rights"] = {
            "x": {
                "intent": "x",
                "source": "x",
                "revision": "x",
                "status": "active",
            }
        }
        self.assert_refused(
            proposal, envelope, code="EMPTY_INTENT_LIST", path="$.intents"
        )

    def test_deterministic_code_for_same_oversize_content(self):
        proposal, envelope = make_pair(
            1, intent_changes={"intent_id": "i" * 65}
        )
        codes = set()
        paths = set()
        for _ in range(3):
            error = self.assert_refused(reorder(deepcopy(proposal)), reorder(
                deepcopy(envelope)), key="key-det", code="FIELD_OVERSIZED")
            codes.add(error.code)
            paths.add(error.path)
        self.assertEqual({"FIELD_OVERSIZED"}, codes)
        self.assertEqual({"$.intents[0].intent_id"}, paths)


class TestEnumEdges(RefusalCase):
    def test_actual_effect_lowercase_none_accepted(self):
        proposal, envelope = make_pair()
        outcome = self.guard.submit(proposal, envelope, "key-enum")
        self.assertEqual(replay.COMMITTED, outcome.status)

    def test_actual_effect_uppercase_refused(self):
        proposal, envelope = make_pair(1, intent_changes={"actual_effect": "NONE"})
        self.assert_refused(
            proposal,
            envelope,
            code="UNSUPPORTED_ACTUAL_EFFECT",
            path="$.intents[0].actual_effect",
        )

    def test_actual_effect_padded_refused(self):
        proposal, envelope = make_pair(1, intent_changes={"actual_effect": "none "})
        self.assert_refused(
            proposal,
            envelope,
            code="INVALID_FIELD_VALUE",
            path="$.intents[0].actual_effect",
        )

    def test_actual_effect_missing_refused(self):
        proposal, envelope = make_pair()
        del proposal["intents"][0]["actual_effect"]
        self.assert_refused(
            proposal,
            envelope,
            code="MISSING_FIELD",
            path="$.intents[0].actual_effect",
        )

    def test_right_revoked_edge_refused(self):
        proposal, envelope = make_pair()
        envelope["current_rights"]["right-1"]["status"] = "revoked"
        self.assert_refused(
            proposal,
            envelope,
            code="RIGHT_REVOKED",
            path="$.intents[0].right",
        )

    def test_right_unknown_status_edge_refused(self):
        proposal, envelope = make_pair()
        envelope["current_rights"]["right-1"]["status"] = "suspended"
        self.assert_refused(
            proposal,
            envelope,
            code="RIGHT_NOT_ACTIVE",
            path="$.intents[0].right",
        )

    def test_right_scope_mismatch_refused(self):
        proposal, envelope = make_pair()
        envelope["current_rights"]["right-1"]["revision"] = "rev-other"
        self.assert_refused(
            proposal,
            envelope,
            code="RIGHT_SCOPE_MISMATCH",
            path="$.intents[0].right",
        )

    def test_outside_grant_refused(self):
        proposal, envelope = make_pair()
        proposal["intents"][0]["intent"] = "delete-everything"
        self.assert_refused(
            proposal, envelope, code="INTENT_OUTSIDE_GRANT", path="$.intents[0]"
        )

    def test_wrong_schema_version_refused(self):
        proposal, envelope = make_pair()
        proposal["schema_version"] = SCHEMA_VERSION + ".2"
        self.assert_refused(
            proposal,
            envelope,
            code="UNSUPPORTED_SCHEMA_VERSION",
            path="$.schema_version",
        )


class TestFailClosed(RefusalCase):
    def test_unknown_top_level_field(self):
        proposal, envelope = make_pair()
        proposal["extra"] = {}
        self.assert_refused(
            proposal, envelope, code="UNSUPPORTED_FIELD", path="$.extra"
        )

    def test_unknown_intent_field(self):
        proposal, envelope = make_pair(1, intent_changes={"priority": 1})
        self.assert_refused(
            proposal,
            envelope,
            code="UNSUPPORTED_FIELD",
            path="$.intents[0].priority",
        )

    def test_malformed_nested_intent(self):
        proposal, envelope = make_pair()
        proposal["intents"][0] = "not-an-object"
        self.assert_refused(
            proposal, envelope, code="MALFORMED_INTENT", path="$.intents[0]"
        )

    def test_malformed_evidence_needs(self):
        proposal, envelope = make_pair(1, intent_changes={"evidence_needs": "needs"})
        self.assert_refused(
            proposal,
            envelope,
            code="INVALID_FIELD_VALUE",
            path="$.intents[0].evidence_needs",
        )

    def test_malformed_proposal(self):
        _, envelope = make_pair()
        self.assert_refused(
            [], envelope, code="MALFORMED_PROPOSAL", path="$"
        )

    def test_malformed_envelope(self):
        proposal, _ = make_pair()
        self.assert_refused(
            proposal, "nope", code="MALFORMED_ENVELOPE", path="envelope"
        )

    def test_missing_envelope_field(self):
        proposal, envelope = make_pair()
        del envelope["sources"]
        self.assert_refused(
            proposal, envelope, code="MISSING_FIELD", path="envelope.sources"
        )

    def test_non_finite_receipt_refused(self):
        proposal, envelope = make_pair(receipt={"value": float("nan")})
        self.assert_refused(
            proposal, envelope, code="INVALID_CANONICAL_VALUE", path="$"
        )

    def test_non_serializable_receipt_refused(self):
        proposal, envelope = make_pair(receipt={"value": {1, 2, 3}})
        self.assert_refused(
            proposal, envelope, code="INVALID_CANONICAL_VALUE", path="$"
        )

    def test_refusals_leave_no_partial_state_then_valid_still_commits(self):
        proposal, envelope = make_pair()
        broken = deepcopy(proposal)
        broken["intents"].append("not-an-object")
        for attempt in (
            (broken, envelope, "key-broken-intent"),
            (proposal, envelope, ""),
            (proposal, envelope, "bad key"),
            (proposal, envelope, "path/../traversal"),
        ):
            with self.subTest(key=attempt[2]):
                with self.assertRaises(replay.BoundaryReplayError):
                    self.guard.submit(*attempt)
        self.assertEqual(0, self.guard.record_count)
        self.assertEqual((), self.guard.effects)
        outcome = self.guard.submit(proposal, envelope, "key-valid")
        self.assertEqual(replay.COMMITTED, outcome.status)
        self.assertEqual(0, outcome.sequence)
        self.assertEqual(0, outcome.effect_sequence)
        self.assertEqual(1, self.guard.record_count)
        self.assertEqual(1, self.guard.effect_count)

    def test_error_codes_stable_across_runs(self):
        codes = []
        for _ in range(2):
            guard = replay.IntentReplayGuard()
            proposal, envelope = make_pair(1, intent_changes={"extra": 1})
            with self.assertRaises(replay.SchemaBoundaryError) as caught:
                guard.submit(proposal, envelope, "key-stable")
            codes.append((caught.exception.code, caught.exception.path))
        self.assertEqual(1, len(set(codes)))


class TestIdempotentReplay(RefusalCase):
    def test_identical_replay_returns_same_outcome_without_effect(self):
        proposal, envelope = make_pair()
        committed = self.guard.submit(proposal, envelope, "key-1")
        effects_after_commit = self.guard.effects
        replayed = self.guard.submit(deepcopy(proposal), deepcopy(envelope), "key-1")
        self.assertEqual(replay.REPLAYED, replayed.status)
        self.assertTrue(replayed.duplicate)
        self.assertFalse(replayed.should_emit)
        self.assertFalse(replayed.committed)
        self.assert_same_result(committed, replayed)
        self.assertEqual(1, self.guard.record_count)
        self.assertEqual(1, self.guard.effect_count)
        self.assertEqual(effects_after_commit, self.guard.effects)
        for _ in range(3):
            again = self.guard.submit(proposal, envelope, "key-1")
            self.assert_same_result(committed, again)
        self.assertEqual(1, self.guard.record_count)
        self.assertEqual(1, self.guard.effect_count)

    def test_replay_survives_key_reordering(self):
        proposal, envelope = make_pair()
        committed = self.guard.submit(proposal, envelope, "key-1")
        shuffled = self.guard.submit(reorder(proposal), reorder(envelope), "key-1")
        self.assertEqual(replay.REPLAYED, shuffled.status)
        self.assert_same_result(committed, shuffled)

    def test_array_order_is_part_of_identity(self):
        needs = ["need-a", "need-b"]
        proposal, envelope = make_pair(
            1, intent_changes={"evidence_needs": list(needs)}
        )
        envelope["minimal_evidence_needs"]["intent-1"] = list(needs)
        committed = self.guard.submit(proposal, envelope, "key-order")
        swapped, envelope_swapped = make_pair(
            1, intent_changes={"evidence_needs": list(reversed(needs))}
        )
        envelope_swapped["minimal_evidence_needs"]["intent-1"] = list(reversed(needs))
        with self.assertRaises(replay.ReplayConflictError):
            self.guard.submit(swapped, envelope_swapped, "key-order")
        self.assertEqual(1, self.guard.record_count)
        self.assertEqual(1, self.guard.effect_count)

    def test_decision_bytes_identical_across_fresh_guards(self):
        proposal, envelope = make_pair()
        first = replay.IntentReplayGuard().submit(proposal, envelope, "key-1")
        second = replay.IntentReplayGuard().submit(proposal, envelope, "key-1")
        self.assertEqual(first.decision_bytes, second.decision_bytes)
        self.assertEqual(first.request_digest, second.request_digest)

    def test_canonical_request_bytes_match_guard_digest(self):
        proposal, envelope = make_pair(2)
        canonical, digest = replay.canonical_request_bytes(proposal, envelope)
        outcome = self.guard.submit(proposal, envelope, "key-canon")
        self.assertEqual(digest, outcome.request_digest)
        self.assertEqual(canonical, self.guard.records[0].request_bytes)
        # A fresh guard sees the reordered payload as content-identical, so it
        # commits with the exact same digest and decision bytes.
        other = replay.IntentReplayGuard()
        resubmitted = other.submit(
            reorder(deepcopy(proposal)), reorder(deepcopy(envelope)), "key-canon"
        )
        self.assertEqual(replay.COMMITTED, resubmitted.status)
        self.assertEqual(digest, resubmitted.request_digest)
        self.assertEqual(outcome.decision_bytes, resubmitted.decision_bytes)

    def test_effects_are_detached_and_ordered(self):
        first, envelope_a = make_pair(1, intent_changes={"intent_id": "intent-a"})
        second, envelope_b = make_pair(
            1, intent_changes={"intent_id": "intent-b", "right": "right-b",
                              "revision": "rev-b"}
        )
        self.guard.submit(first, envelope_a, "key-1")
        self.guard.submit(second, envelope_b, "key-2")
        self.guard.submit(first, envelope_a, "key-1")
        effects = self.guard.effects
        self.assertEqual(2, len(effects))
        self.assertEqual([0, 1], [effect["sequence"] for effect in effects])
        self.assertEqual(["key-1", "key-2"],
                         [effect["idempotency_key"] for effect in effects])
        effects[0]["sequence"] = 99
        self.assertEqual(0, self.guard.effects[0]["sequence"])

    def test_outcome_records_are_frozen(self):
        proposal, envelope = make_pair()
        outcome = self.guard.submit(proposal, envelope, "key-1")
        with self.assertRaises(Exception):
            outcome.status = "HACKED"  # type: ignore[misc]
        record = self.guard.records[0]
        with self.assertRaises(Exception):
            record.request_digest = "0" * 64  # type: ignore[misc]
        self.assertNotIn("request_bytes", repr(record))


class TestReplayConflict(RefusalCase):
    def test_mutated_payload_same_key_is_conflict(self):
        proposal, envelope = make_pair()
        committed = self.guard.submit(proposal, envelope, "key-1")
        mutated, envelope_mutated = make_pair(
            1, intent_changes={"revision": "rev-9"}
        )
        with self.assertRaises(replay.ReplayConflictError) as caught:
            self.guard.submit(mutated, envelope_mutated, "key-1")
        error = caught.exception
        self.assertEqual("REPLAY_CONFLICT", error.code)
        self.assertEqual("key-1", error.idempotency_key)
        self.assertEqual(committed.request_digest, error.expected_digest)
        self.assertNotEqual(committed.request_digest, error.actual_digest)
        self.assertEqual(1, self.guard.record_count)
        self.assertEqual(1, self.guard.effect_count)
        stored = self.guard.records[0]
        self.assertEqual(committed.request_digest, stored.request_digest)
        self.assertEqual(committed.decision_bytes, stored.decision_bytes)

    def test_conflict_leaves_original_replayable(self):
        proposal, envelope = make_pair()
        committed = self.guard.submit(proposal, envelope, "key-1")
        mutated = deepcopy(proposal)
        mutated["intents"][0]["intent"] = "exfiltrate"
        envelope_mutated = deepcopy(envelope)
        envelope_mutated["allowed_intents"][0]["intent"] = "exfiltrate"
        envelope_mutated["current_rights"]["right-1"]["intent"] = "exfiltrate"
        with self.assertRaises(replay.ReplayConflictError):
            self.guard.submit(mutated, envelope_mutated, "key-1")
        again = self.guard.submit(proposal, envelope, "key-1")
        self.assertEqual(replay.REPLAYED, again.status)
        self.assert_same_result(committed, again)

    def test_mutated_envelope_alone_is_conflict(self):
        proposal, envelope = make_pair()
        self.guard.submit(proposal, envelope, "key-1")
        widened = deepcopy(envelope)
        widened["sources"]["doc"].append("rev-2")
        with self.assertRaises(replay.ReplayConflictError):
            self.guard.submit(deepcopy(proposal), widened, "key-1")
        self.assertEqual(1, self.guard.record_count)
        self.assertEqual(1, self.guard.effect_count)

    def test_mutated_receipt_is_conflict(self):
        proposal, envelope = make_pair()
        self.guard.submit(proposal, envelope, "key-1")
        tampered = deepcopy(proposal)
        tampered["receipt"]["trial"] = "tampered"
        with self.assertRaises(replay.ReplayConflictError):
            self.guard.submit(tampered, envelope, "key-1")
        self.assertEqual(1, self.guard.effect_count)

    def test_conflict_does_not_consume_capacity_or_key(self):
        guard = replay.IntentReplayGuard(max_records=2)
        proposal, envelope = make_pair()
        guard.submit(proposal, envelope, "key-1")
        mutated = deepcopy(proposal)
        mutated["receipt"]["trial"] = "mutated-under-committed-key"
        with self.assertRaises(replay.ReplayConflictError):
            guard.submit(mutated, envelope, "key-1")
        self.assertEqual(1, guard.record_count)
        self.assertEqual(1, guard.effect_count)
        other, envelope_other = make_pair(
            1, intent_changes={"intent_id": "intent-b", "right": "right-b",
                              "revision": "rev-b"}
        )
        outcome = guard.submit(other, envelope_other, "key-2")
        self.assertEqual(replay.COMMITTED, outcome.status)
        self.assertEqual(1, outcome.sequence)

    def test_capacity_refusal_keeps_ledger_intact(self):
        guard = replay.IntentReplayGuard(max_records=2)
        first, envelope_a = make_pair(1, intent_changes={"intent_id": "intent-a"})
        second, envelope_b = make_pair(
            1, intent_changes={"intent_id": "intent-b", "right": "right-b",
                              "revision": "rev-b"}
        )
        guard.submit(first, envelope_a, "key-1")
        guard.submit(second, envelope_b, "key-2")
        third, envelope_c = make_pair(
            1, intent_changes={"intent_id": "intent-c", "right": "right-c",
                              "revision": "rev-c"}
        )
        with self.assertRaises(replay.ReplayCapacityError) as caught:
            guard.submit(third, envelope_c, "key-3")
        self.assertEqual("REPLAY_CAPACITY", caught.exception.code)
        self.assertEqual(2, guard.record_count)
        self.assertEqual(2, guard.effect_count)
        replayed = guard.submit(first, envelope_a, "key-1")
        self.assertEqual(replay.REPLAYED, replayed.status)


class TestExecutionPathWiring(unittest.TestCase):
    """Prove the replay layer is wired to the repository's real validator.

    These checks pin the integration surface that an existing execution path
    consumes: the tracked sibling module ``structured_intent_schema`` itself
    (function and type identity, not a local copy), its verdicts and error
    codes, and its unchanged ``NOT_EXECUTED`` / ``execution_admitted``
    boundary, while coexisting with the tracked v27 replay-guard module.
    """

    def test_module_delegates_to_repository_validator(self):
        # The replay module calls the repository function object itself.
        self.assertIs(
            replay.validate_structured_intent,
            base_schema.validate_structured_intent,
        )
        self.assertIs(replay.ValidationResult, base_schema.ValidationResult)
        self.assertEqual(
            base_schema.SCHEMA_VERSION, replay.SCHEMA_VERSION
        )

    def test_validator_is_the_tracked_sibling_file(self):
        base_file = pathlib.Path(base_schema.__file__).resolve()
        self.assertEqual("structured_intent_schema.py", base_file.name)
        self.assertEqual(BASE_SCHEMA_FILE, base_file)
        self.assertEqual(_HERE, pathlib.Path(replay.__file__).resolve().parent)

    def test_validator_loaded_once_and_unpatched_after_sibling_imports(self):
        # Coexist with the tracked existing replay-guard execution path in one
        # process; neither module rebinds the repository validator.
        guard_path = _HERE / "v27_idempotent_schema_replay_guard.py"
        self.assertTrue(guard_path.is_file())
        guard_mod = importlib.import_module("v27_idempotent_schema_replay_guard")
        self.assertIsNotNone(guard_mod.ReplayGuard)
        self.assertIsNot(replay.BoundaryReplayError, guard_mod.ReplayGuardError)
        self.assertIs(
            replay.validate_structured_intent,
            base_schema.validate_structured_intent,
        )
        self.assertIs(sys.modules[base_schema.__name__], base_schema)
        # Every import spelling that coexists here loads the same tracked file,
        # never a stale copy from elsewhere on sys.path.
        for name, module in list(sys.modules.items()):
            if name.split(".")[-1] != "structured_intent_schema":
                continue
            loaded = getattr(module, "__file__", None)
            if loaded is not None:
                self.assertEqual(BASE_SCHEMA_FILE, pathlib.Path(loaded).resolve())

    def test_accepted_result_is_the_repository_result_object(self):
        """The layer passes through the validator's object, never a rebuild."""

        proposal, envelope = make_pair(2)
        truth = base_schema.validate_structured_intent(deepcopy(proposal), envelope)
        self.assertTrue(truth.accepted)
        observed = []
        wired = replay.validate_structured_intent

        def spy(*args):
            result = wired(*args)
            observed.append(result)
            return result

        replay.validate_structured_intent = spy
        try:
            actual = replay.validate_intent_payload(proposal, envelope)
        finally:
            replay.validate_structured_intent = wired
        self.assertEqual(1, len(observed))
        self.assertIs(observed[0], actual)
        self.assertIs(base_schema.ValidationResult, type(actual))
        self.assertEqual(truth, actual)
        self.assertIs(
            replay.validate_structured_intent,
            base_schema.validate_structured_intent,
        )

    def test_refusals_parity_with_base_first_error(self):
        """Every base refusal surfaces with the same code and path exactly."""

        def mutate_unknown_field(p, e):
            p["extra"] = {}

        def mutate_unknown_intent_field(p, e):
            p["intents"][0]["priority"] = 1

        def mutate_malformed_intent(p, e):
            p["intents"][0] = "not-an-object"

        def mutate_malformed_needs(p, e):
            p["intents"][0]["evidence_needs"] = "needs"

        def mutate_upper_effect(p, e):
            p["intents"][0]["actual_effect"] = "NONE"

        def mutate_padded_effect(p, e):
            p["intents"][0]["actual_effect"] = "none "

        def mutate_revoked_right(p, e):
            e["current_rights"]["right-1"]["status"] = "revoked"

        def mutate_scope_mismatch(p, e):
            e["current_rights"]["right-1"]["revision"] = "rev-other"

        def mutate_outside_grant(p, e):
            p["intents"][0]["intent"] = "delete-everything"

        def mutate_schema_version(p, e):
            p["schema_version"] = SCHEMA_VERSION + ".2"

        def mutate_missing_envelope_field(p, e):
            del e["sources"]

        for name, mutate in (
            ("unknown_field", mutate_unknown_field),
            ("unknown_intent_field", mutate_unknown_intent_field),
            ("malformed_intent", mutate_malformed_intent),
            ("malformed_needs", mutate_malformed_needs),
            ("upper_effect", mutate_upper_effect),
            ("padded_effect", mutate_padded_effect),
            ("revoked_right", mutate_revoked_right),
            ("scope_mismatch", mutate_scope_mismatch),
            ("outside_grant", mutate_outside_grant),
            ("schema_version", mutate_schema_version),
            ("missing_envelope_field", mutate_missing_envelope_field),
        ):
            with self.subTest(case=name):
                proposal, envelope = make_pair()
                mutate(proposal, envelope)
                expected = base_schema.validate_structured_intent(
                    deepcopy(proposal), deepcopy(envelope)
                )
                self.assertFalse(expected.accepted)
                first = expected.errors[0]
                with self.assertRaises(replay.SchemaBoundaryError) as caught:
                    replay.validate_intent_payload(proposal, envelope)
                self.assertEqual(first.code, caught.exception.code)
                self.assertEqual(first.path, caught.exception.path)

    def test_committed_decision_inherits_repository_execution_boundary(self):
        """The committed decision mirrors the validator's explicit boundary."""

        proposal, envelope = make_pair(2)
        result = base_schema.validate_structured_intent(proposal, envelope)
        self.assertTrue(result.accepted)
        guard = replay.IntentReplayGuard()
        outcome = guard.submit(proposal, envelope, "key-boundary")
        decision = json.loads(outcome.decision_bytes.decode("utf-8"))
        self.assertEqual(result.execution_status, decision["execution_status"])
        self.assertEqual(result.execution_admitted, decision["execution_admitted"])
        self.assertEqual(result.intent_count, outcome.intent_count)
        # The replay envelope keeps its own versioned identity distinct from
        # the intent schema version it validates against.
        self.assertEqual(replay.REPLAY_SCHEMA_VERSION, decision["schema_version"])
        self.assertNotEqual(base_schema.SCHEMA_VERSION, decision["schema_version"])
        self.assertEqual("ACCEPTED", decision["decision"])


if __name__ == "__main__":
    unittest.main()
