"""Scoped trial: real single native user timer, synthetic terminal only.

Never a proof of last logout or reboot. Runs no model and binds no port. A
trusted staged capsule and this exact isolated overlay are required.
"""
import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import pty
import re
import secrets
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import time

HERE=Path(__file__).resolve().parent
TIMER="jarvis-advice-user-fixture.timer"
CAPSULE_SHA="fc2bfff3d9a20bbb66ffa32d17075ae28c9ba6d518ab97a04e2d734ddfc3fd64"
RECEIPT_SHA="7290a1884c556882865cbb1d5c8a4eacffe425066d3fa6ce31b1be5282beb58a"
DELAY=10
TIMER_PATH="/org/freedesktop/systemd1/unit/jarvis_2dadvice_2duser_2dfixture_2etimer"


def need(ok,msg):
    if not ok:
        raise ValueError(msg)


def module(path,name):
    s=importlib.util.spec_from_file_location(name,path)
    m=importlib.util.module_from_spec(s)
    sys.modules[name]=m
    s.loader.exec_module(m)
    return m


def t_us():
    return time.monotonic_ns()//1000


def read_for(u,argv,env,deadline=3):
    return u.invoke(argv,env,deadline=deadline)


def props(u,name,env,*keys):
    need(name in (u.UNIT,TIMER),"OUTSIDE_EXACT_FIXTURE_UNITS")
    r=read_for(u,[u.SYSTEMCTL,"--user","--no-pager","show",*["--property="+k for k in keys],name],env)
    need(len(r.stdout)<4096,"UNIT_PROPERTY_OUTPUT_TOO_LARGE")
    pairs={}
    for line in r.stdout.splitlines():
        k,sep,v=line.partition("=")
        need(sep and k in keys and k not in pairs,"UNKNOWN_UNIT_PROPERTY")
        pairs[k]=v
    need(r.returncode==0 or pairs.get("LoadState")=="not-found","UNIT_STATE_UNCERTAIN")
    return pairs


def timer_number(u,env,key):
    need(key in ("NextElapseUSecMonotonic","LastTriggerUSecMonotonic"),"WRONG_TIMER_PROPERTY")
    r=read_for(u,["/usr/bin/busctl","--user","--no-pager","get-property","org.freedesktop.systemd1",
                   TIMER_PATH,"org.freedesktop.systemd1.Timer",key],env)
    value=re.fullmatch(r"t ([0-9]{1,20})\s*",r.stdout)
    need(r.returncode==0 and value,"MANAGER_TIMER_CLOCK_UNAVAILABLE")
    return int(value[1])


def description(nonce,name):
    need(re.fullmatch(r"[a-f0-9]{32}",nonce) and name in (TIMER,"jarvis-advice-user-fixture.service"),"INVALID_OWNERSHIP_TOKEN")
    return f"JARVIS fixture {name} {nonce}"


def timed_plan(u,root,app,pin,nonce):
    argv=u.plan(root,app,pin)
    argv.remove("--wait")
    # Keep only successful/elapsed *objects* briefly for a read-only
    # after-check. Worker processes are limited to the oneshot deadline.
    idx=argv.index("--")
    argv[idx:idx]=["--on-active=10s","--timer-property=AccuracySec=10ms",
                  "--timer-property=RandomizedDelaySec=0","--timer-property=Persistent=no",
                  "--timer-property=WakeSystem=no","--timer-property=RemainAfterElapse=yes",
                  "--timer-property=Description="+description(nonce,TIMER),
                  "--description="+description(nonce,u.UNIT),"--property=RemainAfterExit=yes"]
    argv[argv.index("--expand-environment=no")]="--expand-environment=yes"
    base=argv.index("LC_ALL=C.UTF-8")+1
    argv[base:base]=[k+"=${"+k+"}" for k in ("TRIGGER_UNIT","TRIGGER_TIMER_MONOTONIC_USEC","INVOCATION_ID")]
    shell=str(app/"fixture_runtime_gate.py")
    argv[argv.index(shell)]=str(app/"timer_unit_entry.py")
    argv.append(str(root/"control"/"producer-closed.json"))
    return argv


