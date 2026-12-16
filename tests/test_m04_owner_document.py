"""Offline owner pilot: real synthetic Git objects and CLI output."""
import contextlib
import io
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from jarvis.core import Refusal
from jarvis.memory import DocumentGrant, GitMemory
from jarvis.owner_document import inspect_documents, main, capture_reader

class OwnerDocumentTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(prefix="m04-owner-")
        self.addCleanup(t.cleanup)
        self.root=Path(t.name).resolve()
        self.repo=self.root/"synthetic";self.repo.mkdir()
        self.env={"PATH":os.defpath,"LANG":"C","GIT_CONFIG_NOSYSTEM":"1",
                  "GIT_CONFIG_GLOBAL":"/dev/null","GIT_TERMINAL_PROMPT":"0"}
        self.git("init","-q","-b","main")
        self.path="docs/etat.md"
        dest=self.repo/self.path;dest.parent.mkdir()
        self.raw=("BLOCK early\n"+"x"*52000+"\nBLOCK middle\n"
                  +"y"*400+"BLOCK late\x1b[31m\nlast line\n").encode()
        dest.write_bytes(self.raw)
        (self.repo/"empty.md").write_bytes(b"")
        self.git("add","-A");self.git("commit","-qm","fixture")
        self.commit=self.git("rev-parse","HEAD")
        self.blob=self.git("rev-parse","HEAD:"+self.path)
        self.grant=DocumentGrant("JARVIS",self.commit,((self.path,self.blob),))
        self.reader=GitMemory(self.root,"synthetic","JARVIS")

    def git(self,*args):
        return subprocess.check_output(["git","-c","protocol.allow=never",
          "-c","core.hooksPath=/dev/null","-c","user.name=Fixture","-c",
          "user.email=fixture@local.invalid",*args],cwd=self.repo,env=self.env,text=True).strip()

    def inspect(self,**kwargs):
        return inspect_documents(self.reader,self.grant,mode="LOCAL_MAIN_ONLY",**kwargs)

    def test_complete_inventory_and_bounded_late_matches(self):
        before=self.git("status","--porcelain")
        report=self.inspect(queries=("BLOCK","missing"),limit=2)
        self.assertEqual(report["total_bytes"],len(self.raw))
        self.assertFalse(report["model_used"])
        self.assertFalse(report["mission_qualified"])
        self.assertEqual(report["remote_freshness"],"NOT_ESTABLISHED_BY_THIS_COMMAND")
        source=report["sources"][0]
        self.assertEqual(source["coverage"],"COMPLETE_VERIFIED")
        hit=source["search"][0]
        self.assertEqual((hit["matching_lines"],hit["shown"],hit["omitted"]),(3,2,1))
        self.assertEqual([x["line"] for x in hit["matches"]],[3,4])
        self.assertEqual(hit["matches"][1]["column"],401)
        self.assertTrue(hit["matches"][1]["excerpt_truncated"])
        self.assertEqual(source["search"][1]["matching_lines"],0)
        self.assertEqual(self.git("status","--porcelain"),before)
        self.assertEqual(self.git("rev-parse","HEAD"),self.commit)

    def test_ref_drift_across_documents_refuses(self):
        original=self.reader.read_document
        def drift(*a):
            result=original(*a)
            (self.repo/"empty.md").write_text("new")
            self.git("add","-A");self.git("commit","-qm","drift")
            return result
        with patch.object(self.reader,"read_document",side_effect=drift):
            with self.assertRaisesRegex(Refusal,"CANONICAL_HEAD_DRIFT"):
                self.inspect()

    def test_generic_inspector_cannot_claim_live_from_caller_reader(self):
        class BombReader:
            def head(self):
                raise AssertionError("caller reader must not be consulted for LIVE")
            def read_document(self, *args):
                raise AssertionError("caller reader must not be consulted for LIVE")

        with self.assertRaisesRegex(Refusal, "OWNER_LIVE_CONTROLLER_REQUIRED"):
            inspect_documents(BombReader(), self.grant, mode="LIVE_GITHUB_GET_ONLY")

    def test_request_limits_and_bad_blob(self):
        for kwargs in ({"queries":("x",)*5},{"queries":("x","x")},
                       {"queries":("x\ny",)},{"limit":0},{"limit":21}):
            with self.subTest(kwargs=kwargs),self.assertRaises(Refusal):self.inspect(**kwargs)
        bad=DocumentGrant("JARVIS",self.commit,((self.path,"0"*40),))
        with self.assertRaises(Refusal):
            inspect_documents(self.reader,bad,mode="LOCAL_MAIN_ONLY")

    def cli(self,extra=()):
        out,err=io.StringIO(),io.StringIO()
        with contextlib.redirect_stdout(out),contextlib.redirect_stderr(err):
            rc=main(["--repo-root",str(self.repo),"--commit",self.commit,
                     "--source",self.path+"="+self.blob,*extra])
        return rc,out.getvalue(),err.getvalue()

    def test_cli_json_escapes_control_characters(self):
        rc,out,err=self.cli(("--find","BLOCK","--limit","1"))
        self.assertEqual((rc,err),(0,""))
        self.assertNotIn(chr(27),out)
        self.assertIn("BLOCK late",json.loads(out)["sources"][0]["search"][0]["matches"][0]["excerpt"])

    def test_cli_refusal_has_no_partial_success(self):
        rc,out,err=self.cli(("--source","empty.md="+"0"*40))
        self.assertEqual((rc,out),(2,""))
        self.assertEqual(json.loads(err)["status"],"BLOCK")

    def test_capture_reader_with_real_git_objects_and_scope(self):
        from test_m04_github_reader import GitHubReaderTests
        f=GitHubReaderTests("test_exact_membership_and_pagination")
        self.addCleanup(f.doCleanups);f.setUp()
        root=self.root/"capture";root.mkdir()
        ref=f.get(f.prefix+"ref/heads/main")
        commit=f.get(f.prefix+"commits/"+f.commit)
        trees={}
        oid=commit["tree"]["sha"]
        for name in f.path.split("/"):
            tree=f.get(f.prefix+"trees/"+oid);trees[oid]=tree
            oid=next(e["sha"] for e in tree["tree"] if e["path"]==name)
        blob=f.get(f.prefix+"blobs/"+oid)
        meta={"repository":"fahimahmedb/JARVIS","initial":ref,"final":ref,
              "commit":commit,"trees":trees}
        mp=root/"github-real-meta.json"
        mp.write_text(json.dumps(meta))
        bp=root/("github-real-blob-"+oid+".json")
        bp.write_text(json.dumps(blob))
        grant=DocumentGrant("JARVIS",f.commit,((f.path,oid),))
        reader=capture_reader(root,grant)
        report=inspect_documents(reader,grant,mode="HISTORICAL_CAPTURE_ONLY",queries=("BLOCK_LATE",))
        self.assertEqual(report["mode"],"HISTORICAL_CAPTURE_ONLY")
        self.assertEqual(report["sources"][0]["search"][0]["matching_lines"],1)
        self.assertEqual(report["total_bytes"],len(f.raw))
        bp.unlink();bp.symlink_to(mp)
        with self.assertRaises(OSError):reader.read_document(grant,f.path)
        meta["final"]={"ref":"refs/heads/main","object":{"type":"commit","sha":"0"*40}}
        mp.write_text(json.dumps(meta))
        with self.assertRaisesRegex(Refusal,"OWNER_CAPTURE_HEAD_MISMATCH"):
            capture_reader(root,grant)

    def test_search_page_navigation_and_exact_page(self):
        report=self.inspect(queries=("BLOCK",),limit=1)
        hit=report["sources"][0]["search"][0]["matches"][0]
        self.assertEqual(hit["pages"],[3])
        self.assertEqual(self.raw[hit["start_byte"]:hit["end_byte"]].decode(),hit["excerpt"])
        rc,out,err=self.cli(("--page",self.path+"=3"))
        self.assertEqual((rc,err),(0,""))
        page=json.loads(out)["sources"][0]["requested_pages"][0]
        self.assertIn("BLOCK late",page["text"])
        self.assertEqual(page["text"].encode(),self.raw[page["start"]:page["end"]])

    def test_page_scope_and_limits_fail_closed(self):
        for extra in (("--page","other.md=0"),("--page",self.path+"=99"),
                      ("--page",self.path+"=0","--page",self.path+"=0"),
                      ("--find","a\x1bb"),("--page",self.path+"=no")):
            rc,out,err=self.cli(extra)
            self.assertEqual((rc,out),(2,""))
            self.assertEqual(json.loads(err)["status"],"BLOCK")

if __name__=="__main__":unittest.main()
