"""Synthetic tests for strict intent boundaries and idempotent replay.

Run from the repository root with the Controller's exact discovery command.
No test performs I/O, uses a model, accesses production data, or is skipped.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import FrozenInstanceError
import json
import pathlib
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import structured_intent_schema as schema_mod  # noqa: E402
import v27_schema_boundary_idempotent_intent_replay as guard  # noqa: E402


REFERENCE = "2026-12-25T12:00:00Z"
CURRENT_VALID_AT = "2026-12-26T00:00:00Z"
OBSERVED_AT = "2026-12-25T11:00:00Z"


def make_envelope():
    return {
        "schema_version": schema_mod.SCHEMA_VERSION,
        "allowed_intents": [
            {
                "intent_id": "i1",
                "intent": "summarize",
                "source": "doc",
                "revision": "v1",
                "right": "r1",
            }
        ],
        "minimal_evidence_needs": {"i1": ["ev-1"]},
        "sources": {"doc": ["v1"]},
        "current_rights": {
            "r1": {
                "intent": "summarize",
                "source": "doc",
                "revision": "v1",
                "status": "active",
            }
        },
    }


def make_proposal(intent_id="i1", receipt=None):
    return {
        "schema_version": schema_mod.SCHEMA_VERSION,
        "intents": [
            {
                "intent_id": intent_id,
                "intent": "summarize",
                "source": "doc",
                "revision": "v1",
                "right": "r1",
                "evidence_needs": ["ev-1"],
                "actual_effect": "none",
            }
        ],
        "receipt": {"note": "synthetic"} if receipt is None else receipt,
    }


def raw(proposal=None, **json_options):
    return json.dumps(make_proposal() if proposal is None else proposal, **json_options)


def fresh_refs(
    valid_at=CURRENT_VALID_AT,
    *,
    identity="doc",
    version="v1",
    observed_at=OBSERVED_AT,
    superseded=False,
):
    return {
        identity: guard.SourceRef(
            identity, version, valid_at, observed_at, superseded=superseded
        )
    }


_DEFAULT = object()


def evaluate(
    payload=_DEFAULT,
    *,
    envelope=None,
    refs=None,
    versions=None,
    acl=None,
    reference_time=REFERENCE,
):
    return guard.evaluate_intent_input(
        raw() if payload is _DEFAULT else payload,
        make_envelope() if envelope is None else envelope,
        source_refs=fresh_refs() if refs is None else refs,
        current_versions={"doc": "v1"} if versions is None else versions,
        current_acl={"doc": True} if acl is None else acl,
        reference_time=reference_time,
    )


def make_ledger(refs=None, versions=None, acl=None, *, envelope=None):
    return guard.IntentReplayLedger(
        make_envelope() if envelope is None else envelope,
        source_refs=fresh_refs() if refs is None else refs,
        current_versions={"doc": "v1"} if versions is None else versions,
        current_acl={"doc": True} if acl is None else acl,
        reference_time=REFERENCE,
    )


class ResultAssertions(unittest.TestCase):
    def assert_rejected(self, result, code, path=None):
        self.assertFalse(result.accepted, result.as_dict())
        self.assertEqual(result.status, "REJECTED", result.as_dict())
        self.assertEqual(result.error_codes, (code,), result.as_dict())
        self.assertIsNone(result.intent_state)
        self.assertFalse(result.execution_admitted)
        self.assertEqual(result.execution_status, guard.NOT_EXECUTED)
        if path is not None:
            self.assertEqual(result.violations[0].path, path)


class TransportBoundaryTests(ResultAssertions):
    def test_nominal_payload_is_accepted_without_execution(self):
        result = evaluate()
        self.assertTrue(result.accepted, result.as_dict())
        self.assertEqual(result.status, "ACCEPTED")
        self.assertFalse(result.duplicate)
        self.assertFalse(result.conflict)
        self.assertEqual(result.violations, ())
        self.assertRegex(result.payload_digest, r"^[0-9a-f]{64}$")
        self.assertEqual(result.intent_state["intents"][0]["intent_id"], "i1")
        self.assertEqual(result.execution_status, "NOT_EXECUTED")
        self.assertIs(result.execution_admitted, False)
        self.assertIs(result.intent_state["execution_admitted"], False)

    def test_evaluation_and_serialized_diagnostics_are_deterministic(self):
        first = evaluate()
        second = evaluate()
        self.assertEqual(first, second)
        self.assertEqual(first.as_dict(), second.as_dict())
        self.assertEqual(first.as_dict()["boundary_schema"], guard.BOUNDARY_SCHEMA_VERSION)

    def test_valid_utf8_bytes_are_accepted(self):
        self.assertTrue(evaluate(raw().encode("utf-8")).accepted)

    def test_invalid_utf8_bytes_are_rejected(self):
        self.assert_rejected(evaluate(b"\xff\xfe"), "MALFORMED_JSON", "$")

    def test_malformed_json_variants_are_rejected(self):
        cases = (raw()[:-3], "", "{'schema_version': 'x'}", "{oops")
        for payload in cases:
            with self.subTest(payload=repr(payload[:30])):
                self.assert_rejected(evaluate(payload), "MALFORMED_JSON", "$")

    def test_duplicate_object_keys_are_rejected_not_last_write_wins(self):
        payload = raw().replace(
            '"receipt": {"note": "synthetic"}',
            '"receipt": {"note": "one", "note": "two"}',
        )
        self.assertIn('"note": "one"', payload)
        self.assert_rejected(evaluate(payload), "MALFORMED_JSON", "$")

    def test_non_finite_json_constants_are_rejected(self):
        for literal in ("NaN", "Infinity", "-Infinity"):
            with self.subTest(literal=literal):
                payload = raw().replace(
                    '"note": "synthetic"', f'"note": {literal}'
                )
                self.assert_rejected(evaluate(payload), "MALFORMED_JSON", "$")

    def test_non_object_json_roots_are_rejected(self):
        for payload in ("[]", '"text"', "42", "null", "true"):
            with self.subTest(payload=payload):
                self.assert_rejected(evaluate(payload), "MALFORMED_PAYLOAD", "$")

    def test_non_text_python_inputs_are_rejected(self):
        for payload in (None, 7, 3.5, True, [], {}, bytearray(b"{}")):
            with self.subTest(payload=repr(payload)):
                self.assert_rejected(evaluate(payload), "MALFORMED_PAYLOAD", "$")

    def test_payload_at_exact_byte_limit_reaches_json_parser(self):
        prefix, suffix = '{"note":"', '"}'
        filler = "x" * (guard.MAX_PAYLOAD_BYTES - len(prefix) - len(suffix))
        payload = prefix + filler + suffix
        self.assertEqual(len(payload.encode("utf-8")), guard.MAX_PAYLOAD_BYTES)
        decoded, violations = guard.parse_intent_payload(payload)
        self.assertEqual(violations, ())
        self.assertEqual(decoded["note"], filler)

    def test_oversized_ascii_payload_fails_before_json_parsing(self):
        payload = "x" * (guard.MAX_PAYLOAD_BYTES + 1)
        self.assert_rejected(evaluate(payload), "PAYLOAD_TOO_LARGE", "$")

    def test_utf8_byte_limit_cannot_be_bypassed_with_multibyte_text(self):
        payload = '{"note":"' + "é" * (guard.MAX_PAYLOAD_BYTES // 2) + '"}'
        self.assertLess(len(payload), guard.MAX_PAYLOAD_BYTES)
        self.assertGreater(len(payload.encode("utf-8")), guard.MAX_PAYLOAD_BYTES)
        self.assert_rejected(evaluate(payload), "PAYLOAD_TOO_LARGE", "$")

    def test_lone_surrogate_transport_is_an_encoding_error(self):
        self.assert_rejected(evaluate('{"note":"\ud800"}'), "INVALID_ENCODING", "$")


class SchemaBoundaryTests(ResultAssertions):
    def test_unknown_fields_have_stable_schema_codes_and_paths(self):
        proposal = make_proposal()
        proposal["surprise"] = True
        result = evaluate(raw(proposal))
        self.assert_rejected(result, "UNSUPPORTED_FIELD", "$.surprise")
        proposal = make_proposal()
        proposal["intents"][0]["execute"] = True
        self.assert_rejected(
            evaluate(raw(proposal)),
            "UNSUPPORTED_FIELD",
            "$.intents[0].execute",
        )

    def test_missing_required_fields_fail_before_freshness(self):
        proposal = make_proposal()
        del proposal["intents"][0]["right"]
        self.assert_rejected(
            evaluate(raw(proposal), refs={}),
            "MISSING_FIELD",
            "$.intents[0].right",
        )

    def test_wrong_typed_schema_fields_are_never_coerced(self):
        cases = (
            ("intent_id", 1),
            ("intent", True),
            ("source", None),
            ("revision", 1.0),
            ("right", []),
            ("evidence_needs", {}),
            ("actual_effect", False),
        )
        for field, value in cases:
            with self.subTest(field=field, value=value):
                proposal = make_proposal()
                proposal["intents"][0][field] = value
                self.assert_rejected(
                    evaluate(raw(proposal)),
                    "INVALID_FIELD_VALUE",
                    f"$.intents[0].{field}",
                )

    def test_empty_and_padded_strings_are_not_repaired(self):
        for value in ("", " summarize", "summarize "):
            with self.subTest(value=value):
                proposal = make_proposal()
                proposal["intents"][0]["intent"] = value
                self.assert_rejected(
                    evaluate(raw(proposal)),
                    "INVALID_FIELD_VALUE",
                    "$.intents[0].intent",
                )

    def test_empty_intent_list_cannot_vacuously_pass(self):
        proposal = make_proposal()
        proposal["intents"] = []
        self.assert_rejected(
            evaluate(raw(proposal)), "EMPTY_INTENT_LIST", "$.intents"
        )

    def test_string_at_limit_is_accepted_and_oversize_fails_closed(self):
        at_limit = make_proposal(receipt={"blob": "x" * guard.MAX_STRING_LENGTH})
        self.assertTrue(evaluate(raw(at_limit)).accepted)
        oversized = make_proposal(
            receipt={"blob": "x" * (guard.MAX_STRING_LENGTH + 1)}
        )
        self.assert_rejected(
            evaluate(raw(oversized)), "OVERSIZED_FIELD", "$.receipt.blob"
        )

    def test_container_cardinality_boundaries_are_enforced(self):
        needs = ["ev-1"] + [
            f"need-{index}" for index in range(guard.MAX_CONTAINER_ITEMS - 1)
        ]
        proposal = make_proposal()
        proposal["intents"][0]["evidence_needs"] = needs
        self.assertTrue(evaluate(raw(proposal)).accepted)
        proposal["intents"][0]["evidence_needs"].append("one-too-many")
        self.assert_rejected(
            evaluate(raw(proposal)),
            "MALFORMED_BOUNDARY",
            "$.intents[0].evidence_needs",
        )

    def test_oversized_receipt_object_is_rejected(self):
        receipt = {
            f"key-{index}": index for index in range(guard.MAX_CONTAINER_ITEMS + 1)
        }
        self.assert_rejected(
            evaluate(raw(make_proposal(receipt=receipt))),
            "MALFORMED_BOUNDARY",
            "$.receipt",
        )

    def test_moderate_nesting_is_accepted_and_excess_depth_is_rejected(self):
        moderate = {}
        node = moderate
        for _ in range(3):
            node["child"] = {}
            node = node["child"]
        self.assertTrue(evaluate(raw(make_proposal(receipt=moderate))).accepted)

        excessive = {}
        node = excessive
        for _ in range(guard.MAX_DEPTH + 2):
            node["child"] = {}
            node = node["child"]
        result = evaluate(raw(make_proposal(receipt=excessive)))
        self.assert_rejected(result, "MALFORMED_BOUNDARY")
        self.assertTrue(result.violations[0].path.startswith("$.receipt"))

    def test_huge_integer_and_non_finite_exponent_are_rejected(self):
        huge = make_proposal(receipt={"number": 10 ** guard.MAX_NUMBER_DIGITS})
        self.assert_rejected(
            evaluate(raw(huge)), "OVERSIZED_FIELD", "$.receipt.number"
        )
        payload = raw(make_proposal(receipt={"number": 0})).replace(
            '"number": 0', '"number": 1e400'
        )
        self.assert_rejected(
            evaluate(payload), "MALFORMED_BOUNDARY", "$.receipt.number"
        )

    def test_lone_surrogate_decoded_from_json_is_rejected(self):
        proposal = make_proposal(receipt={"note": "bad \ud800"})
        payload = raw(proposal)
        self.assertIn("\\ud800", payload)
        self.assert_rejected(
            evaluate(payload), "INVALID_ENCODING", "$.receipt.note"
        )

    def test_non_object_envelope_is_rejected(self):
        self.assert_rejected(
            evaluate(envelope=[]), "INVALID_TYPE", "envelope"
        )

    def test_non_json_direct_values_and_keys_are_rejected(self):
        proposal = make_proposal(receipt={"tuple": (1, 2)})
        result = guard.evaluate_intent_payload(
            proposal,
            make_envelope(),
            source_refs=fresh_refs(),
            current_versions={"doc": "v1"},
            current_acl={"doc": True},
            reference_time=REFERENCE,
        )
        self.assert_rejected(result, "INVALID_TYPE", "$.receipt.tuple")
        proposal = make_proposal()
        proposal[7] = "non-string key"
        violations = guard.check_schema_boundaries(proposal, make_envelope())
        self.assertEqual([item.code for item in violations], ["INVALID_TYPE"])

    def test_boundary_layer_precedes_schema_and_produces_no_state(self):
        proposal = make_proposal(receipt={"blob": "x" * (guard.MAX_STRING_LENGTH + 1)})
        proposal["intents"][0]["extra"] = True
        result = evaluate(raw(proposal))
        self.assert_rejected(result, "OVERSIZED_FIELD", "$.receipt.blob")

    def test_inputs_are_not_mutated_and_result_state_is_detached(self):
        proposal = make_proposal()
        envelope = make_envelope()
        refs = fresh_refs()
        before = deepcopy((proposal, envelope, refs))
        result = guard.evaluate_intent_payload(
            proposal,
            envelope,
            source_refs=refs,
            current_versions={"doc": "v1"},
            current_acl={"doc": True},
            reference_time=REFERENCE,
        )
        self.assertTrue(result.accepted)
        self.assertEqual((proposal, envelope, refs), before)
        result.intent_state["intents"].clear()
        self.assertEqual(len(proposal["intents"]), 1)
        serialized = result.as_dict()
        self.assertEqual(serialized["intent_state"]["intents"], [])

    def test_violation_and_result_records_are_immutable(self):
        result = evaluate("not json")
        with self.assertRaises(FrozenInstanceError):
            result.violations[0].code = "OTHER"
        with self.assertRaises(FrozenInstanceError):
            result.accepted = True


class FreshnessBoundaryTests(ResultAssertions):
    def test_current_evidence_is_fresh(self):
        self.assertTrue(evaluate().accepted)

    def test_expired_validity_cutoff_is_stale_not_malformed(self):
        result = evaluate(refs=fresh_refs(valid_at="2026-12-25T00:00:00Z"))
        self.assert_rejected(
            result, "STALE_SOURCE_EVIDENCE", "$.intents[0].revision"
        )

    def test_old_revision_is_stale_even_when_another_revision_is_current(self):
        result = evaluate(
            refs=fresh_refs(version="v2"), versions={"doc": "v2"}
        )
        self.assert_rejected(
            result, "STALE_SOURCE_EVIDENCE", "$.intents[0].revision"
        )

    def test_explicitly_superseded_evidence_is_stale(self):
        result = evaluate(refs=fresh_refs(superseded=True))
        self.assert_rejected(
            result, "STALE_SOURCE_EVIDENCE", "$.intents[0].revision"
        )

    def test_missing_provenance_is_distinct_from_stale(self):
        result = evaluate(refs={})
        self.assert_rejected(
            result, "MISSING_SOURCE_EVIDENCE", "$.intents[0].source"
        )
        self.assertNotEqual(result.error_codes, ("STALE_SOURCE_EVIDENCE",))

    def test_malformed_validity_cutoff_cannot_be_treated_as_fresh(self):
        result = evaluate(refs=fresh_refs(valid_at="not-a-timestamp"))
        self.assert_rejected(
            result, "MALFORMED_FRESHNESS_METADATA", "$.intents[0].source"
        )

    def test_missing_or_naive_timestamps_fail_closed_as_malformed(self):
        cases = (
            fresh_refs(valid_at=None),
            fresh_refs(observed_at=None),
            fresh_refs(observed_at="2026-12-25T11:00:00"),
        )
        for refs in cases:
            with self.subTest(refs=refs):
                self.assert_rejected(
                    evaluate(refs=refs),
                    "MALFORMED_FRESHNESS_METADATA",
                    "$.intents[0].source",
                )

    def test_missing_or_malformed_reference_time_is_not_fresh(self):
        for reference_time in (None, "yesterday", "2026-12-25T12:00:00"):
            with self.subTest(reference_time=reference_time):
                self.assert_rejected(
                    evaluate(reference_time=reference_time),
                    "MALFORMED_FRESHNESS_METADATA",
                    "$.intents[0].source",
                )

    def test_future_observation_is_malformed_not_current(self):
        result = evaluate(
            refs=fresh_refs(observed_at="2026-12-25T23:00:00Z")
        )
        self.assert_rejected(
            result, "MALFORMED_FRESHNESS_METADATA", "$.intents[0].source"
        )

    def test_contradictory_same_identity_metadata_is_malformed(self):
        refs = {
            "first": guard.SourceRef("doc", "v1", CURRENT_VALID_AT, OBSERVED_AT),
            "second": guard.SourceRef(
                "doc", "v1", "2026-12-27T00:00:00Z", OBSERVED_AT
            ),
        }
        self.assert_rejected(
            evaluate(refs=refs),
            "MALFORMED_FRESHNESS_METADATA",
            "$.intents[0].source",
        )

    def test_missing_current_version_registry_entry_fails_closed(self):
        self.assert_rejected(
            evaluate(versions={}),
            "MALFORMED_FRESHNESS_METADATA",
            "$.intents[0].source",
        )

    def test_unauthorized_source_has_its_own_fail_closed_verdict(self):
        for acl in ({}, {"doc": False}, {"doc": 1}, {"doc": None}):
            with self.subTest(acl=acl):
                self.assert_rejected(
                    evaluate(acl=acl),
                    "INACCESSIBLE_SOURCE_EVIDENCE",
                    "$.intents[0].source",
                )

    def test_malformed_registry_containers_return_verdicts_not_exceptions(self):
        cases = (
            {"refs": []},
            {"refs": {"doc": "not-a-source-ref"}},
            {"versions": []},
            {"acl": ()},
        )
        for changes in cases:
            with self.subTest(changes=changes):
                self.assert_rejected(
                    evaluate(**changes), "MALFORMED_FRESHNESS_METADATA"
                )

    def test_oversized_freshness_registries_are_bounded(self):
        refs = fresh_refs()
        for index in range(guard.MAX_CONTAINER_ITEMS):
            identity = f"other-{index}"
            refs[identity] = guard.SourceRef(
                identity, "v1", CURRENT_VALID_AT, OBSERVED_AT
            )
        self.assert_rejected(
            evaluate(refs=refs), "MALFORMED_FRESHNESS_METADATA", "source_refs"
        )


class FingerprintTests(unittest.TestCase):
    def test_canonical_fingerprint_ignores_whitespace_and_object_key_order(self):
        reordered = dict(reversed(list(make_proposal().items())))
        alternate = json.dumps(reordered, indent=4)
        self.assertEqual(guard.payload_fingerprint(raw()), guard.payload_fingerprint(alternate))

    def test_content_or_array_order_changes_change_fingerprint(self):
        altered = make_proposal(receipt={"note": "altered"})
        self.assertNotEqual(
            guard.payload_fingerprint(raw()), guard.payload_fingerprint(raw(altered))
        )
        proposal = make_proposal()
        proposal["intents"][0]["evidence_needs"] = ["ev-1", "ev-2"]
        reversed_needs = deepcopy(proposal)
        reversed_needs["intents"][0]["evidence_needs"].reverse()
        self.assertNotEqual(
            guard.payload_fingerprint(raw(proposal)),
            guard.payload_fingerprint(raw(reversed_needs)),
        )

    def test_malformed_or_boundary_invalid_payload_has_no_fingerprint(self):
        oversized = make_proposal(
            receipt={"blob": "x" * (guard.MAX_STRING_LENGTH + 1)}
        )
        for payload in ("{oops", b"\xff", None, 7, raw(oversized)):
            with self.subTest(payload=repr(payload)[:60]):
                self.assertIsNone(guard.payload_fingerprint(payload))


class IdempotentReplayTests(ResultAssertions):
    def test_first_acceptance_records_exactly_one_state(self):
        ledger = make_ledger()
        result = ledger.submit("k1", raw())
        self.assertTrue(result.accepted)
        self.assertFalse(result.duplicate)
        self.assertEqual(result.idempotency_key, "k1")
        self.assertEqual(result.replay_id, "k1")
        self.assertEqual(ledger.accepted_count, 1)
        self.assertEqual(ledger.record_count, 1)
        self.assertEqual(ledger.evaluation_count, 1)
        self.assertEqual(ledger.accepted_keys, ("k1",))
        self.assertEqual(ledger.accepted_replay_ids, ("k1",))
        self.assertEqual(list(ledger.state), ["k1"])

    def test_identical_replay_returns_original_result_without_mutation(self):
        ledger = make_ledger()
        first = ledger.submit("k1", raw())
        before = deepcopy(ledger.state)
        replay = ledger.submit("k1", raw())
        self.assertTrue(replay.accepted)
        self.assertTrue(replay.duplicate)
        self.assertFalse(replay.conflict)
        self.assertEqual(replay.status, "REPLAYED")
        self.assertEqual(replay.payload_digest, first.payload_digest)
        self.assertEqual(replay.intent_state, first.intent_state)
        self.assertEqual(ledger.state, before)
        self.assertEqual(ledger.accepted_count, 1)
        self.assertEqual(ledger.evaluation_count, 1)

    def test_reformatted_and_reordered_identical_payload_is_a_replay(self):
        ledger = make_ledger()
        first = ledger.submit("k1", raw())
        reordered = dict(reversed(list(make_proposal().items())))
        replay = ledger.replay("k1", json.dumps(reordered, indent=3))
        self.assertTrue(replay.duplicate)
        self.assertEqual(replay.payload_digest, first.payload_digest)
        self.assertEqual(ledger.evaluation_count, 1)

    def test_altered_payload_same_key_is_conflict_not_overwrite(self):
        ledger = make_ledger()
        first = ledger.submit("k1", raw())
        before = deepcopy(ledger.state)
        replay = ledger.submit("k1", raw(make_proposal(receipt={"note": "altered"})))
        self.assertFalse(replay.accepted)
        self.assertFalse(replay.duplicate)
        self.assertTrue(replay.conflict)
        self.assertEqual(replay.status, "REPLAY_CONFLICT")
        self.assertEqual(replay.error_codes, ("REPLAY_CONFLICT",))
        self.assertEqual(replay.violations[0].path, "idempotency_key")
        self.assertIsNone(replay.intent_state)
        self.assertNotEqual(replay.payload_digest, first.payload_digest)
        self.assertEqual(ledger.state, before)
        self.assertEqual(ledger.evaluation_count, 1)
        self.assertTrue(ledger.submit("k1", raw()).accepted)
        self.assertEqual(ledger.accepted_count, 1)

    def test_schema_invalid_alteration_is_conflict_not_a_new_rejection(self):
        ledger = make_ledger()
        ledger.submit("k1", raw())
        altered = make_proposal()
        del altered["intents"][0]["right"]
        replay = ledger.submit("k1", raw(altered))
        self.assertTrue(replay.conflict)
        self.assertEqual(replay.error_codes, ("REPLAY_CONFLICT",))
        self.assertEqual(ledger.evaluation_count, 1)

    def test_malformed_or_oversized_replay_is_conflict(self):
        ledger = make_ledger()
        ledger.submit("k1", raw())
        oversized = make_proposal(
            receipt={"blob": "x" * (guard.MAX_STRING_LENGTH + 1)}
        )
        for payload in ("{oops", b"\xff", None, raw(oversized)):
            with self.subTest(payload=repr(payload)[:60]):
                replay = ledger.submit("k1", payload)
                self.assertTrue(replay.conflict)
                self.assertEqual(replay.error_codes, ("REPLAY_CONFLICT",))
        self.assertEqual(ledger.accepted_count, 1)
        self.assertEqual(ledger.evaluation_count, 1)

    def test_rejected_first_submission_does_not_consume_key(self):
        ledger = make_ledger()
        rejected = ledger.submit("k1", "{oops")
        self.assert_rejected(rejected, "MALFORMED_JSON", "$")
        self.assertEqual(ledger.state, {})
        self.assertEqual(ledger.accepted_count, 0)
        accepted = ledger.submit("k1", raw())
        self.assertTrue(accepted.accepted)
        self.assertFalse(accepted.duplicate)
        self.assertEqual(ledger.evaluation_count, 2)
        self.assertEqual(ledger.accepted_keys, ("k1",))

    def test_repeated_rejection_is_reevaluated_not_recorded(self):
        ledger = make_ledger(refs={})
        first = ledger.submit("k1", raw())
        second = ledger.submit("k1", raw())
        self.assertEqual(first.error_codes, ("MISSING_SOURCE_EVIDENCE",))
        self.assertEqual(second.error_codes, first.error_codes)
        self.assertFalse(second.duplicate)
        self.assertEqual(ledger.evaluation_count, 2)
        self.assertEqual(ledger.record_count, 0)

    def test_invalid_keys_fail_closed_before_payload_evaluation(self):
        ledger = make_ledger()
        invalid = (
            "",
            " padded",
            "padded ",
            None,
            7,
            True,
            "x" * (guard.MAX_IDEMPOTENCY_KEY_LENGTH + 1),
            "bad\ud800",
        )
        for key in invalid:
            with self.subTest(key=repr(key)):
                self.assert_rejected(
                    ledger.submit(key, "{oops"),
                    "INVALID_IDEMPOTENCY_KEY",
                    "idempotency_key",
                )
        self.assertEqual(ledger.evaluation_count, 0)
        self.assertEqual(ledger.accepted_keys, ())

    def test_key_at_length_limit_is_valid(self):
        ledger = make_ledger()
        key = "k" * guard.MAX_IDEMPOTENCY_KEY_LENGTH
        self.assertTrue(ledger.submit(key, raw()).accepted)
        self.assertEqual(ledger.accepted_keys, (key,))

    def test_distinct_keys_have_independent_state(self):
        ledger = make_ledger()
        ledger.submit("k2", raw())
        ledger.submit("k1", raw())
        self.assertEqual(ledger.accepted_keys, ("k1", "k2"))
        self.assertEqual(ledger.accepted_count, 2)
        self.assertEqual(ledger.evaluation_count, 2)
        self.assertEqual(len(ledger.state), 2)

    def test_ledger_capacity_does_not_block_replay_or_conflict_detection(self):
        ledger = make_ledger()
        with mock.patch.object(guard, "MAX_REPLAY_RECORDS", 1):
            ledger.submit("one", raw())
            self.assertTrue(ledger.submit("one", raw()).duplicate)
            conflict = ledger.submit(
                "one", raw(make_proposal(receipt={"note": "changed"}))
            )
            self.assertTrue(conflict.conflict)
            capacity = ledger.submit("two", raw())
            self.assert_rejected(
                capacity, "REPLAY_CAPACITY", "idempotency_key"
            )
            self.assertEqual(ledger.accepted_keys, ("one",))
            self.assertEqual(ledger.evaluation_count, 1)

    def test_state_and_replay_results_are_detached_from_caller_mutation(self):
        ledger = make_ledger()
        first = ledger.submit("k1", raw())
        first.intent_state["intents"].clear()
        replay = ledger.submit("k1", raw())
        self.assertTrue(replay.intent_state["intents"])
        replay.intent_state["intents"].clear()
        self.assertTrue(ledger.state["k1"]["intents"])
        snapshot = ledger.state
        snapshot["k1"]["intents"].clear()
        self.assertTrue(ledger.state["k1"]["intents"])

    def test_evaluation_context_is_frozen_against_later_caller_mutation(self):
        envelope = make_envelope()
        refs = fresh_refs()
        versions = {"doc": "v1"}
        acl = {"doc": True}
        ledger = guard.IntentReplayLedger(
            envelope,
            source_refs=refs,
            current_versions=versions,
            current_acl=acl,
            reference_time=REFERENCE,
        )
        envelope["current_rights"]["r1"]["status"] = "revoked"
        refs.clear()
        versions.clear()
        acl.clear()
        self.assertTrue(ledger.submit("k1", raw()).accepted)

    def test_gate_alias_uses_the_same_conflict_safe_implementation(self):
        self.assertIs(guard.IntentReplayGate, guard.IntentReplayLedger)


if __name__ == "__main__":
    unittest.main(verbosity=2)
