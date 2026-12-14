"""M04 DEV: exact M03 receipt guard + real local transport and projection.
Synthetic SQLite admissions and GET executable only; no PAT, host or network.
Reproduce with source pins below; run python -I -B this_file.py.
"""
import base64
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from contextlib import closing, ExitStack
from pathlib import Path
from unittest.mock import patch

import psutil

ROOT = Path(__file__).resolve().parent
PINS = {
    'jarvis/core.py': '76fe599561f0851e8a6d5b000351993bc285b878',
    'jarvis/model.py': '1f5a3400e000b6f82f0b2fe34ac5795327ada287',
    'jarvis/memory.py': '2d42abdd3ebac3e59a817337751dfb36531f7a57',
    'jarvis/hermes_document.py': '74d914a9a3125c47a93474c9669c4edb102737c4',
    'jarvis/github_document.py': '468d24a94b6ed141948de29dc3d2732db7948b17',
    'jarvis/m04_controller.py': '0ba9a83d3bdc655f5b3603d786f6dd0321d448a6',
    'native_bound_read_guard_v2_dev.py': '12f113cfd7aa3d6e563eb3f501aa8be093c040c9',
    'owner_receipt_read_dev.py': '4cc354e13887c030813426251b69c5158afa4e80',
    'native_admissions.sql': '24fc7ecb94ed238ce9f4f8662084f736e009555a',
}


def oid(kind, data):
    return hashlib.sha1(f'{kind} {len(data)}\0'.encode() + data).hexdigest()


def verify_pins():
    assert (ROOT/'jarvis/__init__.py').read_bytes() == b''
    for path, digest in PINS.items():
        assert oid('blob', (ROOT/path).read_bytes()) == digest, path
    print('PINS_VERIFIED', len(PINS), flush=True)


verify_pins()
sys.path.insert(0, str(ROOT))
from native_bound_read_guard_v2_dev import BoundAuthority, strict_bound_read
from owner_receipt_read_dev import bind_owner_receipt
from jarvis.core import Refusal
from jarvis.memory import DocumentGrant
from jarvis.m04_controller import guarded_document_controller
from jarvis.hermes_document import _checked_projection


def start_ticks(pid):
    return Path(f'/proc/{pid}/stat').read_text().rsplit(')', 1)[1].split()[19]


def fingerprint(pid):
    boot = Path('/proc/sys/kernel/random/boot_id').read_text().strip()
    return boot + ':' + start_ticks(1) + '|' + start_ticks(pid)


def birth(pid):
    return float(psutil.Process(pid)._proc.create_time(monotonic=True))


def live(pid):
    try:
        return psutil.Process(pid).status() not in (psutil.STATUS_ZOMBIE, psutil.STATUS_DEAD)
    except psutil.Error:
        return False


def shutdown(p):
    if p.poll() is None:
        p.terminate()
        try:
            p.wait(timeout=2)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait(timeout=2)


