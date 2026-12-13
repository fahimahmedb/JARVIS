"""SQLite fixture, genuine distinct Linux processes, no Hermes runtime/credential."""
import json, os, sqlite3, subprocess, sys, tempfile, time
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from native_bound_read_guard_v2_dev import BoundAuthority, strict_bound_read

def proc(pid):
    return Path(f'/proc/{pid}/stat').read_text().rsplit(')',1)[1].split()

def fingerprint(pid):
    try:
        return Path('/proc/sys/kernel/random/boot_id').read_text().strip()+':'+proc(1)[19]+'|'+proc(pid)[19]
    except OSError:
        return None

def alive(pid):
    try:return proc(pid)[0] not in ('Z','X','x')
    except OSError:return False

with tempfile.TemporaryDirectory(prefix='m03-guard-v2-') as tmp:
    p=Path(tmp)/'board.db'; owner=Path(tmp)/'owner.db'
    with closing(sqlite3.connect(p)) as c:
        c.executescript('''CREATE TABLE tasks(id TEXT PRIMARY KEY,status TEXT,current_run_id INTEGER,claim_lock TEXT,claim_expires INTEGER,worker_pid INTEGER,worker_started_at TEXT);
        CREATE TABLE task_runs(id INTEGER PRIMARY KEY,task_id TEXT,status TEXT,claim_lock TEXT,claim_expires INTEGER,worker_pid INTEGER,worker_started_at TEXT,ended_at INTEGER);
        CREATE TABLE task_events(id INTEGER PRIMARY KEY,task_id TEXT,run_id INTEGER,kind TEXT,payload TEXT);''')
    children=[]
    try:
        for _ in range(2):children.append(subprocess.Popen([sys.executable,'-I','-B','-c','import time;time.sleep(30)']))
        submitter,worker=children
        st=p.stat(); a=BoundAuthority('owned',str(p),st.st_dev,st.st_ino,'task',1,'claim',worker.pid,fingerprint(worker.pid),str(owner),'session',os.getpid(),float(proc(os.getpid())[19]),submitter.pid,fingerprint(submitter.pid))
        assert len({a.owner_pid,a.submitter_pid,a.worker_pid})==3
        assert a.worker_fingerprint and a.submitter_fingerprint
        flags={'stop':True,'reconciled':True,'receipt':True}
        def call(authority=a,fp=fingerprint,live=alive):return strict_bound_read(authority,fingerprint=fp,process_alive=live,stop_clear=lambda:flags['stop'],reconciled=lambda:flags['reconciled'],owner_receipt_matches=lambda _:flags['receipt'])
        def change(sql,args=()):
            with closing(sqlite3.connect(p)) as c,c:c.execute(sql,args)
        def reset():
            exp=int(time.time())+60
            with closing(sqlite3.connect(p)) as c,c:
                for t in ('tasks','task_runs','task_events'):c.execute('DELETE FROM '+t)
                c.execute('INSERT INTO tasks VALUES (?,?,?,?,?,?,?)',('task','running',1,'claim',exp,a.submitter_pid,a.submitter_fingerprint))
                c.execute('INSERT INTO task_runs VALUES (?,?,?,?,?,?,?,?)',(1,'task','running','claim',exp,a.submitter_pid,a.submitter_fingerprint,None))
                for k,v in [('worker_bound',dict(pid=a.worker_pid,claim_lock='claim',started_at=a.worker_fingerprint)),('owner_admitted',dict(db=str(owner),session_id='session',request_id='kanban:["owned","task",1]',pid=a.owner_pid,birth=a.owner_birth))]:
                    c.execute('INSERT INTO task_events(task_id,run_id,kind,payload) VALUES(?,?,?,?)',('task',1,k,json.dumps(v)))
        reset();before=p.read_bytes();assert call() and p.read_bytes()==before;print('PASS_DISTINCT_REAL_PIDS_AND_READ_ONLY',flush=True)
        for table in ('tasks','task_runs'):
            for col,val in [('worker_pid',worker.pid),('worker_pid',None),('worker_started_at','old:1|1'),('worker_started_at',None)]:
                reset();change(f'UPDATE {table} SET {col}=?',(val,));assert not call(),(table,col,val);print('PASS_REFUSED',table,col,'null' if val is None else 'divergent',flush=True)
        reset();change('UPDATE tasks SET worker_pid=?',(worker.pid,));change('UPDATE task_runs SET worker_pid=?',(worker.pid,));assert not call();print('PASS_BOTH_ROWS_SAME_FORGERY_REFUSED',flush=True)
        reset();assert not call(replace(a,submitter_pid=worker.pid,submitter_fingerprint=a.worker_fingerprint));print('PASS_COLLAPSED_ROLES_REFUSED',flush=True)
        reset();assert not call(fp=lambda pid: '|1' if pid==submitter.pid else fingerprint(pid));assert not call(live=lambda pid: None if pid==submitter.pid else alive(pid));print('PASS_UNKNOWN_EPOCH_OR_LIVENESS_REFUSED',flush=True)
        for key in flags:
            flags[key]=False;assert not call();flags[key]=True
        print('PASS_STOP_RECONCILIATION_RECEIPT_REFUSED',flush=True)
        # Observe zombie before reap; fingerprint is still readable.
        submitter.terminate();deadline=time.monotonic()+3
        while time.monotonic()<deadline and proc(submitter.pid)[0]!='Z':time.sleep(.02)
        assert proc(submitter.pid)[0]=='Z' and fingerprint(submitter.pid)==a.submitter_fingerprint
        reset();assert not call();print('PASS_ZOMBIE_SUBMITTER_REFUSED_WITH_MATCHING_FINGERPRINT',flush=True)
        submitter.wait(timeout=5);assert not call();print('PASS_EXITED_SUBMITTER_REFUSED',flush=True)
    finally:
        for c in children:
            if c.poll() is None:c.terminate()
            c.wait(timeout=5)
assert not Path(tmp).exists();print('PASS_SCOPE_M03_DISTINCT_SUBMITTER_BOUND_WORKER_GUARD_DEV_ONLY',flush=True)
