"""Tests for v27_m02_m04_reference_deviation_byte_limit_handoff (M04, DEV).

Mission ``V27-AI-M04-M02-M04-REFERENCE-DEVIATIO-7899274f``.  Nominal, boundary
and adversarial cases for the M02 reference-deviation -> M04 bounded-reader
byte-limit handoff:

* nominal -- the M04 bounded-reader report consumes the M02 pilot reference
  candidate deviation expected rows and preserves every row digest when the
  rows stay under the configured byte limit;
* nominal -- the caller ``candidate_next/m04/bounded_reader_byte_limit_report.py``
  records ``INCOMPLETE`` status when the M02 expected rows exceed the
  configured byte limit;
* negative -- an oversized M02 deviation row is never reported as complete, its
  provenance is explicit and nothing is silently truncated;
* negative -- a missing (or malformed, or divergent) M02 expected-row digest
  fails closed with the explicit mismatch diagnostic.

Pure local fixtures, no network, no model, no file write, no skipped test.
"""
import contextlib
import copy
import io
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_m02_m04_reference_deviation_byte_limit_handoff as handoff
from v27_m02_m04_reference_deviation_byte_limit_handoff import (
    CALLER_M04,
    DETAIL_DIVERGENT,
    DETAIL_INVALID,
    DETAIL_MISSING,
    DIAGNOSTIC_DIGEST,
    DIAGNOSTIC_LIMIT,
    DIAGNOSTIC_SHAPE,
    DIAGNOSTIC_VERIFY,
    PAYLOAD_FULL,
    REASON_ROW_EXCEEDS,
    REASON_ROWS_EXCEED,
    ROW_PAYLOAD_FIELDS,
    SCHEMA,
    SOURCE_M02,
    STATUS_COMPLETE,
    STATUS_INCOMPLETE,
    build_byte_limit_handoff,
    expected_row_payload,
    expected_rows_from_deviation,
    format_handoff,
    row_encoded_bytes,
    row_digest,
    seal_expected_row,
    verify_expected_row,
    verify_handoff,
)

FIXTURE_HIGH_B = json.dumps(
    [
        {"id": "A", "autorise": True, "preuve": True, "priorite": 1, "note": "tache A"},
        {"id": "B", "autorise": True, "preuve": True, "priorite": 3, "note": "tache B"},
    ]
)
FIXTURE_HIGH_A = json.dumps(
    [
        {"id": "A", "autorise": True, "preuve": True, "priorite": 3, "note": "tache A"},
        {"id": "B", "autorise": True, "preuve": True, "priorite": 1, "note": "tache B"},
    ]
)
FIXTURE_INVALID = "[]"

OVERFLOW_REFUSAL = "M04_FILE_LIMIT_REPORT_SIZE_OVERFLOW"


def sized_row(row_id, target_bytes):
    """A sealed row whose canonical encoding is exactly ``target_bytes`` bytes."""
    base = row_encoded_bytes(seal_expected_row({"row_id": row_id, "filler": ""}))
    filler = target_bytes - base
    if filler < 0:
        raise AssertionError("target_bytes too small for row %s" % row_id)
    row = seal_expected_row({"row_id": row_id, "filler": "x" * filler})
    assert row_encoded_bytes(row) == target_bytes
    return row


