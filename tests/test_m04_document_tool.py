"""M04 synthetic broker tests: no unrelated scheduler runs or real repository."""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from jarvis.core import Store,Refusal,digest,canonical
from jarvis.pilot import Workspace
from jarvis.tools import ToolBroker,Grant,TOOL_NAMES,DOCUMENT_TOOL
from jarvis.memory import DocumentGrant,GitMemory,verify_document_pages

class DocumentToolTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(prefix="m04-document-tool-")
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name)
        self.root=self.base/"synthetic-tools";self.root.mkdir()
        (self.root/"repos").mkdir();(self.root/"cache").mkdir()
        self.a="synthetic-alpha";self.b="synthetic-beta"
        self.env={"PATH":os.defpath,"LANG":"C","GIT_CONFIG_NOSYSTEM":"1",
                  "GIT_CONFIG_GLOBAL":"/dev/null","GIT_TERMINAL_PROMPT":"0"}
        for project in (self.a,self.b):
            (self.root/"repos"/project).mkdir()
        repo=self.root/"repos"/self.a
        self.git(repo,"init","-q","-b","main")
        path="docs/project/etat.md"
        dest=repo/path;dest.parent.mkdir(parents=True)
        raw=b"x"*16383+"€".encode()+b"\n"+b"y"*36000+b"\nBLOCK_LATE\n"
        dest.write_bytes(raw)
        (repo/"empty.md").write_bytes(b"")
        (repo/"other.md").write_bytes(raw)
        self.git(repo,"add","-A");self.git(repo,"commit","-qm","document fixture")
        (self.root/"catalog.json").write_text(json.dumps({"projects":[{"project":p,"repo":p} for p in (self.a,self.b)]}))
        self.w=Workspace("synthetic-tools",base=self.base)
        # Admission state only. No wake, inference, scheduler or task execution.
        with Store(self.w.db,self.w.cache,create=True) as s:
            s.submit(self.a,"line_count","synthetic.txt",1,digest(b"x\n"))
        self.broker=ToolBroker(self.w,Grant("qa",frozenset({self.a}),TOOL_NAMES))
        head=self.head()
        grant=DocumentGrant(self.a,head,((path,self.git(repo,"rev-parse","HEAD:"+path)),
                                         ("empty.md",self.git(repo,"rev-parse","HEAD:empty.md"))))
        broker=ToolBroker(self.w,Grant("qa",frozenset({self.a}),frozenset({DOCUMENT_TOOL})),
                          document_grants=(grant,))
        self.fixture=(repo,path,raw,head,grant,broker)

    def git(self,repo,*args):
        return subprocess.check_output(["git","-c","protocol.allow=never",
            "-c","core.hooksPath=/dev/null","-c","user.name=Fixture","-c",
            "user.email=fixture@local.invalid",*args],cwd=repo,env=self.env,text=True).strip()

    def head(self):return self.git(self.root/"repos"/self.a,"rev-parse","HEAD")

    def call(self,tool,args=None,project=None):
        req={"tool":tool,"project":project or self.a,"args":args if args is not None else {}}
        out=self.broker.invoke(req)
        self.assertEqual(out["request_sha256"],digest(canonical(req).encode()))
        self.assertEqual(out["result_sha256"],digest(canonical(out["result"]).encode()))
        return out["result"]

    def document_setup(self):return self.fixture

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

    def test_document_stop_during_read(self):
        repo,path,raw,head,grant,self.broker=self.document_setup()
        original=GitMemory.read_document
        def stop_after_read(memory,*args):
            result=original(memory,*args)
            with Store(self.w.db,self.w.cache) as s:s.stop(self.a,True)
            return result
        with patch.object(GitMemory,"read_document",stop_after_read):
            with self.assertRaisesRegex(Refusal,"DOCUMENT_PROJECT_STOPPED"):
                self.call(DOCUMENT_TOOL,{"path":path,"commit":head,"index":0})

    def collect_pages(self,path,head):
        pages=[]
        while True:
            page=self.call(DOCUMENT_TOOL,{"path":path,"commit":head,"index":len(pages)})
            pages.append(page)
            if len(pages)>=max(1,page["segment_count"]):return pages

    def test_consumer_exact_complete_and_empty(self):
        repo,path,raw,head,grant,self.broker=self.document_setup()
        pages=self.collect_pages(path,head)
        doc=verify_document_pages(grant,path,pages)
        self.assertEqual((doc.commit,doc.blob,doc.sha256,doc.size),
                         (head,grant.sources[0][1],digest(raw),len(raw)))
        self.assertEqual(b"".join(s.text.encode() for s in doc.segments),raw)
        self.assertIn("BLOCK_LATE",doc.segments[-1].text)
        empty=verify_document_pages(grant,"empty.md",self.collect_pages("empty.md",head))
        self.assertEqual((empty.size,empty.segments),(0,()))

    def test_consumer_refuses_incomplete_reordered_duplicate_and_excess(self):
        repo,path,raw,head,grant,self.broker=self.document_setup()
        pages=self.collect_pages(path,head)
        for bad in ([],pages[:-1],pages[1:],list(reversed(pages)),[pages[0]]*len(pages),[pages[0]]*66):
            with self.subTest(length=len(bad)),self.assertRaises(Refusal):
                verify_document_pages(grant,path,bad)

    def test_consumer_refuses_coherent_truncation_or_forgery(self):
        repo,path,raw,head,grant,self.broker=self.document_setup()
        pages=self.collect_pages(path,head)
        # Recomputed metadata and segment hashes cannot change the controller-pinned Git blob.
        prefix=pages[0]["text"].encode()
        truncated=[{**pages[0],"source_bytes":len(prefix),"segment_count":1,"source_sha256":digest(prefix)}]
        with self.assertRaisesRegex(Refusal,"DOCUMENT_COVERAGE_IDENTITY"):
            verify_document_pages(grant,path,truncated)
        altered=[dict(p) for p in pages]
        altered[-1]["text"]=altered[-1]["text"].replace("BLOCK_LATE","CLEAR_LATE")
        altered[-1]["segment_sha256"]=digest(altered[-1]["text"].encode())
        forged=b"".join(p["text"].encode() for p in altered)
        for p in altered:p["source_sha256"]=digest(forged)
        self.assertNotEqual(forged,raw)
        with self.assertRaisesRegex(Refusal,"DOCUMENT_COVERAGE_IDENTITY"):
            verify_document_pages(grant,path,altered)

    def test_consumer_refuses_scope_schema_and_offsets(self):
        repo,path,raw,head,grant,self.broker=self.document_setup()
        pages=self.collect_pages(path,head)
        for change in ({"commit":"0"*40},{"path":"other.md"},{"source_blob":"0"*40},
                       {"index":True},{"start":1},{"end":-1},{"segment_count":0},
                       {"segment_sha256":"0"*64},{"source_bytes":1024*1024+1},
                       {"text":"\\ud800"},{"extra":"untrusted"}):
            bad=[{**pages[0],**change},*pages[1:]]
            with self.subTest(change=change),self.assertRaises(Refusal):
                verify_document_pages(grant,path,bad)

if __name__=="__main__":unittest.main()
