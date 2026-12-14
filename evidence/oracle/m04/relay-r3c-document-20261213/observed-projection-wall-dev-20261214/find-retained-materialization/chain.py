import hashlib, importlib.util, json, os, platform, subprocess, sys
from pathlib import Path
from dataclasses import replace

ROOT=Path(__file__).resolve().parent
PINS={
 'memory-baseline.py':('git','d2082b3e6d81836a878d6eea5275d28a628ce542'),
 'jarvis/memory.py':('git','74fe8113f3512d58450d3342d33ed8cdaebd8d56'),
 'jarvis/core.py':('sha256','811a9f003c3953cef03c675a13c2a03002d96c90f781722a9c58d6e1b2d9023a'),
 'jarvis/model.py':('sha256','93347bbf74d133b12d7c64380585b49bcde034f0cb50ab13a1597ed0eb0fb5d2'),
 'jarvis/hermes_document.py':('sha256','97bfc0e56e6c5c7c1fd9c715e87f3e2132fb1e75db95bc540de8691d3bf14844'),
}
def gitblob(b): return hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()
for path,(kind,pin) in PINS.items():
    b=(ROOT/path).read_bytes()
    assert (gitblob(b) if kind=='git' else hashlib.sha256(b).hexdigest())==pin
    compile(b,path,'exec')
print('PID',os.getpid(),'PYTHON',platform.python_version(),'PINS_COMPILED',len(PINS),flush=True)
sys.path.insert(0,str(ROOT))
import jarvis
from jarvis.core import Refusal

def load(name,path):
    spec=importlib.util.spec_from_file_location(name,ROOT/path)
    mod=importlib.util.module_from_spec(spec); sys.modules[name]=mod
    spec.loader.exec_module(mod)
    return mod

# A private, real local Git object store. No inherited config, network or hooks.
repo=ROOT/'fixture'; repo.mkdir(mode=0o700)
env={'PATH':os.defpath,'HOME':str(ROOT),'LC_ALL':'C','GIT_CONFIG_NOSYSTEM':'1',
     'GIT_CONFIG_GLOBAL':'/dev/null','GIT_TERMINAL_PROMPT':'0','GIT_NO_LAZY_FETCH':'1'}
def git(*args):
    return subprocess.run(['git','-c','protocol.allow=never','-c','core.hooksPath=/dev/null',*args],
                          cwd=repo,env=env,check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=5).stdout.decode().strip()
git('init','-q','-b','main','--object-format=sha1')
# At byte 16383, a four-byte character forces a UTF-8 page cut. KEY crosses
# the boundary in the same line's excerpt, and trailing needle hits include negation.
lines=['x'*16369,'prefix '+('z'*6)+'😀KEY tail']+['needle stale']*15000+['needle approved? no','not needle approved','needle needle final 界']
raw=('\n'.join(lines)+'\n').encode('utf-8'); assert raw[16383:16387]=='😀'.encode('utf-8')
(repo/'doc.txt').write_bytes(raw); (repo/'empty.txt').write_bytes(b'')
git('add','--','doc.txt','empty.txt'); git('-c','user.name=fixture','-c','user.email=fixture@example.invalid','commit','-qm','synthetic')
commit=git('rev-parse','HEAD'); blob=git('rev-parse','HEAD:doc.txt'); empty=git('rev-parse','HEAD:empty.txt')
assert blob==gitblob(raw) and empty==gitblob(b'')
queries=['needle','KEY','界','absent']

# Independent expected values from fixture construction, not from either implementation.
expected_counts=[15003,1,1,0]; expected_lines=[[15003,15004,15005],[2],[15005],[]]

def exercise(source):
    m=load('jarvis.memory',source); h=load('jarvis.hermes_document','jarvis/hermes_document.py')
    g=m.DocumentGrant('fixture',commit,(('doc.txt',blob),('empty.txt',empty)))
    reader=m.GitMemory(ROOT,'fixture','fixture'); doc=reader.read_document(g,'doc.txt')
    assert doc.segments[0].end==16383 and doc.sha256==hashlib.sha256(raw).hexdigest()
    base={'path':'doc.txt','commit':commit}
    def project(args):
        row=h.document_result(g,args,reader.read_document,lambda:True)
        wire=h._checked_projection(g,args,row)
        assert json.loads(wire)==row
        return row,wire
    row,wire=project({**base,'find_many':queries})
    assert row['controller_coverage']=='COMPLETE_VERIFIED' and row['model_coverage']=='EXCERPTS_ONLY'
    assert row['source_blob']==blob and row['source_bytes']==len(raw)
    assert row['source_sha256']==hashlib.sha256(raw).hexdigest()
    for i,search in enumerate(row['searches']):
        assert search['matching_lines']==expected_counts[i]
        assert [x['line'] for x in search['matches']]==expected_lines[i]
        assert search['omitted']==expected_counts[i]-len(expected_lines[i])
        for hit in search['matches']:
            lo,hi=hit['start_byte'],hit['end_byte']
            assert raw[lo:hi].decode()==hit['excerpt']
            assert raw[:lo].count(b'\n')+1==hit['line']
            assert hit['pages']==[n for n,s in enumerate(doc.segments) if s.start<hi and s.end>lo]
            assert hit['column']==lines[hit['line']-1].index(queries[i])+1
    assert row['searches'][1]['matches'][0]['pages']==[0,1]
    assert [x['excerpt'] for x in row['searches'][0]['matches']]==lines[-3:]
    single,one=project({**base,'find':'needle'}); assert single['search']==row['searches'][0]
    page,pg=project({**base,'index':1}); assert page['text']==doc.segments[1].text
    empt,ew=project({'path':'empty.txt','commit':commit,'find_many':['needle','KEY']})
    assert empt['source_bytes']==0 and all(s['matching_lines']==0 for s in empt['searches'])
    # The retained-excerpt optimization must not relax reconstruction integrity.
    bad=replace(doc,segments=(replace(doc.segments[0],text='Y'+doc.segments[0].text[1:]),)+doc.segments[1:])
    try: h.document_result(g,{**base,'find':'needle'},lambda *_:bad,lambda:True)
    except Refusal as e: assert str(e)=='DOCUMENT_COVERAGE_IDENTITY'
    else: raise AssertionError('tampered document accepted')
    assert reader.head()==commit and git('status','--porcelain')==''
    return [wire,one,pg,ew],len(doc.segments)
old,np=exercise('memory-baseline.py'); new,nq=exercise('jarvis/memory.py')
assert old==new and np==nq
print('REAL_GIT_SHA1',commit,'BLOB',blob,'BYTES',len(raw),'PAGES',nq,flush=True)
print('FIND_MANY_COUNTS',expected_counts,'EXPECTED_LINES',expected_lines,flush=True)
print('BYTE_IDENTICAL_WIRES',len(new),'SHA256',[hashlib.sha256(s.encode()).hexdigest() for s in new],flush=True)
print('TAMPER_REFUSED_BOTH','GIT_STATUS_CLEAN','PASS_SCOPE_M04_FIND_RETAINED_REAL_LOCAL_GIT_PROJECTION_DEV_ONLY',flush=True)