class TestVersionedContractReuse(unittest.TestCase):
    """The handoff reuses the real M02 deviation and M04 bounded-reader modules."""

    def test_m02_deviation_module_is_the_real_compare_contract(self):
        module = handoff.load_m02_deviation()
        self.assertTrue(callable(module.compare))
        report = module.compare(FIXTURE_HIGH_B, "A")
        self.assertEqual(report["expected"], "B")
        self.assertEqual(report["verdict"], "BLOCK_MODEL_MISMATCH")

    def test_m04_reader_module_is_the_real_byte_limit_contract(self):
        reader = handoff.load_m04_reader()
        for name in ("check_file_limit", "diagnose_file_limit", "verify_limit_report"):
            self.assertTrue(callable(getattr(reader, name)))
        self.assertIs(reader.Refusal, handoff.Refusal)
        self.assertIs(handoff.HandoffRefusal.__mro__[1], reader.Refusal)

    def test_row_digest_is_the_versioned_sha256_of_canonical_payload(self):
        reader = handoff.load_m04_reader()
        payload = {"row_id": "row_a", "expected": "B"}
        self.assertEqual(
            row_digest(payload), reader.digest(reader.canonical(payload).encode("utf-8"))
        )

    def test_report_identity_names_the_m02_source_and_m04_caller(self):
        rows = expected_rows_from_deviation(
            [{"row_id": "row_a", "fixture": FIXTURE_HIGH_B}]
        )
        report = build_byte_limit_handoff(rows)
        self.assertEqual(report["schema"], SCHEMA)
        self.assertEqual(report["source"], SOURCE_M02)
        self.assertEqual(report["caller"], CALLER_M04)


class TestExpectedRowsFromM02Deviation(unittest.TestCase):
    """Expected rows are the M02 pilot reference candidate deviation projection."""

    def row_for(self, row_id, fixture, candidate=()):
        cases = [{"row_id": row_id, "fixture": fixture}]
        if candidate != ():
            cases[0]["candidate"] = candidate
        return expected_rows_from_deviation(cases)[0]

    def test_row_fields_mirror_the_m02_deviation_report(self):
        row = self.row_for("row_mismatch", FIXTURE_HIGH_B, "A")
        self.assertEqual(row["row_source"], SOURCE_M02)
        self.assertEqual(row["expected"], "B")
        self.assertEqual(row["proposed"], "A")
        self.assertEqual(row["candidate"], "A")
        self.assertEqual(row["deviation"], "VALUE_MISMATCH")
        self.assertEqual(row["deviation_class"], "VALUE")
        self.assertEqual(row["verdict"], "BLOCK_MODEL_MISMATCH")
        self.assertIs(row["execution_authorized"], False)
        self.assertIs(row["promotion"], False)

    def test_row_carries_exactly_the_projected_fields_plus_row_digest(self):
        row = self.row_for("row_match", FIXTURE_HIGH_B, "B")
        self.assertEqual(set(row), set(ROW_PAYLOAD_FIELDS) | {"row_digest"})
        self.assertEqual(row["proposed"], "B")
        self.assertEqual(row["deviation"], "NONE")
        self.assertEqual(row["verdict"], "MATCH_REFERENCE_ONLY")

    def test_reference_only_row_when_no_candidate_is_supplied(self):
        row = self.row_for("row_reference", FIXTURE_HIGH_B)
        self.assertIsNone(row["candidate"])
        self.assertIsNone(row["proposed"])
        self.assertEqual(row["deviation"], "NOT_APPLIED")
        self.assertEqual(row["verdict"], "REFERENCE_ONLY")

    def test_explanatory_text_is_never_a_proposed_value(self):
        row = self.row_for("row_text", FIXTURE_HIGH_B, "je prefere la tache B")
        self.assertIsNone(row["proposed"])
        self.assertEqual(row["deviation"], "EXPLANATORY_TEXT")
        self.assertEqual(row["deviation_class"], "RESPONSE_SHAPE")
        self.assertEqual(row["verdict"], "BLOCK_UNTYPED_RESPONSE")

    def test_duplicate_untyped_response_row_is_classified(self):
        row = self.row_for("row_duplicate", FIXTURE_HIGH_B, ["A", "A"])
        self.assertIsNone(row["proposed"])
        self.assertEqual(row["deviation"], "DUPLICATE")
        self.assertEqual(row["verdict"], "BLOCK_DUPLICATE_RESPONSE")

    def test_invalid_fixture_row_keeps_the_m02_invalid_diagnostic(self):
        row = self.row_for("row_invalid", FIXTURE_INVALID, "B")
        self.assertIsNone(row["expected"])
        self.assertEqual(row["deviation"], "INVALID_FIXTURE")
        self.assertEqual(row["verdict"], "BLOCK_INVALID_INPUT")

    def test_sealed_rows_verify_against_their_own_digest(self):
        rows = expected_rows_from_deviation(
            [
                {"row_id": "row_a", "fixture": FIXTURE_HIGH_B, "candidate": "B"},
                {"row_id": "row_b", "fixture": FIXTURE_HIGH_A, "candidate": "A"},
            ]
        )
        for row in rows:
            self.assertEqual(verify_expected_row(row), row["row_id"])
            self.assertEqual(row["row_digest"], row_digest(handoff.row_payload(row)))

    def test_duplicate_case_row_id_is_refused(self):
        with self.assertRaises(handoff.HandoffRefusal) as ctx:
            expected_rows_from_deviation(
                [
                    {"row_id": "row_a", "fixture": FIXTURE_HIGH_B},
                    {"row_id": "row_a", "fixture": FIXTURE_HIGH_A},
                ]
            )
        self.assertEqual(ctx.exception.diagnostic, DIAGNOSTIC_SHAPE)
        self.assertEqual(ctx.exception.detail, "DUPLICATE_ROW_ID")

    def test_malformed_case_shape_is_refused(self):
        for bad in ("rows", [42], [{"fixture": FIXTURE_HIGH_B}], [{"row_id": "row_a"}]):
            with self.assertRaises(handoff.HandoffRefusal) as ctx:
                expected_rows_from_deviation(bad)
            self.assertEqual(ctx.exception.diagnostic, DIAGNOSTIC_SHAPE)

    def test_expected_row_payload_refuses_a_non_projectable_report(self):
        with self.assertRaises(handoff.HandoffRefusal) as ctx:
            expected_row_payload("row_a", {"expected": "B"})
        self.assertEqual(ctx.exception.diagnostic, DIAGNOSTIC_SHAPE)
        self.assertEqual(ctx.exception.detail, "M02_DEVIATION_REPORT_SHAPE")

    def test_expected_row_payload_refuses_execution_authority(self):
        report = {
            "expected": "B",
            "proposed": None,
            "candidate": None,
            "deviation": "NOT_APPLIED",
            "deviation_class": "NONE",
            "verdict": "REFERENCE_ONLY",
            "execution_authorized": True,
            "promotion": False,
        }
        with self.assertRaises(handoff.HandoffRefusal) as ctx:
            expected_row_payload("row_a", report)
        self.assertEqual(ctx.exception.detail, "M02_DEVIATION_REPORT_AUTHORITY")


