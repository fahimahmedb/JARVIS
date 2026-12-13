"""M04 DEV candidate: actual JARVIS handler with fixture registry, not native Hermes runtime."""
import contextlib, contextvars, dataclasses, hashlib, json, runpy, sys, tempfile, time, types
from pathlib import Path

root=Path(__file__).resolve().parent
# Reuse exact tested source slices and local fixture, without rerunning the earlier campaign.
loader=(root/'run_slices.py').read_text(); prefix=loader.split("runpy.run_path(str(root/'batch_witness.py')",1)[0]
exec(compile(prefix,'slice-loader','exec'),{'__file__':str(root/'run_slices.py')})
from jarvis.core import Refusal
from jarvis.github_document import GitHubDocumentReader
from jarvis.memory import TextSegment
fixture_module=runpy.run_path(str(root/'batch_witness.py'),run_name='m04_batch_fixture')
fixture,Transport,QUERIES,PATHS,oracle,require=[fixture_module[x] for x in ('fixture','Transport','QUERIES','PATHS','oracle','require')]

def git_blob(data):return hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()
def load(name,filename,pin):
    p=root/filename;data=p.read_bytes();require(git_blob(data)==pin,'source mismatch');print('SOURCE_BLOB',name,pin,flush=True)
    m=types.ModuleType('jarvis.'+name);sys.modules[m.__name__]=m;exec(compile(data,filename,'exec'),m.__dict__);return m

# Fixture registry implements only the tested interface. No claim about Hermes runtime/OS admission.
class FixtureNative:
    def __init__(self):self.current=contextvars.ContextVar('fixture_scope',default=None);self.entries={};self.registry=self
    @contextlib.contextmanager
    def session_tool_scope(self,scope):
        token=self.current.set(scope)
        try:yield
        finally:self.current.reset(token)
    def current_session_tool_scope(self):return self.current.get()
    def current_scope_key(self):return 'fixture-profile'
    def get_entry(self,name,scope=None):return self.entries.get((scope or self.current.get(),name))
    def snapshot_registration(self,name,scope=None):return self.get_entry(name,scope)
    def get_tool_names_for_toolset(self,toolset):return [n for (s,n),e in self.entries.items() if s==self.current.get() and e.toolset==toolset]
    def register(self,**kw):
        key=(kw['scope'],kw['name']);require(key not in self.entries and kw['override'] is False,'collision');self.entries[key]=types.SimpleNamespace(**kw)
    def deregister(self,name,scope=None):del self.entries[(scope,name)]
    def dispatch(self,name,args):
        e=self.get_entry(name);return e.handler(args) if e else '{"error":"FIXTURE_NO_SCOPE"}'

def call(native,module,args):return json.loads(native.dispatch(module.TOOL_NAME,args))
def evidence(s):return {(r['path'],hit['query']):hit for r in s for hit in (r['searches'] if 'searches' in r else [r['search']])}
def execute(module,transport,g,scope,batched):
    native=FixtureNative();reader=GitHubDocumentReader('fixture/M04','fixture',transport);reports=[];wire=0
    start=time.perf_counter()
    with module.bind_document_tool(native,scope=scope,grant=g,reader=reader.read_document,is_running=lambda:True):
        schema=native.get_entry(module.TOOL_NAME).schema;require(schema['parameters']['additionalProperties'] is False,'schema open')
        require(len(native.entries)==1,'extra tool')
        for q in ([None] if batched else QUERIES):
            require(reader.head()==g.commit,'pre-head')
            for path in PATHS:
                args={'path':path,'commit':g.commit,**({'find_many':list(QUERIES)} if batched else {'find':q})}
                result=native.dispatch(module.TOOL_NAME,args);row=json.loads(result)
                require('error' not in row,'call refused');require(row['model_coverage']=='EXCERPTS_ONLY' and row['controller_coverage']=='COMPLETE_VERIFIED','coverage')
                require('text' not in row and 'pages' not in row,'raw document leaked');reports.append(row);wire+=len(result.encode())
            require(reader.head()==g.commit,'post-head')
    require(not native.entries,'registration leaked')
    return reports,wire,time.perf_counter()-start