def fixture_admission(root, children):
    owner, worker, submitter = (p.pid for p in children)
    board, odb = root/'board.db', root/'owner.db'
    sid, rid, aid, principal = ('fixture-session', 'kanban:["board","t",1]',
                                'fixture-admission', 'fixture-principal')
    with closing(sqlite3.connect(odb)) as db:
        db.execute('PRAGMA foreign_keys=ON')
        db.execute('CREATE TABLE sessions(id TEXT PRIMARY KEY)')
        db.executescript((ROOT/'native_admissions.sql').read_text())
        db.execute('INSERT INTO sessions VALUES(?)', (sid,))
        db.execute('INSERT INTO session_admissions(admission_id,request_id,principal_id,target_session_id,lineage_json,payload_json,payload_digest,intent,status,owner_epoch,generation) VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                   (aid,rid,principal,sid,'{}','{}','fixture-digest','queue','started',1,1))
        db.commit()
    with closing(sqlite3.connect(board)) as db:
        db.executescript('''CREATE TABLE tasks(id TEXT PRIMARY KEY,current_run_id INTEGER,status TEXT,claim_lock TEXT,worker_pid INTEGER,worker_started_at TEXT,claim_expires INTEGER);
CREATE TABLE task_runs(id INTEGER PRIMARY KEY,task_id TEXT,status TEXT,claim_lock TEXT,worker_pid INTEGER,worker_started_at TEXT,claim_expires INTEGER,ended_at INTEGER);
CREATE TABLE task_events(id INTEGER PRIMARY KEY,task_id TEXT,run_id INTEGER,kind TEXT,payload TEXT);''')
        expires = int(time.time()) + 600
        fp = fingerprint(submitter)
        db.execute('INSERT INTO tasks VALUES(?,?,?,?,?,?,?)', ('t',1,'running','fixture-claim',submitter,fp,expires))
        db.execute('INSERT INTO task_runs VALUES(?,?,?,?,?,?,?,?)', (1,'t','running','fixture-claim',submitter,fp,expires,None))
        db.execute('INSERT INTO task_events VALUES(?,?,?,?,?)', (1,'t',1,'worker_bound',json.dumps(dict(pid=worker,claim_lock='fixture-claim',started_at=fingerprint(worker)))))
        db.execute('INSERT INTO task_events VALUES(?,?,?,?,?)', (2,'t',1,'owner_admitted',json.dumps(dict(db=str(odb),session_id=sid,request_id=rid,pid=owner,birth=birth(owner)))))
        db.commit()
    for path in (board, odb):
        path.chmod(0o600)
    bs, os_ = board.stat(), odb.stat()
    authority = BoundAuthority('board',str(board),bs.st_dev,bs.st_ino,'t',1,'fixture-claim',worker,fingerprint(worker),str(odb),sid,owner,birth(owner),submitter,fp)
    receipt = bind_owner_receipt(authority, db_identity=(os_.st_dev, os_.st_ino),
                                 admission_id=aid, principal_id=principal, owner_birth=birth)
    return authority, receipt, board, odb


def fixture_get(root):
    # The executable implements only local fixture replies, never networking.
    raw = 'Alpha\npreuve locale\nOmega\n'.encode('utf-8')
    path = 'fixture.md'
    blob = oid('blob', raw)
    tree = oid('tree', b'100644 fixture.md\0' + bytes.fromhex(blob))
    commit = oid('commit', ('tree '+tree+'\n\nfixture\n').encode())
    prefix = 'repos/fixture/local/git/'
    blob_endpoint = prefix+'blobs/'+blob
    replies = {
        prefix+'ref/heads/main': {'ref':'refs/heads/main','object':{'type':'commit','sha':commit}},
        prefix+'commits/'+commit: {'sha':commit,'tree':{'sha':tree}},
        prefix+'trees/'+tree: {'sha':tree,'truncated':False,'tree':[{'path':path,'mode':'100644','type':'blob','sha':blob,'size':len(raw)}]},
        blob_endpoint: {'sha':blob,'size':len(raw),'encoding':'base64','content':base64.b64encode(raw).decode()},
    }
    (root/'replies.json').write_text(json.dumps(replies))
    executable = root/'fixture-get'
    executable.write_text('#!'+sys.executable+' -I\n'+'''import json, os, sys, time
from pathlib import Path
root = Path(__file__).parent
assert os.environ['GH_TOKEN'] == 'synthetic-only'
assert sys.argv[1:-1] == ['api','--hostname','github.com','--method','GET','--header','Accept: application/vnd.github+json','--header','X-GitHub-Api-Version: 2022-11-28']
endpoint = sys.argv[-1]
replies = json.loads((root/'replies.json').read_text())
assert endpoint in replies
with (root/'calls.jsonl').open('a') as f:
    f.write(json.dumps({'pid':os.getpid(),'endpoint':endpoint})+'\\n')
if (root/'arm').exists() and '/blobs/' in endpoint:
    sys.stdout.write('{"sha":'); sys.stdout.flush()
    (root/'ready.tmp').write_text(str(os.getpid()))
    (root/'ready.tmp').rename(root/'ready')
    time.sleep(20)
    sys.exit(71)
print(json.dumps(replies[endpoint]))
''')
    executable.chmod(0o700)
    return executable, DocumentGrant('fixture',commit,((path,blob),)), raw, blob_endpoint


class Inflight(unittest.TestCase):
    def test_owner_replacement_during_real_child_is_terminal(self):
        spawned, authority_children = [], []
        with tempfile.TemporaryDirectory(prefix='m04-inflight-fixture-') as name, ExitStack() as cleanup:
            root = Path(name).resolve()
            for _ in range(3):
                p = subprocess.Popen([sys.executable,'-I','-B','-c','import time; time.sleep(60)'],
                                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                authority_children.append(p)
                cleanup.callback(shutdown, p)
            self.assertEqual(len({p.pid for p in authority_children}),3)
            a, receipt, board, odb = fixture_admission(root,authority_children)
            self.assertTrue(receipt(a))
            deadline = time.monotonic()+30
            gate_calls = []
            def gate():
                ok = (time.monotonic()<deadline and strict_bound_read(a,fingerprint=fingerprint,
                      process_alive=live,stop_clear=lambda: True,reconciled=lambda: True,
                      owner_receipt_matches=receipt) and time.monotonic()<deadline)
                gate_calls.append(ok)
                return ok
            self.assertTrue(gate())
            board_bytes, owner_bytes = board.read_bytes(), odb.read_bytes()
            original = odb.stat()
            exe, grant, raw, target = fixture_get(root)
            home = root/'home'; home.mkdir(mode=0o700); (home/'gh').mkdir(mode=0o700)
            args = {'path':'fixture.md','commit':grant.commit,'find':'preuve locale'}
            real_popen = subprocess.Popen
            def tracked(*args, **kwargs):
                p = real_popen(*args,**kwargs)
                spawned.append(p)
                cleanup.callback(shutdown,p)
                return p
            def calls():
                return [json.loads(line) for line in (root/'calls.jsonl').read_text().splitlines()]
            evidence = {}
            def replace_while_running():
                try:
                    until = time.monotonic()+8
                    while not (root/'ready').exists():
                        if time.monotonic()>=until:
                            raise TimeoutError('no in-flight child')
                        time.sleep(.005)
                    pid = int((root/'ready').read_text())
                    if not live(pid) or calls()[-1] != {'pid':pid,'endpoint':target}:
                        raise AssertionError('not an active blob request')
                    odb.rename(root/'owner.saved')
                    shutil.copyfile(root/'owner.saved',root/'owner.copy')
                    (root/'owner.copy').chmod(0o600)
                    (root/'owner.copy').rename(odb)
                    replacement = odb.stat()
                    if odb.read_bytes()!=owner_bytes or replacement.st_ino==original.st_ino:
                        raise AssertionError('replacement must be same bytes, different inode')
                    evidence.update(pid=pid,old_inode=original.st_ino,new_inode=replacement.st_ino)
                except Exception as exc:
                    evidence['error']=repr(exc)
            with patch('jarvis.github_document.subprocess.Popen', side_effect=tracked):
                with guarded_document_controller(repo='fixture/local',grant=grant,gh=str(exe),home=str(home),
                      token='synthetic-only',max_calls=16,wall_seconds=25,timeout=10,is_running=gate) as (read,running):
                    nominal = read(grant,args)
                    self.assertEqual(nominal['source_sha256'],hashlib.sha256(raw).hexdigest())
                    self.assertEqual(nominal['search']['matching_lines'],1)
                    self.assertEqual(nominal['model_coverage'],'EXCERPTS_ONLY')
                    _checked_projection(grant,args,nominal)
                    self.assertEqual(len(calls()),5)
                    self.assertEqual(len(spawned),5)
                    print('NOMINAL_GETS=5 PIDS='+','.join(str(p.pid) for p in spawned),flush=True)
                    (root/'arm').touch()
                    thread = threading.Thread(target=replace_while_running,daemon=True)
                    thread.start()
                    try:
                        with self.assertRaisesRegex(Refusal,'^GH_CONTROLLER_REVOKED$'):
                            read(grant,args)
                    finally:
                        thread.join(timeout=9)
                    self.assertFalse(thread.is_alive())
                    self.assertNotIn('error',evidence,evidence)
                    self.assertIn('pid',evidence)
                    self.assertEqual(len(calls()),8)  # HEAD + commit + blob; cached tree; no final HEAD
                    self.assertEqual(len(spawned),8)
                    self.assertEqual(spawned[-1].pid,evidence['pid'])
                    self.assertEqual(spawned[-1].returncode,-9)
                    self.assertTrue(spawned[-1].stdout.closed)
                    self.assertFalse(live(evidence['pid']))
                    self.assertFalse(running())
                    self.assertFalse(receipt(a))
                    self.assertEqual(gate_calls[-1],False)
                    print('REVOKED_INFLIGHT_PID=%d OLD_INODE=%d NEW_INODE=%d RETURN=%d NO_PROJECTION' %
                          (evidence['pid'],evidence['old_inode'],evidence['new_inode'],spawned[-1].returncode),flush=True)
                    odb.unlink(); (root/'owner.saved').rename(odb)
                    self.assertTrue(receipt(a))
                    self.assertEqual(odb.stat().st_ino,original.st_ino)
                    n = len(gate_calls)
                    self.assertFalse(running())
                    with self.assertRaisesRegex(Refusal,'^DOCUMENT_REVOKED$'):
                        read(grant,args)
                    self.assertEqual(len(gate_calls),n)
                    self.assertEqual(len(calls()),8)
                    self.assertEqual(len(spawned),8)
                    self.assertEqual(board.read_bytes(),board_bytes)
                    self.assertEqual(odb.read_bytes(),owner_bytes)
                    self.assertFalse(any(root.glob('*.db-wal')))
                    self.assertFalse(any(root.glob('*.db-shm')))
                    self.assertEqual(list((home/'gh').iterdir()),[])
                    print('RESTORED_RECEIPT_TRUE LATCH_FALSE GETS=8 DB_BYTES_UNCHANGED',flush=True)
                self.assertFalse(running())
            self.assertTrue(all(p.poll() is not None and p.stdout.closed for p in spawned))
        self.assertFalse(root.exists())
        self.assertTrue(all(p.poll() is not None for p in authority_children))
        print('REAPED_FIXTURE_GETS=8 AUTHORITY_CHILDREN=3 SCRATCH_REMOVED',flush=True)


if __name__ == '__main__':
    print('PID',os.getpid(),'PYTHON',sys.version.split()[0],'SQLITE',sqlite3.sqlite_version,'PSUTIL',psutil.__version__,flush=True)
    unittest.main(verbosity=2)