class TestNominalHandoffUnderLimit(unittest.TestCase):
    """Acceptance 1: under the byte limit the report consumes rows, digests kept."""

    def setUp(self):
        self.rows = expected_rows_from_deviation(
            [
                {"row_id": "row_match", "fixture": FIXTURE_HIGH_B, "candidate": "B"},
                {"row_id": "row_mismatch", "fixture": FIXTURE_HIGH_B, "candidate": "A"},
                {"row_id": "row_reference", "fixture": FIXTURE_HIGH_A},
            ]
        )
        self.report = build_byte_limit_handoff(self.rows)

    def test_acceptance_bounded_reader_report_consumes_expected_rows_and_preserves_digests(self):
        self.assertEqual(self.report["status"], STATUS_COMPLETE)
        self.assertEqual(self.report["rows_received"], len(self.rows))
        self.assertEqual(len(self.report["rows_reported"]), len(self.rows))
        self.assertEqual(self.report["rows_incomplete"], [])
        by_id = {entry["row_id"]: entry for entry in self.report["rows_reported"]}
        for row in self.rows:
            entry = by_id[row["row_id"]]
            self.assertEqual(entry["row"], row)
            self.assertEqual(entry["row_digest"], row["row_digest"])
            self.assertEqual(entry["status"], STATUS_COMPLETE)
        self.assertEqual(
            self.report["row_digests"],
            {row["row_id"]: row["row_digest"] for row in self.rows},
        )

    def test_each_reported_row_carries_a_verified_m04_bounded_reader_report(self):
        reader = handoff.load_m04_reader()
        for entry in self.report["rows_reported"]:
            bounded = entry["bounded_reader"]
            self.assertTrue(reader.verify_limit_report(bounded))
            self.assertEqual(bounded["injected_size_bytes"], entry["encoded_bytes"])
            self.assertEqual(
                bounded["applicable_limit_bytes"], self.report["byte_limit"]
            )
            self.assertEqual(
                bounded["headroom_bytes"],
                self.report["byte_limit"] - entry["encoded_bytes"],
            )

    def test_handoff_attestation_and_verification_pass(self):
        self.assertTrue(verify_handoff(self.report))
        attested = {
            key: self.report[key]
            for key in handoff.REPORT_KEYS
            if key != "handoff_sha256"
        }
        self.assertEqual(
            self.report["handoff_sha256"],
            handoff.digest(handoff.canonical(attested).encode("utf-8")),
        )

    def test_byte_accounting_is_exact_under_limit(self):
        self.assertEqual(
            self.report["bytes_received"],
            sum(row_encoded_bytes(row) for row in self.rows),
        )
        self.assertEqual(self.report["bytes_reported"], self.report["bytes_received"])
        self.assertEqual(self.report["bytes_incomplete"], 0)
        self.assertLessEqual(self.report["bytes_reported"], self.report["byte_limit"])

    def test_flags_stay_closed_and_untruncated(self):
        self.assertIs(self.report["truncated"], False)
        self.assertIs(self.report["silent_truncation"], False)
        self.assertIs(self.report["execution_authorized"], False)
        self.assertIs(self.report["promotion"], False)

    def test_format_handoff_renders_the_complete_status(self):
        line = format_handoff(self.report)
        self.assertIn("status=COMPLETE", line)
        self.assertIn("caller=" + CALLER_M04, line)
        self.assertIn("truncated=false silent_truncation=false", line)

    def test_small_rows_are_complete_against_the_largest_window_limit(self):
        report = build_byte_limit_handoff(self.rows, handoff.load_m04_reader().L06_MAX_FILE)
        self.assertEqual(report["status"], STATUS_COMPLETE)
        self.assertTrue(verify_handoff(report))

    def test_main_emits_a_complete_handoff_report(self):
        stream = io.StringIO()
        with contextlib.redirect_stdout(stream):
            code = handoff.main([])
        self.assertEqual(code, 0)
        printed = json.loads(stream.getvalue())
        self.assertEqual(printed["status"], STATUS_COMPLETE)
        self.assertTrue(verify_handoff(printed))


