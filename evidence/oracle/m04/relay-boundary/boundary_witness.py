"""Synthetic projection boundary only: real separate Linux UIDs, no Hermes/GitHub/secret."""
import contextlib, contextvars, copy, hashlib, json, os, pathlib, resource, secrets, shutil, subprocess, sys, tempfile, time, types
from dataclasses import dataclass
ROOT=pathlib.Path(__file__).resolve().parent
PIN='4857a3b005410efa0966114c4c3d4b968278a6fc'

def need(ok,msg):
    if not ok: raise AssertionError(msg)

def blob(data):return hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()

def load():
    # Exact memory source slice, same minimal core adapter as previous DEV witness.
    import re
    raw=(ROOT/'memory.slice').read_bytes()
    need(hashlib.sha256(raw).hexdigest()=='736f495a5383fa558deba97854fcfd26ebc5abac884a1aa103afa50b0160399b','memory pin')
    class Refusal(RuntimeError):pass
    pkg=types.ModuleType('jarvis');pkg.__path__=[];sys.modules['jarvis']=pkg
    def mod(name,values):
        m=types.ModuleType('jarvis.'+name);m.__dict__.update(values);sys.modules[m.__name__]=m;return m
    common=dict(hashlib=hashlib,re=re,dataclass=dataclass,Refusal=Refusal,MAX_BYTES=1024*1024,
        SAFE_NAME=re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,100}\Z'),HEX40=re.compile(r'[0-9a-f]{40}\Z'),
        HEX64=re.compile(r'[0-9a-f]{64}\Z'),digest=lambda b:hashlib.sha256(b).hexdigest())
    mod('core',common);memory=mod('memory',common);exec(compile(raw,'memory.slice','exec'),memory.__dict__)
    code=(ROOT/'hermes_document.projected.py').read_bytes();need(blob(code)==PIN,'candidate pin')
    m=mod('hermes_document',{});exec(compile(code,'hermes_document.projected.py','exec'),m.__dict__)
    return m,memory,Refusal

# Same registry interface fixture, not Hermes runtime.
class Native:
    def __init__(self):self.current=contextvars.ContextVar('scope',default=None);self.entries={};self.registry=self
    @contextlib.contextmanager
    def session_tool_scope(self,s):
        token=self.current.set(s)
        try:yield
        finally:self.current.reset(token)
    def current_session_tool_scope(self):return self.current.get()
    def current_scope_key(self):return 'profile'
    def get_entry(self,n,scope=None):return self.entries.get((scope or self.current.get(),n))
    def snapshot_registration(self,n,scope=None):return self.get_entry(n,scope)
    def get_tool_names_for_toolset(self,t):return [n for (s,n),e in self.entries.items() if s==self.current.get() and e.toolset==t]
    def register(self,**kw):self.entries[(kw['scope'],kw['name'])]=types.SimpleNamespace(**kw)
    def deregister(self,n,scope=None):del self.entries[(scope,n)]
    def dispatch(self,n,a):return json.loads(self.get_entry(n).handler(a))

def send(out,obj):
    out.write(json.dumps(obj,ensure_ascii=True,separators=(',',':'))+'\n');out.flush()

def receive(inp):
    line=inp.readline(120001)
    need(0<len(line)<=120000 and line.endswith('\n'),'wire length or EOF')
    return json.loads(line)

def denied(path):
    try:
        with open(path,'rb') as f:f.read(1)
    except PermissionError:return True
    return False

