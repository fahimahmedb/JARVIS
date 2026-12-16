import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from jarvis.core import Store,Refusal,digest
from jarvis.worker import Worker,WorkerGrant

ROOT=Path(__file__).resolve().parents[1]
SCRIPT="""
import json,sys,time
from pathlib import Path
from jarvis.core import Store
from jarvis.worker import Worker,WorkerGrant
gate=Path(sys.argv[5])
deadline=time.monotonic()+15
while not gate.exists():
    if time.monotonic()>deadline: raise RuntimeError('gate timeout')
    time.sleep(.02)
with Store(Path(sys.argv[1]),Path(sys.argv[2])) as s:
    g=WorkerGrant(sys.argv[3],'assistant',frozenset({sys.argv[4]}),frozenset({'local'}))
    print(json.dumps(Worker(s,g).run_once()))
"""
class WorkerTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix="jarvis-workers-")
        self.root=Path(self.tmp.name);self.cache=self.root/"cache";self.cache.mkdir()
        self.db=self.root/"state.sqlite";self.s=Store(self.db,self.cache,create=True)
        self.data=b"x\n"
        self.a="synthetic-a";self.b="synthetic-b"
        self.children=[]
    def tearDown(self):
        for p in self.children:
            if p.poll() is None:p.kill()
            p.communicate(timeout=10)
        self.s.close();self.tmp.cleanup()
    def task(self,project,name,cap="local",priority=0):
        (self.cache/name).write_bytes(self.data)
        return self.s.submit(project,"line_count",name,1,digest(self.data),priority=priority,capability=cap)["task_id"]
    def worker(self,project,cap="local",name="worker"):
        return Worker(self.s,WorkerGrant(name,"assistant",frozenset({project}),frozenset({cap})))
    def race(self,projects):
        gate=self.root/"gate"
        for i,project in enumerate(projects):
            p=subprocess.Popen([sys.executable,"-c",SCRIPT,str(self.db),str(self.cache),"worker-"+str(i),project,str(gate)],cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            self.children.append(p)
        gate.touch()
        results=[]
        for p in self.children:
            out,err=p.communicate(timeout=20)
            self.assertEqual(p.returncode,0,err)
            results.append(json.loads(out))
        return results
    def test_distinct_scopes_two_processes(self):
        a=self.task(self.a,"a.txt");b=self.task(self.b,"b.txt")
        results=self.race([self.a,self.b])
        self.assertEqual([r["task_id"] for r in results],[a,b])
        self.assertTrue(all(r["status"]=="DONE_VERIFIED" for r in results))
        self.assertEqual(len(self.s.status()["receipts"]),2)
        events=[json.loads(r[0]) for r in self.s.db.execute("SELECT detail FROM events WHERE kind='LEASED'")]
        self.assertEqual({e["owner"] for e in events},{"worker-0","worker-1"})
    def test_overlapping_grants_no_double_integration(self):
        self.task(self.a,"a.txt")
        r=self.race([self.a,self.a])
        self.assertEqual(sorted(x["status"] for x in r),["DONE_VERIFIED","IDLE_NO_SCOPED_WORK"])
        self.assertEqual(len(self.s.status()["receipts"]),1)
    def test_worker_does_not_park_unavailable_capability(self):
        mac=self.task(self.a,"mac.txt","mac",priority=100)
        local=self.task(self.a,"local.txt")
        self.assertEqual(self.worker(self.a).run_once()["task_id"],local)
        t=next(t for t in self.s.status()["tasks"] if t["id"]==mac)
        self.assertEqual(t["status"],"PENDING")
        self.assertEqual(self.worker(self.a,"mac").run_once()["task_id"],mac)
    def test_expired_outside_capability_or_project_not_recovered(self):
        mac=self.task(self.a,"mac.txt","mac")
        other=self.task(self.b,"other.txt")
        self.s.claim("oldmac",seconds=1,available=("mac",),now=100,allowed_projects=(self.a,))
        self.s.claim("oldother",seconds=1,available=("local",),now=100,allowed_projects=(self.b,))
        self.assertIsNone(self.s.claim("local",now=102,allowed_projects=(self.a,)))
        tasks={t["id"]:t for t in self.s.status()["tasks"]}
        self.assertEqual(tasks[mac]["status"],"LEASED")
        self.assertEqual(tasks[other]["status"],"LEASED")
    def test_stop_and_invalid_grant(self):
        self.task(self.a,"a.txt");b=self.task(self.b,"b.txt")
        self.s.stop(self.a)
        self.assertEqual(self.worker(self.a).run_once()["status"],"IDLE_NO_SCOPED_WORK")
        self.assertEqual(self.worker(self.b).run_once()["task_id"],b)
        self.s.stop()
        self.assertEqual(self.worker(self.a).run_once()["status"],"STOP")
        with self.assertRaises(Refusal):WorkerGrant("qa","qa",frozenset({self.a}),frozenset({"local"}))
        with self.assertRaises(Refusal):WorkerGrant("w","assistant",frozenset({"real-project"}),frozenset({"local"}))
if __name__=="__main__":unittest.main()
