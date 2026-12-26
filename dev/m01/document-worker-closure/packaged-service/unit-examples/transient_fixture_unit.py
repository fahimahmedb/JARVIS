"""Plan/measure the single temporary user's fixture unit; no installation path.

The plan has no side effects; the optional runner is not exposed as a CLI. The surrounding
authorised host controller must stage the separately verified fixture, prearm
and observe the producer PTY loss, and retain the independent signed reader.
"""
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import time

UNIT="jarvis-advice-user-fixture.service"
SYSTEMD_RUN="/usr/bin/systemd-run"
SYSTEMCTL="/usr/bin/systemctl"
CLEAN="not-found"
PROPERTIES=(
    "Type=oneshot","UMask=0077","Restart=no","TimeoutStartSec=20s",
    "TimeoutStopSec=5s","KillMode=control-group","TasksMax=8","MemoryMax=128M",
    "CPUQuota=25%","NoNewPrivileges=yes","PrivateNetwork=yes",
    "RestrictAddressFamilies=AF_UNIX","PrivateTmp=yes","ProtectSystem=strict",
    "StandardInput=null",
)


class Refused(RuntimeError):
    pass


def need(ok,reason):
    if not ok:
        raise Refused(reason)


def path_token(path):
    v=str(path)
    need(isinstance(path,Path) and path.is_absolute() and ".." not in path.parts
         and bool(re.fullmatch(r"/[a-zA-Z0-9._/-]{1,250}",v)),"UNSAFE_FIXTURE_PATH")
    return v


def plan(root,app,pin):
    rp,ap=map(path_token,(root,app))
    need(root.name.startswith("jarvis-m01-transient.") and " " not in rp,"WRONG_TRIAL_ROOT")
    scratch=root/"state"
    need(app.is_relative_to(root) and not app.is_relative_to(scratch),"STAGE_NOT_ISOLATED")
    need(type(pin) is str and re.fullmatch(r"[a-f0-9]{64}",pin),"BAD_CONFIGURATION_DIGEST")
    paths=(f"ReadOnlyPaths={ap}",f"ReadWritePaths={path_token(scratch)}",
           f"WorkingDirectory={ap}",
           f"StandardOutput=append:{rp}/unit-result.jsonl",f"StandardError=append:{rp}/unit-stderr")
    return [SYSTEMD_RUN,"--user","--wait","--collect","--no-ask-password",f"--unit={UNIT}",
            "--expand-environment=no",
            *["--property="+prop for prop in (*PROPERTIES,*paths)],"--",
            "/usr/bin/env","-i","PATH=/usr/bin:/bin",f"HOME={path_token(scratch)}","LC_ALL=C.UTF-8",
            "GIT_CONFIG_NOSYSTEM=1","GIT_CONFIG_GLOBAL=/dev/null",
            "/usr/bin/setsid","--fork","--wait","/usr/bin/python3","-IBS",
            f"{ap}/fixture_runtime_gate.py",path_token(scratch),pin]


def manager_env():
    uid=os.geteuid()
    need(uid>0,"ORDINARY_UID_REQUIRED")
    runtime=Path("/run/user")/str(uid)
    try:
        private=runtime/"systemd/private"
        directory=runtime.lstat()
        endpoint=private.lstat()
        need(runtime.resolve(strict=True)==runtime and private.resolve(strict=True)==private
             and stat.S_ISDIR(directory.st_mode) and directory.st_uid==uid and not directory.st_mode&0o077
             and stat.S_ISSOCK(endpoint.st_mode) and endpoint.st_uid==uid,"USER_MANAGER_SOCKET_NOT_PROVEN")
    except OSError as exc:
        raise Refused("USER_MANAGER_SOCKET_NOT_PROVEN") from exc
    return {"PATH":"/usr/bin:/bin","LC_ALL":"C","XDG_RUNTIME_DIR":str(runtime),
            "SYSTEMD_COLORS":"0","SYSTEMD_PAGER":"cat","HOME":"/nonexistent"}


def invoke(argv,env,deadline=3):
    return subprocess.run(argv,env=env,stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=False,text=True,timeout=deadline)


def load_state(env):
    command=[SYSTEMCTL,"--user","--no-pager","show","--property=LoadState","--value",UNIT]
    p=invoke(command,env)
    line=p.stdout.strip()
    need(len(p.stdout)<256 and line in {CLEAN,"loaded","masked","error","bad-setting","stub","merged"},
         "UNIT_LOAD_STATE_UNCERTAIN")
    need(p.returncode==0 or line==CLEAN,"UNIT_LOAD_STATE_UNCERTAIN")
    return line


def collected(env):
    timeout=time.monotonic()+2
    while time.monotonic()<timeout:
        if load_state(env)==CLEAN:
            return True
        time.sleep(.025)
    return False


def verified_file(path,maximum):
    info=path.lstat()
    need(stat.S_ISREG(info.st_mode) and 0<info.st_size<=maximum and info.st_uid==os.geteuid()
         and info.st_nlink==1 and not info.st_mode&0o077,"UNIT_RECEIPT_INVALID")
    with os.fdopen(os.open(path,os.O_NOFOLLOW|os.O_RDONLY|os.O_NONBLOCK),"rb") as f:
        opened=os.fstat(f.fileno())
        need((opened.st_ino,opened.st_dev)==(info.st_ino,info.st_dev),"UNIT_RECEIPT_REPLACED")
        raw=f.read(maximum+1)
        need(len(raw)<=maximum,"UNIT_RECEIPT_TOO_LONG")
    return raw


