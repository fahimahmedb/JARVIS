"""M04 DEV: no successful GET result after observed per-call/wall expiry.
Real local fixture child; injected monotonic clock/slow boundary, no host/network.
Run in private scratch: python -I -B test_m04_delivery_deadline.py baseline|candidate
"""
import hashlib
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT=Path(__file__).resolve().parent
PINS={
    'jarvis/core.py':'76fe599561f0851e8a6d5b000351993bc285b878',
    'jarvis/model.py':'1f5a3400e000b6f82f0b2fe34ac5795327ada287',
    'jarvis/memory.py':'2d42abdd3ebac3e59a817337751dfb36531f7a57',
    'baseline/github_document_pre_delivery.py':'468d24a94b6ed141948de29dc3d2732db7948b17',
}
CHECK='        if time.monotonic()>=deadline:\n            raise Refusal("GH_GET_TIMEOUT")\n'
AFTER_CLEANUP='            p.stdout.close()\n        try:\n            obj=strict_json(out)\n'
BEFORE_RETURN='        self._check_running()\n        return obj\n'

def blob(data):
    return hashlib.sha1(f'blob {len(data)}\0'.encode()+data).hexdigest()

assert sys.flags.isolated and sys.dont_write_bytecode and __debug__
assert sys.argv[1:] in (['baseline'],['candidate'])
mode=sys.argv.pop()
for path,pin in PINS.items():
    raw=(ROOT/path).read_bytes()
    assert blob(raw)==pin,path
    print('PIN',path,pin,flush=True)
old=(ROOT/'baseline/github_document_pre_delivery.py').read_text()
assert old.count(AFTER_CLEANUP)==1 and old.count(BEFORE_RETURN)==1
candidate=old.replace(AFTER_CLEANUP,'            p.stdout.close()\n'+CHECK+'        try:\n            obj=strict_json(out)\n').replace(BEFORE_RETURN,'        self._check_running()\n'+CHECK+'        return obj\n')
actual=(ROOT/'jarvis/github_document.py').read_bytes()
assert actual==(old if mode=='baseline' else candidate).encode()
print('SUBJECT',mode,blob(actual),flush=True)
compile(actual,'jarvis/github_document.py','exec')
sys.path.insert(0,str(ROOT))
import jarvis.github_document as subject
from jarvis.core import Refusal

ENDPOINT='repos/fixture/project/git/ref/heads/main'
COMMAND=['api','--hostname','github.com','--method','GET','--header','Accept: application/vnd.github+json','--header','X-GitHub-Api-Version: 2022-11-28',ENDPOINT]
class Clock:
    def __init__(self): self.now=100.0
    def monotonic(self): return self.now

