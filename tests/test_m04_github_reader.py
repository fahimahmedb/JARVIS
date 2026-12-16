"""GitHub object-reader DEV: actual local Git object identities, offline API fixture."""
import base64
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from pathlib import Path

from jarvis.core import Refusal,digest
from jarvis.memory import DocumentGrant,document_page,verify_document_pages
from jarvis.github_document import GitHubDocumentReader,GhReadOnlyGet

class GitHubReaderTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(prefix="m04-github-")
        self.addCleanup(t.cleanup)
        self.root=Path(t.name).resolve()
        self.repo=self.root/"synthetic";self.repo.mkdir()
        self.env={"PATH":os.defpath,"LANG":"C","GIT_CONFIG_NOSYSTEM":"1",
                  "GIT_CONFIG_GLOBAL":"/dev/null","GIT_TERMINAL_PROMPT":"0"}
        self.git("init","-q","-b","main")
        self.path="docs/project/etat.md"
        dest=self.repo/self.path;dest.parent.mkdir(parents=True)
        self.raw=b"x"*16383+"€".encode()+b"\n"+b"y"*36000+b"\nBLOCK_LATE\n"
        dest.write_bytes(self.raw)
        (self.repo/"other.md").write_bytes(self.raw)
        (self.repo/"docs-a").write_bytes(b"sort counterexample")
        (self.repo/"empty.md").write_bytes(b"")
        (self.repo/"link.md").symlink_to("other.md")
        self.git("add","-A");self.git("commit","-qm","fixture")
        self.commit=self.git("rev-parse","HEAD").decode().strip()
        self.blob=self.git("rev-parse","HEAD:"+self.path).decode().strip()
        self.grant=DocumentGrant("synthetic-p",self.commit,((self.path,self.blob),))
        self.prefix="repos/fixture/project/git/"
        self.calls=[]
        self.reader=GitHubDocumentReader("fixture/project","synthetic-p",self.get)

    def git(self,*args):
        return subprocess.check_output(["git","-c","protocol.allow=never",
          "-c","core.hooksPath=/dev/null","-c","user.name=Fixture","-c",
          "user.email=fixture@local.invalid",*args],cwd=self.repo,env=self.env)

    def get(self,endpoint):
        self.calls.append(endpoint)
        assert endpoint.startswith(self.prefix)
        suffix=endpoint[len(self.prefix):]
        if suffix=="ref/heads/main":
            return {"ref":"refs/heads/main","object":{"type":"commit","sha":self.git("rev-parse","HEAD").decode().strip()}}
        kind,oid=suffix.split("/")
        if kind=="commits":
            return {"sha":oid,"tree":{"sha":self.git("rev-parse",oid+"^{tree}").decode().strip()}}
        if kind=="trees":
            entries=[]
            for item in self.git("ls-tree","-z",oid).split(bytes([0])):
                if not item:continue
                meta,path=item.split(b"\t",1)
                mode,typ,sha=meta.decode().split()
                entry={"path":path.decode(),"mode":mode,"type":typ,"sha":sha}
                if typ=="blob":entry["size"]=int(self.git("cat-file","-s",sha))
                entries.append(entry)
            return {"sha":oid,"tree":list(reversed(entries)),"truncated":False}
        if kind=="blobs":
            data=self.git("cat-file","blob",oid)
            return {"sha":oid,"size":len(data),"encoding":"base64",
                    "content":base64.encodebytes(data).decode()}
        raise AssertionError("unexpected endpoint")

    def read_with(self,hook):
        return GitHubDocumentReader("fixture/project","synthetic-p",hook).read_document(self.grant,self.path)

    def test_exact_membership_and_pagination(self):
        doc=self.reader.read_document(self.grant,self.path)
        self.assertEqual((doc.blob,doc.sha256,doc.size),(self.blob,digest(self.raw),len(self.raw)))
        pages=[document_page(doc,i) for i in range(len(doc.segments))]
        self.assertEqual(verify_document_pages(self.grant,self.path,pages),doc)
        self.assertIn("BLOCK_LATE",doc.segments[-1].text)
        self.assertEqual(self.calls[0],self.prefix+"ref/heads/main")
        self.assertEqual(self.calls[-1],self.calls[0])
        self.assertEqual(len([s for s in self.calls if "/blobs/" in s]),1)
        self.assertEqual(len([s for s in self.calls if "/trees/" in s]),3)
        self.assertEqual(self.git("status","--porcelain"),b"")

    def test_same_blob_other_path_not_granted(self):
        with self.assertRaisesRegex(Refusal,"GITHUB_DOCUMENT_SCOPE"):
            self.reader.read_document(self.grant,"other.md")
        self.assertEqual(self.calls,[])

    def test_tree_forgery_truncation_and_duplicate(self):
        for mutation in ("rename","truncated","duplicate"):
            def hook(endpoint):
                v=self.get(endpoint)
                if "/trees/" in endpoint:
                    if mutation=="rename":v["tree"][0]["path"]="forged"
                    if mutation=="truncated":v["truncated"]=True
                    if mutation=="duplicate":v["tree"].append(v["tree"][0])
                return v
            with self.subTest(mutation=mutation),self.assertRaises(Refusal):self.read_with(hook)

    def test_wrong_blob_and_size(self):
        for mutation in ("data","size","encoding","sha"):
            def hook(endpoint):
                v=self.get(endpoint)
                if "/blobs/" in endpoint:
                    if mutation=="data":v["content"]=base64.b64encode(b"z"*len(self.raw)).decode()
                    if mutation=="size":v["size"]+=1
                    if mutation=="encoding":v["encoding"]="utf-8"
                    if mutation=="sha":v["sha"]="0"*40
                return v
            with self.subTest(mutation=mutation),self.assertRaises(Refusal):self.read_with(hook)

    def test_drift_before_and_after(self):
        def before(endpoint):
            v=self.get(endpoint)
            if "/ref/" in endpoint:v["object"]["sha"]="0"*40
            return v
        with self.assertRaisesRegex(Refusal,"CANONICAL_HEAD_DRIFT"):self.read_with(before)
        def after(endpoint):
            v=self.get(endpoint)
            if "/blobs/" in endpoint:
                (self.repo/"other.md").write_bytes(b"new")
                self.git("add","-A");self.git("commit","-qm","drift")
            return v
        with self.assertRaisesRegex(Refusal,"CANONICAL_HEAD_DRIFT"):self.read_with(after)

    def test_symlink_and_empty(self):
        def grant(path):
            return DocumentGrant("synthetic-p",self.commit,
                ((path,self.git("rev-parse","HEAD:"+path).decode().strip()),))
        with self.assertRaisesRegex(Refusal,"NONREGULAR"):
            self.reader.read_document(grant("link.md"),"link.md")
        doc=self.reader.read_document(grant("empty.md"),"empty.md")
        self.assertEqual((doc.size,doc.segments),(0,()))

    def test_wrong_grant_and_commit_mapping(self):
        bad=DocumentGrant("synthetic-p",self.commit,((self.path,"0"*40),))
        with self.assertRaisesRegex(Refusal,"DOCUMENT_BLOB_MISMATCH"):
            self.reader.read_document(bad,self.path)
        def hook(endpoint):
            v=self.get(endpoint)
            if "/commits/" in endpoint:v["sha"]="0"*40
            return v
        with self.assertRaisesRegex(Refusal,"GITHUB_COMMIT_INVALID"):self.read_with(hook)

    def test_verified_document_cache_reuses_blob_and_rechecks_head(self):
        reader=GitHubDocumentReader("fixture/project","synthetic-p",self.get,
                                    cache_verified_trees=True,
                                    cache_verified_documents=True)
        first=reader.read_document(self.grant,self.path)
        self.calls.clear()
        second=reader.read_document(self.grant,self.path)
        self.assertIs(second,first)
        self.assertEqual(self.calls,[self.prefix+"ref/heads/main",
                                     self.prefix+"ref/heads/main"])

    def test_verified_document_cache_refuses_head_drift_on_hit(self):
        reader=GitHubDocumentReader("fixture/project","synthetic-p",self.get,
                                    cache_verified_trees=True,
                                    cache_verified_documents=True)
        reader.read_document(self.grant,self.path)
        self.calls.clear()
        seen=0
        def drift(endpoint):
            nonlocal seen
            value=self.get(endpoint)
            if endpoint.endswith("ref/heads/main"):
                seen+=1
                if seen==2:
                    value["object"]["sha"]="0"*40
            return value
        reader._get=drift
        with self.assertRaisesRegex(Refusal,"CANONICAL_HEAD_DRIFT"):
            reader.read_document(self.grant,self.path)
        self.assertEqual(seen,2)
        self.assertEqual(len(self.calls),2)
        self.assertFalse(any("/blobs/" in endpoint for endpoint in self.calls))

    def test_verified_document_cache_is_lru_byte_bounded(self):
        other_blob=self.git("rev-parse","HEAD:other.md").decode().strip()
        other_grant=DocumentGrant("synthetic-p",self.commit,(("other.md",other_blob),))
        with patch("jarvis.github_document.MAX_CACHED_DOCUMENT_BYTES",len(self.raw)):
            reader=GitHubDocumentReader("fixture/project","synthetic-p",self.get,
                                        cache_verified_trees=True,
                                        cache_verified_documents=True)
            reader.read_document(self.grant,self.path)
            reader.read_document(other_grant,"other.md")
            self.calls.clear()
            reader.read_document(self.grant,self.path)
        self.assertEqual(len([x for x in self.calls if "/blobs/" in x]),1)
        self.assertLessEqual(reader._cached_document_bytes,len(self.raw))

    def test_verified_document_cache_is_disabled_by_default(self):
        reader=GitHubDocumentReader("fixture/project","synthetic-p",self.get)
        reader.read_document(self.grant,self.path)
        reader.read_document(self.grant,self.path)
        self.assertEqual(len([x for x in self.calls if "/blobs/" in x]),2)

    def test_verified_document_cache_key_includes_blob_pin(self):
        reader=GitHubDocumentReader("fixture/project","synthetic-p",self.get,
                                    cache_verified_trees=True,
                                    cache_verified_documents=True)
        reader.read_document(self.grant,self.path)
        self.calls.clear()
        bad=DocumentGrant("synthetic-p",self.commit,((self.path,"0"*40),))
        with self.assertRaisesRegex(Refusal,"DOCUMENT_BLOB_MISMATCH"):
            reader.read_document(bad,self.path)
        self.assertFalse(any("/blobs/" in endpoint for endpoint in self.calls))


    def test_verified_document_cache_serializes_concurrent_first_reads(self):
        reader=GitHubDocumentReader("fixture/project","synthetic-p",self.get,
                                    cache_verified_trees=True,
                                    cache_verified_documents=True)
        barrier=threading.Barrier(2)
        results=[]
        errors=[]
        def read():
            try:
                barrier.wait(timeout=2)
                results.append(reader.read_document(self.grant,self.path))
            except Exception as exc:
                errors.append(exc)
        threads=[threading.Thread(target=read) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=5)
        self.assertFalse(any(thread.is_alive() for thread in threads))
        self.assertEqual(errors,[])
        self.assertEqual(len(results),2)
        self.assertIs(results[0],results[1])
        self.assertEqual(len([x for x in self.calls if "/blobs/" in x]),1)

    def test_ba_source_set_full_page_walk_fits_128_get_budget(self):
        specs=(
            ("MANDAT.md",9306),
            ("ROADMAP.md",9702),
            ("ETAT.md",606703),
            ("docs/oracle/reuse/CAPABILITES.md",13688),
            ("docs/lot-06/03_SFD.md",1219),
            ("evidence/lot-06/DELIVERY.md",559),
            ("evidence/lot-06/tests-focused.log",565),
        )
        for index,(path,size) in enumerate(specs):
            target=self.repo/path
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(bytes([65+index])*size)
        self.git("add","-A")
        self.git("commit","-qm","synthetic BA source set")
        self.commit=self.git("rev-parse","HEAD").decode().strip()
        pins=tuple(sorted((path,self.git("rev-parse","HEAD:"+path).decode().strip())
                          for path,_ in specs))
        grant=DocumentGrant("synthetic-p",self.commit,pins)
        self.calls.clear()
        def bounded_get(endpoint):
            if len(self.calls)>=128:
                raise AssertionError("synthetic GET budget exceeded")
            return self.get(endpoint)
        reader=GitHubDocumentReader("fixture/project","synthetic-p",bounded_get,
                                    cache_verified_trees=True,
                                    cache_verified_documents=True)
        total_pages=0
        for path,size in specs:
            expected_pages=(size+16383)//16384
            pages=[]
            document=None
            for index in range(expected_pages):
                current=reader.read_document(grant,path)
                if document is None:
                    document=current
                else:
                    self.assertIs(current,document)
                pages.append(document_page(current,index))
            self.assertEqual(len(pages),expected_pages)
            self.assertEqual(verify_document_pages(grant,path,pages),document)
            total_pages+=expected_pages
        self.assertEqual(total_pages,44)
        self.assertEqual(len(self.calls),109)
        self.assertLessEqual(len(self.calls),128)
        self.assertEqual(len([x for x in self.calls if "/blobs/" in x]),7)
        self.assertEqual(len([x for x in self.calls if "/trees/" in x]),7)
        self.assertEqual(reader._cached_document_bytes,641742)

class GhGetTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(prefix="m04-gh-")
        self.addCleanup(t.cleanup)
        self.root=Path(t.name).resolve()
        self.home=self.root/"home";self.home.mkdir(mode=0o700)
        (self.home/"gh").mkdir(mode=0o700)
        self.exe=self.root/"gh-fixture"

    def executable(self,body):
        self.exe.write_text("#!"+sys.executable+"\n"+body)
        self.exe.chmod(0o700)
        return GhReadOnlyGet("fixture/project",self.exe,self.home,"fixture-token",
                             max_calls=4,wall_seconds=20,timeout=2)

    def test_concrete_command_get_only_and_explicit_env(self):
        get=self.executable("import json,os,sys\nprint(json.dumps({'args':sys.argv[1:],'token_present':os.environ.get('GH_TOKEN')=='fixture-token','home':os.environ.get('HOME'),'config':os.environ.get('GH_CONFIG_DIR')}))\n")
        endpoint="repos/fixture/project/git/ref/heads/main"
        result=get(endpoint)
        self.assertEqual(result["args"],["api","--hostname","github.com","--method","GET",
          "--header","Accept: application/vnd.github+json","--header","X-GitHub-Api-Version: 2022-11-28",endpoint])
        self.assertTrue(result["token_present"])
        self.assertEqual(result["home"],str(self.home))
        self.assertEqual(result["config"],str(self.home/"gh"))
        self.assertNotIn("fixture-token",json.dumps(result))
        for bad in ("https://github.com/x","repos/other/project/git/ref/heads/main",
                    "repos/fixture/project/git/refs/heads/main",
                    "repos/fixture/project/git/ref/heads/main?x=1",
                    "repos/fixture/project/git/blobs/../x"):
            with self.assertRaisesRegex(Refusal,"GH_ENDPOINT_NOT_GRANTED"):get(bad)

    def test_response_limit_and_errors_do_not_leak(self):
        endpoint="repos/fixture/project/git/ref/heads/main"
        get=self.executable("import sys\nsys.stdout.write('x'*(2*1024*1024+1))\n")
        with self.assertRaisesRegex(Refusal,"GH_RESPONSE_LIMIT"):get(endpoint)
        get=self.executable("import sys\nprint('PRIVATE_FIXTURE_SECRET',file=sys.stderr)\nsys.exit(1)\n")
        with self.assertRaisesRegex(Refusal,"^GH_GET_FAILED$"):get(endpoint)

    def test_explicit_total_budget_and_invalid_json(self):
        endpoint="repos/fixture/project/git/ref/heads/main"
        self.executable("import sys\nprint('{}')\n")
        get=GhReadOnlyGet("fixture/project",self.exe,self.home,"fixture-token",
                          max_calls=1,wall_seconds=20,timeout=2)
        self.assertEqual(get(endpoint),{})
        with self.assertRaisesRegex(Refusal,"GH_CALL_BUDGET_EXHAUSTED"):get(endpoint)
        get=self.executable("print('{\\\"x\\\":1,\\\"x\\\":2}')\n")
        with self.assertRaisesRegex(Refusal,"GH_RESPONSE_INVALID"):get(endpoint)
        with self.assertRaisesRegex(Refusal,"GH_CONTROLLER_CONFIG_INVALID"):
            GhReadOnlyGet("fixture/project",self.exe,self.home,"fixture-token",
                          max_calls=0,wall_seconds=20)
        get=GhReadOnlyGet("fixture/project",self.exe,self.home,"fixture-token",
                          max_calls=1,wall_seconds=0.001)
        import time
        time.sleep(0.01)
        with self.assertRaisesRegex(Refusal,"GH_CALL_BUDGET_EXHAUSTED"):get(endpoint)

if __name__=="__main__":unittest.main()
