# D04-v1 M06 — current profiled review witness; no real bail, no finish.
import base64, json, zlib, hashlib, sys, pathlib, importlib.machinery, types, os, copy, re
pins = dict([["jarvis/__init__.py","0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51"],["jarvis/core.py","b9b480dbcf5847aefcf73803223a67473f65b57d"],["jarvis/model.py","7bb5dae15b35432b3efdf552f57cdeb5cb0722b4"],["jarvis/memory.py","74fe8113f3512d58450d3342d33ed8cdaebd8d56"],["jarvis/hermes_document.py","0fb21b03a364f84774ef4c25f3697fefb11547b9"],["tools/m06_l10_native_find_dev.py","b378c99e4814f1982f9f681756fd27730f98653a"],["tools/m06_l10_transferred_receipt_dev.py","e494599e204e6dbd5f1a30ae8210a467f2412a6a"],["tools/m06_l10_receipt_dev.py","c6dad37397d7aa2853b3b05822baff6bb5d619f8"],["tools/recovered_skill_guards.py","33bf7ffaeac5e7147f5584022d64919c3bed4c21"],["deploy/hermes/upstream-reference/MANIFEST.json","f74b68036915ae1d359068860e4eebada03d9fe6"],["deploy/hermes/upstream-reference/skills/research/grounded-citations/scripts/sources.py","e824ef56bb7b4092e82c80af9cac0c957abd2caf"],["deploy/hermes/upstream-reference/skills/research/grounded-citations/scripts/_hermes_home.py","072f4680c4fdf8059ca68c7930f303023ee92411"],["jarvis/supervisor.py","4be0ec9cee0976e6d5ea779a7c73b6a48155864f"],["material/m03-proposal.patch","3ad729ac64014e6ce5cc158c59b49d07a873794e"],["material/m03-vector.json","e805e5053e23449496055b76e8de6807c90b38ff"],["material/m03-green.log","b0996d64bd753732a06bdf3163b8423f5a180c94"],["material/m03-resume.patch","7c742dc3f43e8aacb8c3e735d7272e9c5ea1e324"],["material/closure.patch","7ffaeccea0196a6cbf5f758a79c28c7f6f6e0874"],["material/partial.patch","957880d5ba0cbde6b8ff9d1475cdc802cad401ef"],["material/profile.patch","7f4cea9278b85afc79b4ae41262c37eecac8c634"],["material/m03-profile-test.log","b946464b789e03e94c26ac07b8a5896789390f9a"],["consumer_m04.py","aacb6c05b2c581988a15d2b218b828246a1f51b5"],["preflight_m04.py","1529e16d8b26785590626b78113cf9d97335b133"],["material/profile.json","3dc109c60b23243b169597583009a7438f082003"],["profiled_m04.py","d80a3aae41f1b3d97b8c44445173edab89d6a7e5"],["material/profiled-handoff.json","cfe0d168d7906445c84f1992b338e2624d3d45fb"],["material/profiled-terminal.log","83f30692b3c05a2b1aa8b0b3cac08de7bef5adca"],["material/wire-a.json","394209d8bda65e9e4e9f60f0c2d0af9da1747eef"],["material/wire-b.json","3302172287439a10ec41e829547df040cd24f32b"],["material/wire-c.json","fc197c953d26d234ef43398837847c147dec731c"],["material/old-same-wire-proof.json","a6067e01cdc4959e4afbf6f784b1040941d05fd7"]])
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
root = pathlib.Path('/__jarvis_d04_profile_citation_virtual__' if mem else sys.argv[1]).resolve()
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
def patch_for(p, original, patch):
    pair=f'--- a/{p}\n+++ b/{p}\n'
    decoded=patch.decode()
    if pair not in decoded:return original
    body=decoded.split(pair,1)[1].split('--- a/',1)[0]
    src=original.decode().splitlines(keepends=True)
    pointer=0
    out=[]
    for hunk in body.split('@@ -')[1:]:
        hdr,changes=hunk.split(' @@\n',1)
        m=re.fullmatch(r'(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))?',hdr)
        assert m
        a,n,b,k=[int(x or '1') for x in m.groups()]
        out.extend(src[pointer:a-1]);pointer=a-1
        assert len(out)==b-1
        for line in changes.splitlines(keepends=True):
            assert line[0] in ' +-'
            if line[0]!='+':
                assert src[pointer]==line[1:];pointer+=1
            if line[0]!='-':out.append(line[1:])
        assert pointer==a+n-1 and len(out)==b+k-1
    return ''.join(out+src[pointer:]).encode()