def worker():
    m,mem,_=load();need(os.getuid()==65534 and os.geteuid()==65534 and not os.getgroups(),'worker identity')
    def audit(event,args):
        if event in ('socket.connect','socket.bind','socket.sendto','urllib.Request','subprocess.Popen'):raise RuntimeError('WORKER_EFFECT_REFUSED')
    sys.addaudithook(audit)
    cfg=receive(sys.stdin);need('M04_SYNTHETIC_TOKEN' not in os.environ,'inherited sentinel')
    need(denied(cfg['private_path']) and denied('/proc/'+str(cfg['controller_pid'])+'/environ'),'raw or env readable')
    g=mem.DocumentGrant('fixture',cfg['commit'],((cfg['path'],cfg['blob']),));args={'commit':g.commit,'path':cfg['path']}
    native=Native();running=[True];calls=[0];mode=['normal'];error={'error':'DOCUMENT_READ_REFUSED'}
    def relay(grant,req):
        need(grant==g,'grant changed');calls[0]+=1
        send(sys.stdout,{'request':req,'mode':mode[0]});row=receive(sys.stdin)
        if mode[0]=='late':running[0]=False
        return row
    with m.bind_document_tool(native,scope='/tmp/m04-projection-fixture',grant=g,result_reader=relay,is_running=lambda:running[0]):
        def call(**kw):return native.dispatch(m.TOOL_NAME,{**args,**kw})
        for bad in ({'find_many':['BLOCK_LATE'] ,'url':'outside'},{'find_many':['x'],'path':'other.md'},{'find_many':['x','x']}):need(call(**bad)==error,'invalid request')
        need(calls[0]==0,'invalid request reached controller')
        queries=['BLOCK_LATE','STOP','ABSENT','PASS_SCOPE'];row=call(find_many=queries)
        need(row['controller_coverage']=='COMPLETE_VERIFIED' and row['model_coverage']=='EXCERPTS_ONLY','coverage')
        need('text' not in row and 'pages' not in row and [s['matching_lines'] for s in row['searches']]==[1,1,0,5],'bounded search')
        need(row['source_bytes']>180000 and row['searches'][3]['omitted']==2,'large source or omission')
        for case in ('extra','identity','query','oversize','count'):
            mode[0]=case;need(call(find_many=queries)==error,'invalid response accepted '+case)
        mode[0]='normal';page=call(index=0);need(page['index']==0 and len(page['text'].encode())<=16384,'bounded page')
        mode[0]='late';need(call(find_many=queries)==error,'late result published');n=calls[0];need(call(find='STOP')==error and calls[0]==n,'request after revoke')
    need(not native.entries,'binding left alive')
    send(sys.stdout,{'worker_pass':True,'calls':calls[0],'uid':os.getuid()})

