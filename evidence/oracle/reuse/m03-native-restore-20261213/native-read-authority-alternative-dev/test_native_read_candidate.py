"""M03 DEV contrast: existing bot delivery projection is not a Kanban receipt.
Execute exact Hermes modules; profile/authority/persistence interfaces are doubles.
All rows, files, identities and SQLite writes belong to a disposable local fixture.
"""
import asyncio
import contextlib
import hashlib
import importlib.util
import json
import os
import sqlite3
import sys
import tempfile
import types
from pathlib import Path

ROOT = Path(__file__).parent
PINS = {
    'delivery_status.py': 'bfeefe7ba4ef419dcaf31e8caaef4571f2eedc47',
    'session_teammate_waits.py': '157317a9eac9131f1d38254241709e617fb46421',
    'native_admissions.sql': '24fc7ecb94ed238ce9f4f8662084f736e009555a',
}


def blob(data):
    return hashlib.sha1(f'blob {len(data)}\0'.encode() + data).hexdigest()


for name, expected in PINS.items():
    assert blob((ROOT / name).read_bytes()) == expected


def module(name, **attrs):
    m = types.ModuleType(name)
    m.__dict__.update(attrs)
    sys.modules[name] = m
    return m


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / file)
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


class Refusal(Exception):
    def __init__(self, reason, **kw):
        self.reason = reason
        super().__init__(reason)


calls = []


@contextlib.contextmanager
def reader(home):
    path = Path(home) / 'state.db'
    with contextlib.closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)) as db:
        db.execute('PRAGMA query_only=ON')
        def get(*, admission_id):
            calls.append(admission_id)
            row = db.execute('SELECT status FROM session_admissions WHERE admission_id=?',
                             (admission_id,)).fetchone()
            return types.SimpleNamespace(status=row[0]) if row else None
        yield types.SimpleNamespace(admissions=types.SimpleNamespace(get=get))


module('bots')
module('gateway')
module('persistence')
module('persistence.core')
module('persistence.core.errors', AuthorityRefusal=Refusal)
module('persistence_assembly', open_persistence_reader=reader,
       profile_scope=lambda *, home: home,
       store_exists=lambda home: (Path(home) / 'state.db').is_file())
module('gateway.session_authorities', require_serving=lambda a: None,
       served_profile_name=lambda home: home.name, authority_for_home=lambda *a: None,
       owner_scope=lambda a: contextlib.nullcontext())
module('gateway.session_persistence', authority_persistence=lambda a: None)
module('bots.roster_probe', _hermes_root=lambda h: h.parent,
       _roster=lambda root: [(p.name, p) for p in root.iterdir() if p.is_dir()],
       _handle=lambda name, names: '@' + name)
load('bots.delivery_status', 'delivery_status.py')
native = load('gateway.session_teammate_waits', 'session_teammate_waits.py')
print(f'PID={os.getpid()} PYTHON={sys.version.split()[0]} SQLITE={sqlite3.sqlite_version} PINS=3/3', flush=True)

with tempfile.TemporaryDirectory(prefix='m03-native-read-fixture-') as tmp:
    root = Path(tmp)
    sender, target = root / 'sender', root / 'target'
    sender.mkdir()
    directory = target / 'runtime' / 'bot_live_delivery'
    directory.mkdir(parents=True)
    path = target / 'state.db'
    with contextlib.closing(sqlite3.connect(path)) as db:
        db.execute('CREATE TABLE sessions (id TEXT PRIMARY KEY)')
        db.execute("INSERT INTO sessions VALUES('s')")
        db.executescript((ROOT / 'native_admissions.sql').read_text())
        db.commit()

    def set_row(admission, principal, request, status):
        with contextlib.closing(sqlite3.connect(path)) as db:
            db.execute('DELETE FROM session_admissions')
            if admission:
                db.execute('INSERT INTO session_admissions(admission_id,request_id,principal_id,'
                           'target_session_id,lineage_json,payload_json,payload_digest,intent,status,'
                           'owner_epoch,generation) VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                           (admission, request, principal, 's', '[]', '{}', 'synthetic', 'queue', status, 1, 1))
            db.commit()

    receipt = directory / 'delivery.json'
    def write_receipt(author='bot:sender', status='queued', admission='a', retry=None):
        record = dict(author={'id': author}, status=status, admission_id=admission,
                      session_id='s', message='synthetic')
        if retry:
            record['retry_admission_id'] = retry
        temp = directory / 'new.tmp'
        temp.write_text(json.dumps(record))
        os.utime(temp, (1234567890, 1234567890))
        temp.replace(receipt)

    def query(caps=('session:read',)):
        conn = types.SimpleNamespace(authority=types.SimpleNamespace(profile_id=str(sender), runner=None),
                                     actor=types.SimpleNamespace(capabilities=frozenset(caps)))
        before = {p: p.read_bytes() for p in target.rglob('*') if p.is_file()}
        try:
            return asyncio.run(native.handlers(conn)['bot_delivery.list'](None, {}))
        finally:
            assert before == {p: p.read_bytes() for p in target.rglob('*') if p.is_file()}

    set_row('k', 'controller', 'kanban:["board","task",1]', 'started')
    assert query()['deliveries'] == [] and calls == []
    print('PASS 1 live Kanban row alone is not listed', flush=True)

    write_receipt()
    set_row('a', 'expected', 'request', 'queued')
    queued = query()
    assert queued['deliveries'][0]['state'] == 'queued' and calls[-1] == 'a'
    set_row(None, None, None, None)
    absent = query()
    assert absent == queued and calls[-1] == 'a'
    print('PASS 2 complete response identical: durable queued vs absent row', flush=True)

    set_row('a', 'other', 'different-request', 'queued')
    assert query() == queued
    assert set(queued['deliveries'][0]) == {'delivery_id','target','target_handle','state','since','preview'}
    print('PASS 3 same response despite different principal/request; identity fields absent', flush=True)

    set_row('a', 'expected', 'request', 'terminal')
    terminal = query()
    assert terminal['deliveries'][0]['state'] == 'claimed'
    write_receipt(status='claimed')
    set_row(None, None, None, None)
    assert query() == terminal
    print('PASS 4 complete response identical: durable terminal vs claimed delivery with no row', flush=True)

    write_receipt(retry='b')
    set_row('b', 'expected', 'different-attempt', 'started')
    result = query()
    assert result['deliveries'][0]['state'] == 'working' and calls[-1] == 'b'
    assert 'admission_id' not in result['deliveries'][0]
    print('PASS 5 retry follows b without exposing b; no original-attempt binding', flush=True)

    write_receipt(author='bot:other')
    count = len(calls)
    assert query()['deliveries'] == [] and len(calls) == count
    try:
        query(caps=())
    except Refusal as exc:
        assert exc.reason == 'permission_denied' and len(calls) == count
    else:
        raise AssertionError('missing refusal')
    print('PASS 6 other author filtered; missing read capability refused', flush=True)

assert not root.exists()
print('TOTAL 6/6; fixture files unchanged by reads; fixture removed', flush=True)
print('SCOPE: exact native gateway and delivery modules + SQLite native admission DDL; profile/authority/roster/persistence doubles; no runtime admission', flush=True)
