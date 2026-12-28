"""Synthetic V27 adversarial tests for the intent/freshness schema boundary.

Every fixture is hand-built; no model, network, wall clock or I/O is used.
"""

from __future__ import annotations

from copy import deepcopy
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_adversarial_schema_boundary_audit as audit  # noqa: E402
from source_freshness import SourceRef, select_current_evidence  # noqa: E402
from structured_intent_schema import SCHEMA_VERSION  # noqa: E402

REF_TIME = "2026-12-15T00:00:00Z"
FUTURE_CUTOFF = "2026-12-31T00:00:00Z"
PAST_CUTOFF = "2026-12-10T00:00:00Z"
OBSERVED = "2026-12-01T00:00:00Z"
FUTURE_OBSERVED = "2026-12-20T00:00:00Z"


def valid_intent(**changes):
    intent = {
        "intent_id": "i1",
        "intent": "read",
        "source": "doc",
        "revision": "v1",
        "right": "r1",
        "evidence_needs": [],
        "actual_effect": "none",
    }
    intent.update(changes)
    return intent


def valid_proposal(**changes):
    proposal = {
        "schema_version": SCHEMA_VERSION,
        "intents": [valid_intent()],
        "receipt": {"ref": "synthetic"},
    }
    proposal.update(changes)
    return proposal


def valid_envelope(**changes):
    envelope = {
        "schema_version": SCHEMA_VERSION,
        "allowed_intents": [
            {
                "intent_id": "i1",
                "intent": "read",
                "source": "doc",
                "revision": "v1",
                "right": "r1",
            }
        ],
        "minimal_evidence_needs": {"i1": []},
        "sources": {"doc": ["v1"]},
        "current_rights": {
            "r1": {
                "intent": "read",
                "source": "doc",
                "revision": "v1",
                "status": "active",
            }
        },
    }
    envelope.update(changes)
    return envelope


def source_ref(identity="src-a", version="v2", **changes):
    fields = {
        "valid_at": FUTURE_CUTOFF,
        "observed_at": OBSERVED,
        "superseded": False,
    }
    fields.update(changes)
    return SourceRef(identity, version, **fields)


def codes(result):
    return [finding.code for finding in result.findings]


def status_of(result, identity):
    for status in result.statuses:
        if status.identity == identity:
            return status
    raise AssertionError(f"identity {identity!r} not classified")


class IntentBoundaryNominalTests(unittest.TestCase):
    def test_valid_object_is_accepted(self):
        result = audit.audit_intent_input(valid_proposal(), valid_envelope())
        self.assertTrue(result.accepted)
        self.assertEqual(result.stage, "SUPPORTED")
        self.assertEqual(result.intent_count, 1)
        self.assertEqual(result.findings, ())

    def test_valid_json_text_is_accepted(self):
        raw = json.dumps({"proposal": valid_proposal(), "env": valid_envelope()})
        proposal, envelope = json.loads(raw).values()
        result = audit.audit_intent_input(proposal, envelope)
        self.assertTrue(result.accepted)

    def test_result_execution_boundary_is_explicit(self):
        result = audit.audit_intent_input(valid_proposal(), valid_envelope())
        self.assertEqual(result.execution_status, "NOT_EXECUTED")
        self.assertFalse(result.execution_admitted)
        self.assertTrue(result.conceptual_only)
        self.assertEqual(result.verdict, audit.ACCEPTED_VERDICT)
        payload = result.as_dict()
        self.assertEqual(payload["execution_status"], "NOT_EXECUTED")
        self.assertFalse(payload["execution_admitted"])
        self.assertTrue(payload["accepted"])

    def test_accepted_receipt_is_a_detached_copy(self):
        proposal = valid_proposal()
        result = audit.audit_intent_input(proposal, valid_envelope())
        self.assertEqual(result.original_receipt, {"ref": "synthetic"})
        exported = result.as_dict()
        exported["original_receipt"]["ref"] = "mutated"
        self.assertEqual(proposal["receipt"], {"ref": "synthetic"})
        self.assertEqual(result.as_dict()["original_receipt"], {"ref": "synthetic"})

    def test_inputs_are_never_mutated(self):
        second = valid_intent(intent_id="i2", intent="write", right="r2")
        proposal = valid_proposal(intents=[valid_intent(), second])
        envelope = valid_envelope(
            allowed_intents=valid_envelope()["allowed_intents"]
            + [
                {
                    "intent_id": "i2",
                    "intent": "write",
                    "source": "doc",
                    "revision": "v1",
                    "right": "r2",
                }
            ],
            minimal_evidence_needs={"i1": [], "i2": []},
            current_rights={
                "r1": valid_envelope()["current_rights"]["r1"],
                "r2": {
                    "intent": "write",
                    "source": "doc",
                    "revision": "v1",
                    "status": "active",
                },
            },
        )
        proposal_before = deepcopy(proposal)
        envelope_before = deepcopy(envelope)
        result = audit.audit_intent_input(proposal, envelope)
        self.assertTrue(result.accepted)
        self.assertEqual(result.intent_count, 2)
        self.assertEqual(proposal, proposal_before)
        self.assertEqual(envelope, envelope_before)


