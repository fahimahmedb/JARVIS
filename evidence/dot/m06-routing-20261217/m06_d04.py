# D04-v1 M06: synthetic per-path citation. No dispatch, registry, model or live repository.
# Input: an object set from git show 0368c7cc2661c09f43cd033e37a2e78dff332b5b:<path>
# for jarvis/* and 282082a2888d10457f11be44f089ce669499c860:<path> for tools/* and deploy/*.
# stdin form: split the dict {path: utf8_text} into two, JSON each, zlib, b64, one per line.
# Or run in a private folder staging only the 12 exact files: python3 -I -S -B m06_d04.py .
import base64, json, zlib, hashlib, sys, pathlib, importlib.machinery, types, os, copy
pins = dict([["jarvis/__init__.py","0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51"],["jarvis/core.py","c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601"],["jarvis/model.py","7bb5dae15b35432b3efdf552f57cdeb5cb0722b4"],["jarvis/memory.py","74fe8113f3512d58450d3342d33ed8cdaebd8d56"],["jarvis/hermes_document.py","0fb21b03a364f84774ef4c25f3697fefb11547b9"],["tools/m06_l10_native_find_dev.py","b378c99e4814f1982f9f681756fd27730f98653a"],["tools/m06_l10_transferred_receipt_dev.py","e494599e204e6dbd5f1a30ae8210a467f2412a6a"],["tools/m06_l10_receipt_dev.py","c6dad37397d7aa2853b3b05822baff6bb5d619f8"],["tools/recovered_skill_guards.py","33bf7ffaeac5e7147f5584022d64919c3bed4c21"],["deploy/hermes/upstream-reference/MANIFEST.json","f74b68036915ae1d359068860e4eebada03d9fe6"],["deploy/hermes/upstream-reference/skills/research/grounded-citations/scripts/sources.py","e824ef56bb7b4092e82c80af9cac0c957abd2caf"],["deploy/hermes/upstream-reference/skills/research/grounded-citations/scripts/_hermes_home.py","072f4680c4fdf8059ca68c7930f303023ee92411"]])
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
root = pathlib.Path('/__jarvis_d04_virtual__' if mem else sys.argv[1]).resolve()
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
def module(name,src=None,package=False):
    m=types.ModuleType(name)
    m.__package__=name if package else name.rpartition('.')[0]
    if package:m.__path__=[]
    sys.modules[name]=m
    if src is not None:
        m.__file__=str(root/src)
        exec(compile(data[src],m.__file__,'exec'),m.__dict__)
module('jarvis','jarvis/__init__.py',True)
module('tools',package=True)
module('_hermes_home',next(p for p in pins if p.endswith('/_hermes_home.py')))
for m in ('jarvis.core','jarvis.model','jarvis.memory','jarvis.hermes_document','tools.recovered_skill_guards',
          'tools.m06_l10_receipt_dev','tools.m06_l10_transferred_receipt_dev','tools.m06_l10_native_find_dev'):
    module(m,m.replace('.','/')+'.py')
from jarvis.core import Refusal,canonical,digest
from jarvis.memory import DocumentGrant,document_page,pinned_document_from_bytes
from jarvis.hermes_document import document_result,_checked_projection
from tools.m06_l10_native_find_dev import verify_find_many_receipt
A,B,C='docs/a.txt','evidence/b.txt','brief.txt'
raw={A:b'alpha shared proof\n'+b'x'*(17000-19), C:b'gamma unique proof\n'+b'y'*(80-19)}
raw[B]=raw[A]
Q={A:['alpha','ABSENT_A'],B:['alpha','ABSENT_B'],C:['gamma','ABSENT_C']}
g=DocumentGrant('fixture-m04','1'*40,tuple((p,blob(raw[p])) for p in (A,B,C)))
assert len(g.sources)==3 and len(set(dict(g.sources).values()))==2
assert blob(raw[A])==blob(raw[B])=='6ef9325846fb3a0992fc1e061ad678f3b42c6e37'
def read(grant,p):
    assert grant is g
    return pinned_document_from_bytes(grant,p,blob(raw[p]),raw[p])
def current(grant,p):
    return grant is g and p in raw
