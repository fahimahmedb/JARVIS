"""D04 profile and observation-budget fixture, no Store, network or file writes."""
from copy import deepcopy
import hashlib
from itertools import product
import json
from pathlib import Path
import sys
import types

PINS={
    "jarvis/__init__.py": {
        "commit": "072b166c1936a3065cd025dfa57a66f8c18a09a9",
        "path": "evidence/m03/catalog-consumer-regression-relay1714-20261216/source/jarvis/__init__.py",
        "blob": "0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51"
    },
    "jarvis/core.py": {
        "commit": "072b166c1936a3065cd025dfa57a66f8c18a09a9",
        "path": "evidence/m03/catalog-consumer-regression-relay1714-20261216/source/jarvis/core.py",
        "blob": "b9b480dbcf5847aefcf73803223a67473f65b57d"
    },
    "jarvis/model.py": {
        "commit": "072b166c1936a3065cd025dfa57a66f8c18a09a9",
        "path": "evidence/m03/catalog-consumer-regression-relay1714-20261216/source/jarvis/model.py",
        "blob": "7bb5dae15b35432b3efdf552f57cdeb5cb0722b4"
    },
    "jarvis/memory.py": {
        "commit": "072b166c1936a3065cd025dfa57a66f8c18a09a9",
        "path": "evidence/m03/catalog-consumer-regression-relay1714-20261216/source/jarvis/memory.py",
        "blob": "74fe8113f3512d58450d3342d33ed8cdaebd8d56"
    },
    "jarvis/supervisor.py": {
        "commit": "072b166c1936a3065cd025dfa57a66f8c18a09a9",
        "path": "evidence/m03/catalog-consumer-regression-relay1714-20261216/source/jarvis/supervisor.py",
        "blob": "4be0ec9cee0976e6d5ea779a7c73b6a48155864f"
    },
    "jarvis/hermes_document.py": {
        "commit": "0368c7cc2661c09f43cd033e37a2e78dff332b5b",
        "path": "jarvis/hermes_document.py",
        "blob": "0fb21b03a364f84774ef4c25f3697fefb11547b9"
    },
    "proposal.patch": {
        "commit": "b058db6d56f4720603cd9c9644e546b3abef36d2",
        "path": "evidence/dot/m03-multisource-20261217/proposal.patch",
        "blob": "3ad729ac64014e6ce5cc158c59b49d07a873794e"
    },
    "fixture_vector.json": {
        "commit": "b058db6d56f4720603cd9c9644e546b3abef36d2",
        "path": "evidence/dot/m03-multisource-20261217/fixture_vector.json",
        "blob": "e805e5053e23449496055b76e8de6807c90b38ff"
    },
    "consumer_m04.py": {
        "commit": "f7ae5ba0f42e71eab64ea64b388653f554099910",
        "path": "evidence/dot/m04-provenance-continuation-20261217/consumer_m04.py",
        "blob": "aacb6c05b2c581988a15d2b218b828246a1f51b5"
    },
    "m06_verifier_source.py.txt": {
        "commit": "2899971e7cc2a746dea645530cbf732184433990",
        "path": "tools/m06_l10_native_find_dev.py",
        "blob": "b378c99e4814f1982f9f681756fd27730f98653a"
    }
}
MODS=("jarvis/__init__.py","jarvis/core.py","jarvis/model.py","jarvis/memory.py",
      "jarvis/supervisor.py","jarvis/document_bundle_fixture.py","jarvis/hermes_document.py",
      "consumer_m04.py","preflight_m04.py")
POST="5ab66c564fd71b944480cef04347ce8340cb8736"
PATHS=("docs/a.txt","evidence/b.txt","brief.txt")

def require(ok,code):
    if not ok:
        raise AssertionError(code)

def sha(b):
    return hashlib.sha256(b).hexdigest()

def oid(b):
    return hashlib.sha1(f"blob {len(b)}\0".encode()+b).hexdigest()

def can(row):
    return json.dumps(row,sort_keys=True,separators=(",",":"),ensure_ascii=False,
                      allow_nan=False).encode("utf-8")