class TestByteLimitBoundary(unittest.TestCase):
    """Exact-fit and one-byte-over behaviour of the configured byte limit."""

    TOTAL = 530000
    FIRST = 300000
    SECOND = TOTAL - FIRST

    def rows(self):
        return [
            sized_row("row_first", self.FIRST),
            sized_row("row_second", self.SECOND),
        ]

    def test_exact_fit_at_the_configured_byte_limit_is_complete(self):
        report = build_byte_limit_handoff(self.rows(), self.TOTAL)
        self.assertEqual(report["byte_limit"], self.TOTAL)
        self.assertEqual(report["status"], STATUS_COMPLETE)
        self.assertEqual(report["bytes_reported"], self.TOTAL)
        self.assertEqual(report["bytes_incomplete"], 0)
        self.assertEqual(len(report["rows_reported"]), 2)
        self.assertTrue(verify_handoff(report))

    def test_one_byte_over_the_limit_records_incomplete_status(self):
        limit = self.TOTAL - 1
        rows = self.rows()
        report = build_byte_limit_handoff(rows, limit)
        self.assertEqual(report["status"], STATUS_INCOMPLETE)
        self.assertEqual(len(report["rows_reported"]), 1)
        self.assertEqual(report["rows_reported"][0]["row_id"], "row_first")
        entry = report["rows_incomplete"][0]
        self.assertEqual(entry["row_id"], "row_second")
        self.assertEqual(entry["status"], STATUS_INCOMPLETE)
        self.assertEqual(entry["reason"], REASON_ROWS_EXCEED)
        self.assertEqual(entry["provenance"]["bytes_over"], 1)
        self.assertIs(entry["provenance"]["bounded_reader_called"], False)
        self.assertEqual(report["bytes_reported"], self.FIRST)
        self.assertEqual(report["bytes_incomplete"], self.SECOND)
        self.assertTrue(verify_handoff(report))

    def test_row_digest_is_preserved_even_on_the_overflow_side(self):
        rows = self.rows()
        report = build_byte_limit_handoff(rows, self.TOTAL - 1)
        entry = report["rows_incomplete"][0]
        self.assertEqual(entry["row_digest"], rows[1]["row_digest"])
        self.assertEqual(report["row_digests"]["row_second"], rows[1]["row_digest"])

    def test_single_row_exactly_at_the_limit_is_reported_complete(self):
        reader = handoff.load_m04_reader()
        row = sized_row("row_exact", reader.MAX_FILE)
        report = build_byte_limit_handoff([row], reader.MAX_FILE)
        self.assertEqual(report["status"], STATUS_COMPLETE)
        self.assertEqual(report["bytes_reported"], reader.MAX_FILE)
        self.assertTrue(verify_handoff(report))

    def test_single_row_one_byte_over_the_limit_is_incomplete(self):
        reader = handoff.load_m04_reader()
        row = sized_row("row_over", reader.MAX_FILE + 1)
        report = build_byte_limit_handoff([row], reader.MAX_FILE)
        self.assertEqual(report["status"], STATUS_INCOMPLETE)
        self.assertEqual(report["rows_reported"], [])
        entry = report["rows_incomplete"][0]
        self.assertEqual(entry["reason"], REASON_ROW_EXCEEDS)
        self.assertEqual(entry["provenance"]["bytes_over"], 1)
        self.assertTrue(verify_handoff(report))

    def test_default_limit_is_the_versioned_base_per_file_limit(self):
        reader = handoff.load_m04_reader()
        rows = expected_rows_from_deviation(
            [{"row_id": "row_a", "fixture": FIXTURE_HIGH_B}]
        )
        report = build_byte_limit_handoff(rows)
        self.assertEqual(report["byte_limit"], reader.MAX_FILE)

    def test_both_window_edges_are_accepted_as_configured_limits(self):
        reader = handoff.load_m04_reader()
        rows = expected_rows_from_deviation(
            [{"row_id": "row_a", "fixture": FIXTURE_HIGH_B}]
        )
        for limit in (reader.MAX_FILE, reader.L06_MAX_FILE):
            report = build_byte_limit_handoff(rows, limit)
            self.assertEqual(report["byte_limit"], limit)
            self.assertTrue(verify_handoff(report))


