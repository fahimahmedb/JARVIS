"""Compose the exact M01 PTY/package fixture with M05's real Hermes ASGI test.

This adds only a fixture adapter for the already committed Store. No server
listener, archive installation, login to external services, or re-admission.
"""
from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import types

M01 = "92aa4066097564974b1e420a3b23df1db88ebba7"
M03 = "1fe5bfb2565cbfcf324809ba4a162f9e3ed77a5b"
M05 = "736e66d2300281a179407638920c09e64953544b"
ARCHIVE = "6f05b42572f1f08bf61a4b9e1bd2d96c5b7e0f274f38fd3dff16f6ce40589087"
RECEIPT = "7290a1884c556882865cbb1d5c8a4eacffe425066d3fa6ce31b1be5282beb58a"
FRAME = "596b00f43661d3cb219686e202c66e2130b68de6d256112d7a48bb5883423685"
HARN = {
    "service-pins-latest.json":"eb3b44517d7729e4bd79f204247c55042eceb3b3",
    "test_real_tty_loss.py":"7f9f0d3ef935dee2eb148e9c30fb5a80543b0ded",
    "test_packaged_service.py":"9b23c705f962d59d042fa7000494a56fed8efd8f",
    "service_fixture.py":"010d3360bfacf0af212b87a3d6404adb08e9f930",
}
M05_FILES = {
    "dev/m05/lease-readback/test_native_browser_http.py":"60eb636dcff0ee44c0cf2a5384a9ba64dfafb43b",
    "dev/m05/lease-readback/test_authorized_advice_view.py":"e51f29ce5b6ffa32e9d2ab8a1d56583e581cd4b9",
    "dev/m05/lease-readback/native_release.py":"7391cf7524bcc5673ae7c872ad5de986731ed77b",
    "dev/m05/lease-readback/render_lease_document_check.py":"8ff935533b812126f385af8a8791a05dd5d41959",
    "dev/m05/lease-readback/native_browser_bridge.py":"56455286236da8c4c8c8c55c5778f3da8126ed57",
    "dev/m05/lease-readback/native_browser_response.py":"50f1555a46b92ba91a7a761bee238c9a2abeb50e",
    "dev/m05/lease-readback/documentary_advice_view.py":"454c55f46cdcdd671939d660b6cd8227a31d79b4",
    "dev/m05/mobile_readback_response.py":"fc3a808858284451b6722cd4bb9427c0da970799",
}


def pinned(root, files):
    for f,oid in files.items():
        raw=(root/f).read_bytes()
        assert hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()==oid, f


def module(name, path):
    spec=importlib.util.spec_from_file_location(name,path)
    out=importlib.util.module_from_spec(spec)
    sys.modules[name]=out
    spec.loader.exec_module(out)
    return out


def browser_child(browser_root,harness,hermes,scratch,root,reader,config_sha):
    pinned(harness,HARN)
    pins=json.loads((harness/"service-pins-latest.json").read_bytes())
    # All modules shared with the package match, other than the M05-branch
    # renderer/dependencies already separately pinned below. No code download.
    shared={p:s for p,s in pins["files"].items() if p.startswith("jarvis/") or
            p in {"dev/m01/document_ed25519.py", "dev/m04/bound_advice_checkpoint.py",
                  "dev/m04/bound_tool_advice.py", "tests/test_m03_authorized_advice_wake.py"}}
    pinned(browser_root,{**shared,**M05_FILES})
    browser=module("m03_m05_exact_browser",browser_root/"dev/m05/lease-readback/test_native_browser_http.py")
    fixture_scope=module("m03_m01_exact_scope",harness/"service_fixture.py")
    # Replace only the test's producer hook. The old hook would start a new
    # worker on other storage; this one can only use the committed M01 fixture.
    read_wire=(reader/"read-wire").read_bytes()
    (reader/"read-wire").unlink()
    subject=fixture_scope.config(root,config_sha)
    db=root/"native.db"
    stock=root/"fixtures"
    before=db.read_bytes()
    cited=[]
    def committed(_,examples,_subjects):
        from dev.m01.document_ed25519 import make_verifier
        from jarvis.authorized_documents import AuthorizedDocuments
        from jarvis.core import Store, Refusal
        from native_release import Grant
        assert not any((root/p).exists() for p in ("mirror.git","keys","read-wire","recipient.public.pem"))
        req=subject["request"]
        def no_source(*_args):
            raise Refusal("M03_COMPOSITION_INPUT_WAS_REOPENED")
        ctrl=AuthorizedDocuments(project="JARVIS",request=req,audience="jarvis-document-dev:worker-1",
            db_path=db,db_identity=tuple(subject["db_identity"]),service_uid=os.geteuid(),
            trusted_owner_verify=make_verifier(root/"owner.public.pem"),
            trusted_recipient_verify=make_verifier(reader/"recipient.public.pem"),reader_factory=no_source)
        with Store(db,stock) as native:
            hit=ctrl.read_result(native,read_wire)
            leases=native.db.execute("SELECT COUNT(*) FROM events WHERE kind='LEASED'").fetchone()[0]
            assert leases==1 and len(native.status()["tasks"])==len(native.status()["receipts"])==1
            assert native.status()["tasks"][0]["attempts"]==1 and hit["receipt_sha256"]==RECEIPT
        permit=Grant(req["recipient"],req["task_id"],hit["receipt_sha256"],1,read_wire)
        examples["contradiction"]=types.SimpleNamespace(controller=ctrl,db=db,stock=stock,
            checkpoint=root,permit=permit,original=permit,store_class=Store,snapshot=lambda: db.read_bytes())
        api=examples["api"]
        def observed(*args,**kwargs):
            result=api(*args,**kwargs)
            ref=result.resolve("E04",1)
            assert result.readback["receipt_sha256"]==RECEIPT
            assert ref["repere"]=={"source":"E04","ligne":1} and ref["constat"]=="FAIL"
            assert result.advice["decision"]=="ABSTENTION_SUR_PREUVES_CONTRADICTOIRES"
            cited.append("E04:1 TEST/FAIL")
            return result
        examples["api"]=observed
        return {"source":"EXISTING_SIGNED_PACKAGED_RECEIPT","m03_commit":M03,
                "same_native_receipt_sha256":RECEIPT,"leases":1,"attempts":1,
                "recipient_wire_removed_from_disk_before_auth":True}
    browser.check_wake_files=lambda: pinned(browser_root,{**shared,**M05_FILES})
    browser.wake_example=committed
    sys.argv=[str(browser.__file__),"--hermes",str(hermes),"--scratch",str(scratch),"--native-wake"]
    with contextlib.redirect_stdout(io.StringIO()) as capture:
        browser.main()
    http=json.loads(capture.getvalue())
    assert cited and db.read_bytes()==before
    response=http["results"]["detached_wake_decision"]
    assert response["status"]==200 and response["body_sha256"]==FRAME
    assert http["results"]["no_login"]["status"]==302 and http["asgi_only"]
    print(json.dumps({"local_release_frames":1,"fixture_results":[7,19,3],"decisive_ref":cited[0],
                      "receiver_body_sha256":FRAME,"native_receipt_sha256":RECEIPT,
                      "readback_wrote_store":False,"http":http},sort_keys=True))


