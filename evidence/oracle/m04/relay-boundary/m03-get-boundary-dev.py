"""M04/M03 delta: strict_bound_read -> real fixture gh subprocess -> projection.
No network, credential, Hermes installation, actual owner admission or activation.
Portable process fingerprint is synthetic, not native Linux epoch evidence.
Run only with the pinned DEV sources in an isolated scratch.
"""
import hashlib, importlib.util, json, os, pathlib, sqlite3, subprocess, sys, tempfile, time
from pathlib import Path
from contextlib import closing

PINS = {
    "jarvis/__init__.py": "0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51",
    "jarvis/core.py": "c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601",
    "jarvis/model.py": "7bb5dae15b35432b3efdf552f57cdeb5cb0722b4",
    "jarvis/memory.py": "d2082b3e6d81836a878d6eea5275d28a628ce542",
    "jarvis/hermes_document.py": "4857a3b005410efa0966114c4c3d4b968278a6fc",
    "jarvis/github_document.py": "de6eb508a645715e12a81c69dacde5f9a61255de",
    "test_m04_github_reader.py": "a9bc739cba5fba73f6582f46c9c63b0e000487d9",
    "native_bound_read_guard_dev.py": "dcb5cbb8c14e9fc46575f807b2c36342c4a3822c",
}
def need(ok, label):
    if not ok:
        raise AssertionError(label)
def blob(raw):
    return hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()

