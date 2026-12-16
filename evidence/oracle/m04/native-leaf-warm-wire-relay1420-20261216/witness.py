"""DEV only: add exact pinned Hermes registry.dispatch to prior M04 warm-wire PR106 witness.
New boundary: actual registry leaf, foreign scope and real CAS cleanup. No full package,
worker/cycle, model, real authority, credential, network, Oracle or real project.
Criteria frozen before execution; reuse prior source pins and historical leaf bootstrap."""
import os, pathlib, sys, json, hashlib, re, stat
from unittest.mock import patch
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
'tools/registry.py':'cdb33762d9fdf370ddba65d7f7445e7403ab9d7f',
'tools/arg_validation.py':'d1084f91c1c7c5f24e129d0b8a407d164aa27288',
'tools/__init__.py':'db946d0e2bc62d468804968c074f844b5fa0cbb3',
'hermes_constants.py':'6440f9a8d3b7b474a4adb17c48a1272b184ee1ac',
'hermes_scope.py':'caa32072c026e7e796c3b261ab3a150416821be0',
'tools/context.py':'c2dc13f0a12946b2cdfcc0045548dfb14aafdba4',
'utils/env.py':'5a595dc4f467c67532b225d336df34bfd91ab7af',
'terminal_backends/hosted_scope.py':'96d299f7828a08fb5baaa719e72203a8f0fa85d9'}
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
import utils
from utils.env import env_var_enabled
utils.env_var_enabled=env_var_enabled
from tools import registry as native
REFUSED={'error':'DOCUMENT_READ_REFUSED'}
assert pathlib.Path(native.__file__).resolve()==root/'tools/registry.py'
assert pathlib.Path(sys.modules['tools.context'].__file__).resolve()==root/'tools/context.py'
print('NATIVE_REGISTRY_LEAF_EXACT',blob(pathlib.Path(native.__file__).read_bytes()),flush=True)
from jarvis.core import Store,LeaseScope,Refusal
from jarvis.memory import GitMemory,DocumentGrant,document_page,document_matches
from jarvis.supervisor import Supervisor
from jarvis.hermes_document import TOOL_NAME
from jarvis.m04_controller import guarded_native_document_controller_from_claim
import jarvis.m04_controller,jarvis.core,jarvis.supervisor,jarvis.github_document,jarvis.hermes_document
for module in (jarvis.m04_controller,jarvis.core,jarvis.supervisor,jarvis.github_document,jarvis.hermes_document):
    assert pathlib.Path(module.__file__).resolve().parent==root/'jarvis'
