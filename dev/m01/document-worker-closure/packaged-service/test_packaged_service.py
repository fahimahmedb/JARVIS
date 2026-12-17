"""Exercise the packaged detached worker, without ROOT or service installation."""
from contextlib import contextmanager
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import resource
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time

HERE=Path(__file__).resolve().parent
PACKAGE_VERSION="0.0.4-1"
NAME=f"jarvis-document-wake-fixture_{PACKAGE_VERSION}_all.deb"
DIR=Path("usr/lib/jarvis-doc-advice-wake-dev")
OVERLAY={"tests/test_m03_authorized_documents.py","tests/test_m03_authorized_advice_wake.py",
         "dev/m04/signed_advice_restart_fixture.py","dev/m04/bound_tool_advice_fixture.py",
         "dev/m04/l06_representative_fixture.py","dev/m05/lease-readback/test_authorized_advice_view.py"}
WAKES={"1d5a19acfa530162ad04e29efa6b6d20b7ace788","1fe5bfb2565cbfcf324809ba4a162f9e3ed77a5b"}


def need(ok,message="SERVICE_REHEARSAL_EXPECTATION"):
    if not ok:
        raise AssertionError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def gb(data):
    return hashlib.sha1(b"blob "+str(len(data)).encode()+b"\x00"+data).hexdigest()


def pkg(root,files,entry,deb):
    with tempfile.TemporaryDirectory(prefix="m01-advice-wake-deb-") as tmp:
        base=Path(tmp)/"pkg"
        meta=base/"DEBIAN"
        meta.mkdir(parents=True)
        (meta/"control").write_text(f"""Package: jarvis-document-wake-fixture
Version: {PACKAGE_VERSION}
Architecture: all
Maintainer: JARVIS DEV <dev@example.invalid>
Section: devel
Priority: optional
Depends: python3 (>= 3.12), git, openssl
Description: Isolated JARVIS advice wake fixture package for extraction only
 No scripts, account, installed service, real admission or external gateway.
""")
        (meta/"control").chmod(0o644)
        stage(root,files,base/DIR)
        output=base/DIR/"service_fixture.py"
        output.write_bytes(entry)
        output.chmod(0o644)
        for directory in (base,*(p for p in base.rglob("*") if p.is_dir())):
            directory.chmod(0o755)
        subprocess.run(["/usr/bin/dpkg-deb","--root-owner-group","-Zxz","--build",base,deb],
            env={"PATH":"/usr/bin:/bin","SOURCE_DATE_EPOCH":"1797505200","LC_ALL":"C"},
            check=True,stdout=subprocess.DEVNULL,timeout=12)


def stage(root,files,app):
    for name,pin in files.items():
        local=Path(name)
        need(not local.is_absolute() and ".." not in local.parts and local.suffix==".py")
        path=root/local
        need(path==path.resolve() and path.is_file())
        raw=path.read_bytes()
        need(gb(raw)==pin,"GIT_BLOB_MISMATCH")
        out=app/local
        out.parent.mkdir(parents=True,exist_ok=True)
        out.write_bytes(raw)
        out.chmod(0o644)


def executable(spec,path):
    m=importlib.util.spec_from_file_location(spec,path)
    module=importlib.util.module_from_spec(m)
    sys.modules[spec]=module
    m.loader.exec_module(module)
    return module


def configure(app,root,receiver,stopped):
    sys.path.insert(0,str(app))
    from dev.m04 import signed_advice_restart_fixture as fixture
    from dev.m01.document_ed25519 import make_verifier
    from jarvis.core import Store,canonical
    db,cache,state=fixture.initial(root,mode="contradiction")
    orig=Path(state["checkout"]).resolve(strict=True)
    orig.relative_to(root)
    mirror=root/"mirror.git"
    fixture.signed._command([fixture.signed.GIT,"-c","protocol.file.allow=always","clone","--bare","--no-local",str(orig),str(mirror)])
    mirror.chmod(0o700)
    shutil.rmtree(orig)
    for path in ("read-wire","recipient.public.pem"):
        fixture.private_write(receiver/path,(root/path).read_bytes())
        (root/path).unlink()
    producer=make_verifier(root/"owner.public.pem")
    input_bytes=canonical(dict(schema="JARVIS-M01-DETACHED-ADVICE-DEV/1",request=state["request"],
                        db_identity=state["db_identity"],producer_key_sha256=producer.public_key_sha256)).encode()
    fixture.private_write(root/"worker-input",input_bytes)
    (root/"state").unlink()
    if stopped:
        with Store(db,cache) as store:
            store.stop(project="JARVIS")
    print(json.dumps({"config_sha256":sha(input_bytes),"no_recipient_wire_at_work":True}))


