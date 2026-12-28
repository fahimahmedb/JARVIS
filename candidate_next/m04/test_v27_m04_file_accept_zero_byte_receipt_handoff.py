import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_m04_file_accept_zero_byte_receipt_handoff import (
    ACCEPTED_MESSAGE,
    MISSING_DIGEST_REFUSAL,
    ZERO_BYTE_REFUSAL,
    FileAcceptanceJourney,
    Upload,
    accept_file,
)


class ZeroByteAcceptanceTests(unittest.TestCase):
    def test_zero_byte_upload_is_refused_before_provider(self):
        calls = []

        def provider(upload):
            calls.append(upload.filename)
            return "sha256:abc"

        outcome = accept_file(Upload("empty.bin", 0), provider)
        self.assertFalse(outcome.accepted)
        self.assertFalse(outcome.handoff_emitted)
        self.assertIsNone(outcome.digest)
        self.assertEqual(outcome.message, ZERO_BYTE_REFUSAL)
        self.assertEqual(calls, [])

    def test_zero_byte_refusal_then_non_zero_reaches_handoff(self):
        calls = []

        def provider(upload):
            calls.append(upload.filename)
            return "sha256:real"

        journey = FileAcceptanceJourney(provider)
        refused = journey.accept(Upload("empty.bin", 0))
        accepted = journey.accept(Upload("data.bin", 12))
        self.assertEqual(refused.message, ZERO_BYTE_REFUSAL)
        self.assertFalse(refused.accepted)
        self.assertEqual(accepted.message, ACCEPTED_MESSAGE)
        self.assertTrue(accepted.accepted)
        self.assertTrue(accepted.handoff_emitted)
        self.assertEqual(accepted.digest, "sha256:real")
        self.assertEqual(calls, ["data.bin"])
        self.assertEqual(journey.refusals, [refused])
        self.assertEqual(journey.handoffs, [accepted])

    def test_zero_byte_guard_precedes_missing_digest_validation(self):
        outcome = accept_file(Upload("empty.bin", 0), None)
        self.assertFalse(outcome.accepted)
        self.assertFalse(outcome.handoff_emitted)
        self.assertEqual(outcome.message, ZERO_BYTE_REFUSAL)

    def test_one_byte_boundary_is_not_blocked(self):
        outcome = accept_file(Upload("one.bin", 1), lambda upload: "d1")
        self.assertTrue(outcome.accepted)
        self.assertTrue(outcome.handoff_emitted)
        self.assertEqual(outcome.digest, "d1")

    def test_non_zero_upload_is_not_blocked(self):
        outcome = accept_file(Upload("big.bin", 4096), lambda upload: "sha256:ok")
        self.assertTrue(outcome.accepted)
        self.assertTrue(outcome.handoff_emitted)
        self.assertEqual(outcome.digest, "sha256:ok")


class DigestFailClosedTests(unittest.TestCase):
    def test_missing_digest_fails_closed(self):
        outcome = accept_file(Upload("data.bin", 4), None)
        self.assertFalse(outcome.accepted)
        self.assertFalse(outcome.handoff_emitted)
        self.assertIsNone(outcome.digest)
        self.assertEqual(outcome.message, MISSING_DIGEST_REFUSAL)

    def test_empty_and_whitespace_digests_fail_closed(self):
        for value in (None, "", "   ", 0):
            with self.subTest(value=value):
                outcome = accept_file(Upload("data.bin", 4), lambda upload, v=value: v)
                self.assertFalse(outcome.accepted)
                self.assertFalse(outcome.handoff_emitted)
                self.assertIsNone(outcome.digest)
                self.assertEqual(outcome.message, MISSING_DIGEST_REFUSAL)

    def test_missing_digest_is_recorded_as_refusal_not_handoff(self):
        journey = FileAcceptanceJourney(lambda upload: "")
        outcome = journey.accept(Upload("data.bin", 4))
        self.assertFalse(outcome.accepted)
        self.assertEqual(journey.refusals, [outcome])
        self.assertEqual(journey.handoffs, [])

    def test_digest_is_stripped_before_handoff(self):
        outcome = accept_file(Upload("data.bin", 4), lambda upload: "  digest-1  ")
        self.assertTrue(outcome.accepted)
        self.assertEqual(outcome.digest, "digest-1")

    def test_negative_size_is_rejected(self):
        with self.assertRaises(ValueError):
            accept_file(Upload("bad.bin", -1), lambda upload: "d")

    def test_invalid_types_are_rejected(self):
        with self.assertRaises(TypeError):
            accept_file("not-an-upload", lambda upload: "d")
        with self.assertRaises(TypeError):
            accept_file(Upload("bad.bin", True), lambda upload: "d")


if __name__ == "__main__":
    unittest.main()
