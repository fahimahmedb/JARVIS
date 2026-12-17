import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from dev.m04.git_document_fixture import make_local_git_adapter
from dev.m04.test_authorized_document_reader import fixture, oid
from jarvis.core import Refusal, canonical, digest


class ExactGitTree(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.env=dict(PATH="/usr/bin:/bin",LANG="C.UTF-8",HOME=temp.name,
                      GIT_CONFIG_NOSYSTEM="1",GIT_CONFIG_GLOBAL=os.devnull,
                      GIT_AUTHOR_NAME="Fixture",GIT_AUTHOR_EMAIL="fixture@example.invalid",
                      GIT_COMMITTER_NAME="Fixture",GIT_COMMITTER_EMAIL="fixture@example.invalid")
        request,self.lease,raw=fixture()
        self.git("init","-q")
        for path,data in raw.items():
            dest=self.root/path
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_bytes(data)
        self.git("add","--","sample")
        self.git("commit","-qm","Subject fixture A")
        self.req={**request,"commit":self.git("rev-parse","HEAD").decode().strip()}
        # An alternative blob really exists in the same object store, under the same name at HEAD.
        different="VALIDÉ autre révision\n".encode("utf-8")
        (self.root/"sample/p0.md").write_bytes(different)
        self.git("add","--","sample/p0.md")
        self.git("commit","-qm","Different content fixture B")
        self.alternate=oid(different)
        self.alt_commit=self.git("rev-parse","HEAD").decode().strip()
        self.adapter=make_local_git_adapter(self.root,self.req["repository"],self.req["commit"],lambda _:True)

    def git(self,*args):
        return subprocess.check_output(["/usr/bin/git","-C",str(self.root),*args],env=self.env,stderr=subprocess.DEVNULL,timeout=6)

    def binding(self,request):
        return {**self.lease,"request_sha256":digest(canonical(request).encode())}

    def test_reads_pinned_tree_even_after_head_changes(self):
        b=self.binding(self.req)
        result=self.adapter.verify(self.req,b,self.adapter.read(self.req,b))
        self.assertEqual(result["documents"],7)
        self.assertEqual(result["total_occurrences"],14)

    def test_existing_blob_under_later_commit_is_not_the_pinned_path(self):
        changed={**self.req,"files":[{k:v for k,v in x.items() if k!="sha256"} for x in self.req["files"]]}
        changed["files"][0]["blob_oid"]=self.alternate
        with self.assertRaises(Refusal):
            self.adapter.read(changed,self.binding(changed))

    def test_loader_bound_to_the_controller_repository_and_commit(self):
        for changed in ({**self.req,"commit":self.alt_commit},{**self.req,"repository":"other/atlas"}):
            with self.assertRaises(Refusal):
                self.adapter.read(changed,self.binding(changed))

    def test_explicit_private_bare_mirror_is_equivalent_to_worktree(self):
        with tempfile.TemporaryDirectory() as out:
            copy=Path(out)/"fixture.git"
            self.git("clone","--bare","--no-hardlinks","--",str(self.root),str(copy))
            accepted=make_local_git_adapter(copy,self.req["repository"],self.req["commit"],lambda _:True,bare=True)
            binding=self.binding(self.req)
            out=accepted.verify(self.req,binding,accepted.read(self.req,binding))
            self.assertEqual(out["documents"],7)
            self.assertEqual(out["total_occurrences"],14)
            with self.assertRaises(Refusal):
                make_local_git_adapter(copy,self.req["repository"],self.req["commit"],lambda _:True)
