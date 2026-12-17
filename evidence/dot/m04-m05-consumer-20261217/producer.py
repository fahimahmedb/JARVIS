"""D04-v1. Offline evidence only; no project admission or live transport.
Python -ISB. Pass pinned main checkout as argument, or --source-stdin
for a JSON mapping {module: [blob_sha1, exact_utf8_source]}.
"""
from pathlib import Path
from contextlib import contextmanager
from types import SimpleNamespace
import hashlib
import json
import sys
import types

PINS={
    "jarvis": [
        "jarvis/__init__.py",
        "0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51"
    ],
    "jarvis.core": [
        "jarvis/core.py",
        "c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601"
    ],
    "jarvis.model": [
        "jarvis/model.py",
        "7bb5dae15b35432b3efdf552f57cdeb5cb0722b4"
    ],
    "jarvis.memory": [
        "jarvis/memory.py",
        "74fe8113f3512d58450d3342d33ed8cdaebd8d56"
    ],
    "jarvis.hermes_document": [
        "jarvis/hermes_document.py",
        "e77afaed5b0722eb708af82a577d1851cda19d8b"
    ],
    "double": [
        "tests/test_m04_projection_controller.py",
        "c866f6f65bff21f01abed3d7513b81d9db1de047"
    ]
}

if not __debug__:
    raise RuntimeError("Run without -O: assertions are part of the oracle")
if len(sys.argv)!=2:
    raise SystemExit("producer.py <main-checkout | --source-stdin>")
if sys.argv[1]=="--source-stdin":
    DATA=json.load(sys.stdin)
else:
    root=Path(sys.argv[1])
    DATA={name:[oid,(root/path).read_bytes().decode("utf-8")] for name,(path,oid) in PINS.items()}
assert DATA.keys()==PINS.keys()
def blob(raw):
    return hashlib.sha1(f'blob {len(raw)}\0'.encode()+raw).hexdigest()
def sha(raw):
    return hashlib.sha256(raw).hexdigest()
def verified(name):
    oid,raw=DATA[name]
    assert blob(raw.encode())==oid==PINS[name][1],(name,oid)
    return raw
for name in ('jarvis','jarvis.core','jarvis.model','jarvis.memory','jarvis.hermes_document'):
    m=types.ModuleType(name)
    m.__package__='jarvis'
    if name=='jarvis':m.__path__=[]
    sys.modules[name]=m
    exec(compile(verified(name),name,"exec"),m.__dict__)
from jarvis.memory import DocumentGrant,pinned_document_from_bytes,verify_document_pages,document_matches
from jarvis.hermes_document import bind_document_tool,document_result,_checked_projection,TOOL_NAME
from jarvis.core import Refusal
source=verified("double")
exec(compile("\n".join(source.splitlines()[17:61]),"tests/test_m04_projection_controller.py:18-61","exec"))
commit="1"*40
a=b'alpha shared proof\n'+b'x'*(17000-19)
c=b'gamma unique proof\n'+b'y'*(80-19)
assert (len(a),len(c))==(17000,80)
paths=['docs/a.txt','evidence/b.txt','brief.txt']
raws=dict(zip(paths,[a,a,c]))
grant=DocumentGrant("fixture-m04",commit,tuple((p,blob(raw)) for p,raw in raws.items()))
queries=[["alpha","ABSENT_A"],["alpha","ABSENT_B"],["gamma","ABSENT_C"]]
args=[{"path":p,"commit":commit,"find_many":q} for p,q in zip(paths,queries)]
reads=[]
active=True
def running():return active
def reader(g,p):
    assert g==grant
    reads.append(p)
    return pinned_document_from_bytes(g,p,dict(g.sources)[p],raws[p])
def project(g,args):
    return document_result(g,args,reader,running)
