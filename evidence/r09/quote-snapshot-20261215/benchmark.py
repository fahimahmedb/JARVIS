import sys, types, hashlib, re, dataclasses, pathlib, time, statistics, json, tracemalloc, platform, os, itertools, random
from urllib.parse import urlsplit
from dataclasses import dataclass
P=pathlib.Path('.')
def fnv(b):
 h=2166136261
 for c in b: h=((h^c)*16777619)&0xffffffff
 return f'{h:08x}'
def gitsha(b): return hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()
base=(P/'receipt.py').read_text(); assert gitsha(base.encode())=='c6dad37397d7aa2853b3b05822baff6bb5d619f8'
assert fnv((P/'guard.part').read_bytes())=='85a4d66c';assert fnv((P/'native.part').read_bytes())=='3ccb5106'
# The native loading/manifest machinery is not timed: inject exact function excerpts; actual guard checks remain intact.
class Refusal(RuntimeError): pass
class GuardRefusal(ValueError): pass
def require(ok,reason):
 if not ok: raise GuardRefusal(reason)
native=types.ModuleType('native'); native.re=re;exec(compile((P/'native.part').read_text(),'native.part','exec'),native.__dict__)
guard=types.ModuleType('tools.recovered_skill_guards');guard.__dict__.update(dataclass=dataclass,require=require,Refusal=GuardRefusal,re=re,hashlib=hashlib,urlsplit=urlsplit,_load=lambda name:native)
exec(compile((P/'guard.part').read_text(),'guard.part','exec'),guard.__dict__)
for name in ['jarvis','jarvis.core','jarvis.memory','tools']:sys.modules[name]=types.ModuleType(name)
sys.modules['jarvis.core'].Refusal=Refusal
sys.modules['jarvis.memory'].GitMemory=object;sys.modules['jarvis.memory'].DocumentGrant=object
sys.modules['tools.recovered_skill_guards']=guard
old='    raw = "".join(seg.text for seg in doc.segments).encode("utf-8")\n';dec='    text = raw.decode("utf-8")\n'
assert base.count(old)==base.count(dec)==1
retain=base.replace(old,'    text = "".join(seg.text for seg in doc.segments)\n    raw = text.encode("utf-8")\n').replace(dec,'')
rejoin=base.replace(dec,'    text = "".join(seg.text for seg in doc.segments)\n')
mods={}
for name,source in [('baseline',base),('retain',retain),('rejoin',rejoin)]:
 (P/(name+'.py')).write_text(source)
 m=types.ModuleType(name);exec(compile(source,name+'.py','exec'),m.__dict__);mods[name]=m
@dataclass(frozen=True)
class Seg: text:str
@dataclass(frozen=True)
class Doc:
 project:str;commit:str;path:str;blob:str;sha256:str;segments:tuple
class Memory:
 def __init__(self,doc,deny=False):self.doc=doc;self.deny=deny;self.trace=[]
 def read_document(self,g,p):self.trace.append('read');return self.doc
 def assert_current(self,d):
  self.trace.append('current');assert d is self.doc
  if self.deny:raise Refusal('REVOKED_FIXTURE')
Q='unique citation target'
def document(t,wrong=False):
 b=t.encode('utf-8','surrogatepass');segs=[];start=0
 # canonical byte boundary where possible, synthetic malformed text remains a separate adversarial case
 while start<len(b):
  end=min(start+16384,len(b))
  while end<len(b) and b[end]&0xc0==0x80:end-=1
  segs.append(Seg(b[start:end].decode('utf-8','surrogatepass')));start=end
 return Doc('fixture','1'*40,'receipt.md',gitsha(b),'0'*64 if wrong else hashlib.sha256(b).hexdigest(),tuple(segs))
def invoke(m,doc,q,deny=False):
 mem=Memory(doc,deny)
 try:r=('OK',m.inspect_receipt(mem,object(),'receipt.md',q))
 except Exception as e:r=('ERR',type(e).__name__,str(e))
 return r,mem.trace
cases=[('plain',Q+'\n',Q,False,False),('ambiguous',Q+'\n'+Q,Q,False,False),('absent','other line here',Q,False,False),('normalized-only',Q.upper(),Q,False,False),('markdown-url-only','[safe label](https://example.test/unique citation target)',Q,False,False),('markdown-url-valid','[safe label](https://example.test/unique_citation_target)\n'+Q,Q,False,False),('normalized-empty','* _ `','* _ `',False,False),('embedded-markdown','**'+Q+'**',Q,False,False),('crlf','first line\r\n'+Q+'\r\n',Q,False,False),('unicode','é漢🙂\n'+Q+'\n',Q,False,False),('overlap','abc abc abc abc','abc abc abc',False,False),('longcontext','x'*4096+Q,Q,False,False),('longcontextutf8','é'*2200+Q,Q,False,False),('digest',Q,Q,True,False),('revoked',Q,Q,False,True),('empty','',Q,False,False),('newline',Q,'unique\ncitation target',False,False),('surrogate','x\ud800'+Q,Q,False,False),('cut','a'*16375+'\n'+Q,Q,False,False),('nonliteral','unique **citation** target',Q,False,False),('short',Q,'unique',False,False),('badtype',Q,7,False,False)]
# Deterministic generated variants include exact, repeated, changed case, and odd Unicode separators.
rng=random.Random(920261215)
for i in range(120):
 p=rng.choice(['x','é','漢','🙂','*','[label](https://x.test)','\u2028','\r\n',' ']);t=p*rng.randrange(0,200)+'\n'+Q+'\n'+p*rng.randrange(0,200)
 q=rng.choice([Q,Q.upper(),'missing words here',Q+'\n',Q+' extra'])
 if i%7==0:t+='\n'+Q
 cases.append((f'generated-{i}',t,q,i%13==0,i%11==0))