def selected(p):
    old=data[p]
    for patch in ('m03-resume','closure','partial'):
        old=patch_for(p,old,data['material/'+patch+'.patch'])
    return old
chosen={'jarvis/core.py':selected('jarvis/core.py'),'jarvis/supervisor.py':selected('jarvis/supervisor.py')}
assert blob(chosen['jarvis/core.py'])=='22ae4d8beb417c20e33fdd6d02c106dd428d9ab5'
assert blob(chosen['jarvis/supervisor.py'])=='c96bd43fce9ea9127fceeff18bc77f6eeb53315d'
module('jarvis','jarvis/__init__.py',True)
module('tools',package=True)
module('_hermes_home',next(p for p in pins if p.endswith('/_hermes_home.py')))
for m in ('jarvis.core','jarvis.model','jarvis.memory','jarvis.hermes_document','jarvis.supervisor','tools.recovered_skill_guards',
          'tools.m06_l10_receipt_dev','tools.m06_l10_transferred_receipt_dev','tools.m06_l10_native_find_dev'):
    p=m.replace('.','/')+'.py'
    module(m,p,override=chosen.get(p))
patch=data["material/m03-proposal.patch"].splitlines(keepends=True)
assert patch[0]==b'diff --git a/jarvis/document_bundle_fixture.py b/jarvis/document_bundle_fixture.py\n'
assert patch[4]==b'@@ -0,0 +1,265 @@\n'
assert len(patch[5:])==265 and all(l.startswith(b'+') for l in patch[5:])
post=b''.join(l[1:] for l in patch[5:])
assert blob(post)=='5ab66c564fd71b944480cef04347ce8340cb8736'
for revision in ('partial','profile'):
    post=patch_for('jarvis/document_bundle_fixture.py',post,data['material/'+revision+'.patch'])
assert blob(post)=='62c05be7aafcfe07a97480ef10742a36feac77d8'
module('jarvis.document_bundle_fixture','jarvis/document_bundle_fixture.py',override=post)
for m in ('consumer_m04','preflight_m04','profiled_m04'):
    module(m,m+'.py')
from jarvis.core import Refusal,canonical,digest,LeaseScope,_D04_ROW_INTENT
from jarvis.memory import DocumentGrant,document_page,pinned_document_from_bytes
from jarvis.hermes_document import document_result,_checked_projection
from tools.m06_l10_native_find_dev import verify_find_many_receipt

import threading
import preflight_m04 as preflight
from profiled_m04 import select_current_projection,binding
from jarvis.document_bundle_fixture import (Admission,Authorization,Bound,BIND_EVENT,
                                            ProfileGate,D04_PROFILE_SHA256,encoded,verify_description)
def need(ok,error):
    if not ok: raise Refusal(error)