class TestOversizedDeviationRowNegative(unittest.TestCase):
    """Acceptance 3: oversized row is never complete, never silently truncated."""

    MARKER = "MARKER_OVERSIZED_M02_DEVIATION_ROW"

    def oversized_row(self):
        reader = handoff.load_m04_reader()
        target = reader.MAX_FILE + 1024
        base = row_encoded_bytes(
            seal_expected_row({"row_id": "row_oversized", "note": ""})
        )
        note = self.MARKER + "z" * (target - base - len(self.MARKER))
        row = seal_expected_row({"row_id": "row_oversized", "note": note})
        assert row_encoded_bytes(row) == target
        return row

    def setUp(self):
        self.small = sized_row("row_small", 512)
        self.over = self.oversized_row()
        self.report = build_byte_limit_handoff([self.small, self.over])
        self.entry = self.report["rows_incomplete"][0]

    def test_acceptance_oversized_row_is_not_complete_with_incomplete_provenance(self):
        reported_ids = [entry["row_id"] for entry in self.report["rows_reported"]]
        self.assertNotIn("row_oversized", reported_ids)
        self.assertEqual(self.entry["status"], STATUS_INCOMPLETE)
        self.assertEqual(self.entry["reason"], REASON_ROW_EXCEEDS)
        self.assertEqual(self.report["status"], STATUS_INCOMPLETE)
        provenance = self.entry["provenance"]
        self.assertEqual(provenance["reported_complete"], False)
        self.assertEqual(provenance["payload"], PAYLOAD_FULL)
        self.assertEqual(provenance["row_source"], SOURCE_M02)
        self.assertEqual(provenance["caller"], CALLER_M04)
        self.assertIs(provenance["bounded_reader_called"], True)
        self.assertEqual(provenance["bounded_reader_refusal"], OVERFLOW_REFUSAL)
        self.assertIs(provenance["row_digest_preserved"], True)
        self.assertEqual(
            provenance["bytes_over"],
            row_encoded_bytes(self.over) - self.report["byte_limit"],
        )

    def test_acceptance_no_silent_truncation_payload_is_carried_whole(self):
        self.assertIs(self.report["truncated"], False)
        self.assertIs(self.report["silent_truncation"], False)
        self.assertIs(self.entry["truncated"], False)
        self.assertEqual(self.entry["row"], self.over)
        self.assertEqual(len(self.entry["row"]["note"]), len(self.over["note"]))
        serialized = handoff.canonical(self.report)
        self.assertIn(self.MARKER, serialized)
        self.assertEqual(self.entry["encoded_bytes"], row_encoded_bytes(self.over))

    def test_oversized_row_is_accounted_for_exactly_once(self):
        self.assertEqual(self.report["rows_received"], 2)
        self.assertEqual(len(self.report["rows_reported"]), 1)
        self.assertEqual(len(self.report["rows_incomplete"]), 1)
        ids = [entry["row_id"] for entry in self.report["rows_reported"]] + [
            entry["row_id"] for entry in self.report["rows_incomplete"]
        ]
        self.assertEqual(sorted(ids), ["row_oversized", "row_small"])
        self.assertTrue(verify_handoff(self.report))

    def test_smaller_rows_stay_complete_while_the_oversized_row_is_incomplete(self):
        entry = self.report["rows_reported"][0]
        self.assertEqual(entry["row_id"], "row_small")
        self.assertEqual(entry["status"], STATUS_COMPLETE)
        self.assertEqual(
            self.report["bytes_reported"], row_encoded_bytes(self.small)
        )
        line = format_handoff(self.report)
        self.assertIn("status=INCOMPLETE", line)

    def test_oversized_row_alone_is_still_not_reported_complete(self):
        report = build_byte_limit_handoff([self.over])
        self.assertEqual(report["status"], STATUS_INCOMPLETE)
        self.assertEqual(report["rows_reported"], [])
        self.assertEqual(report["rows_incomplete"][0]["row_id"], "row_oversized")
        self.assertEqual(report["rows_incomplete"][0]["status"], STATUS_INCOMPLETE)
        self.assertTrue(verify_handoff(report))


