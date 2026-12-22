"""Exercise the advisory projection with the genuine reserved synthetic queue."""
from dataclasses import replace
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from jarvis.core import Store, Refusal, canonical, digest
from jarvis.document_observation_budget import ObservationAllowance
from jarvis.document_service import FixtureMission, fixture_order_queue_sha
from jarvis.m03_advisory_preclaim import DECL, M02_FIELDS, for_m02, project, same_controller_context
from jarvis.memory import GitMemory
from jarvis.supervisor import Supervisor, task_id


def git(repo,*args):
    env=dict(PATH=os.defpath, LANG="C",GIT_CONFIG_NOSYSTEM="1",GIT_CONFIG_GLOBAL="/dev/null",
             GIT_AUTHOR_DATE="2000-01-01T00:00:00+00:00",GIT_COMMITTER_DATE="2000-01-01T00:00:00+00:00")
    return subprocess.check_output(["git","-c","protocol.allow=never","-c","core.hooksPath=/dev/null",
                                    "-c","user.name=Fixture","-c","user.email=fixture@local.invalid",
                                    *args],cwd=repo,env=env,text=True,timeout=5).strip()


class PreclaimAdvice(unittest.TestCase):
    def setUp(self):
        shelf=TemporaryDirectory();self.addCleanup(shelf.cleanup)
        root=Path(shelf.name); repo=root/"docs";repo.mkdir(); cache=root/"cache";cache.mkdir()
        self.db=root/"state.sqlite";self.cache=cache
        self.store=Store(self.db,cache,create=True);self.addCleanup(self.store.close)
        body=b"Synthetic only\n"; source=digest(body)
        self.spec=dict(op="sha256",name="demo.txt",expected=source,source_sha=source,label="Fixture",
                       priority=1,capability="local")
        self.name="demo"
        git(repo,"init","-q","-b","main")
        (repo/self.spec["name"]).write_bytes(body)
        (repo/"jarvis.json").write_text(canonical(dict(project=self.name,tasks=[self.spec])))
        git(repo,"add","-A");git(repo,"commit","-qm","Synthetic project")
        self.commit=git(repo,"rev-parse","HEAD")
        self.sup=Supervisor(self.store,[GitMemory(root,repo.name,self.name)])
        def never():
            raise AssertionError("advisory projection must not run a resolver")
        self.tid=task_id(self.name,self.spec)
        self.order=FixtureMission(self.name,self.tid,self.spec["name"],2,"1"*64,"2"*64,never,
                                  observation_allowance=ObservationAllowance(5,"4"*64),require_queued=True)

    def admit(self, *, reserved=True):
        if reserved:
            result=self.sup.admit_next(_allowed_projects=(self.name,),_available=("local",),
                         _fixture_eligible=frozenset({self.tid}),
                         _fixture_reservations={self.tid:fixture_order_queue_sha(self.order)})
        else:
            result=self.sup.admit_next()
        self.assertEqual(result["task_id"],self.tid)
        origin=self.store.provenance(self.tid)
        return dict(schema=DECL,project=self.name,task_id=self.tid,source_commit=self.commit,
                    objective_version=2,request_digest="1"*64,queue_order_sha256=fixture_order_queue_sha(self.order),
                    origin_sha256=digest(canonical(origin).encode()),work_budget=7,verification_reserve=2,
                    basis_task_id="a"*64,basis_report_sha256="b"*64)

    def observe(self, manifest, *, store=None,order=None,pin=None):
        raw=canonical(manifest).encode()
        return project(store or self.store,order or self.order,raw,expected_manifest_sha256=pin or digest(raw))

    def test_exact_preclaim_proj_does_not_change_queue_or_allow_worker(self):
        m=self.admit(); before=self.store.status()
        r=self.observe(m)
        self.assertEqual(r["phase"],"PENDING_PRECLAIM")
        self.assertEqual((r["generation"],r["attempts"]), (0,0))
        self.assertEqual((r["work_budget"],r["verification_reserve"],r["planned_observations"]),(7,2,5))
        self.assertEqual((r["basis_task_id"],r["basis_report_sha256"]),("a"*64,"b"*64))
        self.assertFalse(r["authority_granted"] or r["lease_issued"] or r["basis_verified_by_projection"])
        self.assertEqual(r["projection_sha256"],
                         digest(canonical({k:v for k,v in r.items() if k!="projection_sha256"}).encode()))
        exported=for_m02(r)
        self.assertEqual(tuple(exported),M02_FIELDS)
        self.assertNotIn("authority_granted",exported)
        self.assertEqual(exported["request_digest"],"1"*64)
        with self.assertRaisesRegex(Refusal,"PROJECTION_DIGEST"):
            for_m02(dict(r, phase="FAKE_PHASE"))
        self.assertEqual(before,self.store.status())
        self.assertIsNone(self.store.claim("ordinary-worker",allowed_projects=(self.name,)))

    def test_stop_in_a_separate_session_beats_a_pinned_preclaim(self):
        m=self.admit()
        initial=self.observe(m)
        with Store(self.db,self.cache) as second:
            second.stop()
            current=self.observe(m)
            self.assertEqual(current["phase"],"STOPPED_NO_ADVICE")
            self.assertTrue(current["global_stop"])
            self.assertGreater(current["snapshot_event_count"],initial["snapshot_event_count"])
            self.assertNotEqual(current["projection_sha256"],initial["projection_sha256"])
            second.stop(value=False)
            resumed=self.observe(m)
            self.assertEqual(for_m02(initial),for_m02(resumed))
            self.assertFalse(same_controller_context(initial,resumed))
            self.assertTrue(same_controller_context(resumed,self.observe(m)))
            second.stop(project=self.name)
            scoped=self.observe(m)
            self.assertTrue(scoped["project_stop"])
            self.assertFalse(scoped["global_stop"])
            self.assertEqual(scoped["phase"],"STOPPED_NO_ADVICE")

    def test_reopening_same_snapshot_does_not_revive_a_stale_advice(self):
        m=self.admit()
        earlier=self.observe(m)
        with Store(self.db,self.cache) as second:
            later=self.observe(m,store=second)
        self.assertEqual(for_m02(earlier),for_m02(later))
        self.assertEqual(earlier["snapshot_event_count"],later["snapshot_event_count"])
        self.assertNotEqual(earlier["controller_instance"],later["controller_instance"])
        self.assertFalse(same_controller_context(earlier,later))

    def test_ordinary_queue_cannot_be_promoted(self):
        m=self.admit(reserved=False)
        before=self.store.status()
        with self.assertRaisesRegex(Refusal,"RESERVATION_MISMATCH"):
            self.observe(m)
        self.assertEqual(before,self.store.status())

    def test_wrong_version_digest_origin_and_budget_refuse_without_effect(self):
        m=self.admit(); before=self.store.status()
        cases=(("objective_version",3,"ORDER_MISMATCH"),("request_digest","0"*64,"ORDER_MISMATCH"),
               ("source_commit","0"*40,"ORIGIN_MISMATCH"),("origin_sha256","3"*64,"ORIGIN_MISMATCH"),
               ("work_budget",6,"MEASURED_WORK_NOT_WITHIN_BUDGET"))
        for k,v,code in cases:
            with self.subTest(k=k), self.assertRaisesRegex(Refusal,code):
                self.observe(dict(m,**{k:v}))
        with self.assertRaisesRegex(Refusal,"MANIFEST_PIN"):
            self.observe(m,pin="9"*64)
        self.assertEqual(before,self.store.status())

    def test_pending_retry_is_not_a_fresh_preclaim(self):
        m=self.admit()
        # Isolated fixture: draw the edge state that the observer must not
        # reinterpret as a first attempt, without exercising any effect.
        with self.store.tx():
            self.store.db.execute("UPDATE tasks SET attempts=1,generation=1 WHERE id=?", (self.tid,))
        self.assertEqual(self.observe(m)["phase"],"RETRY_PENDING_NO_ADVICE")

    def test_missing_measured_budget_and_stale_self_reference_refuse(self):
        m=self.admit()
        with self.assertRaisesRegex(Refusal,"MEASURED_WORK_NOT_WITHIN_BUDGET"):
            self.observe(m,order=replace(self.order,observation_allowance=None))
        with self.assertRaisesRegex(Refusal,"BASIS_IDENTITY"):
            self.observe(dict(m,basis_task_id=self.tid))
        with self.assertRaisesRegex(Refusal,"BASIS_IDENTITY"):
            self.observe(dict(m,basis_report_sha256=None))
        r=self.observe(dict(m,basis_task_id=None,basis_report_sha256=None))
        self.assertIsNone(r["basis_task_id"])
        self.assertIsNone(r["basis_report_sha256"])


if __name__=="__main__":
    unittest.main()