v=json.loads(data['material/m03-vector.json'])
E,Q,T=v['envelope'],v['request'],v['binding_event']
auth=Authorization(encoded(Q),encoded(E))
assert E['commit']=='98c75a6fc237ce70d589f29ca2c8e6904d03697b'
assert T['envelope_sha256']==digest(auth.envelope) and E['request_digest']==digest(auth.request)
assert T['fence_sha256']==digest(encoded({k:v for k,v in T.items() if k not in ('fence_sha256','objective_version')}))
assert data['material/m03-profile-test.log'].endswith(b'RESULT GREEN 6 0 0 0\nEXIT 0\nPOST_PINS_OK\n')
px=json.loads(data['material/profiled-handoff.json'])
trace=data['material/profiled-terminal.log'].splitlines()
assert trace[-1]==b'POST_PINS_OK SCRATCH_CLEANED'
assert b'RESULT 10_CASE_GROUPS PASSED NO_FINISH_NO_NEW_CITATION' in trace
exact_m04=[l[7:] for l in trace if l.startswith(b'OUTPUT ')]
assert len(exact_m04)==1 and exact_m04[0]==data['material/profiled-handoff.json']
archive=json.loads(exact_m04[0])
assert archive==px and archive['observed_read_count']==8
assert archive['citation']=='NEW_REVIEW_OF_THIS_PROFILED_HANDOFF_REQUIRED'
assert archive['clearance_granted'] is False and archive['task_finish']=='NOT_EXECUTED'
assert archive['effects']=='READ_ONLY_FIXTURE'
A,B,C='docs/a.txt','evidence/b.txt','brief.txt'
raw={A:b'alpha shared proof\n'+b'x'*(17000-19)}
raw[B]=raw[A]
raw[C]=b'gamma unique proof\n'+b'y'*(80-19)
wires={p:data['material/wire-'+k+'.json'].decode() for p,k in zip(raw,'abc',strict=True)}
old_m06=json.loads(data['material/old-same-wire-proof.json'])
env,grant,sources=verify_description(auth,project=T['project'],task_id=T['id'])
assert all((blob(raw[s.path]),digest(raw[s.path]))==(s.blob_oid,s.sha256) for s in sources)
profile=data['material/profile.json']; gate=ProfileGate(preflight,profile)
gate.assert_pinned()
assert json.loads(profile)['m06_citation_blob']==pins['tools/m06_l10_native_find_dev.py']
opts={'project':T['project'],'task_id':T['id']}
plan=preflight.query_plan(auth,**opts)
planned=preflight.observation_plan(plan,auth,verified_source_bytes=raw,**opts)
compat=encoded({**planned,'envelope_sha256':digest(auth.envelope)})
expected_fence=digest(encoded({'fence_sha256':T['fence_sha256'],'compatibility_sha256':digest(compat)}))
assert expected_fence=='cbfe8e47bdb56f287ef7da466ebc39cc5fc985bf08a2855c51466bb6405d456a'
assert digest(compat)=='c1497dbd9f6fb30014313336bfa8af8d898f923de2120140304b69c7d35ba6ee'
assert len(archive['observations'])==planned['observations']==8
assert [e['path'] for e in archive['observations'][:5]]==[A,A,B,B,C]
assert f'PROFILED_FENCE {expected_fence} COMPATIBILITY {digest(compat)}'.encode() in trace
assert old_m06['fence_sha256']==archive['fence_sha256']==T['fence_sha256']
assert 'profiled_fence_sha256' not in old_m06
assert {s.path for s in sources}==wires.keys()
for f,i in [('project','project'),('task_id','task_id'),('commit','subject_commit'),
            ('request_digest','request_digest'),('objective_version','objective_version'),('envelope_sha256','envelope_sha256')]:
    assert archive[f]==old_m06[i]
packet0=archive|{'wires':wires}
expected_event=T|{'profiled_fence_sha256':expected_fence,'compatibility_sha256':digest(compat),
                  'compatibility':json.loads(compat)}
