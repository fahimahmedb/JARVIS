"""M03: bind packaged receipt 0.0.5 to the genuine bounded read wire in DEV."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import threading
import time
from unittest.mock import patch

M01="f80cf9d55a4edbbbf113a339ff0dbb241540e8ba"
M03="4fc85ec6bdaa56ccd9e6b9eabc1775c88bdc7090"
M05="1b097cbb7c378f7c87e6fd2fdc1132bae0b2771c"
BROWSER={'dev/m05/lease-readback/private_trial_window.py': '4305063a31d2017cbc00b2a926bcc8e8ccb74350', 'dev/m05/lease-readback/native_browser_bridge.py': '8038a8b668fa9b5c5f1e1fdb757b0300d9bbef94', 'dev/m05/lease-readback/native_release.py': '7391cf7524bcc5673ae7c872ad5de986731ed77b', 'dev/m05/lease-readback/documentary_advice_view.py': '454c55f46cdcdd671939d660b6cd8227a31d79b4', 'dev/m05/lease-readback/render_lease_document_check.py': '8ff935533b812126f385af8a8791a05dd5d41959', 'dev/m05/mobile_readback_response.py': 'fc3a808858284451b6722cd4bb9427c0da970799'}
RECEIPT="7290a1884c556882865cbb1d5c8a4eacffe425066d3fa6ce31b1be5282beb58a"
FRAME="596b00f43661d3cb219686e202c66e2130b68de6d256112d7a48bb5883423685"
ARCHIVE="5302e16a98af4c602210f062c629aee4ada72f1dade83cf9e1e2fca8bc88a3e9"
HARN={
    "test_packaged_service.py":"01b8af5950f268ab0a624ce77137a96bce717b5d",
    "lazy-mirror/test_packaged_service_lazy.py":"f9a2411941f3ee38e7eb74297f42f95db3ea4177",
    "lazy-mirror/service_fixture.py":"a782c798a85264aa182a65915407b8840c13d55c",
    "lazy-mirror/service-pins.json":"dfb1ce87a23860a5ddd71d22e222daa2c99503db",
}


def pinned(root, files):
    for name,pin in files.items():
        raw=(root/name).read_bytes()
        assert hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()==pin,name


def loaded(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    out=importlib.util.module_from_spec(spec)
    sys.modules[name]=out
    spec.loader.exec_module(out)
    return out


def harness(directory):
    pinned(directory,HARN)
    return loaded("m03_exact_m01_five_packaging",directory/"lazy-mirror/test_packaged_service_lazy.py")


def submit(app,root,reader,harness_dir):
    sys.path.insert(0,str(app))
    from dev.m04 import signed_advice_restart_fixture as fixture
    real=fixture.signed.signed
    def bounded_fixture_wires(key,claim):
        if claim["action"]!="read":
            return real(key,claim)
        # One synthetic signer, two real signed permissions for the same
        # exact request. Never change permit policy or mint credentials in the
        # recipient worker. The private key is destroyed by the fixture.
        current=dict(claim,expires_at=claim["issued_at"]+930)
        short=real(key,claim)
        fixture.private_write(reader/"read-wire-short",short)
        return real(key,current)
    with patch.object(fixture.signed,"signed",bounded_fixture_wires):
        harness(harness_dir).configure(app,root,reader,False)


def stop_fixture(source,root,harness_dir,pin):
    sys.path.insert(0,str(source))
    from jarvis.core import Store
    from jarvis.model import strict_json
    config=loaded("m03_exact_packaged_scope",harness_dir/"lazy-mirror/service_fixture.py").config(root,pin)
    with Store(root/"native.db",root/"fixtures") as store:
        got=store.status()
        online,=got["tasks"]
        existing,=got["receipts"]
        assert (online["id"],online["status"],online["attempts"])==(config["request"]["task_id"],"DONE_VERIFIED",1)
        assert strict_json(existing["evidence"])["receipt_sha256"]==RECEIPT
        store.stop(project="JARVIS")
    print(json.dumps({"stopped_only_synthetic_project":True}))


def receive(source,root,reader,harness_dir,pin,activation,offset):
    pinned(source,{**BROWSER,"jarvis/core.py":"7f5aa278268eb3a60720dbdedd2e8add80f33d27",
                   "jarvis/authorized_documents.py":"bb0c6790e9edad415f6439193249377a843ec62b",
                   "jarvis/authorized_advice_readback.py":"0bfb32004858bb58b19d9f4167107390c17c5283"})
    sys.path[:0]=[str(source),str(source/"dev/m05/lease-readback")]
    from dev.m01.document_ed25519 import make_verifier
    from jarvis.authorized_advice_readback import advice_for_current
    from jarvis.authorized_documents import AuthorizedDocuments
    from jarvis.core import Store, Refusal
    from jarvis.model import strict_json
    from native_browser_bridge import NativeBrowserBridge, NEUTRAL, OwnerRoute
    from native_release import NativeRelease, Grant
    from private_trial_window import PrivateTrialWindow
    old_h=harness_dir/"lazy-mirror/service_fixture.py"
    scope=loaded("m03_exact_packaged_scope",old_h).config(root,pin)
    req=scope["request"]
    db=root/"native.db"
    stock=root/"fixtures"
    before=db.read_bytes()
    assert not (root/"mirror.git").exists()
    assert not any((root/name).exists() for name in ("keys","read-wire","recipient.public.pem","separate-producer"))
    issued=(reader/"read-wire").read_bytes()
    short=(reader/"read-wire-short").read_bytes()
    def no_source(*_):
        raise Refusal("M03_RECEIPT_REOPENED_SOURCE")
    ctrl=AuthorizedDocuments(project="JARVIS",request=req,audience="jarvis-document-dev:worker-1",
        db_path=db,db_identity=tuple(scope["db_identity"]),service_uid=os.geteuid(),
        trusted_owner_verify=make_verifier(root/"owner.public.pem"),
        trusted_recipient_verify=make_verifier(reader/"recipient.public.pem"),reader_factory=no_source)

    target=req["task_id"]
    recipient=req["recipient"]
    with Store(db,stock) as native:
        if offset==30:
            try:
                ctrl.read_result(native,issued)
            except Refusal as exc:
                assert str(exc)=="DOCUMENT_RESULT_NOT_AVAILABLE"
            else:
                raise AssertionError("an active project STOP must deny even a valid signed recipient")
        else:
            seen=ctrl.read_result(native,issued)
            assert seen==ctrl.read_result(native,short) and seen["receipt_sha256"]==RECEIPT
        state=native.status()
        assert len(state["tasks"])==len(state["receipts"])==1
        assert state["tasks"][0]["attempts"]==1
        assert strict_json(state["receipts"][0]["evidence"])["receipt_sha256"]==RECEIPT
        assert native.db.execute("SELECT COUNT(*) FROM events WHERE kind='LEASED'").fetchone()[0]==1
        created=native.db.execute("SELECT created FROM receipts WHERE task_id=?", (target,)).fetchone()[0]
    long_end=ctrl.check_wire(issued,"read")["claims"]["expires_at"]
    short_end=ctrl.check_wire(short,"read")["claims"]["expires_at"]
    opened,origin_tick=activation["opened"],activation["tick"]
    assert offset in (0,20,30)
    age=930
    wall=[opened]
    clock=[origin_tick]
    def advance(offset):
        wall[0]=opened+offset
        clock[0]=origin_tick+offset
    boot=Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    def window(expires,current_boot=boot):
        return PrivateTrialWindow(seconds=900,receipt_created=created,receipt_max_age=age,
             verified_read_expires=expires,authorization_started_utc=opened,
             authorization_started_ticks=origin_tick,authorization_boot=activation["boot"],
             current_boot=current_boot,wall=lambda:wall[0],ticks=lambda:clock[0])
    advance(offset)
    try:
        window(short_end)
    except ValueError:
        pass
    else:
        raise AssertionError("an incompatible actual signed read cannot open 900s")
    try:
        window(long_end,current_boot="different-synthetic-boot")
    except ValueError:
        pass
    else:
        raise AssertionError("a different boot must not adopt a previous monotonic authority")
    chosen=window(long_end)
    assert chosen.expires_utc==datetime.fromtimestamp(opened+900,timezone.utc).isoformat()
    scope_path="/m03-fixture"
    identity=SimpleNamespace(provider="basic",user_id=recipient,access_token="fixture-local")
    request=SimpleNamespace(method="GET",url=SimpleNamespace(path=scope_path,query=""),headers={},
        app=SimpleNamespace(state=SimpleNamespace(auth_required=True,ui_surface="webapp")),
        state=SimpleNamespace(session=identity,webapp_sign_in="fixture-generation"))
    current=Grant(recipient,target,RECEIPT,1,issued)
    lock=threading.RLock()
    with Store(db,stock) as view,Store(db,stock) as fence:
        def advise(c,v,f,**args):
            result=advice_for_current(c,v,f,checkpoint_dir=root,**args)
            negative=result.resolve("E04",1)
            assert result.readback["receipt_sha256"]==RECEIPT and negative["constat"]=="FAIL"
            return result
        def get_release(auth):
            return NativeRelease(ctrl,view,fence,locked_authority=auth,
                max_receipt_age=age,max_prepared_age=4,wall_time=lambda:wall[0],ticks=lambda:clock[0],
                advice_for_current=advise)
        def bridge(trial):
            return NativeBrowserBridge(owner_route=OwnerRoute(recipient,recipient,scope_path),
                browser_gate=lambda:lock,verify_basic=lambda **_:identity,
                recheck_generation=lambda _:"fixture-generation",private_ingress_admits=lambda _:True,
                resolve_grant=lambda _:current,make_release=get_release,trial_window=trial)
        view_at=bridge(chosen)
        with patch.object(time,"time",lambda:wall[0]):
            if offset==30:
                assert chosen.active() and ctrl.check_wire(issued,"read")["claims"]["expires_at"]==long_end
                assert view_at.serve(request)==NEUTRAL and db.read_bytes()==before
                print(json.dumps({"same_verified_receipt_sha256":RECEIPT,
                                  "signed_read_still_valid_and_window_active":True,
                                  "project_stop_withholds_entire_result_in_new_process":True,
                                  "historical_receipt_preserved":True,
                                  "existing_attempts":1,"sqlite_unchanged_on_withheld_read":True},sort_keys=True))
                return
            early=view_at.serve(request)
            assert hashlib.sha256(early.body).hexdigest()==FRAME and b"#avis-justification-2" in early.body
            advance(899)
            assert view_at.serve(request)==early
            interrupted=view_at.serve(request,after_prepare=lambda:advance(900))
            assert interrupted==NEUTRAL and view_at.serve(request)==NEUTRAL
            # The signed read remains live so it is the window that refuses.
            assert ctrl.check_wire(issued,"read")["claims"]["expires_at"]==long_end
            try:
                window(long_end)
            except ValueError:
                pass
            else:
                raise AssertionError("reconstruction at the fixed cutoff must not rearm the window")
            advance(899)
            assert view_at.serve(request)==NEUTRAL
    assert db.read_bytes()==before
    print(json.dumps({"same_verified_receipt_sha256":RECEIPT,"frame_sha256":FRAME,
             "source_removed_before_read":True,"sqlite_unchanged":True,
             "verified_signed_120s_permission_refused_for_900s":True,
             "window_frames_at_seconds":[offset,899],"neutral_from_seconds":900,
             "withdrawn_between_prepare_and_delivery":True,"still_neutral_on_clock_regression":True,
             "same_absolute_cutoff":True,"detected_other_boot":True,"creation_at_cutoff_refused":True,
             "matching_evidence":"E04:1 TEST/FAIL","same_subject_and_same_recipient":True,
             "router_or_listener":False,"actual_private_transport":False,"actual_recipient":False},
             sort_keys=True))


def prove(stage):
    source=stage/"package-source"
    hdir=stage/"harness"
    h=harness(hdir)
    expect=json.loads((hdir/"lazy-mirror/service-pins.json").read_bytes())
    assert expect["wake_commit"]==M03
    pinned(source,expect["files"])
    worker_path=hdir/"lazy-mirror/service_fixture.py"
    with tempfile.TemporaryDirectory(prefix="m03-bounded-current-image-") as directory:
        root=Path(directory)
        pkg=root/h.NAME
        h.pkg(source,{k:v for k,v in expect["files"].items() if k not in h.OVERLAY},worker_path.read_bytes(),pkg)
        assert hashlib.sha256(pkg.read_bytes()).hexdigest()==ARCHIVE
        expanded=root/"stage"
        subprocess.run(["/usr/bin/dpkg-deb","-x",pkg,expanded],check=True)
        app=expanded/h.DIR
        h.stage(source,{k:v for k,v in expect["files"].items() if k in h.OVERLAY},app)
        data,reader=root/"state",root/"read-role"
        for p in (data,reader):
            p.mkdir(mode=0o700)
        used=set()
        current=Path(__file__).resolve()
        producer=h.separate([current,"--submit",app,data,reader,hdir],app,used)
        pin=producer["config_sha256"]
        assert producer["no_recipient_wire_at_work"]
        wake=h.separate([app/"service_fixture.py",data,pin],app,used)
        assert wake["verified"]==1 and wake["companions"]==["PRIVATE_COMPANION_CHECKPOINTED"]
        assert wake["recipient_authority_present"] is False
        shutil.rmtree(data/"mirror.git")
        activation=json.dumps({"opened":time.time(),"tick":time.monotonic(),
             "boot":Path("/proc/sys/kernel/random/boot_id").read_text().strip()})
        def consumer(offset):
            command=[sys.executable,"-IB",str(current),"--receive",str(stage/"browser-source"),
                     str(data),str(reader),str(hdir),pin,activation,str(offset)]
            child=subprocess.Popen(command,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE,start_new_session=True)
            try:
                stdout,stderr=child.communicate(timeout=18)
            except subprocess.TimeoutExpired:
                os.killpg(child.pid,signal.SIGKILL)
                child.communicate()
                raise
            assert child.returncode==0 and child.pid not in used,stderr.decode(errors="replace")[-3500:]
            used.add(child.pid)
            report=json.loads(stdout)
            assert report["same_verified_receipt_sha256"]==RECEIPT
            assert (report.get("neutral_from_seconds")==900 if offset!=30
                    else report["project_stop_withholds_entire_result_in_new_process"])
            return report
        report=consumer(0)
        resumed=consumer(20)
        s=h.separate([current,"--stop",stage/"browser-source",data,hdir,pin],app,used)
        assert s["stopped_only_synthetic_project"]
        stopped=consumer(30)
        for name in ("read-wire","read-wire-short"):
            (reader/name).unlink()
        proof={"schema":"JARVIS-M03-PACKAGED-PRIVATE-TRIAL-DEV/1","m01":M01,"m03":M03,"m05":M05,
                "archive_sha256":ARCHIVE,"verified_signed_exact_receipt":RECEIPT,
                "producer_separate_from_worker_and_recipient":True,
                "attempts":1,"leases":1,"native_wake":wake,"delivery":report,
                "fresh_recipient_process_started_at_offset_20_seconds":resumed,
                "fresh_recipient_process_under_project_stop_at_offset_30_seconds":stopped,
                "official_trial_subject_unchanged":True,"controls_simulate_time":True,
                "network_opened":False,"oracle_or_model":False,"systemd_service":False}
    assert not root.exists()
    return proof


if __name__=="__main__":
    os.umask(0o077)
    assert os.geteuid()>0
    if sys.argv[1:2]==["--submit"]:
        submit(*(Path(p).resolve(strict=True) for p in sys.argv[2:]))
    elif sys.argv[1:2]==["--stop"]:
        stop_fixture(*(Path(p).resolve(strict=True) for p in sys.argv[2:-1]),sys.argv[-1])
    elif sys.argv[1:2]==["--receive"]:
        receive(*(Path(p).resolve(strict=True) for p in sys.argv[2:-3]),sys.argv[-3],
                json.loads(sys.argv[-2]),int(sys.argv[-1]))
    else:
        print(json.dumps(prove(Path(sys.argv[1]).resolve(strict=True)),sort_keys=True,indent=2))

