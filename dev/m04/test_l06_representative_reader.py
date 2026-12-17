from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from jarvis.authorized_document_reader import BoundedDocumentAdapter,L06_MAX_FILE,MAX_FILE,MAX_TOTAL,make_adapter
from jarvis.core import Refusal
from .git_document_fixture import make_local_git_adapter,make_local_git_size_inspector
from .l06_representative_fixture import make_request,fixture_lease,oracle_counts,SIZES


class L06BoundedIntegration(unittest.TestCase):
    def make(self,sizes=SIZES):
        life=TemporaryDirectory()
        self.addCleanup(life.cleanup)
        return make_request(Path(life.name),sizes=sizes)

    def verify_case(self,repo,req,values,limit,passes):
        for kind in ("bytes","git"):
            with self.subTest(kind=kind,limit=limit,size=len(values["ETAT.md"])):
                r=make_adapter(lambda path,oid:values[path],lambda _:True,max_file_bytes=limit) if kind=="bytes" else make_local_git_adapter(
                   repo,req["repository"],req["commit"],lambda _:True,max_file_bytes=limit)
                ls=fixture_lease(req)
                if passes:
                    out=r.verify(req,ls,r.read(req,ls))
                    self.assertEqual({k:v for k,v in out.items() if k not in ("schema","status")},oracle_counts(req,values))
                    self.assertEqual((out["documents"],out["queries"]),(7,19))
                else:
                    with self.assertRaises(Refusal):
                        r.read(req,ls)

    def test_exact_l06_shape_and_original_default_refusal(self):
        repo,req,values=self.make()
        self.assertEqual(tuple(map(len,values.values())),SIZES)
        self.assertEqual(sum(map(len,values.values())),696062)
        size=make_local_git_size_inspector(repo,req["repository"],req["commit"])
        self.assertEqual([size(x["path"],x["blob_oid"]) for x in req["files"]],list(SIZES))
        self.verify_case(repo,req,values,MAX_FILE,False)
        self.verify_case(repo,req,values,L06_MAX_FILE,True)

    def test_each_boundary_and_just_above_for_both_loaders(self):
        for n,limit,passes in ((MAX_FILE,MAX_FILE,True),(MAX_FILE+1,MAX_FILE,False),
                               (MAX_FILE+1,L06_MAX_FILE,True),(L06_MAX_FILE+1,L06_MAX_FILE,False)):
            repo,req,values=self.make(SIZES[:2]+(n,)+SIZES[3:])
            self.verify_case(repo,req,values,limit,passes)

    def test_cumulative_still_enforced_for_both_loaders(self):
        at=(300000,300000,300000,300000,300000,300000,MAX_TOTAL-1800000)
        self.assertEqual(sum(at),MAX_TOTAL)
        self.verify_case(*self.make(at),L06_MAX_FILE,True)
        self.verify_case(*self.make(at[:-1]+(at[-1]+1,)),L06_MAX_FILE,False)

    def test_wrong_commit_and_stop_during_big_read(self):
        repo,req,values=self.make()
        lease=fixture_lease(req)
        bad={**req,"commit":"0"*40}
        for new in (BoundedDocumentAdapter(lambda path,oid:values[path],lambda _:True,max_file_bytes=L06_MAX_FILE,
                                              repo_scope=(req["repository"],req["commit"])),
                    make_local_git_adapter(repo,req["repository"],req["commit"],lambda _:True,
                                          max_file_bytes=L06_MAX_FILE)):
            with self.assertRaises(Refusal):
                new.read(bad,fixture_lease(bad))

        reads=[]
        def loader(path,oid):
            reads.append(path)
            return values[path]
        r=make_adapter(loader,lambda _:"ETAT.md" not in reads,max_file_bytes=L06_MAX_FILE)
        with self.assertRaises(Refusal):
            r.read(req,lease)
        self.assertEqual(reads,[x["path"] for x in req["files"][:3]])

        from . import git_document_fixture as git
        calls=[]
        captured=git.subprocess.check_output
        def count(command,**kw):
            out=captured(command,**kw)
            if "cat-file" in command and "blob" in command:
                calls.append(len(out))
            return out
        with patch.object(git.subprocess,"check_output",count):
            a=make_local_git_adapter(repo,req["repository"],req["commit"],lambda _:len(calls)<3,max_file_bytes=L06_MAX_FILE)
            with self.assertRaises(Refusal):
                a.read(req,lease)
        self.assertEqual(calls,list(SIZES[:3]))

    def test_reader_configuration_cannot_exceed_l06_cap(self):
        with self.assertRaises(Refusal):
            make_adapter(lambda *_:b"",lambda _:True,max_file_bytes=L06_MAX_FILE+1)

    def test_same_size_and_same_counts_with_a_changed_tail_is_not_the_file(self):
        repo,req,values=self.make()
        original=values["ETAT.md"]
        changed=original[:-1]+(b"z" if original[-1:]!=b"z" else b"x")
        substitution={**values,"ETAT.md":changed}
        self.assertEqual(len(changed),len(original))
        self.assertEqual(oracle_counts(req,substitution),oracle_counts(req,values))
        r=make_adapter(lambda path,oid:values[path],lambda _:True,max_file_bytes=L06_MAX_FILE)
        lease=fixture_lease(req)
        first=r.read(req,lease)
        r2=make_adapter(lambda path,oid:substitution[path],lambda _:True,max_file_bytes=L06_MAX_FILE)
        with self.assertRaises(Refusal):
            r2.verify(req,lease,first)

    def test_preclaim_metadata_never_reads_a_blob_body(self):
        repo,req,values=self.make()
        from . import git_document_fixture as git
        seen=[]
        captured=git.subprocess.check_output
        def count(command,**kw):
            if "cat-file" in command:
                operation=command[command.index("cat-file")+1]
                seen.append(operation)
                self.assertEqual(operation,"-s")
            return captured(command,**kw)
        with patch.object(git.subprocess,"check_output",count):
            inspect=make_local_git_size_inspector(repo,req["repository"],req["commit"])
            for p in req["files"]:
                self.assertEqual(inspect(p["path"],p["blob_oid"]),len(values[p["path"]]))
            with self.assertRaises(Refusal):
                inspect(req["files"][0]["path"], "0"*40)
        self.assertEqual(seen,["-s"]*7)
