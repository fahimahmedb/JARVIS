"""M03 DEV: real SQLite guard + exact M04 controller; transport/identity doubles."""
import hashlib
import json
import os
import sqlite3
import sys
import tempfile
import time
import types
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PINS = {
    'native_bound_read_guard_v2_dev.py': '12f113cfd7aa3d6e563eb3f501aa8be093c040c9',
    'jarvis/m04_controller.py': '0ba9a83d3bdc655f5b3603d786f6dd0321d448a6',
}
for path, pin in PINS.items():
    raw = (ROOT / path).read_bytes()
    assert hashlib.sha1(f'blob {len(raw)}\0'.encode() + raw).hexdigest() == pin
    print('PIN', path, pin, flush=True)
sys.path.insert(0, str(ROOT))
from native_bound_read_guard_v2_dev import BoundAuthority, strict_bound_read

class Refusal(Exception):
    pass

@dataclass(frozen=True)
class DocumentGrant:
    project: str

counts = dict(transport=0, reader=0, projection=0)

class Transport:
    def __init__(self, *args, **kwargs):
        counts['transport'] += 1

class Reader:
    def __init__(self, *args, **kwargs):
        counts['reader'] += 1

    def read_document(self, *args):
        raise AssertionError('No real document read in this witness')

def projection(*args):
    counts['projection'] += 1
    return 'FIXTURE_CALLBACK_REACHED'

for name, attrs in {
    'core': dict(Refusal=Refusal),
    'memory': dict(DocumentGrant=DocumentGrant),
    'github_document': dict(GhReadOnlyGet=Transport, GitHubDocumentReader=Reader),
    'hermes_document': dict(document_result=projection),
}.items():
    module = types.ModuleType('jarvis.' + name)
    vars(module).update(attrs)
    sys.modules[module.__name__] = module
from jarvis.m04_controller import guarded_document_controller

print('PRIMARY', os.getpid(), sys.version.split()[0], 'SQLite', sqlite3.sqlite_version, flush=True)
with tempfile.TemporaryDirectory(prefix='m03-authority-deadline-') as td:
    path = Path(td) / 'board.db'
    with closing(sqlite3.connect(path)) as db:
        db.executescript('''
          CREATE TABLE tasks(id TEXT PRIMARY KEY,current_run_id INTEGER,status TEXT,claim_lock TEXT,worker_pid INTEGER,worker_started_at TEXT,claim_expires INTEGER);
          CREATE TABLE task_runs(id INTEGER PRIMARY KEY,task_id TEXT,status TEXT,claim_lock TEXT,worker_pid INTEGER,worker_started_at TEXT,claim_expires INTEGER,ended_at INTEGER);
          CREATE TABLE task_events(id INTEGER PRIMARY KEY,task_id TEXT,run_id INTEGER,kind TEXT,payload TEXT);
        ''')
        expires = int(time.time()) + 600
        db.execute('INSERT INTO tasks VALUES(?,?,?,?,?,?,?)', ('t', 1, 'running', 'fixture-claim', 103, 'boot:1|3', expires))
        db.execute('INSERT INTO task_runs VALUES(?,?,?,?,?,?,?,?)', (1,'t','running','fixture-claim',103,'boot:1|3',expires,None))
        db.execute('INSERT INTO task_events VALUES(?,?,?,?,?)', (1,'t',1,'worker_bound',json.dumps(dict(pid=102,claim_lock='fixture-claim',started_at='boot:1|2'))))
        db.execute('INSERT INTO task_events VALUES(?,?,?,?,?)', (2,'t',1,'owner_admitted',json.dumps(dict(db='fixture-owner',session_id='session',request_id='kanban:["board","t",1]',pid=101,birth=1.0))))
        db.commit()
    st = path.stat()
    authority = BoundAuthority('board',str(path),st.st_dev,st.st_ino,'t',1,'fixture-claim',102,'boot:1|2','fixture-owner','session',101,1.0,103,'boot:1|3')
    original = path.read_bytes()
    state = dict(delay_until=None, checks=0)
    def receipt(a):
        assert a == authority
        state['checks'] += 1
        if state['delay_until'] is not None:
            time.sleep(max(0, state['delay_until'] - time.monotonic()) + .02)
            state['delay_until'] = None
        return True
    def admitted():
        return strict_bound_read(authority, fingerprint=lambda pid: {102:'boot:1|2',103:'boot:1|3'}[pid],
                                 process_alive=lambda pid: pid in (101,102,103), stop_clear=lambda: True,
                                 reconciled=lambda: True, owner_receipt_matches=receipt)
    grant = DocumentGrant('fixture')
    def context(gate):
        return guarded_document_controller(repo='fixture', grant=grant, gh='NOT_EXECUTED', home=td,
                                           token='SYNTHETIC_NOT_USED', max_calls=128, wall_seconds=600,
                                           is_running=gate)
    assert admitted() is True
    # Contrast: checking only BEFORE a slow but successful authority observation.
    deadline = time.monotonic() + .10
    state['delay_until'] = deadline
    before = counts.copy()
    with context(lambda: time.monotonic() < deadline and admitted() is True):
        assert time.monotonic() >= deadline
        assert counts['transport'] == before['transport'] + 1
    print('RED_PRECHECK_ONLY_CONTEXT_CREATED_AFTER_DEADLINE', flush=True)
    # Existing contract: both ends of a potentially slow guard evaluation.
    deadline = time.monotonic() + .10
    state['delay_until'] = deadline
    before = counts.copy()
    def gate():
        return time.monotonic() < deadline and admitted() is True and time.monotonic() < deadline
    try:
        with context(gate):
            raise AssertionError('late context admitted')
    except Refusal as e:
        assert str(e) == 'DOCUMENT_REVOKED'
    assert time.monotonic() >= deadline and counts == before
    print('PASS_POSTCHECK_REFUSES_BEFORE_TRANSPORT_CONSTRUCTION', flush=True)
    # One context across model/tool intervals: no resetting the transport budget.
    deadline = time.monotonic() + 1
    with context(gate) as (read, running):
        assert read(grant,{}) == 'FIXTURE_CALLBACK_REACHED'
        before = counts.copy()
        state['delay_until'] = deadline
        try:
            read(grant,{})
            raise AssertionError('late callback reached projection')
        except Refusal as e:
            assert str(e) == 'DOCUMENT_REVOKED'
        assert counts == before and time.monotonic() >= deadline
        checks = state['checks']
        assert running() is False
        assert state['checks'] == checks
    assert running() is False
    assert path.read_bytes() == original
    assert sorted(p.name for p in Path(td).iterdir()) == ['board.db']
    print('PASS_SINGLE_CONTEXT_LATE_CALLBACK_REFUSED_STICKY_DB_UNCHANGED', flush=True)
assert not Path(td).exists()
print('PASS_SCOPE_M03_REAL_SQLITE_GUARD_M04_CONTROLLER_DEADLINE_COMPOSITION_ONLY', flush=True)
