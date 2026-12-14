"""M03 S02 DEV: late native edges must survive a lost change notification.
Real SQLite, exact native link/gating and Astra impact excerpts; only event,
notification, transaction wrapper and _task_status adapters are fixtures.
No runtime admission, scheduler, model, real project or execution authority.
"""
import contextlib
import hashlib
import os
import sqlite3
import sys
import tempfile
from graphlib import TopologicalSorter
from pathlib import Path
from typing import Iterable, Optional

ROOT = Path(__file__).parent
PINS = {'native_tables.sql': 'c76b9e8ea1918f02019d02e7715610b46fcd7d5f',
        'impact_excerpt.py': 'ae3466fdae146e20b8045cba71dc85a8a9cdbf94',
        'native_link_excerpt.py': '79bba09d8cd9091e64a4b1ad6ba4e42a258d8b11',
        'm03_graph_projection_original.py': '1c0370c3bc6a772138d907074b8d39b1069a402d'}


def blob(data):
    return hashlib.sha1(f'blob {len(data)}\0'.encode() + data).hexdigest()


for name, expected in PINS.items():
    assert blob((ROOT / name).read_bytes()) == expected, name


def require(condition):
    if not condition:
        raise ValueError('unrepresentable')


def label(x):
    return type(x) is str and 0 < len(x) <= 256 and bool(x.strip())


@contextlib.contextmanager
def write_txn(conn):
    conn.execute('BEGIN IMMEDIATE')
    try:
        yield
    except BaseException:
        conn.rollback()
        raise
    else:
        conn.commit()


def task_status(conn, tid):
    return conn.execute('SELECT status FROM tasks WHERE id=?', (tid,)).fetchone()[0]


def append_event(conn, tid, kind, payload):
    events.append((tid, kind, payload))


events = []
ns = dict(sqlite3=sqlite3, Optional=Optional, Iterable=Iterable, write_txn=write_txn,
          _task_status=task_status, _append_event=append_event,
          _inherit_notify_subs=lambda *args: None)
exec(compile((ROOT / 'native_link_excerpt.py').read_bytes(), 'native_link_excerpt.py', 'exec'), ns)
link, parents_satisfied = ns['link_tasks'], ns['_parents_satisfied']
ns = dict(require=require, label=label, TopologicalSorter=TopologicalSorter)
exec(compile((ROOT / 'impact_excerpt.py').read_bytes(), 'impact_excerpt.py', 'exec'), ns)
impact = ns['impact']
source = Path(sys.argv[1]).read_bytes()
assert blob(source) == sys.argv[2]
ns = {}
exec(compile(source, sys.argv[1], 'exec'), ns)
project = ns['project_graph']
print(f'PID={os.getpid()} PYTHON={sys.version.split()[0]} SQLITE={sqlite3.sqlite_version} PINS=4/4 SOURCE={blob(source)}', flush=True)


def observe(path, changed=()):
    before = path.read_bytes()
    with contextlib.closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)) as ro:
        ro.execute('PRAGMA query_only=ON')
        ro.execute('BEGIN')
        report = project(ro, project_id='p', tenant='t', scope_attested=True,
                         snapshot_current=True, changed=changed, impact_fn=impact)
        assert ro.in_transaction
    assert path.read_bytes() == before and list(path.parent.iterdir()) == [path]
    assert report['execution_authorized'] is False
    assert report['verified_completion'] == report['quiescence'] == 'UNKNOWN'
    assert 'foreign-secret' not in repr(report)
    return report


def case(parent_status, child_status, *, method='native', foreign=False, changed=(), grandchild=True):
    with tempfile.TemporaryDirectory(prefix='m03-late-edge-fixture-') as tmp:
        path = Path(tmp) / 'board.db'
        with contextlib.closing(sqlite3.connect(path)) as db:
            db.row_factory = sqlite3.Row
            db.executescript((ROOT / 'native_tables.sql').read_text())
            parent = 'foreign-secret' if foreign else 'a'
            rows = [(parent, parent_status, 'other' if foreign else 'p'), ('b', child_status, 'p'), ('z', 'done', 'p')]
            if grandchild:
                rows.append(('c', 'done', 'p'))
            db.executemany('INSERT INTO tasks(id,title,status,created_at,project_id,tenant) VALUES(?,?,?,1,?,\'t\')',
                           [(tid, tid, status, scope) for tid, status, scope in rows])
            if grandchild:
                db.execute("INSERT INTO task_links VALUES('b','c')")
            if child_status == 'running':
                db.execute("INSERT INTO task_runs(id,task_id,status,started_at) VALUES(7,'b','running',1)")
                db.execute("UPDATE tasks SET current_run_id=7,claim_lock='synthetic' WHERE id='b'")
            db.commit()
            if method == 'native':
                gated = link(db, parent, 'b', expected_child_run_id=7 if child_status == 'running' else None)
                assert gated == (child_status == 'ready' and parent_status not in ('done', 'archived'))
            else:
                db.execute('INSERT INTO task_links VALUES(?,?)', (parent, 'b'))
                db.commit()
            assert parents_satisfied(db, 'b') == (parent_status in ('done', 'archived'))
            status = task_status(db, 'b')
        result = observe(path, changed)
        assert result['native_states']['b'] == status
        return result


# Expected results fixed before running either revision; normal blocked states
# are not inconsistent. An archived child is intentionally not an active phase.
# Parent IDs outside the selected scope stay redacted.
CASES = [
    ('late_done', 'ready', 'done', {}, ['b'], ['b','c']),
    ('late_review', 'todo', 'review', {'grandchild':False}, ['b'], ['b']),
    ('native_ready_demoted', 'todo', 'ready', {'grandchild':False}, [], []),
    ('restored_ready_conflict', 'todo', 'ready', {'method':'restored','grandchild':False}, ['b'], ['b']),
    ('running_handoff', 'todo', 'running', {'grandchild':False}, ['b'], ['b']),
    ('archived_parent', 'archived', 'done', {}, [], []),
    ('done_parent', 'done', 'done', {}, [], []),
    ('archived_child', 'todo', 'archived', {'grandchild':False}, [], []),
    ('todo_waiting', 'ready', 'todo', {'grandchild':False}, [], []),
    ('blocked_waiting', 'ready', 'blocked', {'grandchild':False}, [], []),
    ('scheduled_waiting', 'ready', 'scheduled', {'grandchild':False}, [], []),
    ('foreign_parent', 'ready', 'done', {'foreign':True}, [], ['b','c']),
    ('known_change', 'done', 'done', {'changed':('a',)}, [], ['a','b','c']),
]
fail = 0
for name, p, c, kw, conflicts, recheck in CASES:
    r = case(p, c, **kw)
    expected_status = 'RECONCILE' if conflicts or kw.get('foreign') else 'DEV_GRAPH_ONLY'
    good = (r.get('dependency_conflicts', []) == conflicts and r['status'] == expected_status
            and r['recheck_lower_bound'] == recheck and 'z' not in recheck
            and ('z' in r['not_affected_in_visible_graph']) != bool(kw.get('foreign')))
    fail += not good
    print(f'{"PASS" if good else "FAIL"} {name} status={r["status"]} conflicts={r.get("dependency_conflicts", [])} recheck={r["recheck_lower_bound"]}', flush=True)
print(f'TOTAL {len(CASES)-fail}/{len(CASES)}; sources read-only; scratch fixtures removed', flush=True)
sys.exit(bool(fail))