def controller():
    m,mem,Refusal=load();need(os.getuid()==0,'fixture controller UID')
    sentinel=os.environ['M04_SYNTHETIC_TOKEN'].encode();need(sentinel in pathlib.Path('/proc/self/environ').read_bytes(),'synthetic env not actually present')
    print('SOURCE_BLOB',PIN,'CONTROLLER_PID',os.getpid(),flush=True)
    with tempfile.TemporaryDirectory(prefix='m04-projection-private-') as d, tempfile.TemporaryDirectory(prefix='m04-projection-worker-') as w:
        private=pathlib.Path(d);public=pathlib.Path(w);public.chmod(0o755)
        for name in ('boundary_witness.py','memory.slice','hermes_document.projected.py'):
            shutil.copyfile(ROOT/name,public/name);(public/name).chmod(0o644)
        # Raw bulk includes an unrelated random marker, never in the query hits.
        marker=('UNRELATED_'+secrets.token_hex(24)).encode()
        raw=b'irrelevant '+marker+b'\n'+(b'z'*99+b'\n')*1840+b'\nBLOCK_LATE exact evidence\nSTOP remains scoped\n'+b'PASS_SCOPE component only\n'*5
        path='docs/etat.md';f=private/'source';f.write_bytes(raw);f.chmod(0o600)
        grant=mem.DocumentGrant('fixture','a'*40,((path,blob(raw)),));reads=[0]
        def read(g,p):
            need(g==grant and p==path,'controller scope');reads[0]+=1
            return mem.pinned_document_from_bytes(g,p,dict(g.sources)[p],f.read_bytes())
        # Explicit independent controller check: invalid request before read.
        try:m.document_result(grant,{'path':'outside.md','commit':grant.commit,'find':'STOP'},read,lambda:True)
        except Refusal:pass
        else:raise AssertionError('controller scope escaped')
        need(reads[0]==0,'controller read before validation')
        start=time.monotonic();p=subprocess.Popen(['/usr/bin/setpriv','--reuid=65534','--regid=65534','--clear-groups',sys.executable,'-I','-B',str(public/'boundary_witness.py'),'--worker'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,env={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8'})
        cfg={'private_path':str(f),'controller_pid':os.getpid(),'commit':grant.commit,'path':path,'blob':dict(grant.sources)[path]}
        requests=0;good_bytes=None;page_bytes=None
        try:
            send(p.stdin,cfg)
            while True:
                x=receive(p.stdout)
                if 'worker_pass' in x:break
                need(set(x)=={'request','mode'},'fixture wire fields');requests+=1
                row=m.document_result(grant,x['request'],read,lambda:True)
                mode=x['mode']
                if mode=='extra':row['raw_document']='x'
                elif mode=='identity':row['source_blob']='0'*40
                elif mode=='query':row['searches'][0]['query']='different'
                elif mode=='oversize':row['searches'][0]['matches'][0]['excerpt']='BLOCK_LATE'+'x'*500
                elif mode=='count':row['searches'][0]['omitted']=99
                else:need(mode in ('normal','late'),'unexpected fixture mode')
                wire=json.dumps(row,ensure_ascii=True).encode()
                need(sentinel not in wire,'token on wire')
                if 'find_many' in x['request']:
                    need(marker not in wire,'irrelevant bulk on wire')
                    if mode=='normal':good_bytes=len(wire)
                else:page_bytes=len(wire)
                send(p.stdin,row)
            p.stdin.close();exitcode=p.wait(timeout=5);err=p.stderr.read()
            need(exitcode==0 and not err and x=={'worker_pass':True,'calls':8,'uid':65534},'worker exit or counts')
            need(requests==reads[0]==8,'controller counts')
        finally:
            if p.poll() is None:p.kill();p.wait(timeout=5)
            p.stdout.close();p.stderr.close()
        print('PASS_DISTINCT_UID_RAW_AND_CONTROLLER_ENV_REFUSED_NO_INHERITED_SENTINEL')
        print('PASS_CONTROLLER_AND_WORKER_INVALID_REQUEST_BEFORE_READ')
        print('PASS_LARGE_SOURCE_BOUNDED_EXCERPTS',len(raw),good_bytes,'PAGE_BYTES',page_bytes)
        print('PASS_FIVE_MALFORMED_PROJECTIONS_AND_LATE_RESPONSE_REFUSED')
        print('PASS_SCOPE_CLEANUP_WORKER_EXIT',exitcode,'REQUESTS',requests,'WALL_SECONDS',round(time.monotonic()-start,6))
        # Honest transport validation is not authentication: coherent false counts cannot be verified without source.
        a={'path':path,'commit':grant.commit,'find':'BLOCK_LATE'}
        fake=m.document_result(grant,a,read,lambda:True);fake['search'].update(matching_lines=0,shown=0,omitted=0,matches=[])
        need(json.loads(m._checked_projection(grant,a,fake))['search']['matching_lines']==0,'negative control changed')
        print('NEGATIVE_CONTROL_SHAPE_VALID_FALSE_ABSENCE_ACCEPTED_TRUSTED_CONTROLLER_REQUIRED')
        print('PROCESS_PEAK_RSS_KIB',resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,'CHILD_PEAK_RSS_KIB',resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)
    print('PASS_SCOPE_M04_LOCAL_UID_PROJECTION_BOUNDARY_FIXTURE_ONLY',flush=True)

if __name__=='__main__':
    worker() if sys.argv[1:]==['--worker'] else controller()
