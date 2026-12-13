"""M04 DEV-only assembler. Never launch a host service from this script.

Inputs: exact R3c envelope as r3c.py and seven exact M04 source files
under jarvis/. The resulting envelope is a distinct, unadmitted candidate.
Local smoke uses the complete M04 modules, synthetic authority and fake gh.
"""
import argparse
import ast
import hashlib
from pathlib import Path
import tempfile

R3C_PIN = "440dc02b4a24523f6ca31800485f3d7db196216a"
GUARD_PIN = "12f113cfd7aa3d6e563eb3f501aa8be093c040c9"
PINS = {
    "jarvis/__init__.py": "0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51",
    "jarvis/core.py": "c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601",
    "jarvis/model.py": "7bb5dae15b35432b3efdf552f57cdeb5cb0722b4",
    "jarvis/memory.py": "d2082b3e6d81836a878d6eea5275d28a628ce542",
    "jarvis/hermes_document.py": "4857a3b005410efa0966114c4c3d4b968278a6fc",
    "jarvis/github_document.py": "de6eb508a645715e12a81c69dacde5f9a61255de",
    "jarvis/m04_controller.py": "9c313184dc8369403ac34fb83a95d5c4469914c7",
}
FIXTURE = r'''
"""Synthetic M04 transport/projection using the existing controller.
No Hermes tool registration, real token, external GitHub or project data.
"""
import base64
import hashlib
import importlib
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from contextlib import contextmanager

def need(ok, label):
    if not ok:
        raise RuntimeError(label)

def gitobj(kind, raw):
    return hashlib.sha1(kind.encode()+b" "+str(len(raw)).encode()+b"\0"+raw).hexdigest()

def verified_imports(pins):
    root = Path(__file__).resolve().parent
    for rel, oid in pins.items():
        p = root/rel
        need(p.is_file() and not p.is_symlink() and gitobj("blob",p.read_bytes())==oid,
             "M04_SOURCE_PIN")
        name=rel[:-3].replace("/",".").removesuffix(".__init__")
        mod=importlib.import_module(name)
        need(Path(mod.__file__).resolve()==p.resolve(),"M04_IMPORT_PROVENANCE")

def fixture_objects():
    raw=("α PRELUDE\n"+"z"*16400+" BLOCK_LATE\nFINAL PASS_FIXTURE\n").encode("utf-8")
    oid=gitobj("blob",raw)
    tree=gitobj("tree",b"100644 fixture.md\0"+bytes.fromhex(oid))
    commit=gitobj("commit",("tree "+tree+"\nauthor Fixture <fixture@example.invalid> 0 +0000\n"
                           "committer Fixture <fixture@example.invalid> 0 +0000\n\nfixture\n").encode())
    prefix="repos/fixture/project/git/"
    objects={
        prefix+"ref/heads/main":{"ref":"refs/heads/main","object":{"type":"commit","sha":commit}},
        prefix+"commits/"+commit:{"sha":commit,"tree":{"sha":tree}},
        prefix+"trees/"+tree:{"sha":tree,"truncated":False,"tree":[
            {"path":"fixture.md","mode":"100644","type":"blob","sha":oid,"size":len(raw)}]},
        prefix+"blobs/"+oid:{"sha":oid,"size":len(raw),"encoding":"base64",
                             "content":base64.b64encode(raw).decode("ascii")},
    }
    return raw,oid,commit,objects

def make_gh(root, objects, slow):
    root.mkdir(mode=0o700)
    home=root/"home";home.mkdir(mode=0o700);(home/"gh").mkdir(mode=0o700)
    marker=root/"calls.jsonl";done=root/"slow-completed"
    exe=root/"gh-fixture"
    need(not any(c.isspace() for c in sys.executable),"M04_FIXTURE_INTERPRETER")
    script = (
        "#!"+sys.executable+"\n"
        "import json,os,sys,time,pathlib\n"
        "objects="+repr(objects)+"\n"
        "expected=['api','--hostname','github.com','--method','GET','--header',"
        "'Accept: application/vnd.github+json','--header','X-GitHub-Api-Version: 2022-11-28']\n"
        "if sys.argv[1:-1]!=expected or os.environ.get('GH_TOKEN')!='synthetic-only':sys.exit(2)\n"
        "endpoint=sys.argv[-1]\n"
        "if endpoint not in objects:sys.exit(3)\n"
        "with open("+repr(str(marker))+",'a') as f:f.write(json.dumps([os.getpid(),endpoint])+'\\n')\n"
        +("time.sleep(12)\npathlib.Path("+repr(str(done))+").write_text('completed')\n" if slow else "")
        +"print(json.dumps(objects[endpoint]))\n"
    )
    exe.write_text(script,encoding="utf-8");exe.chmod(0o700)
    return home,exe,marker,done

def calls(marker):
    return [json.loads(x) for x in marker.read_text().splitlines()] if marker.exists() else []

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
    verified_imports(pins)
    from jarvis.memory import DocumentGrant
    from jarvis.m04_controller import guarded_document_controller
    need(admitted() is True,"M04_INITIAL_ADMISSION")
    raw,oid,commit,objects=fixture_objects()
    grant=DocumentGrant("fixture",commit,(("fixture.md",oid),))
    args={"path":"fixture.md","commit":commit,
          "find_many":["BLOCK_LATE","PASS_FIXTURE","ABSENT"]}
    with tempfile.TemporaryDirectory(prefix="m04-r3c-",dir=scratch) as name:
        root=Path(name).resolve()
        # Real local child, with an immutable deadline independent of authority.
        home,exe,marker,done=make_gh(root/"slow",objects,True)
        deadline=time.monotonic()+4.0
        with guarded_document_controller(repo="fixture/project",grant=grant,
             gh=exe,home=home,token="synthetic-only",max_calls=8,
             wall_seconds=18,timeout=15,
             is_running=lambda: admitted() is True and time.monotonic()<deadline) as (read,running):
            refused(lambda:read(grant,args),{"GH_CONTROLLER_REVOKED"})
            observed=calls(marker)
            need(len(observed)==1 and not done.exists(),"M04_DEADLINE_CHILD_NOT_INTERRUPTED")
            try:
                os.kill(observed[0][0],0)
            except ProcessLookupError:
                pass
            else:
                raise RuntimeError("M04_DEADLINE_CHILD_NOT_REAPED")
            need(admitted() is True and not running(),"M04_DEADLINE_NOT_INDEPENDENT")
            refused(lambda:read(grant,args),{"DOCUMENT_REVOKED"})
            need(len(calls(marker))==1,"M04_DEADLINE_EXTRA_CHILD")
        print("PASS_M04_DEADLINE_REAL_FIXTURE_CHILD_REAPED",flush=True)
        # New fixture context, not a production re-admission; same native guard.
        home,exe,marker,_=make_gh(root/"nominal",objects,False)
        deadline=time.monotonic()+70.0
        with guarded_document_controller(repo="fixture/project",grant=grant,
             gh=exe,home=home,token="synthetic-only",max_calls=8,
             wall_seconds=90,timeout=8,
             is_running=lambda: admitted() is True and time.monotonic()<deadline) as (read,running):
            refused(lambda:read(grant,dict(args,path="other.md")),{"DOCUMENT_REQUEST_SCOPE"})
            need(not calls(marker),"M04_SCOPE_EXTRA_CHILD")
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
            before=calls(marker)
            prefix="repos/fixture/project/git/"
            need([x[1] for x in before]==[
                prefix+"ref/heads/main",prefix+"commits/"+commit,
                next(k for k in objects if k.startswith(prefix+"trees/")),
                prefix+"blobs/"+oid,prefix+"ref/heads/main"],"M04_GET_SEQUENCE")
            print("PASS_M04_PINNED_PROJECTION_FIVE_FIXTURE_GETS",flush=True)
            def after_terminal():
                need(time.monotonic()<deadline and admitted() is False,
                     "M04_TERMINAL_NOT_DISTINGUISHED_FROM_DEADLINE")
                refused(lambda:read(grant,args),{"DOCUMENT_REVOKED"})
                need(not running() and calls(marker)==before,"M04_TERMINAL_EXTRA_GET")
                print("PASS_M04_TERMINAL_NO_EXTRA_GET",flush=True)
                return {"scope":"M04_CONTROLLER_DOCUMENT_FIXTURE_ONLY",
                        "nominal_gets":5,"deadline_gets":1,"after_terminal_gets":0,
                        "source_blob":oid,"source_bytes":len(raw),
                        "deadline_child_reaped":True,"terminal_refused":True,
                        "model":False,"real_github":False,"credential_scope_proven":False}
            yield after_terminal
        refused(lambda:read(grant,args),{"DOCUMENT_REVOKED"})
        need(calls(marker)==before,"M04_ESCAPED_CALLBACK_EXTRA_GET")
    need(not root.exists(),"M04_SCRATCH_CLEANUP")
    print("PASS_M04_PRIVATE_FIXTURE_CLEANUP",flush=True)
'''

