# D04-v1 M06 consumer — offline, synthetic admission boundary.
import base64, json, zlib, hashlib, sys, pathlib, importlib.machinery, types, os, copy
pins = dict([["jarvis/__init__.py","0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51"],["jarvis/core.py","b9b480dbcf5847aefcf73803223a67473f65b57d"],["jarvis/model.py","7bb5dae15b35432b3efdf552f57cdeb5cb0722b4"],["jarvis/memory.py","74fe8113f3512d58450d3342d33ed8cdaebd8d56"],["jarvis/hermes_document.py","0fb21b03a364f84774ef4c25f3697fefb11547b9"],["tools/m06_l10_native_find_dev.py","b378c99e4814f1982f9f681756fd27730f98653a"],["tools/m06_l10_transferred_receipt_dev.py","e494599e204e6dbd5f1a30ae8210a467f2412a6a"],["tools/m06_l10_receipt_dev.py","c6dad37397d7aa2853b3b05822baff6bb5d619f8"],["tools/recovered_skill_guards.py","33bf7ffaeac5e7147f5584022d64919c3bed4c21"],["deploy/hermes/upstream-reference/MANIFEST.json","f74b68036915ae1d359068860e4eebada03d9fe6"],["deploy/hermes/upstream-reference/skills/research/grounded-citations/scripts/sources.py","e824ef56bb7b4092e82c80af9cac0c957abd2caf"],["deploy/hermes/upstream-reference/skills/research/grounded-citations/scripts/_hermes_home.py","072f4680c4fdf8059ca68c7930f303023ee92411"],["jarvis/supervisor.py","4be0ec9cee0976e6d5ea779a7c73b6a48155864f"],["material/m03-proposal.patch","3ad729ac64014e6ce5cc158c59b49d07a873794e"],["material/m03-vector.json","e805e5053e23449496055b76e8de6807c90b38ff"],["material/m03-green.log","b0996d64bd753732a06bdf3163b8423f5a180c94"],["material/old-placeholder-proof.json","a1b5fd994c9688b0104ed4e39fc7f9348856819d"]])
assert sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode and __debug__
def blob(raw):
    return hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()
def audit(evt, args):
    if (evt.startswith(('socket.','subprocess.','sqlite3.connect','os.exec','os.spawn'))
        or evt in ('os.system','os.remove','os.rename','os.mkdir')
        or (evt=='open' and args[2] & (os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC))):
        raise RuntimeError('No effect permitted: '+evt)
sys.addaudithook(audit)
mem = sys.argv[1:] == ['--stdin']
root = pathlib.Path('/__jarvis_d04_m03_consumer_virtual__' if mem else sys.argv[1]).resolve()
if mem:
    data = {}
    for packet in sys.stdin:
        files=json.loads(zlib.decompress(base64.b64decode(packet.strip(),validate=True)))
        assert not data.keys() & files.keys()
        data.update({p:s.encode('utf-8') for p,s in files.items()})
else:
    data = {p:(root/p).read_bytes() for p in pins}
def check():
    assert set(data)==set(pins)
    for p,h in pins.items():
        assert blob(data[p])==h,p
check()
print('PYTHON',sys.version.split()[0],'PINS_BEFORE',len(pins),'MEMORY',mem,flush=True)
if mem:
    # VFS, read-only: only the pinned manifest and exact upstream script are
    # read later by recovered_skill_guards._load. No interception of its decisions.
    virtual={root/p:v for p,v in data.items() if p.startswith('deploy/')}
    assert not root.exists()
    readb,readt=pathlib.Path.read_bytes,pathlib.Path.read_text
    loader=importlib.machinery.SourceFileLoader
    get=loader.get_data
    pathlib.Path.read_bytes=lambda path:virtual[path] if path in virtual else readb(path)
    pathlib.Path.read_text=lambda path,*a,**kw:virtual[path].decode('utf-8') if path in virtual else readt(path,*a,**kw)
    loader.get_data=lambda self,path:virtual[pathlib.Path(path)] if pathlib.Path(path) in virtual else get(self,path)
def module(name,src=None,package=False,override=None):
    m=types.ModuleType(name)
    m.__package__=name if package else name.rpartition('.')[0]
    if package:m.__path__=[]
    sys.modules[name]=m
    if src is not None:
        m.__file__=str(root/src)
        exec(compile(data[src] if override is None else override,m.__file__,'exec'),m.__dict__)
