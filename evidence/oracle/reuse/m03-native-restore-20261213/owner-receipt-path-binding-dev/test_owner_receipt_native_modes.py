"""M03 DEV witness of native 0600 receipt-store access, no host authority."""
import hashlib
import json
import os
import sqlite3
import stat
import subprocess
import sys
import tempfile
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PINS = {
    'owner_receipt_read_dev.py': '4cc354e13887c030813426251b69c5158afa4e80',
    'native_admissions.sql': '24fc7ecb94ed238ce9f4f8662084f736e009555a',
}
for name, expected in PINS.items():
    raw = (ROOT / name).read_bytes()
    got = hashlib.sha1(f'blob {len(raw)}\0'.encode() + raw).hexdigest()
    assert got == expected
    print('PIN', name, got, flush=True)
assert os.geteuid() == 0 and sys.platform == 'linux'
print('PRIMARY', os.getpid(), sys.version.split()[0], 'SQLite', sqlite3.sqlite_version, flush=True)
HELPER = (ROOT / 'owner_receipt_read_dev.py').read_text()
DDL = (ROOT / 'native_admissions.sql').read_text()
CHILD = r'''
import json, os, sqlite3, sys
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
p = Path(sys.argv[1])
uid = int(sys.argv[2])
assert os.getuid() == os.geteuid() == uid and os.getgroups() == []
status = Path('/proc/self/status').read_text().splitlines()
assert int(next(x.split()[1] for x in status if x.startswith('CapEff:')), 16) == 0
ns = {}
exec(compile(sys.argv[3], 'pinned_owner_receipt_read_dev.py', 'exec'), ns)
a = SimpleNamespace(owner_db=str(p),board='board',task_id='t',run_id=1,session_id='s',owner_birth=1.0,owner_pid=1)
pin = tuple(json.loads(sys.argv[4]))
callback = ns['bind_owner_receipt'](a,db_identity=pin,admission_id='a',principal_id='p',owner_birth=lambda _pid:1.0)
readable = []
for f in (p, Path(str(p)+'-wal'), Path(str(p)+'-shm')):
    try:
        with f.open('rb') as h: h.read(1)
    except PermissionError: readable.append(False)
    else: readable.append(True)
try:
    with closing(sqlite3.connect(p.as_uri()+'?mode=ro', uri=True, timeout=1)) as db:
        db.execute('PRAGMA query_only=ON')
        query = db.execute('SELECT status FROM session_admissions').fetchone()[0]
except sqlite3.Error as e: query = type(e).__name__
result = dict(uid=uid,pid=os.getpid(),readable=readable,query=query,callback=callback(a))
if sys.argv[5] == 'write':
    assert uid == 65534
    with closing(sqlite3.connect(p, timeout=1)) as db:
        db.execute("UPDATE session_admissions SET status='terminal'")
        db.commit()
    result['after_same_uid_write'] = callback(a)
    assert (p.stat().st_dev,p.stat().st_ino) == pin
    with closing(sqlite3.connect(p, timeout=1)) as db:
        db.execute("UPDATE session_admissions SET status='started'")
        db.commit()
    result['after_same_uid_restore'] = callback(a)
print(json.dumps(result,sort_keys=True),flush=True)
'''
with tempfile.TemporaryDirectory(prefix='m03-native-mode-fixture-') as td:
    root = Path(td)
    # Deliberately allow traversal: test the native 0600 files, not a parent denial.
    root.chmod(0o755)
    p = root / 'state.db'
    with closing(sqlite3.connect(p)) as db:
        assert db.execute('PRAGMA journal_mode=WAL').fetchone()[0] == 'wal'
        db.execute('PRAGMA wal_autocheckpoint=0')
        db.execute('CREATE TABLE sessions(id TEXT PRIMARY KEY)')
        db.executescript(DDL)
        db.execute("INSERT INTO sessions VALUES('s')")
        db.execute('INSERT INTO session_admissions(admission_id,request_id,principal_id,target_session_id,lineage_json,payload_json,payload_digest,intent,status,owner_epoch,generation) VALUES(?,?,?,?,?,?,?,?,?,?,?)', ('a','kanban:["board","t",1]','p','s','{}','{}','d','queue','started',1,1))
        db.commit()
        paths = (p, Path(str(p)+'-wal'), Path(str(p)+'-shm'))
        assert paths[1].stat().st_size > 32
        # Fixture reproduces the pinned upstream mode, not its chmod implementation.
        for f in paths:
            os.chown(f,65534,65534)
            f.chmod(0o600)
            assert stat.S_IMODE(f.stat().st_mode) == 0o600
        pin = (p.stat().st_dev,p.stat().st_ino)
        def run(uid, action):
            child = subprocess.run([sys.executable,'-I','-B','-c',CHILD,str(p),str(uid),HELPER,json.dumps(pin),action],user=uid,group=uid,extra_groups=[],capture_output=True,text=True,timeout=10)
            assert child.returncode == 0, child.stderr
            result = json.loads(child.stdout)
            assert not Path(f'/proc/{result["pid"]}').exists()
            print('CHILD_REAPED', child.returncode, json.dumps(result,sort_keys=True),flush=True)
            return result
        before = [hashlib.sha256(f.read_bytes()).hexdigest() for f in paths[:2]]
        separate = run(65533,'read')
        assert separate['readable'] == [False]*3 and separate['query']=='OperationalError' and separate['callback'] is False
        assert [hashlib.sha256(f.read_bytes()).hexdigest() for f in paths[:2]] == before
        print('PASS_DISTINCT_UID_NATIVE_0600_WAL_FAILS_CLOSED',flush=True)
        same = run(65534,'write')
        assert same['readable'] == [True]*3 and same['query']=='started' and same['callback'] is True
        assert same['after_same_uid_write'] is False and same['after_same_uid_restore'] is True
        assert db.execute('SELECT status FROM session_admissions').fetchone()[0] == 'started'
        assert (p.stat().st_dev,p.stat().st_ino) == pin
        print('PASS_SAME_UID_CAN_WRITE_IN_PLACE_DESPITE_READER_MODE_RO',flush=True)
        assert all(stat.S_IMODE(f.stat().st_mode)==0o600 for f in paths)
        print('PASS_NO_PERMISSION_RELAXATION',flush=True)
assert not root.exists()
print('PASS_SCOPE_M03_NATIVE_OWNER_STORE_MODE_BOUNDARY_DEV_ONLY',flush=True)
