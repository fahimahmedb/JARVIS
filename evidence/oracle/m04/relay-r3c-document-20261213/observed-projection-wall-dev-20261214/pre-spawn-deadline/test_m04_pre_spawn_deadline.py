"""M04 DEV: actual local Popen, deadline crossed in the second authority check.
No network, real gh/PAT, host or model. Synthetic guard and fixture only.
"""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent
PINS = {
    'jarvis/core.py': '76fe599561f0851e8a6d5b000351993bc285b878',
    'jarvis/model.py': '1f5a3400e000b6f82f0b2fe34ac5795327ada287',
    'jarvis/memory.py': '2d42abdd3ebac3e59a817337751dfb36531f7a57',
    'baseline/github_document.py': '222358327cd8f796a91a9e3cd3efea2c7bf838fd',
}
INSERT = ('        # The authority callback may consume the remaining GET/wall time.\n'
          '        # Keep the reserved call charged; never spawn on an observed expiry.\n'
          '        if time.monotonic()>=deadline:\n'
          '            raise Refusal("GH_GET_TIMEOUT")\n')
ANCHOR = '        out=bytearray()\n        self._check_running()\n'

def blob(raw):
    return hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()

assert sys.flags.isolated and sys.dont_write_bytecode and __debug__
assert sys.argv[1:] in (['baseline'], ['candidate'])
mode = sys.argv.pop()
for path, pin in PINS.items():
    raw = (ROOT/path).read_bytes()
    assert blob(raw) == pin, path
    compile(raw, path, 'exec')
    print('PIN', path, pin, flush=True)
old = (ROOT/'baseline/github_document.py').read_text(encoding='utf-8')
assert old.count(ANCHOR)==1
expected = old if mode=='baseline' else old.replace(ANCHOR, ANCHOR+INSERT)
actual = (ROOT/'jarvis/github_document.py').read_bytes()
assert actual==expected.encode('utf-8')
compile(actual, 'jarvis/github_document.py', 'exec')
print('SUBJECT', mode, blob(actual), flush=True)
sys.path.insert(0,str(ROOT))
import jarvis.github_document as subject
from jarvis.core import Refusal

ENDPOINT='repos/fixture/project/git/ref/heads/main'
COMMAND=['api','--hostname','github.com','--method','GET','--header',
         'Accept: application/vnd.github+json','--header',
         'X-GitHub-Api-Version: 2022-11-28',ENDPOINT]

class Clock:
    def __init__(self): self.now=100.0
    def monotonic(self): return self.now

