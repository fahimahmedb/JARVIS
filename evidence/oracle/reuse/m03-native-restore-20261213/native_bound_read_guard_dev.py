"""M03/M04/M06 DEV: strict read guard candidate, not admission authority.
Exact native functions loaded from a pinned fragment bundle. Fixture schema,
trusted-channel callbacks and owner-admission events are synthetic. Real SQLite
and Linux process identity. No model, network, scheduler or production effect.
"""
import contextlib, hashlib, json, logging, os, sqlite3, stat, subprocess, sys, tempfile, time, types
from contextlib import closing
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Optional

FRAGMENTS = "9f082d2845d3af6cf4160816cea896deba026026"

@dataclass(frozen=True)
class BoundAuthority:
    board: str
    db: str
    device: int
    inode: int
    task_id: str
    run_id: int
    claim_lock: str
    worker_pid: int
    worker_fingerprint: str
    owner_db: str
    session_id: str
    owner_pid: int
    owner_birth: float


def strict_bound_read(authority, *, fingerprint, stop_clear, reconciled, owner_receipt_matches):
    """Controller-only check of an already authenticated, sealed admission.
    No request/model input supplies authority or callbacks. No side effects.
    One SQLite read snapshot, not an atomic authorization for external effects.
    The independent receipt and STOP/recovery checks remain controller-owned.
    """
    try:
        a = authority
        if type(a) is not BoundAuthority or not all(type(v) is str and v.strip() for v in
                (a.board,a.db,a.task_id,a.claim_lock,a.worker_fingerprint,a.owner_db,a.session_id)):
            return False
        if not all(type(v) is int and v > 0 for v in (a.run_id,a.worker_pid,a.owner_pid,a.inode)):
            return False
        def gates():
            return stop_clear() is True and reconciled() is True and owner_receipt_matches(a) is True
        def identity():
            p = Path(a.db)
            if not p.is_absolute() or p.resolve(strict=True) != p:
                return False
            s = p.stat()
            return stat.S_ISREG(s.st_mode) and (s.st_dev,s.st_ino)==(a.device,a.inode)
        def process_matches():
            live = fingerprint(a.worker_pid)
            # Require both boot id and PID1 start plus worker start; missing epoch is UNKNOWN.
            if not isinstance(live,str) or live.count('|') != 1:
                return False
            epoch,start = live.split('|')
            boot,sep,pid1 = epoch.partition(':')
            return bool(boot and sep and pid1.isdecimal() and start.isdecimal() and live==a.worker_fingerprint)
        if not (gates() and identity() and process_matches()):
            return False
        now = int(time.time())
        with closing(sqlite3.connect(Path(a.db).as_uri()+'?mode=ro',uri=True,timeout=1)) as db:
            db.execute('BEGIN')
            row = db.execute("""
              SELECT t.claim_expires,r.claim_expires,
                (SELECT e.payload FROM task_events e WHERE e.task_id=t.id AND e.run_id=r.id
                 AND e.kind='worker_bound' ORDER BY e.id DESC LIMIT 1),
                (SELECT e.payload FROM task_events e WHERE e.task_id=t.id AND e.run_id=r.id
                 AND e.kind='owner_admitted' ORDER BY e.id DESC LIMIT 1)
              FROM tasks t JOIN task_runs r ON r.id=t.current_run_id AND r.task_id=t.id
              WHERE t.id=? AND t.current_run_id=? AND t.status='running' AND r.status='running'
                AND t.claim_lock=? AND r.claim_lock=t.claim_lock AND r.ended_at IS NULL
                AND typeof(t.claim_expires)='integer' AND typeof(r.claim_expires)='integer'
                AND t.claim_expires>=? AND r.claim_expires>=?
            """,(a.task_id,a.run_id,a.claim_lock,now,now)).fetchone()
            if row is None:
                return False
            worker,owner = json.loads(row[2]),json.loads(row[3])
            if type(worker) is not dict or type(owner) is not dict:
                return False
            if (worker.get('pid'),worker.get('claim_lock'),worker.get('started_at')) != (
                    a.worker_pid,a.claim_lock,a.worker_fingerprint):
                return False
            request_id='kanban:'+json.dumps([a.board,a.task_id,a.run_id],separators=(',',':'))
            if (owner.get('db'),owner.get('session_id'),owner.get('request_id'),owner.get('pid'),owner.get('birth')) != (
                    a.owner_db,a.session_id,request_id,a.owner_pid,a.owner_birth):
                return False
        return (identity() and process_matches() and gates() and int(time.time())<=min(row[0],row[1]))
    except Exception:
        return False


