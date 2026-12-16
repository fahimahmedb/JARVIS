"""R07 DEV only: derived grant + corrected cross-thread M03 lease + exact M04 warm wire.
No native registry, real effect, network, Oracle, project or service. One composed fixture."""
import os, pathlib, sys, json, hashlib, re, stat
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
from contextvars import ContextVar, copy_context
from contextlib import contextmanager
from types import SimpleNamespace
import threading
root=pathlib.Path(__file__).resolve().parent
tmp=(root/'tmp').resolve()
assert pathlib.Path(os.environ['TMPDIR']).resolve()==tmp
assert not any(k in os.environ for k in ('GH_TOKEN','GITHUB_TOKEN','OPENAI_API_KEY'))
pins={
'jarvis/__init__.py':'0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51',
'jarvis/core.py':'8d94f837c7c40f39e9478fda6715012883c5c6fe',
'pr106_core.py':'4d34003bc6218bf993a6ebe2a93743733f6a1cf5',
'jarvis/model.py':'7bb5dae15b35432b3efdf552f57cdeb5cb0722b4',
'jarvis/memory.py':'74fe8113f3512d58450d3342d33ed8cdaebd8d56',
'jarvis/github_document.py':'2f217d42895268b0c5db85541fe0c1342349d387',
'jarvis/supervisor.py':'1abc6f00e0433c47b7ce999c20a2a374989b14cb',
'jarvis/hermes_document.py':'c23e7d688a330862a7617a2e52765e6b1a83c19a',
'jarvis/m04_controller.py':'b0c5134c6f6ba021173e894953e874b3056a29ab',
'tests/test_m04_github_reader.py':'2ef949d8ada1b226f8c357cbaad5feada4faac18',
'tests/test_m04_controller.py':'43f6e9932978bd11615ab3aac63110edcd11d27c',
'tests/test_m04_projection_controller.py':'a98b2df4a4f84367f0e97fc4d358eeb48ceea913',
'scope-reader.patch':'a389aeecdaad23733a5ddaa9943ddff1d6a85b2b',
'derived-grant.patch':'f62bcbd7a21a8be9183f8d1cb02586f0baa77017',
'm03_consumer.py':'ddbf40d93cfe56c9cc89a59a81b10682e4604e7c'}
def blob(b): return hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()
print('ENV',os.uname().sysname,sys.version.split()[0],'RUNNER',blob(pathlib.Path(__file__).read_bytes()),flush=True)
for path,pin in pins.items():
    b=(root/path).read_bytes()
    assert blob(b)==pin,(path,blob(b),pin)
    print('PIN',path,pin,len(b),flush=True)
# Only substitute exact PR106 Store.stop into bridge, as already reconstructed by M03.
def stop(s):
    m=re.findall(r'(?m)^    def stop\([\s\S]*?(?=\n    def |\nclass |\n\S|\Z)',s)
    assert len(m)==1
    return m[0]
p=root/'jarvis/core.py'
old=p.read_text()
a=stop(old); b=stop((root/'pr106_core.py').read_text())
assert old.count(a)==1 and "status='PENDING'" in a and "status='BLOCK'" in b
combined=old.replace(a,b)
assert blob(combined.encode())=='c6aae2733e9ed87d83a8399b0289ae9362a8f5b2'
p.write_text(combined)
print('COMBINED_CORE',blob(p.read_bytes()),flush=True)
# Apply the first exact unified-diff file section, with no fuzz or context drift.
def apply_first(source, patch_text):
    lines=patch_text.splitlines(keepends=True)
    assert lines[0].startswith('--- ') and lines[1].startswith('+++ ')
    src=source.splitlines(keepends=True); out=[]; pos=0; i=2
    while i<len(lines) and not lines[i].startswith('--- '):
        h=re.fullmatch(r'@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@.*\n?',lines[i])
        assert h,lines[i]
        start,nold,newstart,nnew=(int(h[1])-1,int(h[2] or 1),int(h[3])-1,int(h[4] or 1))
        assert start>=pos
        out.extend(src[pos:start]); pos=start
        assert len(out)==newstart
        i+=1; co=cn=0
        while i<len(lines) and not lines[i].startswith(('@@ ','--- ')):
            mark,body=lines[i][0],lines[i][1:]
            if mark in (' ','-'):
                assert pos<len(src) and src[pos]==body,(pos,body)
                pos+=1; co+=1
            if mark in (' ','+'):
                out.append(body); cn+=1
            assert mark in (' ','-','+')
            i+=1
        assert (co,cn)==(nold,nnew)
    out.extend(src[pos:])
    return ''.join(out)
