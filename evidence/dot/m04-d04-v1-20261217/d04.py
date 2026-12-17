"""D04-v1. Standalone DEV contract; no Store, external calls or live authority.
Run: python3 -I -S -B d04.py /path/to/selected-0368c7c-checkout
The --stdin option takes UTF-8 module sources as a single path->text JSON object.
Only these 5 pinned files execute. Input fixtures are purpose-built, never live.
"""
import hashlib, json, pathlib, sys, types
from copy import deepcopy

SELECTED = "0368c7cc2661c09f43cd033e37a2e78dff332b5b"
PINS = {
    "jarvis/__init__.py": "0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51",
    "jarvis/core.py": "c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601",
    "jarvis/model.py": "7bb5dae15b35432b3efdf552f57cdeb5cb0722b4",
    "jarvis/memory.py": "74fe8113f3512d58450d3342d33ed8cdaebd8d56",
    "jarvis/hermes_document.py": "0fb21b03a364f84774ef4c25f3697fefb11547b9"
}

def oid(b):
    return hashlib.sha1(f"blob {len(b)}\0".encode()+b).hexdigest()

def sha(b):
    return hashlib.sha256(b).hexdigest()

def canonical(o):
    return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf-8")

def check(cond, name):
    if not cond:
        raise AssertionError(name)

def import_selected():
    if len(sys.argv) != 2:
        raise SystemExit("Pass selected checkout root or --stdin")
    if sys.argv[1] == "--stdin":
        data = json.load(sys.stdin)
        sources = {p: data[p].encode("utf-8") for p in PINS}
    else:
        root = pathlib.Path(sys.argv[1])
        sources = {p: (root / p).read_bytes() for p in PINS}
    check({p: oid(b) for p,b in sources.items()} == PINS, "SOURCE_DRIFT")
    for path,body in sources.items():
        name = path.removesuffix(".py").replace("/", ".").removesuffix(".__init__")
        mod = types.ModuleType(name)
        mod.__file__, mod.__package__ = path, "jarvis"
        if name == "jarvis":
            mod.__path__ = []
        sys.modules[name] = mod
        exec(compile(body, path, "exec"), mod.__dict__)
    print("SOURCE", SELECTED, "PINS", len(PINS), "PYTHON", sys.version.split()[0])

import_selected()
from jarvis.core import Refusal
from jarvis.memory import (DocumentGrant, document_matches, pinned_document_from_bytes,
                           verify_document_pages)
from jarvis.hermes_document import document_result, _checked_projection

A, B, C = "docs/a.txt", "evidence/b.txt", "brief.txt"
PATHS = (A, B, C)
COMMIT = "1" * 40  # syntactic placeholder, not a GitHub commit
PROJECT = "fixture-m04"
RAW = {A: b"alpha shared proof\n" + b"x" * (17000-19),
       B: b"alpha shared proof\n" + b"x" * (17000-19),
       C: b"gamma unique proof\n" + b"y" * (80-19)}
QUERIES = {A:["alpha","ABSENT_A"], B:["alpha","ABSENT_B"], C:["gamma","ABSENT_C"]}
ORDER = ((A,0),(B,0),(A,1),(B,1),(C,0))
MANIFEST = [{"path":p, "blob_oid":oid(RAW[p]), "sha256":sha(RAW[p]),
             "queries":QUERIES[p]} for p in PATHS]
REQUEST = {"task":"D04-v1", "objective":"Observe the three distinct path-bound proofs",
           "manifest":MANIFEST}
ENVELOPE = {"project":PROJECT, "task_id":sha(b"D04-v1"), "request_origin":"fixture-only",
            "request_digest":sha(canonical(REQUEST)), "objective_version":1,
            "commit":COMMIT, "manifest_blob":oid(canonical(MANIFEST)), "sources":MANIFEST,
            "citation_policy":"require-separate-M06-review-before-finish"}