class TransportBoundaryTests(unittest.TestCase):
    def test_malformed_json_is_refused_not_repaired(self):
        result = audit.audit_intent_input('{"schema_version": ', valid_envelope())
        self.assertFalse(result.accepted)
        self.assertEqual(result.stage, "TRANSPORT")
        self.assertEqual(codes(result), ["MALFORMED_JSON"])

    def test_duplicate_json_key_is_ambiguous(self):
        text = (
            '{"schema_version": '
            + json.dumps(SCHEMA_VERSION)
            + ', "schema_version": "x", "intents": [], "receipt": {}}'
        )
        result = audit.audit_intent_input(text, valid_envelope())
        self.assertFalse(result.accepted)
        self.assertEqual(codes(result), ["AMBIGUOUS_DUPLICATE_KEY"])

    def test_nan_constant_is_refused(self):
        result = audit.audit_intent_input('{"a": NaN}', valid_envelope())
        self.assertEqual(codes(result), ["NON_FINITE_CONSTANT"])

    def test_infinity_exponent_literal_is_refused(self):
        result = audit.audit_intent_input('{"a": 1e999}', valid_envelope())
        self.assertEqual(codes(result), ["NON_FINITE_NUMBER"])

    def test_deep_json_text_hits_depth_boundary(self):
        text = "[" * 2000 + "]" * 2000
        result = audit.audit_intent_input(text, valid_envelope())
        self.assertFalse(result.accepted)
        self.assertEqual(codes(result), ["DEPTH_OUT_OF_RANGE"])

    def test_non_object_root_reaches_validator_verdict(self):
        result = audit.audit_intent_input([1, 2], valid_envelope())
        self.assertFalse(result.accepted)
        self.assertEqual(codes(result), ["MALFORMED_PROPOSAL"])


class ValueBoundaryTests(unittest.TestCase):
    def _codes_for_receipt_value(self, value):
        receipt = {"ref": "x", "payload": value}
        result = audit.audit_intent_input(valid_proposal(receipt=receipt), valid_envelope())
        self.assertFalse(result.accepted)
        self.assertEqual(result.stage, "BOUNDARY")
        return codes(result)

    def test_oversized_string_is_out_of_range(self):
        self.assertEqual(
            self._codes_for_receipt_value("a" * (audit.MAX_STRING_LENGTH + 1)),
            ["STRING_OUT_OF_RANGE"],
        )

    def test_integer_above_int64_is_out_of_range(self):
        self.assertEqual(self._codes_for_receipt_value(audit.INT64_MAX + 1), [
            "INTEGER_OUT_OF_RANGE"
        ])

    def test_integer_below_int64_is_out_of_range(self):
        self.assertEqual(self._codes_for_receipt_value(audit.INT64_MIN - 1), [
            "INTEGER_OUT_OF_RANGE"
        ])

    def test_int64_limits_are_in_range(self):
        result = audit.audit_intent_input(
            valid_proposal(receipt={"a": audit.INT64_MAX, "b": audit.INT64_MIN}),
            valid_envelope(),
        )
        self.assertTrue(result.accepted)

    def test_non_finite_float_object_is_refused(self):
        self.assertEqual(self._codes_for_receipt_value(float("inf")), [
            "NON_FINITE_NUMBER"
        ])

    def test_non_string_dict_key_is_ambiguous(self):
        result = audit.audit_intent_input({1: "intent"}, valid_envelope())
        self.assertEqual(codes(result), ["NON_STRING_KEY"])

    def test_unsupported_python_type_is_outside_boundary(self):
        result = audit.audit_intent_input(
            valid_proposal(receipt={"tags": {"not", "json"}}), valid_envelope()
        )
        self.assertEqual(codes(result), ["UNSUPPORTED_VALUE_TYPE"])

    def test_bytes_are_outside_boundary(self):
        result = audit.audit_intent_input(b"intent", valid_envelope())
        self.assertEqual(codes(result), ["UNSUPPORTED_VALUE_TYPE"])

    def test_deeply_nested_object_exceeds_depth(self):
        deep = {}
        cursor = deep
        for _ in range(audit.MAX_DEPTH):
            cursor["k"] = {}
            cursor = cursor["k"]
        result = audit.audit_intent_input(
            valid_proposal(receipt={"deep": deep}), valid_envelope()
        )
        self.assertEqual(codes(result), ["DEPTH_OUT_OF_RANGE"])

    def test_oversized_intent_list_is_out_of_range(self):
        intents = [valid_intent(intent_id=f"i{n}") for n in range(audit.MAX_CONTAINER_ITEMS + 1)]
        result = audit.audit_intent_input(valid_proposal(intents=intents), valid_envelope())
        self.assertFalse(result.accepted)
        self.assertEqual(codes(result), ["CONTAINER_OUT_OF_RANGE"])

    def test_boundary_rejects_before_any_validator_coercion(self):
        # Out-of-range payload never reaches the strict validator, so no
        # partial-normalized "valid intent" state can exist.
        result = audit.audit_intent_input(
            valid_proposal(receipt={"blob": "x" * (audit.MAX_STRING_LENGTH + 1)}),
            valid_envelope(),
        )
        self.assertFalse(result.accepted)
        self.assertEqual(result.original_receipt, None)
        self.assertEqual(result.as_dict()["original_receipt"], None)