def marker(file,obj):
    tmp=file.with_suffix(".pending")
    with os.fdopen(os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600),"w") as f:
        json.dump(obj,f,sort_keys=True)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp,file)


def collected_denial(raw,state,last_trigger):
    """Classify a finished, already collected gate refusal, never a success."""
    if state.get("LoadState")!="not-found" or type(last_trigger) is not int or last_trigger<=0:
        return None
    if len(raw)>16384 or not raw.endswith(b"\n"):
        return None
    try:
        lines=raw.splitlines()
        value=json.loads(lines[-1]) if lines else {}
    except (ValueError,TypeError):
        return None
    if not isinstance(value,dict) or value.get("status")!="BLOCK_BEFORE_OPENING_QUEUE":
        return None
    reason=value.get("reason")
    return reason if isinstance(reason,str) and re.fullmatch(r"[A-Z0-9_]{2,80}",reason) else None


def observer(root,nonce):
    worker=module(root/"controller/transient_fixture_unit.py","timed_observer_unit")
    env=worker.manager_env()
    need(os.getpid()==os.getpgrp() and not any(os.isatty(i) for i in (0,1,2)),"OBSERVER_NOT_SEPARATE")
    armed=t_us()
    marker(root/"control"/"observer-ready.json",{"observer_ready_us":armed})
    deadline=time.monotonic()+34
    while time.monotonic()<deadline:
        state=props(worker,worker.UNIT,env,"LoadState","ActiveState","SubState","Result","ExecMainStatus","InvocationID","Description")
        if state.get("SubState") in ("exited","failed"):
            need(state.get("Description")==description(nonce,worker.UNIT),"OBSERVER_SEES_WRONG_UNIT")
            t=props(worker,TIMER,env,"LoadState","Description","Triggers","ActiveState","SubState")
            need(t.get("Description")==description(nonce,TIMER) and t.get("Triggers")==worker.UNIT,
                 "OBSERVER_SEES_WRONG_TIMER")
            last=timer_number(worker,env,"LastTriggerUSecMonotonic")
            print(json.dumps(dict(observer_ready_us=armed,observed_us=t_us(),timer_last_trigger_us=last,
                       service_result=state.get("Result"),service_main_status=state.get("ExecMainStatus"),
                       invocation_sha256=hashlib.sha256(state["InvocationID"].encode()).hexdigest(),
                       observer_read_only=True),sort_keys=True),flush=True)
            return
        if state.get("LoadState")=="not-found":
            # --collect can remove a failed oneshot before the observer sees
            # its state. A complete private guard refusal is enough to release
            # the slot early, but only if this exact timer has triggered.
            try:
                raw=worker.verified_file(root/"unit-result.jsonl",16384)
            except (OSError,ValueError,RuntimeError):
                raw=b""
            if collected_denial(raw,state,1):
                t=props(worker,TIMER,env,"LoadState","Description","Triggers")
                if t.get("Description")==description(nonce,TIMER) and t.get("Triggers")==worker.UNIT:
                    last=timer_number(worker,env,"LastTriggerUSecMonotonic")
                    reason=collected_denial(raw,state,last)
                    if reason:
                        print(json.dumps(dict(observer_ready_us=armed,observed_us=t_us(),
                                   timer_last_trigger_us=last,service_result="collected-refusal",
                                   gate_reason=reason,observer_read_only=True),sort_keys=True),flush=True)
                        return
        time.sleep(.15)
    raise ValueError("NO_TIMED_WORKER_TERMINAL_OBSERVED")


