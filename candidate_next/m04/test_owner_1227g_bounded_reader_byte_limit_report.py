"""Positive and negative tests for the per-file byte-limit report candidate."""
import pathlib
import sys
import unittest
from unittest.mock import patch

_HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))
sys.path.insert(0, str(_HERE.parents[1]))

import jarvis.authorized_document_reader as reader
from jarvis.authorized_document_reader import L06_MAX_FILE, MAX_FILE
from jarvis.core import Refusal

import owner_1227g_bounded_reader_byte_limit_report as report_mod
from owner_1227g_bounded_reader_byte_limit_report import (
    BATCH_SCHEMA,
    NO_MEASUREMENT,
    REPORT_SCHEMA,
    diagnose_file_limit,
    diagnose_files,
    format_limit_report,
    verify_file_batch,
    verify_limit_report,
)


class TestVersionedContractReuse(unittest.TestCase):
    def test_reuses_versioned_check_file_limit_identity(self):
        self.assertIs(report_mod.check_file_limit, reader.check_file_limit)
        self.assertEqual(reader.check_file_limit(MAX_FILE), MAX_FILE)
        self.assertEqual(reader.check_file_limit(L06_MAX_FILE), L06_MAX_FILE)

    def test_limit_outside_versioned_window_refused_by_contract(self):
        for bad_limit in (MAX_FILE - 1, L06_MAX_FILE + 1, True, None, "524288", 524288.0, []):
            with self.assertRaises(Refusal):
                diagnose_file_limit(MAX_FILE, bad_limit)

    def test_refusal_type_is_the_versioned_one(self):
        with self.assertRaises(Refusal) as ctx:
            diagnose_file_limit(True)
        self.assertIsInstance(ctx.exception, Refusal)
        self.assertIn("M04_FILE_LIMIT_REPORT_SIZE_BOOL", str(ctx.exception))


class TestPositiveDiagnostics(unittest.TestCase):
    def test_nominal_report_displays_size_limit_and_absent_measure(self):
        report = diagnose_file_limit(1024)
        self.assertEqual(report["schema"], REPORT_SCHEMA)
        self.assertEqual(report["injected_size_bytes"], 1024)
        self.assertEqual(report["applicable_limit_bytes"], MAX_FILE)
        self.assertEqual(report["limit_window_bytes"], {"floor": MAX_FILE, "ceiling": L06_MAX_FILE})
        self.assertEqual(report["size_measurement"], NO_MEASUREMENT)
        self.assertIs(report["file_read"], False)
        self.assertEqual(report["headroom_bytes"], MAX_FILE - 1024)
        self.assertTrue(verify_limit_report(report))

    def test_zero_is_a_valid_injected_size_not_an_absence(self):
        report = diagnose_file_limit(0)
        self.assertEqual(report["injected_size_bytes"], 0)
        self.assertEqual(report["headroom_bytes"], MAX_FILE)
        self.assertTrue(verify_limit_report(report))

    def test_size_equal_to_applicable_limit_accepted(self):
        self.assertEqual(
            diagnose_file_limit(MAX_FILE, MAX_FILE)["injected_size_bytes"], MAX_FILE
        )
        self.assertEqual(
            diagnose_file_limit(L06_MAX_FILE, L06_MAX_FILE)["injected_size_bytes"],
            L06_MAX_FILE,
        )

    def test_applicable_limit_changes_the_verdict_for_one_size(self):
        # Same injected size: passes under the L06 opt-in limit, refused under the base limit.
        accepted = diagnose_file_limit(600000, L06_MAX_FILE)
        self.assertEqual(accepted["applicable_limit_bytes"], L06_MAX_FILE)
        with self.assertRaises(Refusal) as ctx:
            diagnose_file_limit(600000, MAX_FILE)
        self.assertIn("SIZE_OVERFLOW", str(ctx.exception))

    def test_format_line_contains_size_limit_and_absent_measure(self):
        line = format_limit_report(diagnose_file_limit(4096))
        self.assertIn("injected_size_bytes=4096", line)
        self.assertIn("applicable_limit_bytes=%d" % MAX_FILE, line)
        self.assertIn("size_measurement=" + NO_MEASUREMENT, line)
        self.assertIn("file_read=false", line)

    def test_per_file_batch_reports_each_file_under_one_limit(self):
        batch = diagnose_files({"docs/a.txt": 0, "docs/b.txt": MAX_FILE})
        self.assertEqual(batch["schema"], BATCH_SCHEMA)
        self.assertEqual(batch["applicable_limit_bytes"], MAX_FILE)
        self.assertEqual(set(batch["files"]), {"docs/a.txt", "docs/b.txt"})
        self.assertEqual(batch["files"]["docs/a.txt"]["injected_size_bytes"], 0)
        self.assertEqual(batch["files"]["docs/b.txt"]["injected_size_bytes"], MAX_FILE)
        self.assertTrue(verify_file_batch(batch))