def join(stage, hermes):
    harness=stage/"harness"
    pinned(harness,HARN)
    tty=module("m03_m01_exact_pty",harness/"test_real_tty_loss.py")
    original=tty.load_rehearsal
    def delivery_from_app(path):
        h=original(path)
        exact=h.separate
        def child(args,cwd,used,expected=0):
            if list(args[1:2])!=["--deliver"]:
                return exact(args,cwd,used,expected)
            _,_,_,root,reader,pin=args
            cmd=[sys.executable,"-IB",str(Path(__file__).resolve()),"--browser",str(stage/"browser-source"),
                 str(harness),str(hermes),str(stage/"runtime"),str(root),str(reader),str(pin)]
            p=subprocess.Popen(cmd,cwd=stage,env={"HOME":str(stage/"runtime"),"PATH":"/usr/bin:/bin",
                         "LANG":"C.UTF-8"},start_new_session=True,stdin=subprocess.DEVNULL,
                         stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            try:
                out,err=p.communicate(timeout=32)
            except subprocess.TimeoutExpired:
                os.killpg(p.pid,signal.SIGKILL)
                p.communicate()
                raise
            assert p.returncode==0 and p.pid not in used, err.decode(errors="replace")[-3500:]
            used.add(p.pid)
            return json.loads(out)
        h.separate=child
        return h
    tty.load_rehearsal=delivery_from_app
    # Do not replace sys.stdout with an in-memory object in the parent:
    # the exact child uses its real PTY fd after pty.fork().
    with tempfile.TemporaryFile() as capture:
        prior=os.dup(1)
        try:
            sys.stdout.flush()
            os.dup2(capture.fileno(),1)
            tty.test([str(stage/"package-source"),str(harness/"service-pins-latest.json"),
                      str(harness/"service_fixture.py"),str(harness/"test_packaged_service.py")])
            sys.stdout.flush()
        finally:
            os.dup2(prior,1)
            os.close(prior)
        capture.seek(0)
        result=json.load(capture)
    assert result["archive_sha256"]==ARCHIVE and result["wake_commit"]==M03
    assert result["producer_exit"]=="SIGHUP (-1)" and result["worker_dispatched_after_pty_closed"]
    assert result["recipient_result"]["native_receipt_sha256"]==RECEIPT and result["all_scratch_removed"]
    assert result.pop("route_created") is False
    result["producer_or_native_worker_opened_route"]=False
    print(json.dumps({"schema":"JARVIS-M03-PACKAGED-PTY-TO-HERMES-ASGI-DEV/1","m01":M01,"m03":M03,
                      "m05":M05,"result":result,"host_system_service":False,"private_live_route":False,
                      "fixture_asgi_route_registered_in_memory":True,"network_listener":False,
                      "real_recipient":False,"safari_ios":False},sort_keys=True,indent=2))


if __name__=="__main__":
    os.umask(0o077)
    assert os.geteuid()>0
    if sys.argv[1:2]==["--browser"]:
        browser_child(*(Path(x).resolve(strict=True) for x in sys.argv[2:-1]),sys.argv[-1])
    else:
        join(*(Path(x).resolve(strict=True) for x in sys.argv[1:]))

