import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from jarvis.core import Refusal,digest
from jarvis.memory import GitMemory

class MemoryTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix="jarvis-memory-")
        self.root=Path(self.temp.name)
        self.repo=self.root/"synthetic"
        self.repo.mkdir()
        self.git("init","-q","-b","main")
        self.data=b"a\nb\n"
        (self.repo/"input.txt").write_bytes(self.data)
        self.task={"name":"input.txt","op":"line_count","expected":2,"source_sha":digest(self.data),
                   "label":"synthetic data","priority":1,"capability":"local"}
        self.manifest([self.task])
        self.commit("initial fixture")
        self.memory=GitMemory(self.root,"synthetic","p")
    def tearDown(self):
        self.temp.cleanup()
    def git(self,*args):
        return subprocess.check_output(["git","-c","user.name=Fixture","-c","user.email=fixture@local.invalid",*args],cwd=self.repo,text=True).strip()
    def manifest(self,tasks,project="p"):
        (self.repo/"jarvis.json").write_text(json.dumps({"project":project,"tasks":tasks}))
    def commit(self,message):
        self.git("add","-A")
        self.git("commit","-qm",message)
        return self.git("rev-parse","HEAD")
    def test_exact_commit_blob_and_no_writes(self):
        head=self.git("rev-parse","HEAD")
        manifest=self.git("rev-parse","HEAD:jarvis.json")
        blob=self.git("rev-parse","HEAD:input.txt")
        config=(self.repo/".git/config").read_bytes()
        s=self.memory.snapshot()
        self.assertEqual((s.commit,s.manifest_blob,s.tasks[0].blob),(head,manifest,blob))
        self.assertEqual(s.tasks[0].data,self.data)
        self.assertEqual(s.tasks[0].spec,self.task)
        self.assertEqual(self.git("status","--porcelain"),"")
        self.assertEqual((self.repo/".git/config").read_bytes(),config)
        self.assertEqual(self.git("rev-parse","HEAD"),head)
    def test_working_tree_not_canonical_and_head_drift(self):
        before=self.memory.snapshot()
        (self.repo/"input.txt").write_bytes(b"edited working tree")
        self.assertEqual(self.memory.snapshot(),before)
        new=self.commit("drift")
        self.assertNotEqual(new,before.commit)
        with self.assertRaisesRegex(Refusal,"CANONICAL_HEAD_DRIFT"): self.memory.assert_current(before)
        with self.assertRaisesRegex(Refusal,"CANONICAL_SOURCE_HASH_MISMATCH"): self.memory.snapshot()
    def test_wrong_project_refused(self):
        self.manifest([self.task],"different")
        self.commit("wrong project")
        with self.assertRaisesRegex(Refusal,"INVALID_PROJECT_MANIFEST"): self.memory.snapshot()
    def test_duplicate_contract_refused(self):
        self.manifest([self.task,{**self.task,"label":"another wording"}])
        self.commit("duplicate")
        with self.assertRaisesRegex(Refusal,"DUPLICATE_TASK"): self.memory.snapshot()
    def test_invalid_operation_path_and_fields(self):
        for i,bad in enumerate([{**self.task,"op":"shell"},{**self.task,"name":"../outside"},{**self.task,"extra":True},{**self.task,"expected":True}]):
            self.manifest([bad]);self.commit("invalid "+str(i))
            with self.assertRaises(Refusal): self.memory.snapshot()
    def test_symlink_blob_refused(self):
        p=self.repo/"input.txt"
        p.unlink(); p.symlink_to("/nonexistent")
        self.commit("symbolic link")
        with self.assertRaisesRegex(Refusal,"NON_REGULAR"): self.memory.snapshot()
    def test_missing_blob_refused(self):
        (self.repo/"input.txt").unlink()
        self.commit("missing")
        with self.assertRaisesRegex(Refusal,"MISSING_OR_AMBIGUOUS"): self.memory.snapshot()
    def test_duplicate_json_key_refused(self):
        (self.repo/"jarvis.json").write_text('{"project":"p","project":"p","tasks":[]}')
        self.commit("bad JSON")
        with self.assertRaisesRegex(Refusal,"DUPLICATE_JSON_KEY"): self.memory.snapshot()
    def test_source_size_limit(self):
        (self.repo/"input.txt").write_bytes(b"x"*(1024*1024+1))
        self.commit("large")
        with self.assertRaisesRegex(Refusal,"GIT_BLOB_TOO_LARGE"): self.memory.snapshot()
    def test_external_object_and_config_refused(self):
        p=self.repo/".git/objects/info/alternates"
        p.write_text("/nonexistent\n")
        with self.assertRaisesRegex(Refusal,"EXTERNAL_OBJECT"): GitMemory(self.root,"synthetic","p")
        p.unlink()
        with (self.repo/".git/config").open("a") as out: out.write("\n[remote \"dummy\"]\n\tpromisor = true\n")
        with self.assertRaisesRegex(Refusal,"EXTERNAL_GIT_CONFIG"): GitMemory(self.root,"synthetic","p")
    def test_repo_symlink_and_task_limit(self):
        (self.root/"alias").symlink_to(self.repo,target_is_directory=True)
        with self.assertRaisesRegex(Refusal,"REPOSITORY_NOT_ADMITTED"): GitMemory(self.root,"alias","p")
        self.manifest([self.task]*21)
        self.commit("many")
        with self.assertRaisesRegex(Refusal,"INVALID_PROJECT_MANIFEST"): self.memory.snapshot()

if __name__=="__main__": unittest.main()
