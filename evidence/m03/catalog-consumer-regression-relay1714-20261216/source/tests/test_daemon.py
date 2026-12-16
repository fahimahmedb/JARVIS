import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from jarvis.core import Store, digest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = """
from pathlib import Path
import sys
from jarvis.daemon import serve
serve(Path(sys.argv[1]),Path(sys.argv[2]),float(sys.argv[3]),int(sys.argv[4]),int(sys.argv[5]))
"""

class DaemonTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="jarvis-daemon-")
        self.base = Path(self.tmp.name)
        self.fixtures = self.base / "fixtures"
        self.fixtures.mkdir()
        self.db = self.base / "state.sqlite"
        self.status = self.db.with_suffix(".scheduler.json")
        self.children = []
        with Store(self.db, self.fixtures, create=True):
            pass

    def tearDown(self):
        for p in self.children:
            if p.poll() is None:
                p.kill()
            p.communicate(timeout=10)
        self.tmp.cleanup()

    def submit(self, project="p", name="a.txt"):
        data = b"a\nb\n"
        (self.fixtures/name).write_bytes(data)
        with Store(self.db,self.fixtures) as s:
            return s.submit(project,"line_count",name,2,digest(data))

    def snapshot(self):
        with Store(self.db,self.fixtures) as s:
            return s.status()

    def start(self, wakes=40, interval=.1, batch=2, script=SCRIPT):
        p = subprocess.Popen([sys.executable,"-c",script,str(self.db),str(self.fixtures),str(interval),str(batch),str(wakes)],
                             cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        self.children.append(p)
        return p

    def wait(self, pred, timeout=15):
        end=time.monotonic()+timeout
        while time.monotonic()<end:
            if pred():
                return
            time.sleep(.05)
        self.fail("condition timeout")

    def state(self):
        if self.status.exists():
            return json.loads(self.status.read_text())
        return {}

    def test_detached_client_exits_before_new_work(self):
        launcher = """
import subprocess,sys
p=subprocess.Popen([sys.executable,'-c',sys.argv[1],*sys.argv[2:]],start_new_session=True,
                   stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
print(p.pid)
"""
        pid = int(subprocess.check_output([sys.executable,"-c",launcher,SCRIPT,str(self.db),str(self.fixtures),".1","1","30"],cwd=ROOT,text=True))
        try:
            self.wait(lambda:self.state().get("phase")=="WAITING")
            self.assertEqual(self.state()["pid"],pid)
            self.submit()
            self.wait(lambda:len(self.snapshot()["receipts"])==1)
            self.wait(lambda:self.state().get("phase")=="EXITED")
            self.assertEqual(self.state()["reason"],"WAKE_LIMIT")
        finally:
            if self.state().get("pid")==pid and self.state().get("phase") in {"STARTING","RUNNING","WAITING"}:
                try: os.kill(pid,signal.SIGTERM)
                except ProcessLookupError: pass

    def test_singleton_and_global_stop(self):
        p=self.start(wakes=100)
        self.wait(lambda:self.state().get("phase")=="WAITING")
        instance=self.state()["instance"]
        q=self.start(wakes=1)
        _,err=q.communicate(timeout=10)
        self.assertNotEqual(q.returncode,0)
        self.assertIn("SCHEDULER_ALREADY_RUNNING",err)
        self.assertEqual(self.state()["instance"],instance)
        with Store(self.db,self.fixtures) as s:
            s.stop()
        p.communicate(timeout=10)
        self.assertEqual(p.returncode,0)
        self.assertEqual(self.state()["reason"],"GLOBAL_STOP")
        self.assertTrue(self.snapshot()["global_stop"])
        q=self.start(wakes=1)
        q.communicate(timeout=10)
        self.assertEqual(self.state()["reason"],"GLOBAL_STOP")

    def test_project_stop_other_progress_and_signal(self):
        self.submit("p","a.txt")
        self.submit("q","b.txt")
        with Store(self.db,self.fixtures) as s:
            s.stop("p")
        p=self.start(wakes=100)
        self.wait(lambda:len(self.snapshot()["receipts"])==1)
        p.terminate()
        p.communicate(timeout=10)
        self.assertEqual(p.returncode,0)
        self.assertEqual(self.state()["reason"],"SIGNAL")
        statuses={t["project"]:t["status"] for t in self.snapshot()["tasks"]}
        self.assertEqual(statuses,{"p":"PENDING","q":"DONE_VERIFIED"})

    def test_kill_with_active_lease_and_actual_expiry(self):
        self.submit()
        script = """
import time
from pathlib import Path
import sys
from jarvis.core import Store
from jarvis.daemon import serve
def fault(self,owner,available=('local',)):
    assert self.claim(owner,seconds=1.5)
    (Path(sys.argv[1]).parent/'claim.marker').write_text('claimed')
    time.sleep(60)
Store.run_once=fault
serve(Path(sys.argv[1]),Path(sys.argv[2]),.1,1,1)
"""
        p=self.start(script=script)
        self.wait(lambda:(self.base/"claim.marker").exists())
        self.assertEqual(self.snapshot()["tasks"][0]["status"],"LEASED")
        p.kill()
        p.communicate(timeout=10)
        self.assertEqual(p.returncode,-signal.SIGKILL)
        self.assertEqual(len(self.snapshot()["receipts"]),0)
        q=self.start(wakes=60)
        self.wait(lambda:len(self.snapshot()["receipts"])==1)
        q.terminate()
        q.communicate(timeout=10)
        t=self.snapshot()["tasks"][0]
        self.assertEqual(t["attempts"],2)
        self.assertEqual(t["generation"],2)

    def test_empty_queue_bounded_no_mutation(self):
        before=self.snapshot()
        p=self.start(wakes=3)
        p.communicate(timeout=10)
        self.assertEqual(p.returncode,0)
        self.assertEqual(self.state()["wake"],3)
        self.assertEqual(self.state()["reason"],"WAKE_LIMIT")
        self.assertEqual(self.snapshot(),before)

    def test_invalid_database_fails_closed(self):
        self.db.write_bytes(b"invalid")
        p=self.start(wakes=1)
        p.communicate(timeout=10)
        self.assertNotEqual(p.returncode,0)
        self.assertEqual(self.state()["phase"],"ERROR")

if __name__=="__main__":
    unittest.main()
