import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
from contextlib import closing
from pathlib import Path

root = Path(__file__).resolve().parent
scope = ('synthetic-board', 'synthetic-p', 'synthetic-tenant')
with tempfile.TemporaryDirectory(prefix='sealed-', dir=root) as scratch:
    sealed = Path(scratch)
    sealed.chmod(0o755)
    for name in ('fleet', 'profile'):
        (sealed / name).mkdir(mode=0o755)
    db = sealed / 'board.db'
    with closing(sqlite3.connect(db)) as conn:
        # Extra reason column is a synthetic negative control, not a native schema claim.
        conn.execute('CREATE TABLE tasks(id TEXT PRIMARY KEY,status TEXT,priority INTEGER,block_kind TEXT,current_run_id INTEGER,project_id TEXT,tenant TEXT,reason TEXT)')
        conn.executemany('INSERT INTO tasks VALUES(?,?,?,?,?,?,?,?)', [
            ('blocked', 'blocked', 3, 'SYNTHETIC_KIND_ONLY', 8, scope[1], scope[2], 'SYNTHETIC_REASON_NOT_EXPORTED'),
            ('unknown', 'blocked', 2, None, None, scope[1], scope[2], 'SYNTHETIC_REASON_NOT_EXPORTED'),
            ('foreign', 'blocked', 1, 'FOREIGN_KIND', None, 'foreign-project', scope[2], 'SYNTHETIC_REASON_NOT_EXPORTED'),
        ])
        conn.commit()
    db.chmod(0o444)
    before = (db.read_bytes(), db.stat().st_ino, db.stat().st_mode, sorted(p.name for p in sealed.iterdir()))
    s = db.stat()
    grant = dict(scope=scope, root=str(sealed), source_sha256=hashlib.sha256(before[0]).hexdigest(),
                 captured_at=int(time.time()), device=s.st_dev, inode=s.st_ino)
    child = '''import json, os, sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from m03_read_status_dev import ReadGrant, read_status
assert os.geteuid()==65534
args=json.loads(sys.argv[2]); args['scope']=tuple(args['scope']); args['root']=Path(args['root'])
grant=ReadGrant(**args)
print(json.dumps(read_status(grant,grant.scope),sort_keys=True))
'''
    r = subprocess.run([sys.executable, '-I', '-B', '-S', '-c', child, str(root), json.dumps(grant)],
                       user=65534, group=65534, extra_groups=[], capture_output=True, text=True, check=True, timeout=5)
    raw = json.loads(r.stdout)
    assert raw['source'] == 'PINNED_CLOSED_DEV'
    assert raw['raw_tasks'] == [['blocked','blocked',3,'SYNTHETIC_KIND_ONLY',8], ['unknown','blocked',2,None,None]]
    assert 'SYNTHETIC_REASON_NOT_EXPORTED' not in r.stdout and 'FOREIGN_KIND' not in r.stdout
    assert all(raw[k] == 'UNKNOWN' for k in ('execution','stop_barrier','quiescence','freshness','verified_completion'))
    assert before == (db.read_bytes(), db.stat().st_ino, db.stat().st_mode, sorted(p.name for p in sealed.iterdir()))
    (root / 'status.json').write_text(r.stdout)
    print('PASS_PRODUCER_EXACT_FIVE_FIELDS_AND_SCOPE')
    print('PASS_PRODUCER_EXTRA_REASON_NOT_EXPORTED')
    print('PASS_PRODUCER_NO_EFFECT_CLAIMS_OR_DB_MUTATION')
print('PASS_PRODUCER_SCRATCH_CLEANUP')
