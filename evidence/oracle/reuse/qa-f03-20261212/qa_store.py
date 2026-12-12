"""Independent QA cases; no Builder methods replayed."""
from __future__ import annotations
import contextlib,json,os,sqlite3,subprocess,sys,threading,unittest
from pathlib import Path
from unittest.mock import patch
import qa_native as q
from qa_native import db,kbc,store,PR,REPO,receipt,insert,add_run,row,records,payload,integrity,native_connect,complete,assert_closed
ROOT=q.ROOT
RUN=ROOT/"out"/"cases"
RUN.mkdir(exist_ok=True)
def write_json(path,x):path.write_text(json.dumps(x,sort_keys=True,indent=2)+"\n")
def read_json(path):return json.loads(path.read_text())
def legacy_phase(path,partial):
    old=q.old_connect()
    with contextlib.closing(old.connect(path)) as c:
        assert "acceptance_revision" not in row(c,"absent") if row(c,"absent") else True
        assert "acceptance_revision" not in {r["name"] for r in c.execute("PRAGMA table_info(tasks)")}
        insert(c,"legacy-history",status="done")
        rid=c.execute("INSERT INTO task_runs(task_id,profile,status,outcome,summary,started_at,ended_at) VALUES('legacy-history','qa','done','completed','history',100,101)").lastrowid
        db._append_event(c,"legacy-history","pr_acceptance",{"ok":True,"head_sha":"1"*40,"historical":True},run_id=rid)
        db._append_event(c,"legacy-history","completed",{"history":True},run_id=rid)
        insert(c,"legacy-live",status="running")
        c.execute("UPDATE tasks SET claim_lock='fixture-old-claim',started_at=123 WHERE id='legacy-live'")
        insert(c,"legacy-ready",owner="reviewer",contract=REPO)
        facts={"tasks":{t:row(c,t) for t in ("legacy-history","legacy-live","legacy-ready")},"events":records(c,"legacy-history"),"runs":[dict(x) for x in c.execute("SELECT * FROM task_runs ORDER BY id")]}
        write_json(path.with_suffix(".before.json"),facts)
        if partial:
            # Simulate interruption after additive column, before trigger/backfill txn.
            c.execute("ALTER TABLE tasks ADD COLUMN acceptance_revision TEXT")
            assert c.execute("SELECT count(*) FROM tasks WHERE acceptance_revision IS NULL").fetchone()[0]==3
        integrity(c)
    print("LEGACY_PHASE",path.name,"partial",partial,"history_run",rid,flush=True)
def restart_phase(path):
    with contextlib.closing(native_connect(path)) as c,contextlib.closing(native_connect(path)) as other:
        for t in ("owner","body","stable","unrelated"):insert(c,t,contract=REPO if t=="owner" else PR)
        captured={}
        for t in ("owner","body"):
            def collector(contract,published_pr,assignee=None):
                assert contract==published_pr==PR and assignee=="qa"
                captured[t]=[list(store._snapshot(c,t)),receipt("qa",head="b"*40)]
                if t=="owner":assert db.assign_task(other,t,"reviewer")
                else:other.execute("UPDATE tasks SET body='revised specification' WHERE id=?",(t,))
                return captured[t][1]
            with patch.object(store,"collect_acceptance",side_effect=collector):
                assert not complete(c,t)
            assert row(c,t)["status"]=="ready" and records(c,t,"pr_acceptance")==[] and records(c,t,"completed")==[]
            assert row(c,t)["acceptance_revision"]!=captured[t][0][4]
        def stable_collector(contract,published_pr,assignee=None):
            assert assignee=="qa"
            old=row(c,"stable")["acceptance_revision"]
            assert db.assign_task(other,"stable","qa") # native no-op assignment
            other.execute("UPDATE tasks SET last_heartbeat_at=123 WHERE id='stable'")
            assert db.assign_task(other,"unrelated","reviewer")
            assert row(c,"stable")["acceptance_revision"]==old
            return receipt("qa",head="c"*40)
        with patch.object(store,"collect_acceptance",side_effect=stable_collector):
            a=store.prepare_acceptance(c,"stable",None,{"published_pr":PR})
        assert a and row(c,"stable")["acceptance_revision"]==a[0][4]
        captured["stable"]=[list(a[0]),a[1]]
        # Also a legitimate negative receipt, durably persisted before restart.
        insert(c,"negative")
        with patch.object(store,"collect_acceptance",return_value=receipt("qa",ok=False)):
            assert not complete(c,"negative")
        assert len(records(c,"negative","pr_acceptance"))==1
        captured["negative"]={"events":records(c,"negative"),"revision":row(c,"negative")["acceptance_revision"]}
        write_json(path.with_suffix(".capture.json"),captured)
        integrity(c)
    print("RESTART_PHASE",path.name,"owner/body rejected, stable captured, negative durable",flush=True)