def load_native(bundle):
    data=Path(bundle).read_bytes()
    sha=hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()
    assert sha==FRAGMENTS
    pieces=json.loads(data)
    g=dict(globals(),logger=logging.getLogger('fixture'))
    for name in pieces:
        exec(compile(pieces[name],name,'exec'),g)
    for name,attrs in {
        'agent':{},'gateway':{},
        'agent.kanban_turn_recovery':{'worker_claim_is_live':g['worker_claim_is_live']},
        'gateway.drain_control':{'current_instantiation_epoch':g['current_instantiation_epoch']},
        'gateway.status':{'get_process_start_time':g['get_process_start_time']},
    }.items():
        m=types.ModuleType(name);m.__dict__.update(attrs);sys.modules[name]=m
    return g


def main(bundle):
    assert sys.platform=='linux'
    native=load_native(bundle)
    fingerprint=native['_process_fingerprint']
    retry=native['_bound_claim_is_live']
    own=fingerprint(os.getpid())
    assert own and own.split('|')[0].split(':')[0] and own.split('|')[0].split(':')[1]
    print('FRAGMENT_BLOB',FRAGMENTS,'REAL_LINUX_FINGERPRINT_PRESENT',True,flush=True)
    with tempfile.TemporaryDirectory(prefix='m03-claim-read-') as tmp:
        dbpath=Path(tmp)/'board.db'; owner_db=str(Path(tmp)/'owner.db')
        # Relevant native columns only, not a full Hermes installation/schema migration.
        with sqlite3.connect(dbpath) as c:
            c.executescript('''CREATE TABLE tasks(id TEXT PRIMARY KEY,status TEXT,worker_pid INTEGER,current_run_id INTEGER,claim_lock TEXT,claim_expires INTEGER);
            CREATE TABLE task_runs(id INTEGER PRIMARY KEY,task_id TEXT,status TEXT,claim_lock TEXT,claim_expires INTEGER,worker_pid INTEGER,ended_at INTEGER);
            CREATE TABLE task_events(id INTEGER PRIMARY KEY,task_id TEXT,run_id INTEGER,kind TEXT,payload TEXT);''')
        s=dbpath.stat()
        a=BoundAuthority('fixture',str(dbpath),s.st_dev,s.st_ino,'task',1,'fixture-claim',os.getpid(),own,owner_db,'fixture-session',os.getpid(),123.0)
        ctx=dict(board=a.board,db=a.db,task_id=a.task_id,run_id=a.run_id,claim_lock=a.claim_lock)
        flags={'stop':True,'reconciled':True,'receipt':True}
        def guard(authority=a, fp=fingerprint):
            return strict_bound_read(authority,fingerprint=fp,stop_clear=lambda:flags['stop'],
                reconciled=lambda:flags['reconciled'],owner_receipt_matches=lambda _:flags['receipt'])
        def reset(authority=a):
            expires=int(time.time())+120
            with sqlite3.connect(dbpath) as c:
                for t in ('task_events','task_runs','tasks'):c.execute('DELETE FROM '+t)
                c.execute('INSERT INTO tasks VALUES (?,?,?,?,?,?)',('task','running',os.getpid(),1,a.claim_lock,expires))
                c.execute('INSERT INTO task_runs VALUES (?,?,?,?,?,?,?)',(1,'task','running',a.claim_lock,expires,os.getpid(),None))
                for kind,payload in [('worker_bound',dict(pid=authority.worker_pid,claim_lock=a.claim_lock,started_at=authority.worker_fingerprint)),
                    ('owner_admitted',dict(db=owner_db,session_id=a.session_id,request_id='kanban:["fixture","task",1]',pid=a.owner_pid,birth=a.owner_birth))]:
                    c.execute('INSERT INTO task_events(task_id,run_id,kind,payload) VALUES (?,?,?,?)',('task',1,kind,json.dumps(payload)))
        def change(sql,args=()):
            with sqlite3.connect(dbpath) as c:c.execute(sql,args)
        reset();assert retry(ctx) and guard();print('PASS_NATIVE_AND_STRICT_NOMINAL',flush=True)
        for label,sql,args in [
            ('run_task','UPDATE task_runs SET task_id=?',('other',)),
            ('run_claim','UPDATE task_runs SET claim_lock=?',('other',)),
            ('run_status','UPDATE task_runs SET status=?',('blocked',)),
            ('worker_old_fingerprint',"UPDATE task_events SET payload=? WHERE kind='worker_bound'",(json.dumps(dict(pid=os.getpid(),claim_lock=a.claim_lock,started_at='old-epoch:1|1')),)),
            ('owner_marker_absent',"DELETE FROM task_events WHERE kind='owner_admitted'",()),
        ]:
            reset();change(sql,args);assert retry(ctx) and not guard(),label
            print('OBSERVED_NATIVE_RETRY_TRUE_STRICT_FALSE',label,flush=True)
        reset();change("UPDATE task_events SET payload='not-json' WHERE kind='worker_bound'");assert not guard()
        try:retry(ctx)
        except json.JSONDecodeError:print('OBSERVED_NATIVE_MALFORMED_EVENT_RAISES_STRICT_FALSE',flush=True)
        else:raise AssertionError('malformed fixture')
        for key in flags:
            reset();flags[key]=None;assert not guard(),key;flags[key]=True
            print('PASS_UNKNOWN_CONTROLLER_GATE_REFUSED',key,flush=True)
        reset();assert not guard(replace(a,session_id='wrong')) and not guard(replace(a,board='other'))
        assert not guard(replace(a,inode=a.inode+1)) and not guard(fp=lambda _: '|1')
        print('PASS_SESSION_BOARD_DB_IDENTITY_UNKNOWN_FINGERPRINT_REFUSED',flush=True)
        for label,sql in [('revoked',"UPDATE tasks SET status='blocked'"),('expired','UPDATE task_runs SET claim_expires=0'),('ended','UPDATE task_runs SET ended_at=1')]:
            reset();assert guard();change(sql);assert not guard(),label
            print('PASS_LATE_READ_REFUSED',label,flush=True)
        child=subprocess.Popen([sys.executable,'-I','-B','-c','import time;time.sleep(30)'],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            birth=fingerprint(child.pid);assert birth
            external=replace(a,worker_pid=child.pid,worker_fingerprint=birth)
            reset(external);assert not retry(ctx) and guard(external)
            print('PASS_SEPARATE_CONTROLLER_FIXTURE_LIVE_WORKER_IDENTITY',flush=True)
        finally:
            child.terminate();child.wait(timeout=5)
        assert not guard(external);print('PASS_WORKER_EXIT_REFUSED',flush=True)
        reset();before=dbpath.read_bytes();assert guard() and dbpath.read_bytes()==before
        print('PASS_READ_ONLY_DB_BYTES_UNCHANGED',flush=True)
    assert not Path(tmp).exists();print('PASS_SCOPE_M03_BOUND_READ_GUARD_DEV_FIXTURE_ONLY',flush=True)

if __name__=='__main__':main(sys.argv[1])