# Two separate fixture inputs, frozen before the mock observation. Not credentials.
ARCHIVE = canonical(ENVELOPE)
HELD = {"owner":"synthetic-m03", "generation":7, "id":ENVELOPE["task_id"],
        "project":PROJECT, "envelope_sha256":sha(ARCHIVE)}
FENCE = canonical(HELD)
GRANT = DocumentGrant(PROJECT,COMMIT,tuple((r["path"],r["blob_oid"]) for r in MANIFEST))

def need(ok, reason):
    if not ok:
        raise Refusal(reason)

def admitted(request, grant, lease, head, running):
    # The envelope and held fence are supplied separately by a trusted fixture.
    # No claim, renew, release or change of source set in this consumer.
    need(canonical(request)==ARCHIVE, "REQUEST")
    need(canonical(lease)==FENCE, "FENCE")
    need((grant.project, grant.commit, grant.sources)==
         (request["project"],request["commit"],
          tuple((r["path"],r["blob_oid"]) for r in request["sources"])), "SCOPE")
    need(head()==grant.commit and running() is True, "STALE")

def observe(grant=GRANT, request=ENVELOPE, lease=HELD,
            head=lambda:COMMIT, running=lambda:True, counter=None):
    admitted(request, grant, lease, head, running)
    def reader(g,path):
        if counter is not None:
            counter.append(path)
        return pinned_document_from_bytes(g,path,dict(g.sources)[path],RAW[path])
    def result(path, **what):
        args = dict(commit=grant.commit, path=path, **what)
        row = document_result(grant,args,reader,running)
        return json.loads(_checked_projection(grant,args,row))
    # Mandatory pages precede all optional searches.
    pages = [result(path,index=i) for path,i in ORDER]
    projections = [result(r["path"],find_many=r["queries"]) for r in request["sources"]]
    return pages,projections

def receive(pages, rows, grant=GRANT, request=ENVELOPE, lease=HELD,
            head=lambda:COMMIT, running=lambda:True):
    admitted(request,grant,lease,head,running)
    sources = request["sources"]
    groups = {r["path"]:[] for r in sources}
    for page in pages:
        need(page["path"] in groups, "EXTRA_PATH")
        groups[page["path"]].append(page)
    need([r["path"] for r in rows]==list(groups), "PATH_SET_OR_ORDER")
    verified = {}
    for spec in sources:
        p = spec["path"]
        doc = verify_document_pages(grant,p,groups[p])
        need(doc.sha256==spec["sha256"], "ARCHIVE_HASH")
        verified[p] = doc
    bindings = []
    for spec,row in zip(sources,rows,strict=True):
        p = spec["path"]
        # Never populate args from the returned projection.
        original = dict(path=p,commit=grant.commit,find_many=spec["queries"])
        _checked_projection(grant,original,row)
        doc = verified[p]
        need((row["source_sha256"],row["source_bytes"],row["segment_count"])==
              (doc.sha256,doc.size,len(doc.segments)), "PAGE_JOIN")
        # A shape-valid zero is not proof of absence. Use complete verified bytes.
        expected = [document_matches(doc,q,3) for q in original["find_many"]]
        need(canonical(row["searches"])==canonical(expected), "RESULT_VS_PAGES")
        bindings.append([p,doc.blob,doc.sha256,sha(canonical(row))])
    admitted(request,grant,lease,head,running)
    return {"status":"FIXTURE_ONLY_PENDING_SEPARATE_CITATION_REVIEW",
            "envelope_sha256":sha(ARCHIVE),"fence_sha256":sha(FENCE),
            "model_coverage":"EXCERPTS_ONLY","paths":bindings}

def refused(label,expected,call):
    try:
        call()
    except Refusal as e:
        check(str(e)==expected, f"{label} reason={e!r} expected={expected!r}")
        print("REFUSED",label,expected)
        return
    raise AssertionError("Unexpected acceptance: "+label)

