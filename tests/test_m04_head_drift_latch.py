"""RG02 DEV: an observed HEAD drift invalidates this exact controller/grant.

Real local Git and bounded synthetic gh children. No network, credential,
model, admission or assertion of global atomicity.
"""
import json
import unittest

from jarvis.core import Refusal
from jarvis.hermes_document import bind_document_tool, TOOL_NAME
from jarvis.m04_controller import guarded_document_controller
import test_m04_controller as controller_fixture
from test_m04_projection_controller import NativeDouble, REFUSED


class HeadDriftLatchTests(unittest.TestCase):
    def setUp(self):
        fixture=controller_fixture.ControllerTests("test_nominal_scope_and_escaped_callbacks_after_close")
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.fixture=fixture
        self.f=f=fixture.f
        tree=f.git("rev-parse","HEAD^{tree}").decode().strip()
        self.other=f.git("commit-tree",tree,"-p",f.commit,"-m","synthetic drift").decode().strip()
        self.assertNotEqual(self.other,f.commit)
        self.late=f.root/"late-head"
        self.options={**fixture.options,"max_calls":32,"wall_seconds":60}
        self.addCleanup(self.restore)
        # Reuse the same fixture object map and marker, but every ref GET
        # consults actual local Git. A one-shot flag moves HEAD at the second
        # ref GET (after the blob). All commands stay within the scratch repo.
        original=fixture.exe.read_text()
        old="print(json.dumps(objects[sys.argv[-1]]))"
        self.assertEqual(original.count(old),1)
        extra=(
            "import subprocess\n"
            +"repo="+repr(str(f.repo))+"\n"
            +"env="+repr(f.env)+"\n"
            +"late=pathlib.Path("+repr(str(self.late))+")\n"
            +"marker=pathlib.Path("+repr(str(fixture.marker))+")\n"
            +"other="+repr(self.other)+"\n"
            +"ep=sys.argv[-1]\n"
            +"obj=objects[ep]\n"
            +"if ep.endswith('/ref/heads/main'):\n"
            +"    refs=sum(x.endswith('/ref/heads/main') for x in marker.read_text().splitlines())\n"
            +"    if late.exists() and refs==2:\n"
            +"        subprocess.check_call(['git','-c','protocol.allow=never','update-ref','refs/heads/main',other],cwd=repo,env=env)\n"
            +"        late.unlink()\n"
            +"    head=subprocess.check_output(['git','-c','protocol.allow=never','rev-parse','HEAD'],cwd=repo,env=env).decode().strip()\n"
            +"    obj={'ref':'refs/heads/main','object':{'type':'commit','sha':head}}\n"
            +"print(json.dumps(obj))"
        )
        fixture.exe.write_text(original.replace(old,extra))
    def move(self,commit):
        self.f.git("update-ref","refs/heads/main",commit)
        self.assertEqual(self.f.git("rev-parse","HEAD").decode().strip(),commit)
    def restore(self):
        self.move(self.f.commit)
    def calls(self):
        return self.fixture.calls()
    def read(self,reader):
        return reader(self.f.grant,self.fixture.args)
    def assert_no_reopen(self,reader,running,prior):
        self.restore()
        # Exercise the callback, not just its advertised running flag.
        try:
            row=self.read(reader)
        except Refusal as exc:
            self.assertEqual(str(exc),"DOCUMENT_REVOKED")
        else:
            self.fail("observed drift reopened: blob=%s additional_children=%s" %
                      (row["source_blob"],len(self.calls())-len(prior)))
        self.assertFalse(running())
        self.assertEqual(self.calls(),prior)
    def test_pre_read_drift_latches_after_original_head_restored(self):
        with guarded_document_controller(**self.options,is_running=lambda:True) as (read,running):
            self.move(self.other)
            with self.assertRaisesRegex(Refusal,"^CANONICAL_HEAD_DRIFT$"):
                self.read(read)
            prior=self.calls()
            self.assertEqual(len(prior),1)
            self.assert_no_reopen(read,running,prior)
        print("PASS_PRE_READ_DRIFT_STICKY",flush=True)
    def test_final_head_drift_latches_after_original_head_restored(self):
        self.late.touch()
        with guarded_document_controller(**self.options,is_running=lambda:True) as (read,running):
            with self.assertRaisesRegex(Refusal,"^CANONICAL_HEAD_DRIFT$"):
                self.read(read)
            self.assertEqual(self.f.git("rev-parse","HEAD").decode().strip(),self.other)
            prior=self.calls()
            self.assertEqual(len(prior),7)
            self.assert_no_reopen(read,running,prior)
        print("PASS_FINAL_HEAD_DRIFT_STICKY",flush=True)
    def test_binding_refusal_after_drift_and_restore(self):
        n=NativeDouble()
        scope=str(self.f.root/"session")
        with guarded_document_controller(**self.options,is_running=lambda:True) as (read,running):
            with bind_document_tool(n,scope=scope,grant=self.f.grant,result_reader=read,is_running=running):
                entry=n.snapshot_registration(TOOL_NAME,scope=scope)
                self.assertEqual(json.loads(entry.handler(self.fixture.args))["source_blob"],self.f.blob)
                self.move(self.other)
                self.assertEqual(json.loads(entry.handler(self.fixture.args)),REFUSED)
                prior=self.calls()
                self.assertEqual(len(prior),8)
                self.restore()
                result=json.loads(entry.handler(self.fixture.args))
                self.assertEqual(result,REFUSED, "restored HEAD reopened binding")
                self.assertFalse(running())
                self.assertEqual(self.calls(),prior)
            self.assertIsNone(n.snapshot_registration(TOOL_NAME,scope=scope))
        print("PASS_BINDING_DRIFT_STICKY",flush=True)
    def test_unrelated_scope_refusal_preserves_nominal(self):
        with guarded_document_controller(**self.options,is_running=lambda:True) as (read,running):
            wrong={**self.fixture.args,"path":"outside.md"}
            with self.assertRaisesRegex(Refusal,"^DOCUMENT_REQUEST_SCOPE$"):
                read(self.f.grant,wrong)
            self.assertTrue(running())
            self.assertEqual(self.calls(),[])
            self.assertEqual(self.read(read)["source_blob"],self.f.blob)
            self.assertEqual(len(self.calls()),7)
        print("PASS_SCOPE_REFUSAL_NOT_DRIFT",flush=True)


if __name__=="__main__":
    unittest.main()
