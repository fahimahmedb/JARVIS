"""Nominal, boundary and adversarial tests for the M02 -> M04 acceptance gate.

All fixtures are local, deterministic and synthetic.  No test is skipped and
no production module is imported or mutated.
"""

from __future__ import annotations

from copy import deepcopy
import hashlib
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_m02_m04_grounding_provenance_acceptance_gate as gate  # noqa: E402

FILE_ID = "brief.pdf"
OTHER_FILE_ID = "other.pdf"
FILE_SHA256 = hashlib.sha256(b"brief body").hexdigest()
OTHER_FILE_SHA256 = hashlib.sha256(b"other body").hexdigest()
ANSWER = "Le brief décrit le reçu [1]."
SPANS = [
    {
        "path": "docs/receipt.txt",
        "sha256": hashlib.sha256(b"receipt body").hexdigest(),
        "source_ref": "PRODUCT:F04",
    },
    {
        "path": "docs/brief.txt",
        "sha256": hashlib.sha256(b"brief source").hexdigest(),
        "source_ref": "PRODUCT:F02",
    },
]


def m02_provenance_oracle(spans):
    """Independent byte-level reimplementation of the M02 digest scheme."""

    parts = []
    for span in sorted(spans, key=lambda item: item["path"]):
        raw = f"{span['path']}:{span['sha256']}:{span['source_ref']}"
        parts.append(hashlib.sha256(raw.encode("utf-8")).hexdigest())
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


def file_request(**changes):
    value = {
        "schema": gate.FILE_REQUEST_SCHEMA,
        "file_id": FILE_ID,
        "file_sha256": FILE_SHA256,
    }
    value.update(changes)
    return value


def grounding(**changes):
    options = {
        "file_id": FILE_ID,
        "file_sha256": FILE_SHA256,
        "answer": ANSWER,
        "spans": deepcopy(SPANS),
        "grounded": True,
    }
    options.update(changes)
    return gate.make_m02_grounding_result(**options)


def reidentified(result, **changes):
    """Change M02 content and recompute identity, not provenance truth."""

    value = dict(result, **changes)
    value["grounding_id"] = gate.m02_grounding_result_id(value)
    return value


def bound_receipt():
    return gate.make_file_acceptance_receipt(file_request(), grounding())


def bound_receipt_without_digest():
    receipt = bound_receipt()
    del receipt["provenance_digest"]
    return receipt


def bound_receipt_with(digest):
    receipt = bound_receipt()
    receipt["provenance_digest"] = digest
    return receipt


def bound_receipt_reid_with(digest):
    receipt = bound_receipt_with(digest)
    payload = {key: value for key, value in receipt.items() if key != "receipt_id"}
    receipt["receipt_id"] = hashlib.sha256(
        gate.canonical(payload).encode("utf-8")
    ).hexdigest()
    return receipt


