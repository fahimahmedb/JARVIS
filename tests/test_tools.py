import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from jarvis.core import Store,Refusal,digest,canonical
from jarvis.pilot import Workspace
from jarvis.tools import ToolBroker,Grant,TOOL_NAMES,DOCUMENT_TOOL
from jarvis.memory import DocumentGrant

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
    def document_setup(self):
        repo=self.root/"repos"/self.a
        path="docs/project/etat.md"
        dest=repo/path
        dest.parent.mkdir(parents=True)
        raw=b"x"*16383+"€".encode()+b"\n"+b"y"*36000+b"\nBLOCK_LATE\n"
        dest.write_bytes(raw)
        (repo/"empty.md").write_bytes(b"")
        (repo/"other.md").write_bytes(raw)
        self.git(repo,"add","-A");self.git(repo,"commit","-qm","document fixture")
        head=self.head()
        grant=DocumentGrant(self.a,head,((path,self.git(repo,"rev-parse","HEAD:"+path)),
                                         ("empty.md",self.git(repo,"rev-parse","HEAD:empty.md"))))
        broker=ToolBroker(self.w,Grant("qa",frozenset({self.a}),frozenset({DOCUMENT_TOOL})),
                          document_grants=(grant,))
        return repo,path,raw,head,grant,broker

    def test_document_page_exact_scope_and_no_mutation(self):
        repo,path,raw,head,grant,broker=self.document_setup()
        with Store(self.w.db,self.w.cache) as s: before=s.status()
        self.broker=broker
        chunks=[];index=0;offset=0
        while True:
            result=self.call(DOCUMENT_TOOL,{"path":path,"commit":head,"index":index})
            self.assertEqual((result["commit"],result["path"],result["source_blob"]),
                             (head,path,grant.sources[0][1]))
            self.assertEqual((result["source_bytes"],result["source_sha256"]),(len(raw),digest(raw)))
            chunk=result["text"].encode()
            self.assertEqual((result["start"],result["end"]),(offset,offset+len(chunk)))
            self.assertEqual(result["segment_sha256"],digest(chunk))
            self.assertLessEqual(len(chunk),16384)
            chunks.append(chunk);offset=result["end"];index+=1
            if index==result["segment_count"]:break
        self.assertEqual(b"".join(chunks),raw)
        self.assertIn(b"BLOCK_LATE",chunks[-1])
        self.assertEqual(self.git(repo,"status","--porcelain"),"")
        self.assertEqual(self.head(),head)
        with Store(self.w.db,self.w.cache) as s:self.assertEqual(s.status(),before)

    def test_document_requires_explicit_opt_in(self):
        repo,path,raw,head,grant,broker=self.document_setup()
        self.assertNotIn(DOCUMENT_TOOL,TOOL_NAMES)
        with self.assertRaisesRegex(Refusal,"NOT_GRANTED"):
            self.call(DOCUMENT_TOOL,{"path":path,"commit":head,"index":0})
        with self.assertRaisesRegex(Refusal,"INVALID_DOCUMENT_GRANT_BINDING"):
            ToolBroker(self.w,Grant("qa",frozenset({self.a}),frozenset({DOCUMENT_TOOL})))
        with self.assertRaisesRegex(Refusal,"INVALID_DOCUMENT_GRANT_BINDING"):
            ToolBroker(self.w,Grant("qa",frozenset({self.b}),frozenset({DOCUMENT_TOOL})),
                       document_grants=(grant,))

    def test_document_bad_args_and_cross_scope(self):
        repo,path,raw,head,grant,self.broker=self.document_setup()
        good={"path":path,"commit":head,"index":0}
        for bad in [{**good,"path":"other.md"},{**good,"path":"../other.md"},
                    {**good,"commit":"0"*40},{**good,"index":-1},{**good,"index":True},
                    {**good,"index":999},{**good,"blob":grant.sources[0][1]}]:
            with self.subTest(bad=bad),self.assertRaises(Refusal):self.call(DOCUMENT_TOOL,bad)
        with self.assertRaises(Refusal):self.call(DOCUMENT_TOOL,good,self.b)

    def test_document_stale_between_pages(self):
        repo,path,raw,head,grant,self.broker=self.document_setup()
        self.call(DOCUMENT_TOOL,{"path":path,"commit":head,"index":0})
        (repo/"other.md").write_bytes(b"changed")
        self.git(repo,"add","-A");self.git(repo,"commit","-qm","drift")
        with self.assertRaisesRegex(Refusal,"CANONICAL_HEAD_DRIFT"):
            self.call(DOCUMENT_TOOL,{"path":path,"commit":head,"index":1})

    def test_document_stop_before_page(self):
        repo,path,raw,head,grant,self.broker=self.document_setup()
        args={"path":path,"commit":head,"index":0}
        with Store(self.w.db,self.w.cache) as s:s.stop(self.a,True)
        with self.assertRaisesRegex(Refusal,"DOCUMENT_PROJECT_STOPPED"):self.call(DOCUMENT_TOOL,args)
        with Store(self.w.db,self.w.cache) as s:
            s.stop(self.a,False);s.stop(None,True)
        with self.assertRaisesRegex(Refusal,"DOCUMENT_PROJECT_STOPPED"):self.call(DOCUMENT_TOOL,args)

    def test_document_empty_page(self):
        repo,path,raw,head,grant,self.broker=self.document_setup()
        result=self.call(DOCUMENT_TOOL,{"path":"empty.md","commit":head,"index":0})
        self.assertEqual((result["source_bytes"],result["segment_count"],result["text"]),(0,0,""))
        with self.assertRaises(Refusal):
            self.call(DOCUMENT_TOOL,{"path":"empty.md","commit":head,"index":1})

if __name__=="__main__":unittest.main()
