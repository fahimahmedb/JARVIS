"""M04 DEV: compare existing single-query vs batch inspection, synthetic Git only."""
import base64, copy, hashlib, json, os, resource, statistics, subprocess, tempfile, time
from pathlib import Path
from jarvis.core import Refusal
from jarvis.memory import DocumentGrant, document_page
from jarvis.github_document import GitHubDocumentReader
from jarvis.owner_document import inspect_documents

QUERIES = ('L06/F14', 'BLOCK_IDENTITY', 'PASS_SCOPE', 'STOP')
PATHS = ('MANDAT.md','ROADMAP.md','ETAT.md','docs/oracle/reuse/CAPABILITES.md',
         'docs/lot-06/03_SFD.md','evidence/lot-06/DELIVERY.md','evidence/lot-06/tests-focused.log')
PREFIX = 'repos/fixture/M04/git/'
MODE = 'HISTORICAL_CAPTURE_ONLY'

def packed(x):
    return json.dumps(x,ensure_ascii=False,separators=(',',':')).encode()

def require(value, reason):
    if not value: raise AssertionError(reason)

def fixture(root):
    env={'PATH':os.defpath,'HOME':str(root),'LANG':'C','GIT_CONFIG_NOSYSTEM':'1',
         'GIT_CONFIG_GLOBAL':'/dev/null','GIT_TERMINAL_PROMPT':'0','GIT_NO_LAZY_FETCH':'1'}
    def git(*args):
        return subprocess.check_output(['git','-c','protocol.allow=never','-c','core.hooksPath=/dev/null',
                                        '-c','user.name=Fixture','-c','user.email=fixture@local.invalid',*args],cwd=root,env=env,timeout=10)
    raw={}
    for i,path in enumerate(PATHS):
        # Cross-page UTF-8, late proof, early contradiction, irrelevant bulk, explicit omissions.
        lines=['PASS_SCOPE early evidence is historical only', 'BLOCK_IDENTITY permission unknown']
        lines += [f'irrelevant {i}:{j:04d} café 🧪 '+('z'*76) for j in range((i+1)*70)]
        lines += ['L06/F14 exact read only', 'STOP remains scoped', 'PASS_SCOPE component only',
                  'PASS_SCOPE fixture only', 'PASS_SCOPE never a live verdict', 'BLOCK_IDENTITY retained']
        raw[path]=('\n'.join(lines)+'\n').encode(); p=root/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw[path])
    git('init','-q','-b','main');git('add','--all');git('commit','-qm','synthetic')
    head=git('rev-parse','HEAD').decode().strip(); root_tree=git('rev-parse','HEAD^{tree}').decode().strip()
    objects={'ref/heads/main':{'ref':'refs/heads/main','object':{'type':'commit','sha':head}},
             'commits/'+head:{'sha':head,'tree':{'sha':root_tree}}}
    def tree(oid):
        entries=[]
        for entry in git('ls-tree','-z',oid).split(b'\0'):
            if not entry: continue
            meta,name=entry.split(b'\t'); mode,kind,sha=meta.decode().split()
            row={'mode':mode,'type':kind,'sha':sha,'path':name.decode()}
            if kind=='tree': tree(sha)
            else:
                data=git('cat-file','blob',sha);row['size']=len(data)
                objects['blobs/'+sha]={'sha':sha,'size':len(data),'encoding':'base64','content':base64.b64encode(data).decode()}
            entries.append(row)
        objects['trees/'+oid]={'sha':oid,'truncated':False,'tree':entries}
    tree(root_tree)
    grant=DocumentGrant('fixture',head,tuple((p,git('rev-parse','HEAD:'+p).decode().strip()) for p in PATHS))
    return raw,objects,grant

class Transport:
    def __init__(self,objects,cap=128,drift_at=None,corrupt=False):
        self.objects=objects;self.cap=cap;self.drift_at=drift_at;self.corrupt=corrupt;self.calls=0;self.bytes=0;self.heads=0
    def __call__(self,endpoint):
        require(endpoint.startswith(PREFIX),'outside fixture'); key=endpoint[len(PREFIX):]
        if self.calls>=self.cap: raise Refusal('FIXTURE_CALL_CAP')
        self.calls+=1; obj=copy.deepcopy(self.objects[key])
        if key=='ref/heads/main':
            self.heads+=1
            if self.drift_at==self.heads:obj['object']['sha']='f'*40
        if self.corrupt and key.startswith('blobs/'):
            data=bytearray(base64.b64decode(obj['content']));data[0]^=1;obj['content']=base64.b64encode(data).decode()
        self.bytes+=len(packed(obj));return obj

def inspect(t,g,queries):
    return inspect_documents(GitHubDocumentReader('fixture/M04','fixture',t),g,mode=MODE,queries=queries,limit=3)

