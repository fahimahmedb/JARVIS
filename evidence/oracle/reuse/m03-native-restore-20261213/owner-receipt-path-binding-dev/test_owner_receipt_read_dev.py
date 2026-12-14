"""Local SQLite/real child identities; R3c receipt logic reproduced, V2 unchanged."""
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from contextlib import closing
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from native_bound_read_guard_v2_dev import BoundAuthority, strict_bound_read
from owner_receipt_read_dev import bind_owner_receipt


def blob(data):
    return hashlib.sha1(f'blob {len(data)}\0'.encode() + data).hexdigest()


def pin(name, expected):
    raw = (ROOT / name).read_bytes()
    got = blob(raw)
    assert got == expected, (name, got)
    print('PIN', name, got, flush=True)
    return raw


pin('native_bound_read_guard_v2_dev.py', '12f113cfd7aa3d6e563eb3f501aa8be093c040c9')
ddl = (ROOT / 'native_admissions.sql').read_bytes()
h = 2166136261
for c in ddl:
    h = ((h ^ c) * 16777619) & 0xffffffff
assert (len(ddl), h) == (745, 0x20dee36c)
print('NATIVE_ADMISSIONS_DDL', len(ddl), hex(h), blob(ddl), flush=True)
print('PRIMARY', os.getpid(), sys.version.split()[0], 'SQLite', sqlite3.sqlite_version, 'psutil', psutil.__version__, flush=True)


def start_ticks(pid):
    # Local fixture adapter in native epoch|start format, not imported Hermes.
    return Path(f'/proc/{pid}/stat').read_text().rsplit(')', 1)[1].split()[19]


epoch = Path('/proc/sys/kernel/random/boot_id').read_text().strip() + ':' + start_ticks(1)


def fingerprint(pid):
    return epoch + '|' + start_ticks(pid)


def birth(pid):
    return float(psutil.Process(pid)._proc.create_time(monotonic=True))


def live(pid):
    try:
        p = psutil.Process(pid)
        return p.is_running() and p.status() not in (psutil.STATUS_ZOMBIE, psutil.STATUS_DEAD)
    except psutil.Error:
        return False


