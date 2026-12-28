import os
import sys
import pathlib
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from v27_m04_m06_file_accept_zero_byte_receipt_gate import (
    accept_zero_byte_file, emit_receipt, readback_zero_byte_receipt,
    reset_journal, run_journey, GateError, EMPTY_SHA256, _JOURNAL,
)


class TestAcceptZeroByte(unittest.TestCase):
    def test_nominal_accept(self):
        with tempfile.NamedTemporaryFile(suffix=".bin", delete=False) as f:
            path = f.name
        try:
            r = accept_zero_byte_file(path, declared_length=0)
            self.assertEqual(r["payload_digest"], EMPTY_SHA256)
            self.assertEqual(r["payload_size"], 0)
            self.assertEqual(r["event"], "accept")
            self.assertEqual(r["schema"], "v27_zero_byte_receipt")
        finally:
            os.unlink(path)

    def test_non_empty_declared_length_rejected(self):
        with tempfile.NamedTemporaryFile(suffix=".bin", delete=False) as f:
            path = f.name
        try:
            with self.assertRaises(GateError) as ctx:
                accept_zero_byte_file(path, declared_length=5)
            self.assertEqual(ctx.exception.code, "DECLARED_LENGTH_MISMATCH")
        finally:
            os.unlink(path)

    def test_negative_declared_length_rejected(self):
        with tempfile.NamedTemporaryFile(suffix=".bin", delete=False) as f:
            path = f.name
        try:
            with self.assertRaises(GateError) as ctx:
                accept_zero_byte_file(path, declared_length=-1)
            self.assertEqual(ctx.exception.code, "DECLARED_LENGTH_INVALID")
        finally:
            os.unlink(path)

    def test_non_zero_file_rejected(self):
        with tempfile.NamedTemporaryFile(suffix=".bin", delete=False) as f:
            f.write(b"x")
            path = f.name
        try:
            with self.assertRaises(GateError) as ctx:
                accept_zero_byte_file(path, declared_length=0)
            self.assertEqual(ctx.exception.code, "FILE_NOT_EMPTY")
        finally:
            os.unlink(path)

    def test_missing_file_rejected(self):
        with self.assertRaises(GateError) as ctx:
            accept_zero_byte_file("/nonexistent_xyz.bin", declared_length=0)
        self.assertEqual(ctx.exception.code, "FILE_NOT_FOUND")


class TestEmitReceipt(unittest.TestCase):
    def test_emit_and_journal_count(self):
        reset_journal()
        with tempfile.NamedTemporaryFile(suffix=".bin", delete=False) as f:
            path = f.name
        try:
            r = accept_zero_byte_file(path, declared_length=0)
            emit_receipt(r)
            self.assertEqual(len(_JOURNAL), 1)
            self.assertEqual(_JOURNAL[0]["payload_digest"], EMPTY_SHA256)
        finally:
            os.unlink(path)
        reset_journal()


class TestReadback(unittest.TestCase):
    def test_positive_readback(self):
        with tempfile.NamedTemporaryFile(suffix=".bin", delete=False) as f:
            path = f.name
        try:
            r = accept_zero_byte_file(path, declared_length=0)
            rb = readback_zero_byte_receipt(r)
            self.assertTrue(rb["positive"])
            self.assertTrue(rb["digest_match"])
            self.assertEqual(rb["payload_digest"], EMPTY_SHA256)
        finally:
            os.unlink(path)

    def test_readback_none_returns_missing(self):
        rb = readback_zero_byte_receipt(None)
        self.assertFalse(rb["positive"])
        self.assertEqual(rb["reason"], "RECEIPT_MISSING")

    def test_readback_absent_digest(self):
        rb = readback_zero_byte_receipt(
            {"schema": "v27_zero_byte_receipt", "event": "accept",
             "declared_length": 0, "payload_size": 0})
        self.assertFalse(rb["positive"])
        self.assertEqual(rb["reason"], "DIGEST_MISSING")

    def test_readback_wrong_digest(self):
        r = {"schema": "v27_zero_byte_receipt", "event": "accept",
             "declared_length": 0, "payload_size": 0, "payload_digest": "a" * 64}
        rb = readback_zero_byte_receipt(r)
        self.assertFalse(rb["positive"])
        self.assertEqual(rb["reason"], "DIGEST_MISMATCH")

    def test_readback_absent_receipt_no_synthesize(self):
        rb = readback_zero_byte_receipt(None)
        self.assertFalse(rb["positive"])
        self.assertNotIn("payload_digest", rb)


class TestJourney(unittest.TestCase):
    def test_full_journey_single_receipt(self):
        reset_journal()
        with tempfile.NamedTemporaryFile(suffix=".bin", delete=False) as f:
            path = f.name
        try:
            events = run_journey(path)
            self.assertEqual(len(events), 2)
            self.assertEqual(events[0]["payload_digest"], events[1]["payload_digest"])
            self.assertEqual(len(_JOURNAL), 1)
        finally:
            os.unlink(path)
        reset_journal()


if __name__ == "__main__":
    unittest.main()
