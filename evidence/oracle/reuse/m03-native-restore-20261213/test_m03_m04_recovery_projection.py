"""M03/M04/M06 DEV composition; no gateway, model, credential or replay.
Uses exact M04 projection fragments, the tested M03 guard and archived R4 evidence.
The DB schema, owner admission and controller callbacks remain synthetic.
"""
import ast, hashlib, importlib.util, json, os, re, sqlite3, subprocess, sys, tempfile, time
from dataclasses import dataclass
from pathlib import Path

ROOT=Path(__file__).resolve().parent
PINS={
    'native_bound_read_guard_dev.py':'dcb5cbb8c14e9fc46575f807b2c36342c4a3822c',
    'native-bound-fragments.json':'9f082d2845d3af6cf4160816cea896deba026026',
    'm04-projection-fragments.json':'a0556478a4856b75ddb880babb4c30adff028d20',
    'm06-r4-source.log':'36589a155aed89d885960ecb3646012dcd2fc57d',
}

def gitblob(b):return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()

def main():
    for path,sha in PINS.items():assert gitblob((ROOT/path).read_bytes())==sha,path
    print('PASS_INPUT_PINS',len(PINS),flush=True)
    spec=importlib.util.spec_from_file_location('m03_guard',ROOT/'native_bound_read_guard_dev.py')
    m03=importlib.util.module_from_spec(spec);sys.modules[spec.name]=m03;spec.loader.exec_module(m03)
    native=m03.load_native(ROOT/'native-bound-fragments.json')
    fp=native['_process_fingerprint']
    m04=dict(globals())
    for name,code in json.loads((ROOT/'m04-projection-fragments.json').read_bytes()).items():
        exec(compile(code,name,'exec'),m04)
    Refusal=m04['Refusal']; project=m04['document_result']
    evidence=(ROOT/'m06-r4-source.log').read_text()
    prefix='R4_POST_SNAPSHOT historical_restore_refuses_resume '
    r4=ast.literal_eval(next(l[len(prefix):] for l in evidence.splitlines() if l.startswith(prefix)))
    assert r4['verdict']=='BLOCK' and r4['resume_authorized'] is False
    assert 'DISPATCHER_INVOKED=FALSE RESUME_AUTHORIZED=FALSE' in evidence
    raw=('alpha beta\n'+'other text\n'*1700+'alpha gamma\n').encode()
    oid=gitblob(raw); commit='a'*40; path='fixture.txt'
    grant=m04['DocumentGrant']('fixture',commit,((path,oid),))
    doc=m04['pinned_document_from_bytes'](grant,path,oid,raw)
    args={'path':path,'commit':commit,'find_many':['alpha','beta','gamma']}
    child=subprocess.Popen([sys.executable,'-I','-B','-c','import time;time.sleep(30)'],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        with tempfile.TemporaryDirectory(prefix='m03-m04-projection-') as tmp:
            db=Path(tmp)/'board.db'; owner_db=str(Path(tmp)/'owner.db')
            with sqlite3.connect(db) as c:
                c.executescript('''CREATE TABLE tasks(id TEXT PRIMARY KEY,status TEXT,worker_pid INTEGER,current_run_id INTEGER,claim_lock TEXT,claim_expires INTEGER);
                CREATE TABLE task_runs(id INTEGER PRIMARY KEY,task_id TEXT,status TEXT,claim_lock TEXT,claim_expires INTEGER,worker_pid INTEGER,ended_at INTEGER);
                CREATE TABLE task_events(id INTEGER PRIMARY KEY,task_id TEXT,run_id INTEGER,kind TEXT,payload TEXT);''')
            s=db.stat();birth=fp(child.pid);assert birth
            a=m03.BoundAuthority('fixture',str(db),s.st_dev,s.st_ino,'task',1,'claim',child.pid,birth,owner_db,'session',os.getpid(),123.0)
            flags={'stop_clear':True,'fresh_admission':True,'comparison':None,'receipt':True}
            count={'read':0,'projection':0}
            def guard():
                return m03.strict_bound_read(a,fingerprint=fp,stop_clear=lambda:flags['stop_clear'],
                    # No archived comparison, including CLEAR_COMPARISON_ONLY, grants fresh admission.
                    reconciled=lambda:flags['fresh_admission'] is True and flags['comparison'] is None,
                    owner_receipt_matches=lambda _:flags['receipt'])
            def change(sql,args=()):
                with sqlite3.connect(db) as c:c.execute(sql,args)
            def reset():
                flags.update(stop_clear=True,fresh_admission=True,comparison=None,receipt=True)
                count.update(read=0,projection=0)
                expires=int(time.time())+120
                with sqlite3.connect(db) as c:
                    for table in ('task_events','task_runs','tasks'):c.execute('DELETE FROM '+table)
                    c.execute('INSERT INTO tasks VALUES (?,?,?,?,?,?)',('task','running',os.getpid(),1,a.claim_lock,expires))
                    c.execute('INSERT INTO task_runs VALUES (?,?,?,?,?,?,?)',(1,'task','running',a.claim_lock,expires,os.getpid(),None))
                    for kind,payload in [('worker_bound',dict(pid=child.pid,claim_lock=a.claim_lock,started_at=birth)),
                        ('owner_admitted',dict(db=owner_db,session_id=a.session_id,request_id='kanban:["fixture","task",1]',pid=a.owner_pid,birth=a.owner_birth))]:
                        c.execute('INSERT INTO task_events(task_id,run_id,kind,payload) VALUES (?,?,?,?)',('task',1,kind,json.dumps(payload)))
            def reader(g,p):
                assert g==grant and p==path
                count['read']+=1
                return doc
            def result(reader=reader):return project(grant,args,reader,guard)
            def refuse(label,reader=reader,reads=0):
                try:result(reader)
                except Refusal as e:assert str(e)=='DOCUMENT_REVOKED',str(e)
                else:raise AssertionError(label+' returned a projection')
                assert count['read']==reads,label
                print('PASS_NO_PROJECTION',label,'reader_calls',reads,flush=True)
            reset();out=result();assert count['read']==1 and out['controller_coverage']=='COMPLETE_VERIFIED' and out['model_coverage']=='EXCERPTS_ONLY'
            assert out['source_blob']==oid and out['source_bytes']==len(raw) and out['segment_count']==len(doc.segments)>1
            assert [x['matching_lines'] for x in out['searches']]==[2,1,1]
            print('PASS_M04_NOMINAL_PINNED_PROJECTION',len(raw),'bytes',len(doc.segments),'segments',flush=True)
            reset();change("UPDATE tasks SET status='blocked'");refuse('revoked_before_read')
            reset();change("UPDATE task_runs SET claim_lock='different'");refuse('divergent_run_claim')
            reset();flags.update(fresh_admission=False,comparison=r4);refuse('M06_R4_ARCHIVED_BLOCK')
            reset();flags.update(fresh_admission=False,comparison={'verdict':'CLEAR_COMPARISON_ONLY','resume_authorized':False});refuse('CLEAR_IS_NOT_ADMISSION')
            reset();flags['receipt']=None;refuse('owner_receipt_unknown')
            reset();flags['stop_clear']=None;refuse('STOP_unknown')
            reset()
            def revoked_reader(g,p):
                out=reader(g,p);change("UPDATE tasks SET status='blocked'");return out
            refuse('revoked_during_read',revoked_reader,1)
            reset()
            def stop_reader(g,p):
                out=reader(g,p);flags['stop_clear']=False;return out
            refuse('STOP_during_read',stop_reader,1)
            reset();orig=m04['document_matches']
            def revoke_after_first(*a,**kw):
                out=orig(*a,**kw);count['projection']+=1
                if count['projection']==1:change('UPDATE task_runs SET claim_expires=0')
                return out
            m04['document_matches']=revoke_after_first
            try:refuse('expired_between_find_many',reads=1);assert count['projection']==1
            finally:m04['document_matches']=orig
            reset();before=db.read_bytes();assert result()['source_blob']==oid and db.read_bytes()==before
            print('PASS_DB_UNCHANGED_ON_NOMINAL_READ',flush=True)
            reset();child.terminate();child.wait(timeout=5);refuse('worker_exit_before_read')
        assert not Path(tmp).exists()
    finally:
        if child.poll() is None:child.terminate();child.wait(timeout=5)
    print('PASS_SCOPE_M03_M04_M06_READ_GUARD_PROJECTION_DEV_FIXTURE_ONLY',flush=True)

if __name__=='__main__':main()