class Delivery(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(prefix='m04-delivery-fixture-')
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name).resolve()
        self.home=self.root/'home'; self.home.mkdir(mode=0o700); (self.home/'gh').mkdir(mode=0o700)
        self.exe=self.root/'fixture-gh'
        self.exe.write_text('#!/bin/sh\nset -eu\n[ "$GH_TOKEN" = synthetic-only ]\nprintf \'{"synthetic":true}\\n\'\n')
        self.exe.chmod(0o700)
        self.children=[]
        self.addCleanup(self.reap)
        self.real_parse=subject.strict_json
        self.parses=0

    def reap(self):
        for p in self.children:
            if p.poll() is None: p.kill(); p.wait(timeout=5)
            if p.stdout is not None: p.stdout.close()

    def instrument(self,clock,parse):
        def popen(args,**kw):
            self.assertEqual(args,[str(self.exe),*COMMAND])
            self.assertEqual(kw['env']['GH_TOKEN'],'synthetic-only')
            p=subprocess.Popen(args,**kw); self.children.append(p); return p
        return patch.multiple(subject,time=clock,strict_json=parse,subprocess=SimpleNamespace(Popen=popen,DEVNULL=subprocess.DEVNULL,PIPE=subprocess.PIPE,TimeoutExpired=subprocess.TimeoutExpired))

    def parser(self,data):
        self.parses+=1
        return self.real_parse(data)

    def make(self,guard,wall=10,timeout=1):
        return subject.GhReadOnlyGet('fixture/project',self.exe,self.home,'synthetic-only',max_calls=3,wall_seconds=wall,timeout=timeout,is_running=guard)

    def outcome(self,get):
        try:
            result=get(ENDPOINT)
        except Refusal as exc:
            result=str(exc)
        self.assertEqual(get._remaining,2)
        self.assertEqual(len(self.children),1)
        self.assertEqual(self.children[0].poll(),0)
        self.assertTrue(self.children[0].stdout.closed)
        with self.assertRaises(ProcessLookupError): os.kill(self.children[0].pid,0)
        return result

    def report(self,label,result):
        print(label,'pid',self.children[0].pid,'result',result,'parses',self.parses,flush=True)

    def test_completed_child_guard_crosses_wall_no_parse(self):
        clock=Clock()
        def guard():
            if self.children and self.children[0].returncode is not None: clock.now=101.0
            return True
        with self.instrument(clock,self.parser):
            result=self.outcome(self.make(guard,wall=1,timeout=5))
            self.report('AFTER_WAIT_WALL',result)
            self.assertEqual(result,'GH_GET_TIMEOUT')
            self.assertEqual(self.parses,0)

    def test_parse_crosses_per_call(self):
        clock=Clock()
        def parse(data):
            obj=self.parser(data); clock.now=101.0; return obj
        with self.instrument(clock,parse):
            result=self.outcome(self.make(lambda: True))
            self.report('PARSE_EQUAL_DEADLINE',result)
            self.assertEqual(result,'GH_GET_TIMEOUT')
            self.assertEqual(self.parses,1)

    def test_final_guard_crosses_per_call(self):
        clock=Clock()
        def guard():
            if self.parses: clock.now=101.1
            return True
        with self.instrument(clock,self.parser):
            result=self.outcome(self.make(guard))
            self.report('FINAL_GUARD_LATE',result)
            self.assertEqual(result,'GH_GET_TIMEOUT')
            self.assertEqual(self.parses,1)

    def test_real_monotonic_parser_crosses_wall(self):
        deadline=None
        def parse(data):
            obj=self.parser(data)
            time.sleep(max(0,deadline-time.monotonic())+.02)
            return obj
        with self.instrument(time,parse):
            get=self.make(lambda: True,wall=4,timeout=8)
            deadline=get._wall_deadline
            result=self.outcome(get)
            self.report('REAL_PARSE_LATE',result)
            self.assertEqual(result,'GH_GET_TIMEOUT')
            self.assertEqual(self.parses,1)

    def test_nominal_and_revocation_priority(self):
        clock=Clock()
        with self.instrument(clock,self.parser):
            result=self.outcome(self.make(lambda: True))
            self.report('NOMINAL',result)
            self.assertEqual(result,{'synthetic':True})
            self.assertEqual(self.parses,1)

    def test_revocation_at_final_guard_has_priority(self):
        clock=Clock(); checks=0
        def guard():
            nonlocal checks
            checks+=1
            if self.parses: clock.now=101.0; return False
            return True
        with self.instrument(clock,self.parser):
            get=self.make(guard)
            result=self.outcome(get)
            self.report('STOP_PRIORITY',result)
            self.assertEqual(result,'GH_CONTROLLER_REVOKED')
            n=checks
            with self.assertRaisesRegex(Refusal,'^GH_CONTROLLER_REVOKED$'): get(ENDPOINT)
            self.assertEqual(checks,n)
            self.assertEqual(len(self.children),1)
            self.assertEqual(get._remaining,2)

if __name__=='__main__':
    print('PID',os.getpid(),'PYTHON',sys.version.split()[0],flush=True)
    unittest.main(verbosity=2)