def main():
    old=load('hermes_original','hermes_document.original.py','7dddf3bc972362b61eca2ad3079cb24056845f6f')
    new=load('hermes_candidate','hermes_document.candidate.py','3aa897a2f583df80da97dd869a8936d33bde5dd2')
    with tempfile.TemporaryDirectory(prefix='m04-native-batch-fixture-') as d:
        raw,objects,g=fixture(Path(d));scope=str(Path(d)/'session');t1=Transport(objects,cap=1000);t2=Transport(objects)
        a,abytes,at=execute(old,t1,g,scope,False);b,bbytes,bt=execute(new,t2,g,scope,True)
        require(evidence(a)==evidence(b),'changed evidence');oracle(raw,evidence(b))
        print('PASS_28_SEARCH_EQUIVALENCE_NATIVE_HANDLER_FIXTURE_REGISTRY')
        print('ORIGINAL',len(a),t1.calls,abytes,f'{at:.6f}')
        print('CANDIDATE',len(b),t2.calls,bbytes,f'{bt:.6f}')
        require(t1.calls>128>=t2.calls,'budget no benefit')
        t=Transport(objects);r=GitHubDocumentReader('fixture/M04','fixture',t);native=FixtureNative();running=[True];path=PATHS[0];args={'path':path,'commit':g.commit}
        err={'error':'DOCUMENT_READ_REFUSED'}
        with new.bind_document_tool(native,scope=scope,grant=g,reader=r.read_document,is_running=lambda:running[0]):
            schema=native.get_entry(new.TOOL_NAME).schema['parameters']['properties']['find_many'];require(schema['type']=='array' and schema['maxItems']==4 and schema['uniqueItems'] is True,'schema bounds')
            invalid=[[],['x']*2,['a','b','c','d','e'],[''],['a\nb'],[1],['x'*129],[{}],True,'x',None]
            for q in invalid:require(call(native,new,{**args,'find_many':q})==err,'invalid batch accepted')
            for x in ({'find_many':['x'],'find':'x'},{'find_many':['x'],'index':0},{'find_many':['x'],'url':'other'},{'find_many':['x'],'path':'other.md'},{'find_many':['x'],'commit':'f'*40}):require(call(native,new,{**args,**x})==err,'mixed/foreign accepted')
            require(t.calls==0,'bad call performed read');print('PASS_16_MALFORMED_OR_FOREIGN_CALLS_BEFORE_GET')
            legacy=call(native,new,{**args,'find':QUERIES[0]});require(legacy==a[0],'legacy changed');page=call(native,new,{**args,'index':0});require('text' in page,'legacy page changed');print('PASS_LEGACY_FIND_AND_INDEX')
            with native.session_tool_scope(str(Path(d)/'other')):require('error' in call(native,new,{**args,'find_many':['x']}),'scope escape')
            running[0]=False;n=t.calls;require(call(native,new,{**args,'find_many':['x']})==err and t.calls==n,'STOP before read')
        require(not native.entries,'cleanup');print('PASS_SCOPE_CLEANUP_AND_STOP_BEFORE_READ')
        running[0]=True
        def revoke(grant,path):
            doc=r.read_document(grant,path);running[0]=False;return doc
        with new.bind_document_tool(native,scope=scope,grant=g,reader=revoke,is_running=lambda:running[0]):require(call(native,new,{**args,'find_many':list(QUERIES)})==err,'late result leaked')
        print('PASS_REVOKE_DURING_READ_NO_RESULT')
        running[0]=True
        search_count=[0];original_match=new.document_matches
        def revoke_between_queries(*a):
            value=original_match(*a);search_count[0]+=1;running[0]=False;return value
        new.document_matches=revoke_between_queries
        try:
            with new.bind_document_tool(native,scope=scope,grant=g,reader=r.read_document,is_running=lambda:running[0]):require(call(native,new,{**args,'find_many':list(QUERIES)})==err and search_count[0]==1,'partial batch escaped or continued')
        finally:new.document_matches=original_match
        print('PASS_REVOKE_BETWEEN_QUERIES_NO_PARTIAL_OR_CONTINUATION')
        running[0]=True
        def forged(grant,path):
            doc=r.read_document(grant,path);segments=list(doc.segments);s=segments[0];segments[0]=TextSegment(s.start,s.end,s.text.replace('PASS_SCOPE','FAKE_SCOPE',1));return dataclasses.replace(doc,segments=tuple(segments))
        with new.bind_document_tool(native,scope=scope,grant=g,reader=forged,is_running=lambda:True):require(call(native,new,{**args,'find_many':list(QUERIES)})==err,'forged evidence accepted')
        print('PASS_FORGED_DOCUMENT_REFUSED')
        def exception(*a):raise RuntimeError('SYNTHETIC_SECRET_MUST_NOT_LEAK')
        with new.bind_document_tool(native,scope=scope,grant=g,reader=exception,is_running=lambda:True):require(call(native,new,{**args,'find_many':list(QUERIES)})==err,'exception leaked')
        print('PASS_EXCEPTION_REDACTED')
        print('PASS_SCOPE_M04_FIND_MANY_HANDLER_CANDIDATE_FIXTURE_REGISTRY_ONLY')

if __name__=='__main__':main()