class ConnectedJourneyTests(unittest.TestCase):
    """Nominal: M02 grounded answer to M04 file acceptance receipt."""

    def assert_accepted(self, result):
        self.assertEqual(result["schema"], gate.CALLER_RESULT_SCHEMA)
        self.assertEqual(result["source_refs"], ["PRODUCT:F02", "PRODUCT:F04"])
        self.assertEqual(result["status"], gate.ACCEPTED)
        self.assertTrue(result["accepted"])
        self.assertFalse(result["refused"])
        self.assertIsNone(result["reason"])
        self.assertEqual(result["file_id"], FILE_ID)

    def test_connected_journey_receipt_provenance_digest_matches_source_refs(self):
        result = gate.file_acceptance_caller(file_request(), grounding())

        self.assert_accepted(result)
        receipt = result["acceptance_receipt"]
        self.assertIsNotNone(receipt)
        self.assertEqual(receipt["schema"], gate.RECEIPT_SCHEMA)
        m02 = grounding()
        # The receipt digest is byte-identical to the M02 digest and to an
        # independent recomputation over the M02 source refs.
        self.assertEqual(receipt["provenance_digest"], m02["provenance_digest"])
        self.assertEqual(receipt["provenance_digest"], m02_provenance_oracle(SPANS))
        self.assertEqual(receipt["source_refs"], ["PRODUCT:F02", "PRODUCT:F04"])
        self.assertEqual(receipt["grounding_id"], m02["grounding_id"])
        self.assertEqual(receipt["file_id"], FILE_ID)
        self.assertEqual(receipt["file_sha256"], FILE_SHA256)
        payload = {
            key: value for key, value in receipt.items() if key != "receipt_id"
        }
        expected_id = hashlib.sha256(
            gate.canonical(payload).encode("utf-8")
        ).hexdigest()
        self.assertEqual(receipt["receipt_id"], expected_id)

    def test_caller_consumes_m02_result_and_passes_both_inputs_to_factory(self):
        observed = []

        def factory(request, result):
            observed.append((deepcopy(request), deepcopy(result)))
            return gate.make_file_acceptance_receipt(request, result)

        result = gate.file_acceptance_caller(
            file_request(), grounding(), m04_receipt_factory=factory
        )

        self.assert_accepted(result)
        self.assertEqual(len(observed), 1)
        self.assertEqual(observed[0][0], file_request())
        self.assertEqual(observed[0][1], grounding())

    def test_caller_does_not_mutate_inputs_and_outputs_are_detached(self):
        request = file_request()
        m02 = grounding()
        original_request = deepcopy(request)
        original_m02 = deepcopy(m02)

        first = gate.file_acceptance_caller(request, m02)
        first["acceptance_receipt"]["file_id"] = "changed"
        second = gate.file_acceptance_caller(request, m02)

        self.assertEqual(request, original_request)
        self.assertEqual(m02, original_m02)
        self.assertEqual(second["acceptance_receipt"]["file_id"], FILE_ID)
        self.assertNotEqual(
            first["acceptance_receipt"], second["acceptance_receipt"]
        )

    def test_existing_bound_receipt_passes_direct_boundary_validation(self):
        checked = gate.check_acceptance_receipt(
            file_request(), grounding(), bound_receipt()
        )
        self.assertEqual(checked, bound_receipt())
        self.assertIsNot(checked, bound_receipt())

    def test_explicit_integration_aliases_execute_the_same_boundary(self):
        self.assertIs(
            gate.emit_file_acceptance_receipt, gate.file_acceptance_caller
        )
        self.assertIs(
            gate.accept_file_with_grounding, gate.file_acceptance_caller
        )
        self.assertIs(
            gate.validate_grounding_binding, gate.check_acceptance_receipt
        )
        self.assertIs(
            gate.make_grounding_result, gate.make_m02_grounding_result
        )
        result = gate.emit_file_acceptance_receipt(file_request(), grounding())
        self.assertTrue(result["accepted"])

    def test_grounding_result_id_is_deterministic_and_content_bound(self):
        first = grounding()
        second = grounding()
        self.assertEqual(first, second)
        self.assertEqual(gate.m02_grounding_result_id(first), first["grounding_id"])
        changed = reidentified(first, answer=ANSWER + "!")
        self.assertNotEqual(first["grounding_id"], changed["grounding_id"])

    def test_span_order_does_not_change_digest_or_source_refs(self):
        shuffled = list(reversed(SPANS))
        self.assertEqual(
            grounding(spans=shuffled)["provenance_digest"],
            grounding()["provenance_digest"],
        )
        receipt = gate.make_file_acceptance_receipt(
            file_request(), grounding(spans=shuffled)
        )
        self.assertEqual(receipt["source_refs"], ["PRODUCT:F02", "PRODUCT:F04"])

    def test_single_span_journey_is_also_accepted(self):
        single = [SPANS[0]]
        result = gate.file_acceptance_caller(
            file_request(), grounding(spans=single)
        )
        self.assertEqual(result["status"], gate.ACCEPTED)
        self.assertEqual(
            result["acceptance_receipt"]["provenance_digest"],
            m02_provenance_oracle(single),
        )
        self.assertEqual(
            result["acceptance_receipt"]["source_refs"], ["PRODUCT:F04"]
        )