route={'expected_profiled_fence':expected_fence,**opts}
class GuardedFixture:
    """Synthetic controller boundary. No Store constructor, Git, dispatcher or finish."""
    def __init__(self):
        self.auth=auth
        self.com=E['commit']
        self.active=True
        self.marker=_D04_ROW_INTENT
        self.event=encoded(expected_event).decode()
        self.trace=[]
        self.exports=[]
        self.base_origin={'kind':'git-synthetic','commit':E['commit'],'manifest_blob':v['root_task_manifest_blob'],
                          'source_name':C,'source_blob':dict(grant.sources)[C],'source_sha':digest(raw[C])}
        lease={k:T[k] for k in ('id','project','owner','generation')}
        self.scope=LeaseScope(self,T['id'],T['project'],T['owner'],T['generation'])
        descriptor=Admission(self.resolve,auth,grant,sources,tuple(sorted(self.base_origin.items())),
                             self,self,T['id'],T['owner'],T['objective_version'],threading.get_ident(),
                             gate,compat)
        self.db=self
        self.bound=Bound(descriptor,self.scope,lease)
        # Reconstruct the profiled proof as input to a *consumer* only, not a second handoff.
        assert self.bound.describe()['profiled_fence_sha256']==expected_fence
    def resolve(self,project,task):
        assert (project,task)==(T['project'],T['id'])
        return self.auth
    def head(self):return self.com
    def provenance(self,id):
        assert id==T['id']
        return dict(self.base_origin)
    def execute(self,query,args):
        assert query=='SELECT detail FROM events WHERE task_id=? AND kind=?' and args==(T['id'],BIND_EVENT)
        return types.SimpleNamespace(fetchall=lambda:[{'detail':self.event}])
    def _active(self,lease,now):
        need(self.active and all(lease[k]==T[k] for k in ('id','owner','generation','project')),'BUNDLE_REVOKED')
        return {'project':T['project'],'reason':self.marker}
    def _scope_active(self,key,now):
        need(self.active and key=={k:T[k] for k in ('id','owner','generation')},'FIXTURE_NOT_ACTIVE')
        return {'project':T['project']}
    def guard(self,g,p):
        need(g is grant and p in raw,'M06_REVIEW_SOURCE_SCOPE')
        self.bound.assert_current()
        return True
    def review(self,packet=packet0,*,before_export=lambda f:None):
        need(not self.exports,'M06_DUPLICATE_PROFILED_REVIEW_EXPORT')
        _,meta,actual_compat,ordered=binding(self.bound,auth,**route)
        need(meta['profiled_fence_sha256']==expected_fence and actual_compat==digest(compat),
             'M06_PROFILED_BINDING_DRIFT')
        need(packet.get('profiled_fence_sha256')==expected_fence and packet.get('compatibility_sha256')==actual_compat
             and packet.get('profile_sha256')==D04_PROFILE_SHA256,'M06_PROFILED_SUBJECT')
        need(packet.get('observations')==ordered and packet.get('observed_read_count')==len(ordered),
             'M06_OBSERVATIONS_MISMATCH')
        needed=[r['path'] for r in archive['sources']]
        need([r['path'] for r in packet['sources']]==needed,'M06_REVIEW_SET_MISMATCH')
        records=[]
        for s in sources:
            self.guard(grant,s.path)
            select={'project':T['project'],'task_id':T['id'],'commit':E['commit'],'path':s.path,
                    'profiled_fence_sha256':expected_fence}
            received=select_current_projection(packet,self.bound,auth,selection=select,expected_profiled_fence=expected_fence)
            need(received['status']=='ONE_LOCAL_FIXTURE_PROJECTION' and received['authority_granted'] is False and
                 received['task_finish']=='NOT_EXECUTED','M06_RECEIVED_PROJECTION_POLICY')
            wire=received['projection'];wire_dict=json.loads(wire)
            # Proof pages are independently reconstructed from pinned synthetic bytes, not from wire excerpts.
            doc=pinned_document_from_bytes(grant,s.path,s.blob_oid,raw[s.path])
            pages=[document_page(doc,i) for i in range(len(doc.segments))]
            cite=verify_find_many_receipt(grant,s.path,list(s.queries),s.queries[0],
                   raw[s.path].splitlines()[0].decode(),pages,wire_dict,self.guard)
            need(cite['scope']=='BOUND_TEXT_ONLY' and cite['claim_status']=='UNKNOWN' and
                 cite['authority_granted'] is False and cite['model_coverage']=='EXCERPTS_ONLY',
                 'M06_CITATION_POLICY')
            r=next(r for r in archive['sources'] if r['path']==s.path)
            text_proof={'path':s.path,'blob':s.blob_oid,'source_sha256':s.sha256,
                        'path_request_sha256':r['request_sha256'],'raw_wire_sha256':digest(wire.encode()),
                        'wire_sha256':digest(encoded(wire_dict)),'citation_sha256':digest(encoded(cite))}
            need(text_proof['raw_wire_sha256']==r['wire_sha256'] and text_proof['wire_sha256']==r['canonical_sha256'],
                 'M06_WIRE_CUSTODY_BREAK')
            self.trace.append(s.path)
            records.append({**text_proof,'profiled_text_sha256':digest(encoded({
                          'profiled_fence_sha256':expected_fence,'compatibility_sha256':actual_compat,**text_proof}))})
        before_export(self)
        self.bound.assert_current()
        self.exports.append(records)
        return {'schema':'D04-M06-PROFILED-TEXT-EVIDENCE/1',
                'status':'ARCHIVED_PROFILED_D04_TEXT_REVIEWED_NO_LIVE_CLEARANCE',
                'project':T['project'],'task_id':T['id'],'owner':T['owner'],'generation':T['generation'],
                'subject_commit':E['commit'],'objective_version':T['objective_version'],
                'request_digest':E['request_digest'],'envelope_sha256':T['envelope_sha256'],
                'profile_sha256':D04_PROFILE_SHA256,'fence_sha256':T['fence_sha256'],
                'compatibility_sha256':actual_compat,'profiled_fence_sha256':expected_fence,
                'observations_sha256':digest(encoded(ordered)),'profiled_handoff_blob':pins['material/profiled-handoff.json'],
                'profiled_handoff_sha256':digest(data['material/profiled-handoff.json']),
                'paths':records,'current_live_fence':'NOT_OBSERVED','claim':'UNKNOWN','task_finish':'NOT_EXECUTED',
                'authority_granted':False}