def with_producer(h,d,arm):
    pid,master=pty.fork()
    if pid==0:
        try:
            need(os.isatty(0) and os.isatty(1) and os.tcgetpgrp(0)==os.getpgrp(),"NO_SYNTHETIC_PRODUCER_PTY")
            signal.signal(signal.SIGHUP,signal.SIG_DFL)
            with contextlib.redirect_stdout(io.StringIO()) as staged:
                h.configure(d["app"],d["state"],d["reader"],False)
            print(staged.getvalue().strip(),flush=True)
            signal.pause()
        finally:
            os._exit(10)
    reaped=False
    try:
        until=time.monotonic()+8
        data=b""
        while b"\n" not in data:
            remain=until-time.monotonic()
            need(remain>0 and select.select([master],[],[],remain)[0],"NO_FIXTURE_PRODUCER_REPORT")
            part=os.read(master,4096)
            need(part and len(data)+len(part)<=8192,"BAD_FIXTURE_PRODUCER_REPORT")
            data+=part
        reported=json.loads(data.splitlines()[0])
        pin=reported["config_sha256"]
        need(reported["no_recipient_wire_at_work"] is True and re.fullmatch(r"[a-f0-9]{64}",pin),
             "INVALID_SYNTHETIC_PRODUCER_SCOPE")
        arm_info=arm(pin)
        os.close(master);master=None
        until=time.monotonic()+3
        while time.monotonic()<until:
            found,code=os.waitpid(pid,os.WNOHANG)
            if found:
                reaped=True
                need(os.waitstatus_to_exitcode(code)==-signal.SIGHUP,"SYNTHETIC_PRODUCER_DID_NOT_HANG_UP")
                closed=t_us()
                marker(d["control"]/"producer-closed.json",
                       {"producer_exit":"SIGHUP","closed_us":closed,"config_sha256":pin,"timer":TIMER})
                return pin,pid,closed,arm_info
            time.sleep(.01)
        raise ValueError("SYNTHETIC_PRODUCER_STILL_RUNNING")
    finally:
        if master is not None:
            os.close(master)
        if not reaped:
            try:os.kill(pid,signal.SIGKILL)
            except ProcessLookupError:pass
            os.waitpid(pid,0)


def verify_timing(arm,terminal,entry,closed):
    need(terminal["observer_read_only"] is True and terminal["service_result"]=="success"
         and terminal["service_main_status"]=="0","NO_SUCCESSFUL_OBSERVED_SERVICE_EXIT")
    at=terminal["timer_last_trigger_us"]
    need(entry["event"]=="NATIVE_TIMER_TRIGGER" and entry["timer_trigger_us"]==at
         and entry["invocation_sha256"]==terminal["invocation_sha256"],"CAUSE_NOT_MATCHED_TO_NATIVE_TIMER")
    need(terminal["observer_ready_us"]<arm["armed_seen_us"]<closed<arm["timer_due_us"]<=at
         <=entry["worker_entered_us"]<=terminal["observed_us"],"AUTOMATIC_TRIGGER_ORDER_NOT_PROVEN")


def remove_pair(u,env,nonce):
    for name in (TIMER,u.UNIT):
        q=props(u,name,env,"LoadState","Description")
        if q.get("LoadState")=="not-found":
            continue
        need(q.get("LoadState")=="loaded" and q.get("Description")==description(nonce,name),
             "WILL_NOT_STOP_UNATTESTED_UNIT")
        stopped=read_for(u,[u.SYSTEMCTL,"--user","--no-ask-password","stop",name],env,deadline=8)
        need(stopped.returncode==0,"TEMPORARY_FIXTURE_STOP_UNCERTAIN")
    end=time.monotonic()+3
    while time.monotonic()<end:
        if all(props(u,name,env,"LoadState").get("LoadState")=="not-found" for name in (TIMER,u.UNIT)):
            return
        time.sleep(.05)
    raise ValueError("TIMER_OR_WORKER_NOT_COLLECTED")


def snapshot_failure(u,root,error):
    """Preserve typed output before retiring the exact disposable scratch."""
    reason=str(error) if isinstance(error,ValueError) else "TIMER_CONTROLLER_FAILURE"
    if re.fullmatch(r"[A-Z0-9_]{2,80}",reason) is None:
        reason="TIMER_CONTROLLER_FAILURE"
    receipt={"status":"TIMER_TRIAL_FAILED","controller_reason":reason,
             "timer_entry_recognized":False,"before_queue_denial_observed":False}
    if u is None:
        return receipt
    try:
        lines=u.verified_file(root/"unit-result.jsonl",16384).splitlines()
        for line in lines:
            value=json.loads(line)
            if value.get("event")=="NATIVE_TIMER_TRIGGER":
                receipt["timer_entry_recognized"]=True
            if value.get("status")=="BLOCK_BEFORE_OPENING_QUEUE":
                cause=value.get("reason")
                if type(cause) is str and re.fullmatch(r"[A-Z0-9_]{2,80}",cause):
                    receipt["before_queue_denial_observed"]=True
                    receipt["gate_reason"]=cause
                ec=value.get("ip_probe_errno")
                if type(ec) is int and 1<=ec<=4095:
                    receipt["gate_errno"]=ec
    except (OSError,ValueError,RuntimeError,AttributeError):
        pass
    return receipt


