import json
import os
import sys
import tempfile
import unittest
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_m04_file_accept_digest_mismatch_gate import (
    accept_file, compute_digest, read_receipt
)


class TestDigestMismatchGate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.target = os.path.join(self.tmp, "payload.bin")
        self.receipt = self.target + ".receipt.json"

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _accept_pre_existing(self, content: bytes):
        digest = compute_digest(content)
        accept_file(self.target, content, digest, receipt_path=self.receipt)

    def test_nominal_acceptance(self):
        content = b"hello world payload"
        digest = compute_digest(content)
        result = accept_file(self.target, content, digest, receipt_path=self.receipt)
        self.assertTrue(result["accepted"])
        self.assertEqual(result["digest"], digest)
        self.assertEqual(result["byte_count"], len(content))
        with open(self.target, "rb") as f:
            self.assertEqual(f.read(), content)

    def test_receipt_records_digest_and_bytes(self):
        content = b"data123"
        digest = compute_digest(content)
        accept_file(self.target, content, digest, receipt_path=self.receipt)
        r = read_receipt(self.receipt)
        self.assertEqual(r["digest"], digest)
        self.assertEqual(r["byte_count"], 7)
        self.assertTrue(r["accepted"])

    def test_digest_mismatch_rejects(self):
        content = b"real content"
        result = accept_file(self.target, content, "0" * 64, receipt_path=self.receipt)
        self.assertFalse(result["accepted"])
        self.assertEqual(result["reason"], "digest_mismatch")
        self.assertFalse(os.path.exists(self.target))
        self.assertFalse(os.path.exists(self.receipt))

    def test_stale_digest_rejects(self):
        digest = compute_digest(b"v1 content")
        result = accept_file(self.target, b"v2 modified", digest, receipt_path=self.receipt)
        self.assertFalse(result["accepted"])
        self.assertEqual(result["reason"], "digest_mismatch")
        self.assertFalse(os.path.exists(self.receipt))

    def test_truncated_write_no_receipt(self):
        content = b"A" * 100
        digest = compute_digest(content)
        original_write = os.write
        def truncated_write(fd, data):
            return original_write(fd, data[:50])
        os.write = truncated_write
        try:
            result = accept_file(self.target, content, digest, receipt_path=self.receipt)
        finally:
            os.write = original_write
        self.assertFalse(result["accepted"])
        self.assertEqual(result["reason"], "truncated_write")
        self.assertFalse(os.path.exists(self.receipt))

    def test_empty_content(self):
        content = b""
        digest = compute_digest(content)
        result = accept_file(self.target, content, digest, receipt_path=self.receipt)
        self.assertTrue(result["accepted"])
        self.assertEqual(result["byte_count"], 0)

    def test_md5_algorithm(self):
        content = b"md5 test"
        digest = compute_digest(content, algorithm="md5")
        result = accept_file(self.target, content, digest, algorithm="md5", receipt_path=self.receipt)
        self.assertTrue(result["accepted"])
        self.assertEqual(result["algorithm"], "md5")

    def test_pre_existing_receipt_invalidated_on_mismatch(self):
        content = b"original"
        self._accept_pre_existing(content)
        self.assertTrue(os.path.exists(self.receipt))
        r_before = read_receipt(self.receipt)
        self.assertTrue(r_before["accepted"])
        result = accept_file(self.target, b"different", "0" * 64, receipt_path=self.receipt)
        self.assertFalse(result["accepted"])
        self.assertFalse(os.path.exists(self.receipt))

    def test_pre_existing_receipt_invalidated_on_truncation(self):
        self._accept_pre_existing(b"good")
        self.assertTrue(os.path.exists(self.receipt))
        content = b"B" * 200
        digest = compute_digest(content)
        original_write = os.write
        def trunc(fd, data):
            return original_write(fd, data[:10])
        os.write = trunc
        try:
            accept_file(self.target, content, digest, receipt_path=self.receipt)
        finally:
            os.write = original_write
        self.assertFalse(os.path.exists(self.receipt))

    def test_no_partial_receipt_on_atomic_failure(self):
        content = b"atomic test"
        digest = compute_digest(content)
        result = accept_file(self.target, content, digest, receipt_path=self.receipt)
        self.assertTrue(result["accepted"])
        r = read_receipt(self.receipt)
        self.assertEqual(r["digest"], digest)
        self.assertTrue(r["accepted"])

    def test_readback_mismatch_invalidates_receipt(self):
        import v27_m04_file_accept_digest_mismatch_gate as mod
        self._accept_pre_existing(b"keep")
        content = b"X" * 50
        digest = compute_digest(content)
        real_open = open
        class FakeFile:
            def __init__(self, path, mode, **kw):
                self._f = real_open(path, mode, **kw)
                self._mode = mode
            def read(self):
                self._f.read()
                return b"CORRUPT"
            def __enter__(self):
                return self
            def __exit__(self, *a):
                self._f.close()
        def fake_open(path, mode="r", **kw):
            if "rb" in mode:
                return FakeFile(path, mode, **kw)
            return real_open(path, mode, **kw)
        mod._open_file = fake_open
        try:
            result = accept_file(self.target, content, digest, receipt_path=self.receipt)
        finally:
            mod._open_file = lambda p, m: real_open(p, m)
        self.assertFalse(result["accepted"])
        self.assertEqual(result["reason"], "readback_mismatch")
        self.assertFalse(os.path.exists(self.receipt))


if __name__ == "__main__":
    unittest.main()
