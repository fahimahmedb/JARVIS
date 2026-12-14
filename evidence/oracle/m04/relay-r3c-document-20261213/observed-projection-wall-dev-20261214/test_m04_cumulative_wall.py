"""M04 DEV: real local children, cumulative transport wall, no GitHub/model/host."""
import json
import os
import sys
import shlex
import tempfile
import time
import unittest
from pathlib import Path
from jarvis.core import Refusal
from jarvis.github_document import GhReadOnlyGet

ENDPOINT = "repos/fixture/project/git/ref/heads/main"

class CumulativeWall(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="m04-wall-fixture-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.home = self.root / "home"; self.home.mkdir(mode=0o700)
        (self.home / "gh").mkdir(mode=0o700)
        self.calls = self.root / "calls.jsonl"
        self.exe = self.root / "fixture-gh"
        self.exe.write_text("#!/bin/sh\n" +
            "set -eu\n" +
            "[ \"$GH_TOKEN\" = synthetic-only ]\n" +
            "[ \"$#\" = 10 ]\n" +
            "[ \"$*\" = 'api --hostname github.com --method GET --header Accept: application/vnd.github+json --header X-GitHub-Api-Version: 2022-11-28 " + ENDPOINT + "' ]\n" +
            "p=" + shlex.quote(str(self.calls)) + "\n" +
            "prior=0; if [ -e \"$p\" ]; then prior=1; fi\n" +
            "printf '{\"pid\":%s,\"prior\":%s}\\n' \"$$\" \"$prior\" >> \"$p\"\n" +
            "if [ \"$prior\" = 1 ]; then exec /bin/sleep 20; fi\n" +
            "printf '{\"synthetic\":true}\\n'\n",encoding="utf-8")
        self.exe.chmod(0o700)

    def children(self):
        return [json.loads(l) for l in self.calls.read_text().splitlines()] if self.calls.exists() else []

    def gone(self):
        for row in self.children():
            with self.assertRaises(ProcessLookupError): os.kill(row["pid"],0)

    def transport(self,wall):
        return GhReadOnlyGet("fixture/project",self.exe,self.home,"synthetic-only",
            max_calls=4,wall_seconds=wall,timeout=8,is_running=lambda:True)

    def test_idle_between_gets_consumes_wall_even_with_calls_remaining(self):
        get = self.transport(2.5)
        self.assertEqual(get(ENDPOINT),{"synthetic":True})
        self.assertEqual(len(self.children()),1)
        self.assertEqual(get._remaining,3)
        deadline=get._wall_deadline
        time.sleep(max(0,deadline-time.monotonic())+0.03)
        with self.assertRaisesRegex(Refusal,"GH_CALL_BUDGET_EXHAUSTED"): get(ENDPOINT)
        self.assertEqual(get._remaining,3)
        self.assertEqual(get._wall_deadline,deadline)
        self.assertEqual(len(self.children()),1);self.gone()
        print("PASS_IDLE_COUNTS_NO_SECOND_CHILD remaining_calls=3",flush=True)

    def test_remaining_wall_shortens_second_get_timeout_and_reaps_child(self):
        get=self.transport(4.0)
        self.assertEqual(get(ENDPOINT),{"synthetic":True})
        deadline=get._wall_deadline
        # Deliberate gap represents other work; not a model latency measurement.
        time.sleep(0.35)
        before=time.monotonic();remaining=deadline-before
        self.assertGreater(remaining,0.25)
        self.assertLess(remaining,get._timeout)
        with self.assertRaisesRegex(Refusal,"GH_GET_TIMEOUT"):get(ENDPOINT)
        elapsed=time.monotonic()-before
        self.assertGreaterEqual(elapsed,remaining-0.03)
        self.assertLess(elapsed,get._timeout)
        self.assertEqual(get._wall_deadline,deadline)
        self.assertEqual(get._remaining,2)
        self.assertEqual(len(self.children()),2);self.gone()
        with self.assertRaisesRegex(Refusal,"GH_CALL_BUDGET_EXHAUSTED"):get(ENDPOINT)
        self.assertEqual(len(self.children()),2)
        print("PASS_REMAINING_WALL_CUTS_SECOND_GET", "remaining=%.6f"%remaining,
              "elapsed=%.6f"%elapsed,"per_call_timeout=8 remaining_calls=2 CHILDREN_GONE",flush=True)

if __name__ == "__main__":
    print("PRIMARY_PID",os.getpid(),"PYTHON",sys.version.split()[0],flush=True)
    unittest.main(verbosity=2)
