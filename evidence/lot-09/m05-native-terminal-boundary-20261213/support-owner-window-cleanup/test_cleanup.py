"""Exact M05 cleanup excerpt, local doubles only. No shell, systemd or network calls."""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace

HERE=Path(__file__).resolve().parent
OLD=(HERE/'old_tail.py.txt').read_text()
NEW=(HERE/'new_tail.py.txt').read_text()

def check_pin():
    raw=OLD.encode('utf-8'); h=2166136261
    for b in raw:h=((h^b)*16777619)&0xffffffff
    assert (len(raw),h)==(1517,0x9f231250)
    print('SOURCE_EXCERPT',len(raw),hex(h),hashlib.sha256(raw).hexdigest(),flush=True)


def run(tail, *, faults=(), attempted=True, check_global=False):
    events=[]
    active={n:True for n in ('serve','sock','proxy','gateway')}
    shield=[not attempted]
    with tempfile.TemporaryDirectory(prefix='cleanup-double-') as name:
        owner=Path(name); temp=owner/'fixture';temp.mkdir(); path=temp/'socket'
        def stopunit(n):
            events.append('stop:'+n)
            if n in faults:raise subprocess.TimeoutExpired(['synthetic'],8)
            active[n]=False
        def state(n,k):return 'active' if active[n] else 'inactive'
        def get(*a):
            events.append('prefs')
            if 'prefs' in faults:raise OSError('synthetic')
            return {'ShieldsUp':shield[0]}
        def verify_transport(p,expected,shield:bool):
            events.append('verify')
            assert not expected and shield and state('serve','ActiveState')=='inactive' and globals_shield[0]
            if 'verify' in faults:raise OSError('synthetic')
        globals_shield=shield
        def fake_run(args,**kw):
            if args[0]=='synthetic-ts':
                events.append('restore')
                if 'restore' in faults:raise subprocess.TimeoutExpired(args,5)
                shield[0]=True
            else:events.append('ps')
            return SimpleNamespace(returncode=1,stdout='',stderr='')
        def wait(**kw):
            events.append('wait')
            if 'wait' in faults:raise OSError('synthetic')
        def guard():
            events.append('guard')
            if 'guard' in faults:raise RuntimeError('synthetic')
        ns=dict(stopunit=stopunit,state=state,get=get,verify_transport=verify_transport,
                subprocess=SimpleNamespace(run=fake_run,TimeoutExpired=subprocess.TimeoutExpired,DEVNULL=-1),
                serveunit='serve',sockunit='sock',proxy='proxy',unit='gateway',proc=SimpleNamespace(wait=wait),
                TS='synthetic-ts',os=os,shutil=shutil,json=json,temp=temp,path=path,owner_root=owner,
                attempted=attempted,window_opened=attempted,close_verified=False,success=True,observed={},guard=guard)
        error=None
        with contextlib.redirect_stdout(io.StringIO()):
            try:
                exec(compile('try:\n pass\n'+tail,'cleanup_excerpt','exec'),ns)
                if check_global:
                    exec('assert success and window_opened and close_verified and cleanup and not cleanup_fault',ns)
            except Exception as e:error=type(e).__name__
        p=owner/'terminal.json'
        receipt=json.loads(p.read_bytes()) if p.is_file() else None
        return events,receipt,error,temp.exists(),shield[0]


class TestCleanup(unittest.TestCase):
    def test_old_serve_timeout_skips_rollback(self):
        events,receipt,error,remains,shield=run(OLD,faults=('serve',))
        self.assertEqual(events,['stop:serve']);self.assertIsNone(receipt)
        self.assertEqual(error,'TimeoutExpired');self.assertTrue(remains);self.assertFalse(shield)
    def test_new_serve_timeout_restores_and_continues(self):
        events,r,error,remains,shield=run(NEW,faults=('serve',))
        self.assertIsNone(error);self.assertTrue(shield);self.assertTrue(remains)
        self.assertIn('restore',events);self.assertIn('stop:gateway',events);self.assertIn('wait',events)
        self.assertTrue(r['cleanup_attempt_error']);self.assertFalse(r['transport_closed_verified']);self.assertFalse(r['cleanup'])
    def test_prefs_failure_restores_without_assuming_read(self):
        events,r,error,remains,shield=run(NEW,faults=('prefs',))
        self.assertIn('restore',events);self.assertTrue(shield);self.assertTrue(r['cleanup']);self.assertFalse(remains)
    def test_restore_failure_still_stops_other_units(self):
        events,r,error,remains,shield=run(NEW,faults=('restore',))
        self.assertFalse(shield);self.assertIn('stop:gateway',events);self.assertTrue(r['cleanup_attempt_error']);self.assertFalse(r['cleanup'])
    def test_proxy_timeout_continues(self):
        events,r,error,remains,shield=run(NEW,faults=('proxy',))
        self.assertIn('stop:gateway',events);self.assertIn('wait',events);self.assertTrue(r['cleanup_attempt_error']);self.assertFalse(r['cleanup'])
    def test_wait_failure_preserves_terminal(self):
        events,r,error,remains,shield=run(NEW,faults=('wait',))
        self.assertTrue(r['cleanup_attempt_error']);self.assertTrue(r['cleanup']);self.assertTrue(r['transport_closed_verified']);self.assertFalse(remains)
    def test_wait_fault_never_passes_global(self):
        events,r,error,remains,shield=run(NEW,faults=('wait',),check_global=True)
        self.assertEqual(error,'AssertionError');self.assertTrue(r['cleanup_attempt_error']);self.assertTrue(r['cleanup'])
    def test_verification_failure_never_claims_closure(self):
        events,r,error,remains,shield=run(NEW,faults=('verify',))
        self.assertFalse(r['cleanup']);self.assertFalse(r['transport_closed_verified']);self.assertTrue(remains)
    def test_unattempted_does_not_change_shields(self):
        events,r,error,remains,shield=run(NEW,attempted=False)
        self.assertNotIn('restore',events);self.assertTrue(r['cleanup']);self.assertTrue(shield)
    def test_nominal(self):
        events,r,error,remains,shield=run(NEW,check_global=True)
        self.assertIsNone(error);self.assertTrue(r['cleanup']);self.assertTrue(r['transport_closed_verified']);self.assertFalse(r['cleanup_attempt_error']);self.assertFalse(remains)

if __name__=='__main__':
    print('PRIMARY',os.getpid(),sys.version.split()[0],flush=True);check_pin();unittest.main(verbosity=2)