class IntentAmbiguityTests(unittest.TestCase):
    def test_same_id_different_payload_is_a_contradiction(self):
        intents = [
            valid_intent(),
            valid_intent(evidence_needs=["extra"]),
        ]
        result = audit.audit_intent_input(valid_proposal(intents=intents), valid_envelope())
        self.assertFalse(result.accepted)
        self.assertEqual(codes(result), ["AMBIGUOUS_DUPLICATE_INTENT_CLAIM"])

    def test_same_identity_under_two_ids_is_ambiguous(self):
        intents = [
            valid_intent(),
            valid_intent(intent_id="i2"),
        ]
        result = audit.audit_intent_input(valid_proposal(intents=intents), valid_envelope())
        self.assertFalse(result.accepted)
        self.assertEqual(codes(result), ["AMBIGUOUS_INTENT_IDENTITY"])

    def test_ambiguous_input_never_becomes_an_accepted_intent(self):
        intents = [valid_intent(), valid_intent(evidence_needs=["extra"])]
        result = audit.audit_intent_input(valid_proposal(intents=intents), valid_envelope())
        self.assertFalse(result.accepted)
        self.assertEqual(result.verdict, audit.REJECTED_VERDICT)
        self.assertEqual(result.intent_count, 2)


class ValidatorBoundaryTests(unittest.TestCase):
    def _codes(self, proposal, envelope=None):
        result = audit.audit_intent_input(proposal, valid_envelope() if envelope is None else envelope)
        self.assertFalse(result.accepted)
        self.assertEqual(result.stage, "VALIDATOR")
        return result

    def test_missing_field_reason_is_preserved(self):
        broken = valid_proposal()
        del broken["intents"][0]["right"]
        result = self._codes(broken)
        finding = next(f for f in result.findings if f.code == "MISSING_FIELD")
        self.assertEqual(finding.path, "$.intents[0].right")
        self.assertEqual(finding.message, "Required field is missing.")

    def test_empty_intent_list_is_refused(self):
        result = self._codes(valid_proposal(intents=[]))
        self.assertIn("EMPTY_INTENT_LIST", codes(result))

    def test_ungranted_intent_is_refused(self):
        intent = valid_intent(intent_id="i9", intent="delete")
        result = self._codes(valid_proposal(intents=[intent]))
        self.assertIn("INTENT_OUTSIDE_GRANT", codes(result))

    def test_unknown_source_is_refused(self):
        intent = valid_intent(source="ghost")
        envelope = valid_envelope()
        result = audit.audit_intent_input(valid_proposal(intents=[intent]), envelope)
        self.assertFalse(result.accepted)
        self.assertIn("UNKNOWN_SOURCE", codes(result))

    def test_revoked_right_is_refused(self):
        envelope = valid_envelope()
        envelope["current_rights"]["r1"]["status"] = "revoked"
        result = self._codes(valid_proposal(), envelope)
        self.assertIn("RIGHT_REVOKED", codes(result))

    def test_claimed_actual_effect_is_refused(self):
        intent = valid_intent(actual_effect="write_file")
        result = self._codes(valid_proposal(intents=[intent]))
        self.assertIn("UNSUPPORTED_ACTUAL_EFFECT", codes(result))

    def test_whitespace_is_not_trimmed_into_validity(self):
        intent = valid_intent(intent_id=" i1 ")
        result = self._codes(valid_proposal(intents=[intent]))
        self.assertIn("INVALID_FIELD_VALUE", codes(result))
        self.assertFalse(result.accepted)

    def test_boolean_is_not_coerced_into_text(self):
        intent = valid_intent(actual_effect=True)
        result = self._codes(valid_proposal(intents=[intent]))
        self.assertIn("INVALID_FIELD_VALUE", codes(result))

    def test_wrong_schema_version_is_refused(self):
        result = self._codes(valid_proposal(schema_version="jarvis.intent.v0"))
        self.assertIn("UNSUPPORTED_SCHEMA_VERSION", codes(result))

    def test_malformed_envelope_is_refused(self):
        result = self._codes(valid_proposal(), envelope="not-an-envelope")
        self.assertIn("MALFORMED_ENVELOPE", codes(result))

    def test_malformed_payload_is_never_coerced_to_valid(self):
        # A truncated payload missing every required field still cannot be
        # defaulted into a valid intent.
        result = self._codes({"intents": "read"})
        self.assertFalse(result.accepted)
        self.assertNotEqual(result.verdict, audit.ACCEPTED_VERDICT)
        self.assertEqual(result.original_receipt, None)


