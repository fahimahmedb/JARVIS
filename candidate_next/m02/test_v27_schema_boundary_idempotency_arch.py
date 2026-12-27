"""Synthetic tests for atomic, idempotent intent-lineage admission.

Run exactly from the repository root:

    python3 -m unittest discover -s candidate_next/m02 \
        -p test_v27_schema_boundary_idempotency_arch.py

No test performs I/O, accesses a network/model, uses a secret or skips a case.
"""

from __future__ import annotations

from copy import deepcopy
import json
import pathlib
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import structured_intent_schema as schema_mod  # noqa: E402
import v27_schema_boundary_idempotency_arch as arch  # noqa: E402


REFERENCE = "2026-12-25T12:00:00Z"
CURRENT_VALID_AT = "2026-12-26T00:00:00Z"
OBSERVED_AT = "2026-12-25T11:00:00Z"
DIGEST = "a" * 64


def make_envelope():
    allowed = []
    rights = {}
    for intent_id, right in (("i1", "r1"), ("i2", "r2")):
        allowed.append(
            {
                "intent_id": intent_id,
                "intent": "summarize",
                "source": "doc",
                "revision": "v1",
                "right": right,
            }
        )
        rights[right] = {
            "intent": "summarize",
            "source": "doc",
            "revision": "v1",
            "status": "active",
        }
    return {
        "schema_version": schema_mod.SCHEMA_VERSION,
        "allowed_intents": allowed,
        "minimal_evidence_needs": {"i1": ["ev-1"], "i2": ["ev-1"]},
        "sources": {"doc": ["v1"]},
        "current_rights": rights,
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
                "right": "r1" if intent_id == "i1" else "r2",
                "evidence_needs": ["ev-1"],
                "actual_effect": "none",
            }
        ],
        "receipt": {"note": "synthetic"} if receipt is None else receipt,
    }


def premise(node_id="p1", value=True):
    return {
        "id": node_id,
        "kind": "PREMISE",
        "fact": "OBSERVED",
        "claim": "claim-config",
        "source": "src:config",
        "revision": "r1",
        "digest": DIGEST,
        "value": value,
    }


def conclusion(node_id="c1", supports=("p1",), asserts_complete=True):
    node = {
        "id": node_id,
        "kind": "CONCLUSION",
        "fact": "INFERRED",
        "supports": list(supports),
    }
    if asserts_complete is not None:
        node["asserts_complete"] = asserts_complete
    return node


def make_lineage(nodes=None, authorization="auth:receipt-1"):
    return {
        "authorization": authorization,
        "nodes": [premise(), conclusion()] if nodes is None else nodes,
    }


def make_evidence(rights="ACTIVE", current_revision="r1", revisions=None):
    return {
        "sources": [
            {
                "source": "src:config",
                "rights": rights,
                "current_revision": current_revision,
                "revisions": {"r1": DIGEST} if revisions is None else revisions,
            }
        ]
    }


def make_submission(intent=None, lineage=None, evidence=None, intent_id="i1"):
    return {
        "schema_version": arch.SUBMISSION_SCHEMA_VERSION,
        "intent": make_proposal(intent_id) if intent is None else intent,
        "lineage": make_lineage() if lineage is None else lineage,
        "evidence": make_evidence() if evidence is None else evidence,
    }


def raw(**kwargs):
    return json.dumps(make_submission(**kwargs))


def fresh_refs(valid_at=CURRENT_VALID_AT, *, version="v1", superseded=False,
               observed_at=OBSERVED_AT):
    return {
        "doc": arch.SourceRef("doc", version, valid_at, observed_at, superseded)
    }


def make_ledger(refs=None, versions=None, acl=None, reference_time=REFERENCE,
                envelope=None):
    return arch.IntentLineageLedger(
        make_envelope() if envelope is None else envelope,
        source_refs=fresh_refs() if refs is None else refs,
        current_versions={"doc": "v1"} if versions is None else versions,
        current_acl={"doc": True} if acl is None else acl,
        reference_time=reference_time,
    )


