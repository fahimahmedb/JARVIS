"""Run only the new M04--M03 composition checks. Inputs from pinned Git blobs.

Run where a new private local test directory is permitted. No credentials,
network services, existing database or product runtime. Inputs may instead be
given as a JSON object in memory (--stdin).
"""
import argparse
from contextlib import contextmanager
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import shutil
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
    "proposal.patch": {
        "commit": "b058db6d56f4720603cd9c9644e546b3abef36d2",
        "path": "evidence/dot/m03-multisource-20261217/proposal.patch",
        "blob": "3ad729ac64014e6ce5cc158c59b49d07a873794e"
    },
    "fixture_vector.json": {
        "commit": "b058db6d56f4720603cd9c9644e546b3abef36d2",
        "path": "evidence/dot/m03-multisource-20261217/fixture_vector.json",
        "blob": "e805e5053e23449496055b76e8de6807c90b38ff"
    }
}
POSTM03="5ab66c564fd71b944480cef04347ce8340cb8736"
M04="0368c7cc2661c09f43cd033e37a2e78dff332b5b"
PATHS=("docs/a.txt","evidence/b.txt","brief.txt")
MODS=("jarvis/__init__.py","jarvis/core.py","jarvis/model.py","jarvis/memory.py",
      "jarvis/supervisor.py","jarvis/document_bundle_fixture.py","jarvis/hermes_document.py",
      "test_supervisor.py","test_document_bundle_fixture.py","consumer_m04.py")
EXPECT_WIRES={
  "docs/a.txt": ["6ff0bc4815c3f92a77d275642a56782139b22f12a1eab902704f3bb7d3b2834d","6b8dec0a991b344b8c0551a900a50f09043057508ec4e9cd259b00bb215c2119"],
  "evidence/b.txt": ["93504577de83f8e8da32b854be6745b55b733280460a31242b759dc838005802","3b47e1408e9551d9c85ec1938597f18b36e92e303985e3af8f6a92808e3d6590"],
  "brief.txt": ["850218001220e1d1eda9582e81e93d2d69238a0d668e1a15fed7e0f5b510def0","2ed6f77de52786f7d8e41b172938223b803f612ccdf70175e636f57e166990b5"],
}

def require(ok,code):
    if not ok:
        raise AssertionError(code)

def oid(raw):
    return hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def offline(event,args):
    if event.startswith("socket.") or event=="os.system":
        raise RuntimeError("offline fixture")
    if event=="subprocess.Popen" and args[0]!="git":
        raise RuntimeError("Git fixture only")

def work_check(data):
    require(set(data)>=set(PINS)|{"consumer_m04.py"}, "FILES")
    for n,pin in PINS.items():
        require(oid(data[n].encode("utf-8"))==pin["blob"],"PIN "+n)
    lines=data["proposal.patch"].splitlines()
    require(lines[:5]==["diff --git a/jarvis/document_bundle_fixture.py b/jarvis/document_bundle_fixture.py",
                         "new file mode 100644","--- /dev/null","+++ b/jarvis/document_bundle_fixture.py",
                         "@@ -0,0 +1,265 @@"]
            and len(lines)==270 and all(l.startswith("+") for l in lines[5:]),"PATCH_SHAPE")
    post="\n".join(l[1:] for l in lines[5:])+"\n"
    require(oid(post.encode())==POSTM03,"POST_IMAGE_PIN")
    return {**data,"jarvis/document_bundle_fixture.py":post}

def import_modules(data):
    for path in MODS:
        name=path.removesuffix(".py").replace("/",".").removesuffix(".__init__")
        mod=types.ModuleType(name)
        mod.__file__,mod.__package__=path,name.rpartition(".")[0]
        if name=="jarvis":
            mod.__path__=[]
        sys.modules[name]=mod
        exec(compile(data[path],path,"exec"),mod.__dict__)

