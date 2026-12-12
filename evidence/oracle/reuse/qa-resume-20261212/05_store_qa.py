"""Exact native PR store, synthetic SQLite and explicit boundaries, not complete_task."""
from __future__ import annotations
import contextlib,hashlib,importlib.util,json,sqlite3,sys,tempfile,types,unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parent
def load(name,path,sha=None):
    if sha:
        raw=path.read_bytes()
        assert hashlib.sha1(("blob "+str(len(raw))+"\0").encode()+raw).hexdigest()==sha
    spec=importlib.util.spec_from_file_location(name,path)
    mod=importlib.util.module_from_spec(spec);sys.modules[name]=mod;spec.loader.exec_module(mod)
    return mod
g=load("qa_graph",ROOT/"03_graph_qa.py")
g.sandbox_canary()
package=types.ModuleType("hermes_cli");package.__path__=[];sys.modules["hermes_cli"]=package
pr=load("hermes_cli.kanban_pr_acceptance",ROOT/"src"/"kanban_pr_acceptance.py","73ea1a5698b23233980047885f074166999b94a7")
@contextlib.contextmanager
def write_txn(conn):
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        conn.rollback();raise
    else:conn.commit()
def event(conn,task_id,kind,receipt,run_id=None):
    conn.execute("INSERT INTO events VALUES(?,?,?,?)",(task_id,kind,json.dumps(receipt),run_id))
connect=types.ModuleType("hermes_cli.kanban_db_connect");connect.write_txn=write_txn
db=types.ModuleType("hermes_cli.kanban_db");db._append_event=event
sys.modules[connect.__name__]=connect;sys.modules[db.__name__]=db
store=load("hermes_cli.kanban_pr_acceptance_store",ROOT/"src"/"kanban_pr_acceptance_store.py","bbc56b6725c20c2f97bb88d3a879715b23d6572e")
REPO="fixture-owner/fixture-repo"
PR="https://github.com/"+REPO+"/pull/1"
OTHER="https://github.com/"+REPO+"/pull/2"
RECEIPT={"ok":True,"classification":"success","head_sha":"a"*40,"recovery":"retry fixture"}
BAD={"ok":False,"classification":"missing","head_sha":None,"recovery":"retry fixture"}
class StoreQA(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(dir=ROOT)
        path=Path(self.temp.name)/"fixture.sqlite"
        self.c=sqlite3.connect(path,isolation_level=None);self.c.row_factory=sqlite3.Row
        self.other=sqlite3.connect(path,isolation_level=None)
        self.c.execute("CREATE TABLE tasks(id TEXT PRIMARY KEY,current_run_id INTEGER,status TEXT,completion_contract TEXT,assignee TEXT,last_failure_error TEXT)")
        self.c.execute("CREATE TABLE events(task_id TEXT,kind TEXT,receipt TEXT,run_id INTEGER)")
        self.reset()
    def tearDown(self):
        self.other.close();self.c.close();self.temp.cleanup()
    def reset(self,status="ready",contract=REPO):
        self.c.execute("DELETE FROM events");self.c.execute("DELETE FROM tasks")
        self.c.execute("INSERT INTO tasks VALUES('t',7,?,?,?,NULL)",(status,contract,"qa"))
    def collect(self,mutation=None,receipt=None):
        def fake(contract,published_pr,assignee=None):
            self.assertEqual(contract,PR)
            self.assertEqual(published_pr,PR)
            self.assertEqual(assignee,"qa")
            if mutation:self.other.execute(*mutation)
            return dict(RECEIPT if receipt is None else receipt)
        with patch.object(store,"collect_acceptance",side_effect=fake):
            return store.prepare_acceptance(self.c,"t",7,{"published_pr":PR})
    def record(self,acceptance):
        with write_txn(self.c):
            return store.record_acceptance(self.c,"t",acceptance)
    def events(self):
        return list(self.c.execute("SELECT * FROM events"))
    def test_bind_and_record(self):
        a=self.collect()
        self.assertEqual(self.c.execute("SELECT completion_contract FROM tasks").fetchone()[0],PR)
        self.assertTrue(self.record(a))
        self.assertEqual(len(self.events()),1)
        self.assertEqual(self.events()[0]["run_id"],7)
        self.assertTrue(json.loads(self.events()[0]["receipt"])["ok"])
    def test_pr_cannot_be_replaced(self):
        self.collect()
        with patch.object(store,"collect_acceptance",return_value=dict(BAD)) as fake:
            a=store.prepare_acceptance(self.c,"t",7,{"published_pr":OTHER})
        fake.assert_called_once_with(PR,OTHER,assignee="qa")
        self.assertEqual(self.c.execute("SELECT completion_contract FROM tasks").fetchone()[0],PR)
        self.assertFalse(self.record(a))
    def test_missing_wrong_run_and_local_only(self):
        with patch.object(store,"collect_acceptance",side_effect=AssertionError("unexpected collection")):
            self.assertIs(store.prepare_acceptance(self.c,"missing",7,{}),False)
            self.assertIs(store.prepare_acceptance(self.c,"t",99,{}),False)
            self.reset(contract="local-only")
            self.assertIsNone(store.prepare_acceptance(self.c,"t",7,{}))
    def test_changed_run_status_contract_or_deleted(self):
        for mutation in (
            ("UPDATE tasks SET current_run_id=8 WHERE id='t'",()),
            ("UPDATE tasks SET status='done' WHERE id='t'",()),
            ("UPDATE tasks SET completion_contract=? WHERE id='t'",(OTHER,)),
            ("DELETE FROM tasks WHERE id='t'",()),
        ):
            with self.subTest(mutation=mutation):
                self.reset()
                a=self.collect(mutation)
                self.assertFalse(self.record(a))
                self.assertEqual(len(self.events()),0)
    def test_negative_receipt_retained(self):
        a=self.collect(receipt=BAD)
        self.assertFalse(self.record(a))
        self.assertEqual(len(self.events()),1)
        self.assertFalse(json.loads(self.events()[0]["receipt"])["ok"])
        self.assertIn("PR acceptance missing",self.c.execute("SELECT last_failure_error FROM tasks").fetchone()[0])
    def test_reassignment_invalidates_old_profile_proof(self):
        for status in ("ready","blocked","review"):
            with self.subTest(status=status):
                self.reset(status=status)
                a=self.collect(("UPDATE tasks SET assignee='other' WHERE id='t'",()))
                self.assertEqual(self.c.execute("SELECT assignee FROM tasks").fetchone()[0],"other")
                ok=self.record(a)
                success_count=sum(bool(json.loads(e["receipt"])["ok"]) for e in self.events())
                print("OBS_REASSIGN",status,"accepted",ok,"success_events",success_count,flush=True)
                self.assertEqual((ok,success_count),(False,0))
if __name__=="__main__":unittest.main(verbosity=2)