p=root/'jarvis/core.py'
p.write_text(apply_first(p.read_text(),(root/'scope-reader.patch').read_text()))
assert blob(p.read_bytes())=='d15f2904097cacf778d1f7acc77739e145cb089e'
p=root/'jarvis/supervisor.py'
p.write_text(apply_first(p.read_text(),(root/'derived-grant.patch').read_text()))
assert blob(p.read_bytes())=='463a3c73d102f26c35d958deac1e64f4b396d72e'
print('CORRECTED_CORE_AND_SUPERVISOR',blob((root/'jarvis/core.py').read_bytes()),blob(p.read_bytes()),flush=True)
# Reuse only the two exact M03 registry fixture classes, not the producer tests.
ref=(root/'m03_consumer.py').read_text()
a=ref.index('class RegistryFixture:'); b=ref.index('class ProducerContract')
exec(compile(ref[a:b],'<pinned-m03-registry-fixture>','exec'),globals())

sys.path[:0]=[str(root),str(root/'tests')]
counts={'fixture_git':0,'memory_git':0,'blocked':0}
def in_tmp(p):
    return p is not None and pathlib.Path(os.fsdecode(p)).resolve().is_relative_to(tmp)
def gate(event,args):
    if event=='subprocess.Popen':
        exe,argv,cwd,env=args
        if os.fsdecode(exe)=='git' and env and 'GH_TOKEN' not in env and 'GITHUB_TOKEN' not in env and env.get('GIT_CONFIG_GLOBAL')=='/dev/null':
            if in_tmp(cwd) and argv[:9]==['git','-c','protocol.allow=never','-c','core.hooksPath=/dev/null','-c','user.name=Fixture','-c','user.email=fixture@local.invalid'] and len(argv)>9 and argv[9] in {'init','add','commit','rev-parse','ls-tree','cat-file','status'}:
                counts['fixture_git']+=1
                return
            if cwd is None and argv[:6]==['git','--no-replace-objects','-c','protocol.allow=never','-c','core.hooksPath=/dev/null'] and len(argv)>7 and argv[6].startswith('--git-dir=') and in_tmp(argv[6][10:]) and argv[7] in {'rev-parse','ls-tree','cat-file'}:
                counts['memory_git']+=1
                return
        counts['blocked']+=1
        raise RuntimeError('LOCAL_ONLY_OPERATION_REFUSED')
    if event.startswith('socket.') or event in ('os.system','os.posix_spawn','os.exec'):
        counts['blocked']+=1
        raise RuntimeError('LOCAL_ONLY_OPERATION_REFUSED')
