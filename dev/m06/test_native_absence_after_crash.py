"""M06 independent copy diagnosis after real cuts in M03's synthetic worker.

Use the published M03 synthetic crash child (no change to its behavior);
only the temporary fixture controller reopens the isolated test database to
produce a closed copy. The M06 diagnostic never opens that active Store.
"""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from dev.m06.native_absence_backup import inspect
from jarvis.core import Store
from tests.test_m03_controlled_negative_crash import CHILD


class NegativeCrashCopy(unittest.TestCase):
    def no_audience_output_then_snapshot(self, cut):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root=Path(temp.name)
        child=subprocess.run([sys.executable,"-B","-S","-c",CHILD,str(root),cut],
                             capture_output=True,timeout=12,check=False)
        self.assertEqual((child.returncode,child.stdout,child.stderr),
                         (81 if cut=="before" else 82,b"",b""))
        raw=root/"isolated.sqlite"
        target=root/"historical-copy.sqlite"
        with Store(raw,root/"isolated-cache") as controller:
            state=controller.status()
            self.assertEqual(state["receipts"],[])
            task=state["tasks"][0]["id"]
            self.assertEqual(state["tasks"][0]["attempts"],1)
            controller.backup(target)
        before=target.read_bytes()
        result=inspect(target,project="alpha",task_id=task)
        self.assertEqual(target.read_bytes(),before)
        self.assertFalse(result["authority_granted"] or result["resume_allowed"])
        return root,target,task,result

    def test_precommit_crash_cannot_make_zero_in_copy(self):
        root,_,_,proof=self.no_audience_output_then_snapshot("before")
        self.assertEqual(proof["status"],"NO_CLASSIFIABLE_NEGATIVE_OBSERVATION")
        self.assertNotIn("literal_matches",proof)
        self.assertFalse((root/"controller-anchor.txt").exists())

    def test_committed_crash_can_be_diagnosed_without_using_retained_pin(self):
        root,target,task,proof=self.no_audience_output_then_snapshot("after")
        self.assertEqual(proof["status"],"HISTORICAL_ABSENCE_LOCALLY_CONSISTENT_UNATTESTED")
        self.assertIsNone(proof["independent_pin_matched"])
        self.assertEqual((proof["paths"],proof["literals_checked"],proof["literal_matches"]),(1,1,0))
        pin=(root/"controller-anchor.txt").read_text(encoding="ascii")
        self.assertEqual(proof["report_sha256"],pin)
        authenticated_contents=inspect(target,project="alpha",task_id=task,expected_report_sha256=pin)
        self.assertTrue(authenticated_contents["independent_pin_matched"])
        self.assertEqual(authenticated_contents["task_finish"],"NOT_EXECUTED")


if __name__=="__main__":
    unittest.main()