cases=[]
def refuses(name,expected,fn):
    try:fn()
    except Refusal as e:
        assert str(e)==expected,(name,expected,str(e))
        cases.append(name)
        print('REFUSED',name,str(e),flush=True)
    else:raise AssertionError(name)
x=GuardedFixture()
out=x.review()
assert x.trace==[A,B,C] and len(x.exports)==1
# Same source and contextual quote content, but a new review artifact bound to the exact profiled archive.
assert [r['citation_sha256'] for r in out['paths']]==[r['citation_sha256'] for r in old_m06['paths']]
assert [r['raw_wire_sha256'] for r in out['paths']]==[r['raw_wire_sha256'] for r in old_m06['paths']]
assert len(set(r['profiled_text_sha256'] for r in out['paths']))==3
print('PROFILED_REVIEW',encoded(out).decode(),flush=True)
refuses('no_second_review_export','M06_DUPLICATE_PROFILED_REVIEW_EXPORT',x.review)
refuses('previous_review_is_not_profiled_handoff','M06_PROFILED_SUBJECT',lambda:GuardedFixture().review(old_m06))
refuses('old_fence_even_with_current_wires','M06_PROFILED_SUBJECT',lambda:GuardedFixture().review(
         packet0|{'profiled_fence_sha256':T['fence_sha256']}))
refuses('same_count_wrong_order','M06_OBSERVATIONS_MISMATCH',lambda:GuardedFixture().review(
         packet0|{'observations':list(reversed(packet0['observations']))}))
refuses('only_two_documents','M06_REVIEW_SET_MISMATCH',lambda:GuardedFixture().review(
         packet0|{'sources':packet0['sources'][:2]}))
x=GuardedFixture();x.event=encoded(T).decode()
refuses('restored_legacy_event_only','BUNDLE_DURABLE_HANDOFF_INVALID',x.review)
assert not x.trace and not x.exports
x=GuardedFixture();x.marker=None
refuses('new_profile_event_but_row_marker_missing','BUNDLE_DURABLE_HANDOFF_INVALID',x.review)
assert not x.trace and not x.exports
x=GuardedFixture();persist=preflight.PROFILE["max_observations"];preflight.PROFILE["max_observations"]=129
try:refuses('profile_changed_after_receipt','BUNDLE_PROFILE_CHANGED',x.review)
finally:preflight.PROFILE["max_observations"]=persist
x=GuardedFixture()
def revoke(f):f.active=False
refuses('late_stop_before_profiled_review_export','BUNDLE_REVOKED',lambda:x.review(before_export=revoke))
assert x.trace==[A,B,C] and not x.exports
x=GuardedFixture()
def revision(f):f.auth=Authorization(auth.request,encoded(E|{'objective_version':2}))
refuses('late_revision_cut_preserves_active_lease_only','BUNDLE_AUTHORIZATION_CHANGED',
        lambda:x.review(before_export=revision))
assert x.scope.is_running() is True and x.trace==[A,B,C] and not x.exports
assert len(cases)==10
check()
print('RESULT 3_CITATIONS_WITH_PROFILED_ARCHIVE 10_REFUSALS PINS_AFTER',len(pins),'NO_LIVE_BAIL NO_FINISH',flush=True)
