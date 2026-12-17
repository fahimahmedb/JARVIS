"""Sole new test: M04 consumes an M03 *profiled* binding, via local DEV Git/SQLite."""
import argparse
from contextlib import contextmanager
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import types
from unittest.mock import patch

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
    "test_supervisor.py": {
        "commit": "072b166c1936a3065cd025dfa57a66f8c18a09a9",
        "path": "evidence/m03/catalog-consumer-regression-relay1714-20261216/source/tests/test_supervisor.py",
        "blob": "5113c36aaec67afd23169413f7a253ce60b92566"
    },
    "test_document_bundle_fixture.py": {
        "commit": "b058db6d56f4720603cd9c9644e546b3abef36d2",
        "path": "evidence/dot/m03-multisource-20261217/test_document_bundle_fixture.py.txt",
        "blob": "f07424feb1f1db98993995208dfc891149003010"
    },
    "fixture_vector.json": {
        "commit": "b058db6d56f4720603cd9c9644e546b3abef36d2",
        "path": "evidence/dot/m03-multisource-20261217/fixture_vector.json",
        "blob": "e805e5053e23449496055b76e8de6807c90b38ff"
    },
    "bundle-v1.patch": {
        "commit": "b058db6d56f4720603cd9c9644e546b3abef36d2",
        "path": "evidence/dot/m03-multisource-20261217/proposal.patch",
        "blob": "3ad729ac64014e6ce5cc158c59b49d07a873794e"
    },
    "supervisor-resume.patch": {
        "commit": "b3b07a9e1bde0644f757bebd2bb97a83f095bc26",
        "path": "evidence/dot/m03-admit-next-20261217/supervisor.patch",
        "blob": "7c742dc3f43e8aacb8c3e735d7272e9c5ea1e324"
    },
    "closure-expiration.patch": {
        "commit": "9711cb5231d4299b879235555a1df4853d6ce921",
        "path": "evidence/dot/m03-bundle-fence-20261217/proposal.patch",
        "blob": "7ffaeccea0196a6cbf5f758a79c28c7f6f6e0874"
    },
    "partial-restoration.patch": {
        "commit": "9a801ee4256701f521ef79b9a8762d2a653f6c40",
        "path": "evidence/dot/m03-partial-snapshot-20261217/proposal.patch",
        "blob": "957880d5ba0cbde6b8ff9d1475cdc802cad401ef"
    },
    "profile-proposal.patch": {
        "commit": "058f2b344857be9ded57d5059ff4d437d421a847",
        "path": "evidence/dot/m03-preclaim-profile-20261217/proposal.patch",
        "blob": "7f4cea9278b85afc79b4ae41262c37eecac8c634"
    },
    "consumer_m04.py": {
        "commit": "f7ae5ba0f42e71eab64ea64b388653f554099910",
        "path": "evidence/dot/m04-provenance-continuation-20261217/consumer_m04.py",
        "blob": "aacb6c05b2c581988a15d2b218b828246a1f51b5"
    },
    "preflight_m04.py": {
        "commit": "bb614fbc3b041d1034d9143368124e86331a16ae",
        "path": "evidence/dot/m04-provenance-continuation-20261217/preflight_m04.py",
        "blob": "1529e16d8b26785590626b78113cf9d97335b133"
    },
    "profile.json": {
        "commit": "bb614fbc3b041d1034d9143368124e86331a16ae",
        "path": "evidence/dot/m04-provenance-continuation-20261217/profile.json",
        "blob": "3dc109c60b23243b169597583009a7438f082003"
    },
    "m06-legacy-proof.json": {
        "commit": "387a4de54424ca1cec9cd5f0ea11c5597bfb1bc4",
        "path": "evidence/dot/m06-assurance-continuation-20261217/proof.json",
        "blob": "a6067e01cdc4959e4afbf6f784b1040941d05fd7"
    }
}
MODS=("jarvis/__init__.py","jarvis/core.py","jarvis/model.py","jarvis/memory.py","jarvis/supervisor.py",
      "jarvis/document_bundle_fixture.py","jarvis/hermes_document.py","consumer_m04.py",
      "preflight_m04.py","test_supervisor.py","test_document_bundle_fixture.py","profiled_m04.py")
