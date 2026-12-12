"""F02 integration of real decompose_task->graph->SQLite on admitted synthetic fixtures."""
from __future__ import annotations
import contextlib,importlib,json,sqlite3,threading,unittest
from unittest.mock import patch
import qa_native as q
from qa_native import db,kbc,native_connect,insert,row,records,payload,integrity
ROOT=q.ROOT;RUN=ROOT/"out"/"fanout";RUN.mkdir(exist_ok=True)
# Real JSON extractor, native triage load and prompt formatting; no external auxiliary.
spec=q.stub("hermes_cli.kanban_specify",kb=db,kbc=kbc,json=json,re=q.re,_call_aux=q.forbidden,_profile_author=q.forbidden)
q.extract(spec,q.SRC/"hermes_cli/kanban_specify.py",{"_FENCE_RE","_extract_json_blob","_load_triage_task","_task_prompt_fields","_truncate","_title_body","_nonblank"})
dec=importlib.import_module("hermes_cli.kanban_decompose")
def routing():return dec._Routing(orchestrator="coordinateur",default_assignee="qa",auto_promote=True,roster=[],valid_names={"qa","builder","coordinateur"})
GOOD={"fanout":True,"tasks":[{"title":"review","body":"review evidence","assignee":"qa","parents":[2]},{"title":"docs","body":"docs","assignee":"not-on-roster","parents":[]},{"title":"implementation","body":"implement","assignee":"builder","parents":[]}]}
BAD={"fanout":True,"tasks":[{"title":"review","assignee":"qa","parents":[True]},{"title":"implementation","assignee":"builder","parents":[]}]}
def seed(path):
    db.fixture_path=path
    with contextlib.closing(native_connect(path)) as c:
        insert(c,"root",status="triage",owner="qa",contract="local-only")
        c.execute("UPDATE tasks SET tenant='fixture-tenant',session_id='fixture-session',workspace_kind='worktree',workspace_path=? WHERE id='root'",(str(ROOT/"home"/"dummy-worktree"),))
        c.execute("INSERT INTO kanban_notify_subs(task_id,platform,chat_id,created_at,last_event_id,chat_type,notifier_profile,delivery_mode) VALUES('root','fixture','fixture-chat',1,0,'dm','qa','notify')")
        integrity(c)
def snapshot(c):
    return {t:[tuple(r) for r in c.execute("SELECT * FROM "+t+" ORDER BY rowid")] for t in ("tasks","task_links","task_events","task_comments","task_runs","kanban_notify_subs")}
def invoke(data):
    with patch.object(dec,"_load_routing",return_value=routing()),patch.object(dec,"_call_aux",return_value=(json.dumps(data),"")) as aux:
        result=dec.decompose_task("root",author="qa-fixture")
        aux.assert_called_once()
        return result
def inspect_graph(c,outcome):
    ids=outcome.child_ids
    assert outcome.ok and outcome.fanout and len(ids)==3 and len(set(ids))==3,outcome
    assert c.execute("SELECT count(*) FROM tasks").fetchone()[0]==4
    states={i:row(c,i)["status"] for i in ids}
    assert [states[i] for i in ids]==["todo","ready","ready"],states
    r=row(c,"root");assert (r["status"],r["assignee"])==("todo","coordinateur")
    links={tuple(r) for r in c.execute("SELECT parent_id,child_id FROM task_links")}
    assert links=={(ids[2],ids[0]),*((i,"root") for i in ids)},links
    for i,owner in zip(ids,["qa","qa","builder"]):
        r=row(c,i)
        assert r["assignee"]==owner and r["tenant"]=="fixture-tenant" and r["session_id"]=="fixture-session" and r["workspace_kind"]=="worktree" and r["workspace_path"] is None,r
        assert r["acceptance_revision"]
        created=records(c,i,"created");assert len(created)==1 and payload(created[0])["from_decompose_of"]=="root"
        sub=c.execute("SELECT * FROM kanban_notify_subs WHERE task_id=?",(i,)).fetchone()
        assert sub is not None and sub["chat_id"]=="fixture-chat" and sub["chat_type"]=="dm" and sub["delivery_mode"]=="notify"
        assert sub["last_event_id"]==created[0]["id"]
    de=records(c,"root","decomposed")
    assert len(de)==1 and payload(de[0])["child_ids"]==ids
    assert c.execute("SELECT count(*) FROM task_comments WHERE task_id='root'").fetchone()[0]==1
    integrity(c)
    print("FANOUT",ids,"links",len(links),"states",[states[i] for i in ids],"root_events",len(de),"subscriptions",c.execute("SELECT count(*) FROM kanban_notify_subs").fetchone()[0],flush=True)
