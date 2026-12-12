"""Builder tests: actual native store, schema/migration and write_txn; synthetic boundaries."""
from __future__ import annotations
import ast,importlib,json,logging,sqlite3,sys,tempfile,time,types,unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
def stub(name,**attrs):
    m=types.ModuleType(name);m.__dict__.update(attrs);sys.modules[name]=m
    if "." in name:
        parent,key=name.rsplit(".",1)
        if parent in sys.modules:setattr(sys.modules[parent],key,m)
    return m
def forbidden(*args,**kw):raise AssertionError("unexpected external action")
def noop(*args,**kw):pass
pkg=stub("hermes_cli",__path__=[str(ROOT/"src/hermes_cli")])
stub("agent",__path__=[])
stub("agent.deadline",poll_until=forbidden)
stub("hermes_cli.kanban_db_schedule",backfill_scheduled_deadlines=forbidden)
stub("hermes_cli.sqlite_safe_read",file_length_matches_header=forbidden)
db=stub("hermes_cli.kanban_db",_assert_not_delegated_child_mutation=noop,_log=logging.getLogger("fixture"),json=json,time=time,sqlite3=sqlite3)
kbc=importlib.import_module("hermes_cli.kanban_db_connect")
pr=importlib.import_module("hermes_cli.kanban_pr_acceptance")
store=importlib.import_module("hermes_cli.kanban_pr_acceptance_store")
# Extract exact native schema, _append_event and complete_task AST nodes;
# no runtime imports or execution outside selected functions.
path=ROOT/"src/hermes_cli/kanban_db.py"
tree=ast.parse(path.read_text())
schema=next(n for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="SCHEMA_SQL" for t in n.targets))
funcs=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in {"_json_or_null","_append_event","complete_task"}]
assert len(funcs)==3
future=ast.ImportFrom(module="__future__",names=[ast.alias(name="annotations")],level=0)
module=ast.fix_missing_locations(ast.Module(body=[future,schema,*funcs],type_ignores=[]))
exec(compile(module,str(path),"exec"),db.__dict__)
# Only non-gate boundaries of complete_task are substituted.
db.__dict__.update(write_txn=kbc.write_txn,_parents_satisfied=lambda *a:True,
    _gate_created_cards=lambda *a:[],_gate_empty_completion=noop,
    _merge_completion_prose_artifacts=lambda c,t,m,**kw:m,
    _claim_is_live=lambda *a:False,_stage_completion_artifacts=noop,
    _end_run=lambda *a,**kw:7,_completed_event_payload=lambda *a:{"fixture":True},
    _flag_phantom_prose_refs=noop,_clear_failure_counter=noop,recompute_ready=noop,
    _cleanup_workspace=noop,get_task=lambda c,t:c.execute("SELECT * FROM tasks WHERE id=?",(t,)).fetchone(),
    _fire_task_hook=noop,_synthesize_ended_run=forbidden)
REPO="fixture-owner/fixture-repo"
PR="https://github.com/"+REPO+"/pull/1"
OTHER="https://github.com/"+REPO+"/pull/2"
GOOD={"ok":True,"classification":"success","head_sha":"a"*40,"recovery":"retry fixture"}
BAD={"ok":False,"classification":"missing","head_sha":None,"recovery":"retry fixture"}
def open_db(path):
    c=sqlite3.connect(path,isolation_level=None,timeout=.05);c.row_factory=sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    return c
def migrate(c):
    kbc._migrate_add_optional_columns(c)