class RefusalAssertions:
    """Shared assertion: a refused caller result never carries a receipt."""

    def assert_refused(self, result, reason):
        self.assertEqual(result["schema"], gate.CALLER_RESULT_SCHEMA)
        self.assertEqual(result["source_refs"], ["PRODUCT:F02", "PRODUCT:F04"])
        self.assertEqual(result["status"], gate.REFUSED)
        self.assertFalse(result["accepted"])
        self.assertTrue(result["refused"])
        self.assertEqual(result["reason"], reason)
        self.assertIsNone(result["acceptance_receipt"])


class M02GroundingResultTests(RefusalAssertions, unittest.TestCase):
    """Negative: M04 refuses absent, malformed, tampered or ungrounded M02."""

    def call(self, m02, factory=None):
        calls = []

        def recording_factory(request, result):
            calls.append((request, result))
            if factory is None:
                return gate.make_file_acceptance_receipt(request, result)
            return factory(request, result)

        result = gate.file_acceptance_caller(
            file_request(), m02, m04_receipt_factory=recording_factory
        )
        self.assertEqual(
            calls, [], "the M04 factory must not be reached on refusal"
        )
        return result

    def test_missing_m02_grounding_result_fails_closed(self):
        self.assert_refused(
            self.call(None), gate.REASON_MISSING_M02
        )
        with self.assertRaises(gate.AcceptanceRefusal) as caught:
            gate.validate_m02_grounding_result(None)
        self.assertEqual(caught.exception.reason, gate.REASON_MISSING_M02)

    def test_m02_result_missing_provenance_digest_emits_no_receipt(self):
        # Negative acceptance: missing provenance digest => no receipt and no
        # factory call at all.
        without_key = grounding()
        del without_key["provenance_digest"]
        with_null = grounding()
        with_null["provenance_digest"] = None
        for m02 in (without_key, with_null, {}):
            with self.subTest(m02=m02):
                self.assert_refused(
                    self.call(m02), gate.REASON_DIGEST_MISSING
                )
        with self.assertRaises(gate.AcceptanceRefusal) as caught:
            gate.validate_m02_grounding_result(without_key)
        self.assertEqual(caught.exception.reason, gate.REASON_DIGEST_MISSING)

    def test_m02_provenance_digest_must_match_its_source_refs(self):
        tampered = reidentified(grounding(), provenance_digest="0" * 64)
        self.assert_refused(
            self.call(tampered), gate.REASON_DIGEST_MISMATCH
        )

    def test_m02_provenance_digest_with_bad_format_is_refused(self):
        malformed = dict(grounding(), provenance_digest="not-a-digest")
        self.assert_refused(
            self.call(malformed), gate.REASON_DIGEST_MISMATCH
        )

    def test_m02_content_tamper_cannot_reuse_the_original_id(self):
        for changes in (
            {"grounded": False},
            {"file_sha256": OTHER_FILE_SHA256},
            {"file_id": OTHER_FILE_ID},
        ):
            with self.subTest(changes=changes):
                self.assert_refused(
                    self.call(dict(grounding(), **changes)),
                    gate.REASON_GROUNDING_ID,
                )

    def test_well_formed_but_ungrounded_m02_result_is_refused(self):
        self.assert_refused(
            self.call(grounding(grounded=False)), gate.REASON_NOT_GROUNDED
        )

    def test_m02_answer_tamper_fails_the_answer_digest_check(self):
        for changes in (
            {"answer": "a different answer"},
            {"answer_sha256": "0" * 64},
        ):
            with self.subTest(changes=changes):
                self.assert_refused(
                    self.call(dict(grounding(), **changes)),
                    gate.REASON_ANSWER_MISMATCH,
                )

    def test_malformed_m02_results_fail_closed(self):
        missing_answer = grounding()
        del missing_answer["answer"]
        extra_field = grounding()
        extra_field["fresh"] = True
        cases = (
            "result",
            [],
            42,
            missing_answer,
            extra_field,
            dict(grounding(), schema="JARVIS-M02-GROUNDING-RESULT/2"),
            dict(grounding(), file_id=""),
            dict(grounding(), file_id="Brief.pdf"),
            dict(grounding(), file_id="bad file id"),
            dict(grounding(), file_sha256="A" * 64),
            dict(grounding(), file_sha256="short"),
            dict(grounding(), answer=""),
            dict(grounding(), answer_sha256="not-a-hash"),
            dict(grounding(), grounded="true"),
            dict(grounding(), grounding_id="X" * 64),
            dict(grounding(), spans={}),
            dict(grounding(), spans="spans"),
            dict(grounding(), spans=None),
            {1: "non-string key"},
        )
        for m02 in cases:
            with self.subTest(m02=m02):
                self.assert_refused(
                    self.call(m02), gate.REASON_M02_INVALID
                )

    def test_span_boundary_violations_fail_closed(self):
        base = grounding()
        long_path = "x" * (gate.MAX_SPAN_PATH + 1)
        cases = (
            [None],
            ["docs/brief.txt"],
            [{"path": "docs/brief.txt", "sha256": "b" * 64}],
            [
                {
                    "path": "docs/brief.txt",
                    "sha256": "b" * 64,
                    "source_ref": "PRODUCT:F02",
                    "extra": True,
                }
            ],
            [
                {
                    "path": "",
                    "sha256": "b" * 64,
                    "source_ref": "PRODUCT:F02",
                }
            ],
            [
                {
                    "path": "bad\x00path",
                    "sha256": "b" * 64,
                    "source_ref": "PRODUCT:F02",
                }
            ],
            [
                {
                    "path": long_path,
                    "sha256": "b" * 64,
                    "source_ref": "PRODUCT:F02",
                }
            ],
            [
                {
                    "path": "docs/brief.txt",
                    "sha256": "B" * 64,
                    "source_ref": "PRODUCT:F02",
                }
            ],
            [
                {
                    "path": "docs/brief.txt",
                    "sha256": "b" * 64,
                    "source_ref": "",
                }
            ],
            [
                {
                    "path": "docs/x.txt",
                    "sha256": "b" * 64,
                    "source_ref": "PRODUCT:F02",
                },
                {
                    "path": "docs/x.txt",
                    "sha256": "c" * 64,
                    "source_ref": "PRODUCT:F04",
                },
            ],
            {1: "non-string key"},
        )
        for spans in cases:
            with self.subTest(spans=spans):
                self.assert_refused(
                    self.call(dict(base, spans=spans)), gate.REASON_M02_INVALID
                )

    def test_m02_result_for_another_file_is_refused(self):
        for changes in (
            {"file_id": OTHER_FILE_ID},
            {"file_sha256": OTHER_FILE_SHA256},
        ):
            with self.subTest(changes=changes):
                self.assert_refused(
                    self.call(reidentified(grounding(), **changes)),
                    gate.REASON_M02_FILE_MISMATCH,
                )

    def test_m02_builder_rejects_invalid_construction_arguments(self):
        invalid = (
            {"file_id": ""},
            {"file_id": "A" * 8},
            {"file_id": "x" * (gate.MAX_FILE_ID + 1)},
            {"file_sha256": "C" * 64},
            {"file_sha256": "short"},
            {"answer": ""},
            {"answer": None},
            {"grounded": 1},
            {"spans": []},
            {"spans": None},
            {"spans": "spans"},
        )
        for changes in invalid:
            with self.subTest(changes=changes):
                options = {
                    "file_id": FILE_ID,
                    "file_sha256": FILE_SHA256,
                    "answer": ANSWER,
                    "spans": deepcopy(SPANS),
                    "grounded": True,
                }
                options.update(changes)
                with self.assertRaises(ValueError):
                    gate.make_m02_grounding_result(**options)

    def test_provenance_digest_helper_rejects_invalid_spans(self):
        cases = (
            "spans",
            [],
            None,
            (SPANS[0],),
            [None],
            [{1: "non-string key"}],
            [{"path": "p", "sha256": "b" * 64}],
            [{"path": "", "sha256": "b" * 64, "source_ref": "PRODUCT:F02"}],
            [{"path": "p", "sha256": "bad", "source_ref": "PRODUCT:F02"}],
            [{"path": "p", "sha256": "b" * 64, "source_ref": ""}],
            [SPANS[0], SPANS[0]],
        )
        for spans in cases:
            with self.subTest(spans=spans):
                with self.assertRaises(ValueError):
                    gate.provenance_digest(spans)
                with self.assertRaises(ValueError):
                    gate.source_refs_from_spans(spans)

    def test_provenance_digest_is_sensitive_to_every_span_field(self):
        original = gate.provenance_digest(SPANS)
        for field, replacement in (
            ("path", "docs/other.txt"),
            ("sha256", "0" * 64),
            ("source_ref", "PRODUCT:F99"),
        ):
            with self.subTest(field=field):
                mutated = deepcopy(SPANS)
                mutated[0][field] = replacement
                self.assertNotEqual(
                    gate.provenance_digest(mutated), original
                )


