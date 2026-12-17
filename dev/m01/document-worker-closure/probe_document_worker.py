"""Rehearse the signed M03 document worker in a DEV-only private image.

Provide an exact candidate source closure and the published ordinary .deb.
Never installs an archive, opens a live queue, or reads real documents.
"""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import resource
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time

PACKAGE_BLOB="c29c3918c4c56ccebe13f861d138e01f699d2de9"
CANDIDATE="d9d57a2b7a1a86dd0b8b6b1ede50b096cd18331e"
REVISED="7354bf88426ca349b01f10253039593ff5230131"
TEST="tests/test_m03_authorized_documents.py"
SIZES=(9306,9702,661023,13688,1219,559,565)
QUERIES=(2,2,2,2,4,3,4)
AS_LIMIT=128*1024*1024
CPU_LIMIT=5
WALL_LIMIT=20
VERSION="JARVIS-M01-DOCUMENT-WORKER-CLOSURE/1"


def gb(data):
    return hashlib.sha1(b"blob "+str(len(data)).encode()+b"\x00"+data).hexdigest()


def require(value):
    if not value:
        raise RuntimeError("DEV_WORKER_EXPECTATION_FAILED")


def document_tool_open(endpoint):
    spec=importlib.util.spec_from_file_location("m03_candidate_fixture",endpoint)
    f=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(f)
    return f


def child():
    # A fixture-only entry, invoked with -IBS from an otherwise empty cwd.
    mode, image_arg, state_arg=sys.argv[2:]
    image=Path(image_arg)
    state=Path(state_arg)
    require(sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode
            and not any(os.isatty(fd) for fd in (0,1,2)) and os.geteuid()>0
            and state.resolve()==state and state.stat().st_uid==os.geteuid()
            and stat.S_IMODE(state.stat().st_mode)==0o700)
    sys.path.insert(0,str(image))
    f=document_tool_open(image/TEST)
    s=json.loads((state/"state.json").read_text())
    refused=None
    if mode in {"submit","daemon"}:
        try:
            f.child(mode,state,s)
        except f.Refusal as exc:
            refused=str(exc)
            require(mode=="submit" and refused=="DOCUMENT_FILE_SIZE_EXCEEDS_POLICY_BEFORE_CLAIM")
    elif mode=="read":
        try:
            with f.Store(state/"native.db",state/"fixtures") as store:
                result=f.runtime(state,s).read_result(store,(state/"recipient.approval").read_bytes())
        except f.Refusal as exc:
            refused=str(exc)
            require(refused=="DOCUMENT_RESULT_NOT_AVAILABLE")
        else:
            (state/"readback.json").write_text(f.canonical(result))
    else:
        raise ValueError("DEV_MODE")
    modules={}
    for name in ("jarvis.core","jarvis.daemon","jarvis.supervisor","jarvis.authorized_documents",
                 "jarvis.authorized_document_reader","dev.m04.git_document_fixture","dev.m01.document_ed25519"):
        p=Path(sys.modules[name].__file__).resolve()
        require(p.is_relative_to(image))
        modules[str(p.relative_to(image))]=gb(p.read_bytes())
    print(json.dumps({"loaded":modules,"uid":os.geteuid(),"process_group_is_own":os.getpgrp()==os.getpid(),"refused":refused}))


def bound():
    resource.setrlimit(resource.RLIMIT_AS,(AS_LIMIT,AS_LIMIT))
    resource.setrlimit(resource.RLIMIT_CPU,(CPU_LIMIT,CPU_LIMIT))


def invoke(args,cwd,*,env=None,required=True):
    env=env or {"PATH":"/usr/bin:/bin","HOME":str(cwd),"LANG":"C.UTF-8",
                "GIT_CONFIG_NOSYSTEM":"1","GIT_CONFIG_GLOBAL":"/dev/null","GIT_ALLOW_PROTOCOL":""}
    t=time.monotonic()
    p=subprocess.Popen([sys.executable,"-IBS",*map(str,args)], cwd=cwd, env=env,
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        start_new_session=True, preexec_fn=bound)
    try:
        try:
            out,err=p.communicate(timeout=WALL_LIMIT)
        except subprocess.TimeoutExpired:
            os.killpg(p.pid,signal.SIGKILL)
            p.communicate()
            raise
        if required and p.returncode:
            raise RuntimeError(f"Child failed: {p.returncode}; {err.decode(errors='replace')[-1000:]}")
        try:
            os.killpg(p.pid,0)
        except ProcessLookupError:
            cleaned=True
        else:
            cleaned=False
        require(cleaned)
        return out,{"exit":p.returncode,"wall_s":round(time.monotonic()-t,4),
                    "process_group_clean":cleaned,"pid":p.pid}
    finally:
        if p.poll() is None:
            os.killpg(p.pid,signal.SIGKILL)
            p.communicate()