native=NativeDouble()
scope='/m05-synthetic-session'
refused='{"error":"DOCUMENT_READ_REFUSED"}'
wires=[]
with bind_document_tool(native,scope=scope,grant=grant,result_reader=project,is_running=running):
    entry=native.get_entry(TOOL_NAME)
    pages={p:[] for p in paths}
    for path,index in [(paths[0],0),(paths[1],0),(paths[0],1),(paths[1],1),(paths[2],0)]:
        row=json.loads(entry.handler({"path":path,"commit":commit,"index":index}))
        assert (row["path"],row["index"],row["source_blob"])==(path,index,blob(raws[path]))
        pages[path].append(row)
    verified_docs={p:verify_document_pages(grant,p,pages[p]) for p in paths}
    assert all("".join(s.text for s in verified_docs[p].segments).encode()==raws[p] for p in paths)
    for arg in args:
        wire=entry.handler(arg)
        d=json.loads(wire)
        assert [x['query'] for x in d['searches']]==arg['find_many']
        assert d["path"]==arg["path"] and d["controller_coverage"]=="COMPLETE_VERIFIED" and d["model_coverage"]=="EXCERPTS_ONLY"
        assert [x["matching_lines"] for x in d["searches"]]==[1,0]
        assert [x["shown"] for x in d["searches"]]==[1,0]
        assert d["searches"][1]["matches"]==[] and d["searches"][1]["omitted"]==0
        assert d["source_sha256"]==sha(raws[d["path"]]) and d["source_blob"]==blob(raws[d["path"]])
        wires.append(wire)
    assert len(reads)==8
    active=False
    assert entry.handler(args[1])==refused and len(reads)==8
active=True
assert not native.entries and entry.handler(args[0])==refused and len(reads)==8
swapped=dict(json.loads(wires[0]),path=paths[1])
reversed_b=json.loads(wires[1])
reversed_b["searches"].reverse()
forged=[swapped,reversed_b]
negative=[]
for row in forged:
    try:_checked_projection(grant,args[1],row)
    except Refusal as exc: assert str(exc)=="DOCUMENT_PROJECTION_INVALID"; negative.append(str(exc))
    else: raise AssertionError("M04 accepted a different request")
assert len({json.loads(w)["source_blob"] for w in wires})==2
# These two nonconforming projections are synthetic controls, not M04 outputs.
# A real binder must not pass them to presentation, even if a callback did.
for row in forged:
    with bind_document_tool(native,scope=scope,grant=grant,
                            result_reader=lambda g,arg:row,is_running=running):
        assert native.get_entry(TOOL_NAME).handler(args[1])==refused
    assert not native.entries
# A self-consistent count is not evidence that the underlying bytes support it.
# Independent source check against the complete verified interleaved pages.
def matches_pages(row,arg):
    doc=verified_docs[arg["path"]]
    return (row["path"]==doc.path and row["commit"]==doc.commit and
            row["source_blob"]==doc.blob and row["source_sha256"]==doc.sha256 and
            row["searches"]==[document_matches(doc,q,3) for q in arg["find_many"]])
assert all(matches_pages(json.loads(w),req) for w,req in zip(wires,args,strict=True))
false_zero=json.loads(wires[1])
false_zero["searches"][0].update(matching_lines=0,shown=0,omitted=0,matches=[])
# _checked_projection explicitly checks shape and identity, not source truth.
assert json.loads(_checked_projection(grant,args[1],false_zero))==false_zero
assert not matches_pages(false_zero,args[1])
assert len(reads)==8
assert raws==dict(zip(paths,[a,a,c]))
for name in DATA:
    verified(name)

print(json.dumps({
    "python":sys.version.split()[0],
    "pins":{n:v[0] for n,v in DATA.items()},
    "fixture":{"project":grant.project,"commit":commit,"paths":paths,"queries":queries},
    "pages":5,
    "reads":len(reads),
    "stop":"REFUSED_NO_ADDITIONAL_READ",
    "cleanup":not native.entries,
    "m04_negative":negative,
    "binder_rejections":len(forged),
    "sha256":[sha(w.encode()) for w in wires],
    "sizes":[len(w.encode()) for w in wires],
    "canonical_sha256":[sha(json.dumps(json.loads(w),sort_keys=True,
                                      ensure_ascii=False,separators=(',',':')).encode())
                        for w in wires],
    "wires":wires,"variations":forged,
    "page_comparison":{"nominal":3,"false_zero":"RESULT_VS_PAGES"},
    "false_zero":false_zero
},indent=2))
