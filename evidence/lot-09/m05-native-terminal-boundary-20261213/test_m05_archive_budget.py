import hashlib
import io
import os
import pathlib
import tempfile
import unittest
from unittest.mock import patch
from m05_archive_budget import CAP, PINS, SOURCE, body_limit, _budget, _verify, receive_body, BodyFailure

class ArchiveBudget(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = pathlib.Path(self.temp.name)
        self.data = {'source': b'abc', 'node': b'abcd', 'pnpm': b'12345'}
        self.paths = {k: self.root / k for k in self.data}
        for k, v in self.data.items():
            self.paths[k].write_bytes(v)
        self.pins = {k: (len(v), hashlib.sha256(v).hexdigest())
                     for k, v in self.data.items() if k != SOURCE}

    def test_exact_published_budget(self):
        self.assertEqual(sum(v[0] for v in PINS.values()), 56942892)
        self.assertEqual(body_limit(SOURCE, {}, 0), 38057108)
        self.assertEqual(body_limit('node', {}, 0), PINS['node'][0])

    def test_partial_attempts_reduce_budget(self):
        self.assertEqual(body_limit(SOURCE, {}, 123), 38056985)
        with self.assertRaisesRegex(ValueError, 'INSUFFICIENT'):
            body_limit('node', {}, CAP - sum(v[0] for v in PINS.values()))

    def test_no_double_role(self):
        with self.assertRaisesRegex(ValueError, 'ROLE_OR_DUPLICATE'):
            body_limit('node', {'node': PINS['node'][0]}, PINS['node'][0])

    def test_reject_undercounted_or_wrong_sizes(self):
        with self.assertRaisesRegex(ValueError, 'INVALID_BODY_COUNTER'):
            body_limit(SOURCE, {'node': PINS['node'][0]}, 1)
        with self.assertRaisesRegex(ValueError, 'INVALID_ACCEPTED_SIZE'):
            body_limit(SOURCE, {'node': 1}, 1)

    def test_nominal_and_partial_failed_download(self):
        r = _verify(self.paths, 15, self.pins, 15)
        self.assertEqual(sum(v.size for v in r.values()), 12)
        self.assertEqual(r[SOURCE].sha256, hashlib.sha256(b'abc').hexdigest())
        self.assertEqual(_budget(SOURCE, {'node': 4}, 6, self.pins, 15), 4)

    def test_aggregate_counter_not_each_file(self):
        # Every file is individually within 11 B; sum 12 B is not.
        with self.assertRaisesRegex(ValueError, 'AGGREGATE_BODY_CAP'):
            _verify(self.paths, 11, self.pins, 11)
        with self.assertRaisesRegex(ValueError, 'INVALID_BODY_COUNTER'):
            _verify(self.paths, 16, self.pins, 15)

    def test_same_size_corruption(self):
        self.paths['node'].write_bytes(b'zzzz')
        with self.assertRaisesRegex(ValueError, 'HASH_PIN_node'):
            _verify(self.paths, 12, self.pins, 15)

    def test_missing_and_size(self):
        with self.assertRaisesRegex(ValueError, 'INCOMPLETE'):
            _verify({'node': self.paths['node']}, 12, self.pins, 15)
        self.paths['node'].write_bytes(b'x')
        with self.assertRaisesRegex(ValueError, 'SIZE_PIN_node'):
            _verify(self.paths, 12, self.pins, 15)

    def test_symlink_and_hardlink_refused(self):
        self.paths[SOURCE].unlink()
        self.paths[SOURCE].symlink_to(self.paths['node'])
        with self.assertRaises(OSError):
            _verify(self.paths, 12, self.pins, 15)
        self.paths[SOURCE].unlink()
        os.link(self.paths['node'], self.paths[SOURCE])
        with self.assertRaisesRegex(ValueError, 'NONPRIVATE'):
            _verify(self.paths, 13, self.pins, 15)

    def test_empty_source(self):
        self.paths[SOURCE].write_bytes(b'')
        with self.assertRaisesRegex(ValueError, 'NONPRIVATE_OR_EMPTY'):
            _verify(self.paths, 9, self.pins, 15)

    def test_local_source_not_network_body(self):
        r = _verify(self.paths, 9, self.pins, 9, source_local=True)
        self.assertEqual(sum(v.size for v in r.values()), 12)
        self.assertEqual(_budget('node', {}, 0, self.pins, 9, source_local=True), 4)
        with self.assertRaisesRegex(ValueError, 'AGGREGATE_BODY_CAP'):
            _verify(self.paths, 9, self.pins, 9)
        with self.assertRaisesRegex(ValueError, 'INSUFFICIENT'):
            _budget('node', {}, 0, self.pins, 9)

    def test_local_source_no_download_or_body_receipt(self):
        with self.assertRaisesRegex(ValueError, 'ROLE_OR_DUPLICATE'):
            body_limit(SOURCE, {}, 0, source_local=True)
        with self.assertRaisesRegex(ValueError, 'ROLE_OR_DUPLICATE'):
            body_limit('node', {SOURCE: 3}, 3, source_local=True)

    def test_local_source_still_individually_bounded(self):
        self.paths[SOURCE].write_bytes(b'x' * 10)
        with self.assertRaisesRegex(ValueError, 'LOCAL_SOURCE_ARCHIVE_CAP'):
            _verify(self.paths, 9, self.pins, 9, source_local=True)

    def test_source_origin_unknown_not_accepted(self):
        with self.assertRaisesRegex(ValueError, 'UNKNOWN_SOURCE_ORIGIN'):
            body_limit('node', {}, 0, source_local=None)
        with self.assertRaisesRegex(ValueError, 'UNKNOWN_SOURCE_ORIGIN'):
            _verify(self.paths, 9, self.pins, 9, source_local=None)

    def test_receive_exact_pinned_body(self):
        dest = self.root / 'new'
        data = b'1234'
        r = receive_body(io.BytesIO(data), dest, 4, expected_size=4,
                         expected_sha256=hashlib.sha256(data).hexdigest())
        self.assertEqual((r.size, dest.read_bytes()), (4, data))
        self.assertEqual(dest.stat().st_mode & 0o777, 0o600)

    def test_receive_overlimit_counts_eof_probe(self):
        dest = self.root / 'new'
        with self.assertRaisesRegex(BodyFailure, 'BODY_LIMIT_EXCEEDED') as ctx:
            receive_body(io.BytesIO(b'12345'), dest, 4)
        self.assertEqual(ctx.exception.received, 5)
        self.assertTrue(ctx.exception.counter_complete)
        self.assertTrue(ctx.exception.cleanup_proven)
        self.assertFalse(dest.exists())

    def test_receive_short_or_wrong_hash_removes_own_file(self):
        dest = self.root / 'new'
        with self.assertRaisesRegex(BodyFailure, 'BODY_SIZE_PIN') as ctx:
            receive_body(io.BytesIO(b'12'), dest, 4, expected_size=4)
        self.assertEqual(ctx.exception.received, 2)
        self.assertFalse(dest.exists())
        with self.assertRaisesRegex(BodyFailure, 'BODY_HASH_PIN'):
            receive_body(io.BytesIO(b'1234'), dest, 4, expected_sha256='0'*64)
        self.assertFalse(dest.exists())

    def test_receive_interrupted_stream_is_unknown(self):
        class Interrupted:
            def __init__(self): self.first = True
            def read(self, n):
                if self.first:
                    self.first = False
                    return b'ab'
                raise OSError('fixture')
        dest = self.root / 'new'
        with self.assertRaises(BodyFailure) as ctx:
            receive_body(Interrupted(), dest, 4)
        self.assertEqual(ctx.exception.received, 2)
        self.assertFalse(ctx.exception.counter_complete)
        self.assertTrue(ctx.exception.cleanup_proven)
        self.assertFalse(dest.exists())

    def test_receive_never_overwrites(self):
        dest = self.paths[SOURCE]
        with self.assertRaises(BodyFailure) as ctx:
            receive_body(io.BytesIO(b'new'), dest, 4)
        self.assertEqual(ctx.exception.received, 0)
        self.assertEqual(dest.read_bytes(), self.data[SOURCE])

    def test_receive_bad_chunk_no_false_counter(self):
        class Bad:
            def read(self, n): return None
        dest = self.root / 'new'
        with self.assertRaisesRegex(BodyFailure, 'INVALID_BODY_CHUNK') as ctx:
            receive_body(Bad(), dest, 4)
        self.assertFalse(ctx.exception.counter_complete)
        self.assertFalse(dest.exists())

    def test_receive_failed_identity_does_not_claim_cleanup(self):
        dest = self.root / 'new'
        with patch('m05_archive_budget.os.fstat', side_effect=OSError('fixture')):
            with self.assertRaises(BodyFailure) as ctx:
                receive_body(io.BytesIO(b'new'), dest, 4)
        self.assertFalse(ctx.exception.cleanup_proven)
        self.assertEqual(ctx.exception.received, 0)
        self.assertTrue(dest.exists())

if __name__ == '__main__':
    unittest.main(verbosity=2)