def assert_rejected_without_commit(testcase, ledger, result, code):
    testcase.assertFalse(result.accepted)
    testcase.assertFalse(result.committed)
    testcase.assertIn(code, result.error_codes)
    testcase.assertIsNone(result.intent_state)
    testcase.assertEqual(ledger.committed_count, 0)
    testcase.assertEqual(ledger.state, {})
    testcase.assertEqual(result.execution_status, arch.NOT_EXECUTED)
    testcase.assertIs(result.execution_admitted, False)


class NominalAdmissionTests(unittest.TestCase):
    def test_nominal_commit_preserves_first_proposal_and_lineage(self):
        ledger = make_ledger()
        result = ledger.submit(raw())
        self.assertEqual(result.status, arch.COMMITTED)
        self.assertTrue(result.accepted)
        self.assertTrue(result.committed)
        self.assertFalse(result.duplicate)
        self.assertEqual(result.intent_id, "i1")
        self.assertEqual(result.sequence, 0)
        self.assertEqual(ledger.committed_count, 1)
        self.assertEqual(ledger.evaluation_count, 1)
        self.assertEqual(ledger.accepted_intent_ids, ("i1",))
        state = ledger.record_for("i1")
        self.assertEqual(state, result.intent_state)
        self.assertEqual(state["proposal"], make_proposal())
        self.assertEqual(state["lineage"], make_lineage())
        self.assertEqual(state["lineage_evidence"], make_evidence())
        self.assertEqual(state["lineage_status"], "LINEAGE_ADMITTED")
        self.assertEqual(state["execution_status"], arch.NOT_EXECUTED)
        self.assertIs(state["execution_admitted"], False)
        self.assertIsNone(ledger.record_for("unknown"))

    def test_stateless_validation_composes_real_interfaces(self):
        result = arch.validate_intent_lineage(
            raw(),
            make_envelope(),
            source_refs=fresh_refs(),
            current_versions={"doc": "v1"},
            current_acl={"doc": True},
            reference_time=REFERENCE,
        )
        self.assertTrue(result.accepted)
        self.assertEqual(result.intent_state["lineage_status"], "LINEAGE_ADMITTED")
        self.assertEqual(result.execution_status, arch.NOT_EXECUTED)
        self.assertIs(result.execution_admitted, False)

    def test_validity_cutoff_is_inclusive(self):
        ledger = make_ledger(refs=fresh_refs(valid_at=REFERENCE))
        self.assertTrue(ledger.submit(raw()).accepted)

    def test_distinct_intent_ids_commit_independently_in_sequence(self):
        ledger = make_ledger()
        first = ledger.submit(raw())
        second = ledger.submit(raw(intent_id="i2"))
        self.assertEqual((first.sequence, second.sequence), (0, 1))
        self.assertEqual(ledger.committed_count, 2)
        self.assertEqual(ledger.accepted_intent_ids, ("i1", "i2"))
        self.assertEqual(
            [record["intent_id"] for record in ledger.records], ["i1", "i2"]
        )

    def test_construction_freezes_validation_context(self):
        envelope = make_envelope()
        refs = fresh_refs()
        versions = {"doc": "v1"}
        acl = {"doc": True}
        ledger = make_ledger(refs=refs, versions=versions, acl=acl, envelope=envelope)
        envelope["current_rights"]["r1"]["status"] = "revoked"
        refs.clear()
        versions["doc"] = "v2"
        acl["doc"] = False
        self.assertTrue(ledger.submit(raw()).accepted)

    def test_alias_names_the_same_ledger_boundary(self):
        self.assertIs(arch.SchemaBoundaryIdempotencyLedger, arch.IntentLineageLedger)


