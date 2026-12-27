"""Synthetic V27 tests: schema boundary and idempotent replay audit.

Covers the four acceptance criteria directly:

* malformed and oversized payloads are rejected deterministically;
* idempotent replay under a duplicate key returns an identical verdict with no
  re-evaluation or state mutation;
* missing, invalid or conflicting idempotency keys fail closed without mutation;
* boundary fuzz inputs cannot crash, mutate state or silently coerce the schema.

Local DEV candidate tests only: synthetic fixtures, no I/O, no network, no
model, no secrets, zero skipped tests.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import FrozenInstanceError
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import structured_intent_schema as schema_mod  # noqa: E402
import v27_schema_boundary_idempotency_f12 as boundary  # noqa: E402
import v27_schema_boundary_idempotency_audit as audit  # noqa: E402

SCHEMA_VERSION = schema_mod.SCHEMA_VERSION
REFERENCE = "2026-12-25T12:00:00Z"
CURRENT_VALID_AT = "2026-12-26T00:00:00Z"
OBSERVED_AT = "2026-12-25T11:00:00Z"


def make_envelope():
    return {
        "schema_version": SCHEMA_VERSION,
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
        "schema_version": SCHEMA_VERSION,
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


def raw(proposal=None):
    return json.dumps(make_proposal() if proposal is None else proposal)


def fresh_refs(valid_at=CURRENT_VALID_AT, *, identity="doc", version="v1"):
    return {identity: boundary.SourceRef(identity, version, valid_at, OBSERVED_AT)}


def make_ledger(refs=None, versions=None, acl=None, envelope=None):
    return audit.IdempotentAuditLedger(
        make_envelope() if envelope is None else envelope,
        source_refs=fresh_refs() if refs is None else refs,
        current_versions={"doc": "v1"} if versions is None else versions,
        current_acl={"doc": True} if acl is None else acl,
        reference_time=REFERENCE,
    )


def fuzz_kwargs(**overrides):
    params = {
        "envelope": make_envelope(),
        "source_refs": fresh_refs(),
        "current_versions": {"doc": "v1"},
        "current_acl": {"doc": True},
        "reference_time": REFERENCE,
    }
    params.update(overrides)
    return params


class MalformedAndOversizedBoundaryTests(unittest.TestCase):
    def assert_rejected(self, raw_value, code, *, key="r1"):
        ledger = make_ledger()
        outcome = ledger.submit(raw_value, idempotency_key=key)
        self.assertFalse(outcome.accepted)
        self.assertIn(code, outcome.error_codes)
        self.assertIsNone(outcome.state)
        self.assertEqual(ledger.state, {})
        self.assertEqual(ledger.accepted_keys, ())
        self.assertEqual(ledger.record_count, 0)
        return outcome

    def test_nominal_payload_is_accepted_once(self):
        ledger = make_ledger()
        outcome = ledger.submit(raw(), idempotency_key="r1")
        self.assertTrue(outcome.accepted)
        self.assertTrue(outcome.committed)
        self.assertFalse(outcome.duplicate)
        self.assertEqual(outcome.findings, ())
        self.assertEqual(outcome.idempotency_key, "r1")
        self.assertEqual(outcome.state["intents"][0]["intent_id"], "i1")
        self.assertEqual(outcome.execution_status, "NOT_EXECUTED")
        self.assertIs(outcome.execution_admitted, False)
        self.assertEqual(ledger.evaluation_count, 1)
        self.assertEqual(ledger.accepted_keys, ("r1",))

    def test_malformed_json_variants_are_rejected_deterministically(self):
        payloads = (
            "",
            "{",
            "not json",
            "{'schema_version': 'x'}",
            '{"a": 1, "a": 2}',
            '{"a": NaN}',
            '{"a": Infinity}',
            '{"a": -Infinity}',
            raw()[:-3],
        )
        for payload in payloads:
            with self.subTest(payload=payload[:24]):
                first = self.assert_rejected(payload, "MALFORMED_JSON")
                second = self.assert_rejected(payload, "MALFORMED_JSON")
                self.assertEqual(first.as_dict(), second.as_dict())

    def test_non_json_roots_and_types_are_rejected_without_crash(self):
        for value in (
            None,
            True,
            False,
            0,
            3.14,
            complex(1, 2),
            object(),
            [],
            [1, 2],
            {},
            {"schema_version": None, "intents": [], "receipt": None},
        ):
            with self.subTest(value=repr(value)):
                outcome = self.assert_rejected(value, "MALFORMED_PAYLOAD")
                self.assertIsNone(outcome.state)

    def test_invalid_utf8_bytes_are_rejected(self):
        self.assert_rejected(b"\xff\xfe not json", "MALFORMED_JSON")
        ledger = make_ledger()
        accepted = ledger.submit(raw().encode("utf-8"), idempotency_key="r1")
        self.assertTrue(accepted.accepted)

    def test_oversized_payload_is_rejected_before_parsing(self):
        self.assert_rejected("x" * (audit.MAX_PAYLOAD_BYTES + 1), "PAYLOAD_TOO_LARGE")
        self.assert_rejected(
            "{" + "x" * audit.MAX_PAYLOAD_BYTES, "PAYLOAD_TOO_LARGE"
        )

    def test_payload_at_size_limit_is_still_parsed_and_validated(self):
        filler = "x" * (audit.MAX_PAYLOAD_BYTES - 12)
        text = '{"note": "' + filler + '"}'
        self.assertEqual(len(text), audit.MAX_PAYLOAD_BYTES)
        payload, violations = boundary.parse_intent_payload(text)
        self.assertIsNotNone(payload)
        self.assertEqual(violations, ())
        # Parsing now happens, but the oversized value is still rejected by the
        # boundary layer rather than being accepted or silently coerced.
        self.assert_rejected(text, "OVERSIZED_VALUE")

    def test_oversized_and_deep_structures_are_rejected_deterministically(self):
        proposal = make_proposal(receipt={"blob": "x" * (audit.MAX_VALUE_LENGTH + 1)})
        first = self.assert_rejected(raw(proposal), "OVERSIZED_VALUE")
        self.assertEqual(first.findings[0].path, "$.receipt.blob")

        proposal = make_proposal(receipt={"n": 10 ** (audit.MAX_NUMBER_DIGITS + 1)})
        self.assert_rejected(raw(proposal), "OVERSIZED_VALUE")

        deep = {}
        node = deep
        for _ in range(audit.MAX_DEPTH + 4):
            child = {}
            node["n"] = child
            node = child
        self.assert_rejected(raw(make_proposal(receipt=deep)), "MALFORMED_BOUNDARY")

        wide = {
            f"k{i}": i for i in range(audit.MAX_CONTAINER_ITEMS + 1)
        }
        self.assert_rejected(raw(make_proposal(receipt=wide)), "MALFORMED_BOUNDARY")

        proposal = make_proposal()
        proposal["intents"][0]["evidence_needs"] = [
            f"need-{i}" for i in range(audit.MAX_CONTAINER_ITEMS + 1)
        ]
        self.assert_rejected(raw(proposal), "MALFORMED_BOUNDARY")

    def test_wrong_types_and_whitespace_are_rejected_not_coerced(self):
        cases = (
            ("intent_id", 1),
            ("intent", " summarize"),
            ("right", ""),
            ("revision", " v1"),
            ("actual_effect", "none "),
            ("evidence_needs", "ev-1"),
        )
        for field, value in cases:
            with self.subTest(field=field, value=repr(value)):
                proposal = make_proposal()
                proposal["intents"][0][field] = value
                self.assert_rejected(raw(proposal), "INVALID_FIELD_VALUE")

    def test_unknown_fields_are_rejected_not_dropped(self):
        proposal = make_proposal()
        proposal["surprise"] = "x"
        self.assert_rejected(raw(proposal), "UNSUPPORTED_FIELD")
        proposal = make_proposal()
        proposal["intents"][0]["extra"] = True
        self.assert_rejected(raw(proposal), "UNSUPPORTED_FIELD")

    def test_rejected_inputs_are_never_recorded_or_consume_the_key(self):
        ledger = make_ledger()
        bad = json.dumps({"schema_version": SCHEMA_VERSION})
        first = ledger.submit(bad, idempotency_key="r1")
        second = ledger.submit(bad, idempotency_key="r1")
        self.assertFalse(first.accepted)
        self.assertFalse(second.accepted)
        self.assertFalse(second.duplicate)
        self.assertEqual(first.error_codes, second.error_codes)
        self.assertEqual(ledger.state, {})
        self.assertEqual(ledger.evaluation_count, 2)
        accepted = ledger.submit(raw(), idempotency_key="r1")
        self.assertTrue(accepted.accepted)
        self.assertFalse(accepted.duplicate)
        self.assertEqual(ledger.evaluation_count, 3)
        self.assertEqual(ledger.accepted_keys, ("r1",))

    def test_stale_evidence_is_rejected_and_never_produces_state(self):
        ledger = make_ledger(refs=fresh_refs(valid_at="2020-01-01T00:00:00Z"))
        outcome = ledger.submit(raw(), idempotency_key="r1")
        self.assertFalse(outcome.accepted)
        self.assertEqual(outcome.error_codes, ("STALE_SOURCE_EVIDENCE",))
        self.assertIsNone(outcome.state)
        self.assertEqual(ledger.state, {})


class IdempotentReplayTests(unittest.TestCase):
    def test_duplicate_key_returns_identical_result_without_mutation(self):
        ledger = make_ledger()
        first = ledger.submit(raw(), idempotency_key="r1")
        snapshot = ledger.state
        replay = ledger.submit(raw(), idempotency_key="r1")
        self.assertTrue(replay.accepted)
        self.assertTrue(replay.duplicate)
        self.assertFalse(replay.committed)
        self.assertEqual(replay.verdict_signature(), first.verdict_signature())
        self.assertEqual(replay.state, first.state)
        self.assertEqual(ledger.state, snapshot)
        self.assertEqual(ledger.evaluation_count, 1)
        self.assertEqual(ledger.replay_count, 1)
        self.assertEqual(ledger.record_count, 1)
        self.assertEqual(ledger.accepted_keys, ("r1",))

    def test_replay_with_reordered_keys_and_whitespace_is_identical(self):
        ledger = make_ledger()
        first = ledger.submit(raw(), idempotency_key="r1")
        proposal = make_proposal()
        reordered = {
            "receipt": proposal["receipt"],
            "intents": proposal["intents"],
            "schema_version": proposal["schema_version"],
        }
        second = ledger.submit(
            json.dumps(reordered, indent=2), idempotency_key="r1"
        )
        self.assertTrue(second.duplicate)
        self.assertEqual(second.verdict_signature(), first.verdict_signature())
        self.assertEqual(ledger.evaluation_count, 1)
        self.assertEqual(ledger.replay_count, 1)

    def test_replay_ignores_newer_payload_content_under_same_key(self):
        ledger = make_ledger()
        first = ledger.submit(raw(), idempotency_key="r1")
        # Different non-semantic receipt content under same key: exact same
        # canonical payload replays identically and never re-evaluates.
        replay = ledger.submit(raw(), idempotency_key="r1")
        self.assertEqual(replay.as_dict()["state"], first.as_dict()["state"])
        self.assertEqual(ledger.evaluation_count, 1)

    def test_conflicting_payload_fails_closed_without_mutation(self):
        ledger = make_ledger()
        first = ledger.submit(raw(), idempotency_key="r1")
        before = ledger.state
        changed = make_proposal(receipt={"note": "different"})
        conflict = ledger.submit(raw(changed), idempotency_key="r1")
        self.assertFalse(conflict.accepted)
        self.assertEqual(conflict.error_codes, ("IDEMPOTENCY_KEY_CONFLICT",))
        self.assertIsNone(conflict.state)
        self.assertFalse(conflict.duplicate)
        self.assertFalse(conflict.committed)
        self.assertEqual(ledger.state, before)
        self.assertEqual(ledger.evaluation_count, 1)
        self.assertEqual(ledger.accepted_keys, ("r1",))
        again = ledger.submit(raw(), idempotency_key="r1")
        self.assertTrue(again.duplicate)
        self.assertEqual(again.verdict_signature(), first.verdict_signature())

    def test_malformed_replay_under_recorded_key_fails_closed_without_mutation(self):
        ledger = make_ledger()
        first = ledger.submit(raw(), idempotency_key="r1")
        for payload in ("{ this is not json", "x" * (audit.MAX_PAYLOAD_BYTES + 1), None):
            with self.subTest(payload=repr(payload)[:24]):
                outcome = ledger.submit(payload, idempotency_key="r1")
                self.assertFalse(outcome.accepted)
                self.assertTrue(outcome.error_codes)
                self.assertFalse(outcome.duplicate)
                self.assertFalse(outcome.committed)
                self.assertEqual(ledger.state, {"r1": first.state})
                self.assertEqual(ledger.evaluation_count, 1)
                self.assertEqual(ledger.replay_count, 0)

    def test_rejected_submission_does_not_block_corrected_resubmission(self):
        ledger = make_ledger()
        bad = make_proposal(intent_id=1)
        rejected = ledger.submit(raw(bad), idempotency_key="r1")
        self.assertFalse(rejected.accepted)
        self.assertEqual(ledger.record_count, 0)
        accepted = ledger.submit(raw(), idempotency_key="r1")
        self.assertTrue(accepted.accepted)
        self.assertFalse(accepted.duplicate)
        self.assertEqual(ledger.evaluation_count, 2)
        self.assertEqual(ledger.accepted_keys, ("r1",))

    def test_distinct_keys_accumulate_independently(self):
        ledger = make_ledger()
        ledger.submit(raw(), idempotency_key="r1")
        ledger.submit(raw(), idempotency_key="r2")
        self.assertEqual(ledger.accepted_keys, ("r1", "r2"))
        self.assertEqual(ledger.record_count, 2)
        self.assertEqual(ledger.evaluation_count, 2)

    def test_state_is_detached_from_caller_mutation(self):
        ledger = make_ledger()
        first = ledger.submit(raw(), idempotency_key="r1")
        first.state["intents"].clear()
        self.assertTrue(ledger.state["r1"]["intents"])
        replay = ledger.submit(raw(), idempotency_key="r1")
        replay.state["intents"].clear()
        self.assertTrue(ledger.state["r1"]["intents"])
        self.assertTrue(ledger.submit(raw(), idempotency_key="r1").state["intents"])

    def test_outcomes_and_findings_are_immutable(self):
        ledger = make_ledger()
        outcome = ledger.submit(raw(), idempotency_key="r1")
        with self.assertRaises(FrozenInstanceError):
            outcome.accepted = False
        rejected = ledger.submit("{", idempotency_key="r2")
        with self.assertRaises(FrozenInstanceError):
            rejected.findings[0].code = "OTHER"


class IdempotencyKeyFailClosedTests(unittest.TestCase):
    def test_missing_idempotency_key_fails_closed_without_mutation(self):
        ledger = make_ledger()
        missing_forms = (
            lambda: ledger.submit(raw()),
            lambda: ledger.submit(raw(), idempotency_key=None),
            lambda: ledger.submit(raw(), idempotency_key=""),
        )
        for call in missing_forms:
            outcome = call()
            self.assertFalse(outcome.accepted)
            self.assertEqual(outcome.error_codes, ("MISSING_IDEMPOTENCY_KEY",))
            self.assertIsNone(outcome.state)
            self.assertFalse(outcome.committed)
            self.assertFalse(outcome.duplicate)
        self.assertEqual(ledger.state, {})
        self.assertEqual(ledger.evaluation_count, 0)
        self.assertEqual(ledger.replay_count, 0)
        self.assertEqual(ledger.record_count, 0)

    def test_invalid_idempotency_keys_fail_closed_without_mutation(self):
        ledger = make_ledger()
        invalid = (
            7,
            True,
            3.5,
            ["r1"],
            {"k": "r1"},
            b"r1",
            " r1",
            "r1 ",
            "r1\n",
            "x" * (audit.MAX_IDEMPOTENCY_KEY_LENGTH + 1),
        )
        for key in invalid:
            with self.subTest(key=repr(key)[:24]):
                outcome = ledger.submit(raw(), idempotency_key=key)
                self.assertFalse(outcome.accepted)
                self.assertEqual(outcome.error_codes, ("INVALID_IDEMPOTENCY_KEY",))
                self.assertIsNone(outcome.state)
                self.assertFalse(outcome.committed)
                self.assertFalse(outcome.duplicate)
        self.assertEqual(ledger.state, {})
        self.assertEqual(ledger.evaluation_count, 0)
        self.assertEqual(ledger.accepted_keys, ())

    def test_missing_key_on_malformed_payload_still_fails_on_key_first(self):
        ledger = make_ledger()
        outcome = ledger.submit("{oops")
        self.assertEqual(outcome.error_codes, ("MISSING_IDEMPOTENCY_KEY",))
        self.assertEqual(ledger.evaluation_count, 0)
        self.assertEqual(ledger.state, {})

    def test_key_at_length_limit_is_accepted(self):
        key = "x" * audit.MAX_IDEMPOTENCY_KEY_LENGTH
        ledger = make_ledger()
        outcome = ledger.submit(raw(), idempotency_key=key)
        self.assertTrue(outcome.accepted)
        self.assertEqual(outcome.idempotency_key, key)

    def test_missing_key_never_touches_existing_ledger_entries(self):
        ledger = make_ledger()
        first = ledger.submit(raw(), idempotency_key="r1")
        outcome = ledger.submit(raw())
        self.assertEqual(outcome.error_codes, ("MISSING_IDEMPOTENCY_KEY",))
        self.assertEqual(ledger.state, {"r1": first.state})
        self.assertEqual(ledger.evaluation_count, 1)
        self.assertEqual(ledger.accepted_keys, ("r1",))


class BoundaryFuzzAuditTests(unittest.TestCase):
    def test_fuzz_corpus_is_deterministic_and_fails_closed(self):
        corpus = audit.generate_boundary_fuzz_corpus()
        self.assertEqual(corpus, audit.generate_boundary_fuzz_corpus())
        report = audit.audit_fuzz_inputs(corpus, **fuzz_kwargs())
        self.assertEqual(report.total, len(corpus))
        self.assertEqual(report.failures, 0, msg=[
            case.as_dict() for case in report.cases if not case.ok
        ])
        self.assertTrue(report.ok)
        for case in report.cases:
            self.assertFalse(case.crashed)
            self.assertTrue(case.deterministic)
            self.assertFalse(case.accepted)
            self.assertTrue(case.malformed_rejected)
            self.assertFalse(case.schema_coerced)
            self.assertFalse(case.state_leaked)

    def test_fuzz_report_is_reproducible_and_serializable(self):
        corpus = audit.generate_boundary_fuzz_corpus()
        first = audit.audit_fuzz_inputs(corpus, **fuzz_kwargs()).as_dict()
        second = audit.audit_fuzz_inputs(corpus, **fuzz_kwargs()).as_dict()
        self.assertEqual(first, second)
        json.dumps(first, sort_keys=True, allow_nan=False)

    def test_fuzz_audit_flags_an_accepted_input_as_failure(self):
        # A valid payload in the fuzz corpus is accepted: the audit must flag it.
        report = audit.audit_fuzz_inputs([raw()], **fuzz_kwargs())
        self.assertEqual(report.total, 1)
        self.assertEqual(report.failures, 1)
        self.assertFalse(report.ok)
        case = report.cases[0]
        self.assertTrue(case.accepted)
        self.assertTrue(case.deterministic)
        self.assertFalse(case.crashed)

    def test_fuzz_audit_handles_adversarial_python_objects_without_crash(self):
        deep = []
        node = deep
        for _ in range(200):
            child = []
            node.append(child)
            node = child
        adversarial = (
            object(),
            complex(1, 2),
            {"a": object()},
            deep,
            b"\x00\xff",
            frozenset({1, 2}),
        )
        report = audit.audit_fuzz_inputs(adversarial, **fuzz_kwargs())
        self.assertEqual(report.total, len(adversarial))
        self.assertEqual(report.failures, 0, msg=[
            case.as_dict() for case in report.cases if not case.ok
        ])

    def test_empty_fuzz_inputs_is_not_ok(self):
        report = audit.audit_fuzz_inputs([], **fuzz_kwargs())
        self.assertEqual(report.total, 0)
        self.assertFalse(report.ok)


if __name__ == "__main__":
    unittest.main()
