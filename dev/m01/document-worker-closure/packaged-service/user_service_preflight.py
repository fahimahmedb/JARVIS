#!/usr/bin/env python3
"""Read-only selection of an existing, ordinary systemd user runtime.

Checks the minimum that changes whether a reboot-capable fixture trial can
reuse the current account. Does not log in, change linger, start any unit,
bootstrap an account, access its application state, or grant authorization.
"""
import json
import os
from pathlib import Path
import re
import stat
import subprocess

SYSTEMD={"systemctl":"/usr/bin/systemctl","loginctl":"/usr/bin/loginctl"}


def properties(stdout,keys):
    lines=stdout.splitlines()
    out={}
    for line in lines:
        k,separator,v=line.partition("=")
        if not separator or k in out or k not in keys or len(v)>256 or any(ord(c)<32 for c in v):
            return {}
        out[k]=v
    return out


def select(observed):
    if not observed["ordinary_nonroot"]:
        return "BLOCK_NON_ADMIN_IDENTITY_REQUIRED"
    if not observed["system_manager_seen"]:
        return "NO_SYSTEMD_HOST_EVIDENCE"
    if not observed["current_user_socket_valid"] or not observed["current_user_manager_reachable"]:
        return "BLOCK_EXISTING_USER_MANAGER_NOT_PROVEN"
    if observed["linger"]=="no":
        return "BLOCK_BOOT_PERSISTENCE_NOT_ENABLED"
    if observed["linger"]!="yes":
        return "BLOCK_BOOT_PERSISTENCE_UNKNOWN"
    if observed["delegate"]!="yes" or not all(c in observed["controller_candidates"] for c in ("cpu","memory","pids")):
        return "BLOCK_RESOURCE_SCOPE_CANDIDATE_NOT_PROVEN"
    return "ELIGIBLE_FOR_SEPARATELY_ADMITTED_FIXTURE_START"


def small(path,n=300):
    try:
        with path.open("rb") as f:
            raw=f.read(n+1)
        return raw.decode("ascii").strip() if len(raw)<=n else ""
    except (OSError,ValueError):
        return ""


def user_socket(root,uid):
    try:
        if root.resolve(strict=True)!=root:
            return False
        d=root.lstat()
        sock=root/"systemd/private"
        if sock.resolve(strict=True)!=sock:
            return False
        s=sock.lstat()
        return (stat.S_ISDIR(d.st_mode) and d.st_uid==uid and not(d.st_mode&0o077)
                and stat.S_ISSOCK(s.st_mode) and s.st_uid==uid)
    except OSError:
        return False


def command(label,args,runtime):
    try:
        p=subprocess.run([SYSTEMD[label],*args],capture_output=True,check=False,text=True,timeout=2,
                         env={"HOME":"/nonexistent","PATH":"/usr/bin:/bin","LC_ALL":"C",
                              "XDG_RUNTIME_DIR":str(runtime),"SYSTEMD_COLORS":"0","SYSTEMD_PAGER":"cat"},
                         stdin=subprocess.DEVNULL)
        return p.stdout if p.returncode==0 and len(p.stdout)<4096 else ""
    except (OSError,ValueError,subprocess.TimeoutExpired):
        return ""


def snapshot():
    uid=os.geteuid()
    runtime=Path("/run/user")/str(uid)
    osmgr=small(Path("/proc/1/comm"))=="systemd" and Path("/run/systemd/system").is_dir()
    has_socket=osmgr and user_socket(runtime,uid)
    observed=dict(ordinary_nonroot=uid>0,system_manager_seen=osmgr,
        current_user_socket_valid=has_socket,current_user_manager_reachable=False,
        linger="UNKNOWN",delegate="UNKNOWN",controller_candidates=[])
    if uid==0 or not has_socket:
        return observed
    version=properties(command("systemctl",["--user","show","--property=Version"],runtime),{"Version"}).get("Version","")
    observed["current_user_manager_reachable"]=bool(re.fullmatch(r"[a-zA-Z0-9_().~+ -]{1,120}",version))
    if not observed["current_user_manager_reachable"]:
        return observed
    session=properties(command("loginctl",["show-user",str(uid),"--property=RuntimePath","--property=Linger"],runtime),
                       {"RuntimePath","Linger"})
    if session.get("RuntimePath")==str(runtime) and session.get("Linger") in ("yes","no"):
        observed["linger"]=session["Linger"]
    unit=properties(command("systemctl",["show",f"user@{uid}.service","--property=Delegate","--property=ControlGroup"],
                            runtime),{"Delegate","ControlGroup"})
    group=unit.get("ControlGroup","")
    expected=f"/user.slice/user-{uid}.slice/user@{uid}.service"
    # Both properties must come from the normal user service on this UID.
    # These are available controllers only, not a proof of effective limits.
    if group==expected and unit.get("Delegate") in ("yes","no"):
        observed["delegate"]=unit["Delegate"]
        controllers=small(Path("/sys/fs/cgroup"+expected)/"cgroup.controllers").split()
        observed["controller_candidates"]=sorted(set(controllers)&{"cpu","memory","pids"})
    return observed


def main():
    observed=snapshot()
    print(json.dumps({"schema":"JARVIS-M01-USER-SERVICE-PREFLIGHT/1","observed":observed,
        "decision":select(observed),"user_manager_changed":False,"unit_started":False,
        "effectively_enforced_resource_limits":False,"reboot_persistence_proven":False},sort_keys=True,indent=2))


if __name__=="__main__":
    main()