module('jarvis','jarvis/__init__.py',True)
module('tools',package=True)
module('_hermes_home',next(p for p in pins if p.endswith('/_hermes_home.py')))
for m in ('jarvis.core','jarvis.model','jarvis.memory','jarvis.hermes_document','jarvis.supervisor','tools.recovered_skill_guards',
          'tools.m06_l10_receipt_dev','tools.m06_l10_transferred_receipt_dev','tools.m06_l10_native_find_dev'):
    module(m,m.replace('.','/')+'.py')
patch=data["material/m03-proposal.patch"].splitlines(keepends=True)
assert patch[0]==b'diff --git a/jarvis/document_bundle_fixture.py b/jarvis/document_bundle_fixture.py\n'
assert patch[4]==b'@@ -0,0 +1,265 @@\n'
assert len(patch[5:])==265 and all(l.startswith(b'+') for l in patch[5:])
post=b''.join(l[1:] for l in patch[5:])
assert blob(post)=='5ab66c564fd71b944480cef04347ce8340cb8736'
module('jarvis.document_bundle_fixture','jarvis/document_bundle_fixture.py',override=post)
from jarvis.core import Refusal,canonical,digest,LeaseScope
from jarvis.memory import DocumentGrant,document_page,pinned_document_from_bytes
from jarvis.hermes_document import document_result,_checked_projection
from tools.m06_l10_native_find_dev import verify_find_many_receipt

from jarvis.document_bundle_fixture import (Admission,Authorization,Bound,BIND_EVENT,
                                            verify_description,encoded)
import threading
def need(ok,reason):
    if not ok: raise Refusal(reason)
