import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from jarvis.__main__ import VAR
from jarvis.core import Store,digest,Refusal
from jarvis.pilot import Workspace

ROOT=Path(__file__).resolve().parents[1]
class PipelineTests(unittest.TestCase):
    def setUp(self):
        VAR.mkdir(mode=0o700,exist_ok=True)
        self.tmp=tempfile.TemporaryDirectory(prefix="synthetic-pipeline-",dir=VAR)
        self.root=Path(self.tmp.name);self.name=self.root.name
        (self.root/"repos").mkdir();(self.root/"cache").mkdir()
        self.repo=self.root/"repos"/"synthetic-dynamic";self.repo.mkdir()
        self.git("init","-q","-b","main")
        self.project="synthetic-dynamic"
        self.catalog=[{"repo":self.project,"project":self.project},{"repo":"synthetic-missing","project":"synthetic-missing"}]
        (self.root/"catalog.json").write_text(json.dumps({"projects":self.catalog}))
        self.data=b"independent acceptance\n"
        (self.repo/"input.txt").write_bytes(self.data)
        self.manifest([])
        self.commit("empty admitted frontier")
        self.w=Workspace(self.name)
        self.p=None
    def tearDown(self):
        if self.p is not None:
            if self.p.poll() is None: self.p.terminate()
            try: self.p.communicate(timeout=10)
            except subprocess.TimeoutExpired: self.p.kill();self.p.communicate(timeout=10)
        self.tmp.cleanup()
    def git(self,*args):
        return subprocess.check_output(["git","-c","user.name=Pipeline Fixture","-c","user.email=fixture@local.invalid",*args],cwd=self.repo,text=True).strip()
    def manifest(self,tasks):
        (self.repo/"jarvis.json").write_text(json.dumps({"project":self.project,"tasks":tasks}))
    def commit(self,msg):
        self.git("add","-A");self.git("commit","-qm",msg)
        return self.git("rev-parse","HEAD")
    def cli(self,*args):
        p=subprocess.run([sys.executable,"-m","jarvis.pilot","--workspace",self.name,*args],cwd=ROOT,capture_output=True,text=True,timeout=20)
        self.assertEqual(p.returncode,0,p.stderr)
        return json.loads(p.stdout)
    def wait(self,fn,timeout=25):
        end=time.monotonic()+timeout
        while time.monotonic()<end:
            if fn():return
            time.sleep(.05)
        self.fail("pipeline condition timeout")
    def test_live_scheduler_discovers_new_git_commit_and_stop(self):
        self.assertEqual(self.cli("init")["status"],"INITIALIZED")
        self.p=subprocess.Popen([sys.executable,"-m","jarvis.pilot","--workspace",self.name,"run","--max-wakes","200","--interval",".1"],cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        beat=self.w.db.with_suffix(".scheduler.json")
        self.wait(lambda:beat.exists() and json.loads(beat.read_text())["phase"]=="WAITING")
        self.manifest([dict(op="line_count",name="input.txt",expected=1,source_sha=digest(self.data),label="new committed objective",priority=10,capability="local")])
        head=self.commit("new authorized task while scheduler alive")
        def done():
            with Store(self.w.db,self.w.cache) as store:
                return len(store.status()["receipts"])==1
        self.wait(done)
        self.cli("stop")
        out,err=self.p.communicate(timeout=10)
        self.assertEqual(self.p.returncode,0,err)
        state=json.loads(out)
        self.assertEqual(state["reason"],"GLOBAL_STOP")
        snapshot=self.cli("status")
        self.assertTrue(snapshot["global_stop"])
        self.assertEqual(len(snapshot["receipts"]),1)
        origin=next(iter(snapshot["origins"].values()))
        self.assertEqual(origin["commit"],head)
        self.assertEqual(origin["source_blob"],self.git("rev-parse","HEAD:input.txt"))
        self.assertEqual(snapshot["scheduler_liveness"],"NOT_ASSERTED_FROM_HEARTBEAT")
        self.assertEqual(self.git("status","--porcelain"),"")
        self.cli("resume")
        result=self.cli("run","--max-wakes","2","--interval",".1")
        self.assertEqual(result["last_admission"]["status"],"BLOCK")
        self.assertEqual(result["last_admission"]["blocks"][0]["project"],"synthetic-missing")
        self.assertEqual(len(self.cli("status")["receipts"]),1)
    def test_workspace_scope_and_catalog_validation(self):
        with self.assertRaisesRegex(Refusal,"SYNTHETIC_WORKSPACE"):Workspace("real-project")
        (self.root/"catalog.json").write_text(json.dumps({"projects":[{"repo":"real","project":"synthetic-bad"}]}))
        with self.assertRaisesRegex(Refusal,"INVALID_WORKSPACE_PROJECT"):Workspace(self.name)

if __name__=="__main__":unittest.main()
