"""DEV only: mixed PAGE/FIND ordering at 128 synthetic GETs.
Materialize the pinned files beside this script; no external transport.
Reuse fixture definitions, not historical test bodies.
"""
import ast
import base64
import copy
import hashlib
import platform
import sys
from pathlib import Path
from collections import Counter

ROOT=Path(__file__).resolve().parent
PINS={
    "jarvis/__init__.py":"0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51",
    "jarvis/core.py":"c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601",
    "jarvis/model.py":"7bb5dae15b35432b3efdf552f57cdeb5cb0722b4",
    "jarvis/memory.py":"74fe8113f3512d58450d3342d33ed8cdaebd8d56",
    "jarvis/github_document.py":"2f217d42895268b0c5db85541fe0c1342349d387",
    "jarvis/hermes_document.py":"c23e7d688a330862a7617a2e52765e6b1a83c19a",
    "fixture_cache.py":"4ebcb71b6127f3a4687125b3ef01bb47892de6da",
    "fixture_pages.py":"d36d3d54ffd254d45b905cc1fb9a87806c782e5e",
}
for name,expected in PINS.items():
    raw=(ROOT/name).read_bytes()
    actual=hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()
    assert actual==expected,(name,actual,expected)
    print("PIN",name,actual,flush=True)
def audit(event,args):
    if event.startswith("socket.") or event in {"subprocess.Popen","os.system","os.exec","os.posix_spawn"}:
        raise RuntimeError("external effect refused by witness audit hook")
sys.addaudithook(audit)
sys.path.insert(0,str(ROOT))
from jarvis.memory import DocumentGrant, DOCUMENT_SEGMENT_BYTES
from jarvis.github_document import GitHubDocumentReader
from jarvis.hermes_document import document_result
S=DOCUMENT_SEGMENT_BYTES
assert S==16384
def extract(file,names):
    tree=ast.parse((ROOT/file).read_text(encoding="utf-8"))
    nodes=[]
    for node in tree.body:
        if isinstance(node,(ast.FunctionDef,ast.ClassDef)) and node.name in names:
            nodes.append(node)
        elif isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id in names for t in node.targets):
            nodes.append(node)
    assert len(nodes)==len(names),(file,len(nodes),names)
    exec(compile(ast.Module(body=nodes,type_ignores=[]),file,"exec"),globals())
extract("fixture_pages.py",{"adversarial_utf8"})
extract("fixture_cache.py",{"OTHER","PREFIX","git_oid","BudgetRefused","SyntheticGit"})
documents={path:bytes([65+i])*size for i,(path,size) in enumerate(OTHER)}
documents["ETAT.md"]=adversarial_utf8(661023)
def case(name,search_first):
    fake=SyntheticGit(documents)
    reader=GitHubDocumentReader("fixture/project","synthetic-p",fake.get,
                               cache_verified_trees=True,cache_verified_documents=True)
    pages={p:[] for p in documents}
    searches=[]
    def request(path,**args):
        return document_result(fake.grant,{"path":path,"commit":fake.commit,**args},
                               reader.read_document,lambda:True)
    def search():
        for i,path in enumerate(documents):
            row=request(path,find="a" if path=="ETAT.md" else chr(65+i))
            assert row["controller_coverage"]=="COMPLETE_VERIFIED"
            assert row["model_coverage"]=="EXCERPTS_ONLY"
            searches.append(path)
    def walk():
        for path,raw in documents.items():
            n=41 if path=="ETAT.md" else 1
            for i in range(n):
                row=request(path,index=i)
                assert row["index"]==i and row["segment_count"]==n
                pages[path].append(row["text"].encode("utf-8"))
            assert b"".join(pages[path])==raw
    refused=False
    try:
        if search_first:
            search();walk()
        else:
            walk();search()
    except BudgetRefused:
        refused=True
    count=sum(map(len,pages.values()))
    exact=sum(b"".join(pages[p])==raw for p,raw in documents.items())
    calls=Counter(x.split("/")[0] for x in fake.calls)
    assert refused and fake.refused==1 and len(fake.calls)==128
    assert calls["trees"]==calls["blobs"]==calls["commits"]==7 and calls["ref"]==107
    assert (count,len(searches),exact)==((46,7,6) if search_first else (47,6,7))
    print("PASS",name,"pages",count,"searches",len(searches),"exact_docs",exact,
          "GET",len(fake.calls),"refused",fake.refused,"counts",dict(calls),flush=True)
print("Python",platform.python_version(),platform.system(),platform.machine(),flush=True)
case("mandatory_pages_first",False)
case("optional_search_first",True)
print("PASS_SCOPE_MIXED_BUDGET_ORDER_2_OF_2; synthetic GET only; no live admission",flush=True)