class Fanout(unittest.TestCase):
    def test_A_native_entry_persistence_restart_and_dependency_wake(self):
        path=RUN/"nominal.sqlite";seed(path)
        outcome=invoke(GOOD)
        with contextlib.closing(native_connect(path)) as c:
            inspect_graph(c,outcome)
            first=snapshot(c)
        # Force full re-init path (new file handle + schema/migration pass).
        kbc.init_db(path)
        with contextlib.closing(native_connect(path)) as c:
            self.assertEqual(snapshot(c),first)
            ids=outcome.child_ids
            self.assertFalse(db.complete_task(c,ids[0],result="too early",fire_lifecycle_hook=False))
            self.assertFalse(db.complete_task(c,"root",result="too early",fire_lifecycle_hook=False))
            for cid in (ids[2],ids[1],ids[0]):
                self.assertEqual(row(c,cid)["status"],"ready")
                self.assertTrue(db.complete_task(c,cid,result="fixture done",fire_lifecycle_hook=False))
            self.assertEqual(row(c,"root")["status"],"ready")
            # Deliberately re-triage to make durable lineage guard, not just status guard, decisive.
            c.execute("UPDATE tasks SET status='triage' WHERE id='root'")
            before=snapshot(c)
        replay=invoke(GOOD)
        self.assertFalse(replay.ok);self.assertIn("already decomposed",replay.reason)
        with contextlib.closing(native_connect(path)) as c:
            self.assertEqual(snapshot(c),before)
            self.assertEqual(len(records(c,"root","decomposed")),1)
            integrity(c)
        print("FANOUT_REPLAY_REJECTED",replay.reason,"no additional rows",flush=True)
    def test_B_malformed_aux_reply_has_no_storage_effect(self):
        path=RUN/"invalid.sqlite";seed(path)
        with contextlib.closing(native_connect(path)) as c:before=snapshot(c)
        res=invoke(BAD)
        self.assertFalse(res.ok);self.assertIn("invalid dependency graph",res.reason)
        with contextlib.closing(native_connect(path)) as c:
            self.assertEqual(snapshot(c),before);integrity(c)
        print("FANOUT_INVALID",res.reason,"zero mutation",flush=True)
    def test_C_atomic_rollback_storage_error_then_retry(self):
        path=RUN/"rollback.sqlite";seed(path)
        with contextlib.closing(native_connect(path)) as c:
            c.execute("CREATE TRIGGER fixture_fail_second BEFORE INSERT ON tasks WHEN NEW.title='docs' BEGIN SELECT RAISE(ABORT,'fixture second insert failure'); END")
            before=snapshot(c)
        res=invoke(GOOD)
        self.assertFalse(res.ok);self.assertIn("IntegrityError",res.reason)
        with contextlib.closing(native_connect(path)) as c:
            self.assertEqual(snapshot(c),before);integrity(c)
            c.execute("DROP TRIGGER fixture_fail_second")
        print("FANOUT_ATOMIC_ROLLBACK",res.reason,"zero mutation before retry",flush=True)
        retry=invoke(GOOD)
        with contextlib.closing(native_connect(path)) as c:inspect_graph(c,retry)
    def test_D_concurrent_fanout_same_root(self):
        path=RUN/"concurrent.sqlite";seed(path)
        barrier=threading.Barrier(2,timeout=10);answers=[];errors=[];lock=threading.Lock()
        def aux(*a,**kw):
            barrier.wait()
            return json.dumps(GOOD),""
        def actor():
            try:
                ans=dec.decompose_task("root",author="qa-fixture")
                with lock:answers.append(ans)
            except BaseException as e:
                with lock:errors.append(repr(e))
        with patch.object(dec,"_load_routing",return_value=routing()),patch.object(dec,"_call_aux",side_effect=aux):
            threads=[threading.Thread(target=actor) for _ in range(2)]
            for t in threads:t.start()
            for t in threads:t.join(15)
        self.assertFalse(any(t.is_alive() for t in threads));self.assertEqual(errors,[])
        self.assertEqual(sorted(a.ok for a in answers),[False,True])
        with contextlib.closing(native_connect(path)) as c:inspect_graph(c,next(a for a in answers if a.ok))
        print("FANOUT_CONCURRENT",[a.ok for a in answers],"single lineage event",flush=True)
if __name__=="__main__":unittest.main(verbosity=2)