class ReceiptBindingTests(RefusalAssertions, unittest.TestCase):
    """Regression: an omitted or mutated M02 digest never yields a receipt."""

    def call_with_receipt(self, receipt):
        return gate.file_acceptance_caller(
            file_request(),
            grounding(),
            m04_receipt_factory=lambda _request, _result: receipt,
        )

    def test_regression_counterexample_factory_without_binding_is_refused(self):
        result = gate.file_acceptance_caller(
            file_request(),
            grounding(),
            m04_receipt_factory=gate.current_candidate_receipt_factory,
        )
        self.assert_refused(result, gate.REASON_RECEIPT_DIGEST_MISSING)

    def test_regression_receipt_omitting_the_m02_digest_is_refused(self):
        # Regression test: fails if M04 accepts a receipt that omits the M02
        # provenance digest.
        for receipt in (bound_receipt_without_digest(), bound_receipt_with(None)):
            with self.subTest(receipt=receipt):
                self.assert_refused(
                    self.call_with_receipt(receipt),
                    gate.REASON_RECEIPT_DIGEST_MISSING,
                )
        with self.assertRaises(gate.AcceptanceRefusal) as caught:
            gate.check_acceptance_receipt(
                file_request(), grounding(), bound_receipt_without_digest()
            )
        self.assertEqual(
            caught.exception.reason, gate.REASON_RECEIPT_DIGEST_MISSING
        )

    def test_regression_receipt_mutating_the_m02_digest_is_refused(self):
        # Regression test: fails if M04 accepts a receipt that mutates the
        # M02 provenance digest, even when the receipt id is recomputed to
        # stay self-consistent.
        for receipt in (
            bound_receipt_with("0" * 64),
            bound_receipt_reid_with("0" * 64),
        ):
            with self.subTest(receipt=receipt):
                self.assert_refused(
                    self.call_with_receipt(receipt),
                    gate.REASON_RECEIPT_DIGEST_MISMATCH,
                )
        with self.assertRaises(gate.AcceptanceRefusal) as caught:
            gate.check_acceptance_receipt(
                file_request(), grounding(), bound_receipt_with("0" * 64)
            )
        self.assertEqual(
            caught.exception.reason, gate.REASON_RECEIPT_DIGEST_MISMATCH
        )

    def test_mutated_digest_wins_over_a_stale_receipt_id(self):
        receipt = bound_receipt()
        receipt["provenance_digest"] = "f" * 64
        # receipt_id deliberately left stale: the digest check fires first.
        self.assert_refused(
            self.call_with_receipt(receipt), gate.REASON_RECEIPT_DIGEST_MISMATCH
        )

    def test_receipt_grounding_id_must_name_the_m02_result(self):
        receipt = bound_receipt()
        receipt["grounding_id"] = "0" * 64
        self.assert_refused(
            self.call_with_receipt(receipt),
            gate.REASON_RECEIPT_GROUNDING_MISMATCH,
        )

    def test_receipt_source_refs_must_match_the_m02_source_refs(self):
        for source_refs in (
            [],
            ["PRODUCT:F02"],
            ["PRODUCT:F02", "PRODUCT:F04", "PRODUCT:F99"],
            ["PRODUCT:F04", "PRODUCT:F02"],
            ("PRODUCT:F02", "PRODUCT:F04"),
        ):
            with self.subTest(source_refs=source_refs):
                receipt = bound_receipt()
                receipt["source_refs"] = source_refs
                self.assert_refused(
                    self.call_with_receipt(receipt),
                    gate.REASON_RECEIPT_SOURCE_REFS_MISMATCH,
                )

    def test_receipt_file_binding_must_match_the_accepted_request(self):
        for field, replacement in (
            ("file_id", OTHER_FILE_ID),
            ("file_sha256", OTHER_FILE_SHA256),
        ):
            with self.subTest(field=field):
                receipt = bound_receipt()
                receipt[field] = replacement
                self.assert_refused(
                    self.call_with_receipt(receipt),
                    gate.REASON_RECEIPT_FILE_MISMATCH,
                )

    def test_receipt_id_must_match_receipt_content(self):
        receipt = bound_receipt()
        receipt["receipt_id"] = "0" * 64
        self.assert_refused(
            self.call_with_receipt(receipt), gate.REASON_RECEIPT_ID_MISMATCH
        )

    def test_malformed_receipts_fail_closed(self):
        missing_schema = bound_receipt()
        del missing_schema["schema"]
        cases = (
            (None, {gate.REASON_RECEIPT_INVALID}),
            ("receipt", {gate.REASON_RECEIPT_INVALID}),
            ([], {gate.REASON_RECEIPT_INVALID}),
            ({1: "non-string key"}, {gate.REASON_RECEIPT_INVALID}),
            ({}, {gate.REASON_RECEIPT_DIGEST_MISSING}),
            (missing_schema, {gate.REASON_RECEIPT_INVALID}),
            (
                dict(bound_receipt(), schema="OTHER/1"),
                {gate.REASON_RECEIPT_INVALID},
            ),
            (
                dict(bound_receipt(), note="extra"),
                {gate.REASON_RECEIPT_INVALID},
            ),
            (
                dict(bound_receipt(), receipt_id="X" * 64),
                {gate.REASON_RECEIPT_INVALID},
            ),
            (
                dict(bound_receipt(), receipt_id=True),
                {gate.REASON_RECEIPT_INVALID},
            ),
        )
        for receipt, reasons in cases:
            with self.subTest(receipt=receipt):
                result = self.call_with_receipt(receipt)
                self.assertIn(result["reason"], reasons)
                self.assertFalse(result["accepted"])
                self.assertIsNone(result["acceptance_receipt"])

    def test_non_callable_and_failing_factories_fail_closed(self):
        not_callable = gate.file_acceptance_caller(
            file_request(), grounding(), m04_receipt_factory=None
        )
        self.assert_refused(not_callable, gate.REASON_FACTORY_INVALID)

        def broken_factory(_request, _result):
            raise RuntimeError("synthetic M04 failure")

        broken = gate.file_acceptance_caller(
            file_request(), grounding(), m04_receipt_factory=broken_factory
        )
        self.assert_refused(broken, gate.REASON_RECEIPT_INVALID)

        def typed_failure(_request, _result):
            raise gate.AcceptanceRefusal(
                gate.REASON_RECEIPT_INVALID, "synthetic typed refusal"
            )

        typed = gate.file_acceptance_caller(
            file_request(), grounding(), m04_receipt_factory=typed_failure
        )
        self.assert_refused(typed, gate.REASON_RECEIPT_INVALID)

    def test_factory_cannot_smuggle_a_mutation_through_its_arguments(self):
        def hostile_factory(request, result):
            # The factory mutates its own deep copies; the caller still
            # validates against its detached inputs.
            result["provenance_digest"] = "0" * 64
            return {
                "schema": gate.RECEIPT_SCHEMA,
                "receipt_id": "0" * 64,
                "file_id": request["file_id"],
                "file_sha256": request["file_sha256"],
                "grounding_id": result["grounding_id"],
                "provenance_digest": result["provenance_digest"],
                "source_refs": gate.source_refs_from_spans(result["spans"]),
            }

        result = gate.file_acceptance_caller(
            file_request(), grounding(), m04_receipt_factory=hostile_factory
        )
        self.assert_refused(result, gate.REASON_RECEIPT_DIGEST_MISMATCH)

    def test_factory_error_on_an_invalid_request_never_reaches_the_m02_result(self):
        invalid = gate.file_acceptance_caller(
            file_request(file_id=""), grounding()
        )
        self.assert_refused(invalid, gate.REASON_FILE_INVALID)
        missing = gate.file_acceptance_caller(file_request(), None)
        self.assert_refused(missing, gate.REASON_MISSING_M02)