class TestMissingExpectedRowDigestNegative(unittest.TestCase):
    """Acceptance 4: a missing expected-row digest fails closed with a mismatch."""

    def sealed(self, row_id="row_a"):
        return seal_expected_row({"row_id": row_id, "expected": "B"})

    def assert_mismatch(self, row, detail):
        with self.assertRaises(handoff.HandoffRefusal) as ctx:
            build_byte_limit_handoff([row])
        self.assertEqual(ctx.exception.diagnostic, DIAGNOSTIC_DIGEST)
        self.assertEqual(ctx.exception.detail, detail)
        self.assertIn(DIAGNOSTIC_DIGEST, str(ctx.exception))
        self.assertIn("MISMATCH", str(ctx.exception))
        with self.assertRaises(handoff.HandoffRefusal):
            verify_expected_row(row)

    def test_acceptance_missing_row_digest_key_fails_closed_with_mismatch(self):
        row = self.sealed()
        del row["row_digest"]
        self.assert_mismatch(row, DETAIL_MISSING)

    def test_acceptance_none_row_digest_fails_closed_with_mismatch(self):
        row = dict(self.sealed(), row_digest=None)
        self.assert_mismatch(row, DETAIL_MISSING)

    def test_acceptance_empty_row_digest_fails_closed_with_mismatch(self):
        row = dict(self.sealed(), row_digest="")
        self.assert_mismatch(row, DETAIL_MISSING)

    def test_divergent_row_digest_fails_closed_with_expected_and_observed(self):
        row = dict(self.sealed(), row_digest="0" * 64)
        with self.assertRaises(handoff.HandoffRefusal) as ctx:
            build_byte_limit_handoff([row])
        self.assertEqual(ctx.exception.diagnostic, DIAGNOSTIC_DIGEST)
        self.assertEqual(ctx.exception.detail, DETAIL_DIVERGENT)
        self.assertIn("expected", ctx.exception.context)
        self.assertIn("observed", ctx.exception.context)
        self.assertNotEqual(
            ctx.exception.context["expected"], ctx.exception.context["observed"]
        )

    def test_malformed_row_digest_variants_fail_closed_with_mismatch(self):
        for bad in ("abc", "A" * 64, "0" * 63, "0" * 65, "g" * 64, 123, True, []):
            with self.subTest(bad=repr(bad)):
                row = dict(self.sealed(), row_digest=bad)
                with self.assertRaises(handoff.HandoffRefusal) as ctx:
                    build_byte_limit_handoff([row])
                self.assertEqual(ctx.exception.diagnostic, DIAGNOSTIC_DIGEST)
                self.assertEqual(ctx.exception.detail, DETAIL_INVALID)

    def test_tampered_payload_fails_closed_as_a_digest_mismatch(self):
        row = self.sealed()
        row["expected"] = "A"
        self.assert_mismatch(row, DETAIL_DIVERGENT)

    def test_one_missing_digest_fails_the_whole_handoff_before_any_report(self):
        good_a = self.sealed("row_a")
        bad = {"row_id": "row_b", "expected": "B"}
        good_b = self.sealed("row_c")
        with self.assertRaises(handoff.HandoffRefusal) as ctx:
            build_byte_limit_handoff([good_a, bad, good_b])
        self.assertEqual(ctx.exception.diagnostic, DIAGNOSTIC_DIGEST)
        self.assertEqual(ctx.exception.context["row_id"], "row_b")
        # Fail closed: nothing is reported, complete or incomplete.
        self.assertEqual(ctx.exception.context.get("expected"), None)

    def test_missing_digest_fails_closed_even_for_an_oversized_row(self):
        row = dict(self.oversized(), row_digest=None)
        self.assert_mismatch(row, DETAIL_MISSING)

    def oversized(self):
        reader = handoff.load_m04_reader()
        return sized_row("row_big", reader.MAX_FILE + 1)


