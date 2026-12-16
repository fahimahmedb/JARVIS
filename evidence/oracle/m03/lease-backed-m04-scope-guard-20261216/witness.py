import json
import re
import sqlite3
import time
from contextlib import contextmanager

class Refusal(RuntimeError):
    pass

CAPS = {'local', 'mac'}
MAX_ATTEMPTS = 3
SAFE_NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,100}\Z')


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False)


class StoreSlice:
    """Minimal SQLite fixture; exact claim/stop/_active method bodies are source-derived."""
    def __init__(self):
        self.db = sqlite3.connect(':memory:', isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.executescript('''
            CREATE TABLE control(id INTEGER PRIMARY KEY CHECK(id=1), stopped INTEGER NOT NULL, seq INTEGER NOT NULL);
            INSERT INTO control VALUES(1,0,0);
            CREATE TABLE projects(id TEXT PRIMARY KEY, stopped INTEGER NOT NULL DEFAULT 0, last_served INTEGER NOT NULL DEFAULT 0);
            INSERT INTO projects VALUES('p1',0,0),('p2',0,0);
            CREATE TABLE tasks(
              id TEXT PRIMARY KEY, project TEXT NOT NULL, op TEXT NOT NULL, input TEXT NOT NULL,
              source_sha TEXT NOT NULL, expected TEXT NOT NULL, label TEXT NOT NULL, priority INTEGER NOT NULL,
              capability TEXT NOT NULL, status TEXT NOT NULL, owner TEXT, generation INTEGER NOT NULL DEFAULT 0,
              lease_until REAL, attempts INTEGER NOT NULL DEFAULT 0, reason TEXT
            );
            INSERT INTO tasks VALUES('t1','p1','sha256','fixture','aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa',
              '"bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"','test',1,'local','PENDING',NULL,0,NULL,0,NULL);
            CREATE TABLE events(seq INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, kind TEXT NOT NULL, task_id TEXT, detail TEXT NOT NULL);
        ''')

    # Exact Store.tx body from jarvis/core.py lines 142-149.
    @contextmanager
    def tx(self):
        self.db.execute('BEGIN IMMEDIATE')
        try:
            yield
            self.db.execute('COMMIT')
        except BaseException:
            self.db.execute('ROLLBACK')
            raise

    # Exact Store.event body from jarvis/core.py lines 151-153.
    def event(self, kind, task_id=None, **detail):
        self.db.execute('INSERT INTO events(at,kind,task_id,detail) VALUES(?,?,?,?)',
                        (time.time(), kind, task_id, canonical(detail)))

    # Exact Store.stop body from jarvis/core.py lines 220-234.
    def stop(self, project=None, value=True):
        with self.tx():
            if project is None:
                self.db.execute('UPDATE control SET stopped=? WHERE id=1', (int(value),))
                where, args = '', ()
            else:
                if not self.db.execute('SELECT 1 FROM projects WHERE id=?', (project,)).fetchone():
                    raise Refusal('UNKNOWN_PROJECT')
                self.db.execute('UPDATE projects SET stopped=? WHERE id=?', (int(value), project))
                where, args = ' AND project=?', (project,)
            if value:
                self.db.execute("UPDATE tasks SET status='PENDING', owner=NULL, lease_until=NULL, generation=generation+1, reason='STOP_REVOKED' WHERE status='LEASED'" + where, args)
            self.event('STOP' if value else 'RESUME', project=project)

    # Exact Store.claim body from jarvis/core.py lines 243-287.
    def claim(self, owner, seconds=30.0, available=('local',), *, now=None, allowed_projects=None):
        if not SAFE_NAME.fullmatch(owner) or not 0 < seconds <= 3600 or not set(available) <= CAPS:
            raise Refusal('INVALID_LEASE')
        scoped=allowed_projects is not None
        if scoped:
            if not isinstance(allowed_projects,(tuple,list,frozenset)) or not 1<=len(allowed_projects)<=10 or not all(isinstance(p,str) and SAFE_NAME.fullmatch(p) for p in allowed_projects) or not available:
                raise Refusal('INVALID_WORKER_SCOPE')
            projects=tuple(sorted(set(allowed_projects)))
            project_where=' AND project IN ('+','.join('?' for _ in projects)+') AND capability IN ('+','.join('?' for _ in available)+')'
            selection_where=' AND t.project IN ('+','.join('?' for _ in projects)+') AND t.capability IN ('+','.join('?' for _ in available)+')'
            selection_args=projects+tuple(available)
        else:
            projects=()
            project_where=''
            selection_where=''
            selection_args=()
        with self.tx():
            now = time.time() if now is None else now
            if self.db.execute('SELECT stopped FROM control WHERE id=1').fetchone()[0]:
                return None
            expired = self.db.execute('SELECT id,attempts FROM tasks WHERE status=\'LEASED\' AND lease_until<=?'+project_where, (now,)+selection_args).fetchall()
            for row in expired:
                status = 'BLOCK' if row['attempts'] >= MAX_ATTEMPTS else 'PENDING'
                self.db.execute('UPDATE tasks SET status=?, owner=NULL, lease_until=NULL, reason=\'LEASE_EXPIRED\' WHERE id=?', (status, row['id']))
                self.event('LEASE_EXPIRED', row['id'], next=status)
            if not scoped:
                unavailable = self.db.execute('SELECT t.id,t.capability FROM tasks t JOIN projects p ON t.project=p.id WHERE t.status=\'PENDING\' AND p.stopped=0').fetchall()
                for row in unavailable:
                    if row['capability'] not in available:
                        self.db.execute('UPDATE tasks SET status=\'PARK\',reason=\'CAPABILITY_UNAVAILABLE\' WHERE id=?', (row['id'],))
                        self.event('PARK', row['id'], reason='CAPABILITY_UNAVAILABLE')
            row = self.db.execute('''
                SELECT t.* FROM tasks t JOIN projects p ON t.project=p.id
                WHERE t.status='PENDING' AND p.stopped=0
            '''+selection_where+' ORDER BY p.last_served ASC,t.priority DESC,t.id ASC LIMIT 1',selection_args).fetchone()
            if row is None:
                return None
            self.db.execute('UPDATE control SET seq=seq+1 WHERE id=1')
            seq = self.db.execute('SELECT seq FROM control WHERE id=1').fetchone()[0]
            self.db.execute('UPDATE projects SET last_served=? WHERE id=?', (seq, row['project']))
            self.db.execute('UPDATE tasks SET status=\'LEASED\',owner=?,generation=generation+1,lease_until=?,attempts=attempts+1,reason=NULL WHERE id=?',
                            (owner, now+seconds, row['id']))
            result = dict(self.db.execute('SELECT * FROM tasks WHERE id=?', (row['id'],)).fetchone())
            self.event('LEASED', row['id'], owner=owner, generation=result['generation'])
            return result

    # Exact Store._active body from jarvis/core.py lines 289-298.
    def _active(self, lease, now):
        row = self.db.execute('''
            SELECT t.*,p.stopped AS project_stop,c.stopped AS global_stop
            FROM tasks t JOIN projects p ON t.project=p.id CROSS JOIN control c WHERE t.id=?
        ''', (lease['id'],)).fetchone()
        if (row is None or row['status'] != 'LEASED' or row['owner'] != lease['owner']
                or row['generation'] != lease['generation'] or row['lease_until'] <= now
                or row['project_stop'] or row['global_stop']):
            raise Refusal('STALE_OR_STOPPED_LEASE')
        return row


def m03_guard_naive(store, lease, expected_project, now):
    # Deliberately unsafe control: closes over the mutable lease dictionary.
    row = store._active(lease, now())
    if row['project'] != expected_project:
        raise Refusal('M03_SCOPE_GRANT_MISMATCH')

    def is_running():
        try:
            current = store._active(lease, now())
            return current['project'] == expected_project
        except Refusal:
            return False
    return is_running


def m03_guard(store, lease, expected_project, now):
    # Corrected candidate: freeze the exact claim identity before creating the callback.
    identity = (lease['id'], lease['owner'], lease['generation'])

    def current_row():
        key = {'id': identity[0], 'owner': identity[1], 'generation': identity[2]}
        return store._active(key, now())

    row = current_row()
    if row['project'] != expected_project:
        raise Refusal('M03_SCOPE_GRANT_MISMATCH')

    def is_running():
        try:
            current = current_row()
            return current['project'] == expected_project
        except Refusal:
            return False
    return is_running


def m04_running_latch(is_running):
    # Exact M04 guarded_document_controller.running body, lines 30-39.
    revoked = False
    def running():
        nonlocal revoked
        if revoked:
            return False
        try:
            allowed = is_running() is True
        except Exception:
            allowed = False
        if not allowed:
            revoked = True
        return not revoked
    return running


def make_store():
    s=StoreSlice()
    return s


def make_lease(store, owner='worker-a', now=100.0):
    result=store.claim(owner, seconds=100.0, now=now, allowed_projects=('p1',))
    assert result is not None and result['project']=='p1' and result['status']=='LEASED'
    return result


def run():
    passed=[]
    now_value=[100.0]
    now=lambda: now_value[0]

    # 1. Actual claim body produces a lease that binds to the matching project.
    s=make_store(); l=make_lease(s); g=m03_guard(s,l,'p1',now)
    assert m04_running_latch(g)() is True
    passed.append('exact Store.claim lease admitted for matching project')

    # 2. A p1 lease cannot be bound to a p2 DocumentGrant.
    s=make_store(); l=make_lease(s)
    try: m03_guard(s,l,'p2',now)
    except Refusal as e: assert str(e)=='M03_SCOPE_GRANT_MISMATCH'
    else: raise AssertionError('cross-project grant accepted')
    passed.append('cross-project grant refused at bind')

    # 3. _active ignores lease['project']; naive field-only binding accepts p2 incorrectly.
    s=make_store(); l=make_lease(s); l['project']='p2'
    assert l['project']=='p2'  # a naive adapter comparing only this field would accept p2
    row=s._active(l,now())
    assert row['project']=='p1' and row['project']!='p2'
    try: m03_guard(s,l,'p2',now)
    except Refusal: pass
    else: raise AssertionError('tampered project accepted as scope')
    passed.append('mutable lease.project counterexample rejected using actual Store row')

    # 4. A callback over the mutable dict can be retargeted to another active lease;
    #    the corrected callback captures immutable (id, owner, generation).
    s=make_store(); l=make_lease(s)
    naive=m03_guard_naive(s,l,'p1',now)
    safe=m03_guard(s,l,'p1',now)
    s.db.execute("UPDATE tasks SET status='BLOCK',owner=NULL,lease_until=NULL WHERE id='t1'")
    s.db.execute("INSERT INTO tasks VALUES('t2','p1','sha256','fixture2','cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc','\"dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd\"','test2',1,'local','PENDING',NULL,0,NULL,0,NULL)")
    l2=s.claim('worker-b',seconds=100.0,now=101.0,allowed_projects=('p1',))
    assert l2 is not None and l2['id']=='t2'
    l.update({k:l2[k] for k in ('id','project','owner','generation')})
    assert naive() is True
    assert safe() is False
    passed.append('mutable lease identity retarget reproduced; immutable callback remains bound')

    # 5. Project STOP revokes and RESUME cannot revive the old context or generation.
    s=make_store(); l=make_lease(s); g=m04_running_latch(m03_guard(s,l,'p1',now))
    assert g() is True
    s.stop(project='p1',value=True); assert g() is False
    s.stop(project='p1',value=False); assert g() is False
    l2=s.claim('worker-b',seconds=100.0,now=101.0,allowed_projects=('p1',))
    assert l2 is not None and l2['generation']!=l['generation']
    assert g() is False
    passed.append('exact Store.stop STOP/RESUME revokes old context; fresh claim is distinct')

    # 6. Global STOP revokes the active lease.
    s=make_store(); l=make_lease(s); g=m03_guard(s,l,'p1',now)
    s.stop(value=True); assert g() is False
    passed.append('exact global Store.stop revokes')

    # 7. Lease expiry is fail-closed at the exact boundary.
    s=make_store(); l=make_lease(s); g=m03_guard(s,l,'p1',now)
    now_value[0]=l['lease_until']; assert g() is False
    passed.append('lease expiry revokes at exact boundary')
    now_value[0]=100.0

    # 8. A new claim generation/owner invalidates the old lease.
    s=make_store(); l=make_lease(s); g=m03_guard(s,l,'p1',now)
    s.db.execute("UPDATE tasks SET generation=generation+1,owner='worker-b',lease_until=250 WHERE id='t1'")
    assert g() is False
    passed.append('stale generation and owner refused')

    # 9. A live project-row change revokes an already bound context.
    s=make_store(); l=make_lease(s); g=m03_guard(s,l,'p1',now)
    s.db.execute("UPDATE tasks SET project='p2' WHERE id='t1'")
    assert g() is False
    passed.append('live Store project drift revokes')

    # 10. M04 revocation latch remains closed if the external guard later returns true.
    state=[False]
    g=m04_running_latch(lambda: state[0]); assert g() is False
    state[0]=True; assert g() is False
    passed.append('M04 revocation latch is sticky')

    # 11. Exceptions from the trusted guard fail closed and remain revoked.
    def broken_guard(): raise RuntimeError('synthetic only')
    g=m04_running_latch(broken_guard); assert g() is False; assert g() is False
    passed.append('guard exception fails closed')

    # 12. Missing task row fails closed.
    s=make_store(); l=make_lease(s); g=m03_guard(s,l,'p1',now)
    s.db.execute("DELETE FROM tasks WHERE id='t1'")
    assert g() is False
    passed.append('missing lease row fails closed')

    print(f'Ran {len(passed)} tests; {len(passed)}/{len(passed)} PASS; exit 0')
    for i,item in enumerate(passed,1): print(f'{i:02d}. PASS {item}')

if __name__=='__main__': run()