f=GitHubReaderTests('test_exact_membership_and_pagination')
try:
    f.setUp()
    task_bytes=b'alpha\nbeta\n'
    (f.repo/'task.txt').write_bytes(task_bytes)
    manifest={'project':'synthetic-p','tasks':[{'op':'line_count','name':'task.txt','expected':2,'source_sha':hashlib.sha256(task_bytes).hexdigest(),'label':'M04 quarantine wire fixture','priority':1,'capability':'local'}]}
    (f.repo/'jarvis.json').write_text(json.dumps(manifest),encoding='utf-8')
    f.git('add','-A');f.git('commit','-qm','quarantine fixture')
    f.commit=f.git('rev-parse','HEAD').decode().strip()
    assert f.blob==f.git('rev-parse','HEAD:'+f.path).decode().strip()
    grant=DocumentGrant('synthetic-p',f.commit,((f.path,f.blob),));f.grant=grant
    memory=GitMemory(f.root,'synthetic','synthetic-p')
    doc=memory.read_document(grant,f.path)
    cache=f.root/'state-cache';cache.mkdir(mode=0o700)
    store=Store(f.root/'state.sqlite',cache,create=True)
    try:
        supervisor=Supervisor(store,[memory])
        assert supervisor.admit_next()['status']=='ADMITTED'
        claim=supervisor.claim_document_scope(grant,owner='m04-wire-fixture',seconds=30.0)
        lease,scope_cb=claim
        assert type(scope_cb.__self__) is LeaseScope and scope_cb() is True
        assert native.registry.get_entry(TOOL_NAME) is None
        phase={'stop_at':None}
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
                return value
        args={'path':f.path,'commit':grant.commit}
        with patch('jarvis.m04_controller.GhReadOnlyGet',LocalGet):
            with guarded_native_document_controller_from_claim(supervisor,native,repo='fixture/project',grant=grant,claim=claim,gh='/synthetic/not-executed',home='/synthetic/not-used',token='synthetic-only',max_calls=15,wall_seconds=12.0,timeout=1.0) as (tool,running):
                assert tool==TOOL_NAME and running() is True
                scope=native.current_session_tool_scope()
                scope_path=pathlib.Path(scope)
                assert stat.S_IMODE(scope_path.stat().st_mode)==0o700
                entry=native.registry.snapshot_registration(tool,scope=scope)
                assert entry is not None
                page=json.loads(native.registry.dispatch(tool,{**args,'index':0}))
                assert page==document_page(doc,0) and len(f.calls)==7
                print('PASS_COLD_WIRE_PAGE_INDEPENDENT_ORACLE_7_GET',flush=True)
                row=json.loads(native.registry.dispatch(tool,{**args,'find':'BLOCK_LATE'}))
                assert row['search']==document_matches(doc,'BLOCK_LATE',3) and row['model_coverage']=='EXCERPTS_ONLY'
                assert len(f.calls)==9 and f.calls[-2:]==[f.prefix+'ref/heads/main']*2
                print('PASS_WARM_WIRE_FIND_INDEPENDENT_ORACLE_2_GET',flush=True)
                foreign=str(f.root/'foreign-session')
                with native.session_tool_scope(foreign):
                    assert 'error' in json.loads(native.registry.dispatch(tool,{**args,'index':0}))
                    assert json.loads(entry.handler({**args,'index':0}))==REFUSED
                    assert len(f.calls)==9
                assert native.registry.snapshot_registration(tool,scope=scope) is entry
                print('PASS_NATIVE_FOREIGN_SCOPE_ZERO_EXTRA_GET',flush=True)
                phase['stop_at']=len(f.calls)+2
                denied=json.loads(native.registry.dispatch(tool,{**args,'find':'BLOCK_LATE'}))
                assert denied==REFUSED and len(f.calls)==11 and scope_cb() is False and running() is False
                task=store.status()['tasks'][0]
                assert task['status']=='BLOCK' and task['reason']=='STOP_EFFECT_OUTCOME_UNKNOWN' and task['generation']==lease['generation']+1
                assert task['owner'] is None and task['lease_until'] is None
                print('PASS_WIRE_POST_READ_STOP_AND_QUARANTINE',flush=True)
                store.stop('synthetic-p',value=False)
                assert scope_cb() is False and running() is False
                assert json.loads(native.registry.dispatch(tool,{**args,'index':1}))==REFUSED and len(f.calls)==11
                task_after=store.status()['tasks'][0]
                assert task_after==task and not store.status()['receipts']
                print('PASS_RESUME_STALE_WIRE_NO_GET_NO_REQUEUE_NO_RECEIPT',flush=True)
            assert native.registry.snapshot_registration(tool,scope=scope) is None and native.current_session_tool_scope() is None and not scope_path.exists()
            assert native.registry.get_entry(tool) is None
            assert 'error' in json.loads(native.registry.dispatch(tool,{**args,'index':0}))
            assert json.loads(entry.handler({**args,'index':0}))==REFUSED and len(f.calls)==11
            assert len(store.status()['tasks'])==1 and f.git('status','--porcelain')==b''
            print('PASS_ONE_BINDING_CAS_CLEANUP_ESCAPED_HANDLER_REFUSED',flush=True)
        assert counts['blocked']==0
        print('TERMINAL 6/6 CHECKPOINTS; GET=11; subprocess_counts',counts,flush=True)
    finally:
        store.close()
finally:
    f.doCleanups()