class SchemaBoundaryTests(unittest.TestCase):
    def test_missing_required_intent_field_is_rejected(self):
        proposal = make_proposal()
        del proposal["intents"][0]["right"]
        ledger = make_ledger()
        result = ledger.submit(raw(intent=proposal))
        assert_rejected_without_commit(self, ledger, result, "MISSING_FIELD")
        self.assertEqual(result.violations[0].path, "$.intent.intents[0].right")

    def test_extra_intent_field_is_rejected(self):
        proposal = make_proposal()
        proposal["intents"][0]["unexpected"] = True
        ledger = make_ledger()
        result = ledger.submit(raw(intent=proposal))
        assert_rejected_without_commit(self, ledger, result, "UNSUPPORTED_FIELD")
        self.assertEqual(result.violations[0].path, "$.intent.intents[0].unexpected")

    def test_wrong_typed_fields_are_rejected_not_coerced(self):
        cases = (
            ("intent_id", 7),
            ("evidence_needs", "ev-1"),
            ("actual_effect", False),
        )
        for field, value in cases:
            with self.subTest(field=field, value=value):
                proposal = make_proposal()
                proposal["intents"][0][field] = value
                ledger = make_ledger()
                result = ledger.submit(raw(intent=proposal))
                assert_rejected_without_commit(
                    self, ledger, result, "INVALID_FIELD_VALUE"
                )

    def test_duplicate_ids_inside_one_proposal_are_schema_rejected(self):
        proposal = make_proposal()
        proposal["intents"].append(deepcopy(proposal["intents"][0]))
        ledger = make_ledger()
        result = ledger.submit(raw(intent=proposal))
        assert_rejected_without_commit(self, ledger, result, "DUPLICATE_INTENT")

    def test_valid_multi_intent_batch_is_not_partially_committed(self):
        proposal = make_proposal()
        proposal["intents"].append(make_proposal("i2")["intents"][0])
        ledger = make_ledger()
        result = ledger.submit(raw(intent=proposal))
        assert_rejected_without_commit(
            self, ledger, result, arch.CODE_SINGLE_INTENT_REQUIRED
        )

    def test_missing_and_extra_submission_fields_are_rejected(self):
        missing = make_submission()
        del missing["lineage"]
        extra = make_submission()
        extra["surprise"] = 1
        for payload, path in ((missing, "$.lineage"), (extra, "$.surprise")):
            with self.subTest(path=path):
                ledger = make_ledger()
                result = ledger.submit(json.dumps(payload))
                expected = "MISSING_FIELD" if payload is missing else "UNSUPPORTED_FIELD"
                assert_rejected_without_commit(self, ledger, result, expected)
                self.assertEqual(result.violations[0].path, path)

    def test_malformed_transport_never_reaches_commit(self):
        cases = ("", "{oops", "[1,2]", "null", b"\xff\xfe", None, 7)
        for value in cases:
            with self.subTest(value=value):
                ledger = make_ledger()
                result = ledger.submit(value)
                self.assertFalse(result.accepted)
                self.assertTrue(result.error_codes)
                self.assertEqual(ledger.state, {})
                self.assertEqual(ledger.evaluation_count, 0)

    def test_duplicate_json_keys_and_nonfinite_numbers_are_rejected(self):
        duplicate = raw().replace(
            '"note": "synthetic"', '"note": "one", "note": "two"'
        )
        nonfinite = raw().replace('"note": "synthetic"', '"note": NaN')
        for value in (duplicate, nonfinite):
            with self.subTest(value=value[-40:]):
                ledger = make_ledger()
                result = ledger.submit(value)
                assert_rejected_without_commit(self, ledger, result, "MALFORMED_JSON")
                self.assertEqual(ledger.evaluation_count, 0)

    def test_lone_surrogate_cannot_be_fingerprinted_or_committed(self):
        value = raw(intent=make_proposal(receipt={"bad": "\ud800"}))
        self.assertIsNone(arch.payload_fingerprint(value))
        ledger = make_ledger()
        result = ledger.submit(value)
        assert_rejected_without_commit(self, ledger, result, arch.CODE_INVALID_ENCODING)

    def test_payload_fingerprint_is_canonical_but_array_order_is_significant(self):
        reordered = dict(reversed(list(make_submission().items())))
        self.assertEqual(
            arch.payload_fingerprint(raw()),
            arch.payload_fingerprint(json.dumps(reordered, indent=4)),
        )
        reordered_nodes = make_submission(
            lineage=make_lineage([conclusion(), premise()])
        )
        self.assertNotEqual(
            arch.payload_fingerprint(raw()),
            arch.payload_fingerprint(json.dumps(reordered_nodes)),
        )
        self.assertIsNone(arch.payload_fingerprint("{broken"))


