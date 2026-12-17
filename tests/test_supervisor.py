import json
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from jarvis.core import Store,Refusal,digest,canonical
from jarvis.memory import DocumentGrant, GitMemory, document_page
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


    def _read_document_pages(self, memory, grant, claim):
        lease, running = claim
        self.assertIs(running(), True)
        self.assertEqual(grant.project, memory.project)
        self.assertEqual(grant.commit, memory.head())
        self.assertEqual(len(grant.sources), 1)
        doc = memory.read_document(grant, grant.sources[0][0])
        return [document_page(doc, i) for i in range(max(1, len(doc.segments)))]

    def test_cycle_document_single_claim_same_fence_and_fixture_receipt(self):
        memory, _, _ = self.create("alpha", two=False)
        supervisor = Supervisor(self.store, [memory])
        seen = []
        def read(grant, claim):
            lease, running = claim
            seen.append((dict(lease), running, grant))
            return self._read_document_pages(memory, grant, claim)
        with patch.object(self.store, "claim", wraps=self.store.claim) as claim_spy, \
                patch.object(self.store, "finish", wraps=self.store.finish) as finish_spy:
            result = supervisor.cycle(document_observer=read)
        self.assertEqual(claim_spy.call_count, 1)
        self.assertEqual(finish_spy.call_count, 1)
        self.assertEqual(len(seen), 1)
        lease, running, grant = seen[0]
        self.assertEqual(finish_spy.call_args.args[0], lease)
        self.assertEqual(result["execution"]["task_id"], lease["id"])
        self.assertEqual(result["execution"]["status"], "DONE_VERIFIED")
        self.assertEqual(result["document_observation"]["status"], "PAGES_VERIFIED")
        self.assertEqual(grant.sources, (("evidence.txt", memory.snapshot().tasks[0].blob),))
        self.assertIs(running(), False)
        self.assertEqual(len(self.store.status()["receipts"]), 1)
        self.assertEqual(self.store.db.execute("SELECT count(*) FROM events WHERE kind='LEASED'").fetchone()[0], 1)

    def test_cycle_document_refuses_unbound_origin(self):
        memory, _, specs = self.create("alpha", two=False)
        spec = dict(specs[0])
        spec["name"] = stage(self.cache, memory.snapshot().tasks[0])
        self.store.submit("alpha", **spec)
        with patch.object(memory, "read_document", side_effect=AssertionError("unexpected read")) as read:
            result = Supervisor(self.store, [memory]).cycle(document_observer=lambda grant, claim: read(grant, grant.sources[0][0]))
        self.assertEqual(read.call_count, 0)
        self.assertEqual(result["document_observation"], {"status":"PRE_EFFECT_REFUSED","reason":"DOCUMENT_LEASE_ORIGIN_UNAVAILABLE"})
        self.assertEqual(result["execution"]["reason"], "DOCUMENT_SCOPE_PRE_EFFECT_REFUSED")
        self.assertEqual(result["execution"]["status"], "BLOCK")
        self.assertEqual(self.store.status()["receipts"], [])

    def test_cycle_document_refuses_withdrawn_manifest(self):
        memory, repo, _ = self.create("alpha", two=False)
        supervisor = Supervisor(self.store, [memory])
        self.assertEqual(supervisor.admit_next()["status"], "ADMITTED")
        self.write_commit(repo, "alpha", [], "withdraw")
        seen = []
        result = supervisor.cycle(document_observer=lambda *args: seen.append(args))
        self.assertEqual(seen, [])
        self.assertEqual(result["document_observation"], {"status":"PRE_EFFECT_REFUSED","reason":"DOCUMENT_LEASE_ORIGIN_MISMATCH"})
        self.assertEqual(result["execution"]["reason"], "DOCUMENT_SCOPE_PRE_EFFECT_REFUSED")
        self.assertEqual(result["execution"]["status"], "BLOCK")
        self.assertEqual(self.store.status()["receipts"], [])

    def test_cycle_document_wrong_page_cannot_credit_fixture(self):
        memory, _, _ = self.create("alpha", two=False)
        def wrong(grant, claim):
            pages = self._read_document_pages(memory, grant, claim)
            pages[0]["text"] = "X" + pages[0]["text"][1:]
            return pages
        result = Supervisor(self.store, [memory]).cycle(document_observer=wrong)
        self.assertEqual(result["document_observation"], {"status":"REFUSED","reason":"DOCUMENT_COVERAGE_SEGMENT_HASH"})
        self.assertEqual(result["execution"]["status"], "BLOCK")
        self.assertEqual(result["execution"]["reason"], "PROPOSAL_MISMATCH")
        self.assertEqual(self.store.status()["receipts"], [])

    def test_cycle_document_global_stop_prevents_observer(self):
        memory, _, _ = self.create("alpha", two=False)
        self.store.stop()
        seen = []
        result = Supervisor(self.store, [memory]).cycle(document_observer=lambda *args: seen.append(args))
        self.assertEqual(seen, [])
        self.assertEqual(result["execution"]["status"], "STOP")
        self.assertEqual(result["document_observation"]["status"], "NOT_EXECUTED")
        self.assertEqual(self.store.status()["receipts"], [])

    def test_cycle_document_stop_during_observation_fences_finish(self):
        memory, _, _ = self.create("alpha", two=False)
        seen = []
        def stop_after_read(grant, claim):
            proposal = self._read_document_pages(memory, grant, claim)
            seen.append(claim[1])
            self.store.stop("alpha")
            self.assertIs(claim[1](), False)
            return proposal
        result = Supervisor(self.store, [memory]).cycle(document_observer=stop_after_read)
        self.assertEqual(result["execution"]["status"], "BLOCK")
        self.assertEqual(result["execution"]["reason"], "STOP_EFFECT_OUTCOME_UNKNOWN")
        task = self.store.status()["tasks"][0]
        self.assertEqual(task["status"], "BLOCK")
        self.assertEqual(task["generation"], 2)
        self.assertEqual(len(seen), 1)
        self.assertIs(seen[0](), False)
        self.assertEqual(self.store.status()["receipts"], [])

    def test_cycle_document_head_drift_after_observation_blocks(self):
        memory, repo, specs = self.create("alpha", two=False)
        def drift(grant, claim):
            proposal = self._read_document_pages(memory, grant, claim)
            self.write_commit(repo, "alpha", [], "withdraw during read")
            return proposal
        result = Supervisor(self.store, [memory]).cycle(document_observer=drift)
        self.assertEqual(result["document_observation"], {"status":"REFUSED","reason":"CANONICAL_HEAD_DRIFT"})
        self.assertEqual(result["execution"]["status"], "BLOCK")
        self.assertEqual(self.store.status()["receipts"], [])

    def test_cycle_document_invalid_observer_does_not_admit(self):
        memory, _, _ = self.create("alpha", two=False)
        with self.assertRaisesRegex(Refusal, "DOCUMENT_OBSERVER_INVALID"):
            Supervisor(self.store, [memory]).cycle(document_observer=object())
        self.assertEqual(self.store.status()["tasks"], [])

    def test_cycle_document_observer_cannot_retarget_finish_lease(self):
        memory, _, _ = self.create("alpha", two=False)
        def mutate(grant, claim):
            proposal = self._read_document_pages(memory, grant, claim)
            claim[0]["owner"] = "other"
            claim[0]["generation"] += 1
            return proposal
        result = Supervisor(self.store, [memory]).cycle(document_observer=mutate)
        self.assertEqual(result["execution"]["status"], "DONE_VERIFIED")
        self.assertEqual(self.store.status()["receipts"][0]["generation"], 1)

    def test_cycle_document_plain_proposal_without_read_refused(self):
        memory, _, _ = self.create("alpha", two=False)
        with patch.object(memory, "read_document", side_effect=AssertionError("not a document read")) as read:
            result = Supervisor(self.store, [memory]).cycle(document_observer=lambda *_: {
                "result": 2, "source_sha256": digest(self.data), "source_bytes": len(self.data)})
        self.assertEqual(read.call_count, 0)
        self.assertEqual(result["execution"]["status"], "BLOCK")
        self.assertEqual(self.store.status()["receipts"], [])

    def test_cycle_document_incomplete_pages_refused(self):
        self.data = b"a"*17000 + b"\n" + b"beta\n"
        memory, _, _ = self.create("alpha", two=False)
        def incomplete(grant, claim):
            pages = self._read_document_pages(memory, grant, claim)
            self.assertEqual(len(pages), 2)
            return pages[:1]
        result = Supervisor(self.store, [memory]).cycle(document_observer=incomplete)
        self.assertEqual(result["document_observation"], {"status":"REFUSED","reason":"DOCUMENT_COVERAGE_COUNT"})
        self.assertEqual(result["execution"]["status"], "BLOCK")
        self.assertEqual(self.store.status()["receipts"], [])

    def test_cycle_document_wrong_blob_refused(self):
        memory, _, _ = self.create("alpha", two=False)
        def wrong(grant, claim):
            pages = self._read_document_pages(memory, grant, claim)
            pages[0]["source_blob"] = "0"*40
            return pages
        result = Supervisor(self.store, [memory]).cycle(document_observer=wrong)
        self.assertEqual(result["document_observation"], {"status":"REFUSED","reason":"DOCUMENT_COVERAGE_SCOPE"})
        self.assertEqual(result["execution"]["status"], "BLOCK")
        self.assertEqual(self.store.status()["receipts"], [])

    def test_cycle_document_valid_pages_do_not_bypass_fixture_verification(self):
        memory, _, _ = self.create("alpha", two=False)
        def tamper(grant, claim):
            pages = self._read_document_pages(memory, grant, claim)
            (self.cache/claim[0]["input"]).write_bytes(b"changed")
            return pages
        result = Supervisor(self.store, [memory]).cycle(document_observer=tamper)
        self.assertEqual(result["document_observation"]["status"], "PAGES_VERIFIED")
        self.assertEqual(result["execution"]["status"], "BLOCK")
        self.assertEqual(result["execution"]["reason"], "PROPOSAL_MISMATCH")
        self.assertEqual(self.store.status()["receipts"], [])

    def test_cycle_document_both_existing_fixture_operations(self):
        memory, _, _ = self.create("alpha", two=True)
        supervisor = Supervisor(self.store, [memory])
        ops = []
        def read(grant, claim):
            ops.append(claim[0]["op"])
            return self._read_document_pages(memory, grant, claim)
        for _ in range(2):
            result = supervisor.cycle(document_observer=read)
            self.assertEqual(result["execution"]["status"], "DONE_VERIFIED")
            self.assertEqual(result["document_observation"]["status"], "PAGES_VERIFIED")
        self.assertEqual(ops, ["line_count", "sha256"])
        self.assertEqual(len(self.store.status()["receipts"]), 2)

if __name__=="__main__": unittest.main()