def main():
    root=Path(__file__).resolve().parent
    for name,pin in PINS.items():
        raw=(root/name).read_bytes()
        need(blob(raw)==pin, "PIN:"+name)
        compile(raw,name,"exec")
    print("PASS_EXACT_INPUT_PINS",len(PINS),flush=True)
    sys.path.insert(0,str(root))
    from jarvis.core import Refusal
    from jarvis.github_document import GhReadOnlyGet, GitHubDocumentReader
    from jarvis.hermes_document import document_result
    from test_m04_github_reader import GitHubReaderTests
    import native_bound_read_guard_dev as m03
    f=GitHubReaderTests("test_exact_membership_and_pagination")
    f.setUp()
    try:
        # Reuse fixture object generator, not its historical test suite.
        f.reader.read_document(f.grant,f.path)
        objects={ep:f.get(ep) for ep in list(dict.fromkeys(f.calls))}
        db=f.root/"board.db"
        marker=f.root/"calls.jsonl"
        pidfile=f.root/"gh-pid"
        home=f.root/"private-home";home.mkdir(mode=0o700);(home/"gh").mkdir(mode=0o700)
        exe=f.root/"gh-fixture"
        with closing(sqlite3.connect(db)) as c:
            c.executescript("""CREATE TABLE tasks(id TEXT PRIMARY KEY,status TEXT,worker_pid INTEGER,current_run_id INTEGER,claim_lock TEXT,claim_expires INTEGER);
            CREATE TABLE task_runs(id INTEGER PRIMARY KEY,task_id TEXT,status TEXT,claim_lock TEXT,claim_expires INTEGER,worker_pid INTEGER,ended_at INTEGER);
            CREATE TABLE task_events(id INTEGER PRIMARY KEY,task_id TEXT,run_id INTEGER,kind TEXT,payload TEXT);""")
        child=subprocess.Popen([sys.executable,"-I","-B","-c","import time;time.sleep(40)"],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            s=db.stat()
            # Synthetic stable fingerprint, explicitly not native Linux epoch proof.
            birth="portable-fixture:1|"+str(child.pid)
            def fp(pid):
                return birth if pid==child.pid and child.poll() is None else None
            a=m03.BoundAuthority("fixture",str(db),s.st_dev,s.st_ino,"task",1,"claim",child.pid,birth,str(f.root/"owner.db"),"session",os.getpid(),123.0)
            flags={"stop":True,"fresh":True,"receipt":True}
            def guard():
                return m03.strict_bound_read(a,fingerprint=fp,stop_clear=lambda:flags["stop"],reconciled=lambda:flags["fresh"],owner_receipt_matches=lambda _:flags["receipt"])
            def change(sql,args=()):
                with closing(sqlite3.connect(db)) as c:
                    with c:c.execute(sql,args)
            def reset():
                flags.update(stop=True,fresh=True,receipt=True)
                marker.unlink(missing_ok=True);pidfile.unlink(missing_ok=True)
                expires=int(time.time())+120
                with closing(sqlite3.connect(db)) as c:
                    with c:
                        for table in ("task_events","task_runs","tasks"):c.execute("DELETE FROM "+table)
                        c.execute("INSERT INTO tasks VALUES (?,?,?,?,?,?)",("task","running",child.pid,1,"claim",expires))
                        c.execute("INSERT INTO task_runs VALUES (?,?,?,?,?,?,?)",(1,"task","running","claim",expires,child.pid,None))
                        for kind,payload in (("worker_bound",dict(pid=child.pid,claim_lock="claim",started_at=birth)),("owner_admitted",dict(db=a.owner_db,session_id=a.session_id,request_id='kanban:["fixture","task",1]',pid=a.owner_pid,birth=a.owner_birth))):
                            c.execute("INSERT INTO task_events(task_id,run_id,kind,payload) VALUES (?,?,?,?)",("task",1,kind,json.dumps(payload)))
                need(guard(),"RESET_GUARD")
            def calls():
                return marker.read_text().splitlines() if marker.exists() else []
            def setup(mode):
                exe.write_text("#!"+sys.executable+"\nimport json,sys,os,pathlib,sqlite3,time\n"
                    +"objects="+repr(objects)+"\n"
                    +"marker=pathlib.Path("+repr(str(marker))+")\n"
                    +"pidfile=pathlib.Path("+repr(str(pidfile))+")\n"
                    +"db="+repr(str(db))+"\nmode="+repr(mode)+"\n"
                    +"assert sys.argv[1:6]==['api','--hostname','github.com','--method','GET']\n"
                    +"assert os.environ.get('GH_TOKEN')=='synthetic-only'\n"
                    +"with marker.open('a') as h:h.write(json.dumps(sys.argv[-1])+'\\n')\n"
                    +"if mode=='revoke_inside_child':\n"
                    +" pidfile.write_text(str(os.getpid()))\n"
                    +" with sqlite3.connect(db) as c:c.execute(\"UPDATE tasks SET status='blocked'\")\n"
                    +" time.sleep(10)\n"
                    +"print(json.dumps(objects[sys.argv[-1]]))\n")
                exe.chmod(0o700)
                return GhReadOnlyGet("fixture/project",exe,home,"synthetic-only",max_calls=12,wall_seconds=20,timeout=4,is_running=guard)
            args={"path":f.path,"commit":f.commit,"find_many":["BLOCK_LATE","not-present"]}
            def project(get):
                reader=GitHubDocumentReader("fixture/project",f.grant.project,get)
                return document_result(f.grant,args,reader.read_document,guard)
            def refuse(fn,label):
                try:fn()
                except Refusal as e:
                    need(str(e) in ("DOCUMENT_REVOKED","GH_CONTROLLER_REVOKED"),label+":"+str(e))
                else:raise AssertionError(label+" returned result")
            reset();get=setup("normal")
            before=db.read_bytes();out=project(get)
            need(len(calls())==7 and out["source_blob"]==f.blob and out["source_bytes"]==len(f.raw),"NOMINAL_IDENTITY")
            need([x["matching_lines"] for x in out["searches"]]==[1,0] and db.read_bytes()==before,"NOMINAL_PROJECTION")
            print("PASS_NOMINAL_GUARD_GET_PROJECTION",len(calls()),"actual children",flush=True)
            reset();get=setup("normal")
            def after_first(ep):
                row=get(ep)
                if len(calls())==1:flags["stop"]=False
                return row
            refuse(lambda:project(after_first),"STOP_AFTER_FIRST_GET")
            need(len(calls())==1,"GET_AFTER_STOP")
            flags["stop"]=True
            refuse(lambda:project(get),"STICKY_REVOKED_TRANSPORT")
            need(len(calls())==1,"REUSED_REVOKED_TRANSPORT")
            print("PASS_STOP_AFTER_FIRST_GET_ZERO_ADDITIONAL_AND_STICKY",flush=True)
            reset();get=setup("revoke_inside_child")
            t=time.monotonic();refuse(lambda:project(get),"CLAIM_REVOKED_IN_CHILD")
            elapsed=time.monotonic()-t
            need(len(calls())==1 and elapsed<4 and pidfile.exists(),"CHILD_REVOKE")
            try:os.kill(int(pidfile.read_text()),0)
            except ProcessLookupError:pass
            else:raise AssertionError("GET_CHILD_STILL_ALIVE")
            print("PASS_DB_REVOKE_IN_GET_CHILD_REAPED",round(elapsed,6),flush=True)
            reset();get=setup("normal");flags["fresh"]=False
            refuse(lambda:project(get),"NO_FRESH_ADMISSION")
            need(not calls(),"GET_WITHOUT_FRESH_ADMISSION")
            print("PASS_NO_FRESH_ADMISSION_ZERO_GET",flush=True)
            # Challenge distinct task/run worker columns versus worker_bound event.
            reset();change("UPDATE tasks SET worker_pid=?",(child.pid+1,))
            print("CHALLENGE_TASK_WORKER_COLUMN_MISMATCH_ACCEPTED",guard(),flush=True)
            reset();change("UPDATE task_runs SET worker_pid=?",(child.pid+1,))
            print("CHALLENGE_RUN_WORKER_COLUMN_MISMATCH_ACCEPTED",guard(),flush=True)
            need(f.git("status","--porcelain")==b"","GIT_FIXTURE_CHANGED")
            print("PASS_SCOPE_M04_M03_GET_GUARD_DEV_FIXTURE_ONLY",flush=True)
        finally:
            if child.poll() is None:child.terminate();child.wait(timeout=5)
    finally:
        f.doCleanups()
    need(not f.root.exists(),"FIXTURE_CLEANUP")
    print("PASS_PRIVATE_FIXTURE_CLEANUP",flush=True)

if __name__=="__main__":
    main()