class LineageAndFreshnessTests(unittest.TestCase):
    def test_malformed_lineage_is_rejected_before_commit(self):
        ledger = make_ledger()
        result = ledger.submit(raw(lineage={"authorization": "auth:only"}))
        assert_rejected_without_commit(
            self, ledger, result, "LINEAGE_MALFORMED_ENVELOPE"
        )

    def test_lineage_digest_mismatch_is_rejected(self):
        ledger = make_ledger()
        result = ledger.submit(
            raw(evidence=make_evidence(revisions={"r1": "b" * 64}))
        )
        assert_rejected_without_commit(self, ledger, result, "LINEAGE_DIGEST_MISMATCH")

    def test_stale_lineage_premise_is_not_promoted(self):
        lineage = make_lineage(
            [premise(), conclusion(asserts_complete=None)]
        )
        ledger = make_ledger()
        result = ledger.submit(
            raw(lineage=lineage, evidence=make_evidence(current_revision="r2"))
        )
        assert_rejected_without_commit(self, ledger, result, "UNVERIFIABLE_LINEAGE")

    def test_conflicting_claims_inside_lineage_are_not_promoted(self):
        lineage = make_lineage([premise(), premise("p2", value=False)])
        ledger = make_ledger()
        result = ledger.submit(raw(lineage=lineage))
        assert_rejected_without_commit(self, ledger, result, "UNVERIFIABLE_LINEAGE")

    def test_disconnected_support_is_rejected(self):
        lineage = make_lineage([premise(), conclusion(supports=("missing",))])
        ledger = make_ledger()
        result = ledger.submit(raw(lineage=lineage))
        assert_rejected_without_commit(
            self, ledger, result, "LINEAGE_DISCONNECTED_SUPPORT"
        )

    def test_stale_source_freshness_is_rejected_before_commit(self):
        ledger = make_ledger(refs=fresh_refs(valid_at="2026-12-25T11:59:59Z"))
        result = ledger.submit(raw())
        assert_rejected_without_commit(self, ledger, result, "STALE_SOURCE_EVIDENCE")

    def test_missing_provenance_reference_is_rejected(self):
        ledger = make_ledger(refs={})
        result = ledger.submit(raw())
        assert_rejected_without_commit(self, ledger, result, "EVIDENCE_ABSENT")

    def test_unauthorized_source_is_rejected(self):
        ledger = make_ledger(acl={"doc": False})
        result = ledger.submit(raw())
        assert_rejected_without_commit(self, ledger, result, "STALE_SOURCE_EVIDENCE")

    def test_superseded_future_and_unknown_version_sources_are_rejected(self):
        cases = (
            fresh_refs(superseded=True),
            fresh_refs(observed_at="2026-12-25T13:00:00Z"),
            fresh_refs(version="v2"),
        )
        for refs in cases:
            with self.subTest(refs=refs):
                ledger = make_ledger(refs=refs)
                result = ledger.submit(raw())
                assert_rejected_without_commit(
                    self, ledger, result, "STALE_SOURCE_EVIDENCE"
                )

    def test_malformed_source_reference_returns_rejection_not_commit(self):
        ledger = make_ledger(refs={"doc": "not-a-SourceRef"})
        result = ledger.submit(raw())
        assert_rejected_without_commit(
            self, ledger, result, arch.CODE_MALFORMED_SOURCE_REFERENCE
        )

    def test_malformed_freshness_registries_fail_closed(self):
        for versions, acl in ((["doc"], {"doc": True}), ({"doc": "v1"}, ["doc"])):
            with self.subTest(versions=versions, acl=acl):
                ledger = make_ledger(versions=versions, acl=acl)
                result = ledger.submit(raw())
                assert_rejected_without_commit(
                    self, ledger, result, arch.CODE_MALFORMED_SOURCE_REFERENCE
                )


