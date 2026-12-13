import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from jarvis.core import Store,Refusal,digest,canonical
from jarvis.pilot import Workspace
from jarvis.tools import ToolBroker,Grant,TOOL_NAMES

class ToolTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix="jarvis-tools-")
        self.base=Path(self.tmp.name)
        self.root=self.base/"synthetic-tools";self.root.mkdir()
        (self.root/"repos").mkdir();(self.root/"cache").mkdir()
        self.a="synthetic-alpha";self.b="synthetic-beta"
        catalog=[]
        for project in (self.a,self.b):
            repo=self.root/"repos"/project;repo.mkdir()
            self.git(repo,"init","-q","-b","main")
            tasks=[]
            for name,data in [("valid.py",b"raise RuntimeError('must never execute')\n"),("invalid.py",b"def broken(:\n")]:
                (repo/name).write_bytes(data)
                h=digest(data)
                tasks.append(dict(op="sha256",name=name,expected=h,source_sha=h,label="syntax fixture",priority=10,capability="local"))
            (repo/"undeclared.txt").write_text("not granted by manifest")
            (repo/"jarvis.json").write_text(json.dumps({"project":project,"tasks":tasks}))
            self.git(repo,"add","-A");self.git(repo,"commit","-qm","fixture")
            catalog.append({"project":project,"repo":project})
        (self.root/"catalog.json").write_text(json.dumps({"projects":catalog}))
        self.w=Workspace("synthetic-tools",base=self.base)
        with Store(self.w.db,self.w.cache,create=True) as s:
            for _ in range(4):self.w.step(s)
        self.broker=ToolBroker(self.w,Grant("qa",frozenset({self.a}),TOOL_NAMES))
    def tearDown(self): self.tmp.cleanup()
    def git(self,repo,*args):
        return subprocess.check_output(["git","-c","user.name=Tool Fixture","-c","user.email=fixture@local.invalid",*args],cwd=repo,text=True).strip()
    def call(self,tool,args=None,project=None):
        req={"tool":tool,"project":project or self.a,"args":args if args is not None else {}}
        out=self.broker.invoke(req)
        self.assertEqual(out["request_sha256"],digest(canonical(req).encode()))
        self.assertEqual(out["result_sha256"],digest(canonical(out["result"]).encode()))
        return out["result"]
    def head(self):return self.git(self.root/"repos"/self.a,"rev-parse","HEAD")
    def test_exact_manifest_and_source(self):
        manifest=self.call("git.manifest")
        self.assertEqual(manifest["commit"],self.head())
        source=self.call("git.source",{"name":"valid.py","commit":self.head()})
        self.assertEqual(source["source_blob"],self.git(self.root/"repos"/self.a,"rev-parse","HEAD:valid.py"))
        self.assertIn("must never execute",source["text"])
        self.assertEqual(self.git(self.root/"repos"/self.a,"status","--porcelain"),"")
    def test_grants_and_schema(self):
        for tool,project,args in [("shell",self.a,{}),("git.manifest",self.b,{}),("git.manifest",self.a,{"command":"git push"}),("git.source",self.a,{"name":"../file","commit":self.head()})]:
            with self.assertRaises(Refusal):self.call(tool,args,project)
        limited=ToolBroker(self.w,Grant("assistant",frozenset({self.a}),frozenset({"project.status"})))
        with self.assertRaisesRegex(Refusal,"NOT_GRANTED"):limited.invoke({"tool":"git.manifest","project":self.a,"args":{}})
    def test_undeclared_and_stale_commit(self):
        for args in [{"name":"undeclared.txt","commit":self.head()},{"name":"valid.py","commit":"0"*40}]:
            with self.assertRaises(Refusal):self.call("git.source",args)
    def test_syntax_does_not_execute(self):
        self.assertEqual(self.call("python.syntax",{"name":"valid.py","commit":self.head()})["syntax"],"VALID")
        self.assertEqual(self.call("python.syntax",{"name":"invalid.py","commit":self.head()})["syntax"],"INVALID")
    def test_status_and_verification_is_read_only(self):
        with Store(self.w.db,self.w.cache) as s:before=s.status()
        status=self.call("project.status")
        self.assertEqual(len(status["tasks"]),2)
        self.assertTrue(all(t["project"]==self.a for t in status["tasks"]))
        task=status["tasks"][0]
        self.assertEqual(self.call("task.verify",{"task_id":task["id"]})["verification"],"MATCH")
        other=next(t for t in before["tasks"] if t["project"]==self.b)
        with self.assertRaisesRegex(Refusal,"NOT_IN_GRANTED_PROJECT"):self.call("task.verify",{"task_id":other["id"]})
        with Store(self.w.db,self.w.cache) as s:self.assertEqual(s.status(),before)
        (self.w.cache/task["input"]).write_bytes(b"tampered cache")
        self.assertEqual(self.call("task.verify",{"task_id":task["id"]})["verification"],"MISMATCH")
        with Store(self.w.db,self.w.cache) as s:self.assertEqual(s.status(),before)
if __name__=="__main__":unittest.main()
