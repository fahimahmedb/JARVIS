"""M04 DEV: exact restore/binding excerpts, synthetic grants and explicit doubles only.
Args: pinned agent/tool_snapshot.py and jarvis/hermes_document.py (or exact extracted functions).
No actual Hermes runtime, model, GitHub transport, credentials or project data.
"""
import ast, contextlib, contextvars, copy, hashlib, os, sys, threading, types
from pathlib import Path
from dataclasses import dataclass

print('PRIMARY_M04_GRANT_PIN', os.getpid(), sys.version.split()[0], flush=True)
assert len(sys.argv)==3

def load(path, spec):
    src=Path(path).read_text(encoding='utf-8'); lines=src.splitlines(keepends=True)
    out={}
    for name,length,expected in spec:
        node=next(n for n in ast.parse(src).body if isinstance(n,ast.FunctionDef) and n.name==name)
        start=min([node.lineno]+[x.lineno for x in node.decorator_list]);raw=''.join(lines[start-1:node.end_lineno]).rstrip()+'\n'
        data=raw.encode();fnv=2166136261
        for b in data:fnv=((fnv^b)*16777619)&0xffffffff
        assert (len(data),fnv)==(length,expected), (name,len(data),hex(fnv))
        print('PIN',name,len(data),hex(fnv),hashlib.sha256(data).hexdigest(),flush=True)
        out[name]=raw
    return out

snapshot=load(sys.argv[1],[('_pinned_tool_defs',1128,0x51e840),('restore_agent_tool_prefix',3399,0x787007b9)])
document=load(sys.argv[2],[('_request',998,0x63e4ec49),('bind_document_tool',4208,0x84cabf7d)])
NS=types.SimpleNamespace
class Refusal(Exception):pass
@dataclass(frozen=True)
class DocumentGrant:
    commit: str
    sources: tuple

scope_var=contextvars.ContextVar('fixture_scope',default=None)
@contextlib.contextmanager
def scoped(scope):
    token=scope_var.set(scope)
    try:yield
    finally:scope_var.reset(token)

class Registry:
    def __init__(self):self.slots={}
    def current_scope_key(self):return '/tmp/m04-fixture-profile'
    def get_entry(self,name,scope=None):return self.slots.get((scope or scope_var.get(),name))
    def snapshot_registration(self,name,scope=None):return self.slots.get((scope,name))
    def get_all_entries(self):return [e for (s,n),e in self.slots.items() if s==scope_var.get()]
    def get_tool_names_for_toolset(self,toolset):return [e.name for e in self.get_all_entries() if e.toolset==toolset]
    def register(self,**kw):self.slots[(kw['scope'],kw['name'])]=NS(**kw)
    def deregister(self,name,scope=None):del self.slots[(scope,name)]

registry=Registry();native=NS(registry=registry,session_tool_scope=scoped,current_session_tool_scope=scope_var.get)
for name,attrs in [('tools',{}),('tools.registry',{'registry':registry}),('tools.delegate_task_tool',{'adopt_session_delegation_mode':lambda a:None})]:
    mod=types.ModuleType(name);mod.__dict__.update(attrs);sys.modules[name]=mod

# Exact functions under explicit doubles: no dynamic tools, device params, carried tools,
# persisted side effects, native registry or actual projection authentication in this witness.
def no_carried(*args):raise AssertionError('unexpected carried-tool branch')
def no_dropped(merged,dropped,fresh):assert not dropped;return merged
def no_gated(merged,carried):assert not carried;return merged
ns=dict(contextmanager=contextlib.contextmanager,Path=Path,DocumentGrant=DocumentGrant,Refusal=Refusal,
        TOOL_NAME='jarvis_document_page',TOOLSET='jarvis_m04_document',MAX_DOCUMENT_SEGMENTS=128,
        valid_document_query=lambda q:isinstance(q,str) and bool(q),_error=lambda:'REFUSED',
        _checked_projection=lambda g,args,row:row,
        _def_name=lambda d:(d.get('function') or {}).get('name',''),_agent_tool_defs=lambda a:list(a.tools),
        tool_pin_version=lambda:'fixture-same-version',_config_permitted_names=no_carried,
        _pin_restore_held=lambda a,r:(False,frozenset()),_drop_gated_carried_tools=no_gated,
        _reinject_authorized_dynamic_tools=lambda *a:None,_drop_session_tools=lambda a,d,n:(d,n),
        _refresh_name_dependent_defs=no_dropped,apply_device_parameter=lambda a,d:d,
        _agent_tools_lock=threading.Lock(),persist_agent_tool_names=lambda a:None)
for name,raw in {**snapshot,**document}.items():exec(compile(raw,'<'+name+'>','exec'),ns)
bind=ns['bind_document_tool'];restore=ns['restore_agent_tool_prefix'];tool='jarvis_document_page'
a=DocumentGrant('a'*40,(('synthetic-old.md','1'*40),));b=DocumentGrant('b'*40,(('synthetic-new.md','2'*40),))
old_args={'path':'synthetic-old.md','commit':a.commit,'index':0};new_args={'path':'synthetic-new.md','commit':b.commit,'index':0}
calls=[]
def reader(g,args):calls.append((g,args.copy()));return 'FIXTURE_READER_REACHED'
def definition():return {'type':'function','function':copy.deepcopy(registry.get_entry(tool).schema)}
def agent(defn):return NS(tools=[copy.deepcopy(defn)],valid_tool_names={tool})
def enums(agent):
    p=agent.tools[0]['function']['parameters']['properties'];return p['path']['enum'],p['commit']['enum']
with bind(native,scope='/tmp/m04-fixture-a',grant=a,is_running=lambda:True,result_reader=reader):
    old_def=definition();old_handler=registry.get_entry(tool).handler
assert not registry.slots
with bind(native,scope='/tmp/m04-fixture-b',grant=b,is_running=lambda:True,result_reader=reader):
    new_def=definition();new_handler=registry.get_entry(tool).handler
    current=agent(new_def);saved={'version':'fixture-same-version','tools':[old_def]}
    assert restore(current,saved) is True and enums(current)==(['synthetic-old.md'],[a.commit])
    print('OBSERVED_SAME_CODE_PIN_RESTORES_OLD_PATH_AND_COMMIT_ENUM',flush=True)
    assert new_handler(old_args)=='REFUSED' and not calls
    print('PASS_CURRENT_GRANT_REFUSES_OLD_ENUM_BEFORE_READER',flush=True)
    assert old_handler(old_args)=='REFUSED' and not calls
    print('PASS_OLD_BINDING_CLOSED_BEFORE_READER',flush=True)
    fresh=agent(new_def);assert restore(fresh,None) is False and enums(fresh)==(['synthetic-new.md'],[b.commit])
    print('PASS_FRESH_NO_PIN_CURRENT_ENUM',flush=True)
    changed=agent(new_def);assert restore(changed,{'version':'old-version','tools':[old_def]}) is False and enums(changed)==(['synthetic-new.md'],[b.commit])
    print('PASS_DIFFERENT_CODE_PIN_USES_FRESH_ENUM',flush=True)
    assert new_handler(new_args)=='FIXTURE_READER_REACHED' and calls==[(b,new_args)]
    print('PASS_CURRENT_ARGS_REACH_READER_DOUBLE_ONCE',flush=True)
assert not registry.slots and new_handler(new_args)=='REFUSED' and len(calls)==1
print('PASS_SCOPE_CLEANUP_NO_FURTHER_READER',flush=True)
print('PASS_SCOPE_M04_GRANT_PIN_SCHEMA_RESTORE_EXCERPTS_DOUBLES_ONLY',flush=True)
