"""New DEV-only M03 empty-page cycle cases; frozen before execution.
Subject: catalogue candidate 63067ce441a57a47ebe37e4af0d8860530b1e661.
No maintained-regression replay, selection, native route, external calls or actual project.
Four independent scratch stores: empty line count, empty hash, missing sentinel, LF-only.
"""
import hashlib
import json
import os
import pathlib
import sqlite3
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from jarvis.core import Store, digest
from jarvis.memory import GitMemory, document_page
from jarvis.supervisor import Supervisor

PINS = {
    "jarvis/__init__.py": "0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51",
    "jarvis/core.py": "b9b480dbcf5847aefcf73803223a67473f65b57d",
    "jarvis/supervisor.py": "4be0ec9cee0976e6d5ea779a7c73b6a48155864f",
    "jarvis/memory.py": "74fe8113f3512d58450d3342d33ed8cdaebd8d56",
    "jarvis/model.py": "7bb5dae15b35432b3efdf552f57cdeb5cb0722b4",
}
EMPTY_SHA = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
EMPTY_BLOB = "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391"
ROOT = pathlib.Path(__file__).resolve().parent

def oid(data):
    return hashlib.sha1(("blob " + str(len(data)) + chr(0)).encode() + data).hexdigest()

def pincheck():
    for path, want in PINS.items():
        assert oid((ROOT / path).read_bytes()) == want, path

def git(repo, *args):
    return subprocess.check_output(
        ["git", "-c", "user.name=Fixture", "-c", "user.email=fixture@local.invalid",
         "-c", "protocol.allow=never", "-c", "core.hooksPath=/dev/null", *args],
        cwd=repo, text=True, timeout=5).strip()

class EmptyCycle(unittest.TestCase):
    def exercise(self, data, op, expected, missing=False):
        with tempfile.TemporaryDirectory(prefix="case-", dir=ROOT) as temp:
            root = pathlib.Path(temp)
            repos = root / "repos"; repos.mkdir()
            repo = repos / "synthetic-empty"; repo.mkdir()
            cache = root / "cache"; cache.mkdir()
            db = root / "state.sqlite"
            git(repo, "init", "-q", "-b", "main")
            (repo / "evidence.txt").write_bytes(data)
            spec = dict(op=op, name="evidence.txt", expected=expected,
                        source_sha=hashlib.sha256(data).hexdigest(), label="synthetic source",
                        priority=20, capability="local")
            (repo / "jarvis.json").write_text(json.dumps({"project":"synthetic-empty","tasks":[spec]}))
            git(repo,"add","-A"); git(repo,"commit","-qm","fixture")
            mem = GitMemory(repos, "synthetic-empty", "synthetic-empty")
            seen = []
            with Store(db, cache, create=True) as store:
                def observer(grant, claim):
                    lease, running = claim
                    self.assertIs(running(), True)
                    self.assertEqual(grant.project, "synthetic-empty")
                    self.assertEqual(grant.commit, git(repo,"rev-parse","HEAD"))
                    self.assertEqual(grant.sources, (("evidence.txt",git(repo,"rev-parse","HEAD:evidence.txt")),))
                    doc = mem.read_document(grant, "evidence.txt")
                    self.assertEqual(doc.size, len(data))
                    self.assertEqual(doc.sha256, hashlib.sha256(data).hexdigest())
                    self.assertEqual(len(doc.segments), 0 if not data else 1)
                    pages = [document_page(doc, i) for i in range(max(1, len(doc.segments)))]
                    if not data:
                        self.assertEqual((doc.blob,doc.sha256),(EMPTY_BLOB,EMPTY_SHA))
                        self.assertEqual((pages[0]["index"],pages[0]["start"],pages[0]["end"],pages[0]["text"]),(0,0,0,""))
                    seen.append((dict(lease), running))
                    return [] if missing else pages
                out = Supervisor(store,[mem]).cycle(document_observer=observer)
                self.assertEqual(len(seen),1)
                lease, running = seen[0]
                self.assertEqual(out["admission"]["status"],"ADMITTED")
                self.assertEqual(out["admission"]["task_id"],lease["id"])
                self.assertEqual(out["execution"]["task_id"],lease["id"])
                self.assertIs(running(),False)
                self.assertEqual(store.db.execute("SELECT count(*) FROM events WHERE kind='LEASED'").fetchone()[0],1)
                state=store.status()
                self.assertEqual(len(state["tasks"]),1)
                if missing:
                    self.assertEqual(out["document_observation"],{"status":"REFUSED","reason":"DOCUMENT_COVERAGE_COUNT"})
                    self.assertEqual((out["execution"]["status"],out["execution"]["reason"]),("BLOCK","PROPOSAL_MISMATCH"))
                    self.assertEqual(state["receipts"],[])
                    self.assertEqual(state["tasks"][0]["status"],"BLOCK")
                else:
                    self.assertEqual(out["document_observation"]["status"],"PAGES_VERIFIED")
                    self.assertEqual(out["execution"]["status"],"DONE_VERIFIED")
                    self.assertEqual(len(state["receipts"]),1)
                    receipt = state["receipts"][0]
                    self.assertEqual((receipt["task_id"],receipt["generation"]),(lease["id"],lease["generation"]))
                    evidence = json.loads(receipt["evidence"])
                    self.assertEqual((evidence["result"],evidence["expected"],evidence["source_bytes"],evidence["source_sha256"]),
                                     (expected,expected,len(data),hashlib.sha256(data).hexdigest()))
                self.assertEqual(git(repo,"status","--porcelain"),"")
            with Store(db, cache) as reopened:
                self.assertEqual(reopened.status(),state)
    def test_empty_line_count(self):
        self.exercise(b"", "line_count", 0)
    def test_empty_sha256(self):
        self.exercise(b"", "sha256", EMPTY_SHA)
    def test_missing_empty_sentinel_no_receipt(self):
        self.exercise(b"", "line_count", 0, missing=True)
    def test_lf_only_is_one_line(self):
        self.exercise(b"\n", "line_count", 1)

if __name__ == "__main__":
    pincheck()
    print("ENV",sys.version.split()[0],sqlite3.sqlite_version,"UID",os.geteuid(),"PINS_BEFORE",len(PINS),flush=True)
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(EmptyCycle))
    pincheck()
    print("PINS_AFTER",len(PINS),"TESTS",result.testsRun,"FAILURES",len(result.failures),"ERRORS",len(result.errors),"SKIP",len(result.skipped),flush=True)
    sys.exit(0 if result.wasSuccessful() and result.testsRun==4 and not result.skipped else 1)
