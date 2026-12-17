#!/usr/bin/env python3
"""Fail closed inside the fixture unit before opening its queue.

Read effective leaf cgroup limits and try only socket creation (no bind/connect).
On PASS replace the current detached process with the fixture worker, keeping
its exact PID, process group, network namespace and cgroup. Does not install.
"""
import errno
import json
import os
from pathlib import Path,PurePosixPath
import re
import socket
import sys

CG=Path("/sys/fs/cgroup")
MAX_MEMORY=128*1024*1024
MAX_PIDS=8


class Block(RuntimeError):
    def __init__(self,reason,ip_errno=None):
        super().__init__(reason)
        self.ip_errno=ip_errno


def need(ok,reason):
    if not ok:
        raise Block(reason)


def parse_group(text):
    unified=[line[3:] for line in text.splitlines() if line.startswith("0::")]
    need(len(unified)==1,"UNIFIED_CGROUP_UNKNOWN")
    raw=unified[0]
    part=PurePosixPath(raw)
    need(part.is_absolute() and ".." not in part.parts and part.name=="jarvis-advice-user-fixture.service",
         "NOT_THE_EXACT_FIXTURE_UNIT")
    return part


def number(raw,reason):
    need(type(raw) is str and re.fullmatch(r"[1-9][0-9]{0,20}",raw),reason)
    return int(raw)


def possible_limits(mem,pids,cpu):
    memory=number(mem,"MEMORY_BOUND_NOT_OBSERVED")
    maximum_pids=number(pids,"PROCESS_BOUND_NOT_OBSERVED")
    fields=cpu.split()
    need(len(fields)==2,"CPU_BOUND_NOT_OBSERVED")
    quota,period=(number(v,"CPU_BOUND_NOT_OBSERVED") for v in fields)
    need(memory<=MAX_MEMORY,"MEMORY_BOUND_TOO_HIGH")
    need(maximum_pids<=MAX_PIDS,"PROCESS_BOUND_TOO_HIGH")
    need(quota*4<=period,"CPU_BOUND_TOO_HIGH")
    return {"memory_max_bytes":memory,"pids_max":maximum_pids,"cpu_max_quota":quota,"cpu_max_period":period}


def read_limited(file,cap=65536):
    try:
        # This checks only kernel accounting, never SQLite, a mirror or a key.
        with file.open("rb") as f:
            s=f.read(cap+1)
        need(len(s)<=cap,"KERNEL_METADATA_TOO_LARGE")
        return s.decode("ascii").strip()
    except (OSError,ValueError) as exc:
        raise Block("KERNEL_METADATA_UNAVAILABLE") from exc


def cgroup_limits():
    mount=read_limited(Path("/proc/self/mountinfo"))
    dedicated=False
    for line in mount.splitlines():
        cols,sep,kind=line.partition(" - ")
        if sep and len(cols.split())>=6 and cols.split()[4]==str(CG) and kind.startswith("cgroup2 "):
            dedicated=True
    need(dedicated,"CGROUP2_MOUNT_MISSING")
    group=parse_group(read_limited(Path("/proc/self/cgroup")))
    path=CG/str(group).lstrip("/")
    need(path==path.resolve() and path.is_dir(),"EXACT_CGROUP_DIRECTORY_UNKNOWN")
    return possible_limits(*(read_limited(path/name,64) for name in ("memory.max","pids.max","cpu.max")))


def no_ip():
    for fam in (socket.AF_INET,socket.AF_INET6):
        for kind in (socket.SOCK_STREAM,socket.SOCK_DGRAM):
            try:
                s=socket.socket(fam,kind)
            except OSError as exc:
                # systemd v255 RestrictAddressFamilies uses EAFNOSUPPORT
                # through seccomp. This is a refusal, not a usable socket.
                if exc.errno not in (errno.EPERM,errno.EACCES,errno.EAFNOSUPPORT):
                    number=exc.errno if type(exc.errno) is int and 1<=exc.errno<=4095 else None
                    raise Block("IP_SOCKET_RESTRICTION_UNKNOWN",ip_errno=number) from exc
            else:
                s.close()
                raise Block("IP_SOCKET_NOT_BLOCKED")
    return True


def main():
    try:
        need(len(sys.argv)==3 and os.geteuid()>0 and sys.flags.isolated and sys.flags.no_site
             and sys.flags.dont_write_bytecode and os.getpid()==os.getpgrp()
             and not any(os.isatty(i) for i in (0,1,2)),"DETACHED_ORDINARY_GATE_REQUIRED")
        # No worker imports or file access before these kernel restrictions.
        limits=cgroup_limits()
        ip=no_ip()
        print(json.dumps({"status":"FIXTURE_RUNTIME_OBSERVED","limits":limits,
                          "ip_socket_creation_blocked":ip},sort_keys=True),flush=True)
        worker=Path(__file__).resolve().with_name("service_fixture.py")
        need(worker.is_file() and worker.resolve()==worker,"WORKER_ENTRY_INVALID")
        os.execv(sys.executable,[sys.executable,"-IBS",str(worker),*sys.argv[1:]])
    except (Block,OSError) as exc:
        report={"status":"BLOCK_BEFORE_OPENING_QUEUE",
                "reason":str(exc) if isinstance(exc,Block) else "EXEC_REFUSED"}
        if isinstance(exc,Block) and exc.ip_errno is not None:
            report["ip_probe_errno"]=exc.ip_errno
        print(json.dumps(report,sort_keys=True))
        return 2
    return 2


if __name__=="__main__":
    raise SystemExit(main())
