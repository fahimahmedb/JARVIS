import os,pathlib,sys,json,hashlib,stat
from contextlib import contextmanager
from unittest.mock import patch
root=pathlib.Path(__file__).resolve().parent
tmp=(root/'tmp').resolve()
sys.path[:0]=[str(root),str(root/'tests')]
assert not any(k in os.environ for k in ('GH_TOKEN','GITHUB_TOKEN','OPENAI_API_KEY'))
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
        raise RuntimeError('LOCAL_LEASE_CACHE_EXTERNAL_OPERATION_REFUSED')
    if event.startswith('socket.') or event in ('os.system','os.posix_spawn','os.exec'):
        counts['blocked']+=1
        raise RuntimeError('LOCAL_LEASE_CACHE_EXTERNAL_OPERATION_REFUSED')
sys.addaudithook(gate)
from test_m04_github_reader import GitHubReaderTests
from jarvis.core import Store,LeaseScope,Refusal
from jarvis.memory import GitMemory,DocumentGrant
from jarvis.supervisor import Supervisor
from jarvis.hermes_document import TOOL_NAME
from jarvis.m04_controller import guarded_native_document_controller_from_claim
import jarvis.m04_controller,jarvis.core,jarvis.supervisor,jarvis.github_document
for module in (jarvis.m04_controller,jarvis.core,jarvis.supervisor,jarvis.github_document):
    assert pathlib.Path(module.__file__).resolve().parent==root/'jarvis'
def refusal(fn):
    try:
        fn()
    except Refusal as e:
        assert str(e)=='DOCUMENT_REVOKED',str(e)
    else:
        raise AssertionError('projection unexpectedly published')
def main():
    f=GitHubReaderTests('test_exact_membership_and_pagination')
    try:
        f.setUp()
        task_bytes=b'alpha\nbeta\n'
        (f.repo/'task.txt').write_bytes(task_bytes)
        manifest={'project':'synthetic-p','tasks':[{'op':'line_count','name':'task.txt','expected':2,'source_sha':hashlib.sha256(task_bytes).hexdigest(),'label':'M04 lease/cache fixture','priority':1,'capability':'local'}]}
        (f.repo/'jarvis.json').write_text(json.dumps(manifest),encoding='utf-8')
        f.git('add','-A');f.git('commit','-qm','lease fixture')
        f.commit=f.git('rev-parse','HEAD').decode().strip()
        assert f.blob==f.git('rev-parse','HEAD:'+f.path).decode().strip()
        grant=DocumentGrant('synthetic-p',f.commit,((f.path,f.blob),))
        f.grant=grant
        memory=GitMemory(f.root,'synthetic','synthetic-p')
        cache=f.root/'state-cache';cache.mkdir(mode=0o700)
        store=Store(f.root/'state.sqlite',cache,create=True)
        try:
            supervisor=Supervisor(store,[memory])
            assert supervisor.admit_next()['status']=='ADMITTED'
            claim=supervisor.claim_document_scope(grant,owner='m04-cache-fixture',seconds=30.0)
            lease,scope_cb=claim
            assert type(scope_cb.__self__) is LeaseScope and scope_cb() is True
            captured={};phase={'stop_at':None};binder_count=[0]
            class LocalGet:
                def __init__(self,repo,gh,home,token,*,max_calls,wall_seconds,timeout,is_running):
                    assert repo=='fixture/project' and token=='synthetic-only' and max_calls==15
                    self.running=is_running
                def __call__(self,endpoint):
                    assert self.running() is True and len(f.calls)<15
                    value=f.get(endpoint)
                    if len(f.calls)==phase['stop_at']:
                        assert endpoint==f.prefix+'ref/heads/main'
                        store.stop('synthetic-p',value=True)
                    # Deliberately return the last valid response even after the
                    # synthetic STOP, so controller post-read guard is tested.
                    return value
            @contextmanager
            def binder(native,*,scope,grant,result_reader,is_running):
                binder_count[0]+=1
                scope_path=pathlib.Path(scope)
                assert stat.S_IMODE(scope_path.stat().st_mode)==0o700
                captured.update(scope=scope_path,read=result_reader,running=is_running)
                yield TOOL_NAME
            args={'path':f.path,'commit':grant.commit}
            with patch('jarvis.m04_controller.GhReadOnlyGet',LocalGet),patch('jarvis.m04_controller.bind_document_tool',binder):
                with guarded_native_document_controller_from_claim(supervisor,object(),repo='fixture/project',grant=grant,claim=claim,gh='/synthetic/not-executed',home='/synthetic/not-used',token='synthetic-only',max_calls=15,wall_seconds=12.0,timeout=1.0) as (tool,running):
                    assert tool==TOOL_NAME and running() is True
                    page=captured['read'](grant,{**args,'index':0})
                    assert page['text'].encode()==f.raw[:page['end']] and page['source_blob']==f.blob
                    assert len(f.calls)==7
                    print('PASS_COLD_PAGE_EXACT_7_GET',flush=True)
                    before=len(f.calls)
                    row=captured['read'](grant,{**args,'find':'BLOCK_LATE'})
                    assert row['search']['matching_lines']==1 and row['model_coverage']=='EXCERPTS_ONLY'
                    assert f.calls[before:]==[f.prefix+'ref/heads/main']*2
                    print('PASS_WARM_FIND_2_GET_WITH_REAL_LEASE',flush=True)
                    phase['stop_at']=len(f.calls)+2
                    refusal(lambda:captured['read'](grant,{**args,'find':'BLOCK_LATE'}))
                    assert len(f.calls)==11 and scope_cb() is False and running() is False
                    print('PASS_STOP_DURING_SECOND_WARM_HEAD_NO_PROJECTION',flush=True)
                    store.stop('synthetic-p',value=False)
                    assert scope_cb() is False and running() is False
                    refusal(lambda:captured['read'](grant,{**args,'index':1}))
                    assert len(f.calls)==11
                    print('PASS_RESUME_STALE_LEASE_ZERO_EXTRA_GET',flush=True)
                assert binder_count==[1] and not captured['scope'].exists()
                refusal(lambda:captured['read'](grant,{**args,'index':0}))
                assert len(f.calls)==11
            task=store.status()['tasks'][0]
            assert task['generation']==lease['generation']+1 and task['status']=='PENDING'
            assert len(store.status()['tasks'])==1 and f.git('status','--porcelain')==b''
            print('PASS_ONE_BINDING_OLD_LEASE_CLOSED_GENERATION_ADVANCED_CLEANUP',flush=True)
            print('TERMINAL 5/5 PASS; GET=11; subprocess_counts',counts,flush=True)
            assert counts['blocked']==0
        finally:
            store.close()
    finally:
        f.doCleanups()
print('ENV',os.uname().sysname,os.uname().release,os.uname().machine,sys.version,flush=True)
main()