class IdempotencyAndConflictTests(unittest.TestCase):
    def test_identical_duplicate_replays_first_lineage_without_new_commit(self):
        ledger = make_ledger()
        first = ledger.submit(raw())
        before = deepcopy(ledger.state)
        duplicate = ledger.submit(raw())
        self.assertEqual(duplicate.status, arch.REPLAYED)
        self.assertTrue(duplicate.accepted)
        self.assertFalse(duplicate.committed)
        self.assertTrue(duplicate.duplicate)
        self.assertEqual(duplicate.intent_state, first.intent_state)
        self.assertEqual(duplicate.sequence, first.sequence)
        self.assertEqual(ledger.state, before)
        self.assertEqual(ledger.committed_count, 1)
        self.assertEqual(ledger.evaluation_count, 1)

    def test_reformatted_and_reordered_duplicate_is_not_reevaluated(self):
        ledger = make_ledger()
        ledger.submit(raw())
        reordered = dict(reversed(list(make_submission().items())))
        with mock.patch.object(arch, "_evaluate_submission") as downstream:
            duplicate = ledger.submit(json.dumps(reordered, indent=6))
        self.assertTrue(duplicate.accepted)
        self.assertTrue(duplicate.duplicate)
        downstream.assert_not_called()
        self.assertEqual(ledger.evaluation_count, 1)

    def test_changed_argument_lineage_conflicts_without_overwriting_first(self):
        ledger = make_ledger()
        first = ledger.submit(raw())
        before = deepcopy(ledger.state)
        changed = make_lineage(authorization="auth:other-receipt")
        conflict = ledger.submit(raw(lineage=changed))
        self.assertEqual(conflict.status, arch.CONFLICT)
        self.assertFalse(conflict.accepted)
        self.assertTrue(conflict.duplicate)
        self.assertEqual(conflict.error_codes, (arch.CODE_INTENT_LINEAGE_CONFLICT,))
        self.assertIsNone(conflict.intent_state)
        self.assertEqual(ledger.state, before)
        self.assertEqual(ledger.record_for("i1")["lineage"], first.intent_state["lineage"])
        self.assertEqual(ledger.evaluation_count, 1)
        self.assertTrue(ledger.submit(raw()).accepted)

    def test_changed_lineage_evidence_conflicts_even_if_original_would_remain(self):
        ledger = make_ledger()
        ledger.submit(raw())
        before = deepcopy(ledger.state)
        changed = make_evidence(revisions={"r1": "b" * 64})
        conflict = ledger.submit(raw(evidence=changed))
        self.assertEqual(conflict.error_codes, (arch.CODE_INTENT_LINEAGE_CONFLICT,))
        self.assertEqual(ledger.state, before)
        self.assertEqual(ledger.evaluation_count, 1)

    def test_changed_nonlineage_payload_is_also_a_conflict(self):
        ledger = make_ledger()
        ledger.submit(raw())
        before = deepcopy(ledger.state)
        altered = make_proposal(receipt={"note": "altered"})
        conflict = ledger.submit(raw(intent=altered))
        self.assertEqual(conflict.error_codes, (arch.CODE_INTENT_REPLAY_CONFLICT,))
        self.assertEqual(ledger.state, before)
        self.assertEqual(ledger.evaluation_count, 1)

    def test_malformed_but_identifiable_lineage_replay_cannot_overwrite(self):
        ledger = make_ledger()
        ledger.submit(raw())
        before = deepcopy(ledger.state)
        payload = make_submission()
        del payload["lineage"]
        conflict = ledger.submit(json.dumps(payload))
        self.assertEqual(conflict.error_codes, (arch.CODE_INTENT_LINEAGE_CONFLICT,))
        self.assertEqual(ledger.state, before)
        self.assertEqual(ledger.evaluation_count, 1)

    def test_completely_malformed_replay_cannot_mutate_existing_record(self):
        ledger = make_ledger()
        first = ledger.submit(raw())
        before = deepcopy(ledger.state)
        rejected = ledger.submit("{not json")
        self.assertFalse(rejected.accepted)
        self.assertFalse(rejected.duplicate)
        self.assertEqual(ledger.state, before)
        self.assertEqual(ledger.record_for("i1"), first.intent_state)
        self.assertEqual(ledger.evaluation_count, 1)

    def test_reordering_lineage_nodes_conflicts_and_preserves_original_order(self):
        ledger = make_ledger()
        ledger.submit(raw())
        changed = make_lineage([conclusion(), premise()])
        conflict = ledger.submit(raw(lineage=changed))
        self.assertEqual(conflict.error_codes, (arch.CODE_INTENT_LINEAGE_CONFLICT,))
        self.assertEqual(
            [node["id"] for node in ledger.record_for("i1")["lineage"]["nodes"]],
            ["p1", "c1"],
        )

    def test_rejected_first_submission_does_not_consume_intent_id(self):
        ledger = make_ledger()
        malformed = ledger.submit("{broken")
        self.assertFalse(malformed.accepted)
        invalid = make_proposal()
        invalid["intents"][0]["intent_id"] = 9
        self.assertFalse(ledger.submit(raw(intent=invalid)).accepted)
        accepted = ledger.submit(raw())
        self.assertTrue(accepted.accepted)
        self.assertTrue(accepted.committed)
        self.assertEqual(accepted.sequence, 0)
        self.assertEqual(ledger.accepted_intent_ids, ("i1",))

    def test_committed_state_and_results_are_detached_copies(self):
        ledger = make_ledger()
        submission = make_submission()
        first = ledger.submit(json.dumps(submission))
        submission["lineage"]["authorization"] = "auth:mutated"
        first.intent_state["lineage"]["authorization"] = "auth:result-mutated"
        snapshot = ledger.state
        snapshot["i1"]["proposal"]["intents"].clear()
        record = ledger.record_for("i1")
        self.assertEqual(record["lineage"]["authorization"], "auth:receipt-1")
        self.assertEqual(len(record["proposal"]["intents"]), 1)
        replay = ledger.submit(raw())
        replay.intent_state["lineage"]["nodes"].clear()
        self.assertEqual(len(ledger.record_for("i1")["lineage"]["nodes"]), 2)

    def test_capacity_does_not_block_replay_and_rejects_new_id_atomically(self):
        ledger = make_ledger()
        with mock.patch.object(arch, "MAX_COMMITTED_INTENTS", 1):
            first = ledger.submit(raw())
            replay = ledger.submit(raw())
            self.assertEqual(replay.sequence, first.sequence)
            self.assertTrue(replay.duplicate)
            second = ledger.submit(raw(intent_id="i2"))
            self.assertEqual(second.error_codes, (arch.CODE_LEDGER_CAPACITY,))
            self.assertFalse(second.accepted)
            self.assertEqual(ledger.accepted_intent_ids, ("i1",))
            self.assertEqual(ledger.committed_count, 1)

    def test_result_receipt_is_deterministic_and_never_admits_execution(self):
        ledger = make_ledger()
        first = ledger.submit(raw()).as_dict()
        second = ledger.submit(raw()).as_dict()
        self.assertEqual(first["arch_schema"], arch.ARCH_SCHEMA_VERSION)
        self.assertEqual(first["execution_status"], arch.NOT_EXECUTED)
        self.assertIs(first["execution_admitted"], False)
        self.assertEqual(second["execution_status"], arch.NOT_EXECUTED)
        self.assertIs(second["execution_admitted"], False)
        self.assertEqual(first["payload_digest"], second["payload_digest"])
        self.assertNotEqual(first["status"], second["status"])


if __name__ == "__main__":
    unittest.main()
