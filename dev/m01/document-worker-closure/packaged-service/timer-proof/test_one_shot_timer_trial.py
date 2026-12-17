"""Plan/clock checks for a native user timer; never starts a manager or unit."""
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import subprocess
import shutil
import sys
import time

HERE=Path(__file__).resolve().parent
def load(path,name):
    s=importlib.util.spec_from_file_location(name,path)
    m=importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m

u=load(HERE.parent/"unit-examples/transient_fixture_unit.py","unit")
t=load(HERE/"one_shot_timer_trial.py","trial")
e=load(HERE/"timer_unit_entry.py","entry")

def reject(want,fn):
    try:
        fn()
    except ValueError as exc:
        assert str(exc)==want,(str(exc),want)
    else:
        raise AssertionError("incorrectly accepted "+want)

target=Path("/home/test/jarvis-m01-transient.Xc01")
pin="a"*64; nonce="b"*32
argv=t.timed_plan(u,target,target/"pkg"/"app",pin,nonce)
assert argv[:4]==[u.SYSTEMD_RUN,"--user","--collect","--no-ask-password"]
assert [x for x in argv if x.startswith(("--on-","--timer-property=Persistent", "--timer-property=WakeSystem"))]==[
    "--on-active=10s","--timer-property=Persistent=no","--timer-property=WakeSystem=no"]
assert not any(k in argv[:argv.index("--")] for k in ("--wait","--pty","--pipe","--system","--uid","sudo"))
assert argv.count("--property=PrivateNetwork=yes")==argv.count("--property=RestrictAddressFamilies=AF_UNIX")==1
assert argv.count("--property=TimeoutStartSec=20s")==argv.count("--property=CPUQuota=25%")==1
assert "TRIGGER_UNIT=${TRIGGER_UNIT}" in argv and "/usr/bin/env" in argv and "-i" in argv
assert argv[-3:]==[str(target/"state"),pin,str(target/"control"/"producer-closed.json")]

m=dict(TRIGGER_UNIT=t.TIMER,TRIGGER_TIMER_MONOTONIC_USEC="70",INVOCATION_ID="c"*32)
marker=dict(timer=t.TIMER,closed_us=50,producer_exit="SIGHUP",config_sha256=pin)
entry=e.trigger(m,marker,pin,75)
assert entry["timer_trigger_us"]==70 and entry["worker_entered_us"]==75
reject("UNATTESTED_NATIVE_TIMER_TRIGGER",lambda:e.trigger(dict(m,TRIGGER_UNIT="not-a-timer"),marker,pin,75))
reject("UNATTESTED_NATIVE_TIMER_TRIGGER",lambda:e.trigger(dict(m,TRIGGER_TIMER_MONOTONIC_USEC="bad"),marker,pin,75))
reject("NO_PRECEDING_SYNTHETIC_TTY_HANGUP",lambda:e.trigger(m,dict(marker,closed_us=70),pin,75))
reject("NO_PRECEDING_SYNTHETIC_TTY_HANGUP",lambda:e.trigger(m,dict(marker,config_sha256="b"*64),pin,75))
reject("NO_PRECEDING_SYNTHETIC_TTY_HANGUP",lambda:e.trigger(m,dict(marker,producer_exit="closed"),pin,75))
arm=dict(armed_seen_us=45,timer_due_us=68)
observed=dict(observer_ready_us=20,observed_us=78,timer_last_trigger_us=70,service_result="success",
              service_main_status="0",invocation_sha256=entry["invocation_sha256"],observer_read_only=True)
t.verify_timing(arm,observed,entry,50)
reject("CAUSE_NOT_MATCHED_TO_NATIVE_TIMER",lambda:t.verify_timing(arm,dict(observed,timer_last_trigger_us=69),entry,50))
reject("CAUSE_NOT_MATCHED_TO_NATIVE_TIMER",lambda:t.verify_timing(arm,dict(observed,invocation_sha256="e"*64),entry,50))
reject("AUTOMATIC_TRIGGER_ORDER_NOT_PROVEN",lambda:t.verify_timing(arm,observed,entry,68))
reject("NO_SUCCESSFUL_OBSERVED_SERVICE_EXIT",lambda:t.verify_timing(arm,dict(observed,service_main_status="2"),entry,50))