class StoreBuilder(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(dir=ROOT)
        path=Path(self.temp.name)/"fixture.sqlite"
        self.c=open_db(path);self.c.executescript(db.SCHEMA_SQL);migrate(self.c)
        self.other=open_db(path);self.reset()
    def tearDown(self):
        self.other.close();self.c.close();self.temp.cleanup()
    def insert(self,id="t",status="ready",contract=REPO,owner="qa",run=7):
        self.c.execute("INSERT INTO tasks(id,title,body,created_at,status,completion_contract,assignee,current_run_id) VALUES(?,?,?,?,?,?,?,?)",(id,"fixture title","fixture body",1,status,contract,owner,run))
    def reset(self,status="ready",contract=REPO,owner="qa",run=7):
        self.c.execute("DELETE FROM task_events");self.c.execute("DELETE FROM tasks");self.insert(status=status,contract=contract,owner=owner,run=run)
    def row(self,id="t"):return self.c.execute("SELECT * FROM tasks WHERE id=?",(id,)).fetchone()
    def events(self):return list(self.c.execute("SELECT * FROM task_events WHERE kind='pr_acceptance' ORDER BY id"))
    def collect(self,mutation=None,receipt=None,owner="qa",url=PR,id="t",expected=7):
        def fake(contract,published_pr,assignee=None):
            self.assertEqual(contract,PR);self.assertEqual(published_pr,url);self.assertEqual(assignee,owner)
            if mutation:mutation()
            return dict(GOOD if receipt is None else receipt)
        with patch.object(store,"collect_acceptance",side_effect=fake):
            return store.prepare_acceptance(self.c,id,expected,{"published_pr":url})
    def record(self,a,id="t"):
        with kbc.write_txn(self.c):return store.record_acceptance(self.c,id,a)
    def test_reassignment_and_fresh_collection(self):
        for status in ("ready","blocked","review"):
            with self.subTest(status=status):
                self.reset(status=status)
                a=self.collect(lambda:self.other.execute("UPDATE tasks SET assignee='other' WHERE id='t'"))
                self.assertFalse(self.record(a));self.assertEqual(self.events(),[])
                self.assertEqual(self.row()["assignee"],"other")
                self.assertTrue(self.record(self.collect(owner="other")))
                self.assertEqual(json.loads(self.events()[0]["payload"])["ownership"]["assignee"],"other")
    def test_aba_mutations(self):
        for col,old,new in (("assignee","qa","other"),("status","ready","blocked"),("current_run_id",7,8),("completion_contract",PR,OTHER),("body","fixture body","changed"),("title","fixture title","changed"),("claim_lock",None,"new-lease")):
            with self.subTest(col=col):
                self.reset()
                def change():
                    self.other.execute(f"UPDATE tasks SET {col}=? WHERE id='t'",(new,))
                    self.other.execute(f"UPDATE tasks SET {col}=? WHERE id='t'",(old,))
                a=self.collect(change)
                self.assertFalse(self.record(a));self.assertEqual(self.events(),[])
    def test_bound_receipt_and_owner_metadata(self):
        old=dict(GOOD,ownership={"assignee":"forged","task_id":"wrong"})
        a=self.collect(receipt=old)
        self.assertEqual(self.row()["completion_contract"],PR)
        self.assertTrue(self.record(a))
        r=json.loads(self.events()[0]["payload"])
        self.assertEqual(r["ownership"],{"task_id":"t","run_id":7,"status":"ready","contract":PR,"assignee":"qa","revision":self.row()["acceptance_revision"]})
        self.assertEqual(r["head_sha"],"a"*40);self.assertEqual(self.events()[0]["run_id"],7)
        self.assertEqual(old["ownership"]["assignee"],"forged")
    def test_pr_cannot_be_replaced(self):
        self.collect()
        a=self.collect(receipt=BAD,url=OTHER)
        self.assertFalse(self.record(a));self.assertEqual(self.row()["completion_contract"],PR)
        self.assertFalse(json.loads(self.events()[0]["payload"])["ok"])
    def test_negative_retained(self):
        self.assertFalse(self.record(self.collect(receipt=BAD)))
        self.assertEqual(len(self.events()),1);self.assertIn("PR acceptance missing",self.row()["last_failure_error"])
    def test_missing_wrong_run_local_only_and_unassigned(self):
        with patch.object(store,"collect_acceptance",side_effect=forbidden):
            self.assertIs(store.prepare_acceptance(self.c,"missing",7,{}),False)
            self.assertIs(store.prepare_acceptance(self.c,"t",8,{}),False)
            self.reset(contract="local-only",owner=None)
            self.assertIsNone(store.prepare_acceptance(self.c,"t",7,{}))
            for owner in (None,""," "):
                self.reset(owner=owner)
                self.assertIs(store.prepare_acceptance(self.c,"t",7,{"published_pr":PR}),False)
                self.assertEqual(self.row()["completion_contract"],REPO)
    def test_run_status_contract_or_row_change(self):
        for sql,args in (("UPDATE tasks SET current_run_id=8 WHERE id='t'",()),("UPDATE tasks SET status='done' WHERE id='t'",()),("UPDATE tasks SET completion_contract=? WHERE id='t'",(OTHER,)),("DELETE FROM tasks WHERE id='t'",())):
            with self.subTest(sql=sql):
                self.reset();a=self.collect(lambda:self.other.execute(sql,args))
                self.assertFalse(self.record(a));self.assertEqual(self.events(),[])
    def test_delete_reinsert_same_identity(self):
        def replace():
            self.other.execute("DELETE FROM tasks WHERE id='t'")
            self.other.execute("INSERT INTO tasks(id,title,body,created_at,status,completion_contract,assignee,current_run_id) VALUES('t','fixture title','fixture body',1,'ready',?,'qa',7)",(PR,))
        a=self.collect(replace)
        self.assertFalse(self.record(a));self.assertEqual(self.events(),[])
    def test_cross_task_receipt_replay(self):
        self.insert(id="u",contract=PR)
        a=self.collect()
        self.assertFalse(self.record(a,id="u"));self.assertEqual(self.events(),[])
    def test_noop_and_other_task_do_not_invalidate(self):
        self.insert(id="u")
        def unrelated():
            self.other.execute("UPDATE tasks SET assignee='other' WHERE id='u'")
            self.other.execute("UPDATE tasks SET assignee='qa',last_heartbeat_at=123 WHERE id='t'")
        a=self.collect(unrelated)
        self.assertTrue(self.record(a));self.assertEqual(len(self.events()),1)
    def test_migration_idempotent_and_backfill(self):
        path=Path(self.temp.name)/"legacy.sqlite"
        c=open_db(path)
        try:
            c.executescript(db.SCHEMA_SQL)
            c.execute("INSERT INTO tasks(id,title,created_at,status,assignee) VALUES('legacy','fixture',1,'ready','qa')")
            migrate(c)
            row=lambda:c.execute("SELECT * FROM tasks WHERE id='legacy'").fetchone()
            rev=row()["acceptance_revision"];self.assertRegex(rev,r"^[0-9a-f]{32}$")
            migrate(c);self.assertEqual(row()["acceptance_revision"],rev)
            c.execute("UPDATE tasks SET assignee='other' WHERE id='legacy'")
            self.assertNotEqual(row()["acceptance_revision"],rev)
            self.assertEqual(c.execute("SELECT count(*) FROM sqlite_master WHERE type='trigger' AND name LIKE 'tasks_acceptance_revision_%'").fetchone()[0],2)
        finally:c.close()
    def test_record_requires_transaction(self):
        a=self.collect()
        self.assertFalse(store.record_acceptance(self.c,"t",a));self.assertEqual(self.events(),[])
    def test_native_complete_task_rejects_stale_then_rechecks(self):
        def stale(contract,published_pr,assignee=None):
            self.assertEqual(assignee,"qa")
            self.other.execute("UPDATE tasks SET assignee='other' WHERE id='t'")
            return dict(GOOD)
        with patch.object(store,"collect_acceptance",side_effect=stale):
            self.assertFalse(db.complete_task(self.c,"t",result="fixture",metadata={"published_pr":PR},expected_run_id=7))
        self.assertEqual(self.row()["status"],"ready");self.assertEqual(self.events(),[])
        with patch.object(store,"collect_acceptance",return_value=dict(GOOD)) as f:
            self.assertTrue(db.complete_task(self.c,"t",result="fixture",metadata={"published_pr":PR},expected_run_id=7))
            f.assert_called_once_with(PR,PR,assignee="other")
        self.assertEqual(self.row()["status"],"done")
        self.assertEqual(json.loads(self.events()[0]["payload"])["ownership"]["assignee"],"other")
    def test_native_write_transaction_fences_second_writer(self):
        a=self.collect()
        with kbc.write_txn(self.c):
            with self.assertRaisesRegex(sqlite3.OperationalError,"locked"):
                self.other.execute("UPDATE tasks SET assignee='other' WHERE id='t'")
            self.assertTrue(store.record_acceptance(self.c,"t",a))
        self.assertEqual(len(self.events()),1)
    def test_bind_trigger_reassignment_blocks_before_collection(self):
        # Synthetic extra trigger: not a claim about the pinned native schema.
        self.c.execute("CREATE TRIGGER fixture_reassign_on_bind AFTER UPDATE OF completion_contract ON tasks WHEN NEW.completion_contract IS NOT OLD.completion_contract BEGIN UPDATE tasks SET assignee='other' WHERE id=NEW.id; END")
        with patch.object(store,"collect_acceptance",side_effect=forbidden):
            self.assertIs(store.prepare_acceptance(self.c,"t",7,{"published_pr":PR}),False)
        self.assertEqual(self.row()["assignee"],"other");self.assertEqual(self.events(),[])
        self.assertTrue(self.record(self.collect(owner="other")))
    def test_reassignment_before_bind_transaction(self):
        import contextlib
        original=store.write_txn
        @contextlib.contextmanager
        def interleaved(conn):
            self.other.execute("UPDATE tasks SET assignee='other' WHERE id='t'")
            with original(conn):yield
        with patch.object(store,"write_txn",side_effect=interleaved),patch.object(store,"collect_acceptance",side_effect=forbidden):
            self.assertIs(store.prepare_acceptance(self.c,"t",7,{"published_pr":PR}),False)
        self.assertEqual(self.row()["completion_contract"],REPO);self.assertEqual(self.events(),[])
        self.assertTrue(self.record(self.collect(owner="other")))
    def test_aba_within_single_writer_transaction(self):
        def change():
            with kbc.write_txn(self.other):
                self.other.execute("UPDATE tasks SET assignee='other' WHERE id='t'")
                self.other.execute("UPDATE tasks SET assignee='qa' WHERE id='t'")
        a=self.collect(change)
        self.assertFalse(self.record(a));self.assertEqual(self.events(),[])
if __name__=="__main__":unittest.main(verbosity=2)
