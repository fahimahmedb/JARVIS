"""M04: an ineligible revision must cause no fixture source-content reads."""
import unittest
from unittest.mock import patch

from jarvis.core import Refusal
from jarvis.memory import GitMemory
from tests import test_tools


class ExactToolRevisionTest(unittest.TestCase):
    def setUp(self):
        self.fixture = test_tools.ToolTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.tearDown)
        self.repo = self.fixture.root / "repos" / self.fixture.a
        self.opened = []
        inner = GitMemory._blob

        def observe(memory, commit, name, limit, **kwargs):
            self.opened.append((commit, name))
            return inner(memory, commit, name, limit, **kwargs)

        guard = patch.object(GitMemory, "_blob", observe)
        guard.start()
        self.addCleanup(guard.stop)

    def test_retired_revision_never_opens_manifest_or_sources(self):
        f = self.fixture
        previous = f.head()
        old_blob = f.git(self.repo, "rev-parse", "HEAD:valid.py")
        f.git(self.repo, "commit", "--allow-empty", "-qm", "advance fixture revision")
        self.assertNotEqual(f.head(), previous)
        self.assertEqual(f.git(self.repo, "rev-parse", "HEAD:valid.py"), old_blob)
        for tool in ("git.source", "python.syntax"):
            with self.subTest(tool=tool):
                self.opened.clear()
                with self.assertRaisesRegex(Refusal, "^SOURCE_SCOPE_OR_HEAD_MISMATCH$"):
                    f.call(tool, {"name": "valid.py", "commit": previous})
                self.assertEqual(self.opened, [], "no body read for a refused revision")

    def test_invalid_commit_shape_never_opens_content(self):
        for tool in ("git.source", "python.syntax"):
            with self.subTest(tool=tool):
                with self.assertRaisesRegex(Refusal, "^SOURCE_SCOPE_OR_HEAD_MISMATCH$"):
                    self.fixture.call(tool, {"name": "valid.py", "commit": "not-a-commit"})
                self.assertEqual(self.opened, [])

    def test_valid_revision_keeps_return_and_full_snapshot_contract(self):
        f = self.fixture
        current = f.head()
        declared = [(current, "jarvis.json"), (current, "valid.py"), (current, "invalid.py")]
        verified_source = f.call("git.source", {"name": "valid.py", "commit": current})
        self.assertEqual(verified_source["commit"], current)
        self.assertEqual(verified_source["source_blob"], f.git(self.repo, "rev-parse", "HEAD:valid.py"))
        self.assertEqual(self.opened, declared)
        self.opened.clear()
        verified_syntax = f.call("python.syntax", {"name": "invalid.py", "commit": current})
        self.assertEqual(verified_syntax["syntax"], "INVALID")
        self.assertEqual(self.opened, declared)

    def test_concurrent_head_change_cannot_release_an_observation(self):
        f = self.fixture
        current = f.head()
        other = "0" * 40 if current != "0" * 40 else "1" * 40
        with patch.object(GitMemory, "head", side_effect=[current, other]):
            with self.assertRaisesRegex(Refusal, "^CANONICAL_HEAD_DRIFT$"):
                f.call("git.source", {"name": "valid.py", "commit": current})
        self.assertEqual(len(self.opened), 3)