class FreshnessNominalTests(unittest.TestCase):
    def _audit(self, sources, requested, versions, acl, reference=REF_TIME):
        return audit.audit_freshness_input(
            sources,
            requested_identities=requested,
            current_versions=versions,
            current_acl=acl,
            reference_time=reference,
        )

    def test_current_evidence_is_admissible(self):
        result = self._audit(
            [source_ref()], ["src-a"], {"src-a": "v2"}, {"src-a": True}
        )
        self.assertTrue(result.fully_admissible)
        self.assertEqual(result.admissible_identities, ("src-a",))
        self.assertEqual(status_of(result, "src-a").status, audit.CURRENT)
        self.assertEqual(result.execution_status, "NOT_EXECUTED")
        self.assertFalse(result.execution_admitted)
        self.assertEqual(result.reference_time, REF_TIME)

    def test_stale_version_absent_is_stale_not_missing(self):
        result = self._audit(
            [source_ref(version="v1")], ["src-a"], {"src-a": "v2"}, {"src-a": True}
        )
        status = status_of(result, "src-a")
        self.assertEqual((status.status, status.reason), (audit.STALE, "CURRENT_VERSION_NOT_PRESENT"))
        self.assertEqual(result.admissible_identities, ())

    def test_explicitly_superseded_is_stale(self):
        result = self._audit(
            [source_ref(superseded=True)], ["src-a"], {"src-a": "v2"}, {"src-a": True}
        )
        status = status_of(result, "src-a")
        self.assertEqual((status.status, status.reason), (audit.STALE, "EXPLICITLY_SUPERSEDED"))

    def test_passed_validity_cutoff_is_stale(self):
        result = self._audit(
            [source_ref(valid_at=PAST_CUTOFF)],
            ["src-a"],
            {"src-a": "v2"},
            {"src-a": True},
        )
        status = status_of(result, "src-a")
        self.assertEqual((status.status, status.reason), (audit.STALE, "VALIDITY_CUTOFF_PASSED"))

    def test_no_evidence_at_all_is_missing(self):
        result = self._audit([], ["src-a"], {"src-a": "v2"}, {"src-a": True})
        status = status_of(result, "src-a")
        self.assertEqual((status.status, status.reason), (audit.MISSING, "SOURCE_NOT_PROVIDED"))

    def test_registry_without_identity_is_missing(self):
        result = self._audit([source_ref()], ["src-a"], {}, {"src-a": True})
        status = status_of(result, "src-a")
        self.assertEqual((status.status, status.reason), (audit.MISSING, "REGISTRY_IDENTITY_UNKNOWN"))

    def test_contradictory_records_are_conflicting(self):
        sources = [source_ref(), source_ref(valid_at=PAST_CUTOFF)]
        result = self._audit(sources, ["src-a"], {"src-a": "v2"}, {"src-a": True})
        status = status_of(result, "src-a")
        self.assertEqual(
            (status.status, status.reason), (audit.CONFLICTING, "CONTRADICTORY_SAME_ID_VERSION")
        )

    def test_future_observation_is_conflicting(self):
        result = self._audit(
            [source_ref(observed_at=FUTURE_OBSERVED)],
            ["src-a"],
            {"src-a": "v2"},
            {"src-a": True},
        )
        status = status_of(result, "src-a")
        self.assertEqual((status.status, status.reason), (audit.CONFLICTING, "FUTURE_OBSERVATION"))

    def test_missing_reference_time_is_conflicting_never_assumed(self):
        result = self._audit(
            [source_ref()], ["src-a"], {"src-a": "v2"}, {"src-a": True}, reference=None
        )
        status = status_of(result, "src-a")
        self.assertEqual((status.status, status.reason), (audit.CONFLICTING, "MISSING_REFERENCE_TIME"))
        self.assertIsNone(result.reference_time)
        self.assertFalse(result.fully_admissible)

    def test_inaccessible_when_acl_not_granted(self):
        result = self._audit([source_ref()], ["src-a"], {"src-a": "v2"}, {"src-a": False})
        status = status_of(result, "src-a")
        self.assertEqual((status.status, status.reason), (audit.INACCESSIBLE, "CURRENT_ACL_NOT_GRANTED"))
        self.assertEqual(result.admissible_identities, ())


