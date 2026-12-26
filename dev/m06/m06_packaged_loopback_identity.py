"""Independent composition of exact M01 0.0.5 -> M03 receipt -> M05 loopback TLS."""
import asyncio
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

ROOT=Path(__file__).resolve().parent
H=ROOT/"harness"
sys.path.insert(0,str(H))
import packaged_trial_readback as pack


def producer_and_worker(root):
    src=ROOT/"package-source"
    p=pack.harness(H)
    expect=json.loads((H/"lazy-mirror/service-pins.json").read_bytes())
    pack.pinned(src,expect["files"])
    worker_path=H/"lazy-mirror/service_fixture.py"
    pkg=root/p.NAME
    p.pkg(src,{k:v for k,v in expect["files"].items() if k not in p.OVERLAY},worker_path.read_bytes(),pkg)
    assert sha256(pkg.read_bytes()).hexdigest()==pack.ARCHIVE
    expanded=root/"stage"
    subprocess.run(["/usr/bin/dpkg-deb","-x",pkg,expanded],check=True)
    app=expanded/p.DIR
    p.stage(src,{k:v for k,v in expect["files"].items() if k in p.OVERLAY},app)
    data,reader=root/"state",root/"read-role"
    for folder in (data,reader):
        folder.mkdir(mode=0o700)
    used=set()
    producer=p.separate([H/"packaged_trial_readback.py","--submit",app,data,reader,H],app,used)
    pin=producer["config_sha256"]
    assert producer["no_recipient_wire_at_work"]
    wake=p.separate([app/"service_fixture.py",data,pin],app,used)
    assert wake["verified"]==1 and wake["companions"]==["PRIVATE_COMPANION_CHECKPOINTED"]
    assert wake["recipient_authority_present"] is False
    shutil.rmtree(data/"mirror.git")
    return data,reader,pin,wake


def consumer(root,data,reader,pin,wake,hermes):
    browser=ROOT/"browser-source"
    sys.path[:0]=[str(browser),str(browser/"dev/m05/lease-readback")]
    import test_single_result_live_loopback as https
    from dev.m01.document_ed25519 import make_verifier
    from jarvis.authorized_advice_readback import advice_for_current
    from jarvis.authorized_documents import AuthorizedDocuments
    from jarvis.core import Store,Refusal
    from native_release import Grant

    https.inspect_checkout(hermes)
    sys.path.append(str(hermes))
    configuration=pack.loaded("m06_exact_package_config",H/"lazy-mirror/service_fixture.py").config(data,pin)
    req=configuration["request"]
    target,recipient=req["task_id"],req["recipient"]
    db=data/"native.db"; stock=data/"fixtures"
    assert recipient==https.S and not (data/"mirror.git").exists()
    assert not any((data/name).exists() for name in ("keys","read-wire","recipient.public.pem","separate-producer"))
    assert not (root/"home").exists()
    (root/"home").mkdir(mode=0o700)
    def no_source(*_):
        raise Refusal("M06_EXACT_RECEIPT_MUST_NOT_REREAD_CORPUS")
    ctrl=AuthorizedDocuments(project="JARVIS",request=req,audience="jarvis-document-dev:worker-1",
        db_path=db,db_identity=tuple(configuration["db_identity"]),service_uid=os.geteuid(),
        trusted_owner_verify=make_verifier(data/"owner.public.pem"),
        trusted_recipient_verify=make_verifier(reader/"recipient.public.pem"),reader_factory=no_source)

    issued=(reader/"read-wire").read_bytes()
    for filename in ("read-wire","read-wire-short"):
        (reader/filename).unlink()
    with Store(db,stock) as native:
        seen=ctrl.read_result(native,issued)
        assert seen["receipt_sha256"]==pack.RECEIPT
        status=native.status(); one,=status["tasks"]; receipt,=status["receipts"]
        assert (one["status"],one["attempts"],one["generation"])==("DONE_VERIFIED",1,1)
        assert native.db.execute("SELECT COUNT(*) FROM events WHERE kind='LEASED'").fetchone()[0]==1
        assert json.loads(receipt["evidence"])["receipt_sha256"]==pack.RECEIPT

    def snapshot():
        with Store(db,stock) as s:
            return dict(
                tasks=[tuple(r) for r in s.db.execute("SELECT * FROM tasks ORDER BY id")],
                receipts=[tuple(r) for r in s.db.execute("SELECT * FROM receipts ORDER BY task_id")],
                events=[tuple(r) for r in s.db.execute("SELECT * FROM events ORDER BY seq")])
    current=Grant(recipient,target,pack.RECEIPT,1,issued)
    x=SimpleNamespace(store_class=Store,db=db,stock=stock,path=data,permit=current,original=current,
                      controller=ctrl,snapshot=snapshot)
    checks=[]
    def exact_advice(*args,**kw):
        view=advice_for_current(*args,**kw)
        item=view.resolve("E04",1)
        assert view.readback["receipt_sha256"]==pack.RECEIPT and (item["etape"],item["constat"])==("TEST","FAIL")
        checks.append(True)
        return view
    witness={"archive_sha256":pack.ARCHIVE,"verified_signed_exact_receipt":pack.RECEIPT,
             "attempts":1,"leases":1,"receipt_count":1,"source_removed_before_read":True,
             "read_wire_recipient_memory_only_after_setup":True,"wake":wake}
    env={k:os.environ[k] for k in ("PATH","LANG","LC_ALL") if k in os.environ}
    home=root/"home"
    env.update(HOME=str(home),HERMES_HOME=str(home),XDG_CONFIG_HOME=str(home),XDG_CACHE_HOME=str(home),
               HERMES_RUNTIME_DIR=str(root/"runtime"),PYTHONDONTWRITEBYTECODE="1",PYTHONNOUSERSITE="1")
    before=db.read_bytes()
    with patch.dict(os.environ,env,clear=True):
        sys.addaudithook(https.private_loopback_only)
        proof=asyncio.run(https.run_server(root,{"advice_for_current":exact_advice},x,witness))
    assert checks and proof["result_sha256"]==pack.FRAME and proof["listener_closed_at_simulated_deadline"]
    assert db.read_bytes()==before
    proof["matching_citation"]="E04:1 TEST/FAIL"
    proof["archive_shas_and_subject_bound_before_http"]=True
    proof["real_private_ingress_or_device_proven"]=False
    print(json.dumps(proof,sort_keys=True))


def main():
    os.umask(0o077)
    assert os.geteuid()>0
    if sys.argv[1]=="--consumer":
        r,d,w=map(Path,sys.argv[2:5])
        return consumer(r,d,w,sys.argv[5],json.loads(sys.argv[6]),Path(sys.argv[7]))
    _,interpreter,hermes=sys.argv
    with tempfile.TemporaryDirectory(prefix="m06-local-pack-tls-") as path:
        root=Path(path)
        data,reader,pin,wake=producer_and_worker(root)
        args=[interpreter,"-IB",str(Path(__file__).resolve()),"--consumer",str(root),str(data),
              str(reader),pin,json.dumps(wake),hermes]
        result=subprocess.run(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=22)
        assert result.returncode==0,result.stderr.decode(errors="replace")[-5000:]
        output=json.loads(result.stdout)
        output["separate_producer_worker_reader"]=True
        output["service_manager_used"]=False
    assert not root.exists()
    print(json.dumps(output,sort_keys=True,indent=2))

if __name__=="__main__":
    main()
