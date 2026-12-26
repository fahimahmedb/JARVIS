"""One independently armed Oracle fixture trial, conditional on host permission.

No network, elevation, service installation, timer, replay or real project.
A real transient user-manager pass can only be obtained on the specified host.
"""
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
import time

SELF=Path(__file__).resolve()
HERE=SELF.parent
ARM="producer-closed.json"
EXPECTED_RECEIPT="7290a1884c556882865cbb1d5c8a4eacffe425066d3fa6ce31b1be5282beb58a"


def need(ok,message):
    if not ok:
        raise ValueError(message)


def module(path,name):
    spec=importlib.util.spec_from_file_location(name,path)
    m=importlib.util.module_from_spec(spec)
    sys.modules[name]=m
    spec.loader.exec_module(m)
    return m


def plain(obj):
    return json.dumps(obj,sort_keys=True,separators=(",",":"))


def record(path,obj):
    tmp=path.with_suffix(".pending")
    with os.fdopen(os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600),"w") as f:
        f.write(plain(obj))
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp,path)


def setup(root):
    ctl=root/"controller"
    return dict(control=root/"control",app=root/"unpack/usr/lib/jarvis-doc-advice-wake-dev",
                state=root/"state",reader=root/"reader",harness=ctl/"test_packaged_service.py",
                pty=ctl/"test_real_tty_loss.py",probe=ctl/"user_service_preflight.py",
                unit=ctl/"transient_fixture_unit.py")


def controller(root):
    d=setup(root)
    need(os.getpid()==os.getpgrp() and not any(os.isatty(i) for i in (0,1,2)),"CONTROLLER_NOT_DETACHED")
    u=module(d["unit"],"m01_fixture_unit")
    deadline=time.monotonic()+13
    armed=time.monotonic_ns()
    record(d["control"]/"armed.json",{"armed_ns":armed})
    ready=d["control"]/ARM
    while not ready.is_file():
        need(time.monotonic()<deadline,"NO_PRODUCER_TERMINAL")
        time.sleep(.025)
    witness=json.loads(u.verified_file(ready,1024))
    need(witness.keys()=={"config_sha256","admitted_ns","closed_ns","exit"} and witness["exit"]=="SIGHUP"
         and armed<witness["admitted_ns"]<witness["closed_ns"]<time.monotonic_ns(),"INVALID_PRODUCER_TERMINAL")
    dispatch=time.monotonic_ns()
    outcome=u.run_single(root,d["app"],witness["config_sha256"])
    print(plain(dict(outcome=outcome,armed_ns=armed,dispatch_ns=dispatch)))