def evidence(reports):
    return {(r['path'],s['query']):s for report in reports for r in report['sources'] for s in r['search']}

def oracle(raw,results):
    for (path,q),s in results.items():
        lines=raw[path].decode().split('\n'); hits=[(i+1,line.find(q)+1) for i,line in enumerate(lines) if q in line]
        require(s['matching_lines']==len(hits) and s['omitted']==max(0,len(hits)-3),'match/omission count')
        require([(x['line'],x['column']) for x in s['matches']]==hits[-3:],'oracle positions')
        for hit in s['matches']:
            require(raw[path][hit['start_byte']:hit['end_byte']].decode()==hit['excerpt'] and q in hit['excerpt'],'exact excerpt')
    require(len(results)==len(PATHS)*len(QUERIES),'all query/source pairs')

def expect_refusal(fn,reason):
    try:fn()
    except Refusal as e:require(str(e)==reason,'unexpected refusal '+str(e));return
    raise AssertionError('missing refusal '+reason)

def main():
    with tempfile.TemporaryDirectory(prefix='m04-batch-fixture-') as d:
        raw,objects,g=fixture(Path(d)); t1=Transport(objects,cap=1000);t2=Transport(objects)
        start=time.perf_counter(); a=[inspect(t1,g,(q,)) for q in QUERIES];one=time.perf_counter()-start
        start=time.perf_counter(); b=[inspect(t2,g,QUERIES)];batch=time.perf_counter()-start
        require(evidence(a)==evidence(b),'evidence mismatch');oracle(raw,evidence(b))
        require(all(r['coverage']=='COMPLETE_VERIFIED' and r['requested_pages']==[] for r in b[0]['sources']),'coverage or payload')
        print('PASS_28_SOURCE_QUERY_PAIRS_EXACT_ORACLE')
        print('SYNTHETIC_GIT',g.commit,'SOURCE_BYTES',sum(map(len,raw.values())))
        print('SINGLE_TOTAL',t1.calls,t1.bytes,sum(len(packed(x)) for x in a),f'{one:.6f}')
        print('BATCH_TOTAL',t2.calls,t2.bytes,sum(len(packed(x)) for x in b),f'{batch:.6f}')
        t=Transport(objects);expect_refusal(lambda:[inspect(t,g,(q,)) for q in QUERIES],'FIXTURE_CALL_CAP');print('PASS_SEPARATE_EXCEEDS_128_BATCH_FITS',t.calls,t2.calls)
        t=Transport(objects,drift_at=t2.heads);expect_refusal(lambda:inspect(t,g,QUERIES),'CANONICAL_HEAD_DRIFT');print('PASS_FINAL_REF_DRIFT_NO_RESULT')
        t=Transport(objects,corrupt=True);expect_refusal(lambda:inspect(t,g,QUERIES),'GIT_OBJECT_IDENTITY_MISMATCH');print('PASS_CORRUPT_BLOB_NO_RESULT')
        t=Transport(objects);expect_refusal(lambda:inspect(t,g,QUERIES+('EXTRA',)),'OWNER_DOCUMENT_REQUEST_INVALID');require(t.calls==0,'validation before calls');print('PASS_FIFTH_QUERY_REFUSED_BEFORE_GET')
        t=Transport(objects);r=GitHubDocumentReader('fixture/M04','fixture',t);expect_refusal(lambda:r.read_document(g,'other.md'),'GITHUB_DOCUMENT_SCOPE');require(t.calls==0,'scope before calls');print('PASS_UNGRANTED_PATH_REFUSED_BEFORE_GET')
        # Broad search deliberately omits an early material line; complete controller coverage is not semantic coverage.
        require(all(evidence(b)[(p,'PASS_SCOPE')]['omitted']==1 for p in PATHS),'omission trap');print('PASS_BROAD_QUERY_OMISSION_VISIBLE')
        times={'single':[],'batch':[]}
        for i in range(7):
            for k in (('single','batch') if i%2==0 else ('batch','single')):
                t=Transport(objects,cap=1000 if k=='single' else 128);begin=time.perf_counter()
                r=[inspect(t,g,(q,)) for q in QUERIES] if k=='single' else [inspect(t,g,QUERIES)]
                times[k].append(time.perf_counter()-begin);require(evidence(r)==evidence(b),'repeat mismatch')
        print('MEDIAN_SECONDS',*(f'{statistics.median(times[k]):.6f}' for k in ('single','batch')))
        print('PROCESS_PEAK_RSS_KIB',resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        print('PASS_SCOPE_M04_RELAY_BATCH_CONTROLLER_SYNTHETIC_ONLY')

if __name__=='__main__':main()
