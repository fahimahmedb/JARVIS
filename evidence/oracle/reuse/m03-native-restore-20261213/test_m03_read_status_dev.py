import dataclasses, hashlib, json, os, pathlib, sqlite3, subprocess, sys, time
from contextlib import closing
from m03_read_status_dev import ReadGrant, read_status
P = pathlib.Path
root=P(sys.argv[1]); db=root/'board.db'
def seal():
    db.chmod(0o444)
    s=db.stat()
    return ReadGrant(('owned','p1','t1'),root,hashlib.sha256(db.read_bytes()).hexdigest(),int(time.time()),s.st_dev,s.st_ino)
def observe(grant, scope):
    args=dataclasses.asdict(grant); args['root']=str(args['root'])
    payload=json.dumps([args,scope])
    before={str(p.relative_to(root)):(p.lstat().st_mode, p.lstat().st_ino, hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None) for p in root.rglob('*')}
    proc=subprocess.run([sys.executable,'-I','-B','-c', '''import json,sys,os,pathlib; sys.path.insert(0,sys.argv[1]); from m03_read_status_dev import ReadGrant,read_status; a,s=json.loads(sys.argv[2]); a['root']=pathlib.Path(a['root']); a['scope']=tuple(a['scope']); assert os.geteuid()==65534; print(json.dumps(read_status(ReadGrant(**a),tuple(s))))''',str(P(__file__).parent),payload],user=65534,group=65534,extra_groups=[],capture_output=True,text=True,check=True)
    after={str(p.relative_to(root)):(p.lstat().st_mode, p.lstat().st_ino, hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None) for p in root.rglob('*')}
    assert before==after
    return json.loads(proc.stdout)
for name in ['fleet','profile']:(root/name).mkdir(mode=0o755)
with closing(sqlite3.connect(db)) as c:
    c.execute('CREATE TABLE tasks(id TEXT PRIMARY KEY,status TEXT,priority INTEGER,block_kind TEXT,current_run_id INTEGER,project_id TEXT,tenant TEXT)')
    c.executemany('INSERT INTO tasks VALUES(?,?,?,?,?,?,?)',[('a','done',1,None,None,'p1','t1'),('b','running',2,None,7,'p1','t1'),('foreign','done',0,None,None,'p2','t1'),('tenant','done',0,None,None,'p1','t2')])
    c.commit()
g=seal(); s=g.scope
probe=subprocess.run([sys.executable,'-I','-B','-c', '''import os,sys,pathlib; p=pathlib.Path(sys.argv[1]); assert os.geteuid()==65534
for path,mode in ((p/'board.db','r+b'),(p/'must-not-create','xb')):
    try:
        with path.open(mode): pass
    except PermissionError: pass
    else: raise AssertionError('unexpected write access')
print('PASS_OS_WRITE_AND_CREATE_DENIED')''',str(root)],user=65534,group=65534,extra_groups=[],capture_output=True,text=True,check=True)
print(probe.stdout.strip(),flush=True); assert not (root/'must-not-create').exists()
x=observe(g,s); assert [v[0] for v in x['raw_tasks']]==['a','b'] and x['verified_completion']=='UNKNOWN' and x['execution']=='UNKNOWN' and x['fleet_sentinel']=='ABSENT_OBSERVED'; print('PASS_PINNED_SCOPE_RAW_STATUS_NO_FALSE_DONE',flush=True)
(root/'fleet'/'ESTOP').write_text('corrupt but present'); (root/'fleet'/'ESTOP').chmod(0o444)
x=observe(g,s); assert x['fleet_sentinel']=='PRESENT_OBSERVED' and x['quiescence']=='UNKNOWN' and x['stop_barrier']=='UNKNOWN' and len(x['raw_tasks'])==2; print('PASS_READ_UNDER_STOP_NO_BARRIER_CLAIM',flush=True)
for scope in [('owned','p2','t1'),('other','p1','t1'),('owned','p1','t2')]: assert observe(g,scope)['source']=='UNAVAILABLE'
print('PASS_FOREIGN_SCOPE_3',flush=True)
assert observe(dataclasses.replace(g,source_sha256='0'*64),s)['source']=='UNAVAILABLE'; print('PASS_WRONG_DIGEST',flush=True)
(root/'profile').chmod(0o777); assert observe(g,s)['source']=='UNAVAILABLE'; (root/'profile').chmod(0o755); print('PASS_UNPROTECTED_STOP_PATH',flush=True)
(root/'board.db-wal').write_text('fake'); assert observe(g,s)['source']=='UNAVAILABLE'; (root/'board.db-wal').unlink(); print('PASS_SIDECAR_REFUSED',flush=True)
db.rename(root/'old.db'); assert observe(g,s)['source']=='UNAVAILABLE'; (root/'old.db').rename(db); print('PASS_MISSING_SOURCE_NO_BOOTSTRAP',flush=True)
new=root/'new.db'; new.write_bytes(db.read_bytes()); new.chmod(0o444); new.replace(db); assert observe(g,s)['source']=='UNAVAILABLE'; print('PASS_REPLACEMENT_SAME_BYTES_REFUSED',flush=True)
g=seal(); assert observe(g,s)['source']=='PINNED_CLOSED_DEV'
db.chmod(0o644); with_wal=sqlite3.connect(db); assert with_wal.execute('PRAGMA journal_mode=WAL').fetchone()[0]=='wal'; with_wal.close(); g=seal(); assert observe(g,s)['source']=='UNAVAILABLE'; print('PASS_WAL_HEADER_REFUSED_WITHOUT_IMMUTABLE',flush=True)
print('PASS_SCOPE_M03_PINNED_CLOSED_BOARD_READ_DEV_ONLY',os.getpid(),sqlite3.sqlite_version,flush=True)
