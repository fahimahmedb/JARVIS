import hashlib
import io
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import stage

class StreamTest(unittest.TestCase):
    def setUp(self):
        self.payload = b"fixture only: ARM runtime"
        self.sha = hashlib.sha256(self.payload).hexdigest()

    def check(self, data, size, cap):
        return stage.stream(io.BytesIO(data), self.sha, size, cap)
    def test_exact(self):
        self.assertEqual(self.check(self.payload, len(self.payload), 256)["bytes"], len(self.payload))
    def test_unset_optional_size(self):
        self.assertEqual(self.check(self.payload, None, 256)["sha256"], self.sha)
    def test_wrong_bytes_same_size(self):
        with self.assertRaises(ValueError): self.check(self.payload[:-1] + b"!", None, 256)
    def test_short(self):
        with self.assertRaises(ValueError): self.check(self.payload, len(self.payload)+1, 256)
    def test_cap_precedes_write(self):
        dst = io.BytesIO()
        with self.assertRaises(ValueError):
            stage.stream(io.BytesIO(self.payload), self.sha, None, 4, dst)
        self.assertEqual(dst.getvalue(), b"")
    def test_reject_symlink(self):
        with tempfile.TemporaryDirectory() as td:
            a = Path(td)/"a"; a.write_bytes(self.payload)
            b = Path(td)/"b"; b.symlink_to(a)
            with self.assertRaises(OSError): stage.regular(b)
    def test_missing(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(FileNotFoundError): stage.verify(Path(td))
    def test_redirect_cleartext(self):
        with self.assertRaises(ValueError):
            stage.HTTPSRedirect().redirect_request(None, None, 301, "", {}, "http://example.test/asset")

class PackTest(unittest.TestCase):
    def setUp(self):
        self.work = tempfile.TemporaryDirectory()
        self.addCleanup(self.work.cleanup)
        d = Path(self.work.name)
        repo = d / "git"
        stage.git(repo, ["init", "--bare", "--quiet", "--template="])
        blob = stage.git(repo, ["hash-object", "-w", "--stdin"], data=b"fixture").strip()
        self.files = {"uv.lock": blob.decode()}
        tree = stage.git(repo, ["mktree"], data=b"100644 blob " + blob + b"\tuv.lock\n").strip()
        def commit(tree, parent=None):
            data = b"tree " + tree + b"\n"
            if parent: data += b"parent " + parent + b"\n"
            data += b"author Fixture <f@example.test> 0 +0000\ncommitter Fixture <f@example.test> 0 +0000\n\nfixture\n"
            return stage.git(repo, ["hash-object", "-w", "-t", "commit", "--stdin"], data=data).strip()
        parent = commit(tree)
        tip = commit(tree, parent)
        self.rev = tip.decode()
        (repo / "shallow").write_bytes(tip + b"\n")
        self.pack = d / "source.pack"
        with self.pack.open("wb") as out:
            stage.git(repo, ["pack-objects", "--revs", "--stdout"], stdout=out, data=tip+b"\n")

    def test_real_git_tree_and_shallow_boundary(self):
        self.assertEqual(stage.verify_pack(self.pack, self.rev, self.files)["commit"], self.rev)
    def test_unexpected_source_file(self):
        with self.assertRaises(ValueError):
            stage.verify_pack(self.pack, self.rev, {"uv.lock": "0"*40})
    def test_wrong_commit(self):
        with self.assertRaises(Exception):
            stage.verify_pack(self.pack, "0"*40, {})
    def test_truncated_pack(self):
        self.pack.write_bytes(self.pack.read_bytes()[:-7])
        with self.assertRaises(Exception):
            stage.verify_pack(self.pack, self.rev, self.files)
    def test_fixture_handoff_is_not_inference(self):
        dest = Path(self.work.name)
        assets = {}
        for name in ("fixture-arm", "fixture-weights"):
            content = name.encode()
            (dest / name).write_bytes(content)
            assets[name] = ("unused", hashlib.sha256(content).hexdigest(), len(content), 100)
        self.pack.rename(dest / stage.SOURCE_PACK)
        verify_real_pack = stage.verify_pack
        with mock.patch.object(stage, "ASSETS", assets), mock.patch.object(
                stage, "verify_pack", side_effect=lambda path: verify_real_pack(path, self.rev, self.files)):
            receipt = stage.verify(dest)
        self.assertTrue(receipt["public_inputs_verified"])
        self.assertFalse(receipt["model_started"])
        self.assertFalse(receipt["dependencies_installed"])
        self.assertEqual(receipt["qualification"], "NOT_RUN")

if __name__ == "__main__":
    unittest.main()
