import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import unittest

from dev.m04 import test_bound_tool_advice as support
from dev.m04.bound_advice_checkpoint import checkpoint_bytes,recover_session,recover_view
from dev.m04.bound_tool_advice import project_for_recipient
from jarvis.core import Refusal,canonical


@unittest.skipUnless(os.name=="posix","needs POSIX SIGKILL of the fixture child")
class CompanionAfterWriterExit(unittest.TestCase):
    def setUp(self):
        self.case=support.JustificationFromTheSameRead()
        self.addCleanup(self.case.doCleanups)
        self.companion,self.pins=self.case.bundle("contradiction")
        self.readback=self.case.outer.copy()
        self.raw=checkpoint_bytes(self.companion,**self.pins,may_checkpoint=lambda:True)

    def dead_writer(self, directory, *, torn=False):
        target=Path(directory)/"companion.checkpoint"
        code=("""
import os,signal,sys
data=sys.stdin.buffer.read()
data=data[:len(data)//2] if sys.argv[2]=="torn" else data
fd=os.open(sys.argv[1],os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
with os.fdopen(fd,"wb") as out:
    out.write(data)
    out.flush()
    os.fsync(out.fileno())
os.kill(os.getpid(),signal.SIGKILL)
""")
        run=subprocess.run([sys.executable,"-B","-c",code,str(target),"torn" if torn else "full"],
                           input=self.raw,capture_output=True,timeout=10)
        self.assertEqual(run.returncode,-signal.SIGKILL)
        self.assertFalse(target.stat().st_mode & 0o077)
        # Reopening in this durable process is independent from the dead writer.
        return target.read_bytes()

    def test_exact_view_survives_writer_before_new_reader_without_source(self):
        # Remove every temporary repository used by the earlier fixture.
        self.case.doCleanups()
        with tempfile.TemporaryDirectory() as tmp:
            reopened=self.dead_writer(tmp)
            self.assertEqual(reopened,self.raw)
            actual=recover_view(reopened,read_current_result=lambda:self.readback,**self.pins)
        self.assertEqual(actual,project_for_recipient(self.companion,**self.pins))
        self.assertEqual(actual["decision"],"ABSTENTION_SUR_PREUVES_CONTRADICTOIRES")
        self.assertNotIn(self.pins["trusted_receipt_sha256"],canonical(actual))

    def test_crash_with_partial_checkpoint_does_not_restore(self):
        with tempfile.TemporaryDirectory() as tmp:
            partial=self.dead_writer(tmp,torn=True)
            with self.assertRaises(Refusal):
                recover_view(partial,read_current_result=lambda:self.readback,**self.pins)

    def test_reopened_bytes_cannot_replace_current_authorization_or_receipt(self):
        wrong=dict(self.readback,receipt_sha256="a"*64)
        not_done=dict(self.readback,status="BLOCK")
        for r in (wrong,not_done,None):
            with self.assertRaises(Refusal):
                recover_view(self.raw,read_current_result=lambda:r,**self.pins)
        with self.assertRaises(Refusal):
            recover_view(self.raw,read_current_result=lambda:self.readback,
                         **{**self.pins,"may_release":lambda:False})
        with self.assertRaises(Refusal):
            checkpoint_bytes(self.companion,**self.pins,may_checkpoint=lambda:False)

    def test_citation_resolver_rechecks_readback_after_the_claim_is_selected(self):
        readings=iter([self.readback]*3+[dict(self.readback,status="BLOCK")])
        _,resolve=recover_session(self.raw,read_current_result=lambda:next(readings),**self.pins)
        # Two authorized readbacks open the view. A third admits the citation's
        # opening. When revocation appears before return, no claim escapes.
        with self.assertRaises(Refusal):
            resolve("E04",1)

    def test_citation_is_one_factual_claim_and_retained_view_is_not_access(self):
        _,resolve=recover_session(self.raw,read_current_result=lambda:self.readback,**self.pins)
        self.assertEqual(resolve("E04",1)["constat"],"FAIL")
        with self.assertRaises(Refusal):
            resolve("E04",18)
        self.case.open=False
        with self.assertRaises(Refusal):
            resolve("E04",1)