def run(capsule):
    need(os.uname().machine=="aarch64" and os.geteuid()==1001 and Path.home()==Path("/home/ubuntu"),
         "REQUIRES_EXISTING_ORDINARY_ARM_TARGET")
    os.umask(0o077)
    portable=module(HERE/"portable_timer_witness.py","timer_portable_causal_witness")
    x=module(HERE/"transient_fixture_capsule.py","timer_capsule")
    root=Path(tempfile.mkdtemp(prefix="jarvis-m01-transient.",dir=Path.home())).resolve()
    safe_remove=True
    u=None; proc=None; env=None; nonce=secrets.token_hex(16); failure=None
    try:
        pins=x.unpack(capsule,root,CAPSULE_SHA)
        d={"state":root/"state","reader":root/"reader","control":root/"control",
           "app":root/"unpack"/x.RUNTIME,"controller":root/"controller"}
        for k in ("state","reader","control"):d[k].mkdir(mode=0o700)
        h=module(d["controller"]/"test_packaged_service.py","timer_signed_fixture")
        u=module(d["controller"]/"transient_fixture_unit.py","timer_unit_controls")
        probe=module(d["controller"]/"user_service_preflight.py","timer_existing_runtime")
        b=probe.snapshot()
        need(b["ordinary_nonroot"] and b["current_user_manager_reachable"] and b["delegate"]=="yes"
             and set(b["controller_candidates"])=={"cpu","memory","pids"},"EXISTING_ORDINARY_MANAGER_REQUIRED")
        env=u.manager_env()
        need(all(props(u,n,env,"LoadState")["LoadState"]=="not-found" for n in (TIMER,u.UNIT)),
             "FIXTURE_UNIT_NAME_ALREADY_USED")
        with (d["app"]/"timer_unit_entry.py").open("xb") as f:f.write((HERE/"timer_unit_entry.py").read_bytes())
        print(json.dumps(portable.intent(nonce,worker_pin=pins["worker_pin"],capsule_sha=CAPSULE_SHA,
                                        receipt_sha=RECEIPT_SHA),sort_keys=True),flush=True)
        proc=subprocess.Popen([sys.executable,"-IBS",str(Path(__file__).resolve()),"observer",str(root),nonce],
             start_new_session=True,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
             cwd=root,env={"HOME":str(root),"PATH":"/usr/bin:/bin","LC_ALL":"C.UTF-8"})
        deadline=time.monotonic()+3
        while not (d["control"]/"observer-ready.json").is_file():
            need(proc.poll() is None and time.monotonic()<deadline,"SEPARATE_OBSERVER_NOT_READY")
            time.sleep(.02)
        def arm(pin):
            nonlocal safe_remove
            argv=timed_plan(u,root,d["app"],pin,nonce)
            for name in ("unit-result.jsonl","unit-stderr"):
                os.close(os.open(root/name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600))
            safe_remove=False
            response=u.invoke(argv,env,deadline=5)
            need(response.returncode==0,"TIMER_INSTALLATION_REQUEST_DID_NOT_SUCCEED")
            t=props(u,TIMER,env,"LoadState","Description","ActiveState","Triggers","SubState")
            need(t.get("Description")==description(nonce,TIMER) and t.get("ActiveState")=="active"
                 and t.get("SubState")=="waiting" and t.get("Triggers")==u.UNIT,"SINGLE_NATIVE_TIMER_NOT_ARMED")
            due=timer_number(u,env,"NextElapseUSecMonotonic")
            need(timer_number(u,env,"LastTriggerUSecMonotonic")==0 and due-t_us()>=2500000,
                 "NOT_ENOUGH_TIME_BEFORE_TIMER_FOR_SYNTHETIC_HANGUP")
            return {"armed_seen_us":t_us(),"timer_due_us":due}
        pin,pid,closed,arming=with_producer(h,d,arm)
        out,err=proc.communicate(timeout=36)
        need(proc.returncode==0 and 0<len(out)<=4096,"NO_SEPARATE_OBSERVER_TERMINAL")
        seen=json.loads(out)
        if seen.get("service_result")=="collected-refusal":
            need(seen.get("observer_read_only") is True and seen.get("timer_last_trigger_us",0)>closed,
                 "COLLECTED_REFUSAL_NOT_TIED_TO_THIS_TIMER")
            raise ValueError("COLLECTED_FIXTURE_REFUSED_BEFORE_QUEUE")
        logs=u.verified_file(root/"unit-result.jsonl",16384).splitlines()
        need(len(logs)==3,"NATIVE_TIMER_OR_WORKER_PROOF_MISSING")
        e=json.loads(logs[0])
        verify_timing(arming,seen,e,closed)
        work=u.verify_lines(b"\n".join(logs[1:]))
        need(work["outcome"]=="FIXTURE_WAKE_VERIFIED","WORKER_MISSING_VERIFIED_OUTPUT")
        remove_pair(u,env,nonce)
        safe_remove=True
        shutil.rmtree(d["state"]/"mirror.git")
        result=h.separate([d["controller"]/"test_packaged_service.py","--deliver",d["app"],d["state"],d["reader"],pin],
             d["app"],{pid,proc.pid})
        need(result["local_release_frames"]==1 and result["fixture_results"]==[7,19,3]
             and result["decisive_ref"]=="E04:1 TEST/FAIL" and result["source_available"] is False
             and result["readback_wrote_store"] is False
             and result["verified_same_native_receipt_sha256"]==RECEIPT_SHA,"EXACT_RECEIPT_NOT_READ_BACK")
        causal=portable.collect(arming,seen,e,closed,t_us(),nonce=nonce,worker_pin=pins["worker_pin"],
                                capsule_sha=CAPSULE_SHA,receipt_sha=result["verified_same_native_receipt_sha256"])
        return {"schema":"JARVIS-M01-NATIVE-ONE-SHOT-TIMER-PROOF/2","worker_pin":pins["worker_pin"],
                "portable_causal_witness":causal,
                "capsule_sha256":CAPSULE_SHA,"timer_armed_before_synthetic_sighup":True,
                "native_manager_trigger_cross_checked":True,"separate_observer_read_only":True,
                "actual_systemd_exit":0,"receipt_sha256":RECEIPT_SHA,"fixture_results":result["fixture_results"],
                "decisive_ref":result["decisive_ref"],"kernel_limits":work["kernel_limits"],"ip_socket_creation_blocked":True,
                "timer_and_unit_absent":True,"private_scratch_removed":True,
                "last_logout_or_reboot":False,"persistent_setup_or_route":False}
    except Exception as error:
        failure=snapshot_failure(u,root,error)
        raise
    finally:
        if proc is not None and proc.poll() is None:
            os.killpg(proc.pid,signal.SIGKILL);proc.communicate()
        if not safe_remove and u and env:
            try:
                remove_pair(u,env,nonce)
                safe_remove=True
            except Exception:
                pass
        if safe_remove:
            shutil.rmtree(root)
        if failure is not None:
            print(json.dumps({**failure,"trial_scratch_removed":not root.exists()},
                             sort_keys=True),flush=True)


if __name__=="__main__":
    if len(sys.argv)==4 and sys.argv[1]=="observer":
        observer(Path(sys.argv[2]),sys.argv[3])
    elif len(sys.argv)==3 and sys.argv[1]=="run-authorized-ordinary-arm-timer-fixture":
        print(json.dumps(run(Path(sys.argv[2]).resolve(strict=True)),sort_keys=True))
    else:
        raise ValueError("OPERATION_NOT_SELECTED")
