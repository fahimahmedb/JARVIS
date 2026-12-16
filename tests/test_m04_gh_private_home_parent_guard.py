"""Regression tests for private HOME ancestor validation in GhReadOnlyGet."""
import tempfile
import unittest
from pathlib import Path

from jarvis.core import Refusal
from jarvis.github_document import GhReadOnlyGet


class GhPrivateHomeParentGuardTests(unittest.TestCase):
    def _fake_executable(self, directory):
        executable = directory / "gh-bin"
        executable.write_bytes(b"synthetic executable; never executed")
        executable.chmod(0o755)
        return executable

    def _make_transport(self, executable, home):
        (home / "gh").mkdir(mode=0o700)
        return GhReadOnlyGet(
            "fahimahmedb/JARVIS",
            executable,
            home,
            "SYNTHETIC-ONLY",
            max_calls=1,
            wall_seconds=1,
        )

    def test_private_home_under_sticky_tmp_parent_is_accepted(self):
        with tempfile.TemporaryDirectory(prefix="m04-parent-safe-", dir="/tmp") as scratch:
            base = Path(scratch)
            executable = self._fake_executable(base)
            home = base / "home"
            home.mkdir(mode=0o700)
            transport = self._make_transport(executable, home)
            self.assertIsInstance(transport, GhReadOnlyGet)

    def test_world_writable_nonsticky_ancestor_is_refused(self):
        with tempfile.TemporaryDirectory(prefix="m04-parent-unsafe-", dir="/tmp") as scratch:
            base = Path(scratch)
            executable = self._fake_executable(base)
            shared = base / "shared"
            shared.mkdir()
            shared.chmod(0o777)
            home = shared / "home"
            home.mkdir(mode=0o700)
            with self.assertRaisesRegex(Refusal, "GH_PRIVATE_HOME_REQUIRED"):
                self._make_transport(executable, home)


if __name__ == "__main__":
    unittest.main()