def stage(reference,pins,image):
    # Snapshot exact bytes; no existing image, vendor libraries or unpinned test module.
    require(pins["candidate"] in (CANDIDATE,REVISED))
    files=pins["files"]
    require(TEST in files and "jarvis/authorized_document_reader.py" in files)
    image.mkdir(mode=0o700)
    for name,oid in files.items():
        local=Path(name)
        require(not local.is_absolute() and ".." not in local.parts and local.suffix==".py")
        source=reference/local
        require(source.resolve()==source and source.is_file())
        raw=source.read_bytes()
        require(gb(raw)==oid)
        p=image/local
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_bytes(raw)


def prepare(f,tree,want):
    tree.mkdir(mode=0o700)
    def git(*args):
        return f._command([f.GIT,"-C",str(tree),*args])
    git("init","--quiet")
    files=[]
    for i,(size,queries) in enumerate(zip(want,QUERIES,strict=True)):
        name=f"fixture-{i}.txt"
        raw=b"alpha alpha\n"+b"z"*(size-len(b"alpha alpha\n")-1)+b"\n"
        (tree/name).write_bytes(raw)
        git("add",name)
        files.append(dict(path=name,blob_oid=gb(raw),sha256=f.digest(raw),
                          terms=["alpha",*(f"not-found-{j}" for j in range(queries-1))]))
    git("-c","user.name=Fixture","-c","user.email=fixture@example.invalid","commit","-qm","fixture")
    commit=git("rev-parse","HEAD").decode().strip()
    return f.build_request(project=f.PROJECT,owner=f.OWNER,repository=f.REPO,commit=commit,
                           recipient=f.RECIPIENT,files=files),want


def exercise(f,image,cwd,profile,pins,sizes,limit,outcome):
    state=cwd/profile
    state.mkdir(mode=0o700)
    req,sizes=prepare(f,state/"synthetic",sizes)
    bare=state/"git-bare"
    f._command([f.GIT,"-c","protocol.file.allow=always","clone","--bare","--no-local",str(state/"synthetic"),str(bare)])
    shutil.rmtree(state/"synthetic")
    (state/"fixtures").mkdir(mode=0o700)
    path=state/"native.db"
    with f.Store(path,state/"fixtures",create=True):
        pass
    db=path.stat()
    config={"db_identity":[db.st_dev,db.st_ino],"request":req,"bare":True}
    if pins["candidate"]==REVISED:
        config.update(scope_sizes=True,max_file_bytes=limit)
    (state/"state.json").write_text(f.canonical(config))
    with tempfile.TemporaryDirectory(prefix="producer-keys-",dir=cwd) as keys:
        owner=f.setup_key(Path(keys),state/"owner.public.pem","owner")
        recipient=f.setup_key(Path(keys),state/"recipient.public.pem","recipient")
        approval=f.signed(owner,f.claims("admit",req))
        (state/"owner.approval").write_bytes(approval)
        (state/"recipient.approval").write_bytes(f.signed(recipient,f.claims("read",req)))
        del owner,recipient
    def step(mode):
        out,p=invoke([Path(__file__).resolve(),"--child",mode,image,state],cwd)
        line=json.loads(out)
        require(line["uid"]>0 and line["process_group_is_own"] and
                all(pins["files"].get(k)==v for k,v in line["loaded"].items()))
        p.update(loaded=line["loaded"],refused=line["refused"])
        return p
    setup=step("submit")
    staged=state/"submitted.json"
    if outcome=="PRECLAIM":
        require(setup["refused"]=="DOCUMENT_FILE_SIZE_EXCEEDS_POLICY_BEFORE_CLAIM" and not staged.exists())
    else:
        require(setup["refused"] is None and json.loads(staged.read_text())["status"]=="PENDING")
    (state/"owner.approval").unlink()
    worker=step("daemon")
    daemon=json.loads((state/"daemon.json").read_text())
    require(worker["pid"]!=setup["pid"] and daemon["phase"]=="EXITED" and daemon["reason"]=="WAKE_LIMIT")
    expected=outcome=="VERIFIED"
    require(daemon["verified"]==int(expected) and daemon["blocked"]==int(outcome=="AFTER_CLAIM"))
    read=step("read")
    result_file=state/"readback.json"
    with f.Store(path,state/"fixtures") as store:
        snap=store.status()
    task_count=int(outcome!="PRECLAIM")
    require(len(snap["tasks"])==task_count and len(snap["receipts"])==int(expected))
    if task_count:
        require(snap["tasks"][0]["attempts"]==1)
    if expected:
        result=json.loads(result_file.read_text())
        require(result["status"]=="VERIFIED_DOCUMENT_RESULT_AVAILABLE"
                and result["result"]["documents"]==7 and result["result"]["queries"]==19
                and read["refused"] is None and result["result"]["total_occurrences"]==14
                and json.loads(snap["receipts"][0]["evidence"])["receipt_sha256"]==result["receipt_sha256"])
    else:
        require(read["refused"]=="DOCUMENT_RESULT_NOT_AVAILABLE" and not result_file.exists())
        if outcome=="AFTER_CLAIM":
            require(snap["tasks"][0]["reason"]=="DOCUMENT_REVIEW_OR_SOURCE_REFUSED")
    task=snap["tasks"][0] if task_count else {"status":"NO_TASK_ADMITTED","reason":setup["refused"],"attempts":0}
    return {"fixture_bytes":sizes,"total_bytes":sum(sizes),"queries":sum(QUERIES),"per_file_limit":limit,
            "terminal":task["status"],"reason":task["reason"],
            "attempts":task["attempts"],"durable_result":len(snap["receipts"]),
            "separate_signed_readback":result["receipt_sha256"] if expected else None,
            "processes":[{k:v for k,v in p.items() if k not in ("pid","loaded")} for p in (setup,worker,read)],
            "worker_loaded_git_blobs":worker["loaded"]}


