import hashlib, os, pathlib, tempfile, unittest
from m05_mirror_test_helper import mirror_test_helper

class Mirror(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        root=pathlib.Path(self.tmp.name)
        self.src=root/'src';self.ws=root/'ws'
        for p in (self.src,self.ws):(p/'scripts').mkdir(parents=True)
        self.rel='scripts/vitest-worker-slots.mjs';self.data=b'export const pinned = true;\n'
        self.expected=hashlib.sha1(('blob '+str(len(self.data))+'\0').encode()+self.data).hexdigest()
        (self.src/self.rel).write_bytes(self.data)
    def test_missing_copy_and_exact_reuse(self):
        self.assertEqual(mirror_test_helper(self.src,self.ws,self.expected),'PASS_STAGED_PINNED_TEST_HELPER')
        self.assertEqual((self.ws/self.rel).read_bytes(),self.data)
        before=(self.ws/self.rel).stat()
        self.assertEqual(mirror_test_helper(self.src,self.ws,self.expected),'REUSE_PINNED_TEST_HELPER')
        self.assertEqual((self.ws/self.rel).stat().st_mtime_ns,before.st_mtime_ns)
    def test_bad_source_no_copy(self):
        (self.src/self.rel).write_bytes(b'wrong')
        with self.assertRaisesRegex(ValueError,'BLOCK_HELPER_PIN'):mirror_test_helper(self.src,self.ws,self.expected)
        self.assertFalse((self.ws/self.rel).exists())
    def test_bad_target_no_overwrite(self):
        (self.ws/self.rel).write_bytes(b'wrong')
        with self.assertRaisesRegex(ValueError,'BLOCK_HELPER_PIN'):mirror_test_helper(self.src,self.ws,self.expected)
        self.assertEqual((self.ws/self.rel).read_bytes(),b'wrong')
    def test_symlink_refused(self):
        (self.ws/self.rel).symlink_to(self.src/self.rel)
        with self.assertRaises(OSError):mirror_test_helper(self.src,self.ws,self.expected)
        self.assertTrue((self.ws/self.rel).is_symlink())
    def test_wrong_parent_type(self):
        (self.ws/'scripts').rmdir();(self.ws/'scripts').symlink_to(self.src/'scripts')
        with self.assertRaisesRegex(ValueError,'BLOCK_HELPER_PARENT'):mirror_test_helper(self.src,self.ws,self.expected)

if __name__=='__main__':
    print('PID',os.getpid(),flush=True)
    unittest.main(verbosity=2)