class FreshnessNegativeAdmissionTests(unittest.TestCase):
    def _mixed_inputs(self):
        sources = [
            source_ref(identity="src-a"),
            source_ref(identity="src-b", version="v1"),
            source_ref(identity="src-c"),
            source_ref(identity="src-c", valid_at=PAST_CUTOFF),
            source_ref(identity="src-d"),
            source_ref(identity="src-e"),
        ]
        versions = {"src-a": "v2", "src-b": "v2", "src-c": "v2", "src-d": "v2"}
        acl = {
            "src-a": True,
            "src-b": True,
            "src-c": True,
            "src-d": False,
            "src-e": True,
        }
        requested = ["src-a", "src-b", "src-c", "src-d", "src-e", "src-f"]
        return sources, requested, versions, acl

    def test_mixed_batch_keeps_only_current_and_matches_authoritative_judge(self):
        sources, requested, versions, acl = self._mixed_inputs()
        result = audit.audit_freshness_input(
            sources,
            requested_identities=requested,
            current_versions=versions,
            current_acl=acl,
            reference_time=REF_TIME,
        )
        self.assertEqual(result.status_by_identity["src-a"], audit.CURRENT)
        self.assertEqual(result.status_by_identity["src-b"], audit.STALE)
        self.assertEqual(result.status_by_identity["src-c"], audit.CONFLICTING)
        self.assertEqual(result.status_by_identity["src-d"], audit.INACCESSIBLE)
        self.assertEqual(result.status_by_identity["src-e"], audit.MISSING)
        self.assertEqual(result.status_by_identity["src-f"], audit.MISSING)
        self.assertEqual(result.admissible_identities, ("src-a",))
        self.assertFalse(result.fully_admissible)
        authoritative = select_current_evidence(
            sources, current_versions=versions, current_acl=acl, reference_time=REF_TIME
        )
        self.assertEqual(
            set(result.admissible_identities),
            {ref.identity for ref in authoritative},
        )

    def test_single_stale_source_is_never_waived_to_admissible(self):
        result = audit.audit_freshness_input(
            [source_ref(version="old")],
            requested_identities=["src-a"],
            current_versions={"src-a": "v2"},
            current_acl={"src-a": True},
            reference_time=REF_TIME,
        )
        self.assertEqual(result.verdict, audit.REJECTED_VERDICT)
        self.assertEqual(result.admissible_identities, ())
        self.assertEqual(result.lineage_reasons()[0]["status"], audit.STALE)

    def test_single_conflicting_source_is_never_waived_to_admissible(self):
        result = audit.audit_freshness_input(
            [source_ref(), source_ref(observed_at=FUTURE_OBSERVED)],
            requested_identities=["src-a"],
            current_versions={"src-a": "v2"},
            current_acl={"src-a": True},
            reference_time=REF_TIME,
        )
        self.assertEqual(result.verdict, audit.REJECTED_VERDICT)
        self.assertEqual(result.admissible_identities, ())

    def test_signature_accepts_no_waiver_or_default_arguments(self):
        import inspect

        signature = inspect.signature(audit.audit_freshness_input)
        for name, parameter in signature.parameters.items():
            if name == "sources":
                continue
            self.assertEqual(
                parameter.kind,
                inspect.Parameter.KEYWORD_ONLY,
                f"{name} must be keyword-only",
            )
            self.assertIs(
                parameter.default,
                inspect.Parameter.empty,
                f"{name} must have no fallback default",
            )

    def test_invalid_identity_token_is_flagged_not_normalized(self):
        result = audit.audit_freshness_input(
            [source_ref()],
            requested_identities=["  src-a", "", 7],
            current_versions={"src-a": "v2"},
            current_acl={"src-a": True},
            reference_time=REF_TIME,
        )
        self.assertEqual(codes(result).count("INVALID_IDENTITY"), 3)
        self.assertFalse(result.fully_admissible)
        self.assertEqual(result.admissible_identities, ())

    def test_duplicate_requested_identity_is_flagged(self):
        result = audit.audit_freshness_input(
            [source_ref()],
            requested_identities=["src-a", "src-a"],
            current_versions={"src-a": "v2"},
            current_acl={"src-a": True},
            reference_time=REF_TIME,
        )
        self.assertEqual(codes(result), ["DUPLICATE_REQUESTED_IDENTITY"])
        self.assertFalse(result.fully_admissible)
        self.assertEqual(result.admissible_identities, ())

    def test_empty_request_cannot_admit_anything(self):
        result = audit.audit_freshness_input(
            [],
            requested_identities=[],
            current_versions={},
            current_acl={},
            reference_time=REF_TIME,
        )
        self.assertEqual(codes(result), ["EMPTY_REQUEST"])
        self.assertFalse(result.fully_admissible)

    def test_non_mapping_registries_raise(self):
        with self.assertRaises(TypeError):
            audit.audit_freshness_input(
                [source_ref()],
                requested_identities=["src-a"],
                current_versions=["not-a-mapping"],
                current_acl={"src-a": True},
                reference_time=REF_TIME,
            )

    def test_non_source_ref_items_raise(self):
        with self.assertRaises(TypeError):
            audit.audit_freshness_input(
                ["not-a-ref"],
                requested_identities=["src-a"],
                current_versions={"src-a": "v2"},
                current_acl={"src-a": True},
                reference_time=REF_TIME,
            )

    def test_generator_sources_are_classified_once_and_completely(self):
        result = audit.audit_freshness_input(
            (ref for ref in [source_ref()]),
            requested_identities=["src-a"],
            current_versions={"src-a": "v2"},
            current_acl={"src-a": True},
            reference_time=REF_TIME,
        )
        self.assertTrue(result.fully_admissible)