def main():
    require(len(sys.argv)==4 and os.geteuid()>0)
    os.umask(0o077)
    ref,manifest,package=map(lambda s:Path(s).resolve(),sys.argv[1:])
    pins=json.loads(manifest.read_text())
    require(gb(package.read_bytes())==PACKAGE_BLOB)
    with tempfile.TemporaryDirectory(prefix="m01-document-closure-") as d:
        cwd=Path(d)
        extracted=cwd/"ordinary"
        subprocess.run(["/usr/bin/dpkg-deb","-x",str(package),str(extracted)], check=True)
        release=extracted/"usr/lib/jarvis-ordinary"
        out,p=invoke(["-c",'''
import importlib.util,json,runpy,sys
runpy.run_path(sys.argv[1])
print(json.dumps({"core":sys.modules["core"].__file__, "authorized_import":importlib.util.find_spec("jarvis") is not None}))
''',release/"ordinary.py"],cwd)
        ordinary=json.loads(out)
        core=Path(ordinary["core"]).resolve()
        require(not ordinary["authorized_import"] and core.parent==release)
        ordinary={"archive_blob":PACKAGE_BLOB,"loaded_core_blob":gb(core.read_bytes()),
                  "authorized_document_route_importable":False,"worker_exit":p["exit"]}
        image=cwd/"candidate"
        stage(ref,pins,image)
        sys.path.insert(0,str(image))
        f=document_tool_open(image/TEST)
        cpu=resource.getrusage(resource.RUSAGE_CHILDREN)
        if pins["candidate"]==CANDIDATE:
            shapes=[("bound-positive",(*SIZES[:2],524288,*SIZES[3:]),524288,"VERIFIED"),
                    ("L06-default",SIZES,524288,"AFTER_CLAIM")]
        else:
            shapes=[("L06-default",SIZES,524288,"PRECLAIM"),
                    ("L06-explicit-DEV",SIZES,661023,"VERIFIED"),
                    ("L06-plus-one",(*SIZES[:2],661024,*SIZES[3:]),661023,"PRECLAIM")]
        scenarios={name:exercise(f,image,cwd,name,pins,sizes,limit,outcome)
                   for name,sizes,limit,outcome in shapes}
        elapsed_cpu=resource.getrusage(resource.RUSAGE_CHILDREN)
        result={"schema":VERSION,"candidate":pins["candidate"],"ordinary":ordinary,"scenarios":scenarios,
                "envelope":{"wall_per_process":WALL_LIMIT,"cpu_per_process":CPU_LIMIT,"address_space_per_process":AS_LIMIT,
                 "total_children_cpu_seconds":round((elapsed_cpu.ru_utime+elapsed_cpu.ru_stime)-(cpu.ru_utime+cpu.ru_stime),4)},
                "runtime":{"python":sys.version.split()[0],"non_admin":True,"systemd_tested":False,"oracle_used":False,
                           "repository_is_synthetic":True,"model_used":False,"production_qualified":False},
                "cleanup":{"fixture_removed":True,"all_subprocess_groups_ended":True}}
    require(not cwd.exists())
    print(json.dumps(result,indent=2,sort_keys=True))


if __name__=="__main__":
    child() if sys.argv[1:2]==["--child"] else main()
