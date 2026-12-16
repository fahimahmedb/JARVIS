"""New synthetic capability tests; no real worker or service."""
from jarvis.supervisor import Supervisor, stage, origin_for
from test_supervisor import SupervisorTests as Fixture

class CapabilityIsolation(Fixture):
    def make_mixed(self, only_mac=False):
        a, repo, specs = self.create("alpha", two=not only_mac)
        specs[0]["capability"]="mac"
        specs[0]["priority"]=100
        self.write_commit(repo,"alpha",specs,"mixed capability fixture")
        return a

    def submit_mac(self,a):
        snap=a.snapshot()
        source=next(s for s in snap.tasks if s.spec["capability"]=="mac")
        spec=dict(source.spec)
        spec["name"]=stage(self.cache,source)
        return self.store.submit(a.project,**spec,origin=origin_for(snap,source),
                                 observed_event_count=self.store.status()["event_count"])["task_id"]

    def row(self,ident):
        return next(t for t in self.store.status()["tasks"] if t["id"]==ident)

    def cycle(self,a):
        def reader(grant,claim):
            self.assertEqual(claim[0]["capability"],"local")
            return self._read_document_pages(a,grant,claim)
        return Supervisor(self.store,[a]).cycle(document_observer=reader)

    def local_progress(self,a,ident):
        before=self.row(ident)
        count=self.store.db.execute("SELECT count(*) FROM events WHERE task_id=?",(ident,)).fetchone()[0]
        r=self.cycle(a)
        print("CAPABILITY",before["status"],self.row(ident)["status"],r,flush=True)
        self.assertEqual(self.row(ident),before)
        self.assertEqual(self.store.db.execute("SELECT count(*) FROM events WHERE task_id=?",(ident,)).fetchone()[0],count)
        self.assertEqual(r["execution"]["status"],"DONE_VERIFIED")
        self.assertEqual(self.row(r["execution"]["task_id"])["capability"],"local")
        self.assertEqual(len(self.store.status()["receipts"]),1)

    def test_existing_mac_pending_does_not_starve_local(self):
        a=self.make_mixed()
        ident=self.submit_mac(a)
        self.local_progress(a,ident)

    def test_high_priority_mac_not_admitted_by_local_route(self):
        a=self.make_mixed()
        r=self.cycle(a)
        print("CAPABILITY priority",r,self.store.status()["tasks"],flush=True)
        self.assertEqual(r["execution"]["status"],"DONE_VERIFIED")
        self.assertEqual([t["capability"] for t in self.store.status()["tasks"]],["local"])

    def test_mac_only_returns_idle_without_mutation(self):
        a=self.make_mixed(only_mac=True)
        before=self.store.status()
        r=self.cycle(a)
        print("CAPABILITY only mac",r,flush=True)
        self.assertEqual(r["admission"]["status"],"IDLE_NO_ADMISSIBLE_WORK")
        self.assertEqual(r["execution"]["status"],"IDLE_NO_ADMISSIBLE_WORK")
        self.assertEqual(self.store.status(),before)

    def test_expired_mac_lease_unchanged_local_progress(self):
        a=self.make_mixed()
        ident=self.submit_mac(a)
        lease=self.store.claim("fixture-mac",seconds=1,now=1,available=("mac",),allowed_projects=("alpha",))
        self.assertEqual(lease["id"],ident)
        self.assertEqual(self.row(ident)["status"],"LEASED")
        self.local_progress(a,ident)

    def test_legacy_global_cycle_still_parks_mac_and_then_progresses(self):
        a=self.make_mixed()
        sup=Supervisor(self.store,[a])
        r=sup.cycle()
        self.assertEqual(r["admission"]["status"],"ADMITTED")
        self.assertEqual(r["execution"]["status"],"IDLE_NO_ADMISSIBLE_WORK")
        mac=self.store.status()["tasks"][0]
        self.assertEqual((mac["capability"],mac["status"],mac["reason"]),("mac","PARK","CAPABILITY_UNAVAILABLE"))
        r=sup.cycle()
        self.assertEqual(r["execution"]["status"],"DONE_VERIFIED")

def correct(core,sup):
    def rep(s,a,b):
        assert s.count(a)==1,a
        return s.replace(a,b,1)
    sup=rep(sup,'def admit_next(self, *, _allowed_projects=None):',
                'def admit_next(self, *, _allowed_projects=None, _available=None):')
    sup=rep(sup,'and (_allowed_projects is None or t["project"] in _allowed_projects) for t in existing.values()):',
                'and (_allowed_projects is None or t["project"] in _allowed_projects)\n               and (_available is None or t["capability"] in _available) for t in existing.values()):')
    sup=rep(sup,'                spec=source.spec\n                ident=task_id(snap.project,spec)',
                '                spec=source.spec\n                if _available is not None and spec["capability"] not in _available:\n                    continue\n                ident=task_id(snap.project,spec)')
    sup=rep(sup,'        admission = (self.admit_next() if allowed_projects is None else\n                     self.admit_next(_allowed_projects=allowed_projects))',
                '        available = ("local",)\n        admission = (self.admit_next() if allowed_projects is None else\n                     self.admit_next(_allowed_projects=allowed_projects, _available=available))')
    sup=rep(sup,'execution = self.store.run_once(owner="supervisor-worker", _prepare_claim=prepare_claim,',
                'execution = self.store.run_once(owner="supervisor-worker", available=available, _prepare_claim=prepare_claim,')
    return core,sup