def deliver(app,root,receiver,pin):
    sys.path.insert(0,str(app))
    from dev.m01.document_ed25519 import make_verifier
    from jarvis.authorized_advice_readback import advice_for_current
    from jarvis.authorized_documents import AuthorizedDocuments
    from jarvis.core import Store
    from jarvis.model import strict_json
    fw=executable("packaged_fixture_scope",app/"service_fixture.py")
    m5=executable("packaged_m05_release",app/"dev/m05/lease-readback/native_release.py")
    require=fw.config(root,pin)
    need(not (root/"mirror.git").exists(),"CITATION_READER_MAY_NOT_USE_SOURCE")
    request=require["request"]
    task,subject=request["task_id"],request["recipient"]
    db=root/"native.db"
    b=db.read_bytes()
    signed_read=(receiver/"read-wire").read_bytes()
    def no_source(*_):
        raise AssertionError("READBACK_OPENED_A_SOURCE")
    ctrl=AuthorizedDocuments(project="JARVIS",request=request,audience="jarvis-document-dev:worker-1",
        db_path=db,db_identity=tuple(require["db_identity"]),service_uid=os.geteuid(),
        trusted_owner_verify=make_verifier(root/"owner.public.pem"),
        trusted_recipient_verify=make_verifier(receiver/"recipient.public.pem"),reader_factory=no_source)
    lock=threading.Lock()
    decision={}
    with Store(db,root/"fixtures") as view,Store(db,root/"fixtures") as fence:
        proof=ctrl.read_result(view,signed_read)
        need(tuple(proof["result"][x] for x in ("documents","queries","total_occurrences"))==(7,19,3))
        grant=m5.Grant(subject,task,proof["receipt_sha256"],1,signed_read)
        @contextmanager
        def authority():
            with lock:
                yield grant
        def read_advice(ctrl,view,fence,**pins):
            got=advice_for_current(ctrl,view,fence,checkpoint_dir=root,**pins)
            cited=got.resolve("E04",1)
            need(cited["repere"]=={"source":"E04","ligne":1} and cited["constat"]=="FAIL")
            need(got.advice["decision"]=="ABSTENTION_SUR_PREUVES_CONTRADICTOIRES")
            need(got.readback["receipt_sha256"]==proof["receipt_sha256"])
            decision.update(decision=got.advice["decision"],decisive_ref="E04:1 TEST/FAIL")
            return got
        route=m5.NativeRelease(ctrl,view,fence,locked_authority=authority,advice_for_current=read_advice,
                               max_receipt_age=110,max_prepared_age=4)
        buf=[]
        def emit(status,headers,body):
            need(status==200 and headers==m5.HEADERS and body!=m5.UNAVAILABLE)
            need("Avis documentaire M04".encode() in body and b"#avis-justification-" in body)
            need(not any(secret.encode() in body for secret in (task,subject,proof["receipt_sha256"],request["commit"])))
            buf.append(sha(body))
        previous=route.prepare(subject)
        route.handoff(subject,previous,emit)
        need(len(buf)==1 and decision["decisive_ref"]=="E04:1 TEST/FAIL")
        snap=view.status()
        need(snap["tasks"][0]["attempts"]==1 and len(snap["receipts"])==1)
        need(strict_json(snap["receipts"][0]["evidence"])["receipt_sha256"]==proof["receipt_sha256"])
    need(db.read_bytes()==b)
    print(json.dumps(dict(**decision,receiver_body_sha256=buf[0],verified_same_native_receipt_sha256=proof["receipt_sha256"],
                          fixture_results=[7,19,3],local_release_frames=1,source_available=False,readback_wrote_store=False)))


def bound():
    resource.setrlimit(resource.RLIMIT_AS,(128*1024*1024,128*1024*1024))
    resource.setrlimit(resource.RLIMIT_CPU,(5,5))


def separate(args,cwd,used,expected=0):
    t=time.monotonic()
    p=subprocess.Popen([sys.executable,"-IBS",*map(str,args)],cwd=cwd,start_new_session=True,
        stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,preexec_fn=bound,
        env={"PATH":"/usr/bin:/bin","HOME":str(cwd),"LANG":"C.UTF-8",
             "GIT_CONFIG_NOSYSTEM":"1","GIT_CONFIG_GLOBAL":"/dev/null"})
    try:
        try:
            stdout,err=p.communicate(timeout=20)
        except subprocess.TimeoutExpired:
            os.killpg(p.pid,signal.SIGKILL)
            p.communicate()
            raise
        need(p.returncode==expected and p.pid not in used,err.decode(errors="replace")[-3500:])
        try:
            os.killpg(p.pid,0)
        except ProcessLookupError:
            pass
        else:
            raise AssertionError("CHILD_GROUP_STILL_PRESENT")
        used.add(p.pid)
        return dict(json.loads(stdout),wall_ms=round((time.monotonic()-t)*1000,3))
    finally:
        if p.poll() is None:
            os.killpg(p.pid,signal.SIGKILL)
            p.communicate()


