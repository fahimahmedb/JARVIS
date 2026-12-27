"""M03 DEV replacement guard candidate: native submitter and bound worker identities.
Supersedes dcb5cbb8c14e9fc46575f807b2c36342c4a3822c for new integrations.
No runtime admission, network, external effect or deployment authorization.
"""
import json,sqlite3,stat,time
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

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
    submitter_pid: int
    submitter_fingerprint: str


def strict_bound_read(authority, *, fingerprint, process_alive, stop_clear, reconciled, owner_receipt_matches):
    """Controller-only check of an already authenticated, sealed admission.
    No request/model input supplies authority or callbacks. No side effects.
    One SQLite read snapshot, not an atomic authorization for external effects.
    The independent receipt and STOP/recovery checks remain controller-owned.
    The liveness callback must refuse exited, zombie and unknown processes.
    """
    try:
        a = authority
        if type(a) is not BoundAuthority or not all(type(v) is str and v.strip() for v in
                (a.board,a.db,a.task_id,a.claim_lock,a.worker_fingerprint,a.submitter_fingerprint,a.owner_db,a.session_id)):
            return False
        if not all(type(v) is int and v > 0 for v in (a.run_id,a.worker_pid,a.owner_pid,a.inode,a.submitter_pid)):
            return False
        if len({a.worker_pid,a.owner_pid,a.submitter_pid}) != 3:
            return False
        def gates():
            return stop_clear() is True and reconciled() is True and owner_receipt_matches(a) is True
        def identity():
            p = Path(a.db)
            if not p.is_absolute() or p.resolve(strict=True) != p:
                return False
            s = p.stat()
            return stat.S_ISREG(s.st_mode) and (s.st_dev,s.st_ino)==(a.device,a.inode)
        def process_matches(pid, expected):
            if process_alive(pid) is not True:
                return False
            live = fingerprint(pid)
            # Require both boot id and PID1 start plus worker start; missing epoch is UNKNOWN.
            if not isinstance(live,str) or live.count('|') != 1:
                return False
            epoch,start = live.split('|')
            boot,sep,pid1 = epoch.partition(':')
            return bool(boot and sep and pid1.isdecimal() and start.isdecimal() and live==expected
                        and process_alive(pid) is True)
        def processes_match():
            return (process_alive(a.owner_pid) is True and
                    process_matches(a.worker_pid,a.worker_fingerprint) and
                    process_matches(a.submitter_pid,a.submitter_fingerprint) and
                    a.worker_fingerprint.split('|')[0]==a.submitter_fingerprint.split('|')[0])
        if not (gates() and identity() and processes_match()):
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
                AND t.worker_pid=? AND r.worker_pid=t.worker_pid
                AND t.worker_started_at=? AND r.worker_started_at=t.worker_started_at
                AND typeof(t.claim_expires)='integer' AND typeof(r.claim_expires)='integer'
                AND t.claim_expires>=? AND r.claim_expires>=?
            """,(a.task_id,a.run_id,a.claim_lock,a.submitter_pid,a.submitter_fingerprint,now,now)).fetchone()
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
        return (identity() and processes_match() and gates() and int(time.time())<=min(row[0],row[1]))
    except Exception:
        return False