PATCH_NAMES=("supervisor-resume.patch","closure-expiration.patch","partial-restoration.patch","profile-proposal.patch")
POST={
    "jarvis/core.py":"22ae4d8beb417c20e33fdd6d02c106dd428d9ab5",
    "jarvis/supervisor.py":"c96bd43fce9ea9127fceeff18bc77f6eeb53315d",
    "jarvis/document_bundle_fixture.py":"62c05be7aafcfe07a97480ef10742a36feac77d8",
}
BEFORE_PROFILE={**POST,"jarvis/document_bundle_fixture.py":"502341a6c69ce52ef4c95ae536229258477fdc77"}
PATHS=("docs/a.txt","evidence/b.txt","brief.txt")

def need(ok,error):
    if not ok:
        raise AssertionError(error)

def oid(raw):
    return hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def strict(data):
    def pairs(xs):
        obj={}
        for k,v in xs:
            need(k not in obj,"DUPLICATE_INPUT")
            obj[k]=v
        return obj
    return json.loads(data,object_pairs_hook=pairs)

def apply_exact(src, patch_text):
    lines=patch_text.splitlines()
    out={**src}
    at=0
    while at<len(lines):
        match=re.fullmatch(r"--- a/(jarvis/[a-z_]+\.py)",lines[at])
        need(match and at+1<len(lines),"PATCH_FILE")
        name=match[1]
        need(lines[at+1]=="+++ b/"+name and name in POST,"CHECKED_FILE_ONLY")
        at+=2
        old=out[name].split("\n")
        new=[]
        cur=0
        while at<len(lines) and lines[at].startswith("@@ "):
            mh=re.fullmatch(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(?: .*)?",lines[at])
            need(mh,"PATCH_HUNK")
            at+=1
            start,n,m,stop=int(mh[1])-1,int(mh[2] or 1),int(mh[4] or 1),int(mh[3])-1
            need(start>=cur,"PATCH_OVERLAP")
            new.extend(old[cur:start])
            cur=start
            need(len(new)==stop,"PATCH_NEW_OFFSET")
            seen=[0,0]
            while sum(seen)<n+m:
                value=lines[at]
                at+=1
                op=value[0]
                line=value[1:]
                need(op in " +-","PATCH_OPERATION")
                if op in " -":
                    need(old[cur]==line,"PATCH_CONTEXT")
                    cur+=1
                    seen[0]+=1
                if op in " +":
                    new.append(line)
                    seen[1]+=1
                need(seen[0]<=n and seen[1]<=m,"PATCH_COUNTS")
        new.extend(old[cur:])
        out[name]="\n".join(new)
    return out

def materialize(data):
    for name,p in PINS.items():
        need(oid(data[name].encode())==p["blob"],"SOURCE_PIN "+name)
    lines=data["bundle-v1.patch"].splitlines()
    need(lines[:5]==["diff --git a/jarvis/document_bundle_fixture.py b/jarvis/document_bundle_fixture.py",
                     "new file mode 100644","--- /dev/null","+++ b/jarvis/document_bundle_fixture.py",
                     "@@ -0,0 +1,265 @@"]
         and len(lines)==270 and all(x.startswith("+") for x in lines[5:]),"INITIAL_PATCH")
    first="\n".join(x[1:] for x in lines[5:])+"\n"
    need(oid(first.encode())=="5ab66c564fd71b944480cef04347ce8340cb8736","INITIAL_POSTIMAGE")
    source={**data,"jarvis/document_bundle_fixture.py":first}
    for name in PATCH_NAMES:
        source=apply_exact(source,data[name])
        if name=="partial-restoration.patch":
            need({n:oid(source[n].encode()) for n in BEFORE_PROFILE}==BEFORE_PROFILE,"BASE_PATCH_BLOBS")
    need({n:oid(source[n].encode()) for n in POST}==POST,"PROFILE_PATCH_BLOBS")
    return source

def load(source):
    for path in MODS:
        name=path.removesuffix(".py").replace("/",".").removesuffix(".__init__")
        mod=types.ModuleType(name)
        mod.__file__,mod.__package__=path,name.rpartition(".")[0]
        if name=="jarvis":
            mod.__path__=[]
        sys.modules[name]=mod
        exec(compile(source[path],path,"exec"),mod.__dict__)

def tests(data):
    import jarvis.document_bundle_fixture as proto
    from jarvis.core import Refusal
    import test_document_bundle_fixture as base
    import profiled_m04 as joined
    import preflight_m04 as preflight
    from consumer_m04 import can, consume

    base.setUpModule()  # Reuse setup helpers only; no previous test methods.
    original=strict(data["fixture_vector.json"])
    old_m06=strict(data["m06-legacy-proof.json"])
    profile_bytes=data["profile.json"].encode("utf-8")
    visited=[]

    @contextmanager
    def subject(*,profiled=True,empty=False):
        fixture=base.BundleTests("runTest")
        fixture.setUp()
        try:
            fixture.init()
            if empty:
                rows=deepcopy(fixture.rows)
                rows[-1]["queries"]=[]
                fixture.authorization=fixture.make_auth(rows=rows)
            frozen=fixture.authorization
            opts=dict(task_id=fixture.ident,expected_owner=base.OWNER,resolve=fixture.resolve)
            if profiled:
                p=proto.prepare_profiled_fixture_document_bundle(fixture.store,fixture.memory,
                                                                profile_bytes=profile_bytes,**opts)
            else:
                p=proto.prepare_fixture_document_bundle(fixture.store,fixture.memory,**opts)
            p.assert_ready()
            lease=fixture.lease()
            b=p.bind(lease)
            event=fixture.events()[0]
            if not empty:
                need(strict(frozen.request)==original["request"] and
                     strict(frozen.envelope)==original["envelope"],"BAD_SOURCE_VECTOR")
                need(all(event[k]==v for k,v in original["binding_event"].items()),"LEGACY_FENCE_DRIFT")
            h=event.get("profiled_fence_sha256")
            start=fixture.store.status()
            need(start["receipts"]==[],"PREEXISTING_RECEIPT")
            with patch.object(fixture.store,"claim",side_effect=AssertionError("second claim")), \
                 patch.object(fixture.store,"renew",side_effect=AssertionError("renew")), \
                 patch.object(fixture.store,"finish",side_effect=AssertionError("finish")):
                yield fixture,b,frozen,h,event
            need(fixture.store.status()==start,"CONSUMER_STORE_WRITE")
            need([r[0] for r in fixture.store.db.execute("SELECT kind FROM events ORDER BY seq")]==
                 ["SUBMITTED","LEASED",proto.BIND_EVENT],"EXTRA_CONSUMER_EVENT")
            visited.append(fixture.base)
        finally:
            fixture.tearDown()

    def call(f,b,frozen,h,reader=None):
        return joined.consume_profiled(b,frozen,project="alpha",task_id=f.ident,
                                       expected_profiled_fence=h,reader=reader or f.memory.read_document)

    def choose(result,b,frozen,h,path):
        s=dict(project=result["project"],task_id=result["task_id"],
               commit=result["commit"],path=path,profiled_fence_sha256=h)
        return joined.select_current_projection(result,b,frozen,selection=s,expected_profiled_fence=h)

    def reject(expected,fn):
        try:
            fn()
        except Refusal as r:
            need(str(r)==expected,f"expected={expected} actual={r!s}")
            return
        raise AssertionError("Unexpected success "+expected)

    with subject() as (f,b,a,h,event):
        result=call(f,b,a,h)
        need(result["observed_read_count"]==8 and len(result["wires"])==3 and
             result["profiled_fence_sha256"]==h and result["compatibility_sha256"]==event["compatibility_sha256"],
             "PROFILED_OUTPUT")
        for p,row in zip(PATHS,old_m06["paths"],strict=True):
            wire=result["wires"][p]
            need(row["path"]==p and row["raw_wire_sha256"]==sha(wire.encode()),"WIRE_REUSED_IDENTITY")
        # Same payload and base fence are *not* newly reviewed evidence.
        need(old_m06["fence_sha256"]==result["fence_sha256"]
             and "profiled_fence_sha256" not in old_m06 and h!=result["fence_sha256"],
             "PRIOR_REVIEW_SUBSTITUTION")
        selected=choose(result,b,a,h,PATHS[1])
        need(selected["projection"]==result["wires"][PATHS[1]] and not selected["authority_granted"]
             and "sources" not in selected and "wires" not in selected,"ONE_PROJECTION")
        print("PASS NOMINAL_8 THREE_WIRES ONE_SELECTED SAME_BYTES_DIFFERENT_EVIDENCE")
        print("PROFILED_FENCE",h,"COMPATIBILITY",result["compatibility_sha256"])
    print("PRIOR_M06_CORROBORATES_WIRE_BYTES_ONLY_REVIEW_REMAINS_REQUIRED")

    with subject(profiled=False) as (f,b,a,h,event):
        with patch.object(b,"adapter_inputs",wraps=b.adapter_inputs) as handoff, \
             patch.object(f.memory,"read_document",wraps=f.memory.read_document) as reader:
            reject("PROFILED_HANDOFF_REQUIRED",lambda:call(f,b,a,h,reader))
            need(handoff.call_count==reader.call_count==0,"LEGACY_READER")
        control=consume(b,a,project="alpha",task_id=f.ident,reader=f.memory.read_document)
        need(control["wires"]==result["wires"],"LEGACY_COMPARISON_REQUIRED")
    print("PASS SAME_WIRE_ON_LEGACY_CONTROL_PROFILED_ROAD_REFUSES_BEFORE_HANDOFF")

    with subject() as (f,b,a,h,event):
        with patch.object(f.memory,"read_document",wraps=f.memory.read_document) as reader:
            reject("PROFILED_FENCE_MISMATCH",lambda:call(f,b,a,event["fence_sha256"],reader))
            need(reader.call_count==0,"OLD_FENCE_READ")
    print("PASS OLD_FENCE_IS_NOT_PROFILED")

    with subject() as (f,b,a,h,event):
        forged=deepcopy(b.describe())
        counts=forged["compatibility"]["counts_by_path"]
        counts[0]["pages"]-=1
        counts[1]["pages"]+=1
        forged["profiled_fence_sha256"]=sha(can(dict(fence_sha256=forged["fence_sha256"],
                            compatibility_sha256=sha(can(forged["compatibility"])))))
        need(sum(row["pages"]+row["search_observations"] for row in counts)==8,"COMPARABLE_TOTAL")
        with patch.object(b,"describe",return_value=forged), \
             patch.object(f.memory,"read_document",wraps=f.memory.read_document) as reader:
            reject("PROFILED_FENCE_MISMATCH",lambda:call(f,b,a,h,reader))
            need(reader.call_count==0,"REFLECTED_PROFILE_READ")
    print("PASS EVEN_A_LOCALLY_REHASHED_8_CALL_PLAN_NEEDS_INDEPENDENT_ANCHOR")

    with subject() as (f,b,a,h,event):
        orig=joined.consume
        def append_call(bound,auth,*,project,task_id,reader):
            ans=orig(bound,auth,project=project,task_id=task_id,reader=reader)
            reader(b._admission.grant,PATHS[0])
            return ans
        with patch.object(joined,"consume",side_effect=append_call), \
             patch.object(f.memory,"read_document",wraps=f.memory.read_document) as reader:
            reject("PROFILED_READ_OUT_OF_PLAN",lambda:call(f,b,a,h,reader))
            need(reader.call_count==8,"EXTRA_READ_DISPATCHED")
    print("PASS NINTH_READER_BLOCKED_BEFORE_SOURCE")

    with subject() as (f,b,a,h,event):
        orig=joined.consume
        def alter_trace(*args,**kw):
            ans=orig(*args,**kw)
            ans["observations"][-1]={"path":PATHS[2],"find_many":["wrong"]}
            return ans
        with patch.object(joined,"consume",side_effect=alter_trace):
            reject("PROFILED_RESULT_OUT_OF_PLAN",lambda:call(f,b,a,h))
    print("PASS_COUNT_IS_NOT_ORDERED_OPERATION_PROVENANCE")

    with subject() as (f,b,a,h,event):
        matched=call(f,b,a,h)
        with patch.dict(preflight.PROFILE,max_queries_per_source=5):
            reject("BUNDLE_PROFILE_CHANGED",lambda:choose(matched,b,a,h,PATHS[1]))
    print("PASS LATE_PROFILE_CHANGE_DENIES_VIEW")

    with subject() as (f,b,a,h,event):
        matched=call(f,b,a,h)
        wrong=deepcopy(matched)
        wrong["wires"][PATHS[1]]=wrong["wires"][PATHS[0]]
        wrong["sources"][1]["wire_sha256"]=wrong["sources"][0]["wire_sha256"]
        wrong["sources"][1]["canonical_sha256"]=wrong["sources"][0]["canonical_sha256"]
        reject("SELECTED_PROJECTION_QUERY_MISMATCH",lambda:choose(wrong,b,a,h,PATHS[1]))
        reject("EXPLICIT_PROFILED_PATH_REQUIRED",lambda:choose(matched,b,a,h,list(PATHS[:2])))
    print("PASS SINGLE_SELECTION_DENIES_SAME_BLOB_MISLABEL_OR_MULTIPLE_PATHS")

    with subject(empty=True) as (f,b,a,h,event):
        matched=call(f,b,a,h)
        selected=choose(matched,b,a,h,PATHS[2])
        need(selected==dict(status="NOT_REQUESTED",path=PATHS[2],projection=None,
                            profiled_fence_sha256=h,task_finish="NOT_EXECUTED",authority_granted=False)
             and matched["observed_read_count"]==7,"STATUS_ONLY_NO_MADE_UP_WIRE")
    print("PASS SELECTED_EMPTY_SEARCH_PLAN_NO_WIRE")

    with subject() as (f,b,a,h,event):
        matched=call(f,b,a,h)
        f.authorization=f.make_auth(objective_version=2)
        reject("BUNDLE_AUTHORIZATION_CHANGED",lambda:choose(matched,b,a,h,PATHS[1]))
    print("PASS LATE_REQUEST_CHANGE_DENIES_PREVIOUSLY_VALID_VIEW")

    need(len(visited)==10 and all(not p.exists() for p in visited),"FIXTURE_RESIDUE")
    print("RESULT 10_CASE_GROUPS PASSED NO_FINISH_NO_NEW_CITATION")
    print("OUTPUT "+json.dumps({k:v for k,v in result.items() if k!="wires"},
                               ensure_ascii=False,separators=(",",":")))

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--stdin",action="store_true")
    parser.add_argument("--input-dir",type=Path)
    parser.add_argument("--scratch-parent",type=Path,default=Path.cwd())
    ns=parser.parse_args()
    need(ns.stdin != bool(ns.input_dir),"CHOOSE_INPUT")
    data=(strict(sys.stdin.read()) if ns.stdin else
          {p:(ns.input_dir/p).read_bytes().decode() for p in {*PINS,"profiled_m04.py"}})
    src=materialize(data)
    parent=ns.scratch_parent.resolve(strict=True)
    need(parent.is_dir(),"PRIVATE_SCRATCH_PARENT_REQUIRED")
    def offline(event,args):
        if event.startswith("socket.") or event=="os.system":
            raise RuntimeError("offline fixture")
        if event=="subprocess.Popen" and args[0]!="git":
            raise RuntimeError("Git fixture only")
    sys.addaudithook(offline)
    with tempfile.TemporaryDirectory(prefix="m04-profiled-dev-",dir=parent) as scratch:
        os.environ.clear()
        os.environ.update(PATH=os.defpath,HOME=scratch,TMPDIR=scratch,
                          GIT_CONFIG_NOSYSTEM="1",GIT_CONFIG_GLOBAL="/dev/null",
                          GIT_CONFIG_COUNT="2",
                          GIT_CONFIG_KEY_0="core.hooksPath",GIT_CONFIG_VALUE_0="/dev/null",
                          GIT_CONFIG_KEY_1="protocol.allow",GIT_CONFIG_VALUE_1="never",
                          GIT_TERMINAL_PROMPT="0",LC_ALL="C",
                          GIT_AUTHOR_DATE="2000-01-01T00:00:00+00:00",
                          GIT_COMMITTER_DATE="2000-01-01T00:00:00+00:00")
        tempfile.tempdir=scratch
        print("START",sys.version.split()[0],"INPUT_PINS",len(PINS),"POST_M03",POST["jarvis/document_bundle_fixture.py"],
              "PROFILED_M04_SHA256",sha(src["profiled_m04.py"].encode()))
        load(src)
        tests(src)
        need(os.listdir(scratch)==[],"SCRATCH_NOT_EMPTY")
    need(not Path(scratch).exists(),"SCRATCH_DIRECTORY_LEFT")
    materialize(data)
    print("POST_PINS_OK SCRATCH_CLEANED")

if __name__=="__main__":
    main()