def verify_lines(raw):
    lines=raw.splitlines()
    need(len(lines) in (1,2),"UNIT_REPORT_COUNT_WRONG")
    first=json.loads(lines[0])
    if len(lines)==1 and first.get("status")=="BLOCK_BEFORE_OPENING_QUEUE":
        result={"outcome":"BLOCK_BEFORE_OPENING_QUEUE","reason":first.get("reason")}
        number=first.get("ip_probe_errno")
        if first.get("reason")=="IP_SOCKET_RESTRICTION_UNKNOWN" and type(number) is int and 1<=number<=4095:
            result["ip_probe_errno"]=number
        return result
    need(len(lines)==2 and first.get("status")=="FIXTURE_RUNTIME_OBSERVED"
         and first.get("ip_socket_creation_blocked") is True,"MISSING_KERNEL_GUARD_PASS")
    limits=first.get("limits")
    names={"memory_max_bytes","pids_max","cpu_max_quota","cpu_max_period"}
    need(type(limits) is dict and limits.keys()==names and all(type(v) is int and v>0 for v in limits.values())
         and limits["memory_max_bytes"]<=128*1024*1024 and limits["pids_max"]<=8
         and limits["cpu_max_quota"]*4<=limits["cpu_max_period"],"KERNEL_LIMITS_NOT_EFFECTIVE")
    last=json.loads(lines[1])
    need(last.get("verified")==1 and last.get("is_non_admin") is True
         and last.get("recipient_authority_present") is False
         and last.get("companions")==["PRIVATE_COMPANION_CHECKPOINTED"],"FALSE_WORKER_SUCCESS")
    return {"outcome":"FIXTURE_WAKE_VERIFIED","kernel_limits":first.get("limits"),"wake":last}


def terminal_details(code,stdout,stderr,raw):
    # systemd v255 may fail the Type=oneshot start job before --wait can
    # return the guard's code 2. The guard's private output is the evidence
    # here, not a guess from the client's numeric status alone.
    source=(stdout[-4096:]+"\n"+stderr[-4096:])
    status=re.findall(r"^Main processes terminated with: code=exited/status=([0-9]{1,3})$",source,re.M)
    results=re.findall(r"^Finished with result: (success|exit-code|signal|timeout|resources|protocol|oom-kill)$",source,re.M)
    detail={}
    if len(status)==1:
        detail["main_exit_status"]=int(status[0])
    if len(results)==1:
        detail["manager_result"]=results[0]
    if raw:
        result=verify_lines(raw)
        if result["outcome"]=="FIXTURE_WAKE_VERIFIED":
            need(code==0 and detail.get("main_exit_status",0)==0,"UNIT_AND_PAYLOAD_TERMINALS_DISAGREE")
        else:
            need(code in (1,2) and detail.get("main_exit_status",2)==2,
                 "UNIT_AND_PAYLOAD_TERMINALS_DISAGREE")
        return {**result,**detail}
    if "Failed to start transient service unit:" in source:
        reason="MANAGER_REFUSED_TRANSIENT_START"
    elif f"Job for {UNIT} failed" in source:
        reason="ONESHOT_START_JOB_FAILED_BEFORE_GUARD_REPORT"
    elif detail:
        reason="MANAGER_TERMINAL_WITHOUT_GUARD_RECEIPT"
    else:
        reason="NO_KNOWN_MANAGER_TERMINAL"
    return {"outcome":"START_OR_GUARD_NOT_OBSERVED","start_observation":reason,**detail}


def run_single(root,app,pin):
    argv=plan(root,app,pin)
    need(root.resolve(strict=True)==root and app.resolve(strict=True)==app,"NONCANONICAL_STAGE")
    s=root.stat()
    need(s.st_uid==os.geteuid() and stat.S_ISDIR(s.st_mode) and not s.st_mode&0o077,
         "FIXTURE_WORK_ROOT_NOT_PRIVATE")
    need(not any(os.path.lexists(root/name) for name in ("unit-result.jsonl","unit-stderr")),
         "UNIT_TRIAL_ALREADY_ATTEMPTED")
    env=manager_env()
    need(load_state(env)==CLEAN,"FIXTURE_UNIT_NAME_ALREADY_USED")
    # At most one StartTransientUnit request. No fallback or reuse on uncertain exit.
    for name in ("unit-result.jsonl","unit-stderr"):
        os.close(os.open(root/name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600))
    try:
        process=invoke(argv,env,deadline=33)
    except subprocess.TimeoutExpired as exc:
        # Killing the client does not kill its service. A timeout is never a
        # retry invitation: the wrapper preserves the scratch if not collected.
        need(collected(env),"UNIT_STATE_UNCERTAIN_AFTER_CLIENT_TIMEOUT")
        raise Refused("UNIT_CLIENT_TIMEOUT_NO_RETRY") from exc
    need(collected(env),"FIXTURE_UNIT_NOT_COLLECTED")
    receipt=root/"unit-result.jsonl"
    raw=verified_file(receipt,16*1024) if receipt.stat().st_size else None
    result=terminal_details(process.returncode,process.stdout,process.stderr,raw)
    return {**result,"systemd_run_code":process.returncode,"unit_collected":True}
