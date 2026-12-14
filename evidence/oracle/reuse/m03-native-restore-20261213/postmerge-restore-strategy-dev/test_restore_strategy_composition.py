import contextlib, hashlib, json, os, sqlite3, sys, tempfile, time
from graphlib import TopologicalSorter
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent
PINS = {
    'restore_preflight.py': '02111c4ce0315cb591476a25616014a28ca61bf2',
    'm03_graph_projection.py': '8855d815e0767763b05d4ab82f8d5e28cc99bbef',
    'native_tables.sql': 'c76b9e8ea1918f02019d02e7715610b46fcd7d5f',
    'impact_excerpt.py': 'ae3466fdae146e20b8045cba71dc85a8a9cdbf94',
    'native_excerpt.py': 'bd2556cfa42ddfe6f66011438f5d6a49beb146ed',
    'native_relocate_excerpt.py': '2a1d5a84abd6f6e374c80cd858a082a7e2deca9d',
}
for name, sha in PINS.items():
    data = (ROOT / name).read_bytes()
    assert hashlib.sha1(f'blob {len(data)}\0'.encode() + data).hexdigest() == sha, name
sys.path.insert(0, str(ROOT))
from restore_preflight import inspect
from m03_graph_projection import project_graph
from native_excerpt import _snapshot_db, _scrub_local_state


def require(ok):
    if not ok:
        raise ValueError('invalid fixture')


def label(s):
    return type(s) is str and 0 < len(s) <= 256 and bool(s.strip())


exec((ROOT / 'impact_excerpt.py').read_text(), globals())


@contextlib.contextmanager
def write_txn(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback()
        raise


def projection(path, attested, current):
    with contextlib.closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)) as db:
        db.execute('PRAGMA query_only=ON')
        db.execute('BEGIN')
        return project_graph(db, project_id='p', tenant='t', scope_attested=attested,
                             snapshot_current=current, changed=(), impact_fn=impact)


print(f'PID={os.getpid()} PY={sys.version.split()[0]} SQLITE={sqlite3.sqlite_version} PINS={len(PINS)}/6')
for case in ('clean', 'late_edge', 'interrupted', 'changed_step', 'forged_scope', 'stale_source'):
    with tempfile.TemporaryDirectory(prefix='m03-restore-strategy-') as tmp:
        root = Path(tmp)
        src, dst = root / 'source.db', root / 'target.db'
        states = ('todo', 'done', 'done') if case == 'late_edge' else ('done', 'running', 'todo') if case == 'interrupted' else ('done', 'done', 'todo')
        with contextlib.closing(sqlite3.connect(src)) as db:
            db.executescript((ROOT / 'native_tables.sql').read_text() + '''
ALTER TABLE tasks ADD COLUMN completion_contract TEXT;
CREATE TABLE task_events(id INTEGER PRIMARY KEY, task_id TEXT, run_id INTEGER, kind TEXT, payload TEXT, created_at INTEGER);
CREATE TABLE task_comments(id INTEGER PRIMARY KEY, task_id TEXT, author TEXT, body TEXT, created_at INTEGER);
CREATE TABLE task_attachments(id INTEGER PRIMARY KEY, task_id TEXT, filename TEXT, size INTEGER, stored_path TEXT);
CREATE TABLE kanban_notify_subs(id INTEGER PRIMARY KEY);
''')
            for id, state in zip(('a', 'b', 'c', 'z'), (*states, 'done')):
                db.execute('INSERT INTO tasks(id,title,status,created_at,project_id,tenant,current_step_key) VALUES(?,?,?,?,?,?,?)', (id,id,state,1,'p','t','step1'))
            db.execute("INSERT INTO tasks(id,title,status,created_at,project_id,tenant) VALUES('foreign-secret','foreign','done',1,'other','t')")
            db.executemany('INSERT INTO task_links VALUES(?,?)', [('a','b'), ('b','c')])
            if case == 'interrupted':
                db.execute("UPDATE tasks SET claim_lock='fixture', current_run_id=1,worker_pid=999 WHERE id='b'")
                db.execute("INSERT INTO task_runs(id,task_id,status,started_at,claim_lock,worker_pid) VALUES(1,'b','running',100,'fixture',999)")
            db.commit()
        _snapshot_db(src, dst)
        with contextlib.closing(sqlite3.connect(dst)) as db:
            db.row_factory = sqlite3.Row
            with write_txn(db):
                _scrub_local_state(db)
            env = dict(sqlite3=sqlite3, time=time, Path=Path, json=json,
                       kb=SimpleNamespace(attachments_root=lambda _: root / 'attachments', write_txn=write_txn),
                       _scrub_local_state=_scrub_local_state,
                       _placeholders=lambda xs: ','.join('?' for _ in xs),
                       _DISPATCHABLE_STATUSES=('ready','running','todo','scheduled'))
            exec((ROOT / 'native_relocate_excerpt.py').read_text(), env)
            env['_relocate_imported_rows'](db, 'fixture')
            with write_txn(db):
                if case == 'changed_step':
                    db.execute("UPDATE tasks SET current_step_key='wrong' WHERE id='b'")
                if case == 'forged_scope':
                    db.execute("UPDATE tasks SET project_id='p' WHERE id='b'")
        before = (src.read_bytes(), dst.read_bytes())
        compare = inspect(src, dst)
        source = projection(src, True, case != 'stale_source')  # synthetic attestation only
        target = projection(dst, False, False)  # restored copy never admitted
        assert compare['resume_authorized'] is False
        for result in (source, target):
            assert result['execution_authorized'] is False
            assert result['verified_completion'] == result['quiescence'] == 'UNKNOWN'
            assert 'foreign-secret' not in repr(result)
        assert target['status'] == 'UNKNOWN'
        if case in ('clean', 'late_edge', 'stale_source'):
            assert compare['verdict'] == 'CLEAR_COMPARISON_ONLY', compare
        else:
            assert compare['verdict'] == 'BLOCK', compare
        if case in ('late_edge','interrupted'):
            assert source['status'] == 'RECONCILE' and source['recheck_lower_bound'] == ['b','c'], source
            assert 'z' in source['not_affected_in_visible_graph']
        elif case == 'stale_source':
            assert source['status'] == 'UNKNOWN'
        else:
            assert source['status'] == 'DEV_GRAPH_ONLY'
        if case == 'interrupted':
            assert compare['reconcile_task_ids'] == ['b']
        if case == 'changed_step':
            assert 'TASK_CHANGED:b' in compare['issues']
        if case == 'forged_scope':
            assert 'TARGET_LOCAL_STATE:b:project_id' in compare['issues']
        assert before == (src.read_bytes(), dst.read_bytes())
        print(case, compare['verdict'], source['status'], target['status'],
              'recheck=' + str(source.get('recheck_lower_bound')), 'NO_AUTHORITY')
    assert not root.exists()
print('PASS 6/6; fixture directories removed; snapshots unchanged during inspection')
