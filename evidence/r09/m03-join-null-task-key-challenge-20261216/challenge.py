"""R09 source-slice challenge for NULL TEXT PRIMARY KEY handling in JOIN candidate."""
import hashlib, json, sqlite3, sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
subject=(HERE/'subject_constructor_join.py').read_bytes()
expected_subject_blob='b26f4456b904b5b249bda7d2eb5d4aed7572ba15'
actual_subject_blob=hashlib.sha1(b'blob '+str(len(subject)).encode()+b'\0'+subject).hexdigest()
assert actual_subject_blob==expected_subject_blob,(actual_subject_blob,expected_subject_blob)
subject_ns={}; exec(compile(subject.decode(),'subject_constructor_join.py','exec'),subject_ns)
fixed_ns={}; exec(compile((HERE/'candidate_fixed.py').read_text(),'candidate_fixed.py','exec'),fixed_ns)
current_join=subject_ns['validate_all_provenance_join']
fixed_join=fixed_ns['validate_all_provenance_join']
SCHEMA='''
CREATE TABLE control(id INTEGER PRIMARY KEY CHECK(id=1), stopped INTEGER NOT NULL, seq INTEGER NOT NULL);
INSERT INTO control VALUES(1,0,0);
CREATE TABLE projects(id TEXT PRIMARY KEY, stopped INTEGER NOT NULL DEFAULT 0, last_served INTEGER NOT NULL DEFAULT 0);
CREATE TABLE tasks(
 id TEXT PRIMARY KEY, project TEXT NOT NULL REFERENCES projects(id), op TEXT NOT NULL,
 input TEXT NOT NULL, source_sha TEXT NOT NULL, expected TEXT NOT NULL, label TEXT NOT NULL, priority INTEGER NOT NULL,
 capability TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('PENDING','LEASED','DONE_VERIFIED','BLOCK','PARK','UNKNOWN')), owner TEXT, generation INTEGER NOT NULL DEFAULT 0,
 lease_until REAL, attempts INTEGER NOT NULL DEFAULT 0, reason TEXT
);
CREATE TABLE receipts(task_id TEXT PRIMARY KEY REFERENCES tasks(id), generation INTEGER NOT NULL, evidence TEXT NOT NULL, created REAL NOT NULL);
CREATE TABLE events(seq INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, kind TEXT NOT NULL, task_id TEXT, detail TEXT NOT NULL);
CREATE TABLE quota(name TEXT PRIMARY KEY, remaining INTEGER NOT NULL CHECK(remaining>=0));
INSERT INTO quota VALUES('synthetic',2);
PRAGMA user_version=1;
'''
class Refusal(RuntimeError): pass
def canonical(value): return json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False)
def digest(data): return hashlib.sha256(data).hexdigest()
def parse_detail(raw):
    try:
        detail=json.loads(raw)
        if detail=={}: return None
        if (not isinstance(detail,dict) or set(detail)!={'origin','origin_sha256'}
                or not isinstance(detail['origin'],dict)
                or digest(canonical(detail['origin']).encode())!=detail['origin_sha256']):
            raise Refusal('ORIGIN_EVIDENCE_INVARIANT_FAILURE')
        return detail['origin']
    except (ValueError,TypeError,KeyError) as exc:
        raise Refusal('ORIGIN_EVIDENCE_INVARIANT_FAILURE') from exc
def provenance(db,task_id):
    rows=db.execute("SELECT detail FROM events WHERE task_id=? AND kind='SUBMITTED'",(task_id,)).fetchall()
    if len(rows)!=1: raise Refusal('ADMISSION_EVENT_INVARIANT_FAILURE')
    return parse_detail(rows[0]['detail'])
def baseline(db):
    for row in db.execute('SELECT id FROM tasks'):
        provenance(db,row['id'])
def current(db): current_join(db,parse_detail,Refusal)
def fixed(db): fixed_join(db,parse_detail,Refusal)
def new_db():
    db=sqlite3.connect(':memory:'); db.row_factory=sqlite3.Row
    db.execute('PRAGMA foreign_keys=ON'); db.executescript(SCHEMA)
    db.execute("INSERT INTO projects(id) VALUES ('project-1')")
    return db
def add_task(db,task_id):
    db.execute('INSERT INTO tasks(id,project,op,input,source_sha,expected,label,priority,capability,status) VALUES(?,?,?,?,?,?,?,?,?,?)',
               (task_id,'project-1','sha256','input','s','{}','label',0,'local','PENDING'))
def add_event(db,task_id):
    db.execute("INSERT INTO events(at,kind,task_id,detail) VALUES(1.0,'SUBMITTED',?,'{}')",(task_id,))
def outcome(fn,db):
    try: fn(db); return 'PASS'
    except Exception as exc: return f'{type(exc).__name__}:{exc}'
print(f'ENV python={sys.version.split()[0]} sqlite={sqlite3.sqlite_version}')
print(f'SUBJECT_GIT_BLOB_SHA1={actual_subject_blob}')
print('SCHEMA: exact DDL copied from jarvis/core.py blob c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601')
cases=[]
db=new_db(); add_task(db,'task-valid'); add_event(db,'task-valid'); cases.append(('valid_task',db,'PASS'))
db=new_db(); add_task(db,None); cases.append(('single_null_task',db,'Refusal:ADMISSION_EVENT_INVARIANT_FAILURE'))
db=new_db(); add_task(db,None); add_event(db,None); cases.append(('single_null_task_with_null_event',db,'Refusal:ADMISSION_EVENT_INVARIANT_FAILURE'))
db=new_db(); add_task(db,'task-valid'); add_event(db,'task-valid'); add_task(db,None); cases.append(('valid_plus_null_task',db,'Refusal:ADMISSION_EVENT_INVARIANT_FAILURE'))
db=new_db(); add_task(db,None); add_task(db,None); cases.append(('two_null_task_rows',db,'Refusal:ADMISSION_EVENT_INVARIANT_FAILURE'))
db=new_db(); cases.append(('empty_tasks',db,'PASS'))
failures=0
for name,db,expected in cases:
    integrity=db.execute('PRAGMA integrity_check').fetchone()[0]
    fk=list(db.execute('PRAGMA foreign_key_check'))
    nulls=db.execute('SELECT count(*) FROM tasks WHERE id IS NULL').fetchone()[0]
    a,b,c=outcome(baseline,db),outcome(current,db),outcome(fixed,db)
    ok=(a==expected and c==expected and (b==expected if name in ('valid_task','empty_tasks') else b=='PASS') and integrity=='ok' and not fk)
    if not ok: failures+=1
    print(f'CASE {name} null_task_rows={nulls} integrity={integrity} fk_violations={len(fk)} baseline={a} current_join={b} sentinel_fix={c} EXPECTED={expected} RESULT={"PASS" if ok else "FAIL"}')
    db.close()
assert failures==0, f'{failures} failed cases'
print(f'PASS_SCOPE_R09_JOIN_NULL_PRIMARY_KEY_CHALLENGE={len(cases)}/{len(cases)}')
print('FINDING_CURRENT_JOIN_SKIPS_NULL_TASK_ID=CONFIRMED')
print('FIX_SENTINEL_RESTORES_BASELINE_REFUSAL=CONFIRMED')
print('PRODUCT_SOURCE_CHANGED=NO PRODUCT_TESTS=NOT_RUN ORACLE=NOT_ACCESSED QUANT=NOT_ACCESSED')