def produce(p):
    args=dict(path=p,commit=g.commit,find_many=Q[p])
    return json.loads(_checked_projection(g,args,document_result(g,args,read,lambda:True)))
wire={p:produce(p) for p in (A,B,C)}
sha=[digest(canonical(wire[p]).encode()) for p in (A,B,C)]
print('FIND_MANY_SHA256',*sha,flush=True)
assert sha==['1a6d1b802b3980162ba9af356bbe98f4f2c488927fed5b90f4d853d82cd896e7','77ffe6d45e22202740a40922e65810804878e965f01a39441eef301dea6991cd','38823b0df03c0f878d251e0d3dd8b3c730ef065bb0bee9b34e17904e1d149960']
pages={p:[] for p in Q}
for p,i in ((A,0),(B,0),(A,1),(B,1),(C,0)):
    pages[p].append(document_page(read(g,p),i))
before=copy.deepcopy((g,Q,raw,wire,pages))
def verify(p,**changes):
    args={'grant':g,'path':p,'queries':Q[p],'query':Q[p][0],'quote':raw[p].splitlines()[0].decode(),
          'pages':pages[p],'search_result':wire[p],'is_current':current}
    return verify_find_many_receipt(**(args|changes))
rc={}
for p in (A,B,C):
    assert [s['matching_lines'] for s in wire[p]['searches']]==[1,0]
    r=rc[p]=verify(p)
    assert (r['project'],r['commit'],r['path'],r['blob'])==(g.project,g.commit,p,blob(raw[p]))
    assert r['line']==1 and r['context']==r['quote']==raw[p].splitlines()[0].decode()
    assert r['scope']=='BOUND_TEXT_ONLY' and r['claim_status']=='UNKNOWN' and r['authority_granted'] is False
    assert r['verified_search_query']==Q[p][0] and r['verified_batch_query_count']==2
    assert r['model_coverage']=='EXCERPTS_ONLY' and r['controller_coverage']=='COMPLETE_VERIFIED'
    assert r['quote_visible_in_verified_excerpt'] is True
    print('BOUND',p,digest(canonical(r).encode()),flush=True)
assert rc[A]['url']!=rc[B]['url'] and rc[A]['text_sha256']==rc[B]['text_sha256'] and rc[A]['quote']==rc[B]['quote']
assert len({r['url'] for r in rc.values()})==3
def reject(tag,reason,**changes):
    try: verify(B,**changes)
    except Refusal as e:
        assert str(e)==reason,(tag,str(e),reason)
        print('REFUSED',tag,reason,flush=True)
    else: raise AssertionError(tag)
reject('A_pages_for_B','DOCUMENT_COVERAGE_SCOPE',pages=pages[A])
reject('A_wire_for_B','FIND_RESULT_MISMATCH',search_result=wire[A])
relabeled=wire[A]|{'path':B}
reject('A_searches_labeled_B','FIND_RESULT_MISMATCH',search_result=relabeled)
reject('B_query_order','FIND_RESULT_MISMATCH',queries=Q[B][::-1])
reject('negative_literal','QUOTE_NOT_IN_RETURNED_EXCERPTS',query='ABSENT_B')
reject('B_incomplete','DOCUMENT_COVERAGE_COUNT',pages=pages[B][:1])
reject('B_revoked','TRANSFER_AUTHORITY_NOT_CURRENT',is_current=lambda grant,p:False)
zero=copy.deepcopy(wire[B])
zero['searches'][0].update(matching_lines=0,shown=0,omitted=0,matches=[])
assert json.loads(_checked_projection(g,dict(path=B,commit=g.commit,find_many=Q[B]),zero))==zero
reject('false_zero_shape_only','FIND_RESULT_MISMATCH',search_result=zero)
# Boundary: equality of delivered receipts alone does not prove which batch was requested.
with_A_queries=verify(B,queries=Q[A],search_result=relabeled)
assert with_A_queries==rc[B]
print('BOUNDARY', 'identical_B_receipt_if_request_and_response_both_changed',flush=True)
assert (g,Q,raw,wire,pages)==before
check()
print('PINS_AFTER',len(pins),'3_BOUND 8_REFUSED 1_RECEIPT_LIMIT MODEL=NONE CLAIM=UNKNOWN AUTHORITY=FALSE')