def run():
    os.umask(0o077)
    need(os.geteuid()>0 and sys.flags.isolated)
    src,manifest,entry=map(lambda x:Path(x).resolve(strict=True),sys.argv[1:])
    pins=json.loads(manifest.read_text())
    need(pins["wake_commit"] in WAKES)
    files=pins["files"]
    need(OVERLAY<=files.keys())
    product={k:v for k,v in files.items() if k not in OVERLAY}
    supplemental={k:v for k,v in files.items() if k in OVERLAY}
    source=entry.read_bytes()
    runner=Path(__file__).resolve()
    with tempfile.TemporaryDirectory(prefix="m01-packaged-service-fixture-") as tmp:
        work=Path(tmp)
        deb=work/NAME
        again=work/("again-"+NAME)
        pkg(src,product,source,deb)
        pkg(src,product,source,again)
        raw=deb.read_bytes()
        need(raw==again.read_bytes())
        archive_id=sha(raw)
        pkg_root=work/"extract"
        meta=work/"metadata"
        subprocess.run(["/usr/bin/dpkg-deb","-x",deb,pkg_root],check=True)
        subprocess.run(["/usr/bin/dpkg-deb","-e",deb,meta],check=True)
        need({p.name for p in meta.iterdir()}=={"control"})
        app=pkg_root/DIR
        need({str(p.relative_to(app)) for p in app.rglob("*") if p.is_file()}==set(product)|{"service_fixture.py"})
        need(all(gb((app/name).read_bytes())==oid for name,oid in product.items()))
        packaged=app/"service_fixture.py"
        need(packaged.read_bytes()==source)
        stage(src,supplemental,app)
        used=set()
        records={}
        for case in ("nominal","stop"):
            state=work/("state-"+case)
            to=work/("recipient-"+case)
            state.mkdir();to.mkdir()
            submitted=separate([runner,"--produce",app,state,to,case],app,used)
            pin=submitted["config_sha256"]
            need(not any((state/p).exists() for p in ("read-wire","recipient.public.pem","keys")))
            if case=="nominal":
                invalid=separate([packaged,state,"0"*64],app,used,expected=2)
                need(invalid["reason"]=="CONFIG_PIN_MISMATCH" and not (state/"native.scheduler.lock").exists())
            awake=separate([packaged,state,pin],app,used)
            if case=="nominal":
                need(awake["verified"]==1 and awake["companions"]==["PRIVATE_COMPANION_CHECKPOINTED"])
                again=separate([packaged,state,pin],app,used)
                need(again["verified"]==0 and again["companions"]==["COMPANION_NOT_ATTEMPTED"])
                shutil.rmtree(state/"mirror.git")
                observed=separate([runner,"--deliver",app,state,to,pin],app,used)
                records[case]=dict(awake=awake,reopen_no_replay=again,readback=observed,wrong_pin_refused=True)
            else:
                need(awake["verified"]==0 and not (state/"sealed-checkpoint").exists()
                     and not (state/"controller-pins").exists())
                records[case]=awake
        count=len(used)
    need(not work.exists())
    print(json.dumps({"schema":"JARVIS-M01-PACKAGED-ADVICE-SERVICE-DEV/1","archive_sha256":archive_id,
      "archive_bytes":len(raw),"source_wake":pins["wake_commit"],"entry_sha256":sha(source),"modules":product,
      "different_process_groups_cleaned":count,"scratch_removed":True,"archive_installed":False,
      "systemd_manager":False,"model_or_oracle":False,"private_live_route":False,
      "cases":records},indent=2,sort_keys=True))


if __name__=="__main__":
    if sys.argv[1:2]==["--produce"]:
        app,root,recipient=[Path(x) for x in sys.argv[2:5]]
        configure(app,root,recipient,sys.argv[5]=="stop")
    elif sys.argv[1:2]==["--deliver"]:
        app,root,recipient=[Path(x) for x in sys.argv[2:5]]
        deliver(app,root,recipient,sys.argv[5])
    else:
        run()
