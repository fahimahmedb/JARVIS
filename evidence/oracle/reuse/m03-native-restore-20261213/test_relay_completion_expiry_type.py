"""M03 DEV: exact complete_task body, SQLite real, explicit dependency adapters.
Input: pinned native kanban_db.py (or exact extracted complete_task function).
No network, Hermes runtime, Oracle, project state or credentials.
"""
import ast, hashlib, sqlite3, sys, types
from contextlib import contextmanager, closing
from pathlib import Path
from typing import Optional, Iterable, Any

NATIVE='255cce40d3d2a6fdb3bb8dff54445598fb86c8b32377f00dbd1a2ac0c6da10d9'
OLD='487d39b5ab739bd8ff832fb2f1252b820a1f8c4a908ff7787a6756418948face'
NOW=1700000000

def digest(s): return hashlib.sha256(s.rstrip().encode()).hexdigest()
def once(s,a,b):
    assert s.count(a)==1, a
    return s.replace(a,b,1)
def patch(s):
    s=once(s,'    fire_lifecycle_hook: bool = True, force: bool = False,\n','    fire_lifecycle_hook: bool = True, force: bool = False,\n    expected_claim_lock: Any = _UNSET,\n')
    s=once(s,'    now = int(time.time())\n','''    # Opt-in only for an externally bound controller's local comparison.
    # An explicitly missing claim never falls back to the manual route.
    claim_fenced = expected_claim_lock is not _UNSET
    if claim_fenced and (
        type(expected_run_id) is not int or expected_run_id <= 0
        or type(expected_claim_lock) is not str or not expected_claim_lock.strip()
        or force or metadata is not None or created_cards is not None
        or not (_substantive_text(summary) or _substantive_text(result))
    ):
        return False
    now = int(time.time())
''')
    s=once(s,'    acceptance = prepare_acceptance(conn, task_id, expected_run_id, metadata)\n','''    # The native PR prepare step can bind a contract BEFORE the terminal
    # transaction. The strict route refuses non-local contracts in its atomic
    # UPDATE and never enters that step. Existing callers are unchanged.
    if claim_fenced and metadata is not None:
        return False
    acceptance = None if claim_fenced else prepare_acceptance(conn, task_id, expected_run_id, metadata)
''')
    s=once(s,'        sql = """\n','        if claim_fenced:\n            now = int(time.time())  # authority time inside the write lock\n        sql = """\n')
    extra=" AND status = 'running'\n AND COALESCE(completion_contract, '') IN ('', 'local-only')\n AND claim_lock = ?\n AND claim_expires >= ?\n AND EXISTS (\n   SELECT 1 FROM task_runs r\n   WHERE r.id = tasks.current_run_id\n     AND r.task_id = tasks.id\n     AND r.status = 'running'\n     AND r.ended_at IS NULL\n     AND r.claim_lock = tasks.claim_lock\n     AND r.claim_expires >= ?\n )"
    s=once(s,'        if conn.execute(sql, params).rowcount != 1:\n', '        if claim_fenced:\n            sql += "'+extra.replace('\n','\\n')+'"\n            params = (*params, expected_claim_lock, now, now)\n        if conn.execute(sql, params).rowcount != 1:\n')
    return s

