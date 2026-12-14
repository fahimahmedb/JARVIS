import os
import pathlib
import tempfile
import unittest
from m05_prepare_source_only import apply_overlay, blob, inventory

PATCH = b'''diff --git a/base.txt b/base.txt
--- a/base.txt
+++ b/base.txt
@@ -1 +1 @@
-old
+new
diff --git a/added.txt b/added.txt
new file mode 100644
--- /dev/null
+++ b/added.txt
@@ -0,0 +1 @@
+fixture
'''
PINS={'base.txt':(blob(b'old\n'),blob(b'new\n')),
      'added.txt':(None,blob(b'fixture\n'))}

class Composition(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.src=pathlib.Path(self.tmp.name).resolve()/'src'
        self.src.mkdir()
        (self.src/'base.txt').write_bytes(b'old\n')
    def test_native_apply_and_inventory(self):
        apply_overlay(self.src,PATCH,blob(PATCH),PINS)
        self.assertEqual((self.src/'base.txt').read_bytes(),b'new\n')
        self.assertEqual((self.src/'added.txt').read_bytes(),b'fixture\n')
        self.assertEqual(inventory(self.src),(2,12))
        self.assertFalse((self.src/'.git').exists())
    def test_wrong_overlay_refused_before_write(self):
        with self.assertRaisesRegex(ValueError,'BLOCK_OVERLAY_PIN'):
            apply_overlay(self.src,PATCH+b'\n',blob(PATCH),PINS)
        self.assertEqual((self.src/'base.txt').read_bytes(),b'old\n')
    def test_new_path_collision_refused(self):
        (self.src/'added.txt').write_bytes(b'keep')
        with self.assertRaisesRegex(ValueError,'BLOCK_NEW_PATH_COLLISION'):
            apply_overlay(self.src,PATCH,blob(PATCH),PINS)
        self.assertEqual((self.src/'base.txt').read_bytes(),b'old\n')
        self.assertEqual((self.src/'added.txt').read_bytes(),b'keep')
    def test_wrong_base_refused(self):
        (self.src/'base.txt').write_bytes(b'wrong\n')
        with self.assertRaisesRegex(ValueError,'BLOCK_INPUT_PIN'):
            apply_overlay(self.src,PATCH,blob(PATCH),PINS)
        self.assertFalse((self.src/'added.txt').exists())

if __name__=='__main__':
    print('PID',os.getpid(),flush=True)
    unittest.main(verbosity=2)