vector=json.loads(data['material/m03-vector.json'])
line=next(l.split(b'VECTOR ',1)[1] for l in data['material/m03-green.log'].splitlines() if b'VECTOR ' in l)
assert encoded(vector)==line and digest(line)=='de05d6ba723f70cf07611b3cc9a3e5a1ec2a0aae11034fd80fa56268394e6741'
assert data['material/m03-green.log'].endswith(b'RESULT GREEN 17 0 0 0\nEXIT 0\nPOST_PINS_OK\n')
E,Q,T=vector['envelope'],vector['request'],vector['binding_event']
auth=Authorization(encoded(Q),encoded(E))
env,grant,sources=verify_description(auth,project=T['project'],task_id=T['id'])
assert E==env and E['commit']=='98c75a6fc237ce70d589f29ca2c8e6904d03697b'
assert T['envelope_sha256']==digest(auth.envelope) and T['objective_version']==E['objective_version']
assert T['fence_sha256']==digest(encoded({k:v for k,v in T.items() if k not in ('fence_sha256','objective_version')}))
assert vector['root_task_manifest_blob']!=E['manifest_blob']  # Separate subjects.
A,B,C='docs/a.txt','evidence/b.txt','brief.txt'
raw={A:b'alpha shared proof\n'+b'x'*(17000-19), C:b'gamma unique proof\n'+b'y'*(80-19)}
raw[B]=raw[A]
assert [s.path for s in sources]==[A,B,C] and len(set(dict(grant.sources).values()))==2
for s in sources:assert (blob(raw[s.path]),digest(raw[s.path]))==(s.blob_oid,s.sha256)
assert len(auth.envelope)>0 and E['request_digest']==digest(auth.request)
proof_old=json.loads(data['material/old-placeholder-proof.json'])
assert proof_old['request_digest']==E['request_digest'] and proof_old['subject_commit']!=E['commit']
class Fixture:
    """Held-state double only. No claim, renew, observer, durable Storage or finish method."""
    def __init__(self):
        self.authority=auth
        self.com=E['commit']
        self.active=True
        self.event=encoded(T).decode()
        self.trace=[]
        self.delivered=None
        self.prepared=[]
        self.origin={'kind':'git-synthetic','commit':E['commit'],'manifest_blob':vector['root_task_manifest_blob'],
                     'source_name':C,'source_blob':dict(grant.sources)[C],'source_sha':digest(raw[C])}
        lease={k:T[k] for k in ('id','project','owner','generation')}
        self.scope=LeaseScope(self,T['id'],T['project'],T['owner'],T['generation'])
        descriptor=Admission(self.resolve,auth,grant,sources,tuple(sorted(self.origin.items())),
                             self,self,T['id'],T['owner'],T['objective_version'],threading.get_ident())
        self.db=self
        self.bound=Bound(descriptor,self.scope,lease)
        self.emitted_grant,(self.lease,self.running)=self.bound.adapter_inputs()
        assert self.emitted_grant is grant and self.running.__self__ is self.scope and self.running() is True
    def resolve(self,project,task):
        assert project==T['project'] and task==T['id']
        if self.authority is None:raise LookupError('synthetic unavailable')
        return self.authority
    def head(self):return self.com
    def provenance(self,ident):
        assert ident==T['id']
        return dict(self.origin)
    def execute(self,query,args):
        assert query=='SELECT detail FROM events WHERE task_id=? AND kind=?' and args==(T['id'],BIND_EVENT)
        return types.SimpleNamespace(fetchall=lambda:[{'detail':self.event}])
    def _scope_active(self,key,now):
        need(self.active and key=={k:T[k] for k in ('id','owner','generation')},'FIXTURE_NOT_ACTIVE')
        return {'project':T['project']}
    def read(self,g,p):
        self.guard(g,p)
        self.trace.append(p)
        return pinned_document_from_bytes(g,p,dict(g.sources)[p],raw[p])
    def guard(self,g,p):
        need(g is grant and p in raw,'M06_WRONG_SUBJECT')
        # LeaseScope checks a bail; Bound also checks authority, HEAD, origin and event.
        self.bound.assert_current()
        return True
    def collect(self, *, change_before_export=lambda f:None, substitute=None):
        need(not self.delivered,'M06_PROOF_ALREADY_EXPORTED')
        self.bound.assert_current()
        self.prepared=[]
        staged=[]
        for s in sources:
            self.guard(grant,s.path)
            req={'commit':E['commit'],'path':s.path,'find_many':list(s.queries)}
            doc=self.read(grant,s.path)
            pages=[document_page(doc,i) for i in range(len(doc.segments))]
            producer=document_result(grant,req,self.read,lambda:self.guard(grant,s.path))
            wire=_checked_projection(grant,req,producer)
            projection=json.loads(wire)
            if substitute and s.path==B:projection=substitute(projection,A,B)
            citation=verify_find_many_receipt(grant,s.path,req['find_many'],s.queries[0],
                      raw[s.path].splitlines()[0].decode(),pages,projection,self.guard)
            assert citation['project']==T['project'] and citation['commit']==E['commit']
            assert citation['path']==s.path and citation['blob']==s.blob_oid and citation['text_sha256']==s.sha256
            assert citation['claim_status']=='UNKNOWN' and citation['authority_granted'] is False
            assert citation['scope']=='BOUND_TEXT_ONLY' and citation['model_coverage']=='EXCERPTS_ONLY'
            assert [x['matching_lines'] for x in projection['searches']]==[1,0]
            self.prepared.append(s.path)
            staged.append({'path':s.path,'blob':s.blob_oid,'source_sha256':s.sha256,
                           'ordered_queries':req['find_many'],'path_request_sha256':digest(encoded(req)),
                           'raw_wire_sha256':digest(wire.encode()),'wire_sha256':digest(encoded(projection)),
                           'citation_sha256':digest(encoded(citation))})
        change_before_export(self)
        self.bound.assert_current()
        self.delivered={'schema':'D04-M06-SYNTHETIC-EVIDENCE/1','project':T['project'],'task_id':T['id'],
                        'owner':T['owner'],'generation':T['generation'],'subject_commit':E['commit'],
                        'request_digest':E['request_digest'],'objective_version':T['objective_version'],
                        'envelope_sha256':T['envelope_sha256'],'fence_sha256':T['fence_sha256'],
                        'paths':staged,'live_fence':'NOT_OBSERVED','claim':'UNKNOWN','task_finish':'NOT_EXECUTED',
                        'authority_granted':False}
        return self.delivered