def run(source):
    node=next(n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef) and n.name=='complete_task')
    native=ast.get_source_segment(source,node)
    assert digest(native)==NATIVE
    old=patch(native)
    assert digest(old)==OLD, digest(old)
    fixed=once(old,'AND claim_expires >= ?',"AND typeof(claim_expires) = 'integer' AND claim_expires >= ?")
    fixed=once(fixed,'AND r.claim_expires >= ?',"AND typeof(r.claim_expires) = 'integer' AND r.claim_expires >= ?")
    assert fixed.replace("AND typeof(claim_expires) = 'integer' ",'').replace("AND typeof(r.claim_expires) = 'integer' ",'')==old
    print('NATIVE_SHA256',digest(native),'OLD_SHA256',digest(old),'FIXED_SHA256',digest(fixed))
    def trap(*a,**kw): raise AssertionError('unexpected adapter')
    package=types.ModuleType('hermes_cli');package.__path__=[]
    mod=types.ModuleType('hermes_cli.kanban_pr_acceptance_store');mod.prepare_acceptance=mod.record_acceptance=trap
    sys.modules[package.__name__]=package;sys.modules[mod.__name__]=mod
    @contextmanager
    def write_txn(c):
        c.execute('BEGIN IMMEDIATE')
        try: yield
        except BaseException: c.rollback();raise
        else: c.commit()
    def end_run(c,t,**kw):
        assert kw['status']=='done'
        assert c.execute("UPDATE task_runs SET status='done',ended_at=? WHERE task_id=? AND status='running'",(NOW,t)).rowcount==1
        return 1
    def append_event(c,t,k,p,*,run_id): c.execute('INSERT INTO task_events VALUES (?,?,?)',(t,run_id,k))
    def build(s):
        g=dict(sqlite3=sqlite3,Optional=Optional,Iterable=Iterable,Any=Any,_UNSET=object(),time=types.SimpleNamespace(time=lambda:NOW),
            _substantive_text=lambda v: isinstance(v,str) and bool(v.strip()),_parents_satisfied=lambda *a:True,
            _gate_created_cards=lambda *a:[],_gate_empty_completion=lambda *a,**kw:None,_merge_completion_prose_artifacts=lambda *a,**kw:None,
            write_txn=write_txn,_claim_is_live=trap,LiveClaimError=RuntimeError,_stage_completion_artifacts=trap,_end_run=end_run,_synthesize_ended_run=trap,
            _REVIEW_APPROVED_NOTE='unused',_append_event=append_event,_completed_event_payload=lambda *a:{},
            _flag_phantom_prose_refs=lambda *a:None,_clear_failure_counter=lambda *a:None,recompute_ready=lambda *a:None,_cleanup_workspace=lambda *a:None,get_task=lambda *a:None,_fire_task_hook=trap)
        exec(compile(s,'pinned-complete-task','exec'),g)
        return g['complete_task']
    cases=[('valid',NOW+10,NOW+10,True,True),('expired',NOW-1,NOW+10,False,False)]
    for label,v in [('text','invalid'),('blob',b'bad'),('real',NOW+.5)]:
        cases.extend([(label+'-task',v,NOW+10,True,False),(label+'-run',NOW+10,v,True,False)])
    for label,t,r,want_old,want_fixed in cases:
        got=[]
        for f in (build(old),build(fixed)):
            with closing(sqlite3.connect(':memory:',isolation_level=None)) as c:
                c.row_factory=sqlite3.Row
                c.executescript('''CREATE TABLE tasks(id TEXT PRIMARY KEY,status TEXT,result TEXT,completed_at INTEGER,claim_lock TEXT,claim_expires INTEGER,worker_pid INTEGER,worker_started_at INTEGER,block_kind TEXT,block_recurrences INTEGER,current_run_id INTEGER,completion_contract TEXT);
                CREATE TABLE task_runs(id INTEGER PRIMARY KEY,task_id TEXT,status TEXT,claim_lock TEXT,claim_expires INTEGER,ended_at INTEGER);
                CREATE TABLE task_events(task_id TEXT,run_id INTEGER,kind TEXT);''')
                c.execute("INSERT INTO tasks VALUES ('t','running',NULL,NULL,'claim',?,42,1,NULL,0,1,'local-only')",(t,))
                c.execute("INSERT INTO task_runs VALUES (1,'t','running','claim',?,NULL)",(r,))
                snapshot=lambda:tuple(c.iterdump())
                before=snapshot()
                ok=f(c,'t',result='synthetic receipt',expected_run_id=1,expected_claim_lock='claim',fire_lifecycle_hook=False)
                assert type(ok) is bool
                if ok:
                    assert tuple(c.execute('SELECT status,claim_lock FROM tasks').fetchone())==('done',None)
                    assert tuple(c.execute('SELECT status,ended_at FROM task_runs').fetchone())==('done',NOW)
                    assert c.execute('SELECT count(*) FROM task_events').fetchone()[0]==1
                else: assert snapshot()==before
                got.append(ok)
        assert got==[want_old,want_fixed],(label,got)
        print(label,'old/fixed',*got)
    print('PASS_SCOPE_M03_EXACT_COMPLETION_FUNCTION_EXPIRY_TYPE_ADAPTERS_ONLY 8/8 paired cases; no mutation on refusal')

if __name__=='__main__': run(Path(sys.argv[1]).read_text())