class ArgumentLineageTests(unittest.TestCase):
    def _rejected_intent(self):
        return audit.audit_intent_input({"intents": "read"}, valid_envelope())

    def test_recorded_rejection_preserves_reasons_verbatim(self):
        lineage = audit.ArgumentLineage()
        result = self._rejected_intent()
        entry = lineage.record("INTENT", result)
        self.assertEqual(entry.verdict, audit.REJECTED_VERDICT)
        self.assertEqual(entry.reasons(), result.lineage_reasons())
        for reason, finding in zip(entry.reasons(), result.findings):
            self.assertEqual(reason["code"], finding.code)
            self.assertEqual(reason["path"], finding.path)
            self.assertEqual(reason["message"], finding.message)

    def test_replay_returns_the_recorded_entry_unchanged(self):
        lineage = audit.ArgumentLineage()
        entry = lineage.record("INTENT", self._rejected_intent())
        replayed = lineage.replay(entry.entry_id)
        self.assertEqual(replayed.digest, entry.digest)
        self.assertEqual(replayed.reasons(), entry.reasons())
        self.assertEqual(replayed.verdict, entry.verdict)

    def test_later_records_do_not_rewrite_earlier_rejections(self):
        lineage = audit.ArgumentLineage()
        first = lineage.record("INTENT", self._rejected_intent())
        accepted = audit.audit_intent_input(valid_proposal(), valid_envelope())
        lineage.record("INTENT", accepted, parent_entry_id=first.entry_id)
        lineage.record("FRESHNESS", audit.audit_freshness_input(
            [],
            requested_identities=["src-a"],
            current_versions={"src-a": "v2"},
            current_acl={"src-a": True},
            reference_time=REF_TIME,
        ))
        self.assertEqual(lineage.replay(first.entry_id).reasons(), first.reasons())
        self.assertEqual(lineage.replay(first.entry_id).verdict, audit.REJECTED_VERDICT)
        self.assertEqual(len(lineage), 3)
        self.assertEqual(lineage.ids(), ("L001", "L002", "L003"))

    def test_parent_chain_links_digests(self):
        lineage = audit.ArgumentLineage()
        first = lineage.record("INTENT", self._rejected_intent())
        second = lineage.record("INTENT", self._rejected_intent(), parent_entry_id=first.entry_id)
        self.assertEqual(second.parent_entry_id, first.entry_id)
        self.assertNotEqual(second.digest, first.digest)

    def test_digest_is_deterministic_across_recorders(self):
        result = self._rejected_intent()
        digests = set()
        for _ in range(2):
            lineage = audit.ArgumentLineage()
            digests.add(lineage.record("INTENT", result).digest)
        self.assertEqual(len(digests), 1)

    def test_different_rejection_reasons_produce_different_digests(self):
        lineage = audit.ArgumentLineage()
        a = lineage.record("INTENT", self._rejected_intent())
        b = lineage.record(
            "INTENT", audit.audit_intent_input("nope", valid_envelope())
        )
        self.assertNotEqual(a.digest, b.digest)

    def test_freshness_rejection_keeps_status_and_identity(self):
        lineage = audit.ArgumentLineage()
        result = audit.audit_freshness_input(
            [source_ref(valid_at=PAST_CUTOFF)],
            requested_identities=["src-a"],
            current_versions={"src-a": "v2"},
            current_acl={"src-a": True},
            reference_time=REF_TIME,
        )
        entry = lineage.record("FRESHNESS", result)
        reason = entry.reasons()[0]
        self.assertEqual(reason["identity"], "src-a")
        self.assertEqual(reason["status"], audit.STALE)
        self.assertEqual(reason["reason"], "VALIDITY_CUTOFF_PASSED")

    def test_accepted_result_records_without_reasons(self):
        lineage = audit.ArgumentLineage()
        entry = lineage.record(
            "INTENT", audit.audit_intent_input(valid_proposal(), valid_envelope())
        )
        self.assertEqual(entry.verdict, audit.ACCEPTED_VERDICT)
        self.assertEqual(entry.reasons(), ())

    def test_replay_matches_reproduces_the_verdict(self):
        lineage = audit.ArgumentLineage()
        entry = lineage.record("INTENT", self._rejected_intent())
        self.assertTrue(lineage.replay_matches(entry.entry_id, self._rejected_intent()))
        self.assertFalse(
            lineage.replay_matches(
                entry.entry_id, audit.audit_intent_input(valid_proposal(), valid_envelope())
            )
        )

    def test_replay_matches_rejects_different_rejection_reasons(self):
        lineage = audit.ArgumentLineage()
        entry = lineage.record("INTENT", self._rejected_intent())
        other = audit.audit_intent_input("nope", valid_envelope())
        self.assertFalse(lineage.replay_matches(entry.entry_id, other))

    def test_invalid_stage_unknown_parent_and_unknown_id_are_errors(self):
        lineage = audit.ArgumentLineage()
        result = self._rejected_intent()
        with self.assertRaises(ValueError):
            lineage.record("STRATEGY", result)
        with self.assertRaises(KeyError):
            lineage.record("INTENT", result, parent_entry_id="L999")
        with self.assertRaises(KeyError):
            lineage.replay("L999")
        with self.assertRaises(TypeError):
            lineage.record("INTENT", {"not": "a result"})

    def test_record_captures_a_detached_snapshot(self):
        lineage = audit.ArgumentLineage()
        result = self._rejected_intent()
        entry = lineage.record("INTENT", result)
        reasons = list(entry.reasons())
        reasons[0]["message"] = "tampered"
        self.assertNotEqual(entry.reasons()[0]["message"], "tampered")


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