results=[]
for name,t,q,wrong,deny in cases:
 d=document(t,wrong); vals={k:invoke(m,d,q,deny) for k,m in mods.items()};assert vals['baseline']==vals['retain']==vals['rejoin'],(name,vals);results.append({'case':name,'result':vals['baseline'][0][0], 'trace':vals['baseline'][1], 'reason':vals['baseline'][0][2] if vals['baseline'][0][0]=='ERR' else None})
# Counterexample to a second read of segments: an injected guard changes doc between the two reads. This is not a native exploit or claim about frozen production docs.
def mutate_check(mod):
 d=document(Q); original=mod.verify_bound_quote
 def changing(*a,**kw):
  result=original(*a,**kw);object.__setattr__(d,'segments',(Seg('altered content only'),));return result
 mod.verify_bound_quote=changing
 try:return invoke(mod,d,Q)
 finally:mod.verify_bound_quote=original
mutation={k:mutate_check(v) for k,v in mods.items()};assert mutation['baseline']==mutation['retain'] and mutation['rejoin']!=mutation['baseline']
# Counterexample: exact substring alone is insufficient for the current upstream guard (normalization may erase quote).
assert Q in Q and native.quote_in_evidence('* _ `','* _ `') is False
# Criteria declared before timing: parity, no weaker checks; for an adoption suggestion at least 5% AND 0.5 ms median gain on >= half of six 512 KiB/1 MiB profiles, with <=5% peak alloc overhead there. Otherwise PARK. Not a product threshold.
profiles=[]
for kind,line in [('ascii','ordinary alpha beta gamma delta text for baseline.\n'),('unicode','é漢🙂 texte unicode avec des mots distincts.\n'),('markdown','[label](https://fixture.invalid/path) **alpha** `beta` delta.\n')]:
 for target in [16384,131072,524288,1048576]:
  t=(line*((target-len(Q.encode())-1)//len(line.encode())))+Q+'\n';d=document(t);assert invoke(mods['baseline'],d,Q)[0][0]=='OK';profiles.append((kind,target,d))
bench=[]
for kind,target,d in profiles:
 for m in mods.values():invoke(m,d,Q)
 values={k:[] for k in mods}; pairs=[]
 for seq in list(itertools.permutations(mods))*2:
  row={}
  for k in seq:
   t=time.perf_counter_ns(); result=invoke(mods[k],d,Q);elapsed=time.perf_counter_ns()-t;assert result[0][0]=='OK';values[k].append(elapsed);row[k]=elapsed
  pairs.append(row)
 peaks={}
 for k,m in mods.items():
  p=[]
  for _ in range(3):
   tracemalloc.start(); result=invoke(m,d,Q);p.append(tracemalloc.get_traced_memory()[1]);tracemalloc.stop();assert result[0][0]=='OK'
  peaks[k]=int(statistics.median(p))
 med={k:statistics.median(v) for k,v in values.items()}
 bench.append(dict(kind=kind,bytes=target,actual=sum(len(s.text.encode()) for s in d.segments),med_ns=med,min_ns={k:min(v) for k,v in values.items()},max_ns={k:max(v) for k,v in values.items()},peaks=peaks,pairs=pairs))
 print(kind,target,{k:round(v/1e6,3) for k,v in med.items()},peaks,flush=True)
report={'env':{'python':sys.version,'platform':platform.platform(),'pid':os.getpid()},'source':{'receipt':gitsha(base.encode()),'retain':gitsha(retain.encode()),'rejoin':gitsha(rejoin.encode()),'guard_excerpt_fnv':fnv((P/'guard.part').read_bytes()),'native_excerpt_fnv':fnv((P/'native.part').read_bytes())},'functional':results,'mutation':{k:[v[0][0],v[1]] for k,v in mutation.items()},'benchmark':bench,'criteria':'same result/error and guard trace; >=5% and >=0.5ms median in >=3/6 large profiles and <=5% peak growth all large profiles; local threshold only','scope':'full inspect_receipt function; fixture memory with read/current, exact native normalization and guard excerpts, loader mocked; no actual native runtime, Git read, M06 coverage, Oracle, model or mission.'}
(P/'result.json').write_text(json.dumps(report,indent=2,ensure_ascii=True)+'\n');print('PASS',len(results),'functional profiles, mutation challenge,',len(bench)*12,'triplets',flush=True)
