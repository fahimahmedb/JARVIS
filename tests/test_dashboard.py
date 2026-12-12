import http.client
import json
import select
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from jarvis.__main__ import VAR
from jarvis.core import Store,digest

ROOT=Path(__file__).resolve().parents[1]
class DashboardTests(unittest.TestCase):
    def setUp(self):
        VAR.mkdir(mode=0o700,exist_ok=True)
        self.tmp=tempfile.TemporaryDirectory(prefix="synthetic-dashboard-",dir=VAR)
        self.root=Path(self.tmp.name);self.name=self.root.name
        (self.root/"repos").mkdir();self.cache=self.root/"cache";self.cache.mkdir()
        (self.root/"catalog.json").write_text(json.dumps({"projects":[{"repo":"synthetic-view","project":"synthetic-view"}]}))
        data=b"view fixture\n";(self.cache/"view.txt").write_bytes(data)
        self.db=self.root/"state.sqlite"
        with Store(self.db,self.cache,create=True) as s:
            s.submit("synthetic-view","line_count","view.txt",1,digest(data),label="<script>alert(1)</script>")
        self.p=None
    def tearDown(self):
        if self.p is not None:
            if self.p.poll() is None:self.p.terminate()
            try:self.p.communicate(timeout=5)
            except subprocess.TimeoutExpired:self.p.kill();self.p.communicate(timeout=5)
        self.tmp.cleanup()
    def args(self,duration):
        return [sys.executable,"-m","jarvis.dashboard","--workspace",self.name,"--port","0","--duration",str(duration)]
    def start(self):
        self.p=subprocess.Popen(self.args(20),cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        ready,_,_=select.select([self.p.stdout],[],[],10)
        self.assertTrue(ready,"dashboard startup timeout")
        msg=json.loads(self.p.stdout.readline())
        self.assertEqual(msg["status"],"DASHBOARD_READY")
        self.assertTrue(msg["url"].startswith("http://127.0.0.1:"))
        self.port=int(msg["url"].rsplit(":",1)[1])
    def request(self,method,path,headers=None):
        c=http.client.HTTPConnection("127.0.0.1",self.port,timeout=3)
        try:
            c.request(method,path,headers=headers or {})
            r=c.getresponse()
            return r.status,dict(r.getheaders()),r.read().decode()
        finally:c.close()
    def test_real_http_read_only_live_snapshot_and_escaping(self):
        self.start()
        status,headers,body=self.request("GET","/")
        self.assertEqual(status,200)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;",body)
        self.assertNotIn("<script>alert",body)
        self.assertIn("présence du processus non affirmée",body)
        self.assertEqual(headers["Cache-Control"],"no-store")
        self.assertIn("default-src 'none'",headers["Content-Security-Policy"])
        with Store(self.db,self.cache) as s:before=s.status()
        self.assertEqual(self.request("POST","/api/status")[0],405)
        self.assertEqual(self.request("GET","/",{"Host":"foreign.invalid"})[0],403)
        self.assertEqual(self.request("GET","/",{"Origin":"http://foreign.invalid"})[0],403)
        self.assertEqual(self.request("GET","/",{"Sec-Fetch-Site":"cross-site"})[0],403)
        self.assertEqual(self.request("GET","/unknown")[0],404)
        with Store(self.db,self.cache) as s:
            self.assertEqual(s.status(),before)
            self.assertEqual(s.run_once()["status"],"DONE_VERIFIED")
            s.stop()
            after=s.status()
        status,_,raw=self.request("GET","/api/status")
        self.assertEqual(status,200)
        snap=json.loads(raw)
        self.assertTrue(snap["global_stop"])
        self.assertEqual(len(snap["receipts"]),1)
        self.assertEqual(snap["scheduler_liveness"],"NOT_ASSERTED_FROM_HEARTBEAT")
        with Store(self.db,self.cache) as s:self.assertEqual(s.status(),after)
    def test_bounded_process_exits(self):
        p=subprocess.run(self.args(1),cwd=ROOT,capture_output=True,text=True,timeout=10)
        self.assertEqual(p.returncode,0,p.stderr)
        lines=[json.loads(l) for l in p.stdout.splitlines()]
        self.assertEqual(lines[-1],{"status":"DASHBOARD_EXITED","reason":"DURATION_LIMIT"})
        port=int(lines[0]["url"].rsplit(":",1)[1])
        c=http.client.HTTPConnection("127.0.0.1",port,timeout=1)
        try:
            with self.assertRaises(OSError):c.request("GET","/")
        finally:c.close()
if __name__=="__main__":unittest.main()
