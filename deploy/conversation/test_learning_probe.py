import contextlib
import sys
import tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import chat
import learning_probe as probe


class Probe(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.home = Path(tmp) / "conversation"
        self.enterContext(patch.object(chat, "HOME", self.home))
        chat.admin("init")

    def test_stop(self):
        (self.home / "STOP").touch()
        probe.periodic(self.home)
        self.assertFalse((self.home.parent / "probe-runs").exists())
        (self.home / "STOP").unlink()
        chat.admin("revoke")
        self.assertIsNone(probe.admitted(self.home))

    def test_partial(self):
        with patch.object(probe.subprocess, "run", side_effect=TimeoutError) as run:
            with self.assertRaises(TimeoutError):
                probe.periodic(self.home)
            probe.periodic(self.home)
            self.assertEqual(run.call_count, 1)
        (report,) = (self.home.parent / "probe-runs").glob("*.json")
        self.assertIn("incomplete", report.read_text())


if __name__ == "__main__":
    with contextlib.redirect_stderr(sys.stdout):
        unittest.main()
