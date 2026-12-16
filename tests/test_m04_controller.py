"""Controller wiring DEV: actual local Git/fixture gh processes, no network/token."""
import json
import sys
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from jarvis.core import Refusal
from jarvis.github_document import GhReadOnlyGet, GitHubDocumentReader
from jarvis.hermes_document import document_result
from jarvis.m04_controller import (guarded_document_controller,
                                   guarded_document_controller_from_lease_scope)
import test_m04_github_reader as reader_fixture

class ControllerTests(unittest.TestCase):
    def setUp(self):
        f=reader_fixture.GitHubReaderTests("test_exact_membership_and_pagination")
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.f=f
        f.reader.read_document(f.grant,f.path)
        objects={ep:f.get(ep) for ep in list(dict.fromkeys(f.calls))}
        self.marker=f.root/"actual-gh-calls"
        self.exe=f.root/"gh-synthetic"
        self.home=f.root/"private-home";self.home.mkdir(mode=0o700);(self.home/"gh").mkdir(mode=0o700)
        self.exe.write_text("#!"+sys.executable+"\nimport sys,json,pathlib,os\n"
            +"objects="+repr(objects)+"\n"
            +"assert sys.argv[1:6]==['api','--hostname','github.com','--method','GET']\n"
            +"assert os.environ.get('GH_TOKEN')=='synthetic-only'\n"
            +"with pathlib.Path("+repr(str(self.marker))+").open('a') as f:f.write(sys.argv[-1]+'\\n')\n"
            +"print(json.dumps(objects[sys.argv[-1]]))\n")
        self.exe.chmod(0o700)
        self.args={"path":f.path,"commit":f.commit,"find_many":["BLOCK_LATE","not-present"]}
        self.options=dict(repo="fixture/project",grant=f.grant,gh=self.exe,home=self.home,
                          token="synthetic-only",max_calls=12,wall_seconds=20,timeout=4)
        self.addCleanup(lambda:self.assertEqual(f.git("status","--porcelain"),b""))
    def calls(self):
        return self.marker.read_text().splitlines() if self.marker.exists() else []
    def test_original_pre_get_refusal_is_not_sticky_and_candidate_is(self):
        f=self.f
        state=[False]
        raw=lambda:state[0]
        get=GhReadOnlyGet("fixture/project",self.exe,self.home,"synthetic-only",
                          max_calls=12,wall_seconds=20,timeout=4,is_running=raw)
        reader=GitHubDocumentReader("fixture/project",f.grant.project,get)
        with self.assertRaisesRegex(Refusal,"^DOCUMENT_REVOKED$"):
            document_result(f.grant,self.args,reader.read_document,raw)
        self.assertEqual(self.calls(),[])
        state[0]=True
        self.assertEqual(document_result(f.grant,self.args,reader.read_document,raw)["source_blob"],f.blob)
        self.assertEqual(len(self.calls()),7)
        print("OBSERVED_UNLATCHED_COMPOSITION_REOPENS_AFTER_PRE_GET_REFUSAL",flush=True)
        self.marker.unlink()
        with guarded_document_controller(**self.options,is_running=raw) as (read,running):
            state[0]=False
            with self.assertRaisesRegex(Refusal,"^DOCUMENT_REVOKED$"):read(f.grant,self.args)
            state[0]=True
            self.assertFalse(running())
            with self.assertRaisesRegex(Refusal,"^DOCUMENT_REVOKED$"):read(f.grant,self.args)
        self.assertEqual(self.calls(),[])
        print("PASS_SHARED_LATCH_PRE_GET_ZERO_CHILDREN",flush=True)
    def test_nominal_scope_and_escaped_callbacks_after_close(self):
        f=self.f
        with guarded_document_controller(**self.options,is_running=lambda:True) as (read,running):
            wrong=replace(f.grant,project="other-project")
            with self.assertRaisesRegex(Refusal,"^DOCUMENT_REQUEST_SCOPE$"):read(wrong,self.args)
            with self.assertRaisesRegex(Refusal,"^DOCUMENT_REQUEST_SCOPE$"):
                read(f.grant,dict(self.args,path="other.md"))
            self.assertEqual(self.calls(),[])
            out=read(f.grant,self.args)
            self.assertEqual(out["source_blob"],f.blob)
            self.assertEqual([x["matching_lines"] for x in out["searches"]],[1,0])
            self.assertEqual(len(self.calls()),7)
        self.assertFalse(running())
        with self.assertRaisesRegex(Refusal,"^DOCUMENT_REVOKED$"):read(f.grant,self.args)
        self.assertEqual(len(self.calls()),7)
        print("PASS_SCOPE_NOMINAL_7_CHILDREN_AND_CLOSED_CALLBACKS",flush=True)
    def test_invalid_or_unknown_guard_never_falls_back(self):
        def broken():raise RuntimeError("PRIVATE_SYNTHETIC_GUARD")
        for guard in (None,False,lambda:1,lambda:None,lambda:False,broken):
            with self.subTest(guard=type(guard).__name__),self.assertRaises(Refusal) as err:
                with guarded_document_controller(**self.options,is_running=guard):self.fail("admitted")
            self.assertNotIn("PRIVATE_SYNTHETIC_GUARD",str(err.exception))
        self.assertEqual(self.calls(),[])
        print("PASS_INVALID_UNKNOWN_GUARDS_ZERO_CHILDREN",flush=True)
    def test_external_guard_observed_false_on_poll_revokes_reader(self):
        state=[True]
        with guarded_document_controller(**self.options,is_running=lambda:state[0]) as (read,running):
            state[0]=False
            self.assertFalse(running())
            state[0]=True
            self.assertFalse(running())
            with self.assertRaisesRegex(Refusal,"^DOCUMENT_REVOKED$"):read(self.f.grant,self.args)
        self.assertEqual(self.calls(),[])
        print("PASS_SHARED_LATCH_EXTERNAL_POLL",flush=True)


    def test_m03_lease_scope_adapter_binds_project_and_revokes(self):
        state=[True]
        scope=SimpleNamespace(project=self.f.grant.project,is_running=lambda:state[0])
        with guarded_document_controller_from_lease_scope(
                **self.options,lease_scope=scope) as (read,running):
            out=read(self.f.grant,self.args)
            self.assertEqual(out["source_blob"],self.f.blob)
            self.assertEqual(len(self.calls()),7)
            state[0]=False
            self.assertFalse(running())
            state[0]=True
            with self.assertRaisesRegex(Refusal,"^DOCUMENT_REVOKED$"):
                read(self.f.grant,self.args)
        self.assertEqual(len(self.calls()),7)
        print("PASS_M03_LEASE_SCOPE_PROJECT_BOUND_POLL_AND_REVOCATION",flush=True)

    def test_m03_lease_scope_mismatch_or_malformed_refuses_before_child(self):
        invalid=(
            SimpleNamespace(project="other-project",is_running=lambda:True),
            SimpleNamespace(project=self.f.grant.project,is_running=None),
            object(),
        )
        for scope in invalid:
            with self.subTest(scope=type(scope).__name__),self.assertRaisesRegex(
                    Refusal,"^DOCUMENT_CONTROLLER_SCOPE_INVALID$"):
                with guarded_document_controller_from_lease_scope(
                        **self.options,lease_scope=scope):
                    self.fail("admitted")
        self.assertEqual(self.calls(),[])
        print("PASS_M03_LEASE_SCOPE_INVALID_PROJECT_OR_POLL_ZERO_CHILDREN",flush=True)

if __name__=="__main__":
    unittest.main()