def test(data, private):
    from jarvis.core import Refusal
    import jarvis.document_bundle_fixture as proto
    from jarvis.hermes_document import document_result, _checked_projection
    import test_document_bundle_fixture as upstream
    import consumer_m04 as m04

    upstream.setUpModule()
    vector=json.loads(data["fixture_vector.json"])
    wrapped=list()
    @contextmanager
    def composed(variant=None):
        # Reuse setup helpers only; no previous test methods or assertion suite.
        fixture=upstream.BundleTests("runTest")
        fixture.setUp()
        try:
            fixture.init()
            if variant=="five":
                rows=deepcopy(fixture.rows)
                rows[0]["queries"] += ["ADDITIONAL_1","ADDITIONAL_2","ADDITIONAL_3"]
                fixture.authorization=fixture.make_auth(rows=rows)
            if variant=="six":
                rows=deepcopy(fixture.rows)
                rows[0]["queries"] += ["ADDITIONAL_1","ADDITIONAL_2","ADDITIONAL_3","ADDITIONAL_4"]
                fixture.authorization=fixture.make_auth(rows=rows)
            if variant=="empty":
                rows=deepcopy(fixture.rows)
                rows[2]["queries"] = []
                fixture.authorization=fixture.make_auth(rows=rows)
            frozen=fixture.authorization
            prep=fixture.prepare()  # No filesystem writes outside its freshly private fixture.
            with patch.object(fixture.store,"claim",wraps=fixture.store.claim) as calls:
                lease=fixture.lease()
                require(calls.call_count==1 and lease["status"]=="LEASED","SETUP_CLAIM")
            bound=prep.bind(lease)
            before=fixture.store.status()
            check_vec=(variant is None)
            if check_vec:
                require(json.loads(frozen.request)==vector["request"] and
                        json.loads(frozen.envelope)==vector["envelope"] and
                        fixture.events()==[vector["binding_event"]] and
                        fixture.admit["origin"]["manifest_blob"]==vector["root_task_manifest_blob"],
                        "VECTOR_NOT_THE_SAME")
            require(before["receipts"]==[],"PREEXISTING_RECEIPT")
            with patch.object(fixture.store,"claim",side_effect=AssertionError("second claim")), \
                 patch.object(fixture.store,"renew",side_effect=AssertionError("renew")), \
                 patch.object(fixture.store,"finish",side_effect=AssertionError("finish")):
                yield fixture,bound,frozen
            require(fixture.store.status()==before,"CONSUMER_MUTATED_STORE")
            require([r[0] for r in fixture.store.db.execute("SELECT kind FROM events ORDER BY seq")]==
                    ["SUBMITTED","LEASED",proto.BIND_EVENT],"CONSUMER_EXTRA_EVENT")
            wrapped.append(fixture.base)
        finally:
            fixture.tearDown()

    def call(fixture,bound,authorization,read):
        return m04.consume(bound,authorization,project="alpha",task_id=fixture.ident,reader=read)

    def rejected(expected, th):
        try:
            th()
        except Refusal as err:
            require(str(err)==expected, f"reason={err!s}, expected={expected}")
            return
        raise AssertionError("Unexpected success")

    with composed() as (fixture,bound,frozen):
        read=[]
        def record(grant,path):
            read.append(path)
            return fixture.memory.read_document(grant,path)
        result=call(fixture,bound,frozen,record)
        require(tuple(p["path"] for p in result["sources"])==PATHS and
                len(set(p["blob"] for p in result["sources"]))==2 and len(read)==8 and
                sum(p["pages"] for p in result["sources"])==5, "COUNTS_AND_ORDER")
        require(result["envelope_sha256"]==vector["binding_event"]["envelope_sha256"] and
                result["fence_sha256"]==vector["binding_event"]["fence_sha256"] and
                result["commit"]==vector["envelope"]["commit"] and
                result["task_finish"]=="NOT_EXECUTED" and not result["clearance_granted"],
                "SYNTHETIC_RESULT_SCOPE")
        require("index" in result["observations"][4] and "find_many" in result["observations"][5],
                "MANDATORY_BEFORE_OPTIONAL")
        for row in result["sources"]:
            p=row["path"]
            hashes=[row["wire_sha256"],row["canonical_sha256"]]
            require(hashes==EXPECT_WIRES[p],"PREFLIGHT_WIRE_NOT_EQUAL")
            searches=json.loads(result["wires"][p])["searches"]
            require([q["matching_lines"] for q in searches]==[1,0] and searches[1]["matches"]==[],
                    "EXPLICIT_ZERO")
            print("FIND_MANY",p,*hashes)
    print("PASS NOMINAL_PINNED_1_LEASE_3_PATHS_5_PAGES_3_PROJECTIONS_0_RECEIPTS")

    for variant in ("five","six"):
        with composed(variant) as (fixture,bound,frozen):
            with patch.object(bound,"adapter_inputs",wraps=bound.adapter_inputs) as handoff, \
                 patch.object(fixture.memory,"read_document",wraps=fixture.memory.read_document) as read:
                rejected("M04_UNSUPPORTED_QUERY_COUNT",
                         lambda:call(fixture,bound,frozen,read))
                require(read.call_count==handoff.call_count==0,"QUERY_LIMIT_EFFECT")
        print("PASS QUERY_LIMIT",variant,"REFUSED_BEFORE_HANDOFF_AND_READ")

    with composed("empty") as (fixture,bound,frozen):
        result_empty=call(fixture,bound,frozen,fixture.memory.read_document)
        require(tuple(result_empty["wires"])==PATHS[:2] and
                "find_many" not in result_empty["observations"][4] and
                result_empty["sources"][-1]["search_status"]=="NOT_REQUESTED",
                "PAGES_ONLY_EMPTY_PLAN")
    print("PASS EMPTY_PLAN_PAGES_ONLY_DISTINCT_FROM_ZERO_RESULT")

    with composed() as (fixture,bound,frozen):
        grant,(_,lease_only)=bound.adapter_inputs()
        fixture.authorization=fixture.make_auth(objective_version=2)
        require(lease_only() is True,"LEASE_ONLY_SHOULD_STILL_RUN")
        args=dict(commit=grant.commit,path=PATHS[0],find_many=["alpha","ABSENT_A"])
        legacy=document_result(grant,args,fixture.memory.read_document,lease_only)
        wire=_checked_projection(grant,args,legacy)
        require(sha(wire.encode())==EXPECT_WIRES[PATHS[0]][0], "CONTROL_SHAPE")
        rejected("BUNDLE_AUTHORIZATION_CHANGED",bound.assert_current)
    print("PASS LEASE_ONLY_CONTROL_CAN_PRODUCE_PLAUSIBLE_WIRE_UNDER_CHANGED_OBJECTIVE")

    with composed() as (fixture,bound,frozen):
        def changed_in_reader(grant,path):
            doc=fixture.memory.read_document(grant,path)
            fixture.authorization=fixture.make_auth(objective_version=2)
            return doc
        with patch.object(sys.modules[m04.__name__],"document_result",
                          wraps=m04.document_result) as producer:
            rejected("DOCUMENT_REVOKED",
                     lambda:call(fixture,bound,frozen,changed_in_reader))
            require(producer.call_count==1,"OBSERVATION_CONTINUED_AFTER_REVOCATION")
        fixture.authorization=frozen
        rejected("BUNDLE_REVOKED",bound.assert_current)
    print("PASS CHANGE_DURING_READ_NO_PROJECTION_NO_READMISSION_IF_RESTORED")

    with composed() as (fixture,bound,frozen):
        completed=[]
        orig=m04.can
        def withdraw_after_last_candidate(row):
            raw=orig(row)
            if isinstance(row,dict) and row.get("path")==PATHS[2] and "searches" in row:
                completed.append(row["path"])
                fixture.authorization=fixture.make_auth(objective_version=2)
            return raw
        with patch.object(m04,"can",side_effect=withdraw_after_last_candidate):
            rejected("M04_DOCUMENT_HANDOFF_REVOKED",
                     lambda:call(fixture,bound,frozen,fixture.memory.read_document))
        require(completed==[PATHS[2]],"LATE_CLIP_REACHED")
    print("PASS LATE_AUTHORITY_CHANGE_REFUSED_BEFORE_RECEIPT")

    with composed() as (fixture,bound,frozen):
        old=deepcopy(vector["envelope"])
        old["commit"]="1"*40
        previous=proto.Authorization(frozen.request,proto.encoded(old))
        with patch.object(fixture.memory,"read_document",wraps=fixture.memory.read_document) as r:
            rejected("M04_AUTHORITY_MISMATCH",lambda:call(fixture,bound,previous,r))
            require(r.call_count==0,"CROSS_HEAD_READ")
    print("PASS NO_REUSE_OF_OLDER_STUB_COMMIT_EVIDENCE")
    require(len(wrapped)==8 and all(not x.exists() for x in wrapped),"SCRATCH_LEFT_BEHIND")
    print("RESULT 8_CASES ALL_PASS NO_TASK_FINISH LOCAL_GIT_SQLITE")
    print("OUTPUT "+json.dumps(result,ensure_ascii=False,separators=(",",":")))

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--stdin",action="store_true")
    parser.add_argument("--input-dir",type=Path)
    parser.add_argument("--scratch-parent",type=Path,default=Path.cwd())
    ns=parser.parse_args()
    require(ns.stdin != bool(ns.input_dir),"CHOOSE_INPUT")
    data=(json.load(sys.stdin) if ns.stdin else
          {p:(ns.input_dir/p).read_bytes().decode("utf-8") for p in {*PINS,"consumer_m04.py"}})
    src=work_check(data)
    root=ns.scratch_parent.resolve(strict=True)
    require(root.is_dir(),"PRIVATE_SCRATCH_PARENT_REQUIRED")
    sys.addaudithook(offline)
    with tempfile.TemporaryDirectory(prefix="m04-synthetic-",dir=root) as scratch:
        # Keep Git deterministic and disable hooks/network protocols. No config available.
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
        print("START",sys.version.split()[0],M04,"UPSTREAM_PINS",len(PINS),
              "POST_M03",POSTM03,"CONSUMER_SHA256",sha(src["consumer_m04.py"].encode()))
        import_modules(src)
        test(src,scratch)
        require(os.listdir(scratch)==[],"SCRATCH_NOT_EMPTY")
    require(not Path(scratch).exists(),"SCRATCH_DIRECTORY_LEFT")
    work_check(data)
    print("POST_PINS_OK SCRATCH_CLEANED")

if __name__=="__main__":
    main()