with tempfile.TemporaryDirectory(prefix='m03-owner-receipt-fixture-') as td:
    root = Path(td)
    children = []
    try:
        for _ in range(3):
            children.append(subprocess.Popen([sys.executable, '-I', '-B', '-c', 'import sys; sys.stdin.buffer.read()'], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        owner, worker, submitter = (p.pid for p in children)
        assert len({owner, worker, submitter, os.getpid()}) == 4
        assert all(live(pid) for pid in (owner, worker, submitter))
        board, odb = root / 'board.db', root / 'owner.db'
        sid, rid, aid, principal = 'fixture-session', 'kanban:["board","t",1]', 'fixture-admission', 'fixture-principal'
        with closing(sqlite3.connect(odb)) as db:
            db.execute('PRAGMA foreign_keys=ON')
            db.execute('CREATE TABLE sessions(id TEXT PRIMARY KEY)')  # reduced FK target
            db.executescript(ddl.decode())
            db.execute('INSERT INTO sessions VALUES(?)', (sid,))
            db.execute('INSERT INTO session_admissions(admission_id,request_id,principal_id,target_session_id,lineage_json,payload_json,payload_digest,intent,status,owner_epoch,generation) VALUES(?,?,?,?,?,?,?,?,?,?,?)', (aid,rid,principal,sid,'{}','{}','fixture-digest','queue','started',1,1))
            db.commit()
        with closing(sqlite3.connect(board)) as db:
            db.executescript('''
            CREATE TABLE tasks(id TEXT PRIMARY KEY,current_run_id INTEGER,status TEXT,claim_lock TEXT,worker_pid INTEGER,worker_started_at TEXT,claim_expires INTEGER);
            CREATE TABLE task_runs(id INTEGER PRIMARY KEY,task_id TEXT,status TEXT,claim_lock TEXT,worker_pid INTEGER,worker_started_at TEXT,claim_expires INTEGER,ended_at INTEGER);
            CREATE TABLE task_events(id INTEGER PRIMARY KEY,task_id TEXT,run_id INTEGER,kind TEXT,payload TEXT);
            ''')
            expires = int(time.time()) + 600  # fixture only, no mission limit
            fp = fingerprint(submitter)
            db.execute('INSERT INTO tasks VALUES(?,?,?,?,?,?,?)', ('t',1,'running','fixture-claim',submitter,fp,expires))
            db.execute('INSERT INTO task_runs VALUES(?,?,?,?,?,?,?,?)', (1,'t','running','fixture-claim',submitter,fp,expires,None))
            db.execute('INSERT INTO task_events VALUES(?,?,?,?,?)', (1,'t',1,'worker_bound',json.dumps(dict(pid=worker,claim_lock='fixture-claim',started_at=fingerprint(worker)))))
            db.execute('INSERT INTO task_events VALUES(?,?,?,?,?)', (2,'t',1,'owner_admitted',json.dumps(dict(db=str(odb),session_id=sid,request_id=rid,pid=owner,birth=birth(owner)))))
            db.commit()
        bs, os_ = board.stat(), odb.stat()
        authority = BoundAuthority('board',str(board),bs.st_dev,bs.st_ino,'t',1,'fixture-claim',worker,fingerprint(worker),str(odb),sid,owner,birth(owner),submitter,fp)
        identity = (os_.st_dev, os_.st_ino)
        board_hash = hashlib.sha256(board.read_bytes()).digest()
        owner_bytes = odb.read_bytes()
        saved = root / 'owner.saved'

        def original_reader(a, birth_fn=birth):
            # Reproduction of R3c's inline admissions()/receipt_matches logic.
            with closing(sqlite3.connect(odb.as_uri()+'?mode=ro',uri=True)) as db:
                db.row_factory=sqlite3.Row
                rows=[dict(r) for r in db.execute('SELECT * FROM session_admissions WHERE target_session_id=? AND request_id=?',(a.session_id,rid))]
            return len(rows)==1 and rows[0]['admission_id']==aid and rows[0].get('principal_id')==principal and bool(principal) and rows[0]['status'] not in ('unknown','terminal') and birth_fn(a.owner_pid)==a.owner_birth

        def candidate(birth_fn=birth):
            return bind_owner_receipt(authority,db_identity=identity,admission_id=aid,principal_id=principal,owner_birth=birth_fn)

        def check(reader):
            result = strict_bound_read(authority,fingerprint=fingerprint,process_alive=live,stop_clear=lambda: True,reconciled=lambda: True,owner_receipt_matches=reader)
            assert hashlib.sha256(board.read_bytes()).digest() == board_hash
            return result

        def replace_copy():
            assert not saved.exists()
            odb.rename(saved)
            shutil.copyfile(saved, odb)
            assert odb.read_bytes() == owner_bytes and odb.stat().st_ino != identity[1]

        def restore():
            odb.unlink()
            saved.rename(odb)
            assert (odb.stat().st_dev,odb.stat().st_ino) == identity
            assert odb.read_bytes() == owner_bytes

        new = candidate()
        assert check(original_reader) and check(new) and odb.read_bytes() == owner_bytes
        print('PASS_NOMINAL_EXACT_RECEIPT_REAL_PROCESS_IDENTITIES', flush=True)
        replace_copy()
        assert check(original_reader) is True and check(new) is False
        assert odb.read_bytes() == owner_bytes
        print('RED_R3C_PATH_ONLY_ACCEPTS_IDENTICAL_REPLACEMENT_GREEN_PIN_REFUSES', flush=True)
        restore()
        assert check(new) and odb.read_bytes() == owner_bytes
        print('PASS_ORIGINAL_RESTORED_NO_REPIN', flush=True)
        odb.rename(saved)
        odb.symlink_to(saved)
        assert odb.stat().st_ino == identity[1]
        assert check(original_reader) and not check(new)
        print('PASS_SYMLINK_ALIAS_REFUSED_DESPITE_SAME_INODE', flush=True)
        restore()

        def swap_during_birth(pid):
            if not saved.exists():
                replace_copy()
            return birth(pid)

        assert check(lambda a: original_reader(a,swap_during_birth))
        restore()
        assert not check(candidate(swap_during_birth))
        restore()
        print('RED_PATH_ONLY_ACCEPTS_REPLACEMENT_DURING_BIRTH_GREEN_POSTCHECK_REFUSES', flush=True)
        # Native status semantics and uniqueness remain unchanged.
        for status in ('queued','unknown','terminal','started'):
            with closing(sqlite3.connect(odb)) as db:
                db.execute('UPDATE session_admissions SET status=?',(status,));db.commit()
            before = odb.read_bytes()
            expected = status in ('queued','started')
            assert check(original_reader) is expected and check(new) is expected
            assert odb.read_bytes() == before
            print('PASS_STATUS_PRESERVED', status, expected, flush=True)
        with closing(sqlite3.connect(odb)) as db:
            db.execute('INSERT INTO session_admissions(admission_id,request_id,principal_id,target_session_id,lineage_json,payload_json,payload_digest,intent,status,owner_epoch,generation) VALUES(?,?,?,?,?,?,?,?,?,?,?)', ('other-admission',rid,'other-principal',sid,'{}','{}','fixture-digest','queue','started',1,1));db.commit()
        before = odb.read_bytes()
        assert not check(original_reader) and not check(new) and odb.read_bytes() == before
        print('PASS_NATIVE_AMBIGUOUS_RECEIPT_REFUSED', flush=True)
        assert not check(bind_owner_receipt(authority,db_identity=(True,identity[1]),admission_id=aid,principal_id=principal,owner_birth=birth))
        print('PASS_INVALID_PIN_REFUSED', flush=True)
        assert sorted(x.name for x in root.iterdir()) == ['board.db','owner.db']
        print('PASS_READ_ONLY_NO_SIDECARS', flush=True)
    finally:
        for p in children:
            p.stdin.close()
        for p in children:
            assert p.wait(timeout=5) == 0
            assert not Path(f'/proc/{p.pid}').exists()
        print('PASS_OWN_CHILDREN_REAPED', len(children), flush=True)
assert not root.exists()
print('PASS_SCOPE_M03_OWNER_RECEIPT_PATH_IDENTITY_DEV_ONLY', flush=True)
