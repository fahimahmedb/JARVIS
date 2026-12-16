"""Synthetic only; test catalog-bound optional document route."""
import unittest
from jarvis.core import Store, digest
from jarvis.supervisor import Supervisor, stage, origin_for
from test_supervisor import SupervisorTests as Fixture

class CatalogIsolation(Fixture):
    def setup_pair(self):
        alpha, _, _ = self.create("alpha", two=False)
        beta, repo, specs = self.create("beta", two=False)
        specs[0]["priority"] = 100
        self.write_commit(repo, "beta", specs, "higher priority foreign")
        ident = Supervisor(self.store,[beta]).admit_next()["task_id"]
        return alpha,beta,ident

    def submit_bound(self,memory):
        snap=memory.snapshot()
        source=snap.tasks[0]
        spec=dict(source.spec)
        spec["name"]=stage(self.cache,source)
        return self.store.submit(memory.project,**spec,origin=origin_for(snap,source), observed_event_count=self.store.status()["event_count"])["task_id"]

    def row(self,ident):
        return next(t for t in self.store.status()["tasks"] if t["id"]==ident)

    def cycle_local(self,alpha):
        def reader(grant,claim):
            self.assertEqual(grant.project,"alpha")
            return self._read_document_pages(alpha,grant,claim)
        return Supervisor(self.store,[alpha]).cycle(document_observer=reader)

    def assert_isolation(self,alpha,foreign,local=None):
        before=self.row(foreign)
        event_count=self.store.db.execute("SELECT count(*) FROM events WHERE task_id=?", (foreign,)).fetchone()[0]
        result=self.cycle_local(alpha)
        after=self.row(foreign)
        print("CATALOG",before["status"],after["status"],result,flush=True)
        self.assertEqual(after,before,"foreign task changed by catalog-bound cycle")
        self.assertEqual(self.store.db.execute("SELECT count(*) FROM events WHERE task_id=?", (foreign,)).fetchone()[0],event_count)
        self.assertEqual(result["execution"]["status"],"DONE_VERIFIED")
        if local is not None:
            self.assertEqual(result["execution"]["task_id"],local)
        receipts=self.store.status()["receipts"]
        self.assertEqual(len(receipts),1)
        self.assertNotEqual(receipts[0]["task_id"],foreign)

    def test_foreign_pending_cannot_be_claimed(self):
        a,b,foreign=self.setup_pair()
        local=self.submit_bound(a)
        self.assert_isolation(a,foreign,local)

    def test_foreign_pending_cannot_suppress_local_admission(self):
        a,b,foreign=self.setup_pair()
        self.assert_isolation(a,foreign)

    def test_foreign_expired_lease_is_not_reconciled(self):
        a,b,foreign=self.setup_pair()
        self.store.claim("beta-worker",seconds=1,now=1,allowed_projects=("beta",))
        self.assertEqual(self.row(foreign)["status"],"LEASED")
        local=self.submit_bound(a)
        self.assert_isolation(a,foreign,local)

    def test_default_cycle_keeps_global_semantics(self):
        a,b,foreign=self.setup_pair()
        r=Supervisor(self.store,[a]).cycle()
        self.assertEqual(r["execution"]["task_id"],foreign)
        self.assertEqual(r["execution"]["status"],"DONE_VERIFIED")

    def test_same_catalog_unbound_refuses_before_read(self):
        a,_,specs=self.create("alpha",two=False)
        spec=dict(specs[0]);spec["name"]=stage(self.cache,a.snapshot().tasks[0])
        ident=self.store.submit("alpha",**spec)["task_id"]
        r=Supervisor(self.store,[a]).cycle(document_observer=lambda *_:self.fail("observer"))
        self.assertEqual(r["execution"]["task_id"],ident)
        self.assertEqual(r["execution"]["reason"],"DOCUMENT_SCOPE_PRE_EFFECT_REFUSED")
        self.assertEqual(self.row(ident)["status"],"BLOCK")
        self.assertEqual(self.store.status()["receipts"],[])

def correct(core,sup):
    def rep(s,a,b):
        assert s.count(a)==1, a
        return s.replace(a,b,1)
    core=rep(core,'def run_once(self, owner="local-worker", available=("local",), *, _prepare_claim=None):',
                  'def run_once(self, owner="local-worker", available=("local",), *, _prepare_claim=None, _allowed_projects=None):')
    core=rep(core,'        lease = self.claim(owner, available=available)\n        if lease is None:',
                  '        lease = (self.claim(owner, available=available) if _allowed_projects is None else\n                 self.claim(owner, available=available, allowed_projects=_allowed_projects))\n        if lease is None:')
    sup=rep(sup,'    def admit_next(self):','    def admit_next(self, *, _allowed_projects=None):')
    sup=rep(sup,'if any(t["status"] in {"PENDING","LEASED"} and not projects[t["project"]]["stopped"] for t in existing.values()):',
                'if any(t["status"] in {"PENDING","LEASED"} and not projects[t["project"]]["stopped"]\n               and (_allowed_projects is None or t["project"] in _allowed_projects) for t in existing.values()):')
    sup=rep(sup,'        admission=self.admit_next()\n','        allowed_projects = tuple(m.project for m in self.memories) if document_observer is not None else None\n        admission = (self.admit_next() if allowed_projects is None else\n                     self.admit_next(_allowed_projects=allowed_projects))\n')
    sup=rep(sup,'execution = self.store.run_once(owner="supervisor-worker", _prepare_claim=prepare_claim)',
                'execution = self.store.run_once(owner="supervisor-worker", _prepare_claim=prepare_claim,\n                                        _allowed_projects=allowed_projects)')
    return core,sup
