import hashlib
import os
import pathlib
import tempfile
import unittest
from m05_archive_budget import CAP, PINS, SOURCE, body_limit, _budget, _verify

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

if __name__ == '__main__':
    unittest.main(verbosity=2)