with tempfile.TemporaryDirectory(prefix="jarvis-m01-transient.") as d:
    p=Path(d)/u.UNIT
    app=Path(d)/"pkg"/"app";app.mkdir(parents=True)
    (Path(d)/"state").mkdir()
    generated=t.timed_plan(u,Path(d),app,pin,nonce)
    cut=generated.index("--")
    options=[x.removeprefix("--property=") for x in generated[:cut] if x.startswith("--property=")]
    p.write_text("[Unit]\nDescription=Syntax only\n[Service]\n"+"\n".join(options)+"\nExecStart="+" ".join(generated[cut+1:])+"\n")
    timer=Path(d)/t.TIMER
    timer.write_text("[Timer]\nUnit="+u.UNIT+"\nOnActiveSec=10s\n"+"\n".join(
       x.removeprefix("--timer-property=") for x in generated[:cut] if x.startswith("--timer-property=") and not x.startswith("--timer-property=Description="))+"\n")
    q=subprocess.run(["/usr/bin/systemd-analyze","verify","--man=no",str(p),str(timer)],capture_output=True,text=True,timeout=10)
    assert q.returncode==0 and not q.stderr.strip(),q.stderr
with tempfile.TemporaryDirectory(prefix="jarvis-m01-transient.") as d:
    root=Path(d)
    entry=root/"timer_unit_entry.py"
    shutil.copyfile(HERE/entry.name,entry)
    guard=root/"fixture_runtime_gate.py"
    guard.write_text("import json,os,sys\nprint(json.dumps(dict(stub_only=True,args=sys.argv[1:],"
                     "trigger_env_removed=not any(k.startswith('TRIGGER_') for k in os.environ))))\n")
    ctl=root/"control";ctl.mkdir(mode=0o700)
    boundary=ctl/"producer-closed.json"
    n=time.monotonic_ns()//1000
    boundary.write_text(json.dumps(dict(timer=t.TIMER,closed_us=n-200,producer_exit="SIGHUP",config_sha256=pin)))
    boundary.chmod(0o600)
    env={"PATH":"/usr/bin:/bin","LC_ALL":"C", "TRIGGER_UNIT":t.TIMER,
         "TRIGGER_TIMER_MONOTONIC_USEC":str(n-100),"INVOCATION_ID":"c"*32}
    argv=["/usr/bin/setsid","--fork","--wait",sys.executable,"-IBS",entry,root/"state",pin,boundary]
    reached=subprocess.run(argv,env=env,stdin=subprocess.DEVNULL,capture_output=True,text=True,timeout=5)
    payload=[json.loads(line) for line in reached.stdout.splitlines()]
    assert reached.returncode==0 and len(payload)==2
    assert payload[0]["event"]=="NATIVE_TIMER_TRIGGER" and payload[0]["timer_trigger_us"]==n-100
    assert payload[1]==dict(stub_only=True,args=[str(root/"state"),pin],trigger_env_removed=True)
    no_queue=u.verified_file
    proof=root/"unit-result.jsonl"
    proof.write_text(json.dumps(dict(status="BLOCK_BEFORE_OPENING_QUEUE",reason="IP_SOCKET_RESTRICTION_UNKNOWN",ip_probe_errno=105))+"\n")
    proof.chmod(0o600)
    snapshot=t.snapshot_failure(u,root,ValueError("NO_SEPARATE_OBSERVER_TERMINAL"))
    assert snapshot==dict(status="TIMER_TRIAL_FAILED",controller_reason="NO_SEPARATE_OBSERVER_TERMINAL",
                          timer_entry_recognized=False,before_queue_denial_observed=True,
                          gate_reason="IP_SOCKET_RESTRICTION_UNKNOWN",gate_errno=105)
    assert not (root/"state").exists()
gone={"LoadState":"not-found"}
old=b'{"status":"BLOCK_BEFORE_OPENING_QUEUE","reason":"IP_SOCKET_RESTRICTION_UNKNOWN"}\n'
assert t.collected_denial(old,gone,70)=="IP_SOCKET_RESTRICTION_UNKNOWN"
assert t.collected_denial(old,gone,0) is None
assert t.collected_denial(old,{"LoadState":"loaded"},70) is None
assert t.collected_denial(old[:-1],gone,70) is None
assert t.collected_denial(b'{"status":"DEV_WAKE_REFUSED","reason":"NATIVE_OR_IO"}\n',gone,70) is None
print(json.dumps(dict(assertions=29,actual_systemd_syntax_verify_exit=q.returncode,real_timers_started=0,
                      oracle_contacted=False,case="temporary native one-shot; no cold claim"),sort_keys=True))
