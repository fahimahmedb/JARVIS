"""M04 native projection-only DEV delta after noexec RED.

Reuse the exact R3c assembler and all seven M04 modules. Only the fixture
helper changes: explicit in-process synthetic transport double, no executable,
network, token, or permission changes. This is not a real transport test.
"""
import argparse
import hashlib
import importlib.util
from pathlib import Path

BASE_PIN="64f6bbaa5f5b423a31596a53f63489af746eb2d6"

def blob(data):
    return hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()

DELTA=r'''
def refused(fn, allowed):
    from jarvis.core import Refusal
    try:
        fn()
    except Refusal as e:
        need(str(e) in allowed,"M04_UNEXPECTED_REFUSAL")
        return str(e)
    raise RuntimeError("M04_EXPECTED_REFUSAL")

@contextmanager
def begin(admitted, scratch, pins):
    from unittest.mock import patch
    verified_imports(pins)
    from jarvis.core import Refusal
    from jarvis.memory import DocumentGrant
    from jarvis import m04_controller
    need(admitted() is True,"M04_INITIAL_ADMISSION")
    raw,oid,commit,objects=fixture_objects()
    grant=DocumentGrant("fixture",commit,(("fixture.md",oid),))
    args={"path":"fixture.md","commit":commit,
          "find_many":["BLOCK_LATE","PASS_FIXTURE","ABSENT"]}
    deadline=time.monotonic()+70.0
    calls=[]
    class FixtureGet:
        """Test-only GET double. Never accesses a path, executable or network."""
        def __init__(self,repo,gh,home,token,*,max_calls,wall_seconds,timeout,is_running):
            need(repo=="fixture/project" and gh is None and home is None
                 and token=="synthetic-only" and callable(is_running),"M04_DOUBLE_SCOPE")
            self.running=is_running
            self.max_calls=max_calls
        def __call__(self,endpoint):
            if self.running() is not True:
                raise Refusal("GH_CONTROLLER_REVOKED")
            need(endpoint in objects and len(calls)<self.max_calls,"M04_DOUBLE_ENDPOINT")
            calls.append(endpoint)
            out=json.loads(json.dumps(objects[endpoint]))
            if self.running() is not True:
                raise Refusal("GH_CONTROLLER_REVOKED")
            return out
    original=m04_controller.GhReadOnlyGet
    with patch.object(m04_controller,"GhReadOnlyGet",FixtureGet):
        with m04_controller.guarded_document_controller(repo="fixture/project",
             grant=grant,gh=None,home=None,token="synthetic-only",
             max_calls=8,wall_seconds=90,timeout=8,
             is_running=lambda: admitted() is True and time.monotonic()<deadline) as (read,running):
            refused(lambda:read(grant,dict(args,path="other.md")),{"DOCUMENT_REQUEST_SCOPE"})
            need(not calls,"M04_SCOPE_EXTRA_GET")
            row=read(grant,args)
            need(row["source_blob"]==oid and row["source_bytes"]==len(raw)
                 and row["source_sha256"]==hashlib.sha256(raw).hexdigest()
                 and row["controller_coverage"]=="COMPLETE_VERIFIED"
                 and row["model_coverage"]=="EXCERPTS_ONLY"
                 and row["segment_count"]>1,"M04_NOMINAL_PINNED_PROJECTION")
            need([x["matching_lines"] for x in row["searches"]]==[1,1,0],
                 "M04_SEARCH_COUNTS")
            for search in row["searches"]:
                for hit in search["matches"]:
                    need(raw[hit["start_byte"]:hit["end_byte"]].decode("utf-8")==hit["excerpt"]
                         and search["query"] in hit["excerpt"],"M04_EXCERPT_BYTE_ORACLE")
            before=tuple(calls)
            prefix="repos/fixture/project/git/"
            need(list(before)==[
                prefix+"ref/heads/main",prefix+"commits/"+commit,
                next(k for k in objects if k.startswith(prefix+"trees/")),
                prefix+"blobs/"+oid,prefix+"ref/heads/main"],"M04_GET_SEQUENCE")
            print("PASS_M04_FULL_PROJECTION_FIVE_IN_PROCESS_FIXTURE_OBJECTS",flush=True)
            def after_terminal():
                need(time.monotonic()<deadline and admitted() is False,
                     "M04_TERMINAL_NOT_DISTINGUISHED_FROM_DEADLINE")
                refused(lambda:read(grant,args),{"DOCUMENT_REVOKED"})
                need(not running() and tuple(calls)==before,"M04_TERMINAL_EXTRA_GET")
                print("PASS_M04_TERMINAL_NO_EXTRA_FIXTURE_OBJECT",flush=True)
                return {"scope":"M04_CONTROLLER_PROJECTION_WITH_TRANSPORT_DOUBLE_ONLY",
                        "nominal_gets":5,"after_terminal_gets":0,
                        "source_blob":oid,"source_bytes":len(raw),
                        "transport_double":True,"subprocess_gets":0,
                        "terminal_refused":True,"model":False,
                        "real_github":False,"credential_scope_proven":False}
            yield after_terminal
        refused(lambda:read(grant,args),{"DOCUMENT_REVOKED"})
        need(tuple(calls)==before,"M04_ESCAPED_CALLBACK_EXTRA_GET")
    need(m04_controller.GhReadOnlyGet is original,"M04_DOUBLE_RESTORE")
    print("PASS_M04_EXPLICIT_TRANSPORT_DOUBLE_RESTORED",flush=True)
'''

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("input",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--local-smoke",action="store_true")
    args=parser.parse_args()
    root=args.input.resolve()
    path=root/"builder.py"
    if path.is_symlink() or blob(path.read_bytes())!=BASE_PIN:
        raise RuntimeError("M04_BASE_BUILDER_PIN")
    spec=importlib.util.spec_from_file_location("m04_base_builder",path)
    base=importlib.util.module_from_spec(spec);spec.loader.exec_module(base)
    if base.FIXTURE.count("def make_gh(")!=1:
        raise RuntimeError("M04_BASE_FIXTURE_CONTEXT")
    prefix=base.FIXTURE.split("def make_gh(",1)[0]
    prefix=prefix.replace("Synthetic M04 transport/projection using the existing controller.",
                          "M04 projection fixture using an explicit in-process GET double.",1)
    base.FIXTURE=prefix+DELTA
    files=base.build(root,args.output.resolve())
    if args.local_smoke:
        base.smoke(root,files)
        print("PASS_SCOPE_M04_PROJECTION_DOUBLE_LOCAL_ONLY",flush=True)
if __name__=="__main__":
    main()
