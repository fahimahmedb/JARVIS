import hashlib
import mmap
import os
from pathlib import Path
import tempfile
import unittest

from server_identity import verify_file, verify_mapping, verify_socket

class FileAndMapping(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.directory = Path(td.name).resolve()
        self.file = self.directory / "fixture.bin"
        self.data = b"fixture not model"
        self.file.write_bytes(self.data)
        self.sha = hashlib.sha256(self.data).hexdigest()

    def test_pinned_file(self):
        result = verify_file(self.file, self.sha, len(self.data))
        self.assertEqual(result[:2], (self.file.stat().st_dev, self.file.stat().st_ino))

    def test_false_digest(self):
        self.file.write_bytes(self.data.replace(b"not", b"yes"))
        with self.assertRaises(ValueError): verify_file(self.file, self.sha, len(self.data))

    def test_false_size(self):
        with self.assertRaises(ValueError): verify_file(self.file, self.sha, len(self.data)+1)

    def test_never_follow_symlink(self):
        other = self.directory / "linked"
        other.symlink_to(self.file)
        with self.assertRaises(ValueError): verify_file(other, self.sha)
    
    def test_regular_file_not_socket(self):
        with self.assertRaises(ValueError): verify_socket(self.file, os.getpid(), os.geteuid())
    
    def test_real_linux_map_of_fixture(self):
        expected = verify_file(self.file, self.sha)
        with self.file.open("rb") as probe, mmap.mmap(probe.fileno(), 0, access=mmap.ACCESS_READ):
            verify_mapping(Path("/proc/self/maps").read_text(), self.file, expected)
    
    def test_unrelated_mapping_not_accepted(self):
        expected = verify_file(self.file, self.sha)
        with self.assertRaises(ValueError):
            verify_mapping(Path("/proc/self/maps").read_text(), self.file, expected)
    
    def test_matching_inode_wrong_device_rejected(self):
        expected = verify_file(self.file, self.sha)
        fake = (os.makedev(os.major(expected[0]), os.minor(expected[0])+1), *expected[1:])
        with self.file.open("rb") as probe, mmap.mmap(probe.fileno(), 0, access=mmap.ACCESS_READ):
            with self.assertRaises(ValueError):
                verify_mapping(Path("/proc/self/maps").read_text(), self.file, fake)

if __name__ == "__main__":
    unittest.main()