def run():
    check([len(RAW[p]) for p in PATHS]==[17000,17000,80],"SIZES")
    check(len(set(oid(x) for x in RAW.values()))==2,"BLOB_CARDINALITY")
    pages,rows = observe()
    out = receive(pages,rows)
    check([(x["path"],x["index"]) for x in pages]==list(ORDER),"ORDER")
    check([x["path"] for x in rows]==list(PATHS),"PATHS")
    for p,r in zip(PATHS,rows,strict=True):
        block = r["searches"]
        check([q["matching_lines"] for q in block]==[1,0] and
              [q["query"] for q in block]==QUERIES[p] and
              block[0]["matches"][0]["excerpt"]==RAW[p].splitlines()[0].decode()
              and block[1]["matches"]==[], "POSITIVE_AND_ZERO")
        print("ROW", p, "CANON_SHA256", sha(canonical(r)))
    print("HANDOFF",canonical(out).decode())

    reads=[]
    single=DocumentGrant(PROJECT,COMMIT,GRANT.sources[:1])
    refused("no-widening","SCOPE",lambda:observe(grant=single,counter=reads))
    refused("source-order","SCOPE",lambda:observe(
        grant=DocumentGrant(PROJECT,COMMIT,GRANT.sources[::-1]),counter=reads))
    for k,v in (("request_origin","other"),("request_digest","0"*64),
                ("objective_version",2),("manifest_blob","2"*40),("citation_policy","skip")):
        refused(k,"REQUEST",lambda:observe(request={**ENVELOPE,k:v},counter=reads))
    for k,v in (("owner","other"),("generation",8),("id","2"*64),("project","other")):
        refused(k,"FENCE",lambda:observe(lease={**HELD,k:v},counter=reads))
    refused("head","STALE",lambda:observe(head=lambda:"2"*40,counter=reads))
    refused("revoked","STALE",lambda:observe(running=lambda:False,counter=reads))
    check(reads==[],"REFUSALS_MUST_PRECEDE_READ")
    print("PRECHECK_READER_CALLS",len(reads))
    refused("missing-page","DOCUMENT_COVERAGE_COUNT",
            lambda:receive(pages[:3]+pages[4:],rows))
    shuffled=deepcopy(pages);shuffled[1],shuffled[3]=shuffled[3],shuffled[1]
    refused("out-of-order-page","DOCUMENT_COVERAGE_OFFSETS",lambda:receive(shuffled,rows))
    collided=deepcopy(pages);collided[1]=deepcopy(pages[0])
    refused("same-blob-other-path","DOCUMENT_COVERAGE_COUNT",lambda:receive(collided,rows))
    refused("missing-path","PATH_SET_OR_ORDER",lambda:receive(pages,rows[:2]))
    crossed=deepcopy(rows);crossed[1]=dict(rows[0],path=B)
    refused("A-query-on-B","DOCUMENT_PROJECTION_INVALID",lambda:receive(pages,crossed))
    swapped=deepcopy(rows);swapped[1]["searches"].reverse()
    refused("swapped-queries","DOCUMENT_PROJECTION_INVALID",lambda:receive(pages,swapped))
    missing=deepcopy(rows);missing[1]["searches"].pop()
    refused("missing-zero","DOCUMENT_PROJECTION_INVALID",lambda:receive(pages,missing))
    drift=deepcopy(rows);drift[1]["source_sha256"]="0"*64
    refused("projection-drift","PAGE_JOIN",lambda:receive(pages,drift))
    fake=deepcopy(rows)
    fake[1]["searches"][0]=dict(fake[1]["searches"][1],query="alpha")
    _checked_projection(GRANT,dict(path=B,commit=COMMIT,find_many=QUERIES[B]),fake[1])
    print("FORM_ONLY_ACCEPTS_ZERO_WITHOUT_PAGE_COMPARISON")
    refused("false-zero","RESULT_VS_PAGES",lambda:receive(pages,fake))
    live=iter([True,False])
    refused("revoked-at-handoff","STALE",lambda:receive(pages,rows,running=lambda:next(live)))
    print("END D04-v1 DEV ONLY; no Store, no runtime, no release, no citation approval")

if __name__=="__main__":
    run()