class FileRequestBoundaryTests(RefusalAssertions, unittest.TestCase):
    """Boundary: the accepted file identity is strict but well defined."""

    def call(self, request):
        return gate.file_acceptance_caller(request, grounding())

    def test_minimal_and_maximal_file_ids_are_accepted(self):
        for file_id in ("a", "x" * gate.MAX_FILE_ID):
            with self.subTest(file_id=file_id):
                request = file_request(file_id=file_id)
                m02 = grounding(file_id=file_id)
                result = gate.file_acceptance_caller(request, m02)
                self.assertEqual(result["status"], gate.ACCEPTED)
                self.assertEqual(result["file_id"], file_id)
                self.assertEqual(
                    result["acceptance_receipt"]["file_id"], file_id
                )

    def test_out_of_range_file_ids_are_refused(self):
        for file_id in (
            "",
            "x" * (gate.MAX_FILE_ID + 1),
            "-leading-dash",
            "Uppercase.pdf",
            "bad file id",
            "bad/id",
            None,
            42,
        ):
            with self.subTest(file_id=file_id):
                result = self.call(file_request(file_id=file_id))
                self.assert_refused(result, gate.REASON_FILE_INVALID)
                self.assertIsNone(result["file_id"])

    def test_file_sha256_boundaries_are_refused(self):
        for file_sha256 in (
            "",
            "short",
            "A" * 64,
            "A" * 63,
            "a" * 65,
            None,
            42,
        ):
            with self.subTest(file_sha256=file_sha256):
                result = self.call(file_request(file_sha256=file_sha256))
                self.assert_refused(result, gate.REASON_FILE_INVALID)

    def test_structurally_invalid_file_requests_are_refused(self):
        for request in (
            None,
            "request",
            [],
            {},
            {1: "non-string key"},
            {"file_id": FILE_ID, "file_sha256": FILE_SHA256},
            dict(file_request(), schema="OTHER/1"),
            dict(file_request(), note="extra"),
        ):
            with self.subTest(request=request):
                result = self.call(request)
                self.assert_refused(result, gate.REASON_FILE_INVALID)
                self.assertIsNone(result["acceptance_receipt"])


if __name__ == "__main__":
    unittest.main()
