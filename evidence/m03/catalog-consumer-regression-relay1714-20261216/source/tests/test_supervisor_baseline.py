import json
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from jarvis.core import Store,Refusal,digest,canonical
from jarvis.memory import DocumentGrant, GitMemory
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

    def _document_grant(self, memory):
        snap = memory.snapshot()
        source = snap.tasks[0]
        return DocumentGrant(memory.project, snap.commit,
                             ((source.spec["name"], source.blob),))

    def test_claim_document_scope_claims_only_grant_project_and_returns_callback(self):
        alpha, _, _ = self.create("alpha", two=False)
        beta, _, _ = self.create("beta", two=False)
        first = Supervisor(self.store, [alpha])
        self.assertEqual(first.admit_next()["status"], "ADMITTED")
        supervisor = Supervisor(self.store, [alpha, beta])

        # A valid beta grant cannot claim the pending alpha task.
        self.assertIsNone(supervisor.claim_document_scope(self._document_grant(beta)))
        self.assertEqual(self.store.status()["tasks"][0]["status"], "PENDING")

        lease, callback = supervisor.claim_document_scope(self._document_grant(alpha))
        self.assertEqual(lease["project"], "alpha")
        self.assertTrue(callable(callback))
        self.assertIs(callback(), True)

        # The callback snapshots identity; caller mutation cannot retarget it.
        lease["project"] = "beta"
        self.assertIs(callback(), True)
        self.store.stop("alpha")
        self.assertIs(callback(), False)
        self.store.stop("alpha", value=False)
        self.assertIs(callback(), False)

    def test_claim_document_scope_rejects_untrusted_grant_or_memory(self):
        memory, _, _ = self.create("alpha", two=False)
        supervisor = Supervisor(self.store, [memory])
        self.assertEqual(supervisor.admit_next()["status"], "ADMITTED")

        with self.assertRaisesRegex(Refusal, "DOCUMENT_CONTROLLER_CONFIG_INVALID"):
            supervisor.claim_document_scope(object())
        unknown = DocumentGrant("other", "0" * 40, (("evidence.txt", "1" * 40),))
        with self.assertRaisesRegex(Refusal, "DOCUMENT_PROJECT_NOT_ADMITTED"):
            supervisor.claim_document_scope(unknown)

        class UnavailableMemory:
            project = "alpha"
        unavailable = Supervisor(self.store, [UnavailableMemory()])
        with self.assertRaisesRegex(Refusal, "DOCUMENT_PROJECT_NOT_ADMITTED"):
            unavailable.claim_document_scope(self._document_grant(memory))
        self.assertEqual(self.store.status()["tasks"][0]["status"], "PENDING")

    def test_claim_document_scope_returns_none_without_pending_task_or_under_global_stop(self):
        memory, _, _ = self.create("alpha", two=False)
        supervisor = Supervisor(self.store, [memory])
        grant = self._document_grant(memory)
        self.assertIsNone(supervisor.claim_document_scope(grant))

        self.assertEqual(supervisor.admit_next()["status"], "ADMITTED")
        self.store.stop()
        self.assertIsNone(supervisor.claim_document_scope(grant))

    def test_quarantined_document_scope_never_reclaimed_by_cycle_after_resume(self):
        memory, _, specs = self.create("alpha", two=True)
        supervisor = Supervisor(self.store, [memory])
        first = supervisor.admit_next()
        self.assertEqual(first["status"], "ADMITTED")
        lease, callback = supervisor.claim_document_scope(self._document_grant(memory))
        self.assertEqual(lease["id"], first["task_id"])
        self.assertTrue(callback())
        self.store.stop("alpha")
        self.assertFalse(callback())
        self.store.stop("alpha", value=False)
        self.assertFalse(callback())
        result = supervisor.cycle()
        fresh = task_id("alpha", specs[1])
        self.assertEqual(result["admission"]["task_id"], fresh)
        self.assertEqual(result["execution"]["task_id"], fresh)
        self.assertEqual(result["execution"]["status"], "DONE_VERIFIED")
        tasks = {t["id"]: t for t in self.store.status()["tasks"]}
        self.assertEqual(tasks[lease["id"]]["status"], "BLOCK")
        self.assertEqual(tasks[lease["id"]]["reason"], "STOP_EFFECT_OUTCOME_UNKNOWN")
        self.assertFalse(callback())
        for ident in (lease["id"], fresh):
            self.assertEqual(self.store.db.execute(
                "SELECT count(*) FROM events WHERE task_id=? AND kind='LEASED'",
                (ident,)).fetchone()[0], 1)
        self.assertEqual(len(self.store.status()["receipts"]), 1)
        self.assertEqual(supervisor.cycle()["execution"]["status"], "IDLE_NO_ADMISSIBLE_WORK")

    def test_derived_grant_nominal_preserves_single_lease_lifecycle(self):
        from jarvis.core import observe
        memory, _, _ = self.create("alpha", two=False)
        sup = Supervisor(self.store, [memory])
        self.assertEqual(sup.admit_next()["status"], "ADMITTED")
        lease = self.store.claim("scope-worker", seconds=60)
        events = self.store.status()["event_count"]
        with patch.object(self.store, "claim", side_effect=AssertionError("second claim")):
            grant, claim = sup.document_scope_for_lease(lease)
        self.assertEqual(grant, self._document_grant(memory))
        self.assertIs(claim[0], lease)
        self.assertTrue(claim[1]())
        self.assertEqual(self.store.status()["event_count"], events)
        self.assertEqual(self.store.finish(lease, observe(self.cache, lease["op"], lease["input"]))["status"], "DONE_VERIFIED")
        self.assertFalse(claim[1]())

    def test_derived_grant_rejects_direct_submission_without_origin(self):
        memory, _, specs = self.create("alpha", two=False)
        spec = dict(specs[0])
        spec["name"] = stage(self.cache, memory.snapshot().tasks[0])
        self.store.submit("alpha", **spec)
        lease = self.store.claim("scope-worker", seconds=60)
        with self.assertRaisesRegex(Refusal, "DOCUMENT_LEASE_ORIGIN_UNAVAILABLE"):
            Supervisor(self.store, [memory]).document_scope_for_lease(lease)

    def test_derived_grant_rejects_canonical_head_drift(self):
        memory, repo, specs = self.create("alpha", two=False)
        sup = Supervisor(self.store, [memory])
        sup.admit_next()
        lease = self.store.claim("scope-worker", seconds=60)
        (repo/"unrelated.txt").write_text("new canonical commit")
        self.write_commit(repo, "alpha", specs, "head drift")
        with self.assertRaisesRegex(Refusal, "DOCUMENT_LEASE_ORIGIN_MISMATCH"):
            sup.document_scope_for_lease(lease)

    def test_derived_grant_rejects_other_source_even_with_consistent_origin_digest(self):
        from jarvis.supervisor import origin_for
        memory, repo, specs = self.create("alpha", two=False)
        other = b"gamma\n"
        (repo/"second.txt").write_bytes(other)
        second = dict(specs[0], name="second.txt", source_sha=digest(other), expected=1, priority=10)
        self.write_commit(repo, "alpha", [specs[0], second], "two sources")
        sup = Supervisor(self.store, [memory])
        sup.admit_next()
        lease = self.store.claim("scope-worker", seconds=60)
        snap = memory.snapshot()
        forged = origin_for(snap, next(s for s in snap.tasks if s.spec["name"]=="second.txt"))
        self.store.db.execute("UPDATE events SET detail=? WHERE task_id=? AND kind='SUBMITTED'",
            (canonical({"origin":forged,"origin_sha256":digest(canonical(forged).encode())}),lease["id"]))
        self.assertEqual(self.store.provenance(lease["id"]), forged)
        with self.assertRaisesRegex(Refusal, "DOCUMENT_LEASE_ORIGIN_MISMATCH"):
            sup.document_scope_for_lease(lease)

    def test_derived_grant_rejects_stale_or_malformed_lease_identity(self):
        memory, _, _ = self.create("alpha", two=False)
        sup = Supervisor(self.store, [memory])
        sup.admit_next()
        lease = self.store.claim("scope-worker", seconds=60)
        for invalid in (None, dict(lease, generation=True)):
            with self.assertRaisesRegex(Refusal, "INVALID_LEASE_SCOPE"):
                sup.document_scope_for_lease(invalid)
        with self.assertRaisesRegex(Refusal, "STALE_OR_STOPPED_LEASE"):
            sup.document_scope_for_lease(dict(lease, generation=lease["generation"]+1))
        with self.assertRaisesRegex(Refusal, "M03_SCOPE_GRANT_MISMATCH"):
            sup.document_scope_for_lease(dict(lease, project="other"))

    def test_derived_grant_rejects_memory_not_in_supervisor_catalog(self):
        alpha, _, _ = self.create("alpha", two=False)
        beta, _, _ = self.create("beta", two=False)
        Supervisor(self.store, [alpha]).admit_next()
        lease = self.store.claim("scope-worker", seconds=60)
        with self.assertRaisesRegex(Refusal, "DOCUMENT_PROJECT_NOT_ADMITTED"):
            Supervisor(self.store, [beta]).document_scope_for_lease(lease)

    def test_derived_grant_rechecks_scope_after_snapshot(self):
        memory, _, _ = self.create("alpha", two=False)
        sup = Supervisor(self.store, [memory])
        sup.admit_next()
        lease = self.store.claim("scope-worker", seconds=60)
        original = memory.snapshot
        def stop_after_snapshot():
            snap = original()
            self.store.stop("alpha")
            return snap
        with patch.object(memory, "snapshot", side_effect=stop_after_snapshot):
            with self.assertRaisesRegex(Refusal, "STALE_OR_STOPPED_LEASE"):
                sup.document_scope_for_lease(lease)
        self.assertEqual(self.store.status()["tasks"][0]["reason"], "STOP_EFFECT_OUTCOME_UNKNOWN")

if __name__=="__main__": unittest.main()
