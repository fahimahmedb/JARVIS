"""M03 DEV: native recovery receipt selection; exact function excerpts, local SQLite.
No native dispatcher, admission, process liveness, reclaim or external effect.
"""
import contextlib
import hashlib
import os
import sqlite3
import sys
import tempfile
import types
from pathlib import Path

ROOT = Path(__file__).parent
PIN_DDL = '24fc7ecb94ed238ce9f4f8662084f736e009555a'
raw = (ROOT / 'native_admissions.sql').read_bytes()
assert hashlib.sha1(f'blob {len(raw)}\0'.encode() + raw).hexdigest() == PIN_DDL

# Hermes 750c82d8c6ea29fe0d431cd71d4baef86692eb64:
# _admission_owner.py dcdc0fb358c5c30521a8db955041812a455f7a1c L253-269
MATCH = '''def match_admissions(holder, *, request_id=None, admission_id=None, principal_id=None, session_id=None,
                     include_retired=False):
    """Live rows matching every given filter in ``seq`` order, then (``include_retired`` with a request id) the
    retired API tombstones carrying that request id that match the other filters: the partial-key lookups of the
    gateway's webhook ingress, automation, bot and API server paths."""
    given = [(column, value) for column, value in (('principal_id', principal_id), ('target_session_id', session_id),
                                                   ('request_id', request_id), ('admission_id', admission_id))
             if value is not None]
    where = ' AND '.join(f'{column}=?' for column, _ in given)
    with holder._read_ctx() as conn:
        rows = [_row(row) for row in conn.execute(
            'SELECT * FROM session_admissions' + (' WHERE ' + where if where else '') + ' ORDER BY seq',
            [value for _, value in given])]
        if include_retired and request_id is not None:
            rows.extend(_row(row) for row in terminal_api_admissions(conn, request_id)
                        if all(row[column] == value for column, value in given))
    return rows'''
# kanban_owner_recovery.py 5477db5da34b7469ea3a795bc2713ad2efd6840f
RECOVERY = '''def _admission_row(receipt):
    """``(status, outcome)`` from the owner ledger ``receipt`` names, or None when unreadable.

    None is "the owner said nothing we can read" — never "the owner said the attempt ended".
    """
    if not receipt:
        return None
    from persistence.core.errors import STORE_FAILURES
    from persistence_assembly import open_persistence_reader

    try:
        session_id, request_id = receipt['session_id'], receipt['request_id']
        if session_id is None or request_id is None:
            return None  # a NULL identity names no row, while match() drops a None filter
        with open_persistence_reader(Path(receipt['db'])) as owner:
            rows = owner.admissions.match(session_id=session_id, request_id=request_id)
    except (OSError, KeyError, TypeError, ValueError, *STORE_FAILURES):
        return None
    return (rows[0].status, rows[0].outcome) if rows else None'''

# Only holder/record adapters and import surfaces are doubled. Native SQL selection runs.
def module(name, **attrs):
    m = types.ModuleType(name)
    m.__dict__.update(attrs)
    sys.modules[name] = m

module('persistence')
module('persistence.core')
module('persistence.core.errors', STORE_FAILURES=(sqlite3.Error,))

class Holder:
    def __init__(self, path):
        self.path = path

    @contextlib.contextmanager
    def _read_ctx(self):
        with contextlib.closing(sqlite3.connect(self.path.as_uri() + '?mode=ro', uri=True)) as conn:
            conn.row_factory = sqlite3.Row
            conn.execute('PRAGMA query_only=ON')
            yield conn

ns = {'_row': lambda row: types.SimpleNamespace(**dict(row))}
exec(compile(MATCH, '<native-match>', 'exec'), ns)
match_admissions = ns['match_admissions']

@contextlib.contextmanager
def open_reader(path):
    yield types.SimpleNamespace(admissions=types.SimpleNamespace(
        match=lambda **kwargs: match_admissions(Holder(path), **kwargs)))

module('persistence_assembly', open_persistence_reader=open_reader)
ns = {'Path': Path}
exec(compile(RECOVERY, '<native-recovery>', 'exec'), ns)
observe = ns['_admission_row']
print(f'PID={os.getpid()} PYTHON={sys.version.split()[0]} SQLITE={sqlite3.sqlite_version}')
print('MATCH_SHA256='+hashlib.sha256(MATCH.encode()).hexdigest())
print('RECOVERY_SHA256='+hashlib.sha256(RECOVERY.encode()).hexdigest())

with tempfile.TemporaryDirectory(prefix='m03-recovery-identity-') as tmp:
    path = Path(tmp) / 'owner.db'
    req = 'kanban:["board","task",1]'
    marker = {'db': str(path), 'session_id': 's', 'request_id': req}
    with contextlib.closing(sqlite3.connect(path)) as db:
        db.execute('CREATE TABLE sessions (id TEXT PRIMARY KEY)')
        db.execute("INSERT INTO sessions VALUES('s')")
        db.executescript(raw.decode())
        db.commit()

    def set_rows(rows):
        with contextlib.closing(sqlite3.connect(path)) as db:
            db.execute('DELETE FROM session_admissions')
            for aid, principal, status, outcome in rows:
                db.execute('INSERT INTO session_admissions(admission_id,request_id,principal_id,'
                           'target_session_id,lineage_json,payload_json,payload_digest,intent,status,outcome,'
                           'owner_epoch,generation) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
                           (aid, req, principal, 's', '[]', '{}', 'synthetic', 'queue', status, outcome, 1, 1))
            db.commit()

    active = ('expected-id', 'expected-principal', 'started', None)
    other = ('other-id', 'other-principal', 'terminal', 'completed')
    cases = [([], None, 'missing'), ([active], ('started', None), 'single active'),
             ([other, active], ('terminal', 'completed'), 'ambiguous: terminal selected first'),
             ([active, other], ('started', None), 'ambiguous: active selected first')]
    for rows, expected, label in cases:
        set_rows(rows)
        before = path.read_bytes()
        assert observe(marker) == expected, label
        matches = match_admissions(Holder(path), session_id='s', request_id=req)
        assert len(matches) == len(rows)
        if len(rows) == 2:
            assert {r.admission_id for r in matches} == {'expected-id', 'other-id'}
            exact = match_admissions(Holder(path), session_id='s', request_id=req,
                                     admission_id='expected-id', principal_id='expected-principal')
            assert len(exact) == 1 and exact[0].status == 'started'
        assert path.read_bytes() == before
        print('PASS '+label)
    print('TOTAL 4/4; native partial-key recovery selection is not exact identity proof')
assert not path.exists()
print('SCOPE: native function excerpts + real SQLite/DDL; holder, row and import adapters doubled; no live reclaim')