def gitblob(data):
    return hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()

def pinned(root, rel, oid):
    p=root/rel
    raw=p.read_bytes()
    if p.is_symlink() or gitblob(raw)!=oid:
        raise RuntimeError("PIN:"+rel)
    return raw.decode("utf-8")

def once(text, before, after):
    if text.count(before)!=1:
        raise RuntimeError("R3C_CONTEXT_MISMATCH")
    return text.replace(before,after,1)

def build(root, output):
    original=pinned(root,"r3c.py",R3C_PIN)
    first,second,outer=original.split("\n",2)
    if not first.startswith("PROBE=") or not second.startswith("GUARD="):
        raise RuntimeError("R3C_LAYOUT")
    probe=ast.literal_eval(first[6:])
    guard=ast.literal_eval(second[6:])
    if gitblob(guard.encode())!=GUARD_PIN:
        raise RuntimeError("R3C_GUARD_PIN")
    files={rel:pinned(root,rel,oid) for rel,oid in PINS.items()}
    files["m04_fixture.py"]=FIXTURE
    all_pins={rel:gitblob(src.encode()) for rel,src in files.items()}
    for rel,src in files.items():
        compile(src,rel,"exec")
    new_probe=once(probe,'with daemon(overlay,home,dict(os.environ),barrier=False) as (proc,desc):',
                         'with daemon(overlay,home,dict(os.environ),barrier=False) as (proc,desc), contextlib.ExitStack() as m04_stack:')
    new_probe=once(new_probe,'                peer.release.set()\n                end=time.monotonic()+35',
        '                need(strict is True,"M04_REQUIRES_NATIVE_ADMISSION")\n'
        '                m04root=Path("/fixture/m04")\n'
        '                need(os.statvfs(m04root).f_flag & os.ST_RDONLY,"M04_FIXTURE_RO")\n'
        '                sys.path.insert(0,str(m04root))\n'
        '                import m04_fixture\n'
        '                need(Path(m04_fixture.__file__).resolve()==m04root/"m04_fixture.py","M04_HELPER_PROVENANCE")\n'
        '                m04_after_terminal=m04_stack.enter_context(m04_fixture.begin(admitted,Path("/scratch/tmp"),'
        +repr(PINS)+'))\n'
        '                peer.release.set()\n                end=time.monotonic()+35')
    new_probe=once(new_probe,'                need(integrity=="ok" and not admitted(),"AFTER_TERMINAL_GUARD_REFUSED")',
        '                need(integrity=="ok" and not admitted(),"AFTER_TERMINAL_GUARD_REFUSED")\n'
        '                report["m04_document_dev"]=m04_after_terminal()')
    new_outer=once(outer,'(root/"fixture/native_bound_read_guard_v2_dev.py").write_text(GUARD)\ntry:',
        '(root/"fixture/native_bound_read_guard_v2_dev.py").write_text(GUARD)\n'
        'try:\n'
        ' for rel,source in M04_FILES.items():\n'
        '  data=source.encode("utf-8")\n'
        '  assert hashlib.sha1(b"blob "+str(len(data)).encode()+b"\\0"+data).hexdigest()==M04_PINS[rel],"M04_PACKAGE_PIN"\n'
        '  p=root/"fixture/m04"/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data);p.chmod(0o444)\n'
        'except BaseException:\n shutil.rmtree(temp);raise\n'
        'try:')
    candidate="PROBE="+repr(new_probe)+"\nGUARD="+repr(guard)+"\nM04_FILES="+repr(files)+"\nM04_PINS="+repr(all_pins)+"\n"+new_outer
    for name,src in (("r3c_probe.py",new_probe),("r3c_guard.py",guard),("candidate.py",candidate)):
        compile(src,name,"exec")
    # Exact inverse edits: prove no other envelope/probe changes using the anchors.
    if new_outer.split('ro=" ".join(',1)[1]!=outer.split('ro=" ".join(',1)[1]:
        raise RuntimeError("OUTER_PROTECTIONS_CHANGED")
    with output.open("xb") as f:
        f.write(candidate.encode())
    print("PASS_ASSEMBLY_EIGHT_INPUT_PINS_AND_COMPILE",gitblob(candidate.encode()),
          "PROBE",gitblob(new_probe.encode()),"HELPER",all_pins["m04_fixture.py"],
          "BYTES",len(candidate.encode()),flush=True)
    return files

def smoke(root, files):
    import sys
    for rel,source in files.items():
        p=root/rel
        if rel in PINS:
            if gitblob(p.read_bytes())!=PINS[rel]:
                raise RuntimeError("LOCAL_PIN")
        else:
            with p.open("x",encoding="utf-8") as f:f.write(source)
    sys.path.insert(0,str(root))
    from m04_fixture import begin
    allowed=[True]
    with begin(lambda:allowed[0],root,PINS) as terminal:
        allowed[0]=False
        result=terminal()
        if result["nominal_gets"]!=5 or result["after_terminal_gets"]!=0:
            raise RuntimeError("LOCAL_SMOKE_RESULT")
    print("PASS_SCOPE_M04_FULL_MODULES_LOCAL_SYNTHETIC_AUTHORITY_ONLY",flush=True)

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("input",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--local-smoke",action="store_true")
    args=parser.parse_args()
    files=build(args.input.resolve(),args.output.resolve())
    if args.local_smoke:
        smoke(args.input.resolve(),files)
