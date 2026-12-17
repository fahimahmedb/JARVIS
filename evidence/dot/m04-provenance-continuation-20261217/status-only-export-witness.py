"""Export the requested NOT_REQUESTED projection for M05 with a new negative."""
import argparse
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import types

BASE_WITNESS={"commit":"8311e5b30f63b41af908c1e467f660cdf8f2aec6","path":"evidence/dot/m04-provenance-continuation-20261217/profiled-witness.py","blob":"354911ba37adc13f55f105609409ed4e2c11f190"}
PROFILED_CONSUMER={"commit":"8311e5b30f63b41af908c1e467f660cdf8f2aec6","path":"evidence/dot/m04-provenance-continuation-20261217/profiled_m04.py","blob":"d80a3aae41f1b3d97b8c44445173edab89d6a7e5"}


def need(ok,error):
    if not ok:
        raise AssertionError(error)

def oid(raw):
    return hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()

def can(row):
    return json.dumps(row,sort_keys=True,separators=(",",":"),ensure_ascii=False,
                      allow_nan=False).encode("utf-8")

def context(src):
    for n,pin in (("profiled-witness.py",BASE_WITNESS),("profiled_m04.py",PROFILED_CONSUMER)):
        need(oid(src[n].encode())==pin["blob"],"SOURCE_PIN "+n)
    module=types.ModuleType("profiled_fixture_setup")
    module.__file__="profiled-witness.py"
    sys.modules[module.__name__]=module
    exec(compile(src["profiled-witness.py"],module.__file__,"exec"),module.__dict__)
    return module

def run(setup,src):
    from unittest.mock import patch
    from jarvis.core import Refusal
    import jarvis.document_bundle_fixture as proto
    import test_document_bundle_fixture as fixture
    from profiled_m04 import consume_profiled, select_current_projection

    fixture.setUpModule()
    case=fixture.BundleTests("runTest")
    case.setUp()
    try:
        case.init()
        rows=deepcopy(case.rows)
        rows[-1]["queries"]=[]
        case.authorization=case.make_auth(rows=rows)
        a=case.authorization
        planned=proto.prepare_profiled_fixture_document_bundle(
            case.store,case.memory,task_id=case.ident,expected_owner=fixture.OWNER,
            resolve=case.resolve,profile_bytes=src["profile.json"].encode())
        planned.assert_ready()
        held=case.lease()
        bound=planned.bind(held)
        before=case.store.status()
        expected=case.events()[0]["profiled_fence_sha256"]
        with patch.object(case.store,"claim",side_effect=AssertionError("second claim")), \
             patch.object(case.store,"renew",side_effect=AssertionError("renew")), \
             patch.object(case.store,"finish",side_effect=AssertionError("finish")):
            packet=consume_profiled(bound,a,project="alpha",task_id=case.ident,
                                    expected_profiled_fence=expected,reader=case.memory.read_document)
            scope={k:packet[k] for k in ("project","task_id","commit","profiled_fence_sha256")}
            scope["path"]=fixture.C
            chosen=select_current_projection(packet,bound,a,selection=scope,
                                             expected_profiled_fence=expected)
            need(chosen==dict(status="NOT_REQUESTED",path=fixture.C,projection=None,
                              profiled_fence_sha256=expected,task_finish="NOT_EXECUTED",authority_granted=False),
                 "SELECTED_C")
            stale=deepcopy(packet)
            stale["wires"][fixture.C]=stale["wires"][fixture.A]
            try:
                select_current_projection(stale,bound,a,selection=scope,
                                          expected_profiled_fence=expected)
            except Refusal as r:
                need(str(r)=="NO_SEARCH_DOES_NOT_YIELD_PROJECTION","STALE_WRONG_REFUSAL")
            else:
                raise AssertionError("Unexpected projection for nonrequested search")
        need(case.store.status()==before and before["receipts"]==[],"STORE_UNEXPECTED_CHANGE")
        print("SELECTED "+can(chosen).decode())
        print("PROJECTION_COUNT",len(packet["wires"]),"OBSERVATIONS",packet["observed_read_count"],
              "STORE_RECEIPTS",len(before["receipts"]))
        print("REFUSED stale_projection_on_nonrequested_path NO_SEARCH_DOES_NOT_YIELD_PROJECTION")
    finally:
        case.tearDown()

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--stdin",action="store_true")
    parser.add_argument("--scratch-parent",type=Path,default=Path.cwd())
    parser.add_argument("--input-dir",type=Path)
    p=parser.parse_args()
    need(p.stdin != bool(p.input_dir),"CHOOSE_INPUT")
    if p.stdin:
        data=json.load(sys.stdin)
        setup=context(data)
    else:
        source_dir=p.input_dir
        data={n:(source_dir/n).read_bytes().decode() for n in ("profiled-witness.py","profiled_m04.py")}
        setup=context(data)
        data.update({n:(source_dir/n).read_bytes().decode() for n in setup.PINS})
    src=setup.materialize(data)
    def offline(event,args):
        if event.startswith("socket.") or event=="os.system":
            raise RuntimeError("offline fixture")
        if event=="subprocess.Popen" and args[0]!="git":
            raise RuntimeError("Git fixture only")
    sys.addaudithook(offline)
    with tempfile.TemporaryDirectory(prefix="m04-status-export-",dir=p.scratch_parent.resolve(strict=True)) as scratch:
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
        print("START",sys.version.split()[0],"PINS",len(setup.PINS)+2,"POST_M03",setup.POST["jarvis/document_bundle_fixture.py"])
        setup.load(src)
        run(setup,src)
        need(os.listdir(scratch)==[],"SCRATCH_NOT_EMPTY")
    need(not Path(scratch).exists(),"SCRATCH_DIRECTORY_LEFT")
    setup.materialize(data)
    print("POST_PINS_OK SCRATCH_CLEANED")

if __name__=="__main__":
    main()
