"""One timer-trigger assertion. Never starts or installs a service itself."""
import errno
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import time

TIMER="jarvis-advice-user-fixture.timer"


def trigger(meta, marker, pin, now):
    if (meta["TRIGGER_UNIT"]!=TIMER or not re.fullmatch(r"[a-f0-9]{32}",meta["INVOCATION_ID"])
            or not re.fullmatch(r"[0-9]{1,20}",meta["TRIGGER_TIMER_MONOTONIC_USEC"])):
        raise ValueError("UNATTESTED_NATIVE_TIMER_TRIGGER")
    at=int(meta["TRIGGER_TIMER_MONOTONIC_USEC"])
    if (marker.keys()!={"producer_exit","closed_us","config_sha256","timer"} or
        marker["producer_exit"]!="SIGHUP" or marker["timer"]!=TIMER or marker["config_sha256"]!=pin or
        type(marker["closed_us"]) is not int or not 0<marker["closed_us"]<at<=now):
        raise ValueError("NO_PRECEDING_SYNTHETIC_TTY_HANGUP")
    return {"event":"NATIVE_TIMER_TRIGGER","timer_trigger_us":at,"worker_entered_us":now,
            "invocation_sha256":hashlib.sha256(meta["INVOCATION_ID"].encode()).hexdigest()}


def main():
    if len(sys.argv)!=4 or os.geteuid()==0 or os.getpid()!=os.getpgrp() or any(os.isatty(i) for i in (0,1,2)):
        raise ValueError("ORDINARY_DETACHED_FIXTURE_REQUIRED")
    # Match the timer planner and the existing runtime gate: STATE PIN, with
    # the extra detached-producer marker in the final position.
    state=Path(sys.argv[1])
    pin=sys.argv[2]
    marker=Path(sys.argv[3])
    if not re.fullmatch(r"[a-f0-9]{64}",pin):
        raise ValueError("INVALID_CONFIG_PIN")
    if not state.is_absolute() or marker!=state.parent/"control"/"producer-closed.json":
        raise ValueError("OUTSIDE_FIXED_FIXTURE_SCRATCH")
    fd=os.open(marker,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC)
    with os.fdopen(fd,"rb") as f:
        s=os.fstat(f.fileno())
        if not stat.S_ISREG(s.st_mode) or s.st_nlink!=1 or s.st_uid!=os.geteuid() or s.st_mode&0o077:
            raise ValueError("UNTRUSTED_PRODUCER_TERMINAL")
        raw=f.read(1025)
        if not 0<len(raw)<=1024:
            raise ValueError("INVALID_PRODUCER_TERMINAL")
    meta={k:os.environ.get(k,"") for k in ("TRIGGER_UNIT","TRIGGER_TIMER_MONOTONIC_USEC","INVOCATION_ID")}
    seen=trigger(meta,json.loads(raw),pin,time.monotonic_ns()//1000)
    print(json.dumps(seen,sort_keys=True),flush=True)
    guard=Path(__file__).resolve().with_name("fixture_runtime_gate.py")
    if not guard.is_file() or guard.resolve()!=guard:
        raise ValueError("PINNED_RUNTIME_GATE_MISSING")
    for k in meta:
        os.environ.pop(k,None)
    os.execv(sys.executable,[sys.executable,"-IBS",str(guard),str(state),pin])


if __name__=="__main__":
    try:
        main()
    except (OSError,ValueError) as exc:
        reason=(str(exc) if isinstance(exc,ValueError) else
                "PRODUCER_TERMINAL_ABSENT_AT_TRIGGER" if exc.errno==errno.ENOENT else "TIMER_ENTRY_IO")
        print(json.dumps({"status":"BLOCK_BEFORE_OPENING_QUEUE","reason":reason}),flush=True)
        raise SystemExit(2)
