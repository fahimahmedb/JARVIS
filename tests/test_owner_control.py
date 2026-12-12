import base64
import http.client
import json
import os
import select
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from urllib.parse import urlencode
from jarvis.__main__ import VAR
from jarvis.core import Store,Refusal,digest
from jarvis.owner_auth import init_key,read_key
from jarvis.pilot import Workspace

ROOT=Path(__file__).resolve().parents[1]
class OwnerControlTests(unittest.TestCase):
    def setUp(self):
        VAR.mkdir(mode=0o700,exist_ok=True)
        self.tmp=tempfile.TemporaryDirectory(prefix="synthetic-owner-",dir=VAR)
        self.root=Path(self.tmp.name);self.name=self.root.name
        (self.root/"repos").mkdir();self.cache=self.root/"cache";self.cache.mkdir()
        self.a="synthetic-a";self.b="synthetic-b"
        catalog=[{"repo":p,"project":p} for p in (self.a,self.b)]
        (self.root/"catalog.json").write_text(json.dumps({"projects":catalog}))
        self.w=Workspace(self.name);self.db=self.w.db
        self.data=b"synthetic owner control\n"
        for p in (self.a,self.b):
            repo=self.root/"repos"/p;repo.mkdir()
            def git(*args):
                return subprocess.check_output(["git","-c","user.name=Owner Fixture","-c","user.email=fixture@local.invalid",*args],cwd=repo,text=True)
            git("init","-q","-b","main")
            (repo/"source.txt").write_bytes(self.data)
            (repo/"jarvis.json").write_text(json.dumps({"project":p,"tasks":[dict(op="line_count",name="source.txt",expected=1,source_sha=digest(self.data),label="synthetic evidence",priority=10,capability="local")]}))
            git("add","-A");git("commit","-qm","fixture")
        with Store(self.db,self.cache,create=True):pass
        self.p=None
    def tearDown(self):
        if self.p is not None:
            if self.p.poll() is None:self.p.terminate()
            try:self.p.communicate(timeout=5)
            except subprocess.TimeoutExpired:self.p.kill();self.p.communicate(timeout=5)
        self.tmp.cleanup()
    def args(self,*extra):
        return [sys.executable,"-m","jarvis.dashboard","--workspace",self.name,"--port","0","--duration","30",*extra]
    def start(self):
        created=subprocess.run(self.args("--init-auth"),cwd=ROOT,capture_output=True,text=True,check=True)
        self.assertEqual(json.loads(created.stdout),{"status":"OWNER_KEY_CREATED","filename":"owner.key","secret_printed":False})
        self.key=read_key(self.w)
        self.assertNotIn(self.key.decode(),created.stdout+created.stderr)
        self.auth="Basic "+base64.b64encode(b"owner:"+self.key).decode()
        self.p=subprocess.Popen(self.args("--owner-control"),cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        ready,_,_=select.select([self.p.stdout],[],[],10)
        self.assertTrue(ready)
        message=json.loads(self.p.stdout.readline())
        self.assertEqual(message["scope"],"synthetic-owner-control")
        self.port=int(message["url"].rsplit(":",1)[1]);self.origin=message["url"]
        self.assertNotIn(self.key.decode(),json.dumps(message))
    def request(self,method,path,body=None,auth=True,origin=True,extra=None):
        headers={}
        if auth is True:headers["Authorization"]=self.auth
        elif isinstance(auth,str):headers["Authorization"]=auth
        if origin is True:headers["Origin"]=self.origin
        elif isinstance(origin,str):headers["Origin"]=origin
        if body is not None:headers.update({"Content-Type":"application/x-www-form-urlencoded","Accept":"application/json"})
        headers.update(extra or {})
        c=http.client.HTTPConnection("127.0.0.1",self.port,timeout=5)
        try:
            c.request(method,path,body=body,headers=headers)
            r=c.getresponse();raw=r.read().decode()
            return r.status,dict(r.getheaders()),raw
        finally:c.close()
    def snapshot(self):
        status,_,raw=self.request("GET","/api/status")
        self.assertEqual(status,200)
        self.assertNotIn(self.key.decode(),raw)
        return json.loads(raw)
    def control(self,project):
        return next(x for x in self.snapshot()["owner_controls"] if x["project"]==project)
    def post(self,control,**kwargs):
        return self.request("POST","/api/control",urlencode(control),**kwargs)
    def test_owner_auth_and_replay_stale_origin(self):
        self.start()
        self.assertEqual(self.request("GET","/",auth=False)[0],401)
        self.assertEqual(self.request("GET","/api/status",auth="Basic broken")[0],401)
        self.assertEqual(self.request("GET","/",extra={"Host":"foreign.invalid"})[0],403)
        status,_,html=self.request("GET","/")
        self.assertEqual(status,200);self.assertIn("Commandes OWNER locales",html);self.assertNotIn(self.key.decode(),html)
        global_cmd=self.control("global")
        self.assertEqual(self.post(global_cmd,origin=False)[0],403)
        self.assertEqual(self.post(global_cmd,origin="http://foreign.invalid")[0],403)
        self.assertEqual(self.post(global_cmd,auth=False)[0],401)
        self.assertEqual(self.post(dict(global_cmd,token="0"*64))[0],403)
        self.assertEqual(self.post(dict(global_cmd,project="synthetic-unknown"))[0],400)
        self.assertEqual(self.request("POST","/api/control",urlencode(global_cmd)+"&token=duplicate")[0],400)
        with Store(self.db,self.cache) as s:s.simulate_quota(1)
        self.assertEqual(self.post(global_cmd)[0],409)
        global_cmd=self.control("global")
        self.assertEqual(self.post(global_cmd)[0],200)
        after=self.snapshot()
        self.assertTrue(after["global_stop"])
        self.assertEqual(self.post(global_cmd)[0],409)
        self.assertEqual(self.snapshot()["event_count"],after["event_count"])
        self.assertEqual(self.post(self.control("global"))[0],200)
        self.assertFalse(self.snapshot()["global_stop"])
        with Store(self.db,self.cache) as s:
            events=[json.loads(r[0]) for r in s.db.execute("SELECT detail FROM events WHERE kind IN ('STOP','RESUME')")]
            self.assertEqual(len(events),2);self.assertTrue(all(x["actor"]=="OWNER_HTTP_LOCAL" for x in events))
    def test_stop_before_admission_other_project_and_fence(self):
        self.start()
        self.assertEqual(self.snapshot()["tasks"],[])
        self.assertEqual(self.post(self.control(self.a))[0],200)
        with Store(self.db,self.cache) as s:
            result=self.w.step(s)
            self.assertEqual(result["execution"]["status"],"DONE_VERIFIED")
            self.assertEqual([t["project"] for t in s.status()["tasks"]],[self.b])
            self.assertTrue(next(p["stopped"] for p in s.status()["projects"] if p["id"]==self.a))
        self.assertEqual(self.post(self.control(self.a))[0],200)
        with Store(self.db,self.cache) as s:
            r=self.w.step(s)
            self.assertEqual(r["execution"]["status"],"DONE_VERIFIED")
            self.assertEqual(len(s.status()["receipts"]),2)
            (self.cache/"new.txt").write_bytes(self.data)
            s.submit(self.a,"line_count","new.txt",1,digest(self.data))
            lease=s.claim("worker")
        self.assertEqual(self.post(self.control("global"))[0],200)
        with Store(self.db,self.cache) as s:
            self.assertTrue(s.status()["global_stop"])
            with self.assertRaisesRegex(Refusal,"STALE"):s.finish(lease,{"result":1,"source_sha256":digest(self.data),"source_bytes":len(self.data)})
            self.assertEqual(s.run_once()["status"],"STOP")
    def test_key_file_permissions_and_no_overwrite(self):
        p=init_key(self.w);original=read_key(self.w)
        self.assertEqual(p.stat().st_mode&0o777,0o600)
        with self.assertRaises(FileExistsError):init_key(self.w)
        self.assertEqual(read_key(self.w),original)
        p.chmod(0o644)
        with self.assertRaisesRegex(Refusal,"OWNER_KEY_PERMISSIONS"):read_key(self.w)
        proc=subprocess.run(self.args("--owner-control"),cwd=ROOT,capture_output=True,text=True,timeout=10)
        self.assertNotEqual(proc.returncode,0)
        self.assertNotIn(original.decode(),proc.stdout+proc.stderr)
if __name__=="__main__":unittest.main()
