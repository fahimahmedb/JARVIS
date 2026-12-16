import json
import subprocess
import sys
import unittest

import lab


class Assignment(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = json.loads(subprocess.check_output(
            [sys.executable, "-I", "-B", "trial_g01.py", "candidate", "--check"],
            cwd=lab.ROOT))["checks"]

    def test_equal_assignments_are_not_a_unique_policy(self):
        for direction in ("tied", "reversed"):
            self.assertEqual(self.out[direction], dict(status="PREFERENCE_REQUIRED",
                                                       team=None, options=27))

    def test_favorable_unique(self):
        self.assertEqual(self.out["unique"]["status"], "CONSIDER_TEAM")
        self.assertEqual([x[1] for x in self.out["unique"]["team"]], list("aaddgg"))

    def test_remain_unavailable(self):
        for key, expected in {"alias":"RECONCILE_ORIGINS", "no_solo":"NO_SOLO_COMPARISON",
                              "repeat":"UNKNOWN", "stale":"UNKNOWN", "stopped":"STOP",
                              "critical":"KEEP_SOLO", "capacity":"UNKNOWN"}.items():
            with self.subTest(key=key):
                self.assertEqual(self.out[key], expected)

    def test_no_truncation(self):
        self.assertEqual(self.out["max_options"], 4096)
        self.assertEqual(self.out["overflow"], "UNKNOWN")