sys.addaudithook(gate)
from test_m04_github_reader import GitHubReaderTests
from test_m04_projection_controller import REFUSED
from jarvis.core import Store,LeaseScope,Refusal
from jarvis.memory import GitMemory,DocumentGrant,document_page,document_matches
from jarvis.supervisor import Supervisor
from jarvis.hermes_document import TOOL_NAME
from jarvis.m04_controller import guarded_native_document_controller_from_claim
import sqlite3
assert sqlite3.threadsafety==3
print('SQLITE',sqlite3.sqlite_version,sqlite3.threadsafety,flush=True)
f=GitHubReaderTests('test_exact_membership_and_pagination')
try:
    f.setUp()
    nested=f.path
    f.path='evidence.txt'
    (f.repo/f.path).write_bytes(f.raw)
    manifest={'project':'synthetic-p','tasks':[{'op':'line_count','name':f.path,'expected':len(f.raw.splitlines()),'source_sha':hashlib.sha256(f.raw).hexdigest(),'label':'R07 derived warm fixture','priority':1,'capability':'local'}]}
    (f.repo/'jarvis.json').write_text(json.dumps(manifest),encoding='utf-8')
    f.git('add','-A');f.git('commit','-qm','derived worker fixture')
    f.commit=f.git('rev-parse','HEAD').decode().strip()
    f.blob=f.git('rev-parse','HEAD:'+f.path).decode().strip()
    assert f.blob==f.git('rev-parse','HEAD:'+nested).decode().strip()
    memory=GitMemory(f.root,'synthetic','synthetic-p')
    cache=f.root/'state-cache';cache.mkdir(mode=0o700)
    store=Store(f.root/'state.sqlite',cache,create=True)
    try:
        supervisor=Supervisor(store,[memory])
        assert supervisor.admit_next()['status']=='ADMITTED'
        lease=store.claim('r07-fixture',seconds=60.0)
        events=store.status()['event_count']
        with patch.object(store,'claim',side_effect=AssertionError('second claim')):
            grant,claim=supervisor.document_scope_for_lease(lease)
            assert claim[0] is lease and store.status()['event_count']==events
            assert grant==DocumentGrant('synthetic-p',f.commit,((f.path,f.blob),))
            scope_cb=claim[1]
            assert type(scope_cb.__self__) is LeaseScope and scope_cb() is True
            doc=memory.read_document(grant,f.path)
            native=NativeFixture()
            phase={'stop_at':None}
            started=threading.Event(); release=threading.Event()
            owner_thread=threading.get_ident(); worker_threads=[]
            class LocalGet:
                def __init__(self,repo,gh,home,token,*,max_calls,wall_seconds,timeout,is_running):
                    assert repo=='fixture/project' and token=='synthetic-only' and max_calls==15
                    self.running=is_running
                def __call__(self,endpoint):
                    assert self.running() is True and len(f.calls)<15
                    worker_threads.append(threading.get_ident())
                    value=f.get(endpoint)
                    if len(f.calls)==phase['stop_at']:
                        assert endpoint==f.prefix+'ref/heads/main'
                        started.set()
                        if not release.wait(5): raise RuntimeError('fixture release timeout')
                    return value
            args={'path':f.path,'commit':grant.commit}
            with ThreadPoolExecutor(max_workers=1) as pool:
                def worker(handler,req):
                    return pool.submit(copy_context().run,handler,req)
                with patch('jarvis.m04_controller.GhReadOnlyGet',LocalGet):
                    with guarded_native_document_controller_from_claim(supervisor,native,repo='fixture/project',grant=grant,claim=claim,gh='/synthetic/not-executed',home='/synthetic/not-used',token='synthetic-only',max_calls=15,wall_seconds=12.0,timeout=1.0) as (tool,running):
                        assert tool==TOOL_NAME and running() is True
                        scope=native.current_session_tool_scope()
                        scope_path=pathlib.Path(scope)
                        assert stat.S_IMODE(scope_path.stat().st_mode)==0o700
                        entry=native.registry.snapshot_registration(tool,scope=scope)
                        assert entry is not None
                        assert json.loads(pool.submit(entry.handler,{**args,'index':0}).result(5))==REFUSED
                        assert json.loads(worker(entry.handler,{'path':nested,'commit':grant.commit,'index':0}).result(5))==REFUSED
                        assert not f.calls and running() and store.status()['event_count']==events
                        print('PASS_DERIVED_ONE_LEASE_WRONG_PATH_SAME_BLOB_AND_ABSENT_SCOPE_REFUSED',flush=True)
                        page=json.loads(worker(entry.handler,{**args,'index':0}).result(5))
                        assert page==document_page(doc,0) and len(f.calls)==5
                        assert worker_threads and all(t!=owner_thread for t in worker_threads)
                        print('PASS_COLD_WORKER_PAGE_INDEPENDENT_ORACLE_5_GET',flush=True)
                        row=json.loads(worker(entry.handler,{**args,'find':'BLOCK_LATE'}).result(5))
                        assert row['search']==document_matches(doc,'BLOCK_LATE',3) and row['model_coverage']=='EXCERPTS_ONLY'
                        assert len(f.calls)==7 and f.calls[-2:]==[f.prefix+'ref/heads/main']*2
                        print('PASS_WARM_WORKER_FIND_INDEPENDENT_ORACLE_2_GET',flush=True)
                        phase['stop_at']=len(f.calls)+2
                        future=worker(entry.handler,{**args,'find':'BLOCK_LATE'})
                        try:
                            assert started.wait(5),'worker did not reach second warm HEAD'
                            store.stop('synthetic-p',value=True)
                        finally:
                            release.set()
                        denied=json.loads(future.result(5))
                        assert denied==REFUSED and len(f.calls)==9 and scope_cb() is False and running() is False
                        task=store.status()['tasks'][0]
                        assert task['status']=='BLOCK' and task['reason']=='STOP_EFFECT_OUTCOME_UNKNOWN' and task['generation']==lease['generation']+1
                        assert task['owner'] is None and task['lease_until'] is None
                        print('PASS_OWNER_STOP_DURING_WORKER_WARM_HEAD_WIRE_REFUSED_QUARANTINE',flush=True)
                        store.stop('synthetic-p',value=False)
                        assert not scope_cb() and not running()
                        assert json.loads(worker(entry.handler,{**args,'index':1}).result(5))==REFUSED and len(f.calls)==9
                        assert store.status()['tasks'][0]==task and not store.status()['receipts']
                        assert store.db.execute("SELECT count(*) FROM events WHERE kind='LEASED'").fetchone()[0]==1
                        escaped=copy_context()
                        print('PASS_RESUME_NO_GET_NO_REQUEUE_NO_RECEIPT_ONE_CLAIM',flush=True)
                    assert not native.registry.entries and native.current_session_tool_scope() is None and not scope_path.exists()
                    assert json.loads(pool.submit(escaped.run,entry.handler,{**args,'index':0}).result(5))==REFUSED and len(f.calls)==9
                    assert f.git('status','--porcelain')==b''
                    print('PASS_ONE_BINDING_CAS_CLEANUP_ESCAPED_WORKER_REFUSED',flush=True)
            assert counts['blocked']==0
            print('RESULT 6/6 CHECKPOINTS; ONE_SCENARIO; GET=9; SUBPROCESS_COUNTS',counts,flush=True)
    finally:
        store.close()
finally:
    f.doCleanups()
assert not f.root.exists()
print('FIXTURE_CLEANED',flush=True)
