#!/usr/bin/env python3
"""New adversarial input/boundary checks; prior 8-case suite is not rerun."""
import hashlib
import importlib.util
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location("boundary_probe", Path(__file__).with_name("boundary_probe.py"))
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)
source = probe.source


def classify(**updates):
    args = {
        "deadline_kind": "HARD",
        "deadline_at": 100,
        "finished_at": 99,
        "clock_trusted": True,
        "finish_verified": True,
    }
    args.update(updates)
    return source.classify_deadline(**args)


class TestTI08BoundaryReview(unittest.TestCase):
    def test_exact_source_path_is_loaded(self):
        self.assertEqual(Path(source.__file__).resolve(), Path(probe.SOURCE_PATH).resolve())

    def test_exact_source_git_blob_matches_pin(self):
        data = Path(source.__file__).read_bytes()
        blob = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
        self.assertEqual(blob, probe.SOURCE_BLOB)

    def test_truthy_clock_string_is_unknown(self):
        self.assertEqual(classify(clock_trusted="true"), source.UNKNOWN)

    def test_integer_clock_flag_is_unknown(self):
        self.assertEqual(classify(clock_trusted=1), source.UNKNOWN)

    def test_truthy_finish_string_is_unknown(self):
        self.assertEqual(classify(finish_verified="true"), source.UNKNOWN)

    def test_integer_finish_flag_is_unknown(self):
        self.assertEqual(classify(finish_verified=1), source.UNKNOWN)

    def test_integer_soft_preregistration_is_not_true(self):
        self.assertEqual(classify(deadline_kind="SOFT", deadline_at=100, finished_at=101,
                                 soft_penalty_preregistered=1), source.UNKNOWN_SOFT_POLICY)

    def test_boolean_deadline_timestamp_is_unknown(self):
        self.assertEqual(classify(deadline_at=True), source.UNKNOWN)

    def test_boolean_finish_timestamp_is_unknown(self):
        self.assertEqual(classify(finished_at=False), source.UNKNOWN)

    def test_nan_deadline_timestamp_is_unknown(self):
        self.assertEqual(classify(deadline_at=float("nan")), source.UNKNOWN)

    def test_infinite_finish_timestamp_is_unknown(self):
        self.assertEqual(classify(finished_at=float("inf")), source.UNKNOWN)

    def test_non_string_deadline_kind_is_unknown(self):
        self.assertEqual(classify(deadline_kind=[]), source.UNKNOWN)

    def test_exact_boundary_currently_passes(self):
        self.assertEqual(classify(deadline_at=100, finished_at=100), source.PASS_DEADLINE)

    def test_omitted_clock_flag_raises_call_error(self):
        with self.assertRaises(TypeError):
            source.classify_deadline("HARD", 100, 99, finish_verified=True)

    def test_omitted_finish_flag_raises_call_error(self):
        with self.assertRaises(TypeError):
            source.classify_deadline("HARD", 100, 99, clock_trusted=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
