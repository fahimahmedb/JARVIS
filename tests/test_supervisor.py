import json
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from jarvis.core import Store,Refusal,digest,canonical
from jarvis.memory import GitMemory
from jarvis.supervisor import Supervisor,cache_name,task_id,stage

class Backend:
    def __init__(self,fn): self.fn=fn
    def propose(self,candidates): return self.fn(candidates)

class SupervisorTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix="jarvis-supervisor-")
        self.base=Path(self.tmp.name)
        self.repos=self.base/"repos";self.repos.mkdir()
        self.cache=self.base/"cache";self.cache.mkdir()
        self.db=self.base/"state.sqlite"
        self.store=Store(self.db,self.cache,create=True)
        self.data=b"alpha\nbeta\n"
    def tearDown(self):
        self.store.close();self.tmp.cleanup()
    def git(self,repo,*args):
        return subprocess.check_output(["git","-c","user.name=Fixture","-c","user.email=fixture@local.invalid",*args],cwd=repo,text=True).strip()
    def write_commit(self,repo,project,tasks,message="fixture"):
        (repo/"jarvis.json").write_text(json.dumps({"project":project,"tasks":tasks}))
        self.git(repo,"add","-A");self.git(repo,"commit","-qm",message)
    def create(self,project,*,bad=False,two=True):
        repo=self.repos/project;repo.mkdir();self.git(repo,"init","-q","-b","main")
        (repo/"evidence.txt").write_bytes(self.data)
        first=dict(op="line_count",name="evidence.txt",expected=2,source_sha=digest(self.data),label="evidence lines",priority=20,capability="local")
        second=dict(first,op="sha256",expected=digest(self.data),priority=10,label="hash evidence")
        specs=[first,second] if two else [first]
        if bad: specs=[dict(first,source_sha="0"*64)]
        self.write_commit(repo,project,specs)
        return GitMemory(self.repos,project,project),repo,specs
    def test_end_to_end_four_tasks_exact_origin_and_reopen(self):
        a,ar,at=self.create("alpha")
        b,br,bt=self.create("beta")
        ss=Supervisor(self.store,[a,b])
        done=[]
        for _ in range(4):
            result=ss.cycle()
            self.assertEqual(result["admission"]["status"],"ADMITTED")
            self.assertEqual(result["execution"]["status"],"DONE_VERIFIED")
            self.assertEqual(result["admission"]["task_id"],result["execution"]["task_id"])
            done.append(result["execution"]["task_id"])
        self.assertEqual(len(set(done)),4)
        snapshot=self.store.status()
        self.assertEqual(len(snapshot["receipts"]),4)
        projects={t["id"]:t["project"] for t in snapshot["tasks"]}
        self.assertNotEqual(projects[done[0]],projects[done[1]])
        for t in snapshot["tasks"]:
            origin=self.store.provenance(t["id"])
            repo=ar if t["project"]=="alpha" else br
            self.assertEqual(origin["commit"],self.git(repo,"rev-parse","HEAD"))
            self.assertEqual(origin["manifest_blob"],self.git(repo,"rev-parse","HEAD:jarvis.json"))
            self.assertEqual(origin["source_blob"],self.git(repo,"rev-parse","HEAD:evidence.txt"))
            self.assertEqual(origin["source_sha"],t["source_sha"])
        self.store.close();self.store=Store(self.db,self.cache)
        self.assertEqual(Supervisor(self.store,[a,b]).cycle()["admission"]["status"],"IDLE_NO_ADMISSIBLE_WORK")
        self.assertEqual(self.store.status(),snapshot)
        self.assertEqual(self.git(ar,"status","--porcelain"),"")
        self.assertEqual(self.git(br,"status","--porcelain"),"")
    def test_bad_project_isolated(self):
        bad,_,_=self.create("bad",bad=True)
        good,_,_=self.create("good",two=False)
        r=Supervisor(self.store,[bad,good]).cycle()
        self.assertEqual(r["execution"]["status"],"DONE_VERIFIED")
        self.assertEqual(r["admission"]["blocks"][0]["project"],"bad")
        self.assertEqual(len(self.store.status()["receipts"]),1)
    def test_backend_park_and_injection_refused(self):
        a,_,_=self.create("a")
        for value,status in [({"decision":"PARK","task_id":None},"PARK"),({"decision":"SELECT","task_id":"0"*64},"BLOCK"),({"decision":"SELECT","task_id":"0"*64,"tool":"shell"},"BLOCK")]:
            r=Supervisor(self.store,[a],Backend(lambda _:value)).cycle()
            self.assertEqual(r["admission"]["status"],status)
            self.assertEqual(self.store.status()["tasks"],[])
    def test_head_drift_during_proposal(self):
        a,repo,_=self.create("a",two=False)
        def change(c):
            (repo/"unrelated.txt").write_text("new canonical commit")
            self.git(repo,"add","-A");self.git(repo,"commit","-qm","head moved")
            return {"decision":"SELECT","task_id":c[0]["task_id"]}
        r=Supervisor(self.store,[a],Backend(change)).cycle()
        self.assertEqual(r["admission"]["reason"],"CANONICAL_HEAD_DRIFT")
        self.assertEqual(self.store.status()["tasks"],[])
    def test_queue_cas_drift_during_proposal(self):
        a,_,_=self.create("a")
        def change(c):
            self.store.simulate_quota(1)
            return {"decision":"SELECT","task_id":c[0]["task_id"]}
        r=Supervisor(self.store,[a],Backend(change)).cycle()
        self.assertEqual(r["admission"]["reason"],"STALE_QUEUE_SNAPSHOT")
        self.assertEqual(self.store.status()["tasks"],[])
    def test_stop_during_plan_and_durable(self):
        a,_,_=self.create("a")
        def change(c):
            self.store.stop()
            return {"decision":"SELECT","task_id":c[0]["task_id"]}
        r=Supervisor(self.store,[a],Backend(change)).cycle()
        self.assertEqual(r["execution"]["status"],"STOP")
        self.assertEqual(self.store.status()["tasks"],[])
        self.store.close();self.store=Store(self.db,self.cache)
        self.assertEqual(Supervisor(self.store,[a]).cycle()["admission"]["status"],"STOP")
    def test_cache_tampering_refused(self):
        a,_,specs=self.create("a",two=False)
        (self.cache/cache_name(specs[0])).write_bytes(b"poisoned")
        r=Supervisor(self.store,[a]).cycle()
        self.assertEqual(r["admission"]["reason"],"CACHE_HASH_MISMATCH")
        self.assertEqual(self.store.status()["tasks"],[])
    def test_no_relabeling_unproven_existing_task(self):
        a,_,specs=self.create("a",two=False)
        spec=dict(specs[0]);spec["name"]=stage(self.cache,a.snapshot().tasks[0])
        t=self.store.submit("a",**spec)
        self.store.run_once()
        r=Supervisor(self.store,[a]).cycle()
        self.assertEqual(r["admission"]["status"],"BLOCK")
        self.assertEqual(r["admission"]["blocks"][0]["reason"],"CONFLICTING_EXISTING_ADMISSION")
        self.assertIsNone(self.store.provenance(t["task_id"]))
        self.assertEqual(len(self.store.status()["receipts"]),1)
    def test_model_cannot_bypass_priority(self):
        a,_,specs=self.create("a")
        low=task_id("a",specs[1])
        def choose(c):
            self.assertEqual(len(c),1)
            return {"decision":"SELECT","task_id":low}
        self.assertEqual(Supervisor(self.store,[a],Backend(choose)).cycle()["admission"]["status"],"BLOCK")
        self.assertEqual(self.store.status()["tasks"],[])
    def test_changed_expected_not_new_work(self):
        a,repo,specs=self.create("a",two=False)
        Supervisor(self.store,[a]).cycle()
        self.write_commit(repo,"a",[dict(specs[0],expected=9)],"contradiction")
        r=Supervisor(self.store,[a]).cycle()
        self.assertEqual(r["admission"]["status"],"BLOCK")
        self.assertEqual(len(self.store.status()["receipts"]),1)
    def test_existing_pending_preferred_and_project_stop_isolated(self):
        a,_,specs=self.create("a")
        b,_,_=self.create("b",two=False)
        spec=dict(specs[0]);spec["name"]=stage(self.cache,a.snapshot().tasks[0])
        self.store.submit("a",**spec)
        self.store.stop("a")
        r=Supervisor(self.store,[a,b]).cycle()
        self.assertEqual(r["execution"]["status"],"DONE_VERIFIED")
        self.assertEqual({t["project"]:t["status"] for t in self.store.status()["tasks"]},{"a":"PENDING","b":"DONE_VERIFIED"})

    def test_challenge_failed_cache_publication_leaves_no_final_file(self):
        a,_,specs=self.create("a",two=False)
        with patch("jarvis.supervisor.os.fsync",side_effect=OSError("synthetic disk failure")):
            r=Supervisor(self.store,[a]).cycle()
        self.assertEqual(r["admission"]["status"],"BLOCK")
        self.assertFalse((self.cache/cache_name(specs[0])).exists())
        self.assertEqual(Supervisor(self.store,[a]).cycle()["execution"]["status"],"DONE_VERIFIED")

    def test_challenge_single_field_origin_corruption_refused(self):
        a,_,_=self.create("a",two=False)
        r=Supervisor(self.store,[a]).cycle()
        ident=r["execution"]["task_id"]
        old=self.store.provenance(ident)
        self.store.db.execute("UPDATE events SET detail=? WHERE task_id=? AND kind='SUBMITTED'",
                              (json.dumps({"origin":dict(old,commit="0"*40)}),ident))
        with self.assertRaisesRegex(Refusal,"ORIGIN"):
            self.store.provenance(ident)


    def test_escalation_records_request_and_admits_only_catalogued_alternative(self):
        a,_,_=self.create("a",two=False)
        b,_,bspecs=self.create("b",two=False)
        alternative=task_id("b",bspecs[0])
        escalation={"request":"A: external deployment","reason":"outside the admitted envelope",
                    "required_data":["OWNER approval","resource grant"]}
        proposal={"decision":"ESCALATE","alternative_task_id":alternative,"escalation":escalation}
        result=Supervisor(self.store,[a,b],Backend(lambda _:proposal)).cycle()
        self.assertEqual(result["admission"]["status"],"ESCALATED_ALTERNATIVE_ADMITTED")
        self.assertEqual(result["admission"]["task_id"],alternative)
        self.assertEqual(result["execution"]["status"],"DONE_VERIFIED")
        tasks=self.store.status()["tasks"]
        self.assertEqual([(t["project"],t["id"]) for t in tasks],[("b",alternative)])
        event=self.store.db.execute("SELECT task_id,detail FROM events WHERE kind='ESCALATION_REQUESTED'").fetchone()
        self.assertEqual(event["task_id"],alternative)
        detail=json.loads(event["detail"])
        self.assertEqual(detail["alternative_task_id"],alternative)
        self.assertEqual(detail["request"],"A: external deployment")
        self.assertEqual(detail["required_data"],["OWNER approval","resource grant"])

    def test_escalation_rejects_out_of_catalog_alternative_and_bad_schema(self):
        a,_,_=self.create("a",two=False)
        b,_,bspecs=self.create("b",two=False)
        alternative=task_id("b",bspecs[0])
        valid={"request":"A","reason":"outside envelope","required_data":["OWNER approval"]}
        proposals=[
            {"decision":"ESCALATE","alternative_task_id":"0"*64,"escalation":valid},
            {"decision":"ESCALATE","alternative_task_id":alternative,"escalation":dict(valid,extra=True)},
            {"decision":"ESCALATE","alternative_task_id":alternative,"escalation":dict(valid,required_data=[])},
            {"decision":"ESCALATE","alternative_task_id":alternative,"escalation":valid,"tool":"shell"},
        ]
        for proposal in proposals:
            with self.subTest(proposal=proposal):
                result=Supervisor(self.store,[a,b],Backend(lambda _,p=proposal:p)).cycle()
                self.assertEqual(result["admission"]["status"],"BLOCK")
                self.assertEqual(self.store.status()["tasks"],[])
                self.assertEqual(self.store.db.execute("SELECT count(*) FROM events").fetchone()[0],0)

    def test_escalation_stop_during_proposal_prevents_cache_and_admission(self):
        a,_,_=self.create("a",two=False)
        b,_,bspecs=self.create("b",two=False)
        alternative=task_id("b",bspecs[0])
        escalation={"request":"A","reason":"outside envelope","required_data":["OWNER approval"]}
        def propose(_):
            self.store.stop()
            return {"decision":"ESCALATE","alternative_task_id":alternative,"escalation":escalation}
        result=Supervisor(self.store,[a,b],Backend(propose)).cycle()
        self.assertEqual(result["admission"]["status"],"STOP")
        self.assertEqual(result["execution"]["status"],"STOP")
        self.assertEqual(self.store.status()["tasks"],[])
        self.assertEqual(list(self.cache.iterdir()),[])
        self.assertEqual([r["kind"] for r in self.store.db.execute("SELECT kind FROM events ORDER BY seq")],["STOP"])

    def test_escalation_event_failure_rolls_back_alternative_admission(self):
        a,_,_=self.create("a",two=False)
        b,_,bspecs=self.create("b",two=False)
        alternative=task_id("b",bspecs[0])
        escalation={"request":"A","reason":"outside envelope","required_data":["OWNER approval"]}
        proposal={"decision":"ESCALATE","alternative_task_id":alternative,"escalation":escalation}
        original=self.store.event
        def fail_escalation(kind,*args,**kwargs):
            if kind=="ESCALATION_REQUESTED":
                raise OSError("SYNTHETIC_ESCALATION_EVENT_FAILURE")
            return original(kind,*args,**kwargs)
        with patch.object(self.store,"event",side_effect=fail_escalation):
            result=Supervisor(self.store,[a,b],Backend(lambda _:proposal)).cycle()
        self.assertEqual(result["admission"]["status"],"BLOCK")
        self.assertEqual(result["admission"]["reason"],"SYNTHETIC_ESCALATION_EVENT_FAILURE")
        self.assertEqual(self.store.status()["tasks"],[])
        self.assertEqual(self.store.db.execute("SELECT count(*) FROM events").fetchone()[0],0)

if __name__=="__main__": unittest.main()