def restore_reference(candidate,expected):
    need(candidate.get('subject_commit')==E['commit'] and candidate.get('project')==T['project']
         and candidate.get('task_id')==T['id'] and candidate.get('generation')==T['generation']
         and candidate.get('objective_version')==T['objective_version']
         and candidate.get('envelope_sha256')==T['envelope_sha256'] and candidate.get('fence_sha256')==T['fence_sha256'],
         'M06_RESTORED_SUBJECT')
    # A same-subject hash mutation cannot be substituted for exact observed evidence.
    need(encoded(candidate)==encoded(expected),'M06_RESTORED_CONTENT')
def refuses(name,expect,action):
    try:action()
    except Refusal as e:
        assert str(e)==expect,(name,str(e),expect)
        print('REFUSED',name,expect,flush=True)
    else:raise AssertionError(name)
x=Fixture()
result=x.collect()
assert len(set(r['citation_sha256'] for r in result['paths']))==3
assert len(set(r['path_request_sha256'] for r in result['paths']))==3
assert x.prepared==[A,B,C] and x.trace==[A,A,B,B,C,C]
restore_reference(json.loads(encoded(result)),result)
print('BOUND_READBACK',encoded(result).decode(),flush=True)
refuses('no_second_export','M06_PROOF_ALREADY_EXPORTED',x.collect)
refuses('historical_placeholder_not_equivalent','M06_RESTORED_SUBJECT',lambda:restore_reference(proof_old,result))
modified=copy.deepcopy(result)
modified['paths'][1]['citation_sha256']=modified['paths'][0]['citation_sha256']
refuses('same_subject_wrong_citation','M06_RESTORED_CONTENT',lambda:restore_reference(modified,result))
x=Fixture()
x.authority=Authorization(auth.request,encoded(E|{'objective_version':2}))
assert x.running() is True
refuses('objective_drift_with_lease_still_running','BUNDLE_AUTHORIZATION_CHANGED',x.collect)
assert x.trace==[] and x.delivered is None
x.authority=auth
refuses('no_restart_after_observed_drift','BUNDLE_REVOKED',x.collect)
x=Fixture()
x.com='0'*40
assert x.running() is True
refuses('head_drift_with_lease_still_running','BUNDLE_HEAD_DRIFT',x.collect)
assert not x.trace and x.delivered is None
x=Fixture()
x.authority=None
refuses('missing_authority','BUNDLE_AUTHORIZATION_UNAVAILABLE',x.collect)
assert not x.trace and x.delivered is None
x=Fixture()
x.event=encoded(T|{'objective_version':2}).decode()
refuses('event_drift','BUNDLE_DURABLE_HANDOFF_INVALID',x.collect)
assert not x.trace and x.delivered is None
x=Fixture()
def late_stop(f):f.active=False
refuses('stop_after_all_citations_before_export','BUNDLE_REVOKED',lambda:x.collect(change_before_export=late_stop))
assert x.prepared==[A,B,C] and x.delivered is None
def wrong_wire(row,a,b):
    # Same blob and valid B shape, but origin request's second literal is wrong.
    return row|{'searches':[row['searches'][0],row['searches'][1]|{'query':'ABSENT_A'}]}
x=Fixture()
refuses('request_substitution_on_current_subject','FIND_RESULT_MISMATCH',lambda:x.collect(substitute=wrong_wire))
assert x.prepared==[A] and x.delivered is None
rows=copy.deepcopy(E['sources'])
rows[0]['queries']=['alpha','ABSENT_A','ABSENT_2','ABSENT_3','ABSENT_4','ABSENT_5']
rq=encoded(Q|{'manifest':rows})
ee=encoded(E|{'sources':rows,'request_digest':digest(rq),'manifest_blob':blob(encoded(rows))})
_,gr6,ss6=verify_description(Authorization(rq,ee),project=T['project'],task_id=T['id'])
assert len(ss6[0].queries)==6
refuses('m03_six_queries_exceeds_one_m04_find_many','DOCUMENT_REQUEST_INVALID',
        lambda:document_result(gr6,{'commit':E['commit'],'path':A,'find_many':list(ss6[0].queries)},
                               lambda *_:None,lambda:True))
check()
print('PINS_AFTER',len(pins),'3_BOUND 11_REFUSED JOB_NOT_RUN LIVE_FENCE_NOT_OBSERVED',flush=True)