class PreSpawn(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(prefix='m04-pre-spawn-fixture-')
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name).resolve()
        self.home=self.root/'home'; self.home.mkdir(mode=0o700)
        (self.home/'gh').mkdir(mode=0o700)
        self.exe=self.root/'fixture-gh'
        self.exe.write_text('#!/bin/sh\nset -eu\n'
                            '[ "$GH_TOKEN" = synthetic-only ]\n'
                            'printf \'{"synthetic":true}\\n\'\n',encoding='utf-8')
        self.exe.chmod(0o700)
        self.children=[]
        self.addCleanup(self.reap)

    def reap(self):
        for p,_ in self.children:
            if p.poll() is None:
                p.kill(); p.wait(timeout=5)
            if p.stdout is not None: p.stdout.close()

    def instrument(self, clock):
        def popen(args,**kw):
            self.assertEqual(args,[str(self.exe),*COMMAND])
            self.assertEqual(kw['env']['GH_TOKEN'],'synthetic-only')
            at=clock.monotonic()
            p=subprocess.Popen(args,**kw)
            self.children.append((p,at))
            return p
        return patch.multiple(subject,time=clock,subprocess=SimpleNamespace(
            Popen=popen, DEVNULL=subprocess.DEVNULL, PIPE=subprocess.PIPE,
            TimeoutExpired=subprocess.TimeoutExpired))

    def make(self, guard, *, wall, timeout):
        return subject.GhReadOnlyGet('fixture/project',self.exe,self.home,'synthetic-only',
            max_calls=3,wall_seconds=wall,timeout=timeout,is_running=guard)

    def gone(self):
        for p,_ in self.children:
            self.assertIsNotNone(p.poll())
            self.assertTrue(p.stdout.closed)
            with self.assertRaises(ProcessLookupError): os.kill(p.pid,0)

    def expired_case(self, wall, timeout, advance, label):
        c=Clock(); checks=0
        def guard():
            nonlocal checks
            checks+=1
            if checks==2: c.now+=advance
            return True
        with self.instrument(c):
            get=self.make(guard,wall=wall,timeout=timeout)
            d=min(100+wall,100+timeout)
            with self.assertRaisesRegex(Refusal,'^GH_GET_TIMEOUT$'): get(ENDPOINT)
            self.assertGreaterEqual(checks,2)
            self.assertGreaterEqual(c.now,d)
            self.assertEqual(get._remaining,2)  # reservation not refunded
            self.assertEqual(get._wall_deadline,100+wall)
            self.gone()
            print('BOUNDARY',label,'deadline',d,'observed',c.now,
                  'spawned',len(self.children),'pids',[p.pid for p,_ in self.children],
                  'remaining',get._remaining,flush=True)
            self.assertEqual(len(self.children),0,'Popen crossed an already expired deadline')

    def test_wall_expired_after_second_guard(self):
        self.expired_case(1.0,5.0,1.25,'WALL')

    def test_per_call_expired_after_second_guard(self):
        self.expired_case(10.0,1.0,1.0,'PER_CALL_EQUALITY')

    def test_real_clock_guard_crosses_wall(self):
        checks=0; get=None
        def guard():
            nonlocal checks
            checks+=1
            if checks==2:
                time.sleep(max(0,get._wall_deadline-time.monotonic())+0.025)
            return True
        with self.instrument(time):
            get=self.make(guard,wall=0.6,timeout=3.0)
            deadline=get._wall_deadline
            with self.assertRaisesRegex(Refusal,'^GH_GET_TIMEOUT$'):get(ENDPOINT)
            self.assertGreaterEqual(checks,2)
            self.assertGreaterEqual(time.monotonic(),deadline)
            self.assertEqual(get._remaining,2)
            self.gone()
            print('BOUNDARY REAL_MONOTONIC','deadline',round(deadline,6),
                  'after',round(time.monotonic(),6),'spawned',len(self.children),
                  'pids',[p.pid for p,_ in self.children],flush=True)
            self.assertEqual(len(self.children),0)

    def test_live_reservation_before_deadline_and_later_exhaustion(self):
        c=Clock(); checks=0
        def guard():
            nonlocal checks
            checks+=1
            if checks==2: c.now=100.5
            return True
        with self.instrument(c):
            get=self.make(guard,wall=1.0,timeout=2.0)
            self.assertEqual(get(ENDPOINT),{'synthetic':True})
            self.assertEqual(len(self.children),1)
            self.assertLess(self.children[0][1],get._wall_deadline)
            self.gone()
            c.now=101.0
            with self.assertRaisesRegex(Refusal,'^GH_CALL_BUDGET_EXHAUSTED$'):get(ENDPOINT)
            self.assertEqual(get._remaining,2)
            self.assertEqual(len(self.children),1)
            print('NOMINAL_BEFORE_DEADLINE','pid',self.children[0][0].pid,
                  'subsequent_expired_no_child',flush=True)

    def test_revocation_priority_and_stickiness(self):
        c=Clock(); checks=0
        def guard():
            nonlocal checks
            checks+=1
            if checks==2:
                c.now=101.0
                return False
            return True
        with self.instrument(c):
            get=self.make(guard,wall=1.0,timeout=3.0)
            with self.assertRaisesRegex(Refusal,'^GH_CONTROLLER_REVOKED$'):get(ENDPOINT)
            with self.assertRaisesRegex(Refusal,'^GH_CONTROLLER_REVOKED$'):get(ENDPOINT)
            self.assertEqual(checks,2)
            self.assertEqual(get._remaining,2)
            self.assertEqual(len(self.children),0)
            print('REVOCATION_PRIORITY_STICKY',flush=True)

if __name__=='__main__':
    print('PRIMARY_PID',os.getpid(),'PYTHON',sys.version.split()[0],flush=True)
    unittest.main(verbosity=2)
