"""M04 DEV: actual local Git objects, never a real project or network."""
import hashlib
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from jarvis.core import Refusal
from jarvis.memory import DocumentGrant, GitMemory

class M04ReaderTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="m04-fixture-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.repo = self.root / "synthetic"
        self.repo.mkdir()
        self.env = {"PATH": os.defpath, "LANG": "C", "GIT_CONFIG_NOSYSTEM": "1",
                    "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_TERMINAL_PROMPT": "0"}
        self.git("init", "-q", "-b", "main")
        self.path = "docs/project/etat.md"
        dest = self.repo / self.path
        dest.parent.mkdir(parents=True)
        self.raw = b"x"*16383 + "€".encode() + b"\n" + b"y"*36000 + b"\nBLOCK_LATE\n"
        dest.write_bytes(self.raw)
        (self.repo/"other.md").write_bytes(self.raw)
        (self.repo/"wrong.md").write_bytes(b"other object")
        (self.repo/"binary.md").write_bytes(b"\xff")
        (self.repo/"empty.md").write_bytes(b"")
        (self.repo/"link.md").symlink_to("other.md")
        self.commit()
        self.memory = GitMemory(self.root, "synthetic", "p")

    def git(self, *args):
        return subprocess.check_output(
            ["git", "-c", "protocol.allow=never", "-c", "core.hooksPath=/dev/null",
             "-c", "user.name=Fixture", "-c", "user.email=fixture@local.invalid", *args],
            cwd=self.repo, env=self.env, text=True).strip()

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "fixture")

    def grant(self, path=None, blob=None, project="p"):
        path = self.path if path is None else path
        return DocumentGrant(project, self.git("rev-parse", "HEAD"),
                             ((path, blob or self.git("rev-parse", "HEAD:"+path)),))

    def test_large_nested_utf8_exact_and_late_block(self):
        grant = self.grant()
        before = self.git("status", "--porcelain")
        doc = self.memory.read_document(grant, self.path)
        self.assertEqual((doc.commit, doc.blob, doc.path),
                         (grant.commit, grant.sources[0][1], self.path))
        self.assertEqual(doc.size, len(self.raw))
        self.assertEqual(doc.sha256, hashlib.sha256(self.raw).hexdigest())
        offset, chunks = 0, []
        for seg in doc.segments:
            raw = seg.text.encode()
            self.assertEqual(seg.start, offset)
            self.assertEqual(seg.end, offset+len(raw))
            self.assertLessEqual(len(raw), 16384)
            chunks.append(raw)
            offset = seg.end
        self.assertEqual(b"".join(chunks), self.raw)
        self.assertIn("BLOCK_LATE", doc.segments[-1].text)
        self.assertEqual(self.git("status", "--porcelain"), before)
        self.assertEqual(self.git("rev-parse", "HEAD"), grant.commit)
        self.assertEqual(doc.segments[0].end, 16383)

    def test_working_tree_ignored(self):
        grant = self.grant()
        (self.repo/self.path).write_bytes(b"UNCOMMITTED")
        self.assertEqual(self.memory.read_document(grant,self.path).sha256,
                         hashlib.sha256(self.raw).hexdigest())

    def test_same_blob_other_path_not_granted(self):
        grant = self.grant()
        self.assertEqual(grant.sources[0][1],self.git("rev-parse","HEAD:other.md"))
        with self.assertRaisesRegex(Refusal,"DOCUMENT_PATH_NOT_GRANTED"):
            self.memory.read_document(grant,"other.md")

    def test_wrong_blob(self):
        with self.assertRaisesRegex(Refusal,"DOCUMENT_BLOB_MISMATCH"):
            self.memory.read_document(self.grant(blob=self.git("rev-parse","HEAD:wrong.md")),self.path)

    def test_wrong_project(self):
        with self.assertRaisesRegex(Refusal,"DOCUMENT_PROJECT_NOT_GRANTED"):
            self.memory.read_document(self.grant(project="other"),self.path)

    def test_head_drift_before_read(self):
        grant = self.grant()
        (self.repo/"other.md").write_bytes(b"new")
        self.commit()
        with self.assertRaisesRegex(Refusal,"CANONICAL_HEAD_DRIFT"):
            self.memory.read_document(grant,self.path)

    def test_head_drift_after_read(self):
        grant = self.grant()
        original = self.memory._blob
        def drift(*a, **kw):
            result = original(*a, **kw)
            (self.repo/"other.md").write_bytes(b"new")
            self.commit()
            return result
        with patch.object(self.memory,"_blob",side_effect=drift):
            with self.assertRaisesRegex(Refusal,"CANONICAL_HEAD_DRIFT"):
                self.memory.read_document(grant,self.path)

    def test_invalid_grants(self):
        commit = self.git("rev-parse","HEAD")
        blob = self.git("rev-parse","HEAD:other.md")
        for path in ("../other.md","/other.md","docs//x","docs/./x","docs/../x",
                     "docs/*",":(glob)other.md","docs\\x",""):
            with self.subTest(path=path),self.assertRaisesRegex(Refusal,"INVALID_DOCUMENT_GRANT"):
                DocumentGrant("p",commit,((path,blob),))
        with self.assertRaisesRegex(Refusal,"INVALID_DOCUMENT_GRANT"):
            DocumentGrant("p",commit,(("other.md",blob),("other.md",blob)))
        with self.assertRaisesRegex(Refusal,"INVALID_DOCUMENT_GRANT"):
            DocumentGrant("p",commit,[("other.md",blob)])

    def test_symlink_refused(self):
        with self.assertRaisesRegex(Refusal,"NON_REGULAR_GIT_BLOB"):
            self.memory.read_document(self.grant("link.md"),"link.md")

    def test_non_utf8_refused(self):
        with self.assertRaisesRegex(Refusal,"DOCUMENT_NOT_UTF8"):
            self.memory.read_document(self.grant("binary.md"),"binary.md")

    def test_size_cap_preserved(self):
        (self.repo/"large.md").write_bytes(b"x"*(1024*1024+1))
        self.commit()
        with self.assertRaisesRegex(Refusal,"GIT_BLOB_TOO_LARGE"):
            self.memory.read_document(self.grant("large.md"),"large.md")

    def test_empty_document(self):
        doc = self.memory.read_document(self.grant("empty.md"),"empty.md")
        self.assertEqual((doc.size,doc.segments),(0,()))
        self.assertEqual(doc.sha256,hashlib.sha256(b"").hexdigest())

    def test_legacy_reader_still_rejects_nested(self):
        with self.assertRaisesRegex(Refusal,"INVALID_OBJECT_PATH"):
            self.memory._blob(self.grant().commit,self.path,1024*1024)

if __name__ == "__main__":
    unittest.main()