def execute(capsule,expected):
    need(os.geteuid()>0 and sys.flags.isolated and os.uname().machine=="aarch64",
         "EXISTING_ORDINARY_ARM_TARGET_REQUIRED")
    os.umask(0o077)
    x=module(HERE/"transient_fixture_capsule.py","m01_fixture_capsule")
    root=Path(tempfile.mkdtemp(prefix="jarvis-m01-transient.",dir=os.environ["HOME"])).resolve()
    safe_remove=True
    try:
        staged=x.unpack(capsule,root,expected)
        d=setup(root)
        h=module(d["harness"],"m01_packaging_runner")
        pty=module(d["pty"],"m01_fixture_producer_pty")
        probe=module(d["probe"],"m01_existing_user_runtime_probe")
        u=module(d["unit"],"m01_fixture_runtime_client")
        found=probe.snapshot()
        need(all(found[k] is True for k in ("ordinary_nonroot","system_manager_seen",
                 "current_user_socket_valid","current_user_manager_reachable"))
             and found["delegate"]=="yes" and set(found["controller_candidates"])=={"cpu","memory","pids"},
             "ORDINARY_USER_MANAGER_PREREQUISITES_ABSENT")
        need(u.load_state(u.manager_env())==u.CLEAN,"ISOLATED_TRANSIENT_UNIT_NAME_UNAVAILABLE")
        for key in ("state","control","reader"):
            d[key].mkdir(mode=0o700)
        proc=subprocess.Popen([sys.executable,"-IBS",SELF,"fixture-controller",root],
             start_new_session=True,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
             cwd=root,env={"HOME":str(root),"PATH":"/usr/bin:/bin","LC_ALL":"C.UTF-8"})
        try:
            until=time.monotonic()+3
            while not (d["control"]/"armed.json").exists():
                need(proc.poll() is None and time.monotonic()<until,"CONTROLLER_DID_NOT_ARM")
                time.sleep(.02)
            produced,closed,producer=pty.admission(h,d["app"],d["state"],d["reader"],d["control"])
            old_db=hashlib.sha256((d["state"]/"native.db").read_bytes()).hexdigest()
            safe_remove=False
            record(d["control"]/ARM,dict(config_sha256=produced["config_sha256"],
                        admitted_ns=produced["admitted_ns"],closed_ns=closed,exit="SIGHUP"))
            out,error=proc.communicate(timeout=42)
            need(proc.returncode==0 and 0<len(out)<=16*1024,"CONTROLLER_TERMINAL_UNCERTAIN")
            observed=json.loads(out)
            need(observed["armed_ns"]<produced["admitted_ns"]<closed<observed["dispatch_ns"],
                 "DISPATCH_DID_NOT_FOLLOW_TRUE_PTY_HANGUP")
            actual=observed["outcome"]
            need(actual["unit_collected"] is True and u.load_state(u.manager_env())==u.CLEAN,
                 "EXPECTED_MANAGER_UNIT_NOT_REMOVED")
            safe_remove=True
        finally:
            if proc.poll() is None:
                os.killpg(proc.pid,signal.SIGKILL)
                proc.communicate()
        base={"schema":"JARVIS-M01-USER-MANAGER-FIXTURE/1","worker_pin":staged["worker_pin"],
            "capsule_sha256":expected,"producer_exit":"SIGHUP","controller_armed_before_admission":True,
            "dispatched_after_producer_exited":True,"manual_worker_command_after_producer_exit":False,
            "unit_collected":True,"linger":found["linger"],"system_install_or_route":False}
        if actual["outcome"]=="FIXTURE_WAKE_VERIFIED":
            shutil.rmtree(d["state"]/"mirror.git")
            result=h.separate([d["harness"],"--deliver",d["app"],d["state"],d["reader"],produced["config_sha256"]],
                d["app"],{producer,proc.pid})
            need(result["local_release_frames"]==1 and result["fixture_results"]==[7,19,3]
                 and result["decisive_ref"]=="E04:1 TEST/FAIL" and result["source_available"] is False
                 and result["readback_wrote_store"] is False
                 and result["verified_same_native_receipt_sha256"]==EXPECTED_RECEIPT,
                 "SIGNED_CONSUMER_DID_NOT_RESUME")
            return dict(base,status="FIXTURE_WAKE_AND_SIGNED_READBACK_VERIFIED",
                kernel_limits=actual["kernel_limits"],ip_socket_creation_blocked=True,
                **{k:result[k] for k in ("verified_same_native_receipt_sha256","fixture_results","decisive_ref")})
        unchanged=hashlib.sha256((d["state"]/"native.db").read_bytes()).hexdigest()==old_db
        no_artifacts=not any(os.path.lexists(d["state"]/n) for n in
                             ("native.scheduler.lock","sealed-checkpoint","controller-pins"))
        return dict(base,status=actual["outcome"],sqlite_bytes_unchanged=unchanged,
                    worker_artifact_absent=no_artifacts,
                    pre_worker_no_effect_confirmed=unchanged and no_artifacts
                    and actual["outcome"]=="BLOCK_BEFORE_OPENING_QUEUE",
                    systemd_run_code=actual["systemd_run_code"],guard_reason=actual.get("reason"),
                    startup_details={k:actual[k] for k in ("start_observation","manager_result","main_exit_status","ip_probe_errno")
                                     if k in actual})
    except BaseException:
        if not safe_remove:
            # Failed or interrupted client is not consent to retry. Check our
            # one narrowly named transient unit before any cleanup.
            try:
                safe_remove=u.load_state(u.manager_env())==u.CLEAN
            except Exception:
                pass
        raise
    finally:
        if safe_remove:
            shutil.rmtree(root)


def main(argv):
    if len(argv)==2 and argv[0]=="fixture-controller":
        controller(Path(argv[1]))
    elif len(argv)==3 and argv[0]=="run-authorized-ordinary-arm-fixture":
        receipt=execute(Path(argv[1]).resolve(strict=True),argv[2])
        print(plain(dict(receipt,private_trial_scratch_removed=True)),flush=True)
    else:
        raise ValueError("OPERATION_NOT_SELECTED")


if __name__=="__main__":
    main(sys.argv[1:])
