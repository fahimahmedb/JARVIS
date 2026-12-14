"""M04 guarded GET transport DEV. Real local child processes, no real GitHub or token."""
import importlib.util
import json
import os
import pathlib
import sys
import threading
import time
import unittest
from jarvis.core import Refusal
from jarvis.github_document import GhReadOnlyGet, GitHubDocumentReader
from jarvis.hermes_document import document_result
from test_m04_github_reader import GhGetTests, GitHubReaderTests

ENDPOINT="repos/fixture/project/git/ref/heads/main"

class GuardTests(unittest.TestCase):
    def setUp(self):
        self.f=GhGetTests("test_concrete_command_get_only_and_explicit_env")
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()
        self.marker=self.f.root/"child-pid"
    def transport(self, body, guard, timeout=4):
        self.f.executable(body)
        return GhReadOnlyGet("fixture/project",self.f.exe,self.f.home,"synthetic-only",
                             max_calls=8,wall_seconds=12,timeout=timeout,is_running=guard)
    def test_strict_false_exception_and_sticky_refusal_before_spawn(self):
        state=[False]
        get=self.transport("raise AssertionError('must not launch')\n",lambda:state[0])
        with self.assertRaisesRegex(Refusal,"^GH_CONTROLLER_REVOKED$"):get(ENDPOINT)
        state[0]=True
        with self.assertRaisesRegex(Refusal,"^GH_CONTROLLER_REVOKED$"):get(ENDPOINT)
        self.assertEqual(get._remaining,8)
        self.assertFalse(self.marker.exists())
        for fn in (lambda:1,lambda:None):
            get=self.transport("raise AssertionError('must not launch')\n",fn)
            with self.assertRaisesRegex(Refusal,"^GH_CONTROLLER_REVOKED$"):get(ENDPOINT)
        def broken():raise RuntimeError("PRIVATE_SYNTHETIC_GUARD")
        get=self.transport("raise AssertionError('must not launch')\n",broken)
        with self.assertRaisesRegex(Refusal,"^GH_CONTROLLER_REVOKED$") as err:get(ENDPOINT)
        self.assertIsNone(err.exception.__context__)
        with self.assertRaisesRegex(Refusal,"GH_CONTROLLER_CONFIG_INVALID"):
            GhReadOnlyGet("fixture/project",self.f.exe,self.f.home,"synthetic-only",
                          max_calls=1,wall_seconds=12,is_running=1)
    def test_kills_child_on_observed_stop_with_and_without_stdout_eof(self):
        for close_stdout in (False,True):
            with self.subTest(eof=close_stdout):
                self.marker.unlink(missing_ok=True)
                body=("import os,pathlib,time\n"
                      + ("os.close(1)\n" if close_stdout else "")
                      + "pathlib.Path("+repr(str(self.marker))+").write_text(str(os.getpid()))\n"
                      + "time.sleep(10)\n")
                # The marker is written only after the actual child starts. It is
                # a synthetic signal, not the native authority used in production.
                running=lambda:not self.marker.exists()
                get=self.transport(body,running)
                start=time.monotonic()
                with self.assertRaisesRegex(Refusal,"^GH_CONTROLLER_REVOKED$"):get(ENDPOINT)
                elapsed=time.monotonic()-start
                pid=int(self.marker.read_text())
                self.assertLess(elapsed,2.0)
                with self.assertRaises(ProcessLookupError):os.kill(pid,0)
                self.marker.unlink()
                with self.assertRaisesRegex(Refusal,"^GH_CONTROLLER_REVOKED$"):get(ENDPOINT)
                self.assertFalse(self.marker.exists())
                print("STOP_CHILD_REAPED",close_stdout,round(elapsed,6),flush=True)
    def test_nominal_guard_and_timeout_not_extended(self):
        get=self.transport("print('{}')\n",lambda:True)
        self.assertEqual(get(ENDPOINT),{})
        get=self.transport("import time;time.sleep(10)\n",lambda:True,timeout=0.25)
        start=time.monotonic()
        with self.assertRaisesRegex(Refusal,"^GH_GET_TIMEOUT$"):get(ENDPOINT)
        self.assertLess(time.monotonic()-start,2.0)

class SweepTests(unittest.TestCase):
    def test_original_extra_gets_after_stop_and_candidate_blocks(self):
        f=GitHubReaderTests("test_exact_membership_and_pagination")
        self.addCleanup(f.doCleanups);f.setUp()
        doc=f.reader.read_document(f.grant,f.path)
        objects={endpoint:f.get(endpoint) for endpoint in list(dict.fromkeys(f.calls))}
        count=f.root/"actual-gh-calls"
        exe=f.root/"gh-synthetic"
        exe.write_text("#!"+sys.executable+"\nimport sys,json,pathlib\n"
            +"objects="+repr(objects)+"\n"
            +"with pathlib.Path("+repr(str(count))+").open('a') as f:f.write(sys.argv[-1]+'\\n')\n"
            +"print(json.dumps(objects[sys.argv[-1]]))\n")
        exe.chmod(0o700)
        home=f.root/"private-home";home.mkdir(mode=0o700);(home/"gh").mkdir(mode=0o700)
        spec=importlib.util.spec_from_file_location("jarvis._original_transport",
                    pathlib.Path(__file__).resolve().parents[1]/"original_transport.py")
        original=importlib.util.module_from_spec(spec);spec.loader.exec_module(original)
        for cls,guarded in ((original.GhReadOnlyGet,False),(GhReadOnlyGet,True)):
            count.unlink(missing_ok=True)
            running=[True];calls=[0]
            options={"max_calls":12,"wall_seconds":15,"timeout":2}
            if guarded:options["is_running"]=lambda:running[0]
            transport=cls("fixture/project",exe,home,"synthetic-only",**options)
            def get(endpoint):
                v=transport(endpoint)
                calls[0]+=1
                if calls[0]==1:running[0]=False
                return v
            reader=GitHubDocumentReader("fixture/project",f.grant.project,get)
            args={"path":f.path,"commit":f.commit,"find":"BLOCK_LATE"}
            with self.assertRaisesRegex(Refusal,"DOCUMENT_REVOKED|GH_CONTROLLER_REVOKED"):
                document_result(f.grant,args,reader.read_document,lambda:running[0])
            actual=count.read_text().splitlines()
            self.assertEqual(len(actual),1 if guarded else 7)
            print("SWEEP_AFTER_STOP", "candidate" if guarded else "original",len(actual)-1,
                  "TOTAL",len(actual),"NO_PUBLISHED_RESULT",flush=True)
        self.assertEqual(f.git("status","--porcelain"),b"")