class TestAdversarialShapesAndTamper(unittest.TestCase):
    """Invalid shapes, invalid limits and tampered reports all fail closed."""

    def rows(self):
        return expected_rows_from_deviation(
            [
                {"row_id": "row_a", "fixture": FIXTURE_HIGH_B, "candidate": "B"},
                {"row_id": "row_b", "fixture": FIXTURE_HIGH_A, "candidate": "A"},
            ]
        )

    def test_invalid_row_sequences_are_refused(self):
        for bad in ("rows", {"row_id": "row_a"}, 42, None):
            with self.subTest(bad=repr(bad)):
                with self.assertRaises(handoff.HandoffRefusal) as ctx:
                    build_byte_limit_handoff(bad, handoff.load_m04_reader().MAX_FILE)
                self.assertEqual(ctx.exception.diagnostic, DIAGNOSTIC_SHAPE)

    def test_empty_row_sequence_is_refused(self):
        with self.assertRaises(handoff.HandoffRefusal) as ctx:
            build_byte_limit_handoff([])
        self.assertEqual(ctx.exception.diagnostic, DIAGNOSTIC_SHAPE)
        self.assertEqual(ctx.exception.detail, "EXPECTED_ROWS_EMPTY")

    def test_non_mapping_row_is_refused(self):
        for bad in (42, "row", ["row_a"], None):
            with self.subTest(bad=repr(bad)):
                with self.assertRaises(handoff.HandoffRefusal) as ctx:
                    build_byte_limit_handoff([bad])
                self.assertEqual(ctx.exception.diagnostic, DIAGNOSTIC_SHAPE)

    def test_invalid_row_ids_are_refused(self):
        for bad in ("", " padded", "padded ", "a\nb", 5, None, "x" * 129):
            with self.subTest(bad=repr(bad)):
                row = seal_expected_row({"row_id": "row_placeholder", "n": 1})
                row = dict(row, row_id=bad)
                row["row_digest"] = row_digest(
                    {k: v for k, v in row.items() if k != "row_digest"}
                )
                with self.assertRaises(handoff.HandoffRefusal) as ctx:
                    build_byte_limit_handoff([row])
                self.assertEqual(ctx.exception.diagnostic, DIAGNOSTIC_SHAPE)
                self.assertEqual(ctx.exception.detail, "ROW_ID_INVALID")

    def test_duplicate_row_ids_are_refused(self):
        rows = [self.sealed_row("row_a"), self.sealed_row("row_a")]
        with self.assertRaises(handoff.HandoffRefusal) as ctx:
            build_byte_limit_handoff(rows)
        self.assertEqual(ctx.exception.detail, "DUPLICATE_ROW_ID")

    def sealed_row(self, row_id):
        return seal_expected_row({"row_id": row_id, "expected": "B"})

    def test_configured_byte_limit_outside_the_window_is_refused(self):
        reader = handoff.load_m04_reader()
        rows = self.rows()
        for bad in (
            reader.MAX_FILE - 1,
            reader.L06_MAX_FILE + 1,
            0,
            -1,
            True,
            False,
            "524288",
            524288.0,
            [],
        ):
            with self.subTest(bad=repr(bad)):
                with self.assertRaises(handoff.HandoffRefusal) as ctx:
                    build_byte_limit_handoff(rows, bad)
                self.assertEqual(ctx.exception.diagnostic, DIAGNOSTIC_LIMIT)

    def test_already_sealed_payload_is_refused(self):
        row = self.sealed_row("row_a")
        with self.assertRaises(handoff.HandoffRefusal) as ctx:
            seal_expected_row(row)
        self.assertEqual(ctx.exception.detail, "ROW_PAYLOAD_ALREADY_SEALED")

    def test_tampered_status_is_refused(self):
        report = copy.deepcopy(self.complete_report())
        report["status"] = STATUS_INCOMPLETE
        self.assert_verify_refused(report)

    def test_tampered_row_digest_is_refused(self):
        report = copy.deepcopy(self.complete_report())
        report["rows_reported"][0]["row_digest"] = "f" * 64
        self.assert_verify_refused(report)

    def test_tampered_row_payload_is_refused(self):
        report = copy.deepcopy(self.complete_report())
        report["rows_reported"][0]["row"]["expected"] = "PARK"
        self.assert_verify_refused(report, DIAGNOSTIC_DIGEST)

    def test_tampered_byte_accounting_is_refused(self):
        report = copy.deepcopy(self.complete_report())
        report["bytes_reported"] = report["bytes_reported"] - 1
        self.assert_verify_refused(report)

    def test_claimed_truncation_flags_are_refused(self):
        for flag in ("truncated", "silent_truncation"):
            with self.subTest(flag=flag):
                report = copy.deepcopy(self.complete_report())
                report[flag] = True
                self.assert_verify_refused(report)

    def test_tampered_attestation_is_refused(self):
        report = copy.deepcopy(self.complete_report())
        report["handoff_sha256"] = "e" * 64
        self.assert_verify_refused(report)

    def test_extra_report_key_is_refused(self):
        report = copy.deepcopy(self.complete_report())
        report["extra"] = 1
        self.assert_verify_refused(report)

    def test_report_shape_outside_a_mapping_is_refused(self):
        for bad in (None, "report", 42, []):
            with self.subTest(bad=repr(bad)):
                self.assert_verify_refused(bad)

    def complete_report(self):
        return json.loads(json.dumps(build_byte_limit_handoff(self.rows())))

    def assert_verify_refused(self, report, diagnostic=DIAGNOSTIC_VERIFY):
        with self.assertRaises(handoff.HandoffRefusal) as ctx:
            verify_handoff(report)
        self.assertEqual(ctx.exception.diagnostic, diagnostic)


if __name__ == "__main__":
    unittest.main()
