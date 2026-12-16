"""Regression tests for the OWNER GitHub executable privilege-bit guard."""
import stat
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from jarvis.core import Refusal
from jarvis import owner_document as owner


class _SyntheticExecutable:
    def __init__(self, mode, uid=0):
        self._info = SimpleNamespace(st_uid=uid, st_mode=stat.S_IFREG | mode)

    def is_file(self):
        return True

    def is_symlink(self):
        return False

    def stat(self):
        return self._info


class OwnerExecutablePrivilegeBitsTests(unittest.TestCase):
    def _invoke(self, mode, uid=0):
        executable = _SyntheticExecutable(mode, uid)
        lookup = lambda name: SimpleNamespace(pw_uid=1000 if name == "ubuntu" else 1001)
        with (
            patch.object(owner, "LIVE_GH", executable),
            patch.object(owner.pwd, "getpwnam", side_effect=lookup),
            patch.object(owner.os, "getuid", return_value=1000),
            patch.object(owner.os, "geteuid", return_value=1000),
            patch.object(owner.os, "access", return_value=True),
        ):
            return owner._trusted_live_gh()

    def test_root_owned_regular_executable_remains_accepted(self):
        self.assertIsInstance(self._invoke(0o755), _SyntheticExecutable)

    def test_setuid_executable_is_refused(self):
        with self.assertRaisesRegex(Refusal, "GH_EXECUTABLE_NOT_TRUSTED"):
            self._invoke(0o4755)

    def test_setgid_executable_is_refused(self):
        with self.assertRaisesRegex(Refusal, "GH_EXECUTABLE_NOT_TRUSTED"):
            self._invoke(0o2755)

    def test_group_or_other_writable_executable_is_refused(self):
        with self.assertRaisesRegex(Refusal, "GH_EXECUTABLE_NOT_TRUSTED"):
            self._invoke(0o775)

    def test_non_root_owned_executable_is_refused(self):
        with self.assertRaisesRegex(Refusal, "GH_EXECUTABLE_NOT_TRUSTED"):
            self._invoke(0o755, uid=1000)


if __name__ == "__main__":
    unittest.main()
