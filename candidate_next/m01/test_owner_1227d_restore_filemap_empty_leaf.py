import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from owner_1227d_restore_filemap_empty_leaf import (
    DIRECTORY,
    EMPTY_FILE_SHA256,
    compare_filemaps,
    compare_trees,
    filemap,
)


class RestoreFilemapEmptyLeafTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="owner-1227d-")
        self.base = Path(self.temp.name)
        self.tree = self.base / "tree"
        self.tree.mkdir()
        (self.tree / "empty.txt").write_bytes(b"")
        (self.tree / "data.bin").write_bytes(b"alpha\nbeta\n")
        (self.tree / "empty_dir").mkdir()
        (self.tree / "nested" / "inner_empty").mkdir(parents=True)
        (self.tree / "nested" / "keep.txt").write_bytes(b"keep\n")

    def tearDown(self):
        self.temp.cleanup()

    def snapshot(self):
        return filemap(self.tree, directories=True)

    def test_distinguishes_empty_file_empty_directory_and_absent(self):
        mapping = self.snapshot()
        self.assertEqual(mapping["empty.txt"], EMPTY_FILE_SHA256)
        self.assertEqual(mapping["empty_dir"], DIRECTORY)
        self.assertEqual(mapping["nested/inner_empty"], DIRECTORY)
        self.assertNotIn("absent.txt", mapping)
        self.assertNotIn("absent_dir", mapping)
        # File hashes and directory markers are three distinct observable states.
        self.assertNotEqual(mapping["empty.txt"], mapping["empty_dir"])
        self.assertNotEqual(mapping["empty.txt"], mapping.get("absent.txt"))
        self.assertNotEqual(mapping["empty_dir"], mapping.get("absent_dir"))

    def test_default_filemap_stays_compatible_with_versioned_contract(self):
        files_only = filemap(self.tree)
        self.assertEqual(
            set(files_only),
            {"empty.txt", "data.bin", "nested/keep.txt"},
        )
        self.assertEqual(files_only["empty.txt"], EMPTY_FILE_SHA256)
        self.assertTrue(all(len(value) == 64 for value in files_only.values()))

    def test_default_output_matches_versioned_filemap_exactly(self):
        repo = Path(__file__).resolve().parents[2]
        conversation = str(repo / "deploy" / "conversation")
        sys.path.insert(0, conversation)
        try:
            import qualification_restore
        finally:
            sys.path.remove(conversation)
        versioned = qualification_restore.filemap(self.tree)
        self.assertEqual(filemap(self.tree), versioned)
        # The versioned map still cannot see the empty directory; the companion can.
        self.assertNotIn("empty_dir", versioned)
        self.assertEqual(self.snapshot()["empty_dir"], DIRECTORY)

    def test_exact_regular_files_equal_after_copy(self):
        other = self.base / "copy"
        shutil.copytree(self.tree, other)
        compare_trees(self.tree, other)
        compare_filemaps(self.snapshot(), filemap(other, directories=True))
        # A copied empty regular file stays an empty regular file, not a directory.
        self.assertEqual(filemap(other, directories=True)["empty.txt"], EMPTY_FILE_SHA256)

    def test_empty_file_disappeared_is_refused(self):
        before = self.snapshot()
        (self.tree / "empty.txt").unlink()
        with self.assertRaisesRegex(ValueError, "missing entry: empty.txt"):
            compare_filemaps(before, self.snapshot())
        with self.assertRaises(ValueError):
            compare_trees(self.base / "absent-check", self.tree)

    def test_empty_directory_disappeared_or_substituted_is_refused(self):
        before = self.snapshot()
        (self.tree / "empty_dir").rmdir()
        with self.assertRaisesRegex(ValueError, "missing entry: empty_dir"):
            compare_filemaps(before, self.snapshot())

        # Replace an empty directory with an empty regular file.
        (self.tree / "empty_dir").write_bytes(b"")
        with self.assertRaisesRegex(ValueError, "entry kind mismatch: empty_dir"):
            compare_filemaps(before, self.snapshot())

    def test_file_substituted_by_directory_is_refused(self):
        before = self.snapshot()
        (self.tree / "empty.txt").unlink()
        (self.tree / "empty.txt").mkdir()
        with self.assertRaisesRegex(ValueError, "entry kind mismatch: empty.txt"):
            compare_filemaps(before, self.snapshot())

    def test_added_bytes_or_truncation_is_refused(self):
        before = self.snapshot()
        (self.tree / "data.bin").write_bytes(b"alpha\nbeta\n")
        compare_filemaps(before, self.snapshot())
        (self.tree / "data.bin").write_bytes(b"alpha\nbeta\ngamma\n")
        with self.assertRaisesRegex(ValueError, "file content differs: data.bin"):
            compare_filemaps(before, self.snapshot())
        (self.tree / "data.bin").write_bytes(b"")
        with self.assertRaisesRegex(ValueError, "file content differs: data.bin"):
            compare_filemaps(before, self.snapshot())

    def test_unexpected_empty_directory_or_file_is_refused(self):
        before = self.snapshot()
        (self.tree / "new_empty").mkdir()
        with self.assertRaisesRegex(ValueError, "unexpected entry: new_empty"):
            compare_filemaps(before, self.snapshot())
        (self.tree / "new_empty").rmdir()
        (self.tree / "new_empty_file").write_bytes(b"")
        with self.assertRaisesRegex(ValueError, "unexpected entry: new_empty_file"):
            compare_filemaps(before, self.snapshot())

    def test_symlink_and_fifo_are_refused_without_hang(self):
        outside = self.base / "outside.txt"
        outside.write_bytes(b"secret synthetic\n")
        link_tree = self.base / "link_tree"
        link_tree.mkdir()
        (link_tree / "link").symlink_to(outside)
        with self.assertRaisesRegex(ValueError, "unexpected link"):
            filemap(link_tree, directories=True)

        fifo_tree = self.base / "fifo_tree"
        fifo_tree.mkdir()
        os.mkfifo(fifo_tree / "fifo")
        with self.assertRaisesRegex(ValueError, "unsupported file"):
            filemap(fifo_tree, directories=True)

    def test_missing_root_and_invalid_maps_are_refused(self):
        with self.assertRaisesRegex(ValueError, "root missing"):
            filemap(self.base / "does-not-exist", directories=True)
        before = self.snapshot()
        with self.assertRaisesRegex(ValueError, "invalid entry path"):
            compare_filemaps(before, {**before, "../escape": EMPTY_FILE_SHA256})
        with self.assertRaisesRegex(ValueError, "invalid entry value"):
            compare_filemaps(before, {**before, "empty.txt": "not-a-hash"})
        with self.assertRaisesRegex(ValueError, "invalid entry value"):
            compare_filemaps(before, {**before, "empty.txt": EMPTY_FILE_SHA256.upper()})

    def test_comparison_is_read_only(self):
        before = self.snapshot()
        other = self.base / "readonly-copy"
        shutil.copytree(self.tree, other)
        compare_trees(self.tree, other)
        compare_filemaps(before, self.snapshot())
        self.assertEqual(filemap(other, directories=True), before)
        self.assertFalse((self.base / "restored").exists())


if __name__ == "__main__":
    unittest.main()