def pin(data):
    for path,ref in PINS.items():
        require(oid(data[path].encode())==ref["blob"],"SOURCE_PIN "+path)
    patch=data["proposal.patch"].splitlines()
    require(len(patch)==270 and all(x.startswith("+") for x in patch[5:]),"PATCH_SHAPE")
    post="\n".join(x[1:] for x in patch[5:])+"\n"
    require(oid(post.encode())==POST,"SOURCE_POST")
    return {**data,"jarvis/document_bundle_fixture.py":post}

def load(data):
    for path in MODS:
        name=path.removesuffix(".py").replace("/",".").removesuffix(".__init__")
        mod=types.ModuleType(name)
        mod.__file__,mod.__package__=path,name.rpartition(".")[0]
        if name=="jarvis":
            mod.__path__=[]
        sys.modules[name]=mod
        exec(compile(data[path],path,"exec"),mod.__dict__)

def fail(reason,f):
    from jarvis.core import Refusal
    try:
        f()
    except Refusal as r:
        require(str(r)==reason,(reason,str(r)))
        return
    raise AssertionError("Expected "+reason)

def run(data):
    from jarvis.document_bundle_fixture import Authorization, verify_description
    from jarvis.hermes_document import document_result, _checked_projection
    from jarvis.memory import pinned_document_from_bytes, DOCUMENT_SEGMENT_BYTES as SEG
    from preflight_m04 import query_plan, observation_plan, PROFILE

    vector=json.loads(data["fixture_vector.json"])
    env=vector["envelope"]
    project,task=env["project"],env["task_id"]
    opts=dict(project=project,task_id=task)
    nominal=Authorization(can(vector["request"]),can(env))
    ab=b"alpha shared proof\n"+b"x"*(17000-19)
    c=b"gamma unique proof\n"+b"y"*(80-19)
    nominal_raw=dict(zip(PATHS,(ab,ab,c),strict=True))

    def case(raws,counts,version=1):
        m=[dict(path=p,sha256=sha(raws[p]),blob_oid=oid(raws[p]),
                queries=(["alpha"]+[f"NO_HIT_{i}" for i in range(1,n)]) if n else [])
           for p,n in zip(PATHS,counts,strict=True)]
        r={**vector["request"],"manifest":m}
        e={**env,"objective_version":version,"manifest_blob":oid(can(m)),
           "request_digest":sha(can(r)),"sources":m}
        return Authorization(can(r),can(e))

    expected=0
    prevented=0
    plans=[]
    for counts in product(range(7),repeat=3):
        auth=case(nominal_raw,counts)
        parsed,grant,_=verify_description(auth,**opts)
        require(len(grant.sources)==3,"M03_BASELINE_PARSER")
        if all(n<=4 for n in counts):
            p=query_plan(auth,**opts)
            require([len(x["queries"]) for x in p["sources"]]==list(counts),"REQUEST_COUNT")
            require(p["request_digest"]==parsed["request_digest"] and not p["authority_granted"],"PROFILE_SCOPE")
            expected+=1
        else:
            fail("M04_QUERY_PROFILE_UNSUPPORTED",lambda:query_plan(auth,**opts))
            prevented+=1
    require((expected,prevented)==(125,218),"EXHAUSTIVE_PROFILE")
    print("PROFILE_ENUMERATION",expected+prevented,"M03_PARSE_ACCEPTS",expected+prevented,
          "M04_COMPATIBLE",expected,"DENIED_BEFORE_ADMISSION_BY_CANDIDATE",prevented)

    max4=case(nominal_raw,(4,4,4))
    _,g,sources=verify_description(max4,**opts)
    def reader(grant,path):
        return pinned_document_from_bytes(grant,path,dict(grant.sources)[path],nominal_raw[path])
    for s in sources:
        args=dict(commit=g.commit,path=s.path,find_many=list(s.queries))
        row=json.loads(_checked_projection(g,args,document_result(g,args,reader,lambda:True)))
        require([x["query"] for x in row["searches"]]==list(s.queries),"M04_ACTUAL_FOUR")
    print("FOUR_QUERY_REAL_PROJECTION",len(sources),"M06_SOURCE_PIN_READ_ONLY")

    up=query_plan(nominal,**opts)
    d=observation_plan(up,nominal,**opts,verified_source_bytes=nominal_raw)
    require(d["observations"]==8 and d["counts_by_path"][-1]["search_observations"]==1,
            "D04 BUDGET8")
    print("NOMINAL",d["observations"],"PLAN_SHA256",d["plan_sha256"])
    changed=case(nominal_raw,(2,2,2),version=2)
    fail("M04_PRECLAIM_PLAN_CHANGED",
         lambda:observation_plan(up,changed,**opts,verified_source_bytes=nominal_raw))
    fail("M04_PRECLAIM_COVERAGE_MISSING",
         lambda:observation_plan(up,nominal,**opts,verified_source_bytes={PATHS[0]:ab,PATHS[1]:ab}))
    fail("M04_PRECLAIM_SOURCE_BYTES",
         lambda:observation_plan(up,nominal,**opts,verified_source_bytes={**nominal_raw,PATHS[2]:b"wrong"}))
    print("REFUSED REQUEST_CHANGED SOURCE_MISSING SOURCE_BYTES_WRONG")

    repeated=b"x"*(SEG*63)
    cap_raw=dict(zip(PATHS,(repeated,repeated,b""),strict=True))
    for counts,accepted in [((1,0,0),True),((1,1,0),False)]:
        auth=case(cap_raw,counts)
        p=query_plan(auth,**opts)
        if accepted:
            q=observation_plan(p,auth,**opts,verified_source_bytes=cap_raw)
            require(q["observations"]==128 and [x["pages"] for x in q["counts_by_path"]]==[63,63,1]
                    and [x["search_observations"] for x in q["counts_by_path"]]==[1,0,0],
                    "CAP_COUNTS")
        else:
            fail("M04_OBSERVATION_PLAN_EXCEEDS_BUDGET",
                 lambda:observation_plan(p,auth,**opts,verified_source_bytes=cap_raw))
    print("CAP EXACT_128_ACCEPTED 129_REFUSED DISTINCT_PATHS_COUNTED EMPTY_PAGE_COUNTS_ONE")

    ch="\U0001f600".encode()
    utf=b"x"*(SEG-1)+ch+b"x"*(SEG-len(ch)+1)
    require(len(utf)==SEG*2,"UTF8_SHAPE")
    utf_raw=dict(zip(PATHS,(utf,b"",b""),strict=True))
    auth=case(utf_raw,(0,0,0))
    p=query_plan(auth,**opts)
    r=observation_plan(p,auth,**opts,verified_source_bytes=utf_raw)
    require(r["counts_by_path"][0]["pages"]==3 and r["observations"]==5,
            "UTF8_CANONICAL_PAGE_COUNT")
    print("UTF8_NAIVE_CEIL",len(utf)//SEG,"CANONICAL_PAGES",r["counts_by_path"][0]["pages"])
    print("PROFILE "+can(PROFILE).decode())
    print("PROFILE_SHA256",sha(can(PROFILE)))
    print("RESULT DEV_ONLY NO_STORE_NO_ADMISSION_NO_HTTP_GAIN_UNKNOWN")

def main():
    if sys.argv[1:]==["--stdin"]:
        data=json.load(sys.stdin)
    elif len(sys.argv)==2:
        path=Path(sys.argv[1])
        data={p:(path/p).read_bytes().decode("utf-8") for p in {*PINS,"preflight_m04.py"}}
    else:
        raise SystemExit("Use: check_preflight.py SOURCE_DIR")
    exact=pin(data)
    def offline(event,args):
        if event.startswith("socket.") or event in {"subprocess.Popen","os.system"}:
            raise RuntimeError("no effect permitted")
    sys.addaudithook(offline)
    print("PYTHON",sys.version.split()[0],"PINS",len(PINS),"POST_M03",POST,
          "PREFLIGHT_SHA256",sha(data["preflight_m04.py"].encode()))
    load(exact)
    run(exact)
    pin(data)
    print("POST_PINS_OK")

if __name__=="__main__":
    main()
