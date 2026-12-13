import hashlib, os, sqlite3, sys, types
from contextlib import closing
from pathlib import Path
root=Path(sys.argv[1]); source=(root/'oracle.py').read_text()
h=2166136261
for c in source: h=((h^ord(c))*16777619)&0xffffffff
assert (len(source),h)==(684,0x6fecddba)
print('PRIMARY',os.getpid(),sys.version.split()[0],sqlite3.sqlite_version, 'EXTRACT',len(source),hex(h),hashlib.sha256(source.encode()).hexdigest(),flush=True)
board=root/'fixture.db';tid='fixture';authority=types.SimpleNamespace(run_id=1)
def need(ok,label):
    if not ok: raise RuntimeError(label)
exec(compile(source,'exact-oracle-only','exec'))
with closing(sqlite3.connect(board)) as db:
    db.executescript("CREATE TABLE tasks(id TEXT,status TEXT,current_run_id INTEGER,claim_lock TEXT); CREATE TABLE task_runs(id INTEGER,task_id TEXT,status TEXT,ended_at INTEGER); CREATE TABLE task_events(id INTEGER PRIMARY KEY,task_id TEXT,run_id INTEGER,kind TEXT); INSERT INTO tasks VALUES ('fixture','running',1,'claim'); INSERT INTO task_runs VALUES (1,'fixture','running',NULL);")
    db.commit()
def observed():
    before=hashlib.sha256(board.read_bytes()).digest()
    try: return completion_snapshot()
    finally: assert hashlib.sha256(board.read_bytes()).digest()==before and not any(root.glob('fixture.db-*'))
def add(task,run):
    with closing(sqlite3.connect(board)) as db:
        db.execute("INSERT INTO task_events(task_id,run_id,kind) VALUES (?,?,'completed')",(task,run));db.commit()
assert observed()==('running',1,'claim','running',None,0);print('PASS_ZERO',flush=True)
add('other',99);assert observed()[-1]==0;print('PASS_OTHER_TASK_IGNORED',flush=True)
add('fixture',1);assert observed()[-1]==1;print('PASS_EXACT_RUN_COUNT_ONE',flush=True)
add('fixture',1);assert observed()[-1]==2;print('PASS_DUPLICATE_COUNT_TWO',flush=True)
add('fixture',2)
try: observed()
except RuntimeError as e: assert str(e)=='FOREIGN_COMPLETION_EVENT';print('PASS_FOREIGN_RUN_REFUSED',flush=True)
else: raise AssertionError('foreign run accepted')
print('PASS_SCOPE_M03_R4_COMPLETION_ORACLE_REAL_SQLITE_ONLY',flush=True)