class TestNegativeDiagnostics(unittest.TestCase):
    def test_boolean_size_refused(self):
        for bad in (True, False):
            with self.assertRaises(Refusal) as ctx:
                diagnose_file_limit(bad)
            self.assertIn("SIZE_BOOL", str(ctx.exception))

    def test_absence_of_size_refused_and_never_coerced_to_zero(self):
        for absent in (None, [], {}, "524288", 524288.0, float("nan")):
            with self.assertRaises(Refusal) as ctx:
                diagnose_file_limit(absent)
            self.assertIn("SIZE_ABSENT_OR_NON_INT", str(ctx.exception))
        # Absence by omission is refused too, and zero stays a distinct valid value.
        with self.assertRaises(TypeError):
            diagnose_file_limit()
        self.assertEqual(diagnose_file_limit(0)["injected_size_bytes"], 0)

    def test_false_is_not_the_same_as_an_absent_size(self):
        with self.assertRaises(Refusal) as ctx_false:
            diagnose_file_limit(False)
        with self.assertRaises(Refusal) as ctx_absent:
            diagnose_file_limit(None)
        self.assertIn("SIZE_BOOL", str(ctx_false.exception))
        self.assertIn("SIZE_ABSENT_OR_NON_INT", str(ctx_absent.exception))

    def test_negative_size_refused(self):
        for bad in (-1, -MAX_FILE, -(L06_MAX_FILE + 1), -2**63):
            with self.assertRaises(Refusal) as ctx:
                diagnose_file_limit(bad)
            self.assertIn("SIZE_NEGATIVE", str(ctx.exception))

    def test_overflow_beyond_applicable_limit_refused(self):
        cases = [
            (MAX_FILE + 1, MAX_FILE),
            (10**12, MAX_FILE),
            (L06_MAX_FILE + 1, L06_MAX_FILE),
        ]
        for size, limit in cases:
            with self.assertRaises(Refusal) as ctx:
                diagnose_file_limit(size, limit)
            self.assertIn("SIZE_OVERFLOW", str(ctx.exception))

    def test_batch_refused_on_first_invalid_member(self):
        with self.assertRaises(Refusal) as ctx:
            diagnose_files({"docs/a.txt": 0, "docs/b.txt": True})
        self.assertIn("SIZE_BOOL", str(ctx.exception))
        with self.assertRaises(Refusal) as ctx:
            diagnose_files({"docs/a.txt": -1})
        self.assertIn("SIZE_NEGATIVE", str(ctx.exception))

    def test_batch_shape_and_names_validated_with_versioned_path_ok(self):
        for bad in ({}, [], "docs/a.txt", {None: 1}, {"": 1}):
            with self.assertRaises(Refusal):
                diagnose_files(bad)
        with self.assertRaises(Refusal) as ctx:
            diagnose_files({"../escape.txt": 1})
        self.assertIn("BATCH_FILE_NAME", str(ctx.exception))
        with self.assertRaises(Refusal):
            diagnose_files({"/absolute.txt": 1})

    def test_tampered_report_refused(self):
        report = diagnose_file_limit(1024)
        broken_headroom = dict(report, headroom_bytes=report["headroom_bytes"] + 1)
        with self.assertRaises(Refusal) as ctx:
            verify_limit_report(broken_headroom)
        self.assertIn("REPORT_HEADROOM", str(ctx.exception))

        consistent_drift = dict(
            report,
            injected_size_bytes=report["injected_size_bytes"] - 1,
            headroom_bytes=report["headroom_bytes"] + 1,
        )
        with self.assertRaises(Refusal) as ctx:
            verify_limit_report(consistent_drift)
        self.assertIn("REPORT_ATTESTATION", str(ctx.exception))

        forged_measure = dict(report, size_measurement="MEASURED")
        with self.assertRaises(Refusal) as ctx:
            verify_limit_report(forged_measure)
        self.assertIn("REPORT_MEASUREMENT", str(ctx.exception))

        forged_read = dict(report, file_read=True)
        with self.assertRaises(Refusal):
            verify_limit_report(forged_read)

        forged_schema = dict(report, schema="JARVIS-M04-FILE-LIMIT-DIAGNOSTIC/9")
        with self.assertRaises(Refusal) as ctx:
            verify_limit_report(forged_schema)
        self.assertIn("REPORT_SCHEMA", str(ctx.exception))

        del report["headroom_bytes"]
        with self.assertRaises(Refusal) as ctx:
            verify_limit_report(report)
        self.assertIn("REPORT_SHAPE", str(ctx.exception))

    def test_tampered_batch_refused(self):
        batch = diagnose_files({"docs/a.txt": 1024})
        nested = dict(batch["files"]["docs/a.txt"], injected_size_bytes=2048)
        poisoned = dict(
            batch, files={"docs/a.txt": nested}
        )
        with self.assertRaises(Refusal):
            verify_file_batch(poisoned)
        missing = {key: batch[key] for key in batch if key != "batch_sha256"}
        with self.assertRaises(Refusal) as ctx:
            verify_file_batch(missing)
        self.assertIn("BATCH_REPORT_SHAPE", str(ctx.exception))


class TestNoFileMeasurement(unittest.TestCase):
    def test_diagnostic_path_never_opens_or_reads_a_file(self):
        def boom(*args, **kwargs):
            raise AssertionError("file access attempted by the diagnostic")

        with patch("builtins.open", side_effect=boom), \
                patch("io.open", side_effect=boom), \
                patch("pathlib.Path.open", side_effect=boom), \
                patch("pathlib.Path.read_bytes", side_effect=boom), \
                patch("pathlib.Path.read_text", side_effect=boom):
            line = format_limit_report(diagnose_file_limit(1024))
            batch = diagnose_files({"docs/a.txt": 0, "docs/b.txt": MAX_FILE})
            self.assertTrue(verify_file_batch(batch))
        self.assertIn("file_read=false", line)
        self.assertIs(report_mod.NO_MEASUREMENT, NO_MEASUREMENT)
        self.assertEqual(report_mod.NO_MEASUREMENT, "NOT_PERFORMED")

    def test_module_source_contains_no_file_reading_calls(self):
        source = _HERE / "owner_1227g_bounded_reader_byte_limit_report.py"
        text = source.read_text(encoding="utf-8")
        for forbidden in ("open(", "read_bytes(", "read_text(", "os.stat", ".stat("):
            self.assertNotIn(forbidden, text)


if __name__ == "__main__":
    unittest.main()