def crash_phase(path,mode):
    with contextlib.closing(native_connect(path)) as c:
        def before(*args,**kw):
            rid=orig(*args,**kw)
            assert c.in_transaction and row(c,"crash")["status"]=="done"
            assert len(records(c,"crash","pr_acceptance"))==1 and rid is not None
            print("CRASH_BEFORE_COMMIT",rid,"proof_present_inside_uncommitted_txn",flush=True)
            os._exit(73)
        def after(*args,**kw):
            assert not c.in_transaction and row(c,"crash")["status"]=="done"
            assert len(records(c,"crash","pr_acceptance"))==1 and len(records(c,"crash","completed"))==1
            print("CRASH_AFTER_COMMIT","proof_and_completion_committed",flush=True)
            os._exit(74)
        orig=db._end_run
        rid=row(c,"crash")["current_run_id"]
        with patch.object(store,"collect_acceptance",return_value=receipt("qa",head="d"*40)),patch.object(db,"_end_run" if mode=="before" else "_clear_failure_counter",side_effect=before if mode=="before" else after):
            complete(c,"crash",rid)
        raise AssertionError("crash point not reached")
class QAStore(unittest.TestCase):
    def path(self,name):return RUN/(name+".sqlite")
    def child(self,*args,code=0):
        p=subprocess.run([sys.executable,"-B",__file__,*map(str,args)],capture_output=True,text=True,timeout=25)
        print("CHILD",args[0],"rc",p.returncode,flush=True)
        print(p.stdout,end="");print(p.stderr,end="")
        self.assertEqual(p.returncode,code,p.stdout+p.stderr)
    def test_A_migrate_real_legacy_and_partial_upgrade(self):
        for partial in (False,True):
            with self.subTest(partial=partial):
                path=self.path("migration-"+str(int(partial)))
                self.child("--legacy",path,str(int(partial)))
                facts=read_json(path.with_suffix(".before.json"))
                with contextlib.closing(native_connect(path)) as c:
                    rev={t:row(c,t)["acceptance_revision"] for t in facts["tasks"]}
                    for t,v in rev.items():
                        self.assertRegex(v,r"^[0-9a-f]{32}$")
                        current=row(c,t);current.pop("acceptance_revision")
                        if t=="legacy-live":
                            self.assertIsNotNone(current["current_run_id"]);current["current_run_id"]=None
                        self.assertEqual(current,facts["tasks"][t])
                    self.assertEqual(records(c,"legacy-history"),facts["events"])
                    runs=[dict(x) for x in c.execute("SELECT * FROM task_runs ORDER BY id")]
                    self.assertEqual(runs[0],facts["runs"][0])
                    self.assertEqual(len(runs),2)
                    self.assertEqual((runs[1]["task_id"],runs[1]["profile"],runs[1]["status"],runs[1]["claim_lock"]),("legacy-live","qa","running","fixture-old-claim"))
                    self.assertEqual(row(c,"legacy-live")["current_run_id"],runs[1]["id"])
                    tr=[r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='trigger' AND name LIKE 'tasks_acceptance_revision_%' ORDER BY name")]
                    self.assertEqual(tr,["tasks_acceptance_revision_insert","tasks_acceptance_revision_update"])
                    integrity(c)
                kbc.init_db(path)
                with contextlib.closing(native_connect(path)) as c:
                    self.assertEqual({t:row(c,t)["acceptance_revision"] for t in rev},rev)
                    self.assertEqual(records(c,"legacy-history"),facts["events"])
                    self.assertEqual(c.execute("SELECT count(*) FROM task_runs").fetchone()[0],2)
                    self.assertTrue(db.assign_task(c,"legacy-ready","qa"))
                    self.assertNotEqual(row(c,"legacy-ready")["acceptance_revision"],rev["legacy-ready"])
                    integrity(c)
                print("MIGRATION",partial,"historical events unchanged",len(facts["events"]),"runs 1->2, triggers 2, reinit stable",flush=True)
    def test_B_two_native_closers_same_snapshot(self):
        path=self.path("concurrent")
        with contextlib.closing(native_connect(path)) as c:
            insert(c,"race",status="running");rid=add_run(c,"race")
            rev=row(c,"race")["acceptance_revision"]
            barrier=threading.Barrier(2,timeout=10);calls=[];answers=[];errors=[]
            lock=threading.Lock()
            def collector(contract,published_pr,assignee=None):
                assert assignee=="qa"
                with lock:calls.append(threading.current_thread().name)
                barrier.wait()
                return receipt("qa",head="e"*40)
            def actor():
                try:
                    with contextlib.closing(native_connect(path)) as conn:
                        ans=complete(conn,"race",rid)
                        with lock:answers.append(ans)
                except BaseException as e:
                    with lock:errors.append(repr(e))
            with patch.object(store,"collect_acceptance",side_effect=collector):
                threads=[threading.Thread(target=actor,name="closer-"+str(i)) for i in range(2)]
                for t in threads:t.start()
                for t in threads:t.join(15)
            self.assertFalse(any(t.is_alive() for t in threads))
            self.assertEqual(errors,[]);self.assertEqual(len(calls),2);self.assertEqual(sorted(answers),[False,True])
            assert_closed(c,"race","qa","e"*40,rev)
            self.assertEqual(records(c,"race","pr_acceptance")[0]["run_id"],rid)
            print("RACE_RESULTS",answers,"collector_calls",calls,"run",rid,flush=True)
        self.child("--retry-done",path,"race",str(rid))
    def test_C_reassign_and_version_during_collection_then_restart(self):
        path=self.path("restart")
        self.child("--collect-restart",path)
        captured=read_json(path.with_suffix(".capture.json"))
        with contextlib.closing(native_connect(path)) as c:
            for t,owner,head in (("owner","reviewer","f"*40),("body","qa","9"*40)):
                old=captured[t]
                with kbc.write_txn(c):self.assertFalse(store.record_acceptance(c,t,(tuple(old[0]),old[1])))
                self.assertEqual(records(c,t,"pr_acceptance"),[])
                rev=row(c,t)["acceptance_revision"]
                self.assertNotEqual(rev,old[0][4]);self.assertEqual(row(c,t)["assignee"],owner)
                with patch.object(store,"collect_acceptance",return_value=receipt(owner,head=head)) as f:
                    self.assertTrue(complete(c,t));f.assert_called_once_with(PR,PR,assignee=owner)
                assert_closed(c,t,owner,head,rev)
            a=captured["stable"]
            self.assertEqual(row(c,"stable")["acceptance_revision"],a[0][4])
            class ProbeRollback(Exception):pass
            # Inspect the real record path, then rollback probe so it cannot produce a second receipt.
            with self.assertRaises(ProbeRollback):
                with kbc.write_txn(c):
                    self.assertTrue(store.record_acceptance(c,"stable",(tuple(a[0]),a[1])))
                    self.assertEqual(len(records(c,"stable","pr_acceptance")),1)
                    raise ProbeRollback()
            self.assertEqual(records(c,"stable","pr_acceptance"),[])
            with patch.object(store,"collect_acceptance",return_value=a[1]):
                self.assertTrue(complete(c,"stable"))
            assert_closed(c,"stable","qa","c"*40,a[0][4])
            self.assertEqual(records(c,"negative"),captured["negative"]["events"])
            self.assertEqual(row(c,"negative")["acceptance_revision"],captured["negative"]["revision"])
            with patch.object(store,"collect_acceptance",return_value=receipt("qa",head="8"*40)):
                self.assertTrue(complete(c,"negative"))
            assert_closed(c,"negative","qa","8"*40,captured["negative"]["revision"],negative=1)
            self.assertEqual(records(c,"negative","pr_acceptance")[0],captured["negative"]["events"][0])
    def test_D_crash_before_commit_rolls_back_after_commit_not_repeated(self):
        for mode,exitcode in (("before",73),("after",74)):
            with self.subTest(mode=mode):
                path=self.path("crash-"+mode)
                with contextlib.closing(native_connect(path)) as c:
                    insert(c,"crash",status="running");rid=add_run(c,"crash");rev=row(c,"crash")["acceptance_revision"]
                self.child("--crash",path,mode,code=exitcode)
                with contextlib.closing(native_connect(path)) as c:
                    if mode=="before":
                        self.assertEqual(row(c,"crash")["status"],"running")
                        self.assertEqual(row(c,"crash")["acceptance_revision"],rev)
                        self.assertEqual(row(c,"crash")["current_run_id"],rid)
                        self.assertEqual(records(c,"crash"),[])
                        r=c.execute("SELECT * FROM task_runs WHERE id=?",(rid,)).fetchone()
                        self.assertIsNone(r["ended_at"]);self.assertEqual(r["status"],"running")
                        with patch.object(store,"collect_acceptance",return_value=receipt("qa",head="7"*40)) as f:
                            self.assertTrue(complete(c,"crash",rid));f.assert_called_once()
                        assert_closed(c,"crash","qa","7"*40,rev)
                    else:
                        assert_closed(c,"crash","qa","d"*40,rev)
                    with patch.object(store,"collect_acceptance",side_effect=q.forbidden):
                        self.assertFalse(complete(c,"crash",rid))
                    self.assertEqual(len(records(c,"crash","completed")),1)
    def test_E_parent_reopen_during_collection_does_not_consume_proof(self):
        path=self.path("parent")
        with contextlib.closing(native_connect(path)) as c,contextlib.closing(native_connect(path)) as other:
            insert(c,"parent",status="done",contract="local-only")
            insert(c,"child");db._link(c,"parent","child");rev=row(c,"child")["acceptance_revision"]
            def collector(*a,**kw):
                other.execute("UPDATE tasks SET status='ready' WHERE id='parent'")
                return receipt("qa",head="6"*40)
            with patch.object(store,"collect_acceptance",side_effect=collector):
                self.assertFalse(complete(c,"child"))
            self.assertEqual(records(c,"child"),[]);self.assertEqual(row(c,"child")["acceptance_revision"],rev)
            other.execute("UPDATE tasks SET status='done' WHERE id='parent'")
            with patch.object(store,"collect_acceptance",return_value=receipt("qa",head="6"*40)):
                self.assertTrue(complete(c,"child"))
            assert_closed(c,"child","qa","6"*40,rev)
if __name__=="__main__":
    if len(sys.argv)>1 and sys.argv[1]=="--legacy":legacy_phase(Path(sys.argv[2]),bool(int(sys.argv[3])))
    elif len(sys.argv)>1 and sys.argv[1]=="--collect-restart":restart_phase(Path(sys.argv[2]))
    elif len(sys.argv)>1 and sys.argv[1]=="--crash":crash_phase(Path(sys.argv[2]),sys.argv[3])
    elif len(sys.argv)>1 and sys.argv[1]=="--retry-done":
        with contextlib.closing(native_connect(Path(sys.argv[2]))) as c,patch.object(store,"collect_acceptance",side_effect=q.forbidden):
            assert not complete(c,sys.argv[3],int(sys.argv[4]))
            assert_closed(c,sys.argv[3],"qa","e"*40)
    else:unittest.main(verbosity=2)
